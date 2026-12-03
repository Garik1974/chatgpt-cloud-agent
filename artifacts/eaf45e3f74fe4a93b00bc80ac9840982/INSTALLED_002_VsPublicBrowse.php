<?php
declare(strict_types=1);

/** Native packages 19/52/55: finite public browse dispatch. No configuration writes. */
function vsBrowseRoute(string $path, array $query = []): ?array {
    if (strlen($path) > 240 || preg_match('/[\x00-\x20\x7f\\\\]/', $path)) return null;
    $shopRead = ['me','tree','list','home','cards','compare','suggest','product','reviews','questions','seller','doc','cart-count','fav-ids'];
    foreach ($shopRead as $action) {
        if ($path === '/api/v7/shop/' . $action || $path === '/api/v7/shop/' . $action . '/') {
            return ['kind'=>'api', 'module'=>'market', 'action'=>$action];
        }
    }
    if (preg_match('~^/market(?:/(?:search|compare)|/c/[a-z0-9-]{1,64}|/p/(?:[a-z0-9-]*-)?[0-9]{1,12}|/s/[0-9]{1,12}|/rules/(?:shop-terms|shop-seller-offer|shop-ranking))?/?$~D', $path)) {
        return str_ends_with($path, '/') ? ['kind'=>'page','module'=>'market'] : ['kind'=>'redirect','module'=>'market','target'=>$path . '/'];
    }
    // Same finite address grammar as the native vslbShopRoute; portfolio is a separate package.
    if (preg_match('~^/shop/(?:(?:[A-Za-z0-9-]{1,80}-)?[0-9]{1,12}|[A-Za-z0-9-]{3,40})/?$~D', $path)) {
        return ['kind'=>'page','module'=>'shop'];
    }
    return null;
}

function vsBrowseStatus(array $route, string $method): int {
    $methods = ($route['kind'] ?? '') === 'api' ? ['GET'] : ['GET','HEAD'];
    return in_array($method, $methods, true) ? 200 : 405;
}

function vsBrowseNeedsNativeCommon(string $path, array $query = [], string $method = 'GET'): bool {
    // These existing read endpoints load _lk_common themselves; retain its real guards.
    // This context check adds no route and dispatches no API action.
    if ($method === 'GET' && (in_array($path, ['/api/v7/cats','/api/v7/cats.php'], true)
        || (in_array($path, ['/api/v7/home-strips','/api/v7/home-strips.php'], true) && ($query['kind'] ?? '') === 'travel'))) return true;
    $route = vsBrowseRoute($path, $query);
    return $route !== null && vsBrowseStatus($route, $method) === 200;
}

