<?php
/** Synthetic API infrastructure; no production bootstrap, cookies, CSRF secret or network. */
declare(strict_types=1);
$GLOBALS['trace'][] = ['common'];
if (!extension_loaded('mbstring')) throw new RuntimeException('REAL_MBSTRING_REQUIRED');
final class VslFail extends RuntimeException {}
function vslGet(string $key, ?array $allowed = null, string $default = ''): string {
    $v = $_GET[$key] ?? null; $v = is_string($v) ? $v : $default;
    return $allowed === null || in_array($v, $allowed, true) ? $v : $default;
}
function vslOk(array $data): void { $GLOBALS['response_kind'] = 'ok'; echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR); exit; }
function vslErr(int $http, string $code, string $message = '', array $details = []): void {
    http_response_code($http); $GLOBALS['response_kind'] = 'error';
    echo json_encode(['error' => ['code' => $code, 'message' => $message, 'details' => (object)$details]], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR); exit;
}
function vslInput(array $methods = ['POST']): array {
    $GLOBALS['trace'][] = ['input', $methods];
    if (!in_array($_SERVER['REQUEST_METHOD'] ?? '', $methods, true)) vslErr(405, 'METHOD');
    if (!empty($GLOBALS['fixture']['csrf_denied'])) vslErr(403, 'CSRF');
    if (!empty($GLOBALS['fixture']['content_type_denied'])) vslErr(415, 'BAD_JSON');
    $in = $GLOBALS['fixture']['input'] ?? [];
    if (!is_array($in)) vslErr(400, 'BAD_JSON');
    return $in;
}
function vslRate(string $name, int $id, int $max, int $window): void {
    $GLOBALS['trace'][] = ['rate', $name, $id, $max, $window];
    if (!empty($GLOBALS['fixture']['rate_denied'])) vslErr(429, 'RATE_LIMIT');
}
