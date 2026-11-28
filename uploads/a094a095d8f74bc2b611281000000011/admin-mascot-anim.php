<?php
/**
 * ВикСейл — пакет 59 + 54. API «Помощники: живая анимация»: /api/v7/admin/mascot-anim?action=…  (маршрут — как у остальных /api/v7/admin/*)
 *  GET  state                         — Владелец, Бухгалтер, Администратор (просмотр): {on, scenario, can_edit, history[]}
 *  POST save {on: bool, scenario: 1|2|3, comment}  — ТОЛЬКО Владелец и Бухгалтер; запись в журнал Владельца (vsdOA, всегда)
 *  POST greet_save {greet: {on, repeat, night: bool; first_s 8–20, repeat_s 5–12, every_days 0–30, no_limit 2–5, pause_days 1–30}, comment}
 *                                     — 18.10 «Приветствие в кабинете»; ТОЛЬКО Владелец и Бухгалтер; журнал Владельца (раздел mascot_greet)
 *                                       19.10: + games: bool, games_s 5–12, games_every 0–30, games_who 'user'|'garik'|'nika' — «Приглашение в «Играх»» (проверка — vsmGreetClean)
 *                                       19.10: + ingame, ingame_win, ingame_limit: bool, ingame_s 3–6 — «Помощник внутри игр»
 * Хранение — таблица vs_mascot_anim (пакет 54, sql/mascot_anim_install.sql) + кэш-файл; сайт читает через vsmPublic() → 'anim'.
 * Доступ: сеанс сотрудника + роль (vsdAdmin) + код входа (vsdGate login). Остальным ролям — 404.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                             // ядро API (АДАПТЕР: путь)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsAdminGuard.php';                               // + VsDashAccess.php, VsDash.php, config59.php
require_once __DIR__ . '/mascot-lib.php';                                                             // пакет 54: vsmAnim(), vsmAnimSave()
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: DENY'); header('Referrer-Policy: same-origin');
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
$action = vslGet('action', ['state', 'save', 'greet_save'], '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = $action === 'state';
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('mascot_anim_' . ($isGet ? 'r' : 'w'), $A['id'], $isGet ? 120 : 20, 600);
vsdGate($A, 'login');
if (!in_array($A['role'], ['owner', 'accountant', 'admin'], true)) vslErr(404, 'NOT_FOUND');
$canEdit = vsagIsChief($A['role']);                                                                  // Владелец и Бухгалтер

function vsmanState(bool $canEdit): array {
    $c = vsmAnim();
    $one = function (string $sec): array {
        $h = vsdOAQuery(['section' => $sec], 1, 20);
        return array_map(function ($r) use ($sec) {
            $t = (string)$r['target']; $p = mb_strpos($t, ' · '); $note = $p === false ? '' : mb_substr($t, $p + 3);
            return $sec === 'mascot_greet'
                ? ['at' => $r['at'], 'who' => $r['who'], 'role' => $r['role'], 'gbefore' => $r['before'], 'gafter' => $r['after'], 'note' => $note]
                : ['at' => $r['at'], 'who' => $r['who'], 'role' => $r['role'], 'before' => $r['before'], 'after' => $r['after'], 'note' => $note];
        }, $h['items'] ?? []);
    };
    $hist = array_merge($one('mascot_anim'), $one('mascot_greet'));                                     // 18.10: + записи «Приветствие в кабинете»
    usort($hist, fn($a, $b) => strcmp((string)$b['at'], (string)$a['at']));
    return ['on' => $c['on'], 'scenario' => $c['scenario'], 'greet' => vsmGreet(), 'can_edit' => $canEdit, 'history' => array_slice($hist, 0, 20)];
}

if ($isGet) vslOk(vsmanState($canEdit));

$in = vslInput(['POST']);                                                                            // метод + CSRF + JSON
if (!$canEdit) vslErr(403, 'FORBIDDEN', 'Менять может Владелец или Бухгалтер');
if ($action === 'greet_save') {                                                                     // 18.10: «Приветствие в кабинете»
    $errs = []; $g = vsmGreetClean($in['greet'] ?? null, $errs);
    if ($errs) vslErr(422, 'BAD_VALUE', reset($errs));
    $note = vslText($in['comment'] ?? '', 200);
    try { $saved = vsmSettingSaveAtomic($A, 'greet', $g, $note); }
    catch (Throwable $e) { error_log('mascot greet save: ' . get_class($e)); vslErr(500, 'SERVER', 'Не удалось подтвердить сохранение. Обновите страницу и проверьте настройки.'); }
    vslOk(vsmanState(true) + ['msg' => !$saved['changed'] ? 'Ничего не изменилось' :
        ($saved['cache_ok'] ? 'Сохранено. На сайте — сразу. Запись — в журнале Владельца.' : 'Сохранено в БД и журнале. Кеш будет обновлён при чтении.')]);
}
$on = $in['on'] ?? null;
if (!is_bool($on)) vslErr(422, 'BAD_VALUE', 'Выключатель: включено или выключено');
$sc = $in['scenario'] ?? null;
if (!is_int($sc) || !in_array($sc, [1, 2, 3], true)) vslErr(422, 'BAD_VALUE', 'Сценарий: 1, 2 или 3');
$note = vslText($in['comment'] ?? '', 200);
try { $saved = vsmSettingSaveAtomic($A, 'anim', ['on' => $on, 'scenario' => $sc], $note); }
catch (Throwable $e) { error_log('mascot anim save: ' . get_class($e)); vslErr(500, 'SERVER', 'Не удалось подтвердить сохранение. Обновите страницу и проверьте настройки.'); }
vslOk(vsmanState(true) + ['msg' => !$saved['changed'] ? 'Ничего не изменилось' :
    ($saved['cache_ok'] ? 'Сохранено. На сайте — сразу. Запись — в журнале Владельца.' : 'Сохранено в БД и журнале. Кеш будет обновлён при чтении.')]);
