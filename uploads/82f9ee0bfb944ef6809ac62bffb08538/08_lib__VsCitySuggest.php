<?php
/**
 * ВикСейл — ОБЩИЙ КОМПОНЕНТ «Подсказка городов» v1.1 (17.10.2026), серверная часть. v1.1: все населённые пункты (ФИАС/ГАР, geo_settlements)
 *   с районом и регионом, районы/регионы целиком (geo_areas), уровни (города / + пгт / + сёла), регион по IP офлайн-базой (Sypex Geo).
 *   v1.2: источник — ОКТМО Росстата (cron/oktmo-import.php, атомарная замена таблиц); браузер получает только популярные города (/dict ≈ 1–2 КБ),
 *   поиск — /suggest с 2-й буквы; старый справочник целиком в браузер больше не отдаётся. Ядро ЛК (ставить вместе с js/vs-city.min.js).
 * Используют: api/v7/cities.php (публичный: dict | suggest | near), api/v7/admin-city-suggest.php (пакет 59, настройки),
 *             lk-profile.php (13) /cities — делегирует сюда (patch), любые другие места, где нужен поиск города на сервере.
 * Нормализация ОДИНАКОВА с js (VsCity.norm): нижний регистр, ё→е, дефисы/знаки → пробел, только [a-zа-я0-9 ], один пробел.
 * БЕЗОПАСНОСТЬ: только подготовленные запросы; имена таблиц/колонок — константы ниже (АДАПТЕР); пользовательский ввод режется до 60 символов
 * и нормализуется до [a-zа-я0-9 ]; % и _ в LIKE экранируются; ошибки — в журнал сервера, наружу — только код.
 * АДАПТЕР (этап 0 протокола): таблица городов сайта. В пакете 59 (VsDashKit) — geo_cities (id, name, region, country_id, slug, lat, lng, timezone, sort, status);
 * в пакетах 13 и SEO встречается имя `cities` — сверить на сайте и поправить ТОЛЬКО константы ниже.
 */
