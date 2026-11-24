<?php
/**
 * ВикСейл — API окна «Вход или регистрация» (пакет 47, правка 19.10.2026; вариант А «Умное поле», выбран Игорем 19.10). Файл: /api/v7/lk-enter.php
 * ДОПОЛНЕНИЕ: файлы lk-register.php и lk-register-lib.php НЕ меняются — здесь используются их функции (коды, имя, e-mail, ИНН, согласие, ID ВикСейл).
 * Маршруты (rewrite → этот файл; действие = последняя часть адреса, vslAct()). Все — гость, POST + CSRF (ядро ЛК):
 *   POST /api/v7/auth/enter/send     {login, privacy:true}         → {sent, ttl, resend, length, masked, channel, call}
 *        | 422 BAD_LOGIN / CONSENT_REQUIRED | 429 RESEND_WAIT{wait} / RATE_LIMIT | 503 CHANNEL_OFF / SEND_FAILED   — ОДИН ответ для знакомых и новых
 *   POST /api/v7/auth/enter/check    {login, code, back} | {login, via:'call', back}
 *        → {known:true, next} (вход выполнен) | {known:false, channel, need:'email'|'phone', flags, terms, ref}
 *        | 422 BAD_CODE{tries_left} / EMAIL_NOT_RU | 410 CODE_EXPIRED | 409 NO_CODE / EMAIL_NOT_CONFIRMED / NOT_VERIFIED | 429 TOO_MANY_TRIES | 403 ACCOUNT_LOCKED
 *   POST /api/v7/auth/enter/register {kind, name, email (если вход по SMS) | phone (если по e-mail), agree_terms, agree_privacy, ref_code, helper,
 *                                     biz?:{form, inn, name}, password?, password2?}  → те же поля ответа, что POST /api/v7/auth/register
 * Порядок: send → check (код подтверждён) → знакомый: vsrLogin; новый: $_SESSION['vse_new'] на 15 минут → register: профиль + согласие (одна транзакция)
 *   → вход + новая сессия → onRegister() → (номер подтверждён SMS) vsPhoneAfterConfirm() — подарок новичку, ТЗ v7 3.1.3. Своих начислений НЕТ.
 * Согласие на обработку ПДн — галочка шага 1 (отметка времени в сессии, сервер её требует); Соглашение и Оферта — галочка формы «Создать аккаунт».
 * Пароль при регистрации НЕ спрашивается (вход по коду; пароль задаётся в «Безопасности», пакет 16). Выключатель lk_reg.password_at_register = true
 *   возвращает поля пароля (правила те же, что в POST /auth/register). Без пароля в password_hash пишется хэш случайной строки — по паролю не войти.
 */
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/auth/VsPublicAuthAdapter.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/auth/VsAuthOriginalPolicy.php';
vsaoPublicRequest();
require_once __DIR__ . '/lk-register-lib.php';
require_once __DIR__ . '/lk-enter-lib.php';
if (is_file(__DIR__ . '/../../lib/PhoneAfter.php')) require_once __DIR__ . '/../../lib/PhoneAfter.php';   // пакет телефона: vsPhoneAfterConfirm()
if (is_file(__DIR__ . '/ref-guard-lib.php')) require_once __DIR__ . '/ref-guard-lib.php';            // робот-проверяющий промокодов
if (!function_exists('vsmPickHelper') && is_file(__DIR__ . '/mascot-lib.php')) require_once __DIR__ . '/mascot-lib.php';                  // пакет 54: vsmPickHelper()
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/telephony/VsTel.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/telephony/VsTel.php';   // SMS — пакет 58

$act = vslAct();
$m = $_SERVER['REQUEST_METHOD'] ?? '';
if (!vslOn('lk_reg.enter_window')) vslErr(404, 'OFF', 'Не найдено');                 // выключатель окна: выкл. — работают старые /login и /register
if ($m !== 'POST') vslErr(405, 'METHOD', 'Не тот метод');
if ((int)(currentUserId() ?? 0) > 0) vslErr(409, 'ALREADY_LOGGED', 'Вы уже вошли в аккаунт');
$in = vslInput();

