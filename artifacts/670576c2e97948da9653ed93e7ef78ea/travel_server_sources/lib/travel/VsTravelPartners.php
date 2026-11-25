<?php
/**
 * ВикСейл — пакет 72 «Путешествия». ПАРТНЁРЫ (агрегаторы авиа / ж/д / автобус / жильё) — общий настраиваемый адаптер.
 * Схема: ВикСейл показывает предложения партнёра → посетитель нажимает «Оформить у партнёра» → /api/v7/travel?action=go&t=… →
 *        запись перехода (случайная метка sub_id, без персональных данных) → 302 на ссылку партнёра с меткой. Билет продаёт и отвечает за него ПАРТНЁР.
 * Конкретного партнёра выбирает Игорь. Адреса API, ссылки и разметку ответа вносят в админке «Путешествия → Партнёры» по документации партнёра:
 *   search_url  — https-адрес поиска с подстановками {from} {to} {date} {adults} {children} {marker}
 *   deeplink_url— ссылка оформления: {from} {to} {date} {adults} {marker} {sub_id} {offer}
 *   report_url  — отчёт о заказах по меткам: {date_from} {date_to} {marker}
 *   map_json    — где поля в ответе: {"list":"data.flights","price":"price","depart":"departure_at","arrive":"arrival_at","dur":"duration",
 *                 "carrier":"airline","transfers":"transfers","offer":"link","no":"flight_number","cls":"","auth":"header:X-Access-Token",
 *                 "orders":"data","o_sub":"sub_id","o_ext":"id","o_status":"state","o_amount":"price","o_comm":"profit","o_act":"",
 *                 "status_map":{"processing":"pending","paid":"confirmed","cancelled":"rejected"}, "price_div":1}
 * БЕЗОПАСНОСТЬ: только https; адрес API должен совпадать с хостом из настроек; внутренние адреса (127.*, 10.*, 192.168.*, ::1 …) запрещены;
 * ответ ≤ 2 МБ; таймаут ≤ timeout_ms; ключи расшифровываются только здесь и никуда не выводятся; переход посетителя — только на allowed_hosts;
 * токен перехода подписан (HMAC) и живёт 2 часа — подменить ссылку партнёра из браузера нельзя.
 */
declare(strict_types=1);
require_once __DIR__ . '/VsTravel.php';
if (function_exists('vstrPartners')) return;   // уже подключён

