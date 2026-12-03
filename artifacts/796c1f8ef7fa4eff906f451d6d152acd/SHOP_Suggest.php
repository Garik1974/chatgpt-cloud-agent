<?php
// ВикСейл / VikSale /shop/ — Suggest: умный поиск (этап Э11, 25.10.2026). Подсказки в строке поиска (чипы-уточнители, запросы, разделы, продавцы),
// «Часто ищут», молчаливое исправление опечаток и раскладки, предсказание раздела после Enter, чипы-подборки над выдачей, учёт запросов vs_shop_queries.
// Логика — симбиоз двух крупных площадок (только архитектура; тексты, код, картинки — свои). Только подготовленные выражения. Внешних запросов нет. Автор: агент Claude.
declare(strict_types=1);

namespace Shop;

final class Suggest
{
    public const Q_MAX = 80;
    private const QUERIES = 7;     // строк запросов в выпадашке
    private const CHIPS = 5;       // чипов-уточнителей
    private const CATS = 3;        // разделов
    private const SELLERS = 2;     // продавцов
    private const POPULAR = 7;     // «Часто ищут»
    private const COLLECTIONS = 10; // чипов-подборок над выдачей
    private const TYPO_MIN = 5;    // с какой длины слова правим опечатку
    private const TYPO_DIST = 2;   // допустимое расстояние Левенштейна
    /** Служебные слова — не чипы и не словарь опечаток. */
    private const STOP = ['для', 'и', 'из', 'с', 'на', 'по', 'товары', 'товаров'];

    private static ?array $dict = null;

    /** Нормализация запроса: нижний регистр, ё → е, один пробел, без управляющих знаков, ≤ 80. */
    public static function normalize(string $s): string
    {
        $s = preg_replace('~[\x00-\x1F\x7F]+~u', ' ', $s) ?? $s;
        $s = mb_strtolower(trim($s), 'UTF-8');
        $s = str_replace('ё', 'е', $s);
        $s = preg_replace('~\s+~u', ' ', $s) ?? $s;
        return mb_substr($s, 0, self::Q_MAX, 'UTF-8');
    }

    /** Экранирование для LIKE (\, %, _). */
    private static function like(string $s): string
    {
        return str_replace(['\\', '%', '_'], ['\\\\', '\\%', '\\_'], $s);
    }

