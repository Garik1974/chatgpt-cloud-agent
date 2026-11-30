<?php
/** Isolated helper harness. Usage: php vault_original_pdf.php <candidate-root> <work-dir>. */
declare(strict_types=1);
date_default_timezone_set('UTC');
ini_set('display_errors', '0');
if ($argc !== 3 || !class_exists('PDO')) {
    echo json_encode(['schema' => 'viksale-ap008-original-pdf-vault-tests/v1', 'status' => 'BLOCKED', 'reason' => $argc !== 3 ? 'ARGUMENTS' : 'PDO_CLASS_UNAVAILABLE']) . "\n";
    exit(2);
}
$candidate = realpath($argv[1]); $work = realpath($argv[2]);
if ($candidate === false || $work === false || !is_dir($work)) throw new RuntimeException('TEST_ROOT_UNAVAILABLE');
$source = $candidate . '/source/lib/owner/VsOwnerVault.php'; $sourceBytes = file_get_contents($source);
if ($sourceBytes === false) throw new RuntimeException('CANDIDATE_UNAVAILABLE');
$base = $work . '/vault_synthetic_' . bin2hex(random_bytes(5));
foreach ([$base, $base . '/include', $base . '/web', $base . '/private', $base . '/private/202611'] as $dir) {
    if (!mkdir($dir, 0700)) throw new RuntimeException('SYNTHETIC_DIRECTORY_FAILURE');
}
$core = <<<'PHP'
<?php
declare(strict_types=1);
class VsOwnerFail extends RuntimeException {
    public string $reason;
    public function __construct(string $reason, string $msg = '') { $this->reason = $reason; parent::__construct($msg !== '' ? $msg : $reason); }
}
function vs64VaultKey(): string {
    $GLOBALS['vault_test_key_calls']++;
    if ($GLOBALS['vault_test_key_fail']) throw new VsOwnerFail('CONFIG', 'SYNTHETIC_SECRET_MUST_NOT_ESCAPE');
    return str_repeat("\x7a", 32);
}
function vs64Db(): PDO { return $GLOBALS['vault_test_db']; }
function vs64Dir(): string { throw new RuntimeException('FORBIDDEN_DIRECTORY_CREATOR'); }
function vsdOA(array $a, string $module, string $act, string $what): void {
    $GLOBALS['vault_test_owner_audit'][] = [$a['id'], $module, $act, $what];
}
PHP;
file_put_contents($base . '/include/VsOwnerCore.php', $core);
file_put_contents($base . '/include/VsOwnerVault.php', $sourceBytes);
$GLOBALS['vault_test_key_calls'] = 0; $GLOBALS['vault_test_key_fail'] = false; $GLOBALS['vault_test_owner_audit'] = [];
require $base . '/include/VsOwnerVault.php';

