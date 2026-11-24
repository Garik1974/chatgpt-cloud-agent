<?php
/**
 * ВикСейл — пакет 72 «Путешествия». ЩИТ ДОКУМЕНТОВ ТУРКОМПАНИЙ (п. 45, решение Игоря 18.10). Всё на сервере, на PHP; файлы и данные никуда не уходят (152-ФЗ).
 *
 * ДВА НЕЗАВИСИМЫХ ЭТАПА — только после обоих «чисто» файл получает модератор и бот, который отражает «Документы проверены» на сайте:
 *   Этап 1 (в запросе загрузки, vstrDocStage1): размер, тип ПО СОДЕРЖИМОМУ, расшифровка сжатых потоков PDF, поиск опасного по тексту
 *            (скрипты/JS, автозапуск, вложенные файлы, формы-отправки, внешние ссылки и подключения, шифрование, ключи и токены), антивирус (если есть).
 *            Файл кладётся в КАРАНТИН вне веб-корня под случайным именем; отпечаток sha256 записывается.
 *   Этап 2 (бот «Проверка документов», cron, vstrDocStage2): ДРУГИМ способом — разбор структуры PDF по объектам и словарям, сверка отпечатка
 *            (файл не подменён), подсчёт страниц, картинки пересобираются заново (GD) — из файла уходит всё, кроме пикселей; повторный антивирус.
 *            Чисто → файл переносится в «чистую» папку, статус clean. Нет → rejected, файл удаляется, компании — понятная причина.
 * Антивирус: АДАПТЕР vsAvScan($path) → 'clean' | 'infected' | null (например, локальный ClamAV на сервере). Нет антивируса — работают оба этапа эвристик,
 *   и это честно пишется в отчёт проверки («антивирус: не подключён»). Во внешние сервисы файлы НЕ отправляются.
 */
declare(strict_types=1);
// Functions below are registered at compile time; only a runtime constant can test prior initialization.
if (defined('VSTR_T_DOC')) return;

const VSTR_T_DOC = 'vs_travel_doc';
/** Лимиты: PDF — только «лёгкий» (по умолчанию 3 МБ, число в админке doc_pdf_mb), картинки — 8 МБ. */
const VSTR_DOC_IMG_MAX = 8388608;
/** Опасные имена в PDF (этап 1 — по тексту после расшифровки, этап 2 — по ключам словарей). Комментарий — что увидит компания. */
const VSTR_PDF_DENY = [
    'JavaScript' => 'скрипт JavaScript', 'JS' => 'скрипт JavaScript', 'AA' => 'автоматические действия', 'Launch' => 'запуск программ',
    'EmbeddedFile' => 'вложенный файл', 'EmbeddedFiles' => 'вложенные файлы', 'FileAttachment' => 'вложение', 'RichMedia' => 'встроенное мультимедиа',
    'XFA' => 'динамическая форма', 'SubmitForm' => 'отправка формы в интернет', 'ImportData' => 'загрузка данных', 'GoToR' => 'ссылка на внешний файл',
    'GoToE' => 'ссылка на встроенный файл', 'URI' => 'ссылка в интернет', 'Sound' => 'звук', 'Movie' => 'видео', 'Encrypt' => 'шифрование (файл под паролем)',
];
/** Ключи и токены, которых не должно быть в документах (если есть — файл отклоняется и НЕ сохраняется). */
const VSTR_SECRET_RX = '~-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}|sk_live_[0-9A-Za-z]{16,}|xox[bap]-[0-9A-Za-z-]{20,}|ghp_[0-9A-Za-z]{30,}~';
/** Признаки «файлов-оборотней» (картинка или PDF, внутри которых спрятан код для браузера или сервера). */
const VSTR_POLY_RX = '~<\?php|<\?=|<script\b|<iframe\b|<svg\b|<html\b|javascript:|vbscript:~i';

