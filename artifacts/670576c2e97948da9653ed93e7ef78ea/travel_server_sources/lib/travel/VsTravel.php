<?php
/**
 * ВикСейл — пакет 72 «Путешествия», ЯДРО раздела (19.10.2026).
 * ВикСейл здесь — ПЛОЩАДКА ОБЪЯВЛЕНИЙ: туры/экскурсии/поездки/жильё продают туркомпании (договор и оплата — у них),
 * авиа- и ж/д-билеты оформляет ПАРТНЁР (агрегатор) — ВикСейл показывает его предложения и переводит к нему с меткой.
 * ВикСейл НЕ принимает деньги за туры и билеты, НЕ собирает паспортные данные (152-ФЗ), НЕ является агентом перевозчика.
 * Деньги ВикСейл: (а) оплата туркомпаниями размещения/продвижения — через Кассу 26 (vs_orders, product_type travel_*);
 *                 (б) партнёрская комиссия — поступление на р/с по акту, учитывается в «Финансы → Бухгалтерия → Путешествия» (vs_travel_settle) → строка КУДиР (31).
 * БЕЗОПАСНОСТЬ: только подготовленные запросы; имена таблиц — константы; ввод режется и нормализуется; ключи партнёров — только зашифрованные
 * (vsIntKey() пакета 25) и наружу не отдаются; переход к партнёру — только на хосты из allowed_hosts; ошибки — в журнал сервера, наружу — код.
 * Подключать: require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravel.php'; (нужны ядро: _lk_common.php, VsCitySuggest.php)
 */
declare(strict_types=1);
// Functions below are registered at compile time; only a runtime constant can test prior initialization.
if (defined('VSTR_T_CO')) return;   // уже подключён

const VSTR_T_CO = 'vs_travel_company', VSTR_T_OF = 'vs_travel_offer', VSTR_T_PA = 'vs_travel_partner', VSTR_T_CL = 'vs_travel_click',
      VSTR_T_PO = 'vs_travel_partner_order', VSTR_T_ST = 'vs_travel_settle', VSTR_T_PL = 'vs_travel_place', VSTR_T_RD = 'vs_travel_route_day',
      VSTR_T_CA = 'vs_travel_cache', VSTR_T_CFG = 'vs_travel_cfg', VSTR_T_COL = 'vs_travel_collection', VSTR_T_LOG = 'vs_travel_log';
const VSTR_T_CP = 'vs_travel_complaint', VSTR_T_FL = 'vs_travel_flag', VSTR_T_NO = 'vs_travel_notice';
const VSTR_T_LG = 'vs_travel_ledger', VSTR_T_RP = 'vs_travel_rep';   // добавка 3 (18.10): журнал записей учёта (только «Финансы → Бухгалтерия»), бот «Репутация»
const VSTR_T_SP = 'vs_travel_settle_pay';   // ПРИЁМКА 19.10: поступления партнёров по п/п (sql/travel72_priemka_upgrade.sql)   // добавка ботов 19.10 (sql/travel72_bots_upgrade.sql)
/** Причины жалоб на предложение (окно «Пожаловаться» 69, цель 'travel'): код => [текст, вес]. Вес 4 — тяжёлая, 2 — средняя, 1 — лёгкая. «Другое» — всегда человеку. */
const VSTR_COMPLAINT = ['mismatch' => ['Не соответствует описанию (отель, программа, условия)', 2], 'price' => ['Цена другая или скрытые доплаты', 2],
    'outdated' => ['Даты прошли или мест нет', 1], 'fraud' => ['Просят оплату вне договора, на карту — похоже на обман', 4], 'silent' => ['Компания не отвечает', 1],
    'copy' => ['Чужие фото или текст', 2], 'contacts' => ['Контакты или реклама чужих услуг в тексте', 1], 'other' => ['Другое (опишите)', 1]];
const VSTR_KINDS = ['tour' => 'Тур', 'excursion' => 'Экскурсия', 'bus' => 'Автобусная поездка', 'stay' => 'Жильё'];
const VSTR_FOOD = ['' => '', 'none' => 'Без питания', 'bb' => 'Завтраки', 'hb' => 'Полупансион', 'fb' => 'Полный пансион', 'ai' => 'Всё включено'];
const VSTR_WHO = ['two' => 'за двоих', 'one' => 'за человека', 'night' => 'за ночь', 'group' => 'за группу'];
const VSTR_ROLES = ['operator' => 'Туроператор', 'agent' => 'Турагентство', 'carrier' => 'Перевозчик', 'stay' => 'Средство размещения', 'guide' => 'Гид-экскурсовод'];
const VSTR_REG = ['rto' => 'Реестр туроператоров', 'agent' => 'Реестр турагентов', 'ksr' => 'Реестр средств размещения', 'bus' => 'Лицензия на перевозки', 'guide' => 'Аттестат гида'];

