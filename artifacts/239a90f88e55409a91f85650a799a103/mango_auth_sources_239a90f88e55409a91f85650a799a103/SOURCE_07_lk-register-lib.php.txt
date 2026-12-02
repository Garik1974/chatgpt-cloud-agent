<?php
/**
 * ВикСейл — библиотека регистрации v1.0 (пакет 47, 16.10.2026). Файл: /api/v7/lk-register-lib.php
 * Подключают: api/lk-register.php (API), r.php (ссылка друга /r/<код>), admin/reg-admin-api.php (админка).
 * ОДИН учёт ВикКойнов — ТЗ v7: здесь нет ни одного начисления. Код приглашения привязывается функцией ТЗ onRegister() (3.1.4),
 * подарок новичку и статус друга — onContactConfirmed() (3.1.3) через vsPhoneAfterConfirm() пакета телефона, +100 новичку по промокоду и 250 пригласившему (набор Б, 16.10) — Referral::* и bonusCredit().
 * Правила кода ЕР-17: функции в function_exists, время в БД — UTC, наружу — МСК, только подготовленные запросы.
 */
declare(strict_types=1);

/* ======================= АДАПТЕР (сверить на этапе 0) ======================= */
if (!defined('VSR_T_USERS'))    define('VSR_T_USERS', 'users');                 // таблица пользователей
if (!defined('VSR_LOGIN_URL'))  define('VSR_LOGIN_URL', '/account/login.php');  // страница входа (на живом сайте — /account/login.php)
if (!defined('VSR_PHONE_TTL'))  define('VSR_PHONE_TTL', 300);                   // сколько живёт отметка «номер подтверждён» ($_SESSION['phone_verified'], пакет телефона — 5 минут)
if (!defined('VSR_REF_TTL'))    define('VSR_REF_TTL', 7 * 86400);               // сколько помним код из ссылки друга в сессии (без cookie)
const VSR_MSG_CODE = 'Код не подошёл. Проверьте написание или очистите поле — аккаунт можно создать и без кода.';   // ОДНО сообщение на все причины

/**
 * Создать профиль. АДАПТЕР: вызвать ту же функцию, что сейчас создаёт пользователя в /account/register.php (пароль — password_hash).
 * Вход: ['phone' => '+79…' (подтверждён звонком), 'email' => адрес (НЕ подтверждён; подтверждение — шаг 3, пакет 13), 'name' => имя 2–40, 'password' => открытый пароль,
 *        'kind' => 'private'|'business', 'reg_ip' => строка IP, 'reg_device_id' => UUID|null]. Выход — id нового профиля.
 * Ниже — запасной вариант; имена колонок сверить с таблицей users (этап 0). Вызывается ВНУТРИ DB::transaction().
 */
