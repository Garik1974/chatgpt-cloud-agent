<?php
/**
 * ВикСейл — пакет 59. API нового дашборда: /api/v7/admin/dash?action=…  (маршрут — patch/EDITS, правка 5)
 *  GET  badges | today | team | complaints | modbots | words(&bot&list&q&page) | modbot_hits(&bot) | clients(&q&type&vip&filter&page) | client(&id)
 *       adclicks(&period) | staff | audit(&page) | shop_queue(&tab) | access | owner_audit(&admin&section&action&from&to&page) | owner_csv(…) | owner_verify
 *       legacy_list(&screen…) | legacy_form(&screen)
 *  POST (JSON + X-CSRF-Token): modbot_toggle | modbot_save | words_add | words_upload (multipart) | words_del | clients_sync | role_set | team_save
 *       access_save | code_send | code_check | legacy_toggle | legacy_action | legacy_save | legacy_delete | legacy_form_save | legacy_form_action
 * Доступ: вход в админку + роль (vs_admin_roles) + 2FA; Бухгалтерия и журнал — ещё код из письма (если режим наладки выключен).
 * Ответы — только данные (страница выводит через textContent). Ошибки — {error:{code,message}} без трассировок.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                             // ядро API (АДАПТЕР: путь)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';                                // + VsDash.php, config59.php
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashLegacy.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE', 'Новый дашборд выключен (dash.enabled)');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
if (in_array((string)($_GET['action'] ?? ''), ['view_as', 'view_as_stop'], true)) define('VSDASH_VIEWAS_CTL', true);   // 17.10: начать/закончить просмотр глазами роли (только Владелец, проверка в vsdViewAsStart/Stop)
$A = vsdAdmin();
$GET = ['badges', 'today', 'team', 'complaints', 'modbots', 'words', 'modbot_hits', 'clients', 'client', 'adclicks', 'staff', 'audit', 'shop_queue', 'access', 'owner_audit', 'owner_csv', 'owner_verify', 'legacy_list', 'legacy_form'];
$GET[] = 'fin_log'; $GET[] = 'fin_summary'; $GET[] = 'fin_who';
$POST = ['staff_add', 'staff_del', 'my_pass', 'fin_grant', 'fin_exit', 'pref_save', 'staff_mail', 'staff_pass', 'modbot_toggle', 'modbot_save', 'words_add', 'words_upload', 'words_del', 'clients_sync', 'role_set', 'team_save', 'access_save', 'code_send', 'code_check',
         'legacy_toggle', 'legacy_action', 'legacy_save', 'legacy_delete', 'legacy_form_save', 'legacy_form_action', 'view_as', 'view_as_stop'];
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
/* ОТВЕТЫ ИГОРЯ 18-10 (п. 44): Бухгалтер журнал действий ТОЛЬКО СМОТРИТ — выгрузка/печать-выгрузка и удаление/очистка любого журнала ей запрещены (сервер; сейчас это owner_csv, и любое будущее действие журнала) */
if (in_array($A['role'], VSDASH_JOURNAL_RO, true) && preg_match('/(audit|journal|_log|^log|owner_csv)/', $action) && preg_match('/(csv|xls|export|print|download|delete|purge|clear|remove|wipe)/', $action)) vslErr(403, 'FORBIDDEN', 'Журнал действий Бухгалтер только смотрит');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('dash_' . ($isGet ? 'r' : 'w'), $A['id'], $isGet ? 900 : 240, 600);                         // опрос раз в 20 с + клики — с запасом
if (!in_array($action, ['code_send', 'code_check', 'access', 'badges', 'team', 'pref_save'], true)) vsdGate($A, 'login');   // наладка выкл → без кода входа дальше никто не пройдёт   // Владелец без кода (если наладка выключена) дальше не пройдёт
if ($action === 'words_upload') {                                                                     // multipart: CSRF из заголовка вручную (vslInput ждёт JSON)
    $tok = (string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? '');
    if (!function_exists('csrfToken') || !hash_equals((string)csrfToken(), $tok)) vslErr(403, 'CSRF');   // АДАПТЕР: функция токена сайта (как meta csrf-token)
    $in = $_POST;
} else { $in = $isGet ? [] : vslInput(['POST']); }
$str = fn(string $k, int $max = 64) => vslText($in[$k] ?? ($_GET[$k] ?? ''), $max);
$bot = fn() => (preg_match('/^[a-z_]{2,32}$/', $str('bot')) ? $str('bot') : vslErr(422, 'BAD_BOT'));
$list = fn() => in_array($str('list'), ['trigger', 'except'], true) ? $str('list') : vslErr(422, 'BAD_LIST');

