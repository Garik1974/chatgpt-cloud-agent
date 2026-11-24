<?php
/**
 * ВикСейл — «Место на карте»: блок места сделки в форме подачи (/account/add-ad) и правки (/account/edit-ad?id=) объявления. v1.0 (16.10.2026)
 *
 * ДВА РЕЖИМА ФАЙЛА:
 *  1) API (по умолчанию) — маршруты /api/v7/lk/location…:
 *     GET  /api/v7/lk/location/config?mode=goods|services[&listing=ID]  флаги, ключ карты (только если карта включена), города, мои адреса,
 *                                                                      что требуется по категориям; для правки — место этого объявления (только владельцу)
 *     GET  /api/v7/lk/location/districts?city=Норильск                 районы города из справочника сайта
 *     POST /api/v7/lk/location/suggest  {q, city}                       подсказки адреса (Яндекс Геосаджест — запрос делает СЕРВЕР)
 *     POST /api/v7/lk/location/reverse  {lat, lng}                      адрес по точке (Яндекс Геокодер — запрос делает СЕРВЕР)
 *     POST /api/v7/lk/location/geocode  {city, address}                 точка по адресу (чтобы поставить метку на карте; отдаётся только автору)
 *     POST /api/v7/lk/location/check    {location, category_id?}        проверка + «что увидят покупатели» (до отправки формы)
 *     Координаты и адрес — только в теле POST (не в адресной строке: не попадают в журналы веб-сервера).
 *  2) БИБЛИОТЕКА для обработчика формы объявления: перед require_once объявить define('VSLOC_LIB_ONLY', true);
 *     $r = vslLocNormalize($uid, json_decode($_POST['vs_location'] ?? '', true), $categoryId);
 *     if (!$r['ok']) → показать ошибку ($r['errors'] = [поле => код]); иначе vslLocStore($uid, $listingId, $r['data']);
 *     На публичной странице объявления — ТОЛЬКО vslLocPublic($row) (точные координаты наружу не уходят, если продавец их скрыл).
 *
 * Ключи Яндекса берутся из конфигурации сервера (vsLocKey) — в коде их НЕТ. Наружу отдаётся только ключ JS API карты и только
 * когда включён lk_location.map_enabled (этот ключ по природе публичный — в кабинете разработчика ограничить его доменом viksale.ru).
 * Ключи Геокодера и Геосаджеста НИКОГДА не уходят в браузер.
 */
declare(strict_types=1);

if (defined('VSLOC_LIB_ONLY')) {
    /* Режим библиотеки: подключается в HTML-обработчик формы — без JSON-заголовков и обработчика ошибок _lk_common.php. */
    if (!function_exists('db')) require_once $_SERVER['DOCUMENT_ROOT'] . '/bootstrap.php';   // АДАПТЕР: загрузчик сайта
    if (!function_exists('vslText')) {
        function vslText($v, int $max, bool $multiline = false): string {   // копия из _lk_common.php (держать одинаковой)
            if (!is_string($v)) return '';
            $v = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}]/u', '', $v) ?? '';
            if (!$multiline) $v = preg_replace('/\s+/u', ' ', $v) ?? '';
            return mb_substr(trim(strip_tags($v)), 0, $max);
        }
    }
    if (!function_exists('vslOn')) { function vslOn(string $flag): bool { return filter_var(feature($flag), FILTER_VALIDATE_BOOLEAN); } }
} else {
    require_once __DIR__ . '/_lk_common.php';
}

/* ======================= АДАПТЕР (заполнить по разведке, этап 0) ======================= */
const VSLOC_T_ADS  = 'ads';                  // verified site table (fields loc_* are installed by the release migration)
const VSLOC_T_ADDR = 'vs_user_addresses';    // таблица «Мои адреса» (пакет 17)
const VSLOC_ADDR_LIMIT = 10;
/** Категории, где место сделки ОБЯЗАТЕЛЬНО. 'all' — во всех; [] — нигде; иначе список id категорий сайта. */
const VSLOC_REQUIRED = 'all';                // АДАПТЕР: например [12, 15, 40] (недвижимость, авто, услуги…) — решает Игорь
/** Категории услуг (режим «Где вы работаете» + «Зона работы»). Форма может и сама передать data-mode="services". */
const VSLOC_SERVICE_CATEGORIES = [];         // АДАПТЕР: id категорий раздела «Услуги»

