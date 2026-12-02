<?php
/**
 * ВикСейл — пакет 31 «Бухгалтер»: общая библиотека v1.0 (16.10.2026). Подключается api/acc-*.php, cron/acc-daily.php, public/ad-report.php.
 *
 * ГЛАВНОЕ ПРАВИЛО: Бухгалтер НЕ ведёт второй учёт денег и ВикКойнов. Он ЧИТАЕТ учёт ТЗ v7:
 *   vs_orders, vs_wallet_accounts, vs_wallet_tx, vs_wallet_topups, vs_bonus_ledger, vs_bonus_moves, vs_receipts, vs_yk_events
 *   и строит отчёты, сверки и сигналы. Единственные «денежные» действия — ВЫЗОВЫ функций ТЗ:
 *     • ручное начисление ВикКойнов — bonusCredit() (с причиной, лимитами и вторым подтверждением Владельца);
 *     • возврат денег — функция возврата ТЗ (orderRefund / orderRefundFull — адаптер vsAccRefund); подтверждение — webhook refundConfirmed().
 *   Никаких UPDATE/INSERT в таблицы денег и ВикКойнов в этом пакете нет (проверка PROTOCOL 6.3: поиск по коду).
 *
 * БЕЗОПАСНОСТЬ: только подготовленные запросы; имена таблиц — константы; CSRF на всё изменяющее; роли Владелец/Бухгалтер;
 *   2FA админки; ограничение частоты; журнал vs_acc_log; ПДн — маской (полностью — только Владелец, с записью в журнал);
 *   выгрузки — защита от формул (' перед = + - @ TAB CR).
 * Всё, что помечено «АДАПТЕР», сверить на этапе 0 протокола.
 */
declare(strict_types=1);
if (!isset($_SERVER['DOCUMENT_ROOT']) || $_SERVER['DOCUMENT_ROOT'] === '') $_SERVER['DOCUMENT_ROOT'] = dirname(__DIR__, 2);   // АДАПТЕР: для cron (CLI)
require_once __DIR__ . '/_lk_common.php';          // ядро API ЛК: bootstrap, vslOk/vslErr/vslInput/vslText/vslId/vslRate, VslFail

/* ======================= АДАПТЕР: таблицы и колонки учёта ТЗ v7 (сверить на этапе 0) ======================= */
const VSACC_T_ORDERS  = 'vs_orders';
const VSACC_T_TX      = 'vs_wallet_tx';
const VSACC_T_ACC     = 'vs_wallet_accounts';
const VSACC_T_TOPUPS  = 'vs_wallet_topups';
const VSACC_T_LOTS    = 'vs_bonus_ledger';
const VSACC_T_MOVES   = 'vs_bonus_moves';
const VSACC_T_REC     = 'vs_receipts';
const VSACC_T_YK      = 'vs_yk_events';
const VSACC_T_USERS   = 'users';               // АДАПТЕР: таблица пользователей сайта
const VSACC_T_REF     = 'vs_referrals';        // ТЗ 2.11
const VSACC_T_AD_CLICKS = '';                   // АДАПТЕР: если на сайте есть отдельная таблица кликов (day, creative_id, clicks) — имя сюда
const VSACC_O_PAID_AT = 'paid_at';              // АДАПТЕР: колонка «когда оплачен» в vs_orders
const VSACC_TOP_AT    = 'succeeded_at';           // АДАПТЕР: колонка времени успешного пополнения в vs_wallet_topups (если есть succeeded_at — её)
const VSACC_ACC_BAL   = 'balance_kop';          // АДАПТЕР: колонка остатка в vs_wallet_accounts
const VSACC_O_METHOD  = '';                     // АДАПТЕР: колонка способа оплаты заказа (sbp/card/…), если есть; '' — считаем «карта»
/** Статусы заказа «оплачен» (деньги получены). АДАПТЕР: сверить с ENUM vs_orders.status. */
const VSACC_PAID_ST = ['paid', 'active', 'scheduled', 'done', 'completed', 'expired', 'partially_refunded', 'refunded'];
/** Услуги → группы отчёта. Новые product_type добавлять сюда. */
const VSACC_GROUPS = [
    'promo' => 'promo', 'promo_package' => 'promo', 'vip' => 'vip', 'placement_single' => 'placement', 'placement_pack' => 'placement',
    'subscription' => 'subscription', 'supporter' => 'supporter', 'site_link' => 'site_link', 'seller_offer' => 'mailing', 'ppr_advance' => 'ppr',
    'ad_banner' => 'ads', 'ad_video' => 'ads', 'ad_text' => 'ads', 'ad_special' => 'ads', 'ad_mailing' => 'ads',
    'extra_photos' => 'media', 'listing_video' => 'media',   // пакет 43 «Видео и доп. фото»
];
const VSACC_GROUP_TITLES = ['promo' => 'Продвижение', 'vip' => 'VIP-статус', 'placement' => 'Размещения', 'subscription' => 'Подписки «Бизнес»',
    'supporter' => 'ВикДруг', 'site_link' => 'Ссылка на сайт', 'ads' => 'Реклама', 'mailing' => 'Рассылки спецпредложений', 'ppr' => 'Оплата за результат', 'media' => 'Фото и видео к объявлению', 'other' => 'Прочее'];
/** Где ВикКойны запрещены (ТЗ 3.1.7, v7.6 п. 2.2, пакеты 19/26/28): реклама, ссылка на сайт, ВикДруг, пополнение, оплата за результат. */
const VSACC_NO_COINS_TYPES = ['ad_banner', 'ad_video', 'ad_text', 'ad_special', 'ad_mailing', 'site_link', 'supporter', 'topup', 'ppr_advance'];
const VSACC_NO_COINS_RULES = ['launch', 'promo_price'];   // АДАПТЕР: price_rule акционных цен (VIP запуска, 745 ₽)
/** Источники партий ВикКойнов (vs_bonus_ledger.source) → виды отчёта (ТЗ v7 3.1.1, 3.15; v7.6; пакеты 26/34/40).
 *  ВАЖНО (ТЗ 3.1.3): подарок за подтверждение телефона и за подтверждение e-mail — ОДИН (welcome_register, «первый подтверждённый
 *  контакт»), отдельных сумм за телефон и за e-mail нет — поэтому и строка одна. Новый источник без строки здесь попадёт в «Прочее»,
 *  а проверка rule_coins_unknown_src (ниже) покажет его в «Нарушениях», чтобы его не потеряли. */
const VSACC_COIN_KINDS = [
    'welcome_register' => 'contact', 'welcome_listing' => 'first_ad', 'referral_invitee' => 'invitee',
    'useful_action' => 'useful', 'social_link_vk' => 'social', 'social_link_tg' => 'social',
    'topup' => 'topup', 'referral_inviter' => 'referral',
    'admin' => 'manual', 'compensation' => 'manual', 'promo' => 'promo', 'pay_gift' => 'promo', 'vip_monthly' => 'vip', 'restore' => 'restore',
    'photo_pack_bonus' => 'photo_pack',   // пакет 43: подарок за пакет фото 5/8/10
];
/** Полезные действия (vs_useful_action_events.action, ТЗ 3.15) → строки отчёта. */
const VSACC_USEFUL_KINDS = ['profile_complete' => 'useful_profile', 'first_listing_5photos' => 'useful_photos', 'listing_5photos' => 'useful_photos', 'fast_reply' => 'useful_reply'];
const VSACC_COIN_TITLES = [
    'contact' => 'Новичку: подтверждение телефона или e-mail', 'first_ad' => 'Новичку: первое объявление', 'invitee' => 'Приглашённому другу',
    'useful_profile' => 'Заполненный профиль', 'useful_photos' => 'Объявления с 5+ фото', 'useful_reply' => 'Быстрый ответ покупателю',
    'useful' => 'Полезные действия (вид не определён)', 'social' => 'Привязка соцсети', 'referral' => 'За друзей (пригласившему)',
    'topup' => 'За пополнение Кошелька', 'manual' => 'Ручные (Бухгалтер)', 'promo' => 'Акции и подарки к оплате', 'vip' => 'VIP-клиентам (ежемесячно)',
    'restore' => 'Вернулись после отказа', 'photo_pack' => 'Подарок за пакет фото', 'other' => 'Прочее'];
/** Знак движений vs_bonus_moves для остатка «на дату». АДАПТЕР: сверить с ТЗ 2.5 — пишется ли 'credit' для лота на проверке
 *  (если да и потом пишется 'release' — поставить 'release' => 0, иначе остаток задвоится). */
const VSACC_COIN_SIGN = ['credit' => 1, 'release' => 0, 'restore' => 1, 'spend' => -1, 'expire' => -1, 'cancel' => -1, 'reject' => 0];
/* ======================= конец АДАПТЕРА ======================= */

const VSACC_RULE_TITLES = [
    'recon_bank_no_order' => 'Банк сообщил об оплате, а заказ не проведён',
    'recon_order_no_bank' => 'Заказ оплачен, а подтверждения банка нет',
    'recon_no_receipt' => 'Нет чека по оплате',
    'recon_receipt_failed' => 'Чек не сформирован',
    'recon_receipt_amount' => 'Сумма чека не равна сумме оплаты',
    'recon_topup_no_receipt' => 'Пополнение без чека',
    'recon_refund_no_receipt' => 'Возврат без чека',
    'recon_wallet_mismatch' => 'Остаток Кошелька не сходится с операциями',
    'recon_registry' => 'Реестр эквайера не сходится с заказами',
    'rule_coins_over_50' => 'ВикКойнами оплачено больше 50 %',
    'rule_coins_forbidden' => 'ВикКойны там, где нельзя',
    'rule_dup_payment' => 'Похоже на двойную оплату',
    'rule_topup_over' => 'Пополнение выше лимита',
    'rule_ref_carousel' => 'Подозрительные приглашения («карусель»)',
    'rule_negative' => 'Отрицательный или неверный остаток',
    'rule_manual_bypass' => 'Ручное начисление мимо Бухгалтера',
    'rule_big_credit' => 'Крупное начисление ВикКойнов',
    'rule_coins_unknown_src' => 'ВикКойны из неизвестного источника',
];

