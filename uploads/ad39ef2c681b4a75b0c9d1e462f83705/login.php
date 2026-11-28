<?php
/** ВикСейл — пакет 59. Окно ВХОДА в дашборд: логин + пароль (учётки прежней админки), затем код из письма (если режим наладки выключен). Форму рисует vs-dash.js. */
declare(strict_types=1);
require_once $_SERVER['DOCUMENT_ROOT'] . '/bootstrap.php';                                          // АДАПТЕР: сессия, csrfToken()
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
if (!vsdOn()) { header('Location: /admin/login.php'); exit; }                                        // дашборд выключен — прежний вход
$loginApi = vsdFlag('iso', false) ? '/admin2/api/login' : '/api/v7/admin/login';
$back = (string)($_GET['back'] ?? '/admin2/'); if (!preg_match('~^/admin2?/[A-Za-z0-9/_\-.?=&%]{0,280}$~', $back)) $back = '/admin2/';
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$_SESSION['vsd_back'] = $back;
$e = fn($s) => htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8');
header('X-Robots-Tag: noindex, nofollow'); header('X-Frame-Options: DENY'); header('Referrer-Policy: same-origin');
header("Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; form-action 'self'");
?><!doctype html><html lang="ru" data-theme="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">
<meta name="csrf-token" content="<?= $e(csrfToken()) ?>"><title>Вход — ВикСейл Admin</title><link rel="stylesheet" href="/admin2/assets/vs-dash.min.css?v=59.2"></head>
<body class="vd-body vd"><div class="vd" data-vd-root data-login data-login-api="<?= $e($loginApi) ?>" data-login-back="<?= $e($back) ?>" data-help="/admin2/help/"><noscript>Для входа включите JavaScript или войдите через <a href="/admin/login.php">прежний вход</a>.</noscript></div>
<script type="application/json" id="vdMenu">{"groups":[]}</script><script src="/admin2/assets/vs-dash-sec.min.js?v=59.2" defer></script><script src="/admin2/assets/vs-dash.min.js?v=59.fullcore.d3aa5532b564" defer></script></body></html>
