<?php
/**
 * ВикСейл «Бухгалтер» — РУЧНЫЕ НАЧИСЛЕНИЯ ВикКойнов (компенсации, исправления).
 *   GET                                                  — лимиты + заявки
 *   POST {action:'create', user_id, amount, ttl_days, reason_code, reason}
 *        ≤ порога (tariff accountant.manual_coins_confirm_over, 500) — начисляется сразу;
 *        > порога — заявка ждёт ВТОРОГО подтверждения Владельца.
 *   POST {action:'approve', id, confirm:'<количество>'}  — только Владелец
 *   POST {action:'reject', id, note}                     — Владелец или автор своей заявки
 * Начисление — ТОЛЬКО bonusCredit() ТЗ (idem_key 'acc_manual:<id>' — повтор невозможен). Таблица заявок — не учёт, баланса в ней нет.
 */
declare(strict_types=1);
if (!defined('VSACC_NATIVE_ROUTE') || VSACC_NATIVE_ROUTE !== true) { http_response_code(404); exit; }
require_once __DIR__ . '/_acc_lib.php';

$me = vsAccAdmin(); vsAccNeed('coins_request');
if (!vsAccFlag('enabled')) vslErr(404, 'NOT_AVAILABLE', 'Бухгалтерия выключена');

$L = [
    'threshold' => max(1, (int)tariff('accountant.manual_coins_confirm_over', 500)),
    'max_one'   => max(1, (int)tariff('accountant.manual_coins_max', 5000)),
    'day_max'   => max(1, (int)tariff('accountant.manual_coins_day_max', 20000)),
    'user_month'=> max(1, (int)tariff('accountant.manual_coins_user_month', 3000)),
    'ttl'       => array_values(array_map('intval', (array)tariff('accountant.manual_coins_ttl', [30, 90, 180, 365]))),
];
const VSACC_REASONS = ['compensation' => 'Компенсация клиенту', 'support' => 'Решение поддержки', 'promo' => 'Акция ВикСейл', 'error_fix' => 'Исправление ошибки начисления'];

function vsAccDayUsed(): int {
    $ms = (new DateTimeImmutable('today', new DateTimeZone('Europe/Moscow')))->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s');
    return intdiv((int)vsAccVal("SELECT COALESCE(SUM(amount_kop),0) FROM vs_acc_coin_requests WHERE status IN ('pending','approved') AND created_at >= ?", [$ms]), 100);
}
function vsAccExec(array $q): array {
    // атомарный «захват» заявки: второй параллельный запрос получит rowCount = 0
    $st = db()->prepare("UPDATE vs_acc_coin_requests SET status = 'approved', decided_by = ?, decided_at = UTC_TIMESTAMP() WHERE id = ? AND status = 'pending'");
    $st->execute([vsAccAdmin()['id'], (int)$q['id']]);
    if ($st->rowCount() !== 1) throw new VslFail(409, 'ALREADY', [], 'Заявка уже обработана');
    try { $lot = vsAccBonusCredit($q); }
    catch (Throwable $e) {
        db()->prepare("UPDATE vs_acc_coin_requests SET status = 'failed' WHERE id = ?")->execute([(int)$q['id']]);
        error_log('vsacc bonusCredit: ' . get_class($e));
        throw new VslFail(500, 'CREDIT_FAILED', [], 'Начисление не прошло. Проверьте журнал ошибок; повтор безопасен — создайте заявку заново');
    }
    db()->prepare('UPDATE vs_acc_coin_requests SET lot_id = ? WHERE id = ?')->execute([$lot ?: null, (int)$q['id']]);
    vsAccLog('coins_credit', 'u' . $q['user_id'], ['request' => (int)$q['id'], 'coins' => intdiv((int)$q['amount_kop'], 100), 'lot' => $lot]);
    return ['status' => 'approved', 'lot_id' => $lot];
}
function vsAccReqOut(array $r, int $threshold): array {
    return ['id' => (int)$r['id'], 'user_id' => (int)$r['user_id'], 'amount' => intdiv((int)$r['amount_kop'], 100), 'ttl_days' => (int)$r['ttl_days'],
        'reason_code' => $r['reason_code'], 'reason_title' => VSACC_REASONS[$r['reason_code']] ?? '', 'reason' => $r['reason'], 'status' => $r['status'],
        'created_by' => (int)$r['created_by'], 'created_at' => vsAccMsk($r['created_at']), 'decided_by' => $r['decided_by'] !== null ? (int)$r['decided_by'] : null,
        'decided_at' => vsAccMsk($r['decided_at']), 'need_owner' => $r['status'] === 'pending' && intdiv((int)$r['amount_kop'], 100) > $threshold];
}

if (($_SERVER['REQUEST_METHOD'] ?? '') === 'GET') {
    vsAccRate('coins', 120, 600);
    $rows = vsAccRows('SELECT * FROM vs_acc_coin_requests ORDER BY status = \'pending\' DESC, id DESC LIMIT 100');
    vslOk(['manual_enabled' => vsAccFlag('manual_coins'), 'limits' => $L + ['day_used' => vsAccDayUsed()], 'reasons' => VSACC_REASONS, 'role' => $me['role'], 'me' => $me['id'],
           'items' => array_map(fn($r) => vsAccReqOut($r, $L['threshold']), $rows)]);
}

