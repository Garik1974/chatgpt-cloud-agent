<?php
/**
 * ВикСейл — пакет 57. СОБСТВЕННЫЙ СЧЁТЧИК: сборка буфера (cron), суточные агрегаты, пользователи (рост/отток), подписки, отчёты для админки.
 * Схема: страница → vs-stat.min.js → POST /st (public/st.php, без БД — дописывает строку в файл-буфер ВНЕ корня сайта) →
 *        cron/growth-stat.php раз в 5 минут читает закрытые файлы буфера, фильтрует (боты, флуд, подделка времени) и пишет агрегаты пачкой.
 * Приватность (152-ФЗ, пакет 49): cookie не ставим вообще. Без согласия «Аналитические cookie» — только обезличенные счётчики (просмотры, время,
 * раздел, тип источника), без идентификатора. С согласием — суточный хеш посетителя (соль меняется раз в сутки и удаляется через 2 дня)
 * и метка «уже был в этом месяце» в браузере (без идентификатора). IP не хранится нигде (в буфере — только хеш с суточной солью).
 */
declare(strict_types=1);
require_once __DIR__ . '/Core.php';

const VSG_SECTIONS = ['home' => 'Главная', 'listing' => 'Объявления', 'catalog' => 'Каталог и поиск', 'games' => 'Игры', 'lk' => 'Кабинет',
    'blog' => 'Блог и журнал', 'business' => 'Магазины и «Бизнес»', 'help' => 'Помощь и правила', 'pay' => 'Касса', 'other' => 'Другое'];
const VSG_SRC_KINDS = ['direct' => 'Прямые заходы', 'search' => 'Поисковые системы', 'social' => 'Соцсети (наши каналы)', 'ref' => 'Другие сайты',
    'ads' => 'Реклама (метки utm)', 'email' => 'Рассылки', 'internal' => 'Внутренние переходы'];
const VSG_GAME_RE = '/^[a-z][a-z0-9_]{1,15}$/';
const VSG_STAT_COHORT = '_consented';
const VSG_STAT_COHORT_VERSION = 1;

function vsgStatMskDay(int $at): string {
    return (new DateTimeImmutable('@' . $at))->setTimezone(new DateTimeZone('Europe/Moscow'))->format('Y-m-d');
}

function vsgStatDir(): string
{
    $d = rtrim((string)(getenv('VS_STAT_DIR') ?: ($_SERVER['VS_STAT_DIR'] ?? '')), '/\\');
    if ($d === '') return '';
    $root = realpath((string)($_SERVER['DOCUMENT_ROOT'] ?? '')) ?: '';
    if ($root !== '' && str_starts_with((realpath($d) ?: $d) . '/', rtrim($root, '/') . '/')) return '';     // буфер внутри сайта — запрещено
    return $d;
}
/** Метка страницы (печатает шаблон сайта в <meta name="vs-st">): время + HMAC. Без неё приёмник сигнал не принимает (подделка «из ниоткуда»). */
function vsgStatToken(): string
{
    $k = (string)(getenv('VS_STAT_KEY') ?: ($_SERVER['VS_STAT_KEY'] ?? ''));
    if (strlen($k) < 32) return '';
    $t = (string)time();
    return $t . '.' . substr(hash_hmac('sha256', 'st|' . $t, $k), 0, 20);
}
function vsgStatTokenOk(string $tok): bool
{
    $k = (string)(getenv('VS_STAT_KEY') ?: ($_SERVER['VS_STAT_KEY'] ?? ''));
    if (strlen($k) < 32 || !preg_match('/^(\d{10})\.([a-f0-9]{20})$/', $tok, $m)) return false;
    $age = time() - (int)$m[1];
    return $age >= -60 && $age <= 43200 && hash_equals(substr(hash_hmac('sha256', 'st|' . $m[1], $k), 0, 20), $m[2]);
}
function vsgIsBotUa(string $ua): bool
{
    if ($ua === '' || strlen($ua) < 20 || strlen($ua) > 600) return true;
    return (bool)preg_match('~bot\b|bot/|crawl|spider|slurp|headless|phantom|python|curl/|wget|httpclient|http-client|java/|go-http|okhttp|scrapy|preview|monitor|uptime|check|fetch|archiver|validator~i', $ua);
}
/** Раздел по адресу (настраивается в одном месте). */
function vsgSection(string $path): string
{
    static $map = [['~^/$~', 'home'], ['~^/(ad|item|obyavlenie)/~', 'listing'], ['~^/(search|catalog|c|cat|auto|realty|rubric)/~', 'catalog'], ['~^/games/~', 'games'],
        ['~^/(account|lk|cabinet)/~', 'lk'], ['~^/(blog|journal)/~', 'blog'], ['~^/(shop|shops|business|store)/~', 'business'], ['~^/(pages|help|about|rules)/~', 'help'],
        ['~^/(cashdesk|pay|account/pay)/~', 'pay']];                                                           // АДАПТЕР: ЧПУ сайта (этап 0)
    foreach ($map as [$re, $s]) if (preg_match($re, $path)) return $s;
    return 'other';
}
/** Адрес для таблицы «Популярные страницы»: номера → «*», без параметров; длина ≤ 160. */
function vsgPathNorm(string $p): string
{
    $p = strtolower($p);
    if (!preg_match('~^/[a-z0-9/_\-.]{0,300}$~', $p)) return '/?';
    $p = preg_replace('~/\d+(?=/|$)~', '/*', $p) ?? $p;
    $p = preg_replace('~-\d{3,}(?=/|$)~', '-*', $p) ?? $p;
    return mb_substr($p, 0, 160);
}
/** Источник визита (первый просмотр в сессии): utm → реклама/рассылка/соцсети; иначе по хосту ссылки. */
function vsgSource(string $refHost, string $utmSrc, string $utmMed): array
{
    $site = (string)parse_url(VSG_SITE, PHP_URL_HOST);
    $med = strtolower($utmMed); $src = strtolower($utmSrc);
    if ($med !== '') {
        if (in_array($med, ['email', 'mail', 'newsletter'], true)) return ['email', $src];
        if (in_array($med, ['social', 'smm', 'post'], true)) return ['social', $src];
        if (in_array($med, ['cpc', 'cpm', 'ads', 'banner', 'display', 'paid'], true)) return ['ads', $src];
    }
    $h = strtolower($refHost);
    if ($h === '') return ['direct', ''];
    if ($h === $site || str_ends_with($h, '.' . $site)) return ['internal', ''];
    foreach ((array)vsgDef('search_hosts', ['yandex.', 'ya.ru']) as $s) if (str_contains($h, (string)$s)) return ['search', mb_substr($h, 0, 64)];
    foreach ((array)vsgDef('social_hosts', ['t.me', 'telegram.', 'vk.com', 'vk.ru', 'm.vk.com']) as $s) if ($h === $s || str_ends_with($h, '.' . $s) || str_starts_with($h, (string)$s)) return ['social', mb_substr($h, 0, 64)];
    return ['ref', mb_substr($h, 0, 64)];
}

