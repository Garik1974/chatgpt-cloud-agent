<?php
declare(strict_types=1);

/** Public category projection. No bootstrap, sessions, writes or provider calls in the pure seam. */
final class VsCategoryRead
{
    public const SORTS = [
        'date_desc' => 'Сначала новые', 'date_asc' => 'Сначала старые',
        'price_asc' => 'Цена по возрастанию', 'price_desc' => 'Цена по убыванию',
    ];

    public static function text($value, int $limit = 120): string
    {
        if (!is_string($value)) return '';
        return mb_substr(trim(preg_replace('/[\x00-\x1f\x7f]/u', '', $value) ?? ''), 0, $limit, 'UTF-8');
    }

    public static function icon($value): string
    {
        if (!is_string($value)) return '';
        $path = ltrim($value, '/');
        return preg_match('~^(?:assets/cat|uploads/ad_categories/icons)/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,119}\.(?:webp|png|jpe?g|avif|svg)$~D', $path)
            && !str_contains($path, '..') ? $path : '';
    }

    /** Inactive rows and their orphaned descendants never become public roots. */
    public static function tree(array $rows): array
    {
        $by = []; $slugs = [];
        foreach ($rows as $r) {
            if (!is_array($r) || (int)($r['active'] ?? 0) !== 1) continue;
            $id = (int)($r['id'] ?? 0); $p = (int)($r['parent_id'] ?? 0);
            $slug = self::text($r['slug'] ?? '', 121); $name = self::text($r['name'] ?? '', 200);
            if ($id < 1 || $p < 0 || !preg_match('/^[a-z0-9_-]{1,120}$/D', $slug) || $name === '') {
                throw new RuntimeException('Invalid public taxonomy');
            }
            if (isset($by[$id]) || isset($slugs[$slug])) throw new RuntimeException('Duplicate public taxonomy');
            $by[$id] = ['id'=>$id, 'parent_id'=>$p, 'slug'=>$slug, 'name'=>$name,
                'icon'=>self::icon($r['icon'] ?? ''), 'sort'=>(int)($r['sort'] ?? 0)];
            $slugs[$slug] = $id;
        }
        $visible = [];
        foreach ($by as $id=>$row) {
            $seen = []; $cur = $id; $ok = true;
            while ($cur !== 0) {
                if (!isset($by[$cur])) { $ok = false; break; }
                if (isset($seen[$cur]) || count($seen) >= 16) throw new RuntimeException('Cyclic public taxonomy');
                $seen[$cur] = true; $cur = $by[$cur]['parent_id'];
            }
            if ($ok) $visible[$id] = $row;
        }
        uasort($visible, static fn(array $a, array $b): int => [$a['sort'], $a['name'], $a['id']] <=> [$b['sort'], $b['name'], $b['id']]);
        $kids = []; $slugs = [];
        foreach ($visible as $id=>$row) { $kids[$row['parent_id']][] = $id; $slugs[$row['slug']] = $id; }
        $nodes = []; $walk = static function (int $id) use (&$walk, &$nodes, $visible, $kids): void {
            foreach ($kids[$id] ?? [] as $child) {
                $r = $visible[$child]; $nodes[] = [$r['id'], $r['parent_id'], $r['slug'], $r['name'], $r['icon']];
                $walk($child);
            }
        };
        $walk(0);
        return ['by'=>$visible, 'slug'=>$slugs, 'kids'=>$kids, 'n'=>$nodes];
    }

    public static function descendants(array $tree, int $id): array
    {
        if ($id === 0) return array_map('intval', array_keys($tree['by']));
        if (!isset($tree['by'][$id])) return [];
        $out = []; $walk = static function (int $at) use (&$walk, &$out, $tree): void {
            $out[] = $at; foreach ($tree['kids'][$at] ?? [] as $next) $walk($next);
        };
        $walk($id); return $out;
    }

