<?php
/** Первичная привязка собственного номера через существующий SMS OTP; не смена номера и не вход. */
declare(strict_types=1);
require_once __DIR__ . '/lk-register-lib.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/telephony/VsTel.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/telephony/VsTel.php';

if (!function_exists('vslppHandle')) {
    function vslppUser(int $uid, bool $lock = false): array {
        $u = vslpUser($uid, $lock);
        if (!empty($u['deleted_at']) || vslpIsBlocked($u) || vsrUserBlocked($uid)) {
            throw new VslFail(403, 'ACCOUNT_LOCKED', [], 'Подтверждение для этого профиля недоступно.');
        }
        foreach (['phone', 'phone_verified_at', 'phone_unverified'] as $k) {
            if (!array_key_exists($k, $u)) throw new VslFail(503, 'CHANNEL_OFF', [], 'Подтверждение телефона временно недоступно.');
        }
        return $u;
    }

    function vslppCanBind(array $u): bool {
        return $u['phone'] === null && $u['phone_verified_at'] === null;
    }

    /** No provider requests, notifications, configuration writes or contact values in the response. */
    function vslppReady(?string $phone = null): bool {
        try {
            if (!class_exists('DB') || !method_exists('DB', 'transaction') || !class_exists('VsMango') || !class_exists('PhoneUtil')) return false;
            foreach (['normalize', 'hash', 'to11'] as $method) if (!is_callable(['PhoneUtil', $method])) return false;
            foreach (['vsTelReady', 'vsTelOn', 'vsTelGet', 'vsTelBudget', 'vsTelModeAllows', 'vslpQuarantineUntil'] as $fn) if (!function_exists($fn)) return false;
            if (!defined('V7_PEPPER') || strlen((string)V7_PEPPER) < 32) return false;
            if (!vslOn('lk_reg.sms_code') || !vsTelReady() || !vsTelOn('sms_codes') || (string)vsTelGet('mango.extension', '') === '') return false;
            if ($phone !== null && !vsTelModeAllows(vslPhoneKey($phone))) return false;
            // vsTelBudgetOk may emit an alert even on GET; use its read-only calculation and fail closed.
            $b = vsTelBudget();
            return isset($b['sms_pct'], $b['month_pct']) && is_numeric($b['sms_pct']) && is_numeric($b['month_pct'])
                && (float)$b['sms_pct'] >= 0 && (float)$b['month_pct'] >= 0
                && max((float)$b['sms_pct'], (float)$b['month_pct']) < 100;
        } catch (Throwable $e) {
            return false;
        }
    }

    /** The challenge is private session state, never accepted from request fields. */
    function vslppChallenge(int $uid): ?array {
        $c = $_SESSION['vslpp_phone'] ?? null;
        if (!is_array($c) || ($c['purpose'] ?? '') !== 'confirm' || ($c['uid'] ?? 0) !== $uid
            || !is_string($c['phone'] ?? null) || vslPhone($c['phone']) !== $c['phone']
            || !is_string($c['scope'] ?? null) || !preg_match('~^profile-phone-confirm\|' . $uid . '\|[a-f0-9]{32}$~', $c['scope'])
            || !is_string($c['binding'] ?? null) || !is_string($_SESSION['vsr_code_sess'] ?? null)
            || (int)($c['sent_at'] ?? 0) > time() || (int)($c['expires_at'] ?? 0) <= time()
            || (int)$c['expires_at'] > (int)$c['sent_at'] + VSR_CODE_TTL
            || !hash_equals($c['binding'], vsrSessHash($c['scope']))) return null;
        return $c;
    }

    function vslppGuardInitial(array $u, string $phone): void {
        if (!vslppCanBind($u)) throw new VslFail(409, 'PHONE_CHANGE_REQUIRED', [], 'В профиле уже есть номер. Здесь доступно только первое подтверждение.');
        if ($u['phone_unverified'] !== null && vslPhone($u['phone_unverified']) !== $phone) {
            throw new VslFail(409, 'PHONE_PENDING_MISMATCH', [], 'Введите номер, указанный при регистрации.');
        }
    }

    /** Only after OTP proof: do not reveal another account's ownership/quarantine to an arbitrary sender. */
    function vslppGuardAvailable(int $uid, string $phone): void {
        if (!class_exists('PhoneUtil') || !function_exists('vslpQuarantineUntil')) throw new VslFail(503, 'CHANNEL_OFF', [], 'Подтверждение телефона временно недоступно.');
        if (vslpQuarantineUntil($phone, $uid) !== null) throw new VslFail(409, 'PHONE_UNAVAILABLE', [], 'Этот номер сейчас нельзя подтвердить.');
        // Cover both current E.164 and older eleven-digit rows. UNIQUE(users.phone) remains the final race guard.
        $q = db()->prepare('SELECT id FROM users WHERE phone IN (?, ?) AND id <> ? LIMIT 1' . (db()->inTransaction() ? ' FOR UPDATE' : ''));
        $q->execute([$phone, vslPhoneKey($phone), $uid]);
        if ($q->fetchColumn()) throw new VslFail(409, 'PHONE_UNAVAILABLE', [], 'Этот номер сейчас нельзя подтвердить.');
    }

    function vslppHandle(string $act): array {
        $uid = vslUid();
        if (session_status() !== PHP_SESSION_ACTIVE) throw new VslFail(401, 'AUTH', [], 'Войдите в профиль снова.');
        if ($act === 'phone-state') {
            if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') throw new VslFail(405, 'METHOD');
            $u = vslppUser($uid);
            $c = vslppChallenge($uid);
            $verified = vslPhone($u['phone']) !== null && !empty($u['phone_verified_at']);
            $canBind = vslppCanBind($u);
            return ['available' => $canBind && vslppReady($u['phone_unverified'] === null ? null : vslPhone($u['phone_unverified'])),
                'verified' => $verified, 'pending' => $canBind && $c !== null,
                'retry_after' => $c === null ? 0 : max(0, (int)$c['retry_at'] - time())];
        }
        if (!in_array($act, ['phone-send', 'phone-confirm'], true)) throw new VslFail(404, 'NOT_FOUND');
        $in = vslInput(); // Existing POST, CSRF, JSON and body-size gates, before any send or contact mutation.
        if ($act === 'phone-send') {
            if (array_diff(array_keys($in), ['phone'])) throw new VslFail(400, 'BAD_INPUT');
            vslRate('profile_phone_send', $uid, 5, 3600);
            $phone = vslPhone($in['phone'] ?? null);
            if ($phone === null) throw new VslFail(422, 'BAD_PHONE', [], 'Введите российский мобильный номер: +7 и 10 цифр.');
            $u = vslppUser($uid);
            vslppGuardInitial($u, $phone);
            if (!vslppReady($phone)) throw new VslFail(503, 'CHANNEL_OFF', [], 'Подтверждение по SMS сейчас недоступно. Попробуйте позже.');
            $scope = 'profile-phone-confirm|' . $uid . '|' . bin2hex(random_bytes(16));
            $r = vsrCodeSend(['channel' => 'sms', 'phone' => $phone], $scope);
            if (($r['sent'] ?? false) !== true) throw new VslFail(503, 'SEND_FAILED', [], 'Не удалось отправить код. Попробуйте позже.');
            $now = time();
            $ttl = min(VSR_CODE_TTL, max(1, (int)($r['ttl'] ?? VSR_CODE_TTL)));
            $retry = max(VSR_CODE_RESEND, (int)($r['resend'] ?? VSR_CODE_RESEND));
            $_SESSION['vslpp_phone'] = ['purpose' => 'confirm', 'uid' => $uid, 'phone' => $phone, 'scope' => $scope,
                'binding' => vsrSessHash($scope), 'sent_at' => $now, 'expires_at' => $now + $ttl, 'retry_at' => $now + $retry];
            return ['sent' => true, 'retry_after' => $retry, 'expires_in' => $ttl];
        }

        if (array_diff(array_keys($in), ['code'])) throw new VslFail(400, 'BAD_INPUT');
        vslRate('profile_phone_confirm', $uid, 30, 3600);
        $c = vslppChallenge($uid);
        if ($c === null) {
            unset($_SESSION['vslpp_phone']);
            throw new VslFail(410, 'CODE_EXPIRED', [], 'Запросите новый код для своего профиля.');
        }
        if (!is_string($in['code'] ?? null) || !preg_match('~^\d{6}$~', $in['code'])) throw new VslFail(422, 'BAD_CODE', [], 'Код — 6 цифр.');
        vslppGuardInitial(vslppUser($uid), $c['phone']);
        try {
            $r = vsrCodeCheck(['channel' => 'sms', 'phone' => $c['phone'], 'code' => $in['code']], $c['scope']);
        } catch (VslFail $e) {
            if (in_array($e->codeStr, ['CODE_EXPIRED', 'NO_CODE', 'TOO_MANY_TRIES'], true)) unset($_SESSION['vslpp_phone']);
            throw $e;
        }
        unset($_SESSION['vslpp_phone']); // Consume immediately; failed persistence requires a fresh OTP.
        if (($r['confirmed'] ?? false) !== true || ($r['channel'] ?? '') !== 'sms') throw new VslFail(409, 'NOT_VERIFIED');
        return DB::transaction(function () use ($uid, $c): array {
            if ((int)(currentUserId() ?? 0) !== $uid) throw new VslFail(401, 'AUTH');
            $u = vslppUser($uid, true); // Lock before evaluating and changing this current user's phone.
            vslppGuardInitial($u, $c['phone']);
            vslppGuardAvailable($uid, $c['phone']);
            $r = vsrPhoneConfirmLater($uid, $c['phone']); // Existing uniqueness and bonus hooks are retained, no new financial logic.
            if (empty($r['ok'])) throw new VslFail(409, 'PHONE_UNAVAILABLE', [], 'Этот номер сейчас нельзя подтвердить.');
            $saved = vslppUser($uid, true);
            // Native helper can return ok even on zero affected rows; only the locked readback is authoritative.
            if ($saved['phone'] !== $c['phone'] || empty($saved['phone_verified_at']) || $saved['phone_unverified'] !== null) {
                throw new VslFail(409, 'NOT_VERIFIED', [], 'Номер не подтверждён. Запросите новый код.');
            }
            return ['verified' => true];
        });
    }
}