/* ---------- 1. отправить код (одинаково для знакомых и новых) ---------- */
if ($act === 'send') {
    if (($in['privacy'] ?? null) !== true) vslErr(422, 'CONSENT_REQUIRED', 'Отметьте согласие на обработку персональных данных');
    vslRateIp('enter_send', 20, 3600);
    vsrRateSess('enter_send', 10, 3600);
    usleep(random_int(40000, 120000));                                                   // ровное время ответа
    $t = vseTarget($in['login'] ?? null);
    if ($t['ch'] === 'sms' && !vsrSmsReady()) vslErr(503,'CHANNEL_OFF','Код по SMS сейчас недоступен — введите e-mail, пришлём код на почту.');
    $r = $t['ch'] === 'sms' ? vsrCodeSend(['channel' => 'sms', 'phone' => $t['to']]) : vseMailCodeSend($t['to']);
    $_SESSION['vse_privacy_at'] = time();                                                // согласие на ПДн дано до отправки кода (пишется в профиль при создании)
    $_SESSION['vse_login'] = ['ch' => $t['ch'], 'to' => $t['to'], 'at' => time()];
    vslOk($r + ['channel' => $t['ch'], 'call' => $t['ch'] === 'sms' && vsrConfFlags()['phone_call']]);
}

/* ---------- 2. проверить код → знакомый входит, новый получает форму ---------- */
if ($act === 'check') {
    vslRateIp('enter_check', 30, 3600);
    vsrRateSess('enter_check', 30, 3600);
    $t = vseTarget($in['login'] ?? null);
    if (($in['via'] ?? '') === 'call') {                                                 // звонок пакета телефона — только под выключателем
        if ($t['ch'] !== 'sms' || !vsrConfFlags()['phone_call'] || !vsePhoneProven($t['to'])) vslErr(409, 'NOT_VERIFIED', 'Подтверждение устарело — получите новый код');
    } elseif ($t['ch'] === 'sms') {
        vsrCodeCheck(['channel' => 'sms', 'phone' => $t['to'], 'code' => $in['code'] ?? '']);   // ставит $_SESSION['phone_verified'] (как раньше)
    } else {
        vseMailCodeCheck($t['to'], $in['code'] ?? '');
    }
    vsaoLoginProof($t); // verified above; lock-time contact recheck prevents detached-contact login
    vslOk(vseAfterProof($t, $in['back'] ?? null));
}