/** Выключатели: ключ => [название, для чего, что при ВКЛ, что при ВЫКЛ, кого касается, по умолчанию, кто меняет (owner|admin)]. Показываются в админке с «?» и «Подробнее». */
const VSTR_FLAGS = [
    'enabled' => ['Раздел «Путешествия»', 'Весь раздел для посетителей: страницы /travel/, поиск, карточки, переходы к туркомпаниям и партнёрам.', 'Раздел виден всем, работают включённые вкладки.', 'Посетители получают «страница не найдена», ссылки из категорий и с главной скрыты. Админка и данные остаются.', 'Все посетители, туркомпании, партнёры.', false, 'owner'],
    'tab_tours' => ['Вкладка «Туры»', 'Туры туркомпаний из реестра туроператоров/турагентов.', 'Вкладка видна, туры ищутся.', 'Вкладка скрыта, туры не показываются (у компаний сохраняются).', 'Посетители, туркомпании.', true, 'admin'],
    'tab_excursion' => ['Вкладка «Экскурсии»', 'Экскурсии туркомпаний и аттестованных гидов.', 'Вкладка видна.', 'Вкладка скрыта.', 'Посетители, гиды, туркомпании.', true, 'admin'],
    'tab_bus' => ['Вкладка «Автобусные поездки»', 'Поездки перевозчиков с лицензией на перевозки пассажиров.', 'Вкладка видна.', 'Вкладка скрыта.', 'Посетители, перевозчики.', true, 'admin'],
    'tab_stay' => ['Вкладка «Жильё»', 'Гостиницы и гостевые дома ТОЛЬКО с номером в реестре средств размещения (с 01.09.2025 площадкам запрещено показывать жильё без записи).', 'Вкладка видна.', 'Вкладка скрыта.', 'Посетители, гостиницы.', true, 'admin'],
    'tab_avia' => ['Вкладка «Авиабилеты»', 'Предложения партнёра-агрегатора. Посетитель выбирает рейс и уходит оформлять к партнёру; ВикСейл получает партнёрскую комиссию.', 'Вкладка видна, работает поиск у включённых партнёров с видом «авиа».', 'Вкладка показывается серой «скоро».', 'Посетители, партнёры.', false, 'owner'],
    'tab_rail' => ['Вкладка «Ж/д билеты»', 'Предложения партнёра по поездам. Оформление — у партнёра.', 'Вкладка видна, работает поиск у партнёров с видом «ж/д».', 'Вкладка показывается серой «скоро».', 'Посетители, партнёры.', false, 'owner'],
    'home_strip' => ['Полоса на главной', 'Полоса «ВикСейл Путешествия» под полосой интернет-магазина. Вариант выбирает Игорь.', 'Полоса видна на главной.', 'Полосы нет.', 'Все посетители главной.', false, 'owner'],
    'cat_links' => ['Ссылки из категорий доски', 'В категориях «Путешествия» и «Билеты и путешествия» — строка-переход в раздел.', 'Строка видна в этих категориях.', 'Строки нет.', 'Посетители категорий.', true, 'admin'],
    'free_start' => ['Бесплатный старт для туркомпаний', 'Первые 3 месяца после проверки — до 30 предложений бесплатно (решение Игоря 18.10). За 14, 7 и 1 день до конца сайт напоминает компании. Платное размещение сайт САМ НЕ ВКЛЮЧАЕТ: включает Бухгалтер или Владелец кнопкой в «Финансы → Бухгалтерия → Путешествия», это пишется в журнал.', 'Новые проверенные компании получают бесплатный период.', 'Новые компании сразу на платных пакетах (кто уже получил — дорабатывает свой срок).', 'Туркомпании.', true, 'owner'],
    'paid_listing' => ['Платное размещение и продвижение', 'Пакеты «до 30» и «до 100» предложений, VIP, поднятие, место в «Горящих». Оплата — Касса ВикСейл, чек «услуга».', 'Компаниям доступны платные пакеты и продвижение.', 'Всё бесплатно в пределах «бесплатного старта»; кнопок оплаты нет.', 'Туркомпании, Бухгалтер.', false, 'owner'],
    'leads' => ['Оплата за обращение', 'Компания платит за подтверждённое обращение (сообщение или звонок), а не за клик. Включать после 2–3 месяцев статистики.', 'Считаются платные обращения, Бухгалтер выставляет счёт по реестру.', 'Обращения считаются только для статистики.', 'Туркомпании, Бухгалтер.', false, 'owner'],
    'partner_widget' => ['Предложения партнёров в турах', 'Блок «у партнёра» в выдаче туров/жилья (не только во вкладках авиа/ж/д). С пометкой «Реклама» и erid.', 'Блок показывается отдельно от объявлений туркомпаний.', 'Партнёры только во вкладках «Авиабилеты» и «Ж/д».', 'Посетители, партнёры.', false, 'owner'],
    'auto_hide' => ['Автоскрытие без реестра', 'Если компании нет в реестре 3 сверки подряд — её предложения скрываются до проверки человеком.', 'Скрытие автоматическое, модератору — задача, компании — письмо.', 'Только тревога модератору (скрывает человек).', 'Туркомпании, модераторы.', true, 'admin'],
    'robot_moder' => ['Бот-модератор предложений', 'Проверяет каждое новое предложение: реестр компании, запрещённые слова и направления, дубли, полная цена, номер жилья.', 'Бот ставит пометки и отклоняет явные нарушения; сомнения — человеку.', 'Все предложения ждут человека.', 'Модераторы, туркомпании.', true, 'admin'],
    'registry_watch' => ['Сторож реестров', 'Каждую ночь перепроверяет записи компаний: реестр туроператоров, реестр средств размещения, лицензия на перевозки, статус ИНН. По очереди «давно не проверялись», 300 компаний за ночь.', 'Промах 1 — письмо «проверьте номер», промах 2 — письмо со сроком 3 дня, промах 3 — предложения скрыты (если включено «Автоскрытие без реестра»), модератору задача. Выписка сохраняется в журнал с отпечатком.', 'Реестры сверяет только человек по ссылкам в карточке компании.', 'Туркомпании, модераторы.', true, 'admin'],
    'freshness' => ['Актуальность предложений', 'Ночью снимает прошедшие даты, днём напоминает компаниям: дата скоро пройдёт, нет цены, цена не подтверждалась 30 дней («Всё верно» — одно нажатие).', 'Напоминания — одним письмом в день; без подтверждения цены 45 дней предложение уходит из поиска (не удаляется).', 'Только снятие прошедших дат, без напоминаний и без скрытия старых цен.', 'Туркомпании, посетители.', true, 'admin'],
    'complaints_bot' => ['Бот жалоб Путешествий', 'Разбирает жалобы посетителей: одна жалоба с устройства, вес по причине, очередь человеку. Жалобщик компании не показывается никогда.', 'Жалобы сортируются по весу, ждущие больше суток — тревога.', 'Жалобы ждут человека в общей очереди без сортировки.', 'Модераторы, туркомпании, посетители.', true, 'admin'],
    'complaint_hide' => ['Временное скрытие по жалобам', 'Если за 7 дней 3 разных человека пожаловались «похоже на обман» или «цена другая» — предложение скрывается ДО решения модератора (компания не блокируется).', 'Предложение скрыто, модератору срочная задача, компании — письмо «проверяем».', 'Только срочная задача модератору, предложение видно.', 'Туркомпании, посетители, модераторы.', true, 'admin'],
    'antifraud' => ['Анти-дубли и анти-фрод', 'Ночью ищет одинаковые предложения разных компаний, цену ниже половины обычной по направлению (если на направлении от 8 предложений), один телефон у нескольких компаний.', 'Ставит пометки «проверить» модератору. Сам ничего не скрывает и ничего не пишет посетителям.', 'Пометок нет.', 'Модераторы.', true, 'admin'],
    'company_notices' => ['Письма компаниям от ботов', 'Все боты складывают сообщения для компании в одну папку; Администратор Путешествий отправляет их одним письмом в день, только с 9 до 21 часа.', 'Компания получает один спокойный дайджест: что нашли, что сделать, что будет и когда.', 'Писем нет — компания видит замечания только в кабинете.', 'Туркомпании.', true, 'admin'],
    'reputation' => ['Бот «Репутация»', 'Раз в неделю смотрит рейтинг и число отзывов туркомпании в ОТКРЫТЫХ источниках (адрес публичной карточки даёт компания или модератор) и показывает цифры в админке. Только машиночитаемая разметка, robots.txt соблюдается, без входа под логином, не чаще 1 запроса в 20 с на сайт, тексты отзывов и авторы не сохраняются.', 'Цифры рейтинга в карточке компании; падение рейтинга — пометка модератору.', 'Бот не ходит никуда, рейтинги не обновляются.', 'Модераторы, Владелец.', false, 'owner'],
    'ai_tariffs' => ['Нейросеть для разбора тарифов', 'Если правила не нашли ставок в письме партнёра — спросить нейросеть. Только через НАШ сервер, российская по умолчанию, текст без персональных данных (почты, телефоны, номера вычищаются). Применяет всё равно только человек.', 'Трудные письма разбирает ещё и нейросеть.', 'Только правила на PHP.', 'Бухгалтер, Владелец.', false, 'owner'],
    'daily_report' => ['Отчёт дня Владельцу', 'В 08:05 главный бот присылает Владельцу короткую сводку: сколько новых компаний и предложений, что скрыто, что ждёт человека, как работают боты. Без рублей — суммы только в «Финансах».', 'Сводка приходит колокольчиком и письмом.', 'Сводки нет, всё видно в «Путешествия → Боты в действии».', 'Владелец.', true, 'owner'],
    'publish_before' => ['Публикация до проверки', 'Показывать предложение сразу, до решения модератора (бот всё равно проверяет).', 'Чистые по боту предложения видны сразу.', 'Предложение видно после одобрения.', 'Туркомпании, посетители.', false, 'owner'],
];

