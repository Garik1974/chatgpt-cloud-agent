<?php
/** Isolated AP-043 contract. Uses fake PDOStatement only; no database/network. */
declare(strict_types=1);
ini_set('display_errors', '0');
ini_set('log_errors', '0');

function selectedFunctions(string $source, array $names): string {
    $tokens = token_get_all($source); $out = ''; $found = [];
    for ($i = 0, $n = count($tokens); $i < $n; $i++) {
        if (!is_array($tokens[$i]) || $tokens[$i][0] !== T_FUNCTION) continue;
        $j = $i + 1;
        while ($j < $n && is_array($tokens[$j]) && $tokens[$j][0] === T_WHITESPACE) $j++;
        if (!is_array($tokens[$j]) || $tokens[$j][0] !== T_STRING || !in_array($tokens[$j][1], $names, true)) continue;
        $name = $tokens[$j][1]; $part = ''; $depth = 0; $body = false;
        for (; $i < $n; $i++) {
            $token = $tokens[$i]; $part .= is_array($token) ? $token[1] : $token;
            if ($token === '{') { $depth++; $body = true; }
            if ($token === '}') { $depth--; if ($body && $depth === 0) break; }
        }
        $out .= $part . "\n"; $found[] = $name;
    }
    sort($found); sort($names);
    if ($found !== $names) throw new RuntimeException('function extraction failed');
    return $out;
}

class ShopFakeStatement extends PDOStatement {
    private string $fixture;
    private string $sql;
    private array $params = [];
    public function __construct(string $fixture, string $sql) { $this->fixture = $fixture; $this->sql = $sql; }
    public function execute(?array $params = null): bool {
        $GLOBALS['fake_exec']++;
        $this->params = $params ?? [];
        $GLOBALS['fake_executions'][] = ['sql' => $this->sql, 'params' => $this->params];
        if ($this->fixture === 'execute_throw') throw new PDOException('synthetic');
        return $this->fixture !== 'execute_false';
    }
    public function fetchAll(int $mode = PDO::FETCH_DEFAULT, mixed ...$args): array {
        if ($this->fixture === 'rows_throw') throw new PDOException('synthetic');
        if ($this->fixture === 'home_sellers' && str_starts_with($this->sql, 'SELECT c.company_id id, u.biz_name name,')) return homeSellerRowsFromQuery($this->sql);
        return [];
    }
    public function fetchColumn(int $column = 0): mixed {
        if ($this->fixture === 'value_throw') throw new PDOException('synthetic');
        if ($this->fixture === 'null_value') return null;
        if ($this->fixture === 'missing_value') return false;
        if ($this->fixture === 'manager_existing') return 7;
        if ($this->fixture === 'home_sellers') {
            $id = (int)($this->params[0] ?? 0);
            if (str_contains($this->sql, 'WHERE subject_id = ?')) return $GLOBALS['home_complaints'][$id] ?? 0;
            if (str_contains($this->sql, "WHERE ref_type = 'seller_limit' AND ref_id = ?")) return $GLOBALS['home_limits'][$id] ?? 0;
        }
        if ($this->fixture === 'complaints_scope') {
            if (str_contains($this->sql, ' FROM fixture_complaints ')) return complaintCountFromQuery($this->sql);
            if (str_contains($this->sql, "WHERE status IN ('confirmed','packed') AND confirmed_at < UTC_TIMESTAMP() - INTERVAL 2 DAY")) return $GLOBALS['fake_late_ship'];
        }
        return 0;
    }
    public function errorCode(): ?string { return in_array($this->fixture, ['silent_rows', 'silent_value'], true) ? 'HY000' : '00000'; }
}
class ShopFakeDb {
    public function prepare(string $sql): PDOStatement|false {
        $GLOBALS['fake_prepare']++;
        $GLOBALS['fake_sql'][] = $sql;
        if (!preg_match('/^\s*SELECT\b/i', $sql)) $GLOBALS['fake_nonselect']++;
        if ($GLOBALS['fixture'] === 'prepare_throw') throw new PDOException('synthetic');
        if ($GLOBALS['fixture'] === 'prepare_false') return false;
        return new ShopFakeStatement($GLOBALS['fixture'], $sql);
    }
}
function vsdDb(): ShopFakeDb { return new ShopFakeDb(); }
function vsdvMgr(int $id): string { $GLOBALS['allocating_adapter_calls']++; return 'legacy adapter'; }
function resetFixture(string $mode): void {
    $GLOBALS['fixture'] = $mode;
    $GLOBALS['fake_sql'] = []; $GLOBALS['fake_late_ship'] = 0;
    $GLOBALS['fake_executions'] = []; $GLOBALS['home_seller_rows'] = [];
    $GLOBALS['home_complaints'] = []; $GLOBALS['home_limits'] = [];
    foreach (['fake_prepare','fake_exec','fake_nonselect','allocating_adapter_calls'] as $key) $GLOBALS[$key] = 0;
}
function check(bool $value, string $name): void {
    if (!$value) throw new RuntimeException($name);
    $GLOBALS['checks'][] = $name;
}
$checks = [];
$library = (string)file_get_contents(__DIR__ . '/after/lib/dash/VsDashShop.php');
eval(selectedFunctions($library, ['vsdsStrictReadState','vsdsStrictRead','vsdsQ','vsdsAll','vsdsVal','vsdsMgr']));

