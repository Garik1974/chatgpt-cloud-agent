<?php
/**
 * ВикСейл — пакет 46 «Цены и тарифы — редактор с историей» v1.0 (16.10.2026). Библиотека API раздела админки «Деньги → Цены и тарифы».
 *
 * ГЛАВНОЕ ПРАВИЛО: второго механизма цен НЕТ. Цены — как в ТЗ v7 1.2–1.4: config/tariffs_v7.php + vs_settings (ключ tariff.<путь>),
 *   читает их tariff() (касса 26, продвижение 02, VIP 34, фото/видео 43 …). Редактор ПИШЕТ ТУДА ЖЕ: vs_settings, журнал — vs_settings_audit
 *   (ТЗ v7 2.2, расширен sql/prices_install.sql), история повышений — vs_price_changes (ТЗ v7 1.4). Тарифы рекламы — их же таблицы
 *   vs_ad_tariffs / vs_ad_region_groups (пакеты 28/41), запись тем же способом, что в разделе «Реклама» (с копией vsAdsTariffBackup).
 * ИСТОРИЯ НЕ ПЕРЕПИСЫВАЕТСЯ: журнал только для добавления (триггеры БД + цепочка row_hash). «Вернуть эту версию» = новая запись.
 * ЗАКАЗЫ НЕ ПЕРЕСЧИТЫВАЮТСЯ: цена фиксируется в заказе (vs_orders.price_list_kop / price_final_kop, ТЗ v7 1.1); касса при расхождении
 *   с показанной суммой отвечает 409 PRICE_CHANGED (пакет 26, проверка 6.4). Автопродления по ТЗ v7 1.4 останавливает хук ТЗ (VSPRC_TZ_HOOK).
 * БЕЗОПАСНОСТЬ: только подготовленные запросы; имена таблиц/колонок — константы и белые списки; цену можно менять ТОЛЬКО из каталога
 *   (id сверяется с деревом, произвольный ключ записать нельзя); CSRF (vslInput); роли из vs_admin_roles; 2FA админки; крупное изменение —
 *   повтор пароля или код на e-mail; частота (vslRate); выгрузка XLSX — защита от формул; ошибки наружу — только код и общий текст.
 * Всё, что помечено «АДАПТЕР», сверить на этапе 0 протокола.
 */
declare(strict_types=1);
require_once __DIR__ . '/_prices_native.php';                                                    // ядро API (bootstrap, vslOk/vslErr/vslInput/vslRate, VslFail)
if (!defined('VSPRC_LIB_TARIFF')) define('VSPRC_LIB_TARIFF', $_SERVER['DOCUMENT_ROOT'] . '/lib/prices-tariff.php');   // АДАПТЕР: где лежит lib/prices-tariff.php
if (!function_exists('vsPrcTariffAll')) require_once VSPRC_LIB_TARIFF;

/* ======================= АДАПТЕР (этап 0) ======================= */
define('VSPRC_T_ADMINS', vsPrcNativeStaffTable());            // таблица сотрудников админки (для имени, e-mail и проверки пароля)
const VSPRC_C_ADM_NAME = 'name';
const VSPRC_C_ADM_MAIL = 'email';
const VSPRC_C_ADM_PASS = 'password_hash';
const VSPRC_O_PAID_AT  = 'paid_at';           // колонка «когда оплачен» в vs_orders (как VSACC_O_PAID_AT пакета 31)
const VSPRC_PAID_ST    = ['paid', 'active', 'scheduled', 'completed', 'expired', 'partially_refunded', 'refunded'];
const VSPRC_TZ_HOOK    = 'onPriceChanged';    // функция ТЗ v7 1.4 (остановить автопродления, опубликовать изменение). Нет — только журнал.
/* ================================================================ */

const VSPRC_GROUPS = [
    'placement' => 'Размещения', 'promo' => 'Продвижение', 'vip' => 'VIP и подписки', 'supporter' => 'ВикДруг', 'site_link' => 'Ссылка на сайт',
    'media' => 'Доп. фото и видео', 'ads' => 'Реклама и места', 'regions' => 'Регионы (реклама)', 'bank' => 'Комиссии банков и Кошелёк',
    'coins' => 'ВикКойны: подарки и лимиты', 'discounts' => 'Скидки', 'other' => 'Найдено в конфиге',
];
const VSPRC_ROLES = ['owner' => 'Владелец', 'accountant' => 'Бухгалтер', 'ads' => 'Реклама', 'admin' => 'Администратор', 'system' => 'Расписание'];
const VSPRC_KINDS = ['change' => 'Изменение', 'revert' => 'Возврат версии', 'schedule' => 'Запланировано', 'apply' => 'Вступило по расписанию',
                     'cancel' => 'Отмена запланированного', 'setting' => 'Настройка раздела', 'external' => 'Изменено в другом разделе'];
/** Слова для подписей ({1}, {2} … в шаблонах названий). Код без слова показывается как есть. */
const VSPRC_WORDS = [
    'basic' => 'обычные категории', 'auto' => 'авто и транспорт', 'new_listing' => 'новое объявление', 'no_contacts' => 'нет обращений', 'comeback' => 'возвращение после паузы', 'first_purchase' => 'первая покупка',
    'yookassa' => 'ЮKassa', 'card' => 'карта', 'sbp' => 'СБП', 'sberpay' => 'SberPay', 'tpay' => 'T-Pay', 'yoomoney' => 'ЮMoney',
    'pct' => 'процент', 'check_pct' => 'чек (процент)', 'vat_pct' => 'НДС с комиссии', 'fix_kop' => 'фикс за операцию', 'min_kop' => 'минимум за операцию',
    'on_register' => 'подтверждение телефона или e-mail', 'on_first_listing' => 'первое объявление', 'day' => 'сутки', 'week' => 'неделя', 'month' => '30 дней', 'cpm' => '1000 показов',
    'ru' => 'вся Россия', 'image' => 'картинка', 'anim' => 'анимация', 'html5' => 'HTML5', 'video' => 'видео', 'native' => 'нативный', 'text' => 'текст',
];
/**
 * КАТАЛОГ ЦЕН. p — путь в tariff() ('*' — любой ключ уровня, '**' — любые глубже); leaf — фильтр по пути; u — единица
 * (rub — рубли в конфиге, kop — копейки, pct, coins, days, int, k — коэффициент, auto — по имени); blob — цена внутри одной записи vs_settings
 * (как accountant.fees пакета 31); drv — raw (свой ключ vs_settings), ad_tariff, ad_region; imp — оценка влияния (pt — product_type заказа,
 * code — product_code, like — по началу кода; src — источник ВикКойнов; fee — комиссия); worse — в какую сторону изменение хуже для людей;
 * notice — за сколько дней предупреждать при ухудшении (289-ФЗ: бизнесу 15 дней; программа VIP — 30). Первое совпадение пути — его.
 * Пути сверить с config/tariffs_v7.php на этапе 0 (вкладка «Настройки» показывает, чего не нашлось).
 */
