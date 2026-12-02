<?php
/**
 * ВикСейл — пакет 59, раздел «Связь и номер». API /api/v7/admin/phone?action=…  (маршрут — patch/EDITS_связь_и_номер.txt, правка Ф1)
 *  GET  summary | attempts(&period&method&result&q&sus&page) | suspicious | blocks | conflicts(&status) | calls(&period&result&q&complaint&page) | call_side
 *       lines | watch | settings | record(&kind&id) | verify_csv(…) | calls_csv(…)
 *  POST (JSON + X-CSRF-Token): block | unblock | unlock | reverify | note | user_msg | conflict_resolve | complaint_done | release | line_test
 *       watch_save | watch_run | settings_save
 *  «Подключение Манго» (17.10): GET mango · POST mango_save | mango_keys {set: work|test, api_key, api_salt | clear} | mango_test | mango_sms_test {phone, nonce}
 *       Видят Владелец, Администратор, Поддержка и Бухгалтер (Бухгалтер — с кодом «Финансов»). Ключи наружу — только маской.
 * Доступ: вход + роль + 2FA (vsdAdmin), код входа (vsdGate). Смотреть — Владелец, Администратор, Поддержка; действия — Владелец и Администратор;
 * настройки и пороги — только Владелец (+ код на почту Владельца, если наладка выключена). Денег в ответах нет. Номера — только маской.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                             // ядро API (АДАПТЕР: путь)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashPhone.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
$isMango = in_array((string)($_GET['action'] ?? ''), ['mango', 'mango_save', 'mango_keys', 'mango_test', 'mango_sms_test', 'mango_diagnostics'], true);
if (!vsdpCan($A, $isMango ? 'mango_view' : 'view')) vslErr(404, 'NOT_FOUND', 'Страница не найдена');   // остальным ролям раздела нет
vsdGate($A, 'login');
if ($isMango && $A['role'] === 'accountant') vsdGate($A, 'finance');                                 // Бухгалтер приходит из «Финансов» — код «Финансов»
$GET = ['summary', 'attempts', 'suspicious', 'blocks', 'conflicts', 'calls', 'call_side', 'lines', 'watch', 'settings', 'record', 'verify_csv', 'calls_csv', 'mango', 'mango_diagnostics'];
$POST = ['block', 'unblock', 'unlock', 'reverify', 'note', 'user_msg', 'conflict_resolve', 'complaint_done', 'release', 'line_test', 'watch_save', 'watch_run', 'settings_save', 'mango_save', 'mango_keys', 'mango_test', 'mango_sms_test'];
if ($A['role'] === 'accountant' && !$isMango) vslErr(404, 'NOT_FOUND', 'Страница не найдена');
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('phone_' . ($isGet ? 'r' : 'w'), $A['id'], $isGet ? 600 : 120, 600);
$in = $isGet ? [] : vslInput(['POST']);                                                               // CSRF проверяет vslInput (X-CSRF-Token)
if (!$isGet && !in_array($action, ['watch_save', 'settings_save', 'mango_save', 'mango_keys', 'mango_test', 'mango_sms_test'], true)) vsdpNeed($A, 'act');   // mango_* — права внутри (vsdpMangoCan)
$s = fn(string $k, int $max = 32) => vslText($in[$k] ?? ($_GET[$k] ?? ''), $max);
$fV = fn() => ['period' => in_array($s('period', 2), ['1', '7', '30'], true) ? $s('period', 2) : '1', 'method' => $s('method', 10), 'result' => $s('result', 10), 'q' => preg_replace('/\D/', '', $s('q', 20)), 'sus' => $s('sus', 1), 'page' => max(1, (int)($_GET['page'] ?? 1))];
$fC = fn() => ['period' => in_array($s('period', 2), ['1', '7', '30'], true) ? $s('period', 2) : '1', 'result' => $s('result', 10), 'q' => preg_replace('/\D/', '', $s('q', 20)), 'complaint' => $s('complaint', 1), 'page' => max(1, (int)($_GET['page'] ?? 1))];

switch ($action) {
    case 'summary': vslOk(vsdpSummary());
    case 'attempts': vslOk(vsdpAttempts($fV()));
    case 'suspicious': vslOk(vsdpSuspicious());
    case 'blocks': vslOk(vsdpBlocks());
    case 'conflicts': vslOk(vsdpConflicts($s('status', 4)));
    case 'calls': vslOk(vsdpCalls($fC()));
    case 'call_side': vslOk(vsdpCallSide());
    case 'lines': vslOk(vsdpLines());
    case 'watch': vslOk(vsdpWatch());
    case 'settings': vslOk(vsdpSettings($A));
    case 'record': { $k = $s('kind', 10); $id = $s('id', 20); vsdOA($A, 'contact', 'view', 'Связь и номер: ' . $k . ' ' . $id); vslOk(vsdpRecord($A, $k, $id)); }
    case 'verify_csv': vslRate('phone_csv', $A['id'], 10, 600); vsdLog($A, 'phone_csv', 'verify'); vsdOA($A, 'contact', 'export', 'Подтверждения номеров, CSV');
        vsdpCsv('Подтверждения_номеров', ['Когда', 'Номер', 'Пользователь', 'ID', 'Способ', 'Результат', 'Причина', 'Признаки'], array_map(fn($r) => [$r['at'], $r['phone'], $r['user'], $r['uid'], ['incoming' => 'Входящий звонок', 'voice' => 'Звонок-код', 'sms' => 'SMS'][$r['method']] ?? '', $r['result'], $r['reason'], implode(', ', $r['flags'])], vsdpAttempts($fV(), true)));
    case 'calls_csv': vslRate('phone_csv', $A['id'], 10, 600); vsdLog($A, 'phone_csv', 'calls'); vsdOA($A, 'contact', 'export', 'Звонки через сайт, CSV');
        vsdpCsv('Звонки_через_сайт', ['Когда', 'Покупатель', 'ID', 'Продавец', 'ID', 'Объявление', 'Секунд', 'Исход', 'Жалоба'], array_map(fn($r) => [$r['at'], $r['buyer'], $r['buyer_id'], $r['seller'], $r['seller_id'], $r['ad_id'], $r['sec'], $r['result'], $r['complaint'] ? 'да' : ''], vsdpCalls($fC(), true)));
    case 'block': vslRate('phone_block', $A['id'], 30, 600); vslOk(vsdpBlock($A, $in));
    case 'unblock': vsdpUnblock($A, vslId($in['id'] ?? '')); vslOk(['ok' => true]);
    case 'unlock': vsdpUnlock($A, $s('id', 20)); vslOk(['ok' => true]);
    case 'reverify': vslRate('phone_reverify', $A['id'], 20, 600); vsdpReverify($A, vslId($in['uid'] ?? ''), vslText($in['reason'] ?? '', 200)); vslOk(['ok' => true]);
    case 'note': vsdpNote($A, $s('kind', 10), $s('id', 20), vslText($in['text'] ?? '', 500, true)); vslOk(['ok' => true]);
    case 'user_msg': { vslRate('phone_msg', $A['id'], 30, 600); $uid = vslId($in['uid'] ?? ''); $t = vslText($in['text'] ?? '', 1000, true); if (mb_strlen($t) < 5) vslErr(422, 'EMPTY', 'Напишите текст');
        if (!vsdpUserMsg($uid, 'Сообщение от поддержки ВикСейл', $t)) vslErr(409, 'NO_CHANNEL', 'Уведомления кабинета не подключены (пакет 09)'); vsdLog($A, 'phone_msg', 'uid ' . $uid); vslOk(['ok' => true]); }
    case 'conflict_resolve': vsdpConflictResolve($A, vslId($in['id'] ?? ''), $s('decision', 8), vslText($in['reason'] ?? '', 300)); vslOk(['ok' => true]);
    case 'complaint_done': { $st = vsdDb()->prepare("UPDATE vs_phone_call_complaints SET status = 'done', admin_id = ?, done_at = UTC_TIMESTAMP() WHERE id = ? AND status = 'new'"); $st->execute([$A['id'], vslId($in['id'] ?? '')]);
        if ($st->rowCount() !== 1) vslErr(409, 'DONE', 'Жалоба уже разобрана'); vsdLog($A, 'phone_complaint_done', '#' . (int)$in['id']); vslOk(['ok' => true]); }
    case 'release': if (!function_exists('vsTelRelease') || !vsTelRelease(vslId($in['id'] ?? ''))) vslErr(409, 'NOT_ACTIVE', 'Соединение уже закончилось');
        vsTelAudit($A['id'], 'release', 'Освобождено соединение #' . (int)$in['id'] . ' (новый дашборд)'); vsdLog($A, 'phone_release', '#' . (int)$in['id']); vslOk(['ok' => true]);
    case 'line_test': vslRate('phone_test', $A['id'], 6, 600); if (!function_exists('vsTelTest')) vslErr(409, 'NO_TEL', 'Пакет 58 не установлен'); $t = vsTelTest($A['id']); vslOk(['ok' => (bool)$t['ok'], 'steps' => array_map(fn($x) => ['t' => $x['t'], 'ok' => $x['ok']], $t['steps'])]);
    case 'watch_save': vsdpNeed($A, 'set'); vsdpWatchSave($A, $s('rule', 24), !empty($in['on']), (int)($in['v'] ?? 0)); vslOk(['ok' => true]);
    case 'watch_run': vslRate('phone_watch', $A['id'], 6, 600); vslOk(vsdpWatchRun());
    case 'settings_save': vsdpSettingsSave($A, $in); vslOk(['ok' => true]);
    case 'mango': vslOk(vsdpMango($A));
    case 'mango_diagnostics': vslOk(vsdpMangoDiagnostics($A));
    case 'mango_save': vslRate('phone_mango', $A['id'], 30, 600); vsdpMangoSave($A, $in); vslOk(['ok' => true, 'mango' => vsdpMango($A)]);
    case 'mango_keys': vslOk(vsdpMangoKeys($A, $in));
    case 'mango_test': vslOk(vsdpMangoTest($A));
    case 'mango_sms_test': vslOk(vsdpMangoSmsTest($A, $in));
}
vslErr(404, 'NOT_FOUND');