if (!function_exists('vsLocKey')) {
    /** Ключи Яндекса из конфигурации сервера: 'js' — JS API карты, 'geocoder' — HTTP Геокодер, 'suggest' — Геосаджест. Пусто — нет ключа. */
    function vsLocKey(string $type): string {
        $map = ['js' => 'maps.yandex_js_key', 'geocoder' => 'maps.yandex_geocoder_key', 'suggest' => 'maps.yandex_suggest_key'];
        if (!isset($map[$type])) return '';
        $v = function_exists('config') ? config($map[$type]) : null;                           // АДАПТЕР: config() сайта
        if (!$v) $v = getenv('VS_' . strtoupper(str_replace('.', '_', $map[$type])));          // или переменная окружения VS_MAPS_YANDEX_JS_KEY…
        $v = is_string($v) ? trim($v) : '';
        return preg_match('/^[A-Za-z0-9\-]{20,64}$/', $v) ? $v : '';                            // формат ключа Яндекса (uuid)
    }
}
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsCitySuggest.php';
if (!function_exists('vsLocCity')) {
    function vsLocCity(string $name, $selection = null): ?array { return vscityResolve($selection,$name); }
}
if (!function_exists('vsLocCities')) {
    function vsLocCities(): array {
        $st=db()->query("SELECT name FROM geo_cities WHERE status=1 AND suggest_off=0 ORDER BY (suggest_rank IS NULL),suggest_rank,name LIMIT 300");
        return array_map('strval',$st->fetchAll(PDO::FETCH_COLUMN));
    }
}
/** Called only by the actual publication/edit transaction, never by /check. */
function vsLocBindCity(?array $location): ?array {
    if ($location===null) return null;
    if (!db()->inTransaction()) throw new LogicException('Location city binding requires the caller transaction');
    try {
        if (!empty($location['settlement_id'])) $location['city_id']=vscityBindSettlement((int)$location['settlement_id']);
        else {
            $st=db()->prepare('SELECT c.id FROM geo_cities c JOIN cities legacy ON legacy.id=c.id JOIN geo_countries g ON g.id=c.country_id WHERE c.id=? AND c.status=1 AND c.suggest_off=0 AND g.status=\'active\' AND c.name=? FOR UPDATE');
            $st->execute([$location['city_id']??0,$location['city']??'']);
            if (!$st->fetchColumn()) throw new DomainException('CITY_UNAVAILABLE');
        }
    } catch (DomainException $error) {
        throw new VslFail(422,'BAD_INPUT',['location'=>['city'=>'BAD_CITY']],'Выберите доступный населённый пункт из подсказки');
    }
    return $location;
}
if (!function_exists('vsLocDistricts')) {
    /** Районы города: [['id'=>int,'name'=>string], …]. АДАПТЕР: справочник районов сайта (тот же, что в фильтре поиска). Нет — []. */
    function vsLocDistricts(string $city): array {
        if (function_exists('siteCityDistricts')) return array_map(fn($d) => ['id' => (int)$d['id'], 'name' => (string)$d['name']], siteCityDistricts($city));
        return [];
    }
}
if (!function_exists('vsLocIsService')) {
    function vsLocIsService(?int $categoryId): bool { return $categoryId !== null && in_array($categoryId, VSLOC_SERVICE_CATEGORIES, true); }
}
if (!function_exists('vsLocHttp')) {
    /** GET к сервисам Яндекса с СЕРВЕРА. Только два разрешённых хоста, таймаут 3 с, ответ ≤ 256 КБ. */
    function vsLocHttp(string $url): ?array {
        $host = (string)parse_url($url, PHP_URL_HOST);
        $okPfx = false;   // жёсткий префикс: схема+хост+путь без порта/логина (защита от «https://geocode-maps.yandex.ru@evil…» и т.п.)
        foreach (['https://geocode-maps.yandex.ru/1.x/?', 'https://suggest-maps.yandex.ru/v1/suggest?'] as $pfx) if (strpos($url, $pfx) === 0) $okPfx = true;
        if (!$okPfx || !in_array($host, ['geocode-maps.yandex.ru', 'suggest-maps.yandex.ru'], true) || preg_match('/[\s\x00-\x1F#]/', $url)) return null;
        $ck = 'vsloc:' . sha1((string)preg_replace('/apikey=[^&]*/', '', $url));   // кэш 10 мин: одинаковый запрос не тратит квоту повторно
        if (function_exists('apcu_fetch')) { $hit = apcu_fetch($ck, $okc); if ($okc && is_array($hit)) return $hit; }
        if (!vsLocBudget()) return null;   // суточный потолок обращений к Яндексу на весь сайт исчерпан — работаем без подсказок
        $ch = curl_init($url); $buf = ''; $over = false;
        curl_setopt_array($ch, [CURLOPT_TIMEOUT => 3, CURLOPT_CONNECTTIMEOUT => 2, CURLOPT_FOLLOWLOCATION => false, CURLOPT_MAXREDIRS => 0,
            CURLOPT_PROTOCOLS => CURLPROTO_HTTPS, CURLOPT_REDIR_PROTOCOLS => CURLPROTO_HTTPS, CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2,
            CURLOPT_HTTPHEADER => ['Accept: application/json'], CURLOPT_REFERER => 'https://viksale.ru/', CURLOPT_MAXFILESIZE => 262144,
            // лимит 256 КБ и для ответа без Content-Length (chunked): обрываем приём, а не копим в памяти
            CURLOPT_WRITEFUNCTION => function ($c, string $chunk) use (&$buf, &$over): int {
                if (strlen($buf) + strlen($chunk) > 262144) { $over = true; return 0; }
                $buf .= $chunk; return strlen($chunk);
            }]);
        $ok = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE); $cerr = curl_errno($ch); curl_close($ch);
        $raw = $ok === false ? false : $buf;
        if (!is_string($raw) || $over || $code !== 200) { error_log('vsloc http ' . $host . ' ' . $code . ($over ? ' too_big' : '') . ($cerr ? ' curl' . $cerr : '')); return null; }
        $j = json_decode($raw, true, 64); if (!is_array($j)) return null;
        if (function_exists('apcu_store')) apcu_store($ck, $j, 600);
        return $j;
    }
}
if (!function_exists('vsLocBudget')) {
    /** Общий суточный потолок запросов сайта к Яндексу (платная/ограниченная квота): выключатель lk_location.daily_cap, 0 — без потолка.
     *  Считается КАЖДЫЙ запрос к Геокодеру/Геосаджесту (и из API, и из обработчика формы). Нет таблицы vs_rate_hits — не мешаем работе. */
    function vsLocBudget(): bool {
        $cap = (int)(function_exists('feature') ? feature('lk_location.daily_cap') : 0);
        if ($cap <= 0) return true;
        try {
            $pdo = db(); $k = 'loc_yandex:site';
            $pdo->prepare('DELETE FROM vs_rate_hits WHERE k = ? AND at < (UTC_TIMESTAMP() - INTERVAL 86400 SECOND)')->execute([$k]);
            $st = $pdo->prepare('SELECT COUNT(*) FROM vs_rate_hits WHERE k = ?'); $st->execute([$k]);
            if ((int)$st->fetchColumn() >= $cap) { error_log('vsloc: daily_cap reached'); return false; }
            $pdo->prepare('INSERT INTO vs_rate_hits (k, at) VALUES (?, UTC_TIMESTAMP())')->execute([$k]);
        } catch (Throwable $e) { error_log('vsloc budget: ' . $e->getMessage()); }
        return true;
    }
}
/* ======================= конец АДАПТЕРА ======================= */

