<?php
/**
 * ВикСейл — пакет 60. Страница раздела «Платёжные системы» (Деньги → сразу после «Бухгалтерии»).
 * Видят ТОЛЬКО Владелец и Бухгалтер из config/paysys.php; остальным — 404 (раздела «нет»). Всё рисует vs-paysys.min.js по API.
 * В новом дашборде (пакет 59) — внутри его каркаса (меню слева, колокольчик); без 59 — свой простой каркас.
 */
declare(strict_types=1);
require_once $_SERVER['DOCUMENT_ROOT'] . '/bootstrap.php';                                                   // АДАПТЕР
define('VSL_NO_JSON', true);
require_once $_SERVER['DOCUMENT_ROOT'] . '/api/v7/_lk_common.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/admin2/_layout.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/admin2/_layout.php';   // каркас нового дашборда 59
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/paysys/VsPaysys.php';

function vspsPage404(): void { http_response_code(404); header('X-Robots-Tag: noindex, nofollow'); echo '<!doctype html><meta charset="utf-8"><title>404</title><p>Страница не найдена</p>'; exit; }
if (!vsIntFlag('paysys_enabled')) vspsPage404();
$adm = function_exists('currentAdmin') ? currentAdmin() : null;
if (!is_array($adm) || empty($adm['id'])) { header('Location: /admin/login.php'); exit; }                // АДАПТЕР: страница входа админки
try {
    $A = function_exists('vsdAdmin') ? vsdAdmin() : ['id' => (int)$adm['id'], 'role' => '', 'name' => (string)($adm['name'] ?? '')];
} catch (Throwable $e) { vspsPage404(); }
if (vspsWho($A) === null) { vspsIntruder($A); vspsPage404(); }                                  // попытка — письмо Владельцу
if (!function_exists('vsdAdmin') && empty($adm['twofa_ok'])) { header('Location: /admin/2fa.php?back=' . rawurlencode('/admin/paysys.php')); exit; }   // АДАПТЕР: 2FA

$e = fn($s) => htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8');
$root = '<div class="vsl vsps" id="vsPaysys" data-vsl-root data-api="/api/v7/admin/paysys" data-help="/admin/help/paysys/"></div>';
$assets = ['/css/vs-lk-core.min.css?v=60.1', '/admin/assets/vs-paysys.min.css?v=60.1'];
$scripts = ['/js/vs-lk-core.min.js?v=60.1', '/admin/assets/vs-paysys.min.js?v=60.1'];

if (function_exists('vsDashLayoutStart')) {                                                                  // пакет 59
    $GLOBALS['vsd_extra_css'] = $assets;
    vsDashLayoutStart('Платёжные системы', 'paysys');
    echo $root;
    foreach ($scripts as $s) echo '<script src="' . $e($s) . '" nonce="' . $e($GLOBALS['vsd_nonce'] ?? '') . '" defer></script>';
    vsDashLayoutEnd();
    exit;
}
$nonce = base64_encode(random_bytes(12));
header("Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'nonce-$nonce'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'");
header('X-Robots-Tag: noindex, nofollow'); header('X-Frame-Options: DENY'); header('Referrer-Policy: same-origin'); header('X-Content-Type-Options: nosniff'); header('Cache-Control: no-store');
?><!doctype html>
<html lang="ru" data-theme="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">
<meta name="csrf-token" content="<?= $e(function_exists('csrfToken') ? csrfToken() : '') ?>"><title>Платёжные системы — ВикСейл Admin</title>
<?php foreach ($assets as $c): ?><link rel="stylesheet" href="<?= $e($c) ?>"><?php endforeach; ?>
</head><body class="vsps-body">
<main class="vsps-main"><?= $root ?></main>
<?php foreach ($scripts as $s): ?><script src="<?= $e($s) ?>" nonce="<?= $e($nonce) ?>" defer></script><?php endforeach; ?>
</body></html>