class VaultSyntheticStatement extends PDOStatement {
    public VaultSyntheticPDO $owner; public int $index;
    public function __construct(VaultSyntheticPDO $owner, int $index) { $this->owner = $owner; $this->index = $index; }
    public function execute(?array $params = null): bool {
        $this->owner->executions[] = $params;
        if ($this->owner->failAt === 'throw_' . $this->index) throw new RuntimeException('SYNTHETIC_SQL_MUST_NOT_ESCAPE');
        if ($this->owner->failAt === 'transaction_' . $this->index) $this->owner->active = true;
        return $this->owner->failAt !== 'execute_' . $this->index;
    }
    public function rowCount(): int { return $this->owner->failAt === 'count_' . $this->index ? 0 : 1; }
}
class VaultSyntheticPDO extends PDO {
    public bool $active = false; public string $failAt = ''; public array $prepares = []; public array $executions = [];
    public function __construct() {}
    public function inTransaction(): bool { return $this->active; }
    public function prepare(string $query, array $options = []): PDOStatement|false {
        $this->prepares[] = $query; $i = count($this->prepares);
        return $this->failAt === 'prepare_' . $i ? false : new VaultSyntheticStatement($this, $i);
    }
}
function vaultAssert(bool $value, string $label): void { if (!$value) throw new RuntimeException($label); }
$cases = [];
function vaultCase(string $id, callable $call, ?string $reason = null): void {
    global $cases;
    ob_start(); $observed = null; $failure = null;
    try { $call(); } catch (VsOwnerFail $e) {
        $observed = $e->reason;
        if ($e->getMessage() !== 'Исходный PDF недоступен') $failure = 'NON_NEUTRAL_ERROR';
    } catch (Throwable $e) { $failure = get_class($e) . ':' . $e->getMessage(); }
    $output = ob_get_clean();
    if ($output !== '') $failure = 'UNEXPECTED_BODY_OUTPUT';
    $ok = $failure === null && $observed === $reason;
    $cases[] = ['id' => $id, 'status' => $ok ? 'PASS' : 'FAIL', 'expected_reason' => $reason, 'observed_reason' => $observed, 'failure' => $failure];
}
function vaultBlocked(string $id, string $reason): void {
    global $cases; $cases[] = ['id' => $id, 'status' => 'BLOCKED', 'reason' => $reason];
}
function vaultRow(array $change = []): array {
    return array_replace(['id' => '17', 'files_json' => json_encode([
        ['slot' => 'main', 'type' => 'pdf', 'path' => '202611/' . str_repeat('a', 32) . '.enc', 'pages' => 1],
        ['slot' => 'side2', 'type' => 'pdf', 'path' => '202611/' . str_repeat('b', 32) . '.enc', 'pages' => 1]
    ]), 'image_until' => '2027-12-01 00:00:00', 'keep_until' => '2028-12-01 00:00:00', 'legal_hold' => '0'], $change);
}
$now = 1796058000; // 2026-11-30 17:00:00 UTC, only a synthetic selector clock.
$selected = vs64OriginalPdfSelect(vaultRow(), 17, 'main', $now);
$_SERVER['DOCUMENT_ROOT'] = $base . '/web'; $_SERVER['REMOTE_ADDR'] = '192.0.2.10';
putenv('VS_OWNER_DIR=' . $base . '/private');

vaultCase('INPUT_CANONICAL_MAIN_SIDE2', function (): void {
    vaultAssert(vs64OriginalPdfInput(['action' => 'vault_original_pdf', 'id' => '17', 'slot' => 'main']) === ['id' => 17, 'slot' => 'main'], 'MAIN_SELECTION');
    vaultAssert(vs64OriginalPdfInput(['id' => '17', 'slot' => 'side2'])['slot'] === 'side2', 'SIDE2_SELECTION');
});
$badIds = ['array' => [], 'null' => null, 'empty' => '', 'zero' => '0', 'leading_zero' => '017', 'negative' => '-1', 'plus' => '+1',
    'space' => ' 17', 'newline' => "17\n", 'exponent' => '1e2', 'decimal' => '17.0', 'int' => 17, 'float' => 17.0, 'bool' => true, 'overflow' => '9007199254740992'];
