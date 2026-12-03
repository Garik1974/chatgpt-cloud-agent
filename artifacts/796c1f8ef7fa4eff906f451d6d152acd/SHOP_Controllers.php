<?php
// ВикСейл / VikSale /shop/ — Controllers: сборка данных для страниц. Автор: агент Claude, 25.10.2026.
declare(strict_types=1);

namespace Shop;

final class Controllers
{
    public static function home(): void
    {
        $tree = Catalog::tree();
        $feed = Catalog::shelf('feed', 6);
        $sale = Catalog::shelf('sale', 12);
        $pop = Catalog::shelf('popular', 12);
        $fresh = Catalog::shelf('fresh', 12);
        $proof = $feed[0] ?? null;
        // три «билета» табло: ближайшие сроки по городу
        $c = View::$cfg['cities'][View::$cityKey];
        $base = (new \DateTimeImmutable('today'))->modify('+' . (int)$c['days'] . ' days');
        $tickets = [
            ['label' => 'ближайшая дата', 'date' => $base],
            ['label' => 'в течение недели', 'date' => $base->modify('+3 days')],
            ['label' => 'в течение двух недель', 'date' => $base->modify('+10 days')],
        ];
        View::render('home', [
            'seo' => ['type' => 'home', 'id' => '0', 'ctx' => []], // Э27: мета из раздела SEO
            'title' => 'Интернет-магазин ВикСейл / VikSale — товары с доставкой к дате',
            'meta' => ['description' => 'Интернет-магазин ВикСейл / VikSale: товары от мастерских и магазинов с доставкой в ваш город к выбранной дате. Оплата через банк-партнёр, возврат 7 дней.', 'canonical' => '/shop/'],
            'ld' => [[
                '@context' => 'https://schema.org', '@type' => 'WebSite', 'name' => 'ВикСейл / VikSale — Интернет-магазин', 'url' => Seo::canonical('/shop/'),
                'potentialAction' => ['@type' => 'SearchAction', 'target' => Seo::canonical('/shop/search/?q={q}'), 'query-input' => 'required name=q'],
            ]],
            'tree' => $tree, 'feed' => $feed, 'sale' => $sale, 'pop' => $pop, 'fresh' => $fresh, 'proof' => $proof, 'tickets' => $tickets,
            'css' => ['home.css', 'seen.css'], 'js' => ['seen.js'], // 26.10: полка «Вы недавно смотрели»
            'adsB' => Flags::on('shop.ads.B') ? Banners::place('B', 24) : [],
            'adsV' => Flags::on('shop.ads.V') ? Banners::place('V', 3) : [],
            'mainBanners' => Flags::on('shop.hero.carousel') ? Banners::place('main', 6) : array_slice(array_filter(Banners::place('main', 6), fn($b) => $b['kind'] === 'slogan'), 0, 1),
            'strip' => Flags::on('shop.hero.strip') ? (Banners::place('strip', 1)[0] ?? null) : null,
        ]);
    }