/* ---------- 3. создать аккаунт (только после кода в этой сессии, не позже 15 минут) ---------- */
if ($act === 'register') {
    vslRateIp('register', 10, 3600);
    vsrRateSess('register', 10, 3600);
    $nw = $_SESSION['vse_new'] ?? null;
    if (!is_array($nw) || !in_array($nw['ch'] ?? '', ['sms', 'email'], true) || !is_string($nw['to'] ?? null) || (time() - (int)($nw['at'] ?? 0)) > VSE_NEW_TTL) {
        vslErr(409, 'ENTER_EXPIRED', 'Подтверждение устарело — получите новый код');
    }
    vsaoLoginProof($nw); // server proof, retained request-locally across native session cleanup
    $via = $nw['ch'] === 'sms' ? 'phone' : 'email';
    $privAt = (int)($_SESSION['vse_privacy_at'] ?? 0);

    // поля — те же правила, что в POST /auth/register (сервер повторяет всё; клиенту не верим)
    $kind = in_array($in['kind'] ?? '', ['private', 'business'], true) ? $in['kind'] : '';
    if ($kind === '') vslErr(422, 'BAD_KIND', 'Выберите, для кого аккаунт');
    if ($kind === 'business' && !vslOn('lk_reg.business_card')) $kind = 'private';
    $helper = function_exists('vsmPickHelper') ? vsmPickHelper($in['helper'] ?? null) : null;   // пакет 54: только garik|nika, иначе случайно
    // ДВЕ отдельные отметки (152-ФЗ ст. 9 ч. 1 в ред. 156-ФЗ; пакет 49, версия 2): согласие на ПДн — галочка шага 1 (время в сессии + agree_privacy),
    // Соглашение и ознакомление с Политикой — галочка «Создать аккаунт». Без любой из них аккаунт НЕ создаётся. Оферта — при оплате, не здесь.
    if (($in['agree_privacy'] ?? null) !== true || $privAt <= 0) vslErr(422, 'CONSENT_REQUIRED', 'Нет согласия на обработку персональных данных — начните заново и отметьте его');
    if (($in['agree_terms'] ?? null) !== true) vslErr(422, 'CONSENT_REQUIRED', 'Отметьте: принимаю Пользовательское соглашение');
    $name = vsrNameOk($in['name'] ?? null);
    if ($name === null) vslErr(422, 'BAD_NAME', 'Имя — от 2 до 40 букв; можно пробел и дефис');
    if (vslOn('lk_reg.password_at_register')) {
        $pass = is_string($in['password'] ?? null) ? $in['password'] : ''; $pass2 = is_string($in['password2'] ?? null) ? $in['password2'] : '';
        $plen = mb_strlen($pass);
        if ($plen < 8 || $plen > 72 || !preg_match('~\d~', $pass) || !preg_match('~[A-Za-zА-Яа-яЁё]~u', $pass)) vslErr(422, 'BAD_PASSWORD', 'Пароль — от 8 символов, есть буквы и цифры');
        if (!hash_equals($pass, $pass2)) vslErr(422, 'PASSWORD_MISMATCH', 'Пароли не совпадают');
    } else {
        $pass = bin2hex(random_bytes(32));   // случайная строка: человек её не знает, вход только по коду, пока не задаст пароль в «Безопасности»
    }
    vsaoReferralInput($in); // an unavailable hook must never claim a code was applied
    $code = null; $rawCode = is_string($in['ref_code'] ?? null) ? trim($in['ref_code']) : '';
    if ($rawCode !== '' && vsrFlags()['ref_field']) {
        $code = vsrNormCode($rawCode);
        if ($code === null || vsrInviter($code) === null) vslErr(422, 'REF_CODE_INVALID', VSR_MSG_CODE);
    }                                                                                     // код из ссылки друга окно подставляет в поле само (?ref= / ответ check.ref); стёр — значит без кода
    $pdo = db();
    if ($via === 'phone') {
        $phone = $nw['to'];                                                               // номер ДОКАЗАН кодом из SMS — из сессии, не из запроса
        $st = $pdo->prepare('SELECT id FROM ' . VSR_T_USERS . ' WHERE phone IN (?, ?) AND deleted_at IS NULL LIMIT 1');   // гонка: профиль появился после кода
        $st->execute([$phone, vslPhoneKey($phone)]);
        if ($ex = (int)($st->fetchColumn() ?: 0)) {
            unset($_SESSION['vse_new'], $_SESSION['phone_verified']); vsrLogin($ex); session_regenerate_id(true);
            vslAudit($ex, 'register.existing_login', ['via' => 'enter_sms']);
            vslOk(['ok' => true, 'existing' => true, 'next' => '/account/']);
        }
        $email = vsrEmailCheck($in['email'] ?? null);                                     // обязательный (Соглашение п. 2.1.5); один e-mail = один профиль; ответ нейтральный
    } else {
        $email = vsrEmailCheck($nw['to']);                                                // адрес ДОКАЗАН кодом; российский сервис и «не занят» — как всегда
        $phone = vslPhone($in['phone'] ?? '');                                            // номер НЕ доказан: только формат, в профиль — «не подтверждён»
        if ($phone === null || !preg_match('~^\+79\d{9}$~', $phone)) vslErr(422, 'BAD_PHONE', 'Номер: +7 и 10 цифр, мобильный');
    }
    $biz = null; $fns = ['status' => null, 'name' => null];
    if ($kind === 'business') {
        $biz = vsrBizParse($in['biz'] ?? null);                                           // должность — в бизнес-кабинете (52), здесь не спрашиваем
        vsrInnFree($biz['inn']);
        $fns = vsrFnsCheck($biz['inn'], $biz['kind']);
        if ($fns['name'] && $biz['kind'] !== 'ul') $biz['name'] = $fns['name'];
    }

    $uid = 0; $pid = 0;
    try {
        DB::transaction(function () use (&$uid, &$pid, $phone, $email, $name, $pass, $kind, $biz, $fns, $via, $helper, $privAt) {
            $uid = vsrCreateUser(['phone' => $phone, 'email' => $email, 'name' => $name, 'password' => $pass, 'kind' => $kind, 'via' => $via,
                                  'reg_ip' => (string)($_SERVER['REMOTE_ADDR'] ?? ''), 'reg_device_id' => vsrDeviceId()]);
            if ($uid <= 0) throw new VslFail(500, 'SERVER');
            $pid = vsrPublicIdAssign($uid);
            if ($helper !== null) db()->prepare('UPDATE ' . VSR_T_USERS . ' SET mascot_helper = ? WHERE id = ?')->execute([$helper, $uid]);   // пакет 54
            if ($biz) {
                $q = db()->prepare('SELECT 1 FROM ' . VSR_T_USERS . ' WHERE biz_inn = ? AND id <> ? LIMIT 1 FOR UPDATE'); $q->execute([$biz['inn'], $uid]);
                if ($q->fetchColumn() !== false) throw new VslFail(409, 'INN_UNAVAILABLE', [], 'Этот ИНН сейчас нельзя использовать. Если это ваш бизнес — напишите в поддержку');
                db()->prepare('UPDATE ' . VSR_T_USERS . ' SET ' . VSR_C_ACCOUNT . " = 'business', biz_kind = ?, biz_form = ?, biz_inn = ?, biz_name = ?, biz_position = NULL,
                               biz_check_status = ?, biz_checked_at = UTC_TIMESTAMP() WHERE id = ?")
                    ->execute([$biz['kind'], $biz['form'], $biz['inn'], $biz['name'], $fns['status'] === 'fns_ok' ? 'fns_ok' : 'pending', $uid]);
            }
            // две записи в vs_consents: дата (UTC), редакция документа, редакция Политики, IP маской — vsrConsent() пакета 47 (правка 49 + маска IP, 19.10)
            vsrConsent($uid, 'pd_processing', ['via' => 'enter', 'given_at' => gmdate('Y-m-d\TH:i:s\Z', $privAt)]);   // отметка шага 1 — время отметки
            vsrConsent($uid, 'terms', ['via' => 'enter', 'policy_ack' => true]);                                         // Соглашение + ознакомление с Политикой
        });
    } catch (PDOException $e) {
        if ((string)$e->getCode() === '23000') vslErr(409, 'EMAIL_UNAVAILABLE', 'Этот адрес сейчас нельзя использовать. Укажите другой адрес.');
        throw $e;
    }
    $pass = ''; unset($in['password'], $in['password2']);
    unset($_SESSION['vse_new'], $_SESSION['vse_login'], $_SESSION['vse_privacy_at'], $_SESSION['phone_verified'], $_SESSION['vs_ref'], $_SESSION['vsr_email_ok'], $_SESSION['vsr_code_sess']);
    vsrLogin($uid); session_regenerate_id(true);
    // Registration transaction is complete before recording dashboard consumers.
    try {
        if (feature('dash.enabled')) {
            require_once dirname(__DIR__, 2) . '/lib/dash/VsDash.php';
            vsdClientAdd($uid); vsdTouch($uid);
        }
    } catch (Throwable $e) { error_log('dash59 registration activity: ' . get_class($e)); }

    $r = vsrRequest();
    $u = (class_exists('Users') && method_exists('Users', 'get')) ? Users::get($uid) : null;
    try {
        if (function_exists('onRegister') && is_object($u) && $r !== null) onRegister($u, $code, $r);
        else error_log('[enter] onRegister/Users::get/Request недоступны — код друга и устройство не записаны (ТЗ 3.1.4), профиль ' . $uid);
    } catch (Throwable $e) { error_log('[enter] onRegister: ' . get_class($e)); }
    $bonus = null;
    if ($via === 'phone') try {                                                           // подарок — только за ПОДТВЕРЖДЁННЫЙ номер (как в /auth/register)
        if (function_exists('vsPhoneAfterConfirm')) $bonus = vsPhoneAfterConfirm($pdo, $uid, vslPhoneKey($phone), $r);
        else error_log('[enter] нет vsPhoneAfterConfirm() — lib/PhoneAfter.php (ПРОТОКОЛ 47, 4.2), профиль ' . $uid);
    } catch (Throwable $e) { error_log('[enter] vsPhoneAfterConfirm: ' . get_class($e)); }
    if (function_exists('vsrgSeen')) {
        try {
            vsrgSeen($uid);
            if ($code !== null) { $q = db()->prepare('SELECT id FROM vs_referrals WHERE invitee_id = ? LIMIT 1'); $q->execute([$uid]); if ($rid = (int)$q->fetchColumn()) vsrgCheck($rid, 'register'); }
        } catch (Throwable $e) { error_log('[enter] ref-guard: ' . get_class($e)); }
    }
    if ($biz && $fns['status'] !== 'fns_ok' && function_exists('verificationQueueAdd')) {
        try { verificationQueueAdd($uid, 'business', 'register'); } catch (Throwable $e) { error_log('[enter] verification queue: ' . get_class($e)); }
    }
    vslAudit($uid, 'register', ['kind' => $kind, 'ref' => $code !== null ? 1 : 0, 'via' => $via === 'email' ? 'enter_email' : 'enter_sms'] + ($biz ? ['form' => $biz['form'], 'inn_tail' => substr($biz['inn'], -2), 'fns' => $fns['status']] : []));
    vslOk([
        'ok' => true, 'kind' => $kind,
        'next' => $kind === 'business' ? '/business/?from=register' : '/account/?welcome=1',   // «Обзор»: Гарик/Ника здоровается и уходит (пакет 54, 18.10)
        'biz_status' => $biz ? ($fns['status'] === 'fns_ok' ? 'fns_ok' : 'pending') : null,
        'public_id' => $pid, 'public_id_show' => vsrPublicIdShow($pid),
        'email_masked' => vsrMaskEmail($email), 'email_required' => (bool)vsrFlags()['email_required'],
        'email_verified' => $via === 'email', 'phone_pending' => $via === 'email', 'via' => $via === 'email' ? 'email' : 'sms',
        'bonus' => $bonus,
        'ref' => ['applied' => $code !== null, 'bonus' => vsrInviteeBonus($uid)],
        'terms' => vslReferralTerms(),
    ]);
}
vslErr(404, 'NOT_FOUND', 'Не найдено');
