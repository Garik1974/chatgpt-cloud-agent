<?php
/**
 * ВикСейл — АУДИТ 19-10 (решение Игоря): КТО ВЛАДЕЛЕЦ И БУХГАЛТЕР — ТОЛЬКО ПО КОНФИГУ УСТАНОВКИ. Положить: /lib/VsOwnerCfg.php
 *
 * Никто не становится Владельцем автоматически (раньше: «первый администратор, открывший раздел, — Владелец»).
 * Источник — защищённый конфиг пакета 60 вне папки сайта (VS_PAYSYS_CONFIG или ../config/paysys.php):
 *     owner_admin_ids / accountant_admin_ids — id из таблицы администраторов сайта (главнее всего);
 *     owner_email / accountant_email — если id ещё не вписаны, роль даётся по почте учётки. (Сами адреса — ТОЛЬКО в конфиге, не в коде.)
 * Можно вместо файла задать переменные окружения VSD_OWNER_EMAIL / VSD_ACCOUNTANT_EMAIL (константы с теми же именами — тоже).
 * Запись 'owner' / 'accountant' в vs_admin_roles БЕЗ совпадения с конфигом роль НЕ даёт.
 * Если Владелец в конфиге не задан — раздел закрыт с сообщением «Владелец не назначен — задайте в конфиге».
 *
 * ОТВЕТЫ ИГОРЯ 18-10 (п. 23): у Владельца ДВЕ почты.
 *     owner_email      — ОСНОВНАЯ: роль Владельца, вход, коды подтверждения — ТОЛЬКО сюда.
 *     owner_email_duty — ДЕЖУРНАЯ: сюда только ДУБЛИ уведомлений (тревоги, утренние отчёты, письма колокольчика).
 *                                                       Роль по ней НЕ даётся, коды на неё НЕ шлются. Окружение: VSD_OWNER_EMAIL_DUTY.
 *     vsOwnerMails(true)  — [основная, дежурная] для УВЕДОМЛЕНИЙ (без дублей, только валидные);
 *     vsOwnerMails(false) — [основная] — для КОДОВ (или используйте vsOwnerCfg()['owner_email']).
 *
 * 19.10: РЕКВИЗИТЫ ИП и подписи — тоже ТОЛЬКО из этого конфига (раньше были вписаны в код 12, 31, 34, 41, 49, 53, 59, 62, 64, 70):
 *     vsOwnerReq()            — ['name_full','name_short','inn','ogrnip','region','phone','email','owner_name','accountant_name'];
 *     vsOwnerReqLine('full')  — «ИП …, ИНН …, ОГРНИП …»; 'short' — «ИП … И. О., ИНН …»; 'brand' — «ИП … И. О., ОГРНИП …»;
 *     vsOwnerAccMails()       — почта Бухгалтера для писем (не для ролей).
 *   Ключи конфига: seller_name, seller_short, inn, ogrnip, seller_region, public_phone, public_email, owner_name, accountant_name
 *   (образец — 60 config/paysys.example.php). Не заполнено — пустая строка, а install-проверка vsOwnerReqMissing() перечислит, чего нет.
 */
declare(strict_types=1);

