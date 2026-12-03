<?php
require_once __DIR__ . '/lib/VsPublicShell.php';
/* Пакет 67: подключение существующего праздничного слоя к подтверждённым страницам. */
function vsPageWithHolidayLayer(string $html, string $page): string {
    if (!in_array($page, ['home', 'search', 'ad', 'lk', 'chat'], true)
        || ($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') return $html;
    $status = http_response_code();
    if ($status !== false && $status !== 200) return $html;
    // Только текущая известная структура HTML. Не трогаем чужие шаблоны, ошибки и уже подключённый слой.
    if (!preg_match('~</body>\s*</html>\s*\z~i', $html, $tail, PREG_OFFSET_CAPTURE)
        || str_contains($html, 'window.VS_ANIM=') || str_contains($html, '/js/vs-anim.min.js')
        || str_contains($html, 'class="vsa-t-slot"')) return $html;
    $end = $tail[0][1];
    $headTag = '<header class="top">';
    $logoTag = '<a class="logo"';
    $start = strpos($html, $headTag);
    if ($start === false || substr_count($html, $headTag) !== 1) return $html;
    $close = strpos($html, '</header>', $start);
    if ($close === false || $close + strlen('</header>') > $end) return $html;
    $length = $close + strlen('</header>') - $start;
    $header = substr($html, $start, $length);
    if (substr_count($header, $logoTag) !== 1) return $html;
    try {
        if (!function_exists('feature') || !feature('anim.enabled')) return $html;
        require_once __DIR__ . '/lib/anim/VsAnim.php';
        // Как в публичном API: без подтверждённого адаптера — только боксы «Все».
        $ctx = ['page' => $page, 'aud' => [], 'city' => ''];
        if (function_exists('vsanAudOf')) $ctx = vsanAudOf($ctx);
        $inline = vsanInline($page, $ctx);
        if ($inline === '') return $html;
        $marked = str_replace($headTag, '<header class="top" data-vs-header>', $header);
        $marked = str_replace($logoTag, '<a class="logo" data-vs-logo', $marked);
        // Пустой/выключенный слой оставляет HTML байт-в-байт; слот нужен лишь для активного topbar.
        if (str_contains($inline, '<style>.vsa-t-slot{min-height:34px}</style>')) {
            $marked .= "\n<div class=\"vsa-t-slot\"></div>";
        }
        $result = substr_replace($html, $marked, $start, $length);
        return substr_replace($result, $inline . "\n", $end + strlen($marked) - $length, 0);
    } catch (Throwable $e) {
        error_log('anim page integration: ' . get_class($e));
        return $html;
    }
}

function vsPage(array $opts): void {
    if (isset($_GET['theme'])) { setcookie('vs_theme', $_GET['theme'], time() + 86400*30, '/'); $_COOKIE['vs_theme'] = $_GET['theme']; }
    ob_start();
    $title = $opts['title'] ?? 'ВикСейл — бесплатная доска объявлений';
    $body  = $opts['body']  ?? '';
    $extraCss = $opts['extra_css'] ?? '';
    $headExtra = $opts['head_extra'] ?? '';
    $bodyClass = $opts['body_class'] ?? '';

    static $svg = null, $header = null, $footer = null;
    if ($svg === null) {
        $tpl = __DIR__ . '/templates/';
        $svg    = is_file($tpl . '_svg.html')    ? file_get_contents($tpl . '_svg.html')    : '';
        $header = is_file($tpl . '_header.html') ? file_get_contents($tpl . '_header.html') : '';
        $footer = is_file($tpl . '_footer.html') ? file_get_contents($tpl . '_footer.html') : '';
        foreach ([&$svg, &$header, &$footer] as &$v) {
            
            
            
        }
        unset($v);
    }
    $basePrefix = rtrim(VS_BASE_PATH, '/') . '/';
    $shellContext = vsShellContext();
    $pageHeader = vsShellHydrate($header, $shellContext);
    $cssLinks = [
        $basePrefix . 'assets/home-a.min.css',
        $basePrefix . 'assets/vs-ui.min.css',
        $basePrefix . 'assets/vs-unified-style.min.css',
        $basePrefix . 'assets/vs-lk-core.min.css',
        $basePrefix . 'assets/css/vs-site38.min.css',
        $basePrefix . 'css/vs-suggest.min.css',

        $basePrefix . 'assets/vs-acct.min.css',
        $basePrefix . 'assets/vs-fav.min.css',
        $basePrefix . 'assets/vs-infeed.min.css',
    ];
    ?><!doctype html>
<?php $theme = $_GET['theme'] ?? $_COOKIE['vs_theme'] ?? 'dark'; ?>
<html lang="ru" data-theme="<?= htmlspecialchars($theme) ?>">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="csrf-token" content="<?= htmlspecialchars(function_exists('csrfToken') ? csrfToken() : '') ?>">
<title><?= htmlspecialchars($title) ?></title>
<meta name="color-scheme" content="dark light">
<link rel="icon" href="<?= $basePrefix ?>assets/img/favicon/favicon.ico" sizes="48x48">
<?php foreach ($cssLinks as $c): ?>
<link rel="stylesheet" href="<?= htmlspecialchars($c) ?>">
<?php endforeach; ?>
<?= $headExtra ?>
<?php if ($extraCss): ?>
<style><?= $extraCss ?></style>
<?php endif; ?>



<style>
/* Светлая тема */
[data-theme="light"] body { background: #f0f2f5 !important; color: #1a1a1a !important; }
[data-theme="light"] .vs-bg-pattern { background-image: none !important; background-color: #f0f2f5 !important; }

[data-theme="light"] .top { background: #ffffff !important; border-bottom: 1px solid #e0e0e0 !important; }
[data-theme="light"] .vs-logo--dark { display: none !important; }
[data-theme="light"] .vs-logo--light { display: block !important; }
[data-theme="light"] .find__q, [data-theme="light"] .find__city, [data-theme="light"] .find__go {
    background: #ffffff !important;
    color: #1a1a1a !important;
    border-color: #dcdcdc !important;
}
[data-theme="light"] .find__q::placeholder { color: #888 !important; }
[data-theme="light"] .top__login { color: #333 !important; }
[data-theme="light"] .key { background: #f4f4f4 !important; border-color: #dcdcdc !important; }

/* Основной контент */
[data-theme="light"] .vs-page, [data-theme="light"] .vs-card, [data-theme="light"] .vs-detail, [data-theme="light"] .vs-empty {
    background: #ffffff !important;
    color: #1a1a1a !important;
    border: 1px solid #eaeaea !important;
    box-shadow: 0 2px 8px rgba(0,0,0,0.04) !important;
}
[data-theme="light"] .vs-page h1, [data-theme="light"] .vs-detail h1, [data-theme="light"] .vs-card .title { color: #1a1a1a !important; }
[data-theme="light"] .vs-page .sub, [data-theme="light"] .vs-card .meta, [data-theme="light"] .vs-detail .meta { color: #666 !important; }
[data-theme="light"] .vs-card .price, [data-theme="light"] .vs-detail .price { color: #6c5cbc !important; }
[data-theme="light"] .crumb { color: #888 !important; }
[data-theme="light"] .crumb a { color: #6c5cbc !important; }

/* Страницы Site38 (О компании, Careers и т.д.) */
[data-theme="light"] .vs38-subnav { background: #ffffff !important; border-bottom: 1px solid #e0e0e0 !important; }
[data-theme="light"] .vs38-subnav a { color: #666 !important; }
[data-theme="light"] .vs38-subnav a[aria-current="page"] { color: #6c5cbc !important; border-bottom-color: #6c5cbc !important; }

[data-theme="light"] .vs38-hero { background: #ffffff !important; box-shadow: 0 2px 8px rgba(0,0,0,0.05) !important; }
[data-theme="light"] .vs38-hero h1 { color: #1a1a1a !important; }
[data-theme="light"] .vs38-hero p, [data-theme="light"] .vs38-lead { color: #555 !important; }

/* Факты (карточки) */
[data-theme="light"] .vs38-facts { background: transparent !important; }
[data-theme="light"] .vs38-fact {
    background: #ffffff !important;
    border: 1px solid #e0e0e0 !important;
    box-shadow: 0 1px 4px rgba(0,0,0,0.05) !important;
}
[data-theme="light"] .vs38-fact b, [data-theme="light"] .vs38-fact strong {
    color: #1a1a1a !important;
}
[data-theme="light"] .vs38-fact span, [data-theme="light"] .vs38-fact p {
    color: #555 !important;
}

/* Подвал */
[data-theme="light"] .foot { background: #ffffff !important; border-top: 1px solid #e0e0e0 !important; }
[data-theme="light"] .foot h4 { color: #1a1a1a !important; }
[data-theme="light"] .foot a { color: #666 !important; }
[data-theme="light"] .foot a:hover { color: #6c5cbc !important; }
[data-theme="light"] .foot__legal { color: #888 !important; border-top-color: #e0e0e0 !important; }

/* ===== FIX 2026-11-04 (Watcher): соответствие демо-исходнику, светлая тема ===== */
/* Hero About: возвращаем фиолетовый градиент как в демо (было принудительно белое) */
[data-theme="light"] .vs38-hero {
  background: #2B1A63 !important;
  background: radial-gradient(120% 140% at 100% 100%, rgba(232,96,28,.85) 0%, rgba(43,26,99,.95) 60%, #2B1A63 100%) !important;
  color: #fff !important;
}
[data-theme="light"] .vs38-hero h1,
[data-theme="light"] .vs38-hero .vs38-lead,
[data-theme="light"] .vs38-hero p,
[data-theme="light"] .vs38-hero .vs38-kicker { color: #fff !important; }
[data-theme="light"] .vs38-hero .vs38-kicker { background: rgba(255,255,255,.14) !important; }
[data-theme="light"] .vs38-hero .vsl-btn--ghost {
  background: rgba(255,255,255,.12) !important;
  color: #fff !important;
  border-color: rgba(255,255,255,.35) !important;
}
[data-theme="light"] .vs38-sec h2,
[data-theme="light"] .vs38 h2 { color: #1B1C33 !important; }
[data-theme="light"] .vs38-lead { color: #44465F !important; }
[data-theme="light"] .find__go { background: #5047C9 !important; color: #fff !important; }
[data-theme="light"] .find__go:hover { background: #4038B0 !important; color: #fff !important; }
</style>
<style>
/* ===== FIX-v2 2026-11-04 (Watcher): variables for light theme on /pages/* =====
   Причина: home-a.min.css не подключён на /pages/*, --tx/--tx2/--acc/--line
   остаются тёмными (#E9E9F5). Компоненты .vs38-* читают их через var(--tx),
   из-за чего на светлом кремовом фоне .vs38-alist a / .vs38-topic текст сливается.
   Объявляем переменные на html[data-theme="light"] — закрывает все .vs38-* сразу. */
html[data-theme="light"] {
  --tx: #1B1C33;
  --tx2: #44465F;
  --acc: #5047C9;
  --line: rgba(27, 28, 51, .10);
}
</style>
<style>
/* ===== FIX-v3 2026-11-04 (Watcher): .vsl light override =====
   Причина: vs-lk-core.min.css содержит .vsl{--tx:#E9E9F5; --tx2:#B8B9D2; --acc:#A99FFF; --line:rgba(233,233,245,.09)}
   и переопределяет на светлую только body.light-theme .vsl.
   У нас data-theme="light" на <html>, а body.light-theme нет → .vsl-контейнер остаётся с тёмными переменными,
   из-за чего .vs38-alist a / .vs38-topic / .vsl-q невидимы на светлом кремовом фоне.
   Объявляем переменные на html[data-theme="light"] .vsl (специфичность 0,2,1 > 0,1,0). */
html[data-theme="light"] .vsl {
  --tx: #1B1C33;
  --tx2: #44465F;
  --acc: #5047C9;
  --line: rgba(27, 28, 51, .10);
}
</style>
<style>
/* ===== FIX-v4 2026-11-04 (Watcher): --acc-bg for icon tiles =====
   Причина: .vs38-card__ic{background:var(--acc-bg);color:var(--acc)}.
   В vs-lk-core.min.css --acc-bg:#36335F на .vsl, переопределение на свет — только body.light-theme .vsl.
   У нас data-theme="light" на <html> → иконки получали тёмный фон #36335F вместо демо #ECE9FF.
   В демо: [data-theme=light] --acc-bg: #ECE9FF. */
html[data-theme="light"] .vsl {
  --acc-bg: #ECE9FF;
}
</style>
<style>
/* ===== FIX-v5 2026-11-04 (Watcher): icon color override =====
   Причина: .vs38-topic span { color: var(--tx2) } (0,1,1) перебивает .vs38-card__ic { color: var(--acc) } (0,1,0),
   т.к. иконка — это <span class="vs38-card__ic">. Иконка получает --tx2 (серый) вместо --acc (акцент, как в демо). */
.vs38-topic .vs38-card__ic {
  color: var(--acc) !important;
}
.vs38-topic .vs38-card__ic svg,
.vs38-topic .vs38-card__ic svg path,
.vs38-topic .vs38-card__ic svg circle,
.vs38-topic .vs38-card__ic svg line,
.vs38-topic .vs38-card__ic svg rect,
.vs38-topic .vs38-card__ic svg polygon,
.vs38-topic .vs38-card__ic svg polyline {
  stroke: currentColor !important;
  fill: none;
}
</style>
<link rel="stylesheet" href="/assets/css/vs-theme-fix.css?v=2026110511">
</head>
<body data-auth="<?= currentUserId() ? '1' : '0' ?>" class="vs-bg-pattern<?= $bodyClass ? ' ' . htmlspecialchars($bodyClass) : '' ?>">
        <script src="<?= $basePrefix ?>assets/js/vs-site38.min.js" defer></script>
        <script src="<?= $basePrefix ?>js/vs-suggest.min.js" defer></script>
        <script src="<?= $basePrefix ?>js/vs-city-boot.min.js?v=20261124.2" defer></script>
<?= $svg ?>
<?= $pageHeader ?>
<?= $body ?>
<?= $footer ?>
<script src="<?= $basePrefix ?>assets/theme-boot.min.js" defer></script>
<script src="<?= $basePrefix ?>assets/vs-ui.min.js" defer></script>
<script src="<?= $basePrefix ?>assets/vs-acct.min.js" defer></script>
<!-- WATCHER v3: theme inline removed (handled by /assets/theme-boot.min.js) -->
</body>
</html>
    <?php
    $html = ob_get_clean();
    // Универсальная замена: '/test/' → реальный префикс ( '/test/' в dev, '/' в prod)
    $html = str_replace('/test/', $basePrefix, $html);
    echo vsPageWithHolidayLayer($html, $opts['anim_page'] ?? '');
}
