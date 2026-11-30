<?php
/**
 * ВикСейл — API ЛК «Настройки» (/account/settings/).
 *   GET   /api/v7/lk/settings                    все настройки, согласия, заблокированные, архивы, флаги
 *   PATCH /api/v7/lk/settings  {changes:{k:v}}   только ключи из белого списка VSLS_SCHEMA, типы проверяются
 *   POST  /api/v7/lk/settings/consent           {type, action:given|withdrawn, details?} → consentLog() ТЗ v7 3.12.1
 *   POST  /api/v7/lk/settings/unsubscribe-all   отозвать marketing + seller_offers, выключить рекламные каналы (1 нажатие)
 *   POST  /api/v7/lk/settings/unblock|block     {user_id}
 *   POST  /api/v7/lk/settings/data-export       запрос архива (152-ФЗ ст. 14; срок ≤ 10 рабочих дней), 1 раз в сутки
 *   POST  /api/v7/lk/settings/clear-history     очистить историю просмотров (только при флаге personalization)
 * Поля ТЗ v7 vs_notif_settings (chat_email, saved_search_email, marketing_email, seller_offers_optin) — ИСТОЧНИК ИСТИНЫ для них;
 * ТЗ-эндпойнт /api/v7/notif-settings продолжает работать с теми же полями. Остальное — vs_user_prefs (sql/settings_install.sql).
 */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
require_once __DIR__ . '/lk-contact-lib.php';   // пакет 42 «Связь и номер» — номер и способ связи живут ТОЛЬКО там (vs_contact_prefs)

/* ======================= АДАПТЕР (заполнить по разведке, этап 0) ======================= */
const VSLS_T_PREFS   = 'vs_user_prefs';
const VSLS_T_NOTIF   = 'vs_notif_settings';     // ТЗ v7 2.12
const VSLS_T_CONS    = 'vs_consents';           // ТЗ v7 2.12
const VSLS_T_BLOCKS  = 'vs_user_blocks';        // если на сайте есть свой чёрный список чата — имя/колонки сюда
const VSLS_T_EXPORTS = 'vs_data_requests';
const VSLS_T_ADDR    = 'vs_user_addresses';     // страница 17 «Адреса»
const VSLS_T_SAVED   = 'vs_saved_searches';     // ТЗ v7 2.12
const VSLS_T_USERS   = 'users';                 // АДАПТЕР: таблица пользователей сайта (id, name)

if (!function_exists('vslsDocVersion')) {
    /** Редакция документа для consentLog (ТЗ v7 3.12.1: конфиг legal_versions). */
    function vslsDocVersion(string $type): string {
        $map = ['marketing' => 'marketing', 'seller_offers' => 'marketing', 'cookie_analytics' => 'cookie', 'publication' => 'publication'];
        return (string)tariff('legal_versions.' . ($map[$type] ?? $type), '2026-10-10');
    }
}
if (!function_exists('vslsConsentLog')) {
    function vslsConsentLog(int $uid, string $type, string $action, ?array $details): void {
        if (function_exists('consentLog') && class_exists('Request') && method_exists('Request', 'current')) {  // АДАПТЕР: функция ТЗ v7
            consentLog($uid, $type, $action, vslsDocVersion($type), $details, Request::current()); return;
        }
        db()->prepare('INSERT INTO ' . VSLS_T_CONS . ' (user_id, type, action, doc_version, details, ip, user_agent, created_at) VALUES (?,?,?,?,?,?,?,UTC_TIMESTAMP())')
            ->execute([$uid, $type, $action, vslsDocVersion($type), $details ? json_encode($details) : null,
                inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '0.0.0.0')) ?: "\0\0\0\0", mb_substr((string)($_SERVER['HTTP_USER_AGENT'] ?? ''), 0, 255)]);
    }
}
if (!function_exists('vslsCity')) {
    /** Проверка города по справочнику сайта → ['name'=>..., 'utc'=>7] или null. АДАПТЕР: таблица городов сайта. */
    function vslsCity(string $name): ?array {
        $known = ['москва' => 3, 'санкт-петербург' => 3, 'норильск' => 7, 'красноярск' => 7, 'новосибирск' => 7, 'екатеринбург' => 5, 'казань' => 3, 'дудинка' => 7];
        $k = mb_strtolower(trim($name));
        return isset($known[$k]) ? ['name' => mb_convert_case($k, MB_CASE_TITLE), 'utc' => $known[$k]] : null;
    }
}
if (!function_exists('vslsTzLabel')) {
    function vslsTzLabel(?string $city): string {
        $c = $city ? vslsCity($city) : null; if (!$c) return 'МСК';
        $d = $c['utc'] - 3; return $d === 0 ? 'МСК' : 'МСК' . ($d > 0 ? '+' : '') . $d;
    }
}
if (!function_exists('vslsNotify')) {
    function vslsNotify(int $uid, string $code, array $vars, string $dedup): void {
        try { if (function_exists('vsNotify')) vsNotify($uid, $code, $vars, $dedup); } catch (Throwable $e) { error_log('vsls notify: ' . $e->getMessage()); }
    }
}
/* ======================= конец АДАПТЕРА ======================= */

