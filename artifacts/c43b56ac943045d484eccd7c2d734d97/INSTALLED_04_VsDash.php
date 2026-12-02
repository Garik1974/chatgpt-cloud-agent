<?php
/**
 * ВикСейл — пакет 59 «НОВЫЙ, полностью модернизированный дашборд — панель управления ВикСейл Admin». Ядро (PHP 8, PDO).
 * Подключение: require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDash.php';
 * Чего здесь НЕТ (берём из пакетов, не дублируем): уведомления — VsAdminNotify (53); боты — реестр и API 56; словарь мата — 32; деньги/ВикКойны — учёт ТЗ v7.
 * Правила: только подготовленные запросы; ничего о других людях сверх нужного (152-ФЗ: имена маской, контакты скрыты); ошибки — в журнал сервера.
 */
declare(strict_types=1);

if (!function_exists('vsdDb')) {
require_once __DIR__ . '/config59.php';

function vsdDb(): PDO { return db(); }                                                     // АДАПТЕР: PDO сайта (как в 31/53/56)
function vsdFlag(string $k, $def = null) { return function_exists('feature') ? (feature('dash.' . $k) ?? $def) : $def; }   // АДАПТЕР: флаги ТЗ v7
function vsdOn(): bool { return filter_var(vsdFlag('enabled', false), FILTER_VALIDATE_BOOLEAN); }

/* ---------- 1. Время: «сегодня» по Москве в UTC ---------- */
function vsdDay(int $shift = 0): array {
    $tz = new DateTimeZone('Europe/Moscow');
    $d0 = (new DateTimeImmutable('today', $tz))->modify(($shift >= 0 ? '+' : '') . $shift . ' day');
    $u = new DateTimeZone('UTC');
    return ['d0' => $d0->setTimezone($u)->format('Y-m-d H:i:s'), 'd1' => $d0->modify('+1 day')->setTimezone($u)->format('Y-m-d H:i:s'), 'day' => $d0->format('Y-m-d')];
}
function vsdMsk(?string $utc, string $fmt = 'd.m.Y H:i'): string {
    if (!$utc) return '—';
    try { return (new DateTimeImmutable($utc, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'))->format($fmt); } catch (Throwable $e) { return '—'; }
}

/* ---------- 2. Безопасные запросы-адаптеры: таблицы нет → null, сайт не падает ---------- */
function vsdBind(string $sql, array $extra = []): array {
    $p = [];
    foreach (array_merge(vsdDay(), $extra) as $k => $v) if (str_contains($sql, ':' . $k)) $p[$k] = $v;
    return $p;
}
function vsdOne(string $sql, array $extra = [], ?bool &$ok = null) {
    $ok = false;
    try {
        $st = vsdDb()->prepare($sql);
        if (!$st || !$st->execute(vsdBind($sql, $extra))) throw new RuntimeException('Query unavailable');
        $v = $st->fetchColumn(); $ok = true; return $v === false ? null : $v;
    }
    catch (Throwable $e) { error_log('dash59 one: ' . get_class($e) . ' ' . substr(md5($sql), 0, 8)); return null; }
}
function vsdRows(string $sql, array $extra = [], ?bool &$ok = null): array {
    $ok = false;
    try {
        $st = vsdDb()->prepare($sql);
        if (!$st || !$st->execute(vsdBind($sql, $extra))) throw new RuntimeException('Query unavailable');
        $rows = $st->fetchAll(PDO::FETCH_ASSOC); $ok = true; return $rows;
    }
    catch (Throwable $e) { error_log('dash59 rows: ' . get_class($e) . ' ' . substr(md5($sql), 0, 8)); return []; }
}
function vsdCache(string $k, int $ttl, callable $fn) {
    try {
        $st = vsdDb()->prepare('SELECT v, at FROM vs_dash_cache WHERE k = ?'); $st->execute([$k]); $r = $st->fetch(PDO::FETCH_ASSOC);
        if ($r && (int)$r['at'] > time() - $ttl) { $j = json_decode((string)$r['v'], true); if (is_array($j)) return $j; }
    } catch (Throwable $e) { /* нет таблицы — считаем без кэша */ }
    $v = $fn();
    try { vsdDb()->prepare('INSERT INTO vs_dash_cache (k, v, at) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE v = VALUES(v), at = VALUES(at)')->execute([$k, json_encode($v, JSON_UNESCAPED_UNICODE), time()]); } catch (Throwable $e) { /* без кэша */ }
    return $v;
}

/* ---------- 3. Сотрудник, роль, права, журнал ---------- */
function vsdRoleNorm(string $r): string { return $r === 'moder' ? 'moderator' : $r; }               // 53 пишет 'moder', 00/31/55 — 'moderator'
function vsdAdmin(): array {
    $adm = function_exists('currentAdmin') ? currentAdmin() : null;                                // АДАПТЕР: как в 41/53/56
    if (!is_array($adm) || empty($adm['id'])) vslErr(401, 'AUTH');
    $st = vsdDb()->prepare('SELECT role FROM vs_admin_roles WHERE admin_id = ?'); $st->execute([(int)$adm['id']]);
    $role = vsdRoleNorm((string)($st->fetchColumn() ?: ''));
    if (!function_exists('vsOwnerRole') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php';   /* АУДИТ 19-10 — исправлено (решение Игоря): Владелец и Бухгалтер — только по конфигу установки (ядро lib/VsOwnerCfg.php); «первый администратор = Владелец» убрано */ $role = function_exists('vsOwnerRole') ? vsOwnerRole($adm, $role) : (in_array($role, ['owner', 'accountant'], true) ? '' : $role);
    if (function_exists('vsdAnchor') && ($an = vsdAnchor())) {                                       // якорь 60: Владелец/Бухгалтер — только id из защищённого файла
        $id = (int)$adm['id'];
        if (in_array($id, array_map('intval', (array)($an['owner_admin_ids'] ?? [])), true)) $role = 'owner';
        elseif (in_array($id, array_map('intval', (array)($an['accountant_admin_ids'] ?? [])), true)) $role = 'accountant';
        elseif (in_array($role, ['owner', 'accountant'], true) && (!empty($an['owner_admin_ids']) || !empty($an['accountant_admin_ids']))) $role = 'admin';   // запись в базе без файла роль не даёт
    }
    if (!isset(VSDASH_ROLE_T[$role])) vslErr(403, 'FORBIDDEN');
    if (empty($adm['twofa_ok']) && ($role === 'owner' || filter_var(vsdFlag('twofa_all', true), FILTER_VALIDATE_BOOLEAN))) vslErr(403, 'TWOFA', 'Нужен второй шаг входа');
    $out = ['id' => (int)$adm['id'], 'role' => $role, 'name' => (string)($adm['name'] ?? '')];
    if (!function_exists('vsagCheck') && is_file(__DIR__ . '/VsAdminGuard.php')) require_once __DIR__ . '/VsAdminGuard.php';   // sec1710: безопасность админки
    if (function_exists('vsagCheck')) vsagCheck($out);                                                // сеанс жив, не выгнан, пропуск, автовыход, запрет выгрузок
    if ($role === 'owner') $out = vsdViewAs($out);                                                    // 17.10: Владелец смотрит глазами роли — только просмотр
    return $out;
}
function vsdCan(array $A, string $what): bool { return $A['role'] === 'owner' || in_array($A['role'], VSDASH_CAN[$what] ?? [], true) || vsdSetupAdminOk($A['role'], $what); }   // + наладка (17.10)
function vsdNeed(array $A, string $what): void { if (!vsdCan($A, $what)) vslErr(403, 'FORBIDDEN', 'Недостаточно прав'); }
/** НАЛАДКА (17.10): Администратор — везде, кроме VSDASH_SETUP_ADMIN_DENY (кабинет Владельца, журналы/архивы, пароли и роли). Только пока setup_mode = 1.
 *  Включает/выключает наладку ТОЛЬКО Владелец (vsdSetSave + раздел access — owner_only). Используют vsdCan, vsdMenu и *Can модулей. */
function vsdSetupAdminOk(string $role, string $key): bool {
    if ($role !== 'admin' || in_array($key, VSDASH_SETUP_ADMIN_DENY, true)) return false;
    return function_exists('vsdSet') && vsdSet('setup_mode') === '1';
}
/** Можно ли сотруднику открыть пункт меню $key — та же проверка, что у меню (для страниц пакетов 38/41/49/53/57: вместо своей проверки роли). */
function vsdMenuAllowed(array $A, string $key): bool {
    // 2026-11-18: проверяем по СЫРОМУ меню — 'nomenu' скрывает пункт из навигации, но не запрещает прямую ссылку
    foreach (vsdMenuRaw($A['role'])['groups'] as $g) foreach ($g['items'] as $it) if (($it['key'] ?? '') === $key) return true;
    return false;
}
/* ---------- «Посмотреть админку глазами роли» (17.10, ТОЛЬКО Владелец; Игорь: «это должно быть только у меня, ни у кого больше») ----------
   Владелец выбирает роль → на 30 минут (VSDASH_VIEWAS_TTL) сервер отдаёт меню и данные как этой роли. ТОЛЬКО ПРОСМОТР: любой POST/PUT/DELETE
   и любые выгрузки/печать/письма → 403 VIEW_ONLY. Начало и конец — в журнал Владельца (всегда, даже если журнал выключен). Выйти — кнопка в полосе сверху. */
function vsdViewAs(array $A): array {
    $v = $_SESSION['vsd_viewas'] ?? null;
    if (!is_array($v)) return $A;
    $r = (string)($v['role'] ?? '');
    if ($r === 'owner' || !array_key_exists($r, VSDASH_ROLE_T) || (int)($v['by'] ?? 0) !== (int)$A['id'] || time() - (int)($v['at'] ?? 0) > VSDASH_VIEWAS_TTL) { unset($_SESSION['vsd_viewas']); return $A; }
    $A['real_role'] = 'owner'; $A['view_as'] = $r; $A['role'] = $r;
    $m = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? 'GET')); $act = (string)($_GET['action'] ?? '');
    if (!defined('VSDASH_VIEWAS_CTL') && (($m !== 'GET' && $m !== 'HEAD') || preg_match('/csv|export|download|print|pdf|mail|send|xls|reveal/i', $act))) {
        vslErr(403, 'VIEW_ONLY', 'Вы смотрите админку глазами роли — действия и выгрузки отключены. Вернуться к себе — кнопка в полосе сверху.');
    }
    return $A;
}
function vsdViewAsStart(array $A, string $role): void {
    if (($A['real_role'] ?? $A['role']) !== 'owner') vslErr(404, 'NOT_FOUND');                     // только Владелец — другим ролям функции нет вовсе
    if ($role === 'owner' || !array_key_exists($role, VSDASH_ROLE_T)) vslErr(422, 'BAD_ROLE', 'Выберите роль');
    $_SESSION['vsd_viewas'] = ['role' => $role, 'by' => (int)$A['id'], 'at' => time()];
    if (function_exists('vsdOA')) vsdOA(['role' => 'owner'] + $A, 'view_as', 'view', 'Просмотр админки глазами роли «' . VSDASH_ROLE_T[$role] . '» — начат', null, null, true);
    vsdLog(['role' => 'owner'] + $A, 'view_as_start', $role);
}
function vsdViewAsStop(array $A): void {
    if (($A['real_role'] ?? $A['role']) !== 'owner') vslErr(404, 'NOT_FOUND');
    $r = (string)(($_SESSION['vsd_viewas'] ?? [])['role'] ?? ''); unset($_SESSION['vsd_viewas']);
    if ($r !== '' && function_exists('vsdOA')) vsdOA(['role' => 'owner'] + $A, 'view_as', 'view', 'Просмотр админки глазами роли «' . (VSDASH_ROLE_T[$r] ?? $r) . '» — закончен', null, null, true);
}
function vsdIpHash(): string {
    $bin = @inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '')) ?: "\0";
    $bin = strlen($bin) === 16 ? substr($bin, 0, 8) : substr($bin, 0, 3);                         // сеть /64 или /24
    return substr(hash_hmac('sha256', $bin, vsdSalt()), 0, 16);
}
function vsdSalt(): string {                                                                        // суточная соль: ключ сайта + дата (АДАПТЕР: секрет из окружения)
    $k = (string)(getenv('VS_DASH_SALT') ?: (getenv('APP_KEY') ?: ''));
    if ($k === '') $k = hash('sha256', __FILE__ . php_uname('n'));
    return hash('sha256', $k . '|' . gmdate('Ymd'));
}
function vsdLog(array $A, string $action, string $target = '', array $meta = []): void {
    try {
        vsdDb()->prepare('INSERT INTO vs_dash_log (admin_id, role, action, target, meta_json, ip_h, created_at) VALUES (?, ?, ?, ?, ?, UNHEX(?), UTC_TIMESTAMP())')
            ->execute([$A['id'], $A['role'], mb_substr($action, 0, 48), mb_substr($target, 0, 160), $meta ? json_encode($meta, JSON_UNESCAPED_UNICODE) : null, vsdIpHash()]);
    } catch (Throwable $e) { error_log('dash59 log: ' . get_class($e)); }
}
/** Повторный ввод пароля (смена ролей, «Сверить сейчас» не требует). АДАПТЕР: таблица админов, как в пакете 56. */
function vsdPassword(array $A, $pass): void {
    vslRate('dash_pwd', $A['id'], 5, 900);
    if (!is_string($pass) || $pass === '' || strlen($pass) > 200) vslErr(403, 'PASSWORD', 'Введите пароль');
    $st = vsdDb()->prepare('SELECT password_hash FROM ' . VSDASH_ADMIN_TBL . ' WHERE id = ?'); $st->execute([$A['id']]);
    if (!password_verify($pass, (string)$st->fetchColumn())) { vsdLog($A, 'password_fail'); vslErr(403, 'PASSWORD', 'Пароль не подошёл'); }
}

/* ---------- 4. Меню (единый список menu59.json), фильтр по роли ---------- */
/**
 * 2026-11-18: разделено на «сырое» и «видимое» меню.
 *   vsdMenuRaw() — все пункты роли БЕЗ учёта 'nomenu' (для vsdMenuAllowed: прямая ссылка работает).
 *   vsdMenu()    — только видимые в навигации (пункты с 'nomenu': true не показываются).
 * Раньше 'nomenu' просто передавалось в JSON, но никто его не обрабатывал — скрытые пункты
 * висели в меню и вели на нереализованные экраны (503 SCREEN_PENDING).
 */
function vsdMenuRaw(string $role): array {
    static $M = null;
    if ($M === null) { $M = json_decode((string)file_get_contents(__DIR__ . '/menu59.json'), true) ?: ['groups' => []]; }
    $out = [];
    $A0 = ['id' => function_exists('currentAdmin') ? (int)((currentAdmin() ?: [])['id'] ?? 0) : 0, 'role' => $role];
    foreach ($M['groups'] as $g) {
        if (($g['scope'] ?? '') === 'finance' && !(function_exists('vsdFinanceAllowed') ? vsdFinanceAllowed($A0) : in_array($role, ['owner', 'accountant'], true))) continue;
        $items = array_values(array_filter($g['items'], fn($it) => empty($it['owner_only']) ? ($role === 'owner' || in_array('all', $it['roles'], true) || in_array($role, $it['roles'], true) || vsdSetupAdminOk($role, (string)$it['key'])) : $role === 'owner'));
        if ($items) {
            $group = ['key' => $g['key'], 't' => $g['t'], 'items' => array_map(fn($it) => array_intersect_key($it, array_flip(['key', 't', 'ic', 'url', 'roles', 'pack', 'demo', 'nomenu', 'watch', 'old'])), $items)];
            if (($g['scope'] ?? '') === 'finance') $group['scope'] = 'finance';
            $out[] = $group;
        }
    }
    return ['groups' => $out];
}

function vsdMenu(string $role): array {
    $raw = vsdMenuRaw($role);
    $out = [];
    foreach ($raw['groups'] as $g) {
        $items = array_values(array_filter($g['items'], fn($it) => empty($it['nomenu'])));
        if ($items) {
            $group = ['key' => $g['key'], 't' => $g['t'], 'items' => $items];
            if (($g['scope'] ?? '') === 'finance') $group['scope'] = 'finance';
            $out[] = $group;
        }
    }
    return ['groups' => $out];
}

/* ---------- 5. Красные счётчики у КАЖДОГО пункта: колокольчик (53) по адресу + сломанные боты пакета (56) + очередь раздела ---------- */
function vsdBadges(array $A): array {
    return vsdCache('badges:' . $A['role'] . ':' . $A['id'], 20, function () use ($A) {
        $menu = vsdMenu($A['role']); $items = [];
        $roleN = $A['role'] === 'moderator' ? 'moder' : $A['role'];
        $notes = vsdRows("SELECT n.link FROM vs_admin_notify n LEFT JOIN vs_admin_notify_read r ON r.notify_id = n.id AND r.admin_id = :aid
                          WHERE r.admin_id IS NULL AND JSON_CONTAINS(n.roles_json, JSON_QUOTE(:role)) AND n.created_at > UTC_TIMESTAMP() - INTERVAL 180 DAY", ['aid' => $A['id'], 'role' => $roleN]);
        $broken = [];
        foreach (vsdRows("SELECT b.package FROM vs_bots b WHERE b.enabled = 1 AND (b.fails_in_row > 0 OR EXISTS (SELECT 1 FROM vs_bot_errors e WHERE e.bot_id = b.id AND e.last_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR))") as $b) $broken[(string)$b['package']] = ($broken[(string)$b['package']] ?? 0) + 1;
        $packKey = ['31' => 'acc', '32' => 'automod', '33' => 'chat_archive', '34' => 'vip', '37' => 'catalog', '38' => 'help', '40' => 'sociallink', '41' => 'admanager', '43' => 'video', '45' => 'games',
                    '46' => 'prices', '47' => 'refguard', '49' => 'mailings', '50' => 'coins', '52' => 'business', '53' => 'adnative', '55' => 'shop_home', '56' => 'bots_main', '57' => 'social', '59' => 'today', 'live' => 'mod_overview', '00' => 'pages', '02' => 'prices', '08' => 'messages', '29' => 'ads'];
        $all = [];
        foreach ($menu['groups'] as $g) foreach ($g['items'] as $it) $all[$it['key']] = $it;
        foreach ($all as $k => $it) {
            $n = 0; $base = strtok((string)$it['url'], '?');
            foreach ($notes as $nt) if ($base !== '/admin2/' && str_starts_with((string)$nt['link'], $base)) $n++;
            if (isset(VSDASH_BADGE_SQL[$k])) $n += (int)vsdOne(VSDASH_BADGE_SQL[$k]);
            $items[$k] = $n;
        }
        foreach ($broken as $p => $c) { $k = $packKey[$p] ?? 'bots_main'; if (isset($items[$k])) $items[$k] += $c; }
        $bb = array_sum($broken); if (isset($items['bots_all'])) $items['bots_all'] += $bb;
        $unread = count($notes); if (isset($items['notify'])) $items['notify'] = $unread;
        $problems = count(vsdProblems($A, $broken));
        if (isset($items['today'])) $items['today'] = $problems;
        return ['items' => $items, 'notify_unread' => $unread, 'problems' => $problems, 'at' => gmdate('c')];
    });
}
function vsdProblems(array $A, ?array $broken = null, ?bool &$ok = null): array {
    $p = [];
    foreach (vsdRows("SELECT b.title, b.package FROM vs_bots b WHERE b.enabled = 1 AND b.fails_in_row > 0 ORDER BY b.fails_in_row DESC LIMIT 5", [], $botsOk) as $b)
        $p[] = ['sev' => 'broken', 'title' => 'Бот требует внимания: ' . $b['title'], 'text' => 'Последний запуск требует внимания — откройте журнал проверки', 's' => 'bots_all'];
    $roleN = $A['role'] === 'moderator' ? 'moder' : $A['role'];
    foreach (vsdRows("SELECT n.title, n.text, n.link, n.severity FROM vs_admin_notify n LEFT JOIN vs_admin_notify_read r ON r.notify_id = n.id AND r.admin_id = :aid
                      WHERE r.admin_id IS NULL AND n.severity IN ('bad','warn') AND JSON_CONTAINS(n.roles_json, JSON_QUOTE(:role)) ORDER BY n.id DESC LIMIT 8", ['aid' => $A['id'], 'role' => $roleN], $notesOk) as $n)
        $p[] = ['sev' => $n['severity'], 'title' => (string)$n['title'], 'text' => (string)$n['text'], 'link' => (string)$n['link']];
    foreach (vsdSuspicious(6, $susOk) as $s) if (($s['kind'] ?? '') === 'net') { $p[] = ['sev' => 'bad', 'title' => $s['n'] . ' объявлений с одной сети сегодня', 'text' => 'Сеть ' . $s['net'] . ' · аккаунтов: ' . $s['accounts'], 's' => 'ads']; break; }
    $ok = $botsOk && $notesOk && $susOk;
    return $p;
}

/* ---------- 6. «Сегодня» — живые цифры (кэш 15 с, опрос страницы раз в 20 с) ---------- */
function vsdTouch(int $userId = 0): void {                                     // вызывать на КАЖДОЙ странице сайта (patch/EDITS, правка 3). Пишет не чаще раза в 60 с на сессию.
    try {
        if (session_status() !== PHP_SESSION_ACTIVE) return;
        $ua = (string)($_SERVER['HTTP_USER_AGENT'] ?? '');
        if ($ua === '' || preg_match('~bot|crawl|spider|slurp|headless|curl|wget|python|monitor|preview~i', $ua)) return;
        $now = time(); $day = vsdDay()['day']; $identity = $day . ':' . max(0, $userId);
        if (($_SESSION['vsd_t'] ?? 0) > $now - 60 && ($_SESSION['vsd_t_identity'] ?? '') === $identity) return;
        $sh = substr(hash_hmac('sha256', session_id(), vsdSalt(), true), 0, 16);
        $st = vsdDb()->prepare('INSERT INTO vs_dash_online (sh, is_user, last_seen) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE is_user = VALUES(is_user), last_seen = VALUES(last_seen)');
        if (!$st || !$st->execute([$sh, $userId > 0 ? 1 : 0, $now])) throw new RuntimeException('Online write unavailable');
        if ($userId > 0) {
            $st = vsdDb()->prepare('INSERT IGNORE INTO vs_dash_seen_day (day, user_id) VALUES (?, ?)');
            if (!$st || !$st->execute([$day, $userId])) throw new RuntimeException('Seen-day write unavailable');
        }
        // Отметка только после успешной записи; смена пользователя/суток не ждёт минуту.
        $_SESSION['vsd_t'] = $now; $_SESSION['vsd_t_identity'] = $identity;
    } catch (Throwable $e) { error_log('dash59 touch: ' . get_class($e)); }
}
function vsdAdSource(int $adId, int $userId): void {                         // хук ПОСЛЕ сохранения нового объявления (patch/EDITS, правка 2)
    try {
        $bin = @inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '')) ?: "\0";
        $bin = strlen($bin) === 16 ? substr($bin, 0, 8) : substr($bin, 0, 3);
        $h = substr(hash_hmac('sha256', $bin, vsdSalt(), true), 0, 8);
        vsdDb()->prepare('INSERT IGNORE INTO vs_dash_ad_src (ad_id, user_id, net_h, created_at) VALUES (?, ?, ?, UTC_TIMESTAMP())')->execute([$adId, $userId, $h]);
    } catch (Throwable $e) { error_log('dash59 adsrc: ' . get_class($e)); }
}
function vsdSuspicious(int $min = 5, ?bool &$ok = null): array {
    $out = [];
    foreach (vsdRows('SELECT user_id, COUNT(*) n FROM vs_dash_ad_src WHERE created_at >= :d0 GROUP BY user_id HAVING n >= :m ORDER BY n DESC LIMIT 5', ['m' => $min], $usersOk) as $r)
        $out[] = ['kind' => 'uid', 'uid' => (int)$r['user_id'], 'n' => (int)$r['n'], 'name' => vsdNameMask((int)$r['user_id'])];
    foreach (vsdRows('SELECT HEX(net_h) h, COUNT(*) n, COUNT(DISTINCT user_id) a FROM vs_dash_ad_src WHERE created_at >= :d0 GROUP BY net_h HAVING n >= :m ORDER BY n DESC LIMIT 5', ['m' => $min], $netsOk) as $r)
        $out[] = ['kind' => 'net', 'net' => strtolower(substr((string)$r['h'], 0, 4)) . '…', 'n' => (int)$r['n'], 'accounts' => (int)$r['a']];
    $ok = $usersOk && $netsOk;
    return $out;
}
function vsdNameMask(int $uid): string {                                     // «Анна П.» — без фамилии целиком, без контактов
    $n = (string)(vsdOne('SELECT name FROM ' . VSDASH_T_USERS . ' WHERE id = :uid', ['uid' => $uid]) ?? '');
    $p = preg_split('/\s+/u', trim($n)) ?: [];
    return $p && $p[0] !== '' ? mb_substr($p[0], 0, 30) . (isset($p[1]) ? ' ' . mb_substr($p[1], 0, 1) . '.' : '') : 'ID ' . $uid;
}
function vsdHost(string $url): string { $h = (string)parse_url($url, PHP_URL_HOST); return $h !== '' ? mb_substr(preg_replace('/^www\./', '', $h), 0, 80) : '—'; }
/** Полный рекламный отчёт: все кампании за выбранные московские сутки, без ограничения Today top20. */
function vsdAdClicks(int $period = 1): array {
    $period = in_array($period, [7, 30], true) ? $period : 1;
    $rows = []; $days = [];
    for ($i = 0; $i < $period; $i++) {
        $day = vsdDay(-$i)['day'];
        $bad = vsdOne(VSDASH_SQL['clicks_bad'], ['day' => $day], $badOk);
        if (!$badOk || $bad === null) vslErr(503, 'STATS_UNAVAILABLE', 'Статистика рекламы временно недоступна');
        $days[$i] = ['day' => vsdMsk($day . ' 12:00:00', 'd.m.Y'), 'views' => 0, 'clicks' => 0, 'bad' => (int)$bad];
        foreach (['clicks_native_report' => 'нативная карточка', 'clicks_banner_report' => 'баннер'] as $query => $kind) {
            $campaigns = vsdRows(VSDASH_SQL[$query], ['day' => $day], $sourceOk);
            if (!$sourceOk) vslErr(503, 'STATS_UNAVAILABLE', 'Статистика рекламы временно недоступна');
            foreach ($campaigns as $r) {
                $key = $query . ':' . (int)$r['id'];
                $rows[$key] = $rows[$key] ?? ['name' => mb_substr((string)$r['name'], 0, 80), 'kind' => $kind,
                    'kind_key' => $query === 'clicks_native_report' ? 'native' : 'banner',
                    'dest' => vsdHost((string)$r['url']), 'views' => 0, 'clicks' => 0, 'state' => 'on'];
                $rows[$key]['views'] += (int)$r['views']; $rows[$key]['clicks'] += (int)$r['clicks'];
                $days[$i]['views'] += (int)$r['views']; $days[$i]['clicks'] += (int)$r['clicks'];
            }
        }
    }
    $campaigns = array_values($rows);
    usort($campaigns, static fn($a, $b) => $b['clicks'] <=> $a['clicks'] ?: strcmp($a['name'], $b['name']));
    $destinations = [];
    foreach ($campaigns as $c) $destinations[$c['dest']] = ($destinations[$c['dest']] ?? 0) + $c['clicks'];
    $views = array_sum(array_column($days, 'views')); $clicks = array_sum(array_column($days, 'clicks'));
    return ['total' => $clicks, 'bad' => array_sum(array_column($days, 'bad')), 'ctr' => $views ? round($clicks / $views * 100, 2) : 0,
        'by_campaign' => $campaigns,
        'by_dest' => array_map(static fn($host, $n) => ['host' => $host, 'clicks' => $n, 'ok' => true], array_keys($destinations), $destinations),
        'by_day' => $days];
}

/** Availability is distinct from an empty successful aggregate while the counter is disabled. */
function vsdAverageTime(string $day): array {
    $enabled = function_exists('feature') && feature('growth.stat') && feature('growth.stat_collect') && feature('growth.stat_time');
    if (!$enabled) return ['value' => null, 'ok' => false, 'note' => 'Сбор времени пока не подключён'];
    $rows = vsdRows(VSDASH_SQL['avg_time'], ['day' => $day], $ok);
    if (!$ok) return ['value' => null, 'ok' => false, 'note' => 'Статистика времени временно недоступна'];
    $row = $rows[0] ?? []; $seconds = (int)($row['sec'] ?? 0); $visitors = (int)($row['visitors'] ?? 0);
    if ($seconds < 0 || $visitors < 1) return ['value' => null, 'ok' => false, 'note' => 'Нет согласованной выборки посетителей с согласием на аналитику'];
    return ['value' => (int)round($seconds / $visitors), 'ok' => true, 'note' => 'по запросам с согласием на аналитику, задержка до 5 мин'];
}

function vsdToday(array $A): array {
    // Уведомления зависят от роли и сотрудника; старый общий кэш «today» здесь не используется.
    return vsdCache('today:v2:' . $A['role'] . ':' . (int)$A['id'], 15, function () use ($A) {
        $d = vsdDay(); $now = time(); $status = [];
        $count = function (string $key) use (&$status) {
            $v = vsdOne(VSDASH_SQL[$key], [], $ok);
            $status[$key] = $ok && $v !== null ? 'ok' : 'unavailable';
            return $status[$key] === 'ok' ? (int)$v : null;
        };
        $regToday = $count('reg_today'); $adsToday = $count('ads_today');
        $adsModer = $count('ads_moder'); $ordersToday = $count('orders_today');

        $on = vsdRows('SELECT is_user, COUNT(*) n FROM vs_dash_online WHERE last_seen > :t GROUP BY is_user', ['t' => $now - 300], $onlineOk);
        $g = 0; $u = 0; foreach ($on as $r) { if ((int)$r['is_user']) $u = (int)$r['n']; else $g = (int)$r['n']; }
        $status['online'] = $onlineOk ? 'ok' : 'unavailable';

        $byH = array_fill(0, 24, 0);
        foreach (vsdRows(VSDASH_SQL['ads_by_hour'], [], $hoursOk) as $r) $byH[max(0, min(23, (int)$r['h']))] = (int)$r['n'];
        $status['ads_by_hour'] = $hoursOk ? 'ok' : 'unavailable';

        $camp = []; $clicksTotal = 0; $clicksOk = true;
        foreach (['clicks_native', 'clicks_banner'] as $q) {
            $rows = vsdRows(VSDASH_SQL[$q], ['day' => $d['day']], $sourceOk);
            $clicksOk = $clicksOk && $sourceOk;
            // total_clicks считается до LIMIT: плитка включает все кампании, список — только первые.
            $clicksTotal += isset($rows[0]['total_clicks']) ? (int)$rows[0]['total_clicks'] : array_sum(array_column($rows, 'clicks'));
            foreach ($rows as $r) $camp[] = ['name' => mb_substr((string)$r['name'], 0, 80), 'dest' => vsdHost((string)$r['url']), 'clicks' => (int)$r['clicks']];
        }
        usort($camp, fn($a, $b) => $b['clicks'] <=> $a['clicks']);
        $status['clicks'] = $clicksOk ? 'ok' : 'unavailable';

        $time = vsdAverageTime($d['day']);
        $status['avg_time_sec'] = $time['ok'] ? 'ok' : 'unavailable';
        $usersOk = false;
        $usersIn = VSDASH_USERS_LOGIN !== '' ? vsdOne(VSDASH_SQL['users_in'], [], $usersOk) : null;
        if (!$usersOk || $usersIn === null) $usersIn = vsdOne('SELECT COUNT(*) FROM vs_dash_seen_day WHERE day = :day', ['day' => $d['day']], $usersOk);
        $status['users_in_today'] = $usersOk && $usersIn !== null ? 'ok' : 'unavailable';

        $sus = vsdSuspicious((int)vsdFlag('sus_min', 5), $susOk);
        $problems = vsdProblems($A, null, $problemsOk);
        $status['suspicious'] = $susOk ? 'ok' : 'unavailable';
        $status['problems'] = $problemsOk ? 'ok' : 'unavailable';
        return [
            'online' => ['total' => $onlineOk ? $g + $u : null, 'guests' => $onlineOk ? $g : null, 'users' => $onlineOk ? $u : null],
            'reg_today' => $regToday, 'users_in_today' => $status['users_in_today'] === 'ok' ? (int)$usersIn : null,
            'avg_time_sec' => $time['value'], 'avg_note' => $time['note'],
            'ads_today' => $adsToday, 'ads_moder' => $adsModer, 'ads_by_hour' => $hoursOk ? $byH : null,
            'sus_uid' => array_values(array_filter($sus, fn($s) => $s['kind'] === 'uid')), 'sus_ip' => array_values(array_filter($sus, fn($s) => $s['kind'] === 'net')),
            'clicks' => ['total' => $clicksOk ? $clicksTotal : null, 'top' => $clicksOk ? ($camp[0]['name'] ?? '') : '', 'by_campaign' => $clicksOk ? array_slice($camp, 0, 6) : []],
            'orders_today' => $ordersToday,                                    // ТОЛЬКО количество — денег на «Сегодня» нет (решение Игоря 17.10)
            'problems' => $problems, 'data_status' => $status,
        ];
    });
}

/* ---------- 7. Бухгалтер → Клиенты ---------- */
function vsdVsId(int $uid): string { return '#' . $uid; }                                  // АДАПТЕР: формат «ID ВикСейл» (в живой админке — #1000000345)
/** Хук регистрации (patch/EDITS, правка 1): одна строка ПОСЛЕ успешного создания пользователя. Повтор безопасен. Никогда не ломает регистрацию. */
function vsdClientAdd(int $uid, string $source = 'hook'): bool {
    try {
        if ($uid < 1) return false;
        $type = vsdOne(VSDASH_CLIENT_SQL['is_business'], ['uid' => $uid]) ? 'business' : 'private';
        $reg = vsdOne('SELECT ' . VSDASH_USERS_CREATED . ' FROM ' . VSDASH_T_USERS . ' WHERE id = :uid', ['uid' => $uid]);
        $st = vsdDb()->prepare('INSERT IGNORE INTO vs_acc_clients (user_id, vs_id, type, registered_at, source, created_at) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP())');
        $st->execute([$uid, vsdVsId($uid), $type, $reg ?: null, in_array($source, ['hook', 'sync', 'migration'], true) ? $source : 'hook']);
        return $st->rowCount() > 0;
    } catch (Throwable $e) { error_log('dash59 client add: ' . get_class($e)); return false; }
}
/** Сверка ботом (каждую минуту) и кнопкой «Сверить сейчас»: добавляет всех, кого нет, пачками по 500; обновляет тип (бизнес). */
function vsdClientsSync(int $limit = 5000): array {
    $added = 0; $U = VSDASH_T_USERS;
    $rows = vsdRows("SELECT u.id FROM $U u LEFT JOIN vs_acc_clients c ON c.user_id = u.id WHERE c.user_id IS NULL ORDER BY u.id LIMIT " . max(1, min(20000, $limit)));
    foreach ($rows as $r) if (vsdClientAdd((int)$r['id'], 'sync')) $added++;
    try { vsdDb()->exec("UPDATE vs_acc_clients c JOIN vs_biz_companies b ON b.company_id = c.user_id AND b.status = 'active' SET c.type = 'business', c.updated_at = UTC_TIMESTAMP() WHERE c.type <> 'business'"); } catch (Throwable $e) { /* нет пакета 52 */ }
    $users = (int)vsdOne("SELECT COUNT(*) FROM $U"); $clients = (int)vsdOne("SELECT COUNT(*) FROM vs_acc_clients c JOIN $U u ON u.id = c.user_id");
    $res = ['added' => $added, 'users' => $users, 'clients' => $clients, 'ok' => $users === $clients, 'at' => gmdate('Y-m-d H:i:s')];
    try { vsdDb()->prepare('INSERT INTO vs_dash_cache (k, v, at) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE v = VALUES(v), at = VALUES(at)')->execute(['clients_sync', json_encode($res), time()]); } catch (Throwable $e) { }
    return $res;
}
/** Freeze the Moscow reporting day and yesterday-to-the-same-time once per summary. */
function vsdFinWindow(?DateTimeImmutable $now = null): array {
    $utc = new DateTimeZone('UTC');
    $local = ($now ?? new DateTimeImmutable('now', $utc))->setTimezone(new DateTimeZone('Europe/Moscow'));
    $start = $local->setTime(0, 0, 0);
    return ['day' => $start->format('Y-m-d'), 'd0' => $start->setTimezone($utc)->format('Y-m-d H:i:s'),
        'd1' => $start->modify('+1 day')->setTimezone($utc)->format('Y-m-d H:i:s'),
        'y0' => $start->modify('-1 day')->setTimezone($utc)->format('Y-m-d H:i:s'),
        'y1' => $local->modify('-1 day')->setTimezone($utc)->format('Y-m-d H:i:s')];
}
/** Aggregates are exact non-negative integers; malformed/overflow values never become zero. */
function vsdFinUInt($value, bool $jsSafe = false): int {
    if (is_int($value) && $value >= 0) $text = (string)$value;
    elseif (is_string($value) && preg_match('/^(0|[1-9][0-9]*)$/D', $value)) $text = $value;
    else throw new RuntimeException('FIN_INTEGER');
    $max = $jsSafe ? '9007199254740991' : (string)PHP_INT_MAX;
    if (strlen($text) > strlen($max) || (strlen($text) === strlen($max) && strcmp($text, $max) > 0)) throw new RuntimeException('FIN_INTEGER_RANGE');
    return (int)$text;
}
/** Reuse Accounting31's per-payment fee calculation; missing rates/read errors stay unavailable. */
function vsdFinFees(array $window): array {
    try {
        if (!function_exists('vsAccFees')) require_once dirname(__DIR__, 2) . '/api/v7/_acc_lib.php';
        if (!function_exists('vsAccFees') || !function_exists('vsAccFeeTable')
            || !defined('VSACC_PAID_ST') || !in_array('done', VSACC_PAID_ST, true)) throw new RuntimeException('FIN_FEES_CONTRACT');
        $fees = vsAccFees(['a' => $window['d0'], 'b' => $window['d1']], 'all');
        if (!is_array($fees) || !array_key_exists(0, $fees) || !isset($fees[1]) || !is_bool($fees[1])) throw new RuntimeException('FIN_FEES_SHAPE');
        $kop = vsdFinUInt($fees[0], true);
        if ($fees[1] && !vsAccFeeTable()) return ['kop' => null, 'estimated' => true, 'status' => 'empty_table'];
        return ['kop' => $kop, 'estimated' => $fees[1], 'status' => 'ok'];
    } catch (Throwable $e) {
        error_log('dash59 fees: ' . get_class($e));
        return ['kop' => null, 'estimated' => null, 'status' => 'unavailable'];
    }
}
/** «Финансы → Сводка»: all monetary reads remain after the existing vsdFinanceEnter gate. */
function vsdFinSummary(): array {
    // Older cached renderers coerce null fees to zero; ask them to reload before any financial read.
    if (($_GET['summary_version'] ?? null) !== '2') vslErr(409, 'FIN_SUMMARY_REFRESH', 'Обновите страницу, чтобы загрузить финансовую сводку.');
    $window = vsdFinWindow();
    try {
        $rows = vsdRows(VSDASH_SQL['revenue'], $window, $ok);
        if (!$ok || count($rows) !== 1 || !isset($rows[0]['s'], $rows[0]['n'])) throw new RuntimeException('FIN_REVENUE');
        $revenue = vsdFinUInt($rows[0]['s'], true); $orders = vsdFinUInt($rows[0]['n'], true);
        $totals = [];
        foreach (['revenue_y', 'refunds_today', 'ads_revenue_today', 'payouts_today', 'coins_spent_today'] as $key) {
            $value = vsdOne(VSDASH_SQL[$key], $window, $ok);
            if (!$ok) throw new RuntimeException('FIN_TOTAL');
            $totals[$key] = vsdFinUInt($value);
        }
        $average = $orders ? intdiv($revenue, $orders) + (($revenue % $orders) >= intdiv($orders, 2) + ($orders % 2) ? 1 : 0) : 0;
        $result = ['today_kop' => $revenue, 'orders' => $orders, 'yesterday_kop' => vsdFinUInt($totals['revenue_y'], true),
            'avg_kop' => $average, 'refunds_kop' => vsdFinUInt($totals['refunds_today'], true),
            'ads_kop' => vsdFinUInt(intdiv($totals['ads_revenue_today'], 1000), true),
            'payouts_kop' => vsdFinUInt($totals['payouts_today'], true),
            'coins_spent' => vsdFinUInt(intdiv($totals['coins_spent_today'], 100), true)];
    } catch (Throwable $e) {
        error_log('dash59 finance: ' . get_class($e));
        vslErr(503, 'FIN_SUMMARY_UNAVAILABLE', 'Финансовая сводка временно недоступна');
        throw new RuntimeException('FIN_SUMMARY_UNAVAILABLE');
    }
    $fees = vsdFinFees($window);
    return $result + ['fees_kop' => $fees['kop'], 'fees_estimated' => $fees['estimated'], 'fees_status' => $fees['status']];
}
/** Client-screen readers: exact existing schema, explicit errors, SELECT-only projections. */
function vsdClientReadFailure(): void {
    vslErr(503, 'CLIENTS_DATA_UNAVAILABLE', 'Данные клиентов временно недоступны. Обновите страницу позднее.');
    throw new RuntimeException('CLIENTS_DATA_UNAVAILABLE');
}
function vsdClientUInt($value, bool $jsSafe = false): int {
    if (is_int($value)) { if ($value < 0) vsdClientReadFailure(); $text = (string)$value; }
    elseif (is_string($value) && preg_match('/^(0|[1-9][0-9]*)$/D', $value)) $text = $value;
    else { vsdClientReadFailure(); }
    $max = $jsSafe ? '9007199254740991' : (string)PHP_INT_MAX;
    if (strlen($text) > strlen($max) || (strlen($text) === strlen($max) && strcmp($text, $max) > 0)) vsdClientReadFailure();
    return (int)$text;
}
function vsdClientReadRows(string $sql, array $params = []): array {
    try {
        if (!preg_match('/^SELECT\s/i', $sql)) throw new RuntimeException('CLIENT_SELECT_ONLY');
        $st = vsdDb()->prepare($sql);
        if (!$st || !$st->execute(vsdBind($sql, $params))) throw new RuntimeException('CLIENT_READ_FAILED');
        $rows = $st->fetchAll(PDO::FETCH_ASSOC);
        if (!is_array($rows) || $rows !== array_values($rows)) throw new RuntimeException('CLIENT_ROWS_SHAPE');
        foreach ($rows as $row) if (!is_array($row)) throw new RuntimeException('CLIENT_ROW_SHAPE');
        return $rows;
    } catch (Throwable $e) {
        error_log('dash59 clients read: ' . get_class($e) . ' ' . substr(hash('sha256', $sql), 0, 8));
        vsdClientReadFailure();
    }
}
function vsdClientScalar(string $sql, array $params = [], bool $jsSafe = false): int {
    $rows = vsdClientReadRows($sql, $params);
    if (count($rows) !== 1 || count($rows[0]) !== 1) vsdClientReadFailure();
    return vsdClientUInt(reset($rows[0]), $jsSafe);
}
function vsdClientRow(array $c): array {
    $uid = vsdClientUInt($c['user_id'] ?? null, true);
    if ($uid < 1 || !isset($c['vs_id'], $c['type'], $c['created_at'], $c['source'])
        || !in_array($c['type'], ['private', 'business'], true)) vsdClientReadFailure();
    $params = ['uid' => $uid];
    $paid = vsdClientReadRows(VSDASH_CLIENT_SQL['paid'], $params);
    if (count($paid) !== 1) vsdClientReadFailure();
    $money = vsdClientUInt($paid[0]['s'] ?? null);
    $orders = vsdClientUInt($paid[0]['n'] ?? null, true);
    $coins = vsdClientScalar(VSDASH_CLIENT_SQL['coins'], $params);
    $refund = vsdClientScalar(VSDASH_CLIENT_SQL['refund'], $params);
    $vip = vsdClientReadRows(VSDASH_CLIENT_SQL['vip_until'], $params);
    foreach ($vip as $v) if (!array_key_exists('term_until', $v) || ($v['term_until'] !== null && !is_string($v['term_until']))) vsdClientReadFailure();
    // More than one active VIP row has no single unambiguous term. Do not select one arbitrarily.
    $vipUntil = count($vip) === 1 && $vip[0]['term_until'] !== null ? vsdMsk($vip[0]['term_until'], 'd.m.Y') : '';
    // The full observed schema has no vsg_stat_subs_user. A real subscription adapter is still needed.
    return ['id' => $uid, 'vs_id' => (string)$c['vs_id'], 'name' => vsdNameMask($uid), 'type' => (string)$c['type'],
        'subs' => null, 'data_status' => ['subscriptions' => 'unavailable'],
        'vip' => $vipUntil, 'vip_active' => count($vip) > 0,
        'coins' => intdiv($coins, 100), 'coins_kop' => (string)$coins,
        'paid_kop' => (string)$money, 'orders' => $orders, 'refund_kop' => (string)$refund,
        'since' => vsdMsk(($c['registered_at'] ?? null) ?: $c['created_at'], 'd.m.Y'), 'source' => (string)$c['source']];
}
function vsdClients(array $f): array {
    $w = ['1=1']; $p = []; $U = VSDASH_T_USERS;
    $q = trim((string)($f['q'] ?? ''));
    if ($q !== '') {
        $digits = preg_replace('/\D/', '', $q) ?? '';
        if (str_contains($q, '@')) { $w[] = "c.user_id IN (SELECT id FROM $U WHERE email = :em)"; $p['em'] = mb_strtolower($q); }
        elseif (strlen($digits) >= 10 && !str_starts_with($q, '#')) { $w[] = "c.user_id IN (SELECT id FROM $U WHERE phone IN (:ph, :ph2))"; $p['ph'] = '+7' . substr($digits, -10); $p['ph2'] = '7' . substr($digits, -10); }
        elseif ($digits !== '') { $w[] = 'c.user_id = :id'; $p['id'] = (int)$digits; }
        else { $w[] = '0=1'; }
    }
    if (in_array($f['type'] ?? '', ['private', 'business'], true)) { $w[] = 'c.type = :tp'; $p['tp'] = $f['type']; }
    if (($f['filter'] ?? '') === 'today') $w[] = 'c.created_at >= :d0';
    if (($f['filter'] ?? '') === 'week') $w[] = 'c.created_at >= :d0 - INTERVAL 6 DAY';
    if (($f['filter'] ?? '') === 'migrated') $w[] = "c.source = 'migration'";
    if (($f['vip'] ?? '') === '1') $w[] = "EXISTS (SELECT 1 FROM vs_vip_clients v WHERE v.user_id = c.user_id AND v.status = 'active')";
    if (($f['vip'] ?? '') === '0') $w[] = "NOT EXISTS (SELECT 1 FROM vs_vip_clients v WHERE v.user_id = c.user_id AND v.status = 'active')";
    $where = implode(' AND ', $w); $per = 20; $page = max(1, min(10000, (int)($f['page'] ?? 1)));
    $total = vsdClientScalar("SELECT COUNT(*) FROM vs_acc_clients c WHERE $where", $p, true);
    $rows = vsdClientReadRows("SELECT * FROM vs_acc_clients c WHERE $where ORDER BY c.created_at DESC, c.user_id DESC LIMIT $per OFFSET " . (($page - 1) * $per), $p);
    // This is a stored bot result, not a new synchronisation or a live integrity assertion.
    $syncRows = vsdClientReadRows("SELECT v FROM vs_dash_cache WHERE k = 'clients_sync'");
    if (count($syncRows) > 1) vsdClientReadFailure();
    $sync = null;
    if ($syncRows) {
        $raw = $syncRows[0]['v'] ?? null;
        if (!is_string($raw)) vsdClientReadFailure();
        $saved = json_decode($raw, true);
        if (is_array($saved) && is_bool($saved['ok'] ?? null) && isset($saved['users'], $saved['clients']) && is_string($saved['at'] ?? null)) {
            $users = vsdClientUInt($saved['users'], true); $clients = vsdClientUInt($saved['clients'], true);
            if ($saved['ok'] === ($users === $clients)) $sync = ['ok' => $saved['ok'], 'users' => $users, 'clients' => $clients, 'at' => vsdMsk($saved['at'])];
        }
    }
    // Do not read pre-fix clients_sum cache entries where failed SQL may have been stored as zero.
    // These are SELECTs only; this read route no longer refreshes a financial-screen cache.
    $sum = ['total' => vsdClientScalar('SELECT COUNT(*) FROM vs_acc_clients', [], true),
        'private' => vsdClientScalar("SELECT COUNT(*) FROM vs_acc_clients WHERE type = 'private'", [], true),
        'business' => vsdClientScalar("SELECT COUNT(*) FROM vs_acc_clients WHERE type = 'business'", [], true),
        'today' => vsdClientScalar('SELECT COUNT(*) FROM vs_acc_clients WHERE created_at >= :d0', [], true),
        'vip' => vsdClientScalar("SELECT COUNT(DISTINCT user_id) FROM vs_vip_clients WHERE status = 'active'", [], true), 'sync' => $sync];
    return ['total' => $total, 'pages' => intdiv($total, $per) + ($total % $per ? 1 : 0), 'items' => array_map('vsdClientRow', $rows), 'summary' => $sum,
        'data_status' => ['subscriptions' => 'unavailable', 'sync' => $sync === null ? 'unavailable' : 'stored_result']];
}
function vsdClient(int $uid): array {
    if ($uid < 1) vslErr(404, 'NOT_FOUND', 'Клиент не найден');
    $c = vsdClientReadRows('SELECT * FROM vs_acc_clients WHERE user_id = :uid', ['uid' => $uid]);
    if (!$c) vslErr(404, 'NOT_FOUND', 'Клиент не найден');
    if (count($c) !== 1) vsdClientReadFailure();
    $r = vsdClientRow($c[0]);
    $soon = vsdClientScalar(VSDASH_CLIENT_SQL['coins_soon'], ['uid' => $uid]);
    $r['coins_expiring'] = intdiv($soon, 100); $r['coins_expiring_kop'] = (string)$soon;
    // vs_biz_companies has no name column. Do not invent a legal/display-name source.
    $r['company'] = null; $r['data_status']['company_name'] = $r['type'] === 'business' ? 'unavailable' : 'not_applicable';
    $r['payments'] = array_map(function ($payment) {
        if (!is_string($payment['product_type'] ?? null) || !is_string($payment['product_code'] ?? null)
            || !is_string($payment['state'] ?? null) || (!is_string($payment['at'] ?? null))) vsdClientReadFailure();
        return ['at' => vsdMsk($payment['at']), 'what' => mb_substr($payment['product_type'] . ' · ' . $payment['product_code'], 0, 80),
            'kop' => (string)vsdClientUInt($payment['kop'] ?? null), 'state' => $payment['state']];
    }, vsdClientReadRows(VSDASH_CLIENT_SQL['payments'], ['uid' => $uid]));
    return $r;
}

/* ---------- 8. Боты-модераторы: настройки, слова, файл, журнал ---------- */
function vsdBotRow(string $reg): ?array {
    if ($reg === '') return null;
    $r = vsdRows('SELECT id, enabled, fails_in_row FROM vs_bots WHERE code = :c', ['c' => $reg]); return $r[0] ?? null;
}
function vsdCfg(string $code): array {
    $r = vsdRows('SELECT * FROM vs_dash_botcfg WHERE bot_code = :c', ['c' => $code]); $r = $r[0] ?? [];
    return ['sensitivity' => (int)($r['sensitivity'] ?? 3), 'on_hit' => (string)($r['on_hit'] ?? 'review'), 'notify' => (bool)($r['notify'] ?? 1),
            'contexts' => array_values(array_filter(explode(',', (string)($r['contexts'] ?? 'listing,review,reply,complaint,chat')))), 'enabled' => (bool)($r['enabled'] ?? 1)];
}
function vsdModBots(): array {
    $cats = [['mat', 'Мат'], ['rude', 'Грубость'], ['insult', 'Оскорбление'], ['hate', 'Ненависть'], ['threat', 'Угроза'], ['drugs', 'Наркотики'], ['weapons', 'Оружие'], ['prohibited', 'Запрещённое']];
    $out = [];
    foreach (VSDASH_MODBOTS as $code => $m) {
        $b = vsdBotRow($m['reg']); $cfg = vsdCfg($code);
        $out[] = ['code' => $code, 'title' => $m['t'], 'pack' => $m['pack'], 'about' => $m['about'], 'kind' => $m['kind'], 'screen' => $m['screen'] ?? null,
            'enabled' => $b ? (bool)$b['enabled'] : $cfg['enabled'], 'status' => $b && (int)$b['fails_in_row'] > 0 ? 'error' : 'ok', 'cfg' => $cfg,
            'hits_new' => (int)(vsdOne('SELECT COUNT(*) FROM vs_dash_bothits WHERE bot_code = :c AND seen = 0', ['c' => $code]) ?? 0),
            'word_cats' => $code === 'automod' ? $cats : null, 'lock_note' => $b ? 'Включение — общее для всех ботов (реестр 56)' : null];
    }
    return $out;
}
function vsdModBot(string $code): array { if (!isset(VSDASH_MODBOTS[$code])) vslErr(404, 'NOT_FOUND', 'Нет такого бота'); return VSDASH_MODBOTS[$code]; }
function vsdModToggle(array $A, string $code, bool $on): void {
    $m = vsdModBot($code); $b = vsdBotRow($m['reg']);
    if ($b) {                                                                                   // бот есть в реестре 56 — включаем ЕГО механизмом (журнал vs_bot_events)
        if (!function_exists('vsbBot')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/bots/VsBots.php';   // АДАПТЕР: путь пакета 56
        vsdDb()->prepare('UPDATE vs_bots SET enabled = ?, off_reason = ? WHERE id = ?')->execute([$on ? 1 : 0, $on ? null : 'Выключен в дашборде', (int)$b['id']]);
        if (function_exists('vsbEvent')) vsbEvent((int)$b['id'], 'admin', $A['id'], $on ? 'enable' : 'disable', ($on ? 'Включён' : 'Выключен') . ' из дашборда 59');
    } else {
        vsdDb()->prepare('INSERT INTO vs_dash_botcfg (bot_code, enabled, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE enabled = VALUES(enabled), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')->execute([$code, $on ? 1 : 0, $A['id']]);
    }
    vsdLog($A, $on ? 'modbot_on' : 'modbot_off', $m['t']);
}
function vsdModSave(array $A, string $code, array $cfg): void {
    $m = vsdModBot($code); if ($m['kind'] !== 'words') vslErr(409, 'BAD_STATUS', 'Этот шаг настраивается на своём экране');
    $cur = vsdCfg($code);
    $sens = array_key_exists('sensitivity', $cfg) ? max(1, min(5, (int)$cfg['sensitivity'])) : (int)$cur['sensitivity'];
    $hit = array_key_exists('on_hit', $cfg)
        ? (in_array($cfg['on_hit'], ['review', 'reject', 'hide', 'warn', 'log'], true) ? (string)$cfg['on_hit'] : (string)$cur['on_hit'])
        : (string)$cur['on_hit'];
    $ctx = array_key_exists('contexts', $cfg)
        ? array_values(array_intersect((array)$cfg['contexts'], ['listing', 'review', 'reply', 'complaint', 'chat']))
        : (array)$cur['contexts'];
    $ntf = array_key_exists('notify', $cfg) ? (!empty($cfg['notify']) ? 1 : 0) : (!empty($cur['notify']) ? 1 : 0);
    vsdDb()->prepare('INSERT INTO vs_dash_botcfg (bot_code, sensitivity, on_hit, contexts, notify, updated_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())
                      ON DUPLICATE KEY UPDATE sensitivity = VALUES(sensitivity), on_hit = VALUES(on_hit), contexts = VALUES(contexts), notify = VALUES(notify), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')
        ->execute([$code, $sens, $hit, implode(',', $ctx), $ntf, $A['id']]);
    vsdLog($A, 'modbot_cfg', $m['t'], ['sens' => $sens, 'on_hit' => $hit, 'ctx' => $ctx]);
}
/** Чистка слова: без управляющих символов, без начальных = + - @ (защита от формул при выгрузке), без < >, до 120 знаков. */
function vsdTerm(string $t): string {
    $t = preg_replace('/[\x00-\x1F\x7F\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}]/u', '', $t) ?? '';
    $t = trim(ltrim(trim($t), "=+-@\t"));
    if ($t === '' || preg_match('/[<>]/', $t)) return '';
    return mb_substr(mb_strtolower($t), 0, 120);
}
function vsdWords(string $code, string $list, string $q, int $page): array {
    $m = vsdModBot($code); $per = 20; $page = max(1, min(5000, $page)); $off = ($page - 1) * $per;
    $like = $q !== '' ? '%' . str_replace(['!', '%', '_'], ['!!', '!%', '!_'], mb_strtolower($q)) . '%' : '';
    if ($m['store'] === 'automod') {
        $catT = ['mat' => 'Мат', 'rude' => 'Грубость', 'insult' => 'Оскорбление', 'hate' => 'Ненависть', 'threat' => 'Угроза', 'drugs' => 'Наркотики', 'weapons' => 'Оружие', 'prohibited' => 'Запрещённое'];
        if ($list === 'trigger') {
            $w = "category NOT LIKE '@%'" . ($like ? " AND term LIKE :q ESCAPE '!'" : '');
            $total = (int)vsdOne("SELECT COUNT(*) FROM vs_automod_dict WHERE $w", $like ? ['q' => $like] : []);
            $rows = vsdRows("SELECT id, term, kind, category, is_active, source FROM vs_automod_dict WHERE $w ORDER BY id DESC LIMIT $per OFFSET $off", $like ? ['q' => $like] : []);
            $items = array_map(fn($r) => ['id' => (int)$r['id'], 'term' => (string)$r['term'], 'kind' => (string)$r['kind'], 'category_t' => $catT[$r['category']] ?? (string)$r['category'], 'active' => (bool)$r['is_active'], 'by' => str_starts_with((string)$r['source'], 'seed') ? 'архив словаря' : 'админка'], $rows);
        } else {
            $w = '1=1' . ($like ? " AND term LIKE :q ESCAPE '!'" : '');
            $total = (int)vsdOne("SELECT COUNT(*) FROM vs_automod_whitelist WHERE $w", $like ? ['q' => $like] : []);
            $items = array_map(fn($r) => ['id' => (int)$r['id'], 'term' => (string)$r['term'], 'kind' => str_ends_with((string)$r['term'], '*') ? 'prefix' : 'word', 'category_t' => '—', 'active' => (bool)$r['is_active'], 'by' => 'админка'],
                vsdRows("SELECT id, term, is_active FROM vs_automod_whitelist WHERE $w ORDER BY id DESC LIMIT $per OFFSET $off", $like ? ['q' => $like] : []));
        }
    } else {
        $p = ['c' => $code, 'l' => $list] + ($like ? ['q' => $like] : []);
        $w = 'bot_code = :c AND list = :l' . ($like ? " AND term LIKE :q ESCAPE '!'" : '');
        $total = (int)vsdOne("SELECT COUNT(*) FROM vs_dash_botwords WHERE $w", $p);
        $items = array_map(fn($r) => ['id' => (int)$r['id'], 'term' => (string)$r['term'], 'kind' => (string)$r['kind'], 'category_t' => '—', 'active' => (bool)$r['is_active'], 'by' => 'админка'],
            vsdRows("SELECT id, term, kind, is_active FROM vs_dash_botwords WHERE $w ORDER BY id DESC LIMIT $per OFFSET $off", $p));
    }
    return ['total' => $total, 'pages' => (int)ceil($total / $per), 'items' => $items];
}
function vsdWordsAdd(array $A, string $code, string $list, array $terms, string $cat = '', string $kind = 'word'): array {
    $m = vsdModBot($code); if ($m['kind'] !== 'words') vslErr(409, 'BAD_STATUS');
    $kind = in_array($kind, ['word', 'prefix', 'phrase'], true) ? $kind : 'word';
    $added = 0; $skipped = 0; $bad = 0; $seen = [];
    $pdo = vsdDb(); $pdo->beginTransaction();
    try {
        foreach (array_slice($terms, 0, 5000) as $t) {
            $t = vsdTerm((string)$t); if ($t === '') { $bad++; continue; }
            if (isset($seen[$t])) { $skipped++; continue; } $seen[$t] = 1;
            $k = str_ends_with($t, '*') ? 'prefix' : (str_contains($t, ' ') ? 'phrase' : $kind);
            if ($m['store'] === 'automod') {
                if ($list === 'trigger') {
                    $c = in_array($cat, ['mat', 'rude', 'insult', 'hate', 'threat', 'drugs', 'weapons', 'prohibited'], true) ? $cat : 'mat';
                    $st = $pdo->prepare("INSERT IGNORE INTO vs_automod_dict (term, kind, category, severity, contexts, need_target, note, source, created_by) VALUES (?, ?, ?, 'block', 'listing,review,reply,complaint,chat', 0, '', 'admin', ?)");
                    $st->execute([rtrim($t, '*'), $k === 'phrase' ? 'phrase' : ($k === 'prefix' ? 'prefix' : 'word'), $c, $A['id']]);
                } else { $st = $pdo->prepare('INSERT IGNORE INTO vs_automod_whitelist (term, note, created_by) VALUES (?, ?, ?)'); $st->execute([$t, 'дашборд 59', $A['id']]); }
            } else {
                $st = $pdo->prepare('INSERT IGNORE INTO vs_dash_botwords (bot_code, list, term, kind, created_by) VALUES (?, ?, ?, ?, ?)'); $st->execute([$code, $list, $t, $k, $A['id']]);
            }
            if ($st->rowCount() > 0) $added++; else $skipped++;
        }
        $pdo->commit();
    } catch (Throwable $e) { $pdo->rollBack(); error_log('dash59 words: ' . get_class($e)); vslErr(500, 'SERVER', 'Не получилось сохранить. Попробуйте ещё раз'); }
    if ($m['store'] === 'automod' && $added > 0 && class_exists('VsAutomod')) {                 // журнал и версия словаря — механизмом пакета 32
        VsAutomod::dictLog($A['id'], 'import', $list === 'trigger' ? 'dict' : 'whitelist', null, null, ['added' => $added]);
        VsAutomod::dictChanged($A['id'], 'дашборд 59: +' . $added);
    }
    vsdLog($A, 'words_add', $m['t'] . ' · ' . $list, ['added' => $added, 'skipped' => $skipped]);
    return ['added' => $added, 'skipped' => $skipped, 'bad' => $bad];
}
function vsdWordsDel(array $A, string $code, string $list, array $ids): int {
    $m = vsdModBot($code); $ids = array_slice(array_values(array_filter(array_map('intval', $ids), fn($i) => $i > 0)), 0, 500); if (!$ids) return 0;
    $in = implode(',', array_fill(0, count($ids), '?'));
    if ($m['store'] === 'automod') {                                                             // словарь 32 — НЕ удаляем строки (архив/откат), а выключаем
        $tbl = $list === 'trigger' ? 'vs_automod_dict' : 'vs_automod_whitelist';
        $st = vsdDb()->prepare("UPDATE $tbl SET is_active = 0 WHERE id IN ($in)"); $st->execute($ids); $n = $st->rowCount();
        if ($n && class_exists('VsAutomod')) { VsAutomod::dictLog($A['id'], 'disable', $list === 'trigger' ? 'dict' : 'whitelist', null, ['ids' => $ids], ['is_active' => 0]); VsAutomod::dictChanged($A['id'], 'дашборд 59: выключено ' . $n); }
    } else {
        $st = vsdDb()->prepare("DELETE FROM vs_dash_botwords WHERE bot_code = ? AND list = ? AND id IN ($in)"); $st->execute(array_merge([$code, $list], $ids)); $n = $st->rowCount();
    }
    vsdLog($A, 'words_del', $m['t'] . ' · ' . $list, ['n' => $n]);
    return $n;
}
/** Загрузка файла .txt/.csv: ≤ 1 МБ, ≤ 5000 строк, UTF-8 (cp1251 — перекодируем), только текст. Файл не сохраняется на диск. */
function vsdWordsUpload(array $A, array $file, string $code, string $list, string $cat, string $kind): array {
    if (!isset($file['tmp_name'], $file['size'], $file['error']) || $file['error'] !== UPLOAD_ERR_OK || !is_uploaded_file($file['tmp_name'])) vslErr(422, 'FILE', 'Файл не загрузился');
    if ($file['size'] > 1048576) vslErr(422, 'FILE_BIG', 'Файл больше 1 МБ');
    $ext = strtolower(pathinfo((string)($file['name'] ?? ''), PATHINFO_EXTENSION));
    if (!in_array($ext, ['txt', 'csv'], true)) vslErr(422, 'FILE_TYPE', 'Нужен файл .txt или .csv');
    $raw = (string)file_get_contents($file['tmp_name']);
    if (preg_match('/[\x00-\x08\x0E-\x1F]/', $raw)) vslErr(422, 'FILE_TYPE', 'Это не текстовый файл');
    if (!mb_check_encoding($raw, 'UTF-8')) $raw = (string)mb_convert_encoding($raw, 'UTF-8', 'Windows-1251');
    $raw = preg_replace('/^\xEF\xBB\xBF/', '', $raw) ?? '';
    $terms = preg_split('/[\r\n,;]+/u', $raw) ?: [];
    if (count($terms) > 5000) vslErr(422, 'FILE_BIG', 'Больше 5000 строк — разделите файл');
    $terms = array_map(fn($t) => trim($t, " \t\"'"), $terms);
    return vsdWordsAdd($A, $code, $list, $terms, $cat, $kind);
}
/** Совпадение со словами бота (для охранника спама: вызывается из проверки 32 — patch/EDITS, правка 4). Кэш списка в памяти запроса. */
function vsdWordsMatch(string $code, string $text): array {
    static $cache = [];
    if (!isset($cache[$code])) {
        $cache[$code] = ['t' => [], 'x' => []];
        foreach (vsdRows('SELECT list, term, kind FROM vs_dash_botwords WHERE bot_code = :c AND is_active = 1', ['c' => $code]) as $r) $cache[$code][$r['list'] === 'trigger' ? 't' : 'x'][] = $r;
    }
    $low = mb_strtolower($text); $hits = [];
    foreach ($cache[$code]['x'] as $x) $low = str_replace(rtrim((string)$x['term'], '*'), ' ', $low);
    foreach ($cache[$code]['t'] as $t) { $term = rtrim((string)$t['term'], '*'); if ($term !== '' && str_contains($low, $term)) $hits[] = $term; }
    return ['hit' => (bool)$hits, 'terms' => array_slice($hits, 0, 5)];
}
function vsdMask(string $s): string { $s = mb_substr($s, 0, 40); $n = mb_strlen($s); return $n <= 2 ? str_repeat('*', $n) : mb_substr($s, 0, max(1, (int)floor($n / 3))) . str_repeat('*', min(8, $n - (int)floor($n / 3))); }
function vsdHitAdd(string $code, string $ctx, ?int $objectId, array $terms, string $decision): void {
    try { vsdDb()->prepare('INSERT INTO vs_dash_bothits (bot_code, ctx, object_id, found_mask, decision) VALUES (?, ?, ?, ?, ?)')
            ->execute([$code, mb_substr($ctx, 0, 12), $objectId, mb_substr(implode(', ', array_map('vsdMask', $terms)), 0, 160), $decision]); }
    catch (Throwable $e) { error_log('dash59 hit: ' . get_class($e)); }
}
function vsdHits(string $code): array {
    $m = vsdModBot($code); $ctxT = ['listing' => 'объявление', 'review' => 'отзыв', 'reply' => 'ответ', 'complaint' => 'жалоба', 'chat' => 'чат'];
    $sMap = ['listing' => 'ads', 'review' => 'reviews', 'reply' => 'reviews', 'complaint' => 'complaints', 'chat' => 'messages'];
    if ($code === 'automod') {                                                                   // журнал пакета 32 — найденное только маской
        $rows = vsdRows('SELECT context ctx, decision, hits, created_at FROM vs_automod_log ORDER BY id DESC LIMIT 30');
        return array_map(function ($r) use ($ctxT, $sMap) { $h = json_decode((string)$r['hits'], true) ?: []; $f = array_map(fn($x) => vsdMask((string)($x['term'] ?? $x['cat'] ?? '')), array_slice($h, 0, 3));
            return ['at' => vsdMsk($r['created_at']), 'ctx_t' => $ctxT[$r['ctx']] ?? $r['ctx'], 'found' => implode(', ', $f) ?: '—', 'decision' => $r['decision'], 's' => $sMap[$r['ctx']] ?? null, 'object_id' => null]; }, $rows);
    }
    vsdDb()->prepare('UPDATE vs_dash_bothits SET seen = 1 WHERE bot_code = ? AND seen = 0')->execute([$code]);
    return array_map(fn($r) => ['at' => vsdMsk($r['created_at']), 'ctx_t' => $ctxT[$r['ctx']] ?? $r['ctx'], 'found' => (string)$r['found_mask'], 'decision' => (string)$r['decision'], 's' => $sMap[$r['ctx']] ?? null, 'object_id' => $r['object_id'] !== null ? (int)$r['object_id'] : null],
        vsdRows('SELECT ctx, object_id, found_mask, decision, created_at FROM vs_dash_bothits WHERE bot_code = :c ORDER BY id DESC LIMIT 30', ['c' => $code]));
}

/* ---------- 9. «Администрация» — памятка (имена из базы, правит Владелец) ---------- */
function vsdTeam(): array {
    $out = [];
    foreach (vsdRows("SELECT role, full_name, shown FROM vs_dash_team WHERE shown = 1 AND full_name <> '' ORDER BY sort, role") as $r) {
        $role = (string)$r['role']; [$can, $cannot] = VSDASH_ROLE_RIGHTS[$role] ?? [[], []];
        $nm = (string)$r['full_name'];
        if ($role === 'admin') { $more = array_map(fn($x) => vsdShortName((string)$x['name']), vsdRows("SELECT a.name FROM " . VSDASH_ADMIN_TBL . " a JOIN vs_admin_roles r ON r.admin_id = a.id AND r.role = 'admin' ORDER BY a.id")); if (count($more) > 1) $nm = implode(', ', $more); }   // несколько администраторов
        $out[] = ['role' => $role, 'role_t' => VSDASH_ROLE_T[$role] ?? $role, 'name' => $nm, 'shown' => (bool)$r['shown'], 'can' => $can, 'cannot' => $cannot, 'groups' => defined('VSDASH_ROLE_GROUPS') ? (VSDASH_ROLE_GROUPS[$role] ?? []) : []];
    }
    $on = function_exists('vsdSet') && vsdSet('oa_on') === '1';
    return ['members' => $out, 'journal_on' => $on, 'notice' => $on ? 'В админке ведётся журнал действий сотрудников: входы и выходы, открытые разделы, изменения и выгрузки (только работа в админке, без личной жизни). Порядок — в регламенте для сотрудников.' : ''];
}
function vsdTeamSave(array $A, string $role, string $name, ?bool $shown = null): void {
    if ($A['role'] !== 'owner') vslErr(403, 'FORBIDDEN', 'Состав меняет только Владелец');
    if (!isset(VSDASH_ROLE_T[$role])) vslErr(422, 'BAD_ROLE');
    $name = vslText($name, 120);
    if ($name !== '' && !preg_match('/^[\p{L}\s.\-«»"]{2,120}$/u', $name)) vslErr(422, 'BAD_NAME', 'Только буквы, пробел, точка и дефис');
    // 2026-11-18: shown === null → сохранить текущее (не сбрасывать в 0)
    if ($shown === null) {
        $cur = vsdOne('SELECT shown FROM vs_dash_team WHERE role = :r', ['r' => $role]);
        $shown = $cur === null ? true : ((int)$cur === 1);
    }
    vsdDb()->prepare('INSERT INTO vs_dash_team (role, full_name, shown, updated_by, updated_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE full_name = VALUES(full_name), shown = VALUES(shown), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')
        ->execute([$role, $name, $shown ? 1 : 0, $A['id']]);
    vsdLog($A, 'team_save', VSDASH_ROLE_T[$role]);
}
}
