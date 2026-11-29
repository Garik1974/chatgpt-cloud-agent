<?php
/**
 * ВикСейл — пакет 62 «Тревоги и бот-диспетчер». ЯДРО (PHP 8, PDO). Один вход для всех сторожей сайта:
 *
 *   require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/alerts/VsAlerts.php';
 *   vsAlertRaise('pay.key_change_requested', ['service' => 'ЮKassa', 'item' => 'секретный ключ', 'old' => '…a1f3', 'new' => '…77c0',
 *                'minutes' => 60, 'pending_id' => 123], vsaActorFrom($A));
 *
 * Что делает vsAlertRaise (никогда не бросает исключение — тревога не должна ломать основное действие):
 *   1) берёт событие из справочника lib/alerts/alert_catalog.json (уровень, бот, тексты, кому, защитное действие);
 *   2) чистит данные (только разрешённые поля, без ключей, почт, телефонов — маской), склеивает повторы:
 *      «Инфо»/«Внимание» — одно письмо на одно событие за 15 минут; «Тревога»/«Авария» — СРАЗУ всегда (одинаковое в пределах 1 минуты = одно);
 *   3) выполняет защитное действие по правилу (только защитное: заморозить, закрыть возвраты; размораживает — только человек кодом);
 *   4) письмо Владельцу И Бухгалтеру (почты — якорь 60 / настройки 59), Администраторам — только техника без денег;
 *      «Тревога»/«Авария» — письмо уходит прямо сейчас, «Внимание» — через общую очередь писем 59 (vs_dash_mail_out, до 1 минуты);
 *   5) колокольчик (таблица пакета 53 напрямую — без второго письма от 53); SMS — только если включено в настройках (по умолчанию ВЫКЛ);
 *   6) почта сломалась → колокольчик с отметкой «письмо не ушло» (+ SMS, если включено) и авария «Почта сайта не отправляет письма».
 * Секретов в журналах нет: в базу пишутся только маски и названия. Ошибки — в журнал сервера только классом исключения.
 */
declare(strict_types=1);

