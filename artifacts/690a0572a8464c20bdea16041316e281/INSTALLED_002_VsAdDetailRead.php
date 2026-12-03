<?php
declare(strict_types=1);

/**
 * Read-only public ad view model for templates/ad-detail.php.
 *
 * No bootstrap, global DB lookup, session change, provider, feature toggle or
 * API invocation. The controller supplies its existing PDO and canonical site
 * root, handles null as 404, and retains its neutral public exception response.
 *
 * Proven data contract: fresh metadata e202530ae0c84f7bb7f58e0dac1e2220 and
 * public aggregates ed34642538864817938ddf944ab12df2. Published-photo boundary
 * remains the native VsHomeFeed contract. Only an active, non-deleted owner's
 * masked public name is read; contact/favorite/profile/avatar actions stay unbound.
 */

/** Native bigint amounts stay decimal strings; no float or JSON number roundtrip. */
function vsAdDetailPriceText($price): string
{
    if ($price === null) return 'Цена не указана';
    if (is_int($price)) $price = (string) $price;
    if (!is_string($price) || !preg_match('~\A-?(?:0|[1-9][0-9]{0,18})\z~D', $price)) {
        throw new UnexpectedValueException('Invalid native ad price');
    }
    // ads.price is a signed BIGINT. A malformed/out-of-range value must not be
    // silently rounded, clamped or displayed as a credible price.
    $negative = str_starts_with($price, '-');
    $absolute = $negative ? substr($price, 1) : $price;
    $maximum = $negative ? '9223372036854775808' : '9223372036854775807';
    if (strlen($absolute) > strlen($maximum)
        || (strlen($absolute) === strlen($maximum) && strcmp($absolute, $maximum) > 0)) {
        throw new UnexpectedValueException('Native ad price out of range');
    }
    // The existing public ad renderer treats non-positive amounts as unspecified.
    // RUB is its existing display convention; no currency field is invented.
    if ($negative || $price === '0') return 'Цена не указана';
    return (string) preg_replace('/\B(?=(?:[0-9]{3})+(?![0-9]))/', "\u{00A0}", $price) . ' ₽';
}

/** Format the stored wall-clock timestamp without inventing a timezone/created date. */
function vsAdDetailPublishedText($publishedAt): string
{
    if (!is_string($publishedAt) || !preg_match('~\A([0-9]{4})-([0-9]{2})-([0-9]{2}) ([0-9]{2}):([0-9]{2}):([0-9]{2})\z~D', $publishedAt, $m)) return '';
    if (!checkdate((int) $m[2], (int) $m[3], (int) $m[1])
        || (int) $m[4] > 23 || (int) $m[5] > 59 || (int) $m[6] > 59) return '';
    return 'Опубликовано ' . $m[3] . '.' . $m[2] . '.' . $m[1] . ' ' . $m[4] . ':' . $m[5];
}

/** Prevent bigint casts from silently producing an unrelated positive identifier. */
function vsAdDetailPositiveId($value): ?int
{
    if (is_int($value)) return $value > 0 ? $value : null;
    if (!is_string($value) || !preg_match('~\A[1-9][0-9]*\z~D', $value)) return null;
    $maximum = (string) PHP_INT_MAX;
    if (strlen($value) > strlen($maximum)
        || (strlen($value) === strlen($maximum) && strcmp($value, $maximum) > 0)) return null;
    return (int) $value;
}

/** Same public-name masking as native vfvName/vchName; never expose contact text. */
function vsAdDetailSellerName($raw): string
{
    if (!is_string($raw) || preg_match('//u', $raw) !== 1) return 'Пользователь';
    $name = trim((string) (preg_replace('/\s+/u', ' ', $raw) ?? ''));
    if ($name === '' || str_contains($name, '@')
        || preg_match_all('/\p{Nd}/u', $name) >= 5) return 'Пользователь';
    // Native public-name helpers require mbstring. Fail closed if unavailable.
    if (!function_exists('mb_substr') || !function_exists('mb_strtoupper')) return 'Пользователь';
    $parts = explode(' ', $name);
    $first = mb_substr($parts[0], 0, 40, 'UTF-8');
    return isset($parts[1]) && $parts[1] !== ''
        ? $first . ' ' . mb_strtoupper(mb_substr($parts[1], 0, 1, 'UTF-8'), 'UTF-8') . '.' : $first;
}

/** SQL presence flag is produced only by the active, non-deleted owner join. */
function vsAdDetailSeller(array $ad): ?array
{
    if ((string) ($ad['seller_public'] ?? '') !== '1') return null;
    // No internal/public user ID, full surname, avatar, profile URL or fabricated metadata.
    return ['name' => vsAdDetailSellerName($ad['seller_name'] ?? null)];
}

/** Exact canonical directory only: no linked/outside uploads or category folders. */
function vsAdDetailDirectory(string $siteRoot, array $parts): ?string
{
    $siteRoot = rtrim($siteRoot, '/\\');
    if ($siteRoot === '' || realpath($siteRoot) !== $siteRoot || !is_dir($siteRoot)) return null;
    $path = $siteRoot;
    foreach ($parts as $part) {
        $path .= DIRECTORY_SEPARATOR . $part;
        if (realpath($path) !== $path || !is_dir($path)) return null;
    }
    return $path;
}