function vsBrowseHead(array $seo, array $graphs = []): string {
    $e = static fn($s): string => htmlspecialchars((string)$s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    $html = '';
    foreach (['description','robots'] as $name) {
        if (isset($seo[$name]) && is_string($seo[$name])) $html .= '<meta name="' . $name . '" content="' . $e($seo[$name]) . '">' . "\n";
    }
    if (!empty($seo['canonical']) && is_string($seo['canonical'])) $html .= '<link rel="canonical" href="' . $e($seo['canonical']) . '">' . "\n";
    foreach (($seo['og'] ?? []) as $key => $value) {
        if (in_array($key, ['type','title','description','url','image','site_name','locale'], true) && is_scalar($value)) $html .= '<meta property="og:' . $key . '" content="' . $e($value) . '">' . "\n";
    }
    foreach ($graphs as $graph) {
        $json = json_encode($graph, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_INVALID_UTF8_SUBSTITUTE);
        if ($json !== false) $html .= '<script type="application/ld+json">' . $json . '</script>' . "\n";
    }
    return $html;
}

function vsBrowseRenderPage(string $body, array $seo, string $zone, array $graphs = [], string $extraHead = ''): void {
    $zone = 'shop';
    header('Content-Type: text/html; charset=utf-8');
    header('Cache-Control: private, no-store');
    header('X-Content-Type-Options: nosniff');
    ob_start();
    vsPage(['title'=>(string)($seo['title'] ?? 'ВикСейл'), 'body'=>$body,
        'head_extra'=>vsBrowseHead($seo, $graphs) . $extraHead, 'body_class'=>'shop']);
    $html = (string)ob_get_clean();
    // The existing layout has one body tag; native coin components use this package marker.
    $html = preg_replace('/<body\b/', '<body data-vs-zone="' . $zone . '"', $html, 1) ?? $html;
    echo $html;
}

function vsBrowseErrorPage(int $status): void {
    http_response_code($status);
    $title = $status === 404 ? 'Страница не найдена' : ($status === 405 ? 'Метод не поддерживается' : 'Не получилось открыть страницу');
    $e = htmlspecialchars($title, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    vsBrowseRenderPage('<main class="wrap"><h1>' . $e . '</h1><p><a href="/">На главную ВикСейл</a></p></main>', ['title'=>$title . ' — ВикСейл','robots'=>'noindex, nofollow'], 'shop');
}

function vsBrowseApiError(int $status): void {
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    header('X-Content-Type-Options: nosniff');
    header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");
    $code = $status === 404 ? 'NOT_FOUND' : ($status === 405 ? 'METHOD' : 'SERVER');
    echo json_encode(['error'=>['code'=>$code,'message'=>$status === 404 ? 'Страница не найдена' : 'Не получилось выполнить запрос','details'=>(object)[]]], JSON_UNESCAPED_UNICODE);
}

function vsBrowseDispatch(array $route): void {
    $kind = (string)$route['kind'];
    $status = vsBrowseStatus($route, (string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));
    $api = $kind === 'api';
    if ($status !== 200) {
        if ($status === 405) header('Allow: ' . ($api ? 'GET' : 'GET, HEAD'));
        if ($api) vsBrowseApiError($status); else vsBrowseErrorPage($status);
        return;
    }
    if ($kind === 'redirect') {
        $query = http_build_query($_GET, '', '&', PHP_QUERY_RFC3986);
        header('Location: ' . $route['target'] . ($query === '' ? '' : '?' . $query), true, 301);
        return;
    }
    $root = dirname(__DIR__);
    $level = ob_get_level();
    try {
        if ($api) {
            if ($route['module'] !== 'market') { vsBrowseApiError(404); return; }
            require_once $root . '/api/v7/lk-pro-sitelink.php';
            require $root . '/api/v7/shop.php';
            return;
        }
        if (!in_array($route['module'], ['market','shop'], true)) { vsBrowseErrorPage(404); return; }
        if (!defined('VSL_NO_JSON')) define('VSL_NO_JSON', true);
        require_once $root . '/api/v7/lk-pro-sitelink.php';
        if ($route['module'] === 'shop') {
            if ((include $root . '/templates/shop.php') === false) vsBrowseErrorPage(404);
            return;
        }
        require_once $root . '/api/v7/_shop_lib.php';
        if (!vssFlag('enabled')) { vsBrowseErrorPage(404); return; }
        ob_start();
        include $root . '/templates/market.php';
        $body = (string)ob_get_clean();
        $graphs = array_map(static fn(array $item): array => ['@context'=>'https://schema.org'] + $item, $ld);
        vsBrowseRenderPage($body, ['title'=>$title,'description'=>$desc,'canonical'=>$robots === 'index, follow' ? $canon : null,'robots'=>$robots,
            'og'=>['title'=>$h1,'description'=>$desc,'url'=>$canon]], 'shop', $graphs);
    } catch (Throwable $e) {
        while (ob_get_level() > $level) ob_end_clean();
        error_log('public browse: ' . get_class($e));
        if ($api) vsBrowseApiError(500); else vsBrowseErrorPage(500);
    }
}
