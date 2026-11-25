<?php
/**
 * ВикСейл — пакет 72 «Путешествия». БОТЫ раздела (запускает Диспетчер ботов 56 по реестру; можно и строкой crontab). Добавка 19.10 — консилиум ботов.
 *   php cron/travel-bots.php admin      — ГЛАВНЫЙ «Администратор Путешествий»  каждые 5 мин   (пульс 9 ботов, самоисправление, тревоги 62, письма компаниям одним дайджестом 9–21 МСК)
 *   php cron/travel-bots.php report     — «Отчёт дня» главного бота            08:05          (сводка Владельцу: штуки и статусы, БЕЗ рублей)
 *   php cron/travel-bots.php suggest    — «Подсказка мест»                     04:10          (импорт data/travel_places.json, справочник для браузера)
 *   php cron/travel-bots.php routes     — «Маршруты»                           каждый час :35 (популярность мест и направлений)
 *   php cron/travel-bots.php partners   — «Синхронизация партнёров»            каждые 15 мин  (пульс партнёров, прогрев цен, раз в сутки — отчёт о заказах)
 *   php cron/travel-bots.php moder      — «Модератор Путешествий»              каждые 10 мин  (только НОВЫЕ предложения: запреты, контакты, реестры, дубль у той же компании)
 *   php cron/travel-bots.php registry   — «Сторож реестров»                    каждый час :07 (новые анкеты); 03:07 — полная перепроверка (официальные выгрузки открытых данных → сверка номер+ИНН+название, статус ИНН; исключение → штамп снят и скрытие; стоп-кран; выписка в журнал)
 *   php cron/travel-bots.php fresh      — «Актуальность»                       00:20 и 10:00  (ночью — прошедшие даты; днём — напоминания компаниям, старые цены)
 *   php cron/travel-bots.php complaints — «Жалобы Путешествий»                 каждые 15 мин  (вес жалоб, временное скрытие по порогу, срок ответа человека)
 *   php cron/travel-bots.php fraud      — «Анти-дубли и анти-фрод»             02:30          (только ПОМЕТКИ человеку: дубли между компаниями, низкая цена, один телефон)
 *   php cron/travel-bots.php docs       — «Проверка документов» (этап 2)      каждые 5 мин   (п. 45: независимая перепроверка файлов туркомпаний из карантина, только потом — модератору)
 *   php cron/travel-bots.php reputation — «Репутация»                         01:40          (п. 38: рейтинг и число отзывов из открытых карточек, robots.txt, 1 запрос/20 с на сайт)
 *   php cron/travel-bots.php tariffs    — «Тарифы»                            каждые 10 мин; 06:10 пересчёт  (разбор тарифов партнёров (правила А), пересчёт ожидаемого по нашим ставкам)
 *   php cron/travel-bots.php sverka     — «Сверка»                            каждые 10 мин (:05); 06:40     (НЕЗАВИСИМО: правила Б и свой пересчёт; расходится с «Тарифами» или с отчётом партнёра — тревога)
 *   php cron/travel-bots.php finance    — «Финансы Путешествий»                06:20          (ожидаемые комиссии, акты, метки, оплаты без чека — только считает)
 * Лёгкие: GET_LOCK (второй экземпляр не стартует), пачки с LIMIT, бюджет времени (40 с; Сторож — 100 с), продолжение со следующего запуска.
 * Денег не двигают, окончательных решений не принимают: скрытие обратимо (не удаление), блокировка и возвраты — только человек.
 * Персональных данных не трогают: в ленте и тревогах — номера и числа; жалобщик компании не показывается никогда.
 */
declare(strict_types=1);
if (PHP_SAPI !== 'cli') { http_response_code(404); exit; }
$_SERVER['DOCUMENT_ROOT'] = $_SERVER['DOCUMENT_ROOT'] ?: dirname(__DIR__);                    // АДАПТЕР: корень сайта
define('VSL_NO_JSON', true);
require_once $_SERVER['DOCUMENT_ROOT'] . '/api/v7/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsCitySuggest.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dlv/VsDlvSys.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravel.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelPartners.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelSuggest.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelDocShield.php';                       // п. 45: щит документов (этап 2)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelReputation.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelTariffs.php';                         // тарифы партнёров: «Тарифы» и «Сверка» (19.10)                      // п. 38: бот «Репутация»
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelRegistry.php';                        // реестры и штамп (19.10)
ini_set('max_execution_time', '120');

/** бот => минут без пульса до тревоги (запас ×2 к расписанию) */
const VSTR_BOTS = ['suggest' => 1500, 'routes' => 120, 'partners' => 30, 'moder' => 20, 'registry' => 150, 'fresh' => 800,
    'complaints' => 30, 'fraud' => 1500, 'finance' => 1500, 'report' => 1500, 'docs' => 15, 'reputation' => 1500, 'tariffs' => 30, 'sverka' => 30, 'admin' => 10];
const VSTR_BOT_T = ['suggest' => 'Подсказка мест', 'routes' => 'Маршруты', 'partners' => 'Синхронизация партнёров', 'moder' => 'Модератор', 'registry' => 'Сторож реестров',
    'fresh' => 'Актуальность', 'complaints' => 'Жалобы', 'fraud' => 'Анти-фрод', 'finance' => 'Финансы', 'report' => 'Отчёт дня', 'docs' => 'Проверка документов', 'reputation' => 'Репутация', 'tariffs' => 'Тарифы', 'sverka' => 'Сверка', 'admin' => 'Администратор'];
$bot = $argv[1] ?? '';
if (!isset(VSTR_BOTS[$bot])) { fwrite(STDERR, 'usage: travel-bots.php ' . implode('|', array_keys(VSTR_BOTS)) . "\n"); exit(2); }
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/bots/VsBotReport.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/bots/VsBotReport.php';   // 19-10: отчёт главному боту (62\ПРАВИЛА ОТЧЁТОВ БОТОВ)
$vsbCode = 'travel_' . $bot;                                                                                 // код в реестре ботов 56: travel_admin … travel_tariffs
if (function_exists('vsBotStart') && !vsBotStart($vsbCode)) exit(0);                                        // отключён после 3 сбоев или человеком — ждёт «Включить» (своё правило 72 «off.*» ниже — то же самое)
$pdo = vstrDb();
if ((int)$pdo->query("SELECT GET_LOCK('vs_travel_bot_$bot', 0)")->fetchColumn() !== 1) exit(0);   // уже работает — молча выходим
$t0 = microtime(true);
if ($bot !== 'admin' && (vstrCfgAll()['off.' . $bot] ?? '') === '1') {                              // главный отключил бота после сбоев — ждёт человека («Боты в действии» → «Включить снова»)
    vstrSetCfg('hb.' . $bot, gmdate('c') . '|{"off":"отключён главным после сбоев"}', null); $pdo->query("SELECT RELEASE_LOCK('vs_travel_bot_$bot')"); exit(0);
}
$beat = function (string $b, array $res) { vstrSetCfg('hb.' . $b, gmdate('c') . '|' . mb_substr(json_encode($res, JSON_UNESCAPED_UNICODE), 0, 400), null); };
/** бюджет времени: true — пора остановиться (продолжит следующий запуск) */
$late = function (int $sec) use ($t0): bool { return microtime(true) - $t0 > $sec; };

try {
    $res = match ($bot) {
        'suggest' => botSuggest(),
        'routes' => vstrRoutesRecalc(),
        'partners' => botPartners(),
        'moder' => botModer($late),
        'registry' => botRegistry($late),
        'fresh' => botFresh(),
        'complaints' => botComplaints(),
        'fraud' => botFraud($late),
        'finance' => botFinance(),
        'docs' => botDocs(),
        'reputation' => vstrRepRun($late),
        'tariffs' => botTariffs($late),
        'sverka' => botSverka($late),
        'report' => botReport(),
        'admin' => botAdmin(),
    };
    $res['ms'] = (int)((microtime(true) - $t0) * 1000);
    $beat($bot, $res);
    if (($n = (int)(vstrCfgAll()['err.' . $bot] ?? 0)) > 0) vstrSetCfg('err.' . $bot, '0', null);        // удачный запуск — счётчик сбоев в ноль
    if (function_exists('vsBotReport')) vsBotReport($vsbCode, 'ok', $res, 0, null, 'бот Путешествий: ' . (VSTR_BOT_T[$bot] ?? $bot));   // 19-10: отчёт (был vsBotPulse)
} catch (Throwable $e) {
    error_log('travel72 bot ' . $bot . ': ' . $e->getMessage());
    if (function_exists('vsBotReport')) vsBotReport($vsbCode, 'fail', 0, 1, null, get_class($e));   // 19-10: отчёт о сбое (был vsBotPulse)
    vstrAlert('travel.bot_failed', ['bot' => $bot]);
    try { vstrSetCfg('err.' . $bot, (string)((int)(vstrCfgAll(true)['err.' . $bot] ?? 0) + 1), null); } catch (Throwable $e2) { /* база недоступна — тревога уже ушла */ }
    exit(1);
} finally { $pdo->query("SELECT RELEASE_LOCK('vs_travel_bot_$bot')"); }

