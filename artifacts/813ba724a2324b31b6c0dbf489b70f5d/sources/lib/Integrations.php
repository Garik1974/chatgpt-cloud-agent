<?php
declare(strict_types=1);
/**
 * ВикСейл — реестр подключений «Оплата и доставка» (пакет 25) v1.1 от 17.10.2026 (правки пакета 60 «Платёжные системы»). PHP 8.0+, ext-sodium, PDO MySQL.
 *  v1.1: ключи ТЕСТ и БОЙ хранятся раздельно; заморозка провайдера (frozen); тестовый режим — только тестировщикам;
 *        один способ оплаты = одна кнопка в кассе; лимиты суммы; оплата меняется только через раздел «Платёжные системы» (флаг paysys_enabled).
 *
 * ГЛАВНОЕ
 *  - Все подключения по умолчанию ВЫКЛЮЧЕНЫ. Сетевых запросов к банкам/перевозчикам здесь НЕТ (только заглушки).
 *  - Секреты шифруются libsodium secretbox (XSalsa20-Poly1305). Ключ — ТОЛЬКО переменная окружения
 *    VS_INTEGRATIONS_KEY (base64 от 32 случайных байт). Ключа нет в БД, в коде, в git, в логах.
 *  - Наружу (админка, API) секреты отдаются только маской «••••1234». Расшифрованное значение —
 *    только vsIntegrationSecret() внутри серверного кода провайдера. НЕ логировать, НЕ передавать в шаблоны.
 *  - «Оплата/доставка товаров» (use_for_goods) — двойной замок: выключатель feature('integrations_goods_allowed')
 *    в config/tariffs_v7.php (по умолчанию false) + решение Игоря (LEGAL.txt). Без него сервер откажет.
 *
 * АДАПТЕРЫ сайта (ТЗ v7): DB::pdo() или глобальный $pdo; feature('flag'). Если на сайте иначе — поправить vsIntDb()/vsIntFlag().
 */

require_once __DIR__ . '/providers/Base.php';
require_once __DIR__ . '/providers/PaymentProvider.php';
require_once __DIR__ . '/providers/DeliveryProvider.php';

/* ---------- Каталог: какие поля у каждого подключения ----------
 * t: text | secret | ident | bool | select | list (через запятую) | int
 *   secret — ключ/пароль: шифруется, ОТДЕЛЬНО для теста и боя, наружу только маска;
 *   ident  — идентификатор магазина/терминала/логин (не секрет, но свой у теста и боя): хранится в том же шифрованном блоке по режиму.
 * req: обязательно для «Проверить подключение» и для включения.
 * rx (v1.1): ['test' => regex, 'live' => regex] — формат значения для режима (ЮKassa: test_… / live_…; Т-Банк: …DEMO в тесте). */
const VS_INT_PAY_COMMON = [
    ['k' => 'methods_enabled', 't' => 'list', 'l' => 'Включённые методы (sbp, card, sberpay, tpay, yoomoney; пусто = все, что умеет подключение)'],
    ['k' => 'commission_note', 't' => 'text', 'l' => 'Комиссия (заметка; расчётная таблица — в «Бухгалтерии»)', 'ph' => 'например: 2,8 % карта, 0,7 % СБП'],
    ['k' => 'lim_min_rub',     't' => 'int',  'l' => 'Минимальная сумма платежа, ₽ (0 = без ограничения)'],
    ['k' => 'lim_max_rub',     't' => 'int',  'l' => 'Максимальная сумма платежа, ₽ (0 = без ограничения)'],
];
const VS_INT_DLV_COMMON = [
    ['k' => 'sender_name',     't' => 'text', 'l' => 'Отправитель: название/ФИО'],
    ['k' => 'sender_phone',    't' => 'text', 'l' => 'Отправитель: телефон'],
    ['k' => 'sender_city',     't' => 'text', 'l' => 'Отправитель: город'],
    ['k' => 'sender_address',  't' => 'text', 'l' => 'Отправитель: адрес / пункт приёма'],
    ['k' => 'tariffs_allowed', 't' => 'list', 'l' => 'Разрешённые тарифы (коды через запятую, пусто = все)'],
    ['k' => 'pickup_points',   't' => 'bool', 'l' => 'Пункты выдачи (ПВЗ) — показывать'],
];

