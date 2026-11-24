<?php
/**
 * ВикСейл — пакет 38 v1.2: API раздела «Контент сайта → Пресса и партнёры» (59). Маршрут /api/v7/admin/pressadm?action=…
 *  GET  summary | press | partners | requests(&status&page) | stats(&days) | journal(&page)
 *  POST JSON (+ X-CSRF-Token): press_save {…} | press_toggle {id, on} | press_order {ids[]} | press_delete {id}
 *       partner_save {…} | partner_toggle {id, on} | partner_order {ids[]} | partner_delete {id}
 *       request_status {id, status} | request_to_partner {id}
 *  POST multipart (+ X-CSRF-Token): logo {obj: press|partner, id, file} — логотип/обложка через «щит загрузок»
 * Доступ: Владелец, Администратор, Редактор (vsdAdmin/vsdGate 59). Удаление и рекламные карточки (erid) — Владелец и Администратор.
 * Заявки партнёров содержат персональные данные (имя, e-mail) — видят Владелец и Администратор; Редактор — только компанию и тему.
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
if (!in_array($A['role'], ['owner', 'admin', 'editor'], true)) vslErr(404, 'NOT_FOUND', 'Страница не найдена');
vsdGate($A, 'login');
$GET = ['summary', 'press', 'partners', 'requests', 'stats', 'journal'];
$POST = ['press_save', 'press_toggle', 'press_order', 'press_delete', 'partner_save', 'partner_toggle', 'partner_order', 'partner_delete', 'request_status', 'request_to_partner'];
$action = vslGet('action', array_merge($GET, $POST, ['logo']), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('pr38_' . ($isGet ? 'r' : 'w'), (int)$A['id'], $isGet ? 600 : 120, 600);
$edit = in_array($A['role'], ['owner', 'admin'], true);
$need = function (bool $ok, string $msg = 'Это действие доступно Владельцу и Администратору') { if (!$ok) vslErr(403, 'FORBIDDEN', $msg); };
$date = fn($v) => is_string($v) && preg_match('/^\d{4}-\d{2}-\d{2}$/', $v) ? $v : null;
$Q = fn(string $sql, array $a = []) => VsDashContentRead::q($sql, $a);

if ($action === 'logo') {
    if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');
    vslErr(503, 'MODULE_WRITE_NOT_READY', VsDashContentRead::WRITE_REASON);
}
$in = $isGet ? [] : vslInput(['POST']);
if (!$isGet) vslErr(503, 'MODULE_WRITE_NOT_READY', VsDashContentRead::WRITE_REASON);
switch ($action) {
    case 'summary': vslOk(['role' => $A['role'], 'edit' => $edit, 'capabilities' => VsDashContentRead::capabilities(),
        'press' => (int)$Q('SELECT COUNT(*) FROM vs_press_posts WHERE is_published = 1')->fetchColumn(), 'partners' => (int)$Q('SELECT COUNT(*) FROM vs_partners WHERE is_visible = 1')->fetchColumn(),
        'requests_new' => (int)$Q("SELECT COUNT(*) FROM vs_partner_requests WHERE status = 'new'")->fetchColumn(),
        'clicks_30' => (int)$Q('SELECT COALESCE(SUM(clicks), 0) FROM vs_press_clicks WHERE day > CURDATE() - INTERVAL 30 DAY')->fetchColumn()]);
    case 'press': {
        $rows = $Q("SELECT id, slug, kind, title, `lead`, media_name, media_url, logo_file, body, links, tags, is_pinned, sort_order, is_published, published_at, show_from, show_to, views, clicks FROM vs_press_posts ORDER BY is_pinned DESC, sort_order, COALESCE(published_at, '9999-12-31') DESC")->fetchAll(PDO::FETCH_ASSOC);
        foreach ($rows as &$r) { $r['body'] = json_decode((string)$r['body'], true) ?: []; $r['links'] = json_decode((string)$r['links'], true) ?: []; $r['logo'] = $r['logo_file'] ? VsDashContentRead::UP_PRESS . $r['logo_file'] : null; unset($r['logo_file']); }
        unset($r); vslOk(['items' => $rows]);
    }
    case 'partners': {
        $rows = $Q('SELECT id, name, kind, descr, url, logo_file, is_ad, erid, is_visible, show_from, show_to, sort_order, pd_transfer, views, clicks FROM vs_partners ORDER BY sort_order, id')->fetchAll(PDO::FETCH_ASSOC);
        foreach ($rows as &$r) { $r['logo'] = $r['logo_file'] ? VsDashContentRead::UP_PARTNERS . $r['logo_file'] : null; unset($r['logo_file']); } unset($r);
        vslOk(['items' => $rows, 'kinds' => VsDashContentRead::KINDS]);
    }
    case 'requests': {
        $s = vslGet('status', ['', 'new', 'replied', 'declined'], ''); $page = max(1, min(10000, (int)vslGet('page', null, '1')));
        $rows = $Q('SELECT id, created_at, kind, company, name, email, site, LEFT(body, 400) body, (file_name IS NOT NULL) has_file, status FROM vs_partner_requests' . ($s ? ' WHERE status = ?' : '') . ' ORDER BY created_at DESC LIMIT 26 OFFSET ' . (($page - 1) * 25), $s ? [$s] : [])->fetchAll(PDO::FETCH_ASSOC);
        foreach ($rows as &$r) { $r['created_at'] = vslMsk($r['created_at'], 'd.m.Y H:i'); if (!$edit) { $r['name'] = mb_substr((string)$r['name'], 0, 1) . '•••'; $r['email'] = '•••'; $r['body'] = ''; $r['redacted'] = true; } } unset($r);
        VsDashContentRead::audit($A, 'press', 'Заявки партнёров, стр. ' . $page);
        vslOk(['items' => array_slice($rows, 0, 25), 'more' => count($rows) > 25]);
    }
    case 'stats': vslOk(VsDashContentRead::stats((int)vslGet('days', null, '30')));
    case 'journal': {
        $page = max(1, min(10000, (int)vslGet('page', null, '1')));
        $rows = $Q('SELECT role, act, note, created_at FROM vs_press_log ORDER BY id DESC LIMIT 51 OFFSET ' . (($page - 1) * 50))->fetchAll(PDO::FETCH_ASSOC);
        foreach ($rows as &$r) $r['created_at'] = vslMsk($r['created_at'], 'd.m.Y H:i'); unset($r);
        vslOk(['items' => array_slice($rows, 0, 50), 'more' => count($rows) > 50]);
    }
}
vslErr(404, 'NOT_FOUND');
