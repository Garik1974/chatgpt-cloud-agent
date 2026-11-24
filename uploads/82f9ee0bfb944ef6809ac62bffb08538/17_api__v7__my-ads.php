<?php
/**
 * ВикСейл — API страницы ЛК «Мои объявления» v1.4 (16.10.2026; v1.4 — причина снятия с пояснением, полоса модерации,
 *   бронь и «Условия сделки» под выключателями, плашка скидки на продвижение, сезонный баннер, данные для советов)
 *   GET  /api/v7/my-ads?status=active|review|fix|draft|done&sort=new|expiring|views&page=1&q=
 *   GET  /api/v7/my-ads/summary          лента «Сегодня» + очередь «Требует внимания»
 *   POST /api/v7/my-ads/close            {ids:[..], reason: deal_here|deal_else|paused|other, note?: до 200 символов}
 *        → {closed, review_wait}: review_wait=true — по объявлению есть завершённая договорённость без отзыва продавца
 *   POST /api/v7/my-ads/mod-seen         {ids:[..]}  владелец увидел полосу «Проверено» → seen_at (больше не показываем)
 *   POST /api/v7/my-ads/reserve          {id, days: 1|3|7}  бронь (выключатель lk_ads.reserve)
 *   POST /api/v7/my-ads/unreserve        {id}
 *   POST /api/v7/my-ads/delete           {ids:[..]}
 *   POST /api/v7/my-ads/reactivate       {id}   снятое ДО конца срока: обратно в поиск на оставшиеся дни, лимит не расходуется
 *   POST /api/v7/my-ads/republish        {id}   срок закончился: новое размещение (лимит)
 *   POST /api/v7/my-ads/autoactivate     {id, on}   (заготовка, выключатель lk_ads.autoactivate)
 * Успех: HTTP 200 + JSON. Ошибка — как ТЗ v7 раздел 4: HTTP 4xx + {"error":{"code","message","details"}}.
 * Возврат за отклонённое разовое размещение — НЕ здесь: общий POST /api/v7/orders/{id}/refund (ТЗ v7 3.4.8).
 *
 * Правила кода (ЕР-17 / ТЗ v7.6 п. 7): функции в function_exists, транзакции только DB::transaction(),
 * в БД время UTC, наружу — МСК. Выключатели — только feature() из ТЗ v7 (config 'flags' + vs_settings из админки).
 * Блок «АДАПТЕР» — единственное место с именами таблиц/функций живого сайта (заполнить по разведке, этап 0).
 */
declare(strict_types=1);
ini_set('display_errors', '0'); ini_set('log_errors', '1');   // ошибки — только в журнал сервера; пользователю — код и общий текст
require_once $_SERVER['DOCUMENT_ROOT'] . '/bootstrap.php';   // АДАПТЕР: загрузчик сайта (сессия, PDO, функции ТЗ v7)
if (is_file(__DIR__ . '/promo-discounts-lib.php')) require_once __DIR__ . '/promo-discounts-lib.php';   // скидки на продвижение (пакет 02, v 16.10) — даёт vsaPromoDiscounts()
if (is_file(__DIR__ . '/lk/lk-video-lib.php')) require_once __DIR__ . '/lk/lk-video-lib.php';            // пакет 43: статус видео в карточке (vsvMyAdsStatus) — путь сверить на этапе 0

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");

/* ===================== АДАПТЕР (заполнить по разведке) ===================== */
const VSA_T_ADS     = 'ads';            // таблица объявлений
const VSA_C_ID      = 'id';
const VSA_C_USER    = 'user_id';
const VSA_C_TITLE   = 'title';
const VSA_C_PRICE   = 'price';
const VSA_C_STATUS  = 'status';
const VSA_C_CREATED = 'created_at';     // UTC
const VSA_C_EXPIRE  = 'expires_at';     // UTC, окончание публикации (NULL — не опубликовано)
const VSA_C_VIEWS   = 'views';
const VSA_ST_CLOSED = 'closed';         // значение статуса «снято пользователем»
const VSA_ST_REVIEW = 'moderation';     // значение статуса «на проверке»
const VSA_ST_ACTIVE = 'published';         // значение статуса «опубликовано»
// Сроки публикации — config/tariffs_v7.php 'listing_days' (решение Игоря 15.10: как у крупной доски — 30 дней; авто с пробегом
// по бесплатному лимиту — 60; резюме — без срока). Время, пока объявление снято/отклонено/заблокировано, входит в срок.

if (!function_exists('vsaMapStatus')) {
    /** Статус сайта → [вкладка, подстатус]. Неизвестный → 'unknown': не считается, без кнопок, пишется в лог. */
    function vsaMapStatus(string $s, bool $hidden = false): array {
        if ($hidden && in_array($s, ['published', 'active'], true)) $s = 'hidden';
        static $map = [
            'published' => ['active', 'active'], 'active' => ['active', 'active'],
            'moderation' => ['review', 'moderation'],
            'hidden' => ['review', 'hidden'],   'rejected'   => ['fix', 'rejected'],
            'draft'  => ['draft', 'draft'],     'expired'    => ['done', 'expired'],
            'closed' => ['done', 'closed'],     'archived'   => ['done', 'closed'],   // closed_in_term вычисляется по сроку
            'removed'=> ['done', 'removed'],    'blocked'    => ['done', 'blocked'],
        ];
        if (isset($map[$s])) return $map[$s];
        error_log('vsa: unknown listing status ' . $s);
        return ['done', 'unknown'];
    }
}
// Функции-адаптеры: принимают МАССИВ и возвращают [id => значение] — один запрос на страницу.
//   vsaAdUrls(array $rows)          → [id => '/…']                публичная ссылка (относительная)
//   vsaAdThumbs(array $rows)        → [id => '/…webp' | '']        миниатюра ~240 px
//   vsaAdMeta(array $rows)          → [id => ['category'=>…,'city'=>…]]
//   vsaModerationReasons(array $ids)→ [id => 'текст причины']       где сайт хранит причину модератора
//   vsaFavCounts(array $ids)        → [id => int]                   избранное
//   vsaChatCounts(array $ids)       → [id => int]                   диалоги по объявлению
//   vsaNewChats(int $uid)           → int                           непрочитанные диалоги пользователя
//   siteSoftDeleteListings(array $ids): void   мягкое удаление (пометка); без своей транзакции и без удаления файлов
//   moderationEnqueue(int $id, string $why): void

