<?php
/**
 * ВикСейл — пакет 70 «Чеки и касса (54-ФЗ)». API /api/v7/admin/receipts?action=…  (экран «Финансы → Чеки и касса» дашборда 59)
 *  GET  summary | list(&period&kind&status&q&page) | view(&id) | recon(&period) | recon_day(&day) | report(&from&to) | settings | bot
 *       export_registry(&period&kind&status&q | &from&to&period=custom) | export_kudir(&from&to) | export_recon(&period)
 *  POST (JSON + X-CSRF-Token): retry{id} | retry_all | refund_receipt{id,amount_kop,reason} | correction{id,type,base,doc,reason} | resend{id}
 *       recon_run | recon_fix{day,payment} | provider_save{provider} | mode_save{mode} | keys_save{fields|clear} | kkt_save{…} | tax_save{vat,send}
 *       fee_save{model,monthly_kop,per_kop,pct} | test | bot_switch{k,on} | bot_run
 * Доступ: вход + 2FA (vsdAdmin), «Финансы» — vsdFinanceEnter (Владелец и Бухгалтер; Администратор — только в наладке и ТОЛЬКО чтение), код категории.
 * Права на запись: Владелец и Бухгалтер. Только Владелец: поставщик, режим, ключи, главный выключатель бота и «выдавать чек».
 * Подтверждение кодом из письма (vsdConfirm): поставщик, режим, ключи (всегда), ФН/ОФД, НДС, чек возврата, чек коррекции, выключение бота.
 * Наружу: суммы (это «Финансы»), коды ошибок кассы; почта/телефон покупателя — только маской; ключей нет (только маска).
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                             // ядро API (АДАПТЕР: путь)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';                                // + VsDash.php, config59.php
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/receipts/VsReceipts.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn() || !vslOn('receipts70.enabled')) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
if (!is_int($A['id'] ?? null) || $A['id'] < 1 || $A['id'] > 4294967295) vslErr(401, 'AUTH');
if (isset($A['view_as']) || isset($A['real_role'])) vslErr(403, 'VIEW_ONLY', 'Вернитесь к своей роли для просмотра чеков');
if (!in_array($A['role'] ?? null, ['owner', 'accountant'], true)) vslErr(403, 'FORBIDDEN');
vsdGate($A, 'login', true);
vsdFinanceEnter($A, 'fin_receipts', true);                                                            // чужим — 404 + письмо Владельцу; код «Финансов»; журнал
// Native provider helpers load only after the actor and Finance gate have succeeded.
if (!function_exists('vsIntegrationGet') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/Integrations.php')) {
    require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/Integrations.php';
}
$GET = ['live', 'summary', 'list', 'view', 'recon', 'recon_day', 'report', 'settings', 'bot', 'export_registry', 'export_kudir', 'export_recon'];
$POST = ['retry', 'retry_all', 'refund_receipt', 'correction', 'resend', 'recon_run', 'recon_fix', 'provider_save', 'mode_save', 'keys_save', 'kkt_save', 'tax_save', 'fee_save', 'test', 'bot_switch', 'bot_run', 'simulate_day', 'shop_keys_save', 'shop_mode_save', 'shop_test', 'cb_secret'];
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('rc70_' . ($isGet ? 'r' : 'w'), (int)$A['id'], $isGet ? 600 : 120, 600);
if (!$isGet && !in_array($A['role'], ['owner', 'accountant'], true)) vslErr(403, 'FORBIDDEN', 'Раздел Владельца и Бухгалтера: в наладке — только просмотр');
$in = $isGet ? [] : vslInput(['POST']);                                                               // CSRF проверяет vslInput (X-CSRF-Token)
$manualProviderActions = ['retry' => 'Повтор обработки чека', 'retry_all' => 'Повтор обработки чеков',
    'recon_run' => 'Сверка с поставщиком чеков', 'recon_fix' => 'Исправление сверки чеков',
    'bot_run' => 'Ручной запуск кассира', 'resend' => 'Отправка копии чека покупателю'];
if (!$isGet && isset($manualProviderActions[$action])) vsdConfirm($A, $manualProviderActions[$action], true);
$day = fn($v) => vsrcValidDate($v);
$F = fn() => ['period' => vslGet('period', ['1', '7', '30', '90', '365', 'month', 'prev', 'custom'], '30'), 'kind' => vslGet('kind', ['all', 'sale', 'advance', 'refund', 'correction'], 'all'),
    'status' => vslGet('status', ['all', 'fiscal', 'sent', 'wait', 'problem', 'stop', 'none'], 'all'), 'q' => vslText($_GET['q'] ?? '', 60), 'page' => max(1, min(10000, (int)($_GET['page'] ?? 1))),
    'from' => $day((string)($_GET['from'] ?? '')), 'to' => $day((string)($_GET['to'] ?? ''))];
$money = fn(int $k) => number_format($k / 100, 2, ',', '');

try {
    switch ($action) {
        case 'live': vslOk(vsrcLive());
        case 'summary': vslOk(vsrcSummary());
        case 'list': vslOk(vsrcList($F()));
        case 'view': { $id = vslId($_GET['id'] ?? ''); vsdOA($A, 'fin_receipts', 'view', 'Чек № ' . $id, null, null, true); vslOk(vsrcViewCard($id)); }
        case 'recon': vslOk(vsrcReconList((int)vslGet('period', ['7', '30', '90'], '7')));
        case 'recon_day': { $d = $day((string)($_GET['day'] ?? '')); if ($d === '') vslErr(422, 'BAD_DAY'); vslOk(vsrcReconDay($d)); }
        case 'report': { $f = $day((string)($_GET['from'] ?? '')); $t = $day((string)($_GET['to'] ?? '')); if ($f === '' || $t === '' || $f > $t) vslErr(422, 'BAD_PERIOD', 'Проверьте даты периода');
            if (strtotime($t) - strtotime($f) > 400 * 86400) vslErr(422, 'BAD_PERIOD', 'Период — не больше года'); vslOk(vsrcReport($f, $t)); }
        case 'settings': vslOk(vsrcSettings($A));
        case 'bot': vslOk(vsrcBot());
        case 'export_registry': { vslRate('rc70_csv', (int)$A['id'], 20, 600); $f = $F(); vsdOA($A, 'fin_receipts', 'export', 'Реестр чеков, CSV', null, null, true);
            $L = vsrcList($f, true)['items'];
            vsrcCsv('Реестр_чеков', ['Дата и время (МСК)', '№ чека', 'Вид', 'Что оплачено', 'Сумма, ₽', 'ВикКойнами (скидка), ₽', 'Статус', 'ФД', 'ФП', 'Платёж ЮKassa', 'Заказ'],
                array_map(fn($r) => [$r['at'], $r['id'], $r['kind_t'], $r['title'], $money($r['amount_kop']), $money($r['bonus_kop']), $r['status'], $r['fd'], $r['fp'], $r['payment'], $r['order']], $L)); }
        case 'export_kudir': { vslRate('rc70_csv', (int)$A['id'], 20, 600); $f = $day((string)($_GET['from'] ?? '')); $t = $day((string)($_GET['to'] ?? '')); if ($f === '' || $t === '' || $f > $t) vslErr(422, 'BAD_PERIOD');
            vsdOA($A, 'fin_receipts', 'export', 'КУДиР ' . $f . '—' . $t, null, null, true); $K = vsrcReport($f, $t)['kudir']; $i = 0;
            vsrcCsv('КУДиР_доходы_' . $f . '_' . $t, ['№', 'Дата', 'Документ', 'Содержание операции', 'Доходы, ₽', 'Чеков прихода', 'Чеков возврата'], array_map(function ($k) use (&$i, $money) { return [++$i, $k['day_t'], $k['doc'], $k['what'], $money($k['kop']), $k['rc_cnt'], $k['rref_cnt']]; }, $K)); }
        case 'export_recon': { vslRate('rc70_csv', (int)$A['id'], 20, 600); vsdOA($A, 'fin_receipts', 'export', 'Сверка ЮKassa и чеков, CSV', null, null, true);
            $D = vsrcReconList((int)vslGet('period', ['7', '30', '90'], '7'))['days'];
            vsrcCsv('Сверка_ЮKassa_и_чеков', ['День', 'Оплат в ЮKassa', 'Сумма оплат, ₽', 'Чеков прихода', 'Сумма чеков, ₽', 'Возвратов', 'Сумма возвратов, ₽', 'Чеков возврата', 'Сумма чеков возврата, ₽', 'Расхождений', 'Итог'],
                array_map(fn($d) => [$d['day_t'], $d['pay_cnt'], $money($d['pay_kop']), $d['rc_cnt'], $money($d['rc_kop']), $d['ref_cnt'], $money($d['ref_kop']), $d['rref_cnt'], $money($d['rref_kop']), $d['diff_cnt'], $d['ok'] ? 'совпало' : 'расхождение'], $D)); }

        case 'retry': vslRate('rc70_retry', (int)$A['id'], 60, 600); vslOk(vsrcRetry($A, vslId($in['id'] ?? '')));
        case 'retry_all': vslRate('rc70_retry_all', (int)$A['id'], 5, 600); vslOk(vsrcRetryAll($A));
        case 'refund_receipt': vslRate('rc70_manual', (int)$A['id'], 20, 3600); vslOk(vsrcRefundReceipt($A, vslId($in['id'] ?? ''), vsrcInputKop($in['amount_kop'] ?? 0), vslText($in['reason'] ?? '', 300, true), vslText($in['yk_refund_id'] ?? '', 64)));
        case 'correction': vslRate('rc70_manual', (int)$A['id'], 20, 3600); vslOk(vsrcCorrection($A, vslId($in['id'] ?? ''), $in));
        case 'resend': vslOk(vsrcResend($A, vslId($in['id'] ?? '')));
        case 'recon_run': { vslRate('rc70_recon', (int)$A['id'], 6, 600); $y = gmdate('Y-m-d', time() + 3 * 3600 - 86400); vsdOA($A, 'fin_receipts', 'run', 'Сверка за ' . $y, null, null, true); vslOk(vsrcRecon($y)); }
        case 'recon_fix': { $d = $day((string)($in['day'] ?? '')); if ($d === '') vslErr(422, 'BAD_DAY'); vslOk(vsrcReconFix($A, $d, vslText($in['payment'] ?? '', 36))); }
        case 'provider_save': vsrcProviderSave($A, vslText($in['provider'] ?? '', 16)); vslOk(['ok' => true]);
        case 'mode_save': vslOk(vsrcModeSave($A, vslText($in['mode'] ?? '', 8)));
        case 'keys_save': vslOk(vsrcKeysSave($A, $in));
        case 'kkt_save': vsrcKktSave($A, $in); vslOk(['ok' => true]);
        case 'tax_save': vsrcTaxSave($A, $in); vslOk(['ok' => true]);
        case 'fee_save': vsrcFeeSave($A, $in); vslOk(['ok' => true]);
        case 'test': { vslRate('rc70_test', (int)$A['id'], 6, 600);
            try { $st = vsrcProvider()->ping(); } catch (VsRcNotReady $e) { $st = [['t' => 'Поставщик чеков', 'ok' => false, 'warn' => false, 'x' => $e->codeShort === 'DIRECT_NOT_READY' ? 'вариант «напрямую» ещё не подключён' : 'не выбран']]; }
            $m = vsrcMeta('mode', 'off'); $st[] = ['t' => 'Режим кассы', 'ok' => $m === 'live', 'warn' => $m === 'test', 'x' => ['off' => 'не подключено', 'test' => 'тест — настоящие чеки не идут', 'live' => 'работает'][$m] ?? $m];
            vsdOA($A, 'fin_receipts', 'run', 'Проверка подключения кассы', null, null, true); vslOk(['ok' => true, 'steps' => $st]); }
        case 'simulate_day': { vslRate('rc70_sim', (int)$A['id'], 10, 600);
            if (vsrcMeta('mode', 'off') !== 'test' && vsrcMeta('shop_mode', 'off') !== 'test') vslErr(409, 'NOT_TEST', '«Прогнать день» — только в тестовом режиме кассы');
            vsdOA($A, 'fin_receipts', 'run', 'Прогнать день (проверка цепочки, без записи)', null, null, true); vslOk(vsrcDryRun()); }
        case 'shop_keys_save': vslOk(vsrcShopKeysSave($A, $in));
        case 'shop_mode_save': vslOk(vsrcShopModeSave($A, vslText($in['mode'] ?? '', 8)));
        case 'shop_test': { vslRate('rc70_test', (int)$A['id'], 6, 600);
            try { $st = vsrcShopProvider()->ping(); } catch (VsRcNotReady $e) { $st = [['t' => 'Облачная касса магазина', 'ok' => false, 'warn' => false, 'x' => $e->codeShort]]; }
            vsdOA($A, 'fin_receipts', 'run', 'Проверка соединения кассы магазина', null, null, true); vslOk(['ok' => true, 'steps' => $st]); }
        case 'cb_secret': vslOk(vsrcCbSecret($A));
        case 'bot_switch': vslOk(vsrcBotSwitch($A, vslText($in['k'] ?? '', 10), !empty($in['on'])));
        case 'bot_run': { vslRate('rc70_run', (int)$A['id'], 6, 600); $r = vsrcBotRun(true); vsdOA($A, 'fin_receipts', 'run', 'Бот «Кассир»: запуск вручную', null, null, true);
            vslOk(['ok' => true, 'msg' => !empty($r['busy']) ? 'Бот уже работает — попробуйте через минуту' : (!empty($r['off']) ? 'Бот выключен' : 'Бот отработал: проверено ' . $r['checked'] . ', зарегистрировано ' . $r['fiscal'] . ', ошибок ' . $r['failed'])]); }
    }
} catch (VsRcNotReady $e) {
    vslErr(409, 'NOT_READY', 'Касса не настроена: ' . $e->codeShort);
} catch (LengthException $e) {
    vslErr(422, 'REPORT_TOO_LARGE', 'Выгрузка слишком большая. Выберите меньший период.');
} catch (PDOException $e) {
    error_log('rc70 api: ' . get_class($e) . ' ' . $e->getCode());                                    // текст ошибки базы наружу не отдаём
    vslErr(503, 'UNAVAILABLE', 'Раздел временно недоступен');
} catch (Throwable $e) {                                                                              // АУДИТ-3: JsonException, sodium и прочее — тоже в журнал, наружу без текста
    error_log('rc70 api: ' . get_class($e));
    vslErr(500, 'SERVER', 'Не получилось. Попробуйте ещё раз');
}
vslErr(404, 'NOT_FOUND');
