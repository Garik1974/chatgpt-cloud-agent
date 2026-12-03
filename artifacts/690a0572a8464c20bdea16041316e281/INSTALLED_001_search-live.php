<?php
declare(strict_types=1);
// Existing search page structure; controller supplies only the read model and base URL.
$e = static fn($value): string => htmlspecialchars((string) $value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
$q = $search['filters']['q'];
$city = $search['filters']['city'];
?>
<div class="vs-page vs-search">
  <div class="crumb"><a href="<?= $e($base . '/') ?>">Главная</a> / Поиск</div>
  <h1><?= $q !== '' ? 'Поиск: ' . $e($q) : 'Все объявления' ?></h1>
  <?php if (!$search['available']): ?>
    <div class="vs-empty" role="status">Поиск временно недоступен. Попробуйте ещё раз позже.</div>
  <?php else: ?>
    <p class="sub">Найдено объявлений: <b><?= $search['total'] ?></b><?= $city !== '' ? ' · ' . $e($city) : '' ?><?= $search['filters']['photo'] ? ' · С фото' : '' ?><?= $search['filters']['today'] ? ' · За сегодня' : '' ?></p>
    <?php if (!$search['items']): ?>
      <div class="vs-empty">По вашему запросу ничего не найдено. <a href="<?= $e($base . '/') ?>">На главную</a></div>
    <?php else: ?>
      <div class="vs-grid">
      <?php foreach ($search['items'] as $a):
          $published = is_string($a['published_at'] ?? null) ? strtotime($a['published_at']) : false;
          $ago = '';
          if ($published !== false) {
              $mins = max(0, (int) round((time() - $published) / 60));
              $ago = $mins < 60 ? $mins . ' мин назад' : ($mins < 1440 ? (int) round($mins / 60) . ' ч назад' : (int) round($mins / 1440) . ' дн назад');
          }
          $photo = $search['photos'][$a['id']] ?? null;
      ?>
        <a class="vs-card" href="<?= $e($base . '/ad/' . $a['id'] . '/') ?>">
          <?php if ($photo !== null): ?>
            <img class="vs-search-photo" src="<?= $e($base . $photo) ?>" alt="" width="400" height="300" loading="lazy" decoding="async">
          <?php else: ?>
            <div class="vs-search-photo vs-search-photo-empty"><?= $search['filters']['photo'] ? 'Фото недоступно' : 'Нет фото' ?></div>
          <?php endif; ?>
          <div class="title"><?= $e($a['title']) ?></div>
          <div class="price"><?= $e($a['price_text']) ?></div>
          <div class="meta"><?= $e($a['city_name'] ?: 'Вся Россия') ?><?= $ago !== '' ? ' · ' . $e($ago) : '' ?></div>
        </a>
      <?php endforeach; ?>
      </div>
    <?php endif; ?>
    <?php if ($search['pages'] > 1): ?>
      <p class="sub vs-search-page-info">Страница <?= $search['page'] ?> из <?= $search['pages'] ?></p>
      <nav class="vs-search-pagination" aria-label="Страницы поиска">
        <?php if ($search['page'] > 1): ?><a class="btn" rel="prev" href="<?= $e(VsSearchRead::pageUrl($search['filters'], $search['page'] - 1, $base)) ?>">← Назад</a><?php endif; ?>
        <?php for ($p = max(1, $search['page'] - 2); $p <= min($search['pages'], $search['page'] + 2); $p++): ?>
          <a class="btn" href="<?= $e(VsSearchRead::pageUrl($search['filters'], $p, $base)) ?>"<?= $p === $search['page'] ? ' aria-current="page"' : '' ?>><?= $p ?></a>
        <?php endfor; ?>
        <?php if ($search['page'] < $search['pages']): ?><a class="btn" rel="next" href="<?= $e(VsSearchRead::pageUrl($search['filters'], $search['page'] + 1, $base)) ?>">Вперёд →</a><?php endif; ?>
      </nav>
    <?php endif; ?>
  <?php endif; ?>
</div>
