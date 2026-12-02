<?php
/**
 * ВикСейл — пакет 59. НАСТРОЙКИ-АДАПТЕРЫ нового дашборда. ЕДИНСТВЕННОЕ место, где названия таблиц/колонок живого сайта.
 * Этап 0 (разведка): сверить каждую строку с базой (SHOW CREATE TABLE …). Если таблицы нет — оставить запрос как есть:
 * ошибка ловится, плитка/счётчик просто показывает «—» (сайт не ломается). Только SELECT — ничего не меняет.
 * Плейсхолдеры: :d0 / :d1 — начало и конец «сегодня» по Москве в UTC (подставляет VsDash), :uid — ID пользователя.
 */
declare(strict_types=1);

const VSDASH_T_USERS   = 'users';            // АДАПТЕР: таблица пользователей (колонки id, name, email, phone, created_at, status)
const VSDASH_T_ADS     = 'ads';              // АДАПТЕР: таблица объявлений живого сайта (колонки id, user_id, status, created_at)
const VSDASH_ADMIN_TBL = 'admins';           // АДАПТЕР: таблица администраторов (id, name, password_hash, last_login_at) — как в пакете 56
const VSDASH_USERS_CREATED = 'created_at';   // АДАПТЕР: колонка даты регистрации
const VSDASH_USERS_LOGIN   = '';             // АДАПТЕР: колонка последнего входа (если нет — '' и плитка берётся из vs_dash_seen_day)