/* ===================== СБОРКА БУФЕРА (cron) ===================== */
/**
 * Строка буфера (одна на запрос приёмника): {"t":unix,"vh":"16hex"|"","ip":"16hex","ev":[...]}
 *   ip — хеш адреса с суточной солью (только для лимита флуда при сборке; в БД не пишется).
 *   события: pv {p,s?,g?,id,r?,rf?,us?,um?,n?}; tm {id,d} — секунды видимости с прошлой отправки (≤ hb+30).
 */
/** Coordinate rotation with the receiver's short shared append lock. */
function vsgStatSpoolClaim(string $dir, string $file): ?string {
    if (str_ends_with($file, '.work')) return $file;
    $lock = @fopen($dir . '/vsg-stat-spool.lock', 'c');
    if (!$lock) throw new RuntimeException('STAT_SPOOL_LOCK');
    try {
        if (!flock($lock, LOCK_EX | LOCK_NB)) return null;
        $work = $file . '.work';
        // A delayed request may have created a new log after an earlier rotation.
        // Never overwrite the earlier uncommitted work file.
        if (file_exists($work) || !@rename($file, $work)) return null;
        return $work;
    } finally { flock($lock, LOCK_UN); fclose($lock); }
}
function vsgStatSpoolKey(string $work, string $digest): string {
    return 'stat_spool.' . substr(hash('sha256', basename($work) . "\0" . $digest), 0, 48);
}
/** Markers contain only file identity, never events, visitor hashes or IP data. */
function vsgStatSpoolMarkerCleanup(string $dir): void {
    foreach (vsgRows('SELECT k,v FROM vsg_settings WHERE LEFT(k,11) = ? AND updated_at < UTC_TIMESTAMP() - INTERVAL 7 DAY ORDER BY updated_at LIMIT 2000', ['stat_spool.']) as $row) {
        if (!preg_match('/^stat_spool\.[a-f0-9]{48}$/D', (string)$row['k'])) continue;
        $meta = json_decode((string)$row['v'], true);
        $name = is_array($meta) ? (string)($meta['file'] ?? '') : '';
        if (!preg_match('/^ev-[0-9]{12}\.log\.work$/D', $name)) continue;
        if (!file_exists($dir . '/' . $name) && !file_exists($dir . '/' . substr($name, 0, -5)))
            vsgExec('DELETE FROM vsg_settings WHERE k = ? AND v = ?', [$row['k'], $row['v']]);
    }
}

