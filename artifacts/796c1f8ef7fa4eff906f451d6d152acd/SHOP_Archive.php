<?php
// ВикСейл / VikSale /shop/ — Archive: архив переписки и обращений, запросы госорганов (Э23). Автор: агент Claude, 26.10.2026.
//
// ЕДИНАЯ ТОЧКА записи — Archive::log([...]). Журнал vs_shop_messages только пополняется: текст не правится; «удаление» —
// пометка deleted_at с причиной и кто; затирание текста по сроку хранения — только при флаге shop.archive.purge и никогда при legal_hold.
// Цепочка хешей: hash = sha256(prev_hash|ts|channel|thread_key|from_kind|from_id|text_sha), text_sha = sha256(text).
// Источники: прямые вызовы (Adapters::sendSms/sendMail, ReviewsArchive::log, ответы продавца) + догонка ботом archive_sync
// из vs_shop_reviews / vs_shop_questions / vs_shop_reviews_log / vs_shop_order_events / vs_shop_mod_log / vs_shop_admin_log
// (ключ src уникален — повторная догонка дублей не создаёт).
// Вложения: www/uploads/shop/archive/ (та же папка, что у ReviewsArchive), случайное имя, finfo, ≤10 МБ; прямой доступ закрыт (.htaccess + router.php).
// Выгрузки дел госорганов — вне корня сайта: <корень проекта>/data/shop_archive/exports/.
declare(strict_types=1);

namespace Shop;

final class Archive
{
    public const CHANNELS = [
        'review' => 'Отзыв', 'question' => 'Вопрос', 'answer' => 'Ответ', 'order_chat' => 'Заказ', 'support' => 'Поддержка', 'complaint' => 'Претензия, жалоба',
        'moderation' => 'Модерация', 'admin_note' => 'Заметка администрации', 'sms' => 'СМС', 'mail' => 'Письмо', 'system' => 'Служебное событие',
    ];
    public const KINDS = ['buyer' => 'покупатель', 'seller' => 'продавец', 'admin' => 'администрация', 'bot' => 'бот', 'system' => 'система'];
    public const AUTHORITIES = ['court' => 'Суд', 'police' => 'Полиция, СК (УПК, ОРД)', 'fas' => 'ФАС России', 'rkn' => 'Роскомнадзор', 'fns' => 'ФНС России', 'prosecutor' => 'Прокуратура', 'other' => 'Иной орган'];
    /** Срок ответа по умолчанию, рабочих дней (если в запросе свой срок — ставится он). Основания — в документе разведки 26.10. */
    public const AUTH_DAYS = ['court' => 5, 'police' => 3, 'fas' => 5, 'rkn' => 10, 'fns' => 5, 'prosecutor' => 5, 'other' => 10];
    public const CASE_STATUS = ['new' => 'Новое', 'collecting' => 'Собирается', 'ready' => 'Готово к отправке', 'sent' => 'Отправлено', 'closed' => 'Закрыто'];
    public const FILE_MAX = 10 * 1024 * 1024;
    private const TYPES = ['application/pdf' => 'pdf', 'image/jpeg' => 'jpg', 'image/png' => 'png', 'text/plain' => 'txt', 'message/rfc822' => 'eml', 'application/zip' => 'zip', 'application/x-zip-compressed' => 'zip'];
    private const THREAD_RE = '~^(order|product|user|ticket|review|question|contact|case|admin):[a-z0-9:_.-]{1,50}$~';

    private static ?string $lastHash = null;

    // ======================================================================
    // ЗАПИСЬ
    // ======================================================================

    /**
     * Записать сообщение. Поля: channel, thread_key, from_kind, from_id, to_kind, to_id, user_id, company_id, order_id, text, attachments (массив id),
     * status, src (ключ источника — уникален: повтор игнорируется), ts ('Y-m-d H:i:s', по умолчанию сейчас). Возвращает id или null (выключено/повтор/ошибка).
     * Никогда не бросает исключений наружу — архив не должен ломать основное действие.
     */
    public static function log(array $m): ?int
    {
        try {
            if (!Flags::on('shop.archive.enabled')) return null;
            if (!self::lock()) { error_log('[shop-archive] нет блокировки цепочки'); return null; }
            try {
                self::$lastHash = null;
                return self::insert($m);
            } finally {
                self::unlock();
            }
        } catch (\Throwable $e) {
            error_log('[shop-archive] log: ' . $e->getMessage());
            return null;
        }
    }

    /** Вставка под уже взятой блокировкой (используется пакетами догонки). */
    private static function insert(array $m): ?int
    {
        $ch = (string)($m['channel'] ?? '');
        if (!isset(self::CHANNELS[$ch])) throw new \InvalidArgumentException('неизвестный канал ' . $ch);
        $thread = (string)($m['thread_key'] ?? '');
        if (!preg_match(self::THREAD_RE, $thread)) throw new \InvalidArgumentException('плохой thread_key');
        $from = isset(self::KINDS[$m['from_kind'] ?? '']) ? (string)$m['from_kind'] : 'system';
        $to = isset(self::KINDS[$m['to_kind'] ?? '']) ? (string)$m['to_kind'] : null;
        $ts = (string)($m['ts'] ?? '');
        if (!preg_match('~^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$~', $ts)) $ts = date('Y-m-d H:i:s');
        $text = (string)($m['text'] ?? '');
        $text = preg_replace('~[^\P{C}\n\t]+~u', '', $text) ?? $text; // управляющие символы прочь (переносы оставляем)
        $text = mb_substr($text, 0, 20000);
        $tsha = hash('sha256', $text);
        $fromId = isset($m['from_id']) && $m['from_id'] !== null && $m['from_id'] !== '' ? (int)$m['from_id'] : null;
        $hash = '';
        if (Flags::on('shop.archive.hash_chain')) {
            if (self::$lastHash === null) self::$lastHash = (string)(Db::val("SELECT hash FROM vs_shop_messages WHERE hash <> '' ORDER BY id DESC LIMIT 1") ?: '');
            $hash = self::chainHash(self::$lastHash, $ts, $ch, $thread, $from, $fromId, $tsha);
        }
        $att = isset($m['attachments']) && is_array($m['attachments']) && $m['attachments'] ? json_encode(array_values(array_map('intval', $m['attachments']))) : null;
        $n = Db::exec('INSERT IGNORE INTO vs_shop_messages (ts, channel, thread_key, from_kind, from_id, to_kind, to_id, user_id, company_id, order_id, text, text_sha, attachments, ip_hash, sid, status, src, hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', [
            $ts, $ch, $thread, $from, $fromId, $to, self::nInt($m['to_id'] ?? null), self::nInt($m['user_id'] ?? null), self::nInt($m['company_id'] ?? null), self::nInt($m['order_id'] ?? null),
            $text, $tsha, $att, self::ipHash(), self::sid(), mb_substr((string)($m['status'] ?? 'ok'), 0, 20), isset($m['src']) ? mb_substr((string)$m['src'], 0, 80) : null, $hash,
        ]);
        if ($n === 0) return null; // повтор по src — цепочка не сдвигается
        if ($hash !== '') self::$lastHash = $hash;
        return (int)Db::pdo()->lastInsertId();
    }

    public static function chainHash(string $prev, string $ts, string $ch, string $thread, string $from, ?int $fromId, string $tsha): string
    {
        return hash('sha256', implode('|', [$prev, $ts, $ch, $thread, $from, (string)($fromId ?? ''), $tsha]));
    }

    private static function nInt(mixed $v): ?int
    {
        return $v === null || $v === '' || (int)$v <= 0 ? null : (int)$v;
    }

    private static function lock(): bool
    {
        return (int)Db::val("SELECT GET_LOCK('vs_shop_archive_chain', 10)") === 1;
    }

    private static function unlock(): void
    {
        Db::val("SELECT RELEASE_LOCK('vs_shop_archive_chain')");
    }

    private static function ipHash(): string
    {
        $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');
        return $ip === '' ? '' : Keys::hash('vs-archive', $ip);
    }

    private static function sid(): string
    {
        return session_status() === PHP_SESSION_ACTIVE && session_id() !== '' ? substr(hash('sha256', session_id() . '|vs-archive'), 0, 32) : '';
    }

    /** Копия исходящего СМС/письма (вызывается из Adapters одной строкой). Коды входа маскируются. Никогда не бросает. */
    public static function outbound(string $kind, string $to, string $text, string $subject = ''): void
    {
        try {
            if (!in_array($kind, ['sms', 'mail'], true) || !Flags::on('shop.archive.sms_mail')) return;
            if (preg_match('~код~iu', $text . ' ' . $subject)) $text = preg_replace('~(?<!\d)\d{4,8}(?!\d)~', '••••••', $text) ?? $text;
            $to = trim($to);
            $uid = $kind === 'mail' ? UserStore::idByEmail($to) : UserStore::idByPhone($to); // отчёт 08: адаптер пользователей (own/core)
            $thread = $uid ? 'user:' . (int)$uid : 'contact:' . substr(hash('sha256', mb_strtolower($to)), 0, 12);
            $body = ($kind === 'mail' ? 'Кому: ' . $to . "\nТема: " . $subject . "\n\n" : 'Кому: ' . $to . "\n\n") . $text;
            self::log(['channel' => $kind, 'thread_key' => $thread, 'from_kind' => 'system', 'to_kind' => $uid ? 'buyer' : null, 'to_id' => $uid ?: null, 'user_id' => $uid ?: null, 'text' => $body]);
        } catch (\Throwable $e) {
            error_log('[shop-archive] outbound: ' . $e->getMessage());
        }
    }