/** Счётчики у пунктов меню: ключ пункта (menu59.json → key) → SELECT COUNT(*) … Прибавляется к уведомлениям колокольчика и сломанным ботам раздела. */
const VSDASH_BADGE_SQL = [
    'contact'       => "SELECT (SELECT COUNT(*) FROM vs_phone_conflicts WHERE status = 'new') + (SELECT COUNT(*) FROM vs_phone_call_complaints WHERE status = 'new')",   // «Связь и номер»: споры + жалобы (правка phone1710)
    'fin_phone'     => "SELECT COUNT(*) FROM vs_phone_watch_log WHERE rule IN ('cap_near','provider_err') AND created_at >= UTC_TIMESTAMP() - INTERVAL 1 DAY",   // «Финансы → Связь: расходы»: тревоги потолка и провайдера за сутки (правка phone1710)
    'ads'           => "SELECT COUNT(*) FROM ads WHERE status = 'moderation'",
    'reviews'       => "SELECT COUNT(*) FROM reviews WHERE status IN ('moderation','pending')",
    'automod'       => "SELECT COUNT(*) FROM vs_automod_queue WHERE status = 'new'",
    'mod_overview'  => "SELECT COUNT(*) FROM moderation_queue WHERE status = 'error'",                    // АДАПТЕР: очередь модерации живого сайта
    'mod_plate'     => "SELECT COUNT(*) FROM moderation_plate_queue WHERE status = 'failed'",             // АДАПТЕР
    'shop_orders'   => "SELECT COUNT(*) FROM vs_biz_orders WHERE status = 'new'",                         // 52/55 (правка shop1710: была vs_shop_orders)
    'shop_disputes' => "SELECT COUNT(*) FROM vs_shop_returns WHERE status IN ('new','seller_refused','dispute')",   // 55 (shop1710: была vs_shop_disputes)
    'shop_home'     => "SELECT (SELECT COUNT(*) FROM vs_shop_returns WHERE status = 'dispute' AND dispute_deadline < UTC_TIMESTAMP() + INTERVAL 1 DAY) + (SELECT COUNT(*) FROM vs_biz_orders WHERE status IN ('confirmed','packed') AND confirmed_at < UTC_TIMESTAMP() - INTERVAL 2 DAY)",   // shop1710: горящие сроки
    'shop_sellers'  => "SELECT COUNT(*) FROM vs_verifications WHERE type = 'business' AND status IN ('manual','failed')",   // shop1710
    'shop_reviews'  => "SELECT COUNT(*) FROM vs_shop_review_links l JOIN reviews r ON r.id = l.review_id WHERE r.status IN ('moderation','pending') OR (l.fraud_score >= 50 AND l.hidden = 0)",   // shop1710
    'complaints'    => "SELECT COUNT(*) FROM vs_complaints WHERE status IN ('new','in_review')",            // shop1710: очередь «Окна Пожаловаться»
    'shop_moder'    => "SELECT COUNT(*) FROM vs_biz_products WHERE status = 'moderation'",               // 52/55 (shop1710: было moder_status)
    'acc'           => "SELECT COUNT(*) FROM vs_acc_alerts WHERE status = 'new'",
    'clients'       => "SELECT COUNT(*) FROM vs_acc_clients WHERE created_at >= :d0",
    'coin_expiry'   => "SELECT COUNT(*) FROM vs_acc_coin_requests WHERE status = 'new'",                     // АДАПТЕР: заявки на ручные ВикКойны (31)
    'adrevenue'     => "SELECT COUNT(*) FROM vs_acc_alerts WHERE status = 'new' AND rule LIKE 'ads%'",          // АДАПТЕР
    'consents'      => "SELECT (SELECT COUNT(*) FROM vs_consent_requests WHERE status = 'new' OR (status = 'in_work' AND due_at < UTC_TIMESTAMP())) + (SELECT COUNT(*) FROM vs_dash_doc_editions WHERE status = 'review') + (SELECT COUNT(*) FROM vs_dash_consent_cases WHERE (status = 'new' AND kind <> 'mailing') OR (status = 'archived' AND due_at < UTC_TIMESTAMP()))",   // «Согласия и документы»: заявления об отзыве + редакции на согласовании + отзывы согласий: новые и просроченные (49/59, 17.10)
    'fin_log'       => "SELECT COUNT(*) FROM vs_dash_owner_audit WHERE action IN ('denied','code_fail') AND at >= :d0",
    'paysys'        => "SELECT COUNT(*) FROM vs_paysys_alerts WHERE status = 'new'",                          // АДАПТЕР: таблица тревог пакета 60
    'refguard'      => "SELECT (SELECT COUNT(*) FROM vs_promo_flags WHERE status = 'new') + (SELECT COUNT(*) FROM vs_referrals WHERE status = 'review')",   // «Промокоды»: новые подозрения + приглашения на проверке (47)
    'bots_main'     => "SELECT COUNT(*) FROM vs_bot_proposals WHERE status = 'new'",
    'modbots'       => "SELECT COUNT(*) FROM vs_dash_bothits WHERE created_at >= :d0 AND seen = 0",
    'help'          => "SELECT COUNT(*) FROM site38_tickets WHERE status = 'new'",                        // АДАПТЕР: пакет 38
    'users'         => "SELECT COUNT(*) FROM vs_automod_restrictions WHERE until_at > UTC_TIMESTAMP()",  // ограничения, которые стоит проверить
    'vip'           => "SELECT COUNT(*) FROM vs_dash_vip_events WHERE state = 'new' AND due <= CURDATE() + INTERVAL 7 DAY",   // задачи бота «VIP-помощник» (17.10)
];

