<?php
declare(strict_types=1);
/**
 * ВикСейл — пакет 70 v2 (19.10.2026). ОДИН исполнитель чеков — бот «Кассир». Остальные платёжные боты чеков НЕ пробивают,
 * а присылают ему СОБЫТИЕ через vsrcEvent(): доска (касса 26 / платёжные системы 60), магазин 55 («Кассир магазина», «Возвраты и споры»,
 * «Выплаты» — только оплата/возврат; выплата продавцу — не расчёт с покупателем, чек не нужен), Путешествия 72 (оплаты travel_*).
 *
 * Маршруты чека:
 *   board / travel — через ЮKassa («Чеки от ЮKassa» или облачная касса, подключённая в кабинете ЮKassa): данные чека уходят с платежом,
 *                    «Кассир» проверяет ФД, при отсутствии — отдельный POST /v3/receipts;
 *   shop           — облачная касса НАПРЯМУЮ (деньги магазина идут через банк номинального счёта, не через ЮKassa): агентский чек
 *                    (agent_info.type = agent, supplier_info: ИНН, имя, телефон продавца), возврат — sell_refund. Выключатель receipts70.agent.
 * Подключается из VsReceipts.php (require в конце). Префикс vsrc*.
 */

/** Событие для «Кассира». Идемпотентно: повтор с тем же (src, type, ref) ничего не задвоит. Возвращает id события. */
function vsrcEvent(string $src, string $type, string $ref, array $data = []): int
{
    if (!in_array($src, ['board', 'shop', 'travel'], true) || !in_array($type, ['paid', 'refund', 'partial_refund', 'cancel'], true)) return 0;
    $ref = substr(preg_replace('/[^\w:.\-]/', '', $ref), 0, 80); if ($ref === '') return 0;
    $clean = $data; unset($clean['email'], $clean['phone'], $clean['customer']);                                 // ПДн покупателя в очередь не пишем
    $pdo = vsrcDb();
    $pdo->prepare('INSERT IGNORE INTO vs_rc_events (src, type, ref, order_id, amount_kop, data, state, next_at, created_at) VALUES (?, ?, ?, ?, ?, ?, \'new\', UTC_TIMESTAMP(), UTC_TIMESTAMP())')
        ->execute([$src, $type, $ref, isset($data['order_id']) ? (int)$data['order_id'] : null, max(0, (int)($data['amount_kop'] ?? 0)), json_encode($clean, JSON_UNESCAPED_UNICODE)]);
    $id = (int)$pdo->lastInsertId();
    if (!$id) { $s = $pdo->prepare('SELECT id FROM vs_rc_events WHERE src = ? AND type = ? AND ref = ?'); $s->execute([$src, $type, $ref]); $id = (int)$s->fetchColumn(); }
    return $id;
}

