<?php
/* ВикСейл — ЛК «Кошелёк» (/account/wallet/). Вставить в шаблон кабинета ВНУТРЬ <main class="lk-main">.
   Меню: пункт «Кошелёк» → href="/account/wallet/", aria-current="page". Старый адрес /account/?tab=wallet → 301 сюда.
   В <head> должен быть <meta name="csrf-token" content="…"> (или window.VS_CSRF). Страница закрыта от поисковиков (noindex). */
?>
<link rel="stylesheet" href="/css/vs-lk-core.min.css?v=1.0">
<link rel="stylesheet" href="/css/vs-lk-wallet.min.css?v=1.0">
<div class="vsl" id="vslWallet" data-vsl-root data-api="/api/v7/lk/wallet">
  <noscript><p>Для работы раздела включите JavaScript.</p></noscript>
</div>
<script src="/js/vs-lk-core.min.js?v=1.0" defer></script>
<script src="/js/vs-lk-wallet.min.js?v=60a4ab5ac8ce" defer></script>