/* Белый список: ключ => [тип, значения|длина, значение по умолчанию]. Ключи notif.security/service — НЕТ (нельзя выключить). */
function vslsSchema(array $f): array {
    $s = [];
    $types = ['messages', 'deals', 'ads', 'coins', 'reviews', 'searches', 'favorites', 'news'];   // coins — начисления ВикКойнов (16.10); сгорание — служебное (service)
    $chans = ['site', 'email'];
    if ($f['push']) $chans[] = 'push';
    if ($f['telegram']) $chans[] = 'tg';
    $def = ['messages' => ['site' => 1, 'email' => 1, 'push' => 1, 'tg' => 0], 'deals' => ['site' => 1, 'email' => 1, 'push' => 1, 'tg' => 0],
            'ads' => ['site' => 1, 'email' => 1, 'push' => 0, 'tg' => 0], 'coins' => ['site' => 1, 'email' => 1, 'push' => 0, 'tg' => 0], 'reviews' => ['site' => 1, 'email' => 1, 'push' => 0, 'tg' => 0],
            'searches' => ['site' => 1, 'email' => 1, 'push' => 0, 'tg' => 0], 'favorites' => ['site' => 1, 'email' => 0, 'push' => 0, 'tg' => 0],
            'news' => ['site' => 0, 'email' => 0, 'push' => 0, 'tg' => 0]];
    foreach ($types as $t) foreach ($chans as $c) $s["notif.$t.$c"] = ['bool', null, (bool)$def[$t][$c]];
    $s['notif.offers.site'] = ['bool', null, false];
    $s['support.ask'] = ['bool', null, true];   // 18.10 (ВикДруг v2.2): «Просьбы поддержать ВикСейл» — плашка в кабинете; читает vsSupportAskAllowed()
    if ($f['sms_security']) $s['notif.security.sms'] = ['bool', null, false];   // SMS — ТОЛЬКО безопасность (вход, смена контактов), по желанию; выкл. по умолчанию
    if ($f['quiet_hours']) { $s['quiet.on'] = ['bool', null, true]; $s['quiet.from'] = ['hour', null, '22:00']; $s['quiet.to'] = ['hour', null, '08:00']; }
    if ($f['pause']) $s['pause'] = ['enum', ['off', '1h', 'morning', '3d'], 'off'];
    if ($f['digest']) { $s['digest'] = ['enum', ['daily', 'weekly', 'off'], 'off']; $s['digest.time'] = ['enum', ['08:00', '12:00', '19:00'], '19:00']; }
    $s['privacy.who']    = ['enum', ['all', 'verified'], 'all'];
    $s['privacy.online'] = ['bool', null, true];
    if ($f['noindex']) $s['privacy.noindex'] = ['bool', null, false];
    if ($f['personalization']) $s['privacy.personal'] = ['bool', null, true];
    $s['look.theme']   = ['enum', ['system', 'light', 'dark'], 'system'];
    $s['look.text']    = ['enum', [90, 100, 115, 130], 100];
    $s['look.motion']  = ['bool', null, false];
    $s['look.compact'] = ['bool', null, false];
    $s['a11y.contrast'] = ['bool', null, false];
    $s['a11y.underline'] = ['bool', null, false];
    $s['a11y.big']     = ['bool', null, false];
    $s['region.city']  = ['city', 80, ''];
    $s['region.lang']  = ['enum', ['ru'], 'ru'];
    $s['ads.address_id'] = ['address', null, null];
    $s['ads.negotiable'] = ['bool', null, false];
    if ($f['autorenew']) $s['ads.autorenew'] = ['bool', null, false];
    return $s;
}
/* Поля ТЗ v7 (vs_notif_settings) ⇄ ключи страницы */
const VSLS_TZ_MAP = ['notif.messages.email' => 'chat_email', 'notif.searches.email' => 'saved_search_email', 'notif.news.email' => 'marketing_email', 'notif.offers.site' => 'seller_offers_optin'];
const VSLS_CONSENT_TYPES = ['marketing', 'seller_offers', 'cookie_analytics', 'publication'];

