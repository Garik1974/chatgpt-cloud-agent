<?php
/* ВикСейл — ЛК «Форма подачи объявления»: /account/add-ad (новое) и /account/edit-ad?id=ID (правка). Вставить ВНУТРЬ <main class="lk-main">
   шаблона кабинета ВМЕСТО старой формы (старую форму не удалять — оставить файлом-копией .bak-20261016, см. PROTOCOL этап 1).
   В меню кабинета активного пункта нет (подача — отдельная страница). В <head> должен быть <meta name="csrf-token" content="…">.
   Блок «Место на карте» (пакет 27) вставляется ВНУТРЬ корня формы, как ниже: форма сама перенесёт его в шаг «Где и как передать».
   data-listing заполняется ТОЛЬКО на /account/edit-ad (владельца проверяет сервер). Внешних шрифтов/библиотек нет. */
$vslIsEdit  = strpos((string)parse_url($_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH), '/account/edit-ad') === 0;
$vslListing = $vslIsEdit && isset($_GET['id']) && ctype_digit((string)$_GET['id']) ? (int)$_GET['id'] : 0;
$vslDraft = !$vslIsEdit && isset($_GET['draft']) && ctype_digit((string)$_GET['draft']) && (int)$_GET['draft'] > 0 ? (int)$_GET['draft'] : 0;
?>
<link rel="stylesheet" href="/css/vs-lk-core.min.css?v=1.0">
<link rel="stylesheet" href="/css/vs-lk-location.min.css?v=1.0">
<link rel="stylesheet" href="/css/vs-lk-addad.min.css?v=1.0">
<link rel="stylesheet" href="/css/vs-lk-contact.min.css?v=1.0"><!-- пакет 42: окно «Связь и номер» -->
<link rel="stylesheet" href="/css/vs-lk-video.min.css?v=1.0"><!-- пакет 43: фото и видео (пакеты, места, плашки проверки) -->
<link rel="stylesheet" href="/css/vs-suggest.min.css?v=1.0"><link rel="stylesheet" href="/css/vs-pick.min.css?v=1.0"><link rel="stylesheet" href="/css/vs-catpick.min.css?v=1.0"><!-- 18.10: «Подсказчик категорий» ядра --><!-- 18.10: помощник выбора ядра (если уже стоят в общем шаблоне — не дублировать) -->
<?php if (!function_exists('vsMediaNum') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/media/VsMediaRules.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/media/VsMediaRules.php'; /* 19.10: предел фото — из правил (пакет 73) */ ?>
<div class="vsl" id="vslAddAd" data-vsl-root data-api="/api/v7/lk/addad" data-extra="/js/vs-lk-addad-extra.min.js?v=1.3.pub1" data-listing="<?= $vslListing ?: '' ?>" data-draft="<?= $vslDraft ?: '' ?>" data-photo-max-kb="<?= function_exists('vsMediaNum') ? (int)vsMediaNum('listing_photo', 'src_max_kb', 10240) : 10240 ?>">
  <noscript><p>Для подачи объявления включите JavaScript в браузере.</p></noscript>
  <div id="vslAddLocHold" hidden>
    <div class="vsl" id="vslLocation" data-vsl-root data-mode="goods" data-api="/api/v7/lk/location" data-listing="<?= $vslListing ?: '' ?>" data-photo-max-kb="<?= function_exists('vsMediaNum') ? (int)vsMediaNum('listing_photo', 'src_max_kb', 10240) : 10240 ?>"></div>
  </div>
</div>
<?php /* Рекламное место пакета 28 «Карта рекламных мест»: код addad_side, 300×250 (в колонке 240 px — пропорционально).
   Креатив рисует ТОЛЬКО сервер (erid, плашка «Реклама», окно «i» — правила пакета 28). Нет активной кампании — пусто, блок скрыт, места не занимает. */ ?>
<div id="vslAddAdSlot" data-ad-place="addad_side" hidden><?= function_exists('vsAdsRenderSlot') ? vsAdsRenderSlot('addad_side') : '' ?></div>
<?php /* ВикДруг v2.1 — место «published» (экран «Объявление отправлено», карта размещения №1). Пакет «00_ВикДруг — плашка поддержки».
   Сервер кладёт плашку в <template> (только вошедшему, не ВикДругу, не на правке); форма сама вставит её под кнопками экрана «Готово»:
   широкую — не чаще раза в 14 дней, иначе строку. На шагах формы плашки НЕТ (правило «никогда — когда человек занят»). */ ?>
<?php if (!$vslIsEdit && function_exists('vsSupportPlace') && isset($pdo) && $pdo instanceof PDO): ?>
<link rel="stylesheet" href="/css/vs-support.min.css?v=2.1">
<?= vsSupportPlace($pdo, $user ?? null, 'published') ?>
<script src="/js/vs-support.min.js?v=2.1" defer></script>
<?php endif; ?>
<?php
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsCatTree.php';
$vsFormCatVersion = (string)(vscatPayload()['v'] ?? '');
?>
<script>window.VS_CATPICK_V = <?= json_encode($vsFormCatVersion, JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT) ?>;</script>
<script src="/js/vs-lk-core.min.js?v=1.0" defer></script>
<script src="/js/vs-lk-location.min.js?v=1.0.form1" defer></script>
<script src="/js/vs-lk-contact.min.js?v=1.0" defer></script><!-- пакет 42 -->
<script src="/js/vs-lk-video.min.js?v=1.0" defer></script><!-- пакет 43: ДО vs-lk-addad.min.js -->
<script src="/js/vs-suggest.min.js?v=1.1" defer></script><script src="/js/vs-pick.min.js?v=1.0" defer></script><script src="/js/vs-veh.min.js?v=1.0" defer></script><!-- 18.10: помощник выбора ядра + справочник ТС (пакет 48: /api/v7/dict, /api/v7/veh) -->
<script src="/js/vs-catpick.min.js?v=1.0" defer></script><!-- 18.10: «Подсказчик категорий» ядра (поле «Категория», дерево — /api/v7/cats) -->
<script src="/js/vs-lk-draft-select.js?v=1.2.edit1" defer></script>
<script src="/js/vs-lk-addad.min.js?v=1.4.pub1" defer></script>
