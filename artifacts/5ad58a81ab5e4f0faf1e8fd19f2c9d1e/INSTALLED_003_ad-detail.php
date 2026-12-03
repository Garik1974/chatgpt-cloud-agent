<?php
declare(strict_types=1);
/**
 * Body fragment for the existing vsPage shell; no request, session, DB or API calls.
 * Visual source: original Ob'yavlenie.html, SHA256 5f433f93d87e76ddb620437d496555ff84b259b52be92f1141a281e85ff7b873.
 * Required server contract and source-tie gate: VIEW_MODEL.md in the preparation bundle.
 */
if (!isset($adView) || !is_array($adView)
    || !isset($adView['id']) || !is_int($adView['id']) || $adView['id'] < 1
    || !isset($adView['title']) || !is_string($adView['title']) || trim($adView['title']) === '') {
    throw new InvalidArgumentException('Invalid public ad view model');
}
$adText = static fn($value): string => is_string($value) ? $value : '';
$adEscape = static fn(string $value): string => htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');

// Policies must be constructed by trusted controller code, never hydrated from ad/user data.
$adPolicy = is_array($adView['policy'] ?? null) ? $adView['policy'] : [];
$adLocalUrl = static function ($value, bool $media = false): string {
    if (!is_string($value) || $value === '' || strlen($value) > 2048) return '';
    $probe = $value;
    for ($i = 0; $i < 4; $i++) {
        if ($probe === '' || $probe[0] !== '/' || str_starts_with($probe, '//')
            || preg_match('/[\x00-\x20\x7f\\\\<>"\x27`]/', $probe)) return '';
        $parts = parse_url($probe);
        if ($parts === false || isset($parts['scheme']) || isset($parts['host'])
            || isset($parts['user']) || isset($parts['pass'])) return '';
        $path = $parts['path'] ?? '';
        if (preg_match('~(?:^|/)\.{1,2}(?:/|$)~', $path)) return '';
        if ($media && (isset($parts['query']) || isset($parts['fragment'])
            || !preg_match('~\.(?:avif|webp|jpe?g|png|gif)\z~i', $path))) return '';
        $next = rawurldecode($probe);
        if ($next === $probe) return $value;
        $probe = $next;
    }
    return ''; // Do not admit ambiguous multiply encoded URLs.
};
$adApprovedUrl = static function ($value, string $kind) use ($adLocalUrl, $adPolicy): string {
    $safe = $adLocalUrl($value, $kind === 'media');
    $allowed = $adPolicy[$kind] ?? null;
    return $safe !== '' && is_array($allowed) && in_array($safe, $allowed, true) ? $safe : '';
};

$adPhotos = [];
foreach (array_slice(is_array($adView['photos'] ?? null) ? $adView['photos'] : [], 0, 30) as $adPhoto) {
    if (!is_array($adPhoto)) continue;
    $adSrc = $adApprovedUrl($adPhoto['src'] ?? null, 'media');
    if ($adSrc === '' || isset($adPhotos[$adSrc])) continue;
    $adPhotos[$adSrc] = [
        'src' => $adSrc,
        'thumb' => $adApprovedUrl($adPhoto['thumb'] ?? null, 'media') ?: $adSrc,
        'alt' => $adText($adPhoto['alt'] ?? null) ?: $adView['title'],
    ];
}
$adPhotos = array_values($adPhotos);
$adFallback = $adApprovedUrl($adView['category_icon'] ?? null, 'media');
$adCrumbs = is_array($adView['breadcrumbs'] ?? null) ? array_slice($adView['breadcrumbs'], 0, 8) : [];
$adPrice = $adText($adView['price_text'] ?? null);
$adMeta = $adText($adView['meta_text'] ?? null);
$adDescription = $adText($adView['description'] ?? null);
$adLocation = $adText($adView['location_text'] ?? null);
$adSeller = is_array($adView['seller'] ?? null) ? $adView['seller'] : [];
$adSellerName = $adText($adSeller['name'] ?? null);
$adSellerMeta = $adText($adSeller['meta_text'] ?? null);
$adSellerUrl = $adApprovedUrl($adSeller['url'] ?? null, 'navigation');
$adAvatar = $adApprovedUrl($adSeller['avatar_src'] ?? null, 'media');
$adInitial = '';
if ($adSellerName !== '' && preg_match('/\A./us', ltrim($adSellerName), $adMatch) === 1) $adInitial = $adMatch[0];
$adSafetyUrl = $adApprovedUrl($adView['safety_url'] ?? null, 'navigation');
$adActions = is_array($adView['actions'] ?? null) ? $adView['actions'] : [];
$adMessage = is_array($adActions['message'] ?? null) ? $adActions['message'] : [];
$adMessageUrl = ($adMessage['read_only'] ?? false) === true
    ? $adApprovedUrl($adMessage['url'] ?? null, 'navigation') : '';
$adFavoriteState = is_bool($adView['favorite_state'] ?? null) ? $adView['favorite_state'] : null;

