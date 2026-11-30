<?php
/**
 * ВикСейл — «ОБЩИЙ ЩИТ ЗАГРУЗОК» (17.10.2026). Одна точка для ВСЕХ файлов, которые присылают пользователи и бизнес:
 * фото объявлений (29), доп. фото и видео (43), вложения в сообщениях (08/33), товары, загрузка по ссылке и документы бизнеса (52),
 * фото возвратов магазина (55), креативы рекламы (41/53), документы для проверки (52 KYC → 59 «Бизнес-кабинеты»).
 *
 * ПРАВИЛА (железно):
 *  1) Тип — ТОЛЬКО по содержимому (первые байты), не по расширению и не по тому, что прислал браузер.
 *     Картинки: JPEG, PNG, WebP. Видео: MP4 (H.264/H.265 в контейнере ISO). Документы: PDF. Всё остальное — отказ (SVG, GIF, HTML, HEIC, TIFF, BMP, ZIP, Office).
 *     Исключения по месту: голосовые 08 — WebM (только запись из окна сообщений); загрузка товаров 52 — XLSX/CSV/YML (хранится вне сайта, наружу не отдаётся).
 *  2) Картинки ВСЕГДА пересохраняются (GD/Imagick) — скрытый код, «довески» в конце файла, EXIF и GPS исчезают. Наружу — только наш новый файл.
 *  3) Имя файла — случайное (32 hex), расширение — наше по типу. Имя пользователя файла никогда не становится именем на диске.
 *  4) Папки загрузок — без исполнения PHP (.htaccess из этого пакета), лучше всего — ВНЕ папки сайта с отдачей через PHP (vsShieldServe).
 *  5) Отдача: точный Content-Type, X-Content-Type-Options: nosniff, CSP sandbox; PDF — ТОЛЬКО скачиванием (Content-Disposition: attachment).
 *  6) Лимиты размера (ниже). Антивирус — по желанию (vsShieldAv): на хостинге «только PHP» его нет — описано в протоколе как опция.
 * Подключение: require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsUploadShield.php';  (после ядра ЛК _lk_common.php — нужны vslErr, VslFail, vslImage)
 */
