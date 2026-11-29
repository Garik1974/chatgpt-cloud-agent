<?php
/**
 * ВикСейл — пакет 62 «Тревоги и уведомления». API /api/v7/admin/alerts?action=…  (маршрут — patch/EDITS_59_дашборд.txt, правка 59.1)
 *  GET  summary | list(&level&grp&bot&status&days&page) | card(&id) | settings | catalog | sample(&code) | watch | bots (все боты: лампочки, итог за сутки)
 *  POST (JSON + X-CSRF-Token): ack {id, how: ok|me|fixed|false, note} | settings_save {...} | test {code}
 * Доступ: вход + роль + 2FA (vsdAdmin 59), код входа (vsdGate). Видят: Владелец и Бухгалтер — всё; Администратор — только технику без денег.
 * Остальным ролям раздела нет (404). Настройки и пробное письмо — только Владелец и Бухгалтер (+ код из письма). Ответы — без ключей и персональных данных.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                             // ядро API (АДАПТЕР: путь, как у 59)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/alerts/VsAlerts.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn() || !vsaAlOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
if (!in_array($A['role'], ['owner', 'accountant', 'admin'], true)) vslErr(404, 'NOT_FOUND', 'Страница не найдена');
vsdGate($A, 'login');
$GET = ['summary', 'list', 'card', 'settings', 'catalog', 'sample', 'watch', 'bots'];
$POST = ['ack', 'settings_save', 'test'];
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('alerts_' . ($isGet ? 'r' : 'w'), $A['id'], $isGet ? 600 : 60, 600);
$in = $isGet ? [] : vslInput(['POST']);                                                               // CSRF проверяет vslInput (X-CSRF-Token)
$s = fn(string $k, int $max = 40) => vslText($in[$k] ?? ($_GET[$k] ?? ''), $max);
$fin = in_array($A['role'], ['owner', 'accountant'], true);
$code = fn() => preg_match('/^[a-z0-9_]{2,20}\.[a-z0-9_]{2,40}$/', $s('code', 64)) ? $s('code', 64) : vslErr(422, 'BAD_INPUT', 'Неизвестное событие');

switch ($action) {
    case 'summary': { $l = vsAlertList($A, ['days' => 1]); vslOk(['open' => $l['open'], 'today' => $l['total'], 'role' => $A['role'], 'fin' => $fin]); }
    case 'list': vslOk(vsAlertList($A, ['level' => $s('level', 8), 'grp' => $s('grp', 10), 'bot' => $s('bot', 40), 'status' => $s('status', 6), 'days' => (int)$s('days', 3), 'page' => (int)$s('page', 5)]));
    case 'card': { $id = (int)$s('id', 12); vsdOA($A, 'alerts', 'view', 'Событие № ' . $id); vslOk(vsAlertCard($A, $id)); }
    case 'settings': vslOk(vsAlertSettings($A));
    case 'catalog': {                                                                                   // справочник для «Пример письма»: Администратору — только техника
        $c = vsaCatalog(); $out = [];
        foreach ($c['items'] ?? [] as $k => $it) if ($fin || (empty($it['m']) && in_array($it['g'], ['tech', 'sys'], true))) $out[] = ['code' => $k, 'l' => $it['l'], 'g' => $it['g'], 't' => $it['t'], 'b' => vsaBotName((string)$it['b'])];
        vslOk(['items' => $out, 'levels' => $c['levels'] ?? [], 'groups' => $c['groups'] ?? []]);
    }
    case 'sample': { if ($s('code', 64) === 'report.money') { if (!$fin) vslErr(404, 'NOT_FOUND'); $M = vsaMoneyLetter(null, ['total' => 4835000, 'count' => 37, 'routes' => ['board' => [3190000, 29], 'shop' => [1245000, 6], 'delivery' => [400000, 2]], 'methods' => ['ЮKassa' => [4010000, 31], 'СБП' => [825000, 6]], 'refunds' => [118000, 2], 'fees' => 169000], ['total' => 4120000, 'count' => 33, 'refunds' => [49000, 1]]); vslOk($M + ['bell' => '— (отчёт приходит только письмом)', 'sms' => '— (не отправляется)']); }
        $c = $code(); $it = vsaItem($c); if (!$it || (!$fin && (!empty($it['m']) || !in_array($it['g'], ['tech', 'sys'], true)))) vslErr(404, 'NOT_FOUND'); vslOk(vsAlertSample($c)); }
    case 'watch': {
        $rows = [];
        foreach (vsaDb()->query('SELECT bot_code, state, since, checked_at FROM vs_alert_watch ORDER BY bot_code')->fetchAll(PDO::FETCH_ASSOC) as $r)
            $rows[] = ['code' => $r['bot_code'], 'name' => vsaBotName((string)$r['bot_code']), 'state' => $r['state'], 'since' => vsaMsk($r['since']), 'checked' => vsaMsk($r['checked_at'])];
        vslOk(['rows' => $rows, 'pulse' => vsaMsk(vsaSet('dispatcher_pulse') ?: null), 'disk' => vsaSet('disk_last'), 'ssl' => vsaSet('ssl_last'), 'backup' => vsaSet('backup_last')]);
    }
    case 'bots': vslOk(vsAlertBots());                                                                 // экран «Все боты»: без денег и данных людей — видят все три роли
    case 'ack': vslOk(vsAlertAck($A, (int)($in['id'] ?? 0), $s('how', 6), $s('note', 300)));
    case 'settings_save': vslOk(vsAlertSettingsSave($A, $in));
    case 'test': vslOk(vsAlertTest($A, $code()));
}
vslErr(404, 'NOT_FOUND');
