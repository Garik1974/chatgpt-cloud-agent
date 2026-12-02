<?php
/**
 * ВикСейл «Бухгалтер» — СВЕРКА и КОНТРОЛЬ ПРАВИЛ (сигналы vs_acc_alerts).
 *   GET  ?grp=recon|rules&status=new|checked|task|resolved|all&rule=<код>&page=N    — список сигналов
 *   GET  ?act=tasks                                                                  — задачи «разобраться»
 *   POST {action:'rescan', grp}                                 — проверить сейчас (то же, что ночной cron)
 *   POST {action:'check', id, note}                             — отметить проверенным
 *   POST {action:'task', id, title, assignee, due}              — создать задачу
 *   POST {action:'task_done', task_id}                          — задача выполнена
 *   POST {action:'resolve', id, note}                           — закрыть сигнал (решено)
 *   POST {action:'refund', id, amount, confirm}                 — вернуть деньги ФУНКЦИЕЙ ТЗ (только Владелец; ввод фразы «ВЕРНУТЬ <сумма>»)
 *   POST multipart action=registry, file=<CSV реестра эквайера> — сверка с реестром (выключатель accountant.recon_registry)
 */
declare(strict_types=1);
if (!defined('VSACC_NATIVE_ROUTE') || VSACC_NATIVE_ROUTE !== true) { http_response_code(404); exit; }
require_once __DIR__ . '/_acc_lib.php';

$me = vsAccAdmin(); vsAccNeed('alerts');
if (!vsAccFlag('enabled')) vslErr(404, 'NOT_AVAILABLE');
$method = $_SERVER['REQUEST_METHOD'] ?? '';

function vsAccAlertOut(array $r): array {
    $d = json_decode((string)$r['details'], true) ?: [];
    return ['id' => (int)$r['id'], 'grp' => $r['grp'], 'rule' => $r['rule'], 'title' => VSACC_RULE_TITLES[$r['rule']] ?? $r['rule'], 'severity' => $r['severity'],
        'found_at' => vsAccMsk($r['found_at']), 'user_id' => $r['user_id'] !== null ? (int)$r['user_id'] : null, 'order_id' => $r['order_id'] !== null ? (int)$r['order_id'] : null,
        'topup_id' => $r['topup_id'] !== null ? (int)$r['topup_id'] : null, 'receipt_id' => $r['receipt_id'] !== null ? (int)$r['receipt_id'] : null,
        'payment_ref' => vsAccMaskPid($r['payment_ref']), 'amount' => $r['amount_kop'] !== null ? vsAccRub($r['amount_kop']) : null,
        'details' => array_map(fn($v) => is_scalar($v) || $v === null ? $v : null, $d), 'status' => $r['status'], 'note' => $r['note'],
        'checked_at' => vsAccMsk($r['checked_at'])];
}
function vsAccAlertGet(int $id): array {
    $st = db()->prepare('SELECT * FROM vs_acc_alerts WHERE id = ?'); $st->execute([$id]);
    $r = $st->fetch(PDO::FETCH_ASSOC); if (!$r) vslErr(404, 'NOT_FOUND');
    return $r;
}

if ($method === 'GET') {
    vsAccRate('alerts', 120, 600);
    if (vslGet('act') === 'tasks') {
        $items = array_map(fn($r) => ['id' => (int)$r['id'], 'alert_id' => $r['alert_id'] !== null ? (int)$r['alert_id'] : null, 'title' => $r['title'], 'assignee' => $r['assignee'],
            'status' => $r['status'], 'due_date' => $r['due_date'], 'created_at' => vsAccMsk($r['created_at'])],
            vsAccRows("SELECT * FROM vs_acc_tasks ORDER BY status = 'done', id DESC LIMIT 200"));
        vslOk(['items' => $items]);
    }
    $grp = vslGet('grp', ['recon', 'rules'], 'recon');
    $status = vslGet('status', ['new', 'checked', 'task', 'resolved', 'all'], 'new');
    $rule = vslGet('rule');
    $page = max(1, min(500, (int)vslGet('page', null, '1')));
    $w = 'grp = ?'; $a = [$grp];
    if ($status !== 'all') { $w .= ' AND status = ?'; $a[] = $status; }
    if ($rule !== '' && isset(VSACC_RULE_TITLES[$rule])) { $w .= ' AND rule = ?'; $a[] = $rule; }
    $total = (int)vsAccVal("SELECT COUNT(*) FROM vs_acc_alerts WHERE $w", $a);
    $rows = vsAccRows("SELECT * FROM vs_acc_alerts WHERE $w ORDER BY FIELD(severity,'high','warn','info'), found_at DESC, id DESC LIMIT 30 OFFSET " . (($page - 1) * 30), $a);
    $counts = [];
    foreach (vsAccRows("SELECT rule, COUNT(*) n FROM vs_acc_alerts WHERE grp = ? AND status = 'new' GROUP BY rule", [$grp]) as $r) $counts[$r['rule']] = (int)$r['n'];
    $last = vsAccVal("SELECT MAX(found_at) FROM vs_acc_alerts WHERE grp = ?", [$grp]);
    vslOk(['grp' => $grp, 'items' => array_map('vsAccAlertOut', $rows), 'counts' => (object)$counts, 'titles' => VSACC_RULE_TITLES,
           'total' => $total, 'page' => $page, 'pages' => max(1, (int)ceil($total / 30)), 'last_found' => vsAccMsk($last ?: null),
           'can_refund' => vsAccCan('refund') && vsAccFlag('refund_button'), 'registry' => vsAccFlag('recon_registry')]);
}

