<?php
/**
 * ВикСейл — пакет 59. API «умных разделов» нового дашборда: /api/v7/admin/dash-kit?action=…  (маршрут — как у admin-dash.php, см. patch/EDITS, правка «kit»)
 *  GET  list(&screen&q&…&page&sort) | export(&screen&…) | card(&screen&id) | views(&screen)
 *  POST (JSON + X-CSRF-Token): act {screen, act, ids[], reason, value, comment} | save {screen, id, data{}} | note {screen, id, text} | view_save {screen, name, f{}} | view_del {screen, id}
 *  POST uop {screen:'users', op, id, …} — операции карточки пользователя (17.10): warn, restrict, unrestrict, tag, session_end, confirm_ask, alarm_ack, pd_delete (по запросу из «Согласий»), merge, viewas_req/open/end, export_log
 * Доступ: вход в админку + роль на сервере (карта VSDASH_KIT) + код входа (vsdGate). Ответы — только данные. Ошибки — {error:{code,message}} без трассировок.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                             // ядро API (АДАПТЕР: путь)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';                                // + VsDash.php, config59.php
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashKit.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAds.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsCatTree.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsCatTree.php';   // 18.10: белый список категорий для «Входит в»
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE', 'Новый дашборд выключен (dash.enabled)');
if (vsagIsoOn() && (
    parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) !== '/admin2/api/dash-kit'
    || !function_exists('vsdAdminBridgeContext') || !vsdAdminBridgeContext()
)) vslErr(404, 'NOT_FOUND');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
$GET = ['list', 'export', 'card', 'views'];
$POST = ['act', 'save', 'note', 'view_save', 'view_del', 'uop'];                                     // 17.10: uop — операции карточки «Пользователи»
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('kit_' . ($isGet ? 'r' : 'w'), $A['id'], $isGet ? 600 : 180, 600);
if ($action === 'export') vslRate('kit_export', $A['id'], 20, 3600);
vsdGate($A, 'login');
if (!$isGet && vsagIsoOn()) {
    $originHost = (string)($_SERVER['HTTP_HOST'] ?? '');
    $requestOrigin = (string)($_SERVER['HTTP_ORIGIN'] ?? '');
    if (!preg_match('/\A[A-Za-z0-9.-]+(?::[0-9]{1,5})?\z/D', $originHost)
        || !hash_equals('https://' . strtolower($originHost), strtolower($requestOrigin))) {
        vslErr(403, 'ORIGIN');
    }
}
$in = $isGet ? [] : vslInput(['POST']);                                                                 // vslInput проверяет X-CSRF-Token
$screen = vslText($isGet ? ($_GET['screen'] ?? '') : ($in['screen'] ?? ''), 16);

// Production geography uses legacy city IDs and the actual public dictionaries.
if (in_array($screen, ['cities','metro'], true)) {
    require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashGeo.php';
    try {
        vskgNeed($A);
        switch ($action) {
            case 'list': vslOk(vskgList($A,$screen,$_GET));
            case 'export': vslOk(vskgList($A,$screen,$_GET,true));
            case 'card': vslOk(vskgCard($A,$screen,vskgId($_GET['id']??'')));
            case 'views': vslOk(vskViews($A,$screen));
            case 'act': vslOk(vskgAct($A,$screen,vskgText($in['act']??'',16,true),$in));
            case 'save':
                if (!is_array($in['data']??null)) vskgError(422,'BAD_INPUT','Проверьте поля формы');
                $id=($in['id']??0); $id=($id===0||$id==='0')?0:vskgId($id);
                vslOk(vskgSave($A,$screen,$id,$in['data']));
            case 'note': vslOk(vskgNote($A,$screen,vskgId($in['id']??''),vskgText($in['text']??'',1000,true)));
            case 'view_save':
                if (!is_array($in['f']??null)) vskgError(422,'BAD_FILTER','Проверьте фильтры');
                vskgViewSave($A,$screen,vskgText($in['name']??'',40,true),$in['f']); vslOk(['ok'=>true]);
            case 'view_del': vskViewDel($A,vskgId($in['id']??'')); vslOk(['ok'=>true]);
            default: vskgError(422,'BAD_ACTION','Такого действия нет');
        }
    } catch (VskGeoException $error) {
        vslErr($error->httpStatus,$error->errorCode,$error->getMessage());
    } catch (DomainException $error) {
        vslErr(409,'CITY_UNAVAILABLE','Населённый пункт уже изменился или недоступен. Обновите список');
    } catch (PDOException $error) {
        error_log('VikSale geography: database operation failed');
        vslErr(503,'GEO_DATABASE','Не удалось загрузить или сохранить справочник. Обновите список перед повторной попыткой');
    }
    vslErr(404,'NOT_FOUND');
}

// The first schema-adapted kit section is advertisements. Other modules remain pending.
if (vsagIsoOn() && $screen === 'ads') {
    try {
        switch ($action) {
            case 'list': vslOk(vskaList($A, $_GET));
            case 'export': vslOk(vskaList($A, $_GET, true));
            case 'card': vslOk(vskaCard($A, vskaId($_GET['id'] ?? '')));
            case 'views': vslOk(vskaViews($A));
            case 'act': vslOk(vskaAct($A, vskaText($in['act'] ?? '', 16), $in));
            case 'note': vslOk(vskaNote($A, vskaId($in['id'] ?? ''), vskaText($in['text'] ?? '', 1000, true)));
            case 'view_save':
                if (!is_array($in['f'] ?? null)) vslErr(422, 'BAD_FILTER', 'Проверьте параметры фильтра');
                vskaViewSave($A, vskaText($in['name'] ?? '', 40), $in['f']); vslOk(['ok' => true]);
            case 'view_del': vskaViewDel($A, vskaId($in['id'] ?? '')); vslOk(['ok' => true]);
            default: vslErr(409, 'READ_ONLY', 'Это действие недоступно для объявлений');
        }
    } catch (PDOException $error) {
        error_log('VikSale ads: database operation failed');
        vslErr(503, 'ADS_DATABASE', 'Не удалось загрузить или сохранить объявления. Попробуйте ещё раз');
    }
    vslErr(404, 'NOT_FOUND');
}
/* PATCH: белый список рабочих экранов. 2026-11-18: добавлены pages/pagecats/countries/metro —
   таблицы созданы (DDL), данные заполнены, экраны описаны в VsDashKit и работают. */
