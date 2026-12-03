<?php
// ВикСейл / VikSale /shop/ — Docs: документы площадки с редакциями (файлы shop/docs/<slug>/<ГГГГ-ММ-ДД>.txt). Автор: агент Claude, 25.10.2026.
// Текст — наш (юристы 25.10), пользовательского ввода нет. Разметка: строка «N. Заголовок» → h2, «N.N. …» → h3, пустая строка — абзац.
declare(strict_types=1);

namespace Shop;

final class Docs
{
    /** slug страницы → [название, папка документа] */
    public const MAP = [
        'usloviya'           => ['Условия использования площадки', 'usloviya'],
        'oferta'             => ['Оферта для покупателя', 'oferta'],
        'dogovor-prodavca'   => ['Договор с продавцом', 'dogovor-prodavca'],
        'politika-konfidencialnosti' => ['Политика конфиденциальности (обработки персональных данных)', 'personalnye-dannye'], // 26.10: понятный адрес; старый /personalnye-dannye/ → 301
        'soglasie'           => ['Согласие на обработку персональных данных и порядок отзыва', 'soglasie'],
        'soglasie-reklama'   => ['Согласие на получение рекламы', 'soglasie-reklama'], // Э31 (26.10): отдельное необязательное согласие (38-ФЗ ст. 18, 152-ФЗ ст. 15)
        'rekomendacii'       => ['Как работают рекомендации', 'rekomendacii'],
        'pravila-prodavcov'  => ['Правила площадки для продавцов', 'pravila-prodavcov'],
        // 26.10 (юрблок РКН, деф. 9, 28): документы, которые раньше были зашиты в код, — теперь с редакциями и «было → стало»
        'soglasie-pasport'   => ['Согласие на обработку паспортных данных', 'soglasie-pasport'],
        'cookies'            => ['Политика использования файлов cookie', 'cookies'],
        'pravila-otzyvov'    => ['Правила отзывов и рейтинга', 'pravila-otzyvov'],
        'brak-i-ucenka'      => ['Брак и уценка: правила для покупателя', 'brak-i-ucenka'],
        'oferta-reklamodatelya' => ['Оферта на распространение рекламы', 'oferta-reklamodatelya'],
        'soglasie-imya'      => ['Согласие на показ имени под отзывом или вопросом', 'soglasie-imya'], // 26.10 РКН К3: отдельный документ (ст. 10.1 152-ФЗ), отдельная галочка
    ];

    /** Деф. 29: страницы, на которые можно ссылаться из текста документа разметкой [[slug|текст]] или [[slug#rN|текст]] (кроме документов из MAP). */
    public const LINKABLE = ['vozvrat', 'oplata', 'dostavka', 'rekvizity', 'istochniki-dannyh', 'kontakty', 'istoriya-pravil', 'chek', 'voprosy', 'tarify', 'vyplaty', 'chto-nelzya', 'pretenziya', 'prodavat'];

    public static function dir(): string
    {
        return dirname(__DIR__) . '/docs';
    }

    /**
     * Ключ редакции: «ГГГГ-ММ-ДД» — дата публикации на сайте; вторая и следующие редакции того же дня — «ГГГГ-ММ-ДД-2», «-3»…
     * 26.10 (итог-код № 40, РКН В1): дата в имени файла — фактическая дата публикации, не «будущая». Редакция с датой позже сегодняшней
     * действующей не считается и согласия на неё не пишутся. Проект новой редакции — файл draft.txt (+ draft.changes): виден на странице
     * документа как «готовится новая редакция» и становится действующей только после утверждения владельцем (Docs::approve) — датой утверждения.
     * Файл <ключ>.was — прежний ключ той же редакции (журнал согласий старых записей ссылается на него; текст и SHA-256 не менялись).
     */
    public const KEY_RE = '\d{4}-\d{2}-\d{2}(?:-[2-9])?';

    /** Редакции документа: [['key','date','n','file','label','was'], …] от новой к старой. $withFuture — и с датой позже сегодняшней. */
    public static function versions(string $slug, bool $withFuture = false): array
    {
        if (!isset(self::MAP[$slug])) return [];
        $dir = self::dir() . '/' . self::MAP[$slug][1];
        $files = glob($dir . '/*.txt') ?: [];
        $today = date('Y-m-d');
        $out = [];
        foreach ($files as $f) {
            if (!preg_match('~/((\d{4}-\d{2}-\d{2})(?:-([2-9]))?)\.txt$~', str_replace('\\', '/', $f), $m)) continue;
            if (!$withFuture && $m[2] > $today) continue;
            $was = is_file($dir . '/' . $m[1] . '.was') ? trim((string)file_get_contents($dir . '/' . $m[1] . '.was')) : '';
            $n = (int)($m[3] ?? 0) ?: 1;
            $out[] = ['key' => $m[1], 'date' => $m[2], 'n' => $n, 'file' => $f, 'label' => self::dateRu($m[2]) . ($n > 1 ? ' (' . $n . '-я за день)' : ''), 'was' => preg_match('~^' . self::KEY_RE . '$~', $was) ? $was : ''];
        }
        usort($out, fn($a, $b) => strcmp($b['key'], $a['key']));
        return $out;
    }

