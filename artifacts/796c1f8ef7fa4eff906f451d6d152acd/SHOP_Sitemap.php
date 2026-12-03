<?php
// ВикСейл / VikSale /shop/ — Sitemap: /shop/sitemap.xml (кэш в файл на 6 часов; на хостинге — cron/sitemap.php). Автор: агент Claude, 25.10.2026.
// Э27 (26.10): типы страниц, частота и приоритет — из «SEO → Sitemap» (SeoAdmin::sitemapSettings); пустые разделы — по флагу shop.seo.sitemap_skip_empty;
// больше 50 000 адресов — /shop/sitemap.xml становится индексом частей /shop/sitemap.xml?part=N; страницы городов и посадочные фильтров — при своих флагах.
declare(strict_types=1);

namespace Shop;

final class Sitemap
{
    public const TTL = 6 * 3600;
    public const PART = 50000;

    public static function cacheFile(int $part = 0): string
    {
        return dirname(__DIR__, 2) . '/uploads/shop/sitemap-cache' . ($part > 0 ? '-' . $part : '') . '.xml';
    }

    public static function xml(int $part = 0): string
    {
        $f = self::cacheFile($part);
        if (is_file($f) && filemtime($f) > time() - self::TTL) {
            return (string)file_get_contents($f);
        }
        // «Требует проверки» п. 3 (итог-код): части сверх реального числа не строим и не кэшируем — 404
        if ($part > 0 && !is_file($f) && $part > max(1, (int)ceil(self::count() / self::PART))) Http::notFound();
        $x = self::build($part);
        @file_put_contents($f, $x);
        return $x;
    }

    /** Сбросить кэш всех частей (кнопка «Пересобрать», смена настроек). */
    public static function clear(): void
    {
        foreach (glob(dirname(__DIR__, 2) . '/uploads/shop/sitemap-cache*.xml') ?: [] as $f) @unlink($f);
    }

    /** Все адреса: [loc, lastmod|null, freq, priority]. */
    public static function urls(): array
    {
        $seo = class_exists(SeoAdmin::class);
        $cfg = $seo ? SeoAdmin::sitemapSettings() : [];
        $on = fn(string $t) => $cfg === [] || ($cfg[$t]['on'] ?? true);
        $fq = fn(string $t, string $d) => $cfg[$t]['freq'] ?? $d;
        $pr = fn(string $t, string $d) => $cfg[$t]['priority'] ?? $d;
        $skip = $seo && Flags::on('shop.seo.sitemap_skip_empty');
        $cnt = fn(string $w, int $id) => $skip ? SeoAdmin::scopeStats($w, $id)[0] : 1;
        $urls = [];
        if ($on('home')) $urls[] = ['/shop/', date('c'), $fq('home', 'daily'), $pr('home', '1.0')];
        $cities = $seo && Flags::on('shop.seo.city_pages') && $on('city') ? SeoAdmin::cityPages() : [];
        foreach (Catalog::tree() as $s) {
            if ($on('section') && $cnt('section', (int)$s['id']) > 0) {
                $urls[] = [Seo::sectionUrl([$s]), null, $fq('section', 'daily'), $pr('section', '0.8')];
                foreach ($cities as $ck) $urls[] = [Seo::sectionUrl([$s]) . 'g-' . $ck . '/', null, $fq('city', 'weekly'), $pr('city', '0.5')];
            }
            foreach ($s['children'] as $c) {
                if ($on('subsection') && $cnt('section', (int)$c['id']) > 0) $urls[] = [Seo::sectionUrl([$s, $c]), null, $fq('subsection', 'daily'), $pr('subsection', '0.7')];
                foreach ($c['kinds'] as $k) {
                    if ($on('kind') && $cnt('kind', (int)$k['id']) > 0) $urls[] = [Seo::sectionUrl([$s, $c, $k]), null, $fq('kind', 'daily'), $pr('kind', '0.7')];
                }
            }
        }
        if ($on('product') || $on('reviews')) {
            $closed = [];
            if ($seo && Flags::on('shop.seo.manual')) { try { foreach (Db::rows("SELECT entity_id FROM vs_shop_seo_meta WHERE entity_type = 'product' AND noindex = 1") as $r) $closed[(int)$r['entity_id']] = true; } catch (\Throwable) { /* нет таблицы */ } }
            foreach (Db::rows("SELECT p.id, p.slug, p.updated_at, p.reviews_count FROM vs_biz_products p JOIN vs_biz_companies c ON c.id = p.company_id" . Catalog::testCond() . " WHERE p.seo_state <> 'gone' ORDER BY p.id") as $p) {
                if (isset($closed[(int)$p['id']])) continue; // закрытые вручную «не индексировать» — не в карте
                $u = Seo::productUrl($p);
                if ($on('product')) $urls[] = [$u, date('c', strtotime((string)$p['updated_at'])), $fq('product', 'weekly'), $pr('product', '0.6')];
                if ($on('reviews') && (int)$p['reviews_count'] > 0) $urls[] = [$u . 'otzyvy/', null, $fq('reviews', 'weekly'), $pr('reviews', '0.4')];
            }
        }
        if ($on('seller')) {
            foreach (Db::rows('SELECT slug FROM vs_biz_companies' . (Catalog::hideTest() ? ' WHERE is_test = 0' : '') . ' ORDER BY id') as $c) $urls[] = [Seo::sellerUrl($c), null, $fq('seller', 'weekly'), $pr('seller', '0.5')];
        }
        if ($on('page')) {
            foreach (array_keys(Pages::all()) as $slug) $urls[] = ['/shop/info/' . $slug . '/', null, $fq('page', 'monthly'), $pr('page', '0.3')];
            foreach (array_keys(Docs::MAP) as $slug) $urls[] = ['/shop/info/' . $slug . '/', null, $fq('page', 'monthly'), $pr('page', '0.3')]; // 26.10: документы (политика, согласие, условия, оферта) — тоже в карте сайта
        }
        if ($seo && Flags::on('shop.seo.filters') && $on('landing')) {
            foreach (SeoAdmin::landings() as $l) if ((int)$l['is_on'] === 1 && $l['url'] !== '' && $l['cnt'] > 0) $urls[] = [$l['url'], null, $fq('landing', 'weekly'), $pr('landing', '0.6')];
        }
        return $urls;
    }

