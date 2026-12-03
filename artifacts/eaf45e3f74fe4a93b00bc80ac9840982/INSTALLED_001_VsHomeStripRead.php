<?php
declare(strict_types=1);

/** Exact home-strip projections. No payment, provider, contact or gameplay functions. */
function vsHomeStripCommon(bool $htmlContext): void
{
    if ($htmlContext && !defined('VSL_NO_JSON')) define('VSL_NO_JSON', true);
    if (!function_exists('vslOn')) require_once __DIR__ . '/../api/v7/_lk_common.php';
}

function vsHomeShopStripFlag(): bool
{
    if (function_exists('vsFlag')) return (bool)vsFlag('home_shop_strip');
    return function_exists('feature') && filter_var(feature('home_shop_strip'), FILTER_VALIDATE_BOOLEAN);
}

function vsHomeStripPhoto(string $path): bool
{
    if (strlen($path) > 1024 || !str_starts_with($path, '/uploads/') || preg_match('~[\x00-\x20\x7f\\\\?#]~', $path)) return false;
    $decoded = rawurldecode($path);
    return !preg_match('~[\x00-\x1f\x7f\\\\?#]|(?:^|/)\.{1,2}(?:/|$)~', $decoded)
        && !preg_match('~%(?:2f|5c)~i', $path)
        && (bool)preg_match('~\.(?:jpe?g|png|webp|avif)$~i', $decoded);
}

function vsHomeShopStripRead(): array
{
    if (!vsHomeShopStripFlag()) return ['enabled'=>false, 'items'=>[]];
    if (!function_exists('vssFlag')) require_once __DIR__ . '/../api/v7/_shop_lib.php';
    if (!vssFlag('enabled')) return ['enabled'=>false, 'items'=>[]];
    // The administrator's native home_strip setting is authoritative. This
    // projection implements "new" only; never silently substitute it for another
    // configured mode or turn the strip back on when its own switch is off.
    if (!function_exists('vssmStripCfg')) return ['enabled'=>false, 'items'=>[]];
    $cfg = vssmStripCfg();
    if (($cfg['on'] ?? false) !== true || ($cfg['mode'] ?? '') !== 'new') return ['enabled'=>false, 'items'=>[]];
    $limit = (int)($cfg['count'] ?? 0);
    if ($limit < 4 || $limit > 8) return ['enabled'=>false, 'items'=>[]];
    // Same visibility/stock/group constraints as native vssA_list(sort=new, stock=1).
    // vssCards -> vssProducts -> vssSellerOk supplies the verified-business guard.
    $sql = 'SELECT p.id FROM ' . VSB_T_PRODUCTS . ' p JOIN ' . VSB_T_COMPANIES . ' c ON c.company_id = p.company_id '
        . 'JOIN ' . VSS_T_SSET . ' s ON s.company_id = p.company_id '
        . "WHERE p.status = 'active' AND p.deleted_at IS NULL AND p.listing_id IS NOT NULL AND c.status = 'active' AND s.shop_on = 1 "
        . 'AND NOT EXISTS (SELECT 1 FROM ' . VSS_T_VARS . ' v2 JOIN ' . VSS_T_VGROUPS . ' g2 ON g2.id = v2.group_id WHERE v2.product_id = p.id AND g2.main_product_id <> p.id) '
        . 'AND (SELECT COALESCE(SUM(GREATEST(CAST(st.qty AS SIGNED) - st.reserved, 0)), 0) FROM ' . VSB_T_STOCK . ' st '
        . 'JOIN ' . VSB_T_WH . ' wh ON wh.id = st.wh_id AND wh.deleted_at IS NULL WHERE st.product_id = p.id) > 0 '
        . 'ORDER BY p.created_at DESC, p.id DESC LIMIT 24';
    $ids = array_map('intval', array_column(vsbAll($sql), 'id'));
    $items = [];
    foreach (vssCards($ids) as $card) {
        $img = (string)($card['imgs'][0] ?? '');
        $price = $card['price'] ?? null;
        if (!vsHomeStripPhoto($img) || !is_numeric($price) || !is_finite((float)$price) || (float)$price < 0
            || (float)$price > 1000000000000 || (int)($card['stock'] ?? 0) < 1) continue;
        $title = trim((string)($card['title'] ?? ''));
        if ($title === '' || (int)($card['id'] ?? 0) < 1) continue;
        $items[] = ['id'=>(int)$card['id'], 'title'=>mb_substr($title, 0, 200), 'price'=>(float)$price, 'imgs'=>[$img], 'stock'=>(int)$card['stock']];
        if (count($items) === $limit) break;
    }
    return ['enabled'=>true, 'limit'=>$limit, 'items'=>$items];
}