    // ======================================================================
    // ДОГОНКА ИЗ ДРУГИХ ТАБЛИЦ (повторяемо: src уникален, курсоры в vs_shop_archive_state)
    // ======================================================================

    public static function state(string $k, ?string $default = null): ?string
    {
        $v = Db::val('SELECT v FROM vs_shop_archive_state WHERE k = ?', [$k]);
        return $v === false ? $default : (string)$v;
    }

    public static function setState(string $k, string $v): void
    {
        Db::exec('INSERT INTO vs_shop_archive_state (k, v) VALUES (?,?) ON DUPLICATE KEY UPDATE v = VALUES(v)', [$k, mb_substr($v, 0, 2000)]);
    }

    /** Пакетная запись: одна блокировка и одна транзакция на пачку. Возвращает число новых строк. */
    private static function batch(array $msgs): int
    {
        if (!$msgs || !Flags::on('shop.archive.enabled')) return 0;
        if (!self::lock()) throw new \RuntimeException('нет блокировки цепочки');
        $n = 0;
        $pdo = Db::pdo();
        try {
            self::$lastHash = null;
            $pdo->beginTransaction();
            foreach ($msgs as $m) { if (self::insert($m) !== null) $n++; }
            $pdo->commit();
        } catch (\Throwable $e) {
            if ($pdo->inTransaction()) $pdo->rollBack();
            self::$lastHash = null;
            throw $e;
        } finally {
            self::unlock();
        }
        return $n;
    }

    /** Всё сразу (бот archive_sync). Возвращает [источник => новых строк]. */
    public static function syncAll(): array
    {
        $r = [];
        $r['reviews'] = self::importReviews('review');
        $r['questions'] = self::importReviews('question');
        $r['answers'] = self::syncAnswers();
        $r['reviews_log'] = self::syncReviewsLog();
        $r['orders'] = self::importOrderEvents();
        $r['moderation'] = self::importModLog();
        $r['admin'] = self::importAdminLog();
        return $r;
    }

    /** Отзывы или вопросы (сами тексты) — по курсору id. */
    public static function importReviews(string $kind, int $limit = 2000): int
    {
        $t = $kind === 'question' ? 'vs_shop_questions' : 'vs_shop_reviews';
        $p = $kind === 'question' ? 'q' : 'rv';
        $cur = (int)self::state('cur:' . $p, '0');
        $cols = $kind === 'question' ? "r.id, r.user_id, r.author, r.body, '' AS pros, '' AS cons, 0 AS rating, NULL AS order_id, r.created_at" : 'r.id, r.user_id, r.author, r.body, r.pros, r.cons, r.rating, r.order_id, r.created_at';
        $rows = Db::rows("SELECT $cols, r.product_id, p.name AS product, p.company_id FROM $t r LEFT JOIN vs_biz_products p ON p.id = r.product_id WHERE r.id > ? ORDER BY r.id LIMIT " . max(1, min(5000, $limit)), [$cur]);
        if (!$rows) return 0;
        $msgs = [];
        foreach ($rows as $r) {
            if ($kind === 'question') {
                $text = 'Вопрос о товаре «' . $r['product'] . '» (№ ' . $r['product_id'] . '), автор «' . $r['author'] . "»:\n" . $r['body'];
            } else {
                $text = 'Отзыв о товаре «' . $r['product'] . '» (№ ' . $r['product_id'] . '), оценка ' . (int)$r['rating'] . ' из 5, автор «' . $r['author'] . '»'
                    . (trim((string)$r['pros']) !== '' ? "\nДостоинства: " . $r['pros'] : '') . (trim((string)$r['cons']) !== '' ? "\nНедостатки: " . $r['cons'] : '') . "\nКомментарий: " . $r['body'];
            }
            $msgs[] = ['channel' => $kind, 'thread_key' => $kind . ':' . (int)$r['id'], 'from_kind' => 'buyer', 'from_id' => $r['user_id'], 'to_kind' => 'seller', 'to_id' => $r['company_id'],
                'user_id' => $r['user_id'], 'company_id' => $r['company_id'], 'order_id' => $r['order_id'], 'text' => $text, 'ts' => $r['created_at'], 'src' => $p . ':' . (int)$r['id']];
        }
        $n = self::batch($msgs);
        self::setState('cur:' . $p, (string)end($rows)['id']);
        return $n;
    }

    /** Ответы продавца и площадки (их правят в строке отзыва/вопроса — новая версия ответа = новое сообщение). Курсор по времени ответа. */
    public static function syncAnswers(): int
    {
        $n = 0;
        foreach (['review' => 'vs_shop_reviews', 'question' => 'vs_shop_questions'] as $kind => $t) {
            foreach (['seller' => ['answer', 'answered_at'], 'admin' => ['platform_answer', 'platform_answered_at']] as $who => [$col, $at]) {
                $key = 'cur:ans:' . $kind . ':' . $who;
                $cur = self::state($key, '2000-01-01 00:00:00');
                try {
                    $rows = Db::rows("SELECT r.id, r.user_id, r.$col AS ans, r.$at AS at, p.company_id FROM $t r LEFT JOIN vs_biz_products p ON p.id = r.product_id WHERE r.$col IS NOT NULL AND r.$col <> '' AND r.$at >= ? ORDER BY r.$at, r.id LIMIT 3000", [$cur]);
                } catch (\PDOException) { continue; } // колонки площадки может не быть (до shop-015)
                if (!$rows) continue;
                $msgs = [];
                foreach ($rows as $r) {
                    $msgs[] = ['channel' => 'answer', 'thread_key' => $kind . ':' . (int)$r['id'], 'from_kind' => $who, 'from_id' => $who === 'seller' ? $r['company_id'] : null, 'to_kind' => 'buyer', 'to_id' => $r['user_id'],
                        'user_id' => $r['user_id'], 'company_id' => $r['company_id'], 'text' => ($who === 'seller' ? 'Ответ продавца: ' : 'Ответ площадки ВикСейл / VikSale: ') . $r['ans'], 'ts' => $r['at'],
                        'src' => ($kind === 'question' ? 'q' : 'rv') . ($who === 'seller' ? 'a:' : 'p:') . (int)$r['id'] . ':' . substr(hash('sha256', (string)$r['ans']), 0, 12)];
                }
                $n += self::batch($msgs);
                self::setState($key, (string)end($rows)['at']);
            }
        }
        return $n;
    }

    /** Для прямых вызовов из чужого кода (ReviewsArchive::log, ответы продавца): догнать сразу, без исключений наружу. */
    public static function syncNow(string $what = 'reviews_log'): void
    {
        try {
            if (!Flags::on('shop.archive.enabled')) return;
            if ($what !== 'answers') { self::importReviews('review'); self::importReviews('question'); self::syncReviewsLog(); }
            self::syncAnswers();
        } catch (\Throwable $e) {
            error_log('[shop-archive] syncNow ' . $what . ': ' . $e->getMessage());
        }
    }

    /** Журнал переписки агента отзывов (vs_shop_reviews_log, Э18) — по курсору id. Вызывается и из ReviewsArchive::log сразу. */
    public static function syncReviewsLog(int $limit = 2000): int
    {
        try {
            $cur = (int)self::state('cur:rl', '0');
            $rows = Db::rows('SELECT id, thread_key, kind, actor, text, file, file_name, created_at FROM vs_shop_reviews_log WHERE id > ? ORDER BY id LIMIT ' . max(1, min(5000, $limit)), [$cur]);
        } catch (\PDOException) {
            return 0; // таблицы ещё нет
        }
        if (!$rows) return 0;
        $names = ['message' => 'Сообщение покупателя', 'answer_seller' => 'Ответ продавца', 'answer_platform' => 'Ответ площадки', 'hide' => 'Скрыто с витрины', 'show' => 'Опубликовано', 'note' => 'Служебная заметка', 'attach' => 'Вложен файл', 'remind' => 'Напоминание продавцу'];
        $msgs = [];
        foreach ($rows as $r) {
            if (!preg_match('~^(review|question):\d+$~', (string)$r['thread_key'])) continue;
            if (in_array($r['kind'], ['message', 'answer_seller', 'answer_platform'], true)) continue; // сам текст и ответы берутся из строк отзыва/вопроса (без дублей)
            $ch = match ((string)$r['kind']) { 'message' => str_starts_with($r['thread_key'], 'question') ? 'question' : 'review', 'answer_seller', 'answer_platform' => 'answer', 'hide', 'show' => 'moderation', 'remind' => 'system', default => 'admin_note' };
            $text = ($names[$r['kind']] ?? $r['kind']) . ' — ' . $r['actor'] . ((string)$r['text'] !== '' ? ":\n" . $r['text'] : '');
            $att = [];
            if ((string)$r['file'] !== '' && preg_match('~^[a-f0-9]{32}\.[a-z0-9]{2,4}$~', (string)$r['file'])) {
                $aid = self::registerFile('archive/' . $r['file'], (string)$r['file_name'], null);
                if ($aid) { $att[] = $aid; $a = Db::row('SELECT sha256, size FROM vs_shop_attachments WHERE id = ?', [$aid]); $text .= "\nФайл: «" . $r['file_name'] . '», ' . (int)($a['size'] ?? 0) . ' байт, SHA-256 ' . ($a['sha256'] ?? ''); }
            }
            $msgs[] = ['channel' => $ch, 'thread_key' => $r['thread_key'], 'from_kind' => in_array($r['kind'], ['message'], true) ? 'buyer' : 'admin', 'text' => $text, 'ts' => $r['created_at'], 'src' => 'rl:' . (int)$r['id'], 'attachments' => $att];
        }
        $n = self::batch($msgs);
        // вложениям — ссылка на сообщение
        foreach ($msgs as $m) {
            if (!$m['attachments']) continue;
            $mid = Db::val('SELECT id FROM vs_shop_messages WHERE src = ?', [$m['src']]);
            if ($mid) Db::exec('UPDATE vs_shop_attachments SET message_id = ? WHERE id IN (' . Db::in($m['attachments']) . ') AND message_id IS NULL', array_merge([(int)$mid], $m['attachments']));
        }
        self::setState('cur:rl', (string)end($rows)['id']);
        return $n;
    }