    public static function count(): int
    {
        return count(self::urls());
    }

    public static function build(int $part = 0): string
    {
        $e = fn(string $s) => htmlspecialchars($s, ENT_XML1 | ENT_QUOTES, 'UTF-8');
        $urls = self::urls();
        $parts = (int)ceil(count($urls) / self::PART);
        if ($parts > 1 && $part === 0) { // индекс частей
            $out = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<sitemapindex xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n";
            for ($i = 1; $i <= $parts; $i++) $out .= '<sitemap><loc>' . $e(Seo::canonical('/shop/sitemap.xml?part=' . $i)) . '</loc><lastmod>' . date('c') . '</lastmod></sitemap>' . "\n";
            return $out . "</sitemapindex>\n";
        }
        if ($part > 0) $urls = array_slice($urls, ($part - 1) * self::PART, self::PART);
        $out = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n";
        foreach ($urls as [$loc, $mod, $freq, $pr]) {
            $out .= '<url><loc>' . $e(Seo::canonical($loc)) . '</loc>' . ($mod ? '<lastmod>' . $e($mod) . '</lastmod>' : '') . '<changefreq>' . $e($freq) . '</changefreq><priority>' . $e($pr) . '</priority></url>' . "\n";
        }
        return $out . "</urlset>\n";
    }

    /** robots.txt: свой текст из «SEO → robots.txt» (флаг shop.seo.robots_custom) или стандартный. */
    public static function robots(): string
    {
        return class_exists(SeoAdmin::class) ? SeoAdmin::robots() : self::robotsDefault();
    }

    public static function robotsDefault(): string
    {
        return "User-agent: *\nDisallow: /shop/cart/\nDisallow: /shop/search/\nDisallow: /shop/city/\nDisallow: /shop/app-notify/\nDisallow: /shop/admin/\nDisallow: /shop/account/\nDisallow: /shop/checkout/\nDisallow: /shop/*sort=\nClean-param: sort&page&price_min&price_max&f&r&b&in_city&stars&photo&topic&variant&v /shop/\nSitemap: " . Seo::canonical('/shop/sitemap.xml') . "\n";
    }
}