const VSLOC_VIS     = ['area', 'street', 'exact'];          // «Только район и метро» (по умолчанию) / «Улицу без номера дома» / «Точный адрес»
const VSLOC_SERVICE = ['at_me', 'city', 'districts'];       // «Принимаю у себя» / «Выезжаю по всему городу» / «Выезжаю в выбранные районы»
const VSLOC_GH      = ['area' => 6, 'street' => 7];          // точность точки на публичной странице: геохеш 6 ≈ 1,2×0,6 км; 7 ≈ 150 м
const VSLOC_RADIUS  = ['area' => 900, 'street' => 150, 'exact' => 0];   // радиус «пятна» на публичной карте, м

function vsLocFlags(): array {
    $js = vsLocKey('js');
    $shared = $js !== '' && ($js === vsLocKey('geocoder') || $js === vsLocKey('suggest'));   // серверный ключ не должен совпадать с публичным JS-ключом
    if ($shared) error_log('vsloc: js key equals server key — map disabled, use separate keys');
    $map = vslOn('lk_location.map_enabled') && $js !== '' && !$shared;
    return ['map_enabled' => $map, 'zones_draw' => $map && vslOn('lk_location.zones_draw'), 'geolocate' => $map && vslOn('lk_location.geolocate'),
            'suggest' => vslOn('lk_location.suggest') && vsLocKey('suggest') !== '', 'reverse' => vsLocKey('geocoder') !== '',
            'save_address' => vslOn('lk_location.save_address'), 'exact_visibility' => vslOn('lk_location.exact_visibility')];
}

