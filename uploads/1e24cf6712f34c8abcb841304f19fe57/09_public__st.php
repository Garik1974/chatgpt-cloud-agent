<?php
/**
 * ВикСейл — пакет 57. ПРИЁМНИК СЧЁТЧИКА /st (маршрут: RewriteRule ^st$ /public/st.php [L]).
 * Сделан, чтобы НЕ тормозить сайт: без bootstrap, без сессии, без БД. Проверил — дописал одну строку в файл-буфер вне корня сайта — 204.
 * Буфер разбирает cron/growth-stat.php раз в 5 минут. Всегда отвечает 204 (боту/подделке не подсказываем, что отброшено).
 * Защита: только POST с нашего сайта (Origin/Sec-Fetch-Site), тело ≤ 4 КБ и ≤ 20 событий, метка страницы (HMAC, ≤ 12 ч), отсев ботов по UA,
 * лимит событий в минуту на устройство (APCu, в памяти 2 мин), предел размера буфера на минуту (защита диска), белый список полей.
 * Приватность: IP не пишется. В буфер — только хеши с суточной солью; идентификатор посетителя (vh) — только при согласии на аналитику.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
header('Cache-Control: no-store'); header('X-Robots-Tag: noindex, nofollow'); header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");

const VSST_ORIGIN = 'https://cc131013.tw1.ru';                    // АДАПТЕР: адрес сайта (и https://www…, если есть)
const VSST_MAX_BODY = 4096;
const VSST_MAX_EV = 20;

/** The visitor salt and cohort receipt timestamp use the same Moscow day. */
function vsstMskDay(int $at): string {
    return (new DateTimeImmutable('@' . $at))->setTimezone(new DateTimeZone('Europe/Moscow'))->format('Y-m-d');
}

function vsstEnd(): void { http_response_code(204); exit; }
function vsstEnv(string $k): string { $v = getenv($k); return is_string($v) && $v !== '' ? $v : (string)($_SERVER[$k] ?? ''); }
function vsstApcu(): bool { return function_exists('apcu_enabled') && apcu_enabled(); }
/** Учёт отброшенного (боты/флуд/брак): счётчик в памяти, в буфер — одна строка раз в 10 секунд (не даём флуду писать на диск). */
/** Append and minute selection share the rotation lock; no database or session. */
function vsstAppend(string $dir, array $record): void {
    $lock = @fopen($dir . '/vsg-stat-spool.lock', 'c');
    if (!$lock) return;
    try {
        if (!flock($lock, LOCK_SH)) return;
        $file = $dir . '/ev-' . gmdate('YmdHi') . '.log';
        $cap = (int)(@file_get_contents($dir . '/cap.mb') ?: 20) * 1048576;
        if (@filesize($file) > $cap) return;
        @file_put_contents($file, json_encode($record, JSON_UNESCAPED_SLASHES) . "\n", FILE_APPEND | LOCK_EX);
    } finally { flock($lock, LOCK_UN); fclose($lock); }
}

function vsstDrop(string $dir, string $kind): void
{
    if (!vsstApcu()) vsstEnd();
    apcu_inc('vsst:d:' . $kind, 1, $ok, 300);
    if (apcu_add('vsst:dl', 1, 10)) {
        $c = [];
        foreach (['bot', 'flood', 'bad'] as $k) { $c[$k] = (int)apcu_fetch('vsst:d:' . $k); apcu_store('vsst:d:' . $k, 0, 300); }
        vsstAppend($dir, ['t' => time(), 'drop' => $c]);
    }
    vsstEnd();
}

$dir = rtrim(vsstEnv('VS_STAT_DIR'), '/\\');
if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' || $dir === '') vsstEnd();
$on = @filemtime($dir . '/collect.on');                       // collect.on обновляет cron каждые 5 минут по флагу growth.stat_collect
if (!$on || $on < time() - 1800 || is_file($dir . '/full')) vsstEnd();   // cron не работает 30+ минут или буфер переполнен — не пишем (защита диска)
$origin = (string)($_SERVER['HTTP_ORIGIN'] ?? '');
$sfs = (string)($_SERVER['HTTP_SEC_FETCH_SITE'] ?? '');
if (($origin !== '' && $origin !== VSST_ORIGIN) || ($sfs !== '' && $sfs !== 'same-origin')) vsstDrop($dir, 'bad');
if ((int)($_SERVER['CONTENT_LENGTH'] ?? 0) > VSST_MAX_BODY) vsstDrop($dir, 'bad');
$ua = (string)($_SERVER['HTTP_USER_AGENT'] ?? '');
if ($ua === '' || strlen($ua) < 20 || strlen($ua) > 600
    || preg_match('~bot\b|bot/|crawl|spider|slurp|headless|phantom|python|curl/|wget|httpclient|http-client|java/|go-http|okhttp|scrapy|preview|monitor|uptime|check|fetch|archiver|validator~i', $ua)) vsstDrop($dir, 'bot');