/** Числа раздела (не деньги): ключ => [название, мин, макс, по умолчанию, пояснение]. Деньги (цены пакетов) — в 46 «Цены и тарифы» (группа travel), видны только в «Финансах». */
const VSTR_NUMS = [
    'free_months' => ['Бесплатный старт, месяцев', 0, 12, 3, 'Сколько месяцев после проверки компания размещает бесплатно.'],
    'free_limit' => ['Бесплатный старт, предложений', 1, 500, 30, 'Сколько активных предложений можно в бесплатный период.'],
    'base_free' => ['Бесплатно после старта', 0, 100, 5, 'Сколько предложений остаётся бесплатными после старта.'],
    'hot_per_city' => ['Мест в «Горящих» на город', 1, 30, 6, 'Сколько платных мест в подборке «Горящие» на один город выезда.'],
    'reg_fail_hide' => ['Сверок без реестра до скрытия', 1, 10, 3, 'Сколько сверок подряд компании нет в реестре — и её предложения скрываются.'],
    'min_offers_strip' => ['Порог для полосы на главной', 0, 1000, 40, 'Полоса на главной включается, только если активных предложений не меньше этого числа.'],
    'min_cos_strip' => ['Порог компаний для полосы', 0, 200, 8, 'И проверенных компаний не меньше этого числа.'],
    'partner_timeout_ms' => ['Ожидание партнёра, мс', 500, 8000, 2500, 'Дольше страница не ждёт: показывает последний сохранённый ответ с пометкой времени.'],
    'registry_batch' => ['Сторож: компаний за ночь', 50, 2000, 300, 'Сколько компаний Сторож реестров перепроверяет за одну ночь (по очереди «давно не проверялись»).'],
    'stop_pct' => ['Стоп-кран, % компаний', 1, 50, 5, 'Если за одну ночь скрыть нужно больше этой доли компаний — Сторож ничего не скрывает и поднимает тревогу (скорее сбой реестра, чем массовое исключение).'],
    'fresh_days' => ['Подтвердить цену, дней', 7, 120, 30, 'Через сколько дней без правки цены компании приходит просьба «подтвердите актуальность».'],
    'fresh_hide_days' => ['Скрыть без подтверждения, дней', 14, 180, 45, 'Через сколько дней без подтверждения цены предложение уходит из поиска (не удаляется).'],
    'complaint_hide_n' => ['Жалоб до временного скрытия', 2, 20, 3, 'Сколько разных людей за 7 дней должны пожаловаться «похоже на обман» или «цена другая», чтобы предложение скрылось до решения модератора.'],
    'fraud_price_pct' => ['Подозрительная цена, % от обычной', 10, 90, 50, 'Цена ниже этой доли от средней (медианы) по направлению — пометка «проверить» модератору.'],
    'doc_pdf_mb' => ['PDF документов, не больше МБ', 1, 10, 3, 'Документы компаний в PDF принимаются, только если файл лёгкий. Больше — просьба сохранить полегче или прислать фото.'],
    'rep_drop10' => ['Репутация: падение рейтинга ×10', 1, 20, 3, 'На сколько десятых должен упасть рейтинг (3 = 0,3 балла), чтобы бот поставил пометку модератору.'],
    'cache_min' => ['Кеш цен партнёров, мин', 5, 180, 30, 'Сколько минут показывать сохранённые цены партнёра («цена на … могла измениться»).'],
];

/* ---------------- база ---------------- */
function vstrDb(): PDO { return db(); }                                                  // АДАПТЕР: PDO сайта
function vstrRows(string $sql, array $a = []): array { $s = vstrDb()->prepare($sql); $s->execute($a); return $s->fetchAll(PDO::FETCH_ASSOC); }
function vstrRow(string $sql, array $a = []): ?array { $s = vstrDb()->prepare($sql); $s->execute($a); $r = $s->fetch(PDO::FETCH_ASSOC); return $r ?: null; }
function vstrVal(string $sql, array $a = []) { $s = vstrDb()->prepare($sql); $s->execute($a); return $s->fetchColumn(); }
function vstrExec(string $sql, array $a = []): int { $s = vstrDb()->prepare($sql); $s->execute($a); return $s->rowCount(); }

/* ---------------- выключатели и настройки ---------------- */
function vstrCfgAll(bool $fresh = false): array {
    static $c = null; if ($c !== null && !$fresh) return $c;
    $c = []; try { foreach (vstrRows('SELECT k, v FROM ' . VSTR_T_CFG) as $r) $c[$r['k']] = $r['v']; } catch (Throwable $e) { error_log('travel72 cfg: ' . $e->getMessage()); }
    return $c;
}
/** Выключатель: значение из админки (vs_travel_cfg) поверх feature('travel.*') ядра, поверх умолчания. */
function vstrFlag(string $k): bool {
    $c = vstrCfgAll();
    if (array_key_exists('f.' . $k, $c)) return $c['f.' . $k] === '1';
    if (function_exists('feature')) { $v = feature('travel.' . $k); if ($v !== null) return filter_var($v, FILTER_VALIDATE_BOOLEAN); }
    return (bool)(VSTR_FLAGS[$k][5] ?? false);
}
function vstrOn(): bool { return vstrFlag('enabled'); }
function vstrNum(string $k): int {
    $d = VSTR_NUMS[$k] ?? null; if (!$d) return 0;
    $c = vstrCfgAll(); $v = isset($c['n.' . $k]) ? (int)$c['n.' . $k] : (int)$d[3];
    return max((int)$d[1], min((int)$d[2], $v));
}
function vstrSetCfg(string $k, string $v, ?int $adminId): void {
    vstrExec('INSERT INTO ' . VSTR_T_CFG . ' (k, v, updated_by) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE v = VALUES(v), updated_by = VALUES(updated_by)', [$k, $v, $adminId]);
    vstrCfgAll(true);
}
/** Цена из 46 «Цены и тарифы» (группа travel), в копейках. Нет 46 — умолчание. */
function vstrPriceKop(string $k): int {
    $def = ['pack30_rub' => 1490, 'pack100_rub' => 3490, 'bump_rub' => 99, 'vip7_rub' => 390, 'hot3_rub' => 290, 'lead_rub' => 25, 'start_discount_pct' => 50];
    $v = function_exists('tariff') ? tariff('travel.' . $k, $def[$k] ?? 0) : ($def[$k] ?? 0);   // АДАПТЕР: tariff() ядра ТЗ v7 / 46
    return $k === 'start_discount_pct' ? (int)$v : (int)round((float)$v * 100);
}