/* ---------- геохеш (для округления точки на публичной странице) ---------- */
function vsLocGeohash(float $lat, float $lng, int $len): string {
    $b32 = '0123456789bcdefghjkmnpqrstuvwxyz'; $la = [-90.0, 90.0]; $lo = [-180.0, 180.0]; $h = ''; $bit = 0; $ch = 0; $even = true;
    while (strlen($h) < $len) {
        if ($even) { $m = ($lo[0] + $lo[1]) / 2; if ($lng >= $m) { $ch = ($ch << 1) | 1; $lo[0] = $m; } else { $ch <<= 1; $lo[1] = $m; } }
        else       { $m = ($la[0] + $la[1]) / 2; if ($lat >= $m) { $ch = ($ch << 1) | 1; $la[0] = $m; } else { $ch <<= 1; $la[1] = $m; } }
        $even = !$even;
        if (++$bit === 5) { $h .= $b32[$ch]; $bit = 0; $ch = 0; }
    }
    return $h;
}
function vsLocGeohashCenter(string $h): array {
    $b32 = '0123456789bcdefghjkmnpqrstuvwxyz'; $la = [-90.0, 90.0]; $lo = [-180.0, 180.0]; $even = true;
    foreach (str_split($h) as $c) {
        $v = strpos($b32, $c); if ($v === false) break;
        for ($i = 4; $i >= 0; $i--) {
            $b = ($v >> $i) & 1;
            if ($even) { $m = ($lo[0] + $lo[1]) / 2; if ($b) $lo[0] = $m; else $lo[1] = $m; }
            else       { $m = ($la[0] + $la[1]) / 2; if ($b) $la[0] = $m; else $la[1] = $m; }
            $even = !$even;
        }
    }
    return [round(($la[0] + $la[1]) / 2, 5), round(($lo[0] + $lo[1]) / 2, 5)];
}
/** Точка в пределах России (грубая рамка, включая Калининград и Чукотку за 180°). */
function vsLocInRu(float $lat, float $lng): bool {
    return $lat >= 41.0 && $lat <= 82.0 && (($lng >= 19.0 && $lng <= 180.0) || ($lng >= -180.0 && $lng <= -168.0));
}
function vsLocNum($v): ?float {
    if (is_int($v) || is_float($v)) return (float)$v;
    if (is_string($v) && preg_match('/^-?\d{1,3}(\.\d{1,8})?$/', $v)) return (float)$v;
    return null;
}

/* ---------- Яндекс: геокодер и подсказки (с сервера) ---------- */
/** Разбор ответа Геокодера: [city, street, house, district, metro, text, lat, lng]. */
function vsLocGeoParse(?array $j): array {
    $o = ['city' => null, 'street' => null, 'house' => null, 'district' => null, 'metro' => null, 'text' => null, 'lat' => null, 'lng' => null];
    $g = $j['response']['GeoObjectCollection']['featureMember'][0]['GeoObject'] ?? null;
    if (!is_array($g)) return $o;
    foreach (($g['metaDataProperty']['GeocoderMetaData']['Address']['Components'] ?? []) as $c) {
        $k = $c['kind'] ?? ''; $n = vslText($c['name'] ?? '', 100);
        if ($k === 'locality' && !$o['city']) $o['city'] = $n;
        elseif ($k === 'street') $o['street'] = $n;
        elseif ($k === 'house') $o['house'] = vslText($n, 12);
        elseif ($k === 'district') $o['district'] = $n;   // последний (самый мелкий) район
        elseif ($k === 'metro') $o['metro'] = $n;
    }
    $o['text'] = vslText($g['metaDataProperty']['GeocoderMetaData']['Address']['formatted'] ?? '', 200) ?: null;
    if (preg_match('/^(-?[\d.]+) (-?[\d.]+)$/', (string)($g['Point']['pos'] ?? ''), $p)) { $o['lng'] = (float)$p[1]; $o['lat'] = (float)$p[2]; }
    return $o;
}
function vsLocGeocode(string $geocode, string $kind = ''): array {
    $k = vsLocKey('geocoder'); if ($k === '') return vsLocGeoParse(null);
    $q = ['apikey' => $k, 'geocode' => $geocode, 'format' => 'json', 'lang' => 'ru_RU', 'results' => 1];
    if ($kind !== '') $q['kind'] = $kind;
    return vsLocGeoParse(vsLocHttp('https://geocode-maps.yandex.ru/1.x/?' . http_build_query($q)));
}
/** Адрес, район и метро по точке. */
function vsLocReverse(float $lat, float $lng): array {
    $ll = sprintf('%.6F,%.6F', $lng, $lat);
    $a = vsLocGeocode($ll, 'house'); if (!$a['city'] && !$a['street']) $a = vsLocGeocode($ll);
    $d = vsLocGeocode($ll, 'district'); if ($d['district']) $a['district'] = $d['district'];
    $m = vsLocGeocode($ll, 'metro');
    if ($m['metro'] && $m['lat'] !== null && vsLocDist($lat, $lng, $m['lat'], $m['lng']) < 2500) $a['metro'] = $m['metro'];   // метро не дальше 2,5 км
    $a['lat'] = $lat; $a['lng'] = $lng;
    return $a;
}
function vsLocDist(float $a1, float $o1, float $a2, float $o2): float {
    $r = 6371000; $p = M_PI / 180; $x = sin(($a2 - $a1) * $p / 2) ** 2 + cos($a1 * $p) * cos($a2 * $p) * sin(($o2 - $o1) * $p / 2) ** 2;
    return 2 * $r * asin(min(1, sqrt($x)));
}

