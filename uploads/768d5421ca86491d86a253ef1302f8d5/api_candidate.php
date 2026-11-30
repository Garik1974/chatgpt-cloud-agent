<?php
/**
 * ВикСейл — касса 26 v2.0 (19.10.2026). API «Финансы → Оплаты» дашборда 59: ВСЕ оплаты сайта одним списком для Бухгалтера.
 *  GET ?action=list&period=1|7|30|90|month|prev&status=all|paid|wait|fail|refund&kind=all|order|topup&q=&page=   — кто, что, сколько, способ, статус, чек
 *  GET ?action=summary&period=…   — итоги: оплачено деньгами, ВикКойнами, ждут, отказы, возвраты, без чека
 *  GET ?action=export&period=…    — CSV для Бухгалтера (UTF-8 с BOM, «;»)
 * Только чтение. Источник — единый учёт ТЗ v7: vs_orders, vs_wallet_topups, vs_receipts (чек), vs_yk_events (расхождения). Своего учёта НЕТ.
 * Доступ делегирован действующим vsdAdmin, vsdGate и vsdFinanceEnter: вход, 2FA, роли/допуски, код категории, журнал. Политика прав здесь не дублируется.
 * Наружу: суммы (это «Финансы»), имя и ID покупателя, почта — ТОЛЬКО маской; номеров карт и ключей в учёте нет вообще. Ошибки — коды без подробностей.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/Integrations.php';                                       // 25: VS_INT_CATALOG (названия банков)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';                                // 59: vsdAdmin, vsdGate, vsdFinanceEnter
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
vsdGate($A, 'login');
vsdFinanceEnter($A, 'fin_payments', true);                                                            // чужим — 404 + письмо Владельцу; код «Финансов»; журнал
if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') vslErr(405, 'METHOD');
$action = vslGet('action', ['list', 'summary', 'export'], 'list');
vslRate('fpay_' . $action, (int)$A['id'], $action === 'export' ? 20 : 300, 600);

$period = vslGet('period', ['1', '7', '30', '90', 'month', 'prev'], '30');
$status = vslGet('status', ['all', 'paid', 'wait', 'fail', 'refund'], 'all');
$kind = vslGet('kind', ['all', 'order', 'topup'], 'all');
$qtext = vslText($_GET['q'] ?? '', 60);
$page = max(1, min(5000, (int)($_GET['page'] ?? 1)));
/* Границы периода — МСК (как 31 и 70); «Сегодня» начинается в московскую полночь. */
function fpPeriodBounds(string $period, DateTimeImmutable $now): array {
    $now = $now->setTimezone(new DateTimeZone('Europe/Moscow'));
    if ($period === '1') { $from = $now->setTime(0, 0, 0); $to = $now; }
    elseif ($period === 'month') { $from = $now->modify('first day of this month')->setTime(0, 0); $to = $now; }
    elseif ($period === 'prev') { $from = $now->modify('first day of last month')->setTime(0, 0); $to = $now->modify('first day of this month')->setTime(0, 0); }
    else { $from = $now->modify('-' . (int)$period . ' days'); $to = $now; }
    return [$from, $to];
}
[$from, $to] = fpPeriodBounds($period, new DateTimeImmutable('now', new DateTimeZone('Europe/Moscow')));
$f = $from->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s'); $t = $to->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s');

$ST = ['paid' => "('paid','active','done','scheduled','succeeded','partially_refunded')", 'wait' => "('awaiting_payment','pending','draft')",
       'fail' => "('cancelled','failed','canceled')", 'refund' => "('refunded','partially_refunded')"];
/* Один список из двух таблиц учёта ТЗ: заказы услуг и пополнения Кошелька */
$sqlO = "SELECT 'order' AS kind, o.id, o.user_id, o.product_type AS what, o.product_code AS code, o.listing_id, o.price_final_kop AS total_kop, o.paid_money_kop AS money_kop,
                o.paid_bonus_kop AS coins_kop, o.pay_method, o.yk_payment_id, o.status, o.created_at, o.receipt_email,
                (SELECT r.id FROM vs_receipts r WHERE r.order_id = o.id ORDER BY r.id DESC LIMIT 1) AS receipt_id
         FROM vs_orders o WHERE o.created_at >= ? AND o.created_at < ?" . ($status !== 'all' ? ' AND o.status IN ' . $ST[$status] : '');