    /**
     * Словарь (кэш на запрос): виды и разделы (lc, plural_lc, words, parent, url), частые запросы (norm, display, cnt),
     * слова с весом (для чипов-вариантов и опечаток). Без таблицы запросов работает на видах и разделах.
     */
    private static function dict(): array
    {
        if (self::$dict !== null) return self::$dict;
        $cats = [];
        $words = [];
        $addWords = static function (string $lc, int $w) use (&$words): void {
            foreach (preg_split('~[^a-zа-я0-9\-]+~u', $lc) ?: [] as $wd) {
                if (mb_strlen($wd, 'UTF-8') < 2 || ctype_digit($wd) || in_array($wd, self::STOP, true)) continue; // Э20: числа («200» из размеров) не в словарь — как ключ массива они становились int и роняли подсказки
                $words[$wd] = ($words[$wd] ?? 0) + $w;
            }
        };
        // Э20: часть словаря из дерева каталога (≈ 7 тыс. разделов и видов) — в файловый кэш на 10 минут; seed_catalog_full.php его сбрасывает
        $cf = dirname(__DIR__, 2) . '/uploads/shop/suggest-cats-cache.json';
        $cached = is_file($cf) && filemtime($cf) > time() - 600 ? json_decode((string)file_get_contents($cf), true) : false;
        if (is_array($cached) && isset($cached['cats'], $cached['words']) && is_array($cached['cats']) && is_array($cached['words'])) {
            $cats = $cached['cats'];
            $words = $cached['words'];
        } else try {
            foreach (Catalog::tree() as $sec) {
                $cats[] = self::catEntry($sec, '', Seo::sectionUrl([$sec]), 'section');
                $addWords(self::normalize($sec['name']), 3);
                foreach ($sec['children'] as $sub) {
                    $cats[] = self::catEntry($sub, (string)$sec['name'], Seo::sectionUrl([$sec, $sub]), 'section');
                    $addWords(self::normalize($sub['name']), 4);
                    foreach ($sub['kinds'] as $k) {
                        $cats[] = self::catEntry($k, (string)$sub['name'], Seo::sectionUrl([$sec, $sub, $k]), 'kind');
                        $addWords(self::normalize($k['name']), 6);
                        $addWords(self::normalize($k['name_plural']), 2);
                    }
                }
            }
            if ($cats !== []) @file_put_contents($cf, json_encode(['cats' => $cats, 'words' => (object)$words], JSON_UNESCAPED_UNICODE), LOCK_EX);
        } catch (\Throwable) {
            // каталога ещё нет
        }
        $queries = [];
        try {
            foreach (Db::rows('SELECT q_norm, q_display, cnt FROM vs_shop_queries WHERE results_cnt > 0 ORDER BY cnt DESC, last_at DESC LIMIT 300') as $r) {
                if (Catalog::isTestText((string)$r['q_display'])) continue; // итог-покупатели № 1
                $queries[] = ['norm' => (string)$r['q_norm'], 'display' => (string)$r['q_display'], 'cnt' => (int)$r['cnt']];
                $addWords((string)$r['q_norm'], 1 + min(20, (int)$r['cnt']));
            }
        } catch (\Throwable) {
            // таблицы ещё нет — миграция 009 не применена
        }
        try {
            foreach (Db::rows("SELECT v.name FROM vs_shop_attr_values v JOIN vs_shop_attrs a ON a.id = v.attr_id WHERE a.type = 'select' AND a.is_filter = 1 LIMIT 400") as $r) {
                $addWords(self::normalize((string)$r['name']), 1);
            }
        } catch (\Throwable) {
        }
        arsort($words);
        return self::$dict = ['cats' => $cats, 'queries' => $queries, 'words' => $words];
    }

    private static function catEntry(array $row, string $parent, string $url, string $type): array
    {
        $lc = self::normalize((string)$row['name']);
        $pl = self::normalize((string)($row['name_plural'] ?? ''));
        return ['name' => (string)$row['name'], 'parent' => $parent, 'url' => $url, 'type' => $type, 'lc' => $lc, 'plural' => $pl,
                'bag' => self::bag($lc), 'bagPlural' => self::bag($pl), 'id' => (int)$row['id']];
    }

    /** «Мешок слов» — отсортированные слова через пробел (для равенства «куртка мужская» = «мужская куртка»). */
    private static function bag(string $lc): string
    {
        $w = array_values(array_filter(explode(' ', $lc), fn($x) => $x !== ''));
        sort($w);
        return implode(' ', $w);
    }

    /** Расстояние Левенштейна по символам UTF-8 с ранним выходом (> $max → $max + 1). */
    public static function distance(string $a, string $b, int $max = self::TYPO_DIST): int
    {
        $la = mb_strlen($a, 'UTF-8'); $lb = mb_strlen($b, 'UTF-8');
        if (abs($la - $lb) > $max) return $max + 1;
        if ($a === $b) return 0;
        $ca = mb_str_split($a, 1, 'UTF-8'); $cb = mb_str_split($b, 1, 'UTF-8');
        $prev = range(0, $lb);
        for ($i = 1; $i <= $la; $i++) {
            $cur = [$i];
            $rowMin = $i;
            for ($j = 1; $j <= $lb; $j++) {
                $cost = $ca[$i - 1] === $cb[$j - 1] ? 0 : 1;
                $cur[$j] = min($prev[$j] + 1, $cur[$j - 1] + 1, $prev[$j - 1] + $cost);
                if ($cur[$j] < $rowMin) $rowMin = $cur[$j];
            }
            if ($rowMin > $max) return $max + 1;
            $prev = $cur;
        }
        return $prev[$lb];
    }

