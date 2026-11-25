<?php
/**
 * ВикСейл — пакет 72 «Путешествия». ПОДСКАЗКА «откуда / куда»: аэропорты (IATA), вокзалы (код «Экспресс»), города (ядро vs-city, ОКТМО).
 * Быстро: браузер один раз берёт компактный справочник мест (/api/v7/travel?action=places, ≈ 25 КБ gzip, кеш по версии) и ищет у себя (< 5 мс на ввод).
 * Сервер (action=suggest) — запасной путь и для тех, у кого не загрузился справочник. Раскладка («vjcrdf» → «москва»), транслит, опечатка ≤ 1–2 —
 * теми же функциями, что подсказка городов ядра (vscityVariants / vscityPrefDist).
 * Источник мест: data/travel_places.json → таблица vs_travel_place (бот travel_suggest: импорт, популярность по переходам). Коды с chk=1 — СВЕРИТЬ.
 */
declare(strict_types=1);
require_once __DIR__ . '/VsTravel.php';
if (function_exists('vstrPlacesImport')) return;   // уже подключён

/** Импорт data/travel_places.json → vs_travel_place (атомарно: новая таблица → RENAME). Возвращает [air, rail]. */
function vstrPlacesImport(string $file): array {
    $j = json_decode((string)@file_get_contents($file), true);
    if (!is_array($j) || empty($j['air']) || empty($j['rail'])) throw new RuntimeException('PLACES_BAD_FILE');
    $pdo = vstrDb();
    $pdo->exec('DROP TABLE IF EXISTS vs_travel_place_new');
    $pdo->exec('CREATE TABLE vs_travel_place_new LIKE ' . VSTR_T_PL);
    $ins = $pdo->prepare('INSERT IGNORE INTO vs_travel_place_new (kind, code, name, city, region, cc, norm, pop, chk) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)');
    $pop = [];
    foreach (vstrRows('SELECT code, pop FROM ' . VSTR_T_PL) as $r) $pop[$r['code']] = (int)$r['pop'];   // популярность сохраняем
    $n = ['air' => 0, 'rail' => 0];
    foreach (['air', 'rail'] as $k) foreach ($j[$k] as $p) {
        $name = mb_substr((string)($p['n'] ?? ''), 0, 120); $city = mb_substr((string)($p['city'] ?? ''), 0, 80);
        if ($name === '' || $city === '') continue;
        $code = preg_replace('/[^A-Z0-9]/', '', strtoupper((string)($p['c'] ?? '')));
        $norm = vstrNorm($name . ' ' . $city . ' ' . implode(' ', array_map('strval', (array)($p['alt'] ?? []))) . ' ' . $code);
        $ins->execute([$k === 'air' && !empty($p['city_code']) ? 'citycode' : $k, $code, $name, $city, mb_substr((string)($p['reg'] ?? ''), 0, 80), substr((string)($p['cc'] ?? 'RU'), 0, 2),
            mb_substr($norm, 0, 400), $pop[$code] ?? 0, (int)!empty($p['chk'])]);
        $n[$k]++;
    }
    $pdo->exec('RENAME TABLE ' . VSTR_T_PL . ' TO vs_travel_place_old, vs_travel_place_new TO ' . VSTR_T_PL);
    $pdo->exec('DROP TABLE IF EXISTS vs_travel_place_old');
    return $n;
}
/** Компактный справочник для браузера: [[вид, код, название, город, регион, страна, синонимы-норм, популярность], …] + версия. Кеш 1 сутки. */
function vstrPlacesDict(): array {
    return vstrCacheGet('places_dict', 86400, function () {
        $rows = vstrRows('SELECT kind, code, name, city, region, cc, norm, pop FROM ' . VSTR_T_PL . ' ORDER BY pop DESC, id LIMIT 3000');
        $out = array_map(fn($r) => [$r['kind'] === 'rail' ? 'r' : ($r['kind'] === 'citycode' ? 'c' : 'a'), $r['code'], $r['name'], $r['city'], (string)$r['region'], $r['cc'], $r['norm'], (int)$r['pop']], $rows);
        return ['v' => substr(sha1(json_encode($out)), 0, 10), 'p' => $out];
    });
}
/** Серверная подсказка (запасной путь). $mode: air | rail | any. */
function vstrSuggest(string $raw, string $mode = 'any', int $limit = 8): array {
    $raw = mb_substr($raw, 0, 60); $limit = max(1, min(10, $limit));
    $vs = vstrVariants($raw); if (!$vs || mb_strlen(str_replace(' ', '', $vs[0])) < 2) return [];
    $kw = ['air' => "kind IN ('air','citycode')", 'rail' => "kind = 'rail'", 'any' => '1=1'][$mode] ?? '1=1';
    $out = []; $seen = [];
    foreach ($vs as $q) {
        foreach (vstrRows('SELECT kind, code, name, city, region, cc FROM ' . VSTR_T_PL . " WHERE $kw AND (norm LIKE ? OR norm LIKE ?) ORDER BY pop DESC, (kind = 'citycode') DESC LIMIT 20",
            [vstrLike($q) . '%', '% ' . vstrLike($q) . '%']) as $r) {
            $k = $r['kind'] . $r['code'] . $r['name']; if (isset($seen[$k])) continue; $seen[$k] = 1;
            $out[] = ['k' => $r['kind'], 'c' => $r['code'], 'n' => $r['name'], 'city' => $r['city'], 'reg' => (string)$r['region'], 'cc' => $r['cc']];
            if (count($out) >= $limit) return $out;
        }
    }
    if (!$out && function_exists('vscityPrefDist') && mb_strlen($vs[0]) >= 4) {                     // опечатка
        $max = mb_strlen($vs[0]) >= 8 ? 2 : 1; $cand = [];
        foreach (vstrRows('SELECT kind, code, name, city, region, cc, norm FROM ' . VSTR_T_PL . " WHERE $kw AND norm LIKE ? LIMIT 800", [vstrLike(mb_substr($vs[0], 0, 1)) . '%']) as $r) {
            $d = vscityPrefDist($vs[0], (string)$r['norm'], $max); if ($d <= $max) $cand[] = [$d, $r];
        }
        usort($cand, fn($a, $b) => $a[0] <=> $b[0]);
        foreach (array_slice($cand, 0, $limit) as $c) $out[] = ['k' => $c[1]['kind'], 'c' => $c[1]['code'], 'n' => $c[1]['name'], 'city' => $c[1]['city'], 'reg' => (string)$c[1]['region'], 'cc' => $c[1]['cc'], 'typo' => 1];
    }
    return $out;
}
/** Бот «Маршруты»: популярность мест по переходам за 30 дней (для порядка подсказки) и топ направлений для витрины. */
function vstrRoutesRecalc(): array {
    vstrExec('UPDATE ' . VSTR_T_PL . ' SET pop = 0');
    $n = 0;
    foreach (vstrRows('SELECT code, SUM(n) s FROM (SELECT r_from code, n FROM ' . VSTR_T_RD . ' WHERE day >= UTC_DATE() - INTERVAL 30 DAY UNION ALL SELECT r_to, n FROM ' . VSTR_T_RD
        . ' WHERE day >= UTC_DATE() - INTERVAL 30 DAY) x GROUP BY code ORDER BY s DESC LIMIT 2000') as $r) $n += vstrExec('UPDATE ' . VSTR_T_PL . ' SET pop = ? WHERE code = ?', [(int)$r['s'], $r['code']]);
    vstrExec('DELETE FROM ' . VSTR_T_RD . ' WHERE day < UTC_DATE() - INTERVAL 400 DAY');
    vstrExec('DELETE FROM ' . VSTR_T_CA . " WHERE k = SHA1('places_dict')");
    return ['updated' => $n];
}
/** Популярные направления для блока «Куда летят чаще» (без персональных данных). */
function vstrTopRoutes(string $kind, int $limit = 8): array {
    return vstrCacheGet('top:' . $kind, 3600, fn() => vstrRows('SELECT r_from f, r_to t, SUM(n) n FROM ' . VSTR_T_RD . ' WHERE kind = ? AND day >= UTC_DATE() - INTERVAL 30 DAY GROUP BY r_from, r_to ORDER BY n DESC LIMIT ' . max(1, min(20, $limit)), [$kind]));
}