declare(strict_types=1);
if (!function_exists('vsShieldSniff')) {

define('VSS_MAX_IMG', 10 * 1048576);     // фото — 10 МБ (как ядро ЛК)
define('VSS_MAX_SIDE', 6000);             // сторона ≤ 6000 px
define('VSS_MAX_PX', 24000000);         // ≤ 24 Мп (АУДИТ 19-10 — исправлено: было 36 Мп — однотонный PNG 6000×6000 занимал ~144 МБ памяти GD)
define('VSS_MAX_MP4', 50 * 1048576);     // видео — 50 МБ (реклама 41 — свой лимит 10 МБ, строже)
define('VSS_MAX_PDF', 10 * 1048576);     // PDF — 10 МБ
define('VSS_MP4_BRANDS', ['isom', 'iso2', 'iso4', 'iso5', 'iso6', 'mp41', 'mp42', 'avc1', 'M4V ', 'dash', 'hvc1', 'hev1']);   // 'qt  ' (MOV) — отказ
define('VSS_MIME', ['jpeg' => 'image/jpeg', 'png' => 'image/png', 'webp' => 'image/webp', 'mp4' => 'video/mp4', 'pdf' => 'application/pdf', 'webm' => 'audio/webm']);

/** Настоящий тип файла по первым байтам: jpeg | png | webp | mp4 | pdf | webm | null (всё остальное — null = отказ). */
function vsShieldSniff(string $path): ?string {
    $h = (string)@file_get_contents($path, false, null, 0, 32);
    if (strlen($h) < 12) return null;
    if (strncmp($h, "\xFF\xD8\xFF", 3) === 0) return 'jpeg';
    if (strncmp($h, "\x89PNG\r\n\x1A\n", 8) === 0) return 'png';
    if (strncmp($h, 'RIFF', 4) === 0 && substr($h, 8, 4) === 'WEBP') return 'webp';
    if (substr($h, 4, 4) === 'ftyp' && in_array(substr($h, 8, 4), VSS_MP4_BRANDS, true)) return 'mp4';
    if (strncmp($h, '%PDF-', 5) === 0) return 'pdf';
    if (strncmp($h, "\x1A\x45\xDF\xA3", 4) === 0) return 'webm';
    return null;
}
/** Признаки кода внутри файла (для тех, что НЕ пересохраняются: MP4, PDF, WebM). Только длинные метки (≥ 5 байт) — короткие («<?=») в сжатом видео встречаются случайно. Читаем кусками, без загрузки всего файла в память. */
function vsShieldHasCode(string $path): bool {
    $f = @fopen($path, 'rb'); if (!$f) return true;
    $tail = '';
    while (!feof($f)) {
        $chunk = $tail . (string)fread($f, 1048576);
        if (preg_match('/<\?php|<script[\s>]|<\/script|<svg[\s>]|<html[\s>]|<iframe[\s>]|javascript:|#!\/(usr\/)?bin\//i', $chunk)) { fclose($f); return true; }
        $tail = substr($chunk, -16);
    }
    fclose($f); return false;
}
/** Случайное имя на диске: 32 hex + наше расширение по типу. */
function vsShieldName(string $type): string { return bin2hex(random_bytes(16)) . '.' . ($type === 'jpeg' ? 'jpg' : $type); }
/** Общие проверки загруженного файла (ошибка загрузки, это именно загруженный файл, размер). */
function vsShieldFile(array $file, int $max): string {
    if (($file['error'] ?? 1) !== UPLOAD_ERR_OK || !is_uploaded_file((string)($file['tmp_name'] ?? '')) || is_array($file['name'] ?? null)) {
        if (in_array($file['error'] ?? 0, [UPLOAD_ERR_INI_SIZE, UPLOAD_ERR_FORM_SIZE], true)) vslErr(413, 'TOO_BIG', 'Уважаемый пользователь, файл слишком большой для загрузки: норма — до ' . vsShieldMb($max) . '. Уменьшите или сожмите его и загрузите снова.');
        vslErr(400, 'BAD_FILE', 'Файл не получен');
    }
    $sz = (int)@filesize((string)$file['tmp_name']);
    if ($sz < 1) vslErr(400, 'BAD_FILE', 'Файл пустой — выберите его ещё раз');
    if ($sz > $max) vslErr(413, 'TOO_BIG', 'Уважаемый пользователь, ваш файл весит ' . vsShieldMb($sz) . ', а норма — до ' . vsShieldMb($max) . '. Уменьшите или сожмите его (фото — JPG или WebP качества 85–90) и загрузите снова.');   // 19.10: понятное сообщение (утверждено Игорем)
    return (string)$file['tmp_name'];
}
/** «12,3 МБ» / «850 КБ» — для понятных сообщений пользователю. */
function vsShieldMb(int $b): string { return $b >= 1048576 ? str_replace('.', ',', (string)round($b / 1048576, 1)) . ' МБ' : (int)ceil($b / 1024) . ' КБ'; }
/** Папка — только константа вызывающего кода (не из запроса), без «..». */
function vsShieldDir(string $dir): string {
    if ($dir === '' || str_contains($dir, '..') || str_contains($dir, "\0")) vslErr(500, 'SERVER');
    if (!is_dir($dir) && !@mkdir($dir, 0755, true)) vslErr(500, 'SERVER');
    return rtrim($dir, '/');
}

/**
 * ФОТО: JPEG/PNG/WebP по сигнатуре → проверка размеров → ПЕРЕСОХРАНЕНИЕ (единый конвейер ядра vslImage / конвейер v1.1; без него — GD здесь).
 * GIF и SVG — отказ ВСЕГДА (даже если конвейер v1.1 умеет GIF). Возвращает имя .webp внутри $dir.
 */
function vsShieldImage(array $file, string $dir, int $maxSide = 1600, string $purpose = 'lk'): string {
    [$maxSide, $maxB] = vsShieldRule($purpose, $maxSide);                                              // 19.10 (пакет 73): единые правила файлов — только СУЖАЮТ
    $tmp = vsShieldFile($file, $maxB);
    $t = vsShieldSniff($tmp);
    if (!in_array($t, ['jpeg', 'png', 'webp'], true)) vslErr(415, 'BAD_TYPE', 'Уважаемый пользователь, этот файл не фото JPEG, PNG или WebP (проверено по содержимому, а не по названию). Сохраните фото в JPG и загрузите снова.');
    $i = @getimagesize($tmp);
    $want = ['jpeg' => IMAGETYPE_JPEG, 'png' => IMAGETYPE_PNG, 'webp' => IMAGETYPE_WEBP][$t];
    if (!$i || $i[2] !== $want) vslErr(415, 'BAD_TYPE', 'Файл повреждён или это не фото');
    if ($i[0] < 1 || $i[1] < 1 || $i[0] > VSS_MAX_SIDE || $i[1] > VSS_MAX_SIDE || $i[0] * $i[1] > VSS_MAX_PX) vslErr(422, 'BAD_SIZE', 'Уважаемый пользователь, ваше фото ' . $i[0] . '×' . $i[1] . ' точек, а норма — до ' . VSS_MAX_SIDE . ' по стороне и до ' . (int)(VSS_MAX_PX / 1000000) . ' Мп. Уменьшите фото и загрузите снова.');
    if (function_exists('vslImage')) return vslImage($file, $dir, $maxSide, $purpose);                  // ядро ЛК: конвейер v1.1 или запасной GD — оба пересохраняют
    return vsShieldReencode($tmp, $i, vsShieldDir($dir), $maxSide, $purpose);
}
/**
 * 19.10 (пакет 73 «Хранитель веса»): числа по назначению из ЕДИНОГО файла правил lib/media/media_rules.json (VsMediaRules.php).
 * Правила только сужают: сторона = min(вызывающий код, правило), вес = min(10 МБ щита, «присылать до» правила). Нет пакета 73 или правила — как раньше.
 */
function vsShieldRule(string $purpose, int $maxSide): array {
    $maxB = VSS_MAX_IMG;
    $rf = $_SERVER['DOCUMENT_ROOT'] . '/lib/media/VsMediaRules.php';
    if (!function_exists('vsMediaTypeOf') && is_file($rf)) require_once $rf;
    if (function_exists('vsMediaTypeOf') && ($t = vsMediaTypeOf($purpose)) !== '') {
        $r = vsMediaRule($t);
        if (!empty($r['max_side']) && (int)$r['max_side'] < $maxSide) $maxSide = (int)$r['max_side'];
        if (!empty($r['src_max_kb'])) $maxB = min($maxB, (int)$r['src_max_kb'] * 1024);
    }
    return [$maxSide, $maxB];
}
/** Качество WebP пересохранения по правилам (по умолчанию 82, как было). */
function vsShieldQ(string $purpose): int {
    if (function_exists('vsMediaTypeOf') && ($t = vsMediaTypeOf($purpose)) !== '') return vsMediaNum($t, 'q', 82);
    return 82;
}
/** То же для файла, уже скачанного сервером (52: фото по ссылке из загрузки товаров). */
function vsShieldImageFile(string $tmp, string $dir, int $maxSide = 1600): string {
    if (!is_file($tmp) || filesize($tmp) > VSS_MAX_IMG) throw new VslFail(422, 'BAD_IMAGE');
    $t = vsShieldSniff($tmp); if (!in_array($t, ['jpeg', 'png', 'webp'], true)) throw new VslFail(415, 'BAD_TYPE');
    $i = @getimagesize($tmp);
    if (!$i || $i[0] < 1 || $i[1] < 1 || $i[0] > VSS_MAX_SIDE || $i[1] > VSS_MAX_SIDE || $i[0] * $i[1] > VSS_MAX_PX) throw new VslFail(422, 'BAD_IMAGE');
    return vsShieldReencode($tmp, $i, vsShieldDir($dir), $maxSide);
}
/** Пересохранение GD → WebP 82 %: новый файл из пикселей (код, EXIF, GPS, «хвосты» не переносятся). Поворот по EXIF — до удаления. */
function vsShieldReencode(string $tmp, array $i, string $dir, int $maxSide, string $purpose = ''): string {
    /* АУДИТ 19-10 — исправлено: сначала проверка памяти и УМЕНЬШЕНИЕ, потом поворот (раньше поворачивался полноразмерный кадр — двойная память) */
    $lim = (string)ini_get('memory_limit'); $lb = $lim === '-1' ? PHP_INT_MAX : (int)$lim * (['g' => 1073741824, 'm' => 1048576, 'k' => 1024][strtolower(substr($lim, -1))] ?? 1);
    $need = (int)($i[0] * $i[1] * 5 * 1.3) + (int)($maxSide * $maxSide * 5);                         // GD: ~5 байт на точку + итоговый кадр
    if ($need > $lb - memory_get_usage(true)) vslErr(422, 'BAD_SIZE', 'Фото слишком большое для обработки — уменьшите его и загрузите снова');
    $src = match ($i[2]) { IMAGETYPE_JPEG => @imagecreatefromjpeg($tmp), IMAGETYPE_PNG => @imagecreatefrompng($tmp), IMAGETYPE_WEBP => @imagecreatefromwebp($tmp), default => false };
    if (!$src) vslErr(415, 'BAD_TYPE', 'Файл повреждён или это не фото');
    $w0 = imagesx($src); $h0 = imagesy($src);
    $k = min(1, $maxSide / max($w0, $h0)); $w = max(1, (int)round($w0 * $k)); $h = max(1, (int)round($h0 * $k));
    $dst = imagecreatetruecolor($w, $h); imagealphablending($dst, false); imagesavealpha($dst, true);
    imagecopyresampled($dst, $src, 0, 0, 0, 0, $w, $h, $w0, $h0);
    imagedestroy($src); $src = null;
    if ($i[2] === IMAGETYPE_JPEG && function_exists('exif_read_data')) {
        $o = (int)((@exif_read_data($tmp) ?: [])['Orientation'] ?? 1);
        $deg = [3 => 180, 6 => -90, 8 => 90][$o] ?? 0;
        if ($deg) { $r = imagerotate($dst, $deg, 0); if ($r) { imagedestroy($dst); $dst = $r; imagealphablending($dst, false); imagesavealpha($dst, true); } }
    }
    $name = vsShieldName('webp');
    $ok = imagewebp($dst, $dir . '/' . $name, $purpose !== '' ? vsShieldQ($purpose) : 82);   // 19.10: качество из правил (по умолчанию 82)
    imagedestroy($dst);
    if (!$ok) vslErr(500, 'SERVER');
    @chmod($dir . '/' . $name, 0644);
    return $name;
}

/** ВИДЕО MP4: сигнатура ftyp + разрешённый бренд, без признаков кода, антивирус (если есть), случайное имя. Пересжатия на хостинге нет (ffmpeg недоступен). */
function vsShieldVideo(array $file, string $dir, int $max = VSS_MAX_MP4): string {
    $tmp = vsShieldFile($file, $max);
    if (vsShieldSniff($tmp) !== 'mp4') vslErr(415, 'BAD_TYPE', 'Подходит только видео MP4');
    if (vsShieldHasCode($tmp)) vslErr(422, 'BAD_CONTENT', 'Файл не прошёл проверку');
    if (!vsShieldAv($tmp)) vslErr(422, 'VIRUS', 'Файл не прошёл проверку');
    $d = vsShieldDir($dir); $name = vsShieldName('mp4');
    if (!move_uploaded_file($tmp, $d . '/' . $name)) vslErr(500, 'SERVER');
    @chmod($d . '/' . $name, 0644);
    return $name;
}
/**
 * PDF: сигнатура %PDF-, %%EOF в конце, без JavaScript / запуска программ / вложенных файлов / форм XFA / шифрования (VsPdfCheck пакета 38, если стоит; иначе — свои правила).
 * Хранить ВНЕ папки сайта; отдавать ТОЛЬКО скачиванием (vsShieldServe). Возвращает имя .pdf.
 */
function vsShieldPdf(array $file, string $dir, int $max = VSS_MAX_PDF): string {
    $tmp = vsShieldFile($file, $max);
    vsShieldPdfCheck($tmp);
    $d = vsShieldDir($dir); $name = vsShieldName('pdf');
    if (!move_uploaded_file($tmp, $d . '/' . $name)) vslErr(500, 'SERVER');
    @chmod($d . '/' . $name, 0640);
    return $name;
}
function vsShieldPdfCheck(string $tmp): void {
    if (vsShieldSniff($tmp) !== 'pdf') vslErr(415, 'BAD_TYPE', 'Подходит только PDF');
    $raw = (string)file_get_contents($tmp);
    if (strpos(substr($raw, -2048), '%%EOF') === false) vslErr(415, 'BAD_TYPE', 'PDF повреждён');
    if (class_exists('VsPdfCheck') && method_exists('VsPdfCheck', 'clean')) { if (!VsPdfCheck::clean($raw)) vslErr(422, 'PDF_UNSAFE', 'В PDF есть встроенные программы или вложения — сохраните его заново как обычный PDF'); }
    elseif (!vsShieldPdfSafe($raw))   /* АУДИТ 19-10 — исправлено: имена с #xx и сжатые потоки (FlateDecode, ObjStm) раскрываются перед проверкой */ vslErr(422, 'PDF_UNSAFE', 'В PDF есть встроенные программы или вложения — сохраните его заново как обычный PDF');
    if (!vsShieldAv($tmp)) vslErr(422, 'VIRUS', 'Файл не прошёл проверку');
}
/** АУДИТ 19-10 — исправлено: проверка PDF без обхода. 1) имена /J#61vaScript раскрываются (#xx → символ); 2) каждый поток с FlateDecode
 *  распаковывается (лимит 20 МБ на все потоки) и проверяется тоже — там прячут JavaScript (ObjStm); 3) поток с другим фильтром
 *  (LZW, ASCII85, ASCIIHex, RunLength, Crypt), кроме картинок (DCT, JPX, CCITT, JBIG2), — отказ: проверить нельзя, значит не принимаем. */
function vsShieldPdfSafe(string $raw): bool {
    $bad = '#/(JavaScript|JS|Launch|EmbeddedFiles?|RichMedia|XFA|Encrypt|AA|SubmitForm|ImportData|GoToR|GoToE)\b|javascript\s*:#i';
    $norm = static fn(string $x): string => (string)preg_replace_callback('/#([0-9A-Fa-f]{2})/', static fn($m) => chr((int)hexdec($m[1])), $x);
    if (preg_match('/<\?php/i', $raw) || preg_match($bad, $norm($raw))) return false;
    $budget = 20 * 1048576; $off = 0;
    while (preg_match('/<<((?:[^<>]|<<(?:[^<>]|<<[^<>]*>>)*>>)*)>>\s*stream\r?\n/s', $raw, $m, PREG_OFFSET_CAPTURE, $off)) {
        $dict = $norm($m[1][0]); $start = $m[0][1] + strlen($m[0][0]);
        $end = strpos($raw, 'endstream', $start); if ($end === false) return false;
        $data = substr($raw, $start, $end - $start); $off = $end + 9;
        $filters = preg_match_all('#/(FlateDecode|Fl|DCTDecode|DCT|JPXDecode|CCITTFaxDecode|CCF|JBIG2Decode|LZWDecode|LZW|ASCII85Decode|A85|ASCIIHexDecode|AHx|RunLengthDecode|RL|Crypt)\b#', $dict, $fm) ? $fm[1] : [];
        if (!$filters) { if (preg_match($bad, $norm($data))) return false; continue; }
        if (count($filters) === 1 && in_array($filters[0], ['DCTDecode', 'DCT', 'JPXDecode', 'CCITTFaxDecode', 'CCF', 'JBIG2Decode'], true)) continue;   // картинка
        if (array_diff($filters, ['FlateDecode', 'Fl'])) return false;                               // фильтр, который на хостинге не проверить
        $dec = @zlib_decode(rtrim($data, "\r\n"), $budget); if ($dec === false) return false;
        $budget -= strlen($dec); if ($budget <= 0) return false;
        if (preg_match('/<\?php/i', $dec) || preg_match($bad, $norm($dec))) return false;
    }
    return true;
}
/** Голосовое (08): WebM из окна записи, ≤ 3 МБ, без признаков кода. Хранить вне сайта. */
function vsShieldVoice(array $file, string $dir): string {
    $tmp = vsShieldFile($file, 3 * 1048576);
    if (vsShieldSniff($tmp) !== 'webm' || vsShieldHasCode($tmp)) vslErr(415, 'BAD_TYPE');
    $d = vsShieldDir($dir); $name = vsShieldName('webm');
    if (!move_uploaded_file($tmp, $d . '/' . $name)) vslErr(500, 'SERVER');
    @chmod($d . '/' . $name, 0640);
    return $name;
}
/**
 * АНТИВИРУС — ОПЦИЯ. На хостинге «только PHP» своего антивируса нет. Варианты (протокол, раздел 6):
 *  а) адаптер vsAvScan() пакета «Безопасность контента v1.1» (если появится) — берётся первым;
 *  б) внешний сервис проверки файлов по API (ключ — в config вне сайта, файл уходит третьей стороне — указать в политике ПДн);
 *  в) VPS с ClamAV (clamd) — переменная окружения VS_CLAMD=tcp://127.0.0.1:3310.
 * Нет ни одного — возвращает true (пропускает), но фото всё равно пересохраняются, а PDF/MP4 проверяются правилами выше.
 */
function vsShieldAv(string $path): bool {
    if (function_exists('vsAvScan')) return (bool)vsAvScan($path);
    $c = (string)getenv('VS_CLAMD'); if ($c === '' || !preg_match('#^tcp://[0-9.]+:\d+$#', $c)) return true;
    $s = @stream_socket_client($c, $en, $es, 3); if (!$s) { error_log('shield av: clamd недоступен'); return true; }
    stream_set_timeout($s, 20); fwrite($s, "zINSTREAM\0"); $f = fopen($path, 'rb');
    while (!feof($f)) { $b = (string)fread($f, 8192); if ($b === '') break; fwrite($s, pack('N', strlen($b)) . $b); }
    fclose($f); fwrite($s, pack('N', 0)); $r = (string)stream_get_contents($s); fclose($s);
    return str_contains($r, 'OK') && !str_contains($r, 'FOUND');
}
/**
 * ОТДАЧА файла через PHP (для папок ВНЕ сайта и для всего, что требует прав): только тип из белого списка, nosniff, CSP sandbox, без встраивания чужими сайтами.
 * PDF и документы — ВСЕГДА скачиванием (attachment). $name — имя для скачивания (чистится). Права на файл проверяет вызывающий код ДО вызова.
 */
function vsShieldServe(string $abs, string $type, string $name = 'file', bool $inline = true): void {
    if (!isset(VSS_MIME[$type]) || !is_file($abs)) { http_response_code(404); exit; }
    if ($type === 'pdf') $inline = false;
    $clean = preg_replace('/[^\p{L}\p{N}._\- ]/u', '_', mb_substr($name, 0, 80)) ?: 'file';
    $ext = $type === 'jpeg' ? 'jpg' : $type; if (!str_ends_with(mb_strtolower($clean), '.' . $ext)) $clean .= '.' . $ext;
    header_remove('Content-Type');
    header('Content-Type: ' . VSS_MIME[$type]);
    header('X-Content-Type-Options: nosniff');
    header("Content-Security-Policy: default-src 'none'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'; sandbox");
    header('X-Frame-Options: SAMEORIGIN'); header('Cross-Origin-Resource-Policy: same-origin');
    header('Cache-Control: ' . ($inline ? 'private, max-age=86400' : 'private, no-store'));   // АУДИТ 19-10 — исправлено: документы (скачивание, PDF) не оседают в кэше браузера/диска (152-ФЗ); картинки — как было
    header('Content-Disposition: ' . ($inline ? 'inline' : 'attachment') . "; filename*=UTF-8''" . rawurlencode($clean));
    header('Content-Length: ' . filesize($abs));
    readfile($abs); exit;
}
}
