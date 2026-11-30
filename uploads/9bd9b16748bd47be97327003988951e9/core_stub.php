<?php
/** Synthetic Core/PDO dependencies. No constructor/driver/config/environment/real case is used. */
declare(strict_types=1);
class VsOwnerFail extends RuntimeException {
    public string $reason;
    public function __construct(string $reason, string $message = '') { $this->reason = $reason; parent::__construct($message !== '' ? $message : $reason); }
}
function vs64On(): bool { return $GLOBALS['fixture']['owner_on'] ?? true; }
function vs64Key(): string {
    $GLOBALS['trace'][] = ['synthetic_key'];
    if (!empty($GLOBALS['fixture']['key_failure'])) throw new VsOwnerFail('CONFIG', 'synthetic_private_key_detail');
    return str_repeat('T', 32);
}
function vs64Get(string $key, ?string $default = null): ?string {
    $GLOBALS['trace'][] = ['setting_read', $key];
    if ($key !== 'vault.block.7') throw new RuntimeException('UNEXPECTED_SETTINGS_READ');
    return isset($GLOBALS['fixture']['block_until']) ? (string)$GLOBALS['fixture']['block_until'] : $default;
}
function vs64Num(string $key): int {
    $values = ['vault_opens_hour' => 30, 'vault_pdf_day' => 20, 'vault_fwd_day' => 5];
    if (!isset($values[$key])) throw new RuntimeException('UNEXPECTED_NUM_READ');
    return $values[$key];
}
function vs64Set(string $key, string $value, int $by = 0): void {
    if ($key !== 'vault.block.7' || $by !== 0) throw new RuntimeException('UNEXPECTED_SETTINGS_WRITE');
    $GLOBALS['writes'][] = ['synthetic_block', $key];
}
function vs64Alert(string $key, array $data): void { $GLOBALS['trace'][] = ['alert', $key]; }
function vs64Audit(array $admin, string $action, string $detail): void { $GLOBALS['trace'][] = ['audit', $action, $detail]; }
function vs64Db(): PDO {
    if (!empty($GLOBALS['fixture']['db_exception'])) throw new RuntimeException('synthetic_private_db_detail');
    if ($GLOBALS['fixture_db'] === null) $GLOBALS['fixture_db'] = new FixturePDO();
    return $GLOBALS['fixture_db'];
}
function vs64Q(string $sql, array $params = []): PDOStatement {
    // Existing guard/log behavior remains intentionally unchecked; only its controlled queries are allowed here.
    if (str_starts_with($sql, 'SELECT id, case_no,')) throw new RuntimeException('SEARCH_MUST_USE_CHECKED_LOCAL_SELECT');
    $st = vs64Db()->prepare($sql); $st->execute($params); return $st;
}
final class FixturePDO extends PDO {
    public function __construct() {}
    public function prepare(string $query, array $options = []): PDOStatement|false {
        if (str_starts_with($query, 'SELECT id, case_no,') && str_contains($query, ' FROM vs_owner64_vault WHERE ') && str_ends_with($query, ' ORDER BY id DESC LIMIT 20')) $kind = 'search';
        elseif ($query === 'SELECT COUNT(*) FROM vs_owner64_vault_log WHERE admin_id = ? AND action = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR') $kind = 'guard';
        elseif (str_starts_with($query, 'INSERT INTO vs_owner64_vault_log ')) $kind = 'log';
        else throw new RuntimeException('UNEXPECTED_SQL_SCOPE');
        $index = count($GLOBALS['queries']);
        $GLOBALS['queries'][] = ['kind' => $kind, 'sql' => $query, 'args' => null];
        $failure = $kind === 'search' ? ($GLOBALS['fixture']['sql_failure'] ?? '') : '';
        if ($failure === 'prepare_false') return false;
        if ($failure === 'prepare_throw') throw new RuntimeException('synthetic_private_prepare_detail');
        return new FixtureStatement($kind, $index, $failure);
    }
}
final class FixtureStatement extends PDOStatement {
    private string $kind; private int $index; private string $failure; private bool $fetched = false;
    public function __construct(string $kind, int $index, string $failure) { $this->kind = $kind; $this->index = $index; $this->failure = $failure; }
    public function execute(?array $params = null): bool {
        $GLOBALS['queries'][$this->index]['args'] = $params ?? [];
        if ($this->failure === 'execute_throw') throw new RuntimeException('synthetic_private_execute_detail');
        if ($this->failure === 'execute_false') return false;
        if ($this->kind === 'log') $GLOBALS['writes'][] = ['synthetic_search_log', $params];
        return true;
    }
    public function fetchAll(int $mode = PDO::FETCH_DEFAULT, mixed ...$args): array {
        if ($this->kind !== 'search' || $mode !== PDO::FETCH_ASSOC) throw new RuntimeException('UNEXPECTED_FETCH_ALL');
        $this->fetched = true;
        if ($this->failure === 'fetch_throw') throw new RuntimeException('synthetic_private_fetch_detail');
        if ($this->failure === 'fetch_false') return false; // Deliberate TypeError; actual candidate must catch it as unavailable.
        $rows = $GLOBALS['fixture']['rows'] ?? [];
        if (!empty($GLOBALS['fixture']['invalid_utf8_row'])) $rows[0]['fio_mask'] = base64_decode('/w==');
        return $rows;
    }
    public function fetchColumn(int $column = 0): mixed {
        if ($this->kind !== 'guard') throw new RuntimeException('UNEXPECTED_FETCH_COLUMN');
        return $GLOBALS['fixture']['guard_count'] ?? 0;
    }
    public function errorCode(): ?string {
        if ($this->failure === 'error_code_throw') throw new RuntimeException('synthetic_private_sqlstate_detail');
        if ($this->failure === 'execute_state' || ($this->failure === 'fetch_state' && $this->fetched)) return 'HY000';
        if ($this->failure === 'execute_null_state' || ($this->failure === 'fetch_null_state' && $this->fetched)) return null;
        return '00000';
    }
}

