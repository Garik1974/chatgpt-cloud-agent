<?php
/**
 * ВикСейл — пакет 64. ДОКУМЕНТЫ: распознавание (OCR), разбор выписки ЕГРН / СТС / ПТС / ЭПТС, электронная выписка XML, сверка и решение. v1.0, 17.10.2026
 * Распознавание — ТОЛЬКО российские сервисы (основной Yandex Vision OCR + запасные слоты VK Cloud Vision, Smart Engines, Content AI). Зарубежные для документов НЕ подключаются
 * (152-ФЗ: трансграничная передача ПДн из документов не нужна и не разрешена в этом пакете). Ключ вставляет Владелец в админке, хранится зашифрованным.
 * Минимизация перед отправкой: человек сам обрезает фото до нужной области (рамка в окне загрузки), сервер — пересохраняет без EXIF/геометок,
 * в оттенках серого, не больше 2000 px; в заголовке x-data-logging-enabled: false (сервис не сохраняет запросы у себя).
 * Полный распознанный текст НЕ сохраняется: из него берутся только нужные поля; ФИО/адрес/номера — в шифр до решения, остальное выбрасывается.
 */
declare(strict_types=1);
require_once __DIR__ . '/VsOwnerCore.php';
require_once __DIR__ . '/VsOwnerVault.php';
if (!function_exists('vs64Ocr')) {

/**
 * ПРОВАЙДЕРЫ РАСПОЗНАВАНИЯ (правка Игоря 17.10): несколько слотов с ключами, основной + запасной, у каждого — выключатель и описание.
 * Только российские. Зарубежные сервисы для документов НЕ подключаются (152-ФЗ: ПДн документа за границу не передаём).
 * [название, вид (cloud — облако по ключу | own — свой сервер в нашем контуре), поля ключа [подпись, проверка, где взять], описание]
 * Cloud.ru (Сбер): на 17.10.2026 открытого API распознавания документов по ключу не нашли — слот не делали; появится — добавить строку сюда.
 */
defined('VS64_OCR_PROVIDERS') || define('VS64_OCR_PROVIDERS', [
    'yandex' => ['Yandex Vision OCR (Yandex Cloud)', 'cloud', [
        'api_key' => ['API-ключ', '/^[A-Za-z0-9_\-]{20,120}$/', 'Консоль Yandex Cloud → Сервисные аккаунты → аккаунт с ролью ai.vision.user → «Создать API-ключ».'],
        'folder_id' => ['Идентификатор каталога', '/^[a-z0-9]{10,40}$/', 'Страница каталога в консоли Yandex Cloud, начинается с b1g.']],
        'Основной. Умеет шаблон СТС (две стороны) и обычный текст страниц (выписка ЕГРН). Серверы в РФ, журналирование запросов отключается заголовком.'],
    'vk' => ['VK Cloud Vision', 'cloud', [
        'oauth_token' => ['Токен доступа (client token)', '/^[A-Za-z0-9_\-.]{20,300}$/', 'Личный кабинет VK Cloud → «Vision» → «Подключить» → токен проекта (OAuth, провайдер mcs).']],
        'Запасной. Распознавание текста на изображениях (метод text/recognize). Серверы в РФ. Шаблона СТС нет — работает общий разбор текста.'],
    'smartengines' => ['Smart Engines (свой сервер)', 'own', [
        'url' => ['Адрес вашего сервера распознавания (https)', '#^https://[a-z0-9.\-]+(:\d+)?/[A-Za-z0-9/_\-.]*$#', 'Ставится на ваш VPS по договору с Smart Engines (Smart Document Engine, умеет СТС/ПТС). Адрес даёт Виктор после установки.'],
        'token' => ['Токен доступа к серверу', '/^[A-Za-z0-9_\-.]{24,200}$/', 'Задаётся при установке сервера (длинная случайная строка).']],
        'Самый закрытый вариант: распознавание у нас, документы третьим лицам не уходят. Платно по договору. Ответ сервера — JSON с полем text и полями документа.'],
    'contentai' => ['Content AI ContentReader Server (свой сервер)', 'own', [
        'url' => ['Адрес вашего сервера (https)', '#^https://[a-z0-9.\-]+(:\d+)?/[A-Za-z0-9/_\-.]*$#', 'ContentReader Server ставится на ваш сервер по лицензии Content AI. Адрес — после установки.'],
        'token' => ['Токен доступа к серверу', '/^[A-Za-z0-9_\-.]{24,200}$/', 'Задаётся при установке.']],
        'Российский OCR (бывшая российская команда ABBYY). Работает в нашем контуре. Нужен прокси-метод на сервере, отдающий JSON {text}.'],
]);
define('VS64_OCR_URL', 'https://ocr.api.cloud.yandex.net/ocr/v1/recognizeText');               // адреса облаков — константы (из админки не меняются)
define('VS64_OCR_ASYNC', 'https://ocr.api.cloud.yandex.net/ocr/v1/recognizeTextAsync');
define('VS64_OCR_GET', 'https://ocr.api.cloud.yandex.net/ocr/v1/getRecognition');
define('VS64_VK_URL', 'https://smarty.mail.ru/api/v1/text/recognize');

/* ---------------- ключи провайдеров ---------------- */
function vs64OcrKey(string $code = 'yandex'): ?array {
    if (!isset(VS64_OCR_PROVIDERS[$code])) return null;
    $blob = vs64Get('ocr.key.' . $code); if ($blob === null || $blob === '') return null;
    $k = vs64Dec(base64_decode($blob, true) ?: null);
    foreach (array_keys(VS64_OCR_PROVIDERS[$code][2]) as $f) if (empty($k[$f])) return null;
    return $k;
}
function vs64OcrKeySave(string $code, array $in, int $by): void {
    if (!isset(VS64_OCR_PROVIDERS[$code])) throw new VsOwnerFail('BAD_INPUT', 'Нет такого сервиса');
    $k = []; $mask = [];
    foreach (VS64_OCR_PROVIDERS[$code][2] as $f => [$label, $re]) {
        $v = trim((string)($in[$f] ?? ''));
        if (!preg_match($re, $v)) throw new VsOwnerFail('BAD_INPUT', '«' . $label . '» — неверный формат');
        $k[$f] = $v; $mask[] = $f === 'url' ? parse_url($v, PHP_URL_HOST) : '••••' . substr($v, -4);
    }
    vs64Set('ocr.key.' . $code, base64_encode(vs64Enc($k)), $by);
    vs64Set('ocr.mask.' . $code, implode(' · ', $mask), $by);
    vs64Set('ocr.fail.' . $code, '0', $by);
}
function vs64OcrOrder(): array {
    $p = (string)(vs64Get('ocr.primary') ?? 'yandex'); $b = (string)(vs64Get('ocr.backup') ?? '');
    $out = [];
    foreach ([$p, $b] as $c) if ($c !== '' && isset(VS64_OCR_PROVIDERS[$c]) && vs64Get('ocr.on.' . $c, $c === 'yandex' ? '1' : '0') === '1' && vs64OcrKey($c) && !in_array($c, $out, true)) $out[] = $c;
    return $out;
}

/* ---------------- подготовка (минимизация) ---------------- */
/** Байты документа → JPEG в оттенках серого ≤ 2000 px (из пикселей: EXIF/GPS не переносятся). PDF — как есть. */
function vs64OcrPrepare(string $bytes, string $type): array {
    if ($type === 'pdf') return ['PDF', $bytes];
    $src = @imagecreatefromstring($bytes); if (!$src) throw new VsOwnerFail('BAD_FILE', 'Файл не читается');
    $w0 = imagesx($src); $h0 = imagesy($src); $k = min(1, 2000 / max($w0, $h0));
    $w = max(1, (int)round($w0 * $k)); $h = max(1, (int)round($h0 * $k));
    $dst = imagecreatetruecolor($w, $h); imagecopyresampled($dst, $src, 0, 0, 0, 0, $w, $h, $w0, $h0); imagefilter($dst, IMG_FILTER_GRAYSCALE);
    ob_start(); imagejpeg($dst, null, 88); $bin = (string)ob_get_clean(); imagedestroy($src); imagedestroy($dst);
    return ['JPEG', $bin];
}

/* ---------------- вызов ---------------- */
function vs64Http(string $url, array $headers, $body, int $timeout): array {
    $ch = curl_init($url);
    curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => $timeout, CURLOPT_CONNECTTIMEOUT => 5, CURLOPT_HTTPHEADER => $headers,
        CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2, CURLOPT_FOLLOWLOCATION => false, CURLOPT_PROTOCOLS => CURLPROTO_HTTPS]);
    if ($body !== null) { curl_setopt($ch, CURLOPT_POST, true); curl_setopt($ch, CURLOPT_POSTFIELDS, $body); }
    $out = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE); $err = curl_errno($ch); curl_close($ch);
    if ($out === false || $err) throw new VsOwnerFail('DOWN', 'Сервис распознавания не отвечает');
    if ($code === 401 || $code === 403) throw new VsOwnerFail('KEY', 'Сервис не принял ключ (код ' . $code . ')');
    if ($code === 429) throw new VsOwnerFail('QUOTA', 'Сервис: превышен лимит запросов');
    if ($code >= 400) throw new VsOwnerFail('DOWN', 'Сервис распознавания: код ' . $code);
    return json_decode((string)$out, true) ?: [];
}
function vs64OcrBudget(): void {
    $day = (new DateTimeImmutable('now', new DateTimeZone('Europe/Moscow')))->format('Y-m-d');
    $n = (int)vs64Get('ocr.count.' . $day, '0');
    if ($n >= vs64Num('ocr_daily_limit')) throw new VsOwnerFail('LIMIT', 'Дневной лимит распознаваний исчерпан');
    vs64Set('ocr.count.' . $day, (string)($n + 1));
}
/** Собрать все строки text из ответа любого вида (VK, свой сервер). */
function vs64TextWalk($j, array &$acc, array &$ent): void {
    if (!is_array($j)) return;
    foreach ($j as $k => $v) {
        if (is_string($v) && in_array($k, ['text', 'fullText', 'value'], true)) $acc[] = $v;
        elseif ($k === 'fields' && is_array($v)) { foreach ($v as $fk => $fv) if (is_string($fv)) $ent[(string)$fk] = $fv; elseif (is_array($fv) && isset($fv['value'])) $ent[(string)$fk] = (string)$fv['value']; }
        elseif (is_array($v)) vs64TextWalk($v, $acc, $ent);
    }
}
/**
 * Распознать документ: основной сервис, при сбое — запасной. $model: page | vehicle-registration-front | vehicle-registration-back (шаблоны Yandex для СТС).
 * Возвращает ['text' => полный текст (ТОЛЬКО в памяти), 'entities' => [имя => текст], 'op' => id операции (многостраничный PDF у Yandex), 'provider' => код].
 */
