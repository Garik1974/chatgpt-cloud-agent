<?php
/**
 * ВикСейл — пакет 59. БЕЗОПАСНОСТЬ АДМИНКИ (17.10.2026; уровень «Рекомендуемый» УТВЕРЖДЁН Игорем 17.10 с доработками). Один файл, без библиотек
 * (геолокация — офлайн-база DB-IP Lite / GeoLite2 через читатель MaxMind-DB, если Виктор его поставил; без него — «нет данных»).
 *
 * 1) ИЗОЛЯЦИЯ от пользователей сайта (флаг dash.iso): своя таблица учёток, своя сессия «vs_adm» (Path=/admin2, HttpOnly, Secure, SameSite=Strict),
 *    вся админка — только под /admin2/; без сеанса сотрудника — 404; пользователь сайта — 404 + журнал + колокольчик обоим.
 * 2) ВХОД: Владелец и Бухгалтер — по КОДУ на свою почту (почты — из конфига, VsOwnerCfg), пароль не обязателен; на знакомом устройстве
 *    (вход по коду не старше sec_trust_days, по умолчанию 7 дней) — можно паролем без кода. Канал кодов — почта / SMS / оба (настройка «для себя»);
 *    SMS не ушло — код автоматически дублируется на почту. Администраторы — пароль (+ центральный, если задан) + пропуск + код (как в 59).
 * 3) ПРОПУСК администратору: 2/5/8/10/12/24 ч, 2 дня, неделя или «Постоянный (до отзыва)»; разделы — по галочкам, в том числе «Финансы»
 *    (только по выбору Владельца или Бухгалтера; письмо обоим при выдаче и при каждом входе в «Финансы»). Отзыв — в любой момент.
 * 4) Автовыход администраторов по бездействию — sec_idle_min (15/30/45/60/90, по умолчанию 45), предупреждение за 1 мин («Я здесь»).
 * 5) Ночной запрет — переключатель и часы (sec_night_*), код Владельцу с нового компьютера администратора (sec_dev_code, по умолчанию вкл).
 * 6) Бот «Где находится»: при входе и каждые sec_geo_min минут — IP, страна, регион, город, провайдер, устройство, отпечаток; тревога (колокольчик
 *    обоим, без писем) — новая страна, Tor, VPN/хостинг. Хранение — sec_geo_days (по умолчанию 3 года; бессрочно нельзя — 152-ФЗ ст. 5 ч. 7).
 * 7) «Положение о доступе к админке» — галочка при первом входе (vs_sec_ack). 8) Кнопки из писем выполняет только вошедший Владелец или Бухгалтер.
 * «Администраторы» в смысле Игоря — все сотрудники, КРОМЕ Владельца и Бухгалтера.
 */
