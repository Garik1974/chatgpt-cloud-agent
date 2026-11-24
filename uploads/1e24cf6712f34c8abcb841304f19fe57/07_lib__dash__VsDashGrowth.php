<?php
/**
 * ВикСейл — дашборд 59, модуль «Рост»: Аналитика, Соцсети и публикации, Яндекс, Рассылки (17.10.2026). PHP 8.0+, PDO MySQL.
 * Подключает api/v7/admin-growth2.php. Читает таблицы пакетов 57 (vsg_*), 49 (vs_mail_*, vs_consents), 63 (vs_seo63_*), 41/53 (ad_impressions,
 * vs_ad_places), 30 (vs_events, vs_search_log — если есть). Новые таблицы — sql/growth59_install.sql (префикс vsg2_).
 * ДЕНЕГ НЕТ: ни одна функция не отдаёт рубли/копейки. Директ — только доля израсходованного дневного лимита в процентах.
 * Персональных данных в ответах нет: только агрегаты (штуки, проценты), запросы поиска без людей, адреса страниц с «*» вместо номеров.
 * SQL — только подготовленные запросы; имена таблиц/колонок — константы адаптера (никогда из запроса).
 */
declare(strict_types=1);

// ---------------- АДАПТЕР (сверить на этапе 0, как в пакетах 49 и 57) ----------------
const VSG2_T_USERS   = 'users';            // account_type, status; legacy mailing adapter remains separate
const VSG2_T_ADS     = 'ads';              // published/active + hidden=0; no photos_count/sold_here/closed_at columns
const VSG2_T_CATS    = 'categories';       // id, parent_id, name — verified live schema
const VSG2_T_CITIES  = 'geo_cities';       // id, name — verified live schema
const VSG2_T_VIP     = 'vs_vip_subs';      // user_id, active_until
const VSG2_T_EVENTS  = 'vs_events';        // пакет 30: id, type(view|contact_chat|contact_phone|contact_call|fav|deal), user_id NULL, ad_id, cat_id, city_id, device, src, ts
const VSG2_T_SEARCH  = 'vs_search_log';    // пакет 30: q_norm, category_id, city_id, results_count, clicked (0/1), ts
const VSG2_SITE      = 'https://cc131013.tw1.ru';
const VSG2_TZ        = 'Europe/Moscow';
const VSG2_SRC = ['search_ya' => 'Поиск Яндекса', 'search_g' => 'Поиск Google', 'direct' => 'Прямые заходы', 'social' => 'Соцсети (Telegram, ВКонтакте)', 'ads' => 'Реклама (Директ)', 'email' => 'Рассылки', 'ref' => 'Другие сайты', 'internal' => 'Приложение и закладки'];
const VSG2_GOALS = ['new_ads' => 'Подано объявлений', 'reg' => 'Регистраций', 'contacts' => 'Контактов с продавцом', 'deals' => 'Сделок', 'business' => 'Новых бизнес-профилей', 'vip' => 'Оформлено VIP (штук)', 'shop_orders' => 'Заказов магазина (штук)', 'subs' => 'Согласий на рассылку'];
const VSG2_DIRECT_METRICS = ['ctr', 'cr', 'clicks_no_conv', 'bounce'];          // правила без рублей; cpc/cpa/cost_no_conv — только «Финансы»
const VSG2_SEG_ACT = ['any', 'active7', 'active30', 'sleep30', 'sleep90', 'new14'];
const VSG2_MAIL_KINDS = ['info', 'ad_own', 'digest', 'ad_partner'];
const VSG2_LIMITS = ['per_week' => [1, 7, 2], 'per_day' => [1, 3, 1], 'gap_h' => [6, 168, 24], 'quiet_from' => [18, 23, 21], 'quiet_to' => [6, 11, 9], 'new_pause_days' => [0, 30, 3], 'auto_sleep_days' => [60, 365, 120]];