/** «Сегодня»: запросы (каждый — одно число или строки). */
const VSDASH_SQL = [
    'reg_today'    => "SELECT COUNT(*) FROM users WHERE created_at >= :d0 AND created_at < :d1",
    'users_in'     => "SELECT COUNT(*) FROM users WHERE last_login_at >= :d0",
    'ads_today'    => "SELECT COUNT(*) FROM ads WHERE created_at >= :d0 AND created_at < :d1",
    'ads_moder'    => "SELECT COUNT(*) FROM ads WHERE status = 'moderation'",
    'ads_by_hour'  => "SELECT HOUR(CONVERT_TZ(created_at, '+00:00', '+03:00')) h, COUNT(*) n FROM ads WHERE created_at >= :d0 AND created_at < :d1 GROUP BY h",
    // выручка: оплаченные заказы ТЗ v7 (деньги: карта + кошелёк, без ВикКойнов) — как «Выручка» пакета 31
    // done is the completed paid lifecycle in the observed schema (support-gifts: active -> done).
    'revenue'      => "SELECT COALESCE(SUM(paid_money_kop),0) s, COUNT(*) n FROM vs_orders WHERE status IN ('paid','active','scheduled','done','completed','expired','partially_refunded','refunded') AND paid_at >= :d0 AND paid_at < :d1",
    'revenue_y'    => "SELECT COALESCE(SUM(paid_money_kop),0) FROM vs_orders WHERE status IN ('paid','active','scheduled','done','completed','expired','partially_refunded','refunded') AND paid_at >= :y0 AND paid_at < :y1",
    // Клики по фактической схеме 24.11.2026: native хранит UTC bucket, показы — shows, URL — ads_creatives.
    // Робот 53 переносит native также в ad_impressions: исключаем эти креативы из баннеров, чтобы не считать дважды.
    // Оконный итог включает кампании за пределами первых 20 строк; разные URL одной баннерной кампании не подменяем случайным.
    'clicks_native'=> "SELECT c.id, c.title name, a.target_url url, COALESCE(SUM(s.clicks),0) clicks, COALESCE(SUM(s.shows),0) views, SUM(SUM(s.clicks)) OVER () total_clicks FROM vs_ad_native_campaigns c JOIN ads_creatives a ON a.id = c.creative_id JOIN vs_ad_native_stat s ON s.campaign_id = c.id CROSS JOIN (SELECT CAST(:day AS DATETIME) - INTERVAL 3 HOUR AS d0) bounds WHERE s.bucket >= bounds.d0 AND s.bucket < bounds.d0 + INTERVAL 1 DAY GROUP BY c.id, c.title, a.target_url ORDER BY clicks DESC, c.id LIMIT 20",
    'clicks_banner'=> "SELECT c.id, c.name, CASE WHEN COUNT(DISTINCT a.target_url) = 1 THEN MIN(a.target_url) ELSE '' END url, COALESCE(SUM(i.clicks),0) clicks, COALESCE(SUM(i.shows),0) views, SUM(SUM(i.clicks)) OVER () total_clicks FROM vs_ad_campaigns c JOIN vs_ad_creatives x ON x.campaign_id = c.id JOIN ads_creatives a ON a.id = x.id JOIN ad_impressions i ON i.creative_id = x.id WHERE i.day = :day AND NOT EXISTS (SELECT 1 FROM vs_ad_native_campaigns n WHERE n.creative_id = x.id) GROUP BY c.id, c.name ORDER BY clicks DESC, c.id LIMIT 20",
    'clicks_native_report'=> "SELECT c.id, c.title name, a.target_url url, COALESCE(SUM(s.clicks),0) clicks, COALESCE(SUM(s.shows),0) views FROM vs_ad_native_campaigns c JOIN ads_creatives a ON a.id = c.creative_id JOIN vs_ad_native_stat s ON s.campaign_id = c.id CROSS JOIN (SELECT CAST(:day AS DATETIME) - INTERVAL 3 HOUR AS d0) bounds WHERE s.bucket >= bounds.d0 AND s.bucket < bounds.d0 + INTERVAL 1 DAY GROUP BY c.id, c.title, a.target_url ORDER BY clicks DESC, c.id",
    'clicks_banner_report'=> "SELECT c.id, c.name, CASE WHEN COUNT(DISTINCT a.target_url) = 1 THEN MIN(a.target_url) ELSE '' END url, COALESCE(SUM(i.clicks),0) clicks, COALESCE(SUM(i.shows),0) views FROM vs_ad_campaigns c JOIN vs_ad_creatives x ON x.campaign_id = c.id JOIN ads_creatives a ON a.id = x.id JOIN ad_impressions i ON i.creative_id = x.id WHERE i.day = :day AND NOT EXISTS (SELECT 1 FROM vs_ad_native_campaigns n WHERE n.creative_id = x.id) GROUP BY c.id, c.name ORDER BY clicks DESC, c.id",
    'clicks_bad'   => "SELECT COALESCE(SUM(n),0) FROM vs_ad_native_bad WHERE day = :day",
    'orders_today' => "SELECT COUNT(*) FROM vs_orders WHERE status = 'paid' AND paid_at >= :d0 AND paid_at < :d1",                 // количество — для «Сегодня»
    // ---- только «Финансы → Сводка» (суммы) ----
    // Same receipt-based subtotal as Accounting31; it does not claim to include all wallet refunds.
    'refunds_today'=> "SELECT COALESCE(SUM(amount_kop),0) FROM vs_receipts WHERE kind = 'refund' AND status <> 'failed' AND created_at >= :d0 AND created_at < :d1",
    // Fees use vsAccFees() on demand: vs_acc_daily holds completed days, not today's fees.
    // Native spend is stored in thousandths of a kopeck; convert only after the total is read.
    'ads_revenue_today' => "SELECT COALESCE(SUM(spend_mk),0) FROM vs_ad_native_day WHERE day = :day",
    'payouts_today'=> "SELECT COALESCE(SUM(amount_kop),0) FROM vs_shopm_payouts WHERE status = 'done' AND done_at >= :d0 AND done_at < :d1",
    // Accounting31: absolute spend movements in hundredths of a coin; one whole coin = 100.
    'coins_spent_today' => "SELECT COALESCE(SUM(ABS(amount_kop)),0) FROM vs_bonus_moves WHERE kind = 'spend' AND created_at >= :d0 AND created_at < :d1",
    'avg_time'     => "SELECT sec, visitors FROM vsg_stat_day WHERE day = :day AND section = '_consented'",   // пакет 57
];

