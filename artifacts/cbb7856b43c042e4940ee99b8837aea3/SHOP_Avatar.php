<?php
// ВикСейл / VikSale /shop/ — Avatar: аватар покупателя (фото или видео до 5 с) и логотип магазина продавца (ОТЧЁТЫ/17, 26.10.2026). Автор: агент Claude.
// Хранение: закрытая папка <коробка>/data/avatars (вне корня сайта), случайные имена, выдача — только через контроллер /shop/avatar/<имя>/<вид>/ с проверкой доступа.
// Обработка: тип — по содержимому (finfo + сигнатура), фото перекодируется через GD (EXIF, геолокация и прочие метаданные не переносятся),
// видео — ffmpeg: отрезок 5 с, без звука и метаданных, 400×400 MP4 (H.264) + WebM, кадр-заставка WebP. Черновик (до «Сохранить») живёт не дольше часа.
// Кто видит: владелец — всегда; другие — только одобренный модератором аватар, если владелец дал согласие на показ имени и отметил «показывать аватар».
// Логотип магазина — публичный: всегда через проверку модератором. Каждый файл — через ботов ImgMod.
declare(strict_types=1);

namespace Shop;

final class Avatar
{
    public const PHOTO_MAX = 10 * 1024 * 1024;
    public const VIDEO_MAX = 20 * 1024 * 1024;
    public const MIN_SIDE = 200;
    public const OUT = 400;
    public const SMALL = 96;
    public const VIDEO_SEC = 5;
    public const SRC_MAX_SEC = 180;      // исходник длиннее 3 минут не принимаем (ползунок и предпросмотр)
    public const VIDEO_TARGET = 1100000; // ~1 МБ на файл
    private const PHOTO_MIME = ['image/jpeg' => 'jpg', 'image/png' => 'png', 'image/webp' => 'webp', 'image/heic' => 'heic', 'image/heif' => 'heic', 'image/heic-sequence' => 'heic', 'image/heif-sequence' => 'heic'];
    private const VIDEO_MIME = ['video/mp4' => 'mov', 'video/quicktime' => 'mov', 'video/x-m4v' => 'mov', 'video/3gpp' => 'mov', 'video/webm' => 'matroska', 'video/x-matroska' => 'matroska'];
    private const COLORS = ['#4F6D5A', '#5B6B8C', '#7A5C61', '#6B5E8A', '#4E6E78', '#806247', '#5E6B4A', '#76606F'];

    private static array $rows = [];

    // ---------- пути и строки ----------
    public static function root(): string { return dirname(__DIR__, 3) . '/data/avatars'; }

    private static function dir(string $name): string { return self::root() . '/' . substr($name, 0, 2); }

    /** Файлы аватара по виду: m (фото 400 или заставка видео), s (96), mp4, webm. */
    public static function file(string $name, string $v): string
    {
        $ext = ['m' => 'm.webp', 's' => 's.webp', 'mp4' => 'v.mp4', 'webm' => 'v.webm'][$v] ?? 'x';
        return self::dir($name) . '/' . $name . '-' . $ext;
    }

    public static function url(string $name, string $v): string { return '/shop/avatar/' . $name . '/' . $v . '/'; }

    public static function enabled(): bool { return Flags::on('shop.avatar.enabled'); }

    /** Видео-аватар доступен: флаг + ffmpeg и ffprobe на сервере. */
    public static function videoEnabled(): bool { return self::enabled() && Flags::on('shop.avatar.video') && Ffmpeg::available() && Ffmpeg::available('ffprobe'); }

    public static function row(string $kind, int $id): ?array
    {
        $k = $kind . ':' . $id;
        if (!array_key_exists($k, self::$rows)) {
            try { self::$rows[$k] = Db::row('SELECT * FROM vs_shop_avatars WHERE owner_kind = ? AND owner_id = ?', [$kind, $id]); }
            catch (\PDOException) { self::$rows[$k] = null; } // таблицы нет — миграция не прогнана: везде инициалы
        }
        return self::$rows[$k];
    }

    /** Текущий файл есть (не удалён и не отклонён). */
    public static function has(?array $r): bool { return $r !== null && !empty($r['name']) && in_array($r['status'], ['private', 'pending', 'approved'], true); }

    // ---------- показ ----------
    public static function initials(string $name): string
    {
        $name = trim(preg_replace('~[^\p{L}\p{N}\s]+~u', ' ', $name) ?? '');
        if ($name === '' || preg_match('~^\d~', $name)) return 'П';
        $w = preg_split('~\s+~u', $name) ?: [];
        $i = mb_strtoupper(mb_substr($w[0], 0, 1));
        if (isset($w[1]) && $w[1] !== '') $i .= mb_strtoupper(mb_substr($w[1], 0, 1));
        return $i;
    }

    public static function color(string $seed): string { return self::COLORS[crc32($seed) % count(self::COLORS)]; }