// A confirmed ordinary HTML POST contract only. JSON/AJAX-only APIs need a separately reviewed native adapter.
$adPostContract = static function ($action) use ($adApprovedUrl): ?array {
    if (!is_array($action) || ($action['method'] ?? '') !== 'POST'
        || ($action['response'] ?? '') !== 'html_or_redirect') return null;
    $url = $adApprovedUrl($action['url'] ?? null, 'post');
    $csrf = $action['csrf'] ?? null;
    $fields = $action['fields'] ?? [];
    if ($url === '' || !is_array($csrf) || !is_string($csrf['name'] ?? null)
        || !preg_match('/\A[A-Za-z_][A-Za-z0-9_]{0,63}\z/', $csrf['name'])
        || in_array(strtolower($csrf['name']), ['method', '_method'], true)
        || !is_string($csrf['value'] ?? null) || $csrf['value'] === '' || strlen($csrf['value']) > 4096
        || !is_array($fields) || count($fields) > 16) return null;
    foreach ($fields as $name => $value) {
        if (!is_string($name) || !preg_match('/\A[A-Za-z_][A-Za-z0-9_]{0,63}\z/', $name)
            || $name === $csrf['name'] || in_array(strtolower($name), ['method', '_method'], true)
            || (!is_string($value) && !is_int($value)) || strlen((string)$value) > 4096) return null;
    }
    return ['url' => $url, 'csrf' => $csrf, 'fields' => $fields];
};
$adPhonePost = $adPostContract($adActions['phone'] ?? null);
$adFavoritePost = $adFavoriteState === null ? null : $adPostContract($adActions['favorite'] ?? null);
$adRenderPost = static function (?array $contract, string $label, string $action, ?bool $pressed = null) use ($adEscape): void {
    if ($contract !== null) {
        echo '<form method="post" action="'.$adEscape($contract['url']).'" class="ad-action" data-vs-ad-action="'.$adEscape($action).'">';
        echo '<input type="hidden" name="'.$adEscape($contract['csrf']['name']).'" value="'.$adEscape($contract['csrf']['value']).'">';
        foreach ($contract['fields'] as $name => $value) {
            echo '<input type="hidden" name="'.$adEscape($name).'" value="'.$adEscape((string)$value).'">';
        }
    }
    echo '<button class="btn" type="'.($contract !== null ? 'submit' : 'button').'"';
    if ($contract === null) echo ' disabled';
    if ($pressed !== null) echo ' aria-pressed="'.($pressed ? 'true' : 'false').'"';
    echo '>'.$adEscape($label).'</button>';
    if ($contract !== null) echo '</form>';
};
$adRelated = [];
$adRelatedKnown = array_key_exists('related', $adView) && is_array($adView['related']);
foreach (array_slice($adRelatedKnown ? $adView['related'] : [], 0, 4) as $adItem) {
    if (!is_array($adItem) || !is_int($adItem['id'] ?? null) || $adItem['id'] < 1 || $adItem['id'] === $adView['id']) continue;
    $adItemTitle = $adText($adItem['title'] ?? null);
    $adItemUrl = $adApprovedUrl($adItem['url'] ?? null, 'navigation');
    if ($adItemTitle === '' || $adItemUrl === '') continue;
    $adRelated[] = ['title' => $adItemTitle, 'url' => $adItemUrl,
        'price' => $adText($adItem['price_text'] ?? null),
        'src' => $adApprovedUrl($adItem['photo_src'] ?? null, 'media')];
}
$adPhotoId = 'vs-ad-photo-'.$adView['id'];
?>
<main class="vs-ad-detail" id="vsAdDetail">
  <?php if ($adCrumbs): ?>
  <nav class="crumbs" aria-label="Вы здесь">
    <?php $adCrumbShown = false; foreach ($adCrumbs as $adCrumb):
        if (!is_array($adCrumb) || $adText($adCrumb['label'] ?? null) === '') continue;
        $adCrumbUrl = $adApprovedUrl($adCrumb['url'] ?? null, 'navigation');
        if ($adCrumbShown): ?><span aria-hidden="true">›</span><?php endif; $adCrumbShown = true; ?>
      <?php if ($adCrumbUrl !== ''): ?><a href="<?= $adEscape($adCrumbUrl) ?>"><?= $adEscape($adCrumb['label']) ?></a><?php else: ?><span><?= $adEscape($adCrumb['label']) ?></span><?php endif; ?>
    <?php endforeach; ?>
  </nav>
  <?php endif; ?>
  <h1><?= $adEscape($adView['title']) ?></h1>
  <div class="grid">
    <div class="ad-content">
      <div class="ad-gallery" data-vs-ad-gallery>
        <div class="ph<?= !$adPhotos ? ' ph--none' : '' ?>" data-vs-ad-photo-slot>
          <?php if ($adPhotos): ?><img id="<?= $adEscape($adPhotoId) ?>" data-vs-ad-photo src="<?= $adEscape($adPhotos[0]['src']) ?>" alt="<?= $adEscape($adPhotos[0]['alt']) ?>" width="1200" height="900" decoding="async" fetchpriority="high"><?php elseif ($adFallback !== ''): ?><img src="<?= $adEscape($adFallback) ?>" width="96" height="96" alt="" decoding="async"><?php endif; ?>
          <span class="ad-gallery__fallback meta" data-vs-ad-photo-fallback<?= $adPhotos || $adFallback !== '' ? ' hidden' : '' ?>>Без фото</span>
        </div>
        <?php if (count($adPhotos) > 1): ?>
        <nav class="ad-gallery__thumbs" aria-label="Фотографии объявления">
          <?php foreach ($adPhotos as $adPhotoIndex => $adPhoto): ?>
          <a class="ad-gallery__thumb" href="<?= $adEscape($adPhoto['src']) ?>" data-vs-ad-photo-link data-vs-ad-photo-alt="<?= $adEscape($adPhoto['alt']) ?>" aria-controls="<?= $adEscape($adPhotoId) ?>" aria-label="Фотография <?= $adPhotoIndex + 1 ?> из <?= count($adPhotos) ?>"<?= $adPhotoIndex === 0 ? ' aria-current="true"' : '' ?>>
            <img src="<?= $adEscape($adPhoto['thumb']) ?>" width="96" height="72" alt="" loading="lazy" decoding="async">
            <span class="ad-sr-only"><?= $adPhotoIndex + 1 ?></span>
          </a>
          <?php endforeach; ?>
        </nav>
        <?php endif; ?>
        <p class="ad-sr-only" role="status" aria-live="polite" data-vs-ad-photo-status></p>
      </div>
      <h2>Описание</h2>
      <p class="ad-description"><?= $adEscape($adDescription !== '' ? $adDescription : 'Описание не указано.') ?></p>
      <h2>Расположение</h2>
      <p class="meta"><?= $adEscape($adLocation !== '' ? $adLocation : 'Расположение не указано.') ?></p>
    </div>
    <aside aria-label="Цена и продавец">
      <div class="box">
        <p class="price num"><?= $adEscape($adPrice !== '' ? $adPrice : 'Цена не указана') ?></p>
        <?php if ($adMeta !== ''): ?><p class="meta"><?= $adEscape($adMeta) ?></p><?php endif; ?>
        <?php if ($adMessageUrl !== ''): ?><a class="btn btn--main" href="<?= $adEscape($adMessageUrl) ?>">Написать сообщение</a><?php else: ?><button class="btn btn--main" type="button" disabled>Написать сообщение</button><?php endif; ?>
        <?php $adRenderPost($adPhonePost, 'Показать телефон', 'phone'); ?>
        <?php $adRenderPost($adFavoritePost, $adFavoriteState === true ? '♥ В избранном' : 'В избранное', 'favorite', $adFavoriteState); ?>
      </div>
      <?php if ($adSellerName !== ''): ?>
      <div class="box seller">
        <span class="av" aria-hidden="true"><?php if ($adAvatar !== ''): ?><img src="<?= $adEscape($adAvatar) ?>" alt="" width="44" height="44" loading="lazy" decoding="async"><?php else: ?><?= $adEscape($adInitial) ?><?php endif; ?></span>
        <div><b><?= $adEscape($adSellerName) ?></b><?php if ($adSellerMeta !== ''): ?><div class="meta"><?= $adEscape($adSellerMeta) ?></div><?php endif; ?><?php if ($adSellerUrl !== ''): ?><a href="<?= $adEscape($adSellerUrl) ?>">Все объявления продавца</a><?php endif; ?></div>
      </div>
      <?php endif; ?>
      <div class="box meta">Безопасно: не переводите предоплату незнакомым и не сообщайте коды из SMS.<?php if ($adSafetyUrl !== ''): ?> <a href="<?= $adEscape($adSafetyUrl) ?>">Как распознать мошенника</a><?php endif; ?></div>
    </aside>
  </div>
  <?php if ($adRelatedKnown): ?>
  <section class="ad-related" aria-labelledby="vsAdRelatedTitle">
    <h2 id="vsAdRelatedTitle">Похожие объявления</h2>
    <?php if ($adRelated): ?><div class="sim">
      <?php foreach ($adRelated as $adItem): ?><a href="<?= $adEscape($adItem['url']) ?>">
        <?php if ($adItem['src'] !== ''): ?><img src="<?= $adEscape($adItem['src']) ?>" width="400" height="300" alt="" loading="lazy" decoding="async"><?php else: ?><span class="sim__placeholder" aria-hidden="true">Без фото</span><?php endif; ?>
        <b class="num"><?= $adEscape($adItem['price'] !== '' ? $adItem['price'] : 'Цена не указана') ?></b>
        <span><?= $adEscape($adItem['title']) ?></span>
      </a><?php endforeach; ?>
    </div><?php else: ?><p class="meta">Похожих объявлений пока нет.</p><?php endif; ?>
  </section>
  <?php endif; ?>
</main>
