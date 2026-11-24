<?php
/**
 * ВикСейл — пакет 72 «Путешествия». ГОСУДАРСТВЕННЫЕ РЕЕСТРЫ и ШТАМП «Проверено по гос. реестру» (19.10.2026, решение Игоря: штамп — не пустой звон).
 *
 * КАК ЗАКОННО И НАДЁЖНО: бот НЕ «парсит» страницы госсайтов и НЕ обходит капчи. Он берёт ОФИЦИАЛЬНЫЕ ВЫГРУЗКИ открытых данных (CSV/XML/ZIP), которые
 * ведомство само публикует для скачивания, кладёт их в локальную таблицу vs_travel_registry и сверяет компании ЛОКАЛЬНО (быстро, без запроса на каждую компанию).
 * Адрес выгрузки вносит Владелец в админке (vs_travel_cfg 'regsrc.<вид>'), разрешены только https и только хосты из VSTR_REG_HOSTS.
 * Где официальной выгрузки нет (или она не обновляется) — автоматической сверки НЕТ: Сторож ставит модератору задачу «сверить вручную по ссылке + документы».
 * Статус ИНН (ЕГРЮЛ/ЕГРИП): автоматически — только через законный источник (адаптер vsTravelInnStatusSite по договору с поставщиком данных,
 * или выгрузка открытых данных ФНС со списком действующих ИНН, вид 'egrul'); иначе модератор смотрит выписку (egrul.nalog.ru) и подтверждает вручную.
 *
 * ШТАМП (уровни): 'verified' — «Проверено по гос. реестру»; 'docs' — «Документы на проверке»; '' — ничего.
 * 'verified' = ВСЕ условия сразу (vstrVerifiedSql в VsTravel.php — единое правило для полосы, раздела, карточек):
 *   1) status='ok' (модератор одобрил анкету)  2) reg_ok=1 (запись найдена)  3) reg_match=1 (совпали номер + ИНН + название)
 *   4) inn_status='active' (компания действует) 5) docs_ok=1 (модератор подтвердил документы)  6) сверка не старше 35 дней
 *   7) туроператор: финобеспечение действует (fin_until ≥ сегодня)  8) нет открытой пометки Сторожа kind='registry'.
 * Подключать после VsTravel.php: require_once …/lib/travel/VsTravelRegistry.php;
 */
declare(strict_types=1);
// Functions below are registered at compile time; only a runtime constant can test prior initialization.
if (defined('VSTR_T_RG')) return;

const VSTR_T_RG = 'vs_travel_registry';
/** Только официальные хосты (выгрузки открытых данных). Адреса конкретных файлов — сверить на этапе 0 (ведомства их меняют). */
const VSTR_REG_HOSTS = ['tourism.gov.ru', 'www.tourism.gov.ru', 'economy.gov.ru', 'www.economy.gov.ru', 'rostransnadzor.gov.ru', 'www.rostransnadzor.gov.ru',
    'nalog.gov.ru', 'www.nalog.gov.ru', 'file.nalog.ru', 'data.gov.ru', 'opendata.mkrf.ru'];
const VSTR_REG_KINDS = ['rto' => 'Единый федеральный реестр туроператоров', 'agent' => 'Реестр турагентов', 'ksr' => 'Реестр классифицированных средств размещения',
    'bus' => 'Реестр лицензий на перевозки пассажиров автобусами', 'guide' => 'Реестр аттестованных гидов', 'egrul' => 'Действующие ИНН (открытые данные ФНС)'];