function vsgStatAggregate(int $maxFiles = 30): array
{
    $dir = vsgStatDir(); if ($dir === '') return ['files' => 0, 'msg' => 'VS_STAT_DIR не задан или внутри сайта'];
    $aggregateLock = @fopen($dir . '/vsg-stat-aggregate.lock', 'c');
    if (!$aggregateLock) throw new RuntimeException('STAT_AGGREGATE_LOCK');
    if (!flock($aggregateLock, LOCK_EX | LOCK_NB)) { fclose($aggregateLock); return ['files' => 0, 'busy' => true]; }
    $handles = []; $pending = []; $retire = []; $replayed = 0;
    try {
    $t0 = microtime(true);
    $cur = 'ev-' . gmdate('YmdHi') . '.log';
    $minutes = [];
    foreach (array_merge((array)glob($dir . '/ev-*.log'), (array)glob($dir . '/ev-*.log.work')) as $file) {
        $name = basename($file);
        if (!preg_match('/^ev-[0-9]{12}\.log(?:\.work)?$/D', $name)) continue;
        $base = str_ends_with($name, '.work') ? substr($name, 0, -5) : $name;
        if ($base !== $cur) $minutes[$base] = $file; // pending work takes precedence over a same-minute new log
    }
    ksort($minutes, SORT_STRING);
    $files = array_slice(array_values($minutes), 0, max(0, $maxFiles));
    $maxMin = (int)vsgSet('stat_max_ev_min', 60); $hb = max(60, min(300, (int)vsgSet('stat_hb_sec', 120))); $maxView = (int)vsgSet('stat_max_view_sec', 14400);
    $today = vsgTodayMsk();
    $timeOn = vsgOn('stat_time'); // one configuration snapshot for numerator and denominator
    $H = []; $D = []; $V = []; $G = []; $S = []; $P = []; $PV = []; $TM = []; $flood = [];
    foreach ($files as $f) {
        $work = vsgStatSpoolClaim($dir, $f); if ($work === null) continue;
        $fh = @fopen($work, 'r'); if (!$fh) throw new RuntimeException('STAT_SPOOL_READ');
        $handles[] = $fh;
        if (!flock($fh, LOCK_EX)) throw new RuntimeException('STAT_SPOOL_READ_LOCK');
        $hash = hash_init('sha256');
        if (hash_update_stream($hash, $fh) === false || !feof($fh)) throw new RuntimeException('STAT_SPOOL_HASH');
        $digest = hash_final($hash); if (!rewind($fh)) throw new RuntimeException('STAT_SPOOL_REWIND');
        $key = vsgStatSpoolKey($work, $digest);
        $prior = vsgVal('SELECT v FROM vsg_settings WHERE k = ?', [$key]);
        $retire[] = $work;
        if ($prior !== false) {
            $meta = json_decode((string)$prior, true);
            if (!is_array($meta) || ($meta['file'] ?? '') !== basename($work) || ($meta['sha256'] ?? '') !== $digest)
                throw new RuntimeException('STAT_SPOOL_MARKER_CONFLICT');
            $replayed++; continue;
        }
        $pending[$key] = json_encode(['file' => basename($work), 'sha256' => $digest], JSON_THROW_ON_ERROR);
        while (($line = fgets($fh, 8192)) !== false) {
            $j = json_decode($line, true);
            if (is_array($j) && isset($j['t'], $j['drop']) && is_array($j['drop'])) {          // счётчики отброшенного приёмником (боты, флуд) — раз в 10 с
                $dd = vsgStatMskDay((int)$j['t']);
                foreach (['bot' => 'drop_bot', 'flood' => 'drop_flood', 'bad' => 'drop_bad'] as $k => $col) $H[$dd][$col] = ($H[$dd][$col] ?? 0) + max(0, min(10 ** 7, (int)($j['drop'][$k] ?? 0)));
                continue;
            }
            if (!is_array($j) || !isset($j['t'], $j['ev']) || !is_array($j['ev'])) { $H[$today]['drop_bad'] = ($H[$today]['drop_bad'] ?? 0) + 1; continue; }
            $ts = (int)$j['t']; $day = vsgStatMskDay($ts);
            $H[$day]['received'] = ($H[$day]['received'] ?? 0) + count($j['ev']);
            $ipk = (string)($j['ip'] ?? '') . '|' . intdiv($ts, 60);
            $flood[$ipk] = ($flood[$ipk] ?? 0) + count($j['ev']);
            if ($flood[$ipk] > $maxMin) { $H[$day]['drop_flood'] = ($H[$day]['drop_flood'] ?? 0) + count($j['ev']); continue; }
            $vh = preg_match('/^[a-f0-9]{16}$/', (string)($j['vh'] ?? '')) ? hex2bin($j['vh']) : null;
            // Old spool records keep their historical _all meaning; they are not a consent cohort.
            $cohort = $timeOn && ($j['cv'] ?? null) === VSG_STAT_COHORT_VERSION;
            foreach ($j['ev'] as $e) {
                if (!is_array($e) || !isset($e['k'], $e['id']) || !preg_match('/^[a-f0-9]{16}$/', (string)$e['id'])) { $H[$day]['drop_bad'] = ($H[$day]['drop_bad'] ?? 0) + 1; continue; }
                if ($e['k'] === 'pv') {
                    $path = (string)($e['p'] ?? '');
                    if (!preg_match('~^/[A-Za-z0-9/_\-.]{0,300}$~', $path)) { $H[$day]['drop_bad'] = ($H[$day]['drop_bad'] ?? 0) + 1; continue; }
                    $sec = vsgSection(strtolower($path));
                    $game = isset($e['g']) && is_string($e['g']) && preg_match(VSG_GAME_RE, $e['g']) ? $e['g'] : null;
                    $PV[$e['id']] = [$day, $sec, $game, $ts];
                    foreach (['_all', $sec] as $s) { $D[$day][$s]['pv'] = ($D[$day][$s]['pv'] ?? 0) + 1; if ($vh) $V[$day . '|' . $s . '|' . $vh] = [$day, $s, $vh]; }
                    if ($cohort) {
                        $D[$day][VSG_STAT_COHORT] ??= []; // a zero row records new-format coverage, not a zero average
                        if ($vh !== null) {
                            $D[$day][VSG_STAT_COHORT]['pv'] = ($D[$day][VSG_STAT_COHORT]['pv'] ?? 0) + 1;
                            $V[$day . '|' . VSG_STAT_COHORT . '|' . $vh] = [$day, VSG_STAT_COHORT, $vh];
                        }
                    }
                    if ($vh && !empty($e['r'])) $V[$day . '|_ret|' . $vh] = [$day, '_ret', $vh];      // «уже был в этом месяце» — уникальные через раздел _ret
                    if ($game) { $G[$day][$game]['sessions'] = ($G[$day][$game]['sessions'] ?? 0) + 1; if ($vh) $V[$day . '|g:' . $game . '|' . $vh] = [$day, 'g:' . $game, $vh]; }
                    $np = vsgPathNorm($path); $P[$day][$np]['pv'] = ($P[$day][$np]['pv'] ?? 0) + 1;
                    if (!empty($e['n'])) {                         // первый просмотр в сессии вкладки — это визит
                        [$kind, $host] = vsgSource(substr((string)($e['rf'] ?? ''), 0, 120), substr((string)($e['us'] ?? ''), 0, 40), substr((string)($e['um'] ?? ''), 0, 40));
                        if ($kind !== 'internal') $S[$day][$kind][$host] = ($S[$day][$kind][$host] ?? 0) + 1;
                    }
                    $H[$day]['accepted'] = ($H[$day]['accepted'] ?? 0) + 1;
                } elseif ($e['k'] === 'tm' && $timeOn) {
                    $d = (int)($e['d'] ?? 0);
                    if ($d <= 0) continue;
                    if ($d > $hb + 30) { $H[$day]['drop_time'] = ($H[$day]['drop_time'] ?? 0) + 1; $d = $hb + 30; }
                    $TM[] = [$e['id'], $d, $ts, $day, (string)($e['p'] ?? ''), $cohort, $vh];
                    $H[$day]['accepted'] = ($H[$day]['accepted'] ?? 0) + 1;
                } else { $H[$day]['drop_bad'] = ($H[$day]['drop_bad'] ?? 0) + 1; }
            }
        }
        if (!feof($fh)) throw new RuntimeException('STAT_SPOOL_READ');
    }
    if ($pending) {
    $pdo = vsgDb();
    if ($pdo->inTransaction() || (int)$pdo->getAttribute(PDO::ATTR_ERRMODE) !== PDO::ERRMODE_EXCEPTION)
        throw new RuntimeException('STAT_TRANSACTION_STATE');
    if (!$pdo->beginTransaction()) throw new RuntimeException('STAT_TRANSACTION_BEGIN');
    try {
        foreach ($PV as $id => [$day, $sec, $game, $ts]) vsgExec('INSERT IGNORE INTO vsg_stat_pv (pvid, day, section, game, t0) VALUES (?, ?, ?, ?, ?)', [hex2bin((string)$id), $day, $sec, $game, $ts]);
        // время: только для известного просмотра; суммарно не больше «сейчас − начало просмотра + 30 с» и не больше 4 часов
        foreach ($TM as [$id, $d, $ts, $dayEv, $p, $cohort, $vh]) {
            $pv = vsgRow('SELECT day, section, game, t0, sec_used FROM vsg_stat_pv WHERE pvid = ? FOR UPDATE', [hex2bin($id)]);
            if (!$pv) { $H[$dayEv]['drop_time'] = ($H[$dayEv]['drop_time'] ?? 0) + 1; continue; }
            $allow = min($maxView, max(0, $ts - (int)$pv['t0'] + 30)) - (int)$pv['sec_used'];
            $use = max(0, min($d, $allow));
            if ($use < $d) $H[$dayEv]['drop_time'] = ($H[$dayEv]['drop_time'] ?? 0) + 1;
            if ($use === 0) continue;
            vsgExec('UPDATE vsg_stat_pv SET sec_used = sec_used + ? WHERE pvid = ?', [$use, hex2bin($id)]);
            $day = $pv['day'];
            foreach (['_all', $pv['section']] as $s) $D[$day][$s]['sec'] = ($D[$day][$s]['sec'] ?? 0) + $use;
            // The cohort follows receipt day and the consent of this request, never the old pageview.
            // This keeps a post-midnight heartbeat and its daily visitor hash in the same day.
            if ($cohort) {
                $D[$dayEv][VSG_STAT_COHORT] ??= [];
                if ($vh !== null) {
                    $D[$dayEv][VSG_STAT_COHORT]['sec'] = ($D[$dayEv][VSG_STAT_COHORT]['sec'] ?? 0) + $use;
                    $V[$dayEv . '|' . VSG_STAT_COHORT . '|' . $vh] = [$dayEv, VSG_STAT_COHORT, $vh];
                }
            }
            if ($pv['game']) $G[$day][$pv['game']]['sec'] = ($G[$day][$pv['game']]['sec'] ?? 0) + $use;
            $np = vsgPathNorm($p); if ($np !== '/?') $P[$day][$np]['sec'] = ($P[$day][$np]['sec'] ?? 0) + $use;
        }
        foreach (array_chunk(array_values($V), 500) as $chunk) {
            $sql = 'INSERT IGNORE INTO vsg_stat_vis (day, section, vh) VALUES ' . implode(',', array_fill(0, count($chunk), '(?,?,?)'));
            vsgExec($sql, array_merge(...array_map(static fn($v) => [$v[0], $v[1], $v[2]], $chunk)));
        }
        foreach ($D as $day => $secs) foreach ($secs as $s => $v) {
            if ($s === '_ret') continue;
            vsgExec('INSERT INTO vsg_stat_day (day, section, pv, sec) VALUES (?, ?, ?, ?) ON DUPLICATE KEY UPDATE pv = pv + VALUES(pv), sec = sec + VALUES(sec)', [$day, $s, (int)($v['pv'] ?? 0), (int)($v['sec'] ?? 0)]);
        }
        foreach ($G as $day => $gs) foreach ($gs as $g => $v)
            vsgExec('INSERT INTO vsg_stat_game (day, game, sessions, sec) VALUES (?, ?, ?, ?) ON DUPLICATE KEY UPDATE sessions = sessions + VALUES(sessions), sec = sec + VALUES(sec)', [$day, $g, (int)($v['sessions'] ?? 0), (int)($v['sec'] ?? 0)]);
        foreach ($S as $day => $ks) foreach ($ks as $k => $hs) foreach ($hs as $h => $n)
            vsgExec('INSERT INTO vsg_stat_src (day, kind, host, visits) VALUES (?, ?, ?, ?) ON DUPLICATE KEY UPDATE visits = visits + VALUES(visits)', [$day, $k, $h, $n]);
        foreach ($P as $day => $ps) foreach ($ps as $p => $v)
            vsgExec('INSERT INTO vsg_stat_pages (day, path, pv, sec) VALUES (?, ?, ?, ?) ON DUPLICATE KEY UPDATE pv = pv + VALUES(pv), sec = sec + VALUES(sec)', [$day, $p, (int)($v['pv'] ?? 0), (int)($v['sec'] ?? 0)]);
        // уникальные: пересчёт из суточных множеств для затронутых дней (быстро: индекс по day+section)
        foreach (array_keys($D + $G) as $day) {
            foreach (vsgRows('SELECT section, COUNT(*) n FROM vsg_stat_vis WHERE day = ? GROUP BY section', [$day]) as $r) {
                if (str_starts_with($r['section'], 'g:')) vsgExec('UPDATE vsg_stat_game SET players = ? WHERE day = ? AND game = ?', [(int)$r['n'], $day, substr($r['section'], 2)]);
                elseif ($r['section'] === '_ret') vsgExec('UPDATE vsg_stat_day SET ret = ? WHERE day = ? AND section = \'_all\'', [(int)$r['n'], $day]);
                else vsgExec('UPDATE vsg_stat_day SET visitors = ? WHERE day = ? AND section = ?', [(int)$r['n'], $day, $r['section']]);
            }
        }
        $ms = (int)round((microtime(true) - $t0) * 1000);
        foreach ($H as $day => $h) if (is_array($h)) vsgExec('INSERT INTO vsg_stat_health (day, received, accepted, drop_bot, drop_flood, drop_bad, drop_time, batches, max_batch_ms) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            ON DUPLICATE KEY UPDATE received = received + VALUES(received), accepted = accepted + VALUES(accepted), drop_bot = drop_bot + VALUES(drop_bot), drop_flood = drop_flood + VALUES(drop_flood),
            drop_bad = drop_bad + VALUES(drop_bad), drop_time = drop_time + VALUES(drop_time), batches = batches + 1, max_batch_ms = GREATEST(max_batch_ms, VALUES(max_batch_ms))',
            [$day, (int)($h['received'] ?? 0), (int)($h['accepted'] ?? 0), (int)($h['drop_bot'] ?? 0), (int)($h['drop_flood'] ?? 0), (int)($h['drop_bad'] ?? 0), (int)($h['drop_time'] ?? 0), $ms]);
        foreach ($pending as $key => $marker) {
            if (vsgExec('INSERT INTO vsg_settings (k,v,updated_by,updated_at) VALUES (?,?,NULL,UTC_TIMESTAMP())', [$key, $marker]) !== 1)
                throw new RuntimeException('STAT_SPOOL_MARKER_WRITE');
        }
        if (!$pdo->commit()) throw new RuntimeException('STAT_TRANSACTION_COMMIT');
    } catch (Throwable $e) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $e; }
    }
    // A replay sees the committed marker and only retries retiring the file.
    foreach ($retire as $work) if (!@unlink($work)) throw new RuntimeException('STAT_SPOOL_RETIRE');
    return ['files' => count($retire), 'pv' => count($PV), 'tm' => count($TM), 'replayed' => $replayed, 'ms' => (int)round((microtime(true) - $t0) * 1000)];
    } finally {
        foreach ($handles as $fh) { flock($fh, LOCK_UN); fclose($fh); }
        flock($aggregateLock, LOCK_UN); fclose($aggregateLock);
    }
}
/** Суточная уборка: соли старше 2 суток, множества уникальных и просмотры старше 2 суток, агрегаты старше срока, обработанные маркеры без файлов. */
function vsgStatCleanup(): void
{
    $dir = vsgStatDir();
    if ($dir !== '') {
        $keep = [str_replace('-', '', vsgStatMskDay(time())), str_replace('-', '', vsgStatMskDay(time() - 86400))];
        foreach ((array)glob($dir . '/salt-*') as $f) if (!in_array(substr(basename($f), 5), $keep, true)) @unlink($f);
        // Pending work is retried by the aggregator, never discarded by its age.
        vsgStatSpoolMarkerCleanup($dir);
    }
    vsgExec('DELETE FROM vsg_stat_vis WHERE day < CURDATE() - INTERVAL 2 DAY');
    vsgExec('DELETE FROM vsg_stat_pv WHERE day < CURDATE() - INTERVAL 1 DAY');
    $keepDays = max(90, (int)vsgSet('stat_keep_days', 730));
    foreach (['vsg_stat_day', 'vsg_stat_game', 'vsg_stat_src', 'vsg_stat_users', 'vsg_stat_subs', 'vsg_stat_health', 'vsg_metrika_src', 'vsg_metrika_goals', 'vsg_direct_daily'] as $t)
        vsgExec("DELETE FROM $t WHERE day < CURDATE() - INTERVAL ? DAY", [$keepDays]);
    vsgExec('DELETE FROM vsg_stat_pages WHERE day < CURDATE() - INTERVAL 120 DAY');
    vsgExec('DELETE FROM vsg_log WHERE created_at < UTC_TIMESTAMP() - INTERVAL 180 DAY');
    vsgExec("DELETE FROM vsg_social_queue WHERE status IN ('skipped','removed','failed') AND created_at < UTC_TIMESTAMP() - INTERVAL 180 DAY");
}

