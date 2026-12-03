<?php
// ВикСейл / VikSale /shop/ — layout: общий каркас страницы. Автор: агент Claude, 25.10.2026.
/** @var array $cfg @var array $city @var string $content @var string $title @var array $meta @var array $ld */
use Shop\View;
use Shop\Adapters;
$meta = $meta ?? [];
$ld = $ld ?? [];
$csrf = Adapters::csrfToken();
?><!DOCTYPE html>
<html lang="ru" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?= View::e($title ?? 'ВикСейл / VikSale — Интернет-магазин') ?></title>
<?php if (!empty($meta['description'])): ?><meta name="description" content="<?= View::e($meta['description']) ?>"><?php endif; ?>
<?php if (!empty($meta['robots'])): ?><meta name="robots" content="<?= View::e($meta['robots']) ?>"><?php endif; ?>
<?php if (!empty($meta['canonical'])): ?><link rel="canonical" href="<?= View::e(\Shop\Seo::canonical($meta['canonical'])) ?>"><?php endif; ?>
<?= class_exists(\Shop\SeoAdmin::class) ? \Shop\SeoAdmin::headMeta((string)($tpl ?? '')) : '' /* Э27: мета подтверждения Яндекс Вебмастера и Google Search Console — только на главной */ ?>
<meta property="og:site_name" content="ВикСейл / VikSale">
<meta property="og:title" content="<?= View::e($meta['og']['title'] ?? $title ?? 'ВикСейл / VikSale') ?>">
<meta property="og:type" content="<?= View::e($meta['og']['type'] ?? 'website') ?>">
<?php if (!empty($meta['canonical'])): ?><meta property="og:url" content="<?= View::e(\Shop\Seo::canonical($meta['canonical'])) ?>"><?php endif; ?>
<link rel="icon" href="/shop/assets/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/shop/assets/favicon-32.png">
<link rel="apple-touch-icon" sizes="192x192" href="/shop/assets/icon-192.png">
<?php ob_start(); // 26.10 «Вес и скорость»: теги стилей ниже собираются в одну склейку (lib/Assets.php, флаг shop.assets.bundle, сборка tools/build_assets.php). Новые строки добавляйте как обычно — сборщик подхватит. ?>
<link rel="stylesheet" href="/shop/assets/base.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/base.css') ?>">
<link rel="stylesheet" href="/shop/assets/header.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/header.css') ?>">
<?php $__hv1 = \Shop\Flags::on('shop.header.v1'); if ($__hv1): ?><link rel="stylesheet" href="/shop/assets/header_v1.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/header_v1.css') ?>"><?php endif; // Э37: новая шапка, вариант 1 ?>
<?php if (\Shop\Flags::on('shop.cookie_bar')): ?><link rel="stylesheet" href="/shop/assets/cookie.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/cookie.css') ?>"><?php endif; // 26.10: карточка cookie ?>
<link rel="stylesheet" href="/shop/assets/suggest.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/suggest.css') ?>">
<link rel="stylesheet" href="/shop/assets/formerr.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/formerr.css') ?>"><?php // ОТЧЁТЫ/12: понятные ошибки всех форм ?>
<link rel="stylesheet" href="/shop/assets/help.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/help.css') ?>"><link rel="stylesheet" href="/shop/assets/help_assist.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/help_assist.css') ?>"><?php // Э33: помощник в окне «Помощь» ?><?php // 26.10: кнопка «Помощь», окно обращения, вопросы-гармошки, возвраты и переписка ?>
<?= \Shop\Assets::block((string)ob_get_clean(), 'css') /* ↑ общие стили */ ?><?php
// ОТЧЁТЫ/21: стили модуля по адресу страницы — для разделов, у которых контроллер не передаёт свой список. Новый модуль: строка «шаблон адреса => файл».
// Сборщик (tools/build_assets.php) собирает такие сочетания сам. Файл модуля идёт первым, затем стили страницы из контроллера.
$__modCss = ['~^/shop/cart/$~' => 'cart.css', '~^/shop/(account|seller|admin|ads)/~' => 'cabinet.css'];
$__pageCss = array_values($css ?? []); $__p0 = (string)parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH);
foreach (array_reverse($__modCss, true) as $__re => $__f) if (preg_match($__re, $__p0) && !in_array($__f, $__pageCss, true)) array_unshift($__pageCss, $__f);
ob_start(); foreach ($__pageCss as $one): ?><link rel="stylesheet" href="/shop/assets/<?= View::e(basename($one)) ?>?v=<?= (int)@filemtime(__DIR__ . '/../assets/' . basename($one)) ?>"><?php endforeach; ?><?= \Shop\Assets::block((string)ob_get_clean(), 'css') /* ↑ стили страницы */ ?>
<script src="/shop/assets/theme.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/theme.js') ?>"></script>
<?php foreach ($ld as $one): ?>
<script type="application/ld+json"><?= json_encode($one, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_HEX_TAG | JSON_HEX_AMP) ?></script>
<?php endforeach; ?>
<meta name="csrf" content="<?= View::e($csrf) ?>">
<?php $__u = \Shop\Adapters::user(); if ($__u !== null && class_exists(\Shop\Account::class)): ?><meta name="favs" content="<?= View::e(implode(',', \Shop\Account::favoriteIds((int)$__u['id']))) ?>"><?php endif; ?>
<link rel="stylesheet" href="/shop/assets/password-visibility.css?v=6bfa4988d9bd">
</head>
<body data-city="<?= View::e($city['key']) ?>">
<?php if (\Shop\Http::publicTestStand()): /* деф. 23 РКН */ ?><div class="teststand" role="note" style="background:#fff4d6;color:#5a4300;text-align:center;padding:6px 12px;font-size:13px">Тестовый стенд: покупки учебные, деньги не списываются, товары не доставляются. Не вводите настоящие данные карты и паспорта.</div><?php endif; ?>
<?= View::part('header', ['cfg' => $cfg, 'city' => $city, 'tree' => $tree ?? \Shop\Catalog::tree(), 'csrf' => $csrf]) ?>
<main id="main">
<?= $content ?>
</main>
<?= View::part('footer', ['cfg' => $cfg]) ?>
<?php if (\Shop\Flags::on('shop.cookie_bar')): $__ckRec = \Shop\Flags::on('shop.product.seen'); /* 26.10: карточка вместо полосы; три равные кнопки (деф. 26 РКН — отказ не слабее согласия), ничего не включено заранее; логика — assets/cookie.js */ ?>
<section class="ck" id="ck" aria-labelledby="ckT" aria-describedby="ckD" hidden>
  <div class="ck-h"><span class="ck-i" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M12 2a10 10 0 1 0 10 10 4 4 0 0 1-4.6-4.3A4 4 0 0 1 12.6 2.6 10 10 0 0 0 12 2Zm-4 6.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3Zm1 6a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3Zm6-1a1.2 1.2 0 1 1 0 2.4 1.2 1.2 0 0 1 0-2.4Z"/></svg></span><h2 class="ck-t" id="ckT">Мы используем cookie</h2></div>
  <p class="ck-d" id="ckD">Необходимые — вход, корзина, город, защита форм — работают всегда. Статистику<?= $__ckRec ? ' и рекомендации' : '' ?> включим, только если вы разрешите. Отказ не мешает покупкам.</p>
  <p class="ck-l"><a href="/shop/info/cookies/" target="_blank" rel="noopener">Политика cookie</a> · <a href="/shop/info/politika-konfidencialnosti/" target="_blank" rel="noopener">Политика конфиденциальности (обработки персональных данных)</a></p>
  <div class="ck-b"><button class="btn ck-btn" type="button" data-ck="all">Принять все</button><button class="btn ck-btn" type="button" data-ck="min">Только необходимые</button><button class="btn ck-btn" type="button" data-ck-open aria-haspopup="dialog">Настроить</button></div>