function vslsFlags(): array {
    $f = [];
    foreach (['quiet_hours', 'pause', 'digest', 'noindex', 'personalization', 'autorenew', 'data_export', 'history', 'languages', 'sms_security'] as $k) $f[$k] = vslOn('lk_settings.' . $k);
    if ($f['sms_security'] && !function_exists('vsSmsSend')) $f['sms_security'] = false;   // АДАПТЕР: нет SMS-отправки (реестр подключений 25) — столбца SMS нет
    $f['push'] = vslOn('web_push');          // флаги ТЗ v7 «не включать до команды Игоря»
    $f['telegram'] = vslOn('telegram_bot');
    return $f;
}
function vslsLoadPrefs(int $uid, bool $lock = false): array {
    // Hold the unique user's row before reading a snapshot, including its first creation.
    // Callers use DB::transaction; existing prefs and timestamps are preserved by this no-op.
    if ($lock) db()->prepare('INSERT INTO ' . VSLS_T_PREFS . ' (user_id, prefs, updated_at) VALUES (?, JSON_OBJECT(), UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE user_id = user_id')->execute([$uid]);
    $st = db()->prepare('SELECT prefs FROM ' . VSLS_T_PREFS . ' WHERE user_id = ?' . ($lock ? ' FOR UPDATE' : ''));
    $st->execute([$uid]); $j = $st->fetchColumn();
    $p = $j ? json_decode((string)$j, true) : [];
    return is_array($p) ? $p : [];
}
function vslsNotifRow(int $uid): array {
    $st = db()->prepare('SELECT chat_email, saved_search_email, marketing_email, seller_offers_optin FROM ' . VSLS_T_NOTIF . ' WHERE user_id = ?');
    $st->execute([$uid]); $r = $st->fetch(PDO::FETCH_ASSOC);
    return $r ?: ['chat_email' => 1, 'saved_search_email' => 1, 'marketing_email' => 0, 'seller_offers_optin' => 0];
}
function vslsConsents(int $uid): array {
    $st = db()->prepare('SELECT c.type, c.action, c.doc_version, c.details, c.created_at FROM ' . VSLS_T_CONS . ' c
        JOIN (SELECT type, MAX(id) mid FROM ' . VSLS_T_CONS . ' WHERE user_id = ? GROUP BY type) l ON l.mid = c.id');
    $st->execute([$uid]); $o = [];
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $o[$r['type']] = ['state' => $r['action'], 'at' => vslMsk($r['created_at']), 'version' => $r['doc_version'],
            'details' => $r['type'] === 'publication' && $r['details'] ? json_decode($r['details'], true) : null];
    }
    return $o;
}
function vslsConsentLogList(int $uid): array {
    $st = db()->prepare('SELECT type, action, created_at FROM ' . VSLS_T_CONS . ' WHERE user_id = ? ORDER BY id DESC LIMIT 10');
    $st->execute([$uid]);
    return array_map(fn($r) => ['type' => $r['type'], 'action' => $r['action'], 'at' => vslMsk($r['created_at'])], $st->fetchAll(PDO::FETCH_ASSOC));
}
/** Итоговые значения для ответа: значения по умолчанию ← vs_user_prefs ← поля ТЗ v7. Реклама — только при данном согласии. */
function vslsPrefsOut(int $uid, array $schema, array $cons): array {
    $p = vslsLoadPrefs($uid); $n = vslsNotifRow($uid); $o = [];
    foreach ($schema as $k => $d) $o[$k] = array_key_exists($k, $p) ? $p[$k] : $d[2];
    foreach (VSLS_TZ_MAP as $k => $col) if (array_key_exists($k, $schema)) $o[$k] = (bool)$n[$col];
    $da = db()->prepare('SELECT id FROM ' . VSLS_T_ADDR . ' WHERE user_id = ? AND is_default = 1 AND deleted_at IS NULL LIMIT 1'); $da->execute([$uid]);
    $o['ads.address_id'] = ($x = $da->fetchColumn()) ? (int)$x : null;
    $mk = ($cons['marketing']['state'] ?? '') === 'given';
    foreach ($o as $k => $v) if (str_starts_with($k, 'notif.news.') && !$mk) $o[$k] = false;
    if (($cons['seller_offers']['state'] ?? '') !== 'given') $o['notif.offers.site'] = false;
    $o['pause.until'] = null;
    if (!empty($p['pause.until']) && strtotime($p['pause.until'] . ' UTC') > time()) $o['pause.until'] = vslMsk($p['pause.until']);
    unset($o['pause']); $o['pause'] = $o['pause.until'] ? ($p['pause'] ?? 'off') : 'off';
    return $o;
}
/** Проверка и приведение значения по схеме; ошибка — VslFail 422. */
function vslsCast(string $k, $v, array $d, int $uid) {
    switch ($d[0]) {
        case 'bool': if (!is_bool($v)) throw new VslFail(422, 'BAD_VALUE', ['key' => $k]); return $v;
        case 'enum': if (!in_array($v, $d[1], true)) throw new VslFail(422, 'BAD_VALUE', ['key' => $k]); return $v;
        case 'hour': if (!is_string($v) || !preg_match('/^([01]\d|2[0-3]):00$/', $v)) throw new VslFail(422, 'BAD_VALUE', ['key' => $k]); return $v;
        case 'city':
            $t = vslText($v, (int)$d[1]); $c = $t !== '' ? vslsCity($t) : null;
            if (!$c) throw new VslFail(422, 'BAD_CITY'); return $c['name'];
        case 'address':
            if ($v === null) return null;
            $id = (is_int($v) && $v > 0) ? $v : 0; if (!$id) throw new VslFail(422, 'BAD_VALUE', ['key' => $k]);
            $st = db()->prepare('SELECT id FROM ' . VSLS_T_ADDR . ' WHERE id = ? AND user_id = ? AND deleted_at IS NULL'); $st->execute([$id, $uid]);
            if (!$st->fetchColumn()) throw new VslFail(422, 'BAD_ADDRESS'); return $id;
    }
    throw new VslFail(422, 'BAD_KEY', ['key' => $k]);
}
function vslsPauseUntil(string $p, ?string $city): ?string {
    if ($p === 'off') return null;
    $c = $city ? vslsCity($city) : null; $tz = new DateTimeZone(sprintf('%+03d:00', $c['utc'] ?? 3));
    $now = new DateTimeImmutable('now', $tz);
    $u = match ($p) { '1h' => $now->modify('+1 hour'), '3d' => $now->modify('+3 days'),
        default => ($now->format('H') < '08' ? $now : $now->modify('+1 day'))->setTime(8, 0) };
    return $u->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s');
}
/** Сохранить изменения (внутри транзакции). Возвращает список изменённых ключей. */
function vslsApply(int $uid, array $changes, array $schema, array $cons): array {
    $p = vslsLoadPrefs($uid, true); $tz = []; $done = [];
    foreach ($changes as $k => $v) {
        if (!is_string($k) || !isset($schema[$k])) throw new VslFail(422, 'BAD_KEY', ['key' => (string)$k]);
        $v = vslsCast($k, $v, $schema[$k], $uid);
        if (str_starts_with($k, 'notif.news.') && $v === true && ($cons['marketing']['state'] ?? '') !== 'given') throw new VslFail(422, 'MARKETING_REQUIRES_CONSENT');
        if ($k === 'notif.offers.site' && $v === true && ($cons['seller_offers']['state'] ?? '') !== 'given') throw new VslFail(422, 'MARKETING_REQUIRES_CONSENT');
        if ($k === 'pause') { $p['pause'] = $v; $p['pause.until'] = vslsPauseUntil($v, $p['region.city'] ?? null); $done[] = $k; continue; }
        if ($k === 'ads.address_id') {   // единый источник — флаг is_default в таблице адресов (страница 17), в prefs не храним
            db()->prepare('UPDATE ' . VSLS_T_ADDR . ' SET is_default = (id <=> ?) WHERE user_id = ? AND deleted_at IS NULL')->execute([$v, $uid]);
            $done[] = $k; continue;
        }
        if (isset(VSLS_TZ_MAP[$k])) $tz[VSLS_TZ_MAP[$k]] = $v ? 1 : 0;
        $p[$k] = $v; $done[] = $k;
    }
    db()->prepare('INSERT INTO ' . VSLS_T_PREFS . ' (user_id, prefs, updated_at) VALUES (?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE prefs = VALUES(prefs), updated_at = UTC_TIMESTAMP()')
        ->execute([$uid, json_encode($p, JSON_UNESCAPED_UNICODE)]);
    if ($tz) {
        $cols = array_keys($tz);   // имена колонок — только из константы VSLS_TZ_MAP
        $sql = 'INSERT INTO ' . VSLS_T_NOTIF . ' (user_id, ' . implode(', ', $cols) . ') VALUES (?' . str_repeat(', ?', count($cols)) . ') ON DUPLICATE KEY UPDATE ' .
            implode(', ', array_map(fn($c) => "$c = VALUES($c)", $cols));
        db()->prepare($sql)->execute(array_merge([$uid], array_values($tz)));
    }
    return $done;
}
/** Имя другого пользователя маской «Иван П.»; похоже на почту/телефон — «Пользователь» (ревью 3). */
function vslsName($n): string {
    $n = vslText((string)$n, 80);
    if ($n === '' || str_contains($n, '@') || preg_match('/\d{5,}/', preg_replace('/\D/', '', $n) ?? '')) return 'Пользователь';
    $p = explode(' ', $n); $first = mb_substr($p[0], 0, 40);
    return (isset($p[1]) && $p[1] !== '') ? $first . ' ' . mb_strtoupper(mb_substr($p[1], 0, 1)) . '.' : $first;
}
function vslsBlocked(int $uid): array {
    $st = db()->prepare('SELECT b.blocked_id, b.created_at, u.name FROM ' . VSLS_T_BLOCKS . ' b JOIN ' . VSLS_T_USERS . ' u ON u.id = b.blocked_id WHERE b.user_id = ? ORDER BY b.created_at DESC LIMIT 200');
    $st->execute([$uid]);
    /* о другом человеке — только «Иван П.» (152-ФЗ, как в 07/08) и дата блокировки */
    return array_map(fn($r) => ['id' => (int)$r['blocked_id'], 'name' => vslsName($r['name']), 'since' => vslMsk($r['created_at'])], $st->fetchAll(PDO::FETCH_ASSOC));
}
function vslsExports(int $uid): array {
    db()->prepare("UPDATE " . VSLS_T_EXPORTS . " SET status = 'expired' WHERE user_id = ? AND status = 'ready' AND expires_at < UTC_TIMESTAMP()")->execute([$uid]);
    $st = db()->prepare('SELECT id, status, created_at, expires_at FROM ' . VSLS_T_EXPORTS . ' WHERE user_id = ? ORDER BY id DESC LIMIT 3');
    $st->execute([$uid]);
    return array_map(fn($r) => ['id' => (int)$r['id'], 'status' => $r['status'], 'created_at' => vslMsk($r['created_at']), 'expires_at' => vslMsk($r['expires_at']),
        'url' => $r['status'] === 'ready' ? '/account/settings/export?id=' . (int)$r['id'] : null], $st->fetchAll(PDO::FETCH_ASSOC));
}

