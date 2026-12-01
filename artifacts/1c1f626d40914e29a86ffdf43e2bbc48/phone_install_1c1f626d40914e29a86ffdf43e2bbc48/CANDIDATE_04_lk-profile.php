<?php
/**
 * ВикСейл — API ЛК «Управление профилем» (/account/profile/). Маршруты /api/v7/lk/profile[/<действие>]:
 *   GET  /api/v7/lk/profile                 профиль владельца (маски контактов, статусы, флаги)
 *   GET  /api/v7/lk/profile/cities?q=       подсказки городов (до 10)
 *   POST /api/v7/lk/profile/save            {name?, about?, city_id?, away_off?}
 *   Номер и способ связи — НЕ здесь: пакет 42 «Связь и номер» (vs_contact_prefs, POST /api/v7/lk/contact/choose).
 *   POST /api/v7/lk/profile/image           multipart: kind=avatar|cover, file  → только через vslImage() (WebP, без EXIF/SVG)
 *   POST /api/v7/lk/profile/image-remove    {kind}
 *   POST /api/v7/lk/profile/email-start     {email}  → код на НОВЫЙ адрес (белый список RU-доменов, 3 в час)
 *   POST /api/v7/lk/profile/email-confirm   {code}   → смена адреса + уведомление на прежний + onContactConfirmed('email')
 *   GET  /api/v7/lk/profile/delete-check    что потеряется (услуги, Кошелёк, ВикКойны, сделки, legal_hold)
 *   POST /api/v7/lk/profile/delete-start    код на подтверждённый e-mail
 *   POST /api/v7/lk/profile/delete          {code, reason?, confirm:true} → скрыть сразу, purge через 30 дней (152-ФЗ ст. 21)
 *   POST /api/v7/lk/profile/undelete        восстановить из обычного сеанса (если сеанс сохранился) — флаг lk_profile.delete_undo (ВКЛ, решение 16.10)
 *   GET  /api/v7/lk/profile/restore-status  экран «Профиль удалён ДД.ММ. Восстановить?» — только «окно восстановления» после входа (vslpRestoreGate)
 *   POST /api/v7/lk/profile/restore         {confirm:true} → профиль активен, объявления в «Архив», отзывы/чаты снова видны, вход в профиль
 *   POST /api/v7/lk/profile/restore-decline оставить удалённым (закрыть окно восстановления)
 *   Карантин номера 90 дней (удалён/заблокирован) — api/lk-profile-restore.php, проверка в пакете телефона ПОСЛЕ звонка: 409 PHONE_QUARANTINE.
 *   Карантин e-mail 90 дней (16.10) — там же; в email-start/email-confirm и регистрации: 409 EMAIL_UNAVAILABLE (тот же ответ, что «занят»).
 *   POST /api/v7/lk/profile/away            только флаг lk_profile.away_mode (ВЫКЛ)
 * Телефон — НЕ здесь: POST /api/v7/auth/phone-confirm (пакет «Телефон звонок Манго», 12.10). ВикКойны — НЕ здесь: onProfileUpdated() ТЗ v7 3.15.2.
 */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/media/VsMediaRules.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/media/VsMediaRules.php';   // 19.10: единые правила файлов (пакет 73)
if (is_file(__DIR__ . '/lk-contact-lib.php')) require_once __DIR__ . '/lk-contact-lib.php';   // пакет 42 «Связь и номер»

/* ======================= АДАПТЕР (заполнить по разведке, этап 0) ======================= */
const VSLP_T_USERS   = 'users';              // колонки: id, name, name_pending, about, city_id, avatar, avatar_status, cover,
                                             // email, email_verified_at, email_norm_hash, phone, phone_verified_at,
                                             // account_type('private'|'business'), created_at, deleted_at, purge_at, legal_hold, away_until
const VSLP_T_CITIES  = 'cities';             // id, name, region
const VSLP_T_CODES   = 'vs_lk_codes';        // sql/profile_install.sql
const VSLP_UPLOAD    = '/uploads/profile/';  // папка без исполнения PHP (см. PROTOCOL этап 1)
const VSLP_NAME_MAX  = 40;
const VSLP_ABOUT_MAX = 500;
const VSLP_CODE_TTL  = 900;                  // 15 минут
const VSLP_PURGE_DAYS = 30;                  // 152-ФЗ / Политика: удаление или обезличивание в течение 30 дней

