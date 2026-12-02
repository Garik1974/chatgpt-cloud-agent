<?php
/**
 * ВикСейл «Бухгалтер» — РЕКЛАМА (стык с пакетом 28: ads_advertisers, ads_contracts, ads_creatives, ads_placements, ad_impressions).
 *   GET ?from&to                                         — рекламодатели → кампании (договоры) → креативы: показы, клики, CTR, сумма
 *   GET ?act=days&creative_id=N|advertiser_id=N&from&to  — по дням
 *   GET ?act=ord&month=YYYY-MM                           — данные для ОРД за месяц (показы и суммы по креативам)
 *   GET ?act=links&advertiser_id=N                       — ссылки-отчёты для заказчика
 *   GET ?act=export&kind=ord|advertiser&...&format=xlsx|csv|pdf
 *   POST {action:'link_create', advertiser_id, days}     — новая ссылка (токен 32 байта, показывается ОДИН раз)
 *   POST {action:'link_revoke', id}                      — отозвать
 * Суммы — из vs_orders (оплата через кассу 26), привязка ads_placements.vsp_payment_id = vs_orders.id. ВикКойнами реклама не оплачивается.
 */
declare(strict_types=1);
if (!defined('VSACC_NATIVE_ROUTE') || VSACC_NATIVE_ROUTE !== true) { http_response_code(404); exit; }
require_once __DIR__ . '/_acc_ads_lib.php';

$me = vsAccAdmin(); vsAccNeed('view');
if (!vsAccFlag('enabled') || !vsAccFlag('ads')) vslErr(404, 'NOT_AVAILABLE', 'Вкладка «Реклама» выключена (accountant.ads)');
$installed = vsAccTableExists('ads_creatives') && vsAccTableExists('ad_impressions') && vsAccTableExists('ads_advertisers');