if (!function_exists('vsAlertRaise')) {

define('VSA_RANK', ['info' => 0, 'warn' => 1, 'alarm' => 2, 'crash' => 3]);
define('VSA_DEDUP_SEC', 900);                 // «Инфо»/«Внимание»: не больше 1 письма на одно событие за 15 минут
define('VSA_SAME_SEC', 60);                   // «Тревога»/«Авария»: то же самое событие в пределах минуты — одно письмо (повтор считается)
define('VSA_HOUR_CAP', 40);                   // защита от «бури»: не больше 40 писем-тревог одному адресату в час, остальное — в ленте и сводке
define('VSA_UNK', 'причина не установлена, нужна проверка');
define('VSA_NOOP', 'ничего — только сообщил');
define('VSA_ROLE_T', ['owner' => 'Владелец', 'accountant' => 'Бухгалтер', 'admin' => 'Администратор', 'moderator' => 'Модератор', 'support' => 'Поддержка',
                    'editor' => 'Редактор', 'ads' => 'Реклама']);   // ОТВЕТЫ ИГОРЯ 18-10: роли security нет
/** Поля данных, которые принимаются от сторожей (всё остальное отбрасывается). */
define('VSA_KEYS', ['service', 'item', 'old', 'new', 'time', 'minutes', 'n', 'count', 'err', 'done', 'what', 'how', 'file', 'order', 'pct', 'free', 'days',
                  'section', 'bot', 'provider_code', 'pending_id', 'key', 'cause', 'did', 'did_short', 'head']);
if (!function_exists('vsOwnerReq') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php';   // 19.10: реквизиты — ядро VsOwnerCfg
define('VSA_FALLBACK_MAIL', ['owner' => (function_exists('vsOwnerCfg') ? vsOwnerCfg()['owner_email'] : ''), 'accountant' => (function_exists('vsOwnerCfg') ? vsOwnerCfg()['acc_email'] : '')]);   // если нет ни якоря 60, ни настроек 59

/* ---------------- 0. Адаптеры и настройки ---------------- */
function vsaDb(): PDO { return db(); }                                                                       // АДАПТЕР: PDO сайта (как в 53/56/59)
function vsaSite(): string {
    $u = function_exists('tariff') ? (string)tariff('site.base_url', 'https://viksale.ru') : 'https://viksale.ru';   // АДАПТЕР
    return preg_match('#^https://[a-z0-9.\-]+$#i', rtrim($u, '/')) ? rtrim($u, '/') : 'https://viksale.ru';
}
/* АУДИТ 19-10 — исправлено: было vsaOn — совпадало с 01 my-ads.php (Cannot redeclare) */
function vsaAlOn(): bool { return !function_exists('feature') || filter_var(feature('alerts.enabled') ?? true, FILTER_VALIDATE_BOOLEAN); }   // выключатель (по умолчанию ВКЛ)
function vsaCatalog(): array {
    static $c = null; if ($c !== null) return $c;
    $j = @file_get_contents(__DIR__ . '/alert_catalog.json');
    $c = is_string($j) ? (json_decode($j, true) ?: []) : [];
    if (!function_exists('vsFilter') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsHooks.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsHooks.php';   // 19.10 (пакет 74): точки расширения ядра
    if (function_exists('vsFilter')) $c = vsFilter('alerts.catalog', $c);   // 19.10 (74): модули добавляют свои события тревог из lib/hooks/*.hook.php, не правя alert_catalog.json
    if (!$c) error_log('alerts62: справочник alert_catalog.json не прочитан');
    return $c;
}
function vsaItem(string $code): ?array { $c = vsaCatalog(); return $c['items'][$code] ?? null; }
function vsaBotName(string $bot): string { $c = vsaCatalog(); return (string)($c['bots'][$bot] ?? $c['watch_names'][$bot] ?? $bot); }
function vsaSet(string $k, string $def = ''): string {
    static $c = null;
    if ($k === '__reset') { $c = null; return ''; }
    if ($c === null) { $c = []; try { foreach (vsaDb()->query('SELECT k, v FROM vs_alert_settings')->fetchAll(PDO::FETCH_ASSOC) as $r) $c[$r['k']] = (string)$r['v']; } catch (Throwable $e) { $c = []; } }
    return $c[$k] ?? $def;
}
function vsaSetPut(string $k, string $v, int $by = 0): void {
    vsaDb()->prepare('INSERT INTO vs_alert_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')
        ->execute([$k, mb_substr($v, 0, 2000), $by]);
    vsaSet('__reset');
}
function vsaMsk(?string $utc, string $fmt = 'd.m.Y H:i'): string {
    if (!$utc) return '—';
    try { return (new DateTimeImmutable($utc, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'))->format($fmt); } catch (Throwable $e) { return '—'; }
}

/* ---------------- 1. Чистка данных: ни секретов, ни персональных данных ---------------- */
/* АУДИТ 19-10 — исправлено: было vsaClean — совпадало с 17 lk-addresses.php (Cannot redeclare) */ function vsaAlClean(string $s, int $max = 200): string {
    $s = preg_replace('/[\x00-\x1F\x7F\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}]/u', ' ', strip_tags($s)) ?? '';
    $s = preg_replace_callback('/[\w.+\-]{1,64}@[\w\-]+(\.[\w\-]+)+/u', fn($m) => vsaMaskEmail($m[0]), $s) ?? '';           // почта → ka***@mail.ru
    $s = preg_replace_callback('/\+?\d[\d\s().\-]{8,}\d/u', fn($m) => preg_match('/[.:]/', $m[0]) || strlen(preg_replace('/\D/', '', $m[0]) ?? '') < 10 ? $m[0] : '[номер скрыт]', $s) ?? '';   // телефоны и номера карт (даты не трогаем)
    $s = preg_replace_callback('/\b[A-Za-z0-9_\-]{24,}\b/', fn($m) => '…' . substr($m[0], -4), $s) ?? '';                      // похоже на ключ — только хвост
    $s = preg_replace('~https?://\S+~iu', '[ссылка]', $s) ?? '';
    $s = preg_replace('/#\d{3,}/u', '(номер — в разделе)', $s) ?? '';                                                        // номера профилей людей — только в админке
    return mb_substr(trim(preg_replace('/\s{2,}/u', ' ', $s) ?? ''), 0, $max);
}
function vsaMaskEmail(string $e): string { $p = explode('@', $e, 2); return count($p) === 2 ? mb_substr($p[0], 0, 2) . '***@' . $p[1] : '—'; }
function vsaIpMask(?string $ip = null): string {
    $ip = $ip ?? (string)($_SERVER['REMOTE_ADDR'] ?? '');
    if (filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4)) { $p = explode('.', $ip); return $p[0] . '.' . $p[1] . '.*.*'; }
    if (filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV6)) { $p = explode(':', $ip); return implode(':', array_slice($p, 0, 2)) . ':****'; }
    return '';
}
function vsaDevice(): string {
    $ua = (string)($_SERVER['HTTP_USER_AGENT'] ?? ''); if ($ua === '') return '';
    $os = preg_match('/Android/i', $ua) ? 'Android' : (preg_match('/iPhone|iPad/i', $ua) ? 'iOS' : (preg_match('/Windows/i', $ua) ? 'Windows' : (preg_match('/Mac OS/i', $ua) ? 'macOS' : (preg_match('/Linux/i', $ua) ? 'Linux' : 'другое'))));
    $br = preg_match('/YaBrowser/i', $ua) ? 'Яндекс Браузер' : (preg_match('/Edg\//i', $ua) ? 'Edge' : (preg_match('/Firefox/i', $ua) ? 'Firefox' : (preg_match('/Chrome/i', $ua) ? 'Chrome' : (preg_match('/Safari/i', $ua) ? 'Safari' : 'браузер'))));
    return $br . ', ' . $os;
}
/** Кто: из сотрудника 59 ($A = vsdAdmin(): id, role, name) или 60/61 ($A['who']). Без $A: в консоли — «робот сайта», в браузере — «неизвестно + адрес маской». */
function vsaActorFrom(?array $A = null, string $type = ''): array {
    if ($A) {
        $role = (string)($A['role'] ?? $A['who'] ?? '');
        return ['type' => 'staff', 'id' => (int)($A['id'] ?? 0), 'role' => $role, 'name' => vsaAlClean((string)($A['name'] ?? ''), 60), 'ip' => vsaIpMask(), 'dev' => vsaDevice()];
    }
    if ($type === 'user') return ['type' => 'user', 'ip' => vsaIpMask(), 'dev' => vsaDevice()];
    if (PHP_SAPI === 'cli') return ['type' => 'bot'];
    if (($S = vsaCurrentStaff()) !== null) return vsaActorFrom($S);                                                 // вошедший сотрудник — по его сессии
    return ['type' => 'unknown', 'ip' => vsaIpMask(), 'dev' => vsaDevice()];
}
/** Вошедший в админку сотрудник (АДАПТЕР: currentAdmin() сайта, роль — vs_admin_roles 59). Нет входа — null. */
function vsaCurrentStaff(): ?array {
    try {
        $a = function_exists('currentAdmin') ? currentAdmin() : null; if (!is_array($a) || empty($a['id'])) return null;
        $st = vsaDb()->prepare('SELECT role FROM vs_admin_roles WHERE admin_id = ?'); $st->execute([(int)$a['id']]); $r = (string)($st->fetchColumn() ?: '');
        return ['id' => (int)$a['id'], 'role' => $r === 'moder' ? 'moderator' : $r, 'name' => (string)($a['name'] ?? '')];
    } catch (Throwable $e) { return null; }
}
function vsaWho(array $a): string {
    $where = trim(($a['ip'] ?? '') !== '' ? 'с адреса ' . $a['ip'] : '') . (($a['dev'] ?? '') !== '' ? (($a['ip'] ?? '') !== '' ? ', ' : '') . $a['dev'] : '');
    switch ($a['type'] ?? 'bot') {
        case 'staff': $r = VSA_ROLE_T[$a['role'] ?? ''] ?? 'Сотрудник'; return trim($r . ' ' . ($a['name'] ?? '')) . ($where !== '' ? ' (' . $where . ')' : '');
        case 'user': return 'пользователь сайта, не сотрудник' . ($where !== '' ? ' — ' . $where : '');
        case 'unknown': return 'неизвестно' . ($where !== '' ? ' — ' . $where : (($a['note'] ?? '') !== '' ? ' — ' . $a['note'] : ''));
        default: return 'робот сайта (не человек)';
    }
}

/* ---------------- 2. Текст письма, колокольчика и SMS — ОДИН шаблон (тот же собирает раздел админки) ---------------- */
function vsaFill(string $tpl, array $d): string {
    return preg_replace_callback('/\{([a-z_]+)\}/', fn($m) => isset($d[$m[1]]) && $d[$m[1]] !== '' ? (string)$d[$m[1]] : '—', $tpl) ?? $tpl;
}
function vsaFillOr(string $tpl, array $d, string $def): string {
    if (preg_match('/^\{([a-z_]+)\}$/', $tpl, $m)) return isset($d[$m[1]]) && $d[$m[1]] !== '' ? (string)$d[$m[1]] : $def;
    return vsaFill($tpl, $d);
}
function vsaLcFirst(string $t): string {
    $w = preg_split('/\s+/u', $t, 2)[0] ?? '';
    if ($w === '' || in_array(mb_strtolower($w), ['манго', 'орд', 'виксейл'], true) || mb_strtoupper(mb_substr($w, 1, 1)) === mb_substr($w, 1, 1)) return $t;
    return mb_strtolower(mb_substr($t, 0, 1)) . mb_substr($t, 1);
}
/** Обрезать по целому слову (SMS — 70 знаков кириллицей = одна SMS). */
function vsaCut(string $s, int $max): string { if (mb_strlen($s) <= $max) return $s; $c = mb_substr($s, 0, $max); $p = mb_strrpos($c, ' '); return rtrim($p > $max / 2 ? mb_substr($c, 0, $p) : $c, ' ,:—'); }
/** $ev: ['id','code','level','data' => [...], 'actor' => [...], 'created_at' (UTC), 'repeat_n'] → тема, текст письма, колокольчик, SMS. */
function vsaRender(array $it, array $ev): array {
    $d = (array)($ev['data'] ?? []); $L = vsaCatalog()['levels'] ?? []; $G = vsaCatalog()['groups'] ?? [];
    $lvl = (string)($ev['level'] ?? $it['l']); $id = (int)($ev['id'] ?? 0);
    $bot = vsaBotName((string)$it['b']); $d += ['bot' => $bot];
    $title = vsaFill((string)$it['t'], $d);
    $what = vsaFill((string)$it['w'], $d);
    $cause = ($d['cause'] ?? '') !== '' ? (string)$d['cause'] : vsaFillOr((string)$it['r'], $d, VSA_UNK);
    $did = ($d['did'] ?? '') !== '' ? (string)$d['did'] : vsaFillOr((string)$it['d'], $d, VSA_NOOP);
    $ds = ($d['did_short'] ?? '') !== '' ? (string)$d['did_short'] : (string)$it['ds'];
    $who = vsaWho((array)($ev['actor'] ?? ['type' => 'bot']));
    $when = vsaMsk((string)($ev['created_at'] ?? gmdate('Y-m-d H:i:s'))) . ' МСК';
    $mark = ['info' => 'ВикСейл: ', 'warn' => 'ВикСейл, внимание: ', 'alarm' => '⚠ ВикСейл: ', 'crash' => '‼ ВикСейл, АВАРИЯ: '][$lvl] ?? 'ВикСейл: ';
    $subject = mb_substr($mark . vsaLcFirst($title) . ($ds !== '' ? ' — ' . $ds : ''), 0, 150);
    $site = vsaSite(); $open = $site . '/admin2/?s=alerts&id=' . $id;
    $todo = []; foreach (array_values((array)$it['s']) as $i => $s) $todo[] = '  ' . ($i + 1) . '. ' . vsaFill((string)$s, $d);
    $lines = ['Что случилось: ' . $what, 'Кто: ' . $who, 'Когда: ' . $when, 'Какой бот заметил: ' . $bot,
              'Уровень: ' . ($L[$lvl] ?? $lvl) . ' · ' . ($G[$it['g']] ?? ''), 'Почему это важно: ' . vsaFill((string)$it['y'], $d),
              'Причина: ' . $cause, 'Что уже сделал бот: ' . $did, 'Что сделать вам:'];
    $lines = array_merge($lines, $todo, ['', 'Открыть в админке: ' . $open]);
    if (!empty($it['u'])) $lines[] = 'Отменить изменение (только Владелец или Бухгалтер, по коду из письма): ' . $open . '&do=undo';
    if ($lvl !== 'info' && !in_array($it['g'], ['tech', 'sys'], true)) $lines[] = 'Всё в порядке, это я: ' . $open . '&do=me';
    $lines[] = '';
    $lines[] = 'Событие № ' . $id . ' · ' . $ev['code'] . ((int)($ev['repeat_n'] ?? 0) > 0 ? ' · повторов за 15 мин: ' . (int)$ev['repeat_n'] : '') . ' · кнопки открывают админку, действие — только после входа';
    $bell = mb_substr($bot . ': ' . $what . ($did !== VSA_NOOP ? ' Сделано: ' . $did . '.' : '') . ' Кто: ' . $who . '.', 0, 300);
    $sms = vsaCut('ВикСейл ' . mb_strtoupper($L[$lvl] ?? '') . ': ' . vsaLcFirst($title) . ($ds !== '' ? ', ' . $ds : ''), 70);
    return ['title' => mb_substr($title, 0, 160), 'subject' => $subject, 'text' => implode("\n", $lines), 'bell' => $bell, 'sms' => $sms,
            'what' => $what, 'who' => $who, 'when' => $when, 'bot' => $bot, 'why' => vsaFill((string)$it['y'], $d), 'cause' => $cause, 'did' => $did,
            'todo' => array_map(fn($s) => vsaFill((string)$s, $d), (array)$it['s']), 'level_t' => $L[$lvl] ?? $lvl, 'group_t' => $G[$it['g']] ?? '',
            'can_undo' => !empty($it['u']), 'link' => (string)$it['k']];
}

/* ---------------- 3. Получатели ---------------- */
function vsaEmail(string $role): string {
    $e = '';
    if (function_exists('vsdSet')) { try { $e = vsdSet($role === 'owner' ? 'email_owner' : 'email_accountant'); } catch (Throwable $x) { $e = ''; } }   // 59: якорь 60 главнее базы
    if (!filter_var($e, FILTER_VALIDATE_EMAIL)) $e = VSA_FALLBACK_MAIL[$role] ?? '';
    return filter_var($e, FILTER_VALIDATE_EMAIL) ? $e : '';
}
/** ОТВЕТЫ ИГОРЯ 18-10: ДЕЖУРНАЯ почта Владельца (адрес — только в конфиге) — только ДУБЛЬ тревог. Источник — ядро VsOwnerCfg (owner_email_duty
 *  / VSD_OWNER_EMAIL_DUTY), запасной — тот же ключ конфига пакета 60. Роль по ней не даётся; пробные письма и коды — только на основную. */
function vsaOwnerDuty(): string {
    $main = strtolower(vsaEmail('owner'));
    $list = function_exists('vsOwnerMails') ? vsOwnerMails(true) : [function_exists('vspsCfg') ? (string)vspsCfg('owner_email_duty', '') : ''];
    foreach ($list as $m) { $m = strtolower(trim((string)$m)); if ($m !== $main && filter_var($m, FILTER_VALIDATE_EMAIL) && !preg_match('/[\r\n,;]/', $m)) return $m; }
    return '';
}
function vsaAdminEmails(): array {
    try { return array_values(array_filter(vsaDb()->query("SELECT s.email FROM vs_dash_staff s JOIN vs_admin_roles r ON r.admin_id = s.admin_id WHERE r.role = 'admin' AND s.email IS NOT NULL LIMIT 10")->fetchAll(PDO::FETCH_COLUMN),
        fn($e) => (bool)filter_var($e, FILTER_VALIDATE_EMAIL))); } catch (Throwable $e) { return []; }   // АДАПТЕР: таблицы 59
}
/** Кому письмо: Владелец и Бухгалтер — ВСЁ от «Внимания» и выше (выключить нельзя); Администраторы — только техника без денег, «Тревога»/«Авария». */
function vsaMailTo(array $it, string $lvl): array {
    if (VSA_RANK[$lvl] < 1) return [];
    $to = [];
    foreach (['owner', 'accountant'] as $r) if (($e = vsaEmail($r)) !== '') $to[] = ['key' => $r, 'email' => $e];
    if (($e = vsaOwnerDuty()) !== '') $to[] = ['key' => 'extra', 'email' => $e];   // ОТВЕТЫ ИГОРЯ 18-10: дубль Владельцу на дежурную почту (ключ очереди 59 — 'extra')
    if (!empty($it['ad']) && empty($it['m']) && VSA_RANK[$lvl] >= 2 && vsaSet('admin_mail', '1') === '1') foreach (vsaAdminEmails() as $e) $to[] = ['key' => 'extra', 'email' => $e];
    $seen = []; return array_values(array_filter($to, function ($x) use (&$seen) { $k = strtolower($x['email']); if (isset($seen[$k])) return false; $seen[$k] = 1; return true; }));
}
function vsaBellRoles(array $it): array { return !empty($it['ad']) && empty($it['m']) ? ['owner', 'accountant', 'admin'] : ['owner', 'accountant']; }

/* ---------------- 4. Каналы: письмо, очередь 59, колокольчик 53, SMS 58 ---------------- */
function vsaMailSend(string $to, string $subj, string $body): bool {
    try {
        if (function_exists('vsMailSystem')) return (bool)vsMailSystem($to, $subj, $body, ['kind' => 'alert', 'priority' => 'high', 'no_unsubscribe' => true]);   // АДАПТЕР 49
        if (function_exists('vsMailSend')) return (bool)vsMailSend($to, $subj, $body);
        $host = parse_url(vsaSite(), PHP_URL_HOST) ?: 'viksale.ru';
        return mail($to, '=?UTF-8?B?' . base64_encode($subj) . '?=', $body, "From: ВикСейл <no-reply@{$host}>\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: 8bit");
    } catch (Throwable $e) { error_log('alerts62 mail: ' . get_class($e)); return false; }
}
/** Письмо в общую очередь 59 (vs_dash_mail_out, context 'alert'). $sent = true — уже ушло (строка-журнал без адреса). */
function vsaQueue(int $evId, string $toKey, string $to, string $subj, string $body, bool $sent): int {
    $st = vsaDb()->prepare("INSERT INTO vs_dash_mail_out (admin_id, context, to_key, to_addr, to_mask, subject, body, ref_json, status, tries, sent_at, created_at)
                            VALUES (0, 'alert', ?, ?, ?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())");
    $st->execute([$toKey, $sent ? null : $to, vsaMaskEmail($to), mb_substr($subj, 0, 150), $sent ? '' : $body, json_encode(['alert' => $evId]), $sent ? 'sent' : 'wait', $sent ? 1 : 0, $sent ? gmdate('Y-m-d H:i:s') : null]);
    return (int)vsaDb()->lastInsertId();
}
function vsaSendLog(int $evId, string $ch, string $to, string $state, int $mailId = 0): void {
    try { vsaDb()->prepare('INSERT INTO vs_alert_sends (event_id, channel, to_key, state, mail_id, at) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP())')->execute([$evId, $ch, $to, $state, $mailId ?: null]); }
    catch (Throwable $e) { error_log('alerts62 send log: ' . get_class($e)); }
}
/** Колокольчик: запись прямо в таблицу 53 (без второго письма от 53). Если 53 не стоит — тихо 0. */
function vsaBell(int $evId, string $lvl, string $title, string $text, array $roles, string $suffix = ''): int {
    try {
        $sev = VSA_RANK[$lvl] >= 2 ? 'bad' : ($lvl === 'warn' ? 'warn' : 'info');
        $st = vsaDb()->prepare('INSERT IGNORE INTO vs_admin_notify (kind, severity, title, text, link, roles_json, ref, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())');
        $st->execute(['alert', $sev, vsaAlClean($title, 160), vsaAlClean($text, 300), '/admin2/?s=alerts&id=' . $evId, json_encode(array_values($roles)), 'alert:' . $evId . $suffix]);
        return (int)vsaDb()->lastInsertId();
    } catch (Throwable $e) { error_log('alerts62 bell: ' . get_class($e)); return 0; }
}
/** SMS (выключено по умолчанию): номера сотрудников — в настройках раздела (видны только маской), отправка — модуль 58. */
function vsaSms(int $evId, string $lvl, string $text, bool $force = false): void {     // $force — почта не ушла: SMS как запасной канал при любом уровне от «Тревоги»
    if (vsaSet('sms_on', '0') !== '1' || !function_exists('vsSmsSend')) return;                                       // АДАПТЕР 58
    $min = VSA_RANK[vsaSet('sms_level', 'crash')] ?? 3;
    if (!$force && VSA_RANK[$lvl] < $min) return;
    foreach (['owner', 'accountant'] as $r) {
        $ph = preg_replace('/\D/', '', vsaSet('sms_' . $r, '')) ?? '';
        if (strlen($ph) < 11) continue;
        try { $ok = vsSmsSend($ph, $text, 'security'); } catch (Throwable $e) { $ok = false; }
        vsaSendLog($evId, 'sms', $r, $ok ? 'sent' : 'fail');
    }
}

/* ---------------- 5. Защитные действия (только защитные; снять — человек кодом в своём разделе) ---------------- */
function vsaAct(string $act, array $d): string {
    try {
        switch ($act) {
            case 'freeze_pay':
                $c = preg_match('/^[a-z0-9_]{2,40}$/', (string)($d['provider_code'] ?? '')) ? (string)$d['provider_code'] : '';
                if ($c !== '' && function_exists('vspsFreeze')) { vspsFreeze($c, 'Бот-диспетчер тревог: ' . mb_substr((string)($d['what'] ?? 'подозрение'), 0, 80)); return 'заморозил «' . ($d['service'] ?? $c) . '»'; }
                return '';
            case 'freeze_pay_all':
                if (function_exists('vspsFreeze')) { vspsFreeze('_all', 'Бот-диспетчер тревог: изменены файлы оплаты'); return 'заморозил всю оплату'; }
                return '';
            case 'lock_refunds':
                if (function_exists('vspsSetPut')) { vspsSetPut('refunds_locked', '1'); return 'закрыл новые возвраты'; }
                return '';
            case 'freeze_dlv':
                $c = preg_match('/^[a-z0-9_]{2,40}$/', (string)($d['provider_code'] ?? '')) ? (string)$d['provider_code'] : '';
                if ($c !== '' && function_exists('vsdsFreeze')) { vsdsFreeze($c, 'Бот-диспетчер тревог'); return 'заморозил службу «' . ($d['service'] ?? $c) . '»'; }
                return '';
        }
    } catch (Throwable $e) { error_log('alerts62 act ' . $act . ': ' . get_class($e)); }
    return '';
}

/* ---------------- 6. ГЛАВНОЕ: принять событие от сторожа ---------------- */
/**
 * @param string $code  код из справочника (например 'pay.key_silent_change')
 * @param array  $data  поля VSA_KEYS; 'did' — что сделал сам сторож (если уже заморозил), 'cause' — причина, если сторож разобрался;
 *                      'ref' (необяз.) — ключ от повторов у источника: повторный вызов с тем же ref ничего не создаёт
 * @param ?array $actor vsaActorFrom($A) — кто сделал; без него: консоль — «робот», браузер — «неизвестно + адрес маской»
 * @return int id нового события; -1 — повтор (уже разослано, склеено); 0 — тревоги выключены или ошибка (тогда источник шлёт по-старому)
 */
function vsAlertRaise(string $code, array $data = [], ?array $actor = null): int {
    static $depth = 0;
    if ($depth > 1 || !vsaAlOn()) return 0;
    $depth++;
    try {
        $it = vsaItem($code);
        if (!$it) { error_log('alerts62: нет события ' . preg_replace('/[^a-z0-9_.]/', '', $code)); $depth--; return 0; }
        $lvl = (string)$it['l'];
        if (isset($data['level']) && isset(VSA_RANK[$data['level']]) && VSA_RANK[$data['level']] > VSA_RANK[$lvl]) $lvl = (string)$data['level'];   // сторож может только ПОВЫСИТЬ
        $ref = isset($data['ref']) ? mb_substr(preg_replace('/[^\w:.\-]/u', '', (string)$data['ref']) ?? '', 0, 64) : '';
        $d = [];
        foreach (VSA_KEYS as $k) if (isset($data[$k]) && is_scalar($data[$k]) && (string)$data[$k] !== '') $d[$k] = vsaAlClean((string)$data[$k], in_array($k, ['what', 'err', 'cause', 'did'], true) ? 240 : 120);
        $actor = $actor ?: vsaActorFrom(null);
        $fp = hash('sha256', $code . '|' . ($d['key'] ?? (($d['provider_code'] ?? $d['service'] ?? '') . '|' . ($d['item'] ?? '') . '|' . ($d['bot'] ?? '') . '|' . ($d['order'] ?? '') . '|' . ($d['file'] ?? ''))));
        $pdo = vsaDb();
        /* склейка повторов */
        $win = VSA_RANK[$lvl] >= 2 ? VSA_SAME_SEC : VSA_DEDUP_SEC;
        $st = $pdo->prepare('SELECT id FROM vs_alert_events WHERE fp = ? AND created_at > UTC_TIMESTAMP() - INTERVAL ' . (int)$win . ' SECOND ORDER BY id DESC LIMIT 1');
        $st->execute([$fp]); $same = (int)$st->fetchColumn();
        if ($same) { $pdo->prepare('UPDATE vs_alert_events SET repeat_n = repeat_n + 1, last_at = UTC_TIMESTAMP() WHERE id = ?')->execute([$same]); $depth--; return -1; }
        $ins = $pdo->prepare('INSERT IGNORE INTO vs_alert_events (code, level, grp, bot, money, fp, ref, data_json, actor_json, status, created_at, last_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, \'new\', UTC_TIMESTAMP(), UTC_TIMESTAMP())');
        $ins->execute([$code, $lvl, (string)$it['g'], (string)$it['b'], (int)$it['m'], $fp, $ref !== '' ? $ref : null, json_encode($d, JSON_UNESCAPED_UNICODE), json_encode($actor, JSON_UNESCAPED_UNICODE)]);
        $id = (int)$pdo->lastInsertId();
        if ($id < 1 || $ins->rowCount() < 1) { $depth--; return -1; }                 // тот же ref уже был — событие уже разослано
        /* защитное действие (если сторож сам уже сделал — 'did' есть, второй раз не делаем) */
        if (!empty($it['a']) && empty($d['did'])) {
            $done = vsaAct((string)$it['a'], $d);
            if ($done !== '') { $d['did'] = $done; $pdo->prepare('UPDATE vs_alert_events SET data_json = ? WHERE id = ?')->execute([json_encode($d, JSON_UNESCAPED_UNICODE), $id]); }
        }
        vsaDeliver($id, VSA_RANK[$lvl] >= 2);
        $depth--; return $id;
    } catch (Throwable $e) { error_log('alerts62 raise: ' . get_class($e)); $depth--; return 0; }
}
/** Сокращение для сторожей: тревога по своему ключу «ref» один раз (как vspsAlert в 60). */
function vsAlertOnce(string $code, string $ref, array $data = [], ?array $actor = null): int { return vsAlertRaise($code, ['ref' => $ref] + $data, $actor); }

function vsaEvent(int $id): ?array {
    $st = vsaDb()->prepare('SELECT * FROM vs_alert_events WHERE id = ?'); $st->execute([$id]); $r = $st->fetch(PDO::FETCH_ASSOC);
    if (!$r) return null;
    $r['data'] = json_decode((string)$r['data_json'], true) ?: []; $r['actor'] = json_decode((string)$r['actor_json'], true) ?: ['type' => 'bot'];
    return $r;
}
/** Разослать событие: колокольчик сразу; письма — сразу ($now) или в очередь; SMS — по настройке. */
function vsaDeliver(int $id, bool $now): void {
    $ev = vsaEvent($id); if (!$ev) return;
    $it = vsaItem((string)$ev['code']); if (!$it) return;
    $R = vsaRender($it, $ev); $lvl = (string)$ev['level'];
    $bell = vsaBell($id, $lvl, $R['title'], $R['bell'], vsaBellRoles($it));
    if ($bell) vsaSendLog($id, 'bell', 'roles', 'sent');
    $okAll = true; $any = false;
    foreach (vsaMailTo($it, $lvl) as $t) {
        $any = true;
        if ($now && vsaHourCount($t['email']) >= VSA_HOUR_CAP) { vsaSendLog($id, 'mail', $t['key'], 'capped'); continue; }   // «буря»: письмо не шлём, событие в ленте и сводке
        if ($now) {
            $ok = vsaMailSend($t['email'], $R['subject'], $R['text']);
            $mid = vsaQueue($id, $t['key'], $t['email'], $R['subject'], $R['text'], $ok);   // не ушло — строка 'wait': повторит очередь 59 (до 3 попыток)
            vsaSendLog($id, 'mail', $t['key'], $ok ? 'sent' : 'retry', $mid);
            if (!$ok) $okAll = false;
        } else {
            $mid = vsaQueue($id, $t['key'], $t['email'], $R['subject'], $R['text'], false);
            vsaSendLog($id, 'mail', $t['key'], 'queued', $mid);
        }
    }
    $state = !$any ? 'none' : ($now ? ($okAll ? 'sent' : 'retry') : 'queued');
    vsaDb()->prepare('UPDATE vs_alert_events SET mail_state = ? WHERE id = ?')->execute([$state, $id]);
    if (!$okAll) vsaBell($id, $lvl, 'Письмо не ушло: ' . $R['title'], 'Почта сайта не приняла письмо. Тревога видна здесь; бот повторит отправку. ' . $R['bell'], ['owner', 'accountant'], ':nomail');
    if (VSA_RANK[$lvl] >= 2) vsaSms($id, $lvl, $R['sms'], !$okAll);
}
function vsaHourCount(string $email): int {
    $st = vsaDb()->prepare("SELECT COUNT(*) FROM vs_dash_mail_out WHERE context = 'alert' AND to_mask = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR");
    $st->execute([vsaMaskEmail($email)]); return (int)$st->fetchColumn();
}

/* ---------------- 7. Раздел админки: лента, карточка, «Принять», настройки, пример, проба ---------------- */
/** Что видит роль: Владелец и Бухгалтер — всё; Администратор — только техника без денег; остальные — ничего. */
function vsaRoleWhere(string $role): string {
    if (in_array($role, ['owner', 'accountant'], true)) return '1 = 1';
    if ($role === 'admin') return "money = 0 AND grp IN ('tech','sys')";
    return '1 = 0';
}
function vsAlertList(array $A, array $f): array {
    $w = [vsaRoleWhere((string)$A['role'])]; $p = [];
    if (!empty($f['level']) && isset(VSA_RANK[$f['level']])) { $w[] = 'level = ?'; $p[] = $f['level']; }
    if (!empty($f['grp']) && preg_match('/^[a-z]{2,10}$/', (string)$f['grp'])) { $w[] = 'grp = ?'; $p[] = $f['grp']; }
    if (!empty($f['bot']) && preg_match('/^[a-z0-9_]{2,40}$/', (string)$f['bot'])) { $w[] = 'bot = ?'; $p[] = $f['bot']; }
    if (($f['status'] ?? '') === 'open') $w[] = "status IN ('new','seen')";
    if (($f['status'] ?? '') === 'done') $w[] = "status = 'ack'";
    $days = in_array((int)($f['days'] ?? 7), [1, 7, 30, 90, 365], true) ? (int)$f['days'] : 7; $w[] = 'created_at > UTC_TIMESTAMP() - INTERVAL ' . $days . ' DAY';
    $page = max(1, (int)($f['page'] ?? 1)); $per = 30;
    $sql = ' FROM vs_alert_events WHERE ' . implode(' AND ', $w);
    $st = vsaDb()->prepare('SELECT COUNT(*)' . $sql); $st->execute($p); $total = (int)$st->fetchColumn();
    $st = vsaDb()->prepare('SELECT *' . $sql . ' ORDER BY id DESC LIMIT ' . $per . ' OFFSET ' . (($page - 1) * $per)); $st->execute($p);
    $rows = [];
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $it = vsaItem((string)$r['code']); if (!$it) continue;
        $r['data'] = json_decode((string)$r['data_json'], true) ?: []; $r['actor'] = json_decode((string)$r['actor_json'], true) ?: [];
        $R = vsaRender($it, $r);
        $rows[] = ['id' => (int)$r['id'], 'at' => vsaMsk($r['created_at']), 'level' => $r['level'], 'grp' => $r['grp'], 'bot' => $R['bot'], 'title' => $R['title'],
                   'who' => $R['who'], 'did' => $R['did'], 'status' => $r['status'], 'repeat' => (int)$r['repeat_n'], 'mail' => $r['mail_state']];
    }
    $open = vsaDb()->query("SELECT level, COUNT(*) n FROM vs_alert_events WHERE status IN ('new','seen') AND " . vsaRoleWhere((string)$A['role']) . ' GROUP BY level')->fetchAll(PDO::FETCH_KEY_PAIR);
    return ['rows' => $rows, 'total' => $total, 'page' => $page, 'pages' => (int)ceil($total / $per), 'open' => array_map('intval', $open)];
}
function vsAlertCard(array $A, int $id): array {
    $ev = vsaEvent($id);
    if (!$ev || vsaDb()->query('SELECT COUNT(*) FROM vs_alert_events WHERE id = ' . $id . ' AND ' . vsaRoleWhere((string)$A['role']))->fetchColumn() < 1) vslErr(404, 'NOT_FOUND');
    $it = vsaItem((string)$ev['code']); if (!$it) vslErr(404, 'NOT_FOUND');
    if ($ev['status'] === 'new') vsaDb()->prepare("UPDATE vs_alert_events SET status = 'seen' WHERE id = ? AND status = 'new'")->execute([$id]);
    $R = vsaRender($it, $ev);
    $sends = vsaDb()->prepare('SELECT channel, to_key, state, at FROM vs_alert_sends WHERE event_id = ? ORDER BY id'); $sends->execute([$id]);
    $fin = in_array($A['role'], ['owner', 'accountant'], true);
    return ['id' => $id, 'code' => $ev['code'], 'level' => $ev['level'], 'grp' => $ev['grp'], 'status' => $ev['status'], 'repeat' => (int)$ev['repeat_n'],
            'letter' => ['subject' => $R['subject'], 'text' => $R['text']], 'parts' => $R, 'mail' => $ev['mail_state'],
            'sends' => array_map(fn($s) => ['ch' => $s['channel'], 'to' => $s['to_key'], 'state' => $s['state'], 'at' => vsaMsk($s['at'])], $sends->fetchAll(PDO::FETCH_ASSOC)),
            'ack' => $ev['ack_at'] ? ['at' => vsaMsk($ev['ack_at']), 'how' => $ev['ack_how'], 'note' => $ev['ack_note']] : null,
            'can_ack' => $fin || ($A['role'] === 'admin' && in_array($ev['grp'], ['tech', 'sys'], true)), 'can_undo' => $fin && !empty($it['u']), 'undo_link' => $fin ? vsaUndoLink($it, $ev) : ''];
}
/** «Отменить изменение» не отменяет само — ведёт туда, где отмена делается кодом (60, 61, журнал Владельца 59). Сервер там проверяет роль и код. */
function vsaUndoLink(array $it, array $ev): string {
    $pid = (int)($ev['data']['pending_id'] ?? 0);
    switch ($it['u'] ?? '') {
        case 'paysys': return '/admin/paysys.php' . ($pid ? '?pending=' . $pid : '');
        case 'dlv': return '/admin/dlvsys.php' . ($pid ? '?pending=' . $pid : '');
        case 'cred': return '/admin2/?s=owner_audit';
    }
    return '';
}
/** «Принять / Разобрано» и «Всё в порядке, это я». Владелец/Бухгалтер — любые; Администратор — только техника. Запись в журнал Владельца — всегда. */
function vsAlertAck(array $A, int $id, string $how, string $note): array {
    $card = vsAlertCard($A, $id);
    if (!$card['can_ack']) vslErr(403, 'FORBIDDEN', 'Это событие принимают Владелец или Бухгалтер');
    $how = in_array($how, ['ok', 'me', 'fixed', 'false'], true) ? $how : 'ok';
    vsaDb()->prepare("UPDATE vs_alert_events SET status = 'ack', ack_by = ?, ack_at = UTC_TIMESTAMP(), ack_how = ?, ack_note = ? WHERE id = ?")->execute([(int)$A['id'], $how, vsaAlClean($note, 300), $id]);
    if (function_exists('vsdOA')) vsdOA($A, 'alerts', 'ack', 'Событие № ' . $id . ' (' . $card['code'] . '): ' . ['ok' => 'принято', 'me' => 'это я', 'fixed' => 'исправлено', 'false' => 'ложная тревога'][$how], null, null, true);
    return ['ok' => true];
}
function vsAlertSettings(array $A): array {
    $fin = in_array($A['role'], ['owner', 'accountant'], true);
    $mask = fn($p) => strlen($p = preg_replace('/\D/', '', $p) ?? '') >= 11 ? '+' . substr($p, 0, 1) . ' ' . substr($p, 1, 3) . ' ***-**-' . substr($p, -2) : '';
    return ['can_edit' => $fin, 'owner' => vsaMaskEmail(vsaEmail('owner')), 'accountant' => vsaMaskEmail(vsaEmail('accountant')),
            'owner_duty' => vsaMaskEmail(vsaOwnerDuty()),   // ОТВЕТЫ ИГОРЯ 18-10: дежурная почта Владельца (маска; только дубли уведомлений)
            'admins' => array_map('vsaMaskEmail', $fin ? vsaAdminEmails() : []), 'admin_mail' => vsaSet('admin_mail', '1') === '1',
            'sms_on' => vsaSet('sms_on', '0') === '1', 'sms_level' => vsaSet('sms_level', 'crash'), 'sms_owner' => $fin ? $mask(vsaSet('sms_owner')) : '', 'sms_accountant' => $fin ? $mask(vsaSet('sms_accountant')) : '',
            'digest' => ['08:00', '23:50'], 'mail_locked' => true, 'money_report' => vsaSet('money_report', '1') === '1', 'refund_big_rub' => (int)vsaSet('refund_big_rub', '5000')];
}
/** Настройки — только Владелец и Бухгалтер, подтверждение кодом (vsdConfirm 59). Письма Владельцу и Бухгалтеру выключить нельзя (решение Игоря). */
function vsAlertSettingsSave(array $A, array $in): array {
    if (!in_array($A['role'], ['owner', 'accountant'], true)) vslErr(403, 'FORBIDDEN', 'Настройки тревог меняют только Владелец и Бухгалтер');
    if (function_exists('vsdConfirm')) vsdConfirm($A, 'Настройки тревог и уведомлений');
    $ch = [];
    if (array_key_exists('admin_mail', $in)) $ch['admin_mail'] = !empty($in['admin_mail']) ? '1' : '0';
    if (array_key_exists('sms_on', $in)) $ch['sms_on'] = !empty($in['sms_on']) ? '1' : '0';
    if (array_key_exists('money_report', $in)) $ch['money_report'] = !empty($in['money_report']) ? '1' : '0';
    if (array_key_exists('refund_big_rub', $in)) { $v = (int)$in['refund_big_rub']; if ($v < 0 || $v > 10000000) vslErr(422, 'BAD_INPUT', 'Порог возврата: от 0 до 10 000 000 ₽ (0 — не сообщать)'); $ch['refund_big_rub'] = (string)$v; }
    if (array_key_exists('sms_level', $in)) { $v = (string)$in['sms_level']; if (!in_array($v, ['alarm', 'crash'], true)) vslErr(422, 'BAD_INPUT', 'SMS: «Тревога» или «Авария»'); $ch['sms_level'] = $v; }
    foreach (['sms_owner', 'sms_accountant'] as $k) if (array_key_exists($k, $in) && (string)$in[$k] !== '') {
        $p = preg_replace('/\D/', '', (string)$in[$k]) ?? ''; if (strlen($p) === 10) $p = '7' . $p; if (strlen($p) === 11 && $p[0] === '8') $p = '7' . substr($p, 1);
        if (!preg_match('/^7\d{10}$/', $p)) vslErr(422, 'BAD_PHONE', 'Номер: 11 цифр, начиная с 7'); $ch[$k] = $p;
    }
    foreach ($ch as $k => $v) vsaSetPut($k, $v, (int)$A['id']);
    if (function_exists('vsdOA')) vsdOA($A, 'alerts', 'settings', 'Настройки тревог: ' . implode(', ', array_keys($ch)), null, null, true);
    if ($ch) vsAlertRaise('cred.change', ['what' => 'настройки тревог и уведомлений (' . implode(', ', array_keys($ch)) . ')'], vsaActorFrom($A));
    return ['ok' => true];
}
/** «Пример письма» по любому событию — с выдуманными, но правдоподобными данными (без настоящих ключей и людей). */
function vsAlertSample(string $code): array {
    $it = vsaItem($code); if (!$it) vslErr(404, 'NOT_FOUND');
    $d = ['service' => 'ЮKassa', 'item' => 'секретный ключ', 'old' => '…a1f3', 'new' => '…77c0', 'time' => vsaMsk(gmdate('Y-m-d H:i:s', time() + 3600), 'H:i'), 'minutes' => '15',
          'n' => '5', 'count' => '20', 'what' => 'пример', 'how' => 'отпечаток не совпал', 'file' => 'lib/paysys/VsPaysys.php', 'order' => '10452', 'pct' => '8', 'free' => '1,6 ГБ',
          'days' => '6', 'section' => 'Журнал действий Владельца', 'bot' => vsaBotName((string)$it['b']), 'err' => 'ошибка 503 у провайдера'];
    $R = vsaRender($it, ['id' => 0, 'code' => $code, 'level' => $it['l'], 'data' => $d, 'actor' => ['type' => 'staff', 'role' => 'accountant', 'name' => 'Дружинина О. Н.', 'ip' => '95.24.*.*', 'dev' => 'Chrome, Windows'], 'created_at' => gmdate('Y-m-d H:i:s')]);
    return ['subject' => $R['subject'], 'text' => $R['text'], 'bell' => $R['bell'], 'sms' => $R['sms']];
}
/** Пробная отправка: письмо-пример уходит ТОЛЬКО на почту нажавшего (Владелец или Бухгалтер), не чаще 5 раз в час. */
function vsAlertTest(array $A, string $code): array {
    if (!in_array($A['role'], ['owner', 'accountant'], true)) vslErr(403, 'FORBIDDEN', 'Пробное письмо отправляют Владелец и Бухгалтер');
    if (function_exists('vslRate')) vslRate('alerts_test', (int)$A['id'], 5, 3600);
    $S = vsAlertSample($code); $to = vsaEmail($A['role']);
    if ($to === '') vslErr(409, 'NO_EMAIL', 'Не задана почта');
    $ok = vsaMailSend($to, '[ПРОБА] ' . $S['subject'], "Это пробное письмо: так будет выглядеть настоящее.\n\n" . $S['text']);
    vsaQueue(0, $A['role'], $to, '[ПРОБА] ' . $S['subject'], '', true);
    if (function_exists('vsdOA')) vsdOA($A, 'alerts', 'test', 'Пробное письмо: ' . $code, null, null, true);
    return ['ok' => $ok, 'to' => vsaMaskEmail($to)];
}

/* ---------------- 8. Для бота-диспетчера (cron/alert-dispatcher.php) ---------------- */
/** Период бота по расписанию, мин (как часто должен отчитываться). Сторожа из справочника — свой период; остальные — по cron-строке реестра 56. */
function vsaBotPeriod(string $code, string $schedule): int {
    $W = (array)(vsaCatalog()['watch'] ?? []); if (isset($W[$code])) return (int)$W[$code][1];
    if ($schedule === '' || !function_exists('vsbCronNext')) return 0;
    try { $a = vsbCronNext($schedule); $b = $a ? vsbCronNext($schedule, $a) : null; return $a && $b ? max(1, intdiv((int)strtotime($b . ' UTC') - (int)strtotime($a . ' UTC'), 60)) : 0; } catch (Throwable $e) { return 0; }
}
/** Сколько можно молчать: сторожам — из справочника; частым ботам — 3 периода (не меньше +10 мин); раз в час и реже — период + 2 часа. */
function vsaBotMaxSilence(string $code, int $per): int {
    $W = (array)(vsaCatalog()['watch'] ?? []); if (isset($W[$code])) return (int)$W[$code][0];
    return $per >= 60 ? $per + 120 : max($per * 3, $per + 10);
}
/**
 * ГЛАВНЫЙ НАДЗОР — ВСЕ боты реестра 56 (включая новые: SEO 63, сторож входа, согласия, доставка 61, магазин, VIP, промокоды, связь — новый бот
 * попадает под надзор сам, как только появился в реестре). Для каждого: расписание → период, пульс (last_ok_at), ошибки подряд, итог за сутки.
 *   Сторож или важный бот молчит → АВАРИЯ «Сторож молчит»; обычный бот молчит → ТРЕВОГА «Бот не работает»; сторож/важный выключен → ТРЕВОГА;
 *   успешных запусков за сутки < 50 % (при 4+ запусках) → ВНИМАНИЕ «работает плохо» (раз в сутки); снова работает → ИНФО.
 * Боты «по событию» (service) — только ошибки (их сообщает главный бот). Состояние — vs_alert_watch (лампочки экрана «Все боты»).
 */
function vsaWatchRun(): array {
    $W = (array)(vsaCatalog()['watch'] ?? []); $out = ['ok' => 0, 'bad' => 0, 'absent' => 0, 'total' => 0]; $pdo = vsaDb();
    try { $bots = $pdo->query("SELECT id, code, title, kind, schedule, critical, enabled, off_reason, last_ok_at, fails_in_row, pending_op, running_run_id FROM vs_bots WHERE kind <> 'service'")->fetchAll(PDO::FETCH_ASSOC); }
    catch (Throwable $e) { return $out + ['error' => 'нет таблицы ботов 56']; }
    $by = []; foreach ($bots as $b) $by[$b['code']] = $b;
    foreach (array_keys($W) as $code) if (!isset($by[$code])) { $out['absent']++; vsaWatchPut($code, 'absent', vsaWatchState($code)); }   // сторож из справочника не установлен
    $q = []; try { foreach ($pdo->query("SELECT bot_id, SUM(status = 'ok') ok, COUNT(*) n FROM vs_bot_runs WHERE started_at > UTC_TIMESTAMP() - INTERVAL 1 DAY AND status NOT IN ('running','skipped') GROUP BY bot_id")->fetchAll(PDO::FETCH_ASSOC) as $r) $q[(int)$r['bot_id']] = $r; } catch (Throwable $e) { $q = []; }
    foreach ($by as $code => $b) {
        if ($code === 'alert_dispatcher' || $code === 'bots_dispatcher') continue;                         // их проверяет главный бот (правка 56.3; диспетчер ботов — тревога bots.dispatcher_down)
        $out['total']++; $prev = vsaWatchState($code); $name = (string)$b['title'] ?: vsaBotName($code);
        $guard = isset($W[$code]) || (int)$b['critical'] === 1;
        if (!(int)$b['enabled']) {
            // 19-10, решение Игоря: выключенный ВАЖНЫЙ бот — напоминание Владельцу раз в сутки; прошли сутки — предложение «включить обратно»
            if ((int)$b['critical'] === 1 && $prev['state'] === 'off' && $prev['since']) {
                $hrs = intdiv(time() - (int)strtotime($prev['since'] . ' UTC'), 3600);
                if ($hrs >= 24) vsAlertRaise('bot.critical_off', ['bot' => $name, 'what' => (string)($b['off_reason'] ?: 'выключен'), 'n' => (string)$hrs,
                    'key' => 'coff:' . $code, 'ref' => 'coff:' . $code . ':' . intdiv($hrs, 24)]);   // одно письмо в сутки на бота
            }
            if ($guard && $prev['state'] !== 'off') vsAlertRaise('bot.watcher_off', ['bot' => $name, 'what' => (string)($b['off_reason'] ?: 'выключен в «Все боты»'), 'key' => 'off:' . $code, 'ref' => 'off:' . $code . ':' . gmdate('Ymd')]);
            vsaWatchPut($code, 'off', $prev); $out['bad'] += (int)$guard; continue;
        }
        $per = $b['kind'] === 'guardian' ? 2 : vsaBotPeriod($code, (string)$b['schedule']);
        if ($per < 1) { vsaWatchPut($code, 'ok', $prev); $out['ok']++; continue; }                         // без расписания — следить не за чем
        $max = vsaBotMaxSilence($code, $per);
        $age = $b['last_ok_at'] ? intdiv(time() - (int)strtotime($b['last_ok_at'] . ' UTC'), 60) : 99999;
        if ($age > $max) {
            if ($prev['state'] !== 'silent' || ($prev['raised'] && strtotime($prev['raised'] . ' UTC') < time() - 3 * 3600)) {   // повтор — не чаще раза в 3 часа
                vsAlertRaise($guard ? 'bot.watcher_silent' : 'bot.silent', ['bot' => $name, 'minutes' => $age >= 99999 ? 'больше 1440' : (string)$age, 'n' => (string)$per,
                    'key' => 'silent:' . $code, 'ref' => 'silent:' . $code . ':' . gmdate('YmdH'),
                    'err' => (int)$b['fails_in_row'] > 0 ? 'бот завершается с ошибкой (' . (int)$b['fails_in_row'] . ' подряд)' : 'бот не запускается — проверьте диспетчер ботов и crontab']);
                if ($b['kind'] !== 'guardian' && !$b['pending_op'] && !$b['running_run_id'])
                    $pdo->prepare("UPDATE vs_bots SET pending_op = 'restart', pending_by = NULL WHERE id = ? AND pending_op IS NULL")->execute([(int)$b['id']]);   // диспетчер 56 перезапустит
                vsaWatchPut($code, 'silent', $prev, true);
            } else vsaWatchPut($code, 'silent', $prev);
            $out['bad']++; continue;
        }
        $r = $q[(int)$b['id']] ?? null;                                                                    // качество: доля успешных запусков за сутки
        if ($r && (int)$r['n'] >= 4 && (int)$r['ok'] * 2 < (int)$r['n'])
            vsAlertRaise('bot.quality', ['bot' => $name, 'pct' => (string)(int)round((int)$r['ok'] * 100 / (int)$r['n']), 'n' => (string)(int)$r['ok'], 'count' => (string)(int)$r['n'],
                'err' => 'последние ошибки — в «Тревоги → Все боты»', 'ref' => 'q:' . $code . ':' . gmdate('Ymd')]);
        if (in_array($prev['state'], ['silent', 'off'], true))
            vsAlertRaise('bot.recovered', ['bot' => $name, 'minutes' => (string)max(1, intdiv(time() - (int)strtotime(($prev['since'] ?: gmdate('Y-m-d H:i:s')) . ' UTC'), 60)), 'ref' => 'rec:' . $code . ':' . gmdate('YmdH')]);
        $bad = (int)$b['fails_in_row'] > 0;
        vsaWatchPut($code, $bad ? 'error' : 'ok', $prev); $out[$bad ? 'bad' : 'ok']++;
    }
    return $out;
}
/** Экран «Все боты» раздела тревог: лампочка, расписание, последний успешный запуск, итог за сутки, последняя ошибка (без данных людей). */
function vsAlertBots(): array {
    $pdo = vsaDb(); $rows = [];
    try { $bots = $pdo->query('SELECT id, code, title, package, kind, schedule, critical, enabled, last_ok_at, fails_in_row FROM vs_bots ORDER BY critical DESC, package, title')->fetchAll(PDO::FETCH_ASSOC); }
    catch (Throwable $e) { return ['rows' => [], 'sum' => ['on' => 0, 'bad' => 0, 'off' => 0, 'total' => 0], 'error' => 'Реестр ботов 56 не установлен']; }
    $q = []; try { foreach ($pdo->query("SELECT bot_id, SUM(status = 'ok') ok, SUM(status IN ('error','timeout','killed')) bad, COUNT(*) n FROM vs_bot_runs WHERE started_at > UTC_TIMESTAMP() - INTERVAL 1 DAY GROUP BY bot_id")->fetchAll(PDO::FETCH_ASSOC) as $r) $q[(int)$r['bot_id']] = $r; } catch (Throwable $e) { $q = []; }
    $err = []; try { foreach ($pdo->query('SELECT e.bot_id, e.title FROM vs_bot_errors e JOIN (SELECT bot_id, MAX(last_at) m FROM vs_bot_errors GROUP BY bot_id) x ON x.bot_id = e.bot_id AND x.m = e.last_at')->fetchAll(PDO::FETCH_ASSOC) as $r) $err[(int)$r['bot_id']] = vsaAlClean((string)$r['title'], 120); } catch (Throwable $e) { $err = []; }
    $st = []; try { $st = $pdo->query('SELECT bot_code, state FROM vs_alert_watch')->fetchAll(PDO::FETCH_KEY_PAIR); } catch (Throwable $e) { $st = []; }
    $W = (array)(vsaCatalog()['watch'] ?? []); $sum = ['on' => 0, 'bad' => 0, 'off' => 0];
    foreach ($bots as $b) {
        $s = (string)($st[$b['code']] ?? ''); $r = $q[(int)$b['id']] ?? ['ok' => 0, 'bad' => 0, 'n' => 0];
        $lamp = !(int)$b['enabled'] ? 'off' : ($s === 'silent' ? 'broken' : ((int)$b['fails_in_row'] > 0 || $s === 'error' ? 'wait' : 'on'));
        $sum[$lamp === 'on' ? 'on' : ($lamp === 'off' ? 'off' : 'bad')]++;
        $rows[] = ['code' => $b['code'], 'name' => (string)$b['title'], 'pack' => (string)$b['package'], 'kind' => $b['kind'], 'guard' => isset($W[$b['code']]) || (int)$b['critical'] === 1,
                   'schedule' => function_exists('vsbCronHuman') && $b['schedule'] ? vsbCronHuman((string)$b['schedule']) : ($b['kind'] === 'service' ? 'по событию' : (string)$b['schedule']),
                   'lamp' => $lamp, 'last_ok' => vsaMsk($b['last_ok_at']), 'runs' => (int)$r['n'], 'ok' => (int)$r['ok'], 'bad' => (int)$r['bad'], 'fails' => (int)$b['fails_in_row'], 'err' => $err[(int)$b['id']] ?? ''];
    }
    return ['rows' => $rows, 'sum' => $sum + ['total' => count($rows)]];
}
function vsaWatchState(string $code): array {
    $st = vsaDb()->prepare('SELECT state, since, raised_at FROM vs_alert_watch WHERE bot_code = ?'); $st->execute([$code]); $r = $st->fetch(PDO::FETCH_ASSOC);
    return ['state' => $r['state'] ?? '', 'since' => $r['since'] ?? null, 'raised' => $r['raised_at'] ?? null];
}
function vsaWatchPut(string $code, string $state, array $prev, bool $raised = false): void {
    vsaDb()->prepare('INSERT INTO vs_alert_watch (bot_code, state, since, raised_at, checked_at) VALUES (?, ?, UTC_TIMESTAMP(), ?, UTC_TIMESTAMP())
                      ON DUPLICATE KEY UPDATE since = IF(state = VALUES(state), since, UTC_TIMESTAMP()), state = VALUES(state), raised_at = IF(?, UTC_TIMESTAMP(), raised_at), checked_at = UTC_TIMESTAMP()')
        ->execute([$code, $state, $raised ? gmdate('Y-m-d H:i:s') : null, $raised ? 1 : 0]);
}
/** Главный бот 56 жив? (главный бот в свою очередь проверяет пульс этого диспетчера и диспетчера ботов — правка 56.3). */
function vsaBotsPulse(): void {
    if (!function_exists('vsbConf')) return;
    foreach (['bots.guardian_pulse' => ['bots.guardian_down', 6]] as $k => [$code, $max]) {        // диспетчер ботов 56 проверяет главный бот (одна тревога, без дублей)
        $p = (string)vsbConf($k, ''); if ($p === '') continue;
        $age = intdiv(time() - (int)strtotime($p . ' UTC'), 60);
        if ($age > $max) vsAlertRaise($code, ['minutes' => (string)$age, 'ref' => $code . ':' . gmdate('YmdH')]);
    }
}
/** Хостинг: место, сертификат, резервная копия, почта сайта. Каждая проверка — со своим интервалом (настройки vs_alert_settings: *_at). */
function vsaHealthRun(): array {
    $r = [];
    if (vsaDue('disk_at', 1800)) {
        $root = (string)($_SERVER['DOCUMENT_ROOT'] ?? '');
        if (function_exists('vsHostingDisk')) { [$free, $total] = vsHostingDisk(); }                                      // АДАПТЕР: квота хостинга, если есть API
        else { $free = @disk_free_space($root ?: '.'); $total = @disk_total_space($root ?: '.'); }
        if ($free && $total) {
            $pct = round($free * 100 / $total, 1); $fs = $free >= 1073741824 ? number_format($free / 1073741824, 1, ',', ' ') . ' ГБ' : (int)($free / 1048576) . ' МБ';
            vsaSetPut('disk_last', $fs . ' (' . $pct . ' %)');
            if ($pct < 3 || $free < 524288000) vsAlertRaise('sys.disk_critical', ['free' => $fs, 'pct' => (string)$pct, 'ref' => 'diskc:' . gmdate('Ymd') . intdiv((int)gmdate('G'), 3)]);
            elseif ($pct < 10 || $free < 2147483648) vsAlertRaise('sys.disk_low', ['free' => $fs, 'pct' => (string)$pct, 'ref' => 'diskl:' . gmdate('Ymd')]);
            $r['disk'] = $fs;
        }
    }
    if (vsaDue('ssl_at', 6 * 3600)) {
        $host = parse_url(vsaSite(), PHP_URL_HOST) ?: 'viksale.ru';
        $ctx = stream_context_create(['ssl' => ['capture_peer_cert' => true, 'verify_peer' => false, 'verify_peer_name' => false, 'SNI_enabled' => true, 'peer_name' => $host]]);
        $s = @stream_socket_client('ssl://' . $host . ':443', $en, $es, 8, STREAM_CLIENT_CONNECT, $ctx);
        if ($s) {
            $cert = stream_context_get_params($s)['options']['ssl']['peer_certificate'] ?? null; fclose($s);
            $info = $cert ? openssl_x509_parse($cert) : null; $to = (int)($info['validTo_time_t'] ?? 0);
            if ($to > 0) {
                $days = (int)floor(($to - time()) / 86400); $when = vsaMsk(gmdate('Y-m-d H:i:s', $to), 'd.m.Y'); vsaSetPut('ssl_last', $when . ' (' . $days . ' дн.)');
                if ($days < 0) vsAlertRaise('sys.ssl_expired', ['time' => $when, 'ref' => 'sslx:' . gmdate('Ymd')]);
                elseif ($days <= 7) vsAlertRaise('sys.ssl_urgent', ['days' => (string)$days, 'time' => $when, 'ref' => 'sslu:' . gmdate('Ymd')]);
                elseif ($days <= 21) vsAlertRaise('sys.ssl_expiring', ['days' => (string)$days, 'time' => $when, 'ref' => 'ssle:' . gmdate('Y') . intdiv((int)gmdate('z'), 7)]);
                $r['ssl_days'] = $days;
            }
        }
    }
    if (vsaDue('backup_at', 3600)) {
        $last = null;
        if (function_exists('vsBackupLastAt')) $last = (int)vsBackupLastAt();                                              // АДАПТЕР: если у хостинга есть API копий
        elseif (($dir = (string)getenv('VS_BACKUP_DIR')) !== '' && is_dir($dir)) { foreach (array_slice(glob(rtrim($dir, '/\\') . '/*') ?: [], -200) as $f) $last = max((int)$last, (int)@filemtime($f)); }
        elseif (vsaSet('backup_done_at') !== '') $last = (int)strtotime(vsaSet('backup_done_at') . ' UTC');               // скрипт копии вызывает vsAlertBackupDone()
        if ($last) {
            $h = intdiv(time() - $last, 3600); vsaSetPut('backup_last', vsaMsk(gmdate('Y-m-d H:i:s', $last)) . ' (' . $h . ' ч назад)');
            if ($h > 26) vsAlertRaise('sys.backup_missed', ['n' => (string)$h, 'err' => 'последняя копия — ' . vsaMsk(gmdate('Y-m-d H:i:s', $last)) . ' МСК', 'ref' => 'bk:' . gmdate('Ymd')]);
            $r['backup_h'] = $h;
        } else vsaSetPut('backup_last', 'не подключено к проверке');
    }
    /* почта: письма-тревоги, которые очередь 59 не смогла отправить (3 попытки) */
    $fails = vsaDb()->query("SELECT id, ref_json, subject FROM vs_dash_mail_out WHERE context = 'alert' AND status = 'fail' AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY
                             AND id NOT IN (SELECT mail_id FROM vs_alert_sends WHERE channel = 'mailfail' AND mail_id IS NOT NULL) LIMIT 20")->fetchAll(PDO::FETCH_ASSOC);
    foreach ($fails as $f) {
        $eid = (int)((json_decode((string)$f['ref_json'], true) ?: [])['alert'] ?? 0);
        vsaSendLog($eid, 'mailfail', 'queue', 'fail', (int)$f['id']);
        if ($eid) { vsaDb()->prepare("UPDATE vs_alert_events SET mail_state = 'failed' WHERE id = ?")->execute([$eid]);
                    vsAlertRaise('mail.alert_not_sent', ['order' => (string)$eid, 'what' => mb_substr((string)$f['subject'], 0, 80), 'err' => 'почтовый сервис не принял письмо 3 раза', 'ref' => 'nm:' . $eid]); }
    }
    $n = (int)vsaDb()->query("SELECT COUNT(*) FROM vs_dash_mail_out WHERE status = 'fail' AND created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR")->fetchColumn();
    if ($n >= 3) vsAlertRaise('mail.site_broken', ['n' => (string)$n, 'err' => 'почтовый сервис отклоняет письма — проверьте ключ и баланс', 'ref' => 'mb:' . gmdate('YmdH')]);
    return $r;
}
function vsaDue(string $k, int $sec): bool { $t = vsaSet($k); if ($t !== '' && strtotime($t . ' UTC') > time() - $sec) return false; vsaSetPut($k, gmdate('Y-m-d H:i:s')); return true; }
/** Счётчик «ошибок подряд» для сторожей без своей таблицы (касса 26, трекер 61): +1 и вернуть число за окно $windowSec; успех — vsAlertCountReset(). */
function vsAlertCount(string $key, int $windowSec = 900): int {
    try {
        $k = 'cnt:' . mb_substr(preg_replace('/[^\w:.\-]/u', '', $key) ?? '', 0, 34); $v = explode('|', vsaSet($k, '0|0'));
        $n = ((int)($v[1] ?? 0) > time() - $windowSec) ? (int)$v[0] + 1 : 1; vsaSetPut($k, $n . '|' . ((int)($v[1] ?? 0) > time() - $windowSec ? (int)$v[1] : time()));
        return $n;
    } catch (Throwable $e) { return 0; }
}
function vsAlertCountReset(string $key): void { try { vsaSetPut('cnt:' . mb_substr(preg_replace('/[^\w:.\-]/u', '', $key) ?? '', 0, 34), '0|0'); } catch (Throwable $e) { /* без счётчика */ } }
/** Отметка из скрипта резервной копии: vsAlertBackupDone() — «копия готова». */
function vsAlertBackupDone(): void { try { vsaSetPut('backup_done_at', gmdate('Y-m-d H:i:s')); } catch (Throwable $e) { error_log('alerts62 backup mark: ' . get_class($e)); } }
/** Письма из очереди 59 по тревогам «Внимание» — отправляем сами, не дожидаясь чужого запуска (тот же замок, что у cron 59: двойной отправки нет). */
function vsaQueueSend(int $max = 30): int {
    $pdo = vsaDb(); if ((int)$pdo->query("SELECT GET_LOCK('vs_docs59_mail', 0)")->fetchColumn() !== 1) return 0;
    $n = 0;
    try {
        foreach ($pdo->query("SELECT id, to_addr, subject, body, tries FROM vs_dash_mail_out WHERE context = 'alert' AND status = 'wait' AND to_addr IS NOT NULL ORDER BY id LIMIT " . (int)$max)->fetchAll(PDO::FETCH_ASSOC) as $m) {
            $ok = vsaMailSend((string)$m['to_addr'], (string)$m['subject'], (string)$m['body']); $t = (int)$m['tries'] + 1;
            if ($ok) { $pdo->prepare("UPDATE vs_dash_mail_out SET status = 'sent', sent_at = UTC_TIMESTAMP(), to_addr = NULL, body = '', tries = ? WHERE id = ?")->execute([$t, (int)$m['id']]); $n++; }
            else $pdo->prepare("UPDATE vs_dash_mail_out SET tries = ?, status = IF(? >= 3, 'fail', 'wait'), to_addr = IF(? >= 3, NULL, to_addr), error_code = 'SEND' WHERE id = ?")->execute([$t, $t, $t, (int)$m['id']]);
        }
        $pdo->exec("UPDATE vs_alert_events e SET mail_state = 'sent' WHERE mail_state IN ('queued','retry') AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY
                    AND NOT EXISTS (SELECT 1 FROM vs_dash_mail_out m WHERE m.context = 'alert' AND JSON_EXTRACT(m.ref_json, '$.alert') = e.id AND m.status <> 'sent')");
    } finally { $pdo->query("SELECT RELEASE_LOCK('vs_docs59_mail')"); }
    return $n;
}
/** Напоминания: «Авария» не принята через 1 и 3 часа, «Тревога» — через 2 часа. */
function vsaReminders(): int {
    $n = 0;
    foreach (vsaDb()->query("SELECT id, level, reminded_n, created_at FROM vs_alert_events WHERE status IN ('new','seen') AND level IN ('alarm','crash') AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY")->fetchAll(PDO::FETCH_ASSOC) as $e) {
        $age = intdiv(time() - (int)strtotime($e['created_at'] . ' UTC'), 60); $k = (int)$e['reminded_n'];
        $due = $e['level'] === 'crash' ? (($k === 0 && $age >= 60) || ($k === 1 && $age >= 180)) : ($k === 0 && $age >= 120);
        if (!$due) continue;
        $ev = vsaEvent((int)$e['id']); $it = $ev ? vsaItem((string)$ev['code']) : null; if (!$it) continue;
        $R = vsaRender($it, $ev);
        foreach (vsaMailTo($it, (string)$e['level']) as $t) {
            $ok = vsaMailSend($t['email'], 'Напоминание: ' . $R['subject'], 'Событие не принято уже ' . $age . " мин. Откройте и нажмите «Принять / Разобрано».\n\n" . $R['text']);
            vsaQueue((int)$e['id'], $t['key'], $t['email'], 'Напоминание: ' . $R['subject'], 'Напоминание', $ok);
        }
        vsaDb()->prepare('UPDATE vs_alert_events SET reminded_n = reminded_n + 1 WHERE id = ?')->execute([(int)$e['id']]); $n++;
    }
    return $n;
}
/**
 * 19-10, ЕДИНЫЙ ПРОТОКОЛ ОТЧЁТОВ БОТОВ: «Боты за сутки» для утренней сводки 08:00 (Владельцу, Бухгалтеру, дубль — на дежурную почту).
 * Источник — отчёты ботов (vs_bot_runs: одна строка на прогон; vs_bots: последний отчёт). Только числа, названия ботов и причины сбоев —
 * без сумм и данных людей. Два лёгких запроса раз в сутки. До миграции botreport62 — без «сделано» (колонки нет).
 */
function vsaBotsDay(): array {
    $pdo = vsaDb(); $out = ['lines' => [], 'sum' => []];
    try { $bots = $pdo->query("SELECT id, code, title, kind, enabled, off_reason, fails_in_row FROM vs_bots WHERE code NOT LIKE '%\\_del' ORDER BY title")->fetchAll(PDO::FETCH_ASSOC); }
    catch (Throwable $e) { return $out; }                                                              // реестра 56 нет
    $q = [];
    foreach (["SELECT bot_id, COUNT(*) n, SUM(status = 'ok') ok, SUM(status = 'warn') warn, SUM(status IN ('error','timeout','killed')) bad, SUM(done_count) done, SUM(error_count) errs FROM vs_bot_runs WHERE started_at > UTC_TIMESTAMP() - INTERVAL 1 DAY AND status NOT IN ('running','skipped') GROUP BY bot_id",
              "SELECT bot_id, COUNT(*) n, SUM(status = 'ok') ok, 0 warn, SUM(status IN ('error','timeout','killed')) bad, 0 done, 0 errs FROM vs_bot_runs WHERE started_at > UTC_TIMESTAMP() - INTERVAL 1 DAY AND status NOT IN ('running','skipped') GROUP BY bot_id"] as $sql) {
        try { foreach ($pdo->query($sql)->fetchAll(PDO::FETCH_ASSOC) as $r) $q[(int)$r['bot_id']] = $r; break; } catch (Throwable $e) { $q = []; }
    }
    $err = []; try { foreach ($pdo->query('SELECT e.bot_id, e.title FROM vs_bot_errors e JOIN (SELECT bot_id, MAX(last_at) m FROM vs_bot_errors WHERE last_at > UTC_TIMESTAMP() - INTERVAL 1 DAY GROUP BY bot_id) x ON x.bot_id = e.bot_id AND x.m = e.last_at')->fetchAll(PDO::FETCH_ASSOC) as $r) $err[(int)$r['bot_id']] = vsaAlClean((string)$r['title'], 90); } catch (Throwable $e) { $err = []; }
    $st = []; try { $st = $pdo->query('SELECT bot_code, state FROM vs_alert_watch')->fetchAll(PDO::FETCH_KEY_PAIR); } catch (Throwable $e) { $st = []; }
    $n = ['all' => 0, 'ok' => 0, 'warn' => 0, 'bad' => 0, 'silent' => 0, 'off' => 0, 'runs' => 0, 'done' => 0]; $badL = []; $offL = []; $silL = [];
    foreach ($bots as $b) {
        $n['all']++; $r = $q[(int)$b['id']] ?? null; $name = '«' . vsaAlClean((string)$b['title'], 60) . '»';
        if ($r) { $n['runs'] += (int)$r['n']; $n['done'] += (int)$r['done']; }
        if (!(int)$b['enabled']) { $n['off']++; $offL[] = $name . ' — ' . vsaAlClean((string)($b['off_reason'] ?: 'выключен'), 80); continue; }
        if (($st[$b['code']] ?? '') === 'silent') { $n['silent']++; $silL[] = $name; continue; }
        if ($r && ((int)$r['bad'] > 0 || (int)$b['fails_in_row'] > 0)) { $n['bad']++; $badL[] = $name . ' — сбоев ' . (int)$r['bad'] . ' из ' . (int)$r['n'] . (isset($err[(int)$b['id']]) ? '; причина: ' . $err[(int)$b['id']] : ''); continue; }
        if ($r && ((int)$r['warn'] > 0 || (int)$r['errs'] > 0)) { $n['warn']++; continue; }
        $n['ok']++;
    }
    $L = ['Боты за сутки: всего ' . $n['all'] . '; в порядке — ' . $n['ok'] . '; с замечаниями — ' . $n['warn'] . '; со сбоями — ' . $n['bad'] . '; молчат — ' . $n['silent'] . '; отключены — ' . $n['off'] . '.',
          'Прогонов за сутки: ' . $n['runs'] . ($n['done'] ? '; сделано дел (записей, писем, фото) — ' . $n['done'] : '') . '.'];
    if ($badL) { $L[] = 'Сбои (Главный бот перезапускает; 3 сбоя подряд — отключает):'; foreach (array_slice($badL, 0, 12) as $x) $L[] = '  • ' . $x; if (count($badL) > 12) $L[] = '  • и ещё ' . (count($badL) - 12); }
    if ($silL) $L[] = 'Молчат (не отчитались вовремя): ' . implode(', ', array_slice($silL, 0, 12)) . (count($silL) > 12 ? ' и ещё ' . (count($silL) - 12) : '') . '.';
    if ($offL) { $L[] = 'Отключены — включает только человек («Боты → Все боты → Включить»):'; foreach (array_slice($offL, 0, 12) as $x) $L[] = '  • ' . $x; }
    $L[] = 'Подробно по каждому боту: ' . vsaSite() . '/admin2/?s=botsbeat';
    return ['lines' => $L, 'sum' => $n];
}
/** Сводка 08:00 и 23:50 МСК — Владельцу и Бухгалтеру (письмо приходит ВСЕГДА, даже если всё спокойно). */
function vsaDigest(string $which): bool {
    $msk = new DateTimeImmutable('now', new DateTimeZone('Europe/Moscow'));
    $from = $which === 'am' ? $msk->modify('-1 day')->setTime(23, 50) : $msk->setTime(8, 0);
    $fromUtc = $from->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s');
    $pdo = vsaDb(); $L = vsaCatalog()['levels'] ?? [];
    $st = $pdo->prepare('SELECT level, COUNT(*) n, SUM(repeat_n) r FROM vs_alert_events WHERE created_at >= ? GROUP BY level'); $st->execute([$fromUtc]);
    $cnt = []; foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $x) $cnt[$x['level']] = (int)$x['n'];
    $open = $pdo->query("SELECT id, code, level, data_json, actor_json, created_at, repeat_n FROM vs_alert_events WHERE status IN ('new','seen') AND level IN ('warn','alarm','crash') ORDER BY FIELD(level,'crash','alarm','warn'), id DESC LIMIT 15")->fetchAll(PDO::FETCH_ASSOC);
    $lines = [($which === 'am' ? 'Утренняя' : 'Вечерняя') . ' сводка тревог ВикСейл, ' . $msk->format('d.m.Y H:i') . ' МСК', '',
              'С ' . $from->format('d.m H:i') . ': ' . (array_sum($cnt) ? implode(', ', array_map(fn($l) => ($L[$l] ?? $l) . ' — ' . ($cnt[$l] ?? 0), ['crash', 'alarm', 'warn', 'info'])) : 'событий не было') . '.'];
    $lines[] = ''; $lines[] = $open ? 'Ждут решения (' . count($open) . '):' : 'Нерешённых тревог нет.';
    foreach ($open as $o) { $it = vsaItem((string)$o['code']); if (!$it) continue; $o['data'] = json_decode((string)$o['data_json'], true) ?: []; $o['actor'] = json_decode((string)$o['actor_json'], true) ?: [];
        $R = vsaRender($it, $o); $lines[] = '  • ' . ($L[$o['level']] ?? '') . ', ' . vsaMsk($o['created_at'], 'd.m H:i') . ' — ' . $R['title'] . ' (№ ' . (int)$o['id'] . ')'; }
    $w = $pdo->query("SELECT bot_code, state FROM vs_alert_watch")->fetchAll(PDO::FETCH_KEY_PAIR);
    $bad = array_keys(array_filter($w, fn($s) => in_array($s, ['silent', 'off'], true))); $abs = array_keys(array_filter($w, fn($s) => $s === 'absent'));
    $lines[] = ''; $lines[] = 'Сторожа: ' . (count($w) - count($abs) - count($bad)) . ' отчитываются вовремя' . ($bad ? '; НЕ в порядке: ' . implode(', ', array_map('vsaBotName', $bad)) : '') . ($abs ? '; ещё не установлены: ' . count($abs) : '') . '.';
    $nm = (int)$pdo->query("SELECT COUNT(*) FROM vs_dash_mail_out WHERE context = 'alert' AND status = 'fail' AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY")->fetchColumn();
    $lines[] = 'Письма-тревоги: ' . ($nm ? 'не ушло ' . $nm . ' — проверьте почту сайта' : 'все доставлены почтовому сервису') . '.';
    if ($which === 'am') { $bd = vsaBotsDay(); if ($bd['lines']) { $lines[] = ''; foreach ($bd['lines'] as $l) $lines[] = $l; } }   // 19-10: протокол отчётов — все боты за сутки
    $lines[] = 'Хостинг: место — ' . (vsaSet('disk_last') ?: 'не проверено') . '; сертификат до ' . (vsaSet('ssl_last') ?: 'не проверено') . '; резервная копия — ' . (vsaSet('backup_last') ?: 'не проверено') . '.';
    $lines[] = ''; $lines[] = 'Лента: ' . vsaSite() . '/admin2/?s=alerts';
    $subj = 'ВикСейл: ' . ($which === 'am' ? 'утренняя' : 'вечерняя') . ' сводка — ' . ($open ? count($open) . ' ждут решения' : ($bad ? 'есть молчащие сторожа' : 'всё спокойно'));
    $okAny = false;
    foreach (['owner', 'accountant'] as $r) if (($e = vsaEmail($r)) !== '') { $ok = vsaMailSend($e, $subj, implode("\n", $lines)); vsaQueue(0, $r, $e, $subj, implode("\n", $lines), $ok); $okAny = $okAny || $ok; }
    if (($e = vsaOwnerDuty()) !== '') { $ok = vsaMailSend($e, $subj, implode("\n", $lines)); vsaQueue(0, 'extra', $e, $subj, implode("\n", $lines), $ok); $okAny = $okAny || $ok; }   // ОТВЕТЫ ИГОРЯ 18-10: дубль на дежурную почту Владельца
    return $okAny;
}
/* ---------------- 9. ОТЧЁТ О ДЕНЬГАХ ЗА СУТКИ (решение Игоря 17.10) ----------------
 * О каждом поступлении денег письма НЕ шлём. Один раз в день, в 09:00 МСК, отдельное письмо «ВикСейл: деньги за ДД.ММ» — ТОЛЬКО Владельцу и Бухгалтеру:
 * всего поступило, по маршрутам (доска / магазин / доставка), по способам оплаты, число платежей, возвраты, комиссии, чистыми, сравнение со вчера.
 * Аномалии (сверка не сошлась, платёж не по маршруту, крупный возврат) — по-прежнему тревогой сразу. Суммы — только в этом письме и в «Финансах».
 */
if (!defined('VSA_ROUTE_T')) define('VSA_ROUTE_T', ['board' => 'Доска объявлений (услуги ВикСейл)', 'shop' => 'Магазин (товары, номинальный счёт)', 'delivery' => 'Доставка (транзит для служб)']);   // АУДИТ 19-10 — исправлено: const внутри if — фатальная ошибка разбора PHP; заменено на define()
/* АУДИТ 19-10 — исправлено: было vsaRub — совпадало с 41 admin-ads.php (Cannot redeclare) */ function vsaAlRub(int $kop): string { return number_format(intdiv($kop, 100), 0, ',', ' ') . ' ₽'; }
/** Данные дня по Москве. АДАПТЕР (сверить на этапе 0): сначала функция Бухгалтера 31 vsAccMoneyDay($dayMsk), иначе — прямой подсчёт по vs_orders. */
function vsaMoneyDay(string $dayMsk): ?array {
    if (function_exists('vsAccMoneyDay')) { $r = vsAccMoneyDay($dayMsk); return is_array($r) ? $r : null; }   // ['total','count','routes'=>[board|shop|delivery=>[kop,n]],'methods'=>[title=>[kop,n]],'refunds'=>[kop,n],'fees'=>kop]
    try {
        $tz = new DateTimeZone('Europe/Moscow'); $u = new DateTimeZone('UTC');
        $d0 = (new DateTimeImmutable($dayMsk, $tz))->setTimezone($u)->format('Y-m-d H:i:s'); $d1 = (new DateTimeImmutable($dayMsk, $tz))->modify('+1 day')->setTimezone($u)->format('Y-m-d H:i:s');
        // АДАПТЕР: имена колонок кассы 26 — amount_kop, status = 'paid', paid_at, product_type, provider (код платёжной системы), fee_kop (комиссия, если пишется)
        $st = vsaDb()->prepare("SELECT product_type, provider, COUNT(*) n, COALESCE(SUM(amount_kop), 0) kop, COALESCE(SUM(fee_kop), 0) fee FROM vs_orders WHERE status = 'paid' AND paid_at >= ? AND paid_at < ? GROUP BY product_type, provider");
        $st->execute([$d0, $d1]);
        $r = ['total' => 0, 'count' => 0, 'routes' => ['board' => [0, 0], 'shop' => [0, 0], 'delivery' => [0, 0]], 'methods' => [], 'refunds' => [0, 0], 'fees' => 0];
        foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $x) {
            $route = in_array($x['product_type'], ['goods', 'shop_order'], true) ? 'shop' : ($x['product_type'] === 'delivery' ? 'delivery' : 'board');
            $r['routes'][$route][0] += (int)$x['kop']; $r['routes'][$route][1] += (int)$x['n']; $r['total'] += (int)$x['kop']; $r['count'] += (int)$x['n']; $r['fees'] += (int)$x['fee'];
            $m = function_exists('vspsTitle') ? vspsTitle((string)$x['provider']) : (string)$x['provider'];
            $r['methods'][$m] = [($r['methods'][$m][0] ?? 0) + (int)$x['kop'], ($r['methods'][$m][1] ?? 0) + (int)$x['n']];
        }
        $st = vsaDb()->prepare("SELECT COUNT(*), COALESCE(SUM(refund_kop), 0) FROM vs_orders WHERE refunded_at >= ? AND refunded_at < ?");   // АДАПТЕР: возвраты кассы 26
        $st->execute([$d0, $d1]); [$rn, $rk] = $st->fetch(PDO::FETCH_NUM) ?: [0, 0]; $r['refunds'] = [(int)$rk, (int)$rn];
        return $r;
    } catch (Throwable $e) { error_log('alerts62 money day: ' . get_class($e)); return null; }
}
/** Собрать письмо «деньги за день». $day — дата МСК (по умолчанию вчера). */
function vsaMoneyLetter(?string $day = null, ?array $D = null, ?array $Y = null): array {
    $tz = new DateTimeZone('Europe/Moscow'); $day = $day ?: (new DateTimeImmutable('yesterday', $tz))->format('Y-m-d');
    $prev = (new DateTimeImmutable($day, $tz))->modify('-1 day')->format('Y-m-d'); $dm = (new DateTimeImmutable($day, $tz))->format('d.m');
    $D = $D ?? vsaMoneyDay($day); $Y = $Y ?? vsaMoneyDay($prev);
    $subj = 'ВикСейл: деньги за ' . $dm;
    if (!$D) return ['subject' => $subj, 'text' => "Деньги ВикСейл за " . $dm . ": данные кассы не прочитались.\nПричина: учёт кассы недоступен — проверьте раздел «Финансы → Сводка».\nБот-диспетчер повторит завтра."];
    $cmp = function (int $a, int $b): string { if ($b <= 0) return $a > 0 ? 'вчера поступлений не было' : 'вчера тоже 0'; $p = (int)round(($a - $b) * 100 / $b); return 'вчера ' . vsaAlRub($b) . ', ' . ($p >= 0 ? '+' : '') . $p . ' %'; };
    $L = ['Деньги ВикСейл за ' . (new DateTimeImmutable($day, $tz))->format('d.m.Y') . ' (сутки по Москве, 00:00–24:00)', '',
          'Поступило всего: ' . vsaAlRub((int)$D['total']) . ' — платежей: ' . (int)$D['count'] . ' (' . $cmp((int)$D['total'], (int)($Y['total'] ?? 0)) . ')', 'По маршрутам:'];
    foreach (VSA_ROUTE_T as $k => $t) { $x = $D['routes'][$k] ?? [0, 0]; $L[] = '  • ' . $t . ': ' . vsaAlRub((int)$x[0]) . ' — ' . (int)$x[1] . ' плат.'; }
    if (!empty($D['methods'])) $L[] = 'По способам оплаты: ' . implode(', ', array_map(fn($m, $x) => $m . ' ' . vsaAlRub((int)$x[0]) . ' (' . (int)$x[1] . ')', array_keys($D['methods']), $D['methods']));
    $L[] = 'Возвраты: ' . (int)$D['refunds'][1] . ' на ' . vsaAlRub((int)$D['refunds'][0]) . ' (вчера ' . (int)($Y['refunds'][1] ?? 0) . ' на ' . vsaAlRub((int)($Y['refunds'][0] ?? 0)) . ')';
    $L[] = 'Комиссии платёжных систем: ' . vsaAlRub((int)$D['fees']) . ((int)$D['total'] > 0 ? ' (' . number_format((int)$D['fees'] * 100 / (int)$D['total'], 1, ',', '') . ' %)' : '');
    $L[] = 'Чистыми (поступило − возвраты − комиссии): ' . vsaAlRub((int)$D['total'] - (int)$D['refunds'][0] - (int)$D['fees']);
    $L[] = '';
    try { $st = vsaDb()->prepare("SELECT COUNT(*) FROM vs_alert_events WHERE money = 1 AND level IN ('alarm','crash') AND created_at >= ? AND created_at < ?");
          $st->execute([(new DateTimeImmutable($day, $tz))->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s'), (new DateTimeImmutable($day, $tz))->modify('+1 day')->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s')]);
          $n = (int)$st->fetchColumn(); } catch (Throwable $e) { $n = 0; }
    $L[] = 'Тревог по деньгам за сутки: ' . ($n ? $n . ' — смотрите ленту «Тревоги и уведомления»' : 'не было');
    $L[] = 'Подробно (после входа и кода «Финансов»): ' . vsaSite() . '/admin2/?s=fin_summary';
    $L[] = '';
    $L[] = 'Письмо приходит раз в сутки в 09:00 МСК только Владельцу и Бухгалтеру. О каждом платеже отдельных писем нет — тревога придёт сразу, только если что-то не так.';
    return ['subject' => $subj, 'text' => implode("\n", $L)];
}
/** Отправить отчёт (бот-диспетчер, 09:00–09:20 МСК). Только Владельцу и Бухгалтеру. Выключатель — настройка money_report (по умолчанию ВКЛ). */
function vsaMoneyReport(): bool {
    if (vsaSet('money_report', '1') !== '1') return true;
    $M = vsaMoneyLetter(); $ok = false;
    foreach (['owner', 'accountant'] as $r) if (($e = vsaEmail($r)) !== '') { $s = vsaMailSend($e, $M['subject'], $M['text']); vsaQueue(0, $r, $e, $M['subject'], '', $s); $ok = $ok || $s; }
    if (($e = vsaOwnerDuty()) !== '') { $s = vsaMailSend($e, $M['subject'], $M['text']); vsaQueue(0, 'extra', $e, $M['subject'], '', $s); $ok = $ok || $s; }   // ОТВЕТЫ ИГОРЯ 18-10: дубль на дежурную почту Владельца
    return $ok;
}
/** Крупный возврат — тревога сразу. Вызывает касса/пакет 60 после подтверждения возврата банком (правка 60.7). Порог — настройка refund_big_rub. */
function vsAlertRefund(int $kop, string $service, int $orderId, ?array $A = null): int {
    $min = (int)vsaSet('refund_big_rub', '5000') * 100;
    if ($min <= 0 || $kop < $min) return 0;
    return vsAlertRaise('pay.refund_big', ['service' => $service, 'order' => (string)$orderId, 'what' => vsaAlRub($kop), 'n' => vsaSet('refund_big_rub', '5000'), 'ref' => 'refbig:' . $orderId . ':' . $kop], $A ? vsaActorFrom($A) : null);
}
/** Уборка: события — 1 год (журнал), отправки — 90 дней. */
function vsaHousekeeping(): void {
    foreach (['DELETE FROM vs_alert_sends WHERE at < UTC_TIMESTAMP() - INTERVAL 90 DAY LIMIT 20000', 'DELETE FROM vs_alert_events WHERE created_at < UTC_TIMESTAMP() - INTERVAL 365 DAY LIMIT 20000'] as $q) {   // АУДИТ 19-10 — исправлено: фигурные скобки вокруг try (для проверки разбором)
        try { vsaDb()->exec($q); } catch (Throwable $e) { error_log('alerts62 housekeeping: ' . get_class($e)); } }
}

}
