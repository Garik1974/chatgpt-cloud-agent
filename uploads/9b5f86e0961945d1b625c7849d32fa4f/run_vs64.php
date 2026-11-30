<?php
declare(strict_types=1);

/* Synthetic-only protocol harness. Its independent oracle requires complete,
 * authenticated containers; no ciphertext/plaintext/key is emitted. */
$variant = (string)($argv[1] ?? '');
$expectedSha = (string)($argv[2] ?? '');
$expectedSize = (int)($argv[3] ?? -1);
$source = __DIR__ . '/lib/owner/VsOwnerVault.php';
$requiredDisabled = ['getenv', 'putenv', 'file_get_contents', 'file_put_contents', 'file', 'fopen', 'fwrite', 'fread', 'readfile', 'unlink', 'rename', 'copy', 'mkdir', 'rmdir', 'chmod', 'chown', 'chgrp', 'touch', 'tempnam', 'tmpfile', 'symlink', 'link', 'mail', 'fsockopen', 'pfsockopen', 'stream_socket_client', 'curl_init', 'exec', 'shell_exec', 'system', 'passthru', 'popen', 'proc_open', 'pcntl_exec'];

function setupFailure(string $reason): never {
    echo json_encode(['schema'=>'viksale-ap008-vs64-harness-result/v1', 'status'=>'HARNESS_SETUP_FAILED', 'reason'=>$reason], JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR), "\n";
    exit(2);
}
if (!in_array($variant, ['baseline', 'candidate'], true)) setupFailure('invalid_variant');
if (!extension_loaded('sodium')) setupFailure('real_ext_sodium_required');
if (!preg_match('/^[0-9a-f]{64}$/', $expectedSha)) setupFailure('invalid_expected_source_sha');
if (hash_file('sha256', $source) !== $expectedSha || filesize($source) !== $expectedSize) setupFailure('source_pin_mismatch');
$disabled = array_map('trim', explode(',', (string)ini_get('disable_functions')));
foreach ($requiredDisabled as $name) if (!in_array($name, $disabled, true)) setupFailure('required_disabled_function_missing:' . $name);
if (str_contains(strtoupper((string)ini_get('variables_order')), 'E')) setupFailure('environment_superglobal_enabled');
$allowedRoot = realpath(__DIR__);
if ($allowedRoot === false || realpath((string)ini_get('open_basedir')) !== $allowedRoot) setupFailure('fixture_open_basedir_required');
if (get_included_files() !== [__FILE__]) setupFailure('unexpected_preloaded_php_file');

$GLOBALS['ap008_forbidden_counts'] = ['database'=>0, 'settings'=>0, 'real_key'=>0, 'storage'=>0, 'mail'=>0, 'producer'=>0, 'environment'=>0, 'network'=>0, 'process'=>0, 'other_core'=>0];
$GLOBALS['ap008_config_stub_calls'] = 0;
$GLOBALS['ap008_config_probe_enabled'] = false;
require $source;
if (!function_exists('vs64SealBytes') || !function_exists('vs64OpenBytes')) setupFailure('subject_functions_not_loaded');
$included = get_included_files();
$expectedIncluded = [__FILE__, $source, __DIR__ . '/lib/owner/VsOwnerCore.php'];
$normalize = static fn(string $p): string => str_replace('\\', '/', (string)realpath($p));
if (array_map($normalize, $included) !== array_map($normalize, $expectedIncluded)) setupFailure('unexpected_loaded_php_file');

