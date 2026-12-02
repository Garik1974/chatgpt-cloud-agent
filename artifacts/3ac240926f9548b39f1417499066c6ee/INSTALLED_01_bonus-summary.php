<?php
/** GET /api/v7/bonus/summary: authenticated own-lot projection, no financial or notification writes. */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/bonus/VsBonusRead.php';

function vsBonusSummaryRespond(int $status, array $data): void {
    $json = json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store, private');
    header('Pragma: no-cache');
    header('X-Content-Type-Options: nosniff');
    header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");
    echo $json; exit;
}
function vsBonusSummaryError(int $status, string $code, string $message): void {
    vsBonusSummaryRespond($status, ['error' => ['code' => $code, 'message' => $message, 'details' => (object)[]]]);
}

if (parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH) !== '/api/v7/bonus/summary') {
    vsBonusSummaryError(404, 'NOT_FOUND', 'Ресурс не найден');
}
if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') {
    header('Allow: GET'); vsBonusSummaryError(405, 'METHOD', 'Разрешён только просмотр бонусов');
}
// The actor is always the existing website session. No target-user/filter/operation is accepted from a request.
if ($_GET !== []) vsBonusSummaryError(400, 'BAD_QUERY', 'Параметры запроса не поддерживаются');
try {
    $uid = currentUserId();
    if (!is_int($uid) || $uid < 1) vsBonusSummaryError(401, 'AUTH', 'Войдите в личный кабинет');
    $summary = vsBonusReadSummary($uid);
} catch (VsBonusReadFailure $error) {
    vsBonusSummaryError($error->http, $error->publicCode,
        $error->publicCode === 'BONUS_SUMMARY_TOO_LARGE' ? 'Слишком большой объём бонусных данных для одного ответа' : 'Бонусные данные сейчас недоступны. Попробуйте позже.');
} catch (Throwable $error) {
    error_log('bonus summary: ' . get_class($error));
    vsBonusSummaryError(503, 'BONUS_SUMMARY_UNAVAILABLE', 'Бонусные данные сейчас недоступны. Попробуйте позже.');
}
vsBonusSummaryRespond(200, $summary);