/* EXACT_PURE_CORE_HELPERS_BEGIN */
function vs64Msk(?string $utc, string $fmt = 'd.m.Y H:i'): string {
    if (!$utc) return '—';
    try { return (new DateTimeImmutable($utc, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'))->format($fmt); } catch (Throwable $e) { return '—'; }
}


function vs64Hmac(string $kind, string $value): string { return hash_hmac('sha256', $kind . '|' . $value, vs64Key()); }

/* ---------------- нормализация и маски ---------------- */
function vs64Up(string $s): string { return mb_strtoupper(str_replace(['ё', 'Ё'], ['е', 'Е'], trim(preg_replace('/\s+/u', ' ', $s) ?? '')), 'UTF-8'); }
/** ФИО → ['ИВАНОВ','ИВАН','ИВАНОВИЧ'] (только буквы и дефис). */
function vs64FioParts(string $fio): array {
    $fio = vs64Up(preg_replace('/[^\p{L}\- ]/u', ' ', $fio) ?? '');
    return array_values(array_filter(explode(' ', $fio), fn($x) => mb_strlen($x) > 0));
}
function vs64FioMask(string $fio): string {
    $p = vs64FioParts($fio); if (!$p) return '';
    $cap = fn($w) => mb_substr($w, 0, 1) . mb_strtolower(mb_substr($w, 1));
    $out = $cap($p[0]); foreach (array_slice($p, 1, 2) as $w) $out .= ' ' . mb_substr($w, 0, 1) . '.';
    return $out;
}
function vs64CadNorm(string $s): string { return preg_replace('/\s+/', '', $s) ?? ''; }
function vs64CadOk(string $c): bool { return (bool)preg_match('/^\d{2}:\d{2}:\d{6,7}:\d{1,6}$/', $c); }
function vs64CadMask(string $c): string { $p = explode(':', $c); return count($p) === 4 ? $p[0] . ':' . $p[1] . ':****:**' . substr($p[3], -2) : ''; }
function vs64VinNorm(string $v): string {
    $v = strtoupper(preg_replace('/[\s\-]/', '', $v) ?? '');
    $v = strtr($v, ['А' => 'A', 'В' => 'B', 'С' => 'C', 'Е' => 'E', 'Н' => 'H', 'К' => 'K', 'М' => 'M', 'О' => '0', 'Р' => 'P', 'Т' => 'T', 'Х' => 'X', 'У' => 'Y']);   // кириллица-двойник → латиница
    return $v;
}
function vs64VinOk(string $v): bool { return (bool)preg_match('/^[A-HJ-NPR-Z0-9]{17}$/', $v); }
function vs64VinMask(string $v): string { return strlen($v) === 17 ? substr($v, 0, 4) . str_repeat('*', 11) . substr($v, -2) : ''; }   // как в пакете 48

/* EXACT_PURE_CORE_HELPERS_END */
