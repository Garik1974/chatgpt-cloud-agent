<?php
/**
 * ВикСейл — ОБЩИЙ компонент ядра админки «Центр уведомлений» v1.0 (16.10.2026, поставлен пакетом 53). Для ВСЕХ пакетов.
 *
 *   require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';
 *   vsAdminNotify('ad_request', 'Новая заявка на рекламу', '/admin/ads-manager.php?tab=requests&id=123',
 *                 ['owner', 'ads'], 'ООО «Ромашка» · места: главная', 'ad_request:123', 'warn');
 *
 * В шапке КАЖДОЙ страницы админки (adminLayoutStart) — колокольчик со счётчиком (красный, мигает при непрочитанных), липкая плашка
 * «Новая заявка на рекламу — Открыть» и звук по желанию (patch/EDITS_admin_layout.txt). Письмо и Telegram администратору — под выключателями
 * admin_notify.email / admin_notify.telegram (ключ бота и chat_id — экран «Подключения» пакета 74, НЕ в коде).
 * Без ПДн в заголовке/тексте (только названия компаний, номера заявок). Ссылка — только свой путь /admin/…
 */
declare(strict_types=1);

if (!function_exists('vsAdminNotify')) {

if (!defined('VSAN_KINDS')) define('VSAN_KINDS', [   // вид → [подпись, значок, роли по умолчанию]
    'ad_request' => ['Заявка на рекламу', 'mega', ['owner', 'ads']], 'ad_moderation' => ['Реклама на проверку', 'check', ['owner', 'ads']],
    'ad_review' => ['Подозрительные переходы', 'alert', ['owner', 'ads']], 'ad_domain' => ['Сайт рекламодателя на проверку', 'link', ['owner', 'ads']],
    'ad_refund' => ['Возврат остатка рекламы', 'money', ['owner']], 'shop_complaint' => ['Жалоба магазина на рекламу', 'alert', ['owner', 'ads']],
    'biz_request' => ['Заявка бизнеса', 'biz', ['owner']], 'payout' => ['Вывод денег', 'money', ['owner', 'accountant']],
    'complaint' => ['Жалоба', 'alert', ['owner', 'moder']], 'suspicious' => ['Подозрительное действие', 'alert', ['owner']],
]);
if (!defined('VSAN_ROLES')) define('VSAN_ROLES', ['owner', 'ads', 'accountant', 'moder', 'support', 'admin']);

function vsanDb(): PDO { return db(); }                                                                          // АДАПТЕР: PDO сайта
/** Настройка центра уведомлений: сначала таблица (правит Владелец в окне колокольчика), иначе конфиг. Письмо по умолчанию ВКЛ (решение Игоря 16.10). */
function vsanSetting(string $k, string $def = ''): string {
    static $c = null;
    if ($c === null) { $c = []; try { foreach (vsanDb()->query('SELECT k, v FROM vs_admin_notify_settings')->fetchAll(PDO::FETCH_ASSOC) as $r) $c[$r['k']] = (string)$r['v']; } catch (Throwable $e) { $c = []; } }
    return $c[$k] ?? (string)(function_exists('tariff') ? tariff('admin_notify.' . $k, $def) : $def);
}
function vsanOn(string $k): bool { return vsanSetting($k . '_on', $k === 'email' ? '1' : '0') === '1'; }
/* ОТВЕТЫ ИГОРЯ 18-10: адрес по умолчанию — ОСНОВНАЯ почта Владельца из ядра VsOwnerCfg (owner_email); запасного адреса в коде нет (19.10). */
function vsanOwnerMain(): string { $m = function_exists('vsOwnerMails') ? (vsOwnerMails(false)[0] ?? '') : ''; return $m; }   // 19.10: личной почты в коде нет — только конфиг (VsOwnerCfg)
function vsAdminNotifyEmailTo(): string { $d = vsanOwnerMain(); $e = vsanSetting('email_to', $d); return filter_var($e, FILTER_VALIDATE_EMAIL) ? $e : $d; }
/** ОТВЕТЫ ИГОРЯ 18-10: кому уходит письмо уведомления для Владельца — адрес центра (email_to) + ДЕЖУРНАЯ почта Владельца (owner_email_duty
 *  из VsOwnerCfg). Только уведомления; коды входа/подтверждения этот центр не шлёт. Без дублей, только валидные адреса. */
function vsAdminNotifyOwnerMails(): array {
    $out = [strtolower(vsAdminNotifyEmailTo())];
    foreach (function_exists('vsOwnerMails') ? vsOwnerMails(true) : [] as $m) { $m = strtolower((string)$m); if (filter_var($m, FILTER_VALIDATE_EMAIL) && !in_array($m, $out, true)) $out[] = $m; }
    return $out;
}
/** Сохранить настройки (только Владелец — проверяет API). */
function vsAdminNotifySave(array $in, int $adminId): array {
    $email = trim((string)($in['email_to'] ?? ''));
    if (!filter_var($email, FILTER_VALIDATE_EMAIL) || strlen($email) > 190 || preg_match('/[\r\n]/', $email)) return ['error' => 'BAD_EMAIL'];
    $st = vsanDb()->prepare('INSERT INTO vs_admin_notify_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = UTC_TIMESTAMP()');
    $st->execute(['email_to', $email, $adminId]);
    $st->execute(['email_on', '1', $adminId]);                                                             // письмо выключить нельзя (решение Игоря) — только сменить адрес
    $st->execute(['telegram_on', !empty($in['telegram_on']) ? '1' : '0', $adminId]);
    return ['ok' => true];
}
function vsanClean(string $s, int $max): string {
    $s = preg_replace('/[\x00-\x1F\x7F\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}]/u', ' ', $s) ?? '';
    return mb_substr(trim(strip_tags($s)), 0, $max);
}
/**
 * Создать уведомление. Возвращает id (или 0 — повтор по $ref / ошибка). Никогда не бросает исключение: уведомление не должно ломать основное действие.
 */
function vsAdminNotify(string $kind, string $title, string $link, array $roles = [], string $text = '', string $ref = '', string $severity = 'info'): int {
    try {
        // Only the two existing package59 login/security destinations are added.
        $loginLinks = ['/admin2/?s=owner_audit', '/admin2/?s=security'];
        if (!preg_match('/^[a-z_]{2,24}$/', $kind)
            || (!preg_match('~^/admin/[A-Za-z0-9/_\-.?=&%#]{0,280}$~', $link)
                && !in_array($link, $loginLinks, true))) return 0;
        $roles = array_values(array_intersect($roles ?: (VSAN_KINDS[$kind][2] ?? ['owner']), VSAN_ROLES)) ?: ['owner'];
        $sev = in_array($severity, ['info', 'warn', 'bad'], true) ? $severity : 'info';
        $st = vsanDb()->prepare('INSERT IGNORE INTO vs_admin_notify (kind, severity, title, text, link, roles_json, ref, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())');
        $st->execute([$kind, $sev, vsanClean($title, 160), $text !== '' ? vsanClean($text, 300) : null, $link, json_encode($roles), $ref !== '' ? mb_substr($ref, 0, 64) : null]);
        $id = (int)vsanDb()->lastInsertId(); if ($id < 1 || $st->rowCount() < 1) return 0;
        $sent = [];
        if (vsanOn('email')) $sent['email'] = vsanEmail($title, $text, $link, $roles) ? 'ok' : 'fail';   // ОТВЕТЫ ИГОРЯ 18-10: + дежурная почта, если уведомление для Владельца
        if (vsanOn('telegram')) $sent['telegram'] = vsanTelegram($title, $text, $link) ? 'ok' : 'fail';
        if ($sent) vsanDb()->prepare('UPDATE vs_admin_notify SET sent_json = ? WHERE id = ?')->execute([json_encode($sent), $id]);
        return $id;
    } catch (Throwable $e) { error_log('admin notify: ' . get_class($e)); return 0; }
}
function vsanSite(): string { return rtrim((string)(function_exists('tariff') ? tariff('site.base_url', 'https://viksale.ru') : 'https://viksale.ru'), '/'); }
/** Письмо администратору (АДАПТЕР: почта сайта vsMailSend, адрес — настройка admin_notify.email_to). Только заголовок, текст без ПДн и ссылка. */
function vsanEmail(string $title, string $text, string $link, array $roles = ['owner']): bool {
    $list = in_array('owner', $roles, true) ? vsAdminNotifyOwnerMails() : [vsAdminNotifyEmailTo()];   // ОТВЕТЫ ИГОРЯ 18-10: основная/адрес центра + дежурная
    $subj = 'ВикСейл: ' . vsanClean($title, 120);
    $body = vsanClean($title, 160) . "\n" . vsanClean($text, 300) . "\n\nОткрыть: " . vsanSite() . $link . "\n\n— Центр уведомлений админки ВикСейл";
    $ok = false;
    foreach ($list as $to) {
        try {
            if (function_exists('vsMailSend')) { $ok = (bool)vsMailSend($to, $subj, $body) || $ok; continue; }   // АДАПТЕР: почта сайта (очередь, SPF/DKIM)
            $from = 'no-reply@' . (parse_url(vsanSite(), PHP_URL_HOST) ?: 'viksale.ru');                       // запасной путь — mail() хостинга
            $ok = mail($to, '=?UTF-8?B?' . base64_encode($subj) . '?=', $body, "From: {$from}\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: 8bit") || $ok;
        } catch (Throwable $e) { error_log('admin notify mail: ' . get_class($e)); }
    }
    return $ok;
}
/** Telegram администратору: токен бота и chat_id — ТОЛЬКО экран «Подключения» (пакет 74, «Telegram-бот администрации»), не в коде. Таймаут 3 с, без повторов.
 *  19.10 исправлено: был вызов несуществующего Integrations::get('telegram_admin') — канал никогда не работал. */
function vsanTelegram(string $title, string $text, string $link): bool {
    if (!function_exists('vsConnSecret') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/connect/VsConnect.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/connect/VsConnect.php';
    if (!function_exists('vsConnSecret')) return false;                                                          // пакета 74 нет — канал молчит
    $tok = (string)(vsConnSecret('tga.admin', 'bot_token') ?? ''); $chat = (string)(vsConnSecret('tga.admin', 'chat_id') ?? '');
    if (!preg_match('/^\d{5,12}:[A-Za-z0-9_-]{30,50}$/', $tok) || !preg_match('/^-?\d{4,20}$/', $chat) || !function_exists('curl_init')) return false;
    $ch = curl_init('https://api.telegram.org/bot' . $tok . '/sendMessage');
    curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 3, CURLOPT_CONNECTTIMEOUT => 2,
        CURLOPT_POSTFIELDS => http_build_query(['chat_id' => $chat, 'text' => vsanClean($title, 160) . "\n" . vsanClean($text, 300) . "\n" . vsanSite() . $link, 'disable_web_page_preview' => 1])]);
    $ok = curl_exec($ch) !== false && (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE) === 200; curl_close($ch);
    return $ok;
}
/** Уведомления для сотрудника (по его роли): новые после $sinceId, непрочитанные, последние 30. */
function vsAdminNotifyList(int $adminId, string $role, int $sinceId = 0): array {
    $role = in_array($role, VSAN_ROLES, true) ? $role : 'owner';
    $st = vsanDb()->prepare("SELECT n.id, n.kind, n.severity, n.title, n.text, n.link, n.created_at, (r.admin_id IS NOT NULL) is_read
                             FROM vs_admin_notify n LEFT JOIN vs_admin_notify_read r ON r.notify_id = n.id AND r.admin_id = ?
                             WHERE JSON_CONTAINS(n.roles_json, JSON_QUOTE(?)) AND n.created_at > (UTC_TIMESTAMP() - INTERVAL 180 DAY)
                             ORDER BY n.id DESC LIMIT 30");
    $st->execute([$adminId, $role]); $items = $st->fetchAll(PDO::FETCH_ASSOC);
    $c = vsanDb()->prepare("SELECT COUNT(*) FROM vs_admin_notify n LEFT JOIN vs_admin_notify_read r ON r.notify_id = n.id AND r.admin_id = ?
                            WHERE r.admin_id IS NULL AND JSON_CONTAINS(n.roles_json, JSON_QUOTE(?)) AND n.created_at > (UTC_TIMESTAMP() - INTERVAL 180 DAY)");
    $c->execute([$adminId, $role]);
    foreach ($items as &$i) { $i['id'] = (int)$i['id']; $i['is_read'] = (bool)$i['is_read']; $i['new'] = $i['id'] > $sinceId && !$i['is_read']; $i['label'] = VSAN_KINDS[$i['kind']][0] ?? 'Событие'; } unset($i);
    $out = ['unread' => (int)$c->fetchColumn(), 'items' => $items, 'last_id' => $items ? $items[0]['id'] : $sinceId];
    if ($role === 'owner') $out['settings'] = ['email_to' => vsAdminNotifyEmailTo(), 'email_on' => true, 'telegram_on' => vsanOn('telegram'),
        'email_duty' => array_values(array_diff(vsAdminNotifyOwnerMails(), [strtolower(vsAdminNotifyEmailTo())]))];   // ОТВЕТЫ ИГОРЯ 18-10: дежурная (только из конфига, в окне не меняется)
    return $out;
}
function vsAdminNotifyRead(int $adminId, array $ids): void {
    $st = vsanDb()->prepare('INSERT IGNORE INTO vs_admin_notify_read (notify_id, admin_id, read_at) VALUES (?, ?, UTC_TIMESTAMP())');
    foreach (array_slice(array_unique(array_map('intval', $ids)), 0, 200) as $id) if ($id > 0) $st->execute([$id, $adminId]);
}
function vsAdminNotifyReadAll(int $adminId, string $role): void {
    $role = in_array($role, VSAN_ROLES, true) ? $role : 'owner';
    vsanDb()->prepare('INSERT IGNORE INTO vs_admin_notify_read (notify_id, admin_id, read_at) SELECT n.id, ?, UTC_TIMESTAMP() FROM vs_admin_notify n WHERE JSON_CONTAINS(n.roles_json, JSON_QUOTE(?))')->execute([$adminId, $role]);
}
function vsAdminNotifyCleanup(): void {
    try { vsanDb()->exec('DELETE r FROM vs_admin_notify_read r JOIN vs_admin_notify n ON n.id = r.notify_id WHERE n.created_at < (UTC_TIMESTAMP() - INTERVAL 180 DAY)');
          vsanDb()->exec('DELETE FROM vs_admin_notify WHERE created_at < (UTC_TIMESTAMP() - INTERVAL 180 DAY) LIMIT 5000'); } catch (Throwable $e) { error_log('admin notify cleanup: ' . get_class($e)); }
}

}
