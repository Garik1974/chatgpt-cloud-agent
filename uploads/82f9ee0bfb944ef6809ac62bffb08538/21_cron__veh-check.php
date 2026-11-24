<?php
/**
 * ВикСейл — БОТ «Справочник ТС: обновление и проверка целостности» (код veh_check, реестр 56; надзор — Главный бот 56 и Бот-диспетчер тревог 62).
 * Пакет 48, 18.10.2026. Запуск: Диспетчером ботов 56 — «20 4 * * *» и ПО СИГНАЛУ после загрузки CSV в админке (vehImportQueue → vehSignal('veh_check'));
 * руками: php cron/veh-check.php [all|check|import <файл.csv>]   (по умолчанию all = сначала файлы из папки приёма, потом проверка). Только CLI.
 *
 * 1) ИМПОРТ ОБНОВЛЕНИЙ (CSV формата import/veh_full.csv: «;», UTF-8, первая строка — заголовок ровно как в VEH_CSV_HEAD):
 *    файл из папки приёма vehImportDir()/inbox (вне сайта; кладёт админка) → построчная ПРОВЕРКА → запасная таблица vs_veh_import_stage →
 *    перенос в vs_veh_* ОДНОЙ ТРАНЗАКЦИЕЙ (ошибка — откат, прежние данные остаются) → журнал vs_veh_import_log → файл в done/ или failed/.
 *    Хоть одна плохая строка — файл не принимается целиком (в журнал — номера строк и причины, админка показывает). Импорт только ДОБАВЛЯЕТ
 *    и ДОПОЛНЯЕТ: ничего не удаляет, строки, правленные в админке (src = 'admin'), не трогает, пустые ячейки CSV прежние значения не стирают.
 *    Сопоставление — по названию без учёта регистра/знаков (Mercedes-Benz = mercedes benz); новое получает код из названия (как в наполнении).
 * 2) ПРОВЕРКА ЦЕЛОСТНОСТИ БД: сироты (строки без родителя), дубли названий в пределах марки (и марок в пределах раздела), годы поколения вне лет
 *    модели, модификации с недопустимым кодом или кодом не по формуле, негодные коды, неизвестные подразделы/кузова, пустые марки,
 *    справочники выбора (дубли, пустые названия).
 *    МЕЛКОЕ ЧИНИТ САМ (одной транзакцией): пересчёт norm; дубли — СКРЫВАЕТ (hidden = 1, не удаляет; оставляет видимым лучший: правленный в админке →
 *    «знания» → импорт → открытая база, затем у кого больше вложенных); негодные коды — скрывает. Строки src = 'admin' не скрывает никогда.
 *    КРУПНОЕ (сироты; починок больше порога; марок в разделе подозрительно мало) — ничего не чинит, тревога veh.check.fail (62).
 *    Отчёт — vs_veh_meta.status (JSON) и журнал запусков 56 (итог одной строкой). Новые замечания — veh.check.warn (колокольчик).
 *    Что-то скрыл или импортировал — сигнал боту veh_index (пересобрать файлы сайта).
 * Защита: замок от двойного запуска, лимит времени 25 мин и памяти 384 МБ, пульс диспетчеру, ничего не удаляет.
 */
declare(strict_types=1);
if (PHP_SAPI !== 'cli') { http_response_code(404); exit; }
$_SERVER['DOCUMENT_ROOT'] = ($_SERVER['DOCUMENT_ROOT'] ?? '') ?: ((string)getenv('VS_DOCROOT') ?: dirname(__DIR__));   // АДАПТЕР: корень сайта
define('VSL_NO_JSON', true);
ini_set('display_errors', '0'); ini_set('log_errors', '1'); ini_set('memory_limit', '384M'); set_time_limit(1500);
require_once $_SERVER['DOCUMENT_ROOT'] . '/bootstrap.php';                       // АДАПТЕР: загрузчик сайта (db(), DB::transaction)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsVeh.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/alerts/VsAlerts.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/alerts/VsAlerts.php';   // пакет 62
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/bots/sdk/VsBotSdk.php') && getenv('VS_BOT_TOKEN')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/bots/sdk/VsBotSdk.php';   // пульс 56
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/bots/VsBotReport.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/bots/VsBotReport.php';   // 19-10: отчёт главному боту (62\ПРАВИЛА ОТЧЁТОВ БОТОВ)
$vsbCode = 'veh_check';                                                                                      // код в реестре ботов 56
if (function_exists('vsBotStart') && !vsBotStart($vsbCode)) exit(0);                                        // отключён после 3 сбоев или человеком — ждёт «Включить»

define('VC_MAX_HIDE', 50);          // скрыть за один запуск не больше — иначе это не «мелочь», а тревога
define('VC_MAX_NORM', 3000);        // пересчитать norm за один запуск не больше
define('VC_MIN_MAKES', ['cars' => 50, 'moto' => 20, 'truck' => 50, 'water' => 20]);   // меньше видимых марок — что-то сломалось (сейчас 171/103/221/85)
define('VC_ROWS_MAX', 300000);
define('VC_COUNTRY', ['Россия' => 'ru', 'Беларусь' => 'by', 'Украина' => 'ua', 'Узбекистан' => 'uz', 'Китай' => 'cn', 'Япония' => 'jp', 'Южная Корея' => 'kr',
    'Корея' => 'kr', 'Тайвань' => 'tw', 'Малайзия' => 'my', 'Индия' => 'in', 'Иран' => 'ir', 'Турция' => 'tr', 'Израиль' => 'il', 'Германия' => 'de',
    'Франция' => 'fr', 'Италия' => 'it', 'Испания' => 'es', 'Великобритания' => 'gb', 'Швеция' => 'se', 'Финляндия' => 'fi', 'Норвегия' => 'no',
    'Нидерланды' => 'nl', 'Бельгия' => 'be', 'Австрия' => 'at', 'Швейцария' => 'ch', 'Чехия' => 'cz', 'Польша' => 'pl', 'Румыния' => 'ro',
    'Болгария' => 'bg', 'Венгрия' => 'hu', 'Латвия' => 'lv', 'Сербия' => 'rs', 'США' => 'us', 'Канада' => 'ca', 'Мексика' => 'mx', 'Бразилия' => 'br',
    'Австралия' => 'au', 'Вьетнам' => 'vn', 'Таиланд' => 'th', 'Индонезия' => 'id', 'Казахстан' => 'kz']);

$mode = $argv[1] ?? 'all';
if (!in_array($mode, ['all', 'check', 'import'], true)) $mode = 'all';
$lock = @fopen(sys_get_temp_dir() . '/vs-veh-check.lock', 'c');
if (!$lock || !flock($lock, LOCK_EX | LOCK_NB)) { echo "veh-check: уже идёт другой запуск — выхожу\n"; exit(0); }
$pulse = function (): void { if (function_exists('vsBotPulse')) vsBotPulse(); };
$alert = function (string $code, array $d): void {
    $id = function_exists('vsAlertRaise') ? vsAlertRaise($code, $d) : 0;
    if ($id === 0) error_log('veh-check: ' . $code . ' — ' . ($d['err'] ?? $d['what'] ?? '') . ' (тревога 62 не отправлена: нет пакета 62 или события в справочнике)');
};
$safeErr = fn(Throwable $e): string => $e instanceof PDOException ? 'ошибка базы данных (подробности — журнал сервера)' : mb_substr($e->getMessage(), 0, 200);