/* ---- контракт пакета 55 (EDITS_55 п. 6): «Кассир магазина» вызывает эти функции, исполняет — «Кассир» 70 ---- */
/** Агентский чек прихода магазина. $data = vssmAgentReceiptData(): order_id, agent_type, supplier{name,inn,phone}, payment_mode, payment_subject, vat, items[{title,qty,price_kop,sum_kop}]. → id vs_receipts (0 — не готово, событие в очереди). */
function vsrcAgentReceipt(array $data, string $idemKey): int
{
    if (!vslOn('receipts70.agent')) return 0;
    $sum = 0; foreach ((array)($data['items'] ?? []) as $it) $sum += (int)($it['sum_kop'] ?? 0);
    $ev = vsrcEvent('shop', 'paid', $idemKey, $data + ['amount_kop' => $sum]);
    return vsrcEventRun($ev);
}
/** Чек возврата прихода к агентскому чеку (полный или частичный). → id vs_receipts (0 — в очереди). */
function vsrcAgentRefundReceipt(int $baseReceiptId, int $amountKop, string $idemKey): int
{
    if (!vslOn('receipts70.agent') || $baseReceiptId <= 0 || $amountKop <= 0) return 0;
    $b = vsrcDb()->prepare('SELECT amount_kop, order_id FROM vs_receipts WHERE id = ?'); $b->execute([$baseReceiptId]); $r = $b->fetch(PDO::FETCH_ASSOC);
    if (!$r) return 0;
    $ev = vsrcEvent('shop', $amountKop < (int)$r['amount_kop'] ? 'partial_refund' : 'refund', $idemKey, ['base_receipt_id' => $baseReceiptId, 'amount_kop' => $amountKop, 'order_id' => (int)$r['order_id']]);
    return vsrcEventRun($ev);
}
/* ---- контракт пакета 72 (travel-bots.php, «Финансы Путешествий»): оплаты travel_* без чека дольше N минут ---- */
function vsReceiptMissingCount(string $prefix, int $minutes): int
{
    $p = preg_replace('/[^a-z_]/', '', $prefix); if ($p === '') return 0;
    $s = vsrcDb()->prepare("SELECT COUNT(*) FROM vs_orders o LEFT JOIN vs_receipts r ON r.yk_payment_id = o.yk_payment_id AND r.kind <> 'refund' AND r.status = 'succeeded'
        WHERE o.product_type LIKE ? AND o.paid_money_kop > 0 AND o.status IN ('paid','active') AND o.updated_at < UTC_TIMESTAMP() - INTERVAL ? MINUTE
          AND o.updated_at >= UTC_TIMESTAMP() - INTERVAL 7 DAY AND r.id IS NULL");                                       // АДАПТЕР: paid_at
    $s->execute([$p . '%', max(1, $minutes)]); return (int)$s->fetchColumn();
}

/** Обработать одно событие. → id чека (0 — ещё нет). */
function vsrcEventRun(int $evId): int
{
    if ($evId <= 0) return 0;
    $pdo = vsrcDb(); $s = $pdo->prepare('SELECT * FROM vs_rc_events WHERE id = ?'); $s->execute([$evId]); $e = $s->fetch(PDO::FETCH_ASSOC);
    if (!$e) return 0;
    if ($e['state'] === 'done') return (int)$e['receipt_id'];
    $d = json_decode((string)$e['data'], true) ?: []; $rid = 0; $err = '';
    try {
        if ($e['type'] === 'cancel') {                                                                         // отмена до оплаты — чека нет; после чека прихода — это возврат
            $pdo->prepare("UPDATE vs_rc_events SET state = 'skip', done_at = UTC_TIMESTAMP() WHERE id = ?")->execute([$evId]);
            vsrcLog(null, 'event', 'info', 'Отмена (' . $e['src'] . ') — денег не было, чек не нужен'); return 0;
        }
        if ($e['src'] === 'shop') $rid = vsrcShopReceipt($e, $d);
        else $rid = vsrcBoardReceipt($e, $d);                                                                  // доска и Путешествия — через ЮKassa (ReceiptBuilder)
    } catch (VsRcNotReady $x) { $err = $x->codeShort; }
    if ($rid > 0) {
        $pdo->prepare("UPDATE vs_rc_events SET state = 'done', receipt_id = ?, done_at = UTC_TIMESTAMP(), err = '' WHERE id = ?")->execute([$rid, $evId]);
        $pdo->prepare('UPDATE vs_receipts SET rc_event = ? WHERE id = ? AND rc_event IS NULL')->execute([$evId, $rid]);
        return $rid;
    }
    $n = (int)$e['tries'] + 1; $base = 60 * VSRC_RETRY_MIN[min($n - 1, count(VSRC_RETRY_MIN) - 1)];
    $stop = time() - strtotime($e['created_at'] . ' UTC') > VSRC_STOP_H * 3600;
    $pdo->prepare('UPDATE vs_rc_events SET tries = LEAST(tries + 1, 250), err = ?, state = ?, next_at = ? WHERE id = ?')
        ->execute([substr($err ?: 'NOT_READY', 0, 40), $stop ? 'error' : 'new', $stop ? null : gmdate('Y-m-d H:i:s', time() + $base + random_int(0, intdiv($base, 5))), $evId]);
    if ($stop) vsrcAlert('rc.stuck', 'rc:ev:' . $evId, ['n' => 1, 'err' => substr($err ?: 'NOT_READY', 0, 40), 'what' => 'событие ' . $e['src'] . '/' . $e['type']]);
    return 0;
}
/** Доска / Путешествия: строку чека пишет ReceiptBuilder ТЗ v7 (оплата — record, возврат — recordRefund). */
function vsrcBoardReceipt(array $e, array $d): int
{
    if (!class_exists('ReceiptBuilder')) throw new VsRcNotReady('NO_BUILDER');
    if ($e['type'] === 'paid') { if (!$e['order_id'] || !method_exists('ReceiptBuilder', 'record')) throw new VsRcNotReady('NO_BUILDER'); $id = (int)ReceiptBuilder::record((int)$e['order_id']); }
    else { $rf = (string)($d['yk_refund_id'] ?? ''); if ($rf === '' || !method_exists('ReceiptBuilder', 'recordRefund')) throw new VsRcNotReady('NO_REFUND_ID'); $id = (int)ReceiptBuilder::recordRefund($rf); }
    if ($id > 0) { vsrcDb()->prepare('UPDATE vs_receipts SET rc_route = ? WHERE id = ?')->execute([$e['src'] === 'travel' ? 'travel' : 'board', $id]); vsrcProcessOne($id); }
    return $id;
}
/** Магазин: агентский чек облачной кассы напрямую (приход / возврат / частичный возврат). */
function vsrcShopReceipt(array $e, array $d): int
{
    if (vsrcMeta('shop_mode', 'off') === 'off') throw new VsRcNotReady('SHOP_KASSA_OFF');
    $prov = vsrcShopProvider(); $pdo = vsrcDb();
    if ($e['type'] === 'paid') {
        $sup = (array)($d['supplier'] ?? []);
        if (!preg_match('/^\d{10}(\d{2})?$/', (string)($sup['inn'] ?? ''))) throw new VsRcNotReady('BAD_SUPPLIER_INN');
        $items = []; foreach ((array)($d['items'] ?? []) as $it) $items[] = ['name' => mb_substr((string)$it['title'], 0, 128), 'qty' => (float)$it['qty'], 'price_kop' => (int)$it['price_kop'], 'sum_kop' => (int)$it['sum_kop']];
        if (!$items) throw new VsRcNotReady('NO_ITEMS');
        $contact = function_exists('vssmBuyerContact') ? (array)vssmBuyerContact((int)$e['order_id']) : [];        // АДАПТЕР 55: почта/телефон покупателя — только в момент отправки
        $pl = ['type' => 'sell', 'items' => $items, 'supplier' => ['name' => mb_substr((string)$sup['name'], 0, 128), 'inn' => (string)$sup['inn'], 'phone' => preg_replace('/[^\d+]/', '', (string)($sup['phone'] ?? ''))],
               'vat' => 'none', 'subject' => (string)($d['payment_subject'] ?? 'commodity'), 'customer' => ['email' => (string)($contact['email'] ?? ''), 'phone' => (string)($contact['phone'] ?? '')]];
        $kind = 'full_payment'; $sum = array_sum(array_column($items, 'sum_kop')); $base = null;
    } else {
        $b = $pdo->prepare('SELECT * FROM vs_receipts WHERE id = ?'); $b->execute([(int)($d['base_receipt_id'] ?? 0)]); $br = $b->fetch(PDO::FETCH_ASSOC);
        if (!$br) throw new VsRcNotReady('NO_BASE_RECEIPT');
        $bp = json_decode((string)$br['payload'], true) ?: []; $sum = (int)$e['amount_kop'];
        if ($sum <= 0) throw new VsRcNotReady('BAD_SUM');
        $items = (array)($bp['items'] ?? []);
        if ($sum < (int)$br['amount_kop']) $items = [['name' => 'Возврат части оплаты: ' . mb_substr((string)($items[0]['name'] ?? 'товар'), 0, 100), 'qty' => 1, 'price_kop' => $sum, 'sum_kop' => $sum]];   // частичный возврат — одной позицией на сумму
        $pl = ['type' => 'sell_refund', 'items' => $items, 'supplier' => $bp['supplier'] ?? [], 'vat' => 'none', 'subject' => $bp['subject'] ?? 'commodity', 'customer' => $bp['customer'] ?? []];
        $kind = 'refund'; $base = (int)$br['id'];
    }
    $idem = 'rc70:shop:' . $e['type'] . ':' . $e['ref'];
    $store = $pl; $store['customer'] = ['email' => isset($pl['customer']['email']) && $pl['customer']['email'] !== '' ? 'masked' : '', 'phone' => ''];   // в журнале чека контактов нет
    /* АУДИТ-3: возвраты по одному чеку прихода в сумме не больше оплаты — считаем под блокировкой чека прихода (два возврата одновременно не пройдут оба) */
    $pdo->beginTransaction();
    try {
        if ($base) {
            $lk = $pdo->prepare('SELECT amount_kop FROM vs_receipts WHERE id = ? FOR UPDATE'); $lk->execute([$base]); $paid = (int)$lk->fetchColumn();
            $sm = $pdo->prepare("SELECT COALESCE(SUM(amount_kop),0) FROM vs_receipts WHERE kind = 'refund' AND rc_base_id = ? AND idem_key <> ?"); $sm->execute([$base, $idem]);
            if ($sum > $paid - (int)$sm->fetchColumn()) { $pdo->rollBack(); vsrcAlert('rc.stuck', 'rc:over:' . $base . ':' . $e['ref'], ['n' => 1, 'err' => 'OVER_REFUND', 'what' => 'возврат магазина больше оплаты (чек № ' . $base . ')']); throw new VsRcNotReady('OVER_REFUND'); }
        }
        $pdo->prepare("INSERT IGNORE INTO vs_receipts (user_id, kind, order_id, amount_kop, payload, status, attempts, idem_key, created_at, rc_provider, rc_route, rc_base_id, rc_next_at, rc_test)
            VALUES (?, ?, ?, ?, ?, 'queued', 0, ?, UTC_TIMESTAMP(), ?, 'shop', ?, UTC_TIMESTAMP(), ?)")
            ->execute([(int)($d['buyer_id'] ?? 0), $kind, $e['order_id'], $sum, json_encode($store, JSON_UNESCAPED_UNICODE), $idem, $prov->code(), $base, vsrcMeta('shop_mode') === 'live' ? 0 : 1]);
        $pdo->commit();
    } catch (VsRcNotReady $x) { throw $x; } catch (Throwable $x) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $x; }
    $s = $pdo->prepare('SELECT id, status, rc_ext_id FROM vs_receipts WHERE idem_key = ?'); $s->execute([$idem]); $row = $s->fetch(PDO::FETCH_ASSOC); $id = (int)$row['id'];
    if ($row['status'] === 'succeeded' || $row['rc_ext_id'] !== '') return $id;                       // АУДИТ-3: повтор события — уже пробитый/принятый кассой чек заново не шлём
    $res = $prov->send($pl, $idem);
    vsrcApplyResult($id, $res, $prov->code());
    return $id;
}
/** Записать ответ кассы в чек (общий для отправки, повтора и колбэка). */
function vsrcApplyResult(int $id, array $res, string $prov): void
{
    $pdo = vsrcDb(); $st = (string)($res['state'] ?? '');
    $pdo->prepare('UPDATE vs_receipts SET attempts = LEAST(attempts + 1, 250), rc_checked_at = UTC_TIMESTAMP(), rc_provider = ?, rc_ext_id = COALESCE(NULLIF(?, \'\'), rc_ext_id) WHERE id = ?')->execute([$prov, (string)($res['id'] ?? ''), $id]);
    if ($st === 'succeeded') {
        $f = $res['fiscal'] ?? null;
        $pdo->prepare("UPDATE vs_receipts SET status = 'succeeded', fiscal = ?, fiscal_at = UTC_TIMESTAMP(), rc_next_at = NULL, rc_err = '', rc_stop = 0 WHERE id = ?")->execute([$f ? json_encode($f) : null, $id]);
        vsrcLog($id, 'fiscal', 'ok', 'Чек зарегистрирован' . ($f ? ', ФД ' . preg_replace('/\D/', '', (string)$f['fd']) : ''));
    } elseif ($st === 'pending') {
        $pdo->prepare("UPDATE vs_receipts SET status = 'sent', rc_err = ?, rc_next_at = UTC_TIMESTAMP() + INTERVAL 2 MINUTE WHERE id = ?")->execute([substr((string)($res['err'] ?? ''), 0, 40), $id]);
    } else {
        $r = vsrcRow($id); vsrcFail($r, (string)($res['err'] ?? 'UNKNOWN'), false);
    }
}
/** Повтор/проверка чека магазина (из очереди «Кассира»): статус по uuid; нет uuid — повторная отправка тем же ключом. */
function vsrcShopProcess(array $r): string
{
    if ($r['status'] === 'succeeded') return 'succeeded';
    if ($r['rc_ext_id'] === '' && $r['rc_err'] === 'ATOL_33' && (int)$r['attempts'] >= 6) { vsrcFail($r, 'ATOL_33_NO_UUID', false, true); return 'failed'; }   // АУДИТ-3: «чек уже есть», а uuid не знаем — не вечный pending: человек сверит в кабинете АТОЛ
    $prov = vsrcShopProvider();
    if ($r['rc_ext_id'] !== '') { $res = $prov->status((string)$r['rc_ext_id']); if (($res['state'] ?? '') === 'none' && ($res['err'] ?? '') === '') $res['state'] = 'pending'; }
    else $res = $prov->send(json_decode((string)$r['payload'], true) ?: [], (string)$r['idem_key']);        // АДАПТЕР: контакт покупателя заново из 55 (в журнале его нет)
    vsrcApplyResult((int)$r['id'], $res, $prov->code());
    $s = vsrcDb()->prepare('SELECT status FROM vs_receipts WHERE id = ?'); $s->execute([(int)$r['id']]); return (string)$s->fetchColumn();
}

/** Очередь событий — шаг бота «Кассир» (вызывается из vsrcBotRun). */
function vsrcEventsRun(): array
{
    $n = ['events' => 0, 'events_done' => 0];
    $q = vsrcDb()->query("SELECT id FROM vs_rc_events WHERE state = 'new' AND (next_at IS NULL OR next_at <= UTC_TIMESTAMP()) ORDER BY id LIMIT 200");
    foreach ($q->fetchAll(PDO::FETCH_COLUMN) as $id) { $n['events']++; if (vsrcEventRun((int)$id) > 0) $n['events_done']++; }
    return $n;
}

/** Живые цифры для карточки бота и обзора. */
function vsrcLive(): array
{
    $pdo = vsrcDb(); [$d0] = vsrcDayUtc(gmdate('Y-m-d', time() + 3 * 3600));
    $one = function (string $sql, array $p = []) use ($pdo) { $s = $pdo->prepare($sql); $s->execute($p); return (int)$s->fetchColumn(); };
    $feed = [];
    foreach ($pdo->query('SELECT e.created_at, e.src, e.type, e.state, e.amount_kop, e.receipt_id, e.err FROM vs_rc_events e ORDER BY e.id DESC LIMIT 20')->fetchAll(PDO::FETCH_ASSOC) as $x)
        $feed[] = ['at' => vsrcMsk($x['created_at'], 'H:i'), 'src' => $x['src'], 'type' => $x['type'], 'state' => $x['state'], 'amount_kop' => (int)$x['amount_kop'], 'rec' => $x['receipt_id'] ? (int)$x['receipt_id'] : null, 'err' => (string)$x['err']];
    return ['today' => $one("SELECT COUNT(*) FROM vs_receipts WHERE status = 'succeeded' AND created_at >= ?", [$d0]),
        'queue' => $one("SELECT COUNT(*) FROM vs_receipts WHERE status IN ('queued','sent')") + $one("SELECT COUNT(*) FROM vs_rc_events WHERE state = 'new'"),
        'errors' => $one("SELECT COUNT(*) FROM vs_receipts WHERE status = 'failed' AND created_at >= UTC_TIMESTAMP() - INTERVAL 30 DAY"),
        'nocheck_1h' => $one("SELECT COUNT(*) FROM vs_receipts WHERE status <> 'succeeded' AND kind <> 'correction' AND created_at < UTC_TIMESTAMP() - INTERVAL 1 HOUR AND created_at >= UTC_TIMESTAMP() - INTERVAL 7 DAY")
                        + $one("SELECT COUNT(*) FROM vs_rc_events WHERE state = 'new' AND created_at < UTC_TIMESTAMP() - INTERVAL 1 HOUR"),
        'feed' => $feed];
}

/** Колбэк облачной кассы (api/v7/receipts-callback.php): телу НЕ доверяем — только uuid; статус перечитываем у кассы. */
function vsrcCallback(string $token, string $uuid): void
{
    $h = vsrcMeta('cb_secret_hash');
    if ($h === '' || !hash_equals($h, hash('sha256', $token))) { http_response_code(404); exit; }      // АУДИТ-3: в базе только хеш (сверка) + зашифрованная копия для адреса
    if (!preg_match('/^[A-Za-z0-9\-]{8,64}$/', $uuid)) { http_response_code(200); exit; }
    $s = vsrcDb()->prepare("SELECT * FROM vs_receipts WHERE rc_ext_id = ? AND rc_route = 'shop' LIMIT 1"); $s->execute([$uuid]); $r = $s->fetch(PDO::FETCH_ASSOC);
    if ($r && $r['status'] !== 'succeeded') { try { vsrcShopProcess($r); } catch (Throwable $e) { error_log('rc70 cb: ' . get_class($e)); } }
    http_response_code(200); exit;
}

/** «Прогнать день» на сервере: только в тестовом режиме, БЕЗ записи в базу и без запросов к кассе — проверка цепочки по текущим настройкам. */
function vsrcDryRun(): array
{
    $steps = []; $ok = fn($t, $b, $x = '') => ['t' => $t, 'ok' => (bool)$b, 'x' => $x];
    $steps[] = $ok('Доска: поставщик чеков выбран', vsrcMeta('provider') !== '', VSRC_PROVIDERS[vsrcMeta('provider')]['t'] ?? 'не выбран');
    $steps[] = $ok('Доска: ключи ЮKassa есть (раздел «Платёжные системы»)', function_exists('vsIntegrationSecret') && vsIntegrationSecret('yookassa', 'shop_id', 'test'), 'тестовый магазин');
    $steps[] = $ok('Доска: модуль ReceiptBuilder (ТЗ v7) на месте', class_exists('ReceiptBuilder'), 'пишет чек до платежа');
    $steps[] = $ok('Магазин: агентские чеки включены (receipts70.agent)', vslOn('receipts70.agent'), 'выключатель ТЗ v7');
    $sk = vsrcMeta('key.shop.login.mask') !== '';
    $steps[] = $ok('Магазин: ключи облачной кассы вставлены', $sk, $sk ? 'маска: ' . vsrcMeta('key.shop.login.mask') : 'вставляет Владелец');
    $steps[] = $ok('Колбэк кассы: секрет задан', vsrcMeta('cb_secret_hash') !== '', '/api/v7/receipts/callback/<секрет>');
    $steps[] = $ok('Тревоги 62 подключены', function_exists('vsAlertOnce'), 'письмо + колокольчик Владельцу и Бухгалтеру');
    return ['ok' => !array_filter($steps, fn($s) => !$s['ok']), 'steps' => $steps];
}

/* ---------------- касса магазина (напрямую): ключи, режим, секрет колбэка — только Владелец, код из письма ВСЕГДА ---------------- */
/** Расшифровать ключ кассы магазина (только внутри сервера, в момент запроса). */
function vsrcShopSecret(string $k, string $mode): ?string
{
    if (!function_exists('vsIntKey')) return null;
    $s = vsrcDb()->prepare('SELECT enc FROM vs_rc_meta WHERE k = ?'); $s->execute(['key.shop.' . $mode . '.' . $k]); $b = $s->fetchColumn();
    if (!$b) return null;
    $p = sodium_crypto_secretbox_open(substr($b, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), substr($b, 0, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), hash_hkdf('sha256', vsIntKey(), 32, 'vs-rc70-shop'));
    $d = $p === false ? null : json_decode($p, true);
    return is_array($d) && ($d['k'] ?? '') === $k && ($d['m'] ?? '') === $mode ? (string)$d['v'] : null;
}
function vsrcShopKeysSave(array $A, array $in): array
{
    vsrcOwner($A); vsdConfirm($A, 'Ключи облачной кассы магазина', true); vslRate('rc_keys', $A['id'], 10, 3600);
    $mode = ($in['set'] ?? '') === 'live' ? 'live' : 'test'; $prov = vsrcShopProvider(); $F = array_column($prov->fields(), null, 'k'); $pdo = vsrcDb();
    if (!empty($in['clear'])) { $pdo->prepare('DELETE FROM vs_rc_meta WHERE k LIKE ?')->execute(['key.shop.' . $mode . '.%']); vsdFinChange($A, 'fin_receipts', 'Ключи кассы магазина (' . $mode . ') удалены'); vsdAlarm($A, 'Удалены ключи кассы магазина'); return ['ok' => true, 'masks' => []]; }
    if (!function_exists('vsIntKey')) vslErr(503, 'NO_KEY', 'На сервере не задан ключ шифрования (пакет 25, VS_INT_KEY)');
    $masks = [];
    foreach ((array)($in['fields'] ?? []) as $k => $v) {
        if (!isset($F[$k]) || !is_string($v) || ($v = trim($v)) === '') continue;
        if (!preg_match($F[$k]['rx'] ?? '/^[\x21-\x7E]{2,200}$/', $v)) vslErr(422, 'BAD_INPUT', $F[$k]['l'] . ': ' . ($F[$k]['bad'] ?? 'латиница, цифры и знаки без пробелов'));
        $n = random_bytes(SODIUM_CRYPTO_SECRETBOX_NONCEBYTES);
        $enc = $n . sodium_crypto_secretbox(json_encode(['k' => $k, 'm' => $mode, 'v' => $v]), $n, hash_hkdf('sha256', vsIntKey(), 32, 'vs-rc70-shop'));
        $mask = !empty($F[$k]['secret']) ? str_repeat('•', 6) . substr($v, -2) : vsrcMask($v);
        $pdo->prepare('INSERT INTO vs_rc_meta (k, v, enc, updated_by, updated_at) VALUES (?, \'\', ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE enc = VALUES(enc), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')->execute(['key.shop.' . $mode . '.' . $k, $enc, $A['id']]);
        vsrcMetaPut('key.shop.' . $mode . '.' . $k . '.mask', $mask, $A['id']); $masks[] = $F[$k]['l'] . ': ' . $mask;
        if (function_exists('sodium_memzero')) sodium_memzero($v);
    }
    if (!$masks) vslErr(422, 'EMPTY', 'Заполните хотя бы одно поле');
    vsdFinChange($A, 'fin_receipts', 'Ключи кассы магазина (' . ($mode === 'live' ? 'боевые' : 'тестовые') . '): ' . implode(', ', $masks)); vsdAlarm($A, 'Заменены ключи кассы магазина');
    return ['ok' => true, 'masks' => $masks];
}
function vsrcShopModeSave(array $A, string $m): array
{
    vsrcOwner($A); if (!in_array($m, ['off', 'test', 'live'], true)) vslErr(422, 'BAD_MODE');
    vsdConfirm($A, 'Режим кассы магазина: ' . $m, $m === 'live');
    if ($m !== 'off') { $prov = vsrcShopProvider(); foreach ($prov->fields() as $f) if (!empty($f['req']) && vsrcMeta('key.shop.' . $m . '.' . $f['k'] . '.mask') === '') vslErr(409, 'NO_KEYS', 'Сначала вставьте ' . ($m === 'live' ? 'боевые' : 'тестовые') . ' ключи: ' . $f['l']); }
    $old = vsrcMeta('shop_mode', 'off'); vsrcMetaPut('shop_mode', $m, $A['id']);
    vsdFinChange($A, 'fin_receipts', 'Режим кассы магазина: ' . $old . ' → ' . $m, ['shop_mode' => $old], ['shop_mode' => $m]); vsdAlarm($A, 'Изменён режим кассы магазина: ' . $m);
    return ['ok' => true, 'msg' => $m === 'live' ? 'Касса магазина работает — агентские чеки настоящие' : 'Режим кассы магазина изменён'];
}
/** Новый секрет адреса колбэка (старый перестаёт работать). Наружу — адрес с маской; полный адрес — один раз, чтобы вставить в кабинет кассы. */
function vsrcCbSecret(array $A): array
{
    vsrcOwner($A); vsdConfirm($A, 'Новый адрес колбэка кассы', true);
    if (!function_exists('vsIntKey')) vslErr(503, 'NO_KEY', 'На сервере не задан ключ шифрования (пакет 25, VS_INT_KEY)');
    $sec = bin2hex(random_bytes(24)); $n = random_bytes(SODIUM_CRYPTO_SECRETBOX_NONCEBYTES);
    vsrcDb()->prepare('INSERT INTO vs_rc_meta (k, v, enc, updated_by, updated_at) VALUES (\'cb_secret\', \'\', ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = \'\', enc = VALUES(enc), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')
        ->execute([$n . sodium_crypto_secretbox($sec, $n, hash_hkdf('sha256', vsIntKey(), 32, 'vs-rc70-cb')), $A['id']]);
    vsrcMetaPut('cb_secret_hash', hash('sha256', $sec), $A['id']); vsrcMetaPut('cb_secret_tail', substr($sec, -4), $A['id']);
    vsdFinChange($A, 'fin_receipts', 'Новый секрет колбэка кассы: ••••' . substr($sec, -4)); vsdAlarm($A, 'Сменён адрес колбэка кассы');
    return ['ok' => true, 'url' => (function_exists('vspsSiteOrigin') ? vspsSiteOrigin() : 'https://viksale.ru') . '/api/v7/receipts/callback/' . $sec, 'once' => true];
}
function vsrcShopState(): array
{
    $mode = vsrcMeta('shop_mode', 'off'); $code = vsrcMeta('shop_provider', 'atol'); $f = [];
    try { $prov = vsrcShopProvider(); foreach ($prov->fields() as $x) $f[] = $x + ['mask_test' => vsrcMeta('key.shop.test.' . $x['k'] . '.mask'), 'mask_live' => vsrcMeta('key.shop.live.' . $x['k'] . '.mask')]; $t = $prov->title(); }
    catch (VsRcNotReady $e) { $t = '—'; }
    return ['provider' => $code, 'title' => $t, 'mode' => $mode, 'agent_on' => vslOn('receipts70.agent'), 'fields' => $f, 'cb_set' => vsrcMeta('cb_secret_hash') !== '',
        'cb_mask' => vsrcMeta('cb_secret_hash') !== '' ? '/api/v7/receipts/callback/••••' . vsrcMeta('cb_secret_tail') : ''];
}

/** Адрес колбэка для запроса к кассе (секрет расшифровывается только в момент запроса). '' — не задан. */
function vsrcCbUrl(): string
{
    if (vsrcMeta('cb_secret_hash') === '' || !function_exists('vsIntKey')) return '';
    $q = vsrcDb()->prepare("SELECT enc FROM vs_rc_meta WHERE k = 'cb_secret'"); $q->execute(); $b = $q->fetchColumn();
    if (!$b) return '';
    $sec = sodium_crypto_secretbox_open(substr($b, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), substr($b, 0, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), hash_hkdf('sha256', vsIntKey(), 32, 'vs-rc70-cb'));
    return $sec === false ? '' : (function_exists('vspsSiteOrigin') ? vspsSiteOrigin() : 'https://viksale.ru') . '/api/v7/receipts/callback/' . $sec;
}
