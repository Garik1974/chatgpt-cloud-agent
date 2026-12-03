<?php
declare(strict_types=1);

/** Shared shell data: own-session authentication, public count and live tariff values. */
function vsShellContext(?int $knownTotal = null): array
{
    $total = $knownTotal;
    if ($total === null && function_exists('db')) {
        try {
            $value = db()->query("SELECT COUNT(*) FROM ads WHERE status = 'published' AND hidden = 0")->fetchColumn();
            $total = is_numeric($value) && (float)$value >= 0 ? (int)$value : null;
        } catch (Throwable $e) {
            error_log('VikSale public shell: count unavailable');
        }
    }
    $prices = [];
    foreach (['basic', 'extended', 'max', 'ultra'] as $tier) {
        $value = null;
        if (function_exists('tariff')) {
            try { $value = tariff('subscriptions.tiers.' . $tier . '.price', null); }
            catch (Throwable $e) { error_log('VikSale public shell: tariff unavailable'); }
        }
        $prices[$tier] = (is_int($value) || is_float($value) || (is_string($value) && is_numeric($value)))
            && is_finite((float)$value) && (float)$value >= 0 && (float)$value <= 100000000
            ? (float)$value : null;
    }
    return [
        'auth' => function_exists('currentUserId') && (int)currentUserId() > 0,
        'csrf' => function_exists('csrfToken') ? (string)csrfToken() : '',
        'total' => $total,
        'prices' => $prices,
    ];
}

/** Fill finite placeholders without touching JSON, scripts, route guards or page markup. */
function vsShellHydrate(string $html, array $context): string
{
    $escape = static fn(string $value): string => htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    $total = $context['total'] ?? null;
    $count = is_int($total) && $total >= 0 ? number_format($total, 0, ',', ' ') : null;
    $values = [
        '{{VIKSALE_SHELL_AUTH}}' => !empty($context['auth']) ? '1' : '0',
        '{{VIKSALE_SHELL_CSRF}}' => $escape((string)($context['csrf'] ?? '')),
        '{{VIKSALE_SHELL_SEARCH}}' => $count === null ? 'Поиск объявлений…' : 'Поиск среди ' . $count . ' объявлений…',
        '{{VIKSALE_SHELL_SEARCH_SHORT}}' => $count === null ? 'Объявления…' : $count . ' объявлений…',
    ];
    foreach (['basic', 'extended', 'max', 'ultra'] as $tier) {
        $price = $context['prices'][$tier] ?? null;
        $valid = (is_int($price) || is_float($price)) && is_finite((float)$price) && $price >= 0 && $price <= 100000000;
        $values['{{VIKSALE_TARIFF_' . strtoupper($tier) . '}}'] = $valid
            ? number_format((float)$price, fmod((float)$price, 1.0) === 0.0 ? 0 : 2, ',', ' ') . ' ₽' . ($price > 0 ? ' за 30 дней' : '')
            : 'Смотреть тариф';
    }
    return strtr($html, $values);
}
