<?php
/** Read adapter for the installed package 38 tables. No mail, AI, upload, bot or business-write entry points. */
declare(strict_types=1);
final class VsDashContentRead
{
    public const WRITE_REASON = 'Доступен просмотр данных. Изменения, отправка ответов и загрузка файлов будут доступны после проверки этих операций.';
    private const T_ART = 'vs_help_articles';
    private const FLAGS = ['ai_suggest', 'kb_suggest', 'rating', 'auto_assign', 'sla_alert', 'work_hours'];
    public const KINDS = ['service' => 'Сервис', 'delivery' => 'Доставка', 'payment' => 'Оплата', 'media' => 'СМИ', 'supplier' => 'Поставщик', 'other' => 'Другое'];
    public const UP_PRESS = '/uploads/press/', UP_PARTNERS = '/uploads/partners/';
    private const STOP = ['как','что','где','это','мне','мой','моя','мое','мои','меня','мы','вы','вам','нам','мою','для','или','при','если','можно','ли','не','на',
        'в','с','и','а','по','от','до','за','о','об','у','к','из','же','бы','то','так','есть','когда','почему','сколько','какой','какие','какая','нужно','надо',
        'хочу','ваш','ваши','свой','свою','его','ее','их','они','он','она','там','тут','тоже','уже','еще','все','всё','очень','просто','пожалуйста','здравствуйте',
        'привет','добрый','день','подскажите','скажите','вопрос','помогите','чтобы','был','была','было','будет'];
    private const VOW = 'аеиоуыэюяйь';