function vs64Ocr(string $bytes, string $type, string $model = 'page', bool $multi = false): array {
    if (!vs64Flag('ocr')) throw new VsOwnerFail('OFF', 'Распознавание выключено');
    $order = vs64OcrOrder(); if (!$order) throw new VsOwnerFail('KEY', 'Нет включённого сервиса распознавания с ключом');
    vs64OcrBudget();
    [$mime, $bin] = vs64OcrPrepare($bytes, $type); unset($bytes);
    $last = null;
    foreach ($order as $code) {
        try { $r = vs64OcrCall($code, $mime, $bin, $model, $multi); vs64Set('ocr.fail.' . $code, '0'); $r['provider'] = $code; return $r; }
        catch (VsOwnerFail $e) { vs64OcrFail($code, $e); $last = $e; }
    }
    throw $last ?? new VsOwnerFail('DOWN', 'Сервис распознавания не отвечает');
}
function vs64OcrCall(string $code, string $mime, string $bin, string $model, bool $multi): array {
    $key = vs64OcrKey($code); if (!$key) throw new VsOwnerFail('KEY', 'Нет ключа');
    if ($code === 'yandex') {
        $h = ['Content-Type: application/json', 'Authorization: Api-Key ' . $key['api_key'], 'x-folder-id: ' . $key['folder_id'], 'x-data-logging-enabled: false'];
        $body = json_encode(['mimeType' => $mime, 'languageCodes' => ['ru', 'en'], 'model' => $model, 'content' => base64_encode($bin)]);
        if ($multi && $mime === 'PDF') { $j = vs64Http(VS64_OCR_ASYNC, $h, $body, 30); return ['text' => '', 'entities' => [], 'op' => (string)($j['id'] ?? '')]; }
        return vs64OcrRead([vs64Http(VS64_OCR_URL, $h, $body, 40)]);
    }
    if ($mime === 'PDF' && $code === 'vk') throw new VsOwnerFail('DOWN', 'VK Cloud Vision не принимает PDF — нужен основной сервис');
    $tmp = vs64TmpPlain($bin, $mime === 'PDF' ? 'pdf' : 'jpg');
    try {
        if ($code === 'vk') {
            $url = VS64_VK_URL . '?oauth_provider=mcs&oauth_token=' . rawurlencode($key['oauth_token']);
            $j = vs64Http($url, [], ['file' => new CURLFile($tmp, 'image/jpeg', 'file'), 'meta' => json_encode(['images' => [['name' => 'file']]])], 40);
        } else {
            $j = vs64Http($key['url'], ['Authorization: Bearer ' . $key['token']], ['file' => new CURLFile($tmp, $mime === 'PDF' ? 'application/pdf' : 'image/jpeg', 'doc'), 'model' => $model], 60);
        }
    } finally { @unlink($tmp); }
    $acc = []; $ent = []; vs64TextWalk($j, $acc, $ent);
    return ['text' => mb_substr(implode("\n", $acc), 0, 60000), 'entities' => $ent, 'op' => ''];
}
/** Многостраничный PDF (Yandex, асинхронно): null — ещё не готово. */
function vs64OcrFetch(string $op): ?array {
    if (!preg_match('/^[A-Za-z0-9_\-]{6,80}$/', $op)) throw new VsOwnerFail('BAD_INPUT');
    $key = vs64OcrKey('yandex'); if (!$key) throw new VsOwnerFail('KEY', 'Нет ключа распознавания');
    $ch = curl_init(VS64_OCR_GET . '?operationId=' . rawurlencode($op));
    curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 30, CURLOPT_HTTPHEADER => ['Authorization: Api-Key ' . $key['api_key'], 'x-folder-id: ' . $key['folder_id'], 'x-data-logging-enabled: false'],
        CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2, CURLOPT_PROTOCOLS => CURLPROTO_HTTPS]);
    $out = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE); curl_close($ch);
    if ($code === 404) return null;
    if ($out === false || $code >= 400) { $e = new VsOwnerFail('DOWN', 'Сервис распознавания: код ' . $code); vs64OcrFail('yandex', $e); throw $e; }
    $pages = [];
    foreach (preg_split('/\r?\n/', (string)$out) as $line) { $line = trim($line); if ($line !== '') { $x = json_decode($line, true); if (is_array($x)) $pages[] = $x; } }
    return vs64OcrRead($pages);
}
function vs64OcrRead(array $answers): array {
    $text = ''; $ent = [];
    foreach ($answers as $j) {
        $a = $j['result']['textAnnotation'] ?? ($j['textAnnotation'] ?? []);
        $text .= ((string)($a['fullText'] ?? '')) . "\n";
        foreach (($a['entities'] ?? []) as $e) if (!empty($e['name'])) $ent[(string)$e['name']] = trim((string)($e['text'] ?? ''));
    }
    return ['text' => mb_substr($text, 0, 60000), 'entities' => $ent, 'op' => ''];
}
function vs64OcrFail(string $code, VsOwnerFail $e): void {
    $n = (int)vs64Get('ocr.fail.' . $code, '0') + 1; vs64Set('ocr.fail.' . $code, (string)$n);
    $name = VS64_OCR_PROVIDERS[$code][0] ?? $code;
    if ($e->reason === 'KEY') vs64Alert('ocr_key_bad', ['err' => $name . ': ' . $e->getMessage()]);
    elseif ($n === 3) vs64Alert('ocr_down', ['n' => $n, 'err' => $name . ': ' . $e->getMessage()]);
}