const VS_INT_CATALOG_25 = [   // 19.10 (пакет 74): был VS_INT_CATALOG; общий каталог собирается ниже (25 + 61 + дополнения через хук)
    /* ===== ОПЛАТА ===== */
    'yookassa' => ['kind' => 'payment', 'class' => 'VsPayYookassa', 'file' => 'payment/VsPayYookassa.php',
        'methods' => ['card', 'sbp', 'sberpay', 'tpay', 'yoomoney'], 'redirect_hosts' => ['yoomoney.ru', '*.yoomoney.ru', 'yookassa.ru', '*.yookassa.ru'],
        'doc' => 'API ЮKassa v3 (yookassa.ru/developers): платежи, возвраты, входящие уведомления, чеки 54-ФЗ; выплаты продавцам — отдельный продукт ЮKassa, только после LEGAL.txt',
        'fields' => [
            ['k' => 'shop_id',    't' => 'ident',  'l' => 'shopId (идентификатор магазина)', 'req' => true, 'rx' => ['test' => '/^\d{4,10}$/', 'live' => '/^\d{4,10}$/']],
            ['k' => 'secret_key', 't' => 'secret', 'l' => 'Секретный ключ API', 'req' => true, 'rx' => ['test' => '/^test_[A-Za-z0-9_\-]{20,120}$/', 'live' => '/^live_[A-Za-z0-9_\-]{20,120}$/']],
            /* v1.1: поле «Секрет уведомлений» удалено — у ЮKassa его нет. Уведомления проверяются по IP из официального списка
               (VS_YK_WEBHOOK_NETS ниже) + повторный запрос платежа GET /v3/payments/{id}. */
        ]],
    'tbank' => ['kind' => 'payment', 'class' => 'VsPayTbank', 'file' => 'payment/VsPayTbank.php',
        'methods' => ['card', 'sbp', 'tpay'], 'redirect_hosts' => ['securepay.tinkoff.ru', '*.tinkoff.ru', '*.tbank.ru'],
        'doc' => 'Т-Касса: API интернет-эквайринга (методы Init, GetState, Cancel, уведомления с подписью Token SHA-256), T-Pay, СБП (GetQr)',
        'fields' => [
            ['k' => 'terminal_key', 't' => 'ident',  'l' => 'TerminalKey (терминал)', 'req' => true, 'rx' => ['test' => '/^[A-Za-z0-9]{2,40}DEMO$/i', 'live' => '/^(?![A-Za-z0-9]*DEMO$)[A-Za-z0-9]{4,40}$/i']],
            ['k' => 'password',     't' => 'secret', 'l' => 'Пароль терминала', 'req' => true],
        ]],
    'sber' => ['kind' => 'payment', 'class' => 'VsPaySber', 'file' => 'payment/VsPaySber.php',
        'methods' => ['card', 'sbp', 'sberpay'], 'redirect_hosts' => ['ecommerce.sberbank.ru', 'ecomtest.sberbank.ru', '*.sberbank.ru'],
        'doc' => 'СберБанк интернет-эквайринг (платёжный шлюз: register.do, getOrderStatusExtended.do, refund.do, reverse.do; callback с checksum HMAC-SHA256), SberPay',
        'fields' => [
            ['k' => 'api_login',      't' => 'ident',  'l' => 'Логин API (userName, обычно …-api)', 'req' => true],
            ['k' => 'api_password',   't' => 'secret', 'l' => 'Пароль API', 'req' => true],
            ['k' => 'callback_key',   't' => 'secret', 'l' => 'Ключ проверки callback (checksum)'],
        ]],
    'alfa' => ['kind' => 'payment', 'class' => 'VsPayAlfa', 'file' => 'payment/VsPayAlfa.php',
        'methods' => ['card', 'sbp'], 'redirect_hosts' => ['payment.alfabank.ru', '*.alfabank.ru', 'alfa.rbsuat.com'],
        'doc' => 'Альфа-Банк интернет-эквайринг (платёжный шлюз: register.do, getOrderStatusExtended.do, refund.do; callback с checksum)',
        'fields' => [
            ['k' => 'api_login',    't' => 'ident',  'l' => 'Логин API', 'req' => true],
            ['k' => 'api_password', 't' => 'secret', 'l' => 'Пароль API', 'req' => true],
            ['k' => 'callback_key', 't' => 'secret', 'l' => 'Ключ проверки callback'],
        ]],
    'vtb' => ['kind' => 'payment', 'class' => 'VsPayVtb', 'file' => 'payment/VsPayVtb.php',
        'methods' => ['card', 'sbp'], 'redirect_hosts' => [] /* задать по спецификации банка */,
        'doc' => 'ВТБ интернет-эквайринг (API платёжного шлюза: регистрация заказа, статус, возврат; уведомления) — точную спецификацию выдаёт банк',
        'fields' => [
            ['k' => 'api_login',    't' => 'ident',  'l' => 'Логин API / Merchant', 'req' => true],
            ['k' => 'api_password', 't' => 'secret', 'l' => 'Пароль API', 'req' => true],
            ['k' => 'callback_key', 't' => 'secret', 'l' => 'Ключ проверки уведомлений'],
        ]],
    'sovcom' => ['kind' => 'payment', 'class' => 'VsPaySovcom', 'file' => 'payment/VsPaySovcom.php',
        'methods' => ['card', 'sbp'], 'redirect_hosts' => [] /* задать по спецификации банка */,
        'doc' => 'Совкомбанк интернет-эквайринг — спецификацию API запросить у банка при заключении договора',
        'fields' => [
            ['k' => 'merchant_id', 't' => 'ident',  'l' => 'ID мерчанта / терминала', 'req' => true],
            ['k' => 'secret_key',  't' => 'secret', 'l' => 'Секретный ключ / пароль', 'req' => true],
            ['k' => 'callback_key','t' => 'secret', 'l' => 'Ключ проверки уведомлений'],
        ]],
    'gazprom' => ['kind' => 'payment', 'class' => 'VsPayGazprom', 'file' => 'payment/VsPayGazprom.php',
        'methods' => ['card', 'sbp'], 'redirect_hosts' => [] /* задать по спецификации банка */,
        'doc' => 'Газпромбанк интернет-эквайринг — спецификацию API запросить у банка при заключении договора',
        'fields' => [
            ['k' => 'merchant_id', 't' => 'ident',  'l' => 'ID мерчанта / терминала', 'req' => true],
            ['k' => 'secret_key',  't' => 'secret', 'l' => 'Секретный ключ / пароль', 'req' => true],
            ['k' => 'callback_key','t' => 'secret', 'l' => 'Ключ проверки уведомлений'],
        ]],
    'sbp' => ['kind' => 'payment', 'class' => 'VsPaySbp', 'file' => 'payment/VsPaySbp.php',
        'methods' => ['sbp'], 'redirect_hosts' => ['qr.nspk.ru'] /* + хосты выбранного эквайера */,
        'doc' => 'СБП работает ТОЛЬКО через эквайера: ЮKassa (payment_method_data.type=sbp), Т-Касса (GetQr), Сбер (QR API НСПК). Отдельного договора с НСПК не нужно',
        'fields' => [
            ['k' => 'acquirer', 't' => 'select', 'l' => 'Через какого эквайера', 'req' => true,
             'opts' => ['yookassa' => 'ЮKassa', 'tbank' => 'Т-Банк', 'sber' => 'СберБанк', 'alfa' => 'Альфа-Банк', 'vtb' => 'ВТБ', 'sovcom' => 'Совкомбанк', 'gazprom' => 'Газпромбанк', 'raif' => 'Райффайзенбанк', 'psb' => 'ПСБ', 'tochka' => 'Точка']],
            ['k' => 'merchant_id', 't' => 'text', 'l' => 'ID ТСП в СБП (если эквайер выдал отдельный)'],
            ['k' => 'static_qr',   't' => 'text', 'l' => 'Постоянный QR-код СБП (ссылка https://qr.nspk.ru/…), если банк выдал'],
        ]],
    /* v1.1 (пакет 60): ещё три банка. Спецификацию API выдаёт банк при договоре; модули — заглушки, пока не написаны. */
    'raif' => ['kind' => 'payment', 'class' => 'VsPayRaif', 'file' => 'payment/VsPayRaif.php',
        'methods' => ['card', 'sbp'], 'redirect_hosts' => [] /* задать по спецификации банка */,
        'doc' => 'Райффайзенбанк: интернет-эквайринг и СБП (платёжная форма, QR СБП, уведомления с подписью) — спецификацию выдаёт банк',
        'fields' => [
            ['k' => 'merchant_id', 't' => 'ident',  'l' => 'ID мерчанта (публичный идентификатор)', 'req' => true],
            ['k' => 'secret_key',  't' => 'secret', 'l' => 'Секретный ключ', 'req' => true],
        ]],
    'psb' => ['kind' => 'payment', 'class' => 'VsPayPsb', 'file' => 'payment/VsPayPsb.php',
        'methods' => ['card', 'sbp'], 'redirect_hosts' => [] /* задать по спецификации банка */,
        'doc' => 'ПСБ: интернет-эквайринг (номер терминала и мерчанта, ключ подписи запросов и уведомлений) — спецификацию выдаёт банк',
        'fields' => [
            ['k' => 'terminal_id', 't' => 'ident',  'l' => 'Номер терминала', 'req' => true],
            ['k' => 'merchant_id', 't' => 'ident',  'l' => 'Номер мерчанта', 'req' => true],
            ['k' => 'secret_key',  't' => 'secret', 'l' => 'Ключ подписи', 'req' => true],
        ]],
    'tochka' => ['kind' => 'payment', 'class' => 'VsPayTochka', 'file' => 'payment/VsPayTochka.php',
        'methods' => ['card', 'sbp'], 'redirect_hosts' => [] /* задать по спецификации банка */,
        'doc' => 'Точка: интернет-эквайринг и СБП через API банка (токен доступа, уведомления с подписью) — сверить с документацией банка',
        'fields' => [
            ['k' => 'customer_code', 't' => 'ident',  'l' => 'Код клиента', 'req' => true],
            ['k' => 'merchant_id',   't' => 'ident',  'l' => 'ID торговой точки', 'req' => true],
            ['k' => 'api_token',     't' => 'secret', 'l' => 'Токен доступа API', 'req' => true],
        ]],

    /* ===== ДОСТАВКА ===== */
    'russianpost' => ['kind' => 'delivery', 'class' => 'VsDlvRussianpost', 'file' => 'delivery/VsDlvRussianpost.php',
        'doc' => 'Почта России: API «Отправка» (otpravka.pochta.ru/specification), Тарификатор (tariff.pochta.ru), API Трекинга (SOAP), виджет ПВЗ',
        'fields' => [
            ['k' => 'api_login',  't' => 'text',   'l' => 'Логин личного кабинета «Отправка»', 'req' => true],
            ['k' => 'api_token',  't' => 'secret', 'l' => 'Токен авторизации приложения (AccessToken)', 'req' => true],
            ['k' => 'api_secret', 't' => 'secret', 'l' => 'Ключ авторизации пользователя (login:password в base64)', 'req' => true],
        ]],
    'cdek' => ['kind' => 'delivery', 'class' => 'VsDlvCdek', 'file' => 'delivery/VsDlvCdek.php',
        'doc' => 'API СДЭК v2 (api.cdek.ru/v2; тест api.edu.cdek.ru/v2): OAuth client_credentials, calculator/tarifflist, orders, deliverypoints, webhooks',
        'fields' => [
            ['k' => 'client_id',     't' => 'text',   'l' => 'Account (client_id)', 'req' => true],
            ['k' => 'client_secret', 't' => 'secret', 'l' => 'Secure password (client_secret)', 'req' => true],
        ]],
    'boxberry' => ['kind' => 'delivery', 'class' => 'VsDlvBoxberry', 'file' => 'delivery/VsDlvBoxberry.php',
        'doc' => 'API Boxberry (api.boxberry.ru/json.php: DeliveryCosts, ListPoints, ParselCreate, ListStatuses)',
        'fields' => [
            ['k' => 'api_token', 't' => 'secret', 'l' => 'Токен API', 'req' => true],
        ]],
    'yandex_delivery' => ['kind' => 'delivery', 'class' => 'VsDlvYandex', 'file' => 'delivery/VsDlvYandex.php',
        'doc' => 'API Яндекс Доставки для бизнеса (b2b.taxi.yandex.net: «Другой день» / «Экспресс», ПВЗ, статусы). Уточнить условия для C2C',
        'fields' => [
            ['k' => 'api_token', 't' => 'secret', 'l' => 'OAuth-токен API', 'req' => true],
            ['k' => 'platform_station_id', 't' => 'text', 'l' => 'ID склада/станции отгрузки'],
        ]],
    'fivepost' => ['kind' => 'delivery', 'class' => 'VsDlvFivepost', 'file' => 'delivery/VsDlvFivepost.php',
        'doc' => 'API 5Post (api-omni.x5.ru: JWT, создание заказов, ПВЗ, статусы). Сервис ориентирован на интернет-магазины — уточнить C2C',
        'fields' => [
            ['k' => 'partner_id', 't' => 'text',   'l' => 'ID партнёра', 'req' => true],
            ['k' => 'api_key',    't' => 'secret', 'l' => 'API-ключ', 'req' => true],
        ]],
    'dpd' => ['kind' => 'delivery', 'class' => 'VsDlvDpd', 'file' => 'delivery/VsDlvDpd.php',
        'doc' => 'DPD Web Services (SOAP): calculator2, order2, geography2 (ПВЗ), tracing',
        'fields' => [
            ['k' => 'client_number', 't' => 'text',   'l' => 'Клиентский номер', 'req' => true],
            ['k' => 'client_key',    't' => 'secret', 'l' => 'Ключ (clientKey)', 'req' => true],
        ]],
    'pek' => ['kind' => 'delivery', 'class' => 'VsDlvPek', 'file' => 'delivery/VsDlvPek.php',
        'doc' => 'API ПЭК (kabinet.pecom.ru/api/v1: calculator, cargopickup, cargos/status, branches)',
        'fields' => [
            ['k' => 'api_login', 't' => 'text',   'l' => 'Логин API', 'req' => true],
            ['k' => 'api_key',   't' => 'secret', 'l' => 'Ключ API', 'req' => true],
        ]],
    'dellin' => ['kind' => 'delivery', 'class' => 'VsDlvDellin', 'file' => 'delivery/VsDlvDellin.php',
        'doc' => 'API Деловых Линий v2 (api.dellin.ru: auth/login, calculator, request, tracker, terminals)',
        'fields' => [
            ['k' => 'app_key',      't' => 'secret', 'l' => 'Ключ приложения (appkey)', 'req' => true],
            ['k' => 'api_login',    't' => 'text',   'l' => 'Логин', 'req' => true],
            ['k' => 'api_password', 't' => 'secret', 'l' => 'Пароль', 'req' => true],
        ]],
    'ozon_rocket' => ['kind' => 'delivery', 'class' => 'VsDlvOzon', 'file' => 'delivery/VsDlvOzon.php',
        'note' => 'Работает с частными отправителями (подтверждено Игорем 16.10.2026): нужна регистрация отправителя на сайте Ozon и заполнение накладной.',
        'doc' => 'Ozon Rocket / Ozon Логистика API (OAuth client_credentials, расчёт, заказы, ПВЗ, трекинг) — проверить актуальность и условия',
        'fields' => [
            ['k' => 'client_id',     't' => 'text',   'l' => 'Client ID', 'req' => true],
            ['k' => 'client_secret', 't' => 'secret', 'l' => 'Client Secret', 'req' => true],
        ]],
    'wb_delivery' => ['kind' => 'delivery', 'class' => 'VsDlvWb', 'file' => 'delivery/VsDlvWb.php',
        'note' => 'Работает с частными отправителями (подтверждено Игорем 16.10.2026): нужна регистрация отправителя на сайте Wildberries и заполнение накладной.',
        'doc' => 'WB Логистика / WB Track — наличие публичного API для сторонних площадок уточнить у Wildberries',
        'fields' => [
            ['k' => 'api_token', 't' => 'secret', 'l' => 'Токен API', 'req' => true],
        ]],
];
/* 19.10 (пакет 74): ЕДИНЫЙ каталог = 25 + службы 61 (dlv61_catalog.php) + дополнения: новый банк/служба добавляет себя из своего файла
   lib/hooks/<пакет>_*.hook.php — vsHook('integrations.catalog', fn($c) => $c + ['код' => [...]]). Правка 25.1 пакета 61 этим уже выполнена. */