if (!function_exists('vslpPublicUrl')) {
    /** Адрес публичного профиля на сайте (АДАПТЕР: как на сайте сейчас, например /user/ID или /u/ID). */
    function vslpPublicUrl(int $uid): string { return '/u/' . $uid; }
    /** Отправка письма сайтом (АДАПТЕР: существующий почтовый модуль ТЗ v7, российский сервис). */
    function vslpMail(string $to, string $subject, string $text): void { if (function_exists('sendMail')) sendMail($to, $subject, $text); }
    /** Существующая проверка текста сайта (стоп-слова, контакты). Вернуть true — нужна ручная модерация. */
    function vslpNeedsModeration(string $text): bool { return function_exists('contentNeedsModeration') ? (bool)contentNeedsModeration($text) : true; }
    /** После загрузки фото — конвейер «Безопасность контента» v1.1 блок 4 (премодерация, dHash). Вернуть true — фото на проверке. */
    function vslpImageQueued(int $uid, string $kind, string $file): bool { return function_exists('contentQueueImage') ? (bool)contentQueueImage($uid, $kind, $file) : false; }
    /** Справка для окна удаления (только свои данные). */
    function vslpDeleteFacts(int $uid): array {
        $o = ['active_services' => 0, 'wallet_rub' => 0, 'coins' => 0, 'open_orders' => 0];
        try {
            $st = db()->prepare("SELECT COUNT(*) FROM vs_orders WHERE user_id = ? AND status IN ('paid','active','scheduled')"); $st->execute([$uid]); $o['active_services'] = (int)$st->fetchColumn();
            $st = db()->prepare('SELECT balance_kop FROM vs_wallet_accounts WHERE user_id = ?'); $st->execute([$uid]); $o['wallet_rub'] = ((int)$st->fetchColumn()) / 100;
            if (function_exists('bonusBalanceKop')) $o['coins'] = intdiv((int)bonusBalanceKop($uid), 100);
        } catch (Throwable $e) { error_log('vslp facts: ' . $e->getMessage()); }
        return $o;
    }
    /** Скрыть профиль сразу: снять объявления, остановить услуги, завершить сеансы (АДАПТЕР — функции сайта). */
    function vslpHideNow(int $uid): void {
        if (function_exists('listingsUnpublishAll')) listingsUnpublishAll($uid, 'profile_deleted');
        if (function_exists('sessionsRevokeAll')) sessionsRevokeAll($uid);
    }
    /** Повторный ввод пароля перед сменой подтверждённого e-mail (защита от угона через открытый сеанс).
     *  АДАПТЕР: функция входа сайта authReauthOk($uid, $password); иначе password_verify по колонке хэша пароля;
     *  у входа только по телефону — допустить, если сеанс моложе 10 минут (sessionAgeSec()). */
    function vslpReauth(int $uid, array $u, string $pwd): bool {
        if (function_exists('authReauthOk')) return (bool)authReauthOk($uid, $pwd);
        if (!empty($u['password_hash'])) return $pwd !== '' && password_verify($pwd, (string)$u['password_hash']);
        return function_exists('sessionAgeSec') && (int)sessionAgeSec() <= 600;
    }
    /** Белый список RU-доменов: antifraud.email_whitelist (ТЗ v7 3.13.6, правится в админке). */
    function vslpEmailAllowed(string $email): bool {
        $dom = mb_strtolower(substr(strrchr($email, '@') ?: '', 1));
        $list = function_exists('tariff') ? (array)tariff('antifraud.email_whitelist') : ['mail.ru','bk.ru','inbox.ru','list.ru','internet.ru','yandex.ru','ya.ru','yandex.com','rambler.ru','lenta.ru','ro.ru','myrambler.ru'];
        return $dom !== '' && in_array($dom, $list, true);
    }
}
/* ======================= конец АДАПТЕРА ======================= */
require_once __DIR__ . '/lk-profile-restore.php';   // восстановление в 30 дней + карантин номера 90 дней (16.10)