    /** События заказов (Checkout::event, Account, Admin) — догонка по курсору, Checkout не трогаем. */
    public static function importOrderEvents(int $limit = 3000): int
    {
        $cur = (int)self::state('cur:oe', '0');
        $rows = Db::rows('SELECT e.id, e.order_id, e.actor, e.actor_id, e.event, e.note, e.created_at, o.number, o.user_id, o.company_id FROM vs_shop_order_events e LEFT JOIN vs_shop_orders o ON o.id = e.order_id WHERE e.id > ? ORDER BY e.id LIMIT ' . max(1, min(5000, $limit)), [$cur]);
        if (!$rows) return 0;
        $ev = ['created' => 'заказ оформлен', 'paid' => 'оплачен', 'confirmed' => 'подтверждён продавцом', 'assembling' => 'собирается', 'shipped' => 'передан в доставку', 'delivered' => 'доставлен', 'received' => 'получен', 'cancelled' => 'отменён', 'refunded' => 'деньги возвращены', 'returned' => 'возврат', 'admin_note' => 'комментарий администрации', 'refund_test' => 'тестовый возврат'];
        $msgs = [];
        foreach ($rows as $r) {
            $from = in_array($r['actor'], ['buyer', 'seller', 'admin', 'system'], true) ? $r['actor'] : 'system';
            $msgs[] = ['channel' => $r['event'] === 'admin_note' ? 'admin_note' : 'order_chat', 'thread_key' => 'order:' . (int)$r['order_id'], 'from_kind' => $from,
                'from_id' => $from === 'seller' ? $r['company_id'] : $r['actor_id'], 'user_id' => $r['user_id'], 'company_id' => $r['company_id'], 'order_id' => $r['order_id'],
                'text' => 'Заказ ' . ($r['number'] ?? ('№ ' . $r['order_id'])) . ': ' . ($ev[$r['event']] ?? $r['event']) . ((string)$r['note'] !== '' ? ' — ' . $r['note'] : ''), 'ts' => $r['created_at'], 'src' => 'oe:' . (int)$r['id']];
        }
        $n = self::batch($msgs);
        self::setState('cur:oe', (string)end($rows)['id']);
        return $n;
    }

    /** Решения модерации (боты и модератор). */
    public static function importModLog(int $limit = 3000): int
    {
        $cur = (int)self::state('cur:ml', '0');
        try {
            $rows = Db::rows('SELECT id, ts, kind, entity_id, bot, verdict, reason, flags, user_id FROM vs_shop_mod_log WHERE id > ? ORDER BY id LIMIT ' . max(1, min(5000, $limit)), [$cur]);
        } catch (\PDOException) { return 0; }
        if (!$rows) return 0;
        $msgs = [];
        foreach ($rows as $r) {
            $thread = match ($r['kind']) { 'review' => 'review:', 'question', 'answer' => 'question:', default => 'product:' } . (int)$r['entity_id'];
            $msgs[] = ['channel' => 'moderation', 'thread_key' => $thread, 'from_kind' => $r['bot'] === 'admin' ? 'admin' : 'bot', 'from_id' => $r['bot'] === 'admin' ? $r['user_id'] : null,
                'text' => 'Модерация (' . Moderation::botName((string)$r['bot']) . '): ' . $r['verdict'] . ((string)$r['reason'] !== '' ? ' — ' . $r['reason'] : '') . ((string)$r['flags'] !== '' ? ' [' . $r['flags'] . ']' : ''),
                'ts' => $r['ts'], 'src' => 'ml:' . (int)$r['id']];
        }
        $n = self::batch($msgs);
        self::setState('cur:ml', (string)end($rows)['id']);
        return $n;
    }

    /** Журнал действий администраторов магазина. */
    public static function importAdminLog(int $limit = 3000): int
    {
        $cur = (int)self::state('cur:al', '0');
        $rows = Db::rows('SELECT id, user_id, action, entity, entity_id, note, created_at FROM vs_shop_admin_log WHERE id > ? ORDER BY id LIMIT ' . max(1, min(5000, $limit)), [$cur]);
        if (!$rows) return 0;
        $msgs = [];
        foreach ($rows as $r) {
            $eid = preg_replace('~[^a-z0-9_.-]~i', '', (string)$r['entity_id']) ?? '';
            $ent = preg_replace('~[^a-z0-9_]~', '', strtolower((string)$r['entity'])) ?? '';
            $thread = match (true) {
                in_array($ent, ['order', 'review', 'question', 'product'], true) && ctype_digit($eid) => $ent . ':' . $eid,
                $ent !== '' && $eid !== '' => mb_substr('admin:' . $ent . ':' . strtolower($eid), 0, 60),
                default => 'admin:' . ($ent !== '' ? $ent : 'shop'),
            };
            if (!preg_match(self::THREAD_RE, $thread)) $thread = 'admin:shop';
            $msgs[] = ['channel' => 'system', 'thread_key' => $thread, 'from_kind' => 'admin', 'from_id' => $r['user_id'], 'order_id' => $ent === 'order' && ctype_digit($eid) ? (int)$eid : null,
                'text' => 'Действие администрации: ' . Admin::actionName((string)$r['action']) . ' (' . $r['action'] . ')' . ((string)$r['note'] !== '' ? ' — ' . $r['note'] : ''), 'ts' => $r['created_at'], 'src' => 'al:' . (int)$r['id']];
        }
        $n = self::batch($msgs);
        self::setState('cur:al', (string)end($rows)['id']);
        return $n;
    }

    // ======================================================================
    // ЦЕЛОСТНОСТЬ
    // ======================================================================

    /** Проверить всю цепочку. ['ok', 'n' (проверено), 'unprotected', 'broken' => [[id, why]], 'ms']. Итог пишется в состояние. */
    public static function verify(bool $save = true): array
    {
        $t0 = hrtime(true);
        $prev = ''; $n = 0; $un = 0; $broken = []; $last = 0;
        do {
            $rows = Db::rows('SELECT id, ts, channel, thread_key, from_kind, from_id, text, text_sha, hash, purged_at FROM vs_shop_messages WHERE id > ? ORDER BY id LIMIT 5000', [$last]);
            foreach ($rows as $r) {
                $last = (int)$r['id'];
                $n++;
                if ($r['purged_at'] === null && !hash_equals((string)$r['text_sha'], hash('sha256', (string)$r['text']))) $broken[] = [$last, 'текст не совпадает с отпечатком'];
                if ((string)$r['hash'] === '') { $un++; continue; }
                $exp = self::chainHash($prev, (string)$r['ts'], (string)$r['channel'], (string)$r['thread_key'], (string)$r['from_kind'], $r['from_id'] === null ? null : (int)$r['from_id'], (string)$r['text_sha']);
                if (!hash_equals($exp, (string)$r['hash'])) $broken[] = [$last, 'хеш записи не сходится с предыдущей (запись изменена или удалена строка перед ней)'];
                $prev = (string)$r['hash'];
            }
        } while (count($rows) === 5000);
        $res = ['ok' => !$broken, 'n' => $n, 'unprotected' => $un, 'broken' => array_slice($broken, 0, 50), 'broken_total' => count($broken), 'ms' => (int)((hrtime(true) - $t0) / 1e6), 'at' => date('Y-m-d H:i:s')];
        if ($save) self::setState('chain', json_encode($res, JSON_UNESCAPED_UNICODE));
        return $res;
    }

    public static function lastVerify(): ?array
    {
        $v = self::state('chain');
        $r = $v ? json_decode($v, true) : null;
        return is_array($r) ? $r : null;
    }

    // ======================================================================
    // СРОКИ ХРАНЕНИЯ
    // ======================================================================

    public static function retentionRows(): array
    {
        $rows = [];
        foreach (Db::rows('SELECT * FROM vs_shop_retention') as $r) $rows[$r['channel']] = $r;
        $out = [];
        foreach (self::CHANNELS as $ch => $name) $out[$ch] = ($rows[$ch] ?? ['channel' => $ch, 'keep_days' => 1825, 'law_ref' => '', 'note' => '']) + ['name' => $name];
        return $out;
    }