/* ---------- проверка и нормализация места сделки (общая для API «check» и обработчика формы) ---------- */
/**
 * Вход (из скрытого поля формы vs_location, JSON): {mode, city, address, lat?, lng?, visibility, service?, districts?[], address_id?, save_address?, source?}
 * Выход: ['ok'=>true, 'data'=>[…поля для vslLocStore…], 'public'=>[…что увидят покупатели…]] | ['ok'=>false, 'errors'=>[поле => КОД]]
 */
function vslLocNormalize(int $uid, $in, ?int $categoryId = null): array {
    $req = VSLOC_REQUIRED === 'all' || (is_array(VSLOC_REQUIRED) && $categoryId !== null && in_array($categoryId, VSLOC_REQUIRED, true));
    if ($in === null) return ['ok' => true, 'data' => null, 'public' => null];   // поля vs_location нет (JS не сработал) — работает старое поле формы
    if (!is_array($in) || !$in) return $req ? ['ok' => false, 'errors' => ['city' => 'REQUIRED']] : ['ok' => true, 'data' => null, 'public' => null];
    $e = [];
    $mode = ($in['mode'] ?? '') === 'services' || vsLocIsService($categoryId) ? 'services' : 'goods';
    $city = vsLocCity(vslText($in['city'] ?? '', 80), $in['city_id'] ?? null);
    if (!$city) $e['city'] = ($in['city'] ?? '') === '' ? 'REQUIRED' : 'BAD_CITY';
    $addr = vslText($in['address'] ?? '', 160);
    $vis = in_array($in['visibility'] ?? '', VSLOC_VIS, true) ? $in['visibility'] : 'area';
    if ($vis === 'exact' && !vslOn('lk_location.exact_visibility')) $vis = 'street';
    $service = null; $zones = [];
    if ($mode === 'services') {
        $service = in_array($in['service'] ?? '', VSLOC_SERVICE, true) ? $in['service'] : 'at_me';
        if ($service === 'districts') {
            $ids = is_array($in['districts'] ?? null) ? $in['districts'] : [];
            $ids = array_values(array_unique(array_filter(array_map(fn($x) => (is_int($x) || (is_string($x) && ctype_digit($x))) ? (int)$x : 0, $ids))));
            $known = $city ? vsLocDistricts($city['name']) : []; $byId = [];
            foreach ($known as $d) $byId[$d['id']] = $d['name'];
            foreach (array_slice($ids, 0, 30) as $id) if (isset($byId[$id])) $zones[] = ['id' => $id, 'name' => vslText($byId[$id], 80)];
            if (!$zones) $e['districts'] = 'REQUIRED';
        }
    }
    $needAddr = $mode === 'goods' || $service === 'at_me';
    if ($needAddr && $req && mb_strlen($addr) < 3) $e['address'] = 'REQUIRED';
    $lat = vsLocNum($in['lat'] ?? null); $lng = vsLocNum($in['lng'] ?? null);
    if (($lat === null) !== ($lng === null) || ($lat !== null && !vsLocInRu($lat, $lng))) { $e['map'] = 'BAD_POINT'; $lat = $lng = null; }
    $addressId = null;
    if (!empty($in['address_id'])) {
        $aid = (is_int($in['address_id']) || (is_string($in['address_id']) && ctype_digit($in['address_id']))) ? (int)$in['address_id'] : 0;
        $st = db()->prepare('SELECT id FROM ' . VSLOC_T_ADDR . ' WHERE id = ? AND user_id = ? AND deleted_at IS NULL');   // только свой адрес
        $st->execute([$aid, $uid]); $addressId = $st->fetchColumn() ? $aid : null;
    }
    if ($e) return ['ok' => false, 'errors' => $e];

    /* Улица/дом/район/метро: по точке (если её поставили) или по тексту адреса — Геокодером на сервере. Нет ключа — только текст. */
    $g = ['street' => null, 'house' => null, 'district' => null, 'metro' => null];
    if ($lat !== null) $g = array_merge($g, vsLocReverse($lat, $lng));
    elseif ($addr !== '' && $city && vsLocKey('geocoder') !== '') {
        $f = vsLocGeocode($city['name'] . ', ' . $addr);
        if ($f['lat'] !== null && vsLocInRu($f['lat'], $f['lng'])) { $lat = $f['lat']; $lng = $f['lng']; $g = array_merge($g, vsLocReverse($lat, $lng)); }
    }
    if (!$g['street'] && $addr !== '') {   // запасной разбор текста: «ул. Ленина, 5к2» → улица «ул. Ленина», дом «5к2»
        if (preg_match('/^(.*?)[,\s]+(?:д\.?\s*)?(\d+[0-9А-Яа-яЁё\/\-]{0,8})\s*$/u', $addr, $p)) { $g['street'] = vslText($p[1], 100); $g['house'] = vslText($p[2], 12); }
        else $g['street'] = vslText($addr, 100);
    }
    if ($service === 'city' || $service === 'districts') { if ($addr === '') $vis = 'area'; }
    $pub = null;
    if ($lat !== null) {
        if ($vis === 'exact') $pub = [round($lat, 5), round($lng, 5)];
        else $pub = vsLocGeohashCenter(vsLocGeohash($lat, $lng, VSLOC_GH[$vis]));
    }
    $data = ['mode' => $mode, 'city_id' => $city['id'], 'settlement_id' => $city['settlement_id'] ?? null, 'city' => $city['name'], 'address' => $addr ?: null,
        'street' => $g['street'] ? vslText($g['street'], 100) : null, 'house' => $g['house'] ? vslText($g['house'], 12) : null,
        'district' => $g['district'] ? vslText($g['district'], 80) : null, 'metro' => $g['metro'] ? vslText($g['metro'], 80) : null,
        'lat' => $lat !== null ? round($lat, 6) : null, 'lng' => $lng !== null ? round($lng, 6) : null,
        'pub_lat' => $pub[0] ?? null, 'pub_lng' => $pub[1] ?? null, 'visibility' => $vis, 'service' => $service ?? 'none', 'zones' => $zones,
        'address_id' => $addressId, 'save_address' => !empty($in['save_address']) && vslOn('lk_location.save_address') && $addressId === null && $addr !== ''];
    return ['ok' => true, 'data' => $data, 'public' => vslLocPublic(vsLocRowFromData($data))];
}
function vsLocRowFromData(array $d): array {
    return ['loc_city' => $d['city'], 'loc_street' => $d['street'], 'loc_house' => $d['house'], 'loc_district' => $d['district'], 'loc_metro' => $d['metro'],
        'loc_pub_lat' => $d['pub_lat'], 'loc_pub_lng' => $d['pub_lng'], 'loc_visibility' => $d['visibility'], 'loc_service' => $d['service'],
        'loc_zones' => json_encode($d['zones'], JSON_UNESCAPED_UNICODE)];
}
/**
 * ЕДИНСТВЕННЫЙ способ показать место на ПУБЛИЧНОЙ странице объявления / в выдаче / в публичном API.
 * Читает только публичные поля loc_* (loc_address, loc_lat, loc_lng — НИКОГДА не выводить посторонним).
 */