foreach ($badIds as $label => $value) vaultCase('INPUT_BAD_ID_' . $label, fn() => vs64OriginalPdfInput(['id' => $value, 'slot' => 'main']), 'BAD_IDS');
foreach (['missing' => null, 'array' => [], 'empty' => '', 'unknown' => 'back', 'xml' => 'xml', 'sig' => 'sig'] as $label => $value) {
    vaultCase('INPUT_BAD_SLOT_' . $label, fn() => vs64OriginalPdfInput(['id' => '17', 'slot' => $value]), 'BAD_INPUT');
}
foreach (['path', 'url', 'file', 'key', 'name', 'format', 'other'] as $parameter) {
    vaultCase('INPUT_EXTRA_' . $parameter, fn() => vs64OriginalPdfInput(['id' => '17', 'slot' => 'main', $parameter => 'unused']), 'BAD_INPUT');
}
vaultCase('INPUT_MAX_SAFE_ID', function (): void {
    $maximum = PHP_INT_SIZE >= 8 ? '9007199254740991' : (string)PHP_INT_MAX;
    vaultAssert((string)vs64OriginalPdfInput(['id' => $maximum, 'slot' => 'main'])['id'] === $maximum, 'MAX_ID_EXACT');
});
vaultCase('META_TWO_SLOTS', function () use ($now): void {
    $a = vs64OriginalPdfSelect(vaultRow(), 17, 'main', $now); $b = vs64OriginalPdfSelect(vaultRow(), 17, 'side2', $now);
    vaultAssert($a['path'] !== $b['path'] && $a['slot'] === 'main' && $b['slot'] === 'side2', 'DISTINCT_SELECTION');
});
foreach (['sql_null' => null, 'empty_list' => '[]'] as $label => $value) {
    vaultCase('META_ABSENT_' . $label, fn() => vs64OriginalPdfSelect(vaultRow(['files_json' => $value]), 17, 'main', $now), 'NOT_FOUND');
}
foreach (['empty' => '', 'json_null' => 'null', 'object' => '{}', 'scalar' => '7', 'invalid' => '[', 'member_scalar' => '[1]',
    'member_null' => '[null]', 'member_list' => '[[]]', 'member_missing' => '[{"slot":"main"}]'] as $label => $value) {
    vaultCase('META_MALFORMED_' . $label, fn() => vs64OriginalPdfSelect(vaultRow(['files_json' => $value]), 17, 'main', $now), 'VAULT_ORIGINAL_UNAVAILABLE');
}
$goodFiles = json_decode(vaultRow()['files_json'], true);
foreach (['duplicate_main' => array_merge($goodFiles, [$goodFiles[0]]), 'duplicate_other' => array_merge($goodFiles, [$goodFiles[1]]),
    'unknown_slot' => [array_replace($goodFiles[0], ['slot' => 'unknown'])], 'unknown_type' => [array_replace($goodFiles[0], ['type' => 'html'])],
    'bad_path' => [array_replace($goodFiles[0], ['path' => '../outside.enc'])], 'numeric_path' => [array_replace($goodFiles[0], ['path' => 1])]] as $label => $files) {
    vaultCase('META_INVALID_' . $label, fn() => vs64OriginalPdfSelect(vaultRow(['files_json' => json_encode($files)]), 17, 'main', $now), 'VAULT_ORIGINAL_UNAVAILABLE');
}
vaultCase('META_OTHER_TYPE', fn() => vs64OriginalPdfSelect(vaultRow(['files_json' => json_encode([array_replace($goodFiles[0], ['type' => 'webp'])])]), 17, 'main', $now), 'NOT_FOUND');
vaultCase('META_CASE_ID_MISMATCH', fn() => vs64OriginalPdfSelect(vaultRow(['id' => '18']), 17, 'main', $now), 'VAULT_ORIGINAL_UNAVAILABLE');
foreach (['image_until', 'keep_until'] as $deadline) {
    vaultCase('TIME_EXACT_' . $deadline, fn() => vs64OriginalPdfSelect(vaultRow([$deadline => gmdate('Y-m-d H:i:s', $now)]), 17, 'main', $now), 'NOT_FOUND');
    vaultCase('TIME_MALFORMED_' . $deadline, fn() => vs64OriginalPdfSelect(vaultRow([$deadline => '2027-02-30 00:00:00']), 17, 'main', $now), 'VAULT_ORIGINAL_UNAVAILABLE');
}
vaultCase('TIME_IMAGE_NULL', fn() => vs64OriginalPdfSelect(vaultRow(['image_until' => null]), 17, 'main', $now), 'NOT_FOUND');
vaultCase('TIME_KEEP_NULL', fn() => vs64OriginalPdfSelect(vaultRow(['keep_until' => null]), 17, 'main', $now), 'VAULT_ORIGINAL_UNAVAILABLE');
vaultCase('TIME_HOLD_EXEMPTION', fn() => vs64OriginalPdfSelect(vaultRow(['image_until' => null, 'keep_until' => '2020-01-01 00:00:00', 'legal_hold' => 1]), 17, 'main', $now));
vaultCase('TIME_HOLD_BOOL_REJECTED', fn() => vs64OriginalPdfSelect(vaultRow(['legal_hold' => true]), 17, 'main', $now), 'VAULT_ORIGINAL_UNAVAILABLE');
vaultCase('TIME_HOLD_BAD_DATE_REJECTED', fn() => vs64OriginalPdfSelect(vaultRow(['image_until' => 'bad', 'legal_hold' => 1]), 17, 'main', $now), 'VAULT_ORIGINAL_UNAVAILABLE');
vaultCase('RECHECK_UNCHANGED', fn() => vs64OriginalPdfRecheck($selected, vaultRow(['id' => 17, 'legal_hold' => 0]), $now));
vaultCase('RECHECK_CHANGED_METADATA', fn() => vs64OriginalPdfRecheck($selected, vaultRow(['files_json' => vaultRow()['files_json'] . ' ']), $now), 'VAULT_ORIGINAL_UNAVAILABLE');
vaultCase('RECHECK_CHANGED_HOLD', fn() => vs64OriginalPdfRecheck($selected, vaultRow(['legal_hold' => 1]), $now), 'VAULT_ORIGINAL_UNAVAILABLE');
vaultCase('RECHECK_EXPIRED', fn() => vs64OriginalPdfRecheck($selected, vaultRow(), strtotime('2027-12-01T00:00:00Z')), 'NOT_FOUND');