/* ===================== ПОЛЬЗОВАТЕЛИ: рост и отток (раз в сутки) ===================== */
/**
 * АДАПТЕР — SQL сайта (этап 0 сверяет имена). Каждый запрос получает [начало суток UTC, конец суток UTC] и возвращает одно число.
 * Если таблицы/поля нет — запрос пропускается (в отчёте — «нет данных»), остальное считается.
 */
const VSG_USER_SQL = [
    'all' => [
        'total'   => 'SELECT COUNT(*) FROM users WHERE deleted_at IS NULL AND created_at < ?',
        'new_cnt' => 'SELECT COUNT(*) FROM users WHERE created_at >= ? AND created_at < ?',
        'gone'    => 'SELECT COUNT(*) FROM users WHERE deleted_at >= ? AND deleted_at < ?',
        'active'  => 'SELECT COUNT(*) FROM users WHERE deleted_at IS NULL AND last_seen_at >= ? AND last_seen_at < ?',
        'sleep30' => 'SELECT COUNT(*) FROM users WHERE deleted_at IS NULL AND last_seen_at < ? - INTERVAL 30 DAY',
    ],
    'vip' => [                                                              // VIP — подписки ТЗ v7 (имя таблицы — этап 0)
        'total'   => "SELECT COUNT(DISTINCT user_id) FROM vs_vip_subscriptions WHERE starts_at < ? AND ends_at >= ?",
        'new_cnt' => "SELECT COUNT(*) FROM vs_vip_subscriptions WHERE starts_at >= ? AND starts_at < ? AND is_renewal = 0",
        'gone'    => "SELECT COUNT(*) FROM vs_vip_subscriptions s WHERE s.ends_at >= ? AND s.ends_at < ? AND NOT EXISTS (SELECT 1 FROM vs_vip_subscriptions n WHERE n.user_id = s.user_id AND n.starts_at >= s.ends_at - INTERVAL 1 DAY AND n.id <> s.id)",
    ],
    'business' => [                                                         // «Бизнес» — пакеты 47/52
        'total'   => "SELECT COUNT(*) FROM users WHERE deleted_at IS NULL AND account_type = 'business' AND created_at < ?",
        'new_cnt' => "SELECT COUNT(*) FROM users WHERE account_type = 'business' AND business_since >= ? AND business_since < ?",
        'gone'    => "SELECT COUNT(*) FROM users WHERE account_type = 'business' AND deleted_at >= ? AND deleted_at < ?",
        'active'  => "SELECT COUNT(*) FROM users WHERE deleted_at IS NULL AND account_type = 'business' AND last_seen_at >= ? AND last_seen_at < ?",
    ],
];
const VSG_SUBS_SQL = [                                                      // подписки/отписки за сутки: [плюс, минус]
    'sellers'      => ['SELECT COUNT(*) FROM vs_follows WHERE created_at >= ? AND created_at < ?', 'SELECT COUNT(*) FROM vs_follows_log WHERE action = \'unfollow\' AND created_at >= ? AND created_at < ?'],
    'mailing'      => ["SELECT COUNT(*) FROM vs_consents WHERE type = 'marketing' AND action = 'given' AND created_at >= ? AND created_at < ?", "SELECT COUNT(*) FROM vs_consents WHERE type = 'marketing' AND action = 'withdrawn' AND created_at >= ? AND created_at < ?"],
    'saved_search' => ["SELECT COUNT(*) FROM vs_consents WHERE type = 'saved_search' AND action = 'given' AND created_at >= ? AND created_at < ?", "SELECT COUNT(*) FROM vs_consents WHERE type = 'saved_search' AND action = 'withdrawn' AND created_at >= ? AND created_at < ?"],
];
function vsgStatUsersDay(string $day): array
{
    $from = (new DateTimeImmutable($day . ' 00:00', new DateTimeZone('Europe/Moscow')))->setTimezone(new DateTimeZone('UTC'));
    $a = $from->format('Y-m-d H:i:s'); $b = $from->modify('+1 day')->format('Y-m-d H:i:s');
    $miss = [];
    $one = static function (string $sql) use ($a, $b, &$miss) {
        $n = substr_count($sql, '?');
        try { return (int)vsgVal($sql, $n === 1 ? [$b] : ($n === 2 && str_contains($sql, 'starts_at < ? AND ends_at >= ?') ? [$b, $a] : [$a, $b])); }
        catch (Throwable $e) { $miss[] = substr(md5($sql), 0, 6); return null; }
    };
    $vals = [];
    foreach (VSG_USER_SQL as $seg => $qs) {
        $row = ['total' => 0, 'new_cnt' => 0, 'gone' => 0, 'active' => 0, 'sleep30' => 0];
        foreach ($qs as $k => $sql) { $v = $one($sql); if ($v !== null) $row[$k] = $v; }
        $vals[$seg] = $row;
    }
    $vals['regular'] = [];
    foreach (['total', 'new_cnt', 'gone', 'active', 'sleep30'] as $k) $vals['regular'][$k] = max(0, $vals['all'][$k] - $vals['vip'][$k] - $vals['business'][$k]);
    foreach ($vals as $seg => $r) vsgExec('INSERT INTO vsg_stat_users (day, seg, total, new_cnt, gone, active, sleep30) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE total = VALUES(total), new_cnt = VALUES(new_cnt), gone = VALUES(gone), active = VALUES(active), sleep30 = VALUES(sleep30)',
        [$day, $seg, $r['total'], $r['new_cnt'], $r['gone'], $r['active'], $r['sleep30']]);
    foreach (VSG_SUBS_SQL as $kind => [$plusSql, $minusSql]) {
        $p = $one($plusSql); $m = $one($minusSql);
        if ($p === null && $m === null) continue;
        vsgExec('INSERT INTO vsg_stat_subs (day, kind, plus, minus) VALUES (?, ?, ?, ?) ON DUPLICATE KEY UPDATE plus = VALUES(plus), minus = VALUES(minus)', [$day, $kind, (int)$p, (int)$m]);
    }
    // VIP и «Бизнес» как подписки — те же числа, что в «Пользователях» (одна правда)
    foreach (['vip', 'business'] as $k) vsgExec('INSERT INTO vsg_stat_subs (day, kind, plus, minus) VALUES (?, ?, ?, ?) ON DUPLICATE KEY UPDATE plus = VALUES(plus), minus = VALUES(minus)', [$day, $k, $vals[$k]['new_cnt'], $vals[$k]['gone']]);
    if ($miss) vsgLog('stat', 'users_sql_missing', $day, ['q' => $miss], false);
    return ['day' => $day, 'missing' => count($miss)];
}

