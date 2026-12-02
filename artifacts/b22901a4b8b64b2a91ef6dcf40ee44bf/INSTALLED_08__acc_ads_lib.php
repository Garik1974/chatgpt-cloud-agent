<?php
/** ВикСейл «Бухгалтер» — функции чтения рекламы (пакет 28). Подключают api/acc-ads.php и public/ad-report.php. Только чтение. */
declare(strict_types=1);
if (!defined('VSACC_NATIVE_ROUTE') || VSACC_NATIVE_ROUTE !== true) { http_response_code(404); exit; }
require_once __DIR__ . '/_acc_lib.php';
if (!function_exists('vsAccAdStats')) {
/** Показы/клики по креативам за даты (МСК-дни). */
function vsAccAdStats(string $from, string $to, ?int $advId = null): array {
    $w = 'i.day BETWEEN ? AND ?'; $a = [$from, $to];
    if ($advId) { $w .= ' AND c.advertiser_id = ?'; $a[] = $advId; }
    $out = [];
    foreach (vsAccRows("SELECT i.creative_id cid, SUM(i.shows) s, SUM(i.clicks) k FROM ad_impressions i JOIN ads_creatives c ON c.id = i.creative_id WHERE $w GROUP BY i.creative_id", $a) as $r)
        $out[(int)$r['cid']] = ['shows' => (int)$r['s'], 'clicks' => (int)$r['k']];
    if (VSACC_T_AD_CLICKS !== '') foreach (vsAccRows('SELECT x.creative_id cid, SUM(x.clicks) k FROM ' . VSACC_T_AD_CLICKS . " x JOIN ads_creatives c ON c.id = x.creative_id WHERE x.day BETWEEN ? AND ?" . ($advId ? ' AND c.advertiser_id = ?' : '') . ' GROUP BY x.creative_id', $a) as $r) {
        $out[(int)$r['cid']] ??= ['shows' => 0, 'clicks' => 0]; $out[(int)$r['cid']]['clicks'] += (int)$r['k'];
    }
    return $out;
}
/** Оплачено деньгами по креативам: заказ делится поровну между креативами его размещений (остаток копеек — первому). */
function vsAccAdMoney(string $aUtc, string $bUtc, ?int $advId = null): array {
    $sql = 'SELECT o.id oid, o.paid_money_kop m, p.creative_id cid FROM ads_placements p JOIN ' . VSACC_T_ORDERS . ' o ON o.id = p.vsp_payment_id JOIN ads_creatives c ON c.id = p.creative_id
            WHERE o.status IN (' . vsAccIn(VSACC_PAID_ST) . ') AND o.' . VSACC_O_PAID_AT . ' >= ? AND o.' . VSACC_O_PAID_AT . ' < ?' . ($advId ? ' AND c.advertiser_id = ?' : '') . ' ORDER BY o.id, p.creative_id';
    $by = [];
    foreach (vsAccRows($sql, array_merge(VSACC_PAID_ST, [$aUtc, $bUtc], $advId ? [$advId] : [])) as $r) { $by[(int)$r['oid']]['m'] = (int)$r['m']; $by[(int)$r['oid']]['c'][(int)$r['cid']] = 1; }
    $out = [];
    foreach ($by as $o) {
        $cids = array_keys($o['c']); $n = count($cids); $part = intdiv($o['m'], $n); $rest = $o['m'] - $part * $n;
        foreach ($cids as $i => $c) $out[$c] = ($out[$c] ?? 0) + $part + ($i === 0 ? $rest : 0);
    }
    return $out;
}
function vsAccCtr(int $s, int $k): string { return vsAccPct($k, $s); }
/** Дерево рекламодатель → кампания (договор) → креатив. Используется и публичной страницей отчёта (с $advId). */
function vsAccAdTree(array $p, ?int $advId = null): array {
    $stats = vsAccAdStats($p['from'], $p['to'], $advId); $money = vsAccAdMoney($p['a'], $p['b'], $advId);
    $w = $advId ? 'WHERE c.advertiser_id = ?' : ''; $a = $advId ? [$advId] : [];
    $tree = []; $T = ['shows' => 0, 'clicks' => 0, 'm' => 0];
    foreach (vsAccRows("SELECT c.id, c.name, c.form, c.erid, c.status, c.contract_id, c.advertiser_id, a.name an, a.type at, a.inn_mask, k.number kn, k.date kd
             FROM ads_creatives c JOIN ads_advertisers a ON a.id = c.advertiser_id LEFT JOIN ads_contracts k ON k.id = c.contract_id $w ORDER BY a.name, k.id, c.id LIMIT 3000", $a) as $r) {
        $cid = (int)$r['id']; $s = $stats[$cid] ?? ['shows' => 0, 'clicks' => 0]; $m = $money[$cid] ?? 0;
        if (!$s['shows'] && !$s['clicks'] && !$m && $r['status'] !== 'active') continue;
        $aid = (int)$r['advertiser_id']; $kid = (int)($r['contract_id'] ?? 0);
        $tree[$aid] ??= ['id' => $aid, 'name' => (string)$r['an'], 'type' => $r['at'], 'inn_mask' => $r['inn_mask'], 'shows' => 0, 'clicks' => 0, 'm' => 0, 'campaigns' => []];
        $tree[$aid]['campaigns'][$kid] ??= ['id' => $kid, 'number' => $kid ? (string)$r['kn'] : 'Без договора (самореклама)', 'date' => $r['kd'], 'shows' => 0, 'clicks' => 0, 'm' => 0, 'creatives' => []];
        $tree[$aid]['campaigns'][$kid]['creatives'][] = ['id' => $cid, 'name' => (string)$r['name'], 'form' => $r['form'], 'erid' => $r['erid'], 'status' => $r['status'],
            'shows' => $s['shows'], 'clicks' => $s['clicks'], 'ctr' => vsAccCtr($s['shows'], $s['clicks']), 'amount' => vsAccRub($m)];
        foreach ([&$tree[$aid], &$tree[$aid]['campaigns'][$kid], &$T] as &$x) { $x['shows'] += $s['shows']; $x['clicks'] += $s['clicks']; $x['m'] += $m; }
        unset($x);
    }
    $fin = function (array $x): array { $x['ctr'] = vsAccCtr($x['shows'], $x['clicks']); $x['amount'] = vsAccRub($x['m']); unset($x['m']); return $x; };
    $out = [];
    foreach ($tree as $adv) { $adv['campaigns'] = array_values(array_map($fin, $adv['campaigns'])); $out[] = $fin($adv); }
    return ['totals' => $fin($T) + ['fee3' => vsAccRub(intdiv($T['m'] * 3 + 50, 100))], 'advertisers' => $out];
}
function vsAccAdDays(string $from, string $to, ?int $cid, ?int $advId): array {
    $w = 'i.day BETWEEN ? AND ?'; $a = [$from, $to];
    if ($cid) { $w .= ' AND i.creative_id = ?'; $a[] = $cid; }
    if ($advId) { $w .= ' AND c.advertiser_id = ?'; $a[] = $advId; }
    return array_map(fn($r) => ['day' => $r['day'], 'shows' => (int)$r['s'], 'clicks' => (int)$r['k'], 'ctr' => vsAccCtr((int)$r['s'], (int)$r['k'])],
        vsAccRows("SELECT i.day, SUM(i.shows) s, SUM(i.clicks) k FROM ad_impressions i JOIN ads_creatives c ON c.id = i.creative_id WHERE $w GROUP BY i.day ORDER BY i.day LIMIT 400", $a));
}
function vsAccOrd(string $month): array {
    if (!preg_match('/^\d{4}-(0[1-9]|1[0-2])$/', $month)) vslErr(422, 'BAD_MONTH');
    $f = $month . '-01'; $t = (new DateTimeImmutable($f))->modify('last day of this month')->format('Y-m-d');
    $p = vsAccPeriod($f, $t); $st = vsAccAdStats($f, $t); $mo = vsAccAdMoney($p['a'], $p['b']);
    $items = [];
    foreach (vsAccRows('SELECT c.id, c.name, c.erid, c.pay_type, a.name an, a.inn_mask, k.number kn FROM ads_creatives c JOIN ads_advertisers a ON a.id = c.advertiser_id
             LEFT JOIN ads_contracts k ON k.id = c.contract_id ORDER BY a.name, c.id LIMIT 3000') as $r) {
        $s = $st[(int)$r['id']] ?? null; $m = $mo[(int)$r['id']] ?? 0;
        if (!$s && !$m) continue;
        $items[] = ['creative_id' => (int)$r['id'], 'name' => $r['name'], 'erid' => $r['erid'], 'advertiser' => $r['an'], 'inn_mask' => $r['inn_mask'], 'contract' => $r['kn'],
                    'pay_type' => $r['pay_type'], 'shows' => $s['shows'] ?? 0, 'clicks' => $s['clicks'] ?? 0, 'amount' => vsAccRub($m)];
    }
    $deadline = (new DateTimeImmutable($t))->modify('+' . (int)tariff('ads.report_days', 30) . ' days')->format('Y-m-d');   // п. 10 Правил ПП № 974
    return ['month' => $month, 'items' => $items, 'deadline' => $deadline];
}

}