    /** Латиница, набранная в русской раскладке → кириллица («ntktdbpjh» → «телевизор»). Только для строк без кириллицы. */
    public static function layout(string $lc): string
    {
        if (preg_match('~[а-я]~u', $lc) || !preg_match('~[a-z]~', $lc)) return $lc;
        static $map = null;
        if ($map === null) {
            $en = str_split("qwertyuiop[]asdfghjkl;'zxcvbnm,.");
            $ru = mb_str_split('йцукенгшщзхъфывапролджэячсмитьбю', 1, 'UTF-8');
            $map = array_combine($en, $ru) ?: [];
        }
        $out = '';
        foreach (str_split($lc) as $ch) {
            $out .= $map[$ch] ?? $ch;
        }
        return str_replace('ё', 'е', $out);
    }

    /** Есть ли в словаре слово с таким началом (значит, слово ещё не дописано — не правим). */
    private static function hasPrefix(string $w): bool
    {
        foreach (self::dict()['words'] as $wd => $_) {
            if (str_starts_with((string)$wd, $w)) return true; // 26.10: слово «200» PHP делает ключом-числом (TypeError в журнале)
        }
        return false;
    }

    /** Ближайшее слово словаря (≤ 2 правки, слова ≥ 5 букв) или null. */
    private static function nearest(string $w): ?string
    {
        if (mb_strlen($w, 'UTF-8') < self::TYPO_MIN) return null;
        $best = null; $bestD = self::TYPO_DIST + 1; $bestW = 0;
        foreach (self::dict()['words'] as $wd => $weight) {
            $wd = (string)$wd; // 26.10: числовые слова PHP хранит ключом-числом
            $d = self::distance($w, $wd);
            if ($d < $bestD || ($d === $bestD && $weight > $bestW)) { $best = $wd; $bestD = $d; $bestW = $weight; }
            if ($bestD === 1 && $weight >= 6) break;
        }
        return $bestD <= self::TYPO_DIST && $best !== $w ? $best : null;
    }

    /**
     * Молчаливое исправление: раскладка + опечатки по словам. Возвращает исправленный нормализованный запрос
     * (равен исходному, если править нечего или флаг shop.suggest.typo выключен).
     */
    public static function correct(string $norm): string
    {
        if ($norm === '' || !Flags::on('shop.suggest.typo')) return $norm;
        $lay = self::layout($norm);
        if ($lay !== $norm) {
            // раскладку переводим только если получилось похожее на наше слово — латинские бренды не трогаем
            $ok = false;
            foreach (explode(' ', $lay) as $w) {
                if ($w !== '' && (self::hasPrefix($w) || self::nearest($w) !== null)) { $ok = true; break; }
            }
            if ($ok) $norm = $lay;
        }
        $words = explode(' ', $norm);
        foreach ($words as $i => $w) {
            if ($w === '' || preg_match('~\d~', $w) || self::hasPrefix($w)) continue;
            $n = self::nearest($w);
            if ($n !== null) $words[$i] = $n;
        }
        return implode(' ', $words);
    }

    /** Строки запросов: сначала по началу, потом по началу слова; из таблицы запросов, добор — названиями видов. Без точного повтора набранного. */
    private static function queries(string $qc): array
    {
        $out = [];
        $seen = [$qc => true];
        $like = self::like($qc);
        try {
            $rows = Db::rows('SELECT q_display, q_norm FROM vs_shop_queries WHERE results_cnt > 0 AND q_norm <> ? AND (q_norm LIKE ? OR q_norm LIKE ?) ORDER BY (q_norm LIKE ?) DESC, cnt DESC, last_at DESC LIMIT ' . self::QUERIES,
                [$qc, $like . '%', '% ' . $like . '%', $like . '%']);
            foreach ($rows as $r) {
                if (Catalog::isTestText((string)$r['q_display'])) continue; // итог-покупатели № 1: запросы тестировщиков не подсказываем
                $out[] = (string)$r['q_display'];
                $seen[(string)$r['q_norm']] = true;
            }
        } catch (\Throwable) {
        }
        if (count($out) < self::QUERIES) {
            foreach (self::matchCats($qc, 20) as $c) {
                if (count($out) >= self::QUERIES) break;
                if ($c['type'] !== 'kind') continue; // разделы — только в своём ярусе, их описательные формы («товары для дома») запросами не выдаём
                $t = $c['via'];
                if (isset($seen[$t])) continue;
                $seen[$t] = true;
                $out[] = $t;
            }
        }
        return $out;
    }