    public static function trail(array $tree, int $id): array
    {
        $out = [];
        while ($id && isset($tree['by'][$id])) { array_unshift($out, $tree['by'][$id]); $id = $tree['by'][$id]['parent_id']; }
        return $out;
    }

    /** Context only: this does not enable package 48/51 or replace their feature gates. */
    public static function context(array $tree, int $id): array
    {
        $path = self::trail($tree, $id); $slugs = array_column($path, 'slug');
        if (array_intersect($slugs, ['zapchasti-i-aksessuary-2', 'zarubezhnaya-nedvizhimost'])) return ['v'=>'general'];
        $auto = [
            'transport'=>['cars','all'], 'avtomobili'=>['cars','all'], 'mototsikly-i-mototekhnika'=>['moto','all'],
            'vezdekhody'=>['moto','allterrain'], 'karting'=>['moto','kart'], 'kvadrotsikly-i-baggi'=>['moto','atv'],
            'mopedy-i-skutery'=>['moto','scooter'], 'mototsikly'=>['moto','moto'], 'snegokhody'=>['moto','snow'],
            'gruzoviki-i-spetstekhnika'=>['truck','all'], 'gruzoviki'=>['truck','truck'], 'selkhoztekhnika'=>['truck','agri'],
            'sedelnye-tyagachi'=>['truck','tractor'], 'pritsepy'=>['truck','trailer'], 'ekskavatory'=>['truck','build'],
            'avtobusy'=>['truck','bus'], 'avtokrany'=>['truck','build'], 'buldozery'=>['truck','build'],
            'kommunalnaya-tekhnika'=>['truck','communal'], 'lyogkiy-kommercheskiy-transport'=>['truck','lcv'],
            'navesnoe-oborudovanie'=>['truck','attach'], 'pogruzchiki'=>['truck','loader'], 'stroitelnaya-tekhnika'=>['truck','build'],
            'arenda-spetstekhniki'=>['rent','special'], 'vodnyy-transport'=>['water','all'], 'vyoselnye-lodki'=>['water','boat'],
            'gidrotsikly'=>['water','jetski'], 'katera-i-yakhty'=>['water','motorboat'], 'motornye-lodki-i-motory'=>['water','motor'],
        ];
        $realty = [
            'nedvizhimost'=>['sale','flat','any'], 'kupit-zhilyo'=>['sale','flat','any'], 'vse-kvartiry'=>['sale','flat','any'],
            'vtorichka'=>['sale','flat','sec'], 'novostroyki'=>['sale','flat','new'], 'katalog-novostroek'=>['sale','flat','new'],
            'doma-dachi-kottedzhi'=>['sale','house','any'], 'komnaty'=>['sale','room','any'], 'puteshestviya'=>['daily','flat','any'],
            'kvartiry-posutochno'=>['daily','flat','any'], 'doma-dachi-i-kottedzhi'=>['daily','house','any'],
            'komnaty-i-koyko-mesta'=>['daily','room','any'], 'oteli'=>['daily','flat','any'],
            'snyat-dolgosrochno'=>['rent','flat','any'], 'kvartiry'=>['rent','flat','any'],
            'doma-dachi-i-kottedzhi-2'=>['rent','house','any'], 'komnaty-i-koyko-mesta-2'=>['rent','room','any'],
            'kommercheskaya-nedvizhimost'=>['sale','comm','any'], 'drugie-kategorii'=>['sale','land','any'],
            'zemelnye-uchastki'=>['sale','land','any'], 'garazhi-i-mashinomesta'=>['sale','garage','any'],
        ];
        foreach (array_reverse($path) as $row) {
            $slug = $row['slug'];
            if (($slugs[0] ?? '') === 'transport' && isset($auto[$slug])) return ['v'=>'auto', 'tr'=>$auto[$slug][0], 'kind'=>$auto[$slug][1]];
            if (($slugs[0] ?? '') === 'nedvizhimost' && isset($realty[$slug])) return ['v'=>'realty', 'deal'=>$realty[$slug][0], 'type'=>$realty[$slug][1], 'market'=>$realty[$slug][2]];
        }
        return ['v'=>'general'];
    }