declare(strict_types=1);
if (!function_exists('vscityNorm')) {

if (!defined('VSCITY_T'))       define('VSCITY_T', 'geo_cities');              // АДАПТЕР: таблица городов
if (!defined('VSCITY_T_WORDS')) define('VSCITY_T_WORDS', 'geo_city_words');    // слова названий (для «дону» → Ростов-на-Дону), sql/city_suggest_install.sql
if (!defined('VSCITY_T_SYN'))   define('VSCITY_T_SYN', 'vs_city_synonyms');    // синонимы из админки
if (!defined('VSCITY_T_CFG'))   define('VSCITY_T_CFG', 'vs_city_suggest_cfg'); // настройки (ключ → значение)
if (!defined('VSCITY_T_SETTL')) define('VSCITY_T_SETTL', 'geo_settlements');  // все населённые пункты (импорт ФИАС/ГАР, cron/gar-import.php)
if (!defined('VSCITY_T_AREAS')) define('VSCITY_T_AREAS', 'geo_areas');        // регионы и районы/округа (ГАР, уровни 1 и 3)
if (!defined('VSCITY_T_SWORDS')) define('VSCITY_T_SWORDS', 'geo_settlement_words');
if (!defined('VSCITY_SXGEO'))   define('VSCITY_SXGEO', rtrim((string)(getenv('VS_GEO_DIR') ?: dirname((string)($_SERVER['DOCUMENT_ROOT'] ?? __DIR__)) . '/geo-data'), '/\\'));   // АДАПТЕР: SxGeo.php + SxGeoCity.dat вне веб-корня
if (!defined('VSCITY_ACTIVE'))  define('VSCITY_ACTIVE', 'status = 1');  // АДАПТЕР: условие «город показывается»
if (!defined('VSCITY_DICT_MAX')) define('VSCITY_DICT_MAX', 5000);             // больше — браузер ищет через suggest (mode:'server')
if (!defined('VSCITY_CACHE'))   define('VSCITY_CACHE', rtrim((string)(getenv('VS_CACHE_DIR') ?: sys_get_temp_dir()), '/\\') . '/vs_city');   // АДАПТЕР: папка кэша вне веб-корня

/** Нормализация (как VsCity.norm в js). */
function vscityNorm(string $s): string {
    $s = mb_strtolower(mb_substr($s, 0, 80, 'UTF-8'), 'UTF-8');
    $s = str_replace('ё', 'е', $s);
    $s = preg_replace('/[\x{2010}-\x{2015}\-_.,()«»"\'’\/\\\\]+/u', ' ', $s) ?? '';
    $s = preg_replace('/[^a-zа-я0-9 ]+/u', '', $s) ?? '';
    return trim(preg_replace('/\s+/u', ' ', $s) ?? '');
}
/** Латинская раскладка → русская («vjc» → «мос»). */
function vscityLayout(string $s): string {
    static $m = null;
    if ($m === null) { $en = "qwertyuiop[]asdfghjkl;'zxcvbnm,.`"; $ru = 'йцукенгшщзхъфывапролджэячсмитьбюё'; $m = [];
        for ($i = 0, $n = strlen($en); $i < $n; $i++) $m[$en[$i]] = mb_substr($ru, $i, 1, 'UTF-8');
        $m += ['{' => 'х', '}' => 'ъ', ':' => 'ж', '"' => 'э', '<' => 'б', '>' => 'ю', '~' => 'ё']; }
    return strtr(mb_strtolower($s, 'UTF-8'), $m);
}
/** Транслит («moskva» → «москва»). */
function vscityTranslit(string $s): string {
    return strtr(mb_strtolower($s, 'UTF-8'), ['shch' => 'щ', 'sch' => 'щ', 'yo' => 'е', 'zh' => 'ж', 'kh' => 'х', 'ts' => 'ц', 'ch' => 'ч', 'sh' => 'ш', 'yu' => 'ю', 'ya' => 'я',
        'iy' => 'ий', 'yy' => 'ый', 'ye' => 'е', 'a' => 'а', 'b' => 'б', 'v' => 'в', 'g' => 'г', 'd' => 'д', 'e' => 'е', 'z' => 'з', 'i' => 'и', 'y' => 'ы', 'k' => 'к', 'l' => 'л',
        'm' => 'м', 'n' => 'н', 'o' => 'о', 'p' => 'п', 'r' => 'р', 's' => 'с', 't' => 'т', 'u' => 'у', 'f' => 'ф', 'h' => 'х', 'c' => 'к', 'w' => 'в', 'x' => 'кс', 'j' => 'й', 'q' => 'к']);
}
/** Варианты запроса (как набран; латиница → раскладка и транслит). */
function vscityVariants(string $raw): array {
    $raw = mb_substr($raw, 0, 60, 'UTF-8'); $v = [];
    if (preg_match('/[a-z\[\];\',.`{}:"<>~]/i', $raw)) {
        if (preg_match('/[а-яё]/iu', $raw)) $v[] = vscityNorm($raw);
        if (vscityOpt('layout')) $v[] = vscityNorm(vscityLayout($raw));
        $v[] = vscityNorm(vscityTranslit($raw));
    } else $v[] = vscityNorm($raw);
    return array_values(array_unique(array_filter($v, fn($x) => $x !== '')));
}
function vscityLike(string $s): string { return addcslashes($s, '%_\\'); }

/* ---------- настройки (админка 59 → «Справочники → Города → Подсказка городов») ---------- */
function vscityCfg(bool $fresh = false): array {
    static $c = null; if ($c !== null && !$fresh) return $c;
    $c = ['on' => 1, 'layout' => 1, 'typo' => 1, 'recent' => 1, 'limit' => 10, 'geo' => 1, 'levels' => 3, 'geoip' => 1];
    try {
        foreach (db()->query('SELECT k, v FROM ' . VSCITY_T_CFG)->fetchAll(PDO::FETCH_KEY_PAIR) as $k => $v) if (array_key_exists($k, $c)) $c[$k] = (int)$v;
    } catch (Throwable $e) { error_log('vscity cfg: ' . $e->getMessage()); }
    $c['limit'] = max(5, min(12, $c['limit'])); $c['levels'] = max(1, min(3, $c['levels']));
    return $c;
}
function vscityOpt(string $k): int { return (int)(vscityCfg()[$k] ?? 0); }

/* ---------- справочник целиком (браузер ищет сам, ≤ 5 мс) ---------- */
function vscityDict(): array {
    /* v1.2 (17.10, решение Игоря «сайт максимально лёгкий»): в браузер НЕ отдаём справочник. Только популярные города (для пустого поля),
       настройки и версию — ≈ 1–2 КБ. Поиск — GET /suggest с 2-й буквы (ответ до 12 строк, ≈ 1–2 КБ), повторные запросы — из памяти браузера. */
    $f = VSCITY_CACHE . '/dict_geo2.json';
    if (is_file($f) && filemtime($f) > time() - 3600) { $d = json_decode((string)file_get_contents($f), true); if (is_array($d)) return $d; }
    $pdo = db(); $cfg = vscityCfg(); $C = []; $top = [];
    $st = $pdo->query('SELECT id, name, region, population, lat, lng FROM ' . VSCITY_T . ' WHERE ' . VSCITY_ACTIVE . ' AND suggest_off = 0' . vscityRoffSql('region') . ' ORDER BY (suggest_rank IS NULL), suggest_rank, population DESC, id LIMIT 30');
    foreach ($st as $r) {
        $C[] = [(int)$r['id'], (string)$r['name'], (string)($r['region'] ?? ''), (int)$r['population'], $r['lat'] !== null ? round((float)$r['lat'], 2) : null, $r['lng'] !== null ? round((float)$r['lng'], 2) : null, 'г', -1];
        $top[] = (int)$r['id'];
    }
    $d = ['mode' => 'server', 'r' => [], 'd' => [], 'c' => $C, 'top' => $top, 'syn' => [], 'opt' => vscityOptOut($cfg), 'roff' => vscityRoff()];   // синонимы и опечатки — на сервере
    $d['v'] = substr(hash('sha256', json_encode($d, JSON_UNESCAPED_UNICODE)), 0, 16);
    vscityPut($f, $d);
    return $d;
}
function vscityPut(string $f, array $d): void {
    if (!is_dir(dirname($f))) @mkdir(dirname($f), 0700, true);
    $tmp = $f . '.' . bin2hex(random_bytes(4));
    if (@file_put_contents($tmp, json_encode($d, JSON_UNESCAPED_UNICODE)) !== false) @rename($tmp, $f); else @unlink($tmp);
}
/** Сбросить кэш (после правки справочника «Города» или настроек подсказки). Вызывать из админки 59 после save/act в разделе cities. */
function vscityFlush(): void { foreach ((array)glob(VSCITY_CACHE . '/*.json') as $f) @unlink((string)$f); }

/* ---------- поиск на сервере (если городов > 5000 или справочник не загрузился) ---------- */
function vscitySuggest(string $raw, int $limit = 10, int $lv = 0, string $near = ''): array {
    $limit = max(1, min(12, $limit));
    if (mb_strlen(str_replace(' ', '', vscityNorm($raw)), 'UTF-8') < 2 && !preg_match('/[a-z]/i', $raw)) return [];   // с 2-й буквы (лёгкость и защита БД)
    if (vscitySettlOn()) return vscitySuggestSettl($raw, $limit, $lv ?: vscityOpt('levels'), $near);
    $vs = vscityVariants($raw); if (!$vs) return [];
    $key = implode('|', $vs);
    $cf = VSCITY_CACHE . '/q_geo2_' . substr(hash('sha256', $key . '|' . $limit), 0, 24) . '.json';
    $short = mb_strlen($vs[0], 'UTF-8') <= 3;                                                   // кэш популярных коротких запросов («д», «ду», «мос») — 1 час
    if ($short && is_file($cf) && filemtime($cf) > time() - 3600) { $d = json_decode((string)file_get_contents($cf), true); if (is_array($d)) return $d; }
    $pdo = db(); $out = []; $seen = [];
    $cols = 'c.id, c.name, c.region, c.population';
    $order = ' ORDER BY (c.suggest_rank IS NULL), c.suggest_rank, c.population DESC, c.name LIMIT ' . $limit;   // $limit — целое из кода
    $add = function (array $rows, string $how) use (&$out, &$seen, $limit) {
        foreach ($rows as $r) { $id = (int)$r['id']; if (isset($seen[$id]) || count($out) >= $limit) continue; $seen[$id] = 1;
            $out[] = ['id' => $id, 'name' => (string)$r['name'], 'region' => (string)($r['region'] ?? ''), 'pop' => (int)$r['population'], 'how' => $how]; }
    };
    $base = ' FROM ' . VSCITY_T . ' c WHERE c.' . VSCITY_ACTIVE . ' AND c.suggest_off = 0' . vscityRoffSql('c.region');
    foreach ($vs as $q) {
        $st = $pdo->prepare('SELECT ' . $cols . ' FROM ' . VSCITY_T_SYN . ' s JOIN ' . VSCITY_T . ' c ON c.id = s.city_id WHERE s.alias_norm LIKE ? AND c.' . VSCITY_ACTIVE . ' AND c.suggest_off = 0' . vscityRoffSql('c.region') . ' LIMIT 3');
        $st->execute([vscityLike($q) . (mb_strlen($q, 'UTF-8') >= 2 ? '%' : '')]); $add($st->fetchAll(PDO::FETCH_ASSOC), 'syn');
        $st = $pdo->prepare('SELECT ' . $cols . $base . ' AND c.name_norm LIKE ?' . $order);       // индекс idx_city_norm
        $st->execute([vscityLike($q) . '%']); $add($st->fetchAll(PDO::FETCH_ASSOC), 'start');
        if (count($out) < $limit) {                                                                  // начало любого слова: индекс по geo_city_words.word
            $w = explode(' ', $q);
            $st = $pdo->prepare('SELECT ' . $cols . ' FROM ' . VSCITY_T_WORDS . ' w JOIN ' . VSCITY_T . ' c ON c.id = w.city_id WHERE w.word LIKE ? AND c.' . VSCITY_ACTIVE . ' AND c.suggest_off = 0' . vscityRoffSql('c.region') . ' GROUP BY c.id' . $order);
            $st->execute([vscityLike(end($w)) . '%']);
            $rows = $st->fetchAll(PDO::FETCH_ASSOC);
            if (count($w) > 1) $rows = array_values(array_filter($rows, function ($r) use ($w) { $k = ' ' . vscityNorm((string)$r['name']) . ' ' . vscityNorm((string)$r['region']);
                foreach ($w as $t) if (mb_strpos($k, ' ' . $t, 0, 'UTF-8') === false) return false; return true; }));
            $add($rows, 'word');
        }
    }
    if (!$out && vscityOpt('typo') && mb_strlen($vs[0], 'UTF-8') >= 4) {                           // опечатка: кандидаты по первой букве, расстояние в PHP
        $q = $vs[0]; $max = mb_strlen(str_replace(' ', '', $q), 'UTF-8') >= 8 ? 2 : 1;
        $st = $pdo->prepare('SELECT ' . $cols . ', c.name_norm' . $base . ' AND c.name_norm LIKE ? LIMIT 2000');
        $st->execute([vscityLike(mb_substr($q, 0, 1, 'UTF-8')) . '%']);
        $cand = [];
        foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) { $d = vscityPrefDist($q, (string)$r['name_norm'], $max); if ($d <= $max) $cand[] = [$d, -(int)$r['population'], $r]; }
        usort($cand, fn($a, $b) => $a[0] <=> $b[0] ?: $a[1] <=> $b[1]);
        $add(array_column(array_slice($cand, 0, $limit), 2), 'typo');
    }
    if ($short) vscityPut($cf, $out);
    return $out;
}
/** Опечатка в начале: расстояние Дамерау до начала названия той же длины (±1). */
function vscityPrefDist(string $q, string $k, int $max): int {
    $a = preg_split('//u', $q, -1, PREG_SPLIT_NO_EMPTY); $best = $max + 1; $L = count($a);
    $kk = preg_split('//u', $k, -1, PREG_SPLIT_NO_EMPTY);
    for ($l = max(1, $L - 1); $l <= $L + 1; $l++) {
        $b = array_slice($kk, 0, $l); $lb = count($b); $d = [];
        for ($i = 0; $i <= $L; $i++) $d[$i][0] = $i;
        for ($j = 0; $j <= $lb; $j++) $d[0][$j] = $j;
        for ($i = 1; $i <= $L; $i++) for ($j = 1; $j <= $lb; $j++) {
            $c = $a[$i - 1] === $b[$j - 1] ? 0 : 1;
            $d[$i][$j] = min($d[$i - 1][$j] + 1, $d[$i][$j - 1] + 1, $d[$i - 1][$j - 1] + $c);
            if ($i > 1 && $j > 1 && $a[$i - 1] === $b[$j - 2] && $a[$i - 2] === $b[$j - 1]) $d[$i][$j] = min($d[$i][$j], $d[$i - 2][$j - 2] + 1);
        }
        $best = min($best, $d[$L][$lb]);
    }
    return $best;
}
/** Ближайший город к точке (только по нажатию «Определить автоматически»; точка округлена браузером до 0,1°, не хранится). */
function vscityNear(float $lat, float $lng): ?array {
    if ($lat < 41 || $lat > 82 || $lng < 19 || $lng > 191) return null;
    $st = db()->prepare('SELECT id, name, region, lat, lng FROM ' . VSCITY_T . ' WHERE ' . VSCITY_ACTIVE . ' AND suggest_off = 0' . vscityRoffSql('region') . ' AND lat BETWEEN ? AND ? AND lng BETWEEN ? AND ? LIMIT 500');
    $st->execute([$lat - 1.5, $lat + 1.5, $lng - 3, $lng + 3]);
    $best = null; $bd = INF; $cos = cos(deg2rad($lat));
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) { $dx = ((float)$r['lng'] - $lng) * $cos; $dy = (float)$r['lat'] - $lat; $d = $dx * $dx + $dy * $dy; if ($d < $bd) { $bd = $d; $best = $r; } }
    return $best ? ['id' => (int)$best['id'], 'name' => (string)$best['name'], 'region' => (string)($best['region'] ?? '')] : null;
}
/** Пересобрать name_norm и слова (после установки SQL и после каждой правки города в админке — вызывает vscityReindex($id)). */
function vscityReindex(?int $id = null): int {
    $pdo = db(); $n = 0;
    $st = $id ? $pdo->prepare('SELECT id, name FROM ' . VSCITY_T . ' WHERE id = ?') : $pdo->prepare('SELECT id, name FROM ' . VSCITY_T);
    $st->execute($id ? [$id] : []);
    $up = $pdo->prepare('UPDATE ' . VSCITY_T . ' SET name_norm = ? WHERE id = ?');
    $del = $pdo->prepare('DELETE FROM ' . VSCITY_T_WORDS . ' WHERE city_id = ?');
    $ins = $pdo->prepare('INSERT IGNORE INTO ' . VSCITY_T_WORDS . ' (word, city_id) VALUES (?, ?)');
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $k = vscityNorm((string)$r['name']); $cid = (int)$r['id'];
        $up->execute([$k, $cid]); $del->execute([$cid]);
        foreach (array_slice(explode(' ', $k), 1) as $w) if ($w !== '') $ins->execute([mb_substr($w, 0, 80, 'UTF-8'), $cid]);   // первое слово ищется по name_norm
        $n++;
    }
    vscityFlush();
    return $n;
}


