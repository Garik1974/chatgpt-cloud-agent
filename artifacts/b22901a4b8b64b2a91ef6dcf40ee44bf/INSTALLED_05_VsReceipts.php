<?php
declare(strict_types=1);
/**
 * ВикСейл — пакет 70 «Чеки и касса (54-ФЗ)» (18.10.2026). Ядро раздела «Финансы → Чеки и касса» и бота «Кассир».
 * Чеки — ТОЛЬКО единый журнал ТЗ v7 vs_receipts (+ колонки rc_*, fiscal из sql/receipts70_install.sql). Второго учёта нет.
 * Чек строит ReceiptBuilder ТЗ v7 (§3.10.1 + v7.6 §2.6): услуга сразу — full_payment/service; пополнение — advance; ВикКойны — скидка (в чек не входят).
 * Префикс функций — vsrc*, константы — VSRC_* (префиксы vsr и vslr заняты пакетами 12 и 31).
 * Безопасность: только подготовленные запросы; наружу — коды ошибок без текстов ответов кассы; почта/телефон — только маской;
 * ключи кассы напрямую — зашифрованы (sodium secretbox, ключ vsIntKey() пакета 25), наружу — маска.
 */
require_once __DIR__ . '/ReceiptProvider.php';
require_once __DIR__ . '/VsReceiptsBus.php';                              // v2: события от платёжных ботов, агентские чеки магазина, колбэк кассы

const VSRC_RETRY_MIN = [1, 2, 4, 8, 16, 32, 64, 128, 256, 360];         // экспоненциальная пауза (×2, потолок 6 ч, + до 20 % случайно); всего ≈ сутки, затем «нужен человек»
const VSRC_STOP_H = 24;                                                 // часов с оплаты до «нужен человек»
const VSRC_PENDING_ALERT_MIN = 120;                                     // чек без ФД дольше 2 часов — тревога rc.no_receipt
const VSRC_VAT_LIMIT_KOP = 2000000000;                                  // порог НДС для УСН с 2026 г. — 20 млн ₽ (425-ФЗ); АДАПТЕР: при смене закона — здесь
const VSRC_VAT = ['none' => [1, 'Без НДС (код 1)'], 'vat5' => [7, 'НДС 5 % (код 7)'], 'vat7' => [8, 'НДС 7 % (код 8)'], 'vat22' => [11, 'НДС 22 % (код 11)']];
const VSRC_PROVIDERS = [
    'yookassa' => ['t' => 'Чеки от ЮKassa', 'via' => 'yookassa', 'ready' => true, 'rec' => false,
        'sub' => 'Касса и ФН — у ЮKassa, ОФД внутри. Ничего покупать и регистрировать не нужно. Чек — только на почту. Не работает с «Безопасной сделкой» и сплитом ЮKassa (для магазина всё равно нужна облачная касса). Брать, только если ЮKassa письменно даст выгодную ставку.',
        'price_t' => 'Тариф для новых клиентов (акция до 01.12.2026): 2,8 % за платёж + 1 % за чек — точную ставку ЮKassa подтвердить письмом',
        'steps' => ['Кабинет ЮKassa → Настройки → «Чеки от ЮKassa» → подключить (заявка, реквизиты ИП).', 'Указать систему налогообложения: УСН «доходы»; ставка — без НДС.', 'Проверить тестовой оплатой: чек пришёл на почту, здесь статус «фискализирован».', 'Только после этого — режим «Работает».']],
    'yk_cloud' => ['t' => 'АТОЛ Онлайн через ЮKassa (облачная касса)', 'via' => 'yookassa', 'ready' => true, 'rec' => true,
        'sub' => 'Рекомендация консилиума 19.10: одна касса АТОЛ Онлайн на всё — доска через ЮKassa (партнёр ЮKassa), магазин — та же касса напрямую (агентские чеки). Запасной вариант — Orange Data. Фикс в месяц, SMS, коррекции и агентские чеки через API.',
        'price_t' => 'АТОЛ Онлайн (atol.online, 19.10.2026): «Старт бизнес» 1 546–1 733 ₽/мес, «Базовый» 2 425–2 650, «Без забот» 3 308–3 860 (ОФД и поддержка 24/7 внутри); ФН — уточнить',
        'steps' => ['Заключить договор с облачной кассой (касса, ФН-36, ОФД, регистрация в налоговой — делает поставщик).', 'Кабинет ЮKassa → Настройки → Онлайн-касса → выбрать кассу, режим «Принимать платёж».', 'Вписать здесь номер ККТ, ФН, срок ФН и ОФД — бот будет напоминать.', 'Тестовая оплата → статус «фискализирован» → режим «Работает».']],
    'direct' => ['t' => 'Своя облачная касса напрямую (без ЮKassa)', 'via' => 'direct', 'ready' => false, 'rec' => false,
        'sub' => 'Сайт сам отправляет чек в кассу по её API. Нужно, если уйдём от ЮKassa. Сейчас не делаем.', 'price_t' => 'по договору поставщика',
        'fields' => [['k' => 'login', 'l' => 'Логин API кассы'], ['k' => 'password', 'l' => 'Пароль / ключ API', 'secret' => true], ['k' => 'group', 'l' => 'Код группы касс']]],
];
const VSRC_PRICES_AT = '18.10.2026';
const VSRC_KIND_T = ['full_payment' => 'Приход', 'prepayment_offset' => 'Приход — зачёт аванса', 'advance' => 'Приход — аванс', 'refund' => 'Возврат прихода', 'correction' => 'Коррекция'];

/* ---------------- база и настройки ---------------- */
function vsrcDb(): PDO { return function_exists('vsdDb') ? vsdDb() : db(); }                      // АДАПТЕР: PDO сайта
function vsrcMeta(string $k, string $def = ''): string
{
    static $c = null;
    if ($c === null) { $c = []; foreach (vsrcDb()->query('SELECT k, v FROM vs_rc_meta')->fetchAll(PDO::FETCH_ASSOC) as $r) $c[$r['k']] = (string)$r['v']; }
    return $c[$k] ?? $def;
}
function vsrcMetaPut(string $k, string $v, ?int $by = null): void
{
    vsrcDb()->prepare('INSERT INTO vs_rc_meta (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')
        ->execute([substr($k, 0, 40), mb_substr($v, 0, 400), $by]);
}
function vsrcLog(?int $rid, string $act, string $lvl, string $text): void
{
    try { vsrcDb()->prepare('INSERT INTO vs_rc_log (receipt_id, act, lvl, text, created_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())')->execute([$rid, substr($act, 0, 24), $lvl, mb_substr($text, 0, 300)]); }
    catch (Throwable $e) { error_log('rc70 log: ' . get_class($e)); }
}
function vsrcAlert(string $code, string $ref, array $data = []): void
{
    if (function_exists('vsAlertOnce')) { try { vsAlertOnce($code, $ref, $data); } catch (Throwable $e) { error_log('rc70 alert: ' . get_class($e)); } }
    elseif (function_exists('vsAdminNotify')) { try { vsAdminNotify('finance', 'Чеки: ' . $code, '/admin2/?s=fin_receipts', ['owner', 'accountant'], 'Бот «Кассир»', 'rc:' . $ref, 'bad'); } catch (Throwable $e) { /* без колокольчика */ } }
}
function vsrcMsk(?string $utc, string $fmt = 'd.m.Y H:i'): string { if (!$utc) return ''; $t = strtotime($utc . ' UTC'); return $t ? gmdate($fmt, $t + 3 * 3600) : ''; }
/** Strict request dates; invalid/custom periods never silently become another period. */
function vsrcValidDate($value): string
{
    if (!is_string($value) || !preg_match('/^\d{4}-\d{2}-\d{2}$/D', $value)) return '';
    $date = DateTimeImmutable::createFromFormat('!Y-m-d', $value, new DateTimeZone('UTC'));
    $errors = DateTimeImmutable::getLastErrors();
    if (!$date || ($errors !== false && ($errors['warning_count'] || $errors['error_count'])) || $date->format('Y-m-d') !== $value) return '';
    return $value;
}
function vsrcInputKop($value): int
{
    if ((!is_int($value) && !is_string($value)) || !preg_match('/^(0|[1-9][0-9]{0,14})$/D', (string)$value)) {
        vslErr(422, 'BAD_AMOUNT', 'Сумма должна быть целым числом копеек');
    }
    return (int)$value;
}

/** МСК-дата Y-m-d → [UTC с, UTC по) */
function vsrcDayUtc(string $day): array { $t = strtotime($day . ' 00:00:00 UTC') - 3 * 3600; return [gmdate('Y-m-d H:i:s', $t), gmdate('Y-m-d H:i:s', $t + 86400)]; }
function vsrcView(string $status, int $stop): string { return $status === 'succeeded' ? 'fiscal' : ($status === 'sent' ? 'sent' : ($status === 'queued' ? 'wait' : ($stop ? 'stop' : 'error'))); }
function vsrcKindGroup(string $k): string { return $k === 'refund' ? 'refund' : ($k === 'correction' ? 'correction' : ($k === 'advance' ? 'advance' : 'sale')); }
function vsrcPayLive(): bool { $g = function_exists('vsIntegrationGet') ? vsIntegrationGet('yookassa') : null; return ($g['mode'] ?? '') === 'live' && !empty($g['enabled'] ?? true); }   // АДАПТЕР: поля пакета 25
function vsrcMask(string $s): string { return function_exists('vsdMask') ? vsdMask($s) : (mb_substr($s, 0, 2) . '***'); }
function vsrcContactMask(array $p): string
{
    $e = (string)($p['customer']['email'] ?? ''); $ph = preg_replace('/\D/', '', (string)($p['customer']['phone'] ?? ''));
    if (str_contains($e, '@')) { [$a, $d] = explode('@', $e, 2); return mb_substr($a, 0, 2) . '***@' . $d; }
    return strlen($ph) >= 4 ? '+7 *** ***-' . substr($ph, -4, 2) . '-' . substr($ph, -2) : '—';
}
function vsrcFee(int $cnt, int $kop, int $months = 1): int
{
    $m = vsrcMeta('fee_model', 'none'); $pct = (float)vsrcMeta('fee_pct', '0'); $per = (int)vsrcMeta('fee_per_kop', '0'); $mon = (int)vsrcMeta('fee_monthly_kop', '0');
    return match ($m) { 'pct' => (int)round($kop * $pct / 100), 'per' => $cnt * $per, 'monthly' => $mon * $months, 'mixed' => $mon * $months + $cnt * $per, default => 0 };
}