const VSPRC_SPEC = [
    ['g' => 'coins', 'p' => 'bonuses.start_period.ttl.*', 'u' => 'days', 't' => 'Стартовый период: срок {1}', 'w' => 'Пакет 50: только для новых начислений', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
    ['g' => 'coins', 'p' => 'useful_actions.monthly_cap', 'u' => 'coins', 't' => 'Полезные действия: максимум в месяц', 'w' => 'Действующий лимит полезных действий', 'worse' => 'down', 'notice' => 15],
    ['g' => 'coins', 'p' => 'social.reward_amount', 'u' => 'coins', 't' => 'ВикКойны за привязку соцсети', 'w' => 'Действующее начисление пакета 40', 'worse' => 'down', 'notice' => 15],
    ['g' => 'media', 'p' => 'promo.video_plus1.price', 'u' => 'rub', 't' => 'Видео к объявлению: +1 место', 'w' => 'Форма подачи и «Мои объявления»: платные места для видео (пакет 43)', 'imp' => ['pt' => ['promo'], 'code' => 'video_plus1']],
    ['g' => 'media', 'p' => 'promo.video_plus2.price', 'u' => 'rub', 't' => 'Видео к объявлению: +2 места', 'w' => 'Форма подачи и «Мои объявления»: платные места для видео (пакет 43)', 'imp' => ['pt' => ['promo'], 'code' => 'video_plus2']],
    ['g' => 'media', 'p' => 'photo_packs.packs.*.price', 'u' => 'rub', 't' => 'Фото: пакет {1} шт.', 'w' => 'Форма подачи: фото сверх бесплатных (пакет 43)', 'imp' => ['pt' => ['extra_photos'], 'code' => 'pack:{1}']],
    ['g' => 'media', 'p' => 'photo_packs.packs.*.coins', 'u' => 'coins', 't' => 'Фото: подарок за пакет {1} шт.', 'w' => 'ВикКойны в подарок к пакету фото (пакет 43)', 'worse' => 'down'],
    ['g' => 'media', 'p' => 'listing_media.photo_unit_price', 'u' => 'rub', 't' => 'Фото: цена одного (база «обычной цены»)', 'w' => 'От неё считается выгода пакетов фото'],
    ['g' => 'media', 'p' => 'photos.free', 'u' => 'int', 't' => 'Фото бесплатно в объявлении', 'w' => 'Форма подачи', 'worse' => 'down', 'min' => 1, 'max' => 50],
    ['g' => 'placement', 'p' => 'placement_single.prices.*', 'u' => 'rub', 't' => 'Разовое размещение: группа «{1}»', 'w' => 'Касса: размещение сверх бесплатного лимита (ТЗ v7 3.3)', 'imp' => ['pt' => ['placement_single'], 'code' => 'single:{1}']],
    ['g' => 'placement', 'p' => 'placement_packs.prices.*.*', 'u' => 'rub', 't' => 'Пакет размещений «{1}»: {2} шт.', 'w' => 'Касса: пакеты размещений для бизнеса', 'imp' => ['pt' => ['placement_pack'], 'code' => '{1}:{2}'], 'notice' => 15],
    ['g' => 'placement', 'p' => 'placement_single.days', 'u' => 'days', 't' => 'Срок разового размещения', 'w' => 'Касса и «Мои объявления»', 'worse' => 'down', 'min' => 1, 'max' => 365],
    ['g' => 'promo', 'p' => 'promo.*.*', 'leaf' => '/price/', 'u' => 'rub', 't' => '{title}', 'w' => 'Касса и «Продвижение»: услуга «{title}»', 'imp' => ['pt' => ['promo'], 'code' => '{1}', 'like' => true]],
    ['g' => 'promo', 'p' => 'promo.*.*.*', 'leaf' => '/price/', 'u' => 'rub', 't' => '{title}: {3}', 'w' => 'Касса и «Продвижение»', 'imp' => ['pt' => ['promo'], 'code' => '{1}', 'like' => true]],
    ['g' => 'promo', 'p' => 'promo_packages.*.price', 'u' => 'rub', 't' => 'Пакет «{title}»', 'w' => 'Касса и «Продвижение»: пакеты услуг', 'imp' => ['pt' => ['promo_package'], 'code' => '{1}', 'like' => true]],
    ['g' => 'vip', 'p' => 'vip.plans.*.*', 'leaf' => '/price/', 'u' => 'rub', 't' => 'VIP-статус «{title}»', 'w' => 'Касса: VIP-статус (ТЗ v7 3.5)', 'imp' => ['pt' => ['vip'], 'code' => 'vip.{1}']],
    ['g' => 'vip', 'p' => 'subscriptions.tiers.*.*', 'leaf' => '/price/', 'u' => 'rub', 't' => 'Подписка «{title}», 30 дней', 'w' => 'Касса: подписки «Бизнес» (ТЗ v7 3.6). Ухудшение — не раньше чем через 15 дней (289-ФЗ)', 'imp' => ['pt' => ['subscription'], 'code' => 'sub.{1}'], 'notice' => 15],
    ['g' => 'vip', 'p' => 'subscriptions.promo_half_price.price', 'u' => 'rub', 't' => 'Первая «Расширенная» по акции', 'w' => 'Касса: акционная цена первого месяца', 'notice' => 15],
    /* Бесплатный старт для бизнеса (17.10, пакет 52/6): параметры акции. Выключатель и даты — в админке 59, не здесь. */
    ['g' => 'vip', 'p' => 'biz_free.thanks.coins', 'u' => 'coins', 't' => 'Бесплатный старт: ВикКойны «спасибо первым»', 'w' => 'Начисление в день конца старта (учёт ТЗ v7, источник biz_free_thanks)', 'worse' => 'down', 'notice' => 15, 'max' => 5000, 'imp' => ['src' => 'biz_free_thanks']],
    ['g' => 'vip', 'p' => 'biz_free.thanks.ttl_days', 'u' => 'days', 't' => 'Бесплатный старт: срок ВикКойнов «спасибо»', 'w' => 'Сгорание ВикКойнов «спасибо первым»', 'worse' => 'down', 'notice' => 15, 'min' => 14, 'max' => 365],
    ['g' => 'vip', 'p' => 'biz_free.thanks.max_companies', 'u' => 'int', 't' => 'Бесплатный старт: «спасибо» — не больше компаний', 'w' => 'Потолок получателей ВикКойнов «спасибо первым»', 'worse' => 'down', 'max' => 100000],
    ['g' => 'vip', 'p' => 'biz_free.price_lock_days', 'u' => 'days', 't' => 'Бесплатный старт: «Цена первых» держится', 'w' => 'Касса: цена подписки участника старта не растёт столько дней', 'worse' => 'down', 'notice' => 15, 'min' => 0, 'max' => 730],
    ['g' => 'vip', 'p' => 'biz_free.price_lock_pay_window_days', 'u' => 'days', 't' => 'Бесплатный старт: окно для «Цены первых»', 'w' => 'Касса: оформить подписку после старта не позже стольких дней', 'worse' => 'down', 'notice' => 15, 'min' => 0, 'max' => 120],
    ['g' => 'vip', 'p' => 'biz_free.soft_landing_days', 'u' => 'days', 't' => 'Бесплатный старт: мягкая посадка', 'w' => 'Сколько дней после старта лишнее сверх «Базовой» работает как было', 'worse' => 'down', 'notice' => 15, 'min' => 0, 'max' => 60],
    ['g' => 'vip', 'p' => 'biz_free.newyear.coins', 'u' => 'coins', 't' => 'Бесплатный старт: новогодние ВикКойны', 'w' => 'Новогодний подарок компаниям в старте (выключатель в админке 59), источник biz_free_newyear', 'worse' => 'down', 'max' => 1000, 'imp' => ['src' => 'biz_free_newyear']],
    ['g' => 'vip', 'p' => 'biz_free.newyear.ttl_days', 'u' => 'days', 't' => 'Бесплатный старт: срок новогодних ВикКойнов', 'w' => 'Сгорание новогодних ВикКойнов', 'worse' => 'down', 'min' => 7, 'max' => 120],
    ['g' => 'vip', 'p' => 'biz_free.newyear.bumps', 'u' => 'int', 't' => 'Бесплатный старт: поднятий «Новогодней витрины»', 'w' => 'Бесплатные поднятия к новогоднему подарку', 'worse' => 'down', 'max' => 10],
    ['g' => 'vip', 'p' => 'vip_program.discount_pct', 'u' => 'pct', 't' => 'VIP-клиенты: скидка на услуги', 'w' => 'Касса: price_rule «vip» (пакет 34)', 'worse' => 'down', 'notice' => 30, 'max' => 90],
    ['g' => 'vip', 'p' => 'vip_program.coin_cap_pct', 'u' => 'pct', 't' => 'VIP-клиенты: ВикКойнами не больше', 'w' => 'Касса: доля ВикКойнов в VIP-заказе (пакет 34)', 'worse' => 'down', 'notice' => 30, 'max' => 50],
    ['g' => 'vip', 'p' => 'vip_program.min_money_rub', 'u' => 'rub', 't' => 'VIP-клиенты: минимум деньгами в заказе', 'w' => 'Касса (пакет 34)', 'worse' => 'up', 'notice' => 30],
    ['g' => 'vip', 'p' => 'vip_program.discount_cap_rub', 'u' => 'rub', 't' => 'VIP-клиенты: потолок скидки в месяц', 'w' => 'Касса (пакет 34)', 'worse' => 'down', 'notice' => 30],
    ['g' => 'vip', 'p' => 'vip_program.monthly_coins', 'u' => 'coins', 't' => 'VIP-клиенты: ВикКойнов в месяц', 'w' => 'Ежемесячное начисление (пакет 34)', 'worse' => 'down', 'notice' => 30, 'imp' => ['src' => 'vip_monthly']],
    ['g' => 'supporter', 'drv' => 'raw', 'p' => 'support_goal_rub', 'u' => 'rub', 't' => 'ВикДруг: цель сбора', 'w' => 'Полоса сбора на /support/ (настройка пакета ВикДруг)'],
    ['g' => 'supporter', 'p' => 'supporter.**', 'leaf' => '/(price|amount|rub|sum)/', 'u' => 'rub', 't' => 'ВикДруг: {path}', 'w' => 'Страница /support/ и касса (product_type supporter)', 'imp' => ['pt' => ['supporter']]],
    ['g' => 'site_link', 'p' => 'site_link.price_month', 'u' => 'rub', 't' => 'Ссылка на сайт: 30 дней', 'w' => 'Касса: «Ссылка на сайт» в карточке компании (пакет 19). Только деньги', 'imp' => ['pt' => ['site_link']], 'notice' => 15],
    ['g' => 'site_link', 'p' => 'site_link.erid_fee', 'u' => 'rub', 't' => 'Получение erid через ВикСейл', 'w' => 'Касса: доплата, если erid получает ВикСейл'],
    ['g' => 'ads', 'drv' => 'ad_tariff'],
    ['g' => 'regions', 'drv' => 'ad_region'],
    ['g' => 'bank', 'p' => 'accountant.fees.*.*.*', 'blob' => 'accountant.fees', 'leaf' => '/(pct|_kop)$/', 'u' => 'auto', 't' => 'Комиссия {1}, {2}: {3}', 'w' => 'Бухгалтер: комиссия в сводке и сверке (пакет 31)', 'imp' => ['fee' => true]],
    ['g' => 'bank', 'p' => 'wallet.min_topup', 'u' => 'rub', 't' => 'Кошелёк: минимальное пополнение', 'w' => 'Касса: пополнение Кошелька', 'worse' => 'up'],
    ['g' => 'bank', 'p' => 'pay.topup_max_rub', 'u' => 'rub', 't' => 'Кошелёк: максимальное пополнение', 'w' => 'Касса: пополнение Кошелька', 'worse' => 'down'],
    ['g' => 'coins', 'p' => 'bonuses.newcomer.*.amount', 'u' => 'coins', 't' => 'Новичку: {1}', 'w' => 'Подарок новичку (ТЗ v7 3.1.3)', 'worse' => 'down', 'imp' => ['src' => 'welcome_{1}']],
    ['g' => 'coins', 'p' => 'bonuses.newcomer.*.ttl_days', 'u' => 'days', 't' => 'Новичку: {1} — срок действия', 'w' => 'Подарок новичку (пакет 50: только для новых начислений)', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'bonuses.referral.invitee_on_register.ttl_days', 'u' => 'days', 't' => 'По промокоду друга — срок действия', 'w' => 'Новичку по промокоду (пакеты 47, 50)', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'bonuses.referral.inviter.ttl_days', 'u' => 'days', 't' => 'За друга — срок действия', 'w' => 'Пригласившему (пакеты 47, 50)', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'useful_actions.ttl_days', 'u' => 'days', 't' => 'Полезные действия — срок действия', 'w' => 'Объявления с фото, профиль, быстрые ответы (ТЗ v7 3.15)', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'social.reward_ttl_days', 'u' => 'days', 't' => 'Привязка ВКонтакте и Telegram — срок действия', 'w' => 'Пакет 40', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'vip_program.coins_ttl_days', 'u' => 'days', 't' => 'VIP-клиенты: срок ежемесячных ВикКойнов', 'w' => 'Пакет 34', 'worse' => 'down', 'notice' => 30, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'wallet.topup_bonus_days', 'u' => 'days', 't' => 'За пополнение — срок действия', 'w' => 'Касса: ВикКойны за пополнение Кошелька', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'listing_media.photo_coins_days', 'u' => 'days', 't' => 'Подарок к пакету фото — срок действия', 'w' => 'Пакет 43', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'bonuses.default_days', 'u' => 'days', 't' => 'Если срок не указан', 'w' => 'Акции, подарок к оплате (пакет 26)', 'worse' => 'down', 'notice' => 15, 'min' => 1, 'max' => 365],
        ['g' => 'coins', 'p' => 'bonuses.expiry.notice_days.*', 'u' => 'days', 't' => 'Напоминание о сроке №{1}: за сколько дней', 'w' => 'Пакет 50: 0 — первое (7), 1 — второе (1)', 'min' => 1, 'max' => 60],
        ['g' => 'coins', 'p' => 'bonuses.expiry.banner_days', 'u' => 'days', 't' => 'Плашка «скоро закончат действие»: за сколько дней', 'w' => 'Пакет 50', 'min' => 1, 'max' => 30],
        ['g' => 'coins', 'p' => 'bonuses.expiry.min_amount', 'u' => 'coins', 't' => 'Не напоминать о сумме меньше', 'w' => 'Пакет 50', 'min' => 1, 'max' => 1000],
        ['g' => 'coins', 'p' => 'bonuses.expiry.restore_min_days', 'u' => 'days', 't' => 'Вернувшиеся после отказа: не меньше, дней', 'w' => 'Пакет 50 (0 — исходный срок)', 'worse' => 'down', 'min' => 0, 'max' => 90],
        ['g' => 'coins', 'p' => 'bonuses.expiry.cap', 'u' => 'coins', 't' => 'Потолок подарочных ВикКойнов на человека', 'w' => 'Пакет 50 (работает при включённом выключателе)', 'worse' => 'down', 'notice' => 15, 'min' => 100, 'max' => 100000],
        ['g' => 'coins', 'p' => 'bonuses.start_period.ttl.*', 'u' => 'days', 't' => 'Стартовый период: срок «{1}»', 'w' => 'Пакет 50: новые начисления в даты периода', 'min' => 1, 'max' => 365],
    ['g' => 'coins', 'p' => 'bonuses.referral.inviter.amount', 'u' => 'coins', 't' => 'За друга — пригласившему', 'w' => 'Пригласить друга (ТЗ v7 3.11)', 'worse' => 'down', 'imp' => ['src' => 'referral_inviter']],
    ['g' => 'coins', 'p' => 'bonuses.referral.invitee_on_register.amount', 'u' => 'coins', 't' => 'Новичку по промокоду — всего сразу', 'w' => 'Промокод друга (пакет 47, набор Б): вместе с подарком новичку; доплата = эта сумма − подарок новичку', 'worse' => 'down', 'imp' => ['src' => 'referral_invitee']],   // 17.10: было invitee_extra (+200 после объявления, теперь 0)
    ['g' => 'coins', 'p' => 'bonuses.referral.monthly_cap', 'u' => 'int', 't' => 'Приглашения: не больше в месяц', 'w' => 'Пригласить друга', 'worse' => 'down', 'max' => 1000],
    ['g' => 'coins', 'p' => 'bonuses.max_pay_pct', 'u' => 'pct', 't' => 'Оплата ВикКойнами: не больше', 'w' => 'Касса: доля цены, которую можно оплатить ВикКойнами', 'worse' => 'down', 'max' => 100],
    ['g' => 'coins', 'p' => 'useful_actions.**', 'leaf' => '/(amount|coins)/', 'u' => 'coins', 't' => 'Полезные действия: {path}', 'w' => 'Начисления за полезные действия (ТЗ v7 3.15)', 'worse' => 'down', 'imp' => ['src' => 'useful_action']],
    ['g' => 'coins', 'p' => 'wallet.topup_bonus_tiers.**', 'u' => 'int', 't' => 'Подарок за пополнение: {path}', 'w' => 'Касса: ВикКойны за пополнение Кошелька', 'imp' => ['src' => 'topup']],
    ['g' => 'coins', 'p' => 'accountant.manual_coins_max', 'u' => 'coins', 't' => 'Ручное начисление: не больше за раз', 'w' => 'Бухгалтер → ВикКойны (пакет 31)'],
    ['g' => 'coins', 'p' => 'accountant.manual_coins_day_max', 'u' => 'coins', 't' => 'Ручное начисление: не больше в день', 'w' => 'Бухгалтер → ВикКойны (пакет 31)'],
    ['g' => 'coins', 'p' => 'accountant.manual_coins_user_month', 'u' => 'coins', 't' => 'Ручное начисление: одному человеку в месяц', 'w' => 'Бухгалтер → ВикКойны (пакет 31)'],
    ['g' => 'coins', 'p' => 'accountant.manual_coins_confirm_over', 'u' => 'coins', 't' => 'Ручное начисление: второе подтверждение от', 'w' => 'Бухгалтер → ВикКойны (пакет 31)'],
    ['g' => 'discounts', 'p' => 'promo_discounts.rules.*.pct', 'u' => 'pct', 't' => 'Скидка по правилу «{1}»', 'w' => 'Касса: скидки на продвижение (пакет 02)', 'worse' => 'down', 'max' => 60],
    ['g' => 'discounts', 'p' => 'promo_discounts.min_pct', 'u' => 'pct', 't' => 'Скидки: наименьшая', 'w' => 'Пакет 02', 'max' => 60],
    ['g' => 'discounts', 'p' => 'promo_discounts.max_pct', 'u' => 'pct', 't' => 'Скидки: наибольшая', 'w' => 'Пакет 02 (выше 60 % нельзя)', 'max' => 60],
    ['g' => 'discounts', 'p' => 'promo_discounts.budget_month_share', 'u' => 'pct', 't' => 'Бюджет подаренных скидок: доля выручки', 'w' => 'Пакет 02', 'max' => 100],
    ['g' => 'discounts', 'p' => 'promo_discounts.budget_month_rub', 'u' => 'rub', 't' => 'Бюджет подаренных скидок: рублей в месяц', 'w' => 'Пакет 02 (0 — по доле)'],
    ['g' => 'discounts', 'p' => 'promo_discounts.min_money_rub', 'u' => 'rub', 't' => 'Скидки: минимум деньгами', 'w' => 'Пакет 02', 'worse' => 'up'],
    ['g' => 'discounts', 'p' => 'promo_discounts.max_personal_per_user_30d', 'u' => 'int', 't' => 'Персональных скидок одному продавцу за 30 дней', 'w' => 'Пакет 02', 'max' => 20],
];
/** Ветки конфига, которые НЕ цены (не показывать в «Найдено в конфиге»). */
const VSPRC_SKIP = ['flags.', 'vip_program.model.', 'brand.', 'content.', 'legal_versions.', 'contact.', 'social.', 'site.', 'ai.', 'lk_stats.', 'antifraud.', 'accountant.', 'vip_clients.', 'ads.', 'prices.'];
const VSPRC_AD_COLS = ['day' => 'day_kop', 'week' => 'week_kop', 'month' => 'month_kop', 'cpm' => 'cpm_kop'];

if (!function_exists('vsPrcAdmin')) {

    /* ======================= доступ ======================= */
    function vsPrcCfg(string $k, $def = null) { return tariff('prices.' . $k, $def); }
    /** Сотрудник: вход + 2FA + роль из vs_admin_roles. Владелец «по умолчанию» — только при первом запуске (как в пакете 31). */
    function vsPrcAdmin(): array { return vsPrcNativeActor(); }
    function vsPrcCan(string $p): bool {
        $r = vsPrcAdmin()['role'];
        switch ($p) {
            case 'view':     return in_array($r, ['owner', 'accountant', 'ads', 'admin'], true);
            case 'edit':     return $r === 'owner' || $r === 'accountant';   // 17.10 (решение Игоря): Бухгалтер меняет цены как Владелец — всегда с кодом из письма (vsPrcDo), история и журнал Владельца
            case 'export':   return in_array($r, ['owner', 'accountant'], true);
            case 'settings': return $r === 'owner';
        }
        return false;
    }
    function vsPrcNeed(string $p): void { if (!vsPrcCan($p)) vslErr(403, 'FORBIDDEN', $p === 'edit' ? 'Менять цены могут Владелец и Бухгалтер' : 'Нет прав на это действие'); }
    /** Какие группы видит роль: «Реклама» — только рекламу и регионы. */
    function vsPrcGroupsFor(string $role): array { return $role === 'ads' ? ['ads', 'regions'] : array_keys(VSPRC_GROUPS); }

    /* ======================= числа и единицы (без float в деньгах) ======================= */
    function vsPrcMul(string $u): int { return ['rub' => 100, 'kop' => 100, 'pct' => 100, 'k' => 1000][$u] ?? 1; }
    /** Десятичная строка × множитель, округление half-up. '2.8' × 100 = 280. */
    function vsPrcDecMul(string $s, int $mul): int {
        $neg = $s !== '' && $s[0] === '-'; if ($neg) $s = substr($s, 1);
        [$i, $f] = array_pad(explode('.', $s, 2), 2, '');
        $d = strlen((string)$mul) - 1;
        $f = str_pad($f, $d + 1, '0');
        $n = (int)$i * $mul + ($d > 0 ? (int)substr($f, 0, $d) : 0) + ((int)$f[$d] >= 5 ? 1 : 0);
        return $neg ? -$n : $n;
    }
    function vsPrcNumeric($v): bool { return !is_bool($v) && (is_int($v) || is_float($v) || (is_string($v) && preg_match('/^-?\d{1,12}(?:[.,]\d{1,6})?$/', trim($v)))); }
    /** Значение конфига → целое во внутренних единицах (рубли → копейки, проценты → сотые доли, коэффициент → тысячные). */
    function vsPrcToN(string $u, $v): ?int {
        if (!vsPrcNumeric($v)) return null;
        $s = is_string($v) ? str_replace(',', '.', trim($v)) : (is_int($v) ? (string)$v : rtrim(rtrim(sprintf('%.6F', $v), '0'), '.'));
        return vsPrcDecMul($s, $u === 'kop' ? 1 : vsPrcMul($u));
    }
    /** Целое → десятичная строка в единицах человека ('2.8', '1250', '1.15'). Для kop — рубли. */
    function vsPrcPlain(string $u, int $n): string {
        $m = vsPrcMul($u); if ($m === 1) return (string)$n;
        $d = strlen((string)$m) - 1; $a = abs($n);
        $s = intdiv($a, $m) . '.' . str_pad((string)($a % $m), $d, '0', STR_PAD_LEFT);
        $s = rtrim(rtrim($s, '0'), '.');
        return ($n < 0 ? '-' : '') . $s;
    }
    function vsPrcFmt(string $u, ?int $n): string {
        if ($n === null) return '—';
        $p = vsPrcPlain($u, $n); $parts = explode('.', $p);
        $int = ($n < 0 ? '-' : '') . number_format(abs((int)$parts[0]), 0, ',', ' ') . (isset($parts[1]) ? ',' . (in_array($u, ['rub', 'kop'], true) ? str_pad($parts[1], 2, '0') : $parts[1]) : '');
        switch ($u) {
            case 'rub': case 'kop': return $int . ' ₽';
            case 'pct': return $int . ' %';
            case 'k': return '×' . $int;
            case 'coins': return $int . ' ' . vsPrcPl($n, 'ВикКойн', 'ВикКойна', 'ВикКойнов');
            case 'days': return $int . ' ' . vsPrcPl($n, 'день', 'дня', 'дней');
        }
        return $int;
    }
    function vsPrcSigned(string $u, int $n): string { return ($n > 0 ? '+' : '') . vsPrcFmt($u, $n); }
    function vsPrcPl(int $n, string $a, string $b, string $c): string { $n = abs($n) % 100; $m = $n % 10; return ($n > 10 && $n < 20) ? $c : ($m === 1 ? $a : (($m > 1 && $m < 5) ? $b : $c)); }
    function vsPrcUnitTxt(string $u): string { return ['rub' => '₽', 'kop' => '₽', 'pct' => '%', 'coins' => 'ВикКойнов', 'days' => 'дней', 'k' => 'коэффициент', 'int' => 'шт.'][$u] ?? ''; }
    /** Значение для записи — в том же виде, в каком оно было в конфиге (строка '2.8' остаётся строкой, рубли — рублями, kop — копейками). */
    function vsPrcStoreVal(array $it, int $n) {
        $u = $it['u'];
        if (($it['fmt'] ?? '') === 'str') return vsPrcPlain($u, $n);
        if ($u === 'kop' || vsPrcMul($u) === 1) return $n;
        $m = vsPrcMul($u);
        return $n % $m === 0 ? intdiv($n, $m) : (float)vsPrcPlain($u, $n);
    }
    function vsPrcBounds(array $it): array {
        $u = $it['u'];
        $def = ['rub' => [0, 1000000000], 'kop' => [0, 1000000000], 'pct' => [0, 10000], 'coins' => [0, 100000], 'days' => [1, 3650], 'k' => [500, 3000], 'int' => [0, 1000000]][$u] ?? [0, 1000000];
        if (isset($it['min'])) $def[0] = (int)vsPrcToN($u === 'kop' ? 'rub' : $u, $it['min']);
        if (isset($it['max'])) $def[1] = (int)vsPrcToN($u === 'kop' ? 'rub' : $u, $it['max']);
        return $def;
    }
    /** Ввод человека («1 250,50») → целое. Проверка типа, длины, диапазона — на сервере. */
    function vsPrcParseIn(array $it, $raw): int {
        $s = is_int($raw) ? (string)$raw : (is_string($raw) ? str_replace([' ', "\u{00A0}", ','], ['', '', '.'], trim($raw)) : '');
        $u = $it['u']; $dec = ['rub' => 2, 'kop' => 2, 'pct' => 2, 'k' => 3][$u] ?? 0;
        $re = $dec > 0 ? '/^\d{1,9}(?:\.\d{1,' . $dec . '})?$/' : '/^\d{1,9}$/';
        if (strlen($s) > 14 || !preg_match($re, $s)) vslErr(422, 'BAD_VALUE', $dec > 0 ? 'Введите число, например 1250 или 2,8' : 'Введите целое число');
        $n = vsPrcDecMul($s, vsPrcMul($u));
        [$min, $max] = vsPrcBounds($it);
        if ($n < $min || $n > $max) vslErr(422, 'OUT_OF_RANGE', 'Допустимо от ' . vsPrcFmt($u, $min) . ' до ' . vsPrcFmt($u, $max), ['min' => vsPrcPlain($u, $min), 'max' => vsPrcPlain($u, $max)]);
        return $n;
    }
    function vsPrcGuessUnit(string $path): string {
        if (preg_match('/_kop$/', $path)) return 'kop';
        if (preg_match('/(pct|percent)/', $path)) return 'pct';
        if (preg_match('/^(bonuses|useful_actions)\.|coins/', $path)) return 'coins';
        if (preg_match('/(price|_rub$|fee)/', $path)) return 'rub';
        if (preg_match('/days/', $path)) return 'days';
        return 'int';
    }

    /* ======================= каталог ======================= */
    function vsPrcSegOk(string $k): bool { return (bool)preg_match('/^[A-Za-z0-9_\-]{1,40}$/', $k); }
    /** Развернуть шаблон пути по дереву конфига: [[путь, захваты[], значение], …]. */
    function vsPrcExpand(array $cfg, string $pat): array {
        $out = [];
        $walk = function ($node, array $segs, array $path, array $caps) use (&$walk, &$out): void {
            if (!$segs) { $out[] = [implode('.', $path), $caps, $node]; return; }
            $s = array_shift($segs);
            if ($s === '**') {
                if (!is_array($node)) { if ($path) $out[] = [implode('.', $path), $caps, $node]; return; }
                foreach ($node as $k => $v) { $k = (string)$k; if (vsPrcSegOk($k)) $walk($v, is_array($v) ? ['**'] : [], array_merge($path, [$k]), $caps); }
                return;
            }
            if (!is_array($node)) return;
            if ($s === '*') { foreach ($node as $k => $v) { $k = (string)$k; if (vsPrcSegOk($k)) $walk($v, $segs, array_merge($path, [$k]), array_merge($caps, [$k])); } return; }
            if (array_key_exists($s, $node)) $walk($node[$s], $segs, array_merge($path, [$s]), $caps);
        };
        $walk($cfg, explode('.', $pat), [], []);
        return $out;
    }
    function vsPrcWord(string $c): string { return VSPRC_WORDS[$c] ?? $c; }
    function vsPrcTitle(string $tpl, string $path, array $caps): string {
        if ($tpl === '') return $path;
        $segs = explode('.', $path);
        if (str_contains($tpl, '{title}')) {
            $t = null;
            for ($i = count($segs) - 1; $i >= max(1, count($segs) - 3) && !(is_string($t) && $t !== ''); $i--) $t = tariff(implode('.', array_slice($segs, 0, $i)) . '.title', null);
            $tpl = str_replace('{title}', is_string($t) && $t !== '' ? mb_substr($t, 0, 80) : vsPrcWord((string)($caps[0] ?? end($segs))), $tpl);
        }
        $tpl = str_replace('{path}', $path, $tpl);
        foreach ($caps as $i => $c) $tpl = str_replace('{' . ($i + 1) . '}', vsPrcWord((string)$c), $tpl);
        return $tpl;
    }
    function vsPrcImpSpec(?array $imp, array $caps): ?array {
        if (!$imp) return null;
        foreach (['code', 'src'] as $k) if (isset($imp[$k])) foreach ($caps as $i => $c) $imp[$k] = str_replace('{' . ($i + 1) . '}', (string)$c, $imp[$k]);
        return $imp;
    }
    function vsPrcMk(array $sp, string $id, string $path, array $caps, $v, string $drv): array {
        $u = ($sp['u'] ?? 'auto') === 'auto' ? vsPrcGuessUnit($path) : $sp['u'];
        $nativeConflict = false;
        if (in_array($drv, ['cfg', 'blob'], true)) {
            $contract = vsPrcNativeTariffContract($path);
            $nativeConflict = $contract['ambiguous'] || !$contract['found'];
            $v = $nativeConflict ? null : $contract['value'];
        }
        return ['native_conflict' => $nativeConflict, 'id' => $id, 'g' => $sp['g'], 'path' => $path, 'drv' => $drv, 'blob' => $sp['blob'] ?? null, 'u' => $u, 'ref' => $sp['ref'] ?? null,
                't' => mb_substr(vsPrcTitle($sp['t'] ?? '', $path, $caps), 0, 150), 'w' => mb_substr(vsPrcTitle($sp['w'] ?? '', $path, $caps), 0, 200),
                'n' => vsPrcToN($u, $v), 'fmt' => is_string($v) ? 'str' : 'num', 'imp' => vsPrcImpSpec($sp['imp'] ?? null, $caps),
                'notice' => (int)($sp['notice'] ?? 0), 'worse' => $sp['worse'] ?? (in_array($u, ['rub', 'kop'], true) ? 'up' : ''),
                'min' => $sp['min'] ?? null, 'max' => $sp['max'] ?? null, 'guess' => !empty($sp['guess'])];
    }
    /** Дерево всех цен: из конфига (с правками vs_settings), из таблиц рекламы. Только отсюда можно что-то менять. */
    function vsPrcCatalog(bool $reset = false): array {
        static $cat = null;
        if ($reset) { $cat = null; return []; }
        if ($cat !== null) return $cat;
        $cfg = vsPrcTariffAll(); $items = []; $claimed = []; $missing = [];
        foreach (VSPRC_SPEC as $sp) {
            $drv = $sp['drv'] ?? 'cfg';
            if ($drv === 'ad_tariff') { foreach (vsPrcAdTariffItems($sp) as $it) $items[$it['id']] = $it; continue; }
            if ($drv === 'ad_region') { foreach (vsPrcAdRegionItems($sp) as $it) $items[$it['id']] = $it; continue; }
            if ($drv === 'raw') {
                $v = vsPrcRawGet($sp['p']);
                if ($v === null) { $missing[] = $sp['p']; continue; }
                $items['raw:' . $sp['p']] = vsPrcMk($sp, 'raw:' . $sp['p'], $sp['p'], [], $v, 'raw'); continue;
            }
            $hits = vsPrcExpand($cfg, $sp['p']); $found = false;
            foreach ($hits as [$path, $caps, $v]) {
                if (isset($claimed[$path]) || !vsPrcNumeric($v)) continue;
                if (isset($sp['leaf']) && !preg_match($sp['leaf'], $path)) continue;
                $claimed[$path] = 1; $found = true;
                $items['cfg:' . $path] = vsPrcMk($sp, 'cfg:' . $path, $path, $caps, $v, isset($sp['blob']) ? 'blob' : 'cfg');
            }
            if (!$found && !str_contains($sp['p'], '*')) $missing[] = $sp['p'];
        }
        foreach (vsPrcExpand($cfg, '**') as [$path, , $v]) {                                          // всё ценовое, что не описано, — не теряем
            if (isset($claimed[$path]) || !vsPrcNumeric($v) || strlen($path) > 120) continue;
            foreach (VSPRC_SKIP as $sk) if (strncmp($path, $sk, strlen($sk)) === 0) continue 2;
            if (!preg_match('/(^|[._])(price|prices|rub|kop|amount|fee|pct|coins)([._]|$)/', $path)) continue;
            $claimed[$path] = 1;
            $items['cfg:' . $path] = vsPrcMk(['g' => 'other', 'u' => 'auto', 't' => '', 'w' => 'Описания нет — уточнить у программиста, где действует', 'guess' => true], 'cfg:' . $path, $path, [], $v, 'cfg');
        }
        return $cat = ['items' => $items, 'missing' => $missing];
    }
    function vsPrcItem(string $id): ?array {
        if (!preg_match('/^(cfg|raw|ad|reg):[A-Za-z0-9_.\-]{1,140}$/', $id)) return null;
        return vsPrcCatalog()['items'][$id] ?? null;
    }
    function vsPrcRawGet(string $k) {
        try { $st = db()->prepare('SELECT v FROM vs_settings WHERE k = ?'); $st->execute([$k]); $v = $st->fetchColumn(); }
        catch (Throwable $e) { error_log('vsprc raw: ' . get_class($e)); return null; }
        return $v === false ? null : json_decode((string)$v, true);
    }
    function vsPrcTableOk(string $t): bool {
        static $c = [];
        if (isset($c[$t])) return $c[$t];
        try { $st = db()->prepare('SELECT 1 FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ?'); $st->execute([$t]); return $c[$t] = (bool)$st->fetchColumn(); }
        catch (Throwable $e) { return $c[$t] = false; }
    }
    function vsPrcAdTariffItems(array $sp): array {
        if (!vsPrcTableOk('vs_ad_tariffs')) return [];
        $names = [];
        if (vsPrcTableOk('vs_ad_places')) foreach (db()->query('SELECT code, name FROM vs_ad_places')->fetchAll(PDO::FETCH_NUM) as $r) $names[(string)$r[0]] = (string)$r[1];
        $out = [];
        foreach (db()->query('SELECT place_code, region_group, format, day_kop, week_kop, month_kop, cpm_kop, is_active FROM vs_ad_tariffs ORDER BY place_code, region_group, format')->fetchAll(PDO::FETCH_ASSOC) as $r) {
            if (!vsPrcSegOk((string)$r['place_code']) || !vsPrcSegOk((string)$r['region_group']) || !vsPrcSegOk((string)$r['format'])) continue;
            foreach (VSPRC_AD_COLS as $c => $col) {
                if ($r[$col] === null) continue;
                $path = $r['place_code'] . '.' . $r['region_group'] . '.' . $r['format'] . '.' . $c;
                $t = ($names[$r['place_code']] ?? $r['place_code']) . ' · ' . vsPrcWord((string)$r['region_group']) . ' · ' . vsPrcWord((string)$r['format']) . ': ' . vsPrcWord($c);
                $out[] = vsPrcMk(['g' => 'ads', 'u' => 'kop', 't' => $t, 'w' => 'Медиапланер и заявки на рекламу (пакеты 28/41)' . ((int)$r['is_active'] ? '' : ' · тариф выключен'),
                                  'ref' => [(string)$r['place_code'], (string)$r['region_group'], (string)$r['format'], $c]], 'ad:' . $path, $path, [], (int)$r[$col], 'ad_tariff');
            }
        }
        return $out;
    }
    function vsPrcAdRegionItems(array $sp): array {
        if (!vsPrcTableOk('vs_ad_region_groups')) return [];
        $out = [];
        foreach (db()->query('SELECT code, name, k_region FROM vs_ad_region_groups ORDER BY code')->fetchAll(PDO::FETCH_ASSOC) as $r) {
            if (!vsPrcSegOk((string)$r['code'])) continue;
            $out[] = vsPrcMk(['g' => 'regions', 'u' => 'k', 't' => 'Коэффициент: ' . $r['name'], 'w' => 'Медиапланер: цена рекламы в регионе = цена «вся Россия» × коэффициент', 'min' => '0.5', 'max' => '3',
                              'ref' => [(string)$r['code']], 'worse' => 'up'], 'reg:' . $r['code'], (string)$r['code'], [], (string)$r['k_region'], 'ad_region');
        }
        return $out;
    }

    /* ======================= ключи журнала и чтение текущего значения ======================= */
    function vsPrcAuditKey(array $it): string {
        switch ($it['drv']) {
            case 'raw': return $it['path'];
            case 'ad_tariff': return 'ads.tariff.' . $it['path'];
            case 'ad_region': return 'ads.region.' . $it['path'];
        }
        return 'tariff.' . $it['path'];
    }
    /** Ключ для vs_price_changes (как ждёт пакет 02: 'promo.xl', 'promo_packages.start'). */
    function vsPrcPriceKey(array $it): string { return in_array($it['drv'], ['cfg', 'blob', 'raw'], true) ? (preg_replace('/\.price$/', '', $it['path']) ?? $it['path']) : vsPrcAuditKey($it); }
    /** Текущее значение (то, что сейчас берёт касса). $lock — внутри транзакции записи (строка блокируется). */
    function vsPrcReadN(array $it, bool $lock): ?int {
        $fu = $lock ? ' FOR UPDATE' : '';
        switch ($it['drv']) {
            case 'ad_tariff':
                [$pl, $rg, $fm, $c] = $it['ref']; $col = VSPRC_AD_COLS[$c] ?? null; if (!$col) return null;
                $st = db()->prepare("SELECT $col FROM vs_ad_tariffs WHERE place_code = ? AND region_group = ? AND format = ?" . $fu); $st->execute([$pl, $rg, $fm]);
                $v = $st->fetchColumn(); return $v === false || $v === null ? null : (int)$v;
            case 'ad_region':
                $st = db()->prepare('SELECT k_region FROM vs_ad_region_groups WHERE code = ?' . $fu); $st->execute([$it['ref'][0]]);
                $v = $st->fetchColumn(); return $v === false ? null : vsPrcToN('k', (string)$v);
            case 'raw':
                $st = db()->prepare('SELECT v FROM vs_settings WHERE k = ?' . $fu); $st->execute([$it['path']]);
                $v = $st->fetchColumn(); return $v === false ? null : vsPrcToN($it['u'], json_decode((string)$v, true));
        }
        $contract = vsPrcNativeTariffContract($it['path'], $lock);
        if ($contract['ambiguous'] || !$contract['found']) throw new VslFail(409, 'AMBIGUOUS_TARIFF', [], 'У этой настройки несколько источников. Изменение временно недоступно; нужна сверка настроек.');
        return vsPrcToN($it['u'], $contract['value']);
    }
    function vsPrcSettingPut(string $k, $v, int $adminId): void {
        db()->prepare('INSERT INTO vs_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')
            ->execute([$k, json_encode($v, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRESERVE_ZERO_FRACTION | JSON_THROW_ON_ERROR), $adminId ?: null]);
    }
    /** Записать новое значение туда, откуда его читает сайт. Только внутри DB::transaction. */
    function vsPrcWrite(array $it, int $n, int $adminId): void {
        $v = vsPrcStoreVal($it, $n);
        switch ($it['drv']) {
            case 'cfg':
            case 'blob': vsPrcNativeTariffWrite($it['path'], $v, $adminId); return;
            case 'raw': vsPrcSettingPut($it['path'], $v, $adminId); return;
            case 'ad_tariff':
                [$pl, $rg, $fm, $c] = $it['ref']; $col = VSPRC_AD_COLS[$c] ?? null; if (!$col) throw new VslFail(422, 'BAD_ITEM');
                if (function_exists('vsAdsTariffBackup')) vsAdsTariffBackup('Перед изменением (Цены и тарифы)', $adminId);   // копия всех тарифов, как в разделе «Реклама»
                db()->prepare("UPDATE vs_ad_tariffs SET $col = ?, updated_by = ?, updated_at = UTC_TIMESTAMP() WHERE place_code = ? AND region_group = ? AND format = ?")->execute([$n, $adminId ?: null, $pl, $rg, $fm]);
                return;
            case 'ad_region':
                if (function_exists('vsAdsTariffBackup')) vsAdsTariffBackup('Перед изменением (Цены и тарифы)', $adminId);
                db()->prepare('UPDATE vs_ad_region_groups SET k_region = ?, updated_by = ?, updated_at = UTC_TIMESTAMP() WHERE code = ?')->execute([vsPrcPlain('k', $n), $adminId ?: null, $it['ref'][0]]);
                return;
        }
        throw new VslFail(422, 'BAD_ITEM');
    }

    /* ======================= журнал (только добавление, цепочка хэшей) ======================= */
    function vsPrcCanon($v) {
        if (!is_array($v)) return $v;
        $assoc = array_keys($v) !== range(0, count($v) - 1);
        if ($assoc) ksort($v, SORT_STRING);
        foreach ($v as $k => $x) $v[$k] = vsPrcCanon($x);
        return $v;
    }
    /** Хэш записи. Значения JSON приводятся к одному виду (БД может переставить ключи) — проверка совпадёт и после чтения из БД. */
    function vsPrcHash(array $r, string $prev): string {
        $j = fn($x) => $x === null ? null : vsPrcCanon(is_string($x) ? json_decode($x, true) : $x);
        $i = fn($x) => $x === null || $x === '' ? null : (int)$x;
        $s = fn($x) => $x === null ? null : (string)$x;
        return hash('sha256', $prev . "\n" . json_encode([$s($r['k']), $j($r['old_v']), $j($r['new_v']), $i($r['admin_id']), $s($r['created_at']), $s($r['item_id']),
            $s($r['kind']), $i($r['ver']), $s($r['reason']), $s($r['effective_at']), $i($r['closes_id']), $i($r['revert_of'])], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRESERVE_ZERO_FRACTION));
    }
    /** Добавить запись в vs_settings_audit. Вызывать под vsPrcLocked() и в транзакции. */
    function vsPrcJournal(array $r): int {
        $r += ['old_v' => null, 'new_v' => null, 'admin_id' => null, 'item_id' => null, 'grp' => null, 'ver' => null, 'kind' => null, 'unit' => null, 'title_snap' => null,
               'reason' => null, 'effective_at' => null, 'closes_id' => null, 'revert_of' => null, 'role' => null, 'reauth' => null];
        $enc = fn($v) => $v === null ? null : json_encode($v, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRESERVE_ZERO_FRACTION | JSON_THROW_ON_ERROR);
        $r['old_v'] = $enc($r['old_v']); $r['new_v'] = $enc($r['new_v']);
        $r['created_at'] = gmdate('Y-m-d H:i:s');
        $prev = (string)(db()->query('SELECT row_hash FROM vs_settings_audit WHERE row_hash IS NOT NULL ORDER BY id DESC LIMIT 1')->fetchColumn() ?: '');
        $hash = vsPrcHash($r, $prev);
        $ip = PHP_SAPI === 'cli' ? null : (@inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '')) ?: null);
        db()->prepare('INSERT INTO vs_settings_audit (k, old_v, new_v, admin_id, created_at, item_id, grp, ver, kind, unit, title_snap, reason, effective_at, closes_id, revert_of, role, ip, reauth, prev_hash, row_hash)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
            ->execute([mb_substr((string)$r['k'], 0, 190), $r['old_v'], $r['new_v'], $r['admin_id'], $r['created_at'], $r['item_id'], $r['grp'], $r['ver'], $r['kind'], $r['unit'],
                       $r['title_snap'] !== null ? mb_substr((string)$r['title_snap'], 0, 160) : null, $r['reason'] !== null ? mb_substr((string)$r['reason'], 0, 500) : null,
                       $r['effective_at'], $r['closes_id'], $r['revert_of'], $r['role'], $ip, $r['reauth'], $prev !== '' ? $prev : null, $hash]);
        return (int)db()->lastInsertId();
    }
    /** Один писатель журнала за раз (порядок цепочки и номеров версий). */
    function vsPrcLocked(callable $fn) {
        $got = (int)db()->query("SELECT GET_LOCK('vs_prc_journal', 10)")->fetchColumn();
        if ($got !== 1) vslErr(503, 'BUSY', 'Журнал занят, попробуйте через минуту');
        try { return $fn(); } finally { db()->query("SELECT RELEASE_LOCK('vs_prc_journal')"); }
    }
    function vsPrcNextVer(string $itemId): int {
        $st = db()->prepare('SELECT COALESCE(MAX(ver), 0) + 1 FROM vs_settings_audit WHERE item_id = ?'); $st->execute([$itemId]);
        return (int)$st->fetchColumn();
    }
    /** История повышений для «честной зачёркнутой цены» (пакет 02) и публикации изменений (ТЗ v7 1.4). АДАПТЕР: колонки vs_price_changes. */
    function vsPrcPriceChangeRow(array $it, ?int $old, int $new): void {
        if (!in_array($it['u'], ['rub', 'kop'], true) || $old === null) return;
        // Verified live metadata: service_code VARCHAR(64), not reference item_key.
        // Keep the original consumer key mapping; never truncate two keys to one.
        $serviceCode = vsPrcPriceKey($it);
        if (preg_match('/\A[A-Za-z0-9_.:-]{1,64}\z/D', $serviceCode) !== 1) vslErr(409, 'PRICE_SERVICE_CODE', 'Ключ цены не поддерживается действующей историей цен');
        if (!db()->inTransaction()) throw new RuntimeException('PRICE_HISTORY_TRANSACTION_REQUIRED');
        // A failed history append must roll back the price and journal in the same transaction.
        db()->prepare('INSERT INTO vs_price_changes (service_code, old_kop, new_kop, effective_at) VALUES (?, ?, ?, UTC_TIMESTAMP())')->execute([$serviceCode, $old, $new]);
    }
    /** После записи: кэш цен — сразу; хук ТЗ v7 1.4 (автопродления, публикация). Ошибки хука не отменяют изменение — в журнал сервера. */
    function vsPrcAfter(array $it, ?int $old, int $new): void {
        vsPrcTariffReset(); vsPrcCatalog(true);
        try {
            if (function_exists('tariffCacheReset')) tariffCacheReset();
            $hook = VSPRC_TZ_HOOK;
            if (in_array($it['u'], ['rub', 'kop'], true) && function_exists($hook)) $hook(vsPrcPriceKey($it), (int)$old, $new);
        } catch (Throwable $e) { error_log('vsprc after: ' . get_class($e) . ' ' . $e->getMessage()); }
    }

    /* ======================= правила изменения ======================= */
    function vsPrcIsBig(array $it, ?int $o, int $n): bool {
        if ($o === null) return true;
        $pct = max(1, (int)vsPrcCfg('big_pct', 30)); $rub = max(1, (int)vsPrcCfg('big_rub', 1000)); $d = abs($n - $o);
        if ($o === 0) { if ($n !== 0) return true; }
        elseif ($d * 100 > $pct * abs($o)) return true;
        if (in_array($it['u'], ['rub', 'kop'], true) && $d >= $rub * 100) return true;
        if ($it['u'] === 'coins' && $d >= $rub) return true;
        return false;
    }
    function vsPrcWorse(array $it, ?int $o, int $n): bool { return $o !== null && (($it['worse'] === 'up' && $n > $o) || ($it['worse'] === 'down' && $n < $o)); }
    /** Ухудшение условий с обязательным сроком предупреждения → самая ранняя дата (UTC) или null. */
    function vsPrcMinAt(array $it, ?int $o, int $n): ?DateTimeImmutable {
        if ($it['notice'] <= 0 || !vsPrcWorse($it, $o, $n)) return null;
        return (new DateTimeImmutable('now', new DateTimeZone('UTC')))->modify('+' . $it['notice'] . ' days');
    }
    function vsPrcPending(string $itemId): ?array {
        $st = db()->prepare("SELECT s.* FROM vs_settings_audit s WHERE s.kind = 'schedule' AND s.item_id = ? AND NOT EXISTS (SELECT 1 FROM vs_settings_audit x WHERE x.closes_id = s.id) ORDER BY s.id DESC LIMIT 1");
        $st->execute([$itemId]); $r = $st->fetch(PDO::FETCH_ASSOC);
        return $r ?: null;
    }
    /** «Сейчас» или дата МСК 'Y-m-d H:i' → UTC 'Y-m-d H:i:s'. */
    function vsPrcAtUtc(string $when, $at): ?string {
        if ($when === 'now') return null;
        if ($when !== 'at' || !is_string($at) || !preg_match('/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}$/', $at)) vslErr(422, 'BAD_DATE', 'Укажите дату и время вступления');
        $d = DateTimeImmutable::createFromFormat('Y-m-d H:i', str_replace('T', ' ', $at), new DateTimeZone('Europe/Moscow'));
        if (!$d) vslErr(422, 'BAD_DATE', 'Укажите дату и время вступления');
        $u = $d->setTimezone(new DateTimeZone('UTC')); $now = new DateTimeImmutable('now', new DateTimeZone('UTC'));
        if ($u < $now->modify('+5 minutes')) vslErr(422, 'BAD_DATE', 'Дата вступления — не раньше чем через 5 минут');
        if ($u > $now->modify('+366 days')) vslErr(422, 'BAD_DATE', 'Запланировать можно не дальше чем на год');
        return $u->format('Y-m-d H:i:s');
    }
    function vsPrcFp(string $id, int $n, string $when, ?string $atUtc): string { return hash('sha256', $id . '|' . $n . '|' . $when . '|' . ($atUtc ?? '') . '|' . session_id()); }
    function vsPrcMaskEmail(string $e): string { if (!str_contains($e, '@')) return ''; [$a, $b] = explode('@', $e, 2); return mb_substr($a, 0, 2) . '•••@' . $b; }
    function vsPrcCheckPassword(int $id, string $pw): bool { return vsPrcNativePassword($id, $pw); }
    function vsPrcMail(string $to, string $subj, string $text): void { vsPrcNativeMail($to, $subj, $text); }
    /** Код на e-mail для крупного изменения: 6 цифр, 10 минут, 5 попыток, привязан к этому изменению. */
    function vsPrcSendCode(array $me, string $fp): string {
        vslRate('prc_code', $me['id'], 3, 600);
        if (!preg_match('/^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$/', $me['email'])) vslErr(409, 'NO_EMAIL', 'У вашей учётной записи нет e-mail — подтвердите паролем');
        $code = sprintf('%06d', random_int(0, 999999));
        $_SESSION['vsprc_code'] = ['h' => hash_hmac('sha256', $code, $fp), 'fp' => $fp, 'until' => time() + 600, 'tries' => 0];
        vsPrcMail($me['email'], 'ВикСейл: код подтверждения изменения цены', "Код: $code\nДействует 10 минут.\nЕсли вы не меняли цены в админке — смените пароль и сообщите Владельцу.");
        return vsPrcMaskEmail($me['email']);
    }
    /** Второе подтверждение. Нет данных → 428 (окно покажет пароль / код). Возвращает способ для журнала. */
    function vsPrcReauth(array $me, string $fp, $ra): string {
        $ra = is_array($ra) ? $ra : [];
        $m = (string)($ra['method'] ?? '');
        $acc = $me['role'] === 'accountant';   // Бухгалтер — только кодом из письма (закон Игоря 17.10)
        if ($m === '') vslErr(428, 'REAUTH', $acc ? 'Подтвердите изменение кодом из письма' : 'Крупное изменение — подтвердите паролем или кодом из письма', ['methods' => $acc ? ['email'] : ['password', 'email'], 'email' => vsPrcMaskEmail($me['email'])]);
        if ($acc && $m !== 'email') vslErr(403, 'EMAIL_ONLY', 'Бухгалтер подтверждает изменение цены только кодом из письма');
        vslRate('prc_reauth', $me['id'], 5, 900);
        if ($m === 'password') {
            $pw = is_string($ra['password'] ?? null) ? $ra['password'] : '';
            if ($pw === '' || strlen($pw) > 200 || !vsPrcCheckPassword($me['id'], $pw)) { vsPrcSecLog($me, 'reauth_fail'); vslErr(403, 'REAUTH_BAD', 'Пароль не подошёл'); }
            return 'password';
        }
        if ($m === 'email') {
            $c = $_SESSION['vsprc_code'] ?? null; $code = preg_replace('/\D/', '', (string)($ra['code'] ?? '')) ?? '';
            if (!is_array($c) || !hash_equals((string)$c['fp'], $fp) || (int)$c['until'] < time()) vslErr(403, 'CODE_EXPIRED', 'Код устарел или выдан для другого изменения — запросите новый');
            $_SESSION['vsprc_code']['tries'] = (int)$c['tries'] + 1;
            if ((int)$c['tries'] >= 5) { unset($_SESSION['vsprc_code']); vslErr(429, 'RATE_LIMIT'); }
            if (strlen($code) !== 6 || !hash_equals((string)$c['h'], hash_hmac('sha256', $code, $fp))) { vsPrcSecLog($me, 'reauth_fail'); vslErr(403, 'REAUTH_BAD', 'Код не подошёл'); }
            unset($_SESSION['vsprc_code']);
            return 'email';
        }
        vslErr(422, 'BAD_METHOD');
        return '';
    }
    function vsPrcSecLog(array $me, string $what): void { error_log('vsprc security: ' . $what . ' admin=' . $me['id']); }

    /* ======================= изменить / вернуть / запланировать ======================= */
    /**
     * Главное действие. $kind: change | revert. $when: now | at. $expect — значение, которое человек видел (защита от одновременной правки).
     * Цена меняется ТОЛЬКО для новых заказов: созданные заказы хранят свою цену (ТЗ v7 1.1), их никто не пересчитывает.
     */
    function vsPrcDo(array $me, array $it, int $newN, string $reason, string $kind, string $when, ?string $atUtc, ?int $expect, int $revertOf, $reauth): array {
        vsPrcNeed('edit');
        vsPrcNativeBeforePriceWrite($it, $when);
        if (!in_array($it['g'], vsPrcGroupsFor($me['role']), true)) vslErr(403, 'FORBIDDEN');
        if (mb_strlen($reason) < 5) vslErr(422, 'REASON', 'Напишите причину — хотя бы несколько слов');
        $cur = vsPrcReadN($it, false);
        if ($expect !== null && $cur !== $expect) vslErr(409, 'CHANGED', 'Цену только что изменили — откройте окно заново', ['current' => vsPrcFmt($it['u'], $cur)]);
        if ($cur === $newN) vslErr(422, 'SAME', 'Новое значение совпадает с текущим');
        $minAt = vsPrcMinAt($it, $cur, $newN);
        if ($minAt && ($atUtc === null || $atUtc < $minAt->format('Y-m-d H:i:s')))
            vslErr(422, 'NOTICE', 'Это ухудшение условий: по правилам о нём предупреждают за ' . $it['notice'] . ' ' . vsPrcPl($it['notice'], 'день', 'дня', 'дней') . '. Запланируйте не раньше ' . vsPrcMskTxt($minAt->format('Y-m-d H:i:s')),
                   ['min_at' => $minAt->setTimezone(new DateTimeZone('Europe/Moscow'))->format('Y-m-d\TH:i')]);
        $p = vsPrcPending($it['id']);
        if ($p) vslErr(409, 'SCHEDULE_EXISTS', 'Уже запланировано изменение на ' . vsPrcMskTxt((string)$p['effective_at']) . '. Сначала отмените его во вкладке «Запланировано»');
        $method = ($me['role'] === 'accountant' || vsPrcIsBig($it, $cur, $newN)) ? vsPrcReauth($me, vsPrcFp($it['id'], $newN, $when, $atUtc), $reauth) : null;
        $res = vsPrcLocked(function () use ($me, $it, $newN, $reason, $kind, $when, $atUtc, $expect, $revertOf, $method) {
            return DB::transaction(function () use ($me, $it, $newN, $reason, $kind, $when, $atUtc, $expect, $revertOf, $method) {
                $old = vsPrcReadN($it, true);
                if ($expect !== null && $old !== $expect) throw new VslFail(409, 'CHANGED', [], 'Цену только что изменили — откройте окно заново');
                $row = ['k' => vsPrcAuditKey($it), 'old_v' => $old === null ? null : vsPrcStoreVal($it, $old), 'new_v' => vsPrcStoreVal($it, $newN), 'admin_id' => $me['id'],
                        'item_id' => $it['id'], 'grp' => $it['g'], 'unit' => $it['u'], 'title_snap' => $it['t'], 'reason' => $reason, 'role' => $me['role'], 'reauth' => $method,
                        'revert_of' => $revertOf ?: null];
                if ($when === 'now') {
                    vsPrcWrite($it, $newN, $me['id']);
                    $id = vsPrcJournal($row + ['kind' => $kind, 'ver' => vsPrcNextVer($it['id']), 'effective_at' => gmdate('Y-m-d H:i:s')]);
                    vsPrcPriceChangeRow($it, $old, $newN);
                } else {
                    $id = vsPrcJournal($row + ['kind' => 'schedule', 'effective_at' => $atUtc]);
                }
                return ['id' => $id, 'old' => $old];
            });
        });
        if ($when === 'now') vsPrcAfter($it, $res['old'], $newN);
        if (function_exists('vsdFinChange') && function_exists('vsdAdmin')) {   // журнал Владельца (пакет 59, «Финансы»): каждое изменение Бухгалтера/Владельца, было → стало
            try { vsdFinChange(vsdAdmin(), 'prices', ($kind === 'revert' ? 'Возврат цены: ' : 'Цена: ') . $it['t'] . ($when === 'now' ? '' : ' (с ' . vsPrcMskTxt((string)$atUtc) . ')'),
                  ['было' => vsPrcFmt($it['u'], $res['old'])], ['стало' => vsPrcFmt($it['u'], $newN), 'причина' => mb_substr($reason, 0, 200)]); }
            catch (Throwable $e) { error_log('vsprc oa: ' . get_class($e)); }
        }
        return ['ok' => true, 'id' => $res['id'], 'scheduled' => $when !== 'now', 'value' => vsPrcFmt($it['u'], $when === 'now' ? $newN : $res['old']),
                'at' => $atUtc ? vsPrcMskTxt($atUtc) : null];
    }
    /** Отменить запланированное (с причиной). Запись «schedule» остаётся, рядом — запись «cancel». */
    function vsPrcCancel(array $me, int $sid, string $reason): array {
        vsPrcNeed('edit');
        if (mb_strlen($reason) < 5) vslErr(422, 'REASON', 'Напишите причину отмены');
        $st = db()->prepare("SELECT * FROM vs_settings_audit WHERE id = ? AND kind = 'schedule'"); $st->execute([$sid]); $s = $st->fetch(PDO::FETCH_ASSOC);
        if (!$s) vslErr(404, 'NOT_FOUND');
        if (!in_array((string)$s['grp'], vsPrcGroupsFor($me['role']), true)) vslErr(403, 'FORBIDDEN');
        vsPrcLocked(function () use ($me, $s, $reason) {
            DB::transaction(function () use ($me, $s, $reason) {
                $c = db()->prepare('SELECT 1 FROM vs_settings_audit WHERE closes_id = ?'); $c->execute([(int)$s['id']]);
                if ($c->fetchColumn()) throw new VslFail(409, 'ALREADY_CLOSED', [], 'Это изменение уже вступило или отменено');
                vsPrcJournal(['k' => $s['k'], 'old_v' => json_decode((string)$s['new_v'], true), 'new_v' => null, 'admin_id' => $me['id'], 'item_id' => $s['item_id'], 'grp' => $s['grp'],
                              'kind' => 'cancel', 'unit' => $s['unit'], 'title_snap' => $s['title_snap'], 'reason' => $reason, 'closes_id' => (int)$s['id'], 'role' => $me['role']]);
            });
        });
        vsPrcNativeAudit('Отмена запланированной цены', ['schedule_id' => $sid], ['cancelled' => true, 'reason' => $reason]);
        return ['ok' => true];
    }
    /** Применить наступившие запланированные цены (cron каждую минуту + при открытии раздела). Возвращает число применённых. */
    function vsPrcApplyDue(int $limit = 50): int {
        $st = db()->prepare("SELECT s.* FROM vs_settings_audit s WHERE s.kind = 'schedule' AND s.effective_at <= UTC_TIMESTAMP()
                             AND NOT EXISTS (SELECT 1 FROM vs_settings_audit x WHERE x.closes_id = s.id) ORDER BY s.effective_at, s.id LIMIT " . max(1, min(200, $limit)));
        $st->execute(); $done = 0;
        foreach ($st->fetchAll(PDO::FETCH_ASSOC) as $s) {
            $it = vsPrcItem((string)$s['item_id']);
            $newN = $it ? vsPrcToN($it['u'], json_decode((string)$s['new_v'], true)) : null;
            $res = vsPrcLocked(function () use ($s, $it, $newN) {
                return DB::transaction(function () use ($s, $it, $newN) {
                    $c = db()->prepare('SELECT 1 FROM vs_settings_audit WHERE closes_id = ?'); $c->execute([(int)$s['id']]);
                    if ($c->fetchColumn()) return null;
                    $base = ['k' => $s['k'], 'admin_id' => $s['admin_id'], 'item_id' => $s['item_id'], 'grp' => $s['grp'], 'unit' => $s['unit'], 'title_snap' => $s['title_snap'],
                             'closes_id' => (int)$s['id'], 'role' => 'system', 'revert_of' => $s['revert_of']];
                    if (!$it || $newN === null) {
                        vsPrcJournal($base + ['kind' => 'cancel', 'old_v' => json_decode((string)$s['new_v'], true), 'reason' => 'Не вступило: цена не найдена в каталоге (проверьте конфиг)']);
                        return null;
                    }
                    $old = vsPrcReadN($it, true);
                    vsPrcWrite($it, $newN, (int)$s['admin_id']);
                    vsPrcJournal($base + ['kind' => 'apply', 'ver' => vsPrcNextVer($it['id']), 'old_v' => $old === null ? null : vsPrcStoreVal($it, $old), 'new_v' => vsPrcStoreVal($it, $newN),
                                          'reason' => mb_substr('По расписанию: ' . (string)$s['reason'], 0, 500), 'effective_at' => gmdate('Y-m-d H:i:s')]);
                    vsPrcPriceChangeRow($it, $old, $newN);
                    return $old;
                });
            });
            if ($it && $newN !== null && ($res !== null || vsPrcReadN($it, false) === $newN)) { vsPrcAfter($it, $res, $newN); $done++; }
        }
        return $done;
    }
    /** Переключатель «Бухгалтер может менять цены» (только Владелец, всегда со вторым подтверждением). */
    function vsPrcSetFlag(array $me, bool $on, string $reason, $reauth): array {
        vslErr(410, 'GONE', 'Переключатель снят 17.10: Бухгалтер меняет цены всегда — с кодом из письма, историей «было → стало» и записью в журнал Владельца');
        vsPrcNeed('settings');
        if (mb_strlen($reason) < 5) vslErr(422, 'REASON', 'Напишите причину');
        $method = vsPrcReauth($me, vsPrcFp('flag:prices.accountant_edit', $on ? 1 : 0, 'now', null), $reauth);
        $old = vslOn('prices.accountant_edit');
        vsPrcLocked(function () use ($me, $on, $old, $reason, $method) {
            DB::transaction(function () use ($me, $on, $old, $reason, $method) {
                vsPrcSettingPut('tariff.flags.prices.accountant_edit', $on, $me['id']);
                vsPrcJournal(['k' => 'tariff.flags.prices.accountant_edit', 'old_v' => $old, 'new_v' => $on, 'admin_id' => $me['id'], 'item_id' => 'flag:prices.accountant_edit', 'grp' => 'settings',
                              'kind' => 'setting', 'title_snap' => 'Бухгалтер может менять цены', 'reason' => $reason, 'role' => $me['role'], 'reauth' => $method, 'effective_at' => gmdate('Y-m-d H:i:s')]);
            });
        });
        vsPrcTariffReset();
        if (function_exists('tariffCacheReset')) tariffCacheReset();
        return ['ok' => true, 'on' => $on];
    }

    /* ======================= чтение: история, лента, проверка ======================= */
    function vsPrcMskTxt(?string $utc): ?string { return $utc ? vslMsk($utc, 'd.m.Y H:i') : null; }
    function vsPrcAdminNames(array $ids): array {
        $ids = array_values(array_unique(array_filter(array_map('intval', $ids)))); if (!$ids) return [];
        $out = [];
        try {
            $st = db()->prepare('SELECT id, ' . VSPRC_C_ADM_NAME . ' FROM ' . VSPRC_T_ADMINS . ' WHERE id IN (' . implode(',', array_fill(0, count($ids), '?')) . ')'); $st->execute($ids);
            foreach ($st->fetchAll(PDO::FETCH_NUM) as $r) $out[(int)$r[0]] = mb_substr((string)$r[1], 0, 60);
        } catch (Throwable $e) { error_log('vsprc names: ' . get_class($e)); }
        return $out;
    }
    /** Значение из JSON журнала → текст (с учётом единицы и, для записей других разделов, пути внутри записи). */
    function vsPrcValTxt(?string $json, ?string $unit, string $sub = ''): array {
        if ($json === null) return ['txt' => '—', 'n' => null];
        $v = json_decode($json, true);
        if ($sub !== '') $v = is_array($v) ? vsPrcPath($v, $sub) : null;
        if ($unit && vsPrcNumeric($v)) { $n = vsPrcToN($unit, $v); return ['txt' => vsPrcFmt($unit, $n), 'n' => $n]; }
        if (is_bool($v)) return ['txt' => $v ? 'включено' : 'выключено', 'n' => null];
        $s = is_scalar($v) ? (string)$v : json_encode($v, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        return ['txt' => mb_substr((string)$s, 0, 120), 'n' => null];
    }
    function vsPrcRowOut(array $r, array $names, ?array $it = null, array $closed = []): array {
        $kind = (string)($r['kind'] ?? ''); if ($kind === '') $kind = 'external';
        $sub = '';
        if ($it && (string)$r['item_id'] !== $it['id']) { $ak = vsPrcAuditKey($it); if (str_starts_with($ak, $r['k'] . '.')) $sub = substr($ak, strlen($r['k']) + 1); }
        $unit = $r['unit'] ?: ($it['u'] ?? null);
        $o = vsPrcValTxt($r['old_v'], $unit, $sub); $n = vsPrcValTxt($r['new_v'], $unit, $sub);
        $who = (int)$r['admin_id'];
        $out = ['id' => (int)$r['id'], 'ver' => $r['ver'] !== null ? (int)$r['ver'] : null, 'kind' => $kind, 'kind_txt' => VSPRC_KINDS[$kind] ?? $kind,
                'title' => (string)($r['title_snap'] ?: $r['k']), 'item' => (string)($r['item_id'] ?? ''), 'grp' => (string)($r['grp'] ?? ''),
                'at' => vsPrcMskTxt((string)$r['created_at']), 'eff' => vsPrcMskTxt($r['effective_at'] ?? null), 'who' => $who ? ($names[$who] ?? 'Сотрудник №' . $who) : 'Система',
                'role' => VSPRC_ROLES[(string)($r['role'] ?? '')] ?? '', 'old' => $o['txt'], 'new' => $n['txt'], 'new_n' => $n['n'], 'reason' => (string)($r['reason'] ?? ''),
                'reauth' => $r['reauth'] ? ($r['reauth'] === 'password' ? 'пароль' : 'код из письма') : '', 'revert_of' => $r['revert_of'] !== null ? (int)$r['revert_of'] : null];
        if ($kind === 'schedule') $out['state'] = $closed[(int)$r['id']] ?? 'pending';
        return $out;
    }
    function vsPrcParentKeys(string $k): array { $p = explode('.', $k); $o = []; for ($i = count($p); $i >= 2; $i--) $o[] = implode('.', array_slice($p, 0, $i)); return $o; }
    function vsPrcClosedMap(array $ids): array {
        if (!$ids) return [];
        $st = db()->prepare('SELECT closes_id, kind FROM vs_settings_audit WHERE closes_id IN (' . implode(',', array_fill(0, count($ids), '?')) . ')'); $st->execute(array_values($ids));
        $m = []; foreach ($st->fetchAll(PDO::FETCH_NUM) as $r) $m[(int)$r[0]] = $r[1] === 'apply' ? 'applied' : 'cancelled';
        return $m;
    }
    function vsPrcHistory(array $it, int $limit = 200): array {
        $keys = vsPrcParentKeys(vsPrcAuditKey($it));
        $st = db()->prepare('SELECT * FROM vs_settings_audit WHERE item_id = ? OR (item_id IS NULL AND k IN (' . implode(',', array_fill(0, count($keys), '?')) . ')) ORDER BY id DESC LIMIT ' . max(1, min(500, $limit)));
        $st->execute(array_merge([$it['id']], $keys)); $rows = $st->fetchAll(PDO::FETCH_ASSOC);
        $names = vsPrcAdminNames(array_column($rows, 'admin_id'));
        $closed = vsPrcClosedMap(array_map('intval', array_column(array_filter($rows, fn($r) => $r['kind'] === 'schedule'), 'id')));
        return array_map(fn($r) => vsPrcRowOut($r, $names, $it, $closed), $rows);
    }
    /** Общая лента с фильтрами. Возвращает [rows, next_before]. $max — для выгрузки. */
    function vsPrcFeed(array $f, int $max = 50): array {
        $me = vsPrcAdmin(); $w = ['1 = 1']; $a = [];
        $groups = vsPrcGroupsFor($me['role']);
        if ($me['role'] === 'ads') { $w[] = 'grp IN (' . implode(',', array_fill(0, count($groups), '?')) . ')'; $a = array_merge($a, $groups); }
        if (($f['grp'] ?? '') !== '' && in_array($f['grp'], array_merge($groups, ['settings']), true)) { $w[] = 'grp = ?'; $a[] = $f['grp']; }
        if (($f['item'] ?? '') !== '' && preg_match('/^(cfg|raw|ad|reg|flag):[A-Za-z0-9_.\-]{1,140}$/', $f['item'])) { $w[] = 'item_id = ?'; $a[] = $f['item']; }
        if ((int)($f['who'] ?? 0) > 0) { $w[] = 'admin_id = ?'; $a[] = (int)$f['who']; }
        $kind = (string)($f['kind'] ?? '');
        if ($kind === 'external') $w[] = "(kind IS NULL OR kind = 'external')";
        elseif (array_key_exists($kind, VSPRC_KINDS)) { $w[] = 'kind = ?'; $a[] = $kind; }
        foreach (['from' => '>=', 'to' => '<'] as $k => $op) {
            if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($f[$k] ?? ''))) continue;
            $d = new DateTimeImmutable($f[$k] . ' 00:00:00', new DateTimeZone('Europe/Moscow')); if ($k === 'to') $d = $d->modify('+1 day');
            $w[] = "created_at $op ?"; $a[] = $d->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s');
        }
        $q = vslText($f['q'] ?? '', 60);
        if ($q !== '') { $w[] = '(reason LIKE ? OR title_snap LIKE ? OR k LIKE ?)'; $like = '%' . addcslashes($q, '%_\\') . '%'; array_push($a, $like, $like, $like); }
        if ((int)($f['before'] ?? 0) > 0) { $w[] = 'id < ?'; $a[] = (int)$f['before']; }
        $max = max(1, min(20000, $max));
        $st = db()->prepare('SELECT * FROM vs_settings_audit WHERE ' . implode(' AND ', $w) . ' ORDER BY id DESC LIMIT ' . ($max + 1)); $st->execute($a);
        $rows = $st->fetchAll(PDO::FETCH_ASSOC);
        $more = count($rows) > $max; if ($more) array_pop($rows);
        $names = vsPrcAdminNames(array_column($rows, 'admin_id'));
        $closed = vsPrcClosedMap(array_map('intval', array_column(array_filter($rows, fn($r) => $r['kind'] === 'schedule'), 'id')));
        $out = array_map(fn($r) => vsPrcRowOut($r, $names, null, $closed), $rows);
        return [$out, $more && $rows ? (int)end($rows)['id'] : null];
    }
    function vsPrcPendingAll(array $groups): array {
        $st = db()->prepare("SELECT s.* FROM vs_settings_audit s WHERE s.kind = 'schedule' AND s.grp IN (" . implode(',', array_fill(0, count($groups), '?')) . ")
                             AND NOT EXISTS (SELECT 1 FROM vs_settings_audit x WHERE x.closes_id = s.id) ORDER BY s.effective_at, s.id LIMIT 500");
        $st->execute($groups); $rows = $st->fetchAll(PDO::FETCH_ASSOC);
        $names = vsPrcAdminNames(array_column($rows, 'admin_id'));
        return array_map(fn($r) => vsPrcRowOut($r, $names), $rows);
    }
    /** Проверка цепочки: подменённая/удалённая запись видна сразу. Записи других разделов без подписи — не ошибка, считаются отдельно. */
    function vsPrcVerify(): array {
        $st = db()->query('SELECT id, k, old_v, new_v, admin_id, created_at, item_id, kind, ver, reason, effective_at, closes_id, revert_of, prev_hash, row_hash FROM vs_settings_audit ORDER BY id');
        $prev = ''; $n = 0; $un = 0;
        while ($r = $st->fetch(PDO::FETCH_ASSOC)) {
            if ($r['row_hash'] === null) { $un++; continue; }
            if ((string)($r['prev_hash'] ?? '') !== $prev) return ['ok' => false, 'bad_id' => (int)$r['id'], 'signed' => $n, 'unsigned' => $un, 'why' => 'Цепочка прервана: перед записью №' . $r['id'] . ' что-то удалено или вставлено'];
            if (!hash_equals((string)$r['row_hash'], vsPrcHash($r, $prev))) return ['ok' => false, 'bad_id' => (int)$r['id'], 'signed' => $n, 'unsigned' => $un, 'why' => 'Запись №' . $r['id'] . ' изменена после сохранения'];
            $prev = (string)$r['row_hash']; $n++;
        }
        return ['ok' => true, 'signed' => $n, 'unsigned' => $un];
    }

    /* ======================= оценка влияния ======================= */
    function vsPrcLastMonth(): array {
        $m0 = new DateTimeImmutable('first day of this month 00:00', new DateTimeZone('Europe/Moscow')); $m1 = $m0->modify('-1 month');
        $mon = ['', 'январь', 'февраль', 'март', 'апрель', 'май', 'июнь', 'июль', 'август', 'сентябрь', 'октябрь', 'ноябрь', 'декабрь'][(int)$m1->format('n')];
        $u = new DateTimeZone('UTC');
        return [$m1->setTimezone($u)->format('Y-m-d H:i:s'), $m0->setTimezone($u)->format('Y-m-d H:i:s'), $mon . ' ' . $m1->format('Y')];
    }
    /** Сколько заказов/сумма за прошлый месяц по старой и новой цене — ОЦЕНКА «при том же числе покупок». */
    function vsPrcImpact(array $it, ?int $o, int $n): array {
        [$from, $to, $label] = vsPrcLastMonth(); $imp = $it['imp'];
        $r = ['period' => $label, 'ok' => false, 'note' => 'Оценка при том же числе покупок, что в прошлом месяце. Спрос после изменения может стать другим.'];
        if (!$imp) { $r['why'] = in_array($it['g'], ['ads', 'regions'], true) ? 'Реклама продаётся по медиаплану — оценку смотрите в «Реклама → Медиапланер».' : 'Эта цена не продаётся отдельным заказом — оценки нет.'; return $r; }
        try {
            if (isset($imp['pt'])) {
                $pt = array_values(array_filter((array)$imp['pt'], fn($x) => (bool)preg_match('/^[a-z_]{2,32}$/', (string)$x)));
                $sql = 'SELECT COUNT(*), COALESCE(SUM(price_list_kop), 0) FROM vs_orders WHERE product_type IN (' . implode(',', array_fill(0, count($pt), '?')) . ')
                        AND status IN (' . implode(',', array_fill(0, count(VSPRC_PAID_ST), '?')) . ') AND ' . VSPRC_O_PAID_AT . ' >= ? AND ' . VSPRC_O_PAID_AT . ' < ?';
                $a = array_merge($pt, VSPRC_PAID_ST, [$from, $to]);
                if (isset($imp['code'])) { $sql .= !empty($imp['like']) ? ' AND product_code LIKE ?' : ' AND product_code = ?'; $a[] = !empty($imp['like']) ? addcslashes((string)$imp['code'], '%_\\') . '%' : (string)$imp['code']; }
                $st = db()->prepare($sql); $st->execute($a); [$cnt, $sum] = array_map('intval', $st->fetch(PDO::FETCH_NUM));
                $new = ($o !== null && $o > 0) ? (int)round($sum * $n / $o) : $cnt * $n;
                return ['ok' => true] + $r + ['ok' => true, 'count' => $cnt, 'what' => 'заказов', 'old_sum' => vsPrcFmt('kop', $sum), 'new_sum' => vsPrcFmt('kop', $new), 'diff' => vsPrcSigned('kop', $new - $sum), 'up' => $new >= $sum];
            }
            if (isset($imp['src'])) {
                $st = db()->prepare('SELECT COUNT(*) FROM vs_bonus_ledger WHERE source = ? AND created_at >= ? AND created_at < ?'); $st->execute([(string)$imp['src'], $from, $to]);
                $cnt = (int)$st->fetchColumn(); $old = $cnt * (int)$o; $new = $cnt * $n;
                if ($it['u'] !== 'coins') return ['ok' => true] + $r + ['ok' => true, 'count' => $cnt, 'what' => 'начислений', 'old_sum' => '—', 'new_sum' => '—', 'diff' => '—', 'up' => true];
                return ['ok' => true] + $r + ['ok' => true, 'count' => $cnt, 'what' => 'начислений', 'old_sum' => vsPrcFmt('coins', $old), 'new_sum' => vsPrcFmt('coins', $new), 'diff' => vsPrcSigned('coins', $new - $old), 'up' => $new >= $old];
            }
            if (!empty($imp['fee'])) {
                $st = db()->prepare('SELECT COUNT(*), COALESCE(SUM(paid_money_kop), 0) FROM vs_orders WHERE status IN (' . implode(',', array_fill(0, count(VSPRC_PAID_ST), '?')) . ') AND ' . VSPRC_O_PAID_AT . ' >= ? AND ' . VSPRC_O_PAID_AT . ' < ?');
                $st->execute(array_merge(VSPRC_PAID_ST, [$from, $to])); [$cnt, $sum] = array_map('intval', $st->fetch(PDO::FETCH_NUM));
                if ($it['u'] === 'pct') { $old = (int)round($sum * (int)$o / 10000); $new = (int)round($sum * $n / 10000); }
                else { $old = $cnt * (int)$o; $new = $cnt * $n; }
                return ['ok' => true] + $r + ['ok' => true, 'count' => $cnt, 'what' => 'оплат (если бы все прошли этим способом)', 'old_sum' => vsPrcFmt('kop', $old), 'new_sum' => vsPrcFmt('kop', $new), 'diff' => vsPrcSigned('kop', $new - $old), 'up' => $new >= $old, 'fee' => true];
            }
        } catch (Throwable $e) { error_log('vsprc impact: ' . get_class($e)); $r['why'] = 'Не удалось посчитать — проверьте таблицу заказов (этап 0).'; return $r; }
        $r['why'] = 'Оценки нет.'; return $r;
    }

    /* ======================= выгрузка XLSX (защита от формул) ======================= */
    function vsPrcCell($v): string {
        $s = (string)$v;
        $s = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F]/', '', $s) ?? '';
        return ($s !== '' && in_array($s[0], ['=', '+', '-', '@', "\t", "\r"], true)) ? "'" . $s : $s;
    }
    function vsPrcSendXlsx(string $base, array $head, array $rows): void {
        $name = preg_replace('/[^A-Za-z0-9_\-]/', '_', $base);
        $hdr = function (string $ext, string $type) use ($name): void {
            header_remove('Content-Type'); header('Content-Type: ' . $type); header('Content-Disposition: attachment; filename="' . $name . '.' . $ext . '"');
            header('X-Content-Type-Options: nosniff'); header('Cache-Control: no-store');
        };
        if (!class_exists('ZipArchive')) {                                                                        // запасной путь — CSV (то же содержимое)
            $hdr('csv', 'text/csv; charset=utf-8'); $f = fopen('php://output', 'w'); fwrite($f, "\xEF\xBB\xBF");
            fputcsv($f, array_map('vsPrcCell', $head), ';'); foreach ($rows as $r) fputcsv($f, array_map('vsPrcCell', $r), ';'); fclose($f); exit;
        }
        $x = fn($s) => htmlspecialchars((string)$s, ENT_XML1 | ENT_QUOTES, 'UTF-8');
        $col = function (int $i): string { $s = ''; for ($i++; $i > 0; $i = intdiv($i - 1, 26)) $s = chr(65 + ($i - 1) % 26) . $s; return $s; };
        $xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>';
        foreach (array_merge([$head], $rows) as $ri => $r) {
            $xml .= '<row r="' . ($ri + 1) . '">';
            foreach (array_values($r) as $ci => $v) {                                                                // всё — текстом (inlineStr): формулы не исполняются
                $xml .= '<c r="' . $col($ci) . ($ri + 1) . '" t="inlineStr"' . ($ri === 0 ? ' s="1"' : '') . '><is><t xml:space="preserve">' . $x(vsPrcCell($v)) . '</t></is></c>';
            }
            $xml .= '</row>';
        }
        $xml .= '</sheetData></worksheet>';
        $tmp = tempnam(sys_get_temp_dir(), 'vsp'); $z = new ZipArchive(); $z->open($tmp, ZipArchive::OVERWRITE);
        $z->addFromString('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>');
        $z->addFromString('_rels/.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>');
        $z->addFromString('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="История цен" sheetId="1" r:id="rId1"/></sheets></workbook>');
        $z->addFromString('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>');
        $z->addFromString('xl/styles.xml', '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="1"><fill><patternFill patternType="none"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>');
        $z->addFromString('xl/worksheets/sheet1.xml', $xml); $z->close();
        $hdr('xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
        header('Content-Length: ' . filesize($tmp)); readfile($tmp); @unlink($tmp); exit;
    }

    /* ======================= для других разделов (02, 08, 31 …) ======================= */
    /**
     * Для будущих разделов: подписанная запись «изменено в другом разделе». Пакеты 02/08/31 пишут в журнал напрямую (без подписи) —
     * это допустимо: их записи видны в истории цены как «Изменено в другом разделе» (PROTOCOL 46, стык 8).
     */
    function vsPrcJournalExternal(string $k, $old, $new, int $adminId, string $reason = ''): void {
        try {
            vsPrcLocked(function () use ($k, $old, $new, $adminId, $reason) {
                vsPrcJournal(['k' => $k, 'old_v' => $old, 'new_v' => $new, 'admin_id' => $adminId ?: null, 'kind' => 'external', 'reason' => $reason !== '' ? $reason : null, 'effective_at' => gmdate('Y-m-d H:i:s')]);
            });
        } catch (Throwable $e) { error_log('vsprc external: ' . get_class($e)); }
    }
}