    /** Редакция по ключу или по прежнему ключу (.was). */
    public static function version(string $slug, string $key): ?array
    {
        foreach (self::versions($slug, true) as $v) if ($v['key'] === $key || ($v['was'] !== '' && $v['was'] === $key)) return $v;
        return null;
    }

    /** Актуальная (или указанная по ключу) редакция → ['title','date','key','label','html','versions','current','draft'] или null. */
    public static function get(string $slug, ?string $date = null): ?array
    {
        $vs = self::versions($slug);
        if ($vs === []) return null;
        $v = $vs[0];
        if ($date !== null) {
            $v = null;
            foreach ($vs as $x) { if ($x['key'] === $date || ($x['was'] !== '' && $x['was'] === $date)) $v = $x; }
            if ($v === null) return null;
        }
        $txt = file_get_contents($v['file']) ?: '';
        return ['title' => self::MAP[$slug][0], 'date' => $v['date'], 'key' => $v['key'], 'label' => $v['label'], 'html' => self::toHtml($txt), 'versions' => $vs, 'current' => $v['key'] === $vs[0]['key'], 'draft' => self::draft($slug)];
    }

    /** Проект новой редакции (docs/<папка>/draft.txt): ['html','changes','file','sha'] или null. */
    public static function draft(string $slug): ?array
    {
        if (!isset(self::MAP[$slug])) return null;
        $f = self::dir() . '/' . self::MAP[$slug][1] . '/draft.txt';
        if (!is_file($f)) return null;
        $txt = (string)file_get_contents($f);
        return ['html' => self::toHtml($txt), 'changes' => self::changes($slug, 'draft'), 'file' => $f, 'sha' => hash('sha256', $txt)];
    }

    /**
     * Утвердить проект (только владелец — проверка в AdminControllers): draft.txt → <сегодня>.txt (или <сегодня>-2…), draft.changes → <ключ>.changes.
     * Дата публикации = день утверждения. Возвращает ключ новой редакции.
     */
    public static function approve(string $slug, string $expectSha): string
    {
        $d = self::draft($slug);
        if ($d === null) throw new \RuntimeException('Проекта новой редакции нет.');
        if (!hash_equals($d['sha'], $expectSha)) throw new \RuntimeException('Проект изменился, пока вы его читали. Откройте страницу заново.');
        $dir = self::dir() . '/' . self::MAP[$slug][1];
        $key = date('Y-m-d');
        for ($i = 2; is_file($dir . '/' . $key . '.txt'); $i++) {
            if ($i > 9) throw new \RuntimeException('Слишком много редакций за день.');
            $key = date('Y-m-d') . '-' . $i;
        }
        $txt = (string)file_get_contents($d['file']);
        $txt = preg_replace('~^Редакция от .*$~mu', 'Редакция от ' . self::dateRu(date('Y-m-d')), $txt, 1) ?? $txt; // дата в шапке текста = дата утверждения
        if (file_put_contents($dir . '/' . $key . '.txt', $txt, LOCK_EX) === false) throw new \RuntimeException('Не удалось записать файл редакции.');
        if (is_file($dir . '/draft.changes')) { rename($dir . '/draft.changes', $dir . '/' . $key . '.changes'); }
        unlink($d['file']);
        return $key;
    }

    /** «25.10.2026» */
    public static function dateRu(string $iso): string
    {
        return substr($iso, 8, 2) . '.' . substr($iso, 5, 2) . '.' . substr($iso, 0, 4);
    }

    /** 26.10. Что изменилось в редакции: файл docs/<папка>/<ключ>.changes (наш текст, по строке на правку «было → стало»). [] — записи нет. $date — ключ редакции или 'draft'. */
    public static function changes(string $slug, string $date): array
    {
        if (!isset(self::MAP[$slug]) || !preg_match('~^(' . self::KEY_RE . '|draft)$~', $date)) return [];
        $f = self::dir() . '/' . self::MAP[$slug][1] . '/' . $date . '.changes';
        if (!is_file($f)) return [];
        $lines = preg_split('~\r?\n~', (string)file_get_contents($f)) ?: [];
        return array_values(array_filter(array_map('trim', $lines), fn($l) => $l !== '' && !str_starts_with($l, '#')));
    }