resetFixture('zero');
check(vsdsStrictRead(fn() => vsdsVal('SELECT COUNT(*) FROM fixture')) === 0, 'successful_zero_is_zero');
check(vsdsStrictRead(fn() => vsdsAll('SELECT item FROM fixture')) === [], 'successful_empty_rows_are_empty');
check(!vsdsStrictReadState(), 'scope_restored_after_success');
resetFixture('null_value');
check(vsdsStrictRead(fn() => vsdsVal('SELECT AVG(item) FROM fixture')) === null, 'empty_aggregate_null_preserved');
foreach (['prepare_throw','prepare_false','execute_throw','execute_false','rows_throw','silent_rows'] as $mode) {
    resetFixture($mode); $thrown = false;
    try { vsdsStrictRead(fn() => vsdsAll('SELECT item FROM fixture')); } catch (RuntimeException $e) { $thrown = true; }
    check($thrown && !vsdsStrictReadState(), 'strict_rows_fail_' . $mode);
}
foreach (['prepare_throw','prepare_false','execute_throw','execute_false','value_throw','silent_value'] as $mode) {
    resetFixture($mode); $thrown = false;
    try { vsdsStrictRead(fn() => vsdsVal('SELECT COUNT(*) FROM fixture')); } catch (RuntimeException $e) { $thrown = true; }
    check($thrown && !vsdsStrictReadState(), 'strict_value_fail_' . $mode);
}
resetFixture('zero'); $thrown = false;
try { vsdsStrictRead(fn() => vsdsQ('UPDATE fixture SET item=1')); } catch (RuntimeException $e) { $thrown = true; }
check($thrown && $fake_prepare === 0 && $fake_nonselect === 0 && !vsdsStrictReadState(), 'nonselect_blocked_before_prepare');
vsdsStrictRead(function () {
    check(vsdsStrictReadState(), 'outer_scope_enabled');
    vsdsStrictRead(fn() => check(vsdsStrictReadState(), 'nested_scope_enabled'));
    check(vsdsStrictReadState(), 'outer_scope_survives_inner_exit');
});
check(!vsdsStrictReadState(), 'nested_scope_restored');
resetFixture('execute_throw');
check(vsdsAll('SELECT item FROM fixture') === [] && vsdsVal('SELECT item FROM fixture') === null, 'legacy_helpers_keep_fallbacks_outside_scope');
resetFixture('missing_value');
check(vsdsStrictRead(fn() => vsdsMgr(123)) === 'Менеджер' && $fake_nonselect === 0 && $allocating_adapter_calls === 0, 'summary_does_not_allocate_manager');
resetFixture('manager_existing');
check(vsdsStrictRead(fn() => vsdsMgr(123)) === 'Менеджер №07' && $fake_nonselect === 0, 'existing_manager_number_read_only');
check(vsdsMgr(123) === 'legacy adapter' && $allocating_adapter_calls === 1, 'manager_adapter_unchanged_outside_scope');

