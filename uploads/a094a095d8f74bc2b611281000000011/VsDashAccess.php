<?php
/**
 * ВикСейл — пакет 59. ДОСТУП: вход по коду из письма + «Журнал действий Владельца». Подготовлено заранее, по умолчанию:
 *   — «Режим наладки: вход без кода» ВКЛЮЧЁН (все заходят как сейчас); выключает только Владелец, с предупреждением;
 *   — «Журнал действий Владельца» ВЫКЛЮЧЕН; включает только Владелец (сотрудники должны быть уведомлены — строка в памятке «Администрация» и регламент).
 * Код: 6 цифр, срок 10 мин, 5 попыток, затем блок 15 мин; отправка не чаще 3 раз за 15 мин. Хранится только HMAC кода. Письмо — почтовый модуль 49 (служебные письма).
 * Области (scope): admin — вход в админку целиком (Владелец); journal — журнал Владельца; finance — категория «Финансы», 30 мин бездействия (Владелец и Бухгалтер).
 */
declare(strict_types=1);
if (!function_exists('vsdSet')) {
require_once __DIR__ . '/VsDash.php';

define('VSDASH_SCOPES', ['admin' => ['owner'], 'journal' => ['owner'], 'finance' => ['owner', 'accountant'],
    'login' => ['owner', 'admin', 'accountant', 'moderator', 'support', 'editor', 'ads'], 'confirm' => ['owner', 'admin', 'accountant', 'moderator', 'support', 'editor', 'ads']]);   // ОТВЕТЫ ИГОРЯ 18-10: роль security убрана
/** Пункты меню, для которых нужна область «Бухгалтерия» / «Журнал» (проверяют страницы и API; список дублируется в vs-dash.js — SCOPE). */
define('VSDASH_SCOPE_ITEMS', ['owner_audit' => 'journal', 'owner_archive' => 'journal']);   // + все пункты группы «Финансы» (menu59.json, scope finance) — vsdFinanceKeys()
define('VSDASH_FIN_IDLE', 1800);                                                                         // «Финансы»: код действует 30 мин БЕЗДЕЙСТВИЯ (каждое открытие продлевает)
if (!function_exists('vsOwnerReq') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php';   // 19.10: реквизиты — ядро VsOwnerCfg
define('VSDASH_SET_DEF', ['setup_mode' => '1', 'email_owner' => (function_exists('vsOwnerCfg') ? vsOwnerCfg()['owner_email'] : ''), 'email_accountant' => (function_exists('vsOwnerCfg') ? vsOwnerCfg()['acc_email'] : ''), 'oa_on' => '0', 'oa_days' => '365']);

/* ---------- ЯКОРЬ: защищённый файл пакета 60 (вне папки сайта) — ЕДИНЫЙ источник id и почт Владельца и Бухгалтера ----------
   Если файл есть: почты Владельца и Бухгалтера для кодов берутся ТОЛЬКО из него и из админки не меняются (меняет Игорь на хостинге);
   роль «Владелец»/«Бухгалтер» в дашборде получает только id из файла (запись в vs_admin_roles без файла роль не даёт). Остальные сотрудники — vs_dash_staff. */
function vsdAnchor(): array {
    static $a = null; if ($a !== null) return $a; $a = [];
    $f = (string)(getenv('VS_PAYSYS_CONFIG') ?: dirname((string)$_SERVER['DOCUMENT_ROOT']) . '/config/paysys.php');
    try { if (is_file($f) && is_readable($f)) { $c = include $f; if (is_array($c)) $a = $c; } } catch (Throwable $e) { error_log('dash59 anchor: ' . get_class($e)); }
    return $a;
}
function vsdAnchorEmail(string $role): string {
    $a = vsdAnchor(); $e = (string)($a[$role === 'owner' ? 'owner_email' : 'accountant_email'] ?? '');
    return filter_var($e, FILTER_VALIDATE_EMAIL) ? $e : '';
}

/* ---------- настройки (таблица vs_dash_settings; меняет только Владелец) ---------- */
function vsdSet(string $k): string {
    if ($k === 'email_owner' && vsdAnchorEmail('owner') !== '') return vsdAnchorEmail('owner');            // якорь 60 — главнее базы
    if ($k === 'email_accountant' && vsdAnchorEmail('accountant') !== '') return vsdAnchorEmail('accountant');
    static $c = null;
    if ($c === null) { $c = []; foreach (vsdRows('SELECT k, v FROM vs_dash_settings') as $r) $c[$r['k']] = (string)$r['v']; }
    return $c[$k] ?? (VSDASH_SET_DEF[$k] ?? '');
}
function vsdSetSave(array $A, array $in, $password = null): array {
    if ($A['role'] !== 'owner') vslErr(403, 'FORBIDDEN', 'Настройки входа меняет только Владелец');
    $ch = [];
    foreach (['email_owner', 'email_accountant'] as $k) if (array_key_exists($k, $in) && vsdAnchorEmail($k === 'email_owner' ? 'owner' : 'accountant') !== '' && mb_strtolower(trim((string)$in[$k])) !== vsdSet($k)) vslErr(409, 'ANCHORED', 'Эта почта задана в защищённом файле на хостинге — из админки не меняется');
    foreach (['email_owner', 'email_accountant'] as $k) if (array_key_exists($k, $in)) {
        $e = mb_strtolower(trim((string)$in[$k]));
        if (!filter_var($e, FILTER_VALIDATE_EMAIL) || strlen($e) > 190 || preg_match('/[\r\n]/', $e)) vslErr(422, 'BAD_EMAIL', 'Проверьте адрес почты');
        $ch[$k] = $e;
    }
    if (array_key_exists('setup_mode', $in)) $ch['setup_mode'] = !empty($in['setup_mode']) ? '1' : '0';
    if (array_key_exists('oa_on', $in)) $ch['oa_on'] = !empty($in['oa_on']) ? '1' : '0';
    if (array_key_exists('oa_days', $in)) { $d = (int)$in['oa_days']; if (!in_array($d, [90, 180, 365, 1095], true)) vslErr(422, 'BAD_DAYS'); $ch['oa_days'] = (string)$d; }
    if ((isset($ch['setup_mode']) && $ch['setup_mode'] === '0') || isset($ch['email_owner']) || (isset($ch['oa_on']) && $ch['oa_on'] === '0')) vsdPassword($A, $password);
    if (isset($ch['email_owner']) || isset($ch['email_accountant'])) vsdConfirm($A, 'Смена почты для кодов');   // выключение наладки и смена адреса Владельца — с паролем
    $st = vsdDb()->prepare('INSERT INTO vs_dash_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)');
    foreach ($ch as $k => $v) {
        $before = vsdSet($k); $st->execute([$k, $v, $A['id']]);
        vsdOA($A, 'access', 'change', 'Настройка ' . $k, ['v' => str_starts_with($k, 'email') ? vsdEmailMask($before) : $before], ['v' => str_starts_with($k, 'email') ? vsdEmailMask($v) : $v]);
    }
    vsdLog($A, 'access_settings', implode(',', array_keys($ch)));
    if (array_intersect(array_keys($ch), ['email_owner', 'email_accountant', 'setup_mode', 'oa_on'])) vsdAlarm($A, 'Настройки входа: ' . implode(', ', array_keys($ch)));
    return ['ok' => true];
}
function vsdEmailMask(string $e): string { $p = explode('@', $e, 2); return count($p) === 2 ? mb_substr($p[0], 0, 2) . '***@' . $p[1] : '—'; }
function vsdAccessInfo(array $A): array {
    $ok = []; foreach (['login', 'admin', 'journal', 'finance'] as $s) $ok[$s] = vsdGateOk($A, $s, false);   // опрос счётчиков НЕ продлевает «Финансы»
    return ['setup' => vsdSet('setup_mode') === '1', 'ok' => $ok, 'oa_on' => vsdSet('oa_on') === '1'];
}

/* ---------- вход по коду ---------- */
function vsdScopeNeeded(array $A, string $scope): bool {
    if ($scope === 'finance') return true;                                                     // АУДИТ 19-10 — исправлено (решение Игоря 17.10): «Финансы» — ТОЛЬКО по коду, для ВСЕХ ролей, и в наладке тоже
    if (vsdSet('setup_mode') === '1') return false;                                          // режим наладки — коды не спрашиваем
    return in_array($A['role'], VSDASH_SCOPES[$scope] ?? [], true);                            // остальным ролям этот код не нужен (их и так не пустят права)
}
function vsdGateOk(array $A, string $scope, bool $touch = true): bool {
    if (!vsdScopeNeeded($A, $scope)) return true;
    if (session_status() !== PHP_SESSION_ACTIVE) session_start();
    $t = (int)($_SESSION['vsd_code'][$scope] ?? 0);
    if ($scope === 'finance') {                                                                      // скользящий срок: 30 мин бездействия
        $ok = $t > time() - VSDASH_FIN_IDLE && (int)($_SESSION['vsd_code_admin'] ?? 0) === $A['id'];
        if ($ok && $touch) $_SESSION['vsd_code']['finance'] = time();
        return $ok;
    }
    if ($scope === 'admin') $t = max($t, (int)($_SESSION['vsd_code']['login'] ?? 0));
    if ($scope === 'login') $t = max($t, (int)($_SESSION['vsd_code']['admin'] ?? 0));
    return $t > time() - 12 * 3600 && (int)($_SESSION['vsd_code_admin'] ?? 0) === $A['id'];    // 12 часов в рамках этой сессии
}
/** АУДИТ 19-10 — исправлено: общий вход «Финансов» для пакетов 60/61 (они вызывают vsdFinanceOk, а функции не было — разделы 60/61 не открывались). */
function vsdFinanceOk(array $A): bool { return vsdGateOk($A, 'finance'); }
/** Страницы: если нужен код — отправить на страницу кода. API: ошибка CODE_REQUIRED (страница сама покажет окно кода). */
function vsdGate(array $A, string $scope, bool $api = true): void {
    if (vsdGateOk($A, $scope)) return;
    if ($api) vslErr(403, 'CODE_REQUIRED', 'Нужен код из письма', ['scope' => $scope]);
    header('Location: /admin2/code.php?scope=' . rawurlencode($scope) . '&back=' . rawurlencode((string)($_SERVER['REQUEST_URI'] ?? '/admin2/'))); exit;
}
/** Куда код: login/admin/finance — на почту самого сотрудника (vs_dash_staff); confirm — Владельцу (или Бухгалтеру, если действует Бухгалтер). */
function vsdCodeTo(array $A, string $scope): string {
    if ($scope === 'confirm') return $A['role'] === 'accountant' ? vsdSet('email_accountant') : vsdSet('email_owner');
    if (in_array($A['role'], ['owner', 'accountant'], true) && vsdAnchorEmail($A['role']) !== '') return vsdAnchorEmail($A['role']);   // якорь 60
    $own = (string)(vsdOne('SELECT email FROM vs_dash_staff WHERE admin_id = :a', ['a' => $A['id']]) ?? '');
    if (filter_var($own, FILTER_VALIDATE_EMAIL)) return $own;
    return $A['role'] === 'accountant' ? vsdSet('email_accountant') : vsdSet('email_owner');
}
/** ЗАКОН Игоря 17.10: подтверждение важных действий (пароли, почты, роли, ключи, реквизиты, банки, доставка) — только кодом на почту Владельца/Бухгалтера.
 *  В режиме наладки — без кода. Код действует на ОДНО действие в течение 10 минут. Вызывать в каждом обработчике важного действия (свои и пакеты 25/26/60/61). */
function vsdConfirm(array $A, string $what, bool $always = false): void {
    if (!$always && vsdSet('setup_mode') === '1') return;                                         // $always — пароль Владельца и центральный пароль: код ВСЕГДА, даже в наладке
    if (session_status() !== PHP_SESSION_ACTIVE) session_start();
    vsdConfirmBound($A, $what);                                                                  // АУДИТ 19-10 — исправлено: код привязан к действию (hash($what))
    vsdOA($A, 'confirm', 'change', 'Подтверждено кодом: ' . mb_substr($what, 0, 120));
}
/** АУДИТ 19-10 — исправлено: код из письма действует только на то действие, которое его запросило.
 *  Первый вызов действия без кода запоминает hash(admin|what) и отвечает CONFIRM_REQUIRED; код, введённый после этого, принимается
 *  только при повторе ТОГО ЖЕ действия. Другое действие с «чужим» свежим кодом — код сгорает, нужен новый. */
function vsdConfirmBound(array $A, string $what): void {
    if (session_status() !== PHP_SESSION_ACTIVE) session_start();
    $h = hash('sha256', (int)$A['id'] . '|' . $what);
    $t = (int)($_SESSION['vsd_code']['confirm'] ?? 0);
    $okCode = $t >= time() - 600 && (int)($_SESSION['vsd_code_admin'] ?? 0) === (int)$A['id'];
    $okFor = hash_equals((string)($_SESSION['vsd_code']['confirm_for'] ?? ''), $h);
    if (!$okCode || !$okFor) {
        unset($_SESSION['vsd_code']['confirm']);                                                 // чужой или старый код не переносится на другое действие
        $_SESSION['vsd_code']['confirm_for'] = $h;
        vslErr(403, 'CONFIRM_REQUIRED', 'Подтвердите кодом из письма', ['what' => $what]);
    }
    unset($_SESSION['vsd_code']['confirm'], $_SESSION['vsd_code']['confirm_for']);              // одно действие — один код
}
/** Пароли, почты, роли, заведение/удаление администраторов: ТОЛЬКО Владелец и Бухгалтер — ВСЕГДА, в том числе в режиме наладки (решение Игоря 17.10).
 *  Администратор не меняет никакие пароли — ни свой, ни чужие, ни центральный. Пароль/почту Владельца и центральный пароль — только сам Владелец. */
function vsdCanCred(array $A): bool { return in_array($A['role'], ['owner', 'accountant'], true); }
/** Разделы Владельца (профиль Владельца, журнал Владельца, «Кто что делал», вход по коду и журнал, пароли и роли, правка «Администрации»):
 *  Администратору (и другим ролям) — НИКОГДА, даже в наладке: «страница не найдена» + письмо Владельцу. Бухгалтеру — только «Сотрудники и роли» (пароли/почты, без ролей). */
define('VSDASH_OWNER_AREAS', ['owner_profile' => ['owner'], 'owner_audit' => ['owner'], 'owner_archive' => ['owner'], 'fin_who' => ['owner'], 'access' => ['owner'], 'staff' => ['owner', 'accountant'], 'team_edit' => ['owner'], 'security' => ['owner', 'accountant'], 'cabinet' => ['owner', 'accountant']]);   // security — «Безопасность входа» (sec1710)
function vsdOwnerArea(array $A, string $key, bool $api): void {
    $ok = VSDASH_OWNER_AREAS[$key] ?? ['owner'];
    if (in_array($A['role'], $ok, true)) return;
    vsdOA($A, $key, 'denied', 'Попытка открыть раздел Владельца: ' . (['fin_who' => 'Кто что делал', 'owner_audit' => 'Журнал действий Владельца', 'owner_archive' => 'Архив журнала действий', 'access' => 'Вход по коду и журнал', 'settings' => 'Настройки сайта', 'sms' => 'СМС-уведомления'][$key] ?? $key), null, null, true);
    vsdAlarm($A, 'Попытка открыть раздел Владельца «' . $key . '»', ['owner']);
    if ($api) vslErr(404, 'NOT_FOUND');
    http_response_code(404); echo 'Страница не найдена'; exit;
}
/** ТРЕВОГА: любое изменение ключей, реквизитов, маршрутов, паролей, ролей, состава администраторов — сразу письмо Владельцу И Бухгалтеру + колокольчик.
 *  Почты — из якоря 60 (или настроек). Письмо уходит напрямую (не только через 53), чтобы Бухгалтер тоже его получил. */
function vsdAlarm(array $A, string $what, array $to = ['owner', 'accountant']): void {
    try {
        require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';
        $who = (VSDASH_ROLE_T[$A['role']] ?? $A['role']) . ' #' . $A['id'] . ' · ' . vsdUaShort() . ' · ' . vsdIpMask() . ' · ' . vsdMsk(gmdate('Y-m-d H:i:s'));
        vsAdminNotify('suspicious', 'Тревога: ' . mb_substr($what, 0, 120), '/admin2/?s=owner_audit', $to, $who, 'alarm:' . $A['id'] . ':' . md5($what) . ':' . intdiv(time(), 30), 'bad');
        $mails = []; if (in_array('owner', $to, true)) $mails[] = vsdSet('email_owner'); if (in_array('accountant', $to, true)) $mails[] = vsdSet('email_accountant');
        if (in_array('owner', $to, true) && function_exists('vsagOwnerDuty')) $mails[] = vsagOwnerDuty();   // ОТВЕТЫ ИГОРЯ 18-10 (п. 23): копия тревоги на дежурную почту Владельца (из VsOwnerCfg); коды — только основная
        foreach (array_unique(array_filter($mails, fn($m) => filter_var($m, FILTER_VALIDATE_EMAIL))) as $m)
            vsdMailSystem($m, 'ВикСейл — тревога: ' . mb_substr($what, 0, 80), "Изменение в админке: $what
Кто: $who

Если это не вы и не ваш сотрудник — откройте «Журнал действий Владельца» и заморозьте изменение.");
    } catch (Throwable $e) { error_log('dash59 alarm: ' . get_class($e)); }
}
function vsdPrefs(int $adminId): array { $j = vsdOne('SELECT prefs_json FROM vs_dash_staff WHERE admin_id = :a', ['a' => $adminId]); $p = $j ? json_decode((string)$j, true) : []; return is_array($p) ? $p : []; }
function vsdPrefSave(array $A, string $k, string $v): void {
    $ok = ['theme' => ['dark', 'light', 'system'], 'dim' => ['0', '1', '2', '3']];
    if (!isset($ok[$k]) || !in_array($v, $ok[$k], true)) vslErr(422, 'BAD_PREF');
    $p = vsdPrefs($A['id']); $p[$k] = $v;
    vsdDb()->prepare('INSERT INTO vs_dash_staff (admin_id, prefs_json, updated_at) VALUES (?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE prefs_json = VALUES(prefs_json), updated_at = VALUES(updated_at)')->execute([$A['id'], json_encode($p)]);
}
/** Отпечаток устройства: HMAC метки из cookie на ПОСТОЯННОМ ключе (не суточная соль — иначе каждый день «новое устройство»). */
function vsdDevHash(string $tok): string {
    $k = (string)(getenv('VS_DASH_SALT') ?: (getenv('APP_KEY') ?: hash('sha256', __FILE__ . php_uname('n'))));
    return hash_hmac('sha256', $tok, $k . '|device');
}
/** Вход с нового устройства — уведомление Владельцу (колокольчик + письмо по настройкам 53) и запись в журнал Владельца. */
function vsdDeviceSeen(array $A): void {
    try {
        $tok = (string)($_COOKIE['vsd_dev'] ?? '');
        if (!preg_match('/^[a-f0-9]{32}$/', $tok)) { $tok = bin2hex(random_bytes(16)); setcookie('vsd_dev', $tok, ['expires' => time() + 400 * 86400, 'path' => '/', 'secure' => true, 'httponly' => true, 'samesite' => 'Lax']); }
        $h = vsdDevHash($tok);
        $st = vsdDb()->prepare('INSERT INTO vs_dash_devices (admin_id, dev_hash, device, first_at, last_at) VALUES (?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE last_at = UTC_TIMESTAMP()');
        $st->execute([$A['id'], $h, vsdUaShort()]);
        if ($st->rowCount() === 1) {                                                               // 1 — новая строка, 2 — обновление
            require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';
            vsAdminNotify('new_device', 'Вход с нового устройства', '/admin2/?s=owner_audit', ['owner'], (VSDASH_ROLE_T[$A['role']] ?? '') . ' · ' . vsdUaShort() . ' · ' . vsdIpMask(), 'dev:' . $A['id'] . ':' . substr($h, 0, 16), 'warn');
            vsdOA($A, 'admin', 'login', 'Новое устройство: ' . vsdUaShort());
        }
    } catch (Throwable $e) { error_log('dash59 device: ' . get_class($e)); }
}
function vsdCodeHash(int $adminId, string $scope, string $code): string {   // sec1710: постоянный ключ (было vsdSalt() — суточная соль: код, отправленный до 03:00 МСК, переставал подходить после)
    $k = (string)(getenv('VS_DASH_SALT') ?: (getenv('APP_KEY') ?: hash('sha256', __FILE__ . php_uname('n'))));
    return hash_hmac('sha256', $adminId . '|' . $scope . '|' . $code, $k . '|code');
}
function vsdCodeSend(array $A, string $scope): array {
    if (isset(VSDASH_SCOPES[$scope]) && in_array($A['role'], ['owner', 'accountant'], true) && function_exists('vsagCodeSendChief')) return vsagCodeSendChief($A, $scope);   // sec1710: Владелец/Бухгалтер — код, когда попросили (и в наладке); канал «почта / SMS / оба», SMS не ушло — дубль на почту
    if (!isset(VSDASH_SCOPES[$scope]) || ($scope !== 'confirm' && !vsdScopeNeeded($A, $scope))) vslErr(422, 'NO_CODE', 'Код не нужен');   // sec1710: confirm — и в наладке
    vslRate('dash_code_send', $A['id'], 3, 900);
    $row = vsdRows('SELECT blocked_until FROM vs_dash_login_codes WHERE admin_id = :a AND scope = :s', ['a' => $A['id'], 's' => $scope]);
    if ($row && $row[0]['blocked_until'] && strtotime($row[0]['blocked_until'] . ' UTC') > time()) vslErr(429, 'CODE_BLOCKED', 'Слишком много попыток. Попробуйте через 15 минут');
    $code = str_pad((string)random_int(0, 999999), 6, '0', STR_PAD_LEFT);
    vsdDb()->prepare('INSERT INTO vs_dash_login_codes (admin_id, scope, code_hash, expires_at, tries, blocked_until, sent_at) VALUES (?, ?, ?, UTC_TIMESTAMP() + INTERVAL 10 MINUTE, 0, NULL, UTC_TIMESTAMP())
                      ON DUPLICATE KEY UPDATE code_hash = VALUES(code_hash), expires_at = VALUES(expires_at), tries = 0, blocked_until = NULL, sent_at = VALUES(sent_at)')
        ->execute([$A['id'], $scope, vsdCodeHash($A['id'], $scope, $code)]);
    $to = vsdCodeTo($A, $scope);
    $what = ['admin' => 'вход в админку', 'journal' => 'журнал действий', 'finance' => 'категория «Финансы»', 'login' => 'вход в админку', 'confirm' => 'подтверждение важного действия'][$scope];
    $ok = vsdMailSystem($to, 'ВикСейл: код входа ' . $code, "Код для входа ($what): $code\nДействует 10 минут. Никому его не сообщайте — сотрудники ВикСейл его не спрашивают.\nЕсли вы не входили — смените пароль админки.");
    if (!$ok) { error_log('dash59 code mail fail'); vslErr(502, 'MAIL', 'Письмо не ушло. Попробуйте ещё раз через минуту'); }
    vsdOA($A, $scope, 'code_sent', 'Код отправлен на ' . vsdEmailMask($to));
    return ['sent_to' => vsdEmailMask($to), 'ttl' => 600];
}
function vsdCodeCheck(array $A, string $scope, string $code): array {
    if (!preg_match('/^\d{6}$/', $code)) vslErr(422, 'CODE_BAD', 'Введите 6 цифр', ['left' => null]);
    $pdo = vsdDb(); $pdo->beginTransaction();
    $st = $pdo->prepare('SELECT code_hash, expires_at, tries, blocked_until FROM vs_dash_login_codes WHERE admin_id = ? AND scope = ? FOR UPDATE'); $st->execute([$A['id'], $scope]);
    $r = $st->fetch(PDO::FETCH_ASSOC);
    if (!$r) { $pdo->commit(); vslErr(422, 'CODE_NONE', 'Сначала нажмите «Отправить код»'); }
    if ($r['blocked_until'] && strtotime($r['blocked_until'] . ' UTC') > time()) { $pdo->commit(); vslErr(429, 'CODE_BLOCKED', 'Слишком много попыток. Попробуйте через 15 минут'); }
    if (strtotime($r['expires_at'] . ' UTC') < time()) { $pdo->commit(); vslErr(422, 'CODE_OLD', 'Код устарел — отправьте новый'); }
    if (!hash_equals((string)$r['code_hash'], vsdCodeHash($A['id'], $scope, $code))) {
        $tries = (int)$r['tries'] + 1;
        $pdo->prepare('UPDATE vs_dash_login_codes SET tries = ?, blocked_until = IF(? >= 5, UTC_TIMESTAMP() + INTERVAL 15 MINUTE, NULL) WHERE admin_id = ? AND scope = ?')->execute([$tries, $tries, $A['id'], $scope]);
        $pdo->commit(); vsdOA($A, $scope, 'code_fail', 'Неверный код, попытка ' . $tries);
        if ($tries >= 5) vslErr(429, 'CODE_BLOCKED', 'Пять неверных кодов. Вход по коду закрыт на 15 минут');
        vslErr(422, 'CODE_BAD', 'Код не подошёл. Осталось попыток: ' . (5 - $tries), ['left' => 5 - $tries]);
    }
    $pdo->prepare('DELETE FROM vs_dash_login_codes WHERE admin_id = ? AND scope = ?')->execute([$A['id'], $scope]); $pdo->commit();
    if (session_status() !== PHP_SESSION_ACTIVE) session_start();
    session_regenerate_id(true);
    $_SESSION['vsd_code'][$scope] = time(); $_SESSION['vsd_code_admin'] = $A['id'];
    if ($scope === 'admin' || ($scope === 'login' && $A['role'] === 'owner')) { $_SESSION['vsd_code']['admin'] = $_SESSION['vsd_code']['journal'] = time(); }   // «Финансы» — ВСЕГДА свой код (решение Игоря 17.10)
    if ($scope === 'finance' && $A['role'] === 'accountant') vsdFinNotify($A, 'Бухгалтер вошёл в «Финансы»', 'info');
    vsdOA($A, $scope, 'code_ok', 'Вход по коду');
    return ['ok' => true];
}
/** Служебное письмо: почтовый модуль пакета 49 (очередь, SPF/DKIM). АДАПТЕР: имя функции модуля сверить на этапе 0. */
function vsdMailSystem(string $to, string $subj, string $body): bool {
    try {
        if (!function_exists('vsMailSystem') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsMailSystem.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsMailSystem.php';   // 19.10: SMTP пакета 49
        if (function_exists('vsMailSystem')) return (bool)vsMailSystem($to, $subj, $body, ['kind' => 'login_code', 'priority' => 'high', 'no_unsubscribe' => true]);   // 49: служебные письма вне рассылок
        if (function_exists('vsMailSend')) return (bool)vsMailSend($to, $subj, $body);
        $from = 'no-reply@viksale.ru';
        return mail($to, '=?UTF-8?B?' . base64_encode($subj) . '?=', $body, "From: $from\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: 8bit");
    } catch (Throwable $e) { error_log('dash59 mail: ' . get_class($e)); return false; }
}

/* ---------- «Финансы»: ключи пунктов, вход, письмо Владельцу ---------- */
function vsdFinanceKeys(): array {
    static $k = null; if ($k !== null) return $k; $k = [];
    $m = json_decode((string)file_get_contents(__DIR__ . '/menu59.json'), true) ?: [];
    foreach ($m['groups'] ?? [] as $g) if (($g['scope'] ?? '') === 'finance') foreach ($g['items'] as $it) $k[] = $it['key'];
    return $k;
}
/** Уведомление Владельцу (колокольчик 53 + письмо на почту Владельца — письмо в 53 включено всегда). */
function vsdFinNotify(array $A, string $title, string $sev = 'warn'): void {
    try { require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';
        vsAdminNotify('finance', $title, '/admin2/?s=fin_log', ['owner'], (VSDASH_ROLE_T[$A['role']] ?? $A['role']) . ' #' . $A['id'] . ' · ' . vsdUaShort() . ' · ' . vsdIpMask() . ' · ' . vsdMsk(gmdate('Y-m-d H:i:s')),
            'fin:' . $A['id'] . ':' . md5($title) . ':' . intdiv(time(), 60), $sev); } catch (Throwable $e) { error_log('dash59 fin notify: ' . get_class($e)); }
}
/** Кто может войти в «Финансы»: Владелец и Бухгалтер всегда; Администратор — ТОЛЬКО пока включён режим наладки (решение Игоря 17.10, sec1710).
 *  После выключения наладки ни один Администратор в «Финансы» не входит ВООБЩЕ: временного допуска больше нет (vs_dash_fin_grants не читается). */
function vsdFinanceAllowed(array $A): bool {
    if (in_array($A['role'], ['owner', 'accountant'], true)) return true;
    if ($A['role'] !== 'admin') return false;
    if (vsdSet('setup_mode') === '1') return true;
    return function_exists('vsagFinPass') && vsagFinPass($A);                                          // sec1710 (решение Игоря 17.10): после наладки — только ПРОПУСКОМ от Владельца/Бухгалтера
}
/** «Финансы» открыты сейчас (доступ + код категории в силе). Для API и страниц ДРУГИХ пакетов с суммами: если false — 403 без подсказок (EDITS 14). */
function vsdFinanceUnlocked(array $A): bool { return vsdFinanceAllowed($A) && vsdGateOk($A, 'finance', false); }
/** Изменение в «Финансах» (вызывают 59, 60, 61, 31, 46, 26, 50, 25): журнал Владельца ВСЕГДА (было → стало, секреты — маской) + сразу уведомление Владельцу, если менял не он. */
function vsdFinChange(array $A, string $key, string $what, ?array $before = null, ?array $after = null): void {
    vsdOA($A, $key, 'change', mb_substr($what, 0, 200), $before, $after, true);
    if ($A['role'] !== 'owner') vsdFinNotify($A, 'Изменение в «Финансах»: ' . mb_substr($what, 0, 80), 'warn');
}
/** Любое другое действие в «Финансах» (выгрузка, опасная кнопка, ошибка) — журнал ВСЕГДА. */
function vsdFinAct(array $A, string $key, string $action, string $what): void { vsdOA($A, $key, mb_substr($action, 0, 16), mb_substr($what, 0, 200), null, null, true); }
/** Вход в любой пункт «Финансов» (страница или API): чужим — 404 и письмо Владельцу; своим — код (если наладка выключена); каждое открытие — журнал Владельца ВСЕГДА. */
function vsdFinanceEnter(array $A, string $key, bool $api): void {
    if (!vsdFinanceAllowed($A)) {
        vsdOA($A, 'finance', 'denied', 'Попытка открыть «Финансы»: ' . (['fin_summary' => 'Сводка', 'paysys' => 'Платёжные системы', 'acc' => 'Бухгалтерия', 'clients' => 'Клиенты Бухгалтера', 'prices' => 'Тарифы и цены', 'coins' => 'ВикКойны — учёт', 'coin_expiry' => 'Срок действия ВикКойнов', 'cassa' => 'Касса и чеки', 'adrevenue' => 'Доходы рекламы', 'delivery' => 'Службы доставки', 'integr' => 'Подключения банков и доставки', 'fin_phone' => 'Связь: расходы', 'fin_mango' => 'Связь: подключение Манго', 'fin_bizfree' => 'Бизнес: бесплатный старт — прогноз', 'fin_log' => 'Журнал финансовых действий', 'fin_who' => 'Кто что делал'][$key] ?? $key), null, null, true);
        vsdFinNotify($A, 'Чужая попытка открыть «Финансы»', 'bad');
        if ($api) vslErr(404, 'NOT_FOUND');
        http_response_code(404); echo 'Страница не найдена'; exit;
    }
    if ($A['role'] === 'admin' && vsdSet('setup_mode') !== '1' && !(function_exists('vsagFinPass') && vsagFinPass($A, $key))) {   // sec1710: пункт «Финансов» вне пропуска
        vsdOA($A, 'finance', 'denied', 'Пункт «Финансов» вне пропуска: ' . $key, null, null, true);
        if ($api) vslErr(404, 'NOT_FOUND');
        http_response_code(404); echo 'Страница не найдена'; exit;
    }
    vsdGate($A, 'finance', !$api ? false : true);
    if (session_status() !== PHP_SESSION_ACTIVE) session_start();
    $last = (int)($_SESSION['vsd_fin_in'] ?? 0);
    if ($last < time() - VSDASH_FIN_IDLE) {                                                          // новый ВХОД в категорию (не переход между подпунктами)
        vsdOA($A, 'finance', 'fin_in', 'Вход в «Финансы»' . (vsdSet('setup_mode') === '1' ? ' (наладка, по коду)' : ''), null, null, true);   // ПРОВЕРКА 19-10: подпись журнала — «Финансы» и в наладке только по коду
        if ($A['role'] !== 'owner') vsdFinNotify($A, 'Вход в «Финансы»: ' . (VSDASH_ROLE_T[$A['role']] ?? $A['role']), 'info');   // колокольчик + письмо Владельцу
        if ($A['role'] === 'admin' && vsdSet('setup_mode') !== '1' && function_exists('vsagFinEnterMail')) vsagFinEnterMail($A, $key);   // sec1710: по пропуску — письмо ОБОИМ при каждом входе
    }
    $_SESSION['vsd_fin_in'] = time();
    vsdOA($A, $key, 'view', 'Финансы: ' . $key, null, null, true);
}
/** Выход из «Финансов» (ушёл в другой раздел / закрыл) — запись в журнал. */
function vsdFinanceExit(array $A): void {
    if (session_status() !== PHP_SESSION_ACTIVE) session_start();
    if (!empty($_SESSION['vsd_fin_in'])) { vsdOA($A, 'finance', 'fin_out', 'Выход из «Финансов»', null, null, true); unset($_SESSION['vsd_fin_in']); }
}
/** Временный допуск Администратора (после выключения наладки): выдаёт/снимает только Владелец, с кодом подтверждения. */
function vsdFinGrant(array $A, int $adminId, int $hours): void {   // sec1710: допуск в «Финансы» ВЕРНУЛСЯ (решение Игоря 17.10) — это пропуск с разделами «Финансов»
    if (!function_exists('vsagPassGrant')) require_once __DIR__ . '/VsAdminGuard.php';
    if ($hours === 0) { vsagPassRevoke($A, $adminId); return; }
    $fin = array_keys(vsagPassableGroups()['fin']);
    vsagPassGrant($A, $adminId, in_array($hours, VSAG_PASS_HOURS, true) ? $hours : 8, $fin, 'Финансы — по допуску из «Кто что делал»');
}

/* ---------- «Журнал действий Владельца»: только дописывается, цепочка хэшей (как журнал цен 46) ---------- */
function vsdUaShort(): string {
    $ua = (string)($_SERVER['HTTP_USER_AGENT'] ?? '');
    $os = preg_match('/Windows/i', $ua) ? 'Windows' : (preg_match('/Android/i', $ua) ? 'Android' : (preg_match('/iPhone|iPad/i', $ua) ? 'iOS' : (preg_match('/Mac OS/i', $ua) ? 'macOS' : (preg_match('/Linux/i', $ua) ? 'Linux' : 'другое'))));
    $br = preg_match('/YaBrowser/i', $ua) ? 'Яндекс Браузер' : (preg_match('/Edg\//i', $ua) ? 'Edge' : (preg_match('/Firefox/i', $ua) ? 'Firefox' : (preg_match('/Chrome/i', $ua) ? 'Chrome' : (preg_match('/Safari/i', $ua) ? 'Safari' : 'браузер'))));
    return $br . ', ' . $os . (preg_match('/Mobile/i', $ua) ? ' (телефон)' : '');
}
function vsdIpMask(): string {
    $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');                                             // АДАПТЕР: за прокси — доверенный заголовок по настройке хостинга
    if (filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4)) { $p = explode('.', $ip); return $p[0] . '.' . $p[1] . '.' . $p[2] . '.***'; }
    if (filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV6)) { $p = explode(':', $ip); return implode(':', array_slice($p, 0, 3)) . ':****'; }
    return '—';
}
/** Записать событие. section — ключ раздела меню; action: login|logout|view|change|export|reveal|code_sent|code_ok|code_fail. Пароли/ключи в before/after НЕ передавать (только маски). */
function vsdOA(array $A, string $section, string $action, string $target = '', ?array $before = null, ?array $after = null, bool $force = false): void {
    if (!$force && vsdSet('oa_on') !== '1') return;                                             // $force — «Платёжные системы» (60) пишут ВСЕГДА
    try {
        $pdo = vsdDb(); $pdo->beginTransaction();
        $prev = (string)($pdo->query('SELECT hash FROM vs_dash_owner_audit ORDER BY id DESC LIMIT 1 FOR UPDATE')->fetchColumn() ?: str_repeat('0', 64));
        $row = [$A['id'], $A['role'], gmdate('Y-m-d H:i:s'), vsdIpMask(), vsdUaShort(), mb_substr($section, 0, 32), mb_substr($action, 0, 16), mb_substr($target, 0, 200),
                $before !== null ? json_encode($before, JSON_UNESCAPED_UNICODE) : null, $after !== null ? json_encode($after, JSON_UNESCAPED_UNICODE) : null];
        $hash = hash('sha256', $prev . '|' . implode('|', array_map(fn($v) => (string)$v, $row)));
        $pdo->prepare('INSERT INTO vs_dash_owner_audit (admin_id, role, at, ip_mask, device, section, action, target, before_json, after_json, prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
            ->execute(array_merge($row, [$prev, $hash]));
        $pdo->commit();
    } catch (Throwable $e) { if (isset($pdo) && $pdo->inTransaction()) $pdo->rollBack(); error_log('dash59 oa: ' . get_class($e)); }
}
/** Обязательная запись AP-094/AP-095 в уже открытой транзакции.
 *  Не меняет поведение vsdOA() остальных разделов, не выполняет commit/rollback. */
function vsdOARequired($pdo, array $A, string $section, string $action, string $target, ?array $before, ?array $after): void {
    if ($pdo !== vsdDb() || !$pdo->inTransaction()) throw new RuntimeException('OA_TRANSACTION_REQUIRED');
    $st = $pdo->query('SELECT hash FROM vs_dash_owner_audit ORDER BY id DESC LIMIT 1 FOR UPDATE');
    if (!$st) throw new RuntimeException('OA_CHAIN_READ_FAILED');
    $last = $st->fetchColumn();
    $prev = $last === false ? str_repeat('0', 64) : (string)$last;
    if (!preg_match('/\A[a-f0-9]{64}\z/D', $prev)) throw new RuntimeException('OA_CHAIN_INVALID');
    $row = [$A['id'], $A['role'], gmdate('Y-m-d H:i:s'), vsdIpMask(), vsdUaShort(), mb_substr($section, 0, 32), mb_substr($action, 0, 16), mb_substr($target, 0, 200),
            $before !== null ? json_encode($before, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR) : null,
            $after !== null ? json_encode($after, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR) : null];
    $hash = hash('sha256', $prev . '|' . implode('|', array_map(fn($v) => (string)$v, $row)));
    $st = $pdo->prepare('INSERT INTO vs_dash_owner_audit (admin_id, role, at, ip_mask, device, section, action, target, before_json, after_json, prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)');
    if (!$st || !$st->execute(array_merge($row, [$prev, $hash])) || $st->rowCount() !== 1) throw new RuntimeException('OA_REQUIRED_INSERT_FAILED');
}

function vsdOAQuery(array $f, int $page, int $per = 50): array {
    $w = ['1=1']; $p = [];
    if (!empty($f['admin'])) { $w[] = 'o.admin_id = :ad'; $p['ad'] = (int)$f['admin']; }
    if (!empty($f['section']) && preg_match('/^[a-z_0-9]{2,32}$/', (string)$f['section'])) { $w[] = 'o.section = :sec'; $p['sec'] = $f['section']; }
    if (!empty($f['action']) && preg_match('/^[a-z_]{2,16}$/', (string)$f['action'])) { $w[] = 'o.action = :act'; $p['act'] = $f['action']; }
    if (!empty($f['from']) && preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)$f['from'])) { $w[] = 'o.at >= :fr'; $p['fr'] = $f['from'] . ' 00:00:00'; }
    if (!empty($f['to']) && preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)$f['to'])) { $w[] = 'o.at < :tt + INTERVAL 1 DAY'; $p['tt'] = $f['to'] . ' 00:00:00'; }
    $where = implode(' AND ', $w); $page = max(1, min(100000, $page));
    $total = (int)vsdOne("SELECT COUNT(*) FROM vs_dash_owner_audit o WHERE $where", $p);
    $rows = vsdRows("SELECT o.*, a.name who FROM vs_dash_owner_audit o LEFT JOIN " . VSDASH_ADMIN_TBL . " a ON a.id = o.admin_id WHERE $where ORDER BY o.id DESC LIMIT $per OFFSET " . (($page - 1) * $per), $p);
    $items = array_map(fn($r) => ['id' => (int)$r['id'], 'at' => vsdMsk($r['at'], 'd.m.Y H:i:s'), 'who' => vsdShortName((string)$r['who']), 'role' => (string)$r['role'], 'ip' => (string)$r['ip_mask'], 'device' => (string)$r['device'],
        'section' => (string)$r['section'], 'action' => (string)$r['action'], 'target' => (string)$r['target'], 'before' => $r['before_json'] ? json_decode((string)$r['before_json'], true) : null, 'after' => $r['after_json'] ? json_decode((string)$r['after_json'], true) : null], $rows);
    return ['total' => $total, 'pages' => (int)ceil($total / $per), 'items' => $items];
}
function vsdShortName(string $n): string { $p = preg_split('/\s+/u', trim($n)) ?: []; return $p && $p[0] !== '' ? $p[0] . (isset($p[1]) ? ' ' . mb_substr($p[1], 0, 1) . '.' : '') . (isset($p[2]) ? ' ' . mb_substr($p[2], 0, 1) . '.' : '') : '—'; }
/** Проверка цепочки: пересчитать хэши подряд (по 5000 строк за вызов, с места последней проверки). */
function vsdOAVerify(int $max = 5000): array {
    $prev = null; $bad = 0; $n = 0;
    foreach (vsdRows('SELECT * FROM vs_dash_owner_audit ORDER BY id LIMIT ' . max(1, min(50000, $max))) as $r) {
        $p = $prev ?? (string)$r['prev_hash'];
        $row = [$r['admin_id'], $r['role'], $r['at'], $r['ip_mask'], $r['device'], $r['section'], $r['action'], $r['target'], $r['before_json'], $r['after_json']];
        if ($r['prev_hash'] !== $p || !hash_equals((string)$r['hash'], hash('sha256', $p . '|' . implode('|', array_map(fn($v) => (string)$v, $row))))) $bad++;
        $prev = (string)$r['hash']; $n++;
    }
    return ['checked' => $n, 'bad' => $bad, 'ok' => $bad === 0];
}
/** Выгрузка CSV (защита от формул: = + - @ в начале ячейки → апостроф). PDF — страница печати архива (браузер «Сохранить как PDF»). */
function vsdOACsv(array $f): void {
    header('Content-Type: text/csv; charset=UTF-8'); header('Content-Disposition: attachment; filename="owner-audit-' . gmdate('Ymd-His') . '.csv"'); header('X-Content-Type-Options: nosniff');
    $out = fopen('php://output', 'w'); fwrite($out, "\xEF\xBB\xBF");
    $cell = fn($v) => preg_match('/^[=+\-@\t\r]/', (string)$v) ? "'" . $v : (string)$v;
    fputcsv($out, ['Когда (МСК)', 'Кто', 'Роль', 'IP (маска)', 'Устройство', 'Раздел', 'Действие', 'Что', 'Было', 'Стало'], ';');
    for ($pg = 1; $pg <= 200; $pg++) {
        $d = vsdOAQuery($f, $pg, 500);
        foreach ($d['items'] as $r) fputcsv($out, array_map($cell, [$r['at'], $r['who'], $r['role'], $r['ip'], $r['device'], $r['section'], $r['action'], $r['target'], $r['before'] ? json_encode($r['before'], JSON_UNESCAPED_UNICODE) : '', $r['after'] ? json_encode($r['after'], JSON_UNESCAPED_UNICODE) : '']), ';');
        if ($pg >= $d['pages']) break;
    }
    fclose($out); exit;
}
}
