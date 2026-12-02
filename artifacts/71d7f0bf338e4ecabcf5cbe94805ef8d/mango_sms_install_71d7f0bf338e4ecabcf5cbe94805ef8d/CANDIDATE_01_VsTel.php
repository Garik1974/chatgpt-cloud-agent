<?php
/**
 * ВикСейл — пакет 58 «Телефония и SMS — Манго»: ЯДРО (16.10.2026). PHP 8.0+, ext-sodium, ext-curl, PDO MySQL.
 * Один файл подключают: api/phone-confirm.php (коды), api/mango-callback.php (события), lk-contact-lib.php (42), lk-chat.php (08),
 * админка «Телефония и SMS» и cron/tel-cron.php. Объявления функций — через function_exists (можно подключать много раз).
 *
 * НАСТРОЙКИ И КЛЮЧИ — только в админке (таблица vs_tel_conf), не в .env и не в коде:
 *   vsTelGet/vsTelSet, vsTelSecret('mango.api_key'|'mango.api_salt') — расшифровка только на сервере, наружу — маска.
 *   Шифр — XChaCha20-Poly1305 (sodium), как в пакете 56; ключ шифрования — тот же: VS_AI_KEYS_KEY или файл VS_AI_KEYS_FILE (вне корня сайта).
 *   vsTelOverlayPhoneCfg($c) — пакет телефона 12.10 (PhoneUtil::cfg) берёт ключи Манго и номер подтверждения из админки.
 *
 * КОДЫ ВХОДА/РЕГИСТРАЦИИ (SMS через Манго commands/sms):
 *   vsTelCodeSend($pdo, $phone, $purpose, $uid, $captchaOk) / vsTelCodeCheck($pdo, $phone, $purpose, $uid, $code)
 *   Входящий звонок на номер подтверждения — по-прежнему PhoneCode пакета 12.10 (не дублируем).
 *
 * ПОДМЕННЫЕ НОМЕРА:
 *   vsProtectedCall($viewerId, $sellerId, $listingId, ?$scheme)  — АДАПТЕР, которого ждут пакеты 42 (contact-call.php) и 08 (lk-chat.php)
 *   vsTelEvent($pdo, $kind, $ev, $json) — события Манго для подменных номеров/SMS (вызывается из api/mango-callback.php)
 *   vsSmsSend($phone, $text, $kind) — служебная SMS (только «Безопасность аккаунта», пакет 18 sms_security). Реклама — НЕТ.
 *
 * Номера: в БД — HMAC (PhoneUtil::hash, V7_PEPPER), в журналах — маска PhoneUtil::mask. Время — UTC.
 *
 * РЕШЕНИЕ ИГОРЯ 17.10 (вечер) — НОМЕРА РАЗДЕЛЕНЫ:
 *   +7 499 653-95-47 — ГЛАВНЫЙ номер сайта: техподдержка для всех, отвечает робот. Он только в контактах, Политике, подвале, «Помощи»
 *     (site.support_phone). НИКОГДА не номер подтверждения и не подменный: vsTelVerifyNumber() и vsTelPool() его отбрасывают.
 *   Номер подтверждения (входящий звонок к нам и звонок-код от нас) — ОТДЕЛЬНЫЙ номер Манго, его вписывает Владелец в админке
 *     (mango.verify_number). Пока пусто — эти два способа выключены, сайт берёт запасной: SMS через Манго (если включены) или e-mail.
 *   Подменные номера / «звонок через сайт» — только номера пула (masking.pool). Пул пуст — «Позвонить» предлагает написать в чат.
 *   Режим подключения mango.mode: off «не подключено» | test «тест» (только тестовые номера сотрудников, тестовые ключи) | work «работает».
 */
declare(strict_types=1);

if (is_file(__DIR__ . '/../PhoneUtil.php')) require_once __DIR__ . '/../PhoneUtil.php'; // пакет 12.10 не установлен: vsPhoneBlacklisted вызывается через function_exists()          // пакет 12.10 (lib/PhoneUtil.php). АДАПТЕР: путь сверить на этапе 0
require_once __DIR__ . '/VsMango.php';

/* ======================= АДАПТЕР (этап 0 PROTOCOL) ======================= */
defined('VSTEL_T_USERS') || define('VSTEL_T_USERS', 'users');          // users.id, phone ('79XXXXXXXXX'), phone_verified_at, deleted_at
defined('VSTEL_T_ADS') || define('VSTEL_T_ADS', 'ads');                // объявления: id, user_id, status
defined('VSTEL_ADS_LIVE') || define('VSTEL_ADS_LIVE', 'active');
defined('VSTEL_DEVICE_COOKIE') || define('VSTEL_DEVICE_COOKIE', 'vs_did'); // служебный device_id из ТЗ 3.13 (имя cookie сверить)
/* ======================= конец АДАПТЕРА ======================= */

defined('VSTEL_DEFAULTS') || define('VSTEL_DEFAULTS', [
    // РЕШЕНИЯ 17.10 (координатор по поручению Игоря). Всё меняется в админке.
    // РЕШЕНИЕ ИГОРЯ 18.10 (05:24): «SMS либо e-mail, звонком пока никакой» — как регистрация 47 (lk_reg.sms_code ВКЛ, lk_reg.phone_call ВЫКЛ).
    // Звонки не удалены: Владелец включает их в админке («Связь и номер» → порядок способов) — 'call' / 'voice' в fallback/last.
    'code.method'        => 'sms',       // ОСНОВНОЙ: SMS-код (решение 18.10). Нет SMS — запасной путь e-mail (как в 47)
    'code.fallback'      => 'none',      // звонок-код — ВЫКЛ до команды Владельца (было 'voice')
    'code.last'          => 'none',      // входящий звонок к нам — ВЫКЛ до команды Владельца (было 'call' основным)
    'code.sms_text'      => 'ВикСейл: код {code}. Никому его не сообщайте. Действует 5 минут.',
    'mango.sms_sender'   => '',          // имя отправителя: НЕ подключаем на старте (8 000 ₽/мес) — SMS с именем по умолчанию Манго
    'mango.extension'    => '',          // внутренний номер служебного сотрудника ВАТС: от его имени SMS и исходящие звонки сайта
    'mango.code_ivr'     => '',          // внутренний номер голосового меню «Наберите код» (для звонка-кода); пусто — звонок-код выключен
    'site.support_phone' => '74996539547', // ГЛАВНЫЙ номер сайта (техподдержка, робот): только контакты, Политика, подвал, «Помощь». НЕ подтверждение, НЕ подмена
    'mango.verify_number'=> '',          // ОТДЕЛЬНЫЙ номер подтверждения (входящий звонок + звонок-код) — вписывает Владелец в админке; пусто — оба способа выключены
    'mango.mode'         => 'off',       // off — не подключено | test — тест (только тестовые номера сотрудников) | work — работает для всех
    'mango.test_numbers' => [],          // режим «тест»: номера сотрудников (11 цифр), только им сайт звонит/шлёт коды; не больше 10
    'mango.trial'        => true,        // кабинет в тестовом периоде («Максимальная_тестовая», с 13.10.2026) — лампочка янтарная
    'masking.pool'       => [],          // подменные номера (номера Манго, НЕ 653-95-47 и НЕ номер подтверждения). Пусто — «Позвонить» → «напишите в чат»
    'masking.mode'       => 'callback',  // «звонок через сайт»: номер из пула звонит покупателю, затем соединяет с продавцом; номер продавца никто не видит
    'masking.ttl_min'    => 15,          // сколько минут пара «объявление + покупатель» держится (повторный звонок — без новой проверки лимита)
    'masking.calls_buyer_day'  => 3,     // звонков через сайт в сутки на одного покупателя (экономист: средний звонок ≈ 6 мин двух плеч ≈ 11,8 ₽)
    'masking.calls_seller_day' => 20,    // входящих через сайт в сутки на одного продавца
    'recording.enabled'  => false,       // запись разговоров между пользователями — ВЫКЛ (см. юр. заметку)
    'limits.per_number_hour' => 3, 'limits.per_number_day' => 5, 'limits.per_ip_day' => 10, 'limits.per_ip_day_hard' => 30,
    'limits.per_device_day' => 5, 'limits.resend_sec' => 60,
    'budget.sms_rub_day'   => 300,       // потолок SMS, ₽/сутки
    'budget.calls_rub_day' => 300,       // потолок исходящих звонков (звонок-код + звонки через сайт), ₽/сутки
    'budget.month_rub'     => 10000,     // весь Манго за месяц, ₽, ВКЛЮЧАЯ абонплату
    'budget.warn_pct'      => 80,        // при 80 % — колокольчик; при 100 % — платные способы выключаются сами (входящий звонок / чат) + тревога
    'balance.low_rub'    => 500,         // баланс Манго ниже — колокольчик Владельцу
]);
// Тарифы — НЕ здесь, а в таблице vs_tel_tariffs с историей версий (вкладка «Расходы и тарифы»): vsTelTariff().
defined('VSTEL_SECRETS') || define('VSTEL_SECRETS', ['mango.api_key', 'mango.api_salt', 'mango.test_api_key', 'mango.test_api_salt']);   // рабочие + тестовые (режим «тест»)
defined('VSTEL_EVENTS_URL') || define('VSTEL_EVENTS_URL', 'https://viksale.ru/api/mango-callback');   // АДАПТЕР: «Адрес внешней системы» в кабинете Манго (только показ)