    private static function toHtml(string $txt): string
    {
        $txt = str_replace("\r\n", "\n", $txt);
        $blocks = preg_split('~\n\s*\n~', trim($txt)) ?: [];
        $h = [];
        $skipHead = true;
        foreach ($blocks as $b) {
            $b = trim($b);
            if ($b === '') continue;
            // первые блоки файла — название/редакция/оглавление: название и оглавление рисуем сами, пропускаем до первого нумерованного раздела
            if ($skipHead) {
                if (preg_match('~^\d+\.\s~', $b)) { $skipHead = false; } else { continue; }
            }
            $lines = explode("\n", $b);
            $first = trim($lines[0]);
            if (count($lines) === 1 && preg_match('~^(\d+)\.\s+(.+)$~u', $first, $m) && mb_strlen($first) < 120) {
                $h[] = '<h2 id="r' . (int)$m[1] . '">' . self::inline($first) . '</h2>';
                continue;
            }
            // РКН К1 (26.10): строки выводятся строго в порядке файла. Раньше нумерованные строки уходили в конец абзаца
            // (array_merge($plain, $items)) — подзаголовок «3.1. Покупатель:» оказывался ПОСЛЕ своего списка (29 мест в 8 документах).
            // Теперь: нумерованный пункт — <p class="doc-pt"> с жирным номером; идущие за ним строки «— …» — его список <ul>; прочие строки — абзац.
            $out = [];
            $list = [];
            $para = [];
            $flushList = function () use (&$list, &$out): void { if ($list) { $out[] = '<ul class="doc-ul">' . implode('', array_map(fn($i) => '<li>' . self::inline($i) . '</li>', $list)) . '</ul>'; $list = []; } };
            $flushPara = function () use (&$para, &$out): void { if ($para) { $out[] = '<p>' . implode('<br>', array_map([self::class, 'inline'], $para)) . '</p>'; $para = []; } };
            foreach ($lines as $ln) {
                $ln = trim($ln);
                if ($ln === '') continue;
                if (preg_match('~^(\d+\.\d+(?:\.\d+)?\.?)\s+(.+)$~u', $ln, $pm)) {
                    $flushList(); $flushPara();
                    $out[] = '<p class="doc-pt"><b>' . View::e($pm[1]) . '</b> ' . self::inline($pm[2]) . '</p>';
                } elseif (preg_match('~^[—–-]\s+(.+)$~u', $ln, $lm)) {
                    $flushPara();
                    $list[] = $lm[1];
                } else {
                    $flushList();
                    $para[] = $ln;
                }
            }
            $flushList(); $flushPara();
            $h[] = implode("\n", $out);
        }
        return implode("\n", $h);
    }
    /**
     * Деф. 29 (26.10): строка документа → HTML. Весь текст экранируется; кликабельными становятся только метки
     * [[slug|текст]] и [[slug#rN|текст]], где slug — документ из MAP или страница из LINKABLE (адрес всегда /shop/info/…, свой сайт).
     * Неизвестный slug выводится обычным текстом — внешних и произвольных ссылок из файла документа не бывает.
     */
    public static function inline(string $ln): string
    {
        $parts = preg_split('~(\[\[[a-z0-9-]{2,40}(?:#r\d{1,2})?\|[^\]\|]{1,160}\]\])~u', $ln, -1, PREG_SPLIT_DELIM_CAPTURE) ?: [$ln];
        $out = '';
        foreach ($parts as $p) {
            if (preg_match('~^\[\[([a-z0-9-]{2,40})(#r\d{1,2})?\|([^\]\|]{1,160})\]\]$~u', $p, $m)) {
                if (isset(self::MAP[$m[1]]) || in_array($m[1], self::LINKABLE, true)) {
                    $out .= '<a href="/shop/info/' . $m[1] . '/' . ($m[2] ?? '') . '">' . View::e($m[3]) . '</a>';
                    continue;
                }
                $out .= View::e($m[3]);
                continue;
            }
            $out .= View::e($p);
        }
        return $out;
    }

    /** Текст документа без разметки ссылок (для писем и выгрузок): [[slug|текст]] → текст. */
    public static function plain(string $txt): string
    {
        return preg_replace('~\[\[[a-z0-9-]{2,40}(?:#r\d{1,2})?\|([^\]\|]{1,160})\]\]~u', '$1', $txt) ?? $txt;
    }
}