function vstrPartners(string $kind, bool $onlyOn = true): array {
    return vstrRows('SELECT * FROM ' . VSTR_T_PA . ' WHERE FIND_IN_SET(?, kinds)' . ($onlyOn ? ' AND enabled = 1' : '') . ' ORDER BY id LIMIT 5', [$kind]);
}
function vstrSecret(array $p, string $item): ?string {
    $col = $item === 'key' ? 'key_enc' : 'secret_enc';
    if (empty($p[$col]) || !function_exists('vsdsDec')) return null;                                  // шифрование — как у служб доставки 61 (vsIntKey() пакета 25)
    try { return vsdsDec('travel:' . $p['code'], $item, (string)$p[$col]); } catch (Throwable $e) { error_log('travel72 secret: bad blob ' . $p['code']); return null; }
}
function vstrSetSecret(int $pid, string $code, string $item, string $value): void {
    $col = $item === 'key' ? 'key_enc' : 'secret_enc';
    $v = trim($value);
    if ($v === '' || strlen($v) > 400 || preg_match('/[\x00-\x1F\x7F]/', $v)) vslErr(422, 'BAD_SECRET', 'Ключ не подходит: пусто, слишком длинный или есть служебные символы');
    vstrExec('UPDATE ' . VSTR_T_PA . " SET $col = ?" . ($item === 'key' ? ', key_fp = ?' : '') . ' WHERE id = ?',
        $item === 'key' ? [vsdsEnc('travel:' . $code, $item, $v), substr(hash('sha256', $v), 0, 12), $pid] : [vsdsEnc('travel:' . $code, $item, $v), $pid]);
}
function vstrPath($j, string $path) {
    if ($path === '') return null;
    foreach (explode('.', $path) as $k) { if (is_array($j) && array_key_exists($k, $j)) $j = $j[$k]; else return null; }
    return $j;
}
/** Безопасный https-запрос к партнёру. */
function vstrHttp(string $url, array $p, int $timeoutMs): array {
    $u = parse_url($url);
    if (($u['scheme'] ?? '') !== 'https' || empty($u['host'])) throw new RuntimeException('NOT_HTTPS');
    $base = parse_url((string)$p['search_url'], PHP_URL_HOST); $rep = parse_url((string)($p['report_url'] ?? ''), PHP_URL_HOST);
    if (!in_array($u['host'], array_filter([$base, $rep]), true)) throw new RuntimeException('HOST_MISMATCH');
    $ips = @gethostbynamel($u['host']) ?: [];
    if (!$ips) throw new RuntimeException('DNS');
    foreach ($ips as $ip) if (!filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE)) throw new RuntimeException('PRIVATE_IP');
    $map = json_decode((string)($p['map_json'] ?? '{}'), true) ?: [];
    $hdr = ['Accept: application/json', 'User-Agent: ViksaleTravel/1.0'];
    $key = vstrSecret($p, 'key');
    if ($key !== null) {
        $auth = (string)($map['auth'] ?? 'header:Authorization');
        if (str_starts_with($auth, 'header:')) $hdr[] = substr($auth, 7) . ': ' . (substr($auth, 7) === 'Authorization' ? 'Bearer ' : '') . $key;
        elseif (str_starts_with($auth, 'query:')) $url .= (str_contains($url, '?') ? '&' : '?') . rawurlencode(substr($auth, 6)) . '=' . rawurlencode($key);
    }
    $ch = curl_init($url);
    $buf = '';
    curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => false, CURLOPT_FOLLOWLOCATION => false, CURLOPT_PROTOCOLS => CURLPROTO_HTTPS, CURLOPT_HTTPHEADER => $hdr,
        CURLOPT_CONNECTTIMEOUT_MS => min(1500, $timeoutMs), CURLOPT_TIMEOUT_MS => $timeoutMs, CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_RESOLVE => [$u['host'] . ':443:' . $ips[0]],                                            // против подмены DNS между проверкой и запросом
        CURLOPT_WRITEFUNCTION => function ($c, $d) use (&$buf) { $buf .= $d; return strlen($buf) > 2097152 ? 0 : strlen($d); }]);
    $t0 = microtime(true); $ok = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE); $err = curl_errno($ch); curl_close($ch);
    $ms = (int)round((microtime(true) - $t0) * 1000);
    if (!$ok || $err) throw new RuntimeException($err === CURLE_OPERATION_TIMEDOUT ? 'TIMEOUT' : 'NET');
    if ($code !== 200) throw new RuntimeException('HTTP_' . $code);
    $j = json_decode($buf, true, 64);
    if (!is_array($j)) throw new RuntimeException('BAD_JSON');
    return ['j' => $j, 'ms' => $ms];
}
function vstrFill(string $tpl, array $vars): string {
    return preg_replace_callback('/\{([a-z_]+)\}/', fn($m) => array_key_exists($m[1], $vars) ? rawurlencode((string)$vars[$m[1]]) : '', $tpl) ?? '';
}
/** Поиск у партнёров вида $kind (avia|rail|bus|stay). Страница не ждёт дольше timeout_ms; при сбое — последний удачный ответ (stale_at). */
function vstrPartnerSearch(string $kind, array $q): array {
    $from = preg_replace('/[^A-Z0-9]/', '', strtoupper((string)($q['from'] ?? ''))); $to = preg_replace('/[^A-Z0-9]/', '', strtoupper((string)($q['to'] ?? '')));
    $date = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($q['date'] ?? '')) ? (string)$q['date'] : '';
    $ad = max(1, min(9, (int)($q['adults'] ?? 1))); $ch = max(0, min(8, (int)($q['children'] ?? 0)));
    if (strlen($from) < 3 || strlen($to) < 3 || $date === '' || $from === $to) vslErr(422, 'BAD_ROUTE', 'Укажите откуда, куда и дату');
    $all = []; $partners = []; $stale = null;
    foreach (vstrPartners($kind) as $p) {
        $map = json_decode((string)($p['map_json'] ?? '{}'), true) ?: [];
        $vars = ['from' => $from, 'to' => $to, 'date' => $date, 'adults' => $ad, 'children' => $ch, 'marker' => (string)$p['marker']];
        $tms = min((int)$p['timeout_ms'], vstrNum('partner_timeout_ms'));
        try {
            $res = vstrCacheGet("pa:{$p['id']}:$kind:$from:$to:$date:$ad:$ch", max(5, (int)$p['cache_min']) * 60, function () use ($p, $map, $vars, $tms) {
                $r = vstrHttp(vstrFill((string)$p['search_url'], $vars), $p, $tms);
                $list = vstrPath($r['j'], (string)($map['list'] ?? '')); if (!is_array($list)) $list = [];
                $div = max(1, (int)($map['price_div'] ?? 1)); $out = [];
                foreach (array_slice($list, 0, 60) as $it) {
                    $price = (float)vstrPath($it, (string)($map['price'] ?? 'price')); if ($price <= 0) continue;
                    $out[] = ['price' => (int)round($price / $div), 'dep' => mb_substr((string)vstrPath($it, (string)($map['depart'] ?? '')), 0, 25), 'arr' => mb_substr((string)vstrPath($it, (string)($map['arrive'] ?? '')), 0, 25),
                        'dur' => (int)vstrPath($it, (string)($map['dur'] ?? '')), 'carrier' => mb_substr((string)vstrPath($it, (string)($map['carrier'] ?? '')), 0, 60),
                        'tr' => (int)vstrPath($it, (string)($map['transfers'] ?? '')), 'no' => mb_substr((string)vstrPath($it, (string)($map['no'] ?? '')), 0, 20),
                        'cls' => mb_substr((string)vstrPath($it, (string)($map['cls'] ?? '')), 0, 30), 'offer' => mb_substr((string)vstrPath($it, (string)($map['offer'] ?? '')), 0, 300)];
                }
                return ['list' => $out, 'ms' => $r['ms'], 'at' => gmdate('c')];
            });
            if (!empty($res['stale_at'])) $stale = $res['stale_at'];
            vstrExec('UPDATE ' . VSTR_T_PA . ' SET last_ok_at = UTC_TIMESTAMP(), fail_n = 0 WHERE id = ?', [(int)$p['id']]);
            foreach ($res['list'] as $o) { $o['pid'] = (int)$p['id']; $o['ptitle'] = (string)$p['title']; $o['go'] = vstrGoToken((int)$p['id'], $kind, $from, $to, $date, $ad, $o['offer']); unset($o['offer']); $all[] = $o; }
            $partners[] = ['id' => (int)$p['id'], 't' => (string)$p['title'], 'erid' => (string)($p['erid'] ?? ''), 'adv' => (string)($p['advertiser'] ?? ''), 'at' => vslMsk($res['at'] ?? null, 'H:i')];
        } catch (Throwable $e) {
            $code = mb_substr($e->getMessage(), 0, 40);
            vstrExec('UPDATE ' . VSTR_T_PA . ' SET last_err = ?, fail_n = fail_n + 1 WHERE id = ?', [$code, (int)$p['id']]);
            if ((int)$p['fail_n'] + 1 === 5) vstrAlert('travel.partner_down', ['pid' => (int)$p['id'], 'n' => 5]);
            error_log('travel72 partner ' . $p['code'] . ': ' . $code);
        }
    }
    usort($all, fn($a, $b) => $a['price'] <=> $b['price']);                                        // по цене, не по комиссии (решение маркетолога)
    if ($all) vstrRouteHit($kind, $from, $to);
    return ['items' => array_slice($all, 0, 60), 'partners' => $partners, 'stale_at' => $stale];
}
function vstrGoKey(): string { return hash('sha256', 'travel72go|' . (function_exists('vsIntKey') ? bin2hex(vsIntKey()) : (string)getenv('VS_RATE_SALT'))); }
function vstrGoToken(int $pid, string $kind, string $from, string $to, string $date, int $ad, string $offer): string {
    $d = json_encode([$pid, $kind, $from, $to, $date, $ad, $offer, time() + 7200], JSON_UNESCAPED_UNICODE);
    $b = rtrim(strtr(base64_encode($d), '+/', '-_'), '=');
    return $b . '.' . substr(hash_hmac('sha256', $b, vstrGoKey()), 0, 32);
}
/** Переход к партнёру: проверка подписи → запись перехода с меткой → ссылка (только на allowed_hosts). */
function vstrPartnerGo(string $t): string {
    if (strlen($t) > 1200 || !preg_match('/^([A-Za-z0-9_-]+)\.([a-f0-9]{32})$/', $t, $m)) vslErr(400, 'BAD_LINK', 'Ссылка устарела. Обновите поиск');
    if (!hash_equals(substr(hash_hmac('sha256', $m[1], vstrGoKey()), 0, 32), $m[2])) vslErr(400, 'BAD_LINK', 'Ссылка устарела. Обновите поиск');
    $d = json_decode((string)base64_decode(strtr($m[1], '-_', '+/')), true);
    if (!is_array($d) || count($d) !== 8 || (int)$d[7] < time()) vslErr(410, 'EXPIRED', 'Цены обновились. Повторите поиск');
    [$pid, $kind, $from, $to, $date, $ad, $offer] = $d;
    $p = vstrRow('SELECT * FROM ' . VSTR_T_PA . ' WHERE id = ? AND enabled = 1', [(int)$pid]);
    if (!$p) vslErr(404, 'PARTNER_OFF', 'Партнёр сейчас недоступен');
    $sub = vstrClick((string)$kind, ['partner_id' => (int)$pid, 'from' => substr((string)$from, 0, 8), 'to' => substr((string)$to, 0, 8)]);
    $url = '';
    if (preg_match('~^https://~', (string)$offer)) $url = (string)$offer . (str_contains((string)$offer, '?') ? '&' : '?') . 'sub_id=' . $sub;   // готовая ссылка из ответа партнёра
    elseif (!empty($p['deeplink_url'])) $url = vstrFill((string)$p['deeplink_url'], ['from' => $from, 'to' => $to, 'date' => $date, 'adults' => $ad, 'marker' => (string)$p['marker'], 'sub_id' => $sub, 'offer' => $offer]);
    if ($url === '' || strlen($url) > 2000 || preg_match('/[\x00-\x20\x7F<>"\\\\]/', $url)) {   // ПРИЁМКА 19.10: и обратная косая — браузер читает «https://evil\@партнёр» как evil (обход allowed_hosts)
        vstrAlert('travel.partner_bad_link', ['pid' => (int)$pid]); vslErr(502, 'BAD_PARTNER_LINK', 'Партнёр вернул неверную ссылку. Мы уже разбираемся'); }   // без пробелов и переводов строки (заголовок Location)
    $host = (string)parse_url($url, PHP_URL_HOST);
    $allowed = array_filter(preg_split('/\s+/', (string)$p['allowed_hosts']) ?: []);
    $okHost = false; foreach ($allowed as $h) if ($host === $h || str_ends_with($host, '.' . $h)) $okHost = true;
    if (!$okHost || parse_url($url, PHP_URL_SCHEME) !== 'https') { vstrAlert('travel.partner_bad_link', ['pid' => (int)$pid]); vslErr(502, 'BAD_PARTNER_LINK', 'Партнёр вернул неверную ссылку. Мы уже разбираемся'); }
    return $url;
}
/** «Проверить соединение» в админке: тестовый маршрут Москва → Санкт-Петербург через 14 дней. Секреты не выводятся. */
function vstrPartnerTest(int $pid): array {
    $p = vstrRow('SELECT * FROM ' . VSTR_T_PA . ' WHERE id = ?', [$pid]);
    if (!$p) vslErr(404, 'NOT_FOUND');
    $kind = explode(',', (string)$p['kinds'])[0];
    $route = ['avia' => ['MOW', 'LED'], 'rail' => ['2000000', '2004000'], 'bus' => ['MOW', 'LED'], 'stay' => ['MOW', 'MOW']][$kind] ?? ['MOW', 'LED'];
    $map = json_decode((string)($p['map_json'] ?? '{}'), true) ?: [];
    try {
        $r = vstrHttp(vstrFill((string)$p['search_url'], ['from' => $route[0], 'to' => $route[1], 'date' => gmdate('Y-m-d', time() + 14 * 86400), 'adults' => 1, 'children' => 0, 'marker' => (string)$p['marker']]), $p, (int)$p['timeout_ms']);
        $list = vstrPath($r['j'], (string)($map['list'] ?? ''));
        $n = is_array($list) ? count($list) : 0;
        return ['ok' => $n > 0, 'ms' => $r['ms'], 'n' => $n, 'msg' => $n > 0 ? 'Соединение есть: ' . $n . ' предложений за ' . $r['ms'] . ' мс' : 'Ответ пришёл, но список пуст — проверьте поле «где список» в разметке ответа'];
    } catch (Throwable $e) {
        $t = ['NOT_HTTPS' => 'Адрес должен начинаться с https://', 'HOST_MISMATCH' => 'Хост не совпадает с настройками', 'PRIVATE_IP' => 'Адрес ведёт во внутреннюю сеть — запрещено',
            'DNS' => 'Адрес не найден', 'TIMEOUT' => 'Партнёр не ответил вовремя', 'BAD_JSON' => 'Ответ не похож на JSON', 'NET' => 'Нет связи'][$e->getMessage()] ?? ('Ошибка ' . mb_substr($e->getMessage(), 0, 30));
        return ['ok' => false, 'msg' => $t];
    }
}
/** Бот «Синхронизация партнёров»: заказы по нашим меткам за 40 дней → vs_travel_partner_order. Не блокирует сайт (только cron). */
function vstrPartnerSync(int $pid): array {
    $p = vstrRow('SELECT * FROM ' . VSTR_T_PA . " WHERE id = ? AND enabled = 1 AND report_url IS NOT NULL AND report_url <> ''", [$pid]);
    if (!$p) return ['skip' => 1];
    $map = json_decode((string)($p['map_json'] ?? '{}'), true) ?: [];
    $r = vstrHttp(vstrFill((string)$p['report_url'], ['date_from' => gmdate('Y-m-d', time() - 40 * 86400), 'date_to' => gmdate('Y-m-d'), 'marker' => (string)$p['marker']]), $p, 15000);
    $list = vstrPath($r['j'], (string)($map['orders'] ?? '')); if (!is_array($list)) return ['n' => 0];
    $sm = (array)($map['status_map'] ?? []); $div = max(1, (int)($map['price_div'] ?? 1)); $n = 0;
    foreach (array_slice($list, 0, 5000) as $o) {
        $ext = mb_substr((string)vstrPath($o, (string)($map['o_ext'] ?? 'id')), 0, 64); if ($ext === '') continue;
        $st = (string)($sm[(string)vstrPath($o, (string)($map['o_status'] ?? 'status'))] ?? 'pending'); if (!in_array($st, ['pending', 'confirmed', 'paid', 'rejected'], true)) $st = 'pending';
        $sub = preg_replace('/[^a-f0-9]/', '', (string)vstrPath($o, (string)($map['o_sub'] ?? 'sub_id')));
        vstrExec('INSERT INTO ' . VSTR_T_PO . ' (partner_id, sub_id, ext_id, status, order_kop, commission_kop, act_no) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON DUPLICATE KEY UPDATE status = VALUES(status), order_kop = VALUES(order_kop), commission_kop = VALUES(commission_kop), act_no = COALESCE(VALUES(act_no), act_no)',
            [$pid, strlen($sub) === 16 ? $sub : null, $ext, $st, (int)round((float)vstrPath($o, (string)($map['o_amount'] ?? 'price')) / $div * 100),
             (int)round((float)vstrPath($o, (string)($map['o_comm'] ?? 'commission')) / $div * 100), ($a = (string)vstrPath($o, (string)($map['o_act'] ?? ''))) !== '' ? mb_substr($a, 0, 40) : null]);
        $n++;
    }
    return ['n' => $n];
}
function vstrRouteHit(string $kind, string $from, string $to): void {
    try { vstrExec('INSERT INTO ' . VSTR_T_RD . ' (day, kind, r_from, r_to, n) VALUES (UTC_DATE(), ?, ?, ?, 1) ON DUPLICATE KEY UPDATE n = n + 1', [$kind, $from, $to]); } catch (Throwable $e) { /* статистика не важнее страницы */ }
}

