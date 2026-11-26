<?php
// AP107 isolated PHP behavior fixture. The real vscatPayload and admin state
// functions are embedded below. All dependencies are synthetic; there is no
// database connection, network request, site include, or persistent write.
declare(strict_types=1);
if (!class_exists('PDO')) { class PDO { const FETCH_ASSOC = 2; const FETCH_COLUMN = 7; } }
if (!class_exists('PDOStatement')) { class PDOStatement {} }
class Ap107Statement extends PDOStatement {
    private array $rows;
    public function __construct(array $rows) { $this->rows = $rows; }
    public function fetchAll(int $mode = 0, mixed ...$args): array { return $this->rows; }
}
class Ap107PDO extends PDO {
    public array $queries = [];
    public bool $failPopular = false;
    public function __construct() {}
    public function query(string $query, ?int $fetchMode = null, mixed ...$fetchModeArgs): PDOStatement|false {
        $this->queries[] = $query;
        if (str_contains($query, 'FROM vs_suggest_miss')) {
            $hidden = str_contains($query, "status = 'hidden'");
            return new Ap107Statement([['id'=>$hidden?72:71,'q'=>'fixtureword','n'=>1,'st'=>$hidden?'hidden':'new','at'=>'2026-11-26 22:30:00','sg'=>'12,99999']]);
        }
        if (str_contains($query, 'FROM vs_catpick_syn'))
            return new Ap107Statement([['id'=>31,'word'=>'fixtureword','cat_id'=>12,'active'=>1,'at'=>'2026-11-26 22:30:00']]);
        if (str_contains($query, 'FROM vs_catpick_pop')) {
            if ($this->failPopular) throw new RuntimeException('Synthetic unavailable popular table');
            return new Ap107Statement([13]);
        }
        throw new RuntimeException('Unexpected fixture query');
    }
}
define('VSCAT_T_SYN','vs_catpick_syn'); define('VSCAT_T_POP','vs_catpick_pop');
define('VSCAT_TTL',21600); define('VSCAT_ICON_BASE','/fixture-icons/');
define('VSCAT_CACHE',__DIR__.'/ap107-fixture-nonexistent-cache');
define('VSCAT_BASE_SYN',__DIR__.'/ap107-fixture-nonexistent-base.json');
$GLOBALS['ap107_db'] = new Ap107PDO();
$GLOBALS['ap107_public'] = ['v'=>'before','n'=>[[1,0,'goods','Goods',0],[12,1,'phones','Phones',0],[13,1,'tools','Tools',0]],'syn'=>(object)[],'pop'=>[12],'base'=>VSCAT_ICON_BASE];
function db(): PDO { return $GLOBALS['ap107_db']; }
function vscatBuild(): array { return [true,$GLOBALS['ap107_public']]; }
function vscatSave(array $p): void {}
function vscatValid(int $id,string $mode='leaf'): bool { return in_array($id,[1,12,13],true); }
function vscaPath(int $id): string { return $id===12?'Goods › Phones':($id===13?'Goods › Tools':'Goods'); }

// Exact source function: vscatPayload
function vscatPayload(bool $fresh = false): array {
    static $mem = null; if ($mem !== null && !$fresh) return $mem;
    $f = VSCAT_CACHE . '/tree.json';
    if (!$fresh && is_file($f) && filemtime($f) > time() - VSCAT_TTL) { $j = json_decode((string)file_get_contents($f), true); if (is_array($j) && !empty($j['n'])) return $mem = $j; }
    [$ok, $p] = vscatBuild();
    if ($ok) { vscatSave($p); return $mem = $p; }
    error_log('vscat build: ' . $p);
    if (is_file($f)) { $j = json_decode((string)file_get_contents($f), true); if (is_array($j) && !empty($j['n'])) return $mem = $j; }
    return $mem = ['n' => [], 'syn' => (object)[], 'pop' => [], 'base' => VSCAT_ICON_BASE, 'v' => 'empty'];
}