/** Нормализация названия для сравнения: без формы (ООО, ИП, АО…), кавычек, регистра, лишних пробелов; ё → е. */
function vstrNameNorm(string $s): string {
    $s = mb_strtolower(str_replace('ё', 'е', $s));
    $s = preg_replace('/\b(общество с ограниченной ответственностью|индивидуальный предприниматель|акционерное общество|публичное акционерное общество|ооо|ип|ао|пао|зао|оао|нко|ано)\b/u', ' ', $s) ?? $s;
    $s = preg_replace('/[«»"\'„“”.,()\-–—]+/u', ' ', $s) ?? $s;
    return trim(preg_replace('/\s+/u', ' ', $s) ?? $s);
}
/** Совпадение названий: равны после нормализации или одно целиком входит в другое (не короче 4 символов). */
function vstrNameMatch(string $a, string $b): bool {
    $a = vstrNameNorm($a); $b = vstrNameNorm($b);
    if ($a === '' || $b === '') return false;
    return $a === $b || (mb_strlen($a) >= 4 && mb_strlen($b) >= 4 && (str_contains($a, $b) || str_contains($b, $a)));
}
/** Сверка с ЛОКАЛЬНОЙ копией официальной выгрузки. null — выгрузка этого вида не загружена (тогда — вручную).
 *  found — номер есть и запись действует; match — совпали номер + ИНН + название; excluded — запись есть, но исключена/приостановлена. */
function vstrRegistryLocal(string $kind, string $no, string $inn, string $name): ?array {
    if (!isset(VSTR_REG_KINDS[$kind]) || $kind === 'egrul') return null;
    $loaded = (string)(vstrCfgAll()['reg_loaded.' . $kind] ?? '');
    if ($loaded === '' || strtotime($loaded) < time() - 14 * 86400) return null;                     // нет свежей выгрузки (старше 14 дней) — не автомат
    $no = mb_strtoupper(preg_replace('/\s+/u', '', $no) ?? $no);
    $r = vstrRow('SELECT reg_no, inn, name, status, valid_until, fin_no, fin_until FROM ' . VSTR_T_RG . ' WHERE kind = ? AND reg_no = ?', [$kind, $no]);
    if (!$r) return ['found' => false, 'match' => false, 'excluded' => false, 'why' => 'номер не найден в реестре'];
    $active = $r['status'] === 'active' && (!$r['valid_until'] || $r['valid_until'] >= gmdate('Y-m-d'));
    $innOk = $r['inn'] === '' || $r['inn'] === $inn;                                                  // в некоторых выгрузках ИНН нет — тогда сверяем название
    $nameOk = vstrNameMatch((string)$r['name'], $name);
    $why = []; if (!$active) $why[] = 'запись в реестре не действует'; if (!$innOk) $why[] = 'ИНН в реестре другой'; if (!$nameOk) $why[] = 'название отличается';
    return ['found' => $active && $innOk, 'match' => $active && $innOk && $nameOk && $r['inn'] !== '', 'excluded' => !$active, 'name' => (string)$r['name'],
        'fin_until' => $r['fin_until'], 'fin_no' => (string)($r['fin_no'] ?? ''), 'why' => $why ? implode(', ', $why) : 'совпало'];
}
/** Статус ИНН по выгрузке «действующие ИНН» (если загружена): 'active' или null (неизвестно — вручную). «closed» ставит только адаптер или модератор. */
function vstrInnLocal(string $inn): ?string {
    if ((string)(vstrCfgAll()['reg_loaded.egrul'] ?? '') === '') return null;
    return vstrVal('SELECT 1 FROM ' . VSTR_T_RG . " WHERE kind = 'egrul' AND inn = ? AND status = 'active' LIMIT 1", [$inn]) ? 'active' : null;
}

/** Скачать официальную выгрузку (если изменилась) и загрузить в vs_travel_registry. Только cron. Защита: https, белый список хостов, без редиректов,
 *  закреплённый IP (против подмены DNS), запрет внутренних адресов, лимит 300 МБ, тайм-аут 90 с. Возврат: число строк или причина пропуска. */