$cases = [];
function checkCase(string $id, string $group, string $expectation, callable $operation, ?string $expected = null, int $expectedConfigCalls = 0): void {
    global $cases;
    $warnings = []; $returned = false; $value = null; $error = null;
    $beforeForbidden = array_sum($GLOBALS['ap008_forbidden_counts']);
    $beforeConfig = $GLOBALS['ap008_config_stub_calls'];
    set_error_handler(static function(int $severity, string $message) use (&$warnings): bool {
        $warnings[] = ['severity'=>$severity, 'message'=>$message];
        return true;
    });
    ob_start();
    try { $value = $operation(); $returned = true; }
    catch (Throwable $e) { $error = $e; }
    finally { $stdout = (string)ob_get_clean(); restore_error_handler(); }
    $forbiddenDelta = array_sum($GLOBALS['ap008_forbidden_counts']) - $beforeForbidden;
    $configDelta = $GLOBALS['ap008_config_stub_calls'] - $beforeConfig;
    $reason = $error instanceof VsOwnerFail ? $error->reason : null;
    if ($expectation === 'returns_exact') {
        $semantic = $returned && is_string($value) && $value === $expected && $error === null;
    } elseif ($expectation === 'bad_file') {
        $semantic = !$returned && $error instanceof VsOwnerFail && $reason === 'BAD_FILE';
    } elseif ($expectation === 'key_error') {
        $semantic = !$returned && ($error instanceof SodiumException || ($error instanceof VsOwnerFail && $reason === 'CONFIG'));
    } elseif ($expectation === 'config_error') {
        $semantic = !$returned && $error instanceof VsOwnerFail && $reason === 'CONFIG';
    } else { throw new LogicException('unknown_oracle'); }
    $pass = $semantic && count($warnings) === 0 && strlen($stdout) === 0 && $forbiddenDelta === 0 && $configDelta === $expectedConfigCalls;
    $cases[] = [
        'id'=>$id, 'group'=>$group, 'expectation'=>$expectation, 'pass'=>$pass,
        'semantic_match'=>$semantic, 'returned'=>$returned,
        'returned_type'=>$returned ? get_debug_type($value) : null,
        'returned_bytes'=>$returned && is_string($value) ? strlen($value) : null,
        'returned_sha256'=>$returned && is_string($value) ? hash('sha256', $value) : null,
        'expected_bytes'=>$expected !== null ? strlen($expected) : null,
        'exception_class'=>$error !== null ? get_class($error) : null,
        'exception_reason'=>$reason,
        'warnings'=>$warnings, 'stdout_bytes'=>strlen($stdout),
        'forbidden_calls'=>$forbiddenDelta, 'controlled_config_stub_calls'=>$configDelta,
    ];
}

function independentContainer(array $parts, array $tags, string $key): array {
    if (count($parts) !== count($tags) || $parts === []) throw new LogicException('bad_test_fixture');
    [$state, $header] = sodium_crypto_secretstream_xchacha20poly1305_init_push($key);
    $prefix = "VS64\x01" . $header; $frames = []; $ciphertexts = [];
    foreach ($parts as $i=>$part) {
        $ciphertext = sodium_crypto_secretstream_xchacha20poly1305_push($state, $part, '', $tags[$i]);
        $ciphertexts[] = $ciphertext;
        $frames[] = pack('N', strlen($ciphertext)) . $ciphertext;
    }
    return ['blob'=>$prefix . implode('', $frames), 'prefix'=>$prefix, 'frames'=>$frames, 'ciphertexts'=>$ciphertexts, 'plain'=>implode('', $parts)];
}
function flipByte(string $bytes, int $offset): string {
    if ($offset < 0 || $offset >= strlen($bytes)) throw new LogicException('invalid_mutation_offset');
    $bytes[$offset] = chr(ord($bytes[$offset]) ^ 1);
    return $bytes;
}

// These fixed bytes are public test fixtures, never application secrets.
$key = hash('sha256', 'AP008 public synthetic VS64 key fixture version 1', true);
$wrongKey = hash('sha256', 'AP008 public synthetic WRONG key fixture version 1', true);
$pattern = ''; for ($i=0; $i<256; $i++) $pattern .= chr($i);
$data = static fn(int $length): string => substr(str_repeat($pattern, intdiv($length + 255, 256)), 0, $length);
$message = SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_MESSAGE;
$final = SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL;
$push = SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_PUSH;
$rekey = SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_REKEY;
$headerLength = 5 + SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_HEADERBYTES;
$authBytes = SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_ABYTES;

foreach ([0, 1, 255, 256, 65535, 65536, 65537, 131072, 196625] as $length) {
    $plain = $data($length);
    checkCase('encoder_roundtrip_' . $length, 'encoder_compatibility', 'returns_exact', static fn(): string => vs64OpenBytes(vs64SealBytes($plain, '', $key), $key), $plain);
}
$independentValid = [
    ['empty_final', [''], [$final]],
    ['push_message_final', ['part-a', "\0part-b", 'tail'], [$push, $message, $final]],
    ['rekey_message_final', ['part-a', "\0part-b", 'tail'], [$rekey, $message, $final]],
    ['push_rekey_final', ['part-a', 'part-b', 'tail'], [$push, $rekey, $final]],
    ['empty_intermediate_frames', ['abc', '', '', 'tail'], [$message, $push, $rekey, $final]],
    ['large_single_frame_65537', [$data(65537)], [$final]],
    ['large_single_frame_131089', [$data(131089)], [$final]],
    ['large_intermediate_frame', [$data(70001), 'tail'], [$message, $final]],
];
foreach ($independentValid as [$name, $parts, $tags]) {
    $fixture = independentContainer($parts, $tags, $key);
    checkCase('independent_' . $name, 'sodium_compatibility', 'returns_exact', static fn(): string => vs64OpenBytes($fixture['blob'], $key), $fixture['plain']);
}