    /**
     * Состояние выдачи из запроса — общее для раздела и поиска. Белые списки: f/r/b — только характеристики вида,
     * s — только продавцы текущей выдачи, sort — Catalog::SORTS, page 1..50. Возвращает [f, byType, sort, page, chips].
     */
    private static function listingState(array $filters, ?array $scopeSec, ?array $kind, string $q = '', array $cats = []): array
    {
        // Э12: + kinds (поиск: ?cat[]=slug вида из выдачи), brands (?brand[] из марок области), colors (?color[] из вариантов «Цвет»), delivery (?d= ключ Catalog::DELIVERY), promo (?promo=1), ver (?ver=1), rating 4 | 4,5
        $g = fn(string $k): string => is_scalar($_GET[$k] ?? null) ? (string)$_GET[$k] : ''; // скаляр или пусто (массив в скалярном параметре — мусор)
        $f = ['q' => $q, 'price_min' => max(0, (int)$g('price_min')), 'price_max' => max(0, (int)$g('price_max')), 'attrs' => [], 'range' => [], 'bool' => [], 'in_city' => $g('in_city') === '1',
              'sale' => $g('sale') === '1', 'promo' => $g('promo') === '1', 'ver' => $g('ver') === '1', 'markdown' => $g('markdown') === '1' && Flags::on('shop.markdown.enabled'), // 26.10: уценка
              'rating' => Catalog::RATINGS[$g('rating')] ?? 0, 'sellers' => [], 'brands' => [], 'colors' => [], 'sizes' => [], 'kinds' => [],
              'delivery' => ''];
        $dKey = $g('d');
        if ($dKey !== '' && isset(Catalog::DELIVERY[$dKey])) $f['delivery'] = $dKey;
        if ($f['price_min'] > 9999999) $f['price_min'] = 9999999;
        if ($f['price_max'] > 9999999) $f['price_max'] = 9999999;
        if ($f['price_min'] && $f['price_max'] && $f['price_min'] > $f['price_max']) { [$f['price_min'], $f['price_max']] = [$f['price_max'], $f['price_min']]; }
        $catBySlug = [];
        foreach ($cats as $c) { $catBySlug[$c['slug']] = $c; }
        // 26.10 ночь: значение фильтра без совпадений (цвет/бренд/продавец/характеристика/категория, которых нет в области) раньше молча отбрасывалось —
        // фильтр пустел и выдача показывала ВСЕ товары. Теперь такое значение остаётся в фильтре (условие IN по prepared-параметрам) → 0 товаров,
        // в колонке фильтров оно видно серым с числом 0 и снимается одной галочкой. Не больше 20 значений на группу.
        $pick = fn(string $key, int $len): array => array_slice(array_values(array_unique(array_filter(array_map(fn($b) => mb_substr(trim((string)$b), 0, $len), array_filter((array)($_GET[$key] ?? []), 'is_scalar')), fn($b) => $b !== ''))), 0, 20);
        $catReq = $scopeSec === null && $kind === null ? $pick('cat', 120) : [];
        $f['kinds'] = array_values(array_unique(array_map(fn($s) => (int)$catBySlug[$s]['id'], array_filter($catReq, fn($s) => isset($catBySlug[$s])))));
        if ($catReq !== [] && $f['kinds'] === []) $f['none'] = true; // все выбранные категории чужие → пусто, а не «всё»
        $base = ['q' => $q, 'kinds' => $f['kinds']]; // базовая область: белые списки продавцов, марок и цветов не зависят от остальных фильтров
        $brandsAll = Catalog::brandsFor($scopeSec, $kind, $base);
        $f['brands'] = $pick('brand', 80);
        foreach ($f['brands'] as $b) { $brandsAll[$b] ??= 0; }
        $colorsAll = Catalog::colorsFor($scopeSec, $kind, $base);
        $f['colors'] = $pick('color', 40);
        foreach ($f['colors'] as $b) { $colorsAll[$b] ??= 0; }
        $sizesAll = Catalog::sizesFor($scopeSec, $kind, $base); // 26.10: размеры позиций в наличии
        $f['sizes'] = $pick('size', 20);
        foreach ($f['sizes'] as $b) { $sizesAll[$b] ??= 0; }
        $byType = [];
        foreach ($filters as $a) {
            $byType[$a['slug']] = $a;
        }
        foreach ((array)($_GET['f'] ?? []) as $k => $v) {
            $raw = array_values(array_filter(array_map(fn($x) => trim((string)$x), array_filter((array)$v, 'is_scalar')), fn($x) => $x !== ''));
            if ($raw === []) continue; // пустое поле формы — фильтра нет
            if (!is_string($k) || !isset($byType[$k]) || $byType[$k]['type'] !== 'select') { $f['none'] = true; continue; } // характеристики нет у этого вида → совпадений нет
            $picked = array_slice(array_values(array_unique(array_filter($raw, fn($x) => preg_match('~^[a-z0-9_-]{1,80}$~', $x) === 1))), 0, 20);
            if ($picked) $f['attrs'][$k] = $picked; else $f['none'] = true;
        }
        foreach ((array)($_GET['r'] ?? []) as $k => $v) {
            if (!is_string($k) || !isset($byType[$k]) || $byType[$k]['type'] !== 'range' || !is_array($v)) continue;
            $min = isset($v['min']) && $v['min'] !== '' && is_numeric($v['min']) ? (float)$v['min'] : null;
            $max = isset($v['max']) && $v['max'] !== '' && is_numeric($v['max']) ? (float)$v['max'] : null;
            if ($min !== null || $max !== null) $f['range'][$k] = [$min, $max];
        }
        foreach ((array)($_GET['b'] ?? []) as $k => $v) {
            if (is_string($k) && isset($byType[$k]) && $byType[$k]['type'] === 'bool' && (string)$v === '1') $f['bool'][$k] = 1;
        }
        // продавцы: белый список — только те, у кого есть товары в этой области (раздел/вид/запрос); доступность под остальными фильтрами считает Catalog::facets
        $sellers = Catalog::sellersFor($scopeSec, $kind, $base);
        $sellerIds = array_map('intval', array_column($sellers, 'id'));
        $f['sellers'] = array_slice(array_values(array_unique(array_filter(array_map('intval', array_filter((array)($_GET['s'] ?? []), 'is_scalar')), fn($i) => $i > 0))), 0, 20); // 26.10: чужой продавец не выбрасывается — даёт 0 товаров
        $sort = $g('sort') !== '' ? $g('sort') : 'popular';
        $sort = isset(Catalog::SORTS[$sort]) ? $sort : 'popular';
        $page = max(1, min(50, (int)$g('page')));
        $fmtNum = fn(float $n) => rtrim(rtrim(number_format($n, 2, ',', ''), '0'), ',');
        // чипы выбранного — строка над выдачей; rm = [тип, ключ, значение] для ссылки «снять»
        $chips = [];
        foreach ($f['attrs'] as $k => $vals) {
            foreach ($vals as $vs) {
                $nm = $vs; // 26.10: значения нет у вида — показываем как есть
                foreach ($byType[$k]['values'] as $vv) { if ($vv['slug'] === $vs) $nm = $vv['name']; }
                $chips[] = ['label' => $byType[$k]['name'] . ': ' . $nm, 'rm' => ['f', $k, $vs]];
            }
        }
        foreach ($f['range'] as $k => $mm) {
            $chips[] = ['label' => $byType[$k]['name'] . ($mm[0] !== null ? ' от ' . $fmtNum($mm[0]) : '') . ($mm[1] !== null ? ' до ' . $fmtNum($mm[1]) : '') . ($byType[$k]['unit'] ? ' ' . $byType[$k]['unit'] : ''), 'rm' => ['r', $k, null]];
        }
        foreach ($f['bool'] as $k => $_) { $chips[] = ['label' => $byType[$k]['name'], 'rm' => ['b', $k, null]]; }
        if ($f['price_min'] || $f['price_max']) { $chips[] = ['label' => 'Цена' . ($f['price_min'] ? ' от ' . View::num($f['price_min']) : '') . ($f['price_max'] ? ' до ' . View::num($f['price_max']) : '') . ' ₽', 'rm' => ['price', null, null]]; }
        if ($f['in_city']) { $chips[] = ['label' => 'Продавец в моём городе', 'rm' => ['in_city', null, null]]; }
        if ($f['sale']) { $chips[] = ['label' => 'Со скидкой', 'rm' => ['sale', null, null]]; }
        if ($f['promo']) { $chips[] = ['label' => 'Распродажа', 'rm' => ['promo', null, null]]; }
        if (!empty($f['markdown'])) { $chips[] = ['label' => 'Уценённые товары', 'rm' => ['markdown', null, null]]; }
        if ($f['rating']) { $chips[] = ['label' => 'Рейтинг от ' . View::rating($f['rating']), 'rm' => ['rating', null, null]]; }
        if ($f['ver']) { $chips[] = ['label' => 'Продавец проверен', 'rm' => ['ver', null, null]]; }
        if ($f['delivery'] !== '') { $chips[] = ['label' => 'Срок: ' . mb_strtolower(Catalog::DELIVERY[$f['delivery']]), 'rm' => ['d', null, null]]; }
        $selectedCats = [];
        foreach ($catReq as $slug) {
            if (!isset($catBySlug[$slug])) {
                if (preg_match('~^[a-z0-9][a-z0-9-]{0,80}$~D', $slug) !== 1) continue;
                $cats[] = ['slug' => $slug, 'name' => $slug];
            }
            $selectedCats[] = $slug;
            $chips[] = ['label' => 'Категория: ' . ($catBySlug[$slug]['name'] ?? $slug), 'rm' => ['cat', $slug, null]];
        }
        foreach ($f['sellers'] as $sid) {
            $sn = 'продавец № ' . $sid; // 26.10: продавца нет в этой выдаче — чип всё равно есть, чтобы снять фильтр
            foreach ($sellers as $s) { if ((int)$s['id'] === $sid) $sn = (string)$s['name']; }
            $chips[] = ['label' => 'Продавец: ' . $sn, 'rm' => ['s', (string)$sid, null]];
        }
        foreach ($f['brands'] as $b) { $chips[] = ['label' => 'Бренд: ' . $b, 'rm' => ['brand', $b, null]]; }
        foreach ($f['colors'] as $cname) { $chips[] = ['label' => 'Цвет: ' . $cname, 'rm' => ['color', $cname, null]]; }
        foreach ($f['sizes'] as $sname) { $chips[] = ['label' => 'Размер: ' . $sname, 'rm' => ['size', $sname, null]]; }
        return [$f, $byType, $sort, $page, $chips, $sellers, ['brands' => $brandsAll, 'colors' => $colorsAll, 'sizes' => $sizesAll, 'cats' => $cats, 'selected_cats' => $selectedCats]];
    }

    /** Э12. Частичный ответ «вся выдача» (X-Partial: list): колонка фильтров + пилюли + сетка + страницы — для мгновенного применения фильтров без перезагрузки. */
    private static function partialList(array $vars): void
    {
        header('Cache-Control: no-store');
        header('X-Has-More: ' . ($vars['hasMore'] ? '1' : '0'));
        header('X-Total: ' . (int)$vars['total']);
        echo View::part('catalog_list', $vars);
    }

    /** Частичный ответ для «Показать ещё» (заголовок X-Partial: 1): только карточки + X-Has-More / X-Total. X-Count-Only: 1 → только число. */
    private static function partial(array $products, bool $hasMore, int $total): void
    {
        header('Cache-Control: no-store');
        header('X-Has-More: ' . ($hasMore ? '1' : '0'));
        header('X-Total: ' . $total);
        if (($_SERVER['HTTP_X_COUNT_ONLY'] ?? '') === '1') {
            header('Content-Type: application/json; charset=utf-8');
            echo View::json(['total' => $total]);
            return;
        }
        foreach ($products as $p) echo View::part('card', ['p' => $p]);
    }

