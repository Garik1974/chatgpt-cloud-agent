<?php
/**
 * ВикСейл — вход в родной экран Бухгалтерии (AP009, 2026-12-02).
 * Сводка открывается в дашборде; остальные прежние вкладки сохраняют свой маршрут
 * до подключения соответствующих модулей. Права и код проверяет целевой экран.
 */
declare(strict_types=1);
header('X-Robots-Tag: noindex, nofollow');
header('Cache-Control: no-store');
$target = "/admin2/?s=acc";
$q = (string)($_SERVER['QUERY_STRING'] ?? '');
if ($q !== '' && strpos($target, '?') !== false) {
    // прокидываем только явно допустимые параметры, чтобы не тащить мусор
    parse_str($q, $qq);
    $keep = array();
    foreach (array('tab', 'page', 'id') as $k) {
        if (isset($qq[$k]) && is_string($qq[$k])) $keep[$k] = preg_replace('/[^a-zA-Z0-9_\-]/', '', $qq[$k]);
    }
    if (!empty($keep['tab']) && $keep['tab'] !== 'summary') $target = '/admin2/?s=fin_summary';
    if ($keep) $target .= '&' . http_build_query($keep);
}
header('Location: ' . $target, true, 302);
exit;