// хеш устройства для лимита флуда — суточная соль (общая с cron), IPv6 — по сети /64
$receivedAt = time();
$ymd = str_replace('-', '', vsstMskDay($receivedAt));
$salt = @file_get_contents($dir . '/salt-' . $ymd);
if (!is_string($salt) || strlen($salt) !== 32) {
    $new = random_bytes(32); $fh = @fopen($dir . '/salt-' . $ymd, 'x');
    if ($fh) { fwrite($fh, $new); fclose($fh); @chmod($dir . '/salt-' . $ymd, 0600); $salt = $new; } else { $salt = (string)@file_get_contents($dir . '/salt-' . $ymd); }
    if (strlen($salt) !== 32) vsstEnd();
}
$bin = @inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '')) ?: "\0";       // АДАПТЕР: за прокси/CDN — доверенный заголовок по настройке хостинга
if (strlen($bin) === 16) $bin = substr($bin, 0, 8);
$iph = substr(hash_hmac('sha256', $bin . '|' . $ua, $salt), 0, 16);
if (vsstApcu()) {
    $n = apcu_inc('vsst:f:' . $iph . ':' . intdiv(time(), 60), 1, $ok, 120);
    if ($n === false) { apcu_add('vsst:f:' . $iph . ':' . intdiv(time(), 60), 1, 120); $n = 1; }
    if ($n > 90) vsstDrop($dir, 'flood');                     // грубая отсечка до разбора тела; точный лимит (stat_max_ev_min) — при сборке
}

$raw = (string)file_get_contents('php://input', false, null, 0, VSST_MAX_BODY + 1);
if (strlen($raw) > VSST_MAX_BODY) vsstDrop($dir, 'bad');
$j = json_decode($raw, true, 4);
if (!is_array($j) || !isset($j['tk'], $j['ev']) || !is_string($j['tk']) || !is_array($j['ev']) || count($j['ev']) < 1 || count($j['ev']) > VSST_MAX_EV) vsstDrop($dir, 'bad');
// метка страницы (HMAC) — выдана нашим шаблоном не раньше 12 часов назад
$k = vsstEnv('VS_STAT_KEY');
if (strlen($k) < 32 || !preg_match('/^(\d{10})\.([a-f0-9]{20})$/', $j['tk'], $m) || time() - (int)$m[1] > 43200 || (int)$m[1] - time() > 60
    || !hash_equals(substr(hash_hmac('sha256', 'st|' . $m[1], $k), 0, 20), $m[2])) vsstDrop($dir, 'bad');

// события: только белый список полей, типы и длины
$ev = [];
foreach ($j['ev'] as $e) {
    if (!is_array($e) || !isset($e['k'], $e['id']) || !is_string($e['id']) || !preg_match('/^[a-f0-9]{16}$/', $e['id'])) continue;
    if ($e['k'] === 'pv' && isset($e['p']) && is_string($e['p']) && preg_match('~^/[A-Za-z0-9/_\-.]{0,300}$~', $e['p'])) {
        $o = ['k' => 'pv', 'id' => $e['id'], 'p' => $e['p']];
        if (isset($e['g']) && is_string($e['g']) && preg_match('/^[a-z][a-z0-9_]{1,15}$/', $e['g'])) $o['g'] = $e['g'];
        if (!empty($e['n'])) $o['n'] = 1;
        if (!empty($e['r']) && !empty($j['c'])) $o['r'] = 1;
        foreach (['rf' => '/^[a-z0-9.\-]{1,120}$/', 'us' => '/^[A-Za-z0-9_.\-]{1,40}$/', 'um' => '/^[A-Za-z0-9_.\-]{1,40}$/'] as $f => $re)
            if (isset($e[$f]) && is_string($e[$f]) && preg_match($re, $e[$f])) $o[$f] = strtolower($e[$f]);
        $ev[] = $o;
    } elseif ($e['k'] === 'tm' && isset($e['d']) && is_int($e['d']) && $e['d'] > 0 && $e['d'] <= 400) {
        $o = ['k' => 'tm', 'id' => $e['id'], 'd' => $e['d']];
        if (isset($e['p']) && is_string($e['p']) && preg_match('~^/[A-Za-z0-9/_\-.]{0,300}$~', $e['p'])) $o['p'] = $e['p'];
        $ev[] = $o;
    }
}
if (!$ev) vsstDrop($dir, 'bad');
// посетитель — только при согласии на аналитику (c=1): хеш адреса + браузера с суточной солью; без согласия — пусто
$vh = !empty($j['c']) ? substr(hash_hmac('sha256', 'v|' . $bin . '|' . $ua . '|' . substr((string)($_SERVER['HTTP_ACCEPT_LANGUAGE'] ?? ''), 0, 40), $salt), 0, 16) : '';
$file = $dir . '/ev-' . gmdate('YmdHi') . '.log';
$cap = (int)(@file_get_contents($dir . '/cap.mb') ?: 20) * 1048576;          // предел буфера на минуту (cron пишет из настройки)
if (@filesize($file) > $cap) vsstDrop($dir, 'flood');
// cv=1 is produced here, never trusted from the incoming browser payload.
vsstAppend($dir, ['t' => $receivedAt, 'cv' => 1, 'vh' => $vh, 'ip' => $iph, 'ev' => $ev]);
vsstEnd();
