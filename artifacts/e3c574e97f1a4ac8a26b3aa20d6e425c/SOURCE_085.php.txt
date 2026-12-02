<?php
/**
 * ВикСейл — ПАКЕТ 55 «Интернет-магазин ВикСейл». Библиотека магазина v1.0 (16.10.2026).
 * Строится ПОВЕРХ пакета 52 (_biz_lib.php): товары, остатки, акции, заказы, вопросы — таблицы vs_biz_*. Деньги — только ТЗ v7 / касса 26. ВикКойны в магазине не используются (решение Игоря 19.10).
 * ГЛАВНОЕ: цена, скидка, доставка, промокод, итог — считаются ТОЛЬКО здесь. С браузера приходят id, количества и коды выбора.
 * Остатки меняются только в транзакции с SELECT … FOR UPDATE (порядок блокировки — по product_id, wh_id: без взаимных блокировок).
 * Всё, что помечено «АДАПТЕР», — привязка к функциям сайта (разведка, протокол этап 0).
 */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
require_once __DIR__ . '/_biz_lib.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/shopmoney/VsShopMoney.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/shopmoney/VsShopMoney.php';   // АУДИТ-3 (О2): оплата товаров — через банк-партнёра «Денег магазина»; нет файла — оплата на сайте недоступна

if (!defined('VSS_T_CART')) {
    define('VSS_T_CHECKOUTS', 'vs_shop_checkouts');  define('VSS_T_CART', 'vs_shop_cart');
    define('VSS_T_VGROUPS', 'vs_shop_variant_groups'); define('VSS_T_VARS', 'vs_shop_variants');
    define('VSS_T_PCODES', 'vs_shop_promocodes');    define('VSS_T_PCUSES', 'vs_shop_promocode_uses');
    define('VSS_T_RET', 'vs_shop_returns');          define('VSS_T_RET_IT', 'vs_shop_return_items'); define('VSS_T_RET_LOG', 'vs_shop_return_log');
    define('VSS_T_REVLINK', 'vs_shop_review_links'); define('VSS_T_FOLLOW', 'vs_shop_follows'); define('VSS_T_WATCH', 'vs_shop_stock_watch');
    define('VSS_T_SECTIONS', 'vs_shop_sections');    define('VSS_T_WCODES', 'vs_shop_wallet_codes'); define('VSS_T_SSET', 'vs_shop_seller_settings');
    define('VSS_PER_PAGE', 24);
}

/* ------------------------------------------------------------------ ВЫКЛЮЧАТЕЛИ, ЭТАП, СРОКИ */
if (!function_exists('vssFlag')) {
    function vssFlag(string $k): bool { return vslOn('shop.' . $k); }
    /** Этап 3 (оплата через ВикСейл) — только если ВСЕ замки открыты. Иначе — этап 2 при любом значении флага. */
    function vssStage(): int {
        if (!vssFlag('pay_online')) return 2;
        if (!vslOn('integrations_goods_allowed')) return 2;                          // замок пакета 25 (LEGAL)
        if (!vssSetting('shop.rules_marked_at')) return 2;                           // отметка «Правила изменены» (только Владелец)
        try { if (!function_exists('vssmBankPick') || !vssmBankPick()) return 2; } catch (Throwable $e) { return 2; }   // АУДИТ-3 (О2): оплата товаров — ТОЛЬКО через банк-партнёра («Деньги магазина» 55), касса 26 не используется
        return 3;
    }
    function vssLimit(string $k): int {
        $def = ['confirm_hours'=>24, 'return_answer_days'=>5, 'unpaid_minutes'=>15, 'dispute_days'=>10, 'quality_return_days'=>7, 'defect_days'=>730];
        $v = (int)vsbTariff('shop_limits.' . $k, $def[$k] ?? 0);
        return $v > 0 ? $v : (int)($def[$k] ?? 0);
    }
    function vssSetting(string $k) { $v = vsbVal('SELECT v FROM ' . VSB_T_SETTINGS . ' WHERE k = ?', [$k]); return $v === null ? null : $v; }   // АДАПТЕР: vs_settings (k, v)
    function vssUid(): int { return (int)(function_exists('currentUserId') ? (currentUserId() ?? 0) : 0); }
    function vssNeedOn(): void { if (!vssFlag('enabled')) vslErr(404, 'SHOP_OFF'); }
}

/* ------------------------------------------------------------------ ШИФР ДАННЫХ ПОЛУЧАТЕЛЯ (152-ФЗ: в заказе — только шифр) */
if (!function_exists('vssEnc')) {
    function vssKey(): string {
        $k = (string)getenv('VS_SHOP_PD_KEY'); $raw = base64_decode($k, true);
        if ($raw === false || strlen($raw) !== SODIUM_CRYPTO_SECRETBOX_KEYBYTES) throw new VslFail(503, 'PD_KEY', [], 'Сервис временно недоступен');
        return $raw;
    }
    function vssEnc(array $d): string { $n = random_bytes(SODIUM_CRYPTO_SECRETBOX_NONCEBYTES); return $n . sodium_crypto_secretbox(json_encode($d, JSON_UNESCAPED_UNICODE), $n, vssKey()); }
    function vssDec(?string $b): array {
        if (!$b || strlen($b) <= SODIUM_CRYPTO_SECRETBOX_NONCEBYTES) return [];
        $p = sodium_crypto_secretbox_open(substr($b, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), substr($b, 0, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), vssKey());
        return $p === false ? [] : (json_decode($p, true) ?: []);
    }
    function vssShortName(string $name): string {   // «Анна Каренина» → «Анна К.» — для списков продавца и админки
        $p = preg_split('/\s+/u', trim($name)) ?: []; return mb_substr(($p[0] ?? 'Покупатель') . (isset($p[1]) ? ' ' . mb_substr($p[1], 0, 1) . '.' : ''), 0, 40);
    }
}

/* ------------------------------------------------------------------ ПРОДАВЕЦ: можно ли у него покупать */
if (!function_exists('vssSellerOk')) {
    /** Проверенный бизнес (52/47), компания не заблокирована, магазин включён, Оферта для продавцов принята. Кэш на запрос. */
    function vssSellerOk(int $cid): bool {
        static $c = [];
        if (isset($c[$cid])) return $c[$cid];
        $row = vsbRow('SELECT c.status, s.shop_on FROM ' . VSB_T_COMPANIES . ' c JOIN ' . VSS_T_SSET . ' s ON s.company_id = c.company_id WHERE c.company_id = ?', [$cid]);
        if (!$row || $row['status'] !== 'active' || !(int)$row['shop_on']) return $c[$cid] = false;
        $legal = vsbCompanyLegal($cid);
        return $c[$cid] = in_array((string)($legal['verify_status'] ?? ''), ['verified', 'fns_ok'], true);   // АДАПТЕР: статусы проверки 47/15
    }
    function vssSellerPublic(int $cid): array {
        $l = vsbCompanyLegal($cid); $r = vsbRating($cid) ?: ['avg'=>0, 'count'=>0]; $card = vsbBusinessCard($cid);
        $form = (string)($l['legal_form'] ?? '');
        return ['id'=>$cid, 'name'=>(string)($card['name'] ?? $l['name'] ?? ''), 'legal'=>(string)($l['name'] ?? ''), 'form'=>$form, 'inn'=>(string)($l['inn'] ?? ''),
                'ogrn'=>(string)($l['ogrn'] ?? ''), 'address'=>in_array($form, ['ООО', 'АО'], true) ? (string)($l['legal_address'] ?? '') : '',   // у ИП домашний адрес не показываем (вопрос 52-6)
                'verified'=>vssSellerOk($cid), 'rating'=>round((float)($r['avg'] ?? 0), 1), 'reviews'=>(int)($r['count'] ?? 0), 'url'=>vsbShopUrl($cid)];
    }
}

