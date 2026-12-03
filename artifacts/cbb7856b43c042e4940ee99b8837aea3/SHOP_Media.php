<?php
// ВикСейл / VikSale /shop/ — Media: щит загрузок и конвейер фото (AVIF + WebP + JPEG, 3 размера, превью). Автор: агент Claude, 25.10.2026.
// Правила: белый список типов по содержимому (finfo), лимит размера, перекодирование через GD (= EXIF и скрытое содержимое отбрасываются),
// случайные имена, каталог без PHP (.htaccess), пути только через Media::url(). Оригинал пользователя на диск не кладётся.
declare(strict_types=1);

namespace Shop;

final class Media
{
    public const SIZES = [190, 380, 760];          // ширины карточки / 2x / страницы товара
    public const MAX_BYTES = 10 * 1024 * 1024;     // 10 МБ
    public const MAX_SIDE = 7680;                  // защита от «бомб» по пикселям
    public const MAX_PIXELS = 25000000;            // итог-код № 48: не больше 25 Мп (7680×7680 в GD — ~236 МБ памяти)
    public const RATIO = 3 / 4;                    // карточка 3:4 (ш:в)
    private const ALLOWED = ['image/jpeg' => 'jpg', 'image/png' => 'png', 'image/webp' => 'webp', 'image/avif' => 'avif'];

    public static function root(): string
    {
        return dirname(__DIR__, 2) . '/uploads/shop'; // www/uploads/shop (на хостинге — тот же путь относительно корня)
    }

    /** Публичный адрес файла. Единая точка — для будущего CDN достаточно поменять здесь. */
    public static function url(string $rel): string
    {
        return '/uploads/shop/' . ltrim($rel, '/');
    }

    /** Проверка загруженного файла: тип по содержимому, размер, пиксели. Возвращает GdImage или бросает исключение с понятным текстом. */
    public static function openUpload(string $tmpPath, int $size): \GdImage
    {
        if ($size <= 0 || $size > self::MAX_BYTES) {
            throw new \RuntimeException('Файл больше 10 МБ или пустой.');
        }
        $mime = (new \finfo(FILEINFO_MIME_TYPE))->file($tmpPath) ?: '';
        if (!isset(self::ALLOWED[$mime])) {
            throw new \RuntimeException('Подходят только JPG, PNG, WebP и AVIF.');
        }
        $info = @getimagesize($tmpPath);
        if ($info === false || $info[0] < 300 || $info[1] < 300 || $info[0] > self::MAX_SIDE || $info[1] > self::MAX_SIDE) {
            throw new \RuntimeException('Фото должно быть от 300 до 7680 пикселей по каждой стороне.');
        }
        if ($info[0] * $info[1] > self::MAX_PIXELS) throw new \RuntimeException('Фото слишком большое: не больше 25 мегапикселей (например, 6000×4000). Уменьшите его и загрузите снова.'); // итог-код № 48
        $img = match ($mime) {
            'image/jpeg' => @imagecreatefromjpeg($tmpPath),
            'image/png'  => @imagecreatefrompng($tmpPath),
            'image/webp' => @imagecreatefromwebp($tmpPath),
            'image/avif' => @imagecreatefromavif($tmpPath),
        };
        if (!$img instanceof \GdImage) {
            throw new \RuntimeException('Не удалось прочитать изображение.');
        }
        return $img;
    }

    /**
     * Сохранить фото товара во все форматы и размеры. Возвращает относительный путь-основу: <yyyy>/<mm>/<id>/<rand>.
     * Файлы: <base>-190.avif|webp|jpg, -380…, -760…, -lqip.jpg (20 px, для размытия).
     */
    public static function storeProductPhoto(\GdImage $src, int $productId, string $prefix = ''): string
    {
        $dirRel = ($prefix !== '' ? $prefix . '/' : '') . date('Y') . '/' . date('m') . '/' . $productId; // итог-покупатели № 3: фото отзывов — в своей папке «r/…»
        $dir = self::root() . '/' . $dirRel;
        if (!is_dir($dir) && !mkdir($dir, 0755, true) && !is_dir($dir)) {
            throw new \RuntimeException('Нет доступа к папке загрузок.');
        }
        self::guardDir(self::root());
        $name = bin2hex(random_bytes(8));
        $w = imagesx($src); $h = imagesy($src);
        // кадрируем в 3:4 по центру (как на карточке), без искажения
        $targetRatio = self::RATIO;
        if ($w / $h > $targetRatio) { $cw = (int)round($h * $targetRatio); $ch = $h; $cx = (int)(($w - $cw) / 2); $cy = 0; }
        else { $cw = $w; $ch = (int)round($w / $targetRatio); $cx = 0; $cy = (int)(($h - $ch) / 2); }
        foreach (array_merge(self::SIZES, [20]) as $tw) {
            $th = (int)round($tw / $targetRatio);
            $dst = imagecreatetruecolor($tw, $th);
            imagefill($dst, 0, 0, imagecolorallocate($dst, 255, 255, 255));
            imagecopyresampled($dst, $src, 0, 0, $cx, $cy, $tw, $th, $cw, $ch);
            $base = $dir . '/' . $name . '-' . ($tw === 20 ? 'lqip' : (string)$tw);
            if ($tw === 20) {
                imagejpeg($dst, $base . '.jpg', 40);
                self::stripMeta($base . '.jpg');
            } else {
                imageavif($dst, $base . '.avif', 55, 6);
                imagewebp($dst, $base . '.webp', 78);
                imagejpeg($dst, $base . '.jpg', 82);
                self::stripMeta($base . '.jpg'); // 26.10: без комментария «CREATOR: gd-jpeg»
            }
        }
        return $dirRel . '/' . $name;
    }