    /** Пометить истёкшие (expired_at); при флаге purge — затереть текст и файлы истёкших. legal_hold — никогда. */
    public static function retention(): array
    {
        $marked = 0; $purged = 0; $files = 0;
        foreach (self::retentionRows() as $ch => $r) {
            $days = max(30, (int)$r['keep_days']);
            $marked += Db::exec("UPDATE vs_shop_messages SET expired_at = NOW() WHERE channel = ? AND ts < NOW() - INTERVAL $days DAY AND expired_at IS NULL AND legal_hold = 0", [$ch]);
        }
        if (Flags::on('shop.archive.purge')) {
            $ids = array_map('intval', array_column(Db::rows('SELECT id FROM vs_shop_messages WHERE expired_at IS NOT NULL AND purged_at IS NULL AND legal_hold = 0 LIMIT 5000'), 'id'));
            if ($ids) {
                foreach (Db::rows('SELECT id, file_path FROM vs_shop_attachments WHERE message_id IN (' . Db::in($ids) . ') AND purged_at IS NULL', $ids) as $a) {
                    $p = self::filePath((string)$a['file_path']);
                    if ($p !== null && @unlink($p)) $files++;
                    Db::exec('UPDATE vs_shop_attachments SET purged_at = NOW() WHERE id = ?', [(int)$a['id']]);
                }
                $purged = Db::exec("UPDATE vs_shop_messages SET text = '', attachments = NULL, purged_at = NOW() WHERE id IN (" . Db::in($ids) . ') AND legal_hold = 0', $ids);
                self::audit(null, 'retention.purge', 'messages', (string)count($ids), "Уничтожены по сроку хранения: сообщений $purged, файлов $files (id " . min($ids) . '–' . max($ids) . '). Отпечатки и хеши сохранены — цепочка не рвётся.');
            }
        }
        if ($marked) self::audit(null, 'retention.mark', 'messages', (string)$marked, 'Помечено истёкшими по срокам хранения: ' . $marked);
        return ['marked' => $marked, 'purged' => $purged, 'files' => $files, 'hold' => (int)Db::val('SELECT COUNT(*) FROM vs_shop_messages WHERE legal_hold = 1')];
    }

    // ======================================================================
    // ЖУРНАЛ АРХИВА (кто что смотрел, печатал, выгружал — 152-ФЗ)
    // ======================================================================

    public static function audit(?array $user, string $action, string $entity = '', string $entityId = '', string $note = ''): void
    {
        try {
            Db::exec('INSERT INTO vs_shop_archive_log (user_id, action, entity, entity_id, note, ip_hash) VALUES (?,?,?,?,?,?)', [$user['id'] ?? null, mb_substr($action, 0, 40), mb_substr($entity, 0, 40), mb_substr($entityId, 0, 80), mb_substr($note, 0, 1000), self::ipHash()]);
        } catch (\Throwable $e) {
            error_log('[shop-archive] audit: ' . $e->getMessage());
        }
    }

    // ======================================================================
    // ЧТЕНИЕ
    // ======================================================================

    public static function validThread(string $t): bool
    {
        return (bool)preg_match(self::THREAD_RE, $t);
    }

    /** Сообщения нити по порядку. */
    public static function thread(string $thread, int $limit = 5000): array
    {
        if (!self::validThread($thread)) return [];
        return self::decorate(Db::rows('SELECT * FROM vs_shop_messages WHERE thread_key = ? ORDER BY ts, id LIMIT ' . max(1, min(20000, $limit)), [$thread]));
    }

    /** Фильтр поиска из запроса: q, who (телефон/почта), order, company, from, to, channel. */
    public static function filters(array $g): array
    {
        $d = fn($k) => preg_match('~^\d{4}-\d{2}-\d{2}$~', (string)($g[$k] ?? '')) ? (string)$g[$k] : '';
        return [
            'q' => mb_substr(trim((string)($g['q'] ?? '')), 0, 100),
            'who' => mb_substr(trim((string)($g['who'] ?? '')), 0, 190),
            'order' => mb_substr(preg_replace('~[^0-9A-Za-zА-Яа-я-]~u', '', (string)($g['order'] ?? '')) ?? '', 0, 20),
            'company' => max(0, (int)($g['company'] ?? 0)),
            'from' => $d('from'), 'to' => $d('to'),
            'channel' => isset(self::CHANNELS[$g['channel'] ?? '']) ? (string)$g['channel'] : '',
        ];
    }

    /** Поиск: ['items', 'threads', 'user' (найденный пользователь), 'note']. */
    public static function search(array $f, int $limit = 300): array
    {
        $w = ['1=1']; $p = []; $note = ''; $user = null;
        if ($f['q'] !== '') { $w[] = 'm.text LIKE ?'; $p[] = '%' . addcslashes($f['q'], '%_\\') . '%'; }
        if ($f['who'] !== '') {
            $id = Auth::normalizeIdent($f['who']);
            $user = $id === null ? null : (($fid = UserStore::idByIdent($id['id'])) === null ? null : UserStore::byId($fid)); // отчёт 08
            if ($user === null) { $note = 'Пользователь с таким телефоном или почтой не найден.'; $w[] = '0=1'; }
            else { $w[] = '(m.user_id = ? OR (m.from_kind = \'buyer\' AND m.from_id = ?) OR (m.to_kind = \'buyer\' AND m.to_id = ?))'; array_push($p, (int)$user['id'], (int)$user['id'], (int)$user['id']); }
        }
        if ($f['order'] !== '') {
            $oid = Db::val('SELECT id FROM vs_shop_orders WHERE number = ? OR id = ? LIMIT 1', [$f['order'], ctype_digit($f['order']) ? (int)$f['order'] : 0]);
            if (!$oid) { $note = trim($note . ' Заказ не найден.'); $w[] = '0=1'; } else { $w[] = 'm.order_id = ?'; $p[] = (int)$oid; }
        }
        if ($f['company'] > 0) { $w[] = 'm.company_id = ?'; $p[] = $f['company']; }
        if ($f['from'] !== '') { $w[] = 'm.ts >= ?'; $p[] = $f['from'] . ' 00:00:00'; }
        if ($f['to'] !== '') { $w[] = 'm.ts <= ?'; $p[] = $f['to'] . ' 23:59:59'; }
        if ($f['channel'] !== '') { $w[] = 'm.channel = ?'; $p[] = $f['channel']; }
        $where = implode(' AND ', $w);
        $items = self::decorate(Db::rows("SELECT m.* FROM vs_shop_messages m WHERE $where ORDER BY m.ts, m.id LIMIT " . max(1, min(2000, $limit)), $p));
        $threads = Db::rows("SELECT m.thread_key, COUNT(*) AS n, MIN(m.ts) AS first_ts, MAX(m.ts) AS last_ts FROM vs_shop_messages m WHERE $where GROUP BY m.thread_key ORDER BY last_ts DESC LIMIT 100", $p);
        $total = (int)Db::val("SELECT COUNT(*) FROM vs_shop_messages m WHERE $where", $p);
        return ['items' => $items, 'threads' => $threads, 'user' => $user, 'note' => $note, 'total' => $total];
    }

    /** Копия переписки пользователя (152-ФЗ, право на копию своих данных): без внутренних заметок и служебных записей администрации. */
    public static function threadForUser(int $userId): array
    {
        if ($userId <= 0) return [];
        return self::decorate(Db::rows("SELECT * FROM vs_shop_messages WHERE (user_id = ? OR (from_kind = 'buyer' AND from_id = ?) OR (to_kind = 'buyer' AND to_id = ?)) AND channel IN ('review','question','answer','order_chat','support','complaint','sms','mail') AND deleted_at IS NULL ORDER BY ts, id LIMIT 20000", [$userId, $userId, $userId]));
    }

    /** Отдать пользователю ZIP с его перепиской (для кабинета: «Скачать мою переписку»). Пишет в журнал архива. */
    public static function sendUserCopy(array $user): void
    {
        $msgs = self::threadForUser((int)$user['id']);
        $tmp = self::tmpFile();
        $res = self::buildZip($tmp, $msgs, ['title' => 'Копия вашей переписки на ВикСейл / VikSale', 'scope' => 'Пользователь № ' . (int)$user['id'] . ' — по запросу субъекта персональных данных (ст. 14 152-ФЗ)', 'by' => 'автоматически по запросу пользователя', 'internal' => false]);
        self::audit($user, 'user.copy', 'user', (string)$user['id'], 'Пользователь скачал копию своей переписки: сообщений ' . count($msgs) . ', SHA-256 архива ' . $res['sha']);
        self::streamFile($tmp, 'viksale-perepiska-' . date('Y-m-d') . '.zip', 'application/zip', true);
    }

