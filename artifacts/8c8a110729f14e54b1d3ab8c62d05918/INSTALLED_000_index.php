<?php
declare(strict_types=1);
require_once __DIR__ . '/bootstrap.php';
require_once __DIR__ . '/lib_layout.php';

$uri = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/';
$uri = '/' . ltrim(preg_replace('#^/test#', '', $uri) ?? '', '/');

if (defined('VSAG_CTX') && str_starts_with($uri, '/admin2/api/')) {
    $adminApiRoutes = [
        '/admin2/api/login' => '/api/v7/admin-login.php',
        '/admin2/api/dash' => '/api/v7/admin-dash.php',
        '/admin2/api/dash-kit' => '/api/v7/admin-dash-kit.php',
        '/admin2/api/sec' => '/api/v7/admin-sec.php',
        '/admin2/api/docs' => '/api/v7/admin-docs.php',
        '/admin2/api/logout' => '/api/v7/admin-logout.php',
    ];
    if (isset($adminApiRoutes[$uri])) {
        require __DIR__ . $adminApiRoutes[$uri];
        exit;
    }
    /* 2026-11-18: /admin2/api/<name> -> /api/v7/admin-<name>.php (тот же wildcard, что A2 для /api/v7/admin/).
       Без этого каркас 59 (iso=true) звал data-api="/admin2/api/dash" и получал пустой 404 — экраны стояли пустыми. */
    if (preg_match('#^/admin2/api/([a-z0-9\-_]+)$#i', $uri, $__dashM)) {
        $__dashName = strtolower($__dashM[1]);
        $__dashFile = __DIR__ . '/api/v7/admin-' . $__dashName . '.php';
        if (!is_file($__dashFile) && $__dashName === 'bots') $__dashFile = __DIR__ . '/api/v7/_bots_admin.php';
        if (is_file($__dashFile)) { require $__dashFile; exit; }
    }
    header('Content-Type: application/json; charset=utf-8');
    http_response_code(404);
    echo json_encode(['error'=>['code'=>'NOT_FOUND','message'=>'','details'=>(object)[]]], JSON_UNESCAPED_UNICODE);
    exit;
}

/* Original standalone authentication page and exact package47 API. */
if (in_array($uri, ['/login','/login/','/register','/register/'], true)) {
    require __DIR__ . '/templates/auth-original-page.php';
    exit;
}
if (in_array($uri, ['/api/v7/auth/enter/send','/api/v7/auth/enter/check','/api/v7/auth/enter/register'], true)) {
    require __DIR__ . '/api/v7/lk-enter.php';
    exit;
}

/* Package70 callback: native public route, independently disabled until configured. */
if (preg_match('~^/api/v7/receipts/callback/([A-Za-z0-9]{32,64})$~D', (string)parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH), $vsReceiptCallbackMatch)) {
    $_GET['t'] = $vsReceiptCallbackMatch[1];
    require __DIR__ . '/api/v7/receipts-callback.php';
    exit;
}

/* Finite native public browse routes; each handler retains its module and session guards. */
require_once __DIR__ . '/lib/VsPublicBrowse.php';
$vsBrowse = vsBrowseRoute((string)parse_url((string)($_SERVER['REQUEST_URI'] ?? '/'), PHP_URL_PATH), $_GET);
if ($vsBrowse !== null) { vsBrowseDispatch($vsBrowse); exit; }

/* --- API Routing --- */
if (parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) === '/api/v7/admin/login') {
    require __DIR__ . '/api/v7/admin-login.php';
    exit;
}

/* Wildcard-роутинг админки: /api/v7/admin/<name>?action=... → /api/v7/admin-<name>.php
 * Патч A2 по /.viksale-private/FIX_ADMIN_PROMPT.md от 2026-11-12.
 * Явный роут admin/login обработан выше; здесь только остальные имена. */
if (preg_match('#^/api/v7/admin/([a-z0-9\-_]+)(/.*)?$#i', $uri, $__admM)) {
    $__admName = strtolower($__admM[1]);
    $__admFile = __DIR__ . '/api/v7/admin-' . $__admName . '.php';
    if (!is_file($__admFile) && $__admName === 'bots') $__admFile = __DIR__ . '/api/v7/_bots_admin.php';
    if (is_file($__admFile)) {
        if (!empty($__admM[2])) $_GET['a'] = ltrim($__admM[2], '/');
        require $__admFile;
        exit;
    }
    header('Content-Type: application/json; charset=utf-8');
    http_response_code(404);
    echo json_encode(['error'=>['code'=>'NOT_FOUND','message'=>'','details'=>(object)[]]], JSON_UNESCAPED_UNICODE);
    exit;
}

/* Finite home strip projection. Module feature guards remain authoritative. */
if ($uri === '/api/v7/home-strips') {
    require __DIR__ . '/api/v7/home-strips.php';
    exit;
}

/* One finite authenticated bonus read resource; no mutation subroutes are enabled. */
if ($uri === '/api/v7/bonus/summary') {
    require __DIR__ . '/api/v7/bonus-summary.php';
    exit;
}

/* One finite own-session wallet read resource. No mutation subroutes. */
if ($uri === '/api/v7/wallet') {
    require __DIR__ . '/api/v7/wallet-summary.php';
    exit;
}

if (str_starts_with($uri, '/api/v7/')) {
    $apiMap = [
        '/api/v7/anim' => '/api/v7/anim-public.php',
        '/api/v7/lk/addad' => '/api/v7/lk-addad.php',
        '/api/v7/my-ads' => '/api/v7/my-ads.php',
        '/api/v7/lk/location' => '/api/v7/lk-location.php',
        '/api/v7/cats' => '/api/v7/cats.php',
        '/api/v7/cities/dict' => '/api/v7/cities.php',
        '/api/v7/cities/suggest' => '/api/v7/cities.php',
        '/api/v7/cities/near' => '/api/v7/cities.php',
        '/api/v7/cities/where' => '/api/v7/cities.php',
        '/api/v7/cities' => '/api/v7/cities.php',
        '/api/v7/suggest/f' => '/api/v7/suggest-f.php',
        '/api/v7/suggest/q' => '/api/v7/suggest.php',
        '/api/v7/suggest/miss' => '/api/v7/suggest.php',
        '/api/v7/suggest' => '/api/v7/suggest.php',
        '/api/v7/dict' => '/api/v7/dict.php',
        '/api/v7/admin/dict' => '/api/v7/admin-dict.php',
        '/api/v7/admin/veh' => '/api/v7/admin-veh.php',
        '/api/v7/veh/makes' => '/api/v7/veh.php',
        '/api/v7/veh/make' => '/api/v7/veh.php',
        '/api/v7/veh' => '/api/v7/veh.php',
    ];
    foreach ($apiMap as $prefix => $file) {
        if ($uri === $prefix || ($prefix !== '/api/v7/suggest/f' && $prefix !== '/api/v7/anim' && str_starts_with($uri, $prefix . '/'))) {
            $full = __DIR__ . $file;
            // Подмаршруты: /api/v7/cities/dict → $_GET['a']='dict'; /api/v7/suggest/q → $_GET['a']='q'
            if (strpos($uri, '/api/v7/cities/') === 0) {
                $_GET['a'] = substr($uri, strlen('/api/v7/cities/'));
            } elseif (strpos($uri, '/api/v7/suggest/') === 0) {
                $_GET['a'] = substr($uri, strlen('/api/v7/suggest/'));
            }
            if (is_file($full)) {
                try {
                    require_once $full;
                } catch (Throwable $e) {
                    header('Content-Type: application/json; charset=utf-8');
                    http_response_code(500);
                    if ($e instanceof VslFail) {
                        http_response_code($e->http);
                        echo json_encode(['error'=>['code'=>$e->codeStr,'message'=>$e->msg,'details'=>(object)$e->details]], JSON_UNESCAPED_UNICODE);
                    } else {
                        error_log('VikSale API: request failed');
                        echo json_encode(['error'=>['code'=>'SERVER','message'=>'Не получилось, попробуйте ещё раз','details'=>(object)[]]], JSON_UNESCAPED_UNICODE);
                    }
                }
                exit;
            }
        }
    }
    /* ЛК: /api/v7/lk/<name> -> /api/v7/lk-<name>.php */
    if (preg_match('#^/api/v7/lk/([a-z0-9\-]+)$#i', $uri, $__lkM)) {
        $__lkFile = __DIR__ . '/api/v7/lk-' . strtolower($__lkM[1]) . '.php';
        if (is_file($__lkFile)) {
            try { require_once $__lkFile; }
            catch (Throwable $e) { header('Content-Type: application/json; charset=utf-8'); http_response_code(500);
                echo json_encode(['error'=>['code'=>($e instanceof VslFail ? $e->codeStr : 'SERVER'),'message'=>($e instanceof VslFail ? $e->msg : 'Ошибка сервера'),'details'=>(object)[]]], JSON_UNESCAPED_UNICODE); }
            exit;
        }
    }
    header('Content-Type: application/json; charset=utf-8');
    http_response_code(404);
    echo json_encode(['error' => 'API route not found']);
    exit;
}