/* ======================= маршруты ======================= */
$uid = vslUid();
$act = vslAct();
$m   = $_SERVER['REQUEST_METHOD'] ?? '';
$f   = vslsFlags();
$schema = vslsSchema($f);

if ($act === 'settings' && $m === 'GET') {
    $cons = vslsConsents($uid); $p = vslsPrefsOut($uid, $schema, $cons);
    $addr = db()->prepare('SELECT id, label FROM ' . VSLS_T_ADDR . ' WHERE user_id = ? AND deleted_at IS NULL ORDER BY is_default DESC, id LIMIT 10'); $addr->execute([$uid]);
    $ss = db()->prepare('SELECT COUNT(*) FROM ' . VSLS_T_SAVED . ' WHERE user_id = ?'); $ss->execute([$uid]);
    $hist = [];
    if ($f['history']) {
        $h = db()->prepare("SELECT action, meta, created_at FROM vs_lk_audit WHERE user_id = ? AND action LIKE 'settings.%' AND created_at > UTC_TIMESTAMP() - INTERVAL 90 DAY ORDER BY id DESC LIMIT 15");
        $h->execute([$uid]);
        foreach ($h->fetchAll(PDO::FETCH_ASSOC) as $r) { $mt = json_decode((string)$r['meta'], true) ?: []; $hist[] = ['at' => vslMsk($r['created_at']), 'text' => vslText((string)($mt['text'] ?? 'Изменены настройки'), 200)]; }
    }
    vslOk(['prefs' => $p, 'consents' => $cons, 'consent_log' => vslsConsentLogList($uid), 'blocked' => vslsBlocked($uid),
        'exports' => $f['data_export'] ? vslsExports($uid) : [], 'addresses' => array_map(fn($a) => ['id' => (int)$a['id'], 'label' => vslText((string)$a['label'], 40)], $addr->fetchAll(PDO::FETCH_ASSOC)),
        'saved_searches' => (int)$ss->fetchColumn(), 'tz_label' => vslsTzLabel($p['region.city'] ?? null), 'history' => $hist, 'flags' => $f,
        'contact' => vscContactGet($uid), 'contact_flags' => ['protected_live' => vscProtectedLive()]]);
}