declare(strict_types=1);
if (!function_exists('vsagBoot')) {
require_once __DIR__ . '/VsDashAccess.php';                                         // + VsDash.php, config59.php (только объявления функций)

define('VSAG_COOKIE', 'vs_adm');
define('VSAG_PATH', '/admin2');
define('VSAG_CHIEF', ['owner', 'accountant']);
define('VSAG_DEF', ['sec_level' => 'recommended', 'sec_central_hash' => '', 'sec_sms' => 'admins', 'sec_lock' => '0', 'sec_idle_min' => '45', 'sec_night_on' => '0',
    'sec_night_from' => '23', 'sec_night_to' => '7', 'sec_dev_code' => '1', 'sec_trust_days' => '7', 'sec_geo_min' => '10', 'sec_geo_days' => '1095',
    'sec_ch_owner' => 'mail', 'sec_ch_accountant' => 'mail']);
/** Что можно менять переключателями и какие значения допустимы (меняют ТОЛЬКО Владелец и Бухгалтер; уровень — только Владелец). */
define('VSAG_SWITCHES', ['sec_idle_min' => ['15', '30', '45', '60', '90'], 'sec_night_on' => ['0', '1'], 'sec_night_from' => ['19', '20', '21', '22', '23', '0', '1'],
    'sec_night_to' => ['5', '6', '7', '8', '9'], 'sec_dev_code' => ['0', '1'], 'sec_trust_days' => ['1', '7', '30'], 'sec_geo_min' => ['5', '10', '15', '30'],
    'sec_geo_days' => ['365', '1095', '1825'], 'sec_sms' => ['off', 'admins', 'all']]);
define('VSAG_LEVELS', [
    'basic'       => ['pass' => false, 'single' => false, 'no_export' => false, 'wm' => false],
    'recommended' => ['pass' => true,  'single' => true,  'no_export' => true,  'wm' => false],   // УТВЕРЖДЁН 17.10
    'max'         => ['pass' => true,  'single' => true,  'no_export' => true,  'wm' => true],
]);
/** Пропуск: часы для быстрых кнопок (2 дня = 48, неделя = 168) + «Постоянный (до отзыва)». */
define('VSAG_PASS_HOURS', [2, 5, 8, 10, 12, 24, 48, 168]);
define('VSAG_FOREVER', '2099-12-31 00:00:00');
define('VSAG_ACK_VER', 'pol-2026-10-17');                              // версия «Положения о доступе к админке» (новая версия — спросим галочку снова)
define('VSAG_ACTIVE_COL', 'active');                                // АДАПТЕР: колонка «учётка включена» в таблице сотрудников ('' — нет такой)
define('VSAG_SITE_USER_KEY', 'uid');                               // АДАПТЕР: ключ id пользователя в СЕССИИ САЙТА (только чтение — для журнала попыток)
define('VSAG_LEGACY_KEYS', ['admin_id', 'admin', 'is_admin', 'admin_role', 'twofa_ok']);   // АДАПТЕР: что прежняя админка клала в сессию сайта — из сессии сайта удаляется
/** Адреса, которые работают БЕЗ сеанса сотрудника (окно входа, его API, страница ссылок из писем — она сама просит войти). Остальное — 404. */
define('VSAG_OPEN', ['#^/admin2/login\.php$#', '#^/admin2/api/login$#', '#^/admin2/cancel\.php$#', '#^/admin2/assets/[A-Za-z0-9._-]+$#']);
/** API без отметки «активность» (автоопрос) — не продлевают автовыход. «ping» («Я здесь») — продлевает. */
define('VSAG_PASSIVE', ['badges', 'today', 'me', 'unread', 'count', 'poll', 'state', 'sessions']);
/** Какие разделы нужны каждому API админки (для пропуска). null — общий (свои проверки внутри). */
define('VSAG_API_SECTIONS', ['dash' => null, 'notify' => null, 'login' => null, 'sec' => null, 'bots' => ['bots_all', 'bots_main', 'modbots'], 'chat' => ['messages', 'chat_archive'],
    'vip' => ['vip'], 'phone' => ['contact', 'fin_phone'], 'promo' => ['refguard'], 'docs' => ['consents'], 'biz' => ['business'], 'paysys' => ['paysys'], 'dlvsys' => ['delivery'],
    'dash-shop' => ['shop_home', 'shop_orders', 'shop_disputes', 'shop_moder', 'shop_sellers', 'shop_reviews', 'shop_catalog', 'shop_docs', 'shop_rank', 'shop_flags', 'shop_log'],
    'dash-kit' => ['users', 'ads', 'adcats', 'adfields', 'reviews', 'pages', 'pagecats', 'countries', 'cities', 'metro'],
    /* АУДИТ 19-10 — исправлено: API, которых не было в списке (с пропуском в один раздел сервер пускал и в них) */
    'avatar' => ['avatars'], 'helpdesk' => ['help'], 'pressadm' => ['press'],
    'travel' => ['travel_home', 'travel_bots', 'travel_cos', 'travel_mod', 'travel_partners', 'travel_show', 'travel_stats'],
    'banners' => ['banners'], 'growth2' => ['social', 'stats', 'yandex', 'mailings', 'seo'], 'city-suggest' => ['cities'], 'suggest' => ['help'],
    'support-toast' => ['support_toast'], 'mascot-anim' => ['mascot_anim', 'mascot', 'anim'], 'botsdir' => ['botsdir', 'bots_all', 'botsbeat'],   /* 19-10: + «Сердцебиение ботов» (action=beat — owner, admin, accountant; проверка роли в самом API) */
    /* admin-dash: раздел — по действию (vsagSectionOfRequest) */
    'dash:modbots' => ['modbots'], 'dash:adclicks' => ['adclicks'], 'dash:audit' => ['audit'], 'dash:shop' => ['shop_home', 'shop_orders', 'shop_moder']]);

/* ================= 1. ИЗОЛЯЦИЯ: сессия админки отдельно от сессии сайта ================= */
function vsagIsoOn(): bool {
    if (!function_exists('vsdFlag')) { $f = function_exists('feature') ? feature('dash.iso') : false; return filter_var($f, FILTER_VALIDATE_BOOLEAN); }
    return filter_var(vsdFlag('iso', false), FILTER_VALIDATE_BOOLEAN);
}
function vsagPath(): string { $p = (string)parse_url((string)($_SERVER['REQUEST_URI'] ?? '/'), PHP_URL_PATH); return $p === '' ? '/' : rawurldecode($p); }
function vsagIsAdminUri(): bool { $p = vsagPath(); return $p === VSAG_PATH || str_starts_with($p, VSAG_PATH . '/') || str_starts_with($p, '/api/v7/admin/') || $p === '/admin' || str_starts_with($p, '/admin/'); } /* 2026-11-18: + прежняя админка /admin/* */
function vsagIsOpenUri(): bool { $p = vsagPath(); foreach (VSAG_OPEN as $re) if (preg_match($re, $p)) return true; return false; }
function vsagIsApi(): bool { $p = vsagPath(); return str_starts_with($p, '/admin2/api/') || str_starts_with($p, '/api/v7/admin'); }

/** ВЫЗОВ №1 — САМОЕ НАЧАЛО bootstrap.php (patch S2), ДО session_start() сайта. */
function vsagBoot(bool $iso): void {
    static $done = false; if ($done) return; $done = true;
    if (!$iso || !vsagIsAdminUri()) return;
    if (!defined('VSAG_CTX')) define('VSAG_CTX', true);
    $GLOBALS['vsag_site_sess'] = ['name' => session_name(), 'path' => (string)ini_get('session.save_path')];
    $dir = (string)(getenv('VS_ADMIN_SESS_DIR') ?: dirname((string)$_SERVER['DOCUMENT_ROOT']) . '/private/sess_admin');   // ВНЕ папки сайта
    if (!is_dir($dir)) @mkdir($dir, 0700, true);
    ini_set('session.use_strict_mode', '1'); ini_set('session.use_only_cookies', '1'); ini_set('session.use_trans_sid', '0');
    ini_set('session.cookie_httponly', '1'); ini_set('session.cookie_secure', '1'); ini_set('session.gc_maxlifetime', '43200');
    ini_set('session.sid_length', '48'); ini_set('session.sid_bits_per_character', '6');
    if (is_dir($dir) && is_writable($dir)) session_save_path($dir);
    session_name(VSAG_COOKIE);
    session_set_cookie_params(['lifetime' => 0, 'path' => '/', 'secure' => true, 'httponly' => true, 'samesite' => 'Strict']);
    session_start();
    header('X-Robots-Tag: noindex, nofollow, noarchive'); header('Cache-Control: no-store, private'); header('X-Content-Type-Options: nosniff');
    header('Referrer-Policy: same-origin'); header('Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()');
    header('Cross-Origin-Opener-Policy: same-origin'); header('Cross-Origin-Resource-Policy: same-origin');
    header('Strict-Transport-Security: max-age=31536000');
}
/** ВЫЗОВ №2 — САМЫЙ КОНЕЦ bootstrap.php (patch S2). */
function vsagGate(): void {
    if (!vsagIsoOn()) return;
    if (!defined('VSAG_CTX')) {                                                                     // запрос к САЙТУ
        if (session_status() === PHP_SESSION_ACTIVE) foreach (VSAG_LEGACY_KEYS as $k) unset($_SESSION[$k]);
        return;
    }
    if (function_exists('vsdOn') && !vsdOn()) vsagNotFound();
    if (defined('VSDASH_ADMIN_TBL') && defined('VSDASH_T_USERS') && VSDASH_ADMIN_TBL === VSDASH_T_USERS) { error_log('sec59: таблица сотрудников = таблица пользователей — админка закрыта'); vsagNotFound(); }
    if (vsagIsOpenUri()) return;
    if (vsagCurrent() === null) vsagDeny('no_staff');
}
function vsagNotFound(): void {
    http_response_code(404); header('Content-Type: text/html; charset=UTF-8');
    echo '<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex"><title>Страница не найдена</title><p>Страница не найдена</p>'; exit;
}
function vsagDeny(string $kind): void {
    $uid = vsagPeekSiteUser();
    $isPost = ($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'GET';
    if ($uid !== null || $isPost) {
        vsagEvent($uid !== null ? 'user_probe' : $kind, null, $uid, $uid !== null ? 'Пользователь сайта #' . $uid . ' пытался открыть админку' : 'Запрос без сеанса сотрудника');
        if ($uid !== null) vsagNotify('suspicious', 'Пользователь сайта пытался открыть админку', 'Пользователь #' . $uid . ' · ' . vsagWhere(), 'probe:' . $uid . ':' . gmdate('YmdH'), 'bad', true);
    }
    vsagNotFound();
}
function vsagPeekSiteUser(): ?int {
    $ss = $GLOBALS['vsag_site_sess'] ?? null; if (!is_array($ss)) return null;
    $sid = (string)($_COOKIE[$ss['name']] ?? ''); if (!preg_match('/^[A-Za-z0-9,-]{22,256}$/', $sid)) return null;
    try {
        if (session_status() === PHP_SESSION_ACTIVE) session_abort();
        session_name($ss['name']); if ($ss['path'] !== '') session_save_path($ss['path']); session_id($sid);
        @session_start(['read_and_close' => true]);
        $u = $_SESSION[VSAG_SITE_USER_KEY] ?? null; $_SESSION = [];
        return is_numeric($u) && (int)$u > 0 ? (int)$u : null;
    } catch (Throwable $e) { return null; }
}
function vsagCurrent(): ?array {
    static $c = false; if ($c !== false) return $c;
    $c = null;
    if (!defined('VSAG_CTX') || session_status() !== PHP_SESSION_ACTIVE) return null;
    $s = $_SESSION['vsag'] ?? null; if (!is_array($s) || empty($s['id'])) return null;
    $id = (int)$s['id'];
    if (!hash_equals((string)($s['ua'] ?? ''), vsagUaHash())) { vsagLogout('ua'); return null; }
    try {
        $row = vsdRows('SELECT id, name FROM ' . VSDASH_ADMIN_TBL . ' WHERE id = :i' . (VSAG_ACTIVE_COL !== '' ? ' AND COALESCE(' . VSAG_ACTIVE_COL . ', 1) = 1' : '') . ' LIMIT 1', ['i' => $id]);
        if (!$row) { vsagLogout('off'); return null; }
        if ((int)$s['ver'] !== vsagPwVer($id)) { vsagLogout('pw'); return null; }
        $k = vsdRows('SELECT killed_at FROM vs_sec_sessions WHERE sid_h = :h', ['h' => vsagSidH()]);
        if ($k && $k[0]['killed_at'] !== null) { vsagLogout('kick'); return null; }
    } catch (Throwable $e) { error_log('sec59 current: ' . get_class($e)); return null; }
    return $c = ['id' => $id, 'name' => (string)$row[0]['name'], 'role' => 'admin', 'twofa_ok' => !empty($s['twofa'])];
}
function vsagUaHash(): string { return hash('sha256', (string)($_SERVER['HTTP_USER_AGENT'] ?? '') . '|' . vsagKey()); }
function vsagSidH(): string { return hash_hmac('sha256', (string)session_id(), vsagKey() . '|sid'); }
function vsagKey(): string { return (string)(getenv('VS_DASH_SALT') ?: (getenv('APP_KEY') ?: hash('sha256', __FILE__ . php_uname('n')))); }
function vsagPwVer(int $id): int { $v = vsdOne('SELECT ver FROM vs_sec_pwver WHERE admin_id = :a', ['a' => $id]); return $v === null || $v === false ? 1 : (int)$v; }
function vsagPwBump(int $id, bool $keepCurrent = false): void {   // $keepCurrent — сменил СВОЙ пароль: остальные его сеансы закрыты, текущий живёт
    try { vsdDb()->prepare('INSERT INTO vs_sec_pwver (admin_id, ver, changed_at) VALUES (?, 2, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE ver = ver + 1, changed_at = UTC_TIMESTAMP()')->execute([$id]);
          vsdDb()->prepare('UPDATE vs_sec_sessions SET killed_at = UTC_TIMESTAMP() WHERE admin_id = ? AND killed_at IS NULL')->execute([$id]);
          if ($keepCurrent && session_status() === PHP_SESSION_ACTIVE) {
              if (isset($_SESSION['vsag'])) $_SESSION['vsag']['ver'] = vsagPwVer($id);
              vsdDb()->prepare('UPDATE vs_sec_sessions SET killed_at = NULL WHERE sid_h = ? AND admin_id = ?')->execute([vsagSidH(), $id]);
          } } catch (Throwable $e) { error_log('sec59 pwbump: ' . get_class($e)); }
}
function vsagLogout(string $why = ''): void {
    if (session_status() !== PHP_SESSION_ACTIVE) return;
    try { if (function_exists('vsdDb')) vsdDb()->prepare('UPDATE vs_sec_sessions SET killed_at = COALESCE(killed_at, UTC_TIMESTAMP()) WHERE sid_h = ?')->execute([vsagSidH()]); } catch (Throwable $e) { /* без записи */ }
    $_SESSION = [];
    if (defined('VSAG_CTX')) setcookie(VSAG_COOKIE, '', ['expires' => time() - 3600, 'path' => VSAG_PATH, 'secure' => true, 'httponly' => true, 'samesite' => 'Strict']);
    session_destroy();
}

/* ================= 2. НАСТРОЙКИ И ВХОД ================= */
function vsagSet(string $k): string { $v = function_exists('vsdSet') ? vsdSet($k) : ''; return $v !== '' ? $v : (VSAG_DEF[$k] ?? ''); }
function vsagLevelName(): string { $l = vsagSet('sec_level'); return isset(VSAG_LEVELS[$l]) ? $l : 'recommended'; }
/** Уровень + переключатели (автовыход, ночь, код с нового устройства — отдельные настройки Владельца/Бухгалтера). */
function vsagLevel(): array {
    $L = VSAG_LEVELS[vsagLevelName()];
    $L['idle'] = 60 * (int)(in_array(vsagSet('sec_idle_min'), VSAG_SWITCHES['sec_idle_min'], true) ? vsagSet('sec_idle_min') : '45');
    $L['night'] = vsagSet('sec_night_on') === '1';
    $L['dev_code'] = vsagSet('sec_dev_code') === '1';
    return $L;
}
function vsagStrict(): bool { return vsdSet('setup_mode') !== '1'; }
function vsagIsChief(string $role): bool { return in_array($role, VSAG_CHIEF, true); }
function vsagMskHour(): int { return (int)(new DateTimeImmutable('now', new DateTimeZone('Europe/Moscow')))->format('G'); }
function vsagIsNight(): bool {
    $f = (int)vsagSet('sec_night_from'); $t = (int)vsagSet('sec_night_to'); $h = vsagMskHour();
    return $f > $t ? ($h >= $f || $h < $t) : ($h >= $f && $h < $t);
}
function vsagNightText(): string { return sprintf('%02d:00–%02d:00 МСК', (int)vsagSet('sec_night_from'), (int)vsagSet('sec_night_to')); }

/** Проверки ДО выдачи сеанса администратору (после верного личного пароля). Владелец и Бухгалтер — без этих проверок. */
function vsagLoginChecks(int $id, string $role, array $in): void {
    if (vsagIsChief($role) || !vsagStrict()) return;
    $L = vsagLevel(); $A = ['id' => $id, 'role' => $role];
    if (vsagSet('sec_lock') === '1') { vsagEvent('lock_all', $id, null, 'Вход при «Тревоге»'); vslErr(403, 'LOCKED_ALL', 'Вход администраторов закрыт Владельцем. Обратитесь к Владельцу или Бухгалтеру'); }
    if ($L['night'] && vsagIsNight()) { vsagEvent('night', $id, null, 'Вход ночью'); vsagNotify('suspicious', 'Ночная попытка входа в админку', vsagWho($A), 'night:' . $id . ':' . gmdate('YmdH'), 'bad', false); vslErr(403, 'NIGHT', 'Ночью (' . vsagNightText() . ') вход администраторов закрыт'); }
    if ($L['pass'] && !vsagPassActive($id)) {
        vsagEvent('no_pass', $id, null, 'Вход без пропуска');
        vsagNotify('pass_request', 'Администратор просит пропуск в админку', vsagWho($A) . ' — выдайте пропуск в «Мой кабинет» → «Пропуска», если он должен работать', 'nopass:' . $id . ':' . gmdate('YmdH'), 'warn', false);
        vslErr(403, 'NO_PASS', 'Пропуска нет. Попросите Владельца или Бухгалтера выдать пропуск — им уже пришло уведомление');
    }
    $ch = vsagSet('sec_central_hash');
    if ($ch !== '') {
        $c = (string)($in['central'] ?? '');
        if ($c === '') vslErr(422, 'CENTRAL_REQUIRED', 'Введите центральный пароль входа (его сообщает Владелец или Бухгалтер)');
        if (strlen($c) > 200 || !password_verify($c, $ch)) { usleep(random_int(300000, 800000)); vsagEvent('central', $id, null, 'Неверный центральный пароль'); vslErr(422, 'CENTRAL_BAD', 'Центральный пароль не подошёл'); }
    }
}
/** Администратор с НОВОГО компьютера — код уходит ВЛАДЕЛЬЦУ (каналом Владельца), администратор узнаёт его только от Владельца. Переключатель sec_dev_code. */
function vsagDeviceCodeNeeded(int $id, string $role): bool {
    if (vsagIsChief($role) || !vsagStrict() || !vsagLevel()['dev_code']) return false;
    if (vsagDeviceKnown($id)) return false;
    vslRate('sec_devcode', $id, 3, 900);
    $code = str_pad((string)random_int(0, 999999), 6, '0', STR_PAD_LEFT);
    vsagCodeStore($id, 'device', $code);
    $who = vsagWho(['id' => $id, 'role' => $role]);
    vsagDeliver('owner', 'ВикСейл: код для входа администратора ' . $code, "Администратор входит в админку с НОВОГО компьютера.\n$who\n\nЕсли вход согласован — продиктуйте ему код: $code (действует 10 минут).\nЕсли нет — ничего не делайте, вход не состоится.", 'ВикСейл: администратор входит с нового компьютера. Код ' . $code . ' — продиктуйте, только если вход согласован.');
    vsagEvent('dev_code', $id, null, 'Код Владельцу: новый компьютер');
    return true;
}
function vsagDevTok(): string { $t = (string)($_COOKIE['vsd_dev'] ?? ''); return preg_match('/^[a-f0-9]{32}$/', $t) ? $t : ''; }
function vsagDeviceKnown(int $id): bool { $t = vsagDevTok(); return $t !== '' && (bool)vsdOne('SELECT 1 FROM vs_dash_devices WHERE admin_id = :a AND dev_hash = :h', ['a' => $id, 'h' => vsdDevHash($t)]); }
function vsagCodeStore(int $id, string $scope, string $code): void {
    vsdDb()->prepare('INSERT INTO vs_dash_login_codes (admin_id, scope, code_hash, expires_at, tries, blocked_until, sent_at) VALUES (?, ?, ?, UTC_TIMESTAMP() + INTERVAL 10 MINUTE, 0, NULL, UTC_TIMESTAMP())
                      ON DUPLICATE KEY UPDATE code_hash = VALUES(code_hash), expires_at = VALUES(expires_at), tries = 0, blocked_until = NULL, sent_at = VALUES(sent_at)')->execute([$id, $scope, vsdCodeHash($id, $scope, $code)]);
}

/**
 * ДОСТАВКА КОДА / ВАЖНОГО СООБЩЕНИЯ Владельцу или Бухгалтеру своим каналом: mail | sms | both (настройка «для себя» в «Мой кабинет»).
 * SMS не ушло (нет денег на счёте Манго, ошибка, нет телефона) — АВТОМАТИЧЕСКИ дублируем на почту. Возвращает маску, куда ушло.
 */
function vsagDeliver(string $role, string $subj, string $body, string $smsText): string {
    $mail = $role === 'owner' ? vsdSet('email_owner') : vsdSet('email_accountant');   // ОТВЕТЫ ИГОРЯ 18-10: КОДЫ — только основная почта, дежурная сюда не добавляется
    $ch = vsagSet($role === 'owner' ? 'sec_ch_owner' : 'sec_ch_accountant'); if (!in_array($ch, ['mail', 'sms', 'both'], true)) $ch = 'mail';
    $sent = [];
    if ($ch !== 'mail') {
        $ok = false; $an = function_exists('vsdAnchor') ? vsdAnchor() : []; $ph = (string)($an[$role . '_phone'] ?? '');
        if ($ph !== '' && function_exists('vsSmsSend')) { try { $ok = (bool)vsSmsSend($ph, mb_substr($smsText, 0, 268), 'admin'); } catch (Throwable $e) { $ok = false; } }
        vsagEvent('sms', null, null, 'SMS ' . $role . ($ok ? '' : ' — НЕ ушло, дубль на почту'));
        if ($ok) $sent[] = 'SMS'; else $ch = 'both';                                                    // запас: SMS не ушло — точно на почту
    }
    if ($ch !== 'sms' && filter_var($mail, FILTER_VALIDATE_EMAIL)) { if (vsdMailSystem($mail, $subj, $body)) $sent[] = vsdEmailMask($mail); }
    if (!$sent) vslErr(502, 'MAIL', 'Код не ушёл. Попробуйте ещё раз через минуту');
    return implode(' и ', $sent);
}
/** Код входа/подтверждения для Владельца или Бухгалтера (вызывает vsdCodeSend пакета 59 — правка sec1710; и вход по коду без пароля). */
function vsagCodeSendChief(array $A, string $scope): array {
    vslRate('dash_code_send', $A['id'], 3, 900);
    $row = vsdRows('SELECT blocked_until FROM vs_dash_login_codes WHERE admin_id = :a AND scope = :s', ['a' => $A['id'], 's' => $scope]);
    if ($row && $row[0]['blocked_until'] && strtotime($row[0]['blocked_until'] . ' UTC') > time()) vslErr(429, 'CODE_BLOCKED', 'Слишком много попыток. Попробуйте через 15 минут');
    $code = str_pad((string)random_int(0, 999999), 6, '0', STR_PAD_LEFT);
    vsagCodeStore($A['id'], $scope, $code);
    $what = ['login' => 'вход в админку', 'admin' => 'вход в админку', 'journal' => 'журнал действий', 'finance' => 'категория «Финансы»', 'confirm' => 'подтверждение важного действия'][$scope] ?? 'вход';
    $to = vsagDeliver($A['role'], 'ВикСейл: код ' . $code, "Код ($what): $code\nДействует 10 минут. Никому его не сообщайте — сотрудники ВикСейл его не спрашивают.\nЕсли это не вы — смените пароль и включите «Тревогу» в «Безопасность входа».", 'ВикСейл: код ' . $code . ' (' . $what . '). Никому не сообщайте.');
    vsdOA($A, $scope, 'code_sent', 'Код отправлен: ' . $to);
    return ['sent_to' => $to, 'ttl' => 600];
}
/** Знакомое устройство Владельца/Бухгалтера: вход по коду с него был не позже sec_trust_days дней назад. */
function vsagTrusted(int $id): bool {
    $t = vsagDevTok(); if ($t === '') return false;
    $d = (int)vsagSet('sec_trust_days'); if (!in_array((string)$d, VSAG_SWITCHES['sec_trust_days'], true)) $d = 7;
    return (bool)vsdOne('SELECT 1 FROM vs_sec_trust WHERE admin_id = :a AND dev_hash = :h AND code_at > UTC_TIMESTAMP() - INTERVAL ' . $d . ' DAY', ['a' => $id, 'h' => vsdDevHash($t)]);
}
function vsagTrustMark(int $id): void {
    $t = vsagDevTok();
    if ($t === '') { $t = bin2hex(random_bytes(16)); setcookie('vsd_dev', $t, ['expires' => time() + 400 * 86400, 'path' => '/', 'secure' => true, 'httponly' => true, 'samesite' => 'Lax']); $_COOKIE['vsd_dev'] = $t; }
    try { vsdDb()->prepare('INSERT INTO vs_sec_trust (admin_id, dev_hash, device, code_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE code_at = UTC_TIMESTAMP(), device = VALUES(device)')->execute([$id, vsdDevHash($t), vsdUaShort()]); }
    catch (Throwable $e) { error_log('sec59 trust: ' . get_class($e)); }
}
/** Сеанс выдан: «кто сейчас в админке», одна сессия, письмо (и SMS) о входе, «Где находится». */
function vsagLogin(int $id, string $role): void {
    if (defined('VSAG_CTX')) $_SESSION['vsag'] = ['id' => $id, 'ver' => vsagPwVer($id), 'ua' => vsagUaHash(), 'twofa' => true, 'at' => time(), 'act' => time()];
    $_SESSION['vsag_act'] = time();
    $chief = vsagIsChief($role);
    try {
        if (!$chief && vsagStrict() && vsagLevel()['single'])
            vsdDb()->prepare('UPDATE vs_sec_sessions SET killed_at = UTC_TIMESTAMP(), killed_by = 0 WHERE admin_id = ? AND killed_at IS NULL')->execute([$id]);
        vsdDb()->prepare('INSERT INTO vs_sec_sessions (sid_h, admin_id, role, device, ip_mask, started_at, last_at) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP())
                          ON DUPLICATE KEY UPDATE admin_id = VALUES(admin_id), role = VALUES(role), killed_at = NULL, last_at = UTC_TIMESTAMP()')->execute([vsagSidH(), $id, $role, vsdUaShort(), vsdIpMask()]);
    } catch (Throwable $e) { error_log('sec59 login: ' . get_class($e)); }
    $g = vsagGeo(['id' => $id, 'role' => $role], 'login');
    vsagLoginAlert($id, $role, $g);
}
/** Письмо о входе: любой сотрудник, кроме самого Владельца → Владельцу И Бухгалтеру (Бухгалтеру о своём входе — нет). Со ссылкой «Тревога». */
function vsagLoginAlert(int $id, string $role, ?array $g = null): void {
    if ($role === 'owner') { vsagSms($id, $role); return; }
    $A = ['id' => $id, 'role' => $role]; $who = vsagWho($A);
    $geoT = $g ? "\nГде: " . vsagGeoText($g) : '';
    $pass = vsagPassActive($id); $passT = $pass ? "\nПропуск " . ((int)$pass['permanent'] ? 'постоянный' : 'до ' . vsdMsk($pass['until_at'], 'd.m.Y H:i') . ' МСК') . ': ' . implode(', ', vsagSectionTitles(json_decode((string)$pass['sections'], true) ?: [])) : '';
    foreach (['owner', 'accountant'] as $to) {
        if ($to === $role) continue;
        $mails = array_values(array_unique(array_filter($to === 'owner' ? [vsdSet('email_owner'), vsagOwnerDuty()] : [vsdSet('email_accountant')], fn($x) => (bool)filter_var($x, FILTER_VALIDATE_EMAIL))));   // ОТВЕТЫ ИГОРЯ 18-10: Владельцу — основная + дежурная
        if (!$mails) continue;
        $link = vsagLinkMake('lock_all', $to, null, 24);
        foreach ($mails as $mail) vsdMailSystem($mail, 'ВикСейл: вход в админку — ' . (VSDASH_ROLE_T[$role] ?? $role),
            "Вход в админку ВикСейл.\n$who$geoT$passT\n\nЕсли вход не согласован — откройте ссылку, ВОЙДИТЕ как Владелец или Бухгалтер и нажмите кнопку: все администраторы будут выгнаны и не смогут войти, пока Вы или Бухгалтер не откроете вход снова.\n$link\n\nСсылка действует 24 часа и только один раз. Пароли по ссылкам из писем ВикСейл не спрашивает.");
    }
    vsagSms($id, $role);
}
/** SMS о входе. sec_sms: off | admins (вход администраторов — обоим) | all (+ вход Владельца → Бухгалтеру, вход Бухгалтера → Владельцу). Письмо о входе уходит ВСЕГДА — это и есть запас. */
function vsagSms(int $id, string $role): void {
    $m = vsagSet('sec_sms'); if ($m === 'off' || !function_exists('vsSmsSend')) return;
    if (vsagIsChief($role) && $m !== 'all') return;
    $an = function_exists('vsdAnchor') ? vsdAnchor() : [];
    $to = vsagIsChief($role) ? array_diff(['owner', 'accountant'], [$role]) : ['owner', 'accountant'];
    $txt = 'ВикСейл: вход в админку. ' . (VSDASH_ROLE_T[$role] ?? $role) . ' #' . $id . ', ' . vsdMsk(gmdate('Y-m-d H:i:s'), 'd.m H:i') . ' МСК. Не Вы? Письмо со ссылкой «Тревога» — на почте.';
    foreach ($to as $r) { $ph = (string)($an[$r . '_phone'] ?? ''); $ok = false;
        if ($ph !== '') { try { $ok = (bool)vsSmsSend($ph, $txt, 'admin'); } catch (Throwable $e) { $ok = false; } }
        vsagEvent('sms', $id, null, 'SMS о входе → ' . $r . ($ok ? '' : ' — НЕ ушло (письмо о входе ушло на почту)')); }
}

/* ================= 3. КАЖДЫЙ ЗАПРОС СОТРУДНИКА (vsdAdmin → vsagCheck) ================= */
function vsagCheck(array $A): void {
    static $done = false; if ($done) return; $done = true;
    if (session_status() !== PHP_SESSION_ACTIVE) return;
    $chief = vsagIsChief($A['role']); $strict = vsagStrict(); $L = vsagLevel();
    $act = (string)($_GET['action'] ?? '');
    $passive = ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET' && in_array($act, VSAG_PASSIVE, true);
    try {
        $r = vsdRows('SELECT killed_at FROM vs_sec_sessions WHERE sid_h = :h', ['h' => vsagSidH()]);
        if ($r && $r[0]['killed_at'] !== null) { vsagLogout('kick'); vslErr(401, 'KICKED', 'Сеанс закрыт Владельцем или Бухгалтером'); }
        if ($A['role'] !== 'owner' && vsagIsApi() && !vsagAcked($A['id']) && !preg_match('#/sec$#', vsagPath())) vslErr(403, 'ACK_REQUIRED', 'Сначала ознакомьтесь с «Положением о доступе к админке»');
        if (!$chief && $strict) {
            if (vsagSet('sec_lock') === '1') { vsagLogout('lock'); vslErr(401, 'LOCKED_ALL', 'Вход администраторов закрыт'); }
            $last = (int)($_SESSION['vsag']['act'] ?? $_SESSION['vsag_act'] ?? time());
            if ($last < time() - $L['idle']) { vsagEvent('idle', $A['id'], null, 'Автовыход: ' . intdiv($L['idle'], 60) . ' мин без действий'); vsagLogout('idle'); vslErr(401, 'IDLE', 'Вы долго не работали — войдите снова'); }
            if ($L['night'] && vsagIsNight()) { vsagLogout('night'); vslErr(401, 'NIGHT', 'Ночью вход администраторов закрыт'); }
            if ($L['pass']) {
                $p = vsagPassActive($A['id']);
                if (!$p) { vsagEvent('pass_end', $A['id'], null, 'Пропуск закончился или отозван — выход'); vsagLogout('pass'); vslErr(401, 'PASS_END', 'Пропуск закончился или отозван'); }
                $key = vsagSectionOfRequest();
                if ($key !== null && !in_array($key, ['today', 'notify'], true) && !in_array($key, json_decode((string)$p['sections'], true) ?: [], true)) {
                    vsagEvent('pass_deny', $A['id'], null, 'Раздел вне пропуска: ' . $key); vslErr(404, 'NOT_FOUND');
                }
            }
            if ($L['no_export'] && preg_match('/(csv|xlsx|export|download_all|dump|backup)/i', $act . ' ' . (string)($_GET['format'] ?? '') . ' ' . vsagPath())) {
                vsagEvent('export_deny', $A['id'], null, 'Выгрузка запрещена администраторам'); vsagNotify('suspicious', 'Администратор пытался выгрузить данные', vsagWho($A), 'exp:' . $A['id'] . ':' . gmdate('YmdH'), 'warn', false);
                vslErr(403, 'EXPORT_DENIED', 'Выгрузки и массовые скачивания администраторам закрыты');
            }
        }
        if (!$passive) { if (isset($_SESSION['vsag'])) $_SESSION['vsag']['act'] = time(); $_SESSION['vsag_act'] = time(); }
        $sec = vsagSectionOfRequest();
        vsdDb()->prepare('INSERT INTO vs_sec_sessions (sid_h, admin_id, role, device, ip_mask, started_at, last_at, last_page) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP(), ?)
                          ON DUPLICATE KEY UPDATE last_at = IF(?, last_at, UTC_TIMESTAMP()), last_page = IF(? IS NULL, last_page, VALUES(last_page))')
            ->execute([vsagSidH(), $A['id'], $A['role'], vsdUaShort(), vsdIpMask(), $sec, $passive ? 1 : 0, $sec]);
        vsagGeoTick($A);                                                                               // «Где находится» — раз в sec_geo_min минут или при смене IP
    } catch (Throwable $e) { if (str_starts_with(get_class($e), 'Vsl')) throw $e; error_log('sec59 check: ' . get_class($e)); }
}
function vsagSectionOfRequest(): ?string {
    static $k = false; if ($k !== false) return $k;
    $p = vsagPath(); $k = null;
    if ($p === '/admin2/' || $p === '/admin2/index.php') { $s = (string)($_GET['s'] ?? 'today'); $k = $s === 'bots' ? 'bots_all' : (preg_match('/^[a-z0-9_]{2,32}$/', $s) ? $s : 'today'); return $k; }
    if (preg_match('#^/(?:admin2/api|api/v7/admin)/([a-z0-9-]{2,32})#', $p, $m)) {
        $api = $m[1];                                                                              // АУДИТ 19-10 — исправлено: admin-dash и suggest — раздел по действию
        $act = (string)($_GET['action'] ?? ''); if ($act === '' && ($_SERVER['REQUEST_METHOD'] ?? '') === 'POST') { $j = json_decode((string)file_get_contents('php://input', false, null, 0, 65536), true); $act = is_array($j) ? (string)($j['action'] ?? '') : ''; }
        // Kit requests use the requested section, including POST actions sent as JSON.
        if ($api === 'dash-kit') {
            $sectionInput = $_GET;
            if (($_SERVER['REQUEST_METHOD'] ?? '') === 'POST') {
                $sectionRaw = (string)file_get_contents('php://input', false, null, 0, 65537);
                $sectionInput = strlen($sectionRaw) <= 65536 ? json_decode($sectionRaw, true) : null;
            }
            $section = is_array($sectionInput) ? ($sectionInput['screen'] ?? '') : '';
            return $k = is_string($section) && in_array($section, VSAG_API_SECTIONS['dash-kit'], true) ? $section : 'dash-kit';
        }
        // Financial travel reads and commands require the dedicated financial section.
        if ($api === 'travel' && str_starts_with($act, 'fin_')) return $k = 'fin_travel';
        if ($api === 'dash') $api = preg_match('/^(modbots?|modbot_|words)/', $act) ? 'dash:modbots' : ($act === 'adclicks' ? 'dash:adclicks' : ($act === 'audit' ? 'dash:audit' : ($act === 'shop_queue' ? 'dash:shop' : 'dash')));
        if ($api === 'dash' && str_starts_with($act, 'legacy_')) { $scr = preg_replace('/[^a-z0-9_]/', '', (string)($_GET['screen'] ?? ($j['screen'] ?? ''))); return $k = $scr !== '' ? $scr : 'legacy'; }   // старые экраны — только по пропуску в этот экран
        if ($api === 'suggest' && $act === 'dict' && ($_SERVER['REQUEST_METHOD'] ?? '') === 'GET') return $k = null;   // поиск раздела админки — нужен всем вошедшим
        $sec = VSAG_API_SECTIONS[$api] ?? null; return $k = $sec === null ? null : $sec[0] . '*';
    }
    $old = preg_replace('#^/admin2/old#', '/admin', $p) . (isset($_SERVER['QUERY_STRING']) && $_SERVER['QUERY_STRING'] !== '' ? '?' . $_SERVER['QUERY_STRING'] : '');
    $best = 0;
    foreach (vsagMenuAll() as $it) { $u = (string)($it['url'] ?? ''); if ($u === '' || str_starts_with($u, '/admin2/')) continue;
        if (str_starts_with($old, $u) && strlen($u) > $best) { $best = strlen($u); $k = (string)$it['key']; } }
    return $k;
}
function vsagMenuAll(): array {
    static $all = null; if ($all !== null) return $all; $all = [];
    $m = json_decode((string)@file_get_contents(__DIR__ . '/menu59.json'), true) ?: [];
    foreach ($m['groups'] ?? [] as $g) foreach ($g['items'] as $it) { $it['_fin'] = ($g['scope'] ?? '') === 'finance'; $all[] = $it; }
    return $all;
}
/** Разделы для пропуска: ['main' => [ключ => название], 'fin' => [ключ => название]]. Нельзя: разделы Владельца, «Сотрудники», «Кто что делал», настройки входа. */
function vsagPassableGroups(): array {
    $deny = array_merge(array_keys(VSDASH_OWNER_AREAS), ['staff', 'access', 'security', 'cabinet', 'settings', 'sms', 'audit', 'today', 'notify', 'fin_who']);
    $out = ['main' => [], 'fin' => []];
    foreach (vsagMenuAll() as $it) if (empty($it['owner_only']) && empty($it['nomenu']) && !in_array($it['key'], $deny, true)) $out[!empty($it['_fin']) ? 'fin' : 'main'][$it['key']] = (string)$it['t'];
    return $out;
}
function vsagPassable(): array { $g = vsagPassableGroups(); return $g['main'] + $g['fin']; }
function vsagSectionTitles(array $keys): array { $p = vsagPassable(); return array_values(array_map(fn($k) => $p[$k] ?? $k, array_filter($keys, fn($k) => is_string($k) && !str_ends_with($k, '*')))); }
function vsagPassActive(int $id): ?array {
    $r = vsdRows('SELECT id, sections, until_at, permanent, note FROM vs_sec_passes WHERE admin_id = :a AND revoked_at IS NULL AND until_at > UTC_TIMESTAMP() ORDER BY until_at DESC LIMIT 1', ['a' => $id]);
    if (!$r) return null;
    $secs = json_decode((string)$r[0]['sections'], true) ?: [];
    foreach (VSAG_API_SECTIONS as $api => $list) if (is_array($list) && array_intersect($list, $secs)) $secs[] = $list[0] . '*';
    $r[0]['sections'] = json_encode(array_values(array_unique($secs)));
    return $r[0];
}
/** «Финансы» по пропуску: Администратор, пропуск действует и в нём есть этот пункт «Финансов» ($key = '' — хотя бы один). Вызывает vsdFinanceAllowed / vsdFinanceEnter (sec1710). */
function vsagFinPass(array $A, string $key = ''): bool {
    if ($A['role'] !== 'admin' || empty($A['id'])) return false;
    $p = vsagPassActive((int)$A['id']); if (!$p) return false;
    $fin = array_keys(vsagPassableGroups()['fin']); $secs = json_decode((string)$p['sections'], true) ?: [];
    return $key === '' ? (bool)array_intersect($fin, $secs) : (in_array($key, $secs, true) || in_array($key, ['finance', 'fin_log'], true) && (bool)array_intersect($fin, $secs));
}
function vsagMenuFilter(array $A, array $menu): array {
    if (vsagIsChief($A['role']) || !vsagStrict() || !vsagLevel()['pass']) return $menu;
    $p = vsagPassActive($A['id']); $ok = array_merge(['today', 'notify'], $p ? (json_decode((string)$p['sections'], true) ?: []) : []);
    $out = [];
    foreach ($menu['groups'] as $g) { $items = array_values(array_filter($g['items'], fn($it) => in_array($it['key'], $ok, true))); if ($items) { $g['items'] = $items; $out[] = $g; } }
    return ['groups' => $out];
}

/* ================= 4. ПРОПУСКА, «КТО СЕЙЧАС В АДМИНКЕ», ВЫГНАТЬ, ТРЕВОГА ================= */
function vsagNeedChief(array $A): void { if (!vsagIsChief($A['role'])) { vsdOwnerArea($A, 'security', true); vslErr(404, 'NOT_FOUND'); } }
/** Выдать пропуск: $hours из VSAG_PASS_HOURS или 0 + $permanent = true («Постоянный, до отзыва»). Финансы — только если отмечены; письмо обоим. */
function vsagPassGrant(array $A, int $adminId, int $hours, array $sections, string $note, bool $permanent = false): array {
    vsagNeedChief($A);
    if (!$permanent && !in_array($hours, VSAG_PASS_HOURS, true)) vslErr(422, 'BAD_HOURS', 'Выберите срок: 2, 5, 8, 10, 12, 24 часа, 2 дня, неделю или «Постоянный»');
    $role = vsdRoleNorm((string)(vsdOne('SELECT role FROM vs_admin_roles WHERE admin_id = :a', ['a' => $adminId]) ?? ''));
    if ($role === '' || vsagIsChief($role)) vslErr(422, 'BAD_STAFF', 'Пропуск выдаётся только администраторам');
    $G = vsagPassableGroups(); $ok = $G['main'] + $G['fin'];
    $secs = array_values(array_unique(array_filter($sections, fn($s) => is_string($s) && isset($ok[$s]))));
    if (function_exists('vsdConfirm')) vsdConfirm($A, 'Пропуск администратору #' . $adminId . ': ' . implode(',', $secs) . ($permanent ? ' (постоянный)' : ' на ' . $hours . ' ч'), (bool)array_intersect($secs, array_keys($G['fin'])) || $permanent);   // АУДИТ 19-10 — исправлено: пропуск — только с кодом из письма (в «Финансы» и постоянный — даже в наладке)
    if (!$secs) vslErr(422, 'NO_SECTIONS', 'Отметьте хотя бы один раздел');
    if (count($secs) > 60) vslErr(422, 'TOO_MANY');
    $fin = array_values(array_intersect($secs, array_keys($G['fin'])));
    if ($fin && $role !== 'admin') vslErr(422, 'FIN_ADMIN_ONLY', '«Финансы» можно открыть только роли «Администратор»');
    $note = mb_substr(trim(preg_replace('/[\x00-\x1F<>]/u', ' ', $note) ?? ''), 0, 200);
    vslRate('sec_pass', $A['id'], 30, 3600);
    vsdDb()->prepare('UPDATE vs_sec_passes SET revoked_at = UTC_TIMESTAMP(), revoked_by = ? WHERE admin_id = ? AND revoked_at IS NULL AND until_at > UTC_TIMESTAMP()')->execute([$A['id'], $adminId]);
    if ($permanent) vsdDb()->prepare('INSERT INTO vs_sec_passes (admin_id, sections, permanent, until_at, granted_by, granted_role, note, created_at) VALUES (?, ?, 1, ?, ?, ?, ?, UTC_TIMESTAMP())')
        ->execute([$adminId, json_encode($secs), VSAG_FOREVER, $A['id'], $A['role'], $note !== '' ? $note : null]);
    else vsdDb()->prepare('INSERT INTO vs_sec_passes (admin_id, sections, permanent, until_at, granted_by, granted_role, note, created_at) VALUES (?, ?, 0, UTC_TIMESTAMP() + INTERVAL ? HOUR, ?, ?, ?, UTC_TIMESTAMP())')
        ->execute([$adminId, json_encode($secs), $hours, $A['id'], $A['role'], $note !== '' ? $note : null]);
    $term = $permanent ? 'постоянный (до отзыва)' : vsagHoursText($hours);
    $t = 'Пропуск администратору ' . vsdShortName((string)(vsdOne('SELECT name FROM ' . VSDASH_ADMIN_TBL . ' WHERE id = :i', ['i' => $adminId]) ?? '')) . ' #' . $adminId . ', ' . $term . ': ' . implode(', ', vsagSectionTitles($secs));
    vsdOA($A, 'security', 'change', mb_substr($t, 0, 200), null, ['hours' => $permanent ? 'forever' : $hours, 'sections' => $secs], true);
    vsagEvent($fin ? 'pass_fin' : 'pass', $adminId, null, mb_substr($t, 0, 200));
    vsdAlarm($A, ($fin ? 'ВНИМАНИЕ: пропуск в «Финансы». ' : '') . $t);                               // письмо Владельцу И Бухгалтеру
    return ['ok' => true, 'until' => $permanent ? 'до отзыва' : vsdMsk(gmdate('Y-m-d H:i:s', time() + $hours * 3600), 'd.m H:i'), 'fin' => (bool)$fin];
}
function vsagHoursText(int $h): string { return $h === 48 ? 'на 2 дня' : ($h === 168 ? 'на неделю' : 'на ' . $h . ' ч'); }
function vsagPassRevoke(array $A, int $adminId): array {
    vsagNeedChief($A);
    vsdDb()->prepare('UPDATE vs_sec_passes SET revoked_at = UTC_TIMESTAMP(), revoked_by = ? WHERE admin_id = ? AND revoked_at IS NULL AND until_at > UTC_TIMESTAMP()')->execute([$A['id'], $adminId]);
    vsdDb()->prepare('UPDATE vs_sec_sessions SET killed_at = UTC_TIMESTAMP(), killed_by = ? WHERE admin_id = ? AND killed_at IS NULL')->execute([$A['id'], $adminId]);
    vsdOA($A, 'security', 'change', 'Пропуск администратора #' . $adminId . ' отозван, сеансы закрыты', null, null, true);
    vsagEvent('pass_revoke', $adminId, null, 'Пропуск отозван');
    return ['ok' => true];
}
function vsagSessions(): array {
    $rows = vsdRows('SELECT s.*, a.name, g.ip, g.country, g.country_t, g.region, g.city, g.provider, g.fp, g.flags FROM vs_sec_sessions s
        LEFT JOIN ' . VSDASH_ADMIN_TBL . ' a ON a.id = s.admin_id
        LEFT JOIN vs_sec_geo g ON g.id = (SELECT MAX(g2.id) FROM vs_sec_geo g2 WHERE g2.sid_h = s.sid_h)
        WHERE s.killed_at IS NULL AND s.last_at > UTC_TIMESTAMP() - INTERVAL 30 MINUTE ORDER BY s.last_at DESC LIMIT 100');
    $menu = []; foreach (vsagMenuAll() as $it) $menu[$it['key']] = $it['t'];
    $me = vsagSidH();
    return array_map(function ($r) use ($menu, $me) {
        $pg = rtrim((string)$r['last_page'], '*');
        return ['id' => substr((string)$r['sid_h'], 0, 16), 'admin_id' => (int)$r['admin_id'], 'who' => vsdShortName((string)$r['name']), 'role' => (string)$r['role'], 'role_t' => VSDASH_ROLE_T[$r['role']] ?? $r['role'],
            'device' => (string)$r['device'], 'ip' => (string)($r['ip'] ?? $r['ip_mask']), 'geo' => vsagGeoText($r), 'provider' => (string)($r['provider'] ?? ''), 'fp' => (string)($r['fp'] ?? ''),
            'flags' => (string)($r['flags'] ?? ''), 'since' => vsdMsk($r['started_at'], 'H:i'), 'last' => vsdMsk($r['last_at'], 'H:i'), 'page' => $menu[$pg] ?? ($pg !== '' ? $pg : '—'), 'me' => hash_equals((string)$r['sid_h'], $me)];
    }, $rows);
}
function vsagKick(array $A, string $id): array {
    vsagNeedChief($A);
    if (!preg_match('/^[a-f0-9]{16}$/', $id)) vslErr(422, 'BAD_ID');
    $r = vsdRows('SELECT sid_h, admin_id, role FROM vs_sec_sessions WHERE sid_h LIKE :p AND killed_at IS NULL LIMIT 1', ['p' => $id . '%']);
    if (!$r) vslErr(404, 'NOT_FOUND');
    if ($r[0]['role'] === 'owner' && $A['role'] !== 'owner') vslErr(403, 'FORBIDDEN', 'Сеанс Владельца закрывает только Владелец');
    if (hash_equals((string)$r[0]['sid_h'], vsagSidH())) vslErr(409, 'SELF', 'Это ваш сеанс — нажмите «Выход»');
    vsdDb()->prepare('UPDATE vs_sec_sessions SET killed_at = UTC_TIMESTAMP(), killed_by = ? WHERE sid_h = ?')->execute([$A['id'], $r[0]['sid_h']]);
    vsdOA($A, 'security', 'change', 'Выгнан сеанс сотрудника #' . $r[0]['admin_id'], null, null, true); vsagEvent('kick', (int)$r[0]['admin_id'], null, 'Выгнан (' . $A['role'] . ')');
    return ['ok' => true];
}
function vsagKickAll(array $A, bool $lock): array {
    vsagNeedChief($A);
    $by = (int)$A['id'];
    $n = vsdDb()->prepare("UPDATE vs_sec_sessions SET killed_at = UTC_TIMESTAMP(), killed_by = ? WHERE killed_at IS NULL AND role NOT IN ('owner','accountant')"); $n->execute([$by]);
    vsdDb()->prepare('UPDATE vs_sec_passes SET revoked_at = UTC_TIMESTAMP(), revoked_by = ? WHERE revoked_at IS NULL AND until_at > UTC_TIMESTAMP()')->execute([$by]);
    if ($lock) vsagSetSave('sec_lock', '1', $by);
    vsdOA($A, 'security', 'change', $lock ? 'ТРЕВОГА: все администраторы выгнаны, вход закрыт' : 'Выгнаны все администраторы', null, null, true);
    vsagEvent($lock ? 'lock_all' : 'kick_all', null, null, ($lock ? 'Тревога' : 'Выгнать всех') . ': закрыто сеансов ' . $n->rowCount());
    vsdAlarm($A, $lock ? 'ТРЕВОГА: все администраторы выгнаны, вход администраторов закрыт' : 'Выгнаны все администраторы');
    return ['ok' => true, 'closed' => $n->rowCount()];
}
function vsagUnlock(array $A): array {
    vsagNeedChief($A); vsdConfirm($A, 'Открыть вход администраторов после «Тревоги»', true);
    vsagSetSave('sec_lock', '0', $A['id']); vsdAlarm($A, 'Вход администраторов снова открыт'); return ['ok' => true];
}
function vsagSetSave(string $k, string $v, int $by): void {
    vsdDb()->prepare('INSERT INTO vs_dash_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')->execute([$k, $v, $by]);
}
/** Переключатели безопасности (Владелец ИЛИ Бухгалтер; каждое изменение — журнал и письмо обоим). Канал кодов — только «для себя». */
function vsagSwitchesSave(array $A, array $in): array {
    vsagNeedChief($A);
    $ch = [];
    foreach (VSAG_SWITCHES as $k => $allowed) if (array_key_exists($k, $in)) { $v = (string)$in[$k]; if (!in_array($v, $allowed, true)) vslErr(422, 'BAD_VALUE', 'Недопустимое значение: ' . $k); if ($v !== vsagSet($k)) $ch[$k] = $v; }
    if (array_key_exists('my_channel', $in)) { $v = (string)$in['my_channel']; if (!in_array($v, ['mail', 'sms', 'both'], true)) vslErr(422, 'BAD_VALUE'); $k = $A['role'] === 'owner' ? 'sec_ch_owner' : 'sec_ch_accountant'; if ($v !== vsagSet($k)) $ch[$k] = $v; }
    if (!$ch) return ['ok' => true, 'changed' => 0];
    vslRate('sec_switch', $A['id'], 40, 3600);
    foreach ($ch as $k => $v) { $before = vsagSet($k); vsagSetSave($k, $v, $A['id']); vsdOA($A, 'security', 'change', 'Настройка ' . $k, ['v' => $before], ['v' => $v], true); }
    vsdAlarm($A, 'Настройки безопасности админки: ' . implode(', ', array_map(fn($k, $v) => $k . ' = ' . $v, array_keys($ch), array_values($ch))));
    return ['ok' => true, 'changed' => count($ch)];
}

/* ================= 5. ПАРОЛИ: центральный, аварийная смена пароля Владельца ================= */
function vsagCentralSet(array $A, string $new, $myPass): array {
    vsagNeedChief($A);
    if ($new !== '' && (strlen($new) < 12 || strlen($new) > 200)) vslErr(422, 'BAD_PASSWORD', 'Центральный пароль — от 12 знаков');
    vsdPassword($A, $myPass);
    vsdConfirm($A, $new === '' ? 'Убрать центральный пароль входа' : 'Новый центральный пароль входа', true);
    vsagSetSave('sec_central_hash', $new === '' ? '' : password_hash($new, PASSWORD_DEFAULT), $A['id']);
    vsdOA($A, 'security', 'change', $new === '' ? 'Центральный пароль убран' : 'Центральный пароль изменён', null, null, true);
    vsagEvent('central', null, null, ($A['role'] === 'owner' ? 'Владелец' : 'Бухгалтер') . ($new === '' ? ' убрал(а)' : ' сменил(а)') . ' центральный пароль');
    vsdAlarm($A, $new === '' ? 'Центральный пароль входа убран' : 'Центральный пароль входа изменён');
    return ['ok' => true];
}
/** Пароль администратора из кабинета Владельца/Бухгалтера (то же, что staff_pass 59, но только для НЕ-руководителей). */
function vsagStaffPass(array $A, int $id, string $pw): array {
    vsagNeedChief($A);
    $role = vsdRoleNorm((string)(vsdOne('SELECT role FROM vs_admin_roles WHERE admin_id = :a', ['a' => $id]) ?? ''));
    if ($role === '' || vsagIsChief($role)) vslErr(403, 'FORBIDDEN', 'Здесь — только пароли администраторов');
    if (strlen($pw) < 12 || strlen($pw) > 200) vslErr(422, 'BAD_PASSWORD', 'Пароль — от 12 знаков');
    vslRate('dash_cred', $A['id'], 20, 3600);
    vsdConfirm($A, 'Пароль сотрудника #' . $id);
    vsdDb()->prepare('UPDATE ' . VSDASH_ADMIN_TBL . ' SET password_hash = ? WHERE id = ?')->execute([password_hash($pw, PASSWORD_DEFAULT), $id]);
    vsagPwBump($id);
    vsdOA($A, 'staff', 'change', 'Пароль сотрудника #' . $id . ' изменён', null, null, true); vsdAlarm($A, 'Пароль сотрудника #' . $id . ' изменён');
    return ['ok' => true];
}
function vsagOwnerResetRequest(array $A, string $new, $myPass): array {
    if ($A['role'] !== 'accountant') vslErr(403, 'FORBIDDEN', 'Аварийная смена — только для Бухгалтера; Владелец меняет свой пароль сам');
    if (strlen($new) < 12 || strlen($new) > 200) vslErr(422, 'BAD_PASSWORD', 'Пароль — от 12 знаков');
    vslRate('sec_owner_reset', $A['id'], 3, 86400);
    vsdPassword($A, $myPass);
    vsdConfirm($A, 'Аварийная смена пароля Владельца', true);
    $owner = vsagOwnerId(); if (!$owner) vslErr(409, 'NO_OWNER', 'Учётка Владельца не найдена');
    if (vsdOne("SELECT 1 FROM vs_sec_owner_reset WHERE status = 'wait'")) vslErr(409, 'PENDING', 'Запрос уже ждёт — отмените его или дождитесь');
    $tok = bin2hex(random_bytes(24));
    vsdDb()->prepare("INSERT INTO vs_sec_owner_reset (owner_id, by_id, new_hash, cancel_h, status, created_at, apply_at) VALUES (?, ?, ?, ?, 'wait', UTC_TIMESTAMP(), UTC_TIMESTAMP() + INTERVAL 1 HOUR)")
        ->execute([$owner, $A['id'], password_hash($new, PASSWORD_DEFAULT), hash_hmac('sha256', $tok, vsagKey() . '|link')]);
    $rid = (int)vsdDb()->lastInsertId();
    vsdDb()->prepare("INSERT INTO vs_sec_links (link_h, kind, for_role, ref_id, expires_at) VALUES (?, 'cancel_reset', 'owner', ?, UTC_TIMESTAMP() + INTERVAL 2 HOUR)")->execute([hash_hmac('sha256', $tok, vsagKey() . '|link'), $rid]);
    $at = vsdMsk(gmdate('Y-m-d H:i:s', time() + 3600), 'd.m.Y H:i');
    $link = vsagBaseUrl() . '/admin2/cancel.php?t=' . $tok;
    foreach (array_unique(array_filter([vsdSet('email_owner'), vsagOwnerDuty()], fn($x) => (bool)filter_var($x, FILTER_VALIDATE_EMAIL))) as $om) vsdMailSystem($om, 'ВикСейл: ВАЖНО — Бухгалтер меняет ваш пароль (через 1 час)',   // ОТВЕТЫ ИГОРЯ 18-10: + дежурная
        "Бухгалтер запросил аварийную смену пароля Владельца.\nКто: " . vsagWho($A) . "\nПароль сменится в $at МСК.\n\nЕсли Вы этого не просили — откройте ссылку, войдите по коду на свою почту и нажмите «Отменить»:\n$link\n\nВход по коду работает и без пароля — Ваш вход это не остановит. Если просили — ничего делать не нужно.");
    vsdMailSystem(vsdSet('email_accountant'), 'ВикСейл: запрос на смену пароля Владельца принят',
        "Пароль Владельца сменится в $at МСК, если Владелец не отменит. Владельцу письмо уже отправлено.\nСообщите ему новый пароль лично (не письмом и не в мессенджере).");
    vsdOA($A, 'owner_profile', 'change', 'Аварийная смена пароля Владельца запрошена (через 1 ч)', null, ['apply_at' => $at], true);
    vsagEvent('owner_reset', $owner, null, 'Запрос Бухгалтера, применится ' . $at);
    vsdAlarm($A, 'Бухгалтер запросил аварийную смену пароля Владельца — применится в ' . $at . ' МСК');
    return ['ok' => true, 'status' => 'wait', 'apply_at' => $at, 'mail_owner' => vsdEmailMask(vsdSet('email_owner'))];
}
/** ОТВЕТЫ ИГОРЯ 18-10: ДЕЖУРНАЯ почта Владельца (адрес — только в конфиге) — только ДУБЛИ уведомлений и тревог. Источник — ядро VsOwnerCfg
 *  (owner_email_duty / VSD_OWNER_EMAIL_DUTY), запасной — тот же ключ конфига 60 (vsdAnchor). Коды входа/подтверждения (vsagDeliver) — НЕ сюда. */
function vsagOwnerDuty(): string {
    static $d = null; if ($d !== null) return $d;
    $main = mb_strtolower(trim((string)vsdSet('email_owner'))); $d = '';
    $list = function_exists('vsOwnerMails') ? vsOwnerMails(true) : [(string)((function_exists('vsdAnchor') ? vsdAnchor() : [])['owner_email_duty'] ?? '')];
    foreach ($list as $m) { $m = mb_strtolower(trim((string)$m)); if ($m !== $main && filter_var($m, FILTER_VALIDATE_EMAIL) && !preg_match('/[
,;]/', $m)) { $d = $m; break; } }
    return $d;
}
function vsagOwnerId(): int {
    $an = function_exists('vsdAnchor') ? vsdAnchor() : []; $ids = array_map('intval', (array)($an['owner_admin_ids'] ?? []));
    if ($ids) return $ids[0];
    if (function_exists('vsOwnerCfg') && ($oi = vsOwnerCfg()['owner_ids'])) return (int)$oi[0];   // ПРОВЕРКА 19-10 (после отключения света) — исправлено: сначала конфиг VsOwnerCfg, база — только запасной путь
    return (int)(vsdOne("SELECT admin_id FROM vs_admin_roles WHERE role = 'owner' ORDER BY admin_id LIMIT 1") ?? 0);
}
function vsagOwnerResetCancel(?array $A, string $why): array {
    $n = vsdDb()->prepare("UPDATE vs_sec_owner_reset SET status = 'cancelled', done_at = UTC_TIMESTAMP(), done_note = ? WHERE status = 'wait'"); $n->execute([mb_substr($why, 0, 120)]);
    if ($n->rowCount()) {
        vsagEvent('owner_reset', null, null, 'Отменено: ' . $why);
        foreach ([vsdSet('email_owner'), vsagOwnerDuty(), vsdSet('email_accountant')] as $m) if (filter_var($m, FILTER_VALIDATE_EMAIL)) vsdMailSystem($m, 'ВикСейл: смена пароля Владельца ОТМЕНЕНА', 'Аварийная смена пароля Владельца отменена (' . $why . '). Пароль Владельца прежний.');
        if ($A) vsdOA($A, 'owner_profile', 'change', 'Аварийная смена пароля Владельца отменена', null, null, true);
    }
    return ['ok' => true, 'cancelled' => $n->rowCount() > 0];
}
function vsagOwnerResetApplyDue(): int {
    $done = 0;
    foreach (vsdRows("SELECT id, owner_id, new_hash FROM vs_sec_owner_reset WHERE status = 'wait' AND apply_at <= UTC_TIMESTAMP() LIMIT 5") as $r) {
        $pdo = vsdDb(); $pdo->beginTransaction();
        $st = $pdo->prepare("UPDATE vs_sec_owner_reset SET status = 'applied', done_at = UTC_TIMESTAMP() WHERE id = ? AND status = 'wait'"); $st->execute([(int)$r['id']]);
        if ($st->rowCount() === 1) $pdo->prepare('UPDATE ' . VSDASH_ADMIN_TBL . ' SET password_hash = ? WHERE id = ?')->execute([(string)$r['new_hash'], (int)$r['owner_id']]);
        $pdo->commit();
        if ($st->rowCount() !== 1) continue;
        vsagPwBump((int)$r['owner_id']); $done++;
        vsdOA(['id' => (int)$r['owner_id'], 'role' => 'owner'], 'owner_profile', 'change', 'Аварийная смена пароля Владельца ПРИМЕНЕНА (через 1 час после запроса Бухгалтера)', null, null, true);
        vsagEvent('owner_reset', (int)$r['owner_id'], null, 'Применено');
        foreach ([vsdSet('email_owner'), vsagOwnerDuty(), vsdSet('email_accountant')] as $m) if (filter_var($m, FILTER_VALIDATE_EMAIL)) vsdMailSystem($m, 'ВикСейл: пароль Владельца изменён', 'Аварийная смена пароля Владельца применена. Все прежние входы Владельца закрыты. Вход по коду на почту Владельца работает как раньше. После входа — сменить пароль на свой («Мой кабинет» → «Мой пароль»).');
    }
    return $done;
}

/* ================= 6. ССЫЛКИ ИЗ ПИСЕМ — выполняет ТОЛЬКО вошедший Владелец или Бухгалтер ================= */
function vsagBaseUrl(): string { $h = (string)(getenv('VS_SITE_URL') ?: 'https://viksale.ru'); return rtrim($h, '/'); }
function vsagLinkMake(string $kind, string $forRole, ?int $ref, int $hours): string {
    $tok = bin2hex(random_bytes(24));
    try { vsdDb()->prepare('INSERT INTO vs_sec_links (link_h, kind, for_role, ref_id, expires_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP() + INTERVAL ? HOUR)')->execute([hash_hmac('sha256', $tok, vsagKey() . '|link'), $kind, $forRole, $ref, $hours]); }
    catch (Throwable $e) { error_log('sec59 link: ' . get_class($e)); }
    return vsagBaseUrl() . '/admin2/cancel.php?t=' . $tok;
}
function vsagLinkPeek(string $tok): ?array {
    if (!preg_match('/^[a-f0-9]{48}$/', $tok)) return null;
    $r = vsdRows('SELECT * FROM vs_sec_links WHERE link_h = :h AND used_at IS NULL AND expires_at > UTC_TIMESTAMP()', ['h' => hash_hmac('sha256', $tok, vsagKey() . '|link')]);
    return $r[0] ?? null;
}
/** $A — вошедший сотрудник (обязателен; только Владелец или Бухгалтер). Отмена смены пароля Владельца — только Владелец. */
function vsagLinkUse(string $tok, array $A): array {
    if (!vsagIsChief($A['role'])) return ['ok' => false, 'msg' => 'Это действие выполняет только Владелец или Бухгалтер.'];
    $L = vsagLinkPeek($tok); if (!$L) return ['ok' => false, 'msg' => 'Ссылка устарела или уже использована.'];
    if ($L['kind'] === 'cancel_reset' && $A['role'] !== 'owner') return ['ok' => false, 'msg' => 'Отменить смену пароля Владельца по этой ссылке может только Владелец (Бухгалтер — кнопкой в «Мой кабинет»).'];
    $st = vsdDb()->prepare('UPDATE vs_sec_links SET used_at = UTC_TIMESTAMP() WHERE link_h = ? AND used_at IS NULL'); $st->execute([$L['link_h']]);
    if ($st->rowCount() !== 1) return ['ok' => false, 'msg' => 'Ссылка уже использована.'];
    if ($L['kind'] === 'lock_all') { $r = vsagKickAll($A, true); return ['ok' => true, 'msg' => 'Готово: администраторы выгнаны (' . $r['closed'] . '), вход администраторов закрыт. Открыть снова — «Безопасность входа».']; }
    $r = vsagOwnerResetCancel($A, 'Владелец по ссылке из письма');
    return ['ok' => true, 'msg' => $r['cancelled'] ? 'Смена пароля отменена. Ваш пароль прежний.' : 'Запроса уже нет — пароль не менялся или уже изменён.'];
}

/* ================= 7. «ПОЛОЖЕНИЕ О ДОСТУПЕ К АДМИНКЕ» — галочка при первом входе ================= */
function vsagAcked(int $id): bool { static $c = []; return $c[$id] ??= (bool)vsdOne('SELECT 1 FROM vs_sec_ack WHERE admin_id = :a AND version = :v', ['a' => $id, 'v' => VSAG_ACK_VER]); }
function vsagAck(array $A): array {
    vsdDb()->prepare('INSERT IGNORE INTO vs_sec_ack (admin_id, version, at, ip, device) VALUES (?, ?, UTC_TIMESTAMP(), ?, ?)')->execute([$A['id'], VSAG_ACK_VER, (string)($_SERVER['REMOTE_ADDR'] ?? ''), vsdUaShort()]);
    vsdOA($A, 'security', 'change', 'Ознакомлен(а) с «Положением о доступе к админке» (' . VSAG_ACK_VER . ')', null, null, true);
    return ['ok' => true];
}
function vsagPolicyText(): string {
    $f = __DIR__ . '/sec59_policy.txt';
    return is_file($f) ? (string)file_get_contents($f) : 'Положение о доступе к админке ВикСейл: журнал действий, IP-адрес и местоположение по IP, устройство и браузер сотрудника записываются для защиты денег и персональных данных клиентов.';
}

/* ================= 8. БОТ «ГДЕ НАХОДИТСЯ» — офлайн-геолокация по IP (без внешних запросов) ================= */
/** Папка баз: VS_GEO_DIR или ../private/geo (ВНЕ сайта): dbip-city-lite.mmdb, dbip-asn-lite.mmdb (или GeoLite2-City.mmdb, GeoLite2-ASN.mmdb), tor-exit.txt. */
function vsagGeoDir(): string { return rtrim((string)(getenv('VS_GEO_DIR') ?: dirname((string)$_SERVER['DOCUMENT_ROOT']) . '/private/geo'), '/'); }
function vsagMmdb(string $kind): ?object {
    static $r = [];
    if (array_key_exists($kind, $r)) return $r[$kind];
    $r[$kind] = null;
    if (!class_exists('MaxMind\\Db\\Reader')) { $auto = vsagGeoDir() . '/reader/autoload.php'; if (is_file($auto)) require_once $auto; }   // читатель MaxMind-DB (Apache-2.0), протокол раздел 9
    if (!class_exists('MaxMind\\Db\\Reader')) return null;
    foreach ($kind === 'city' ? ['dbip-city-lite.mmdb', 'GeoLite2-City.mmdb'] : ['dbip-asn-lite.mmdb', 'GeoLite2-ASN.mmdb'] as $f) {
        $p = vsagGeoDir() . '/' . $f;
        if (is_file($p)) { try { $cls = 'MaxMind\\Db\\Reader'; $r[$kind] = new $cls($p); break; } catch (Throwable $e) { error_log('sec59 geo db: ' . get_class($e)); } }
    }
    return $r[$kind];
}
/** Где IP: страна (код, название по-русски, если есть в базе), регион, город, номер сети и провайдер; признаки Tor и VPN/хостинга. */
function vsagGeoLookup(string $ip): array {
    $g = ['ip' => $ip, 'country' => null, 'country_t' => null, 'region' => null, 'city' => null, 'asn' => null, 'provider' => null, 'tor' => false, 'vpn' => false];
    if (!filter_var($ip, FILTER_VALIDATE_IP)) return $g;
    if (!filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE)) { $g['country_t'] = 'локальная сеть'; return $g; }
    try {
        $c = vsagMmdb('city'); $d = $c ? $c->get($ip) : null;
        if (is_array($d)) {
            $nm = fn($x) => is_array($x['names'] ?? null) ? (string)($x['names']['ru'] ?? $x['names']['en'] ?? '') : '';
            $g['country'] = isset($d['country']['iso_code']) ? substr((string)$d['country']['iso_code'], 0, 2) : null;
            $g['country_t'] = $nm($d['country'] ?? []) ?: null; $g['region'] = $nm(($d['subdivisions'] ?? [])[0] ?? []) ?: null; $g['city'] = $nm($d['city'] ?? []) ?: null;
        }
        $a = vsagMmdb('asn'); $e = $a ? $a->get($ip) : null;
        if (is_array($e)) { $g['asn'] = isset($e['autonomous_system_number']) ? (int)$e['autonomous_system_number'] : null; $g['provider'] = isset($e['autonomous_system_organization']) ? mb_substr((string)$e['autonomous_system_organization'], 0, 120) : null; }
    } catch (Throwable $e2) { error_log('sec59 geo: ' . get_class($e2)); }
    $tor = vsagGeoDir() . '/tor-exit.txt';
    if (is_file($tor) && filesize($tor) < 5000000) { $list = @file($tor, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) ?: []; $g['tor'] = in_array($ip, $list, true); }
    $g['vpn'] = $g['provider'] !== null && (bool)preg_match('/\b(vpn|proxy|hosting|host|datacenter|data center|cloud|server|vps|colo)\b/i', (string)$g['provider']);
    return $g;
}
function vsagGeoText(array $g): string {
    $t = array_filter([(string)($g['country_t'] ?? ''), (string)($g['region'] ?? ''), (string)($g['city'] ?? '')], fn($x) => $x !== '' && $x !== null);
    $s = $t ? implode(', ', array_unique($t)) : 'место неизвестно';
    if (!empty($g['provider'])) $s .= ' · ' . $g['provider'];
    $f = (string)($g['flags'] ?? ''); if (str_contains($f, 'tor')) $s .= ' · Tor'; elseif (str_contains($f, 'vpn')) $s .= ' · похоже на VPN/хостинг';
    return $s;
}
function vsagFp(): string { return substr(hash_hmac('sha256', vsagDevTok() . '|' . (string)($_SERVER['HTTP_USER_AGENT'] ?? ''), vsagKey() . '|fp'), 0, 16); }
/** Записать «где находится» и поднять тревогу (колокольчик обоим, БЕЗ писем): новая страна, Tor, VPN/хостинг. */
function vsagGeo(array $A, string $why): ?array {
    try {
        $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');                                                // АДАПТЕР: за прокси хостинга — доверенный заголовок (как vsdIpMask)
        $g = vsagGeoLookup($ip); $flags = [];
        if ($g['tor']) $flags[] = 'tor'; if ($g['vpn']) $flags[] = 'vpn';
        if ($g['country'] && !vsdOne('SELECT 1 FROM vs_sec_geo WHERE admin_id = :a AND country = :c LIMIT 1', ['a' => $A['id'], 'c' => $g['country']]) && vsdOne('SELECT 1 FROM vs_sec_geo WHERE admin_id = :a LIMIT 1', ['a' => $A['id']])) $flags[] = 'new_country';
        $fp = vsagFp();
        if (!vsdOne('SELECT 1 FROM vs_sec_geo WHERE admin_id = :a AND fp = :f LIMIT 1', ['a' => $A['id'], 'f' => $fp]) && vsdOne('SELECT 1 FROM vs_sec_geo WHERE admin_id = :a LIMIT 1', ['a' => $A['id']])) $flags[] = 'new_device';
        vsdDb()->prepare('INSERT INTO vs_sec_geo (at, admin_id, role, sid_h, why, ip, country, country_t, region, city, asn, provider, device, fp, flags) VALUES (UTC_TIMESTAMP(), ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
            ->execute([$A['id'], $A['role'], vsagSidH(), $why, mb_substr($ip, 0, 45), $g['country'], $g['country_t'], $g['region'], $g['city'], $g['asn'], $g['provider'], vsdUaShort(), $fp, $flags ? implode(',', $flags) : null]);
        $_SESSION['vsag_geo'] = ['t' => time(), 'ip' => $ip];
        $alarm = array_intersect($flags, ['tor', 'vpn', 'new_country']);
        if ($alarm) {
            $what = in_array('tor', $alarm, true) ? 'через Tor' : (in_array('new_country', $alarm, true) ? 'из новой страны' : 'через VPN/хостинг');
            vsagNotify('suspicious', 'Вход в админку ' . $what, vsagWho($A) . ' · ' . vsagGeoText($g + ['flags' => implode(',', $flags)]), 'geo:' . $A['id'] . ':' . implode('', $alarm) . ':' . gmdate('YmdH'), 'bad', false);   // только колокольчик
        }
        $g['flags'] = implode(',', $flags);
        return $g;
    } catch (Throwable $e) { error_log('sec59 geo save: ' . get_class($e)); return null; }
}
function vsagGeoTick(array $A): void {
    $s = $_SESSION['vsag_geo'] ?? null; $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');
    $min = (int)vsagSet('sec_geo_min'); if ($min < 5) $min = 10;
    if (!is_array($s)) { vsagGeo($A, 'tick'); return; }
    if ((string)$s['ip'] !== $ip) { vsagGeo($A, 'ip_change'); return; }
    if ((int)$s['t'] < time() - $min * 60) vsagGeo($A, 'tick');
}
/** История «где входил» сотрудника (карточка сотрудника) — Владелец и Бухгалтер. */
function vsagGeoHist(array $A, int $adminId, int $page): array {
    vsagNeedChief($A);
    $page = max(1, min(1000, $page));
    $rows = vsdRows('SELECT g.*, a.name FROM vs_sec_geo g LEFT JOIN ' . VSDASH_ADMIN_TBL . ' a ON a.id = g.admin_id WHERE g.admin_id = :a ORDER BY g.id DESC LIMIT 50 OFFSET ' . (($page - 1) * 50), ['a' => $adminId]);
    $total = (int)vsdOne('SELECT COUNT(*) FROM vs_sec_geo WHERE admin_id = :a', ['a' => $adminId]);
    vsdOA($A, 'security', 'view', 'Карточка «Где находится» сотрудника #' . $adminId);
    return ['pages' => (int)ceil($total / 50), 'who' => $rows ? vsdShortName((string)$rows[0]['name']) : '', 'items' => array_map(fn($r) => ['at' => vsdMsk($r['at'], 'd.m.Y H:i'), 'why' => (string)$r['why'], 'ip' => (string)$r['ip'],
        'geo' => vsagGeoText($r), 'device' => (string)$r['device'], 'fp' => (string)$r['fp'], 'flags' => (string)($r['flags'] ?? '')], $rows)];
}

/* ================= 9. Журнал, уведомления, служебное ================= */
function vsagWho(array $A): string {
    $n = (string)(vsdOne('SELECT name FROM ' . VSDASH_ADMIN_TBL . ' WHERE id = :i', ['i' => (int)$A['id']]) ?? '');
    return vsdShortName($n) . ' (' . (VSDASH_ROLE_T[$A['role']] ?? $A['role']) . ' #' . (int)$A['id'] . ') · ' . vsdUaShort() . ' · ' . vsdIpMask() . ' · ' . vsdMsk(gmdate('Y-m-d H:i:s'), 'd.m.Y H:i') . ' МСК';
}
function vsagWhere(): string { return (function_exists('vsdUaShort') ? vsdUaShort() : '') . ' · ' . (function_exists('vsdIpMask') ? vsdIpMask() : '') . ' · ' . gmdate('d.m H:i') . ' UTC'; }
function vsagEvent(string $kind, ?int $adminId, ?int $userId, string $note): void {
    try {
        $p = vsagPath(); $pk = str_starts_with($p, '/admin2/api/') ? 'api-admin' : (str_starts_with($p, '/admin2/old') ? 'admin-old' : (str_starts_with($p, '/admin2') ? 'admin2' : 'other'));
        vsdDb()->prepare('INSERT INTO vs_sec_events (at, kind, admin_id, user_id, ip_mask, device, path_key, note) VALUES (UTC_TIMESTAMP(), ?, ?, ?, ?, ?, ?, ?)')
            ->execute([mb_substr($kind, 0, 24), $adminId, $userId, vsdIpMask(), vsdUaShort(), $pk, mb_substr($note, 0, 200)]);
    } catch (Throwable $e) { error_log('sec59 event: ' . get_class($e)); }
}
/** Колокольчик (53) Владельцу и Бухгалтеру; $mail — ещё и письмо обоим (не чаще одного на ключ в час). */
function vsagNotify(string $kind, string $title, string $text, string $ref, string $sev, bool $mail): void {
    try {
        require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';
        vsAdminNotify($kind, $title, '/admin2/?s=security', ['owner', 'accountant'], $text, $ref, $sev);
        if ($mail) { static $sent = []; if (isset($sent[$ref])) return; $sent[$ref] = 1;
            if (vsdOne("SELECT 1 FROM vs_sec_events WHERE kind = 'mail' AND note = :n AND at > UTC_TIMESTAMP() - INTERVAL 1 HOUR LIMIT 1", ['n' => mb_substr($ref, 0, 200)])) return;
            vsagEvent('mail', null, null, $ref);
            foreach ([vsdSet('email_owner'), vsagOwnerDuty(), vsdSet('email_accountant')] as $m) if (filter_var($m, FILTER_VALIDATE_EMAIL)) vsdMailSystem($m, 'ВикСейл — безопасность: ' . mb_substr($title, 0, 80), $title . "\n" . $text . "\n\nПодробности — админка → «Безопасность входа».");
        }
    } catch (Throwable $e) { error_log('sec59 notify: ' . get_class($e)); }
}
/** Вход Администратора в «Финансы» по пропуску — письмо ОБОИМ при каждом входе в категорию (vsdFinanceEnter, sec1710). */
function vsagFinEnterMail(array $A, string $key): void {
    $t = 'Администратор вошёл в «Финансы» по пропуску: ' . $key;
    vsagEvent('fin_in', $A['id'], null, $t);
    foreach ([vsdSet('email_owner'), vsagOwnerDuty(), vsdSet('email_accountant')] as $m) if (filter_var($m, FILTER_VALIDATE_EMAIL)) vsdMailSystem($m, 'ВикСейл: Администратор вошёл в «Финансы»', $t . "\n" . vsagWho($A) . "\n\nВсе его действия — в «Журнал финансовых действий». Отозвать пропуск — «Мой кабинет» → «Пропуска».");
}
/** Сводка для «Безопасность входа» и «Мой кабинет» (Владелец и Бухгалтер). */
function vsagState(array $A): array {
    vsagNeedChief($A);
    $admins = vsdRows("SELECT a.id, a.name, r.role FROM vs_admin_roles r JOIN " . VSDASH_ADMIN_TBL . " a ON a.id = r.admin_id WHERE r.role NOT IN ('owner','accountant')" . (VSAG_ACTIVE_COL !== '' ? ' AND COALESCE(a.' . VSAG_ACTIVE_COL . ', 1) = 1' : '') . ' ORDER BY a.name LIMIT 100');
    $passes = vsdRows('SELECT p.admin_id, p.sections, p.until_at, p.permanent, p.note, p.granted_role, a.name FROM vs_sec_passes p LEFT JOIN ' . VSDASH_ADMIN_TBL . ' a ON a.id = p.admin_id WHERE p.revoked_at IS NULL AND p.until_at > UTC_TIMESTAMP() ORDER BY p.until_at');
    $reset = vsdRows("SELECT id, apply_at, created_at FROM vs_sec_owner_reset WHERE status = 'wait' LIMIT 1");
    $ev = vsdRows("SELECT at, kind, note, ip_mask, device FROM vs_sec_events WHERE kind IN ('user_probe','no_pass','night','export_deny','pass_deny','lock_all','kick','kick_all','central','owner_reset','dev_code','idle','pass_fin','fin_in') ORDER BY id DESC LIMIT 30");
    $G = vsagPassableGroups(); $finKeys = array_keys($G['fin']);
    $sw = []; foreach (array_keys(VSAG_SWITCHES) as $k) $sw[$k] = vsagSet($k);
    $an = function_exists('vsdAnchor') ? vsdAnchor() : [];
    return ['level' => vsagLevelName(), 'setup' => !vsagStrict(), 'central_set' => vsagSet('sec_central_hash') !== '', 'lock' => vsagSet('sec_lock') === '1', 'role' => $A['role'], 'switches' => $sw,
        'my_channel' => vsagSet($A['role'] === 'owner' ? 'sec_ch_owner' : 'sec_ch_accountant'), 'my_phone' => (string)($an[$A['role'] . '_phone'] ?? '') !== '',
        'admins' => array_map(fn($r) => ['id' => (int)$r['id'], 'name' => vsdShortName((string)$r['name']), 'role' => vsdRoleNorm((string)$r['role']), 'role_t' => VSDASH_ROLE_T[vsdRoleNorm((string)$r['role'])] ?? $r['role']], $admins),
        'passable' => array_map(fn($k, $t) => ['key' => $k, 't' => $t], array_keys($G['main']), array_values($G['main'])),
        'passable_fin' => array_map(fn($k, $t) => ['key' => $k, 't' => $t], array_keys($G['fin']), array_values($G['fin'])), 'hours' => VSAG_PASS_HOURS,
        'passes' => array_map(function ($p) use ($finKeys) { $s = json_decode((string)$p['sections'], true) ?: [];
            return ['admin_id' => (int)$p['admin_id'], 'who' => vsdShortName((string)$p['name']), 'permanent' => (bool)$p['permanent'], 'until' => (int)$p['permanent'] ? 'до отзыва' : vsdMsk($p['until_at'], 'd.m H:i'),
                'left_sec' => (int)$p['permanent'] ? 0 : max(0, strtotime($p['until_at'] . ' UTC') - time()), 'sections' => vsagSectionTitles($s), 'fin' => (bool)array_intersect($s, $finKeys), 'note' => (string)($p['note'] ?? ''),
                'by' => $p['granted_role'] === 'owner' ? 'Владелец' : 'Бухгалтер']; }, $passes),
        'reset' => $reset ? ['apply_at' => vsdMsk($reset[0]['apply_at'], 'd.m.Y H:i'), 'left_sec' => max(0, strtotime($reset[0]['apply_at'] . ' UTC') - time())] : null,
        'sessions' => vsagSessions(), 'events' => array_map(fn($e) => ['at' => vsdMsk($e['at'], 'd.m H:i'), 'kind' => $e['kind'], 'note' => $e['note'], 'ip' => $e['ip_mask'], 'device' => $e['device']], $ev),
        'geo_db' => vsagMmdb('city') !== null];
}
/** «Мой кабинет»: мой журнал (журнал Владельца по мне + события безопасности), мои устройства. */
function vsagMine(array $A): array {
    vsagNeedChief($A);
    $log = vsdRows('SELECT at, section, action, target FROM vs_dash_owner_audit WHERE admin_id = :a ORDER BY id DESC LIMIT 100', ['a' => $A['id']]);
    $dev = vsdRows('SELECT dev_hash, device, code_at FROM vs_sec_trust WHERE admin_id = :a ORDER BY code_at DESC LIMIT 20', ['a' => $A['id']]);
    $cur = vsagDevTok() !== '' ? vsdDevHash(vsagDevTok()) : '';
    return ['log' => array_map(fn($r) => ['at' => vsdMsk($r['at'], 'd.m.Y H:i'), 'section' => (string)$r['section'], 'action' => (string)$r['action'], 'target' => (string)$r['target']], $log),
        'devices' => array_map(fn($d) => ['id' => substr((string)$d['dev_hash'], 0, 16), 'device' => (string)$d['device'], 'code_at' => vsdMsk($d['code_at'], 'd.m.Y H:i'), 'me' => $d['dev_hash'] === $cur], $dev),
        'geo' => vsagGeoHist($A, $A['id'], 1)['items']];
}
function vsagForgetDevice(array $A, string $id): array {
    vsagNeedChief($A); if (!preg_match('/^[a-f0-9]{16}$/', $id)) vslErr(422, 'BAD_ID');
    vsdDb()->prepare('DELETE FROM vs_sec_trust WHERE admin_id = ? AND dev_hash LIKE ?')->execute([$A['id'], $id . '%']);
    vsdOA($A, 'security', 'change', 'Устройство забыто — с него снова нужен код', null, null, true);
    return ['ok' => true];
}
/** Для любого сотрудника: свой пропуск (таймер), автовыход (и предупреждение за 1 мин), водяной знак, нужна ли галочка «Положения». */
function vsagMe(array $A): array {
    $L = vsagLevel(); $strict = vsagStrict(); $chief = vsagIsChief($A['role']);
    $p = !$chief && $strict && $L['pass'] ? vsagPassActive($A['id']) : null;
    $login = (string)(vsdOne('SELECT login FROM ' . VSDASH_ADMIN_TBL . ' WHERE id = :i', ['i' => $A['id']]) ?? ('#' . $A['id']));   // АДАПТЕР: колонка логина
    $secs = $p ? (json_decode((string)$p['sections'], true) ?: []) : [];
    return ['role' => $A['role'], 'strict' => $strict, 'idle_sec' => !$chief && $strict ? $L['idle'] : 0,
        'pass' => $p ? ['permanent' => (bool)$p['permanent'], 'until' => (int)$p['permanent'] ? 'до отзыва' : vsdMsk($p['until_at'], 'H:i'), 'left_sec' => (int)$p['permanent'] ? 0 : max(0, strtotime($p['until_at'] . ' UTC') - time()),
            'sections' => vsagSectionTitles($secs), 'note' => (string)($p['note'] ?? '')] : null,
        'wm' => !$chief && $strict && $L['wm'] ? $login . ' · ' . vsdMsk(gmdate('Y-m-d H:i:s'), 'd.m.Y H:i') : '',
        'ack' => $A['role'] === 'owner' || vsagAcked($A['id']), 'ack_ver' => VSAG_ACK_VER, 'policy' => $A['role'] === 'owner' || vsagAcked($A['id']) ? '' : vsagPolicyText()];
}
}
