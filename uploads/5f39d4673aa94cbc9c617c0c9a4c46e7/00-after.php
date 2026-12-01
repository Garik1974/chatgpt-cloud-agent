<?php
/** AP008 private identity candidate. Load after VsOwnerCore and native bootstrap.
 * Public users.name is a nickname and is never read or overwritten here.
 * Uses the existing owner64 key; no new key, configuration, role or finance path.
 */
declare(strict_types=1);

if (!function_exists('vs64ProfileNames')) {
define('VS64_PROFILE_PREF_PATH', '$."owner64.private_profile.v1"');
function vs64ProfileUnavailable(): VsOwnerFail {
    return new VsOwnerFail('FACTS_UNAVAILABLE', 'Данные профиля временно недоступны');
}

/** CONFIG-only diagnostic for the current native resolver contract.
 * No environment writes, normalization, source fallback reads, key hashes or values.
 * The native key call still decides readiness. File contents are not inspected.
 */
function vs64ProfileKeyFailureMeta(?string $before, string $selected, bool $fileConfigured): array {
    $sapi = PHP_SAPI;
    $meta = ['source' => $selected !== '' ? 'env' : ($fileConfigured ? 'file_configured' : 'unset_or_empty'),
        'rejection' => 'not_classified', 'observation' => 'same_request_env_revalidation',
        'selected_env_stable' => $before !== null && $before === $selected,
        'local_env_relation' => 'not_observed', 'literal_form' => 'not_observed',
        'wrapper_removal' => 'none', 'wrapper_candidate' => 'not_checked',
        'sapi_class' => in_array($sapi, ['cli', 'cli-server', 'fpm-fcgi', 'cgi-fcgi', 'apache2handler'], true) ? $sapi : 'other'];
    if (!$meta['selected_env_stable']) {
        $meta['rejection'] = 'environment_changed_or_snapshot_unavailable';
        return $meta;
    }
    if ($selected === '') {
        $meta['rejection'] = $fileConfigured ? 'file_branch_not_revalidated' : 'unset_or_empty';
        return $meta;
    }
    // local_only is metadata only; it is never used as a replacement key.
    $local = getenv('VS_OWNER_KEY', true);
    $meta['local_env_relation'] = $local === false ? 'selected_present_local_absent' :
        ((string)$local === $selected ? 'selected_equals_local' : 'selected_differs_local');
    $last = substr($selected, -1);
    $quoted = strlen($selected) >= 2 &&
        (($selected[0] === '"' && $last === '"') || ($selected[0] === "'" && $last === "'"));
    $meta['literal_form'] = $quoted ? 'quote_wrapped_literal' :
        (str_starts_with($selected, 'base64:') ? 'base64_prefix_literal' :
            (preg_match('/\A[0-9A-Fa-f]{64}\z/', $selected) === 1 ? 'hex_64_literal_shape' :
                (strlen($selected) === 32 ? 'raw_32_byte_literal_shape' : 'unclassified')));
    // Mirror the native decoder when available; retain Base64-only compatibility
    // while the preceding Core version is present during a partial deployment.
    // No decoded length, contents or fingerprint leaves this function.
    $decoded = base64_decode($selected, true);
    $nativeDecoded = function_exists('vs64OwnerKeyBytes') ? vs64OwnerKeyBytes($selected) :
        ($decoded !== false && strlen($decoded) === 32 ? $decoded : false);
    $meta['rejection'] = $nativeDecoded !== false ? 'native_config_failure_not_reproduced' :
        ($decoded === false ? 'strict_base64_rejected' : 'decoded_length_not_32');
    unset($nativeDecoded);
    // A format-only probe, NEVER a replacement for the native selected value.
    // At most one exact quote pair and one exact prefix; no trim or heuristics.
    $probe = $selected;
    if ($quoted) {
        $probe = substr($probe, 1, -1);
        $meta['wrapper_removal'] = 'outer_quotes';
    }
    if (str_starts_with($probe, 'base64:')) {
        $probe = substr($probe, 7);
        $meta['wrapper_removal'] = $quoted ? 'outer_quotes_then_base64_prefix' : 'base64_prefix';
    }
    if ($meta['wrapper_removal'] !== 'none') {
        $probeDecoded = base64_decode($probe, true);
        $meta['wrapper_candidate'] = $probeDecoded === false ? 'strict_base64_rejected' :
            (strlen($probeDecoded) !== 32 ? 'decoded_length_not_32' : 'decodes32_format_only');
        unset($probeDecoded);
    }
    unset($probe, $decoded, $local, $last, $selected);
    return $meta;
}


/** Fixed loader-time metadata only; absence is safe during a partial deployment.
 * This does not assert that no later code changed the selected environment.
 */
function vs64ProfileKeyEnvProvenance(): array {
    $meta = ['observation' => 'bootstrap_env_loop', 'available' => false,
        'loader_completed' => false, 'env_at_entry' => 'not_observed',
        'loader_file_class' => 'not_observed', 'loader_file_check' => 'not_observed',
        'owner_key_line_seen' => false, 'owner_key_import' => 'not_observed'];
    $raw = $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META'] ?? null;
    if (!is_array($raw) || ($raw['schema'] ?? null) !== 'owner_key_env_provenance_v1') return $meta;
    $meta['available'] = true;
    foreach (['loader_completed', 'owner_key_line_seen'] as $field) {
        $meta[$field] = ($raw[$field] ?? null) === true;
    }
    $allowed = [
        'env_at_entry' => ['absent', 'present'],
        'loader_file_class' => ['private_dir_override', 'site_root_private', 'parent_root_private'],
        'loader_file_check' => ['exists', 'missing'],
        'owner_key_import' => ['not_attempted', 'selected_matches_imported_line',
            'selected_absent_after_assignment', 'selected_differs_from_imported_line', 'observation_unavailable']];
    foreach ($allowed as $field => $values) {
        $value = $raw[$field] ?? null;
        if (is_string($value) && in_array($value, $values, true)) $meta[$field] = $value;
    }
    return $meta;
}

/** Read-only prerequisites, not proof of a successful write or full owner verification.
 * Fixed booleans/enums only. Resolve the existing key through its native helper;
 * never return/log key bytes, exception details, configuration or file paths.
 */
function vs64ProfileReadiness(): array {
    $sodium = is_callable('sodium_crypto_aead_xchacha20poly1305_ietf_encrypt') &&
        is_callable('sodium_crypto_aead_xchacha20poly1305_ietf_decrypt') &&
        is_callable('sodium_memzero') && is_callable('random_bytes') &&
        defined('SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES') &&
        SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES === 24 &&
        defined('SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_ABYTES') &&
        SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_ABYTES === 16 &&
        defined('SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES') &&
        SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES === 32;
    $transaction = class_exists('DB', false) && is_callable(['DB', 'transaction']);
    $key = false;
    $keySourceStatus = 'unknown';
    $keyFailureMeta = ['source' => 'not_observed', 'rejection' => 'not_observed'];
    $keyEnvBefore = null;
    try { $keyEnvBefore = (string)getenv('VS_OWNER_KEY'); } catch (Throwable $ignored) { }
    try {
        $key = is_callable('vs64Key') && strlen(@vs64Key()) === 32;
        if ($key) {
            $keySourceStatus = 'ready';
            $keyFailureMeta = ['source' => 'native_ready', 'rejection' => 'none'];
        }
    } catch (VsOwnerFail $e) {
        $key = false;
        // Diagnose only the existing resolver's CONFIG failure. Never return values or paths.
        if ($e->reason === 'CONFIG') {
            try {
                $keyEnvAfter = (string)getenv('VS_OWNER_KEY');
                $fileConfigured = $keyEnvAfter === '' && (string)getenv('VS_OWNER_KEY_FILE') !== '';
                $keySourceStatus = $keyEnvAfter !== '' ? 'env_selected_invalid' :
                    ($fileConfigured ? 'file_source_unusable' : 'unset_or_empty_in_web_process');
                try { $keyFailureMeta = vs64ProfileKeyFailureMeta($keyEnvBefore, $keyEnvAfter, $fileConfigured); }
                catch (Throwable $ignored) { $keyFailureMeta = ['source' => 'unknown', 'rejection' => 'diagnostic_unavailable']; }
                unset($keyEnvAfter);
            } catch (Throwable $ignored) { $keySourceStatus = 'unknown'; }
        }
    } catch (Throwable $e) { $key = false; $keySourceStatus = 'unknown'; }
    unset($keyEnvBefore);
    $status = !$sodium ? 'crypto_unavailable' : (!$transaction ? 'transaction_unavailable' : (!$key ? 'key_unavailable' : 'ready'));
    return ['ready' => $status === 'ready', 'status' => $status,
        'sodium_ready' => $sodium, 'transaction_ready' => $transaction, 'key_ready' => $key,
        'key_source_status' => $keySourceStatus, 'key_failure_meta' => $keyFailureMeta,
        'key_env_provenance' => vs64ProfileKeyEnvProvenance()];
}

/** Ordinary input validation; values are not silently truncated or transliterated. */
function vs64ProfileNames(array $in): array {
    $out = [];
    foreach (['last_name', 'first_name', 'middle_name'] as $name) {
        $v = $in[$name] ?? ($name === 'middle_name' ? '' : null);
        if (!is_string($v) || strlen($v) > 400 || preg_match('//u', $v) !== 1) {
            throw new VsOwnerFail('PROFILE_INPUT', 'Проверьте фамилию, имя и отчество');
        }
        $v = trim(preg_replace('/\s+/u', ' ', $v) ?? '');
        if (($name !== 'middle_name' && $v === '') ||
            ($v !== '' && (preg_match('/\A\p{L}[\p{L}\p{M}]*(?:[ \x{0027}\x{2019}-]\p{L}[\p{L}\p{M}]*)*\z/u', $v) !== 1 ||
                preg_match_all('/./us', $v) > 100))) {
            throw new VsOwnerFail('PROFILE_INPUT', 'Проверьте фамилию, имя и отчество');
        }
        $out[$name] = $v;
    }
    return $out;
}

function vs64ProfileEncrypt(int $uid, array $names): string {
    if ($uid < 1) throw vs64ProfileUnavailable();
    $data = ['schema' => 'owner64-profile-v1', 'user_id' => $uid] + vs64ProfileNames($names);
    $plain = null;
    try {
        $plain = json_encode($data, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
        $nonce = random_bytes(SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES);
        return "\x01" . $nonce . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt(
            $plain, 'owner64-profile-v1|' . $uid, $nonce, vs64Key()
        );
    } catch (Throwable $e) {
        throw vs64ProfileUnavailable();
    } finally {
        if (is_string($plain)) sodium_memzero($plain);
    }
}

/** Bad envelope, wrong purpose/user, corrupt data and absent key are unavailable, never "missing surname". */
function vs64ProfileDecrypt(int $uid, string $blob): array {
    $plain = null;
    try {
        $n = SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES;
        if ($uid < 1 || strlen($blob) < 1 + $n + SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_ABYTES ||
            strlen($blob) > 4096 || $blob[0] !== "\x01") throw vs64ProfileUnavailable();
        $plain = sodium_crypto_aead_xchacha20poly1305_ietf_decrypt(
            substr($blob, 1 + $n), 'owner64-profile-v1|' . $uid, substr($blob, 1, $n), vs64Key()
        );
        if ($plain === false) throw vs64ProfileUnavailable();
        $data = json_decode($plain, true, 8, JSON_THROW_ON_ERROR);
        if (!is_array($data) || ($data['schema'] ?? '') !== 'owner64-profile-v1' ||
            ($data['user_id'] ?? null) !== $uid || count($data) !== 5) throw vs64ProfileUnavailable();
        return vs64ProfileNames($data);
    } catch (Throwable $e) {
        throw vs64ProfileUnavailable();
    } finally {
        if (is_string($plain)) sodium_memzero($plain);
    }
}

/** Native user fields proven by schema metadata. No public name / nonexistent booleans. */
function vs64ProfileUser(int $uid, bool $lock = false): array {
    if ($uid < 1) throw new VsOwnerFail('USER_UNAVAILABLE', 'Профиль недоступен');
    try {
        $u = vs64Q('SELECT id, status, deleted_at, phone_verified_at, email_verified_at, biz_kind, biz_inn FROM users WHERE id = ?' . ($lock ? ' FOR UPDATE' : ''), [$uid])->fetch(PDO::FETCH_ASSOC);
    } catch (Throwable $e) { throw vs64ProfileUnavailable(); }
    if (!$u) throw new VsOwnerFail('USER_UNAVAILABLE', 'Профиль недоступен');
    foreach (['id', 'status', 'deleted_at', 'phone_verified_at', 'email_verified_at', 'biz_kind', 'biz_inn'] as $field) {
        if (!array_key_exists($field, $u)) throw vs64ProfileUnavailable();
    }
    if ((int)$u['id'] !== $uid) throw vs64ProfileUnavailable();
    if ($u['status'] !== 'active' || $u['deleted_at'] !== null) {
        throw new VsOwnerFail('USER_UNAVAILABLE', 'Профиль недоступен');
    }
    return $u;
}

/** This upsert holds the unique user's prefs row even when it did not yet exist.
 * Every whole-JSON writer must use the matching ensure-before-lock integration.
 * Called only inside DB::transaction; it does not change existing preference values.
 */
function vs64ProfileEnsureRow(int $uid): void {
    vs64Q('INSERT INTO vs_user_prefs (user_id, prefs, updated_at) VALUES (?, JSON_OBJECT(), UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE user_id = user_id', [$uid]);
}

/** Read only our encrypted namespace, not notification/privacy/preference values. */
function vs64ProfileRead(int $uid, bool $lock = false): array {
    try {
        $row = vs64Q('SELECT JSON_EXTRACT(prefs, ?) AS profile_json, JSON_TYPE(prefs) AS prefs_type FROM vs_user_prefs WHERE user_id = ?' . ($lock ? ' FOR UPDATE' : ''), [VS64_PROFILE_PREF_PATH, $uid])->fetch(PDO::FETCH_ASSOC);
    } catch (Throwable $e) { throw vs64ProfileUnavailable(); }
    if (!$row) return ['present' => false, 'identity' => null, 'revision' => 0, 'updated_at' => null];
    if (($row['prefs_type'] ?? null) !== 'OBJECT' || !array_key_exists('profile_json', $row)) throw vs64ProfileUnavailable();
    if ($row['profile_json'] === null) return ['present' => false, 'identity' => null, 'revision' => 0, 'updated_at' => null];
    try { $record = json_decode((string)$row['profile_json'], true, 8, JSON_THROW_ON_ERROR); }
    catch (Throwable $e) { throw vs64ProfileUnavailable(); }
    if (!is_array($record) || count($record) !== 4 || ($record['v'] ?? null) !== 1 ||
        !isset($record['revision']) || !is_int($record['revision']) || $record['revision'] < 1 || $record['revision'] > 4294967295 ||
        !array_key_exists('identity', $record) || !is_string($record['updated_at'] ?? null) ||
        !preg_match('/\A\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\z/', $record['updated_at'])) throw vs64ProfileUnavailable();
    $blob = null;
    if ($record['identity'] !== null) {
        if (!is_string($record['identity']) || strlen($record['identity']) > 5500) throw vs64ProfileUnavailable();
        $blob = base64_decode($record['identity'], true);
        if ($blob === false || base64_encode($blob) !== $record['identity']) throw vs64ProfileUnavailable();
    }
    return [
        'present' => $blob !== null,
        'identity' => $blob === null ? null : vs64ProfileDecrypt($uid, $blob),
        'revision' => $record['revision'], 'updated_at' => $record['updated_at'],
    ];
}

/** Purely separate public nickname from private owner facts. */
function vs64ProfileFacts(int $uid): array {
    $u = vs64ProfileUser($uid);
    $profile = vs64ProfileRead($uid);
    $n = $profile['identity'];
    return [
        'id' => $uid, 'ok' => true,
        'phone' => !empty($u['phone_verified_at']), 'email' => !empty($u['email_verified_at']),
        'fio' => $n === null ? '' : trim($n['last_name'] . ' ' . $n['first_name'] . ' ' . $n['middle_name']),
        'has_surname' => $n !== null && $n['last_name'] !== '' && $n['first_name'] !== '',
        'biz' => in_array($u['biz_kind'], ['ul', 'ip'], true), 'biz_kind' => $u['biz_kind'], 'inn' => $u['biz_inn'],
    ];
}

/** Null names means explicit clear; revision survives clearing to reject stale saves. */
function vs64ProfileWrite(int $uid, ?array $names, int $expectedRevision): array {
    if ($expectedRevision < 0 || $expectedRevision >= 4294967295) {
        throw new VsOwnerFail('PROFILE_INPUT', 'Проверьте данные профиля');
    }
    $canonical = $names === null ? null : vs64ProfileNames($names);
    if (!vs64ProfileReadiness()['ready']) throw vs64ProfileUnavailable();
    try {
        return DB::transaction(function () use ($uid, $canonical, $expectedRevision): array {
            // Same order as native profile deletion: user, then prefs.
            vs64ProfileUser($uid, true);
            vs64ProfileEnsureRow($uid);
            $old = vs64ProfileRead($uid, true);
            if ($old['revision'] !== $expectedRevision) {
                throw new VsOwnerFail('PROFILE_CHANGED', 'Профиль уже изменился. Обновите страницу');
            }
            if ($canonical === null && !$old['present']) return $old;
            $next = $old['revision'] + 1;
            $record = ['v' => 1, 'revision' => $next,
                'identity' => $canonical === null ? null : base64_encode(vs64ProfileEncrypt($uid, $canonical)),
                'updated_at' => gmdate('Y-m-d H:i:s')];
            $q = vs64Q("UPDATE vs_user_prefs SET prefs = JSON_SET(prefs, ?, JSON_EXTRACT(?, '$')), updated_at = UTC_TIMESTAMP() WHERE user_id = ? AND JSON_TYPE(prefs) = 'OBJECT'",
                [VS64_PROFILE_PREF_PATH, json_encode($record, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), $uid]);
            if ($q->rowCount() !== 1) throw vs64ProfileUnavailable();
            // Audit contains identity of the actor and revision only, never full names.
            vslAudit($uid, $canonical === null ? 'owner_profile_clear' : 'owner_profile_save', ['revision' => $next]);
            return vs64ProfileRead($uid);
        });
    } catch (VsOwnerFail $e) { throw $e; }
    catch (Throwable $e) { throw vs64ProfileUnavailable(); }
}

/** Explicit native profile-erasure hook after legal_hold guard, inside its transaction.
 * Historical owner64 cases/vault and badges are not rewritten.
 */
function vs64ProfilePurge(int $uid): void {
    if ($uid < 1) throw vs64ProfileUnavailable();
    vs64Q("UPDATE vs_user_prefs SET prefs = JSON_REMOVE(prefs, ?), updated_at = UTC_TIMESTAMP() WHERE user_id = ? AND JSON_CONTAINS_PATH(prefs, 'one', ?)",
        [VS64_PROFILE_PREF_PATH, $uid, VS64_PROFILE_PREF_PATH]);
}
}