/** Pure filename rule plus exact on-disk boundary; never accepts stored URLs. */
function vsAdDetailPhotoUrl(string $photoRoot, $file): ?string
{
    if (!is_string($file) || !preg_match('~\A[a-zA-Z0-9_-]{1,59}\.webp\z~D', $file)) return null;
    $path = $photoRoot . DIRECTORY_SEPARATOR . $file;
    if (realpath($photoRoot) !== $photoRoot || !is_dir($photoRoot)
        || realpath($path) !== $path || !is_file($path)) return null;
    return '/uploads/ads/new/' . $file;
}

/** Valid published photos in native position/id order, up to 30 unique images/ad. */
function vsAdDetailPublishedPhotos(PDO $pdo, string $siteRoot, array $adIds): array
{
    $ids = [];
    foreach ($adIds as $value) {
        $id = vsAdDetailPositiveId($value);
        if ($id !== null) $ids[$id] = $id;
    }
    if ($ids === []) return [];
    if (count($ids) > 5) throw new InvalidArgumentException('Public ad photo scope exceeded');
    $root = vsAdDetailDirectory($siteRoot, ['uploads', 'ads', 'new']);
    if ($root === null) return [];
    $marks = implode(',', array_fill(0, count($ids), '?'));
    $statement = $pdo->prepare(
        "SELECT p.listing_id, p.file
         FROM vs_addad_photos p
         INNER JOIN ads a ON a.id = p.listing_id AND a.user_id = p.user_id
         WHERE p.listing_id IN ($marks) AND a.status = 'published' AND a.hidden = 0
         ORDER BY p.listing_id, p.position, p.id"
    );
    $statement->execute(array_values($ids));
    $groups = [];
    while ($row = $statement->fetch(PDO::FETCH_ASSOC)) {
        $id = vsAdDetailPositiveId($row['listing_id'] ?? null);
        if ($id === null || !isset($ids[$id]) || count($groups[$id] ?? []) >= 30) continue;
        $url = vsAdDetailPhotoUrl($root, $row['file'] ?? null);
        if ($url !== null) $groups[$id][$url] = $url;
    }
    foreach ($groups as $id => $urls) $groups[$id] = array_values($urls);
    return $groups;
}

/** Preserve the existing category icon contract; no filename guessing. */
function vsAdDetailCategoryIcon(string $siteRoot, $icon): ?string
{
    if (!is_string($icon) || !preg_match('~\A/?assets/cat/([a-z0-9_]+)\.webp\z~D', $icon, $m)) return null;
    $root = vsAdDetailDirectory($siteRoot, ['assets', 'cat']);
    if ($root === null) return null;
    $path = $root . DIRECTORY_SEPARATOR . $m[1] . '.webp';
    return realpath($path) === $path && is_file($path) ? '/assets/cat/' . $m[1] . '.webp' : null;
}

