<?php
/** Synthetic bootstrap only. No site configuration, network, real database or real keys. */
declare(strict_types=1);
$cfgPath = getenv('AP008_HARNESS_SCENARIO');
if (!is_string($cfgPath) || $cfgPath === '') throw new RuntimeException('HARNESS_SCENARIO_REQUIRED');
$GLOBALS['AP008_CFG'] = json_decode((string)file_get_contents($cfgPath), true, 64, JSON_THROW_ON_ERROR);
$GLOBALS['AP008_TRACE'] = [];
$GLOBALS['AP008_SELECTS'] = 0;
function ap008Trace(string $event, array $data = []): void { $GLOBALS['AP008_TRACE'][] = ['event' => $event] + $data; }
function ap008Cfg(string $key, $default = null) { return $GLOBALS['AP008_CFG'][$key] ?? $default; }
register_shutdown_function(static function (): void {
    $last = error_get_last();
    $trace = ['events' => $GLOBALS['AP008_TRACE'], 'platform' => $GLOBALS['AP008_PLATFORM'] ?? null,
        'last_error_type' => $last === null ? null : $last['type'], 'http_status' => http_response_code()];
    file_put_contents((string)getenv('AP008_HARNESS_TRACE'), json_encode($trace, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR));
});

class VsOwnerFail extends RuntimeException {
    public string $reason;
    public function __construct(string $reason, string $msg = '') { $this->reason = $reason; parent::__construct($msg !== '' ? $msg : $reason); }
}
final class VslFail extends RuntimeException {
    public int $http; public string $codeStr; public array $details; public string $msg;
    public function __construct(int $http, string $code, array $details = [], string $msg = '') {
        parent::__construct($code); $this->http = $http; $this->codeStr = $code; $this->details = $details; $this->msg = $msg;
    }
}
// Exact response/get forms from pinned _lk_common.php; trace is the harness addition.
function vslJsonHeaders(): void {
    if (headers_sent()) return;
    header('Content-Type: application/json; charset=utf-8'); header('Cache-Control: no-store');
    header('X-Content-Type-Options: nosniff'); header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");
}
function vslOk(array $a): void { vslJsonHeaders(); echo json_encode($a, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE); exit; }
function vslErr(int $http, string $code, string $msg = '', array $details = []): void {
    ap008Trace('error_response', ['http' => $http, 'code' => $code]);
    vslJsonHeaders(); http_response_code($http);
    echo json_encode(['error' => ['code' => $code, 'message' => $msg, 'details' => (object)$details]], JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE); exit;
}
function vslGet(string $k, ?array $allowed = null, string $def = ''): string {
    $v = $_GET[$k] ?? null; $v = is_string($v) ? $v : $def;
    return $allowed !== null ? (in_array($v, $allowed, true) ? $v : $def) : $v;
}
set_exception_handler(static function (Throwable $e): void {
    if ($e instanceof VslFail) vslErr($e->http, $e->codeStr, $e->msg, $e->details);
    ap008Trace('unexpected_exception', ['type' => get_class($e)]); vslErr(500, 'HARNESS_UNEXPECTED');
});
vslJsonHeaders();
function vslInput(array $methods = ['POST']): array { throw new RuntimeException('UNEXPECTED_INPUT_PARSE'); }
function vslRate(string $key, int $id, int $max, int $seconds): void {
    ap008Trace('api_rate', ['key' => $key, 'id' => $id]);
    if (ap008Cfg('rate_denied', false)) vslErr(429, 'RATE_LIMIT');
}
function vsdOn(): bool { return true; }
function vs64On(): bool { return true; }
function vsdAdmin(): array {
    ap008Trace('admin');
    if (!ap008Cfg('authenticated', true)) vslErr(401, 'AUTH');
    return ['id' => ap008Cfg('actor_id', 11), 'role' => ap008Cfg('role', 'owner'), 'real_role' => ap008Cfg('real_role', 'owner'),
        'view_as' => ap008Cfg('view_as', false), 'setup' => ap008Cfg('setup', false)];
}
function vsdGate(array $A, string $scope, bool $api = true): void {
    ap008Trace('login_gate', ['scope' => $scope]);
    if (ap008Cfg('twofa_missing', false)) vslErr(403, 'TWOFA');
}
if (!ap008Cfg('finance_dependency_missing', false)) {
    function vsdFinanceEnter(array $A, string $key, bool $api): void {
        ap008Trace('finance_gate', ['key' => $key, 'api' => $api]);
        if (ap008Cfg('finance_denied', false)) vslErr(403, 'CODE_REQUIRED');
    }
}
function vs64VaultKey(): string {
    ap008Trace('synthetic_key_lookup');
    if (ap008Cfg('key_failure', false)) throw new RuntimeException('SYNTHETIC_SECRET_MARKER');
    return str_repeat("\x11", 32);
}
function vs64Get(string $key, ?string $default = null): ?string {
    ap008Trace('setting_read', ['key' => $key]);
    if (ap008Cfg('setting_failure', false)) throw new RuntimeException('SYNTHETIC_SETTINGS_FAILURE');
    if (str_starts_with($key, 'vault.block.') && ap008Cfg('blocked', false)) return (string)(time() + 3600);
    return $default;
}
function vs64Num(string $key): int { return $key === 'vault_pdf_day' ? (int)ap008Cfg('quota_limit', 10) : 10; }
function vs64Set(string $key, string $value, int $by = 0): void { ap008Trace('block_set', ['key' => $key, 'by' => $by]); }
function vs64Alert(string $kind, array $data = []): void { ap008Trace('alert', ['kind' => $kind, 'data' => $data]); }
function vs64Audit(array $A, string $act, string $what): void { ap008Trace('legacy_package_audit', ['action' => $act]); }
function vsdOA(...$args): void { ap008Trace('owner_global_audit_invoked'); if (ap008Cfg('global_audit_failure', false)) throw new RuntimeException('SYNTHETIC_GLOBAL_AUDIT_FAILURE'); }