    /** Подписи отправителей и вложения — к строкам сообщений. */
    public static function decorate(array $rows): array
    {
        if (!$rows) return [];
        $uids = []; $cids = []; $mids = [];
        foreach ($rows as $r) {
            $mids[] = (int)$r['id'];
            foreach (['from', 'to'] as $s) {
                $k = $r[$s . '_kind'] ?? null; $id = (int)($r[$s . '_id'] ?? 0);
                if ($id <= 0) continue;
                if ($k === 'seller') $cids[$id] = 1; elseif ($k === 'buyer' || $k === 'admin') $uids[$id] = 1;
            }
        }
        $users = $uids ? array_column(Db::rows('SELECT id, name, phone, email FROM ' . UserStore::t() . ' WHERE id IN (' . Db::in(array_keys($uids)) . ')', array_keys($uids)), null, 'id') : [];
        $cos = $cids ? array_column(Db::rows('SELECT id, name FROM vs_biz_companies WHERE id IN (' . Db::in(array_keys($cids)) . ')', array_keys($cids)), null, 'id') : [];
        $att = [];
        foreach (Db::rows('SELECT * FROM vs_shop_attachments WHERE message_id IN (' . Db::in($mids) . ')', $mids) as $a) $att[(int)$a['message_id']][] = $a;
        $name = function (?string $k, $id) use ($users, $cos): string {
            $id = (int)$id;
            return match ($k) {
                'seller' => 'Продавец: ' . ($cos[$id]['name'] ?? ($id ? '№ ' . $id : '—')),
                'buyer' => 'Покупатель: ' . ($id && isset($users[$id]) ? Admin::who($users[$id]) : ($id ? '№ ' . $id : 'гость')),
                'admin' => 'Администрация' . ($id && isset($users[$id]) ? ': ' . Admin::who($users[$id]) : ''),
                'bot' => 'Бот', 'system' => 'Система', default => '—',
            };
        };
        foreach ($rows as &$r) {
            $r['from_name'] = $name($r['from_kind'], $r['from_id']);
            $r['to_name'] = $r['to_kind'] ? $name($r['to_kind'], $r['to_id']) : '';
            $r['files'] = $att[(int)$r['id']] ?? [];
        }
        unset($r);
        return $rows;
    }

    public static function overview(): array
    {
        $by = array_column(Db::rows('SELECT channel, COUNT(*) AS n FROM vs_shop_messages GROUP BY channel'), 'n', 'channel');
        return [
            'by' => $by, 'total' => array_sum(array_map('intval', $by)),
            'bytes' => (int)Db::val('SELECT COALESCE(SUM(LENGTH(text)),0) FROM vs_shop_messages') + (int)Db::val('SELECT COALESCE(SUM(size),0) FROM vs_shop_attachments WHERE purged_at IS NULL'),
            'files' => (int)Db::val('SELECT COUNT(*) FROM vs_shop_attachments WHERE purged_at IS NULL'),
            'hold' => (int)Db::val('SELECT COUNT(*) FROM vs_shop_messages WHERE legal_hold = 1'),
            'expired' => (int)Db::val('SELECT COUNT(*) FROM vs_shop_messages WHERE expired_at IS NOT NULL'),
            'last' => self::decorate(Db::rows('SELECT * FROM vs_shop_messages ORDER BY id DESC LIMIT 12')),
            'chain' => self::lastVerify(),
            'cases_open' => (int)Db::val("SELECT COUNT(*) FROM vs_shop_legal_cases WHERE status IN ('new','collecting','ready')"),
            'cases_due' => (int)Db::val("SELECT COUNT(*) FROM vs_shop_legal_cases WHERE status IN ('new','collecting','ready') AND deadline <= CURDATE() + INTERVAL 2 DAY"),
            'sync_at' => self::state('sync_at'),
        ];
    }

    // ======================================================================
    // ДЕЙСТВИЯ АДМИНИСТРАТОРА В НИТИ
    // ======================================================================

    public static function addNote(string $thread, string $text, array $user): int
    {
        if (!self::validThread($thread)) throw new \RuntimeException('Нить не найдена.');
        $text = trim($text);
        if (mb_strlen($text) < 3) throw new \RuntimeException('Заметка слишком короткая.');
        $ctx = self::threadContext($thread);
        $id = self::log(['channel' => 'admin_note', 'thread_key' => $thread, 'from_kind' => 'admin', 'from_id' => $user['id'] ?? null, 'text' => 'Заметка администрации: ' . mb_substr($text, 0, 5000)] + $ctx);
        if (!$id) throw new \RuntimeException('Архив выключен флагом или не ответил — заметка не записана.');
        self::audit($user, 'thread.note', 'thread', $thread, 'Заметка в нить, сообщение № ' . $id);
        return $id;
    }

    /** user_id/company_id/order_id нити — по первому сообщению. */
    private static function threadContext(string $thread): array
    {
        $r = Db::row('SELECT user_id, company_id, order_id FROM vs_shop_messages WHERE thread_key = ? AND (user_id IS NOT NULL OR company_id IS NOT NULL OR order_id IS NOT NULL) ORDER BY id LIMIT 1', [$thread]);
        return $r ? array_filter($r, fn($v) => $v !== null) : [];
    }

    public static function dir(): string
    {
        $d = Media::root() . '/archive';
        if (!is_dir($d)) @mkdir($d, 0755, true);
        if (!is_file($d . '/.htaccess')) @file_put_contents($d . '/.htaccess', "Require all denied\n");
        return $d;
    }

    /** Абсолютный путь вложения по относительному 'archive/<hex>.<ext>' — только безопасные имена нашей папки. */
    public static function filePath(string $rel): ?string
    {
        if (!preg_match('~^archive/[a-f0-9]{32}\.(pdf|jpg|png|webp|txt|eml|zip)$~', $rel)) return null; // Э34: + webp (фото в обращениях в поддержку)
        $p = Media::root() . '/' . $rel;
        return is_file($p) ? $p : null;
    }

    /** Учесть уже лежащий в папке файл (из vs_shop_reviews_log). Повторно не дублирует. */
    private static function registerFile(string $rel, string $orig, ?int $uid): ?int
    {
        $have = Db::val('SELECT id FROM vs_shop_attachments WHERE file_path = ? LIMIT 1', [$rel]);
        if ($have) return (int)$have;
        $p = self::filePath($rel);
        if ($p === null) return null;
        $mime = (string)(new \finfo(FILEINFO_MIME_TYPE))->file($p);
        Db::exec('INSERT INTO vs_shop_attachments (file_path, orig_name, mime, size, sha256, uploaded_by) VALUES (?,?,?,?,?,?)', [$rel, mb_substr(self::safeName($orig), 0, 160), mb_substr($mime, 0, 80), (int)filesize($p), hash_file('sha256', $p), $uid]);
        return (int)Db::pdo()->lastInsertId();
    }

