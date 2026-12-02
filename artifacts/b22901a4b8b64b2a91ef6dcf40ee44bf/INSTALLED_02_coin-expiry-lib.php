<?php
/**
 * ВикСейл — пакет 50 «Срок действия ВикКойнов» v1.0 (16.10.2026). Общая библиотека (сайт, cron, админка).
 *
 * ГЛАВНОЕ ПРАВИЛО: учёт ВикКойнов ОДИН — ТЗ v7: лоты vs_bonus_ledger + движения vs_bonus_moves, функции bonusCredit / bonusSpend /
 *   bonusRelease / restoreBonusesToLots / bonusBalanceKop / bonusSummaryCacheReset. Здесь НЕТ своих таблиц, своих балансов и своих начислений.
 *   Окончание срока = сторно в том же учёте: движение kind='expire' на минус остаток лота + статус лота 'expired' (ТЗ v7 3.1.9).
 * СРОКИ — только tariff()/vs_settings (ttl_days каждого вида начислений + ветка bonuses.expiry). Меняются в админке «Цены и тарифы»
 *   (пакет 46) с журналом vs_settings_audit. Новый срок действует только для НОВЫХ начислений: у лота срок записан при начислении.
 * ВРЕМЯ: в БД — UTC, людям — МСК (UTC+3, без перехода на летнее время).
 * Всё, что помечено «АДАПТЕР», сверить на этапе 0 протокола.
 */
declare(strict_types=1);