    /** Разделы и виды по запросу: точное совпадение, начало названия, начало слова, мешок слов, множественное число. */
    private static function matchCats(string $qc, int $limit): array
    {
        $bag = self::bag($qc);
        $scored = [];
        foreach (self::dict()['cats'] as $i => $c) {
            $s = null;
            $c['via'] = $c['lc']; // какой формой совпало (название или множественное число) — для строк запросов
            if ($c['lc'] === $qc || $c['bag'] === $bag) $s = 0;
            elseif ($c['plural'] === $qc || ($c['bagPlural'] !== '' && $c['bagPlural'] === $bag)) { $s = 0; $c['via'] = $c['plural']; }
            elseif (str_starts_with($c['lc'], $qc)) $s = 1;
            elseif ($c['plural'] !== '' && str_starts_with($c['plural'], $qc)) { $s = 1; $c['via'] = $c['plural']; }
            elseif (str_contains(' ' . $c['lc'], ' ' . $qc)) $s = 2;
            elseif ($c['plural'] !== '' && str_contains(' ' . $c['plural'], ' ' . $qc)) { $s = 2; $c['via'] = $c['plural']; }
            if ($s !== null) $scored[] = [$s, $c['type'] === 'kind' ? 0 : 1, $i, $c];
        }
        usort($scored, fn($a, $b) => [$a[0], $a[1], $a[2]] <=> [$b[0], $b[1], $b[2]]);
        return array_map(fn($x) => $x[3], array_slice($scored, 0, $limit));
    }

    /** Чипы-уточнители: слово не дописано → варианты слова; дописано → следующее слово (из частых запросов и названий). */
    private static function chips(string $qc, bool $complete): array
    {
        $words = explode(' ', $qc);
        $last = end($words) ?: '';
        $head = implode(' ', array_slice($words, 0, -1));
        $dict = self::dict();
        $isWord = isset($dict['words'][$last]) || is_numeric($last); // число («кастрюля 5») — слово дописано, предлагаем следующее
        $out = [];
        $variants = function () use ($last, $head, $words, $dict, &$out): void {
            foreach ($dict['words'] as $wd => $_) {
                $wd = (string)$wd; // 26.10: см. hasPrefix
                if (count($out) >= self::CHIPS) break;
                if ($wd === $last || !str_starts_with($wd, $last) || in_array($wd, $words, true)) continue;
                $out[] = ['t' => $wd, 'v' => ($head !== '' ? $head . ' ' : '') . $wd . ' '];
            }
        };
        $next = function () use ($qc, $words, $dict, &$out): void {
            $cand = [];
            foreach ($dict['queries'] as $q) {
                if (!str_starts_with($q['norm'], $qc . ' ')) continue;
                $rest = explode(' ', substr($q['norm'], strlen($qc) + 1));
                $w = $rest[0] ?? '';
                if ($w !== '' && in_array($w, self::STOP, true)) $w = isset($rest[1]) && $rest[1] !== '' ? $w . ' ' . $rest[1] : ''; // «для» → «для бега»
                if ($w !== '' && !in_array($w, $words, true)) $cand[$w] = ($cand[$w] ?? 0) + $q['cnt'];
            }
            foreach ($dict['cats'] as $c) {
                foreach ([$c['lc'], $c['plural']] as $nm) {
                    if ($nm === '' || !str_contains(' ' . $nm . ' ', ' ' . $qc . ' ')) continue;
                    foreach (explode(' ', $nm) as $w) {
                        if ($w !== '' && preg_match('~\p{L}{2,}|\d~u', $w) && !in_array($w, $words, true) && !in_array($w, self::STOP, true)) $cand[$w] = ($cand[$w] ?? 0) + 2; // 26.10 ночь: чипы «·» и «в» из названий разделов — мусор
                    }
                }
            }
            arsort($cand);
            $seen = [];
            foreach (array_keys($cand) as $w) {
                if (count($out) >= self::CHIPS) break;
                $w = trim((string)$w, " \t.,;:·«»\"-"); // 26.10 ночь: «кеды,» и «·» → без знаков; одиночные знаки и предлоги не показываем
                if (!preg_match('~\p{L}{2,}|\d~u', $w) || isset($seen[$w]) || in_array($w, $words, true)) continue;
                $seen[$w] = true;
                $out[] = ['t' => $w, 'v' => $qc . ' ' . $w . ' '];
            }
        };
        if ($complete || $isWord) { $next(); if ($out === [] && !$complete && !is_numeric($last)) $variants(); }
        else { $variants(); if ($out === []) $next(); }
        return $out;
    }