    /** Вложить файл в нить: finfo, ≤10 МБ, случайное имя. Создаёт сообщение-заметку со SHA-256 файла (попадает в цепочку). */
    public static function attach(string $thread, array $f, array $user, string $comment = '', ?int $caseId = null): int
    {
        if (!self::validThread($thread)) throw new \RuntimeException('Нить не найдена.');
        if (($f['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_OK || !is_uploaded_file((string)($f['tmp_name'] ?? ''))) throw new \RuntimeException('Файл не выбран или не загрузился.');
        $size = (int)($f['size'] ?? 0);
        if ($size <= 0 || $size > self::FILE_MAX) throw new \RuntimeException('Файл пустой или больше 10 МБ.');
        $mime = (string)(new \finfo(FILEINFO_MIME_TYPE))->file((string)$f['tmp_name']);
        if (!isset(self::TYPES[$mime])) throw new \RuntimeException('Можно вложить только PDF, JPG, PNG, TXT, EML или ZIP.');
        $ext = self::TYPES[$mime];
        $orig = self::safeName((string)($f['name'] ?? 'файл'));
        if ($ext === 'txt' && preg_match('~\.eml$~i', $orig)) $ext = 'eml';
        $name = bin2hex(random_bytes(16)) . '.' . $ext;
        $abs = self::dir() . '/' . $name;
        if (!move_uploaded_file((string)$f['tmp_name'], $abs)) throw new \RuntimeException('Не удалось сохранить файл.');
        @chmod($abs, 0644);
        $sha = hash_file('sha256', $abs);
        Db::exec('INSERT INTO vs_shop_attachments (case_id, file_path, orig_name, mime, size, sha256, uploaded_by) VALUES (?,?,?,?,?,?,?)', [$caseId, 'archive/' . $name, mb_substr($orig, 0, 160), $mime, $size, $sha, $user['id'] ?? null]);
        $aid = (int)Db::pdo()->lastInsertId();
        $mid = self::log(['channel' => 'admin_note', 'thread_key' => $thread, 'from_kind' => 'admin', 'from_id' => $user['id'] ?? null, 'attachments' => [$aid],
            'text' => 'Вложен файл «' . $orig . '», ' . $size . ' байт, SHA-256 ' . $sha . (trim($comment) !== '' ? "\nКомментарий: " . mb_substr(trim($comment), 0, 500) : '')] + self::threadContext($thread));
        if ($mid) Db::exec('UPDATE vs_shop_attachments SET message_id = ? WHERE id = ?', [$mid, $aid]);
        self::audit($user, 'thread.attach', 'thread', $thread, 'Файл «' . $orig . '» (' . $size . ' байт, SHA-256 ' . $sha . ')');
        return $aid;
    }

    public static function safeName(string $n): string
    {
        $n = str_replace(['\\', '/'], '_', $n);
        $n = preg_replace('~[^\p{L}\p{N} ._()\-]~u', '', $n) ?? '';
        $n = preg_replace('~\.{2,}~', '.', $n) ?? $n;
        $n = trim($n, " .");
        return $n === '' ? 'файл' : mb_substr($n, 0, 120);
    }

    public static function setHold(string $thread, bool $on, string $reason, array $user): int
    {
        if (!self::validThread($thread)) throw new \RuntimeException('Нить не найдена.');
        $reason = mb_substr(trim($reason), 0, 255);
        if (!$on && mb_strlen($reason) < 5) throw new \RuntimeException('Чтобы снять запрет на уничтожение, укажите причину (от 5 знаков).');
        $n = Db::exec('UPDATE vs_shop_messages SET legal_hold = ? WHERE thread_key = ?', [(int)$on, $thread]);
        if ($on) Db::exec('UPDATE vs_shop_messages SET expired_at = NULL WHERE thread_key = ? AND purged_at IS NULL', [$thread]);
        self::audit($user, $on ? 'hold.on' : 'hold.off', 'thread', $thread, ($on ? 'Запрет на уничтожение включён' : 'Запрет снят') . ' для ' . $n . ' сообщений' . ($reason !== '' ? '. Причина: ' . $reason : ''));
        return $n;
    }

    /** «Удаление» сообщения = пометка (текст остаётся, видно в печати с отметкой). */
    public static function markDeleted(int $id, string $reason, array $user): void
    {
        $reason = mb_substr(trim($reason), 0, 255);
        if (mb_strlen($reason) < 5) throw new \RuntimeException('Укажите причину пометки (от 5 знаков).');
        $m = Db::row('SELECT id, thread_key, legal_hold, deleted_at FROM vs_shop_messages WHERE id = ?', [$id]);
        if ($m === null) throw new \RuntimeException('Сообщение не найдено.');
        if ((int)$m['legal_hold'] === 1) throw new \RuntimeException('На нити запрет на уничтожение — пометить удалённым нельзя.');
        if ($m['deleted_at'] !== null) throw new \RuntimeException('Сообщение уже помечено.');
        Db::exec('UPDATE vs_shop_messages SET deleted_at = NOW(), deleted_by = ?, deleted_reason = ? WHERE id = ?', [$user['id'] ?? null, $reason, $id]);
        self::audit($user, 'msg.delete_mark', 'message', (string)$id, 'Пометка «удалено»: ' . $reason);
    }

    // ======================================================================
    // ПЕЧАТЬ И ВЫГРУЗКА
    // ======================================================================

    /** Печатная HTML-версия (самодостаточная страница, @media print, «Лист N из M»). $meta: title, scope, by, internal, case. */
    public static function printHtml(array $msgs, array $meta, bool $forScreen = false): string
    {
        $e = fn($s) => View::e($s);
        $s = View::$cfg['site'] ?? [];
        $period = $msgs ? View::dateTimeRu((string)$msgs[0]['ts']) . ' — ' . View::dateTimeRu((string)end($msgs)['ts']) : '—';
        $who = [];
        foreach ($msgs as $m) $who[$m['from_name']] = 1;
        $chain = self::lastVerify();
        $h = '<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>' . $e($meta['title'] ?? 'Выписка из архива переписки') . ' — ВикСейл / VikSale</title>';
        $h .= $forScreen ? '<link rel="stylesheet" href="/shop/assets/archive_print.css">' : '<style>' . self::printCss() . '</style>';
        $h .= '</head><body>';
        if ($forScreen) $h .= '<div class="noprint bar"><button type="button" id="ap-print">Печать</button> <a href="' . $e($meta['back'] ?? '/shop/admin/archive/') . '">← Назад</a> <span>Ctrl+P — печать или «Сохранить как PDF». Номера листов ставятся при печати.</span></div><script src="/shop/assets/archive.js"></script>';
        $h .= '<header class="doc"><div class="org"><b>' . $e($s['name'] ?? 'ВикСейл / VikSale') . '</b> · ' . $e($s['shop'] ?? 'Интернет-магазин') . '<br>' . $e($s['owner'] ?? '') . ', ИНН ' . $e($s['inn'] ?? '') . ', ОГРНИП ' . $e($s['ogrnip'] ?? '') . '<br>Адрес: ' . $e($s['addr'] ?? '') . ' · ' . $e($s['phone'] ?? '') . ' · ' . $e($s['mail_info'] ?? '') . '</div>'
            . '<h1>' . $e($meta['title'] ?? 'Выписка из архива переписки') . '</h1>'
            . '<table class="meta"><tr><th>Объём выписки</th><td>' . $e($meta['scope'] ?? '') . '</td></tr><tr><th>Период сообщений</th><td>' . $e($period) . ' (время московское)</td></tr>'
            . '<tr><th>Сообщений</th><td>' . count($msgs) . '</td></tr><tr><th>Участники</th><td>' . $e(implode('; ', array_keys($who)) ?: '—') . '</td></tr>'
            . '<tr><th>Сформировано</th><td>' . $e(date('d.m.Y H:i')) . ' МСК, ' . $e($meta['by'] ?? '') . '</td></tr>'
            . '<tr><th>Целостность</th><td>' . ($chain ? ($chain['ok'] ? 'Цепочка хешей проверена ' . $e(View::dateTimeRu($chain['at'])) . ': нарушений нет (' . (int)$chain['n'] . ' записей)' : 'ВНИМАНИЕ: при проверке ' . $e(View::dateTimeRu($chain['at'])) . ' найдены нарушения цепочки: ' . (int)$chain['broken_total']) : 'цепочка ещё не проверялась') . '. Хеш каждой записи — SHA-256 от хеша предыдущей записи, времени, канала, нити, отправителя и отпечатка текста.</td></tr></table></header>';
        $h .= '<table class="msgs"><thead><tr><th class="c-n">№</th><th class="c-t">Дата и время (МСК)</th><th class="c-w">Отправитель → получатель</th><th>Сообщение</th></tr></thead><tbody>';
        $files = []; $i = 0;
        foreach ($msgs as $m) {
            $i++;
            $txt = $m['purged_at'] !== null ? '[текст уничтожен по сроку хранения ' . View::dateTimeRu((string)$m['purged_at']) . '; отпечаток сохранён]' : (string)$m['text'];
            $mark = $m['deleted_at'] !== null ? '<div class="del">Помечено «удалено» ' . $e(View::dateTimeRu((string)$m['deleted_at'])) . ': ' . $e($m['deleted_reason']) . '</div>' : '';
            foreach ($m['files'] as $f) $files[] = $f + ['msg_no' => $i];
            $h .= '<tr><td class="c-n">' . $i . '</td><td class="c-t">' . $e(View::dateTimeRu((string)$m['ts'])) . '<div class="ch">' . $e(self::CHANNELS[$m['channel']] ?? $m['channel']) . '</div><div class="th">' . $e($m['thread_key']) . '</div></td>'
                . '<td class="c-w">' . $e($m['from_name']) . ($m['to_name'] !== '' ? '<br>→ ' . $e($m['to_name']) : '') . '</td>'
                . '<td><div class="tx">' . $e($txt) . '</div>' . $mark . '<div class="hs">запись № ' . (int)$m['id'] . ' · хеш ' . $e($m['hash'] !== '' ? $m['hash'] : 'не вёлся') . '</div></td></tr>';
        }
        if (!$msgs) $h .= '<tr><td colspan="4">Сообщений нет.</td></tr>';
        $h .= '</tbody></table>';
        if ($files) {
            $h .= '<h2>Вложения</h2><table class="msgs"><thead><tr><th class="c-n">№</th><th>Файл</th><th>Размер</th><th>SHA-256</th></tr></thead><tbody>';
            foreach ($files as $k => $f) $h .= '<tr><td class="c-n">' . ($k + 1) . '</td><td>' . $e($f['orig_name']) . ' (к сообщению № ' . (int)$f['msg_no'] . ')' . ($f['purged_at'] ? ' — уничтожен по сроку' : '') . '</td><td>' . (int)$f['size'] . ' байт</td><td class="hs">' . $e($f['sha256']) . '</td></tr>';
            $h .= '</tbody></table>';
        }
        $h .= '<div class="sign"><p>Выписка сформирована из журнала сообщений площадки, который ведётся автоматически; записи не редактируются. Достоверность подтверждается цепочкой хешей.</p>'
            . '<p>Ответственный: ____________________ / ' . $e($s['owner'] ?? '') . ' /        «____» ______________ 20___ г.</p><p>Верно. ____________________</p></div></body></html>';
        return $h;
    }

    public static function printCss(): string
    {
        $f = dirname(__DIR__) . '/assets/archive_print.css';
        return is_file($f) ? (string)file_get_contents($f) : '';
    }

    /** CSV: UTF-8 с BOM, разделитель «;» (открывается в Excel). */
    public static function csv(array $msgs): string
    {
        $q = fn($v) => '"' . str_replace('"', '""', (string)$v) . '"';
        $out = "\xEF\xBB\xBF" . implode(';', ['№ записи', 'Дата и время (МСК)', 'Канал', 'Нить', 'Отправитель', 'Получатель', 'Заказ', 'Текст', 'Вложения (SHA-256)', 'Пометка', 'Хеш записи']) . "\r\n";
        foreach ($msgs as $m) {
            $out .= implode(';', array_map($q, [$m['id'], $m['ts'], self::CHANNELS[$m['channel']] ?? $m['channel'], $m['thread_key'], $m['from_name'], $m['to_name'], $m['order_id'] ?? '',
                $m['purged_at'] !== null ? '[уничтожено по сроку]' : $m['text'], implode(', ', array_map(fn($f) => $f['orig_name'] . ' ' . $f['sha256'], $m['files'])),
                $m['deleted_at'] !== null ? 'удалено: ' . $m['deleted_reason'] : '', $m['hash']])) . "\r\n";
        }
        return $out;
    }

    /** Собрать ZIP: CSV, печатная версия, вложения, (письмо), ОПИСЬ.txt с SHA-256 каждого файла и общим хешем. Возвращает ['sha', 'files', 'size']. */
    public static function buildZip(string $dest, array $msgs, array $meta, array $extra = []): array
    {
        $files = [];
        $files['Переписка.csv'] = self::csv($msgs);
        $files['Печатная версия.html'] = self::printHtml($msgs, $meta);
        foreach ($extra as $name => $content) $files[self::zipName((string)$name)] = (string)$content;
        $paths = [];
        foreach ($msgs as $m) {
            foreach ($m['files'] as $f) {
                $p = $f['purged_at'] ? null : self::filePath((string)$f['file_path']);
                if ($p !== null) $paths['Вложения/' . (int)$f['id'] . '_' . self::zipName((string)$f['orig_name'])] = $p;
            }
        }
        $lines = []; $k = 0;
        foreach ($files as $n => $c) $lines[] = sprintf('%d. %s — %d байт — SHA-256 %s', ++$k, $n, strlen($c), hash('sha256', $c));
        foreach ($paths as $n => $p) $lines[] = sprintf('%d. %s — %d байт — SHA-256 %s', ++$k, $n, (int)filesize($p), hash_file('sha256', $p));
        $total = hash('sha256', implode("\n", $lines));
        $chain = self::lastVerify();
        $opis = "ОПИСЬ ВЛОЖЕНИЯ\r\n" . ($meta['title'] ?? 'Выгрузка архива переписки') . "\r\nВикСейл / VikSale — " . (View::$cfg['site']['owner'] ?? '') . ', ИНН ' . (View::$cfg['site']['inn'] ?? '') . "\r\n"
            . 'Объём: ' . ($meta['scope'] ?? '') . "\r\nСформировано: " . date('d.m.Y H:i') . ' МСК, ' . ($meta['by'] ?? '') . "\r\nСообщений: " . count($msgs) . ', файлов в архиве: ' . ($k + 1) . " (включая эту опись)\r\n\r\n"
            . implode("\r\n", $lines) . "\r\n\r\nОбщий хеш (SHA-256 от строк описи выше, соединённых переводом строки \\n): " . $total . "\r\n"
            . 'Цепочка хешей журнала: ' . ($chain ? ($chain['ok'] ? 'проверена ' . $chain['at'] . ', нарушений нет' : 'НАЙДЕНЫ НАРУШЕНИЯ: ' . $chain['broken_total']) : 'не проверялась') . "\r\n"
            . "Проверить файл: certutil -hashfile <файл> SHA256 (Windows) или sha256sum <файл> (Linux).\r\n";
        $files['ОПИСЬ.txt'] = $opis;
        if (is_file($dest)) @unlink($dest);
        if (extension_loaded('zip')) {
            $z = new \ZipArchive();
            if ($z->open($dest, \ZipArchive::CREATE | \ZipArchive::OVERWRITE) !== true) throw new \RuntimeException('Не удалось создать архив.');
            foreach ($files as $n => $c) $z->addFromString($n, $c);
            foreach ($paths as $n => $p) $z->addFile($p, $n);
            $z->close();
        } else {
            $entries = $files;
            foreach ($paths as $n => $p) $entries[$n] = (string)file_get_contents($p);
            self::zipStore($dest, $entries);
        }
        return ['sha' => hash_file('sha256', $dest), 'files' => $k + 1, 'size' => (int)filesize($dest), 'total' => $total];
    }

    /** Имя внутри ZIP: без путей, «..», управляющих символов. */
    public static function zipName(string $n): string
    {
        return self::safeName(basename(str_replace('\\', '/', $n)));
    }

    /** Простой ZIP-писатель без сжатия (store) — запасной путь, если нет расширения zip. Имена в UTF-8 (флаг 0x0800). */
    public static function zipStore(string $dest, array $entries): void
    {
        $data = ''; $cd = ''; $n = 0;
        [$dt, $dd] = (function () { $t = getdate(); return [($t['hours'] << 11) | ($t['minutes'] << 5) | intdiv($t['seconds'], 2), (($t['year'] - 1980) << 9) | ($t['mon'] << 5) | $t['mday']]; })();
        foreach ($entries as $name => $body) {
            $name = (string)$name;
            if (str_contains($name, '..') || str_starts_with($name, '/')) continue;
            $crc = crc32($body); $len = strlen($body); $off = strlen($data);
            $data .= pack('VvvvvvVVVvv', 0x04034b50, 20, 0x0800, 0, $dt, $dd, $crc, $len, $len, strlen($name), 0) . $name . $body;
            $cd .= pack('VvvvvvvVVVvvvvvVV', 0x02014b50, 20, 20, 0x0800, 0, $dt, $dd, $crc, $len, $len, strlen($name), 0, 0, 0, 0, 0, $off) . $name;
            $n++;
        }
        $out = $data . $cd . pack('VvvvvVVv', 0x06054b50, 0, 0, $n, $n, strlen($cd), strlen($data), 0);
        if (file_put_contents($dest, $out) === false) throw new \RuntimeException('Не удалось записать архив.');
    }

    public static function tmpFile(): string
    {
        $d = self::exportDir() . '/tmp';
        if (!is_dir($d)) @mkdir($d, 0700, true);
        foreach (glob($d . '/*.zip') ?: [] as $old) { if (filemtime($old) < time() - 3600) @unlink($old); }
        return $d . '/' . bin2hex(random_bytes(12)) . '.zip';
    }

    /** Папка выгрузок вне корня сайта. */
    public static function exportDir(): string
    {
        $d = dirname(__DIR__, 3) . '/data/shop_archive';
        if (!is_dir($d)) @mkdir($d, 0700, true);
        return $d;
    }

    public static function streamFile(string $path, string $name, string $mime, bool $deleteAfter = false): void
    {
        $ascii = preg_replace('~[^A-Za-z0-9._-]~', '_', $name) ?? 'file';
        header('Content-Type: ' . $mime);
        header('Content-Length: ' . (string)filesize($path));
        header('Content-Disposition: attachment; filename="' . $ascii . '"; filename*=UTF-8\'\'' . rawurlencode($name));
        header('Cache-Control: no-store');
        header('X-Content-Type-Options: nosniff');
        readfile($path);
        if ($deleteAfter) @unlink($path);
    }

    // ======================================================================
    // ДЕЛА: ЗАПРОСЫ ГОСОРГАНОВ
    // ======================================================================

    /** + N рабочих дней (сб, вс пропускаются; праздники — вручную). */
    public static function addWorkDays(string $date, int $n): string
    {
        $d = new \DateTimeImmutable($date);
        while ($n > 0) { $d = $d->modify('+1 day'); if ((int)$d->format('N') < 6) $n--; }
        return $d->format('Y-m-d');
    }

    public static function scopeFromPost(array $p): array
    {
        $d = fn($k) => preg_match('~^\d{4}-\d{2}-\d{2}$~', (string)($p[$k] ?? '')) ? (string)$p[$k] : '';
        $ch = array_values(array_intersect(array_keys(self::CHANNELS), (array)($p['channels'] ?? [])));
        return ['from' => $d('s_from'), 'to' => $d('s_to'), 'who' => mb_substr(trim((string)($p['s_who'] ?? '')), 0, 190), 'order' => mb_substr(preg_replace('~[^0-9A-Za-zА-Яа-я-]~u', '', (string)($p['s_order'] ?? '')) ?? '', 0, 20),
            'company' => max(0, (int)($p['s_company'] ?? 0)), 'channels' => $ch, 'q' => mb_substr(trim((string)($p['s_q'] ?? '')), 0, 100)];
    }

    public static function scopeText(array $s): string
    {
        $t = [];
        $t[] = 'период ' . ($s['from'] !== '' ? date('d.m.Y', strtotime($s['from'])) : 'с начала') . ' — ' . ($s['to'] !== '' ? date('d.m.Y', strtotime($s['to'])) : 'по сей день');
        if ($s['who'] !== '') $t[] = 'пользователь ' . $s['who'];
        if ($s['order'] !== '') $t[] = 'заказ ' . $s['order'];
        if ($s['company'] > 0) $t[] = 'продавец: ' . (Db::val('SELECT name FROM vs_biz_companies WHERE id = ?', [$s['company']]) ?: '№ ' . $s['company']);
        if ($s['q'] !== '') $t[] = 'текст содержит «' . $s['q'] . '»';
        $t[] = 'каналы: ' . ($s['channels'] ? implode(', ', array_map(fn($c) => self::CHANNELS[$c], $s['channels'])) : 'все');
        return implode('; ', $t);
    }

    /** Сообщения по объёму дела (до 20 000). */
    public static function scopeMessages(array $s): array
    {
        $f = ['q' => $s['q'] ?? '', 'who' => $s['who'] ?? '', 'order' => $s['order'] ?? '', 'company' => (int)($s['company'] ?? 0), 'from' => $s['from'] ?? '', 'to' => $s['to'] ?? '', 'channel' => ''];
        $all = [];
        foreach ($s['channels'] ?: [''] as $ch) {
            $f['channel'] = $ch;
            foreach (self::search($f, 20000)['items'] as $m) $all[(int)$m['id']] = $m;
        }
        uasort($all, fn($a, $b) => [$a['ts'], $a['id']] <=> [$b['ts'], $b['id']]);
        return array_values($all);
    }

    public static function createCase(array $p, array $user): int
    {
        $auth = (string)($p['authority'] ?? '');
        if (!isset(self::AUTHORITIES[$auth])) throw new \RuntimeException('Выберите орган.');
        $no = mb_substr(trim((string)($p['request_no'] ?? '')), 0, 60);
        $rd = preg_match('~^\d{4}-\d{2}-\d{2}$~', (string)($p['request_date'] ?? '')) ? (string)$p['request_date'] : '';
        if ($no === '' || $rd === '') throw new \RuntimeException('Укажите номер и дату запроса — они будут в сопроводительном письме («на № … от …»).');
        $dl = preg_match('~^\d{4}-\d{2}-\d{2}$~', (string)($p['deadline'] ?? '')) ? (string)$p['deadline'] : self::addWorkDays($rd, self::AUTH_DAYS[$auth]);
        $scope = self::scopeFromPost($p);
        if ($scope['from'] === '' && $scope['to'] === '' && $scope['who'] === '' && $scope['order'] === '' && $scope['company'] === 0 && $scope['q'] === '') throw new \RuntimeException('Задайте объём: хотя бы период, пользователя, заказ или продавца — лишнего госоргану не выдаём.');
        Db::exec('INSERT INTO vs_shop_legal_cases (number, authority, authority_name, request_no, request_date, deadline, scope_json, responsible, note) VALUES (?,?,?,?,?,?,?,?,?)', [
            'tmp-' . bin2hex(random_bytes(6)), $auth, mb_substr(trim((string)($p['authority_name'] ?? '')), 0, 255), $no, $rd, $dl, json_encode($scope, JSON_UNESCAPED_UNICODE), $user['id'] ?? null, mb_substr(trim((string)($p['note'] ?? '')), 0, 1000)]);
        $id = (int)Db::pdo()->lastInsertId();
        $num = 'ЗГ-' . date('Y') . '-' . str_pad((string)$id, 4, '0', STR_PAD_LEFT);
        Db::exec('UPDATE vs_shop_legal_cases SET number = ? WHERE id = ?', [$num, $id]);
        $held = self::holdScope($scope);
        self::audit($user, 'case.new', 'case', $num, self::AUTHORITIES[$auth] . ', запрос № ' . $no . ' от ' . $rd . ', срок ' . $dl . '. Запрет на уничтожение для ' . $held . ' сообщений.');
        return $id;
    }

    private static function holdScope(array $scope): int
    {
        $ids = array_map(fn($m) => (int)$m['id'], self::scopeMessages($scope));
        $n = 0;
        foreach (array_chunk($ids, 1000) as $ch) $n += Db::exec('UPDATE vs_shop_messages SET legal_hold = 1, expired_at = IF(purged_at IS NULL, NULL, expired_at) WHERE id IN (' . Db::in($ch) . ')', $ch);
        return count($ids);
    }

    public static function caseRow(int $id): ?array
    {
        $c = Db::row('SELECT c.*, u.name AS r_name, u.phone AS r_phone, u.email AS r_email FROM vs_shop_legal_cases c LEFT JOIN ' . UserStore::t() . ' u ON u.id = c.responsible WHERE c.id = ?', [$id]);
        if ($c === null) return null;
        $c['scope'] = json_decode((string)$c['scope_json'], true) ?: ['from' => '', 'to' => '', 'who' => '', 'order' => '', 'company' => 0, 'channels' => [], 'q' => ''];
        $c['scope'] += ['from' => '', 'to' => '', 'who' => '', 'order' => '', 'company' => 0, 'channels' => [], 'q' => ''];
        return $c;
    }

    public static function cases(): array
    {
        return Db::rows('SELECT * FROM vs_shop_legal_cases ORDER BY FIELD(status, \'new\', \'collecting\', \'ready\', \'sent\', \'closed\'), deadline, id DESC LIMIT 300');
    }

    /** Сопроводительное письмо (HTML для печати и для ZIP). */
    public static function coverLetter(array $c, array $res = ['sha' => '', 'files' => 0, 'total' => ''], int $msgs = 0): string
    {
        $e = fn($s) => View::e($s);
        $s = View::$cfg['site'] ?? [];
        $to = trim((string)$c['authority_name']) !== '' ? (string)$c['authority_name'] : self::AUTHORITIES[$c['authority']];
        $rd = $c['request_date'] ? date('d.m.Y', strtotime((string)$c['request_date'])) : '';
        $basis = match ($c['authority']) { 'court' => 'п. 3 ч. 1 ст. 6 152-ФЗ (осуществление правосудия)', default => 'п. 2 ч. 1 ст. 6 152-ФЗ (исполнение обязанностей, возложенных законом)' };
        return '<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Сопроводительное письмо ' . $e($c['number']) . '</title><style>' . self::printCss() . '</style></head><body class="letter">'
            . '<header class="doc"><div class="org"><b>' . $e($s['owner'] ?? '') . '</b><br>ИНН ' . $e($s['inn'] ?? '') . ', ОГРНИП ' . $e($s['ogrnip'] ?? '') . '<br>Адрес: ' . $e($s['addr'] ?? '') . '<br>Тел. ' . $e($s['phone'] ?? '') . ', ' . $e($s['mail_info'] ?? '') . '<br>Площадка: ' . $e($s['name'] ?? '') . ', ' . $e($s['shop'] ?? '') . '</div></header>'
            . '<p class="right">' . $e($to) . '</p><p>Исх. № ' . $e($c['number']) . ' от «____» ______________ 20___ г.<br>На № ' . $e($c['request_no']) . ' от ' . $e($rd) . '</p>'
            . '<h1>Сопроводительное письмо</h1>'
            . '<p>В ответ на ваш запрос № ' . $e($c['request_no']) . ' от ' . $e($rd) . ' направляем сведения из архива переписки площадки ' . $e($s['name'] ?? '') . ' в объёме запроса: ' . $e(self::scopeText($c['scope'])) . '.</p>'
            . '<p>Сведения содержат персональные данные и передаются на основании ' . $e($basis) . '. Просим обеспечить их конфиденциальность.</p>'
            . '<p>Приложение:</p><ol><li>Архив «' . $e($c['number']) . '.zip» (' . (int)$res['files'] . ' файлов, сообщений: ' . $msgs . '), SHA-256 архива: <span class="hs">' . $e($res['sha']) . '</span>.</li>'
            . '<li>Опись вложения (файл «ОПИСЬ.txt» в архиве) с SHA-256 каждого файла; общий хеш описи: <span class="hs">' . $e($res['total']) . '</span>.</li>'
            . '<li>Печатная версия переписки с указанием даты, времени (МСК), отправителя и хеша каждой записи — на ____ листах.</li></ol>'
            . '<p>Записи журнала не редактируются; неизменность подтверждается цепочкой хешей (SHA-256). Носитель: ____________________ (CD-R / USB / ЭДО).</p>'
            . '<div class="sign"><p>' . $e($s['owner'] ?? '') . '       ____________________ (подпись)</p><p>Исполнитель: ____________________, тел. ' . $e($s['phone'] ?? '') . '</p></div></body></html>';
    }

    /** Собрать выгрузку по делу: ZIP в папке выгрузок + письмо; статус «готово». */
    public static function collectCase(int $id, array $user): array
    {
        $c = self::caseRow($id);
        if ($c === null) throw new \RuntimeException('Дело не найдено.');
        if ($c['status'] === 'closed') throw new \RuntimeException('Дело закрыто.');
        Db::exec("UPDATE vs_shop_legal_cases SET status = 'collecting' WHERE id = ?", [$id]);
        self::verify(); // свежая проверка цепочки — в опись и письмо
        $msgs = self::scopeMessages($c['scope']);
        self::holdScope($c['scope']);
        $dir = self::exportDir() . '/exports';
        if (!is_dir($dir)) @mkdir($dir, 0700, true);
        $rel = 'exports/' . preg_replace('~[^A-Za-z0-9_-]~', '_', 'case-' . $id) . '-' . date('Ymd-His') . '-' . bin2hex(random_bytes(4)) . '.zip';
        $meta = ['title' => 'Выписка из архива переписки по запросу № ' . $c['request_no'] . ' от ' . date('d.m.Y', strtotime((string)$c['request_date'])), 'scope' => self::scopeText($c['scope']), 'by' => Admin::who($user)];
        $res = self::buildZip(self::exportDir() . '/' . $rel, $msgs, $meta, ['Сопроводительное письмо.html' => self::coverLetter($c, ['sha' => '(хеш архива указывается в письме, распечатанном из админки)', 'files' => 0, 'total' => ''], count($msgs))]);
        if ($c['export_path'] && is_file(self::exportDir() . '/' . $c['export_path'])) @unlink(self::exportDir() . '/' . $c['export_path']);
        Db::exec("UPDATE vs_shop_legal_cases SET status = 'ready', export_path = ?, export_sha256 = ?, export_files = ?, export_msgs = ? WHERE id = ?", [$rel, $res['sha'], $res['files'], count($msgs), $id]);
        self::setState('case_total:' . $id, $res['total']);
        self::audit($user, 'case.collect', 'case', (string)$c['number'], 'Выгрузка собрана: сообщений ' . count($msgs) . ', файлов ' . $res['files'] . ', SHA-256 ' . $res['sha']);
        return $res + ['msgs' => count($msgs)];
    }

    public static function caseFile(array $c): ?string
    {
        $rel = (string)($c['export_path'] ?? '');
        if (!preg_match('~^exports/[A-Za-z0-9_-]+\.zip$~', $rel)) return null;
        $p = self::exportDir() . '/' . $rel;
        return is_file($p) ? $p : null;
    }
}