$actor = ['id' => 3, 'role' => 'owner'];
function vaultLogDb(string $fail = '', bool $active = false): VaultSyntheticPDO {
    $db = new VaultSyntheticPDO(); $db->failAt = $fail; $db->active = $active; $GLOBALS['vault_test_db'] = $db; $GLOBALS['vault_test_owner_audit'] = []; return $db;
}
vaultCase('LOG_CONFIRMED_AND_SHARED_QUOTA', function () use ($actor): void {
    $db = vaultLogDb(); vs64OriginalPdfLog(17, $actor, 'side2');
    vaultAssert(count($db->prepares) === 2 && count($db->executions) === 2, 'TWO_INSERTS');
    vaultAssert($db->executions[0][3] === 'pdf' && $db->executions[1][2] === 'vault_pdf', 'SHARED_ACTIONS');
    vaultAssert($db->executions[0][4] === 'подготовлен исходный PDF к выдаче, слот side2', 'PREPARED_NOT_DELIVERED');
    vaultAssert($db->executions[1][3] === 'дело ВС-64-000017: ' . $db->executions[0][4], 'TECHNICAL_CASE_LINK');
    vaultAssert(count($GLOBALS['vault_test_owner_audit']) === 1, 'INHERITED_OWNER_AUDIT_CALLED');
});
foreach (['prepare_1', 'execute_1', 'count_1', 'throw_1', 'prepare_2', 'execute_2', 'count_2', 'throw_2', 'transaction_1', 'transaction_2'] as $fail) {
    vaultCase('LOG_FAILURE_' . $fail, function () use ($actor, $fail): void {
        $db = vaultLogDb($fail);
        try { vs64OriginalPdfLog(17, $actor, 'main'); }
        finally { vaultAssert(count($GLOBALS['vault_test_owner_audit']) === 0, 'NO_GLOBAL_SUCCESS_AFTER_REQUIRED_FAILURE'); }
    }, 'VAULT_ORIGINAL_UNAVAILABLE');
}
vaultCase('LOG_EXISTING_TRANSACTION', function () use ($actor): void {
    $db = vaultLogDb('', true);
    try { vs64OriginalPdfLog(17, $actor, 'main'); }
    finally { vaultAssert($db->prepares === [] && $db->executions === [], 'NO_INSERT_IN_FOREIGN_TRANSACTION'); }
}, 'VAULT_ORIGINAL_UNAVAILABLE');
foreach (['missing_id' => ['role' => 'owner'], 'zero' => ['id' => 0, 'role' => 'owner'], 'float' => ['id' => 3.1, 'role' => 'owner'],
    'wrong_role' => ['id' => 3, 'role' => 'admin']] as $label => $badActor) {
    vaultCase('LOG_ACTOR_' . $label, function () use ($badActor): void {
        $db = vaultLogDb();
        try { vs64OriginalPdfLog(17, $badActor, 'main'); }
        finally { vaultAssert($db->prepares === [], 'NO_INVALID_ACTOR_INSERT'); }
    }, 'VAULT_ORIGINAL_UNAVAILABLE');
}

$file = $base . '/private/' . $selected['path']; file_put_contents($file, 'probe');
$probeHandle = fopen($file, 'rb'); $lstat = lstat($file); $fstat = fstat($probeHandle); fclose($probeHandle);
$identity = is_array($lstat) && is_array($fstat) && isset($lstat['ino'], $fstat['ino']) && is_int($lstat['ino']) && $lstat['ino'] > 0 && $lstat['dev'] === $fstat['dev'] && $lstat['ino'] === $fstat['ino'];
$sodium = function_exists('sodium_crypto_secretstream_xchacha20poly1305_init_push') && function_exists('sodium_crypto_secretstream_xchacha20poly1305_pull');
$platform = ['php_version' => PHP_VERSION, 'os_family' => PHP_OS_FAMILY, 'integer_bytes' => PHP_INT_SIZE, 'sodium_available' => $sodium,
    'sodium_version' => defined('SODIUM_LIBRARY_VERSION') ? SODIUM_LIBRARY_VERSION : null, 'positive_matching_inode' => $identity,
    'synthetic_lstat_identity' => ['dev' => $lstat['dev'] ?? null, 'ino' => $lstat['ino'] ?? null], 'synthetic_fstat_identity' => ['dev' => $fstat['dev'] ?? null, 'ino' => $fstat['ino'] ?? null]];