if (!function_exists('vsTelDb')) {

function vsTelDb(): PDO { return db(); }                                                           // АДАПТЕР: PDO сайта (как в 25/53/56)
function vsTelOn(string $f): bool { return function_exists('feature') && filter_var(feature('telephony.' . $f), FILTER_VALIDATE_BOOLEAN); }

/* ---------------- настройки ---------------- */
function vsTelConf(bool $reset = false): array {
    static $c = null; if ($c !== null && !$reset) return $c;
    $c = [];
    try { foreach (vsTelDb()->query('SELECT k, v, enc, mask FROM vs_tel_conf')->fetchAll(PDO::FETCH_ASSOC) as $r) $c[$r['k']] = $r; }
    catch (Throwable $e) { error_log('[tel] conf: ' . get_class($e)); }
    return $c;
}
function vsTelGet(string $k, $def = null) {
    $c = vsTelConf();
    if (isset($c[$k]) && $c[$k]['v'] !== null) { $v = json_decode((string)$c[$k]['v'], true); return $v === null && $c[$k]['v'] !== 'null' ? $def : $v; }
    return array_key_exists($k, VSTEL_DEFAULTS) ? VSTEL_DEFAULTS[$k] : $def;
}
function vsTelSet(string $k, $v, ?int $adminId): void {
    vsTelDb()->prepare('INSERT INTO vs_tel_conf (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP())
                        ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = UTC_TIMESTAMP()')
        ->execute([$k, json_encode($v, JSON_UNESCAPED_UNICODE), $adminId]);
    vsTelConf(true);
}
function vsTelAudit(?int $adminId, string $action, string $note): void {
    try { vsTelDb()->prepare('INSERT INTO vs_tel_audit (admin_id, action, note, created_at) VALUES (?, ?, ?, UTC_TIMESTAMP())')->execute([$adminId, $action, mb_substr($note, 0, 250)]); }
    catch (Throwable $e) { error_log('[tel] audit: ' . get_class($e)); }
}

/* ---------------- шифрование ключей (схема пакета 56) ---------------- */
function vsTelKey(): string {
    static $k = null; if ($k !== null) return $k;
    if (!function_exists('sodium_crypto_aead_xchacha20poly1305_ietf_encrypt')) throw new RuntimeException('NO_SODIUM');
    $raw = (string)(getenv('VS_AI_KEYS_KEY') ?: ($_SERVER['VS_AI_KEYS_KEY'] ?? ''));
    if ($raw === '' && ($f = (string)getenv('VS_AI_KEYS_FILE')) !== '') {
        $real = realpath($f); $root = realpath((string)($_SERVER['DOCUMENT_ROOT'] ?? '')) ?: '';
        if (!$real || ($root !== '' && str_starts_with($real, $root . DIRECTORY_SEPARATOR))) throw new RuntimeException('KEY_FILE_PLACE');
        $raw = trim((string)file_get_contents($real));
    }
    $bin = base64_decode($raw, true);
    if (($bin === false || strlen($bin) !== SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES)
        && preg_match('/\A[0-9A-Fa-f]{64}\z/', $raw) === 1) {
        $bin = hex2bin($raw);
    }
    if ($bin === false || strlen($bin) !== SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES) throw new RuntimeException('NO_KEY');
    return $k = $bin;
}
function vsTelEnc(string $aad, string $plain): string {
    $n = random_bytes(SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES);
    return $n . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt($plain, 'vs58|' . $aad . '|v1', $n, vsTelKey());
}
function vsTelDec(string $aad, ?string $blob): ?string {
    if ($blob === null || $blob === '') return null;
    $nl = SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES;
    if (strlen($blob) <= $nl) return null;
    $p = sodium_crypto_aead_xchacha20poly1305_ietf_decrypt(substr($blob, $nl), 'vs58|' . $aad . '|v1', substr($blob, 0, $nl), vsTelKey());
    return $p === false ? null : $p;
}
function vsTelMask(string $v): string { $v = trim($v); return strlen($v) < 8 ? '••••' : '••••' . substr($v, -4); }
/** Секрет (ключ API / подпись). Только для серверного кода. null — не введён или не расшифровывается. */
function vsTelSecret(string $name): ?string {
    if (!in_array($name, VSTEL_SECRETS, true)) return null;
    if (($name === 'mango.api_key' || $name === 'mango.api_salt') && vsTelMode() === 'test') $name = str_replace('mango.', 'mango.test_', $name);   // режим «тест» — тестовые ключи
    $c = vsTelConf(); if (empty($c[$name]['enc'])) return null;
    try { $p = vsTelDec($name, $c[$name]['enc']); }
    catch (Throwable $e) { error_log('[tel] secret: ' . $e->getMessage()); return null; }
    return ($p === null || $p === '') ? null : $p;
}
function vsTelSaveSecret(string $name, string $value, int $adminId): string {
    if (!in_array($name, VSTEL_SECRETS, true)) throw new InvalidArgumentException('BAD_NAME');
    $blob = vsTelEnc($name, $value); $mask = vsTelMask($value);
    vsTelDb()->prepare('INSERT INTO vs_tel_conf (k, v, enc, mask, updated_by, updated_at) VALUES (?, NULL, ?, ?, ?, UTC_TIMESTAMP())
                        ON DUPLICATE KEY UPDATE v = NULL, enc = VALUES(enc), mask = VALUES(mask), updated_by = VALUES(updated_by), updated_at = UTC_TIMESTAMP()')
        ->execute([$name, $blob, $mask, $adminId]);
    vsTelConf(true);
    return $mask;
}
function vsTelKeysSet(): bool { return vsTelSecret('mango.api_key') !== null && vsTelSecret('mango.api_salt') !== null; }
/* ---------------- номера и режим подключения (решение Игоря 17.10) ---------------- */
/** Главный номер сайта (техподдержка). Только для показа в контактах. В подтверждении и подмене НЕ участвует. */
function vsTelSupportNumber(): string { $d = PhoneUtil::to11((string)vsTelGet('site.support_phone', '')); return preg_match('/^7\d{10}$/', $d) ? $d : ''; }
/** Номер подтверждения из админки: 11 цифр, не главный номер и не номер пула. Иначе '' (способы «входящий звонок» и «звонок-код» выключены). */
function vsTelVerifyNumber(): string {
    $d = PhoneUtil::to11((string)vsTelGet('mango.verify_number', ''));
    if (!preg_match('/^7\d{10}$/', $d) || $d === vsTelSupportNumber()) return '';
    foreach ((array)vsTelGet('masking.pool', []) as $n) if (PhoneUtil::to11((string)$n) === $d) return '';
    return $d;
}
function vsTelMode(): string { $m = (string)vsTelGet('mango.mode', 'off'); return in_array($m, ['off', 'test', 'work'], true) ? $m : 'off'; }
function vsTelTestNumbers(): array { $o = []; foreach ((array)vsTelGet('mango.test_numbers', []) as $n) { $d = PhoneUtil::to11((string)$n); if (preg_match('/^7\d{10}$/', $d)) $o[$d] = true; } return array_map('strval', array_slice(array_keys($o), 0, 10)); }
/** Можно ли звонить/слать код этому номеру в текущем режиме: work — всем; test — только тестовым номерам сотрудников; off — никому. */
function vsTelModeAllows(?string $p11): bool {
    $m = vsTelMode(); if ($m === 'work') return true;
    return $m === 'test' && $p11 !== null && in_array(PhoneUtil::to11($p11), vsTelTestNumbers(), true);
}
/** Статус для админки: off «не подключено» | test «тест» | work «работает» (+ почему не работает). */
function vsTelStatus(): array {
    $m = vsTelMode();
    if ($m === 'off') return ['k' => 'off', 't' => 'не подключено', 'why' => vsTelKeysSet() ? 'Режим «не подключено» — сайт Манго не использует' : 'Ключи API не введены'];
    if (!vsTelKeysSet()) return ['k' => 'off', 't' => 'не подключено', 'why' => $m === 'test' ? 'Нет тестовых ключей' : 'Нет рабочих ключей'];
    if (!vsTelReady()) return ['k' => $m === 'test' ? 'test' : 'off', 't' => $m === 'test' ? 'тест' : 'не подключено', 'why' => 'Нажмите «Проверить подключение»'];
    return $m === 'test' ? ['k' => 'test', 't' => 'тест', 'why' => 'Коды и звонки — только тестовым номерам сотрудников'] : ['k' => 'work', 't' => 'работает', 'why' => ''];
}
/** Подключение проверено: ключи есть и последняя «Проверка подключения» прошла не раньше смены ключей. */
function vsTelReady(): bool {
    if (vsTelMode() === 'off' || !vsTelKeysSet()) return false;
    $t = vsTelGet('test.last', null);
    return is_array($t) && !empty($t['ok']);
}

/* ---------------- колокольчик (пакет 53) ---------------- */
function vsTelAlert(string $kind, string $title, string $text, string $ref, string $sev = 'warn'): void {
    try {
        if (!function_exists('vsAdminNotify') && is_file(($_SERVER['DOCUMENT_ROOT'] ?? '') . '/lib/admin/VsAdminNotify.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';
        if (function_exists('vsAdminNotify')) { vsAdminNotify($kind, $title, '/admin/telephony/', ['owner'], $text, $ref, $sev); return; }
        PhoneUtil::alertOwner($title . '. ' . $text, $ref);
    } catch (Throwable $e) { error_log('[tel] alert: ' . get_class($e)); }
}

/* ---------------- пакет телефона 12.10: ключи и номер подтверждения из админки ---------------- */
/** Вызывается из PhoneUtil::cfg() (правка patch/EDITS_12-10.txt): поверх config/phone.php кладёт ключи Манго, номер подтверждения и лимиты. */
function vsTelOverlayPhoneCfg(array $c): array {
    try {
        $k = vsTelSecret('mango.api_key'); $s = vsTelSecret('mango.api_salt');
        if ($k !== null && $s !== null) { $c['mango']['vpbx_api_key'] = $k; $c['mango']['vpbx_api_salt'] = $s; }
        $vn = vsTelVerifyNumber();                                         // решение 17.10: только ОТДЕЛЬНЫЙ номер из админки; значение из файла не берём
        $c['mango']['verify_number'] = $vn;
        $c['channels'] = ($vn !== '' && vsTelMode() !== 'off') ? ['call'] : [];   // нет номера подтверждения — входящий звонок выключен (PhoneCode → CHANNEL_OFF «подтвердите e-mail»)
        foreach (['per_number_hour', 'per_ip_day', 'per_ip_day_hard'] as $l) $c['limits'][$l] = (int)vsTelGet('limits.' . $l);
    } catch (Throwable $e) { error_log('[tel] overlay: ' . get_class($e)); }
    return $c;
}
function vsTelVerifyFromFile(): bool {
    try { $n = (string)((PhoneUtil::cfg()['mango']['verify_number'] ?? '')); return (bool)preg_match('/^7\d{10}$/', PhoneUtil::to11($n)); } catch (Throwable $e) { return false; }
}
/** Работает ли способ ПРЯМО СЕЙЧАС (учитывая ключи, выключатели и потолки расходов). call — бесплатный входящий, остальное платное. */
function vsTelMethodOk(string $m): bool {
    if ($m === 'call') return vsTelVerifyNumber() !== '' && vsTelMode() !== 'off' && vsTelKeysSet();   // номер из файла 12.10 не используем (17.10)
    $base = vsTelReady() && (string)vsTelGet('mango.extension', '') !== '';
    if ($m === 'voice') return $base && vsTelVerifyNumber() !== '' && vsTelOn('voice_codes') && (string)vsTelGet('mango.code_ivr', '') !== '' && vsTelBudgetOk('calls');
    if ($m === 'sms') return $base && vsTelOn('sms_codes') && vsTelBudgetOk('sms');
    return false;
}
function vsTelSmsAvailable(): bool { return vsTelMethodOk('sms'); }
/** Способы для окна подтверждения в порядке «основной → запасной → последний» (для data-methods в шаблоне). */
function vsTelMethods(): array {
    $o = [];
    foreach (['code.method', 'code.fallback', 'code.last'] as $k) { $m = (string)vsTelGet($k); if (in_array($m, ['call', 'voice', 'sms'], true) && !in_array($m, $o, true) && vsTelMethodOk($m)) $o[] = $m; }
    if ($o === [] && vsTelMethodOk('call')) $o[] = 'call';
    return $o;
}

/* ---------------- служебное ---------------- */
function vsTelSess(): string {
    if (session_status() !== PHP_SESSION_ACTIVE) throw new RuntimeException('NO_SESSION');
    if (empty($_SESSION['vs_tel_sess']) || !is_string($_SESSION['vs_tel_sess'])) $_SESSION['vs_tel_sess'] = bin2hex(random_bytes(16));
    return hash('sha256', $_SESSION['vs_tel_sess']);
}
function vsTelHmac(string $v): string {
    if (!defined('V7_PEPPER') && class_exists('PhoneUtil')) { PhoneUtil::hash(''); } $p = defined('V7_PEPPER') ? (string)constant('V7_PEPPER') : '';
    if (strlen($p) < 32) throw new RuntimeException('NO_PEPPER');
    return hash_hmac('sha256', $v, $p);
}
function vsTelDevice(): ?string {
    $d = $_COOKIE[VSTEL_DEVICE_COOKIE] ?? '';
    return (is_string($d) && preg_match('/^[A-Za-z0-9_-]{16,64}$/', $d)) ? vsTelHmac('dev|' . $d) : null;
}
function vsTelFail(string $code, string $msg, int $http, array $extra = []): array { return ['ok' => false, 'code' => $code, 'error' => $msg, 'http' => $http] + $extra; }
function vsTelLog(PDO $pdo, ?string $ph, string $ip, string $purpose, string $action, ?int $uid): int {
    $pdo->prepare('INSERT INTO vs_phone_log (phone_hash, ip, purpose, action, user_id, created_at) VALUES (?, ' . ($ip !== '' ? 'INET6_ATON(?)' : 'NULL') . ', ?, ?, ?, UTC_TIMESTAMP())')
        ->execute($ip !== '' ? [$ph, $ip, $purpose, $action, $uid] : [$ph, $purpose, $action, $uid]);
    return (int)$pdo->lastInsertId();
}
function vsTelCount(PDO $pdo, string $sql, array $args): int { $st = $pdo->prepare($sql); $st->execute($args); return (int)$st->fetchColumn(); }

/* =====================================================================================
   КОДЫ: общие проверки для платных способов (SMS, звонок-код). Проверки — ДО отправки; запись в журнал — ДО подсчёта
   (insert-first, как в 12.10: параллельные запросы не проскакивают). Лимиты на номер общие для ВСЕХ способов, включая входящий звонок.
   Возвращает ['ok'=>true, 'p','ph','ip','ipH','dev','sess','log','rs'] или ошибку.
   ===================================================================================== */
function vsTelGuard(PDO $pdo, string $phoneRaw, string $purpose, ?int $uid, bool $captchaOk, string $startAction): array {
    $p = PhoneUtil::normalize($phoneRaw);
    if ($p === null) return vsTelFail('PHONE_NOT_MOBILE', 'Введите российский мобильный номер: +7 9XX XXX-XX-XX.', 422);
    if (!vsTelModeAllows($p)) return vsTelFail('CHANNEL_OFF', 'Подтверждение по телефону ещё настраивается — подтвердите e-mail.', 503, ['fallback' => 'email']);   // режим «тест»/«не подключено»
    $ph = PhoneUtil::hash($p); $ip = PhoneUtil::clientIp(); $ipH = $ip !== '' ? vsTelHmac('ip|' . $ip) : null; $dev = vsTelDevice(); $sess = vsTelSess();
    if (vsTelCount($pdo, "SELECT COUNT(*) FROM vs_phone_log WHERE phone_hash = ? AND action = 'code_bad' AND created_at > UTC_TIMESTAMP() - INTERVAL 15 MINUTE", [$ph]) >= 5)
        return vsTelFail('LOCKED', 'Слишком много неверных кодов. Попробуйте через 15 минут.', 429, ['wait' => 900]);
    $rs = (int)vsTelGet('limits.resend_sec');
    $last = vsTelCount($pdo, 'SELECT COALESCE(TIMESTAMPDIFF(SECOND, MAX(created_at), UTC_TIMESTAMP()), 99999) FROM vs_phone_verifications WHERE sess_hash = ? AND phone_hash = ?', [$sess, $ph]);
    if ($last < $rs) return vsTelFail('RESEND_WAIT', 'Новый код можно запросить чуть позже.', 429, ['wait' => $rs - $last]);

    $logId = vsTelLog($pdo, $ph, $ip, $purpose, $startAction, $uid);
    $relabel = function (string $a) use ($pdo, $logId): void { $pdo->prepare('UPDATE vs_phone_log SET action = ? WHERE id = ?')->execute([$a, $logId]); };
    $starts = "('sms_start','voice_start','call_start')";
    $perH = vsTelCount($pdo, "SELECT COUNT(*) FROM vs_phone_log WHERE phone_hash = ? AND action IN $starts AND created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR", [$ph]);
    $perD = vsTelCount($pdo, "SELECT COUNT(*) FROM vs_phone_log WHERE phone_hash = ? AND action IN $starts AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY", [$ph]);
    if ($perH > (int)vsTelGet('limits.per_number_hour') || $perD > (int)vsTelGet('limits.per_number_day')) { $relabel('blocked_rate'); return vsTelFail('RATE_NUMBER', 'Слишком много запросов для этого номера. Попробуйте через час.', 429, ['wait' => 3600]); }
    if ($ip !== '') {
        $perIp = vsTelCount($pdo, "SELECT COUNT(*) FROM vs_phone_log WHERE ip = INET6_ATON(?) AND action IN $starts AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY", [$ip]);
        if ($perIp > (int)vsTelGet('limits.per_ip_day_hard')) { $relabel('blocked_ip'); return vsTelFail('RATE_IP', 'Слишком много запросов с вашей сети. Попробуйте завтра или подтвердите e-mail.', 429, ['wait' => 86400]); }
        if ($perIp > (int)vsTelGet('limits.per_ip_day') && !$captchaOk) { $relabel('blocked_captcha'); return vsTelFail('CAPTCHA_REQUIRED', 'Подтвердите, что вы не робот.', 428, ['captcha' => true]); }
    }
    if ($dev !== null && vsTelCount($pdo, 'SELECT COUNT(*) FROM vs_phone_verifications WHERE device_hash = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY', [$dev]) >= (int)vsTelGet('limits.per_device_day')) {
        $relabel('blocked_device'); return vsTelFail('RATE_DEVICE', 'С этого устройства сегодня запрошено много кодов. Попробуйте завтра.', 429, ['wait' => 86400]);
    }
    $black = function_exists('vsPhoneBlacklisted') && vsPhoneBlacklisted($ph);
    if ($black) $relabel('blocked_list');                                 // отвечаем как обычно, но ничего не шлём (12.10: список не читается перебором)
    return ['ok' => true, 'p' => $p, 'ph' => $ph, 'ip' => $ip, 'ipH' => $ipH, 'dev' => $dev, 'sess' => $sess, 'relabel' => $relabel, 'rs' => $rs, 'black' => $black];
}

/* SMS-код (ПОСЛЕДНИЙ способ). Если SMS стоит последним — разрешена только после неудачного звонка-кода в этой сессии
   (или когда звонок-код сейчас недоступен). Входящий звонок к нам человек мог и не пробовать — его кнопка всегда рядом. */
function vsTelCodeSend(PDO $pdo, string $phoneRaw, string $purpose, ?int $uid, bool $captchaOk): array {
    if (!vsTelMethodOk('sms')) return vsTelFail('CHANNEL_OFF', 'Код по SMS сейчас недоступен — подтвердите звонком.', 503, ['fallback' => 'call']);
    if ((string)vsTelGet('code.last') === 'sms' && vsTelMethodOk('voice')) {
        $p0 = PhoneUtil::normalize($phoneRaw);
        $tried = $p0 !== null && vsTelCount($pdo, "SELECT COUNT(*) FROM vs_phone_verifications WHERE sess_hash = ? AND phone_hash = ? AND type = 'voice' AND is_verified = 0
                                                  AND status IN ('failed','expired','locked') AND created_at > UTC_TIMESTAMP() - INTERVAL 30 MINUTE", [vsTelSess(), PhoneUtil::hash($p0)]) > 0;
        if (!$tried) return vsTelFail('TRY_CALL_FIRST', 'Сначала попробуйте звонок — это бесплатно. SMS можно получить, если звонок не прошёл.', 409, ['fallback' => 'voice']);
    }
    $g = vsTelGuard($pdo, $phoneRaw, $purpose, $uid, $captchaOk, 'sms_start'); if (empty($g['ok'])) return $g;
    $code = str_pad((string)random_int(0, 999999), 6, '0', STR_PAD_LEFT);
    $cmd = 'vs58sms-' . bin2hex(random_bytes(8));
    $pdo->prepare("UPDATE vs_phone_verifications SET status = 'expired' WHERE sess_hash = ? AND phone_hash = ? AND purpose = ? AND status IN ('sent','delivered')")->execute([$g['sess'], $g['ph'], $purpose]);
    $pdo->prepare("INSERT INTO vs_phone_verifications (phone_hash, purpose, type, code_hash, sess_hash, user_id, ip_hash, device_hash, status, command_id, expires_at, created_at)
                   VALUES (?, ?, 'sms', ?, ?, ?, ?, ?, 'sent', ?, UTC_TIMESTAMP() + INTERVAL 300 SECOND, UTC_TIMESTAMP())")
        ->execute([$g['ph'], $purpose, vsTelHmac('code|' . $code . '|' . $g['sess']), $g['sess'], $uid, $g['ipH'], $g['dev'], $cmd]);
    $vid = (int)$pdo->lastInsertId();
    if ($g['black']) { sodium_memzero($code); return ['ok' => true, 'ttl' => 300, 'resend' => $g['rs'], 'length' => 6]; }

    $tpl = (string)vsTelGet('code.sms_text');
    $text = strpos($tpl, '{code}') === false ? 'ВикСейл: код ' . $code . '. Никому его не сообщайте.' : str_replace('{code}', $code, $tpl);
    sodium_memzero($code);
    $payload = ['command_id' => $cmd, 'text' => mb_substr($text, 0, 268), 'from_extension' => (string)vsTelGet('mango.extension'), 'to_number' => $g['p']];
    if ((string)vsTelGet('mango.sms_sender', '') !== '') $payload['sms_sender'] = (string)vsTelGet('mango.sms_sender');
    $r = VsMango::call('commands/sms', $payload);
    sodium_memzero($text); unset($payload);
    $pdo->prepare('INSERT INTO vs_sms_log (verification_id, kind, phone_hash, phone_mask, command_id, status, result_code, cost_kop, created_at, updated_at) VALUES (?, \'code\', ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP())')
        ->execute([$vid, $g['ph'], PhoneUtil::mask($g['p']), $cmd, $r['ok'] ? 'sent' : 'failed', $r['result'], $r['ok'] ? (int)vsTelTariff()['sms_kop'] : 0]);
    if (!$r['ok']) {
        $pdo->prepare("UPDATE vs_phone_verifications SET status = 'failed' WHERE id = ?")->execute([$vid]);
        ($g['relabel'])('sms_failed');
        vsTelAlert('tel_error', 'Телефония: SMS-код не отправлен', 'Манго ответил ошибкой (' . ($r['result'] ?? $r['error']) . '). Людям предложен звонок.', 'sms_fail:' . gmdate('YmdH'));
        return vsTelFail('SEND_FAILED', 'Не удалось отправить SMS. Подтвердите номер звонком.', 503, ['fallback' => 'call']);
    }
    vsTelBudgetOk('sms', true);
    return ['ok' => true, 'ttl' => 300, 'resend' => $g['rs'], 'length' => 6];
}

/* ЗВОНОК-КОД (ЗАПАСНОЙ способ). В API Манго нет «звонка с кодом в номере», поэтому так (методы 3.2.1 и 3.1.5):
   сайт показывает человеку 4 цифры → commands/callback: АТС звонит на его номер (from.number) и соединяет с голосовым меню «Наберите код»
   (to_number = mango.code_ivr) → человек набирает цифры → событие /events/dtmf → vsTelEvent сверяет хэш. Номер доказан: код видел только тот,
   кто запросил, а набрать его можно только с телефона, на который мы позвонили. Окно опрашивает voice_check раз в 3 с.
   СВЕРИТЬ НА ЖИВОМ ЗВОНКЕ (этап 6): приходит ли /events/dtmf с initiator/from_number = номер человека. Если нет — выключить telephony.voice_codes. */
function vsTelVoiceStart(PDO $pdo, string $phoneRaw, string $purpose, ?int $uid, bool $captchaOk): array {
    if (!vsTelMethodOk('voice')) return vsTelFail('CHANNEL_OFF', 'Звонок с кодом сейчас недоступен — позвоните нам сами (бесплатно).', 503, ['fallback' => 'call']);
    $g = vsTelGuard($pdo, $phoneRaw, $purpose, $uid, $captchaOk, 'voice_start'); if (empty($g['ok'])) return $g;
    $code = str_pad((string)random_int(0, 9999), 4, '0', STR_PAD_LEFT);
    $pdo->prepare("UPDATE vs_phone_verifications SET status = 'expired' WHERE sess_hash = ? AND phone_hash = ? AND purpose = ? AND status IN ('sent','delivered')")->execute([$g['sess'], $g['ph'], $purpose]);
    $pdo->prepare("INSERT INTO vs_phone_verifications (phone_hash, purpose, type, code_hash, sess_hash, user_id, ip_hash, device_hash, status, expires_at, created_at)
                   VALUES (?, ?, 'voice', ?, ?, ?, ?, ?, 'sent', UTC_TIMESTAMP() + INTERVAL 300 SECOND, UTC_TIMESTAMP())")
        ->execute([$g['ph'], $purpose, vsTelHmac('code|' . $code . '|' . $g['sess']), $g['sess'], $uid, $g['ipH'], $g['dev']]);
    $vid = (int)$pdo->lastInsertId(); $cmd = 'vs58vc-' . $vid . '-' . bin2hex(random_bytes(4));
    $pdo->prepare('UPDATE vs_phone_verifications SET command_id = ? WHERE id = ?')->execute([$cmd, $vid]);
    if (!$g['black']) {
        $line = vsTelVerifyNumber();                                      // звонок-код идёт с ОТДЕЛЬНОГО номера подтверждения (не с 653-95-47)
        $r = VsMango::call('commands/callback', ['command_id' => $cmd, 'from' => ['extension' => (string)vsTelGet('mango.extension'), 'number' => $g['p']],
                                                 'to_number' => (string)vsTelGet('mango.code_ivr'), 'line_number' => $line]);
        if (!$r['ok']) {
            $pdo->prepare("UPDATE vs_phone_verifications SET status = 'failed' WHERE id = ?")->execute([$vid]);
            ($g['relabel'])('voice_failed');
            return vsTelFail('SEND_FAILED', 'Не получилось позвонить. Позвоните нам сами или получите код по SMS.', 503, ['fallback' => 'sms']);
        }
        vsTelBudgetOk('calls', true);
    }
    return ['ok' => true, 'show_code' => $code, 'ttl' => 300, 'resend' => $g['rs'], 'call_from' => vsTelPretty(vsTelVerifyNumber())];
}
/** Окно спрашивает раз в 3 с: набрал ли человек код на телефоне. Успех — одноразово (FOR UPDATE). */
function vsTelVoiceCheck(PDO $pdo, string $phoneRaw, string $purpose, ?int $uid): array {
    $p = PhoneUtil::normalize($phoneRaw); if ($p === null) return vsTelFail('PHONE_NOT_MOBILE', 'Введите российский мобильный номер.', 422);
    $pdo->beginTransaction();
    try {
        $st = $pdo->prepare("SELECT id, user_id, status, is_verified, attempts, expires_at < UTC_TIMESTAMP() AS old FROM vs_phone_verifications
                             WHERE sess_hash = ? AND phone_hash = ? AND purpose = ? AND type = 'voice' ORDER BY id DESC LIMIT 1 FOR UPDATE");
        $st->execute([vsTelSess(), PhoneUtil::hash($p), $purpose]); $v = $st->fetch(PDO::FETCH_ASSOC);
        if (!$v || in_array($v['status'], ['used', 'expired'], true) || ($purpose === 'confirm' && (int)$v['user_id'] !== (int)$uid)) { $pdo->commit(); return vsTelFail('NO_WAIT', 'Сначала нажмите «Позвоните мне».', 409); }
        if ((int)$v['is_verified'] === 1 && $v['status'] === 'verified') {
            $pdo->prepare("UPDATE vs_phone_verifications SET status = 'used', verified_at = UTC_TIMESTAMP() WHERE id = ?")->execute([$v['id']]);
            vsTelLog($pdo, PhoneUtil::hash($p), PhoneUtil::clientIp(), $purpose, 'voice_confirmed', $uid);
            $pdo->commit(); return ['ok' => true, 'phone' => $p];
        }
        if ($v['status'] === 'locked') { $pdo->commit(); return vsTelFail('LOCKED', 'Код набран неверно несколько раз. Попробуйте через 15 минут.', 429, ['wait' => 900, 'fallback' => 'call']); }
        if ($v['status'] === 'failed') { $pdo->commit(); return vsTelFail('SEND_FAILED', 'Звонок не прошёл. Позвоните нам сами или получите код по SMS.', 503, ['fallback' => 'sms']); }
        if ((int)$v['old'] === 1) { $pdo->prepare("UPDATE vs_phone_verifications SET status = 'expired' WHERE id = ?")->execute([$v['id']]); $pdo->commit(); return vsTelFail('EXPIRED', 'Время вышло. Позвоните нам сами или получите код по SMS.', 410, ['fallback' => 'sms']); }
        $pdo->commit(); return ['ok' => false, 'pending' => true, 'left' => 5 - (int)$v['attempts']];
    } catch (Throwable $e) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $e; }
}

/* Проверка SMS-кода: сравнение хэшей (hash_equals), срок 5 минут, 5 попыток на код, блок номера 15 минут, одноразово (транзакция + FOR UPDATE). */
function vsTelCodeCheck(PDO $pdo, string $phoneRaw, string $purpose, ?int $uid, string $code): array {
    $p = PhoneUtil::normalize($phoneRaw);
    if ($p === null) return vsTelFail('PHONE_NOT_MOBILE', 'Введите российский мобильный номер.', 422);
    if (!preg_match('/^\d{6}$/', $code)) return vsTelFail('BAD_CODE', 'Код — 6 цифр из SMS.', 422);
    $ph = PhoneUtil::hash($p); $sess = vsTelSess(); $ip = PhoneUtil::clientIp();
    if (vsTelCount($pdo, "SELECT COUNT(*) FROM vs_phone_log WHERE phone_hash = ? AND action = 'code_bad' AND created_at > UTC_TIMESTAMP() - INTERVAL 15 MINUTE", [$ph]) >= 5)
        return vsTelFail('LOCKED', 'Слишком много неверных кодов. Попробуйте через 15 минут.', 429, ['wait' => 900]);
    $pdo->beginTransaction();
    try {
        $st = $pdo->prepare("SELECT id, code_hash, user_id, attempts, expires_at < UTC_TIMESTAMP() AS old FROM vs_phone_verifications
                             WHERE sess_hash = ? AND phone_hash = ? AND purpose = ? AND type = 'sms' AND status IN ('sent','delivered') ORDER BY id DESC LIMIT 1 FOR UPDATE");
        $st->execute([$sess, $ph, $purpose]); $v = $st->fetch(PDO::FETCH_ASSOC);
        if (!$v) { $pdo->commit(); return vsTelFail('NO_WAIT', 'Сначала запросите код.', 409); }
        if ($purpose === 'confirm' && (int)$v['user_id'] !== (int)$uid) { $pdo->commit(); return vsTelFail('NO_WAIT', 'Сначала запросите код.', 409); }
        if ((int)$v['old'] === 1) { $pdo->prepare("UPDATE vs_phone_verifications SET status = 'expired' WHERE id = ?")->execute([$v['id']]); $pdo->commit(); return vsTelFail('EXPIRED', 'Срок кода истёк. Запросите новый.', 410); }
        if (hash_equals((string)$v['code_hash'], vsTelHmac('code|' . $code . '|' . $sess))) {
            $pdo->prepare("UPDATE vs_phone_verifications SET status = 'used', is_verified = 1, verified_at = UTC_TIMESTAMP() WHERE id = ? AND status IN ('sent','delivered')")->execute([$v['id']]);
            vsTelLog($pdo, $ph, $ip, $purpose, 'sms_confirmed', $uid);
            $pdo->commit();
            return ['ok' => true, 'phone' => $p];
        }
        $att = (int)$v['attempts'] + 1;
        $pdo->prepare('UPDATE vs_phone_verifications SET attempts = ?, status = ? WHERE id = ?')->execute([$att, $att >= 5 ? 'locked' : 'sent', $v['id']]);
        vsTelLog($pdo, $ph, $ip, $purpose, 'code_bad', $uid);
        $pdo->commit();
        if ($att >= 5) return vsTelFail('LOCKED', 'Слишком много неверных кодов. Попробуйте через 15 минут.', 429, ['wait' => 900]);
        return vsTelFail('CODE_WRONG', 'Код не подошёл. Осталось попыток: ' . (5 - $att) . '.', 422, ['left' => 5 - $att]);
    } catch (Throwable $e) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $e; }
}

/** Служебная SMS (не реклама!): только «Безопасность аккаунта» по желанию человека (пакет 18, sms_security). Текст не хранится. */
function vsSmsSend(string $phoneRaw, string $text, string $kind = 'security'): bool {
    if (!in_array($kind, ['security', 'test'], true)) return false;
    if (($kind === 'security' && !(function_exists('feature') && filter_var(feature('lk_settings.sms_security'), FILTER_VALIDATE_BOOLEAN))) || !vsTelReady() || (string)vsTelGet('mango.extension', '') === '') return false;
    $p = PhoneUtil::normalize($phoneRaw); if ($p === null) return false;
    $cmd = 'vs58' . ($kind === 'test' ? 'tst' : 'sec') . '-' . bin2hex(random_bytes(8));
    $payload = ['command_id' => $cmd, 'text' => mb_substr($text, 0, 268), 'from_extension' => (string)vsTelGet('mango.extension'), 'to_number' => $p];
    if ((string)vsTelGet('mango.sms_sender', '') !== '') $payload['sms_sender'] = (string)vsTelGet('mango.sms_sender');
    $r = VsMango::call('commands/sms', $payload);
    vsTelDb()->prepare('INSERT INTO vs_sms_log (kind, phone_hash, phone_mask, command_id, status, result_code, cost_kop, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP())')
        ->execute([$kind, PhoneUtil::hash($p), PhoneUtil::mask($p), $cmd, $r['ok'] ? 'sent' : 'failed', $r['result'], $r['ok'] ? (int)vsTelTariff()['sms_kop'] : 0]);
    return $r['ok'];
}

/* =====================================================================================
   ДЕНЬГИ: тарифы с историей версий (как пакет 46), расходы, потолки, лампочки, расход «Связь» для Бухгалтера (31).
   Всё — ОЦЕНКА по тарифам из настроек и нашим журналам; точные суммы — в выписке/счёте Манго. Сутки и месяц — по Москве (как считает Манго).
   ===================================================================================== */
defined('VSTEL_TARIFF_DEF') || define('VSTEL_TARIFF_DEF', [   // если таблица пуста (данные переписки Игоря с Манго 12–13.10)
    'id' => 0, 'plan' => 'Виртуальная АТС до 3 сотрудников', 'abon_kop' => 484000, 'pkg_min' => 150, 'pkg_kop' => 30000, 'min_kop' => 197,
    'sms_kop' => 1300, 'sender_kop_month' => 800000, 'label_kop' => 32, 'number_city_kop' => 105000, 'number_mobile_kop' => 95000, 'valid_from' => '2026-10-13', 'note' => '']);
function vsTelTariff(?string $dateMsk = null): array {
    static $c = [];
    $d = $dateMsk ?? vsTelMskDate();
    if (isset($c[$d])) return $c[$d];
    try {
        $st = vsTelDb()->prepare('SELECT * FROM vs_tel_tariffs WHERE valid_from <= ? ORDER BY valid_from DESC, id DESC LIMIT 1'); $st->execute([$d]);
        $r = $st->fetch(PDO::FETCH_ASSOC);
        if ($r) { foreach ($r as $k => $v) if (is_numeric($v) && $k !== 'valid_from') $r[$k] = (int)$v; return $c[$d] = $r + VSTEL_TARIFF_DEF; }
    } catch (Throwable $e) { error_log('[tel] tariff: ' . get_class($e)); }
    return $c[$d] = VSTEL_TARIFF_DEF;
}
function vsTelMskDate(int $ts = 0): string { return (new DateTimeImmutable('@' . ($ts ?: time())))->setTimezone(new DateTimeZone('Europe/Moscow'))->format('Y-m-d'); }
/** Границы московских суток/месяца в UTC для запросов: [aUtc, bUtc). */
function vsTelUtcRange(string $fromMsk, string $toMskExcl): array {
    $z = new DateTimeZone('Europe/Moscow'); $u = new DateTimeZone('UTC');
    return [(new DateTimeImmutable($fromMsk . ' 00:00:00', $z))->setTimezone($u)->format('Y-m-d H:i:s'), (new DateTimeImmutable($toMskExcl . ' 00:00:00', $z))->setTimezone($u)->format('Y-m-d H:i:s')];
}
/** Сколько чего было за период (UTC-границы): SMS, звонки через сайт, звонки-коды, входящие подтверждения, исходящие минуты. */
function vsTelUsage(string $a, string $b): array {
    $pdo = vsTelDb();
    $s = $pdo->prepare("SELECT COUNT(*) n, COALESCE(SUM(cost_kop),0) k FROM vs_sms_log WHERE status NOT IN ('failed','rejected') AND created_at >= ? AND created_at < ?"); $s->execute([$a, $b]); $sms = $s->fetch(PDO::FETCH_ASSOC);
    $c = $pdo->prepare("SELECT scheme, COUNT(*) n, COALESCE(SUM(bill_min),0) m FROM vs_call_log WHERE started_at >= ? AND started_at < ? GROUP BY scheme"); $c->execute([$a, $b]);
    $by = ['callback' => [0, 0], 'virtual' => [0, 0], 'code' => [0, 0], 'unknown' => [0, 0]];
    foreach ($c->fetchAll(PDO::FETCH_ASSOC) as $r) $by[$r['scheme']] = [(int)$r['n'], (int)$r['m']];
    $i = $pdo->prepare("SELECT COUNT(*) FROM vs_phone_log WHERE action IN ('confirmed','call_confirmed') AND created_at >= ? AND created_at < ?"); $i->execute([$a, $b]);
    return ['sms_n' => (int)$sms['n'], 'sms_kop' => (int)$sms['k'], 'site_n' => $by['callback'][0] + $by['virtual'][0], 'site_min' => $by['callback'][1] + $by['virtual'][1],
            'code_n' => $by['code'][0], 'code_min' => $by['code'][1], 'in_n' => (int)$i->fetchColumn(), 'out_min' => $by['callback'][1] + $by['virtual'][1] + $by['code'][1]];
}
/** Стоимость исходящих минут за [from, to) внутри месяца с учётом пакета (первые pkg_min минут месяца — в абонплате). */
function vsTelCallKop(string $fromMsk, string $toMskExcl): int {
    $m1 = substr($fromMsk, 0, 7) . '-01'; $t = vsTelTariff($fromMsk);
    [$a0, $a] = vsTelUtcRange($m1, $fromMsk); [, $b] = vsTelUtcRange($m1, $toMskExcl);
    $before = $a0 < $a ? vsTelUsage($a0, $a)['out_min'] : 0; $upto = vsTelUsage($a0, $b)['out_min'];
    return (max(0, $upto - $t['pkg_min']) - max(0, $before - $t['pkg_min'])) * $t['min_kop'];
}
/** Месяц для вкладки «Расходы и тарифы» и выгрузки. $ym = 'YYYY-MM' (по Москве). */
function vsTelMonth(string $ym, bool $withDays = true): array {
    if (!preg_match('/^\d{4}-(0[1-9]|1[0-2])$/', $ym)) $ym = substr(vsTelMskDate(), 0, 7);
    $first = $ym . '-01'; $next = (new DateTimeImmutable($first))->modify('+1 month')->format('Y-m-d'); $today = vsTelMskDate();
    $t = vsTelTariff(min($today, (new DateTimeImmutable($next))->modify('-1 day')->format('Y-m-d')));
    [$a, $b] = vsTelUtcRange($first, $next); $u = vsTelUsage($a, $b);
    $callKop = max(0, $u['out_min'] - $t['pkg_min']) * $t['min_kop'];
    $days = []; $cum = 0;
    for ($d = new DateTimeImmutable($first); $withDays && $d->format('Y-m-d') < $next && $d->format('Y-m-d') <= $today; $d = $d->modify('+1 day')) {
        $ds = $d->format('Y-m-d'); [$x, $y] = vsTelUtcRange($ds, $d->modify('+1 day')->format('Y-m-d')); $du = vsTelUsage($x, $y);
        $ck = (max(0, $cum + $du['out_min'] - $t['pkg_min']) - max(0, $cum - $t['pkg_min'])) * $t['min_kop']; $cum += $du['out_min'];
        $days[] = ['date' => $ds, 'site_n' => $du['site_n'], 'site_min' => $du['site_min'], 'code_n' => $du['code_n'], 'code_min' => $du['code_min'], 'in_n' => $du['in_n'],
                   'sms_n' => $du['sms_n'], 'sms_kop' => $du['sms_kop'], 'call_kop' => $ck, 'total_kop' => $du['sms_kop'] + $ck];
    }
    $dim = (int)(new DateTimeImmutable($first))->format('t'); $passed = $ym === substr($today, 0, 7) ? (int)substr($today, 8, 2) : $dim;
    $usage = $u['sms_kop'] + $callKop; $isCur = $ym === substr($today, 0, 7);
    $sender = (string)vsTelGet('mango.sms_sender', '') !== '' ? $t['sender_kop_month'] : 0;
    return ['month' => $ym, 'tariff' => $t, 'usage' => $u, 'pkg_min' => $t['pkg_min'], 'pkg_left' => max(0, $t['pkg_min'] - $u['out_min']),
            'sms_kop' => $u['sms_kop'], 'call_kop' => $callKop, 'abon_kop' => $t['abon_kop'], 'sender_kop' => $sender,
            'total_kop' => $usage + $t['abon_kop'] + $sender,
            'forecast_kop' => ($isCur ? (int)round($usage / $passed * $dim) : $usage) + $t['abon_kop'] + $sender, 'days' => $days];
}
/** Расход «Связь» за период для Бухгалтера (пакет 31): абонплата — в том месяце, чьё 1-е число попало в период. Даты — по Москве, включительно. */
function vsTelExpense(string $fromMsk, string $toMsk): array {
    $toEx = (new DateTimeImmutable($toMsk))->modify('+1 day')->format('Y-m-d');
    [$a, $b] = vsTelUtcRange($fromMsk, $toEx); $u = vsTelUsage($a, $b);
    $call = 0; $abon = 0;
    for ($m = new DateTimeImmutable(substr($fromMsk, 0, 7) . '-01'); $m->format('Y-m-d') < $toEx; $m = $m->modify('+1 month')) {
        $ms = $m->format('Y-m-d'); $me = $m->modify('+1 month')->format('Y-m-d');
        $call += vsTelCallKop(max($ms, $fromMsk), min($me, $toEx));
        if ($ms >= $fromMsk) $abon += vsTelTariff($ms)['abon_kop'];
    }
    return ['title' => 'Связь (Манго): абонплата, звонки, SMS — оценка по тарифам', 'sms_kop' => $u['sms_kop'], 'calls_kop' => $call, 'abon_kop' => $abon,
            'total_kop' => $u['sms_kop'] + $call + $abon, 'usage' => $u];
}
/**
 * Потолки: $kind = 'sms' | 'calls'. false — потолок суток этого вида ИЛИ месяца (всё с абонплатой) достигнут → платный способ выключается сам.
 * $after = true (после отправки) — проверить пороги и позвать людей: ≥ warn_pct — колокольчик, ≥ 100 % — тревога (раз в сутки на тему).
 */
function vsTelBudget(): array {
    static $c = null; if ($c !== null) return $c;
    $today = vsTelMskDate(); $tom = (new DateTimeImmutable($today))->modify('+1 day')->format('Y-m-d');
    [$a, $b] = vsTelUtcRange($today, $tom); $u = vsTelUsage($a, $b);
    $mon = vsTelMonth(substr($today, 0, 7), false);
    $pct = fn(int $kop, int $lim) => $lim > 0 ? (int)floor($kop * 100 / ($lim * 100)) : 0;
    return $c = ['sms_kop' => $u['sms_kop'], 'sms_pct' => $pct($u['sms_kop'], (int)vsTelGet('budget.sms_rub_day')),
                 'calls_kop' => vsTelCallKop($today, $tom), 'calls_pct' => $pct(vsTelCallKop($today, $tom), (int)vsTelGet('budget.calls_rub_day')),
                 'month_kop' => $mon['total_kop'], 'month_pct' => $pct($mon['total_kop'], (int)vsTelGet('budget.month_rub')), 'forecast_kop' => $mon['forecast_kop'], 'pkg_left' => $mon['pkg_left']];
}
function vsTelBudgetOk(string $kind, bool $after = false): bool {
    try { $B = vsTelBudget(); } catch (Throwable $e) { error_log('[tel] budget: ' . get_class($e)); return true; }
    $p = max($kind === 'sms' ? $B['sms_pct'] : $B['calls_pct'], $B['month_pct']); $w = (int)vsTelGet('budget.warn_pct');
    $name = $kind === 'sms' ? 'SMS' : 'исходящие звонки';
    if ($p >= 100) {
        vsTelAlert('tel_balance', 'ТРЕВОГА. Телефония: потолок расходов достигнут — ' . $name . ' выключены', 'Сайт сам перешёл на бесплатные способы: входящий звонок на наш номер и чат. Поднять потолок — «Телефония и SMS → Баланс и лимиты».', 'budget100:' . $kind . ':' . vsTelMskDate(), 'warn');
        return false;
    }
    if ($after && $p >= $w) vsTelAlert('tel_balance', 'Телефония: израсходовано ' . $p . ' % потолка (' . $name . ')', 'При 100 % платные способы выключатся сами. Проверьте, не атака ли это (вкладка «SMS и коды»).', 'budget' . $w . ':' . $kind . ':' . vsTelMskDate());
    return true;
}
/** Лампочки состояния: tone ok (зелёный) | wait (янтарный) | off | bad | broken (красный мигающий). */
function vsTelLamps(): array {
    $b = vsTelGet('balance.cache', null); $low = is_array($b) && !empty($b['ok']) && $b['balance'] < (float)vsTelGet('balance.low_rub');
    $zero = is_array($b) && !empty($b['ok']) && $b['balance'] <= 0; $paused = (int)vsTelGet('breaker.until', 0) > time();
    try { $B = vsTelBudget(); } catch (Throwable $e) { $B = ['sms_pct' => 0, 'calls_pct' => 0, 'month_pct' => 0]; }
    if ($zero || $paused) $m = ['broken', $zero ? 'Нет денег на счёте' : 'Ошибка связи с Манго'];
    elseif (vsTelMode() === 'off') $m = ['off', 'Не подключено'];
    elseif (!vsTelKeysSet()) $m = ['wait', 'Ждёт ключей'];
    elseif (!vsTelReady()) $m = ['wait', 'Ждёт проверки'];
    elseif ($B['month_pct'] >= 100) $m = ['broken', 'Месячный потолок'];
    elseif (vsTelMode() === 'test') $m = ['wait', 'Тест: только номера сотрудников'];
    elseif ((bool)vsTelGet('mango.trial')) $m = ['wait', 'Тестовый период'];
    elseif ($low) $m = ['bad', 'Мало денег'];
    else $m = ['ok', 'Подключён, работает'];
    $one = function (string $k, string $t, bool $flag, bool $ok, int $pct, string $why) use ($paused, $zero): array {
        if (!$flag) return ['key' => $k, 't' => $t, 'tone' => 'off', 'x' => 'Выключено'];
        if ($paused || $zero || $pct >= 100) return ['key' => $k, 't' => $t, 'tone' => 'broken', 'x' => $pct >= 100 ? 'Потолок расходов' : 'Ошибка'];
        if (!$ok) return ['key' => $k, 't' => $t, 'tone' => 'wait', 'x' => $why];
        return ['key' => $k, 't' => $t, 'tone' => $pct >= (int)vsTelGet('budget.warn_pct') ? 'bad' : 'ok', 'x' => $pct >= (int)vsTelGet('budget.warn_pct') ? 'Почти потолок' : 'Работает'];
    };
    $mp = max($B['calls_pct'], $B['month_pct']);
    return ['mango' => ['tone' => $m[0], 'x' => $m[1]], 'methods' => [
        $one('call', 'Входящий звонок к нам (бесплатно)', true, vsTelMethodOk('call'), 0, vsTelVerifyNumber() === '' ? 'Нет номера подтверждения' : (vsTelKeysSet() ? 'Не подключено' : 'Ждёт ключей')),
        $one('voice', 'Звонок-код от нас (~2 ₽)', vsTelOn('voice_codes'), vsTelReady() && vsTelVerifyNumber() !== '' && (string)vsTelGet('mango.code_ivr', '') !== '' && (string)vsTelGet('mango.extension', '') !== '', $mp, vsTelVerifyNumber() === '' ? 'Нет номера подтверждения' : 'Нужны сотрудник и меню «Наберите код»'),
        $one('sms', 'SMS-код (13 ₽)', vsTelOn('sms_codes'), vsTelReady() && (string)vsTelGet('mango.extension', '') !== '', max($B['sms_pct'], $B['month_pct']), 'Ждёт проверки'),
        $one('site', 'Звонок через сайт', vsTelOn('masking'), vsTelReady() && vsTelPool() !== [], $mp, vsTelPool() === [] ? 'Нет подменных номеров' : 'Ждёт проверки'),
    ]];
}
/** Положить трубку: звонок на номер подтверждения засчитан — сбрасываем сразу (входящий не тарифицируется). Линия поддержки 653-95-47 сюда не относится. */
function vsTelHangup(string $callId): void {
    if ($callId === '' || !vsTelKeysSet()) return;
    try { VsMango::call('commands/call/hangup', ['command_id' => 'vs58hu-' . bin2hex(random_bytes(6)), 'call_id' => $callId]); } catch (Throwable $e) { error_log('[tel] hangup: ' . get_class($e)); }
}

/* =====================================================================================
   ПОДМЕННЫЕ НОМЕРА
   ===================================================================================== */
function vsTelPool(): array {
    $o = [];
    $sup = vsTelSupportNumber(); $ver = PhoneUtil::to11((string)vsTelGet('mango.verify_number', ''));
    foreach ((array)vsTelGet('masking.pool', []) as $n) { $d = PhoneUtil::to11((string)$n); if (preg_match('/^7\d{10}$/', $d) && $d !== $sup && $d !== $ver) $o[$d] = true; }   // 653-95-47 и номер подтверждения — никогда не подменные
    return array_keys($o);
}
/** Подменные номера работают: выключатель + ключи проверены + пул не пуст (+ служебный сотрудник для схемы callback). */
function vsTelMaskingLive(?string $scheme = null): bool {
    if (!vsTelOn('masking') || !vsTelReady() || !vsTelBudgetOk('calls')) return false;   // потолок расходов → карточка сама покажет «напишите в чат»
    $scheme = $scheme ?? (string)vsTelGet('masking.mode');
    if ($scheme === 'callback') return (string)vsTelGet('mango.extension', '') !== '' && vsTelPool() !== [];
    return vsTelPool() !== [];
}
function vsTelUserPhone(int $uid): ?string {
    $st = vsTelDb()->prepare('SELECT phone FROM ' . VSTEL_T_USERS . ' WHERE id = ? AND deleted_at IS NULL AND phone_verified_at IS NOT NULL');
    $st->execute([$uid]); $p = PhoneUtil::normalize((string)($st->fetchColumn() ?: ''));
    return $p;
}
function vsTelPretty(string $p11): string { return '+7 (' . substr($p11, 1, 3) . ') ' . substr($p11, 4, 3) . '-' . substr($p11, 7, 2) . '-' . substr($p11, 9, 2); }

/**
 * АДАПТЕР пакетов 42 и 08. Возвращает:
 *   ['ok'=>true, 'number'=>'+7XXXXXXXXXX', 'ttl'=>сек]  — схема virtual: покупатель звонит на подменный номер, АТС соединяет с продавцом;
 *   ['ok'=>true, 'callback'=>true]                       — схема callback: Манго звонит покупателю, затем продавцу; оба видят подменный номер.
 * Бросает RuntimeException при сбое (вызывающий отвечает 502 PROTECTED_FAILED / 409 CALL_UNAVAILABLE). Настоящие номера сторонам не раскрываются.
 */
if (!function_exists('vsProtectedCall')) {
function vsProtectedCall(int $viewerId, int $sellerId, int $listingId, ?string $scheme = null): array {
    $scheme = in_array($scheme, ['virtual', 'callback'], true) ? $scheme : (string)vsTelGet('masking.mode');
    if (!vsTelMaskingLive($scheme)) throw new RuntimeException('MASKING_OFF');
    /* АУДИТ 19-10 — исправлено: продавца не берём на веру от вызывающего — объявление должно быть его и активным; самому себе звонок не создаём */
    if ($viewerId < 1 || $sellerId < 1 || $viewerId === $sellerId) throw new RuntimeException('BAD_PAIR');
    if ($listingId > 0) {
        $chk = vsTelDb()->prepare('SELECT 1 FROM ' . VSTEL_T_ADS . " WHERE id = ? AND user_id = ? AND status = 'active'"); $chk->execute([$listingId, $sellerId]);   // АДАПТЕР: статус «активно» — как в базе сайта
        if (!$chk->fetchColumn()) throw new RuntimeException('BAD_LISTING');
    }
    $buyer = vsTelUserPhone($viewerId); $seller = vsTelUserPhone($sellerId);
    if ($buyer === null) throw new RuntimeException('BUYER_NO_PHONE');
    if ($seller === null) throw new RuntimeException('SELLER_NO_PHONE');
    if (!vsTelModeAllows($buyer) || !vsTelModeAllows($seller)) throw new RuntimeException('MASKING_OFF');   // режим «тест»: только между номерами сотрудников
    $bh = PhoneUtil::hash($buyer); $pdo = vsTelDb(); $ttl = max(5, min(60, (int)vsTelGet('masking.ttl_min'))) * 60;
    // лимиты звонков через сайт (решение 17.10): на покупателя и на продавца за сутки — защита от «прозвона» и расходов
    $nb = vsTelCount($pdo, 'SELECT COALESCE(SUM(calls),0) FROM vs_phone_masking_sessions WHERE buyer_user_id = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY', [$viewerId]);
    $ns = vsTelCount($pdo, 'SELECT COALESCE(SUM(calls),0) FROM vs_phone_masking_sessions WHERE seller_user_id = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY', [$sellerId]);
    if ($nb >= (int)vsTelGet('masking.calls_buyer_day') || $ns >= (int)vsTelGet('masking.calls_seller_day')) throw new RuntimeException('LIMIT');

    // та же пара «объявление + покупатель» уже держит номер — продлеваем, новый не берём
    $st = $pdo->prepare("SELECT id, virtual_number, TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(), expires_at) AS left_s FROM vs_phone_masking_sessions
                         WHERE advert_id = ? AND buyer_user_id = ? AND seller_user_id = ? AND scheme = ? AND status IN ('active','connected') AND expires_at > UTC_TIMESTAMP() ORDER BY id DESC LIMIT 1");
    $st->execute([$listingId, $viewerId, $sellerId, $scheme]); $s = $st->fetch(PDO::FETCH_ASSOC);   // АУДИТ 19-10 — исправлено: + seller_user_id (в чате ad_id = 0 — без него пара с другим собеседником бралась чужая)
    if ($s) {
        $pdo->prepare('UPDATE vs_phone_masking_sessions SET expires_at = UTC_TIMESTAMP() + INTERVAL ? SECOND WHERE id = ?')->execute([$ttl, $s['id']]);
        $sid = (int)$s['id']; $vn = (string)$s['virtual_number'];
    } else {
        // номер из пула: этот покупатель на нём ещё не «висит», меньше всего активных пар
        $load = []; foreach (vsTelPool() as $n) $load[$n] = 0;
        foreach ($pdo->query("SELECT virtual_number, COUNT(*) c FROM vs_phone_masking_sessions WHERE status IN ('active','connected') AND expires_at > UTC_TIMESTAMP() GROUP BY virtual_number")->fetchAll(PDO::FETCH_ASSOC) as $r)
            if (isset($load[$r['virtual_number']])) $load[$r['virtual_number']] = (int)$r['c'];
        asort($load); $sid = 0; $vn = '';
        $enc = vsTelEnc('seller|' . $listingId . '|' . $viewerId, $seller);
        foreach (array_keys($load) as $n) {
            try {
                $pdo->prepare("INSERT INTO vs_phone_masking_sessions (advert_id, seller_user_id, seller_phone_enc, seller_mask, virtual_number, buyer_user_id, buyer_phone_hash, scheme, status, active_key, expires_at, created_at)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, UTC_TIMESTAMP() + INTERVAL ? SECOND, UTC_TIMESTAMP())")
                    ->execute([$listingId, $sellerId, $enc, PhoneUtil::mask($seller), $n, $viewerId, $bh, $scheme, $n . '|' . $bh, $ttl]);
                $sid = (int)$pdo->lastInsertId(); $vn = $n; break;
            } catch (PDOException $e) { if ($e->getCode() !== '23000') throw $e; }   // этот номер уже занят этим покупателем — следующий
        }
        if ($sid === 0) {
            vsTelAlert('tel_error', 'Телефония: не хватает подменных номеров', 'Все номера пула заняты этим покупателем или парами. Добавьте номера в пул (кабинет Манго → номера; админка → Подменные номера).', 'pool_full:' . gmdate('YmdH'));
            throw new RuntimeException('POOL_FULL');
        }
    }
    if ($scheme === 'virtual') return ['ok' => true, 'number' => '+' . $vn, 'ttl' => $ttl, 'session' => $sid];

    // схема callback: commands/callback — сначала звоним покупателю (from.number — номер на время вызова), затем продавцу; АОН — подменный номер
    $r = VsMango::call('commands/callback', ['command_id' => 'vs58cb-' . $sid . '-' . bin2hex(random_bytes(4)),
        'from' => ['extension' => (string)vsTelGet('mango.extension'), 'number' => $buyer], 'to_number' => $seller, 'line_number' => $vn]);
    if (!$r['ok']) { $pdo->prepare("UPDATE vs_phone_masking_sessions SET status = 'failed', active_key = NULL, seller_phone_enc = NULL, released_at = UTC_TIMESTAMP() WHERE id = ?")->execute([$sid]); throw new RuntimeException('CALLBACK_FAILED'); }
    $pdo->prepare("UPDATE vs_phone_masking_sessions SET status = 'connected', calls = calls + 1 WHERE id = ?")->execute([$sid]);
    return ['ok' => true, 'callback' => true, 'session' => $sid];
}
}

function vsTelRelease(int $id, string $status = 'released'): bool {
    $st = vsTelDb()->prepare("UPDATE vs_phone_masking_sessions SET status = ?, active_key = NULL, seller_phone_enc = NULL, released_at = UTC_TIMESTAMP() WHERE id = ? AND status IN ('active','connected')");
    $st->execute([$status === 'expired' ? 'expired' : 'released', $id]);
    return $st->rowCount() === 1;
}

/* =====================================================================================
   СОБЫТИЯ МАНГО (из api/mango-callback.php ПОСЛЕ проверки ключа и подписи).
   $kind — 'events' | 'result'; $ev — call | summary | sms | recording | callback | route | ...
   true — событие наше (подменные номера/SMS), обработано; false — пусть его обработает старый код 12.10 (номер подтверждения).
   Идемпотентно: повтор того же события ничего не меняет (vs_mango_events / UNIQUE в журналах).
   ===================================================================================== */
function vsTelEvent(PDO $pdo, string $kind, string $ev, string $json): bool {
    $e = json_decode($json, true, 16); if (!is_array($e)) return false;
    $pool = vsTelPool(); $str = fn($v) => is_scalar($v) ? (string)$v : '';
    $to = is_array($e['to'] ?? null) ? $e['to'] : []; $from = is_array($e['from'] ?? null) ? $e['from'] : [];
    $line = PhoneUtil::to11($str($e['line_number'] ?? ($to['line_number'] ?? ($to['number'] ?? ''))));
    $vnum = vsTelVerifyNumber();
    $ours = in_array($line, $pool, true) || ($line !== '' && $line === $vnum);   // номера пула и номер подтверждения; линия поддержки 653-95-47 — не наша (меню поддержки)

    if ($ev === 'dtmf' && $kind === 'events') {                         // звонок-код: человек набрал цифры в меню «Наберите код»
        $who = PhoneUtil::normalize($str($e['initiator'] ?? '') ?: $str($e['from_number'] ?? ''));
        $dt = preg_replace('/\D/', '', $str($e['dtmf'] ?? ''));
        if ($who === null || $dt === '') return true;
        $dk = $pdo->prepare('INSERT IGNORE INTO vs_mango_events (event_key) VALUES (?)'); $dk->execute([hash('sha256', 'dtmf|' . $str($e['entry_id'] ?? '') . '|' . $str($e['call_id'] ?? '') . '|' . $str($e['seq'] ?? ''))]);
        if ($dk->rowCount() !== 1) return true;                           // повтор события — попытку не считаем второй раз
        $ph = PhoneUtil::hash($who);
        $pdo->beginTransaction();
        try {
            $st = $pdo->prepare("SELECT id, code_hash, sess_hash, attempts FROM vs_phone_verifications WHERE phone_hash = ? AND type = 'voice' AND status = 'sent'
                                 AND expires_at > UTC_TIMESTAMP() ORDER BY id DESC LIMIT 1 FOR UPDATE");
            $st->execute([$ph]); $v = $st->fetch(PDO::FETCH_ASSOC);
            if ($v) {
                if (strlen($dt) === 4 && hash_equals((string)$v['code_hash'], vsTelHmac('code|' . $dt . '|' . $v['sess_hash']))) {
                    $pdo->prepare("UPDATE vs_phone_verifications SET status = 'verified', is_verified = 1 WHERE id = ?")->execute([$v['id']]);
                } else {
                    $att = (int)$v['attempts'] + 1;
                    $pdo->prepare('UPDATE vs_phone_verifications SET attempts = ?, status = ? WHERE id = ?')->execute([$att, $att >= 5 ? 'locked' : 'sent', $v['id']]);
                    vsTelLog($pdo, $ph, '', 'other', 'code_bad', null);
                }
            }
            $pdo->commit();
        } catch (Throwable $ex) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $ex; }
        return true;
    }

    if ($ev === 'sms' && ($kind === 'events' || $kind === 'result')) {
        $cmd = $str($e['command_id'] ?? ''); if (!preg_match('/^vs58[a-z]{2,3}-[0-9a-f]{16}$/', $cmd)) return false;
        $code = (int)($e['reason'] ?? ($e['result'] ?? 0));
        $stt = $code === 1000 ? ($kind === 'events' ? 'delivered' : 'sent') : ($code >= 4300 && $code < 4400 ? 'failed' : 'rejected');
        $pdo->prepare("UPDATE vs_sms_log SET status = ?, result_code = ?, updated_at = UTC_TIMESTAMP() WHERE command_id = ? AND status NOT IN ('delivered')")->execute([$stt, $code, $cmd]);
        if ($stt !== 'sent') $pdo->prepare("UPDATE vs_phone_verifications SET status = ? WHERE command_id = ? AND status IN ('sent','delivered')")->execute([$stt === 'delivered' ? 'delivered' : 'failed', $cmd]);
        return true;
    }
    if ($kind === 'result' && in_array($ev, ['callback', 'route'], true)) {
        $cmd = $str($e['command_id'] ?? ''); if (!preg_match('/^vs58(cb|rt)-(\d+)-/', $cmd, $m)) return false;
        if ((int)($e['result'] ?? 0) !== 1000) {
            $pdo->prepare("UPDATE vs_phone_masking_sessions SET status = 'failed', active_key = NULL, seller_phone_enc = NULL, released_at = UTC_TIMESTAMP() WHERE id = ? AND status IN ('active','connected')")->execute([(int)$m[2]]);
            vsTelAlert('tel_error', 'Телефония: Манго не смог соединить', 'Команда ' . ($m[1] === 'cb' ? 'звонка через сайт' : 'переадресации') . ' вернула код ' . (int)($e['result'] ?? 0) . '. Если повторяется — проверьте схему подменных номеров в кабинете Манго.', 'route_fail:' . gmdate('YmdH'));
        }
        return true;
    }
    if (!$ours) return false;                                            // не подменный номер (например, номер подтверждения) — дальше старый код

    if ($ev === 'call') {
        if (($e['call_state'] ?? '') !== 'Appeared' || $str($from['extension'] ?? '') !== '') return true;   // интересует только входящий извне в начале
        $entry = $str($e['entry_id'] ?? ''); $callId = $str($e['call_id'] ?? '');
        if ($entry === '' || $callId === '') return true;
        $ins = $pdo->prepare('INSERT IGNORE INTO vs_mango_events (event_key) VALUES (?)'); $ins->execute([hash('sha256', 'route|' . $entry)]);
        if ($ins->rowCount() !== 1) return true;                          // этот вызов уже переадресовали
        $caller = PhoneUtil::normalize($str($from['number'] ?? ''));
        $sess = null;
        if ($caller !== null) {
            $st = $pdo->prepare("SELECT id, advert_id, seller_user_id, buyer_user_id, seller_phone_enc FROM vs_phone_masking_sessions
                                 WHERE virtual_number = ? AND buyer_phone_hash = ? AND scheme = 'virtual' AND status IN ('active','connected') AND expires_at > UTC_TIMESTAMP() ORDER BY id DESC LIMIT 1");
            $st->execute([$line, PhoneUtil::hash($caller)]); $sess = $st->fetch(PDO::FETCH_ASSOC) ?: null;
        }
        $eh = hash('sha256', $entry);
        if (!$sess && $line === $vnum) return false;                     // обычный входящий на наш номер: подтверждение (12.10) или поддержка
        if (!$sess) {
            // нет пары: номер устарел или звонит не тот, кому выдан. Голосовое меню номера само скажет «номер устарел, откройте объявление на ВикСейл».
            $pdo->prepare("INSERT IGNORE INTO vs_call_log (entry_hash, scheme, result, started_at) VALUES (?, 'virtual', 'no_session', UTC_TIMESTAMP())")->execute([$eh]);
            return true;
        }
        $seller = vsTelDec('seller|' . $sess['advert_id'] . '|' . $sess['buyer_user_id'], $sess['seller_phone_enc']);
        $ok = false;
        if ($seller !== null) {
            $r = VsMango::call('commands/route', ['command_id' => 'vs58rt-' . $sess['id'] . '-' . bin2hex(random_bytes(4)), 'call_id' => $callId, 'to_number' => $seller]);
            sodium_memzero($seller); $ok = $r['ok'];
        }
        $pdo->prepare('INSERT IGNORE INTO vs_call_log (session_id, advert_id, seller_user_id, buyer_user_id, entry_hash, scheme, result, started_at) VALUES (?, ?, ?, ?, ?, \'virtual\', ?, UTC_TIMESTAMP())')
            ->execute([$sess['id'], $sess['advert_id'], $sess['seller_user_id'], $sess['buyer_user_id'], $eh, $ok ? 'routed' : 'failed']);
        if ($ok) $pdo->prepare("UPDATE vs_phone_masking_sessions SET status = 'connected', calls = calls + 1 WHERE id = ?")->execute([$sess['id']]);
        return true;
    }
    if ($ev === 'summary') {
        $entry = $str($e['entry_id'] ?? ''); if ($entry === '') return true;
        $talk = (int)($e['talk_time'] ?? 0); $end = (int)($e['end_time'] ?? 0);
        $sec = ($talk > 0 && $end >= $talk) ? min(86400, $end - $talk) : 0;
        $res = $sec > 0 ? 'talked' : 'missed'; $eh = hash('sha256', $entry); $mins = (int)ceil($sec / 60);
        // минуты для расходов (ОЦЕНКА, поминутно с округлением вверх): переадресация — 1 исходящее плечо (к продавцу);
        // «звонок через сайт» — 2 плеча (покупателю и продавцу); звонок-код — 1 плечо. Входящие — бесплатно.
        $upd = $pdo->prepare("UPDATE vs_call_log SET result = IF(result IN ('no_session','failed'), result, ?), talk_sec = ?, bill_min = ?, end_code = ?, ended_at = UTC_TIMESTAMP() WHERE entry_hash = ?");
        $upd->execute([$res, $sec, $mins, (int)($e['disconnect_reason'] ?? 0) ?: null, $eh]);
        if ($upd->rowCount() === 0 && (int)($e['call_direction'] ?? 0) === 2) {   // исходящий, начатый сайтом (callback) — записи ещё нет
            $ivr = (string)vsTelGet('mango.code_ivr', ''); $toN = $str($to['extension'] ?? '') ?: $str($to['number'] ?? '');
            $code = $ivr !== '' && ($toN === $ivr || PhoneUtil::to11($toN) === PhoneUtil::to11($ivr));
            $pdo->prepare('INSERT IGNORE INTO vs_call_log (entry_hash, scheme, result, talk_sec, bill_min, end_code, started_at, ended_at) VALUES (?, ?, ?, ?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP())')
                ->execute([$eh, $code ? 'code' : 'callback', $res, $sec, $code ? max($sec > 0 ? 1 : 0, $mins) : 2 * $mins, (int)($e['disconnect_reason'] ?? 0) ?: null]);
        }
        return true;
    }
    if ($ev === 'recording') return true;                                 // запись между пользователями выключена: ссылки не запрашиваем и не храним
    return true;
}

/* =====================================================================================
   БАЛАНС, ПРОВЕРКА, CRON
   ===================================================================================== */
function vsTelBalance(bool $refresh = false): array {
    $c = vsTelGet('balance.cache', null);
    if (!$refresh && is_array($c) && time() - (int)($c['at'] ?? 0) < 1800) return $c;
    if (!vsTelKeysSet()) return ['ok' => false, 'reason' => 'NO_KEYS'];
    $r = VsMango::call('account/balance', []);
    if (!$r['ok'] || !isset($r['data']['balance'])) return ['ok' => false, 'reason' => $r['error'] ?: 'API', 'cached' => $c];
    $b = ['ok' => true, 'balance' => round((float)$r['data']['balance'], 2), 'currency' => preg_replace('/[^A-Z]/', '', (string)($r['data']['currency'] ?? 'RUB')) ?: 'RUB', 'at' => time()];
    vsTelSet('balance.cache', $b, null);
    if ($b['balance'] < (float)vsTelGet('balance.low_rub')) vsTelAlert('tel_balance', 'Телефония: на счёте Манго мало денег', 'Баланс ' . number_format($b['balance'], 2, ',', ' ') . ' ₽. Пополните, иначе SMS-коды и подменные номера перестанут работать.', 'balance_low:' . gmdate('Ymd'));
    return $b;
}
/** «Проверить подключение»: ключи → баланс → список номеров АТС (есть ли там номер подтверждения и номера пула). */
function vsTelTest(int $adminId): array {
    $out = ['ok' => false, 'steps' => []];
    if (!vsTelKeysSet()) { $out['steps'][] = ['t' => 'Ключи API', 'ok' => false, 'x' => 'Не введены или не расшифровываются']; vsTelSet('test.last', ['ok' => false, 'at' => time()], $adminId); return $out; }
    $out['steps'][] = ['t' => 'Ключи API', 'ok' => true, 'x' => 'Введены'];
    $b = VsMango::call('account/balance', []);
    $out['steps'][] = ['t' => 'Подпись и доступ', 'ok' => $b['ok'], 'x' => $b['ok'] ? 'Манго принял запрос (' . $b['ms'] . ' мс)' : ($b['http'] === 0 ? 'Нет связи с Манго' : 'Отказ: код ' . ($b['result'] ?? $b['http']))];
    if ($b['ok'] && isset($b['data']['balance'])) vsTelSet('balance.cache', ['ok' => true, 'balance' => round((float)$b['data']['balance'], 2), 'currency' => 'RUB', 'at' => time()], null);
    $lines = [];
    if ($b['ok']) {
        $l = VsMango::call('incominglines', []);
        foreach ((array)($l['data']['lines'] ?? []) as $x) if (is_array($x)) $lines[PhoneUtil::to11((string)($x['number'] ?? ''))] = (string)($x['schema_name'] ?? '');
        $out['steps'][] = ['t' => 'Номера АТС', 'ok' => $l['ok'], 'x' => $l['ok'] ? 'Найдено номеров: ' . count($lines) : 'Не получили список номеров'];
        $vn = vsTelVerifyNumber();
        if ($vn !== '') $out['steps'][] = ['t' => 'Номер подтверждения', 'ok' => isset($lines[$vn]), 'x' => isset($lines[$vn]) ? 'Есть в АТС' : 'Нет среди номеров АТС — проверьте цифры'];
        else $out['steps'][] = ['t' => 'Номер подтверждения', 'ok' => true, 'warn' => true, 'x' => 'Не задан — входящий звонок и звонок-код выключены, работает запасной способ (SMS или e-mail)'];
        $sup = vsTelSupportNumber();
        if ($sup !== '') $out['steps'][] = ['t' => 'Телефон поддержки', 'ok' => true, 'x' => (isset($lines[$sup]) ? 'Есть в АТС' : 'Не найден в АТС') . ' — только для звонков в поддержку, в подтверждении не участвует'];
        $miss = array_values(array_filter(vsTelPool(), fn($n) => !isset($lines[$n])));
        if (vsTelPool() !== []) $out['steps'][] = ['t' => 'Подменные номера', 'ok' => $miss === [], 'x' => $miss === [] ? 'Все ' . count(vsTelPool()) . ' есть в АТС' : 'Нет в АТС: ' . count($miss)];
    }
    $out['ok'] = !in_array(false, array_column($out['steps'], 'ok'), true);
    vsTelSet('test.last', ['ok' => $out['ok'], 'at' => time()], $adminId);
    vsTelAudit($adminId, 'test', 'Проверка подключения: ' . ($out['ok'] ? 'работает' : 'есть ошибки'));
    return $out;
}
/** cron раз в 5 минут (cron/tel-cron.php, бот «Телефония» в реестре 56). */
function vsTelCron(): array {
    $pdo = vsTelDb(); $n = [];
    $st = $pdo->query("UPDATE vs_phone_masking_sessions SET status = 'expired', active_key = NULL, seller_phone_enc = NULL, released_at = UTC_TIMESTAMP()
                       WHERE status IN ('active','connected') AND expires_at < UTC_TIMESTAMP()"); $n['expired'] = $st->rowCount();
    // объявление снято с публикации — номер отвязывается сразу (ТЗ v7.6 п. 12)
    $st = $pdo->prepare('UPDATE vs_phone_masking_sessions s JOIN ' . VSTEL_T_ADS . " a ON a.id = s.advert_id SET s.status = 'released', s.active_key = NULL, s.seller_phone_enc = NULL, s.released_at = UTC_TIMESTAMP()
                         WHERE s.status IN ('active','connected') AND a.status <> ?"); $st->execute([VSTEL_ADS_LIVE]); $n['ad_off'] = $st->rowCount();
    $n['codes'] = $pdo->exec("UPDATE vs_phone_verifications SET status = 'expired' WHERE status IN ('sent','delivered') AND expires_at < UTC_TIMESTAMP()");
    $pdo->exec("UPDATE vs_sms_log SET status = 'unknown', updated_at = UTC_TIMESTAMP() WHERE status IN ('queued','sent') AND created_at < UTC_TIMESTAMP() - INTERVAL 30 MINUTE");
    if ((int)gmdate('i') < 5) {                                        // раз в час — сроки хранения (по 5000 строк)
        $pdo->exec('DELETE FROM vs_phone_verifications WHERE created_at < UTC_TIMESTAMP() - INTERVAL 90 DAY LIMIT 5000');
        $pdo->exec('DELETE FROM vs_sms_log WHERE created_at < UTC_TIMESTAMP() - INTERVAL 90 DAY LIMIT 5000');
        $pdo->exec('DELETE FROM vs_tel_api_log WHERE created_at < UTC_TIMESTAMP() - INTERVAL 90 DAY LIMIT 5000');
        $pdo->exec('DELETE FROM vs_call_log WHERE started_at < UTC_TIMESTAMP() - INTERVAL 6 MONTH LIMIT 5000');
        $pdo->exec("DELETE FROM vs_phone_masking_sessions WHERE status NOT IN ('active','connected') AND created_at < UTC_TIMESTAMP() - INTERVAL 6 MONTH LIMIT 5000");
        $pdo->exec('DELETE FROM vs_tel_audit WHERE created_at < UTC_TIMESTAMP() - INTERVAL 1 YEAR LIMIT 5000');
    }
    if ((int)gmdate('i') % 30 < 5 && vsTelKeysSet()) { $b = vsTelBalance(true); $n['balance'] = $b['ok'] ? $b['balance'] : 'ошибка'; }
    // потолки расходов: 80 % — колокольчик, 100 % — платные способы выключаются сами (vsTelMethodOk / vsTelMaskingLive) + тревога
    $n['budget_sms'] = vsTelBudgetOk('sms', true) ? 'ok' : 'стоп'; $n['budget_calls'] = vsTelBudgetOk('calls', true) ? 'ok' : 'стоп';
    // доля недоставленных SMS за час > 30 % при 10+ отправках — колокольчик
    $q = $pdo->query("SELECT COUNT(*) a, SUM(status IN ('failed','rejected','unknown')) b FROM vs_sms_log WHERE created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR")->fetch(PDO::FETCH_ASSOC);
    if ((int)$q['a'] >= 10 && (int)$q['b'] / (int)$q['a'] > 0.3) vsTelAlert('tel_error', 'Телефония: SMS плохо доставляются', 'За час не доставлено ' . (int)$q['b'] . ' из ' . (int)$q['a'] . '. Проверьте имя отправителя и баланс; можно временно включить основной способ «звонок».', 'sms_deliv:' . gmdate('YmdH'));
    return $n;
}

}