/* ---------------- журнал ---------------- */
function vstrLog(?int $adminId, string $action, string $object = '', array $meta = [], ?string $bot = null): void {
    try { vstrExec('INSERT INTO ' . VSTR_T_LOG . ' (admin_id, bot, action, object, meta) VALUES (?, ?, ?, ?, ?)', [$adminId, $bot, mb_substr($action, 0, 48), mb_substr($object, 0, 64), json_encode($meta, JSON_UNESCAPED_UNICODE)]); }
    catch (Throwable $e) { error_log('travel72 log: ' . $e->getMessage()); }
}
/** Тревога в 62 (Бот-диспетчер тревог). Пока 62 не стоит — в журнал сервера. Только числа, без персональных данных. */
function vstrAlert(string $event, array $nums = []): void {
    if (function_exists('vsAlertRaise')) { try { vsAlertRaise($event, $nums); return; } catch (Throwable $e) { /* ниже */ } }   // АДАПТЕР: функция 62
    error_log('travel72 alert ' . $event . ' ' . json_encode($nums));
}

/** Фраза бота в ленту «Боты в действии» (журнал раздела). Только номера и числа — без имён и телефонов (у ИП имя = персональные данные). */
function vstrSay(string $bot, string $action, string $text, string $object = '', array $meta = []): void {
    $meta['t'] = mb_substr($text, 0, 240); vstrLog(null, $action, $object, $meta, $bot);
}
/** Пометка человеку (бот только помечает). Вторую открытую на то же самое не ставит. */
function vstrFlagAdd(string $kind, int $offerId, int $companyId, string $bot, string $info): bool {
    if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_FL . " WHERE kind = ? AND offer_id = ? AND company_id = ? AND status = 'open'", [$kind, $offerId, $companyId]) > 0) return false;
    vstrExec('INSERT INTO ' . VSTR_T_FL . ' (kind, offer_id, company_id, bot, info) VALUES (?, ?, ?, ?, ?)', [$kind, $offerId, $companyId, $bot, mb_substr($info, 0, 300)]);
    return true;
}
/** Сообщение компании — в папку; отправит Администратор Путешествий одним дайджестом в день (9–21 МСК). То же самое за 7 дней не повторяется. */
function vstrNotice(int $companyId, string $bot, string $text): void {
    if (!vstrFlag('company_notices') || $companyId <= 0) return;
    $text = mb_substr($text, 0, 400);
    if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_NO . ' WHERE company_id = ? AND text = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 7 DAY', [$companyId, $text]) > 0) return;
    vstrExec('INSERT INTO ' . VSTR_T_NO . ' (company_id, bot, text) VALUES (?, ?, ?)', [$companyId, $bot, $text]);
}
/** Жалоба посетителя на предложение — вызывает окно «Пожаловаться» 69 (цель 'travel'). Одна жалоба с устройства на предложение. Разбирает бот «Жалобы Путешествий». */
/** ПРИЁМКА 19.10 (решение по Д4): жалоба — ТОЛЬКО от вошедшего; одна на предложение с аккаунта; не больше VSTR_COMPLAINT_DAY в сутки с аккаунта;
 *  на свою компанию жаловаться нельзя; вес — по причине и возрасту аккаунта (моложе 7 дней — вес снижен и в автоскрытие не идёт, см. botComplaints).
 *  Возвращает код: 'ok' | 'login' | 'dup' | 'limit' | 'bad' (окно 69 показывает текст по коду). */
const VSTR_COMPLAINT_DAY = 5, VSTR_COMPLAINT_NEW_DAYS = 7;
function vstrComplaintAdd(int $offerId, string $reason, ?int $userId, string $text = ''): string {
    if (!$userId || $userId <= 0) return 'login';
    if (!isset(VSTR_COMPLAINT[$reason])) return 'bad';
    $o = vstrRow('SELECT o.company_id, c.user_id owner FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . " c ON c.id = o.company_id WHERE o.id = ? AND o.status IN ('active','hidden')", [$offerId]);
    if (!$o || (int)$o['owner'] === $userId) return 'bad';
    $text = trim(preg_replace('/\s+/u', ' ', strip_tags($text)) ?? '');
    if ($reason === 'other' && mb_strlen($text) < 5) return 'bad';                                   // «Другое» — только с описанием
    if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_CP . ' WHERE user_id = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY', [$userId]) >= VSTR_COMPLAINT_DAY) return 'limit';
    $days = vstrUserAgeDays($userId);
    $w = (int)VSTR_COMPLAINT[$reason][1]; if ($days !== null && $days < VSTR_COMPLAINT_NEW_DAYS) $w = max(1, intdiv($w, 2));
    $n = vstrExec('INSERT IGNORE INTO ' . VSTR_T_CP . ' (offer_id, company_id, reason, user_id, acc_days, uhash, weight, text) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        [$offerId, (int)$o['company_id'], $reason, $userId, $days === null ? null : min(65535, $days), substr(hash('sha256', 'u' . $userId), 0, 16), $w, $text !== '' ? mb_substr($text, 0, 500) : null]);
    return $n > 0 ? 'ok' : 'dup';
}
/** Возраст аккаунта в днях. АДАПТЕР ядра: функция даты регистрации (имя — этап 0). Нет функции — null (возраст неизвестен, вес не снижается). */
function vstrUserAgeDays(int $userId): ?int {
    if (function_exists('vsUserCreatedAt')) { $t = strtotime((string)vsUserCreatedAt($userId) . ' UTC'); return $t ? max(0, intdiv(time() - $t, 86400)) : null; }   // АДАПТЕР
    return null;
}
/** Статус ИНН (действует / ликвидирована). Открытого API может не быть — тогда null, и ничего не меняется. */
function vstrInnStatus(string $inn): ?string {
    if (function_exists('vsTravelInnStatusSite')) return vsTravelInnStatusSite($inn);   // АДАПТЕР сайта: 'active' | 'closed' | null
    return null;
}

/* ---------------- нормализация (одна с подсказкой городов ядра) ---------------- */
function vstrNorm(string $s): string {
    if (function_exists('vscityNorm')) return vscityNorm($s);
    $s = mb_strtolower(mb_substr($s, 0, 80)); $s = str_replace('ё', 'е', $s);
    $s = preg_replace('/[^a-zа-я0-9 ]+/u', ' ', $s) ?? ''; return trim(preg_replace('/\s+/u', ' ', $s) ?? '');
}
function vstrVariants(string $raw): array { return function_exists('vscityVariants') ? vscityVariants($raw) : [vstrNorm($raw)]; }
function vstrLike(string $s): string { return addcslashes($s, '%_\\'); }

/* ---------------- витрина: поиск предложений ---------------- */
/** Видимость: предложение активно, компания проверена и в реестре. Одна строка условия — во всех выборках. */
const VSTR_VISIBLE = "o.status = 'active' AND c.status = 'ok' AND c.reg_ok = 1";

