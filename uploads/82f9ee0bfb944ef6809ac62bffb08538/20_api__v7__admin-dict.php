<?php
/**
 * ВикСейл — АДМИН-API «Справочники» v1.0 (восстановлено по протоколу 09, этап 3, разделы А и Г).
 *   GET/POST /api/v7/admin/dict
 * Маршрут: index.php apiMap  '/api/v7/admin/dict' => '/api/v7/admin-dict.php'
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsVeh.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store');
set_exception_handler(function (Throwable $e) { error_log('admin dict: ' . get_class($e)); vslErr(500, 'SERVER'); });
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
$isGet = ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET';
vslRate('dict_' . ($isGet ? 'r' : 'w'), (int)$A['id'], $isGet ? 300 : 60, 600);
vsdGate($A, 'login');
$canRead = in_array($A['role'], ['owner', 'admin', 'moderator', 'accountant'], true);
$canWrite = in_array($A['role'], ['owner', 'admin'], true);
if (!$canRead) vslErr(403, 'ROLE');

function dicPending(PDO $pdo): int {
    $b = (string)$pdo->query('SELECT built_at FROM vs_veh_meta WHERE id = 1')->fetchColumn();
    if ($b === '') return 0;
    $n = 0;
    foreach (['vs_dict_item', 'vs_veh_make', 'vs_veh_model', 'vs_veh_gen', 'vs_veh_mod'] as $t) {
        try { $n += (int)$pdo->query('SELECT COUNT(*) FROM ' . $t . ' WHERE updated_at > ' . $pdo->quote($b))->fetchColumn(); } catch (Throwable $e) {}
    }
    return $n;
}
function dicDict(PDO $pdo, string $name): ?array {
    $st = $pdo->prepare('SELECT id, name, title, v, hidden, src FROM vs_dict WHERE name = ? LIMIT 1');
    $st->execute([$name]);
    $r = $st->fetch(PDO::FETCH_ASSOC);
    return $r ?: null;
}
function dicEnsure(PDO $pdo, string $name): array {
    $d = dicDict($pdo, $name);
    if ($d) return $d;
    $pdo->prepare('INSERT INTO vs_dict (name, title, v, hidden, src, updated_at) VALUES (?, ?, ?, 0, ?, UTC_TIMESTAMP())')
        ->execute([$name, mb_substr($name, 0, 120), date('YmdHis'), 'admin']);
    return dicDict($pdo, $name) ?? ['id' => 0, 'name' => $name, 'title' => $name, 'v' => '', 'hidden' => 0, 'src' => 'admin'];
}
function dicBump(PDO $pdo, int $dictId): string {
    $v = date('YmdHis') . random_int(10, 99);
    $pdo->prepare('UPDATE vs_dict SET v = ?, updated_at = UTC_TIMESTAMP() WHERE id = ?')->execute([$v, $dictId]);
    return $v;
}
function dicExtra(array $ex): array {
    $out = [];
    foreach (['sub', 'city', 'line', 'lc', 'dev', 'metro', 'district', 'okrug', 'hex', 'k', 'cities'] as $k) {
        if (array_key_exists($k, $ex)) $out[$k] = $ex[$k];
    }
    return $out;
}
function dicSync(?string $s): array {
    $s = trim((string)$s);
    if ($s === '') return [];
    return array_values(array_filter(array_map('trim', explode('|', $s)), 'strlen'));
}
function dicItems(PDO $pdo, int $dictId): array {
    $st = $pdo->prepare('SELECT code, n, syn, p, g, extra, hidden FROM vs_dict_item WHERE dict_id = ? ORDER BY sort, n, id LIMIT 5000');
    $st->execute([$dictId]);
    $out = [];
    while ($r = $st->fetch(PDO::FETCH_ASSOC)) {
        $it = ['id' => (string)$r['code'], 'n' => (string)$r['n'], 'syn' => dicSync($r['syn']), 'p' => (int)$r['p'], 'g' => (string)$r['g']];
        $ex = json_decode((string)($r['extra'] ?? ''), true);
        if (is_array($ex)) $it += dicExtra($ex);
        if (!isset($it['sub'])) $it['sub'] = '';
        $it['hid'] = (int)$r['hidden'];
        $out[] = $it;
    }
    return $out;
}
function dicMissSet(string $name): string { return 'dict:' . $name; }

/* ---------------- GET ---------------- */
if ($isGet) {
    $act = vslGet('action', ['list', 'miss', 'export', 'brand_map', 'own_brands', 'biz_industries'], 'list');
    $pdo = db();
    if ($act === 'list') {
        $name = vslGet('name', null, '');
        if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
        $d = dicDict($pdo, $name);
        $meta = $pdo->query('SELECT built_at, status FROM vs_veh_meta WHERE id = 1')->fetch(PDO::FETCH_ASSOC) ?: [];
        $items = $d ? dicItems($pdo, (int)$d['id']) : [];
        vslOk([
            'name' => $name, 'title' => $d ? (string)$d['title'] : $name, 'v' => $d ? (string)$d['v'] : '',
            'src' => $d ? (string)$d['src'] : '', 'can_edit' => $canWrite, 'pending' => dicPending($pdo),
            'total' => count($items),
            'index' => ['last_at' => (string)($meta['built_at'] ?? ''), 'result' => (string)($meta['status'] ?? '')],
            'items' => $items,
        ]);
    }
    if ($act === 'miss') {
        $name = vslGet('name', null, '');
        if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
        $days = max(1, min(365, (int)vslGet('days', null, '30')));
        $st = $pdo->prepare('SELECT q_norm, cnt, last_at FROM vs_suggest_miss WHERE set_code = ? AND status <> \'done\' AND last_at > (UTC_TIMESTAMP() - INTERVAL ' . $days . ' DAY) ORDER BY cnt DESC LIMIT 50');
        $st->execute([dicMissSet($name)]);
        $out = [];
        while ($r = $st->fetch(PDO::FETCH_ASSOC)) $out[] = ['q' => (string)$r['q_norm'], 'n' => (int)$r['cnt'], 'last_at' => (string)$r['last_at']];
        vslOk(['name' => $name, 'days' => $days, 'items' => $out]);
    }
    if ($act === 'export') {
        $name = vslGet('name', null, '');
        if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
        $d = dicDict($pdo, $name);
        if (!$d) vslErr(404, 'NOT_FOUND');
        $items = dicItems($pdo, (int)$d['id']);
        $extraCols = [];
        foreach ($items as $it) {
            foreach (dicExtra($it) as $k => $v) if ($k !== 'sub') $extraCols[$k] = true;
        }
        $extraCols = array_keys($extraCols);
        header('Content-Type: text/csv; charset=utf-8');
        header('Content-Disposition: attachment; filename="dict_' . $name . '_' . ($d['v'] ?: 'v') . '.csv"');
        echo "\xEF\xBB\xBF";
        echo implode(';', array_merge(['id', 'название', 'синонимы', 'популярность', 'группа', 'подпись', 'скрыт'], $extraCols)) . "\r\n";
        foreach ($items as $it) {
            $row = [(string)$it['id'], (string)$it['n'], implode('|', $it['syn']), (string)$it['p'], (string)$it['g'], (string)($it['sub'] ?? ''), (string)$it['hid']];
            foreach ($extraCols as $c) {
                $v = $it[$c] ?? '';
                $row[] = is_array($v) ? implode('|', $v) : (string)$v;
            }
            echo implode(';', array_map(fn($x) => str_replace([';', "\r", "\n"], ' ', (string)$x), $row)) . "\r\n";
        }
        exit;
    }
    if ($act === 'brand_map') {
        $pdo->exec('CREATE TABLE IF NOT EXISTS vs_shop_brand_map (slug VARCHAR(120) NOT NULL PRIMARY KEY, d JSON NULL, k JSON NULL, updated_by INT UNSIGNED NULL, updated_at DATETIME NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4');
        $fromCode = [];
        try {
            if (!function_exists('vssBrandMap') && is_file($_SERVER['DOCUMENT_ROOT'] . '/api/v7/_shop_lib.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/api/v7/_shop_lib.php';
            if (function_exists('vssBrandMap')) {
                foreach (vssBrandMap() as $slug => $pair) $fromCode[(string)$slug] = ['d' => (array)($pair[0] ?? []), 'k' => (array)($pair[1] ?? [])];
            }
        } catch (Throwable $e) { error_log('brand_map code: ' . get_class($e)); }
        $rows = [];
        foreach ($pdo->query('SELECT slug, d, k FROM vs_shop_brand_map')->fetchAll(PDO::FETCH_ASSOC) as $r) {
            $rows[(string)$r['slug']] = ['d' => json_decode((string)$r['d'], true) ?: [], 'k' => json_decode((string)$r['k'], true) ?: []];
        }
        $sec = [];
        foreach ($pdo->query('SELECT slug, title, parent_id, level FROM vs_shop_sections ORDER BY sort, title LIMIT 2500')->fetchAll(PDO::FETCH_ASSOC) as $s) {
            $sec[(string)$s['slug']] = $s;
        }
        $items = [];
        foreach (array_unique(array_merge(array_keys($fromCode), array_keys($rows))) as $slug) {
            $d = $rows[$slug]['d'] ?? ($fromCode[$slug]['d'] ?? []);
            $k = $rows[$slug]['k'] ?? ($fromCode[$slug]['k'] ?? []);
            $items[] = ['slug' => $slug, 't' => (string)($sec[$slug]['title'] ?? $slug), 'path' => '', 'd' => array_values((array)$d), 'k' => array_values((array)$k)];
        }
        $sections = [];
        foreach ($sec as $slug => $s) {
            if ((int)$s['level'] > 2) continue;
            if (isset($rows[$slug]) || isset($fromCode[$slug])) continue;
            $sections[] = ['slug' => $slug, 't' => (string)$s['title'], 'path' => ''];
            if (count($sections) >= 200) break;
        }
        vslOk(['v' => (string)($pdo->query('SELECT v FROM vs_veh_meta WHERE id = 1')->fetchColumn() ?: ''), 'can_edit' => $canWrite, 'pending' => dicPending($pdo), 'items' => $items, 'sections' => $sections]);
    }
    if ($act === 'own_brands') {
        vslOk(['can_edit' => $canWrite, 'pending' => dicPending($pdo), 'items' => []]);
    }
    if ($act === 'biz_industries') {
        $cnt = [];
        try {
            foreach ($pdo->query("SELECT industry, COUNT(*) n FROM vs_biz_company_meta WHERE industry IS NOT NULL AND industry <> '' GROUP BY industry")->fetchAll(PDO::FETCH_ASSOC) as $r) $cnt[(string)$r['industry']] = (int)$r['n'];
        } catch (Throwable $e) {}
        $items = [];
        foreach ($pdo->query('SELECT code, title, subs_json, is_on, sort FROM vs_biz_industries ORDER BY sort, code')->fetchAll(PDO::FETCH_ASSOC) as $r) {
            $items[] = ['code' => (string)$r['code'], 't' => (string)$r['title'], 'on' => (bool)(int)$r['is_on'], 'n' => (int)($cnt[(string)$r['code']] ?? 0), 'subs' => json_decode((string)$r['subs_json'], true) ?: []];
        }
        vslOk(['items' => $items]);
    }
    vslErr(404, 'NOT_FOUND');
}

/* ---------------- POST ---------------- */
/** Тело запроса: JSON + CSRF, предел 3 МБ. */
function admDictInput(): array {
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') vslErr(405, 'METHOD');
    if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');
    if (stripos((string)($_SERVER['CONTENT_TYPE'] ?? ''), 'application/json') !== 0) vslErr(415, 'BAD_JSON');
    $max = 3145728;
    $len = (int)($_SERVER['CONTENT_LENGTH'] ?? 0);
    if ($len > $max) vslErr(413, 'TOO_BIG');
    $raw = (string)file_get_contents('php://input', false, null, 0, $max + 1);
    if (strlen($raw) > $max) vslErr(413, 'TOO_BIG');
    $in = json_decode($raw, true, 64);
    if (!is_array($in)) vslErr(400, 'BAD_JSON');
    return $in;
}

$in = admDictInput();
$act = (string)($in['action'] ?? '');
if (!$canWrite) vslErr(403, 'ROLE');
$pdo = db();

if ($act === 'save') {
    $name = (string)($in['name'] ?? '');
    if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
    // Metro aggregate and city subsets must be changed together by the dedicated adapter.
    if ($name === 'metro' || str_starts_with($name, 'metro_')) vslErr(409, 'USE_METRO', 'Изменяйте станции в разделе «Метро»');
    $d = dicEnsure($pdo, $name);
    $data = is_array($in['data'] ?? null) ? $in['data'] : [];
    $code = trim((string)($in['id'] ?? ''));
    if ($code !== '' && !preg_match(VEH_ITEM_RE, $code)) vslErr(400, 'BAD_ID');
    $isNew = $code === '';
    $cur = null;
    if (!$isNew) {
        $st = $pdo->prepare('SELECT * FROM vs_dict_item WHERE dict_id = ? AND code = ?');
        $st->execute([(int)$d['id'], $code]);
        $cur = $st->fetch(PDO::FETCH_ASSOC) ?: null;
        if (!$cur) vslErr(404, 'NOT_FOUND');
    }
    $n = array_key_exists('n', $data) ? vslText($data['n'], 120) : (string)($cur['n'] ?? '');
    if (mb_strlen($n) < 2) vslErr(422, 'BAD_NAME', 'Название — от 2 до 120 знаков');
    $syn = null;
    if (array_key_exists('syn', $data)) {
        if (!is_array($data['syn'])) vslErr(422, 'BAD_SYN');
        $synArr = [];
        foreach (array_slice($data['syn'], 0, 20) as $s) {
            $s = vslText($s, 60);
            if (mb_strlen($s) >= 2) $synArr[] = $s;
        }
        $syn = implode('|', array_values(array_unique($synArr)));
    }
    $p = array_key_exists('p', $data) ? max(0, min(3, (int)$data['p'])) : (int)($cur['p'] ?? 0);
    $g = array_key_exists('g', $data) ? vslText($data['g'], 80) : (string)($cur['g'] ?? '');
    $exOld = json_decode((string)($cur['extra'] ?? ''), true);
    $ex = is_array($exOld) ? $exOld : [];
    foreach (['sub', 'city', 'line', 'dev', 'metro', 'district', 'okrug'] as $k) {
        if (array_key_exists($k, $data)) $ex[$k] = vslText($data[$k], 160);
    }
    if (array_key_exists('cities', $data)) {
        $ex['cities'] = is_array($data['cities']) ? array_slice(array_map(fn($x) => vslText($x, 160), $data['cities']), 0, 20) : vslText($data['cities'], 160);
    }
    foreach (['lc', 'hex'] as $k) {
        if (array_key_exists($k, $data)) {
            $vv = trim((string)$data[$k]);
            if ($vv !== '' && !preg_match('/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/', $vv)) vslErr(422, 'BAD_COLOR', 'Цвет — #RGB или #RRGGBB');
            $ex[$k] = $vv;
        }
    }
    if (array_key_exists('k', $data)) {
        $kk = [];
        foreach ((array)$data['k'] as $x) {
            $x = (string)$x;
            if (preg_match('/^[a-z_]{1,20}$/', $x)) $kk[] = $x;
        }
        $ex['k'] = array_slice(array_values(array_unique($kk)), 0, 12);
    }
    $exJson = $ex ? json_encode($ex, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES) : null;
    $dup = $pdo->prepare('SELECT code FROM vs_dict_item WHERE dict_id = ? AND n = ? AND g = ? AND code <> ? LIMIT 1');
    $dup->execute([(int)$d['id'], $n, $g, $code]);
    if ($dup->fetchColumn()) vslErr(409, 'EXISTS', 'Такая запись уже есть');

    if ($isNew) {
        $base = vehSlug($n, 60);
        $code = $base;
        $i = 2;
        $chk = $pdo->prepare('SELECT 1 FROM vs_dict_item WHERE dict_id = ? AND code = ?');
        while (true) {
            $chk->execute([(int)$d['id'], $code]);
            if (!$chk->fetchColumn()) break;
            $code = $base . '-' . $i++;
            if ($i > 80) vslErr(409, 'EXISTS');
        }
        $pdo->prepare('INSERT INTO vs_dict_item (dict_id, code, n, syn, p, g, sort, extra, hidden, src, updated_at) VALUES (?, ?, ?, ?, ?, ?, 100, ?, 0, ?, UTC_TIMESTAMP())')
            ->execute([(int)$d['id'], $code, $n, (string)($syn ?? ''), $p, $g, $exJson, 'admin']);
    } else {
        $set = ['n = ?', 'p = ?', 'g = ?', 'extra = ?', "src = 'admin'", 'updated_at = UTC_TIMESTAMP()'];
        $par = [$n, $p, $g, $exJson];
        if ($syn !== null) { $set[] = 'syn = ?'; $par[] = $syn; }
        $par[] = $code;
        $par[] = (int)$d['id'];
        $pdo->prepare('UPDATE vs_dict_item SET ' . implode(', ', $set) . ' WHERE code = ? AND dict_id = ?')->execute($par);
    }
    $v = dicBump($pdo, (int)$d['id']);
    vsdLog($A, 'dict_save', $name, ['id' => $code, 'n' => $n]);
    vslOk(['ok' => true, 'id' => $code, 'v' => $v, 'pending' => dicPending($pdo)]);
}

if ($act === 'hide') {
    $name = (string)($in['name'] ?? '');
    if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
    // Metro aggregate and city subsets must be changed together by the dedicated adapter.
    if ($name === 'metro' || str_starts_with($name, 'metro_')) vslErr(409, 'USE_METRO', 'Изменяйте станции в разделе «Метро»');
    $d = dicDict($pdo, $name);
    if (!$d) vslErr(404, 'NOT_FOUND');
    $code = trim((string)($in['id'] ?? ''));
    if (!preg_match(VEH_ITEM_RE, $code)) vslErr(400, 'BAD_ID');
    $hid = !empty($in['hid']) ? 1 : 0;
    $pdo->prepare('UPDATE vs_dict_item SET hidden = ?, updated_at = UTC_TIMESTAMP() WHERE dict_id = ? AND code = ?')->execute([$hid, (int)$d['id'], $code]);
    $v = dicBump($pdo, (int)$d['id']);
    vsdLog($A, 'dict_hide', $name, ['id' => $code, 'hid' => $hid]);
    vslOk(['ok' => true, 'v' => $v, 'pending' => dicPending($pdo)]);
}

if ($act === 'miss_done') {
    $name = (string)($in['name'] ?? '');
    if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
    $q = vslText($in['q'] ?? '', 60);
    if ($q === '') vslErr(400, 'BAD_Q');
    $pdo->prepare("UPDATE vs_suggest_miss SET status = 'done' WHERE set_code = ? AND q_norm = ?")->execute([dicMissSet($name), $q]);
    vslOk(['ok' => true]);
}

if ($act === 'reindex') {
    $name = trim((string)($in['name'] ?? ''));
    $at = date('d.m.Y H:i');
    if ($name === '') {
        @set_time_limit(180);
        $okD = 0; $badD = [];
        foreach ($pdo->query('SELECT name FROM vs_dict WHERE hidden = 0 ORDER BY name')->fetchAll(PDO::FETCH_COLUMN) as $n) {
            try { if (vehDictRebuild($pdo, (string)$n)) $okD++; else $badD[] = (string)$n; }
            catch (Throwable $e) { $badD[] = (string)$n; }
        }
        $okM = 0; $badM = [];
        foreach ($pdo->query('SELECT tr, code FROM vs_veh_make WHERE hidden = 0 ORDER BY tr, code')->fetchAll(PDO::FETCH_ASSOC) as $r) {
            try { if (vehRebuildMake($pdo, (string)$r['tr'], (string)$r['code'])) $okM++; else $badM[] = $r['tr'] . '/' . $r['code']; }
            catch (Throwable $e) { $badM[] = $r['tr'] . '/' . $r['code']; }
        }
        $all = ($badD === [] && $badM === []);
        if ($all) $pdo->exec('UPDATE vs_veh_meta SET built_at = UTC_TIMESTAMP(), status = ' . $pdo->quote('ок: подсказки пересобраны ' . $at) . ' WHERE id = 1');
        vsdLog($A, 'dict_reindex_all', 'all', ['dict' => $okD, 'make' => $okM]);
        vslOk(['ok' => $all, 'at' => $at,
               'result' => $all ? ('ок: подсказки обновлены, справочников ' . $okD . ', марок ' . $okM)
                                : ('частично: справочников ' . $okD . ', марок ' . $okM . ', с ошибкой ' . (count($badD) + count($badM))),
               'dicts' => $okD, 'makes' => $okM, 'bad' => array_slice(array_merge($badD, $badM), 0, 10),
               'pending' => dicPending($pdo)]);
    }
    if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
    $ok = vehDictRebuild($pdo, $name);
    if ($ok) $pdo->exec('UPDATE vs_veh_meta SET built_at = UTC_TIMESTAMP(), status = ' . $pdo->quote('ок: справочник ' . $name . ' пересобран ' . $at) . ' WHERE id = 1');
    vslOk(['ok' => (bool)$ok, 'at' => $at, 'result' => $ok ? 'ок: подсказки справочника обновлены' : 'не удалось: справочник пуст или недоступен', 'pending' => dicPending($pdo)]);
}

if ($act === 'import_preview') {
    $name = (string)($in['name'] ?? '');
    if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
    // Metro aggregate and city subsets must be changed together by the dedicated adapter.
    if ($name === 'metro' || str_starts_with($name, 'metro_')) vslErr(409, 'USE_METRO', 'Изменяйте станции в разделе «Метро»');
    $csv = (string)($in['csv'] ?? '');
    if (strlen($csv) > 3145728) vslErr(413, 'TOO_BIG');
    $csv = preg_replace('/^\xEF\xBB\xBF/', '', $csv) ?? $csv;
    $lines = preg_split('/\r\n|\n|\r/', $csv) ?: [];
    $rows = [];
    foreach ($lines as $ln) if (trim($ln) !== '') $rows[] = $ln;
    if (count($rows) < 2) vslErr(422, 'BAD_CSV', 'Нужна шапка и хотя бы одна строка');
    $head = array_map(fn($x) => mb_strtolower(trim((string)$x)), explode(';', array_shift($rows)));
    $idx = [];
    foreach ($head as $i => $h) $idx[$h] = $i;
    $has = fn(string $k) => isset($idx[$k]);
    $d = dicEnsure($pdo, $name);
    $exist = [];
    $st = $pdo->prepare('SELECT code, n, g, syn FROM vs_dict_item WHERE dict_id = ?');
    $st->execute([(int)$d['id']]);
    while ($r = $st->fetch(PDO::FETCH_ASSOC)) {
        $exist['id:' . $r['code']] = $r;
        $exist['n:' . mb_strtolower((string)$r['n']) . '|' . mb_strtolower((string)$r['g'])] = $r;
    }
    $plan = []; $add = []; $change = []; $errors = [];
    $counts = ['add' => 0, 'change' => 0, 'same' => 0, 'errors' => 0];
    $lineNo = 1;
    foreach ($rows as $ln) {
        $lineNo++;
        $c = explode(';', $ln);
        $get = fn(string $k) => $has($k) ? trim((string)($c[$idx[$k]] ?? '')) : '';
        $n = vslText($get('название'), 120);
        if (mb_strlen($n) < 2) { $errors[] = ['line' => $lineNo, 'msg' => 'Название — от 2 до 120 знаков']; $counts['errors']++; continue; }
        $id = preg_replace('/[^a-z0-9_-]/', '', mb_strtolower($get('id'))) ?: '';
        $g = vslText($get('группа'), 80);
        $synIn = array_values(array_filter(array_map('trim', explode('|', $get('синонимы'))), 'strlen'));
        $found = ($id !== '' && isset($exist['id:' . $id])) ? $exist['id:' . $id] : ($exist['n:' . mb_strtolower($n) . '|' . mb_strtolower($g)] ?? null);
        if (!$found) {
            $counts['add']++;
            if (count($add) < 200) $add[] = ['n' => $n, 'path' => $g];
            $plan[] = ['op' => 'add', 'n' => $n, 'g' => $g, 'syn' => $synIn, 'p' => max(0, min(3, (int)$get('популярность'))), 'sub' => vslText($get('подпись'), 160)];
            continue;
        }
        $curSyn = dicSync((string)$found['syn']);
        $newSyn = array_values(array_unique(array_merge($curSyn, $synIn)));
        if (count($newSyn) !== count($curSyn)) {
            $counts['change']++;
            if (count($change) < 200) $change[] = ['id' => (string)$found['code'], 'n' => (string)$found['n'], 'field' => 'синонимы', 'was' => implode(', ', $curSyn), 'now' => implode(', ', $newSyn)];
            $plan[] = ['op' => 'syn', 'id' => (string)$found['code'], 'syn' => $newSyn];
        } else {
            $counts['same']++;
        }
    }
    $token = bin2hex(random_bytes(12));
    $file = sys_get_temp_dir() . '/vs_dict_imp_' . (int)$A['id'] . '_' . $token . '.json';
    @file_put_contents($file, json_encode(['name' => $name, 'uid' => (int)$A['id'], 'at' => time(), 'plan' => $plan], JSON_UNESCAPED_UNICODE));
    vslOk(['token' => $token, 'counts' => $counts, 'add' => $add, 'change' => $change, 'errors' => $errors]);
}

if ($act === 'import_apply') {
    $token = preg_replace('/[^a-f0-9]/', '', (string)($in['token'] ?? ''));
    if (strlen($token) < 8) vslErr(410, 'TOKEN');
    $file = sys_get_temp_dir() . '/vs_dict_imp_' . (int)$A['id'] . '_' . $token . '.json';
    if (!is_file($file)) vslErr(410, 'TOKEN', 'План устарел — повторите предпросмотр');
    $raw = json_decode((string)file_get_contents($file), true);
    @unlink($file);
    if (!is_array($raw) || (time() - (int)($raw['at'] ?? 0)) > 1800) vslErr(410, 'TOKEN', 'План устарел — повторите предпросмотр');
    $name = (string)($raw['name'] ?? '');
    if (!preg_match(VEH_DICT_RE, $name)) vslErr(400, 'BAD_NAME');
    // Metro aggregate and city subsets must be changed together by the dedicated adapter.
    if ($name === 'metro' || str_starts_with($name, 'metro_')) vslErr(409, 'USE_METRO', 'Изменяйте станции в разделе «Метро»');
    $d = dicEnsure($pdo, $name);
    $added = 0; $changed = 0;
    foreach ((array)($raw['plan'] ?? []) as $op) {
        if (($op['op'] ?? '') === 'add') {
            $base = vehSlug((string)$op['n'], 60);
            $code = $base; $i = 2;
            $chk = $pdo->prepare('SELECT 1 FROM vs_dict_item WHERE dict_id = ? AND code = ?');
            while (true) {
                $chk->execute([(int)$d['id'], $code]);
                if (!$chk->fetchColumn()) break;
                $code = $base . '-' . $i++;
                if ($i > 200) break;
            }
            $ex = ($op['sub'] ?? '') !== '' ? json_encode(['sub' => (string)$op['sub']], JSON_UNESCAPED_UNICODE) : null;
            $pdo->prepare('INSERT INTO vs_dict_item (dict_id, code, n, syn, p, g, sort, extra, hidden, src, updated_at) VALUES (?, ?, ?, ?, ?, ?, 100, ?, 0, ?, UTC_TIMESTAMP())')
                ->execute([(int)$d['id'], $code, (string)$op['n'], implode('|', (array)($op['syn'] ?? [])), (int)($op['p'] ?? 0), (string)($op['g'] ?? ''), $ex, 'admin']);
            $added++;
        } elseif (($op['op'] ?? '') === 'syn') {
            $pdo->prepare('UPDATE vs_dict_item SET syn = ?, updated_at = UTC_TIMESTAMP() WHERE dict_id = ? AND code = ?')
                ->execute([implode('|', (array)($op['syn'] ?? [])), (int)$d['id'], (string)$op['id']]);
            $changed++;
        }
    }
    $v = dicBump($pdo, (int)$d['id']);
    vsdLog($A, 'dict_import', $name, ['added' => $added, 'changed' => $changed]);
    vslOk(['ok' => true, 'added' => $added, 'changed' => $changed, 'v' => $v, 'pending' => dicPending($pdo)]);
}

if ($act === 'brand_map_save') {
    $slug = strtolower(trim((string)($in['slug'] ?? '')));
    if (!preg_match('/^[a-z0-9-]{1,120}$/', $slug)) vslErr(400, 'BAD_SLUG');
    $okSec = $pdo->prepare('SELECT 1 FROM vs_shop_sections WHERE slug = ? LIMIT 1');
    $okSec->execute([$slug]);
    if (!$okSec->fetchColumn()) vslErr(404, 'NOT_FOUND', 'Нет такой категории витрины');
    $dArr = [];
    foreach ((array)($in['d'] ?? []) as $x) if (in_array($x, ['brands_electronics', 'brands_fashion', 'brands_other'], true) && !in_array($x, $dArr, true)) $dArr[] = $x;
    if (!$dArr) vslErr(422, 'NO_DICT', 'Выберите хотя бы один справочник');
    $kArr = [];
    foreach ((array)($in['k'] ?? []) as $x) if (preg_match('/^[a-z_]{1,20}$/', (string)$x)) $kArr[] = (string)$x;
    $pdo->prepare('INSERT INTO vs_shop_brand_map (slug, d, k, updated_by, updated_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())
                   ON DUPLICATE KEY UPDATE d = VALUES(d), k = VALUES(k), updated_by = VALUES(updated_by), updated_at = UTC_TIMESTAMP()')
        ->execute([$slug, json_encode(array_slice($dArr, 0, 3), JSON_UNESCAPED_UNICODE), json_encode(array_slice(array_values(array_unique($kArr)), 0, 12), JSON_UNESCAPED_UNICODE), (int)$A['id']]);
    vsdLog($A, 'brand_map_save', $slug, ['d' => $dArr, 'k' => $kArr]);
    vslOk(['ok' => true, 'v' => date('YmdHis'), 'pending' => dicPending($pdo)]);
}

if ($act === 'brand_map_reset') {
    $slug = strtolower(trim((string)($in['slug'] ?? '')));
    if (!preg_match('/^[a-z0-9-]{1,120}$/', $slug)) vslErr(400, 'BAD_SLUG');
    try { $pdo->prepare('DELETE FROM vs_shop_brand_map WHERE slug = ?')->execute([$slug]); } catch (Throwable $e) {}
    vsdLog($A, 'brand_map_reset', $slug);
    vslOk(['ok' => true, 'v' => date('YmdHis'), 'pending' => dicPending($pdo)]);
}

if ($act === 'own_brand_done') {
    vslErr(404, 'NOT_FOUND', 'Своих брендов продавцов к разбору нет');
}

vslErr(404, 'NOT_FOUND');