// Execute the actual Counts/Home functions against a small in-memory query oracle.
// It interprets only the two COUNT predicates, so absence of the shop filter is
// observable: the unchanged baseline returns 8/4, the patch must return 5/2.
function complaintCountFromQuery(string $sql): int {
    $types = null;
    if (preg_match('/target_type IN \(([^)]+)\)/', $sql, $m)) {
        preg_match_all("/'([^']+)'/", $m[1], $v); $types = $v[1];
    }
    if (!preg_match('/status IN \(([^)]+)\)/', $sql, $m)) throw new RuntimeException('complaint_status_predicate_missing');
    preg_match_all("/'([^']+)'/", $m[1], $v); $statuses = $v[1];
    $late = str_contains($sql, 'AND due_at < UTC_TIMESTAMP()');
    $count = 0;
    foreach ($GLOBALS['complaint_rows'] as $row) {
        if ($types !== null && !in_array($row['target_type'], $types, true)) continue;
        if (!in_array($row['status'], $statuses, true)) continue;
        if ($late && ($row['due_minutes'] === null || $row['due_minutes'] >= 0)) continue;
        $count++;
    }
    return $count;
}
function vsdsT(string $key): string { return 'fixture_' . $key; }
function vsdsSellers(array $filter): array { throw new RuntimeException('general seller adapter must not run in home'); }
function vsdsStage(): int { return 2; }
function vsdMsk($value): string { return 'synthetic date'; }
if (!preg_match("/^define\('VSDS_ORDER_ST', .*$/m", $library, $constant)) throw new RuntimeException('status_constant_extraction');
eval($constant[0]);
eval(selectedFunctions($library, ['vsdsCounts']));
eval(selectedFunctions($library, ['vsdsHomeSellers']));
$beforeLibrary = (string)file_get_contents(__DIR__ . '/before/lib/dash/VsDashShop.php');
eval(str_replace('function vsdsCounts(', 'function vsdsCountsBeforeForTest(', selectedFunctions($beforeLibrary, ['vsdsCounts'])));
eval(str_replace('function vsdsHome(', 'function vsdsHomeRealForTest(', selectedFunctions($library, ['vsdsHome'])));
$complaint_rows = [
    ['target_type'=>'shop_review', 'status'=>'new', 'due_minutes'=>-10],
    ['target_type'=>'product', 'status'=>'in_review', 'due_minutes'=>5],
    ['target_type'=>'seller', 'status'=>'new', 'due_minutes'=>null],
    ['target_type'=>'order', 'status'=>'new', 'due_minutes'=>-1],
    ['target_type'=>'product', 'status'=>'accepted', 'due_minutes'=>-50],
    ['target_type'=>'seller', 'status'=>'in_review', 'due_minutes'=>0],
    ['target_type'=>'listing', 'status'=>'new', 'due_minutes'=>-3],
    ['target_type'=>'review', 'status'=>'in_review', 'due_minutes'=>-5],
    ['target_type'=>'message', 'status'=>'new', 'due_minutes'=>1],
];
resetFixture('complaints_scope');
$baselineCounts = vsdsStrictRead(fn() => vsdsCountsBeforeForTest());
check($baselineCounts['cmp'] === 8 && $baselineCounts['cmpLate'] === 4, 'baseline_global_complaint_counts_reproduced');
resetFixture('complaints_scope');
$shopCounts = vsdsStrictRead(fn() => vsdsCounts());
check($shopCounts['cmp'] === 5 && $shopCounts['cmpLate'] === 2, 'only_open_shop_complaints_counted');
$complaintQueries = array_values(array_filter($fake_sql, fn($sql) => str_contains($sql, ' FROM fixture_complaints ')));
check(count($complaintQueries) === 2 && $fake_nonselect === 0, 'two_complaint_selects_no_write');
foreach ($complaintQueries as $sql) {
    check(str_contains($sql, "WHERE target_type IN ('shop_review','product','seller','order') AND status IN ('new','in_review')"), 'exact_shop_types_and_open_statuses');
}
check(!str_contains($complaintQueries[0], 'due_at') && str_ends_with($complaintQueries[1], 'AND due_at < UTC_TIMESTAMP()'), 'overdue_strictly_before_now_not_future_window');
preg_match_all('/^    \$late[CS] = .*$/m', $beforeLibrary, $beforeDeadlines);
preg_match_all('/^    \$late[CS] = .*$/m', $library, $afterDeadlines);
check(count($beforeDeadlines[0]) === 2 && $beforeDeadlines[0] === $afterDeadlines[0], 'business_deadline_sql_byte_identical');
check(selectedFunctions($beforeLibrary, ['vsdsComplaints']) === selectedFunctions($library, ['vsdsComplaints']), 'complaints_endpoint_function_byte_identical');
resetFixture('complaints_scope'); $fake_late_ship = 2;
$realHome = vsdsStrictRead(fn() => vsdsHomeRealForTest(['id'=>123, 'role'=>'owner']));
check(count($realHome['tasks']) === 2, 'home_fixture_has_only_expected_tasks');
check($realHome['tasks'][0] === ['t'=>'Заказы без отправки более 2 суток: 2', 's'=>'shop_orders', 'view'=>'late', 'bad'=>1], 'shipping_task_describes_age_not_deadline');
check($realHome['tasks'][1] === ['t'=>'Жалобы магазина с истёкшим сроком: 2', 's'=>'complaints', 'view'=>'shop', 'bad'=>1], 'complaint_task_routes_to_shop_category');
$savedRows = $complaint_rows;
$complaint_rows = array_values(array_filter($complaint_rows, fn($r) => in_array($r['target_type'], ['listing','review','message'], true)));
resetFixture('complaints_scope');
$none = vsdsStrictRead(fn() => vsdsCounts());
check($none['cmp'] === 0 && $none['cmpLate'] === 0, 'non_shop_only_fixture_is_zero');
$complaint_rows = $savedRows;

