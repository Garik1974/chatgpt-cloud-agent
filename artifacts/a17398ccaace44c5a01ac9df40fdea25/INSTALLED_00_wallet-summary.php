<?php
/** GET /api/v7/wallet: current-session account balances and installed bonus projection. */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/bonus/VsBonusRead.php';

final class VsWalletReadFailure extends RuntimeException {}

/** Preserve the complete signed BIGINT domain without float or abs(PHP_INT_MIN). */
function vsWalletReadKop($value): string {
    if (is_int($value)) $value = (string)$value;
    if (!is_string($value) || preg_match('/\A(?:0|[1-9][0-9]*|-[1-9][0-9]*)\z/D', $value) !== 1) throw new VsWalletReadFailure();
    $negative = $value[0] === '-';
    $digits = $negative ? substr($value, 1) : $value;
    $maximum = $negative ? '9223372036854775808' : '9223372036854775807';
    if (strlen($digits) > strlen($maximum) || (strlen($digits) === strlen($maximum) && strcmp($digits, $maximum) > 0)) throw new VsWalletReadFailure();
    return $value;
}
function vsWalletReadRub(string $kopecks): string {
    $kopecks = vsWalletReadKop($kopecks);
    $negative = $kopecks[0] === '-';
    $digits = str_pad($negative ? substr($kopecks, 1) : $kopecks, 3, '0', STR_PAD_LEFT);
    return ($negative ? '-' : '') . substr($digits, 0, -2) . '.' . substr($digits, -2);
}
function vsWalletReadAccounts(int $uid): array {
    if ($uid < 1 || PHP_INT_SIZE < 8) throw new VsWalletReadFailure();
    // At most two account types are supported. A third/unknown type or duplicate is an explicit failure.
    $statement = db()->prepare('SELECT /*+ MAX_EXECUTION_TIME(2000) */ type, balance_kop, frozen FROM vs_wallet_accounts WHERE user_id = ? ORDER BY type LIMIT 3');
    if (!$statement || $statement->execute([$uid]) !== true) throw new VsWalletReadFailure();
    $rows = $statement->fetchAll(PDO::FETCH_ASSOC);
    if (!is_array($rows) || count($rows) > 2) throw new VsWalletReadFailure();
    $accounts = [];
    foreach ($rows as $row) {
        if (!is_array($row) || !isset($row['type']) || !array_key_exists('balance_kop', $row) || !array_key_exists('frozen', $row)
            || !in_array($row['type'], ['main', 'advance_result'], true) || isset($accounts[$row['type']])
            || !in_array($row['frozen'], [0, 1, '0', '1'], true)) throw new VsWalletReadFailure();
        $kop = vsWalletReadKop($row['balance_kop']);
        $accounts[$row['type']] = ['balance' => vsWalletReadRub($kop), 'balance_kop' => $kop,
            'frozen' => $row['frozen'] === 1 || $row['frozen'] === '1', 'account_exists' => true];
    }
    return $accounts;
}
function vsWalletSummaryRespond(int $status, array $data): void {
    $json = json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store, private');
    header('Pragma: no-cache');
    header('X-Content-Type-Options: nosniff');
    header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");
    echo $json; exit;
}
function vsWalletSummaryError(int $status, string $code, string $message): void {
    vsWalletSummaryRespond($status, ['error' => ['code' => $code, 'message' => $message, 'details' => (object)[]]]);
}

if (parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH) !== '/api/v7/wallet') {
    vsWalletSummaryError(404, 'NOT_FOUND', 'Ресурс не найден');
}
if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') {
    header('Allow: GET'); vsWalletSummaryError(405, 'METHOD', 'Разрешён только просмотр кошелька');
}
if ($_GET !== []) vsWalletSummaryError(400, 'BAD_QUERY', 'Параметры запроса не поддерживаются');
try {
    $uid = currentUserId();
    if (!is_int($uid) || $uid < 1) vsWalletSummaryError(401, 'AUTH', 'Войдите в личный кабинет');
    $accounts = vsWalletReadAccounts($uid);
    $bonus = vsBonusReadSummary($uid);
    $soon = $bonus['expiring_soon']; $nearest = null;
    // The existing wallet text names one date. The window total must never be labelled with its first day.
    if ($soon !== null) {
        $part = $soon['parts'][0] ?? null;
        if (!is_array($part) || !isset($part['amount'], $part['amount_kop'], $part['date'])) throw new VsWalletReadFailure();
        $nearest = ['amount' => $part['amount'], 'amount_kop' => $part['amount_kop'], 'date' => $part['date']];
    }
    // A successful query with no main account is a known absence, never an exception converted to zero.
    $main = $accounts['main'] ?? ['balance' => '0.00', 'balance_kop' => '0', 'frozen' => false, 'account_exists' => false];
    $summary = ['schema' => 'wallet-summary/v1', 'money' => $main['balance'], 'money_kop' => $main['balance_kop'],
        'frozen' => $main['frozen'], 'account_exists' => $main['account_exists'],
        'bonus' => ['balance' => $bonus['balance'], 'balance_kop' => $bonus['balance_kop'], 'expiring' => $nearest, 'expiring_soon' => $soon],
        'advance_result' => $accounts['advance_result'] ?? null];
} catch (VsBonusReadFailure $error) {
    vsWalletSummaryError($error->http, $error->publicCode, 'Бонусные данные сейчас недоступны. Попробуйте позже.');
} catch (Throwable $error) {
    error_log('wallet summary: ' . get_class($error));
    vsWalletSummaryError(503, 'WALLET_SUMMARY_UNAVAILABLE', 'Данные кошелька сейчас недоступны. Попробуйте позже.');
}
vsWalletSummaryRespond(200, $summary);
