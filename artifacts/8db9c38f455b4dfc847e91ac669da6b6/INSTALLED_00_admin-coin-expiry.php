<?php
/**
 * ВикСейл — пакет 50: API раздела админки «ВикКойны → Сроки действия». Адрес: /api/v7/admin/coin-expiry (rewrite как у /api/v7/admin/prices, пакет 46).
 * GET  ?action=report&month=ГГГГ-ММ   — отчёт «Истекло за месяц» (только суммы, без персональных данных)
 * GET  ?action=export&month=ГГГГ-ММ   — тот же отчёт файлом CSV (защита от формул)
 * GET  ?action=flags                  — состояние выключателей напоминаний
 * POST {action:'flag', key, on, reason} — выключатели (напоминания, «Стартовый период», потолок; журнал vs_settings_audit пакета 46, как vsPrcSetFlag)
 * POST {action:'dates', from, to, reason}  — даты «Стартового периода» (ГГГГ-ММ-ДД, МСК; to — не включая; не длиннее 6 месяцев)
 * Сроки (дни) здесь НЕ меняются: их меняет API пакета 46 (/api/v7/admin/prices, action=change) — одна история цен и сроков.
 * Доступ — вход в админку + 2FA + роль из vs_admin_roles (функции пакета 46). Видят: Владелец, Бухгалтер, Администратор. Меняет выключатели — Владелец.
 */
declare(strict_types=1);
require_once __DIR__ . '/_prices_lib.php';                                                     // пакет 46: vsPrcAdmin, vsPrcNeed, vsPrcLocked, vsPrcJournal, vsPrcSettingPut
header('X-Frame-Options: DENY');
header('X-Robots-Tag: noindex');

vsPrcNativeEnter('coin_expiry');
$me = vsPrcAdmin();
vsPrcNeed('view');
if (!in_array('coins', vsPrcGroupsFor($me['role']), true)) vslErr(403, 'FORBIDDEN', 'Нет доступа к разделу «ВикКойны»');

// Load the installed package only after the native error handler and access gates are active.
require_once dirname(__DIR__, 2) . '/lib/coin-expiry-lib.php';

const VSCE_FLAGS = [   // ключ → [путь выключателя, название для журнала]
    'banner'    => ['coins_expiry.banner', 'Плашка «скоро закончат действие» в Кошельке, Обзоре, оплате и шапке'],
    'notice_1d' => ['coins_expiry.notice_1d', 'Напоминание за 1 день'],
    'email'     => ['coins_expiry.email', 'Копия напоминаний на e-mail (только при согласии на рассылки)'],
    'start'     => ['coins_expiry.start', '«Стартовый период»: подарки действуют дольше (даты ниже)'],
    'cap'       => ['coins_expiry.cap', 'Потолок подарочных ВикКойнов на человека'],
];