/* ===================== ОТЧЁТЫ для админки ===================== */
function vsgPeriod(string $p, string $from = '', string $to = ''): array
{
    $today = vsgNowMsk();
    if ($p === 'custom' && preg_match('/^\d{4}-\d{2}-\d{2}$/', $from) && preg_match('/^\d{4}-\d{2}-\d{2}$/', $to) && $from <= $to) {
        $d1 = new DateTimeImmutable($from); $d2 = new DateTimeImmutable($to);
        if ($d2->diff($d1)->days > 731) throw new VslFail(422, 'PERIOD_LONG', [], 'Не больше 2 лет');
    } else {
        $n = ['7' => 7, '30' => 30, '90' => 90, '365' => 365][$p] ?? 30;
        $d2 = $today->modify('-0 day'); $d1 = $today->modify('-' . ($n - 1) . ' day');
    }
    $len = $d2->diff($d1)->days + 1;
    return ['from' => $d1->format('Y-m-d'), 'to' => $d2->format('Y-m-d'), 'pfrom' => $d1->modify('-' . $len . ' day')->format('Y-m-d'), 'pto' => $d1->modify('-1 day')->format('Y-m-d'), 'days' => $len];
}
/** A separate, versioned population: do not divide historical _all seconds by consenting visitors. */
function vsgStatCohortReport(string $from, string $to): array {
    $row = vsgRow('SELECT COALESCE(SUM(sec),0) sec, COALESCE(SUM(visitors),0) vis, COUNT(*) covered_days, MIN(day) first_day, MAX(day) last_day FROM vsg_stat_day WHERE section = ? AND day BETWEEN ? AND ?', [VSG_STAT_COHORT, $from, $to]) ?? [];
    $seconds = (int)($row['sec'] ?? 0); $visitors = (int)($row['vis'] ?? 0);
    $ok = $seconds >= 0 && $visitors > 0;
    return ['version' => VSG_STAT_COHORT_VERSION, 'section' => VSG_STAT_COHORT,
        'sec' => $seconds, 'vis' => $visitors, 'avg_sec' => $ok ? (int)round($seconds / $visitors) : null,
        'status' => $ok ? 'ok' : 'unavailable',
        'note' => $ok ? 'По запросам с согласием на аналитику; посетители считаются отдельно за каждые московские сутки'
                      : 'Нет согласованной выборки посетителей с согласием на аналитику',
        'covered_days' => (int)($row['covered_days'] ?? 0), 'first_day' => $row['first_day'] ?? null, 'last_day' => $row['last_day'] ?? null];
}

