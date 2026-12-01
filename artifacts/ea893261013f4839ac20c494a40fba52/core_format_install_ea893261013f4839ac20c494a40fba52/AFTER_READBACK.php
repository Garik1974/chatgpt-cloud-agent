<?php
/**
 * ВикСейл — пакет 64 «Значок „Собственник“ и проверка компании». ЯДРО v1.0 (17.10.2026). PHP 8.0+, ext-sodium, ext-curl, ext-gd.
 *  - выключатели и числа раздела (каждый — с описанием «для чего / что при вкл / что при выкл / кого касается»): VS64_FLAGS, VS64_NUMS;
 *  - шифрование распознанных персональных данных (XChaCha20-Poly1305, ключ VS_OWNER_KEY из окружения — не в БД и не в коде);
 *  - HMAC-отпечатки ФИО / кадастрового номера / VIN (поиск дублей без хранения самих данных);
 *  - маски для показа людям; значки на объявлениях (vs64Badges / vs64BadgeHtml) — страницы 48/51 и выдача читают только их.
 * Подключение: require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/owner/VsOwnerCore.php';  (после bootstrap и ядра ЛК _lk_common.php)
 * Все места, где имена таблиц/полей сайта могут отличаться, помечены «АДАПТЕР».
 */
declare(strict_types=1);
if (!function_exists('vs64On')) {

define('VS64_CONSENT_VER', '2026-10-17.2');   // .2 — хранилище 3 года, передача по запросу органов (утверждено Игорем 17.10)
/** Папка документов ВНЕ сайта (права 0700). Задаёт Виктор: переменная окружения VS_OWNER_DIR, например /home/<логин>/private/owner64 */
function vs64Dir(): string {
    $d = rtrim((string)getenv('VS_OWNER_DIR'), '/');
    if ($d === '' || str_contains($d, '..') || str_contains($d, "\0")) throw new RuntimeException('VS_OWNER_DIR не задан');
    if (!is_dir($d) && !@mkdir($d, 0700, true)) throw new RuntimeException('VS_OWNER_DIR недоступен');
    $root = realpath((string)($_SERVER['DOCUMENT_ROOT'] ?? '')); $real = realpath($d) ?: $d;
    if ($root && str_starts_with($real . '/', rtrim($root, '/') . '/')) throw new RuntimeException('VS_OWNER_DIR внутри папки сайта — нельзя');   // документы не должны открываться по ссылке
    return $real;
}

/** Выключатели: [название, для чего, что при ВКЛ, что при ВЫКЛ, кого касается, по умолчанию]. Тексты идут в админку как есть. */
define('VS64_FLAGS', [
    'realty' => ['Значок «Собственник» — недвижимость', 'Продавец загружает выписку ЕГРН, бот читает её и сверяет с профилем и объявлением.',
        'В форме подачи и в «Моих объявлениях» есть кнопка «Получить значок»; проверенные объявления показывают значок.', 'Кнопки нет, новые заявки не принимаются; уже выданные значки остаются до срока.', 'Частные продавцы и компании в разделе «Недвижимость»', 1],
    'auto' => ['Значок «Собственник» — автомобили', 'Продавец загружает ОДИН документ — СТС (две стороны). Бот читает марку, модель, год, VIN и ФИО собственника и сверяет с профилем и объявлением.',
        'Кнопка «Получить значок» в подаче и в «Моих объявлениях»; у проверенных — значок и отметка «VIN проверен».', 'Новые заявки не принимаются; выданные значки остаются до срока.', 'Продавцы в разделе «Транспорт»', 1],
    'auto_pts' => ['Запасной путь для авто: ПТС или ЭПТС', 'Если у продавца нет СТС (машина снята с учёта, новая от дилера), он может загрузить ПТС (разворот с собственником) или выписку ЭПТС.',
        'В окне проверки авто появляется выбор «ПТС / ЭПТС» под СТС.', 'Только СТС (решение Игоря 17.10: достаточно одного СТС).', 'Продавцы транспорта', 0],
    'company_pay' => ['Проверка компании переводом 1 ₽', 'Компания переводит 1 ₽ со своего расчётного счёта с кодом в назначении; бот находит платёж в выписке банка и сверяет ИНН.',
        'В бизнес-кабинете есть способ «Подтвердить переводом 1 ₽» (только когда в «Финансах» заполнены реквизиты); совпадение ИНН — шаг к значку «Проверенная компания».', 'Способа нет; остаётся проверка документами (пакет 52).', 'Компании и ИП с бизнес-профилем', 1],
    'ocr' => ['Распознавание документов (нейросеть)', 'Читает текст с фото и PDF через российский сервис по ключу (основной и запасной — во вкладке «Распознавание»). Перед отправкой — только нужная область, без EXIF и геометок.',
        'Бот за минуту заполняет поля и сверяет их сам.', 'Все заявки идут модератору: он читает документ глазами и вписывает поля.', 'Модераторы (нагрузка) и продавцы (скорость)', 0],
    'auto_approve' => ['Бот сам выдаёт значок, если всё совпало', 'Если ФИО, адрес/площадь или марка/год/VIN совпали полностью и подделки не видно — значок без модератора.',
        'Решение за 1–2 минуты, модератор видит только спорное.', 'Каждое решение подтверждает модератор (рекомендуем первые 2 недели).', 'Модераторы и продавцы', 0],
    'egrn_xml' => ['Принимать электронную выписку (XML)', 'Электронная выписка из Росреестра — файл XML: поля читаются точно, без распознавания.',
        'Продавец может загрузить XML вместо фото/PDF.', 'Только PDF и фото.', 'Продавцы недвижимости', 1],
    'egrn_sig' => ['Проверка электронной подписи выписки (опция)', 'Сверяет файл подписи (.sig) с выпиской XML по ГОСТ. На хостинге «только PHP» нет ГОСТ-криптографии — нужен VPS или сервис проверки.',
        'Выписка с верной подписью получает пометку «подпись верна» и идёт без модератора.', 'Подпись не проверяется; XML сверяется как обычный документ.', 'Продавцы недвижимости', 0],
    'registry' => ['База автомобилей ВикСейл', 'Из проверенных СТС/ПТС сохраняет данные МАШИНЫ: марка, модель, год, цвет, мощность, объём. Без ФИО, без госномера, VIN — только первые 11 знаков и отпечаток.',
        'База пополняется — аналитика цен по моделям, подсказки в подаче.', 'Данные машины после проверки не сохраняются.', 'Только внутренняя аналитика', 1],
    'autofill' => ['Подсказки из базы автомобилей в подаче', 'Когда продавец вводит VIN, форма предлагает марку, модель, год, мощность из нашей базы (если машина уже проверялась).',
        'Меньше ошибок в объявлениях.', 'Продавец заполняет всё сам.', 'Продавцы транспорта', 0],
    'plate_hint' => ['Подсказка закрыть госномер и VIN на фото', 'Если на фото объявления виден госномер или табличка VIN — подсказка «номера скроем автоматически» (затирка — пакет 65, без кнопки).',
        'Подсказка в форме подачи.', 'Подсказки нет.', 'Продавцы транспорта', 1],
    'dup_guard' => ['Страж «один объект — разные люди»', 'Если одну квартиру или машину подтверждают разные аккаунты — заявка идёт модератору и приходит тревога.',
        'Защита от мошенников, которые берут чужую выписку.', 'Дубли не отслеживаются (не рекомендуем).', 'Модераторы, Владелец', 1],
    'paid_fast_biz' => ['Платная «срочная проверка» для бизнеса', 'Компания может оплатить проверку вне очереди (за 2 рабочих часа). Значок тот же и бесплатный — платна только скорость.',
        'Кнопка «Срочно» у компаний, оплата через кассу; не успели — деньги вернутся сами.', 'Все проверки в общей очереди бесплатно.', 'Только компании и ИП', 0],
    'paid_citizens' => ['Платная проверка для граждан', 'Решение юриста 17.10: для граждан проверка бесплатна. Включать только после новой редакции оферты и решения Владельца.',
        'Гражданам предлагается платная срочная проверка (бесплатная остаётся!).', 'Для граждан всё бесплатно.', 'Частные лица', 0],
]);
/** Числа: [название, мин, макс, пояснение] */
define('VS64_NUMS', [
    'egrn_max_days' => ['Выписка ЕГРН не старше, дней', 7, 60, 'Свежесть выписки на день загрузки. Рекомендация юриста — 30.'],
    'review_keep_hours' => ['Документ в очереди хранится не дольше, часов', 24, 168, 'Не проверили за это время — заявка закрывается, файл удаляется, продавцу — «загрузите снова».'],
    'archive_case_days' => ['Дело проверки в хранилище, дней', 365, 1825, 'Сколько хранится дело (решение, сверка, данные документа — шифром). Юрист: 1095 = 3 года (исковая давность, ст. 196 ГК).'],
    'archive_image_days' => ['Копия документа в хранилище, дней (0 — не хранить)', 0, 1095, 'Копия изображения в зашифрованном хранилище — для ответов на запросы органов и споров. 0 — дело хранится без изображения.'],
    'vault_opens_hour' => ['Хранилище: открытий дел в час на сотрудника', 5, 100, 'Защита от массовой выгрузки: превысили — доступ закрывается на сутки, Владельцу тревога.'],
    'vault_pdf_day' => ['Хранилище: скачиваний PDF в сутки на сотрудника', 1, 50, 'Защита от массовой выгрузки.'],
    'vault_fwd_day' => ['Хранилище: пересылок в госорганы в сутки', 1, 20, 'Каждая пересылка — с кодом из письма и записью в журнал Владельца.'],
    'realty_valid_days' => ['Значок недвижимости действует, дней', 30, 365, 'Потом — новая выписка (собственник мог смениться).'],
    'auto_valid_days' => ['Значок авто действует, дней', 30, 730, 'Потом — повторная проверка.'],
    'code_days' => ['Код перевода 1 ₽ действует, дней', 3, 30, 'Не нашли платёж за это время — код сгорает, можно взять новый.'],
    'uploads_per_day' => ['Загрузок документа в сутки на человека', 2, 20, 'Защита от перебора чужих документов.'],
    'fast_sla_hours' => ['Срочная проверка — за часов (рабочих)', 1, 24, 'Не успели — автоматический возврат через кассу.'],
    'queue_alarm' => ['Тревога, если в очереди больше', 5, 500, 'Бот-диспетчер позовёт людей.'],
    'ocr_daily_limit' => ['Распознаваний в сутки, не больше', 10, 5000, 'Предохранитель расходов на сервис распознавания.'],
]);
/** Причины решения — текст для продавца (без ПДн). */
define('VS64_REASONS', [
    'ok' => 'Документ проверен — значок выдан.',
    'fio_mismatch' => 'ФИО в документе не совпадает с ФИО в профиле. Проверьте фамилию и имя в «Профиле» или загрузите документ собственника.',
    'old_extract' => 'Выписке больше 30 дней. Закажите свежую выписку ЕГРН и загрузите снова.',
    'not_owner_right' => 'В выписке нет права собственности (например, только аренда или обременение).',
    'ad_mismatch' => 'Данные документа не совпадают с объявлением (адрес, площадь, марка, год или VIN). Исправьте объявление или загрузите нужный документ.',
    'unreadable' => 'Документ не читается: размыто, обрезано или блики. Сфотографируйте при хорошем свете целиком нужную часть.',
    'wrong_doc' => 'Это не тот документ. Нужна выписка ЕГРН (для недвижимости) или СТС/ПТС/ЭПТС (для авто).',
    'suspect' => 'Документ вызывает сомнения. Напишите в поддержку — разберёмся.',
    'dup_object' => 'Этот объект уже подтверждён другим аккаунтом. Если это ошибка — нажмите «Оспорить».',
    'timeout' => 'Не успели проверить вовремя — файл удалён по правилам хранения. Загрузите документ снова.',
    'ad_changed' => 'Вы изменили адрес, площадь, VIN или марку в объявлении — значок снят до новой проверки.',
    'expired' => 'Срок значка истёк — загрузите свежий документ.',
    'withdrawn' => 'Вы отозвали заявку или согласие — данные удалены.',
]);
define('VS64_BOTS', [
    'owner_ocr' => ['Значок «Собственник»: распознавание и сверка', 'Каждую минуту берёт новые заявки: читает документ, сверяет ФИО и данные объявления, ставит решение или отдаёт модератору.'],
    'owner_purge' => ['Значок «Собственник»: перенос в хранилище и удаление по срокам', 'Каждый час переносит решённые заявки в зашифрованное хранилище дел, закрывает просроченную очередь, удаляет копии и дела по срокам хранения. Без него нарушается закон о персональных данных.'],
    'owner_bank_fetch' => ['Проверка компаний: приём выписки банка', 'Каждые 15 минут в 8–21 МСК забирает входящие платежи по API банков (пакет 60, «Куда идут деньги»). Сохраняет ТОЛЬКО платежи с кодом VS-…, и из них — только ИНН/ОГРН плательщика, дату и «сумма = 1 ₽».'],
    'owner_bank_match' => ['Проверка компаний: сверка перевода 1 ₽', 'Каждые 5 минут сверяет принятые платежи с выданными кодами: код + ИНН (+ ОГРН, если банк его дал) + сумма. Совпало — «реквизиты подтверждены».'],
    'owner_vault_backup' => ['Хранилище дел: резервная копия', 'Ночью делает ЗАШИФРОВАННУЮ копию хранилища (файлы и дела) отдельным ключом в отдельную папку; хранит 7 последних.'],
    'owner_watch' => ['Значок «Собственник»: сторож значков', 'Ночью снимает значки, если в объявлении поменяли адрес/площадь/VIN, объявление закрыто или истёк срок; ищет дубли.'],
    'owner_report' => ['Значок «Собственник»: сводка главному боту', 'Утром — сколько заявок, сколько выдано, сколько ждёт, сколько удалено файлов. Без ПДн.'],
]);

class VsOwnerFail extends RuntimeException
{
    public string $reason;
    public function __construct(string $reason, string $msg = '') { $this->reason = $reason; parent::__construct($msg !== '' ? $msg : $reason); }
}

/* ---------------- база и настройки ---------------- */
function vs64Db(): PDO { return db(); }                                                                      // АДАПТЕР: PDO сайта
function vs64Q(string $sql, array $p = []): PDOStatement { $st = vs64Db()->prepare($sql); $st->execute($p); return $st; }
function vs64On(): bool {                                                                                    // общий выключатель пакета (config)
    if (!function_exists('feature')) return true;
    $v = feature('owner64.enabled'); return $v === null ? true : filter_var($v, FILTER_VALIDATE_BOOLEAN);    // АДАПТЕР: feature() ТЗ v7
}
function vs64Get(string $k, ?string $def = null): ?string { $v = vs64Q('SELECT v FROM vs_owner64_settings WHERE k = ?', [$k])->fetchColumn(); return $v === false ? $def : (string)$v; }
function vs64Set(string $k, string $v, int $by = 0): void {
    vs64Q('INSERT INTO vs_owner64_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)', [$k, $v, $by]);
}
function vs64Flag(string $name): bool {
    if (!isset(VS64_FLAGS[$name])) return false;
    $v = vs64Get('flag.' . $name); return $v === null ? (bool)VS64_FLAGS[$name][5] : $v === '1';
}
function vs64Num(string $name): int {
    if (!isset(VS64_NUMS[$name])) return 0;
    [, $min, $max] = VS64_NUMS[$name];
    $v = (int)(vs64Get('num.' . $name) ?? $min); return max($min, min($max, $v));
}
function vs64Msk(?string $utc, string $fmt = 'd.m.Y H:i'): string {
    if (!$utc) return '—';
    try { return (new DateTimeImmutable($utc, new DateTimeZone('UTC')))->setTimezone(new DateTimeZone('Europe/Moscow'))->format($fmt); } catch (Throwable $e) { return '—'; }
}

/* ---------------- ключ, шифр, отпечатки ---------------- */
/** Decode an existing owner key without changing its source or represented bytes.
 * Keep every previously accepted Base64 value first. The only additional form
 * is exactly 64 ASCII hex characters; no trim, wrappers or derived key material.
 * Vault and backup keys keep their separate resolver contracts.
 */
function vs64OwnerKeyBytes(string $raw): string|false {
    $b = base64_decode($raw, true);
    if ($b !== false && strlen($b) === 32) return $b;
    if (preg_match('/\A[0-9A-Fa-f]{64}\z/', $raw) !== 1) return false;
    $b = hex2bin($raw);
    return $b !== false && strlen($b) === 32 ? $b : false;
}
function vs64Key(): string {
    static $k = null; if ($k !== null) return $k;
    $raw = (string)getenv('VS_OWNER_KEY');
    if ($raw === '' && ($f = (string)getenv('VS_OWNER_KEY_FILE')) !== '' && is_file($f)) $raw = trim((string)file_get_contents($f));
    $b = vs64OwnerKeyBytes($raw);
    if ($b === false) throw new VsOwnerFail('CONFIG', 'Не задан ключ VS_OWNER_KEY (32 байта, base64 или 64 hex-символа)');
    return $k = $b;
}
/** Ключ ХРАНИЛИЩА дел и файлов (отдельный от VS_OWNER_KEY): VS_OWNER_VAULT_KEY или файл VS_OWNER_VAULT_KEY_FILE — вне базы и вне сайта. */
function vs64VaultKey(): string {
    static $k = null; if ($k !== null) return $k;
    $raw = (string)getenv('VS_OWNER_VAULT_KEY');
    if ($raw === '' && ($f = (string)getenv('VS_OWNER_VAULT_KEY_FILE')) !== '' && is_file($f)) $raw = trim((string)file_get_contents($f));
    $b = base64_decode($raw, true);
    if ($b === false || strlen($b) !== 32) throw new VsOwnerFail('CONFIG', 'Не задан ключ хранилища VS_OWNER_VAULT_KEY (32 байта, base64)');
    return $k = $b;
}
function vs64VEnc(array $data): string { $n = random_bytes(SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES); return "" . $n . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt(json_encode($data, JSON_UNESCAPED_UNICODE), 'owner64vault', $n, vs64VaultKey()); }
function vs64VDec(?string $blob): array {
    if ($blob === null || strlen($blob) < 30 || $blob[0] !== "") return [];
    $nl = SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES;
    $p = sodium_crypto_aead_xchacha20poly1305_ietf_decrypt(substr($blob, 1 + $nl), 'owner64vault', substr($blob, 1, $nl), vs64VaultKey());
    return $p === false ? [] : (json_decode($p, true) ?: []);
}
/** Шифр JSON-массива. В начале — версия ключа (1 байт) для будущей смены ключа. */
function vs64Enc(array $data): string {
    $n = random_bytes(SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES);
    return "\x01" . $n . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt(json_encode($data, JSON_UNESCAPED_UNICODE), 'owner64', $n, vs64Key());
}
function vs64Dec(?string $blob): array {
    if ($blob === null || strlen($blob) < 30 || $blob[0] !== "\x01") return [];
    $nl = SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES;
    $p = sodium_crypto_aead_xchacha20poly1305_ietf_decrypt(substr($blob, 1 + $nl), 'owner64', substr($blob, 1, $nl), vs64Key());
    return $p === false ? [] : (json_decode($p, true) ?: []);
}
/** Отпечаток: разные «виды» (fio / cad / vin) с разной солью — один отпечаток не подставить вместо другого. */
function vs64Hmac(string $kind, string $value): string { return hash_hmac('sha256', $kind . '|' . $value, vs64Key()); }

/* ---------------- нормализация и маски ---------------- */
function vs64Up(string $s): string { return mb_strtoupper(str_replace(['ё', 'Ё'], ['е', 'Е'], trim(preg_replace('/\s+/u', ' ', $s) ?? '')), 'UTF-8'); }
/** ФИО → ['ИВАНОВ','ИВАН','ИВАНОВИЧ'] (только буквы и дефис). */
function vs64FioParts(string $fio): array {
    $fio = vs64Up(preg_replace('/[^\p{L}\- ]/u', ' ', $fio) ?? '');
    return array_values(array_filter(explode(' ', $fio), fn($x) => mb_strlen($x) > 0));
}
function vs64FioMask(string $fio): string {
    $p = vs64FioParts($fio); if (!$p) return '';
    $cap = fn($w) => mb_substr($w, 0, 1) . mb_strtolower(mb_substr($w, 1));
    $out = $cap($p[0]); foreach (array_slice($p, 1, 2) as $w) $out .= ' ' . mb_substr($w, 0, 1) . '.';
    return $out;
}
function vs64CadNorm(string $s): string { return preg_replace('/\s+/', '', $s) ?? ''; }
function vs64CadOk(string $c): bool { return (bool)preg_match('/^\d{2}:\d{2}:\d{6,7}:\d{1,6}$/', $c); }
function vs64CadMask(string $c): string { $p = explode(':', $c); return count($p) === 4 ? $p[0] . ':' . $p[1] . ':****:**' . substr($p[3], -2) : ''; }
function vs64VinNorm(string $v): string {
    $v = strtoupper(preg_replace('/[\s\-]/', '', $v) ?? '');
    $v = strtr($v, ['А' => 'A', 'В' => 'B', 'С' => 'C', 'Е' => 'E', 'Н' => 'H', 'К' => 'K', 'М' => 'M', 'О' => '0', 'Р' => 'P', 'Т' => 'T', 'Х' => 'X', 'У' => 'Y']);   // кириллица-двойник → латиница
    return $v;
}
function vs64VinOk(string $v): bool { return (bool)preg_match('/^[A-HJ-NPR-Z0-9]{17}$/', $v); }
function vs64VinMask(string $v): string { return strlen($v) === 17 ? substr($v, 0, 4) . str_repeat('*', 11) . substr($v, -2) : ''; }   // как в пакете 48
function vs64PlateNorm(string $p): string { return mb_strtoupper(preg_replace('/\s+/u', '', strtr($p, ['A' => 'А', 'B' => 'В', 'E' => 'Е', 'K' => 'К', 'M' => 'М', 'H' => 'Н', 'O' => 'О', 'P' => 'Р', 'C' => 'С', 'T' => 'Т', 'Y' => 'У', 'X' => 'Х'])) ?? '', 'UTF-8'); }
function vs64PlateOk(string $p): bool { return (bool)preg_match('/^[АВЕКМНОРСТУХ]\d{3}[АВЕКМНОРСТУХ]{2}\d{2,3}$/u', $p); }
function vs64PlateRegion(string $p): ?int { return preg_match('/(\d{2,3})$/', $p, $m) ? (int)$m[1] : null; }

/* ---------------- журнал и тревоги ---------------- */
function vs64Audit(array $A, string $act, string $what): void {
    vs64Q('INSERT INTO vs_owner64_audit (admin_id, role, action, what, created_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())', [(int)($A['id'] ?? 0), (string)($A['role'] ?? ''), $act, mb_substr($what, 0, 400)]);
    if (function_exists('vsdOA') && !empty($A['id'])) { try { vsdOA($A, 'owner64', $act, mb_substr($what, 0, 200)); } catch (Throwable $e) { error_log('owner64 oa: ' . get_class($e)); } }
}
function vs64Alert(string $code, array $data = []): void {
    if (!function_exists('vsAlertRaise')) require_once __DIR__ . '/alerts-stub.php';
    try { vsAlertRaise('owner.' . $code, $data); } catch (Throwable $e) { error_log('owner64 alert: ' . get_class($e)); }
}

/* ---------------- данные сайта (АДАПТЕРЫ) ---------------- */
/** Человек: подтверждён ли телефон/почта (пакет 15), ФИО в профиле (видит только он и модератор), бизнес. */
function vs64UserFacts(int $uid): array {
    require_once __DIR__ . '/VsOwnerProfile.php';
    return vs64ProfileFacts($uid);
}
/** Объявление: владелец, раздел, сведения для сверки. Полные адрес/кадастр/VIN — только сюда и модератору. */
/** Internal owner checks only: exact address, cadastral number and VIN are not public listing data. */
function vs64AdFacts(int $adId): ?array {
    $unavailable = static function (): never {
        throw new VsOwnerFail('AD_FACTS_UNAVAILABLE', 'Данные объявления для проверки временно недоступны');
    };
    if ($adId < 1) return null;
    try {
        if (!function_exists('vsfSchema')) require_once __DIR__ . '/../listings/VsListingForm.php';
        // One statement keeps the committed ad and its submitted snapshot consistent during a concurrent edit.
        // This is the same owner/listing/state/order contract as vsfEditContext; pending editing drafts are excluded.
        $sql = "SELECT a.id,a.user_id,a.category_id,a.status,a.updated_at,a.loc_city,a.loc_address,
                       d.id AS facts_id,SUBSTRING(d.data,1,60001) AS facts_data
                FROM ads a LEFT JOIN vs_addad_drafts d ON d.id = (
                    SELECT s.id FROM vs_addad_drafts s
                    WHERE s.user_id = a.user_id AND s.listing_id = a.id AND s.kind = 'draft'
                      AND (CASE WHEN JSON_VALID(s.data)
                           THEN COALESCE(JSON_UNQUOTE(JSON_EXTRACT(s.data,'$._vs_form.state')),'') ELSE '' END) <> 'editing'
                    ORDER BY s.id DESC LIMIT 1
                ) WHERE a.id = ?";
        $a = vsfQuery(vs64Db(), $sql, [$adId])->fetch(PDO::FETCH_ASSOC);
        if (!$a) return null;
        $categoryId = vsfId($a['category_id']);
        $schema = vsfSchema($categoryId);
        $kind = ['realty_flat'=>'realty', 'auto_cars'=>'auto'][$schema['category']['kind'] ?? ''] ?? null;
        if ($kind === null || !$a['facts_id'] || !is_string($a['facts_data'])) $unavailable();
        $data = vsfDraftData($a['facts_data']);
        if (vsfId($data['category_id'] ?? null) !== $categoryId || !is_array($data['f'] ?? null)) $unavailable();
        // Linked legacy snapshots without an envelope are supported by the native edit reader too.
        if (array_key_exists('_vs_form', $data)) {
            $meta = $data['_vs_form'];
            if (!is_array($meta) || ($meta['v'] ?? null) !== 1 || ($meta['state'] ?? null) !== 'submitted') $unavailable();
        }
        $text = static function (array $values, string $key, bool $required = false) use ($unavailable): string {
            $v = $values[$key] ?? null;
            if ($v === null) { if ($required) $unavailable(); return ''; }
            if (!is_string($v) || strlen($v) > 1000 || preg_match('/[\x00-\x1F\x7F]/', $v)) $unavailable();
            $v = trim($v);
            if ($required && $v === '') $unavailable();
            return $v;
        };
        $number = static function (array $values, string $key, bool $required = false) use ($unavailable): ?float {
            $v = $values[$key] ?? null;
            if ($v === null || $v === '') {
                if ($required) $unavailable();
                return null;
            }
            if (is_string($v) && strlen($v) <= 80) $v = str_replace([',',' ',"\u{00A0}","\u{2009}"], ['.','','',''], trim($v));
            if ((!is_int($v) && !is_float($v) && !is_string($v)) || !is_numeric($v) || !is_finite((float)$v))
                $unavailable();
            return (float)$v;
        };
        $f = $data['f'];
        $out = [
            'id'=>(int)$a['id'], 'user_id'=>(int)$a['user_id'],
            // Native moderation publishes as "published"; the owner subsystem's existing live status is "active".
            'status'=>$a['status'] === 'published' ? 'active' : (string)$a['status'],
            'kind'=>$kind, 'updated_at'=>$a['updated_at'],
            '_facts_basis'=>'native-v1',
            'address'=>'', 'area'=>null, 'cad'=>'', 'make'=>'', 'model'=>'', 'year'=>null, 'vin'=>'', 'color'=>'', 'power_hp'=>null,
        ];
        if ($kind === 'realty') {
            $out['address'] = $text($a, 'loc_city', true) . ', ' . $text($a, 'loc_address', true);
            $out['area'] = $number($f, 'area_total', true);
            if ($out['area'] <= 0 || $out['area'] > 1000000000) $unavailable();
            $out['cad'] = vs64CadNorm($text($f, 'cadastral'));
            if ($out['cad'] !== '' && preg_match('/^\d{2}:\d{2}:\d{6,7}:\d{1,7}$/D', $out['cad']) !== 1) $unavailable();
        } else {
            $out['make'] = $text($f, 'brand', true);
            $out['model'] = $text($f, 'model', true);
            $year = $number($f, 'year', true);
            if ($year < 1950 || $year > (int)gmdate('Y') + 1 || floor($year) !== $year) $unavailable();
            $out['year'] = (int)$year;
            $out['vin'] = vs64VinNorm($text($f, 'vin', true));
            if (!vs64VinOk($out['vin'])) $unavailable();
            $out['color'] = $text($f, 'color');
            $power = $number($f, 'power');
            if ($power !== null && ($power < 0 || $power > 1000000000 || floor($power) !== $power)) $unavailable();
            $out['power_hp'] = $power === null ? null : (int)$power;
        }
        return $out;
    } catch (Throwable $e) {
        // A missing/unreadable snapshot is not a deleted ad or an empty changed fingerprint.
        // The existing Watch runner records a failed run and leaves this badge unchanged.
        $unavailable();
    }
}
/** Отпечаток важных полей объявления: поменяли адрес/площадь/кадастр/VIN/марку/год — значок снимается (бот owner_watch). */
/** Version the native listing source without shortening the SHA-256 digest. Stored inside fields_pub JSON. */
function vs64AdPrint(array $ad): string {
    if (($ad['_facts_basis'] ?? null) !== 'native-v1' || !in_array($ad['kind'] ?? '', ['realty', 'auto'], true))
        throw new VsOwnerFail('AD_FACTS_UNAVAILABLE', 'Данные объявления для проверки временно недоступны');
    $value = $ad['kind'] === 'realty'
        ? vs64Up($ad['address']) . '|' . $ad['area'] . '|' . $ad['cad']
        : $ad['vin'] . '|' . vs64Up($ad['make'] . ' ' . $ad['model']) . '|' . $ad['year'];
    return 'n1:' . hash('sha256', $value);
}

/* ---------------- значки для страниц ---------------- */
/** Значки для списка объявлений: [ad_id => ['kind' => realty|auto, 'since' => 'дд.мм.гггг']]. Один запрос на страницу выдачи. */
function vs64Badges(array $adIds): array {
    $ids = array_values(array_unique(array_filter(array_map('intval', $adIds), fn($x) => $x > 0)));
    if (!$ids || !vs64On()) return [];
    $ids = array_slice($ids, 0, 200);
    $st = vs64Q('SELECT ad_id, kind, granted_at FROM vs_owner64_badges WHERE active = 1 AND (valid_until IS NULL OR valid_until > UTC_TIMESTAMP()) AND ad_id IN (' . implode(',', array_fill(0, count($ids), '?')) . ')', $ids);
    $out = [];
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) if (vs64Flag($r['kind'])) $out[(int)$r['ad_id']] = ['kind' => $r['kind'], 'since' => vs64Msk($r['granted_at'], 'd.m.Y')];
    return $out;
}
/** Готовая разметка значка (экранирована). $full — на странице объявления (с «?»), иначе — короткая метка для карточки выдачи. */
function vs64BadgeHtml(int $adId, bool $full = true): string {
    $b = vs64Badges([$adId])[$adId] ?? null; if (!$b) return '';
    $tip = $b['kind'] === 'realty' ? 'ВикСейл проверил выписку ЕГРН: продавец указан в ней собственником. Проверено ' . $b['since'] . '. Перед сделкой закажите свежую выписку — права могли измениться.'
        : 'ВикСейл проверил свидетельство о регистрации (СТС/ПТС): продавец указан собственником, марка, год и VIN совпадают с объявлением. Проверено ' . $b['since'] . '.';
    $h = fn($s) => htmlspecialchars($s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    $ic = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5 4.5 5.5v6c0 4.6 3.1 8.6 7.5 10 4.4-1.4 7.5-5.4 7.5-10v-6z"/><path d="m8.5 12 2.4 2.4 4.6-4.8"/></svg>';
    if (!$full) return '<span class="vs-owner-b vs-owner-b--sm" title="' . $h($tip) . '">' . $ic . 'Собственник</span>';
    return '<span class="vs-owner-b">' . $ic . '<b>Собственник</b><small>документ проверен ' . $h($b['since']) . '</small><button type="button" class="vsl-q" data-hint="owner_badge_pub" aria-label="Что значит значок «Собственник»" aria-expanded="false">?</button></span>';
}
/** Выдать / снять значок объявления. */
function vs64BadgeSet(int $adId, string $kind, int $checkId, ?string $validUntil): void {
    vs64Q('INSERT INTO vs_owner64_badges (ad_id, kind, check_id, granted_at, valid_until, active, off_reason) VALUES (?, ?, ?, UTC_TIMESTAMP(), ?, 1, \'\')
           ON DUPLICATE KEY UPDATE kind = VALUES(kind), check_id = VALUES(check_id), granted_at = VALUES(granted_at), valid_until = VALUES(valid_until), active = 1, off_reason = \'\'', [$adId, $kind, $checkId, $validUntil]);
    vs64AdHook($adId, $kind, true);
}
function vs64BadgeOff(int $adId, string $why): void {
    vs64Q('UPDATE vs_owner64_badges SET active = 0, off_reason = ? WHERE ad_id = ? AND active = 1', [$why, $adId]);
    $k = (string)vs64Q('SELECT kind FROM vs_owner64_badges WHERE ad_id = ?', [$adId])->fetchColumn();
    if ($k !== '') vs64AdHook($adId, $k, false);
}
/** Сообщить объявлению/поиску (48: vin_checked и фильтр; 51: фильтр «Собственник — документ проверен»). АДАПТЕР: поля индекса поиска. */
function vs64AdHook(int $adId, string $kind, bool $on): void {
    try {
        if ($kind === 'auto') vs64Q('UPDATE vs_search_auto SET vin_checked = ?, owner_checked = ? WHERE ad_id = ?', [$on ? 1 : 0, $on ? 1 : 0, $adId]);
        else vs64Q('UPDATE vs_search_realty SET owner_checked = ? WHERE ad_id = ?', [$on ? 1 : 0, $adId]);
    } catch (Throwable $e) { error_log('owner64 hook: ' . get_class($e)); }   // индекса ещё нет — значок всё равно виден по vs64Badges()
    if (function_exists('vsSearchReindex')) { try { vsSearchReindex($adId); } catch (Throwable $e) { error_log('owner64 reindex: ' . get_class($e)); } }
}

}
