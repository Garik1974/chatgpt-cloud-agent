<?php
/* ВикСейл — касса 26 v2.0: страница «Финансы → Оплаты» (/admin/payments.php, пункт меню 59 fin_payments). Доступ — как у API (вход + 2FA + код «Финансов»). */
declare(strict_types=1);
define('VSL_NO_JSON', true);
require_once $_SERVER['DOCUMENT_ROOT'] . '/api/v7/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';                                 // АДАПТЕР: доступ 59
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin(); vsdGate($A, 'login', false); vsdFinanceEnter($A, 'fin_payments', false);
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN');
?><!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>Оплаты — Финансы ВикСейл</title><link rel="stylesheet" href="/admin2/assets/vs-admin-payments.min.css"></head>
<body class="vsfp-page"><div id="vsFinPay" data-api="/api/v7/admin/payments"></div><script src="/admin2/assets/vs-admin-payments.min.js" defer></script></body></html>