if (vsagIsoOn() && !in_array($screen, ['users', 'reviews', 'adfields', 'adcats',
                                        'pages', 'pagecats', 'countries', 'cities', 'metro'], true)) {
    vslErr(503, 'SCREEN_PENDING', 'Этот раздел ещё подключается к рабочей базе');
}
switch ($action) {
    case 'list':   vslOk(vskList($A, $screen, $_GET));
    case 'export': vslOk(vskList($A, $screen, $_GET, true));
    case 'card':   vslOk(vskCard($A, $screen, vslId($_GET['id'] ?? '')));
    case 'views':  vslOk(vskViews($A, $screen));
    case 'act':    vslOk(vskAct($A, $screen, vslText($in['act'] ?? '', 16), $in));
    case 'save':   vslOk(['ok' => true, 'id' => vskSave($A, $screen, max(0, (int)($in['id'] ?? 0)), is_array($in['data'] ?? null) ? $in['data'] : [])]);
    case 'note':   vslOk(vskNote($A, $screen, vslId($in['id'] ?? ''), (string)($in['text'] ?? '')));
    case 'view_save': vskViewSave($A, $screen, (string)($in['name'] ?? ''), is_array($in['f'] ?? null) ? $in['f'] : []); vslOk(['ok' => true]);
    case 'view_del':  vskViewDel($A, vslId($in['id'] ?? '')); vslOk(['ok' => true]);
    case 'uop':       vslRate('kit_uop', $A['id'], 120, 600); vslOk(vskUserOp($A, $in));
}
vslErr(404, 'NOT_FOUND');