/* ===================== v1.1: населённые пункты, районы, регион по IP ===================== */
function vscityOptOut(array $cfg): array {
    return ['on' => $cfg['on'], 'layout' => $cfg['layout'], 'typo' => $cfg['typo'], 'recent' => $cfg['recent'], 'limit' => $cfg['limit'], 'levels' => $cfg['levels'], 'geoip' => $cfg['geoip']];
}
/** Импорт ГАР уже выполнен (в geo_settlements есть строки). До импорта всё работает по geo_cities, как в v1.0. */
function vscitySettlOn(): bool {
    static $on = null; if ($on !== null) return $on;
    try { $on = (bool)db()->query('SELECT 1 FROM ' . VSCITY_T_SETTL . ' LIMIT 1')->fetchColumn(); } catch (Throwable $e) { $on = false; }
    return $on;
}
/** Короткий тип для показа: г, пгт, пос, с, д, ст-ца, х, аул (в таблице хранится уже коротко — см. vscityTypeShort в импорте). */
function vscityLevelOf(string $t): int { return $t === 'г' ? 1 : ($t === 'пгт' ? 2 : 3); }
/** Справочник для браузера: города и пгт (≈ 2,3 тыс.) + районы; сёла и деревни — через suggest. */
function vscityDictSettlUnused(): array {   // v1.1 (справочник городов и пгт в браузер) — не используется с v1.2, оставлено для отката
    $pdo = db(); $cfg = vscityCfg();
    $R = []; $ri = []; $DL = []; $di = []; $C = [];
    $reg = function (string $r) use (&$R, &$ri) { if (!isset($ri[$r])) { $ri[$r] = count($R); $R[] = $r; } return $ri[$r]; };
    foreach ($pdo->query("SELECT a.id, a.name_show, p.name_show AS region FROM " . VSCITY_T_AREAS . " a JOIN " . VSCITY_T_AREAS . " p ON p.id = a.parent_id WHERE a.kind = 'district' AND a.suggest_off = 0 ORDER BY a.id") as $a) {
        $di[(int)$a['id']] = count($DL); $DL[] = [(string)$a['name_show'], $reg((string)$a['region'])];
    }
    $lv = min(2, (int)$cfg['levels']);
    $st = $pdo->prepare("SELECT s.id, s.city_id, s.name, s.type_short, s.region_name, s.district_id, s.population, s.lat, s.lng FROM " . VSCITY_T_SETTL . " s
        WHERE s.status = 'active' AND s.suggest_off = 0 AND s.level <= ? ORDER BY s.name");
    $st->execute([$lv]);
    foreach ($st as $r) {
        $id = $r['city_id'] ? (int)$r['city_id'] : 's' . (int)$r['id'];   // город, связанный с geo_cities, — id города (как у объявлений); иначе s<id пункта>
        $row = [$id, (string)$r['name'], $reg((string)$r['region_name']), (int)$r['population'],
            $r['lat'] !== null ? round((float)$r['lat'], 2) : null, $r['lng'] !== null ? round((float)$r['lng'], 2) : null,
            (string)$r['type_short'], isset($di[(int)$r['district_id']]) ? $di[(int)$r['district_id']] : -1];
        $C[] = $row;
    }
    $top = array_map('intval', $pdo->query('SELECT id FROM ' . VSCITY_T . ' WHERE ' . VSCITY_ACTIVE . ' ORDER BY (suggest_rank IS NULL), suggest_rank, population DESC, id LIMIT 30')->fetchAll(PDO::FETCH_COLUMN));
    $syn = [];
    foreach ($pdo->query('SELECT alias_norm, city_id FROM ' . VSCITY_T_SYN . ' ORDER BY alias_norm LIMIT 500') as $r) $syn[] = [(string)$r['alias_norm'], (int)$r['city_id']];
    $d = ['mode' => count($C) > VSCITY_DICT_MAX ? 'server' : 'hybrid', 'r' => $R, 'd' => $DL, 'c' => count($C) > VSCITY_DICT_MAX ? [] : $C, 'top' => $top, 'syn' => $syn, 'opt' => vscityOptOut($cfg)];
    $d['v'] = substr(hash('sha256', json_encode($d, JSON_UNESCAPED_UNICODE)), 0, 16);
    return $d;
}
/** Поиск по всем пунктам: начало названия, начало слова, «ивановка березовский» (название + район/регион), районы целиком.
    $lv — уровни (1 города, 2 + пгт, 3 + сёла); $near — регион последнего выбора человека (поднимается выше). */
function vscitySuggestSettl(string $raw, int $limit, int $lv, string $near): array {
    $vs = vscityVariants($raw); if (!$vs) return [];
    $lv = max(1, min(3, $lv, vscityOpt('levels'))); $near = mb_substr(vslText($near, 60), 0, 60, 'UTF-8');
    $stop = ['р', 'н', 'рн', 'район', 'района', 'округ', 'мо', 'мун', 'го', 'о', 'обл', 'область', 'край', 'респ', 'республика', 'пгт', 'пос', 'поселок', 'п', 'с', 'село', 'д', 'деревня', 'ст', 'ца', 'станица', 'х', 'хутор', 'г', 'город', 'весь', 'вся'];
    $key = implode('|', $vs) . '|' . $limit . '|' . $lv . '|' . $near;
    $cf = VSCITY_CACHE . '/s_geo2_' . substr(hash('sha256', $key), 0, 24) . '.json';
    $short = mb_strlen($vs[0], 'UTF-8') <= 3;
    if ($short && is_file($cf) && filemtime($cf) > time() - 3600) { $d = json_decode((string)file_get_contents($cf), true); if (is_array($d)) return $d; }
    $pdo = db(); $out = []; $seen = [];
    $cols = "s.id, s.city_id, s.name, s.type_short, s.region_name, s.population, a.name_show AS district";
    $from = " FROM " . VSCITY_T_SETTL . " s LEFT JOIN " . VSCITY_T_AREAS . " a ON a.id = s.district_id WHERE s.status = 'active' AND s.suggest_off = 0" . vscityMappedVisible('s') . vscityRoffSql('s.region_name') . " AND s.level <= ?";
    $order = " ORDER BY (s.region_name = ?) DESC, s.level, s.population DESC, s.name LIMIT " . (int)$limit;   // ближе к выбранному региону, крупнее
    $add = function (array $rows, string $how) use (&$out, &$seen, $limit) {
        foreach ($rows as $r) {
            $k = isset($r['kind']) ? $r['kind'] . $r['id'] : 's' . $r['id']; if (isset($seen[$k]) || count($out) >= $limit) continue; $seen[$k] = 1;
            if (isset($r['kind'])) { $out[] = ['id' => ($r['kind'] === 'region' ? 'r' : 'd') . (int)$r['id'], 'kind' => $r['kind'], 'name' => (string)$r['name_show'], 'region' => (string)($r['region'] ?? ''), 'how' => 'area']; continue; }
            $out[] = ['id' => $r['city_id'] ? (int)$r['city_id'] : 's' . (int)$r['id'], 'name' => (string)$r['name'], 'type' => (string)$r['type_short'], 'district' => (string)($r['district'] ?? ''),
                'region' => (string)$r['region_name'], 'pop' => (int)$r['population'], 'how' => $how];
        }
    };
    foreach ($vs as $q) {
        $all = explode(' ', $q); $toks = array_values(array_filter($all, fn($w) => !in_array($w, $stop, true)));
        if (!$toks || count($all) === 1) $toks = $all;
        $wantArea = (bool)array_intersect($all, ['район', 'района', 'рн', 'округ', 'мо', 'го']);
        $q1 = implode(' ', $toks);
        if (!$wantArea) {
            $st = $pdo->prepare('SELECT ' . $cols . $from . ' AND s.name_norm LIKE ?' . $order);                 // индекс idx_settl_norm
            $st->execute([$lv, vscityLike($q1) . '%', $near]); $add($st->fetchAll(PDO::FETCH_ASSOC), 'start');
        }
        if (count($toks) > 1 && count($out) < $limit) {                                                            // «ивановка березовский»: название + район (или регион)
            $st = $pdo->prepare('SELECT ' . $cols . $from . ' AND s.name_norm LIKE ? AND (a.name_norm LIKE ? OR s.region_norm LIKE ?)' . $order);
            $st->execute([$lv, vscityLike($toks[0]) . '%', vscityLike($toks[1]) . '%', '%' . vscityLike($toks[1]) . '%', $near]); $add($st->fetchAll(PDO::FETCH_ASSOC), 'words');
        }
        if (mb_strlen($toks[0], 'UTF-8') >= 3 && count($out) < $limit) {                                       // район / регион целиком
            $st = $pdo->prepare("SELECT a.id, a.kind, a.name_show, p.name_show AS region FROM " . VSCITY_T_AREAS . " a LEFT JOIN " . VSCITY_T_AREAS . " p ON p.id = a.parent_id
                WHERE a.suggest_off = 0" . vscityRoffSql('a.name_show') . vscityRoffSql('p.name_show', true) . " AND a.name_norm LIKE ? ORDER BY a.kind = 'district' DESC, (p.name_show = ?) DESC, a.name_show LIMIT 4");
            $st->execute([vscityLike($toks[0]) . '%', $near]); $areas = $st->fetchAll(PDO::FETCH_ASSOC);
            $add($areas, 'area');
            foreach ($areas as $ar) if ($ar['kind'] === 'district' && count($out) < $limit) {                    // и пункты этого района
                $st = $pdo->prepare('SELECT ' . $cols . $from . ' AND s.district_id = ? ORDER BY s.level, s.population DESC LIMIT ' . (int)$limit);
                $st->execute([$lv, (int)$ar['id']]); $add($st->fetchAll(PDO::FETCH_ASSOC), 'dist');
            }
        }
        if (count($out) < $limit && !$wantArea) {                                                                   // начало слова: «дону»
            $st = $pdo->prepare('SELECT ' . $cols . ' FROM ' . VSCITY_T_SWORDS . ' w JOIN ' . VSCITY_T_SETTL . ' s ON s.id = w.settl_id LEFT JOIN ' . VSCITY_T_AREAS . " a ON a.id = s.district_id
                WHERE w.word LIKE ? AND s.status = 'active' AND s.suggest_off = 0" . vscityMappedVisible('s') . vscityRoffSql('s.region_name') . " AND s.level <= ?" . $order);
            $st->execute([vscityLike(end($toks)) . '%', $lv, $near]); $add($st->fetchAll(PDO::FETCH_ASSOC), 'word');
        }
    }
    if (!$out && vscityOpt('typo') && mb_strlen($vs[0], 'UTF-8') >= 4) {                                     // опечатка: кандидаты на ту же первую букву среди городов и пгт
        $q = $vs[0]; $max = mb_strlen(str_replace(' ', '', $q), 'UTF-8') >= 8 ? 2 : 1;
        $st = $pdo->prepare('SELECT ' . $cols . ', s.name_norm' . $from . ' AND s.level <= 2 AND s.name_norm LIKE ? LIMIT 3000');
        $st->execute([$lv, vscityLike(mb_substr($q, 0, 1, 'UTF-8')) . '%']);
        $cand = [];
        foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) { $d = vscityPrefDist($q, (string)$r['name_norm'], $max); if ($d <= $max) $cand[] = [$d, -(int)$r['population'], $r]; }
        usort($cand, fn($a, $b) => $a[0] <=> $b[0] ?: $a[1] <=> $b[1]);
        $add(array_column(array_slice($cand, 0, $limit), 2), 'typo');
    }
    if ($short) vscityPut($cf, $out);
    return $out;
}
/**
 * Регион/город по IP — ОФЛАЙН-база Sypex Geo City (SxGeo.php + SxGeoCity.dat в VSCITY_SXGEO, вне веб-корня; обновление — cron/geoip-update.php).
 * Без внешних запросов; IP не сохраняется (ни в БД, ни в журналах этой функции). Нет базы / не определилось / заграница → null (плашки нет).
 * Ответ сводится к нашему справочнику: пункт с тем же названием в том же регионе (geo_settlements, иначе geo_cities); не нашли — только регион.
 */
function vscityWhere(string $ip): ?array {
    if (!vscityOpt('geoip') || !filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE)) return null;
    $lib = VSCITY_SXGEO . '/SxGeo.php'; $dat = VSCITY_SXGEO . '/SxGeoCity.dat';
    if (!is_file($lib) || !is_file($dat)) return null;
    require_once $lib;
    try { $g = new SxGeo($dat, SXGEO_BATCH | SXGEO_MEMORY); $r = $g->getCityFull($ip); } catch (Throwable $e) { error_log('vscity where: ' . $e->getMessage()); return null; }
    if (!is_array($r) || ($r['country']['iso'] ?? '') !== 'RU') return null;
    $city = (string)($r['city']['name_ru'] ?? ''); $region = (string)($r['region']['name_ru'] ?? '');
    if ($region === '') return null;
    $region = vscityRegionShort($region);
    if (in_array($region, vscityRoff(), true)) return null;   // регион выключен в админке (нет логистики) — плашки нет, остаётся «Вся Россия»
    $pdo = db();
    if ($city !== '') {
        if (vscitySettlOn()) {
            $st = $pdo->prepare("SELECT s.id, s.city_id, s.name, s.region_name, a.name_show AS district FROM " . VSCITY_T_SETTL . " s LEFT JOIN " . VSCITY_T_AREAS . " a ON a.id = s.district_id
                WHERE s.name_norm = ? AND s.region_name = ? AND s.status = 'active' AND s.suggest_off = 0" . vscityMappedVisible('s') . " ORDER BY s.level, s.population DESC LIMIT 1");
            $st->execute([vscityNorm($city), $region]);
            if ($x = $st->fetch(PDO::FETCH_ASSOC)) return ['id' => $x['city_id'] ? (int)$x['city_id'] : 's' . (int)$x['id'], 'name' => (string)$x['name'], 'region' => (string)$x['region_name'], 'district' => (string)($x['district'] ?? '')];
        }
        $st = $pdo->prepare('SELECT id, name, region FROM ' . VSCITY_T . ' WHERE name_norm = ? AND ' . VSCITY_ACTIVE . ' ORDER BY (region = ?) DESC LIMIT 1');
        $st->execute([vscityNorm($city), $region]);
        if ($x = $st->fetch(PDO::FETCH_ASSOC)) return ['id' => (int)$x['id'], 'name' => (string)$x['name'], 'region' => (string)($x['region'] ?: $region), 'district' => ''];
    }
    return ['id' => 0, 'name' => $region, 'region' => $region, 'district' => '', 'kind' => 'region'];
}
/**
 * 18.10 — «По вашему местоположению», пока базы GeoIP нет (или IP не определился): город из ПРОФИЛЯ, иначе из ПОСЛЕДНЕГО ОБЪЯВЛЕНИЯ.
 * Только для вошедшего; гостю — null. Ничего не пишет, IP не трогает. АДАПТЕР: два запроса ниже — колонки сайта (сверить на этапе 0).
 */
function vscityWhereKnown(): ?array {
    $uid = function_exists('currentUserId') ? (int)(currentUserId() ?? 0) : 0;
    if ($uid <= 0) return null;
    foreach ([['SELECT city_id FROM users WHERE id = ? LIMIT 1','profile'],
        ['SELECT COALESCE(loc_city_id, city_id) FROM ads WHERE user_id = ? AND COALESCE(loc_city_id, city_id) > 0 ORDER BY id DESC LIMIT 1','ads']] as [$sql,$src]) {
        $st=db()->prepare($sql); $st->execute([$uid]); $id=$st->fetchColumn();
        if (!$id) continue;
        $c=vscityResolve((string)$id);
        if ($c) return ['id'=>$c['id'],'name'=>$c['name'],'region'=>$c['region'],'district'=>'','src'=>$src];
    }
    return null;
}
/** «Красноярский край» → как в справочнике; «Республика Татарстан» → «Респ. Татарстан»; «… область» → «… обл.»; «… автономный округ» → «… АО». */
function vscityRegionShort(string $r): string {
    $r = trim($r);
    $r = preg_replace('/^Республика\s+(.+)$/u', 'Респ. $1', $r) ?? $r;
    $r = preg_replace('/\s+область$/u', ' обл.', $r) ?? $r;
    $r = preg_replace('/\s+автономный округ(\s*[—-].*)?$/u', ' АО', $r) ?? $r;
    return str_replace(['Город ', 'г. '], '', $r);
}


/* ===================== v1.3 (18.10): регионы, выключенные в админке ===================== */
/** Решение Игоря 18.10: Крым, Севастополь, ДНР, ЛНР, Запорожская и Херсонская обл. — данные в базе, но временно ВЫКЛЮЧЕНЫ (нет логистики/сервисов).
    Список хранится в vs_city_suggest_cfg (k = 'roff', JSON-массив названий регионов как в geo_cities.region); меняют Владелец и Бухгалтер в админке 59
    («Справочники → Города → Регионы») или командой боту «Подключить регионы…». Выключенный регион: его пункты не предлагаются в подсказке, подаче,
    доставке, «Определить автоматически» и плашке «Ваш город»; существующие объявления не трогаются. Включили — появляются сразу (кэш сбрасывается). */
if (!defined('VSCITY_ROFF_DEFAULT')) define('VSCITY_ROFF_DEFAULT', ['Респ. Крым', 'Севастополь', 'Донецкая Народная Респ.', 'Луганская Народная Респ.', 'Запорожская обл.', 'Херсонская обл.']);
function vscityRoff(bool $fresh = false): array {
    static $r = null; if ($r !== null && !$fresh) return $r;
    $r = VSCITY_ROFF_DEFAULT;
    try {
        $st = db()->prepare('SELECT v FROM ' . VSCITY_T_CFG . ' WHERE k = ?'); $st->execute(['roff']); $v = $st->fetchColumn();
        if ($v !== false) { $a = json_decode((string)$v, true); $r = is_array($a) ? array_values(array_filter($a, 'is_string')) : VSCITY_ROFF_DEFAULT; }
    } catch (Throwable $e) { error_log('vscity roff: ' . $e->getMessage()); }
    return $r;
}
/** « AND <колонка> NOT IN ('…')» — значения экранирует PDO::quote (названия берутся только из списка админки, проверенного по справочнику). */
function vscityRoffSql(string $col, bool $nullable = false): string {
    $r = vscityRoff(); if (!$r) return '';
    if (!preg_match('/^[a-z_]+(\.[a-z_]+)?$/', $col)) return '';
    $pdo = db(); $in = implode(', ', array_map(fn($x) => $pdo->quote($x), $r));
    return $nullable ? " AND ($col IS NULL OR $col NOT IN ($in))" : " AND $col NOT IN ($in)";
}
/** Все регионы справочника (для блока «Регионы» админки). */
function vscityRegions(): array {
    $pdo = db();
    try { if (vscitySettlOn()) return array_map('strval', $pdo->query("SELECT name_show FROM " . VSCITY_T_AREAS . " WHERE kind = 'region' ORDER BY name_show")->fetchAll(PDO::FETCH_COLUMN)); } catch (Throwable $e) { }
    return array_values(array_filter(array_map('strval', $pdo->query('SELECT DISTINCT region FROM ' . VSCITY_T . " WHERE region IS NOT NULL AND region <> '' ORDER BY region")->fetchAll(PDO::FETCH_COLUMN))));
}
/** Сохранить список выключенных регионов (только из справочника). Возвращает [было, стало]. */
function vscityRoffSave(array $names, int $by): array {
    $all = vscityRegions(); $new = array_values(array_unique(array_filter($names, fn($x) => is_string($x) && in_array($x, $all, true))));
    sort($new); $old = vscityRoff(true);
    db()->prepare('INSERT INTO ' . VSCITY_T_CFG . ' (k, v, updated_by) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by)')
        ->execute(['roff', json_encode($new, JSON_UNESCAPED_UNICODE), $by]);
    vscityRoff(true); vscityFlush();
    return [$old, $new];
}

/** Managed city IDs are the SAME IDs as legacy cities/ads/users. A hidden
 * managed city must also disappear from the canonical settlement suggestions. */
function vscityMappedVisible(string $alias): string {
    if (!preg_match('/^[a-z]+$/D',$alias)) throw new InvalidArgumentException('Bad city alias');
    return " AND ($alias.city_id IS NULL OR $alias.city_id = 0 OR EXISTS (SELECT 1 FROM geo_cities gc JOIN geo_countries gco ON gco.id=gc.country_id WHERE gc.id=$alias.city_id AND gc.status=1 AND gc.suggest_off=0 AND gco.status='active'))";
}
/** Read-only resolution. Numeric city IDs, s<settlement id>, and legacy unique
 * names are accepted. Regions/districts and ambiguous plain names are not cities. */
function vscityResolve($selection, string $name = ''): ?array {
    if (!is_string($selection) && !is_int($selection) && $selection !== null) return null;
    $selection=(string)($selection??''); $pdo=db(); $row=null;
    if (preg_match('/^[1-9][0-9]{0,9}$/D',$selection) && (float)$selection<=4294967295) {
        $st=$pdo->prepare("SELECT c.id,c.name,COALESCE(c.region,c.region_name,'') region,c.lat,c.lng FROM geo_cities c JOIN cities legacy ON legacy.id=c.id AND legacy.name=c.name JOIN geo_countries g ON g.id=c.country_id WHERE c.id=? AND c.status=1 AND c.suggest_off=0 AND g.status='active'".vscityRoffSql('c.region'));
        $st->execute([(int)$selection]); $r=$st->fetch(PDO::FETCH_ASSOC);
        if ($r) $row=['id'=>(int)$r['id'],'settlement_id'=>null,'name'=>(string)$r['name'],'region'=>(string)$r['region'],'lat'=>$r['lat'],'lng'=>$r['lng']];
    } else {
        $where=''; $params=[];
        if (preg_match('/^s([1-9][0-9]{0,9})$/D',$selection,$m) && (float)$m[1]<=4294967295) { $where='s.id=?'; $params=[(int)$m[1]]; }
        elseif ($selection==='' && vscityNorm($name)!=='') { $where='s.name_norm=?'; $params=[vscityNorm($name)]; }
        else return null;
        $st=$pdo->prepare("SELECT s.id,s.city_id,s.name,s.region_name,s.lat,s.lng FROM geo_settlements s WHERE $where AND s.status='active' AND s.suggest_off=0".vscityMappedVisible('s').vscityRoffSql('s.region_name').' LIMIT 2');
        $st->execute($params); $rows=$st->fetchAll(PDO::FETCH_ASSOC);
        if (count($rows)===1) { $r=$rows[0]; $row=['id'=>$r['city_id']?(int)$r['city_id']:null,'settlement_id'=>(int)$r['id'],'name'=>(string)$r['name'],'region'=>(string)$r['region_name'],'lat'=>$r['lat'],'lng'=>$r['lng']]; }
    }
    if (!$row || ($name!=='' && vscityNorm($name)!==vscityNorm($row['name'])) || mb_strlen($row['name'],'UTF-8')>80) return null;
    $row['lat']=$row['lat']!==null?(float)$row['lat']:null;
    $row['lng']=$row['lng']!==null?(float)$row['lng']:null;
    return $row;
}
/** Link an already verified canonical settlement to legacy business IDs.
 * Caller owns the transaction and commits/rolls back the whole business action.
 * Validation/GET/check must NEVER call this function. */
function vscityBindSettlement(int $settlementId, int $newStatus = 1): int {
    $pdo=db(); if (!$pdo->inTransaction()) throw new LogicException('City binding requires the caller transaction');
    if ($settlementId<1 || !in_array($newStatus,[0,1],true)) throw new InvalidArgumentException('Bad city binding');
    $st=$pdo->prepare('SELECT id,city_id,name,region_name,status,suggest_off,population,lat,lng FROM geo_settlements WHERE id=? FOR UPDATE');
    $st->execute([$settlementId]); $s=$st->fetch(PDO::FETCH_ASSOC);
    if (!$s || $s['status']!=='active' || (int)$s['suggest_off']!==0 || in_array((string)$s['region_name'],vscityRoff(),true) || mb_strlen((string)$s['name'],'UTF-8')>80) throw new DomainException('CITY_UNAVAILABLE');
    if ($s['city_id']) {
        $st=$pdo->prepare('SELECT c.id,c.status,c.suggest_off,legacy.name FROM geo_cities c JOIN cities legacy ON legacy.id=c.id JOIN geo_countries country ON country.id=c.country_id AND country.status=\'active\' WHERE c.id=? FOR UPDATE');
        $st->execute([(int)$s['city_id']]); $c=$st->fetch(PDO::FETCH_ASSOC);
        if (!$c || (int)$c['status']!==1 || (int)$c['suggest_off']!==0 || $c['name']!==$s['name']) throw new DomainException('CITY_UNAVAILABLE');
        if ($newStatus===0) throw new DomainException('CITY_EXISTS');
        return (int)$c['id'];
    }
    $st=$pdo->prepare("SELECT id FROM geo_countries WHERE iso2='RU' AND status='active' FOR UPDATE"); $st->execute();
    $countries=$st->fetchAll(PDO::FETCH_COLUMN); if(count($countries)!==1)throw new DomainException('COUNTRY_UNAVAILABLE');
    $pdo->prepare('INSERT INTO cities (name,region_name,lat,lng) VALUES (?,?,?,?)')->execute([$s['name'],$s['region_name'],$s['lat'],$s['lng']]);
    $id=(int)$pdo->lastInsertId(); if($id<1)throw new PDOException('Missing city ID');
    $pdo->prepare('UPDATE cities SET slug=? WHERE id=?')->execute(['city-'.$id,$id]);
    $norm=vscityNorm((string)$s['name']);
    $pdo->prepare('INSERT INTO geo_cities (id,name,region,region_name,country_id,status,name_norm,population,lat,lng) VALUES (?,?,?,?,?,?,?,?,?,?)')
        ->execute([$id,$s['name'],$s['region_name'],$s['region_name'],(int)$countries[0],$newStatus,$norm,(int)$s['population'],$s['lat'],$s['lng']]);
    $pdo->prepare('UPDATE geo_settlements SET city_id=? WHERE id=?')->execute([$id,$settlementId]);
    $st=$pdo->prepare('INSERT IGNORE INTO geo_city_words (word,city_id) VALUES (?,?)');
    foreach(array_slice(explode(' ',$norm),1) as $word)if($word!=='')$st->execute([$word,$id]);
    return $id;
}

}
