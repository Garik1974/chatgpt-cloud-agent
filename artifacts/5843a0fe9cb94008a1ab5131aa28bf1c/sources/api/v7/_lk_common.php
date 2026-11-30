<?php
/**
 * ВикСейл — ОБЩАЯ БИБЛИОТЕКА API личного кабинета v1.0 (16.10.2026). Подключается каждым api/v7/lk-*.php.
 * Ответ: успех — 200 + JSON; ошибка — 4xx/5xx + {"error":{"code","message","details"}} (ТЗ v7, раздел 4).
 * Правила (ЕР-17): функции в function_exists; транзакции только DB::transaction(); время в БД UTC, наружу МСК;
 * выключатели только feature(); деньги и ВикКойны — только учёт ТЗ v7 (vs_bonus_ledger, vs_orders…), своих таблиц денег нет.
 * БЕЗОПАСНОСТЬ: только подготовленные запросы; имена таблиц/колонок — константы; CSRF на всё изменяющее; владелец проверяется
 * в SQL (WHERE user_id = ?); пользовательский текст очищается vslText() и на сайте выводится только экранированным;
 * загрузка картинок — только vslImage(): тонкая обёртка над единым конвейером фото «Безопасность контента v1.1», блок 4.
 */
declare(strict_types=1);
ini_set('display_errors', '0'); ini_set('log_errors', '1');   // ошибки — только в журнал сервера, пользователю — код и общий текст (аудит 16.10)
require_once $_SERVER['DOCUMENT_ROOT'] . '/bootstrap.php';   // АДАПТЕР: загрузчик сайта (сессия, PDO db(), функции ТЗ v7)
if (!function_exists('vsOwnerReq') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php';   // 19.10: реквизиты и почты Владельца — одно место
if (!function_exists('vsMailSystem') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsMailSystem.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsMailSystem.php';   // 19.10: служебные письма через SMTP пакета 49 (запасной путь — mail())

/* Режим подключения. API (по умолчанию, как раньше): JSON-заголовки и JSON-обработчик ошибок ставятся сразу.
   HTML-страница (вход, шаблон кабинета), которой нужны только функции (vslSafeBack, vslText…): ДО require_once объявить
   define('VSL_NO_JSON', true); — тогда заголовки не отправляются, обработчик ошибок не меняется. */
if (!function_exists('vslJsonHeaders')) {
    function vslJsonHeaders(): void {
        if (headers_sent()) return;
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
        header('X-Content-Type-Options: nosniff');
        header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");   // ответ API — только данные, не страница
    }
    /** Адрес возврата после входа (?back=): только свой относительный путь, иначе '/account/' (защита от открытого редиректа).
        Правило — как VSL.safeUrl / vspBack: ^/(?![/\])[A-Za-z0-9/_\-.?=&%]*$, не длиннее 300. Использовать на странице входа и везде, где есть back=/return=. */
    if (!function_exists('vslSafeBack')) {
function vslSafeBack($v, string $def = '/account/'): string {
        $v = is_string($v) ? $v : '';
        return (strlen($v) <= 300 && preg_match('~^/(?![/\\\\])[A-Za-z0-9/_\-.?=&%]*$~', $v)) ? $v : $def;
    }
}
}

if (!defined('VSL_NO_JSON')) vslJsonHeaders();

if (!function_exists('vslOk')) {
    function vslOk(array $a): void { vslJsonHeaders(); echo json_encode($a, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE); exit; }
    function vslErr(int $http, string $code, string $msg = '', array $details = []): void {
        vslJsonHeaders(); http_response_code($http);
        echo json_encode(['error' => ['code' => $code, 'message' => $msg, 'details' => (object)$details]], JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
        exit;
    }
    function vslOn(string $flag): bool { return filter_var(feature($flag), FILTER_VALIDATE_BOOLEAN); }   // feature() из ТЗ v7
    function vslUtcToMsk($s): ?DateTimeImmutable {
        if (!$s) return null;
        return (new DateTimeImmutable((string)$s, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'));
    }
    function vslMsk($s, string $fmt = 'Y-m-d H:i'): ?string { $d = vslUtcToMsk($s); return $d ? $d->format($fmt) : null; }
    function vslUid(): int { $u = (int)(currentUserId() ?? 0); if (!$u) vslErr(401, 'AUTH'); return $u; }   // АДАПТЕР: currentUserId()
    function vslAct(): string { $p = trim((string)parse_url($_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH), '/'); return basename($p); }
    /** Изменяющий запрос: метод, CSRF (механизм сайта), JSON-тело. */
    function vslInput(array $methods = ['POST']): array {
        if (!in_array($_SERVER['REQUEST_METHOD'] ?? '', $methods, true)) vslErr(405, 'METHOD');
        if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');               // АДАПТЕР: csrfCheck()
        if (stripos((string)($_SERVER['CONTENT_TYPE'] ?? ''), 'application/json') !== 0) vslErr(415, 'BAD_JSON');   // только JSON (простые формы с чужих сайтов — нет)
        $len = (int)($_SERVER['CONTENT_LENGTH'] ?? 0);
        if ($len > 65536) vslErr(413, 'TOO_BIG');
        $raw = (string)file_get_contents('php://input', false, null, 0, 65537);   // предел и без Content-Length (chunked)
        if (strlen($raw) > 65536) vslErr(413, 'TOO_BIG');
        $in = json_decode($raw, true, 32);
        if (!is_array($in)) vslErr(400, 'BAD_JSON');
        return $in;
    }
    function vslGet(string $k, ?array $allowed = null, string $def = ''): string {
        $v = $_GET[$k] ?? null; $v = is_string($v) ? $v : $def;
        return $allowed !== null ? (in_array($v, $allowed, true) ? $v : $def) : $v;
    }
    /** Чистый текст от пользователя: без управляющих символов и «невидимок», без HTML-тегов, обрезан по длине. */
    if (!function_exists('vslText')) {
function vslText($v, int $max, bool $multiline = false): string {
        if (!is_string($v)) return '';
        $v = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}]/u', '', $v) ?? '';
        if (!$multiline) $v = preg_replace('/\s+/u', ' ', $v) ?? '';
        $v = trim(strip_tags($v));
        return mb_substr($v, 0, $max);
    }
    function vslId($v): int {
        if (!((is_int($v) || (is_string($v) && ctype_digit($v))) && (int)$v > 0)) vslErr(400, 'BAD_IDS');
        return (int)$v;
    }
    function vslIds($v, int $max = 50): array {
        if (!is_array($v)) vslErr(400, 'BAD_IDS');
        $ids = [];
        foreach ($v as $x) $ids[] = vslId($x);
        $ids = array_values(array_unique($ids));
        if (!$ids || count($ids) > $max) vslErr(400, 'BAD_IDS');
        return $ids;
    }
    /** Ограничение частоты (на пользователя/IP и действие). Хранилище — vs_rate_hits (sql/lk_common_install.sql). */
    function vslRate(string $action, int $uid, int $max, int $windowSec): void { vslRateKey(mb_substr($action, 0, 48) . ':' . $uid, $max, $windowSec); }
    /** То же по IP — для входа без авторизации (вход, /go/, публичные формы). IP не хранится: хеш с солью из окружения
        (VS_RATE_SALT, задаёт хостинг; в коде соли нет), IPv6 — по сети /64 (иначе обход сменой адреса внутри подсети). */
    if (!function_exists('vslRateIp')) {
function vslRateIp(string $action, int $max, int $windowSec): void {
        $bin = @inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '')) ?: chr(0);   // АДАПТЕР: за прокси/CDN — доверенный заголовок по настройке хостинга
        if (strlen($bin) === 16) $bin = substr($bin, 0, 8);
        vslRateKey('ip:' . mb_substr($action, 0, 40) . ':' . substr(hash('sha256', (string)getenv('VS_RATE_SALT') . $bin), 0, 40), $max, $windowSec);
    }
}

    function vslRateKey(string $key, int $max, int $windowSec): void {
        $pdo = db();
        $pdo->prepare('DELETE FROM vs_rate_hits WHERE k = ? AND at < (UTC_TIMESTAMP() - INTERVAL ? SECOND)')->execute([$key, $windowSec]);
        $st = $pdo->prepare('SELECT COUNT(*) FROM vs_rate_hits WHERE k = ?'); $st->execute([$key]);
        if ((int)$st->fetchColumn() >= $max) vslErr(429, 'RATE_LIMIT');
        $pdo->prepare('INSERT INTO vs_rate_hits (k, at) VALUES (?, UTC_TIMESTAMP())')->execute([$key]);
    }
    /** Журнал важных действий пользователя (149-ФЗ, ЕР-14): кто, что, когда, IP. */
    function vslAudit(int $uid, string $action, array $meta = []): void {
        try {
            db()->prepare('INSERT INTO vs_lk_audit (user_id, action, meta, ip, created_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())')
                ->execute([$uid, mb_substr($action, 0, 64), json_encode($meta, JSON_UNESCAPED_UNICODE), inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '0.0.0.0')) ?: null]);
        } catch (Throwable $e) { error_log('vsl audit: ' . $e->getMessage()); }
    }
    /**
     * Загрузка картинки ЛК (аватар, обложка, логотип, портфолио, фото формы подачи) — ТОНКАЯ ОБЁРТКА над ЕДИНЫМ конвейером фото
     * пакета «Безопасность контента v1.1», блок 4 (одобрен 12.10 — основной и единственный путь картинок сайта).
     * 1) До конвейера — лимиты, СТРОЖЕ из двух пакетов: файл ≤ 10 МБ (v1.1 — 25 МБ), каждая сторона ≤ 6000 px и ≤ 24 Мп (v1.1 — 12 000 px / 50 Мп).
     * 2) Всё остальное делает конвейер v1.1: тип по содержимому (JPEG/PNG/GIF/WebP; SVG/HEIC/TIFF/BMP/PDF — отказ), Imagick с лимитами
     *    или GD, первый кадр GIF, поворот по EXIF, sRGB, удаление EXIF/GPS, WebP, водяной знак, pHash (PhotoHash::phash), 60 фото в час,
     *    случайное имя, папка загрузок без PHP. Своих правил здесь нет.
     *    АДАПТЕР vslPhotoPipeline(array $file, string $dir, int $maxSide, string $purpose): string — привязать к функции блока 4 сайта
     *    (имя — разведка этапа 0 ядра). Возвращает имя сохранённого .webp внутри $dir; отказ — исключение (лучше VslFail с кодом конвейера:
     *    415 BAD_TYPE / 422 BAD_SIZE / 429 RATE_LIMIT). $purpose: avatar | cover | logo | portfolio | listing — для водяного знака и папки.
     * 3) Конвейера v1.1 на сайте ещё нет → запасной путь GD ниже (JPEG/PNG/WebP, без водяного знака и pHash) + запись в журнал.
     *    Это временно: в отчёт установки — «vslImage: запасной GD», страницы 13/19/20/29 ставить после v1.1.
     */
    if (!defined('VSL_IMG_MAX_BYTES')) define('VSL_IMG_MAX_BYTES', 10 * 1024 * 1024);   // строже v1.1 (25 МБ)
    if (!defined('VSL_IMG_MAX_SIDE'))  define('VSL_IMG_MAX_SIDE', 6000);                // строже v1.1 (12 000 px)
    if (!defined('VSL_IMG_MAX_PX'))    define('VSL_IMG_MAX_PX', 24000000);   /* АУДИТ 19-10 — исправлено: было 36 Мп */              // строже v1.1 (50 Мп)
    if (!function_exists('vslImage')) {
function vslImage(array $file, string $dir, int $maxSide = 1600, string $purpose = 'lk'): string {
        if ($dir === '' || str_contains($dir, '..') || str_contains($dir, chr(0))) vslErr(500, 'SERVER');   // папка — только константа вызывающего кода
        if (($file['error'] ?? 1) !== UPLOAD_ERR_OK || !is_uploaded_file($file['tmp_name'] ?? '')) vslErr(400, 'BAD_FILE');
        if ((int)$file['size'] > VSL_IMG_MAX_BYTES) vslErr(413, 'TOO_BIG');
        $info = @getimagesize($file['tmp_name']);                                       // только заголовок — до декодирования
        if (!$info) vslErr(415, 'BAD_TYPE');
        if ($info[0] < 1 || $info[1] < 1 || $info[0] > VSL_IMG_MAX_SIDE || $info[1] > VSL_IMG_MAX_SIDE || $info[0] * $info[1] > VSL_IMG_MAX_PX) vslErr(422, 'BAD_SIZE');
        if (function_exists('vslPhotoPipeline')) {                                      // основной путь — конвейер v1.1
            try { $name = vslPhotoPipeline($file, $dir, $maxSide, $purpose); }
            catch (VslFail $e) { throw $e; }
            catch (Throwable $e) { error_log('vsl image pipeline: ' . get_class($e)); vslErr(422, 'BAD_IMAGE', 'Не удалось обработать фото, попробуйте другое'); }
            if (!is_string($name) || !preg_match('#^[A-Za-z0-9_-]{8,64}(/[A-Za-z0-9_-]{1,64})*\.webp$#', $name)) vslErr(422, 'BAD_IMAGE', 'Не удалось обработать фото, попробуйте другое');
            return $name;
        }
        error_log('vsl image: конвейер «Безопасность контента v1.1» (vslPhotoPipeline) не подключён — запасной GD');
        $ru = function_exists('currentUserId') ? (int)(currentUserId() ?? 0) : 0;      // 60 фото в час, как в v1.1
        if ($ru) vslRate('photo', $ru, 60, 3600);
        if (!in_array($info[2], [IMAGETYPE_JPEG, IMAGETYPE_PNG, IMAGETYPE_WEBP], true)) vslErr(415, 'BAD_TYPE');
        $src = match ($info[2]) { IMAGETYPE_JPEG => @imagecreatefromjpeg($file['tmp_name']), IMAGETYPE_PNG => @imagecreatefrompng($file['tmp_name']), default => @imagecreatefromwebp($file['tmp_name']) };
        if (!$src) vslErr(415, 'BAD_TYPE');
        $k = min(1, $maxSide / max($info[0], $info[1])); $w = max(1, (int)round($info[0] * $k)); $h = max(1, (int)round($info[1] * $k));
        $dst = imagecreatetruecolor($w, $h); imagealphablending($dst, false); imagesavealpha($dst, true);
        imagecopyresampled($dst, $src, 0, 0, 0, 0, $w, $h, $info[0], $info[1]);
        $name = bin2hex(random_bytes(16)) . '.webp';
        if (!is_dir($dir)) mkdir($dir, 0755, true);
        if (!imagewebp($dst, rtrim($dir, '/') . '/' . $name, 82)) vslErr(500, 'SERVER');
        imagedestroy($src); imagedestroy($dst);
        return $name;
    }
}

}
}