/* ---------------- разбор: выписка ЕГРН (текст) ---------------- */
function vs64Dates(string $s): array {
    $mon = ['января' => 1, 'февраля' => 2, 'марта' => 3, 'апреля' => 4, 'мая' => 5, 'июня' => 6, 'июля' => 7, 'августа' => 8, 'сентября' => 9, 'октября' => 10, 'ноября' => 11, 'декабря' => 12];
    $out = [];
    if (preg_match_all('/\b(\d{2})\.(\d{2})\.(\d{4})\b/u', $s, $m, PREG_SET_ORDER)) foreach ($m as $x) if (checkdate((int)$x[2], (int)$x[1], (int)$x[3])) $out[] = sprintf('%04d-%02d-%02d', $x[3], $x[2], $x[1]);
    if (preg_match_all('/«?(\d{1,2})»?\s+(' . implode('|', array_keys($mon)) . ')\s+(\d{4})/u', mb_strtolower($s), $m, PREG_SET_ORDER)) foreach ($m as $x) if (checkdate($mon[$x[2]], (int)$x[1], (int)$x[3])) $out[] = sprintf('%04d-%02d-%02d', $x[3], $mon[$x[2]], $x[1]);
    return $out;
}
function vs64ParseEgrn(string $t): array {
    $F = ['doc' => false, 'cad' => '', 'address' => '', 'area' => null, 'holders' => [], 'right' => '', 'date' => null, 'more_rights' => false];
    $low = mb_strtolower($t);
    $F['doc'] = str_contains($low, 'единого государственного реестра недвижимости') || str_contains($low, 'выписка из егрн');
    if (preg_match('/кадастровый\s+номер[^\d\n]{0,20}(\d{2}\s*:\s*\d{2}\s*:\s*\d{6,7}\s*:\s*\d{1,6})/u', $low, $m)) $F['cad'] = vs64CadNorm($m[1]);
    if (preg_match('/(?:^|\n)\s*(?:адрес|местоположение)[^:\n]{0,40}:?\s*([^\n]{8,220})/u', $t, $m)) $F['address'] = trim($m[1]);
    if (preg_match('/площадь[^\d\n]{0,30}(\d{1,6}(?:[.,]\d{1,2})?)/u', $low, $m)) $F['area'] = (float)str_replace(',', '.', $m[1]);
    if (preg_match('/правообладател[^\n:]*:?\s*(.{0,700})/us', $t, $m)) {
        if (preg_match_all('/([А-ЯЁ][а-яё\-]+)\s+([А-ЯЁ][а-яё\-]+)(?:\s+([А-ЯЁ][а-яё\-]+(?:вич|вна|ична|оглы|кызы)))?/u', $m[1], $hh, PREG_SET_ORDER))
            foreach (array_slice($hh, 0, 6) as $x) $F['holders'][] = trim($x[1] . ' ' . $x[2] . ' ' . ($x[3] ?? ''));
    }
    if (preg_match('/(общая\s+долевая\s+собственность|общая\s+совместная\s+собственность|собственность|аренда|доверительное\s+управление|хозяйственное\s+ведение|оперативное\s+управление)/u', $low, $m)) $F['right'] = $m[1];
    $F['more_rights'] = (bool)preg_match('/(ипотека|арест|запрещени|обременени[ея]\s*:?\s*(?!не\s+зарегистр))/u', $low);
    $head = implode("\n", array_slice(preg_split('/\n/', $t), 0, 40));
    $ds = vs64Dates($head) ?: vs64Dates($t);
    $today = gmdate('Y-m-d'); $ok = array_filter($ds, fn($d) => $d <= $today);
    $F['date'] = $ok ? max($ok) : ($ds ? max($ds) : null);                           // дата формирования — самая поздняя в шапке
    return $F;
}
/** Электронная выписка XML (Росреестр). Без внешних сущностей (XXE): DOCTYPE/ENTITY — отказ. */
function vs64ParseEgrnXml(string $xml): array {
    if (strlen($xml) > 3 * 1048576 || preg_match('/<!DOCTYPE|<!ENTITY/i', $xml)) throw new VsOwnerFail('BAD_FILE', 'Файл не похож на выписку');
    $d = new DOMDocument(); $prev = libxml_use_internal_errors(true);
    $ok = $d->loadXML($xml, LIBXML_NONET | LIBXML_NOBLANKS | LIBXML_COMPACT); libxml_clear_errors(); libxml_use_internal_errors($prev);
    if (!$ok) throw new VsOwnerFail('BAD_FILE', 'Файл XML повреждён');
    $x = new DOMXPath($d);
    $one = function (string $tag) use ($x): string { $n = $x->query('//*[local-name()="' . $tag . '"]'); return $n && $n->length ? trim((string)$n->item(0)->textContent) : ''; };
    $F = ['doc' => true, 'cad' => vs64CadNorm($one('cad_number')), 'address' => $one('readable_address'), 'area' => null, 'holders' => [], 'right' => mb_strtolower($one('right_type')), 'date' => null, 'more_rights' => false];
    $a = $one('area'); if ($a !== '' && preg_match('/(\d+(?:[.,]\d+)?)/', $a, $m)) $F['area'] = (float)str_replace(',', '.', $m[1]);
    foreach ($x->query('//*[local-name()="individual"]') ?: [] as $ind) {
        $p = [];
        foreach (['surname', 'name', 'patronymic'] as $t) { $n = $x->query('.//*[local-name()="' . $t . '"]', $ind); if ($n && $n->length) $p[] = trim((string)$n->item(0)->textContent); }
        if (count($p) >= 2) $F['holders'][] = implode(' ', $p);
        if (count($F['holders']) >= 6) break;
    }
    $df = $one('date_formation'); if (preg_match('/^(\d{4}-\d{2}-\d{2})/', $df, $m)) $F['date'] = $m[1];
    $F['more_rights'] = $x->query('//*[local-name()="restrict_record"]')->length > 0;
    if ($F['cad'] === '' && !$F['holders']) $F['doc'] = false;
    return $F;
}
/** Проверка электронной подписи (ОПЦИЯ, флаг egrn_sig). На хостинге «только PHP» ГОСТ-подписи не проверить — нужен свой VPS со службой проверки
 *  (OpenSSL + gost-engine: openssl cms -verify) по адресу VS_GOST_VERIFY_URL (https) и токену VS_GOST_VERIFY_TOKEN. Нет службы — 'unknown'. */