    /**
     * Круг аватара. $own — показываем владельцу (видно всё, кроме отклонённого); иначе — только одобренное и разрешённое к показу.
     * $video — видео играет (кабинет); иначе показывается кадр. Размер фиксирован (без «прыжков» вёрстки).
     */
    public static function html(string $kind, int $id, int $size, string $label, bool $own, bool $video = false, string $extraClass = ''): string
    {
        $r = self::enabled() ? self::row($kind, $id) : null;
        $show = self::has($r) && ($own || self::publicOk($r));
        $e = static fn($s) => View::e((string)$s);
        $cls = 'vava' . ($extraClass !== '' ? ' ' . $extraClass : '');
        $st = 'width:' . $size . 'px;height:' . $size . 'px;--ava-c:' . self::color($kind . $id) . ';font-size:' . max(10, (int)round($size * 0.38)) . 'px';
        $ini = '<span class="ava-i" aria-hidden="true">' . $e(self::initials($label)) . '</span>';
        if (!$show) return '<span class="' . $cls . '" style="' . $st . '" role="img" aria-label="' . $e($label) . '">' . $ini . '</span>';
        $v = $size <= 48 ? 's' : 'm';
        $img = '<img src="' . $e(self::url($r['name'], $v)) . '" width="' . $size . '" height="' . $size . '" alt="" decoding="async"' . ($size > 48 ? ' loading="lazy"' : '') . '>';
        $vid = '';
        if ($video && $r['kind'] === 'video' && Flags::on('shop.avatar.video')) {
            $vid = '<video class="ava-vid" muted loop playsinline preload="none" width="' . $size . '" height="' . $size . '" poster="' . $e(self::url($r['name'], 'm')) . '" data-ava-video aria-hidden="true" tabindex="-1">'
                . '<source data-src="' . $e(self::url($r['name'], 'webm')) . '" type="video/webm"><source data-src="' . $e(self::url($r['name'], 'mp4')) . '" type="video/mp4"></video>';
        }
        return '<span class="' . $cls . ' ava-has" style="' . $st . '" role="img" aria-label="' . $e($label) . '">' . $ini . $img . $vid . '</span>';
    }

    /** Можно ли показывать аватар другим. */
    public static function publicOk(array $r): bool
    {
        if ($r['status'] !== 'approved' || empty($r['name'])) return false;
        if ($r['owner_kind'] === 'seller') return true;
        return (int)$r['show_public'] === 1 && self::nameConsent((int)$r['owner_id']);
    }

    /** Действует ли согласие на показ имени (последняя запись «publish» — «дал»). */
    public static function nameConsent(int $uid): bool
    {
        static $c = [];
        if (!isset($c[$uid])) {
            try { $c[$uid] = Db::val("SELECT action FROM vs_shop_consents WHERE user_id = ? AND kind = 'publish' ORDER BY id DESC LIMIT 1", [$uid]) === 'given'; }
            catch (\PDOException) { $c[$uid] = false; }
        }
        return $c[$uid];
    }

    /** Подпись под отзывом/вопросом: кружок только у авторов с показанным именем, отметкой «показывать аватар» и согласием. До одобрения — инициалы. */
    public static function byline(int $uid, string $author, int $size = 32): string
    {
        if ($uid <= 0 || $author === '' || $author === 'Покупатель' || !self::enabled()) return '';
        $r = self::row('user', $uid);
        if ($r === null || (int)$r['show_public'] !== 1 || !self::nameConsent($uid)) return '';
        return self::html('user', $uid, $size, $author, false, false, 'ava-by');
    }

    // ---------- загрузка: черновик ----------
    private static function draftDir(): string
    {
        $d = self::root() . '/_draft';
        if (!is_dir($d)) @mkdir($d, 0700, true);
        self::guard();
        foreach (glob($d . '/*') ?: [] as $f) if (@filemtime($f) < time() - 3600) @unlink($f); // черновики старше часа
        return $d;
    }

    private static function guard(): void
    {
        $r = self::root();
        if (!is_dir($r)) @mkdir($r, 0700, true);
        if (!is_file($r . '/.htaccess')) @file_put_contents($r . '/.htaccess', "Require all denied\n");
    }

    /** Лимиты частоты: 10 загрузок в час и 30 в сутки на владельца, 30 в час на адрес. */
    public static function rateOk(string $who): bool
    {
        return Http::rate('ava_up_h', 10, 3600, $who) && Http::rate('ava_up_d', 30, 86400, $who) && Http::rate('ava_up_ip', 30, 3600);
    }

    private static function upErr(array $f, int $max, string $what): void
    {
        $e = (int)($f['error'] ?? UPLOAD_ERR_NO_FILE);
        if ($e === UPLOAD_ERR_INI_SIZE || $e === UPLOAD_ERR_FORM_SIZE) throw new \RuntimeException($what . ' больше ' . (int)($max / 1048576) . ' МБ.');
        if ($e !== UPLOAD_ERR_OK || !is_uploaded_file((string)($f['tmp_name'] ?? ''))) throw new \RuntimeException('Файл не получен. Попробуйте ещё раз.');
        $size = (int)($f['size'] ?? 0);
        if ($size <= 0) throw new \RuntimeException('Файл пустой.');
        if ($size > $max) throw new \RuntimeException($what . ' больше ' . (int)($max / 1048576) . ' МБ.');
    }