    /** Продавцы по началу названия или началу слова (по набранному и по исправленному). */
    private static function sellers(string $norm, string $qc): array
    {
        $out = [];
        try {
            $a = self::like($norm); $b = self::like($qc);
            $rows = Db::rows('SELECT name, slug FROM vs_biz_companies WHERE (name LIKE ? OR name LIKE ? OR name LIKE ? OR name LIKE ?)' . (Catalog::hideTest() ? ' AND is_test = 0' : '') . ' ORDER BY rating DESC, ratings_count DESC, id LIMIT ' . self::SELLERS,
                [$a . '%', '% ' . $a . '%', $b . '%', '% ' . $b . '%']);
            foreach ($rows as $r) $out[] = ['name' => (string)$r['name'], 'url' => Seo::sellerUrl($r)];
        } catch (\Throwable) {
        }
        return $out;
    }

    /** «Часто ищут»: семь самых частых запросов с результатами. */
    public static function popular(): array
    {
        return array_map(fn($q) => $q['display'], array_slice(self::dict()['queries'], 0, self::POPULAR));
    }

    /** Полный ответ подсказок для набранного $q: {chips, queries, cats, sellers, corrected}. */
    public static function suggest(string $q): array
    {
        $empty = ['chips' => [], 'queries' => [], 'cats' => [], 'sellers' => [], 'corrected' => null];
        if (!Flags::on('shop.suggest.enabled')) return $empty;
        $complete = $q !== '' && preg_match('~\s$~u', $q) === 1;
        $norm = self::normalize($q);
        if ($norm === '') return ['queries' => self::popular()] + $empty;
        if (!preg_match('~^[a-zа-я0-9][a-zа-я0-9 .,\-/+"«»]*$~u', $norm)) return $empty; // только буквы, цифры и простые знаки
        $qc = self::correct($norm);
        $cats = array_map(fn($c) => ['name' => $c['name'], 'parent' => $c['parent'] !== '' ? $c['parent'] : null, 'url' => $c['url']], self::matchCats($qc, self::CATS));
        return [
            'chips' => self::chips($qc, $complete),
            'queries' => self::queries($qc),
            'cats' => $cats,
            'sellers' => self::sellers($norm, $qc),
            'corrected' => $qc !== $norm ? $qc : null,
        ];
    }

    /**
     * Предсказание раздела после Enter: запрос = название вида/раздела (точно, во множественном числе, теми же словами),
     * одно слово = первое слово ровно одного вида. Возвращает запись словаря (name, parent, url, type, id) или null.
     */
    public static function predictCategory(string $q): ?array
    {
        if (!Flags::on('shop.suggest.predict_category')) return null;
        $qc = self::correct(self::normalize($q));
        if ($qc === '') return null;
        $bag = self::bag($qc);
        $cats = self::dict()['cats'];
        foreach ($cats as $c) {
            if ($c['lc'] === $qc || $c['plural'] === $qc || $c['bag'] === $bag || ($c['bagPlural'] !== '' && $c['bagPlural'] === $bag)) return $c;
        }
        if (!str_contains($qc, ' ')) {
            $hits = [];
            foreach ($cats as $c) {
                if ($c['type'] === 'kind' && (str_starts_with($c['lc'], $qc . ' ') || str_starts_with($c['plural'], $qc . ' '))) $hits[] = $c;
            }
            if (count($hits) === 1) return $hits[0];
        }
        return null;
    }

