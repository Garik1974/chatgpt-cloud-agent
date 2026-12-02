<?php
/** Package46 adapter: one existing vs_settings tariff source, never a seeded price list. */
declare(strict_types=1);

if (!function_exists('vsPrcTariffCurrent')) {
    /** Exact defaults extracted from the pinned existing _lk_common.php by the builder. */
    function vsPrcLegacyTariffDefaults(): array { return array(
            'wallet' => array('min_topup' => 100, 'topup_bonus_tiers' => array(), 'topup_bonus_days' => 0),
            'verified_badge.private' => array('account_age_days' => 30, 'no_ban_days' => 90),
            'useful_actions.enabled' => true,
            'useful_actions.monthly_cap' => 100,
            'useful_actions.fast_reply_window_min' => 60,
            'bonuses.bonus_pay_cap_ratio' => 0.5,
        ); }

    function vsPrcPath(array $all, string $path, $default = null) {
        if ($path === '') return $all;
        $cur = $all;
        foreach (explode('.', $path) as $segment) {
            if (!is_array($cur) || !array_key_exists($segment, $cur)) return $default;
            $cur = $cur[$segment];
        }
        return $cur;
    }
    function vsPrcNativePathPut(array &$all, string $path, $value): void {
        $ref = &$all;
        foreach (explode('.', $path) as $segment) {
            if (!is_array($ref)) $ref = [];
            if (!array_key_exists($segment, $ref)) $ref[$segment] = [];
            $ref = &$ref[$segment];
        }
        $ref = $value;
        unset($ref);
    }
    function vsPrcNativeValidPath(string $path): bool {
        return preg_match('/\A[A-Za-z0-9_\-]+(?:\.[A-Za-z0-9_\-]+)*\z/D', $path) === 1;
    }
    /** A catalogue view only. Existing parent objects stay authoritative; conflicts are disabled. */
    function vsPrcOverlay(array $cfg, array $rows): array {
        usort($rows, fn($a, $b) => (substr_count($b['k'], '.') <=> substr_count($a['k'], '.')) ?: strcmp($a['k'], $b['k']));
        foreach ($rows as $row) {
            if (!str_starts_with($row['k'], 'tariff.')) continue;
            $path = substr($row['k'], 7);
            if (!vsPrcNativeValidPath($path)) continue;
            if (array_key_exists('value', $row)) $value = $row['value'];
            else { $value = json_decode($row['v'], true); if (json_last_error() !== JSON_ERROR_NONE) $value = $row['v']; }
            vsPrcNativePathPut($cfg, $path, $value);
        }
        return $cfg;
    }
    function vsPrcNativeTariffState(bool $reset = false): array {
        static $state = null;
        if ($reset) { $state = null; return []; }
        if ($state !== null) return $state;
        $defaults = vsPrcLegacyTariffDefaults(); $tree = []; $rows = []; $exact = [];
        $available = false; $ordered = true;
        try {
            $raw = db()->query("SELECT k, v, updated_at FROM vs_settings WHERE k LIKE 'tariff.%'")->fetchAll(PDO::FETCH_ASSOC);
            $available = true;
        } catch (Throwable $error) {
            // Existing consumers retain their original exact-key fallback if the old schema is still present.
            $ordered = false; $raw = [];
            try { $raw = db()->query("SELECT k, v FROM vs_settings WHERE k LIKE 'tariff.%'")->fetchAll(PDO::FETCH_ASSOC); $available = true; }
            catch (Throwable $fallbackError) { error_log('prices tariff source: ' . get_class($fallbackError)); }
        }
        foreach ($raw as $row) {
            $key = substr((string)$row['k'], 7); $value = json_decode((string)$row['v'], true);
            $exact[$key] = json_last_error() === JSON_ERROR_NONE ? $value : (string)$row['v'];
            $rows[] = ['k' => (string)$row['k'], 'v' => (string)$row['v'], 't' => (string)($row['updated_at'] ?? '')];
        }
        $effective = array_replace($defaults, $exact); $catalogueRows = [];
        foreach ($effective as $key => $value) $catalogueRows[] = ['k' => 'tariff.' . $key, 'value' => $value, 't' => ''];
        return $state = ['tree' => vsPrcOverlay($tree, $catalogueRows), 'exact' => $exact, 'defaults' => $defaults, 'effective' => $effective,
            'available' => $available, 'ordered' => $ordered];
    }
    /** Public tariff() bridge. Existing default lookup rules stay exact, with no imported values. */
    function vsPrcTariffCurrent(string $key, $default = null) {
        $state = vsPrcNativeTariffState();
        if (array_key_exists($key, $state['exact'])) return $state['exact'][$key];
        return array_key_exists($key, $state['defaults']) ? $state['defaults'][$key] : $default;
    }
    /** Editor catalogue: the same source, with an explicit failure instead of invented zeroes. */
    function vsPrcTariffAll(bool $reset = false): array {
        if ($reset) { vsPrcNativeTariffState(true); return []; }
        $state = vsPrcNativeTariffState();
        if (!$state['available'] || !$state['ordered']) throw new RuntimeException('TARIFF_SOURCE_UNAVAILABLE');
        return $state['tree'];
    }
    function vsPrcNativeTariffContract(string $path, bool $lock = false): array {
        if (!vsPrcNativeValidPath($path)) throw new RuntimeException('BAD_TARIFF_PATH');
        if ($lock) {
            if (!db()->inTransaction()) throw new RuntimeException('TARIFF_TRANSACTION_REQUIRED');
            // Lock the canonical root and any pre-existing nested exact keys before resolving the source again.
            $prefix = 'tariff.' . explode('.', $path)[0];
            $statement = db()->prepare('SELECT k, v FROM vs_settings WHERE k = ? OR k LIKE ? FOR UPDATE');
            $statement->execute([$prefix, addcslashes($prefix, '\\_%') . '.%']);
            $statement->fetchAll(PDO::FETCH_ASSOC);
            vsPrcTariffReset();
        }
        $state = vsPrcNativeTariffState();
        if (!$state['available'] || !$state['ordered']) throw new RuntimeException('TARIFF_SOURCE_UNAVAILABLE');
        $keys = [];
        foreach ($state['effective'] as $key => $_) if ($path === $key || str_starts_with($path, $key . '.')) $keys[] = $key;
        if (count($keys) !== 1) return ['ambiguous' => count($keys) > 1, 'found' => false, 'storage' => null, 'value' => null];
        $key = $keys[0]; $whole = $state['effective'][$key];
        $value = $path === $key ? $whole : (is_array($whole) ? vsPrcPath($whole, substr($path, strlen($key) + 1)) : null);
        return ['ambiguous' => false, 'found' => true, 'storage' => $key, 'whole' => $whole, 'value' => $value];
    }
    function vsPrcTariffGet(string $path, $default = null) {
        $contract = vsPrcNativeTariffContract($path);
        if ($contract['ambiguous']) throw new RuntimeException('AMBIGUOUS_TARIFF');
        return $contract['found'] ? $contract['value'] : $default;
    }
    function vsPrcNativeTariffWrite(string $path, $value, int $adminId): void {
        $contract = vsPrcNativeTariffContract($path, true);
        if ($contract['ambiguous'] || !$contract['found']) throw new VslFail(409, 'AMBIGUOUS_TARIFF', [], 'У этой настройки несколько источников. Изменение временно недоступно; нужна сверка настроек.');
        $whole = $contract['whole'];
        if ($path === $contract['storage']) $whole = $value;
        else {
            if (!is_array($whole)) throw new RuntimeException('TARIFF_PARENT_TYPE');
            vsPrcNativePathPut($whole, substr($path, strlen($contract['storage']) + 1), $value);
        }
        // Explicit editor action updates the same canonical parent read by existing tariff() consumers.
        vsPrcSettingPut('tariff.' . $contract['storage'], $whole, $adminId);
    }
    /** These two string keys have explicit exact-key consumers in the existing50 code. */
    function vsPrcNativePeriodWrite(string $path, string $value, int $adminId): void {
        if (!in_array($path, ['bonuses.start_period.from', 'bonuses.start_period.to'], true)) throw new RuntimeException('BAD_PERIOD_KEY');
        $contract = vsPrcNativeTariffContract($path, true);
        if ($contract['ambiguous'] || ($contract['found'] && $contract['storage'] !== $path)) {
            throw new VslFail(409, 'AMBIGUOUS_TARIFF', [], 'Даты заданы в нескольких источниках. Изменение временно недоступно; нужна сверка настроек.');
        }
        vsPrcSettingPut('tariff.' . $path, $value, $adminId);
    }
    function vsPrcTariffReset(): void { vsPrcNativeTariffState(true); }
}