    public static function dictNames(array $context): array
    {
        return ($context['v'] ?? '') === 'auto' ? ['body_types','colors'] : (($context['v'] ?? '') === 'realty' ? ['districts','complexes'] : []);
    }

    private static function amount($value): ?int
    {
        if (!is_string($value) && !is_int($value)) return null;
        $value = trim((string)$value);
        return preg_match('/^\d{1,12}$/D', $value) ? (int)$value : null;
    }

    public static function filters(array $query, array $dictNames = []): array
    {
        $sort = self::text($query['sort'] ?? 'date_desc', 20);
        $aliases = ['new'=>'date_desc','def'=>'date_desc','cheap'=>'price_asc','exp'=>'price_desc'];
        $sort = $aliases[$sort] ?? $sort;
        $min = self::amount($query['price_min'] ?? $query['min'] ?? null);
        $max = self::amount($query['price_max'] ?? $query['max'] ?? null);
        if ($min !== null && $max !== null && $min > $max) [$min,$max] = [$max,$min];
        $page = self::amount($query['page'] ?? '1'); $city = self::amount($query['city_id'] ?? $query['city'] ?? null);
        $dicts = [];
        foreach ($dictNames as $name) {
            $raw = is_array($query['filter'] ?? null) ? ($query['filter'][$name] ?? []) : [];
            if (!is_array($raw)) continue;
            $codes = [];
            foreach (array_slice($raw, 0, 20) as $code) if (is_string($code) && preg_match('/^[a-z0-9_-]{1,60}$/D', $code)) $codes[$code] = true;
            if ($codes) $dicts[$name] = array_map('strval',array_keys($codes));
        }
        return ['q'=>self::text($query['q'] ?? '',120), 'city_id'=>($city !== null && $city > 0 && $city <= 2147483647) ? $city : 0,
            'price_min'=>$min, 'price_max'=>$max, 'photo'=>($query['photo'] ?? '') === '1',
            'sort'=>isset(self::SORTS[$sort]) ? $sort : 'date_desc', 'page'=>max(1,min(100000,(int)($page ?? 1))), 'filter'=>$dicts];
    }

    /** One WHERE and one argument vector serve both COUNT and rows. */
    public static function plan(array $ids, array $f): array
    {
        $ids = array_values(array_unique(array_filter(array_map('intval',$ids), static fn(int $id): bool => $id > 0)));
        $where = ["a.status='published'", 'a.hidden=0']; $params = [];
        if (!$ids) $where[] = '1=0';
        else { $where[] = 'a.category_id IN (' . implode(',',array_fill(0,count($ids),'?')) . ')'; $params = $ids; }
        if ($f['q'] !== '') {
            $like = '%' . str_replace(['!','%','_'],['!!','!%','!_'],$f['q']) . '%';
            $where[] = "(a.title LIKE ? ESCAPE '!' OR a.description LIKE ? ESCAPE '!')"; $params[] = $like; $params[] = $like;
        }
        if ($f['city_id'] > 0) { $where[] = 'a.city_id=?'; $params[] = $f['city_id']; }
        if ($f['price_min'] !== null) { $where[] = 'a.price>=?'; $params[] = $f['price_min']; }
        if ($f['price_max'] !== null) { $where[] = 'a.price<=?'; $params[] = $f['price_max']; }
        if ($f['photo']) $where[] = "EXISTS (SELECT 1 FROM vs_addad_photos ph WHERE ph.listing_id=a.id AND ph.user_id=a.user_id AND ph.file REGEXP '^[a-zA-Z0-9_-]{1,59}[.]webp$' AND BINARY RIGHT(ph.file,5)=BINARY '.webp')";
        foreach ($f['filter'] as $name=>$codes) {
            if (!$codes) continue;
            $where[] = 'EXISTS (SELECT 1 FROM vs_listing_dict ld JOIN vs_dict d ON d.name=ld.dict AND d.hidden=0 JOIN vs_dict_item di ON di.dict_id=d.id AND di.code=ld.code AND di.hidden=0 WHERE ld.listing_id=a.id AND ld.dict=? AND ld.code IN (' . implode(',',array_fill(0,count($codes),'?')) . '))';
            $params[] = $name; array_push($params,...$codes);
        }
        $sort = ['date_desc'=>'a.published_at DESC, a.id DESC', 'date_asc'=>'a.published_at IS NULL, a.published_at ASC, a.id ASC',
            'price_asc'=>'a.price IS NULL, a.price ASC, a.id DESC', 'price_desc'=>'a.price IS NULL, a.price DESC, a.id DESC'];
        return ['where'=>implode(' AND ',$where), 'params'=>$params, 'order'=>$sort[$f['sort']] ?? $sort['date_desc']];
    }