/* ---------------- сводка ---------------- */
function vsrcSummary(): array
{
    $pdo = vsrcDb(); [$d0] = vsrcDayUtc(gmdate('Y-m-d', time() + 3 * 3600));
    $t = $pdo->prepare("SELECT SUM(kind NOT IN ('refund','correction') AND status = 'succeeded') c, COALESCE(SUM(CASE WHEN kind NOT IN ('refund','correction') AND status = 'succeeded' THEN amount_kop END),0) s,
        SUM(kind = 'refund') rc, COALESCE(SUM(CASE WHEN kind = 'refund' THEN amount_kop END),0) rs FROM vs_receipts WHERE created_at >= ? AND rc_test = 0");
    $t->execute([$d0]); $T = $t->fetch(PDO::FETCH_ASSOC) ?: [];
    $err = (int)$pdo->query("SELECT COUNT(*) FROM vs_receipts WHERE status = 'failed' AND created_at >= UTC_TIMESTAMP() - INTERVAL 30 DAY")->fetchColumn();
    $stop = (int)$pdo->query("SELECT COUNT(*) FROM vs_receipts WHERE status = 'failed' AND rc_stop = 1 AND created_at >= UTC_TIMESTAMP() - INTERVAL 30 DAY")->fetchColumn();
    $wait = (int)$pdo->query("SELECT COUNT(*) FROM vs_receipts WHERE status IN ('queued','sent')")->fetchColumn();
    $old = (int)$pdo->query("SELECT COUNT(*) FROM vs_receipts WHERE status IN ('queued','sent') AND created_at < UTC_TIMESTAMP() - INTERVAL " . VSRC_PENDING_ALERT_MIN . " MINUTE")->fetchColumn();
    $rc = $pdo->query('SELECT day, diff_cnt, built_at, diffs FROM vs_rc_recon ORDER BY day DESC LIMIT 1')->fetch(PDO::FETCH_ASSOC) ?: null;
    $diffKop = 0; if ($rc) foreach ((array)json_decode((string)$rc['diffs'], true) as $x) $diffKop += (int)($x['amount_kop'] ?? 0);
    $mode = vsrcMeta('mode', 'off'); $prov = vsrcMeta('provider', ''); $live = vsrcPayLive();
    $fnU = vsrcMeta('kkt_fn_until'); $fnL = $fnU !== '' ? (int)floor((strtotime($fnU . ' UTC') - time()) / 86400) : null;
    $alerts = [];
    if ($live && $mode !== 'live') $alerts[] = ['lvl' => 'bad', 'text' => 'Боевые оплаты включены, а касса в режиме «' . ($mode === 'test' ? 'тест' : 'не подключено') . '» — чеки не выдаются. Это нарушение 54-ФЗ: включите кассу или выключите оплаты.', 'go' => ['tab' => 'kassa'], 'btn' => 'Касса и подключение'];
    elseif ($mode !== 'live') $alerts[] = ['lvl' => 'bad', 'text' => 'Касса в режиме «' . ($mode === 'test' ? 'тест' : 'не подключено') . '». Перед запуском боевых оплат: подтвердить ставку у ЮKassa, подключить кассу, тестовая оплата, режим «Работает».', 'go' => ['tab' => 'kassa'], 'btn' => 'Касса и подключение'];
    if ($stop) $alerts[] = ['lvl' => 'bad', 'text' => 'Чеков, по которым нужен человек: ' . $stop . '. Откройте и нажмите «Повторить» или сделайте чек коррекции.', 'go' => ['tab' => 'list', 'status' => 'stop'], 'btn' => 'Показать'];
    if ($fnL !== null && $fnL <= 30) $alerts[] = ['lvl' => $fnL <= 7 ? 'bad' : 'info', 'text' => 'Срок фискального накопителя заканчивается через ' . max(0, $fnL) . ' дн.', 'go' => ['tab' => 'kassa'], 'btn' => 'Касса'];
    $vat = vsrcVatYtd();
    $lastRun = vsrcMeta('last_run');
    return ['kassa' => ['provider' => $prov, 'provider_t' => VSRC_PROVIDERS[$prov]['t'] ?? '', 'mode' => $mode, 'mode_t' => ['off' => 'не подключено', 'test' => 'тест', 'live' => 'работает'][$mode] ?? $mode,
            'lamp' => $mode === 'live' ? ($stop ? 'bad' : 'on') : ($live ? 'broken' : ($mode === 'test' ? 'wait' : 'bad')), 'pay_live' => $live,
            'fn' => ['owner' => vsrcMeta('kkt_fn_owner', 'provider'), 'managed' => $prov === 'yookassa', 'until_t' => $fnU !== '' ? gmdate('d.m.Y', strtotime($fnU . ' UTC')) : '', 'days_left' => $fnL],
            'ofd_t' => $prov === 'yookassa' ? 'внутри «Чеков от ЮKassa»' : (vsrcMeta('kkt_ofd') !== '' ? vsrcMeta('kkt_ofd') : 'не указан'), 'send_t' => vsrcMeta('send', 'email') === 'email' ? 'на почту покупателя' : 'почта, без почты — SMS'],
        'today' => ['receipts' => (int)($T['c'] ?? 0), 'sum_kop' => (int)($T['s'] ?? 0), 'refunds' => (int)($T['rc'] ?? 0), 'refunds_kop' => (int)($T['rs'] ?? 0), 'errors' => $err, 'stop' => $stop, 'waiting' => $wait, 'waiting_old' => $old],
        'recon' => $rc ? ['ok' => (int)$rc['diff_cnt'] === 0, 'day_t' => gmdate('d.m.Y', strtotime($rc['day'] . ' UTC')), 'diff_cnt' => (int)$rc['diff_cnt'], 'diff_kop' => $diffKop, 'at' => vsrcMsk($rc['built_at'], 'H:i')] : ['ok' => null],
        'vat' => $vat, 'bot' => ['lamp' => (!vslOn('receipts70.cron') || vsrcMeta('bot_on', '1') !== '1') ? 'off' : ($lastRun !== '' && strtotime($lastRun . ' UTC') > time() - 900 ? 'on' : 'wait'), 'last_t' => vsrcMsk($lastRun)], 'alerts' => $alerts];
}
function vsrcVatYtd(): array
{
    $y = gmdate('Y', time() + 3 * 3600); [$from] = vsrcDayUtc($y . '-01-01');
    $st = vsrcDb()->prepare("SELECT COALESCE(SUM(CASE WHEN kind = 'refund' THEN -amount_kop WHEN kind <> 'correction' THEN amount_kop END),0) FROM vs_receipts WHERE status = 'succeeded' AND rc_test = 0 AND created_at >= ?");
    $st->execute([$from]); $k = (int)$st->fetchColumn();
    return ['ytd_kop' => $k, 'limit_kop' => VSRC_VAT_LIMIT_KOP, 'pct' => (int)floor($k * 100 / VSRC_VAT_LIMIT_KOP)];
}

/* ---------------- список и карточка ---------------- */
function vsrcPeriod(string $p, string $from = '', string $to = ''): array
{
    $today = gmdate('Y-m-d', time() + 3 * 3600);
    if ($p === 'custom') {
        if (vsrcValidDate($from) === '' || vsrcValidDate($to) === '' || $from > $to || strtotime($to . ' UTC') - strtotime($from . ' UTC') > 400 * 86400) vslErr(422, 'BAD_PERIOD', 'Выберите правильные даты; период — не больше 400 дней');
        return [vsrcDayUtc($from)[0], vsrcDayUtc($to)[1]];
    }
    if ($p === 'month') return [vsrcDayUtc(substr($today, 0, 8) . '01')[0], vsrcDayUtc($today)[1]];
    if ($p === 'prev') { $m0 = substr($today, 0, 8) . '01'; $p0 = gmdate('Y-m-01', strtotime($m0 . ' -1 month')); return [vsrcDayUtc($p0)[0], vsrcDayUtc($m0)[0]]; }
    $n = in_array($p, ['1', '7', '30', '90', '365'], true) ? (int)$p : 30;
    return [vsrcDayUtc(gmdate('Y-m-d', strtotime($today . ' -' . ($n - 1) . ' day')))[0], vsrcDayUtc($today)[1]];
}
function vsrcWhere(array $f): array
{
    [$a, $b] = vsrcPeriod($f['period'] ?? '30', $f['from'] ?? '', $f['to'] ?? '');
    $w = ['r.created_at >= ?', 'r.created_at < ?']; $p = [$a, $b];
    $k = $f['kind'] ?? 'all';
    if ($k === 'sale') $w[] = "r.kind IN ('full_payment','prepayment_offset')"; elseif ($k === 'advance') $w[] = "r.kind = 'advance'";
    elseif ($k === 'refund') $w[] = "r.kind = 'refund'"; elseif ($k === 'correction') $w[] = "r.kind = 'correction'";
    $s = $f['status'] ?? 'all';
    $SW = ['fiscal' => "r.status = 'succeeded'", 'sent' => "r.status = 'sent'", 'wait' => "r.status = 'queued'", 'problem' => "r.status = 'failed'", 'stop' => "r.status = 'failed' AND r.rc_stop = 1", 'none' => '1 = 0'];
    if (isset($SW[$s])) $w[] = $SW[$s];
    $q = (string)($f['q'] ?? '');
    if ($q !== '') {
        if (ctype_digit($q)) { $w[] = '(r.id = ? OR r.order_id = ?)'; $p[] = (int)$q; $p[] = (int)$q; }
        elseif (preg_match('/^[a-f0-9\-]{6,36}$/', $q)) { $w[] = 'r.yk_payment_id LIKE ?'; $p[] = $q . '%'; }
        else $w[] = '1 = 0';
    }
    return [implode(' AND ', $w), $p];
}
function vsrcList(array $f, bool $all = false): array
{
    $pdo = vsrcDb(); [$w, $p] = vsrcWhere($f); $page = max(1, (int)($f['page'] ?? 1)); $per = 20;
    $st = $pdo->prepare('SELECT COUNT(*), COALESCE(SUM(CASE WHEN r.kind NOT IN (\'refund\',\'correction\') THEN r.amount_kop END),0), COALESCE(SUM(CASE WHEN r.kind = \'refund\' THEN r.amount_kop END),0),
        COALESCE(SUM(CASE WHEN r.kind NOT IN (\'refund\',\'correction\') THEN o.paid_bonus_kop END),0) FROM vs_receipts r LEFT JOIN vs_orders o ON o.id = r.order_id WHERE ' . $w);
    $st->execute($p); [$total, $sale, $ref, $bon] = array_map('intval', $st->fetch(PDO::FETCH_NUM));
    if ($all && $total > 50000) throw new LengthException('RECEIPT_EXPORT_LIMIT');
    $lim = $all ? ' LIMIT 50000' : ' LIMIT ' . $per . ' OFFSET ' . (($page - 1) * $per);
    $st = $pdo->prepare("SELECT r.id, r.kind, r.order_id, r.amount_kop, r.status, r.rc_stop, r.attempts, r.yk_payment_id, r.created_at, r.fiscal, o.paid_bonus_kop,
        JSON_UNQUOTE(JSON_EXTRACT(r.payload, '$.items[0].description')) AS title FROM vs_receipts r LEFT JOIN vs_orders o ON o.id = r.order_id WHERE $w ORDER BY r.id DESC" . $lim);
    $st->execute($p); $items = [];
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $fz = json_decode((string)$r['fiscal'], true) ?: [];
        $items[] = ['id' => (int)$r['id'], 'at' => vsrcMsk($r['created_at']), 'kind' => vsrcKindGroup($r['kind']), 'kind_t' => VSRC_KIND_T[$r['kind']] ?? $r['kind'], 'title' => mb_substr((string)$r['title'], 0, 120),
            'amount_kop' => (int)$r['amount_kop'], 'bonus_kop' => $r['kind'] !== 'refund' ? (int)$r['paid_bonus_kop'] : 0, 'status' => vsrcView($r['status'], (int)$r['rc_stop']), 'tries' => (int)$r['attempts'],
            'fd' => (string)($fz['fd'] ?? ''), 'fp' => (string)($fz['fp'] ?? ''), 'payment' => (string)$r['yk_payment_id'], 'order' => $r['order_id'] ? (string)$r['order_id'] : ''];
    }
    return ['items' => $items, 'page' => $page, 'pages' => max(1, (int)ceil($total / $per)), 'total' => $total, 'sums' => ['sale_kop' => $sale, 'refund_kop' => $ref, 'bonus_kop' => $bon]];
}
function vsrcRow(int $id): array
{
    $st = vsrcDb()->prepare('SELECT r.*, o.paid_bonus_kop FROM vs_receipts r LEFT JOIN vs_orders o ON o.id = r.order_id WHERE r.id = ?'); $st->execute([$id]);
    $r = $st->fetch(PDO::FETCH_ASSOC); if (!$r) vslErr(404, 'NOT_FOUND', 'Чек не найден'); return $r;
}
function vsrcViewCard(int $id): array
{
    $r = vsrcRow($id); $p = json_decode((string)$r['payload'], true) ?: []; $fz = json_decode((string)$r['fiscal'], true) ?: null; $v = vsrcView($r['status'], (int)$r['rc_stop']);
    $MODE = ['full_payment' => 'Полный расчёт', 'full_prepayment' => 'Предоплата 100 %', 'advance' => 'Аванс']; $SUBJ = ['service' => 'Услуга', 'payment' => 'Платёж', 'commodity' => 'Товар'];
    $vatT = []; foreach (VSRC_VAT as $x) $vatT[$x[0]] = $x[0] === 1 ? 'без НДС' : $x[1];
    $items = [];
    foreach ((array)($p['items'] ?? []) as $it) {
        $q = (float)($it['quantity'] ?? 1); $pr = (int)round(((float)($it['amount']['value'] ?? 0)) * 100);
        $items[] = ['name' => mb_substr((string)($it['description'] ?? ''), 0, 128), 'qty' => rtrim(rtrim(number_format($q, 2, ',', ''), '0'), ','), 'price_kop' => $pr, 'sum_kop' => (int)round($pr * $q),
            'vat_t' => $vatT[(int)($it['vat_code'] ?? 1)] ?? ('код ' . (int)($it['vat_code'] ?? 0)), 'mode_t' => $MODE[$it['payment_mode'] ?? ''] ?? (string)($it['payment_mode'] ?? ''), 'subject_t' => $SUBJ[$it['payment_subject'] ?? ''] ?? (string)($it['payment_subject'] ?? '')];
    }
    $pdo = vsrcDb(); $links = []; $acts = [];
    if ($r['rc_base_id']) $links[] = ['t' => 'Чек прихода № ' . (int)$r['rc_base_id'], 'sub' => 'основание', 'rec' => (int)$r['rc_base_id']];
    $ch = $pdo->prepare('SELECT id, kind, amount_kop FROM vs_receipts WHERE rc_base_id = ? OR (? <> \'\' AND yk_payment_id = ? AND id <> ?) ORDER BY id'); $ch->execute([$id, (string)$r['yk_payment_id'], (string)$r['yk_payment_id'], $id]);
    $refunded = 0;
    foreach ($ch->fetchAll(PDO::FETCH_ASSOC) as $c) { $links[] = ['t' => (VSRC_KIND_T[$c['kind']] ?? $c['kind']) . ' № ' . (int)$c['id'], 'sub' => 'по этому платежу', 'rec' => (int)$c['id']]; if ($c['kind'] === 'refund') $refunded += (int)$c['amount_kop']; }
    if ($r['order_id']) $links[] = ['t' => 'Заказ № ' . (int)$r['order_id'], 'sub' => 'Платёжные системы → платёж ЮKassa', 'screen' => 'paysys'];
    if (in_array($v, ['error', 'stop', 'wait'], true)) $acts[] = 'retry';
    if ($r['kind'] !== 'refund' && $r['kind'] !== 'correction' && $v === 'fiscal' && $refunded < (int)$r['amount_kop']) $acts[] = 'refund';
    if (in_array($v, ['error', 'stop'], true)) $acts[] = 'correction';
    if ($v === 'fiscal' && $r['kind'] !== 'correction') $acts[] = 'resend';
    $hist = [];
    $lg = $pdo->prepare('SELECT created_at, text, lvl FROM vs_rc_log WHERE receipt_id = ? ORDER BY id LIMIT 60'); $lg->execute([$id]);
    $hist[] = ['at' => vsrcMsk($r['created_at']), 't' => 'Чек создан (данные переданы в ЮKassa)', 'st' => ['on', 'готово']];
    foreach ($lg->fetchAll(PDO::FETCH_ASSOC) as $x) $hist[] = ['at' => vsrcMsk($x['created_at']), 't' => $x['text'], 'st' => [$x['lvl'] === 'bad' ? 'bad' : ($x['lvl'] === 'warn' ? 'wait' : 'on'), $x['lvl'] === 'bad' ? 'ошибка' : ($x['lvl'] === 'warn' ? 'внимание' : 'готово')]];
    $facts = [['Дата и время (МСК)', vsrcMsk($r['created_at'])], ['Вид чека', (VSRC_KIND_T[$r['kind']] ?? $r['kind']) . ($r['kind'] === 'refund' ? ' (признак расчёта «возврат прихода»)' : ' (признак расчёта «приход»)')],
        ['Сумма в чеке', number_format((int)$r['amount_kop'] / 100, 2, ',', ' ') . ' ₽'], ['Чек уходит', vsrcContactMask($p)], ['Платёж ЮKassa', (string)$r['yk_payment_id']], ['Заказ', $r['order_id'] ? (string)$r['order_id'] : ($r['topup_id'] ? 'пополнение № ' . (int)$r['topup_id'] : '—')],
        ['Касса', VSRC_PROVIDERS[$r['rc_provider'] ?: vsrcMeta('provider')]['t'] ?? '—'], ['Система налогообложения', 'УСН «доходы»'], ['Попыток отправки', (string)(int)$r['attempts']]];
    if ($r['rc_err'] !== '') $facts[] = ['Последняя ошибка кассы', (string)$r['rc_err']];
    if ($r['rc_reason'] !== '') $facts[] = ['Причина (ручной чек)', (string)$r['rc_reason']];
    if ((int)$r['rc_test'] === 1) $facts[] = ['Тест', 'чек тестовой кассы — в отчёты и КУДиР не идёт'];
    return ['id' => (int)$r['id'], 'kind' => vsrcKindGroup($r['kind']), 'kind_t' => VSRC_KIND_T[$r['kind']] ?? $r['kind'], 'status' => $v, 'amount_kop' => (int)$r['amount_kop'],
        'bonus_kop' => $r['kind'] !== 'refund' ? (int)$r['paid_bonus_kop'] : 0, 'refund_left_kop' => max(0, (int)$r['amount_kop'] - $refunded), 'facts' => $facts, 'items' => $items,
        'fiscal' => $fz ? ['fd' => (string)($fz['fd'] ?? ''), 'fp' => (string)($fz['fp'] ?? ''), 'fn' => (string)($fz['fn'] ?? ''), 'at' => vsrcMsk($r['fiscal_at']), 'provider_t' => VSRC_PROVIDERS[$r['rc_provider']]['t'] ?? ''] : null,
        'history' => $hist, 'links' => $links, 'actions' => $acts,
        'alert' => $v === 'stop' ? ['bad', 'Бот повторял сутки и не смог. Если касса уже работает — «Повторить»; если чек опоздал больше чем на сутки — правильнее «Чек коррекции».'] : null];
}

/* ---------------- действия с чеком ---------------- */
function vsrcRetry(array $A, int $id): array
{
    $r = vsrcRow($id);
    if ($r['status'] === 'succeeded') vslErr(409, 'DONE', 'Чек уже фискализирован');
    vsrcDb()->prepare("UPDATE vs_receipts SET status = 'queued', rc_stop = 0, rc_next_at = UTC_TIMESTAMP(), rc_err = '' WHERE id = ? AND status <> 'succeeded'")->execute([$id]);
    vsrcLog($id, 'manual', 'info', 'Повтор вручную (' . (VSDASH_ROLE_T[$A['role']] ?? $A['role']) . ')');
    $res = vsrcProcessOne($id, true);
    vsdFinChange($A, 'fin_receipts', 'Чек № ' . $id . ': повтор отправки');
    return ['ok' => true, 'msg' => $res === 'succeeded' ? 'Касса выдала номер ФД — чек фискализирован' : 'Чек отправлен в кассу повторно — статус обновится через пару минут'];
}
function vsrcRetryAll(array $A): array
{
    $st = vsrcDb()->prepare("UPDATE vs_receipts SET status = 'queued', rc_stop = 0, rc_next_at = UTC_TIMESTAMP(), rc_err = '' WHERE status = 'failed' AND created_at >= UTC_TIMESTAMP() - INTERVAL 30 DAY");
    $st->execute(); $n = $st->rowCount();
    vsrcLog(null, 'manual', 'info', 'Повтор всех ошибок: ' . $n . ' шт.'); vsdFinChange($A, 'fin_receipts', 'Чеки: повтор всех ошибок (' . $n . ')');
    return ['ok' => true, 'queued' => $n];
}
/** Ручной чек возврата прихода (деньги уже вернули мимо сайта). Код из письма — обязателен. */
function vsrcRefundReceipt(array $A, int $id, int $kop, string $reason, string $ykRefundId = ''): array
{
    vsdConfirm($A, 'Чек возврата по чеку № ' . $id);
    if ($ykRefundId !== '' && !preg_match('/^[A-Za-z0-9\-]{8,64}$/', $ykRefundId)) vslErr(422, 'BAD_REFUND_ID', 'Номер возврата ЮKassa — как в кабинете ЮKassa');
    $r = vsrcRow($id); $card = vsrcViewCard($id);
    if (!in_array('refund', $card['actions'], true)) vslErr(409, 'NOT_ALLOWED', 'Для этого чека чек возврата не нужен');
    if ($kop <= 0 || $kop > $card['refund_left_kop']) vslErr(422, 'BAD_SUM', 'Сумма — от 0,01 ₽ до ' . number_format($card['refund_left_kop'] / 100, 2, ',', ' ') . ' ₽');
    if (mb_strlen($reason) < 5) vslErr(422, 'NO_REASON', 'Напишите причину');
    $p = json_decode((string)$r['payload'], true) ?: [];
    $items = (array)($p['items'] ?? []);
    if (count($items) === 1) $items[0]['amount']['value'] = number_format($kop / 100, 2, '.', '');            // один предмет — та же позиция на сумму возврата
    elseif ($kop !== (int)$r['amount_kop']) vslErr(422, 'PARTIAL_MULTI', 'Частичный возврат по чеку с несколькими позициями — через кассу 26 (возврат по позициям)');
    $pl = ['type' => 'refund', 'payment_id' => (string)$r['yk_payment_id'], 'customer' => $p['customer'] ?? [], 'items' => $items, 'tax_system_code' => $p['tax_system_code'] ?? 2,
           'settlements' => [['type' => 'cashless', 'amount' => ['value' => number_format($kop / 100, 2, '.', ''), 'currency' => 'RUB']]]];
    /* АУДИТ-3 (прошлый О16): остаток к возврату — под блокировкой чека прихода; ключ повтора НЕ зависит от причины:
       по номеру возврата ЮKassa (payment_id + refund_id), а без него — по уже возвращённой сумме (двойной клик / два окна = один чек). */
    $pdo = vsrcDb(); $pdo->beginTransaction();
    try {
        $lk = $pdo->prepare('SELECT amount_kop, yk_payment_id FROM vs_receipts WHERE id = ? FOR UPDATE'); $lk->execute([$id]); $base = $lk->fetch(PDO::FETCH_ASSOC);
        $sm = $pdo->prepare("SELECT COALESCE(SUM(amount_kop),0) FROM vs_receipts WHERE kind = 'refund' AND (rc_base_id = ? OR (yk_payment_id = ? AND ? <> '')) AND NOT (status = 'failed' AND rc_stop = 1 AND rc_err = 'CANCELED_BY_STAFF')");
        $sm->execute([$id, (string)$base['yk_payment_id'], (string)$base['yk_payment_id']]); $done = (int)$sm->fetchColumn();
        if ($kop > (int)$base['amount_kop'] - $done) { $pdo->rollBack(); vslErr(409, 'OVER_REFUND', 'Больше оплаченного: можно ещё ' . number_format(max(0, (int)$base['amount_kop'] - $done) / 100, 2, ',', ' ') . ' ₽'); }
        $idem = $ykRefundId !== '' ? 'rc70:refund:' . $base['yk_payment_id'] . ':' . $ykRefundId : 'rc70:refund:' . $id . ':after' . $done . ':' . $kop;
        $pdo->prepare("INSERT IGNORE INTO vs_receipts (user_id, kind, order_id, topup_id, amount_kop, yk_payment_id, yk_refund_id, payload, status, attempts, idem_key, created_at, rc_provider, rc_base_id, rc_reason, rc_by, rc_next_at, rc_test)
            VALUES (?, 'refund', ?, ?, ?, ?, ?, ?, 'queued', 0, ?, UTC_TIMESTAMP(), ?, ?, ?, ?, UTC_TIMESTAMP(), ?)")
            ->execute([(int)$r['user_id'], $r['order_id'], $r['topup_id'], $kop, $r['yk_payment_id'], $ykRefundId !== '' ? $ykRefundId : null, json_encode($pl, JSON_UNESCAPED_UNICODE), $idem, vsrcMeta('provider'), $id, mb_substr($reason, 0, 300), $A['id'], (int)$r['rc_test']]);
        $nid = (int)$pdo->lastInsertId();
        if (!$nid) { $s = $pdo->prepare('SELECT id FROM vs_receipts WHERE idem_key = ?'); $s->execute([$idem]); $nid = (int)$s->fetchColumn(); }
        $pdo->commit();
    } catch (Throwable $e) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $e; }
    vsrcLog($nid, 'manual', 'info', 'Чек возврата вручную по чеку № ' . $id); vsrcProcessOne($nid, true);
    vsdFinChange($A, 'fin_receipts', 'Чек возврата № ' . $nid . ' по чеку № ' . $id . ' на ' . number_format($kop / 100, 2, ',', ' ') . ' ₽', null, ['reason' => mb_substr($reason, 0, 120)]);
    return ['ok' => true, 'id' => $nid];
}
/** Чек коррекции: через ЮKassa недоступен → задача Бухгалтеру (manual) + запись строки 'correction' со ссылкой на основание. */
function vsrcCorrection(array $A, int $id, array $in): array
{
    vsdConfirm($A, 'Чек коррекции по чеку № ' . $id);
    $r = vsrcRow($id); $reason = vslText($in['reason'] ?? '', 300, true);
    if (mb_strlen($reason) < 10) vslErr(422, 'NO_REASON', 'Опишите, что исправляем (от 10 символов)');
    $type = ($in['type'] ?? '') === 'refund' ? 'refund' : 'income'; $base = ($in['base'] ?? '') === 'order' ? 'order' : 'self'; $doc = vslText($in['doc'] ?? '', 40);
    $pl = ['correction' => ['type' => $type, 'base' => $base, 'doc' => $doc, 'of_receipt' => $id, 'date' => vsrcMsk($r['created_at'], 'Y-m-d')], 'items' => (json_decode((string)$r['payload'], true) ?: [])['items'] ?? []];
    $prov = vsrcProvider(); $res = $prov->correction($pl, 'rc70:corr:' . $id);
    $idem = 'rc70:corr:' . $id . ':' . $type;
    vsrcDb()->prepare("INSERT IGNORE INTO vs_receipts (user_id, kind, order_id, topup_id, amount_kop, yk_payment_id, payload, status, attempts, idem_key, created_at, rc_provider, rc_base_id, rc_reason, rc_by, rc_test)
        VALUES (?, 'correction', ?, ?, ?, ?, ?, ?, 0, ?, UTC_TIMESTAMP(), ?, ?, ?, ?, ?)")
        ->execute([(int)$r['user_id'], $r['order_id'], $r['topup_id'], (int)$r['amount_kop'], $r['yk_payment_id'], json_encode($pl, JSON_UNESCAPED_UNICODE), !empty($res['manual']) ? 'queued' : 'sent', $idem, $prov->code(), $id, $reason, $A['id'], (int)$r['rc_test']]);
    vsrcDb()->prepare("UPDATE vs_receipts SET rc_stop = 0, rc_next_at = NULL, rc_err = 'CORRECTED' WHERE id = ?")->execute([$id]);
    vsrcLog($id, 'manual', 'warn', !empty($res['manual']) ? 'Чек коррекции: через ЮKassa недоступен — пробить в кабинете кассы, вписать ФД' : 'Чек коррекции отправлен');
    vsdFinChange($A, 'fin_receipts', 'Чек коррекции по чеку № ' . $id . ' (' . ($base === 'self' ? 'самостоятельно' : 'по предписанию') . ')');
    if (!empty($res['manual'])) vsrcAlert('rc.stuck', 'rc:corr:' . $id, ['n' => 1, 'err' => 'нужно пробить чек коррекции в кабинете кассы']);
    return ['ok' => true, 'manual' => !empty($res['manual'])];
}
function vsrcResend(array $A, int $id): array
{
    $r = vsrcRow($id); if ($r['status'] !== 'succeeded') vslErr(409, 'NOT_READY', 'Чек ещё не фискализирован');
    vslRate('rc_resend', $A['id'], 20, 3600);
    $ok = function_exists('vslrSendCopy') ? vslrSendCopy((int)$r['user_id'], $r) : false;                  // общий отправитель ЛК «Чеки» (12)
    if (!$ok) vslErr(409, 'NO_CHANNEL', 'Отправка копии подключится вместе с ЛК «Чеки» (пакет 12, шаблон receipt_copy)');
    vsrcLog($id, 'manual', 'info', 'Копия чека покупателю'); vsdOA($A, 'fin_receipts', 'send', 'Копия чека № ' . $id . ' покупателю');
    return ['ok' => true, 'to' => vsrcContactMask(json_decode((string)$r['payload'], true) ?: [])];
}

/* ---------------- бот «Кассир»: одна запись ---------------- */
/** Проверить/отправить один чек. Возвращает новый статус ТЗ (queued|sent|succeeded|failed). */
function vsrcProcessOne(int $id, bool $manual = false): string
{
    $pdo = vsrcDb(); $r = vsrcRow($id);
    if ($r['status'] === 'succeeded') return 'succeeded';
    if ($r['kind'] === 'correction') return (string)$r['status'];                                     // коррекцию закрывает человек (вписывает ФД)
    if (($r['rc_route'] ?? 'board') === 'shop') { try { return vsrcShopProcess($r); } catch (VsRcNotReady $e) { vsrcFail($r, $e->codeShort, $manual); return 'failed'; } }   // v2: магазин — облачная касса напрямую
    try { $prov = vsrcProvider(); } catch (VsRcNotReady $e) { vsrcFail($r, $e->codeShort, $manual); return 'failed'; }
    $res = null;
    if ($r['yk_payment_id'] && $prov->receiptWithPayment()) {
        $st = $prov->statusByPayment((string)$r['yk_payment_id']);
        $want = $r['kind'] === 'refund' ? 'refund' : 'payment';
        foreach ($st['receipts'] as $x) if ($x['type'] === $want && ($r['yk_receipt_id'] ? $x['id'] === $r['yk_receipt_id'] : $x['amount_kop'] === (int)$r['amount_kop'])) { $res = ['state' => $x['status'], 'id' => $x['id'], 'fiscal' => $x['fiscal'], 'err' => '']; break; }
        if (!$res && $st['err'] !== '') $res = ['state' => 'error', 'id' => '', 'fiscal' => null, 'err' => $st['err']];
    }
    $age = time() - strtotime($r['created_at'] . ' UTC');
    if (!$res || $res['state'] === 'canceled' || ($res['state'] === 'none' && $age > 600)) {               // чека у ЮKassa нет / отменён → отдельный чек (сценарий «сначала платёж, потом чек»)
        if ($r['kind'] === 'refund' && vsrcMeta('bot_refund', '1') !== '1' && !$manual && !$r['rc_by']) { vsrcLog($id, 'refund', 'warn', 'Чек возврата не выдан: выключатель «Чек возврата автоматически» выключен'); return (string)$r['status']; }
        $p = json_decode((string)$r['payload'], true) ?: [];
        $p['type'] = $r['kind'] === 'refund' ? 'refund' : 'payment'; $p['payment_id'] = (string)$r['yk_payment_id']; if ($r['yk_refund_id']) $p['refund_id'] = (string)$r['yk_refund_id'];
        $res = $prov->send($p, (string)$r['idem_key']);
    }
    $pdo->prepare('UPDATE vs_receipts SET attempts = LEAST(attempts + 1, 250), rc_checked_at = UTC_TIMESTAMP(), rc_provider = ? WHERE id = ?')->execute([$prov->code(), $id]);
    if (($res['state'] ?? '') === 'succeeded') {
        $f = $res['fiscal'] ?? null;
        $pdo->prepare("UPDATE vs_receipts SET status = 'succeeded', yk_receipt_id = COALESCE(NULLIF(?, ''), yk_receipt_id), fiscal = ?, fiscal_at = UTC_TIMESTAMP(), rc_next_at = NULL, rc_err = '', rc_stop = 0 WHERE id = ?")
            ->execute([(string)($res['id'] ?? ''), $f ? json_encode(['fn' => $f['fn'], 'fd' => $f['fd'], 'fp' => $f['fp'], 'at' => $f['at']]) : null, $id]);
        vsrcLog($id, 'fiscal', 'ok', 'Чек зарегистрирован' . ($f ? ', ФД ' . preg_replace('/\D/', '', $f['fd']) : ''));
        return 'succeeded';
    }
    if (($res['state'] ?? '') === 'pending') {
        $pdo->prepare("UPDATE vs_receipts SET status = 'sent', yk_receipt_id = COALESCE(NULLIF(?, ''), yk_receipt_id), rc_next_at = UTC_TIMESTAMP() + INTERVAL 3 MINUTE, rc_err = '' WHERE id = ?")->execute([(string)($res['id'] ?? ''), $id]);
        if ($age > VSRC_PENDING_ALERT_MIN * 60) vsrcAlert('rc.no_receipt', 'rc:pend:' . $id, ['order' => (string)($r['order_id'] ?? ''), 'what' => 'чек № ' . $id . ' ждёт кассу', 'err' => 'pending']);
        if ($age > 3 * 86400) vsrcFail($r, 'PENDING_3D', $manual, true);                                    // ЮKassa: pending > 3 дней — в поддержку
        return 'sent';
    }
    vsrcFail($r, (string)($res['err'] ?? 'UNKNOWN'), $manual);
    return 'failed';
}
function vsrcFail(array $r, string $err, bool $manual, bool $forceStop = false): void
{
    $id = (int)$r['id']; $n = (int)$r['attempts'] + 1; $age = time() - strtotime($r['created_at'] . ' UTC');
    $stop = $forceStop || $age > VSRC_STOP_H * 3600 || vsrcMeta('bot_retry', '1') !== '1' || in_array($err, ['NO_CONTACT', 'BAD_ID', 'DIRECT_NOT_READY', 'NO_PROVIDER'], true);
    $base = 60 * VSRC_RETRY_MIN[min($n - 1, count(VSRC_RETRY_MIN) - 1)]; $next = $stop ? null : gmdate('Y-m-d H:i:s', time() + $base + random_int(0, intdiv($base, 5)));   // экспонента + разброс, чтобы не бить кассу пачкой
    vsrcDb()->prepare("UPDATE vs_receipts SET status = 'failed', rc_err = ?, rc_stop = ?, rc_next_at = ? WHERE id = ? AND status <> 'succeeded'")->execute([substr($err, 0, 40), $stop ? 1 : 0, $next, $id]);
    vsrcLog($id, $stop ? 'stop' : 'retry', $stop ? 'bad' : 'warn', 'Касса не приняла (' . substr($err, 0, 40) . ')' . ($stop ? ' — нужен человек' : ', повтор в ' . vsrcMsk($next, 'H:i')));
    if ($stop) vsrcAlert('rc.stuck', 'rc:stop:' . $id, ['n' => 1, 'err' => substr($err, 0, 40), 'order' => (string)($r['order_id'] ?? '')]);
    elseif ($age > VSRC_PENDING_ALERT_MIN * 60) vsrcAlert('rc.no_receipt', 'rc:fail:' . $id, ['order' => (string)($r['order_id'] ?? ''), 'what' => 'чек № ' . $id, 'err' => substr($err, 0, 40)]);
}

/* ---------------- бот «Кассир»: полный проход (cron каждые 5 минут) ---------------- */
function vsrcBotRun(bool $manual = false): array
{
    $pdo = vsrcDb(); $out = ['checked' => 0, 'fiscal' => 0, 'failed' => 0, 'refund' => 0, 'missing' => 0, 'recon' => null];
    $lk = $pdo->query("SELECT GET_LOCK('vs_rc_cashier', 0)")->fetchColumn();
    if ((string)$lk !== '1') return $out + ['busy' => true];
    try {
        if (vsrcMeta('bot_on', '1') !== '1') { vsrcMetaPut('last_run', gmdate('Y-m-d H:i:s')); return $out + ['off' => true]; }
        $mode = vsrcMeta('mode', 'off'); $live = vsrcPayLive();
        /* 1. сторож кассы (не выключается) */
        if ($live && ($mode !== 'live' || vsrcMeta('bot_issue', '1') !== '1'))
            vsrcAlert('rc.kassa_off', 'rc:off:' . gmdate('YmdH'), ['what' => $mode === 'live' ? 'выдача чеков выключена' : ($mode === 'test' ? 'тест' : 'не подключено'), 'minutes' => 0]);
        if (vsrcMeta('bot_issue', '1') === '1' && ($mode !== 'off' || vsrcMeta('shop_mode', 'off') !== 'off')) {
            /* 2. оплаты без строки чека (ReceiptBuilder должен был записать её при создании платежа) */
            $q = $pdo->query("SELECT o.id, o.yk_payment_id FROM vs_orders o LEFT JOIN vs_receipts r ON r.yk_payment_id = o.yk_payment_id AND r.kind <> 'refund'
                WHERE o.paid_money_kop > 0 AND o.status IN ('paid','active','refunded') AND o.yk_payment_id IS NOT NULL AND o.yk_payment_id NOT LIKE '%:%'
                  AND o.updated_at >= UTC_TIMESTAMP() - INTERVAL 3 DAY AND r.id IS NULL LIMIT 100");                       // АДАПТЕР: колонка времени оплаты (paid_at / updated_at)
            foreach ($q->fetchAll(PDO::FETCH_ASSOC) as $o) {
                $out['missing']++;
                if (class_exists('ReceiptBuilder') && method_exists('ReceiptBuilder', 'record')) { ReceiptBuilder::record((int)$o['id']); vsrcLog(null, 'check', 'warn', 'Оплата заказа № ' . (int)$o['id'] . ' была без строки чека — чек создан'); }
                else vsrcAlert('rc.no_receipt', 'rc:miss:' . (int)$o['id'], ['order' => (string)$o['id'], 'what' => 'нет строки в журнале чеков', 'err' => 'NO_ROW']);
            }
            /* 3. возвраты без чека возврата (vs_yk_events refund.succeeded) */
            $q = $pdo->query("SELECT e.object_id FROM vs_yk_events e LEFT JOIN vs_receipts r ON r.yk_refund_id = e.object_id WHERE e.event = 'refund.succeeded' AND e.received_at >= UTC_TIMESTAMP() - INTERVAL 3 DAY AND r.id IS NULL LIMIT 100");
            foreach ($q->fetchAll(PDO::FETCH_COLUMN) as $rid) {
                $out['refund']++;
                if (vsrcMeta('bot_refund', '1') === '1' && class_exists('ReceiptBuilder') && method_exists('ReceiptBuilder', 'recordRefund')) { ReceiptBuilder::recordRefund((string)$rid); vsrcLog(null, 'refund', 'ok', 'Возврат без чека — чек возврата создан'); }
                else vsrcAlert('rc.no_receipt', 'rc:ref:' . substr(preg_replace('/[^a-f0-9\-]/', '', (string)$rid), 0, 36), ['what' => 'возврат без чека возврата', 'err' => 'NO_REFUND_RECEIPT']);
            }
            /* 4. очередь: queued / sent / failed с подошедшим временем */
            $q = $pdo->query("SELECT id FROM vs_receipts WHERE status IN ('queued','sent','failed') AND rc_stop = 0 AND kind <> 'correction' AND (rc_next_at IS NULL OR rc_next_at <= UTC_TIMESTAMP())
                AND created_at >= UTC_TIMESTAMP() - INTERVAL 4 DAY ORDER BY id LIMIT 200");
            foreach ($q->fetchAll(PDO::FETCH_COLUMN) as $id) {
                $out['checked']++; $s = vsrcProcessOne((int)$id);
                if ($s === 'succeeded') $out['fiscal']++; elseif ($s === 'failed') $out['failed']++;
            }
        }
        /* 4б. v2: события от платёжных ботов (доска 26/60, магазин 55, Путешествия 72) — один исполнитель; магазин работает и при выключенной кассе доски */
        if (vsrcMeta('bot_issue', '1') === '1') $out += vsrcEventsRun();
        /* 5. сверка за вчера — 07:20 МСК, один раз в сутки */
        $mskH = (int)gmdate('Hi', time() + 3 * 3600); $yday = gmdate('Y-m-d', time() + 3 * 3600 - 86400);
        if (vsrcMeta('bot_recon', '1') === '1' && $mskH >= 720 && vsrcMeta('last_recon_day') !== $yday) { $out['recon'] = vsrcRecon($yday); vsrcMetaPut('last_recon_day', $yday); }
        /* 6. сроки ФН / ОФД и порог НДС — 09:00 МСК, раз в сутки */
        $today = gmdate('Y-m-d', time() + 3 * 3600);
        if (vsrcMeta('bot_remind', '1') === '1' && $mskH >= 900 && vsrcMeta('last_remind_day') !== $today) { vsrcRemind(); vsrcMetaPut('last_remind_day', $today); }
        vsrcMetaPut('last_run', gmdate('Y-m-d H:i:s'));
        if ($out['checked'] || $out['missing'] || $out['refund'] || $manual) vsrcLog(null, 'run', $out['failed'] ? 'warn' : 'ok', 'Проход: проверено ' . $out['checked'] . ', зарегистрировано ' . $out['fiscal'] . ', ошибок ' . $out['failed'] . ($out['missing'] ? ', оплат без строки ' . $out['missing'] : '') . ($out['refund'] ? ', возвратов без чека ' . $out['refund'] : ''));
        return $out;
    } finally { $pdo->query("SELECT RELEASE_LOCK('vs_rc_cashier')"); }
}
function vsrcRemind(): void
{
    foreach ([['kkt_fn_until', 'fn'], ['kkt_ofd_until', 'ofd']] as [$k, $w]) {
        $u = vsrcMeta($k); if ($u === '') continue;
        $d = (int)floor((strtotime($u . ' UTC') - time()) / 86400);
        $code = $w === 'fn' ? ($d <= 7 ? 'rc.fn_7' : 'rc.fn_30') : 'rc.ofd_30';
        foreach ([30, 7, 3, 1, 0] as $at) if ($d === $at || ($at === 0 && $d < 0)) { vsrcAlert($code, 'rc:' . $w . ':' . $u . ':' . $at, ['days' => (string)max(0, $d), 'time' => gmdate('d.m.Y', strtotime($u . ' UTC'))]); vsrcLog(null, 'remind', $d <= 7 ? 'bad' : 'warn', ($w === 'fn' ? 'Срок ФН' : 'Оплата ОФД') . ': осталось ' . max(0, $d) . ' дн.'); }
    }
    $v = vsrcVatYtd();
    foreach ([90, 80] as $p) if ($v['pct'] >= $p) { vsrcAlert('rc.vat_threshold', 'rc:vat:' . gmdate('Y') . ':' . $p, ['pct' => (string)$v['pct'], 'what' => number_format($v['ytd_kop'] / 100, 0, ',', ' ') . ' ₽', 'level' => $p >= 90 ? 'alarm' : 'warn']); break; }
}
/** Сверка дня (МСК): оплаты и возвраты ЮKassa ↔ чеки. Источник — списки ЮKassa; если недоступны — база (vs_orders / vs_yk_events). */
function vsrcRecon(string $day): array
{
    $pdo = vsrcDb(); [$a, $b] = vsrcDayUtc($day); $src = 'api'; $test = vsrcMeta('mode') !== 'live';
    try { $L = vsrcProvider()->dayLists($a, $b); } catch (VsRcNotReady $e) { $L = ['ok' => false]; }
    if (empty($L['ok'])) {
        $src = 'db';
        $s = $pdo->prepare("SELECT yk_payment_id, paid_money_kop FROM vs_orders WHERE paid_money_kop > 0 AND yk_payment_id IS NOT NULL AND yk_payment_id NOT LIKE '%:%' AND status IN ('paid','active','refunded') AND updated_at >= ? AND updated_at < ?");   // АДАПТЕР: paid_at
        $s->execute([$a, $b]); $L['payments'] = array_map(fn($x) => [(string)$x[0], (int)$x[1], false], $s->fetchAll(PDO::FETCH_NUM));
        $s = $pdo->prepare("SELECT yk_payment_id, amount_kop FROM vs_wallet_topups WHERE status = 'succeeded' AND yk_payment_id IS NOT NULL AND created_at >= ? AND created_at < ?");
        $s->execute([$a, $b]); foreach ($s->fetchAll(PDO::FETCH_NUM) as $x) $L['payments'][] = [(string)$x[0], (int)$x[1], false];
        $L['refunds'] = [];                                                                               // возвраты без API ЮKassa сверить нельзя — только из списка ЮKassa
    }
    $pay = []; foreach ($L['payments'] as $x) if (!$x[2] || $test) $pay[$x[0]] = ($pay[$x[0]] ?? 0) + $x[1];
    $ref = []; foreach ($L['refunds'] ?? [] as $x) $ref[$x[0]] = [$x[1], $x[2]];
    $rc = []; $rref = []; $rcKop = 0; $rrefKop = 0; $recOf = [];
    if ($pay) {
        $in = implode(',', array_fill(0, count($pay), '?'));
        $s = $pdo->prepare("SELECT id, yk_payment_id, kind, amount_kop, yk_refund_id FROM vs_receipts WHERE status = 'succeeded' AND kind <> 'correction' AND yk_payment_id IN ($in)");
        $s->execute(array_keys($pay));
        foreach ($s->fetchAll(PDO::FETCH_ASSOC) as $r) {
            if ($r['kind'] === 'refund') { if ($r['yk_refund_id']) $rref[$r['yk_refund_id']] = (int)$r['amount_kop']; }
            else { $rc[$r['yk_payment_id']] = ($rc[$r['yk_payment_id']] ?? 0) + (int)$r['amount_kop']; $recOf[$r['yk_payment_id']] = (int)$r['id']; }
        }
    }
    if ($ref) {
        $in = implode(',', array_fill(0, count($ref), '?'));
        $s = $pdo->prepare("SELECT yk_refund_id, amount_kop FROM vs_receipts WHERE status = 'succeeded' AND kind = 'refund' AND yk_refund_id IN ($in)"); $s->execute(array_keys($ref));
        foreach ($s->fetchAll(PDO::FETCH_NUM) as $x) $rref[(string)$x[0]] = (int)$x[1];
    }
    $diffs = [];
    foreach ($pay as $pid => $kop) {
        $have = $rc[$pid] ?? null; if ($have !== null) $rcKop += $have;
        if ($have === null) $diffs[] = ['t' => 'Оплата есть, чека прихода нет', 'payment' => $pid, 'amount_kop' => $kop, 'rec' => null, 'fix' => true];
        elseif ($have !== $kop) $diffs[] = ['t' => 'Сумма чека (' . number_format($have / 100, 2, ',', ' ') . ' ₽) ≠ сумме оплаты', 'payment' => $pid, 'amount_kop' => abs($kop - $have), 'rec' => $recOf[$pid] ?? null, 'fix' => false];
    }
    foreach ($ref as $rid => [$pid, $kop]) {
        $have = $rref[$rid] ?? null; if ($have !== null) $rrefKop += $have;
        if ($have === null) $diffs[] = ['t' => 'Возврат есть, чека возврата нет', 'payment' => $pid, 'amount_kop' => $kop, 'rec' => $recOf[$pid] ?? null, 'fix' => false];
    }
    /* v2: четыре стороны — банк (ЮKassa) ↔ чеки ↔ заказы сайта ↔ КУДиР (+ магазин 55: оплаты банка номинального счёта ↔ агентские чеки) */
    $q1 = function (string $sql, array $p) use ($pdo) { $s = $pdo->prepare($sql); $s->execute($p); return $s->fetch(PDO::FETCH_NUM) ?: [0, 0]; };
    [$ordCnt, $ordKop] = $q1("SELECT COUNT(*), COALESCE(SUM(paid_money_kop),0) FROM vs_orders WHERE paid_money_kop > 0 AND status IN ('paid','active','refunded') AND yk_payment_id NOT LIKE '%:%' AND updated_at >= ? AND updated_at < ?", [$a, $b]);   // АДАПТЕР: paid_at
    [$kud] = $q1("SELECT COALESCE(SUM(CASE WHEN kind IN ('full_payment','advance') THEN amount_kop WHEN kind = 'refund' THEN -amount_kop END),0) FROM vs_receipts WHERE status = 'succeeded' AND rc_test = 0 AND created_at >= ? AND created_at < ?", [$a, $b]);
    $shopCnt = 0; $shopKop = 0;
    try { [$shopCnt, $shopKop] = $q1("SELECT COUNT(*), COALESCE(SUM(goods_kop + delivery_kop),0) FROM vs_shopm_orders WHERE status NOT IN ('wait_pay','canceled') AND updated_at >= ? AND updated_at < ?", [$a, $b]);
          [$noRc] = $q1("SELECT COUNT(*) FROM vs_shopm_orders WHERE receipt_id IS NULL AND status NOT IN ('wait_pay','canceled') AND updated_at >= ? AND updated_at < ?", [$a, $b]);
          if ((int)$noRc) $diffs[] = ['t' => 'Магазин: оплат без агентского чека — ' . (int)$noRc, 'payment' => 'shop', 'amount_kop' => 0, 'rec' => null, 'fix' => false]; }
    catch (PDOException $e) { /* магазин 55 ещё не установлен */ }
    if ($src === 'api' && (int)$ordCnt !== count($pay)) $diffs[] = ['t' => 'Заказов сайта ' . (int)$ordCnt . ', оплат в ЮKassa ' . count($pay) . ' (пополнения кошелька считаются в ЮKassa отдельно — проверить)', 'payment' => '—', 'amount_kop' => abs((int)$ordKop - array_sum($pay)), 'rec' => null, 'fix' => false];
    $diffs = array_slice($diffs, 0, 500);
    $pdo->prepare('REPLACE INTO vs_rc_recon (day, pay_cnt, pay_kop, rc_cnt, rc_kop, ref_cnt, ref_kop, rref_cnt, rref_kop, ord_cnt, ord_kop, kudir_kop, shop_cnt, shop_kop, diff_cnt, diffs, src, built_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,UTC_TIMESTAMP())')
        ->execute([$day, count($pay), array_sum($pay), count($rc), $rcKop, count($ref), array_sum(array_column(array_values($ref), 1)), count($rref), $rrefKop, (int)$ordCnt, (int)$ordKop, (int)$kud, (int)$shopCnt, (int)$shopKop, count($diffs), json_encode($diffs, JSON_UNESCAPED_UNICODE), $src]);
    $dt = gmdate('d.m.Y', strtotime($day . ' UTC'));
    vsrcLog(null, 'recon', $diffs ? 'bad' : 'ok', 'Сверка за ' . $dt . ': оплат ' . count($pay) . ', чеков ' . count($rc) . ($diffs ? ' — расхождений ' . count($diffs) : ' — всё совпало') . ($src === 'db' ? ' (ЮKassa недоступна — сверено по базе)' : ''));
    if ($diffs) vsrcAlert('rc.recon_diff', 'rc:recon:' . $day, ['what' => $dt, 'n' => (string)count($diffs), 'err' => $src === 'db' ? 'сверено по базе сайта' : '']);
    return ['ok' => !$diffs, 'day_t' => $dt, 'diff_cnt' => count($diffs)];
}
function vsrcReconList(int $days): array
{
    $st = vsrcDb()->prepare('SELECT * FROM vs_rc_recon WHERE day >= ? ORDER BY day DESC'); $st->execute([gmdate('Y-m-d', time() + 3 * 3600 - $days * 86400)]);
    $out = [];
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) $out[] = ['day' => $r['day'], 'day_t' => gmdate('d.m.Y', strtotime($r['day'] . ' UTC')), 'pay_cnt' => (int)$r['pay_cnt'], 'pay_kop' => (int)$r['pay_kop'], 'rc_cnt' => (int)$r['rc_cnt'], 'rc_kop' => (int)$r['rc_kop'],
        'ref_cnt' => (int)$r['ref_cnt'], 'ref_kop' => (int)$r['ref_kop'], 'rref_cnt' => (int)$r['rref_cnt'], 'rref_kop' => (int)$r['rref_kop'], 'ord_cnt' => (int)($r['ord_cnt'] ?? 0), 'ord_kop' => (int)($r['ord_kop'] ?? 0), 'kudir_kop' => (int)($r['kudir_kop'] ?? 0), 'shop_cnt' => (int)($r['shop_cnt'] ?? 0), 'diff_cnt' => (int)$r['diff_cnt'], 'ok' => (int)$r['diff_cnt'] === 0];
    $last = vsrcDb()->query('SELECT MAX(built_at) FROM vs_rc_recon')->fetchColumn();
    return ['days' => $out, 'last_t' => vsrcMsk($last ?: null)];
}
function vsrcReconDay(string $day): array
{
    $st = vsrcDb()->prepare('SELECT diffs FROM vs_rc_recon WHERE day = ?'); $st->execute([$day]);
    return ['day' => $day, 'diffs' => array_values(array_map(fn($x) => ['t' => (string)$x['t'], 'payment' => (string)$x['payment'], 'amount_kop' => (int)$x['amount_kop'], 'rec' => $x['rec'] ? (int)$x['rec'] : null, 'fix' => !empty($x['fix'])], (array)json_decode((string)$st->fetchColumn(), true)))];
}
/** «Выдать чек» из сверки: оплата есть в ЮKassa, строки нет → ReceiptBuilder; иначе — задача. */
function vsrcReconFix(array $A, string $day, string $pid): array
{
    if (!preg_match('/^[a-f0-9\-]{36}$/', $pid)) vslErr(422, 'BAD_ID', 'Неверный номер платежа');
    $s = vsrcDb()->prepare('SELECT id FROM vs_orders WHERE yk_payment_id = ? LIMIT 1'); $s->execute([$pid]); $oid = (int)$s->fetchColumn();
    if (!$oid || !class_exists('ReceiptBuilder') || !method_exists('ReceiptBuilder', 'record')) vslErr(409, 'MANUAL', 'Заказ по платежу не найден на сайте — пробейте чек в кабинете кассы (и чек коррекции, если опоздал)');
    $id = (int)ReceiptBuilder::record($oid); vsrcProcessOne($id, true);
    vsdFinChange($A, 'fin_receipts', 'Сверка ' . $day . ': чек по платежу ' . substr($pid, 0, 8) . '… поставлен в очередь');
    return ['ok' => true, 'id' => $id];
}

/* ---------------- отчёт и КУДиР ---------------- */
function vsrcReport(string $from, string $to): array
{
    [$a, $b] = vsrcPeriod('custom', $from, $to);
    $st = vsrcDb()->prepare("SELECT kind, COUNT(*) c, COALESCE(SUM(amount_kop),0) s FROM vs_receipts WHERE status = 'succeeded' AND rc_test = 0 AND created_at >= ? AND created_at < ? GROUP BY kind");
    $st->execute([$a, $b]); $K = []; foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) $K[$r['kind']] = [(int)$r['c'], (int)$r['s']];
    $g = fn($k) => $K[$k] ?? [0, 0];
    $sale = [$g('full_payment')[0] + $g('prepayment_offset')[0], $g('full_payment')[1] + $g('prepayment_offset')[1]]; $adv = $g('advance'); $ref = $g('refund'); $cor = $g('correction');
    $bs = vsrcDb()->prepare("SELECT COALESCE(SUM(o.paid_bonus_kop),0) FROM vs_receipts r JOIN vs_orders o ON o.id = r.order_id WHERE r.status = 'succeeded' AND r.rc_test = 0 AND r.kind IN ('full_payment','prepayment_offset') AND r.created_at >= ? AND r.created_at < ?");
    $bs->execute([$a, $b]); $bonus = (int)$bs->fetchColumn();
    $months = max(1, (int)round((strtotime($b . ' UTC') - strtotime($a . ' UTC')) / (30.4 * 86400)));
    $fee = vsrcFee($sale[0] + $adv[0] + $ref[0], $sale[1] + $adv[1], $months);
    $FM = ['pct' => vsrcMeta('fee_pct', '0') . ' % от суммы', 'per' => 'за чек', 'monthly' => 'абонплата', 'mixed' => 'абонплата + за чек', 'none' => 'нет'];
    /* Внимание: «prepayment_offset» (оплата с Кошелька = зачёт аванса) — доход уже учтён при пополнении (advance). В КУДиР идёт только приход деньгами.
       Поэтому доход = full_payment (деньгами) + advance − refund. Решение — за Бухгалтером (протокол 70, этап 0, вопрос В3). */
    $off = $g('prepayment_offset');
    $income = $g('full_payment')[1] + $adv[1] - $ref[1];
    return ['rows' => [
        ['t' => 'Приход — услуги (полный расчёт)', 'cnt' => $g('full_payment')[0], 'kop' => $g('full_payment')[1]],
        ['t' => 'Приход — аванс (пополнение кошелька)', 'cnt' => $adv[0], 'kop' => $adv[1]],
        ['t' => 'Приход — зачёт аванса (оплата с кошелька, доход уже учтён при пополнении)', 'cnt' => $off[0], 'kop' => $off[1]],
        ['t' => 'Возврат прихода', 'cnt' => $ref[0], 'kop' => $ref[1], 'minus' => true],
        ['t' => 'Коррекции', 'cnt' => $cor[0], 'kop' => $cor[1]],
        ['t' => 'Итого доход для КУДиР', 'cnt' => null, 'kop' => $income, 'bold' => true, 'q' => 'rc_kudir'],
        ['t' => 'Оплачено ВикКойнами (скидка, не доход, в чек не входит)', 'cnt' => null, 'kop' => $bonus, 'q' => 'rc_bonus'],
        ['t' => 'Комиссия поставщика чеков (' . ($FM[vsrcMeta('fee_model', 'none')] ?? '') . ')', 'cnt' => null, 'kop' => $fee, 'minus' => true, 'q' => 'rc_fee'],
        ['t' => 'Комиссия ЮKassa за приём платежей', 'cnt' => null, 'kop' => null, 'note' => 'в «Бухгалтерии» по реестру ЮKassa']],
        'kudir' => vsrcKudir($a, $b),
        'note' => 'Доход для КУДиР = приход деньгами (услуги + авансы) − возвраты. Зачёт аванса не добавляется второй раз. Комиссии ЮKassa и поставщика чеков доход не уменьшают (УСН «доходы»). ВикКойны — скидка. Дату поступления на счёт Бухгалтер сверяет с выпиской и реестром ЮKassa.'];
}
function vsrcKudir(string $a, string $b): array
{
    $st = vsrcDb()->prepare("SELECT DATE(r.created_at + INTERVAL 3 HOUR) d,
        SUM(r.kind IN ('full_payment','advance')) c_in, COALESCE(SUM(CASE WHEN r.kind IN ('full_payment','advance') THEN r.amount_kop END),0) k_in,
        SUM(r.kind = 'refund') c_out, COALESCE(SUM(CASE WHEN r.kind = 'refund' THEN r.amount_kop END),0) k_out, SUM(r.kind = 'correction') c_cor,
        COALESCE(SUM(CASE WHEN r.kind IN ('full_payment','prepayment_offset') THEN o.paid_bonus_kop END),0) k_bon
        FROM vs_receipts r LEFT JOIN vs_orders o ON o.id = r.order_id WHERE r.status = 'succeeded' AND r.rc_test = 0 AND r.created_at >= ? AND r.created_at < ? GROUP BY d ORDER BY d");
    $st->execute([$a, $b]); $out = [];
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $dt = gmdate('d.m.Y', strtotime($r['d'] . ' UTC'));
        $out[] = ['day_t' => $dt, 'doc' => 'Реестр ЮKassa за ' . $dt . ', чеки ' . (int)$r['c_in'] . ' шт.', 'what' => 'Оплата услуг сайта viksale.ru (карта/СБП через ЮKassa)' . ((int)$r['c_out'] ? ', за вычетом возвратов' : ''),
            'kop' => (int)$r['k_in'] - (int)$r['k_out'], 'in_kop' => (int)$r['k_in'], 'out_kop' => (int)$r['k_out'], 'rc_cnt' => (int)$r['c_in'], 'rref_cnt' => (int)$r['c_out'], 'corr_cnt' => (int)$r['c_cor'], 'bonus_kop' => (int)$r['k_bon']];
    }
    return $out;
}
/** CSV для Excel: «;», UTF-8 с BOM, защита от формул. */
function vsrcCsv(string $name, array $head, array $rows): void
{
    $cell = function ($v): string { $v = (string)$v; if ($v !== '' && strpbrk($v[0], "=+-@\t\r") !== false) $v = "'" . $v; return '"' . str_replace('"', '""', $v) . '"'; };
    header('Content-Type: text/csv; charset=utf-8'); header('Content-Disposition: attachment; filename="' . rawurlencode($name) . '.csv"; filename*=UTF-8\'\'' . rawurlencode($name) . '.csv');
    echo "\xEF\xBB\xBF", implode(';', array_map($cell, $head)), "\r\n";
    foreach ($rows as $r) echo implode(';', array_map($cell, $r)), "\r\n";
    exit;
}

/* ---------------- настройки ---------------- */
function vsrcSettings(array $A): array
{
    $prov = vsrcMeta('provider', ''); $keys = [];
    foreach ((VSRC_PROVIDERS['direct']['fields'] ?? []) as $f) { $v = vsrcMeta('key.direct.' . $f['k'] . '.mask'); if ($v !== '') $keys[$f['k']] = $v; }
    $left = function (string $k): string { $u = vsrcMeta($k); if ($u === '') return ''; $d = (int)floor((strtotime($u . ' UTC') - time()) / 86400); return 'Осталось ' . $d . ' дн. Напоминание — за 30 и 7 дней.'; };
    $P = []; foreach (VSRC_PROVIDERS as $c => $p) $P[] = ['code' => $c] + $p;
    $alerts = [];
    if (vsrcMeta('mode') !== 'live') $alerts[] = ['lvl' => vsrcPayLive() ? 'bad' : 'info', 'text' => 'Перед боевыми оплатами: 1) договор с АТОЛ Онлайн (касса, ФН, ОФД, регистрация); 2) кабинет ЮKassa → Настройки → Онлайн-касса → АТОЛ; 3) тестовая оплата → «фискализирован»; 4) режим «Работает». Письмом спросить ЮKassa, меняется ли ставка эквайринга без «Чеков от ЮKassa».'];
    return ['provider' => $prov, 'providers' => $P, 'mode' => vsrcMeta('mode', 'off'), 'keys' => $keys, 'prices_at' => VSRC_PRICES_AT,
        'kkt' => ['fn_owner' => vsrcMeta('kkt_fn_owner', 'provider'), 'reg_num' => vsrcMeta('kkt_reg_num'), 'fn_num' => vsrcMeta('kkt_fn_num'), 'fn_until' => vsrcMeta('kkt_fn_until'), 'ofd' => vsrcMeta('kkt_ofd'), 'ofd_until' => vsrcMeta('kkt_ofd_until'),
                  'fn_left_t' => $left('kkt_fn_until'), 'ofd_left_t' => $left('kkt_ofd_until')],
        'tax' => ['vat' => vsrcMeta('vat', 'none'), 'send' => vsrcMeta('send', 'email'), 'sno_t' => 'УСН «доходы» (код 2)', 'mode_t' => 'Полный расчёт (услуга включается сразу)', 'topup_t' => 'Аванс (пополнение кошелька)', 'subject_t' => 'Услуга', 'place' => 'https://viksale.ru',
                  'vat_help' => 'Без НДС, пока доход с начала года ≤ 20 млн ₽ (с 2026). При превышении — со следующего месяца 5 % или 7 % (решает Бухгалтер).'],
        'vat_opts' => array_map(fn($k, $v) => [$k, $v[1]], array_keys(VSRC_VAT), VSRC_VAT),
        'send_opts' => $prov === 'yookassa' ? [['email', 'Только почта (у «Чеков от ЮKassa» SMS нет)']] : [['email', 'Только почта (бесплатно)'], ['email_sms', 'Почта, а если её нет — SMS (платно)']],
        'seller' => ['name' => (function_exists('vsOwnerReq') ? vsOwnerReq()['name_full'] : ''), 'inn' => (function_exists('vsOwnerReq') ? vsOwnerReq()['inn'] : '')],   /* 19.10: из конфига (VsOwnerCfg) */                  // АДАПТЕР: из реквизитов 60 (якорь), при расхождении — тревога 60
        'fee' => ['model' => vsrcMeta('fee_model', 'none'), 'pct' => (float)vsrcMeta('fee_pct', '0'), 'monthly_kop' => (int)vsrcMeta('fee_monthly_kop', '0'), 'per_kop' => (int)vsrcMeta('fee_per_kop', '0')], 'alerts' => $alerts,
        'shop' => vsrcShopState(),
        'automation' => ['cron' => vslOn('receipts70.cron'), 'callbacks' => vslOn('receipts70.callbacks'), 'builder' => class_exists('ReceiptBuilder') && method_exists('ReceiptBuilder', 'record')]];
}
function vsrcOwner(array $A): void { if ($A['role'] !== 'owner') vslErr(403, 'OWNER_ONLY', 'Это меняет только Владелец'); }
function vsrcProviderSave(array $A, string $p): void
{
    vsrcOwner($A); if (!isset(VSRC_PROVIDERS[$p]) || !VSRC_PROVIDERS[$p]['ready']) vslErr(422, 'BAD_PROVIDER', 'Этот вариант пока недоступен');
    vsdConfirm($A, 'Поставщик чеков: ' . VSRC_PROVIDERS[$p]['t']);
    $old = vsrcMeta('provider'); vsrcMetaPut('provider', $p, $A['id']);
    if ($p === 'yookassa') vsrcMetaPut('send', 'email', $A['id']);
    vsdFinChange($A, 'fin_receipts', 'Поставщик чеков: ' . (VSRC_PROVIDERS[$old]['t'] ?? '—') . ' → ' . VSRC_PROVIDERS[$p]['t'], ['provider' => $old], ['provider' => $p]); vsdAlarm($A, 'Сменён поставщик кассовых чеков');
}
function vsrcModeSave(array $A, string $m): array
{
    vsrcOwner($A); if (!in_array($m, ['off', 'test', 'live'], true)) vslErr(422, 'BAD_MODE');
    if ($m === 'live' && vsrcMeta('provider') === '') vslErr(409, 'NO_PROVIDER', 'Сначала выберите поставщика');
    if ($m === 'off' && vsrcPayLive()) vslErr(409, 'PAY_LIVE', 'Боевые оплаты включены: сначала выключите их в «Платёжные системы», потом кассу');
    vsdConfirm($A, 'Режим кассы: ' . $m, $m === 'live');
    $old = vsrcMeta('mode'); vsrcMetaPut('mode', $m, $A['id']);
    vsdFinChange($A, 'fin_receipts', 'Режим кассы: ' . $old . ' → ' . $m, ['mode' => $old], ['mode' => $m]); vsdAlarm($A, 'Изменён режим кассы: ' . $m);
    vsrcLog(null, 'switch', 'info', 'Режим кассы: ' . $m);
    return ['ok' => true, 'msg' => $m === 'live' ? 'Касса в режиме «Работает» — чеки настоящие' : 'Режим кассы изменён'];
}
/** Ключи кассы напрямую (вариант «direct»): только Владелец, код ВСЕГДА; хранятся зашифрованными; наружу — маска. */
function vsrcKeysSave(array $A, array $in): array
{
    vsrcOwner($A); vsdConfirm($A, 'Ключи кассы', true); vslRate('rc_keys', $A['id'], 10, 3600);
    $F = array_column(VSRC_PROVIDERS['direct']['fields'], null, 'k'); $pdo = vsrcDb();
    if (!empty($in['clear'])) { $pdo->prepare("DELETE FROM vs_rc_meta WHERE k LIKE 'key.direct.%'")->execute(); vsdFinChange($A, 'fin_receipts', 'Ключи кассы удалены'); vsdAlarm($A, 'Удалены ключи кассы'); return ['ok' => true, 'masks' => []]; }
    if (!function_exists('vsIntKey')) vslErr(503, 'NO_KEY', 'На сервере не задан ключ шифрования (пакет 25, VS_INT_KEY)');
    $masks = [];
    foreach ((array)($in['fields'] ?? []) as $k => $v) {
        if (!isset($F[$k]) || !is_string($v) || ($v = trim($v)) === '') continue;
        if (!preg_match('/^[\x21-\x7E]{2,200}$/', $v)) vslErr(422, 'BAD_INPUT', 'Ключи — латиница, цифры и знаки без пробелов');
        $n = random_bytes(SODIUM_CRYPTO_SECRETBOX_NONCEBYTES);
        $enc = $n . sodium_crypto_secretbox(json_encode(['k' => $k, 'v' => $v]), $n, hash_hkdf('sha256', vsIntKey(), 32, 'vs-rc70-keys'));
        $mask = !empty($F[$k]['secret']) ? str_repeat('•', 6) . substr($v, -2) : vsrcMask($v);
        $pdo->prepare('INSERT INTO vs_rc_meta (k, v, enc, updated_by, updated_at) VALUES (?, \'\', ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE enc = VALUES(enc), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')->execute(['key.direct.' . $k, $enc, $A['id']]);
        vsrcMetaPut('key.direct.' . $k . '.mask', $mask, $A['id']); $masks[] = $F[$k]['l'] . ': ' . $mask;
        if (function_exists('sodium_memzero')) sodium_memzero($v);
    }
    if (!$masks) vslErr(422, 'EMPTY', 'Заполните хотя бы одно поле');
    vsdFinChange($A, 'fin_receipts', 'Ключи кассы заменены: ' . implode(', ', $masks)); vsdAlarm($A, 'Заменены ключи кассы');
    return ['ok' => true, 'masks' => $masks];
}
function vsrcKktSave(array $A, array $in): void
{
    vsdConfirm($A, 'Касса, ФН и ОФД');
    $d = fn($v) => is_string($v) && preg_match('/^\d{4}-\d\d-\d\d$/', $v) && strtotime($v . ' UTC') ? $v : '';
    $new = ['kkt_fn_owner' => ($in['fn_owner'] ?? '') === 'own' ? 'own' : 'provider', 'kkt_reg_num' => substr(preg_replace('/\D/', '', (string)($in['reg_num'] ?? '')), 0, 20),
            'kkt_fn_num' => substr(preg_replace('/\D/', '', (string)($in['fn_num'] ?? '')), 0, 16), 'kkt_fn_until' => $d($in['fn_until'] ?? ''), 'kkt_ofd' => vslText($in['ofd'] ?? '', 60), 'kkt_ofd_until' => $d($in['ofd_until'] ?? '')];
    $old = []; foreach ($new as $k => $v) { $old[$k] = vsrcMeta($k); vsrcMetaPut($k, $v, $A['id']); }
    vsdFinChange($A, 'fin_receipts', 'Касса, ФН и ОФД: сохранено', $old, $new);
}
function vsrcTaxSave(array $A, array $in): void
{
    $vat = (string)($in['vat'] ?? ''); $send = (string)($in['send'] ?? 'email');
    if (!isset(VSRC_VAT[$vat])) vslErr(422, 'BAD_VAT'); if (!in_array($send, ['email', 'email_sms'], true) || ($send === 'email_sms' && vsrcMeta('provider') === 'yookassa')) vslErr(422, 'BAD_SEND', 'У «Чеков от ЮKassa» — только почта');
    vsdConfirm($A, 'Ставка НДС в чеке: ' . VSRC_VAT[$vat][1]);
    $old = ['vat' => vsrcMeta('vat'), 'send' => vsrcMeta('send')]; vsrcMetaPut('vat', $vat, $A['id']); vsrcMetaPut('send', $send, $A['id']);
    if (function_exists('vsSettingSet')) vsSettingSet('receipt_vat_code', (string)VSRC_VAT[$vat][0]);                // АДАПТЕР: ReceiptBuilder/ВикДруг читают vs_settings.receipt_vat_code
    vsdFinChange($A, 'fin_receipts', 'Что пишется в чеке: НДС ' . VSRC_VAT[$vat][1] . ', отправка ' . $send, $old, ['vat' => $vat, 'send' => $send]);
    if ($vat !== $old['vat']) vsdAlarm($A, 'Изменена ставка НДС в кассовых чеках: ' . VSRC_VAT[$vat][1]);
}
function vsrcFeeSave(array $A, array $in): void
{
    $m = (string)($in['model'] ?? 'none'); if (!in_array($m, ['none', 'monthly', 'per', 'pct', 'mixed'], true)) vslErr(422, 'BAD_MODEL');
    $new = ['fee_model' => $m, 'fee_monthly_kop' => (string)max(0, min(100000000, vsrcInputKop($in['monthly_kop'] ?? 0))), 'fee_per_kop' => (string)max(0, min(100000, vsrcInputKop($in['per_kop'] ?? 0))), 'fee_pct' => (string)max(0, min(10, round((float)($in['pct'] ?? 0), 2)))];
    $old = []; foreach ($new as $k => $v) { $old[$k] = vsrcMeta($k); vsrcMetaPut($k, $v, $A['id']); }
    vsdFinChange($A, 'fin_receipts', 'Комиссия поставщика чеков', $old, $new);
}

/* ---------------- бот: экран ---------------- */
const VSRC_SW = ['on' => ['Бот «Кассир» включён', 'Главный выключатель — только Владелец', 'rc_bot'], 'issue' => ['Выдавать чек на каждую оплату', 'Закон: выключать нельзя, пока принимаются оплаты', 'rc_b_issue'],
    'retry' => ['Повторять при сбое', 'Пауза растёт вдвое: 1, 2, 4, 8 … мин, потолок 6 ч — сутки', 'rc_b_retry'], 'refund' => ['Чек возврата автоматически', 'При каждом возврате денег', 'rc_b_refund'],
    'recon' => ['Сверка каждый день в 07:20', 'Оплаты и возвраты ЮKassa ↔ чеки', 'rc_b_recon'], 'remind' => ['Напоминать о сроках ФН и ОФД', 'За 30 и 7 дней; порог НДС — на 80 и 90 %', 'rc_b_fn']];
function vsrcBot(): array
{
    $sw = []; foreach (VSRC_SW as $k => $x) $sw[] = ['k' => $k, 't' => $x[0], 'sub' => $x[1], 'on' => vsrcMeta('bot_' . $k, '1') === '1', 'q' => $x[2]];
    $sw[] = ['k' => 'guard', 't' => 'Сторож кассы', 'sub' => 'Оплаты идут, а касса выключена или молчит — тревога', 'on' => true, 'locked' => true, 'q' => 'rc_b_guard'];
    $log = array_map(fn($r) => ['at' => vsrcMsk($r['created_at']), 'text' => $r['text'], 'lvl' => $r['lvl']], vsrcDb()->query('SELECT created_at, text, lvl FROM vs_rc_log ORDER BY id DESC LIMIT 30')->fetchAll(PDO::FETCH_ASSOC));
    $day = vsrcDb()->query("SELECT SUM(act = 'fiscal'), SUM(act IN ('retry','stop')), SUM(act = 'refund') FROM vs_rc_log WHERE created_at >= UTC_TIMESTAMP() - INTERVAL 1 DAY")->fetch(PDO::FETCH_NUM) ?: [0, 0, 0];
    $last = vsrcMeta('last_run'); $on = vslOn('receipts70.cron') && vsrcMeta('bot_on', '1') === '1';
    return ['lamp' => !$on ? 'off' : ($last !== '' && strtotime($last . ' UTC') > time() - 900 ? 'on' : 'wait'), 'when_t' => 'каждые 5 минут; сверка — 07:20 МСК; сроки — 09:00', 'last_t' => vsrcMsk($last ?: null),
        'next_t' => $last !== '' ? vsrcMsk(gmdate('Y-m-d H:i:s', strtotime($last . ' UTC') + 300)) : '', 'day_t' => 'зарегистрировано чеков ' . (int)$day[0] . ', повторов ' . (int)$day[1] . ', чеков возврата ' . (int)$day[2],
        'switches' => $sw, 'log' => $log,
        'automation_ready' => vslOn('receipts70.cron'),
        'alerts' => [['t' => 'Оплата прошла, а чека нет 2 часа', 'to' => 'Владелец, Бухгалтер', 'how' => 'тревога: письмо + колокольчик'], ['t' => 'Чек не выдан за сутки (нужен человек)', 'to' => 'Владелец, Бухгалтер', 'how' => 'тревога: письмо + колокольчик'],
            ['t' => 'Сверка не сошлась', 'to' => 'Владелец, Бухгалтер', 'how' => 'тревога: письмо + колокольчик'], ['t' => 'Оплаты включены, касса выключена', 'to' => 'Владелец, Бухгалтер', 'how' => 'авария: письмо сразу'],
            ['t' => 'Срок ФН / ОФД — 30 и 7 дней', 'to' => 'Владелец, Бухгалтер', 'how' => 'внимание / тревога'], ['t' => 'Доход близко к порогу НДС (80 и 90 %)', 'to' => 'Владелец, Бухгалтер', 'how' => 'внимание / тревога']]];
}
function vsrcBotSwitch(array $A, string $k, bool $on): array
{
    if (!isset(VSRC_SW[$k])) vslErr(422, 'BAD_SWITCH', 'Этот выключатель не меняется');
    if (in_array($k, ['on', 'issue'], true)) { vsrcOwner($A); if (!$on) vsdConfirm($A, 'Выключение: ' . VSRC_SW[$k][0], true); }
    $old = vsrcMeta('bot_' . $k, '1'); vsrcMetaPut('bot_' . $k, $on ? '1' : '0', $A['id']);
    vsrcLog(null, 'switch', $on ? 'info' : 'warn', VSRC_SW[$k][0] . ': ' . ($on ? 'включено' : 'выключено'));
    vsdFinChange($A, 'fin_receipts', 'Бот «Кассир»: ' . VSRC_SW[$k][0] . ' — ' . ($on ? 'вкл' : 'выкл'), ['on' => $old], ['on' => $on ? '1' : '0']);
    if (!$on && in_array($k, ['on', 'issue'], true)) vsrcAlert('rc.issue_off', 'rc:off:' . $k . ':' . gmdate('YmdH'), ['what' => (VSDASH_ROLE_T[$A['role']] ?? $A['role']) . ' #' . $A['id']]);
    return ['ok' => true, 'msg' => ($on ? 'Включено' : 'Выключено') . (!$on && in_array($k, ['on', 'issue'], true) && vsrcPayLive() ? ' — сторож поднял тревогу: оплаты без чеков' : '')];
}
