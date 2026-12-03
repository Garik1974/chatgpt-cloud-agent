<?php
/**
 * ВикСейл — ПАКЕТ 55. Шаблон витрины магазина: /market/, /market/c/<раздел>/, /market/search/, /market/p/<название>-<id>/,
 * /market/cart/, /market/done/<id>/, /market/compare/ — ОДНА страница (вкладки без перезагрузки, history.pushState).
 * Подключается роутером сайта ДО шапки (VsSeo::set/ld → VsSeo::head()). Без shop.enabled — 404.
 * SEO: товар и раздел получают свой title/description/canonical, один h1 и JSON-LD (Product+Offer) — сервером, без JS.
 */
declare(strict_types=1);
require_once $_SERVER['DOCUMENT_ROOT'] . '/api/v7/_shop_lib.php';
function vssNotFound(): void { http_response_code(404); if (function_exists('siteErrorPage')) siteErrorPage(404); exit; }
if (!vssFlag('enabled')) vssNotFound();
$path = (string)parse_url($_SERVER['REQUEST_URI'] ?? '/market/', PHP_URL_PATH);
$base = 'https://viksale.ru'; $h1 = 'Магазин ВикСейл'; $title = 'Магазин ВикСейл — товары от проверенных продавцов с самовывозом и доставкой';
$desc = 'Покупайте у проверенных магазинов и мастеров на ВикСейл: честные скидки, отзывы только от покупателей, самовывоз и доставка, возврат 7 дней.';
$canon = $base . '/market/'; $robots = 'index, follow'; $ld = []; $pre = '';
if (preg_match('~^/market/p/(?:[a-z0-9-]*-)?(\d+)/$~', $path, $m)) {
    $id = (int)$m[1]; $rows = vssProducts([$id]); if (!$rows) vssNotFound();
    $r = $rows[$id]; $v = vssVariantsOf([$id])[$id] ?? null;
    if ($v && $v['main'] !== $id) { $mr = vssProducts([$v['main']]); if (!$mr) vssNotFound(); header('Location: /market/p/' . vssSlug((string)$mr[$v['main']]['title']) . '-' . $v['main'] . '/?v=' . $id, true, 301); exit; }
    $slug = vssSlug((string)$r['title']); if ($path !== '/market/p/' . $slug . '-' . $id . '/') { header('Location: /market/p/' . $slug . '-' . $id . '/', true, 301); exit; }
    $p = vssPrices($rows)[$id]; $av = vssAvail([$id])[$id] ?? 0; $s = vssSellerPublic((int)$r['company_id']); $ph = vssPhotos([$id], 3)[$id] ?? []; $rt = vssProductRating($id);
    $h1 = (string)$r['title']; $title = mb_substr($h1, 0, 48) . ' — купить за ' . number_format($p['price'] / 100, 0, ',', ' ') . ' ₽ | ВикСейл';
    $desc = mb_substr($h1 . '. Продавец ' . $s['name'] . ', ' . ($av > 0 ? 'в наличии' : 'нет в наличии') . '. Самовывоз и доставка, возврат 7 дней.', 0, 160);
    $canon = $base . '/market/p/' . $slug . '-' . $id . '/';
    $ld[] = ['@type'=>'Product', 'name'=>$h1, 'sku'=>(string)$r['sku'], 'image'=>array_map(fn($u) => $base . $u, $ph), 'description'=>mb_substr(strip_tags((string)$r['description']), 0, 500),
             'offers'=>['@type'=>'Offer', 'price'=>number_format($p['price'] / 100, 2, '.', ''), 'priceCurrency'=>'RUB', 'availability'=>'https://schema.org/' . ($av > 0 ? 'InStock' : 'OutOfStock'), 'url'=>$canon,
                        'seller'=>['@type'=>'Organization', 'name'=>$s['legal'] ?: $s['name']]]]
           + (vssFlag('brands') && ($bp = vssBrandPublic($r)) ? ['brand'=>['@type'=>'Brand', 'name'=>$bp['n']]] : [])   // бренд (правка 18.10): только из справочника или принятый модератором
           + ($rt['n'] >= 1 ? ['aggregateRating'=>['@type'=>'AggregateRating', 'ratingValue'=>$rt['avg'], 'reviewCount'=>$rt['n'], 'bestRating'=>5, 'worstRating'=>1]] : []);   // только реальные отзывы
    $pre = '<p>' . htmlspecialchars(number_format($p['price'] / 100, 0, ',', ' ') . ' ₽ · ' . $s['name'], ENT_QUOTES) . '</p>';
} elseif (preg_match('~^/market/c/([a-z0-9-]{1,64})/$~', $path, $m)) {
    $sec = vsbRow('SELECT id, title FROM ' . VSS_T_SECTIONS . ' WHERE slug = ?', [$m[1]]); if (!$sec || vssSectionCats($m[1]) === null) vssNotFound();   // раздел выключен — 404
    $h1 = (string)$sec['title']; $title = mb_substr($h1 . ' — купить в магазине ВикСейл, честные цены и отзывы покупателей', 0, 70);
    $desc = mb_substr($h1 . ' в магазине ВикСейл: товары проверенных продавцов, честные скидки, самовывоз и доставка, возврат 7 дней.', 0, 160);
    $pg = isset($_GET['page']) && ctype_digit((string)$_GET['page']) ? (int)$_GET['page'] : 1;
    $canon = $base . '/market/c/' . $m[1] . '/' . ($pg > 1 ? '?page=' . $pg : '');
    if (array_diff(array_keys($_GET), ['page'])) $robots = 'noindex, follow';                     // фильтры и сортировки — не индексируем
} elseif (preg_match('~^/market/(search|cart|done|compare)/~', $path)) { $robots = 'noindex, follow'; }
elseif (preg_match('~^/market/s/(\d+)/$~', $path, $m)) { header('Location: ' . vsbShopUrl((int)$m[1]), true, 301); exit; }      // витрина продавца — адрес пакета 19/52
elseif (preg_match('~^/market/rules/(shop-terms|shop-seller-offer|shop-ranking)/$~', $path, $m)) { header('Location: /pages/' . $m[1] . '/', true, 301); exit; }
elseif ($path !== '/market/') vssNotFound();
if (class_exists('VsSeo')) {
    VsSeo::set(['title'=>$title, 'description'=>$desc, 'canonical'=>$robots === 'index, follow' ? $canon : null, 'robots'=>$robots,
                'og'=>['title'=>$h1, 'description'=>$desc, 'url'=>$canon, 'image'=>$base . '/img/og/viksale-og-1200x630.jpg']]);
    foreach ($ld as $x) VsSeo::ld(['@context'=>'https://schema.org'] + $x);
}
if ($robots === 'index, follow' && class_exists('VsIndexNow')) { /* индексация товара — при публикации/изменении (52 vsbProductSync), здесь не вызывать */ }
// ВикКойны в магазине не используются (решение Игоря 19.10). Общий макет сайта на страницах магазина ставит <body data-vs-zone="shop"> — полосы «Ваши ВикКойны» и монеты нет.
if (function_exists('vsSetBodyAttr')) vsSetBodyAttr('data-vs-zone', 'shop');   // АДАПТЕР: если в шаблоне шапки есть свой способ задать атрибут <body> — использовать его
// дальше — общий макет сайта (шапка), затем разметка:
?>
<link rel="stylesheet" href="/css/vs-lk-core.min.css"><link rel="stylesheet" href="/css/vs-suggest.min.css"><link rel="stylesheet" href="/css/vs-pick.min.css"><link rel="stylesheet" href="/css/vs-gallery.min.css"><link rel="stylesheet" href="/css/vs-call.min.css"><link rel="stylesheet" href="/css/vs-shop.min.css">
<div class="vsl vss" id="vss" data-vs-zone="shop" data-vsl-root data-api="/api/v7/shop/" data-base="/market/" data-acc="/account/purchases/">
  <h1 class="vsl-h1"><?= htmlspecialchars($h1, ENT_QUOTES) ?></h1><?= $pre ?>
  <noscript><p>Для покупок включите JavaScript. Условия — <a href="/pages/shop-terms/">Условия покупки и возврата</a>.</p></noscript>
</div>
<?php if (is_file($_SERVER['DOCUMENT_ROOT'] . '/assets/js/vs-hints-ru.min.js')): ?><script src="/assets/js/vs-hints-ru.min.js" defer></script><?php endif; ?><script src="/js/vs-lk-core.min.js" defer></script><script src="/js/vs-suggest.min.js" defer></script><script src="/js/vs-pick.min.js" defer></script><script src="/js/vs-gallery.min.js" defer></script><script src="/js/vs-call.min.js" defer></script><script src="/js/vs-shop.min.js" defer></script>