function vslpMaskPhone(?string $p): ?string { $d = preg_replace('/\D/', '', (string)$p); return strlen($d) === 11 ? '+7 ' . substr($d, 1, 3) . ' •••-••-' . substr($d, -2) : null; }
function vslpMaskEmail(?string $e): ?string {
    if (!$e || !str_contains($e, '@')) return null; [$l, $d] = explode('@', $e, 2);
    return mb_substr($l, 0, 2) . str_repeat('•', max(1, min(6, mb_strlen($l) - 2))) . '@' . $d;
}
function vslpUser(int $uid, bool $lock = false): array {
    $st = db()->prepare('SELECT * FROM ' . VSLP_T_USERS . ' WHERE id = ?' . ($lock ? ' FOR UPDATE' : ''));
    $st->execute([$uid]); $u = $st->fetch(PDO::FETCH_ASSOC);
    if (!$u) throw new VslFail(404, 'NOT_FOUND');
    return $u;
}
function vslpFlags(): array {
    $o = [];
    foreach (['avatar_upload', 'cover', 'away_mode', 'delete_undo', 'field_visibility', 'qr_card'] as $k) $o[$k] = vslOn('lk_profile.' . $k);
    return $o;
}
/** Код: только хэш, 15 минут, 5 попыток. purpose: email_change | delete. */
function vslpCodeNew(int $uid, string $purpose, ?string $target): string {
    $code = (string)random_int(100000, 999999);
    db()->prepare('INSERT INTO ' . VSLP_T_CODES . ' (user_id, purpose, target, code_hash, tries, expires_at, created_at) VALUES (?, ?, ?, ?, 0, UTC_TIMESTAMP() + INTERVAL ? SECOND, UTC_TIMESTAMP())
                   ON DUPLICATE KEY UPDATE target = VALUES(target), code_hash = VALUES(code_hash), tries = 0, expires_at = VALUES(expires_at), created_at = VALUES(created_at)')
        ->execute([$uid, $purpose, $target, hash_hmac('sha256', $code, V7_PEPPER), VSLP_CODE_TTL]);
    return $code;
}
/** Проверка кода. Вызывать ДО DB::transaction(), чтобы счётчик неверных попыток не откатывался. Код одноразовый (DELETE … и проверка rowCount). */
function vslpCodeUse(int $uid, string $purpose, string $code): ?string {
    $st = db()->prepare('SELECT id, target, code_hash, tries, expires_at < UTC_TIMESTAMP() AS expired FROM ' . VSLP_T_CODES . ' WHERE user_id = ? AND purpose = ?');
    $st->execute([$uid, $purpose]); $r = $st->fetch(PDO::FETCH_ASSOC);
    if (!$r || (int)$r['expired']) throw new VslFail(410, 'CODE_EXPIRED');
    if ((int)$r['tries'] >= 5) throw new VslFail(429, 'TOO_MANY_TRIES');
    if (!preg_match('/^\d{6}$/', $code) || !hash_equals((string)$r['code_hash'], hash_hmac('sha256', $code, V7_PEPPER))) {
        db()->prepare('UPDATE ' . VSLP_T_CODES . ' SET tries = tries + 1 WHERE id = ?')->execute([$r['id']]);
        throw new VslFail(422, 'BAD_CODE', ['tries_left' => max(0, 4 - (int)$r['tries'])]);
    }
    $del = db()->prepare('DELETE FROM ' . VSLP_T_CODES . ' WHERE id = ?'); $del->execute([$r['id']]);
    if ($del->rowCount() !== 1) throw new VslFail(410, 'CODE_EXPIRED');   // код уже использован параллельным запросом
    return $r['target'];
}

$act = vslAct();
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

/* ---------- «Передумал — восстановить профиль» (решение 16.10). До vslUid(): обычного сеанса у удалённого профиля нет. ---------- */
if (in_array($act, ['restore-status', 'restore', 'restore-decline'], true)) {
    if (!vslOn('lk_profile.delete_undo')) vslErr(403, 'NOT_AVAILABLE');
    $ruid = vslpRestoreUid();
    if (!$ruid) vslErr(401, 'AUTH');   // окна нет / истекло 15 минут → вход заново (звонок или код на e-mail)
    if ($act === 'restore-status') {
        if ($method !== 'GET') vslErr(405, 'METHOD');
        $u = vslpUser($ruid);
        if (empty($u['deleted_at'])) { unset($_SESSION['vslp_restore']); vslErr(409, 'NOT_DELETED'); }
        $q = db()->prepare('SELECT MAX(until) FROM ' . VSLP_T_QUAR . " WHERE user_id = ? AND reason = 'deleted'"); $q->execute([$ruid]);
        vslOk(['deleted_at' => vslMsk($u['deleted_at'], 'Y-m-d'), 'purge_at' => vslMsk($u['purge_at'], 'Y-m-d'),
               'phone_free_at' => ($t = $q->fetchColumn()) ? vslMsk($t, 'Y-m-d') : null, 'name' => (string)($u['name'] ?? '')]);
    }
    $in = vslInput();   // POST + CSRF
    if ($act === 'restore-decline') { unset($_SESSION['vslp_restore']); vslAudit($ruid, 'restore_declined', []); vslOk(['ok' => true]); }
    if (($in['confirm'] ?? null) !== true) vslErr(400, 'BAD_INPUT');
    vslRate('profile_restore', $ruid, 5, 3600);
    $via = (string)($_SESSION['vslp_restore']['via'] ?? 'phone');
    $r = vslpRestoreDo($ruid, $via);
    unset($_SESSION['vslp_restore']);
    if (function_exists('authLoginUser')) authLoginUser($ruid);   // АДАПТЕР: обычный вход сайта (новый id сеанса), как после успешного входа
    vslOk($r);
}

$uid = vslUid();

/* Первичное подтверждение своего номера: только эти query actions, без изменения общего router/vslAct. */
$phoneAction = vslGet('action');
if (in_array($phoneAction, ['phone-state', 'phone-send', 'phone-confirm'], true)) {
    require_once __DIR__ . '/lk-profile-phone.php';
    vslOk(vslppHandle($phoneAction));
}

/* ---------- GET профиль ---------- */
if ($act === 'profile' && $method === 'GET') {
    $u = vslpUser($uid);
    $city = null;
    if (!empty($u['city_id'])) { $st = db()->prepare('SELECT id, name FROM ' . VSLP_T_CITIES . ' WHERE id = ?'); $st->execute([(int)$u['city_id']]); $city = $st->fetch(PDO::FETCH_ASSOC) ?: null; }
    $img = fn($f) => $f ? VSLP_UPLOAD . rawurlencode(basename((string)$f)) : null;
    vslOk(['profile' => [
        'id' => (int)$u['id'], 'name' => (string)($u['name'] ?? ''), 'name_pending' => $u['name_pending'] ?: null,
        'about' => (string)($u['about'] ?? ''), 'city' => $city ? ['id' => (int)$city['id'], 'name' => (string)$city['name']] : null,
        'avatar' => $img($u['avatar'] ?? null), 'avatar_status' => $u['avatar_status'] ?? 'ok', 'cover' => $img($u['cover'] ?? null),
        'kind' => ($u['account_type'] ?? 'private') === 'business' ? 'business' : 'private',
        'member_since' => vslMsk($u['created_at'], 'Y-m-d'), 'public_url' => vslpPublicUrl($uid),
        'phone' => ['value_masked' => vslpMaskPhone($u['phone'] ?? null), 'verified' => !empty($u['phone_verified_at'])],
        'email' => ['value_masked' => vslpMaskEmail($u['email'] ?? null), 'verified' => !empty($u['email_verified_at'])],
        'contact' => function_exists('vscContactGet') ? vscContactGet($uid) : null,   // пакет 42 «Связь и номер» (vs_contact_prefs)
        'away' => !empty($u['away_until']) ? ['until' => vslMsk($u['away_until'], 'Y-m-d')] : null,
        'deletion' => !empty($u['deleted_at']) ? ['requested_at' => vslMsk($u['deleted_at']), 'purge_at' => vslMsk($u['purge_at'], 'Y-m-d'), 'restore_until' => vslMsk($u['purge_at'], 'Y-m-d')] : null,
    ], 'flags' => vslpFlags()]);
}

/* ---------- города ---------- */
if ($act === 'cities' && $method === 'GET') {
    $q = vslText(vslGet('q'), 40);
    if (mb_strlen($q) < 2) vslOk(['items' => []]);
    $st = db()->prepare('SELECT id, name, region FROM ' . VSLP_T_CITIES . ' WHERE name LIKE ? ORDER BY name LIMIT 10');
    $st->execute([addcslashes($q, '%_\\') . '%']);
    vslOk(['items' => array_map(fn($r) => ['id' => (int)$r['id'], 'name' => (string)$r['name'], 'region' => (string)($r['region'] ?? '')], $st->fetchAll(PDO::FETCH_ASSOC))]);
}

/* АУДИТ-3 19-10 — исправлено (152-ФЗ): при замене и удалении фото профиля/обложки прежний файл удаляется с диска
   (раньше оставался в /uploads/profile/ и открывался по прямой ссылке). Удаляется, только если на имя больше никто не ссылается. */
if (!function_exists('vslpImageCur')) {
    function vslpImageName(?string $n): ?string {
        return is_string($n) && $n !== '' && preg_match('#^[A-Za-z0-9_-]{8,64}(/[A-Za-z0-9_-]{1,64})*\.webp$#', $n) ? $n : null;   // формат vslImage
    }
    function vslpImageCur(int $uid, string $col): ?string {
        $col = $col === 'cover' ? 'cover' : 'avatar';                     // белый список колонок
        $q = db()->prepare('SELECT ' . $col . ' FROM ' . VSLP_T_USERS . ' WHERE id = ?'); $q->execute([$uid]);
        return vslpImageName((string)($q->fetchColumn() ?: ''));
    }
    function vslpImageDrop(string $name): void {
        try {
            $n = vslpImageName($name); if (!$n) return;
            $q = db()->prepare('SELECT 1 FROM ' . VSLP_T_USERS . ' WHERE avatar = ? OR cover = ? LIMIT 1'); $q->execute([$n, $n]);
            if ($q->fetchColumn()) return;                                // ещё используется (на проверке, у другого поля)
            $dir = rtrim((string)($_SERVER['DOCUMENT_ROOT'] ?? ''), '/') . VSLP_UPLOAD; $base = realpath($dir);
            $f = $dir . $n; $real = realpath($f);
            if ($base && $real && str_starts_with($real, $base . DIRECTORY_SEPARATOR) && is_file($real) && !is_link($f)) @unlink($real);
            if (function_exists('contentDropImage')) contentDropImage('profile', $n);   // АДАПТЕР: копии конвейера v1.1 (превью, dHash), если есть
        } catch (Throwable $e) { error_log('lk-profile image drop: ' . get_class($e)); }
    }
}

/* ---------- фото (multipart, свой CSRF) ---------- */
if ($act === 'image') {
    if ($method !== 'POST') vslErr(405, 'METHOD');
    if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');
    if (!vslOn('lk_profile.avatar_upload')) vslErr(403, 'NOT_AVAILABLE');
    $kind = ($_POST['kind'] ?? '') === 'cover' ? 'cover' : 'avatar';
    if ($kind === 'cover' && !vslOn('lk_profile.cover')) vslErr(403, 'NOT_AVAILABLE');
    vslRate('profile_image', $uid, 20, 3600);
    $name = vslImage($_FILES['file'] ?? [], $_SERVER['DOCUMENT_ROOT'] . VSLP_UPLOAD, $kind === 'cover' ? (function_exists('vsMediaNum') ? vsMediaNum('profile_cover', 'max_side', 1600) : 1600) : 800, $kind);   // 19.10: обложка — из единых правил (пакет 73); аватар — старый путь 800 px, после 71 — только 71   // обёртка над конвейером v1.1
    $queued = vslpImageQueued($uid, $kind, $name);
    $col = $kind === 'cover' ? 'cover' : 'avatar';
    $old = vslpImageCur($uid, $col);                                     // АУДИТ-3 19-10 — исправлено: прежний файл — с диска после замены
    db()->prepare('UPDATE ' . VSLP_T_USERS . " SET $col = ?" . ($kind === 'avatar' ? ', avatar_status = ?' : ', avatar_status = avatar_status') . ' WHERE id = ?')
        ->execute($kind === 'avatar' ? [$name, $queued ? 'moderation' : 'ok', $uid] : [$name, $uid]);
    if ($old !== null && $old !== $name) vslpImageDrop($old);           // АУДИТ-3 19-10 — исправлено (152-ФЗ)
    vslAudit($uid, 'profile_image', ['kind' => $kind]);
    $coin = (!$queued && $kind === 'avatar') ? vslpProfileBonus($uid) : [];   // ТЗ v7 3.15.2: +20 за заполненный профиль, если это фото было последним шагом
    vslOk(['ok' => true, 'moderation' => $queued] + $coin);
}

/* ---------- ВикКойны за заполненный профиль (ТЗ v7 3.15) — только ПОКАЗ того, что начислила функция ТЗ ---------- */
if (!function_exists('vslpProfileBonus')) {
    /** Вызывает onProfileUpdated() ТЗ и сообщает, появилось ли начисление profile_complete именно сейчас.
        Сумма — из журнала ТЗ vs_useful_action_events (tariff useful_actions.actions.profile_complete), своих чисел нет. */
    function vslpProfileBonus(int $uid): array {
        if (!function_exists('onProfileUpdated') || !class_exists('Users')) return [];
        $q = db()->prepare("SELECT e.awarded, l.status FROM vs_useful_action_events e LEFT JOIN vs_bonus_ledger l ON l.id = e.lot_id AND l.user_id = e.user_id
                            WHERE e.user_id = ? AND e.action = 'profile_complete' AND e.ref_id = 0");
        $q->execute([$uid]); $before = $q->fetch(PDO::FETCH_ASSOC);
        onProfileUpdated(Users::get($uid));                                   // +20 один раз — ТЗ v7 3.15.2 (потолок, риск, леджер — внутри ТЗ)
        if ($before) return [];                                               // уже было раньше — тост не нужен
        $q->execute([$uid]); $after = $q->fetch(PDO::FETCH_ASSOC);
        if (!$after || (int)$after['awarded'] <= 0) return [];
        $out = ['bonus' => ['amount' => (int)$after['awarded'], 'state' => in_array($after['status'], ['hold', 'review'], true) ? 'review' : 'active', 'reason' => 'profile_complete']];
        if (function_exists('bonusBalanceKop')) $out['vikcoin_balance'] = intdiv((int)bonusBalanceKop($uid), 100);
        return $out;
    }
}

/* ---------- справка перед удалением (GET) ---------- */
if ($act === 'delete-check' && $method === 'GET') {
    $u = vslpUser($uid);
    vslOk(['legal_hold' => !empty($u['legal_hold']), 'has_email' => !empty($u['email_verified_at'])] + vslpDeleteFacts($uid));
}

$in = vslInput();

if ($act === 'image-remove') {
    $col = ($in['kind'] ?? '') === 'cover' ? 'cover' : 'avatar';
    $old = vslpImageCur($uid, $col);                                     // АУДИТ-3 19-10 — исправлено (152-ФЗ): удалённое фото больше не открывается по прямой ссылке
    db()->prepare('UPDATE ' . VSLP_T_USERS . " SET $col = NULL WHERE id = ?")->execute([$uid]);
    if ($old !== null) vslpImageDrop($old);
    vslAudit($uid, 'profile_image_remove', ['kind' => $col]);
    vslOk(['ok' => true]);
}

/* ---------- сохранение ---------- */
if ($act === 'save') {
    $res = DB::transaction(function () use ($uid, $in) {
        $u = vslpUser($uid, true); $set = []; $args = []; $mod = false;
        if (array_key_exists('name', $in)) {
            $name = vslText($in['name'], VSLP_NAME_MAX);
            if ($name === '' || preg_match('/(\d[\d\s()-]{6,}\d)|https?:|www\.|@/ui', $name)) throw new VslFail(422, 'NAME_BAD');
            if ($name !== (string)$u['name']) {
                vslRate('profile_name', $uid, 3, 30 * 86400);
                if (vslpNeedsModeration($name)) { $set[] = 'name_pending = ?'; $args[] = $name; $mod = true; }
                else { $set[] = 'name = ?'; $args[] = $name; $set[] = 'name_pending = NULL'; }
            }
        }
        if (array_key_exists('about', $in)) {
            $about = vslText($in['about'], VSLP_ABOUT_MAX, true);
            if (preg_match('/(\+?\d[\d\s()-]{8,}\d)|https?:|www\.|[a-z0-9._-]+@[a-z0-9-]+\.[a-z]/ui', $about)) throw new VslFail(422, 'ABOUT_CONTACTS');
            $set[] = 'about = ?'; $args[] = $about;
        }
        if (array_key_exists('city_id', $in)) {
            if ($in['city_id'] === null || $in['city_id'] === '') { $set[] = 'city_id = NULL'; }
            else {
                $cid = vslId($in['city_id']); $st = db()->prepare('SELECT 1 FROM ' . VSLP_T_CITIES . ' WHERE id = ?'); $st->execute([$cid]);
                if (!$st->fetchColumn()) throw new VslFail(422, 'CITY_BAD');
                $set[] = 'city_id = ?'; $args[] = $cid;
            }
        }
        if (!empty($in['away_off'])) { $set[] = 'away_until = NULL'; }
        if (!$set) return ['name_moderation' => false];
        $args[] = $uid;
        db()->prepare('UPDATE ' . VSLP_T_USERS . ' SET ' . implode(', ', $set) . ' WHERE id = ?')->execute($args);
        return ['name_moderation' => $mod];
    });
    vslAudit($uid, 'profile_save', ['fields' => array_keys($in)]);
    $coin = vslpProfileBonus($uid);   // +20 ВикКойнов один раз — ТЗ v7 3.15.2 (тост и счётчики — на странице)
    vslOk(['ok' => true] + $res + $coin);
}

/* ---------- смена e-mail ---------- */
if ($act === 'email-start') {
    vslRate('email_change', $uid, 3, 3600);   // ДО проверок: нельзя перебирать занятые адреса и пароль
    $email = mb_strtolower(vslText($in['email'] ?? '', 120));
    if (!filter_var($email, FILTER_VALIDATE_EMAIL)) vslErr(422, 'BAD_INPUT');
    if (!vslpEmailAllowed($email)) vslErr(422, 'EMAIL_NOT_RU');
    $u = vslpUser($uid);
    if (!empty($u['email_verified_at']) && !vslpReauth($uid, $u, is_string($in['password'] ?? null) ? $in['password'] : '')) {
        vslAudit($uid, 'email_change_reauth_fail', []);
        vslErr(403, 'REAUTH');
    }
    if ($email === mb_strtolower((string)$u['email']) && !empty($u['email_verified_at'])) vslErr(409, 'EMAIL_SAME');
    $st = db()->prepare('SELECT 1 FROM ' . VSLP_T_USERS . ' WHERE LOWER(email) = ? AND id <> ? LIMIT 1'); $st->execute([$email, $uid]);
    if ($st->fetchColumn()) vslpEmailUnavailable();   // занят (в т. ч. удалённым профилем до обезличивания) — тот же ответ, что карантин (16.10)
    vslpEmailQuarantineGuard($email, $uid);           // адрес удалённого/заблокированного профиля — 90 дней (Соглашение п. 2.6)
    $code = vslpCodeNew($uid, 'email_change', $email);
    vslpMail($email, 'Код подтверждения e-mail ВикСейл', "Код: $code\nДействует 15 минут. Если вы не меняли адрес в профиле ВикСейл — просто удалите это письмо.");
    vslAudit($uid, 'email_change_start', ['domain' => substr(strrchr($email, '@'), 1)]);
    vslOk(['sent' => true, 'masked' => vslpMaskEmail($email), 'ttl' => VSLP_CODE_TTL]);
}
if ($act === 'email-confirm') {
    vslRate('email_confirm', $uid, 10, 900);
    $code = preg_replace('/\D/', '', (string)($in['code'] ?? ''));
    $old = null;
    $email = (string)vslpCodeUse($uid, 'email_change', $code);
    $new = DB::transaction(function () use ($uid, $email, &$old) {
        $u = vslpUser($uid, true); $old = $u['email_verified_at'] ? (string)$u['email'] : null;
        $st = db()->prepare('SELECT 1 FROM ' . VSLP_T_USERS . ' WHERE LOWER(email) = ? AND id <> ? LIMIT 1'); $st->execute([$email, $uid]);
        if ($st->fetchColumn() || vslpEmailQuarantined($email, $uid)) throw new VslFail(409, 'EMAIL_UNAVAILABLE', [], 'Этот адрес сейчас нельзя использовать. Укажите другой адрес.');
        db()->prepare('UPDATE ' . VSLP_T_USERS . ' SET email = ?, email_verified_at = UTC_TIMESTAMP(), email_norm_hash = ? WHERE id = ?')
            ->execute([$email, function_exists('normEmail') ? hash_hmac('sha256', normEmail($email), V7_PEPPER) : null, $uid]);   // ТЗ v7 3.13.6
        return $email;
    });
    if ($old && mb_strtolower($old) !== mb_strtolower($new)) vslpMail($old, 'E-mail в профиле ВикСейл изменён', 'В вашем профиле ВикСейл указан новый e-mail: ' . vslpMaskEmail($new) . ". Если это были не вы — сразу напишите на support@viksale.ru.");
    if (function_exists('sessionsRevokeOthers')) sessionsRevokeOthers($uid);   // АДАПТЕР: завершить другие сеансы после смены адреса
    if (session_status() === PHP_SESSION_ACTIVE) session_regenerate_id(true);   // аудит g2: новый id сеанса после смены контакта входа
    vslAudit($uid, 'email_changed', []);
    $bonus = null;
    if (function_exists('onContactConfirmed') && class_exists('Users')) { $r = onContactConfirmed(Users::get($uid), 'email', $GLOBALS['request'] ?? null); if (is_array($r)) $bonus = $r; }   // ТЗ v7 3.1.3; подарок — только раз
    if (function_exists('privateBadgeEvaluate') && class_exists('Users')) privateBadgeEvaluate(Users::get($uid));   // пересчёт «Контакты подтверждены» (3.16.2)
    $out = ['confirmed' => true] + ($bonus ? ['bonus' => $bonus] : []);
    if ($bonus && (int)($bonus['amount'] ?? 0) > 0 && function_exists('bonusBalanceKop')) $out['vikcoin_balance'] = intdiv((int)bonusBalanceKop($uid), 100);   // счётчики ЛК — сразу
    vslOk($out);
}

/* ---------- удаление профиля ---------- */
if ($act === 'delete-start') {
    $u = vslpUser($uid);
    if (!empty($u['legal_hold'])) vslErr(409, 'LEGAL_HOLD');
    if (empty($u['email_verified_at'])) vslErr(409, 'NO_EMAIL');
    vslRate('delete_code', $uid, 3, 3600);
    $code = vslpCodeNew($uid, 'delete', null);
    vslpMail((string)$u['email'], 'Код для удаления профиля ВикСейл', "Код: $code\nДействует 15 минут. Если вы не удаляли профиль — не сообщайте код никому и смените пароль.");
    vslAudit($uid, 'delete_start', []);
    vslOk(['sent' => true, 'masked' => vslpMaskEmail((string)$u['email'])]);
}
if ($act === 'delete') {
    if (($in['confirm'] ?? null) !== true) vslErr(400, 'BAD_INPUT');
    $reason = in_array($in['reason'] ?? '', ['', 'sold', 'other_site', 'spam', 'privacy', 'other'], true) ? (string)$in['reason'] : '';
    $code = preg_replace('/\D/', '', (string)($in['code'] ?? ''));
    vslpCodeUse($uid, 'delete', $code);
    $purge = DB::transaction(function () use ($uid) {
        $u = vslpUser($uid, true);
        if (!empty($u['legal_hold'])) throw new VslFail(409, 'LEGAL_HOLD');
        // Erase only private profile FIO on native deletion; archive cases and other settings remain.
        db()->prepare("UPDATE vs_user_prefs SET prefs = JSON_REMOVE(prefs, '$.\"owner64.private_profile.v1\"'), updated_at = UTC_TIMESTAMP() WHERE user_id = ? AND JSON_CONTAINS_PATH(prefs, 'one', '$.\"owner64.private_profile.v1\"')")->execute([$uid]);
        db()->prepare('UPDATE ' . VSLP_T_USERS . ' SET deleted_at = UTC_TIMESTAMP(), purge_at = UTC_TIMESTAMP() + INTERVAL ? DAY WHERE id = ? AND deleted_at IS NULL')->execute([VSLP_PURGE_DAYS, $uid]);
        vslpQuarantineAdd($uid, $u['phone'] ?? null, 'deleted');   // 90 дней номер нельзя для НОВОГО профиля (16.10); хранится только HMAC
        vslpEmailQuarantineAdd($uid, $u['email'] ?? null, 'deleted');   // и e-mail — 90 дней (16.10); только отпечаток
        $st = db()->prepare('SELECT purge_at FROM ' . VSLP_T_USERS . ' WHERE id = ?'); $st->execute([$uid]);
        return (string)$st->fetchColumn();
    });
    vslAudit($uid, 'profile_deleted', ['reason' => $reason]);
    $du = vslpUser($uid);
    $undo = vslOn('lk_profile.delete_undo');
    $q = db()->prepare('SELECT MAX(until) FROM ' . VSLP_T_QUAR . " WHERE user_id = ? AND reason = 'deleted'"); $q->execute([$uid]); $free = (string)$q->fetchColumn();
    if (!empty($du['email'])) vslpMail((string)$du['email'], 'Профиль ВикСейл удалён', 'Профиль скрыт. ' . ($undo ? 'Передумаете — до ' . vslMsk($purge, 'd.m.Y') . ' войдите по телефону или e-mail и восстановите профиль. После этой даты ' : 'До ' . vslMsk($purge, 'd.m.Y') . ' ') . "данные будут удалены или обезличены.\nЕсли это были не вы — сразу напишите на support@viksale.ru.");
    vslpHideNow($uid);   // объявления сняты, сеансы завершены; обезличивание — cron profile_purge (PROTOCOL этап 4)
    vslOk(['deleted' => true, 'purge_at' => vslMsk($purge, 'Y-m-d'), 'restore_until' => $undo ? vslMsk($purge, 'Y-m-d') : null, 'phone_free_at' => $free !== '' ? vslMsk($free, 'Y-m-d') : null]);
}
if ($act === 'undelete') {
    if (!vslOn('lk_profile.delete_undo')) vslErr(403, 'NOT_AVAILABLE');
    vslRate('profile_restore', $uid, 5, 3600);
    $u = vslpUser($uid);
    if (!vslpReauth($uid, $u, is_string($in['password'] ?? null) ? $in['password'] : '')) { vslAudit($uid, 'restore_reauth_fail', []); vslErr(403, 'REAUTH'); }
    vslOk(vslpRestoreDo($uid, 'session'));
}
if ($act === 'away') {
    if (!vslOn('lk_profile.away_mode')) vslErr(403, 'NOT_AVAILABLE');
    $d = DateTimeImmutable::createFromFormat('!Y-m-d', (string)($in['until'] ?? ''), new DateTimeZone('Europe/Moscow'));
    if (!$d || $d < new DateTimeImmutable('today', new DateTimeZone('Europe/Moscow')) || $d > new DateTimeImmutable('+90 days')) vslErr(422, 'BAD_INPUT');
    db()->prepare('UPDATE ' . VSLP_T_USERS . ' SET away_until = ? WHERE id = ?')->execute([$d->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s'), $uid]);
    if (!empty($in['pause']) && function_exists('listingsPauseAll')) listingsPauseAll($uid, 'away');   // АДАПТЕР
    vslOk(['ok' => true]);
}
vslErr(404, 'NOT_FOUND');