if (!$identity || !$sodium) {
    vaultBlocked('PHYSICAL_READER_SUITE', !$identity ? 'PLATFORM_FILE_IDENTITY_UNAVAILABLE_FAIL_CLOSED' : 'SODIUM_UNAVAILABLE');
    vaultCase('PHYSICAL_READER_UNAVAILABLE_IS_NEUTRAL', fn() => vs64OriginalPdfRead($selected), 'VAULT_ORIGINAL_UNAVAILABLE');
} else {
    $plain = "%PDF-1.7\n% synthetic helper fixture\n\0\xff\r\n%%EOF\n";
    $cipher = vs64SealBytes($plain, 'pdf');
    $put = function (string $blob) use ($file): void { vaultAssert(file_put_contents($file, $blob) === strlen($blob), 'FIXTURE_WRITE'); clearstatcache(true, $file); };
    vaultCase('READ_EXACT_PDF_BYTES', function () use ($put, $cipher, $plain, $selected): void { $put($cipher); vaultAssert(vs64OriginalPdfRead($selected) === $plain, 'EXACT_ORIGINAL_BYTES'); });
    foreach (['traversal' => '../outside.enc', 'absolute' => '/tmp/outside.enc', 'url' => 'https://example.invalid/a.enc', 'nul' => "202611/\0.enc", 'upper_hex' => '202611/' . str_repeat('A', 32) . '.enc'] as $label => $path) {
        vaultCase('READ_BAD_PATH_' . $label, fn() => vs64OriginalPdfRead(array_replace($selected, ['path' => $path])), 'VAULT_ORIGINAL_UNAVAILABLE');
    }
    vaultCase('READ_MISSING_FILE', function () use ($file, $selected): void { unlink($file); vs64OriginalPdfRead($selected); }, 'NOT_FOUND');
    vaultCase('READ_MISSING_ROOT_NO_CREATION', function () use ($base, $selected): void {
        $absent = $base . '/absent'; putenv('VS_OWNER_DIR=' . $absent);
        try { vs64OriginalPdfRead($selected); } finally { putenv('VS_OWNER_DIR=' . $base . '/private'); vaultAssert(!file_exists($absent), 'NO_MKDIR'); }
    }, 'VAULT_ORIGINAL_UNAVAILABLE');
    vaultCase('READ_ROOT_WITHIN_WEB_DENIED', function () use ($base, $selected): void {
        putenv('VS_OWNER_DIR=' . $base . '/web');
        try { vs64OriginalPdfRead($selected); } finally { putenv('VS_OWNER_DIR=' . $base . '/private'); }
    }, 'VAULT_ORIGINAL_UNAVAILABLE');
    vaultCase('READ_TARGET_DIRECTORY_DENIED', function () use ($file, $selected): void {
        mkdir($file);
        try { vs64OriginalPdfRead($selected); } finally { rmdir($file); }
    }, 'VAULT_ORIGINAL_UNAVAILABLE');
    $outside = $base . '/outside.enc'; file_put_contents($outside, $cipher);
    if (@symlink($outside, $file)) {
        vaultCase('READ_TARGET_SYMLINK_DENIED', fn() => vs64OriginalPdfRead($selected), 'VAULT_ORIGINAL_UNAVAILABLE'); unlink($file);
        rename($base . '/private/202611', $base . '/month-moved');
        if (@symlink($base . '/month-moved', $base . '/private/202611')) {
            vaultCase('READ_MONTH_SYMLINK_DENIED', fn() => vs64OriginalPdfRead($selected), 'VAULT_ORIGINAL_UNAVAILABLE'); unlink($base . '/private/202611');
        } else vaultBlocked('READ_MONTH_SYMLINK_DENIED', 'SYMLINK_CREATION_UNAVAILABLE');
        rename($base . '/month-moved', $base . '/private/202611');
    } else vaultBlocked('READ_SYMLINK_DENIALS', 'SYMLINK_CREATION_UNAVAILABLE');
    $corrupt = $cipher; $corrupt[strlen($corrupt) - 1] = chr(ord($corrupt[strlen($corrupt) - 1]) ^ 1);
    foreach (['auth' => $corrupt, 'truncated' => substr($cipher, 0, -1), 'tail' => $cipher . 'x', 'header' => 'WRONG' . substr($cipher, 5),
        'empty_pdf' => vs64SealBytes('', 'pdf'), 'not_pdf' => vs64SealBytes('synthetic text', 'pdf')] as $label => $blob) {
        vaultCase('READ_CRYPTO_' . $label, function () use ($put, $blob, $selected): void { $put($blob); vs64OriginalPdfRead($selected); }, 'VAULT_ORIGINAL_UNAVAILABLE');
    }
    vaultCase('READ_KEY_FAILURE_NEUTRAL', function () use ($put, $cipher, $selected): void {
        $put($cipher); $GLOBALS['vault_test_key_fail'] = true;
        try { vs64OriginalPdfRead($selected); } finally { $GLOBALS['vault_test_key_fail'] = false; }
    }, 'VAULT_ORIGINAL_UNAVAILABLE');
    vaultCase('READ_CIPHERTEXT_OVER_LIMIT', function () use ($put, $selected): void { $put(str_repeat('x', 10489150)); vs64OriginalPdfRead($selected); }, 'TOO_BIG');
    vaultCase('READ_PLAINTEXT_LIMIT_EXACT', function () use ($put, $selected): void {
        $pdf = '%PDF-' . str_repeat('x', 10485760 - 5); $encoded = vs64SealBytes($pdf, 'pdf');
        vaultAssert(strlen($encoded) === 10489149, 'CANONICAL_CIPHER_LIMIT'); $put($encoded); unset($encoded);
        vaultAssert(vs64OriginalPdfRead($selected) === $pdf, 'EXACT_MAXIMUM_PLAINTEXT');
    });
    vaultCase('READ_PLAINTEXT_OVER_LIMIT', function () use ($put, $selected): void {
        $pdf = '%PDF-' . str_repeat('x', 10485761 - 5); [$state, $header] = sodium_crypto_secretstream_xchacha20poly1305_init_push(str_repeat("\x7a", 32));
        $frame = sodium_crypto_secretstream_xchacha20poly1305_push($state, $pdf, '', SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL);
        $put("VS64\x01" . $header . pack('N', strlen($frame)) . $frame); unset($pdf, $frame); vs64OriginalPdfRead($selected);
    }, 'TOO_BIG');
}