$sqlT = "SELECT 'topup' AS kind, w.id, w.user_id, 'topup' AS what, 'main' AS code, NULL AS listing_id, w.amount_kop AS total_kop, w.amount_kop AS money_kop,
                0 AS coins_kop, 'yookassa' AS pay_method, w.yk_payment_id, w.status, w.created_at, w.receipt_email,
                (SELECT r.id FROM vs_receipts r WHERE r.topup_id = w.id ORDER BY r.id DESC LIMIT 1) AS receipt_id
         FROM vs_wallet_topups w WHERE w.created_at >= ? AND w.created_at < ?" . ($status !== 'all' ? ' AND w.status IN ' . $ST[$status] : '');
$parts = []; $args = [];
if ($kind !== 'topup') { $parts[] = $sqlO; array_push($args, $f, $t); }
if ($kind !== 'order') { $parts[] = $sqlT; array_push($args, $f, $t); }
$union = '(' . implode(' UNION ALL ', $parts) . ')'; // UNION целиком — одна производная таблица x
$where = '';
if ($qtext !== '') {                                                                                 // поиск: № оплаты, ID покупателя, код услуги
    if (preg_match('/^\d{1,12}$/', $qtext)) { $where = ' WHERE x.id = ? OR x.user_id = ?'; array_push($args, (int)$qtext, (int)$qtext); }
    else { $where = ' WHERE x.what LIKE ? OR x.code LIKE ?'; $like = '%' . addcslashes($qtext, '%_\\') . '%'; array_push($args, $like, $like); }
}
/* Ошибка источника не должна превращаться в пустой список или нулевую сводку. */
function fpSelectRows($db, string $sql, array $args): array {
    $st = $db->prepare($sql);
    if ($st === false || $st->execute($args) !== true) throw new RuntimeException('FIN_PAYMENTS_SELECT');
    $rows = $st->fetchAll(PDO::FETCH_ASSOC);
    $code = $st->errorCode();
    if (!is_array($rows) || ($code !== null && $code !== '00000')) throw new RuntimeException('FIN_PAYMENTS_FETCH');
    return $rows;
}
function fpSummaryInteger($value, bool $nonNegative = false): int {
    if (!is_int($value) && !(is_string($value) && preg_match('/^-?\d+$/', $value))) throw new RuntimeException('FIN_PAYMENTS_AGGREGATE');
    $number = filter_var($value, FILTER_VALIDATE_INT);
    if ($number === false || ($nonNegative && $number < 0)) throw new RuntimeException('FIN_PAYMENTS_AGGREGATE');
    return $number;
}
try {
$db = db();
$names = ['promo' => 'Продвижение', 'promo_package' => 'Пакет продвижения', 'vip' => 'VIP-статус', 'subscription' => 'Подписка', 'placement_single' => 'Разовое размещение',
          'placement_pack' => 'Пакет размещений', 'supporter' => 'ВикДруг', 'topup' => 'Пополнение Кошелька', 'seller_offer' => 'Спецпредложение', 'seller_mailing' => 'Рассылка',
          'site_link' => 'Ссылка на сайт', 'extra_photos' => 'Доп. фото', 'listing_video' => 'Видео к объявлению', 'photo_pack' => 'Доп. фото (недвижимость)',
          'auto_history' => 'Отчёт об истории авто', 'goods_order' => 'Заказ в магазине', 'delivery' => 'Доставка', 'ad_banner' => 'Реклама: нативная карточка'];
$stT = ['paid' => 'оплачено', 'active' => 'оплачено', 'done' => 'оплачено', 'scheduled' => 'оплачено, запуск по расписанию', 'succeeded' => 'оплачено',
        'awaiting_payment' => 'ждёт банк', 'pending' => 'ждёт банк', 'draft' => 'ждёт банк', 'cancelled' => 'отказ / отмена', 'canceled' => 'отказ / отмена', 'failed' => 'отказ',
        'refunded' => 'возврат', 'partially_refunded' => 'частичный возврат'];
function fpWay(array $r): string {
    if ($r['pay_method'] === 'wallet') return 'Кошелёк';
    $p = (string)$r['yk_payment_id'];
    if ($p === '' || str_starts_with($p, 'new:')) return '—';
    if (str_starts_with($p, 'testbank:')) return 'тестовый банк';
    $c = str_contains($p, ':') ? explode(':', $p, 2)[0] : 'yookassa';
    return (string)(VS_INT_CATALOG[$c]['title'] ?? $c);                                              // метод (карта/СБП) знает банк; в учёте — банк
}
function fpMask(?string $e): string { $e = (string)$e; $i = strpos($e, '@'); return $i > 1 ? mb_substr($e, 0, 1) . '***' . substr($e, $i) : ''; }
$rub = fn(int $k) => number_format($k / 100, 2, ',', ' ');

if ($action === 'summary') {
    $groups = fpSelectRows($db, "SELECT x.status, x.kind, COUNT(*) c, SUM(x.money_kop) m, SUM(x.coins_kop) b, SUM(x.receipt_id IS NULL) nr FROM $union x$where GROUP BY x.status, x.kind", $args);
    $sum = ['paid_kop' => 0, 'coins' => 0, 'paid_n' => 0, 'wait_n' => 0, 'fail_n' => 0, 'refund_n' => 0, 'no_receipt_n' => 0, 'topup_kop' => 0];
    foreach ($groups as $r) {
        if (!is_array($r) || !isset($r['status'], $r['kind']) || !is_string($r['status']) || !in_array($r['kind'], ['order', 'topup'], true)) throw new RuntimeException('FIN_PAYMENTS_AGGREGATE');
        foreach (['c', 'm', 'b', 'nr'] as $field) {
            if (!array_key_exists($field, $r)) throw new RuntimeException('FIN_PAYMENTS_AGGREGATE');
            $r[$field] = fpSummaryInteger($r[$field], $field === 'c' || $field === 'nr');
        }
        $s = (string)$r['status'];
        if (str_contains($ST['paid'], "'$s'")) { $sum['paid_n'] += (int)$r['c']; $sum['paid_kop'] += (int)$r['m']; $sum['coins'] += intdiv((int)$r['b'], 100); $sum['no_receipt_n'] += (int)$r['nr']; if ($r['kind'] === 'topup') $sum['topup_kop'] += (int)$r['m']; if ($s === 'partially_refunded') $sum['refund_n'] += (int)$r['c']; } // частичный возврат входит в оба счётчика; денежная семантика сохранена
        elseif (str_contains($ST['wait'], "'$s'")) $sum['wait_n'] += (int)$r['c'];
        elseif (str_contains($ST['refund'], "'$s'")) $sum['refund_n'] += (int)$r['c'];
        else $sum['fail_n'] += (int)$r['c'];
    }
    $diff = fpSelectRows($db, "SELECT COUNT(*) AS diff_n FROM vs_yk_events WHERE processed_at >= ? AND processed_at < ? AND result IN ('amount_mismatch','foreign_recipient','test_blocked','refund_late')", [$f, $t]);
    if (count($diff) !== 1 || !is_array($diff[0]) || !array_key_exists('diff_n', $diff[0])) throw new RuntimeException('FIN_PAYMENTS_COUNT');
    $sum['diff_n'] = fpSummaryInteger($diff[0]['diff_n'], true);
    $sum['paid'] = $rub($sum['paid_kop']); $sum['topup'] = $rub($sum['topup_kop']); unset($sum['paid_kop'], $sum['topup_kop']);
    vslOk(['ok' => true, 'summary' => $sum, 'from' => $from->format('Y-m-d'), 'to' => $to->format('Y-m-d')]);
}
$cap = $action === 'export' ? 20000 : 50; $lim = $cap + 1; $off = $action === 'export' ? 0 : ($page - 1) * 50;
$raw = fpSelectRows($db, "SELECT x.*, u.name AS user_name FROM $union x LEFT JOIN users u ON u.id = x.user_id$where ORDER BY x.created_at DESC, x.id DESC, x.kind ASC LIMIT $lim OFFSET $off", $args);   // АДАПТЕР: users.name
$more = count($raw) > $cap;
if ($action === 'export' && $more) vslErr(413, 'EXPORT_TOO_LARGE', 'В выгрузке больше 20 000 оплат. Уточните период или фильтры.');
if ($more) $raw = array_slice($raw, 0, $cap);
$rows = [];
foreach ($raw as $r) {
    $rows[] = ['kind' => $r['kind'], 'id' => (int)$r['id'], 'at' => vslMsk($r['created_at']), 'user_id' => (int)$r['user_id'], 'user' => vslText((string)($r['user_name'] ?? ''), 60),
        'what' => $names[$r['what']] ?? 'Услуга', 'code' => vslText((string)$r['code'], 40), 'listing_id' => $r['listing_id'] ? (int)$r['listing_id'] : null,
        'total' => $rub((int)$r['total_kop']), 'money' => $rub((int)$r['money_kop']), 'coins' => intdiv((int)$r['coins_kop'], 100), 'way' => fpWay($r),
        'status' => $stT[$r['status']] ?? (string)$r['status'], 'receipt_id' => $r['receipt_id'] ? (int)$r['receipt_id'] : null, 'receipt_to' => fpMask($r['receipt_email'])];
}
if ($action === 'export') {
    // Сначала полностью собираем CSV. До успеха не отдаём ни заголовок CSV, ни частичные строки.
    $o = fopen('php://temp', 'w+');
    if ($o === false) throw new RuntimeException('FIN_PAYMENTS_CSV');
    try {
    if (fwrite($o, "\xEF\xBB\xBF") !== 3) throw new RuntimeException('FIN_PAYMENTS_CSV');
    if (fputcsv($o, ['Тип', '№', 'Дата (МСК)', 'ID покупателя', 'Покупатель', 'Что', 'Код', 'Объявление', 'Цена', 'Деньгами', 'ВикКойнами', 'Способ', 'Статус', 'Чек №', 'Почта для чека (маска)'], ';', '"', '') === false) throw new RuntimeException('FIN_PAYMENTS_CSV');
    foreach ($rows as $r) {
        $line = [$r['kind'] === 'topup' ? 'пополнение' : 'заказ', $r['id'], $r['at'], $r['user_id'], $r['user'], $r['what'], $r['code'], $r['listing_id'], $r['total'], $r['money'], $r['coins'], $r['way'], $r['status'], $r['receipt_id'], $r['receipt_to']];
        if (fputcsv($o, array_map(fn($v) => preg_match('/^[=+\-@\t\r]/', (string)$v) ? "'" . $v : $v, $line), ';', '"', '') === false) throw new RuntimeException('FIN_PAYMENTS_CSV');   // защита от формул в Excel
    }
    if (!rewind($o)) throw new RuntimeException('FIN_PAYMENTS_CSV');
    $csv = stream_get_contents($o);
    if ($csv === false) throw new RuntimeException('FIN_PAYMENTS_CSV');
    } finally { fclose($o); }
    vslAudit((int)$A['id'], 'fin_payments_export', ['period' => $period, 'rows' => count($rows)]);
    header('Content-Type: text/csv; charset=utf-8'); header('Content-Disposition: attachment; filename="viksale-oplaty-' . $from->format('Ymd') . '-' . $to->format('Ymd') . '.csv"');
    echo $csv;
    exit;
}
vslOk(['ok' => true, 'rows' => $rows, 'page' => $page, 'more' => $more]);
} catch (Throwable $e) {
    error_log('finpay read: ' . get_class($e));
    vslErr(503, 'FIN_PAYMENTS_UNAVAILABLE', 'Сведения об оплатах временно недоступны. Попробуйте позже.');
}