if (!function_exists('vsg2Q')) {
    function vsg2Q(string $sql, array $p = []): PDOStatement { $st = db()->prepare($sql); $st->execute($p); return $st; }
    function vsg2Has(string $t): bool { static $c = []; if (!isset($c[$t])) { $c[$t] = (bool)vsg2Q('SHOW TABLES LIKE ?', [$t])->fetchColumn(); } return $c[$t]; }
    function vsg2Set(string $k, $def = null) { $r = vsg2Q('SELECT v FROM vsg2_settings WHERE k = ?', [$k])->fetchColumn(); return $r === false ? $def : json_decode((string)$r, true); }
    function vsg2Put(string $k, $v, int $by): void { vsg2Q('INSERT INTO vsg2_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)', [$k, json_encode($v, JSON_UNESCAPED_UNICODE), $by]); }
    function vsg2Audit(array $A, string $area, string $act, string $what): void {
        vsg2Q('INSERT INTO vsg2_audit (admin_id, role, area, action, what, created_at) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP())', [(int)$A['id'], (string)$A['role'], $area, $act, mb_substr($what, 0, 400)]);
        if (function_exists('vsdOA')) vsdOA($A, 'growth', $area . '.' . $act, mb_substr($what, 0, 200));
    }
    function vsg2R1($v): float { return round((float)$v, 1); }
    function vsg2Pct($a, $b): float { return $b > 0 ? round($a / $b * 100, 1) : 0.0; }

    /** Only metrics without a verified live adapter belong here. Never report them as zero. */
    function vsg2Unavailable(array $keys): array {
        $reasons = [
            'deals' => 'Сделки недоступны: источник отметок «Продано на ВикСейл» и заказов не согласован.',
            'photo' => 'Доля объявлений с фото недоступна: источник фотографий не подключён к этому отчёту.',
            'vip' => 'Оформления VIP недоступны: источник оформлений не согласован с текущей схемой.',
        ];
        return array_intersect_key($reasons, array_fill_keys($keys, true));
    }

    /** Период: [from, to, days, prevFrom, prevTo, label, cmpLabel|null] — даты по Москве, Y-m-d. */
    function vsg2Period(array $g): array {
        $tz = new DateTimeZone(VSG2_TZ); $to = new DateTimeImmutable('today', $tz);
        $p = (string)($g['period'] ?? '30');
        if ($p === 'custom' && preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($g['from'] ?? '')) && preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($g['to'] ?? ''))) {
            $f = new DateTimeImmutable($g['from'], $tz); $to = new DateTimeImmutable($g['to'], $tz);
            if ($f > $to) [$f, $to] = [$to, $f];
            $n = min(366, (int)$f->diff($to)->days + 1); $from = $to->modify('-' . ($n - 1) . ' days');
        } else {
            $n = $p === '7' ? 7 : ($p === '90' ? 90 : ($p === 'month' ? (int)$to->format('j') : 30));
            $from = $to->modify('-' . ($n - 1) . ' days');
        }
        $cmp = (string)($g['cmp'] ?? 'prev');
        if ($cmp === 'year') { $pf = $from->modify('-1 year'); $pt = $to->modify('-1 year'); $cl = 'год назад'; }
        elseif ($cmp === 'none') { $pf = $pt = null; $cl = null; }
        else { $pt = $from->modify('-1 day'); $pf = $pt->modify('-' . ($n - 1) . ' days'); $cl = 'прошлые ' . $n . ' дн.'; }
        return ['from' => $from->format('Y-m-d'), 'to' => $to->format('Y-m-d'), 'n' => $n, 'pfrom' => $pf ? $pf->format('Y-m-d') : null, 'pto' => $pt ? $pt->format('Y-m-d') : null,
                'label' => $n . ' дн. по ' . $to->format('d.m'), 'cmp' => $cl];
    }
    /** Условия фильтров (город, категория, устройство) для vs_events/vs_search_log. Значения — только целые числа и белый список. */
    function vsg2Filt(array $g, array &$p, string $a = 'e'): string {
        $w = '';
        if ((int)($g['city'] ?? 0) > 0) { $w .= " AND $a.city_id = ?"; $p[] = (int)$g['city']; }
        if ((int)($g['cat'] ?? 0) > 0) { $w .= " AND $a.cat_id = ?"; $p[] = (int)$g['cat']; }
        if (in_array($g['dev'] ?? '', ['mobile', 'tablet', 'desktop'], true) && $a === 'e') { $w .= " AND $a.device = ?"; $p[] = $g['dev']; }
        return $w;
    }
    function vsg2Ev(string $types, string $from, string $to, array $g): int {   // количество событий пакета 30 за период
        if (!vsg2Has(VSG2_T_EVENTS)) return 0;
        $p = [$from . ' 00:00:00', $to . ' 23:59:59']; $in = implode(',', array_fill(0, count(explode(',', $types)), '?')); $p = array_merge($p, explode(',', $types));
        $w = vsg2Filt($g, $p);
        return (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_EVENTS . " e WHERE e.ts BETWEEN CONVERT_TZ(?, '" . VSG2_TZ . "', '+00:00') AND CONVERT_TZ(?, '" . VSG2_TZ . "', '+00:00') AND e.type IN ($in)$w", $p)->fetchColumn();
    }
    function vsg2Visits(string $from, string $to): int {   // Метрика (все источники) → свой счётчик 57
        $v = (int)vsg2Q('SELECT COALESCE(SUM(visits),0) FROM vsg_metrika_src WHERE day BETWEEN ? AND ?', [$from, $to])->fetchColumn();
        return $v ?: (int)vsg2Q("SELECT COALESCE(SUM(visits),0) FROM vsg_stat_src WHERE day BETWEEN ? AND ?", [$from, $to])->fetchColumn();
    }

    /* ======================= АНАЛИТИКА ======================= */
    function vsg2Summary(array $g, string $role): array {
        $P = vsg2Period($g); $c = $P['cmp'] !== null;
        $days = []; $d = new DateTimeImmutable($P['from']); $pd = $c ? new DateTimeImmutable($P['pfrom']) : null;
        $vis = []; foreach (vsg2Q('SELECT day, SUM(visits) v FROM vsg_metrika_src WHERE day BETWEEN ? AND ? GROUP BY day', [$P['pfrom'] ?? $P['from'], $P['to']])->fetchAll(PDO::FETCH_KEY_PAIR) as $k => $v) $vis[$k] = (int)$v;
        for ($i = 0; $i < $P['n']; $i++) {
            $k = $d->modify("+$i days")->format('Y-m-d'); $pk = $pd ? $pd->modify("+$i days")->format('Y-m-d') : null;
            $days[] = ['d' => $k, 'title' => vsg2Day($k), 'v' => $vis[$k] ?? 0, 'pv' => $pk ? ($vis[$pk] ?? 0) : null, 'ptitle' => $pk ? vsg2Day($pk) : null, 'c' => vsg2Ev('contact_chat,contact_phone,contact_call', $k, $k, $g)];
        }
        $V = vsg2Visits($P['from'], $P['to']); $PV = $c ? vsg2Visits($P['pfrom'], $P['pto']) : null;
        $users = (int)vsg2Q('SELECT COALESCE(SUM(users),0) FROM vsg_metrika_src WHERE day BETWEEN ? AND ?', [$P['from'], $P['to']])->fetchColumn();
        $pusers = $c ? (int)vsg2Q('SELECT COALESCE(SUM(users),0) FROM vsg_metrika_src WHERE day BETWEEN ? AND ?', [$P['pfrom'], $P['pto']])->fetchColumn() : null;
        $na = fn($f, $t) => (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_ADS . ' WHERE created_at BETWEEN ? AND ?', [$f . ' 00:00:00', $t . ' 23:59:59'])->fetchColumn();
        $C = vsg2Ev('contact_chat,contact_phone,contact_call', $P['from'], $P['to'], $g); $PC = $c ? vsg2Ev('contact_chat,contact_phone,contact_call', $P['pfrom'], $P['pto'], $g) : null;
        $deals = static fn($f, $t) => null; // No partial event-only substitution for the complete deals metric.
        [$z, $zp] = vsg2ZeroPct($P['from'], $P['to'], $g); [$pz] = $c ? vsg2ZeroPct($P['pfrom'], $P['pto'], $g) : [null];
        [$sh, $cl] = vsg2Ads($P['from'], $P['to']); [$psh, $pcl] = $c ? vsg2Ads($P['pfrom'], $P['pto']) : [0, 0];
        $kpi = [['k' => 'visits', 't' => 'Визиты', 'v' => $V, 'pv' => $PV], ['k' => 'users', 't' => 'Посетители', 'v' => $users, 'pv' => $pusers],
            ['k' => 'new_ads', 't' => 'Новые объявления', 'v' => $na($P['from'], $P['to']), 'pv' => $c ? $na($P['pfrom'], $P['pto']) : null, 'go' => ['tab' => 'lst']],
            ['k' => 'contacts', 't' => 'Контакты с продавцом', 'v' => $C, 'pv' => $PC, 'go' => ['tab' => 'fun']],
            ['k' => 'deals', 't' => 'Сделки', 'v' => $deals($P['from'], $P['to']), 'pv' => $c ? $deals($P['pfrom'], $P['pto']) : null, 'go' => ['tab' => 'fun']],
            ['k' => 'conv', 't' => 'Конверсия в контакт', 'v' => vsg2Pct($C, $V), 'pv' => $c ? vsg2Pct($PC, $PV) : null, 'unit' => '%', 'go' => ['tab' => 'fun']],
            ['k' => 'zero', 't' => 'Поиск без результата', 'v' => $z, 'pv' => $pz, 'unit' => '%', 'good' => 'down', 'go' => ['tab' => 'srch']]];
        if ($role !== 'editor') $kpi[] = ['k' => 'ctr', 't' => 'CTR рекламы', 'v' => vsg2Pct($cl, $sh), 'pv' => $c ? vsg2Pct($pcl, $psh) : null, 'unit' => '%', 'go' => ['tab' => 'adv']];
        return ['period' => ['label' => $P['label']], 'cmp' => $c ? ['label' => $P['cmp']] : null, 'kpi' => $kpi, 'days' => $days, 'insights' => vsg2Insights($P, $g, $role), 'unavailable' => vsg2Unavailable(['deals'])];
    }
    function vsg2Day(string $ymd): string { static $wd = ['вс', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'], $m = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];
        $t = strtotime($ymd . ' 12:00:00'); return $wd[(int)date('w', $t)] . ', ' . (int)date('j', $t) . ' ' . $m[(int)date('n', $t) - 1]; }
    function vsg2ZeroPct(string $f, string $t, array $g): array {
        if (!vsg2Has(VSG2_T_SEARCH)) return [null, 0];
        $p = [$f . ' 00:00:00', $t . ' 23:59:59']; $w = vsg2Filt(['city' => $g['city'] ?? 0], $p, 's');
        $r = vsg2Q('SELECT COUNT(*) n, SUM(s.results_count = 0) z FROM ' . VSG2_T_SEARCH . " s WHERE s.ts BETWEEN ? AND ?$w", $p)->fetch(PDO::FETCH_ASSOC);
        return [vsg2Pct((int)$r['z'], (int)$r['n']), (int)$r['n']];
    }
    function vsg2Ads(string $f, string $t): array {
        if (!vsg2Has('ad_impressions')) return [0, 0];
        $r = vsg2Q('SELECT COALESCE(SUM(shows),0), COALESCE(SUM(clicks),0) FROM ad_impressions WHERE day BETWEEN ? AND ?', [$f, $t])->fetch(PDO::FETCH_NUM); return [(int)$r[0], (int)$r[1]];
    }
    /** «Что сделать»: правила по цифрам (пороги — в vsg2_settings 'insight.*', не в коде). Без денег. */
    function vsg2Insights(array $P, array $g, string $role): array {
        $o = [];
        $f = vsg2Funnel($g, 'none'); $s = $f['steps']; $worst = null; $wv = 0;
        for ($i = 1; $i < count($s); $i++) { if ($s[$i]['n'] === null || $s[$i - 1]['n'] === null) continue; $lost = 1 - $s[$i]['n'] / max(1, $s[$i - 1]['n']); if ($lost > $wv && $i > 1) { $wv = $lost; $worst = $i; } }
        if ($worst) $o[] = ['prio' => 1, 't' => 'Самый большой провал воронки: «' . mb_strtolower($s[$worst - 1]['t']) . ' → ' . mb_strtolower($s[$worst]['t']) . '»', 'd' => 'Дошли ' . vsg2Pct($s[$worst]['n'], $s[$worst - 1]['n']) . ' %. Проверьте объявления без фото и без цены — там контакт реже всего.', 'act' => ['t' => 'Открыть воронку', 'antab' => 'fun']];
        $z = vsg2SearchZero($P['from'], $P['to'], $g, 1);
        if ($z) $o[] = ['prio' => 1, 't' => 'Ищут «' . $z[0]['q'] . '» — нашлось ' . $z[0]['res'], 'd' => 'За период ' . $z[0]['n'] . ' поисков без результата. Позовите продавцов рассылкой и сделайте страницу популярного запроса.', 'act' => ['t' => 'Поиск по сайту', 'antab' => 'srch']];
        $src = vsg2Sources($g)['rows']; usort($src, fn($a, $b) => $b['bounce'] <=> $a['bounce']);
        if ($src && $src[0]['bounce'] >= (float)vsg2Set('insight.bounce_max', 60) && $src[0]['visits'] >= 300) $o[] = ['prio' => 2, 't' => $src[0]['t'] . ': ' . $src[0]['bounce'] . ' % уходят сразу', 'd' => 'Люди пришли не за тем: проверьте, куда ведут ссылки постов, писем и рекламы.', 'act' => ['t' => 'Источники', 'antab' => 'src']];
        if ($role !== 'editor' && vsg2Has('vsg_direct_actions')) { $n = (int)vsg2Q("SELECT COUNT(*) FROM vsg_direct_actions WHERE status = 'proposed'")->fetchColumn(); if ($n) $o[] = ['prio' => 2, 't' => 'Робот Директа предлагает паузу (' . $n . ')', 'd' => 'Кампании с низкой конверсией. Решение — во вкладке «Директ».', 'act' => ['t' => 'Директ', 'screen' => 'yandex', 'tab' => 'direct']]; }
        if (vsg2Has('vs_seo63_tasks')) { $u = (int)vsg2Q("SELECT COUNT(*) FROM vs_seo63_tasks WHERE status = 'new' AND prio <= 2")->fetchColumn(); if ($u) $o[] = ['prio' => 3, 't' => 'Срочных задач SEO: ' . $u, 'd' => 'Сначала — те, что на страницах с большим трафиком.', 'act' => ['t' => 'SEO', 'screen' => 'seo', 'tab' => 'fix']]; }
        return $o;
    }
    function vsg2Sources(array $g): array {
        $P = vsg2Period($g); $map = ['Переходы из поисковых систем' => 'search', 'Прямые заходы' => 'direct', 'Переходы из социальных сетей' => 'social', 'Переходы по рекламе' => 'ads', 'Переходы из почтовых рассылок' => 'email', 'Переходы по ссылкам на сайтах' => 'ref', 'Внутренние переходы' => 'internal'];
        $agg = function (string $f, string $t) { return vsg2Q('SELECT source, SUM(visits) v, AVG(bounce_pct) b, AVG(avg_sec) s FROM vsg_metrika_src WHERE day BETWEEN ? AND ? GROUP BY source', [$f, $t])->fetchAll(PDO::FETCH_ASSOC); };
        $cur = $agg($P['from'], $P['to']); $prev = $P['pfrom'] ? array_column($agg($P['pfrom'], $P['pto']), 'v', 'source') : [];
        $tot = array_sum(array_column($cur, 'v')) ?: 1; $rows = [];
        foreach ($cur as $r) {
            $k = $map[$r['source']] ?? 'ref'; $con = vsg2Has(VSG2_T_EVENTS) ? (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_EVENTS . " WHERE type IN ('contact_chat','contact_phone','contact_call') AND src = ? AND ts BETWEEN ? AND ?", [$k, $P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59'])->fetchColumn() : 0;
            $rows[] = ['k' => $k, 't' => (string)$r['source'], 'visits' => (int)$r['v'], 'pv' => $P['pfrom'] ? (int)($prev[$r['source']] ?? 0) : null, 'share' => vsg2Pct($r['v'], $tot), 'bounce' => vsg2R1($r['b']), 'time' => max(1, (int)round($r['s'] / 60)) . ' мин', 'contacts' => $con, 'conv' => vsg2Pct($con, $r['v'])];
        }
        usort($rows, fn($a, $b) => $b['visits'] <=> $a['visits']);
        $utm = vsg2Has('vsg2_utm') ? vsg2Q('SELECT campaign, source, medium, clicks visits, contacts FROM vsg2_utm ORDER BY clicks DESC LIMIT 30')->fetchAll(PDO::FETCH_ASSOC) : [];
        foreach ($utm as &$u) { $u['visits'] = (int)$u['visits']; $u['contacts'] = (int)$u['contacts']; $u['conv'] = vsg2Pct($u['contacts'], $u['visits']); } unset($u);
        return ['cmp' => $P['cmp'] ? ['label' => $P['cmp']] : null, 'rows' => $rows, 'utm' => $utm, 'note' => 'Визиты — Метрика (согласившиеся на аналитику) и свой счётчик 57; контакты — события сайта. ' . $P['label'] . '.'];
    }
    function vsg2Funnel(array $g, string $split): array {
        $P = vsg2Period($g); $V = vsg2Visits($P['from'], $P['to']); $PV = $P['pfrom'] ? vsg2Visits($P['pfrom'], $P['pto']) : null;
        $st = function ($f, $t, $V) use ($g) { return [$V, vsg2Ev('view', $f, $t, $g), vsg2Ev('contact_chat,contact_phone,contact_call', $f, $t, $g), null]; };
        $c = $st($P['from'], $P['to'], $V); $p = $P['pfrom'] ? $st($P['pfrom'], $P['pto'], $PV) : [null, null, null, null];
        $T = [['visit', 'Зашли на сайт', 'визиты'], ['view', 'Смотрели объявление', 'открыли хотя бы одно'], ['contact', 'Написали или позвонили', 'чат, телефон, звонок через сайт'], ['deal', 'Сделка', '«Продано на ВикСейл» или заказ']];
        $steps = []; foreach ($T as $i => $x) $steps[] = ['k' => $x[0], 't' => $x[1], 'd' => $x[2], 'n' => $c[$i], 'pn' => $p[$i]];
        $out = ['cmp' => $P['cmp'] ? ['label' => $P['cmp']] : null, 'steps' => $steps, 'split' => [], 'advice' => [], 'unavailable' => vsg2Unavailable(['deals'])];
        $col = ['cat' => 'cat_id', 'city' => 'city_id', 'dev' => 'device', 'src' => 'src'][$split] ?? null;
        if ($col && vsg2Has(VSG2_T_EVENTS)) {   // по разрезу: визит ≈ первый просмотр сессии (тип visit), см. пакет 30
            $rows = vsg2Q('SELECT ' . $col . " k, SUM(type='visit') a, SUM(type='view') b, SUM(type IN ('contact_chat','contact_phone','contact_call')) c, NULL d FROM " . VSG2_T_EVENTS . ' WHERE ts BETWEEN ? AND ? GROUP BY ' . $col . ' ORDER BY a DESC LIMIT 12', [$P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59'])->fetchAll(PDO::FETCH_ASSOC);
            $names = $split === 'cat' ? vsg2Names(VSG2_T_CATS) : ($split === 'city' ? vsg2Names(VSG2_T_CITIES) : ['mobile' => 'Телефон', 'tablet' => 'Планшет', 'desktop' => 'Компьютер'] + VSG2_SRC);
            foreach ($rows as $r) $out['split'][] = ['t' => $names[$r['k']] ?? (string)$r['k'], 'steps' => [(int)$r['a'], (int)$r['b'], (int)$r['c'], null]];
        }
        return $out;
    }
    function vsg2Names(string $t): array {
        if (!in_array($t, [VSG2_T_CATS, VSG2_T_CITIES], true)) throw new InvalidArgumentException('DIMENSION');
        return vsg2Q('SELECT id, name AS title FROM ' . $t . ' ORDER BY id LIMIT 2000')->fetchAll(PDO::FETCH_KEY_PAIR);
    }
    function vsg2Listings(array $g): array {
        $P = vsg2Period($g); $cats = vsg2Names(VSG2_T_CATS); $cities = vsg2Names(VSG2_T_CITIES);
        $by = function (string $col, array $names) use ($P) {
            $r = vsg2Q('SELECT a.' . $col . " k, SUM(a.status IN ('published','active') AND COALESCE(a.hidden,0)=0) active, SUM(a.created_at BETWEEN ? AND ?) nw, SUM(a.created_at BETWEEN ? AND ?) pnw, NULL photo FROM " . VSG2_T_ADS . ' a GROUP BY a.' . $col . ' ORDER BY active DESC LIMIT 30',
                [$P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59', ($P['pfrom'] ?? $P['from']) . ' 00:00:00', ($P['pto'] ?? $P['to']) . ' 23:59:59'])->fetchAll(PDO::FETCH_ASSOC);
            $o = []; foreach ($r as $x) {
                $ev = vsg2Has(VSG2_T_EVENTS) ? vsg2Q('SELECT SUM(type=\'view\') v, SUM(type IN (\'contact_chat\',\'contact_phone\',\'contact_call\')) c, COUNT(DISTINCT CASE WHEN type IN (\'contact_chat\',\'contact_phone\',\'contact_call\') THEN ad_id END) ac FROM ' . VSG2_T_EVENTS . ' WHERE ' . ($col === 'category_id' ? 'cat_id' : 'city_id') . ' = ? AND ts BETWEEN ? AND ?', [$x['k'], $P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59'])->fetch(PDO::FETCH_ASSOC) : ['v' => 0, 'c' => 0, 'ac' => 0];
                $a = max(1, (int)$x['active']);
                $o[] = ['t' => $names[$x['k']] ?? ('#' . $x['k']), 'active' => (int)$x['active'], 'new' => (int)$x['nw'], 'pnew' => (int)$x['pnw'], 'photo' => null, 'views_per' => vsg2R1($ev['v'] / $a), 'contacts_per' => vsg2R1($ev['c'] / $a), 'liq' => vsg2Pct((int)$ev['ac'], $a)];
            } return $o;
        };
        $topC = array_slice($cities, 0, 8, true);
        $heat = ['cols' => array_values($topC)];
        foreach (['active' => "SUM(a.status IN ('published','active') AND COALESCE(a.hidden,0)=0)", 'new' => 'SUM(a.created_at BETWEEN ? AND ?)'] as $m => $expr) {
            $rows = []; foreach (array_slice($cats, 0, 12, true) as $cid => $ct) { $vals = []; foreach ($topC as $ci => $_) { $pp = $m === 'new' ? [$P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59', $cid, $ci] : [$cid, $ci]; $vals[] = (int)vsg2Q("SELECT $expr FROM " . VSG2_T_ADS . ' a WHERE a.category_id = ? AND a.city_id = ?', $pp)->fetchColumn(); } $rows[] = ['t' => $ct, 'vals' => $vals]; }
            $heat[$m] = $rows;
        }
        foreach (['contacts' => "type IN ('contact_chat','contact_phone','contact_call')", 'zero' => null] as $m => $cond) {
            $rows = []; foreach (array_slice($cats, 0, 12, true) as $cid => $ct) { $vals = []; foreach ($topC as $ci => $_) {
                if ($m === 'zero') $vals[] = vsg2Has(VSG2_T_SEARCH) ? (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_SEARCH . ' WHERE results_count = 0 AND category_id = ? AND city_id = ? AND ts BETWEEN ? AND ?', [$cid, $ci, $P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59'])->fetchColumn() : 0;
                else $vals[] = vsg2Has(VSG2_T_EVENTS) ? (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_EVENTS . " WHERE $cond AND cat_id = ? AND city_id = ? AND ts BETWEEN ? AND ?", [$cid, $ci, $P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59'])->fetchColumn() : 0; } $rows[] = ['t' => $ct, 'vals' => $vals]; }
            $heat[$m] = $rows;
        }
        return ['cmp' => $P['cmp'] ? ['label' => $P['cmp']] : null, 'cats' => $by('category_id', $cats), 'cities' => $by('city_id', $cities), 'heat' => $heat, 'advice' => [], 'unavailable' => vsg2Unavailable(['photo'])];
    }
    function vsg2SearchZero(string $f, string $t, array $g, int $lim = 30): array {
        if (!vsg2Has(VSG2_T_SEARCH)) return [];
        $p = [$f . ' 00:00:00', $t . ' 23:59:59']; $w = vsg2Filt(['city' => $g['city'] ?? 0], $p, 's');
        $r = vsg2Q('SELECT s.q_norm q, COUNT(*) n, MAX(s.results_count) res, MAX(s.category_id) cat_id, MAX(s.city_id) city_id FROM ' . VSG2_T_SEARCH . " s WHERE s.ts BETWEEN ? AND ? AND s.results_count <= 2$w GROUP BY s.q_norm HAVING n >= 5 ORDER BY n DESC LIMIT " . max(1, min(100, $lim)), $p)->fetchAll(PDO::FETCH_ASSOC);
        $cats = vsg2Names(VSG2_T_CATS); $cities = vsg2Names(VSG2_T_CITIES);
        foreach ($r as &$x) { $x['n'] = (int)$x['n']; $x['res'] = (int)$x['res']; $x['cat'] = $cats[$x['cat_id']] ?? ''; $x['city'] = $cities[$x['city_id']] ?? ''; $x['idea'] = $x['res'] === 0 ? 'нет ни одного объявления — позвать продавцов, подумать о категории' : 'страница популярного запроса, когда объявлений станет 5+'; } unset($x);
        return $r;
    }
    function vsg2Search(array $g): array {
        $P = vsg2Period($g); $c = $P['pfrom'] !== null;
        [$z, $n] = vsg2ZeroPct($P['from'], $P['to'], $g); [$pz, $pn] = $c ? vsg2ZeroPct($P['pfrom'], $P['pto'], $g) : [null, null];
        $top = vsg2Has(VSG2_T_SEARCH) ? vsg2Q('SELECT q_norm q, COUNT(*) n, MAX(results_count) res, AVG(clicked) * 100 ctr FROM ' . VSG2_T_SEARCH . ' WHERE ts BETWEEN ? AND ? GROUP BY q_norm ORDER BY n DESC LIMIT 30', [$P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59'])->fetchAll(PDO::FETCH_ASSOC) : [];
        foreach ($top as &$x) { $x['n'] = (int)$x['n']; $x['res'] = (int)$x['res']; $x['ctr'] = vsg2R1($x['ctr']); $x['pn'] = $c ? (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_SEARCH . ' WHERE q_norm = ? AND ts BETWEEN ? AND ?', [$x['q'], $P['pfrom'] . ' 00:00:00', $P['pto'] . ' 23:59:59'])->fetchColumn() : null; } unset($x);
        $trend = []; $d = new DateTimeImmutable($P['from']); for ($i = 0; $i < $P['n']; $i++) { $k = $d->modify("+$i days")->format('Y-m-d'); [$zz] = vsg2ZeroPct($k, $k, $g); $trend[] = ['d' => $k, 'title' => vsg2Day($k), 'zero' => $zz]; }
        $cl = vsg2Has(VSG2_T_SEARCH) ? (float)vsg2Q('SELECT AVG(clicked) * 100 FROM ' . VSG2_T_SEARCH . ' WHERE ts BETWEEN ? AND ?', [$P['from'] . ' 00:00:00', $P['to'] . ' 23:59:59'])->fetchColumn() : 0;
        return ['cmp' => $c ? ['label' => $P['cmp']] : null, 'total' => $n, 'ptotal' => $pn, 'zero_pct' => $z, 'pzero_pct' => $pz, 'click_pct' => vsg2R1($cl), 'trend' => $trend, 'zero' => vsg2SearchZero($P['from'], $P['to'], $g), 'top' => $top];
    }
    function vsg2Adv(array $g): array {
        $P = vsg2Period($g); [$sh, $cl] = vsg2Ads($P['from'], $P['to']); [$psh, $pcl] = $P['pfrom'] ? vsg2Ads($P['pfrom'], $P['pto']) : [null, null];
        $days = vsg2Has('ad_impressions') ? vsg2Q('SELECT day, SUM(shows) s, SUM(clicks) c FROM ad_impressions WHERE day BETWEEN ? AND ? GROUP BY day ORDER BY day', [$P['from'], $P['to']])->fetchAll(PDO::FETCH_ASSOC) : [];
        $dd = array_map(fn($r) => ['d' => $r['day'], 'title' => vsg2Day($r['day']), 'ctr' => vsg2Pct($r['c'], $r['s'])], $days);
        $pl = vsg2Has('vs_ad_places') ? vsg2Q('SELECT p.name t, SUM(i.shows) shows, SUM(i.clicks) clicks FROM ad_impressions i JOIN vs_ad_places p ON p.id = i.slot_id WHERE i.day BETWEEN ? AND ? GROUP BY p.id ORDER BY shows DESC', [$P['from'], $P['to']])->fetchAll(PDO::FETCH_ASSOC) : [];
        foreach ($pl as &$x) { $x['shows'] = (int)$x['shows']; $x['clicks'] = (int)$x['clicks']; $x['ctr'] = vsg2Pct($x['clicks'], $x['shows']); $x['pctr'] = null; } unset($x);
        $camp = vsg2Q('SELECT name t, SUM(impressions) shows, SUM(clicks) clicks, SUM(conversions) conv FROM vsg_direct_daily WHERE day BETWEEN ? AND ? GROUP BY campaign_id, name ORDER BY clicks DESC', [$P['from'], $P['to']])->fetchAll(PDO::FETCH_ASSOC);   // cost_kop НЕ читаем — деньги только в «Финансах»
        foreach ($camp as &$x) { $x['src'] = 'Яндекс Директ'; $x['shows'] = (int)$x['shows']; $x['clicks'] = (int)$x['clicks']; $x['conv'] = (int)$x['conv']; $x['ctr'] = vsg2Pct($x['clicks'], $x['shows']); } unset($x);
        return ['cmp' => $P['cmp'] ? ['label' => $P['cmp']] : null, 'shows' => $sh, 'pshows' => $psh, 'clicks' => $cl, 'pclicks' => $pcl, 'ctr' => vsg2Pct($cl, $sh), 'direct_conv' => array_sum(array_column($camp, 'conv')), 'days' => $dd, 'places' => $pl, 'campaigns' => $camp];
    }
    function vsg2Seo(array $g): array {
        $P = vsg2Period($g);
        $last = vsg2Has('vs_seo63_wm') ? vsg2Q('SELECT in_search, queries_json FROM vs_seo63_wm WHERE day <= ? ORDER BY day DESC LIMIT 1', [$P['to']])->fetch(PDO::FETCH_ASSOC) : null;
        $prev = ($P['pto'] && vsg2Has('vs_seo63_wm')) ? vsg2Q('SELECT in_search, queries_json FROM vs_seo63_wm WHERE day <= ? ORDER BY day DESC LIMIT 1', [$P['pto']])->fetch(PDO::FETCH_ASSOC) : null;
        $q = json_decode((string)($last['queries_json'] ?? '[]'), true) ?: []; $pq = array_column(json_decode((string)($prev['queries_json'] ?? '[]'), true) ?: [], null, 'q');
        $avg = fn(array $a) => $a ? round(array_sum(array_column($a, 'pos')) / count($a), 1) : null;
        $days = vsg2Has('vs_seo63_wm') ? vsg2Q('SELECT day, queries_json FROM vs_seo63_wm WHERE day BETWEEN ? AND ? ORDER BY day', [$P['from'], $P['to']])->fetchAll(PDO::FETCH_ASSOC) : [];
        $rows = []; foreach (array_slice($q, 0, 30) as $x) $rows[] = ['q' => (string)$x['q'], 'pos' => vsg2R1($x['pos']), 'ppos' => isset($pq[$x['q']]) ? vsg2R1($pq[$x['q']]['pos']) : null, 'shows' => (int)$x['shows'], 'clicks' => (int)$x['clicks'], 'ctr' => vsg2Pct($x['clicks'], $x['shows']), 'url' => (string)($x['url'] ?? '')];
        return ['cmp' => $P['cmp'] ? ['label' => $P['cmp']] : null, 'in_search' => (int)($last['in_search'] ?? 0), 'pin' => $prev ? (int)$prev['in_search'] : null, 'pos' => $avg($q), 'ppos' => $avg(array_values($pq)),
            'clicks' => array_sum(array_column($q, 'clicks')), 'pclicks' => array_sum(array_column(array_values($pq), 'clicks')), 'urgent' => vsg2Has('vs_seo63_tasks') ? (int)vsg2Q("SELECT COUNT(*) FROM vs_seo63_tasks WHERE status='new' AND prio <= 2")->fetchColumn() : 0,
            'days' => array_map(fn($d) => ['d' => $d['day'], 'title' => vsg2Day($d['day']), 'pos' => $avg(json_decode((string)$d['queries_json'], true) ?: [])], $days), 'queries' => $rows];
    }
    function vsg2GoalFact(string $metric, string $f, string $t): ?int {
        $F = $f . ' 00:00:00'; $T = $t . ' 23:59:59';
        switch ($metric) {
            case 'new_ads': return (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_ADS . ' WHERE created_at BETWEEN ? AND ?', [$F, $T])->fetchColumn();
            case 'reg': return (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_USERS . ' WHERE created_at BETWEEN ? AND ?', [$F, $T])->fetchColumn();
            case 'business': return (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_USERS . " WHERE account_type = 'business' AND created_at BETWEEN ? AND ?", [$F, $T])->fetchColumn();
            case 'contacts': return vsg2Ev('contact_chat,contact_phone,contact_call', $f, $t, []);
            case 'deals': return null;
            case 'vip': return null;
            case 'shop_orders': return vsg2Has('vs_shop_orders') ? (int)vsg2Q("SELECT COUNT(*) FROM vs_shop_orders WHERE status IN ('paid','shipped','done') AND created_at BETWEEN ? AND ?", [$F, $T])->fetchColumn() : 0;   // только количество
            case 'subs': return (int)vsg2Q("SELECT COUNT(*) FROM vs_consents WHERE type = 'marketing' AND action = 'given' AND created_at BETWEEN ? AND ?", [$F, $T])->fetchColumn();
        }
        return 0;
    }
    function vsg2Goals(): array {
        $tz = new DateTimeZone(VSG2_TZ); $now = new DateTimeImmutable('today', $tz); $m0 = $now->modify('first day of this month'); $pm0 = $m0->modify('-1 month'); $pm1 = $m0->modify('-1 day');
        $dm = (int)$now->format('j'); $dim = (int)$now->format('t'); $rows = [];
        foreach (vsg2Q('SELECT id, metric, plan FROM vsg2_goals ORDER BY id')->fetchAll(PDO::FETCH_ASSOC) as $g) {
            $f = vsg2GoalFact($g['metric'], $m0->format('Y-m-d'), $now->format('Y-m-d'));
            $rows[] = ['id' => (int)$g['id'], 'metric' => $g['metric'], 't' => VSG2_GOALS[$g['metric']] ?? $g['metric'], 'plan' => (int)$g['plan'], 'fact' => $f, 'pfact' => vsg2GoalFact($g['metric'], $pm0->format('Y-m-d'), $pm1->format('Y-m-d')), 'src' => $f === null ? 'источник не подключён' : 'сайт', 'forecast' => $f === null ? null : (int)round($f / max(1, $dm) * $dim), 'unavailable_reason' => vsg2Unavailable([$g['metric']])[$g['metric']] ?? null];
        }
        static $mn = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'];
        return ['month' => $mn[(int)$now->format('n') - 1] . ' ' . $now->format('Y'), 'rows' => $rows, 'metrics' => array_map(null, array_keys(VSG2_GOALS), array_values(VSG2_GOALS)), 'unavailable' => vsg2Unavailable(array_values(array_filter(array_column($rows, 'metric'), static fn($m) => in_array($m, ['deals', 'vip'], true))))];
    }
    /** Текст недельного отчёта (письмо cron/growth59-week.php). Без денег и без ПДн. */
    function vsg2WeekText(): string {
        $s = vsg2Summary(['period' => '7', 'cmp' => 'prev'], 'ads'); $L = ['ВикСейл — неделя ' . $s['period']['label'], ''];
        foreach ($s['kpi'] as $k) { if ($k['v'] === null) { $L[] = $k['t'] . ': недоступно'; continue; } $d = $k['pv'] ? round(($k['v'] - $k['pv']) / max(1, $k['pv']) * 100, 1) : 0; $L[] = $k['t'] . ': ' . $k['v'] . (($k['unit'] ?? '') === '%' ? ' %' : '') . ' (' . ($d >= 0 ? '▲ ' : '▼ ') . abs($d) . ' % к прошлой неделе)'; }
        $L[] = ''; $L[] = 'Что сделать:'; foreach ($s['insights'] as $i => $x) $L[] = ($i + 1) . '. ' . $x['t'];
        $L[] = ''; $L[] = 'Подробно: ' . VSG2_SITE . '/admin2/?s=stats'; $L[] = 'Деньги — в «Финансах».';
        return implode("\n", $L);
    }

    /* ======================= СОЦСЕТИ ======================= */
    /** Чистка текста поста от контактов (тот же смысл, что vsgClean пакета 57; если он есть — берём его). */
    function vsg2Clean(string $t): string {
        if (function_exists('vsgClean')) return vsgClean($t);
        $t = preg_replace('/(\+7|8)[\s(\-]*\d{3}[\s)\-]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}/u', '', $t);
        $t = preg_replace('/[\w.+-]+@[\w-]+\.[\w.]+/u', '', $t);
        $t = preg_replace_callback('~(?:https?:)?//\S+|\bwww\.\S+~iu', function ($m) {   // АУДИТ 19-10 — исправлено: хост сверяется точно (было — пропускало viksale.ru.чужой-сайт)
            $u = $m[0]; $full = str_starts_with(strtolower($u), 'www.') ? 'https://' . $u : (str_starts_with($u, '//') ? 'https:' . $u : $u);
            return in_array(strtolower((string)parse_url($full, PHP_URL_HOST)), ['viksale.ru', 'www.viksale.ru'], true) && preg_match('~^https://~i', $full) ? $u : '';
        }, $t) ?? '';
        $t = preg_replace('/@[A-Za-z0-9_]{4,}/u', '', $t);
        $t = preg_replace('/(тел\.?|звоните|пишите в|whats\s?app|вотсап|телеграм)\s*:?/iu', '', $t);
        return trim(preg_replace("/[ \t]{2,}/u", ' ', str_replace(['[', ']'], ['(', ')'], $t)));
    }
    function vsg2Utm(string $path, string $src, string $med, string $camp): string {
        if (!preg_match('~^/[A-Za-z0-9/_\-.]*$~', $path)) throw new InvalidArgumentException('path');
        return VSG2_SITE . $path . (str_contains($path, '?') ? '&' : '?') . http_build_query(['utm_source' => $src, 'utm_medium' => $med, 'utm_campaign' => $camp]);
    }

    /* ======================= РАССЫЛКИ: сегменты ======================= */
    /** Правила сегмента → чистый массив (белые списки, только целые). */
    function vsg2SegClean($r): array {
        $r = is_array($r) ? $r : [];
        $ints = fn($a) => array_values(array_unique(array_filter(array_map('intval', is_array($a) ? array_slice($a, 0, 50) : []), fn($x) => $x > 0)));
        $one = fn($v, array $ok) => in_array($v, $ok, true) ? $v : 'any';
        return ['cities' => $ints($r['cities'] ?? []), 'cats' => $ints($r['cats'] ?? []), 'activity' => $one($r['activity'] ?? 'any', VSG2_SEG_ACT),
            'type' => $one($r['type'] ?? 'any', ['any', 'private', 'business']), 'vip' => $one($r['vip'] ?? 'any', ['any', 'yes', 'no']), 'sellers' => $one($r['sellers'] ?? 'any', ['any', 'yes', 'no']),
            'opened' => $one($r['opened'] ?? 'any', ['any', 'opened90', 'not_opened90'])];
    }
    /** SQL «кому можно писать» = условие пакета 49 (согласие marketing, почта подтверждена, канал включён) + условия сегмента. */
    function vsg2SegSql(array $r, string $channel, array &$p): string {
        $w = [vsmAudienceSql(['segment' => 'all'], $channel, $p)];                       // 38-ФЗ ст. 18: только с действующим согласием (VsMail.php, пакет 49)
        if ($r['cities']) { $w[] = 'u.city_id IN (' . implode(',', array_fill(0, count($r['cities']), '?')) . ')'; array_push($p, ...$r['cities']); }
        if ($r['cats']) { $in = implode(',', array_fill(0, count($r['cats']), '?'));
            $w[] = vsg2Has(VSG2_T_EVENTS) ? 'EXISTS (SELECT 1 FROM ' . VSG2_T_EVENTS . " e WHERE e.user_id = u.id AND e.type IN ('view','fav') AND e.cat_id IN ($in) AND e.ts > UTC_TIMESTAMP() - INTERVAL 90 DAY)"
                                          : 'EXISTS (SELECT 1 FROM ' . VSG2_T_ADS . " a WHERE a.user_id = u.id AND a.category_id IN ($in))"; array_push($p, ...$r['cats']); }
        $act = ['active7' => 'u.last_seen_at > UTC_TIMESTAMP() - INTERVAL 7 DAY', 'active30' => 'u.last_seen_at > UTC_TIMESTAMP() - INTERVAL 30 DAY', 'sleep30' => 'u.last_seen_at < UTC_TIMESTAMP() - INTERVAL 30 DAY',
                'sleep90' => 'u.last_seen_at < UTC_TIMESTAMP() - INTERVAL 90 DAY', 'new14' => 'u.created_at > UTC_TIMESTAMP() - INTERVAL 14 DAY'];
        if (isset($act[$r['activity']])) $w[] = $act[$r['activity']];
        if ($r['type'] === 'business') $w[] = 'u.is_business = 1'; if ($r['type'] === 'private') $w[] = 'u.is_business = 0';
        if ($r['vip'] !== 'any' && vsg2Has(VSG2_T_VIP)) $w[] = ($r['vip'] === 'no' ? 'NOT ' : '') . 'EXISTS (SELECT 1 FROM ' . VSG2_T_VIP . ' v WHERE v.user_id = u.id AND v.active_until > UTC_TIMESTAMP())';
        if ($r['sellers'] !== 'any') $w[] = ($r['sellers'] === 'no' ? 'NOT ' : '') . 'EXISTS (SELECT 1 FROM ' . VSG2_T_ADS . " a2 WHERE a2.user_id = u.id AND a2.status = 'active')";
        if ($r['opened'] !== 'any') $w[] = ($r['opened'] === 'not_opened90' ? 'NOT ' : '') . "EXISTS (SELECT 1 FROM vs_mail_events me WHERE me.user_id = u.id AND me.type = 'open' AND me.at > UTC_TIMESTAMP() - INTERVAL 90 DAY)";
        // новичкам — пауза (кроме приветствия): правило частоты
        $np = (int)vsg2Limits()['new_pause_days']; if ($np > 0 && $r['activity'] !== 'new14') { $w[] = 'u.created_at < UTC_TIMESTAMP() - INTERVAL ? DAY'; $p[] = $np; }
        return implode(' AND ', $w);
    }
    function vsg2SegCount(array $r): array {
        $p = []; $n = (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_USERS . ' u WHERE ' . vsg2SegSql($r, 'email', $p), $p)->fetchColumn();
        $base = function (string $extra) { return (int)vsg2Q('SELECT COUNT(*) FROM ' . VSG2_T_USERS . " u WHERE u.deleted_at IS NULL AND u.blocked_at IS NULL AND $extra")->fetchColumn(); };
        $noCons = $base("NOT EXISTS (SELECT 1 FROM vs_consents c WHERE c.user_id = u.id AND c.type = 'marketing' AND c.action = 'given')");
        $unver = $base('u.email IS NOT NULL AND u.email_verified_at IS NULL');
        $uns = (int)vsg2Q("SELECT COUNT(*) FROM vs_mail_suppress WHERE channel = 'email'")->fetchColumn();
        $freq = (int)vsg2Q("SELECT COUNT(*) FROM (SELECT q.user_id FROM vs_mail_queue q JOIN vs_mail_campaigns c ON c.id = q.campaign_id WHERE q.status = 'sent' AND c.kind <> 'info' AND q.sent_at > UTC_TIMESTAMP() - INTERVAL 7 DAY GROUP BY q.user_id HAVING COUNT(*) >= ?) t", [(int)vsg2Limits()['per_week']])->fetchColumn();
        return ['count' => $n, 'excl' => ['no_consent' => $noCons, 'unsub' => $uns, 'unverified' => $unver, 'freq' => $freq]];
    }
    function vsg2SegDesc(array $r): string {
        $o = []; if ($r['cities']) { $c = vsg2Names(VSG2_T_CITIES); $o[] = implode(', ', array_map(fn($i) => $c[$i] ?? '#' . $i, $r['cities'])); }
        if ($r['cats']) { $c = vsg2Names(VSG2_T_CATS); $o[] = 'интересы: ' . implode(', ', array_map(fn($i) => $c[$i] ?? '#' . $i, $r['cats'])); }
        $A = ['active7' => 'заходили за 7 дней', 'active30' => 'заходили за 30 дней', 'sleep30' => 'не заходили 30+ дней', 'sleep90' => 'не заходили 90+ дней', 'new14' => 'новые за 14 дней']; if (isset($A[$r['activity']])) $o[] = $A[$r['activity']];
        if ($r['type'] !== 'any') $o[] = $r['type'] === 'business' ? 'бизнес' : 'частные лица'; if ($r['vip'] !== 'any') $o[] = $r['vip'] === 'yes' ? 'VIP' : 'без VIP';
        if ($r['sellers'] !== 'any') $o[] = $r['sellers'] === 'yes' ? 'продают' : 'только покупают'; if ($r['opened'] !== 'any') $o[] = $r['opened'] === 'opened90' ? 'открывали письма' : 'не открывали письма 90 дней';
        return $o ? implode(' · ', $o) : 'все, кто согласился на рекламу и новости';
    }
    function vsg2Limits(): array { $o = []; $s = vsg2Set('mail.limits', []); foreach (VSG2_LIMITS as $k => [$a, $b, $d]) $o[$k] = max($a, min($b, (int)($s[$k] ?? $d))); return $o; }
    /** Проверка частоты для ОДНОГО человека в момент отправки (вызывает cron/mail-send.php пакета 49 по правке EDITS). '' — можно, иначе код пропуска. */
    function vsg2FreqOk(int $uid, string $channel, string $kind): string {
        if ($kind === 'info') return '';
        $L = vsg2Limits();
        $q = function (string $int) use ($uid, $channel) { return (int)vsg2Q("SELECT COUNT(*) FROM vs_mail_queue q JOIN vs_mail_campaigns c ON c.id = q.campaign_id WHERE q.user_id = ? AND q.channel = ? AND q.status = 'sent' AND c.kind <> 'info' AND q.sent_at > UTC_TIMESTAMP() - INTERVAL $int", [$uid, $channel])->fetchColumn(); };
        if ($q('7 DAY') >= $L['per_week'] || $q('1 DAY') >= $L['per_day'] || $q((int)$L['gap_h'] . ' HOUR') > 0) return 'FREQ';
        $sl = (int)$L['auto_sleep_days'];
        $hadAny = (int)vsg2Q("SELECT COUNT(*) FROM vs_mail_queue WHERE user_id = ? AND status = 'sent' AND sent_at < UTC_TIMESTAMP() - INTERVAL ? DAY", [$uid, $sl])->fetchColumn();
        if ($hadAny) { $op = (int)vsg2Q("SELECT COUNT(*) FROM vs_mail_events WHERE user_id = ? AND type IN ('open','click') AND at > UTC_TIMESTAMP() - INTERVAL ? DAY", [$uid, $sl])->fetchColumn();
            if (!$op && $q('30 DAY') > 0) return 'FREQ'; }                                // неоткрывающим — не чаще раза в месяц
        return '';
    }
    /** Тихие часы из общих правил (заменяет vsmQuiet пакета 49 по правке). */
    function vsg2Quiet(?string $utc): bool { $L = vsg2Limits(); $d = $utc ? new DateTimeImmutable($utc, new DateTimeZone('UTC')) : new DateTimeImmutable('now', new DateTimeZone('UTC'));
        $h = (int)$d->setTimezone(new DateTimeZone(VSG2_TZ))->format('G'); return $h >= $L['quiet_from'] || $h < $L['quiet_to']; }
    /** Блоки письма: только текст, типы из белого списка; кнопка ведёт на свою страницу. */
    function vsg2Blocks($b): array { $o = []; foreach (array_slice(is_array($b) ? $b : [], 0, 20) as $x) { $t = (string)($x['t'] ?? ''); if (!in_array($t, ['h', 'p', 'btn', 'list'], true)) continue; $v = trim(mb_substr((string)($x['v'] ?? ''), 0, 2000)); if ($v === '') continue; $o[] = ['t' => $t, 'v' => $v]; } return $o; }
}