$counts = ['PASS' => 0, 'FAIL' => 0, 'BLOCKED' => 0]; foreach ($cases as $case) $counts[$case['status']]++;
$result = ['schema' => 'viksale-ap008-original-pdf-vault-tests/v1', 'status' => $counts['FAIL'] ? 'FAIL' : ($counts['BLOCKED'] ? 'BLOCKED' : 'PASS'),
    'proof_class' => 'ISOLATED_SYNTHETIC_PHP_ONLY', 'source' => ['path' => 'source/lib/owner/VsOwnerVault.php', 'size_bytes' => strlen($sourceBytes), 'sha256' => hash('sha256', $sourceBytes)],
    'stub_core_sha256' => hash('sha256', $core), 'platform' => $platform, 'passed' => $counts['PASS'], 'failed' => $counts['FAIL'], 'blocked' => $counts['BLOCKED'], 'total' => count($cases), 'cases' => $cases,
    'scope' => ['real_keys' => false, 'real_pdfs' => false, 'real_cases' => false, 'database_connection' => false, 'network' => false, 'site_writes' => false, 'live_acceptance' => false],
    'remaining' => ['Concurrent filesystem substitution during fread was not deterministically exercised.', 'No real MySQL transaction/rowCount behavior, global owner audit, web-PHP or browser acceptance.']];
function vaultRemoveSynthetic(string $path): void {
    if (is_link($path) || !is_dir($path)) { unlink($path); return; }
    foreach (scandir($path) as $name) if ($name !== '.' && $name !== '..') vaultRemoveSynthetic($path . '/' . $name);
    rmdir($path);
}
vaultRemoveSynthetic($base); putenv('VS_OWNER_DIR');
echo json_encode($result, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT | JSON_THROW_ON_ERROR) . "\n";
exit($result['status'] === 'PASS' ? 0 : ($result['status'] === 'BLOCKED' ? 2 : 1));
