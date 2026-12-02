<?php
/** Read-only bonus projection. One existing ledger; no credit, spend, expiry or notification writes. */
declare(strict_types=1);
if (isset($_SERVER['SCRIPT_FILENAME']) && realpath((string)$_SERVER['SCRIPT_FILENAME']) === __FILE__) {
    http_response_code(404); exit;
}

final class VsBonusReadFailure extends RuntimeException {
    public string $publicCode;
    public int $http;
    public function __construct(string $code = 'BONUS_SUMMARY_UNAVAILABLE', int $http = 503) {
        $this->publicCode = $code; $this->http = $http; parent::__construct($code);
    }
}

/** MySQL SUM(BIGINT) is DECIMAL text. Never cast false, fractions, negatives or overflow to zero. */
function vsBonusReadUnsigned($value): int {
    if (is_int($value)) {
        if ($value < 0) throw new VsBonusReadFailure();
        return $value;
    }
    if (!is_string($value) || preg_match('/\A(?:0|[1-9][0-9]*)\z/D', $value) !== 1) throw new VsBonusReadFailure();
    $maximum = (string)PHP_INT_MAX;
    if (strlen($value) > strlen($maximum) || (strlen($value) === strlen($maximum) && strcmp($value, $maximum) > 0)) throw new VsBonusReadFailure();
    return (int)$value;
}
function vsBonusReadAdd(int $a, int $b): int {
    if ($a < 0 || $b < 0 || $a > PHP_INT_MAX - $b) throw new VsBonusReadFailure();
    return $a + $b;
}
function vsBonusReadUid(int $uid): void { if ($uid < 1) throw new VsBonusReadFailure('AUTH', 401); }
function vsBonusReadPredicate(): string {
    // Same eligibility as package50 vsceSoon and the current lots/history reader. NULL expiry is excluded.
    return "user_id = ? AND status = 'active' AND remaining_kop > 0 AND expires_at > UTC_TIMESTAMP()";
}
function vsBonusReadStatement(string $sql, array $args) {
    $statement = db()->prepare($sql);
    if (!$statement || $statement->execute($args) !== true) throw new VsBonusReadFailure();
    return $statement;
}

/** Public helper contract: exact integer kopecks, with errors propagated instead of a fabricated balance. */
function vsBonusBalanceKopRead(int $uid): int {
    vsBonusReadUid($uid);
    $statement = vsBonusReadStatement('SELECT /*+ MAX_EXECUTION_TIME(2000) */ COALESCE(SUM(remaining_kop), 0) FROM vs_bonus_ledger WHERE ' . vsBonusReadPredicate(), [$uid]);
    return vsBonusReadUnsigned($statement->fetchColumn());
}
function vsBonusReadDate($value): DateTimeImmutable {
    if (!is_string($value) || preg_match('/\A[0-9]{4}-[0-9]{2}-[0-9]{2}\z/D', $value) !== 1) throw new VsBonusReadFailure();
    $date = DateTimeImmutable::createFromFormat('!Y-m-d', $value, new DateTimeZone('Europe/Moscow'));
    if (!$date || $date->format('Y-m-d') !== $value) throw new VsBonusReadFailure();
    return $date;
}
function vsBonusReadSetting(string $key, int $default): int {
    $value = tariff($key, $default);
    return vsBonusReadUnsigned($value === null ? $default : $value);
}
function vsBonusReadReason(string $source): string {
    // Original package50 labels only; unknown stored codes are not exposed as user text.
    $names = [
        'welcome_register' => 'Подарок новичку', 'welcome_listing' => 'За первое объявление',
        'referral_invitee' => 'По промокоду друга', 'referral_inviter' => 'За друга по вашему промокоду',
        'useful_action' => 'За полезные действия', 'social_link_vk' => 'За привязку ВКонтакте',
        'social_link_tg' => 'За привязку Telegram', 'vip_monthly' => 'VIP-клиенту на месяц',
        'topup' => 'За пополнение Кошелька', 'photo_pack_bonus' => 'Подарок к пакету фото',
        'pay_gift' => 'Подарок к оплате', 'promo' => 'По акции', 'compensation' => 'Компенсация',
        'admin' => 'Начислено сотрудником', 'restore' => 'Возврат после отказа от услуги', 'game' => 'Игра ВикСейл',
    ];
    return $names[$source] ?? 'ВикКойны';
}

