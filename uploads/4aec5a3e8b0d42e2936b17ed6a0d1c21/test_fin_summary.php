<?php
/** Isolated PHP 8 synthetic test. No application bootstrap, require/include, SDK,
 * network, real PDO connection, financial records, auth or mail is executed.
 * Only token-extracted vsdRows/vsdOne and the two vsdFinSummary bodies run.
 */
declare(strict_types=1);

$options = getopt('', ['source:', 'candidate:', 'definitions:', 'manifest:', 'output:']);
$base = dirname(__DIR__);
$sourcePath = $options['source'] ?? $base . '/sources/lib/dash/VsDash.php';
$candidatePath = $options['candidate'] ?? $base . '/candidate/lib/dash/VsDash.php';
$definitionsPath = $options['definitions'] ?? $base . '/SQL_DEFINITIONS.json';
$manifestPath = $options['manifest'] ?? $base . '/CANDIDATE_MANIFEST.json';
$outputPath = $options['output'] ?? __DIR__ . '/PHP_SYNTHETIC_RESULTS.json';

function need(bool $condition, string $message): void {
    if (!$condition) throw new RuntimeException($message);
}
function localText(string $path): string {
    need(is_file($path), 'Local fixture missing: ' . basename($path));
    $text = file_get_contents($path);
    need(is_string($text), 'Cannot read local fixture');
    return $text;
}
function functionText(string $source, string $name): string {
    $tokens = token_get_all($source);
    $offset = 0;
    foreach ($tokens as $i => $token) {
        $text = is_array($token) ? $token[1] : $token;
        if (is_array($token) && $token[0] === T_FUNCTION) {
            $j = $i + 1;
            while (isset($tokens[$j]) && is_array($tokens[$j]) && $tokens[$j][0] === T_WHITESPACE) $j++;
            if (isset($tokens[$j]) && is_array($tokens[$j]) && $tokens[$j][0] === T_STRING && $tokens[$j][1] === $name) {
                $depth = 0; $opened = false; $end = $offset;
                for ($k = $i; $k < count($tokens); $k++) {
                    $part = $tokens[$k];
                    $end += strlen(is_array($part) ? $part[1] : $part);
                    if ($part === '{') { $depth++; $opened = true; }
                    elseif ($part === '}') {
                        $depth--;
                        if ($opened && $depth === 0) return substr($source, $offset, $end - $offset);
                    }
                }
            }
        }
        $offset += strlen($text);
    }
    throw new RuntimeException('Expected named source function not found: ' . $name);
}

final class SyntheticApiError extends RuntimeException {
    public int $httpStatus;
    public array $payload;
    public function __construct(int $status, string $code, string $message, array $details) {
        parent::__construct('Synthetic vslErr boundary', $status);
        $this->httpStatus = $status;
        $this->payload = ['error' => ['code' => $code, 'message' => $message, 'details' => (object)$details]];
    }
}
function vslErr(int $http, string $code, string $msg = '', array $details = []): void {
    throw new SyntheticApiError($http, $code, $msg, $details);
}
// PDO is used by the real helper solely for FETCH_ASSOC. This optional constant
// shim lets a minimal PHP build run the fixture without a database extension.
if (!class_exists('PDO', false)) {
    class PDO { public const FETCH_ASSOC = 2; }
}

$fixture = []; $calls = []; $sqlToKey = [];
final class SyntheticDb {
    public function prepare(string $sql) {
        global $fixture, $calls, $sqlToKey;
        need(isset($sqlToKey[$sql]), 'Unexpected SQL outside the seven pinned definitions');
        $key = $sqlToKey[$sql]; $calls[] = $key;
        $case = $fixture[$key];
        if (($case['mode'] ?? '') === 'prepare_false') return false;
        if (($case['mode'] ?? '') === 'prepare_throw') throw new RuntimeException('Synthetic prepare failure');
        return new SyntheticStatement($case);
    }
}
final class SyntheticStatement {
    private array $case;
    public function __construct(array $case) { $this->case = $case; }
    public function execute(array $bindings): bool {
        if (($this->case['mode'] ?? '') === 'execute_false') return false;
        if (($this->case['mode'] ?? '') === 'execute_throw') throw new RuntimeException('Synthetic execute failure');
        return true;
    }
    public function fetchAll(int $mode): array {
        need($mode === PDO::FETCH_ASSOC, 'Unexpected result mode');
        if (($this->case['mode'] ?? '') === 'fetch_throw') throw new RuntimeException('Synthetic fetch failure');
        return $this->case['value'];
    }
    public function fetchColumn() {
        if (($this->case['mode'] ?? '') === 'fetch_throw') throw new RuntimeException('Synthetic fetch failure');
        return $this->case['value'];
    }
}
function vsdDb(): SyntheticDb { return new SyntheticDb(); }
function vsdBind(string $sql, array $extra = []): array { return []; }