/* ---------- реестр эквайера (multipart, без JSON) ---------- */
if ($method === 'POST' && ($_POST['action'] ?? '') === 'registry') {
    if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');
    vsAccNeed('registry');
    if (!vsAccFlag('recon_registry')) vslErr(404, 'NOT_AVAILABLE');
    vsAccRate('registry', 5, 600);
    $f = $_FILES['file'] ?? null;
    if (!$f || ($f['error'] ?? 1) !== UPLOAD_ERR_OK || !is_uploaded_file($f['tmp_name']) || (int)$f['size'] > 2 * 1024 * 1024) vslErr(400, 'BAD_FILE', 'Нужен CSV до 2 МБ');
    $h = fopen($f['tmp_name'], 'r'); $head = fgetcsv($h, 0, ';') ?: [];
    $head = array_map(fn($x) => mb_strtolower(trim(preg_replace('/^\xEF\xBB\xBF/', '', (string)$x))), $head);
    $ci = array_search('payment_id', $head, true); $ca = array_search('amount', $head, true); $cf = array_search('fee', $head, true);
    if ($ci === false || $ca === false) vslErr(422, 'BAD_COLUMNS', 'В первой строке нужны колонки payment_id;amount (и по желанию fee)');
    $prov = vslGet('provider', array_keys((array)(defined('VS_INT_CATALOG') ? VS_INT_CATALOG : ['yookassa' => 1])), 'yookassa');
    $ins = db()->prepare("INSERT IGNORE INTO vs_acc_alerts (grp, rule, severity, user_id, order_id, payment_ref, amount_kop, details, fingerprint) VALUES ('recon','recon_registry','high',?,?,?,?,?,?)");
    $n = 0; $bad = 0; $feeSum = 0;
    while (($row = fgetcsv($h, 0, ';')) !== false && $n < 20000) {
        $n++;
        $pid = preg_replace('/[^A-Za-z0-9_\-.]/', '', (string)($row[$ci] ?? '')); if ($pid === '') continue;
        $amt = vsAccParseRub((string)($row[$ca] ?? ''));                                       // без float: строка → копейки
        if ($amt === null) { $bad++; continue; }
        if ($cf !== false) $feeSum += (int)(vsAccParseRub((string)($row[$cf] ?? '0')) ?? 0);
        $stored = $prov === 'yookassa' ? $pid : $prov . ':' . $pid;
        $o = vsAccRows('SELECT id, user_id, paid_money_kop m FROM ' . VSACC_T_ORDERS . ' WHERE yk_payment_id = ? UNION ALL SELECT NULL, user_id, amount_kop FROM ' . VSACC_T_TOPUPS . ' WHERE yk_payment_id = ?', [$stored, $stored]);
        $m = $o ? (int)$o[0]['m'] : null;
        if ($m === null || $m !== $amt) {
            $bad++;
            $ins->execute([$o ? (int)$o[0]['user_id'] : null, $o && $o[0]['id'] !== null ? (int)$o[0]['id'] : null, mb_substr($stored, 0, 64), $amt,
                json_encode(['registry_kop' => vsAccRub($amt), 'site_kop' => $m === null ? 'нет на сайте' : vsAccRub($m)], JSON_UNESCAPED_UNICODE),
                hash('sha256', 'recon_registry|' . $stored . '|' . $amt)]);
        }
    }
    fclose($h);
    vsAccLog('registry_upload', $prov, ['rows' => $n, 'mismatch' => $bad]);
    vslOk(['ok' => true, 'rows' => $n, 'mismatch' => $bad, 'fees' => vsAccRub($feeSum)]);
}

/* ---------- JSON-действия ---------- */
$in = vslInput(['POST']);
$action = (string)($in['action'] ?? '');

if ($action === 'rescan') {
    vsAccRate('rescan', 6, 600);
    $grp = in_array($in['grp'] ?? '', ['recon', 'rules'], true) ? $in['grp'] : 'recon';
    $added = vsAccScan($grp);
    vsAccLog('rescan', $grp, ['added' => $added]);
    vslOk(['ok' => true, 'added' => $added]);
}
if ($action === 'task_done') {
    vsAccRate('act', 60, 600);
    $tid = vslId($in['task_id'] ?? null);
    db()->prepare("UPDATE vs_acc_tasks SET status = 'done', done_at = UTC_TIMESTAMP() WHERE id = ? AND status = 'open'")->execute([$tid]);
    vsAccLog('task_done', 't' . $tid);
    vslOk(['ok' => true]);
}

$id = vslId($in['id'] ?? null);
$a = vsAccAlertGet($id);
vsAccRate('act', 60, 600);