if (!function_exists('vsaAdUrls')) {
    function vsaAdUrls(array $rows): array {
        $out = [];
        foreach ($rows as $row) {
            $id = (int)($row[VSA_C_ID] ?? 0);
            if ($id > 0) $out[$id] = '/ad/' . $id . '/';
        }
        return $out;
    }
}
if (!function_exists('vsaAdThumbs')) {
    function vsaAdThumbs(array $rows): array {
        $ids = array_values(array_unique(array_filter(array_map(static fn($row): int => (int)($row[VSA_C_ID] ?? 0), $rows))));
        if (!$ids) return [];
        $marks = implode(',', array_fill(0, count($ids), '?'));
        $st = db()->prepare("SELECT listing_id,file FROM vs_addad_photos WHERE listing_id IN ($marks) ORDER BY listing_id,position,id");
        $st->execute($ids); $out = [];
        foreach ($st as $row) {
            $id = (int)$row['listing_id']; $file = (string)$row['file'];
            if (!isset($out[$id]) && preg_match('/\A[a-f0-9]{32}\.webp\z/D', $file)) $out[$id] = '/uploads/ads/new/' . $file;
        }
        return $out;
    }
}
if (!function_exists('vsaAdMeta')) {
    function vsaAdMeta(array $rows): array {
        $categories = []; $cities = [];
        foreach ($rows as $row) {
            $category = (int)($row['category_id'] ?? 0); $city = (int)($row['city_id'] ?? 0);
            if ($category > 0) $categories[$category] = '';
            if ($city > 0) $cities[$city] = '';
        }
        foreach ([['categories', &$categories], ['cities', &$cities]] as &$source) {
            if (!$source[1]) continue;
            $ids = array_keys($source[1]); $marks = implode(',', array_fill(0, count($ids), '?'));
            $st = db()->prepare("SELECT id,name FROM {$source[0]} WHERE id IN ($marks)"); $st->execute($ids);
            foreach ($st as $item) $source[1][(int)$item['id']] = (string)$item['name'];
        }
        unset($source);
        $out = [];
        foreach ($rows as $row) {
            $id = (int)($row[VSA_C_ID] ?? 0); if ($id < 1) continue;
            $out[$id] = ['category'=>$categories[(int)($row['category_id'] ?? 0)] ?? '', 'city'=>$cities[(int)($row['city_id'] ?? 0)] ?? ''];
        }
        return $out;
    }
}
if (!function_exists('vsaModerationReasons')) {
    function vsaModerationReasons(array $ids): array { return []; }
}
if (!function_exists('vsaFavCounts')) {
    function vsaFavCounts(array $ids): array { return array_fill_keys(array_map('intval', $ids), 0); }
}
if (!function_exists('vsaChatCounts')) {
    function vsaChatCounts(array $ids): array { return array_fill_keys(array_map('intval', $ids), 0); }
}
if (!function_exists('vsaNewChats')) {
    function vsaNewChats(int $uid): int { return 0; }
}
if (!function_exists('nowMsk')) {
    function nowMsk(): DateTimeImmutable { return new DateTimeImmutable('now', new DateTimeZone('Europe/Moscow')); }
}
if (!function_exists('tariff')) {
    function tariff(string $key, mixed $default = null): mixed { return $default; }
}
/* ========================================================================== */

const VSA_TABS    = ['active', 'review', 'fix', 'draft', 'done'];
const VSA_REASONS = ['deal_here', 'deal_else', 'paused', 'other'];   // продано на ВикСейл / в другом месте / передумали продавать / другое
const VSA_RESERVE_DAYS = [1, 3, 7];
const VSA_PER     = 20;
const VSA_MAX_IDS = 50;
/** Незавершённые заказы по объявлению (белый список; сверить с ENUM vs_orders на разведке). awaiting_fix — после добавления в ENUM. */
const VSA_ORDER_OPEN = "'awaiting_payment','scheduled','paid','active','awaiting_fix'";