$in = vslInput(['POST']);
if (!vsAccFlag('manual_coins')) vslErr(404, 'NOT_AVAILABLE', 'Ручные начисления выключены (accountant.manual_coins)');
$action = (string)($in['action'] ?? '');
vsAccRate('coins_act', 20, 600);

if ($action === 'create') {
    $uid = vslId($in['user_id'] ?? null);
    $amt = (int)($in['amount'] ?? 0);
    if (!is_int($in['amount'] ?? null) && !(is_string($in['amount'] ?? null) && ctype_digit($in['amount']))) vslErr(422, 'BAD_AMOUNT', 'Только целое число ВикКойнов');
    if ($amt < 1 || $amt > $L['max_one']) vslErr(422, 'BAD_AMOUNT', 'От 1 до ' . $L['max_one'] . ' ВикКойнов за одну заявку');
    $ttl = (int)($in['ttl_days'] ?? 0);
    if (!in_array($ttl, $L['ttl'], true)) vslErr(422, 'BAD_TTL', 'Выберите срок действия из списка');
    $code = (string)($in['reason_code'] ?? '');
    if (!isset(VSACC_REASONS[$code])) vslErr(422, 'BAD_REASON', 'Выберите причину');
    $reason = vslText($in['reason'] ?? '', 500, true);
    if (mb_strlen($reason) < 10) vslErr(422, 'REASON_SHORT', 'Опишите причину подробнее (от 10 символов): за что и по какому обращению');
    if (!vsAccUser($uid)) vslErr(404, 'USER_NOT_FOUND', 'Клиент с таким ID не найден');
    // аудит 16.10: два параллельных запроса не должны вместе обойти дневной/месячный лимит — проверка и запись под одной блокировкой
    if ((int)vsAccVal("SELECT GET_LOCK('vsacc_coins_create', 5)") !== 1) vslErr(429, 'BUSY', 'Подождите пару секунд и повторите');
    register_shutdown_function(function () { try { db()->query("SELECT RELEASE_LOCK('vsacc_coins_create')"); } catch (Throwable $e) {} });
    if (vsAccDayUsed() + $amt > $L['day_max']) vslErr(422, 'DAY_LIMIT', 'Превышен дневной лимит ручных начислений: ' . $L['day_max']);
    $ms = (new DateTimeImmutable('first day of this month 00:00', new DateTimeZone('Europe/Moscow')))->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s');
    $um = intdiv((int)vsAccVal("SELECT COALESCE(SUM(amount_kop),0) FROM vs_acc_coin_requests WHERE user_id = ? AND status IN ('pending','approved') AND created_at >= ?", [$uid, $ms]), 100);
    if ($um + $amt > $L['user_month']) vslErr(422, 'USER_LIMIT', 'Этому клиенту в этом месяце уже начислено ' . $um . ' из ' . $L['user_month']);
    db()->prepare('INSERT INTO vs_acc_coin_requests (user_id, amount_kop, ttl_days, reason_code, reason, status, created_by, created_at) VALUES (?, ?, ?, ?, ?, \'pending\', ?, UTC_TIMESTAMP())')
        ->execute([$uid, $amt * 100, $ttl, $code, $reason, $me['id']]);
    $id = (int)db()->lastInsertId();
    vsAccVal("SELECT RELEASE_LOCK('vsacc_coins_create')");
    vsAccLog('coins_request', 'u' . $uid, ['request' => $id, 'coins' => $amt, 'reason_code' => $code]);
    $q = ['id' => $id, 'user_id' => $uid, 'amount_kop' => $amt * 100, 'ttl_days' => $ttl, 'reason_code' => $code];
    if ($amt <= $L['threshold']) vslOk(['ok' => true, 'id' => $id] + vsAccExec($q));
    vslOk(['ok' => true, 'id' => $id, 'status' => 'pending', 'message' => 'Больше ' . $L['threshold'] . ' — нужно второе подтверждение Владельца']);
}

$id = vslId($in['id'] ?? null);
$st = db()->prepare('SELECT * FROM vs_acc_coin_requests WHERE id = ?'); $st->execute([$id]);
$q = $st->fetch(PDO::FETCH_ASSOC);
if (!$q) vslErr(404, 'NOT_FOUND');
if ($q['status'] !== 'pending') vslErr(409, 'ALREADY', 'Заявка уже обработана');

if ($action === 'approve') {
    vsAccNeed('coins_approve');
    if (trim((string)($in['confirm'] ?? '')) !== (string)intdiv((int)$q['amount_kop'], 100)) vslErr(422, 'CONFIRM', 'Впишите количество ВикКойнов цифрами — для подтверждения');
    vslOk(['ok' => true] + vsAccExec($q));
}
if ($action === 'reject') {
    if (!vsAccCan('coins_approve') && (int)$q['created_by'] !== $me['id']) vslErr(403, 'FORBIDDEN');
    $note = vslText($in['note'] ?? '', 300);
    db()->prepare("UPDATE vs_acc_coin_requests SET status = 'rejected', decided_by = ?, decided_at = UTC_TIMESTAMP() WHERE id = ? AND status = 'pending'")->execute([$me['id'], $id]);
    vsAccLog('coins_reject', 'u' . $q['user_id'], ['request' => $id, 'note' => $note]);
    vslOk(['ok' => true, 'status' => 'rejected']);
}
vslErr(400, 'BAD_ACTION');