// A second dependency fixture isolates the success flag from result shape.
// It returns valid-looking numeric data with ok=false for one chosen source.
$faultKey = '';
function faultFlagRows(string $sql, array $extra, ?bool &$ok): array {
    global $faultKey, $sqlToKey;
    $ok = $sqlToKey[$sql] !== $faultKey;
    return [['s' => '7', 'n' => '1']];
}
function faultFlagOne(string $sql, array $extra, ?bool &$ok) {
    global $faultKey, $sqlToKey;
    $ok = $sqlToKey[$sql] !== $faultKey;
    return '7';
}

function baseFixture($zero = 0): array {
    $f = [];
    foreach (array_keys(VSDASH_SQL) as $key) $f[$key] = ['value' => $zero];
    $f['revenue'] = ['value' => [['s' => $zero, 'n' => $zero]]];
    return $f;
}
function invokeFixture(string $function, array $data): array {
    global $fixture, $calls;
    $fixture = $data; $calls = [];
    try { return ['status' => 200, 'data' => $function(), 'calls' => $calls]; }
    catch (SyntheticApiError $e) { return ['status' => $e->httpStatus, 'data' => $e->payload, 'calls' => $calls]; }
}
function unavailable(array $result): void {
    need($result['status'] === 503, 'Expected503 instead of partial/zero200');
    $expected = ['error' => ['code' => 'FIN_SUMMARY_UNAVAILABLE', 'message' => 'Финансовая сводка временно недоступна', 'details' => (object)[]]];
    need(json_encode($result['data']) === json_encode($expected), 'Error boundary must remain fixed and contain no SQL/value details');
}
$checks = [];
function check(string $name, callable $test): void {
    global $checks;
    $test(); $checks[] = ['name' => $name, 'status' => 'PASS'];
}