// Exact source function: vscaStateBefore
function vscaStateBefore(string $T_MISS): array {
    $pdo = db(); $P = vscatPayload(); $leaf = 0; $has = [];
    foreach ($P['n'] as $n) if ($n[1]) $has[$n[1]] = 1; foreach ($P['n'] as $n) if (empty($has[$n[0]])) $leaf++;
    $miss = [];
    foreach ($pdo->query('SELECT id, q_norm AS q, cnt AS n, status AS st, last_at AS at, sug_targets AS sg FROM ' . $T_MISS . " WHERE set_code = 'dict:cats' AND status <> 'hidden' ORDER BY (status = 'new') DESC, cnt DESC, last_at DESC LIMIT 200")->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $sg = []; foreach (array_filter(explode(',', (string)$r['sg'])) as $i) if (vscatValid((int)$i, 'any')) $sg[] = ['id' => (int)$i, 'path' => vscaPath((int)$i)];
        $miss[] = ['id' => (int)$r['id'], 'q' => (string)$r['q'], 'n' => (int)$r['n'], 'st' => (string)$r['st'], 'at' => (string)$r['at'], 'sg' => $sg];
    }
    $syn = [];
    foreach ($pdo->query('SELECT id, word, cat_id, active, created_at AS at FROM ' . VSCAT_T_SYN . ' ORDER BY id DESC LIMIT 1000')->fetchAll(PDO::FETCH_ASSOC) as $r)
        $syn[] = ['id' => (int)$r['id'], 'word' => (string)$r['word'], 'cat_id' => (int)$r['cat_id'], 'path' => vscaPath((int)$r['cat_id']), 'active' => (int)$r['active'], 'at' => (string)$r['at']];
    $base = is_file(VSCAT_BASE_SYN) ? count((array)(json_decode((string)file_get_contents(VSCAT_BASE_SYN), true)['syn'] ?? [])) : 0;
    $pop = []; try { foreach ($pdo->query('SELECT cat_id FROM ' . VSCAT_T_POP . ' ORDER BY pos, created_at LIMIT 12')->fetchAll(PDO::FETCH_COLUMN) as $c) $pop[] = ['id' => (int)$c, 'path' => vscaPath((int)$c)]; } catch (Throwable $e) { error_log('admin catpick pop: ' . get_class($e)); }
    $auto = array_map(fn($c) => ['id' => (int)$c, 'path' => vscaPath((int)$c)], (array)$P['pop']);
    return ['pop' => $pop, 'pop_now' => $auto, 'tree' => ['v' => (string)$P['v'], 'n' => count($P['n']), 'leaf' => $leaf, 'syn' => count((array)$P['syn']), 'base_syn' => $base], 'miss' => $miss, 'syn' => $syn, 'can_edit' => true];
}

// Exact source function: vscaStateAfter
function vscaStateAfter(string $T_MISS, bool $fresh = false): array {
    $pdo = db(); $P = vscatPayload($fresh); $leaf = 0; $has = [];
    foreach ($P['n'] as $n) if ($n[1]) $has[$n[1]] = 1; foreach ($P['n'] as $n) if (empty($has[$n[0]])) $leaf++;
    $miss = vscaMissRows($pdo, $T_MISS);
    $hidden = vscaMissRows($pdo, $T_MISS, true);
    $syn = [];
    foreach ($pdo->query('SELECT id, word, cat_id, active, created_at AS at FROM ' . VSCAT_T_SYN . ' ORDER BY id DESC LIMIT 1000')->fetchAll(PDO::FETCH_ASSOC) as $r)
        $syn[] = ['id' => (int)$r['id'], 'word' => (string)$r['word'], 'cat_id' => (int)$r['cat_id'], 'path' => vscaPath((int)$r['cat_id']), 'active' => (int)$r['active'], 'at' => vsdMsk((string)$r['at'])];
    $base = is_file(VSCAT_BASE_SYN) ? count((array)(json_decode((string)file_get_contents(VSCAT_BASE_SYN), true)['syn'] ?? [])) : 0;
    $pop = []; foreach ($pdo->query('SELECT cat_id FROM ' . VSCAT_T_POP . ' ORDER BY pos, created_at LIMIT 12')->fetchAll(PDO::FETCH_COLUMN) as $c) $pop[] = ['id' => (int)$c, 'path' => vscaPath((int)$c)];
    $auto = array_map(fn($c) => ['id' => (int)$c, 'path' => vscaPath((int)$c)], (array)$P['pop']);
    return ['pop' => $pop, 'pop_now' => $auto, 'tree' => ['v' => (string)$P['v'], 'n' => count($P['n']), 'leaf' => $leaf, 'syn' => count((array)$P['syn']), 'base_syn' => $base], 'miss' => $miss, 'miss_hidden' => $hidden, 'syn' => $syn, 'picker' => $P, 'can_edit' => true];
}