if ($act === 'settings' && $m === 'PATCH') {
    $in = vslInput(['PATCH']);
    $ch = $in['changes'] ?? null;
    if (!is_array($ch) || !$ch || count($ch) > 40) vslErr(422, 'BAD_INPUT');
    vslRate('settings_patch', $uid, 120, 600);
    $cons = vslsConsents($uid);
    $done = DB::transaction(fn() => vslsApply($uid, $ch, $schema, $cons));
    vslAudit($uid, 'settings.change', ['keys' => $done, 'text' => 'Изменено: ' . implode(', ', array_slice($done, 0, 6))]);
    $p = vslsPrefsOut($uid, $schema, $cons);
    vslOk(['prefs' => $p, 'tz_label' => vslsTzLabel($p['region.city'] ?? null)]);
}

if ($act === 'consent' && $m === 'POST') {
    $in = vslInput();
    $type = (string)($in['type'] ?? ''); $action = (string)($in['action'] ?? '');
    if (!in_array($type, VSLS_CONSENT_TYPES, true) || !in_array($action, ['given', 'withdrawn'], true)) vslErr(422, 'BAD_INPUT');
    vslRate('consent', $uid, 30, 600);
    $details = null;
    if ($type === 'publication') {
        $d = is_array($in['details'] ?? null) ? $in['details'] : [];
        $details = []; foreach (['name', 'city', 'photo', 'phone'] as $k) $details[$k] = !empty($d[$k]) ? 1 : 0;
        $action = 'given';
    }
    DB::transaction(function () use ($uid, $type, $action, $details, $schema) {
        vslsConsentLog($uid, $type, $action, $details);
        $off = [];
        if ($type === 'marketing' && $action === 'withdrawn') foreach ($schema as $k => $_) if (str_starts_with($k, 'notif.news.')) $off[$k] = false;
        if ($type === 'seller_offers') $off['notif.offers.site'] = $action === 'given';
        if ($type === 'publication' && !$details['phone'] && ($c = vscContactGet($uid)) && $c['phone_mode'] === 'shown')   // убрал телефон из согласия → номер скрыт везде
            vscContactSet($uid, 'hidden', $c['contact_mode'] === 'calls' && !vscProtectedLive() ? 'both' : $c['contact_mode'], 'settings', false);
        if ($off) vslsApply($uid, $off, $schema, ['marketing' => ['state' => 'given'], 'seller_offers' => ['state' => 'given']]);
    });
    vslAudit($uid, 'settings.consent', ['type' => $type, 'action' => $action, 'text' => 'Согласие ' . $type . ': ' . ($action === 'given' ? 'дано' : 'отозвано')]);
    $cons = vslsConsents($uid);
    vslOk(['consents' => $cons, 'consent_log' => vslsConsentLogList($uid), 'prefs' => vslsPrefsOut($uid, $schema, $cons), 'contact' => vscContactGet($uid)]);
}