    public static function query(array $f): array
    {
        $out = [];
        foreach (['q','city_id','price_min','price_max','photo','sort','filter'] as $key) {
            $v = $f[$key];
            if ($v === null || $v === '' || $v === false || $v === [] || ($key === 'city_id' && $v === 0) || ($key === 'sort' && $v === 'date_desc')) continue;
            $out[$key] = $v === true ? '1' : $v;
        }
        return $out;
    }

    public static function url(string $slug = '', string $base = ''): string
    {
        if ($slug !== '' && !preg_match('/^[a-z0-9_-]{1,120}$/D',$slug)) throw new InvalidArgumentException('Invalid category slug');
        return rtrim($base,'/') . '/category/' . ($slug === '' ? '' : $slug . '/');
    }

    public static function pageUrl(string $slug, array $f, int $page, string $base = ''): string
    {
        $q = self::query($f); if ($page > 1) $q['page'] = $page;
        return self::url($slug,$base) . ($q ? '?' . http_build_query($q,'','&',PHP_QUERY_RFC3986) : '');
    }

    public static function settings(array $values, array $tree): array
    {
        $mode = $values['catalog_view'] ?? 'grid';
        if (!in_array($mode,['grid','rail','compact'],true)) $mode = 'grid';
        $raw = $values['catalog_popular'] ?? [];
        if (is_string($raw)) { $decoded = json_decode($raw,true); $raw = is_array($decoded) ? $decoded : preg_split('/[\s,]+/',$raw); }
        $popular = [];
        foreach (is_array($raw) ? $raw : [] as $slug) if (is_string($slug) && isset($tree['slug'][$slug])) $popular[$slug] = true;
        return ['mode'=>$mode, 'popular'=>array_slice(array_keys($popular),0,8)];
    }
}