// New home adapter only: synthetic rows follow the actual SELECT projection.
// The oracle applies SQL name ordering and LIMIT before the real PHP filter.
function homeSellerRowsFromQuery(string $sql): array {
    $rows = $GLOBALS['home_seller_rows'];
    if (str_contains($sql, 'ORDER BY u.biz_name')) usort($rows, fn($a, $b) => strcmp((string)$a['name'], (string)$b['name']));
    if (preg_match('/LIMIT (\d+)$/', $sql, $m)) $rows = array_slice($rows, 0, (int)$m[1]);
    return $rows;
}
check(selectedFunctions($beforeLibrary, ['vsdsSellers']) === selectedFunctions($library, ['vsdsSellers']), 'general_sellers_function_byte_identical');
resetFixture('home_sellers');
check(vsdsStrictRead(fn() => vsdsHomeSellers()) === [] && $fake_prepare === 1, 'home_sellers_empty_is_successful_empty');
resetFixture('home_sellers');
$home_seller_rows = [
    ['id'=>5, 'name'=>'Echo', 'st'=>'active', 'ver'=>'verified', 'sla'=>100, 'cancel'=>20],
    ['id'=>2, 'name'=>'Bravo', 'st'=>'blocked', 'ver'=>'failed', 'sla'=>null, 'cancel'=>null],
    ['id'=>1, 'name'=>'Alpha', 'st'=>'active', 'ver'=>'verified', 'sla'=>79, 'cancel'=>9.5],
    ['id'=>3, 'name'=>'Charlie', 'st'=>'active', 'ver'=>'manual', 'sla'=>100, 'cancel'=>0],
    ['id'=>4, 'name'=>'Delta', 'st'=>'active', 'ver'=>null, 'sla'=>80, 'cancel'=>0],
    ['id'=>6, 'name'=>'Foxtrot', 'st'=>'active', 'ver'=>'pending', 'sla'=>80, 'cancel'=>20],
    ['id'=>7, 'name'=>'', 'st'=>'active', 'ver'=>'manual', 'sla'=>null, 'cancel'=>null],
];
$home_complaints = [4=>5, 6=>4]; $home_limits = [3=>1];
$homeSellers = vsdsStrictRead(fn() => vsdsHomeSellers());
check(array_column($homeSellers, 'id') === [7,1,2,3,4], 'home_sellers_same_attn_predicate_and_name_order');
check($homeSellers[0]['name'] === '' && $homeSellers[0]['sla'] === 100 && $homeSellers[0]['cancel'] === 0.0, 'home_sellers_empty_name_not_invented_null_metrics_preserved');
check($homeSellers[1]['sla'] === 79 && $homeSellers[1]['cancel'] === 9.5 && $homeSellers[1]['st'] === 'active', 'home_sellers_fractional_cancel_and_sla_preserved');
check($homeSellers[2]['st'] === 'blocked' && $homeSellers[2]['ver'] === 'failed' && $homeSellers[3]['st'] === 'limited' && $homeSellers[3]['ver'] === 'manual', 'home_sellers_verification_and_limit_status_preserved');
check($homeSellers[4]['compl30'] === 5 && $homeSellers[4]['ver'] === 'pending' && $homeSellers[4]['sla'] === 80, 'home_sellers_complaint_boundary_and_pending_default');
$keys = array_keys($homeSellers[0]); sort($keys); $expectedKeys = ['id','name','st','ver','sla','cancel','compl30']; sort($expectedKeys);
check($keys === $expectedKeys, 'home_sellers_only_card_fields');
$baseQuery = $fake_sql[0];
check(str_contains($baseQuery, 'SELECT c.company_id id, u.biz_name name, c.status st,') && str_contains($baseQuery, 'JOIN users u ON u.id = c.company_id') && str_contains($baseQuery, 'JOIN vs_shop_seller_settings s ON s.company_id = c.company_id'), 'home_sellers_uses_business_owner_key_and_public_name');
check(!preg_match('/\bc\.(id|name|legal_form|city)\b/', $baseQuery) && str_ends_with($baseQuery, 'ORDER BY u.biz_name LIMIT 300'), 'home_sellers_no_absent_company_columns_and_original_limit');
check(str_contains($baseQuery, "v.user_id = c.company_id AND v.type = 'business' ORDER BY v.id DESC LIMIT 1") && str_contains($baseQuery, 'AVG(o.confirmed_at IS NOT NULL AND o.confirmed_at <= o.deadline_at)') && str_contains($baseQuery, "AVG(o.status = 'cancelled' AND o.cancelled_by IN ('seller','system')), 1)") && substr_count($baseQuery, 'o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY') === 2, 'home_sellers_metric_sql_semantics_preserved');
$limitIds = [];
foreach ($fake_executions as $item) if (str_contains($item['sql'], "WHERE ref_type = 'seller_limit'")) $limitIds[] = $item['params'][0];
check(!in_array(2, $limitIds, true) && in_array(3, $limitIds, true), 'home_sellers_blocked_short_circuit_and_company_id_parameters');
check($fake_nonselect === 0 && $allocating_adapter_calls === 0 && !preg_match('/mgr_no|vs_biz_members|SELECT note|vs_shop_review_links/', implode("\n", $fake_sql)), 'home_sellers_no_allocation_or_unused_personal_lookups');
resetFixture('home_sellers');
$home_seller_rows = [['id'=>1, 'name'=>'Healthy', 'st'=>'active', 'ver'=>'verified', 'sla'=>100, 'cancel'=>50], ['id'=>2, 'name'=>'Boundary', 'st'=>'active', 'ver'=>'pending', 'sla'=>80, 'cancel'=>0]];
$home_complaints = [1=>4,2=>4];
check(vsdsStrictRead(fn() => vsdsHomeSellers()) === [], 'home_sellers_non_attn_rows_excluded_even_when_cancel_high');
resetFixture('home_sellers');
for ($i = 0; $i < 300; $i++) $home_seller_rows[] = ['id'=>$i+1, 'name'=>'A' . str_pad((string)$i,3,'0',STR_PAD_LEFT), 'st'=>'active', 'ver'=>'verified', 'sla'=>100, 'cancel'=>0];
$home_seller_rows[] = ['id'=>301, 'name'=>'Z-last', 'st'=>'active', 'ver'=>'failed', 'sla'=>0, 'cancel'=>0];
check(vsdsStrictRead(fn() => vsdsHomeSellers()) === [], 'home_sellers_limit_300_precedes_php_attention_filter');
resetFixture('home_sellers');
for ($i = 9; $i >= 0; $i--) $home_seller_rows[] = ['id'=>101+$i, 'name'=>'Seller-' . chr(65+$i), 'st'=>'active', 'ver'=>'manual', 'sla'=>100, 'cancel'=>0];
$homeWithSellers = vsdsStrictRead(fn() => vsdsHomeRealForTest(['id'=>123, 'role'=>'owner']));
check(array_column($homeWithSellers['problem'], 'id') === [101,102,103,104,105,106], 'home_keeps_first_six_attn_sellers_in_name_order');
check($fake_nonselect === 0 && $allocating_adapter_calls === 0, 'home_with_populated_synthetic_sellers_remains_read_only');