/** Границы месяца МСК → UTC. Месяц — строго ГГГГ-ММ, не раньше 2026-01 и не позже текущего. */
if (!function_exists('vsceMonth')) {
function vsceMonth(string $m): array {
    if (!preg_match('/^(20\d\d)-(0[1-9]|1[0-2])$/', $m)) vslErr(422, 'BAD_MONTH', 'Выберите месяц из списка');
    $from = new DateTimeImmutable($m . '-01 00:00:00', vsceMsk());
    $now = new DateTimeImmutable('first day of this month 00:00:00', vsceMsk());
    if ($from < new DateTimeImmutable('2026-01-01', vsceMsk()) || $from > $now) vslErr(422, 'BAD_MONTH', 'Выберите месяц из списка');
    $to = $from->modify('+1 month');
    return [$from->setTimezone(vsceUtc())->format('Y-m-d H:i:s'), $to->setTimezone(vsceUtc())->format('Y-m-d H:i:s')];
}
}
/** Отчёт: движения за месяц по видам + партии, чей срок закончился в месяце + обязательства сейчас. Всё — суммы, людей не показываем. */
if (!function_exists('vsceReport')) {
function vsceReport(string $month): array {
    [$a, $b] = vsceMonth($month);
    $rows = [];
    $st = db()->prepare("SELECT l.source, m.kind, SUM(m.amount_kop) s, COUNT(DISTINCT m.user_id) u FROM vs_bonus_moves m JOIN vs_bonus_ledger l ON l.id = m.lot_id
                         WHERE m.created_at >= ? AND m.created_at < ? AND m.kind IN ('credit', 'spend', 'restore', 'expire', 'cancel', 'release')
                         GROUP BY l.source, m.kind");
    $st->execute([$a, $b]);
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $src = (string)$r['source'];
        $rows[$src] ??= ['source' => $src, 'title' => vsceReason($src), 'credited' => 0, 'spent' => 0, 'restored' => 0, 'expired' => 0, 'cancelled' => 0, 'people_expired' => 0];
        $k = ['credit' => 'credited', 'release' => 'credited', 'spend' => 'spent', 'restore' => 'restored', 'expire' => 'expired', 'cancel' => 'cancelled'][$r['kind']];
        $v = intdiv(abs((int)$r['s']), 100);
        if ($r['kind'] !== 'release') $rows[$src][$k] += $v;               // release = 0 (лот уже учтён при credit)
        if ($r['kind'] === 'expire') $rows[$src]['people_expired'] = (int)$r['u'];
    }
    // партии, срок которых закончился в этом месяце: сколько успели использовать
    $st = db()->prepare("SELECT l.source, COUNT(*) n, SUM(l.amount_kop) a, COALESCE(SUM(e.s), 0) x FROM vs_bonus_ledger l
                         LEFT JOIN (SELECT lot_id, -SUM(amount_kop) s FROM vs_bonus_moves WHERE kind = 'expire' GROUP BY lot_id) e ON e.lot_id = l.id
                         WHERE l.expires_at >= ? AND l.expires_at < ? AND l.expires_at <= UTC_TIMESTAMP() AND l.status IN ('expired', 'spent')
                         GROUP BY l.source");
    $st->execute([$a, $b]);
    $ended = [];
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $amt = intdiv((int)$r['a'], 100); $exp = intdiv((int)$r['x'], 100);
        $ended[] = ['source' => (string)$r['source'], 'title' => vsceReason((string)$r['source']), 'lots' => (int)$r['n'], 'amount' => $amt, 'expired' => $exp,
                    'used_pct' => $amt > 0 ? round(100 * ($amt - $exp) / $amt, 1) : null];
    }
    // обязательства сейчас: действующие остатки по сроку окончания
    $live = db()->query("SELECT
            SUM(CASE WHEN expires_at <= UTC_TIMESTAMP() + INTERVAL 7 DAY THEN remaining_kop ELSE 0 END) d7,
            SUM(CASE WHEN expires_at > UTC_TIMESTAMP() + INTERVAL 7 DAY AND expires_at <= UTC_TIMESTAMP() + INTERVAL 30 DAY THEN remaining_kop ELSE 0 END) d30,
            SUM(CASE WHEN expires_at > UTC_TIMESTAMP() + INTERVAL 30 DAY AND expires_at <= UTC_TIMESTAMP() + INTERVAL 90 DAY THEN remaining_kop ELSE 0 END) d90,
            SUM(CASE WHEN expires_at > UTC_TIMESTAMP() + INTERVAL 90 DAY THEN remaining_kop ELSE 0 END) dmore,
            COUNT(DISTINCT user_id) people
        FROM vs_bonus_ledger WHERE status = 'active' AND remaining_kop > 0 AND expires_at > UTC_TIMESTAMP()")->fetch(PDO::FETCH_ASSOC) ?: [];
    $big = max(100, (int)vsceCfg('report_big_balance', 3000));
    $st = db()->prepare("SELECT COUNT(*) FROM (SELECT user_id FROM vs_bonus_ledger WHERE status = 'active' AND remaining_kop > 0 AND expires_at > UTC_TIMESTAMP()
                         GROUP BY user_id HAVING SUM(remaining_kop) >= ?) t");
    $st->execute([$big * 100]);
    $tot = ['credited' => 0, 'spent' => 0, 'restored' => 0, 'expired' => 0, 'cancelled' => 0];
    foreach ($rows as $r) foreach ($tot as $k => $_) $tot[$k] += $r[$k];
    $eA = array_sum(array_column($ended, 'amount')); $eX = array_sum(array_column($ended, 'expired'));
    return ['ok' => true, 'month' => $month, 'rows' => array_values($rows), 'total' => $tot, 'ended' => $ended,
            'ended_total' => ['amount' => $eA, 'expired' => $eX, 'used_pct' => $eA > 0 ? round(100 * ($eA - $eX) / $eA, 1) : null],
            'live' => ['d7' => intdiv((int)($live['d7'] ?? 0), 100), 'd30' => intdiv((int)($live['d30'] ?? 0), 100), 'd90' => intdiv((int)($live['d90'] ?? 0), 100),
                       'more' => intdiv((int)($live['dmore'] ?? 0), 100), 'people' => (int)($live['people'] ?? 0), 'big_people' => (int)$st->fetchColumn(), 'big_from' => $big]];
}
}
if (!function_exists('vsceCsvCell')) {
function vsceCsvCell($v): string {                                                               // CSV для Excel: защита от формул (=, +, -, @, таб, CR)
    $s = (string)$v;
    if ($s !== '' && !is_numeric($s) && preg_match('/^[=+\-@\t\r]/', $s)) $s = "'" . $s;
    return '"' . str_replace('"', '""', $s) . '"';
}
}

if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET') {
    vslRate('vsce_read', $me['id'], 120, 600);
    $a = vslGet('action', ['report', 'export', 'flags'], 'report');
    if ($a === 'flags') {
        $out = []; foreach (VSCE_FLAGS as $k => [$path, $title]) $out[] = ['key' => $k, 'title' => $title, 'on' => vslOn($path)];
        vslOk(['ok' => true, 'flags' => $out, 'can_edit' => vsPrcCan('settings'), 'start' => ['from' => (string)tariff('bonuses.start_period.from', ''), 'to' => (string)tariff('bonuses.start_period.to', ''), 'active' => vsceStartActive()]]);
    }
    $month = vslGet('month', null, (new DateTimeImmutable('first day of last month', vsceMsk()))->format('Y-m'));
    $rep = vsceReport($month);
    if ($a === 'report') vslOk($rep);
    vsPrcNeed('export'); vslRate('vsce_export', $me['id'], 20, 3600);
    vsPrcNativeExport('CSV');
    header('Content-Type: text/csv; charset=utf-8');
    header('Content-Disposition: attachment; filename="vikcoins-expiry-' . $rep['month'] . '.csv"');
    header('Cache-Control: no-store');
    $o = fopen('php://output', 'w');
    fwrite($o, "\xEF\xBB\xBF");
    $line = fn(array $c) => fwrite($o, implode(';', array_map('vsceCsvCell', $c)) . "\r\n");
    $line(['Месяц', 'Вид начисления', 'Начислено', 'Оплачено ВикКойнами', 'Вернулось после отказа', 'Закончился срок', 'Отменено', 'Людей, у кого закончился срок']);
    foreach ($rep['rows'] as $r) $line([$rep['month'], $r['title'], $r['credited'], $r['spent'], $r['restored'], $r['expired'], $r['cancelled'], $r['people_expired']]);
    $line([]); $line(['Партии, срок которых закончился в месяце', 'Партий', 'Начислено в них', 'Закончился срок', 'Использовано, %']);
    foreach ($rep['ended'] as $r) $line([$r['title'], $r['lots'], $r['amount'], $r['expired'], $r['used_pct']]);
    fclose($o); exit;
}