/* --- Каталог авто --- */
if (strpos($uri, '/catalog/auto') === 0) {
    $tpl = __DIR__ . '/templates/catalog-auto.php';
    if (is_file($tpl)) {
        // Передаём сегменты из URI: /catalog/auto/<brand>/<model>/<gen>/
        $parts = array_values(array_filter(explode('/', trim(substr($uri, strlen('/catalog/auto')), '/'))));
        if (isset($parts[0])) $_GET['brand'] = $parts[0];
        if (isset($parts[1])) $_GET['model'] = $parts[1];
        if (isset($parts[2])) $_GET['gen'] = $parts[2];
        require $tpl;
        exit;
    }
}
/* --- Подача объявления --- */
if (in_array($uri, ['/account/add-ad','/account/add-ad/','/account/edit-ad','/account/edit-ad/'], true)) {
    $uid = currentUserId();
    $isEdit = str_starts_with($uri, '/account/edit-ad');
    $editId = $isEdit ? filter_var($_GET['id'] ?? null, FILTER_VALIDATE_INT, ['options'=>['min_range'=>1]]) : null;
    $returnTo = $isEdit && $editId ? '/account/edit-ad?id=' . $editId : '/account/add-ad';
    if (!$uid) { header('Location: /login?back=' . rawurlencode($returnTo), true, 303); exit; }
    if ($isEdit) {
        $own = db()->prepare('SELECT id FROM ads WHERE id = ? AND user_id = ?');
        $own->execute([$editId ?: 0,$uid]);
        if (!$editId || !$own->fetchColumn()) { http_response_code(404); vsPage(['title'=>'Объявление не найдено — ВикСейл','body'=>'<main class="lk-main"><h1>Объявление не найдено</h1></main>','body_class'=>'lk-main-page']); exit; }
    }
    $tpl = __DIR__ . '/templates/account-addad.php';
    if (is_file($tpl)) {
        ob_start();
        include $tpl;
        $inner = ob_get_clean();
        vsPage(['anim_page'=>'lk','title'=>($isEdit?'Изменение объявления':'Разместить объявление').' — ВикСейл', 'body'=>'<main class="lk-main">'.$inner.'</main>', 'body_class' => 'lk-main-page']);
        exit;
    }
}

/* --- Мои объявления --- */
if ($uri === '/account/ads/' || $uri === '/account/ads') {
    $uid = currentUserId();
    if (!$uid) { header('Location: /login?back=/account/ads/', true, 303); exit; }
    $tpl = __DIR__ . '/templates/account-ads.php';
    if (is_file($tpl)) {
        ob_start();
        include $tpl;
        $inner = ob_get_clean();
        vsPage(['anim_page'=>'lk','title'=>'Мои объявления — ВикСейл', 'body'=>'<main class="lk-main">'.$inner.'</main>', 'body_class' => 'lk-main-page']);
        exit;
    }
}



/* --- Главная --- */
if ($uri === '/' || $uri === '/index.php') {
    $html = file_get_contents(__DIR__ . '/templates/home.html');
    $usesLiveHomeFeed = str_contains($html, '<!--VIKSALE_HOME_DATA-->');
    if (!$usesLiveHomeFeed) {
        $total = 0;
        try { $total = (int)db()->query("SELECT COUNT(*) FROM `ads` WHERE status='published' AND hidden=0")->fetchColumn(); } catch (Throwable $e) {}
        $real = number_format($total, 0, ',', ' ');
        $html = preg_replace('#61\s*620(\s*объявлени)#u', $real.'${1}', $html);
        $html = preg_replace('#(\d{1,3}(?:\s\d{3})+)(\s+объявлени)#u', $real.'${2}', $html);
    }

    // Подстановка внутренних ссылок на /-префикс
    $html = str_replace('action="/search/"', 'action="/search/"', $html);
    $html = str_replace('href="/login?back=/"', 'href="/login?back=/"', $html);
    $html = str_replace('href="/account/add-ad"', 'href="/account/add-ad"', $html);
    $html = str_replace('href="/account/', 'href="/account/', $html);
    $html = str_replace('href="/category/', 'href="/category/', $html);
    $html = str_replace('href="/search/', 'href="/search/', $html);
    $html = str_replace('href="/messages/"', 'href="/messages/"', $html);
    $html = str_replace('href="/help/"', 'href="/help/"', $html);

    // Универсальная замена: '/' → реальный префикс
    $basePrefix = rtrim(VS_BASE_PATH, '/') . '/';
    $html = str_replace('/', $basePrefix, $html);
    if ($usesLiveHomeFeed) {
        require_once __DIR__ . '/lib/VsHomeFeed.php';
        try {
            $homeFeed = vsHomePublishedFeed(db(), __DIR__);
        } catch (Throwable $e) {
            error_log('VikSale home feed unavailable');
            $homeFeed = vsHomeEmptyFeed();
        }
        $total = $homeFeed['total'] === null ? null : number_format($homeFeed['total'], 0, ',', ' ');
        $today = $homeFeed['today'] === null ? '—' : number_format($homeFeed['today'], 0, ',', ' ');
        $html = strtr($html, [
            '<!--VIKSALE_HOME_DATA-->' => vsHomeFeedScript($homeFeed),
            '{{VIKSALE_HOME_SEARCH}}' => $total === null ? 'Поиск объявлений…' : 'Поиск среди ' . $total . ' объявлений…',
            '{{VIKSALE_HOME_SEARCH_SHORT}}' => $total === null ? 'Объявления…' : $total . ' объявлений…',
            '{{VIKSALE_HOME_TODAY}}' => $today,
        ]);
    }
    require_once __DIR__ . '/lib/VsHomeStripRead.php';
    $homeStrips = vsHomeStripInitial();
    $html = vsShellHydrate($html, vsShellContext($homeFeed['total'] ?? null));
    $html = vsHomeStripHydrate($html, $homeStrips);
    header('Content-Type: text/html; charset=utf-8');
    header('Cache-Control: no-store');
    echo vsPageWithHolidayLayer($html, 'home');
    exit;
}

