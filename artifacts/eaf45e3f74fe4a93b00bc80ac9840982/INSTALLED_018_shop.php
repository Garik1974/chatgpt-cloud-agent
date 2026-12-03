<?php
/**
 * ВикСейл — ПАКЕТ 52. Публичная витрина магазина /shop/<slug>-<id>/ (флаг biz.showcase_v2). Версия 1.0 (16.10.2026).
 * Подключение в роутере сайта (адрес и 301 — ТОЛЬКО vslbShopRoute пакета 19, здесь не дублируются):
 *     $r = vslbShopRoute($_SERVER['REQUEST_URI'], $_GET);   // null → 404; ['redirect'] → 301; ['id','canonical'] → дальше
 *     $vsbShopId = (int)$r['id']; $vsbShopCanonical = (string)$r['canonical'];
 *     if ((include __DIR__ . '/templates/shop.php') === false) include __DIR__ . '/templates/shop_old.php';   // флаг выключен → старая страница
 * SEO: один h1; title 50–70, description 120–160; canonical; OG; JSON-LD Organization + Store (адрес, часы), BreadcrumbList, ItemList (Product + Offer);
 * AggregateRating — ТОЛЬКО из реальных отзывов пакета 06 (count ≥ 1); поиск (?q) и разделы (?s) — noindex, follow; ?page=N.
 * 404 — нет компании / заблокирована; 410 — компания или аккаунт удалены. Весь вывод — через vsbE() (htmlspecialchars), JSON-LD — с JSON_HEX_*.
 * Реквизиты продавца — 289-ФЗ «О платформенной экономике», ЗоЗПП ст. 26.1: наименование, ИНН, ОГРН/ОГРНИП, адрес (у организации).
 */
declare(strict_types=1);
if (!defined('VSL_NO_JSON')) define('VSL_NO_JSON', true);
require_once $_SERVER['DOCUMENT_ROOT'] . '/api/v7/_biz_lib.php';                                     // АДАПТЕР: путь к api/v7

if (!vsbFlag('showcase_v2')) return false;