if ($act === 'unsubscribe-all' && $m === 'POST') {
    vslInput();
    vslRate('unsub_all', $uid, 10, 3600);
    $cons = vslsConsents($uid);
    DB::transaction(function () use ($uid, $cons, $schema) {
        foreach (['marketing', 'seller_offers'] as $t) if (($cons[$t]['state'] ?? '') === 'given') vslsConsentLog($uid, $t, 'withdrawn', ['via' => 'settings_unsubscribe_all']);
        $off = []; foreach ($schema as $k => $_) if (str_starts_with($k, 'notif.news.') || $k === 'notif.offers.site') $off[$k] = false;
        vslsApply($uid, $off, $schema, $cons);
    });
    vslAudit($uid, 'settings.unsubscribe_all', ['text' => 'Отписка от всей рекламы']);
    $cons = vslsConsents($uid);
    vslOk(['consents' => $cons, 'consent_log' => vslsConsentLogList($uid), 'prefs' => vslsPrefsOut($uid, $schema, $cons)]);
}

if (($act === 'unblock' || $act === 'block') && $m === 'POST') {
    $in = vslInput(); $bid = vslId($in['user_id'] ?? null);
    if ($bid === $uid) vslErr(422, 'BAD_INPUT');
    vslRate('block_toggle', $uid, 30, 600);
    if ($act === 'unblock') {
        $st = db()->prepare('DELETE FROM ' . VSLS_T_BLOCKS . ' WHERE user_id = ? AND blocked_id = ?'); $st->execute([$uid, $bid]);
        if (!$st->rowCount()) vslErr(404, 'NOT_BLOCKED');
    } else {
        $ex = db()->prepare('SELECT 1 FROM ' . VSLS_T_USERS . ' WHERE id = ?'); $ex->execute([$bid]); if (!$ex->fetchColumn()) vslErr(404, 'NOT_FOUND');
        db()->prepare('INSERT IGNORE INTO ' . VSLS_T_BLOCKS . ' (user_id, blocked_id, created_at) VALUES (?, ?, UTC_TIMESTAMP())')->execute([$uid, $bid]);
    }
    vslAudit($uid, 'settings.' . $act, ['user' => $bid, 'text' => $act === 'unblock' ? 'Пользователь разблокирован' : 'Пользователь заблокирован']);
    vslOk(['ok' => true]);
}

