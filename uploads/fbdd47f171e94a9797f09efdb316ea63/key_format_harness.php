<?php
declare(strict_types=1);
/* Synthetic-only key format fixtures. One scenario per clean PHP process. */

function requireTest(bool $ok, string $label): void {
    if (!$ok) throw new RuntimeException('ASSERT:' . $label);
    $GLOBALS['assertions']++;
}

/** Extract actual pinned declarations; rename only PHP identifiers for legacy helpers. */
function loadPinnedDeclarations(string $path, array $functions, array $classes = []): void {
    $tokens = token_get_all((string)file_get_contents($path)); $foundFunctions = []; $foundClasses = [];
    for ($i = 0, $n = count($tokens); $i < $n; $i++) {
        $head = $tokens[$i];
        if (!is_array($head) || !in_array($head[0], [T_FUNCTION, T_CLASS], true)) continue;
        $j = $i + 1;
        while ($j < $n && is_array($tokens[$j]) && $tokens[$j][0] === T_WHITESPACE) $j++;
        if (!isset($tokens[$j]) || !is_array($tokens[$j]) || $tokens[$j][0] !== T_STRING) continue;
        $name = $tokens[$j][1]; $isClass = $head[0] === T_CLASS;
        if ($isClass ? !in_array($name, $classes, true) : !array_key_exists($name, $functions)) continue;
        $part = ''; $depth = 0; $opened = false;
        for ($j = $i; $j < $n; $j++) {
            $t = $tokens[$j];
            $part .= is_array($t)
                ? ($t[0] === T_STRING && array_key_exists($t[1], $functions) ? $functions[$t[1]] : $t[1])
                : $t;
            if ($t === '{') { $depth++; $opened = true; }
            elseif ($t === '}') { $depth--; if ($opened && $depth === 0) break; }
        }
        if (!$opened || $depth !== 0) throw new RuntimeException('DECLARATION_EXTRACTION_FAILED');
        eval($part);
        if ($isClass) $foundClasses[] = $name; else $foundFunctions[] = $name;
        $i = $j;
    }
    $expectedFunctions = array_keys($functions);
    sort($foundFunctions); sort($expectedFunctions); sort($foundClasses); sort($classes);
    if ($foundFunctions !== $expectedFunctions || $foundClasses !== $classes) throw new RuntimeException('DECLARATION_EXTRACTION_INCOMPLETE');
}

function db(): PDO { $GLOBALS['dbCalls']++; throw new RuntimeException('UNEXPECTED_SYNTHETIC_DATABASE_CALL'); }
function vsAiHttp(...$args): never { $GLOBALS['providerCalls']++; throw new RuntimeException('UNEXPECTED_SYNTHETIC_PROVIDER_CALL'); }
function vsMangoRequest(...$args): never { $GLOBALS['providerCalls']++; throw new RuntimeException('UNEXPECTED_SYNTHETIC_PROVIDER_CALL'); }

function setSelectedEnv(string $value): void { putenv('VS_AI_KEYS_KEY=' . $value); }
function clearSources(): void { putenv('VS_AI_KEYS_KEY'); putenv('VS_AI_KEYS_FILE'); unset($_SERVER['VS_AI_KEYS_KEY']); }
function syntheticKeyFile(string $path, string $value): void {
    file_put_contents($path, $value); chmod($path, 0600); putenv('VS_AI_KEYS_FILE=' . $path);
}
function rejectBoth(string $telReason = 'NO_KEY'): void {
    $aiError = null; $telError = null;
    try { vsAiMasterKey(); } catch (Throwable $e) { $aiError = $e; }
    try { vsTelKey(); } catch (Throwable $e) { $telError = $e; }
    requireTest($aiError instanceof VsAiFail && $aiError->reason === 'CONFIG', 'ai_configuration_error_class');
    requireTest($telError instanceof RuntimeException && $telError->getMessage() === $telReason, 'tel_configuration_error_class');
    requireTest($GLOBALS['dbCalls'] === 0 && $GLOBALS['providerCalls'] === 0, 'rejection_without_external_side_effects');
}
function acceptBoth(string $expected): void {
    $ai = vsAiMasterKey(); $tel = vsTelKey();
    requireTest(strlen($ai) === 32 && strlen($tel) === 32, 'exact_key_lengths');
    requireTest(hash_equals($expected, $ai) && hash_equals($expected, $tel), 'both_helpers_use_expected_bytes');
    requireTest(hash_equals($ai, $tel), 'shared_key_decoder_consistency');
    requireTest($GLOBALS['dbCalls'] === 0 && $GLOBALS['providerCalls'] === 0, 'resolution_without_external_side_effects');
}

