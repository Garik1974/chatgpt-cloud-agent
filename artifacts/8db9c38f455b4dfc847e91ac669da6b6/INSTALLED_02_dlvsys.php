<?php
/**
 * ВикСейл — пакет 61. Страница «Финансы → Службы доставки» (в меню 59 — сразу после «Платёжных систем»). Всё рисует vs-dlvsys.min.js по API.
 * Видят: Владелец и Бухгалтер (config/paysys.php пакета 60); Администратор — пока «Режим наладки» (потом — только отправления). Остальным — 404.
 */
declare(strict_types=1);
require_once $_SERVER['DOCUMENT_ROOT'] . '/bootstrap.php';                                                   // АДАПТЕР
define('VSL_NO_JSON', true);
require_once $_SERVER['DOCUMENT_ROOT'] . '/api/v7/_lk_common.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/admin2/_layout.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/admin2/_layout.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dlv/VsDlvSys.php';

function vsdsPage404(): void { http_response_code(404); header('X-Robots-Tag: noindex, nofollow'); echo '<!doctype html><meta charset="utf-8"><title>404</title><p>Страница не найдена</p>'; exit; }
if (!vsIntFlag('dlvsys_enabled')) vsdsPage404();
$adm = function_exists('currentAdmin') ? currentAdmin() : null;
if (!is_array($adm) || empty($adm['id'])) { header('Location: /admin/login.php'); exit; }                // АДАПТЕР: страница входа
try { $A = function_exists('vsdAdmin') ? vsdAdmin() : ['id' => (int)$adm['id'], 'role' => (string)($adm['role'] ?? ''), 'name' => (string)($adm['name'] ?? '')]; } catch (Throwable $e) { vsdsPage404(); }
$who = vspsWho($A) ?? (($A['role'] ?? '') === 'admin' ? 'admin' : null);
if ($who === null) vsdsPage404();
$A['who'] = $who;
if (!function_exists('vsdAdmin') && empty($adm['twofa_ok'])) { header('Location: /admin/2fa.php?back=' . rawurlencode('/admin/dlvsys.php')); exit; }
if (!vsdsGateOk($A) && function_exists('vsdGate')) vsdGate($A, 'finance', false);                         // 59: один код на «Финансы»
vsdsJournal($A, '_all', 'view', 'Открыт раздел');
if ($who !== 'owner') vsdsNotify('Открыт раздел «Службы доставки»', vsdsWhoName($A) . ' открыл(а) раздел.', 'info', 'dlop:' . $A['id'] . ':' . gmdate('YmdH'));

$e = fn($s) => htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8');
$root = '<div class="vsl vsds" id="vsDlvsys" data-vsl-root data-api="/api/v7/admin/dlvsys" data-help="/admin/help/dlvsys/"></div>';
$assets = ['/css/vs-lk-core.min.css?v=61.1', '/admin/assets/vs-dlvsys.min.css?v=61.1'];
$scripts = ['/js/vs-lk-core.min.js?v=61.1', '/admin/assets/vs-dlvsys.min.js?v=61.1', '/admin/assets/vs-dlv-people.min.js?v=61.2'];   // 18.10: + «Для частных продавцов»
if (function_exists('vsDashLayoutStart')) {
    $GLOBALS['vsd_extra_css'] = $assets;
    vsDashLayoutStart('Службы доставки', 'delivery');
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
<meta name="csrf-token" content="<?= $e(function_exists('csrfToken') ? csrfToken() : '') ?>"><title>Службы доставки — ВикСейл Admin</title>
<?php foreach ($assets as $c): ?><link rel="stylesheet" href="<?= $e($c) ?>"><?php endforeach; ?>
</head><body class="vsds-body">
<main class="vsds-main"><?= $root ?></main>
<?php foreach ($scripts as $s): ?><script src="<?= $e($s) ?>" nonce="<?= $e($nonce) ?>" defer></script><?php endforeach; ?>
</body></html>