function vstrRegistryRefresh(string $kind): array {
    $url = (string)(vstrCfgAll()['regsrc.' . $kind] ?? '');
    if ($url === '') return ['skip' => 'нет адреса выгрузки'];
    $u = parse_url($url);
    if (($u['scheme'] ?? '') !== 'https' || !in_array(strtolower((string)($u['host'] ?? '')), VSTR_REG_HOSTS, true)) return ['skip' => 'адрес не из белого списка'];
    if ((isset($u['port']) && (int)$u['port'] !== 443) || isset($u['user']) || isset($u['pass'])) return ['skip' => 'адрес не из белого списка'];   // АУДИТ-3 19-10 — исправлено: только порт 443 (CURLOPT_RESOLVE закрепляет IP только для :443) и без логина в адресе
    $ips = @gethostbynamel((string)$u['host']) ?: [];
    if (!$ips) return ['skip' => 'DNS'];
    foreach ($ips as $ip) if (!filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE)) return ['skip' => 'внутренний адрес'];
    $dir = $_SERVER['DOCUMENT_ROOT'] . '/../data_private';                                             // АДАПТЕР: папка ВНЕ веб-корня
    if (!is_dir($dir)) @mkdir($dir, 0750, true);
    $tmp = $dir . '/reg_' . $kind . '.part'; $dst = $dir . '/reg_' . $kind . '.dat';
    $fh = fopen($tmp, 'wb'); if (!$fh) return ['skip' => 'нет записи на диск'];
    $since = is_file($dst) ? filemtime($dst) : 0; $size = 0;
    $ch = curl_init($url);
    curl_setopt_array($ch, [CURLOPT_FOLLOWLOCATION => false, CURLOPT_PROTOCOLS => CURLPROTO_HTTPS, CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_CONNECTTIMEOUT => 10, CURLOPT_TIMEOUT => 90, CURLOPT_RESOLVE => [$u['host'] . ':443:' . $ips[0]], CURLOPT_USERAGENT => 'ViksaleRegistry/1.0 (open data)',
        CURLOPT_TIMECONDITION => $since ? CURL_TIMECOND_IFMODSINCE : CURL_TIMECOND_NONE, CURLOPT_TIMEVALUE => $since,
        CURLOPT_WRITEFUNCTION => function ($c, $d) use ($fh, &$size) { $size += strlen($d); return $size > 314572800 ? 0 : fwrite($fh, $d); }]);
    $ok = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE); curl_close($ch); fclose($fh);
    if ($code === 304) { @unlink($tmp); vstrSetCfg('reg_loaded.' . $kind, gmdate('c'), null); return ['same' => 1]; }
    if (!$ok || $code !== 200 || $size < 1000) { @unlink($tmp); return ['skip' => 'скачать не удалось (HTTP ' . $code . ')']; }
    rename($tmp, $dst);
    $map = json_decode((string)(vstrCfgAll()['regmap.' . $kind] ?? ''), true) ?: [];            // какие колонки — заполняет Виктор по описанию набора данных
    return vstrRegistryImport($kind, $dst, $map);
}
/** Загрузка CSV в vs_travel_registry. $map: {"delim":";","enc":"cp1251","skip":1,"reg_no":0,"inn":1,"name":2,"status":3,"active_words":["действ"],
 *  "valid_until":4,"fin_no":5,"fin_until":6}. Пачками по 500. Защита от «обрезанного» файла: если строк меньше 70 % от прошлого — исключения НЕ проставляются. */
