<?php
/**
 * ВикСейл — пакет 70 v2 (19.10.2026). Колбэк облачной кассы о статусе чека (магазин, агентские чеки): /api/v7/receipts/callback/<секрет>
 * Маршрут: /api/v7/receipts/callback/([A-Za-z0-9]{32,64}) → api/v7/receipts-callback.php?t=$1 (секрет создаёт Владелец кнопкой в разделе; в журнал — маской).
 * Телу НЕ доверяем: берём только uuid чека и перечитываем статус у кассы своим запросом (vsrcShopProcess). Неверный секрет — 404 без подробностей.
 * Ответ всегда пустой 200 (иначе касса будет повторять). Лимит: 600 запросов за 10 минут с одного адреса.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
$vsReceiptCallbackPath = parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH);
if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' || !is_string($vsReceiptCallbackPath)
    || preg_match('~^/api/v7/receipts/callback/([A-Za-z0-9]{32,64})$~D', $vsReceiptCallbackPath, $vsReceiptCallbackToken) !== 1) {
    http_response_code(404); exit;
}
$_GET['t'] = $vsReceiptCallbackToken[1];
require_once __DIR__ . '/_lk_common.php';                                                             // АДАПТЕР: ядро (db(), vslOn, vslRateIp)
if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' || !vslOn('receipts70.enabled') || !vslOn('receipts70.callbacks')) {
    http_response_code(404); exit;
}
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDash.php';
foreach (['/lib/Integrations.php', '/lib/alerts/VsAlerts.php'] as $f) if (is_file($_SERVER['DOCUMENT_ROOT'] . $f)) require_once $_SERVER['DOCUMENT_ROOT'] . $f;
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/receipts/VsReceipts.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store');
if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' || !vslOn('receipts70.enabled')) { http_response_code(404); exit; }
vslRateIp('rc70_cb', 600, 600);
$raw = (string)file_get_contents('php://input', false, null, 0, 65536);
$j = json_decode($raw, true);
$uuid = is_array($j) ? (string)($j['uuid'] ?? ($j['id'] ?? '')) : '';                                   // АДАПТЕР: имя поля uuid у выбранной кассы (протокол 70, раздел «Касса магазина»)
vsrcCallback((string)($_GET['t'] ?? ''), $uuid);