function vs64SigVerify(string $xmlBytes, string $sigBytes): string {
    $url = (string)getenv('VS_GOST_VERIFY_URL'); $tok = (string)getenv('VS_GOST_VERIFY_TOKEN');
    if (!vs64Flag('egrn_sig') || !preg_match('#^https://[a-z0-9.\-]+(:\d+)?/[A-Za-z0-9/_\-]*$#', $url) || strlen($tok) < 24) return 'unknown';
    $xmlAbs = vs64TmpPlain($xmlBytes, 'xml'); $sigAbs = vs64TmpPlain($sigBytes, 'sig');
    try {
        $ch = curl_init($url);
        curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 30, CURLOPT_POST => true, CURLOPT_PROTOCOLS => CURLPROTO_HTTPS,
            CURLOPT_HTTPHEADER => ['Authorization: Bearer ' . $tok], CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2,
            CURLOPT_POSTFIELDS => ['doc' => new CURLFile($xmlAbs, 'application/xml', 'doc.xml'), 'sig' => new CURLFile($sigAbs, 'application/octet-stream', 'doc.sig')]]);
        $out = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE); curl_close($ch);
        if ($out === false || $code !== 200) return 'unknown';
        $j = json_decode((string)$out, true);
        return !empty($j['valid']) ? 'ok' : (isset($j['valid']) ? 'bad' : 'unknown');
    } catch (Throwable $e) { error_log('owner64 sig: ' . get_class($e)); return 'unknown'; }
    finally { @unlink($xmlAbs); @unlink($sigAbs); }
}