/** Клиенты: тип «бизнес» — есть компания пакета 52; VIP — пакет 34; ВикКойны — учёт ТЗ v7 (vs_bonus_ledger); оплаты/возвраты — vs_orders/чеки. */
const VSDASH_CLIENT_SQL = [
    'is_business'  => "SELECT 1 FROM vs_biz_companies WHERE company_id = :uid AND status = 'active'",
    'vip_until'    => "SELECT term_until FROM vs_vip_clients WHERE user_id = :uid AND status = 'active' LIMIT 2",
    // Both bonus readers return exact integer kopecks, not whole coins. Eligibility matches the installed ledger reader.
    'coins'        => "SELECT COALESCE(SUM(remaining_kop),0) FROM vs_bonus_ledger WHERE user_id = :uid AND status = 'active' AND remaining_kop > 0 AND expires_at > UTC_TIMESTAMP()",
    'coins_soon'   => "SELECT COALESCE(SUM(remaining_kop),0) FROM vs_bonus_ledger WHERE user_id = :uid AND status = 'active' AND remaining_kop > 0 AND expires_at > UTC_TIMESTAMP() AND expires_at < UTC_TIMESTAMP() + INTERVAL 14 DAY",
    // Gross money paid for services, including wallet money; paid-status contract is VSACC_PAID_ST in installed Accounting31.
    'paid'         => "SELECT COALESCE(SUM(paid_money_kop),0) s, COUNT(*) n FROM vs_orders WHERE user_id = :uid AND status IN ('paid','active','scheduled','completed','expired','partially_refunded','refunded')",
    // Successful refund receipts, as in the canonical client statement; not a new calculation of all wallet refunds.
    'refund'       => "SELECT COALESCE(SUM(amount_kop),0) FROM vs_receipts WHERE user_id = :uid AND kind = 'refund' AND status = 'succeeded'",
    'subs'         => null, // vsg_stat_subs_user is absent in the complete observed schema. UI must say unavailable.
    'payments'     => "SELECT COALESCE(paid_at, created_at) at, product_type, product_code, paid_money_kop kop, status state FROM vs_orders WHERE user_id = :uid ORDER BY id DESC LIMIT 10",
];

