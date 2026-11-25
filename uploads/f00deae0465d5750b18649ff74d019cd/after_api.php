<?php
/**
 * ВикСейл — пакет 59. API модуля «Интернет-магазин и Жалобы»: /api/v7/admin/dash-shop?action=…  (маршрут — patch/EDITS_магазин_и_жалобы_17-10.txt, правка S-1)
 *  GET  review_hist(&id) | watchers | home | orders | order(&id) | disputes | dispute(&id) | moder | sellers | seller(&id) | reviews | catalog | docs | rank | flags | log | complaints
 *  POST (JSON + X-CSRF-Token): order_act | dispute_act | moder_act | seller_act | review_act | catalog_act | doc_act | rank_act | flag_set | stage_set | complaint_act | view_save | mail | export | log_mark
 * Доступ: вход + роль (vs_admin_roles) + 2FA + код входа (vsdGate); права — VSDS_CAN (раздел роли не виден → 404). Деньги не отдаются никогда (vsdsOk → vsdsNoMoney).
 * Опасное: прекратить участие продавца, этап магазина, веса ранжирования, новая редакция документа — vsdConfirm (код на почту Владельца).
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                             // ядро API (АДАПТЕР: путь, как в admin-dash.php)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashShop.php';
foreach (['/lib/shop/_shop_lib.php', '/api/v7/_shop_lib.php', '/lib/Complaints.php', '/lib/automod/VsTextGuard.php'] as $f) if (is_file($_SERVER['DOCUMENT_ROOT'] . $f)) require_once $_SERVER['DOCUMENT_ROOT'] . $f;   // АДАПТЕР: 55, «Окно», 32
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin'); header('X-Content-Type-Options: nosniff');
if (!vsdsOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
$GET = ['watchers', 'home', 'orders', 'order', 'disputes', 'dispute', 'moder', 'sellers', 'seller', 'reviews', 'catalog', 'docs', 'rank', 'flags', 'log', 'complaints', 'review_hist'];
$POST = ['order_act', 'dispute_act', 'moder_act', 'seller_act', 'review_act', 'catalog_act', 'doc_act', 'rank_act', 'flag_set', 'stage_set', 'complaint_act', 'view_save', 'mail', 'export', 'log_mark'];
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
if (!$isGet && empty($_SERVER['HTTPS']) && ($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') !== 'https') vslErr(403, 'HTTPS_REQUIRED');
vslRate('shop59_' . ($isGet ? 'r' : 'w'), $A['id'], $isGet ? 900 : 240, 600);
vsdGate($A, 'login');
$in = $isGet ? [] : vslInput(['POST']);                                                               // CSRF + JSON + размер
$g = fn(string $k, int $max = 64) => vslText($_GET[$k] ?? '', $max);
$F = ['view' => $g('view', 20), 'q' => $g('q', 100), 'status' => $g('status', 20), 'del' => $g('del', 10), 'reason' => $g('reason', 12), 'form' => $g('form', 4), 'rating' => $g('rating', 1), 'grp' => $g('grp', 20), 'target' => $g('target', 20), 'kind' => $g('kind', 8), 'checked' => $g('checked', 1), 'who' => $g('who', 10), 'period' => $g('period', 2)];
try {
    switch ($action) {
        case 'watchers': vsdsNeed($A, 'home'); vsdsOk(['items' => vsdsStrictRead(fn() => vsdsWatchers())]);
        case 'home': vsdsNeed($A, 'home'); $h = vsdsStrictRead(function () use ($A) {
            $h = vsdsHome($A); $h['watchers'] = vsdsWatchers(); return $h;
        }); vsdsOk($h);
        case 'orders': vsdsNeed($A, 'orders'); vsdsOk(vsdsOrders($F));
        case 'order': vsdsNeed($A, 'orders'); vsdsOk(vsdsOrder($A, $g('id', 20)));
        case 'disputes': vsdsNeed($A, 'disputes'); vsdsOk(vsdsDisputes($F));
        case 'dispute': vsdsNeed($A, 'disputes'); vsdsOk(vsdsDispute($A, $g('id', 20)));
        case 'moder': vsdsNeed($A, 'moder'); vsdsOk(vsdsModer($F));
        case 'sellers': vsdsNeed($A, 'sellers'); vsdsOk(['items' => vsdsSellers($F), 'team' => vsdsTeam()]);        // team — «Менеджер №…», без ФИО
        case 'seller': vsdsNeed($A, 'sellers'); vsdsOk(vsdsSeller($A, (int)$g('id', 10)) + ['team' => vsdsTeam()]);
        case 'reviews': vsdsNeed($A, 'reviews'); vsdsOk(vsdsReviews($F));
        case 'review_hist': vsdsNeed($A, 'reviews'); vsdsOk(vsdsReviewHist((int)$g('id', 10)));
        case 'catalog': vsdsNeed($A, 'catalog'); vsdsOk(vsdsCatalog());
        case 'docs': vsdsNeed($A, 'docs'); vsdsOk(vsdsDocs());
        case 'rank': vsdsNeed($A, 'rank'); vsdsOk(vsdsRank());
        case 'flags': vsdsNeed($A, 'flags'); vsdsOk(vsdsFlags());
        case 'log': vsdsNeed($A, 'log'); vsdOA($A, 'shop', 'view', 'Журнал магазина'); vsdsOk(vsdsLog2($F, $A));
        case 'complaints': vsdsNeed($A, 'complaints'); vsdsOk(vsdsComplaints($F + ['id' => (int)$g('id', 10)], $A));
        case 'order_act': vsdsNeed($A, 'orders'); vsdsOk(vsdsOrderAct($A, $in));
        case 'dispute_act': vsdsNeed($A, 'disputes'); vsdsOk(vsdsDisputeAct($A, $in));
        case 'moder_act': vsdsNeed($A, 'moder'); vsdsOk(vsdsModerAct($A, $in));
        case 'seller_act': vsdsNeed($A, 'sellers'); vsdsOk(vsdsSellerAct($A, $in));
        case 'review_act': vsdsNeed($A, 'reviews'); vsdsOk(vsdsReviewAct($A, $in));
        case 'catalog_act': vsdsNeed($A, 'catalog'); vsdsOk(vsdsCatalogAct($A, $in));
        case 'doc_act': vsdsNeed($A, 'docs'); vsdsOk(vsdsDocAct($A, $in));
        case 'rank_act': vsdsNeed($A, 'rank'); vsdsOk(vsdsRankAct($A, $in));
        case 'flag_set': vsdsNeed($A, 'flags'); vsdsOk(vsdsFlagSet($A, $in));
        case 'stage_set': vsdsNeed($A, 'flags'); vsdsOk(vsdsStageSet($A, $in));
        case 'complaint_act': vsdsNeed($A, 'complaints'); vsdsOk(vsdsComplaintAct($A, $in));
        case 'log_mark': vsdsNeed($A, 'log'); vsdsOk(vsdsLogMark($A, $in));                              // закладки журнала — в профиль сотрудника
        case 'view_save':                                                                              // сохранённые виды фильтров — в профиль сотрудника (vs_dash_staff.prefs_json)
            $scr = preg_match('/^(shop_[a-z]{3,10}|complaints)$/', (string)($in['screen'] ?? '')) ? $in['screen'] : vslErr(422, 'BAD_SCREEN');
            $views = array_slice(array_values(array_filter((array)($in['views'] ?? []), 'is_array')), 0, 12);
            $clean = array_map(fn($v) => ['t' => vslText((string)($v['t'] ?? ''), 40), 'f' => array_map(fn($x) => vslText((string)$x, 100), array_slice((array)($v['f'] ?? []), 0, 12, true))], $views);
            vsdsQ('UPDATE vs_dash_staff SET prefs_json = JSON_SET(COALESCE(prefs_json, \'{}\'), ?, CAST(? AS JSON)) WHERE admin_id = ?', ['$.views.' . $scr, json_encode($clean, JSON_UNESCAPED_UNICODE), (int)$A['id']]);
            vsdsOk(['ok' => true]);
        case 'mail': vslErr(409, 'USE_DOCS_MAIL', 'Письма — через общий компонент «Отправить на почту» (/api/v7/admin/docs?action=mail_send)');
        case 'export':
            vsdsNeed($A, 'export'); vsdOA($A, 'shop', 'export', vslText((string)($in['what'] ?? ''), 40) . ': строк ' . (int)($in['rows'] ?? 0));
            vsdLog($A, 'shop_export', vslText((string)($in['what'] ?? ''), 40), ['rows' => (int)($in['rows'] ?? 0)]); vsdsOk(['ok' => true]);
    }
} catch (VslFail $e) { throw $e; }                                                                    // ядро 00 само отдаёт {error}
  catch (Throwable $e) {
      error_log('shop59 api ' . $action . ': ' . get_class($e));
      if ($isGet && in_array($action, ['home', 'watchers'], true)) vslErr(503,
          $action === 'home' ? 'SHOP_HOME_UNAVAILABLE' : 'SHOP_WATCHERS_UNAVAILABLE',
          $action === 'home' ? 'Сводка магазина временно недоступна. Повторите попытку позже.' : 'Наблюдатели магазина временно недоступны. Повторите попытку позже.');
      vslErr(500, 'SERVER', 'Не получилось. Попробуйте ещё раз');
  }
vslErr(404, 'NOT_FOUND');
