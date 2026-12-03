<?php
// ВикСейл / VikSale /shop/ — страница «Устройства» /shop/_devices/: сайт в рамках телефонов, планшетов, ноутбуков и ПК.
// Только этот компьютер (Http::localDev: env=dev, локальный хост, петлевой адрес); на боевом и открытом стенде — 404. Поисковикам закрыта.
// Список устройств — tools/devices.json (он же эталон для tools/visual_check.js). Отчёт: ОТЧЁТЫ/16_Устройства.md. Автор: агент Claude, 26.10.2026.
declare(strict_types=1);

namespace Shop;

final class Devices
{
    private const DATA_SHA256 = '9b62a14a0c84d5796e5c9a2e7d891e26883a8f9637eccc6c1c3dfd0f920f84ce';
    private const PAGES = ['home'=>'/shop/','cart'=>'/shop/cart/','checkout'=>'/shop/checkout/',
        'account'=>'/shop/account/','login'=>'/shop/account/login/'];

    private static function keys(array $value, array $required, array $optional=[]): bool
    {
        return array_diff($required,array_keys($value)) === []
            && array_diff(array_keys($value),array_merge($required,$optional)) === [];
    }

    private static function text(mixed $value, int $max): bool
    {
        return is_string($value) && $value !== '' && strlen($value) <= $max && mb_check_encoding($value,'UTF-8')
            && !preg_match('/[\x00-\x1f\x7f\x{200b}\x{202a}-\x{202e}\x{2066}-\x{2069}\x{feff}]/u',$value);
    }

    private static function data(string $file): array
    {
        $real = realpath($file);
        if (!is_file($file) || is_link($file) || $real === false
            || strcasecmp(str_replace('\\','/',$real),str_replace('\\','/',$file)) !== 0) Http::notFound();
        $raw = file_get_contents($file,false,null,0,32769);
        if (!is_string($raw) || strlen($raw) > 32768 || !hash_equals(self::DATA_SHA256,hash('sha256',$raw))) Http::notFound();
        try { $data = json_decode($raw,true,6,JSON_THROW_ON_ERROR); }
        catch (\JsonException) { Http::notFound(); }
        if (!is_array($data) || !self::keys($data,['about','devices','pages']) || !self::text($data['about'],1024)
            || !is_array($data['devices']) || !array_is_list($data['devices']) || count($data['devices']) !== 20
            || !is_array($data['pages']) || !array_is_list($data['pages']) || count($data['pages']) !== count(self::PAGES)) Http::notFound();
        $ids=[]; $groups=['phone'=>0,'tablet'=>0,'desktop'=>0];
        foreach ($data['devices'] as $device) {
            if (!is_array($device) || !self::keys($device,['id','group','name','w','h','dpr'],['os','kind','rotate','note'])
                || !is_string($device['id']) || !preg_match('/\A[a-z0-9-]{1,40}\z/D',$device['id']) || isset($ids[$device['id']])
                || !is_string($device['group']) || !array_key_exists($device['group'],$groups) || !self::text($device['name'],200)
                || !is_int($device['w']) || !is_int($device['h']) || $device['w'] < 160 || $device['w'] > 4096 || $device['h'] < 160 || $device['h'] > 4096
                || (!is_int($device['dpr']) && !is_float($device['dpr'])) || !is_finite((float)$device['dpr']) || $device['dpr'] < 1 || $device['dpr'] > 4) Http::notFound();
            if (array_key_exists('note',$device) && !self::text($device['note'],1000)) Http::notFound();
            if ($device['group'] === 'desktop') {
                if (!isset($device['kind']) || !in_array($device['kind'],['laptop','monitor'],true) || array_key_exists('os',$device) || array_key_exists('rotate',$device)) Http::notFound();
            } elseif (!isset($device['os']) || !in_array($device['os'],['ios','android'],true) || array_key_exists('kind',$device)) Http::notFound();
            if (array_key_exists('rotate',$device) && ($device['group'] !== 'tablet' || !is_bool($device['rotate']))) Http::notFound();
            $ids[$device['id']]=true; $groups[$device['group']]++;
        }
        if ($groups !== ['phone'=>9,'tablet'=>5,'desktop'=>6]) Http::notFound();
        $pages=[];
        foreach ($data['pages'] as $page) {
            if (!is_array($page) || !self::keys($page,['id','name','path']) || !is_string($page['id'])
                || !isset(self::PAGES[$page['id']]) || isset($pages[$page['id']]) || $page['path'] !== self::PAGES[$page['id']]
                || !self::text($page['name'],100)) Http::notFound();
            $pages[$page['id']]=true;
        }
        return $data;
    }