/** Где лежат «служебные» данные ботов-модераторов: чьи списки слов и журналы. automod — словарь пакета 32 (не дублируем). */
const VSDASH_MODBOTS = [
    'automod'      => ['t' => 'Автомодератор (мат и оскорбления)', 'pack' => '32', 'kind' => 'words', 'store' => 'automod', 'reg' => 'automod',
                       'about' => 'Проверяет объявления, отзывы, ответы, жалобы и чат по словарю: мат, оскорбления, угрозы, запрещённое. Словарь — общий с пакетом 32.'],
    'ai_moderator' => ['t' => 'Нейросеть-модератор', 'pack' => '56', 'kind' => 'words', 'store' => 'dash', 'reg' => 'ai_moderator',
                       'about' => 'Вторая проверка текста нашей нейросетью, когда словарь не уверен. Слова ниже — подсказка нейросети, на что смотреть.'],
    'spam_guard'   => ['t' => 'Охранник спама и контактов', 'pack' => '59', 'kind' => 'words', 'store' => 'dash', 'reg' => '',
                       'about' => 'Ловит призывы уйти из ВикСейл в мессенджер, чужие ссылки и одинаковые тексты пачкой. Подключён к проверке автомодератора (EDITS, правка 4).'],
    'ref_guard'    => ['t' => 'Робот промокодов', 'pack' => '47', 'kind' => 'words', 'store' => 'dash', 'reg' => 'ref_guard',
                       'about' => 'Ищет накрутку приглашений. Слова-триггеры — домены одноразовой почты.'],
    'live_text'    => ['t' => 'Текстовая модерация (ИИ)', 'pack' => 'живой сайт', 'kind' => 'step', 'screen' => 'mod_text', 'reg' => 'live_moderation',
                       'about' => 'Шаг модерации объявлений живого сайта: нейросеть ставит оценку тексту.'],
    'live_img'     => ['t' => 'Модерация изображений', 'pack' => 'живой сайт', 'kind' => 'step', 'screen' => 'mod_img', 'reg' => 'live_moderation',
                       'about' => 'Шаг модерации: проверка фото по 19 категориям.'],
    'live_plate'   => ['t' => 'Затирка номеров', 'pack' => 'живой сайт', 'kind' => 'step', 'screen' => 'mod_plate', 'reg' => 'live_moderation',
                       'about' => 'Шаг модерации: закрывает номера автомобилей на фото, пул ключей.'],
];

/** Памятка «Администрация» (шапка): КТО и ЧТО ДЕЛАЕТ — коротко, по-человечески, без списков запретов (решение Игоря 17.10: «не может» не показываем никому).
 *  Второй элемент пары оставлен пустым для совместимости формата [что делает, []]. Реальные права — VSDASH_CAN, VSDS_CAN (магазин/жалобы), VSBIZ_CAN (бизнес), VSDCH_* (переписка). */
const VSDASH_ROLE_T = ['owner' => 'Владелец', 'admin' => 'Администратор', 'accountant' => 'Бухгалтер', 'moderator' => 'Модератор',
                       'support' => 'Поддержка', 'editor' => 'Редактор', 'ads' => 'Реклама'];   // ОТВЕТЫ ИГОРЯ 18-10: роли «Безопасность» (security) больше нет — её права остались у Владельца