function vslLocPublic(array $r): array {
    $vis = in_array($r['loc_visibility'] ?? '', VSLOC_VIS, true) ? $r['loc_visibility'] : 'area';
    $zones = json_decode((string)($r['loc_zones'] ?? '[]'), true);
    $out = ['city' => $r['loc_city'] ?? null, 'district' => $r['loc_district'] ?? null, 'metro' => $r['loc_metro'] ?? null, 'street' => null, 'house' => null,
        'visibility' => $vis, 'service' => $r['loc_service'] ?? 'none', 'zones' => is_array($zones) ? array_values(array_map(fn($z) => (string)($z['name'] ?? ''), $zones)) : [],
        'point' => null];
    if ($vis !== 'area') $out['street'] = $r['loc_street'] ?? null;
    if ($vis === 'exact') $out['house'] = $r['loc_house'] ?? null;
    if (isset($r['loc_pub_lat'], $r['loc_pub_lng']) && $r['loc_pub_lat'] !== null) $out['point'] = ['lat' => (float)$r['loc_pub_lat'], 'lng' => (float)$r['loc_pub_lng'], 'radius_m' => VSLOC_RADIUS[$vis]];
    $parts = [$out['city'], $out['district'], $out['metro'] ? 'м. ' . $out['metro'] : null, $out['street'], $out['house'] ? 'д. ' . $out['house'] : null];
    $out['line'] = implode(' · ', array_values(array_filter($parts)));
    return $out;
}
/** Записать место в объявление (вызывать в обработчике формы ПОСЛЕ проверки владельца объявления, внутри его транзакции). */
function vslLocStore(int $uid, int $listingId, ?array $d): void {
    if ($d === null) return;   // блок не прислали (нет JS) — поля объявления не трогаем
    $st = db()->prepare('UPDATE ' . VSLOC_T_ADS . ' SET loc_city_id = ?, loc_city = ?, loc_address = ?, loc_street = ?, loc_house = ?, loc_district = ?, loc_metro = ?,
        loc_lat = ?, loc_lng = ?, loc_pub_lat = ?, loc_pub_lng = ?, loc_visibility = ?, loc_service = ?, loc_zones = ?, loc_address_id = ? WHERE id = ? AND user_id = ?');
    $st->execute([$d['city_id'], $d['city'], $d['address'], $d['street'], $d['house'], $d['district'], $d['metro'], $d['lat'], $d['lng'], $d['pub_lat'], $d['pub_lng'],
        $d['visibility'], $d['service'], json_encode($d['zones'], JSON_UNESCAPED_UNICODE), $d['address_id'], $listingId, $uid]);
    if ($d['save_address']) vsLocSaveAddress($uid, $d);
}
/** «Сохранить в мои адреса»: тип «Место встречи», без координат (как в пакете 17); при 10 из 10 — молча пропускаем. */
function vsLocSaveAddress(int $uid, array $d): void {
    try {
        $c = db()->prepare('SELECT COUNT(*) FROM ' . VSLOC_T_ADDR . ' WHERE user_id = ? AND deleted_at IS NULL FOR UPDATE'); $c->execute([$uid]);   // внутри транзакции формы — без гонки за лимит 10
        $n = (int)$c->fetchColumn(); if ($n >= VSLOC_ADDR_LIMIT) return;
        $label = vslText($d['street'] ? $d['street'] : $d['city'], 40); if (mb_strlen($label) < 2) $label = 'Место встречи';
        db()->prepare('INSERT INTO ' . VSLOC_T_ADDR . ' (user_id, kind, label, city, street, house, entrance, note, district, metro, is_default, created_at, updated_at)
            VALUES (?, \'meeting\', ?, ?, ?, ?, NULL, NULL, ?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP())')
            ->execute([$uid, $label, $d['city'], $d['street'], $d['house'], $d['district'], $d['metro'], $n === 0 ? 1 : 0]);
    } catch (Throwable $e) { error_log('vsloc save address: ' . $e->getMessage()); }
}

if (defined('VSLOC_LIB_ONLY')) return;   // дальше — только маршруты API

/* ======================= МАРШРУТЫ API ======================= */
$uid  = vslUid();
$m    = $_SERVER['REQUEST_METHOD'] ?? '';
$path = trim((string)parse_url($_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH), '/');
if (!preg_match('#^api/v7/lk/location/(config|districts|suggest|reverse|geocode|check)$#', $path, $mm)) vslErr(404, 'NOT_FOUND');
$act = $mm[1];
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/listings/VsListingForm.php';
vsfUser(db(),$uid);
if ($m === 'POST') {
    $host = strtolower((string)($_SERVER['HTTP_HOST'] ?? ''));
    $origin = strtolower((string)($_SERVER['HTTP_ORIGIN'] ?? ''));
    if (!preg_match('/\A[A-Za-z0-9.-]+(?::[0-9]{1,5})?\z/D',$host) || !hash_equals('https://'.$host,$origin)) vslErr(403,'ORIGIN');
}
if ($m === 'GET') vslRate('location_read',$uid,120,600);


if ($act === 'config' && $m === 'GET') {
    $f = vsLocFlags();
    $out = ['flags' => $f, 'maps' => ['js_key' => $f['map_enabled'] ? vsLocKey('js') : null, 'lang' => 'ru_RU'],
        'required' => VSLOC_REQUIRED === 'all' ? 'all' : (is_array(VSLOC_REQUIRED) ? array_values(VSLOC_REQUIRED) : []),
        'service_categories' => vsLocServiceCategories(), 'cities' => vsLocCities(), 'city' => null, 'addresses' => [], 'addr_limit' => VSLOC_ADDR_LIMIT, 'listing' => null];
    if (function_exists('vslsLoadPrefs')) { $p = vslsLoadPrefs($uid); $out['city'] = $p['region.city'] ?? null; }   // город из «Настроек» (пакет 18)
    try {
        $st = db()->prepare('SELECT id, kind, label, city, street, house, district, metro, is_default FROM ' . VSLOC_T_ADDR . '
            WHERE user_id = ? AND deleted_at IS NULL ORDER BY is_default DESC, id ASC LIMIT ' . VSLOC_ADDR_LIMIT);
        $st->execute([$uid]);
        $out['addresses'] = array_map(fn($r) => ['id' => (int)$r['id'], 'kind' => $r['kind'], 'label' => $r['label'], 'city' => $r['city'], 'street' => $r['street'],
            'house' => $r['house'], 'district' => $r['district'], 'metro' => $r['metro'], 'is_default' => (bool)$r['is_default']], $st->fetchAll(PDO::FETCH_ASSOC));
    } catch (Throwable $e) { $out['addresses'] = []; }   // пакет 17 ещё не поставлен
    $lid = vsfOptionalId($_GET['listing'] ?? null);
    if ($lid !== null) {
        $edit=vsfEditConfig($uid,$lid);
        $out['listing']=$edit['listing']['data']['location'];
    }
    vslOk($out);
}

if ($act === 'districts' && $m === 'GET') {
    $c = vsLocCity(vslText(vslGet('city'), 80));
    if (!$c) vslErr(422, 'BAD_CITY');
    vslOk(['city' => $c['name'], 'items' => vsLocDistricts($c['name']), 'center' => ($c['lat'] !== null ? ['lat' => $c['lat'], 'lng' => $c['lng']] : null)]);
}

if ($act === 'suggest' && $m === 'POST') {
    $in = vslInput(); vslRate('loc_suggest', $uid, 60, 600); vslRate('loc_day', $uid, 300, 86400);
    if (!vsLocFlags()['suggest']) vslOk(['items' => []]);
    $q = vslText($in['q'] ?? '', 120); $city = vslText($in['city'] ?? '', 80);
    if (mb_strlen($q) < 3) vslOk(['items' => []]);
    $j = vsLocHttp('https://suggest-maps.yandex.ru/v1/suggest?' . http_build_query(['apikey' => vsLocKey('suggest'), 'text' => trim($city . ', ' . $q, ', '),
        'lang' => 'ru', 'results' => 7, 'types' => 'street,house,metro', 'print_address' => 1]));
    $items = [];
    foreach (($j['results'] ?? []) as $r) {
        $t = vslText($r['title']['text'] ?? '', 120); if ($t === '') continue;
        $items[] = ['title' => $t, 'subtitle' => vslText($r['subtitle']['text'] ?? '', 160), 'text' => $t];
    }
    vslOk(['items' => $items]);
}

if ($act === 'reverse' && $m === 'POST') {
    $in = vslInput(); vslRate('loc_reverse', $uid, 40, 600); vslRate('loc_day', $uid, 300, 86400);
    $lat = vsLocNum($in['lat'] ?? null); $lng = vsLocNum($in['lng'] ?? null);
    if ($lat === null || $lng === null || !vsLocInRu($lat, $lng)) vslErr(422, 'BAD_POINT');
    if (vsLocKey('geocoder') === '') vslOk(['found' => false]);
    $a = vsLocReverse($lat, $lng);
    $line = trim(implode(', ', array_filter([$a['street'], $a['house']])));
    vslOk(['found' => (bool)($a['city'] || $line), 'city' => $a['city'], 'address' => $line ?: null, 'district' => $a['district'], 'metro' => $a['metro']]);
}

if ($act === 'geocode' && $m === 'POST') {
    $in = vslInput(); vslRate('loc_reverse', $uid, 40, 600); vslRate('loc_day', $uid, 300, 86400);
    $c = vsLocCity(vslText($in['city'] ?? '', 80)); $addr = vslText($in['address'] ?? '', 160);
    if (!$c) vslErr(422, 'BAD_CITY');
    if (vsLocKey('geocoder') === '' || mb_strlen($addr) < 3) vslOk(['found' => false]);
    $f = vsLocGeocode($c['name'] . ', ' . $addr);
    if ($f['lat'] === null || !vsLocInRu($f['lat'], $f['lng'])) vslOk(['found' => false]);
    vslOk(['found' => true, 'lat' => round($f['lat'], 6), 'lng' => round($f['lng'], 6)]);
}

if ($act === 'check' && $m === 'POST') {
    $in = vslInput(); vslRate('loc_check', $uid, 60, 600); vslRate('loc_day', $uid, 300, 86400);
    $cat = isset($in['category_id']) && (is_int($in['category_id']) || (is_string($in['category_id']) && ctype_digit($in['category_id']))) ? (int)$in['category_id'] : null;
    $r = vslLocNormalize($uid, $in['location'] ?? null, $cat);
    if (!$r['ok']) vslErr(422, 'BAD_INPUT', 'Проверьте место сделки', ['fields' => $r['errors']]);
    vslOk(['public' => $r['public']]);   // только то, что увидят покупатели; точных координат в ответе нет
}

vslErr(405, 'METHOD');
