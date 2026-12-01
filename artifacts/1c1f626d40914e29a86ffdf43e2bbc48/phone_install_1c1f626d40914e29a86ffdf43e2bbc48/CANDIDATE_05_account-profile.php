<?php
/* ВикСейл — ЛК «Управление профилем» (/account/profile/ — адрес УЖЕ ЕСТЬ на сайте, сохранить; старую разметку страницы — в .bak).
   Вставить в шаблон кабинета ВНУТРЬ <main class="lk-main">. Меню: «Управление профилем» → href="/account/profile/", aria-current="page".
   Якоря: /account/profile/#phone, #email, #delete (на них ссылаются другие страницы ЛК).
   В <head> — <meta name="csrf-token" content="…"> (или window.VS_CSRF). Страница закрыта от поисковиков (noindex). */
?>
<link rel="stylesheet" href="/css/vs-lk-core.min.css?v=1.0">
<link rel="stylesheet" href="/css/vs-lk-profile.min.css?v=1.0">
<link rel="stylesheet" href="/css/vs-lk-contact.min.css?v=1.0"><!-- пакет 42: окно «Связь и номер» -->
<div class="vsl" id="vslProfile" data-vsl-root data-api="/api/v7/lk/profile">
  <noscript><p>Для работы раздела включите JavaScript.</p></noscript>
</div>
<script src="/js/vs-lk-core.min.js?v=1.0" defer></script>
<script src="/js/vs-lk-contact.min.js?v=1.0" defer></script><!-- пакет 42, ДО страницы -->
<script src="/js/vs-lk-profile.min.js?v=1.0" defer></script>
<?php require __DIR__ . "/account-phone-section.php"; ?>
<?php require __DIR__ . "/owner-profile-section.php"; ?>