const VSDASH_ROLE_RIGHTS = [
    'owner'      => [['руководит ВикСейл, последнее слово во всём', 'деньги, цены, ключи и реквизиты', 'сотрудники, роли и состав «Администрации»', 'журнал действий и свои разделы'], []],
    'admin'      => [['ведёт сайт каждый день: объявления, отзывы, жалобы', 'боты, настройки сайта, справочники и контент', 'магазин: заказы, споры, товары', 'помогает команде и пользователям'], []],   // администраторов может быть несколько
    'accountant' => [['финансовый директор: деньги, касса, сверка, отчёты и акты', 'цены и тарифы — с кодом из письма и историей «было → стало»', 'ключи, реквизиты, банки, доставка и Манго — с кодом', 'отвечает по оплатам, возвратам, чекам и документам в «Переписке» и «Жалобах»', 'проверяет компании и выдаёт значок «Проверенная компания»', 'пароли сотрудников и центральный пароль входа', 'всё — с записью в журнал Владельца'], []],
    'moderator'  => [['следит за порядком: объявления, отзывы, жалобы', 'переписка по своим категориям', 'магазин: споры и товары на проверке'], []],
    'support'    => [['помогает пользователям: обращения, заказы, вопросы по сайту'], []],
    'editor'     => [['пишет и обновляет страницы, блог, помощь, прессу'], []],
    'ads'        => [['реклама: рекламный менеджер, нативная реклама, клики, соцсети, Яндекс'], []],
];
/** Памятка «Администрация»: развёрнутые функции по группам (сворачиваются; 17.10 — по просьбе Игоря). Сверено с меню 59 и правами в коде. */
const VSDASH_ROLE_GROUPS = [
    'owner' => [
        ['t' => 'Управление сайтом', 'i' => ['все разделы админки и любые действия в них', 'включение и выключение функций (выключатели разделов)', 'режим наладки: включить и выключить', 'этапы магазина и «правила изменены»', 'настройки сайта, СМС-уведомления, приложения']],
        ['t' => 'Деньги', 'i' => ['категория «Финансы»: сводка и выручка за день', 'платёжные системы, маршруты денег и реквизиты', 'цены и тарифы — история и откат', 'касса и чеки, ВикКойны, доходы рекламы, доставка, Манго', 'журнал финансовых действий и «Кто что делал»']],
        ['t' => 'Люди и доступ', 'i' => ['сотрудники, администраторы и роли, состав «Администрации»', 'пропуска администраторам и их сроки, допуск в «Финансы»', 'пароли сотрудников и центральный пароль входа', '«Кто сейчас в админке»: выгнать, поднять тревогу', 'автовыход по бездействию и ночной запрет']],
        ['t' => 'Безопасность', 'i' => ['журнал действий Владельца и его архив', 'бот «Где находится»', 'тревоги и бот-диспетчер', 'карантин изменений: заморозить или отменить', 'проверка файлов сайта и окно обновления', 'вход по коду, знакомые устройства, SMS о входе']],
        ['t' => 'Документы и закон', 'i' => ['правила, оферты и соглашения — новые редакции', 'согласия пользователей и выгрузки', 'хранилище дел проверок', 'пересылка дел в госорган', 'документы магазина и ранжирование']],
        ['t' => 'Боты и нейросети', 'i' => ['все боты и боты-модераторы', 'главный бот, ключи нейросетей и сервисов, журнал', 'автомодератор и словарь']],
        ['t' => 'Решения', 'i' => ['споры и возвраты, жалобы, отмена заказов', 'бизнес-кабинеты: проверка, значок, приостановка, подарки', 'значки собственника и компаний', 'VIP-клиенты и промокоды', 'объявления, отзывы, модерация']],
        ['t' => 'Рост и контент', 'i' => ['реклама и ОРД, аналитика, SEO, рассылки, соцсети', 'страницы, блог, помощь, игры, помощники Гарик и Ника']],
    ],
    'accountant' => [
        ['t' => 'Деньги', 'i' => ['«Финансы»: сводка, касса, сверка, отчёты и акты', 'клиенты, ВикКойны, ручные начисления', 'цены и тарифы — с кодом из письма, история «было → стало»']],
        ['t' => 'Ключи и реквизиты', 'i' => ['платёжные системы, банки, доставка, Манго — с кодом', 'карантин изменений: отменить или снять заморозку']],
        ['t' => 'Переписка и жалобы', 'i' => ['диалоги по деньгам: заметка, связь со спором, передача модератору', 'жалобы по заказам, оплате, доставке и мошенничеству — решение с пояснением', 'заказы магазина, споры и возвраты']],
        ['t' => 'Компании и промокоды', 'i' => ['проверка компаний, документы, проверка 1 ₽, значок «Проверенная компания»', 'письма компаниям по оплатам и документам', 'промокоды: отзыв начислений по мошенничеству']],
        ['t' => 'Люди и доступ', 'i' => ['пароли сотрудников и центральный пароль входа', 'заводит и отключает администраторов', 'пароль Владельца — только аварийно']],
        ['t' => 'Журнал', 'i' => ['каждое действие — в журнале Владельца', 'журнал действий сотрудников — только смотрит (без выгрузки и удаления)']],   // ОТВЕТЫ ИГОРЯ 18-10
    ],
];
/** Кто что может в API дашборда (действие → роли). Владелец может всё. */
const VSDASH_CAN = [
    'view'      => ['owner', 'admin', 'moderator', 'accountant', 'support', 'ads', 'editor'],   // ОТВЕТЫ ИГОРЯ 18-10: без роли security
    'clients'   => ['owner', 'accountant'],
    'modbots'   => ['owner', 'admin', 'moderator'],
    'modbots_w' => ['owner', 'admin'],
    'words_w'   => ['owner', 'admin', 'moderator'],
    'adclicks'  => ['owner', 'ads', 'accountant'],
    'staff'     => ['owner', 'accountant'],   // пароли/почты сотрудников, заведение/удаление администраторов; роли — только Владелец (проверка в API)
    'audit'     => ['owner', 'accountant'],   // ОТВЕТЫ ИГОРЯ 18-10: журнал действий — Владелец; Бухгалтер ТОЛЬКО СМОТРИТ (VSDASH_JOURNAL_RO); роли security нет
    'legacy'    => ['owner', 'admin', 'moderator', 'editor', 'support'],
    'legacy_w'  => ['owner', 'admin'],
    'shop'      => ['owner', 'admin', 'moderator', 'support'],
    'vip'       => ['owner', 'admin', 'accountant', 'moderator'],   // раздел «VIP-клиенты»: просмотр; дарить — настройка Владельца в разделе (17.10)
];
/** ОТВЕТЫ ИГОРЯ 18-10 (п. 44): эти роли журналы действий админки ТОЛЬКО СМОТРЯТ — выгрузка (CSV/XLSX/печать-выгрузка) и удаление/очистка журнала
 *  запрещены на сервере (admin-dash.php — проверка до switch), кнопок в интерфейсе нет. */