if (!function_exists('vsbE')) {
    function vsbE($s): string { return htmlspecialchars((string)$s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8'); }
    /** Подогнать длину: короче min — добавить хвост; длиннее max — обрезать по слову с «…». */
    function vsbFit(string $s, int $min, int $max, string $tail): string {
        $s = trim(preg_replace('/\s+/u', ' ', $s) ?? '');
        if (mb_strlen($s) < $min) $s = trim($s . ' ' . $tail);
        if (mb_strlen($s) > $max) { $s = mb_substr($s, 0, $max - 1); $p = mb_strrpos($s, ' '); if ($p !== false && $p > $min - 10) $s = mb_substr($s, 0, $p); $s = rtrim($s, ' ,.;:—-') . '…'; }
        return $s;
    }
    /** Часы «Пн–Пт 9–18, Сб 10–16» → OpeningHoursSpecification. Не разобралось — пусто (лучше ничего, чем неправда). */
    function vsbHoursLd(string $h): array {
        $days = ['пн'=>'Monday','вт'=>'Tuesday','ср'=>'Wednesday','чт'=>'Thursday','пт'=>'Friday','сб'=>'Saturday','вс'=>'Sunday']; $keys = array_keys($days); $out = [];
        foreach (preg_split('/[,;]/u', mb_strtolower($h)) ?: [] as $part) {
            if (!preg_match('/^\s*(пн|вт|ср|чт|пт|сб|вс)\s*(?:[–\-]\s*(пн|вт|ср|чт|пт|сб|вс))?\s+(\d{1,2})(?::(\d{2}))?\s*[–\-]\s*(\d{1,2})(?::(\d{2}))?\s*$/u', $part, $m)) return [];
            $a = array_search($m[1], $keys, true); $b = ($m[2] ?? '') !== '' ? array_search($m[2], $keys, true) : $a;
            if ($b < $a || (int)$m[3] > 24 || (int)$m[5] > 24) return [];
            $out[] = ['@type'=>'OpeningHoursSpecification', 'dayOfWeek'=>array_map(fn($k) => $days[$k], array_slice($keys, $a, $b - $a + 1)),
                      'opens'=>sprintf('%02d:%02d', (int)$m[3], (int)(($m[4] ?? '') ?: 0)), 'closes'=>sprintf('%02d:%02d', (int)$m[5], (int)(($m[6] ?? '') ?: 0))];
        }
        return $out;
    }
    function vsbShopStop(int $code): void {
        http_response_code($code);
        if (function_exists('siteErrorPage')) { siteErrorPage($code); exit; }                         // АДАПТЕР: страница ошибки сайта
        header('Content-Type: text/html; charset=utf-8');
        echo '<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="robots" content="noindex"><title>' . ($code === 410 ? 'Магазин удалён' : 'Страница не найдена') . ' — ВикСейл</title></head><body><main><h1>'
           . ($code === 410 ? 'Магазин удалён' : 'Страница не найдена') . '</h1><p><a href="/">На главную ВикСейл</a></p></main></body></html>';
        exit;
    }
}

/* ------------------------------------------------------------------ АДРЕС И СОСТОЯНИЕ КОМПАНИИ */
if (!isset($vsbShopId)) {
    $r = function_exists('vslbShopRoute') ? vslbShopRoute((string)($_SERVER['REQUEST_URI'] ?? ''), $_GET) : null;
    if (!$r) vsbShopStop(404);
    if (isset($r['redirect'])) { header('Location: ' . vslSafeBack((string)$r['redirect'], '/'), true, 301); exit; }
    $vsbShopId = (int)$r['id']; $vsbShopCanonical = (string)$r['canonical'];
}
$cid = (int)$vsbShopId;
$co = vsbRow('SELECT status FROM ' . VSB_T_COMPANIES . ' WHERE company_id = ?', [$cid]);
if (!$co) return false;                                                                             // компания ещё не заводила кабинет — старая страница
if ($co['status'] === 'deleted' || vsbUserDeleted($cid)) vsbShopStop(410);
if ($co['status'] === 'blocked' || !vsbIsBusiness($cid)) vsbShopStop(404);

$site = 'https://viksale.ru';                                                                       // канонический хост (как в пакете 19)
$legal = vsbCompanyLegal($cid); $card = vsbBusinessCard($cid);
$sc = vsbRow('SELECT about, pinned, sections, hours FROM ' . VSB_T_SHOWCASE . ' WHERE company_id = ?', [$cid]) ?? [];
$name = $legal['name'] !== '' ? $legal['name'] : 'Магазин';
$city = vslText((string)($card['city'] ?? ''), 60);
$hours = vslText((string)($sc['hours'] ?? ($card['hours'] ?? '')), 120);
$about = (string)($sc['about'] ?? ($card['about'] ?? ''));
$logo = isset($card['logo']) ? vslSafeBack((string)$card['logo'], '') : '';
$cover = isset($card['cover']) && vsbSubFeature($cid, 'shop_banner') ? vslSafeBack((string)$card['cover'], '') : '';
$rating = vsbRating($cid);
$industry = vsbCompanyIndustry($cid);                                                           // 18.10: отрасль компании (подпись в шапке; null — не выбрана или выключено)
$sections = array_values(array_filter((array)json_decode((string)($sc['sections'] ?? '[]'), true), 'is_array'));
usort($sections, fn($a, $b) => ($a['order'] ?? 0) <=> ($b['order'] ?? 0));
$points = vsbAll('SELECT title, kind, address, hours FROM ' . VSB_T_WH . ' WHERE company_id = ? AND deleted_at IS NULL AND (pickup = 1 OR kind IN (\'store\',\'pickup\')) ORDER BY id LIMIT 50', [$cid]);

/* ------------------------------------------------------------------ ПОИСК, РАЗДЕЛ, СТРАНИЦА */
$canSearch = vsbSubFeature($cid, 'shop_search');
$q = $canSearch && isset($_GET['q']) && is_string($_GET['q']) ? vslText($_GET['q'], 100) : '';
$sec = isset($_GET['s']) && is_string($_GET['s']) && ctype_digit($_GET['s']) ? (int)$_GET['s'] : 0;
$secCat = 0; foreach ($sections as $s) if ((int)($s['id'] ?? 0) === $sec) $secCat = (int)($s['cat_id'] ?? 0);
$page = isset($_GET['page']) && is_string($_GET['page']) && ctype_digit($_GET['page']) ? max(1, min(1000, (int)$_GET['page'])) : 1;
$per = 24;
$where = "company_id = ? AND deleted_at IS NULL AND (status = 'active' OR (status = 'paused' AND pause_reason = 'no_stock'))"; $par = [$cid];
if ($q !== '') { $where .= ' AND (title LIKE ? OR sku LIKE ?)'; $par[] = vsbLike($q); $par[] = vsbLike($q); }
if ($secCat) { $where .= ' AND cat_id = ?'; $par[] = $secCat; }
$total = (int)vsbVal('SELECT COUNT(*) FROM ' . VSB_T_PRODUCTS . ' WHERE ' . $where, $par);
$pages = max(1, (int)ceil($total / $per));
if ($page > $pages) vsbShopStop(404);
$pinned = ($page === 1 && $q === '' && !$sec && vsbSubFeature($cid, 'showcase10')) ? array_slice(array_map('intval', (array)json_decode((string)($sc['pinned'] ?? '[]'), true)), 0, 10) : [];
$order = $pinned ? 'FIELD(id, ' . implode(',', array_map('intval', array_reverse($pinned))) . ') DESC, ' : '';   // первый закреплённый — первым                     // только целые из БД
$rows = vsbAll('SELECT id, title, price_kop, old_price_kop, status, listing_id FROM ' . VSB_T_PRODUCTS . ' WHERE ' . $where . ' ORDER BY ' . $order . "(status = 'active') DESC, updated_at DESC LIMIT " . $per . ' OFFSET ' . (($page - 1) * $per), $par);
$ids = array_map('intval', array_column($rows, 'id'));
$img = [];
if ($ids) foreach (vsbAll('SELECT product_id, file FROM ' . VSB_T_PHOTOS . ' WHERE company_id = ? AND product_id IN (' . vsbIn($ids) . ') ORDER BY sort, id', array_merge([$cid], $ids)) as $p)
    if (!isset($img[(int)$p['product_id']])) $img[(int)$p['product_id']] = vsbPhotoUrl((string)$p['file']);
$promo = vsbPromoPrices($cid, $ids);

/* ------------------------------------------------------------------ SEO */
$noindex = $q !== '' || $sec > 0;
$canonPath = vslSafeBack((string)($vsbShopCanonical ?? vsbShopUrl($cid)), '/shop/');
$canonical = $site . $canonPath . ($page > 1 ? '?page=' . $page : '');
$title = vsbFit($name . ' — магазин на ВикСейл' . ($city ? ', ' . $city : '') . ($page > 1 ? ', стр. ' . $page : ''), 50, 70, '· товары, цены и адреса');
$descBase = $about !== '' ? $about : ('Каталог «' . $name . '»: ' . $total . ' товаров, цены, адреса пунктов выдачи и реквизиты продавца.');
$desc = vsbFit($descBase, 120, 160, 'Товары, цены, адреса и реквизиты продавца на ВикСейл.');
$ogImage = $cover ?: $logo;
$addrLd = ['@type'=>'PostalAddress', 'addressCountry'=>'RU'] + ($city ? ['addressLocality'=>$city] : []) + (!empty($points[0]['address']) ? ['streetAddress'=>(string)$points[0]['address']] : []);
$org = ['@type'=>'Organization', '@id'=>$site . $canonPath . '#org', 'name'=>$name, 'url'=>$site . $canonPath] + ($legal['inn'] ? ['taxID'=>$legal['inn']] : []) + ($logo ? ['logo'=>$site . $logo] : []);
$store = ['@type'=>'Store', '@id'=>$site . $canonPath . '#store', 'name'=>$name, 'url'=>$site . $canonPath, 'parentOrganization'=>['@id'=>$site . $canonPath . '#org'], 'address'=>$addrLd]
       + ($ogImage ? ['image'=>$site . $ogImage] : []) + (($oh = vsbHoursLd($hours)) ? ['openingHoursSpecification'=>$oh] : []);
if ($rating) $store['aggregateRating'] = ['@type'=>'AggregateRating', 'ratingValue'=>$rating['avg'], 'reviewCount'=>$rating['count'], 'bestRating'=>5, 'worstRating'=>1];
$itemsLd = [];
foreach ($rows as $i => $r) {
    $id = (int)$r['id']; $u = vsbListingUrl((int)$r['listing_id']); if (!$u) continue;
    $price = isset($promo[$id]) ? $promo[$id]['price'] : (int)$r['price_kop'];
    $itemsLd[] = ['@type'=>'ListItem', 'position'=>($page - 1) * $per + $i + 1, 'item'=>['@type'=>'Product', 'name'=>$r['title'], 'url'=>$site . $u] + (isset($img[$id]) ? ['image'=>$site . $img[$id]] : [])
                 + ['offers'=>['@type'=>'Offer', 'price'=>number_format($price / 100, 2, '.', ''), 'priceCurrency'=>'RUB', 'url'=>$site . $u,
                               'availability'=>$r['status'] === 'active' ? 'https://schema.org/InStock' : 'https://schema.org/OutOfStock', 'seller'=>['@id'=>$site . $canonPath . '#org']]]];
}
$graph = ['@context'=>'https://schema.org', '@graph'=>[$org, $store,
    ['@type'=>'BreadcrumbList', 'itemListElement'=>[['@type'=>'ListItem', 'position'=>1, 'name'=>'ВикСейл', 'item'=>$site . '/'], ['@type'=>'ListItem', 'position'=>2, 'name'=>$name, 'item'=>$site . $canonPath]]],
    ['@type'=>'ItemList', 'numberOfItems'=>count($itemsLd), 'itemListElement'=>$itemsLd]]];
$ldJson = json_encode($graph, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_INVALID_UTF8_SUBSTITUTE);
$seo = ['title'=>$title, 'description'=>$desc, 'canonical'=>$canonical, 'robots'=>$noindex ? 'noindex, follow' : 'index, follow',
        'og'=>['type'=>'website', 'title'=>$title, 'description'=>$desc, 'url'=>$canonical, 'site_name'=>'ВикСейл', 'locale'=>'ru_RU'] + ($ogImage ? ['image'=>$site . $ogImage] : [])];

/* ------------------------------------------------------------------ РАЗМЕТКА */
$link = function (array $p) use ($canonPath): string { $p = array_filter($p, fn($v, $k) => $v !== '' && $v !== 0 && $v !== null && !($k === 'page' && $v === 1), ARRAY_FILTER_USE_BOTH); return $canonPath . ($p ? '?' . http_build_query($p) : ''); };
ob_start();
?>
<link rel="stylesheet" href="/css/vs-biz-shop.min.css">
<div class="vsl vsb-shop">
  <?php if ($cover): ?><div class="vsb-shop__cover"><img src="<?= vsbE($cover) ?>" alt="" width="1200" height="300" decoding="async"></div><?php endif; ?>
  <header class="vsb-shop__head vsl-panel">
    <?php if ($logo): ?><img class="vsb-shop__logo" src="<?= vsbE($logo) ?>" alt="<?= vsbE($name) ?>" width="72" height="72"><?php endif; ?>
    <div>
      <h1><?= vsbE($name) ?></h1>
      <p class="vsb-shop__meta">
        <?php if ($legal['verified']): ?><span class="vs7-since" title="Проверка реквизитов по данным ФНС. Не гарантия качества товаров" tabindex="0">Проверенный продавец</span><?php endif; ?>
        <?php if ($rating): ?><span title="Средняя оценка по отзывам покупателей"><?= vsbE(number_format($rating['avg'], 1, ',', '')) ?> из 5 · отзывов: <?= (int)$rating['count'] ?></span><?php endif; ?>
        <?php if ($industry): ?><span class="vsb-shop__ind" title="Отрасль выбирает сама компания в кабинете">Отрасль: <?= vsbE($industry['t']) ?></span><?php endif; ?>
        <?php if ($city): ?><span><?= vsbE($city) ?></span><?php endif; ?>
        <?php if ($hours): ?><span><?= vsbE($hours) ?></span><?php endif; ?>
      </p>
      <?php if (function_exists('vsSellerContactButtons')) echo vsSellerContactButtons($cid); /* АДАПТЕР: кнопки «Позвонить»/«Написать», как на сайте (уже экранированы сайтом) */ ?>
    </div>
  </header>

  <?php if ($canSearch): ?>
  <form class="vsb-shop__search" method="get" action="<?= vsbE($canonPath) ?>" role="search">
    <label for="vsb-q" class="vsl-sr">Поиск по товарам магазина</label>
    <input id="vsb-q" name="q" type="search" maxlength="100" value="<?= vsbE($q) ?>" placeholder="Поиск по товарам магазина">
    <button class="vsl-btn" type="submit">Найти</button>
  </form>
  <?php endif; ?>

  <?php if ($sections): ?>
  <nav class="vsl-seg vsb-shop__sections" aria-label="Разделы магазина">
    <a href="<?= vsbE($canonPath) ?>"<?= !$sec ? ' aria-current="page"' : '' ?>>Все товары</a>
    <?php foreach ($sections as $s): ?><a href="<?= vsbE($link(['s'=>(int)($s['id'] ?? 0)])) ?>"<?= $sec === (int)($s['id'] ?? 0) ? ' aria-current="page"' : '' ?>><?= vsbE($s['title'] ?? '') ?></a><?php endforeach; ?>
  </nav>
  <?php endif; ?>

  <section aria-labelledby="vsb-goods">
    <h2 id="vsb-goods"><?= $q !== '' ? 'Найдено: ' . $total : 'Товары' ?></h2>
    <?php if (!$rows): ?><p><?= $q !== '' ? 'Ничего не нашлось — попробуйте другое слово.' : 'Товаров пока нет.' ?></p><?php endif; ?>
    <div class="vsb-shop__grid">
      <?php foreach ($rows as $r): $id = (int)$r['id']; $u = vsbListingUrl((int)$r['listing_id']); $in = $r['status'] === 'active';
            $p = isset($promo[$id]) ? $promo[$id]['price'] : (int)$r['price_kop']; $old = isset($promo[$id]) ? (int)$r['price_kop'] : ($r['old_price_kop'] !== null ? (int)$r['old_price_kop'] : null); ?>
      <article class="vsb-shop__card<?= $in ? '' : ' is-out' ?>">
        <a href="<?= vsbE($u ?? $canonPath) ?>">
          <?php if (isset($img[$id])): ?><img src="<?= vsbE($img[$id]) ?>" alt="<?= vsbE($r['title']) ?>" width="320" height="240" loading="lazy" decoding="async"><?php endif; ?>
          <h3><?= vsbE($r['title']) ?></h3>
        </a>
        <p class="vsb-shop__price"><b><?= vsbE(number_format($p / 100, ($p % 100) ? 2 : 0, ',', ' ')) ?> ₽</b>
          <?php if ($old && $old > $p): ?><s><?= vsbE(number_format($old / 100, ($old % 100) ? 2 : 0, ',', ' ')) ?> ₽</s><?php endif; ?></p>
        <?php if (!$in): ?><p class="vsb-shop__out">Нет в наличии</p><?php endif; ?>
      </article>
      <?php endforeach; ?>
    </div>
    <?php if ($pages > 1): ?>
    <nav class="vsb-shop__pages" aria-label="Страницы">
      <?php for ($i = max(1, $page - 3); $i <= min($pages, $page + 3); $i++): ?>
        <?php if ($i === $page): ?><span aria-current="page"><?= $i ?></span><?php else: ?><a href="<?= vsbE($link(['q'=>$q, 's'=>$sec, 'page'=>$i])) ?>"><?= $i ?></a><?php endif; ?>
      <?php endfor; ?>
    </nav>
    <?php endif; ?>
  </section>

  <section class="vsl-panel" aria-labelledby="vsb-about">
    <h2 id="vsb-about">О компании</h2>
    <?php if ($about !== ''): ?><p class="vsb-shop__about"><?= nl2br(vsbE($about)) ?></p><?php endif; ?>
    <?php if ($points): ?>
      <h3>Адреса и пункты выдачи</h3>
      <ul><?php foreach ($points as $pt): ?><li><b><?= vsbE($pt['title']) ?></b><?= $pt['address'] ? ' — ' . vsbE($pt['address']) : '' ?><?= $pt['hours'] ? ' · ' . vsbE($pt['hours']) : '' ?></li><?php endforeach; ?></ul>
    <?php endif; ?>
    <h3>Реквизиты продавца</h3>
    <dl class="vsb-shop__req">
      <dt>Продавец</dt><dd><?= vsbE($name) ?></dd>
      <?php if ($legal['inn']): ?><dt>ИНН</dt><dd><?= vsbE($legal['inn']) ?></dd><?php endif; ?>
      <?php if ($legal['ogrn'] && $legal['legal_form'] !== 'npd'): ?><dt><?= $legal['legal_form'] === 'ip' ? 'ОГРНИП' : 'ОГРН' ?></dt><dd><?= vsbE($legal['ogrn']) ?></dd><?php endif; ?>
      <?php if ($legal['legal_form'] === 'ul' && $legal['legal_address']): ?><dt>Адрес</dt><dd><?= vsbE($legal['legal_address']) ?></dd><?php endif; ?>
    </dl>
    <p class="vsb-shop__note">Договор купли-продажи заключается напрямую с продавцом. ВикСейл — площадка объявлений и не принимает оплату за товары.</p>
  </section>

  <?php if ($rating): ?>
  <section aria-labelledby="vsb-reviews">
    <h2 id="vsb-reviews">Отзывы</h2>
    <?php foreach (array_slice(vsbReviews($cid, 'all', 5), 0, 5) as $rv): $rv = (array)$rv; ?>
      <article class="vsl-row"><p><b><?= vsbE(mb_substr((string)($rv['author'] ?? 'Покупатель'), 0, 40)) ?></b> · <?= max(1, min(5, (int)($rv['stars'] ?? 0))) ?> из 5</p><p><?= vsbE((string)($rv['text'] ?? '')) ?></p></article>
    <?php endforeach; ?>
  </section>
  <?php endif; ?>
</div>
<?php
$body = (string)ob_get_clean();

if (class_exists('VsSeo')) {                                                                       // АДАПТЕР: SEO-модуль сайта
    VsSeo::set($seo);
    VsSeo::ld($graph);
}
if (function_exists('vsBrowseRenderPage')) { vsBrowseRenderPage('<main class="vsl-wrap">' . $body . '</main>', $seo, 'shop', [$graph], '<link rel="stylesheet" href="/css/vs-lk-core.min.css">'); return true; }
if (function_exists('siteLayoutStart')) { siteLayoutStart(['seo'=>$seo, 'body_class'=>'shop']); echo $body; siteLayoutEnd(); return true; }   // АДАПТЕР: общий макет сайта (VsSeo::head() внутри)
header('Content-Type: text/html; charset=utf-8');
?><!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title><?= vsbE($seo['title']) ?></title>
<meta name="description" content="<?= vsbE($seo['description']) ?>">
<meta name="robots" content="<?= vsbE($seo['robots']) ?>">
<link rel="canonical" href="<?= vsbE($seo['canonical']) ?>">
<?php foreach ($seo['og'] as $k => $v): ?><meta property="og:<?= vsbE($k) ?>" content="<?= vsbE($v) ?>">
<?php endforeach; ?>
<script type="application/ld+json"><?= $ldJson ?></script>
<link rel="stylesheet" href="/css/vs-lk-core.min.css">
</head><body><main class="vsl-wrap"><?= $body ?></main></body></html>
<?php return true;
