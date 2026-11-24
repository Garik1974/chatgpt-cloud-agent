<?php
/**
 * ВикСейл — пакет 38 v1.2: API раздела «Контент сайта → Помощь и обращения» (59). Маршрут /api/v7/admin/helpdesk?action=…
 *  GET  summary | tickets(&queue&status&mine&late&q&page) | ticket(&id) | suggest(&id) | kb(&q) | templates | settings | report(&days) | journal(&page) | agents
 *  POST JSON (+ X-CSRF-Token): take {id} | assign {id, to} | status {id, status} | priority {id, priority} | link {id, ad_id?, order_id?}
 *       reply {id, body, status, tpl?, ai?} | note {id, body} | tpl_save {id?, code, title, queue, body, is_active} | tpl_del {id}
 *       flag_save {name, on} | sla_save {queue, priority, hours} | agents_save {ids} | reopen_days {value}
 * Доступ: вход + роль + код входа (vsdAdmin/vsdGate 59). Работают с обращениями: Владелец, Администратор, Поддержка; Редактор — только шаблоны и база знаний (без текстов обращений).
 * Настройки (сроки, выключатели, кто принимает обращения) — Владелец и Администратор. Денег в разделе нет: «Оплата» — только очередь, суммы — в «Финансах».
 * Персональные данные: e-mail гостя показывается маской; полный — только Владельцу/Администратору кнопкой «Показать» (запись в журнал Владельца).
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashContentRead.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
if (!in_array($A['role'], ['owner', 'admin', 'support', 'editor'], true)) vslErr(404, 'NOT_FOUND', 'Страница не найдена');
vsdGate($A, 'login');
$GET = ['summary', 'tickets', 'ticket', 'suggest', 'kb', 'templates', 'settings', 'report', 'journal', 'agents', 'email'];
$POST = ['take', 'assign', 'status', 'priority', 'link', 'reply', 'note', 'tpl_save', 'tpl_del', 'flag_save', 'sla_save', 'agents_save', 'reopen_days'];
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('hd38_' . ($isGet ? 'r' : 'w'), (int)$A['id'], $isGet ? 900 : 200, 600);
$edit = in_array($A['role'], ['owner', 'admin'], true);
$work = $edit || $A['role'] === 'support';                                                          // работа с обращениями
$need = function (bool $ok, string $msg = 'Это действие доступно Владельцу и Администратору') { if (!$ok) vslErr(403, 'FORBIDDEN', $msg); };
if (!$work && !in_array($action, ['summary', 'templates', 'tpl_save', 'tpl_del', 'kb', 'settings'], true)) vslErr(403, 'FORBIDDEN', 'Редактор видит только шаблоны ответов и базу знаний');
$in = $isGet ? [] : vslInput(['POST']);
if (!$isGet) vslErr(503, 'MODULE_WRITE_NOT_READY', VsDashContentRead::WRITE_REASON);
$id = fn() => vslId($in['id'] ?? ($_GET['id'] ?? 0));
$msk = fn(?string $u) => $u ? (new DateTimeImmutable($u, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'))->format('d.m.Y H:i') : null;
$maskMail = fn(?string $e) => VsDashContentRead::maskMail($e);
$left = fn(?string $due) => $due ? (int)floor(((new DateTimeImmutable($due, new DateTimeZone('UTC')))->getTimestamp() - time()) / 60) : null;   // минут до срока (минус — просрочено)
$T = fn(int $tid) => VsDashContentRead::q('SELECT id, ticket_no, created_at, user_id, email, topic, sub, queue, priority, body, ad_id, link_order_id, from_article, from_bot, automod, status, answer, answered_at, admin_id, assignee_id, due_at, first_reply_at, legal_hold, rating, rating_note FROM vs_help_tickets WHERE id = ?', [$tid])->fetch(PDO::FETCH_ASSOC) ?: vslErr(404, 'NOT_FOUND', 'Обращение не найдено');

switch ($action) {
    case 'summary': {
        $c = VsDashContentRead::q("SELECT status, COUNT(*) FROM vs_help_tickets GROUP BY status")->fetchAll(PDO::FETCH_KEY_PAIR);
        vslOk(['counts' => array_map('intval', $c), 'role' => $A['role'], 'edit' => $edit, 'work' => $work, 'me' => (int)$A['id'],
            'late' => (int)VsDashContentRead::q("SELECT COUNT(*) FROM vs_help_tickets WHERE status IN ('new','open') AND first_reply_at IS NULL AND due_at < UTC_TIMESTAMP()")->fetchColumn(),
            'soon' => (int)VsDashContentRead::q("SELECT COUNT(*) FROM vs_help_tickets WHERE status IN ('new','open') AND first_reply_at IS NULL AND due_at BETWEEN UTC_TIMESTAMP() AND UTC_TIMESTAMP() + INTERVAL 2 HOUR")->fetchColumn(),
            'mine' => (int)VsDashContentRead::q("SELECT COUNT(*) FROM vs_help_tickets WHERE assignee_id = ? AND status IN ('new','open','wait_user')", [(int)$A['id']])->fetchColumn(),
            'rating' => VsDashContentRead::average(VsDashContentRead::q('SELECT AVG(rating) FROM vs_help_tickets WHERE rated_at > UTC_TIMESTAMP() - INTERVAL 30 DAY')->fetchColumn(), 1),
            'settings' => VsDashContentRead::settings(), 'capabilities' => VsDashContentRead::capabilities()]);
    }
    case 'tickets': {
        $w = []; $a = [];
        $qu = vslGet('queue', ['', 'support', 'billing', 'moderation'], ''); if ($qu !== '') { $w[] = 'queue = ?'; $a[] = $qu; }
        $s = vslGet('status', ['', 'active', 'new', 'open', 'wait_user', 'answered', 'closed'], 'active');
        if ($s === 'active') $w[] = "status IN ('new','open','wait_user')"; elseif ($s !== '') { $w[] = 'status = ?'; $a[] = $s; }
        if (vslGet('mine') === '1') { $w[] = 'assignee_id = ?'; $a[] = (int)$A['id']; }
        if (vslGet('late') === '1') $w[] = "status IN ('new','open') AND first_reply_at IS NULL AND due_at < UTC_TIMESTAMP()";
        $qq = vslText($_GET['q'] ?? '', 40);
        if ($qq !== '') { if (preg_match('/^[A-Z]{1,3}-?\d{3,9}$/i', $qq)) { $w[] = 'ticket_no = ?'; $a[] = strtoupper($qq); } else { $w[] = 'body LIKE ?'; $a[] = '%' . addcslashes($qq, '%_\\') . '%'; } }
        $page = max(1, min(10000, (int)vslGet('page', null, '1'))); $per = 25;
        $rows = VsDashContentRead::q('SELECT id, ticket_no, created_at, user_id, (email IS NOT NULL) guest, topic, sub, queue, priority, LEFT(body, 160) preview, automod, status, assignee_id, due_at, first_reply_at, rating, ad_id, link_order_id
            FROM vs_help_tickets' . ($w ? ' WHERE ' . implode(' AND ', $w) : '') . " ORDER BY (status IN ('new','open')) DESC, priority, COALESCE(due_at, created_at) LIMIT " . ($per + 1) . ' OFFSET ' . (($page - 1) * $per), $a)->fetchAll(PDO::FETCH_ASSOC);
        foreach ($rows as &$r) { $r['left'] = $r['first_reply_at'] ? null : $left($r['due_at']); $r['created_at'] = $msk($r['created_at']); $r['due_at'] = $msk($r['due_at']); $r['preview'] = VsDashContentRead::mask((string)$r['preview']); }
        unset($r);
        vslOk(['items' => array_slice($rows, 0, $per), 'more' => count($rows) > $per]);
    }
    case 'ticket': {
        $t = $T($id());
        $msgs = VsDashContentRead::q('SELECT author, admin_id, body, tpl_code, ai_used, created_at FROM vs_help_ticket_msgs WHERE ticket_id = ? ORDER BY id LIMIT 500', [(int)$t['id']])->fetchAll(PDO::FETCH_ASSOC);
        foreach ($msgs as &$m) $m['created_at'] = $msk($m['created_at']); unset($m);
        $log = VsDashContentRead::q('SELECT role, act, note, created_at FROM vs_help_desk_log WHERE ticket_id = ? ORDER BY id DESC LIMIT 20', [(int)$t['id']])->fetchAll(PDO::FETCH_ASSOC);
        foreach ($log as &$l) $l['created_at'] = $msk($l['created_at']); unset($l);
        $out = ['id' => (int)$t['id'], 'no' => $t['ticket_no'], 'created' => $msk($t['created_at']), 'queue' => $t['queue'], 'topic' => $t['topic'], 'sub' => $t['sub'], 'priority' => (int)$t['priority'],
            'status' => $t['status'], 'body' => (string)$t['body'], 'email' => $maskMail($t['email']), 'guest' => $t['email'] !== null, 'user_id' => $t['user_id'] ? (int)$t['user_id'] : null,
            'ad_id' => $t['ad_id'] ? (int)$t['ad_id'] : null, 'order_id' => $t['link_order_id'] ? (int)$t['link_order_id'] : null, 'from_article' => $t['from_article'], 'from_bot' => (bool)$t['from_bot'],
            'automod' => $t['automod'], 'assignee' => $t['assignee_id'] ? (int)$t['assignee_id'] : null, 'due' => $msk($t['due_at']), 'left' => $t['first_reply_at'] ? null : $left($t['due_at']),
            'first_reply' => $msk($t['first_reply_at']), 'answer' => $t['answer'], 'rating' => $t['rating'] ? (int)$t['rating'] : null, 'rating_note' => $t['rating_note'], 'legal_hold' => (bool)$t['legal_hold']];
        VsDashContentRead::audit($A, 'help', 'Обращение №' . (int)$t['id']);
        vslOk(['ticket' => $out, 'msgs' => $msgs, 'log' => $log, 'related' => VsDashContentRead::related($t), 'kb' => VsDashContentRead::flag('kb_suggest') ? VsDashContentRead::kb((string)$t['body']) : []]);
    }
    case 'email': case 'suggest': vslErr(503, 'MODULE_ACTION_NOT_READY', 'Эта операция пока недоступна. ' . VsDashContentRead::WRITE_REASON);
    case 'kb': vslOk(['items' => VsDashContentRead::kb(vslText($_GET['q'] ?? '', 300), 5)]);
    case 'templates': vslOk(['items' => VsDashContentRead::q('SELECT id, code, title, queue, body, is_active, used FROM vs_help_reply_tpl ORDER BY sort_order, id')->fetchAll(PDO::FETCH_ASSOC), 'vars' => ['{номер}', '{имя_раздела}', '{ссылка_помощь}', '{срок}']]);
    case 'settings': vslOk(['settings' => VsDashContentRead::settings(), 'edit' => $edit]);
    case 'agents': {                                                                                // сотрудники 59: таблица админов сайта (VSDASH_ADMIN_TBL) + роли vs_admin_roles; наружу — только короткое имя и роль
        $rows = [];
        try { $rows = VsDashContentRead::q('SELECT a.id, a.name, r.role FROM ' . VSDASH_ADMIN_TBL . " a JOIN vs_admin_roles r ON r.admin_id = a.id WHERE r.role IN ('owner','admin','support') ORDER BY a.id")->fetchAll(PDO::FETCH_ASSOC); } catch (Throwable $e) { }
        $rows = array_map(fn($r) => ['id' => (int)$r['id'], 'name' => function_exists('vsdShortName') ? vsdShortName((string)$r['name']) : mb_substr((string)$r['name'], 0, 40), 'role' => (string)$r['role']], $rows);
        vslOk(['items' => $rows, 'me' => (int)$A['id']]);
    }
    case 'report': vslOk(VsDashContentRead::report((int)vslGet('days', null, '30')));
    case 'journal': {
        $page = max(1, min(10000, (int)vslGet('page', null, '1')));
        $rows = VsDashContentRead::q('SELECT ticket_id, role, act, note, created_at FROM vs_help_desk_log ORDER BY id DESC LIMIT 51 OFFSET ' . (($page - 1) * 50))->fetchAll(PDO::FETCH_ASSOC);
        foreach ($rows as &$r) $r['created_at'] = $msk($r['created_at']); unset($r);
        vslOk(['items' => array_slice($rows, 0, 50), 'more' => count($rows) > 50]);
    }
}
vslErr(404, 'NOT_FOUND');