const VSDASH_JOURNAL_RO = ['accountant'];
/** НАЛАДКА (решение Игоря 17.10, вечер): «Виктору сейчас нужен весь доступ — он должен зайти везде, чтобы всё налаживать, — кроме моего кабинета
 *  Владельца (архивы и т.п.). Пароли я сделаю сам». Пока включён «Режим наладки» (vs_dash_settings.setup_mode = 1), Администратор видит и работает
 *  во ВСЕХ пунктах меню и действиях (VSDASH_CAN, VSDS_CAN, VSDD_CAN, VSBIZ_CAN, VSDP_CAN, VSBC_CAN; «Финансы» — с журналом), КРОМЕ ключей ниже:
 *  кабинет Владельца, журналы и архивы, «Кто что делал», хранилище дел проверок (64), пароли/роли/администраторы, «Безопасность входа»,
 *  вход по коду, «Посмотреть глазами роли»; и по закону — выгрузки персональных данных, новые редакции документов, этапы магазина, смена владельца компании.
 *  Пароли Администратор не меняет никогда (vsdCanCred — только Владелец и Бухгалтер). Наладку выключили — права как раньше (роли menu59.json и *_CAN). */
const VSDASH_SETUP_ADMIN_DENY = ['cabinet', 'owner_profile', 'owner_audit', 'owner_archive', 'fin_who', 'access', 'staff', 'team_edit', 'security', 'audit',
    'messages', 'chat_archive',   // 19.10: переписку Администратор не читает и в наладке
    'owner_vault', 'view_as', 'owner_req', 'social', 'mailings', 'export', 'edit', 'wd_freeze', 'mail_extra', 'stage', 'owner_change'];
/** «Посмотреть админку глазами роли» (только Владелец): сколько секунд длится просмотр без действий, потом — снова своя роль. */
const VSDASH_VIEWAS_TTL = 1800;