    /** Разметка <picture> для фото: три формата, три размера, lazy по умолчанию. */
    public static function picture(string $base, string $alt, int $displayW, bool $eager = false, string $class = ''): string
    {
        $e = fn($s) => View::e($s);
        $u = fn(int $w, string $ext) => self::url($base . '-' . $w . '.' . $ext);
        $srcset = fn(string $ext) => implode(', ', array_map(fn($w) => $u($w, $ext) . ' ' . $w . 'w', self::SIZES));
        $sizes = $displayW . 'px';
        $h = (int)round($displayW / self::RATIO);
        return '<picture>' .
            '<source type="image/avif" srcset="' . $e($srcset('avif')) . '" sizes="' . $sizes . '">' .
            '<source type="image/webp" srcset="' . $e($srcset('webp')) . '" sizes="' . $sizes . '">' .
            '<img src="' . $e($u($displayW <= 190 ? 380 : 760, 'jpg')) . '" width="' . $displayW . '" height="' . $h . '" alt="' . $e($alt) . '"' .
            ($class !== '' ? ' class="' . $e($class) . '"' : '') . ($eager ? ' fetchpriority="high" decoding="async"' : ' loading="lazy" decoding="async"') . '>' .
            '</picture>';
    }

    /** Каталог загрузок: ни одного исполняемого файла (чек 19/31). */
    /** 26.10 (безопасность): снять метаданные с картинки на месте — JPEG: EXIF/XMP (APP1), IPTC (APP13), комментарии (COM);
     *  PNG: tEXt/iTXt/zTXt/eXIf/tIME; WebP: чанки EXIF и XMP (флаги VP8X сбрасываются). Пиксели не трогаются. Ошибка чтения — файл как есть. */
    public static function stripMeta(string $file): void
    {
        $b = @file_get_contents($file);
        if (!is_string($b) || strlen($b) < 12) return;
        $out = null;
        if (str_starts_with($b, "\xFF\xD8")) {
            $out = "\xFF\xD8"; $i = 2; $n = strlen($b);
            while ($i + 4 <= $n && $b[$i] === "\xFF") {
                $m = ord($b[$i + 1]);
                if ($m === 0xDA) break; // дальше — сами данные изображения
                if ($m === 0xD8 || $m === 0x01 || ($m >= 0xD0 && $m <= 0xD7)) { $out .= substr($b, $i, 2); $i += 2; continue; }
                $len = unpack('n', substr($b, $i + 2, 2))[1] + 2;
                if (!in_array($m, [0xE1, 0xED, 0xFE], true)) $out .= substr($b, $i, $len);
                $i += $len;
            }
            $out .= substr($b, $i);
        } elseif (str_starts_with($b, "\x89PNG\r\n\x1A\n")) {
            $out = substr($b, 0, 8); $i = 8; $n = strlen($b);
            while ($i + 12 <= $n) {
                $len = unpack('N', substr($b, $i, 4))[1] + 12;
                if (!in_array(substr($b, $i + 4, 4), ['tEXt', 'iTXt', 'zTXt', 'eXIf', 'tIME'], true)) $out .= substr($b, $i, $len);
                $i += $len;
            }
        } elseif (str_starts_with($b, 'RIFF') && substr($b, 8, 4) === 'WEBP') {
            $body = ''; $i = 12; $n = strlen($b);
            while ($i + 8 <= $n) {
                $t = substr($b, $i, 4); $len = unpack('V', substr($b, $i + 4, 4))[1]; $full = 8 + $len + ($len & 1);
                $chunk = substr($b, $i, $full);
                if ($t === 'VP8X' && strlen($chunk) >= 9) $chunk[8] = chr(ord($chunk[8]) & ~0x0C); // флаги EXIF (0x08) и XMP (0x04)
                if ($t !== 'EXIF' && $t !== 'XMP ') $body .= $chunk;
                $i += $full;
            }
            $out = 'RIFF' . pack('V', 4 + strlen($body)) . 'WEBP' . $body;
        }
        if ($out !== null && $out !== $b) @file_put_contents($file, $out, LOCK_EX);
    }

    private static function guardDir(string $root): void
    {
        $ht = $root . '/.htaccess';
        if (!is_file($ht)) {
            @file_put_contents($ht, "Options -ExecCGI -Indexes\nRemoveHandler .php .phtml .phar .cgi .pl .py\n<FilesMatch \"\\.(php|phtml|phar|cgi|pl|py|htaccess)$\">\nRequire all denied\n</FilesMatch>\n");
        }
    }
}
