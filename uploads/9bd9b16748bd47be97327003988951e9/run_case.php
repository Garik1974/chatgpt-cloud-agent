<?php
/** Exact full endpoint/Vault in an isolated document root with synthetic dependencies only. */
declare(strict_types=1);
$fixture = json_decode((string)file_get_contents($argv[1]), true, 512, JSON_THROW_ON_ERROR);
$root = (string)$argv[2];
$GLOBALS['fixture'] = $fixture; $GLOBALS['trace'] = []; $GLOBALS['queries'] = []; $GLOBALS['writes'] = [];
$GLOBALS['fixture_db'] = null; $GLOBALS['response_kind'] = null;
$_GET = $fixture['get'] ?? ['action' => 'vault_search', 'no' => '123'];
if (isset($fixture['invalid_utf8_key'])) $_GET[$fixture['invalid_utf8_key']] = base64_decode('/w==');
$_SERVER['DOCUMENT_ROOT'] = $root; $_SERVER['REQUEST_URI'] = '/api/v7/admin/owner'; $_SERVER['REMOTE_ADDR'] = '127.0.0.1';
if (!array_key_exists('method', $fixture) || $fixture['method'] !== null) $_SERVER['REQUEST_METHOD'] = $fixture['method'] ?? 'GET';
else unset($_SERVER['REQUEST_METHOD']);
session_save_path($root . '/sessions');
ini_set('log_errors', '1');
set_exception_handler(function (Throwable $e): void {
    if ($e instanceof VslFail) vslErr(409, 'SYNTHETIC_FRAMEWORK');
    throw $e;
});
ob_start();
register_shutdown_function(function (): void {
    $body = (string)ob_get_contents(); ob_end_clean();
    echo json_encode(['status' => http_response_code() ?: 200, 'body_b64' => base64_encode($body), 'response_kind' => $GLOBALS['response_kind'],
        'trace' => $GLOBALS['trace'], 'queries' => $GLOBALS['queries'], 'writes' => $GLOBALS['writes'], 'fatal' => error_get_last()], JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
});
if (($fixture['target'] ?? 'api') === 'api') require $root . '/api/v7/admin-owner.php';
else {
    require $root . '/api/v7/_lk_common.php'; require $root . '/lib/owner/' . (($fixture['target'] ?? '') === 'baseline_pair' ? 'VsOwnerVaultBaseline.php' : 'VsOwnerVault.php');
    try {
        $query = $fixture['query'] ?? [];
        if (isset($fixture['invalid_utf8_key'])) $query[$fixture['invalid_utf8_key']] = base64_decode('/w==');
        $result = match ($fixture['target']) {
            'input' => vs64VaultSearchInput($query),
            'query' => vs64VaultSearch($query),
            'baseline_pair' => ['lower' => vs64VaultSearchDateBound($fixture['day'], false), 'upper' => vs64VaultSearchDateBound($fixture['day'], true)],
            'date' => vs64VaultSearchDateBound($fixture['day'], $fixture['upper']),
            default => throw new RuntimeException('UNEXPECTED_TARGET'),
        };
        vslOk(['result' => $result]);
    } catch (VsOwnerFail $e) { vslErr($e->reason === 'BAD_INPUT' ? 422 : 503, $e->reason, $e->getMessage()); }
}