if ($action === 'check' || $action === 'resolve') {
    $note = vslText($in['note'] ?? '', 500);
    if ($action === 'resolve' && mb_strlen($note) < 5) vslErr(422, 'NOTE_REQUIRED', 'Напишите коротко, что сделано');
    db()->prepare('UPDATE vs_acc_alerts SET status = ?, note = ?, checked_by = ?, checked_at = UTC_TIMESTAMP() WHERE id = ?')
        ->execute([$action === 'check' ? 'checked' : 'resolved', $note !== '' ? $note : null, $me['id'], $id]);
    vsAccLog('alert_' . $action, 'a' . $id, ['rule' => $a['rule']]);
    vslOk(['ok' => true, 'status' => $action === 'check' ? 'checked' : 'resolved']);
}
if ($action === 'task') {
    $title = vslText($in['title'] ?? '', 200);
    if (mb_strlen($title) < 5) vslErr(422, 'TITLE_SHORT', 'Опишите задачу хотя бы парой слов');
    $who = in_array($in['assignee'] ?? '', ['owner', 'accountant', 'developer'], true) ? $in['assignee'] : 'owner';
    $due = is_string($in['due'] ?? null) && preg_match('/^\d{4}-\d{2}-\d{2}$/', $in['due']) ? $in['due'] : null;
    $tid = DB::transaction(function () use ($id, $title, $who, $due, $me) {
        DB::exec('INSERT INTO vs_acc_tasks (alert_id, title, assignee, due_date, created_by, created_at) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP())', [$id, $title, $who, $due, $me['id']]);
        $t = (int)DB::lastId();
        DB::exec("UPDATE vs_acc_alerts SET status = 'task', checked_by = ?, checked_at = UTC_TIMESTAMP() WHERE id = ?", [$me['id'], $id]);
        return $t;
    });
    vsAccLog('task_create', 'a' . $id, ['task' => $tid, 'assignee' => $who]);
    vslOk(['ok' => true, 'task_id' => $tid]);
}
if ($action === 'refund') {
    vsAccNeed('refund');
    if (!vsAccFlag('refund_button')) vslErr(404, 'NOT_AVAILABLE', 'Возврат из Бухгалтера выключен (accountant.refund_button)');
    vsAccRate('refund', 5, 3600);
    if (!$a['order_id']) vslErr(409, 'NO_ORDER', 'У сигнала нет заказа — возврат делается из заказа');
    // аудит 16.10: только целые рубли цифрами («1.50» раньше превращалось в 150 ₽); пробелы допускаем
    $rawAmt = str_replace([' ', "\xC2\xA0"], '', (string)($in['amount'] ?? ''));
    if (!preg_match('/^\d{1,9}$/', $rawAmt)) vslErr(422, 'BAD_AMOUNT', 'Сумма возврата — целое число рублей');
    $amt = (int)$rawAmt * 100;
    // один возврат по заказу за раз: иначе два параллельных запроса оба увидят прежний остаток
    if ((int)vsAccVal('SELECT GET_LOCK(?, 5)', ['vsacc_refund_' . (int)$a['order_id']]) !== 1) vslErr(429, 'BUSY', 'По этому заказу уже идёт возврат — обновите страницу');
    $st = db()->prepare('SELECT paid_money_kop, refunded_money_kop, user_id FROM ' . VSACC_T_ORDERS . ' WHERE id = ?'); $st->execute([(int)$a['order_id']]);
    $o = $st->fetch(PDO::FETCH_ASSOC); if (!$o) vslErr(404, 'NOT_FOUND');
    $left = (int)$o['paid_money_kop'] - (int)$o['refunded_money_kop'];
    if ($amt <= 0 || $amt > $left) vslErr(422, 'BAD_AMOUNT', 'Сумма больше, чем можно вернуть: ' . vsAccRub($left) . ' ₽', ['max' => vsAccRub($left)]);
    if (trim((string)($in['confirm'] ?? '')) !== 'ВЕРНУТЬ ' . intdiv($amt, 100)) vslErr(422, 'CONFIRM', 'Впишите фразу подтверждения точно');
    $reason = vslText($in['reason'] ?? '', 200);
    if (mb_strlen($reason) < 5) vslErr(422, 'REASON', 'Укажите причину возврата');
    try { $res = vsAccRefund((int)$a['order_id'], $amt, $reason); }                            // ФУНКЦИЯ ТЗ — деньги меняет только она
    finally { vsAccVal('SELECT RELEASE_LOCK(?)', ['vsacc_refund_' . (int)$a['order_id']]); }
    db()->prepare("UPDATE vs_acc_alerts SET status = 'resolved', note = ?, checked_by = ?, checked_at = UTC_TIMESTAMP() WHERE id = ?")
        ->execute(['Возврат ' . vsAccRub($amt) . ' ₽ запрошен: ' . $reason, $me['id'], $id]);
    vsAccLog('refund_request', 'o' . $a['order_id'], ['amount' => vsAccRub($amt), 'alert' => $id]);
    vslOk(['ok' => true, 'refund' => ['status' => (string)($res['status'] ?? 'pending'), 'amount' => vsAccRub($amt)]]);
}
vslErr(400, 'BAD_ACTION');
