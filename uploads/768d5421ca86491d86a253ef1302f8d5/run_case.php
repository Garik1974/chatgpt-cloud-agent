<?php
/** CLI-only synthetic harness. No production dependencies are loaded. */
declare(strict_types=1);
$fixture = json_decode((string)file_get_contents($argv[1]), true, 512, JSON_THROW_ON_ERROR);
$root = (string)$argv[2];
$target = (string)($fixture['target'] ?? 'api');
$GLOBALS['fixture'] = $fixture;
$GLOBALS['trace'] = [];
$GLOBALS['queries'] = [];
$GLOBALS['fixture_db'] = null;
$GLOBALS['response_kind'] = null;
$GLOBALS['case_started_utc'] = gmdate('Y-m-d H:i:s');
$_GET = $fixture['get'] ?? [];
$_SERVER['DOCUMENT_ROOT'] = $root;
$_SERVER['REQUEST_URI'] = $target === 'page' ? '/admin/payments.php' : '/api/v7/admin-payments';
if (!array_key_exists('method', $fixture) || $fixture['method'] !== null) $_SERVER['REQUEST_METHOD'] = $fixture['method'] ?? 'GET';
else unset($_SERVER['REQUEST_METHOD']);
$_SERVER['REMOTE_ADDR'] = '127.0.0.1';
session_save_path($root . '/sessions');
ini_set('log_errors', '1');
ob_start();
register_shutdown_function(function (): void {
    $body = (string)ob_get_contents();
    ob_end_clean();
    echo json_encode([
        'status' => http_response_code() ?: 200,
        'body_b64' => base64_encode($body),
        'trace' => $GLOBALS['trace'],
        'queries' => $GLOBALS['queries'],
        'response_kind' => $GLOBALS['response_kind'],
        'fatal' => error_get_last(),
        'started_utc' => $GLOBALS['case_started_utc'],
        'ended_utc' => gmdate('Y-m-d H:i:s'),
    ], JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
});
require $root . ($target === 'page' ? '/admin/payments.php' : '/api/v7/admin-payments.php');
