<?php
/**
 * ВикСейл — пакет 59. Модуль «Интернет-магазин и Жалобы» нового дашборда (17.10.2026, правка shop1710; 18.10 — правка shop2: отзывы, каталог, ранжирование, выключатели, журнал).
 * Экраны vs-dash-shop.js: Сводка магазина, Заказы, Возвраты и споры, Товары на проверке, Продавцы, Отзывы о товарах, Каталог, Документы,
 * Ранжирование, Этапы и выключатели, Журнал магазина, Жалобы (общие).
 * НЕ дублируем: заказы/товары/компании — таблицы 52; возвраты, отзывы-ссылки, разделы — 55; жалобы — «Окно Пожаловаться» (vs_complaints);
 * очередь текстов — 32; колокольчик — 53 (vsAdminNotify); этап 3 и деньги — 60 (vsprStage) и «Финансы». Свои таблицы — только vs_dash_shop_*.
 * ЗАКОН «Финансы»: ни одной колонки *_kop не выбираем — в ответах только количества и статусы (проверка vsdsNoMoney перед выдачей).
 * Безопасность: подготовленные запросы, белые списки статусов/полей, экранирование LIKE, причины ≤ 1000 знаков, имена — маской, контакты не отдаём.
 */
declare(strict_types=1);
if (!function_exists('vsdsOn')) {
require_once __DIR__ . '/VsDashAccess.php';                                                     // + VsDash.php, config59.php

/* ---------- 0. АДАПТЕР: таблицы живого сайта (проверить на этапе 0) ---------- */
define('VSDS_T', [
    'orders' => 'vs_biz_orders', 'items' => 'vs_biz_order_items', 'products' => 'vs_biz_products', 'companies' => 'vs_biz_companies', 'audit' => 'vs_biz_audit',
    'returns' => 'vs_shop_returns', 'return_items' => 'vs_shop_return_items', 'return_log' => 'vs_shop_return_log', 'rlinks' => 'vs_shop_review_links', 'sections' => 'vs_shop_sections',
    'reviews' => 'reviews', 'verif' => 'vs_verifications', 'complaints' => 'vs_complaints', 'c_reasons' => 'vs_complaint_reasons', 'c_groups' => 'vs_complaint_groups',
    'automod' => 'vs_automod_queue', 'settings' => 'vs_settings',
    'case' => 'vs_dash_shop_case', 'adj' => 'vs_dash_shop_rank_adj', 'note' => 'vs_dash_shop_note', 'watch' => 'vs_dash_shop_watch',
]);
/* «Менеджер №07» (17.10.2026, решение Игоря): ФИО сотрудников ВикСейл в магазине НЕ выводятся нигде (продавцы, история, отзывы, выдача, выключатели,
 * журнал, выгрузки). Только номер. Связка «номер → сотрудник» — общая внутренняя таблица vs_dash_mgr_no (раздел VIP, sql/dash59_vip_install.sql),
 * видят только Владелец и Бухгалтер (VIP → «Номера менеджеров»). */
function vsdsMgr(int $adminId): string {
    // A summary read must not allocate a missing manager number or call an allocating adapter.
    if (vsdsStrictReadState()) {
        if ($adminId <= 0) return '—';
        $n = (int)vsdsVal('SELECT mgr_no FROM vs_dash_mgr_no WHERE admin_id = ?', [$adminId]);
        return $n ? 'Менеджер №' . str_pad((string)$n, 2, '0', STR_PAD_LEFT) : 'Менеджер';
    }
    if (function_exists('vsdvMgr')) return vsdvMgr($adminId);
    static $cache = [];
    if ($adminId <= 0) return '—';
    if (!isset($cache[$adminId])) {
        $n = (int)vsdsVal('SELECT mgr_no FROM vs_dash_mgr_no WHERE admin_id = ?', [$adminId]);
        for ($try = 0; !$n && $try < 3; $try++) {
            try { vsdsQ('INSERT IGNORE INTO vs_dash_mgr_no (admin_id, mgr_no, created_at) SELECT ?, COALESCE(MAX(mgr_no), 0) + 1, UTC_TIMESTAMP() FROM vs_dash_mgr_no', [$adminId]); } catch (Throwable $e) { error_log('shop59 mgr_no: ' . get_class($e)); }
            $n = (int)vsdsVal('SELECT mgr_no FROM vs_dash_mgr_no WHERE admin_id = ?', [$adminId]);
        }
        $cache[$adminId] = $n;
    }
    return $cache[$adminId] ? 'Менеджер №' . str_pad((string)$cache[$adminId], 2, '0', STR_PAD_LEFT) : 'Менеджер';
}
/** список для выбора менеджера продавца: [[admin_id, «Менеджер №07 — Модератор»]] — без фамилий */
function vsdsTeam(): array {
    return array_map(fn($r) => [(int)$r['admin_id'], vsdsMgr((int)$r['admin_id']) . (isset(VSDASH_ROLE_T[vsdRoleNorm((string)$r['role'])]) ? ' — ' . VSDASH_ROLE_T[vsdRoleNorm((string)$r['role'])] : '')],
        vsdsAll("SELECT r.admin_id, MIN(r.role) role FROM vs_admin_roles r WHERE r.role IN ('owner','admin','moderator','moder','support') GROUP BY r.admin_id ORDER BY r.admin_id LIMIT 50"));
}
/** кто что может (Владелец — всё; роли 59, 'moder' 53 = 'moderator') */
define('VSDS_CAN', [
    'home' => ['admin', 'moderator', 'support'], 'orders' => ['admin', 'moderator', 'support', 'accountant'], 'order_cancel' => ['admin'], 'order_contact' => ['admin', 'moderator', 'support', 'accountant'],
    'disputes' => ['admin', 'moderator', 'accountant'], 'moder' => ['admin', 'moderator'], 'sellers' => ['admin', 'moderator'], 'seller_limit' => ['admin'],
    'reviews' => ['admin', 'moderator'], 'catalog' => ['admin', 'moderator'], 'catalog_edit' => ['admin'], 'docs' => [], 'rank' => [],
    'flags' => ['admin'], 'stage' => [], 'log' => ['admin'], 'complaints' => ['admin', 'moderator', 'support', 'accountant'], 'export' => ['admin'],   /* ОТВЕТЫ ИГОРЯ 18-10: роль security убрана из log/export */
]);   // Бухгалтер (финансовый директор, 17.10): заказы, споры и возвраты; жалобы — только по деньгам (VSDS_CMP_ACC)
/** Жалобы «по деньгам» для Бухгалтера: всё о заказах + эти причины. АДАПТЕР: сверить коды с vs_complaint_reasons («Окно Пожаловаться»). */
define('VSDS_CMP_ACC', ['danger_fraud', 'abuse_blackmail', 'notme_delivery', 'notme_payment', 'untrue_payment', 'other_payment']);
function vsdsCmpAccSql(): string { return "(x.target_type = 'order' OR x.reason_code IN (" . implode(',', array_map(fn($c) => "'" . preg_replace('/[^a-z_]/', '', $c) . "'", VSDS_CMP_ACC)) . '))'; }   // только из константы
define('VSDS_ORDER_ST', ['new', 'awaiting_payment', 'confirmed', 'packed', 'shipped', 'ready', 'done', 'cancelled']);
define('VSDS_RET_ST', ['new', 'seller_ok', 'seller_refused', 'dispute', 'admin_ok', 'admin_refused', 'refunded', 'closed', 'cancelled']);
define('VSDS_REASONS', ['not_fit', 'changed', 'defect', 'wrong', 'damaged']);
define('VSDS_MOD_REASONS', ['Фото не соответствует товару', 'Контакты в описании', 'Запрещённый товар', 'Нет кода маркировки', 'Недостоверная скидка', 'Описание не соответствует товару',
    'Самозанятый: не собственное производство', 'Контрафакт или чужой товарный знак', 'Другое']);
define('VSDS_LADDER', ['Предупреждение', 'Снять товары с показа', 'Ограничить показ магазина', 'Приостановить приём заказов', 'Прекратить участие в магазине']);
define('VSDS_CMP_DEC', ['take' => 'in_review', 'hide' => 'accepted', 'edit_request' => 'accepted', 'support' => 'accepted', 'keep' => 'rejected', 'duplicate' => 'duplicate', 'escalate' => 'in_review']);
define('VSDS_FLAGS', ['shop.enabled', 'shop.reviews', 'shop.questions', 'shop.promo_codes', 'shop.recs', 'shop.recs_personal', 'shop.review_platform_reply', 'shop.delivery_services', 'shop.pay_online', 'shop.returns_online']);   // shop2: + персональные рекомендации, ответ ВикСейл
define('VSDS_FLAGS_OWNER', ['shop.recs_personal', 'shop.pay_online', 'shop.returns_online']);

function vsdsOn(): bool { return vsdOn() && filter_var(vsdFlag('shop_module', true), FILTER_VALIDATE_BOOLEAN); }
function vsdsCan(array $A, string $w): bool { return $A['role'] === 'owner' || in_array($A['role'], VSDS_CAN[$w] ?? [], true) || (function_exists('vsdSetupAdminOk') && vsdSetupAdminOk((string)($A['role'] ?? ''), $w)); }   // + наладка (17.10)
function vsdsNeed(array $A, string $w): void { if (!vsdsCan($A, $w)) vslErr(404, 'NOT_FOUND', 'Раздел недоступен для вашей роли'); }     // 404, а не 403 — не раскрываем
function vsdsT(string $k): string { return VSDS_T[$k]; }
/** AP-043: strict reads are request-local and enabled only around home/watchers. */
function vsdsStrictReadState(?bool $set = null): bool {
    static $strict = false; $previous = $strict;
    if ($set !== null) $strict = $set;
    return $previous;
}
function vsdsStrictRead(callable $read) {
    $previous = vsdsStrictReadState(true);
    try { return $read(); } finally { vsdsStrictReadState($previous); }
}
function vsdsQ(string $sql, array $p = []): PDOStatement {
    $strict = vsdsStrictReadState();
    if ($strict && !preg_match('/^\s*SELECT\b/i', $sql)) throw new RuntimeException('Shop read-only scope');
    $st = vsdDb()->prepare($sql);
    if ($strict && !$st) throw new RuntimeException('Shop read unavailable');
    $ok = $st->execute($p);
    if ($strict && !$ok) throw new RuntimeException('Shop read unavailable');
    return $st;
}
function vsdsAll(string $sql, array $p = []): array {
    try {
        $st = vsdsQ($sql, $p); $rows = $st->fetchAll(PDO::FETCH_ASSOC);
        if (vsdsStrictReadState() && $st->errorCode() !== '00000') throw new RuntimeException('Shop read unavailable');
        return $rows;
    }
    catch (Throwable $e) {
        error_log('dash59 shop rows: ' . get_class($e) . ' ' . substr(md5($sql), 0, 8));
        if (vsdsStrictReadState()) throw new RuntimeException('Shop read unavailable', 0, $e);
        return [];
    }
}
function vsdsVal(string $sql, array $p = []) {
    try {
        $st = vsdsQ($sql, $p); $v = $st->fetchColumn();
        if (vsdsStrictReadState() && $st->errorCode() !== '00000') throw new RuntimeException('Shop read unavailable');
        return $v === false ? null : $v;
    } catch (Throwable $e) {
        error_log('dash59 shop val: ' . get_class($e));
        if (vsdsStrictReadState()) throw new RuntimeException('Shop read unavailable', 0, $e);
        return null;
    }
}
function vsdsLike(string $q): string { return '%' . addcslashes(mb_substr($q, 0, 100), '%_\\') . '%'; }
function vsdsReason($s, int $min = 10, int $max = 1000): string { $t = vslText((string)$s, $max, true); if (mb_strlen($t) < $min) vslErr(422, 'REASON', 'Причина — не короче ' . $min . ' знаков: её увидят стороны'); return $t; }
function vsdsHours(?string $utc): ?float { if (!$utc) return null; try { return round(((new DateTimeImmutable($utc, new DateTimeZone('UTC')))->getTimestamp() - time()) / 3600, 1); } catch (Throwable $e) { return null; } }
/** вторая защита закона «Финансы»: из ответа выбрасываются денежные ключи и суммы с «₽» */
function vsdsNoMoney($v) {
    if (is_array($v)) { $o = []; foreach ($v as $k => $x) { if (is_string($k) && preg_match('/(_kop|^price|^sum|^total|^amount|refund_kop)$/i', $k)) continue; $o[$k] = vsdsNoMoney($x); } return $o; }
    if (is_string($v)) return preg_replace('/\d[\d\s\x{00a0}.,]*\s?(₽|руб\.?)/u', '[сумма — в «Финансах»]', $v);
    return $v;
}
function vsdsOk(array $d): void { vslOk(vsdsNoMoney($d)); }
/** журнал: общий журнал магазина 52/55 (adm_shop_*) + журнал дашборда + журнал Владельца (если включён) */
function vsdsLog(array $A, string $act, string $target, array $meta = []): void {
    try { vsdsQ('INSERT INTO ' . vsdsT('audit') . ' (company_id, actor_kind, user_id, product_id, action, meta, created_at) VALUES (?, \'admin\', ?, NULL, ?, ?, UTC_TIMESTAMP())',
        [(int)($meta['company_id'] ?? 0), (int)$A['id'], 'adm_shop_' . substr(preg_replace('/[^a-z_]/', '', $act), 0, 50), json_encode(['t' => mb_substr($target, 0, 200)] + $meta, JSON_UNESCAPED_UNICODE)]); }
    catch (Throwable $e) { error_log('dash59 shop log: ' . get_class($e)); }
    vsdLog($A, 'shop_' . $act, $target, $meta);
    vsdOA($A, 'shop', 'change', $act . ': ' . mb_substr($target, 0, 120));
}
function vsdShopNotify(string $kind, string $title, string $link, array $roles, string $text = '', string $ref = '', string $sev = 'info'): void {
    if (function_exists('vsAdminNotify')) vsAdminNotify($kind, mb_substr($title, 0, 160), $link, $roles, mb_substr($text, 0, 400), $ref, $sev);
}
function vsdsUserNotify(int $uid, string $kind, string $text, string $link): void {                     // АДАПТЕР: уведомление пользователю (ТЗ v7 / 52 vsbNotify)
    if ($uid <= 0) return;
    if (function_exists('vsbNotify')) { vsbNotify($uid, $kind, ['text' => mb_substr($text, 0, 1000), 'link' => $link]); return; }
    if (function_exists('notifyUser')) notifyUser($uid, $kind, mb_substr($text, 0, 1000), $link);
}
function vsdsStage(): int { if (function_exists('vssStage')) return (int)vssStage(); if (function_exists('vsprStage')) return (int)vsprStage(); return 2; }

/* ---------- 1. Сводка ---------- */
function vsdsCounts(): array {
    $o = []; foreach (vsdsAll('SELECT status, COUNT(*) n FROM ' . vsdsT('orders') . ' WHERE created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY GROUP BY status') as $r) $o[$r['status']] = (int)$r['n'];
    foreach (VSDS_ORDER_ST as $s) $o[$s] = $o[$s] ?? 0;
    $lateC = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('orders') . " WHERE status = 'new' AND deadline_at < UTC_TIMESTAMP() + INTERVAL 12 HOUR");
    $lateS = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('orders') . " WHERE status IN ('confirmed','packed') AND confirmed_at < UTC_TIMESTAMP() - INTERVAL 2 DAY");
    $disp = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('returns') . " WHERE status IN ('new','seller_refused','dispute')");
    $dispLate = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('returns') . " WHERE (status = 'dispute' AND dispute_deadline < UTC_TIMESTAMP() + INTERVAL 1 DAY) OR (status = 'new' AND seller_deadline < UTC_TIMESTAMP())");
    $moder = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('products') . ' p JOIN vs_shop_seller_settings s ON s.company_id = p.company_id AND s.shop_on = 1 WHERE p.status = \'moderation\'');
    $revQ = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('rlinks') . ' l JOIN ' . vsdsT('reviews') . " r ON r.id = l.review_id WHERE r.status IN ('moderation','pending') OR (l.fraud_score >= 50 AND l.hidden = 0)");
    $cmp = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('complaints') . " WHERE target_type IN ('shop_review','product','seller','order') AND status IN ('new','in_review')");
    $cmpLate = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('complaints') . " WHERE target_type IN ('shop_review','product','seller','order') AND status IN ('new','in_review') AND due_at < UTC_TIMESTAMP()");
    $sel = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('verif') . " WHERE type = 'business' AND status IN ('manual','failed')");
    return ['o' => $o, 'lateConfirm' => $lateC, 'lateShip' => $lateS, 'disp' => $disp, 'dispLate' => $dispLate, 'moder' => $moder, 'revQ' => $revQ, 'cmp' => $cmp, 'cmpLate' => $cmpLate, 'sel' => $sel];
}
/** AP-043: package 52 company key and public business name; home fields only. */
function vsdsHomeSellers(): array {
    $rows = vsdsAll('SELECT c.company_id id, u.biz_name name, c.status st,
            (SELECT v.status FROM ' . vsdsT('verif') . " v WHERE v.user_id = c.company_id AND v.type = 'business' ORDER BY v.id DESC LIMIT 1) ver,
            (SELECT ROUND(100 * AVG(o.confirmed_at IS NOT NULL AND o.confirmed_at <= o.deadline_at)) FROM vs_biz_orders o WHERE o.company_id = c.company_id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) sla,
            (SELECT ROUND(100 * AVG(o.status = 'cancelled' AND o.cancelled_by IN ('seller','system')), 1) FROM vs_biz_orders o WHERE o.company_id = c.company_id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) cancel
        FROM " . vsdsT('companies') . ' c JOIN users u ON u.id = c.company_id JOIN vs_shop_seller_settings s ON s.company_id = c.company_id ORDER BY u.biz_name LIMIT 300');
    $out = [];
    foreach ($rows as $r) {
        $ver = (string)($r['ver'] ?? 'pending'); $sla = (int)($r['sla'] ?? 100);
        $cmp = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('complaints') . " WHERE subject_id = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY", [(int)$r['id']]);
        $st = $r['st'] === 'blocked' ? 'blocked' : ((int)vsdsVal("SELECT COUNT(*) FROM vs_dash_shop_case WHERE ref_type = 'seller_limit' AND ref_id = ? AND closed_at IS NULL AND (due_at IS NULL OR due_at > UTC_TIMESTAMP())", [(int)$r['id']]) ? 'limited' : 'active');
        if (!($sla < 80 || $cmp >= 5 || in_array($ver, ['failed', 'manual'], true))) continue;
        $out[] = ['id' => (int)$r['id'], 'name' => (string)$r['name'], 'st' => $st, 'ver' => $ver,
                  'sla' => $sla, 'cancel' => (float)($r['cancel'] ?? 0), 'compl30' => $cmp];
    }
    return $out;
}
function vsdsHome(array $A): array {
    $c = vsdsCounts(); $o = $c['o'];
    $after = $o['confirmed'] + $o['packed'] + $o['shipped'] + $o['ready'] + $o['done'];
    $funnel = [['Оформлено', array_sum($o)], ['Подтверждено продавцом', $after], ['Передано в доставку / к выдаче', $o['shipped'] + $o['ready'] + $o['done']], ['Получено покупателем', $o['done']],
        ['Возврат или спор', (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('returns') . ' WHERE created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY')]];
    $rating = ['avg' => (float)(vsdsVal('SELECT ROUND(AVG(rating),1) FROM ' . vsdsT('rlinks') . ' WHERE hidden = 0') ?? 0), 'rev30' => (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('rlinks') . ' WHERE created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY'),
        'sus' => (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('rlinks') . ' WHERE fraud_score >= 50 AND hidden = 0')];
    $problem = vsdsHomeSellers();
    $tasks = [];
    foreach (vsdsAll('SELECT number, dispute_deadline FROM ' . vsdsT('returns') . " WHERE status = 'dispute' ORDER BY dispute_deadline LIMIT 3") as $r) $tasks[] = ['t' => 'Решить спор ' . $r['number'] . ' — срок ' . vsdMsk($r['dispute_deadline']), 's' => 'shop_disputes', 'id' => $r['number'], 'bad' => 1];
    if ($c['lateShip']) $tasks[] = ['t' => 'Заказы без отправки более 2 суток: ' . $c['lateShip'], 's' => 'shop_orders', 'view' => 'late', 'bad' => 1];
    if ($c['moder']) $tasks[] = ['t' => 'Товары на проверке: ' . $c['moder'], 's' => 'shop_moder'];
    if ($c['sel']) $tasks[] = ['t' => 'Продавцы ждут проверки: ' . $c['sel'], 's' => 'shop_sellers', 'view' => 'verify'];
    if ($rating['sus']) $tasks[] = ['t' => 'Подозрительные отзывы: ' . $rating['sus'], 's' => 'shop_reviews', 'view' => 'sus'];
    if ($c['cmpLate']) $tasks[] = ['t' => 'Жалобы магазина с истёкшим сроком: ' . $c['cmpLate'], 's' => 'complaints', 'view' => 'shop', 'bad' => 1];
    return ['c' => $c, 'stage' => vsdsStage(), 'funnel' => $funnel, 'rating' => $rating, 'problem' => array_slice($problem, 0, 6), 'tasks' => $tasks];
}
function vsdsWatchers(): array {                                                                       // состояние ботов-наблюдателей (реестр 56 + vs_dash_shop_watch)
    $out = [];
    $names = ['shop_watch' => ['Сторож сроков магазина', 'каждую минуту', '55'], 'complaints_burst' => ['Счётчик всплеска жалоб', 'каждые 10 минут', '59'], 'review_guard' => ['Проверка отзывов магазина', 'при каждом отзыве + ночью', '55'], 'automod' => ['Автомодератор и словарь', 'в 03:15', '32']];
    $rows = []; foreach (vsdsAll('SELECT code, lamp, summary FROM ' . vsdsT('watch')) as $r) $rows[$r['code']] = $r;
    foreach ($names as $k => $n) {
        $r = $rows[$k] ?? null; $bot = function_exists('vsBotsGet') ? vsBotsGet($k) : null;                // АДАПТЕР: API 56
        $lamp = $bot && empty($bot['enabled']) ? 'off' : ($bot && ($bot['status'] ?? '') === 'error' ? 'bad' : ($r['lamp'] ?? 'on'));
        $out[] = ['code' => $k, 't' => $n[0], 'lamp' => in_array($lamp, ['on', 'wait', 'off', 'bad'], true) ? $lamp : 'on', 's' => (string)($r['summary'] ?? 'Ждёт первого запуска'), 'when' => $n[1], 'p' => $n[2]];
    }
    return $out;
}

/* ---------- 2. Заказы ---------- */
function vsdsOrderRow(array $r): array {
    return ['id' => $r['number'], 'title' => (string)$r['title'], 'qty' => (int)$r['qty'], 'buyer' => (string)$r['buyer_short'], 'buyer_id' => (int)($r['buyer_id'] ?? 0), 'seller' => (string)$r['company'], 'seller_id' => (int)$r['company_id'],   // 17.10 связи: buyer_id → «Покупатель» (users); колонку сверить в vs_biz_orders и добавить в VSDS_ORDER_SQL
        'status' => (string)$r['status'], 'created' => vsdMsk($r['created_at'], 'd.m H:i'), 'pay' => in_array($r['pay'], ['on_receipt', 'direct', 'online'], true) ? $r['pay'] : 'on_receipt',
        'del' => (string)$r['delivery'], 'del_t' => ['pickup' => 'Самовывоз из пункта продавца', 'courier' => 'Курьер продавца', 'service' => 'Служба доставки (пакет 61)'][$r['delivery']] ?? '—',
        'track' => (string)($r['delivery_code'] ?? ''), 'city' => (string)($r['city'] ?? ''), 'confirm_left' => $r['status'] === 'new' ? vsdsHours($r['deadline_at']) : null,
        'ship_left' => in_array($r['status'], ['confirmed', 'packed'], true) && $r['confirmed_at'] ? vsdsHours((new DateTimeImmutable($r['confirmed_at'], new DateTimeZone('UTC')))->modify('+2 day')->format('Y-m-d H:i:s')) + (float)($r['ext_h'] ?? 0) : null,
        'ret' => (string)($r['ret'] ?? ''), 'n' => (int)$r['id'] % 8, 'k' => 'box'];
}
define('VSDS_ORDER_SQL', 'SELECT o.id, o.number, o.status, o.created_at, o.deadline_at, o.confirmed_at, o.received_at, o.pay, o.delivery, o.delivery_code, o.buyer_short, o.company_id,
      c.name company, (SELECT i.title FROM vs_biz_order_items i WHERE i.order_id = o.id ORDER BY i.id LIMIT 1) title, (SELECT SUM(i.qty) FROM vs_biz_order_items i WHERE i.order_id = o.id) qty,
      (SELECT r.number FROM vs_shop_returns r WHERE r.order_id = o.id ORDER BY r.id DESC LIMIT 1) ret, (SELECT COALESCE(SUM(n.ext_h),0) FROM vs_dash_shop_note n WHERE n.order_id = o.id) ext_h, NULL city
    FROM vs_biz_orders o JOIN vs_biz_companies c ON c.id = o.company_id');                      // АДАПТЕР: без *_kop; город — из адреса не берём (152-ФЗ), только город склада, если есть
function vsdsOrders(array $f): array {
    $w = []; $p = [];
    switch ($f['view'] ?? 'active') {
        case 'active': $w[] = "o.status NOT IN ('done','cancelled')"; break;
        case 'new': $w[] = "o.status = 'new'"; break;
        case 'late': $w[] = "((o.status = 'new' AND o.deadline_at < UTC_TIMESTAMP() + INTERVAL 12 HOUR) OR (o.status IN ('confirmed','packed') AND o.confirmed_at < UTC_TIMESTAMP() - INTERVAL 2 DAY))"; break;
        case 'done': $w[] = "o.status = 'done'"; break; case 'cancelled': $w[] = "o.status = 'cancelled'"; break;
        case 'ret': $w[] = 'EXISTS (SELECT 1 FROM vs_shop_returns r WHERE r.order_id = o.id)'; break;
    }
    if (in_array($f['status'] ?? '', VSDS_ORDER_ST, true)) { $w[] = 'o.status = ?'; $p[] = $f['status']; }
    if (in_array($f['del'] ?? '', ['pickup', 'courier', 'service'], true)) { $w[] = 'o.delivery = ?'; $p[] = $f['del']; }
    if (($f['q'] ?? '') !== '') { $w[] = '(o.number LIKE ? OR c.name LIKE ? OR o.buyer_short LIKE ?)'; $l = vsdsLike($f['q']); array_push($p, $l, $l, $l); }
    $rows = vsdsAll(VSDS_ORDER_SQL . ($w ? ' WHERE ' . implode(' AND ', $w) : '') . ' ORDER BY o.created_at DESC LIMIT 200', $p);
    return ['items' => array_map('vsdsOrderRow', $rows), 'total' => count($rows)];
}
function vsdsOrderId(string $num): array { if (!preg_match('/^VS-\d{6}-\d{5}$/', $num)) vslErr(422, 'BAD_ID', 'Неверный номер заказа'); $r = vsdsAll(VSDS_ORDER_SQL . ' WHERE o.number = ?', [$num]); if (!$r) vslErr(404, 'NOT_FOUND', 'Заказ не найден'); return $r[0]; }
function vsdsOrder(array $A, string $num): array {
    $r = vsdsOrderId($num); $o = vsdsOrderRow($r);
    $tl = [['at' => vsdMsk($r['created_at']), 't' => 'Заказ оформлен · оплата ' . ($o['pay'] === 'direct' ? 'по счёту продавца' : ($o['pay'] === 'online' ? 'через ВикСейл' : 'при получении')), 'c' => 'ok', 'who' => 'покупатель']];
    if ($r['confirmed_at']) $tl[] = ['at' => vsdMsk($r['confirmed_at']), 't' => 'Продавец подтвердил заказ', 'c' => 'ok', 'who' => 'продавец'];
    if ($r['received_at']) $tl[] = ['at' => vsdMsk($r['received_at']), 't' => 'Покупатель нажал «Я получил заказ»', 'c' => 'ok', 'who' => 'покупатель'];
    foreach (vsdsAll('SELECT action, meta, created_at, actor_kind FROM ' . vsdsT('audit') . " WHERE action LIKE 'adm_shop_order%' AND JSON_UNQUOTE(JSON_EXTRACT(meta,'$.order')) = ? ORDER BY id", [$num]) as $e)
        $tl[] = ['at' => vsdMsk($e['created_at']), 't' => (string)(json_decode((string)$e['meta'], true)['t'] ?? $e['action']), 'c' => 'bot', 'who' => 'сотрудник ВикСейл'];
    usort($tl, fn($a, $b) => strcmp($a['at'], $b['at']));
    $o['tl'] = $tl; $o['msgs'] = function_exists('vsdChatByOrder') ? vsdChatByOrder($A, (int)$r['id'], 5) : [];   // АДАПТЕР: последние сообщения (VsDashChat, просмотр в журнал)
    $o['note'] = (string)(vsdsVal('SELECT note FROM ' . vsdsT('note') . " WHERE order_id = ? AND note <> '' ORDER BY id DESC LIMIT 1", [(int)$r['id']]) ?? '');
    $s = vsdsSellers(['id' => (int)$r['company_id']]); $o['seller_full'] = $s[0] ?? null;
    vsdLog($A, 'shop_order_view', $num);
    return $o;
}
function vsdsOrderAct(array $A, array $in): array {
    $r = vsdsOrderId((string)($in['id'] ?? '')); $act = (string)($in['act'] ?? ''); $oid = (int)$r['id']; $num = $r['number'];
    switch ($act) {
        case 'cancel':
            if (!vsdsCan($A, 'order_cancel')) vslErr(403, 'FORBIDDEN', 'Отменяют заказ Владелец и Администратор');
            $why = vsdsReason($in['reason'] ?? '');
            vsdDb()->beginTransaction();
            try {
                $st = vsdsQ('SELECT status, pay_status FROM ' . vsdsT('orders') . ' WHERE id = ? FOR UPDATE', [$oid])->fetch(PDO::FETCH_ASSOC);
                if (!in_array($st['status'], ['new', 'confirmed', 'awaiting_payment', 'packed'], true)) throw new VslFail(409, 'BAD_STATUS', [], 'Этот заказ уже нельзя отменить — откройте спор или возврат');
                if (($st['pay_status'] ?? 'none') === 'paid') throw new VslFail(409, 'PAID_REFUND', [], 'Заказ оплачен через ВикСейл: отмена — через возврат денег в «Финансах» (Владелец)');
                vsdsQ('UPDATE ' . vsdsT('orders') . " SET status = 'cancelled', cancel_reason = ?, cancelled_by = 'admin' WHERE id = ?", ['Отменён ВикСейл: ' . $why, $oid]);
                if (function_exists('vssReleaseReserve')) vssReleaseReserve($oid);                     // АДАПТЕР 55: снять резерв
                vsdDb()->commit();
            } catch (Throwable $e) { vsdDb()->rollBack(); throw $e; }
            vsdsLog($A, 'order_cancel', $num, ['order' => $num, 'company_id' => (int)$r['company_id'], 't' => 'Отменён ВикСейл: ' . $why]);
            vsdsUserNotify((int)$r['company_id'], 'shop_order_cancelled', 'Заказ ' . $num . ' отменён ВикСейл: ' . $why, '/account/business/?tab=orders');
            return ['ok' => true];
        case 'extend':
            $h = (int)($in['hours'] ?? 24); if (!in_array($h, [12, 24, 48, 72], true)) vslErr(422, 'BAD_VALUE', 'Продление — 12, 24, 48 или 72 часа');
            $why = vsdsReason($in['reason'] ?? '', 5, 300);
            vsdsQ('INSERT INTO ' . vsdsT('note') . ' (order_id, admin_id, ext_h, note, created_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())', [$oid, (int)$A['id'], $h, 'Продление: ' . $why]);
            if ($r['status'] === 'new') vsdsQ('UPDATE ' . vsdsT('orders') . ' SET deadline_at = deadline_at + INTERVAL ? HOUR WHERE id = ?', [$h, $oid]);
            vsdsLog($A, 'order_extend', $num, ['order' => $num, 't' => 'Срок продлён на ' . $h . ' ч: ' . $why]);
            return ['ok' => true];
        case 'contact':
            if (!vsdsCan($A, 'order_contact')) vslErr(403, 'FORBIDDEN');
            $text = vsdsReason($in['text'] ?? '', 5, 2000); $to = in_array($in['to'] ?? '', ['seller', 'buyer', 'both'], true) ? $in['to'] : 'seller';
            vslRate('shop_contact', (int)$A['id'], 60, 3600);
            if ($to !== 'buyer') vsdsUserNotify((int)$r['company_id'], 'shop_admin_message', 'ВикСейл по заказу ' . $num . ': ' . $text, '/account/business/?tab=orders');
            if ($to !== 'seller') vsdsUserNotify((int)vsdsVal('SELECT buyer_user_id FROM ' . vsdsT('orders') . ' WHERE id = ?', [$oid]), 'shop_admin_message', 'ВикСейл по заказу ' . $num . ': ' . $text, '/account/purchases/');
            vsdsLog($A, 'order_contact', $num, ['order' => $num, 't' => 'Написали: ' . ['seller' => 'продавцу', 'buyer' => 'покупателю', 'both' => 'обеим сторонам'][$to]]);
            return ['ok' => true];
        case 'note':
            vsdsQ('INSERT INTO ' . vsdsT('note') . ' (order_id, admin_id, ext_h, note, created_at) VALUES (?, ?, 0, ?, UTC_TIMESTAMP())', [$oid, (int)$A['id'], vslText((string)($in['text'] ?? ''), 500, true)]);
            return ['ok' => true];
        case 'dispute':
            if (!vsdsCan($A, 'disputes')) vslErr(403, 'FORBIDDEN');
            $reason = in_array($in['reason'] ?? '', VSDS_REASONS, true) ? $in['reason'] : 'defect'; $text = vsdsReason($in['text'] ?? '');
            if (!function_exists('vssReturnCreateByAdmin')) vslErr(503, 'NOT_CONNECTED', 'Открыть спор от имени покупателя можно после правки 55-shop1710-1');
            $num2 = vssReturnCreateByAdmin($oid, $reason, $text, (int)$A['id']);                      // правка для 55 (patch): та же проверка сроков ЗоЗПП, статус dispute
            vsdsLog($A, 'dispute_open', $num2, ['order' => $num]);
            return ['ok' => true, 'id' => $num2];
    }
    vslErr(422, 'BAD_ACT', 'Неизвестное действие');
}

/* ---------- 3. Возвраты и споры ---------- */
function vsdsRetRow(array $r): array {
    $case = $r['case_state'] ?? null; $status = $case === 'escalated' ? 'escalated' : ($case === 'ask' && $r['status'] === 'dispute' ? 'ask' : $r['status']);
    $due = $status === 'dispute' || $status === 'escalated' ? vsdsHours($r['dispute_deadline']) : ($status === 'ask' ? vsdsHours($r['case_due']) : ($r['status'] === 'new' ? vsdsHours($r['seller_deadline']) : null));
    return ['id' => $r['number'], 'order' => $r['order_number'], 'title' => (string)$r['title'], 'reason' => $r['reason'], 'status' => $status, 'due' => $due, 'buyer' => (string)$r['buyer_short'], 'buyer_id' => (int)($r['buyer_id'] ?? 0), 'seller' => (string)$r['company'],
        'seller_id' => (int)$r['company_id'], 'opened' => vsdMsk($r['created_at']), 'items' => (int)$r['items'], 'part' => (int)$r['items'] < (int)$r['order_items'], 'k' => 'box', 'oi' => (int)$r['id'] % 8];
}
define('VSDS_RET_SQL', 'SELECT r.id, r.number, r.reason, r.status, r.text, r.seller_answer, r.admin_answer, r.photos, r.created_at, r.seller_deadline, r.dispute_deadline, r.company_id,
      o.number order_number, o.buyer_short, c.name company, (SELECT i.title FROM vs_biz_order_items i WHERE i.order_id = o.id ORDER BY i.id LIMIT 1) title,
      (SELECT COUNT(*) FROM vs_shop_return_items ri WHERE ri.return_id = r.id) items, (SELECT COUNT(*) FROM vs_biz_order_items i WHERE i.order_id = o.id) order_items,
      k.state case_state, k.due_at case_due
    FROM vs_shop_returns r JOIN vs_biz_orders o ON o.id = r.order_id JOIN vs_biz_companies c ON c.id = r.company_id
    LEFT JOIN vs_dash_shop_case k ON k.ref_type = \'return\' AND k.ref_id = r.id AND k.closed_at IS NULL');
function vsdsDisputes(array $f): array {
    $w = []; $p = [];
    switch ($f['view'] ?? 'open') {
        case 'open': $w[] = "r.status IN ('new','seller_refused','dispute')"; break;
        case 'decide': $w[] = "(r.status = 'dispute' OR (r.status = 'new' AND r.seller_deadline < UTC_TIMESTAMP()))"; break;
        case 'late': $w[] = "((r.status = 'dispute' AND r.dispute_deadline < UTC_TIMESTAMP() + INTERVAL 1 DAY) OR (r.status = 'new' AND r.seller_deadline < UTC_TIMESTAMP() + INTERVAL 1 DAY))"; break;
        case 'closed': $w[] = "r.status IN ('admin_ok','admin_refused','refunded','closed','cancelled','seller_ok')"; break;
    }
    if (in_array($f['reason'] ?? '', VSDS_REASONS, true)) { $w[] = 'r.reason = ?'; $p[] = $f['reason']; }
    if (($f['q'] ?? '') !== '') { $w[] = '(r.number LIKE ? OR o.number LIKE ? OR c.name LIKE ?)'; $l = vsdsLike($f['q']); array_push($p, $l, $l, $l); }
    $rows = array_map('vsdsRetRow', vsdsAll(VSDS_RET_SQL . ($w ? ' WHERE ' . implode(' AND ', $w) : '') . ' ORDER BY COALESCE(r.dispute_deadline, r.seller_deadline) LIMIT 200', $p));
    $RS = ['new' => ['wait', 'ждёт ответа продавца'], 'seller_ok' => ['on', 'продавец согласен'], 'seller_refused' => ['bad', 'продавец отказал'], 'dispute' => ['bad', 'спор — решить'], 'ask' => ['wait', 'ждём пояснений продавца'],
        'admin_ok' => ['on', 'решено в пользу покупателя'], 'admin_refused' => ['off', 'в возврате отказано'], 'refunded' => ['on', 'возврат завершён'], 'closed' => ['off', 'закрыто'], 'cancelled' => ['off', 'отозвана'], 'escalated' => ['bad', 'у Владельца']];
    $RT = ['not_fit' => 'Не подошёл', 'changed' => 'Передумал', 'defect' => 'Брак или недостаток', 'wrong' => 'Не тот товар', 'damaged' => 'Повреждён при доставке'];
    foreach ($rows as &$x) { $x['st'] = $RS[$x['status']] ?? ['off', $x['status']]; $x['reason_t'] = $RT[$x['reason']] ?? '—'; } unset($x);
    return ['items' => $rows, 'total' => count($rows)];
}
function vsdsRetGet(string $num): array { if (!preg_match('/^R-\d{6}-\d{5}$/', $num)) vslErr(422, 'BAD_ID', 'Неверный номер заявки'); $r = vsdsAll(VSDS_RET_SQL . ' WHERE r.number = ?', [$num]); if (!$r) vslErr(404, 'NOT_FOUND', 'Заявка не найдена'); return $r[0]; }
function vsdsDispute(array $A, string $num): array {
    $r = vsdsRetGet($num); $x = vsdsDisputes(['view' => 'all', 'q' => $num])['items'][0] ?? vsdsRetRow($r);
    $x['buyer_pos'] = (string)$r['text']; $x['seller_pos'] = (string)($r['seller_answer'] ?? '');
    $ph = json_decode((string)($r['photos'] ?? '[]'), true) ?: [];
    $x['ph'] = array_map(fn($i) => ['box', $i, 'Фото покупателя ' . ($i + 1)], array_keys(array_slice($ph, 0, 5)));     // сами файлы — по защищённой ссылке 55 (return-photo), здесь только список
    $x['seller_ph'] = [];
    $x['hist'] = array_map(fn($e) => ['at' => vsdMsk($e['created_at']), 't' => (string)$e['note'], 'c' => in_array($e['action'], ['dispute', 'late', 'seller_refused'], true) ? 'bad' : 'ok', 'who' => ['buyer' => 'покупатель', 'seller' => 'продавец', 'admin' => 'ВикСейл', 'system' => 'робот сроков'][$e['actor_kind']] ?? '—'],
        vsdsAll('SELECT action, actor_kind, COALESCE(note, action) note, created_at FROM ' . vsdsT('return_log') . ' WHERE return_id = ? ORDER BY id', [(int)$r['id']]));
    $x['msgs'] = [['who' => $x['buyer'], 'side' => 'b', 'at' => $x['opened'], 't' => $x['buyer_pos']]];
    if ($x['seller_pos'] !== '') $x['msgs'][] = ['who' => $x['seller'], 'side' => 's', 'at' => '', 't' => $x['seller_pos']];
    $x['order_full'] = ['status' => 'done'];
    vsdsLog($A, 'dispute_view', $num);                                                                  // 55: даже просмотр спора — в журнал
    return $x;
}
function vsdsDisputeAct(array $A, array $in): array {
    $r = vsdsRetGet((string)($in['id'] ?? '')); $rid = (int)$r['id']; $act = (string)($in['act'] ?? ''); $text = vslText((string)($in['text'] ?? ''), 1000, true);
    if (in_array($act, ['ok', 'refuse', 'partial'], true) && mb_strlen($text) < 10) vslErr(422, 'REASON', 'Обоснование — не короче 10 знаков: его увидят обе стороны');
    $can = $r['status'] === 'dispute' || ($r['status'] === 'new' && $r['seller_deadline'] < gmdate('Y-m-d H:i:s'));
    if (in_array($act, ['ok', 'refuse', 'partial'], true) && !$can) vslErr(409, 'BAD_STATUS', 'Решать можно спор или заявку, по которой продавец пропустил срок');
    $num = $r['number'];
    if (in_array($act, ['ok', 'partial', 'refuse'], true)) {
        vsdDb()->beginTransaction();
        try {
            vsdsQ('SELECT id FROM ' . vsdsT('returns') . ' WHERE id = ? FOR UPDATE', [$rid]);
            vsdsQ('UPDATE ' . vsdsT('returns') . ' SET status = ?, admin_answer = ?, admin_id = ? WHERE id = ?', [$act === 'refuse' ? 'admin_refused' : 'admin_ok', ($act === 'partial' ? 'Частичный возврат (' . max(1, (int)($in['items'] ?? 1)) . ' поз.): ' : '') . $text, (int)$A['id'], $rid]);
            vsdsQ('INSERT INTO ' . vsdsT('return_log') . " (return_id, actor_kind, actor_id, action, note, created_at) VALUES (?, 'admin', ?, ?, ?, UTC_TIMESTAMP())", [$rid, (int)$A['id'], $act === 'refuse' ? 'admin_refused' : 'admin_ok', mb_substr($text, 0, 1000)]);
            vsdsQ('UPDATE ' . vsdsT('case') . ' SET closed_at = UTC_TIMESTAMP() WHERE ref_type = \'return\' AND ref_id = ? AND closed_at IS NULL', [$rid]);
            vsdDb()->commit();
        } catch (Throwable $e) { vsdDb()->rollBack(); throw $e; }
        if ($act !== 'refuse') vsdShopNotify('shop_refund_task', 'Возврат по спору ' . $num . ' — оформить денежную часть', '/admin2/?s=fin_summary', ['owner', 'accountant'], 'Решение в пользу покупателя. Этап ' . vsdsStage() . ': ' . (vsdsStage() >= 3 ? 'возврат через кассу 26 — только Владелец.' : 'деньги возвращает продавец за 10 дней.'), 'shop_refund:' . $rid, 'warn');
        foreach ([(int)vsdsVal('SELECT buyer_user_id FROM ' . vsdsT('returns') . ' WHERE id = ?', [$rid]), (int)$r['company_id']] as $u) vsdsUserNotify($u, 'shop_return_decision', 'Решение по заявке ' . $num . ': ' . $text, '/account/purchases/');
    } elseif ($act === 'ask' || $act === 'escalate') {
        vsdsQ('UPDATE ' . vsdsT('case') . " SET closed_at = UTC_TIMESTAMP() WHERE ref_type = 'return' AND ref_id = ? AND closed_at IS NULL", [$rid]);
        vsdsQ('INSERT INTO ' . vsdsT('case') . ' (ref_type, ref_id, state, due_at, note, admin_id, created_at) VALUES (\'return\', ?, ?, UTC_TIMESTAMP() + INTERVAL ? HOUR, ?, ?, UTC_TIMESTAMP())
               ', [$rid, $act === 'ask' ? 'ask' : 'escalated', $act === 'ask' ? 72 : 48, mb_substr($text, 0, 1000), (int)$A['id']]);
        vsdsQ('INSERT INTO ' . vsdsT('return_log') . " (return_id, actor_kind, actor_id, action, note, created_at) VALUES (?, 'admin', ?, ?, ?, UTC_TIMESTAMP())", [$rid, (int)$A['id'], $act === 'ask' ? 'ask_seller' : 'escalated', mb_substr($text, 0, 1000)]);
        if ($act === 'ask') vsdsUserNotify((int)$r['company_id'], 'shop_return_ask', 'ВикСейл просит пояснения по заявке ' . $num . ' в течение 3 дней: ' . $text, '/account/business/?tab=returns');
        else vsdShopNotify('shop_dispute', 'Спор ' . $num . ' передан Владельцу', '/admin2/?s=shop_disputes', ['owner'], $text, 'shop_esc:' . $rid, 'bad');
    } else vslErr(422, 'BAD_ACT', 'Неизвестное действие');
    vsdsLog($A, 'dispute_' . $act, $num, ['company_id' => (int)$r['company_id']]);
    return ['ok' => true];
}

/* ---------- 4. Товары на проверке (общая очередь модерации 52 → moderationDecide) ---------- */
function vsdsModer(array $f): array {
    $w = ["s.shop_on = 1"]; $p = [];
    $v = $f['view'] ?? 'queue';
    $w[] = $v === 'done' ? "p.status IN ('active','rejected') AND p.updated_at > UTC_TIMESTAMP() - INTERVAL 1 DAY" : "p.status = 'moderation'";
    if (($f['q'] ?? '') !== '') { $w[] = '(p.title LIKE ? OR c.name LIKE ?)'; $l = vsdsLike($f['q']); array_push($p, $l, $l); }
    $rows = vsdsAll('SELECT p.id, p.title, p.description text, p.status, p.reason, p.category_id, p.updated_at, p.created_at, p.company_id seller_id, c.name seller, c.legal_form form,
            (SELECT COUNT(*) FROM vs_biz_price_history h WHERE h.product_id = p.id) edits
        FROM ' . vsdsT('products') . ' p JOIN ' . vsdsT('companies') . ' c ON c.id = p.company_id JOIN vs_shop_seller_settings s ON s.company_id = p.company_id
        WHERE ' . implode(' AND ', $w) . ' ORDER BY p.updated_at LIMIT 200', $p);                  // АДАПТЕР: без price_kop
    $out = [];
    foreach ($rows as $r) {
        $flags = [];
        if (class_exists('VsTextGuard')) { $g = VsTextGuard::check((string)$r['title'] . "\n" . (string)$r['text'], 'listing'); foreach (($g['reasons'] ?? []) as $x) $flags[] = (string)(VsTextGuard::MSG[$x] ?? $x); }   // АДАПТЕР 32
        if (preg_match('/(\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]?\d{2}[\s-]?\d{2}|@[a-z0-9_]{3,}/iu', (string)$r['text'])) $flags[] = 'Контакты в описании';
        if ($r['form'] === 'npd') $flags[] = 'Самозанятый: проверить «собственное производство»';
        $wait = (int)round((time() - strtotime($r['updated_at'] . ' UTC')) / 60);
        $out[] = ['id' => (int)$r['id'], 'title' => (string)$r['title'], 'text' => (string)$r['text'], 'seller' => (string)$r['seller'], 'seller_id' => (int)$r['seller_id'], 'form' => (string)$r['form'], 'status' => $r['status'] === 'moderation' ? 'moderation' : $r['status'],
            'reason' => (string)($r['reason'] ?? ''), 'kind' => $r['created_at'] === $r['updated_at'] ? 'new' : 'edit', 'wait_min' => $wait, 'cat' => function_exists('vsbCategoryPath') ? (string)vsbCategoryPath((int)$r['category_id']) : '', 'flags' => array_values(array_unique($flags)),
            'risk' => $flags ? 'bad' : 'ok', 'k' => 'box', 'ph' => [], 'attrs' => [['Цена', vssHonestDiscountNote((int)$r['id'])]]];
    }
    if ($v === 'risk') $out = array_values(array_filter($out, fn($x) => $x['risk'] === 'bad'));
    if ($v === 'edit') $out = array_values(array_filter($out, fn($x) => $x['kind'] === 'edit'));
    usort($out, fn($a, $b) => [$b['risk'] === 'bad', $b['wait_min']] <=> [$a['risk'] === 'bad', $a['wait_min']]);
    return ['items' => $out, 'reasons' => VSDS_MOD_REASONS, 'total' => count($out)];
}
if (!function_exists('vssHonestDiscountNote')) { function vssHonestDiscountNote(int $pid): string { return 'в обычном диапазоне раздела'; } }   // правка 55: честная скидка 14 из 60 дней — без чисел
function vsdsModerAct(array $A, array $in): array {
    $ids = array_slice(vslIds($in['ids'] ?? []), 0, 100); if (!$ids) vslErr(422, 'BAD_IDS', 'Отметьте товары');
    $ok = ($in['act'] ?? '') === 'ok'; $reason = $ok ? '' : vslText((string)($in['reason'] ?? ''), 600, true);
    if (!$ok) { $base = trim(explode(':', $reason)[0]); if (!in_array($base, VSDS_MOD_REASONS, true)) vslErr(422, 'REASON', 'Выберите причину из справочника'); }
    if (!function_exists('moderationDecide')) vslErr(503, 'NOT_CONNECTED', 'Нет общей функции модерации (52: moderationDecide) — проверьте этап 0');
    $n = 0;
    foreach ($ids as $id) {
        if (vsdsVal('SELECT status FROM ' . vsdsT('products') . ' WHERE id = ?', [$id]) !== 'moderation') continue;
        moderationDecide($id, $ok ? 'approve' : 'reject', $reason, (int)$A['id']);                       // 52 → vsbOnListingModerated: уведомление продавцу с кнопкой «Исправить»
        vsdsLog($A, $ok ? 'moder_ok' : 'moder_no', 'товар #' . $id, ['reason' => $reason]); $n++;
    }
    return ['ok' => true, 'done' => $n];
}

/* ---------- 5. Продавцы ---------- */
function vsdsSellers(array $f): array {
    $w = ['1 = 1']; $p = [];
    if (!empty($f['id'])) { $w[] = 'c.id = ?'; $p[] = (int)$f['id']; }
    if (in_array($f['form'] ?? '', ['ul', 'ip', 'npd'], true)) { $w[] = 'c.legal_form = ?'; $p[] = $f['form']; }
    if (($f['q'] ?? '') !== '') { $w[] = '(c.name LIKE ? OR c.city LIKE ?)'; $l = vsdsLike($f['q']); array_push($p, $l, $l); }
    $rows = vsdsAll('SELECT c.id, c.name, c.legal_form form, c.city, c.status st, c.block_reason, c.created_at,
            (SELECT v.status FROM ' . vsdsT('verif') . " v WHERE v.user_id = c.id AND v.type = 'business' ORDER BY v.id DESC LIMIT 1) ver,
            (SELECT ROUND(AVG(l.rating),1) FROM vs_shop_review_links l WHERE l.company_id = c.id AND l.hidden = 0) rating,
            (SELECT COUNT(*) FROM vs_shop_review_links l WHERE l.company_id = c.id AND l.hidden = 0) rev,
            (SELECT COUNT(*) FROM vs_biz_orders o WHERE o.company_id = c.id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) orders30,
            (SELECT ROUND(100 * AVG(o.confirmed_at IS NOT NULL AND o.confirmed_at <= o.deadline_at)) FROM vs_biz_orders o WHERE o.company_id = c.id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) sla,
            (SELECT ROUND(100 * AVG(o.status = 'cancelled' AND o.cancelled_by IN ('seller','system')), 1) FROM vs_biz_orders o WHERE o.company_id = c.id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) cancel,
            (SELECT COUNT(*) FROM vs_shop_returns r WHERE r.company_id = c.id AND r.status IN ('new','seller_refused','dispute')) disp,
            (SELECT COUNT(*) FROM vs_dash_shop_case k WHERE k.ref_type = 'seller' AND k.ref_id = c.id) warn,
            (SELECT note FROM vs_dash_shop_case k WHERE k.ref_type = 'seller_mgr' AND k.ref_id = c.id ORDER BY k.id DESC LIMIT 1) mgr,
            (SELECT COUNT(*) FROM vs_biz_products p WHERE p.company_id = c.id AND p.status = 'active') goods
        FROM " . vsdsT('companies') . ' c JOIN vs_shop_seller_settings s ON s.company_id = c.id WHERE ' . implode(' AND ', $w) . ' ORDER BY c.name LIMIT 300', $p);
    $VER = ['verified' => ['on', 'проверен по ФНС'], 'fns_ok' => ['on', 'проверен по ФНС'], 'manual' => ['wait', 'ждёт проверки'], 'pending' => ['wait', 'проверяется'], 'failed' => ['bad', 'не прошёл проверку']];
    $out = [];
    foreach ($rows as $r) {
        $ver = (string)($r['ver'] ?? 'pending'); $sla = (int)($r['sla'] ?? 100);
        $cmp = (int)vsdsVal('SELECT COUNT(*) FROM ' . vsdsT('complaints') . " WHERE subject_id = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY", [(int)$r['id']]);
        $x = ['id' => (int)$r['id'], 'name' => (string)$r['name'], 'form' => (string)$r['form'], 'form_t' => ['ul' => 'организация', 'ip' => 'ИП', 'npd' => 'самозанятый'][$r['form']] ?? '—', 'city' => (string)($r['city'] ?? ''), 'cat' => '',
            'ver' => $ver, 'ver_t' => ($VER[$ver] ?? ['wait', 'проверяется'])[1], 'ver_k' => ($VER[$ver] ?? ['wait'])[0], 'st' => $r['st'] === 'blocked' ? 'blocked' : ((int)vsdsVal("SELECT COUNT(*) FROM vs_dash_shop_case WHERE ref_type = 'seller_limit' AND ref_id = ? AND closed_at IS NULL AND (due_at IS NULL OR due_at > UTC_TIMESTAMP())", [(int)$r['id']]) ? 'limited' : 'active'),
            'rating' => (float)($r['rating'] ?? 0), 'rev' => (int)$r['rev'], 'orders30' => (int)$r['orders30'], 'sla' => $sla, 'cancel' => (float)($r['cancel'] ?? 0), 'compl30' => $cmp, 'disp' => (int)$r['disp'], 'warn' => (int)$r['warn'],
            'mgr' => ctype_digit((string)($r['mgr'] ?? '')) ? vsdsMgr((int)$r['mgr']) : ((string)($r['mgr'] ?? '') !== '' ? 'Менеджер' : ''), 'mgr_id' => ctype_digit((string)($r['mgr'] ?? '')) ? (int)$r['mgr'] : 0, 'since' => vsdMsk($r['created_at'], 'm.Y'), 'goods' => (int)$r['goods'], 'staff' => (int)vsdsVal("SELECT COUNT(*) FROM vs_biz_members WHERE company_id = ? AND status = 'active'", [(int)$r['id']]),
            'limit' => (string)(vsdsVal("SELECT note FROM vs_dash_shop_case WHERE ref_type = 'seller_limit' AND ref_id = ? AND closed_at IS NULL ORDER BY id DESC LIMIT 1", [(int)$r['id']]) ?? ($r['st'] === 'blocked' ? (string)$r['block_reason'] : ''))];
        if (($f['view'] ?? '') === 'attn' && !($x['sla'] < 80 || $x['compl30'] >= 5 || in_array($ver, ['failed', 'manual'], true))) continue;
        if (($f['view'] ?? '') === 'verify' && !in_array($ver, ['manual', 'failed', 'pending'], true)) continue;
        if (($f['view'] ?? '') === 'limited' && $x['st'] === 'active') continue;
        $out[] = $x;
    }
    return $out;
}
function vsdsSeller(array $A, int $id): array {
    $s = vsdsSellers(['id' => $id])[0] ?? null; if (!$s) vslErr(404, 'NOT_FOUND', 'Продавец не найден');
    $s['history'] = array_map(fn($e) => ['at' => vsdMsk($e['created_at'], 'd.m.Y'), 't' => $e['ref_type'] === 'seller_mgr' ? (ctype_digit((string)$e['note']) ? 'Назначен менеджер: ' . vsdsMgr((int)$e['note']) : 'Менеджер снят') : (string)$e['note'], 'who' => 'ВикСейл'], vsdsAll("SELECT ref_type, note, created_at FROM vs_dash_shop_case WHERE ref_id = ? AND ref_type IN ('seller','seller_limit','seller_mgr') ORDER BY id", [$id]));
    $s['orders'] = vsdsOrders(['view' => 'all', 'q' => $s['name']])['items'];
    $s['disputes'] = array_map(fn($d) => ['id' => $d['id'], 'title' => $d['title'], 'st' => $d['st'], 'reason_t' => $d['reason_t']], vsdsDisputes(['view' => 'all', 'q' => $s['name']])['items']);
    $s['complaints'] = []; $s['reviews'] = [];
    vsdLog($A, 'shop_seller_view', 'продавец #' . $id);
    return $s;
}
function vsdsSellerAct(array $A, array $in): array {
    $id = (int)($in['id'] ?? 0); $s = vsdsSellers(['id' => $id])[0] ?? null; if (!$s) vslErr(404, 'NOT_FOUND', 'Продавец не найден');
    $act = (string)($in['act'] ?? '');
    switch ($act) {
        case 'warn':
            $why = vsdsReason($in['reason'] ?? '');
            vsdsQ("INSERT INTO vs_dash_shop_case (ref_type, ref_id, state, note, admin_id, created_at) VALUES ('seller', ?, 'warn', ?, ?, UTC_TIMESTAMP())", [$id, 'Предупреждение: ' . $why, (int)$A['id']]);
            vsdsUserNotify($id, 'shop_warning', 'Предупреждение ВикСейл (Оферта для продавцов, разд. 12): ' . $why . ' Обжаловать — 10 рабочих дней.', '/account/business/?tab=shop'); break;
        case 'limit': case 'block':
            if (!vsdsCan($A, 'seller_limit')) vslErr(403, 'FORBIDDEN', 'Ограничивают и прекращают участие Владелец и Администратор');
            $why = vsdsReason($in['reason'] ?? ''); $kind = in_array($in['kind'] ?? '', VSDS_LADDER, true) ? $in['kind'] : 'Приостановить приём заказов';
            $days = (int)($in['days'] ?? 0); if ($days < 0 || $days > 30) vslErr(422, 'BAD_VALUE', 'Срок — до 30 дней');
            if ($act === 'block') {
                vsdConfirm($A, 'Прекратить участие продавца #' . $id . ' в магазине');                         // код на почту Владельца (в наладке — без кода)
                if (function_exists('vsbCompanyBlock')) vsbCompanyBlock($id, $why, (int)$A['id']); else vsdsQ('UPDATE ' . vsdsT('companies') . " SET status = 'blocked', block_reason = ?, blocked_by = ?, blocked_at = UTC_TIMESTAMP() WHERE id = ?", [$why, (int)$A['id'], $id]);
            } else vsdsQ("INSERT INTO vs_dash_shop_case (ref_type, ref_id, state, due_at, note, admin_id, created_at) VALUES ('seller_limit', ?, ?, IF(? > 0, UTC_TIMESTAMP() + INTERVAL ? DAY, NULL), ?, ?, UTC_TIMESTAMP())", [$id, mb_substr($kind, 0, 40), $days, $days, $kind . ($days ? ' на ' . $days . ' дн.' : '') . ': ' . $why, (int)$A['id']]);
            if ($kind === 'Приостановить приём заказов' && function_exists('vssSellerPauseOrders')) vssSellerPauseOrders($id, $days);   // правка 55
            vsdsUserNotify($id, 'shop_restriction', 'Мера ВикСейл: ' . $kind . ($days ? ' на ' . $days . ' дн.' : '') . '. Причина: ' . $why . ' Обжаловать — 10 рабочих дней.', '/account/business/?tab=shop'); break;
        case 'unblock':
            if (!vsdsCan($A, 'seller_limit')) vslErr(403, 'FORBIDDEN');
            $why = vsdsReason($in['reason'] ?? '');
            vsdsQ("UPDATE vs_dash_shop_case SET closed_at = UTC_TIMESTAMP() WHERE ref_type = 'seller_limit' AND ref_id = ? AND closed_at IS NULL", [$id]);
            if ($s['st'] === 'blocked') { vsdConfirm($A, 'Вернуть продавца #' . $id); vsdsQ('UPDATE ' . vsdsT('companies') . " SET status = 'active' WHERE id = ?", [$id]); }
            vsdsQ("INSERT INTO vs_dash_shop_case (ref_type, ref_id, state, note, admin_id, created_at, closed_at) VALUES ('seller', ?, 'unblock', ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP())", [$id, 'Ограничения сняты: ' . $why, (int)$A['id']]); break;
        case 'manager':
            $mid = max(0, (int)($in['admin_id'] ?? 0));                                                 // 17.10: только id сотрудника (без ФИО), 0 — снять
            if ($mid && !vsdsVal("SELECT 1 FROM vs_admin_roles WHERE admin_id = ? AND role IN ('owner','admin','moderator','moder','support') LIMIT 1", [$mid])) vslErr(404, 'NOT_FOUND', 'Нет такого сотрудника');
            vsdsQ("INSERT INTO vs_dash_shop_case (ref_type, ref_id, state, note, admin_id, created_at) VALUES ('seller_mgr', ?, 'mgr', ?, ?, UTC_TIMESTAMP())", [$id, $mid ? (string)$mid : '', (int)$A['id']]); break;
        case 'verify_ok': case 'verify_no':
            if (!function_exists('verificationAdminDecide')) vslErr(503, 'NOT_CONNECTED', 'Проверка продавца — функцией 52 verificationAdminDecide');
            verificationAdminDecide($id, 'business', $act === 'verify_ok' ? 'approve' : 'reject', $act === 'verify_ok' ? '' : vsdsReason($in['reason'] ?? '', 5, 500), (int)$A['id']); break;
        default: vslErr(422, 'BAD_ACT', 'Неизвестное действие');
    }
    vsdsLog($A, 'seller_' . $act, $s['name'], ['company_id' => $id]);
    return ['ok' => true];
}

/* ---------- 6. Отзывы о товарах (правка shop2 18.10: действия модератора — vs_dash_shop_review_mark) ---------- */
define('VSDS_FRAUD_K', ['staff' => 'автор — сотрудник продавца', 'self' => 'заказ «самому себе»', 'paid' => 'отзыв за вознаграждение', 'multi' => 'один человек с разных профилей', 'other' => 'другое']);
define('VSDS_REV_ACT', ['publish', 'hide', 'show', 'reject', 'warn', 'cmp_hide', 'cmp_keep', 'cmp_edit', 'checked', 'unchecked', 'fraud', 'fraud_off', 'note', 'msg_author', 'msg_seller', 'pub_draft', 'pub_on', 'pub_ok', 'pub_del', 'ask_edit', 'link_dispute']);
define('VSDS_REV_T', ['publish' => 'Отзыв опубликован', 'hide' => 'Отзыв скрыт', 'reject' => 'Отзыв отклонён', 'show' => 'Отзыв возвращён', 'warn' => 'Продавец предупреждён (Оферта п. 9.2, 12.1)', 'cmp_hide' => 'Жалоба на отзыв принята — отзыв скрыт', 'cmp_keep' => 'Жалоба на отзыв отклонена — отзыв оставлен', 'cmp_edit' => 'Автору отзыва — просьба исправить',
    'checked' => 'Отмечено «проверено»', 'unchecked' => 'Отметка «проверено» снята', 'fraud' => 'Пометка «накрутка», отзыв скрыт', 'fraud_off' => 'Пометка «накрутка» снята', 'note' => 'Заметка сотрудника', 'msg_author' => 'Сообщение автору отзыва', 'msg_seller' => 'Сообщение продавцу по отзыву',
    'pub_draft' => 'Предложен ответ ВикСейл', 'pub_on' => 'Опубликован ответ ВикСейл', 'pub_ok' => 'Ответ ВикСейл согласован и опубликован', 'pub_del' => 'Ответ ВикСейл убран', 'ask_edit' => 'Автора попросили исправить (срок 3 дня)', 'link_dispute' => 'Отзыв связан со спором']);
function vsdsHasContacts(string $t): bool { return (bool)preg_match('~(\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}|https?://|www\.|@[a-z0-9_]{3,}~iu', $t) || (bool)preg_match('/\d[\d\s\x{00a0}.,]*\s?(₽|руб)/u', $t); }
/** состояние отметок по отзывам: последнее значение каждого вида (одним запросом на всю страницу) */
function vsdsRevMarks(array $ids): array {
    if (!$ids) return [];
    $in = implode(',', array_map('intval', $ids)); $o = [];
    foreach (vsdsAll('SELECT m.review_id, m.kind, m.state, m.text, m.ref, m.due_at, m.created_at, m.admin_id who FROM vs_dash_shop_review_mark m
        WHERE m.review_id IN (' . $in . ") AND m.kind IN ('checked','fraud','pub','ask_edit','dispute') ORDER BY m.id") as $m) {      // $in — только целые числа
        $o[(int)$m['review_id']][$m['kind']] = $m;                                                    // позже записанное перекрывает раннее
    }
    return $o;
}
function vsdsReviews(array $f): array {
    $w = []; $p = [];
    switch ($f['view'] ?? 'queue') {
        case 'queue': $w[] = "r.status IN ('moderation','pending')"; break; case 'sus': $w[] = 'l.fraud_score >= 50'; break;
        case 'cmp': $w[] = "EXISTS (SELECT 1 FROM vs_complaints x WHERE x.target_type = 'review' AND x.target_id = r.id AND x.status IN ('new','in_review'))"; break;
        case 'published': $w[] = "r.status = 'published' AND l.hidden = 0"; break; case 'hidden': $w[] = "(l.hidden = 1 OR r.status = 'rejected')"; break;
        case 'edit': $w[] = "EXISTS (SELECT 1 FROM vs_dash_shop_review_mark m WHERE m.review_id = r.id AND m.kind = 'ask_edit' AND m.state = 'wait')"; break;
        case 'fraud': $w[] = "(SELECT m.state FROM vs_dash_shop_review_mark m WHERE m.review_id = r.id AND m.kind = 'fraud' ORDER BY m.id DESC LIMIT 1) = 'on'"; break;
    }
    if (preg_match('/^[1-5]$/', (string)($f['rating'] ?? ''))) { $w[] = 'l.rating = ?'; $p[] = (int)$f['rating']; }
    if (in_array((string)($f['checked'] ?? ''), ['0', '1'], true)) $w[] = ($f['checked'] === '1' ? '' : 'NOT ') . "COALESCE((SELECT m.state FROM vs_dash_shop_review_mark m WHERE m.review_id = r.id AND m.kind = 'checked' ORDER BY m.id DESC LIMIT 1), '') = 'on'";
    if (($f['q'] ?? '') !== '') { $w[] = '(r.text LIKE ? OR c.name LIKE ? OR pr.title LIKE ?)'; $l = vsdsLike($f['q']); array_push($p, $l, $l, $l); }
    $rows = vsdsAll('SELECT r.id, r.text, r.status, r.reply, r.created_at, l.rating, l.hidden, l.fraud_score, l.company_id, c.name seller, pr.title, o.id oid, o.number ord, o.buyer_short author, o.received_at
        FROM vs_shop_review_links l JOIN ' . vsdsT('reviews') . ' r ON r.id = l.review_id JOIN vs_biz_order_items i ON i.id = l.order_item_id JOIN vs_biz_orders o ON o.id = i.order_id
        JOIN ' . vsdsT('companies') . ' c ON c.id = l.company_id JOIN ' . vsdsT('products') . ' pr ON pr.id = l.product_id' . ($w ? ' WHERE ' . implode(' AND ', $w) : '') . ' ORDER BY l.fraud_score DESC, r.created_at DESC LIMIT 200', $p);
    $M = vsdsRevMarks(array_map(fn($r) => (int)$r['id'], $rows));
    $items = [];
    foreach ($rows as $r) {
        $id = (int)$r['id']; $m = $M[$id] ?? [];
        $sig = function_exists('vssSignals') ? (array)vssSignals($id) : [];                         // 55: тексты сигналов
        $cm = array_map(fn($c) => ['grp' => (string)$c['gt'], 'why' => (string)$c['rt'], 'from' => $c['reporter_role'] === 'subject' ? 'тот, о ком отзыв' : 'другой пользователь', 'at' => vsdMsk($c['created_at'])],
            vsdsAll('SELECT x.reporter_role, x.created_at, rr.title rt, g.title gt FROM vs_complaints x JOIN vs_complaint_reasons rr ON rr.code = x.reason_code AND rr.target_type = x.target_type JOIN vs_complaint_groups g ON g.code = rr.group_code AND g.target_type = rr.target_type WHERE x.target_type = \'review\' AND x.target_id = ? AND x.status IN (\'new\',\'in_review\')', [$id]));
        $st = (int)$r['hidden'] ? 'hidden' : ($r['status'] === 'rejected' ? 'rejected' : (in_array($r['status'], ['moderation', 'pending'], true) ? 'pending' : 'published'));
        $mk = fn($k) => isset($m[$k]) ? ['who' => vsdsMgr((int)$m[$k]['who']), 'at' => vsdMsk($m[$k]['created_at'])] : null;
        $items[] = ['id' => $id, 'order' => (string)$r['ord'], 'title' => (string)$r['title'], 'seller' => (string)$r['seller'], 'seller_id' => (int)$r['company_id'], 'author' => (string)$r['author'], 'rating' => (int)$r['rating'], 'text' => (string)$r['text'],
            'score' => (int)$r['fraud_score'], 'status' => $st, 'st' => ['pending' => ['wait', 'на проверке'], 'published' => ['on', 'опубликован'], 'hidden' => ['off', 'скрыт'], 'rejected' => ['bad', 'отклонён']][$st], 'reply' => (string)($r['reply'] ?? ''),
            'at' => vsdMsk($r['created_at']), 'received' => vsdMsk($r['received_at']), 'sig' => array_map(fn($s) => [preg_match('/сотрудник|устройство/u', (string)$s) ? 'bad' : '', (string)$s], $sig), 'auto' => '', 'complaints' => $cm, 'k' => 'box',
            'checked' => ($m['checked']['state'] ?? '') === 'on' ? $mk('checked') : null,
            'fraud' => ($m['fraud']['state'] ?? '') === 'on' ? $mk('fraud') + ['kind' => (string)$m['fraud']['ref'], 'kind_t' => VSDS_FRAUD_K[$m['fraud']['ref']] ?? 'другое'] : null,
            'pub' => in_array($m['pub']['state'] ?? '', ['draft', 'on'], true) ? $mk('pub') + ['text' => (string)$m['pub']['text'], 'state' => (string)$m['pub']['state']] : null,
            'edit_req' => ($m['ask_edit']['state'] ?? '') === 'wait' ? ['text' => (string)$m['ask_edit']['text'], 'till' => vsdMsk((string)$m['ask_edit']['due_at'], 'd.m.Y')] : null,
            'dispute' => (string)($m['dispute']['ref'] ?? ''),
            'disputes' => array_map(fn($d) => (string)$d['number'], vsdsAll('SELECT number FROM ' . vsdsT('returns') . ' WHERE order_id = ? ORDER BY id DESC LIMIT 5', [(int)$r['oid']]))];
    }
    return ['items' => $items, 'total' => count($items)];
}
/** история и заметки одного отзыва (заметки видят только сотрудники) */
function vsdsReviewHist(int $id): array {
    if ($id <= 0) vslErr(422, 'BAD_ID');
    $rows = vsdsAll('SELECT m.kind, m.state, m.text, m.ref, m.created_at, m.admin_id who FROM vs_dash_shop_review_mark m WHERE m.review_id = ? ORDER BY m.id DESC LIMIT 200', [$id]);
    $notes = []; $hist = [];
    foreach ($rows as $m) {
        $who = vsdsMgr((int)$m['who']); $at = vsdMsk($m['created_at']); $act = (string)$m['ref'] !== '' && isset(VSDS_REV_T[(string)$m['ref']]) ? (string)$m['ref'] : '';
        if ($m['kind'] === 'note') { $notes[] = ['who' => $who, 'at' => $at, 't' => (string)$m['text']]; $hist[] = ['who' => $who, 'at' => $at, 't' => 'Заметка сотрудника']; continue; }
        $t = VSDS_REV_T[$m['kind'] === 'log' ? $act : (string)$m['kind']] ?? 'Действие с отзывом';
        $hist[] = ['who' => $who, 'at' => $at, 't' => $t . ((string)$m['text'] !== '' ? ': ' . (string)$m['text'] : '')];
    }
    return ['notes' => $notes, 'hist' => $hist];
}
function vsdsRevMark(array $A, int $id, string $kind, string $state = '', string $text = '', string $ref = '', int $dueDays = 0): void {
    vsdsQ('INSERT INTO vs_dash_shop_review_mark (review_id, kind, state, text, ref, due_at, admin_id, created_at) VALUES (?, ?, ?, ?, ?, IF(? > 0, UTC_TIMESTAMP() + INTERVAL ? DAY, NULL), ?, UTC_TIMESTAMP())',
        [$id, $kind, $state, mb_substr($text, 0, 1000), mb_substr($ref, 0, 40), $dueDays, $dueDays, (int)$A['id']]);
}
function vsdsReviewAct(array $A, array $in): array {
    $ids = array_slice(vslIds($in['ids'] ?? []), 0, 100); $act = (string)($in['act'] ?? ''); $n = 0;
    if (!in_array($act, VSDS_REV_ACT, true)) vslErr(422, 'BAD_ACT');
    $boss = in_array($A['role'], ['owner', 'admin'], true);
    if (in_array($act, ['pub_on', 'pub_ok', 'pub_del'], true) && !$boss) vslErr(403, 'FORBIDDEN', 'Ответ ВикСейл публикуют Владелец и Администратор — предложите текст на согласование');
    if (in_array($act, ['pub_draft', 'pub_on', 'pub_ok'], true) && function_exists('vslOn') && !vslOn('shop.review_platform_reply')) vslErr(409, 'FLAG_OFF', 'Ответ ВикСейл выключен («Этапы и выключатели»)');
    $txt = '';
    if (in_array($act, ['hide', 'show', 'cmp_hide', 'cmp_keep', 'cmp_edit', 'pub_del'], true)) $txt = vsdsReason($in['reason'] ?? $in['text'] ?? '', 5, 500);
    if (in_array($act, ['reject', 'warn', 'fraud', 'fraud_off'], true)) $txt = vsdsReason($in['reason'] ?? '', 10, 500);
    if (in_array($act, ['msg_author', 'msg_seller', 'pub_draft', 'pub_on', 'ask_edit'], true)) { $txt = vsdsReason($in['text'] ?? '', 10, 1000); if (vsdsHasContacts($txt)) vslErr(422, 'CONTACTS', 'Уберите телефоны, ссылки и суммы'); }
    if ($act === 'note') $txt = vsdsReason($in['text'] ?? '', 3, 1000);
    $ref = '';
    if ($act === 'fraud') { $ref = (string)($in['kind'] ?? 'other'); if (!isset(VSDS_FRAUD_K[$ref])) vslErr(422, 'BAD_VALUE'); }
    if ($act === 'link_dispute') { $ref = (string)($in['ref'] ?? ''); if (!preg_match('/^R-\d{6}-\d{5}$/', $ref)) vslErr(422, 'BAD_ID', 'Номер спора в виде R-000000-00000'); if (!vsdsVal('SELECT 1 FROM ' . vsdsT('returns') . ' WHERE number = ?', [$ref])) vslErr(404, 'NOT_FOUND', 'Спор не найден'); }
    foreach ($ids as $id) {
        $l = vsdsAll('SELECT l.company_id, l.hidden, r.status FROM vs_shop_review_links l JOIN ' . vsdsT('reviews') . ' r ON r.id = l.review_id WHERE l.review_id = ?', [$id])[0] ?? null; if (!$l) continue;
        $was = (int)$l['hidden'] ? 'скрыт' : ($l['status'] === 'rejected' ? 'отклонён' : (in_array($l['status'], ['moderation', 'pending'], true) ? 'на проверке' : 'опубликован'));
        $hide = in_array($act, ['hide', 'cmp_hide', 'fraud'], true);
        if ($hide && function_exists('reviewSetHidden')) reviewSetHidden($id, true, $txt);                 // 06/55: убирает и из рейтинга
        if ($act === 'show' && function_exists('reviewSetHidden')) reviewSetHidden($id, false, '');
        if (in_array($act, ['publish', 'reject'], true) && function_exists('reviewModerate')) reviewModerate($id, $act === 'publish' ? 'published' : 'rejected', $txt, (int)$A['id']);   // АДАПТЕР 06
        if ($hide || $act === 'show') vsdsQ('UPDATE vs_shop_review_links SET hidden = ? WHERE review_id = ?', [$act === 'show' ? 0 : 1, $id]);
        if ($act === 'fraud') vsdsQ('UPDATE vs_shop_review_links SET fraud_score = GREATEST(fraud_score, 100) WHERE review_id = ?', [$id]);   // в рейтинг не идёт (правило 55: fraud_score ≥ 50 + hidden)
        $author = function_exists('vssReviewAuthorId') ? (int)vssReviewAuthorId($id) : (int)vsdsVal('SELECT user_id FROM ' . vsdsT('reviews') . ' WHERE id = ?', [$id]);   // АДАПТЕР 06: колонка автора
        if ($act === 'warn' || $act === 'fraud') vsdsUserNotify((int)$l['company_id'], 'shop_warning', 'Предупреждение ВикСейл по отзывам (Оферта п. 9.2, 12.1): ' . ($act === 'fraud' ? 'отзыв о вашем товаре признан нечестным и скрыт' : $txt), '/account/business/?tab=shop');
        if ($act === 'msg_seller') vsdsUserNotify((int)$l['company_id'], 'shop_review_msg', 'Модерация ВикСейл по отзыву о вашем товаре: ' . $txt, '/account/business/?tab=shop&sub=reviews');
        if ($act === 'msg_author' && $author) vsdsUserNotify($author, 'shop_review_msg', 'Модерация ВикСейл по вашему отзыву: ' . $txt, '/account/orders/');
        if (in_array($act, ['ask_edit'], true) && $author) vsdsUserNotify($author, 'shop_review_edit', 'Исправьте отзыв за 3 дня, иначе он будет скрыт: ' . $txt, '/account/orders/');
        if (in_array($act, ['hide', 'reject', 'show'], true) && $author) vsdsUserNotify($author, 'shop_review_' . $act, VSDS_REV_T[$act] . ': ' . $txt, '/account/orders/');
        if (str_starts_with($act, 'cmp_') && class_exists('Complaints')) foreach (vsdsAll("SELECT id FROM vs_complaints WHERE target_type = 'review' AND target_id = ? AND status IN ('new','in_review')", [$id]) as $c)
            Complaints::decide((int)$c['id'], ['cmp_hide' => 'hide', 'cmp_keep' => 'keep', 'cmp_edit' => 'edit_request'][$act], $txt, (int)$A['id']);   // «Окно Пожаловаться»: уведомления сторонам, дубли
        /* отметки и история (одна строка на действие) */
        switch ($act) {
            case 'checked': case 'unchecked': vsdsRevMark($A, $id, 'checked', $act === 'checked' ? 'on' : 'off'); break;
            case 'fraud': vsdsRevMark($A, $id, 'fraud', 'on', $txt, $ref); break;
            case 'fraud_off': vsdsRevMark($A, $id, 'fraud', 'off', $txt); break;
            case 'note': vsdsRevMark($A, $id, 'note', '', $txt); break;
            case 'pub_draft': case 'pub_on': vsdsRevMark($A, $id, 'pub', $act === 'pub_on' ? 'on' : 'draft', $txt); if ($act === 'pub_on' && function_exists('vssReviewPlatformReply')) vssReviewPlatformReply($id, $txt); break;   // 55-S7: показ на витрине
            case 'pub_ok':
                $d = vsdsAll("SELECT text FROM vs_dash_shop_review_mark WHERE review_id = ? AND kind = 'pub' ORDER BY id DESC LIMIT 1", [$id])[0] ?? null; if (!$d) vslErr(409, 'NO_DRAFT', 'Нет текста на согласовании');
                vsdsRevMark($A, $id, 'pub', 'on', (string)$d['text']); if (function_exists('vssReviewPlatformReply')) vssReviewPlatformReply($id, (string)$d['text']); break;
            case 'pub_del': vsdsRevMark($A, $id, 'pub', 'off', $txt); if (function_exists('vssReviewPlatformReply')) vssReviewPlatformReply($id, ''); break;
            case 'ask_edit': case 'cmp_edit': vsdsRevMark($A, $id, 'ask_edit', 'wait', $txt, '', 3); break;          // cron/dash59-shop-watch.php: через 3 дня — скрыть
            case 'link_dispute': vsdsRevMark($A, $id, 'dispute', 'on', '', $ref); break;
            case 'show': vsdsRevMark($A, $id, 'ask_edit', 'done'); vsdsRevMark($A, $id, 'log', '', $txt, $act); break;
            default: vsdsRevMark($A, $id, 'log', '', in_array($act, ['msg_author', 'msg_seller'], true) ? mb_substr($txt, 0, 300) : $txt, $act);
        }
        $now = $hide ? 'скрыт' : ($act === 'show' || $act === 'publish' ? 'опубликован' : ($act === 'reject' ? 'отклонён' : $was));
        vsdsLog($A, 'review_' . $act, 'отзыв #' . $id, ['company_id' => (int)$l['company_id'], 'ref' => $id, 'diff' => $was !== $now ? [['Статус отзыва', $was, $now]] : ($act === 'checked' ? [['Проверено', 'нет', 'да']] : [])]); $n++;
    }
    return ['ok' => true, 'done' => $n];
}

/* ---------- 7. Каталог (vs_shop_sections 55 + свои настройки vs_dash_shop_section_cfg; правка shop2 18.10) ---------- */
define('VSDS_ICON_DIR', '/uploads/ad_categories/icons/');                                         // набор иконок категорий (пакет 36)
function vsdsIconOk(string $f): bool { return (bool)preg_match('/^[a-z0-9_-]{2,80}\.webp$/', $f) && is_file(rtrim((string)$_SERVER['DOCUMENT_ROOT'], '/') . VSDS_ICON_DIR . $f); }
function vsdsCatalog(): array {
    $rows = vsdsAll('SELECT s.id, s.parent_id, s.title t, s.slug, s.sort, s.is_on, s.site_cat_ids, g.icon, g.in_menu, g.filters_json, g.seo_title, g.seo_desc, g.seo_h1 FROM ' . vsdsT('sections') . ' s LEFT JOIN vs_dash_shop_section_cfg g ON g.section_id = s.id WHERE s.level <= 2 ORDER BY s.parent_id, s.sort, s.id LIMIT 3000');
    $goods = []; foreach (vsdsAll("SELECT section_id, COUNT(*) n FROM " . vsdsT('products') . " WHERE status = 'active' GROUP BY section_id") as $g) $goods[(int)$g['section_id']] = (int)$g['n'];   // АДАПТЕР 52: колонка раздела товара
    $catIcon = []; foreach (vsdsAll('SELECT id, icon FROM ad_categories WHERE icon IS NOT NULL AND icon <> \'\'') as $c) $catIcon[(int)$c['id']] = (string)$c['icon'];   // АДАПТЕР 29/36: путь иконки категории доски
    $by = []; $tree = [];
    foreach ($rows as $r) {
        $map = json_decode((string)$r['site_cat_ids'], true) ?: []; $site = $map ? ($catIcon[(int)$map[0]] ?? '') : '';
        $own = $r['icon'] && vsdsIconOk((string)$r['icon']) ? VSDS_ICON_DIR . $r['icon'] : '';
        $attrs = function_exists('vsbCategorySchema') ? (array)vsbCategorySchema((int)$r['id']) : [];       // АДАПТЕР 29: [['t'=>, 'type'=>, 'req'=>bool], …]
        $flt = json_decode((string)$r['filters_json'], true) ?: [];                                    // [['t'=>…, 'f'=>bool], …] — порядок и выбор фильтров
        $pos = array_flip(array_map(fn($x) => (string)($x['t'] ?? ''), $flt)); $fon = []; foreach ($flt as $x) $fon[(string)($x['t'] ?? '')] = !empty($x['f']);
        $A2 = array_map(fn($a) => ['t' => (string)($a['t'] ?? ''), 'type' => (string)($a['type'] ?? 'список'), 'req' => !empty($a['req']), 'f' => $fon[(string)($a['t'] ?? '')] ?? false], array_slice($attrs, 0, 40));
        usort($A2, fn($a, $b) => ($pos[$a['t']] ?? 999) <=> ($pos[$b['t']] ?? 999));
        $by[(int)$r['id']] = ['id' => (int)$r['id'], 't' => (string)$r['t'], 'on' => (bool)$r['is_on'], 'map' => $map ? 'Категория сайта: связана' : '', 'goods' => $goods[(int)$r['id']] ?? 0, 'kids' => [], 'attrs' => $A2, 'pid' => (int)$r['parent_id'],
            'slug' => (string)$r['slug'], 'menu' => $r['in_menu'] === null ? true : (bool)$r['in_menu'], 'icon' => $own ? (string)$r['icon'] : '', 'icon_own' => (bool)$own, 'icon_site_url' => $site, 'icon_url' => $own ?: $site,
            'seo' => ['title' => (string)($r['seo_title'] ?? ''), 'desc' => (string)($r['seo_desc'] ?? ''), 'h1' => (string)($r['seo_h1'] ?? '')]];
    }
    foreach ($by as $id => $n) { if ($n['pid'] && isset($by[$n['pid']])) $by[$n['pid']]['kids'][] = &$by[$id]; }
    foreach ($by as $id => $n) if (!$n['pid']) $tree[] = &$by[$id];
    $site = array_map(fn($r) => (string)$r['title'], vsdsAll('SELECT title FROM ad_categories WHERE parent_id = 0 AND status = 1 ORDER BY sort'));   // АДАПТЕР 29
    $icons = array_values(array_filter(array_map(fn($r) => ['k' => basename((string)$r['icon']), 't' => (string)$r['title'], 'url' => (string)$r['icon']], vsdsAll("SELECT title, icon FROM ad_categories WHERE icon LIKE '%.webp' AND status = 1 ORDER BY parent_id, sort LIMIT 400")), fn($x) => vsdsIconOk($x['k'])));
    return ['tree' => $tree, 'site' => $site, 'icons' => $icons];
}
function vsdsSecCfg(int $id, array $set): void {                                                     // запись своих настроек раздела (белый список колонок)
    $cols = array_intersect_key($set, array_flip(['icon', 'in_menu', 'filters_json', 'seo_title', 'seo_desc', 'seo_h1'])); if (!$cols) return;
    $k = array_keys($cols);
    vsdsQ('INSERT INTO vs_dash_shop_section_cfg (section_id, ' . implode(', ', $k) . ', updated_at) VALUES (?, ' . implode(', ', array_fill(0, count($k), '?')) . ', UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE ' . implode(', ', array_map(fn($c) => "$c = VALUES($c)", $k)) . ', updated_at = UTC_TIMESTAMP()',
        array_merge([$id], array_values($cols)));
}
function vsdsCatalogAct(array $A, array $in): array {
    if (!vsdsCan($A, 'catalog_edit')) vslErr(403, 'FORBIDDEN', 'Менять каталог могут Владелец и Администратор');
    $act = (string)($in['act'] ?? '');
    if ($act === 'mass') {
        $ids = array_slice(vslIds($in['ids'] ?? []), 0, 200); $op = (string)($in['op'] ?? ''); if (!in_array($op, ['on', 'off', 'menu_on', 'menu_off'], true)) vslErr(422, 'BAD_ACT');
        $done = 0; $skip = 0;
        foreach ($ids as $id) {
            $n = vsdsAll('SELECT id, parent_id, site_cat_ids FROM ' . vsdsT('sections') . ' WHERE id = ?', [$id])[0] ?? null; if (!$n) continue;
            if ($op === 'on' && (!$n['site_cat_ids'] || $n['site_cat_ids'] === '[]') && !vsdsVal("SELECT 1 FROM " . vsdsT('sections') . " WHERE id = ? AND site_cat_ids IS NOT NULL AND site_cat_ids <> '[]'", [(int)$n['parent_id']])) { $skip++; continue; }
            if ($op === 'on' || $op === 'off') vsdsQ('UPDATE ' . vsdsT('sections') . ' SET is_on = ? WHERE id = ?', [$op === 'on' ? 1 : 0, $id]); else vsdsSecCfg($id, ['in_menu' => $op === 'menu_on' ? 1 : 0]);
            $done++;
        }
        vsdsLog($A, 'section_mass_' . $op, 'разделов: ' . $done, ['diff' => [['Разделов', '', (string)$done]]]);
        return ['ok' => true, 'done' => $done, 'skipped' => $skip];
    }
    $id = (int)($in['id'] ?? 0); $n = vsdsAll('SELECT id, parent_id, title, is_on, site_cat_ids, sort FROM ' . vsdsT('sections') . ' WHERE id = ?', [$id])[0] ?? null; if (!$n) vslErr(404, 'NOT_FOUND', 'Раздел не найден');
    $diff = [];
    switch ($act) {
        case 'on':
            $on = !empty($in['on']);
            if ($on && (!$n['site_cat_ids'] || $n['site_cat_ids'] === '[]') && !vsdsVal("SELECT 1 FROM " . vsdsT('sections') . " WHERE id = ? AND site_cat_ids IS NOT NULL AND site_cat_ids <> '[]'", [(int)$n['parent_id']])) vslErr(409, 'NO_MAP', 'Сначала свяжите раздел с категорией сайта');
            vsdsQ('UPDATE ' . vsdsT('sections') . ' SET is_on = ? WHERE id = ?', [$on ? 1 : 0, $id]); $diff[] = ['Показ на витрине', $n['is_on'] ? 'включён' : 'выключен', $on ? 'включён' : 'выключен']; break;
        case 'menu': vsdsSecCfg($id, ['in_menu' => !empty($in['on']) ? 1 : 0]); $diff[] = ['В меню витрины', '', !empty($in['on']) ? 'да' : 'нет']; break;
        case 'map':
            $cat = (int)vsdsVal('SELECT id FROM ad_categories WHERE title = ? LIMIT 1', [vslText((string)($in['site'] ?? ''), 80)]); if (!$cat) vslErr(422, 'BAD_VALUE', 'Категория доски не найдена');
            vsdsQ('UPDATE ' . vsdsT('sections') . ' SET site_cat_ids = ? WHERE id = ?', [json_encode([$cat]), $id]); $diff[] = ['Связь с доской', $n['site_cat_ids'] && $n['site_cat_ids'] !== '[]' ? 'была' : 'нет', vslText((string)($in['site'] ?? ''), 80)]; break;
        case 'rename': $t = vslText((string)($in['t'] ?? ''), 60); if (mb_strlen($t) < 2) vslErr(422, 'BAD_VALUE'); vsdsQ('UPDATE ' . vsdsT('sections') . ' SET title = ? WHERE id = ?', [$t, $id]); $diff[] = ['Название', (string)$n['title'], $t]; break;
        case 'sort':
            $up = ($in['dir'] ?? '') === 'up';
            $nb = vsdsAll('SELECT id, sort FROM ' . vsdsT('sections') . ' WHERE parent_id = ? AND (sort ' . ($up ? '<' : '>') . ' ? OR (sort = ? AND id ' . ($up ? '<' : '>') . ' ?)) ORDER BY sort ' . ($up ? 'DESC' : 'ASC') . ', id ' . ($up ? 'DESC' : 'ASC') . ' LIMIT 1', [(int)$n['parent_id'], (int)$n['sort'], (int)$n['sort'], $id])[0] ?? null;   // только два варианта текста запроса
            if (!$nb) vslErr(409, 'EDGE', $up ? 'Раздел и так первый' : 'Раздел и так последний');
            vsdDb()->beginTransaction();
            try { $s2 = (int)$nb['sort'] === (int)$n['sort'] ? (int)$n['sort'] + ($up ? -1 : 1) : (int)$nb['sort'];
                vsdsQ('UPDATE ' . vsdsT('sections') . ' SET sort = ? WHERE id = ?', [(int)$n['sort'], (int)$nb['id']]); vsdsQ('UPDATE ' . vsdsT('sections') . ' SET sort = ? WHERE id = ?', [$s2, $id]); vsdDb()->commit(); }
            catch (Throwable $e) { vsdDb()->rollBack(); throw $e; }
            $diff[] = ['Порядок', 'место ' . (int)$n['sort'], $up ? 'выше' : 'ниже']; break;
        case 'icon': $ic = (string)($in['icon'] ?? ''); if ($ic !== '' && !vsdsIconOk($ic)) vslErr(422, 'BAD_VALUE', 'Такой иконки нет в наборе'); vsdsSecCfg($id, ['icon' => $ic !== '' ? $ic : null]); $diff[] = ['Иконка', '', $ic !== '' ? $ic : 'как у категории доски']; break;
        case 'filters':
            $schema = function_exists('vsbCategorySchema') ? array_map(fn($a) => (string)($a['t'] ?? ''), (array)vsbCategorySchema($id)) : [];
            $list = [];
            foreach (array_slice((array)($in['list'] ?? []), 0, 40) as $x) { $t = vslText((string)($x['t'] ?? ''), 60); if ($schema && !in_array($t, $schema, true)) vslErr(422, 'BAD_VALUE', 'Характеристика не из категории доски'); $list[] = ['t' => $t, 'f' => !empty($x['f'])]; }
            vsdsSecCfg($id, ['filters_json' => json_encode($list, JSON_UNESCAPED_UNICODE)]); $diff[] = ['Фильтры', '', implode(', ', array_map(fn($x) => $x['t'], array_filter($list, fn($x) => $x['f']))) ?: '—']; break;
        case 'seo':
            $T = vslText((string)($in['title'] ?? ''), 70); $Ds = vslText((string)($in['desc'] ?? ''), 200); $H = vslText((string)($in['h1'] ?? ''), 70);
            if (vsdsHasContacts($T . ' ' . $Ds . ' ' . $H)) vslErr(422, 'CONTACTS', 'Без телефонов, ссылок и сумм');
            vsdsSecCfg($id, ['seo_title' => $T, 'seo_desc' => $Ds, 'seo_h1' => $H]); $diff[] = ['Заголовок (title)', '', $T ?: 'шаблон 63']; break;   // 63: если заполнено — берёт отсюда (правка 55-S9)
        case 'move': case 'merge':
            $to = (int)($in['to'] ?? 0); if ($to === $id || !vsdsVal('SELECT 1 FROM ' . vsdsT('sections') . ' WHERE id = ?', [$to])) vslErr(422, 'BAD_TARGET', 'Выберите другой раздел');
            vsdDb()->beginTransaction();
            try {
                if ($act === 'move') vsdsQ('UPDATE ' . vsdsT('sections') . ' SET parent_id = ? WHERE id = ?', [$to, $id]);
                else { vsdsQ('UPDATE ' . vsdsT('sections') . ' SET parent_id = ? WHERE parent_id = ?', [$to, $id]); vsdsQ('UPDATE ' . vsdsT('sections') . ' SET is_on = 0, merged_into = ? WHERE id = ?', [$to, $id]); }   // merged_into — правка 55: 301 со старого адреса
                vsdDb()->commit();
            } catch (Throwable $e) { vsdDb()->rollBack(); throw $e; }
            $diff[] = ['Где', 'раздел #' . (int)$n['parent_id'], 'раздел #' . $to]; break;
        case 'attr_add': case 'attr_del': vslErr(409, 'USE_FORM', 'Характеристики берутся из категории доски — правятся в «Поля объявлений»');
        default: vslErr(422, 'BAD_ACT');
    }
    vsdsLog($A, 'section_' . $act, (string)$n['title'], ['ref' => $id, 'diff' => $diff]);
    return ['ok' => true];
}

/* ---------- 8–10. Документы, ранжирование, этапы ---------- */
function vsdsDocs(): array {
    $D = [['shop-terms', 'Условия покупки и возврата в магазинах ВикСейл', 'покупатели', '/pages/shop-terms/', 'ЗоЗПП ст. 18–26.1, ПП № 2463, 152-ФЗ', 'не раньше чем через 7 дней'],
        ['shop-seller-offer', 'Оферта для продавцов магазина ВикСейл', 'продавцы', '/pages/shop-seller-offer/', 'ГК РФ, ЗоЗПП, разд. 12 — меры к продавцам', 'через 15 дней, существенное — через 45'],
        ['shop-ranking', 'Правила ранжирования товаров', 'продавцы и покупатели', '/pages/shop-ranking/', 'ст. 10.2-2 149-ФЗ; платные места — «Реклама»', 'через 15 дней, существенное — через 45']];
    $out = [];
    foreach ($D as $d) {
        $cur = function_exists('vslgCurrent') ? vslgCurrent($d[0]) : null; $next = function_exists('vslgPlanned') ? vslgPlanned($d[0]) : null;   // АДАПТЕР 49
        $out[] = ['k' => $d[0], 't' => $d[1], 'who' => $d[2], 'url' => $d[3], 'law' => $d[4], 'min' => $d[5], 'ver' => $cur ? vsdMsk($cur['effective_at'], 'd.m.Y') : '—', 'next' => $next ? vsdMsk($next['effective_at'], 'd.m.Y') . ' (запланирована)' : ''];
    }
    $acts = (int)vsdsVal("SELECT COUNT(*) FROM vs_biz_docs WHERE kind = 'act' AND created_at > UTC_TIMESTAMP() - INTERVAL 40 DAY");
    $out[] = ['k' => 'acts', 't' => 'Акты и сверки продавцам', 'who' => 'продавцы', 'url' => '', 'law' => 'суммы в актах — только в «Финансах»', 'min' => '', 'ver' => 'актов за месяц: ' . $acts, 'next' => 'формирует бот «Бизнес-кабинет: акты за месяц» 1-го числа', 'acts' => true];
    return ['items' => $out];
}
function vsdsDocAct(array $A, array $in): array {
    if ($A['role'] !== 'owner') vslErr(403, 'OWNER_ONLY', 'Новую редакцию публикует Владелец');
    $k = (string)($in['k'] ?? ''); if (!in_array($k, ['shop-terms', 'shop-seller-offer', 'shop-ranking'], true)) vslErr(422, 'BAD_DOC');
    $sum = vsdsReason($in['summary'] ?? ''); $major = ($in['kind'] ?? '') === 'major';
    $d = DateTimeImmutable::createFromFormat('d.m.Y', (string)($in['date'] ?? '')); if (!$d) vslErr(422, 'BAD_DATE', 'Дата — ДД.ММ.ГГГГ');
    $min = $major ? 45 : ($k === 'shop-terms' ? 7 : 15); if ($d < new DateTimeImmutable('+' . ($min - 1) . ' days')) vslErr(422, 'DATE_TOO_EARLY', 'Слишком рано: не раньше чем через ' . $min . ' дней');
    vsdConfirm($A, 'Новая редакция «' . $k . '»');
    if (!function_exists('vssDocPublish')) vslErr(503, 'NOT_CONNECTED', 'Публикация — через 55 (doc-publish) и редактор 49');
    vssDocPublish($k, $major ? 'major' : 'regular', $d->format('Y-m-d'), $sum, (int)$A['id']);              // 55: vslgPublish + уведомления buyers/sellers
    vsdsLog($A, 'doc_publish', $k, ['date' => $d->format('Y-m-d')]);
    return ['ok' => true];
}
define('VSDS_RANK_DEF', ['match' => 25, 'stock' => 15, 'delivery' => 12, 'rating' => 12, 'card' => 10, 'seller_sla' => 6, 'reply' => 5, 'cancel' => 5, 'returns' => 4, 'price' => 3, 'fresh' => 3]);   // правка shop2: 11 факторов (55-S4 / 55-S8)
define('VSDS_RANK_KEYS', array_keys(VSDS_RANK_DEF));
define('VSDS_RANK_T', ['match' => 'Совпадение с запросом', 'stock' => 'Наличие', 'delivery' => 'Срок доставки', 'rating' => 'Оценки покупателей', 'card' => 'Качество карточки', 'seller_sla' => 'Соблюдение сроков', 'reply' => 'Скорость ответа', 'cancel' => 'Мало отмен', 'returns' => 'Мало возвратов и споров', 'price' => 'Цена среди похожих', 'fresh' => 'Свежесть', 'div' => 'Разнообразие продавцов']);
function vsdsRank(): array {
    $w = function_exists('vsbTariff') ? (array)vsbTariff('shop_rank') : [];
    $old = $w && !isset($w['card']);                                                                    // старая редакция (6 факторов) — показываем новые значения по умолчанию
    $W = []; foreach (VSDS_RANK_KEYS as $k) $W[$k] = (int)($old ? VSDS_RANK_DEF[$k] : ($w[$k] ?? VSDS_RANK_DEF[$k]));
    $pend = function_exists('pricesPlanned') ? pricesPlanned('shop_rank') : null;                        // АДАПТЕР 46: запланированная смена
    $adj = array_map(fn($a) => ['id' => (int)$a['id'], 'at' => vsdMsk($a['created_at'], 'd.m.Y'), 'what' => (string)$a['what'], 'kind' => (string)$a['kind'], 'till' => $a['till'] ? vsdMsk($a['till'], 'd.m.Y') : '', 'why' => (string)$a['why'], 'who' => vsdsMgr((int)$a['who'])],
        vsdsAll('SELECT a.*, a.admin_id who FROM ' . vsdsT('adj') . ' a WHERE a.removed_at IS NULL ORDER BY a.id DESC LIMIT 100'));
    $guard = ['fake_reviews' => (int)vsdsVal('SELECT COUNT(*) FROM vs_shop_review_links WHERE hidden = 1 AND fraud_score >= 50 AND created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY'), 'price_jump' => 0, 'self_orders' => 0, 'blocked' => 0];
    return ['w' => $W, 'div' => (int)($w['div'] ?? 3), 'personal' => ['on' => function_exists('vslOn') && (bool)vslOn('shop.recs_personal')], 'pending' => $pend ? ['from' => vsdMsk((string)$pend['effective_at'], 'd.m.Y')] : null, 'adj' => $adj, 'guard' => $guard];
}
function vsdsRankAct(array $A, array $in): array {
    if ($A['role'] !== 'owner') vslErr(403, 'OWNER_ONLY', 'Ранжирование меняет Владелец');
    switch ((string)($in['act'] ?? '')) {
        case 'weights':
            $w = []; foreach (VSDS_RANK_KEYS as $k) { $v = (int)($in['w'][$k] ?? -1); if ($v < 0 || $v > 100) vslErr(422, 'BAD_VALUE'); $w[$k] = $v; }
            if (array_sum($w) !== 100) vslErr(422, 'SUM', 'Сумма весов должна быть 100');
            $div = (int)($in['div'] ?? 3); if ($div < 0 || $div > 5) vslErr(422, 'BAD_VALUE', 'Разнообразие — от 0 до 5');
            vsdConfirm($A, 'Веса ранжирования магазина');
            if (!function_exists('pricesScheduleChange')) vslErr(503, 'NOT_CONNECTED', 'Отложенная смена — через пакет 46');
            $cur = vsdsRank()['w'];
            pricesScheduleChange('shop_rank', $w + ['div' => $div], 45, (int)$A['id']);                       // 55: вступает через 45 дней + новая редакция shop-ranking
            $diff = []; foreach ($w as $k => $v) if ((int)$cur[$k] !== $v) $diff[] = [VSDS_RANK_T[$k], (string)$cur[$k], (string)$v];
            $od = (int)vsdsRank()['div']; if ($od !== $div) $diff[] = [VSDS_RANK_T['div'], (string)$od, (string)$div];
            vsdsLog($A, 'rank_save', 'веса', ['diff' => $diff]); return ['ok' => true];
        case 'adj':
            $why = vsdsReason($in['why'] ?? ''); $kind = ($in['kind'] ?? '') === 'restore' ? 'restore' : 'down'; $days = (int)($in['days'] ?? 0); if ($days < 0 || $days > 90) vslErr(422, 'BAD_VALUE');
            vsdsQ('INSERT INTO ' . vsdsT('adj') . ' (what, kind, till, why, admin_id, created_at) VALUES (?, ?, IF(? > 0, UTC_TIMESTAMP() + INTERVAL ? DAY, NULL), ?, ?, UTC_TIMESTAMP())', [vslText((string)($in['what'] ?? ''), 120), $kind, $days, $days, $why, (int)$A['id']]);
            vsdsLog($A, 'rank_adj_' . $kind, vslText((string)($in['what'] ?? ''), 120), ['diff' => [['Поправка', '—', $kind === 'down' ? 'понижение × 0,5' : 'исправление ошибки']]]); return ['ok' => true];
        case 'adj_del':
            vsdsQ('UPDATE ' . vsdsT('adj') . ' SET removed_at = UTC_TIMESTAMP(), removed_by = ? WHERE id = ?', [(int)$A['id'], (int)($in['id'] ?? 0)]);
            vsdsLog($A, 'rank_adj_del', '#' . (int)($in['id'] ?? 0)); return ['ok' => true];
    }
    vslErr(422, 'BAD_ACT');
}
function vsdsFlags(): array {
    $T = ['shop.enabled' => ['Магазин включён', 'Витрина, корзина, кабинет покупателя. Требует бизнес-кабинеты (пакет 52).', 0], 'shop.reviews' => ['Отзывы о товарах', 'Только после получения заказа, один на покупку.', 0],
        'shop.questions' => ['Вопросы о товаре', 'Покупатели спрашивают — продавец отвечает публично.', 0], 'shop.promo_codes' => ['Промокоды магазинов', 'Продавцы создают свои промокоды.', 0],
        'shop.recs' => ['Блок «Рекомендуем»', 'Общий для города, без персональных данных.', 0],
        'shop.recs_personal' => ['Персональные рекомендации', 'Подбор в «Рекомендуем» по просмотрам и покупкам. Только после публикации правил рекомендаций.', 0],
        'shop.review_platform_reply' => ['Ответ ВикСейл под отзывами', 'Нейтральный публичный ответ площадки под отзывом о товаре.', 0],
        'shop.delivery_services' => ['Службы доставки', 'Трек-номера и расчёт доставки (пакет 61).', 0],
        'shop.pay_online' => ['Оплата товаров через ВикСейл', 'Этап 3. Только Владелец, после договора с банком и новых правил.', 3], 'shop.returns_online' => ['Возвраты денег через ВикСейл', 'Этап 3, только вместе с оплатой.', 3]];
    $out = [];
    foreach ($T as $k => $t) {
        $on = function_exists('vslOn') ? (bool)vslOn($k) : false;
        $soon = ($k === 'shop.delivery_services' && !(function_exists('vsIntFlag') && vsIntFlag('goods_delivery'))) || ($t[2] === 3 && vsdsStage() < 3)
            || ($k === 'shop.recs_personal' && !(function_exists('vslgCurrent') && vslgCurrent('shop-recs')))                // правила рекомендаций ещё не опубликованы (149-ФЗ ст. 10.2-2)
            || ($k === 'shop.review_platform_reply' && !function_exists('vssReviewPlatformReply'));                       // витрина 55 ещё не умеет показывать (55-S7)
        $last = vsdsAll("SELECT a.created_at, a.user_id who FROM " . vsdsT('audit') . " a WHERE a.action = 'adm_shop_flag' AND JSON_UNQUOTE(JSON_EXTRACT(a.meta, '$.t')) = ? ORDER BY a.id DESC LIMIT 1", [$k])[0] ?? null;
        $out[] = ['k' => $k, 't' => $t[0], 'd' => $t[1], 'on' => $on, 'soon' => $soon, 'need' => $t[2] ?: null, 'owner' => in_array($k, VSDS_FLAGS_OWNER, true), 'last' => $last ? vsdsMgr((int)$last['who']) . ', ' . vsdMsk($last['created_at']) : ''];
    }
    $lock = [['t' => 'Договор с банком для площадок (номинальный или специальный счёт)', 'ok' => function_exists('vsIntFlag') && (bool)vsIntFlag('bank_contract')],   // АДАПТЕР 60
        ['t' => 'Правила площадки изменены и опубликованы (отметка «Правила изменены»)', 'ok' => function_exists('vsIntFlag') && (bool)vsIntFlag('rules_marked')],
        ['t' => 'Маршрут «Оплата товаров» в «Платёжных системах»', 'ok' => function_exists('vsIntFlag') && (bool)vsIntFlag('goods_allowed')]];
    return ['stage' => vsdsStage(), 'flags' => $out, 'lock' => $lock];
}
function vsdsFlagSet(array $A, array $in): array {
    $k = (string)($in['key'] ?? ''); if (!in_array($k, VSDS_FLAGS, true)) vslErr(422, 'BAD_FLAG');
    if (in_array($k, VSDS_FLAGS_OWNER, true) && $A['role'] !== 'owner') vslErr(403, 'OWNER_ONLY', 'Этот выключатель меняет только Владелец');
    if ($k === 'shop.recs_personal' && !empty($in['on']) && !(function_exists('vslgCurrent') && vslgCurrent('shop-recs'))) vslErr(409, 'RULES_FIRST', 'Сначала опубликуйте правила рекомендаций (ст. 10.2-2 149-ФЗ)');
    if (!function_exists('vssFlagSet')) vslErr(503, 'NOT_CONNECTED', 'Выключатели — через 55 (flag-set)');
    $was = function_exists('vslOn') ? (bool)vslOn($k) : null;
    vssFlagSet($k, !empty($in['on']), (int)$A['id']);                                                   // 55: замки LEGAL_LOCK / RULES_NOT_MARKED / GOODS_DELIVERY_OFF
    vsdsLog($A, 'flag', $k, ['on' => !empty($in['on']), 'diff' => [[array_column(vsdsFlags()['flags'], 't', 'k')[$k] ?? 'Выключатель', $was === null ? '' : ($was ? 'включено' : 'выключено'), !empty($in['on']) ? 'включено' : 'выключено']]]);
    return ['ok' => true];
}
function vsdsStageSet(array $A, array $in): array {
    if ($A['role'] !== 'owner') vslErr(403, 'OWNER_ONLY', 'Этап меняет только Владелец');
    $s = (int)($in['stage'] ?? 0); if ($s < 1 || $s > 3) vslErr(422, 'BAD_VALUE'); $why = vsdsReason($in['reason'] ?? '', 5, 500);
    vsdConfirm($A, 'Этап магазина → ' . $s, true);                                                       // код ВСЕГДА, даже в наладке
    if ($s === 3 && !(function_exists('vsIntFlag') && vsIntFlag('goods_allowed'))) vslErr(409, 'LEGAL_LOCK', 'Этап 3 заперт: договор с банком, «Правила изменены», маршрут «Оплата товаров» в «Платёжных системах»');
    if (!function_exists('vsprRequest')) vslErr(503, 'NOT_CONNECTED', 'Смена этапа — заявкой пакета 60 (карантин, откат)');
    vsprRequest($A, 'stage', ['stage' => $s, 'reason' => $why]);                                          // 60: заявка → карантин 60 мин → применение; сторож и журнал
    vsdsLog($A, 'stage_request', 'этап ' . $s, ['reason' => $why, 'diff' => [['Этап', (string)vsdsStage(), (string)$s]]]);
    return ['ok' => true];
}

/* ---------- 11. Журнал (правка shop2 18.10: раздел, человек, период, закладки, «было → стало», ссылка на объект) ---------- */
define('VSDS_LOG_GRP', ['orders' => ['order_%'], 'disputes' => ['dispute_%'], 'moder' => ['moder_%'], 'reviews' => ['review_%'], 'sellers' => ['seller_%'], 'catalog' => ['section_%'],
    'rank' => ['rank_%'], 'flags' => ['flag%', 'stage_%'], 'docs' => ['doc_%'], 'export' => ['export%', 'mail%']]);
define('VSDS_LOG_SCR', ['orders' => 'shop_orders', 'disputes' => 'shop_disputes', 'moder' => 'shop_moder', 'reviews' => 'shop_reviews', 'sellers' => 'shop_sellers', 'catalog' => 'shop_catalog', 'rank' => 'shop_rank', 'flags' => 'shop_flags', 'docs' => 'shop_docs']);
function vsdsLogGrp(string $a): string { foreach (VSDS_LOG_GRP as $g => $pats) foreach ($pats as $pt) if (fnmatch(str_replace('%', '*', $pt), $a)) return $g; return ''; }
function vsdsLogMarks(array $A): array {
    $j = json_decode((string)vsdsVal('SELECT JSON_EXTRACT(prefs_json, \'$.log_marks\') FROM vs_dash_staff WHERE admin_id = ?', [(int)$A['id']]), true);
    return array_slice(array_values(array_filter(array_map('intval', (array)$j))), -200);
}
function vsdsLogMark(array $A, array $in): array {
    $ids = array_slice(vslIds($in['ids'] ?? []), -200);
    vsdsQ('UPDATE vs_dash_staff SET prefs_json = JSON_SET(COALESCE(prefs_json, \'{}\'), \'$.log_marks\', CAST(? AS JSON)) WHERE admin_id = ?', [json_encode(array_values($ids)), (int)$A['id']]);
    return ['ok' => true];
}
function vsdsLog2(array $f, array $A = []): array {
    $w = ["(a.action LIKE 'adm_shop%' OR a.action LIKE 'shop%')"]; $p = [];
    if (($f['kind'] ?? '') === 'bot') $w[] = "a.actor_kind = 'system'"; if (($f['kind'] ?? '') === 'person') $w[] = "a.actor_kind <> 'system'";
    if (isset(VSDS_LOG_GRP[$f['grp'] ?? ''])) { $or = []; foreach (VSDS_LOG_GRP[$f['grp']] as $pt) { $or[] = 'a.action LIKE ?'; $p[] = 'adm_shop_' . $pt; } $w[] = '(' . implode(' OR ', $or) . ')'; }   // шаблоны — только из константы
    if (ctype_digit((string)($f['who'] ?? '')) && (int)$f['who'] > 0) { $w[] = "a.actor_kind = 'admin' AND a.user_id = ?"; $p[] = (int)$f['who']; }
    if (in_array((string)($f['period'] ?? ''), ['1', '7', '30', '90'], true)) { $w[] = 'a.created_at > UTC_TIMESTAMP() - INTERVAL ? DAY'; $p[] = (int)$f['period']; }
    if (($f['view'] ?? '') === 'changes') $w[] = "JSON_LENGTH(JSON_EXTRACT(a.meta, '$.diff')) > 0";
    if (($f['view'] ?? '') === 'mark') { $m = $A ? vsdsLogMarks($A) : []; if (!$m) return ['items' => [], 'total' => 0, 'people' => []]; $w[] = 'a.id IN (' . implode(',', $m) . ')'; }   // только целые
    if (($f['q'] ?? '') !== '') { $w[] = '(a.action LIKE ? OR a.meta LIKE ?)'; $l = vsdsLike($f['q']); array_push($p, $l, $l); }
    $rows = vsdsAll('SELECT a.id, a.actor_kind, a.user_id, a.action, a.meta, a.created_at, a.user_id who FROM ' . vsdsT('audit') . ' a WHERE ' . implode(' AND ', $w) . ' ORDER BY a.id DESC LIMIT 300', $p);
    $L = ['dispute_view' => 'Просмотр спора', 'dispute_ok' => 'Спор: в пользу покупателя', 'dispute_refuse' => 'Спор: отказано', 'dispute_partial' => 'Спор: частичный возврат', 'dispute_ask' => 'Спор: запрошены пояснения', 'dispute_escalate' => 'Спор передан Владельцу',
        'order_cancel' => 'Заказ отменён', 'order_extend' => 'Срок заказа продлён', 'order_contact' => 'Сообщение по заказу', 'moder_ok' => 'Товар одобрен', 'moder_no' => 'Товар отклонён',
        'seller_warn' => 'Предупреждение продавцу', 'seller_limit' => 'Ограничение продавца', 'seller_block' => 'Прекращено участие продавца', 'flag' => 'Выключатель', 'stage_request' => 'Заявка на смену этапа', 'rank_save' => 'Веса ранжирования', 'doc_publish' => 'Новая редакция документа',
        'rank_adj_down' => 'Понижение в выдаче', 'rank_adj_restore' => 'Исправление позиции', 'rank_adj_del' => 'Поправка выдачи снята', 'section_on' => 'Показ раздела', 'section_menu' => 'Раздел в меню витрины', 'section_map' => 'Связь раздела с доской', 'section_rename' => 'Раздел переименован',
        'section_sort' => 'Порядок разделов', 'section_icon' => 'Иконка раздела', 'section_filters' => 'Фильтры раздела', 'section_seo' => 'SEO раздела', 'section_move' => 'Раздел перенесён', 'section_merge' => 'Разделы слиты',
        'section_mass_on' => 'Разделы включены массово', 'section_mass_off' => 'Разделы выключены массово', 'section_mass_menu_on' => 'Разделы показаны в меню', 'section_mass_menu_off' => 'Разделы убраны из меню'];
    foreach (VSDS_REV_T as $k => $t) $L['review_' . $k] = $t;
    $items = array_map(function ($r) use ($L) {
        $a = preg_replace('/^adm_shop_|^shop_/', '', (string)$r['action']); $m = json_decode((string)$r['meta'], true) ?: []; $g = vsdsLogGrp($a);
        $diff = array_map(fn($d) => array_map(fn($x) => mb_substr((string)$x, 0, 200), array_slice(array_values((array)$d), 0, 3)), array_slice((array)($m['diff'] ?? []), 0, 12));
        $ref = (string)($m['ref'] ?? ''); $obj = (string)($m['t'] ?? '');
        $link = isset(VSDS_LOG_SCR[$g]) ? ['s' => VSDS_LOG_SCR[$g]] + ($ref !== '' ? ['id' => $ref] : (preg_match('/^(VS|R)-\d{6}-\d{5}$/', $obj) ? ['id' => $obj] : [])) : null;
        return ['id' => (int)$r['id'], 'at' => vsdMsk($r['created_at']), 'kind' => $r['actor_kind'] === 'system' ? 'bot' : 'person', 'who' => $r['actor_kind'] === 'system' ? 'робот магазина' : ($r['actor_kind'] === 'admin' ? vsdsMgr((int)$r['who']) : 'продавец или покупатель'),
            'what' => $L[$a] ?? 'Действие в магазине', 'obj' => $obj, 'grp' => $g, 'diff' => $diff, 'link' => $link, 'more' => 'Запись не меняется и не удаляется. IP — обезличенная метка сети.'];
    }, $rows);
    $people = array_map(fn($x) => [(string)(int)$x['user_id'], vsdsMgr((int)$x['user_id'])], vsdsAll("SELECT DISTINCT a.user_id FROM " . vsdsT('audit') . " a JOIN vs_dash_team t ON t.admin_id = a.user_id WHERE a.actor_kind = 'admin' AND a.action LIKE 'adm_shop%' AND a.created_at > UTC_TIMESTAMP() - INTERVAL 90 DAY LIMIT 50"));
    return ['items' => $items, 'total' => count($items), 'people' => $people];
}

/* ---------- 12. Жалобы (общие): «Окно Пожаловаться» + магазин ---------- */
function vsdsComplaints(array $f, array $A = []): array {
    $w = []; $p = [];
    if (($A['role'] ?? '') === 'accountant') $w[] = vsdsCmpAccSql();   // Бухгалтер видит только свои темы
    switch ($f['view'] ?? 'open') {
        case 'open': $w[] = "x.status IN ('new','in_review')"; break; case 'urgent': $w[] = "x.status IN ('new','in_review') AND x.priority > 0"; break;
        case 'late': $w[] = "x.status IN ('new','in_review') AND x.due_at < UTC_TIMESTAMP() + INTERVAL 4 HOUR"; break; case 'shop': $w[] = "x.target_type IN ('shop_review','product','seller','order')"; break;
        case 'done': $w[] = "x.status IN ('accepted','rejected','duplicate')"; break;
    }
    if (preg_match('/^[a-z_]{2,20}$/', (string)($f['grp'] ?? ''))) { $w[] = 'rr.group_code = ?'; $p[] = $f['grp']; }
    if (preg_match('/^[a-z_]{2,20}$/', (string)($f['target'] ?? ''))) { $w[] = 'x.target_type = ?'; $p[] = $f['target']; }
    if (!empty($f['id'])) { $w[] = 'x.id = ?'; $p[] = (int)$f['id']; }
    if (preg_match('/^Объявление № (\d{1,10})$/u', trim((string)($f['q'] ?? '')), $mm)) { $w[] = "x.target_type = 'listing' AND x.target_id = ?"; $p[] = (int)$mm[1]; $f['q'] = ''; }   // 17.10 связи: «Жалобы на это объявление» из карточки объявления
    if (($f['q'] ?? '') !== '') { $w[] = '(rr.title LIKE ? OR x.comment LIKE ?)'; $l = vsdsLike($f['q']); array_push($p, $l, $l); }
    $rows = vsdsAll('SELECT x.id, x.target_type, x.target_id, x.reporter_role, x.reporter_id, x.author_id, x.reason_code, x.comment, x.priority, x.weight, x.auto_hidden, x.status, x.decision_note, x.due_at, x.created_at, rr.title why, rr.law_ref law, rr.group_code grp, g.title grp_t
        FROM ' . vsdsT('complaints') . ' x JOIN ' . vsdsT('c_reasons') . ' rr ON rr.code = x.reason_code AND rr.target_type = x.target_type JOIN ' . vsdsT('c_groups') . ' g ON g.code = rr.group_code AND g.target_type = rr.target_type'
        . ($w ? ' WHERE ' . implode(' AND ', $w) : '') . ' ORDER BY (x.priority * x.weight) DESC, x.due_at ASC LIMIT 200', $p);
    $TT = ['review' => 'Отзыв о продавце', 'shop_review' => 'Отзыв о товаре', 'listing' => 'Объявление', 'product' => 'Товар магазина', 'seller' => 'Продавец', 'message' => 'Сообщение в чате', 'order' => 'Заказ'];
    $LINK = ['message' => 'messages', 'listing' => 'ads', 'shop_review' => 'shop_reviews', 'review' => 'reviews', 'product' => 'shop_moder', 'seller' => 'shop_sellers', 'order' => 'shop_orders'];
    $CST = ['new' => ['wait', 'новая'], 'in_review' => ['wait', 'в работе'], 'accepted' => ['on', 'принята'], 'rejected' => ['off', 'отклонена'], 'duplicate' => ['off', 'дубль']];
    $items = array_map(function ($r) use ($TT, $LINK, $CST) {
        $rep = (int)vsdsVal("SELECT COUNT(*) FROM vs_complaints WHERE author_id = ? AND status = 'accepted' AND created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY", [(int)$r['author_id']]);
        $obj = function_exists('vsComplaintTarget') ? (array)vsComplaintTarget((string)$r['target_type'], (int)$r['target_id']) : [];      // контракт «Окна»: название объекта без ПДн
        return ['id' => (int)$r['id'], 'code' => (string)$r['reason_code'], 'grp' => (string)$r['grp'], 'grp_t' => (string)$r['grp_t'], 'why' => (string)$r['why'], 'law' => (string)$r['law'], 'target' => (string)$r['target_type'], 'target_t' => $TT[$r['target_type']] ?? '—',
            'obj' => (string)($obj['title'] ?? ($TT[$r['target_type']] ?? 'Объект') . ' № ' . (int)$r['target_id']), 'from' => $r['reporter_role'] === 'subject' ? 'тот, о ком отзыв' : 'другой пользователь (профиль № ' . (int)$r['reporter_id'] . ')',
            'at' => vsdMsk($r['created_at']), 'weight' => (int)$r['weight'], 'repeat' => $rep, 'hidden' => (bool)$r['auto_hidden'], 'text' => (string)$r['comment'], 'prio' => (int)$r['priority'], 'left' => vsdsHours($r['due_at']),
            'status' => (string)$r['status'], 'st' => $CST[$r['status']] ?? ['off', '—'], 'decision' => (string)($r['decision_note'] ?? ''), 'link' => $LINK[$r['target_type']] ?? 'complaints',
            'from_uid' => (int)$r['reporter_id'], 'about_uid' => (int)$r['author_id'], 'about_t' => (int)$r['author_id'] ? 'профиль № ' . (int)$r['author_id'] : ''];   // 17.10 связи: заявитель и на кого жалуются → «Пользователи» (только номера, без ПДн)
    }, $rows);
    $stat = array_map(fn($g) => [(string)$g['title'], (int)$g['n']], vsdsAll("SELECT g.title, COUNT(x.id) n FROM vs_complaint_groups g LEFT JOIN vs_complaint_reasons rr ON rr.group_code = g.code AND rr.target_type = g.target_type LEFT JOIN vs_complaints x ON x.reason_code = rr.code AND x.target_type = rr.target_type AND x.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY WHERE g.target_type = 'review' AND g.active = 1 GROUP BY g.code, g.title, g.sort ORDER BY g.sort"));
    $week = []; for ($i = 6; $i >= 0; $i--) $week[] = (int)vsdsVal('SELECT COUNT(*) FROM vs_complaints WHERE created_at >= UTC_DATE() - INTERVAL ? DAY AND created_at < UTC_DATE() - INTERVAL ? DAY', [$i, $i - 1]);
    $repeat = array_map(fn($r) => ['who' => 'профиль № ' . (int)$r['author_id'], 'n' => (int)$r['n'], 't' => 'принятых жалоб за 30 дней'], vsdsAll("SELECT author_id, COUNT(*) n FROM vs_complaints WHERE status = 'accepted' AND created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY GROUP BY author_id HAVING n >= 3 ORDER BY n DESC LIMIT 5"));
    return ['items' => $items, 'total' => count($items), 'stat' => $stat, 'week' => $week, 'repeat' => $repeat];
}
function vsdsComplaintAct(array $A, array $in): array {
    $ids = array_slice(vslIds($in['ids'] ?? []), 0, 100); $act = (string)($in['act'] ?? ''); if (!isset(VSDS_CMP_DEC[$act])) vslErr(422, 'BAD_ACT');
    $text = vslText((string)($in['text'] ?? ''), 500, true);
    if (in_array($act, ['hide', 'keep', 'edit_request'], true) && mb_strlen($text) < 10) vslErr(422, 'REASON', 'Пояснение к решению — не короче 10 знаков: его получит заявитель');
    if ($A['role'] === 'accountant' && $ids) {   // Бухгалтер решает только жалобы по деньгам (чужая — 404, не раскрываем)
        $mine = array_map('intval', array_column(vsdsAll('SELECT x.id FROM ' . vsdsT('complaints') . ' x WHERE x.id IN (' . implode(',', array_map('intval', $ids)) . ') AND ' . vsdsCmpAccSql()), 'id'));
        if (array_diff($ids, $mine)) vslErr(404, 'NOT_FOUND', 'Жалоба не найдена');
    }
    $n = 0;
    foreach ($ids as $id) {
        if ($act === 'take') vsdsQ("UPDATE vs_complaints SET status = 'in_review' WHERE id = ? AND status = 'new'", [$id]);
        elseif ($act === 'escalate') { vsdsQ("UPDATE vs_complaints SET status = 'in_review' WHERE id = ?", [$id]); vsdShopNotify('complaint', 'Жалоба № ' . $id . ' передана Владельцу', '/admin2/?s=complaints', ['owner'], $text, 'cmp_esc:' . $id, 'bad'); }
        elseif (class_exists('Complaints')) Complaints::decide($id, $act, $text, (int)$A['id']);              // «Окно Пожаловаться»: статусы, уведомления, авто-дубли, возражение 30 дней
        else vslErr(503, 'NOT_CONNECTED', 'Нет модуля жалоб (lib/Complaints.php, пакет «Окно Пожаловаться»)');
        vsdsLog($A, 'complaint_' . $act, '№ ' . $id); $n++;
    }
    return ['ok' => true, 'done' => $n];
}
} // function_exists