$innerCss = <<<CSS
.vs-page{max-width:1200px;margin:0 auto;padding:24px 20px}
.crumb{color:var(--tx2);font-size:13px;margin-bottom:16px}
.crumb a{color:var(--acc);text-decoration:none}
.vs-page h1{margin:0 0 6px;font-size:26px;color:#E9E9F5}
.vs-page .sub{color:var(--tx2);margin:0 0 20px;font-size:14px}
.vs-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px}
.vs-card{background:var(--s1);border-radius:12px;padding:14px;display:flex;flex-direction:column;gap:6px;text-decoration:none;color:var(--tx);transition:transform .12s,box-shadow .12s;border:1px solid rgba(255,255,255,.04)}
.vs-card:hover{transform:translateY(-2px);box-shadow:0 8px 24px rgba(0,0,0,.3)}
.vs-card .title{font-size:14px;line-height:1.35;font-weight:500;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;color:#E9E9F5}
.vs-card .price{font-size:18px;font-weight:600;color:var(--acc);margin-top:4px}
.vs-card .meta{font-size:12px;color:#B8B9D2}
.vs-empty{background:var(--s1);border-radius:12px;padding:40px;text-align:center;color:#B8B9D2}
.vs-empty a{color:#A99FFF}
.vs-detail{background:var(--s1);border-radius:12px;padding:24px}
.vs-detail h1{margin:0 0 6px;font-size:26px}
.vs-detail .price{font-size:32px;font-weight:600;color:var(--acc);margin:16px 0}
.vs-detail .meta{color:var(--tx2);font-size:14px}
.vs-detail .desc{background:#2D2D4C;border-radius:10px;padding:18px;margin-top:16px;white-space:pre-line;color:#E9E9F5}
CSS;

/* --- Поиск --- */
if ($uri === '/search' || $uri === '/search/') {
    $q = trim((string)($_GET['q'] ?? ''));
    $city = trim((string)($_GET['city'] ?? ''));
    $params = [];
    $where = ["a.status='published'", "a.hidden=0"];
    if ($q !== '') { $where[] = "(a.title LIKE ? OR a.description LIKE ?)"; $params[] = "%$q%"; $params[] = "%$q%"; }
    if ($city !== '' && $city !== 'Вся Россия') {
        $where[] = "ci.name = ?"; $params[] = $city;
    }
    $sql = "SELECT a.id, a.title, a.price, a.created_at, a.category_id, ci.name AS city_name FROM `ads` a LEFT JOIN `cities` ci ON ci.id=a.city_id WHERE " . implode(' AND ', $where) . " ORDER BY a.published_at DESC LIMIT 50";
    try {
        $st = db()->prepare($sql);
        $st->execute($params);
        $list = $st->fetchAll();
    } catch (Throwable $e) { $list = []; }
    $total = count($list);

    ob_start();
    ?>
<div class="vs-page">
  <div class="crumb"><a href="/">Главная</a> / Поиск</div>
  <h1><?= $q !== '' ? 'Поиск: '.htmlspecialchars($q) : 'Все объявления' ?></h1>
  <p class="sub">Найдено объявлений: <b><?= $total ?></b><?= $city !== '' && $city !== 'Вся Россия' ? ' · '.htmlspecialchars($city) : '' ?></p>
  <?php if (!$list): ?>
    <div class="vs-empty">По вашему запросу ничего не найдено. <a href="/">На главную</a></div>
  <?php else: ?>
    <div class="vs-grid">
    <?php foreach ($list as $a):
        $mins = max(0, (int)round((time()-strtotime($a['created_at']))/60));
        $ago = $mins < 60 ? ($mins.' мин назад') : ($mins < 1440 ? (int)round($mins/60).' ч назад' : (int)round($mins/1440).' дн назад');
    ?>
      <a class="vs-card" href="/ad/<?= (int)$a['id'] ?>/">
        <div class="title"><?= htmlspecialchars($a['title']) ?></div>
        <div class="price"><?= $a['price'] > 0 ? number_format((int)$a['price'],0,',',' ').' ₽' : 'договорная' ?></div>
        <div class="meta"><?= htmlspecialchars($a['city_name']?:'Вся Россия') ?> · <?= $ago ?></div>
      </a>
    <?php endforeach; ?>
    </div>
  <?php endif; ?>
</div>
    <?php
    $body = ob_get_clean();
    vsPage(['anim_page'=>'search','title'=>'Поиск — ВикСейл','body'=>$body,'extra_css'=>$innerCss]);
    exit;
}

/* --- /pages/ --- */

/* WATCHER v2: help-article /help/<slug>/ */
if (preg_match('#^/help/([a-z0-9-]+)/?$#i', $uri, $__hm)) {
    $__slug = $__hm[1];
    $__f = __DIR__ . '/38_О компании, помощь, приложение/1_Файлы_для_сайта/content/help/help-' . $__slug . '.html';
    if (is_file($__f)) {
        $GLOBALS['VS_HELP_SLUG'] = $__slug;
        require __DIR__ . '/templates/help-article.php';
        exit;
    }
    // Не нашли — отдаём 404 через страницу помощи
    header('Location: /pages/help-center/', true, 302);
    exit;
}
/* Package 44: current public taxonomy and live category read projection. */
require_once __DIR__ . '/lib/VsCategoryPage.php';
if (vsCategoryRoute($uri)) exit;

/* WATCHER v1: footer aliases redirect */
$_aliasMap = [
    '/about/' => '/pages/about/',
    '/about' => '/pages/about/',
    '/about/press/' => '/pages/press/',
    '/about/press' => '/pages/press/',
    '/about/contacts/' => '/pages/contacts/',
    '/about/contacts' => '/pages/contacts/',
    '/pages/delivery/' => '/pages/prices/',
    '/pages/delivery' => '/pages/prices/',
    // ТЗ 2026-11-05: 404-01..23 → алиасы
    '/travel/' => '/',
    '/travel' => '/',
    '/category/' => '/',
    '/games/' => '/',
    '/games' => '/',
    '/pages/vikcoins/' => '/pages/prices/',
    '/pages/business-subscriptions/' => '/pages/prices/',
    '/about/values/' => '/pages/about/',
    '/about/partners/' => '/pages/partners/',
    '/safety/' => '/pages/safe-deal/',
    '/careers/' => '/pages/careers/',
    '/catalog/' => '/',
    '/business/' => '/',
    '/pages/vip-rules/' => '/pages/prices/',
    '/pages/support/' => '/pages/help-center/',
    '/pages/supporter/' => '/pages/help-center/',

    '/help' => '/pages/help-center/',
    '/help/' => '/pages/help-center/',
    '/support' => '/pages/help-center/',
    '/support/' => '/pages/help-center/',
    '/apps' => '/pages/apps/',
    '/apps/' => '/pages/apps/',
    '/blog' => '/pages/blog/',
    '/blog/' => '/pages/blog/',
    '/rules' => '/pages/legal/',
    '/rules/' => '/pages/legal/',
];
if (isset($_aliasMap[$uri])) {
    $__qs = $_SERVER['QUERY_STRING'] ?? '';
    $__tgt = $_aliasMap[$uri] . ($__qs !== '' ? '?' . $__qs : '');
    header('Location: ' . $__tgt, true, 302);
    exit;
}
if (strpos($uri, '/pages/') === 0) {
    $pageSlug = trim(explode('/', trim($uri, '/'))[1] ?? '');
    $safeSlug = preg_replace('/[^a-z0-9_-]/i', '', $pageSlug);
    $map = [
        'about' => 'about',
        'careers' => 'careers',
        'help-center' => 'help',
        'faq' => 'help',
        'contacts' => 'contacts',
        'safe-deal' => 'safety',
        'scam-alert' => 'safety',
        'company-news' => 'press',
        'press' => 'press',
        'partners' => 'partners',
        'values' => 'values',
        'apps' => 'apps',
    ];
    $pageName = $map[$safeSlug] ?? $safeSlug;
    
    $libPath = __DIR__ . '/38_О компании, помощь, приложение/1_Файлы_для_сайта/lib/VsSite38.php';
    $ctrlPath = __DIR__ . '/38_О компании, помощь, приложение/1_Файлы_для_сайта/templates/site38-page.php';
    
    if (is_file($libPath) && is_file($ctrlPath)) {
        require_once $libPath;
        require_once $ctrlPath;
        
        if (function_exists('vs38Page')) {
            $p = vs38Page($pageName);
            if ($p && isset($p['status']) && $p['status'] === 200) {
                $body = $p['body'];
                // Извлекаем title из head
                $title = 'ВикСейл';
                if (preg_match('/<title>(.*?)<\/title>/is', $p['head'], $m)) {
                    $title = trim($m[1]);
                }
                vsPage(['title' => $title, 'body' => $body]);
                exit;
            }
        }
    }
    


    /* WATCHER v1: blog index (packet 39) */
    if ($safeSlug === 'blog') {
        require __DIR__ . '/templates/blog-index.php';
        exit;
    }
    /* WATCHER v1: docs fallback (packet 69) */
    if ($safeSlug !== '') {
        $__docFile = __DIR__ . '/content/docs/' . $safeSlug . '.html';
        if ($safeSlug === 'legal' || $safeSlug === 'rules') {
            require __DIR__ . '/templates/docs-all.php';
            exit;
        }
        if (is_file($__docFile)) {
            $GLOBALS['VS_DOC_SLUG'] = $safeSlug;
            require __DIR__ . '/templates/doc-page.php';
            exit;
        }
    }
    // Fallback
    

http_response_code(404);
    vsPage(['title'=>'Страница не найдена','body'=>'<div class="vs-page"><h1>Страница не найдена</h1><p><a href="/" style="color:#A99FFF">На главную</a></p></div>']);
    exit;
}

/* --- Категория --- */
$catSlug = null;
if (preg_match('#^/category/([a-z0-9_-]+)/?$#', $uri, $mm)) {
    $catSlug = $mm[1];
} elseif (strpos($uri, '/category.html') === 0 || strpos($uri, '/category.php') === 0) {
    $catSlug = $_GET['c'] ?? $_GET['slug'] ?? $_GET['category'] ?? 'all';
}
if ($catSlug || strpos($uri, '/category.html') === 0) {
    if (!$catSlug) { $catSlug = 'all'; }
    if (isset($_GET['theme'])) {
        setcookie('vs_theme', $_GET['theme'], time() + 86400 * 30, '/');
        $_COOKIE['vs_theme'] = $_GET['theme'];
    }
    try {
        if ($catSlug === 'all') {
            $c = ['id' => 0, 'name' => 'Все объявления', 'slug' => 'all'];
        $isAll = true;
        } else {
            $st = db()->prepare("SELECT id, name, slug FROM `categories` WHERE slug=? AND active=1 LIMIT 1");
            $st->execute([$catSlug]);
            $c = $st->fetch();
        }
        if (!$c) { http_response_code(404); vsPage(['title'=>'Категория не найдена','body'=>'<div class="vs-page"><h1>Категория не найдена</h1><p><a href="/" style="color:#A99FFF">На главную</a></p></div>','extra_css'=>$innerCss]); exit; }

        $activeFilters = $_GET['filter'] ?? [];
        $dictsForCategory = [];
        $itemsForCategory = [];
        $dictTitles = [];
        if ($c['slug'] === 'transport') { $dictsForCategory = ['body_types', 'colors']; }
        elseif ($c['slug'] === 'nedvizhimost') { $dictsForCategory = ['districts', 'complexes']; }

        if ($dictsForCategory) {
            $inQuery = implode(',', array_fill(0, count($dictsForCategory), '?'));
            $stDict = db()->prepare("SELECT name, title FROM `vs_dict` WHERE name IN ($inQuery)");
            $stDict->execute($dictsForCategory);
            $dictTitles = $stDict->fetchAll(PDO::FETCH_KEY_PAIR);
            $stItems = db()->prepare("SELECT d.name as dict_name, i.code, i.n FROM `vs_dict_item` i JOIN `vs_dict` d ON d.id = i.dict_id WHERE d.name IN ($inQuery) AND i.hidden=0 ORDER BY i.sort");
            $stItems->execute($dictsForCategory);
            $allItems = $stItems->fetchAll();
            foreach ($allItems as $item) { $itemsForCategory[$item['dict_name']][] = $item; }
        }

        $sortOptions = ['date_desc' => 'Сначала новые', 'date_asc' => 'Сначала старые', 'price_asc' => 'Цена: по возрастанию', 'price_desc' => 'Цена: по убыванию'];
        $currentSort = $_GET['sort'] ?? 'date_desc';
        if (!isset($sortOptions[$currentSort])) $currentSort = 'date_desc';
        $orderSql = match($currentSort) {
            'price_asc' => 'a.price ASC, a.id DESC',
            'price_desc' => 'a.price DESC, a.id DESC',
            'date_asc' => 'a.created_at ASC, a.id ASC',
            default => 'a.created_at DESC, a.id DESC',
        };

        $perPage = 12;
        $page = max(1, (int)($_GET['page'] ?? 1));
        $offset = ($page - 1) * $perPage;

        $whereSql = "a.status='published' AND a.hidden=0";
        $params = [];
        if ($c['id'] > 0) {
            $whereSql .= " AND a.category_id=?";
            $params[] = (int)$c['id'];
        }
        foreach ($activeFilters as $dictName => $codes) {
            if (!empty($codes) && is_array($codes)) {
                $inCodes = implode(',', array_fill(0, count($codes), '?'));
                $whereSql .= " AND EXISTS (SELECT 1 FROM `vs_listing_dict` ld WHERE ld.listing_id = a.id AND ld.dict = ? AND ld.code IN ($inCodes))";
                $params[] = $dictName;
                foreach ($codes as $code) $params[] = $code;
            }
        }

        $stCount = db()->prepare("SELECT COUNT(*) FROM `ads` a WHERE $whereSql");
        $stCount->execute($params);
        $total = (int)$stCount->fetchColumn();
        $totalPages = max(1, (int)ceil($total / $perPage));
        if ($page > $totalPages) { $page = $totalPages; $offset = ($page - 1) * $perPage; }

        $sql = "SELECT a.id, a.title, a.price, a.created_at, a.category_id, ci.name AS city_name FROM `ads` a LEFT JOIN `cities` ci ON ci.id=a.city_id WHERE $whereSql ORDER BY $orderSql LIMIT $perPage OFFSET $offset";
        $stAds = db()->prepare($sql);
        $stAds->execute($params);
        $list = $stAds->fetchAll();

        $qs = $_GET; unset($qs['page']);
        $baseQ = http_build_query($qs);
        $baseUrl = '/category/' . urlencode($c['slug']) . '/';
        $pageUrl = fn($n) => $baseUrl . '?' . ($baseQ ? $baseQ . '&' : '') . 'page=' . $n;

        ob_start();
        ?>
<div class="vs-page">
  <div class="crumb"><a href="/">Главная</a> / <?= htmlspecialchars($c['name']) ?></div>
  <h1><?= htmlspecialchars($c['name']) ?></h1>
  <p class="sub">Найдено объявлений: <b><?= $total ?></b> (страница <?= $page ?> из <?= $totalPages ?>)</p>

  <?php if ($itemsForCategory): ?>
  <form method="get" style="margin-bottom:16px;background:var(--s1);padding:20px;border-radius:12px;">
    <input type="hidden" name="sort" value="<?= htmlspecialchars($currentSort) ?>">
    <div style="display:flex;gap:24px;flex-wrap:wrap;">
      <?php foreach ($itemsForCategory as $dictName => $items): ?>
        <div style="min-width:200px;max-height:220px;overflow:auto;">
          <div style="font-weight:600;margin-bottom:10px;color:var(--tx2);"><?= htmlspecialchars($dictTitles[$dictName] ?? $dictName) ?></div>
          <?php foreach ($items as $it): ?>
            <label style="display:block;margin-bottom:6px;cursor:pointer;font-size:14px;color:var(--tx);">
              <input type="checkbox" name="filter[<?= htmlspecialchars($dictName) ?>][]" value="<?= htmlspecialchars($it['code']) ?>" <?= in_array($it['code'], $activeFilters[$dictName] ?? []) ? 'checked' : '' ?>>
              <?= htmlspecialchars($it['n']) ?>
            </label>
          <?php endforeach; ?>
        </div>
      <?php endforeach; ?>
    </div>
    <div style="margin-top:16px;">
      <button type="submit" style="padding:10px 20px;background:#6C5CBC;color:#fff;border:0;border-radius:8px;cursor:pointer;font-weight:600;">Применить фильтры</button>
      <a href="?" style="margin-left:16px;color:var(--acc);text-decoration:none;font-size:14px;">Сбросить</a>
    </div>
  </form>
  <?php endif; ?>

  <form method="get" style="margin-bottom:16px;display:flex;gap:12px;align-items:center;">
    <?php foreach ($activeFilters as $dn => $codes): foreach ((array)$codes as $code): ?>
      <input type="hidden" name="filter[<?= htmlspecialchars($dn) ?>][]" value="<?= htmlspecialchars($code) ?>">
    <?php endforeach; endforeach; ?>
    <label style="color:var(--tx2);font-size:14px;">Сортировка:</label>
    <select name="sort" onchange="this.form.submit()" style="padding:8px 12px;background:var(--s0);color:var(--tx);border:1px solid var(--line, rgba(255,255,255,.1));border-radius:8px;">
      <?php foreach ($sortOptions as $k => $label): ?>
        <option value="<?= htmlspecialchars($k) ?>" <?= $k === $currentSort ? 'selected' : '' ?>><?= htmlspecialchars($label) ?></option>
      <?php endforeach; ?>
    </select>
  </form>

  <?php if (!$list): ?>
    <div class="vs-empty">Объявлений по выбранным фильтрам не найдено.</div>
  <?php else: ?>
    <div class="vs-grid">
    <?php foreach ($list as $a): 
        $mins = max(0, (int)round((time()-strtotime($a['created_at']))/60));
        $ago = $mins < 60 ? ($mins.' мин назад') : ($mins < 1440 ? (int)round($mins/60).' ч назад' : (int)round($mins/1440).' дн назад');
    ?>
      <a class="vs-card" href="/ad/<?= (int)$a['id'] ?>/">
        <div class="title"><?= htmlspecialchars($a['title']) ?></div>
        <div class="price"><?= $a['price'] > 0 ? number_format((int)$a['price'],0,',',' ').' ₽' : 'договорная' ?></div>
        <div class="meta"><?= htmlspecialchars($a['city_name']?:'Вся Россия') ?> · <?= $ago ?></div>
      </a>
    <?php endforeach; ?>
    </div>
  <?php endif; ?>

  <?php if ($totalPages > 1): ?>
  <nav style="margin-top:24px;display:flex;gap:8px;flex-wrap:wrap;">
    <?php if ($page > 1): ?>
      <a href="<?= htmlspecialchars($pageUrl(1)) ?>" style="padding:8px 12px;background:var(--s1);color:var(--tx);border-radius:8px;text-decoration:none;">«</a>
      <a href="<?= htmlspecialchars($pageUrl($page-1)) ?>" style="padding:8px 12px;background:var(--s1);color:var(--tx);border-radius:8px;text-decoration:none;">Назад</a>
    <?php endif; ?>
    <?php for ($i = max(1, $page-2); $i <= min($totalPages, $page+2); $i++): ?>
      <a href="<?= htmlspecialchars($pageUrl($i)) ?>" style="padding:8px 12px;border-radius:8px;text-decoration:none;<?= $i === $page ? 'background:#6C5CBC;color:#fff;' : 'background:var(--s1);color:var(--tx);' ?>"><?= $i ?></a>
    <?php endfor; ?>
    <?php if ($page < $totalPages): ?>
      <a href="<?= htmlspecialchars($pageUrl($page+1)) ?>" style="padding:8px 12px;background:var(--s1);color:var(--tx);border-radius:8px;text-decoration:none;">Вперёд</a>
      <a href="<?= htmlspecialchars($pageUrl($totalPages)) ?>" style="padding:8px 12px;background:var(--s1);color:var(--tx);border-radius:8px;text-decoration:none;">»</a>
    <?php endif; ?>
  </nav>
  <?php endif; ?>
</div>
        <?php
        $body = ob_get_clean();
        vsPage(['anim_page'=>'search','title'=>$c['name'].' — ВикСейл','body'=>$body,'extra_css'=>$innerCss]);
        exit;
    } catch (Throwable $e) {
        http_response_code(500); echo "Ошибка: ".htmlspecialchars(substr($e->getMessage(),0,200)); exit;
    }
}

/* --- Объявление --- */
if (preg_match('#^/ad/(\d+)/?$#', $uri, $mm)) {
    $id = (int)$mm[1];
    try {
        $st = db()->prepare("SELECT a.*, ci.name AS city_name, cat.name AS cat_name, cat.slug AS cat_slug FROM `ads` a LEFT JOIN `cities` ci ON ci.id=a.city_id LEFT JOIN `categories` cat ON cat.id=a.category_id WHERE a.id=? AND a.status='published' AND a.hidden=0 LIMIT 1");
        $st->execute([$id]);
        $a = $st->fetch();
        if (!$a) { http_response_code(404); vsPage(['title'=>'Объявление не найдено','body'=>'<div class="vs-page"><h1>Объявление не найдено</h1><p><a href="/" style="color:#A99FFF">На главную</a></p></div>','extra_css'=>$innerCss]); exit; }

        ob_start();
        ?>
<div class="vs-page">
  <div class="crumb"><a href="/">Главная</a> / <a href="/category/<?= htmlspecialchars($a['cat_slug']?:'') ?>/"><?= htmlspecialchars($a['cat_name']?:'Категория') ?></a></div>
  <div class="vs-detail">
    <h1><?= htmlspecialchars($a['title']) ?></h1>
    <div class="meta"><?= htmlspecialchars($a['city_name']?:'Вся Россия') ?> · Опубликовано <?= date('d.m.Y H:i', strtotime($a['published_at'])) ?></div>
    <div class="price"><?= $a['price'] > 0 ? number_format((int)$a['price'],0,',',' ').' ₽' : 'договорная' ?></div>
    <div class="desc"><?= htmlspecialchars($a['description'] ?: 'Описание не указано.') ?></div>
  </div>
</div>
        <?php
        $body = ob_get_clean();
        vsPage(['anim_page'=>'ad','title'=>$a['title'].' — ВикСейл','body'=>$body,'extra_css'=>$innerCss]);
        exit;
    } catch (Throwable $e) {
        http_response_code(500);
        header('Content-Type: text/html; charset=utf-8');
        error_log('VikSale public ad view failed');
        echo '<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Объявление временно недоступно — ВикСейл</title></head><body><main><h1>Не удалось открыть объявление</h1><p>Попробуйте обновить страницу немного позже.</p><p><a href="/">На главную</a></p></main></body></html>';
        exit;
    }
}



/* --- Форма подачи объявления --- */
/* --- Каталог авто --- */
if (strpos($uri, '/catalog/auto') === 0) {
    $tpl = __DIR__ . '/templates/catalog-auto.php';
    if (is_file($tpl)) {
        // Передаём сегменты из URI: /catalog/auto/<brand>/<model>/<gen>/
        $parts = array_values(array_filter(explode('/', trim(substr($uri, strlen('/catalog/auto')), '/'))));
        if (isset($parts[0])) $_GET['brand'] = $parts[0];
        if (isset($parts[1])) $_GET['model'] = $parts[1];
        if (isset($parts[2])) $_GET['gen'] = $parts[2];
        require $tpl;
        exit;
    }
}
/* --- Подача объявления --- */
if (strpos($uri, '/pages/') === 0) {
    $pageSlug = trim(explode('/', trim($uri, '/'))[1] ?? '');
    $safeSlug = preg_replace('/[^a-z0-9_-]/i', '', $pageSlug);
    $baseDir = $root . '/38_О компании, помощь, приложение/1_Файлы_для_сайта';
    $candidates = [
        $baseDir . '/partials/' . $safeSlug . '.html',
        $baseDir . '/partials/' . $safeSlug . '.php',
        $baseDir . '/pages/' . $safeSlug . '.html',
        $baseDir . '/pages/' . $safeSlug . '.php',
    ];
    $found = null;
    foreach ($candidates as $f) {
        if (is_file($f)) { $found = $f; break; }
    }
    if ($found) {
        ob_start();
        if (substr($found, -4) === '.php') { include $found; }
        else { readfile($found); }
        $body = ob_get_clean();
        vsPage(['title'=>ucfirst($safeSlug).' — ВикСейл','body'=>$body,'extra_css'=>$innerCss]); exit;
    }
    http_response_code(404);
    vsPage(['title'=>'Страница не найдена','body'=>'<div class="vs-page"><h1>Страница не найдена</h1><p><a href="/" style="color:#A99FFF">На главную</a></p></div>','extra_css'=>$innerCss]); exit;
}


/* --- /category/ --- */
$catSlug = null;
if (preg_match('#^/category/([a-z0-9_-]+)/?$#', $uri, $mm)) {
    $catSlug = $mm[1];
} elseif (strpos($uri, '/category.html') === 0 || strpos($uri, '/category.php') === 0) {
    $catSlug = $_GET['c'] ?? $_GET['slug'] ?? $_GET['category'] ?? 'all';
}
if ($catSlug || strpos($uri, '/category.html') === 0) {
    if (!$catSlug) { $catSlug = 'all'; }
    if (isset($_GET['theme'])) {
        setcookie('vs_theme', $_GET['theme'], time() + 86400 * 30, '/');
        $_COOKIE['vs_theme'] = $_GET['theme'];
    }
    try {
        $st = db()->prepare("SELECT id, name, slug FROM `categories` WHERE slug=? AND active=1 LIMIT 1");
        $st->execute([$catSlug]);
        $cat = $st->fetch();
        if (!$cat) { http_response_code(404); vsPage(['title'=>'Категория не найдена','body'=>'<div class="vs-page"><h1>Категория не найдена</h1><p><a href="/" style="color:#A99FFF">На главную</a></p></div>']); exit; }
        
        $activeFilters = $_GET['filter'] ?? [];
$dictsForCategory = [];
$itemsForCategory = [];
$dictTitles = [];

if ($cat['slug'] === 'transport') {
    $dictsForCategory = ['body_types', 'colors'];
} elseif ($cat['slug'] === 'nedvizhimost') {
    $dictsForCategory = ['districts', 'complexes'];
}

if ($dictsForCategory) {
    $inQuery = implode(',', array_fill(0, count($dictsForCategory), '?'));
    $stDict = db()->prepare("SELECT name, title FROM `vs_dict` WHERE name IN ($inQuery)");
    $stDict->execute($dictsForCategory);
    $dictTitles = $stDict->fetchAll(PDO::FETCH_KEY_PAIR);

    $stItems = db()->prepare("SELECT d.name as dict_name, i.code, i.n FROM `vs_dict_item` i JOIN `vs_dict` d ON d.id = i.dict_id WHERE d.name IN ($inQuery) AND i.hidden=0 ORDER BY i.sort");
    $stItems->execute($dictsForCategory);
    $allItems = $stItems->fetchAll();
    
    foreach ($allItems as $item) {
        $itemsForCategory[$item['dict_name']][] = $item;
    }
}

$sql = "SELECT a.*, ci.name AS city_name FROM `ads` a LEFT JOIN `cities` ci ON ci.id=a.city_id WHERE a.category_id=? AND a.status='published' AND a.hidden=0";
$params = [$cat['id']];

foreach ($activeFilters as $dictName => $codes) {
    if (!empty($codes) && is_array($codes)) {
        $inCodes = implode(',', array_fill(0, count($codes), '?'));
        $sql .= " AND EXISTS (SELECT 1 FROM `vs_listing_dict` ld WHERE ld.listing_id = a.id AND ld.dict = ? AND ld.code IN ($inCodes))";
        $params[] = $dictName;
        foreach ($codes as $c) $params[] = $c;
    }
}
$sql .= " ORDER BY a.created_at DESC LIMIT 50";
$ads = db()->prepare($sql);
$ads->execute($params);
        $adsList = $ads->fetchAll();

        ob_start();
        ?>
<div class="vs-page">
  <div class="crumb"><a href="/">Главная</a> / <?= htmlspecialchars($cat['name']) ?></div>
  <h1><?= htmlspecialchars($cat['name']) ?></h1>
  <p class="sub">Найдено объявлений: <?= count($adsList) ?></p>
<?php if ($itemsForCategory): ?>
<form method="get" style="margin-bottom:24px;background:var(--s1);padding:20px;border-radius:12px;">
  <div style="display:flex;gap:24px;flex-wrap:wrap;">
    <?php foreach ($itemsForCategory as $dictName => $items): ?>
      <div style="min-width:200px;">
        <div style="font-weight:600;margin-bottom:10px;color:var(--tx2);"><?= htmlspecialchars($dictTitles[$dictName] ?? $dictName) ?></div>
        <?php foreach ($items as $it): ?>
          <label style="display:block;margin-bottom:6px;cursor:pointer;font-size:14px;color:var(--tx);">
            <input type="checkbox" name="filter[<?= htmlspecialchars($dictName) ?>][]" value="<?= htmlspecialchars($it['code']) ?>"
              <?= in_array($it['code'], $activeFilters[$dictName] ?? []) ? 'checked' : '' ?>>
            <?= htmlspecialchars($it['n']) ?>
          </label>
        <?php endforeach; ?>
      </div>
    <?php endforeach; ?>
  </div>
  <div style="margin-top:16px;">
    <button type="submit" style="padding:10px 20px;background:#6C5CBC;color:#fff;border:0;border-radius:8px;cursor:pointer;font-weight:600;">Применить фильтры</button>
    <a href="?" style="margin-left:16px;color:var(--acc);text-decoration:none;font-size:14px;">Сбросить</a>
  </div>
</form>
<?php endif; ?>
  <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px">
    <?php foreach ($adsList as $a): ?>
      <a href="/ad/<?= (int)$a['id'] ?>/" style="background:var(--s1);border-radius:14px;padding:20px;text-decoration:none;display:block;color:var(--tx);transition:.2s">
        <div style="font-weight:600;font-size:16px;margin-bottom:8px"><?= htmlspecialchars($a['title']) ?></div>
        <div style="color:var(--acc);font-size:18px;font-weight:700;margin-bottom:8px"><?= number_format((float)$a['price'], 0, '', ' ') ?> ₽</div>
        <div style="color:var(--mute, #8A8CA6);font-size:13px"><?= htmlspecialchars($a['city_name'] ?: 'Вся Россия') ?> · <?= date('d.m H:i', strtotime($a['created_at'] ?? $a['published_at'] ?? 'now')) ?></div>
      </a>
    <?php endforeach; ?>
    <?php if (!$adsList): ?>
      <div class="vs-empty">В этой категории пока нет объявлений.</div>
    <?php endif; ?>
  </div>
</div>
        <?php
        $body = ob_get_clean();
        vsPage(['anim_page'=>'search','title'=>$cat['name'].' — ВикСейл','body'=>$body,'extra_css'=>$innerCss ?? '']);
        exit;
    } catch (Throwable $e) { http_response_code(500); echo 'Ошибка: ' . $e->getMessage(); exit; }
}


/* --- /login --- */
if ($uri === '/login' || $uri === '/login/') {
    if (currentUserId()) { header('Location: /account/', true, 303); exit; }
    $err = '';
    if (($_SERVER['REQUEST_METHOD'] ?? '') === 'POST') {
        if (!csrfCheck((string)($_POST['csrf'] ?? ''))) {
            $err = 'CSRF-токен недействителен. Обновите страницу.';
        } else {
            $email = trim((string)($_POST['email'] ?? ''));
            $pass  = (string)($_POST['password'] ?? '');
            if ($email === '' || $pass === '') { $err = 'Заполните email и пароль.'; }
            else {
                try {
                    $st = db()->prepare("SELECT id, name, password_hash, status FROM `users` WHERE email = ? LIMIT 1");
                    $st->execute([$email]);
                    $u = $st->fetch();
                    if (!$u) { $err = 'Неверный email или пароль.'; }
                    elseif (($u['status'] ?? 'active') !== 'active') { $err = 'Аккаунт заблокирован.'; }
                    elseif (!password_verify($pass, (string)$u['password_hash'])) { $err = 'Неверный email или пароль.'; }
                    else {
                        $_SESSION['uid'] = (int)$u['id'];
                        $_SESSION['uname'] = $u['name'];
                        session_regenerate_id(true);
                        $back = vslSafeBack((string)($_POST['back'] ?? $_GET['back'] ?? '/account/'));
                        header('Location: ' . $back, true, 303);
                        exit;
                    }
                } catch (Throwable $e) { $err = 'Ошибка сервера: ' . substr($e->getMessage(), 0, 120); }
            }
        }
    }
    $back = vslSafeBack((string)($_GET['back'] ?? '/account/'));
    ob_start();
    include __DIR__ . '/templates/login-page.php';
    $body = ob_get_clean();
    vsPage(['title'=>'Вход — ВикСейл','body'=>$body,'extra_css'=>$innerCss]);
    exit;
}

/* --- /register --- */
if ($uri === '/register' || $uri === '/register/') {
    if (currentUserId()) { header('Location: /account/', true, 303); exit; }
    $err = '';
    if (($_SERVER['REQUEST_METHOD'] ?? '') === 'POST') {
        if (!csrfCheck((string)($_POST['csrf'] ?? ''))) {
            $err = 'CSRF-токен недействителен.';
        } else {
            $name  = trim((string)($_POST['name'] ?? ''));
            $email = trim((string)($_POST['email'] ?? ''));
            $pass  = (string)($_POST['password'] ?? '');
            $agree = !empty($_POST['agree']);
            if ($name === '' || mb_strlen($name) < 2) $err = 'Укажите имя (от 2 символов).';
            elseif (!filter_var($email, FILTER_VALIDATE_EMAIL)) $err = 'Некорректный email.';
            elseif (mb_strlen($pass) < 6) $err = 'Пароль — минимум 6 символов.';
            elseif (!$agree) $err = 'Нужно согласие на обработку персональных данных.';
            if ($err === '') {
                try {
                    $st = db()->prepare("SELECT id FROM `users` WHERE email = ? LIMIT 1");
                    $st->execute([$email]);
                    if ($st->fetch()) { $err = 'Email уже зарегистрирован.'; }
                    else {
                        $pubId = random_int(10000000, 99999999);
                        $ins = db()->prepare("INSERT INTO `users` (public_id, name, email, password_hash, status, created_at, updated_at) VALUES (?,?,?,?, 'active', NOW(), NOW())");
                        $ins->execute([$pubId, $name, $email, password_hash($pass, PASSWORD_BCRYPT)]);
                        $_SESSION['uid'] = (int)db()->lastInsertId();
                        $_SESSION['uname'] = $name;
                        session_regenerate_id(true);
                        header('Location: /account/', true, 303);
                        exit;
                    }
                } catch (Throwable $e) { $err = 'Ошибка: ' . substr($e->getMessage(), 0, 120); }
            }
        }
    }
    ob_start();
    ?>
<div class="vs-page">
  <div class="crumb"><a href="/">Главная</a> / Регистрация</div>
  <h1>Регистрация</h1>
  <p class="sub">Создайте аккаунт, чтобы размещать объявления бесплатно.</p>
  <?php if ($err): ?>
    <div style="background:#3D2734;border:1px solid #E08A82;border-radius:10px;padding:12px 16px;margin-bottom:16px;color:#F2A7A0"><?= htmlspecialchars($err) ?></div>
  <?php endif; ?>
  <form method="post" action="/register" style="background:var(--s1);border-radius:14px;padding:24px;max-width:480px">
    <input type="hidden" name="csrf" value="<?= htmlspecialchars(csrfToken()) ?>">
    <label style="display:block;margin-bottom:6px;color:var(--tx2);font-size:13px">Имя</label>
    <input type="text" name="name" required minlength="2" value="<?= htmlspecialchars($_POST['name'] ?? '') ?>" style="width:100%;padding:12px 14px;background:var(--s0);color:var(--tx);border:1px solid var(--line, rgba(255,255,255,.1));border-radius:10px;font-size:15px;margin-bottom:16px;box-sizing:border-box">
    <label style="display:block;margin-bottom:6px;color:var(--tx2);font-size:13px">Email</label>
    <input type="email" name="email" required value="<?= htmlspecialchars($_POST['email'] ?? '') ?>" style="width:100%;padding:12px 14px;background:var(--s0);color:var(--tx);border:1px solid var(--line, rgba(255,255,255,.1));border-radius:10px;font-size:15px;margin-bottom:16px;box-sizing:border-box">
    <label style="display:block;margin-bottom:6px;color:var(--tx2);font-size:13px">Пароль (от 6 символов)</label>
    <input type="password" name="password" required minlength="6" style="width:100%;padding:12px 14px;background:var(--s0);color:var(--tx);border:1px solid var(--line, rgba(255,255,255,.1));border-radius:10px;font-size:15px;margin-bottom:16px;box-sizing:border-box">
    <label style="display:flex;gap:8px;align-items:flex-start;color:var(--tx2);font-size:13px;margin-bottom:20px">
      <input type="checkbox" name="agree" required style="margin-top:3px">
      <span>Согласен на обработку персональных данных</span>
    </label>
    <button type="submit" style="background:linear-gradient(135deg,#6C5CBC 0%,#5D4DB2 100%);color:#fff;border:0;padding:13px 28px;border-radius:10px;font-size:15px;font-weight:600;cursor:pointer;width:100%">Зарегистрироваться</button>
  </form>
  <p style="color:var(--tx2);font-size:14px;margin-top:16px">Уже есть аккаунт? <a href="/login" style="color:#A99FFF">Войти</a></p>
</div>
    <?php
    $body = ob_get_clean();
    vsPage(['title'=>'Регистрация — ВикСейл','body'=>$body,'extra_css'=>$innerCss]);
    exit;
}

/* --- /logout --- */
if ($uri === '/logout' || $uri === '/logout/') {
    header('Cache-Control: no-store');
    if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'POST') {
        http_response_code(405);
        header('Allow: POST');
        header('Content-Type: text/plain; charset=utf-8');
        echo 'Выход выполняется кнопкой в меню профиля.';
        exit;
    }
    $logoutCsrf = $_POST['csrf'] ?? '';
    if (!is_string($logoutCsrf) || !csrfCheck($logoutCsrf)) {
        http_response_code(403);
        header('Content-Type: text/plain; charset=utf-8');
        echo 'Обновите страницу и повторите выход.';
        exit;
    }
    $_SESSION = [];
    if (ini_get('session.use_cookies')) {
        $p = session_get_cookie_params();
        setcookie(session_name(), '', time() - 3600, $p['path'], $p['domain'], $p['secure'], $p['httponly']);
    }
    @session_destroy();
    header('Location: /', true, 303);
    exit;
}


/* --- LK templates --- */
$lkRoutes = [
    '/account/receipts/'     => 'account-receipts',
    '/account/orders/'       => 'account-orders',
    '/account/favorites/'    => 'account-favorites',
    '/account/messages/'     => 'account-messages',
    '/account/notifications/' => 'account-notifications',
    '/account/profile/'      => 'account-profile',
    '/account/owner/'        => 'account-owner',
    '/account/addresses/'    => 'account-addresses',
    '/account/overview/'     => 'account-overview',
    '/account/portfolio/'    => 'account-portfolio',
    '/account/offers/'       => 'account-offers',
    '/account/mailings/'     => 'account-mailings',
    '/account/viksale-id/'   => 'account-viksale-id',
    '/account/delivery/'     => 'account-delivery',
    '/account/promotion/'    => 'account-promotion',
    '/account/purchases/'    => 'account-purchases',
    '/account/referral/'     => 'account-referral',
    '/account/reviews/'      => 'account-reviews',
    '/account/settings/'     => 'account-settings',
    '/account/verification/' => 'account-verification',
    '/account/wallet/'       => 'account-wallet',
    '/account/vikcoins/'     => 'account-vikcoins',
    '/account/security/'     => 'account-security',
    '/account/stats/'        => 'account-stats',
    '/account/pro/'          => 'account-pro',
    '/account/biz/'          => 'account-biz',
    '/account/travel/'       => 'account-travel',
    '/account/ads/'          => 'account-ads',
    '/account/gifts/'        => 'account-gifts',
    '/account/social/'       => 'account-social',
    '/account/settings/consents/' => 'account-consents',
];
$uriNorm = rtrim($uri, '/') . '/';
if (isset($lkRoutes[$uriNorm])) {
    if (!currentUserId()) { header('Location: /login?back=' . urlencode($uriNorm), true, 303); exit; }
    $tplName = $lkRoutes[$uriNorm];
    $tpl = __DIR__ . '/templates/' . $tplName . '.php';
    if (is_file($tpl)) {
        ob_start();
        include $tpl;
        $inner = ob_get_clean();
        $titles = [
        'account-ads' => 'Мои объявления',
        'account-gifts' => 'Мои подарки',
        'account-social' => 'Соцсети',
        'account-consents' => 'Мои согласия',
        'account-delivery' => 'Доставка',
        'account-promotion' => 'Продвижение',
        'account-purchases' => 'Покупки',
        'account-referral' => 'Пригласить друга',
        'account-reviews' => 'Отзывы',
        'account-settings' => 'Настройки',
        'account-verification' => 'Верификация',
        'account-wallet' => 'Кошелёк',
        'account-receipts' => 'Чеки',
        'account-orders' => 'Заказы и сделки',
        'account-favorites' => 'Избранное',
        'account-messages' => 'Сообщения',
        'account-notifications' => 'Уведомления',
        'account-profile' => 'Профиль',
        'account-owner' => 'Значки и проверки',
        'account-addresses' => 'Адреса',
        'account-overview' => 'Обзор',
        'account-portfolio' => 'Портфолио',
        'account-offers' => 'Спецпредложения',
        'account-mailings' => 'Рассылки',
        'account-viksale-id' => 'ВикСейл ID',
        'account-vikcoins' => 'ВикКойны',
        'account-security' => 'Безопасность',
        'account-stats' => 'Статистика',
        'account-pro' => 'Профи-профиль',
        'account-biz' => 'Бизнес-кабинет',
        'account-travel' => 'Путешествия',
    ];
        $title = isset($titles[$tplName]) ? $titles[$tplName] : $tplName;
        vsPage(['anim_page' => $tplName === 'account-messages' ? 'chat' : 'lk', 'title' => $title . ' — ВикСейл', 'body' => '<main class="lk-main">' . $inner . '</main>', 'body_class' => 'lk-main-page']);
        exit;
    }
}
if ($uriNorm === '/messages/') {
    if (!currentUserId()) { header('Location: /login?back=/messages/', true, 303); exit; }
    $tpl = __DIR__ . '/templates/account-messages.php';
    if (is_file($tpl)) {
        ob_start();
        include $tpl;
        $inner = ob_get_clean();
        vsPage(['anim_page' => 'chat', 'title' => 'Сообщения — ВикСейл', 'body' => '<main class="lk-main">' . $inner . '</main>', 'body_class' => 'lk-main-page']);
        exit;
    }
}

/* --- /account/ — ЛК --- */
if ($uri === '/account' || $uri === '/account/') {
    $uid = currentUserId();
    if (!$uid) { header('Location: /login?back=/account/', true, 303); exit; }
    try {
        $me = db()->prepare("SELECT id, name, email, public_id, created_at FROM `users` WHERE id = ? LIMIT 1");
        $me->execute([$uid]);
        $user = $me->fetch();
        $myAds = db()->prepare("SELECT id, title, price, status, created_at, category_id FROM `ads` WHERE user_id = ? AND status='published' AND hidden=0 ORDER BY created_at DESC LIMIT 20");
        $myAds->execute([$uid]);
        $ads = $myAds->fetchAll();
        $myDrafts = db()->prepare("SELECT id, data, created_at, updated_at FROM `vs_addad_drafts` WHERE user_id = ? AND kind='draft' AND listing_id IS NULL ORDER BY updated_at DESC, id DESC LIMIT 20");
        $myDrafts->execute([$uid]);
        $drafts = [];
        foreach ($myDrafts->fetchAll(PDO::FETCH_ASSOC) as $row) {
            if (!is_string($row['data'] ?? null) || strlen($row['data']) > 60000) continue;
            $data = json_decode($row['data'], true);
            if (!is_array($data)) continue;
            $title = trim((string)($data['title'] ?? ''));
            $price = preg_replace('/\D/', '', (string)($data['price'] ?? ''));
            $drafts[] = [
                'id' => (int)$row['id'],
                'title' => $title !== '' ? mb_substr($title, 0, 80) : 'Черновик без названия',
                'price' => is_string($price) && $price !== '' ? (int)$price : 0,
                'category_id' => (int)($data['category_id'] ?? 0),
                'updated_at' => (string)$row['updated_at'],
            ];
        }
        $cats = db()->query("SELECT id, name FROM `categories`")->fetchAll();
        $catMap = []; foreach ($cats as $c) $catMap[(int)$c['id']] = $c['name'];
    } catch (Throwable $e) { $user = null; $ads = []; $drafts = []; $catMap = []; }

    $vsAccountAgo = static function (string $value): string {
        $stamp = strtotime($value);
        $mins = $stamp === false ? 0 : max(0, (int)round((time() - $stamp) / 60));
        return $mins < 60 ? $mins.' мин' : ($mins < 1440 ? (int)round($mins/60).' ч' : (int)round($mins/1440).' дн');
    };

    ob_start();
    ?>
<div class="vs-page">
  <div class="crumb"><a href="/">Главная</a> / Личный кабинет</div>
  <h1>Личный кабинет</h1>
  <?php if ($user): ?>
    <p class="sub">Вы вошли как <b><?= htmlspecialchars($user['name']) ?></b> (<?= htmlspecialchars($user['email']) ?>) · ID <?= (int)$user['public_id'] ?></p>
  <?php endif; ?>
  <div style="display:flex;gap:12px;margin-bottom:24px;flex-wrap:wrap">
    <a class="btn btn--main" href="/account/add-ad" style="background:linear-gradient(135deg,#6C5CBC 0%,#5D4DB2 100%);color:#fff;padding:12px 20px;border-radius:10px;text-decoration:none;font-weight:600">+ Разместить объявление</a>
    <a href="/account/owner/" style="padding:12px 20px;border:1px solid rgba(255,255,255,.15);border-radius:10px;color:var(--tx2);text-decoration:none">Значки и проверки</a>
    <form method="post" action="/logout" style="margin:0;display:flex">
      <input type="hidden" name="csrf" value="<?= htmlspecialchars(csrfToken(), ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8') ?>">
      <button type="submit" style="padding:12px 20px;border:1px solid rgba(255,255,255,.15);border-radius:10px;color:var(--tx2);text-decoration:none;background:transparent;font:inherit;cursor:pointer">Выйти</button>
    </form>
  </div>
  <h2 style="font-size:20px;margin:0 0 14px">Мои объявления (<?= count($ads) + count($drafts) ?>)</h2>
  <?php if (!$ads && !$drafts): ?>
    <div class="vs-empty">У вас пока нет объявлений. <a href="/account/add-ad">Разместить первое →</a></div>
  <?php endif; ?>
  <?php if ($drafts): ?>
    <h3 style="font-size:17px;margin:22px 0 12px">Черновики (<?= count($drafts) ?>)</h3>
    <div class="vs-grid">
    <?php foreach ($drafts as $draft): ?>
      <a class="vs-card" href="/account/add-ad?draft=<?= (int)$draft['id'] ?>">
        <div class="title"><?= htmlspecialchars($draft['title'], ENT_QUOTES, 'UTF-8') ?></div>
        <div class="price"><?= $draft['price'] > 0 ? number_format($draft['price'],0,',',' ').' ₽' : 'Цена не указана' ?></div>
        <div class="meta">Черновик · <?= htmlspecialchars($catMap[$draft['category_id']] ?? 'Категория не выбрана', ENT_QUOTES, 'UTF-8') ?> · сохранён <?= $vsAccountAgo($draft['updated_at']) ?> назад</div>
        <div class="meta" style="margin-top:6px;color:var(--pr)">Продолжить заполнение →</div>
      </a>
    <?php endforeach; ?>
    </div>
  <?php endif; ?>
  <?php if ($ads): ?>
    <h3 style="font-size:17px;margin:22px 0 12px">Опубликованные (<?= count($ads) ?>)</h3>
    <div class="vs-grid">
    <?php foreach ($ads as $a):
        $ago = $vsAccountAgo((string)$a['created_at']);
    ?>
      <a class="vs-card" href="/ad/<?= (int)$a['id'] ?>/">
        <div class="title"><?= htmlspecialchars($a['title'], ENT_QUOTES, 'UTF-8') ?></div>
        <div class="price"><?= $a['price'] > 0 ? number_format((int)$a['price'],0,',',' ').' ₽' : 'договорная' ?></div>
        <div class="meta"><?= htmlspecialchars($catMap[(int)$a['category_id']] ?? '', ENT_QUOTES, 'UTF-8') ?> · <?= $ago ?> назад</div>
      </a>
    <?php endforeach; ?>
    </div>
  <?php endif; ?>
</div>
    <?php
    $body = ob_get_clean();
    vsPage(['anim_page'=>'lk','title'=>'Личный кабинет — ВикСейл','body'=>$body,'extra_css'=>$innerCss]);
    exit;
}

/* --- Подача: привязка к вошедшему пользователю --- */
// old addad block removed
$staticPrefixes = ['/assets/', '/img/', '/46_36_', '/02_00_', '/06_00_', '/38_'];
foreach ($staticPrefixes as $pfx) {
    if (str_starts_with($uri, $pfx)) {
        $file = __DIR__ . urldecode($uri);
        if (is_file($file)) {
            $ext = strtolower(pathinfo($file, PATHINFO_EXTENSION));
            $mime = match ($ext) { 'css'=>'text/css; charset=utf-8','js'=>'application/javascript; charset=utf-8','svg'=>'image/svg+xml','png'=>'image/png','jpg','jpeg'=>'image/jpeg','webp'=>'image/webp','ico'=>'image/x-icon','woff2'=>'font/woff2','woff'=>'font/woff','ttf'=>'font/ttf','json'=>'application/json; charset=utf-8',default=>'application/octet-stream' };
            header('Content-Type: '.$mime);
            header('Cache-Control: public, max-age=3600');
            readfile($file); exit;
        }
    }
}

http_response_code(404);
header('Content-Type: text/html; charset=utf-8');
echo '<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>404 — ВикСейл</title></head><body style="background:#14142A;color:var(--tx);font:16px system-ui;padding:40px"><h1>404</h1><p>Страница <code>'.htmlspecialchars($uri).'</code> не найдена.</p><p><a href="/" style="color:#A99FFF">На главную</a></p></body></html>';