/* ================= 1. ИМПОРТ CSV ================= */
/** Чистая ячейка: без управляющих символов и «невидимок», обрезанные пробелы. */
function vcCell(string $v): string {
    $v = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}]/u', '', $v) ?? '';
    return trim(preg_replace('/\s+/u', ' ', $v) ?? '');
}
function vcYear(string $v, string $f, array &$e): ?int {
    if ($v === '') return null;
    $max = (int)gmdate('Y') + 2;
    if (!ctype_digit($v) || (int)$v < 1880 || (int)$v > $max) { $e[] = $f . ': год 1880–' . $max; return null; }
    return (int)$v;
}
function vcPop(string $v, string $f, array &$e): ?int {
    if ($v === '') return null;
    if (!preg_match('/^[0-3]$/', $v)) { $e[] = $f . ': 0–3'; return null; }
    return (int)$v;
}
function vcText(string $v, string $f, int $max, bool $need, array &$e): ?string {
    if ($v === '') { if ($need) $e[] = $f . ': пусто'; return null; }
    if (mb_strlen($v) > $max) { $e[] = $f . ': длиннее ' . $max; return null; }
    if (preg_match('/[<>"\\\\]/u', $v)) { $e[] = $f . ': недопустимые знаки < > " \\'; return null; }
    if (!preg_match('/[\p{L}\p{N}]/u', $v)) { $e[] = $f . ': нет ни буквы, ни цифры'; return null; }
    return $v;
}
function vcSyn(string $v, string $f, array &$e): ?string {
    if ($v === '') return null;
    $parts = array_values(array_filter(array_map('trim', explode('|', $v)), 'strlen'));
    $s = implode('|', $parts);
    if ($s === '' || mb_strlen($s) > 400 || count($parts) > 30 || preg_match('/[<>"\\\\]/u', $s)) { $e[] = $f . ': до 30 вариантов через |, всего до 400 знаков'; return null; }
    return $s;
}
/** Разбор одной строки CSV → массив для vs_veh_import_stage или список ошибок. */
function vcRow(array $c, array &$e): array {
    foreach ($c as $x) if (!mb_check_encoding((string)$x, 'UTF-8')) { $e[] = 'кодировка: сохраните CSV в UTF-8'; return []; }
    $c = array_map(fn($x) => vcCell((string)$x), $c);
    [$tr, $mk, $mkRu, $mkSyn, $cnt, $mkPop, $md, $mdSyn, $kind, $mdPop, $my0, $my1, $gn, $gy0, $gy1, $bodies, $vol, $fuel, $gb, $hp, $drv, $src] = $c;
    if (!in_array($tr, VEH_TR, true)) $e[] = 'раздел: cars, moto, truck или water';
    $r = ['tr' => $tr, 'make' => vcText($mk, 'марка', 80, true, $e), 'make_ru' => vcText($mkRu, 'марка_рус', 80, false, $e), 'make_syn' => vcSyn($mkSyn, 'синонимы_марки', $e)];
    $cc = null;
    if ($cnt !== '') { if (preg_match('/^[a-z]{2}$/', $cnt)) $cc = $cnt; elseif (isset(VC_COUNTRY[$cnt])) $cc = VC_COUNTRY[$cnt]; else $e[] = 'страна: неизвестная «' . mb_substr($cnt, 0, 30) . '» (название по-русски или код из 2 букв)'; }
    $r['country'] = $cc;
    $r['make_pop'] = vcPop($mkPop, 'популярность_марки', $e);
    $r['model'] = vcText($md, 'модель', 80, true, $e);
    $r['model_syn'] = vcSyn($mdSyn, 'синонимы_модели', $e);
    if ($kind !== '' && !in_array($kind, VEH_KINDS, true)) $e[] = 'подраздел: неизвестный «' . mb_substr($kind, 0, 20) . '»';
    $r['kind'] = $kind !== '' ? $kind : null;
    $r['model_pop'] = vcPop($mdPop, 'популярность_модели', $e);
    $r['model_y0'] = vcYear($my0, 'модель_с', $e); $r['model_y1'] = vcYear($my1, 'модель_по', $e);
    if ($r['model_y0'] && $r['model_y1'] && $r['model_y0'] > $r['model_y1']) $e[] = 'модель_с позже модель_по';
    $r['gen'] = vcText($gn, 'поколение', 80, false, $e);
    $r['gen_y0'] = vcYear($gy0, 'поколение_с', $e); $r['gen_y1'] = vcYear($gy1, 'поколение_по', $e);
    if ($r['gen_y0'] && $r['gen_y1'] && $r['gen_y0'] > $r['gen_y1']) $e[] = 'поколение_с позже поколение_по';
    $bl = $bodies === '' ? [] : array_values(array_filter(array_map('trim', explode(',', $bodies)), 'strlen'));
    foreach ($bl as $b) if (!in_array($b, VEH_BODIES, true)) { $e[] = 'кузова: неизвестный «' . mb_substr($b, 0, 20) . '»'; break; }
    $r['bodies'] = $bl ? implode(',', array_unique($bl)) : null;
    $hasMod = ($vol . $fuel . $gb . $hp . $drv) !== '';
    if (($r['gen'] === null) && ($gy0 . $gy1 . $bodies) !== '' && $gn === '') $e[] = 'поколение: пусто, а годы/кузова поколения заполнены';
    if ($hasMod && $gn === '') $e[] = 'модификация без поколения';
    $r['volume'] = null; $r['fuel'] = null; $r['gearbox'] = null; $r['power_hp'] = null; $r['drive'] = null;
    if ($hasMod) {
        $v = str_replace(',', '.', $vol);
        if ($v !== '' && (!preg_match('/^\d{1,2}(\.\d)?$/', $v) || (float)$v > 30)) $e[] = 'объём_л: число до 30 с одним знаком (2.5)'; else $r['volume'] = $v === '' ? null : number_format((float)$v, 1, '.', '');
        if (!in_array($fuel, VEH_FUEL, true)) $e[] = 'топливо: ' . implode(', ', VEH_FUEL); else $r['fuel'] = $fuel;
        if (!in_array($gb, VEH_GB, true)) $e[] = 'кпп: ' . implode(', ', VEH_GB); else $r['gearbox'] = $gb;
        if ($hp !== '' && (!ctype_digit($hp) || (int)$hp < 1 || (int)$hp > 3000)) $e[] = 'лс: 1–3000'; else $r['power_hp'] = $hp === '' ? null : (int)$hp;
        if ($drv !== '' && !in_array($drv, VEH_DRIVE, true)) $e[] = 'привод: ' . implode(', ', VEH_DRIVE); else $r['drive'] = $drv === '' ? null : $drv;
        if (!$e && !preg_match(VEH_MOD_RE, vehModCode($r['volume'], $r['fuel'], $r['gearbox'], $r['power_hp'], $r['drive']))) $e[] = 'модификация: код не собирается';
    }
    $r['src'] = $src === 'MIT Global Car Models' ? 'gcm' : ($src === 'знания, сверить' ? 'kn' : 'import');
    return $r;
}

