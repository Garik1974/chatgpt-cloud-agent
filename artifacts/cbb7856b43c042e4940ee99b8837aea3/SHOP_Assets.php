<?php
// ВикСейл / VikSale /shop/ — Assets: подключение CSS и JS через сборку (assets/dist/, tools/build_assets.php) под флагом shop.assets.bundle.
// Автор: агент Claude, 26.10.2026 («Вес и скорость», ОТЧЁТЫ/09_Вес_и_скорость.md).
// Логику страниц не меняет: тот же список файлов в том же порядке. Склейка берётся, только если:
//  1) флаг включён; 2) в манифесте есть ровно такой список; 3) ни один исходник не менялся после сборки (время и размер совпадают).
// Иначе — обычные теги на каждый исходник, как было (?v=время файла). Правка исходника сразу видна на сайте без пересборки: группа просто грузится по-старому до следующей сборки.
declare(strict_types=1);

namespace Shop;

final class Assets
{
    private const DIR = __DIR__ . '/../assets';
    private const URL = '/shop/assets/';
    private static ?array $man = null;

    /**
     * Блок готовых тегов из layout.php (между ob_start() и Assets::block(ob_get_clean(), 'css'|'js')).
     * Берёт файлы ровно в том порядке, в каком их вывел layout (со всеми его выключателями), и, если для такого списка есть свежая склейка,
     * отдаёт один тег вместо всех. Если в блоке есть что-то кроме обычных тегов /shop/assets/<файл>?v=…, — блок отдаётся как есть.
     * Так другие правки layout.php (новый файл, новый выключатель) не надо согласовывать со сборкой: новый список просто грузится по-старому до следующей сборки.
     */
    public static function block(string $html, string $kind): string
    {
        $re = $kind === 'css'
            ? '~<link rel="stylesheet" href="/shop/assets/([a-z0-9_.-]+\.css)\?v=\d+">~i'
            : '~<script src="/shop/assets/([a-z0-9_.-]+\.js)\?v=\d+" defer></script>~i';
        if (!preg_match_all($re, $html, $m)) return $html;
        if (trim((string)preg_replace($re, '', $html)) !== '') return $html; // посторонняя разметка — не трогаем
        $b = self::bundle($kind, $m[1]);
        return $b !== null ? self::tag($kind, self::URL . 'dist/' . $b) : $html;
    }

    /** Теги <link rel="stylesheet"> для списка CSS-файлов (имена в assets/, порядок важен). */
    public static function css(array $files): string
    {
        return self::tags('css', $files);
    }

    /** Теги <script defer> для списка JS-файлов (имена в assets/, порядок важен — порядок выполнения defer сохраняется). */
    public static function js(array $files): string
    {
        return self::tags('js', $files);
    }

    private static function tags(string $kind, array $files): string
    {
        $files = array_values(array_map(static fn($f) => basename((string)$f), $files));
        if ($files === []) return '';
        $b = self::bundle($kind, $files);
        if ($b !== null) return self::tag($kind, self::URL . 'dist/' . $b);
        $h = '';
        foreach ($files as $f) $h .= self::tag($kind, self::URL . $f . '?v=' . (int)@filemtime(self::DIR . '/' . $f));
        return $h;
    }

    private static function tag(string $kind, string $href): string
    {
        $href = htmlspecialchars($href, ENT_QUOTES, 'UTF-8');
        return $kind === 'css' ? '<link rel="stylesheet" href="' . $href . '">' : '<script src="' . $href . '" defer></script>';
    }

    /** Имя файла склейки или null (флаг выключен, нет такой группы, исходник новее сборки). */
    private static function bundle(string $kind, array $files): ?string
    {
        try {
            if (!Flags::on('shop.assets.bundle')) return null;
            if ((View::$cfg['env'] ?? 'prod') === 'dev' && ($_COOKIE['vs_assets'] ?? '') === 'src') return null; // только тестовый стенд: сравнение «исходники ↔ сборка» без выключения флага для всех
            $man = self::manifest();
            $key = implode('|', $files);
            $e = $man[$kind][$key] ?? null;
            if ($e === null) { self::want($kind, $files); return null; }
            foreach ($e['src'] as $f => [$mt, $sz]) {
                $p = self::DIR . '/' . $f;
                if ((int)@filemtime($p) !== (int)$mt || (int)@filesize($p) !== (int)$sz) return null; // исходник правили после сборки — отдаём исходники
            }
            return is_file(self::DIR . '/dist/' . $e['f']) ? $e['f'] : null;
        } catch (\Throwable $ex) {
            error_log('[shop-assets] ' . $ex->getMessage());
            return null;
        }
    }

    private static function manifest(): array
    {
        if (self::$man === null) {
            $f = self::DIR . '/dist/manifest.json'; // JSON, а не PHP: на хостинге с opcache.validate_timestamps=0 PHP-манифест не обновился бы до сброса OPcache
            $m = is_file($f) ? json_decode((string)file_get_contents($f), true) : [];
            self::$man = is_array($m) ? $m : [];
        }
        return self::$man;
    }

    /** Запомнить список, для которого склейки нет (сборщик соберёт его в следующий раз). Только имена файлов, до 400 строк. */
    private static function want(string $kind, array $files): void
    {
        foreach ($files as $f) if (!preg_match('~^[a-z0-9_.-]+\.(css|js)$~i', $f)) return;
        $p = dirname(__DIR__, 3) . '/tmp/assets_wanted.json';
        $all = is_file($p) ? json_decode((string)@file_get_contents($p), true) : [];
        if (!is_array($all)) $all = [];
        $key = $kind . ':' . implode('|', $files);
        if (isset($all[$key]) || count($all) >= 400) return;
        $all[$key] = date('Y-m-d H:i:s');
        @mkdir(dirname($p), 0775, true);
        @file_put_contents($p, json_encode($all, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT), LOCK_EX);
    }
}
