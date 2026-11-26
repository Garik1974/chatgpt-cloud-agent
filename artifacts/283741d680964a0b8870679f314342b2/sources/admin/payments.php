<?php
/**
 * ВикСейл — редирект-заглушка прежней админки (2026-11-18).
 * Раздел не реализован в текущей сборке; страница ведёт на рабочий экран дашборда 59.
 * Старый каркас (adminLayoutStart/tariff) удалён, поэтому выполнение давало 500.
 */
declare(strict_types=1);
header('X-Robots-Tag: noindex, nofollow');
header('Cache-Control: no-store');
$target = "/admin2/?s=fin_receipts";
$q = (string)($_SERVER['QUERY_STRING'] ?? '');
if ($q !== '' && strpos($target, '?') !== false) {
    // прокидываем только явно допустимые параметры, чтобы не тащить мусор
    parse_str($q, $qq);
    $keep = array();
    foreach (array('tab', 'page', 'id') as $k) {
        if (isset($qq[$k]) && is_string($qq[$k])) $keep[$k] = preg_replace('/[^a-zA-Z0-9_\-]/', '', $qq[$k]);
    }
    if ($keep) $target .= '&' . http_build_query($keep);
}
header('Location: ' . $target, true, 302);
exit;