if (!function_exists('vsceCfg')) {

    /* ======================= настройки ======================= */
    /** Ветка tariff('bonuses.expiry.*') с запасными значениями (решение пакета 50). */
    function vsceCfg(string $k, $def = null) {
        $v = function_exists('tariff') ? tariff('bonuses.expiry.' . $k, null) : null;
        return $v === null ? $def : $v;
    }
    /** Выключатели: tariff flags 'coins_expiry.banner' | 'coins_expiry.notice_1d' | 'coins_expiry.email' (feature() ТЗ v7). */
    function vsceOn(string $k): bool {
        if (!function_exists('feature')) return false;
        return filter_var(feature('coins_expiry.' . $k), FILTER_VALIDATE_BOOLEAN);
    }
    function vsceNoticeDays(): array {                                   // за сколько дней напоминать: [7, 1] → по убыванию, 1…60, не больше 3 шагов
        $d = vsceCfg('notice_days', [7, 1]);
        $d = array_values(array_unique(array_filter(array_map('intval', is_array($d) ? $d : [7, 1]), fn($x) => $x >= 1 && $x <= 60)));
        rsort($d);
        return array_slice($d ?: [7], 0, 3);
    }
    function vsceUtc(): DateTimeZone { static $z = null; return $z ??= new DateTimeZone('UTC'); }
    function vsceMsk(): DateTimeZone { static $z = null; return $z ??= new DateTimeZone('Europe/Moscow'); }

    /* ======================= срок лота ======================= */
    /**
     * Когда закончится срок лота, начисленного (активированного) в момент $fromUtc на $ttlDays дней.
     * end_of_day = true (по умолчанию): срок идёт до 23:59:59 МСК последнего дня — человек видит одну понятную дату «до 25 октября включительно»,
     * срок никогда не заканчивается посреди дня. Вызывают bonusCredit / bonusRelease / restoreBonusesToLots (правки ТЗ Т-4, Т-5, Т-10).
     */
    if (!function_exists('bonusExpiresAt')) {
        function bonusExpiresAt(DateTimeImmutable $fromUtc, int $ttlDays): DateTimeImmutable {
            $d = $fromUtc->setTimezone(vsceMsk())->modify('+' . max(1, min(3650, $ttlDays)) . ' days');
            if (filter_var(vsceCfg('end_of_day', true), FILTER_VALIDATE_BOOLEAN)) $d = $d->setTime(23, 59, 59);
            return $d->setTimezone(vsceUtc());
        }
    }

    /* ======================= «Стартовый период» (решение Игоря 16.10: первые ~2 месяца щедрее, потом — обычные сроки) ======================= */
    /**
     * Включён ли стартовый период сейчас: выключатель flags.coins_expiry.start + даты bonuses.start_period.from / to (МСК, 'ГГГГ-ММ-ДД', to — не включая).
     * По умолчанию from = день запуска, to = +2 месяца. После to — сами собой обычные сроки, ничего не нужно переключать.
     */
    function vsceStartActive(?DateTimeImmutable $at = null): bool {
        if (!vsceOn('start') || !function_exists('tariff')) return false;
        $from = (string)tariff('bonuses.start_period.from', ''); $to = (string)tariff('bonuses.start_period.to', '');
        if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', $from) || !preg_match('/^\d{4}-\d{2}-\d{2}$/', $to)) return false;
        $now = ($at ?? new DateTimeImmutable('now', vsceUtc()))->setTimezone(vsceMsk())->format('Y-m-d');
        return $now >= $from && $now < $to;
    }
    /**
     * Срок для НОВОГО начисления: обычный ttl из вызова, а в стартовый период — не меньше bonuses.start_period.ttl.<источник>.
     * Вызывает bonusCredit (правка ТЗ Т-23) — одно место на все виды начислений, суммы не трогает.
     */
    function vsceTtlFor(string $source, int $ttlDays): int {
        if (!vsceStartActive()) return $ttlDays;
        $t = (int)tariff('bonuses.start_period.ttl.' . $source, 0);
        return $t > $ttlDays ? min($t, 365) : $ttlDays;
    }
    /**
     * Потолок ВикКойнов (решение 17.10: ВКЛ, вариант Б = 1000): flags.coins_expiry.cap + bonuses.expiry.cap.
     * Считаются действующие и «на проверке» лоты видов из bonuses.expiry.cap_sources (подарочные; пополнение и компенсации — НЕ входят).
     * Начисление сверх потолка уменьшается до остатка; если остатка нет — не делается (возвращает 0). Ничего не переносится и не копится.
     */
    function vsceCapApply(int $uid, string $source, int $amountKop): int {
        if ($amountKop <= 0 || !vsceOn('cap')) return $amountKop;
        $src = vsceCfg('cap_sources', ['welcome_register', 'welcome_listing', 'referral_invitee', 'referral_inviter', 'useful_action', 'social_link_vk', 'social_link_tg', 'vip_monthly', 'promo', 'pay_gift', 'photo_pack_bonus', 'game']);
        if (!is_array($src) || !in_array($source, $src, true)) return $amountKop;
        $cap = max(0, (int)vsceCfg('cap', 1000)) * 100;
        if ($cap === 0) return $amountKop;
        $in = implode(',', array_fill(0, count($src), '?'));
        $st = db()->prepare("SELECT COALESCE(SUM(remaining_kop), 0) FROM vs_bonus_ledger WHERE user_id = ? AND source IN ($in)
                             AND ((status = 'active' AND expires_at > UTC_TIMESTAMP()) OR status IN ('hold', 'review')) FOR UPDATE");
        $st->execute(array_merge([$uid], array_values($src)));
        $room = max(0, $cap - (int)$st->fetchColumn());
        return intdiv(min($amountKop, $room), 100) * 100;                   // целыми ВикКойнами
    }
    /** Сколько ещё поместится до потолка — для подсказки человеку заранее («у вас 950 из 1 000»). null — потолок выключен. */
    function vsceCapRoom(int $uid): ?array {
        if (!vsceOn('cap')) return null;
        $cap = max(0, (int)vsceCfg('cap', 1000));
        $src = vsceCfg('cap_sources', ['welcome_register', 'welcome_listing', 'referral_invitee', 'referral_inviter', 'useful_action', 'social_link_vk', 'social_link_tg', 'vip_monthly', 'promo', 'pay_gift', 'photo_pack_bonus', 'game']);
        $in = implode(',', array_fill(0, count($src), '?'));
        $st = db()->prepare("SELECT COALESCE(SUM(remaining_kop), 0) FROM vs_bonus_ledger WHERE user_id = ? AND source IN ($in) AND status = 'active' AND expires_at > UTC_TIMESTAMP()");
        $st->execute(array_merge([$uid], array_values($src)));
        $have = intdiv((int)$st->fetchColumn(), 100);
        return ['cap' => $cap, 'have' => $have, 'room' => max(0, $cap - $have)];
    }

    /** Название вида начисления для людей. Берётся bonusReasonTitle() ТЗ v7.6, если есть; иначе — свой короткий список. */
    function vsceReason(string $source): string {
        if (function_exists('bonusReasonTitle')) { $t = (string)bonusReasonTitle($source); if ($t !== '') return $t; }
        return vsceSources()[$source] ?? 'ВикКойны';
    }
    function vsceSources(): array { return [
        'welcome_register' => 'Подарок новичку', 'welcome_listing' => 'За первое объявление', 'referral_invitee' => 'По промокоду друга',
        'referral_inviter' => 'За друга по вашему промокоду', 'useful_action' => 'За полезные действия', 'social_link_vk' => 'За привязку ВКонтакте',
        'social_link_tg' => 'За привязку Telegram', 'vip_monthly' => 'VIP-клиенту на месяц', 'topup' => 'За пополнение Кошелька',
        'photo_pack_bonus' => 'Подарок к пакету фото', 'pay_gift' => 'Подарок к оплате', 'promo' => 'По акции', 'compensation' => 'Компенсация',
        'admin' => 'Начислено сотрудником', 'restore' => 'Возврат после отказа от услуги', 'game' => 'Игра ВикСейл',
    ]; }

    /* ======================= «скоро закончат действие» для /bonus/summary ======================= */
    /**
     * Поле expiring_soon ответа GET /api/v7/bonus/summary (правка ТЗ Т-9). null — показывать нечего (или плашка выключена).
     * {amount, date: 'ГГГГ-ММ-ДД' (МСК), days_left, window_days, parts: [{amount, date, reason}] ≤ 3}. Суммы — целые ВикКойны, вниз.
     * Только свои лоты (WHERE user_id = ?), только active, остаток > 0, срок в окне banner_days. Меньше min_amount — null (не тревожим по мелочи).
     */
    function vsceSoon(int $uid): ?array {
        if ($uid <= 0 || !vsceOn('banner')) return null;
        $win = max(1, min(30, (int)vsceCfg('banner_days', 7)));
        $st = db()->prepare("SELECT source, remaining_kop, expires_at FROM vs_bonus_ledger
                             WHERE user_id = ? AND status = 'active' AND remaining_kop > 0 AND expires_at > UTC_TIMESTAMP()
                               AND expires_at <= UTC_TIMESTAMP() + INTERVAL ? DAY ORDER BY expires_at ASC, id ASC LIMIT 200");
        $st->execute([$uid, $win]);
        $by = []; $sum = 0;
        foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
            $day = (new DateTimeImmutable((string)$r['expires_at'], vsceUtc()))->setTimezone(vsceMsk())->format('Y-m-d');
            $by[$day] ??= ['kop' => 0, 'src' => []];
            $by[$day]['kop'] += (int)$r['remaining_kop']; $by[$day]['src'][(string)$r['source']] = 1; $sum += (int)$r['remaining_kop'];
        }
        $amount = intdiv($sum, 100);
        if (!$by || $amount < max(1, (int)vsceCfg('min_amount', 10))) return null;
        $parts = [];
        foreach (array_slice($by, 0, 3, true) as $day => $x) {
            $reasons = array_values(array_unique(array_map('vsceReason', array_keys($x['src']))));
            foreach ($reasons as $i => $t) if ($i > 0) $reasons[$i] = mb_strtolower(mb_substr($t, 0, 1)) . mb_substr($t, 1);   // «Подарок новичку и по промокоду друга»
            $parts[] = ['amount' => intdiv($x['kop'], 100), 'date' => $day, 'reason' => mb_substr(implode(count($reasons) === 2 ? ' и ' : ', ', $reasons), 0, 80)];
        }
        $first = array_key_first($by);
        $today = new DateTimeImmutable('today', vsceMsk());
        $left = (int)$today->diff(new DateTimeImmutable($first, vsceMsk()))->format('%r%a');
        return ['amount' => $amount, 'date' => $first, 'days_left' => max(0, $left), 'window_days' => $win, 'parts' => $parts];
    }

    /** Копия напоминания на e-mail — только при согласии на рассылки (пакет 49: vsmCanSend проверяет согласие, подтверждённый адрес, отписку). */
    function vsceEmailAllowed(int $uid): bool {
        if (!vsceOn('email')) return false;
        if (!function_exists('vsmCanSend')) return false;                    // пакет 49 не поставлен — только уведомление в Профиле
        try { return vsmCanSend($uid, 'email', 'info') === ''; } catch (Throwable $e) { error_log('vsce email check: ' . get_class($e)); return false; }
    }

    /* ======================= транзакция и блокировка ======================= */
    function vsceTx(callable $fn) {
        if (class_exists('DB') && method_exists('DB', 'transaction')) return DB::transaction($fn);   // ТЗ v7.6, ЕР-17
        $pdo = db(); $pdo->beginTransaction();
        try { $r = $fn(); $pdo->commit(); return $r; } catch (Throwable $e) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $e; }
    }
    function vsceLock(string $name): bool { $st = db()->prepare('SELECT GET_LOCK(?, 0)'); $st->execute([$name]); return (int)$st->fetchColumn() === 1; }
    function vsceUnlock(string $name): void { db()->prepare('SELECT RELEASE_LOCK(?)')->execute([$name]); }
    function vsceCacheReset(int $uid): void { if (function_exists('bonusSummaryCacheReset')) { try { bonusSummaryCacheReset($uid); } catch (Throwable $e) { error_log('vsce cache: ' . get_class($e)); } } }

    /* ======================= cron: окончание срока (ежедневно 00:10 МСК) ======================= */
    /**
     * Лоты active с expires_at <= сейчас → сторно в том же учёте: move kind='expire' на −remaining_kop, remaining_kop = 0, status = 'expired'.
     * Пачками по 500, каждый лот — своя короткая транзакция с FOR UPDATE (не мешает оплатам). Повторный запуск ничего не меняет (проверка статуса).
     * После пачки — сброс кеша /bonus/summary у затронутых людей. Уведомлений ПОСЛЕ окончания срока нет (решение психолога: не напоминаем о потере).
     */
    function vsceExpireRun(int $maxBatches = 50): array {
        $out = ['lots' => 0, 'coins' => 0, 'users' => 0];
        if (!vsceLock('vs_bonus_expire')) return $out + ['skipped' => 'locked'];
        try {
            $seen = [];
            for ($b = 0; $b < $maxBatches; $b++) {
                $ids = db()->query("SELECT id FROM vs_bonus_ledger WHERE status = 'active' AND expires_at <= UTC_TIMESTAMP() ORDER BY expires_at, id LIMIT 500")
                           ->fetchAll(PDO::FETCH_COLUMN);
                if (!$ids) break;
                $users = [];
                foreach ($ids as $id) {
                    $r = vsceTx(function () use ($id) {
                        $st = db()->prepare('SELECT id, user_id, remaining_kop, status, expires_at FROM vs_bonus_ledger WHERE id = ? FOR UPDATE');
                        $st->execute([(int)$id]); $lot = $st->fetch(PDO::FETCH_ASSOC);
                        if (!$lot || $lot['status'] !== 'active' || strtotime($lot['expires_at'] . ' UTC') > time()) return null;   // уже обработан / продлён
                        $rem = (int)$lot['remaining_kop'];
                        if ($rem > 0) db()->prepare("INSERT INTO vs_bonus_moves (lot_id, user_id, kind, amount_kop, order_id, created_at) VALUES (?, ?, 'expire', ?, NULL, UTC_TIMESTAMP())")
                                         ->execute([(int)$lot['id'], (int)$lot['user_id'], -$rem]);
                        db()->prepare("UPDATE vs_bonus_ledger SET status = 'expired', remaining_kop = 0 WHERE id = ? AND status = 'active'")->execute([(int)$lot['id']]);
                        return ['uid' => (int)$lot['user_id'], 'kop' => $rem];
                    });
                    if (!$r) continue;
                    $out['lots']++; $out['coins'] += intdiv($r['kop'], 100); $users[$r['uid']] = 1;
                }
                foreach (array_keys($users) as $u) { vsceCacheReset($u); $seen[$u] = 1; }
                if (count($ids) < 500) break;
            }
            $out['users'] = count($seen);
        } finally { vsceUnlock('vs_bonus_expire'); }
        return $out;
    }

    /* ======================= cron: напоминания (ежедневно 10:00 МСК) ======================= */
    /**
     * Шаги напоминаний: notice_days = [7, 1]. Отметка в той же колонке ТЗ vs_bonus_ledger.notified_expiry как набор битов:
     *   бит 1 — «за 7 дней» (совместимо с ТЗ: прежнее значение 1 = уже напомнили за 7 дней), бит 2 — «за 1 день», бит 4 — третий шаг (если задан).
     * На человека за один запуск — ОДНО уведомление (самый близкий шаг), сумма по всем его лотам этого окна, ближайшая дата.
     * Лоты, которые не попали в сегодняшнее сообщение, не отмечаются — о них напомним на следующий день. Когда пришло напоминание «за 1 день»,
     * отметка «за 7 дней» ставится тоже (ранний шаг больше не нужен).
     * Сумма меньше min_amount — без уведомления (только отметка). Шаг «за 1 день» можно выключить (coins_expiry.notice_1d).
     * Уведомление — Notifier ТЗ v7 (колокольчик всегда; копия на e-mail — только при согласии, см. правку пакета 09 П-09.1 и vsceEmailAllowed).
     */
    function vsceNoticeRun(): array {
        $out = ['sent' => 0, 'quiet' => 0, 'marked' => 0];
        if (!vsceLock('vs_bonus_expiry_notice')) return $out + ['skipped' => 'locked'];
        try {
            $steps = vsceNoticeDays(); $min = max(1, (int)vsceCfg('min_amount', 10)) * 100;
            $todayMsk = new DateTimeImmutable('today', vsceMsk());
            $done = [];                                                       // user_id → уже уведомлён в этом запуске
            foreach (array_reverse($steps, true) as $i => $days) {           // сначала самый близкий шаг (1 день), потом 7
                $bit = 1 << $i;                                              // steps = [7, 1] → 7 дней: бит 1, 1 день: бит 2
                if ($days === 1 && !vsceOn('notice_1d')) continue;
                $till = $todayMsk->modify('+' . $days . ' days')->setTime(23, 59, 59)->setTimezone(vsceUtc())->format('Y-m-d H:i:s');
                $st = db()->prepare("SELECT id, user_id, source, remaining_kop, expires_at FROM vs_bonus_ledger
                                     WHERE status = 'active' AND remaining_kop > 0 AND expires_at > UTC_TIMESTAMP() AND expires_at <= ?
                                       AND (notified_expiry & ?) = 0 ORDER BY user_id, expires_at LIMIT 20000");
                $st->execute([$till, $bit]);
                $per = [];
                foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) { $per[(int)$r['user_id']][] = $r; }
                foreach ($per as $uid => $lots) {
                    $ids = array_map(fn($x) => (int)$x['id'], $lots);
                    $kop = array_sum(array_map(fn($x) => (int)$x['remaining_kop'], $lots));
                    $first = (new DateTimeImmutable((string)$lots[0]['expires_at'], vsceUtc()))->setTimezone(vsceMsk());
                    $left = (int)$todayMsk->diff($first->setTime(0, 0))->format('%r%a');
                    if (isset($done[$uid])) continue;                     // уже написали сегодня — эти лоты останутся без отметки и придут завтра (не больше 1 сообщения в день)
                    $send = $kop >= $min;
                    if ($send) {
                        $code = $days <= 1 ? 'bonus_expiring_1d' : 'bonus_expiring';
                        $vars = ['N' => intdiv($kop, 100), 'date' => $first->format('d.m.Y'), 'days' => max(0, $left), 'reason' => vsceReason((string)$lots[0]['source'])];
                        try {
                            if (class_exists('Notifier')) Notifier::send($uid, $code, $vars, dedup: $code . ':' . $uid . ':' . $todayMsk->format('Y-m-d'));   // АДАПТЕР: сигнатура Notifier ТЗ v7 1.5
                            $out['sent']++; $done[$uid] = 1;
                        } catch (Throwable $e) { error_log('vsce notice: ' . get_class($e)); continue; }   // не отметили — попробуем завтра
                    } else { $out['quiet']++; }
                    $in = implode(',', array_fill(0, count($ids), '?'));
                    $up = db()->prepare("UPDATE vs_bonus_ledger SET notified_expiry = (notified_expiry | ?) WHERE id IN ($in)");
                    $up->execute(array_merge([$bit], $ids));
                    // более ранние шаги для этих лотов уже не нужны (поздний пришёл раньше) — отмечаем их тоже
                    $earlier = 0; foreach ($steps as $j => $dd) if ($dd > $days) $earlier |= (1 << $j);
                    if ($earlier) { $up2 = db()->prepare("UPDATE vs_bonus_ledger SET notified_expiry = (notified_expiry | ?) WHERE id IN ($in)"); $up2->execute(array_merge([$earlier], $ids)); }
                    $out['marked'] += count($ids);
                }
            }
        } finally { vsceUnlock('vs_bonus_expiry_notice'); }
        return $out;
    }
}