function ap008QueryKind(string $sql): string {
    $s = preg_replace('/\s+/', ' ', trim($sql));
    if (str_starts_with($s, 'SELECT id, files_json, image_until, keep_until, legal_hold FROM vs_owner64_vault WHERE id = ?')) return 'metadata';
    if (str_starts_with($s, 'SELECT COUNT(*) FROM vs_owner64_vault_log')) return 'quota';
    if (str_starts_with($s, 'INSERT INTO vs_owner64_vault_log ')) return 'vault_log';
    if (str_starts_with($s, 'INSERT INTO vs_owner64_audit ')) return 'package_audit';
    throw new RuntimeException('UNEXPECTED_SYNTHETIC_SQL');
}
class ApiHarnessPDO extends PDO {
    public function __construct() {}
    public function inTransaction(): bool { ap008Trace('transaction_state'); return (bool)ap008Cfg('active_transaction', false); }
    public function getAttribute(int $attribute): mixed {
        ap008Trace('pdo_attribute', ['attribute' => $attribute]);
        if (ap008Cfg('attribute_failure', false)) throw new RuntimeException('SYNTHETIC_ATTRIBUTE_FAILURE');
        if ($attribute !== PDO::ATTR_ERRMODE) throw new RuntimeException('UNEXPECTED_PDO_ATTRIBUTE');
        return ap008Cfg('silent_mode', false) ? PDO::ERRMODE_SILENT : PDO::ERRMODE_EXCEPTION;
    }
    public function prepare(string $query, array $options = []): PDOStatement|false {
        $kind = ap008QueryKind($query); ap008Trace('prepare', ['kind' => $kind]);
        if (ap008Cfg('fail') === $kind . '_prepare') return false;
        if (ap008Cfg('fail') === $kind . '_throw') throw new RuntimeException('SYNTHETIC_SQL_MARKER');
        return new ApiHarnessStatement($kind);
    }
}
class ApiHarnessStatement extends PDOStatement {
    private string $kind; private array $params = []; private int $selectNumber = 0;
    public function __construct(string $kind) { $this->kind = $kind; }
    public function execute(?array $params = null): bool {
        $this->params = $params ?? [];
        if ($this->kind === 'quota' && ap008Cfg('quota_query_failure', false)) throw new RuntimeException('SYNTHETIC_QUOTA_QUERY_FAILURE');
        if ($this->kind === 'metadata') $this->selectNumber = ++$GLOBALS['AP008_SELECTS'];
        $ok = ap008Cfg('fail') !== $this->kind . '_execute';
        ap008Trace('execute', ['kind' => $this->kind, 'params' => $this->params, 'ok' => $ok, 'select_number' => $this->selectNumber]);
        if ($ok && in_array($this->kind, ['vault_log', 'package_audit'], true)) ap008Trace('synthetic_insert', ['kind' => $this->kind, 'params' => $this->params]);
        return $ok;
    }
    public function fetch(int $mode = PDO::FETCH_DEFAULT, int $cursorOrientation = PDO::FETCH_ORI_NEXT, int $cursorOffset = 0): mixed {
        if ($this->kind !== 'metadata') throw new RuntimeException('UNEXPECTED_SYNTHETIC_FETCH');
        ap008Trace('metadata_fetch', ['number' => $this->selectNumber]);
        if (ap008Cfg('case_missing', false)) return false;
        if (ap008Cfg('fail') === 'metadata_fetch_scalar') return 'invalid-row';
        $row = $GLOBALS['AP008_ROW'];
        if ($this->selectNumber > 1 && ap008Cfg('stale_row', false)) {
            $row['files_json'] = '[]';
        }
        if ($this->selectNumber > 1 && ap008Cfg('expired_second_row', false)) $row['image_until'] = gmdate('Y-m-d H:i:s', time() - 5);
        return $row;
    }
    public function fetchColumn(int $column = 0): mixed {
        if ($this->kind !== 'quota') throw new RuntimeException('UNEXPECTED_SYNTHETIC_COLUMN');
        ap008Trace('quota_count', ['action' => $this->params[1] ?? null, 'count' => (int)ap008Cfg('quota_count', 0)]);
        return (int)ap008Cfg('quota_count', 0);
    }
    public function errorCode(): ?string { return ap008Cfg('fail') === $this->kind . '_errorcode' ? 'HY000' : '00000'; }
    public function rowCount(): int {
        ap008Trace('row_count', ['kind' => $this->kind]);
        return ap008Cfg('fail') === $this->kind . '_rowcount' ? 0 : 1;
    }
}
function vs64Db(): PDO { static $db = null; if ($db === null) $db = new ApiHarnessPDO(); return $db; }
function vs64Q(string $sql, array $params = []): PDOStatement {
    $st = vs64Db()->prepare($sql); if ($st === false) throw new RuntimeException('SYNTHETIC_PREPARE_FALSE');
    $st->execute($params); return $st;
}