    /** HEIC/HEIF по сигнатуре: «ftyp» + бренд heic/heix/mif1/msf1/heim/heis/hevc. */
    private static function isHeic(string $path): bool
    {
        $h = (string)@file_get_contents($path, false, null, 0, 32);
        return substr($h, 4, 4) === 'ftyp' && preg_match('~heic|heix|hevc|heim|heis|mif1|msf1~', substr($h, 8, 24)) === 1;
    }

    /** Шаг 1 (фото): проверить, прочитать, повернуть по EXIF, уменьшить до 1200 и сохранить черновик WebP. */
    public static function draftPhoto(string $kind, int $id, array $f): array
    {
        self::upErr($f, self::PHOTO_MAX, 'Фото');
        $tmp = (string)$f['tmp_name'];
        $mime = (new \finfo(FILEINFO_MIME_TYPE))->file($tmp) ?: '';
        if (!isset(self::PHOTO_MIME[$mime]) && self::isHeic($tmp)) $mime = 'image/heic';
        if (!isset(self::PHOTO_MIME[$mime])) throw new \RuntimeException('Это не фото. Подходят JPG, PNG, WebP или HEIC.');
        $img = null;
        if (self::PHOTO_MIME[$mime] === 'heic') {
            if (!self::isHeic($tmp)) throw new \RuntimeException('Файл HEIC повреждён.');
            if (!Ffmpeg::available()) throw new \RuntimeException('HEIC на сервере не читается. Сохраните фото как JPG (на iPhone: «Настройки → Камера → Форматы → Наиболее совместимые») и загрузите снова.');
            $png = dirname(__DIR__, 3) . '/tmp/heic_' . bin2hex(random_bytes(6)) . '.png';
            Ffmpeg::run([Ffmpeg::bin(), '-nostdin', '-hide_banner', '-loglevel', 'error', '-protocol_whitelist', 'file', '-f', 'mov', '-i', $tmp, '-frames:v', '1', '-y', $png], 30);
            if (is_file($png)) { $img = ImgMod::open($png); @unlink($png); }
            if ($img === null) throw new \RuntimeException('Не удалось прочитать HEIC. Сохраните фото как JPG и загрузите снова.');
        } else {
            $info = @getimagesize($tmp);
            if ($info === false) throw new \RuntimeException('Не удалось прочитать изображение.');
            if ($info[0] > 12000 || $info[1] > 12000 || $info[0] * $info[1] > Media::MAX_PIXELS) throw new \RuntimeException('Фото слишком большое: не больше 25 мегапикселей. Уменьшите его и загрузите снова.');
            $img = match ($mime) { 'image/jpeg' => @imagecreatefromjpeg($tmp), 'image/png' => @imagecreatefrompng($tmp), 'image/webp' => @imagecreatefromwebp($tmp) };
            if (!$img instanceof \GdImage) throw new \RuntimeException('Не удалось прочитать изображение.');
            if ($mime === 'image/jpeg' && function_exists('exif_read_data')) {
                $o = (int)(@exif_read_data($tmp)['Orientation'] ?? 1);
                $img = match ($o) { 3 => imagerotate($img, 180, 0), 6 => imagerotate($img, -90, 0), 8 => imagerotate($img, 90, 0), default => $img };
            }
        }
        $w = imagesx($img); $h = imagesy($img);
        if ($w < self::MIN_SIDE || $h < self::MIN_SIDE) throw new \RuntimeException('Фото слишком маленькое: нужно от 200×200 пикселей, у вас ' . $w . '×' . $h . '.');
        $k = min(1, 1200 / max($w, $h));
        $dw = (int)round($w * $k); $dh = (int)round($h * $k);
        $dst = imagecreatetruecolor($dw, $dh);
        imagefill($dst, 0, 0, imagecolorallocate($dst, 255, 255, 255));
        imagecopyresampled($dst, $img, 0, 0, 0, 0, $dw, $dh, $w, $h);
        $tok = bin2hex(random_bytes(16));
        imagewebp($dst, self::draftDir() . '/' . $tok . '.webp', 86);
        self::setDraft(['tok' => $tok, 'kind' => $kind, 'id' => $id, 'media' => 'photo', 'w' => $dw, 'h' => $dh, 'ts' => time()]);
        return ['draft' => $tok, 'preview' => '/shop/avatar/draft/' . $tok . '/', 'w' => $dw, 'h' => $dh];
    }