    public static function q(string $sql, array $a = []): PDOStatement
    {
        if (!preg_match('/^\s*SELECT\b/i', $sql)) throw new LogicException('Read-only content query');
        $st = db()->prepare($sql); $st->execute($a); return $st;
    }
    public static function capabilities(): array { return ['write' => false, 'write_reason' => self::WRITE_REASON]; }
    public static function average($value, int $precision = 1): ?float { return $value === null || $value === false ? null : round((float)$value, $precision); }
    public static function percent($value): ?int { return $value === null || $value === false ? null : (int)round((float)$value); }
    public static function audit(array $A, string $section, string $target): void
    {
        if (function_exists('vsdOA')) vsdOA($A, $section, 'view', $target);
    }
    public static function maskMail(?string $value): ?string
    {
        if (!$value) return null;
        $at = strrpos($value, '@');
        return $at === false ? '•••' : mb_substr($value, 0, 1) . '•••@' . mb_substr(substr($value, $at + 1), 0, 1) . '•••';
    }
    public static function get(string $k, string $def = ''): string
    {
        static $c = null;
        if ($c === null) { $c = []; foreach (self::q('SELECT k, v FROM vs_help_desk_settings')->fetchAll(PDO::FETCH_NUM) as [$a, $b]) $c[$a] = (string)$b; }
        return $c[$k] ?? $def;
    }
    public static function flag(string $f): bool { return in_array($f, self::FLAGS, true) && self::get('flag.' . $f, '0') === '1'; }
    public static function settings(): array
    {
        $o = ['flags' => [], 'reopen_days' => (int)self::get('num.reopen_days', '7'), 'agents' => array_values(array_filter(array_map('intval', explode(',', self::get('list.agents', ''))))), 'sla' => []];
        foreach (self::FLAGS as $f) $o['flags'][$f] = self::flag($f);
        foreach (self::q('SELECT queue, priority, hours FROM vs_help_sla ORDER BY queue, priority')->fetchAll(PDO::FETCH_ASSOC) as $r) $o['sla'][$r['queue']][(int)$r['priority']] = (int)$r['hours'];
        $o['ai_ready'] = false; // No external suggestions in this read adapter.
        $o['capabilities'] = self::capabilities();
        return $o;
    }
    public static function kb(string $text, int $n = 3): array
    {
        if ($text === '') return [];
        $out = [];
        foreach (self::search(mb_substr(self::mask($text), 0, 600), false, $n) as $h) {
            $a = $h[0] ?? null; if (!is_array($a) || empty($a['slug'])) continue;
            $out[] = ['slug' => $a['slug'], 'title' => (string)$a['title'], 'short' => (string)($a['short'] ?? ''), 'url' => self::url($a), 'score' => (int)($h[1] ?? 0)];
        }
        return $out;
    }
    public static function related(array $t): array
    {
        $o = ['user' => null, 'ad' => null, 'order' => null, 'history' => []];
        try {
            if ($t['user_id']) {
                $u = self::q('SELECT id, name, created_at, status FROM users WHERE id = ?', [(int)$t['user_id']])->fetch(PDO::FETCH_ASSOC);   // АДАПТЕР: users
                if ($u) $o['user'] = ['id' => (int)$u['id'], 'name' => mb_substr((string)$u['name'], 0, 1) . '•••', 'since' => substr((string)$u['created_at'], 0, 10), 'status' => (string)($u['status'] ?? ''),
                    'tickets' => (int)self::q('SELECT COUNT(*) FROM vs_help_tickets WHERE user_id = ?', [(int)$t['user_id']])->fetchColumn(), 'url' => '/admin2/?s=users&id=' . (int)$u['id']];
                $o['history'] = self::q('SELECT id, ticket_no, created_at, status, rating FROM vs_help_tickets WHERE user_id = ? AND id <> ? ORDER BY id DESC LIMIT 5', [(int)$t['user_id'], (int)$t['id']])->fetchAll(PDO::FETCH_ASSOC);
            }
        } catch (Throwable $e) { }
        try {
            if ($t['ad_id']) { $a = self::q('SELECT id, title, status FROM ads WHERE id = ?', [(int)$t['ad_id']])->fetch(PDO::FETCH_ASSOC);                         // АДАПТЕР: ads
                if ($a) $o['ad'] = ['id' => (int)$a['id'], 'title' => mb_substr((string)$a['title'], 0, 80), 'status' => (string)$a['status'], 'url' => '/admin2/?s=ads&id=' . (int)$a['id']]; }
        } catch (Throwable $e) { }
        try {
            if (!empty($t['link_order_id'])) { $r = self::q('SELECT id, status FROM vs_shop_orders WHERE id = ?', [(int)$t['link_order_id']])->fetch(PDO::FETCH_ASSOC);   // АДАПТЕР: заказы 55
                if ($r) $o['order'] = ['id' => (int)$r['id'], 'status' => (string)$r['status'], 'url' => '/admin2/?s=shop_orders&id=' . (int)$r['id']]; }
        } catch (Throwable $e) { }
        return $o;
    }
    public static function report(int $days): array
    {
        $days = max(1, min(90, $days)); $w = 'created_at > UTC_TIMESTAMP() - INTERVAL ' . $days . ' DAY';
        $r = ['days' => $days];
        $r['total'] = (int)self::q("SELECT COUNT(*) FROM vs_help_tickets WHERE $w")->fetchColumn();
        $r['by_status'] = array_map('intval', self::q("SELECT status, COUNT(*) FROM vs_help_tickets WHERE $w GROUP BY status")->fetchAll(PDO::FETCH_KEY_PAIR));
        $r['by_queue'] = array_map('intval', self::q("SELECT queue, COUNT(*) FROM vs_help_tickets WHERE $w GROUP BY queue")->fetchAll(PDO::FETCH_KEY_PAIR));
        $r['first_reply_h'] = self::average(self::q("SELECT AVG(TIMESTAMPDIFF(MINUTE, created_at, first_reply_at)) / 60 FROM vs_help_tickets WHERE $w AND first_reply_at IS NOT NULL")->fetchColumn(), 1);
        $r['in_sla_pct'] = self::percent(self::q("SELECT 100 * AVG(first_reply_at <= due_at) FROM vs_help_tickets WHERE $w AND first_reply_at IS NOT NULL AND due_at IS NOT NULL")->fetchColumn());
        $r['overdue_now'] = (int)self::q("SELECT COUNT(*) FROM vs_help_tickets WHERE status IN ('new','open') AND first_reply_at IS NULL AND due_at < UTC_TIMESTAMP()")->fetchColumn();
        $r['rating'] = self::average(self::q("SELECT AVG(rating) FROM vs_help_tickets WHERE $w AND rating IS NOT NULL")->fetchColumn(), 1);
        $r['rated'] = (int)self::q("SELECT COUNT(*) FROM vs_help_tickets WHERE $w AND rating IS NOT NULL")->fetchColumn();
        $r['agents'] = self::q("SELECT admin_id id, COUNT(*) n, ROUND(AVG(TIMESTAMPDIFF(MINUTE, created_at, first_reply_at)) / 60, 1) h, ROUND(AVG(rating), 1) rating FROM vs_help_tickets WHERE $w AND admin_id IS NOT NULL GROUP BY admin_id ORDER BY n DESC LIMIT 20")->fetchAll(PDO::FETCH_ASSOC);
        $r['topics'] = self::q("SELECT CONCAT(topic, '/', sub) t, COUNT(*) n FROM vs_help_tickets WHERE $w GROUP BY topic, sub ORDER BY n DESC LIMIT 10")->fetchAll(PDO::FETCH_ASSOC);
        $r['tpl'] = self::q('SELECT code, title, used FROM vs_help_reply_tpl ORDER BY used DESC LIMIT 10')->fetchAll(PDO::FETCH_ASSOC);
        $r['ai_share'] = self::percent(self::q("SELECT 100 * AVG(ai_used) FROM vs_help_ticket_msgs WHERE author = 'staff' AND created_at > UTC_TIMESTAMP() - INTERVAL $days DAY")->fetchColumn());
        return $r;
    }
    public static function articles(): array
    {
        $st = self::q('SELECT id, slug, topic, title, short, body, links, kw, is_popular FROM ' . self::T_ART . ' WHERE is_published = 1 ORDER BY sort_order, id');
        $rows = $st ? $st->fetchAll(PDO::FETCH_ASSOC) : [];
        foreach ($rows as &$r) { $r['links'] = json_decode((string)$r['links'], true) ?: []; $r['body'] = json_decode((string)$r['body'], true) ?: []; }
        unset($r);
        return $rows;
    }
    public static function norm(string $s): array
    {
        $s = mb_strtolower($s, 'UTF-8'); $s = str_replace('ё', 'е', $s);
        $s = preg_replace('/[^\p{L}\p{N}]+/u', ' ', $s) ?? '';
        $out = [];
        foreach (preg_split('/\s+/u', trim($s)) ?: [] as $w) {
            if (mb_strlen($w) < 2 || in_array($w, self::STOP, true)) continue;
            $out[] = $w;
        }
        return $out;
    }
    public static function stem(string $w): string
    {
        $n = mb_strlen($w);
        if ($n >= 6) return mb_substr($w, 0, 5);
        if ($n === 5) return mb_substr($w, 0, 4);
        if ($n === 4 && mb_strpos(self::VOW, mb_substr($w, 3, 1)) !== false) return mb_substr($w, 0, 3);
        return $w;
    }
    public static function stems(string $s): array { return array_values(array_unique(array_map([self::class, 'stem'], self::norm($s)))); }
    public static function search(string $q, bool $withBody = true, int $limit = 3): array
    {
        $qs = self::stems($q);
        if (!$qs) return [];
        $res = [];
        foreach (self::articles() as $a) {
            $t = self::stems($a['title']); $k = self::stems($a['kw']); $x = self::stems($a['short'] . ' ' . ($withBody ? implode(' ', $a['body']) : ''));
            $sc = 0; $hit = 0;
            foreach ($qs as $w) {
                if (in_array($w, $t, true)) { $sc += 3; $hit++; }
                elseif (in_array($w, $k, true)) { $sc += 2; $hit++; }
                elseif (in_array($w, $x, true)) { $sc += 1; $hit++; }
            }
            if ($sc > 0) $res[] = [$a, $sc, $hit / count($qs)];
        }
        usort($res, fn($a, $b) => [$b[1], $b[2]] <=> [$a[1], $a[2]]);
        return array_slice($res, 0, $limit);
    }
    public static function mask(string $t): string
    {
        if (class_exists('VsChatPlus') && method_exists('VsChatPlus', 'mask')) $t = VsChatPlus::mask($t);   // пакет 33, если стоит
        $t = preg_replace('/[\w.+-]+@[\w-]+(\.[\w-]+)+/u', '[почта]', $t) ?? $t;
        $t = preg_replace('/(?:\d[ \-]?){12,19}/u', '[номер]', $t) ?? $t;                      // карты, счета
        $t = preg_replace('/(?:\+7|8)[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}/u', '[телефон]', $t) ?? $t;
        $t = preg_replace('/(?<!\d)\d{4,8}(?!\d)/u', '[код]', $t) ?? $t;                         // коды из SMS и т. п.
        $t = preg_replace('/(парол\w*|pass\w*)\s*[:=\-]?\s*\S+/iu', '$1 [скрыто]', $t) ?? $t;
        return $t;
    }
    public static function url(array $a): string { return '/help/' . rawurlencode($a['slug']) . '/'; }
    public static function stats(int $days): array
    {
        $days = max(7, min(180, $days));
        $rows = self::q("SELECT c.obj, c.obj_id, SUM(c.views) v, SUM(c.clicks) k FROM vs_press_clicks c WHERE c.day > CURDATE() - INTERVAL $days DAY GROUP BY c.obj, c.obj_id ORDER BY k DESC LIMIT 50")->fetchAll(PDO::FETCH_ASSOC);
        $names = ['press' => [], 'partner' => []];
        foreach (self::q('SELECT id, title FROM vs_press_posts')->fetchAll(PDO::FETCH_KEY_PAIR) as $i => $t) $names['press'][$i] = $t;
        foreach (self::q('SELECT id, name FROM vs_partners')->fetchAll(PDO::FETCH_KEY_PAIR) as $i => $t) $names['partner'][$i] = $t;
        $out = array_map(fn($r) => ['obj' => $r['obj'], 'id' => (int)$r['obj_id'], 'name' => (string)($names[$r['obj']][$r['obj_id']] ?? '—'), 'views' => (int)$r['v'], 'clicks' => (int)$r['k'],
            'ctr' => (int)$r['v'] > 0 ? round(100 * (int)$r['k'] / (int)$r['v'], 1) : null], $rows);
        $byDay = self::q("SELECT day, SUM(views) v, SUM(clicks) k FROM vs_press_clicks WHERE day > CURDATE() - INTERVAL $days DAY GROUP BY day ORDER BY day")->fetchAll(PDO::FETCH_ASSOC);
        return ['days' => $days, 'items' => $out, 'by_day' => $byDay];
    }
}
