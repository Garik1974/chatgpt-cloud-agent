<?php
/**
 * ВикСейл — пакет 72. API админки 59, раздел «Путешествия» + «Финансы → Бухгалтерия → Путешествия». /api/v7/admin/travel?action=…
 * ПУТЕШЕСТВИЯ (без рублей): Владелец, Администратор, Модератор (модератор — только туркомпании и предложения).
 *  GET  overview | flags | companies(&st&q&page) | company(&id) | offers(&st&q&page) | offer(&id) | partners | collections | stats(&days) | journal(&page)
 *  POST flag{k,v} | num{k,v} | co_decide{id,act,reason,note} | offer_decide{id,act,reason} | partner_save{…} | partner_secret{id,item,value} | partner_test{id}
 *       | collection_save{id?,code,title,sub,rule,sort,enabled}
 *  ДОБАВКА 3 (18.10): GET doc_get(&id) — документ компании, ТОЛЬКО прошедший обе проверки (скачивание, без показа в браузере) | POST rep_save{company_id,url} | rep_del{id}
 *    ФИНАНСЫ: GET fin_free — бесплатный период и платное по компаниям | fin_ledger(&from&to) — журнал записей учёта | POST fin_paid_switch{id,on} — платное включает ТОЛЬКО Бухгалтер/Владелец (журнал)
 *  ДОБАВКА 4 (19.10): POST partner_enable{id,on} — выключатель партнёра (Владелец, код) | bot_on{bot} — включить бота, отключённого главным после сбоев
 *    ФИНАНСЫ (Бухгалтерия → Путешествия): GET fin_tariffs(&partner_id) — «разговор» с ботом «Тарифы» | fin_partners(&from&to) — кто, сколько, за что, когда, удержано, акты, сверка
 *      | fin_payments(&from&to) — оплаты туркомпаний через Кассу и чеки (54-ФЗ, пакет 70)
 *      POST fin_tariff_submit{partner_id,text} | fin_tariff_upload (multipart: partner_id, file) | fin_tariff_apply{id,manual_ok} — ТОЛЬКО Бухгалтер/Владелец, с кодом | fin_tariff_reject{id}
 *  БОТЫ (19.10): GET bots_feed(&bot&hours) — лента «Боты в действии» (только фразы с номерами, без имён и рублей) | queue — «Ждёт решения человека»
 *                POST queue_decide{type:'flag'|'complaint', id, act:'done'|'dismiss'|'hide'|'restore', note} — решает ЧЕЛОВЕК (бот только помечает)
 * ФИНАНСЫ → ПУТЕШЕСТВИЯ (рубли): Владелец, Бухгалтер, Администратор с пропуском в «Финансы»; вход «Финансов» — код из письма (vsdGate 'finance').
 *  GET  fin_overview(&from&to) | fin_settle(&period) | fin_kudir(&from&to) | fin_csv(&from&to)
 *  POST fin_settle_save{partner_id,period,act_kop,received_kop,act_no,act_date,pay_doc,received_at,note} | fin_expected{period}
 * Выключатели «owner» и ключи партнёров — только Владелец и только с кодом из письма (vsdConfirm). Ключи наружу не отдаются никогда (только «задан, …последние 4»).
 * Вывод в админке — только textContent. Всё изменяющее — POST + JSON + CSRF (vslInput). Каждое действие — в журнал раздела и журнал 59.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDash.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsCitySuggest.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravel.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelPartners.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelRegistry.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelDocShield.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/travel/VsTravelTariffs.php';                     // тарифы партнёров: разбор и «было → стало» (19.10)                   // документы: к модератору — только «чистые» после двух проверок                    // штамп «Проверено по гос. реестру» (19.10)
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin(); $ROLE = (string)$A['role'];
vsdGate($A, 'login');

$GET = ['overview', 'bots_feed', 'queue', 'flags', 'companies', 'company', 'offers', 'offer', 'partners', 'collections', 'stats', 'journal', 'doc_get', 'fin_overview', 'fin_settle', 'fin_kudir', 'fin_csv', 'fin_free', 'fin_ledger', 'fin_tariffs', 'fin_partners', 'fin_payments'];
$POST = ['flag', 'num', 'co_decide', 'offer_decide', 'partner_save', 'partner_secret', 'partner_test', 'collection_save', 'queue_decide', 'rep_save', 'rep_del', 'fin_settle_save', 'fin_expected', 'fin_paid_switch', 'partner_enable', 'bot_on', 'fin_tariff_submit', 'fin_tariff_upload', 'fin_tariff_apply', 'fin_tariff_reject'];
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
$FIN = str_starts_with($action, 'fin_');
$MOD_OK = ['companies', 'company', 'offers', 'offer', 'co_decide', 'offer_decide', 'overview', 'bots_feed', 'queue', 'queue_decide', 'doc_get', 'rep_save', 'rep_del'];
if ($FIN) {
    if (!in_array($ROLE, ['owner', 'accountant', 'admin'], true)) vslErr(404, 'NOT_FOUND', 'Страница не найдена');
    vsdGate($A, 'finance');                                                                          // «Финансы» — код из письма, 30 мин
} else {
    if (!in_array($ROLE, ['owner', 'admin', 'moderator'], true)) vslErr(404, 'NOT_FOUND', 'Страница не найдена');
    if ($ROLE === 'moderator' && !in_array($action, $MOD_OK, true)) vslErr(403, 'FORBIDDEN', 'Этот раздел доступен Владельцу и Администратору');
}
vslRate('travel72_a' . ($isGet ? 'r' : 'w'), (int)$A['id'], $isGet ? 1500 : 300, 600);
$in = $isGet || $action === 'fin_tariff_upload' ? [] : vslInput(['POST']);   // загрузка файла — multipart, CSRF проверяется в самом действии
$owner = $ROLE === 'owner';
$need = function (bool $ok, string $msg = 'Это действие вам недоступно') { if (!$ok) vslErr(403, 'FORBIDDEN', $msg); };
$log = function (string $act, string $obj = '', array $meta = []) use ($A) { vstrLog((int)$A['id'], $act, $obj, $meta); if (function_exists('vsdLog')) vsdLog($A, 'travel.' . $act, $obj, $meta); };
$page = fn() => max(1, min(500, (int)($_GET['page'] ?? 1)));
$q = fn() => vslText((string)($_GET['q'] ?? ''), 60);
$coRow = fn(array $r) => ['id' => (int)$r['id'], 'n' => (string)$r['name'], 'inn' => (string)$r['inn'], 'role' => $r['role'], 'role_t' => VSTR_ROLES[$r['role']] ?? '',
    'reg_kind' => $r['reg_kind'], 'reg_t' => VSTR_REG[$r['reg_kind']] ?? '', 'reg_no' => (string)$r['reg_no'], 'reg_link' => VSTR_REG_LINKS[$r['reg_kind']] ?? '',
    'op' => (string)($r['op_name'] ?? ''), 'op_rto' => (string)($r['op_rto'] ?? ''), 'fin' => (string)($r['fin_guarantee'] ?? ''), 'city' => (string)($r['city'] ?? ''),
    'site' => (string)($r['site_url'] ?? ''), 'status' => $r['status'], 'reg_ok' => (int)$r['reg_ok'] === 1, 'reg_at' => vslMsk($r['reg_checked_at'], 'd.m.Y H:i'),
    'reg_fail' => (int)$r['reg_fail_n'], 'docs_ok' => (int)$r['docs_ok'] === 1, 'docs' => array_map(fn($d) => mb_substr((string)$d, 0, 80), (array)json_decode((string)($r['docs_json'] ?? '[]'), true)),
    'free_until' => $r['free_until'] ? date('d.m.Y', strtotime((string)$r['free_until'])) : '', 'plan' => $r['plan'], 'reason' => (string)($r['reject_reason'] ?? ''), 'note' => (string)($r['note'] ?? ''),
    'at' => vslMsk($r['created_at'], 'd.m.Y'), 'offers' => (int)($r['offers_n'] ?? 0),
    'legal_addr' => (string)($r['legal_addr'] ?? ''), 'fin_doc' => (string)($r['fin_doc_no'] ?? ''), 'fin_until' => $r['fin_until'] ? date('d.m.Y', strtotime((string)$r['fin_until'])) : '',
    'offer_ok' => !empty($r['offer_ok_at']), 'consent' => !empty($r['consent_at']), 'reg_match' => (int)($r['reg_match'] ?? 0) === 1, 'reg_name' => (string)($r['reg_name'] ?? ''),
    'reg_src' => (string)($r['reg_src'] ?? ''), 'inn_status' => (string)($r['inn_status'] ?? 'unknown'),
    'stamp' => (string)($r['stamp'] ?? ''), 'stamp_why' => vstrStampWhy($r, (int)($r['open_flag'] ?? 0) > 0)];
$ofRow = function (array $r): array {
    $c = vstrCard($r);
    return $c + ['status' => $r['status'], 'robot' => json_decode((string)($r['robot_json'] ?? '{}'), true) ?: [], 'reason' => (string)($r['reject_reason'] ?? ''),
        'ksr' => (string)($r['ksr_no'] ?? ''), 'bus' => (string)($r['bus_license'] ?? ''), 'views' => (int)$r['views'], 'contacts' => (int)$r['contacts'], 'at' => vslMsk($r['created_at'], 'd.m.Y H:i')];
};
$paRow = fn(array $p) => ['id' => (int)$p['id'], 'code' => $p['code'], 't' => $p['title'], 'kinds' => array_values(array_filter(explode(',', (string)$p['kinds']))), 'enabled' => (int)$p['enabled'] === 1,
    'search_url' => (string)$p['search_url'], 'report_url' => (string)($p['report_url'] ?? ''), 'deeplink_url' => (string)$p['deeplink_url'], 'allowed_hosts' => (string)$p['allowed_hosts'],
    'map_json' => (string)($p['map_json'] ?? ''), 'marker' => (string)($p['marker'] ?? ''), 'erid' => (string)($p['erid'] ?? ''), 'advertiser' => (string)($p['advertiser'] ?? ''),
    'timeout_ms' => (int)$p['timeout_ms'], 'cache_min' => (int)$p['cache_min'], 'pct_hint' => (string)($p['pct_hint'] ?? ''),
    'about' => (string)($p['about'] ?? ''), 'rates' => json_decode((string)($p['rates_json'] ?? '{}'), true) ?: (object)[], 'cookie_days' => $p['cookie_days'] !== null ? (int)$p['cookie_days'] : null,
    'payout_terms' => (string)($p['payout_terms'] ?? ''), 'connect_terms' => (string)($p['connect_terms'] ?? ''), 'tariff_at' => vslMsk($p['tariff_at'] ?? null, 'd.m.Y'),
    'reward_model' => (string)($p['reward_model'] ?? 'pct'), 'hold_days' => (int)($p['hold_days'] ?? 45), 'min_payout_kop' => (int)($p['min_payout_kop'] ?? 0),
    'key_set' => !empty($p['key_enc']), 'key_fp' => $p['key_fp'] ? '…' . substr((string)$p['key_fp'], -4) : '', 'secret_set' => !empty($p['secret_enc']),
    'last_ok' => vslMsk($p['last_ok_at'], 'd.m.Y H:i'), 'last_err' => (string)($p['last_err'] ?? ''), 'fail_n' => (int)$p['fail_n']];
$CO_SQL = 'SELECT c.*, (SELECT COUNT(*) FROM ' . VSTR_T_OF . " o WHERE o.company_id = c.id AND o.status = 'active') offers_n, " . vstrStampSql2('c') . ' stamp, (SELECT COUNT(*) FROM ' . VSTR_T_FL . " f WHERE f.company_id = c.id AND f.kind = 'registry' AND f.status = 'open') open_flag FROM " . VSTR_T_CO . ' c';
$OF_SQL = 'SELECT o.*, c.name co_name, c.role co_role, c.reg_kind, c.reg_no, c.rating10, c.reviews_n, c.docs_ok FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . ' c ON c.id = o.company_id';

try {
    switch ($action) {
        /* ---------------- обзор ---------------- */
        case 'overview': {
            $cnt = fn(string $sql, array $a = []) => (int)vstrVal($sql, $a);
            vslOk(['on' => vstrOn(), 'role' => $ROLE,
                'cos' => ['new' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_CO . " WHERE status IN ('new','checking')"), 'ok' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_CO . " WHERE status = 'ok' AND reg_ok = 1"),
                    'noreg' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_CO . " WHERE status = 'ok' AND reg_ok = 0")],
                'offers' => ['review' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_OF . " WHERE status = 'review'"), 'active' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_OF . " WHERE status = 'active'"),
                    'expired' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_OF . " WHERE status = 'expired' AND updated_at > UTC_TIMESTAMP() - INTERVAL 7 DAY")],
                'clicks7' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_CL . ' WHERE at > UTC_TIMESTAMP() - INTERVAL 7 DAY'),
                'partners' => ['on' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_PA . ' WHERE enabled = 1'), 'bad' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_PA . ' WHERE enabled = 1 AND fail_n >= 3')],
                'strip' => ['need_o' => vstrNum('min_offers_strip'), 'need_c' => vstrNum('min_cos_strip'), 'ready' => vstrStripOn()],
                'places' => ['all' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_PL), 'nocode' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_PL . " WHERE code = ''"), 'chk' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_PL . ' WHERE chk = 1')],
                'bots' => array_map(function (string $b) { $hb = (string)(vstrCfgAll()['hb.' . $b] ?? ''); [$at, $res] = array_pad(explode('|', $hb, 2), 2, '');
                    return ['code' => 'travel_' . $b, 'at' => $at !== '' ? vslMsk(gmdate('Y-m-d H:i:s', (int)strtotime($at)), 'd.m.Y H:i') : '', 'age' => $at !== '' ? (int)((time() - (int)strtotime($at)) / 60) : null, 'res' => mb_substr((string)vstrVal('SELECT JSON_UNQUOTE(JSON_EXTRACT(meta, \'$.t\')) FROM ' . VSTR_T_LOG . ' WHERE bot = ? AND at > UTC_TIMESTAMP() - INTERVAL 7 DAY ORDER BY at DESC LIMIT 1', [$b]), 0, 200)]; }, ['admin', 'report', 'suggest', 'routes', 'partners', 'moder', 'registry', 'fresh', 'complaints', 'fraud', 'finance', 'docs', 'reputation', 'tariffs', 'sverka']),
                'bots_off' => array_values(array_map(fn($k) => substr($k, 4), array_keys(array_filter(vstrCfgAll(), fn($v, $k) => str_starts_with((string)$k, 'off.') && $v === '1', ARRAY_FILTER_USE_BOTH)))),
                'bots_day' => vstrRows('SELECT bot, COUNT(*) n, MAX(at) last FROM ' . VSTR_T_LOG . ' WHERE bot IS NOT NULL AND at > UTC_TIMESTAMP() - INTERVAL 1 DAY GROUP BY bot'),
                'wait' => ['flags' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_FL . " WHERE status = 'open'"), 'complaints' => $cnt('SELECT COUNT(*) FROM ' . VSTR_T_CP . " WHERE status IN ('queue','hidden')")]]);
        }
        /* ---------------- боты в действии (лента) и очередь человека ---------------- */
        case 'bots_feed': {
            $bot = vslGet('bot', ['', 'admin', 'report', 'suggest', 'routes', 'partners', 'moder', 'registry', 'fresh', 'complaints', 'fraud', 'finance'], '');
            $hrs = max(1, min(168, (int)($_GET['hours'] ?? 24)));
            $rows = vstrRows('SELECT id, at, bot, action, object, meta FROM ' . VSTR_T_LOG . ' WHERE bot IS NOT NULL AND at > UTC_TIMESTAMP() - INTERVAL ? HOUR' . ($bot !== '' ? ' AND bot = ?' : '') . ' ORDER BY id DESC LIMIT 200', $bot !== '' ? [$hrs, $bot] : [$hrs]);
            vslOk(['items' => array_values(array_filter(array_map(function ($r) { $m = json_decode((string)$r['meta'], true) ?: [];
                return isset($m['t']) ? ['id' => (int)$r['id'], 'at' => vslMsk($r['at'], 'd.m H:i'), 'bot' => (string)$r['bot'], 'a' => (string)$r['action'], 't' => mb_substr((string)$m['t'], 0, 240)] : null; }, $rows)))]);
        }
        case 'queue': {
            $fl = vstrRows('SELECT id, kind, offer_id, company_id, bot, info, created_at FROM ' . VSTR_T_FL . " WHERE status = 'open' ORDER BY id DESC LIMIT 100");
            $cp = vstrRows('SELECT offer_id, company_id, SUM(status = \'hidden\') hid, COUNT(*) n, SUM(weight) w, GROUP_CONCAT(DISTINCT reason) rs, MIN(created_at) first FROM ' . VSTR_T_CP . " WHERE status IN ('queue','hidden') GROUP BY offer_id, company_id ORDER BY w DESC LIMIT 100");
            vslOk(['flags' => array_map(fn($r) => ['id' => (int)$r['id'], 'kind' => $r['kind'], 'offer' => (int)$r['offer_id'], 'co' => (int)$r['company_id'], 'bot' => $r['bot'], 't' => (string)$r['info'], 'at' => vslMsk($r['created_at'], 'd.m H:i')], $fl),
                'complaints' => array_map(fn($r) => ['offer' => (int)$r['offer_id'], 'co' => (int)$r['company_id'], 'hidden' => (int)$r['hid'] > 0, 'n' => (int)$r['n'], 'w' => (int)$r['w'],
                    'reasons' => array_values(array_map(fn($k) => VSTR_COMPLAINT[$k][0] ?? $k, array_filter(explode(',', (string)$r['rs'])))), 'late' => strtotime($r['first'] . ' UTC') < time() - 86400], $cp)]);   // кто пожаловался — не отдаётся
        }
        case 'queue_decide': {
            $type = (string)($in['type'] ?? ''); $act = (string)($in['act'] ?? '');
            if (!in_array($type, ['flag', 'complaint'], true) || !in_array($act, ['done', 'dismiss', 'hide', 'restore'], true)) vslErr(422, 'BAD_INPUT', 'Неверное действие');
            $id = vslId($in['id'] ?? ''); $note = vslText($in['note'] ?? '', 300);
            if ($type === 'flag') {
                $need(in_array($act, ['done', 'dismiss'], true), 'Для пометки — «Проверено» или «Нарушения нет»');
                $n = vstrExec('UPDATE ' . VSTR_T_FL . " SET status = ?, decided_by = ?, decided_at = UTC_TIMESTAMP() WHERE id = ? AND status = 'open'", [$act === 'done' ? 'done' : 'dismissed', (int)$A['id'], $id]);
                if (!$n) vslErr(409, 'STALE', 'Пометку уже разобрали');
            } else {                                                                                      // id = номер предложения: решение по всем его жалобам сразу
                if ($act === 'hide') { vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'hidden', reject_reason = ? WHERE id = ?", [$note !== '' ? $note : 'Скрыто модератором по обращениям посетителей', $id]); }
                if ($act === 'restore' || $act === 'dismiss') vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'active', reject_reason = NULL WHERE id = ? AND status = 'hidden' AND reject_reason LIKE 'Временно скрыто до проверки%'", [$id]);
                vstrExec('UPDATE ' . VSTR_T_CP . " SET status = ?, decided_by = ?, decided_at = UTC_TIMESTAMP() WHERE offer_id = ? AND status IN ('queue','hidden')", [$act === 'hide' || $act === 'done' ? 'done' : 'dismissed', (int)$A['id'], $id]);
                vstrExec('UPDATE ' . VSTR_T_FL . " SET status = 'done', decided_by = ?, decided_at = UTC_TIMESTAMP() WHERE kind = 'complaint' AND offer_id = ? AND status = 'open'", [(int)$A['id'], $id]);
            }
            $log('queue_' . $type . '_' . $act, ($type === 'flag' ? 'fl' : 'of') . $id, ['note' => $note]);
            vslOk(['ok' => true]);
        }
        case 'flags': {
            $f = []; foreach (VSTR_FLAGS as $k => $d) $f[$k] = ['t' => $d[0], 'what' => $d[1], 'on' => $d[2], 'off' => $d[3], 'who' => $d[4], 'v' => vstrFlag($k), 'owner' => $d[6] === 'owner', 'lock' => $d[6] === 'owner' ? !$owner : false];
            $n = []; foreach (VSTR_NUMS as $k => $d) $n[$k] = ['t' => $d[0], 'min' => $d[1], 'max' => $d[2], 'v' => vstrNum($k), 'what' => $d[4]];
            vslOk(['flags' => $f, 'nums' => $n]);
        }
        case 'flag': {
            $k = (string)($in['k'] ?? ''); $d = VSTR_FLAGS[$k] ?? vslErr(400, 'BAD_FLAG');
            $v = !empty($in['v']);
            if ($d[6] === 'owner') { $need($owner, 'Этот выключатель меняет только Владелец'); vsdConfirm($A, 'Путешествия: «' . $d[0] . '» → ' . ($v ? 'вкл' : 'выкл')); }
            vstrSetCfg('f.' . $k, $v ? '1' : '0', (int)$A['id']); $log('flag', $k, ['v' => $v]);
            vslOk(['ok' => true]);
        }
        case 'num': {
            $k = (string)($in['k'] ?? ''); $d = VSTR_NUMS[$k] ?? vslErr(400, 'BAD_NUM');
            $v = (int)($in['v'] ?? 0); if ($v < $d[1] || $v > $d[2]) vslErr(422, 'RANGE', 'Допустимо от ' . $d[1] . ' до ' . $d[2]);
            vstrSetCfg('n.' . $k, (string)$v, (int)$A['id']); $log('num', $k, ['v' => $v]);
            vslOk(['ok' => true]);
        }
        /* ---------------- туркомпании ---------------- */
        case 'companies': {
            $st = vslGet('st', ['new', 'ok', 'noreg', 'rejected', 'blocked', 'all'], 'new'); $w = []; $a = [];
            if ($st === 'new') $w[] = "c.status IN ('new','checking')"; elseif ($st === 'noreg') $w[] = "c.status = 'ok' AND c.reg_ok = 0"; elseif ($st !== 'all') { $w[] = 'c.status = ?'; $a[] = $st; }
            if (($qq = $q()) !== '') { $w[] = '(c.name LIKE ? OR c.inn LIKE ? OR c.reg_no LIKE ?)'; $l = '%' . vstrLike($qq) . '%'; array_push($a, $l, $l, $l); }
            $where = $w ? ' WHERE ' . implode(' AND ', $w) : ''; $p = $page();
            $total = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_CO . ' c' . $where, $a);
            vslOk(['items' => array_map($coRow, vstrRows($CO_SQL . $where . ' ORDER BY c.updated_at DESC LIMIT 30 OFFSET ' . (($p - 1) * 30), $a)), 'total' => $total, 'pages' => (int)ceil($total / 30)]);
        }
        case 'company': {
            $r = vstrRow($CO_SQL . ' WHERE c.id = ?', [vslId($_GET['id'] ?? '')]) ?? vslErr(404, 'NOT_FOUND');
            vslOk(['company' => $coRow($r), 'offers' => array_map($ofRow, vstrRows($OF_SQL . ' WHERE o.company_id = ? ORDER BY o.id DESC LIMIT 50', [(int)$r['id']])),
                'log' => vstrRows('SELECT at, action, admin_id, bot FROM ' . VSTR_T_LOG . " WHERE object = ? ORDER BY id DESC LIMIT 30", ['co' . (int)$r['id']]),
                'files' => array_map(fn($d) => ['id' => (int)$d['id'], 'n' => (string)$d['orig_name'], 'kind' => $d['kind'], 'kb' => (int)ceil($d['size_b'] / 1024), 'st' => $d['st'], 'why' => (string)($d['why'] ?? ''),
                    's1' => json_decode((string)($d['s1_json'] ?? '{}'), true) ?: [], 's2' => json_decode((string)($d['s2_json'] ?? '{}'), true) ?: [], 'at' => vslMsk($d['created_at'], 'd.m.Y H:i')],
                    vstrRows('SELECT * FROM ' . VSTR_T_DOC . ' WHERE company_id = ? ORDER BY id DESC LIMIT 20', [(int)$r['id']])),
                'rep' => array_map(fn($x) => ['id' => (int)$x['id'], 'host' => $x['host'], 'url' => $x['url'], 'rating' => $x['rating10'] !== null ? (int)$x['rating10'] / 10 : null, 'reviews' => $x['reviews_n'] !== null ? (int)$x['reviews_n'] : null,
                    'prev' => $x['prev_rating10'] !== null ? (int)$x['prev_rating10'] / 10 : null, 'st' => $x['st'], 'at' => vslMsk($x['checked_at'], 'd.m.Y'), 'by_co' => $x['added_by'] === null],
                    vstrRows('SELECT * FROM ' . VSTR_T_RP . ' WHERE company_id = ? ORDER BY id LIMIT 10', [(int)$r['id']]))]);
        }
        case 'doc_get': {                                                                              // только «чистый» файл, только скачиванием, каждое открытие — в журнал
            $d = vstrRow('SELECT * FROM ' . VSTR_T_DOC . " WHERE id = ? AND st = 'clean'", [vslId($_GET['id'] ?? '')]) ?? vslErr(404, 'NOT_FOUND', 'Документ не найден или ещё не прошёл обе проверки');
            $path = vstrDocDir('clean') . '/' . $d['store_name'];
            if (!preg_match('/^[0-9a-f]{40}$/', (string)$d['store_name']) || !is_file($path)) vslErr(404, 'NOT_FOUND');
            $log('doc_get', 'co' . (int)$d['company_id'], ['doc' => (int)$d['id']]);
            header('Content-Type: ' . ['pdf' => 'application/pdf', 'jpg' => 'image/jpeg', 'png' => 'image/png'][$d['kind']]);
            header('Content-Disposition: attachment; filename="doc-' . (int)$d['id'] . '.' . $d['kind'] . '"');
            header('X-Content-Type-Options: nosniff'); header("Content-Security-Policy: sandbox; default-src 'none'"); header('Content-Length: ' . filesize($path));
            readfile($path); exit;
        }
        case 'rep_save': {                                                                             // адрес ОТКРЫТОЙ карточки компании для бота «Репутация»
            $cid = vslId($in['company_id'] ?? ''); $u = trim((string)($in['url'] ?? ''));
            if (!vstrVal('SELECT id FROM ' . VSTR_T_CO . ' WHERE id = ?', [$cid])) vslErr(404, 'NOT_FOUND');
            if (!preg_match('~^https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/[^\s<>"\']*)?$~', $u) || mb_strlen($u) > 400) vslErr(422, 'BAD_URL', 'Полный адрес открытой страницы, с https://');
            if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_RP . ' WHERE company_id = ?', [$cid]) >= 5) vslErr(422, 'MAX', 'Не больше 5 источников на компанию');
            vstrExec('INSERT IGNORE INTO ' . VSTR_T_RP . ' (company_id, url, host, added_by) VALUES (?, ?, ?, ?)', [$cid, $u, strtolower((string)parse_url($u, PHP_URL_HOST)), (int)$A['id']]);
            $log('rep_save', 'co' . $cid, ['host' => parse_url($u, PHP_URL_HOST)]); vslOk(['ok' => true]);
        }
        case 'rep_del': {
            $id = vslId($in['id'] ?? ''); $cid = (int)vstrVal('SELECT company_id FROM ' . VSTR_T_RP . ' WHERE id = ?', [$id]) ?: vslErr(404, 'NOT_FOUND');
            vstrExec('DELETE FROM ' . VSTR_T_RP . ' WHERE id = ?', [$id]); $log('rep_del', 'co' . $cid, ['rep' => $id]); vslOk(['ok' => true]);
        }
        case 'co_decide': {
            $id = vslId($in['id'] ?? ''); $act = (string)($in['act'] ?? '');
            $reason = vslText($in['reason'] ?? '', 300); $note = vslText($in['note'] ?? '', 500);
            $r = vstrRow('SELECT * FROM ' . VSTR_T_CO . ' WHERE id = ?', [$id]) ?? vslErr(404, 'NOT_FOUND');
            switch ($act) {
                case 'approve':                                                                       // запись в реестре проверена человеком по ссылке
                    $free = vstrFlag('free_start') && !$r['free_until'] ? date('Y-m-d', strtotime('+' . vstrNum('free_months') . ' months')) : $r['free_until'];
                    vstrExec('UPDATE ' . VSTR_T_CO . " SET status = 'ok', reg_ok = 1, reg_fail_n = 0, reg_checked_at = UTC_TIMESTAMP(), free_until = ?, reject_reason = NULL WHERE id = ?", [$free, $id]); break;
                case 'reject':  if ($reason === '') vslErr(422, 'REASON', 'Укажите причину — её увидит компания');
                    vstrExec('UPDATE ' . VSTR_T_CO . " SET status = 'rejected', reject_reason = ? WHERE id = ?", [$reason, $id]); break;
                case 'block':   if ($reason === '') vslErr(422, 'REASON', 'Укажите причину');
                    vstrExec('UPDATE ' . VSTR_T_CO . " SET status = 'blocked', reject_reason = ? WHERE id = ?", [$reason, $id]);
                    vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'hidden' WHERE company_id = ? AND status = 'active'", [$id]); break;
                case 'recheck': vstrExec('UPDATE ' . VSTR_T_CO . " SET status = 'checking' WHERE id = ?", [$id]); break;
                case 'docs_ok': if (empty($r['docs_json']) || $r['docs_json'] === '[]') vslErr(409, 'NO_DOCS', 'Компания не загрузила документы — подтверждать нечего');
                    vstrExec('UPDATE ' . VSTR_T_CO . ' SET docs_ok = 1 WHERE id = ?', [$id]); break;
                case 'reg_confirm':                                                                   // ручная сверка: модератор открыл реестр и выписку ЕГРЮЛ/ЕГРИП, всё совпало
                    if (mb_strlen($reason) < 10) vslErr(422, 'REASON', 'Напишите, где и что сверили (реестр, номер, дата выписки ЕГРЮЛ)');
                    vstrExec('UPDATE ' . VSTR_T_CO . " SET reg_ok = 1, reg_match = 1, inn_status = 'active', reg_src = 'manual', reg_fail_n = 0, reg_checked_at = UTC_TIMESTAMP() WHERE id = ?", [$id]);
                    vstrExec('UPDATE ' . VSTR_T_FL . " SET status = 'done', decided_by = ?, decided_at = UTC_TIMESTAMP() WHERE company_id = ? AND kind = 'registry' AND status = 'open'", [(int)$A['id'], $id]);
                    vstrSay('human', 'reg_confirm', 'Модератор: компания №' . $id . ' сверена вручную по реестру и выписке ЕГРЮЛ — совпало', 'co' . $id); break;
                case 'inn_closed':                                                                    // по выписке компания ликвидирована / ИП прекратил деятельность
                    vstrExec('UPDATE ' . VSTR_T_CO . " SET inn_status = 'closed', reg_ok = 0, reg_match = 0 WHERE id = ?", [$id]); break;
                case 'docs_no': vstrExec('UPDATE ' . VSTR_T_CO . ' SET docs_ok = 0 WHERE id = ?', [$id]); break;
                case 'note':    vstrExec('UPDATE ' . VSTR_T_CO . ' SET note = ? WHERE id = ?', [$note, $id]); break;
                default: vslErr(400, 'BAD_ACT');
            }
            $log('co_' . $act, 'co' . $id, ['reason' => $reason]);
            if (function_exists('vsNotifyUser') && in_array($act, ['approve', 'reject', 'block'], true))                                        // АДАПТЕР 09: уведомление компании
                vsNotifyUser((int)$r['user_id'], 'travel', ['approve' => 'Компания проверена — можно размещать предложения', 'reject' => 'Проверка не пройдена: ' . $reason, 'block' => 'Размещение остановлено: ' . $reason][$act]);
            vslOk(['ok' => true]);
        }
        /* ---------------- предложения ---------------- */
        case 'offers': {
            $st = vslGet('st', ['review', 'active', 'rejected', 'hidden', 'expired', 'all'], 'review'); $w = []; $a = [];
            if ($st !== 'all') { $w[] = 'o.status = ?'; $a[] = $st; }
            if (($qq = $q()) !== '') { $w[] = '(o.title LIKE ? OR o.place LIKE ? OR c.name LIKE ?)'; $l = '%' . vstrLike($qq) . '%'; array_push($a, $l, $l, $l); }
            $where = $w ? ' WHERE ' . implode(' AND ', $w) : ''; $p = $page();
            $total = (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . ' c ON c.id = o.company_id' . $where, $a);
            vslOk(['items' => array_map($ofRow, vstrRows($OF_SQL . $where . ' ORDER BY o.updated_at DESC LIMIT 30 OFFSET ' . (($p - 1) * 30), $a)), 'total' => $total, 'pages' => (int)ceil($total / 30)]);
        }
        case 'offer': {
            $r = vstrRow($OF_SQL . ' WHERE o.id = ?', [vslId($_GET['id'] ?? '')]) ?? vslErr(404, 'NOT_FOUND');
            $o = $ofRow($r); $o['inc'] = json_decode((string)($r['inc_json'] ?? 'null'), true) ?: ['y' => [], 'n' => []]; $o['program'] = json_decode((string)($r['program_json'] ?? 'null'), true) ?: [];
            vslOk(['offer' => $o]);
        }
        case 'offer_decide': {
            $id = vslId($in['id'] ?? ''); $act = (string)($in['act'] ?? ''); $reason = vslText($in['reason'] ?? '', 300);
            $r = vstrRow('SELECT o.*, c.status cst, c.reg_ok FROM ' . VSTR_T_OF . ' o JOIN ' . VSTR_T_CO . ' c ON c.id = o.company_id WHERE o.id = ?', [$id]) ?? vslErr(404, 'NOT_FOUND');
            if ($act === 'approve') {
                if ($r['cst'] !== 'ok' || (int)$r['reg_ok'] !== 1) vslErr(409, 'COMPANY_NOT_OK', 'Сначала проверьте компанию по реестру');
                if ($r['kind'] === 'stay' && trim((string)$r['ksr_no']) === '') vslErr(409, 'NO_KSR', 'Жильё без номера в реестре средств размещения публиковать нельзя');
                if ($r['kind'] === 'bus' && trim((string)$r['bus_license']) === '') vslErr(409, 'NO_LICENSE', 'Нет номера лицензии на перевозки');
                vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'active', reject_reason = NULL WHERE id = ?", [$id]);
            } elseif (in_array($act, ['reject', 'hide'], true)) {
                if ($reason === '') vslErr(422, 'REASON', 'Укажите причину — её увидит компания');
                vstrExec('UPDATE ' . VSTR_T_OF . ' SET status = ?, reject_reason = ? WHERE id = ?', [$act === 'reject' ? 'rejected' : 'hidden', $reason, $id]);
            } elseif ($act === 'unhide') vstrExec('UPDATE ' . VSTR_T_OF . " SET status = 'review' WHERE id = ?", [$id]);
            else vslErr(400, 'BAD_ACT');
            $log('offer_' . $act, 'of' . $id, ['reason' => $reason]);
            vslOk(['ok' => true]);
        }
        /* ---------------- партнёры ---------------- */
        case 'partners':
            vslOk(['items' => array_map($paRow, vstrRows('SELECT * FROM ' . VSTR_T_PA . ' ORDER BY id'))]);
        case 'partner_save': {
            $need($owner || $ROLE === 'admin');
            $id = (int)($in['id'] ?? 0);
            $code = strtolower(vslText($in['code'] ?? '', 32)); if (!preg_match('/^[a-z][a-z0-9_]{1,31}$/', $code)) vslErr(422, 'BAD_CODE', 'Код — латиница и цифры, начинается с буквы');
            $kinds = array_values(array_intersect((array)($in['kinds'] ?? []), ['avia', 'rail', 'bus', 'stay'])); if (!$kinds) vslErr(422, 'KINDS', 'Отметьте, что продаёт партнёр');
            $url = function ($v, bool $req) { $v = trim((string)$v); if ($v === '' && !$req) return null; if (!preg_match('~^https://[A-Za-z0-9.-]+(/[^\s<>"\']*)?$~', $v) || strlen($v) > 500) vslErr(422, 'BAD_URL', 'Адрес должен начинаться с https:// и быть без пробелов'); return $v; };
            $hosts = implode(' ', array_filter(preg_split('/[\s,]+/', strtolower(vslText($in['allowed_hosts'] ?? '', 300))) ?: [], fn($h) => preg_match('/^[a-z0-9.-]+\.[a-z]{2,}$/', $h)));
            $map = trim((string)($in['map_json'] ?? '')); if ($map !== '' && (strlen($map) > 4000 || !is_array(json_decode($map, true)))) vslErr(422, 'BAD_MAP', 'Разметка ответа — неверный JSON');
            $vals = [$code, vslText($in['title'] ?? '', 80) ?: $code, implode(',', $kinds), $url($in['search_url'] ?? '', true), $url($in['report_url'] ?? '', false), $url($in['deeplink_url'] ?? '', false),
                $hosts, $map ?: null, vslText($in['marker'] ?? '', 64) ?: null, vslText($in['erid'] ?? '', 64) ?: null, vslText($in['advertiser'] ?? '', 160) ?: null,
                max(500, min(8000, (int)($in['timeout_ms'] ?? 2500))), max(5, min(180, (int)($in['cache_min'] ?? 30))), vslText($in['pct_hint'] ?? '', 40) ?: null,
                in_array($in['reward_model'] ?? '', ['cpa', 'pct', 'mixed'], true) ? $in['reward_model'] : 'pct', max(0, min(365, (int)($in['hold_days'] ?? 45))), max(0, min(100000000, (int)($in['min_payout_kop'] ?? 0)))];
            $en = !empty($in['enabled']);
            if ($en) { $need($owner, 'Включает партнёра только Владелец'); if ($hosts === '') vslErr(422, 'HOSTS', 'Укажите, на какие сайты партнёра можно переводить посетителей');
                if (trim((string)($in['erid'] ?? '')) === '') vslErr(422, 'ERID', 'Без маркировки рекламы (erid) партнёра включать нельзя'); vsdConfirm($A, 'Путешествия: включить партнёра ' . $code); }
            if ($id) vstrExec('UPDATE ' . VSTR_T_PA . ' SET code=?, title=?, kinds=?, search_url=?, report_url=?, deeplink_url=?, allowed_hosts=?, map_json=?, marker=?, erid=?, advertiser=?, timeout_ms=?, cache_min=?, pct_hint=?, reward_model=?, hold_days=?, min_payout_kop=?, enabled=? WHERE id=?', array_merge($vals, [(int)$en, $id]));
            else { vstrExec('INSERT INTO ' . VSTR_T_PA . ' (code, title, kinds, search_url, report_url, deeplink_url, allowed_hosts, map_json, marker, erid, advertiser, timeout_ms, cache_min, pct_hint, reward_model, hold_days, min_payout_kop, enabled) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)', $vals); $id = (int)vstrDb()->lastInsertId(); }
            $log('partner_save', 'pa' . $id, ['enabled' => $en]);
            vslOk(['ok' => true, 'id' => $id]);
        }
        case 'partner_enable': {                                                                       // выключатель с «?»: пришёл партнёр — включили (только Владелец, с кодом)
            $need($owner, 'Включает и выключает партнёра только Владелец');
            $id = vslId($in['id'] ?? ''); $on = !empty($in['on']);
            $p = vstrRow('SELECT * FROM ' . VSTR_T_PA . ' WHERE id = ?', [$id]) ?? vslErr(404, 'NOT_FOUND');
            if ($on) { if (trim((string)$p['allowed_hosts']) === '') vslErr(422, 'HOSTS', 'Сначала «Настроить»: куда можно переводить посетителя');
                if (trim((string)($p['erid'] ?? '')) === '') vslErr(422, 'ERID', 'Без маркировки рекламы (erid) партнёра включать нельзя');
                if (trim((string)($p['search_url'] ?? '')) === '' && trim((string)($p['deeplink_url'] ?? '')) === '') vslErr(422, 'URL', 'Нужен адрес поиска или ссылка на оформление'); }
            vsdConfirm($A, 'Путешествия: ' . ($on ? 'включить' : 'выключить') . ' партнёра #' . $id);
            vstrExec('UPDATE ' . VSTR_T_PA . ' SET enabled = ?, fail_n = 0 WHERE id = ?', [$on ? 1 : 0, $id]);
            $log('partner_enable', 'pa' . $id, ['on' => $on]); vslOk(['ok' => true]);
        }
        case 'bot_on': {                                                                               // бот отключён главным после 3 сбоев — человек проверил и включает
            $need($owner || $ROLE === 'admin');
            $b = preg_match('/^[a-z]{3,12}$/', (string)($in['bot'] ?? '')) ? (string)$in['bot'] : vslErr(422, 'BOT');
            vstrSetCfg('off.' . $b, '0', (int)$A['id']); vstrSetCfg('err.' . $b, '0', (int)$A['id']);
            $log('bot_on', $b); vslOk(['ok' => true]);
        }
        case 'partner_secret': {                                                                      // ключ — только Владелец, только с кодом (закон 17.10)
            $need($owner, 'Ключи вносит только Владелец');
            $p = vstrRow('SELECT id, code FROM ' . VSTR_T_PA . ' WHERE id = ?', [vslId($in['id'] ?? '')]) ?? vslErr(404, 'NOT_FOUND');
            $item = in_array($in['item'] ?? '', ['key', 'secret'], true) ? (string)$in['item'] : vslErr(400, 'BAD_ITEM');
            vsdConfirm($A, 'Путешествия: ключ партнёра ' . $p['code'] . ' (' . $item . ')', true);
            require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dlv/VsDlvSys.php'; // Credential dependency, after owner confirmation.
            vstrSetSecret((int)$p['id'], (string)$p['code'], $item, (string)($in['value'] ?? ''));
            $log('partner_secret', 'pa' . $p['id'], ['item' => $item]);                              // значение ключа в журнал НЕ пишется
            vslOk(['ok' => true]);
        }
        case 'partner_test':
            $need($owner || $ROLE === 'admin'); vslRate('travel72_test', (int)$A['id'], 20, 600);
            require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dlv/VsDlvSys.php'; // Credential dependency, after role, login and CSRF gates.
            $r = vstrPartnerTest(vslId($in['id'] ?? '')); $log('partner_test', 'pa' . (int)$in['id'], ['ok' => $r['ok']]);
            vslOk($r);
        /* ---------------- подборки ---------------- */
        case 'collections':
            vslOk(['items' => array_map(fn($c) => ['id' => (int)$c['id'], 'code' => $c['code'], 't' => $c['title'], 'sub' => (string)$c['sub'], 'rule' => json_decode((string)$c['rule_json'], true), 'sort' => (int)$c['sort'], 'enabled' => (int)$c['enabled'] === 1],
                vstrRows('SELECT * FROM ' . VSTR_T_COL . ' ORDER BY sort'))]);
        case 'collection_save': {
            $id = (int)($in['id'] ?? 0); $code = strtolower(vslText($in['code'] ?? '', 32)); if (!preg_match('/^[a-z][a-z0-9_]{1,31}$/', $code)) vslErr(422, 'BAD_CODE');
            $rule = (array)($in['rule'] ?? []); $ok = [];
            if (isset($rule['tag']) && in_array($rule['tag'], ['hot', 'weekend', 'russia', 'sea', 'abroad', 'kids', 'mountains', 'north'], true)) $ok['tag'] = $rule['tag'];
            if (($rule['from'] ?? '') === '$city') $ok['from'] = '$city';
            if (isset($rule['ids'])) $ok['ids'] = vslIds($rule['ids'], 40);
            if (!$ok) vslErr(422, 'RULE', 'Выберите правило подборки');
            $vals = [$code, vslText($in['title'] ?? '', 80), vslText($in['sub'] ?? '', 160), json_encode($ok), max(0, min(999, (int)($in['sort'] ?? 100))), (int)!empty($in['enabled'])];
            if ($id) vstrExec('UPDATE ' . VSTR_T_COL . ' SET code=?, title=?, sub=?, rule_json=?, sort=?, enabled=? WHERE id=?', array_merge($vals, [$id]));
            else vstrExec('INSERT INTO ' . VSTR_T_COL . ' (code, title, sub, rule_json, sort, enabled) VALUES (?,?,?,?,?,?)', $vals);
            vstrExec('DELETE FROM ' . VSTR_T_CA . ' WHERE exp_at < UTC_TIMESTAMP() + INTERVAL 1 HOUR');      // сбросить кеш витрины (подборки живут 5 мин; цены партнёров ≤ 1 ч)
            $log('collection_save', $code); vslOk(['ok' => true]);
        }
        /* ---------------- статистика (без рублей) ---------------- */
        case 'stats': {
            $d = max(1, min(365, (int)($_GET['days'] ?? 30)));
            vslOk(['days' => $d,
                'by_kind' => vstrRows('SELECT kind, COUNT(*) n FROM ' . VSTR_T_CL . ' WHERE at > UTC_TIMESTAMP() - INTERVAL ? DAY GROUP BY kind', [$d]),
                'by_day' => vstrRows('SELECT DATE(at) d, COUNT(*) n FROM ' . VSTR_T_CL . ' WHERE at > UTC_TIMESTAMP() - INTERVAL ? DAY GROUP BY DATE(at) ORDER BY d', [$d]),
                'partners' => vstrRows('SELECT p.title t, COUNT(c.id) clicks, (SELECT COUNT(*) FROM ' . VSTR_T_PO . " o WHERE o.partner_id = p.id AND o.status IN ('confirmed','paid') AND o.booked_at > UTC_TIMESTAMP() - INTERVAL ? DAY) orders
                    FROM " . VSTR_T_PA . ' p LEFT JOIN ' . VSTR_T_CL . ' c ON c.partner_id = p.id AND c.at > UTC_TIMESTAMP() - INTERVAL ? DAY GROUP BY p.id', [$d, $d]),
                'top_offers' => vstrRows('SELECT o.id, o.title t, o.views, o.contacts FROM ' . VSTR_T_OF . " o WHERE o.status = 'active' ORDER BY o.contacts DESC LIMIT 10"),
                'routes' => vstrRows('SELECT kind, r_from f, r_to t, SUM(n) n FROM ' . VSTR_T_RD . ' WHERE day >= UTC_DATE() - INTERVAL ? DAY GROUP BY kind, r_from, r_to ORDER BY n DESC LIMIT 15', [$d])]);
        }
        case 'journal':
            $p = $page();
            vslOk(['items' => array_map(fn($r) => ['at' => vslMsk($r['at'], 'd.m.Y H:i'), 'who' => $r['bot'] ? 'бот ' . $r['bot'] : 'сотрудник №' . (int)$r['admin_id'], 'action' => $r['action'], 'object' => (string)$r['object']],
                vstrRows('SELECT * FROM ' . VSTR_T_LOG . ' ORDER BY id DESC LIMIT 50 OFFSET ' . (($p - 1) * 50)))]);

        /* ================= ФИНАНСЫ → ПУТЕШЕСТВИЯ (рубли) ================= */
        case 'fin_overview': {
            [$from, $to] = [preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['from'] ?? '')) ? $_GET['from'] : date('Y-m-01'), preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['to'] ?? '')) ? $_GET['to'] : date('Y-m-d')];
            // ПРИЁМКА 19.10: статусы «оплачено» — те же, что в 31 (VSACC_PAID_ST, вкл. частичный/полный возврат: доход — в день оплаты, возврат — отдельной строкой в 31/70),
            // границы дня — МСК (как в 31 и 70), иначе суммы «Финансов → Путешествия» и «Бухгалтерии» расходились бы при возвратах и оплатах 00:00–03:00 МСК.
            $paidSt = defined('VSACC_PAID_ST') ? VSACC_PAID_ST : ['paid', 'active', 'scheduled', 'completed', 'expired', 'partially_refunded', 'refunded'];
            $orders = vstrRows("SELECT product_type code, COUNT(*) n, SUM(paid_money_kop) kop, COALESCE(SUM(refunded_money_kop), 0) ref_kop FROM vs_orders WHERE product_type LIKE 'travel\\_%' AND status IN (" . implode(',', array_fill(0, count($paidSt), '?')) . ")
                AND paid_at >= ? - INTERVAL 3 HOUR AND paid_at < ? + INTERVAL 21 HOUR GROUP BY product_type", array_merge($paidSt, [$from, $to]));   // АДАПТЕР 26/31: колонки как в VSACC_* (paid_at — UTC)
            vslOk(['from' => $from, 'to' => $to, 'orders' => $orders, 'partners' => vstrKudirRows($from, $to),
                'prices' => ['pack30' => vstrPriceKop('pack30_rub'), 'pack100' => vstrPriceKop('pack100_rub'), 'bump' => vstrPriceKop('bump_rub'), 'vip7' => vstrPriceKop('vip7_rub'), 'hot3' => vstrPriceKop('hot3_rub'), 'lead' => vstrPriceKop('lead_rub'), 'start_discount_pct' => vstrPriceKop('start_discount_pct')],
                'prices_url' => '/admin/prices.php?g=travel']);
        }
        case 'fin_settle': {
            $per = preg_match('/^\d{4}-\d{2}$/', (string)($_GET['period'] ?? '')) ? (string)$_GET['period'] : date('Y-m', strtotime('first day of last month'));
            $rows = vstrRows('SELECT p.id pid, p.title, p.pct_hint, s.* FROM ' . VSTR_T_PA . ' p LEFT JOIN ' . VSTR_T_ST . ' s ON s.partner_id = p.id AND s.period = ? ORDER BY p.id', [$per]);
            vslOk(['period' => $per, 'items' => array_map(fn($r) => ['pid' => (int)$r['pid'], 't' => $r['title'], 'pct' => (string)($r['pct_hint'] ?? ''), 'expected_kop' => (int)($r['expected_kop'] ?? 0),
                'act_kop' => $r['act_kop'] !== null ? (int)$r['act_kop'] : null, 'received_kop' => $r['received_kop'] !== null ? (int)$r['received_kop'] : null, 'withheld_kop' => $r['withheld_kop'] !== null ? (int)$r['withheld_kop'] : null,
                'act_no' => (string)($r['act_no'] ?? ''), 'act_date' => (string)($r['act_date'] ?? ''), 'pay_doc' => (string)($r['pay_doc'] ?? ''), 'received_at' => (string)($r['received_at'] ?? ''),
                'status' => (string)($r['status'] ?? 'open'), 'note' => (string)($r['note'] ?? ''),
                // ПРИЁМКА 19.10: каждое поступление по акту — отдельной строкой (частичные оплаты партнёра не затираются)
                'pays' => array_map(fn($x) => ['kop' => (int)$x['amount_kop'], 'doc' => (string)$x['pay_doc'], 'at' => (string)$x['received_at'], 'final' => (int)$x['is_final'] === 1],
                    vstrRows('SELECT amount_kop, pay_doc, received_at, is_final FROM ' . VSTR_T_SP . ' WHERE partner_id = ? AND period = ? ORDER BY received_at, id', [(int)$r['pid'], $per])),
                'final' => (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_SP . ' WHERE partner_id = ? AND period = ? AND is_final = 1', [(int)$r['pid'], $per]) > 0], $rows)]);
        }
        case 'fin_expected': {                                                                         // А = подтверждённые заказы по нашим меткам за месяц
            $per = preg_match('/^\d{4}-\d{2}$/', (string)($in['period'] ?? '')) ? (string)$in['period'] : vslErr(422, 'PERIOD');
            foreach (vstrRows('SELECT partner_id, SUM(commission_kop) s FROM ' . VSTR_T_PO . " WHERE status IN ('confirmed','paid') AND DATE_FORMAT(booked_at, '%Y-%m') = ? GROUP BY partner_id", [$per]) as $r)
                vstrExec('INSERT INTO ' . VSTR_T_ST . ' (partner_id, period, expected_kop) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE expected_kop = VALUES(expected_kop)', [(int)$r['partner_id'], $per, (int)$r['s']]);
            $log('fin_expected', $per); vslOk(['ok' => true]);
        }
        case 'fin_settle_save': {
            $need($ROLE === 'owner' || $ROLE === 'accountant', 'Сверку вносят Владелец или Бухгалтер');
            $pid = vslId($in['partner_id'] ?? ''); $per = preg_match('/^\d{4}-\d{2}$/', (string)($in['period'] ?? '')) ? (string)$in['period'] : vslErr(422, 'PERIOD');
            $kop = function ($v) { if ($v === null || $v === '') return null; if (!is_int($v) && !(is_string($v) && preg_match('/^\d{1,12}$/', $v))) vslErr(422, 'BAD_SUM', 'Сумма — в копейках, целым числом'); return (int)$v; };
            $date = function ($v) { $v = (string)($v ?? ''); if ($v === '') return null; if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', $v)) vslErr(422, 'BAD_DATE'); return $v; };
            $act = $kop($in['act_kop'] ?? null); $rec = $kop($in['received_kop'] ?? null); $rAt = $date($in['received_at'] ?? null);
            if ($rec !== null && $rAt === null) vslErr(422, 'NEED_DATE', 'Укажите дату поступления — это дата дохода в КУДиР');
            if ($rec !== null && trim((string)($in['pay_doc'] ?? '')) === '') vslErr(422, 'NEED_DOC', 'Укажите номер платёжного поручения');
            // ПРИЁМКА 19.10: поступление (В) — ОТДЕЛЬНАЯ строка vs_travel_settle_pay (каждая п/п — своя строка КУДиР в день поступления, ничего не затирается).
            // «Последнее поступление по акту» (final, по умолчанию да) закрывает акт: удержание сети = Б − сумма поступлений, идёт в доход этой строкой (УСН).
            $doc = vslText($in['pay_doc'] ?? '', 40); $final = !array_key_exists('final', $in) || !empty($in['final']);
            if ($rec !== null && $rec <= 0) vslErr(422, 'BAD_SUM', 'Поступление — больше нуля');
            if ($rec !== null && (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_SP . ' WHERE partner_id = ? AND period = ? AND is_final = 1', [$pid, $per]) > 0)
                vslErr(409, 'CLOSED', 'По этому акту уже внесено последнее поступление. Ошибка — исправляет Владелец сторно-строкой в «Бухгалтерии»');
            if ($rec !== null && (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_SP . ' WHERE partner_id = ? AND period = ? AND pay_doc = ?', [$pid, $per, $doc]) > 0) vslErr(409, 'DUP_DOC', 'Платёжное поручение № ' . $doc . ' по этому акту уже внесено');
            $exp = (int)(vstrVal('SELECT expected_kop FROM ' . VSTR_T_ST . ' WHERE partner_id = ? AND period = ?', [$pid, $per]) ?: 0);
            vsdConfirm($A, 'Путешествия: сверка партнёра #' . $pid . ' за ' . $per);
            $db = vstrDb(); $db->beginTransaction();
            try {
                vstrExec('INSERT INTO ' . VSTR_T_ST . ' (partner_id, period, act_kop, act_no, act_date, note, updated_by) VALUES (?,?,?,?,?,?,?)
                    ON DUPLICATE KEY UPDATE act_kop=COALESCE(VALUES(act_kop), act_kop), act_no=COALESCE(VALUES(act_no), act_no), act_date=COALESCE(VALUES(act_date), act_date), note=VALUES(note), updated_by=VALUES(updated_by)',
                    [$pid, $per, $act, vslText($in['act_no'] ?? '', 40) ?: null, $date($in['act_date'] ?? null), vslText($in['note'] ?? '', 300) ?: null, (int)$A['id']]);
                $st = vstrRow('SELECT id, act_kop FROM ' . VSTR_T_ST . ' WHERE partner_id = ? AND period = ? FOR UPDATE', [$pid, $per]);
                $actNow = $st['act_kop'] !== null ? (int)$st['act_kop'] : null;
                if ($rec !== null) {
                    $sumBefore = (int)vstrVal('SELECT COALESCE(SUM(amount_kop), 0) FROM ' . VSTR_T_SP . ' WHERE partner_id = ? AND period = ?', [$pid, $per]);
                    $wh = ($final && $actNow !== null) ? max(0, $actNow - $sumBefore - $rec) : 0;
                    vstrExec('INSERT INTO ' . VSTR_T_SP . ' (settle_id, partner_id, period, amount_kop, withheld_kop, pay_doc, received_at, is_final, created_by) VALUES (?,?,?,?,?,?,?,?,?)',
                        [(int)$st['id'], $pid, $per, $rec, $wh, $doc, $rAt, $final ? 1 : 0, (int)$A['id']]);
                }
                $agg = vstrRow('SELECT COUNT(*) n, COALESCE(SUM(amount_kop), 0) s, MAX(received_at) last_at, SUM(is_final) fin, SUM(withheld_kop) wh FROM ' . VSTR_T_SP . ' WHERE partner_id = ? AND period = ?', [$pid, $per]);
                $isFin = (int)$agg['fin'] > 0; $paidN = (int)$agg['n'];
                $status = $isFin ? (($actNow !== null && $exp > 0 && abs($actNow - $exp) * 100 > $exp * 3) ? 'diff' : 'paid') : ($actNow !== null ? 'act' : 'open');
                vstrExec('UPDATE ' . VSTR_T_ST . ' SET received_kop = ?, received_at = ?, pay_doc = ?, withheld_kop = ?, status = ? WHERE id = ?',
                    [$paidN ? (int)$agg['s'] : null, $agg['last_at'], $paidN ? mb_substr((string)vstrVal('SELECT GROUP_CONCAT(pay_doc ORDER BY received_at, id SEPARATOR \', \') FROM ' . VSTR_T_SP . ' WHERE partner_id = ? AND period = ?', [$pid, $per]), 0, 40) : null,
                     $isFin ? (int)$agg['wh'] : null, $status, (int)$st['id']]);
                $db->commit();
            } catch (Throwable $e) { $db->rollBack(); throw $e; }
            if ($status === 'diff') vstrAlert('travel.settle_diff', ['pid' => $pid]);
            $log('fin_settle_save', 'pa' . $pid, ['period' => $per, 'status' => $status]);
            vslOk(['ok' => true, 'status' => $status]);
        }
        case 'fin_free': {                                                                             // п. 37: бесплатный период и включение платного по компаниям
            vslOk(['months' => vstrNum('free_months'), 'items' => array_map(fn($c) => ['id' => (int)$c['id'], 'inn' => substr((string)$c['inn'], 0, 4) . '…', 'role_t' => VSTR_ROLES[$c['role']] ?? '',
                'free_until' => $c['free_until'] ? date('d.m.Y', strtotime((string)$c['free_until'])) : '', 'days' => $c['free_until'] ? (int)floor((strtotime((string)$c['free_until']) - strtotime('today')) / 86400) : null,
                'paid_on' => (int)$c['paid_on'] === 1, 'paid_at' => vslMsk($c['paid_on_at'], 'd.m.Y H:i'), 'paid_by' => $c['paid_on_by'] ? 'сотрудник №' . (int)$c['paid_on_by'] : '', 'offers' => (int)$c['n']],
                vstrRows('SELECT c.id, c.inn, c.role, c.free_until, c.paid_on, c.paid_on_at, c.paid_on_by, (SELECT COUNT(*) FROM ' . VSTR_T_OF . " o WHERE o.company_id = c.id AND o.status = 'active') n FROM " . VSTR_T_CO
                    . " c WHERE c.status = 'ok' ORDER BY c.paid_on, c.free_until IS NULL, c.free_until LIMIT 300"))]);
        }
        case 'fin_paid_switch': {
            $need($ROLE === 'owner' || $ROLE === 'accountant', 'Платное размещение включают только Бухгалтер или Владелец');
            $id = vslId($in['id'] ?? ''); $on = !empty($in['on']);
            $c = vstrRow('SELECT id, user_id, paid_on FROM ' . VSTR_T_CO . " WHERE id = ? AND status = 'ok'", [$id]) ?? vslErr(404, 'NOT_FOUND');
            if ((int)$c['paid_on'] === ($on ? 1 : 0)) vslErr(409, 'SAME', $on ? 'Платное уже включено' : 'Платное уже выключено');
            vsdConfirm($A, 'Путешествия: ' . ($on ? 'включить' : 'выключить') . ' платное размещение компании №' . $id);
            vstrExec('UPDATE ' . VSTR_T_CO . ' SET paid_on = ?, paid_on_by = ?, paid_on_at = UTC_TIMESTAMP() WHERE id = ?', [$on ? 1 : 0, (int)$A['id'], $id]);
            $log('fin_paid_switch', 'co' . $id, ['on' => $on]);                                              // журнал раздела + журнал финансовых действий 59
            if (function_exists('vsNotifyUser')) vsNotifyUser((int)$c['user_id'], 'travel', $on ? 'Для вашей компании включено платное размещение «Путешествий». Тарифы и продвижение — в кабинете; оплата через Кассу ВикСейл, чек на почту.' : 'Платное размещение «Путешествий» для вашей компании выключено — действуют бесплатные условия.');
            vslOk(['ok' => true]);
        }
        case 'fin_ledger': {                                                                           // п. 36: журнал записей учёта — ТОЛЬКО здесь («Финансы → Бухгалтерия»)
            $from = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['from'] ?? '')) ? $_GET['from'] : date('Y-01-01'); $to = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['to'] ?? '')) ? $_GET['to'] : date('Y-m-d');
            $K = ['accrual' => 'Начислено по отчёту партнёра', 'act' => 'Акт получен', 'receipt' => 'Поступление на р/с', 'withheld' => 'Удержание сети', 'storno' => 'Сторно', 'placement' => 'Оплата размещения (Касса)'];
            $rows = vstrRows('SELECT l.*, p.title FROM ' . VSTR_T_LG . ' l LEFT JOIN ' . VSTR_T_PA . ' p ON p.id = l.partner_id WHERE l.at BETWEEN ? AND ? ORDER BY l.at, l.id LIMIT 2000', [$from, $to]);
            vslOk(['from' => $from, 'to' => $to, 'items' => array_map(fn($r) => ['at' => date('d.m.Y', strtotime((string)$r['at'])), 'kind' => $r['kind'], 'kind_t' => $K[$r['kind']] ?? $r['kind'], 'who' => (string)($r['title'] ?? ($r['company_id'] ? 'компания №' . $r['company_id'] : '')),
                'period' => (string)($r['period'] ?? ''), 'kop' => (int)$r['amount_kop'], 'kudir' => (int)$r['in_kudir'] === 1, 'doc' => (string)($r['doc'] ?? ''), 'note' => (string)($r['note'] ?? ''), 'by' => $r['created_by'] ? 'сотрудник №' . (int)$r['created_by'] : 'бот'], $rows),
                'kudir_kop' => (int)vstrVal('SELECT COALESCE(SUM(amount_kop), 0) FROM ' . VSTR_T_LG . ' WHERE in_kudir = 1 AND at BETWEEN ? AND ?', [$from, $to])]);
        }
        case 'fin_tariffs': {                                                                          // «разговор» с ботом «Тарифы» по партнёру (или все ждущие решения)
            $pid = (int)($_GET['partner_id'] ?? 0);
            $rows = vstrRows('SELECT t.*, p.title FROM ' . VSTR_T_TF . ' t JOIN ' . VSTR_T_PA . ' p ON p.id = t.partner_id WHERE ' . ($pid ? 't.partner_id = ?' : "t.st IN ('parsed','wait_file','new')") . ' ORDER BY t.id DESC LIMIT 60', $pid ? [$pid] : []);
            vslOk(['can_apply' => in_array($ROLE, ['owner', 'accountant'], true), 'items' => array_map(fn($t) => ['id' => (int)$t['id'], 'pid' => (int)$t['partner_id'], 'partner' => (string)$t['title'], 'src' => $t['src'], 'st' => $t['st'],
                'reply' => (string)($t['reply'] ?? ''), 'agree' => $t['agree'] === null ? null : (int)$t['agree'] === 1, 'diff' => (json_decode((string)($t['proposal_json'] ?? '{}'), true) ?: [])['diff'] ?? [],
                'text' => mb_substr((string)($t['body'] ?? ''), 0, 400), 'at' => vslMsk($t['created_at'], 'd.m.Y H:i'), 'by' => 'сотрудник №' . (int)$t['created_by'],
                'decided' => $t['decided_at'] ? vslMsk($t['decided_at'], 'd.m.Y H:i') . ' · сотрудник №' . (int)$t['decided_by'] : ''], $rows)]);
        }
        case 'fin_tariff_submit': {                                                                    // текст письма → сразу «Тарифы» и «Сверка» (ответ человеку тут же)
            $pid = vslId($in['partner_id'] ?? ''); vstrVal('SELECT id FROM ' . VSTR_T_PA . ' WHERE id = ?', [$pid]) ?: vslErr(404, 'NOT_FOUND');
            $text = vstrTariffScrub((string)($in['text'] ?? ''));
            if (mb_strlen($text) < 15) vslErr(422, 'TEXT', 'Вставьте текст письма или условий партнёра (хотя бы пару строк)');
            if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_TF . ' WHERE created_by = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 HOUR', [(int)$A['id']]) >= 30) vslErr(429, 'RATE', 'Слишком часто — подождите немного');
            vstrExec('INSERT INTO ' . VSTR_T_TF . " (partner_id, src, body, st, created_by) VALUES (?, 'text', ?, 'new', ?)", [$pid, $text, (int)$A['id']]);
            $tid = (int)vstrDb()->lastInsertId(); vstrTariffProcess($tid); vstrTariffCheck($tid);
            $log('tariff_submit', 'pa' . $pid, ['tariff' => $tid]);
            vslOk(['ok' => true, 'id' => $tid, 'reply' => (string)vstrVal('SELECT reply FROM ' . VSTR_T_TF . ' WHERE id = ?', [$tid])]);
        }
        case 'fin_tariff_upload': {                                                                    // файл → щит документов (этап 1 здесь, этап 2 бот), разбор после «чисто»
            if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');
            $pid = vslId($_POST['partner_id'] ?? ''); vstrVal('SELECT id FROM ' . VSTR_T_PA . ' WHERE id = ?', [$pid]) ?: vslErr(404, 'NOT_FOUND');
            if ((int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_DOC . " WHERE purpose = 'tariff' AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY") >= 50) vslErr(429, 'RATE', 'Не больше 50 файлов тарифов в сутки');
            try { $docId = vstrTariffDocStage1($_FILES['file'] ?? [], $pid); } catch (DomainException $e) { vslErr(422, 'DOC', $e->getMessage()); }
            vstrExec('INSERT INTO ' . VSTR_T_TF . " (partner_id, src, doc_id, st, reply, created_by) VALUES (?, 'file', ?, 'wait_file', ?, ?)",
                [$pid, $docId, 'Файл принят и прошёл первую проверку безопасности. После второй, независимой проверки (до 5 минут) прочитаю условия и предложу изменения.', (int)$A['id']]);
            $log('tariff_upload', 'pa' . $pid, ['doc' => $docId]);
            vslOk(['ok' => true, 'id' => (int)vstrDb()->lastInsertId(), 'reply' => 'Файл принят и прошёл первую проверку безопасности. После второй, независимой проверки (до 5 минут) прочитаю условия и предложу изменения.']);
        }
        case 'fin_tariff_apply': {                                                                     // ТОЛЬКО человек: Бухгалтер или Владелец, с кодом из письма
            $need($ROLE === 'owner' || $ROLE === 'accountant', 'Применяют тариф только Бухгалтер или Владелец');
            $tid = vslId($in['id'] ?? '');
            vsdConfirm($A, 'Путешествия: применить тариф партнёра (сообщение №' . $tid . ')');
            try { $r = vstrTariffApply($tid, (int)$A['id'], !empty($in['manual_ok'])); } catch (DomainException $e) { vslErr(409, 'TARIFF', $e->getMessage()); }
            $log('fin_tariff_apply', 'pa' . $r['partner_id'], ['tariff' => $tid, 'manual_ok' => !empty($in['manual_ok']), 'before' => $r['before']]);
            vslOk(['ok' => true]);
        }
        case 'fin_tariff_reject': {
            $need($ROLE === 'owner' || $ROLE === 'accountant', 'Решение по тарифу — Бухгалтер или Владелец');
            $tid = vslId($in['id'] ?? '');
            if (!vstrExec('UPDATE ' . VSTR_T_TF . " SET st = 'rejected', decided_by = ?, decided_at = UTC_TIMESTAMP() WHERE id = ? AND st IN ('parsed','failed','new')", [(int)$A['id'], $tid])) vslErr(409, 'STALE', 'Уже решено');
            $log('fin_tariff_reject', 'tf' . $tid); vslOk(['ok' => true]);
        }
        case 'fin_partners': {                                                                         // кто, сколько, за что, когда пришло, что удержано, акты, сверка — по партнёрам за период
            $from = preg_match('/^\d{4}-\d{2}$/', (string)($_GET['from'] ?? '')) ? $_GET['from'] : date('Y') . '-01'; $to = preg_match('/^\d{4}-\d{2}$/', (string)($_GET['to'] ?? '')) ? $_GET['to'] : date('Y-m');
            $rows = vstrRows('SELECT p.id, p.title, p.reward_model, p.rates_json, p.hold_days, p.min_payout_kop, p.enabled, p.key_enc IS NOT NULL key_set, s.period, s.expected_kop, s.calc_a_kop, s.calc_b_kop, s.act_kop, s.act_no, s.act_date,
                    s.received_kop, s.received_at, s.withheld_kop, s.pay_doc, s.status FROM ' . VSTR_T_PA . ' p LEFT JOIN ' . VSTR_T_ST . ' s ON s.partner_id = p.id AND s.period BETWEEN ? AND ? ORDER BY p.id, s.period DESC LIMIT 600', [$from, $to]);
            vslOk(['from' => $from, 'to' => $to, 'items' => array_map(fn($r) => ['pid' => (int)$r['id'], 'partner' => (string)$r['title'], 'model' => $r['reward_model'], 'rates' => json_decode((string)($r['rates_json'] ?? '{}'), true) ?: (object)[],
                'hold' => (int)$r['hold_days'], 'min_kop' => (int)$r['min_payout_kop'], 'on' => (int)$r['enabled'] === 1, 'key' => (int)$r['key_set'] === 1, 'period' => (string)($r['period'] ?? ''),
                'expected' => $r['expected_kop'] !== null ? (int)$r['expected_kop'] : null, 'calc_a' => $r['calc_a_kop'] !== null ? (int)$r['calc_a_kop'] : null, 'calc_b' => $r['calc_b_kop'] !== null ? (int)$r['calc_b_kop'] : null,
                'act' => $r['act_kop'] !== null ? (int)$r['act_kop'] : null, 'act_doc' => $r['act_no'] ? 'акт № ' . $r['act_no'] . ($r['act_date'] ? ' от ' . date('d.m.Y', strtotime((string)$r['act_date'])) : '') : '',
                'received' => $r['received_kop'] !== null ? (int)$r['received_kop'] : null, 'received_at' => $r['received_at'] ? date('d.m.Y', strtotime((string)$r['received_at'])) : '', 'pay_doc' => (string)($r['pay_doc'] ?? ''),
                'withheld' => $r['withheld_kop'] !== null ? (int)$r['withheld_kop'] : null, 'status' => (string)($r['status'] ?? '')], $rows)]);
        }
        case 'fin_payments': {                                                                         // оплаты туркомпаний (Касса 26) и чеки (70) — 54-ФЗ: чек на каждую оплату картой/СБП
            $from = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['from'] ?? '')) ? $_GET['from'] : date('Y-m-01'); $to = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['to'] ?? '')) ? $_GET['to'] : date('Y-m-d');
            $rows = function_exists('vsReceiptList') ? (array)vsReceiptList('travel_', $from, $to) : null;   // АДАПТЕР 70: [{order_id, at, product_type, amount_kop, payer_inn, receipt_status, receipt_no, fd}]
            vslOk(['from' => $from, 'to' => $to, 'connected' => $rows !== null, 'items' => array_map(fn($r) => ['order' => (string)($r['order_id'] ?? ''), 'at' => vslMsk($r['at'] ?? null, 'd.m.Y H:i'),
                'what' => ['travel_pack' => 'Тариф размещения', 'travel_vip' => 'VIP', 'travel_bump' => 'Поднятие', 'travel_hot' => '«Горящие»', 'travel_lead' => 'Обращение (лид)'][$r['product_type'] ?? ''] ?? (string)($r['product_type'] ?? ''),
                'kop' => (int)($r['amount_kop'] ?? 0), 'inn' => isset($r['payer_inn']) ? substr((string)$r['payer_inn'], 0, 4) . '…' : '', 'receipt' => (string)($r['receipt_status'] ?? ''), 'receipt_no' => (string)($r['receipt_no'] ?? '')], $rows ?? []),
                'note' => 'Чек нужен на каждую оплату туркомпании картой или СБП через Кассу (54-ФЗ): «услуга», полный расчёт, без НДС, ИНН покупателя в чеке. Поступления от партнёров по акту безналом на р/с — без чека (подтвердить у бухгалтера).']);
        }
        case 'fin_kudir': {
            $from = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['from'] ?? '')) ? $_GET['from'] : date('Y-01-01'); $to = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['to'] ?? '')) ? $_GET['to'] : date('Y-m-d');
            vslOk(['rows' => vstrKudirRows($from, $to), 'note' => 'Оплаты размещения туркомпаниями попадают в КУДиР из Кассы (vs_orders) — раздел «Бухгалтерия». Здесь — только поступления от партнёров.']);
        }
        case 'fin_csv': {
            $from = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['from'] ?? '')) ? $_GET['from'] : date('Y-01-01'); $to = preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($_GET['to'] ?? '')) ? $_GET['to'] : date('Y-m-d');
            $cell = fn($v) => '"' . str_replace('"', '""', preg_match('/^[=+\-@\t\r]/', (string)$v) ? "'" . $v : (string)$v) . '"';   // защита от формул в Excel
            header('Content-Type: text/csv; charset=utf-8'); header('Content-Disposition: attachment; filename="travel_kudir_' . $from . '_' . $to . '.csv"');
            echo "\xEF\xBB\xBF" . implode(';', array_map($cell, ['Дата', 'Документ', 'Содержание операции', 'Доход, руб', 'Удержано сетью, руб (не уменьшает доход)', 'Код'])) . "\r\n";
            foreach (vstrKudirRows($from, $to) as $r) echo implode(';', array_map($cell, [date('d.m.Y', strtotime($r['date'])), $r['doc'], $r['what'], number_format($r['income_kop'] / 100, 2, ',', ''), number_format($r['withheld_kop'] / 100, 2, ',', ''), $r['code']])) . "\r\n";
            $log('fin_csv', '', ['from' => $from, 'to' => $to]); exit;
        }
    }
} catch (Throwable $e) {
    error_log('travel72 admin ' . $action . ': ' . $e->getMessage());
    vslErr(500, 'SERVER', 'Не получилось. Попробуйте ещё раз');
}