    /** Шаг 1 (видео): проверить по содержимому и через ffprobe; ≤ 5 с — сразу готово к сохранению, длиннее — предпросмотр 360p для ползунка. */
    public static function draftVideo(string $kind, int $id, array $f): array
    {
        if (!self::videoEnabled()) throw new \RuntimeException('Видео-аватар временно недоступен. Фото можно загрузить.');
        self::upErr($f, self::VIDEO_MAX, 'Видео');
        $tmp = (string)$f['tmp_name'];
        $mime = (new \finfo(FILEINFO_MIME_TYPE))->file($tmp) ?: '';
        $fmt = self::VIDEO_MIME[$mime] ?? null;
        if ($fmt === null) throw new \RuntimeException('Это не видео. Подходят MP4, MOV или WebM.');
        $tok = bin2hex(random_bytes(16));
        $src = self::draftDir() . '/' . $tok . '.src';
        if (!move_uploaded_file($tmp, $src)) throw new \RuntimeException('Файл не сохранился. Попробуйте ещё раз.');
        $p = Ffmpeg::probe($src, $fmt);
        if ($p === null || $p['duration'] <= 0.2) { @unlink($src); throw new \RuntimeException('Видео не читается. Сохраните его как MP4 и загрузите снова.'); }
        if ($p['duration'] > self::SRC_MAX_SEC) { @unlink($src); throw new \RuntimeException('Видео длиннее 3 минут. Обрежьте его на телефоне и загрузите снова.'); }
        if (min($p['width'], $p['height']) < self::MIN_SIDE) { @unlink($src); throw new \RuntimeException('Видео слишком маленькое: нужно от 200×200 пикселей.'); }
        $d = ['tok' => $tok, 'kind' => $kind, 'id' => $id, 'media' => 'video', 'fmt' => $fmt, 'dur' => round($p['duration'], 2), 'audio' => $p['audio'], 'ts' => time()];
        $out = ['draft' => $tok, 'duration' => $d['dur'], 'audio' => $p['audio'], 'short' => $p['duration'] <= self::VIDEO_SEC + 0.05];
        if (!$out['short']) {
            $pv = self::draftDir() . '/' . $tok . '.pv.mp4';
            [$c] = Ffmpeg::run([Ffmpeg::bin(), '-nostdin', '-hide_banner', '-loglevel', 'error', '-protocol_whitelist', 'file', '-f', $fmt, '-i', $src, '-map', '0:v:0', '-an', '-sn', '-dn', '-map_metadata', '-1',
                '-vf', "crop='min(iw,ih)':'min(iw,ih)',scale=320:320,fps=24,format=yuv420p", '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '32', '-movflags', '+faststart', '-y', $pv], 120);
            if ($c !== 0 || !is_file($pv)) { @unlink($src); throw new \RuntimeException('Не удалось подготовить видео. Попробуйте другой файл (MP4).'); }
            $out['preview'] = '/shop/avatar/draft/' . $tok . '/';
        }
        self::setDraft($d);
        return $out;
    }

    private static function setDraft(array $d): void
    {
        if (session_status() !== PHP_SESSION_ACTIVE) Adapters::csrfToken();
        $old = $_SESSION['ava_draft'] ?? null;
        if (is_array($old) && ($old['tok'] ?? '') !== $d['tok']) self::dropDraft($old);
        $_SESSION['ava_draft'] = $d;
    }

    private static function dropDraft(array $d): void
    {
        if (!preg_match('~^[a-f0-9]{32}$~', (string)($d['tok'] ?? ''))) return;
        foreach (glob(self::root() . '/_draft/' . $d['tok'] . '.*') ?: [] as $f) @unlink($f);
    }

    /** Черновик текущей сессии для владельца ($kind/$id) или null. */
    public static function draft(string $kind, int $id, string $tok): ?array
    {
        if (session_status() !== PHP_SESSION_ACTIVE) Adapters::csrfToken();
        $d = $_SESSION['ava_draft'] ?? null;
        if (!is_array($d) || !hash_equals((string)($d['tok'] ?? ''), $tok) || $d['kind'] !== $kind || (int)$d['id'] !== $id || (int)$d['ts'] < time() - 3600) return null;
        return $d;
    }

    /** Отдать предпросмотр черновика (только своему владельцу — проверяет вызывающий через draft()). */
    public static function draftFile(array $d): string
    {
        return self::root() . '/_draft/' . $d['tok'] . ($d['media'] === 'photo' ? '.webp' : '.pv.mp4');
    }

    // ---------- загрузка: сохранить ----------
    /** Шаг 2 (фото): обрезка по кругу (x, y, s — доли от ширины/высоты черновика), итог 400×400 и 96×96 WebP. */
    public static function savePhoto(string $kind, int $id, string $tok, float $x, float $y, float $s, ?int $uid): array
    {
        $d = self::draft($kind, $id, $tok);
        if ($d === null || $d['media'] !== 'photo') throw new \RuntimeException('Черновик устарел. Загрузите фото ещё раз.');
        $src = ImgMod::open(self::draftFile($d));
        if ($src === null) throw new \RuntimeException('Черновик устарел. Загрузите фото ещё раз.');
        $w = imagesx($src); $h = imagesy($src);
        $side = (int)round(max(0.05, min(1, $s)) * min($w, $h));
        $side = max(min(self::MIN_SIDE, min($w, $h)), min($side, min($w, $h)));
        $cx = (int)round(max(0, min(1, $x)) * $w); $cy = (int)round(max(0, min(1, $y)) * $h);
        $cx = max(0, min($w - $side, $cx)); $cy = max(0, min($h - $side, $cy));
        $name = bin2hex(random_bytes(16));
        $dir = self::dir($name);
        if (!is_dir($dir)) @mkdir($dir, 0700, true);
        self::guard();
        foreach (['m' => self::OUT, 's' => self::SMALL] as $v => $px) {
            $dst = imagecreatetruecolor($px, $px);
            imagefill($dst, 0, 0, imagecolorallocate($dst, 255, 255, 255));
            imagecopyresampled($dst, $src, 0, 0, $cx, $cy, $px, $px, $side, $side);
            imagewebp($dst, self::file($name, $v), $px > 100 ? 82 : 80);
            Media::stripMeta(self::file($name, $v));
        }
        self::dropDraft($d); unset($_SESSION['ava_draft']);
        return self::install($kind, $id, 'photo', $name, null, $uid);
    }

    /** Шаг 2 (видео): отрезок [start; start+5], без звука и метаданных, 400×400 MP4 + WebM, заставка WebP. */
    public static function saveVideo(string $kind, int $id, string $tok, float $start, ?int $uid): array
    {
        $d = self::draft($kind, $id, $tok);
        if ($d === null || $d['media'] !== 'video') throw new \RuntimeException('Черновик устарел. Загрузите видео ещё раз.');
        if (!self::videoEnabled()) throw new \RuntimeException('Видео-аватар временно недоступен. Фото можно загрузить.');
        $dur = (float)$d['dur'];
        $start = max(0.0, min($start, max(0.0, $dur - self::VIDEO_SEC)));
        $len = min((float)self::VIDEO_SEC, $dur - $start);
        $srcFile = self::root() . '/_draft/' . $d['tok'] . '.src';
        $name = bin2hex(random_bytes(16));
        $dir = self::dir($name);
        if (!is_dir($dir)) @mkdir($dir, 0700, true);
        self::guard();
        $in = ['-nostdin', '-hide_banner', '-loglevel', 'error', '-protocol_whitelist', 'file', '-f', (string)$d['fmt'], '-ss', sprintf('%.2F', $start), '-t', sprintf('%.2F', $len), '-i', $srcFile];
        $vf = "crop='min(iw,ih)':'min(iw,ih)',scale=400:400:flags=lanczos,fps=30,format=yuv420p,setsar=1";
        $strip = ['-map', '0:v:0', '-an', '-sn', '-dn', '-map_metadata', '-1', '-map_chapters', '-1', '-fflags', '+bitexact', '-flags:v', '+bitexact'];
        $ok = false;
        foreach ([[27, 1400, 36], [32, 900, 42]] as [$crf, $max, $vcrf]) { // вторая попытка — сильнее сжатие, если вышло больше ~1 МБ
            [$c1] = Ffmpeg::run(array_merge([Ffmpeg::bin()], $in, $strip, ['-vf', $vf, '-c:v', 'libx264', '-preset', 'veryfast', '-profile:v', 'main', '-crf', (string)$crf, '-maxrate', $max . 'k', '-bufsize', (2 * $max) . 'k', '-movflags', '+faststart', '-y', '-f', 'mp4', self::file($name, 'mp4')]), 120);
            [$c2] = Ffmpeg::run(array_merge([Ffmpeg::bin()], $in, $strip, ['-vf', $vf, '-c:v', 'libvpx-vp9', '-b:v', $max . 'k', '-crf', (string)$vcrf, '-deadline', 'good', '-cpu-used', '4', '-row-mt', '1', '-y', '-f', 'webm', self::file($name, 'webm')]), 180);
            if ($c1 !== 0 || $c2 !== 0) break;
            $ok = true;
            if ((int)@filesize(self::file($name, 'mp4')) <= self::VIDEO_TARGET && (int)@filesize(self::file($name, 'webm')) <= self::VIDEO_TARGET) break;
        }
        $png = dirname(__DIR__, 3) . '/tmp/ava_' . $name . '.png';
        if ($ok) Ffmpeg::run(array_merge([Ffmpeg::bin()], $in, ['-vf', $vf, '-frames:v', '1', '-y', $png]), 30);
        $poster = is_file($png) ? ImgMod::open($png) : null;
        @unlink($png);
        if (!$ok || $poster === null) { self::removeFiles($name); throw new \RuntimeException('Не удалось обработать видео. Попробуйте другой файл (MP4).'); }
        foreach (['m' => self::OUT, 's' => self::SMALL] as $v => $px) {
            $dst = imagecreatetruecolor($px, $px);
            imagecopyresampled($dst, $poster, 0, 0, 0, 0, $px, $px, imagesx($poster), imagesy($poster));
            imagewebp($dst, self::file($name, $v), 80);
            Media::stripMeta(self::file($name, $v));
        }
        self::dropDraft($d); unset($_SESSION['ava_draft']);
        return self::install($kind, $id, 'video', $name, round($len, 2), $uid);
    }

    /** Поставить новый файл: старый удаляется, файл проходит ботов ImgMod, статус — по итогу. */
    private static function install(string $kind, int $id, string $media, string $name, ?float $dur, ?int $uid): array
    {
        $old = self::row($kind, $id);
        $show = $kind === 'seller' ? 1 : (int)($old['show_public'] ?? 0);
        $bytes = 0; foreach (['m', 's', 'mp4', 'webm'] as $v) $bytes += (int)@filesize(self::file($name, $v));
        Db::exec("INSERT INTO vs_shop_avatars (owner_kind, owner_id, kind, name, status, show_public, bytes, duration, reason) VALUES (?,?,?,?, 'private', ?, ?, ?, '')
            ON DUPLICATE KEY UPDATE kind = VALUES(kind), name = VALUES(name), status = 'private', bytes = VALUES(bytes), duration = VALUES(duration), reason = '', decided_by = NULL, decided_at = NULL",
            [$kind, $id, $media, $name, $show, $bytes, $dur]);
        if (self::has($old)) self::removeFiles((string)$old['name']);
        $rid = (int)Db::val('SELECT id FROM vs_shop_avatars WHERE owner_kind = ? AND owner_id = ?', [$kind, $id]);
        $src = $kind === 'seller' ? 'seller_logo' : 'avatar';
        Db::exec("UPDATE vs_shop_imgmod_checks SET status = 'gone' WHERE src_kind = ? AND src_id = ? AND status IN ('manual','auto_ok','approved')", [$src, $rid]); // прежний файл больше не на проверке
        $chk = ImgMod::check($src, $rid, $uid, $media, $media === 'video' ? self::file($name, 'mp4') : self::file($name, 'm'), $show === 1);
        $status = match ($chk['status']) { 'manual' => 'pending', 'auto_ok' => 'private', default => 'rejected' };
        if ($chk['status'] === 'quarantine') {
            ImgMod::quarantine((int)$chk['id'], self::filesOf($name), $uid, $src . '#' . $rid);
            Db::exec("UPDATE vs_shop_avatars SET name = NULL, status = 'rejected', reason = ? WHERE id = ?", ['Файл не принят', $rid]);
        } elseif ($status === 'rejected') {
            self::removeFiles($name);
            Db::exec("UPDATE vs_shop_avatars SET name = NULL, status = 'rejected', reason = ? WHERE id = ?", [mb_substr($chk['user_msg'], 0, 255), $rid]);
        } else {
            Db::exec('UPDATE vs_shop_avatars SET status = ? WHERE id = ?', [$status, $rid]);
        }
        self::log($kind, $id, 'upload_' . $media, $chk['verdict'] . ' → ' . $chk['status'], $uid);
        unset(self::$rows[$kind . ':' . $id]);
        return ['ok' => $status !== 'rejected', 'status' => $status, 'msg' => $status === 'rejected' ? $chk['user_msg'] : ($status === 'pending' ? ($kind === 'seller' ? 'Логотип сохранён и отправлен на проверку. До одобрения покупатели видят инициалы.' : 'Аватар сохранён. Вы видите его сразу; другим он покажется после проверки модератором.') : 'Аватар сохранён. Его видите только вы.')];
    }

    private static function filesOf(string $name): array
    {
        return array_values(array_filter(array_map(fn($v) => self::file($name, $v), ['m', 's', 'mp4', 'webm']), 'is_file'));
    }

    /** Файлы источника для карантина (ImgMod::decide). */
    public static function filesFor(string $srcKind, int $rid): array
    {
        $r = Db::row('SELECT name FROM vs_shop_avatars WHERE id = ?', [$rid]);
        return $r !== null && !empty($r['name']) ? self::filesOf((string)$r['name']) : [];
    }

    private static function removeFiles(string $name): void
    {
        if (!preg_match('~^[a-f0-9]{32}$~', $name)) return;
        foreach (['m', 's', 'mp4', 'webm'] as $v) @unlink(self::file($name, $v));
    }

    // ---------- действия владельца ----------
    public static function delete(string $kind, int $id, ?int $uid): void
    {
        $r = self::row($kind, $id);
        if ($r === null) return;
        if (!empty($r['name'])) self::removeFiles((string)$r['name']);
        Db::exec("UPDATE vs_shop_avatars SET name = NULL, status = 'none', kind = 'photo', reason = '', bytes = 0, duration = NULL WHERE id = ?", [(int)$r['id']]);
        Db::exec("UPDATE vs_shop_imgmod_checks SET status = 'gone' WHERE src_kind = ? AND src_id = ? AND status IN ('manual','auto_ok','approved')", [$kind === 'seller' ? 'seller_logo' : 'avatar', (int)$r['id']]);
        self::log($kind, $id, 'delete', '', $uid);
        unset(self::$rows[$kind . ':' . $id]);
    }

    /** «Показывать аватар под отзывами и вопросами»: включение — аватар уходит на проверку человеком. */
    public static function setShowPublic(int $uid, bool $on): string
    {
        Db::exec('INSERT INTO vs_shop_avatars (owner_kind, owner_id, show_public) VALUES (\'user\', ?, ?) ON DUPLICATE KEY UPDATE show_public = VALUES(show_public)', [$uid, (int)$on]);
        unset(self::$rows['user:' . $uid]);
        $r = self::row('user', $uid);
        self::log('user', $uid, $on ? 'show_on' : 'show_off', '', $uid);
        if (!self::has($r)) return $on ? 'Отметка сохранена. Когда загрузите аватар, он пройдёт проверку модератором.' : 'Отметка снята.';
        if ($on && $r['status'] === 'private') {
            $file = $r['kind'] === 'video' ? self::file((string)$r['name'], 'mp4') : self::file((string)$r['name'], 'm');
            $chk = ImgMod::check('avatar', (int)$r['id'], $uid, (string)$r['kind'], $file, true);
            Db::exec("UPDATE vs_shop_avatars SET status = 'pending' WHERE id = ?", [(int)$r['id']]);
            return 'Аватар отправлен на проверку. До одобрения под отзывами видны инициалы.' . ($chk['verdict'] === 'suspicious' ? '' : '');
        }
        if (!$on && $r['status'] === 'approved') Db::exec("UPDATE vs_shop_avatars SET status = 'private' WHERE id = ?", [(int)$r['id']]);
        if (!$on && $r['status'] === 'pending') { // ждал проверки только из-за показа другим — снимаем с очереди, если боты сочли файл чистым
            $v = Db::val("SELECT verdict FROM vs_shop_imgmod_checks WHERE src_kind = 'avatar' AND src_id = ? AND status = 'manual' ORDER BY id DESC LIMIT 1", [(int)$r['id']]);
            if ($v === 'clean') { Db::exec("UPDATE vs_shop_imgmod_checks SET status = 'gone' WHERE src_kind = 'avatar' AND src_id = ? AND status = 'manual'", [(int)$r['id']]); Db::exec("UPDATE vs_shop_avatars SET status = 'private' WHERE id = ?", [(int)$r['id']]); }
        }
        return $on ? 'Отметка сохранена.' : 'Аватар больше не показывается другим.';
    }

    /** Решение модератора (ImgMod::decide). $srcId — id строки vs_shop_avatars. */
    public static function moderated(int $srcId, string $act, string $reason, ?array $admin, string $srcKind = 'avatar'): void
    {
        $r = Db::row('SELECT * FROM vs_shop_avatars WHERE id = ?', [$srcId]);
        if ($r === null) return;
        $uid = $r['owner_kind'] === 'user' ? (int)$r['owner_id'] : (int)(Db::val("SELECT user_id FROM vs_shop_seller_users WHERE company_id = ? AND role = 'owner' ORDER BY created_at LIMIT 1", [(int)$r['owner_id']]) ?: 0);
        $what = $r['owner_kind'] === 'seller' ? 'Логотип магазина' : 'Аватар';
        if ($act === 'approve' && $r['status'] === 'pending') {
            Db::exec("UPDATE vs_shop_avatars SET status = 'approved', decided_by = ?, decided_at = NOW() WHERE id = ?", [$admin['id'] ?? null, $srcId]);
            if ($uid && class_exists(Inbox::class)) Inbox::push($uid, 'system', $what . ' одобрен', $r['owner_kind'] === 'seller' ? 'Покупатели видят логотип на странице магазина.' : 'Аватар показывается рядом с вашим именем под отзывами и вопросами.', $r['owner_kind'] === 'seller' ? '/shop/seller/' : '/shop/account/');
        } elseif ($act === 'reject') {
            if (!empty($r['name'])) self::removeFiles((string)$r['name']);
            Db::exec("UPDATE vs_shop_avatars SET name = NULL, status = 'rejected', reason = ?, decided_by = ?, decided_at = NOW() WHERE id = ?", [mb_substr($reason, 0, 255), $admin['id'] ?? null, $srcId]);
            if ($uid && class_exists(Inbox::class)) Inbox::push($uid, 'system', $what . ' не прошёл проверку', 'Причина: ' . $reason . '. Загрузите другой файл в окне «Аватар».', $r['owner_kind'] === 'seller' ? '/shop/seller/' : '/shop/account/');
        } elseif ($act === 'quarantine') {
            Db::exec("UPDATE vs_shop_avatars SET name = NULL, status = 'rejected', reason = 'Файл не принят', decided_by = ?, decided_at = NOW() WHERE id = ?", [$admin['id'] ?? null, $srcId]);
        }
        self::log((string)$r['owner_kind'], (int)$r['owner_id'], 'mod_' . $act, mb_substr($reason, 0, 200), $admin['id'] ?? null);
    }

    // ---------- удаление аккаунта и копия данных ----------
    /** Удаление аккаунта (152-ФЗ): файлы, строка аватара, журнал аватара, проверки без инцидентов. Инциденты хранятся — для правоохранительных органов. */
    public static function purge(string $kind, int $id): void
    {
        try {
            $r = Db::row('SELECT * FROM vs_shop_avatars WHERE owner_kind = ? AND owner_id = ?', [$kind, $id]);
            if ($r !== null) {
                if (!empty($r['name'])) self::removeFiles((string)$r['name']);
                Db::exec("DELETE FROM vs_shop_imgmod_checks WHERE src_kind = ? AND src_id = ? AND status <> 'quarantine'", [$kind === 'seller' ? 'seller_logo' : 'avatar', (int)$r['id']]);
                Db::exec('DELETE FROM vs_shop_avatars WHERE id = ?', [(int)$r['id']]);
            }
            Db::exec('DELETE FROM vs_shop_avatar_log WHERE owner_kind = ? AND owner_id = ?', [$kind, $id]);
        } catch (\PDOException $e) { error_log('[shop-avatar] purge: ' . $e->getMessage()); }
        unset(self::$rows[$kind . ':' . $id]);
    }

    /** «Скачать мои данные»: сведения об аватаре и сами файлы (base64). */
    public static function export(int $uid): array
    {
        try { $r = Db::row("SELECT * FROM vs_shop_avatars WHERE owner_kind = 'user' AND owner_id = ?", [$uid]); } catch (\PDOException) { return []; }
        if ($r === null) return [];
        $out = ['type' => $r['kind'], 'status' => $r['status'], 'show_under_reviews' => (bool)$r['show_public'], 'duration_sec' => $r['duration'], 'moderation_reason' => $r['reason'], 'updated_at' => $r['updated_at'], 'files' => []];
        if (!empty($r['name'])) foreach (['m' => 'image/webp', 'mp4' => 'video/mp4'] as $v => $mime) {
            $f = self::file((string)$r['name'], $v);
            if (is_file($f)) $out['files'][] = ['mime' => $mime, 'data_base64' => base64_encode((string)file_get_contents($f))];
        }
        $out['history'] = Db::rows("SELECT act, note, ts FROM vs_shop_avatar_log WHERE owner_kind = 'user' AND owner_id = ? ORDER BY id DESC LIMIT 100", [$uid]);
        return $out;
    }

    // ---------- выдача файлов ----------
    /** /shop/avatar/<имя>/<вид>/ и /shop/avatar/draft/<токен>/ — с проверкой доступа. */
    public static function serve(array $segs): never
    {
        $user = Adapters::user();
        if (($segs[0] ?? '') === 'draft' && count($segs) === 2 && preg_match('~^[a-f0-9]{32}$~', $segs[1])) {
            if (session_status() !== PHP_SESSION_ACTIVE) Adapters::csrfToken();
            $d = $_SESSION['ava_draft'] ?? null;
            if (!is_array($d) || $user === null || !hash_equals((string)$d['tok'], $segs[1]) || !self::ownerOf($user, (string)$d['kind'], (int)$d['id'])) Http::notFound();
            self::stream(self::draftFile($d), $d['media'] === 'photo' ? 'image/webp' : 'video/mp4', 'private, no-store');
        }
        if (count($segs) !== 2 || !preg_match('~^[a-f0-9]{32}$~', $segs[0]) || !in_array($segs[1], ['m', 's', 'mp4', 'webm'], true)) Http::notFound();
        $r = Db::row('SELECT * FROM vs_shop_avatars WHERE name = ?', [$segs[0]]);
        if ($r === null || !self::has($r)) Http::notFound();
        $pub = self::publicOk($r);
        $own = $user !== null && self::ownerOf($user, (string)$r['owner_kind'], (int)$r['owner_id']);
        if (!$pub && !$own && !($user !== null && Admin::can($user))) Http::notFound();
        $mime = ['m' => 'image/webp', 's' => 'image/webp', 'mp4' => 'video/mp4', 'webm' => 'video/webm'][$segs[1]];
        self::stream(self::file($segs[0], $segs[1]), $mime, $pub ? 'public, max-age=86400' : 'private, max-age=3600');
    }

    private static function ownerOf(array $user, string $kind, int $id): bool
    {
        if ($kind === 'user') return (int)$user['id'] === $id;
        $s = Seller::current($user);
        return $s !== null && (int)$s['id'] === $id;
    }

    /** Отдача файла с поддержкой Range (Safari играет видео только так). */
    private static function stream(string $f, string $mime, string $cache): never
    {
        if (!is_file($f)) Http::notFound();
        $size = (int)filesize($f);
        while (ob_get_level() > 0) ob_end_clean();
        header('Content-Type: ' . $mime);
        header('Cache-Control: ' . $cache);
        header('Content-Disposition: inline');
        header('Accept-Ranges: bytes');
        header('X-Content-Type-Options: nosniff');
        $from = 0; $to = $size - 1;
        if (preg_match('~^bytes=(\d*)-(\d*)$~', (string)($_SERVER['HTTP_RANGE'] ?? ''), $m) && ($m[1] !== '' || $m[2] !== '')) {
            if ($m[1] === '') { $from = max(0, $size - (int)$m[2]); } else { $from = (int)$m[1]; if ($m[2] !== '') $to = min($to, (int)$m[2]); }
            if ($from > $to || $from >= $size) { http_response_code(416); header('Content-Range: bytes */' . $size); exit; }
            http_response_code(206);
            header('Content-Range: bytes ' . $from . '-' . $to . '/' . $size);
        }
        header('Content-Length: ' . ($to - $from + 1));
        $h = fopen($f, 'rb');
        fseek($h, $from);
        $left = $to - $from + 1;
        while ($left > 0 && !feof($h)) { $chunk = (string)fread($h, min(65536, $left)); echo $chunk; $left -= strlen($chunk); }
        fclose($h);
        exit;
    }

    private static function log(string $kind, int $id, string $act, string $note, ?int $by): void
    {
        try { Db::exec('INSERT INTO vs_shop_avatar_log (owner_kind, owner_id, act, note, by_user) VALUES (?,?,?,?,?)', [$kind, $id, mb_substr($act, 0, 24), mb_substr($note, 0, 255), $by]); }
        catch (\PDOException $e) { error_log('[shop-avatar] ' . $e->getMessage()); }
    }
}