    public static function page(): never
    {
        if (!Http::localDev()) Http::notFound();
        header('X-Robots-Tag: noindex, nofollow');
        header('Cache-Control: no-store');
        if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') { header('Allow: GET'); http_response_code(405); exit; }
        if ($_GET !== []) Http::notFound();
        $f = dirname(__DIR__, 3) . '/tools/devices.json';
        $data = self::data($f);
        // метка для рамок: страницы магазина отдаются в iframe только при ней (Http::devicesFrame); на сессию, только раздел магазина
        setcookie('vs_devframe', '1', ['path' => Http::cookiePath(), 'httponly' => true, 'samesite' => 'Strict', 'secure' => Http::isHttps()]);
        $json = json_encode(['devices' => $data['devices'], 'pages' => $data['pages']], JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_THROW_ON_ERROR);
        $v = static fn(string $n): int => (int)@filemtime(__DIR__ . '/../assets/' . $n);
        $opt = '';
        foreach ($data['pages'] as $p) {
            $opt .= '<option value="' . htmlspecialchars((string)$p['path'], ENT_QUOTES) . '" data-id="' . htmlspecialchars((string)$p['id'], ENT_QUOTES) . '">' . htmlspecialchars((string)$p['name'], ENT_QUOTES) . '</option>';
        }
        echo '<!doctype html><html lang="ru" data-theme="light"><head><meta charset="utf-8">'
            . '<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">'
            . '<title>Устройства — ВикСейл / VikSale</title>'
            . '<link rel="icon" href="/shop/assets/favicon.ico" sizes="any">'
            . '<link rel="stylesheet" href="/shop/assets/devices.css?v=' . $v('devices.css') . '">'
            . '</head><body>'
            . '<header class="dv-top"><div class="dv-ttl"><b>Устройства</b><span>как магазин выглядит на телефонах, планшетах, ноутбуках и ПК · только этот компьютер</span></div>'
            . '<div class="dv-ctl">'
            . '<label class="dv-f">Страница <select id="dvPage">' . $opt . '<option value="">Свой адрес…</option></select></label>'
            . '<label class="dv-f dv-own" hidden>Адрес <input id="dvUrl" type="text" value="/shop/" spellcheck="false" autocomplete="off"></label>'
            . '<div class="dv-seg" role="group" aria-label="Тема"><button type="button" data-theme-set="light" aria-pressed="true">Светлая</button><button type="button" data-theme-set="dark" aria-pressed="false">Тёмная</button></div>'
            . '<div class="dv-seg" role="group" aria-label="Вид"><button type="button" data-mode="grid" aria-pressed="false">Сеткой</button><button type="button" data-mode="one" aria-pressed="true">По одному</button></div>'
            . '<div class="dv-seg" role="group" aria-label="Группа"><button type="button" data-grp="all" aria-pressed="true">Все</button><button type="button" data-grp="phone" aria-pressed="false">Телефоны</button><button type="button" data-grp="tablet" aria-pressed="false">Планшеты</button><button type="button" data-grp="desktop" aria-pressed="false">Ноутбуки и ПК</button></div>'
            . '<label class="dv-f">Масштаб <input id="dvScale" type="range" min="20" max="100" step="5" value="45"> <output id="dvScaleOut">45 %</output></label>'
            . '<button type="button" class="dv-btn" id="dvLand" aria-pressed="false" title="Все планшеты повернуть">Планшеты альбомом</button>'
            . '<button type="button" class="dv-btn" id="dvReload">Обновить все</button>'
            . '</div></header>'
            . '<p class="dv-hint">Внутри рамок — настоящий сайт: листайте колесом или пальцем, нажимайте, открывайте каталог. Размер рамки — область просмотра устройства в CSS-пикселях (без адресной строки браузера). Масштаб только уменьшает картинку. Рамка не повторяет касание, наведение, шрифты ОС, DPR и движок устройства; физические устройства проверяются отдельно.</p>'
            . '<nav class="dv-one-nav" hidden><button type="button" class="dv-btn" id="dvPrev" aria-label="Предыдущее устройство">←</button><span id="dvOneName"></span><button type="button" class="dv-btn" id="dvNext" aria-label="Следующее устройство">→</button></nav>'
            . '<main id="dvGrid" class="dv-grid"></main>'
            . '<script type="application/json" id="dvData">' . $json . '</script>'
            . '<script src="/shop/assets/devices.js?v=' . $v('devices.js') . '"></script>'
            . '</body></html>';
        exit;
    }
}
