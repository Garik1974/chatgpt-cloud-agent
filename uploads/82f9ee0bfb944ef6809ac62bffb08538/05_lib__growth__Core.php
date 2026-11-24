<?php
/**
 * ВикСейл — пакет 57 «Соцсети, Яндекс и собственный счётчик». ЯДРО: настройки, секреты, безопасный HTTP-клиент, доступ админки, журнал, боты.
 * PHP 8.0+, ext-sodium, ext-curl, PDO MySQL. Только PHP + cron (без Node и фоновых демонов).
 *
 * БЕЗОПАСНОСТЬ (пентест 17.10, см. 01_СЖАТИЕ_И_БЕЗОПАСНОСТЬ):
 *  - секреты (токены ботов, OAuth Яндекса) — XChaCha20-Poly1305, доп. данные = код секрета (блок нельзя переставить);
 *    ключ — окружение VS_INTEGRATIONS_KEY (общий с пакетом 25) или файл VS_SECRETS_KEY_FILE ВНЕ корня сайта. Ключа нет в БД/коде/логах;
 *  - наружу — только маска «••••1234». Открытое значение — vsgSecret() внутри серверного кода; «Показать» — только Владельцу с паролем;
 *  - исходящие запросы — ТОЛЬКО vsgHttp(): https, хост из белого списка VSG_HOSTS, без редиректов, IP хоста не внутренний (SSRF),
 *    адрес запроса (в нём бывает токен) не пишется в журнал и не уходит в ошибки.
 * АДАПТЕРЫ: db(), feature(), tariff(), currentAdmin(), csrfCheck() — как в пакетах 25/41/53.
 */
declare(strict_types=1);

const VSG_ROLES = ['owner', 'ads'];                       // кто видит разделы (роль «Реклама» = маркетинг)
const VSG_OWNER_ONLY = ['secret_save', 'secret_reveal', 'secret_delete', 'ya_oauth_start', 'ya_disconnect', 'direct_pause_toggle', 'stat_settings'];
const VSG_HOSTS = [                                        // белый список исходящих запросов (SSRF). Ничего другого не вызывается
    'tg'      => 'api.telegram.org',
    'vk'      => 'api.vk.com',
    'oauth'   => 'oauth.yandex.ru',
    'wm'      => 'api.webmaster.yandex.net',
    'metrika' => 'api-metrika.yandex.net',
    'direct'  => 'api.direct.yandex.com',
    'direct_sb' => 'api-sandbox.direct.yandex.com',
    'direct4' => 'api.direct.yandex.ru',                   // Live 4: только AccountManagement (баланс общего счёта)
    'direct4_sb' => 'api-sandbox.direct.yandex.ru',
];
const VSG_SITE = 'https://cc131013.tw1.ru';                    // АДАПТЕР: боевой адрес

/* ---------------- база, флаги, настройки ---------------- */
function vsgDb(): PDO { return db(); }                                                                   // АДАПТЕР
function vsgRows(string $sql, array $a = []): array { $st = vsgDb()->prepare($sql); $st->execute($a); return $st->fetchAll(PDO::FETCH_ASSOC); }
function vsgRow(string $sql, array $a = []): ?array { $st = vsgDb()->prepare($sql); $st->execute($a); $r = $st->fetch(PDO::FETCH_ASSOC); return $r ?: null; }
function vsgVal(string $sql, array $a = []) { $st = vsgDb()->prepare($sql); $st->execute($a); return $st->fetchColumn(); }
function vsgExec(string $sql, array $a = []): int { $st = vsgDb()->prepare($sql); $st->execute($a); return $st->rowCount(); }
function vsgOn(string $flag): bool { return function_exists('feature') && filter_var(feature('growth.' . $flag), FILTER_VALIDATE_BOOLEAN); }
function vsgDef(string $k, $def) { return function_exists('tariff') ? tariff('growth.' . $k, $def) : $def; }                   // АДАПТЕР: tariff() ТЗ v7
/** Настройка из админки (vsg_settings), иначе — значение по умолчанию из tariffs_v7. */
function vsgSet(string $k, $def = null)
{
    static $cache = [];
    if (!array_key_exists($k, $cache)) {
        $v = vsgVal('SELECT v FROM vsg_settings WHERE k = ?', [$k]);
        $cache[$k] = $v === false ? null : json_decode((string)$v, true);
    }
    return $cache[$k] ?? vsgDef($k, $def);
}
function vsgSetSave(string $k, $v, int $adminId): void
{
    if (!preg_match('/^[a-z0-9_.]{2,64}$/', $k)) throw new VslFail(422, 'BAD_KEY');
    vsgExec('INSERT INTO vsg_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP())
             ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)',
        [$k, json_encode($v, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), $adminId]);
}
function vsgNowMsk(): DateTimeImmutable { return new DateTimeImmutable('now', new DateTimeZone('Europe/Moscow')); }
function vsgTodayMsk(): string { return vsgNowMsk()->format('Y-m-d'); }