/* ---------------- разбор: СТС / ПТС / ЭПТС ---------------- */
define('VS64_MAKES', ['ЛАДА' => 'LADA', 'ВАЗ' => 'LADA', 'LADA' => 'LADA', 'ТОЙОТА' => 'TOYOTA', 'КИА' => 'KIA', 'ХЕНДЭ' => 'HYUNDAI', 'ХЕНДАЙ' => 'HYUNDAI', 'ХУНДАЙ' => 'HYUNDAI',
    'ФОЛЬКСВАГЕН' => 'VOLKSWAGEN', 'РЕНО' => 'RENAULT', 'ШКОДА' => 'SKODA', 'НИССАН' => 'NISSAN', 'МИЦУБИСИ' => 'MITSUBISHI', 'МИТСУБИСИ' => 'MITSUBISHI', 'БМВ' => 'BMW',
    'МЕРСЕДЕС-БЕНЦ' => 'MERCEDES-BENZ', 'МЕРСЕДЕС' => 'MERCEDES-BENZ', 'АУДИ' => 'AUDI', 'ФОРД' => 'FORD', 'ШЕВРОЛЕ' => 'CHEVROLET', 'МАЗДА' => 'MAZDA', 'ХОНДА' => 'HONDA',
    'ЛЕКСУС' => 'LEXUS', 'ЧЕРИ' => 'CHERY', 'ХАВАЛ' => 'HAVAL', 'ДЖИЛИ' => 'GEELY', 'СУБАРУ' => 'SUBARU', 'СУЗУКИ' => 'SUZUKI', 'ВОЛЬВО' => 'VOLVO', 'ПЕЖО' => 'PEUGEOT',
    'СИТРОЕН' => 'CITROEN', 'ОПЕЛЬ' => 'OPEL', 'ИНФИНИТИ' => 'INFINITI', 'ПОРШЕ' => 'PORSCHE', 'ЛЕНД' => 'LAND ROVER', 'ДЭУ' => 'DAEWOO', 'ДАТСУН' => 'DATSUN', 'ЧАНГАН' => 'CHANGAN',
    'ГАЗ' => 'ГАЗ', 'УАЗ' => 'УАЗ', 'КАМАЗ' => 'КАМАЗ', 'МАЗ' => 'МАЗ']);
/** Марка к одному написанию (латиница, как в каталоге 37). АДАПТЕР: если есть справочник каталога — vsCatalogMakeNorm(). */
function vs64MakeNorm(string $s): string {
    $s = vs64Up($s); if ($s === '') return '';
    if (function_exists('vsCatalogMakeNorm')) { $c = (string)vsCatalogMakeNorm($s); if ($c !== '') return $c; }
    foreach (VS64_MAKES as $k => $v) if (str_starts_with($s, $k)) return $v;
    return explode(' ', $s)[0];
}
/** Значение после подписи: на той же строке или на следующей. */
function vs64After(array $lines, string $re): string {
    foreach ($lines as $i => $l) {
        if (preg_match('/' . $re . '\s*[:.]?\s*(.*)$/iu', $l, $m)) { $v = trim($m[1]); if ($v === '' && isset($lines[$i + 1])) $v = trim($lines[$i + 1]); return $v; }
    }
    return '';
}
function vs64ParseVehicle(string $t, array $ent): array {
    $L = array_values(array_filter(array_map('trim', preg_split('/\n/', $t)), fn($x) => $x !== ''));
    $low = mb_strtolower($t);
    $e = fn(array $names) => (string)(array_values(array_intersect_key($ent, array_flip($names)))[0] ?? '');   // поля шаблона сервиса (имена сверить с документацией на дату подключения)
    $F = ['doc' => false, 'doc_kind' => '', 'vin' => '', 'plate' => '', 'make' => '', 'model' => '', 'year' => null, 'color' => '', 'body' => '', 'category' => '', 'power_kw' => null, 'power_hp' => null,
        'engine_cc' => null, 'eco' => '', 'mass' => null, 'owner' => ''];
    $F['doc_kind'] = str_contains($low, 'электронного паспорта') ? 'epts' : (str_contains($low, 'паспорт транспортного средства') && !str_contains($low, 'свидетельство') ? 'pts' : 'sts');
    $vin = $e(['vin', 'stsfront_vin_number']) ?: vs64After($L, '(?:идентификационный\s+номер|vin)\s*(?:\(vin\))?');
    if (preg_match('/([A-HJ-NPR-Z0-9АВЕКМНОРСТХУ]{17})/u', vs64VinNorm($vin), $m)) $F['vin'] = vs64VinNorm($m[1]);
    $pl = $e(['car_number', 'stsfront_car_number']) ?: vs64After($L, 'регистрационный\s+знак');
    $F['plate'] = vs64PlateNorm($pl); if (!vs64PlateOk($F['plate'])) $F['plate'] = '';
    $mm = $e(['car_brand', 'stsfront_car_brand']) . ' ' . $e(['car_model', 'stsfront_car_model']);
    if (trim($mm) === '') $mm = vs64After($L, 'марка\s*,?\s*модель');
    $mm = vs64Up($mm); $F['make'] = vs64MakeNorm($mm);
    $parts = explode(' ', $mm); $F['model'] = trim(implode(' ', array_slice($parts, $F['make'] === 'MERCEDES-BENZ' && ($parts[1] ?? '') === 'БЕНЦ' ? 2 : 1)));
    $y = $e(['car_year', 'stsfront_car_year']) ?: vs64After($L, 'год\s+выпуска(?:\s+тс)?');
    if (preg_match('/\b(19[5-9]\d|20[0-4]\d)\b/', $y, $m)) $F['year'] = (int)$m[1];
    $F['color'] = mb_substr(vs64Up($e(['car_color', 'stsfront_car_color']) ?: vs64After($L, 'цвет(?:\s+кузова)?')), 0, 40);
    $F['body'] = mb_substr(vs64Up(vs64After($L, 'тип\s+(?:тс|транспортного\s+средства)')), 0, 40);
    if (preg_match('/категория[^\n]{0,20}?\b([ABCDEM]1?|[ABCDE]E)\b/u', $t, $m)) $F['category'] = $m[1];
    $pw = vs64After($L, 'мощность\s+двигателя');
    if (preg_match('/(\d{2,4}(?:[.,]\d)?)\s*\/\s*(\d{2,4}(?:[.,]\d)?)/', $pw, $m)) { $F['power_kw'] = (int)round((float)str_replace(',', '.', $m[1])); $F['power_hp'] = (int)round((float)str_replace(',', '.', $m[2])); }
    if (preg_match('/рабочий\s+объ[её]м[^\d\n]{0,30}(\d{3,5})/u', $low, $m)) $F['engine_cc'] = (int)$m[1];
    $F['eco'] = mb_substr(vs64Up(vs64After($L, 'экологический\s+класс')), 0, 12);
    if (preg_match('/разреш[её]нная\s+max\s+масса[^\d\n]{0,20}(\d{3,6})/u', $low, $m)) $F['mass'] = (int)$m[1];
    $ow = $e(['owner_name', 'stsback_owner_name']) ?: vs64After($L, '(?:собственник\s*\(владелец\)|наименование\s*\(ф\.?\s*и\.?\s*о\.?\)\s*собственника|собственник)');
    if (preg_match('/^([А-ЯЁA-Z\-]+\s+[А-ЯЁA-Z\-]+(?:\s+[А-ЯЁA-Z\-]+)?)/u', vs64Up($ow), $m)) $F['owner'] = $m[1];
    $F['doc'] = $F['vin'] !== '' || ($F['make'] !== '' && $F['year'] !== null);
    return $F;                                                                         // адрес собственника и «особые отметки» не разбираются и не сохраняются
}