/** Build the agreed fragment contract from already-selected public records. */
function vsAdDetailViewModel(array $ad, array $photos, ?array $related, ?string $categoryIcon): array
{
    $id = vsAdDetailPositiveId($ad['id'] ?? null);
    $title = $ad['title'] ?? null;
    if ($id === null || !is_string($title) || trim($title) === ''
        || ($ad['status'] ?? null) !== 'published' || (string) ($ad['hidden'] ?? '') !== '0') {
        throw new UnexpectedValueException('Invalid public ad record');
    }
    $navigation = ['/', '/category/'];
    $breadcrumbs = [['label' => 'Главная', 'url' => '/'], ['label' => 'Все категории', 'url' => '/category/']];
    $slug = $ad['category_slug'] ?? null;
    $categoryName = $ad['category_name'] ?? null;
    $categoryActive = (string) ($ad['category_active'] ?? '') === '1';
    if ($categoryActive && is_string($slug) && preg_match('~\A[a-z0-9]+(?:-[a-z0-9]+)*\z~D', $slug)
        && is_string($categoryName) && trim($categoryName) !== '') {
        $url = '/category/' . $slug . '/';
        $navigation[] = $url;
        $breadcrumbs[] = ['label' => $categoryName, 'url' => $url];
    }
    $images = [];
    $media = [];
    // Photos come only from the read helper above. This seam still rejects
    // arbitrary URLs if called directly from a controller or an isolated gate.
    foreach (array_slice($photos, 0, 30) as $url) {
        if (!is_string($url) || !preg_match('~\A/uploads/ads/new/[a-zA-Z0-9_-]{1,59}\.webp\z~D', $url) || isset($media[$url])) continue;
        $media[$url] = $url;
        $images[] = ['src' => $url, 'thumb' => $url, 'alt' => $title];
    }
    if (!$categoryActive || $categoryIcon === null
        || !preg_match('~\A/assets/cat/[a-z0-9_]+\.webp\z~D', $categoryIcon)) $categoryIcon = null;
    if ($categoryIcon !== null) $media[$categoryIcon] = $categoryIcon;
    $items = $related === null ? null : [];
    foreach ($related ?? [] as $row) {
        if (count($items) >= 4) break;
        if (!is_array($row) || ($row['status'] ?? null) !== 'published' || (string) ($row['hidden'] ?? '') !== '0') continue;
        $otherId = vsAdDetailPositiveId($row['id'] ?? null);
        if ($otherId === null || $otherId === $id || !is_string($row['title'] ?? null) || trim($row['title']) === '') continue;
        $url = '/ad/' . $otherId . '/';
        $navigation[] = $url;
        $image = $row['photo_src'] ?? null;
        if (!is_string($image) || !preg_match('~\A/uploads/ads/new/[a-zA-Z0-9_-]{1,59}\.webp\z~D', $image)) $image = null;
        if ($image !== null) $media[$image] = $image;
        $items[] = ['id' => $otherId, 'title' => $row['title'], 'url' => $url,
                    'price_text' => vsAdDetailPriceText($row['price'] ?? null), 'photo_src' => $image];
    }
    $city = is_string($ad['city_name'] ?? null) ? trim($ad['city_name']) : '';
    $published = vsAdDetailPublishedText($ad['published_at'] ?? null);
    return [
        'id' => $id,
        'title' => $title,
        'description' => is_string($ad['description'] ?? null) ? $ad['description'] : '',
        'price_text' => vsAdDetailPriceText($ad['price'] ?? null),
        'meta_text' => implode(' · ', array_values(array_filter([$city, $published], static fn(string $s): bool => $s !== ''))),
        // No loc_address/street/house/coordinates are selected or disclosed.
        'location_text' => $city,
        'breadcrumbs' => $breadcrumbs,
        'photos' => $images,
        'category_icon' => $categoryIcon,
        'related' => $items,
        'seller' => vsAdDetailSeller($ad),
        'favorite_state' => null,
        'actions' => [],
        'policy' => ['media' => array_values($media), 'navigation' => array_values(array_unique($navigation)), 'post' => []],
        // Internal integration evidence; the public template does not render it.
        '_contract_gaps' => ['PUBLIC_SELLER_PROFILE_URL_AND_AVATAR_UNBOUND', 'FAVORITES_NATIVE_ROUTE_AND_ADS_ADAPTER_UNBOUND',
                             'MESSAGES_OPEN_IS_MUTATING_JSON_POST_AND_ADS_ADAPTER_UNBOUND', 'PUBLIC_PHONE_REVEAL_CONTRACT_UNVERIFIED'],
    ];
}

function vsAdDetailRead(PDO $pdo, string $siteRoot, int $adId): ?array
{
    if ($adId < 1) return null;
    $statement = $pdo->prepare(
        "SELECT a.id, a.title, a.description, CAST(a.price AS CHAR) AS price,
                a.status, a.hidden, a.category_id, a.published_at,
                ci.name AS city_name,
                c.name AS category_name, c.slug AS category_slug,
                c.icon AS category_icon, c.active AS category_active,
                CASE WHEN u.id IS NOT NULL THEN 1 ELSE 0 END AS seller_public,
                u.name AS seller_name
         FROM ads a
         LEFT JOIN cities ci ON ci.id = a.city_id
         LEFT JOIN categories c ON c.id = a.category_id
         LEFT JOIN users u ON u.id = a.user_id AND u.status = 'active' AND u.deleted_at IS NULL
         WHERE a.id = ? AND a.status = 'published' AND a.hidden = 0
         LIMIT 1"
    );
    $statement->execute([$adId]);
    $ad = $statement->fetch(PDO::FETCH_ASSOC);
    if ($ad === false) return null;
    $related = null;
    $categoryId = vsAdDetailPositiveId($ad['category_id'] ?? null);
    if ($categoryId !== null) {
        $similar = $pdo->prepare(
            "SELECT id, title, CAST(price AS CHAR) AS price, status, hidden
             FROM ads
             WHERE category_id = ? AND id <> ? AND status = 'published' AND hidden = 0
             ORDER BY published_at DESC, id DESC
             LIMIT 4"
        );
        $similar->execute([$categoryId, $adId]);
        $related = $similar->fetchAll(PDO::FETCH_ASSOC);
    }
    $ids = [$adId];
    foreach ($related ?? [] as $row) $ids[] = $row['id'];
    $photos = vsAdDetailPublishedPhotos($pdo, $siteRoot, $ids);
    if ($related !== null) {
        foreach ($related as &$row) {
            $id = vsAdDetailPositiveId($row['id'] ?? null);
            $row['photo_src'] = $id === null ? null : ($photos[$id][0] ?? null);
        }
        unset($row);
    }
    $icon = (string) ($ad['category_active'] ?? '') === '1'
        ? vsAdDetailCategoryIcon($siteRoot, $ad['category_icon'] ?? null) : null;
    return vsAdDetailViewModel($ad, $photos[$adId] ?? [], $related, $icon);
}