function ap008PrepareFixtures(): void {
    $root = (string)getenv('VS_OWNER_DIR');
    if (!is_dir($root . '/202611') && !mkdir($root . '/202611', 0700, true)) throw new RuntimeException('FIXTURE_DIR_FAILED');
    $files = [];
    foreach (['main' => 'a', 'side2' => 'b'] as $slot => $hex) {
        $rel = '202611/' . str_repeat($hex, 32) . '.enc';
        $plain = "%PDF-1.4\n% AP008 SYNTHETIC " . $slot . "\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n";
        if (ap008Cfg('file_variant') === 'non_pdf') $plain = 'SYNTHETIC_NOT_A_PDF';
        $key = ap008Cfg('file_variant') === 'wrong_key' ? str_repeat("\x22", 32) : str_repeat("\x11", 32);
        $cipher = vs64SealBytes($plain, 'pdf', $key);
        if (ap008Cfg('file_variant') === 'corrupt') $cipher[strlen($cipher)-1] = chr(ord($cipher[strlen($cipher)-1]) ^ 1);
        if (ap008Cfg('file_variant') === 'truncated') $cipher = substr($cipher, 0, -1);
        if (ap008Cfg('file_variant') === 'trailing') $cipher .= 'X';
        if (ap008Cfg('file_variant') !== 'missing') file_put_contents($root . '/' . $rel, $cipher);
        $files[] = ['slot' => $slot, 'type' => 'pdf', 'path' => $rel];
    }
    $meta = ap008Cfg('metadata', 'valid');
    if ($meta === 'non_pdf_type') $files[0]['type'] = 'webp';
    if ($meta === 'duplicate_slot') $files[] = $files[0];
    if ($meta === 'traversal') $files[0]['path'] = '../outside.enc';
    $filesJson = json_encode($files, JSON_THROW_ON_ERROR);
    if ($meta === 'sql_null') $filesJson = null;
    if ($meta === 'empty_list') $filesJson = '[]';
    if ($meta === 'invalid_json') $filesJson = '{';
    if ($meta === 'json_null') $filesJson = 'null';
    if ($meta === 'json_object') $filesJson = '{}';
    $future = gmdate('Y-m-d H:i:s', time() + 7200);
    $GLOBALS['AP008_ROW'] = ['id' => 7, 'files_json' => $filesJson, 'image_until' => $future, 'keep_until' => $future, 'legal_hold' => 0];
    if (ap008Cfg('expired', false)) $GLOBALS['AP008_ROW']['image_until'] = gmdate('Y-m-d H:i:s', time() - 5);
    if (ap008Cfg('image_null', false)) $GLOBALS['AP008_ROW']['image_until'] = null;
    if (ap008Cfg('hold', false)) $GLOBALS['AP008_ROW']['legal_hold'] = 1;
    $probePath = $root . '/202611/' . str_repeat('a', 32) . '.enc';
    $probe = @lstat($probePath); $h = @fopen($probePath, 'rb'); $opened = $h ? fstat($h) : false; if ($h) fclose($h);
    $identity = is_array($probe) && is_array($opened) && (int)$probe['ino'] > 0 && (int)$opened['ino'] > 0
        && $probe['ino'] === $opened['ino'] && $probe['dev'] === $opened['dev'];
    $GLOBALS['AP008_PLATFORM'] = ['php_version' => PHP_VERSION, 'php_sapi' => PHP_SAPI,
        'sodium' => extension_loaded('sodium'), 'mbstring' => extension_loaded('mbstring'),
        'fixture_identity_provable' => $identity,
        'lstat_inode_positive' => is_array($probe) && (int)$probe['ino'] > 0,
        'fstat_inode_positive' => is_array($opened) && (int)$opened['ino'] > 0];
    $GLOBALS['AP008_TRACE'] = []; // Fixture generation is separate from product request trace.
}
