<?php
/**
 * ВикСейл «Бухгалтер» — ТАБЛИЦА КОМИССИЙ БАНКОВ (для чистого дохода с каждого платежа).
 *   GET                                                         — таблица (Владелец и Бухгалтер)
 *   POST {action:'save', provider, method, pct, check_pct, fix_kop, min_kop, vat_pct, checked, source}  — только Владелец, с журналом
 * Хранится в vs_settings 'tariff.accountant.fees' (tariff() читает его раньше config — правка без выкладки кода).
 * Это НЕ деньги и не учёт: только ставки для расчёта «сумма − комиссия».
 */
declare(strict_types=1);
if (!defined('VSACC_NATIVE_ROUTE') || VSACC_NATIVE_ROUTE !== true) { http_response_code(404); exit; }
require_once __DIR__ . '/_acc_lib.php';

$me = vsAccAdmin(); vsAccNeed('view');
if (!vsAccFlag('enabled')) vslErr(404, 'NOT_AVAILABLE');

const VSACC_FEE_METHODS = ['card', 'sbp', 'sberpay', 'tpay', 'yoomoney', 'mirpay', 'alfapay', 'qr', 'default'];

if (($_SERVER['REQUEST_METHOD'] ?? '') === 'GET') {
    vsAccRate('fees', 60, 600);
    vslOk(['table' => (object)vsAccFeeTable(), 'methods' => VSACC_FEE_METHODS, 'can_edit' => vsAccCan('roles'),
           'example' => ['amount' => '1000.00', 'fee_card_yookassa' => vsAccRub(vsAccFeeKop(100000, 'yookassa', 'card'))]]);
}

$in = vslInput(['POST']);
if (($in['action'] ?? '') !== 'save') vslErr(400, 'BAD_ACTION');
vsAccNeed('roles'); vsAccRate('fees_save', 20, 600);
$prov = (string)($in['provider'] ?? ''); $meth = (string)($in['method'] ?? '');
if (!preg_match('/^[a-z0-9_]{2,32}$/', $prov) || !in_array($meth, VSACC_FEE_METHODS, true)) vslErr(422, 'BAD_KEY', 'Неверный банк или способ');
$pct = fn($k) => (is_string($in[$k] ?? null) && preg_match('/^\d{1,2}(?:[.,]\d{1,2})?$/', $in[$k])) ? str_replace(',', '.', $in[$k]) : null;
$row = ['pct' => $pct('pct'), 'check_pct' => $pct('check_pct') ?? '0', 'vat_pct' => $pct('vat_pct') ?? '0',
        'fix_kop' => max(0, min(100000, (int)($in['fix_kop'] ?? 0))), 'min_kop' => max(0, min(100000, (int)($in['min_kop'] ?? 0))),
        'checked' => preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($in['checked'] ?? '')) ? $in['checked'] : gmdate('Y-m-d'),
        'source' => vslText($in['source'] ?? '', 200)];
if ($row['pct'] === null) vslErr(422, 'BAD_PCT', 'Процент — число до двух знаков после запятой, например 2,8');
if ($row['source'] !== '' && !preg_match('#^https://[a-z0-9.\-]+(/[^\s]*)?$#i', $row['source'])) vslErr(422, 'BAD_SOURCE', 'Источник — ссылка https://…');
$t = vsAccFeeTable(); $old = $t[$prov][$meth] ?? null;
$t[$prov][$meth] = $row;
db()->prepare('REPLACE INTO vs_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP())')
    ->execute(['tariff.accountant.fees', json_encode($t, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), $me['id']]);
try { db()->prepare('INSERT INTO vs_settings_audit (k, old_v, new_v, admin_id, created_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())')   // АДАПТЕР: колонки аудита ТЗ 2.2
        ->execute(['tariff.accountant.fees.' . $prov . '.' . $meth, json_encode($old), json_encode($row), $me['id']]); } catch (Throwable $e) { error_log('vsacc fees audit: ' . get_class($e)); }
if (function_exists('tariffCacheReset')) tariffCacheReset();                                     // АДАПТЕР: сброс кеша настроек, если есть
vsAccLog('fee_change', $prov . ':' . $meth, ['old' => $old, 'new' => $row]);
vslOk(['ok' => true, 'row' => $row]);