/** Файл → проверка → stage → перенос одной транзакцией. Итог: [status ok|bad_file|bad_rows|failed, текст, added, updated]. */
function vcImport(PDO $pdo, string $path, ?int $adminId, callable $pulse): array {
    $batch = bin2hex(random_bytes(8));
    $sha = (string)@hash_file('sha256', $path);
    $log = function (string $status, int $rows, int $bad, int $add, int $upd, string $report) use ($pdo, $batch, $sha, $adminId): void {
        try { $pdo->prepare('INSERT INTO vs_veh_import_log (batch, file_sha, admin_id, rows_total, rows_bad, added, updated, status, report, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())')
            ->execute([$batch, $sha !== '' ? $sha : str_repeat('0', 64), $adminId, $rows, $bad, $add, $upd, $status, mb_substr($report, 0, 8000)]); }
        catch (Throwable $e) { error_log('veh-check import log: ' . get_class($e)); }
    };
    $size = @filesize($path);
    if ($size === false || $size < 200 || $size > VEH_IMPORT_MAX) { $log('bad_file', 0, 0, 0, 0, 'файл пустой или больше 30 МБ'); return ['bad_file', 'файл пустой или больше 30 МБ', 0, 0]; }
    $fh = @fopen($path, 'rb');
    if (!$fh) { $log('bad_file', 0, 0, 0, 0, 'файл не открывается'); return ['bad_file', 'файл не открывается', 0, 0]; }
    $head = fgetcsv($fh, 4096, ';', '"', '');
    if (is_array($head) && isset($head[0])) $head[0] = preg_replace('/^\xEF\xBB\xBF/', '', (string)$head[0]);
    if (!is_array($head) || array_map('trim', array_map('strval', $head)) !== VEH_CSV_HEAD) { fclose($fh); $log('bad_file', 0, 0, 0, 0, 'первая строка — не заголовок формата veh_full.csv'); return ['bad_file', 'первая строка — не заголовок формата veh_full.csv', 0, 0]; }

    /* 1. построчная проверка и укладка в запасную таблицу (данные справочника пока не тронуты) */
    $cols = ['batch', 'line', 'tr', 'make', 'make_ru', 'make_syn', 'country', 'make_pop', 'model', 'model_syn', 'kind', 'model_pop', 'model_y0', 'model_y1',
             'gen', 'gen_y0', 'gen_y1', 'bodies', 'volume', 'fuel', 'gearbox', 'power_hp', 'drive', 'src'];
    $buf = []; $line = 1; $rows = 0; $bad = 0; $errs = [];
    $flush = function () use ($pdo, $cols, &$buf): void {
        if (!$buf) return;
        $ph = '(' . implode(',', array_fill(0, count($cols), '?')) . ')';
        $pdo->prepare('INSERT INTO vs_veh_import_stage (' . implode(',', $cols) . ') VALUES ' . implode(',', array_fill(0, count($buf), $ph)))->execute(array_merge(...$buf));
        $buf = [];
    };
    try {
        while (($c = fgetcsv($fh, 4096, ';', '"', '')) !== false) {
            $line++;
            if ($c === [null] || $c === ['']) continue;                                 // пустая строка
            if (++$rows > VC_ROWS_MAX) { $errs[] = 'больше ' . VC_ROWS_MAX . ' строк — разбейте файл'; $bad++; break; }
            if (count($c) !== count(VEH_CSV_HEAD)) { $bad++; if (count($errs) < 30) $errs[] = 'строка ' . $line . ': столбцов ' . count($c) . ' вместо ' . count(VEH_CSV_HEAD); continue; }
            $e = []; $r = vcRow($c, $e);
            if ($e) { $bad++; if (count($errs) < 30) $errs[] = 'строка ' . $line . ': ' . implode('; ', array_slice($e, 0, 3)); continue; }
            if ($bad) continue;                                                         // уже есть ошибки — дальше только считаем
            $buf[] = [$batch, $line, $r['tr'], $r['make'], $r['make_ru'], $r['make_syn'], $r['country'], $r['make_pop'], $r['model'], $r['model_syn'], $r['kind'],
                      $r['model_pop'], $r['model_y0'], $r['model_y1'], $r['gen'], $r['gen_y0'], $r['gen_y1'], $r['bodies'], $r['volume'], $r['fuel'],
                      $r['gearbox'], $r['power_hp'], $r['drive'], $r['src']];
            if (count($buf) >= 300) { $flush(); $pulse(); }
        }
        $flush();
    } catch (Throwable $e) {
        fclose($fh); $pdo->prepare('DELETE FROM vs_veh_import_stage WHERE batch = ?')->execute([$batch]);
        error_log('veh-check stage: ' . get_class($e) . ' ' . $e->getMessage());
        $log('failed', $rows, $bad, 0, 0, 'не удалось разобрать файл (журнал сервера)'); return ['failed', 'не удалось разобрать файл', 0, 0];
    }
    fclose($fh);
    if ($bad || $rows === 0) {
        $pdo->prepare('DELETE FROM vs_veh_import_stage WHERE batch = ?')->execute([$batch]);
        $txt = $rows === 0 ? 'в файле нет строк' : 'плохих строк: ' . $bad . ' из ' . $rows . ' — файл не принят целиком. ' . implode(' | ', $errs);
        $log($rows === 0 ? 'bad_file' : 'bad_rows', $rows, $bad, 0, 0, $txt);
        return [$rows === 0 ? 'bad_file' : 'bad_rows', $txt, 0, 0];
    }

    /* 2. перенос одной транзакцией: ошибка — откат, прежние данные остаются */
    $pulse();
    $cnt = ['add' => 0, 'upd' => 0];
    try {
        vehTx($pdo, function () use ($pdo, $batch, $pulse, &$cnt) {
            $mk = []; $mkCode = [];                                                     // tr|ключ → [id, src]; tr → {code: 1}
            foreach ($pdo->query('SELECT id, tr, code, name, name_ru, syn, src FROM vs_veh_make')->fetchAll(PDO::FETCH_ASSOC) as $r) {
                $mk[$r['tr'] . '|' . vehKey($r['name'])] ??= $r; $mkCode[$r['tr']][$r['code']] = 1;
            }
            $md = []; $gn = []; $mdCodes = []; $gnCodes = []; $modCodes = []; $gnTouched = [];
            $selMd = $pdo->prepare('SELECT id, code, name, syn, src FROM vs_veh_model WHERE make_id = ?');
            $selGn = $pdo->prepare('SELECT id, code, name, year_from, src FROM vs_veh_gen WHERE model_id = ?');
            $selMod = $pdo->prepare('SELECT code FROM vs_veh_mod WHERE gen_id = ?');
            $insMk = $pdo->prepare('INSERT INTO vs_veh_make (tr, code, name, name_ru, syn, country, pop, norm, src) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)');
            $updMk = $pdo->prepare("UPDATE vs_veh_make SET name_ru = COALESCE(?, name_ru), syn = COALESCE(?, syn), country = COALESCE(?, country), pop = COALESCE(?, pop), norm = ? WHERE id = ? AND src <> 'admin'");
            $insMd = $pdo->prepare('INSERT INTO vs_veh_model (make_id, code, name, syn, kind, pop, year_from, year_to, norm, src) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)');
            $updMd = $pdo->prepare("UPDATE vs_veh_model SET syn = COALESCE(?, syn), kind = COALESCE(?, kind), pop = COALESCE(?, pop), year_from = COALESCE(?, year_from), year_to = COALESCE(?, year_to), norm = ? WHERE id = ? AND src <> 'admin'");
            $insGn = $pdo->prepare('INSERT INTO vs_veh_gen (model_id, code, name, year_from, year_to, bodies, sort, src) VALUES (?, ?, ?, ?, ?, ?, 0, ?)');
            $updGn = $pdo->prepare("UPDATE vs_veh_gen SET year_from = COALESCE(?, year_from), year_to = COALESCE(?, year_to), bodies = COALESCE(?, bodies) WHERE id = ? AND src <> 'admin'");
            $insMod = $pdo->prepare('INSERT INTO vs_veh_mod (gen_id, code, volume, fuel, gearbox, power_hp, drive, src) VALUES (?, ?, ?, ?, ?, ?, ?, ?)');
            $uniq = function (string $slug, array $taken, int $max = 60): string {
                $c = $slug; for ($i = 2; isset($taken[$c]); $i++) $c = rtrim(substr($slug, 0, $max - 1 - strlen((string)$i)), '-') . '-' . $i;
                return $c;
            };
            $doneMk = []; $doneMd = []; $doneGn = [];                                   // одна правка на марку/модель/поколение за импорт (первая строка решает)
            $st = $pdo->prepare('SELECT * FROM vs_veh_import_stage WHERE batch = ? AND id > ? ORDER BY id LIMIT 2000');
            $last = 0; $n = 0;
            do {
                $st->execute([$batch, $last]); $rows = $st->fetchAll(PDO::FETCH_ASSOC);
                foreach ($rows as $r) {
                    $last = (int)$r['id']; if (++$n % 500 === 0) $pulse();
                    /* марка */
                    $kM = $r['tr'] . '|' . vehKey($r['make']);
                    if (!isset($mk[$kM])) {
                        $code = $uniq(vehSlug($r['make']), $mkCode[$r['tr']] ?? []);
                        $insMk->execute([$r['tr'], $code, $r['make'], $r['make_ru'], $r['make_syn'], $r['country'], (int)($r['make_pop'] ?? 0), vehNormMake($r['make'], $r['make_ru'], $r['make_syn']), $r['src']]);
                        $mk[$kM] = ['id' => (int)$pdo->lastInsertId(), 'code' => $code, 'name' => $r['make'], 'name_ru' => $r['make_ru'], 'syn' => $r['make_syn'], 'src' => $r['src']];
                        $mkCode[$r['tr']][$code] = 1; $doneMk[$kM] = 1; $cnt['add']++;
                    } elseif (!isset($doneMk[$kM])) {
                        $o = $mk[$kM]; $doneMk[$kM] = 1;
                        if ($o['src'] !== 'admin') {
                            $updMk->execute([$r['make_ru'], $r['make_syn'], $r['country'], $r['make_pop'] === null ? null : (int)$r['make_pop'],
                                vehNormMake($o['name'], $r['make_ru'] ?? $o['name_ru'], $r['make_syn'] ?? $o['syn']), (int)$o['id']]);
                            if ($updMk->rowCount() > 0) $cnt['upd']++;
                        }
                    }
                    $mkId = (int)$mk[$kM]['id'];
                    /* модель */
                    if (!isset($md[$mkId])) {
                        $md[$mkId] = []; $mdCodes[$mkId] = [];
                        $selMd->execute([$mkId]);
                        foreach ($selMd->fetchAll(PDO::FETCH_ASSOC) as $x) { $md[$mkId][vehKey($x['name'])] ??= $x; $mdCodes[$mkId][$x['code']] = 1; }
                    }
                    $kD = vehKey($r['model']);
                    if (!isset($md[$mkId][$kD])) {
                        $code = $uniq(vehSlug($r['model']), $mdCodes[$mkId]);
                        $insMd->execute([$mkId, $code, $r['model'], $r['model_syn'], $r['kind'], (int)($r['model_pop'] ?? 0), $r['model_y0'], $r['model_y1'], vehNormModel($r['model'], $r['model_syn']), $r['src']]);
                        $md[$mkId][$kD] = ['id' => (int)$pdo->lastInsertId(), 'code' => $code, 'name' => $r['model'], 'syn' => $r['model_syn'], 'src' => $r['src']];
                        $mdCodes[$mkId][$code] = 1; $doneMd[$mkId . '|' . $kD] = 1; $cnt['add']++;
                    } elseif (!isset($doneMd[$mkId . '|' . $kD])) {
                        $o = $md[$mkId][$kD]; $doneMd[$mkId . '|' . $kD] = 1;
                        if ($o['src'] !== 'admin') {
                            $updMd->execute([$r['model_syn'], $r['kind'], $r['model_pop'] === null ? null : (int)$r['model_pop'], $r['model_y0'], $r['model_y1'],
                                vehNormModel($o['name'], $r['model_syn'] ?? $o['syn']), (int)$o['id']]);
                            if ($updMd->rowCount() > 0) $cnt['upd']++;
                        }
                    }
                    $mdId = (int)$md[$mkId][$kD]['id'];
                    if ($r['gen'] === null) continue;
                    /* поколение: по названию + году начала, иначе по одному названию */
                    if (!isset($gn[$mdId])) {
                        $gn[$mdId] = []; $gnCodes[$mdId] = [];
                        $selGn->execute([$mdId]);
                        foreach ($selGn->fetchAll(PDO::FETCH_ASSOC) as $x) {
                            $gn[$mdId][vehKey($x['name']) . '|' . (string)$x['year_from']] ??= $x;
                            $nk = vehKey($x['name']) . '|*'; $gn[$mdId][$nk] = isset($gn[$mdId][$nk]) ? false : $x;   // false — название не уникально
                            $gnCodes[$mdId][$x['code']] = 1;
                        }
                    }
                    $kG = vehKey($r['gen']); $g = $gn[$mdId][$kG . '|' . (string)$r['gen_y0']] ?? ($gn[$mdId][$kG . '|*'] ?? null);
                    if (!$g) {
                        $code = $uniq(vehSlug($r['gen']), $gnCodes[$mdId]);
                        $insGn->execute([$mdId, $code, $r['gen'], $r['gen_y0'], $r['gen_y1'], $r['bodies'], $r['src']]);
                        $g = ['id' => (int)$pdo->lastInsertId(), 'code' => $code, 'src' => $r['src']];
                        $gn[$mdId][$kG . '|' . (string)$r['gen_y0']] = $g; $gn[$mdId][$kG . '|*'] ??= $g;
                        $gnCodes[$mdId][$code] = 1; $doneGn[(int)$g['id']] = 1; $gnTouched[$mdId] = 1; $cnt['add']++;
                    } elseif (!isset($doneGn[(int)$g['id']])) {
                        $doneGn[(int)$g['id']] = 1;
                        if ($g['src'] !== 'admin') { $updGn->execute([$r['gen_y0'], $r['gen_y1'], $r['bodies'], (int)$g['id']]); if ($updGn->rowCount() > 0) $cnt['upd']++; }
                    }
                    $gId = (int)$g['id'];
                    if ($r['fuel'] === null) continue;
                    /* модификация: код = все её поля, поэтому «та же» = тот же код; новая — добавляется */
                    if (!isset($modCodes[$gId])) { $selMod->execute([$gId]); $modCodes[$gId] = array_fill_keys($selMod->fetchAll(PDO::FETCH_COLUMN), 1); }
                    $mc = vehModCode($r['volume'], $r['fuel'], $r['gearbox'], $r['power_hp'], $r['drive']);
                    if (!isset($modCodes[$gId][$mc])) {
                        $insMod->execute([$gId, $mc, $r['volume'], $r['fuel'], $r['gearbox'], $r['power_hp'], $r['drive'], $r['src']]);
                        $modCodes[$gId][$mc] = 1; $cnt['add']++;
                    }
                }
            } while (count($rows) === 2000);
            /* порядок поколений у моделей, где добавились новые: новые сверху (sort 0 — самое новое) */
            $selS = $pdo->prepare('SELECT id FROM vs_veh_gen WHERE model_id = ? ORDER BY (year_from IS NULL), year_from DESC, id');
            $updS = $pdo->prepare('UPDATE vs_veh_gen SET sort = ? WHERE id = ?');
            foreach (array_keys($gnTouched) as $mdId) { $selS->execute([$mdId]); foreach ($selS->fetchAll(PDO::FETCH_COLUMN) as $i => $gid) $updS->execute([$i, (int)$gid]); }
            if ($cnt['add'] + $cnt['upd'] > 0) $pdo->prepare('UPDATE vs_veh_meta SET v = ? WHERE id = 1')->execute([gmdate('YmdHi')]);   // новая версия данных
        });
    } catch (Throwable $e) {
        error_log('veh-check import tx: ' . get_class($e) . ' ' . $e->getMessage());
        $pdo->prepare('DELETE FROM vs_veh_import_stage WHERE batch = ?')->execute([$batch]);
        $log('failed', $rows, 0, 0, 0, 'перенос не прошёл — откат, прежние данные на месте'); return ['failed', 'перенос не прошёл — откат, прежние данные на месте', 0, 0];
    }
    $pdo->prepare('DELETE FROM vs_veh_import_stage WHERE batch = ?')->execute([$batch]);
    $txt = 'строк ' . $rows . ': добавлено ' . $cnt['add'] . ', дополнено ' . $cnt['upd'];
    $log('ok', $rows, 0, $cnt['add'], $cnt['upd'], $txt);
    return ['ok', $txt, $cnt['add'], $cnt['upd']];
}