/** Only an existing visible departure may select a city-specific cache key.
 * Unknown input shares the one native fallback key (Москва). The SELECT is a
 * bounded read against the same confirmed visibility predicate as the strip,
 * not the unverified geo_* dictionary and not an input-derived cache write. */
function vsHomeTravelCity(string $city): array
{
    $norm = vstrNorm(mb_substr(trim($city), 0, 60));
    if ($norm === '') return ['value'=>'', 'known'=>false];
    $canonical = vstrVal('SELECT o.from_norm FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO
        . ' c ON c.id = o.company_id WHERE ' . VSTR_VISIBLE . ' AND o.from_norm = ? LIMIT 1', [$norm]);
    if (!is_string($canonical) || $canonical === '' || mb_strlen($canonical) > 60
        || vstrNorm($canonical) !== $canonical) return ['value'=>'', 'known'=>false];
    return ['value'=>$canonical, 'known'=>true];
}

function vsHomeTravelStripRead(string $city): array
{
    if (!function_exists('vstrStripOn')) {
        require_once __DIR__ . '/VsCitySuggest.php';
        require_once __DIR__ . '/travel/VsTravel.php';
    }
    if (!vstrStripOn()) return ['enabled'=>false, 'dest'=>[]];
    $selected = vsHomeTravelCity($city);
    $data = vstrStripData($selected['value']);
    $dest = [];
    foreach (array_slice((array)($data['dest'] ?? []),0,5) as $item) {
        if (!is_array($item) || !is_string($item['place'] ?? null) || trim($item['place']) === '') continue;
        $price = $item['from_rub'] ?? null;
        $dest[] = ['place'=>mb_substr(trim($item['place']),0,80),
            'from_rub'=>is_numeric($price) && is_finite((float)$price) && (float)$price >= 0 && (float)$price <= 1000000000000 ? (float)$price : null,
            'verified'=>($item['verified'] ?? false) === true];
    }
    if (!$dest) return ['enabled'=>false, 'dest'=>[]];
    // Native helpers preserve module/home-strip switches, offer/company thresholds,
    // minimum-price-per-destination and the registry stamp contract. They may update
    // their technical 10-minute cache; no financial or operational records are written.
    $total = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . ' c ON c.id = o.company_id WHERE ' . VSTR_VISIBLE);
    return ['enabled'=>true, 'city'=>mb_substr((string)($data['city'] ?? ''),0,60), 'city_known'=>$selected['known'] && !empty($data['city_known']),
        'dest'=>$dest, 'total'=>max(0,$total)];
}

function vsHomeStripRead(string $kind, string $city = '', bool $htmlContext = false): array
{
    if (!in_array($kind, ['shop','travel'], true)) return ['enabled'=>false];
    try {
        vsHomeStripCommon($htmlContext);
        return $kind === 'shop' ? vsHomeShopStripRead() : vsHomeTravelStripRead($city);
    } catch (Throwable $e) {
        error_log('VikSale home strip unavailable: ' . $kind);
        return ['enabled'=>false, 'unavailable'=>true];
    }
}

function vsHomeStripInitial(): array
{
    // No server-side city source is proven yet. Native travel fallback is labelled
    // "отправление", never "ваш город"; a selected city is read on the client.
    return ['shop'=>vsHomeStripRead('shop','',true), 'travel'=>vsHomeStripRead('travel','',true)];
}

function vsHomeStripHydrate(string $html, array $data): string
{
    foreach (['shop','travel'] as $kind) {
        $marker = strtoupper($kind);
        $pattern = '~<!--VIKSALE_' . $marker . '_STRIP_BEGIN-->(.*?)<!--VIKSALE_' . $marker . '_STRIP_END-->~s';
        $html = preg_replace_callback($pattern, static fn(array $m): string => !empty($data[$kind]['enabled']) ? $m[1] : '', $html) ?? $html;
    }
    $json = json_encode($data, JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_INVALID_UTF8_SUBSTITUTE | JSON_THROW_ON_ERROR);
    return str_replace('<!--VIKSALE_STRIP_DATA-->', '<script id="vhStripData" type="application/json">' . $json . '</script>', $html);
}