if (!function_exists('vslPhone')) {
    /* ОБЩИЙ ТЕЛЕФОН (17.10.2026, решение Игоря): браузер ставит маску «+7 (9XX) XXX-XX-XX» (js/vs-phone.min.js), сервер принимает ЛЮБОЙ вид
       (8-905-…, +7 905 …, 905…, 79051234567) и ХРАНИТ только E.164: +79XXXXXXXXX. Иностранные номера — не поддерживаем.
       $any = true — для служебных номеров Манго/переадресации (городские +7 495 …, +7 3XX …); у людей — всегда мобильный (+7 9…). */
    function vslPhone($raw, bool $any = false): ?string {
        if (!is_string($raw) && !is_int($raw)) return null;
        $s = substr((string)$raw, 0, 64);
        $d = (string)preg_replace('/\D+/', '', $s);
        $lead = (string)preg_replace('/[^\d+]+/', '', $s);
        if (strncmp($lead, '+7', 2) === 0) $d = substr($d, 1);
        elseif ($d !== '' && ($d[0] === '8' || $d[0] === '7') && strlen($d) === 11) $d = substr($d, 1);
        if (strlen($d) !== 10) return null;
        if (!$any && $d[0] !== '9') return null;
        if ($any && !preg_match('/^[349]\d{9}$/', $d)) return null;                   // коды России: 3xx, 4xx, 9xx (8-800 — не нужны)
        return '+7' . $d;
    }
    /** Обязательный телефон из запроса: не прошёл — 422 PHONE_BAD (одинаково на всех формах). */
    function vslPhoneNeed($raw, bool $any = false): string {
        $p = vslPhone($raw, $any);
        if ($p === null) vslErr(422, 'PHONE_BAD', $any ? 'Номер: +7 и 10 цифр' : 'Номер: +7 и 10 цифр мобильного (начинается с 9)');
        return $p;
    }
    /** 11 цифр без «+» (79051234567) — ТОЛЬКО для старых отпечатков PhoneUtil::hash() и сравнения со старыми записями; хранить — vslPhone(). */
    function vslPhoneKey(string $e164): string { return ltrim($e164, '+'); }
    /** Показ человеку: +7 (905) 123-45-67. В журналы — только маска PhoneUtil::mask(). */
    function vslPhoneShow(?string $e164): string {
        $d = (string)preg_replace('/\D+/', '', (string)$e164);
        if (strlen($d) !== 11) return '';
        return '+7 (' . substr($d, 1, 3) . ') ' . substr($d, 4, 3) . '-' . substr($d, 7, 2) . '-' . substr($d, 9, 2);
    }
}
if (!class_exists('VslFail')) {
    /** Ошибка внутри DB::transaction(): бросаем — транзакция откатывается, обработчик отдаёт JSON. */
    final class VslFail extends RuntimeException {
        public int $http; public string $codeStr; public array $details; public string $msg;
        public function __construct(int $http, string $code, array $details = [], string $msg = '') {
            parent::__construct($code); $this->http = $http; $this->codeStr = $code; $this->details = $details; $this->msg = $msg;
        }
    }
}
if (!defined('VSL_NO_JSON')) set_exception_handler(function (Throwable $e) {
    if ($e instanceof VslFail) vslErr($e->http, $e->codeStr, $e->msg, $e->details);
    error_log('vsl: ' . $e->getMessage());
    vslErr(500, 'SERVER', 'Не получилось, попробуйте ещё раз');
});