if (!defined('VS_DLV61_CATALOG') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/dlv/dlv61_catalog.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dlv/dlv61_catalog.php';
if (!function_exists('vsFilter') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsHooks.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsHooks.php';   // 19.10 (пакет 74): точки расширения ядра
define('VS_INT_CATALOG', (static function (): array {
    $c = array_replace(VS_INT_CATALOG_25, defined('VS_DLV61_CATALOG') ? VS_DLV61_CATALOG : []);
    if (function_exists('vsFilter')) { $x = vsFilter('integrations.catalog', $c); foreach ($x as $k => $v) if (!isset($c[$k]) && is_string($k) && preg_match('/^[a-z0-9_]{2,32}$/', $k) && is_array($v) && in_array($v['kind'] ?? '', ['payment', 'delivery'], true)
        && preg_match('~^(payment|delivery)/[A-Za-z0-9_]{2,40}\.php$~', (string)($v['file'] ?? '')) && preg_match('/^[A-Za-z][A-Za-z0-9_]{2,40}$/', (string)($v['class'] ?? '')) && is_array($v['fields'] ?? null)) $c[$k] = $v; }   // дополнения только ДОБАВЛЯЮТ, менять чужие строки нельзя
    return $c;
})());

/* ---------- Адаптеры ---------- */
function vsIntDb(): PDO
{
    if (class_exists('DB') && method_exists('DB', 'pdo')) return DB::pdo();          // ТЗ v7.6 п. 5.6
    if (isset($GLOBALS['pdo']) && $GLOBALS['pdo'] instanceof PDO) return $GLOBALS['pdo'];
    if (function_exists('db')) {
        $connection = db();
        if ($connection instanceof PDO) return $connection;
    }
    throw new RuntimeException('vsIntDb: нет подключения к БД');
}
function vsIntFlag(string $flag): bool
{
    return function_exists('feature') ? filter_var(feature($flag), FILTER_VALIDATE_BOOLEAN) : false;
}

/** Ошибка с кодом для админки/API. Сообщение БЕЗ значений секретов. */
final class VsIntegrationError extends RuntimeException
{
    public string $errCode;
    public function __construct(string $errCode, string $message) { $this->errCode = $errCode; parent::__construct($message); }
}

/* Методы оплаты кассы (window.VS7Pay, пакет 26): код → название для покупателя. */
const VS_PAY_METHODS = ['sbp' => 'СБП', 'card' => 'Банковская карта (Мир, Visa, Mastercard)', 'sberpay' => 'SberPay', 'tpay' => 'T-Pay', 'yoomoney' => 'ЮMoney'];

/* ---------- Каталог ---------- */
function vsIntCatalog(string $code): array
{
    if (!isset(VS_INT_CATALOG[$code])) throw new VsIntegrationError('NOT_FOUND', 'Неизвестное подключение');
    $c = VS_INT_CATALOG[$code];
    $c['fields'] = array_merge($c['fields'], $c['kind'] === 'payment' ? VS_INT_PAY_COMMON : VS_INT_DLV_COMMON);
    return $c;
}
function vsIntCode(string $code): string
{
    if (!preg_match('/^[a-z0-9_]{2,32}$/', $code) || !isset(VS_INT_CATALOG[$code])) throw new VsIntegrationError('NOT_FOUND', 'Неизвестное подключение');
    return $code;
}

/* ---------- Шифрование ---------- */
function vsIntKey(): string
{
    static $key = null;
    if ($key !== null) return $key;
    if (!function_exists('sodium_crypto_secretbox')) throw new VsIntegrationError('NO_SODIUM', 'На сервере нет расширения sodium (PHP 7.2+ — встроено, проверьте php -m)');
    $raw = getenv('VS_INTEGRATIONS_KEY');
    if ($raw === false || $raw === '') $raw = $_SERVER['VS_INTEGRATIONS_KEY'] ?? '';                 // SetEnv в Apache
    $bin = base64_decode((string)$raw, true);
    if ($bin === false || strlen($bin) !== SODIUM_CRYPTO_SECRETBOX_KEYBYTES) {
        throw new VsIntegrationError('NO_KEY', 'Не задан ключ шифрования VS_INTEGRATIONS_KEY (см. PROTOCOL.txt, этап 4)');
    }
    return $key = $bin;
}
/**
 * v1.1: шифрует ВСЕ ключи подключения одним блоком, раздельно по режимам: {"c":код,"v":2,"m":{"test":{…},"live":{…}}}.
 * В открытый текст вшит код подключения — блок нельзя «переставить» другому.
 */
function vsIntEncrypt(string $code, array $byMode): ?string
{
    $m = [];
    foreach (['test', 'live'] as $mode) {
        $set = array_filter((array)($byMode[$mode] ?? []), static fn($v) => is_string($v) && $v !== '');
        if ($set) $m[$mode] = $set;
    }
    if (!$m) return null;
    $plain = json_encode(['c' => $code, 'v' => 2, 'm' => $m], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
    $nonce = random_bytes(SODIUM_CRYPTO_SECRETBOX_NONCEBYTES);
    $box = $nonce . sodium_crypto_secretbox($plain, $nonce, vsIntKey());
    sodium_memzero($plain);
    return $box;
}
/** Все ключи по режимам: ['test' => [поле => значение], 'live' => […]]. Блок v1 (до 17.10, без режимов) относится к текущему режиму строки. */
function vsIntDecryptAll(string $code, ?string $blob, string $rowMode = 'test'): array
{
    $out = ['test' => [], 'live' => []];
    if ($blob === null || $blob === '') return $out;
    if (strlen($blob) <= SODIUM_CRYPTO_SECRETBOX_NONCEBYTES) throw new VsIntegrationError('BAD_SECRETS', 'Повреждены сохранённые ключи — введите заново');
    $plain = sodium_crypto_secretbox_open(substr($blob, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), substr($blob, 0, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), vsIntKey());
    if ($plain === false) throw new VsIntegrationError('BAD_SECRETS', 'Ключи не расшифровываются (сменился VS_INTEGRATIONS_KEY?) — введите заново');
    $d = json_decode($plain, true);
    sodium_memzero($plain);
    if (!is_array($d) || ($d['c'] ?? '') !== $code) throw new VsIntegrationError('BAD_SECRETS', 'Ключи не принадлежат этому подключению — введите заново');
    if ((int)($d['v'] ?? 1) >= 2 && is_array($d['m'] ?? null)) {
        foreach (['test', 'live'] as $mode) $out[$mode] = is_array($d['m'][$mode] ?? null) ? $d['m'][$mode] : [];
    } elseif (is_array($d['f'] ?? null)) {
        $out[$rowMode === 'live' ? 'live' : 'test'] = $d['f'];
    } else {
        throw new VsIntegrationError('BAD_SECRETS', 'Ключи не принадлежат этому подключению — введите заново');
    }
    return $out;
}
/** Маска для показа: «••••1234». Короткие значения — только «••••». */
function vsIntMask(string $v): string
{
    $len = mb_strlen($v);
    return $len >= 10 ? '••••' . mb_substr($v, -4) : '••••';
}
/** Поля, которые хранятся в шифрованном блоке по режиму (ключи и идентификаторы). */
function vsIntIsModeField(array $f): bool { return $f['t'] === 'secret' || $f['t'] === 'ident'; }

/* ---------- Чтение ---------- */
function vsIntRowOut(array $r, bool $withMasks): array
{
    $cat = vsIntCatalog($r['code']);
    $settings = json_decode((string)($r['settings_json'] ?? '{}'), true) ?: [];
    $out = [
        'code' => $r['code'], 'kind' => $r['kind'], 'title' => $r['title'],
        'enabled' => (bool)$r['enabled'], 'frozen' => (bool)($r['frozen'] ?? 0), 'frozen_reason' => (string)($r['frozen_reason'] ?? ''),
        'mode' => $r['mode'],
        'use_for_services' => (bool)$r['use_for_services'], 'use_for_goods' => (bool)$r['use_for_goods'],
        'sort' => (int)$r['sort'], 'settings' => $settings,
        'updated_by' => $r['updated_by'] !== null ? (int)$r['updated_by'] : null, 'updated_at' => $r['updated_at'],
        'note' => $cat['note'] ?? '', 'doc' => $cat['doc'],
    ];
    if ($withMasks) {
        $byMode = ['test' => [], 'live' => []]; $ident = ['test' => [], 'live' => []];
        try { $all = vsIntDecryptAll($r['code'], $r['secrets_enc'], (string)$r['mode']); $out['secrets_error'] = ''; }
        catch (VsIntegrationError $e) { $all = ['test' => [], 'live' => []]; $out['secrets_error'] = $e->getMessage(); }
        foreach ($cat['fields'] as $f) {
            foreach (['test', 'live'] as $m) {
                if ($f['t'] === 'secret') $byMode[$m][$f['k']] = isset($all[$m][$f['k']]) ? vsIntMask((string)$all[$m][$f['k']]) : '';
                if ($f['t'] === 'ident')  $ident[$m][$f['k']] = (string)($all[$m][$f['k']] ?? '');
            }
        }
        foreach ($all as $m => $set) foreach ($set as $k => $_) $all[$m][$k] = '';
        unset($all);
        $cur = $r['mode'] === 'live' ? 'live' : 'test';
        $out['secrets'] = $byMode[$cur];                 // как в v1.0: маски ТЕКУЩЕГО режима (страница пакета 25)
        $out['secrets_by_mode'] = $byMode;               // v1.1: маски обоих режимов (раздел «Платёжные системы»)
        $out['ident_by_mode'] = $ident;                  // идентификаторы магазина/терминала (не секреты)
        foreach ($ident[$cur] as $k => $v) $out['settings'][$k] = $v;   // совместимость со страницей 25
    }
    return $out;
}

/** Список подключений вида kind (payment|delivery). Секреты — только маской. */
function vsIntegrations(string $kind, bool $onlyEnabled = false): array
{
    if (!in_array($kind, ['payment', 'delivery'], true)) throw new VsIntegrationError('BAD_INPUT', 'kind: payment|delivery');
    $sql = 'SELECT code, kind, title, enabled, frozen, frozen_reason, mode, settings_json, secrets_enc, use_for_services, use_for_goods, sort, updated_by, updated_at
            FROM vs_integrations WHERE kind = ?' . ($onlyEnabled ? ' AND enabled = 1' : '') . ' ORDER BY sort, title';
    $st = vsIntDb()->prepare($sql);
    $st->execute([$kind]);
    $out = [];
    foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $r) {
        if (!isset(VS_INT_CATALOG[$r['code']])) continue;          // строка без описания в каталоге — не показываем
        $out[] = vsIntRowOut($r, !$onlyEnabled);
    }
    return $out;
}
function vsIntegrationGet(string $code): ?array
{
    $st = vsIntDb()->prepare('SELECT code, kind, title, enabled, frozen, frozen_reason, mode, settings_json, secrets_enc, use_for_services, use_for_goods, sort, updated_by, updated_at FROM vs_integrations WHERE code = ?');
    $st->execute([vsIntCode($code)]);
    $r = $st->fetch(PDO::FETCH_ASSOC);
    return $r ? vsIntRowOut($r, true) : null;
}
/** Только НЕсекретные настройки (без расшифровки ключей) — для кассы и хостов перенаправления. */
function vsIntegrationSettings(string $code): array
{
    $st = vsIntDb()->prepare('SELECT settings_json FROM vs_integrations WHERE code = ?');
    $st->execute([vsIntCode($code)]);
    return json_decode((string)($st->fetchColumn() ?: '{}'), true) ?: [];
}
/**
 * ТОЛЬКО СЕРВЕРНЫЙ КОД ПРОВАЙДЕРА. Расшифрованный ключ/идентификатор ДЛЯ РЕЖИМА ($mode; по умолчанию — текущий режим подключения).
 * Не логировать, не выводить, не класть в сессию/кэш/исключения.
 */
function vsIntegrationSecret(string $code, string $field, ?string $mode = null): ?string
{
    $st = vsIntDb()->prepare('SELECT mode, secrets_enc FROM vs_integrations WHERE code = ?');
    $st->execute([vsIntCode($code)]);
    $r = $st->fetch(PDO::FETCH_ASSOC);
    if (!$r) return null;
    $m = $mode ?? (string)$r['mode']; $m = $m === 'live' ? 'live' : 'test';
    $all = vsIntDecryptAll($code, $r['secrets_enc'], (string)$r['mode']);
    $v = $all[$m][$field] ?? null;
    foreach ($all as $mm => $set) foreach ($set as $k => $_) $all[$mm][$k] = '';
    return is_string($v) && $v !== '' ? $v : null;
}

/* ---------- Сохранение ---------- */
function vsIntCleanText($v, int $max): string
{
    $s = trim(preg_replace('/[\x00-\x1F\x7F]/u', '', (string)$v) ?? '');
    if (mb_strlen($s) > $max) throw new VsIntegrationError('BAD_INPUT', 'Слишком длинное значение (до ' . $max . ' символов)');
    return $s;
}
/** HTTPS: X-Forwarded-Proto учитывается ТОЛЬКО от доверенного прокси хостинга (tariff('pay.trusted_proxies') — список IP). */
function vsIntIsHttps(): bool
{
    if (!empty($_SERVER['HTTPS']) && strtolower((string)$_SERVER['HTTPS']) !== 'off') return true;
    $proxies = function_exists('tariff') ? (array)tariff('pay.trusted_proxies', []) : [];
    return ($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https' && in_array((string)($_SERVER['REMOTE_ADDR'] ?? ''), $proxies, true);
}
/** Формат ключа под режим (ЮKassa test_/live_, Т-Банк …DEMO). Ошибка — без значения ключа. */
function vsIntCheckFormat(array $f, string $mode, string $v): void
{
    $rx = $f['rx'][$mode] ?? null;
    if ($rx !== null && !preg_match($rx, $v)) {
        throw new VsIntegrationError('KEY_MODE', '«' . $f['l'] . '» не подходит для режима «' . ($mode === 'live' ? 'боевой' : 'тестовый') . '». Проверьте, что ключ взят из ' . ($mode === 'live' ? 'боевого' : 'тестового') . ' магазина/терминала');
    }
}

/**
 * Сохранить настройки подключения.
 * $data = [enabled, mode, use_for_services, use_for_goods, sort, settings => [k => v], secrets => [k => новое значение],
 *          secrets_mode => test|live (v1.1; по умолчанию — режим, который будет после сохранения), secrets_clear => [k, …]].
 * Пустое значение в secrets = «не менять». Поля типа ident (shopId, терминал, логин) можно прислать в settings или secrets — хранятся по режиму.
 * v1.1: для ОПЛАТЫ при включённом флаге paysys_enabled сохранять можно ТОЛЬКО из раздела «Платёжные системы» (пакет 60:
 *       $GLOBALS['VSPS_APPLYING'] = true) — там смена ключа идёт через код Владельца и карантин.
 */
function vsIntegrationSave(string $code, array $data, int $adminId, string $ip = ''): array
{
    $code = vsIntCode($code);
    if ($adminId <= 0) throw new VsIntegrationError('AUTH', 'Нет администратора');
    $cat = vsIntCatalog($code);
    if ($cat['kind'] === 'payment' && vsIntFlag('paysys_enabled') && empty($GLOBALS['VSPS_APPLYING'])) {
        throw new VsIntegrationError('USE_PAYSYS', 'Оплата настраивается только в разделе «Платёжные системы» (Деньги → Платёжные системы)');
    }
    $pdo = vsIntDb();
    $pdo->beginTransaction();
    try {
        $st = $pdo->prepare('SELECT * FROM vs_integrations WHERE code = ? FOR UPDATE');
        $st->execute([$code]);
        $row = $st->fetch(PDO::FETCH_ASSOC);
        if (!$row) throw new VsIntegrationError('NOT_FOUND', 'Подключение не установлено — выполните SQL пакета');

        $mode = array_key_exists('mode', $data) ? (string)$data['mode'] : $row['mode'];
        if (!in_array($mode, ['test', 'live'], true)) throw new VsIntegrationError('BAD_INPUT', 'Режим: test или live');
        $smode = (string)($data['secrets_mode'] ?? $mode);
        if (!in_array($smode, ['test', 'live'], true)) throw new VsIntegrationError('BAD_INPUT', 'Режим ключей: test или live');

        $oldSettings = json_decode((string)($row['settings_json'] ?? '{}'), true) ?: [];
        $newSettings = $oldSettings;
        $all = vsIntDecryptAll($code, $row['secrets_enc'], (string)$row['mode']);
        $changes = [];
        $changedSecrets = [];

        foreach ($cat['fields'] as $f) {
            $k = $f['k'];
            if (vsIntIsModeField($f)) {
                if (in_array($k, (array)($data['secrets_clear'] ?? []), true) && isset($all[$smode][$k])) { unset($all[$smode][$k]); $changedSecrets[] = $smode . '.' . $k . ':удалён'; continue; }
                $nv = $data['secrets'][$k] ?? ($f['t'] === 'ident' ? ($data['settings'][$k] ?? '') : '');
                if (is_string($nv)) $nv = trim($nv);
                if (is_string($nv) && $nv !== '') {
                    if (strlen($nv) > 1024 || preg_match('/[\x00-\x1F\x7F]/', $nv)) throw new VsIntegrationError('BAD_INPUT', 'Недопустимый формат поля «' . $f['l'] . '»');
                    vsIntCheckFormat($f, $smode, $nv);
                    if (($all[$smode][$k] ?? null) !== $nv) { $all[$smode][$k] = $nv; $changedSecrets[] = $smode . '.' . $k . ':изменён'; }
                }
                continue;
            }
            if (!array_key_exists($k, (array)($data['settings'] ?? []))) continue;           // поле не прислали — не трогаем
            $raw = $data['settings'][$k] ?? null;
            switch ($f['t']) {
                case 'bool':   $v = filter_var($raw, FILTER_VALIDATE_BOOLEAN) ? 1 : 0; break;   // форма шлёт hidden «0» перед галочкой
                case 'int':    $v = max(0, min(1000000, (int)$raw)); break;
                case 'select': $v = (string)$raw; if (!isset($f['opts'][$v])) throw new VsIntegrationError('BAD_INPUT', 'Неверное значение «' . $f['l'] . '»'); break;
                case 'list':   $items = array_filter(array_map('trim', explode(',', vsIntCleanText($raw, 500))), 'strlen');
                               foreach ($items as $it) if (!preg_match('/^[A-Za-z0-9_.\-]{1,40}$/', $it)) throw new VsIntegrationError('BAD_INPUT', 'Тарифы: только коды через запятую');
                               $v = implode(',', $items); break;
                default:       $v = vsIntCleanText($raw, 200);
            }
            if ($k === 'methods_enabled' && $v !== '') {
                $bad = array_diff(explode(',', $v), VS_INT_CATALOG[$code]['methods'] ?? []);
                if ($bad) throw new VsIntegrationError('BAD_INPUT', 'Этот провайдер не поддерживает: ' . implode(', ', $bad));
            }
            if ($k === 'static_qr' && $v !== '' && !preg_match('#^https://qr\.nspk\.ru/[A-Za-z0-9]{8,64}(\?[A-Za-z0-9=&_.\-]{0,300})?$#', (string)$v)) {
                throw new VsIntegrationError('BAD_INPUT', 'QR СБП: только ссылка вида https://qr.nspk.ru/…');
            }
            if (($oldSettings[$k] ?? null) !== $v) { $changes['settings.' . $k] = [$oldSettings[$k] ?? null, $v]; $newSettings[$k] = $v; }
        }
        if (($newSettings['lim_max_rub'] ?? 0) > 0 && ($newSettings['lim_min_rub'] ?? 0) > $newSettings['lim_max_rub']) {
            throw new VsIntegrationError('BAD_INPUT', 'Минимальная сумма больше максимальной');
        }

        $enabled  = array_key_exists('enabled', $data) ? (filter_var($data['enabled'], FILTER_VALIDATE_BOOLEAN) ? 1 : 0) : (int)$row['enabled'];
        $forSrv   = array_key_exists('use_for_services', $data) ? (filter_var($data['use_for_services'], FILTER_VALIDATE_BOOLEAN) ? 1 : 0) : (int)$row['use_for_services'];
        $forGoods = array_key_exists('use_for_goods', $data) ? (filter_var($data['use_for_goods'], FILTER_VALIDATE_BOOLEAN) ? 1 : 0) : (int)$row['use_for_goods'];
        $sort     = array_key_exists('sort', $data) ? max(0, min(9999, (int)$data['sort'])) : (int)$row['sort'];
        if ($cat['kind'] === 'delivery') $forSrv = 0;                                  // доставка услугам ВикСейл не нужна

        /* Замок «товары»: пока Игорь не изменил правила и не включил флаг — нельзя (LEGAL.txt). */
        if ($forGoods === 1 && (int)$row['use_for_goods'] === 0 && !vsIntFlag('integrations_goods_allowed')) {
            throw new VsIntegrationError('GOODS_LOCKED', 'Оплата/доставка товаров заблокирована до смены правил площадки (LEGAL.txt). Включается только по решению Игоря.');
        }
        /* Включённым подключение может быть только с ключами ТЕКУЩЕГО режима и только реализованный модуль.
           Проверяется при КАЖДОМ сохранении включённого подключения — нельзя удалить ключ у уже включённого или
           перевести в «бой» без боевых ключей (v1.1: раньше в бой уходили тестовые ключи — платежи не проходили). */
        if ($enabled === 1) {
            foreach ($cat['fields'] as $f) {
                if (empty($f['req'])) continue;
                $has = vsIntIsModeField($f) ? !empty($all[$mode][$f['k']]) : (($newSettings[$f['k']] ?? '') !== '');
                if (!$has) throw new VsIntegrationError('NEED_KEYS', 'Сначала заполните для режима «' . ($mode === 'live' ? 'боевой' : 'тестовый') . '»: ' . $f['l']);
                if (vsIntIsModeField($f)) vsIntCheckFormat($f, $mode, (string)$all[$mode][$f['k']]);
            }
            $prov = vsIntegrationProvider($code, $mode, $newSettings);
            if (!$prov->isImplemented()) throw new VsIntegrationError('NOT_IMPLEMENTED', 'Модуль «' . $row['title'] . '» ещё не написан (заглушка). Включение станет доступно после реализации.');
        }
        /* Сохранение ключей и переход в боевой режим — только по HTTPS (вторая линия защиты после страницы админки). */
        if (!vsIntIsHttps() && PHP_SAPI !== 'cli' && ($changedSecrets || ($mode === 'live' && $row['mode'] !== 'live'))) {
            throw new VsIntegrationError('HTTPS', 'Ключи и боевой режим сохраняются только по HTTPS');
        }

        foreach (['enabled' => $enabled, 'mode' => $mode, 'use_for_services' => $forSrv, 'use_for_goods' => $forGoods, 'sort' => $sort] as $k => $v) {
            if ((string)$row[$k] !== (string)$v) $changes[$k] = [$row[$k], $v];
        }
        if ($changedSecrets) $changes['secrets'] = $changedSecrets;                    // только ИМЕНА полей
        if (!$changes) { $pdo->commit(); return []; }

        $blob = $changedSecrets ? vsIntEncrypt($code, $all) : $row['secrets_enc'];
        foreach ($all as $m => $set) foreach ($set as $k => $_) $all[$m][$k] = '';
        unset($all);

        $up = $pdo->prepare('UPDATE vs_integrations SET enabled = ?, mode = ?, settings_json = ?, secrets_enc = ?, use_for_services = ?, use_for_goods = ?, sort = ?, updated_by = ?, updated_at = UTC_TIMESTAMP() WHERE code = ?');
        $up->bindValue(1, $enabled, PDO::PARAM_INT);
        $up->bindValue(2, $mode);
        $up->bindValue(3, json_encode((object)$newSettings, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR));
        $up->bindValue(4, $blob, $blob === null ? PDO::PARAM_NULL : PDO::PARAM_LOB);
        $up->bindValue(5, $forSrv, PDO::PARAM_INT);
        $up->bindValue(6, $forGoods, PDO::PARAM_INT);
        $up->bindValue(7, $sort, PDO::PARAM_INT);
        $up->bindValue(8, $adminId, PDO::PARAM_INT);
        $up->bindValue(9, $code);
        $up->execute();

        $action = isset($changes['enabled']) ? ($enabled ? 'enable' : 'disable') : (count($changes) === 1 && isset($changes['secrets']) ? 'secrets' : 'save');
        vsIntegrationAudit($code, $adminId, $action, $changes, $ip);
        $pdo->commit();
        return $changes;
    } catch (Throwable $e) {
        if ($pdo->inTransaction()) $pdo->rollBack();
        throw $e;
    }
}

/** Журнал. $changes НЕ должен содержать значений секретов — только имена полей. */
function vsIntegrationAudit(string $code, int $adminId, string $action, array $changes, string $ip = ''): void
{
    unset($changes['secrets_values']);                                                // страховка
    $st = vsIntDb()->prepare('INSERT INTO vs_integrations_audit (code, admin_id, action, changes, ip, created_at) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP())');
    $ipBin = filter_var($ip, FILTER_VALIDATE_IP) ? inet_pton($ip) : null;
    $st->bindValue(1, $code);
    $st->bindValue(2, $adminId, PDO::PARAM_INT);
    $st->bindValue(3, substr($action, 0, 24));
    $st->bindValue(4, json_encode($changes, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE));
    $st->bindValue(5, $ipBin, $ipBin === null ? PDO::PARAM_NULL : PDO::PARAM_LOB);
    $st->execute();
}
function vsIntegrationAuditList(?string $code = null, int $limit = 50): array
{
    $limit = max(1, min(200, $limit));
    $sql = 'SELECT id, code, admin_id, action, changes, INET6_NTOA(ip) AS ip, created_at FROM vs_integrations_audit'
         . ($code !== null ? ' WHERE code = ?' : '') . ' ORDER BY id DESC LIMIT ' . $limit;
    $st = vsIntDb()->prepare($sql);
    $st->execute($code !== null ? [vsIntCode($code)] : []);
    return $st->fetchAll(PDO::FETCH_ASSOC);
}

/* ---------- Провайдеры ---------- */
/** Объект провайдера (заглушка). Секреты он берёт сам через vsIntegrationSecret() только в момент вызова. */
function vsIntegrationProvider(string $code, ?string $mode = null, ?array $settings = null): VsIntegrationProviderBase
{
    $code = vsIntCode($code);
    $cat = VS_INT_CATALOG[$code];
    if ($mode === null || $settings === null) {
        $st = vsIntDb()->prepare('SELECT mode, settings_json FROM vs_integrations WHERE code = ?');
        $st->execute([$code]);
        $r = $st->fetch(PDO::FETCH_ASSOC) ?: ['mode' => 'test', 'settings_json' => '{}'];
        $mode ??= $r['mode'];
        $settings ??= (json_decode((string)$r['settings_json'], true) ?: []);
    }
    require_once __DIR__ . '/providers/' . $cat['file'];
    $cls = $cat['class'];
    return new $cls($code, $mode, $settings, vsIntCatalog($code)['fields']);
}

/** Методы, которые подключение реально отдаёт кассе: умеет (каталог) ∩ включено в настройке methods_enabled. */
function vsIntegrationMethods(string $code, array $settings): array
{
    $all = VS_INT_CATALOG[$code]['methods'] ?? [];
    if ($code === 'sbp') {                                                         // СБП через эквайера: тот должен уметь sbp
        $acq = (string)($settings['acquirer'] ?? '');
        if (!in_array('sbp', VS_INT_CATALOG[$acq]['methods'] ?? [], true)) return [];
    }
    $on = array_filter(explode(',', (string)($settings['methods_enabled'] ?? '')), 'strlen');
    return array_values($on ? array_intersect($all, $on) : $all);
}

/**
 * Разрешённые хосты перенаправления на оплату (защита от подмены confirmation_url). Только https и только из каталога.
 * Для «sbp» добавляются хосты выбранного эквайера. v1.1: без расшифровки ключей (только настройки).
 */
function vsIntegrationRedirectHosts(string $code): array
{
    $code = vsIntCode($code);
    $hosts = VS_INT_CATALOG[$code]['redirect_hosts'] ?? [];
    if ($code === 'sbp') {
        $acq = (string)(vsIntegrationSettings('sbp')['acquirer'] ?? '');
        $hosts = array_merge($hosts, VS_INT_CATALOG[$acq]['redirect_hosts'] ?? []);
    }
    return array_values(array_unique($hosts));
}
function vsIntegrationRedirectAllowed(string $code, string $url): bool
{
    if (strlen($url) > 2048 || preg_match('/[\x00-\x20\x7F\\\\]/', $url)) return false;           // аудит g3: пробелы/управляющие/«\» — разночтения парсеров
    $u = parse_url($url);
    if (!$u || ($u['scheme'] ?? '') !== 'https' || empty($u['host']) || isset($u['user']) || isset($u['pass'])) return false;
    if (isset($u['port']) && (int)$u['port'] !== 443) return false;
    $host = strtolower($u['host']);
    foreach (vsIntegrationRedirectHosts($code) as $h) {
        if ($h === $host) return true;
        if (str_starts_with($h, '*.') && str_ends_with($host, substr($h, 1))) return true;
    }
    return false;
}

/**
 * Адрес возврата после оплаты (returnUrl для createPayment) — ТОЛЬКО свой сайт и только путь из белого списка префиксов.
 * Принимает путь вида «/account/receipts/?order=12». Чужие адреса, «//host», «\», схемы — отказ (защита от открытого редиректа).
 */
const VS_INT_SITE_ORIGIN = 'https://viksale.ru';                       // АДАПТЕР: боевой адрес сайта
const VS_INT_RETURN_PREFIXES = ['/account/', '/pay/', '/cashdesk/'];   // АДАПТЕР: страницы, куда банк возвращает покупателя
function vsIntegrationReturnUrl(string $path): string
{
    if ($path === '' || $path[0] !== '/' || str_starts_with($path, '//') || str_contains($path, '\\') || str_contains($path, '/..')
        || preg_match('/[\x00-\x20\x7F]/', $path)) {
        throw new VsIntegrationError('BAD_INPUT', 'Адрес возврата: только путь своего сайта');
    }
    $ok = false;
    foreach (VS_INT_RETURN_PREFIXES as $pre) if (str_starts_with($path, $pre)) { $ok = true; break; }
    if (!$ok || mb_strlen($path) > 300) throw new VsIntegrationError('BAD_INPUT', 'Адрес возврата не из списка разрешённых');
    return VS_INT_SITE_ORIGIN . $path;
}

/**
 * Официальные адреса уведомлений ЮKassa (yookassa.ru/developers/using-api/webhooks, сверено 17.10.2026).
 * Проверка — по REMOTE_ADDR. Если сайт за прокси/CDN хостинга — REMOTE_ADDR будет адресом прокси: тогда брать адрес из
 * заголовка, который ставит ДОВЕРЕННЫЙ прокси (tariff('pay.trusted_proxies')), иначе все уведомления получат 403.
 */
const VS_YK_WEBHOOK_NETS = ['185.71.76.0/27', '185.71.77.0/27', '77.75.153.0/25', '77.75.156.11/32', '77.75.156.35/32', '77.75.154.128/25', '2a02:5180::/32'];
function vsIntIpInNets(string $ip, array $nets): bool
{
    $bin = @inet_pton($ip);
    if ($bin === false) return false;
    foreach ($nets as $net) {
        [$base, $bits] = array_pad(explode('/', $net, 2), 2, null);
        $nb = @inet_pton((string)$base);
        if ($nb === false || strlen($nb) !== strlen($bin)) continue;
        $bits = $bits === null ? strlen($nb) * 8 : (int)$bits;
        $bytes = intdiv($bits, 8); $rem = $bits % 8;
        if ($bytes && substr($bin, 0, $bytes) !== substr($nb, 0, $bytes)) continue;
        if ($rem) { $mask = chr((0xFF << (8 - $rem)) & 0xFF); if ((substr($bin, $bytes, 1) & $mask) !== (substr($nb, $bytes, 1) & $mask)) continue; }
        return true;
    }
    return false;
}
/** IP отправителя уведомления: REMOTE_ADDR; за доверенным прокси — X-Forwarded-For (последний адрес до прокси). */
function vsIntClientIp(): string
{
    $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');
    $proxies = function_exists('tariff') ? (array)tariff('pay.trusted_proxies', []) : [];
    if ($proxies && in_array($ip, $proxies, true) && !empty($_SERVER['HTTP_X_FORWARDED_FOR'])) {
        $chain = array_map('trim', explode(',', (string)$_SERVER['HTTP_X_FORWARDED_FOR']));
        $cand = (string)end($chain);
        if (filter_var($cand, FILTER_VALIDATE_IP)) return $cand;
    }
    return $ip;
}

/**
 * Тестировщик кассы: только он видит подключения в ТЕСТОВОМ режиме (v1.1). Остальные покупатели — только боевые.
 * Иначе тестовая карта «оплачивала» бы настоящие услуги и ВикКойны за пополнение (деньги не приходят, услуга включается).
 * Список — tariff('pay.testers') (id пользователей; обычно Игорь и программист). Пусто = тест не видит никто.
 */
function vsIntIsTester(?int $uid): bool
{
    if (!$uid) return false;
    $list = function_exists('tariff') ? array_map('intval', (array)tariff('pay.testers', [])) : [];
    return in_array($uid, $list, true);
}

/**
 * «Куда идут деньги» (пакет 60 v1.2; по умолчанию ВЫКЛЮЧЕНО — тогда касса работает как раньше, со всеми включёнными провайдерами).
 * Тип заказа ТЗ (product_type) → тип маршрута. АДАПТЕР: сверить список product_type на сайте.
 */
function vsIntRouteType(string $productType): string
{
    if ($productType === 'site_link' || str_starts_with($productType, 'ad_') || in_array($productType, ['seller_offer', 'seller_mailing'], true)) return 'ads';
    if ($productType === 'coins_pack') return 'coins_pack';
    if (in_array($productType, ['goods', 'shop_order'], true)) return 'goods';
    if ($productType === 'delivery') return 'delivery';
    return 'services';
}
/**
 * Провайдеры маршрута с автопереключением: основной, если он включён/не заморожен/написан (и в бою или для тестировщика); иначе запасной.
 * null — маршруты выключены (касса как раньше); [] — тип закрыт (маршрут выключен/заморожен, товары до этапа 3).
 */
function vsIntRouteProviders(string $type, bool $tester = false): ?array
{
    try {
        $on = vsIntDb()->query("SELECT v FROM vs_paysys_settings WHERE k = 'routes_on'")->fetchColumn();
        if ((string)$on !== '1') return null;
        $st = vsIntDb()->prepare('SELECT provider_main, provider_backup, enabled, frozen FROM vs_pay_routes WHERE type = ?'); $st->execute([$type]);
        $r = $st->fetch(PDO::FETCH_ASSOC);
    } catch (Throwable $e) { return null; }                                            // таблиц пакета 60 нет — как раньше
    if (!$r || !(int)$r['enabled'] || (int)$r['frozen']) return [];
    foreach ([(string)$r['provider_main'], (string)$r['provider_backup']] as $c) {
        if ($c === '' || !isset(VS_INT_CATALOG[$c])) continue;
        $st = vsIntDb()->prepare('SELECT enabled, frozen, mode FROM vs_integrations WHERE code = ?'); $st->execute([$c]); $g = $st->fetch(PDO::FETCH_ASSOC);   // без расшифровки ключей
        if ($g && (int)$g['enabled'] && !(int)$g['frozen'] && ($g['mode'] === 'live' || $tester) && vsIntegrationProvider($c)->isImplemented()) return [$c];
    }
    return [];
}
/** Для кассы (window.VS7Pay): включённые провайдеры услуг с методами и разрешёнными хостами. Без секретов. Только сервер. */
function vsIntegrationsPayCheckout(string $purpose = 'services', ?int $uid = null): array
{
    $out = [];
    foreach (vsIntegrationsPublic($uid)['payment'] as $p) {
        if (empty($p['use_for'][$purpose === 'goods' ? 'goods' : 'services'])) continue;
        $p['redirect_hosts'] = vsIntegrationRedirectHosts($p['code']);
        $out[] = $p;
    }
    return $out;
}

/**
 * Для сайта: включённые подключения без секретов (api/v7/integrations-public.php, касса, ЛК «Доставка»).
 *  - payment: enabled И не заморожено И (use_for_services ИЛИ (use_for_goods И feature('goods_payments')))
 *             И (боевой режим ИЛИ покупатель — тестировщик $uid);
 *  - v1.1: каждый способ оплаты (sbp, card…) показывается ОДИН раз — у первого по порядку провайдера (иначе две кнопки «СБП»);
 *          «СБП через эквайера» — только если сам эквайер включён и не заморожен;
 *  - delivery: только если feature('goods_delivery') И enabled И use_for_goods.
 */
function vsIntegrationsPublic(?int $uid = null): array
{
    $goodsPay = vsIntFlag('goods_payments');
    $goodsDlv = vsIntFlag('goods_delivery');
    $tester = vsIntIsTester($uid);
    $rows = vsIntegrations('payment', true);
    $live = [];
    foreach ($rows as $p) if (!$p['frozen'] && ($p['mode'] === 'live' || $tester)) $live[$p['code']] = true;
    $route = vsIntRouteProviders('services', $tester);                                  // пакет 60: маршрут «Услуги доски» (сервер выбирает провайдера сам)
    $pay = []; $taken = [];
    foreach ($rows as $p) {
        if (empty($live[$p['code']])) continue;
        $goods = $p['use_for_goods'] && $goodsPay;
        if (!$p['use_for_services'] && !$goods) continue;
        if ($p['code'] === 'sbp' && empty($live[(string)($p['settings']['acquirer'] ?? '')])) continue;
        if ($route !== null && !in_array($p['code'], $route, true) && !($p['code'] === 'sbp' && in_array((string)($p['settings']['acquirer'] ?? ''), $route, true))) continue;
        $methods = array_values(array_diff(vsIntegrationMethods($p['code'], $p['settings']), $taken));
        if (!$methods) continue;
        $taken = array_merge($taken, $methods);
        $pay[] = ['code' => $p['code'], 'title' => $p['title'], 'kind' => 'payment', 'methods' => $methods,
                  'use_for' => ['services' => $p['use_for_services'], 'goods' => $goods], 'test' => $p['mode'] === 'test',
                  'limits' => ['min_rub' => (int)($p['settings']['lim_min_rub'] ?? 0), 'max_rub' => (int)($p['settings']['lim_max_rub'] ?? 0)]];
    }
    $dlv = [];
    if ($goodsDlv) {
        foreach (vsIntegrations('delivery', true) as $d) {
            if (!$d['use_for_goods'] || $d['frozen']) continue;
            $dlv[] = ['code' => $d['code'], 'title' => $d['title'], 'kind' => 'delivery',
                      'use_for' => ['services' => false, 'goods' => true],
                      'pickup_points' => !empty($d['settings']['pickup_points']), 'test' => $d['mode'] === 'test'];
        }
    }
    /* 19.10 (касса 26 v2.0): все включённые банки отдельным списком — без «один метод — один банк». Касса показывает их строкой «Или через банк»
       (карта/СБП именно через этот банк). Проверки те же: включён, не заморожен, боевой или тестировщику, для услуг, маршрут 60. Ключей и shopId здесь нет. */
    $banks = [];
    foreach ($rows as $p) {
        if (empty($live[$p['code']]) || $p['code'] === 'sbp' || !$p['use_for_services']) continue;
        if ($route !== null && !in_array($p['code'], $route, true)) continue;
        $m = array_values(array_intersect(vsIntegrationMethods($p['code'], $p['settings']), ['card', 'sbp']));
        if ($m) $banks[] = ['code' => $p['code'], 'title' => $p['title'], 'methods' => $m, 'use_for' => ['services' => true, 'goods' => false], 'test' => $p['mode'] === 'test'];
    }
    return ['payment' => $pay, 'banks' => $banks, 'delivery' => $dlv, 'goods_delivery' => $goodsDlv && (bool)$dlv,
            'test_mode' => function_exists('feature') && filter_var(feature('pay_test_mode'), FILTER_VALIDATE_BOOLEAN)   // как vspTestMode() кассы 26: тест, пока нет боевых
                           && !array_filter($rows, fn($p) => $p['mode'] === 'live' && !$p['frozen'])];
}