function vstrKindOn(string $kind): bool {
    return ['tour' => vstrFlag('tab_tours'), 'excursion' => vstrFlag('tab_excursion'), 'bus' => vstrFlag('tab_bus'), 'stay' => vstrFlag('tab_stay')][$kind] ?? false;
}
/** Поиск. $f: kind, to, from, date(Y-m-d), nights(1-3|6-8|9-14|''), pick(hot|weekend|russia|sea|city), min,max (руб), food[], role, sort(pop|cheap|rate|date), page. */
function vstrSearch(array $f): array {
    $w = [VSTR_VISIBLE]; $a = [];
    $kinds = array_values(array_filter(array_keys(VSTR_KINDS), 'vstrKindOn'));
    $k = (string)($f['kind'] ?? 'all');
    if ($k !== 'all') { if (!in_array($k, $kinds, true)) return ['items' => [], 'total' => 0]; $w[] = 'o.kind = ?'; $a[] = $k; }
    elseif (!$kinds) return ['items' => [], 'total' => 0];
    else { $w[] = 'o.kind IN (' . implode(',', array_fill(0, count($kinds), '?')) . ')'; $a = array_merge($a, $kinds); }
    if (($to = trim((string)($f['to'] ?? ''))) !== '') {
        $or = []; foreach (array_slice(vstrVariants($to), 0, 3) as $v) { $or[] = 'o.place_norm LIKE ?'; $a[] = '%' . vstrLike($v) . '%'; }
        if ($or) $w[] = '(' . implode(' OR ', $or) . ')';
    }
    $pick = (string)($f['pick'] ?? '');
    if (in_array($pick, ['hot', 'weekend', 'russia', 'sea'], true)) { $w[] = 'FIND_IN_SET(?, o.tags)'; $a[] = $pick; }
    if ($pick === 'city' || !empty($f['from_strict'])) { $w[] = 'o.from_norm = ?'; $a[] = vstrNorm((string)($f['from'] ?? '')); }
    if (!empty($f['date']) && preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)$f['date'])) { $w[] = '(o.first_date IS NULL OR o.first_date >= ?)'; $a[] = $f['date']; }
    $nr = ['1-3' => [0, 3], '6-8' => [6, 8], '9-14' => [9, 14]][(string)($f['nights'] ?? '')] ?? null;
    if ($nr) { $w[] = 'o.nights BETWEEN ? AND ?'; $a[] = $nr[0]; $a[] = $nr[1]; }
    if (($mn = (int)($f['min'] ?? 0)) > 0) { $w[] = 'o.price_kop >= ?'; $a[] = $mn * 100; }
    if (($mx = (int)($f['max'] ?? 0)) > 0) { $w[] = 'o.price_kop <= ?'; $a[] = $mx * 100; }
    $food = array_values(array_intersect((array)($f['food'] ?? []), array_keys(VSTR_FOOD)));
    if ($food) { $w[] = 'o.food IN (' . implode(',', array_fill(0, count($food), '?')) . ')'; $a = array_merge($a, $food); }
    if (in_array($f['role'] ?? '', ['operator', 'agent'], true)) { $w[] = 'c.role = ?'; $a[] = $f['role']; }
    $order = ['cheap' => 'o.price_kop ASC', 'rate' => 'c.rating10 DESC, o.id DESC', 'date' => 'o.first_date IS NULL, o.first_date ASC'][(string)($f['sort'] ?? '')]
        ?? '(o.vip_until > UTC_TIMESTAMP()) DESC, (o.hot_until > UTC_TIMESTAMP()) DESC, COALESCE(o.bumped_at, o.created_at) DESC';
    $page = max(1, min(50, (int)($f['page'] ?? 1))); $per = 24;
    $where = implode(' AND ', $w);
    $total = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . " c ON c.id = o.company_id WHERE $where", $a);
    $rows = vstrRows('SELECT o.*, c.name co_name, c.role co_role, c.reg_kind, c.reg_no, c.rating10, c.reviews_n, c.docs_ok, ' . vstrStampSql2('c') . ' stamp FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO
        . " c ON c.id = o.company_id WHERE $where ORDER BY $order LIMIT $per OFFSET " . (($page - 1) * $per), $a);
    return ['items' => array_map('vstrCard', $rows), 'total' => $total, 'page' => $page, 'pages' => (int)ceil($total / $per)];
}
/** Карточка для посетителя (только публичные поля; цены — числом рублей; текст выводится на странице только textContent). */
function vstrCard(array $r): array {
    $ph = (array)json_decode((string)($r['photos_json'] ?? '[]'), true);
    return ['id' => (int)$r['id'], 'kind' => $r['kind'], 'kind_t' => VSTR_KINDS[$r['kind']] ?? '', 't' => (string)$r['title'], 'place' => (string)$r['place'],
        'from' => (string)($r['from_city'] ?? ''), 'n' => (int)$r['nights'], 'food' => VSTR_FOOD[$r['food']] ?? '', 'p' => intdiv((int)$r['price_kop'], 100),
        'old' => $r['old_price_kop'] ? intdiv((int)$r['old_price_kop'], 100) : null, 'who' => VSTR_WHO[$r['who']] ?? '', 'date' => $r['first_date'],
        'tags' => array_values(array_filter(explode(',', (string)$r['tags']))), 'fly' => str_contains(mb_strtolower((string)($r['inc_json'] ?? '')), 'перел'), 'photo' => $ph ? '/uploads/travel/' . rawurlencode((string)$ph[0]) : '',   // АДАПТЕР: папка картинок щита
        'promo' => !empty($r['vip_until']) && strtotime((string)$r['vip_until'] . ' UTC') > time(),
        'co' => ['id' => (int)$r['company_id'], 'n' => (string)$r['co_name'], 'role' => VSTR_ROLES[$r['co_role']] ?? '', 'reg' => VSTR_REG[$r['reg_kind']] ?? '', 'rate' => $r['rating10'] / 10, 'docs' => (int)$r['docs_ok'] === 1,
        'stamp' => (string)($r['stamp'] ?? ''), 'verified' => ($r['stamp'] ?? '') === 'verified']];   // штамп: 'verified' «Проверено по гос. реестру» | 'docs' «Документы на проверке» | ''
}
function vstrOffer(int $id): ?array {
    $r = vstrRow('SELECT o.*, c.name co_name, c.role co_role, c.reg_kind, c.reg_no, c.op_name, c.op_rto, c.inn, c.fin_guarantee, c.city co_city, c.rating10, c.reviews_n, c.docs_ok, c.reg_checked_at, ' . vstrStampSql2('c') . ' stamp
        FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . ' c ON c.id = o.company_id WHERE o.id = ? AND ' . VSTR_VISIBLE, [$id]);
    if (!$r || !vstrKindOn((string)$r['kind'])) return null;
    vstrExec('UPDATE ' . VSTR_T_OF . ' SET views = views + 1 WHERE id = ?', [$id]);
    $c = vstrCard($r);
    $c['inc'] = json_decode((string)($r['inc_json'] ?? 'null'), true) ?: ['y' => [], 'n' => []];
    $c['program'] = json_decode((string)($r['program_json'] ?? 'null'), true) ?: [];
    $c['dates'] = array_map(fn($d) => ['d' => (string)($d['d'] ?? ''), 'n' => (int)($d['n'] ?? 0), 'p' => intdiv((int)($d['p'] ?? 0), 100)], (array)json_decode((string)($r['dates_json'] ?? '[]'), true));
    $c['photos'] = array_map(fn($p) => '/uploads/travel/' . rawurlencode((string)$p), (array)json_decode((string)($r['photos_json'] ?? '[]'), true));
    $c['ksr'] = (string)($r['ksr_no'] ?? ''); $c['bus'] = (string)($r['bus_license'] ?? '');
    $c['abroad'] = in_array('abroad', $c['tags'], true);
    $c['co'] += ['reg_no' => (string)$r['reg_no'], 'op' => $r['op_name'] ? $r['op_name'] . ($r['op_rto'] ? ', ' . $r['op_rto'] : '') : '', 'inn' => (string)$r['inn'],
        'fin' => (string)($r['fin_guarantee'] ?? ''), 'city' => (string)($r['co_city'] ?? ''), 'reviews' => (int)$r['reviews_n'], 'checked' => vslMsk($r['reg_checked_at'], 'd.m.Y')];
    return $c;
}
function vstrCompany(int $id): ?array {
    $r = vstrRow('SELECT * FROM ' . VSTR_T_CO . " WHERE id = ? AND status = 'ok' AND reg_ok = 1", [$id]);
    if (!$r) return null;
    $offers = vstrRows('SELECT o.*, c.name co_name, c.role co_role, c.reg_kind, c.reg_no, c.rating10, c.reviews_n, c.docs_ok, ' . vstrStampSql2('c') . ' stamp FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO
        . ' c ON c.id = o.company_id WHERE o.company_id = ? AND ' . VSTR_VISIBLE . ' ORDER BY o.first_date IS NULL, o.first_date LIMIT 60', [$id]);
    return ['id' => (int)$r['id'], 'n' => (string)$r['name'], 'role' => VSTR_ROLES[$r['role']] ?? '', 'reg' => VSTR_REG[$r['reg_kind']] ?? '', 'reg_no' => (string)$r['reg_no'],
        'op' => $r['op_name'] ? $r['op_name'] . ($r['op_rto'] ? ', ' . $r['op_rto'] : '') : '', 'inn' => (string)$r['inn'], 'fin' => (string)($r['fin_guarantee'] ?? ''),
        'city' => (string)($r['city'] ?? ''), 'since' => substr((string)$r['created_at'], 0, 4), 'rate' => $r['rating10'] / 10, 'reviews' => (int)$r['reviews_n'],
        'docs' => (int)$r['docs_ok'] === 1, 'checked' => vslMsk($r['reg_checked_at'], 'd.m.Y'), 'offers' => array_map('vstrCard', $offers),
        'stamp' => vstrCompanyVerified((int)$r['id']) ? 'verified' : ((int)$r['docs_ok'] === 0 && !empty($r['docs_json']) && $r['docs_json'] !== '[]' ? 'docs' : '')];
}
/** Подборки для витрины: [{code,title,sub,items[]}] — по 8 карточек, кеш 5 минут (общий для всех, без персональных данных). */
function vstrCollections(string $city): array {
    $out = [];
    foreach (vstrRows('SELECT code, title, sub, rule_json FROM ' . VSTR_T_COL . ' WHERE enabled = 1 ORDER BY sort LIMIT 10') as $c) {
        $rule = json_decode((string)$c['rule_json'], true) ?: [];
        $f = ['kind' => 'all', 'sort' => 'pop'];
        if (!empty($rule['tag'])) $f['pick'] = (string)$rule['tag'];
        if (($rule['from'] ?? '') === '$city') { if ($city === '') continue; $f['pick'] = 'city'; $f['from'] = $city; }
        $res = vstrCacheGet('col:' . $c['code'] . ':' . vstrNorm($city), 300, fn() => vstrSearch($f));
        if ($res['items']) $out[] = ['code' => $c['code'], 'title' => $c['title'], 'sub' => (string)$c['sub'], 'items' => array_slice($res['items'], 0, 8)];
    }
    return $out;
}