function vsgStatReport(string $tab, array $per): array
{
    $f = $per['from']; $t = $per['to'];
    $sum = static fn(string $sql, array $a) => vsgRow($sql, $a) ?: [];
    switch ($tab) {
    case 'traffic':
        $cur = $sum("SELECT COALESCE(SUM(pv),0) pv, COALESCE(SUM(visitors),0) vis, COALESCE(SUM(ret),0) ret, COALESCE(SUM(sec),0) sec FROM vsg_stat_day WHERE section = '_all' AND day BETWEEN ? AND ?", [$f, $t]);
        $prev = $sum("SELECT COALESCE(SUM(pv),0) pv, COALESCE(SUM(visitors),0) vis, COALESCE(SUM(sec),0) sec FROM vsg_stat_day WHERE section = '_all' AND day BETWEEN ? AND ?", [$per['pfrom'], $per['pto']]);
        return ['cur' => $cur, 'prev' => $prev, 'cohort' => vsgStatCohortReport($f, $t), 'cohort_prev' => vsgStatCohortReport($per['pfrom'], $per['pto']),
            'daily' => vsgRows("SELECT day, pv, visitors, sec FROM vsg_stat_day WHERE section = '_all' AND day BETWEEN ? AND ? ORDER BY day", [$f, $t]),
            'sections' => vsgRows("SELECT section, SUM(pv) pv, SUM(visitors) vis, SUM(sec) sec FROM vsg_stat_day WHERE section NOT IN ('_all', '_consented') AND day BETWEEN ? AND ? GROUP BY section ORDER BY pv DESC", [$f, $t]),
            'pages' => vsgRows('SELECT path, SUM(pv) pv, SUM(sec) sec FROM vsg_stat_pages WHERE day BETWEEN ? AND ? GROUP BY path ORDER BY pv DESC LIMIT 15', [$f, $t]),
            'health' => $sum('SELECT COALESCE(SUM(received),0) received, COALESCE(SUM(accepted),0) accepted, COALESCE(SUM(drop_bot),0) drop_bot, COALESCE(SUM(drop_flood),0) drop_flood, COALESCE(SUM(drop_bad),0) drop_bad, COALESCE(SUM(drop_time),0) drop_time, COALESCE(MAX(max_batch_ms),0) max_ms FROM vsg_stat_health WHERE day BETWEEN ? AND ?', [$f, $t])];
    case 'users':
        $last = vsgVal('SELECT MAX(day) FROM vsg_stat_users WHERE day <= ?', [$t]);
        return ['last_day' => $last,
            'now' => $last ? vsgRows('SELECT seg, total, active, sleep30 FROM vsg_stat_users WHERE day = ?', [$last]) : [],
            'period' => vsgRows('SELECT seg, SUM(new_cnt) new_cnt, SUM(gone) gone FROM vsg_stat_users WHERE day BETWEEN ? AND ? GROUP BY seg', [$f, $t]),
            'prev' => vsgRows('SELECT seg, SUM(new_cnt) new_cnt, SUM(gone) gone FROM vsg_stat_users WHERE day BETWEEN ? AND ? GROUP BY seg', [$per['pfrom'], $per['pto']]),
            'daily' => vsgRows("SELECT day, seg, total, new_cnt, gone FROM vsg_stat_users WHERE day BETWEEN ? AND ? AND seg IN ('regular','vip','business') ORDER BY day", [$f, $t]),
            'subs' => vsgRows('SELECT kind, SUM(plus) plus, SUM(minus) minus FROM vsg_stat_subs WHERE day BETWEEN ? AND ? GROUP BY kind', [$f, $t])];
    case 'time':
        return ['cohort' => vsgStatCohortReport($f, $t), 'total' => $sum("SELECT COALESCE(SUM(sec),0) sec, COALESCE(SUM(pv),0) pv, COALESCE(SUM(visitors),0) vis FROM vsg_stat_day WHERE section = '_all' AND day BETWEEN ? AND ?", [$f, $t]),
            'sections' => vsgRows("SELECT section, SUM(sec) sec, SUM(pv) pv FROM vsg_stat_day WHERE section NOT IN ('_all', '_consented') AND day BETWEEN ? AND ? GROUP BY section ORDER BY sec DESC", [$f, $t]),
            'daily' => vsgRows("SELECT day, sec FROM vsg_stat_day WHERE section = '_all' AND day BETWEEN ? AND ? ORDER BY day", [$f, $t])];
    case 'games':
        return ['games' => vsgRows('SELECT game, SUM(sec) sec, SUM(sessions) sessions, SUM(players) players FROM vsg_stat_game WHERE day BETWEEN ? AND ? GROUP BY game ORDER BY sec DESC', [$f, $t]),
            'daily' => vsgRows('SELECT day, game, sec FROM vsg_stat_game WHERE day BETWEEN ? AND ? ORDER BY day', [$f, $t])];
    case 'sources':
        return ['metrika' => vsgRows('SELECT source, SUM(visits) visits, SUM(users) users, SUM(pageviews) pageviews, ROUND(AVG(bounce_pct),1) bounce, ROUND(AVG(avg_sec)) avg_sec FROM vsg_metrika_src WHERE day BETWEEN ? AND ? GROUP BY source ORDER BY visits DESC', [$f, $t]),
            'goals' => vsgRows('SELECT goal_id, MAX(goal_name) name, SUM(reaches) reaches FROM vsg_metrika_goals WHERE day BETWEEN ? AND ? GROUP BY goal_id ORDER BY reaches DESC', [$f, $t]),
            'own' => vsgRows('SELECT kind, SUM(visits) visits FROM vsg_stat_src WHERE day BETWEEN ? AND ? GROUP BY kind ORDER BY visits DESC', [$f, $t]),
            'hosts' => vsgRows("SELECT kind, host, SUM(visits) visits FROM vsg_stat_src WHERE day BETWEEN ? AND ? AND host <> '' GROUP BY kind, host ORDER BY visits DESC LIMIT 15", [$f, $t]),
            'metrika_last' => vsgSet('ya_metrika_last', null)];
    }
    throw new VslFail(404, 'NOT_FOUND');
}