/* ---------------- журнал (без секретов и ПДн) ---------------- */
function vsgLog(string $area, string $action, ?string $object = null, array $info = [], bool $ok = true, ?int $adminId = null): void
{
    try {
        $j = $info ? mb_substr(json_encode($info, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE), 0, 1000) : null;
        vsgExec('INSERT INTO vsg_log (area, action, object, info, ok, admin_id, created_at) VALUES (?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())',
            [mb_substr($area, 0, 12), mb_substr($action, 0, 48), $object !== null ? mb_substr($object, 0, 64) : null, $j, $ok ? 1 : 0, $adminId]);
    } catch (Throwable $e) { error_log('vsg log: ' . get_class($e)); }
}

/* ---------------- доступ админки ---------------- */
/** Сотрудник: вход + 2FA + роль owner/ads (vs_admin_roles, как пакет 41). Запасной Владелец — пока ролей нет. */
function vsgAdmin(): array
{
    static $me = null;
    if ($me !== null) return $me;
    if (session_status() !== PHP_SESSION_ACTIVE) session_start();
    $adm = function_exists('currentAdmin') ? currentAdmin() : null;                                         // АДАПТЕР
    if (!is_array($adm) || empty($adm['id'])) vslErr(401, 'AUTH', 'Войдите в админку');
    if (empty($adm['twofa_ok'])) vslErr(403, 'TWOFA', 'Подтвердите вход вторым шагом');
    $role = (string)(vsgVal('SELECT role FROM vs_admin_roles WHERE admin_id = ?', [(int)$adm['id']]) ?: '');
    if (!function_exists('vsOwnerRole') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsOwnerCfg.php';   /* АУДИТ 19-10 — исправлено (решение Игоря): Владелец и Бухгалтер — только по конфигу установки (ядро lib/VsOwnerCfg.php); «первый администратор = Владелец» убрано */ $role = function_exists('vsOwnerRole') ? vsOwnerRole($adm, $role) : (in_array($role, ['owner', 'accountant'], true) ? '' : $role);
    if (!in_array($role, VSG_ROLES, true)) vslErr(403, 'NO_ROLE', 'Разделы «Соцсети», «Яндекс», «Аналитика» — для ролей «Владелец» и «Реклама»');
    return $me = ['id' => (int)$adm['id'], 'role' => $role];
}
function vsgIsOwner(): bool { return vsgAdmin()['role'] === 'owner'; }
function vsgNeedOwner(): void { if (!vsgIsOwner()) vslErr(403, 'OWNER_ONLY', 'Это действие доступно только Владельцу'); }
/** Повторный ввод пароля Владельца (для «Показать токен»). АДАПТЕР: adminVerifyPassword() сайта; запасной путь — admins.password_hash. */
function vsgCheckPassword(int $adminId, #[\SensitiveParameter] string $pass): bool
{
    if ($pass === '' || strlen($pass) > 200) return false;
    if (function_exists('adminVerifyPassword')) return (bool)adminVerifyPassword($adminId, $pass);
    $h = vsgVal('SELECT password_hash FROM admins WHERE id = ?', [$adminId]);                                // АДАПТЕР: таблица сотрудников
    return is_string($h) && $h !== '' && password_verify($pass, $h);
}

/* ---------------- секреты ---------------- */
const VSG_SECRET_CODES = ['tg_token', 'vk_token', 'ya_client_secret', 'ya_access', 'ya_refresh'];
function vsgKey(): string
{
    static $key = null;
    if ($key !== null) return $key;
    if (!function_exists('sodium_crypto_aead_xchacha20poly1305_ietf_encrypt')) throw new VslFail(500, 'NO_SODIUM', [], 'На сервере нет расширения sodium');
    $raw = getenv('VS_INTEGRATIONS_KEY') ?: ($_SERVER['VS_INTEGRATIONS_KEY'] ?? '');
    if ($raw === '' && ($file = (string)(getenv('VS_SECRETS_KEY_FILE') ?: ($_SERVER['VS_SECRETS_KEY_FILE'] ?? ''))) !== '') {
        $real = realpath($file); $root = realpath((string)($_SERVER['DOCUMENT_ROOT'] ?? '')) ?: '/nonexistent';
        if ($real === false || str_starts_with($real, rtrim($root, '/\\') . DIRECTORY_SEPARATOR)) throw new VslFail(500, 'KEY_PLACE', [], 'Файл ключа должен лежать ВНЕ папки сайта');
        $raw = trim((string)file_get_contents($real, false, null, 0, 200));
    }
    $bin = base64_decode((string)$raw, true);
    if ($bin === false || strlen($bin) !== SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES) throw new VslFail(500, 'NO_KEY', [], 'Не задан ключ шифрования (VS_INTEGRATIONS_KEY или VS_SECRETS_KEY_FILE)');
    return $key = $bin;
}
function vsgMask(string $v): string { return mb_strlen($v) >= 12 ? '••••' . mb_substr($v, -4) : '••••'; }
function vsgSecretPut(string $code, #[\SensitiveParameter] string $value, int $adminId, ?string $expiresUtc = null): string
{
    if (!in_array($code, VSG_SECRET_CODES, true)) throw new VslFail(422, 'BAD_SECRET');
    $nonce = random_bytes(SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES);
    $blob = $nonce . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt($value, 'vsg57:' . $code, $nonce, vsgKey());
    $mask = vsgMask($value);
    sodium_memzero($value);
    vsgExec('INSERT INTO vsg_secrets (code, blob_enc, mask, expires_at, updated_by, updated_at) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP())
             ON DUPLICATE KEY UPDATE blob_enc = VALUES(blob_enc), mask = VALUES(mask), expires_at = VALUES(expires_at), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)',
        [$code, $blob, $mask, $expiresUtc, $adminId ?: null]);
    return $mask;
}
/** ТОЛЬКО СЕРВЕРНЫЙ КОД. Открытое значение секрета. Не логировать, не выводить, не класть в сессию/исключения. */
function vsgSecret(string $code): ?string
{
    if (!in_array($code, VSG_SECRET_CODES, true)) return null;
    $blob = vsgVal('SELECT blob_enc FROM vsg_secrets WHERE code = ?', [$code]);
    if (!is_string($blob) || strlen($blob) <= SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES) return null;
    $n = SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES;
    $plain = sodium_crypto_aead_xchacha20poly1305_ietf_decrypt(substr($blob, $n), 'vsg57:' . $code, substr($blob, 0, $n), vsgKey());
    return $plain === false ? null : $plain;
}
function vsgSecretMeta(): array
{
    $out = [];
    foreach (vsgRows('SELECT code, mask, expires_at, updated_at FROM vsg_secrets') as $r) $out[$r['code']] = ['mask' => $r['mask'], 'expires_at' => $r['expires_at'], 'updated_at' => $r['updated_at']];
    return $out;
}
function vsgSecretDelete(string $code): void { if (in_array($code, VSG_SECRET_CODES, true)) vsgExec('DELETE FROM vsg_secrets WHERE code = ?', [$code]); }

/* ---------------- исходящие запросы (единственный путь) ---------------- */
final class VsgHttpResult
{
    public function __construct(public int $code, public ?array $json, public string $raw, public string $err = '', public array $headers = []) {}
    public function ok(): bool { return $this->code >= 200 && $this->code < 300 && $this->err === ''; }
}
/**
 * $hostKey — ключ VSG_HOSTS; $path — путь «/…» (собирается кодом, не пользователем). $form — application/x-www-form-urlencoded,
 * $json — тело JSON. Токен — заголовком ($headers) или в пути (Telegram); путь НИКОГДА не логируется.
 */
function vsgHttp(string $hostKey, string $method, string $path, array $headers = [], ?array $form = null, $json = null, int $timeout = 15): VsgHttpResult
{
    $host = VSG_HOSTS[$hostKey] ?? null;
    if ($host === null || !preg_match('#^/[A-Za-z0-9_./:\-?=&%~+,]{0,900}$#', $path)) return new VsgHttpResult(0, null, '', 'BAD_TARGET');
    $ips = @gethostbynamel($host) ?: [];
    $ip = $ips[0] ?? '';
    if (!filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE)) return new VsgHttpResult(0, null, '', 'BAD_HOST_IP');
    $hdrOut = [];
    $ch = curl_init('https://' . $host . $path);
    $body = null;
    if ($form !== null) { $body = http_build_query($form, '', '&', PHP_QUERY_RFC3986); $headers[] = 'Content-Type: application/x-www-form-urlencoded'; }
    elseif ($json !== null) { $body = json_encode($json, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES); $headers[] = 'Content-Type: application/json; charset=utf-8'; }
    curl_setopt_array($ch, [
        CURLOPT_CUSTOMREQUEST => $method, CURLOPT_RETURNTRANSFER => true, CURLOPT_FOLLOWLOCATION => false, CURLOPT_MAXREDIRS => 0,
        CURLOPT_PROTOCOLS => CURLPROTO_HTTPS, CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_CONNECTTIMEOUT => 5, CURLOPT_TIMEOUT => $timeout, CURLOPT_RESOLVE => [$host . ':443:' . $ip],
        CURLOPT_HTTPHEADER => array_merge(['Accept: application/json', 'User-Agent: ViksaleBot/1.0 (+https://viksale.ru/)'], $headers),
        CURLOPT_HEADERFUNCTION => static function ($c, $line) use (&$hdrOut) {
            $p = strpos($line, ':'); if ($p !== false && count($hdrOut) < 40) $hdrOut[strtolower(trim(substr($line, 0, $p)))] = mb_substr(trim(substr($line, $p + 1)), 0, 300);
            return strlen($line);
        },
    ]);
    if ($body !== null) curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
    $raw = curl_exec($ch);
    $code = (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE); $errno = curl_errno($ch);
    curl_close($ch);
    if ($raw === false || $errno) return new VsgHttpResult($code, null, '', 'NET_' . $errno, $hdrOut);   // текст ошибки curl может содержать адрес — не берём
    $raw = (string)$raw;
    if (strlen($raw) > 4_000_000) return new VsgHttpResult($code, null, '', 'TOO_BIG', $hdrOut);
    $j = json_decode($raw, true);
    return new VsgHttpResult($code, is_array($j) ? $j : null, $raw, '', $hdrOut);
}
/** Убирает из текста ошибки сервиса всё похожее на токены (для журнала и админки). */
function vsgScrub(string $s): string
{
    $s = preg_replace('/\b\d{6,12}:[A-Za-z0-9_\-]{30,}\b/', '<токен>', $s) ?? '';
    $s = preg_replace('/\b(vk1\.a\.|y[0-3]_|AQAAAA)[A-Za-z0-9_\-.]{10,}/', '<токен>', $s) ?? '';
    $s = preg_replace('/(access_token|token|oauth|bearer)[=: ]+[A-Za-z0-9_\-.]{8,}/i', '$1=<токен>', $s) ?? '';
    return mb_substr(trim(strip_tags($s)), 0, 240);
}

/* ---------------- боты: реестр пакета 56 или запасной ---------------- */
/** Описание всех ботов пакета — для справки; РАБОЧИЙ реестр — lib/bots/registry.php пакета 56 (держать одинаково). */
function vsgBotDefs(): array
{
    return [
        ['code' => 'g57_tg_poster', 'title' => 'Публикатор в Telegram-канал', 'kind' => 'poster', 'service' => 'telegram', 'cron' => '*/5 * * * *', 'file' => 'cron/growth-social.php', 'flag' => 'growth.social_post', 'admin' => '/admin/social.php', 'owner_area' => 'social'],
        ['code' => 'g57_vk_poster', 'title' => 'Публикатор в группу ВКонтакте', 'kind' => 'poster', 'service' => 'vk', 'cron' => '*/5 * * * *', 'file' => 'cron/growth-social.php', 'flag' => 'growth.social_post', 'admin' => '/admin/social.php', 'owner_area' => 'social'],
        ['code' => 'g57_ya_recrawl', 'title' => 'Переобход в Вебмастере', 'kind' => 'seo', 'service' => 'yandex_webmaster', 'cron' => '17 * * * *', 'file' => 'cron/growth-yandex.php', 'flag' => 'growth.ya_recrawl', 'admin' => '/admin/yandex.php?tab=webmaster', 'owner_area' => 'yandex'],
        ['code' => 'g57_ya_metrika', 'title' => 'Забор данных Метрики', 'kind' => 'import', 'service' => 'yandex_metrika', 'cron' => '30 3 * * *', 'file' => 'cron/growth-yandex.php', 'flag' => 'growth.ya_metrika', 'admin' => '/admin/yandex.php?tab=metrika', 'owner_area' => 'yandex'],
        ['code' => 'g57_ya_direct', 'title' => 'Директ: статистика и правила', 'kind' => 'ads', 'service' => 'yandex_direct', 'cron' => '45 3 * * *', 'file' => 'cron/growth-yandex.php', 'flag' => 'growth.ya_direct', 'admin' => '/admin/yandex.php?tab=direct', 'owner_area' => 'yandex'],
        ['code' => 'g57_stat', 'title' => 'Счётчик: сборка буфера', 'kind' => 'stat', 'service' => 'own', 'cron' => '*/5 * * * *', 'file' => 'cron/growth-stat.php', 'flag' => 'growth.stat_collect', 'admin' => '/admin/stats.php', 'owner_area' => 'stat'],
    ];
}
/**
 * Боты пакета 57 — в ЕДИНОМ реестре пакета 56 (lib/bots/registry.php: g57_tg_poster, g57_vk_poster, g57_ya_recrawl, g57_ya_metrika,
 * g57_ya_direct, g57_stat). Запускает их диспетчер 56 (cron/bots-dispatcher.php) с аргументом части (tg|vk|recrawl|metrika|direct),
 * журнал, пульс, главный бот и кнопки — в админке «Боты и нейросети». Пакет 56 ставится РАНЬШЕ 57; запасной таблицы больше нет.
 */
function vsgBotsSync(): void { /* реестр — lib/bots/registry.php пакета 56, синхронизирует диспетчер */ }
/** Итог части. Под диспетчером 56 (есть VS_BOT_TOKEN): ошибка → в stderr и код выхода 1 (диспетчер запишет причину); успех записывает он сам.
 *  Запуск старой строкой crontab (вариант Б пакета 56): отметка в реестр через vsBotReport/vsBotReportOk. */
function vsgBotBeat(string $code, bool $ok, string $msg = ''): void
{
    $msg = vsgScrub($msg);
    try {
        if (getenv('VS_BOT_TOKEN')) { if (!$ok) { fwrite(STDERR, 'Ошибка ' . $code . ': ' . $msg . "\n"); $GLOBALS['vsg_bot_fail'] = true; } return; }
        if (function_exists('vsBotReport')) { $ok ? vsBotReportOk($code) : vsBotReport($code, function_exists('vsbClassify') ? vsbClassify($msg)[0] : 'OTHER', $msg); }
    } catch (Throwable $e) { error_log('vsg bot beat: ' . get_class($e)); }
}
/** Часть, которую просил диспетчер (аргумент cron): '' — все части (ручной запуск из консоли). */
function vsgBotPart(array $allowed): string
{
    $a = (string)($GLOBALS['argv'][1] ?? '');
    return in_array($a, $allowed, true) ? $a : '';
}
function vsgBotEnabled(string $code): bool
{
    if (function_exists('vsbBotByCode')) { $b = vsbBotByCode($code); return !$b || (int)$b['enabled'] === 1; }
    return true;
}
/** Боты пакета для блока «Боты пакета» в наших разделах — из реестра 56. */
function vsgBotsList(): array
{
    $f = rtrim((string)($_SERVER['DOCUMENT_ROOT'] ?? ''), '/\\') . '/lib/bots/VsBots.php';
    if (!function_exists('vsbDb') && is_file($f)) require_once $f;                // пакет 56
    if (!function_exists('vsbDb')) return [];
    return vsgRows("SELECT b.code, b.title, b.last_run_at last_run, (b.fails_in_row = 0 AND b.last_ok_at IS NOT NULL) last_ok,
                    (SELECT e.title FROM vs_bot_errors e WHERE e.bot_id = b.id ORDER BY e.last_at DESC LIMIT 1) last_msg,
                    (SELECT COUNT(*) FROM vs_bot_runs r WHERE r.bot_id = b.id AND r.started_at > UTC_TIMESTAMP() - INTERVAL 1 DAY) runs_24h,
                    (SELECT COALESCE(SUM(e.cnt), 0) FROM vs_bot_errors e WHERE e.bot_id = b.id AND e.last_at > UTC_TIMESTAMP() - INTERVAL 1 DAY) errors_24h
                    FROM vs_bots b WHERE b.package = '57' ORDER BY b.code");
}
/** Блокировка cron от двойного запуска (без внешних инструментов). */
function vsgCronLock(string $name)
{
    $dir = rtrim((string)(getenv('VS_STAT_DIR') ?: sys_get_temp_dir()), '/\\');
    $fh = @fopen($dir . '/vsg-' . preg_replace('/[^a-z0-9_]/', '', $name) . '.lock', 'c');
    if (!$fh || !flock($fh, LOCK_EX | LOCK_NB)) exit(0);
    return $fh;
}