if (!function_exists('vsAccAdmin')) {

    /* ---------------- доступ, роли, журнал ---------------- */
    /** Текущий сотрудник админки: ['id','role' => owner|accountant]. Без входа/2FA/роли — 401/403. */
    function vsAccAdmin(): array {
        if (defined('VSACC_NATIVE_ROUTE') && VSACC_NATIVE_ROUTE === true && function_exists('vsAccNativeActor')) return vsAccNativeActor();
        static $me = null;
        if ($me !== null) return $me;
        if (session_status() !== PHP_SESSION_ACTIVE) session_start();
        $adm = function_exists('currentAdmin') ? currentAdmin() : null;                                    // АДАПТЕР (как в пакете 25)
        if (!is_array($adm) || empty($adm['id'])) vslErr(401, 'AUTH', 'Войдите в админку');
        if (empty($adm['twofa_ok'])) vslErr(403, 'TWOFA', 'Нужна двухфакторная проверка');                  // АДАПТЕР
        $st = db()->prepare('SELECT role FROM vs_admin_roles WHERE admin_id = ?');
        $st->execute([(int)$adm['id']]);
        $role = (string)($st->fetchColumn() ?: '');
        // Главный администратор сайта без записи в vs_admin_roles считается Владельцем (на сайте сейчас 1 админ — recon 16.10)
        // аудит 16.10: запасной «Владелец» — только пока в vs_admin_roles нет ни одного Владельца (первый запуск) и только для admin_id из настройки,
        // иначе любой второй администратор сайта стал бы Владельцем «Бухгалтера» автоматически.
        $ownerCfg = (int)tariff('accountant.owner_admin_id', 0);
        if (!function_exists('vsOwnerRole') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php';   /* АУДИТ 19-10 — исправлено (решение Игоря): Владелец и Бухгалтер — только по конфигу установки (ядро lib/VsOwnerCfg.php); «первый администратор = Владелец» убрано */ $role = function_exists('vsOwnerRole') ? vsOwnerRole($adm, $role) : (in_array($role, ['owner', 'accountant'], true) ? '' : $role);
        if (!in_array($role, ['owner', 'accountant'], true)) vslErr(403, 'NO_ROLE', 'Нет доступа к разделу «Бухгалтер»');
        return $me = ['id' => (int)$adm['id'], 'role' => $role];
    }
    /** Права: что можно каждой роли. */
    function vsAccCan(string $perm): bool {
        $r = vsAccAdmin()['role'];
        $map = ['view' => ['owner', 'accountant'], 'export' => ['owner', 'accountant'], 'alerts' => ['owner', 'accountant'],
                'coins_request' => ['owner', 'accountant'], 'coins_approve' => ['owner'], 'refund' => ['owner'], 'reveal' => ['owner'],
                'links' => ['owner', 'accountant'], 'roles' => ['owner'], 'registry' => ['owner', 'accountant']];
        return in_array($r, $map[$perm] ?? [], true);
    }
    function vsAccNeed(string $perm): void { if (!vsAccCan($perm)) vslErr(403, 'FORBIDDEN', 'Это действие доступно только Владельцу'); }
    /** Вставить в начало страниц админки «Переписка», «Пользователи» (личные данные) — Бухгалтеру туда нельзя. */
    function vsAccDenyAccountant(): void {
        if (!function_exists('currentAdmin')) return;
        $a = currentAdmin(); if (!is_array($a) || empty($a['id'])) return;
        $st = db()->prepare('SELECT role FROM vs_admin_roles WHERE admin_id = ?'); $st->execute([(int)$a['id']]);
        if ($st->fetchColumn() === 'accountant') { http_response_code(403); exit('Раздел недоступен для роли «Бухгалтер»'); }
    }
    function vsAccLog(string $action, ?string $object = null, array $meta = []): void {
        try {
            $me = vsAccAdmin();
            db()->prepare('INSERT INTO vs_acc_log (admin_id, role, action, object, meta, ip, created_at) VALUES (?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())')
                ->execute([$me['id'], $me['role'], mb_substr($action, 0, 48), $object !== null ? mb_substr($object, 0, 64) : null,
                           json_encode($meta, JSON_UNESCAPED_UNICODE), inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '0.0.0.0')) ?: null]);
        } catch (Throwable $e) { error_log('vsacc log: ' . get_class($e)); }
    }
    function vsAccRate(string $action, int $max, int $windowSec): void { vslRate('acc_' . $action, vsAccAdmin()['id'], $max, $windowSec); }
    function vsAccFlag(string $f): bool { return vslOn('accountant.' . $f); }

    /* ---------------- формат, маски, период ---------------- */
    function vsAccRub($kop): string { $k = (int)$kop; return ($k < 0 ? '-' : '') . sprintf('%d.%02d', intdiv(abs($k), 100), abs($k) % 100); }
    function vsAccCoins($kop): int { return intdiv((int)$kop, 100); }                          // целые ВикКойны, вниз (ТЗ §10 п. 2)
    function vsAccPct(int $part, int $whole): string { if ($whole <= 0) return '0.0'; $x = intdiv($part * 1000 + intdiv($whole, 2), $whole); return intdiv($x, 10) . '.' . ($x % 10); }
    /** «1 234,56» / «1234.5» / «-12» → копейки, без float. Неверная строка → null. */
    function vsAccParseRub(string $v): ?int {
        $v = str_replace([' ', "\xC2\xA0", ','], ['', '', '.'], trim($v));
        if (!preg_match('/^(-?)(\d{1,12})(?:\.(\d{1,2}))?$/', $v, $m)) return null;
        $k = (int)$m[2] * 100 + (int)str_pad($m[3] ?? '0', 2, '0');
        return $m[1] === '-' ? -$k : $k;
    }
    function vsAccPctOf(int $kop, string $pct): int {                                           // half-up, без float: «2.8» → 280 б.п.
        if (!preg_match('/^\d{1,2}(?:[.,]\d{1,2})?$/', $pct)) return 0;
        [$a, $b] = array_pad(explode('.', str_replace(',', '.', $pct)), 2, '0');
        $bp = (int)$a * 100 + (int)str_pad(substr($b, 0, 2), 2, '0');
        return intdiv($kop * $bp + 5000, 10000);
    }
    function vsAccMaskName(?string $n): string {
        $n = trim((string)$n); if ($n === '') return '—';
        $p = preg_split('/\s+/u', $n);
        return mb_substr($p[0], 0, 24) . (isset($p[1]) ? ' ' . mb_substr($p[1], 0, 1) . '.' : '');
    }
    function vsAccMaskEmail(?string $e): ?string {
        if (!$e || !str_contains($e, '@')) return null;
        [$a, $d] = explode('@', $e, 2); return mb_substr($a, 0, 1) . '***@' . $d;
    }
    function vsAccMaskPhone(?string $p): ?string {
        $p = preg_replace('/\D/', '', (string)$p) ?? ''; return strlen($p) >= 4 ? '+7 *** ***-' . substr($p, -4, 2) . '-' . substr($p, -2) : null;
    }
    function vsAccMaskPid(?string $pid): ?string {
        if (!$pid) return null; $pid = (string)$pid;
        return strlen($pid) <= 8 ? '…' . substr($pid, -4) : substr($pid, 0, 4) . '…' . substr($pid, -4);
    }
    /** Inclusive Moscow calendar dates: strict YYYY-MM-DD, at most 366 days. */
    function vsAccPeriod(?string $from = null, ?string $to = null): array {
        $tz = new DateTimeZone('Europe/Moscow'); $utc = new DateTimeZone('UTC');
        $today = new DateTimeImmutable('today', $tz);
        $read = static function (?string $provided, string $key, DateTimeImmutable $fallback) use ($tz): DateTimeImmutable {
            if ($provided === null && !array_key_exists($key, $_GET)) return $fallback;
            $value = $provided ?? $_GET[$key];
            if (!is_string($value) || !preg_match('/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/D', $value)) {
                vslErr(422, 'BAD_PERIOD', 'Укажите даты в формате ГГГГ-ММ-ДД');
            }
            $year = (int)substr($value, 0, 4); $month = (int)substr($value, 5, 2); $day = (int)substr($value, 8, 2);
            if (!checkdate($month, $day, $year)) vslErr(422, 'BAD_PERIOD', 'Неверная календарная дата');
            $date = DateTimeImmutable::createFromFormat('!Y-m-d', $value, $tz);
            $errors = DateTimeImmutable::getLastErrors();
            if (!$date || ($errors !== false && ($errors['warning_count'] || $errors['error_count'])) || $date->format('Y-m-d') !== $value) {
                vslErr(422, 'BAD_PERIOD', 'Неверная календарная дата');
            }
            return $date;
        };
        $df = $read($from, 'from', $today->modify('first day of this month'));
        $dt = $read($to, 'to', $today);
        if ($dt < $df) [$df, $dt] = [$dt, $df];
        if ((int)$df->diff($dt)->days >= 366) vslErr(422, 'BAD_PERIOD', 'Период не более 366 календарных дней');
        $end = $dt->modify('+1 day');
        return ['from' => $df->format('Y-m-d'), 'to' => $dt->format('Y-m-d'),
                'a' => $df->setTimezone($utc)->format('Y-m-d H:i:s'), 'b' => $end->setTimezone($utc)->format('Y-m-d H:i:s')];
    }
    function vsAccSeg(): string { return vslGet('seg', ['all', 'private', 'business'], 'all'); }
    /** Фильтр «частные лица / бизнес» по колонке user_id. АДАПТЕР: признак бизнес-профиля на сайте (подписка «Бизнес»/проверенный бизнес). */
    function vsAccSegSql(string $userCol, string $seg): string {
        if ($seg === 'all') return '';
        $biz = 'EXISTS (SELECT 1 FROM ' . VSACC_T_USERS . " su WHERE su.id = $userCol AND su.account_type = 'business')";   // АДАПТЕР
        return $seg === 'business' ? " AND $biz" : " AND NOT $biz";
    }
    function vsAccIn(array $v): string { return implode(',', array_fill(0, count($v), '?')); }
    function vsAccRows(string $sql, array $args = []): array { $st = db()->prepare($sql); $st->execute($args); return $st->fetchAll(PDO::FETCH_ASSOC); }
    function vsAccVal(string $sql, array $args = []) { $st = db()->prepare($sql); $st->execute($args); return $st->fetchColumn(); }
    function vsAccTableExists(string $t): bool {
        static $c = [];
        return $c[$t] ??= (bool)vsAccVal('SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ?', [$t]);
    }
    function vsAccMsk($s, string $fmt = 'Y-m-d H:i'): ?string { return vslMsk($s, $fmt); }

    /* ---------------- СВОДКА (одна функция для страницы, выгрузки и cron) ---------------- */
    function vsAccSummary(array $p, string $seg): array {
        $O = VSACC_T_ORDERS; $PA = VSACC_O_PAID_AT; $paid = VSACC_PAID_ST;
        $segO = vsAccSegSql('o.user_id', $seg);
        $rows = vsAccRows("SELECT o.product_type pt, COUNT(*) n, COALESCE(SUM(o.paid_money_kop),0) money, COALESCE(SUM(o.paid_bonus_kop),0) bonus,
                COALESCE(SUM(o.price_final_kop),0) price, COALESCE(SUM(CASE WHEN o.pay_method <> 'wallet' THEN o.paid_money_kop ELSE 0 END),0) card,
                SUM(CASE WHEN o.paid_bonus_kop * 2 > o.price_final_kop THEN 1 ELSE 0 END) over50
            FROM $O o WHERE o.status IN (" . vsAccIn($paid) . ") AND o.$PA >= ? AND o.$PA < ? $segO GROUP BY o.product_type",
            array_merge($paid, [$p['a'], $p['b']]));
        $g = []; $revenue = 0; $cardOrders = 0; $bonusAll = 0; $priceAll = 0; $over50 = 0;
        foreach ($rows as $r) {
            $k = VSACC_GROUPS[$r['pt']] ?? 'other';
            $g[$k] ??= ['key' => $k, 'title' => VSACC_GROUP_TITLES[$k], 'count' => 0, 'm' => 0, 'b' => 0, 'p' => 0];
            $g[$k]['count'] += (int)$r['n']; $g[$k]['m'] += (int)$r['money']; $g[$k]['b'] += (int)$r['bonus']; $g[$k]['p'] += (int)$r['price'];
            $revenue += (int)$r['money']; $cardOrders += (int)$r['card']; $bonusAll += (int)$r['bonus']; $priceAll += (int)$r['price']; $over50 += (int)$r['over50'];
        }
        $groups = [];
        foreach (array_keys(VSACC_GROUP_TITLES) as $k) if (isset($g[$k])) {
            $x = $g[$k];
            $groups[] = ['key' => $k, 'title' => $x['title'], 'count' => $x['count'], 'money' => vsAccRub($x['m']), 'coins' => vsAccCoins($x['b']),
                         'price' => vsAccRub($x['p']), 'coins_share' => vsAccPct($x['b'], $x['p'])];
        }
        $T = VSACC_T_TOPUPS; $TA = VSACC_TOP_AT;
        $topups = (int)vsAccVal("SELECT COALESCE(SUM(t.amount_kop),0) FROM $T t WHERE t.status = 'succeeded' AND t.$TA >= ? AND t.$TA < ?" . vsAccSegSql('t.user_id', $seg), [$p['a'], $p['b']]);
        $R = VSACC_T_REC;
        $refCard = (int)vsAccVal("SELECT COALESCE(SUM(r.amount_kop),0) FROM $R r WHERE r.kind = 'refund' AND r.status <> 'failed' AND r.created_at >= ? AND r.created_at < ?" . vsAccSegSql('r.user_id', $seg), [$p['a'], $p['b']]);
        $X = VSACC_T_TX;
        $refWallet = (int)vsAccVal("SELECT COALESCE(SUM(x.amount_kop),0) FROM $X x WHERE x.kind = 'refund_to_wallet' AND x.created_at >= ? AND x.created_at < ?" . vsAccSegSql('x.user_id', $seg), [$p['a'], $p['b']]);
        [$fees, $estimated, $feesBy] = vsAccFees($p, $seg);
        $paidIn = $cardOrders + $topups;
        $adsKop = (int)($g['ads']['m'] ?? 0);
        $baseUsn = max(0, $paidIn - $refCard);

        /* ВикКойны: начислено по видам (партии, созданные в периоде и не на проверке/не отклонённые) */
        $L = VSACC_T_LOTS; $M = VSACC_T_MOVES;
        /* One row per selected lot before totals: lot_id is not unique in useful-action events.
           Duplicate events cannot multiply a lot; ambiguous or foreign-user actions stay in the generic useful category.
           Period/status/segment selection remains on lots; no mutation or per-lot application query is added. */
        $cred = []; $credN = []; $credTotal = 0;
        foreach (vsAccRows("SELECT lot.source, lot.action, COUNT(*) n, COALESCE(SUM(lot.amount_kop),0) s FROM (
                 SELECT l.id, l.source, l.amount_kop,
                        CASE WHEN COUNT(DISTINCT e.action) = 1 THEN MIN(e.action) ELSE NULL END action
                 FROM $L l LEFT JOIN vs_useful_action_events e ON e.lot_id = l.id AND e.user_id = l.user_id AND l.source = 'useful_action'
                 WHERE l.created_at >= ? AND l.created_at < ? AND l.status NOT IN ('hold','review','rejected')"
                 . vsAccSegSql('l.user_id', $seg) . ' GROUP BY l.id, l.source, l.amount_kop) lot GROUP BY lot.source, lot.action', [$p['a'], $p['b']]) as $r) {
            $k = VSACC_COIN_KINDS[$r['source']] ?? 'other';
            if ($k === 'useful' && isset(VSACC_USEFUL_KINDS[(string)$r['action']])) $k = VSACC_USEFUL_KINDS[$r['action']];
            $cred[$k] = ($cred[$k] ?? 0) + (int)$r['s']; $credN[$k] = ($credN[$k] ?? 0) + (int)$r['n']; $credTotal += (int)$r['s'];
        }
        $credited = [];   // все виды — всегда, даже нулевые: видно, что вид учтён, а не потерян
        foreach (array_keys(VSACC_COIN_TITLES) as $k) $credited[] = ['key' => $k, 'title' => VSACC_COIN_TITLES[$k], 'amount' => vsAccCoins($cred[$k] ?? 0), 'count' => $credN[$k] ?? 0];
        $mv = [];
        foreach (vsAccRows("SELECT m.kind, COALESCE(SUM(ABS(m.amount_kop)),0) s FROM $M m WHERE m.created_at >= ? AND m.created_at < ?" . vsAccSegSql('m.user_id', $seg) . ' GROUP BY m.kind', [$p['a'], $p['b']]) as $r) $mv[$r['kind']] = (int)$r['s'];
        $circ = (int)vsAccVal("SELECT COALESCE(SUM(l.remaining_kop),0) FROM $L l WHERE l.status = 'active' AND l.remaining_kop > 0 AND l.expires_at > UTC_TIMESTAMP()" . vsAccSegSql('l.user_id', $seg));
        $review = (int)vsAccVal("SELECT COALESCE(SUM(l.remaining_kop),0) FROM $L l WHERE l.status IN ('hold','review')" . vsAccSegSql('l.user_id', $seg));
        $forbidden = (int)vsAccVal("SELECT COUNT(*) FROM $O o WHERE o.status IN (" . vsAccIn($paid) . ") AND o.$PA >= ? AND o.$PA < ? AND o.paid_bonus_kop > 0
            AND (o.product_type IN (" . vsAccIn(VSACC_NO_COINS_TYPES) . ') OR o.price_rule IN (' . vsAccIn(VSACC_NO_COINS_RULES) . "))$segO",
            array_merge($paid, [$p['a'], $p['b']], VSACC_NO_COINS_TYPES, VSACC_NO_COINS_RULES));

        /* По дням (МСК = UTC+3, переходов на летнее время нет) */
        $days = [];
        foreach (vsAccRows("SELECT DATE(o.$PA + INTERVAL 3 HOUR) d, COALESCE(SUM(o.paid_money_kop),0) s FROM $O o WHERE o.status IN (" . vsAccIn($paid) . ") AND o.$PA >= ? AND o.$PA < ? $segO GROUP BY d ORDER BY d",
                 array_merge($paid, [$p['a'], $p['b']])) as $r) $days[$r['d']] = ['day' => $r['d'], 'revenue' => vsAccRub($r['s']), 'paid_in' => '0.00'];
        foreach (vsAccRows("SELECT DATE(t.$TA + INTERVAL 3 HOUR) d, COALESCE(SUM(t.amount_kop),0) s FROM $T t WHERE t.status = 'succeeded' AND t.$TA >= ? AND t.$TA < ?" . vsAccSegSql('t.user_id', $seg) . ' GROUP BY d', [$p['a'], $p['b']]) as $r) {
            $days[$r['d']] ??= ['day' => $r['d'], 'revenue' => '0.00', 'paid_in' => '0.00'];
            $days[$r['d']]['paid_in'] = vsAccRub($r['s']);
        }
        ksort($days);

        /* Пакет 43: «Фото и видео к объявлению» — строки по размеру пакета фото и по местам видео, подаренные ВикКойны, возвраты.
           Три агрегатных запроса на любой объём (без запросов в цикле). Возвраты — по чекам возврата заказов этих типов. */
        $media = ['rows' => [], 'gift' => 0, 'gift_count' => 0, 'refunds' => '0.00', 'refunds_count' => 0];
        $mTitle = ['video_plus1' => 'Видео: +1 место', 'video_plus2' => 'Видео: +2 места', 'video_plus1_more' => 'Видео: ещё +1 место'];
        foreach (vsAccRows("SELECT o.product_type pt, o.product_code pc, COUNT(*) n, COALESCE(SUM(o.paid_money_kop),0) money, COALESCE(SUM(o.paid_bonus_kop),0) bonus
                 FROM $O o WHERE o.product_type IN ('extra_photos','listing_video') AND o.status IN (" . vsAccIn($paid) . ") AND o.$PA >= ? AND o.$PA < ? $segO
                 GROUP BY o.product_type, o.product_code ORDER BY o.product_type, o.product_code", array_merge($paid, [$p['a'], $p['b']])) as $r) {
            $t = $r['pt'] === 'extra_photos' && preg_match('/^pack:(\d{1,2})$/', (string)$r['pc'], $mm) ? 'Фото: пакет ' . (int)$mm[1] : ($mTitle[$r['pc']] ?? (string)$r['pc']);
            $media['rows'][] = ['title' => $t, 'count' => (int)$r['n'], 'money' => vsAccRub($r['money']), 'coins' => vsAccCoins($r['bonus'])];
        }
        $gg = vsAccRows("SELECT COUNT(*) n, COALESCE(SUM(l.amount_kop),0) s FROM $L l WHERE l.source = 'photo_pack_bonus' AND l.created_at >= ? AND l.created_at < ?" . vsAccSegSql('l.user_id', $seg), [$p['a'], $p['b']]);
        $media['gift'] = vsAccCoins($gg[0]['s'] ?? 0); $media['gift_count'] = (int)($gg[0]['n'] ?? 0);
        $rr = vsAccRows("SELECT COUNT(*) n, COALESCE(SUM(r.amount_kop),0) s FROM $R r JOIN $O o ON o.id = r.order_id WHERE r.kind = 'refund' AND r.status <> 'failed'
                 AND o.product_type IN ('extra_photos','listing_video') AND r.created_at >= ? AND r.created_at < ?" . vsAccSegSql('r.user_id', $seg), [$p['a'], $p['b']]);   // АДАПТЕР: колонка order_id в vs_receipts (этап 0)
        $media['refunds'] = vsAccRub($rr[0]['s'] ?? 0); $media['refunds_count'] = (int)($rr[0]['n'] ?? 0);

        $alerts = ['recon' => 0, 'rules' => 0];
        foreach (vsAccRows("SELECT grp, COUNT(*) n FROM vs_acc_alerts WHERE status = 'new' GROUP BY grp") as $r) $alerts[$r['grp']] = (int)$r['n'];

        return [
            'period' => ['from' => $p['from'], 'to' => $p['to']], 'seg' => $seg,
            'money' => ['groups' => $groups, 'revenue' => vsAccRub($revenue), 'paid_in' => vsAccRub($paidIn), 'paid_in_orders' => vsAccRub($cardOrders),
                'paid_in_topups' => vsAccRub($topups), 'refunds_card' => vsAccRub($refCard), 'refunds_wallet' => vsAccRub($refWallet),
                'fees' => vsAccRub($fees), 'fees_estimated' => $estimated, 'fees_by' => $feesBy, 'fees_table_empty' => !vsAccFeeTable(), 'net' => vsAccRub($paidIn - $refCard - $fees),
                'ads' => vsAccRub($adsKop), 'fee3' => vsAccRub(intdiv($adsKop * 3 + 50, 100)), 'usn6' => vsAccRub(intdiv($baseUsn * 6 + 50, 100)),
                'usn_base' => vsAccRub($baseUsn)],
            'coins' => ['credited' => $credited, 'credited_total' => vsAccCoins($credTotal), 'review_now' => vsAccCoins($review),
                'spent' => vsAccCoins($mv['spend'] ?? 0), 'expired' => vsAccCoins($mv['expire'] ?? 0),
                'cancelled' => vsAccCoins(($mv['cancel'] ?? 0) + ($mv['reject'] ?? 0)), 'restored' => vsAccCoins($mv['restore'] ?? 0),
                'circulation' => vsAccCoins($circ), 'share_pct' => vsAccPct($bonusAll, $priceAll), 'share_limit' => 50,
                'over50_count' => $over50, 'forbidden_count' => $forbidden],
            'days' => array_values($days), 'alerts' => $alerts, 'media' => $media,   // пакет 43
            '_raw' => ['revenue' => $revenue, 'paid_in' => $paidIn, 'card' => $cardOrders, 'topups' => $topups, 'ref_card' => $refCard, 'ref_wallet' => $refWallet,
                       'fees' => $fees, 'ads' => $adsKop, 'groups' => array_map(fn($x) => $x['m'], $g), 'coins_cred' => $cred, 'moves' => $mv,
                       'bonus' => $bonusAll, 'price' => $priceAll, 'circ' => $circ],
        ];
    }
    /* ---------------- КОМИССИИ БАНКОВ: таблица из настроек (config accountant.fees, правка в «Памятке» с журналом) ---------------- */
    /** Таблица: provider → method → {pct, check_pct, fix_kop, min_kop, vat_pct}; + _meta {checked, source}. Пусто — комиссия 0 и пометка «не заполнена». */
    function vsAccFeeTable(): array { $t = tariff('accountant.fees', []); return is_array($t) ? $t : []; }
    /** Способ оплаты пополнения (ТЗ 2.4) → ключ таблицы комиссий. */
    function vsAccFeeMethod(?string $m): string {
        return ['sbp' => 'sbp', 'bank_card' => 'card', 'sberbank' => 'sberpay', 'tinkoff_bank' => 'tpay', 'yoo_money' => 'yoomoney', 'alfabank' => 'alfapay',
                'card' => 'card', 'sberpay' => 'sberpay', 'tpay' => 'tpay', 'yoomoney' => 'yoomoney', 'mirpay' => 'mirpay'][(string)$m] ?? 'card';
    }
    function vsAccProvOf(?string $pid): string { $pid = (string)$pid; return str_contains($pid, ':') ? strtolower(strstr($pid, ':', true)) : 'yookassa'; }
    /** Комиссия банка за $count платежей на общую сумму $amountKop: (сумма × (pct + check_pct) + fix × count), не меньше min × count, затем + НДС. */
    function vsAccFeeKop(int $amountKop, string $prov, string $method, int $count = 1): int {
        return vsAccFeeKopFromTable(vsAccFeeTable(), $amountKop, $prov, $method, $count);
    }
    /** Calculate from one fee-table snapshot; callers choose the payment aggregation boundary. */
    function vsAccFeeKopFromTable(array $t, int $amountKop, string $prov, string $method, int $count = 1): int {
        $r = $t[$prov][$method] ?? $t[$prov]['default'] ?? $t['default']['default'] ?? null;
        if (!is_array($r) || $amountKop <= 0) return 0;
        $f = vsAccPctOf($amountKop, (string)($r['pct'] ?? '0')) + vsAccPctOf($amountKop, (string)($r['check_pct'] ?? '0')) + (int)($r['fix_kop'] ?? 0) * $count;
        $f = max($f, (int)($r['min_kop'] ?? 0) * $count);
        return $f + vsAccPctOf($f, (string)($r['vat_pct'] ?? '0'));
    }
    /** Комиссии за период: точные — если сайт их хранит (адаптер vsAccAcquirerFeeKop), иначе — по таблице. Возвращает [итого, оценка?, разбивка]. */
    /** One sentinel row proves the existing estimate limit was exceeded; never return a truncated fee total. */
    function vsAccFeeRows(string $sql, array $args): array {
        $rows = vsAccRows($sql, $args);
        if (count($rows) > 200000) vslErr(422, 'REPORT_TOO_LARGE', 'Слишком много платежей для одного отчёта. Сократите период.');
        return $rows;
    }
    function vsAccFees(array $p, string $seg): array {
        if (function_exists('vsAccAcquirerFeeKop')) { $f = vsAccAcquirerFeeKop($p['a'], $p['b'], $seg); if ($f !== null) return [(int)$f, false, []]; }   // АДАПТЕР
        $feeTable = vsAccFeeTable();
        $O = VSACC_T_ORDERS; $PA = VSACC_O_PAID_AT; $T = VSACC_T_TOPUPS; $TA = VSACC_TOP_AT;
        $mo = VSACC_O_METHOD !== '' ? 'o.' . VSACC_O_METHOD : "'card'";
        $g = [];
        foreach (vsAccFeeRows("SELECT o.yk_payment_id pid, $mo m, o.paid_money_kop s FROM $O o WHERE o.pay_method <> 'wallet' AND o.paid_money_kop > 0 AND o.status IN (" . vsAccIn(VSACC_PAID_ST)
                 . ") AND o.$PA >= ? AND o.$PA < ?" . vsAccSegSql('o.user_id', $seg) . ' LIMIT 200001', array_merge(VSACC_PAID_ST, [$p['a'], $p['b']])) as $r) {
            $pr = vsAccProvOf($r['pid']); $me = vsAccFeeMethod($r['m']); $k = $pr . '|' . $me;
            $g[$k][0] = ($g[$k][0] ?? 0) + (int)$r['s']; $g[$k][1] = ($g[$k][1] ?? 0) + 1;
            // Apply rounding, the minimum and VAT to each payment before aggregation.
            $g[$k][2] = ($g[$k][2] ?? 0) + vsAccFeeKopFromTable($feeTable, (int)$r['s'], $pr, $me);
        }
        foreach (vsAccFeeRows("SELECT t.yk_payment_id pid, t.method m, t.amount_kop s FROM $T t WHERE t.status = 'succeeded' AND t.$TA >= ? AND t.$TA < ?" . vsAccSegSql('t.user_id', $seg) . ' LIMIT 200001', [$p['a'], $p['b']]) as $r) {
            $pr = vsAccProvOf($r['pid']); $me = vsAccFeeMethod($r['m']); $k = $pr . '|' . $me;
            $g[$k][0] = ($g[$k][0] ?? 0) + (int)$r['s']; $g[$k][1] = ($g[$k][1] ?? 0) + 1;
            // Apply rounding, the minimum and VAT to each payment before aggregation.
            $g[$k][2] = ($g[$k][2] ?? 0) + vsAccFeeKopFromTable($feeTable, (int)$r['s'], $pr, $me);
        }
        $fee = 0; $by = [];
        foreach ($g as $k => [$s, $n, $f]) {
            [$pr, $me] = explode('|', $k);
            $fee += $f;
            $by[] = ['provider' => $pr, 'method' => $me, 'count' => $n, 'amount' => vsAccRub($s), 'fee' => vsAccRub($f), 'net' => vsAccRub($s - $f)];
        }
        return [$fee, true, $by];
    }

    /* ---------------- ВЫПИСКА клиента ---------------- */
    function vsAccUser(int $uid): ?array {
        $st = db()->prepare('SELECT id, name, email, phone, created_at FROM ' . VSACC_T_USERS . ' WHERE id = ?');   // АДАПТЕР: колонки
        $st->execute([$uid]); $u = $st->fetch(PDO::FETCH_ASSOC);
        if (!$u) return null;
        $biz = (bool)vsAccVal('SELECT 1 FROM ' . VSACC_T_USERS . " su WHERE su.id = ? AND su.account_type = 'business'", [$uid]);   // АДАПТЕР (как vsAccSegSql)
        return ['id' => (int)$u['id'], 'name' => vsAccMaskName($u['name']), 'contact' => vsAccMaskEmail($u['email']) ?? vsAccMaskPhone($u['phone']) ?? '—',
                'seg' => $biz ? 'business' : 'private', 'registered' => vsAccMsk($u['created_at'], 'Y-m-d'),
                '_full' => ['name' => (string)$u['name'], 'email' => (string)$u['email'], 'phone' => (string)$u['phone']]];
    }
    function vsAccCoinsAt(int $uid, string $utc): int {
        $s = 0;
        foreach (vsAccRows('SELECT kind, COALESCE(SUM(ABS(amount_kop)),0) s FROM ' . VSACC_T_MOVES . ' WHERE user_id = ? AND created_at < ? GROUP BY kind', [$uid, $utc]) as $r)
            $s += (VSACC_COIN_SIGN[$r['kind']] ?? 0) * (int)$r['s'];
        return $s;
    }
    function vsAccWalletAt(int $uid, string $utc): int {
        return (int)(vsAccVal('SELECT x.balance_after FROM ' . VSACC_T_TX . ' x JOIN ' . VSACC_T_ACC . " a ON a.id = x.account_id AND a.user_id = x.user_id AND a.type = 'main'
            WHERE x.user_id = ? AND x.created_at < ? ORDER BY x.created_at DESC, x.id DESC LIMIT 1", [$uid, $utc]) ?: 0);
    }
    function vsAccStatement(int $uid, array $p): array {
        $u = vsAccUser($uid);
        if (!$u) throw new VslFail(404, 'NOT_FOUND', [], 'Клиент не найден');
        // Одна дополнительная строка отличает полный набор от скрытого усечения.
        // При переполнении любая форма выписки (экран/CSV/XLSX/PDF) получает явный отказ.
        $read = static function (string $sql, array $args): array {
            $rows = vsAccRows($sql . ' LIMIT 5001', $args);
            if (count($rows) > 5000) vslErr(422, 'REPORT_TOO_LARGE', 'В выписке слишком много операций. Выберите меньший период.');
            return $rows;
        };
        $ops = [];
        $WK = ['topup' => 'Пополнение Кошелька', 'charge' => 'Оплата услуги из Кошелька', 'refund_to_wallet' => 'Возврат в Кошелёк', 'refund_out' => 'Возврат остатка на карту',
               'chargeback' => 'Опротестование платежа', 'ppr_daily' => 'Оплата за результат', 'adjust' => 'Исправление'];
        foreach ($read('SELECT x.id, x.kind, x.amount_kop, x.balance_after, x.order_id, x.receipt_id, x.created_at FROM ' . VSACC_T_TX . ' x
                 WHERE x.user_id = ? AND x.created_at >= ? AND x.created_at < ? ORDER BY x.created_at, x.id', [$uid, $p['a'], $p['b']]) as $r)
            $ops[] = ['at' => vsAccMsk($r['created_at']), 'src' => in_array($r['kind'], ['refund_to_wallet', 'refund_out', 'chargeback'], true) ? 'refund' : 'wallet', 'kind' => $r['kind'],
                      'title' => $WK[$r['kind']] ?? 'Операция Кошелька', 'money' => vsAccRub($r['amount_kop']), 'coins' => null, 'status' => 'done',
                      'balance' => vsAccRub($r['balance_after']), 'order_id' => $r['order_id'] !== null ? (int)$r['order_id'] : null, 'receipt_id' => $r['receipt_id'] !== null ? (int)$r['receipt_id'] : null, '_t' => $r['created_at']];
        $PA = VSACC_O_PAID_AT;
        foreach ($read("SELECT o.id, o.product_type, o.status, o.price_final_kop, o.paid_money_kop, o.paid_bonus_kop, o.pay_method, o.refunded_money_kop, o.refunded_bonus_kop,
                 o.created_at, o.$PA pa, o.yk_payment_id pid" . (VSACC_O_METHOD !== '' ? ', o.' . VSACC_O_METHOD . ' pm' : '') . " FROM " . VSACC_T_ORDERS . " o WHERE o.user_id = ? AND COALESCE(o.$PA, o.created_at) >= ? AND COALESCE(o.$PA, o.created_at) < ? ORDER BY o.id",
                 [$uid, $p['a'], $p['b']]) as $r) {
            $t = $r['pa'] ?? $r['created_at'];
            $cardKop = $r['pay_method'] !== 'wallet' ? (int)$r['paid_money_kop'] : 0;
            $fee = $cardKop > 0 ? vsAccFeeKop($cardKop, vsAccProvOf($r['pid']), vsAccFeeMethod($r['pm'] ?? 'card')) : 0;
            $ops[] = ['at' => vsAccMsk($t), 'src' => 'order', 'kind' => (string)$r['product_type'], 'title' => 'Заказ № ' . $r['id'] . ' — ' . (VSACC_GROUP_TITLES[VSACC_GROUPS[$r['product_type']] ?? 'other']),
                      'money' => $r['pay_method'] !== 'wallet' && (int)$r['paid_money_kop'] > 0 ? vsAccRub(-(int)$r['paid_money_kop']) : null,
                      'coins' => (int)$r['paid_bonus_kop'] > 0 ? -vsAccCoins($r['paid_bonus_kop']) : null, 'status' => (string)$r['status'],
                      'price' => vsAccRub($r['price_final_kop']), 'pay_method' => $r['pay_method'], 'refunded' => vsAccRub($r['refunded_money_kop']), 'fee' => $fee ? vsAccRub($fee) : null, 'net' => $cardKop ? vsAccRub($cardKop - $fee) : null,
                      'order_id' => (int)$r['id'], 'receipt_id' => null, '_t' => $t];
        }
        foreach ($read('SELECT t.id, t.amount_kop, t.method, t.status, t.yk_payment_id pid, t.' . VSACC_TOP_AT . ' at FROM ' . VSACC_T_TOPUPS . ' t WHERE t.user_id = ? AND t.' . VSACC_TOP_AT . ' >= ? AND t.' . VSACC_TOP_AT . ' < ? ORDER BY t.id',
                 [$uid, $p['a'], $p['b']]) as $r) {
            $fee = $r['status'] === 'succeeded' ? vsAccFeeKop((int)$r['amount_kop'], vsAccProvOf($r['pid']), vsAccFeeMethod($r['method'])) : 0;
            $ops[] = ['fee' => $fee ? vsAccRub($fee) : null, 'net' => $fee ? vsAccRub((int)$r['amount_kop'] - $fee) : null, 'at' => vsAccMsk($r['at']), 'src' => 'payment', 'kind' => 'topup', 'title' => 'Платёж за пополнение (' . (string)$r['method'] . ')', 'money' => vsAccRub($r['amount_kop']),
                      'coins' => null, 'status' => (string)$r['status'], 'order_id' => null, 'receipt_id' => null, '_t' => $r['at']];
        }
        $MK = ['credit' => 'Начислены ВикКойны', 'release' => 'ВикКойны прошли проверку', 'spend' => 'Оплата ВикКойнами', 'restore' => 'ВикКойны вернулись', 'expire' => 'ВикКойны сгорели',
               'cancel' => 'ВикКойны отменены', 'reject' => 'Начисление отклонено'];
        foreach ($read('SELECT m.id, m.kind, m.amount_kop, m.order_id, m.created_at, l.source FROM ' . VSACC_T_MOVES . ' m JOIN ' . VSACC_T_LOTS . ' l ON l.id = m.lot_id AND l.user_id = m.user_id
                 WHERE m.user_id = ? AND m.created_at >= ? AND m.created_at < ? ORDER BY m.created_at, m.id', [$uid, $p['a'], $p['b']]) as $r) {
            $sg = VSACC_COIN_SIGN[$r['kind']] ?? 0;
            $ops[] = ['at' => vsAccMsk($r['created_at']), 'src' => 'coins', 'kind' => $r['kind'], 'title' => ($MK[$r['kind']] ?? 'ВикКойны') . ' — ' . (VSACC_COIN_TITLES[VSACC_COIN_KINDS[$r['source']] ?? 'other']),
                      'money' => null, 'coins' => $sg === 0 ? 0 : $sg * vsAccCoins(abs((int)$r['amount_kop'])), 'status' => 'done',
                      'order_id' => $r['order_id'] !== null ? (int)$r['order_id'] : null, 'receipt_id' => null, '_t' => $r['created_at']];
        }
        $RK = ['advance' => 'Чек: аванс (пополнение)', 'prepayment_offset' => 'Чек: зачёт аванса', 'full_payment' => 'Чек: оплата услуги', 'refund' => 'Чек возврата'];
        foreach ($read('SELECT r.id, r.kind, r.amount_kop, r.status, r.order_id, r.created_at FROM ' . VSACC_T_REC . ' r WHERE r.user_id = ? AND r.created_at >= ? AND r.created_at < ? ORDER BY r.id',
                 [$uid, $p['a'], $p['b']]) as $r)
            $ops[] = ['at' => vsAccMsk($r['created_at']), 'src' => 'receipt', 'kind' => $r['kind'], 'title' => ($RK[$r['kind']] ?? 'Чек') . ' № ' . $r['id'], 'money' => null, 'coins' => null,
                      'amount_info' => vsAccRub($r['amount_kop']), 'status' => (string)$r['status'], 'order_id' => $r['order_id'] !== null ? (int)$r['order_id'] : null, 'receipt_id' => (int)$r['id'], '_t' => $r['created_at']];
        usort($ops, fn($a, $b) => strcmp((string)$a['_t'], (string)$b['_t']));
        /* Итоги: «оплачено картой» = успешные пополнения + оплаты услуг картой; «возвращено» = чеки возврата; ВикКойны — приход/расход */
        $tot = ['paid' => 0, 'refunded' => 0, 'coins_in' => 0, 'coins_out' => 0];
        $kopOf = fn(?string $rub): int => $rub === null ? 0 : (int)str_replace('.', '', ltrim($rub, '-'));
        foreach ($ops as &$o) {
            if ($o['src'] === 'payment' && $o['status'] === 'succeeded') $tot['paid'] += $kopOf($o['money']);
            if ($o['src'] === 'order' && $o['money'] !== null && in_array($o['status'], VSACC_PAID_ST, true)) $tot['paid'] += $kopOf($o['money']);
            if ($o['src'] === 'receipt' && $o['kind'] === 'refund' && $o['status'] === 'succeeded') $tot['refunded'] += $kopOf($o['amount_info'] ?? null);
            // Скидка ВикКойнами в строке заказа — справочная: оборот берём только из журнала движений.
            if ($o['src'] === 'coins') {
                if ((int)$o['coins'] > 0) $tot['coins_in'] += (int)$o['coins'];
                if ((int)$o['coins'] < 0) $tot['coins_out'] += -(int)$o['coins'];
            }
            unset($o['_t']);
        }
        unset($o);
        $coinsNowCalc = vsAccCoinsAt($uid, gmdate('Y-m-d H:i:s', time() + 1));
        $coinsNow = function_exists('bonusBalanceKop') ? (int)bonusBalanceKop($uid) : null;
        return [
            'user' => array_diff_key($u, ['_full' => 1]), 'period' => ['from' => $p['from'], 'to' => $p['to']],
            'opening' => ['wallet' => vsAccRub(vsAccWalletAt($uid, $p['a'])), 'coins' => vsAccCoins(vsAccCoinsAt($uid, $p['a']))],
            'closing' => ['wallet' => vsAccRub(vsAccWalletAt($uid, $p['b'])), 'coins' => vsAccCoins(vsAccCoinsAt($uid, $p['b']))],
            'check' => ['coins_now' => $coinsNow !== null ? vsAccCoins($coinsNow) : null, 'coins_calc' => vsAccCoins($coinsNowCalc),
                        'ok' => $coinsNow === null || vsAccCoins($coinsNow) === vsAccCoins($coinsNowCalc)],
            'ops' => $ops, 'totals' => ['paid' => vsAccRub($tot['paid']), 'refunded' => vsAccRub($tot['refunded']), 'coins_in' => $tot['coins_in'], 'coins_out' => $tot['coins_out']],
        ];
    }

    /* ---------------- СИГНАЛЫ: сверка и контроль правил (только чтение учёта; пишем лишь в vs_acc_alerts) ---------------- */
    function vsAccRuleSql(): array {
        $O = VSACC_T_ORDERS; $PA = VSACC_O_PAID_AT; $R = VSACC_T_REC; $Y = VSACC_T_YK; $T = VSACC_T_TOPUPS; $TA = VSACC_TOP_AT; $L = VSACC_T_LOTS;
        $paid = "o.status IN ('" . implode("','", VSACC_PAID_ST) . "')";                       // константы пакета, не ввод
        $win = '(UTC_TIMESTAMP() - INTERVAL ' . max(1, min(400, (int)tariff('accountant.scan_days', 35))) . ' DAY)';
        $topMax = max(1, (int)tariff('accountant.topup_alert_over_rub', 50000)) * 100;
        $bigCoins = max(1, (int)tariff('accountant.big_credit_coins', 1000)) * 100;
        $refCap = max(1, (int)tariff('bonuses.referral.monthly_cap', 10));
        $noCoins = "'" . implode("','", VSACC_NO_COINS_TYPES) . "'"; $noRules = "'" . implode("','", VSACC_NO_COINS_RULES) . "'";
        return [
            'recon_bank_no_order' => ['recon', 'high', "SELECT NULL uid, NULL oid, NULL tid, NULL rid, e.object_id pref, NULL amt, e.result res, e.event ev
                FROM $Y e WHERE e.event = 'payment.succeeded' AND e.created_at >= $win AND (e.result IN ('unknown','amount_mismatch','refund_late') OR (e.processed_at IS NULL AND e.created_at < UTC_TIMESTAMP() - INTERVAL 15 MINUTE))"],
            'recon_order_no_bank' => ['recon', 'high', "SELECT o.user_id uid, o.id oid, NULL tid, NULL rid, o.yk_payment_id pref, o.paid_money_kop amt FROM $O o
                WHERE $paid AND o.pay_method <> 'wallet' AND o.paid_money_kop > 0 AND o.$PA >= $win
                AND NOT EXISTS (SELECT 1 FROM $Y e WHERE e.object_id = o.yk_payment_id AND e.event = 'payment.succeeded')"],
            'recon_no_receipt' => ['recon', 'high', "SELECT o.user_id uid, o.id oid, NULL tid, NULL rid, o.yk_payment_id pref, o.paid_money_kop amt FROM $O o
                WHERE $paid AND o.paid_money_kop > 0 AND o.$PA >= $win AND o.$PA < UTC_TIMESTAMP() - INTERVAL 1 HOUR
                AND NOT EXISTS (SELECT 1 FROM $R r WHERE r.order_id = o.id AND r.kind <> 'refund' AND r.status <> 'failed')"],
            'recon_receipt_failed' => ['recon', 'warn', "SELECT r.user_id uid, r.order_id oid, r.topup_id tid, r.id rid, NULL pref, r.amount_kop amt, r.status st FROM $R r
                WHERE r.created_at >= $win AND (r.status = 'failed' OR (r.status = 'pending' AND r.created_at < UTC_TIMESTAMP() - INTERVAL 1 HOUR))"],
            'recon_receipt_amount' => ['recon', 'warn', "SELECT o.user_id uid, o.id oid, NULL tid, r.id rid, o.yk_payment_id pref, o.paid_money_kop amt, r.amount_kop receipt_kop FROM $O o
                JOIN $R r ON r.order_id = o.id AND r.kind IN ('full_payment','prepayment_offset') AND r.status = 'succeeded'
                WHERE $paid AND o.$PA >= $win AND r.amount_kop <> o.paid_money_kop"],
            'recon_topup_no_receipt' => ['recon', 'warn', "SELECT t.user_id uid, NULL oid, t.id tid, NULL rid, t.yk_payment_id pref, t.amount_kop amt FROM $T t
                WHERE t.status = 'succeeded' AND t.$TA >= $win AND t.$TA < UTC_TIMESTAMP() - INTERVAL 1 HOUR
                AND NOT EXISTS (SELECT 1 FROM $R r WHERE r.topup_id = t.id AND r.kind = 'advance' AND r.status <> 'failed')"],
            'recon_refund_no_receipt' => ['recon', 'warn', "SELECT o.user_id uid, o.id oid, NULL tid, NULL rid, o.yk_payment_id pref, o.refunded_money_kop amt FROM $O o
                WHERE o.pay_method <> 'wallet' AND o.refunded_money_kop > 0 AND o.$PA >= $win
                AND o.refunded_money_kop > (SELECT COALESCE(SUM(r.amount_kop),0) FROM $R r WHERE r.order_id = o.id AND r.kind = 'refund' AND r.status <> 'failed')"],
            'recon_wallet_mismatch' => ['recon', 'high', 'SELECT a.user_id uid, NULL oid, NULL tid, NULL rid, NULL pref, a.' . VSACC_ACC_BAL . ' amt,
                (SELECT x.balance_after FROM ' . VSACC_T_TX . ' x WHERE x.account_id = a.id ORDER BY x.created_at DESC, x.id DESC LIMIT 1) last_tx FROM ' . VSACC_T_ACC . ' a
                HAVING last_tx IS NOT NULL AND last_tx <> amt'],
            'rule_coins_over_50' => ['rules', 'high', "SELECT o.user_id uid, o.id oid, NULL tid, NULL rid, NULL pref, o.paid_bonus_kop amt, o.price_final_kop price_kop, o.product_type pt FROM $O o
                WHERE $paid AND o.$PA >= $win AND o.paid_bonus_kop * 2 > o.price_final_kop"],
            'rule_coins_forbidden' => ['rules', 'high', "SELECT o.user_id uid, o.id oid, NULL tid, NULL rid, NULL pref, o.paid_bonus_kop amt, o.product_type pt, o.price_rule pr FROM $O o
                WHERE $paid AND o.$PA >= $win AND o.paid_bonus_kop > 0 AND (o.product_type IN ($noCoins) OR o.price_rule IN ($noRules))"],
            'rule_dup_payment' => ['rules', 'warn', "SELECT o.user_id uid, o2.id oid, NULL tid, NULL rid, o2.yk_payment_id pref, o2.paid_money_kop amt, o.id first_order FROM $O o
                JOIN $O o2 ON o2.user_id = o.user_id AND o2.id > o.id AND o2.product_type = o.product_type AND o2.product_code <=> o.product_code AND o2.listing_id <=> o.listing_id
                 AND o2.$PA BETWEEN o.$PA AND o.$PA + INTERVAL 10 MINUTE AND o2.status IN ('" . implode("','", VSACC_PAID_ST) . "')
                WHERE $paid AND o.$PA >= $win
                UNION ALL
                SELECT t.user_id, NULL, t2.id, NULL, t2.yk_payment_id, t2.amount_kop, t.id FROM $T t JOIN $T t2 ON t2.user_id = t.user_id AND t2.id > t.id AND t2.amount_kop = t.amount_kop
                 AND t2.status = 'succeeded' AND t2.$TA BETWEEN t.$TA AND t.$TA + INTERVAL 2 MINUTE WHERE t.status = 'succeeded' AND t.$TA >= $win"],
            'rule_topup_over' => ['rules', 'warn', "SELECT t.user_id uid, NULL oid, t.id tid, NULL rid, t.yk_payment_id pref, t.amount_kop amt FROM $T t
                WHERE t.status = 'succeeded' AND t.$TA >= $win AND t.amount_kop > $topMax"],
            'rule_ref_carousel' => ['rules', 'high', 'SELECT r1.inviter_id uid, NULL oid, NULL tid, NULL rid, NULL pref, NULL amt, r1.invitee_id other_user FROM ' . VSACC_T_REF . ' r1
                JOIN ' . VSACC_T_REF . " r2 ON r2.inviter_id = r1.invitee_id AND r2.invitee_id = r1.inviter_id WHERE r1.inviter_id < r1.invitee_id
                UNION ALL
                SELECT l.user_id, NULL, NULL, NULL, NULL, SUM(l.amount_kop), DATE_FORMAT(l.created_at + INTERVAL 3 HOUR, '%Y-%m') FROM $L l
                WHERE l.source = 'referral_inviter' AND l.created_at >= $win GROUP BY l.user_id, DATE_FORMAT(l.created_at + INTERVAL 3 HOUR, '%Y-%m') HAVING COUNT(*) > $refCap"],
            'rule_negative' => ['rules', 'high', 'SELECT a.user_id uid, NULL oid, NULL tid, NULL rid, NULL pref, a.' . VSACC_ACC_BAL . ' amt, NULL lot FROM ' . VSACC_T_ACC . ' a WHERE a.' . VSACC_ACC_BAL . " < 0
                UNION ALL
                SELECT l.user_id, NULL, NULL, NULL, NULL, l.remaining_kop, l.id FROM $L l WHERE l.remaining_kop < 0 OR l.remaining_kop > l.amount_kop"],
            'rule_manual_bypass' => ['rules', 'high', "SELECT l.user_id uid, NULL oid, NULL tid, NULL rid, NULL pref, l.amount_kop amt, l.id lot FROM $L l
                WHERE l.source IN ('admin','compensation') AND l.created_at >= $win AND NOT EXISTS (SELECT 1 FROM vs_acc_coin_requests q WHERE q.lot_id = l.id)"],
            'rule_big_credit' => ['rules', 'info', "SELECT l.user_id uid, NULL oid, NULL tid, NULL rid, NULL pref, l.amount_kop amt, l.id lot, l.source src FROM $L l
                WHERE l.created_at >= $win AND l.source <> 'topup' AND l.amount_kop > $bigCoins"],
            /* новый источник начислений, которого нет в VSACC_COIN_KINDS (в отчёте он ушёл бы в «Прочее») — показать, чтобы дописали строку.
               Список — из константы кода (не из ввода), значения экранирует vsAccIn → безопасные плейсхолдеры с привязкой ниже. */
            'rule_coins_unknown_src' => ['rules', 'info', "SELECT l.user_id uid, NULL oid, NULL tid, NULL rid, NULL pref, l.amount_kop amt, l.id lot, l.source src FROM $L l
                WHERE l.created_at >= $win AND l.source NOT IN ('" . implode("','", array_map(fn($x) => preg_replace('/[^a-z0-9_]/', '', $x), array_keys(VSACC_COIN_KINDS))) . "')"],
        ];
    }
    /** Пройти правила группы и записать новые сигналы. Повтор того же события не создаёт дубль (UNIQUE fingerprint). */
    function vsAccScan(string $grp): int {
        $ins = db()->prepare('INSERT IGNORE INTO vs_acc_alerts (grp, rule, severity, user_id, order_id, topup_id, receipt_id, payment_ref, amount_kop, details, fingerprint, found_at)
                              VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())');
        $added = 0;
        foreach (vsAccRuleSql() as $rule => [$g, $sev, $sql]) {
            if ($g !== $grp) continue;
            if ($rule === 'rule_ref_carousel' && !vsAccTableExists(VSACC_T_REF)) continue;
            try { $rows = vsAccRows($sql . ' LIMIT 2000'); }
            catch (Throwable $e) { error_log('vsacc scan ' . $rule . ': ' . get_class($e) . ' ' . $e->getCode()); continue; }   // неверная колонка — смотрим этап 0
            foreach ($rows as $r) {
                $det = array_diff_key($r, array_flip(['uid', 'oid', 'tid', 'rid', 'pref', 'amt']));
                foreach ($det as $k => $v) if (is_string($v) && preg_match('/_kop$/', $k)) $det[$k] = vsAccRub($v);
                $fp = hash('sha256', $rule . '|' . json_encode([$r['uid'], $r['oid'], $r['tid'], $r['rid'], $r['pref'], $r['amt'], $det['lot'] ?? null, $det['other_user'] ?? null, $det['first_order'] ?? null]));
                $ins->execute([$g, $rule, $sev, $r['uid'] !== null ? (int)$r['uid'] : null, $r['oid'] !== null ? (int)$r['oid'] : null, $r['tid'] !== null ? (int)$r['tid'] : null,
                               $r['rid'] !== null ? (int)$r['rid'] : null, $r['pref'] !== null ? mb_substr((string)$r['pref'], 0, 64) : null,
                               $r['amt'] !== null ? (int)$r['amt'] : null, json_encode($det, JSON_UNESCAPED_UNICODE), $fp]);
                $added += $ins->rowCount();
            }
        }
        return $added;
    }

    /* ---------------- «денежные» действия — ТОЛЬКО вызовы функций ТЗ ---------------- */
    /** Возврат денег по заказу. Только функция возврата ТЗ (3.4.8 + 3.1.8: ВикКойны вернутся в партии сами). АДАПТЕР: имя функции. */
    function vsAccRefund(int $orderId, int $amountKop, string $reason): array {
        if (function_exists('orderRefund')) return (array)orderRefund($orderId, $amountKop, 'accountant:' . $reason);          // АДАПТЕР
        if (function_exists('orderRefundFull')) return (array)orderRefundFull($orderId, 'accountant:' . $reason);              // АДАПТЕР (пакет 22)
        throw new VslFail(501, 'NO_REFUND_FN', [], 'Функция возврата ТЗ не найдена — см. PROTOCOL этап 0, стоп-вопрос');
    }
    /** Ручное начисление ВикКойнов — только bonusCredit() ТЗ. idem_key не даёт начислить дважды. */
    function vsAccBonusCredit(array $q): int {
        if (!function_exists('bonusCredit')) throw new VslFail(501, 'NO_BONUS_FN', [], 'bonusCredit() не найдена');
        $src = $q['reason_code'] === 'compensation' || $q['reason_code'] === 'error_fix' ? 'compensation' : 'admin';
        $lot = bonusCredit((int)$q['user_id'], $src, intdiv((int)$q['amount_kop'], 100) * 100, (int)$q['ttl_days'], 'acc_manual:' . (int)$q['id'], 'acc:' . (int)$q['id']);
        return is_numeric($lot) ? (int)$lot : (int)(is_array($lot) ? ($lot['lot_id'] ?? $lot['id'] ?? 0) : 0);
    }

    /* ---------------- ВЫГРУЗКИ: CSV / XLSX / PDF ---------------- */
    /** Защита от формул в Excel: ' перед = + - @ TAB CR (OWASP CSV Injection). Числа — числами. */
    function vsAccCell($v): string {
        $s = (string)$v;
        if ($s !== '' && preg_match('/^-?\d+(?:\.\d+)?$/', $s)) return $s;
        $s = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F]/', '', $s) ?? '';
        return ($s !== '' && in_array($s[0], ['=', '+', '-', '@', "\t", "\r"], true)) ? "'" . $s : $s;
    }
    function vsAccFileName(string $base, string $ext): string { return preg_replace('/[^A-Za-z0-9_\-]/', '_', $base) . '.' . $ext; }
    function vsAccDownloadHeaders(string $name, string $type): void {
        header_remove('Content-Type');
        header('Content-Type: ' . $type);
        header('Content-Disposition: attachment; filename="' . $name . '"');
        header('X-Content-Type-Options: nosniff');
        header('Cache-Control: no-store');
    }
    function vsAccSendCsv(string $base, array $head, array $rows): void {
        vsAccDownloadHeaders(vsAccFileName($base, 'csv'), 'text/csv; charset=utf-8');
        $f = fopen('php://output', 'w'); fwrite($f, "\xEF\xBB\xBF");
        fputcsv($f, array_map('vsAccCell', $head), ';');
        foreach ($rows as $r) fputcsv($f, array_map('vsAccCell', $r), ';');
        fclose($f); exit;
    }
    /** XLSX: OpenSpout (если подключён на сайте) → свой мини-писатель на ZipArchive → CSV. Все строки — inlineStr (формулы не исполняются). */
    function vsAccSendXlsx(string $base, string $sheet, array $head, array $rows): void {
        if (class_exists('OpenSpout\\Writer\\XLSX\\Writer')) {
            vsAccDownloadHeaders(vsAccFileName($base, 'xlsx'), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
            $w = new \OpenSpout\Writer\XLSX\Writer(); $w->openToFile('php://output');
            $w->addRow(\OpenSpout\Common\Entity\Row::fromValues(array_map('vsAccCell', $head)));
            foreach ($rows as $r) $w->addRow(\OpenSpout\Common\Entity\Row::fromValues(array_map(fn($v) => is_int($v) ? $v : vsAccCell($v), $r)));
            $w->close(); exit;
        }
        if (!class_exists('ZipArchive')) vsAccSendCsv($base, $head, $rows);
        $x = fn($s) => htmlspecialchars((string)$s, ENT_XML1 | ENT_QUOTES, 'UTF-8');
        $col = function (int $i): string { $s = ''; for ($i++; $i > 0; $i = intdiv($i - 1, 26)) $s = chr(65 + ($i - 1) % 26) . $s; return $s; };
        $xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>';
        foreach (array_merge([$head], $rows) as $ri => $r) {
            $xml .= '<row r="' . ($ri + 1) . '">';
            foreach (array_values($r) as $ci => $v) {
                $ref = $col($ci) . ($ri + 1);
                if ($ri > 0 && (is_int($v) || (is_string($v) && preg_match('/^-?\d{1,15}(?:\.\d{1,2})?$/', $v)))) $xml .= '<c r="' . $ref . '"><v>' . $v . '</v></c>';
                else $xml .= '<c r="' . $ref . '" t="inlineStr"' . ($ri === 0 ? ' s="1"' : '') . '><is><t xml:space="preserve">' . $x(vsAccCell($v)) . '</t></is></c>';
            }
            $xml .= '</row>';
        }
        $xml .= '</sheetData></worksheet>';
        $tmp = tempnam(sys_get_temp_dir(), 'vsx');
        $z = new ZipArchive(); $z->open($tmp, ZipArchive::OVERWRITE);
        $z->addFromString('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>');
        $z->addFromString('_rels/.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>');
        $z->addFromString('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="' . $x(mb_substr($sheet, 0, 31)) . '" sheetId="1" r:id="rId1"/></sheets></workbook>');
        $z->addFromString('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>');
        $z->addFromString('xl/styles.xml', '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="1"><fill><patternFill patternType="none"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>');
        $z->addFromString('xl/worksheets/sheet1.xml', $xml);
        $z->close();
        vsAccDownloadHeaders(vsAccFileName($base, 'xlsx'), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
        header('Content-Length: ' . filesize($tmp));
        readfile($tmp); @unlink($tmp); exit;
    }
    /** PDF: Dompdf или mPDF, если они есть на сайте; иначе — страница для печати («Печать → Сохранить как PDF»). */
    function vsAccPdfBinary(string $html): ?string {
        try {
            if (class_exists('Dompdf\\Dompdf')) { $d = new \Dompdf\Dompdf(['isRemoteEnabled' => false]); $d->loadHtml($html, 'UTF-8'); $d->setPaper('A4'); $d->render(); return $d->output(); }
            if (class_exists('Mpdf\\Mpdf')) { $m = new \Mpdf\Mpdf(['tempDir' => sys_get_temp_dir()]); $m->WriteHTML($html); return $m->Output('', 'S'); }
        } catch (Throwable $e) { error_log('vsacc pdf: ' . get_class($e)); }
        return null;
    }
    function vsAccSendPdf(string $base, string $html): void {
        $pdf = vsAccPdfBinary($html);
        if ($pdf !== null) { vsAccDownloadHeaders(vsAccFileName($base, 'pdf'), 'application/pdf'); echo $pdf; exit; }
        header_remove('Content-Type'); header('Content-Type: text/html; charset=utf-8'); header('Cache-Control: no-store');
        header("Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; img-src data:");
        echo $html; exit;
    }
    function vsAccH($v): string { return htmlspecialchars((string)$v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8'); }
    /** HTML документа для печати/PDF (без внешних файлов и скриптов). */
    function vsAccDoc(string $title, string $sub, array $head, array $rows, array $foot = []): string {
        $h = '<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>' . vsAccH($title) . '</title><style>'
           . '@page{size:A4;margin:12mm}body{font:10pt/1.4 "DejaVu Sans",Arial,sans-serif;color:#1b1c33}h1{font-size:15pt;margin:0 0 2pt}'
           . '.s{color:#555;margin:0 0 10pt}table{width:100%;border-collapse:collapse}th,td{border:1px solid #ccd;padding:3pt 5pt;text-align:left;vertical-align:top}'
           . 'th{background:#eceefa}td.n{text-align:right;white-space:nowrap}.f{margin-top:10pt;color:#555;font-size:8.5pt}.p{display:block;margin:0 0 8pt;color:#5047c9}@media print{.p{display:none}}</style></head><body>'
           . '<span class="p">Чтобы сохранить в PDF: Печать (Ctrl+P) → «Сохранить как PDF».</span>'
           . '<h1>' . vsAccH($title) . '</h1><p class="s">' . vsAccH($sub) . '</p><table><thead><tr>';
        foreach ($head as $c) $h .= '<th>' . vsAccH($c) . '</th>';
        $h .= '</tr></thead><tbody>';
        foreach ($rows as $r) { $h .= '<tr>'; foreach ($r as $v) $h .= '<td' . (is_string($v) && preg_match('/^-?[\d ]+(?:[.,]\d{2})?$/u', $v) ? ' class="n"' : '') . '>' . vsAccH($v) . '</td>'; $h .= '</tr>'; }
        $h .= '</tbody></table>';
        foreach ($foot as $f) $h .= '<p class="f">' . vsAccH($f) . '</p>';
        return $h . '</body></html>';
    }
    function vsAccStatementRows(array $s): array {
        $rows = [];
        foreach ($s['ops'] as $o) $rows[] = [(string)$o['at'], (string)$o['title'], $o['money'] ?? '', $o['coins'] !== null ? (string)$o['coins'] : '', (string)$o['status'],
                                            $o['order_id'] ? (string)$o['order_id'] : '', $o['receipt_id'] ? (string)$o['receipt_id'] : ''];
        return $rows;
    }
    if (!defined('VSACC_ST_HEAD')) define('VSACC_ST_HEAD', ['Дата и время (МСК)', 'Операция', 'Деньги, ₽', 'ВикКойны', 'Статус', 'Заказ №', 'Чек №']);   // const внутри if недопустим в PHP — define (сверка 16.10)
    function vsAccStatementHtml(array $s): string {
        $u = $s['user'];
        return vsAccDoc('Выписка клиента ID ' . $u['id'], 'Период ' . $s['period']['from'] . ' — ' . $s['period']['to'] . ' (МСК). Клиент: ' . $u['name'] . ', ' . $u['contact']
            . '. Кошелёк: на начало ' . $s['opening']['wallet'] . ' ₽, на конец ' . $s['closing']['wallet'] . ' ₽. ВикКойны: на начало ' . $s['opening']['coins'] . ', на конец ' . $s['closing']['coins'] . '.',
            VSACC_ST_HEAD, vsAccStatementRows($s),
            ['ВикКойны — бонусы сайта, не деньги: не выводятся и не передаются. Выписка сформирована по учёту ВикСейл ' . gmdate('Y-m-d H:i') . ' UTC. ' . (function_exists('vsOwnerReqLine') ? vsOwnerReqLine('short') : '') . '.']);
    }
    /** Хранилище выписок — ВНЕ корня сайта. АДАПТЕР: путь в настройке accountant.storage_dir. */
    function vsAccStorage(): string {
        $d = rtrim((string)tariff('accountant.storage_dir', dirname((string)$_SERVER['DOCUMENT_ROOT']) . '/acc_storage'), '/');
        if (!is_dir($d)) mkdir($d, 0750, true);
        return $d;
    }
}