function vstrRegistryImport(string $kind, string $file, array $map): array {
    if (!isset($map['reg_no']) && $kind !== 'egrul') return ['skip' => 'нет разметки колонок (regmap)'];
    $fh = fopen($file, 'rb'); if (!$fh) return ['skip' => 'файл не открыт'];
    $d = (string)($map['delim'] ?? ';'); $enc = (string)($map['enc'] ?? 'utf-8'); $skip = (int)($map['skip'] ?? 1);
    $words = array_map('mb_strtolower', (array)($map['active_words'] ?? ['действ', 'включ']));
    $start = gmdate('Y-m-d H:i:s'); $n = 0; $batch = [];
    $col = fn(array $row, string $k) => isset($map[$k]) && isset($row[(int)$map[$k]]) ? trim((string)$row[(int)$map[$k]]) : '';
    $date = function (string $v): ?string { $t = $v !== '' ? strtotime(str_replace('.', '-', $v)) : false; return $t ? date('Y-m-d', $t) : null; };
    $flush = function () use (&$batch, $kind, $start) {
        if (!$batch) return;
        $ph = implode(',', array_fill(0, count($batch), '(?,?,?,?,?,?,?,?,?)'));
        vstrExec('INSERT INTO ' . VSTR_T_RG . " (kind, reg_no, inn, name, status, valid_until, fin_no, fin_until, loaded_at) VALUES $ph
            ON DUPLICATE KEY UPDATE inn = VALUES(inn), name = VALUES(name), status = VALUES(status), valid_until = VALUES(valid_until), fin_no = VALUES(fin_no), fin_until = VALUES(fin_until), loaded_at = VALUES(loaded_at)",
            array_merge(...array_map(fn($r) => array_merge([$kind], $r, [$start]), $batch)));
        $batch = [];
    };
    while (($row = fgetcsv($fh, 0, $d)) !== false) {
        if ($skip-- > 0) continue;
        if ($enc !== 'utf-8') $row = array_map(fn($v) => (string)mb_convert_encoding((string)$v, 'UTF-8', $enc), $row);
        $inn = preg_replace('/\D/', '', $col($row, 'inn')) ?? '';
        $no = $kind === 'egrul' ? $inn : mb_strtoupper(preg_replace('/\s+/u', '', $col($row, 'reg_no')) ?? '');
        if ($no === '' || mb_strlen($no) > 40) continue;
        $st = $col($row, 'status'); $active = $st === '' || (bool)array_filter($words, fn($w) => str_contains(mb_strtolower($st), $w));
        $batch[] = [$no, mb_substr($inn, 0, 12), mb_substr($col($row, 'name'), 0, 255), $active ? 'active' : 'excluded', $date($col($row, 'valid_until')),
            mb_substr($col($row, 'fin_no'), 0, 80) ?: null, $date($col($row, 'fin_until'))];
        $n++; if (count($batch) >= 500) $flush();
    }
    $flush(); fclose($fh);
    $prev = (int)(vstrCfgAll()['reg_rows.' . $kind] ?? 0);
    if ($prev === 0 || $n >= $prev * 0.7) {                                                            // полный файл — кого нет в нём, тот исключён
        vstrExec('UPDATE ' . VSTR_T_RG . " SET status = 'excluded' WHERE kind = ? AND loaded_at < ? AND status = 'active'", [$kind, $start]);
        vstrSetCfg('reg_rows.' . $kind, (string)$n, null); vstrSetCfg('reg_loaded.' . $kind, gmdate('c'), null);
    } else { vstrAlert('travel.registry_down', ['n' => $n, 'prev' => $prev]); return ['rows' => $n, 'warn' => 'файл короче 70 % прошлого — исключения не проставлены, сверка вручную']; }
    return ['rows' => $n];
}

/** Для модератора: каких условий штампа не хватает (по строке компании). Пустой список — штамп есть. */
function vstrStampWhy(array $c, bool $openFlag = false): array {
    $w = [];
    if ($c['status'] !== 'ok') $w[] = 'анкета не одобрена модератором';
    if ((int)$c['reg_ok'] !== 1) $w[] = 'запись в реестре не подтверждена';
    if ((int)($c['reg_match'] ?? 0) !== 1) $w[] = 'не совпали номер, ИНН и название с реестром (или сверено не полностью)';
    if (($c['inn_status'] ?? 'unknown') !== 'active') $w[] = ($c['inn_status'] ?? '') === 'closed' ? 'ИНН значится закрытым' : 'статус ИНН не подтверждён';
    if ((int)$c['docs_ok'] !== 1) $w[] = 'документы не подтверждены модератором';
    if (!$c['reg_checked_at'] || strtotime($c['reg_checked_at'] . ' UTC') < time() - 35 * 86400) $w[] = 'сверка старше 35 дней';
    if ($c['role'] === 'operator' && (!$c['fin_until'] || $c['fin_until'] < gmdate('Y-m-d'))) $w[] = 'финобеспечение туроператора не действует или не указано';
    if ($openFlag) $w[] = 'открыта пометка Сторожа реестров';
    return $w;
}
