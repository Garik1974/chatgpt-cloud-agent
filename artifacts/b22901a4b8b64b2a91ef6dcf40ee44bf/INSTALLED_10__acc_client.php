<?php
/**
 * ВикСейл «Бухгалтер» — КЛИЕНТЫ и ВЫПИСКА.
 *   GET ?act=search&q=<ID | e-mail | телефон | начало имени>        — поиск (ответ — маской)
 *   GET ?act=statement&uid=N&from&to                                  — выписка: все операции по датам, остатки на начало/конец
 *   GET ?act=export&uid=N&from&to&format=xlsx|csv|pdf                 — выгрузка выписки (маска ПДн)
 *   GET ?act=saved&id=N                                               — сохранённая ежемесячная выписка (vs_acc_statements)
 *   GET ?act=reveal&uid=N                                             — контакты полностью (ТОЛЬКО Владелец, запись в журнал)
 * Только чтение учёта ТЗ v7.
 */
declare(strict_types=1);
if (!defined('VSACC_NATIVE_ROUTE') || VSACC_NATIVE_ROUTE !== true) { http_response_code(404); exit; }
require_once __DIR__ . '/_acc_lib.php';

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') vslErr(405, 'METHOD');
$me = vsAccAdmin(); vsAccNeed('view');
if (!vsAccFlag('enabled')) vslErr(404, 'NOT_AVAILABLE');
$act = vslGet('act', ['search', 'statement', 'export', 'saved', 'reveal'], 'search');

if ($act === 'search') {
    vsAccRate('search', 60, 60);
    $q = vslText($_GET['q'] ?? '', 120);
    if (mb_strlen($q) < 2) vslOk(['items' => []]);
    $U = VSACC_T_USERS;
    $digits = preg_replace('/\D/', '', $q) ?? '';
    if (ctype_digit($q) && strlen($q) <= 10) { $sql = "SELECT id FROM $U WHERE id = ? LIMIT 1"; $args = [(int)$q]; }
    elseif (str_contains($q, '@')) { $sql = "SELECT id FROM $U WHERE email = ? LIMIT 5"; $args = [mb_strtolower($q)]; }      // только точное совпадение почты
    elseif (strlen($digits) >= 10) { $sql = "SELECT id FROM $U WHERE phone IN (?, ?) LIMIT 5"; $args = ['+7' . substr($digits, -10), '7' . substr($digits, -10)]; } // общий телефон 17.10: E.164 (+7…) и старый вид
    else { $sql = "SELECT id FROM $U WHERE name LIKE ? ESCAPE '!' ORDER BY id DESC LIMIT 20"; $args = [str_replace(['!', '%', '_'], ['!!', '!%', '!_'], $q) . '%']; }
    $items = [];
    foreach (vsAccRows($sql, $args) as $r) { $u = vsAccUser((int)$r['id']); if ($u) $items[] = array_diff_key($u, ['_full' => 1]); }
    vsAccLog('client_search', null, ['n' => count($items)]);                                   // сам запрос не пишем (может быть ПДн)
    vslOk(['items' => $items]);
}

if ($act === 'saved') {
    vsAccNeed('export'); vsAccRate('export', 30, 600);
    $id = vslId($_GET['id'] ?? null);
    $st = db()->prepare('SELECT user_id, month, json_path, pdf_path, sha256 FROM vs_acc_statements WHERE id = ?'); $st->execute([$id]);
    $r = $st->fetch(PDO::FETCH_ASSOC);
    if (!$r) vslErr(404, 'NOT_FOUND');
    $want = vslGet('format', ['json', 'pdf'], 'pdf');
    $rel = $want === 'pdf' && $r['pdf_path'] ? (string)$r['pdf_path'] : (string)$r['json_path'];
    if (!preg_match('#^statements/\d{4}-\d{2}/u\d+\.(json|html|pdf)$#', $rel)) vslErr(500, 'BAD_PATH');   // только свои файлы, без ../
    $path = vsAccStorage() . '/' . $rel;
    if (!is_file($path)) vslErr(404, 'FILE_MISSING', 'Файл выписки не найден в хранилище');
    if ($rel === $r['json_path'] && hash_file('sha256', $path) !== $r['sha256']) vslErr(409, 'INTEGRITY', 'Файл выписки изменён — сообщите Владельцу');
    vsAccLog('statement_saved_download', 'u' . $r['user_id'] . ':' . $r['month']);
    $ext = pathinfo($rel, PATHINFO_EXTENSION);
    $type = ['json' => 'application/json', 'html' => 'text/html; charset=utf-8', 'pdf' => 'application/pdf'][$ext];
    vsAccDownloadHeaders(vsAccFileName('viksale_vypiska_u' . $r['user_id'] . '_' . $r['month'], $ext), $type);
    if ($ext === 'html') header("Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'");
    readfile($path); exit;
}

$uid = vslId($_GET['uid'] ?? null);

if ($act === 'reveal') {
    vsAccNeed('reveal'); vsAccRate('reveal', 20, 3600);
    $u = vsAccUser($uid); if (!$u) vslErr(404, 'NOT_FOUND');
    vsAccLog('pii_reveal', 'u' . $uid);
    vslOk(['name' => $u['_full']['name'], 'email' => $u['_full']['email'], 'phone' => $u['_full']['phone']]);
}

$p = vsAccPeriod();
if ($act === 'statement') {
    vsAccRate('statement', 120, 600);
    $s = vsAccStatement($uid, $p);
    $s['saved'] = array_map(fn($r) => ['id' => (int)$r['id'], 'month' => $r['month'], 'created_at' => vsAccMsk($r['created_at'])],
        vsAccRows('SELECT id, month, created_at FROM vs_acc_statements WHERE user_id = ? ORDER BY month DESC LIMIT 36', [$uid]));
    $s['can_reveal'] = vsAccCan('reveal');
    vsAccLog('statement_view', 'u' . $uid, ['from' => $p['from'], 'to' => $p['to']]);
    vslOk($s);
}

/* export */
vsAccNeed('export'); vsAccRate('export', 30, 600);
$fmt = vslGet('format', ['xlsx', 'csv', 'pdf'], 'xlsx');
$s = vsAccStatement($uid, $p);
vsAccLog('statement_export', 'u' . $uid, ['format' => $fmt, 'from' => $p['from'], 'to' => $p['to']]);
$base = 'viksale_vypiska_u' . $uid . '_' . $p['from'] . '_' . $p['to'];
$rows = vsAccStatementRows($s);
array_unshift($rows, ['На начало периода', 'Кошелёк ' . $s['opening']['wallet'] . ' ₽; ВикКойны ' . $s['opening']['coins'], '', '', '', '', '']);
$rows[] = ['На конец периода', 'Кошелёк ' . $s['closing']['wallet'] . ' ₽; ВикКойны ' . $s['closing']['coins'], '', '', '', '', ''];
if ($fmt === 'csv') vsAccSendCsv($base, VSACC_ST_HEAD, $rows);
if ($fmt === 'xlsx') vsAccSendXlsx($base, 'Выписка', VSACC_ST_HEAD, $rows);
vsAccSendPdf($base, vsAccStatementHtml($s));
