<?php
// ВикСейл /shop/ — View: экранирование, форматы, рендер шаблонов. Автор: агент Claude, 25.10.2026.
declare(strict_types=1);

namespace Shop;

final class View
{
    public static array $cfg = [];
    public static string $cityKey = 'spb'; // 26.10: город по умолчанию — Санкт-Петербург (config city_default)

    /** Экранирование любого вывода (чек 5). */
    /**
     * Итог-код № 15 (26.10): ячейка CSV — в кавычках, кавычки удвоены; текст, начинающийся с = + - @ табуляции или перевода строки,
     * получает апостроф (Excel не выполнит формулу). Числа вида «-123,45» не трогаются. Одна функция для всех выгрузок.
     */
    public static function csvCell(mixed $v): string
    {
        $s = (string)$v;
        if ($s !== '' && preg_match('~^[=+\-@\t\r\n]~', $s) === 1 && preg_match('~^-?\d[\d\s]*([.,]\d+)?$~u', $s) !== 1) $s = "'" . $s;
        return '"' . str_replace('"', '""', $s) . '"';
    }

    /**
     * Итог-код № 16 (26.10): PDOException — наследник RuntimeException, и её текст (SQLSTATE, имена колонок) попадал на экран.
     * Вызывается первой строкой каждого catch (\RuntimeException $e): ошибку базы пишет в журнал и подменяет общим текстом.
     */
    public static function safeErr(\Throwable $e): \Throwable
    {
        if (!$e instanceof \PDOException) return $e;
        error_log('[shop-db] ' . $e->getMessage() . ' @ ' . basename($e->getFile()) . ':' . $e->getLine());
        return new \RuntimeException('Не получилось сохранить: проверьте значения и попробуйте ещё раз. Если повторится — напишите в поддержку.');
    }

    /** Строка CSV (разделитель «;», конец строки CRLF) через csvCell. */
    public static function csvRow(array $vals): string
    {
        return implode(';', array_map([self::class, 'csvCell'], $vals)) . "\r\n";
    }

