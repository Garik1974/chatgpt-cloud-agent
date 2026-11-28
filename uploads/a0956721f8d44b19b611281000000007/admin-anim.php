<?php
/**
 * ВикСейл — пакет 67 (+59). API раздела админки «Анимация»: /api/v7/admin/anim?action=…  (маршрут — как у остальных /api/v7/admin/*)
 *  GET  state                                   — owner, editor, admin, accountant: всё для экрана (боксы, праздники, медиатека, акции, история)
 *  POST master {on} | cap_save {cap} | box_save {box} | box_toggle {id,on} | box_delete {id} | event_save {ev} | slot_save {ev,media}
 *       — owner, editor, admin (только в наладке)
 *  POST media_upload (multipart: file, name, folder, tags) — те же; через общий щит загрузок
 *  POST media_approve {id} — только owner;  media_delete {id} — owner, editor, admin(наладка)
 *  POST promo_save {promo} — с ВикКойнами: owner/accountant (+ код из письма при включении); без ВикКойнов: + editor, admin(наладка)
 *  POST compose {text} — нейросеть пакета 56 (если подключена); test_link {id} — ссылка «Показать мне» на 15 минут
 * Доступ: сеанс сотрудника + роль (vsdAdmin) + код входа (vsdGate login). Остальным ролям — 404. Ответ — всегда полное состояние (кроме compose/test_link).
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                             // ядро API (АДАПТЕР: путь)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsAdminGuard.php';                               // + VsDashAccess.php, VsDash.php, config59.php
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/anim/VsAnim.php';
foreach (['/lib/ai/VsAi.php', '/lib/alerts/VsAlerts.php', '/lib/VsUploadShield.php'] as $f) if (is_file($_SERVER['DOCUMENT_ROOT'] . $f)) require_once $_SERVER['DOCUMENT_ROOT'] . $f;
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: DENY'); header('Referrer-Policy: same-origin');
if (!vsdOn() || !vsanimOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
$action = vslGet('action', ['state', 'master', 'cap_save', 'box_save', 'box_toggle', 'box_delete', 'event_save', 'slot_save', 'media_upload', 'media_approve', 'media_delete', 'promo_save', 'compose', 'test_link', 'test_preview'], '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, ['state', 'test_preview'], true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('anim_' . ($isGet ? 'r' : ($action === 'compose' ? 'ai' : 'w')), $A['id'], $isGet ? 120 : ($action === 'compose' ? 10 : 40), 600);
vsdGate($A, 'login');
if (!vsanCanView($A)) vslErr(404, 'NOT_FOUND');

try {
    if ($action === 'test_preview') {
        // Те же проверенные vsdAdmin/vsdGate и права редактирования, что при выдаче ссылки.
        header('Cache-Control: no-store, private'); header('Referrer-Policy: no-referrer');
        $t = $_SERVER['HTTP_X_VS_ANIM_PREVIEW'] ?? '';
        if (!is_string($t) || !vsanPreviewAllowed($A)) vslErr(403, 'FORBIDDEN');
        $cfg = vsanPublicTest($t, $A);
        if ($cfg === null) vslErr(404, 'NOT_FOUND');
        vslOk($cfg);
    }
    if ($isGet) vslOk(vsanState($A));
    $edit = ['master', 'cap_save', 'box_save', 'box_toggle', 'box_delete', 'event_save', 'slot_save', 'media_upload', 'media_delete', 'compose', 'test_link'];
    if (in_array($action, $edit, true) && !vsanCanEdit($A)) vslErr(403, 'FORBIDDEN', 'Менять могут Владелец, Редактор или Администратор в режиме наладки');
    if ($action === 'media_upload') {                                                                // multipart: CSRF — из заголовка, как в 59/«Баннеры»
        $tok = (string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''); if ($tok === '' || !hash_equals((string)($_SESSION['csrf'] ?? ''), $tok)) vslErr(403, 'CSRF');   // АДАПТЕР: ключ CSRF сессии ядра ЛК
        if (!isset($_FILES['file']) || !is_array($_FILES['file'])) vslErr(400, 'BAD_FILE', 'Файл не получен');
        vsanMediaUpload($A, $_FILES['file'], $_POST);
        vslOk(vsanState($A) + ['msg' => 'Загружено. На сайт — после «Утвердить» Владельцем.']);
    }
    $in = vslInput(['POST']);                                                                        // метод + CSRF + JSON
    switch ($action) {
        case 'master':        if (!is_bool($in['on'] ?? null)) vslErr(422, 'BAD_VALUE'); vsanMaster($A, $in['on']); break;
        case 'cap_save':      vsanCapSave($A, is_array($in['cap'] ?? null) ? $in['cap'] : []); break;
        case 'box_save':      if (!is_array($in['box'] ?? null)) vslErr(422, 'BAD_VALUE'); vsanBoxSave($A, $in['box']); break;
        case 'box_toggle':    if (!is_bool($in['on'] ?? null)) vslErr(422, 'BAD_VALUE'); vsanBoxToggle($A, (string)($in['id'] ?? ''), $in['on']); break;
        case 'box_delete':    vsanBoxArchive($A, (string)($in['id'] ?? '')); break;
        case 'event_save':    if (!is_array($in['ev'] ?? null)) vslErr(422, 'BAD_VALUE'); vsanEventSave($A, $in['ev']); break;
        case 'slot_save':     vsanSlotSave($A, (string)($in['ev'] ?? ''), preg_match('/^[a-z0-9]{0,24}$/', (string)($in['media'] ?? '')) ? (string)($in['media'] ?? '') : ''); break;
        case 'media_approve': vsanMediaApprove($A, (string)($in['id'] ?? '')); break;
        case 'media_delete':  vsanMediaDelete($A, (string)($in['id'] ?? '')); break;
        case 'promo_save':    if (!is_array($in['promo'] ?? null)) vslErr(422, 'BAD_VALUE'); vsanPromoSave($A, $in['promo']); break;
        case 'compose':       { $t = vslText($in['text'] ?? '', 1000, true); if (mb_strlen($t) < 15) vslErr(422, 'BAD_VALUE', 'Опишите сценарий подробнее'); vslOk(['fields' => vsanCompose($t)]); }
        case 'test_link':     vslOk(['url' => vsanTestLink($A, (string)($in['id'] ?? ''))]);
    }
    vslOk(vsanState($A) + ['msg' => 'Сохранено']);
} catch (VslFail $e) { throw $e; }                                                                   // свои ошибки ядра ЛК — как есть
catch (Throwable $e) { error_log('admin-anim: ' . get_class($e)); vslErr(500, 'SERVER', 'Не получилось. Попробуйте ещё раз'); }