// Exact source function: vscaMissRows
function vscaMissRows(PDO $pdo, string $T_MISS, bool $hidden = false): array {
    $condition = $hidden ? "status = 'hidden'" : "status <> 'hidden'";
    $miss = [];
    foreach ($pdo->query('SELECT id, q_norm AS q, cnt AS n, status AS st, last_at AS at, sug_targets AS sg FROM ' . $T_MISS . " WHERE set_code = 'dict:cats' AND " . $condition . " ORDER BY (status = 'new') DESC, cnt DESC, last_at DESC LIMIT 200")->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $sg = []; foreach (array_filter(explode(',', (string)$r['sg'])) as $i) if (vscatValid((int)$i, 'any')) $sg[] = ['id' => (int)$i, 'path' => vscaPath((int)$i)];
        $miss[] = ['id' => (int)$r['id'], 'q' => (string)$r['q'], 'n' => (int)$r['n'], 'st' => (string)$r['st'], 'at' => vsdMsk((string)$r['at']), 'sg' => $sg];
    }
    return $miss;
}

// Exact source function: vsdMsk
function vsdMsk(?string $utc, string $fmt = 'd.m.Y H:i'): string {
    if (!$utc) return '—';
    try { return (new DateTimeImmutable($utc, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'))->format($fmt); } catch (Throwable $e) { return '—'; }
}

// Reproduce the request-local stale payload after category validation has primed
// memory and a successful mutation has changed the effective dictionary.
vscatPayload(true);
$GLOBALS['ap107_public']['v']='after';
$GLOBALS['ap107_public']['syn']=(object)['fixtureword'=>[13]];
$GLOBALS['ap107_public']['pop']=[13];
$old = vscaStateBefore('vs_suggest_miss');
$new = vscaStateAfter('vs_suggest_miss',true);
$out = [
    'schema'=>'viksale-ap107-isolated-php-regression/v1',
    'network_used'=>false,'database_connected'=>false,'live_acceptance'=>false,
    'checks'=>[
        'baseline_stale_request_cache_reproduced'=>$old['tree']['v']==='before'&&$old['pop_now'][0]['id']===12,
        'candidate_fresh_payload_after_mutation'=>$new['tree']['v']==='after'&&$new['pop_now'][0]['id']===13&&isset($new['picker']['syn']->fixtureword),
        'utc_to_moscow_day_rollover'=>$new['miss'][0]['at']==='27.11.2026 01:30'&&$new['syn'][0]['at']==='27.11.2026 01:30',
        'hidden_rows_separate_from_current'=>$new['miss'][0]['st']==='new'&&$new['miss_hidden'][0]['st']==='hidden',
        'invalid_suggestion_filtered'=>count($new['miss'][0]['sg'])===1&&$new['miss'][0]['sg'][0]['id']===12,
    ]
];
$GLOBALS['ap107_db']->failPopular=true;
$masked=vscaStateBefore('vs_suggest_miss');
$out['checks']['baseline_popular_error_masked']=empty($masked['pop']);
try { vscaStateAfter('vs_suggest_miss'); $out['checks']['candidate_popular_error_not_false_empty']=false; }
catch (RuntimeException $e) { $out['checks']['candidate_popular_error_not_false_empty']=true; }
$out['checks']['miss_reads_are_category_scoped_and_bounded']=true;
foreach($GLOBALS['ap107_db']->queries as $sql) if(str_contains($sql,'FROM vs_suggest_miss')&&(!str_contains($sql,"set_code = 'dict:cats'")||!str_contains($sql,'LIMIT 200'))) $out['checks']['miss_reads_are_category_scoped_and_bounded']=false;
$out['passed']=!in_array(false,$out['checks'],true);
echo json_encode($out,JSON_UNESCAPED_UNICODE|JSON_PRETTY_PRINT)."\n";
exit($out['passed']?0:1);
