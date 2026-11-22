<?php
// ВикСейл / VikSale — рабочее место «Доска объявлений» на локальном сервере. 31.10.2026.
// Тот же сеанс, что у /shop/admin/. HTML-демо пакета 59 отдаём как есть (vs-dash.min.js не правим).
declare(strict_types=1);

namespace Shop;

ini_set('display_errors', '0');
error_reporting(E_ALL);

spl_autoload_register(static function (string $cls): void {
    if (str_starts_with($cls, 'Shop\\')) {
        $f = dirname(__DIR__) . '/shop/lib/' . substr($cls, 5) . '.php';
        if (is_file($f)) require $f;
    }
});

$cfg = require dirname(__DIR__, 2) . '/config/shop.php';
View::$cfg = $cfg;

$path = (string)parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
$home = '/shop/desk';
if ($path === '/admin' || $path === '/admin/' || str_starts_with($path, '/admin/')) {
    $tail = ($path === '/admin' || $path === '/admin/') ? '/' : substr($path, strlen('/admin'));
    Http::redirect($home . $tail, 303);
}
if ($path === $home) { Http::redirect($home . '/', 303); }

$lkRoot = dirname(__DIR__, 3) . DIRECTORY_SEPARATOR . 'external_assets'
    . DIRECTORY_SEPARATOR . 'ЛК ВикСейл — для Виктора (GPT)';
$demoDir = $lkRoot . DIRECTORY_SEPARATOR . '59_Новый дашборд ВикСейл Admin'
    . DIRECTORY_SEPARATOR . '2_Демо';

$mimes = [
    'css' => 'text/css; charset=utf-8', 'js' => 'application/javascript; charset=utf-8',
    'png' => 'image/png', 'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'gif' => 'image/gif',
    'webp' => 'image/webp', 'svg' => 'image/svg+xml', 'html' => 'text/html; charset=utf-8',
    'htm' => 'text/html; charset=utf-8', 'json' => 'application/json; charset=utf-8',
    'woff2' => 'font/woff2', 'woff' => 'font/woff', 'map' => 'application/json', 'txt' => 'text/plain; charset=utf-8',
];

$sendFile = static function (string $abs, string $root) use ($mimes): void {
    $real = realpath($abs);
    $base = realpath($root);
    if ($real === false || $base === false || !str_starts_with($real, $base) || !is_file($real)) {
        http_response_code(404);
        exit;
    }
    $ext = strtolower(pathinfo($real, PATHINFO_EXTENSION));
    if (!isset($mimes[$ext]) || in_array($ext, ['php', 'ini', 'cnf', 'sql', 'log'], true)) {
        http_response_code(404);
        exit;
    }
    header('Content-Type: ' . $mimes[$ext]);
    header('X-Content-Type-Options: nosniff');
    readfile($real);
    exit;
};

if (str_starts_with($path, $home . '/x/')) {
    $rel = rawurldecode(substr($path, strlen($home . '/x/')));
    $rel = str_replace(['\\', "\0"], ['/', ''], $rel);
    if ($rel === '' || str_contains($rel, '..')) { http_response_code(404); exit; }
    $sendFile($lkRoot . DIRECTORY_SEPARATOR . str_replace('/', DIRECTORY_SEPARATOR, $rel), $lkRoot);
}

if ($path !== $home . '/' && str_starts_with($path, $home . '/')) {
    $name = rawurldecode(substr($path, strlen($home . '/')));
    $name = str_replace(['\\', "\0"], ['/', ''], $name);
    if ($name !== '' && !str_contains($name, '/') && !str_contains($name, '..')) {
        $sendFile($demoDir . DIRECTORY_SEPARATOR . $name, $demoDir);
    }
    http_response_code(404);
    exit;
}

header('Content-Type: text/html; charset=utf-8');
header("Content-Security-Policy: default-src 'self'; img-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'self'; object-src 'none'");
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: strict-origin-when-cross-origin');
header('X-Frame-Options: DENY');
$user = Adapters::user();
if ($user === null) {
    Http::redirect('/shop/admin/login/?back=' . rawurlencode($home . '/'), 303);
}
if (!Admin::can($user)) {
    http_response_code(403);
    View::render('admin_msg', ['title' => 'Нет доступа — ВикСейл / VikSale', 'h' => 'Нет доступа', 'msg' => 'Этот вход не входит в список администраторов. Выйдите и войдите под номером или почтой администратора.', 'logout' => true, 'meta' => ['robots' => 'noindex'], 'css' => ['admin.css']]);
    exit;
}

$htmlFile = $demoDir . DIRECTORY_SEPARATOR . 'Демо_Новый_дашборд_ВикСейл_Admin.html';
$html = is_file($htmlFile) ? (string)file_get_contents($htmlFile) : '';
if ($html === '') {
    http_response_code(500);
    echo 'Не найден макет админки доски. Проверьте папку «ЛК ВикСейл — для Виктора (GPT)».';
    exit;
}

$html = str_replace(['href="../../', "href='../../", 'src="../../', "src='../../"], ['href="/shop/desk/x/', "href='/shop/desk/x/", 'src="/shop/desk/x/', "src='/shop/desk/x/"], $html);
$html = str_replace("encodeURI('../../", "encodeURI('/shop/desk/x/", $html);
$menuAdapter = <<<'HTML'
<script>
(function () {
  'use strict';
  var element = document.getElementById('vdMenu');
  if (!element) return;
  var menu;
  try { menu = JSON.parse(element.textContent || '{}'); } catch (error) { return; }
  if (!menu || !Array.isArray(menu.groups)) return;
  var prefix = 'frame:../../';
  menu.groups.forEach(function (group) {
    var items = Array.isArray(group.items) ? group.items : [];
    items.forEach(function (item) {
      if (item && typeof item.demo === 'string' && item.demo.indexOf(prefix) === 0) {
        item.demo = 'frame:/shop/desk/x/' + item.demo.slice(prefix.length);
      }
    });
  });
  element.textContent = JSON.stringify(menu);
  window.VS_MENU59 = menu;
})();
</script>
HTML;
$menuScript = '<script src="menu59.js"></script>';
$html = str_replace($menuScript, $menuScript . $menuAdapter, $html, $menuCount);
if ($menuCount !== 1) {
    http_response_code(500);
    error_log('VikSale desk: expected one menu59.js script.');
    echo 'Не удалось загрузить меню админки доски.';
    exit;
}
$inject = '<base href="/shop/desk/"><link rel="stylesheet" href="/shop/assets/admin_shell.css?v=' . (int)@filemtime(dirname(__DIR__) . '/shop/assets/admin_shell.css') . '">'
    . '<script src="/shop/assets/admin_switch.js?v=' . (int)@filemtime(dirname(__DIR__) . '/shop/assets/admin_switch.js') . '" defer></script>';
$html = str_replace('</head>', $inject . '</head>', $html, $n);
if ($n < 1) $html .= $inject;

echo $html;