if ($act === 'data-export' && $m === 'POST') {
    if (!$f['data_export']) vslErr(403, 'NOT_AVAILABLE');
    vslInput();
    $st = db()->prepare("SELECT COUNT(*) FROM " . VSLS_T_EXPORTS . " WHERE user_id = ? AND status IN ('new','processing')"); $st->execute([$uid]);
    if ((int)$st->fetchColumn() > 0) vslErr(409, 'EXPORT_PENDING');
    vslRate('data_export', $uid, 1, 86400);
    db()->prepare("INSERT INTO " . VSLS_T_EXPORTS . " (user_id, kind, status, created_at) VALUES (?, 'export', 'new', UTC_TIMESTAMP())")->execute([$uid]);
    vslAudit($uid, 'settings.data_export', ['text' => 'Запрошен архив данных']);
    vslsNotify($uid, 'data_export_requested', [], 'data_export:' . $uid . ':' . date('Ymd'));
    vslOk(['exports' => vslsExports($uid)]);
}

if ($act === 'clear-history' && $m === 'POST') {
    if (!$f['personalization']) vslErr(403, 'NOT_AVAILABLE');
    vslInput();
    vslRate('clear_history', $uid, 5, 3600);
    if (function_exists('vsViewHistoryClear')) vsViewHistoryClear($uid);   // АДАПТЕР: появится вместе с рекомендациями
    vslAudit($uid, 'settings.clear_history', ['text' => 'Очищена история просмотров']);
    vslOk(['ok' => true]);
}

$known = in_array($act, ['settings', 'consent', 'unsubscribe-all', 'unblock', 'block', 'data-export', 'clear-history'], true);
vslErr($known ? 405 : 404, $known ? 'METHOD' : 'NOT_FOUND');

/* Для Notifier (тихие часы, пауза, каналы) — отдельный файл api/lk-settings-notify.php, подключается в Notifier::send (PROTOCOL, этап 4). */