/* ---------------- сверка ---------------- */
function vs64Lev(string $a, string $b): int {                                         // посимвольно для кириллицы
    $a = preg_split('//u', $a, -1, PREG_SPLIT_NO_EMPTY); $b = preg_split('//u', $b, -1, PREG_SPLIT_NO_EMPTY);
    $n = count($a); $m = count($b); if (!$n) return $m; if (!$m) return $n;
    $p = range(0, $m);
    for ($i = 1; $i <= $n; $i++) { $c = [$i]; for ($j = 1; $j <= $m; $j++) $c[$j] = min($p[$j] + 1, $c[$j - 1] + 1, $p[$j - 1] + ($a[$i - 1] === $b[$j - 1] ? 0 : 1)); $p = $c; }
    return $p[$m];
}
/** ФИО документа vs профиль: ok — фамилия и имя совпали (отчество, если есть с двух сторон, тоже); typo — опечатка распознавания; bad — другой человек. */
function vs64FioCmp(string $doc, string $profile): string {
    $d = vs64FioParts($doc); $p = vs64FioParts($profile);
    if (count($d) < 2 || count($p) < 2) return 'unk';
    $typo = false;
    foreach ([0, 1, 2] as $i) {
        if (!isset($d[$i]) || !isset($p[$i])) { if ($i < 2) return 'unk'; continue; }
        if ($d[$i] === $p[$i]) continue;
        if (mb_strlen($d[$i]) <= 2 || mb_strlen($p[$i]) <= 2) { if (mb_substr($d[$i], 0, 1) === mb_substr($p[$i], 0, 1)) continue; return 'bad'; }   // инициалы
        if (vs64Lev($d[$i], $p[$i]) <= 1) { $typo = true; continue; }
        return 'bad';
    }
    return $typo ? 'typo' : 'ok';
}
function vs64AddrTokens(string $a): array {
    $a = vs64Up($a);
    $a = preg_replace('/\b(РОССИЙСКАЯ ФЕДЕРАЦИЯ|РОССИЯ|Г|ГОРОД|УЛ|УЛИЦА|Д|ДОМ|КВ|КВАРТИРА|ПР-Т|ПРОСПЕКТ|ПЕР|ПЕРЕУЛОК|КОРП|КОРПУС|СТР|СТРОЕНИЕ|ОБЛ|ОБЛАСТЬ|Р-Н|РАЙОН|ПОМ|ПОМЕЩЕНИЕ|ВН\.ТЕР\.Г|МУНИЦИПАЛЬНЫЙ ОКРУГ)\b\.?/u', ' ', $a) ?? '';
    return array_values(array_filter(preg_split('/[\s,.;]+/u', $a), fn($x) => mb_strlen($x) >= 1));
}
/** Адрес: номер дома и название улицы из объявления должны встретиться в адресе выписки. */
function vs64AddrCmp(string $doc, string $ad): string {
    if (trim($doc) === '' || trim($ad) === '') return 'unk';
    $D = vs64AddrTokens($doc); $A = vs64AddrTokens($ad);
    $nums = array_filter($A, fn($x) => preg_match('/^\d+[А-ЯA-Z]?$/u', $x)); $words = array_filter($A, fn($x) => mb_strlen($x) >= 4 && !preg_match('/\d/', $x));
    if (!$nums || !$words) return 'unk';
    $hitN = count(array_intersect($nums, $D)); $hitW = count(array_intersect($words, $D));
    return ($hitN >= 1 && $hitW >= 1) ? 'ok' : (($hitN || $hitW) ? 'unk' : 'bad');
}
/** Модели «КАМРИ» и «CAMRY» — одно: сравниваем латинской транслитерацией без гласных-различий. */
function vs64Lat(string $s): string {
    $s = vs64Up($s);
    $s = strtr($s, ['А' => 'A', 'Б' => 'B', 'В' => 'V', 'Г' => 'G', 'Д' => 'D', 'Е' => 'E', 'Ж' => 'ZH', 'З' => 'Z', 'И' => 'I', 'Й' => 'Y', 'К' => 'K', 'Л' => 'L', 'М' => 'M', 'Н' => 'N', 'О' => 'O', 'П' => 'P', 'Р' => 'R', 'С' => 'S', 'Т' => 'T', 'У' => 'U', 'Ф' => 'F', 'Х' => 'H', 'Ц' => 'C', 'Ч' => 'CH', 'Ш' => 'SH', 'Щ' => 'SH', 'Ъ' => '', 'Ы' => 'Y', 'Ь' => '', 'Э' => 'E', 'Ю' => 'YU', 'Я' => 'YA']);
    $s = preg_replace('/[^A-Z0-9]/', '', $s) ?? '';
    return preg_replace('/[AEIOUY]/', '', str_replace(['KS', 'X', 'C', 'Q', 'W', 'PH'], ['X', 'X', 'K', 'K', 'V', 'F'], $s)) ?? '';
}
function vs64TextCmp(string $a, string $b): string { if ($a === '' || $b === '') return 'unk'; $x = vs64Lat($a); $y = vs64Lat($b); return ($x === $y || ($x !== '' && $y !== '' && (str_contains($x, $y) || str_contains($y, $x)))) ? 'ok' : 'bad'; }

