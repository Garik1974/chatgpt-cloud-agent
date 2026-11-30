<?php
declare(strict_types=1);
$GLOBALS['trace'][] = ['common', defined('VSL_NO_JSON') && VSL_NO_JSON];
if (($GLOBALS['fixture']['target'] ?? 'api') === 'page' && (!defined('VSL_NO_JSON') || !VSL_NO_JSON)) throw new RuntimeException('PAGE_BOOTSTRAP_NO_JSON_REQUIRED');
if (!function_exists('mb_substr')) throw new RuntimeException('REAL_MBSTRING_REQUIRED');
function vslGet(string $key, ?array $allowed = null, string $default = ''): string {
    $v = $_GET[$key] ?? null;
    $v = is_string($v) ? $v : $default;
    return $allowed === null || in_array($v, $allowed, true) ? $v : $default;
}
function vslText($v, int $max): string {
    return is_string($v) ? mb_substr(trim(strip_tags($v)), 0, $max) : '';
}
function vslMsk($value): ?string {
    return $value ? (new DateTimeImmutable((string)$value, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'))->format('Y-m-d H:i') : null;
}
function vslOk(array $data): void {
    $GLOBALS['response_kind'] = 'ok';
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
    exit;
}
function vslErr(int $status, string $code, string $message = '', array $details = []): void {
    http_response_code($status);
    $GLOBALS['response_kind'] = 'error';
    echo json_encode(['error' => ['code' => $code, 'message' => $message, 'details' => (object)$details]], JSON_UNESCAPED_UNICODE);
    exit;
}
function vslRate(string $name, int $id, int $max, int $window): void {
    $GLOBALS['trace'][] = ['rate', $name, $id, $max, $window];
    if (!empty($GLOBALS['fixture']['rate_denied'])) vslErr(429, 'RATE_LIMIT');
}
function vslAudit(int $id, string $action, array $metadata = []): void {
    $GLOBALS['trace'][] = ['audit', $id, $action, $metadata];
}
function db() {
    if (!empty($GLOBALS['fixture']['db_exception'])) throw new RuntimeException('synthetic_private_db_detail');
    if ($GLOBALS['fixture_db'] === null) $GLOBALS['fixture_db'] = new FixtureDb();
    return $GLOBALS['fixture_db'];
}
final class FixtureDb {
    public function prepare(string $sql) {
        $index = count($GLOBALS['queries']) + 1;
        $GLOBALS['queries'][] = ['index' => $index, 'sql' => $sql, 'args' => null];
        $mode = ($GLOBALS['fixture']['fail_query'] ?? 0) === $index ? ($GLOBALS['fixture']['failure'] ?? '') : '';
        if ($mode === 'prepare_false') return false;
        if ($mode === 'prepare_throw') throw new RuntimeException('synthetic_private_prepare_detail');
        return new FixtureStatement($index, $sql, $mode);
    }
}
final class FixtureStatement {
    private int $index;
    private string $sql;
    private string $failure;
    public function __construct(int $index, string $sql, string $failure) {
        $this->index = $index; $this->sql = $sql; $this->failure = $failure;
    }
    public function execute(array $args): bool {
        $GLOBALS['queries'][$this->index - 1]['args'] = $args;
        if ($this->failure === 'execute_throw') throw new RuntimeException('synthetic_private_execute_detail');
        return $this->failure !== 'execute_false';
    }
    public function fetchAll(int $mode) {
        if ($this->failure === 'fetch_throw') throw new RuntimeException('synthetic_private_fetch_detail');
        if ($this->failure === 'fetch_false') return false;
        $f = $GLOBALS['fixture'];
        if (str_starts_with($this->sql, 'SELECT x.status')) return $f['groups'] ?? [];
        if (str_contains($this->sql, 'FROM vs_yk_events')) return $f['diff_rows'] ?? [['diff_n' => $f['diff_n'] ?? 0]];
        $rows = $f['rows'] ?? [];
        if (!empty($f['make_rows'])) {
            $sample = $f['sample'];
            for ($i = 0; $i < $f['make_rows']; $i++) $rows[] = ['id' => $i + 1] + $sample;
        }
        // Query-shape simulator: it is not a MySQL engine or schema acceptance.
        if (str_contains($this->sql, 'ORDER BY x.created_at DESC, x.id DESC')) {
            $kindTie = str_contains($this->sql, 'x.id DESC, x.kind ASC');
            usort($rows, static function (array $a, array $b) use ($kindTie): int {
                $cmp = strcmp($b['created_at'], $a['created_at']);
                if ($cmp !== 0) return $cmp;
                $cmp = $b['id'] <=> $a['id'];
                return $cmp !== 0 ? $cmp : ($kindTie ? strcmp($a['kind'], $b['kind']) : 0);
            });
        }
        if (preg_match('/ LIMIT (\d+) OFFSET (\d+)$/', $this->sql, $m)) return array_slice($rows, (int)$m[2], (int)$m[1]);
        throw new RuntimeException('Unexpected synthetic query shape');
    }
    public function errorCode(): ?string { return $this->failure === 'fetch_state' ? 'HY000' : '00000'; }
}