function vsCategoryRoute(string $uri): bool
{
    $legacy = in_array($uri,['/category.html','/category.php'],true);
    if (!$legacy && $uri !== '/category' && !str_starts_with($uri,'/category/')) return false;
    $base = defined('VS_BASE_PATH') ? rtrim((string)VS_BASE_PATH,'/') : '';
    $e = static fn($value): string => htmlspecialchars((string)$value,ENT_QUOTES | ENT_SUBSTITUTE,'UTF-8');
    if (!in_array($_SERVER['REQUEST_METHOD'] ?? 'GET',['GET','HEAD'],true)) {
        http_response_code(405); header('Allow: GET, HEAD'); vsPage(['title'=>'Метод не поддерживается','body'=>'<main class="vh-wrap cp"><h1>Метод не поддерживается</h1></main>']); return true;
    }
    // vsPage owns the existing theme cookie; only feed it a valid scalar on this route.
    if (isset($_GET['theme']) && !in_array($_GET['theme'],['light','dark'],true)) unset($_GET['theme']);
    $bufferLevel = ob_get_level();
    try {
        $pdo = db();
        $tree = VsCategoryRead::tree($pdo->query('SELECT id,parent_id,slug,name,icon,active,sort FROM categories WHERE active=1 ORDER BY sort,name,id')->fetchAll(PDO::FETCH_ASSOC));
        if (!$tree['by']) throw new RuntimeException('Public taxonomy unavailable');
        $slug = '';
        if ($legacy) $slug = VsCategoryRead::text($_GET['c'] ?? $_GET['slug'] ?? $_GET['category'] ?? '',121);
        elseif (preg_match('~^/category/([a-z0-9_-]{1,120})/?$~D',$uri,$m)) $slug = $m[1];
        elseif (!in_array($uri,['/category','/category/'],true)) $slug = '!invalid';
        $catalog = $slug === '';
        $id = $tree['slug'][$slug] ?? 0;
        $found = $catalog || $slug === 'all' || $id > 0;
        if (!$found) {
            http_response_code(404);
            vsPage(['title'=>'Категория не найдена — ВикСейл','body'=>'<main class="vh-wrap cp"><h1>Категория не найдена</h1><p><a href="'.$e(VsCategoryRead::url('',$base)).'">Все категории</a></p></main>']); return true;
        }
        $context = VsCategoryRead::context($tree,$id);
        $f = VsCategoryRead::filters($_GET,VsCategoryRead::dictNames($context));
        if ($legacy || $uri === '/category') {
            header('Location: '.VsCategoryRead::pageUrl($slug,$f,$f['page'],$base),true,301); return true;
        }
        // Old home chips carried a child name. Resolve only an unambiguous real descendant.
        $sub = VsCategoryRead::text($_GET['sub'] ?? '',200);
        if ($id && $sub !== '') {
            $matches = array_filter(VsCategoryRead::descendants($tree,$id),static fn(int $child): bool => $child !== $id && $tree['by'][$child]['name'] === $sub);
            if (count($matches) === 1) { $child = $tree['by'][reset($matches)]; header('Location: '.VsCategoryRead::pageUrl($child['slug'],$f,1,$base),true,302); return true; }
        }
        $category = $id ? $tree['by'][$id] : ['id'=>0,'parent_id'=>0,'slug'=>$slug,'name'=>$catalog ? 'Все категории' : 'Все объявления','icon'=>''];
        $trail = VsCategoryRead::trail($tree,$id);
        $kids = $tree['kids'][$id] ?? [];
        $settings = ['mode'=>'grid','popular'=>[]]; $syn = [];
        if ($catalog) {
            try {
                $s = $pdo->prepare('SELECT k,v FROM vs_settings WHERE k IN (?,?)'); $s->execute(['catalog_view','catalog_popular']);
                $settings = VsCategoryRead::settings($s->fetchAll(PDO::FETCH_KEY_PAIR),$tree);
            } catch (Throwable $err) { error_log('category catalog settings unavailable'); }
            if (is_file(__DIR__.'/VsCatTree.php')) {
                require_once __DIR__.'/VsCatTree.php';
                try { $syn = (array)(vscatPayload()['syn'] ?? []); } catch (Throwable $err) { error_log('category synonyms unavailable'); }
            }
        }
        $items = []; $total = 0; $pages = 1; $page = 1; $cities = []; $dicts = []; $photos = [];
        if (!$catalog) {
            $selectedCity = null;
            if ($f['city_id']) {
                $st = $pdo->prepare('SELECT id,name,region_name FROM cities WHERE id=? LIMIT 1'); $st->execute([$f['city_id']]); $selectedCity = $st->fetch(PDO::FETCH_ASSOC);
                if (!$selectedCity) $f['city_id'] = 0;
            }
            foreach (VsCategoryRead::dictNames($context) as $name) {
                $dictSql = 'SELECT d.title,i.code,i.n FROM vs_dict d JOIN vs_dict_item i ON i.dict_id=d.id WHERE d.name=? AND d.hidden=0 AND i.hidden=0';
                $st = $pdo->prepare($dictSql.' ORDER BY i.sort,i.n LIMIT 1000'); $st->execute([$name]); $options = $st->fetchAll(PDO::FETCH_ASSOC);
                $indexed = []; foreach ($options as $option) $indexed[$option['code']] = $option;
                if (!empty($f['filter'][$name])) {
                    // Keep selected public values even beyond the bounded visible option list.
                    $codes = $f['filter'][$name];
                    $st = $pdo->prepare($dictSql.' AND i.code IN ('.implode(',',array_fill(0,count($codes),'?')).')'); $st->execute(array_merge([$name],$codes));
                    $valid = []; foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $option) { $indexed[$option['code']] = $option; $valid[] = $option['code']; }
                    if ($valid) $f['filter'][$name] = $valid; else unset($f['filter'][$name]);
                }
                if ($indexed) { $options = array_values($indexed); $dicts[$name] = ['title'=>$options[0]['title'],'items'=>$options]; }
            }
            $ids = VsCategoryRead::descendants($tree,$id);
            $plan = VsCategoryRead::plan($ids,$f);
            $count = $pdo->prepare('SELECT COUNT(*) FROM ads a WHERE '.$plan['where']); $count->execute($plan['params']); $total = (int)$count->fetchColumn();
            $pages = max(1,(int)ceil($total/24)); $page = min($f['page'],$pages); $offset = ($page-1)*24;
            $st = $pdo->prepare('SELECT a.id,a.title,a.price,a.published_at,a.category_id,ci.name AS city_name FROM ads a LEFT JOIN cities ci ON ci.id=a.city_id WHERE '.$plan['where'].' ORDER BY '.$plan['order'].' LIMIT 24 OFFSET '.$offset);
            $st->execute($plan['params']); $items = $st->fetchAll(PDO::FETCH_ASSOC);
            if ($items && is_file(__DIR__.'/VsHomeFeed.php')) {
                require_once __DIR__.'/VsHomeFeed.php';
                try { $photos = vsHomePublishedPhotos($pdo,dirname(__DIR__),array_column($items,'id')); }
                catch (Throwable $err) { error_log('category attached photos unavailable'); }
            }
            $basePlan = VsCategoryRead::plan($ids,VsCategoryRead::filters([]));
            $st = $pdo->prepare('SELECT ci.id,ci.name,ci.region_name FROM cities ci WHERE EXISTS (SELECT 1 FROM ads a WHERE a.city_id=ci.id AND '.$basePlan['where'].') ORDER BY ci.name,ci.id LIMIT 500');
            $st->execute($basePlan['params']); $cities = $st->fetchAll(PDO::FETCH_ASSOC);
            if ($selectedCity && !in_array($f['city_id'],array_map('intval',array_column($cities,'id')),true)) $cities[] = $selectedCity;
        }
        $client = ['tree'=>['n'=>$tree['n'],'syn'=>$syn], 'base'=>$base, 'mode'=>$settings['mode'], 'popular'=>$settings['popular'], 'current'=>$slug];
        ob_start(); require __DIR__.'/../templates/category-live.php'; $body = (string)ob_get_clean();
        $head = '<link rel="stylesheet" href="'.$e($base.'/assets/vs-category-live.css').'">';
        if ($catalog) $head .= '<link rel="stylesheet" href="'.$e($base.'/assets/vs-allcats-live.css').'"><script src="'.$e($base.'/assets/vs-allcats-live.js').'" defer></script>';
        $head .= '<script src="'.$e($base.'/assets/vs-category-live.js').'" defer></script>';
        vsPage(['anim_page'=>'search','title'=>$category['name'].' — ВикСейл','body'=>$body,'body_class'=>'vs-category-live','head_extra'=>$head]);
    } catch (Throwable $err) {
        while (ob_get_level() > $bufferLevel) ob_end_clean();
        error_log('category public read failed: '.get_class($err)); http_response_code(503);
        vsPage(['title'=>'Категории временно недоступны — ВикСейл','body'=>'<main class="vh-wrap cp"><h1>Категории временно недоступны</h1><p>Попробуйте обновить страницу немного позже.</p><p><a href="'.$e($base.'/').'">На главную</a></p></main>']);
    }
    return true;
}