$in = vslInput(['POST']);
vsPrcNativeTariffBridge();
if (($in['action'] ?? '') === 'dates') {                                                          // даты «Стартового периода»
    vsPrcNeed('settings'); vslRate('vsce_flag', $me['id'], 20, 600);
    $from = is_string($in['from'] ?? null) ? $in['from'] : ''; $to = is_string($in['to'] ?? null) ? $in['to'] : '';
    $okd = fn($d) => preg_match('/^\d{4}-\d{2}-\d{2}$/', $d) && DateTimeImmutable::createFromFormat('!Y-m-d', $d) !== false && DateTimeImmutable::createFromFormat('!Y-m-d', $d)->format('Y-m-d') === $d;
    if (!$okd($from) || !$okd($to) || $to <= $from) vslErr(422, 'BAD_DATES', 'Проверьте даты: окончание должно быть позже начала');
    if ((new DateTimeImmutable($from))->modify('+6 months')->format('Y-m-d') < $to) vslErr(422, 'BAD_DATES', 'Стартовый период — не длиннее 6 месяцев');
    $reason = vslText($in['reason'] ?? '', 500, true);
    if (mb_strlen($reason) < 5) vslErr(422, 'REASON', 'Напишите причину — хотя бы несколько слов');
    $old = ['from' => (string)tariff('bonuses.start_period.from', ''), 'to' => (string)tariff('bonuses.start_period.to', '')];
    vsPrcLocked(function () use ($me, $from, $to, $old, $reason) {
        vsceTx(function () use ($me, $from, $to, $old, $reason) {
            vsPrcNativePeriodWrite('bonuses.start_period.from', $from, $me['id']);
            vsPrcNativePeriodWrite('bonuses.start_period.to', $to, $me['id']);
            vsPrcJournal(['k' => 'tariff.bonuses.start_period', 'old_v' => $old, 'new_v' => ['from' => $from, 'to' => $to], 'admin_id' => $me['id'], 'item_id' => 'set:bonuses.start_period',
                          'grp' => 'coins', 'kind' => 'setting', 'title_snap' => 'Стартовый период ВикКойнов: даты', 'reason' => $reason, 'role' => $me['role'], 'effective_at' => gmdate('Y-m-d H:i:s')]);
        });
    });
    if (function_exists('vsPrcTariffReset')) vsPrcTariffReset();
    if (function_exists('tariffCacheReset')) tariffCacheReset();
    vsPrcNativeAudit('Стартовый период ВикКойнов: даты', $old, ['from' => $from, 'to' => $to, 'reason' => $reason]);
    vslOk(['ok' => true, 'from' => $from, 'to' => $to, 'active' => vsceStartActive()]);
}
if (($in['action'] ?? '') !== 'flag') vslErr(422, 'BAD_ACTION', 'Неизвестное действие');
vsPrcNeed('settings'); vslRate('vsce_flag', $me['id'], 20, 600);
$key = is_string($in['key'] ?? null) ? $in['key'] : '';
if (!isset(VSCE_FLAGS[$key])) vslErr(422, 'BAD_KEY', 'Такого переключателя нет');
if (!is_bool($in['on'] ?? null)) vslErr(422, 'BAD_VALUE', 'Нужно значение вкл/выкл');
$on = (bool)$in['on'];
$reason = vslText($in['reason'] ?? '', 500, true);
if (mb_strlen($reason) < 5) vslErr(422, 'REASON', 'Напишите причину — хотя бы несколько слов');
[$path, $title] = VSCE_FLAGS[$key];
$old = vslOn($path);
if ($old === $on) vslOk(['ok' => true, 'on' => $on, 'same' => true]);
vsPrcLocked(function () use ($me, $path, $title, $on, $old, $reason) {
    vsceTx(function () use ($me, $path, $title, $on, $old, $reason) {
        vsPrcSettingPut('feature.' . $path, $on, $me['id']);
        vsPrcJournal(['k' => 'feature.' . $path, 'old_v' => $old, 'new_v' => $on, 'admin_id' => $me['id'], 'item_id' => 'flag:' . $path, 'grp' => 'coins',
                      'kind' => 'setting', 'title_snap' => $title, 'reason' => $reason, 'role' => $me['role'], 'effective_at' => gmdate('Y-m-d H:i:s')]);
    });
});
if (function_exists('vsPrcTariffReset')) vsPrcTariffReset();
if (function_exists('tariffCacheReset')) tariffCacheReset();
vsPrcNativeAudit($title, ['on' => $old], ['on' => $on, 'reason' => $reason]);
vslOk(['ok' => true, 'on' => $on]);