    public static function e(mixed $s): string
    {
        return htmlspecialchars((string)$s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }

    /** JSON для вставки в HTML (чек 5). */
    public static function json(mixed $v): string
    {
        return json_encode($v, JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT) ?: 'null';
    }

    /** 12 490 → «12 490» (неразрывный пробел). */
    public static function num(int $n): string
    {
        return number_format($n, 0, ',', "\u{00A0}");
    }

    public static function money(int $n): string
    {
        return self::num($n) . "\u{00A0}₽";
    }

    /** Итог продавцы/админка № 44: сумма в копейках с копейками («99,60 ₽») без округления вниз; целые рубли — без «,00». */
    public static function moneyKop(int $kop): string
    {
        $neg = $kop < 0;
        $kop = abs($kop);
        return ($neg ? '−' : '') . self::num(intdiv($kop, 100)) . ($kop % 100 ? ',' . str_pad((string)($kop % 100), 2, '0', STR_PAD_LEFT) : '') . "\u{00A0}₽";
    }

    public static function rating(float|string $r): string
    {
        return str_replace('.', ',', number_format((float)$r, 1, '.', ''));
    }

    private const MONTHS = ['января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря'];
    private const MONTHS_SHORT = ['янв','фев','мар','апр','мая','июн','июл','авг','сен','окт','ноя','дек'];

    /** «30 октября» */
    public static function dateLong(\DateTimeInterface $d): string
    {
        return (int)$d->format('j') . ' ' . self::MONTHS[(int)$d->format('n') - 1];
    }

    /** «25 октября 2028 г.» — сроки по закону (возврат, гарантия): с годом, чтобы дата не читалась как прошедшая (итог-покупатели № 2). */
    public static function dateYear(\DateTimeInterface $d): string
    {
        return self::dateLong($d) . ' ' . $d->format('Y') . "\u{00A0}г.";
    }

    /**
     * Итог-покупатели № 12 (26.10): «куда придёт уведомление» без обещаний про почту, если её нет.
     * С почтой в профиле — «мы пришлём письмо»; без почты — «статус — в кабинете» и подсказка добавить почту.
     */
    public static function notifyNote(?array $user = null): string
    {
        $user ??= Adapters::user();
        if (trim((string)($user['email'] ?? '')) !== '') return 'Мы пришлём письмо, а статус будет здесь, в кабинете.';
        return 'Статус будет здесь, в кабинете (почта не указана — добавьте её в «Настройках», чтобы получать письма).';
    }

    /** «30 окт» — рамка на карточке */
    public static function dateShort(\DateTimeInterface $d): string
    {
        return (int)$d->format('j') . "\u{00A0}" . self::MONTHS_SHORT[(int)$d->format('n') - 1];
    }

    /** «30 ОКТ» — табло */
    public static function dateBoard(\DateTimeInterface $d): string
    {
        return $d->format('d') . ' ' . mb_strtoupper(self::MONTHS_SHORT[(int)$d->format('n') - 1]);
    }

    /** «25.10.2026, 14:30» для журналов. */
    public static function dateTimeRu(string $dt): string
    {
        $d = new \DateTimeImmutable($dt);
        return $d->format('d.m.Y, H:i');
    }

    /** Склонение: 1 отзыв, 2 отзыва, 5 отзывов */
    public static function plural(int $n, string $one, string $few, string $many): string
    {
        $n10 = $n % 10; $n100 = $n % 100;
        if ($n10 === 1 && $n100 !== 11) return $one;
        if ($n10 >= 2 && $n10 <= 4 && ($n100 < 10 || $n100 >= 20)) return $few;
        return $many;
    }

    /** Рендер шаблона внутри layout. $vars: title, meta (description, robots, canonical), ld (массив JSON-LD), body-вары. */
    public static function render(string $tpl, array $vars = []): void
    {
        $vars['cfg'] = self::$cfg;
        $vars['city'] = self::$cfg['cities'][self::$cityKey] + ['key' => self::$cityKey];
        $vars['tpl'] = $tpl;
        if (isset($vars['seo'])) $vars = Seo::apply($vars); // Э27: ручные мета → шаблоны SEO → текущая логика
        $content = self::part($tpl, $vars);
        $vars['content'] = $content;
        // 31.10: admin_* — свой каркас (без шапки витрины). Витрина /shop/ по-прежнему layout.php. Откат: _backup_admin_2026-10-31/View.php
        $isAdmin = str_starts_with($tpl, 'admin_');
        $vars['adminWorkplace'] = (string)($vars['adminWorkplace'] ?? ($isAdmin ? 'shop' : ''));
        echo self::part($isAdmin ? 'admin_layout' : 'layout', $vars);
    }

    /** Рендер куска без layout. */
    public static function part(string $tpl, array $vars = []): string
    {
        $file = dirname(__DIR__) . '/templates/' . basename($tpl) . '.php';
        if (!is_file($file)) {
            throw new \RuntimeException('Нет шаблона ' . $tpl);
        }
        extract($vars, EXTR_SKIP); // переменные шаблона — только из $vars, не из запроса
        ob_start();
        require $file;
        return (string)ob_get_clean();
    }

    /** «в Санкт-Петербург» / «во Владивосток»: предлог «во» перед Вл-, Вс-, Фр- и вообще перед в/ф + согласная (во Фрязино, во Всеволожск). Берёт acc (винительный), иначе name. Э10. */
    public static function inCity(array $city): string
    {
        $n = (string)($city['acc'] ?? $city['name'] ?? '');
        $lc = mb_strtolower(mb_substr($n, 0, 2, 'UTF-8'), 'UTF-8');
        $vo = mb_strlen($lc) === 2 && in_array(mb_substr($lc, 0, 1), ['в', 'ф'], true) && !in_array(mb_substr($lc, 1, 1), ['а', 'е', 'ё', 'и', 'о', 'у', 'ы', 'э', 'ю', 'я'], true);
        return ($vo ? 'во ' : 'в ') . $n;
    }

    /** Дата доставки по городу и продавцу. */
    public static function deliveryDate(array $seller, int $extraDays = 0, ?array $buyerCity = null): \DateTimeImmutable
    {
        $c = $buyerCity ?? self::$cfg['cities'][self::$cityKey]; // Э38: $buyerCity — город из калькулятора «Доставка» (та же формула, без второй)
        $days = ($seller['city'] === $c['name']) ? 2 : (int)$c['days'];
        // Э10: город из справочника несёт зону (1 — СПб/Москва и области, 2 — европейская часть, 3 — Урал/Сибирь, 4 — Дальний Восток/Север) → добавка 0/1/3/5 дней; продавец в том же городе — без добавки
        if ($seller['city'] !== $c['name'] && isset($c['zone'])) $days += Cities::ZONE_DAYS[(int)$c['zone']] ?? 0;
        return (new \DateTimeImmutable('today'))->modify('+' . ($days + $extraDays) . ' days');
    }
}