function vstrDocDir(string $sub): string {
    $d = dirname($_SERVER['DOCUMENT_ROOT']) . '/data_private/travel_docs/' . $sub;      // АДАПТЕР: папка ВНЕ веб-корня (права 0750, без выполнения)
    if (!is_dir($d)) @mkdir($d, 0750, true);
    return $d;
}
function vstrDocKind(string $head): ?string {
    if (strncmp($head, '%PDF-', 5) === 0) return 'pdf';
    if (strncmp($head, "\xFF\xD8\xFF", 3) === 0) return 'jpg';
    if (strncmp($head, "\x89PNG\r\n\x1A\n", 8) === 0) return 'png';
    if (strncmp($head, "PK\x03\x04", 4) === 0) return 'docx';                                  // zip-контейнер; что это именно DOCX — проверяет vstrDocxCheck
    if (strncmp($head, "\xD0\xCF\x11\xE0", 4) === 0) return 'doc_old';                         // старый .doc/.xls (OLE) — не принимаем
    return null;
}
/** Имена PDF могут быть «закодированы» (/J#61vaScript) — раскодировать перед проверкой. */
function vstrPdfNames(string $s): string {
    return preg_replace_callback('~/([^\s/<>\[\]()%{}]+)~', fn($m) => '/' . preg_replace_callback('/#([0-9A-Fa-f]{2})/', fn($h) => chr(hexdec($h[1])), $m[1]), $s) ?? $s;
}
/** Расшифровать сжатые потоки PDF (FlateDecode) с защитой от «бомбы»: не больше 40 МБ всего и не больше ×120 к размеру файла. */
function vstrPdfInflate(string $pdf, ?string &$err): string {
    $out = ''; $cap = min(41943040, strlen($pdf) * 120);
    if (!preg_match_all('~stream\r?\n(.*?)\r?\n?endstream~s', $pdf, $m)) return '';
    foreach ($m[1] as $raw) {
        $left = $cap - strlen($out); if ($left <= 0) { $err = 'слишком сильно сжатые данные'; return $out; }
        $d = @zlib_decode($raw, $left);
        if ($d === false) continue;                                                        // не Flate (картинка и т. п.) — смотрим как есть ниже
        $out .= "\n" . $d;
    }
    return $out;
}
function vstrAv(string $path): ?string {
    if (function_exists('vsAvScan')) { try { return vsAvScan($path); } catch (Throwable $e) { error_log('travel72 av: ' . $e->getMessage()); } }
    return null;
}

