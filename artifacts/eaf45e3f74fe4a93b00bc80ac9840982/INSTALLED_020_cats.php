<?php
/**
 * ВикСейл — «Подсказчик категорий» v1.0 (18.10.2026), ядро. Публичный API (без входа), только чтение:
 *   GET /api/v7/cats[?v=<версия>]   → {v, base, n:[[id, родитель, slug, название, файл иконки | 0]], syn:{слово:[id…]}, pop:[id…]}
 * Браузер (js/vs-catpick.min.js) берёт его ОДИН раз за сеанс (sessionStorage «vs_cp_tree» + версия v). ~65 КБ, сжатый gzip сервера ≈ 15 КБ.
 * Кэш: файл lib/VsCatTree.php (6 ч) + браузер/прокси 1 ч (ETag = версия; If-None-Match → 304 без тела).
 * «Что ищут и не находят» сюда НЕ шлётся — это POST /api/v7/suggest/miss {set:'dict:cats', q} ядра «Подсказки при наборе» (без пользователя и IP).
 * Маршрут: nginx  location = /api/v7/cats { rewrite ^ /api/v7/cats.php last; }
 *          apache RewriteRule ^api/v7/cats$ api/v7/cats.php [L,QSA]
 * Частота по IP (хеш с солью, ядро vslRateIp): 60 за 10 минут. Ошибки — только код.
 */
declare(strict_types=1);
define('VSL_NO_JSON', true);
require_once __DIR__ . '/_lk_common.php';                          // ядро: vslErr/vslRateIp, db()
// Current public taxonomy uses assets/cat root icons; keep explicit administrator overrides.
if (!defined('VSCAT_ICON_BASE')) define('VSCAT_ICON_BASE', (defined('VS_BASE_PATH') ? rtrim((string)VS_BASE_PATH, '/') : '') . '/assets/cat/');
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsCatTree.php';     // АДАПТЕР: путь к lib
ini_set('display_errors', '0');
set_exception_handler(function (Throwable $e) { error_log('cats api: ' . get_class($e)); vslErr(500, 'SERVER'); });
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");
header('X-Robots-Tag: noindex');
if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'GET') vslErr(405, 'METHOD');

$p = vscatPayload();
// An existing tree cache may still carry the previous icon base. Correct the response
// and its ETag without mutating the category tree, synonyms or administrator settings.
if (($p['base'] ?? '') !== VSCAT_ICON_BASE) {
    $p['base'] = VSCAT_ICON_BASE;
    $versioned = $p; unset($versioned['v']);
    $p['v'] = substr(hash('sha256', json_encode($versioned, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE)), 0, 12);
}
$etag = '"cp-' . preg_replace('/[^a-z0-9]/', '', (string)$p['v']) . '"';
header('ETag: ' . $etag);
header('Cache-Control: public, max-age=3600');
header('Vary: Accept-Encoding');
if (trim((string)($_SERVER['HTTP_IF_NONE_MATCH'] ?? '')) === $etag) { http_response_code(304); exit; }
vslRateIp('cat_tree', 60, 600);                                    // тело отдаём не чаще 60 раз за 10 мин с одного адреса (304 — бесплатно)
header('Content-Type: application/json; charset=utf-8');
echo json_encode($p, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);