if (!function_exists('vsaOk')) {
    function vsaOk(array $a): void { echo json_encode($a, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE); exit; }
    function vsaErr(int $http, string $code, string $msg = '', array $details = []): void {
        http_response_code($http);
        echo json_encode(['error' => ['code' => $code, 'message' => $msg, 'details' => (object)$details]], JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
        exit;
    }
    function vsaUtcToMsk($s): ?DateTimeImmutable {
        if (!$s) return null;
        return (new DateTimeImmutable((string)$s, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'));
    }
    /** Выключатели страницы — из feature() ТЗ v7 (config 'flags' → 'lk_ads' + переопределения vs_settings из админки). */
    /** Частота изменяющих действий: общая vslRate() ядра ЛК (таблица vs_rate_hits), если ядро установлено. */
    function vsaRate(string $action, int $uid, int $max, int $win): void {
        if (function_exists('vslRate')) vslRate($action, $uid, $max, $win);
    }
    function vsaOn(string $f): bool { return filter_var(feature($f), FILTER_VALIDATE_BOOLEAN); }
    function vsaFlags(): array {
        return [
            'promote'      => vsaOn('lk_ads.promote'),
            'trial'        => vsaOn('lk_ads.trial'),
            'limits_strip' => vsaOn('lk_ads.limits_strip'),
            'summary'      => vsaOn('lk_ads.summary'),
            'bulk'         => vsaOn('lk_ads.bulk'),
            'grid'         => vsaOn('lk_ads.grid'),
            'chats'        => vsaOn('lk_ads.chats'),
            'views_today'  => vsaOn('lk_ads.views_today'),
            'share'        => vsaOn('lk_ads.share'),
            'paid_fix'     => vsaOn('lk_ads.paid_fix'),
            'autoactivate' => vsaOn('lk_ads.autoactivate'),
            'copy'         => vsaOn('lk_ads.copy_similar'), // «Выставить похожее» — нужна поддержка ?copy= в форме подачи
            'mod_strip'    => vsaOn('lk_ads.mod_strip'),    // полоса «На модерации» / «Проверено» сверху карточки (v1.4)
            'reserve'      => vsaOn('lk_ads.reserve'),      // «Забронировать» — когда страница объявления показывает пометку брони
            'deal_terms'   => vsaOn('lk_ads.deal_terms'),   // «Условия сделки» — когда в форме подачи есть раздел #deal
            'promo_discount_badge' => vsaOn('lk_ads.promo_discount_badge'), // плашка персональной скидки на продвижение
            'season_banner'=> vsaOn('lk_ads.season_banner'),// баннер сезонной акции (текст из админки)
            'offers_tile'  => vsaOn('lk_ads.offers_tile'),  // плитка «Скидки для покупателей» → /account/offers/
            'sell_tips'    => vsaOn('lk_ads.sell_tips'),    // плитка «Как продать быстрее» (советы по заполненности, без ИИ)
            'review_invite'=> vsaOn('lk_ads.review_invite'),// после «Продано на ВикСейл» — приглашение оставить отзыв
            'offers'       => vsaOn('seller_offers'),       // спецпредложения сохранившим — этап 2 (ТЗ v7 3.8)
        ];
    }
}
if (!class_exists('VsaFail')) {
    /** Ошибка внутри DB::transaction(): бросаем — транзакция откатывается, обработчик отдаёт JSON. */
    final class VsaFail extends RuntimeException {
        public int $http; public string $codeStr; public array $details; public string $msg;
        public function __construct(int $http, string $code, array $details = [], string $msg = '') {
            parent::__construct($code); $this->http = $http; $this->codeStr = $code; $this->details = $details; $this->msg = $msg;
        }
    }
}

if (!function_exists('vsaList')) {   // ЕР-17: объявляется один раз

/* ============================ список ============================ */
/** Match the live publication status and keep hidden active rows out of public actions. */
function vsaStatusSql(string $prefix = ''): string {
    $status = $prefix . VSA_C_STATUS;
    return "CASE WHEN $status IN ('published','active') AND {$prefix}hidden <> 0 THEN 'hidden' ELSE $status END";
}
function vsaStatusesOf(string $tab): array {
    $out = [];
    foreach (['published','active','moderation','hidden','rejected','draft','expired','closed','archived','removed','blocked'] as $s)
        if (vsaMapStatus($s)[0] === $tab) $out[] = $s;
    return $out;
}
function vsaCounts(PDO $pdo, int $uid): array {
    $counts = array_fill_keys(VSA_TABS, 0);
    $status = vsaStatusSql();
    $st = $pdo->prepare('SELECT ' . $status . ' s, COUNT(*) n FROM ' . VSA_T_ADS . ' WHERE ' . VSA_C_USER . ' = ? GROUP BY ' . $status);
    $st->execute([$uid]);
    foreach ($st as $r) { [$t, $sub] = vsaMapStatus((string)$r['s']); if ($sub !== 'unknown') $counts[$t] += (int)$r['n']; }
    return $counts;
}

function vsaList(int $uid): void {
    $g = fn($k) => is_string($_GET[$k] ?? null) ? $_GET[$k] : '';
    $tab  = in_array($g('status'), VSA_TABS, true) ? $g('status') : 'active';
    $sort = in_array($g('sort'), ['new', 'expiring', 'views'], true) ? $g('sort') : 'new';
    $page = max(1, min(500, (int)$g('page')));
    $q    = mb_substr(trim($g('q')), 0, 80);
    $pdo  = db();                                                    // АДАПТЕР: PDO сайта
    $flags = vsaFlags();

    $sts   = vsaStatusesOf($tab);
    $args  = array_merge([$uid], $sts);
    $where = VSA_C_USER . ' = ? AND (' . vsaStatusSql() . ') IN (' . implode(',', array_fill(0, count($sts), '?')) . ')';
    if ($q !== '') { $where .= ' AND ' . VSA_C_TITLE . ' LIKE ?'; $args[] = '%' . addcslashes($q, '%_\\') . '%'; }
    $order = ['new' => VSA_C_CREATED . ' DESC', 'expiring' => VSA_C_EXPIRE . ' IS NULL, ' . VSA_C_EXPIRE . ' ASC', 'views' => VSA_C_VIEWS . ' DESC'][$sort];

    $c = $pdo->prepare('SELECT COUNT(*) FROM ' . VSA_T_ADS . " WHERE $where");
    $c->execute($args);
    $total = (int)$c->fetchColumn();
    $st = $pdo->prepare('SELECT * FROM ' . VSA_T_ADS . " WHERE $where ORDER BY $order, " . VSA_C_ID . ' DESC LIMIT ' . VSA_PER . ' OFFSET ' . (($page - 1) * VSA_PER));
    $st->execute($args);

    vsaOk([
        'flags'  => $flags,
        'vip'    => function_exists('vipPerks') && vipPerks($uid) ? true : false,   // VIP профиля — один раз в шапке
        'counts' => vsaCounts($pdo, $uid),
        'items'  => vsaItems($pdo, $st->fetchAll(PDO::FETCH_ASSOC), $flags),
        'banner' => $flags['season_banner'] && $tab === 'active' ? vsaBanner() : null,
        'page'   => $page,
        'pages'  => max(1, (int)ceil($total / VSA_PER)),
        'total'  => $total,
    ]);
}

/** Лента «Сегодня» + очередь «Требует внимания» (до 3 строк). Только чтение. */
function vsaSummary(int $uid): void {
    $pdo = db(); $flags = vsaFlags();
    if (!$flags['summary']) vsaOk(['today' => null, 'attention' => []]);
    $act = vsaStatusesOf('active');
    $in  = implode(',', array_fill(0, count($act), '?'));
    // просмотры за сегодня по всем активным
    $st = $pdo->prepare('SELECT COALESCE(SUM(d.views),0) FROM vs_listing_views_daily d JOIN ' . VSA_T_ADS . ' a ON a.' . VSA_C_ID . ' = d.listing_id
                         WHERE a.' . VSA_C_USER . ' = ? AND d.day = ? AND (' . vsaStatusSql('a.') . ") IN ($in)");
    $st->execute(array_merge([$uid, nowMsk()->format('Y-m-d')], $act));
    $views = (int)$st->fetchColumn();
    // истекают в ближайшие 3 дня
    $soon = (new DateTimeImmutable('now', new DateTimeZone('UTC')))->modify('+3 days')->format('Y-m-d H:i:s');
    $st = $pdo->prepare('SELECT * FROM ' . VSA_T_ADS . ' WHERE ' . VSA_C_USER . " = ? AND " . '(' . vsaStatusSql() . ") IN ($in) AND " . VSA_C_EXPIRE . ' IS NOT NULL AND ' . VSA_C_EXPIRE . ' < ? ORDER BY ' . VSA_C_EXPIRE . ' LIMIT 3');
    $st->execute(array_merge([$uid], $act, [$soon]));
    $expiring = $st->fetchAll(PDO::FETCH_ASSOC);
    $st = $pdo->prepare('SELECT COUNT(*) FROM ' . VSA_T_ADS . ' WHERE ' . VSA_C_USER . " = ? AND " . '(' . vsaStatusSql() . ") IN ($in) AND " . VSA_C_EXPIRE . ' IS NOT NULL AND ' . VSA_C_EXPIRE . ' < ?');
    $st->execute(array_merge([$uid], $act, [$soon]));
    $expiringN = (int)$st->fetchColumn();
    // нужно исправить
    $fix = vsaStatusesOf('fix');
    $st = $pdo->prepare('SELECT * FROM ' . VSA_T_ADS . ' WHERE ' . VSA_C_USER . ' = ? AND ' . VSA_C_STATUS . ' IN (' . implode(',', array_fill(0, count($fix), '?')) . ') ORDER BY ' . VSA_C_ID . ' DESC LIMIT 3');
    $st->execute(array_merge([$uid], $fix));
    $toFix = $st->fetchAll(PDO::FETCH_ASSOC);

    $thumbs = vsaAdThumbs(array_merge($toFix, $expiring));
    $why = $toFix ? vsaModerationReasons(array_map(fn($r) => (int)$r[VSA_C_ID], $toFix)) : [];
    $att = [];
    foreach ($toFix as $r) { $id = (int)$r[VSA_C_ID];
        $att[] = ['id' => $id, 'kind' => 'fix', 'title' => (string)$r[VSA_C_TITLE], 'img' => $thumbs[$id] ?? '',
                  'text' => $why[$id] ?? 'Модератор просит поправить объявление'];
    }
    foreach ($expiring as $r) { $id = (int)$r[VSA_C_ID]; $e = vsaUtcToMsk($r[VSA_C_EXPIRE]);
        if (count($att) >= 3) break;
        $att[] = ['id' => $id, 'kind' => 'expiring', 'title' => (string)$r[VSA_C_TITLE], 'img' => $thumbs[$id] ?? '',
                  'text' => '', 'until' => $e ? $e->format('Y-m-d') : null];
    }
    vsaOk([
        'today' => ['views' => $views, 'new_chats' => $flags['chats'] ? (int)vsaNewChats($uid) : null,   // АДАПТЕР
                    'expiring' => $expiringN],
        'attention' => $att,
    ]);
}

/** Карточки пачкой: по ОДНОМУ запросу на источник (без N+1). Набор кнопок решает сервер. */
function vsaItems(PDO $pdo, array $rows, array $flags): array {
    if (!$rows) return [];
    $ids = array_map(fn($r) => (int)$r[VSA_C_ID], $rows);
    $in  = implode(',', array_fill(0, count($ids), '?'));
    $urls = vsaAdUrls($rows); $thumbs = vsaAdThumbs($rows); $meta = vsaAdMeta($rows);              // АДАПТЕР
    $favs = vsaFavCounts($ids); $chats = vsaChatCounts($ids); $why = vsaModerationReasons($ids);  // АДАПТЕР

    $today = [];
    if ($flags['views_today']) {
        $st = $pdo->prepare("SELECT listing_id, views FROM vs_listing_views_daily WHERE day = ? AND listing_id IN ($in)");
        $st->execute(array_merge([nowMsk()->format('Y-m-d')], $ids));
        foreach ($st as $r) $today[(int)$r['listing_id']] = (int)$r['views'];
    }
    // услуги продвижения (ТЗ v7 vs_promo_items): действующие и стоящие в очереди
    $promo = []; $busy = [];
    $st = $pdo->prepare("SELECT listing_id, service_code, status, ends_at FROM vs_promo_items
                         WHERE status IN ('active','queued') AND listing_id IN ($in) ORDER BY ends_at");
    $st->execute($ids);
    $names = ['boost_x2' => 'Усиление показов ×2', 'boost_x5' => 'Усиление показов ×5', 'boost_x10' => 'Усиление показов ×10', 'highlight' => 'Выделение цветом', 'xl' => 'XL-объявление'];
    foreach ($st as $p) {
        $lid = (int)$p['listing_id']; $busy[$lid] = true;
        if (!isset($names[$p['service_code']])) continue;
        $end = vsaUtcToMsk($p['ends_at']);
        $promo[$lid][] = ['label' => $names[$p['service_code']], 'state' => $p['status'], 'until' => $end ? $end->format('Y-m-d') : null];
    }
    // незавершённые заказы по объявлению (кроме VIP профиля) — тоже «занято», удалять нельзя
    $fixOrder = [];
    $st = $pdo->prepare("SELECT listing_id, id, product_type, status FROM vs_orders WHERE listing_id IN ($in)
                         AND product_type <> 'vip' AND status IN (" . VSA_ORDER_OPEN . ")");
    $st->execute($ids);
    foreach ($st as $o) {
        $busy[(int)$o['listing_id']] = true;
        if ($o['status'] === 'awaiting_fix' && $o['product_type'] === 'placement_single') $fixOrder[(int)$o['listing_id']] = (int)$o['id'];
    }
    $closeWhy = [];
    $st = $pdo->prepare("SELECT c.listing_id, c.reason FROM vs_listing_close c
                         JOIN (SELECT MAX(id) id FROM vs_listing_close WHERE listing_id IN ($in) GROUP BY listing_id) m ON m.id = c.id");
    $st->execute($ids);
    foreach ($st as $r) $closeWhy[(int)$r['listing_id']] = (string)$r['reason'];
    $ext = [];
    $st = $pdo->prepare("SELECT listing_id, limit_key, placement_source FROM vs_listing_ext WHERE listing_id IN ($in)");
    $st->execute($ids);
    foreach ($st as $r) $ext[(int)$r['listing_id']] = $r;
    $auto = [];
    if ($flags['autoactivate']) {
        $st = $pdo->prepare("SELECT listing_id FROM vs_listing_autoactivate WHERE is_on = 1 AND listing_id IN ($in)");
        $st->execute($ids);
        foreach ($st as $r) $auto[(int)$r['listing_id']] = true;
    }

    // v1.4: полоса «Проверено» (не увиденная владельцем, за 7 дней), бронь, скидка на продвижение, заполненность для советов
    $passed = [];
    if ($flags['mod_strip']) {
        $st = $pdo->prepare("SELECT listing_id FROM vs_listing_mod_passed WHERE seen_at IS NULL AND passed_at > (UTC_TIMESTAMP() - INTERVAL 7 DAY) AND listing_id IN ($in)");
        $st->execute($ids);
        foreach ($st as $r) $passed[(int)$r['listing_id']] = true;
    }
    $videos = (function_exists('vsvOn') && vsvOn('enabled')) ? vsvMyAdsStatus($ids) : [];   // пакет 43: одним запросом на страницу
    $reserved = [];
    if ($flags['reserve']) {
        $st = $pdo->prepare("SELECT listing_id, until_at FROM vs_listing_reserve WHERE until_at > UTC_TIMESTAMP() AND listing_id IN ($in)");
        $st->execute($ids);
        foreach ($st as $r) $reserved[(int)$r['listing_id']] = ($d = vsaUtcToMsk($r['until_at'])) ? $d->format('Y-m-d') : null;
    }
    $disc = $flags['promo_discount_badge'] && function_exists('vsaPromoDiscounts') ? vsaPromoDiscounts($ids) : [];   // АДАПТЕР (протокол, п. 8)
    $qual = $flags['sell_tips'] && function_exists('vsaAdQuality') ? vsaAdQuality($rows) : [];                      // АДАПТЕР: [id => ['photos'=>int,'desc_len'=>int]]

    $now = nowMsk(); $out = [];
    $gate = ['promote' => 'promote', 'chats' => 'chats', 'share' => 'share', 'refund' => 'paid_fix', 'reserve' => 'reserve', 'unreserve' => 'reserve', 'terms' => 'deal_terms'];
    foreach ($rows as $r) {
        $id = (int)$r[VSA_C_ID];
        [$tab, $sub] = vsaMapStatus((string)$r[VSA_C_STATUS], (int)($r['hidden'] ?? 0) !== 0);
        if ($sub === 'rejected' && isset($fixOrder[$id]) && $flags['paid_fix']) $sub = 'awaiting_fix';
        $exp  = vsaUtcToMsk($r[VSA_C_EXPIRE] ?? null);
        $left = $exp ? max(0, (int)ceil(($exp->getTimestamp() - $now->getTimestamp()) / 86400)) : null;
        $b    = !empty($busy[$id]);
        $days = vsaListingDays($ext[$id] ?? null);                     // 0 = без срока (резюме)
        $inTerm = $days === 0 || ($exp && $left > 0);                   // срок не кончился (резюме — без срока)
        if ($sub === 'closed' && $inTerm) $sub = 'closed_in_term';
        $actions = match ($sub) {
            'active'            => ['promote', 'edit', array_key_exists($id, $reserved) ? 'unreserve' : 'reserve', 'close', 'terms', 'chats', 'share'],
            'moderation'        => ['edit'],
            'rejected'          => array_merge(['fix', 'appeal'], $b ? [] : ['delete']),
            'awaiting_fix'      => ['fix', 'refund', 'appeal'],
            'draft'             => ['finish', 'delete'],
            'closed_in_term'    => array_merge(['reactivate', 'edit'], $b ? [] : ['delete']),
            'expired', 'closed' => array_merge(['republish', 'edit'], $b ? [] : ['delete']),
            'removed', 'blocked'=> ['appeal'],          // доказательная база — пользователь не удаляет
            default             => [],                  // hidden, unknown
        };
        if ($b && $sub !== 'unknown') $actions[] = 'services';   // «Услуги и возврат»: автопродление, отмена, «Отказаться и вернуть» (ТЗ v7 раздел 7)
        $actions = array_values(array_filter($actions, fn($a) => !isset($gate[$a]) || $flags[$gate[$a]]));
        $out[] = [
            'id' => $id, 'title' => (string)$r[VSA_C_TITLE], 'price_text' => vsaPriceText($r),
            'url' => $urls[$id] ?? '', 'img' => $thumbs[$id] ?? '',
            'category' => $meta[$id]['category'] ?? '', 'city' => $meta[$id]['city'] ?? '',
            'status' => $tab, 'sub' => $sub,
            'reason' => vsaReasonText($sub, (string)($why[$id] ?? ''), $closeWhy[$id] ?? '', $exp),
            'created' => ($d = vsaUtcToMsk($r[VSA_C_CREATED] ?? null)) ? $d->format('Y-m-d') : null,
            'expires_at' => $exp ? $exp->format('Y-m-d') : null,
            'days_left'  => in_array($sub, ['active', 'closed_in_term'], true) ? $left : null,
            'days_total' => $tab === 'active' ? $days : null,
            'stats' => in_array($tab, ['active', 'done'], true) ? [
                'views' => (int)($r[VSA_C_VIEWS] ?? 0), 'views_today' => $today[$id] ?? 0,
                'favs' => (int)($favs[$id] ?? 0), 'chats' => (int)($chats[$id] ?? 0)] : null,
            'promo' => $promo[$id] ?? [],
            'has_services' => $b,
            'fix_order_id' => $sub === 'awaiting_fix' ? $fixOrder[$id] : null,
            'autoactivate' => $flags['autoactivate'] && $tab === 'active' ? !empty($auto[$id]) : null,
            'actions' => $actions,
            'mod_passed' => $tab === 'active' && !empty($passed[$id]),
            'video' => isset($videos[$id]) ? ['state' => $videos[$id]['state'], 'pending' => $videos[$id]['pending'], 'approved' => $videos[$id]['approved'],
                                              'rejected' => $videos[$id]['rejected'], 'reason' => mb_substr((string)$videos[$id]['reason'], 0, 120), 'refund' => $videos[$id]['refund']] : null,   // пакет 43
            'reserved_until' => $tab === 'active' ? ($reserved[$id] ?? null) : null,
            'promo_discount' => $tab === 'active' && isset($disc[$id]) && (int)($disc[$id]['pct'] ?? 0) > 0
                ? ['pct' => min(90, (int)$disc[$id]['pct']), 'until' => (string)($disc[$id]['until'] ?? '')] : null,
            'q' => isset($qual[$id]) ? ['photos' => (int)($qual[$id]['photos'] ?? 0), 'desc_len' => (int)($qual[$id]['desc_len'] ?? 0),
                                        'has_price' => ($r[VSA_C_PRICE] ?? null) !== null && ($r[VSA_C_PRICE] ?? '') !== ''] : null,
        ];
    }
    return $out;
}

function vsaPriceText(array $r): string {
    $p = $r[VSA_C_PRICE] ?? null;
    if ($p === null || $p === '') return 'Цена не указана';
    return (float)$p <= 0 ? 'Бесплатно' : number_format((float)$p, 0, ',', ' ') . ' ₽';   // АДАПТЕР: «от», «за м²»
}

/** Сезонный баннер из админки: vs_settings 'lk_ads.banner' = JSON {id, title, text, link, link_text, until(Y-m-d МСК)}. Нет/истёк — null. */
function vsaBanner(): ?array {
    $raw = function_exists('vsaSettingJson') ? vsaSettingJson('lk_ads.banner') : null;   // АДАПТЕР: чтение vs_settings (ТЗ v7 1.4)
    if (!is_array($raw) || empty($raw['id']) || empty($raw['title'])) return null;
    $until = (string)($raw['until'] ?? '');
    if ($until !== '' && $until < nowMsk()->format('Y-m-d')) return null;
    $link = (string)($raw['link'] ?? '');
    if (!preg_match('~^/(?![/\\\\])[^\s"\'<>\\\\]*$~', $link)) $link = '';            // только свои относительные адреса
    $t = fn($v, $n) => mb_substr(trim(strip_tags((string)$v)), 0, $n);
    return ['id' => $t($raw['id'], 40), 'title' => $t($raw['title'], 90), 'text' => $t($raw['text'] ?? '', 220),
            'link' => $link, 'link_text' => $t($raw['link_text'] ?? 'Подробнее', 30), 'until' => $until];
}

/** Срок публикации в днях по строке лимита и источнику размещения. 0 — без срока. */
function vsaListingDays(?array $ext): int {
    $key = (string)($ext['limit_key'] ?? '');
    $src = (string)($ext['placement_source'] ?? '');
    $by  = (array)tariff('listing_days.by_key', []);
    if (array_key_exists($key, $by)) {
        $d = $by[$key];
        if (is_array($d)) return (int)(in_array($src, (array)($d['sources'] ?? []), true) ? ($d['days'] ?? tariff('listing_days.default', 30)) : tariff('listing_days.default', 30));
        return (int)$d;
    }
    return (int)tariff('listing_days.default', 30);
}

function vsaReasonText(string $sub, string $modWhy, string $closeCode, ?DateTimeImmutable $exp = null): string {
    $mod = $modWhy !== '' ? $modWhy : 'объявление не соответствует Правилам размещения. Подробности — в уведомлении.';
    switch ($sub) {
        case 'moderation': return 'Проверка обычно занимает от 15 минут до 2 часов, в сложных случаях — до суток. Сообщим, когда закончим.';
        case 'hidden':     return 'Объявление временно скрыто: поступили жалобы. Модератор проверит и сообщит решение.';
        case 'rejected': case 'awaiting_fix': case 'removed': case 'blocked': return 'Причина: ' . $mod;
        case 'expired':    return 'Можно опубликовать снова. Это новое размещение — оно учитывается в лимите.';
        case 'closed_in_term':
        case 'closed':
            $w = ['deal_here' => 'продано на ВикСейл', 'deal_else' => 'продано в другом месте',
                  'paused' => 'передумали продавать', 'other' => 'другая причина'][$closeCode] ?? '';
            $t = $w ? 'Снято вами (' . $w . ').' : 'Снято вами.';
            if ($sub !== 'closed_in_term') return $t;
            return $t . ($exp ? ' До ' . $exp->format('d.m.Y') . ' можно опубликовать снова — лимит не расходуется.' : ' Можно опубликовать снова в любое время.');
    }
    return '';
}

/* ============================ действия ============================ */
/** Внутри транзакции: блокируем ТОЛЬКО свои строки. Чужое и несуществующее — одинаково NOT_FOUND. */
function vsaLockOwn(PDO $pdo, int $uid, array $ids, array $allowedSubs): array {
    $in = implode(',', array_fill(0, count($ids), '?'));
    $st = $pdo->prepare('SELECT * FROM ' . VSA_T_ADS . ' WHERE ' . VSA_C_ID . " IN ($in) AND " . VSA_C_USER . ' = ? FOR UPDATE');
    $st->execute(array_merge($ids, [$uid]));
    $rows = $st->fetchAll(PDO::FETCH_ASSOC);
    if (count($rows) !== count($ids)) throw new VsaFail(404, 'NOT_FOUND');
    foreach ($rows as $r) if (!in_array(vsaMapStatus((string)$r[VSA_C_STATUS], (int)($r['hidden'] ?? 0) !== 0)[1], $allowedSubs, true)) throw new VsaFail(409, 'BAD_STATUS');
    return $rows;
}
function vsaIds($v, bool $many): array {
    if (!$many) $v = is_scalar($v) ? [$v] : [];
    if (!is_array($v)) vsaErr(400, 'BAD_IDS');
    foreach ($v as $x) if (!(is_int($x) || (is_string($x) && ctype_digit($x)))) vsaErr(400, 'BAD_IDS');
    $ids = array_values(array_unique(array_filter(array_map('intval', $v), fn($x) => $x > 0)));
    if (!$ids || count($ids) > VSA_MAX_IDS) vsaErr(400, 'BAD_IDS');
    if (count($ids) > 1 && !vsaOn('lk_ads.bulk')) vsaErr(400, 'BAD_IDS');
    return $ids;
}
function vsaHasServices(PDO $pdo, array $ids): bool {
    $in = implode(',', array_fill(0, count($ids), '?'));
    $st = $pdo->prepare("SELECT 1 FROM vs_promo_items WHERE status IN ('active','queued') AND listing_id IN ($in) LIMIT 1");
    $st->execute($ids);
    if ($st->fetchColumn()) return true;
    $st = $pdo->prepare("SELECT 1 FROM vs_orders WHERE listing_id IN ($in) AND product_type <> 'vip'
                         AND status IN (" . VSA_ORDER_OPEN . ") LIMIT 1");
    $st->execute($ids);
    return (bool)$st->fetchColumn();
}

function vsaClose(int $uid, array $in): void {
    $ids = vsaIds($in['ids'] ?? null, true);
    $reason = in_array($in['reason'] ?? '', VSA_REASONS, true) ? $in['reason'] : 'other';
    $note = '';                                                     // пояснение — только к «Другая причина», чистый текст до 200 символов
    if ($reason === 'other' && is_string($in['note'] ?? null)) {
        $note = preg_replace('/[\x00-\x1F\x7F\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}]/u', ' ', $in['note']) ?? '';
        $note = mb_substr(trim(preg_replace('/\s+/u', ' ', strip_tags($note)) ?? ''), 0, 200);
    }
    $sold = DB::transaction(function () use ($uid, $ids, $reason, $note) {
        $pdo = db();
        vsaLockOwn($pdo, $uid, $ids, ['active']);
        $in = implode(',', array_fill(0, count($ids), '?'));
        $pdo->prepare('UPDATE ' . VSA_T_ADS . ' SET ' . VSA_C_STATUS . ' = ? WHERE ' . VSA_C_ID . " IN ($in)")->execute(array_merge([VSA_ST_CLOSED], $ids));
        $had = [];
        if ($reason === 'deal_here') {          // событие «продано» — один раз на объявление (защита от накрутки)
            $st = $pdo->prepare("SELECT DISTINCT listing_id FROM vs_listing_close WHERE reason = 'deal_here' AND listing_id IN ($in)");
            $st->execute($ids);
            $had = array_map('intval', $st->fetchAll(PDO::FETCH_COLUMN));
        }
        $pdo->prepare("UPDATE vs_listing_autoactivate SET is_on = 0 WHERE listing_id IN ($in)")->execute($ids);   // снятое не возвращать само
        $log = $pdo->prepare('INSERT INTO vs_listing_close (listing_id, user_id, reason, note) VALUES (?, ?, ?, ?)');
        foreach ($ids as $id) $log->execute([$id, $uid, $reason, $note !== '' ? $note : null]);
        $pdo->prepare("DELETE FROM vs_listing_reserve WHERE listing_id IN ($in)")->execute($ids);              // снятое — без брони
        return $reason === 'deal_here' ? array_values(array_diff($ids, $had)) : [];
    });
    // Лимит НЕ возвращается (ТЗ 3.2.1). Услуги доживают срок, объявление не показывается; отказ — «Отказаться и вернуть» (ТЗ 3.4.8).
    foreach ($sold as $id) { try { vsUserEvent($uid, 'ad_sold'); } catch (Throwable $e) { error_log('vsa ad_sold: ' . $e->getMessage()); } }
    // Приглашение оставить отзыв: только «Продано на ВикСейл», одно объявление и есть завершённая договорённость без отзыва продавца
    $wait = $reason === 'deal_here' && count($ids) === 1 && vsaOn('lk_ads.review_invite') && function_exists('vsaReviewWaiting')
        && vsaReviewWaiting($uid, $ids[0]);                          // АДАПТЕР: по данным раздела «Отзывы» (/api/v7/lk/reviews?tab=wait)
    vsaOk(['closed' => count($ids), 'review_wait' => (bool)$wait]);
}

/** Владелец увидел полосу «Проверено» (≥ 1,5 с на экране) — больше её не показываем. Только свои строки. */
function vsaModSeen(int $uid, array $in): void {
    if (!vsaOn('lk_ads.mod_strip')) vsaOk(['seen' => 0]);
    $ids = vsaIds($in['ids'] ?? null, true);
    $inQ = implode(',', array_fill(0, count($ids), '?'));
    $st = db()->prepare("UPDATE vs_listing_mod_passed SET seen_at = UTC_TIMESTAMP() WHERE user_id = ? AND seen_at IS NULL AND listing_id IN ($inQ)");
    $st->execute(array_merge([$uid], $ids));
    vsaOk(['seen' => $st->rowCount()]);
}

/** Бронь (выключатель lk_ads.reserve): объявление остаётся в поиске с пометкой «Забронировано до …». */
function vsaReserve(int $uid, array $in): void {
    if (!vsaOn('lk_ads.reserve')) vsaErr(404, 'NOT_AVAILABLE');
    $id = vsaIds($in['id'] ?? null, false)[0];
    $days = (int)($in['days'] ?? 0);
    if (!in_array($days, VSA_RESERVE_DAYS, true)) vsaErr(400, 'BAD_DAYS');
    $until = DB::transaction(function () use ($uid, $id, $days) {
        $pdo = db();
        vsaLockOwn($pdo, $uid, [$id], ['active']);
        $pdo->prepare('INSERT INTO vs_listing_reserve (listing_id, user_id, until_at, created_at) VALUES (?, ?, UTC_TIMESTAMP() + INTERVAL ? DAY, UTC_TIMESTAMP())
                       ON DUPLICATE KEY UPDATE until_at = VALUES(until_at), created_at = UTC_TIMESTAMP()')->execute([$id, $uid, $days]);
        $st = $pdo->prepare('SELECT until_at FROM vs_listing_reserve WHERE listing_id = ?'); $st->execute([$id]);
        return (string)$st->fetchColumn();
    });
    vsaOk(['until' => ($d = vsaUtcToMsk($until)) ? $d->format('Y-m-d') : null]);
}
function vsaUnreserve(int $uid, array $in): void {
    if (!vsaOn('lk_ads.reserve')) vsaErr(404, 'NOT_AVAILABLE');
    $id = vsaIds($in['id'] ?? null, false)[0];
    DB::transaction(function () use ($uid, $id) {
        $pdo = db();
        vsaLockOwn($pdo, $uid, [$id], ['active']);
        $pdo->prepare('DELETE FROM vs_listing_reserve WHERE listing_id = ? AND user_id = ?')->execute([$id, $uid]);
    });
    vsaOk(['ok' => true]);
}

function vsaDelete(int $uid, array $in): void {
    $ids = vsaIds($in['ids'] ?? null, true);
    DB::transaction(function () use ($uid, $ids) {
        $pdo = db();
        vsaLockOwn($pdo, $uid, $ids, ['draft', 'rejected', 'expired', 'closed']);
        if (vsaHasServices($pdo, $ids)) throw new VsaFail(409, 'HAS_ACTIVE_SERVICES');
        $in = implode(',', array_fill(0, count($ids), '?'));
        $pdo->prepare("UPDATE vs_listing_autoactivate SET is_on = 0 WHERE listing_id IN ($in)")->execute($ids);
        siteSoftDeleteListings($ids);    // АДАПТЕР: пометка «удалено»; файлы — задачей сайта после сроков хранения (149-ФЗ, ЕР-14)
    });
    vsaOk(['deleted' => count($ids)]);
}

function vsaRepublish(int $uid, array $in): void {
    $id = vsaIds($in['id'] ?? null, false)[0];
    $u = Users::get($uid);                                            // АДАПТЕР
    if (empty($u->phone_verified_at)) vsaErr(409, 'PHONE_REQUIRED', 'Сначала подтвердите телефон в профиле');
    DB::transaction(function () use ($uid, $id, $u) {
        $pdo = db();
        $rows = vsaLockOwn($pdo, $uid, [$id], ['expired', 'closed']);
        $exp = vsaUtcToMsk($rows[0][VSA_C_EXPIRE] ?? null);
        if (vsaMapStatus((string)$rows[0][VSA_C_STATUS])[1] === 'closed' && (vsaNoTerm($pdo, $id) || ($exp && $exp > nowMsk())))
            throw new VsaFail(409, 'TERM_ACTIVE');                    // срок идёт — «Опубликовать снова», лимит не тратим
        $chk = checkPlacement($u, Listings::get($id), false);         // ТЗ v7 3.2.3: проверка + резерв (та же транзакция)
        if (empty($chk['ok'])) throw new VsaFail(409, (string)($chk['reason'] ?? 'ROW_LIMIT'),
            ['counter' => $chk['counter'] ?? null, 'options' => array_values((array)($chk['options'] ?? [])), 'links' => $chk['links'] ?? null],
            (string)($chk['message'] ?? ''));
        // срок публикации назначит одобрение модератора; старый обнуляем
        $pdo->prepare('UPDATE ' . VSA_T_ADS . ' SET ' . VSA_C_STATUS . ' = ?, ' . VSA_C_EXPIRE . ' = NULL WHERE ' . VSA_C_ID . ' = ?')->execute([VSA_ST_REVIEW, $id]);
        moderationEnqueue($id, 'republish');   // АДАПТЕР: тем же PDO, без своей транзакции — иначе объявление «зависнет» на проверке
    });
    vsaOk(['status' => 'review']);
}

/* Снятое ДО окончания срока — обратно в поиск на оставшиеся дни (как у крупных досок): лимит не расходуется,
   срок не продлевается, повторной модерации нет (правки идут через форму редактирования и проходят модерацию). */
function vsaReactivate(int $uid, array $in): void {
    $id = vsaIds($in['id'] ?? null, false)[0];
    $u = Users::get($uid);                                            // АДАПТЕР
    if (empty($u->phone_verified_at)) vsaErr(409, 'PHONE_REQUIRED', 'Сначала подтвердите телефон в профиле');
    DB::transaction(function () use ($uid, $id) {
        $pdo = db();
        $rows = vsaLockOwn($pdo, $uid, [$id], ['closed']);
        if ((string)$rows[0][VSA_C_STATUS] !== VSA_ST_CLOSED) throw new VsaFail(409, 'BAD_STATUS');   // только снятое самим пользователем
        $exp = vsaUtcToMsk($rows[0][VSA_C_EXPIRE] ?? null);
        if (!vsaNoTerm($pdo, $id) && (!$exp || $exp <= nowMsk())) throw new VsaFail(409, 'TERM_ENDED');   // срок кончился — «Вернуть в поиск»
        vsaActiveCapCheck($uid, $id);                                  // потолок одновременно активных (Запуск, резюме) — без резерва лимита
        $pdo->prepare('UPDATE ' . VSA_T_ADS . ' SET ' . VSA_C_STATUS . ' = ? WHERE ' . VSA_C_ID . ' = ?')->execute([VSA_ST_ACTIVE, $id]);
    });
    vsaOk(['status' => 'active']);
}

function vsaNoTerm(PDO $pdo, int $id): bool {
    $st = $pdo->prepare('SELECT limit_key, placement_source FROM vs_listing_ext WHERE listing_id = ?');
    $st->execute([$id]);
    return vsaListingDays($st->fetch(PDO::FETCH_ASSOC) ?: null) === 0;
}
/** Потолок одновременно активных объявлений (ТЗ v7 3.2.3: «Запуск» — private_active_caps; резюме — 20). Лимит не резервирует. */
function vsaActiveCapCheck(int $uid, int $id): void {
    $u = Users::get($uid); $l = Listings::get($id); $k = resolveLimitKeys($l);          // ТЗ v7
    if (($k['limit_key'] ?? '') === 'rezyume') {
        if (countActiveListings($u, 'jobs_resume') >= 20) throw new VsaFail(409, 'RESUME_ACTIVE_CAP');
        return;
    }
    if (!isLaunch() || !empty($u->is_business_verified) || !empty($u->treat_as_business)) return;
    $cap = tariff("launch.private_active_caps.{$k['launch_group']}");
    if ($cap !== null && countActiveListings($u, $k['launch_group']) >= (int)$cap)
        throw new VsaFail(409, 'LAUNCH_ACTIVE_CAP', ['counter' => ['label' => 'Активно ' . (int)$cap . ' из ' . (int)$cap]]);
}

/* Автоактивация объявления (заготовка; правила: «автоматическое продление — в профиле», расходует лимит).
   Хранит выбор пользователя. Саму активацию делает cron (протокол, п. 9). Флаг lk_ads.autoactivate выключен. */
function vsaAutoactivate(int $uid, array $in): void {
    if (!vsaOn('lk_ads.autoactivate')) vsaErr(404, 'NOT_AVAILABLE');
    $id = vsaIds($in['id'] ?? null, false)[0];
    $on = !empty($in['on']);
    DB::transaction(function () use ($uid, $id, $on) {
        $pdo = db();
        vsaLockOwn($pdo, $uid, [$id], ['active']);
        $pdo->prepare('INSERT INTO vs_listing_autoactivate (listing_id, user_id, is_on) VALUES (?, ?, ?)
                       ON DUPLICATE KEY UPDATE is_on = VALUES(is_on)')->execute([$id, $uid, $on ? 1 : 0]);
    });
    vsaOk(['on' => $on]);
}

}   // function_exists('vsaList')

/** ХУК для модерации сайта: вызвать, когда модератор ОДОБРИЛ объявление (новое или после правки) — тем же PDO, внутри её транзакции.
    Подключение: require_once этого файла НЕ нужно — скопировать функцию в bootstrap (протокол, этап 4). */
if (!function_exists('vsaModPassed')) {
    function vsaModPassed(int $listingId, int $userId): void {
        db()->prepare('INSERT INTO vs_listing_mod_passed (listing_id, user_id, passed_at, seen_at) VALUES (?, ?, UTC_TIMESTAMP(), NULL)
                       ON DUPLICATE KEY UPDATE user_id = VALUES(user_id), passed_at = UTC_TIMESTAMP(), seen_at = NULL')->execute([$listingId, $userId]);
    }
}

/* ============================ раздача запросов ============================ */
set_exception_handler(function (Throwable $e) {
    if ($e instanceof VsaFail) vsaErr($e->http, $e->codeStr, $e->msg, $e->details);
    error_log('vsa: ' . $e->getMessage());
    vsaErr(500, 'SERVER', 'Не получилось, попробуйте ещё раз');
});

$uid = (int)(currentUserId() ?? 0);                                  // АДАПТЕР
if (!$uid) vsaErr(401, 'AUTH');
$path = trim((string)parse_url($_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH), '/');
$act  = basename($path) === 'my-ads' ? 'list' : basename($path);

if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    if ($act === 'list') vsaList($uid);
    if ($act === 'summary') vsaSummary($uid);
    vsaErr(404, 'NOT_FOUND');
}
if ($_SERVER['REQUEST_METHOD'] !== 'POST') vsaErr(405, 'METHOD');
if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vsaErr(403, 'CSRF');   // АДАПТЕР: механизм сайта
if (stripos((string)($_SERVER['CONTENT_TYPE'] ?? ''), 'application/json') !== 0) vsaErr(415, 'BAD_JSON');
if ((int)($_SERVER['CONTENT_LENGTH'] ?? 0) > 65536) vsaErr(413, 'TOO_BIG');
$raw = (string)file_get_contents('php://input', false, null, 0, 65537);
if (strlen($raw) > 65536) vsaErr(413, 'TOO_BIG');
$in = json_decode($raw, true, 32);
if (!is_array($in)) vsaErr(400, 'BAD_JSON');
if (in_array($act, ['close', 'delete', 'republish', 'reactivate', 'autoactivate', 'reserve', 'unreserve'], true)) vsaRate('my_ads_' . $act, $uid, $act === 'republish' ? 30 : 120, 3600);   // защита от накрутки и перебора

switch ($act) {
    case 'close':        vsaClose($uid, $in); break;
    case 'delete':       vsaDelete($uid, $in); break;
    case 'republish':    vsaRepublish($uid, $in); break;
    case 'reactivate':   vsaReactivate($uid, $in); break;
    case 'autoactivate': vsaAutoactivate($uid, $in); break;
    case 'mod-seen':     vsaModSeen($uid, $in); break;
    case 'reserve':      vsaReserve($uid, $in); break;
    case 'unreserve':    vsaUnreserve($uid, $in); break;
    default:             vsaErr(404, 'NOT_FOUND');
}