    public static function catalog(array $sec, ?array $sub, ?array $kind): void
    {
        $cur = $kind ?? $sub ?? $sec;
        $path = array_values(array_filter([$sec, $sub, $kind]));
        $url = Seo::sectionUrl($path);
        $scope = $kind === null ? ($sub ?? $sec) : null;
        // 26.10: в разделе/подразделе, где один вид или ≥ 70 % товаров одного вида, — фильтры по характеристикам этого вида
        $oneKind = $kind === null ? Catalog::dominantKind($scope) : null;
        $filters = $kind !== null ? Catalog::filters($kind) : ($oneKind !== null ? Catalog::filters($oneKind) : []);
        [$f, $byType, $sort, $page, $chips, $sellers, $lists] = self::listingState($filters, $scope, $kind);
        $per = 24;
        $products = Catalog::products($scope, $kind, $f, $sort, $per + 1, ($page - 1) * $per);
        $hasMore = count($products) > $per;
        $products = array_slice($products, 0, $per);
        $total = Catalog::countProducts($scope, $kind, $f);
        $partial = (string)($_SERVER['HTTP_X_PARTIAL'] ?? '');
        if ($partial === '1') {
            self::partial($products, $hasMore, $total);
            return;
        }
        // Э12: связки (пересчёт блоков под текущим состоянием) + блок «Категория»: в разделе — подразделы/виды, у вида — соседние виды подраздела (навигация, число без фильтров)
        $facets = Catalog::facets($scope, $kind, $f, $filters);
        $kindN = Catalog::kindCounts($sub ?? $sec);
        $catNav = [];
        if ($kind === null) {
            foreach (($sub ? $sub['kinds'] : $sec['children']) as $c) {
                $n = 0;
                foreach (($sub ? [$c] : ($c['kinds'] ?? [])) as $k) { $n += $kindN[(string)$k['id']] ?? 0; }
                $catNav[] = ['name' => $c['name'], 'url' => $url . $c['slug'] . '/', 'n' => $n, 'cur' => false];
            }
        } else {
            foreach ($sub['kinds'] as $k) { $catNav[] = ['name' => $k['name'], 'url' => Seo::sectionUrl([$sec, $sub, $k]), 'n' => $kindN[(string)$k['id']] ?? 0, 'cur' => (int)$k['id'] === (int)$kind['id']]; }
        }
        $listVars = ['sec' => $sec, 'sub' => $sub, 'kind' => $kind, 'cur' => $cur, 'url' => $url, 'products' => $products, 'filters' => $filters, 'f' => $f, 'chips' => $chips, 'sort' => $sort, 'page' => $page, 'hasMore' => $hasMore, 'total' => $total, 'per' => $per, 'sellers' => $sellers,
            'facets' => $facets, 'lists' => $lists, 'catNav' => $catNav, 'catMode' => 'nav', 'oneKind' => $oneKind];
        if ($partial === 'list') {
            self::partialList($listVars);
            return;
        }
        $isFiltered = $chips !== [] || $sort !== 'popular';
        $robots = $isFiltered ? 'noindex,follow' : null;
        // Э11: предсказанный раздел (?text=запрос&predicted=1) — строка «Показаны товары раздела…», чипы-подборки, учёт запроса; такая страница не индексируется
        $searchText = mb_substr(trim(preg_replace('~\s+~u', ' ', (string)($_GET['text'] ?? '')) ?? ''), 0, Suggest::Q_MAX);
        $collections = [];
        if ($searchText !== '') {
            $robots = 'noindex,follow';
            $collections = Suggest::collections($searchText);
            if ($page === 1 && (string)($_GET['predicted'] ?? '') === '1' && !$isFiltered) Suggest::record($searchText, $total);
        }
        $crumbs = [['name' => 'Главная', 'url' => '/shop/']];
        $acc = [];
        foreach ($path as $s) {
            $acc[] = $s;
            $c = ['name' => $s['name'], 'url' => Seo::sectionUrl($acc)];
            // итог продавцы/админка № 35: «Мужчинам › Футболки › Футболки › Футболки» — подряд одинаковые названия схлопываются в одно (ссылка — на более глубокий уровень)
            if (mb_strtolower((string)end($crumbs)['name']) === mb_strtolower((string)$s['name'])) $crumbs[count($crumbs) - 1] = $c; else $crumbs[] = $c;
        }
        View::render('section', $listVars + [
            'seo' => ['type' => $kind ? 'kind' : ($sub ? 'subsection' : 'section'), 'id' => (string)$cur['id'], 'ctx' => ['name' => $cur['name'], 'section' => $sec['name'], 'count' => $total, 'scope' => [$kind ? 'kind' : 'section', (int)$cur['id']], 'pageno' => $page, 'filtered' => $isFiltered || $searchText !== '', 'chips' => count($chips), 'sort' => $sort, 'url' => $url]], // Э27
            'title' => Seo::sectionTitle($cur, $path), // итог продавцы/админка № 31: + раздел выше, чтобы title не повторялись
            'meta' => ['description' => $cur['name'] . ' в интернет-магазине ВикСейл / VikSale: ' . ($cur['name_plural'] ?: mb_strtolower($cur['name'])) . ' от мастерских и магазинов с доставкой к дате.', 'canonical' => $url . ($page > 1 ? '?page=' . $page : ''), 'robots' => $robots],
            'ld' => [Seo::breadcrumbLd($crumbs)],
            'css' => ['catalog.css'], 'js' => ['catalog.js'],
            'path' => $path, 'crumbs' => $crumbs,
            'searchText' => $searchText, 'collections' => $collections, // Э11
            'tree' => Catalog::tree(),
        ]);
    }

    /** Товар + продавец + путь; общий для карточки, отзывов, вопросов. */
    private static function loadProduct(int $id, string $slug, string $suffix = ''): array
    {
        $p = Catalog::product($id);
        if ($p === null || ((int)($p['seller_is_test'] ?? 0) === 1 && Catalog::hideTest())) { // итог-покупатели № 1: товар тестового продавца — 404
            Http::notFound('Товар не найден');
        }
        $url = Seo::productUrl($p);
        if ($slug !== $p['slug']) {
            Http::redirect($url . $suffix . ((int)($_GET['v'] ?? 0) > 0 ? '?v=' . (int)$_GET['v'] : '')); // id — истина, неверный slug → 301 (26.10: выбранный вариант ?v= сохраняется)
        }
        if ($p['seo_state'] === 'gone') {
            Http::gone(['title' => 'Товар снят с продажи', 'p' => $p, 'similar' => Catalog::similar($p, 6)]);
        }
        $seller = [
            'id' => $p['company_id'], 'slug' => $p['seller_slug'], 'name' => $p['seller_name'], 'city' => $p['seller_city'], 'city_acc' => $p['seller_city_acc'], 'kind' => $p['seller_kind'],
            'inn' => $p['seller_inn'], 'ogrn' => $p['seller_ogrn'], 'rating' => $p['seller_rating'], 'ratings_count' => $p['seller_ratings'], 'since_year' => $p['seller_since'],
            'about' => $p['seller_about'], 'claims_email' => $p['seller_claims'], 'address' => $p['seller_address'], 'legal_name' => (string)($p['seller_legal'] ?? ''), // 26.10: официальное наименование (ст. 9 ЗоЗПП)
        ];
        // РКН В3 (26.10): товар продавца без полного наименования и ОГРН/ОГРНИП покупателю не показывается (ЗоЗПП ст. 9, 26.1; ПП № 657) — без запасного «ИП + название магазина»
        if (SellerControllers::legalError((string)$seller['kind'], trim($seller['legal_name']), (string)$seller['ogrn']) !== '') Http::notFound('Товар временно недоступен');
        $path = Catalog::pathForKind((int)$p['kind_id']);
        $crumbs = [['name' => 'Главная', 'url' => '/shop/']];
        $acc = [];
        foreach ($path as $s) {
            $acc[] = $s;
            $c = ['name' => $s['name'], 'url' => Seo::sectionUrl($acc)];
            // итог продавцы/админка № 35: «Мужчинам › Футболки › Футболки › Футболки» — подряд одинаковые названия схлопываются в одно (ссылка — на более глубокий уровень)
            if (mb_strtolower((string)end($crumbs)['name']) === mb_strtolower((string)$s['name'])) $crumbs[count($crumbs) - 1] = $c; else $crumbs[] = $c;
        }
        return [$p, $seller, $url, $crumbs];
    }