/**
 * Сверка распознанного с профилем и объявлением → ['rows' => [...], 'score' => 0..100, 'decision' => approve|review|reject, 'reason' => код, 'flags' => [...]].
 * Решение «reject» бот ставит САМ только в очевидных случаях (старая выписка, не тот документ). Всё спорное — модератору.
 */
function vs64Match(string $kind, array $F, array $user, ?array $ad, int $checkId, int $uid): array {
    $R = []; $flags = [];
    $row = function (string $f, string $res, string $src = '', string $adv = '', string $why = '') use (&$R) { $R[] = ['f' => $f, 'res' => $res, 'src' => $src, 'ad' => $adv, 'why' => $why]; return $res; };
    if (empty($F['doc'])) { $row('doc', 'bad', '', '', 'не похоже на нужный документ'); return ['rows' => $R, 'score' => 0, 'decision' => 'reject', 'reason' => 'wrong_doc', 'flags' => ['wrong_doc']]; }
    $row('doc', 'ok', $kind === 'realty' ? 'выписка ЕГРН' : strtoupper((string)($F['doc_kind'] ?? 'sts')));
    $hard = [];
    if ($kind === 'realty') {
        $max = vs64Num('egrn_max_days'); $d = $F['date'] ?? null;
        if (!$d) $hard[] = $row('date', 'unk', '', '', 'дата выписки не найдена');
        else {
            $age = (int)floor((time() - strtotime($d . ' 00:00:00 UTC')) / 86400);
            if ($age < -1) { $flags[] = 'date_future'; $hard[] = $row('date', 'bad', vs64Msk($d . ' 12:00:00', 'd.m.Y'), '', 'дата в будущем — признак подделки'); }
            elseif ($age > $max) return ['rows' => array_merge($R, [['f' => 'date', 'res' => 'bad', 'src' => vs64Msk($d . ' 12:00:00', 'd.m.Y'), 'ad' => '', 'why' => 'старше ' . $max . ' дней']]), 'score' => 10, 'decision' => 'reject', 'reason' => 'old_extract', 'flags' => ['old_extract']];
            else $row('date', 'ok', vs64Msk($d . ' 12:00:00', 'd.m.Y'), '', $age . ' дн.');
        }
        $right = (string)($F['right'] ?? '');
        $hard[] = $row('right', $right === '' ? 'unk' : (str_contains($right, 'собственность') ? 'ok' : 'bad'), $right ?: '—');
        if (!empty($F['more_rights'])) $flags[] = 'encumbrance';                       // ипотека/арест — сообщаем модератору, значок не мешает
        $best = 'bad'; foreach (($F['holders'] ?? []) as $hld) { $c = vs64FioCmp($hld, $user['fio']); if ($c === 'ok') { $best = 'ok'; break; } if ($c === 'typo' || ($c === 'unk' && $best === 'bad')) $best = $c; }
        if (!($F['holders'] ?? [])) $best = 'unk';
        if ($best === 'typo') $flags[] = 'fio_typo';
        $hard[] = $row('fio', $best === 'typo' ? 'unk' : $best, ($F['holders'] ?? []) ? vs64FioMask($F['holders'][0]) . (count($F['holders']) > 1 ? ' и ещё ' . (count($F['holders']) - 1) : '') : '—', vs64FioMask($user['fio']));
        if ($ad) {
            $cadOk = vs64CadOk((string)$F['cad']);
            if (!$cadOk) $row('cad', 'unk', '', '', 'кадастровый номер не прочитан');
            elseif ($ad['cad'] !== '') $hard[] = $row('cad', $ad['cad'] === $F['cad'] ? 'ok' : 'bad', vs64CadMask($F['cad']), vs64CadMask($ad['cad']));
            else $row('cad', 'ok', vs64CadMask($F['cad']), '—', 'в объявлении не указан');
            $ar = $F['area'] ?? null;
            $hard[] = $row('area', ($ar === null || $ad['area'] === null) ? 'unk' : (abs($ar - $ad['area']) <= max(0.5, $ad['area'] * 0.01) ? 'ok' : 'bad'), $ar === null ? '—' : str_replace('.', ',', (string)$ar) . ' м²', $ad['area'] === null ? '—' : str_replace('.', ',', (string)$ad['area']) . ' м²');
            $hard[] = $row('address', vs64AddrCmp((string)$F['address'], $ad['address']), $F['address'] !== '' ? 'есть' : '—', $ad['address'] !== '' ? 'есть' : '—');
        }
        $obj = vs64CadOk((string)$F['cad']) ? vs64Hmac('cad', $F['cad']) : null;
    } else {
        $hard[] = $row('fio', $F['owner'] === '' ? 'unk' : (($c = vs64FioCmp($F['owner'], $user['fio'])) === 'typo' ? 'unk' : $c), $F['owner'] !== '' ? vs64FioMask($F['owner']) : '—', vs64FioMask($user['fio']));
        if (($c ?? '') === 'typo') $flags[] = 'fio_typo';
        $vinOk = vs64VinOk((string)$F['vin']);
        if ($ad) {
            $hard[] = $row('vin', !$vinOk || $ad['vin'] === '' ? 'unk' : ($ad['vin'] === $F['vin'] ? 'ok' : 'bad'), $vinOk ? vs64VinMask($F['vin']) : '—', $ad['vin'] !== '' ? vs64VinMask($ad['vin']) : '—');
            $hard[] = $row('make', vs64TextCmp($F['make'], vs64MakeNorm($ad['make'])), $F['make'] ?: '—', $ad['make'] ?: '—');
            $row('model', vs64TextCmp($F['model'], $ad['model']), $F['model'] ?: '—', $ad['model'] ?: '—');
            $hard[] = $row('year', ($F['year'] === null || $ad['year'] === null) ? 'unk' : ($F['year'] === $ad['year'] ? 'ok' : 'bad'), $F['year'] ? (string)$F['year'] : '—', $ad['year'] ? (string)$ad['year'] : '—');
            $row('color', vs64TextCmp($F['color'], $ad['color']), $F['color'] ?: '—', $ad['color'] ?: '—', 'для сведения');
        }
        $obj = $vinOk ? vs64Hmac('vin', $F['vin']) : null;
        if ($F['year'] && ($F['year'] > (int)gmdate('Y') + 1)) $flags[] = 'year_future';
    }
    if ($obj && vs64Flag('dup_guard')) {
        $other = (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_checks c JOIN vs_owner64_badges b ON b.check_id = c.id AND b.active = 1 WHERE c.obj_hmac = ? AND c.user_id <> ? AND c.status = 'approved'", [$obj, $uid])->fetchColumn();
        if ($other > 0) { $flags[] = 'dup_object'; $hard[] = $row('dup', 'bad', '', '', 'объект уже подтверждён другим аккаунтом'); vs64Alert('dup_object', ['kind' => $kind === 'realty' ? 'недвижимость' : 'автомобиль', 'item' => 'проверка №' . $checkId]); }
    }
    $ok = count(array_filter($R, fn($r) => $r['res'] === 'ok')); $score = (int)round($ok * 100 / max(1, count($R)));
    $bad = in_array('bad', $hard, true); $unk = in_array('unk', $hard, true);
    $susp = (bool)array_intersect($flags, ['date_future', 'year_future']);
    $decision = (!$bad && !$unk && !$susp && !in_array('fio_typo', $flags, true)) ? 'approve' : 'review';
    $reason = $decision === 'approve' ? 'ok' : (in_array('dup_object', $flags, true) ? 'dup_object' : ($susp ? 'suspect' : (vs64RowRes($R, 'fio') === 'bad' ? 'fio_mismatch' : ($kind === 'realty' && vs64RowRes($R, 'right') === 'bad' ? 'not_owner_right' : ($bad ? 'ad_mismatch' : 'unreadable')))));
    return ['rows' => $R, 'score' => $score, 'decision' => $decision, 'reason' => $reason, 'flags' => $flags, 'obj' => $obj];
}
function vs64RowRes(array $R, string $f): string { foreach ($R as $r) if ($r['f'] === $f) return $r['res']; return ''; }

/** Только данные МАШИНЫ в свою базу (без ФИО, без госномера, VIN — отпечаток и первые 11 знаков). */
function vs64RegistrySave(array $F, string $source): void {
    if (!vs64Flag('registry') || !vs64VinOk((string)$F['vin'])) return;
    vs64Q('INSERT INTO vs_vehicle_registry (vin_hmac, vin_prefix, make, model, year, body, category, color, power_hp, power_kw, engine_cc, eco_class, max_mass_kg, region_code, source, seen_count, first_seen, last_seen)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, UTC_TIMESTAMP(), UTC_TIMESTAMP())
           ON DUPLICATE KEY UPDATE seen_count = seen_count + 1, last_seen = UTC_TIMESTAMP(), color = IF(VALUES(color) <> \'\', VALUES(color), color),
             make = IF(fixed_by IS NULL AND VALUES(make) <> \'\', VALUES(make), make), model = IF(fixed_by IS NULL AND VALUES(model) <> \'\', VALUES(model), model)',
        [vs64Hmac('vin', $F['vin']), substr($F['vin'], 0, 11), mb_substr((string)$F['make'], 0, 60), mb_substr((string)$F['model'], 0, 80), $F['year'], mb_substr((string)$F['body'], 0, 40), (string)$F['category'],
         mb_substr((string)$F['color'], 0, 40), $F['power_hp'], $F['power_kw'], $F['engine_cc'], (string)$F['eco'], $F['mass'], $F['plate'] !== '' ? vs64PlateRegion($F['plate']) : null, in_array($source, ['sts', 'pts', 'epts'], true) ? $source : 'sts']);
}

}