/** ЭТАП 1 — в запросе загрузки. Возвращает id документа или бросает DomainException с понятной причиной (её увидит компания). */
function vstrDocStage1(array $f, int $companyId): int {
    if (($f['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_OK || !is_uploaded_file((string)($f['tmp_name'] ?? ''))) throw new DomainException('Файл не получен — попробуйте ещё раз');
    $size = (int)filesize($f['tmp_name']);
    $fh = fopen($f['tmp_name'], 'rb'); $head = (string)fread($fh, 16); fclose($fh);
    $kind = vstrDocKind($head);
    if ($kind === null || !in_array($kind, ['pdf', 'jpg', 'png'], true)) throw new DomainException('Принимаем только PDF, JPG и PNG');
    $ext = strtolower(pathinfo((string)($f['name'] ?? ''), PATHINFO_EXTENSION));
    if (!in_array($ext, ['pdf', 'jpg', 'jpeg', 'png'], true) || ($kind === 'pdf') !== ($ext === 'pdf')) throw new DomainException('Расширение файла не совпадает с содержимым');
    $maxPdf = max(1, vstrNum('doc_pdf_mb')) * 1048576;
    if ($kind === 'pdf' && $size > $maxPdf) throw new DomainException('PDF больше ' . vstrNum('doc_pdf_mb') . ' МБ — сохраните полегче (Печать → Сохранить как PDF) или пришлите фото JPG');
    if ($kind !== 'pdf' && $size > VSTR_DOC_IMG_MAX) throw new DomainException('Картинка больше 8 МБ');
    if ($size < 200) throw new DomainException('Файл пустой');
    $raw = (string)file_get_contents($f['tmp_name']);
    $chk = ['type' => $kind, 'size' => $size];
    if (preg_match(VSTR_SECRET_RX, $raw)) throw new DomainException('В файле найден ключ или токен доступа — такие файлы не принимаем. Удалите его из документа');
    if ($kind === 'pdf') {
        if (strpos(substr($raw, -2048), '%%EOF') === false) throw new DomainException('PDF повреждён или не закончен');
        $err = null; $inf = vstrPdfInflate($raw, $err);
        if ($err) throw new DomainException('Файл не прошёл проверку: ' . $err);
        $txt = vstrPdfNames($raw . $inf);
        $hit = [];
        foreach (VSTR_PDF_DENY as $name => $t) if (preg_match('~/' . $name . '(?![A-Za-z0-9])~', $txt)) $hit[$t] = 1;
        if ($hit) throw new DomainException('В PDF есть: ' . implode(', ', array_keys($hit)) . '. Сохраните документ заново без этого (Печать → Сохранить как PDF) и загрузите снова');
        if (preg_match(VSTR_POLY_RX, $txt) || preg_match(VSTR_SECRET_RX, $inf)) throw new DomainException('В PDF найден встроенный код или ключ — файл не принят');
        $chk['streams'] = substr_count($raw, 'endstream'); $chk['inflated_b'] = strlen($inf);
    } else {
        $im = @getimagesize($f['tmp_name']);
        if (!$im || $im[0] < 50 || $im[1] < 50 || $im[0] > 10000 || $im[1] > 10000) throw new DomainException('Картинка повреждена или слишком большая');
        if (preg_match(VSTR_POLY_RX, $raw)) throw new DomainException('В картинке спрятан код — файл не принят');
        $chk['wh'] = $im[0] . 'x' . $im[1];
    }
    $av = vstrAv($f['tmp_name']);
    if ($av === 'infected') throw new DomainException('Антивирус нашёл угрозу — файл не принят');
    $chk['av'] = $av ?? 'не подключён';
    $store = bin2hex(random_bytes(20));
    if (!move_uploaded_file($f['tmp_name'], vstrDocDir('q') . '/' . $store)) throw new DomainException('Не удалось сохранить файл');
    @chmod(vstrDocDir('q') . '/' . $store, 0640);
    $name = mb_substr(preg_replace('/[^\p{L}\p{N} ._()-]+/u', '_', (string)($f['name'] ?? 'документ')) ?? 'документ', 0, 120);
    vstrExec('INSERT INTO ' . VSTR_T_DOC . " (company_id, orig_name, store_name, kind, size_b, sha256, st, s1_json) VALUES (?,?,?,?,?,?, 's1_ok', ?)",
        [$companyId, $name, $store, $kind, $size, hash('sha256', $raw), json_encode($chk, JSON_UNESCAPED_UNICODE)]);
    return (int)vstrDb()->lastInsertId();
}

/** ЭТАП 2 — бот (cron), НЕЗАВИСИМО от этапа 1: другой разбор, сверка отпечатка, пересборка картинок. Возвращает [st, why]. */
function vstrDocStage2(array $d): array {
    $q = vstrDocDir('q') . '/' . $d['store_name'];
    if (!is_file($q)) return ['rejected', 'файл пропал из карантина'];
    $raw = (string)file_get_contents($q);
    $why = []; $chk = ['sha' => 'ok'];
    if (!hash_equals((string)$d['sha256'], hash('sha256', $raw))) $why[] = 'файл изменился после загрузки';
    if ($d['kind'] !== 'txt' && vstrDocKind(substr($raw, 0, 16)) !== $d['kind']) $why[] = 'тип файла не совпал';
    if (in_array($d['kind'], ['docx', 'txt'], true) && !$why) {                                      // тарифы партнёров (VsTravelTariffs.php): глубокая перепроверка
        $e = $d['kind'] === 'docx' ? vstrDocxCheck($q, true) : vstrTxtCheck($raw);
        if ($e !== null) $why[] = $e; else $chk['deep'] = 1;
        $av = vstrAv($q); $chk['av'] = $av ?? 'не подключён'; if ($av === 'infected') $why[] = 'антивирус нашёл угрозу';
        if ($why) { @unlink($q); return ['rejected', implode('; ', array_unique($why)), $chk]; }
        rename($q, vstrDocDir('clean') . '/' . $d['store_name']); @chmod(vstrDocDir('clean') . '/' . $d['store_name'], 0640);
        return ['clean', '', $chk];
    }
    if ($d['kind'] === 'pdf' && !$why) {
        // разбор по объектам: «N G obj … endobj» → ключи словарей (в том числе внутри сжатых потоков объектов /ObjStm)
        $body = $raw; $err = null; $body .= vstrPdfInflate($raw, $err);
        if ($err) $why[] = $err;
        $keys = [];
        if (preg_match_all('~<<(.*?)>>~s', vstrPdfNames($body), $mm)) foreach ($mm[1] as $dict) if (preg_match_all('~/([A-Za-z][A-Za-z0-9]*)~', $dict, $k)) foreach ($k[1] as $x) $keys[$x] = 1;
        foreach (VSTR_PDF_DENY as $name => $t) if (isset($keys[$name])) $why[] = $t;
        $pages = preg_match_all('~/Type\s*/Page(?![A-Za-z])~', $body);
        if ($pages < 1) $why[] = 'в PDF нет ни одной страницы';
        if ($pages > 60) $why[] = 'больше 60 страниц — пришлите только нужные';
        if (preg_match(VSTR_POLY_RX, $body) || preg_match(VSTR_SECRET_RX, $body)) $why[] = 'встроенный код или ключ';
        $chk += ['pages' => $pages, 'dict_keys' => count($keys)];
    } elseif (!$why) {
        // картинка: пересобрать заново — в новом файле только пиксели (метаданные и всё лишнее отброшены)
        $img = $d['kind'] === 'png' ? @imagecreatefrompng($q) : @imagecreatefromjpeg($q);
        if (!$img) $why[] = 'картинка не читается';
        else { $tmp = vstrDocDir('q') . '/' . $d['store_name'] . '.re'; $ok = $d['kind'] === 'png' ? imagepng($img, $tmp, 6) : imagejpeg($img, $tmp, 88); imagedestroy($img);
            if (!$ok) $why[] = 'не удалось пересобрать картинку'; else { rename($tmp, $q); $chk['rebuilt'] = 1; } }
    }
    $av = vstrAv($q); $chk['av'] = $av ?? 'не подключён';
    if ($av === 'infected') $why[] = 'антивирус нашёл угрозу';
    if ($why) { @unlink($q); return ['rejected', implode('; ', array_unique($why)), $chk]; }
    rename($q, vstrDocDir('clean') . '/' . $d['store_name']); @chmod(vstrDocDir('clean') . '/' . $d['store_name'], 0640);
    return ['clean', '', $chk];
}