class VslFail extends RuntimeException {}
class ShopCapturedResult extends VslFail {
    public function __construct(public int $http, public string $apiCode, public array $payload = []) { parent::__construct('captured'); }
}
function vslErr(int $http, string $code, string $message = '', array $details = []): void { throw new ShopCapturedResult($http, $code); }
function vsdsOk(array $data): void { throw new ShopCapturedResult(200, '', $data); }
function vsdsNeed(array $a, string $key): void { if (!empty($GLOBALS['deny'])) vslErr(404, 'NOT_FOUND'); }
function vsdsHome(array $a): array { return ['count'=>vsdsVal('SELECT COUNT(*) FROM fixture'), 'rows'=>vsdsAll('SELECT item FROM fixture')]; }
function vsdsWatchers(): array { return vsdsAll('SELECT item FROM fixture'); }
function vsdsOrders(array $f): array { return ['items'=>vsdsAll('SELECT item FROM fixture')]; }
$api = (string)file_get_contents(__DIR__ . '/after/api/v7/admin-dash-shop.php');
// Literal search avoids evaluating/interpolating API source as a shell command.
$from = strpos($api, 'try {' . "\n" . '    switch ($action)');
$to = strrpos($api, "vslErr(404, 'NOT_FOUND');");
if ($from === false || $to === false || $to <= $from) throw new RuntimeException('API switch extraction failed');
$switch = substr($api, $from, $to - $from);
function runApiFixture(string $action): ShopCapturedResult {
    $A = ['id'=>123, 'role'=>'owner']; $F = []; $isGet = true;
    try { eval($GLOBALS['switch']); } catch (ShopCapturedResult $r) { return $r; }
    throw new RuntimeException('response missing');
}
foreach (['home','watchers'] as $action) {
    resetFixture('zero'); $deny = false;
    check(runApiFixture($action)->http === 200 && !vsdsStrictReadState(), 'api_' . $action . '_success');
    resetFixture('execute_false');
    $r = runApiFixture($action);
    check($r->http === 503 && $r->apiCode === ($action === 'home' ? 'SHOP_HOME_UNAVAILABLE' : 'SHOP_WATCHERS_UNAVAILABLE') && !vsdsStrictReadState(), 'api_' . $action . '_503');
    resetFixture('zero'); $deny = true; $r = runApiFixture($action);
    check($r->http === 404 && $r->apiCode === 'NOT_FOUND' && $fake_prepare === 0, 'api_' . $action . '_permission_precedes_read');
}
$deny = false; resetFixture('execute_throw');
check(runApiFixture('orders')->http === 200, 'other_endpoint_fallback_preserved');
echo json_encode(['schema'=>'viksale-shop-isolated-reads/v1','ok'=>true,'fake_database_only'=>true,'checks'=>$checks], JSON_UNESCAPED_UNICODE) . "\n";