/** Папка приёма: самый старый файл → импорт → done/ или failed/. Один файл за запуск. */
function vcInbox(PDO $pdo, callable $pulse): ?array {
    $base = vehImportDir(); $in = $base . '/inbox';
    if (!is_dir($in)) return null;
    $files = array_values(array_filter(glob($in . '/veh-*.csv') ?: [], fn($f) => is_file($f) && !is_link($f) && preg_match('/^veh-\d{8}-\d{6}-a\d{1,10}-[a-f0-9]{8}\.csv$/', basename($f))));
    if (!$files) return null;
    sort($files);
    $f = $files[0];
    $admin = preg_match('/-a(\d{1,10})-/', basename($f), $m) ? (int)$m[1] : null;
    $res = vcImport($pdo, $f, $admin ?: null, $pulse);
    $to = $base . '/' . ($res[0] === 'ok' ? 'done' : 'failed');
    if (!is_dir($to)) @mkdir($to, 0750, true);
    if (!@rename($f, $to . '/' . basename($f))) @unlink($f);                           // не оставлять в приёме — иначе зациклится
    return array_merge($res, [basename($f)]);
}

/* ================= 2. ПРОВЕРКА ЦЕЛОСТНОСТИ ================= */
/** Победитель среди дублей: правленный в админке → знания → импорт → открытая база; затем у кого больше вложенных; затем старший id. */
function vcBest(array $rows): int {
    usort($rows, fn($a, $b) => [VEH_SRC_RANK[$a['src']] ?? 9, -(int)$a['nk'], (int)$a['id']] <=> [VEH_SRC_RANK[$b['src']] ?? 9, -(int)$b['nk'], (int)$b['id']]);
    return (int)$rows[0]['id'];
}
/** Полная идентичность пункта: имя справочника, название, группа и все дополнительные свойства.
 * Одинаковая подпись в другом городе/линии/группе не делает код дублем.
 * Порядок ключей JSON-объекта незначим; порядок массивов и типы значений сохраняются.
 */