</section>
<div class="ckm" id="ckM" hidden><div class="ckm-d" role="dialog" aria-modal="true" aria-labelledby="ckMT" aria-describedby="ckMD">
  <h2 id="ckMT">Настройки cookie</h2>
  <p class="ck-d" id="ckMD">Дополнительные cookie выключены, пока вы их не включите. Выбор действует год; изменить его можно на странице «Политика cookie» и в настройках кабинета.</p>
  <ul class="ckm-l">
    <li><div class="ckm-row" style="cursor:default"><span><b>Необходимые</b><small>Вход в кабинет, корзина, выбранный город, защита форм от подделки. Без них магазин не работает, поэтому они не отключаются.</small></span><span class="ckm-al">Всегда включены</span></div></li>
    <li><label class="ckm-row"><span><b id="ckSn">Статистика</b><small>Какие страницы и товары смотрят, что ищут — чтобы улучшать магазин. Только для нас, третьим лицам не передаётся.</small><span class="ckm-st" id="ckSs" aria-hidden="true">Выключено</span></span><span class="ckm-swb"><input class="ckm-sw" type="checkbox" role="switch" data-ck-s data-ck-first aria-labelledby="ckSn" aria-describedby="ckSd ckSs"></span></label><span id="ckSd" hidden>Cookie vs_sid и vs_vid, срок 1 год.</span></li>
    <?php if ($__ckRec): ?><li><label class="ckm-row"><span><b id="ckRn">Рекомендации по просмотрам</b><small>Полка «Вы недавно смотрели»: последние товары запоминаются только в вашем браузере, на сервер история не уходит.</small><span class="ckm-st" id="ckRs" aria-hidden="true">Выключено</span></span><span class="ckm-swb"><input class="ckm-sw" type="checkbox" role="switch" data-ck-r aria-labelledby="ckRn" aria-describedby="ckRd ckRs"></span></label><span id="ckRd" hidden>Хранится в браузере до 20 товаров.</span></li><?php endif; ?>
  </ul>
  <p class="ck-l"><a href="/shop/info/cookies/" target="_blank" rel="noopener">Политика cookie</a> · <a href="/shop/info/politika-konfidencialnosti/" target="_blank" rel="noopener">Политика конфиденциальности (обработки персональных данных)</a></p>
  <div class="ckm-b"><button class="btn ck-btn" type="button" data-ck-save>Сохранить выбор</button><button class="btn ck-btn" type="button" data-ck-cancel>Отмена</button></div>