/* ---------------- переходы и обращения ---------------- */
function vstrSubId(): string { return bin2hex(random_bytes(8)); }
function vstrUserHash(): string { return substr(hash('sha256', (string)getenv('VS_RATE_SALT') . date('Ymd') . (string)($_SERVER['REMOTE_ADDR'] ?? '')), 0, 16); }
function vstrClick(string $kind, array $x): string {
    $sub = vstrSubId();
    vstrExec('INSERT INTO ' . VSTR_T_CL . ' (kind, partner_id, offer_id, company_id, sub_id, r_from, r_to, user_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        [$kind, $x['partner_id'] ?? null, $x['offer_id'] ?? null, $x['company_id'] ?? null, $sub, $x['from'] ?? null, $x['to'] ?? null, vstrUserHash()]);
    return $sub;
}
/** Нажатие «Написать/Показать телефон/Сайт компании». Возвращает то, что нужно показать (телефон — только по нажатию, сайт — только http(s)). */
function vstrContact(int $offerId, string $how): array {
    $r = vstrRow('SELECT o.id, o.company_id, c.phone_e164, c.site_url, c.user_id FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . ' c ON c.id = o.company_id WHERE o.id = ? AND ' . VSTR_VISIBLE, [$offerId]);
    if (!$r) vslErr(404, 'NOT_FOUND', 'Предложение не найдено');
    vstrExec('UPDATE ' . VSTR_T_OF . ' SET contacts = contacts + 1 WHERE id = ?', [$offerId]);
    vstrClick(['chat' => 'offer_chat', 'phone' => 'offer_phone', 'site' => 'offer_site'][$how], ['offer_id' => $offerId, 'company_id' => (int)$r['company_id']]);
    if ($how === 'phone') return ['phone' => function_exists('vslPhoneShow') ? vslPhoneShow($r['phone_e164']) : (string)$r['phone_e164']];   // АДАПТЕР 42: подменный номер, если включён
    if ($how === 'site') { $u = (string)$r['site_url']; return ['url' => preg_match('~^https?://[^\s<>"\']{3,190}$~i', $u) ? $u : '']; }
    return ['chat' => '/account/messages/?to=' . (int)$r['user_id'] . '&travel=' . $offerId];   // АДАПТЕР 08: адрес нового диалога
}

/* ---------------- кеш (БД; файлы не нужны) ---------------- */
function vstrCacheGet(string $key, int $ttl, callable $fn, bool $staleOk = true) {
    $k = sha1($key);
    $row = vstrRow('SELECT v, exp_at > UTC_TIMESTAMP() fresh, made_at FROM ' . VSTR_T_CA . ' WHERE k = ?', [$k]);
    if ($row && (int)$row['fresh'] === 1) return json_decode((string)$row['v'], true);
    try { $v = $fn(); }
    catch (Throwable $e) { if ($row && $staleOk) { $old = json_decode((string)$row['v'], true); if (is_array($old)) $old['stale_at'] = vslMsk($row['made_at'], 'H:i'); return $old; } throw $e; }
    vstrExec('REPLACE INTO ' . VSTR_T_CA . ' (k, v, exp_at, made_at) VALUES (?, ?, UTC_TIMESTAMP() + INTERVAL ? SECOND, UTC_TIMESTAMP())', [$k, json_encode($v, JSON_UNESCAPED_UNICODE), $ttl]);
    return $v;
}

/* ---------------- доступность полосы на главной (порог) ---------------- */
function vstrStripOn(): bool {
    if (!vstrOn() || !vstrFlag('home_strip')) return false;
    $n = vstrCacheGet('strip_counts', 600, fn() => ['o' => (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . ' c ON c.id = o.company_id WHERE ' . VSTR_VISIBLE),
        'c' => (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_CO . " WHERE status = 'ok' AND reg_ok = 1")]);
    return $n['o'] >= vstrNum('min_offers_strip') && $n['c'] >= vstrNum('min_cos_strip');
}

/** ЕДИНОЕ условие штампа «Проверено по гос. реестру» (КОНТРАКТ с ботом «Сторож реестров», patch/КОНТРАКТ_verified_штамп.txt):
 *  компания проверена модератором (status='ok'), запись в реестре подтверждена последней сверкой (reg_ok=1), сверка не старше 35 дней
 *  и нет открытой пометки «реестр» от Сторожа (vs_travel_flag kind='registry'). Любое «нет» — штампа нет. $c — алиас таблицы компаний в запросе. */
function vstrVerifiedSql(string $c = 'c'): string {
    return "($c.status = 'ok' AND $c.reg_ok = 1 AND $c.reg_match = 1 AND $c.inn_status = 'active' AND $c.docs_ok = 1"      // 19.10 ужесточено: 100 % совпадение + ИНН действует + документы подтвердил модератор
        . " AND ($c.role <> 'operator' OR $c.fin_until >= UTC_DATE())"                                                    // туроператор: финобеспечение действует
        . " AND $c.reg_checked_at > UTC_TIMESTAMP() - INTERVAL 35 DAY AND NOT EXISTS (SELECT 1 FROM " . VSTR_T_FL . " f WHERE f.company_id = $c.id AND f.kind = 'registry' AND f.status = 'open'))";
}
/** Уровень штампа в SQL ('verified' | 'docs' | '') — без подключения VsTravelRegistry.php. */
function vstrStampSql2(string $c = 'c'): string {
    return "(CASE WHEN " . vstrVerifiedSql($c) . " THEN 'verified' WHEN $c.docs_json IS NOT NULL AND JSON_LENGTH($c.docs_json) > 0 AND $c.docs_ok = 0 THEN 'docs' ELSE '' END)";
}
function vstrCompanyVerified(int $companyId): bool {
    return $companyId > 0 && (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_CO . ' c WHERE c.id = ? AND ' . vstrVerifiedSql('c'), [$companyId]) === 1;
}

/** Данные для полосы «Талон+» на главной (travel/home-strip.html.txt): город посетителя и до 5 направлений ИЗ этого города:
 *  [{place:'СОЧИ', from_rub:4900, verified:true}, …]. Цена «от» — реальная минимальная по направлению; verified — у компании ЭТОГО минимального предложения
 *  (vstrVerifiedSql). Нет направлений из города — общие направления и city_known=false (подпись «отправление»). Кеш 10 минут на город. Нет данных — dest пустой (полосу не выводить). */
function vstrStripData(string $city): array {
    $city = $city !== '' ? mb_substr($city, 0, 60) : 'Москва';
    return vstrCacheGet('strip2:' . vstrNorm($city), 600, function () use ($city) {
        $q = 'SELECT x.place, x.price_kop, x.verified FROM (SELECT o.place, o.price_kop, ' . vstrVerifiedSql('c') . ' verified,
                ROW_NUMBER() OVER (PARTITION BY o.place ORDER BY o.price_kop, ' . vstrVerifiedSql('c') . ' DESC) rn, COUNT(*) OVER (PARTITION BY o.place) n
              FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . ' c ON c.id = o.company_id WHERE ' . VSTR_VISIBLE . '%s) x WHERE x.rn = 1 ORDER BY x.n DESC, x.price_kop LIMIT 5';
        $rows = vstrRows(sprintf($q, ' AND o.from_norm = ?'), [vstrNorm($city)]); $known = (bool)$rows;
        if (!$rows) $rows = vstrRows(sprintf($q, ''));
        $dest = array_map(fn($r) => ['place' => mb_strtoupper(trim(explode(',', (string)$r['place'])[0])), 'from_rub' => intdiv((int)$r['price_kop'], 100), 'verified' => (int)$r['verified'] === 1], $rows);
        $launch = (string)(vstrCfgAll()['launched_at'] ?? '');
        return ['city' => mb_strtoupper($city), 'city_known' => $known, 'dest' => $dest, 'is_new' => $launch === '' || strtotime($launch) > time() - 60 * 86400];
    });
}

/** Касса 26 после успешной оплаты заказа travel_* вызывает это (patch/EDITS п. 26.2). Повтор безопасен (по номеру заказа в журнале). Деньги здесь не считаются — только срок услуги. */
function vstrPaid(int $orderId, string $productType, int $offerId, array $meta = []): void {
    if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_LOG . " WHERE action = 'paid' AND object = ?", ['order' . $orderId]) > 0) return;
    if ($productType === 'travel_pack') {                                                            // ПРИЁМКА 19.10: тариф на месяц, срок продлевается от даты окончания
        $co = (int)($meta['company_id'] ?? 0); $plan = in_array($meta['plan'] ?? '', ['p30', 'p100'], true) ? (string)$meta['plan'] : '';
        if ($co <= 0 || $plan === '') { vstrAlert('travel.bot_failed', ['bot' => 'kassa', 'order' => $orderId]); return; }   // без данных тариф не включаем — человек разберёт
        vstrExec('UPDATE ' . VSTR_T_CO . " SET plan_until = DATE_ADD(IF(plan = ? AND plan_until >= UTC_DATE(), plan_until, UTC_DATE()), INTERVAL 1 MONTH), plan = ? WHERE id = ?", [$plan, $plan, $co]);
        // вернуть предложения, снятые ботом по окончании прошлого тарифа (в пределах нового лимита)
        $room = ($plan === 'p100' ? 100 : 30) - (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_OF . " WHERE company_id = ? AND status IN ('review','active')", [$co]);
        if ($room > 0) vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'active', reject_reason = NULL WHERE company_id = ? AND status = 'hidden' AND reject_reason LIKE 'Тариф закончился%' ORDER BY id LIMIT " . min(100, $room), [$co]);
        vstrLog(null, 'paid', 'order' . $orderId, ['type' => $productType, 'co' => $co, 'plan' => $plan], 'kassa');
        return;
    }
    if ($productType === 'travel_vip') vstrExec('UPDATE ' . VSTR_T_OF . ' SET vip_until = GREATEST(COALESCE(vip_until, UTC_TIMESTAMP()), UTC_TIMESTAMP()) + INTERVAL 7 DAY WHERE id = ?', [$offerId]);
    elseif ($productType === 'travel_bump') vstrExec('UPDATE ' . VSTR_T_OF . ' SET bumped_at = UTC_TIMESTAMP() WHERE id = ?', [$offerId]);
    elseif ($productType === 'travel_hot') {
        vstrExec('UPDATE ' . VSTR_T_OF . ' SET hot_until = GREATEST(COALESCE(hot_until, UTC_TIMESTAMP()), UTC_TIMESTAMP()) + INTERVAL 3 DAY WHERE id = ?', [$offerId]);
        vstrExec('UPDATE ' . VSTR_T_OF . " SET tags = TRIM(BOTH ',' FROM CONCAT(tags, ',hot')) WHERE id = ? AND NOT FIND_IN_SET('hot', tags)", [$offerId]);
    }
    vstrLog(null, 'paid', 'order' . $orderId, ['type' => $productType, 'offer' => $offerId], 'kassa');
}
/** ПРИЁМКА 19.10. Касса 26 после ПОЛНОГО возврата заказа travel_* вызывает это (EDITS п. 26.4): услуга снимается — VIP и «Горящие» убираются
 *  (срок уменьшается на оплаченный период; если он был единственным — сразу), тариф укорачивается на месяц. Чек возврата пробивает Касса/70, деньги здесь
 *  не считаются. Повтор безопасен (журнал), без предшествующей оплаты — ничего. Частичный возврат услугу не снимает (решает человек). */