function vcDictIdentity(array $item): string {
    $raw = $item['extra'] ?? null;
    try {
        $extra = ($raw === null || $raw === '') ? new stdClass() : json_decode((string)$raw, false, 64, JSON_THROW_ON_ERROR);
    } catch (JsonException $e) {
        // Не скрываем запись, смысл свойств которой прочитать не удалось.
        return 'invalid-extra:' . (int)$item['id'];
    }
    if ($extra === null) $extra = new stdClass();
    $canonical = function ($value) use (&$canonical) {
        if (is_object($value)) {
            $fields = get_object_vars($value);
            ksort($fields, SORT_STRING);
            $out = new stdClass();
            foreach ($fields as $name => $child) $out->{$name} = $canonical($child);
            return $out;
        }
        if (is_array($value)) return array_map($canonical, $value);
        return $value;
    };
    $group = trim(preg_replace('/\s+/u', ' ', mb_strtolower((string)($item['g'] ?? ''), 'UTF-8')) ?? '');
    return vehJson([(string)$item['name'], vehKey((string)$item['n']), $group, $canonical($extra)]);
}
function vcCheck(PDO $pdo, callable $pulse): array {
    $R = ['at' => gmdate('Y-m-d H:i:s'), 'level' => 'ok', 'big' => [], 'fixed' => ['norm' => 0, 'dup' => 0, 'bad_code' => 0], 'left' => [], 'ex' => [], 'counts' => []];
    $add = function (string $k, int $n, array $ex = []) use (&$R): void { if ($n > 0) { $R['left'][$k] = $n; if ($ex) $R['ex'][$k] = array_slice($ex, 0, 8); } };

    /* сироты — при FK их быть не может; есть = FK отключали при ручной заливке → крупное */
    $orph = (int)$pdo->query('SELECT (SELECT COUNT(*) FROM vs_veh_model d LEFT JOIN vs_veh_make m ON m.id = d.make_id WHERE m.id IS NULL)
        + (SELECT COUNT(*) FROM vs_veh_gen g LEFT JOIN vs_veh_model d ON d.id = g.model_id WHERE d.id IS NULL)
        + (SELECT COUNT(*) FROM vs_veh_mod x LEFT JOIN vs_veh_gen g ON g.id = x.gen_id WHERE g.id IS NULL)')->fetchColumn();
    if ($orph > 0) $R['big'][] = 'строк без родителя: ' . $orph . ' (связи таблиц отключали при заливке?)';
    $pulse();

    /* видимых марок в разделах */
    foreach ($pdo->query('SELECT tr, COUNT(*) n FROM vs_veh_make WHERE hidden = 0 GROUP BY tr')->fetchAll(PDO::FETCH_KEY_PAIR) as $tr => $n) $R['counts'][$tr] = (int)$n;
    foreach (VC_MIN_MAKES as $tr => $min) if (($R['counts'][$tr] ?? 0) < $min) $R['big'][] = 'в разделе ' . $tr . ' видимых марок ' . ($R['counts'][$tr] ?? 0) . ' (ожидается не меньше ' . $min . ')';

    $hide = ['make' => [], 'model' => [], 'gen' => [], 'mod' => [], 'dict' => []];      // id → что скрыть
    $norm = ['make' => [], 'model' => []];                                              // id → новый norm

    /* марки: norm, коды, дубли в разделе */
    $makes = $pdo->query('SELECT m.id, m.tr, m.code, m.name, m.name_ru, m.syn, m.norm, m.hidden, m.src,
        (SELECT COUNT(*) FROM vs_veh_model d WHERE d.make_id = m.id AND d.hidden = 0) nk FROM vs_veh_make m')->fetchAll(PDO::FETCH_ASSOC);
    $grp = []; $badCodes = []; $empty = [];
    foreach ($makes as $m) {
        $nn = vehNormMake($m['name'], $m['name_ru'], $m['syn']);
        if ($nn !== trim(preg_replace('/\s+/u', ' ', (string)$m['norm']) ?? '')) $norm['make'][(int)$m['id']] = $nn;
        if ((int)$m['hidden']) continue;
        if (!preg_match(VEH_CODE_RE, (string)$m['code'])) { $badCodes[] = 'марка ' . $m['tr'] . '/' . $m['code']; if ($m['src'] !== 'admin') $hide['make'][(int)$m['id']] = 1; continue; }
        if ((int)$m['nk'] === 0) $empty[] = $m['tr'] . '/' . $m['code'];
        $grp[$m['tr'] . '|' . vehKey($m['name'])][] = $m;
    }
    /* дубль марки скрываем, только если ВСЕ его видимые модели уже есть у основной (иначе посетители потеряют модели — сначала перенести,
       например импортом CSV: строки дубля прикрепятся к основной марке по названию) */
    $mkModels = [];
    foreach ($pdo->query('SELECT make_id, name FROM vs_veh_model WHERE hidden = 0')->fetchAll(PDO::FETCH_ASSOC) as $x) $mkModels[(int)$x['make_id']][vehKey($x['name'])] = 1;
    $dupLeft = [];
    foreach ($grp as $rows) if (count($rows) > 1) {
        $keep = vcBest($rows);
        foreach ($rows as $x) if ((int)$x['id'] !== $keep) {
            $lost = array_diff_key($mkModels[(int)$x['id']] ?? [], $mkModels[$keep] ?? []);
            if ($x['src'] === 'admin') $dupLeft[] = 'марка ' . $x['tr'] . '/' . $x['code'] . ' (правлена в админке)';
            elseif ($lost) $dupLeft[] = 'марка ' . $x['tr'] . '/' . $x['code'] . ': моделей, которых нет у основной, ' . count($lost) . ' — сначала перенести';
            else $hide['make'][(int)$x['id']] = 'дубль марки ' . $x['tr'] . '/' . $x['code'];
        }
    }
    unset($mkModels);
    $add('empty_makes', count($empty), $empty);
    $pulse();

    /* модели: norm, коды, подразделы, годы, дубли в пределах марки */
    $models = $pdo->query('SELECT d.id, d.make_id, d.code, d.name, d.syn, d.kind, d.year_from, d.year_to, d.norm, d.hidden, d.src, m.tr, m.code mk,
        (SELECT COUNT(*) FROM vs_veh_gen g WHERE g.model_id = d.id AND g.hidden = 0) nk FROM vs_veh_model d JOIN vs_veh_make m ON m.id = d.make_id')->fetchAll(PDO::FETCH_ASSOC);
    $grp = []; $kinds = []; $yrs = [];
    foreach ($models as $d) {
        $nn = vehNormModel($d['name'], $d['syn']);
        if ($nn !== trim(preg_replace('/\s+/u', ' ', (string)$d['norm']) ?? '')) $norm['model'][(int)$d['id']] = $nn;
        if ((int)$d['hidden']) continue;
        $path = $d['tr'] . '/' . $d['mk'] . '/' . $d['code'];
        if (!preg_match(VEH_CODE_RE, (string)$d['code'])) { $badCodes[] = 'модель ' . $path; if ($d['src'] !== 'admin') $hide['model'][(int)$d['id']] = 1; continue; }
        if ($d['kind'] !== null && !in_array($d['kind'], VEH_KINDS, true)) $kinds[] = $path . ' (' . $d['kind'] . ')';
        if ($d['year_from'] !== null && $d['year_to'] !== null && (int)$d['year_from'] > (int)$d['year_to']) $yrs[] = $path . ': модель ' . $d['year_from'] . '–' . $d['year_to'];
        $grp[(int)$d['make_id'] . '|' . vehKey($d['name'])][] = $d;
    }
    foreach ($grp as $rows) if (count($rows) > 1) {
        $keep = vcBest($rows);
        $kn = 0; foreach ($rows as $x) if ((int)$x['id'] === $keep) $kn = (int)$x['nk'];
        foreach ($rows as $x) if ((int)$x['id'] !== $keep) {
            $p = $x['tr'] . '/' . $x['mk'] . '/' . $x['code'];
            if ($x['src'] === 'admin') $dupLeft[] = 'модель ' . $p . ' (правлена в админке)';
            elseif ((int)$x['nk'] > $kn) $dupLeft[] = 'модель ' . $p . ': поколений больше, чем у основной (' . $x['nk'] . ' > ' . $kn . ') — сначала перенести';
            else $hide['model'][(int)$x['id']] = 'дубль модели ' . $p;
        }
    }
    unset($models, $grp);
    $add('bad_kind', count($kinds), $kinds);
    $pulse();

    /* поколения: коды, кузова, годы вне лет модели */
    $st = $pdo->query('SELECT g.id, g.code, g.year_from gy0, g.year_to gy1, g.bodies, g.src, d.year_from my0, d.year_to my1, d.code md, m.code mk, m.tr
        FROM vs_veh_gen g JOIN vs_veh_model d ON d.id = g.model_id JOIN vs_veh_make m ON m.id = d.make_id WHERE g.hidden = 0 AND d.hidden = 0 AND m.hidden = 0');
    $bods = [];
    while ($g = $st->fetch(PDO::FETCH_ASSOC)) {
        $path = $g['tr'] . '/' . $g['mk'] . '/' . $g['md'] . '/' . $g['code'];
        if (!preg_match(VEH_CODE_RE, (string)$g['code'])) { $badCodes[] = 'поколение ' . $path; if ($g['src'] !== 'admin') $hide['gen'][(int)$g['id']] = 1; continue; }
        if ($g['bodies'] !== null && $g['bodies'] !== '') foreach (explode(',', (string)$g['bodies']) as $b) if (!in_array($b, VEH_BODIES, true)) { $bods[] = $path . ' (' . $b . ')'; break; }
        $y = function ($v) { return $v === null ? null : (int)$v; };
        [$gy0, $gy1, $my0, $my1] = [$y($g['gy0']), $y($g['gy1']), $y($g['my0']), $y($g['my1'])];
        $why = '';
        if ($gy0 && $gy1 && $gy0 > $gy1) $why = 'начало позже конца';
        elseif ($my0 && $gy0 && $gy0 < $my0) $why = 'начало раньше модели';
        elseif ($my1 && $gy1 && $gy1 > $my1) $why = 'конец позже модели';
        elseif ($my1 && $gy0 && !$gy1) $why = 'поколение «по н. в.», а модель снята в ' . $my1;
        if ($why !== '') $yrs[] = $path . ': ' . ($gy0 ?: '?') . '–' . ($gy1 ?: 'н. в.') . ', модель ' . ($my0 ?: '?') . '–' . ($my1 ?: 'н. в.') . ' (' . $why . ')';
    }
    $add('years', count($yrs), $yrs);
    $add('bad_body', count($bods), $bods);
    $pulse();

    /* модификации: код по регулярке (иначе — скрыть) и по формуле (иначе — только замечание: код уже мог попасть в объявления) */
    $st = $pdo->query('SELECT x.id, x.code, x.volume, x.fuel, x.gearbox, x.power_hp, x.drive, x.src, g.code gc, d.code md, m.code mk, m.tr
        FROM vs_veh_mod x JOIN vs_veh_gen g ON g.id = x.gen_id JOIN vs_veh_model d ON d.id = g.model_id JOIN vs_veh_make m ON m.id = d.make_id WHERE x.hidden = 0');
    $formula = [];
    while ($x = $st->fetch(PDO::FETCH_ASSOC)) {
        $path = $x['tr'] . '/' . $x['mk'] . '/' . $x['md'] . '/' . $x['gc'] . '/' . $x['code'];
        if (!preg_match(VEH_MOD_RE, (string)$x['code'])) { $badCodes[] = 'модификация ' . $path; if ($x['src'] !== 'admin') $hide['mod'][(int)$x['id']] = 1; continue; }
        if ($x['code'] !== vehModCode($x['volume'], $x['fuel'], $x['gearbox'], $x['power_hp'], $x['drive'])) $formula[] = $path;
    }
    $add('mod_formula', count($formula), $formula);
    $pulse();

    /* справочники выбора: пустые названия, коды, дубли одинаковых названий, групп и свойств */
    try {
        $items = $pdo->query('SELECT i.id, i.code, i.n, i.g, i.extra, i.src, d.name FROM vs_dict_item i JOIN vs_dict d ON d.id = i.dict_id WHERE i.hidden = 0 AND d.hidden = 0 ORDER BY i.dict_id, i.id')->fetchAll(PDO::FETCH_ASSOC);
        $grp = [];
        foreach ($items as $i) {
            if (!preg_match(VEH_ITEM_RE, (string)$i['code']) || trim((string)$i['n']) === '') { $badCodes[] = 'справочник ' . $i['name'] . '/' . $i['code']; if ($i['src'] !== 'admin') $hide['dict'][(int)$i['id']] = 1; continue; }
            $grp[vcDictIdentity($i)][] = $i + ['nk' => 0];
        }
        foreach ($grp as $rows) if (count($rows) > 1) {
            $keep = vcBest($rows);
            foreach ($rows as $x) if ((int)$x['id'] !== $keep) { if ($x['src'] === 'admin') $dupLeft[] = 'справочник ' . $x['name'] . '/' . $x['code'] . ' (правлен в админке)'; else $hide['dict'][(int)$x['id']] = 'дубль'; }
        }
    } catch (Throwable $e) { $R['big'][] = 'таблицы справочников выбора не читаются'; error_log('veh-check dict: ' . get_class($e)); }
    $add('dup_left', count($dupLeft), $dupLeft);
    $add('bad_code', count($badCodes), $badCodes);

    /* МЕЛКОЕ — чиним одной транзакцией, только если это действительно мелочь */
    $nHide = array_sum(array_map('count', $hide)); $nNorm = count($norm['make']) + count($norm['model']);
    if ($nHide > VC_MAX_HIDE) $R['big'][] = 'скрыть нужно ' . $nHide . ' строк (порог ' . VC_MAX_HIDE . ') — сам не скрываю, нужна проверка человеком';
    if ($nNorm > VC_MAX_NORM) $R['big'][] = 'пересчитать norm нужно у ' . $nNorm . ' строк (порог ' . VC_MAX_NORM . ') — сам не меняю';
    if (!$R['big'] && ($nHide + $nNorm) > 0) {
        $T = ['make' => 'vs_veh_make', 'model' => 'vs_veh_model', 'gen' => 'vs_veh_gen', 'mod' => 'vs_veh_mod', 'dict' => 'vs_dict_item'];   // имена таблиц — константы
        vehTx($pdo, function () use ($pdo, $hide, $norm, $T, &$R) {
            foreach ($norm as $k => $list) { $u = $pdo->prepare('UPDATE ' . $T[$k] . ' SET norm = ? WHERE id = ?'); foreach ($list as $id => $nn) { $u->execute([$nn, $id]); $R['fixed']['norm']++; } }
            foreach ($hide as $k => $list) {
                $u = $pdo->prepare('UPDATE ' . $T[$k] . " SET hidden = 1 WHERE id = ? AND src <> 'admin'");
                foreach ($list as $id => $why) { $u->execute([$id]); if ($u->rowCount() > 0) $R['fixed'][$why === 1 ? 'bad_code' : 'dup']++; if (is_string($why)) $R['ex']['hidden'][] = $why; }
            }
        });
        if (isset($R['ex']['hidden'])) $R['ex']['hidden'] = array_slice($R['ex']['hidden'], 0, 8);
    }
    $R['level'] = $R['big'] ? 'fail' : ($R['left'] ? 'warn' : 'ok');
    return $R;
}

/* ================= запуск ================= */
$pdo = db();
$note = []; $failed = false; $signal = false;
$prev = [];
try { $prev = json_decode((string)$pdo->query('SELECT status FROM vs_veh_meta WHERE id = 1')->fetchColumn(), true) ?: []; } catch (Throwable $e) { $prev = []; }

/* 1) импорт */
$imp = null;
try {
    if ($mode === 'import') {
        $p = (string)($argv[2] ?? ''); $real = $p !== '' ? realpath($p) : false;
        if ($real === false || !is_file($real) || strtolower(pathinfo($real, PATHINFO_EXTENSION)) !== 'csv') { echo "veh-check: укажите существующий .csv: php cron/veh-check.php import /путь/файл.csv\n"; exit(1); }
        $imp = array_merge(vcImport($pdo, $real, null, $pulse), [basename($real)]);
    } elseif ($mode === 'all') {
        $imp = vcInbox($pdo, $pulse);
    }
} catch (Throwable $e) { error_log('veh-check import: ' . get_class($e) . ' ' . $e->getMessage()); $imp = ['failed', $safeErr($e), 0, 0, '?']; }
if ($imp) {
    $note[] = 'импорт ' . $imp[4] . ': ' . ($imp[0] === 'ok' ? $imp[1] : 'НЕ принят — ' . mb_substr($imp[1], 0, 300));
    if ($imp[0] === 'ok') $signal = true;
    elseif ($imp[0] === 'failed') { $failed = true; $alert('veh.check.fail', ['bot' => 'veh_check', 'item' => 'импорт CSV', 'err' => mb_substr($imp[1], 0, 200), 'did' => 'откатил перенос — прежние данные на месте', 'ref' => 'veh_imp_' . gmdate('YmdHi')]); }
    else $alert('veh.check.warn', ['bot' => 'veh_check', 'item' => 'импорт CSV', 'what' => mb_substr($imp[1], 0, 200), 'did' => 'файл не принят, справочник не менялся', 'ref' => 'veh_imp_' . gmdate('YmdHi')]);
}
$pulse();

/* 2) проверка */
$R = null;
if ($mode !== 'import' || ($imp && $imp[0] === 'ok')) {
    try { $R = vcCheck($pdo, $pulse); }
    catch (Throwable $e) { error_log('veh-check check: ' . get_class($e) . ' ' . $e->getMessage()); $R = ['at' => gmdate('Y-m-d H:i:s'), 'level' => 'fail', 'big' => ['проверка не выполнилась: ' . $safeErr($e)], 'fixed' => [], 'left' => [], 'ex' => [], 'counts' => []]; }
    if ($imp) $R['import'] = ['file' => $imp[4], 'status' => $imp[0], 'text' => mb_substr($imp[1], 0, 300)];
    $fx = $R['fixed'] ?? [];
    if (($fx['dup'] ?? 0) + ($fx['bad_code'] ?? 0) > 0) $signal = true;
    $left = []; foreach ($R['left'] as $k => $n) $left[] = $k . ' ' . $n;
    $note[] = 'проверка: ' . ['ok' => 'всё в порядке', 'warn' => 'есть замечания', 'fail' => 'КРУПНАЯ ПОЛОМКА'][$R['level']]
        . '; исправлено: norm ' . ($fx['norm'] ?? 0) . ', дублей скрыто ' . ($fx['dup'] ?? 0) . ', негодных кодов скрыто ' . ($fx['bad_code'] ?? 0)
        . ($left ? '; осталось: ' . implode(', ', $left) : '') . ($R['big'] ? '; ' . implode('; ', $R['big']) : '');
    try { $pdo->prepare('UPDATE vs_veh_meta SET checked_at = UTC_TIMESTAMP(), status = ? WHERE id = 1')->execute([mb_substr(json_encode($R, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE), 0, 60000)]); }
    catch (Throwable $e) { error_log('veh-check status: ' . get_class($e)); }
    if ($R['level'] === 'fail') {
        $failed = true;
        $alert('veh.check.fail', ['bot' => 'veh_check', 'item' => 'проверка базы', 'err' => mb_substr(implode('; ', $R['big']), 0, 200), 'did' => 'ничего не чинил — нужна проверка человеком', 'ref' => 'veh_chk_fail_' . gmdate('Ymd')]);
    } else {
        /* замечания — колокольчик, только если их стало больше, чем в прошлый раз (одни и те же каждый день не шлём) */
        $grew = []; foreach ($R['left'] as $k => $n) if ($n > (int)($prev['left'][$k] ?? 0)) $grew[] = $k . ' ' . (int)($prev['left'][$k] ?? 0) . '→' . $n;
        $fixedAny = ($fx['norm'] ?? 0) + ($fx['dup'] ?? 0) + ($fx['bad_code'] ?? 0);
        if ($grew || ($fx['dup'] ?? 0) + ($fx['bad_code'] ?? 0) > 0)
            $alert('veh.check.warn', ['bot' => 'veh_check', 'item' => 'проверка базы', 'what' => mb_substr(($grew ? 'новые замечания: ' . implode(', ', $grew) : 'новых замечаний нет') . ($fixedAny ? '; исправлено само: ' . $fixedAny : ''), 0, 200),
                'did' => ($fx['dup'] ?? 0) + ($fx['bad_code'] ?? 0) > 0 ? 'скрыл дубли/негодные строки (не удалял), пересобрал файлы' : 'ничего не скрывал', 'ref' => 'veh_chk_warn_' . gmdate('Ymd')]);
    }
}
if ($signal) vehSignal('veh_index');                                               // файлы сайта пересоберутся через 2 минуты

$sum = implode('; ', $note);
echo 'veh-check: ' . $sum . "\n";
flock($lock, LOCK_UN);
if ($failed) { if (function_exists('vsBotReport')) vsBotReport($vsbCode, 'fail', 0, 1, null, mb_substr($sum, 0, 200)); exit(1); }   // 19-10: отчёт о сбое (было vsBotFail)
if (function_exists('vsBotReport')) vsBotReport($vsbCode, 'ok', ($imp && $imp[0] === 'ok' ? (int)$imp[2] + (int)$imp[3] : 0) + (int)(($R['fixed']['norm'] ?? 0) + ($R['fixed']['dup'] ?? 0) + ($R['fixed']['bad_code'] ?? 0)), 0, null, mb_substr($sum, 0, 200));   // 19-10: отчёт (было vsBotDone)
exit(0);