/* ---------- подсказка мест ---------- */
function botSuggest(): array {
    $f = $_SERVER['DOCUMENT_ROOT'] . '/data/travel_places.json';                                 // АДАПТЕР: путь (вне веб-корня можно)
    $h = is_file($f) ? sha1_file($f) : '';
    if ($h === '') { vstrAlert('travel.places_missing'); return ['skip' => 'no file']; }
    if ((vstrCfgAll()['places_sha'] ?? '') === $h && (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_PL) > 0) return ['same' => 1];
    $n = vstrPlacesImport($f); vstrSetCfg('places_sha', $h, null);
    vstrExec('DELETE FROM ' . VSTR_T_CA . " WHERE k = SHA1('places_dict')");
    vstrSay('suggest', 'places_import', 'Подсказка мест: справочник обновлён — ' . (is_array($n) ? (int)($n['n'] ?? 0) : (int)$n) . ' мест');
    return is_array($n) ? $n : ['n' => (int)$n];
}
/* ---------- синхронизация партнёров ---------- */
function botPartners(): array {
    $out = ['ping' => 0, 'warm' => 0, 'orders' => 0];
    foreach (vstrRows('SELECT * FROM ' . VSTR_T_PA . ' WHERE enabled = 1 LIMIT 20') as $p) {
        if (!$p['last_ok_at'] || strtotime($p['last_ok_at'] . ' UTC') < time() - 1800) {          // пульс: давно не было удачного ответа
            $r = vstrPartnerTest((int)$p['id']); $out['ping']++;
            vstrExec('UPDATE ' . VSTR_T_PA . ' SET ' . ($r['ok'] ? 'last_ok_at = UTC_TIMESTAMP(), fail_n = 0' : 'fail_n = fail_n + 1, last_err = ?') . ' WHERE id = ?', $r['ok'] ? [(int)$p['id']] : [mb_substr($r['msg'], 0, 200), (int)$p['id']]);
            if (!$r['ok'] && (int)$p['fail_n'] + 1 === 5) { vstrAlert('travel.partner_down', ['pid' => (int)$p['id']]); vstrSay('partners', 'partner_down', 'Синхронизация: партнёр №' . (int)$p['id'] . ' не отвечает 5 раз подряд — посетители видят сохранённые цены'); }
        }
        if ((int)date('G') === 5 && (int)date('i') < 15) {                                         // раз в сутки — отчёт о заказах по меткам
            $n = (int)(vstrPartnerSync((int)$p['id'])['n'] ?? 0); $out['orders'] += $n;
            vstrSay('partners', 'partner_orders', 'Синхронизация: партнёр №' . (int)$p['id'] . ' — получен отчёт, заказов по нашим меткам: ' . $n);
        }
    }
    foreach (['avia', 'rail'] as $k) {                                                          // прогрев цен популярных маршрутов (через 7 и 14 дней)
        if (!vstrFlag('tab_' . $k)) continue;
        foreach (array_slice(vstrTopRoutes($k, 10), 0, 6) as $r) foreach ([7, 14] as $d) {
            try { vstrPartnerSearch($k, ['from' => $r['f'], 'to' => $r['t'], 'date' => gmdate('Y-m-d', time() + $d * 86400), 'adults' => 1]); $out['warm']++; } catch (Throwable $e) { /* дальше */ }
        }
    }
    vstrExec('DELETE FROM ' . VSTR_T_CA . ' WHERE exp_at < UTC_TIMESTAMP() - INTERVAL 1 DAY LIMIT 2000');
    return $out;
}
/* ---------- модератор: только НОВЫЕ предложения ---------- */
const VSTR_BAD_WORDS = ['оплата на карту', 'переведите на карту', 'только наличными', 'без договора', 'паспорт в личку', 'скиньте паспорт', 'гарантированная виза', 'без визы в любую страну'];
function botModer(callable $late): array {
    $out = ['checked' => 0, 'rejected' => 0, 'doubt' => 0, 'clean' => 0];
    if (!vstrFlag('robot_moder')) return ['off' => 1];
    foreach (vstrRows('SELECT o.*, c.status cst, c.reg_ok FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . " c ON c.id = o.company_id WHERE o.status = 'review' AND o.robot_json IS NULL ORDER BY o.id LIMIT 100") as $o) {
        if ($late(40)) break;
        $why = []; $hard = [];
        if ($o['cst'] !== 'ok' || (int)$o['reg_ok'] !== 1) $why[] = 'компания не проверена';
        $text = mb_strtolower($o['title'] . ' ' . $o['place'] . ' ' . (string)$o['inc_json'] . ' ' . (string)$o['program_json']);
        foreach (VSTR_BAD_WORDS as $w) if (str_contains($text, $w)) $hard[] = 'запрещено: «' . $w . '»';
        if (preg_match('/(\+7|8)[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}|https?:\/\/|@[a-z0-9_]{4,}/iu', $text)) $hard[] = 'контакты или ссылка в тексте';
        if ($o['kind'] === 'stay' && trim((string)$o['ksr_no']) === '') $hard[] = 'жильё без номера в реестре средств размещения';
        if ($o['kind'] === 'bus' && trim((string)$o['bus_license']) === '') $hard[] = 'нет лицензии на перевозки';
        if ((int)$o['price_kop'] < 50000) $why[] = 'подозрительно низкая цена';
        if ($o['old_price_kop'] && (int)$o['old_price_kop'] <= (int)$o['price_kop']) $hard[] = '«прежняя цена» не больше текущей';
        if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_OF . " WHERE company_id = ? AND id <> ? AND title = ? AND status IN ('active','review')", [$o['company_id'], $o['id'], $o['title']]) > 0) $why[] = 'похоже на дубль';
        if (str_contains((string)$o['tags'], 'abroad') && function_exists('vsTravelDangerCountry') && vsTravelDangerCountry((string)$o['country'])) $why[] = 'направление с предупреждением МИД';   // АДАПТЕР: список вносит модератор
        $verdict = $hard ? 'reject' : ($why ? 'doubt' : 'clean');
        vstrExec('UPDATE ' . VSTR_T_OF . ' SET robot_json = ?' . ($hard ? ", status = 'rejected', reject_reason = ?" : ($verdict === 'clean' && vstrFlag('publish_before') && $o['cst'] === 'ok' ? ", status = 'active'" : '')) . ' WHERE id = ?',
            $hard ? [json_encode(['v' => $verdict, 'why' => array_merge($hard, $why)], JSON_UNESCAPED_UNICODE), 'Бот-модератор: ' . implode('; ', $hard), $o['id']] : [json_encode(['v' => $verdict, 'why' => $why], JSON_UNESCAPED_UNICODE), $o['id']]);
        $out['checked']++; $out[$verdict === 'reject' ? 'rejected' : $verdict]++;
        $no = 'предложение №' . (int)$o['id'];
        if ($hard) { vstrSay('moder', 'reject', 'Модератор: ' . $no . ' отклонено — ' . implode('; ', $hard), 'of' . $o['id']);
            vstrNotice((int)$o['company_id'], 'moder', 'В ' . $no . ' нашли: ' . implode('; ', $hard) . '. Исправьте и отправьте снова — проверка займёт до суток. Пока оно не видно в поиске.'); }
        elseif ($why) vstrSay('moder', 'doubt', 'Модератор: ' . $no . ' — сомнение (' . implode('; ', $why) . '), передано человеку', 'of' . $o['id']);
        else vstrSay('moder', 'clean', 'Модератор: ' . $no . ' чистое — ' . (vstrFlag('publish_before') && $o['cst'] === 'ok' ? 'опубликовано' : 'ждёт одобрения человека'), 'of' . $o['id']);
    }
    $lateN = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_OF . " WHERE status = 'review' AND created_at < UTC_TIMESTAMP() - INTERVAL 24 HOUR");
    if ($lateN) vstrAlert('travel.review_late', ['n' => $lateN]);
    return $out;
}
/* ---------- Сторож реестров ---------- */
function botRegistry(callable $late): array {
    $out = ['checked' => 0, 'ok' => 0, 'match' => 0, 'miss' => 0, 'hidden' => 0, 'closed' => 0, 'manual' => 0, 'skip' => 0, 'files' => []];
    if (!vstrFlag('registry_watch')) return ['off' => 1];
    $night = (int)date('G') === 3;
    if ($night) foreach (array_keys(VSTR_REG_KINDS) as $k) { if ($late(60)) break; $out['files'][$k] = vstrRegistryRefresh($k); }   // официальные выгрузки (если изменились)
    /** одна сверка: запись в реестре + ИНН; результат — в анкету и в журнал (выписка с отпечатком). null — автоматически нельзя (вручную). */
    $check = function (array $c, bool $isNew = false) use (&$out): ?array {
        $r = vstrRegistryLookup((string)$c['reg_kind'], (string)$c['reg_no'], (string)$c['inn'], (string)$c['name']);
        $inn = vstrInnStatus((string)$c['inn']) ?? vstrInnLocal((string)$c['inn']);
        if ($r === null) return null;
        $found = !empty($r['found']) && $inn !== 'closed'; $match = $found && !empty($r['match']) && $inn === 'active';
        // ПРИЁМКА 19.10: у одобренной компании промах НЕ обнуляет reg_ok сразу (иначе предложения пропадали с 1-го промаха в обход «3 промахов»,
        // стоп-крана и выключателя «Автоскрытие»). Штамп снимается сразу (reg_match = 0), скрытие — только ниже через $toHide.
        $regOk = ($found || $isNew) ? 'reg_ok = ' . ($found ? 1 : 0) : 'reg_ok = reg_ok';
        vstrExec('UPDATE ' . VSTR_T_CO . " SET $regOk, reg_match = ?, reg_name = ?, reg_src = 'auto', inn_status = ?, reg_checked_at = UTC_TIMESTAMP()"
            . (!empty($r['fin_until']) ? ', fin_until = ?' : '') . ($found ? ', reg_fail_n = 0' : '') . ' WHERE id = ?',
            array_merge([$match ? 1 : 0, mb_substr((string)($r['name'] ?? ''), 0, 255) ?: null, $inn ?? 'unknown'], !empty($r['fin_until']) ? [$r['fin_until']] : [], [$c['id']]));
        vstrLog(null, 'reg_check', 'co' . $c['id'], ['found' => $found ? 1 : 0, 'match' => $match ? 1 : 0, 'why' => $r['why'] ?? '', 'src' => $c['reg_kind'], 'inn' => $inn, 'at' => gmdate('c'),
            'proof' => sha1(json_encode([$c['reg_kind'], $c['reg_no'], $c['inn'], $r, $inn, gmdate('c')]))], 'registry');   // выписка для споров: что, когда, отпечаток
        $out['checked']++; if ($found) $out['ok']++; if ($match) $out['match']++; if ($inn === 'closed') $out['closed']++;
        return $r + ['ok' => $found, 'm' => $match, 'inn' => $inn];
    };
    // каждый час: НОВЫЕ анкеты — подсказка модератору до одобрения (одобряет и подтверждает документы человек)
    foreach (vstrRows('SELECT id, name, reg_kind, reg_no, inn FROM ' . VSTR_T_CO . " WHERE status IN ('new','checking') AND reg_checked_at IS NULL ORDER BY id LIMIT 20") as $c) {
        $x = $check($c, true); $reg = VSTR_REG[$c['reg_kind']] ?? 'реестр';
        if ($x === null) { $out['manual']++; vstrExec('UPDATE ' . VSTR_T_CO . ' SET reg_checked_at = UTC_TIMESTAMP(), reg_ok = 0 WHERE id = ?', [$c['id']]);
            vstrFlagAdd('registry', 0, (int)$c['id'], 'registry', 'Новая компания №' . $c['id'] . ': выгрузки «' . $reg . '» нет — сверить вручную по ссылке и документам, затем «Подтвердить по реестру».');
            vstrSay('registry', 'reg_manual', 'Сторож реестров: новая компания №' . $c['id'] . ' — автоматической выгрузки «' . $reg . '» нет, модератору «сверить вручную»', 'co' . $c['id']); continue; }
        vstrSay('registry', 'reg_new', 'Сторож реестров: новая компания №' . $c['id'] . ' — «' . $reg . '»: ' . ($x['m'] ? 'номер, ИНН и название совпали, ИНН действует — модератору проверить документы'
            : ($x['ok'] ? 'запись есть, но ' . ($x['inn'] !== 'active' ? 'статус ИНН не подтверждён' : ($x['why'] ?? 'не всё совпало')) . ' — модератору' : 'не найдена (' . ($x['why'] ?? '') . ') — модератору с пометкой')), 'co' . $c['id']);
        if (!$x['m']) vstrFlagAdd('registry', 0, (int)$c['id'], 'registry', 'Новая компания №' . $c['id'] . ': ' . ($x['ok'] ? 'совпало не всё — ' : 'не найдена — ') . ($x['why'] ?? '') . '. Сверить вручную.');
    }
    if (!$night) return $out;                                                                        // полная перепроверка — только ночью
    $all = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_CO . " WHERE status = 'ok'");
    $stop = max(1, (int)ceil($all * vstrNum('stop_pct') / 100));
    $toHide = []; $manual = 0;
    foreach (vstrRows('SELECT id, name, reg_kind, reg_no, inn, reg_fail_n, reg_match FROM ' . VSTR_T_CO . " WHERE status = 'ok' ORDER BY reg_checked_at IS NOT NULL, reg_checked_at LIMIT " . vstrNum('registry_batch')) as $c) {
        if ($late(100)) break;
        $x = $check($c);
        if ($x === null) { $manual++; continue; }                                                    // выгрузки нет / устарела — не промах; штамп сам уйдёт через 35 дней без сверки
        $what = $x['inn'] === 'closed' ? 'ИНН компании значится закрытым' : (!empty($x['excluded']) ? 'запись в реестре «' . (VSTR_REG[$c['reg_kind']] ?? '') . '» исключена или не действует' : 'не нашли запись «' . (VSTR_REG[$c['reg_kind']] ?? 'реестр') . '» по номеру из анкеты');
        if ($x['ok']) {
            if ((int)$c['reg_match'] === 1 && !$x['m']) { vstrFlagAdd('registry', 0, (int)$c['id'], 'registry', 'Компания №' . $c['id'] . ': запись есть, но ' . ($x['why'] ?? 'не всё совпало') . ' — штамп снят до проверки.');
                vstrSay('registry', 'stamp_off', 'Сторож реестров: компания №' . $c['id'] . ' — ' . ($x['why'] ?? 'не всё совпало') . ', штамп «Проверено по гос. реестру» снят до проверки', 'co' . $c['id']); }
            continue;
        }
        $n = (int)$c['reg_fail_n'] + 1; $out['miss']++;
        vstrExec('UPDATE ' . VSTR_T_CO . ' SET reg_fail_n = ? WHERE id = ?', [$n, $c['id']]);
        if (!empty($x['excluded']) || $x['inn'] === 'closed' || $n >= vstrNum('reg_fail_hide')) { $toHide[] = ['id' => (int)$c['id'], 'what' => $what]; continue; }   // исключение — сразу
        vstrNotice((int)$c['id'], 'registry', vstrUc($what) . '. Проверьте номер в анкете компании' . ($n >= 2 ? ' в течение 3 дней — иначе предложения временно уйдут из поиска до проверки' : '') . '. Сейчас предложения видны, штампа «Проверено» пока нет.');
        vstrSay('registry', 'reg_miss', 'Сторож реестров: компания №' . $c['id'] . ' — ' . $what . ' (промах ' . $n . ' из ' . vstrNum('reg_fail_hide') . '), штамп снят, письмо компании', 'co' . $c['id']);
    }
    if ($manual) vstrFlagAdd('registry', 0, 0, 'registry', 'Компаний без автоматической сверки этой ночью: ' . $manual . ' (нет свежей официальной выгрузки). Сверить вручную до истечения 35 дней — иначе штамп снимется.');
    $out['manual'] += $manual;
    if ($toHide && count($toHide) > $stop) {                                                         // стоп-кран: массовое «исключение» — скорее сбой выгрузки
        vstrAlert('travel.registry_mass', ['n' => count($toHide), 'limit' => $stop]);
        vstrSay('registry', 'stop_crane', 'Сторож реестров: стоп-кран — за ночь пришлось бы скрыть ' . count($toHide) . ' компаний (порог ' . $stop . '). Ничего не скрыто, нужен человек');
    } else foreach ($toHide as $c) {
        if (vstrFlag('auto_hide')) {
            vstrExec('UPDATE ' . VSTR_T_CO . ' SET reg_ok = 0, reg_match = 0 WHERE id = ?', [$c['id']]); $out['hidden']++;     // обратимо: штамп снят, предложения не удаляются
            $n = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_OF . " WHERE company_id = ? AND status = 'active'", [$c['id']]);
            vstrNotice($c['id'], 'registry', vstrUc($c['what']) . '. Предложения временно скрыты из поиска, штамп «Проверено по гос. реестру» снят. Обновите данные в анкете — модератор проверит в течение суток. Не согласны — «Не согласен» в кабинете.');
            vstrSay('registry', 'reg_hide', 'Сторож реестров: компания №' . $c['id'] . ' — ' . $c['what'] . '; штамп снят, предложения скрыты (' . $n . ' шт.), выписка сохранена', 'co' . $c['id']);
        }
        vstrFlagAdd('registry', 0, $c['id'], 'registry', 'Компания №' . $c['id'] . ': ' . $c['what'] . '. Проверить вручную по ссылке реестра, связаться с компанией.');
    }
    if ($out['hidden']) vstrAlert('travel.registry_missing', ['n' => $out['hidden']]);
    return $out;
}
/* ---------- Актуальность ---------- */
function botFresh(): array {
    $out = ['dates' => 0, 'expired' => 0, 'remind' => 0, 'hidden' => 0];
    $night = (int)date('G') < 6;
    // ночью и днём: ближайшая дата; все даты прошли — «Даты прошли» (не удаление)
    foreach (vstrRows('SELECT id, company_id, dates_json FROM ' . VSTR_T_OF . " WHERE status = 'active' AND kind <> 'stay' AND (first_date IS NULL OR first_date < UTC_DATE()) LIMIT 500") as $o) {
        $ds = array_filter(array_map(fn($d) => (string)($d['d'] ?? ''), (array)json_decode((string)$o['dates_json'], true)), fn($d) => preg_match('/^\d{4}-\d{2}-\d{2}$/', $d) && $d >= gmdate('Y-m-d'));
        sort($ds);
        if ($ds) { vstrExec('UPDATE ' . VSTR_T_OF . ' SET first_date = ? WHERE id = ?', [$ds[0], $o['id']]); $out['dates']++; }
        else { vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'expired' WHERE id = ?", [$o['id']]); $out['expired']++;
            vstrSay('fresh', 'expired', 'Актуальность: предложение №' . $o['id'] . ' — все даты прошли, перенесено в «Даты прошли»', 'of' . $o['id']); }
    }
    vstrExec('UPDATE ' . VSTR_T_OF . " SET tags = TRIM(BOTH ',' FROM REPLACE(CONCAT(',', tags, ','), ',hot,', ',')) WHERE FIND_IN_SET('hot', tags) AND hot_until IS NOT NULL AND hot_until < UTC_TIMESTAMP() LIMIT 500");
    // ПРИЁМКА 19.10: оплаченный тариф «до 30/100» закончился — компания на базовом лимите; лишние предложения (самые новые) скрываются ОБРАТИМО
    // (оплата тарифа возвращает их сама — vstrPaid). Компании — письмо в дайджест. Денег бот не трогает.
    foreach (vstrRows('SELECT id, free_until FROM ' . VSTR_T_CO . " WHERE plan IN ('p30','p100') AND (plan_until IS NULL OR plan_until < UTC_DATE()) LIMIT 200") as $c) {
        $lim = $c['free_until'] && $c['free_until'] >= gmdate('Y-m-d') ? vstrNum('free_limit') : vstrNum('base_free');
        $ids = array_map(fn($r) => (int)$r['id'], vstrRows('SELECT id FROM ' . VSTR_T_OF . " WHERE company_id = ? AND status IN ('review','active') ORDER BY (vip_until > UTC_TIMESTAMP()) DESC, id ASC LIMIT 1000", [$c['id']]));
        $over = array_slice($ids, $lim);
        if ($over) vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'hidden', reject_reason = 'Тариф закончился: предложение вернётся после оплаты тарифа или если снять другие' WHERE id IN (" . implode(',', array_fill(0, count($over), '?')) . ')', $over);
        vstrExec('UPDATE ' . VSTR_T_CO . " SET plan = 'base' WHERE id = ?", [$c['id']]);
        vstrNotice((int)$c['id'], 'fresh', 'Тариф «Путешествий» закончился. Сейчас можно держать опубликованными ' . $lim . ' предложений' . ($over ? '; ещё ' . count($over) . ' временно скрыты — они вернутся сами после оплаты тарифа' : '') . '.');
        vstrSay('fresh', 'plan_end', 'Актуальность: у компании №' . $c['id'] . ' закончился тариф — лимит ' . $lim . ($over ? ', скрыто ' . count($over) . ' (обратимо)' : ''), 'co' . $c['id']);
    }
    if ($night || !vstrFlag('freshness')) return $out;
    // днём: напоминания (одно сообщение компании на каждый вид, дайджест отправит главный бот)
    $by = [];
    foreach (vstrRows('SELECT company_id, COUNT(*) n FROM ' . VSTR_T_OF . " WHERE status = 'active' AND kind <> 'stay' AND first_date BETWEEN UTC_DATE() AND UTC_DATE() + INTERVAL 3 DAY GROUP BY company_id LIMIT 500") as $r)
        $by[(int)$r['company_id']][] = 'У ' . $r['n'] . ' предложений ближайшая дата — в течение 3 дней. Добавьте новые даты, иначе предложения перейдут в «Даты прошли».';
    foreach (vstrRows('SELECT company_id, COUNT(*) n FROM ' . VSTR_T_OF . " WHERE status = 'active' AND price_ok_at < UTC_TIMESTAMP() - INTERVAL ? DAY AND price_ok_at >= UTC_TIMESTAMP() - INTERVAL ? DAY GROUP BY company_id LIMIT 500", [vstrNum('fresh_days'), vstrNum('fresh_hide_days')]) as $r)
        $by[(int)$r['company_id']][] = 'У ' . $r['n'] . ' предложений цена не подтверждалась больше ' . vstrNum('fresh_days') . ' дней. Нажмите «Всё верно» или поправьте цену — это минута. Без подтверждения через ' . (vstrNum('fresh_hide_days') - vstrNum('fresh_days')) . ' дней они уйдут из поиска.';
    foreach ($by as $co => $lines) foreach ($lines as $t) { vstrNotice($co, 'fresh', $t); $out['remind']++; }
    foreach ([14, 7, 1] as $dd) foreach (vstrRows('SELECT id FROM ' . VSTR_T_CO . " WHERE status = 'ok' AND paid_on = 0 AND free_until = UTC_DATE() + INTERVAL ? DAY LIMIT 500", [$dd]) as $c) {
        vstrNotice((int)$c['id'], 'fresh', 'Бесплатный период размещения заканчивается через ' . $dd . ' ' . ($dd === 1 ? 'день' : 'дней') . '. Платное размещение сайт сам не включает: Бухгалтер ВикСейл свяжется с вами и включит его только после согласования. До этого всё работает как сейчас.');
        $out['remind']++; vstrSay('fresh', 'free_remind', 'Актуальность: компании №' . $c['id'] . ' — напоминание «бесплатный период закончится через ' . $dd . ' дн.»', 'co' . $c['id']);
    }
    $ended = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_CO . " WHERE status = 'ok' AND paid_on = 0 AND free_until < UTC_DATE()");
    if ($ended) { vstrAlert('travel.free_ended', ['n' => $ended]); vstrSay('fresh', 'free_ended', 'Актуальность: у ' . $ended . ' компаний бесплатный период закончился — платное НЕ включено, решение за Бухгалтером («Финансы → Бухгалтерия → Путешествия → Бесплатный период»)'); }
    if ($out['remind']) vstrSay('fresh', 'remind', 'Актуальность: напоминания компаниям — ' . count($by) . ' (даты на исходе, цены без подтверждения)');
    // давно не подтверждали цену — из поиска (не удаление, вернуть — «Всё верно» в кабинете)
    foreach (vstrRows('SELECT id, company_id FROM ' . VSTR_T_OF . " WHERE status = 'active' AND price_ok_at < UTC_TIMESTAMP() - INTERVAL ? DAY LIMIT 300", [vstrNum('fresh_hide_days')]) as $o) {
        vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'hidden', reject_reason = ? WHERE id = ? AND status = 'active'", ['Бот «Актуальность»: цена не подтверждалась ' . vstrNum('fresh_hide_days') . ' дней. Нажмите «Всё верно» — предложение вернётся.', $o['id']]);
        $out['hidden']++;
        vstrSay('fresh', 'stale_hide', 'Актуальность: предложение №' . $o['id'] . ' ушло из поиска — цена не подтверждалась ' . vstrNum('fresh_hide_days') . ' дней', 'of' . $o['id']);
        vstrNotice((int)$o['company_id'], 'fresh', 'Предложение №' . $o['id'] . ' ушло из поиска: цену не подтверждали ' . vstrNum('fresh_hide_days') . ' дней. Нажмите «Всё верно» в кабинете — оно вернётся сразу.');
    }
    return $out;
}
/* ---------- Жалобы Путешествий ---------- */
function botComplaints(): array {
    $out = ['new' => 0, 'hidden' => 0, 'queue' => 0, 'auto' => 0];
    if (!vstrFlag('complaints_bot')) return ['off' => 1];
    foreach (vstrRows('SELECT c.id, c.offer_id, c.company_id, c.reason, c.weight, c.user_id, o.status ost, o.first_date FROM ' . VSTR_T_CP . ' c LEFT JOIN ' . VSTR_T_OF . " o ON o.id = c.offer_id WHERE c.status = 'new' ORDER BY c.id LIMIT 200") as $c) {
        $w = $c['user_id'] !== null ? max(1, (int)$c['weight']) : (int)(VSTR_COMPLAINT[$c['reason']][1] ?? 1); $out['new']++;   // ПРИЁМКА 19.10: вес с учётом возраста аккаунта ставит vstrComplaintAdd
        if ($c['reason'] === 'outdated' && $c['ost'] === 'active' && $c['first_date'] !== null && $c['first_date'] < gmdate('Y-m-d')) {   // точный признак — бот решает сам
            vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'expired' WHERE id = ?", [$c['offer_id']]);
            vstrExec('UPDATE ' . VSTR_T_CP . " SET status = 'done', weight = ?, decided_at = UTC_TIMESTAMP() WHERE id = ?", [$w, $c['id']]); $out['auto']++;
            vstrSay('complaints', 'auto_outdated', 'Жалобы: жалоба на предложение №' . $c['offer_id'] . ' подтвердилась — даты прошли, перенесено в «Даты прошли»', 'of' . $c['offer_id']); continue;
        }
        vstrExec('UPDATE ' . VSTR_T_CP . " SET status = 'queue', weight = ? WHERE id = ?", [$w, $c['id']]); $out['queue']++;
        vstrSay('complaints', 'complaint', 'Жалобы: на предложение №' . $c['offer_id'] . ' — «' . (VSTR_COMPLAINT[$c['reason']][0] ?? 'другое') . '», вес ' . $w . ', в очередь человеку', 'of' . $c['offer_id']);
    }
    // порог: N разных людей за 7 дней «обман» или «цена» — скрыть ДО решения человека (компания не блокируется)
    foreach (vstrRows('SELECT c.offer_id, c.company_id, COUNT(DISTINCT c.user_id) n FROM ' . VSTR_T_CP . ' c JOIN ' . VSTR_T_OF . " o ON o.id = c.offer_id AND o.status = 'active'
        WHERE c.status = 'queue' AND c.reason IN ('fraud','price') AND c.user_id IS NOT NULL AND (c.acc_days IS NULL OR c.acc_days >= " . VSTR_COMPLAINT_NEW_DAYS . ")
          AND c.created_at > UTC_TIMESTAMP() - INTERVAL 7 DAY GROUP BY c.offer_id, c.company_id HAVING n >= ? LIMIT 50", [max(3, vstrNum('complaint_hide_n'))]) as $r) {   // ПРИЁМКА 19.10: только разные ВОШЕДШИЕ аккаунты не моложе 7 дней, не меньше 3
        $msg = 'Предложение №' . $r['offer_id'] . ': ' . $r['n'] . ' жалобы «похоже на обман / цена другая» за 7 дней';
        if (vstrFlag('complaint_hide')) {
            vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'hidden', reject_reason = 'Временно скрыто до проверки по обращениям посетителей' WHERE id = ? AND status = 'active'", [$r['offer_id']]);
            vstrExec('UPDATE ' . VSTR_T_CP . " SET status = 'hidden' WHERE offer_id = ? AND status = 'queue'", [$r['offer_id']]); $out['hidden']++;
            vstrNotice((int)$r['company_id'], 'complaints', 'По предложению №' . $r['offer_id'] . ' поступили обращения посетителей. Мы проверяем его; на это время оно скрыто из поиска. Модератор ответит в течение суток.');
            vstrSay('complaints', 'complaint_hide', 'Жалобы: ' . $msg . ' — временно скрыто до решения модератора, компании письмо «проверяем»', 'of' . $r['offer_id']);
            vstrAlert('travel.complaint_hide', ['offer' => (int)$r['offer_id'], 'n' => (int)$r['n']]);
        }
        vstrFlagAdd('complaint', (int)$r['offer_id'], (int)$r['company_id'], 'complaints', $msg . '. Срочно: проверить и решить.');
    }
    foreach (vstrRows('SELECT offer_id, company_id, COUNT(*) n FROM ' . VSTR_T_CP . " WHERE status = 'queue' GROUP BY offer_id, company_id HAVING n >= 5 LIMIT 50") as $r)
        vstrFlagAdd('complaint', (int)$r['offer_id'], (int)$r['company_id'], 'complaints', 'Предложение №' . $r['offer_id'] . ': ' . $r['n'] . ' жалоб ждут решения.');
    foreach (vstrRows('SELECT company_id, COUNT(DISTINCT offer_id) n FROM ' . VSTR_T_CP . ' WHERE created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY GROUP BY company_id HAVING n >= 3 LIMIT 50') as $r)
        if (vstrFlagAdd('complaint', 0, (int)$r['company_id'], 'complaints', 'Компания №' . $r['company_id'] . ': жалобы на ' . $r['n'] . ' разных предложения за 30 дней.'))
            vstrSay('complaints', 'company_flag', 'Жалобы: компания №' . $r['company_id'] . ' — жалобы на ' . $r['n'] . ' разных предложения за 30 дней, пометка модератору', 'co' . $r['company_id']);
    $sla = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_CP . " WHERE status IN ('queue','hidden') AND created_at < UTC_TIMESTAMP() - INTERVAL 24 HOUR");
    if ($sla) vstrAlert('travel.complaint_late', ['n' => $sla]);
    return $out;
}
/* ---------- Анти-дубли и анти-фрод: только пометки ---------- */
function botFraud(callable $late): array {
    $out = ['dup' => 0, 'price' => 0, 'phone' => 0, 'repeat' => 0];
    if (!vstrFlag('antifraud')) return ['off' => 1];
    foreach (vstrRows('SELECT LEFT(title, 60) t, place_norm, COUNT(DISTINCT company_id) n, MIN(id) first_id, GROUP_CONCAT(id ORDER BY id) ids FROM ' . VSTR_T_OF . "
        WHERE status IN ('active','review') GROUP BY LEFT(title, 60), place_norm HAVING n > 1 LIMIT 200") as $g) {
        foreach (array_slice(array_map('intval', explode(',', (string)$g['ids'])), 1, 20) as $id) {
            $co = (int)vstrVal('SELECT company_id FROM ' . VSTR_T_OF . ' WHERE id = ?', [$id]);
            if (vstrFlagAdd('dup_cross', $id, $co, 'fraud', 'Предложение №' . $id . ' совпадает по названию и месту с №' . $g['first_id'] . ' другой компании (всего компаний: ' . $g['n'] . ').')) {
                $out['dup']++; vstrSay('fraud', 'dup_cross', 'Анти-фрод: предложение №' . $id . ' совпадает с №' . $g['first_id'] . ' другой компании — пометка модератору', 'of' . $id); }
        }
    }
    if (!$late(40)) foreach (vstrRows('SELECT place_norm, kind FROM ' . VSTR_T_OF . " WHERE status = 'active' AND place_norm <> '' GROUP BY place_norm, kind HAVING COUNT(*) >= 8 LIMIT 300") as $g) {
        if ($late(40)) break;
        $rows = vstrRows('SELECT id, company_id, price_kop, GREATEST(nights, 1) nn FROM ' . VSTR_T_OF . " WHERE status = 'active' AND place_norm = ? AND kind = ? LIMIT 500", [$g['place_norm'], $g['kind']]);
        $per = array_map(fn($r) => (int)$r['price_kop'] / (int)$r['nn'], $rows); sort($per); $med = $per[intdiv(count($per), 2)] ?? 0;
        if ($med <= 0) continue;
        foreach ($rows as $r) if ((int)$r['price_kop'] / (int)$r['nn'] < $med * vstrNum('fraud_price_pct') / 100
            && vstrFlagAdd('price_low', (int)$r['id'], (int)$r['company_id'], 'fraud', 'Предложение №' . $r['id'] . ': цена за ночь ниже ' . vstrNum('fraud_price_pct') . ' % обычной по направлению. Уточнить у компании (акция, ранний тариф?).')) {
            $out['price']++; vstrSay('fraud', 'price_low', 'Анти-фрод: предложение №' . $r['id'] . ' — цена ниже ' . vstrNum('fraud_price_pct') . ' % обычной по направлению, пометка «уточнить»', 'of' . $r['id']); }
    }
    foreach (vstrRows('SELECT phone_e164, COUNT(*) n, GROUP_CONCAT(id) ids FROM ' . VSTR_T_CO . " WHERE phone_e164 IS NOT NULL AND phone_e164 <> '' AND status <> 'rejected' GROUP BY phone_e164 HAVING n > 1 LIMIT 100") as $g)
        foreach (array_slice(array_map('intval', explode(',', (string)$g['ids'])), 0, 10) as $co)
            if (vstrFlagAdd('phone_many', 0, $co, 'fraud', 'Компания №' . $co . ': тот же телефон ещё у ' . ($g['n'] - 1) . ' компаний. Проверить, не одна ли это компания под разными анкетами.')) {
                $out['phone']++; vstrSay('fraud', 'phone_many', 'Анти-фрод: компания №' . $co . ' — один телефон у ' . $g['n'] . ' компаний, пометка модератору', 'co' . $co); }
    foreach (vstrRows('SELECT company_id, COUNT(*) n FROM ' . VSTR_T_OF . " WHERE status = 'rejected' AND updated_at > UTC_TIMESTAMP() - INTERVAL 30 DAY GROUP BY company_id HAVING n >= 3 LIMIT 100") as $r)
        if (vstrFlagAdd('repeat_viol', 0, (int)$r['company_id'], 'fraud', 'Компания №' . $r['company_id'] . ': ' . $r['n'] . ' отклонённых предложений за 30 дней.')) $out['repeat']++;
    return $out;
}
/* ---------- Финансы (только считает; суммы — только в «Финансах») ---------- */
/* ---------- «Тарифы» (правила А + пересчёт по нашим ставкам) и «Сверка» (независимо) — проверяют друг друга ---------- */
function botTariffs(callable $late): array {
    $o = ['parsed' => 0, 'recalc' => 0];
    foreach (vstrRows('SELECT id FROM ' . VSTR_T_TF . " WHERE st = 'new' ORDER BY id LIMIT 50") as $t) { if ($late(40)) break; vstrTariffProcess((int)$t['id']); $o['parsed']++;
        vstrSay('tariffs', 'tariff_parsed', 'Тарифы: сообщение №' . $t['id'] . ' разобрано — предложение «было → стало» ждёт Бухгалтера (до этого ничего не меняется)'); }
    if ((int)date('G') === 6) {                                                                        // ожидаемое за прошлый месяц по НАШИМ ставкам (способ А — агрегатом)
        $per = gmdate('Y-m', strtotime('first day of last month'));
        foreach (vstrRows('SELECT id, rates_json, reward_model FROM ' . VSTR_T_PA . ' WHERE rates_json IS NOT NULL') as $p) {
            $a = vstrCalcA((int)$p['id'], $per, json_decode((string)$p['rates_json'], true) ?: [], (string)$p['reward_model']);
            vstrExec('INSERT INTO ' . VSTR_T_ST . ' (partner_id, period, calc_a_kop) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE calc_a_kop = VALUES(calc_a_kop)', [(int)$p['id'], $per, $a]); $o['recalc']++;
        }
        if ($o['recalc']) vstrSay('tariffs', 'tariff_recalc', 'Тарифы: пересчитано ожидаемое вознаграждение за ' . $per . ' по нашим ставкам — партнёров ' . $o['recalc'] . ' (суммы — в «Бухгалтерия → Путешествия»)');
    }
    return $o;
}
function botSverka(callable $late): array {
    $o = ['checked' => 0, 'mismatch' => 0, 'calc' => 0, 'diff' => 0];
    foreach (vstrRows('SELECT id FROM ' . VSTR_T_TF . " WHERE st = 'parsed' AND agree IS NULL ORDER BY id LIMIT 50") as $t) {
        if ($late(40)) break; $ok = vstrTariffCheck((int)$t['id']); $o['checked']++;
        if ($ok === false) $o['mismatch']++;
        vstrSay('sverka', $ok ? 'tariff_agree' : 'tariff_mismatch', 'Сверка: сообщение №' . $t['id'] . ' разобрано независимо — ' . ($ok ? 'с ботом «Тарифы» совпало' : 'РАСХОДИТСЯ с ботом «Тарифы», тревога, применять только после проверки глазами'));
    }
    if ((int)date('G') === 6) {                                                                        // независимый пересчёт (способ Б — по каждому заказу) и сверка с отчётом партнёра
        $per = gmdate('Y-m', strtotime('first day of last month'));
        foreach (vstrRows('SELECT s.id, s.partner_id, s.expected_kop, s.calc_a_kop, p.rates_json, p.reward_model FROM ' . VSTR_T_ST . ' s JOIN ' . VSTR_T_PA . ' p ON p.id = s.partner_id WHERE s.period = ? AND p.rates_json IS NOT NULL', [$per]) as $s) {
            if ($late(100)) break;
            $b = vstrCalcB((int)$s['partner_id'], $per, json_decode((string)$s['rates_json'], true) ?: [], (string)$s['reward_model']); $o['calc']++;
            vstrExec('UPDATE ' . VSTR_T_ST . ' SET calc_b_kop = ? WHERE id = ?', [$b, $s['id']]);
            $n = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_PO . " WHERE partner_id = ? AND status IN ('confirmed','paid') AND DATE_FORMAT(booked_at, '%Y-%m') = ?", [$s['partner_id'], $per]);
            if ($s['calc_a_kop'] !== null && abs((int)$s['calc_a_kop'] - $b) > max(1, $n)) {          // два способа пересчёта не сошлись (больше копейки на заказ) — ошибка в данных или ставках
                vstrAlert('travel.calc_bug', ['pid' => (int)$s['partner_id']]); vstrFlagAdd('tariff', 0, 0, 'sverka', 'Партнёр №' . $s['partner_id'] . ' за ' . $per . ': пересчёты «Тарифов» и «Сверки» не совпали. Проверить ставки и заказы.');
                vstrSay('sverka', 'calc_bug', 'Сверка: партнёр №' . $s['partner_id'] . ' за ' . $per . ' — мой пересчёт не совпал с ботом «Тарифы», тревога');
            }
            if ((int)$s['expected_kop'] > 0 && abs($b - (int)$s['expected_kop']) * 100 > (int)$s['expected_kop'] * 3) {   // отчёт партнёра против наших ставок: больше 3 %
                $o['diff']++; vstrAlert('travel.calc_diff', ['pid' => (int)$s['partner_id']]);
                vstrSay('sverka', 'calc_diff', 'Сверка: партнёр №' . $s['partner_id'] . ' за ' . $per . ' — по отчёту партнёра на ' . round(abs($b - (int)$s['expected_kop']) * 100 / (int)$s['expected_kop'], 1) . ' % иначе, чем по нашим ставкам: запросить у партнёра разбор');
            } else vstrSay('sverka', 'calc_ok', 'Сверка: партнёр №' . $s['partner_id'] . ' за ' . $per . ' — отчёт партнёра сходится с нашими ставками');
        }
    }
    return $o;
}
/* ---------- Проверка документов: ЭТАП 2 (п. 45) ---------- */
function botDocs(): array {
    $out = ['clean' => 0, 'rejected' => 0];
    foreach (vstrRows('SELECT * FROM ' . VSTR_T_DOC . " WHERE st = 's1_ok' ORDER BY id LIMIT 20") as $d) {
        [$st, $why, $chk] = vstrDocStage2($d) + [2 => []];
        vstrExec('UPDATE ' . VSTR_T_DOC . ' SET st = ?, why = ?, s2_json = ?, s2_at = UTC_TIMESTAMP() WHERE id = ? AND st = \'s1_ok\'', [$st, $why !== '' ? mb_substr($why, 0, 300) : null, json_encode($chk, JSON_UNESCAPED_UNICODE), $d['id']]);
        if (($d['purpose'] ?? 'company') === 'tariff') {                                              // файл тарифа партнёра: после «чисто» — текст боту «Тарифы»
            $txt = $st === 'clean' ? vstrTariffScrub(vstrTariffText($d)) : '';
            vstrExec('UPDATE ' . VSTR_T_TF . ' SET body = ?, st = ?, reply = ? WHERE doc_id = ? AND st = \'wait_file\'', [$txt !== '' ? $txt : null, $txt !== '' ? 'new' : 'failed',
                $st !== 'clean' ? 'Файл не прошёл проверку безопасности: ' . $why . '. Пришлите PDF или DOCX без этого — или вставьте текст письма.' : ($txt === '' ? 'Файл чистый, но текст из него не читается (часто так бывает со сканами PDF). Вставьте, пожалуйста, текст письма.' : null), $d['id']]);
            vstrSay('docs', $st === 'clean' ? 'doc_clean' : 'doc_reject', 'Проверка документов: файл тарифа №' . $d['id'] . ' партнёра №' . (int)$d['partner_id'] . ' — ' . ($st === 'clean' ? 'обе проверки чисто, текст передан боту «Тарифы»' : 'отклонён: ' . $why));
            $out[$st === 'clean' ? 'clean' : 'rejected']++; continue;
        }
        if ($st === 'clean') {
            $out['clean']++;
            vstrExec('UPDATE ' . VSTR_T_CO . ' SET docs_json = JSON_ARRAY_APPEND(COALESCE(docs_json, JSON_ARRAY()), \'$\', ?) WHERE id = ?', ['d' . $d['id'], $d['company_id']]);   // только «чистые» — видит модератор, штамп «Документы на проверке»
            vstrSay('docs', 'doc_clean', 'Проверка документов: файл №' . $d['id'] . ' компании №' . $d['company_id'] . ' — обе проверки чисто (' . strtoupper($d['kind']) . ', антивирус: ' . ($chk['av'] ?? '—') . ') — передан модератору', 'co' . $d['company_id']);
        } else {
            $out['rejected']++;
            vstrNotice((int)$d['company_id'], 'docs', 'Документ «' . $d['orig_name'] . '» не прошёл повторную проверку безопасности: ' . $why . '. Сохраните его заново (Печать → Сохранить как PDF) или пришлите фото и загрузите ещё раз.');
            vstrSay('docs', 'doc_reject', 'Проверка документов: файл №' . $d['id'] . ' компании №' . $d['company_id'] . ' отклонён на этапе 2 — ' . $why . '; файл удалён, компании письмо', 'co' . $d['company_id']);
        }
    }
    vstrExec('DELETE FROM ' . VSTR_T_DOC . " WHERE st = 'rejected' AND created_at < UTC_TIMESTAMP() - INTERVAL 30 DAY LIMIT 500");   // строки об отказах — 30 дней (файлов уже нет)
    return $out;
}
/* ---------- журнал записей учёта (п. 36): отражает сверку и поступления; правки — только сторно; видно только в «Финансы → Бухгалтерия» ---------- */
function vstrLedger(string $ref, string $kind, string $at, int $amount, array $x = []): bool {
    return vstrExec('INSERT IGNORE INTO ' . VSTR_T_LG . ' (at, kind, partner_id, company_id, period, amount_kop, in_kudir, doc, note, ref) VALUES (?,?,?,?,?,?,?,?,?,?)',
        [$at, $kind, $x['pid'] ?? null, $x['co'] ?? null, $x['per'] ?? null, $amount, (int)($x['kudir'] ?? 0), $x['doc'] ?? null, $x['note'] ?? null, mb_substr($ref, 0, 64)]) > 0;
}
function botLedgerSync(): array {
    $o = ['accrual' => 0, 'act' => 0, 'receipt' => 0, 'storno' => 0];
    foreach (vstrRows('SELECT s.id, s.partner_id, s.period, s.expected_kop, s.act_kop, s.act_no, s.act_date, (SELECT COALESCE(SUM(amount_kop), 0) FROM ' . VSTR_T_LG . " l WHERE l.kind = 'accrual' AND l.partner_id = s.partner_id AND l.period = s.period) booked,
        (SELECT COUNT(*) FROM " . VSTR_T_LG . " l WHERE l.kind = 'accrual' AND l.partner_id = s.partner_id AND l.period = s.period) n FROM " . VSTR_T_ST . ' s WHERE s.updated_at > UTC_TIMESTAMP() - INTERVAL 40 DAY LIMIT 300') as $s) {
        $delta = (int)$s['expected_kop'] - (int)$s['booked'];                                         // начислено по отчёту партнёра (подтверждённые заказы по нашим меткам); изменилось — строка-разница
        if ($delta !== 0 && vstrLedger('acc:' . $s['partner_id'] . ':' . $s['period'] . ':' . (int)$s['n'], 'accrual', $s['period'] . '-01', $delta, ['pid' => (int)$s['partner_id'], 'per' => $s['period'], 'note' => (int)$s['n'] ? 'уточнение отчёта партнёра' : 'начислено по отчёту партнёра (ожидаем)'])) $o['accrual']++;
        if ($s['act_kop'] !== null && vstrLedger('act:' . $s['id'], 'act', (string)($s['act_date'] ?: gmdate('Y-m-d')), (int)$s['act_kop'], ['pid' => (int)$s['partner_id'], 'per' => $s['period'], 'doc' => $s['act_no'] ? 'акт № ' . $s['act_no'] : 'акт', 'note' => 'акт получен (доходом ещё не является — УСН по поступлению)'])) $o['act']++;
    }
    foreach (vstrRows('SELECT * FROM ' . VSTR_T_SP . ' WHERE created_at > UTC_TIMESTAMP() - INTERVAL 40 DAY LIMIT 500') as $p) {
        if (vstrLedger('rcp:' . $p['id'], 'receipt', (string)$p['received_at'], (int)$p['amount_kop'], ['pid' => (int)$p['partner_id'], 'per' => $p['period'], 'kudir' => 1, 'doc' => 'п/п № ' . $p['pay_doc'], 'note' => 'поступление на р/с — доход УСН в день поступления'])) $o['receipt']++;
        if ((int)$p['withheld_kop'] > 0) vstrLedger('wh:' . $p['id'], 'withheld', (string)$p['received_at'], (int)$p['withheld_kop'], ['pid' => (int)$p['partner_id'], 'per' => $p['period'], 'kudir' => 1, 'doc' => 'п/п № ' . $p['pay_doc'], 'note' => 'удержание сети: в доход по акту целиком (как строка КУДиР 31)']);
    }
    // отмена заказа ПОСЛЕ выплаты по акту: сторно комиссии (по договору партнёр зачтёт из следующей выплаты). В КУДиР — уменьшение дохода в периоде возврата: решает Бухгалтер.
    foreach (vstrRows('SELECT o.id, o.partner_id, o.commission_kop, o.cancelled_at, DATE_FORMAT(o.booked_at, \'%Y-%m\') per FROM ' . VSTR_T_PO . ' o JOIN ' . VSTR_T_ST . " s ON s.partner_id = o.partner_id AND s.period = DATE_FORMAT(o.booked_at, '%Y-%m') AND s.status IN ('paid','closed')
        WHERE o.cancelled_at IS NOT NULL AND o.commission_kop > 0 LIMIT 500") as $c)
        if (vstrLedger('st:' . $c['id'], 'storno', substr((string)$c['cancelled_at'], 0, 10), -(int)$c['commission_kop'], ['pid' => (int)$c['partner_id'], 'per' => $c['per'], 'doc' => 'заказ партнёра №' . $c['id'], 'note' => 'отмена после выплаты — зачёт из следующей выплаты партнёра; уменьшение дохода — решает Бухгалтер'])) $o['storno']++;
    if ($o['storno']) { vstrAlert('travel.storno', ['n' => $o['storno']]); vstrSay('finance', 'storno', 'Финансы: отмен заказов после выплаты — ' . $o['storno'] . ', сторно-записи в журнале учёта, Бухгалтеру'); }
    if ($o['accrual'] + $o['act'] + $o['receipt']) vstrSay('finance', 'ledger', 'Финансы: журнал учёта обновлён — начислений ' . $o['accrual'] . ', актов ' . $o['act'] . ', поступлений ' . $o['receipt'] . ' (суммы — в «Финансы → Бухгалтерия»)');
    return $o;
}
function botFinance(): array {
    $out = ['expected' => 0, 'late' => 0, 'orphans' => 0, 'no_receipt' => 0, 'closed' => 0];
    $per = gmdate('Y-m', strtotime('first day of last month'));
    foreach (vstrRows('SELECT partner_id, SUM(commission_kop) s FROM ' . VSTR_T_PO . " WHERE status IN ('confirmed','paid') AND DATE_FORMAT(booked_at, '%Y-%m') = ? GROUP BY partner_id", [$per]) as $r) {
        vstrExec('INSERT INTO ' . VSTR_T_ST . ' (partner_id, period, expected_kop) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE expected_kop = VALUES(expected_kop)', [(int)$r['partner_id'], $per, (int)$r['s']]);
        $out['expected']++;
    }
    if ($out['expected']) vstrSay('finance', 'expected', 'Финансы: ожидаемая комиссия за ' . $per . ' посчитана по ' . $out['expected'] . ' партнёрам (суммы — в «Финансах»)');
    if ((int)gmdate('j') >= 20) {                                                                    // к 20-му акт за прошлый месяц должен быть
        $out['late'] = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_ST . " WHERE period = ? AND status = 'open' AND expected_kop > 0", [$per]);
        if ($out['late']) { vstrAlert('travel.settle_late', ['n' => $out['late']]); vstrSay('finance', 'settle_late', 'Финансы: нет акта партнёра за ' . $per . ' — партнёров: ' . $out['late'] . ', тревога Бухгалтеру'); }
    }
    foreach (vstrRows('SELECT partner_id, period FROM ' . VSTR_T_ST . " WHERE status IN ('paid','closed') AND updated_at > UTC_TIMESTAMP() - INTERVAL 1 DAY LIMIT 20") as $r) {
        $out['closed']++; vstrSay('finance', 'settle_ok', 'Финансы: акт партнёра №' . $r['partner_id'] . ' за ' . $r['period'] . ' сверен с поступлением');
    }
    $out['orphans'] = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_PO . ' o LEFT JOIN ' . VSTR_T_CL . ' c ON c.sub_id = o.sub_id WHERE o.updated_at > UTC_TIMESTAMP() - INTERVAL 1 DAY AND (o.sub_id IS NULL OR c.id IS NULL)');
    if ($out['orphans'] > 5) { vstrAlert('travel.orphan_orders', ['n' => $out['orphans']]); vstrSay('finance', 'orphans', 'Финансы: заказов партнёра без нашей метки — ' . $out['orphans'] . ', проверить ссылку оформления'); }
    $diff = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_ST . " WHERE status = 'diff'");
    if ($diff) { vstrAlert('travel.settle_diff', ['n' => $diff]); vstrSay('finance', 'settle_diff', 'Финансы: расхождение акта с ожидаемым больше 3 % — актов: ' . $diff . ', тревога Бухгалтеру'); }
    if (function_exists('vsReceiptMissingCount')) {                                                   // АДАПТЕР 70/26: оплаты travel_* без чека дольше часа
        $out['no_receipt'] = (int)vsReceiptMissingCount('travel_', 60);
        if ($out['no_receipt']) { vstrAlert('travel.receipt_missing', ['n' => $out['no_receipt']]); vstrSay('finance', 'no_receipt', 'Финансы: оплат размещения без чека дольше часа — ' . $out['no_receipt'] . ', тревога Бухгалтеру'); }
    }
    $out['ledger'] = botLedgerSync();
    return $out;
}
function vstrUc(string $s): string { return mb_strtoupper(mb_substr($s, 0, 1)) . mb_substr($s, 1); }
/* ---------- Отчёт дня (задача главного): штуки и статусы, БЕЗ рублей ---------- */
function botReport(): array {
    if (!vstrFlag('daily_report')) return ['off' => 1];
    $c = fn(string $sql) => (int)vstrVal($sql);
    $d = "at > UTC_TIMESTAMP() - INTERVAL 1 DAY";
    $n = ['co_new' => $c('SELECT COUNT(*) FROM ' . VSTR_T_CO . ' WHERE created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY'),
        'of_new' => $c('SELECT COUNT(*) FROM ' . VSTR_T_OF . ' WHERE created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY'),
        'rejected' => $c('SELECT COUNT(*) FROM ' . VSTR_T_LOG . " WHERE bot = 'moder' AND action = 'reject' AND $d"),
        'hidden' => $c('SELECT COUNT(*) FROM ' . VSTR_T_LOG . " WHERE action IN ('reg_hide','complaint_hide','stale_hide') AND $d"),
        'wait_offers' => $c('SELECT COUNT(*) FROM ' . VSTR_T_OF . " WHERE status = 'review'"),
        'wait_flags' => $c('SELECT COUNT(*) FROM ' . VSTR_T_FL . " WHERE status = 'open'"),
        'wait_complaints' => $c('SELECT COUNT(*) FROM ' . VSTR_T_CP . " WHERE status IN ('queue','hidden')"),
        'clicks' => $c('SELECT COUNT(*) FROM ' . VSTR_T_CL . ' WHERE ' . $d),
        'bots_late' => count(vstrBotsLate())];
    vstrAlert('travel.daily_report', $n);                                                              // 62 доставит Владельцу (колокольчик + письмо)
    vstrSay('report', 'daily_report', 'Отчёт дня: новых компаний ' . $n['co_new'] . ', предложений ' . $n['of_new'] . ', ждут человека ' . ($n['wait_offers'] + $n['wait_flags'] + $n['wait_complaints']) . ', ботов с перебоями ' . $n['bots_late'] . ' — отправлено Владельцу');
    return $n;
}
function vstrBotsLate(): array {
    $cfg = vstrCfgAll(true); $late = [];
    foreach (VSTR_BOTS as $b => $min) {
        if ($b === 'admin' || ($b === 'report' && !vstrFlag('daily_report'))) continue;
        $hb = (string)($cfg['hb.' . $b] ?? ''); $at = $hb !== '' ? strtotime(strtok($hb, '|')) : 0;
        if ($at <= time() - $min * 60) $late[] = $b;
    }
    return $late;
}
/* ---------- ГЛАВНЫЙ: Администратор Путешествий ---------- */
function botAdmin(): array {
    $out = ['late' => [], 'fixed' => [], 'sent' => 0];
    $cfg = vstrCfgAll(true);
    foreach (vstrBotsLate() as $b) {
        $out['late'][] = $b;
        if ((int)($cfg['fix.' . $b] ?? 0) < time() - 3600 && function_exists('exec')) {               // самоисправление: один перезапуск в час (на хостинге без exec — только тревога)
            vstrSetCfg('fix.' . $b, (string)time(), null);
            exec(escapeshellarg(PHP_BINARY ?: 'php') . ' ' . escapeshellarg(__FILE__) . ' ' . escapeshellarg($b) . ' > /dev/null 2>&1 &');
            $out['fixed'][] = $b; vstrSay('admin', 'restart', 'Администратор: бот «' . (VSTR_BOT_T[$b] ?? $b) . '» замолчал — перезапущен', $b);
        } else { vstrAlert('travel.bot_silent', ['bot' => $b]); vstrSay('admin', 'bot_silent', 'Администратор: бот «' . (VSTR_BOT_T[$b] ?? $b) . '» молчит, перезапуск не помог — тревога Владельцу', $b); }
    }
    foreach (VSTR_BOTS as $b => $_) if ($b !== 'admin' && (int)($cfg['err.' . $b] ?? 0) >= 3 && ($cfg['off.' . $b] ?? '') !== '1') {   // 3 сбоя подряд — отключить, чтобы не наделал ошибок
        vstrSetCfg('off.' . $b, '1', null); $out['fixed'][] = 'off:' . $b;
        vstrAlert('travel.bot_off', ['bot' => $b]); vstrSay('admin', 'bot_off', 'Администратор: бот «' . (VSTR_BOT_T[$b] ?? $b) . '» упал 3 раза подряд — отключён до проверки, тревога Владельцу', $b);
    }
    foreach (vstrRows('SELECT id, code, fail_n FROM ' . VSTR_T_PA . ' WHERE enabled = 1 AND fail_n >= 10') as $p) {   // партнёр «лежит» — снять с витрины до починки
        vstrExec('UPDATE ' . VSTR_T_PA . ' SET enabled = 0 WHERE id = ?', [$p['id']]);
        vstrSay('admin', 'partner_auto_off', 'Администратор: партнёр №' . $p['id'] . ' не отвечал 10 раз подряд — снят с витрины до починки', 'pa' . $p['id']);
        vstrAlert('travel.partner_auto_off', ['pid' => (int)$p['id']]); $out['fixed'][] = 'partner:' . $p['code'];
    }
    if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_PL) === 0 && function_exists('exec')) { $out['fixed'][] = 'places'; exec(escapeshellarg(PHP_BINARY ?: 'php') . ' ' . escapeshellarg(__FILE__) . ' suggest > /dev/null 2>&1 &'); }
    // письма компаниям — ОДНИМ дайджестом в день, только 9–21 МСК (компания не получает пять писем от пяти ботов)
    $h = (int)date('G');
    if ($h >= 9 && $h < 21 && function_exists('vsNotifyUser')) {                                     // АДАПТЕР 09
        foreach (vstrRows('SELECT n.company_id, c.user_id FROM ' . VSTR_T_NO . ' n JOIN ' . VSTR_T_CO . ' c ON c.id = n.company_id
            WHERE n.sent_at IS NULL AND NOT EXISTS (SELECT 1 FROM ' . VSTR_T_NO . ' x WHERE x.company_id = n.company_id AND x.sent_at > UTC_TIMESTAMP() - INTERVAL 20 HOUR) GROUP BY n.company_id, c.user_id LIMIT 100') as $r) {
            $msg = vstrRows('SELECT id, text FROM ' . VSTR_T_NO . ' WHERE company_id = ? AND sent_at IS NULL ORDER BY id LIMIT 10', [$r['company_id']]);
            if (!$msg) continue;
            vsNotifyUser((int)$r['user_id'], 'travel', 'ВикСейл Путешествия — что стоит поправить:' . "\n— " . implode("\n— ", array_column($msg, 'text')));
            $ids = array_map('intval', array_column($msg, 'id'));
            vstrExec('UPDATE ' . VSTR_T_NO . ' SET sent_at = UTC_TIMESTAMP() WHERE id IN (' . implode(',', array_fill(0, count($ids), '?')) . ')', $ids);
            $out['sent']++;
        }
        if ($out['sent']) vstrSay('admin', 'digest', 'Администратор: отправлены письма-дайджесты компаниям — ' . $out['sent'] . ' (по одному на компанию)');
    }
    if (vstrFlag('home_strip') && !vstrStripOn()) $out['strip'] = 'порог не набран — полоса скрыта';
    // хранение: журнал 3 года, реестровые и финансовые события — 5 лет (споры, проверки); жалобы — 3 года; письма — 1 год. Порциями.
    vstrExec('DELETE FROM ' . VSTR_T_LOG . " WHERE at < UTC_TIMESTAMP() - INTERVAL 3 YEAR AND (bot IS NULL OR bot NOT IN ('registry','finance')) LIMIT 5000");
    vstrExec('DELETE FROM ' . VSTR_T_LOG . ' WHERE at < UTC_TIMESTAMP() - INTERVAL 5 YEAR LIMIT 5000');
    vstrExec('DELETE FROM ' . VSTR_T_CL . ' WHERE at < UTC_TIMESTAMP() - INTERVAL 3 YEAR LIMIT 5000');
    vstrExec('DELETE FROM ' . VSTR_T_CP . " WHERE status IN ('done','dismissed') AND created_at < UTC_TIMESTAMP() - INTERVAL 3 YEAR LIMIT 2000");
    vstrExec('DELETE FROM ' . VSTR_T_NO . ' WHERE sent_at < UTC_TIMESTAMP() - INTERVAL 1 YEAR LIMIT 2000');
    return $out;
}