if (!function_exists('vsrCreateUser')) {
    /* 18.10: 'via' => 'phone' (номер подтверждён звонком или SMS — как раньше) | 'email' (подтверждён e-mail, номер НЕ подтверждён:
       users.phone = NULL — номер НЕ занят за профилем, он лежит в users.phone_unverified до подтверждения по SMS; email_verified_at = сейчас). */
    function vsrCreateUser(array $d): int {
        $viaEmail = ($d['via'] ?? 'phone') === 'email';
        $st = db()->prepare('INSERT INTO ' . VSR_T_USERS . ' (phone, phone_verified_at, phone_unverified, email, email_verified_at, email_norm_hash, display_name, password_hash, reg_ip, reg_device_id, created_at)
                             VALUES (?, ' . ($viaEmail ? 'NULL' : 'UTC_TIMESTAMP()') . ', ?, ?, ' . ($viaEmail ? 'UTC_TIMESTAMP()' : 'NULL') . ', ?, ?, ?, ?, ?, UTC_TIMESTAMP())');
        $st->execute([$viaEmail ? null : $d['phone'], $viaEmail ? $d['phone'] : null, $d['email'], vsrEmailNormHash($d['email']), $d['name'],
                      password_hash($d['password'], PASSWORD_DEFAULT), (@inet_pton((string)$d['reg_ip']) ?: null), $d['reg_device_id']]);
        return (int)db()->lastInsertId();
    }
}
/** Войти в профиль (АДАПТЕР: функция входа сайта — та, что вызывается после успешного входа; «Запомнить меня» здесь НЕ ставим). */
if (!function_exists('vsrLogin')) {
    function vsrLogin(int $uid): void {
        if (function_exists('loginUser')) { loginUser($uid); return; }
        $_SESSION['user_id'] = $uid;   // запасной вариант — сверить с сайтом
    }
}
/** Профиль заблокирован? (АДАПТЕР: колонка/функция блокировки сайта; нет — false). Код заблокированного не принимается. */
if (!function_exists('vsrUserBlocked')) {
    function vsrUserBlocked(int $uid): bool { return function_exists('userIsBlocked') ? (bool)userIsBlocked($uid) : false; }
}
/** Объект запроса ТЗ (Request) для onRegister/onContactConfirmed — АДАПТЕР. */
if (!function_exists('vsrRequest')) {
    function vsrRequest() {
        if (isset($GLOBALS['request']) && is_object($GLOBALS['request'])) return $GLOBALS['request'];
        if (class_exists('Request') && method_exists('Request', 'capture')) return Request::capture();
        return null;
    }
}
/** Колонки бизнеса в users — те же, что у пакетов 15/19 (ТЗ v7 3.16) + новые этого пакета (sql/registration_install.sql). */
if (!defined('VSR_C_ACCOUNT')) define('VSR_C_ACCOUNT', 'account_type');   // 'private' | 'business'
/**
 * Сверка ИНН с открытыми данными ФНС (ЕГРЮЛ / ЕГРИП / статус плательщика НПД). АДАПТЕР — сервис подключается в «Подключениях» (пакет 25),
 * ключ — только в реестре подключений, в коде его нет. Выключатель lk_reg.fns_lookup. Нет адаптера или выключено → ручной режим («На проверке»).
 * Контракт: vsrFnsService(string $inn, string $kind — ul|ip|npd): array{found:bool, active:bool, name:?string} | исключение при сбое.
 */
if (!function_exists('vsrFnsReady')) {
    function vsrFnsReady(): bool { return vslOn('lk_reg.fns_lookup') && function_exists('vsrFnsService'); }
}
/* ======================= конец АДАПТЕРА ======================= */

if (!function_exists('vsrNormCode')) {
    /** Код приглашения: без учёта регистра, дефиса и пробелов (ТЗ v7 3.1.4); можно вставить ссылку целиком; похожие русские буквы → латиница.
        Формат ТЗ: VIKSALE- + 4 (позже 5) символа из 23456789ABCDEFGHJKMNPQRSTUVWXYZ. Иначе — null (в БД не ходим). */
    function vsrNormCode($v): ?string {
        if (!is_string($v)) return null;
        $v = trim(mb_substr($v, 0, 200));
        if (preg_match('~/r/([A-Za-z0-9\-]{4,20})~', $v, $m)) $v = $m[1];
        $v = strtr(mb_strtoupper($v, 'UTF-8'), ['А' => 'A', 'В' => 'B', 'Е' => 'E', 'К' => 'K', 'М' => 'M', 'Н' => 'H', 'Р' => 'P', 'С' => 'C', 'Т' => 'T', 'Х' => 'X', 'У' => 'Y']);
        $v = preg_replace('~[\s\-_\x{2010}-\x{2015}]~u', '', $v) ?? '';
        if (strncmp($v, 'VIKSALE', 7) === 0) $v = substr($v, 7);
        if (!preg_match('~^[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{4,5}$~', $v)) return null;
        return 'VIKSALE-' . $v;
    }
}
if (!function_exists('vsrInviter')) {
    /** Чей код. null — если кода нет, профиль удалён/заблокирован или это свой код. Причину наружу НЕ отдаём (одно сообщение VSR_MSG_CODE).
        Лимит 10 друзей в месяц код НЕ «исчерпывает»: он ограничивает только бонус пригласившего, новичок получает своё полностью
        (правила программы п. 4.5, ТЗ v7 3.1.4) — и это чужая информация, её тоже не показываем. */
    function vsrInviter(string $code, int $selfUid = 0): ?int {
        $st = db()->prepare('SELECT c.user_id FROM vs_referral_codes c JOIN ' . VSR_T_USERS . ' u ON u.id = c.user_id
                             WHERE c.code = ? AND u.deleted_at IS NULL LIMIT 1');
        $st->execute([$code]);
        $id = (int)($st->fetchColumn() ?: 0);
        if ($id <= 0 || $id === $selfUid || vsrUserBlocked($id)) return null;
        return $id;
    }
}
if (!function_exists('vsrFlags')) {
    function vsrFlags(): array {
        $ref = vslOn('referral');                                  // общий выключатель программы ТЗ v7
        return [
            'referral'       => $ref,
            'ref_field'      => $ref && vslOn('lk_reg.ref_field'),      // поле «Код приглашения от друга»
            'ref_check'      => $ref && vslOn('lk_reg.ref_check'),      // проверка кода сразу при вводе (иначе — только при создании)
            'business_card'  => vslOn('lk_reg.business_card'),         // карточка «Я — бизнес»
            'email_required' => vslOn('lk_reg.email_confirm_required'), // подтвердить e-mail обязательно на шаге 3 (иначе можно «Позже»)
            'fns_lookup'     => vsrFnsReady(),                           // сверка ИНН с ФНС (выключатель + адаптер сервиса)
            // 18.10: окно «Как показывать номер» убрано из регистрации (решение Игоря) — по умолчанию номер скрыт, «звонки и сообщения»,
            // новости не подписан; в кабинете «Обзор» — мягкое предложение настроить (lk_reg.contact_nudge, vs-contact-nudge.js).
            'contact_choice' => false,
        ] + vsrConfFlags();
    }
}

/* ======================= 18.10: шаг «Телефон» — код по SMS ИЛИ на e-mail (решение Игоря) =======================
   Выключатели (админка 59 «Люди → Вход и регистрация», меняет только Владелец, журнал vs_settings_audit):
     lk_reg.sms_code              (вкл)  «Код по SMS»                        — работает, только если подключён Манго и включены SMS в пакете 58
     lk_reg.email_confirm_phone   (вкл)  «Подтверждение через e-mail»        — аккаунт создаётся, номер «не подтверждён» (не занят, не показывается)
     lk_reg.phone_call            (выкл) «Подтверждение звонком»             — старый способ (виджет пакета телефона), код оставлен целиком
     lk_reg.show_unverified_phone (выкл) «Разрешать показ телефона без подтверждения номера» — читает пакет 42 (vscCard), см. ПРАВКИ
   Все способы выключены → остаётся e-mail (регистрация не должна встать). Сервер повторяет это правило — клиенту не верим.
   Коды: 6 цифр (random_int), живут 10 минут, 5 попыток на код, в БД — только HMAC (V7_PEPPER) от кода+сессии; адрес/номер — тоже HMAC.
   Повтор — не раньше чем через 60 с, не больше 5 кодов в час на номер/почту, 20 в час с IP, 10 в час с сессии. Новый код гасит старый
   (попытки снова 5). Ответы одинаковые: по ним нельзя узнать, есть ли такой номер или адрес на сайте. */
if (!defined('VSR_CODE_TTL'))      define('VSR_CODE_TTL', 600);          // 10 минут
if (!defined('VSR_CODE_TRIES'))    define('VSR_CODE_TRIES', 5);
if (!defined('VSR_CODE_RESEND'))   define('VSR_CODE_RESEND', 60);
if (!defined('VSR_CODE_PER_HOUR')) define('VSR_CODE_PER_HOUR', 5);
if (!defined('VSR_EMAIL_OK_TTL'))  define('VSR_EMAIL_OK_TTL', 900);      // отметка «e-mail подтверждён кодом» в сессии — 15 минут

if (!function_exists('vsrSmsReady')) {
    /** Можно ли сейчас слать SMS: пакет 58 (Манго подключён, SMS включены, не упёрлись в потолок расходов). Ключей здесь нет — они в админке 59. */
    function vsrSmsReady(): bool { return function_exists('vsTelMethodOk') && class_exists('VsMango') && vsTelMethodOk('sms'); }
}
if (!function_exists('vsrConfFlags')) {
    function vsrConfFlags(): array {
        $sms = vslOn('lk_reg.sms_code') && vsrSmsReady();
        $mail = vslOn('lk_reg.email_confirm_phone');
        $call = vslOn('lk_reg.phone_call');
        if (!$sms && !$mail && !$call) $mail = true;                      // ни одного способа — e-mail остаётся всегда
        return ['sms_code' => $sms, 'email_confirm' => $mail, 'phone_call' => $call, 'show_unverified_phone' => vslOn('lk_reg.show_unverified_phone')];
    }
}
if (!function_exists('vsrHmac')) {
    function vsrHmac(string $v): string {
        $p = defined('V7_PEPPER') ? (string)constant('V7_PEPPER') : '';
        if (strlen($p) < 32) throw new RuntimeException('NO_PEPPER');   // без «перца» коды не храним вовсе
        return hash_hmac('sha256', $v, $p);
    }
}
if (!function_exists('vsrSessHash')) {
    function vsrSessHash(string $scope = ''): string {
        if (session_status() !== PHP_SESSION_ACTIVE) throw new RuntimeException('NO_SESSION');
        // Internal callers only. Empty scope is byte-for-byte the existing registration/login namespace.
        if ($scope !== '' && !preg_match('~^profile-phone-confirm\|[1-9][0-9]*\|[a-f0-9]{32}$~', $scope)) throw new InvalidArgumentException('BAD_CODE_SCOPE');
        if (empty($_SESSION['vsr_code_sess']) || !is_string($_SESSION['vsr_code_sess'])) $_SESSION['vsr_code_sess'] = bin2hex(random_bytes(16));
        return vsrHmac('sess|' . $_SESSION['vsr_code_sess'] . ($scope === '' ? '' : '|scope|' . $scope));
    }
}
if (!function_exists('vsrConfTarget')) {
    /** Канал и адресат из запроса. SMS — номер +79XXXXXXXXX (vslPhone ядра); e-mail — те же правила, что у поля (формат, российский сервис, занятость — нейтрально). */
    function vsrConfTarget(array $in): array {
        $ch = (string)($in['channel'] ?? '');
        $f = vsrConfFlags();
        if ($ch === 'sms') {
            if (!$f['sms_code']) vslErr(503, 'CHANNEL_OFF', 'Этот способ сейчас недоступен — выберите другой');
            $p = vslPhone($in['phone'] ?? '');
            if ($p === null || !preg_match('~^\+79\d{9}$~', $p)) vslErr(422, 'BAD_PHONE', 'Номер: +7 и 10 цифр, мобильный');
            return ['ch' => 'sms', 'to' => $p, 'th' => vsrHmac('sms|' . $p)];
        }
        if ($ch === 'email') {
            if (!$f['email_confirm']) vslErr(503, 'CHANNEL_OFF', 'Этот способ сейчас недоступен — выберите другой');
            $e = vsrEmailCheck($in['email'] ?? null);                       // 422 BAD_EMAIL / EMAIL_NOT_RU, 409 EMAIL_UNAVAILABLE (как на шаге 1)
            return ['ch' => 'email', 'to' => $e, 'th' => vsrHmac('email|' . $e)];
        }
        vslErr(422, 'BAD_CHANNEL', 'Выберите способ подтверждения');
    }
}
if (!function_exists('vsrSmsSendCode')) {
    /** АДАПТЕР SMS-шлюза Манго (пакет 58: VsMango::call('commands/sms')). Ключи АТС, номер сотрудника-отправителя, имя отправителя и текст —
        из админки 59 «Связь: подключение Манго» (vs_tel_conf), в коде их НЕТ. Расход SMS считает пакет 58 (vs_sms_log, потолок vsTelBudgetOk).
        Цена SMS — по тарифу Манго (уточнить в договоре); здесь не считается. Текст кода нигде не хранится. */
    function vsrSmsSendCode(string $e164, string $code): bool {
        if (!vsrSmsReady() || (string)vsTelGet('mango.extension', '') === '') return false;
        $tpl = (string)vsTelGet('code.sms_text', '');
        $text = strpos($tpl, '{code}') === false ? 'ВикСейл: код ' . $code . '. Никому его не сообщайте.' : str_replace('{code}', $code, $tpl);
        $cmd = 'vs47reg-' . bin2hex(random_bytes(8));
        $payload = ['command_id' => $cmd, 'text' => mb_substr($text, 0, 268), 'from_extension' => (string)vsTelGet('mango.extension'), 'to_number' => ltrim($e164, '+')];
        if ((string)vsTelGet('mango.sms_sender', '') !== '') $payload['sms_sender'] = (string)vsTelGet('mango.sms_sender');
        $r = VsMango::call('commands/sms', $payload);
        if (function_exists('sodium_memzero')) { sodium_memzero($text); } unset($payload);
        try {   // учёт пакета 58: штуки SMS и потолок расходов (номер — только хэш и маска)
            if (class_exists('PhoneUtil') && function_exists('vsTelTariff')) {
                db()->prepare("INSERT INTO vs_sms_log (kind, phone_hash, phone_mask, command_id, status, result_code, cost_kop, created_at, updated_at) VALUES ('code', ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP())")
                    ->execute([PhoneUtil::hash(ltrim($e164, '+')), PhoneUtil::mask(ltrim($e164, '+')), $cmd, $r['ok'] ? 'sent' : 'failed', $r['result'] ?? null, $r['ok'] ? (int)vsTelTariff()['sms_kop'] : 0]);
            }
            if (!empty($r['ok']) && function_exists('vsTelBudgetOk')) vsTelBudgetOk('sms', true);
        } catch (Throwable $e) { error_log('[register] sms log: ' . get_class($e)); }
        return !empty($r['ok']);
    }
}
if (!function_exists('vsrMailSendCode')) {
    /** АДАПТЕР почты сайта: та же функция отправки, что у пакета 13 (vslpMail → sendMail сайта). Письмо — только код, без ссылок и персональных данных. */
    function vsrMailSendCode(string $email, string $code): bool {
        $subj = 'ВикСейл: код подтверждения ' . $code;
        $text = "Здравствуйте!\n\nВаш код для регистрации на ВикСейл: " . $code . "\nОн действует 10 минут. Никому его не сообщайте — сотрудники ВикСейл его никогда не спрашивают.\n\n" .
                "Если вы не регистрировались на ВикСейл — просто удалите это письмо.";
        try {
            if (function_exists('vslpMail')) { vslpMail($email, $subj, $text); return true; }
            if (function_exists('sendMail')) { return sendMail($email, $subj, $text) !== false; }
        } catch (Throwable $e) { error_log('[register] mail: ' . get_class($e)); return false; }
        error_log('[register] нет функции отправки письма (sendMail) — АДАПТЕР vsrMailSendCode');
        return false;
    }
}
if (!function_exists('vsrCodeSend')) {
    /** Отправить код. Возвращает ['sent'=>true,'ttl','resend','masked'] или завершает vslErr (429 RESEND_WAIT {wait} / RATE_LIMIT, 503 SEND_FAILED). */
    function vsrCodeSend(array $in, string $scope = ''): array {
        if ($scope !== '' && ($in['channel'] ?? '') !== 'sms') throw new InvalidArgumentException('BAD_CODE_SCOPE');
        $t = vsrConfTarget($in);
        $sess = vsrSessHash($scope); $ip = (string)($_SERVER['REMOTE_ADDR'] ?? ''); $ipH = $ip !== '' ? vsrHmac('ip|' . $ip) : null;
        $pdo = db();
        $q = $pdo->prepare('SELECT COALESCE(TIMESTAMPDIFF(SECOND, MAX(created_at), UTC_TIMESTAMP()), 99999) FROM vs_reg_codes WHERE target_hash = ?'); $q->execute([$t['th']]);
        $ago = (int)$q->fetchColumn();
        if ($ago < VSR_CODE_RESEND) vslErr(429, 'RESEND_WAIT', 'Новый код можно запросить чуть позже', ['wait' => VSR_CODE_RESEND - $ago]);
        $q = $pdo->prepare('SELECT COUNT(*) FROM vs_reg_codes WHERE target_hash = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR'); $q->execute([$t['th']]);
        if ((int)$q->fetchColumn() >= VSR_CODE_PER_HOUR) vslErr(429, 'RATE_LIMIT', 'Слишком много кодов за час. Попробуйте позже или выберите другой способ', ['wait' => 3600]);
        if ($ipH !== null) {
            $q = $pdo->prepare('SELECT COUNT(*) FROM vs_reg_codes WHERE ip_hash = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR'); $q->execute([$ipH]);
            if ((int)$q->fetchColumn() >= 20) vslErr(429, 'RATE_LIMIT', 'Слишком много кодов с вашей сети. Попробуйте позже', ['wait' => 3600]);
        }
        $code = str_pad((string)random_int(0, 999999), 6, '0', STR_PAD_LEFT);
        $pdo->prepare("UPDATE vs_reg_codes SET status = 'expired' WHERE sess_hash = ? AND channel = ? AND status = 'sent'")->execute([$sess, $t['ch']]);   // старый код гаснет
        $pdo->prepare("INSERT INTO vs_reg_codes (channel, target_hash, sess_hash, ip_hash, code_hash, attempts, status, expires_at, created_at)
                       VALUES (?, ?, ?, ?, ?, 0, 'sent', UTC_TIMESTAMP() + INTERVAL " . (int)VSR_CODE_TTL . ' SECOND, UTC_TIMESTAMP())')
            ->execute([$t['ch'], $t['th'], $sess, $ipH, vsrHmac('code|' . $code . '|' . $sess)]);
        $id = (int)$pdo->lastInsertId();
        $ok = $t['ch'] === 'sms' ? vsrSmsSendCode($t['to'], $code) : vsrMailSendCode($t['to'], $code);
        $code = '';
        if (function_exists('vsTelLog') && $t['ch'] === 'sms' && class_exists('PhoneUtil')) {   // журнал подтверждений 59 («Связь и номер») видит и эти SMS
            try { vsTelLog($pdo, PhoneUtil::hash(ltrim($t['to'], '+')), $ip, 'register', $ok ? 'sms_start' : 'sms_failed', null); } catch (Throwable $e) {}
        }
        if (!$ok) {
            $pdo->prepare("UPDATE vs_reg_codes SET status = 'failed' WHERE id = ?")->execute([$id]);
            if (function_exists('vslAudit')) vslAudit(0, 'register.code_failed', ['channel' => $t['ch']]);
            vslErr(503, 'SEND_FAILED', 'Не получилось отправить код. Попробуйте ещё раз или выберите другой способ');
        }
        if (function_exists('vslAudit')) vslAudit(0, 'register.code_sent', ['channel' => $t['ch']]);   // без номера/адреса и без кода
        return ['sent' => true, 'ttl' => VSR_CODE_TTL, 'resend' => VSR_CODE_RESEND, 'length' => 6,
                'masked' => $t['ch'] === 'sms' ? (substr($t['to'], 0, 5) . '***-**-' . substr($t['to'], -2)) : vsrMaskEmail($t['to'])];
    }
}
if (!function_exists('vsrCodeCheck')) {
    /** Проверить код (hash_equals, одноразово — транзакция + FOR UPDATE). Успех: SMS → $_SESSION['phone_verified'] (как после звонка пакета телефона);
        e-mail → $_SESSION['vsr_email_ok']. Ошибки: 422 BAD_CODE {tries_left}, 410 CODE_EXPIRED, 409 NO_CODE, 429 TOO_MANY_TRIES. */
    function vsrCodeCheck(array $in, string $scope = ''): array {
        // A previously sent, server-bound profile challenge remains checkable when sending is disabled.
        // It never creates the general registration proof. Default callers retain the existing behavior.
        $fail = static function (int $http, string $code, string $msg = '', array $details = []) use ($scope): void {
            if ($scope !== '') throw new VslFail($http, $code, $details, $msg);
            vslErr($http, $code, $msg, $details);
        };
        if ($scope === '') $t = vsrConfTarget($in);
        else {
            if (($in['channel'] ?? '') !== 'sms') throw new InvalidArgumentException('BAD_CODE_SCOPE');
            $p = vslPhone($in['phone'] ?? '');
            if ($p === null || !preg_match('~^\+79\d{9}$~', $p)) $fail(422, 'BAD_PHONE', 'Номер: +7 и 10 цифр, мобильный');
            $t = ['ch' => 'sms', 'to' => $p, 'th' => vsrHmac('sms|' . $p)];
        }
        $code = is_string($in['code'] ?? null) ? preg_replace('~\D~', '', $in['code']) : '';
        if (!preg_match('~^\d{6}$~', (string)$code)) $fail(422, 'BAD_CODE', 'Код — 6 цифр', ['tries_left' => null]);
        $sess = vsrSessHash($scope); $pdo = db();
        $pdo->beginTransaction();
        try {
            $st = $pdo->prepare("SELECT id, code_hash, attempts, status, expires_at < UTC_TIMESTAMP() AS old FROM vs_reg_codes
                                 WHERE sess_hash = ? AND channel = ? AND target_hash = ? AND status IN ('sent','locked') ORDER BY id DESC LIMIT 1 FOR UPDATE");
            $st->execute([$sess, $t['ch'], $t['th']]); $v = $st->fetch(PDO::FETCH_ASSOC);
            if (!$v) { $pdo->commit(); $fail(409, 'NO_CODE', 'Сначала нажмите «Отправить код»'); }
            if ($v['status'] === 'locked' || (int)$v['attempts'] >= VSR_CODE_TRIES) { $pdo->commit(); $fail(429, 'TOO_MANY_TRIES', 'Пять неверных попыток. Отправьте новый код', ['tries_left' => 0]); }
            if ((int)$v['old'] === 1) { $pdo->prepare("UPDATE vs_reg_codes SET status = 'expired' WHERE id = ?")->execute([$v['id']]); $pdo->commit(); $fail(410, 'CODE_EXPIRED', 'Срок кода истёк — отправьте новый'); }
            if (!hash_equals((string)$v['code_hash'], vsrHmac('code|' . $code . '|' . $sess))) {
                $att = (int)$v['attempts'] + 1;
                $pdo->prepare('UPDATE vs_reg_codes SET attempts = ?, status = ? WHERE id = ?')->execute([$att, $att >= VSR_CODE_TRIES ? 'locked' : 'sent', $v['id']]);
                $pdo->commit();
                if ($t['ch'] === 'sms' && function_exists('vsTelLog') && class_exists('PhoneUtil')) { try { vsTelLog($pdo, PhoneUtil::hash(ltrim($t['to'], '+')), (string)($_SERVER['REMOTE_ADDR'] ?? ''), 'register', 'code_bad', null); } catch (Throwable $e) {} }
                if ($att >= VSR_CODE_TRIES) $fail(429, 'TOO_MANY_TRIES', 'Пять неверных попыток. Отправьте новый код', ['tries_left' => 0]);
                $fail(422, 'BAD_CODE', 'Код не подходит', ['tries_left' => VSR_CODE_TRIES - $att]);
            }
            $pdo->prepare("UPDATE vs_reg_codes SET status = 'used', used_at = UTC_TIMESTAMP() WHERE id = ?")->execute([$v['id']]);
            $pdo->commit();
        } catch (VslFail $e) { throw $e; } catch (Throwable $e) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $e; }
        session_regenerate_id(true);
        if ($t['ch'] === 'sms') {
            if ($scope === '') $_SESSION['phone_verified'] = ['purpose' => 'register', 'phone' => $t['to'], 'at' => time(), 'via' => 'sms'];   // scoped profile proof is request-local only
            if (function_exists('vsTelLog') && class_exists('PhoneUtil')) { try { vsTelLog($pdo, PhoneUtil::hash(ltrim($t['to'], '+')), (string)($_SERVER['REMOTE_ADDR'] ?? ''), 'register', 'sms_confirmed', null); } catch (Throwable $e) {} }
        } else {
            $_SESSION['vsr_email_ok'] = ['email' => $t['to'], 'at' => time()];
        }
        if (function_exists('vslAudit')) vslAudit(0, 'register.code_ok', ['channel' => $t['ch']]);
        return ['confirmed' => true, 'channel' => $t['ch']];
    }
}
if (!function_exists('vsrEmailOkFor')) {
    /** Подтверждён ли этот e-mail кодом в ЭТОЙ сессии не раньше 15 минут назад. */
    function vsrEmailOkFor(string $email): bool {
        $e = $_SESSION['vsr_email_ok'] ?? null;
        return is_array($e) && is_string($e['email'] ?? null) && hash_equals($e['email'], $email) && (time() - (int)($e['at'] ?? 0)) <= VSR_EMAIL_OK_TTL;
    }
}
if (!function_exists('vsrPhoneConfirmLater')) {
    /** Номер, не подтверждённый при регистрации (вход через e-mail), подтверждён позже по SMS в кабинете (пакеты 13/18/58, purpose=confirm).
        Вызывать из api/phone-confirm.php ПОСЛЕ успешной проверки кода (см. ПРАВКИ, п. 3). Только тогда номер занимается за профилем:
        UNIQUE(users.phone) не даст занять чужой номер → спор «один номер — один профиль» (59 «Связь и номер»). Подарок новичку — обычной дорогой. */
    function vsrPhoneConfirmLater(int $uid, string $e164): array {
        $pdo = db();
        try {
            $up = $pdo->prepare('UPDATE ' . VSR_T_USERS . ' SET phone = ?, phone_verified_at = UTC_TIMESTAMP(), phone_unverified = NULL WHERE id = ? AND phone IS NULL');
            $up->execute([$e164, $uid]);
        } catch (PDOException $e) {
            if ((string)$e->getCode() === '23000') { if (function_exists('vsPhoneConflictOpen')) vsPhoneConflictOpen($uid, $e164); return ['ok' => false, 'code' => 'PHONE_TAKEN']; }   // АДАПТЕР спора (59)
            throw $e;
        }
        if ($up->rowCount() > 0) {                                        // ОТВЕТЫ ИГОРЯ 18-10 (п. 20): игровые ВикКойны «ждут телефона» → на счёт (пакет 45). Нет пакета 45 / внутри транзакции — сделают страховка и cron 45
            if (!function_exists('vsgReleasePending') && is_file(__DIR__ . '/_games_lib.php')) require_once __DIR__ . '/_games_lib.php';
            if (function_exists('vsgReleasePending') && !$pdo->inTransaction()) { try { vsgReleasePending($uid); } catch (Throwable $e) { error_log('[register] games: ' . get_class($e)); } }
        }
        $bonus = null;
        if (function_exists('vsPhoneAfterConfirm')) { try { $bonus = vsPhoneAfterConfirm($pdo, $uid, vslPhoneKey($e164), vsrRequest()); } catch (Throwable $e) { error_log('[register] later bonus: ' . get_class($e)); } }
        if (function_exists('vslAudit')) vslAudit($uid, 'register.phone_confirmed_later', ['via' => 'sms']);
        return ['ok' => true, 'bonus' => $bonus];
    }
}
if (!function_exists('vsrPhonePending')) {
    function vsrPhonePending(int $uid): bool {
        $st = db()->prepare('SELECT phone_unverified IS NOT NULL AND phone_verified_at IS NULL FROM ' . VSR_T_USERS . ' WHERE id = ?'); $st->execute([$uid]);
        return (bool)$st->fetchColumn();
    }
}

/* ======================= 18.10: мягкое предложение «Как с вами связываться» в «Обзоре» (вместо окна в регистрации) =======================
   Показ: выключатель lk_reg.contact_nudge (вкл); выбора в пакете 42 ещё нет (vscContactGet = null); номер подтверждён (иначе сначала — напоминание
   подтвердить номер); «Позже» → через 3 дня снова, не больше 2 раз; потом — только пункт в «Первых шагах». Таблица vs_contact_nudge. */
if (!function_exists('vsrNudgeState')) {
    function vsrNudgeState(int $uid): array {
        $chosen = function_exists('vscContactGet') ? vscContactGet($uid) !== null : false;
        $pending = vsrPhonePending($uid);
        $st = db()->prepare('SELECT later_count, next_at > UTC_TIMESTAMP() AS wait_more, done_at FROM vs_contact_nudge WHERE user_id = ?'); $st->execute([$uid]);
        $n = $st->fetch(PDO::FETCH_ASSOC) ?: ['later_count' => 0, 'wait_more' => 0, 'done_at' => null];
        $show = vslOn('lk_reg.contact_nudge') && !$chosen && !$pending && empty($n['done_at']) && (int)$n['later_count'] < 2 && (int)$n['wait_more'] !== 1;
        return ['show' => $show, 'chosen' => $chosen, 'phone_pending' => $pending, 'later_left' => max(0, 2 - (int)$n['later_count'])];
    }
}
if (!function_exists('vslReferralTerms')) {
    /** Условия программы из tariff() — та же функция, что в пакете 23 (api/lk-referral.php). Числа в JS не «зашиты». */
    function vslReferralTerms(): array {
        // Схема «Промокод друга» v2 (Игорь 16.10, суммы — расчёт экономиста, ЭКОНОМИКА_промокода.txt): пригласившему X, когда друг зарегистрировался
        // (подтвердил телефон) — через hold_days; новичку по промокоду сразу ВСЕГО столько же X (= подарок новичку on_register + доплата по промокоду);
        // новичку за первое объявление — обычный подарок on_first_listing. Пригласившему за объявление друга — ничего. Числа — только tariff()/vs_settings.
        $num = fn(string $k, int $def) => (int)(tariff($k) ?? $def);   // АДАПТЕР: tariff() ТЗ v7 (1.2)
        $reg = $num('bonuses.newcomer.on_register.amount', 150);
        $inv = $num('bonuses.referral.invitee_on_register.amount', 250);   // ИТОГО новичку по промокоду сразу (включая подарок новичку)
        return [
            'model'                  => 2,
            'inviter_amount'         => $num('bonuses.referral.inviter.amount', 250),
            'inviter_days'           => $num('bonuses.referral.inviter.ttl_days', 90),
            'invitee_on_register'    => max($inv, $reg),                        // показываем человеку: «вам сразу 250»
            'invitee_bonus'          => max(0, $inv - $reg),                    // доплата по промокоду (источник referral_invitee), сразу
            'invitee_bonus_days'     => $num('bonuses.referral.invitee_on_register.ttl_days', 90),
            'newcomer_register'      => $reg,
            'newcomer_register_days' => $num('bonuses.newcomer.on_register.ttl_days', 30),
            'newcomer_listing'       => $num('bonuses.newcomer.on_first_listing.amount', 150),
            'newcomer_listing_days'  => $num('bonuses.newcomer.on_first_listing.ttl_days', 90),
            'monthly_cap'            => $num('bonuses.referral.monthly_cap', 10),
            'hold_days'              => $num('bonuses.referral.hold_days', 7),
            'hold_days_high_risk'    => $num('bonuses.referral.hold_days_high_risk', 14),
            'pay_cap_ratio'          => (float)(tariff('bonuses.bonus_pay_cap_ratio') ?? 0.5),
        ];
    }
}
if (!function_exists('vsrSessionRef')) {
    /** Код из ссылки друга, запомненный r.php в сессии (не cookie). Только формат — существование проверит /referral/check. */
    function vsrSessionRef(): ?string {
        $r = $_SESSION['vs_ref'] ?? null;
        if (!is_array($r) || (time() - (int)($r['at'] ?? 0)) > VSR_REF_TTL) return null;
        return vsrNormCode((string)($r['code'] ?? ''));
    }
}
if (!function_exists('vsrRateSess')) {
    /** Частота на сессию (вдобавок к vslRateIp): сессия хранится только хешем. */
    function vsrRateSess(string $action, int $max, int $windowSec): void {
        if (session_status() !== PHP_SESSION_ACTIVE || session_id() === '') return;
        vslRateKey('ss:' . mb_substr($action, 0, 30) . ':' . substr(hash('sha256', (string)getenv('VS_RATE_SALT') . session_id()), 0, 40), $max, $windowSec);
    }
}
if (!function_exists('vsrDeviceId')) {
    /** Наш UUID устройства (cookie vs_did, ТЗ v7 3.13.2) — только если это UUID; иначе null. */
    function vsrDeviceId(): ?string {
        $v = (string)($_COOKIE['vs_did'] ?? '');
        return preg_match('~^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$~i', $v) ? strtolower($v) : null;
    }
}
if (!function_exists('vsrIpMask')) {
    /** IP для журнала согласий — МАСКОЙ (19.10, юрист): IPv4 — последний октет обнулён (/24), IPv6 — первые 48 бит. Целый IP в согласиях не храним. */
    function vsrIpMask(string $ip): ?string {
        $b = @inet_pton($ip); if ($b === false || $b === null) return null;
        if (strlen($b) === 4) return substr($b, 0, 3) . "\0";
        return substr($b, 0, 6) . str_repeat("\0", 10);
    }
}
if (!function_exists('vsrConsent')) {
    /** Согласие при регистрации — ДВЕ отдельные записи (пакет 49, версия 2): 'terms' (Соглашение + ознакомление с Политикой) и 'pd_processing'
        (отдельный документ /pages/personal-data-consent/, 152-ФЗ ст. 9 ч. 1 в ред. 156-ФЗ). Редакция — последняя опубликованная в vs_legal_versions;
        нет таблицы/строки — из tariff('legal_versions.*'). В каждой записи: дата (UTC), редакция документа, редакция Политики, IP МАСКОЙ (vsrIpMask).
        consentLog() ТЗ вызывается, только если сайт подтвердил, что она пишет IP маской (константа VS_CONSENT_IP_MASKED) — иначе пишем сами. */
    function vsrConsent(int $uid, string $type, array $details): void {
        if (!in_array($type, ['terms', 'pd_processing'], true)) throw new VslFail(500, 'SERVER');
        $ver = function (string $slug): string {
            $v = null;
            try { $st = db()->prepare('SELECT version FROM vs_legal_versions WHERE slug = ? AND published_at <= UTC_TIMESTAMP() ORDER BY published_at DESC LIMIT 1');
                  $st->execute([$slug]); $v = $st->fetchColumn() ?: null; } catch (Throwable $e) { $v = null; }
            return (string)($v ?? tariff('legal_versions.' . $slug) ?? '2026-10-20');   // АДАПТЕР: ключ редакции документа
        };
        $slug = $type === 'terms' ? 'agreement' : 'personal-data-consent';
        $details['doc'] = $slug;
        $details['policy_version'] = $ver('privacy-policy');
        if (empty($details['given_at'])) $details['given_at'] = gmdate('Y-m-d\TH:i:s\Z');
        $ipm = vsrIpMask((string)($_SERVER['REMOTE_ADDR'] ?? ''));
        $r = vsrRequest();
        if (defined('VS_CONSENT_IP_MASKED') && VS_CONSENT_IP_MASKED && function_exists('consentLog') && $r !== null) { consentLog($uid, $type, 'given', $ver($slug), $details, $r); return; }
        db()->prepare('INSERT INTO vs_consents (user_id, type, action, doc_version, details, ip, user_agent) VALUES (?, ?, ?, ?, ?, ?, ?)')
            ->execute([$uid, $type, 'given', $ver($slug), json_encode($details, JSON_UNESCAPED_UNICODE), $ipm, mb_substr((string)($_SERVER['HTTP_USER_AGENT'] ?? ''), 0, 255)]);
    }
}

if (!function_exists('vsrNameOk')) {
    /** Имя: 2–40 символов, только буквы (рус./лат.), пробел и дефис между словами. Возвращает очищенное имя или null. */
    function vsrNameOk($v): ?string {
        $v = preg_replace('~\s+~u', ' ', trim(vslText($v, 80))) ?? '';
        $len = mb_strlen($v);
        if ($len < 2 || $len > 40 || !preg_match('~^[A-Za-zА-Яа-яЁё]+(?:[ \-][A-Za-zА-Яа-яЁё]+)*$~u', $v)) return null;
        return $v;
    }
}
if (!function_exists('vsrEmailAllowed')) {
    /** Почта российского сервиса из белого списка (Соглашение п. 2.1.2–2.1.3; ТЗ v7 3.13.6). Та же функция, что в пакете 13, если он стоит. */
    function vsrEmailAllowed(string $email): bool {
        if (function_exists('vslpEmailAllowed')) return vslpEmailAllowed($email);
        $dom = mb_strtolower(substr(strrchr($email, '@') ?: '', 1));
        $list = (array)(tariff('antifraud.email_whitelist') ?? []);
        return $dom !== '' && in_array($dom, $list, true);
    }
}
if (!function_exists('vsrEmailNormHash')) {
    /** Отпечаток нормализованного адреса (ТЗ v7 3.13.6: normEmail + HMAC) — ловит «user+1@» и двойников. Нет normEmail — null. */
    function vsrEmailNormHash(string $email): ?string {
        return (function_exists('normEmail') && defined('V7_PEPPER')) ? hash_hmac('sha256', normEmail($email), V7_PEPPER) : null;
    }
}
if (!function_exists('vsrEmailCheck')) {
    /** Один e-mail = один профиль. Формат → 422 BAD_EMAIL; не российский сервис → 422 EMAIL_NOT_RU; занят любым профилем (в т. ч. удалённым до
        обезличивания, двойник «+метка»), на карантине 90 дней (пакет 13) → 409 EMAIL_UNAVAILABLE — ОДИН нейтральный ответ, без причины и без чужих данных. */
    function vsrEmailCheck($raw): string {
        $email = mb_strtolower(vslText($raw, 120));
        if ($email === '' || !filter_var($email, FILTER_VALIDATE_EMAIL) || preg_match('~[<>()"\s]~', $email)) vslErr(422, 'BAD_EMAIL', 'Проверьте e-mail');
        if (!vsrEmailAllowed($email)) vslErr(422, 'EMAIL_NOT_RU', 'Укажите адрес российского почтового сервиса');
        $st = db()->prepare('SELECT 1 FROM ' . VSR_T_USERS . ' WHERE LOWER(email) = ? LIMIT 1'); $st->execute([$email]);
        $busy = $st->fetchColumn() !== false;
        $nh = vsrEmailNormHash($email);
        if (!$busy && $nh !== null) { $st = db()->prepare('SELECT 1 FROM ' . VSR_T_USERS . ' WHERE email_norm_hash = ? LIMIT 1'); $st->execute([$nh]); $busy = $st->fetchColumn() !== false; }
        if (!$busy && function_exists('vslpEmailQuarantined')) $busy = vslpEmailQuarantined($email, 0);
        if ($busy) vslErr(409, 'EMAIL_UNAVAILABLE', 'Этот адрес сейчас нельзя использовать. Укажите другой адрес.');
        return $email;
    }
}
if (!function_exists('vsrPublicIdAssign')) {
    /** ID ВикСейл: случайное 9-значное число 100000000–999999999 (random_int — криптостойкий), уникальное (UNIQUE users.public_id).
        Не порядковый: по ID нельзя угадать соседей и число пользователей. Входа не даёт, контактов не раскрывает. Повтор при совпадении — до 8 раз. */
    function vsrPublicIdAssign(int $uid): int {
        $st = db()->prepare('SELECT public_id FROM ' . VSR_T_USERS . ' WHERE id = ?'); $st->execute([$uid]);
        $have = (int)($st->fetchColumn() ?: 0);
        if ($have > 0) return $have;
        for ($i = 0; $i < 8; $i++) {
            $pid = random_int(100000000, 999999999);
            try {
                $up = db()->prepare('UPDATE ' . VSR_T_USERS . ' SET public_id = ? WHERE id = ? AND public_id IS NULL'); $up->execute([$pid, $uid]);
                if ($up->rowCount() === 1) return $pid;
                $st->execute([$uid]); return (int)($st->fetchColumn() ?: 0);          // уже присвоен параллельно
            } catch (PDOException $e) { if ((string)$e->getCode() !== '23000') throw $e; }   // совпадение — пробуем другое число
        }
        throw new RuntimeException('public_id: не удалось подобрать номер');
    }
}
if (!function_exists('vsrPublicIdShow')) {
    /** Показ: «482 915 307». Поиск в админке принимает с пробелами и без. */
    function vsrPublicIdShow(int $pid): string { return $pid > 0 ? trim(chunk_split((string)$pid, 3, ' ')) : ''; }
}
if (!function_exists('vsrMaskEmail')) {
    function vsrMaskEmail(string $e): string { if (function_exists('vslpMaskEmail')) return vslpMaskEmail($e); [$l, $d] = array_pad(explode('@', $e, 2), 2, ''); return mb_substr($l, 0, 1) . '***@' . $d; }
}
if (!function_exists('vsrInviteeBonus')) {
    /** Доплата по промокоду у новичка — ТОЛЬКО чтение лота ТЗ (vs_bonus_ledger, source='referral_invitee'). Своих сумм нет.
        $recent=true — только если начислена за последние 14 дней (для плашки). null — не начислялась (нет кода, дубль, отказ — без причины). */
    function vsrInviteeBonus(int $uid, bool $recent = false): ?array {
        $st = db()->prepare("SELECT amount_kop, status, COALESCE(activated_at, created_at) AS at FROM vs_bonus_ledger
                             WHERE user_id = ? AND source = 'referral_invitee' AND status IN ('active','review','hold') ORDER BY id DESC LIMIT 1");
        $st->execute([$uid]);
        $l = $st->fetch(PDO::FETCH_ASSOC);
        if (!$l || ($recent && strtotime((string)$l['at'] . ' UTC') < time() - 14 * 86400)) return null;
        return ['amount' => intdiv((int)$l['amount_kop'], 100), 'state' => $l['status'] === 'active' ? 'active' : 'review', 'at' => vslMsk($l['at'])];
    }
}
/* ---------------- бизнес при регистрации ---------------- */
/** Правовые формы «Кто вы» → вид для пакетов 15/19 (biz_kind: ul | ip | npd) и длина ИНН. */
const VSR_FORMS = ['npd' => ['npd', 12], 'ip' => ['ip', 12], 'kfh' => ['ip', 12], 'ooo' => ['ul', 10], 'ao' => ['ul', 10], 'nko' => ['ul', 10], 'gov' => ['ul', 10], 'ul' => ['ul', 10]];
if (!function_exists('vsrInnOk')) {
    /** Контрольные цифры ИНН (10 — организация, 12 — физлицо/ИП). То же правило, что vslbInnOk пакета 19 и innOk() на странице. */
    function vsrInnOk(string $s): bool {
        if (!preg_match('/^(\d{10}|\d{12})$/', $s)) return false;
        $n = array_map('intval', str_split($s));
        $c = function (array $w) use ($n): int { $x = 0; foreach ($w as $i => $k) $x += $k * $n[$i]; return $x % 11 % 10; };
        if (strlen($s) === 10) return $c([2, 4, 10, 3, 5, 9, 4, 6, 8]) === $n[9];
        return $c([7, 2, 4, 10, 3, 5, 9, 4, 6, 8]) === $n[10] && $c([3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8]) === $n[11];
    }
}
if (!function_exists('vsrBizParse')) {
    /** Проверка блока «Я — бизнес». $withName — проверять ли название (в /inn — нет). Возвращает ['form','kind','inn','name','position']. */
    function vsrBizParse($b, bool $withName = true): array {
        if (!is_array($b)) vslErr(422, 'BIZ_FORM', 'Выберите, кто вы');
        $form = is_string($b['form'] ?? null) && isset(VSR_FORMS[$b['form']]) ? $b['form'] : vslErr(422, 'BIZ_FORM', 'Выберите, кто вы');
        [$kind, $len] = VSR_FORMS[$form];
        $inn = preg_replace('/\D/', '', is_string($b['inn'] ?? null) ? $b['inn'] : '') ?? '';
        if (strlen($inn) !== $len || !vsrInnOk($inn)) vslErr(422, 'INN_INVALID', 'В ИНН ошибка — проверьте цифры');
        $name = vslText($b['name'] ?? '', 120); $pos = vslText($b['position'] ?? '', 60);
        if ($withName && (mb_strlen($name) < 2 || (function_exists('vslbHasContacts') && vslbHasContacts($name)))) vslErr(422, 'BIZ_NAME', 'Проверьте название');
        return ['form' => $form, 'kind' => $kind, 'inn' => $inn, 'name' => $name, 'position' => $kind === 'ul' ? $pos : ''];
    }
}
if (!function_exists('vsrInnFree')) {
    /** Один ИНН — один бизнес-профиль (как пакет 19 /become). Занят → ОДИН нейтральный ответ, без данных владельца. */
    function vsrInnFree(string $inn, int $selfUid = 0): void {
        $st = db()->prepare('SELECT 1 FROM ' . VSR_T_USERS . ' WHERE biz_inn = ? AND id <> ? LIMIT 1'); $st->execute([$inn, $selfUid]);
        if ($st->fetchColumn() !== false) vslErr(409, 'INN_UNAVAILABLE', 'Этот ИНН сейчас нельзя использовать. Если это ваш бизнес — напишите в поддержку');
    }
}
if (!function_exists('vsrFnsCheck')) {
    /** Сверка с ФНС. Возвращает ['status' => 'fns_ok'|'pending', 'name' => ?string]. Не найден → 422 INN_NOT_FOUND; не действует → 422 INN_INACTIVE.
        Сбой сервиса или он выключен → 'pending' (ручная проверка модератором — раздел верификации пакета 15). */
    function vsrFnsCheck(string $inn, string $kind): array {
        if (!vsrFnsReady()) return ['status' => 'pending', 'name' => null];
        try { $r = vsrFnsService($inn, $kind); }
        catch (Throwable $e) { error_log('[register] fns: ' . get_class($e)); return ['status' => 'pending', 'name' => null]; }
        if (!is_array($r) || empty($r['found'])) vslErr(422, 'INN_NOT_FOUND', 'По этому ИНН не нашли действующий бизнес такого вида');
        if (empty($r['active'])) vslErr(422, 'INN_INACTIVE', 'По данным ФНС этот бизнес не действует');
        $name = isset($r['name']) && is_string($r['name']) ? vslText($r['name'], 120) : null;
        return ['status' => 'fns_ok', 'name' => $name ?: null];
    }
}
