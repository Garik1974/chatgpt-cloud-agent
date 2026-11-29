<?php
/**
 * ВикСейл — общий центр уведомлений пакета 53, доступ через действующее ядро админки.
 * GET list (&since=ID); POST read {ids:[...]} | {all:true}; POST settings — только Владелец.
 * Это уведомления vs_admin_notify, не отдельный раздел тревог пакета 62.
 */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';
header('X-Robots-Tag: noindex, nofollow');
header('Cache-Control: no-store');
header('X-Frame-Options: SAMEORIGIN');
header('Referrer-Policy: same-origin');
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
vsdGate($A, 'login');

$action = vslGet('action', ['list', 'read', 'settings'], '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$method = (string)($_SERVER['REQUEST_METHOD'] ?? 'GET');
if ($method !== ($action === 'list' ? 'GET' : 'POST')) vslErr(405, 'METHOD');

// Пакет 59 называет роль moderator, а центр 53 хранит адресатов как moder.
// Остальные неподдерживаемые роли не передаются в legacy fallback «owner».
$role = ($A['role'] ?? '') === 'moderator' ? 'moder' : (string)($A['role'] ?? '');
if (!in_array($role, VSAN_ROLES, true)) vslErr(403, 'FORBIDDEN');

$since = 0;
$all = false;
$ids = [];
$in = [];
if ($action === 'list') {
    vslRate('adm_notify', (int)$A['id'], 400, 3600);
    $sinceRaw = vslGet('since', null, '');
    $since = ctype_digit($sinceRaw) ? (int)$sinceRaw : 0;
} else {
    // vsdAdmin() уже применяет vsdViewAs; сохраняем явный запрет на запись для этого результата.
    if (!empty($A['view_as'])) vslErr(403, 'VIEW_ONLY', 'В режиме просмотра действия отключены');
    $in = vslInput(['POST']);
    if ($action === 'settings') {
        if ($role !== 'owner') vslErr(403, 'FORBIDDEN', 'Настройки уведомлений меняет только Владелец');
        vslRate('adm_notify_set', (int)$A['id'], 20, 3600);
        if (!is_string($in['email_to'] ?? null)) vslErr(422, 'BAD_EMAIL', 'Проверьте адрес почты');
    } else {
        if (array_key_exists('all', $in) && !is_bool($in['all'])) vslErr(400, 'BAD_INPUT');
        $all = ($in['all'] ?? false) === true;
        if (!$all) $ids = vslIds($in['ids'] ?? [], 200);
    }
}

try {
    if ($action === 'list') {
        $out = vsAdminNotifyList((int)$A['id'], $role, $since);
    } elseif ($action === 'settings') {
        // Существующий контракт старого колокольчика. Сохранение не отправляет сообщений.
        $out = vsAdminNotifySave($in, (int)$A['id']);
    } else {
        if ($all) {
            vsAdminNotifyReadAll((int)$A['id'], $role);
        } else {
            // Чужие ID не отмечаются; для проверки доступа выбираются только номера, без содержимого.
            $marks = implode(',', array_fill(0, count($ids), '?'));
            $st = vsanDb()->prepare('SELECT id FROM vs_admin_notify WHERE JSON_CONTAINS(roles_json, JSON_QUOTE(?)) AND id IN (' . $marks . ')');
            $st->execute(array_merge([$role], $ids));
            $allowedIds = $st->fetchAll(PDO::FETCH_COLUMN);
            if ($allowedIds) vsAdminNotifyRead((int)$A['id'], $allowedIds);
        }
        $out = ['ok' => true];
    }
} catch (VslFail $e) {
    throw $e;
} catch (Throwable $e) {
    error_log('admin notify API: ' . get_class($e));
    vslErr(500, 'SERVER', 'Не получилось загрузить или обновить уведомления. Попробуйте ещё раз');
}
if ($action === 'settings' && isset($out['error'])) vslErr(422, (string)$out['error'], 'Проверьте адрес почты');
vslOk($out);