    public static function reviews(int $id, string $slug): void
    {
        [$p, $seller, $url, $crumbs] = self::loadProduct($id, $slug, 'otzyvy/');
        if ($_SERVER['REQUEST_METHOD'] === 'POST') self::sendText('review', $id, $url . 'otzyvy/'); // Э15: новый отзыв → боты модерации
        $per = 12;
        $maxPage = 200;
        if (in_array($_SERVER['REQUEST_METHOD'], ['GET', 'HEAD'], true)
            && count($_GET) === 2 && ($_GET['photo'] ?? null) === '1' && isset($_GET['review'])) {
            $target = $_GET['review'];
            $back = $url . 'otzyvy/?photo=1';
            if (is_string($target) && preg_match('/\A[1-9][0-9]{0,9}\z/', $target) && (int)$target <= 4294967295) {
                $page = Reviews::pageForPhotoReview($id, (int)$target, $per);
                if ($page !== null && $page <= $maxPage) {
                    $back .= ($page > 1 ? '&page=' . $page : '') . '#rev-' . $target;
                }
            }
            header('Cache-Control: no-store');
            Http::redirect($back, 302);
        }
        $f = [
            'sort' => in_array($_GET['sort'] ?? 'new', array_keys(Reviews::SORTS), true) ? (string)($_GET['sort'] ?? 'new') : 'new', // 26.10 ночь: без ?sort было предупреждение PHP и пустая сортировка
            'stars' => max(0, min(5, (int)($_GET['stars'] ?? 0))),
            'photo' => !empty($_GET['photo']),
            'topic' => in_array($_GET['topic'] ?? '', Reviews::TOPICS, true) ? (string)$_GET['topic'] : '',
            'variant' => '', // 26.10: старый фильтр по тексту варианта заменён на ?v=<id позиции>
            'v' => max(0, (int)($_GET['v'] ?? 0)),
        ];
        // 26.10: фильтр «по этому варианту» — позиции товара, о которых есть отзывы (+ выбранная, даже если отзывов о ней пока нет)
        $skus = Variants::forProduct($id, (int)$p['price']);
        $vCounts = Reviews::variantCounts($id);
        $variants = [];
        foreach ($skus as $v) { if (($vCounts[$v['id']] ?? 0) > 0 || $v['id'] === $f['v']) $variants[] = ['id' => $v['id'], 'label' => $v['label'], 'n' => $vCounts[$v['id']] ?? 0]; }
        if ($f['v'] > 0 && !in_array($f['v'], array_column($variants, 'id'), true)) $f['v'] = 0; // чужой id — без фильтра
        $hasSize = in_array('size', array_column(Variants::dims($skus), 'key'), true);
        $page = max(1, min($maxPage, (int)($_GET['page'] ?? 1)));
        $reviews = Reviews::list($id, $f, $per + 1, ($page - 1) * $per);
        $hasMore = count($reviews) > $per;
        $reviews = array_slice($reviews, 0, $per);
        $isFiltered = $f['sort'] !== 'new' || $f['stars'] || $f['photo'] || $f['topic'] !== '' || $f['v'] > 0;
        View::render('reviews', [
            'title' => 'Отзывы: ' . $p['name'] . ' | ВикСейл / VikSale',
            'meta' => ['description' => 'Отзывы покупателей о товаре «' . $p['name'] . '» — только от тех, кто купил. Оценки, плюсы и минусы, ответы продавца.', 'canonical' => $url . 'otzyvy/' . ($page > 1 ? '?page=' . $page : ''), 'robots' => $isFiltered ? 'noindex,follow' : null],
            'ld' => [Seo::breadcrumbLd(array_merge($crumbs, [['name' => $p['name'], 'url' => $url], ['name' => 'Отзывы', 'url' => $url . 'otzyvy/']]))],
            'css' => ['product.css'], 'js' => ['product.js'],
            'p' => $p, 'seller' => $seller, 'url' => $url, 'rurl' => $url . 'otzyvy/', 'crumbs' => $crumbs, 'date' => Delivery::earliest((int)$seller['id'], (string)$seller['city']) ?? View::deliveryDate($seller), // итог-покупатели № 14: дата как в корзине и кассе
            'photos' => Catalog::productPhotos($id),
            'sum' => Reviews::summary($id), 'reviews' => $reviews, 'f' => $f, 'variants' => $variants, 'page' => $page, 'hasMore' => $hasMore, 'tree' => Catalog::tree(),
            'sent' => self::sentCode(), 'canReview' => Adapters::user() !== null,
            'hasSize' => $hasSize, 'fit' => $hasSize ? Variants::fitSummary($id) : null, 'rphotos' => Reviews::photos($id, $per * Reviews::PHOTOS_MAX, array_column($reviews, 'id')),
            'report' => Flags::on('shop.reviews.report'),
            'vcsrf' => Adapters::csrfToken(), 'myV' => Reviews::myVotes('review', array_column($reviews, 'id'), Adapters::user()), // 26.10 (029): голоса «полезно»
        ]);
    }

    /** 26.10: POST /shop/api/review-report/ {id, reason, note, csrf} — жалоба на отзыв (Reviews::report). JSON. */
    public static function reviewReport(): void
    {
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
        $send = static function (bool $ok, string $msg, int $code = 200): never { http_response_code($code); echo View::json(['ok' => $ok, 'msg' => $msg]); exit; };
        if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') $send(false, 'Только POST.', 405);
        if (!Flags::on('shop.reviews.report')) $send(false, 'Приём жалоб временно закрыт.');
        $raw = (string)file_get_contents('php://input', false, null, 0, 4096);
        $in = json_decode($raw, true);
        if (!is_array($in)) $in = $_POST;
        if (!Adapters::csrfCheck(is_string($in['csrf'] ?? null) ? $in['csrf'] : null)) $send(false, 'Страница устарела. Обновите её и попробуйте ещё раз.', 403);
        $sid = session_id() !== '' ? 'sess:' . session_id() : 'ip:' . (string)($_SERVER['REMOTE_ADDR'] ?? '');
        try {
            [$ok, $msg] = Reviews::report((int)($in['id'] ?? 0), is_string($in['reason'] ?? null) ? $in['reason'] : '', is_string($in['note'] ?? null) ? $in['note'] : '', Adapters::user(), $sid);
        } catch (\Throwable $e) {
            error_log('[shop-review-report] ' . $e->getMessage());
            $send(false, 'Не получилось отправить жалобу. Попробуйте позже.', 500);
        }
        $send($ok, $msg);
    }

    /** 26.10 (029): POST /shop/api/vote/ {kind: review|question, id, v: 1|-1, csrf} — один голос на посетителя (Reviews::vote). JSON {ok, msg, y, n}. */
    public static function vote(): void
    {
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
        $send = static function (bool $ok, string $msg, int $y = 0, int $n = 0, int $code = 200): never { http_response_code($code); echo View::json(['ok' => $ok, 'msg' => $msg, 'y' => $y, 'n' => $n]); exit; };
        if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') $send(false, 'Только POST.', 0, 0, 405);
        $in = json_decode((string)file_get_contents('php://input', false, null, 0, 1024), true);
        if (!is_array($in)) $in = $_POST;
        if (!Adapters::csrfCheck(is_string($in['csrf'] ?? null) ? $in['csrf'] : null)) $send(false, 'Страница устарела. Обновите её и попробуйте ещё раз.', 0, 0, 403);
        $kind = is_string($in['kind'] ?? null) ? $in['kind'] : '';
        try {
            [$ok, $msg, $y, $n] = Reviews::vote($kind, (int)($in['id'] ?? 0), (int)($in['v'] ?? 0), Adapters::user(), session_id(), (string)($_SERVER['REMOTE_ADDR'] ?? ''));
        } catch (\Throwable $e) {
            error_log('[shop-vote] ' . $e->getMessage());
            $send(false, 'Не получилось учесть голос. Попробуйте позже.', 0, 0, 500);
        }
        $send($ok, $msg, $y, $n);
    }