/** One SELECT gives a coherent snapshot of the full balance and the expiry window. */
function vsBonusReadSummary(int $uid): array {
    vsBonusReadUid($uid);
    if (!function_exists('feature') || !function_exists('tariff') || PHP_INT_SIZE < 8) throw new VsBonusReadFailure();
    $banner = filter_var(feature('coins_expiry.banner'), FILTER_VALIDATE_BOOLEAN);
    $window = $banner ? max(1, min(30, vsBonusReadSetting('bonuses.expiry.banner_days', 7))) : 7;
    $minimum = $banner ? max(1, vsBonusReadSetting('bonuses.expiry.min_amount', 10)) : 10;
    $sql = "SELECT /*+ MAX_EXECUTION_TIME(2000) */
        CASE WHEN ? = 1 AND expires_at <= UTC_TIMESTAMP() + INTERVAL ? DAY
             THEN DATE_FORMAT(expires_at + INTERVAL 3 HOUR, '%Y-%m-%d') ELSE NULL END AS expiry_day,
        CASE WHEN ? = 1 AND expires_at <= UTC_TIMESTAMP() + INTERVAL ? DAY
             THEN source ELSE NULL END AS expiry_source,
        SUM(remaining_kop) AS amount_kop,
        DATE_FORMAT(UTC_TIMESTAMP() + INTERVAL 3 HOUR, '%Y-%m-%d') AS today_msk
        FROM vs_bonus_ledger WHERE " . vsBonusReadPredicate() . "
        GROUP BY expiry_day, expiry_source ORDER BY expiry_day, expiry_source LIMIT 1025";
    $statement = vsBonusReadStatement($sql, [$banner ? 1 : 0, $window, $banner ? 1 : 0, $window, $uid]);
    $rows = $statement->fetchAll(PDO::FETCH_ASSOC);
    if (!is_array($rows)) throw new VsBonusReadFailure();
    // Sentinel counts aggregated groups, not lots. Never return a truncated total.
    if (count($rows) > 1024) throw new VsBonusReadFailure('BONUS_SUMMARY_TOO_LARGE', 422);
    $balance = 0; $soon = 0; $days = []; $today = null;
    foreach ($rows as $row) {
        if (!is_array($row) || !array_key_exists('expiry_day', $row) || !array_key_exists('expiry_source', $row)
            || !array_key_exists('amount_kop', $row) || !array_key_exists('today_msk', $row)) throw new VsBonusReadFailure();
        $kopecks = vsBonusReadUnsigned($row['amount_kop']);
        if ($kopecks === 0) throw new VsBonusReadFailure();
        $balance = vsBonusReadAdd($balance, $kopecks);
        $clock = vsBonusReadDate($row['today_msk'])->format('Y-m-d');
        if ($today !== null && $today !== $clock) throw new VsBonusReadFailure();
        $today = $clock;
        if ($row['expiry_day'] === null) {
            if ($row['expiry_source'] !== null) throw new VsBonusReadFailure();
            continue;
        }
        if (!$banner || !is_string($row['expiry_source']) || strlen($row['expiry_source']) > 64) throw new VsBonusReadFailure();
        $day = vsBonusReadDate($row['expiry_day'])->format('Y-m-d');
        if ($day < $today) throw new VsBonusReadFailure();
        $soon = vsBonusReadAdd($soon, $kopecks);
        if (!isset($days[$day])) $days[$day] = ['kop' => 0, 'sources' => []];
        $days[$day]['kop'] = vsBonusReadAdd($days[$day]['kop'], $kopecks);
        $days[$day]['sources'][$row['expiry_source']] = true;
    }
    // Existing JS uses Number(balance) then Math.floor. Keeping kopecks JS-safe prevents rounding across an integer coin.
    if ($balance > 9007199254740991) throw new VsBonusReadFailure();
    $expiry = null;
    if ($banner && $days && intdiv($soon, 100) >= $minimum) {
        ksort($days, SORT_STRING); $first = array_key_first($days); $parts = [];
        foreach (array_slice($days, 0, 3, true) as $day => $group) {
            $reasons = array_values(array_unique(array_map('vsBonusReadReason', array_keys($group['sources']))));
            foreach ($reasons as $i => $reason) if ($i > 0) $reasons[$i] = mb_strtolower(mb_substr($reason, 0, 1)) . mb_substr($reason, 1);
            $parts[] = ['amount' => intdiv($group['kop'], 100), 'amount_kop' => (string)$group['kop'], 'date' => $day,
                'reason' => mb_substr(implode(count($reasons) === 2 ? ' и ' : ', ', $reasons), 0, 80)];
        }
        $left = (int)vsBonusReadDate($today)->diff(vsBonusReadDate($first))->format('%r%a');
        $expiry = ['amount' => intdiv($soon, 100), 'amount_kop' => (string)$soon, 'date' => $first,
            'days_left' => $left, 'window_days' => $window, 'parts' => $parts];
    }
    return ['schema' => 'bonus-summary/v1', 'balance' => sprintf('%d.%02d', intdiv($balance, 100), $balance % 100),
        'balance_kop' => (string)$balance, 'expiring_soon' => $expiry];
}