$scenario = $argv[1] ?? '';
$aiCandidate = $argv[2] ?? ''; $telCandidate = $argv[3] ?? '';
$aiBaseline = $argv[4] ?? ''; $telBaseline = $argv[5] ?? ''; $fixture = $argv[6] ?? '';
$GLOBALS['assertions'] = 0; $GLOBALS['dbCalls'] = 0; $GLOBALS['providerCalls'] = 0;
$aiNames = ['vsAiMasterKey' => 'vsAiMasterKey', 'vsAiEncrypt' => 'vsAiEncrypt', 'vsAiDecrypt' => 'vsAiDecrypt'];
$telNames = ['vsTelKey' => 'vsTelKey', 'vsTelEnc' => 'vsTelEnc', 'vsTelDec' => 'vsTelDec'];
loadPinnedDeclarations($aiCandidate, $aiNames, ['VsAiFail']);
loadPinnedDeclarations($telCandidate, $telNames);
loadPinnedDeclarations($aiBaseline, ['vsAiMasterKey' => 'legacyAiMasterKey', 'vsAiEncrypt' => 'legacyAiEncrypt', 'vsAiDecrypt' => 'legacyAiDecrypt']);
loadPinnedDeclarations($telBaseline, ['vsTelKey' => 'legacyTelKey', 'vsTelEnc' => 'legacyTelEnc', 'vsTelDec' => 'legacyTelDec']);
// Public deterministic fixtures only. No production environment is inherited.
$known = ''; for ($i = 0; $i < 32; $i++) $known .= chr($i);
$other = str_repeat("\xA7", 32); $b64 = base64_encode($known); $hex = bin2hex($known);
$web = $fixture . DIRECTORY_SEPARATOR . 'web'; mkdir($web, 0700, true); $_SERVER['DOCUMENT_ROOT'] = $web;
$file = $fixture . DIRECTORY_SEPARATOR . 'synthetic-key.txt'; clearSources();