    /** 26.10: GET /shop/api/cards/?ids=3,15,7 — короткие данные карточек для полки «Вы недавно смотрели» (до 20 id, порядок — как в запросе). JSON. */
    public static function apiCards(): void
    {
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: private, max-age=60');
        $ids = [];
        foreach (explode(',', mb_substr((string)($_GET['ids'] ?? ''), 0, 240)) as $x) { $x = trim($x); if (ctype_digit($x) && (int)$x > 0 && !in_array((int)$x, $ids, true)) $ids[] = (int)$x; if (count($ids) >= 20) break; }
        if ($ids === []) { echo '[]'; exit; }
        $rows = Db::rows("SELECT p.id, p.slug, p.name, p.price, p.old_price, p.rating, p.reviews_count, p.stock, p.seo_state,
            c.kind AS seller_kind, c.legal_name AS seller_legal, c.ogrn AS seller_ogrn,
            EXISTS (SELECT 1 FROM vs_shop_variants hv WHERE hv.product_id = p.id AND hv.is_sku = 1 AND hv.is_active = 1 AND hv.price <> p.price) AS from_price,
            (SELECT ph.base FROM vs_shop_product_photos ph WHERE ph.product_id = p.id ORDER BY ph.sort, ph.id LIMIT 1) AS photo
            FROM vs_biz_products p JOIN vs_biz_companies c ON c.id = p.company_id" . Catalog::testCond() . "
            JOIN vs_shop_kinds k ON k.id = p.kind_id
            WHERE p.id IN (" . Db::in($ids) . ") AND p.seo_state <> 'gone'", $ids);
        $by = [];
        foreach ($rows as $r) {
            if (SellerControllers::legalError((string)$r['seller_kind'], trim((string)$r['seller_legal']), (string)$r['seller_ogrn']) !== '') {
                continue;
            }
            $by[(int)$r['id']] = ['id' => (int)$r['id'], 'name' => (string)$r['name'], 'url' => Seo::productUrl($r), 'price' => (int)$r['price'],
                'old' => $r['old_price'] !== null && (int)$r['old_price'] > (int)$r['price'] ? (int)$r['old_price'] : null, 'from' => (bool)$r['from_price'],
                'rating' => (float)$r['rating'], 'reviews' => (int)$r['reviews_count'], 'out' => $r['seo_state'] !== 'live' || (int)$r['stock'] <= 0,
                'img' => $r['photo'] ? Media::url($r['photo'] . '-380.jpg') : null];
        }
        $out = [];
        foreach ($ids as $i) if (isset($by[$i])) $out[] = $by[$i];
        echo View::json($out);
        exit;
    }

    /** Э15: приём отзыва/вопроса с витрины (POST + CSRF) → Reviews::submit → назад с кодом результата (?sent=…#…). Текст пользователя в адрес не попадает. */
    private static function sendText(string $kind, int $productId, string $back): never
    {
        $anchor = $kind === 'review' ? '#reviewForm' : '#askForm';
        if (!Adapters::csrfCheck($_POST['csrf'] ?? null)) Http::redirect($back . '?sent=csrf' . $anchor, 303);
        if ($kind === 'question' && !Flags::on('shop.questions')) Http::redirect($back . '?sent=off' . $anchor, 303);
        try {
            $code = Reviews::submit($kind, $productId, Adapters::user(), $_POST, 'ip:' . (string)($_SERVER['REMOTE_ADDR'] ?? ''), $kind === 'review' ? Support::filesList('photos') : []); // итог-покупатели № 3: фото к отзыву
        } catch (\PDOException $e) {
            error_log('[shop-review] ' . $e->getMessage());
            $code = 'off';
        }
        Http::redirect($back . '?sent=' . $code . $anchor, 303);
    }

    private static function sentCode(): ?string
    {
        $c = (string)($_GET['sent'] ?? '');
        return isset(Reviews::SENT_MSG[$c]) ? $c : null;
    }

    public static function questions(int $id, string $slug): void
    {
        [$p, $seller, $url, $crumbs] = self::loadProduct($id, $slug, 'voprosy/');
        if ($_SERVER['REQUEST_METHOD'] === 'POST') self::sendText('question', $id, $url . 'voprosy/'); // Э15: форма «Спросить продавца» → боты модерации
        $per = 20;
        $maxPage = 200;
        if (in_array($_SERVER['REQUEST_METHOD'], ['GET', 'HEAD'], true) && count($_GET) === 1
            && isset($_GET['question']) && Flags::on('shop.questions') && Flags::on('shop.qa.search')) {
            $target = $_GET['question'];
            $back = $url . 'voprosy/';
            if (is_string($target) && preg_match('/\A[1-9][0-9]{0,9}\z/', $target) && (int)$target <= 4294967295) {
                $page = Reviews::questionPage($id, (int)$target, $per);
                if ($page !== null && $page <= $maxPage) {
                    $back .= ($page > 1 ? '?page=' . $page : '') . '#q-' . $target;
                }
            }
            header('Cache-Control: no-store');
            Http::redirect($back, 302);
        }
        $page = max(1, min($maxPage, (int)($_GET['page'] ?? 1)));
        // 26.10 (ОТЧЁТЫ/19): поиск по вопросам и ответам товара (?q=, флаг shop.qa.search)
        $sq = Flags::on('shop.qa.search') && class_exists(Qa::class) ? mb_substr(trim((string)($_GET['q'] ?? '')), 0, 80) : '';
        if ($sq !== '' && !mb_check_encoding($sq, 'UTF-8')) $sq = '';
        $qs = $sq !== '' ? Qa::search($id, $sq, $per + 1, ($page - 1) * $per) : Reviews::questions($id, $per + 1, ($page - 1) * $per);
        $hasMore = count($qs) > $per;
        View::render('questions', [
            'title' => 'Вопросы о товаре: ' . $p['name'] . ' | ВикСейл / VikSale',
            'meta' => ['description' => 'Вопросы покупателей о товаре «' . $p['name'] . '» и ответы продавца.', 'canonical' => $url . 'voprosy/' . ($page > 1 ? '?page=' . $page : '')] + ($sq !== '' ? ['robots' => 'noindex,follow'] : []),
            'ld' => [Seo::breadcrumbLd(array_merge($crumbs, [['name' => $p['name'], 'url' => $url], ['name' => 'Вопросы', 'url' => $url . 'voprosy/']]))],
            'css' => ['product.css', 'qa.css'], 'js' => ['product.js', 'qa.js'],
            'p' => $p, 'seller' => $seller, 'url' => $url, 'crumbs' => $crumbs, 'date' => Delivery::earliest((int)$seller['id'], (string)$seller['city']) ?? View::deliveryDate($seller), // итог-покупатели № 14: дата как в корзине и кассе
            'photos' => Catalog::productPhotos($id),
            'questions' => array_slice($qs, 0, $per), 'total' => Reviews::questionsCount($id), 'page' => $page, 'hasMore' => $hasMore, 'tree' => Catalog::tree(),
            'sq' => $sq, 'found' => $sq !== '' ? Qa::searchCount($id, $sq) : null, 'offline' => class_exists(Qa::class) ? Qa::offlineLine((int)$p['company_id']) : '',
            'sent' => self::sentCode(),
            'vcsrf' => Adapters::csrfToken(), 'myVq' => Reviews::myVotes('question', array_column(array_slice($qs, 0, $per), 'id'), Adapters::user()), // 26.10 (029): «Ответ помог?»
        ]);
    }

    public static function product(int $id, string $slug): void
    {
        [$p, $seller, $url, $crumbs] = self::loadProduct($id, $slug);
        $specs = Catalog::productSpecs($id);
        $sum = Reviews::summary($id);
        $topReviews = Reviews::list($id, ['sort' => 'helpful'], 3, 0);
        $topQuestions = Reviews::questions($id, 2);
        $ld = [Seo::productLd($p, $seller, $url), Seo::breadcrumbLd($crumbs)];
        if ($topReviews) { $ld[0]['review'] = Reviews::reviewLd($topReviews); }
        $photos = Catalog::productPhotos($id);
        if ($photos) { $ld[0]['image'] = array_map(fn($ph) => Seo::canonical(Media::url($ph['base'] . '-760.jpg')), array_slice($photos, 0, 5)); }
        // Э9: другие продавцы, «с этим покупают», рекламное место В, счётчик покупок — каждый блок под своим флагом
        // 26.10 (сверка с крупными площадками): полки по 12 карточек (2 ряда на ПК), других продавцов — до 5
        $otherOffers = Flags::on('shop.other_offers') ? Catalog::otherOffers($p, 5) : [];
        $bought = Flags::on('shop.product.bought_together') ? Catalog::boughtTogether($p, 12) : [];
        $similar = Flags::on('shop.product.similar') ? Catalog::similar($p, 12) : [];
        $bannerV = Flags::on('shop.ads.V') ? (Banners::place('V', 1)[0] ?? null) : null;
        // 26.10: варианты (позиции со своей ценой/остатком/фото). ?v=<id> — выбранная позиция (адрес меняется, canonical — на товар)
        $skus = Flags::on('shop.product.variants') ? Variants::forProduct($id, (int)$p['price'], $p['old_price'] !== null ? (int)$p['old_price'] : null) : [];
        $dims = Variants::dims($skus);
        $vSel = null;
        $vReq = (int)($_GET['v'] ?? 0);
        foreach ($skus as $v) { if ($v['id'] === $vReq) $vSel = $v; }
        if ($vSel === null && count($skus) === 1) $vSel = $skus[0];
        $hasSize = in_array('size', array_column($dims, 'key'), true);
        if ($skus) {
            $prices = array_column($skus, 'price');
            if (min($prices) !== max($prices)) $ld[0]['offers'] = ['@type' => 'AggregateOffer', 'priceCurrency' => 'RUB', 'lowPrice' => min($prices), 'highPrice' => max($prices), 'offerCount' => count($skus), 'availability' => $p['seo_state'] === 'live' && (int)$p['stock'] > 0 ? 'https://schema.org/InStock' : 'https://schema.org/OutOfStock'];
        }
        $top = Flags::on('shop.product.legal') ? ProductInfo::topSlug((int)$p['kind_id']) : '';
        View::render('product', [
            'seo' => ['type' => 'product', 'id' => (string)$id, 'ctx' => ['name' => $p['name'], 'price' => (int)$p['price'], 'seller' => $seller['name'], 'brand' => (string)($p['brand'] ?? ''), 'section' => $crumbs[1]['name'] ?? '']], // Э27
            'title' => Seo::productTitle($p),
            'meta' => ['description' => Seo::productDescription($p, $seller, $specs), 'canonical' => $url, 'og' => ['title' => $p['name'], 'type' => 'product']],
            'ld' => $ld, 'css' => ['product.css', 'seen.css', 'qa.css'], 'js' => ['product.js', 'seen.js', 'qa.js'], // 26.10 (ОТЧЁТЫ/19): qa — похожие вопросы, скорость ответа продавца
            'sum' => $sum, 'topReviews' => $topReviews, 'topQuestions' => $topQuestions, 'qCount' => Reviews::questionsCount($id),
            'p' => $p, 'seller' => $seller, 'specs' => $specs, 'photos' => $photos, 'variants' => [], 'crumbs' => $crumbs, 'url' => $url,
            'skus' => $skus, 'dims' => $dims, 'vSel' => $vSel, 'hasSize' => $hasSize,
            'chart' => $hasSize && Flags::on('shop.product.size_chart') ? Variants::sizeChart((int)$p['kind_id']) : null,
            'fit' => $hasSize ? Variants::fitSummary($id) : null,
            'legal' => Flags::on('shop.product.legal') ? ProductInfo::rows($p, $top) : [],
            'rphotos' => Reviews::photos($id, 12), 'vCounts' => $vSel !== null ? (Reviews::variantCounts($id)[$vSel['id']] ?? 0) : 0,
            'date' => Delivery::earliest((int)$seller['id'], (string)$seller['city']) ?? View::deliveryDate($seller), // итог-покупатели № 14: дата как в корзине и кассе
            'similar' => $similar, 'tree' => Catalog::tree(), // 26.10 (ОТЧЁТЫ/19): эти ключи случайно оказались внутри комментария строкой выше — полка «Похожие» и меню пропадали
            'otherOffers' => $otherOffers, 'bought' => $bought, 'bannerV' => $bannerV, 'boughtCount' => Catalog::boughtCount($id),
            'returnDays' => class_exists(Account::class) ? Account::RETURN_DAYS : 7,
            // 26.10 (029): голоса «полезно» / «ответ помог?», форма вопроса прямо в карточке, число выполненных заказов продавца
            'vcsrf' => Adapters::csrfToken(), 'myV' => Reviews::myVotes('review', array_column($topReviews, 'id'), Adapters::user()),
            'myVq' => Reviews::myVotes('question', array_column($topQuestions, 'id'), Adapters::user()), 'sellerOrders' => Catalog::sellerOrders((int)$p['company_id']),
        ]);
    }

    public static function seller(string $slug): void
    {
        $s = Catalog::seller($slug);
        if ($s === null || ((int)($s['is_test'] ?? 0) === 1 && Catalog::hideTest()) || SellerControllers::legalError((string)($s['kind'] ?? ''), trim((string)($s['legal_name'] ?? '')), (string)($s['ogrn'] ?? '')) !== '') { // РКН В3: без наименования и ОГРН страницы продавца нет
            Http::notFound('Продавец не найден');
        }
        $sellerProducts = Catalog::sellerProducts((int)$s['id']);
        View::render('seller', [
            'seo' => ['type' => 'seller', 'id' => (string)$s['id'], 'ctx' => ['name' => $s['name'], 'city' => (string)$s['city'], 'count' => count($sellerProducts)]], // Э27
            'title' => $s['name'] . ' — продавец на ВикСейл / VikSale, ' . $s['city'],
            'meta' => ['description' => $s['name'] . ', ' . $s['city'] . ': товары, рейтинг ' . View::rating($s['rating']) . ', реквизиты продавца. Интернет-магазин ВикСейл / VikSale.', 'canonical' => Seo::sellerUrl($s)],
            'ld' => [['@context' => 'https://schema.org', '@type' => 'Organization', 'name' => $s['name'], 'address' => $s['city'], 'url' => Seo::canonical(Seo::sellerUrl($s))]],
            's' => $s, 'products' => $sellerProducts, 'tree' => Catalog::tree(),
        ]);
    }

    /** Поиск: та же выдача, что и в разделе (цена, город, скидка, рейтинг, продавец, сортировка, страницы, «Показать ещё»). Характеристик вида нет — предмет не задан. */
    public static function search(string $q): void
    {
        $q = mb_substr(trim(preg_replace('~\s+~u', ' ', $q) ?? ''), 0, 80);
        $url = '/shop/search/';
        // Э11: умный поиск. 1) запрос = название вида/раздела → 302 на его страницу (?text=&predicted=1), кроме «Искать везде» (all=1) и запросов с фильтрами/страницей;
        // 2) опечатка/раскладка: если по набранному пусто, а по исправленному есть — ищем исправленное и говорим об этом строкой (exact=1 — искать именно набранное)
        $correctedFrom = null;
        if ($q !== '' && ($_SERVER['HTTP_X_PARTIAL'] ?? '') === '' && (string)($_GET['all'] ?? '') !== '1' && array_diff_key($_GET, ['q' => 1]) === []) {
            $pred = Suggest::predictCategory($q);
            if ($pred !== null && str_starts_with($pred['url'], '/shop/')) Http::redirect($pred['url'] . '?text=' . rawurlencode($q) . '&predicted=1', 302);
        }
        if ($q !== '' && (string)($_GET['exact'] ?? '') !== '1') {
            $qc = Suggest::correct(Suggest::normalize($q));
            if ($qc !== Suggest::normalize($q) && Catalog::countProducts(null, null, ['q' => $q]) === 0 && Catalog::countProducts(null, null, ['q' => $qc]) > 0) { $correctedFrom = $q; $q = $qc; }
        }
        // Э12: блок «Категория» поиска — виды, встречающиеся в выдаче запроса (белый список ?cat[]); если вид один (сам по себе или выбран) — подключаются характеристики этого вида
        $cats = $q !== '' ? Catalog::kindsFor(null, null, ['q' => $q]) : [];
        $catBySlug = [];
        foreach ($cats as $c) { $catBySlug[$c['slug']] = $c; }
        $picked = array_values(array_unique(array_filter(array_map('strval', (array)($_GET['cat'] ?? [])), fn($s) => isset($catBySlug[$s]))));
        $oneKind = null;
        if (count($cats) === 1) { $oneKind = $cats[0]; } elseif (count($picked) === 1) { $oneKind = $catBySlug[$picked[0]]; }
        $filters = $oneKind !== null ? Catalog::filters(['id' => $oneKind['id']]) : [];
        $empty = ['q' => '', 'price_min' => 0, 'price_max' => 0, 'attrs' => [], 'range' => [], 'bool' => [], 'in_city' => false, 'sale' => false, 'promo' => false, 'ver' => false, 'markdown' => false, 'rating' => 0, 'sellers' => [], 'brands' => [], 'colors' => [], 'sizes' => [], 'kinds' => [], 'delivery' => ''];
        [$f, $byType, $sort, $page, $chips, $sellers, $lists] = $q !== '' ? self::listingState($filters, null, null, $q, $cats) : [$empty, [], 'popular', 1, [], [], ['brands' => [], 'colors' => [], 'sizes' => [], 'cats' => []]];
        $per = 24;
        $products = $q !== '' ? Catalog::products(null, null, $f, $sort, $per + 1, ($page - 1) * $per) : [];
        $hasMore = count($products) > $per;
        $products = array_slice($products, 0, $per);
        $total = $q !== '' ? Catalog::countProducts(null, null, $f) : 0;
        $partial = (string)($_SERVER['HTTP_X_PARTIAL'] ?? '');
        if ($partial === '1') {
            self::partial($products, $hasMore, $total);
            return;
        }
        if ($q !== '' && $page === 1 && $chips === [] && $partial === '') Suggest::record($q, $total); // Э11: учёт запроса (при исправленной опечатке — исправленный, чтобы опечатки не попадали в «Часто ищут»; без ПДн)
        $facets = $q !== '' ? Catalog::facets(null, null, $f, $filters) : [];
        $listVars = ['q' => $q, 'url' => $url, 'kind' => null, 'sec' => null, 'sub' => null, 'filters' => $filters, 'f' => $f, 'chips' => $chips, 'sort' => $sort, 'page' => $page, 'hasMore' => $hasMore, 'total' => $total, 'per' => $per, 'sellers' => $sellers,
            'products' => $products, 'facets' => $facets, 'lists' => $lists, 'catNav' => [], 'catMode' => 'filter', 'oneKind' => $oneKind];
        if ($partial === 'list') {
            self::partialList($listVars);
            return;
        }
        View::render('search', $listVars + [
            'title' => ($q !== '' ? 'Поиск: ' . $q : 'Поиск') . ' — Интернет-магазин ВикСейл / VikSale',
            'seo' => ['type' => 'search', 'id' => '0', 'ctx' => ['query' => $q, 'count' => $total]], 'meta' => ['robots' => 'noindex,follow'], // Э27
            'css' => ['catalog.css'], 'js' => ['catalog.js'],
            'correctedFrom' => $correctedFrom, 'collections' => $q !== '' ? Suggest::collections($q) : [], // Э11
            'tree' => Catalog::tree(),
        ]);
    }

    public static function cart(): void
    {
        View::render('cart', ['title' => 'Корзина — Интернет-магазин ВикСейл / VikSale', 'meta' => ['robots' => 'noindex'], 'tree' => Catalog::tree()]);
    }

    /** Смена города: POST с CSRF, cookie на год, назад на страницу. */
    public static function setCity(): void
    {
        if (!Adapters::csrfCheck($_POST['csrf'] ?? null)) {
            http_response_code(403);
            exit('403');
        }
        $k = (string)($_POST['city'] ?? '');
        if ($k !== '' && !isset(View::$cfg['cities'][$k]) && ctype_digit($k) && strlen($k) <= 9 && Flags::on('shop.city.free_input') && Cities::find((int)$k) === null) {
            $k = ''; // Э10: id не из справочника — не ставим
        }
        if ($k !== '' && (isset(View::$cfg['cities'][$k]) || (ctype_digit($k) && strlen($k) <= 9 && Flags::on('shop.city.free_input')))) {
            // cookie: ключ конфига (spb, moskva…) или id города из vs_shop_cities (Э10); читает Http::cityKey
            setcookie('vs_city', $k, ['expires' => time() + 86400 * 365, 'path' => Http::cookiePath(), 'httponly' => false, 'samesite' => 'Lax', 'secure' => Http::isHttps()]);
            if (class_exists(Geo::class)) { try { Geo::remember($k, 'manual'); } catch (\Throwable $e) { error_log('[shop-geo] ' . $e->getMessage()); } } // Э21: ручной выбор — выше автоопределения
        }
        $back = (string)($_POST['back'] ?? '/shop/');
        Http::redirect(str_starts_with($back, '/shop/') && !str_starts_with($back, '//') ? $back : '/shop/', 303);
    }

    /** 26.10. Выбор в полоске cookies → журнал согласий: all = given, min = refused, withdraw = withdrawn. POST JSON + CSRF, лимит 20 записей с адреса в час. Ответ 204. */
    public static function cookieConsent(): void
    {
        $in = json_decode((string)file_get_contents('php://input'), true);
        if (!is_array($in) || !Adapters::csrfCheck($in['csrf'] ?? null)) { http_response_code(403); return; }
        $map = ['all' => 'given', 'min' => 'refused', 'withdraw' => 'withdrawn', 'custom' => ''];
        $v = (string)($in['v'] ?? '');
        if (!isset($map[$v])) { http_response_code(422); return; }
        // 26.10 карточка cookie: «Настроить» → v=custom, s — статистика, r — рекомендации; p — до этого статистика была разрешена (тогда отказ = отзыв)
        $s = !empty($in['s']); $r = !empty($in['r']); $prev = !empty($in['p']);
        $src = 'cookie_bar';
        if ($v === 'custom') { $src = 'cookie_set_s' . (int)$s . 'r' . (int)$r; $map['custom'] = $s || $r ? 'given' : ($prev ? 'withdrawn' : 'refused'); }
        elseif ($v === 'min' && $prev) { $map['min'] = 'withdrawn'; }
        $ipHash = Keys::hash('shop-consent-rate', (string)($_SERVER['REMOTE_ADDR'] ?? ''));
        $key = 'ck_rate_' . $ipHash;
        $_SESSION[$key] = array_values(array_filter((array)($_SESSION[$key] ?? []), fn($t) => is_int($t) && $t > time() - 3600));
        if (count($_SESSION[$key]) >= 20) { http_response_code(429); return; }
        $_SESSION[$key][] = time();
        $u = Adapters::user();
        Consent::record('cookies', $u !== null ? (int)$u['id'] : null, $src, 'cookies', $map[$v]); // 26.10 РКН: отдельная Политика cookie
        http_response_code(204);
    }

    /** Подписка «Сообщить, когда выйдет приложение»: POST JSON, CSRF, почта, лимит 5 заявок с адреса в час. Ответ — JSON. */
    public static function appNotify(): void
    {
        header('Content-Type: application/json; charset=utf-8');
        $raw = (string)file_get_contents('php://input');
        $in = json_decode($raw, true);
        if (!is_array($in) || !Adapters::csrfCheck($in['csrf'] ?? null)) {
            http_response_code(403);
            echo View::json(['ok' => false, 'msg' => 'Обновите страницу и попробуйте ещё раз.']);
            return;
        }
        $email = mb_strtolower(trim((string)($in['email'] ?? '')));
        if (mb_strlen($email) > 190 || filter_var($email, FILTER_VALIDATE_EMAIL) === false) {
            http_response_code(422);
            echo View::json(['ok' => false, 'msg' => 'Проверьте адрес почты.']);
            return;
        }
        if (!Consent::ticked($in, 'pdn')) { // 26.10: отдельное согласие на обработку почты (152-ФЗ ст. 9)
            http_response_code(422);
            echo View::json(['ok' => false, 'msg' => 'Отметьте согласие на обработку почты — без него мы не можем вас записать.']);
            return;
        }
        // РКН В6 (26.10): письмо «приложение вышло — скачайте» продвигает сервис, то есть это реклама (38-ФЗ ст. 18 ч. 1) — нужна вторая, отдельная отметка
        if (!Consent::ticked($in, 'ads')) {
            http_response_code(422);
            echo View::json(['ok' => false, 'msg' => 'Отметьте согласие получить письмо о выходе приложения — это рекламное письмо, без отдельного согласия мы его не отправим.']);
            return;
        }
        $store = (string)($in['store'] ?? '');
        $store = isset(Adapters::appStores()[$store]) ? $store : '';
        $ipHash = Keys::hash('shop-app-notify', (string)($_SERVER['REMOTE_ADDR'] ?? ''), 64); // РКН В6: хэш IP с секретной солью (политика 3.7, 12.1)
        $recent = (int)Db::val('SELECT COUNT(*) FROM vs_shop_app_notify WHERE ip_hash = ? AND created_at > NOW() - INTERVAL 1 HOUR', [$ipHash]);
        if ($recent >= 5) {
            http_response_code(429);
            echo View::json(['ok' => false, 'msg' => 'Слишком много заявок. Попробуйте позже.']);
            return;
        }
        $token = bin2hex(random_bytes(16));
        Db::exec('INSERT INTO vs_shop_app_notify (email, store, ip_hash, ads_consent, confirm_token, confirmed_at) VALUES (?,?,?,1,?,NULL) ON DUPLICATE KEY UPDATE store = VALUES(store), ads_consent = 1, confirm_token = IF(confirmed_at IS NULL, VALUES(confirm_token), confirm_token)', [$email, $store, $ipHash, $token]);
        $tok = (string)Db::val('SELECT IF(confirmed_at IS NULL, confirm_token, NULL) FROM vs_shop_app_notify WHERE email = ?', [$email]);
        $consentUser = Adapters::user();
        Consent::record('pdn', $consentUser !== null ? (int)$consentUser['id'] : null, 'app_notify', null, 'given', $email); // Э30: почта подписчика — маска и отпечаток в журнале согласий
        Consent::record('marketing', $consentUser !== null ? (int)$consentUser['id'] : null, 'app_notify', null, 'given', $email); // РКН В6: согласие на одно рекламное письмо
        if ($tok !== '') { // РКН В6: подтверждение почты — без него письмо о приложении не уходит, неподтверждённые удаляются через 7 дней (бот pdn_retention)
            Adapters::sendMail($email, 'Подтвердите подписку — ВикСейл / VikSale', "Вы попросили сообщить о выходе приложения интернет-магазина ВикСейл / VikSale.\nЧтобы подтвердить, что это ваша почта, откройте ссылку и нажмите «Подтвердить»:\n" . Http::siteUrl() . '/shop/app-notify/confirm/' . $tok . "/\nЕсли вы не подписывались — ничего не делайте: адрес удалится через 7 дней.");
        }
        echo View::json(['ok' => true, 'msg' => $tok !== '' ? 'Почти готово: мы отправили на ' . $email . ' письмо со ссылкой — подтвердите подписку.' : 'Записали. Сообщим на ' . $email . ', как только приложение выйдет.']);
    }

    /** РКН В6: подтверждение почты подписчика. GET — страница с кнопкой (почтовые сканеры ссылок не подтверждают сами), POST с CSRF — подтверждение. */
    public static function appNotifyConfirm(string $token): void
    {
        $row = Db::row('SELECT id, email, confirmed_at FROM vs_shop_app_notify WHERE confirm_token = ?', [$token]);
        $done = false;
        if ($row !== null && $row['confirmed_at'] === null && ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'POST' && Adapters::csrfCheck($_POST['csrf'] ?? null)) {
            Db::exec('UPDATE vs_shop_app_notify SET confirmed_at = NOW() WHERE id = ? AND confirmed_at IS NULL', [(int)$row['id']]);
            $done = true;
        }
        $ok = $row !== null && ($done || $row['confirmed_at'] !== null);
        $body = $row === null ? '<p>Ссылка устарела или уже использована. Подписаться заново можно в подвале сайта — «Сообщить мне, когда выйдет».</p>'
            : ($ok ? '<p><b>Подписка подтверждена.</b> Пришлём одно письмо на ' . View::e(Consent::mask((string)$row['email'])) . ', когда приложение выйдет. Отказаться можно ссылкой в письме или на support@viksale.ru.</p>'
            : '<p>Подтвердите, что хотите получить одно письмо о выходе приложения на ' . View::e(Consent::mask((string)$row['email'])) . '.</p><form method="post"><input type="hidden" name="csrf" value="' . View::e(Adapters::csrfToken()) . '"><button class="btn btn-acc" type="submit">Подтвердить</button></form>');
        View::render('page', ['title' => 'Подписка на приложение — ВикСейл / VikSale', 'meta' => ['robots' => 'noindex'], 'page' => ['title' => 'Подписка на приложение', 'html' => $body], 'slug' => 'app-notify', 'tree' => Catalog::tree()]);
    }

    /** Э20. Колонки мега-меню для всех разделов (подгружаются при первом открытии меню). Файловый кэш 10 минут; seed_catalog_full.php его сбрасывает. */
    public static function menuCols(): void
    {
        $f = dirname(__DIR__, 2) . '/uploads/shop/menu-cols-cache.html';
        if (is_file($f) && filemtime($f) > time() - 600) {
            $html = (string)file_get_contents($f);
        } else {
            $html = '';
            foreach (Catalog::tree() as $i => $sec) {
                if ($i === 0 || $sec['children'] === []) continue;
                $html .= '<template data-for="' . (int)$i . '">' . View::part('menu_cols', ['sec' => $sec]) . '</template>';
            }
            @file_put_contents($f, $html, LOCK_EX);
        }
        header('Content-Type: text/html; charset=utf-8');
        header('Cache-Control: public, max-age=600');
        header('X-Robots-Tag: noindex');
        echo $html;
    }

    public static function sitemap(): void
    {
        header('Content-Type: application/xml; charset=utf-8');
        header('Cache-Control: public, max-age=3600');
        echo Sitemap::xml(max(0, min(1000, (int)($_GET['part'] ?? 0)))); // Э27: части при > 50 000 адресов
    }

    public static function robots(): void
    {
        header('Content-Type: text/plain; charset=utf-8');
        echo Sitemap::robots();
    }

    /** Информационные страницы магазина (документы — Э2; сейчас каркас с содержанием-заглушкой без заготовок «в разработке»). */
    public static function page(string $slug): void
    {
        // 26.10: политика переехала на понятный адрес — старый отвечает 301 (редакция ?v= сохраняется)
        if ($slug === 'personalnye-dannye') {
            $v = isset($_GET['v']) && preg_match('~^(' . Docs::KEY_RE . '|draft)$~', (string)$_GET['v']) ? '?v=' . (string)$_GET['v'] : '';
            Http::redirect('/shop/info/politika-konfidencialnosti/' . $v, 301);
        }
        // документы с редакциями — из shop/docs/<slug>/<дата>.txt
        if (isset(Docs::MAP[$slug])) {
            $v = isset($_GET['v']) && preg_match('~^(' . Docs::KEY_RE . '|draft)$~', (string)$_GET['v']) ? (string)$_GET['v'] : null;
            if ($v === 'draft') { // 26.10 РКН В1: проект новой редакции — до утверждения владельцем, не индексируется
                $cur = Docs::get($slug);
                $dr = Docs::draft($slug);
                if ($dr === null) Http::redirect($cur !== null ? '/shop/info/' . $slug . '/' : '/shop/info/istoriya-pravil/', 302);
                View::render('doc', ['title' => 'Проект: ' . Docs::MAP[$slug][0] . ' — ВикСейл / VikSale', 'meta' => ['canonical' => '/shop/info/' . $slug . '/', 'robots' => 'noindex,follow'],
                    'doc' => ['title' => Docs::MAP[$slug][0], 'is_draft' => true, 'current_label' => $cur['label'] ?? '', 'changes' => $dr['changes'], 'html' => $dr['html'], 'current' => false, 'versions' => $cur['versions'] ?? []], 'slug' => $slug, 'tree' => Catalog::tree()]);
                return;
            }
            $doc = Docs::get($slug, $v);
            if ($doc === null && $v === null && Docs::draft($slug) !== null) Http::redirect('/shop/info/' . $slug . '/?v=draft', 302); // новый документ ещё не утверждён — показываем проект
            if ($doc === null && $v !== null) {
                Http::redirect('/shop/info/' . $slug . '/', 302); // нет такой редакции → действующая
            }
            if ($doc !== null) {
                View::render('doc', ['seo' => ['type' => 'page', 'id' => $slug, 'ctx' => ['name' => $doc['title']]], 'title' => $doc['title'] . ' — ВикСейл / VikSale', 'meta' => ['canonical' => '/shop/info/' . $slug . '/', 'robots' => $doc['current'] ? null : 'noindex,follow'], 'doc' => $doc, 'slug' => $slug, 'tree' => Catalog::tree()]);
                return;
            }
        }
        if ($slug === 'istoriya-pravil') {
            $list = [];
            foreach (Docs::MAP as $sl => $m) { $vs = Docs::versions($sl); if ($vs) $list[] = ['slug' => $sl, 'title' => $m[0], 'versions' => $vs]; }
            View::render('history', ['title' => 'История изменений правил — ВикСейл / VikSale', 'meta' => ['canonical' => '/shop/info/istoriya-pravil/'], 'list' => $list, 'tree' => Catalog::tree()]);
            return;
        }
        if (class_exists(TermsPages::class) && TermsPages::handles($slug)) { TermsPages::render($slug); return; } // Э38: пять полных разделов шапки (флаг shop.terms.enabled; выключен — прежние короткие страницы)
        $pages = Pages::all();
        if (!isset($pages[$slug])) {
            Http::notFound();
        }
        View::render('page', ['seo' => ['type' => 'page', 'id' => $slug, 'ctx' => ['name' => $pages[$slug]['title']]], 'title' => $pages[$slug]['title'] . ' — ВикСейл / VikSale', 'meta' => ['canonical' => '/shop/info/' . $slug . '/'], 'page' => $pages[$slug], 'slug' => $slug, 'tree' => Catalog::tree()] + ($slug === 'voprosy' && Flags::on('shop.faq.assist') ? ['css' => ['faq_suggest.css'], 'js' => ['faq_suggest.js']] : [])); // 26.10: подсказки в поиске по вопросам
    }
}