</div></div>
<?php endif; ?>
<div class="toast" id="toast" role="status" aria-live="polite"></div>
<div class="ov" id="ov" hidden><div class="dlg" role="dialog" aria-modal="true"><button class="x" id="dlgX" aria-label="Закрыть">×</button><h3 id="dlgT"></h3><div id="dlgB"></div></div></div>
<button class="btn totop" id="toTop" hidden aria-label="Наверх">↑ Наверх</button>
<?php $__path = (string)parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH); if (!str_starts_with($__path, '/shop/admin/')): ?><?= View::part('help_widget', ['csrf' => $csrf]) ?><?php endif; // 26.10: «Помощь» — кроме админки ?>
<?php ob_start(); // 26.10 «Вес и скорость»: общие скрипты ниже → одна склейка (порядок выполнения defer тот же) ?>
<script src="/shop/assets/shop.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/shop.js') ?>" defer></script>
<?php if (\Shop\Flags::on('shop.cookie_bar')): ?><script src="/shop/assets/cookie.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/cookie.js') ?>" defer></script><?php endif; // 26.10: выбор cookie ?>
<script src="/shop/assets/help.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/help.js') ?>" defer></script>
<?php if (\Shop\Flags::on('shop.help.topics')): ?><script src="/shop/assets/help_assist.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/help_assist.js') ?>" defer></script><?php endif; // Э33 ?>
<?php if (\Shop\Flags::on('shop.ads.enabled')): ?><script src="/shop/assets/ads-track.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/ads-track.js') ?>" defer></script><?php endif; ?>
<?php if (\Shop\Flags::on('shop.stats.enabled') && \Shop\Flags::on('shop.stats.events')): ?><script src="/shop/assets/stats-client.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/stats-client.js') ?>" defer></script><?php endif; ?>
<script src="/shop/assets/header.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/header.js') ?>" defer></script>
<?php if ($__hv1): ?><script src="/shop/assets/header_v1.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/header_v1.js') ?>" defer></script><?php endif; // Э37 ?>
<script src="/shop/assets/suggest.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/suggest.js') ?>" defer></script>
<script src="/shop/assets/formerr.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/formerr.js') ?>" defer></script><?php // ОТЧЁТЫ/12: понятные ошибки всех форм (касса — свой модуль) ?>
<?= \Shop\Assets::block((string)ob_get_clean(), 'js') /* ↑ общие скрипты */ ?><?php ob_start(); foreach ($js ?? [] as $one): ?><script src="/shop/assets/<?= View::e(basename($one)) ?>?v=<?= (int)@filemtime(__DIR__ . '/../assets/' . basename($one)) ?>" defer></script><?php endforeach; ?><?= \Shop\Assets::block((string)ob_get_clean(), 'js') /* ↑ скрипты страницы */ ?>
<script src="/shop/assets/password-visibility.js?v=d5d61cccb271" defer></script>
</body>
</html>