$method = $_SERVER['REQUEST_METHOD'] ?? '';
if ($method === 'GET') {
    if (!$installed) vslOk(['installed' => false, 'message' => 'Таблицы рекламы (пакет 28) не найдены — выполните sql/accountant_install.sql, раздел 10']);
    $act = vslGet('act', ['list', 'days', 'ord', 'links', 'export', 'docs'], 'list');
    if ($act === 'docs') {   // 17.10: счета, акты и договоры рекламодателей (архив пакета 41); файл открывается через /api/v7/admin/ads?action=doc (право fin_docs: Владелец, Бухгалтер)
        if (!vsAccTableExists('vs_ad_docs')) vslOk(['items' => [], 'installed' => false]);
        vslOk(['items' => vsAccRows("SELECT d.id, d.kind, d.title, a.name advertiser, d.created_at FROM vs_ad_docs d LEFT JOIN ads_advertisers a ON a.id = d.advertiser_id
                 WHERE d.deleted_at IS NULL AND d.kind IN ('contract', 'act', 'invoice') ORDER BY d.id DESC LIMIT 200")]);
    }
    vsAccRate($act === 'export' ? 'export' : 'ads', $act === 'export' ? 30 : 120, 600);
    if ($act === 'list') { $p = vsAccPeriod(); vslOk(['installed' => true, 'period' => ['from' => $p['from'], 'to' => $p['to']]] + vsAccAdTree($p)); }
    if ($act === 'days') {
        $p = vsAccPeriod();
        $cid = isset($_GET['creative_id']) ? vslId($_GET['creative_id']) : null; $aid = isset($_GET['advertiser_id']) ? vslId($_GET['advertiser_id']) : null;
        vslOk(['items' => vsAccAdDays($p['from'], $p['to'], $cid, $aid)]);
    }
    if ($act === 'ord') vslOk(vsAccOrd(vslGet('month', null, (new DateTimeImmutable('first day of last month', new DateTimeZone('Europe/Moscow')))->format('Y-m'))));
    if ($act === 'links') {
        $aid = vslId($_GET['advertiser_id'] ?? null);
        vslOk(['items' => array_map(fn($r) => ['id' => (int)$r['id'], 'created_at' => vsAccMsk($r['created_at']), 'expires_at' => vsAccMsk($r['expires_at']),
            'revoked' => $r['revoked_at'] !== null, 'active' => $r['revoked_at'] === null && strtotime($r['expires_at'] . ' UTC') > time(), 'uses' => (int)$r['uses'], 'last_used' => vsAccMsk($r['last_used_at'])],
            vsAccRows('SELECT * FROM vs_acc_report_links WHERE advertiser_id = ? ORDER BY id DESC LIMIT 50', [$aid]))]);
    }
    /* export */
    vsAccNeed('export');
    $fmt = vslGet('format', ['xlsx', 'csv', 'pdf'], 'xlsx');
    if (vslGet('kind', ['ord', 'advertiser'], 'ord') === 'ord') {
        $o = vsAccOrd(vslGet('month'));
        $head = ['Креатив ID', 'Креатив', 'erid', 'Рекламодатель', 'ИНН (маска)', 'Договор', 'Модель оплаты', 'Показы', 'Клики', 'Сумма, ₽ (без НДС)'];
        $rows = array_map(fn($i) => [(string)$i['creative_id'], $i['name'], (string)$i['erid'], $i['advertiser'], (string)$i['inn_mask'], (string)$i['contract'], $i['pay_type'], $i['shows'], $i['clicks'], $i['amount']], $o['items']);
        vsAccLog('export_ord', $o['month'], ['format' => $fmt]);
        $base = 'viksale_ord_' . $o['month'];
        if ($fmt === 'csv') vsAccSendCsv($base, $head, $rows);
        if ($fmt === 'xlsx') vsAccSendXlsx($base, 'ОРД ' . $o['month'], $head, $rows);
        vsAccSendPdf($base, vsAccDoc('Данные для ОРД за ' . $o['month'], 'Срок подачи статистики и акта — до ' . $o['deadline'] . ' (30 дней после месяца показа). УСН, без НДС.', $head, $rows));
    }
    $aid = vslId($_GET['advertiser_id'] ?? null); $p = vsAccPeriod();
    $t = vsAccAdTree($p, $aid);
    $head = ['Кампания (договор)', 'Креатив', 'erid', 'Показы', 'Клики', 'CTR, %', 'Сумма, ₽'];
    $rows = [];
    foreach ($t['advertisers'] as $a) foreach ($a['campaigns'] as $c) foreach ($c['creatives'] as $cr) $rows[] = [$c['number'], $cr['name'], (string)$cr['erid'], $cr['shows'], $cr['clicks'], $cr['ctr'], $cr['amount']];
    $name = $t['advertisers'][0]['name'] ?? ('Рекламодатель ' . $aid);
    vsAccLog('export_advertiser', 'adv' . $aid, ['format' => $fmt]);
    $base = 'viksale_reklama_adv' . $aid . '_' . $p['from'] . '_' . $p['to'];
    if ($fmt === 'csv') vsAccSendCsv($base, $head, $rows);
    if ($fmt === 'xlsx') vsAccSendXlsx($base, 'Отчёт', $head, $rows);
    vsAccSendPdf($base, vsAccDoc('Отчёт о рекламе: ' . $name, 'Период ' . $p['from'] . ' — ' . $p['to'] . ' (МСК). Итого: показы ' . $t['totals']['shows'] . ', клики ' . $t['totals']['clicks'] . ', CTR ' . $t['totals']['ctr'] . ' %.', $head, $rows));
}

if (!$installed) vslErr(409, 'ADS_NOT_INSTALLED');
$in = vslInput(['POST']);
vsAccNeed('links'); vsAccRate('links', 20, 600);
$action = (string)($in['action'] ?? '');
if ($action === 'link_create') {
    if (!vsAccFlag('ad_report_links')) vslErr(404, 'NOT_AVAILABLE', 'Ссылки для заказчиков выключены (accountant.ad_report_links)');
    $aid = vslId($in['advertiser_id'] ?? null);
    if (!vsAccVal('SELECT 1 FROM ads_advertisers WHERE id = ?', [$aid])) vslErr(404, 'NOT_FOUND');
    $max = max(1, (int)tariff('accountant.report_link_days_max', 90));
    $days = max(1, min($max, (int)($in['days'] ?? 30)));
    $token = bin2hex(random_bytes(32));                                                        // 32 случайных байта; в БД — только sha256
    db()->prepare('INSERT INTO vs_acc_report_links (token_hash, advertiser_id, created_by, created_at, expires_at) VALUES (?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP() + INTERVAL ? DAY)')
        ->execute([hash('sha256', $token), $aid, $me['id'], $days]);
    $id = (int)db()->lastInsertId();
    vsAccLog('report_link_create', 'adv' . $aid, ['link' => $id, 'days' => $days]);                // токен в журнал НЕ пишем
    $base = rtrim((string)tariff('site.base_url', 'https://viksale.ru'), '/');
    vslOk(['ok' => true, 'id' => $id, 'url' => $base . '/ad-report/' . $token, 'expires_at' => vsAccMsk(gmdate('Y-m-d H:i:s', time() + $days * 86400))]);
}
if ($action === 'link_revoke') {
    $id = vslId($in['id'] ?? null);
    db()->prepare('UPDATE vs_acc_report_links SET revoked_at = UTC_TIMESTAMP() WHERE id = ? AND revoked_at IS NULL')->execute([$id]);
    vsAccLog('report_link_revoke', 'l' . $id);
    vslOk(['ok' => true]);
}
vslErr(400, 'BAD_ACTION');