/* ------------------------------------------------------------------ ТОВАРЫ: цена, честная скидка, остаток, варианты */
if (!function_exists('vssProducts')) {
    /** Строки продаваемых товаров (активные, продавец в порядке). Чужое/закрытое — просто не возвращается (наружу — 404). */
    function vssProducts(array $pids): array {
        $pids = array_values(array_unique(array_filter(array_map('intval', $pids))));
        if (!$pids) return [];
        $out = [];
        foreach (vsbAll('SELECT id, company_id, sku, title, cat_id, description, price_kop, old_price_kop, attrs, listing_id, stock_tracked, created_at, brand_code, brand_name, brand_checked FROM ' . VSB_T_PRODUCTS .
                        " WHERE id IN (" . vsbIn($pids) . ") AND status = 'active' AND deleted_at IS NULL AND listing_id IS NOT NULL", $pids) as $r)
            if (vssSellerOk((int)$r['company_id'])) $out[(int)$r['id']] = $r;
        return $out;
    }
    /** Цена продажи и честная зачёркнутая: акция продавца (52) → цена акции, зачёркнута обычная; иначе old_price_kop, прошедший правило 14/60 при сохранении. */
    function vssPrices(array $rows): array {
        $by = []; foreach ($rows as $r) $by[(int)$r['company_id']][] = (int)$r['id'];
        $promo = []; foreach ($by as $cid => $ids) $promo += vsbPromoPrices($cid, $ids);
        $out = [];
        foreach ($rows as $r) {
            $id = (int)$r['id']; $base = (int)$r['price_kop'];
            if (isset($promo[$id])) { $price = $promo[$id]['price']; $old = $base; }
            else { $price = $base; $old = $r['old_price_kop'] !== null && (int)$r['old_price_kop'] > $base ? (int)$r['old_price_kop'] : null; }
            $out[$id] = ['price'=>$price, 'old'=>$old, 'disc'=>$old ? (int)round(($old - $price) / $old * 100) : 0];
        }
        return $out;
    }
    /** Доступно к заказу = сумма (qty − reserved) по живым складам. Без учёта остатков товар в магазине не продаётся (0). */
    function vssAvail(array $pids, bool $lock = false): array {
        $pids = array_values(array_unique(array_map('intval', $pids))); if (!$pids) return [];
        sort($pids);
        $rows = vsbAll('SELECT s.product_id, s.wh_id, s.qty, s.reserved FROM ' . VSB_T_STOCK . ' s JOIN ' . VSB_T_WH . ' w ON w.id = s.wh_id AND w.deleted_at IS NULL
                        WHERE s.product_id IN (' . vsbIn($pids) . ') ORDER BY s.product_id, s.wh_id' . ($lock ? ' FOR UPDATE' : ''), $pids);
        $out = array_fill_keys($pids, 0); $by = [];
        foreach ($rows as $r) { $a = max(0, (int)$r['qty'] - (int)$r['reserved']); $out[(int)$r['product_id']] += $a; $by[(int)$r['product_id']][] = ['wh'=>(int)$r['wh_id'], 'free'=>$a]; }
        return $lock ? ['total'=>$out, 'by'=>$by] : $out;
    }
    /** Варианты: product_id → [group_id, main, axes, color, hex, size]. Один запрос. */
    function vssVariantsOf(array $pids): array {
        if (!$pids) return [];
        $out = [];
        foreach (vsbAll('SELECT v.product_id, v.group_id, v.color, v.color_hex, v.size, g.main_product_id, g.axes FROM ' . VSS_T_VARS . ' v JOIN ' . VSS_T_VGROUPS . ' g ON g.id = v.group_id WHERE v.product_id IN (' . vsbIn($pids) . ')', $pids) as $r)
            $out[(int)$r['product_id']] = ['group'=>(int)$r['group_id'], 'main'=>(int)$r['main_product_id'], 'axes'=>json_decode((string)$r['axes'], true) ?: [], 'color'=>$r['color'], 'hex'=>$r['color_hex'], 'size'=>$r['size']];
        return $out;
    }
    function vssVariantLabel(?array $v): string {
        if (!$v) return ''; $p = [];
        foreach ($v['axes'] as $ax) { $k = $ax[0] ?? ''; if ($k === 'color' && $v['color']) $p[] = $v['color']; if ($k === 'size' && $v['size']) $p[] = $v['size']; }
        return implode(', ', $p);
    }
    function vssPhotos(array $pids, int $per = 5): array {
        if (!$pids) return [];
        $out = [];
        foreach (vsbAll('SELECT product_id, file FROM ' . VSB_T_PHOTOS . ' WHERE product_id IN (' . vsbIn($pids) . ') ORDER BY product_id, sort, id', $pids) as $r) {
            $id = (int)$r['product_id']; if (count($out[$id] ?? []) < $per) $out[$id][] = vsbPhotoUrl((string)$r['file']);
        }
        return $out;
    }
    function vssSlug(string $t): string { return class_exists('VsSeo') && method_exists('VsSeo', 'slug') ? (string)VsSeo::slug($t) : trim(preg_replace('/[^a-z0-9]+/', '-', strtolower((string)(function_exists('transliterator_transliterate') ? transliterator_transliterate('Russian-Latin/BGN; Any-Latin; Latin-ASCII', $t) : $t))) ?? '', '-'); }
    /** Карточки для ленты. Варианты сворачиваются в главный товар группы (минимальная цена группы). Только публичные поля. */
    function vssCards(array $pids, int $city = 0): array {
        $rows = vssProducts($pids); if (!$rows) return [];
        $vars = vssVariantsOf(array_keys($rows));
        $groups = []; foreach ($vars as $pid => $v) $groups[$v['group']][] = $pid;
        $all = array_keys($rows); foreach ($groups as $g) $all = array_merge($all, $g);
        $allRows = $rows + vssProducts(array_diff(array_unique(array_merge(...array_values($groups ?: [[]]))), array_keys($rows)));
        $price = vssPrices($allRows); $avail = vssAvail(array_keys($allRows)); $ph = vssPhotos(array_keys($rows), 3);
        $out = []; $seen = [];
        foreach ($pids as $pid) {
            $pid = (int)$pid; if (!isset($rows[$pid])) continue; $r = $rows[$pid];
            $v = $vars[$pid] ?? null; $main = $v ? $v['main'] : $pid; if (isset($seen[$main])) continue; $seen[$main] = 1;
            $mem = $v ? array_values(array_filter($groups[$v['group']], fn($x) => isset($allRows[$x]))) : [$pid];
            $min = null; $stock = 0; foreach ($mem as $m) { $stock += $avail[$m] ?? 0; if ($min === null || $price[$m]['price'] < $price[$min]['price']) $min = $m; }
            $mr = $allRows[$main] ?? $r; $rating = vssProductRating($main);
            $out[] = ['id'=>$main, 'slug'=>vssSlug((string)$mr['title']), 'title'=>(string)$mr['title'], 'price'=>vsbRub($price[$min]['price']), 'old'=>vsbRub($price[$min]['old']), 'disc'=>$price[$min]['disc'],
                      'imgs'=>$ph[$main] ?? ($ph[$pid] ?? []), 'rating'=>$rating['avg'], 'reviews_n'=>$rating['n'], 'seller_name'=>vssSellerPublic((int)$r['company_id'])['name'],
                      'stock'=>$stock, 'variants_n'=>count($mem), 'axis_t'=>$v ? mb_strtolower(implode(' и ', array_map(fn($a) => (string)($a[1] ?? ''), $v['axes']))) : '',
                      'dlv'=>vssDeliveryHint((int)$r['company_id']), 'cid'=>(int)$r['company_id'], 'brand_t'=>vssFlag('brands') ? (string)(vssBrandPublic($mr)['n'] ?? '') : ''];   // бренд (правка 18.10)
        }
        return $out;
    }
    /** Оценка товара — только из отзывов покупателей (связка 06 ↔ покупка), скрытые модератором не считаются. Оценка показывается при n ≥ 1. */
    function vssProductRating(int $mainPid): array {
        static $c = [];
        if (isset($c[$mainPid])) return $c[$mainPid];
        $ids = [$mainPid]; $g = vsbVal('SELECT group_id FROM ' . VSS_T_VARS . ' WHERE product_id = ?', [$mainPid]);
        if ($g) $ids = array_map('intval', array_column(vsbAll('SELECT product_id FROM ' . VSS_T_VARS . ' WHERE group_id = ?', [(int)$g]), 'product_id'));
        $r = vsbRow('SELECT COUNT(*) n, AVG(rating) a FROM ' . VSS_T_REVLINK . ' WHERE hidden = 0 AND product_id IN (' . vsbIn($ids) . ')', $ids);
        return $c[$mainPid] = ['n'=>(int)($r['n'] ?? 0), 'avg'=>$r && $r['a'] !== null ? round((float)$r['a'], 1) : 0];
    }
    function vssDeliveryHint(int $cid): string {
        $s = vssSellerSettings($cid); $d = vssWorkDate((int)$s['prep_days']);
        return 'Самовывоз ' . ($d === vssWorkDate(1) && (int)$s['prep_days'] <= 1 ? 'завтра' : 'с ' . vssDateRu($d));
    }
    function vssSellerSettings(int $cid): array {
        static $c = [];
        return $c[$cid] ??= (vsbRow('SELECT * FROM ' . VSS_T_SSET . ' WHERE company_id = ?', [$cid]) ?: ['company_id'=>$cid, 'shop_on'=>0, 'prep_days'=>1, 'courier_on'=>0, 'courier_kop'=>0, 'courier_free_from_kop'=>null, 'courier_days'=>1, 'courier_cities'=>'', 'pay_direct'=>1, 'pay_on_receipt'=>1]);
    }
    /** Дата через N рабочих дней (по Москве; воскресенье пропускаем). Праздники — АДАПТЕР siteHolidays(), если есть. */
    function vssWorkDate(int $days): string {
        $d = new DateTimeImmutable('now', new DateTimeZone('Europe/Moscow')); $hol = function_exists('siteHolidays') ? (array)siteHolidays() : [];
        $n = max(0, $days);
        while ($n > 0) { $d = $d->modify('+1 day'); if ($d->format('N') !== '7' && !in_array($d->format('Y-m-d'), $hol, true)) $n--; }
        return $d->format('Y-m-d');
    }
    function vssDateRu(string $ymd): string { $m = ['января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря']; $t = strtotime($ymd); return (int)date('j', $t) . ' ' . $m[(int)date('n', $t) - 1]; }
}

if (!function_exists('vssSectionCats')) {
/** Категории сайта для раздела витрины: свои + подразделов; если пусто — ближайшего родителя. Раздел виден, только если включён его раздел 1-го уровня. */
function vssSectionCats(string $slug): ?array {
    $s = vsbRow('SELECT id, parent_id, level FROM ' . VSS_T_SECTIONS . ' WHERE slug = ?', [$slug]); if (!$s) return null;
    $chain = [$s]; $x = $s; for ($i = 0; $i < 3 && (int)$x['parent_id']; $i++) { $x = vsbRow('SELECT id, parent_id, level, is_on FROM ' . VSS_T_SECTIONS . ' WHERE id = ?', [(int)$x['parent_id']]); if (!$x) return null; $chain[] = $x; }
    $root = end($chain); if (!(int)vsbVal('SELECT is_on FROM ' . VSS_T_SECTIONS . ' WHERE id = ?', [(int)$root['id']])) return null;
    $ids = [(int)$s['id']]; $all = $ids;
    for ($i = 0; $i < 3 && $ids; $i++) { $ids = array_map('intval', array_column(vsbAll('SELECT id FROM ' . VSS_T_SECTIONS . ' WHERE parent_id IN (' . vsbIn($ids) . ')', $ids), 'id')); $all = array_merge($all, $ids); }
    $read = function (array $ids): array { $c = []; foreach (vsbAll('SELECT site_cat_ids FROM ' . VSS_T_SECTIONS . ' WHERE id IN (' . vsbIn($ids) . ')', $ids) as $r) foreach ((array)json_decode((string)$r['site_cat_ids'], true) as $v) if (is_int($v) || ctype_digit((string)$v)) $c[(int)$v] = 1; return array_keys($c); };
    $cats = $read($all);
    foreach (array_slice($chain, 1) as $p) { if ($cats) break; $cats = $read([(int)$p['id']]); }
    return $cats;
}
}

/* ------------------------------------------------------------------ ДОСТАВКА, ОПЛАТА, ПРОМОКОД */
if (!function_exists('vssDeliveryOptions')) {
    /** Варианты получения у продавца. Цена и срок — от продавца / службы (25). Возврат: [code => [...]] в порядке показа. */
    function vssDeliveryOptions(int $cid, int $itemsKop, string $city): array {
        $s = vssSellerSettings($cid); $o = [];
        $pts = vsbAll('SELECT id, title, address, hours FROM ' . VSB_T_WH . ' WHERE company_id = ? AND pickup = 1 AND deleted_at IS NULL ORDER BY id LIMIT 20', [$cid]);
        if ($pts) $o['pickup'] = ['code'=>'pickup', 'title'=>'Самовывоз из точки продавца', 'price'=>0, 'wh_id'=>(int)$pts[0]['id'], 'where'=>vslText((string)$pts[0]['address'], 200) . ($pts[0]['hours'] ? ', ' . vslText((string)$pts[0]['hours'], 60) : ''), 'date'=>vssWorkDate((int)$s['prep_days'])];
        if ((int)$s['courier_on']) {
            $cities = array_filter(array_map('trim', explode(',', mb_strtolower((string)$s['courier_cities']))));
            if (!$cities || in_array(mb_strtolower($city), $cities, true)) {
                $free = $s['courier_free_from_kop'] !== null && $itemsKop >= (int)$s['courier_free_from_kop'];
                $o['courier'] = ['code'=>'courier', 'title'=>'Курьер продавца', 'price'=>$free ? 0 : (int)$s['courier_kop'], 'where'=>'по городу, до двери', 'date'=>vssWorkDate((int)$s['prep_days'] + (int)$s['courier_days'])];
            }
        }
        if (vssFlag('delivery_services') && vslOn('goods_delivery')) {
            $q = function_exists('vssServiceQuote') ? vssServiceQuote($cid, $itemsKop, $city) : null;    // АДАПТЕР к провайдерам пакета 25 (quote/pickupPoints)
            if ($q) $o['service'] = ['code'=>'service', 'title'=>'Пункт выдачи службы доставки', 'price'=>(int)$q['price_kop'], 'where'=>vslText((string)$q['where'], 200), 'date'=>(string)$q['date'], 'provider'=>(string)$q['code']];
        } else $o['service'] = ['code'=>'service', 'title'=>'Пункт выдачи службы доставки', 'soon'=>true, 'note'=>'Службы доставки подключаются — сообщим, когда заработают'];
        return $o;
    }
    function vssPayOptions(int $cid): array {
        $s = vssSellerSettings($cid); $o = [];
        if (vssStage() === 3) $o['online'] = ['code'=>'online', 'title'=>'Картой или СБП на сайте', 'note'=>'Через банк-партнёр ВикСейл: деньги продавцу — после получения заказа, чек придёт на почту'];
        if ((int)$s['pay_on_receipt']) $o['on_receipt'] = ['code'=>'on_receipt', 'title'=>'При получении', 'note'=>'Наличными или картой — продавцу, когда заберёте заказ'];
        if ((int)$s['pay_direct']) $o['direct'] = ['code'=>'direct', 'title'=>'По счёту продавца', 'note'=>'Продавец пришлёт счёт на реквизиты компании — только безналичный перевод на расчётный счёт'];
        if (vssStage() !== 3) $o['online'] = ['code'=>'online', 'title'=>'Картой или СБП на сайте', 'soon'=>true, 'note'=>'Оплата на сайте пока недоступна: банк-партнёр ВикСейл ещё не подключён. Выберите оплату при получении или по счёту продавца'];
        return $o;
    }
    /** Промокод магазина: проверка без записи (запись использования — в checkout под FOR UPDATE). */
    function vssPromoCheck(int $cid, string $code, int $sumKop, int $uid, bool $lock = false): array {
        $code = mb_strtoupper(preg_replace('/[^A-Za-z0-9А-Яа-яЁё-]/u', '', $code) ?? ''); if ($code === '' || mb_strlen($code) > 20) return ['ok'=>false, 'msg'=>'Такого промокода у этого продавца нет'];
        if (!vssFlag('promo_codes')) return ['ok'=>false, 'msg'=>'Промокоды сейчас не принимаются'];
        $p = vsbRow('SELECT * FROM ' . VSS_T_PCODES . " WHERE company_id = ? AND code = ? AND status = 'active'" . ($lock ? ' FOR UPDATE' : ''), [$cid, $code]);
        if (!$p || strtotime($p['starts_at'] . ' UTC') > time() || strtotime($p['ends_at'] . ' UTC') <= time()) return ['ok'=>false, 'msg'=>'Такого промокода у этого продавца нет или срок его действия прошёл'];
        if ($p['uses_limit'] !== null && (int)$p['uses'] >= (int)$p['uses_limit']) return ['ok'=>false, 'msg'=>'Промокод больше не действует'];
        if ($uid && (int)vsbVal('SELECT COUNT(*) FROM ' . VSS_T_PCUSES . ' u JOIN ' . VSB_T_ORDERS . " o ON o.id = u.order_id AND o.status <> 'cancelled' WHERE u.promocode_id = ? AND u.user_id = ?" . ($lock ? ' FOR UPDATE' : ''), [(int)$p['id'], $uid]) >= (int)$p['per_user'])   /* АУДИТ 19-10 — исправлено: при оформлении — блокирующее чтение (видит параллельный заказ), per_user не обойти двумя вкладками */
            return ['ok'=>false, 'msg'=>'Вы уже использовали этот промокод'];
        if ($sumKop < (int)$p['min_total_kop']) return ['ok'=>false, 'msg'=>'Промокод действует от ' . number_format((int)$p['min_total_kop'] / 100, 0, ',', ' ') . ' ₽ у этого продавца'];
        $minus = $p['kind'] === 'percent' ? (int)round($sumKop * min(50, (int)$p['value']) / 100) : min((int)$p['value'], $sumKop);
        return ['ok'=>true, 'id'=>(int)$p['id'], 'minus'=>$minus, 'msg'=>'Промокод ' . $code . ' применён: −' . number_format($minus / 100, 0, ',', ' ') . ' ₽'];
    }
}

/* ------------------------------------------------------------------ КОРЗИНА И РАСЧЁТ (quote) — ОДНА функция для показа и для оформления */
if (!function_exists('vssQuote')) {
    /**
     * $items: [['pid'=>, 'qty'=>, 'on'=>bool, 'seen'=>коп|null]]; $sel: [cid => ['delivery'=>код, 'pay'=>код, 'promo'=>код]] — от клиента, только коды.
     * Возврат — то, что видит покупатель, + служебное '_lines' для оформления (не отдавать наружу).
     */
    function vssQuote(int $uid, array $items, array $sel, string $city): array {
        $pids = array_map(fn($i) => (int)$i['pid'], $items);
        $rows = vssProducts($pids); $price = vssPrices($rows); $avail = vssAvail(array_keys($rows)); $vars = vssVariantsOf(array_keys($rows)); $ph = vssPhotos(array_keys($rows), 1);
        $by = []; $changed = '';
        foreach ($items as $i) {
            $pid = (int)$i['pid']; if (!isset($rows[$pid])) { $changed = 'Часть товаров больше не продаётся — мы убрали их из расчёта.'; continue; }
            $r = $rows[$pid]; $cid = (int)$r['company_id']; $st = $avail[$pid] ?? 0; $qty = max(1, min(999, (int)$i['qty']));
            if ($st > 0 && $qty > $st) { $qty = $st; $changed = 'Часть товаров есть в меньшем количестве — мы поправили количество.'; }
            $p = $price[$pid]; $v = $vars[$pid] ?? null; $seen = isset($i['seen']) && $i['seen'] !== null ? (int)$i['seen'] : null;
            $by[$cid][] = ['pid'=>$pid, 'group_id'=>$v ? $v['main'] : $pid, 'title'=>(string)$r['title'], 'variant'=>vssVariantLabel($v), 'img'=>$ph[$pid][0] ?? '',
                           'price_kop'=>$p['price'], 'old_kop'=>$p['old'], 'qty'=>$qty, 'stock'=>$st, 'on'=>!empty($i['on']) && $st > 0,
                           'price_changed'=>$seen !== null && $seen !== $p['price'], 'price_was_kop'=>$seen];
        }
        $T = ['n'=>0, 'items_full'=>0, 'disc'=>0, 'promo'=>0, 'delivery'=>0, 'total'=>0]; $groups = [];
        foreach ($by as $cid => $lines) {
            $s = $sel[$cid] ?? []; $sum = 0; $full = 0; $n = 0;
            foreach ($lines as $l) if ($l['on']) { $sum += $l['price_kop'] * $l['qty']; $full += ($l['old_kop'] ?? $l['price_kop']) * $l['qty']; $n += $l['qty']; }
            $dl = vssDeliveryOptions($cid, $sum, $city); $po = vssPayOptions($cid);
            $dk = isset($s['delivery'], $dl[$s['delivery']]) && empty($dl[$s['delivery']]['soon']) ? $s['delivery'] : (array_key_first(array_filter($dl, fn($x) => empty($x['soon']))) ?? '');
            $pk = isset($s['pay'], $po[$s['pay']]) && empty($po[$s['pay']]['soon']) ? $s['pay'] : (array_key_first(array_filter($po, fn($x) => empty($x['soon']))) ?? '');
            $pm = null; $minus = 0;
            if (!empty($s['promo']) && is_string($s['promo'])) { $pm = vssPromoCheck($cid, $s['promo'], $sum, $uid); $minus = $pm['ok'] ? $pm['minus'] : 0; }
            $dp = $n && $dk ? (int)$dl[$dk]['price'] : 0; $tot = max(0, $sum - $minus) + $dp;
            $T['n'] += $n; $T['items_full'] += $full; $T['disc'] += $full - $sum; $T['promo'] += $minus; $T['delivery'] += $dp; $T['total'] += $tot;
            $groups[] = ['cid'=>$cid, 'seller'=>vssSellerPublic($cid), 'items'=>array_map(fn($l) => ['pid'=>$l['pid'], 'group_id'=>$l['group_id'], 'title'=>$l['title'], 'variant'=>$l['variant'], 'img'=>$l['img'],
                         'price'=>vsbRub($l['price_kop']), 'old'=>vsbRub($l['old_kop']), 'qty'=>$l['qty'], 'stock'=>$l['stock'], 'on'=>$l['on'], 'price_changed'=>$l['price_changed'], 'price_was'=>vsbRub($l['price_was_kop'])], $lines),
                         'delivery_opts'=>array_values(array_map(fn($d) => array_merge(array_diff_key($d, ['wh_id'=>1, 'provider'=>1]), isset($d['price']) ? ['price'=>vsbRub($d['price'])] : []), $dl)),
                         'pay_opts'=>array_values($po), 'delivery'=>$dk, 'pay'=>$pk, 'promo'=>$pm ? ['ok'=>$pm['ok'], 'msg'=>$pm['msg']] : null, 'total'=>vsbRub($tot),
                         '_lines'=>$lines, '_sum'=>$sum, '_full'=>$full, '_minus'=>$minus, '_promo_id'=>$pm['id'] ?? null, '_dlv'=>$dk ? $dl[$dk] : null, '_dp'=>$dp, '_tot'=>$tot, '_pay'=>$pk];
        }
        $out = ['groups'=>$groups, 'totals'=>(['n'=>$T['n'], 'items_full'=>vsbRub($T['items_full']), 'disc'=>vsbRub($T['disc']), 'promo'=>vsbRub($T['promo']), 'delivery'=>vsbRub($T['delivery']), 'total'=>vsbRub($T['total'])]),
                'stage'=>vssStage(), 'changed'=>$changed, '_total_kop'=>$T['total']];
        $out['quote_id'] = substr(hash('sha256', json_encode([$T, array_map(fn($g) => [$g['cid'], $g['delivery'], $g['pay'], $g['_minus']], $groups)])), 0, 16);
        return $out;
    }
    /** Убрать служебные поля перед отдачей наружу. */
    function vssQuotePublic(array $q): array {
        foreach ($q['groups'] as &$g) foreach (array_keys($g) as $k) if ($k[0] === '_') unset($g[$k]);
        unset($q['_total_kop']); return $q;
    }
    function vssCartItems(int $uid): array {
        return array_map(fn($r) => ['pid'=>(int)$r['product_id'], 'qty'=>(int)$r['qty'], 'on'=>(bool)$r['is_on'], 'seen'=>$r['seen_price_kop'] !== null ? (int)$r['seen_price_kop'] : null],
                         vsbAll('SELECT product_id, qty, is_on, seen_price_kop FROM ' . VSS_T_CART . ' WHERE user_id = ? ORDER BY added_at LIMIT 200', [$uid]));
    }
}

/* ------------------------------------------------------------------ ОФОРМЛЕНИЕ: резерв остатков, заказы по продавцам, согласие (49), идемпотентность */
if (!function_exists('vssCheckout')) {
    function vssCheckout(int $uid, array $in, string $idem): array {
        if (!preg_match('/^[a-f0-9]{32}$/', $idem)) throw new VslFail(400, 'IDEMPOTENCY_KEY');
        if (($in['agree'] ?? null) !== true) throw new VslFail(422, 'CONSENT_REQUIRED');
        $name = vslText($in['receiver']['name'] ?? '', 60); if (mb_strlen($name) < 2) throw new VslFail(422, 'BAD_INPUT', ['field'=>'name']);
        $comment = vslText($in['comment'] ?? '', 300, true); $city = vslText($in['city'] ?? '', 60);
        $sel = vssSelClean($in['sel'] ?? []); $expect = (int)round(((float)($in['expect_total'] ?? -1)) * 100);
        $contacts = vsbUserContacts($uid); $phone = (string)($contacts['phone'] ?? '');
        if ($phone === '') throw new VslFail(409, 'PHONE_REQUIRED');
        $hash = hash('sha256', json_encode([$sel, $name, $comment, $expect]));
        // 1) ключ идемпотентности: повтор → тот же ответ; тот же ключ с другим телом → 409
        $prev = vsbRow('SELECT id, req_hash, status, result_json FROM ' . VSS_T_CHECKOUTS . ' WHERE buyer_user_id = ? AND idem_key = ?', [$uid, $idem]);
        if ($prev) {
            if (!hash_equals((string)$prev['req_hash'], $hash)) throw new VslFail(409, 'IDEMPOTENCY_MISMATCH');
            if ($prev['result_json']) return json_decode((string)$prev['result_json'], true);
            throw new VslFail(409, 'IN_PROGRESS');
        }
        vslRate('shop_checkout', $uid, 20, 3600);
        $terms = function_exists('vscDocVersion') ? vscDocVersion('shop-terms') : '';                 // редакция «Условий покупки» (49)
        return vsbTx(function () use ($uid, $idem, $hash, $sel, $name, $comment, $city, $phone, $expect, $terms) {
            try { vsbExec('INSERT INTO ' . VSS_T_CHECKOUTS . ' (buyer_user_id, idem_key, req_hash, terms_version) VALUES (?, ?, ?, ?)', [$uid, $idem, $hash, $terms]); }
            catch (PDOException $e) { throw new VslFail(409, 'IN_PROGRESS'); }                       // параллельный дубль с тем же ключом
            $chk = vsbLastId();
            $cart = array_values(array_filter(vssCartItems($uid), fn($i) => $i['on']));
            if (!$cart) throw new VslFail(422, 'EMPTY');
            // 2) остатки под замком (порядок product_id, wh_id), затем расчёт — цены и наличие на момент блокировки
            $lock = vssAvail(array_column($cart, 'pid'), true);
            $q = vssQuote($uid, vssCartItems($uid), $sel, $city);
            foreach ($cart as $c) if (($lock['total'][$c['pid']] ?? 0) < $c['qty']) throw new VslFail(409, 'STOCK', ['quote'=>vssQuotePublic($q)]);
            if ($q['_total_kop'] !== $expect) throw new VslFail(409, 'PRICE_CHANGED', ['quote'=>vssQuotePublic($q)], 'Цена или доставка изменились');
            $stage = vssStage(); $orders = []; $needPay = false;
            $consent = function_exists('vscLog') ? vscLog($uid, 'shop_terms', 'given', ['via'=>'checkout', 'checkout_id'=>$chk], $terms) : 0;   // архив согласий 49
            foreach ($q['groups'] as $g) {
                $lines = array_values(array_filter($g['_lines'], fn($l) => $l['on'])); if (!$lines) continue;
                if (!$g['_dlv'] || !$g['_pay']) throw new VslFail(422, 'BAD_INPUT', ['field'=>'delivery']);
                if ($g['_pay'] === 'online' && $stage !== 3) throw new VslFail(409, 'STAGE_OFF');           // обход этапа 3 с клиента — отказ
                $promoId = null; $minus = 0;
                if ($g['_promo_id']) { $pc = vssPromoCheck($g['cid'], (string)($sel[$g['cid']]['promo'] ?? ''), $g['_sum'], $uid, true); if ($pc['ok']) { $promoId = $pc['id']; $minus = $pc['minus']; } }
                $online = $g['_pay'] === 'online'; $needPay = $needPay || $online;
                $num = vssOrderNumber();
                vsbExec('INSERT INTO ' . VSB_T_ORDERS . ' (company_id, checkout_id, number, buyer_user_id, buyer_short, receiver_enc, total_kop, items_kop, full_kop, promo_kop, delivery_kop, promo_id, wh_id, delivery, delivery_code, date_get, pay, pay_status, status, comment, deadline_at, pay_until, consent_id)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP() + INTERVAL ? HOUR, ' . ($online ? 'UTC_TIMESTAMP() + INTERVAL ' . vssLimit('unpaid_minutes') . ' MINUTE' : 'NULL') . ', ?)',
                         [$g['cid'], $chk, $num, $uid, vssShortName($name), vssEnc(['name'=>$name, 'phone'=>$phone, 'city'=>$city]), max(0, $g['_sum'] - $minus) + $g['_dp'], $g['_sum'], $g['_full'], $minus, $g['_dp'], $promoId,
                          $g['_dlv']['wh_id'] ?? null, $g['_dlv']['code'], $g['_dlv']['provider'] ?? null, $g['_dlv']['date'] ?? null, $g['_pay'], $online ? 'pending' : 'none', $online ? 'awaiting_payment' : 'new', $comment ?: null, vssLimit('confirm_hours'), $consent ?: null]);
                $oid = vsbLastId();
                foreach ($lines as $l) {
                    $wh = vssReserve($l['pid'], $l['qty'], $lock['by'][$l['pid']] ?? [], $g['_dlv']['wh_id'] ?? null);
                    vsbExec('INSERT INTO ' . VSB_T_ORDER_IT . ' (order_id, company_id, product_id, title, variant, qty, wh_id, price_kop, old_price_kop) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                            [$oid, $g['cid'], $l['pid'], $l['title'], $l['variant'] ?: null, $l['qty'], $wh, $l['price_kop'], $l['old_kop']]);
                }
                if ($promoId) { vsbExec('INSERT INTO ' . VSS_T_PCUSES . ' (promocode_id, user_id, order_id) VALUES (?, ?, ?)', [$promoId, $uid, $oid]); vsbExec('UPDATE ' . VSS_T_PCODES . ' SET uses = uses + 1 WHERE id = ?', [$promoId]); }
                $orders[] = ['id'=>$oid, 'number'=>$num, 'cid'=>$g['cid']];
            }
            vsbExec('DELETE FROM ' . VSS_T_CART . ' WHERE user_id = ? AND is_on = 1', [$uid]);
            $res = ['checkout_id'=>$chk, 'orders'=>array_map(fn($o) => ['id'=>$o['id'], 'number'=>$o['number']], $orders), 'pay'=>['need'=>$needPay && $stage === 3]];
            vsbExec('UPDATE ' . VSS_T_CHECKOUTS . ' SET result_json = ?, total_kop = ? WHERE id = ?', [json_encode($res, JSON_UNESCAPED_UNICODE), $q['_total_kop'], $chk]);
            vssAfterCommit(function () use ($orders, $uid) {                                           // уведомления — после фиксации
                foreach ($orders as $o) { vsbNotify($o['cid'], 'shop_order_new', ['order_id'=>$o['id'], 'number'=>$o['number']]); vsbAudit($o['cid'], $uid, 'shop_order_new', ['order'=>$o['id']]); }
                vsbNotify($uid, 'shop_order_created', ['orders'=>array_column($orders, 'number')]);
            });
            return $res;
        });
    }
    /** Резерв: сначала выбранная точка самовывоза, затем остальные склады. Строки уже под FOR UPDATE. */
    function vssReserve(int $pid, int $qty, array $whs, ?int $prefer): ?int {
        usort($whs, fn($a, $b) => ($b['wh'] === $prefer) <=> ($a['wh'] === $prefer)); $first = null;
        foreach ($whs as $w) { if ($qty <= 0) break; $take = min($qty, $w['free']); if ($take <= 0) continue;
            if (vsbExec('UPDATE ' . VSB_T_STOCK . ' SET reserved = reserved + ? WHERE product_id = ? AND wh_id = ? AND qty - reserved >= ?', [$take, $pid, $w['wh'], $take]) !== 1) throw new VslFail(409, 'STOCK');   // АУДИТ 19-10 — исправлено: остаток успел уйти в параллельный заказ — не продаём больше, чем есть
            $first ??= $w['wh']; $qty -= $take; }
        if ($qty > 0) throw new VslFail(409, 'STOCK');
        return $first;
    }
    /** Снять резерв (отмена) или списать (выдан). $final=true — товар ушёл покупателю: qty и reserved уменьшаются. */
    function vssRelease(int $orderId, bool $final): void {
        $items = vsbAll('SELECT product_id, qty, wh_id FROM ' . VSB_T_ORDER_IT . ' WHERE order_id = ? ORDER BY product_id', [$orderId]);
        foreach ($items as $i) {
            if (!$i['product_id'] || !$i['wh_id']) continue;
            vsbRow('SELECT qty FROM ' . VSB_T_STOCK . ' WHERE product_id = ? AND wh_id = ? FOR UPDATE', [(int)$i['product_id'], (int)$i['wh_id']]);
            vsbExec('UPDATE ' . VSB_T_STOCK . ' SET reserved = GREATEST(0, CAST(reserved AS SIGNED) - ?)' . ($final ? ', qty = GREATEST(0, CAST(qty AS SIGNED) - ?)' : '') . ' WHERE product_id = ? AND wh_id = ?',
                    $final ? [(int)$i['qty'], (int)$i['qty'], (int)$i['product_id'], (int)$i['wh_id']] : [(int)$i['qty'], (int)$i['product_id'], (int)$i['wh_id']]);
        }
    }
    function vssOrderNumber(): string { for ($i = 0; $i < 5; $i++) { $n = 'VS-' . gmdate('ymd') . '-' . str_pad((string)random_int(0, 99999), 5, '0', STR_PAD_LEFT); if (!vsbVal('SELECT 1 FROM ' . VSB_T_ORDERS . ' WHERE number = ?', [$n])) return $n; } throw new VslFail(500, 'SERVER'); }
    /** Выбор покупателя: только известные коды, id продавца — числа. */
    function vssSelClean($sel): array {
        $out = []; if (!is_array($sel)) return $out;
        foreach (array_slice($sel, 0, 30, true) as $cid => $s) {
            if (!ctype_digit((string)$cid) || !is_array($s)) continue;
            $out[(int)$cid] = ['delivery'=>in_array($s['delivery'] ?? '', ['pickup', 'courier', 'service'], true) ? $s['delivery'] : '', 'pay'=>in_array($s['pay'] ?? '', ['on_receipt', 'direct', 'online'], true) ? $s['pay'] : '',
                               'promo'=>is_string($s['promo'] ?? null) ? mb_substr($s['promo'], 0, 20) : ''];
        }
        return $out;
    }
    /** Действия после фиксации транзакции (уведомления, письма). АДАПТЕР: DB::afterCommit, если есть. */
    function vssAfterCommit(callable $f): void { if (class_exists('DB') && method_exists('DB', 'afterCommit')) DB::afterCommit($f); else register_shutdown_function($f); }
}

/* ------------------------------------------------------------------ ЗАКАЗЫ ПОКУПАТЕЛЯ, СТАТУСЫ, ВОЗВРАТЫ */
if (!function_exists('vssBuyerOrder')) {
    /** Заказ ТОЛЬКО этого покупателя (IDOR: чужой → 404). $lock — внутри транзакции. */
    function vssBuyerOrder(int $uid, int $id, bool $lock = false): array {
        $o = vsbRow('SELECT * FROM ' . VSB_T_ORDERS . ' WHERE id = ? AND buyer_user_id = ?' . ($lock ? ' FOR UPDATE' : ''), [$id, $uid]);
        if (!$o) throw new VslFail(404, 'NOT_FOUND'); return $o;
    }
    /** Продавец отметил статус (вызывать из 52 vsbA_order_status ВНУТРИ его транзакции — правка 52, протокол этап 5). */
    function vssOnSellerStatus(int $cid, int $orderId, string $from, string $to): void {
        if ($to === 'cancelled' && $from !== 'cancelled') { vssRelease($orderId, false); vsbExec('UPDATE ' . VSB_T_ORDERS . " SET cancelled_by = 'seller' WHERE id = ? AND company_id = ?", [$orderId, $cid]); }
        if ($to === 'confirmed') vsbExec('UPDATE ' . VSB_T_ORDERS . ' SET confirmed_at = UTC_TIMESTAMP() WHERE id = ? AND company_id = ?', [$orderId, $cid]);
        if ($to === 'done' && $from !== 'done') { vssRelease($orderId, true); vsbExec('UPDATE ' . VSB_T_ORDERS . ' SET received_at = UTC_TIMESTAMP() WHERE id = ? AND company_id = ?', [$orderId, $cid]); }
    }
    /** Сумма к возврату по позиции — по снимку цены заказа, промокод — пропорционально (доставка не возвращается за товар надлежащего качества). */
    function vssRefundKop(array $o, array $item, int $qty, string $reason): int {
        $base = (int)$item['price_kop'] * $qty; $share = (int)$o['items_kop'] > 0 ? (int)round((int)$o['promo_kop'] * $base / (int)$o['items_kop']) : 0;
        $sum = $base - $share;
        if (in_array($reason, ['defect', 'wrong', 'damaged'], true) && (int)vsbVal('SELECT COUNT(*) FROM ' . VSB_T_ORDER_IT . ' WHERE order_id = ?', [(int)$o['id']]) === 1) $sum += (int)$o['delivery_kop'];
        return max(0, $sum);
    }
    function vssReturnNumber(): string { return 'R-' . gmdate('ymd') . '-' . str_pad((string)random_int(0, 99999), 5, '0', STR_PAD_LEFT); }
    function vssReturnLog(int $rid, string $kind, int $actor, string $action, string $text = ''): void {
        vsbExec('INSERT INTO ' . VSS_T_RET_LOG . ' (return_id, actor_kind, actor_id, action, text) VALUES (?, ?, ?, ?, ?)', [$rid, $kind, $actor, $action, $text !== '' ? mb_substr($text, 0, 1000) : null]);
    }
}

/* ------------------------------------------------------------------ АНТИНАКРУТКА ОТЗЫВОВ (баллы признаков; решение — модератор) */
if (!function_exists('vssFraudScore')) {
    function vssFraudScore(int $buyerUid, int $cid, string $text): int {
        $s = 0;
        if (vsbVal('SELECT 1 FROM ' . VSB_T_MEMBERS . " WHERE company_id = ? AND user_id = ? AND status = 'active'", [$cid, $buyerUid])) $s += 100;   // сотрудник продавца
        if (function_exists('vsSameDeviceOrNet') && vsSameDeviceOrNet($buyerUid, $cid)) $s += 50;                                              // АДАПТЕР: антифрод сайта (ТЗ 3.13)
        $n = (int)vsbVal('SELECT COUNT(*) FROM ' . VSS_T_REVLINK . ' WHERE company_id = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR', [$cid]); if ($n >= 4) $s += 30;
        $acc = function_exists('userCreatedAt') ? strtotime((string)userCreatedAt($buyerUid)) : 0; if ($acc && time() - $acc < 7 * 86400) $s += 20;
        return min(100, $s);
    }
}

/* ------------------------------------------------------------------ БРЕНД ТОВАРА (правка 18.10, решение Игоря)
 * Бренд — из справочников пакета 48 (brands_electronics / brands_fashion / brands_other, файлы content/dict/<имя>.json, их же отдаёт /api/v7/dict).
 * vs_biz_products: brand_code — код из справочника ([a-z0-9_-]{1,60}) или NULL; brand_name — название (снимок из справочника или «свой бренд» продавца);
 * brand_checked — 1: из справочника или принят модератором; 0: «свой бренд», не из справочника, ждёт проверки (покупателям не показывается).
 * Миграция — sql/shop_brand_install.sql, откат — sql/shop_brand_rollback.sql. Выключатель — flags.shop.brands. */
if (!function_exists('vssBrandIndex')) {
    if (!defined('VSS_BRAND_RE')) define('VSS_BRAND_RE', '/^[a-z0-9_-]{1,60}$/');
    function vssBrandDictNames(): array { return ['brands_electronics', 'brands_fashion', 'brands_other']; }
    /** Все бренды справочников: код → ['n'=>название, 'd'=>справочник, 'k'=>[группы]]. Кэш на запрос (+ APCu на час, ключ — по дате файлов). Нет файлов — []. */
    function vssBrandIndex(): array {
        static $idx = null; if ($idx !== null) return $idx;
        $dir = function_exists('vehDir') ? (string)vehDir('dict') : rtrim((string)($_SERVER['DOCUMENT_ROOT'] ?? ''), '/') . '/content/dict';   // АДАПТЕР: папка справочников пакета 48
        $files = []; $sig = '';
        foreach (vssBrandDictNames() as $d) { $f = $dir . '/' . $d . '.json'; $files[$d] = $f; $sig .= $d . ':' . (is_file($f) ? (int)filemtime($f) : 0) . ';'; }
        $ck = 'vss_brand_idx_' . md5($sig);
        if (function_exists('apcu_fetch')) { $ok = false; $c = apcu_fetch($ck, $ok); if ($ok && is_array($c)) return $idx = $c; }
        $idx = [];
        foreach ($files as $d => $f) {
            if (!is_file($f) || filesize($f) > 4194304) continue;
            $j = json_decode((string)file_get_contents($f), true); if (!is_array($j) || !is_array($j['items'] ?? null)) continue;
            foreach ($j['items'] as $it) {
                if (!is_array($it)) continue;
                $id = (string)($it['id'] ?? ''); $n = trim((string)($it['n'] ?? ''));
                if (!preg_match(VSS_BRAND_RE, $id) || $n === '' || isset($idx[$id])) continue;   // один код в двух справочниках — берётся первый
                $idx[$id] = ['n'=>mb_substr($n, 0, 80), 'd'=>$d, 'k'=>array_values(array_filter((array)($it['k'] ?? []), fn($k) => is_string($k) && preg_match('/^[a-z_]{1,20}$/', $k)))];
            }
        }
        if ($idx && function_exists('apcu_store')) apcu_store($ck, $idx, 3600);
        return $idx;
    }
    /** Раздел магазина → какие справочники и группы (k) показывать первыми. Ключ — начало адреса раздела (берётся самое длинное совпадение).
     *  Нет совпадения (поиск по всему магазину, продукты, книги, зоотовары…) — все три справочника, без приоритета групп. */
    function vssBrandMap(): array {
        $E = 'brands_electronics'; $F = 'brands_fashion'; $O = 'brands_other';
        return [
            'elektronika' => [[$E], []],
            'elektronika-smartfony-i-telefony' => [[$E], ['phones']],
            'elektronika-tv-audio-foto-video-tekhnika' => [[$E], ['tv', 'audio', 'photo']],
            'elektronika-noutbuki-kompyutery-i-periferiya' => [[$E], ['laptops', 'pc']],
            'elektronika-komplektuyushchie-dlya-pk' => [[$E], ['pc']],
            'elektronika-igrovaya-tekhnika' => [[$E], ['games', 'pc']],
            'elektronika-igrovye-konsoli-i-igry' => [[$E], ['games']],
            'elektronika-garnitury-i-naushniki' => [[$E], ['audio']],
            'elektronika-smart-chasy-i-braslety' => [[$E, $F], ['phones', 'watches']],
            'elektronika-ofisnaya-tekhnika' => [[$E], ['pc']],
            'elektronika-setevoe-oborudovanie' => [[$E], ['pc']],
            'elektronika-kabeli-i-zaryadnye-ustroystva' => [[$E], ['phones', 'audio']],
            'elektronika-muzyka-i-video' => [[$E], ['audio', 'tv']],
            'elektronika-umnyy-dom' => [[$E], ['appliances']],
            'bytovaya-tekhnika' => [[$E], ['appliances']],
            'bytovaya-tekhnika-sadovaya-tekhnika' => [[$O, $E], ['garden', 'tools']],
            'bytovaya-tekhnika-krasota-i-zdorove' => [[$E, $O], ['appliances', 'beauty']],
            'remont-i-stroyka' => [[$O], ['home', 'tools']],
            'remont-i-stroyka-instrumenty-i-osnastka' => [[$O], ['tools']],
            'remont-i-stroyka-silovaya-tekhnika-i-oborudovanie' => [[$O], ['tools']],
            'remont-i-stroyka-obustroystvo-masterskoy' => [[$O], ['tools']],
            'remont-i-stroyka-spetsodezhda-i-sizy' => [[$F, $O], ['clothes', 'shoes']],
            'tovary-dlya-doma' => [[$O, $E], ['home']],
            'tovary-dlya-doma-kukhnya' => [[$O, $E], ['home', 'appliances']],
            'tovary-dlya-doma-osveshchenie' => [[$O, $E], ['home', 'appliances']],
            'tovary-dlya-doma-otdykh-na-prirode' => [[$O, $F], ['sport', 'garden']],
            'mebel' => [[$O], ['furniture', 'home']],
            'sad-i-dacha' => [[$O], ['garden', 'home']],
            'sad-i-dacha-sadovaya-tekhnika' => [[$O, $E], ['garden', 'tools']],
            'sad-i-dacha-nasosnoe-oborudovanie' => [[$O], ['garden', 'tools']],
            'sad-i-dacha-moyki-vysokogo-davleniya-i-aksessuary' => [[$O, $E], ['garden', 'tools']],
            'sad-i-dacha-sadovye-instrumenty' => [[$O], ['garden', 'tools']],
            'sad-i-dacha-tovary-dlya-kempinga-piknika-i-otdykha' => [[$O, $F], ['sport', 'garden']],
            'zhenskaya-odezhda' => [[$F], ['clothes']],
            'muzhskaya-odezhda' => [[$F], ['clothes']],
            'obuv' => [[$F], ['shoes']],
            'obuv-detskaya' => [[$F], ['shoes', 'kids']],
            'obuv-dlya-novorozhdennykh' => [[$F], ['shoes', 'kids']],
            'detskie-tovary' => [[$O, $F], ['kids']],
            'detskie-tovary-dlya-devochek' => [[$F, $O], ['kids', 'clothes']],
            'detskie-tovary-dlya-malchikov' => [[$F, $O], ['kids', 'clothes']],
            'detskie-tovary-detskaya-elektronika' => [[$E, $O], ['kids']],
            'detskie-tovary-detskiy-transport' => [[$O], ['kids', 'bikes']],
            'vse-dlya-shkoly' => [[$F, $O], ['kids', 'clothes', 'shoes', 'bags']],
            'krasota-i-ukhod' => [[$O], ['beauty']],
            'krasota-i-ukhod-kosmeticheskie-apparaty-i-aksessuary' => [[$O, $E], ['beauty', 'appliances']],
            'aksessuary' => [[$F], ['bags', 'luxury', 'clothes']],
            'aksessuary-chasy-i-remeshki' => [[$F, $E], ['watches']],
            'aksessuary-sumki-i-ryukzaki' => [[$F], ['bags']],
            'aksessuary-chemodany-i-zashchita-bagazha' => [[$F], ['bags']],
            'aksessuary-koshelki-i-kreditnitsy' => [[$F], ['bags', 'luxury']],
            'aksessuary-yuvelirnye-izdeliya' => [[$F], ['luxury']],
            'ukrasheniya' => [[$F], ['luxury']],
            'ukrasheniya-chasy' => [[$F], ['watches']],
            'igrushki' => [[$O], ['kids']],
            'sport-i-otdykh' => [[$F, $O], ['sport']],
            'sport-i-otdykh-velosport' => [[$O, $F], ['bikes', 'sport']],
            'sport-i-otdykh-samokaty-roliki-skeytbordy' => [[$O, $F], ['bikes', 'sport']],
            'sport-i-otdykh-beg-khodba' => [[$F], ['sport', 'shoes']],
            'sport-i-otdykh-sportivnaya-obuv' => [[$F], ['shoes', 'sport']],
            'sport-i-otdykh-turizm-pokhody' => [[$O, $F], ['sport']],
            'sport-i-otdykh-okhota-i-rybalka' => [[$O, $F], ['sport']],
            'sport-i-otdykh-elektronika' => [[$E, $F], ['watches', 'audio']],
            'avtotovary-instrumenty' => [[$O], ['tools']],
            'avtotovary-avtoelektronika-i-navigatsiya' => [[$E], []],
            'zdorove-i-medtekhnika' => [[$O, $E], ['beauty']],
        ];
    }
    /** ['d'=>[справочники: подходящие первыми, затем остальные], 'k'=>[группы, которые идут первыми]] для адреса раздела. */
    function vssBrandHint(string $slug): array {
        $map = vssBrandMap(); $best = '';
        foreach ($map as $pre => $x) if (($slug === $pre || str_starts_with($slug, $pre . '-')) && strlen($pre) > strlen($best)) $best = $pre;
        $m = $best !== '' ? $map[$best] : [vssBrandDictNames(), []];
        return ['d'=>array_values(array_unique(array_merge($m[0], vssBrandDictNames()))), 'k'=>$m[1]];   // бренд может быть из любого справочника
    }
    /** Раздел витрины, в который попадает категория сайта (самый глубокий). */
    function vssSectionSlugOfCat(int $catId): string {
        static $c = [];
        return $c[$catId] ??= (string)(vsbVal('SELECT slug FROM ' . VSS_T_SECTIONS . ' WHERE JSON_CONTAINS(site_cat_ids, ?) ORDER BY level DESC LIMIT 1', [json_encode($catId)]) ?: '');
    }
    /** Бренд для покупателя: из справочника или «свой», принятый модератором. Иначе null. */
    function vssBrandPublic(array $r): ?array {
        $code = (string)($r['brand_code'] ?? ''); $name = trim((string)($r['brand_name'] ?? ''));
        if ($code !== '' && preg_match(VSS_BRAND_RE, $code)) { $i = vssBrandIndex()[$code] ?? null; $n = $i ? $i['n'] : $name; return $n !== '' ? ['id'=>$code, 'n'=>$n] : null; }
        return $name !== '' && (int)($r['brand_checked'] ?? 0) === 1 ? ['id'=>'', 'n'=>$name] : null;
    }
    /** Бренд для продавца и модератора: всё, включая «свой» на проверке. */
    function vssBrandOwn(array $r): ?array {
        $code = (string)($r['brand_code'] ?? ''); $name = trim((string)($r['brand_name'] ?? ''));
        if ($code !== '') { $i = vssBrandIndex()[$code] ?? null; return ['id'=>$code, 'n'=>$i ? $i['n'] : ($name !== '' ? $name : $code), 'own'=>false, 'checked'=>true]; }
        return $name !== '' ? ['id'=>'', 'n'=>$name, 'own'=>true, 'checked'=>(int)($r['brand_checked'] ?? 0) === 1] : null;
    }
    /** «Свой бренд»: обычный текст 2–60 знаков (буквы, цифры, пробел, . & ' + - №), без ссылок, почты и длинных номеров. null — не подходит. */
    function vssBrandFree(string $s): ?string {
        $s = trim((string)preg_replace('/\s+/u', ' ', vslText($s, 60)));
        if (mb_strlen($s) < 2 || !preg_match("/^[\\p{L}\\p{N} .&'+№-]{2,60}$/u", $s)) return null;
        if (preg_match('~(https?|www\.|\.(ru|com|net|org|рф)\b|@|\d{6,})~iu', $s)) return null;
        return $s;
    }
    /** Товар и все варианты его группы (бренд у группы один). */
    function vssBrandGroupIds(int $pid): array {
        $g = vsbVal('SELECT group_id FROM ' . VSS_T_VARS . ' WHERE product_id = ?', [$pid]);
        return $g ? array_map('intval', array_column(vsbAll('SELECT product_id FROM ' . VSS_T_VARS . ' WHERE group_id = ?', [(int)$g]), 'product_id')) : [$pid];
    }
    /** Записать бренд товару (и всем вариантам его группы). $code — из справочника; иначе $free — «свой» (на проверку); оба пустые — убрать. */
    function vssBrandSave(int $cid, int $pid, string $code, string $free, int $uid): array {
        if (!vsbRow('SELECT id FROM ' . VSB_T_PRODUCTS . ' WHERE id = ? AND company_id = ? AND deleted_at IS NULL', [$pid, $cid])) throw new VslFail(404, 'NOT_FOUND');
        $set = null;
        if ($code !== '') {
            if (!preg_match(VSS_BRAND_RE, $code)) throw new VslFail(422, 'BAD_INPUT');
            $idx = vssBrandIndex(); if (!$idx) throw new VslFail(503, 'DICT_OFF'); if (!isset($idx[$code])) throw new VslFail(422, 'BRAND_UNKNOWN');
            $set = [$code, $idx[$code]['n'], 1];
        } elseif ($free !== '') {
            $f = vssBrandFree($free); if ($f === null) throw new VslFail(422, 'BRAND_BAD');
            foreach (vssBrandIndex() as $k => $i) if (mb_strtolower($i['n']) === mb_strtolower($f)) { $set = [$k, $i['n'], 1]; break; }   // написали как в справочнике — берём справочный
            $set ??= [null, $f, 0];
        } else $set = [null, null, 0];
        $ids = vssBrandGroupIds($pid);
        vsbExec('UPDATE ' . VSB_T_PRODUCTS . ' SET brand_code = ?, brand_name = ?, brand_checked = ? WHERE company_id = ? AND id IN (' . vsbIn($ids) . ')', array_merge($set, [$cid], $ids));
        vsbAudit($cid, $uid, 'shop_brand', ['product'=>$pid, 'code'=>$set[0], 'own'=>$set[0] === null && $set[1] !== null]);
        return vssBrandOwn(['brand_code'=>$set[0], 'brand_name'=>$set[1], 'brand_checked'=>$set[2]]) ?? [];
    }
}