try {
    if ($scenario === 'key_b64_compat') {
        setSelectedEnv($b64); acceptBoth($known);
        requireTest(hash_equals(legacyAiMasterKey(), vsAiMasterKey()) && hash_equals(legacyTelKey(), vsTelKey()), 'previous_base64_bytes_unchanged');
    } elseif ($scenario === 'key_b64_whitespace_compat') {
        setSelectedEnv(" \t" . substr($b64, 0, 16) . "\r\n" . substr($b64, 16) . "\n");
        acceptBoth($known);
        requireTest(hash_equals(legacyAiMasterKey(), vsAiMasterKey()) && hash_equals(legacyTelKey(), vsTelKey()), 'previous_base64_whitespace_bytes_unchanged');
    } elseif ($scenario === 'key_hex_lower' || $scenario === 'key_hex_upper') {
        setSelectedEnv($scenario === 'key_hex_upper' ? strtoupper($hex) : $hex); acceptBoth($known);
        // Independent Sodium oracle: production decryptors receive a fixed external ciphertext.
        $nonce = str_repeat("\x35", SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES);
        $telPlain = 'synthetic-known-mango-secret'; $aiPlain = ['api_key' => 'synthetic-known-ai-secret'];
        $telBlob = $nonce . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt($telPlain, 'vs58|mango.api_key|v1', $nonce, $known);
        $aiBlob = $nonce . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt(json_encode($aiPlain), 'vs56|fixture-provider|v1', $nonce, $known);
        requireTest(vsTelDec('mango.api_key', $telBlob) === $telPlain, 'independent_tel_ciphertext_read');
        requireTest(vsAiDecrypt('fixture-provider', $aiBlob) === $aiPlain, 'independent_ai_ciphertext_read');
        requireTest(vsTelDec('mango.api_salt', $telBlob) === null, 'tel_wrong_aad_rejected');
        $wrong = null; try { vsAiDecrypt('other-provider', $aiBlob); } catch (Throwable $e) { $wrong = $e; }
        requireTest($wrong instanceof VsAiFail && $wrong->reason === 'KEY', 'ai_wrong_aad_rejected');
    } elseif ($scenario === 'key_reject_formats') {
        $bad = ['', substr($hex, 0, 63), $hex . '0', substr($hex, 0, 63) . 'g', '0x' . $hex,
            $hex . "\n", $hex . "\r\n", ' ' . $hex, $hex . ' ', substr($hex, 0, 32) . "\n" . substr($hex, 32),
            str_repeat('z', 32), 'invalid!', base64_encode(str_repeat('x', 31)), base64_encode(str_repeat('x', 33))];
        foreach ($bad as $raw) { setSelectedEnv($raw); rejectBoth(); }
        setSelectedEnv($hex); acceptBoth($known);
    } elseif ($scenario === 'key_env_precedes_server_file') {
        syntheticKeyFile($file, base64_encode($other)); $_SERVER['VS_AI_KEYS_KEY'] = bin2hex($other);
        setSelectedEnv($b64); acceptBoth($known);
    } elseif ($scenario === 'key_invalid_env_no_fallback') {
        syntheticKeyFile($file, $b64); $_SERVER['VS_AI_KEYS_KEY'] = $hex;
        setSelectedEnv('invalid!'); rejectBoth();
    } elseif ($scenario === 'key_server_hex') {
        syntheticKeyFile($file, base64_encode($other)); $_SERVER['VS_AI_KEYS_KEY'] = $hex;
        acceptBoth($known);
    } elseif ($scenario === 'key_file_b64' || $scenario === 'key_file_hex') {
        // Existing file-only trim remains in force; ENV hex plus LF is rejected above.
        syntheticKeyFile($file, ($scenario === 'key_file_hex' ? $hex : $b64) . "\n"); acceptBoth($known);
    } elseif ($scenario === 'key_file_inside_root') {
        syntheticKeyFile($web . DIRECTORY_SEPARATOR . 'synthetic-key.txt', $hex); rejectBoth('KEY_FILE_PLACE');
    } elseif ($scenario === 'key_cache_unchanged') {
        setSelectedEnv($b64); acceptBoth($known); setSelectedEnv(bin2hex($other));
        acceptBoth($known);
        requireTest(!hash_equals($other, vsAiMasterKey()) && !hash_equals($other, vsTelKey()), 'existing_per_process_cache_preserved');
    } elseif ($scenario === 'key_ciphertext_b64_to_hex') {
        setSelectedEnv($b64);
        $telPlain = 'synthetic-legacy-mango-secret'; $aiPlain = ['api_key' => 'synthetic-legacy-ai-secret'];
        $telBlob = legacyTelEnc('mango.api_key', $telPlain); $aiBlob = legacyAiEncrypt('fixture-provider', $aiPlain);
        setSelectedEnv($hex); acceptBoth($known);
        requireTest(vsTelDec('mango.api_key', $telBlob) === $telPlain, 'legacy_base64_tel_ciphertext_accepted_with_hex');
        requireTest(vsAiDecrypt('fixture-provider', $aiBlob) === $aiPlain, 'legacy_base64_ai_ciphertext_accepted_with_hex');
    } elseif ($scenario === 'key_ciphertext_hex_to_b64') {
        setSelectedEnv($hex);
        $telPlain = 'synthetic-new-mango-secret'; $aiPlain = ['api_key' => 'synthetic-new-ai-secret'];
        $telBlob = vsTelEnc('mango.api_key', $telPlain); $aiBlob = vsAiEncrypt('fixture-provider', $aiPlain);
        setSelectedEnv($b64);
        requireTest(hash_equals(legacyAiMasterKey(), $known) && hash_equals(legacyTelKey(), $known), 'legacy_base64_resolves_expected_bytes');
        requireTest(legacyTelDec('mango.api_key', $telBlob) === $telPlain, 'new_hex_tel_ciphertext_accepted_by_legacy');
        requireTest(legacyAiDecrypt('fixture-provider', $aiBlob) === $aiPlain, 'new_hex_ai_ciphertext_accepted_by_legacy');
    } elseif ($scenario === 'key_no_sodium') {
        setSelectedEnv($hex); rejectBoth('NO_SODIUM');
    } else throw new RuntimeException('UNKNOWN_SCENARIO');
    requireTest($GLOBALS['dbCalls'] === 0 && $GLOBALS['providerCalls'] === 0, 'scenario_has_no_database_or_provider_calls');
    echo json_encode(['scenario' => $scenario, 'status' => 'PASS', 'assertions' => $GLOBALS['assertions'],
        'database_calls' => $GLOBALS['dbCalls'], 'provider_calls' => $GLOBALS['providerCalls']], JSON_THROW_ON_ERROR) . "\n";
} catch (Throwable $e) {
    $reason = $e instanceof RuntimeException && str_starts_with($e->getMessage(), 'ASSERT:') ? $e->getMessage() : get_class($e);
    echo json_encode(['scenario' => $scenario, 'status' => 'FAIL', 'assertions' => $GLOBALS['assertions'], 'reason' => $reason], JSON_THROW_ON_ERROR) . "\n";
    exit(1);
}