$small = independentContainer(['abc'], [$final], $key);
$multi = independentContainer([$data(65536), $data(31), 'tail'], [$message, $message, $final], $key);
for ($length=0; $length<$headerLength; $length++) {
    $blob = substr($small['blob'], 0, $length);
    checkCase('truncated_header_' . $length, 'header', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}
foreach (['wrong_magic'=>"VS65\x01", 'wrong_version'=>"VS64\x02"] as $name=>$magic) {
    $blob = $magic . substr($small['blob'], 5);
    checkCase($name, 'header', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}
checkCase('complete_header_without_frame', 'completion', 'bad_file', static fn(): string => vs64OpenBytes($small['prefix'], $key));
for ($length=1; $length<=3; $length++) {
    $blob = $small['prefix'] . substr(pack('N', strlen($small['ciphertexts'][0])), 0, $length);
    checkCase('short_length_prefix_' . $length, 'length', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
    $blob2 = $multi['prefix'] . $multi['frames'][0] . substr($multi['frames'][1], 0, $length);
    checkCase('short_prefix_after_authenticated_message_' . $length, 'length', 'bad_file', static fn(): string => vs64OpenBytes($blob2, $key));
}
foreach ([0, 1, $authBytes - 1] as $length) {
    $blob = $small['prefix'] . pack('N', $length) . substr($small['ciphertexts'][0], 0, $length);
    checkCase('ciphertext_too_short_' . $length, 'length', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}
foreach ([strlen($small['ciphertexts'][0]) + 1, 2147483647, 4294967295] as $length) {
    $blob = $small['prefix'] . pack('N', $length) . $small['ciphertexts'][0];
    checkCase('declared_length_exceeds_remaining_' . $length, 'length', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}
$shortLength = strlen($small['ciphertexts'][0]) - 1;
$blob = $small['prefix'] . pack('N', $shortLength) . $small['ciphertexts'][0];
checkCase('declared_length_smaller_than_frame', 'length', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));

for ($kept=1; $kept<=2; $kept++) {
    $blob = $multi['prefix'] . implode('', array_slice($multi['frames'], 0, $kept));
    checkCase('missing_final_after_' . $kept . '_whole_messages', 'completion', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}
foreach (['message'=>$message, 'push'=>$push, 'rekey'=>$rekey] as $name=>$tag) {
    $noFinal = independentContainer(['authenticated but unfinished'], [$tag], $key);
    checkCase('no_final_single_' . $name, 'completion', 'bad_file', static fn(): string => vs64OpenBytes($noFinal['blob'], $key));
}
$emptyNoFinal = independentContainer([''], [$message], $key);
checkCase('no_final_empty_message', 'completion', 'bad_file', static fn(): string => vs64OpenBytes($emptyNoFinal['blob'], $key));
foreach ([1, 3, $authBytes, strlen($multi['ciphertexts'][2]) - 1] as $removed) {
    $blob = substr($multi['blob'], 0, -$removed);
    checkCase('truncated_final_removed_' . $removed, 'completion', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}
foreach (['one_byte'=>"\0", 'three_bytes'=>'XYZ', 'zero_length_word'=>pack('N', 0), 'another_framed_cipher'=>$small['frames'][0], 'complete_second_container'=>$small['blob']] as $name=>$tail) {
    $blob = $small['blob'] . $tail;
    checkCase('trailing_after_final_' . $name, 'completion', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}

checkCase('wrong_well_sized_key', 'authentication', 'bad_file', static fn(): string => vs64OpenBytes($multi['blob'], $wrongKey));
$blob = flipByte($multi['blob'], 5);
checkCase('tampered_sodium_header', 'authentication', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
foreach ([0, 1, 2] as $index) {
    $frames = $multi['frames']; $frames[$index] = flipByte($frames[$index], 4 + intdiv(strlen($multi['ciphertexts'][$index]), 2));
    $blob = $multi['prefix'] . implode('', $frames);
    checkCase('tampered_ciphertext_frame_' . $index, 'authentication', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}
foreach (['reordered'=>[1,0,2], 'replayed'=>[0,0,1,2], 'dropped_middle'=>[0,2], 'dropped_first'=>[1,2]] as $name=>$order) {
    $frames = []; foreach ($order as $index) $frames[] = $multi['frames'][$index];
    $blob = $multi['prefix'] . implode('', $frames);
    checkCase('sequence_' . $name, 'authentication', 'bad_file', static fn(): string => vs64OpenBytes($blob, $key));
}
foreach ([1, 31, 33] as $length) {
    $badKey = str_repeat('K', $length);
    checkCase('explicit_key_wrong_length_' . $length, 'key_error', 'key_error', static fn(): string => vs64OpenBytes($small['blob'], $badKey));
}
foreach (['valid_container'=>$small['blob'], 'malformed_container'=>'bad'] as $name=>$blob) {
    checkCase('default_key_config_failure_' . $name, 'configuration', 'config_error', static function() use ($blob): string {
        $GLOBALS['ap008_config_probe_enabled'] = true;
        try { return vs64OpenBytes($blob); }
        finally { $GLOBALS['ap008_config_probe_enabled'] = false; }
    }, null, 1);
}

$passed = count(array_filter($cases, static fn(array $r): bool => $r['pass']));
$groups = [];
foreach ($cases as $case) {
    $group = $case['group'];
    if (!isset($groups[$group])) $groups[$group] = ['total'=>0, 'passed'=>0, 'failed'=>0];
    $groups[$group]['total']++;
    $groups[$group][$case['pass'] ? 'passed' : 'failed']++;
}
$forbiddenTotal = array_sum($GLOBALS['ap008_forbidden_counts']);
$complete = $forbiddenTotal === 0 && $GLOBALS['ap008_config_stub_calls'] === 2;
$status = !$complete ? 'HARNESS_SAFETY_FAILURE' : ($variant === 'baseline' ? 'BASELINE_OBSERVED' : ($passed === count($cases) ? 'PASS' : 'FAIL'));
$report = [
    'schema'=>'viksale-ap008-vs64-harness-result/v1', 'status'=>$status, 'variant'=>$variant,
    'source'=>['size_bytes'=>filesize($source), 'sha256'=>hash_file('sha256', $source)],
    'harness'=>['size_bytes'=>filesize(__FILE__), 'sha256'=>hash_file('sha256', __FILE__)],
    'core_stub'=>['size_bytes'=>filesize(__DIR__ . '/lib/owner/VsOwnerCore.php'), 'sha256'=>hash_file('sha256', __DIR__ . '/lib/owner/VsOwnerCore.php')],
    'runtime'=>['php_version'=>PHP_VERSION, 'php_int_size'=>PHP_INT_SIZE, 'real_sodium'=>extension_loaded('sodium'), 'sodium_library_version'=>defined('SODIUM_LIBRARY_VERSION') ? SODIUM_LIBRARY_VERSION : null, 'headerbytes'=>SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_HEADERBYTES, 'abytes'=>$authBytes, 'variables_order'=>ini_get('variables_order'), 'required_disabled_functions'=>$requiredDisabled, 'fixture_open_basedir_verified'=>true],
    'counts'=>['total'=>count($cases), 'passed'=>$passed, 'failed'=>count($cases)-$passed],
    'groups'=>$groups, 'cases'=>$cases,
    'safety'=>['forbidden_calls'=>$GLOBALS['ap008_forbidden_counts'], 'forbidden_total'=>$forbiddenTotal, 'controlled_config_stub_calls'=>$GLOBALS['ap008_config_stub_calls'], 'real_key_lookups'=>0, 'real_database_calls'=>0, 'real_storage_accesses'=>0, 'external_messages'=>0, 'application_http_requests'=>0, 'plaintext_or_key_output'=>false, 'synthetic_only'=>true, 'full_ap008_acceptance'=>false],
    'scope'=>'Full exact Vault included with a rejecting Core stub. Only vs64SealBytes/vs64OpenBytes are executed. Synthetic data and keys are in memory. Baseline oracle failures are observations, not candidate passes.'
];
echo json_encode($report, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT | JSON_THROW_ON_ERROR), "\n";
exit(!$complete || ($variant === 'candidate' && $passed !== count($cases)) ? 1 : 0);