/* VS_LK_COMMON_PATCH: тела, недостижимые из-за гварда вокруг vslText */
if (!function_exists('vslJsonHeaders')) {
    function vslJsonHeaders(): void {
        if (headers_sent()) return;
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
        header('X-Content-Type-Options: nosniff');
        header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");   // ответ API — только данные, не страница
    }
}
if (!function_exists('vslOk')) {
    function vslOk(array $a): void { vslJsonHeaders(); echo json_encode($a, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE); exit; }
}
if (!function_exists('vslErr')) {
    function vslErr(int $http, string $code, string $msg = '', array $details = []): void {
        vslJsonHeaders(); http_response_code($http);
        echo json_encode(['error' => ['code' => $code, 'message' => $msg, 'details' => (object)$details]], JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
        exit;
    }
}
if (!function_exists('vslOn')) {
    function vslOn(string $flag): bool { return filter_var(feature($flag), FILTER_VALIDATE_BOOLEAN); }   // feature() из ТЗ v7
}
if (!function_exists('vslUtcToMsk')) {
    function vslUtcToMsk($s): ?DateTimeImmutable {
        if (!$s) return null;
        return (new DateTimeImmutable((string)$s, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'));
    }
}
if (!function_exists('vslMsk')) {
    function vslMsk($s, string $fmt = 'Y-m-d H:i'): ?string { $d = vslUtcToMsk($s); return $d ? $d->format($fmt) : null; }
}
if (!function_exists('vslUid')) {
    function vslUid(): int { $u = (int)(currentUserId() ?? 0); if (!$u) vslErr(401, 'AUTH'); return $u; }   // АДАПТЕР: currentUserId()
}
if (!function_exists('vslAct')) {
    function vslAct(): string { $p = trim((string)parse_url($_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH), '/'); return basename($p); }
}
if (!function_exists('vslInput')) {
    function vslInput(array $methods = ['POST']): array {
        if (!in_array($_SERVER['REQUEST_METHOD'] ?? '', $methods, true)) vslErr(405, 'METHOD');
        if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');               // АДАПТЕР: csrfCheck()
        if (stripos((string)($_SERVER['CONTENT_TYPE'] ?? ''), 'application/json') !== 0) vslErr(415, 'BAD_JSON');   // только JSON (простые формы с чужих сайтов — нет)
        $len = (int)($_SERVER['CONTENT_LENGTH'] ?? 0);
        if ($len > 65536) vslErr(413, 'TOO_BIG');
        $raw = (string)file_get_contents('php://input', false, null, 0, 65537);   // предел и без Content-Length (chunked)
        if (strlen($raw) > 65536) vslErr(413, 'TOO_BIG');
        $in = json_decode($raw, true, 32);
        if (!is_array($in)) vslErr(400, 'BAD_JSON');
        return $in;
    }
}
if (!function_exists('vslGet')) {
    function vslGet(string $k, ?array $allowed = null, string $def = ''): string {
        $v = $_GET[$k] ?? null; $v = is_string($v) ? $v : $def;
        return $allowed !== null ? (in_array($v, $allowed, true) ? $v : $def) : $v;
    }
}
if (!function_exists('vslId')) {
    function vslId($v): int {
        if (!((is_int($v) || (is_string($v) && ctype_digit($v))) && (int)$v > 0)) vslErr(400, 'BAD_IDS');
        return (int)$v;
    }
}
if (!function_exists('vslIds')) {
    function vslIds($v, int $max = 50): array {
        if (!is_array($v)) vslErr(400, 'BAD_IDS');
        $ids = [];
        foreach ($v as $x) $ids[] = vslId($x);
        $ids = array_values(array_unique($ids));
        if (!$ids || count($ids) > $max) vslErr(400, 'BAD_IDS');
        return $ids;
    }
}
if (!function_exists('vslRate')) {
    function vslRate(string $action, int $uid, int $max, int $windowSec): void { vslRateKey(mb_substr($action, 0, 48) . ':' . $uid, $max, $windowSec); }
}
if (!function_exists('vslRateKey')) {
    function vslRateKey(string $key, int $max, int $windowSec): void {
        $pdo = db();
        $pdo->prepare('DELETE FROM vs_rate_hits WHERE k = ? AND at < (UTC_TIMESTAMP() - INTERVAL ? SECOND)')->execute([$key, $windowSec]);
        $st = $pdo->prepare('SELECT COUNT(*) FROM vs_rate_hits WHERE k = ?'); $st->execute([$key]);
        if ((int)$st->fetchColumn() >= $max) vslErr(429, 'RATE_LIMIT');
        $pdo->prepare('INSERT INTO vs_rate_hits (k, at) VALUES (?, UTC_TIMESTAMP())')->execute([$key]);
    }
}
if (!function_exists('vslAudit')) {
    function vslAudit(int $uid, string $action, array $meta = []): void {
        try {
            db()->prepare('INSERT INTO vs_lk_audit (user_id, action, meta, ip, created_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())')
                ->execute([$uid, mb_substr($action, 0, 64), json_encode($meta, JSON_UNESCAPED_UNICODE), inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '0.0.0.0')) ?: null]);
        } catch (Throwable $e) { error_log('vsl audit: ' . $e->getMessage()); }
    }
}
if (!function_exists('vslPhone')) {
    function vslPhone($raw, bool $any = false): ?string {
        if (!is_string($raw) && !is_int($raw)) return null;
        $s = substr((string)$raw, 0, 64);
        $d = (string)preg_replace('/\D+/', '', $s);
        $lead = (string)preg_replace('/[^\d+]+/', '', $s);
        if (strncmp($lead, '+7', 2) === 0) $d = substr($d, 1);
        elseif ($d !== '' && ($d[0] === '8' || $d[0] === '7') && strlen($d) === 11) $d = substr($d, 1);
        if (strlen($d) !== 10) return null;
        if (!$any && $d[0] !== '9') return null;
        if ($any && !preg_match('/^[349]\d{9}$/', $d)) return null;                   // коды России: 3xx, 4xx, 9xx (8-800 — не нужны)
        return '+7' . $d;
    }
}
if (!function_exists('vslPhoneNeed')) {
    function vslPhoneNeed($raw, bool $any = false): string {
        $p = vslPhone($raw, $any);
        if ($p === null) vslErr(422, 'PHONE_BAD', $any ? 'Номер: +7 и 10 цифр' : 'Номер: +7 и 10 цифр мобильного (начинается с 9)');
        return $p;
    }
}
if (!function_exists('vslPhoneKey')) {
    function vslPhoneKey(string $e164): string { return ltrim($e164, '+'); }
}
if (!function_exists('vslPhoneShow')) {
    function vslPhoneShow(?string $e164): string {
        $d = (string)preg_replace('/\D+/', '', (string)$e164);
        if (strlen($d) !== 11) return '';
        return '+7 (' . substr($d, 1, 3) . ') ' . substr($d, 4, 3) . '-' . substr($d, 7, 2) . '-' . substr($d, 9, 2);
    }
}
/* /VS_LK_COMMON_PATCH */

/* VS_LK_ADAPTERS */
if (!function_exists('tariff')) {
    function tariff(string $key, $default = null) {
        static $map = null, $def = null;
        if ($map === null) {
            $map = array();
            try { $st = db()->query("SELECT k, v FROM vs_settings WHERE k LIKE 'tariff.%'"); foreach ($st as $r) { $k = substr($r['k'], 7); $j = json_decode((string)$r['v'], true); $map[$k] = (json_last_error() === JSON_ERROR_NONE) ? $j : $r['v']; } } catch (Throwable $e) {}
        }
        if (array_key_exists($key, $map)) return $map[$key];
        if ($def === null) $def = array(
            'wallet' => array('min_topup' => 100, 'topup_bonus_tiers' => array(), 'topup_bonus_days' => 0),
            'verified_badge.private' => array('account_age_days' => 30, 'no_ban_days' => 90),
            'useful_actions.enabled' => true,
            'useful_actions.monthly_cap' => 100,
            'useful_actions.fast_reply_window_min' => 60,
            'bonuses.bonus_pay_cap_ratio' => 0.5,
        );
        return array_key_exists($key, $def) ? $def[$key] : $default;
    }
}
if (!function_exists('lkUserBrief')) {
    function lkUserBrief(int $uid): array {
        $u = array();
        try { $st = db()->prepare('SELECT name, avatar, city_id, phone_verified_at, email_verified_at, account_type, biz_check_status FROM users WHERE id = ? LIMIT 1'); $st->execute(array($uid)); $u = $st->fetch(PDO::FETCH_ASSOC) ?: array(); } catch (Throwable $e) {}
        $name = trim((string)($u['name'] ?? ''));
        $parts = $name !== '' ? preg_split('/\\s+/u', $name) : array();
        $bs = (string)($u['biz_check_status'] ?? '');
        $verif = 'none';
        if ($bs === 'approved' || $bs === 'done') $verif = 'done';
        elseif ($bs !== '' && $bs !== 'none') $verif = 'pending';
        elseif (!empty($u['phone_verified_at'])) $verif = 'done';
        return array(
            'first_name' => $parts ? (string)$parts[0] : '',
            'contact_confirmed' => (!empty($u['phone_verified_at']) || !empty($u['email_verified_at'])),
            'profile_filled' => ($name !== '' && !empty($u['city_id'])),
            'verification' => $verif,
        );
    }
}
if (!function_exists('messagesCounters')) {
    function messagesCounters(int $uid): array { return array('unread' => 0, 'new_chats' => 0); }
}
if (!function_exists('bonusBalanceKop')) {
    function bonusBalanceKop(int $uid): int {
        try { $st = db()->prepare('SELECT COALESCE(SUM(delta),0) FROM vs_bonus_ledger WHERE user_id = ?'); $st->execute(array($uid)); return (int)$st->fetchColumn(); }
        catch (Throwable $e) { return 0; }
    }
}
/* /VS_LK_ADAPTERS */