switch ($action) {
    case 'badges': { $b = vsdBadges($A); $b['gate'] = vsdAccessInfo($A); $b['prefs'] = vsdPrefs($A['id']); vslOk($b); }
    case 'pref_save': vsdPrefSave($A, $str('k', 8), $str('v', 8)); vslOk(['ok' => true]);
    case 'today': vslOk(vsdToday($A) + ['badges' => vsdBadges($A)]);
    case 'team': vslOk(vsdTeam());
    case 'complaints':
        vsdNeed($A, 'modbots');
        vslOk(['queues' => [['t' => 'Очередь автомодератора', 'n' => (int)vsdOne(VSDASH_BADGE_SQL['automod']), 's' => 'automod'], ['t' => 'Отзывы на проверке', 'n' => (int)vsdOne(VSDASH_BADGE_SQL['reviews']), 's' => 'reviews'],
            ['t' => 'Споры магазина', 'n' => (int)vsdOne(VSDASH_BADGE_SQL['shop_disputes']), 's' => 'shop_disputes']], 'items' => []]);
    case 'modbots': vsdNeed($A, 'modbots'); vslOk(['bots' => vsdModBots()]);
    case 'words': vsdNeed($A, 'modbots'); vslOk(vsdWords($bot(), $list(), $str('q', 100), (int)($_GET['page'] ?? 1)));
    case 'modbot_hits': vsdNeed($A, 'modbots'); vslOk(['items' => vsdHits($bot())]);
    case 'modbot_toggle': vsdNeed($A, 'modbots_w'); vsdModToggle($A, $bot(), !empty($in['on'])); vslOk(['ok' => true]);
    case 'modbot_save': vsdNeed($A, 'modbots_w'); vsdModSave($A, $bot(), (array)($in['cfg'] ?? [])); vslOk(['ok' => true]);
    case 'words_add': vsdNeed($A, 'words_w'); vslRate('dash_words', $A['id'], 60, 600);
        vslOk(vsdWordsAdd($A, $bot(), $list(), array_slice((array)($in['terms'] ?? []), 0, 200), $str('category', 24), $str('kind', 12)));
    case 'words_upload': vsdNeed($A, 'words_w'); vslRate('dash_upload', $A['id'], 10, 600);
        vslOk(vsdWordsUpload($A, $_FILES['file'] ?? [], $bot(), $list(), $str('category', 24), $str('kind', 12)));
    case 'words_del': vsdNeed($A, 'words_w'); vslOk(['removed' => vsdWordsDel($A, $bot(), $list(), vslIds($in['ids'] ?? [], 500))]);
    case 'clients': vsdNeed($A, 'clients'); vsdFinanceEnter($A, 'clients', true); vsdOA($A, 'clients', 'view', 'Список клиентов');
        vslOk(vsdClients(['q' => $str('q', 120), 'type' => $str('type', 10), 'vip' => $str('vip', 1), 'filter' => $str('filter', 10), 'page' => (int)($_GET['page'] ?? 1)]));
    case 'client': vsdNeed($A, 'clients'); vsdFinanceEnter($A, 'clients', true); $id = vslId($_GET['id'] ?? ''); vsdOA($A, 'clients', 'view', 'Карточка клиента #' . $id); vslOk(vsdClient($id));
    case 'clients_sync': vsdNeed($A, 'staff'); vsdFinanceEnter($A, 'clients', true); vslRate('dash_sync', $A['id'], 6, 600); $r = vsdClientsSync(); vsdLog($A, 'clients_sync', '', $r); vslOk($r);
    case 'adclicks': vsdNeed($A, 'adclicks');
        vslOk(vsdAdClicks(in_array($str('period'), ['7', '30'], true) ? (int)$str('period') : 1));
    case 'staff': vsdOwnerArea($A, 'staff', true); vsdNeed($A, 'staff');
        $rows = vsdRows('SELECT a.id, a.name, r.role, a.last_login_at, a.twofa_secret IS NOT NULL twofa FROM ' . VSDASH_ADMIN_TBL . ' a LEFT JOIN vs_admin_roles r ON r.admin_id = a.id ORDER BY a.id');   // АДАПТЕР: колонки 2FA/входа
        $mails = []; foreach (vsdRows('SELECT admin_id, email FROM vs_dash_staff') as $m) $mails[(int)$m['admin_id']] = (string)$m['email'];
        vslOk(['setup' => vsdSet('setup_mode') === '1', 'can_cred' => vsdCanCred($A), 'can_role' => $A['role'] === 'owner', 'items' => array_map(fn($r) => ['id' => (int)$r['id'], 'name' => vsdShortName((string)$r['name']), 'role' => vsdRoleNorm((string)($r['role'] ?: 'admin')), 'twofa' => (bool)$r['twofa'],
            'anchored' => in_array(vsdRoleNorm((string)($r['role'] ?: '')), ['owner', 'accountant'], true) && vsdAnchorEmail(vsdRoleNorm((string)$r['role'])) !== '', 'last' => vsdMsk($r['last_login_at'] ?? null), 'email' => vsdCanCred($A) ? ($mails[(int)$r['id']] ?? '') : vsdEmailMask($mails[(int)$r['id']] ?? '')], $rows)]);
    case 'staff_mail': case 'staff_pass':
        vsdOwnerArea($A, 'staff', true);
        if (!vsdCanCred($A)) vslErr(403, 'FORBIDDEN', 'Почты и пароли сотрудников меняют только Владелец и Бухгалтер');
        $id = vslId($in['id'] ?? ''); if (!vsdOne('SELECT id FROM ' . VSDASH_ADMIN_TBL . ' WHERE id = :i', ['i' => $id])) vslErr(404, 'NOT_FOUND');
        /* ПРОВЕРКА 19-10 (после отключения света) — исправлено: роль сотрудника-цели берём по конфигу VsOwnerCfg (как при входе), а не только по записи в базе */
        $tDbRole = vsdRoleNorm((string)(vsdOne('SELECT role FROM vs_admin_roles WHERE admin_id = :i', ['i' => $id]) ?? '')); $tRole = in_array($tDbRole, ['owner', 'accountant'], true) ? $tDbRole : '';
        if (function_exists('vsOwnerCfg')) { $oc = vsOwnerCfg(); $tMail = mb_strtolower(trim((string)(vsdOne('SELECT email FROM vs_dash_staff WHERE admin_id = :a', ['a' => $id]) ?? '')));
            if (in_array($id, $oc['owner_ids'], true) || (!$oc['owner_ids'] && $tMail !== '' && $tMail === $oc['owner_email'])) $tRole = 'owner';
            elseif (in_array($id, $oc['acc_ids'], true) || (!$oc['acc_ids'] && $tMail !== '' && $tMail === $oc['acc_email'])) $tRole = 'accountant'; }
        if ($A['role'] === 'accountant' && $tRole === 'owner') vslErr(403, 'FORBIDDEN', $action === 'staff_pass' ? 'Пароль Владельца Бухгалтер меняет только аварийно: «Безопасность входа» → «Аварийная смена пароля Владельца» (задержка 1 час, Владельцу — письмо)' : 'Данные Владельца меняет только Владелец');   // sec1710
        $isOwnerT = $tRole === 'owner';   // пароль/почта Владельца — код ВСЕГДА (и в наладке)
        vslRate('dash_cred', $A['id'], 20, 3600);
        if ($action === 'staff_mail') {
            $tr = $tRole;
            if (in_array($tr, ['owner', 'accountant'], true) && vsdAnchorEmail($tr) !== '') vslErr(409, 'ANCHORED', 'Почта Владельца и Бухгалтера задана в защищённом файле на хостинге — из админки не меняется');
            $em = mb_strtolower(trim((string)($in['email'] ?? '')));
            if (!filter_var($em, FILTER_VALIDATE_EMAIL) || strlen($em) > 190) vslErr(422, 'BAD_EMAIL', 'Проверьте адрес почты');
            if (isset($oc) && (($em === $oc['owner_email'] && $tRole !== 'owner') || ($em === $oc['acc_email'] && $tRole !== 'accountant'))) vslErr(409, 'RESERVED_EMAIL', 'Эта почта закреплена за Владельцем или Бухгалтером в конфиге установки — другому сотруднику её не поставить');   // АУДИТ-3 19-10 — исправлено: чужому сотруднику нельзя дать почту Владельца/Бухгалтера (роль по почте из конфига)
            vsdConfirm($A, 'Почта сотрудника #' . $id, $isOwnerT);
            $old = (string)(vsdOne('SELECT email FROM vs_dash_staff WHERE admin_id = :a', ['a' => $id]) ?? '');
            vsdDb()->prepare('INSERT INTO vs_dash_staff (admin_id, email, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE email = VALUES(email), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')->execute([$id, $em, $A['id']]);
            vsdLog($A, 'staff_mail', 'сотрудник #' . $id); vsdOA($A, 'staff', 'change', 'Почта сотрудника #' . $id, ['email' => vsdEmailMask($old)], ['email' => vsdEmailMask($em)], true);
            vsdAlarm($A, 'Почта сотрудника #' . $id . ' изменена');
        } else {
            $pw = (string)($in['password'] ?? '');
            if (strlen($pw) < 12 || strlen($pw) > 200) vslErr(422, 'BAD_PASSWORD', 'Пароль — от 12 знаков');
            vsdConfirm($A, 'Пароль сотрудника #' . $id, $isOwnerT);
            vsdDb()->prepare('UPDATE ' . VSDASH_ADMIN_TBL . ' SET password_hash = ? WHERE id = ?')->execute([password_hash($pw, PASSWORD_DEFAULT), $id]);   // АДАПТЕР: колонка хэша (как в пакете 56)
            if (function_exists('vsAdminSessionsKill')) vsAdminSessionsKill($id);                                                                // АДАПТЕР: выход сотрудника со всех устройств
            if (function_exists('vsagPwBump')) vsagPwBump($id);                                                                                  // sec1710: все сеансы сотрудника закрываются
            vsdLog($A, 'staff_pass', 'сотрудник #' . $id); vsdOA($A, 'staff', 'change', 'Пароль сотрудника #' . $id . ' изменён', null, null, true);
            vsdAlarm($A, 'Пароль сотрудника #' . $id . ' изменён');
        }
        vslOk(['ok' => true]);
    case 'role_set': vsdOwnerArea($A, 'staff', true); if ($A['role'] !== 'owner') vslErr(403, 'FORBIDDEN', 'Роли меняет только Владелец'); vsdPassword($A, $in['password'] ?? null);
        $id = vslId($in['id'] ?? ''); $role = $str('role', 16);
        if (!isset(VSDASH_ROLE_T[$role]) || $role === 'owner') vslErr(422, 'BAD_ROLE'); if ($id === $A['id']) vslErr(409, 'SELF', 'Свою роль менять нельзя');
        vsdConfirm($A, 'Роль сотрудника #' . $id);                                                   // код — ДО изменения
        $old = vsdOne('SELECT role FROM vs_admin_roles WHERE admin_id = :a', ['a' => $id]);
        vsdDb()->prepare('INSERT INTO vs_admin_roles (admin_id, role, created_by) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE role = VALUES(role)')->execute([$id, $role, $A['id']]);
        vsdLog($A, 'role_set', 'сотрудник #' . $id, ['role' => $role]); vsdOA($A, 'staff', 'change', 'Роль сотрудника #' . $id, ['role' => $old], ['role' => $role], true);
        vsdAlarm($A, 'Роль сотрудника #' . $id . ': ' . ($old ?: '—') . ' → ' . $role); vslOk(['ok' => true]);
    case 'staff_add':                                                                                // новый Администратор (может быть несколько) — Владелец или Бухгалтер, кодом
        vsdOwnerArea($A, 'staff', true); if (!vsdCanCred($A)) vslErr(403, 'FORBIDDEN');
        $nm = vslText($in['name'] ?? '', 120); $lg = vslText($in['login'] ?? '', 60); $em = mb_strtolower(trim((string)($in['email'] ?? '')));
        if (!preg_match('/^[\p{L}\s.\-]{3,120}$/u', $nm)) vslErr(422, 'BAD_NAME', 'Фамилия, имя, отчество — только буквы');
        if (!preg_match('/^[a-z0-9._-]{3,60}$/i', $lg)) vslErr(422, 'BAD_LOGIN', 'Логин: латиница, цифры, точка, дефис');
        if (!filter_var($em, FILTER_VALIDATE_EMAIL)) vslErr(422, 'BAD_EMAIL', 'Проверьте адрес почты');
        if (vsdOne('SELECT id FROM ' . VSDASH_ADMIN_TBL . ' WHERE login = :l OR email = :e', ['l' => $lg, 'e' => $em])) vslErr(409, 'EXISTS', 'Такой логин или почта уже есть');
        vsdConfirm($A, 'Новый Администратор: ' . $nm);
        $pdo = vsdDb(); $pdo->beginTransaction();
        $pdo->prepare('INSERT INTO ' . VSDASH_ADMIN_TBL . ' (name, login, email, password_hash, created_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())')->execute([$nm, $lg, $em, password_hash(bin2hex(random_bytes(24)), PASSWORD_DEFAULT)]);   // АДАПТЕР: колонки таблицы админов; пароль — случайный, настоящий выдаёт Владелец/Бухгалтер кнопкой «Пароль»
        $nid = (int)$pdo->lastInsertId();
        $pdo->prepare("INSERT INTO vs_admin_roles (admin_id, role, created_by) VALUES (?, 'admin', ?)")->execute([$nid, $A['id']]);
        $pdo->prepare('INSERT INTO vs_dash_staff (admin_id, email, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP())')->execute([$nid, $em, $A['id']]);
        $pdo->commit();
        vsdLog($A, 'staff_add', 'Администратор #' . $nid); vsdOA($A, 'staff', 'change', 'Новый Администратор #' . $nid . ' ' . vsdShortName($nm), null, ['login' => $lg, 'email' => vsdEmailMask($em)], true);
        vsdAlarm($A, 'Заведён новый Администратор: ' . vsdShortName($nm)); vslOk(['ok' => true, 'id' => $nid]);
    case 'staff_del':                                                                                // удалить Администратора — Владелец или Бухгалтер, кодом (Владельца и Бухгалтера удалить нельзя)
        vsdOwnerArea($A, 'staff', true); if (!vsdCanCred($A)) vslErr(403, 'FORBIDDEN');
        $id = vslId($in['id'] ?? ''); $tr = vsdRoleNorm((string)(vsdOne('SELECT role FROM vs_admin_roles WHERE admin_id = :i', ['i' => $id]) ?? ''));
        if ($id === $A['id'] || in_array($tr, ['owner', 'accountant'], true)) vslErr(409, 'BAD_STATUS', 'Владельца и Бухгалтера удалить нельзя');
        vsdConfirm($A, 'Удалить сотрудника #' . $id);
        vsdDb()->prepare('DELETE FROM vs_admin_roles WHERE admin_id = ?')->execute([$id]);
        vsdDb()->prepare('UPDATE ' . VSDASH_ADMIN_TBL . ' SET is_active = 0 WHERE id = ?')->execute([$id]);   // АДАПТЕР: мягкое отключение учётки (журналы сотрудника остаются)
        vsdDb()->prepare('DELETE FROM vs_dash_fin_grants WHERE admin_id = ?')->execute([$id]);
        if (function_exists('vsAdminSessionsKill')) vsAdminSessionsKill($id);
        vsdLog($A, 'staff_del', 'сотрудник #' . $id); vsdOA($A, 'staff', 'change', 'Сотрудник #' . $id . ' отключён', ['role' => $tr], ['role' => null], true);
        vsdAlarm($A, 'Отключён сотрудник #' . $id); vslOk(['ok' => true]);
    case 'my_pass':                                                                                  // свой пароль: Владелец (код ВСЕГДА на основную почту Владельца из конфига) и Бухгалтер; Администратор — нет
        if (!vsdCanCred($A)) vslErr(403, 'FORBIDDEN', 'Пароль выдают Владелец или Бухгалтер');
        $pw = (string)($in['password'] ?? ''); if (strlen($pw) < 12 || strlen($pw) > 200) vslErr(422, 'BAD_PASSWORD', 'Пароль — от 12 знаков');
        vsdPassword($A, $in['old'] ?? null);
        vsdConfirm($A, $A['role'] === 'owner' ? 'Пароль Владельца' : 'Свой пароль Бухгалтера', true);     // sec1710: свой пароль Владельца и Бухгалтера — код ВСЕГДА (центральный пароль входа — отдельно, «Безопасность входа»)
        vsdDb()->prepare('UPDATE ' . VSDASH_ADMIN_TBL . ' SET password_hash = ? WHERE id = ?')->execute([password_hash($pw, PASSWORD_DEFAULT), $A['id']]);
        if (function_exists('vsagPwBump')) vsagPwBump($A['id'], true);                                       // другие сеансы этого человека закрываются (текущий — тоже: войти заново новым паролем)
        vsdOA($A, $A['role'] === 'owner' ? 'owner_profile' : 'staff', 'change', 'Свой пароль изменён', null, null, true);
        vsdAlarm($A, ($A['role'] === 'owner' ? 'Пароль Владельца' : 'Пароль Бухгалтера') . ' изменён'); vslOk(['ok' => true]);
    case 'team_save': vsdOwnerArea($A, 'team_edit', true); vsdTeamSave($A, $str('role', 16), (string)($in['name'] ?? ''), array_key_exists('shown', $in) ? (bool)$in['shown'] : null); vsdOA($A, 'staff', 'change', 'Памятка «Администрация»: ' . $str('role', 16)); vslOk(['ok' => true]);
    case 'audit': vsdNeed($A, 'audit'); $pg = max(1, (int)($_GET['page'] ?? 1));
        $auditCount = vsdOne('SELECT COUNT(*) FROM vs_dash_log', [], $auditCountOk);
        if (!$auditCountOk || $auditCount === null) vslErr(503, 'AUDIT_UNAVAILABLE', 'Журнал действий временно недоступен. Повторите попытку позже.');
        $total = (int)$auditCount;
        $rows = vsdRows('SELECT l.*, a.name FROM vs_dash_log l LEFT JOIN ' . VSDASH_ADMIN_TBL . ' a ON a.id = l.admin_id ORDER BY l.id DESC LIMIT 50 OFFSET ' . (($pg - 1) * 50), [], $auditRowsOk);
        if (!$auditRowsOk) vslErr(503, 'AUDIT_UNAVAILABLE', 'Журнал действий временно недоступен. Повторите попытку позже.');
        vslOk(['pages' => (int)ceil($total / 50), 'items' => array_map(fn($r) => ['at' => vsdMsk($r['created_at']), 'who' => vsdShortName((string)$r['name']), 'role' => (string)$r['role'], 'what' => (string)$r['action'], 'target' => (string)$r['target']], $rows)]);
    case 'shop_queue': vsdNeed($A, 'shop');
        vslOk(['tiles' => [['t' => 'Новые заказы', 'n' => (int)vsdOne(VSDASH_BADGE_SQL['shop_orders']), 's' => 'shop_orders'], ['t' => 'Возвраты и споры', 'n' => (int)vsdOne(VSDASH_BADGE_SQL['shop_disputes']), 's' => 'shop_disputes', 'tone' => 'wait'],
            ['t' => 'Товары на проверке', 'n' => (int)vsdOne(VSDASH_BADGE_SQL['shop_moder']), 's' => 'shop_moder', 'tone' => 'wait']], 'items' => []]);   // строки — полный раздел пакета 55
    case 'access': vsdOwnerArea($A, 'access', true);
        vslOk(vsdAccessInfo($A) + ['email_owner' => vsdSet('email_owner'), 'email_accountant' => vsdSet('email_accountant'), 'oa_days' => (int)vsdSet('oa_days'), 'anchored' => vsdAnchorEmail('owner') !== '']);
    case 'view_as': vslRate('dash_viewas', $A['id'], 30, 3600); vsdViewAsStart($A, $str('role', 16)); vslOk(['ok' => true]);   // 17.10: только Владелец
    case 'view_as_stop': vsdViewAsStop($A); vslOk(['ok' => true]);
    case 'access_save': vsdOwnerArea($A, 'access', true); vslRate('dash_access', $A['id'], 20, 3600); vslOk(vsdSetSave($A, $in, $in['password'] ?? null));
    case 'code_send': $sc = $str('scope', 12); if (!isset(VSDASH_SCOPES[$sc])) vslErr(422, 'BAD_SCOPE'); vslOk(vsdCodeSend($A, $sc));
    case 'code_check': $sc = $str('scope', 12); if (!isset(VSDASH_SCOPES[$sc])) vslErr(422, 'BAD_SCOPE'); vslRate('dash_code_chk', $A['id'], 20, 900); vslOk(vsdCodeCheck($A, $sc, $str('code', 6)));
    case 'owner_audit': case 'owner_csv': case 'owner_verify':
        vsdOwnerArea($A, 'owner_audit', true);                                                       // для других ролей раздела «не существует» + письмо Владельцу
        vsdGate($A, 'journal');
        if (vsdSet('oa_on') !== '1') vslOk(['off' => true, 'items' => [], 'total' => 0, 'pages' => 0]);
        $f = ['admin' => (int)($_GET['admin'] ?? 0), 'section' => $str('section', 32), 'action' => $str('act', 16), 'from' => $str('from', 10), 'to' => $str('to', 10)];
        if ($action === 'owner_verify') vslOk(vsdOAVerify());
        if ($action === 'owner_csv') { vsdOA($A, 'owner_audit', 'export', 'Выгрузка журнала CSV'); vsdOACsv($f); }
        vslOk(vsdOAQuery($f, (int)($_GET['page'] ?? 1)));
    case 'fin_summary': vsdFinanceEnter($A, 'fin_summary', true); vslOk(vsdFinSummary());
    case 'fin_exit': vsdFinanceExit($A); vslOk(['ok' => true]);
    case 'fin_grant': vsdOwnerArea($A, 'fin_who', true); $gid = vslId($in['id'] ?? ''); vsdFinGrant($A, $gid, (int)($in['hours'] ?? 0)); vslOk(['ok' => true]);
    case 'fin_who':                                                                                  // «Кто что делал» — только Владелец (фильтр: человек, даты, подпункт)
        vsdOwnerArea($A, 'fin_who', true);
        vsdFinanceEnter($A, 'fin_who', true);
        $keys = array_merge(vsdFinanceKeys(), ['finance', 'confirm']);
        $sec = $str('section', 32); if ($sec !== '' && !in_array($sec, $keys, true)) $sec = '';
        $w = ['o.section IN (' . implode(',', array_fill(0, count($keys), '?')) . ')']; $p = $keys;
        if ($sec !== '') { $w[] = 'o.section = ?'; $p[] = $sec; }
        if (($ad = (int)($_GET['admin'] ?? 0)) > 0) { $w[] = 'o.admin_id = ?'; $p[] = $ad; }
        foreach (['from' => '>=', 'to' => '<'] as $k => $op) { $dv = $str($k, 10); if (preg_match('/^\d{4}-\d{2}-\d{2}$/', $dv)) { $w[] = 'o.at ' . $op . ' ?' . ($k === 'to' ? ' + INTERVAL 1 DAY' : ''); $p[] = $dv . ' 00:00:00'; } }
        $st = vsdDb()->prepare('SELECT o.*, a.name who FROM vs_dash_owner_audit o LEFT JOIN ' . VSDASH_ADMIN_TBL . ' a ON a.id = o.admin_id WHERE ' . implode(' AND ', $w) . ' ORDER BY o.id DESC LIMIT 200');
        $st->execute($p);
        $grant = [];                                                                                 // sec1710: допуска Администратора в «Финансы» больше нет
        vslOk(['setup' => vsdSet('setup_mode') === '1', 'grants' => array_map(fn($g) => ['admin_id' => (int)$g['admin_id'], 'until' => vsdMsk($g['until_at'])], $grant),
            'items' => array_map(fn($r) => ['id' => (int)$r['id'], 'at' => vsdMsk($r['at'], 'd.m.Y H:i:s'), 'who' => vsdShortName((string)$r['who']), 'role' => (string)$r['role'], 'ip' => (string)$r['ip_mask'], 'device' => (string)$r['device'],
            'section' => (string)$r['section'], 'action' => (string)$r['action'], 'target' => (string)$r['target'], 'before' => $r['before_json'] ? json_decode((string)$r['before_json'], true) : null, 'after' => $r['after_json'] ? json_decode((string)$r['after_json'], true) : null, 'hash' => substr((string)$r['hash'], 0, 12)], $st->fetchAll(PDO::FETCH_ASSOC))]);
    case 'fin_log':                                                                                 // «Журнал финансовых действий»: события пунктов «Финансов» (журнал Владельца, пишется всегда)
        vsdFinanceEnter($A, 'fin_log', true);
        $keys = array_merge(vsdFinanceKeys(), ['finance', 'confirm']); $in_ = implode(',', array_fill(0, count($keys), '?'));
        $wh = $A['role'] === 'owner' ? '' : ' AND o.admin_id = ' . (int)$A['id'];                       // Бухгалтер видит свои действия, Владелец — все
        $st = vsdDb()->prepare("SELECT o.*, a.name who FROM vs_dash_owner_audit o LEFT JOIN " . VSDASH_ADMIN_TBL . " a ON a.id = o.admin_id WHERE o.section IN ($in_)$wh ORDER BY o.id DESC LIMIT 100");
        $st->execute($keys);
        vslOk(['items' => array_map(fn($r) => ['at' => vsdMsk($r['at'], 'd.m.Y H:i:s'), 'who' => vsdShortName((string)$r['who']), 'role' => (string)$r['role'], 'ip' => (string)$r['ip_mask'], 'device' => (string)$r['device'],
            'section' => (string)$r['section'], 'action' => (string)$r['action'], 'target' => (string)$r['target'], 'before' => $r['before_json'] ? json_decode((string)$r['before_json'], true) : null, 'after' => $r['after_json'] ? json_decode((string)$r['after_json'], true) : null], $st->fetchAll(PDO::FETCH_ASSOC))]);
    case 'legacy_list': vsdNeed($A, 'legacy');
        $__lgSc = $str('screen', 24);
        // PATCH 2026-11-13: экраны из VSDASH_KIT — возвращаем пустой 200 вместо 409 (JS-страховка)
        if (defined('VSDASH_KIT') && isset(VSDASH_KIT[$__lgSc])) vslOk(['total'=>0, 'pages'=>0, 'items'=>[]]);
        vslOk(vsdLegacyList($__lgSc, $_GET));
    case 'legacy_toggle': vsdNeed($A, 'legacy_w'); vsdLegacyToggle($A, $str('screen', 24), vslId($in['id'] ?? ''), !empty($in['on'])); vslOk(['ok' => true]);
    case 'legacy_save': vsdNeed($A, 'legacy_w'); vslOk(['ok' => true, 'id' => vsdLegacySave($A, $str('screen', 24), (int)($in['id'] ?? 0), (array)($in['data'] ?? []))]);
    case 'legacy_delete': vsdNeed($A, 'legacy_w'); vsdLegacyDelete($A, $str('screen', 24), vslId($in['id'] ?? '')); vslOk(['ok' => true]);
    case 'legacy_action': case 'legacy_form': case 'legacy_form_save': case 'legacy_form_action':
        vslErr(409, 'USE_OLD', 'Этот экран пока сохраняется в прежнем виде');                        // ключи/пароли/массовые действия — старые обработчики (этап 2 — по одному)
}
vslErr(404, 'NOT_FOUND');