    /** Чипы-подборки над выдачей: соседние частые запросы с тем же первым словом (сам запрос не повторяется). [{label, url}] */
    public static function collections(string $q): array
    {
        $qc = self::correct(self::normalize($q));
        if ($qc === '') return [];
        $first = explode(' ', $qc)[0];
        if (mb_strlen($first, 'UTF-8') < 3) return [];
        $out = [];
        try {
            $like = self::like($first);
            $rows = Db::rows('SELECT q_display, q_norm FROM vs_shop_queries WHERE results_cnt > 0 AND q_norm <> ? AND (q_norm = ? OR q_norm LIKE ?) ORDER BY cnt DESC, last_at DESC LIMIT ' . self::COLLECTIONS, [$qc, $first, $like . ' %']);
            foreach ($rows as $r) if (!Catalog::isTestText((string)$r['q_display'])) $out[] = ['label' => (string)$r['q_display'], 'url' => '/shop/search/?q=' . rawurlencode((string)$r['q_display'])]; // итог-покупатели № 1
        } catch (\Throwable) {
        }
        return $out;
    }

    /** Учёт запроса: INSERT … ON DUPLICATE KEY UPDATE. Без персональных данных: «@», семь цифр подряд, короче двух знаков — не пишем. Ошибки наружу не отдаёт. */
    public static function record(string $q, int $results): void
    {
        $norm = self::normalize($q);
        if (mb_strlen($norm, 'UTF-8') < 2 || str_contains($norm, '@') || preg_match('~\d{7,}~', $norm) || preg_match('~[<>{}\\\\]~', $norm)) return;
        $display = mb_substr(trim(preg_replace('~\s+~u', ' ', $q) ?? $q), 0, self::Q_MAX, 'UTF-8');
        // итог-код № 45: один и тот же запрос с одного адреса считается раз в сутки, всего — не больше 30 учётов в час с адреса.
        // Повторами из одного места «Часто ищут» больше не подменить: нужен поток разных посетителей.
        if (PHP_SAPI !== 'cli' && (!Http::rate('suggest-q|' . $norm, 1, 86400) || !Http::rate('suggest-rec', 30, 3600))) return;
        try {
            Db::pdo()->prepare('INSERT INTO vs_shop_queries (q_norm, q_display, cnt, results_cnt, last_at) VALUES (?, ?, 1, ?, NOW()) ON DUPLICATE KEY UPDATE cnt = cnt + 1, results_cnt = VALUES(results_cnt), last_at = NOW()')
                ->execute([$norm, $display, max(0, $results)]);
        } catch (\Throwable $e) {
            error_log('[shop] suggest.record: ' . $e->getMessage());
        }
    }

    /** GET /shop/api/suggest/?q=<строка> → JSON {chips, queries, cats, sellers, corrected}; кэш 60 с. Только GET, лимит 80 знаков, ошибок наружу нет. */
    public static function api(): never
    {
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: public, max-age=60');
        header('Vary: Accept-Encoding');
        if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'GET') {
            http_response_code(405);
            echo '{}';
            exit;
        }
        if (!Http::rate('suggest', 240, 60)) { http_response_code(429); header('Cache-Control: no-store'); header('Retry-After: 60'); echo '{}'; exit; } // итог-код № 45
        $q = (string)($_GET['q'] ?? '');
        if (mb_strlen($q, 'UTF-8') > self::Q_MAX) $q = mb_substr($q, 0, self::Q_MAX, 'UTF-8');
        try {
            echo View::json(self::suggest($q));
        } catch (\Throwable $e) {
            error_log('[shop] suggest.api: ' . $e->getMessage());
            echo View::json(['chips' => [], 'queries' => [], 'cats' => [], 'sellers' => [], 'corrected' => null]);
        }
        exit;
    }
}