try {
    need(PHP_VERSION_ID >= 80000, 'PHP8 or newer required');
    $source = localText($sourcePath); $candidate = localText($candidatePath);
    $manifest = json_decode(localText($manifestPath), true, 512, JSON_THROW_ON_ERROR);
    need(hash('sha256', $source) === $manifest['before']['sha256'], 'Baseline hash mismatch');
    need(hash('sha256', $candidate) === $manifest['after']['sha256'], 'Candidate hash mismatch');
    $definitions = json_decode(localText($definitionsPath), true, 512, JSON_THROW_ON_ERROR);
    $queries = [];
    foreach ($definitions['definitions'] as $definition) $queries[$definition['key']] = $definition['sql'];
    need(array_keys($queries) === ['revenue', 'revenue_y', 'refunds_today', 'fees_today', 'ads_revenue_today', 'payouts_today', 'coins_spent_today'], 'Seven-source order mismatch');
    define('VSDASH_SQL', $queries); $sqlToKey = array_flip($queries);
    foreach (['vsdRows', 'vsdOne'] as $name) {
        $body = functionText($source, $name);
        need($body === functionText($candidate, $name), 'Query helper changed');
        eval($body);
    }
    foreach ([[$source, 'baselineFinSummary'], [$candidate, 'candidateFinSummary']] as [$text, $name]) {
        $body = functionText($text, 'vsdFinSummary');
        $renamed = preg_replace('/^function vsdFinSummary\(/', 'function ' . $name . '(', $body, 1, $count);
        need($count === 1, 'Only the test entry function name may be renamed');
        eval($renamed);
    }
    $flagBody = functionText($candidate, 'vsdFinSummary');
    $flagBody = preg_replace('/^function vsdFinSummary\(/', 'function candidateFlagFaultSummary(', $flagBody, 1, $count);
    need($count === 1, 'Fault fixture entry rename failed');
    $flagBody = preg_replace('/\bvsdRows\(/', 'faultFlagRows(', $flagBody, -1, $rowsAliases);
    $flagBody = preg_replace('/\bvsdOne\(/', 'faultFlagOne(', $flagBody, -1, $oneAliases);
    need($rowsAliases === 1 && $oneAliases === 1, 'Only two dependency call names may be substituted');
    eval($flagBody);

    check('baseline_reproduces_false_zero_on_revenue_prepare_failure', function (): void {
        $f = baseFixture(); $f['revenue']['mode'] = 'prepare_false';
        $r = invokeFixture('baselineFinSummary', $f);
        need($r['status'] === 200 && $r['data']['today_kop'] === 0, 'Baseline defect not reproduced');
    });
    check('baseline_reproduces_false_zero_on_scalar_failure', function (): void {
        $f = baseFixture(7); $f['fees_today']['mode'] = 'execute_false';
        $r = invokeFixture('baselineFinSummary', $f);
        need($r['status'] === 200 && $r['data']['fees_kop'] === 0, 'Scalar baseline defect not reproduced');
    });
    check('genuine_numeric_and_pdo_string_zero_are_preserved', function (): void {
        foreach ([0, '0', '0.0000'] as $zero) {
            $r = invokeFixture('candidateFinSummary', baseFixture($zero));
            need($r['status'] === 200 && count($r['data']) === 9, 'Expected complete zero result');
            foreach ($r['data'] as $value) need($value === 0, 'True zero became unavailable');
            need($r['calls'] === array_keys(VSDASH_SQL), 'Successful query order/count changed');
        }
    });
    check('existing_numeric_cast_and_average_semantics_preserved', function (): void {
        $f = baseFixture('123.0000'); $f['revenue']['value'] = [['s' => '12345.0000', 'n' => '7']];
        $f['fees_today']['value'] = '123.4500'; $f['ads_revenue_today']['value'] = -24.5;
        $old = invokeFixture('baselineFinSummary', $f); $new = invokeFixture('candidateFinSummary', $f);
        need($new['status'] === 200 && $new['data'] === $old['data'], 'Existing successful value/cast semantics changed');
        need($new['calls'] === $old['calls'], 'Successful SQL order changed');
    });
    foreach (array_keys(VSDASH_SQL) as $position => $key) {
        check('unavailable_source_' . $key, function () use ($key, $position): void {
            $f = baseFixture(); $f[$key]['mode'] = 'prepare_throw';
            $r = invokeFixture('candidateFinSummary', $f); unavailable($r);
            need($r['calls'] === array_slice(array_keys(VSDASH_SQL), 0, $position + 1), 'Failure must stop before later queries');
        });
    }
    check('false_success_flag_rejects_valid_looking_stale_data_for_each_source', function (): void {
        global $faultKey;
        foreach (array_keys(VSDASH_SQL) as $key) {
            $faultKey = $key; unavailable(invokeFixture('candidateFlagFaultSummary', baseFixture()));
        }
        $faultKey = '';
    });
    foreach (['prepare_false', 'execute_false', 'execute_throw', 'fetch_throw'] as $mode) {
        check('helper_failure_stage_' . $mode, function () use ($mode): void {
            $f = baseFixture(); $f['fees_today']['mode'] = $mode; unavailable(invokeFixture('candidateFinSummary', $f));
        });
    }
    check('rows_fetch_exception_is_unavailable', function (): void {
        $f = baseFixture(); $f['revenue']['mode'] = 'fetch_throw'; unavailable(invokeFixture('candidateFinSummary', $f));
    });
    $badRows = [[], [['s' => 0, 'n' => 0], ['s' => 0, 'n' => 0]], [['n' => 0]], [['s' => 0]], [['s' => null, 'n' => 0]], [['s' => 0, 'n' => false]], [42], [1 => ['s' => 0, 'n' => 0]]];
    check('successful_fetch_with_malformed_aggregate_row_is_not_zero', function () use ($badRows): void {
        foreach ($badRows as $rows) { $f = baseFixture(); $f['revenue']['value'] = $rows; unavailable(invokeFixture('candidateFinSummary', $f)); }
    });
    check('successful_fetch_with_unavailable_or_malformed_scalar_is_not_zero', function (): void {
        foreach ([null, false, true, '', 'not-a-number', [], INF, NAN] as $value) {
            $f = baseFixture(); $f['fees_today']['value'] = $value; unavailable(invokeFixture('candidateFinSummary', $f));
        }
    });
    $report = ['schema' => 'viksale-ap004-fin-summary-synthetic-php/v1', 'status' => 'PASS', 'php_version' => PHP_VERSION,
        'source_sha256' => hash('sha256', $source), 'candidate_sha256' => hash('sha256', $candidate),
        'test_script_sha256' => hash_file('sha256', __FILE__), 'checks' => $checks, 'passed' => count($checks), 'failed' => 0,
        'real_functions_executed' => ['vsdRows', 'vsdOne', 'baseline vsdFinSummary', 'candidate vsdFinSummary'],
        'test_substitutions' => ['vsdDb/SyntheticStatement', 'vsdBind', 'vslErr throwing a captured exception', 'entry function names', 'one additional flag-fault fixture aliases only the two helper call names'],
        'not_executed' => ['application bootstrap', 'full source include', 'HTTP/API', 'real PDO connection or SQL', 'auth/gates', 'notifications'],
        'limitations' => ['Not real HTTP/header acceptance', 'Not live DB/schema/financial accuracy verification', 'Existing cast/round policy intentionally retained'],
        'live_api_calls' => 0, 'real_database_calls' => 0, 'producer_calls' => 0];
    $encodedReport = json_encode($report, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT | JSON_THROW_ON_ERROR) . "\n";
    need(file_put_contents($outputPath, $encodedReport) === strlen($encodedReport), 'Could not persist the synthetic result');
    echo json_encode(['status' => $report['status'], 'passed' => $report['passed'], 'output' => basename($outputPath)], JSON_UNESCAPED_UNICODE) . "\n";
} catch (Throwable $e) {
    fwrite(STDERR, 'SYNTHETIC_TEST_FAILED: ' . $e->getMessage() . "\n");
    exit(1);
}
