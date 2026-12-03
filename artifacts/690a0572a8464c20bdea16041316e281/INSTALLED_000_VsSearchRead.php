<?php
declare(strict_types=1);

require_once __DIR__ . '/VsAdDetailRead.php';
require_once __DIR__ . '/VsHomeFeed.php';

/** Ordinary public search only. No bootstrap, writes, providers or feature changes. */
final class VsSearchRead
{
    public const PAGE_SIZE = 50;

    public static function text($value, int $limit): string
    {
        if (!is_string($value)) return '';
        $value = trim((string) preg_replace('/[\x00-\x1f\x7f]/', '', $value));
        // PCRE keeps the UTF-8 limit valid even when mbstring is not installed.
        return preg_match('/\A.{0,' . $limit . '}/us', $value, $match) === 1 ? $match[0] : '';
    }

    public static function filters(array $query): array
    {
        $rawPage = $query['page'] ?? '1';
        $page = (is_string($rawPage) && preg_match('/\A[0-9]{1,19}\z/D', $rawPage))
            ? (vsAdDetailPositiveId(ltrim($rawPage, '0')) ?? 1) : 1;
        $city = self::text($query['city'] ?? '', 80);
        return [
            'q' => self::text($query['q'] ?? '', 120),
            'city' => $city === 'Вся Россия' ? '' : $city,
            'photo' => ($query['photo'] ?? '') === '1',
            'today' => ($query['today'] ?? '') === '1',
            'page' => $page,
            'theme' => in_array($query['theme'] ?? '', ['light', 'dark'], true) ? $query['theme'] : '',
        ];
    }

    /** Same public metadata definition as VsCategoryRead::plan(), without a category scope. */
    public static function plan(array $filters): array
    {
        $where = ["a.status='published'", 'a.hidden=0'];
        $params = [];
        if ($filters['q'] !== '') {
            $like = '%' . str_replace(['!', '%', '_'], ['!!', '!%', '!_'], $filters['q']) . '%';
            $where[] = "(a.title LIKE ? ESCAPE '!' OR a.description LIKE ? ESCAPE '!')";
            $params[] = $like;
            $params[] = $like;
        }
        if ($filters['city'] !== '') { $where[] = 'ci.name = ?'; $params[] = $filters['city']; }
        if ($filters['photo']) {
            $where[] = "EXISTS (SELECT 1 FROM vs_addad_photos ph WHERE ph.listing_id=a.id AND ph.user_id=a.user_id AND ph.file REGEXP '^[a-zA-Z0-9_-]{1,59}[.]webp$' AND BINARY RIGHT(ph.file,5)=BINARY '.webp')";
        }
        // Match the existing home feed's database-local current day exactly.
        if ($filters['today']) $where[] = 'a.published_at >= CURRENT_DATE AND a.published_at < CURRENT_DATE + INTERVAL 1 DAY';
        return [
            'from' => ' FROM `ads` a LEFT JOIN `cities` ci ON ci.id=a.city_id WHERE ' . implode(' AND ', $where),
            'params' => $params,
            'order' => 'a.published_at DESC, a.id DESC',
        ];
    }

    public static function pageUrl(array $filters, int $page, string $base = ''): string
    {
        $query = [];
        foreach (['q', 'city', 'theme'] as $name) if ($filters[$name] !== '') $query[$name] = $filters[$name];
        foreach (['photo', 'today'] as $name) if ($filters[$name]) $query[$name] = '1';
        if ($page > 1) $query['page'] = $page;
        return rtrim($base, '/') . '/search/' . ($query ? '?' . http_build_query($query, '', '&', PHP_QUERY_RFC3986) : '');
    }

    public static function priceText($price): string
    {
        $text = vsAdDetailPriceText($price);
        return $text === 'Цена не указана' ? 'договорная' : $text;
    }

    private static function statement(PDO $pdo, string $sql, array $params): PDOStatement
    {
        $statement = $pdo->prepare($sql);
        if (!$statement || !$statement->execute($params)) throw new RuntimeException('Search read failed');
        return $statement;
    }

    public static function load(PDO $pdo, string $siteRoot, array $filters): array
    {
        $plan = self::plan($filters);
        $count = self::statement($pdo, 'SELECT COUNT(*)' . $plan['from'], $plan['params'])->fetchColumn();
        if ($count === '0' || $count === 0) $total = 0;
        else $total = vsAdDetailPositiveId($count);
        if ($total === null) throw new UnexpectedValueException('Invalid search count');
        $pages = $total > 0 ? intdiv($total - 1, self::PAGE_SIZE) + 1 : 1;
        $page = min($filters['page'], $pages);
        $offset = ($page - 1) * self::PAGE_SIZE;
        $sql = 'SELECT a.id, a.title, a.price, a.published_at, ci.name AS city_name' . $plan['from']
            . ' ORDER BY ' . $plan['order'] . ' LIMIT ' . self::PAGE_SIZE . ' OFFSET ' . $offset;
        $rows = self::statement($pdo, $sql, $plan['params'])->fetchAll(PDO::FETCH_ASSOC);
        $ids = [];
        foreach ($rows as &$row) {
            $id = vsAdDetailPositiveId($row['id'] ?? null);
            if ($id === null) throw new UnexpectedValueException('Invalid public search id');
            $row['id'] = $id;
            $row['price_text'] = self::priceText($row['price'] ?? null);
            $ids[] = $id;
        }
        unset($row);
        // Check real files only for this page. Never drop rows after COUNT/pagination.
        // photo=1 counts the same owner-bound metadata as category; media integrity is separate.
        $photos = [];
        if ($ids) {
            try { $photos = vsHomePublishedPhotos($pdo, $siteRoot, $ids); }
            catch (Throwable $error) { error_log('public search preview unavailable'); }
        }
        return ['available' => true, 'status' => 200, 'filters' => $filters,
            'total' => $total, 'pages' => $pages, 'page' => $page, 'items' => $rows, 'photos' => $photos];
    }

    public static function unavailable(array $filters): array
    {
        return ['available' => false, 'status' => 503, 'filters' => $filters,
            'total' => null, 'pages' => 1, 'page' => 1, 'items' => [], 'photos' => []];
    }
}

/** Catch both connection and query failures before rendering a neutral public error. */
function vsSearchReadPage(callable $connection, string $siteRoot, array $query): array
{
    $filters = VsSearchRead::filters($query);
    try { return VsSearchRead::load($connection(), $siteRoot, $filters); }
    catch (Throwable $error) {
        error_log('public search read unavailable');
        return VsSearchRead::unavailable($filters);
    }
}