function vstrRefunded(int $orderId): void {
    if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_LOG . " WHERE action = 'refunded' AND object = ?", ['order' . $orderId]) > 0) return;
    $p = vstrRow('SELECT meta FROM ' . VSTR_T_LOG . " WHERE action = 'paid' AND object = ? ORDER BY id LIMIT 1", ['order' . $orderId]);
    if (!$p) return;
    $m = json_decode((string)$p['meta'], true) ?: []; $t = (string)($m['type'] ?? ''); $of = (int)($m['offer'] ?? 0);
    if ($t === 'travel_vip' && $of) vstrExec('UPDATE ' . VSTR_T_OF . ' SET vip_until = IF(vip_until - INTERVAL 7 DAY > UTC_TIMESTAMP(), vip_until - INTERVAL 7 DAY, NULL) WHERE id = ?', [$of]);
    elseif ($t === 'travel_hot' && $of) {
        vstrExec('UPDATE ' . VSTR_T_OF . ' SET hot_until = IF(hot_until - INTERVAL 3 DAY > UTC_TIMESTAMP(), hot_until - INTERVAL 3 DAY, NULL) WHERE id = ?', [$of]);
        vstrExec('UPDATE ' . VSTR_T_OF . " SET tags = TRIM(BOTH ',' FROM REPLACE(CONCAT(',', tags, ','), ',hot,', ',')) WHERE id = ? AND hot_until IS NULL AND (old_price_kop IS NULL OR first_date > UTC_DATE() + INTERVAL 21 DAY)", [$of]);   // «горящий» по цене (снижена + выезд ≤ 3 нед.) остаётся
    } elseif ($t === 'travel_pack' && !empty($m['co'])) vstrExec('UPDATE ' . VSTR_T_CO . " SET plan_until = IF(plan_until - INTERVAL 1 MONTH >= UTC_DATE(), plan_until - INTERVAL 1 MONTH, NULL), plan = IF(plan_until IS NULL, 'base', plan) WHERE id = ?", [(int)$m['co']]);
    vstrLog(null, 'refunded', 'order' . $orderId, ['type' => $t, 'offer' => $of], 'kassa');
}