if (!function_exists('vsOwnerRole')) {
    /** Сырой конфиг установки (файл вне папки сайта). Читается один раз. */
    function vsOwnerCfgRaw(): array {
        static $a = null; if ($a !== null) return $a; $a = [];
        $f = (string)(getenv('VS_PAYSYS_CONFIG') ?: dirname((string)($_SERVER['DOCUMENT_ROOT'] ?? __DIR__ . '/..')) . '/config/paysys.php');   // АДАПТЕР: как в 59/60
        try { if (is_file($f) && is_readable($f)) { $x = include $f; if (is_array($x)) $a = $x; } } catch (Throwable $e) { error_log('owner cfg: ' . get_class($e)); }
        return $a;
    }
    /** 19.10: реквизиты ИП и имена — только из конфига. Текст без управляющих символов. */
    function vsOwnerReq(): array {
        static $r = null; if ($r !== null) return $r;
        $a = vsOwnerCfgRaw(); $t = static fn($k, $max = 200) => mb_substr(trim(preg_replace('/[\x00-\x1F\x7F]+/u', ' ', (string)($a[$k] ?? '')) ?? ''), 0, $max);
        $inn = preg_replace('/\D/', '', (string)($a['inn'] ?? '')); $og = preg_replace('/\D/', '', (string)($a['ogrnip'] ?? ''));
        $mail = strtolower(trim((string)($a['public_email'] ?? '')));
        return $r = ['name_full' => $t('seller_name'), 'name_short' => $t('seller_short'), 'inn' => strlen($inn) === 12 ? $inn : '', 'ogrnip' => strlen($og) === 15 ? $og : '',
                     'region' => $t('seller_region'), 'phone' => $t('public_phone', 40), 'email' => filter_var($mail, FILTER_VALIDATE_EMAIL) ? $mail : '',
                     'owner_name' => $t('owner_name', 80), 'accountant_name' => $t('accountant_name', 80)];
    }
    function vsOwnerReqLine(string $kind = 'full'): string {
        $r = vsOwnerReq(); $p = [];
        $p[] = $kind === 'full' ? $r['name_full'] : $r['name_short'];
        if ($kind !== 'brand' && $r['inn'] !== '') $p[] = 'ИНН ' . $r['inn'];
        if ($kind !== 'short' && $r['ogrnip'] !== '') $p[] = 'ОГРНИП ' . $r['ogrnip'];
        return implode(', ', array_filter($p, static fn($x) => $x !== ''));
    }
    /** Чего не хватает в конфиге (для этапа 0 установки и экрана «Подключения»). */
    function vsOwnerReqMissing(): array { $r = vsOwnerReq(); return array_keys(array_filter(['seller_name' => $r['name_full'], 'seller_short' => $r['name_short'], 'inn' => $r['inn'], 'ogrnip' => $r['ogrnip']], static fn($v) => $v === '')); }
    /** Почта Бухгалтера для писем (роль по ней даётся отдельно — vsOwnerRole). */
    function vsOwnerAccMails(): array { $m = vsOwnerCfg()['acc_email']; return $m !== '' ? [$m] : []; }
    function vsOwnerCfg(): array {
        static $c = null; if ($c !== null) return $c;
        $a = vsOwnerCfgRaw();
        $env = static function (string $k): string { $v = defined($k) ? (string)constant($k) : (string)getenv($k); return strtolower(trim($v)); };
        $em = static fn($v) => filter_var($v, FILTER_VALIDATE_EMAIL) ? strtolower(trim((string)$v)) : '';
        return $c = [
            'owner_ids' => array_values(array_filter(array_map('intval', (array)($a['owner_admin_ids'] ?? [])))),
            'acc_ids'   => array_values(array_filter(array_map('intval', (array)($a['accountant_admin_ids'] ?? [])))),
            'owner_email' => $em($env('VSD_OWNER_EMAIL') ?: ($a['owner_email'] ?? '')),
            'acc_email'   => $em($env('VSD_ACCOUNTANT_EMAIL') ?: ($a['accountant_email'] ?? '')),
            'owner_email_duty' => $em($env('VSD_OWNER_EMAIL_DUTY') ?: ($a['owner_email_duty'] ?? '')),   // ОТВЕТЫ ИГОРЯ 18-10: дежурная, только уведомления
        ];
    }
    /** ОТВЕТЫ ИГОРЯ 18-10: почты Владельца для УВЕДОМЛЕНИЙ. $withDuty=false — только основная (для кодов входа/подтверждения). */
    function vsOwnerMails(bool $withDuty = true): array {
        $c = vsOwnerCfg(); $out = [];
        foreach ($withDuty ? [$c['owner_email'], $c['owner_email_duty']] : [$c['owner_email']] as $m) {
            if ($m !== '' && filter_var($m, FILTER_VALIDATE_EMAIL) && !preg_match('/[
,;]/', $m) && !in_array($m, $out, true)) $out[] = $m;
        }
        return $out;
    }
    function vsOwnerConfigured(): bool { $c = vsOwnerCfg(); return $c['owner_ids'] || $c['owner_email'] !== ''; }
    /** Итоговая роль сотрудника: $dbRole — из vs_admin_roles. Владелец/Бухгалтер — только по конфигу. */
    function vsOwnerRole(array $adm, string $dbRole): string {
        $c = vsOwnerCfg(); $id = (int)($adm['id'] ?? 0);
        $mail = strtolower(trim((string)($adm['email'] ?? '')));                                    // АДАПТЕР: почта учётки администратора (currentAdmin())
        if ($id && in_array($id, $c['owner_ids'], true)) return 'owner';
        if ($id && in_array($id, $c['acc_ids'], true)) return 'accountant';
        if (!$c['owner_ids'] && $mail !== '' && $mail === $c['owner_email']) return 'owner';            // ОТВЕТЫ ИГОРЯ 18-10: роль — только по ОСНОВНОЙ, дежурная (owner_email_duty) роль не даёт
        if (!$c['acc_ids'] && $mail !== '' && $mail === $c['acc_email']) return 'accountant';
        if (in_array($dbRole, ['owner', 'accountant'], true)) $dbRole = '';                        // запись в базе без конфига роль не даёт
        if ($dbRole === '' && !vsOwnerConfigured()) vsOwnerMissing();
        return $dbRole;
    }
    function vsOwnerMissing(): void {
        $msg = 'Владелец не назначен — задайте в конфиге установки (config/paysys.php: owner_admin_ids и owner_email, или VSD_OWNER_EMAIL)';
        if (str_contains((string)($_SERVER['REQUEST_URI'] ?? ''), '/api/') && function_exists('vslErr')) vslErr(403, 'NO_OWNER', $msg);
        if (!headers_sent()) { http_response_code(403); header('Content-Type: text/plain; charset=utf-8'); }
        echo $msg; exit;
    }
}
