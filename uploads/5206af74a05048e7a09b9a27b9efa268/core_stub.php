<?php
/** PDO subclasses never call PDO constructors or a database driver. Only two settings SQL shapes are accepted. */
declare(strict_types=1);
class VsOwnerFail extends RuntimeException {
    public string $reason;
    public function __construct(string $reason, string $message = '') { $this->reason = $reason; parent::__construct($message !== '' ? $message : $reason); }
}
define('VS64_FLAGS', ['company_pay' => ['', '', '', '', '', 1]]);
function vs64On(): bool { return $GLOBALS['fixture']['owner_on'] ?? true; }
if (empty($GLOBALS['fixture']['omit_feature'])) {
    function feature(string $key) {
        $GLOBALS['trace'][] = ['feature', $key];
        if ($key !== 'owner64.pay_to') throw new RuntimeException('UNEXPECTED_FEATURE');
        if (!empty($GLOBALS['fixture']['feature_throw'])) throw new RuntimeException('synthetic_private_feature_detail');
        return $GLOBALS['fixture']['feature_payto'] ?? null;
    }
}
if (empty($GLOBALS['fixture']['omit_owner_req'])) {
    function vsOwnerReq(): array {
        $GLOBALS['trace'][] = ['owner_req_defaults'];
        if (!empty($GLOBALS['fixture']['owner_req_throw'])) throw new RuntimeException('synthetic_private_config_detail');
        return $GLOBALS['fixture']['owner_req'] ?? ['name_full' => '', 'inn' => ''];
    }
}
function vs64Audit(array $admin, string $action, string $detail): void {
    $GLOBALS['trace'][] = ['audit', $action, $detail];
    if (($GLOBALS['fixture']['audit_throw'] ?? '') === 'owner') throw new VsOwnerFail('BAD_INPUT', 'synthetic_private_audit_detail');
    if (($GLOBALS['fixture']['audit_throw'] ?? '') === 'framework') throw new VslFail('synthetic_framework_failure');
    if (!empty($GLOBALS['fixture']['audit_throw'])) throw new RuntimeException('synthetic_private_audit_detail');
}
function vs64Db(): PDO {
    if (!empty($GLOBALS['fixture']['db_exception'])) throw new RuntimeException('synthetic_private_db_detail');
    if ($GLOBALS['fixture_db'] === null) $GLOBALS['fixture_db'] = new FixturePDO();
    return $GLOBALS['fixture_db'];
}
function vs64Q(string $sql, array $params = []): PDOStatement { throw new RuntimeException('SHARED_CORE_QUERY_MUST_NOT_BE_USED'); }
function vs64Get(string $key, ?string $default = null): ?string { throw new RuntimeException('SHARED_CORE_GET_MUST_NOT_BE_USED'); }
function vs64Set(string $key, string $value, int $by = 0): void { throw new RuntimeException('SHARED_CORE_SET_MUST_NOT_BE_USED'); }
function vs64Flag(string $name): bool { throw new RuntimeException('SHARED_CORE_FLAG_MUST_NOT_BE_USED'); }
final class FixturePDO extends PDO {
    public function __construct() {}
    public function prepare(string $query, array $options = []): PDOStatement|false {
        $index = count($GLOBALS['queries']) + 1;
        $GLOBALS['queries'][] = ['index' => $index, 'sql' => $query, 'args' => null];
        $mode = $GLOBALS['fixture']['failures'][(string)$index] ?? '';
        if ($mode === 'prepare_false') return false;
        if ($mode === 'prepare_throw') throw new RuntimeException('synthetic_private_prepare_detail');
        return new FixtureStatement($index, $query, $mode);
    }
}
final class FixtureStatement extends PDOStatement {
    private int $index; private string $sql; private string $failure; private array $params = []; private bool $fetched = false;
    public function __construct(int $index, string $sql, string $failure) { $this->index = $index; $this->sql = $sql; $this->failure = $failure; }
    public function execute(?array $params = null): bool {
        $this->params = $params ?? []; $GLOBALS['queries'][$this->index - 1]['args'] = $this->params;
        if ($this->failure === 'execute_throw') throw new RuntimeException('synthetic_private_execute_detail');
        if ($this->failure === 'execute_false') return false;
        if ($this->sql === 'SELECT v FROM vs_owner64_settings WHERE k = ? LIMIT 2') {
            if (count($this->params) !== 1 || !in_array($this->params[0], ['payto.json', 'flag.company_pay'], true)) throw new RuntimeException('SELECT_SCOPE');
        } elseif ($this->sql === 'INSERT INTO vs_owner64_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)') {
            if (count($this->params) !== 3 || $this->params[0] !== 'payto.json' || !is_string($this->params[1]) || $this->params[2] !== 7) throw new RuntimeException('UPSERT_SCOPE');
            if ($this->failure !== 'write_noop') {
                $GLOBALS['settings']['payto.json'] = $this->params[1];
                $GLOBALS['writes'][] = ['key' => 'payto.json', 'value' => $this->params[1], 'by' => $this->params[2]];
            }
        } else throw new RuntimeException('UNEXPECTED_SQL');
        if ($this->failure === 'execute_throw_after_write') throw new RuntimeException('synthetic_private_ambiguous_commit');
        return $this->failure !== 'execute_false_after_write';
    }
    public function fetchAll(int $mode = PDO::FETCH_DEFAULT, mixed ...$args): array {
        $this->fetched = true;
        if ($this->failure === 'fetch_throw') throw new RuntimeException('synthetic_private_fetch_detail');
        if (isset($GLOBALS['fixture']['select_rows'][(string)$this->index])) return $GLOBALS['fixture']['select_rows'][(string)$this->index];
        $key = $this->params[0];
        return array_key_exists($key, $GLOBALS['settings']) ? [['v' => $GLOBALS['settings'][$key]]] : [];
    }
    public function errorCode(): ?string {
        if ($this->failure === 'execute_state' || ($this->failure === 'fetch_state' && $this->fetched)) return 'HY000';
        if ($this->failure === 'execute_null_state' || ($this->failure === 'fetch_null_state' && $this->fetched)) return null;
        return '00000';
    }
}