/* ---------------- строки КУДиР для 31/70 (только поступления партнёров; оплаты размещения 31 берёт из vs_orders сам) ---------------- */
/** [['date'=>'Y-m-d','doc'=>'п/п № … от …','what'=>'Вознаграждение по партнёрской программе …, акт № …','income_kop'=>…], …] за период по дате ПОСТУПЛЕНИЯ. */
function vstrKudirRows(string $from, string $to): array {
    $out = [];
    // ПРИЁМКА 19.10: строка КУДиР = каждое поступление (п/п) в день поступления; частичные оплаты — отдельными строками, ничего не затирается.
    // Доход строки = сумма п/п; у ПОСЛЕДНЕГО поступления по акту + удержание сети (Б − все поступления): удержание доход не уменьшает (УСН).
    foreach (vstrRows('SELECT x.*, s.act_no, s.act_date, p.title FROM ' . VSTR_T_SP . ' x JOIN ' . VSTR_T_ST . ' s ON s.id = x.settle_id JOIN ' . VSTR_T_PA . ' p ON p.id = x.partner_id
        WHERE x.received_at BETWEEN ? AND ? ORDER BY x.received_at, x.id', [$from, $to]) as $r)
        $out[] = ['date' => $r['received_at'], 'doc' => 'п/п № ' . $r['pay_doc'], 'what' => 'Вознаграждение по партнёрской программе «' . $r['title'] . '» за ' . $r['period'] . ($r['act_no'] ? ', акт № ' . $r['act_no'] . ($r['act_date'] ? ' от ' . date('d.m.Y', strtotime((string)$r['act_date'])) : '') : '') . ((int)$r['is_final'] === 1 ? '' : ' (часть)'),
            'income_kop' => (int)$r['amount_kop'] + (int)$r['withheld_kop'], 'withheld_kop' => (int)$r['withheld_kop'], 'code' => 'travel_partner_commission'];
    return $out;
}

/* ---------------- проверка реестров (АДАПТЕР) ---------------- */
/** Поиск записи в реестре. Официальных открытых API у реестров может не быть — тогда функция возвращает null, и модератор проверяет вручную по ссылке.
 *  Если Виктор найдёт открытую выгрузку (например, открытые данные реестра средств размещения) — подключить здесь, вернуть ['found'=>bool,'name'=>…,'inn'=>…]. */
function vstrRegistryLookup(string $kind, string $no, string $inn, string $name = ''): ?array {
    if (function_exists('vsTravelRegistryLookupSite')) return vsTravelRegistryLookupSite($kind, $no, $inn);   // АДАПТЕР сайта
    if (function_exists('vstrRegistryLocal')) return vstrRegistryLocal($kind, $no, $inn, $name);             // официальная выгрузка открытых данных (VsTravelRegistry.php)
    return null;
}
/** Куда смотреть человеку (официальные страницы поиска; адреса — сверить на этапе 0). */
const VSTR_REG_LINKS = [
    'rto' => 'https://tourism.gov.ru/operators/',
    'agent' => 'https://tourism.gov.ru/agents/',
    'ksr' => 'https://fsa.gov.ru/',
    'bus' => 'https://rostransnadzor.gov.ru/',
    'guide' => 'https://tourism.gov.ru/',
];

