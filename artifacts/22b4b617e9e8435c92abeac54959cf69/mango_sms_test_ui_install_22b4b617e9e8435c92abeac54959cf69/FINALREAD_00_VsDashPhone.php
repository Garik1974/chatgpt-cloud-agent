<?php
/**
 * ВикСейл — пакет 59, раздел «Люди → Связь и номер» (17.10.2026). Ядро раздела для API /api/v7/admin/phone и бота «Связь-сторож».
 * Читает таблицы 12.10 (vs_phone_calls, vs_phone_log), 42 (vs_contact_prefs, vs_phone_reveals), 58 (vs_tel_*, vs_phone_verifications, vs_sms_log,
 * vs_call_log, vs_phone_masking_sessions) и свои (sql/dash59_phone_install.sql). НИЧЕГО НЕ ДУБЛИРУЕТ: настройки — vsTelGet/vsTelSet пакета 58.
 * ДЕНЬГИ сюда не попадают: потолки и расход отдаются только штуками, минутами и процентами (правило 10в.6 протокола 59).
 * Номера — только HMAC и маска. Все запросы — подготовленные. Ошибки — в error_log без данных.
 */
declare(strict_types=1);
require_once __DIR__ . '/VsDashAccess.php';                                                       // VsDash.php + config59.php
if (is_file(($_SERVER['DOCUMENT_ROOT'] ?? __DIR__ . '/../..') . '/lib/telephony/VsTel.php')) require_once ($_SERVER['DOCUMENT_ROOT'] ?? __DIR__ . '/../..') . '/lib/telephony/VsTel.php';   // пакет 58

/* ======================= АДАПТЕР (этап 0 — сверить с базой) ======================= */
const VSDP_CAN = ['view' => ['owner', 'admin', 'support'], 'act' => ['owner', 'admin'], 'set' => ['owner'],
                  'mango_view' => ['owner', 'admin', 'support', 'accountant']];                   // «Подключение Манго» (17.10): Бухгалтер — через «Финансы → Связь: подключение Манго»
// Попытки подтверждения: 58 (SMS и звонок-код) + 12.10 (входящий звонок). Колонки vs_phone_calls сверить на этапе 0 (status, user_id, ip_hash, purpose).
const VSDP_ATT_SQL = "SELECT * FROM (
   SELECT CONCAT('v', v.id) rid, v.created_at at, v.phone_hash ph, v.user_id uid, v.type method, v.status st, v.attempts tries, v.ip_hash iph, v.purpose purpose FROM vs_phone_verifications v WHERE v.created_at >= :from
   UNION ALL
   SELECT CONCAT('c', c.id), c.created_at, c.phone_hash, c.user_id, 'incoming', c.status, 0, c.ip_hash, c.purpose FROM vs_phone_calls c WHERE c.created_at >= :from2
 ) a";                                                                                            // АДАПТЕР: vs_phone_calls — пакет 12.10
const VSDP_ST_MAP = ['verified' => 'ok', 'used' => 'ok', 'confirmed' => 'ok', 'failed' => 'fail', 'locked' => 'locked', 'expired' => 'expired', 'sent' => 'wait', 'delivered' => 'wait', 'pending' => 'wait'];
const VSDP_ST_BACK = ['ok' => ['verified', 'used', 'confirmed'], 'fail' => ['failed'], 'locked' => ['locked'], 'expired' => ['expired'], 'wait' => ['sent', 'delivered', 'pending']];
const VSDP_AD_TITLE = 'SELECT title FROM ads WHERE id = :id';                                     // АДАПТЕР: таблица объявлений (как VSTEL_T_ADS)
const VSDP_UNLINK   = 'UPDATE users SET phone = NULL, phone_verified_at = NULL WHERE id = :uid';   // АДАПТЕР: снять подтверждённый номер с профиля
const VSDP_REVERIFY = 'UPDATE users SET phone_verified_at = NULL WHERE id = :uid';                // АДАПТЕР: попросить подтвердить заново (окно 42 откроется само)
const VSDP_RULES = [                                                                              // бот «Связь-сторож»: порог по умолчанию, границы
    'rate_drop'    => ['Падение доли успешных', 'доля успешных за час ниже порога', 70, 30, 99, '%'],
    'attempts_up'  => ['Рост попыток', 'попыток за час больше среднего за 7 дней во столько раз', 3, 2, 20, 'раза'],
    'cap_near'     => ['Приближение к потолку', 'израсходовано от суточного или месячного потолка', 80, 50, 99, '%'],
    'provider_err' => ['Ошибки провайдера', 'отказов провайдера подряд', 5, 1, 50, 'шт.'],
    'suspicious'   => ['Всплеск подозрительных', 'подозрительных попыток за час', 10, 2, 200, 'шт.'],
];
/* ======================= конец АДАПТЕРА ======================= */

/** Запросы к журналу попыток: :from2 = :from (PDO без эмуляции не даёт повторять имя параметра). */
function vsdpRows(string $sql, array $p = []): array { if (isset($p['from'])) $p['from2'] = $p['from']; return vsdRows($sql, $p); }
function vsdpOne(string $sql, array $p = []) { if (isset($p['from'])) $p['from2'] = $p['from']; return vsdOne($sql, $p); }
function vsdpCan(array $A, string $what): bool { return in_array($A['role'], VSDP_CAN[$what] ?? [], true) || (function_exists('vsdSetupAdminOk') && vsdSetupAdminOk((string)($A['role'] ?? ''), $what)); }   // + наладка (17.10)
function vsdpNeed(array $A, string $what): void { if (!vsdpCan($A, $what)) vslErr(403, 'FORBIDDEN', $what === 'set' ? 'Меняет только Владелец' : 'Недостаточно прав'); }
function vsdpHash(string $p11): string { return function_exists('vsTelHmac') ? vsTelHmac($p11) : hash_hmac('sha256', $p11, (string)constant('V7_PEPPER')); }
function vsdpMask11(string $p11): string { return substr($p11, 0, 4) . '*****' . substr($p11, -2); }
/** «7916*****67» → «+7 916 ***-**-67» (для экрана). */
function vsdpPretty(?string $m): string { $m = (string)$m; return preg_match('/^7(\d{3})\*+(\d{2})$/', $m, $x) ? '+7 ' . $x[1] . ' ***-**-' . $x[2] : '+7 *** ***-**-**'; }
function vsdpMaskOf(string $ph): string { return vsdpPretty((string)vsdOne('SELECT phone_mask FROM vs_phone_masks WHERE phone_hash = :h', ['h' => $ph])); }
function vsdpNorm(string $raw): ?string { $d = preg_replace('/\D/', '', $raw); if (strlen($d) === 10) $d = '7' . $d; if (strlen($d) === 11 && $d[0] === '8') $d = '7' . substr($d, 1); return preg_match('/^7\d{10}$/', $d) ? $d : null; }

/* ---------- хуки для других пакетов (patch/EDITS_связь_и_номер.txt) ---------- */
/** Номер увиден в открытом виде (окно подтверждения) — запомнить маску для журнала. Без самого номера. */
function vsdpSeen(string $raw): void {
    $p = vsdpNorm($raw); if (!$p) return;
    try { vsdDb()->prepare('INSERT INTO vs_phone_masks (phone_hash, phone_mask, prefix5, first_at, last_at) VALUES (?, ?, ?, UTC_TIMESTAMP(), UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE last_at = UTC_TIMESTAMP()')
            ->execute([vsdpHash($p), vsdpMask11($p), substr($p, 0, 5)]); } catch (Throwable $e) { error_log('dash59 phone seen: ' . get_class($e)); }
}
/** Номер в блок-листе? (вызывают окно подтверждения 12.10/58 и vsProtectedCall) */
function vsdpBlocked(string $raw): bool {
    $p = vsdpNorm($raw); if (!$p) return false;
    return (int)vsdOne('SELECT COUNT(*) FROM vs_phone_blocks WHERE phone_hash = :h AND unblocked_at IS NULL AND (until_at IS NULL OR until_at > UTC_TIMESTAMP())', ['h' => vsdpHash($p)]) > 0;
}
/** PHONE_TAKEN: номер подтверждён вторым профилем → спор. $method: incoming | voice | sms. */
function vsdpConflictAdd(string $raw, int $ownerUid, int $claimantUid, string $method): void {
    $p = vsdpNorm($raw); if (!$p || $ownerUid === $claimantUid) return;
    try {
        vsdDb()->prepare("INSERT IGNORE INTO vs_phone_conflicts (phone_hash, phone_mask, owner_uid, claimant_uid, method, status, created_at) VALUES (?, ?, ?, ?, ?, 'new', UTC_TIMESTAMP())")
            ->execute([vsdpHash($p), vsdpMask11($p), $ownerUid, $claimantUid, in_array($method, ['incoming', 'voice', 'sms'], true) ? $method : 'incoming']);
        vsdpNotifyAdmins('phone_conflict', 'Спор за номер: один номер — два профиля', 'Номер ' . vsdpPretty(vsdpMask11($p)) . ' подтверждён вторым профилем. Разберите в «Связь и номер».', 'conflict:' . vsdpHash($p), 'warn');
    } catch (Throwable $e) { error_log('dash59 conflict add: ' . get_class($e)); }
}
/** Жалоба на звонок через сайт (POST /api/v7/contact/call/complain — участник звонка). */
function vsdpComplaintAdd(int $fromUid, int $callId, string $reason): array {
    $c = vsdRows('SELECT buyer_user_id b, seller_user_id s FROM vs_call_log WHERE id = :id', ['id' => $callId])[0] ?? null;
    if (!$c || !in_array($fromUid, [(int)$c['b'], (int)$c['s']], true)) return ['ok' => false, 'code' => 'NOT_FOUND'];
    $about = $fromUid === (int)$c['b'] ? (int)$c['s'] : (int)$c['b'];
    vsdDb()->prepare("INSERT IGNORE INTO vs_phone_call_complaints (call_id, from_uid, about_uid, reason, status, created_at) VALUES (?, ?, ?, ?, 'new', UTC_TIMESTAMP())")
        ->execute([$callId, $fromUid, $about, mb_substr(vsdpClean($reason), 0, 200)]);
    vsdpNotifyAdmins('phone_complaint', 'Жалоба на звонок через сайт', 'Новая жалоба ждёт разбора в «Связь и номер».', 'call_compl:' . $callId, 'warn');
    return ['ok' => true];
}
/** Колокольчик (53) для Владельца/Администратора/Поддержки + письмо Владельцу для срочного. */
function vsdpNotifyAdmins(string $kind, string $title, string $text, string $ref, string $sev = 'warn', bool $mail = false): void {
    try {
        if (!function_exists('vsAdminNotify') && is_file(($_SERVER['DOCUMENT_ROOT'] ?? '') . '/lib/admin/VsAdminNotify.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';
        if (function_exists('vsAdminNotify')) vsAdminNotify($kind, $title, '/admin2/?s=contact', ['owner', 'admin', 'support'], $text, $ref, $sev);
        if ($mail && ($to = vsdAnchorEmail('owner')) !== '') vsdMailSystem($to, 'ВикСейл: ' . $title, $title . "\n\n" . $text . "\n\nОткрыть: /admin2/?s=contact");
    } catch (Throwable $e) { error_log('dash59 phone notify: ' . get_class($e)); }
}
/** Убрать из свободного текста всё, похожее на номер телефона и ссылки (152-ФЗ, заметки и сообщения). */
function vsdpClean(string $t): string { $t = preg_replace('/\+?\d[\d\s().-]{8,}\d/u', '[номер скрыт]', $t); return trim(preg_replace('~https?://\S+~iu', '[ссылка удалена]', (string)$t)); }

/* ---------- сводка ---------- */
function vsdpPrefixes(): array { return array_values(array_filter(array_map('strval', (array)(function_exists('vsTelGet') ? vsTelGet('guard.virtual_prefixes', []) : [])), fn($x) => preg_match('/^\d{4,8}$/', $x))); }
function vsdpFlags(array $r, array $many, array $subnet, array $pref): array {
    $f = [];
    if (isset($many[$r['ph']])) $f[] = 'many';
    if ($r['iph'] && isset($subnet[$r['iph']])) $f[] = 'subnet';
    $x5 = (string)($r['pfx'] ?? ''); foreach ($pref as $p) { $n = min(5, strlen($p)); if ($x5 !== '' && strncmp($x5, $p, $n) === 0) { $f[] = 'virtual'; break; } }   // хранится только 7+код (5 цифр)
    if (!empty($r['blocked'])) $f[] = 'blocked';
    if (!empty($r['conflict'])) $f[] = 'conflict';
    return $f;
}
/** Признаки за период: номера с > limits.per_number_hour попыток за любой час; сети с > 5 разными номерами за сутки. */
function vsdpGuardSets(string $fromUtc): array {
    $lim = function_exists('vsTelGet') ? (int)vsTelGet('limits.per_number_hour', 3) : 3;
    $many = []; foreach (vsdpRows('SELECT a.ph FROM (' . VSDP_ATT_SQL . ') a GROUP BY a.ph, DATE_FORMAT(a.at, \'%Y%m%d%H\') HAVING COUNT(*) > :lim', ['from' => $fromUtc, 'lim' => $lim]) as $r) $many[$r['ph']] = 1;
    $sub = []; foreach (vsdpRows('SELECT a.iph FROM (' . VSDP_ATT_SQL . ') a WHERE a.iph IS NOT NULL GROUP BY a.iph, DATE(a.at) HAVING COUNT(DISTINCT a.ph) > 5', ['from' => $fromUtc]) as $r) $sub[$r['iph']] = 1;
    return [$many, $sub];
}
function vsdpSummary(): array {
    return vsdCache('phone_summary', 20, function (): array {
        $d = vsdDay(); $y = vsdDay(-1);
        $rows = vsdpRows('SELECT a.method, a.st, a.ph, a.iph, HOUR(CONVERT_TZ(a.at, \'+00:00\', \'+03:00\')) hh, m.phone_mask pmask, m.prefix5 pfx FROM (' . VSDP_ATT_SQL . ') a LEFT JOIN vs_phone_masks m ON m.phone_hash = a.ph WHERE a.at < :d1', ['from' => $d['d0'], 'd1' => $d['d1']]);
        $by = ['incoming' => ['ok' => 0, 'fail' => 0], 'voice' => ['ok' => 0, 'fail' => 0], 'sms' => ['ok' => 0, 'fail' => 0]]; $ok = 0; $tot = 0; $hours = array_fill(0, 24, [0, 0]);
        [$many, $sub] = vsdpGuardSets($d['d0']); $pref = vsdpPrefixes(); $sus = 0;
        foreach ($rows as $r) {
            $res = VSDP_ST_MAP[$r['st']] ?? 'wait'; if ($res === 'wait') continue;
            $m = isset($by[$r['method']]) ? $r['method'] : 'incoming'; $g = $res === 'ok'; $tot++; if ($g) $ok++;
            $by[$m][$g ? 'ok' : 'fail']++; $hours[(int)$r['hh'] % 24][$g ? 0 : 1]++;
            if (array_intersect(vsdpFlags($r, $many, $sub, $pref), ['many', 'subnet', 'virtual'])) $sus++;
        }
        $yr = vsdpRows('SELECT a.st FROM (' . VSDP_ATT_SQL . ') a WHERE a.at < :to', ['from' => $y['d0'], 'to' => $y['d1']]); $yo = 0; $yt = 0;
        foreach ($yr as $r) { $res = VSDP_ST_MAP[$r['st']] ?? 'wait'; if ($res === 'wait') continue; $yt++; if ($res === 'ok') $yo++; }
        $c = vsdRows("SELECT result, COUNT(*) n, COALESCE(SUM(talk_sec),0) s FROM vs_call_log WHERE scheme IN ('callback','virtual') AND started_at >= :d0 AND started_at < :d1 GROUP BY result");
        $cl = ['total' => 0, 'talked' => 0, 'missed' => 0, 'nobody' => 0, 'failed' => 0, 'minutes' => 0];
        foreach ($c as $r) { $cl['total'] += (int)$r['n']; $k = ['talked' => 'talked', 'routed' => 'talked', 'missed' => 'missed', 'no_session' => 'nobody', 'failed' => 'failed'][$r['result']] ?? 'failed'; $cl[$k] += (int)$r['n']; $cl['minutes'] += (int)ceil((int)$r['s'] / 60); }
        $cl['complaints'] = (int)vsdOne("SELECT COUNT(*) FROM vs_phone_call_complaints WHERE status = 'new'");
        $perr = (int)vsdOne('SELECT COUNT(*) FROM vs_tel_api_log WHERE created_at >= :d0 AND (http = 0 OR http >= 400 OR (result IS NOT NULL AND result <> 1000))');
        $conf = (int)vsdOne("SELECT COUNT(*) FROM vs_phone_conflicts WHERE status = 'new'");
        $blk = (int)vsdOne('SELECT COUNT(*) FROM vs_phone_blocks WHERE unblocked_at IS NULL AND (until_at IS NULL OR until_at > UTC_TIMESTAMP())');
        $L = function_exists('vsTelLamps') ? vsTelLamps() : ['mango' => ['tone' => 'wait', 'x' => 'Пакет 58 не установлен'], 'methods' => []];
        $tone = ['ok' => 'on', 'wait' => 'wait', 'off' => 'wait', 'bad' => 'bad', 'broken' => 'bad'][$L['mango']['tone']] ?? 'wait';
        $att = [];
        if ($conf) $att[] = ['t' => 'Споры за номер: ' . $conf, 'tab' => 'conflicts'];
        if ($cl['complaints']) $att[] = ['t' => 'Жалобы на звонки: ' . $cl['complaints'], 'tab' => 'calls', 'f' => ['complaint' => '1']];
        if ($sus) $att[] = ['t' => 'Подозрительные попытки: ' . $sus, 'tab' => 'verify', 'f' => ['sus' => '1']];
        if ($tone === 'bad') $att[] = ['t' => 'Линия: ' . $L['mango']['x'], 'tab' => 'lines'];
        $alerts = (int)vsdOne('SELECT COUNT(*) FROM vs_phone_watch_log WHERE created_at >= :d0');
        $vnS = function_exists('vsTelVerifyNumber') ? vsTelVerifyNumber() : '';
        return ['line' => ['state' => $tone, 'text' => $L['mango']['x'], 'sub' => $vnS !== '' ? 'номер подтверждения ' . vsdpPretty11($vnS) : 'номер подтверждения не задан — работает запасной способ'], 'methods' => vsdpMethods($L),
            'confirm' => ['total' => $tot, 'ok' => $ok, 'by' => $by, 'rate_y' => $yt ? (int)round($yo / $yt * 100) : null], 'calls' => $cl, 'provider_errors' => $perr,
            'suspicious' => $sus, 'conflicts' => $conf, 'blocked' => $blk, 'limits' => vsdpLimits(), 'hours' => $hours, 'watch' => ['state' => 'on', 'alerts' => $alerts], 'attention' => $att];
    });
}
function vsdpMethods(array $L): array {
    $order = function_exists('vsTelGet') ? [vsTelGet('code.method'), vsTelGet('code.fallback'), vsTelGet('code.last')] : ['sms'];   // 18.10: SMS основной, звонки выключены
    $lm = []; foreach ((array)($L['methods'] ?? []) as $m) $lm[$m['key']] = $m;
    $T = ['call' => ['incoming', 'Входящий звонок', 'бесплатно'], 'voice' => ['voice', 'Звонок-код', 'платно, недорого'], 'sms' => ['sms', 'SMS', 'платно, дороже всего']]; $o = [];
    foreach (array_values(array_unique(array_filter($order))) as $i => $k) { if (!isset($T[$k])) continue; $x = $lm[$k] ?? ['tone' => 'off', 'x' => 'Выключено'];
        $o[] = ['k' => $T[$k][0], 't' => $T[$k][1], 'state' => ['ok' => 'on', 'wait' => 'wait', 'off' => 'off', 'bad' => 'wait', 'broken' => 'broken'][$x['tone']] ?? 'off', 'st' => mb_strtolower((string)$x['x']), 'note' => ($i ? 'запасной' : 'основной') . ' · ' . $T[$k][2]]; }
    return $o;
}
/** Лимиты расходов — только штуки/минуты/проценты. Рубли потолков и тарифа в ответ не попадают. */
function vsdpLimits(): array {
    if (!function_exists('vsTelBudget')) return [];
    $t = vsTelTariff(); $today = vsTelMskDate(); [$a, $b] = vsTelUtcRange($today, (new DateTimeImmutable($today))->modify('+1 day')->format('Y-m-d')); $u = vsTelUsage($a, $b); $B = vsTelBudget();
    $smsCap = $t['sms_kop'] > 0 ? intdiv((int)vsTelGet('budget.sms_rub_day') * 100, (int)$t['sms_kop']) : 0;
    $minCap = $t['min_kop'] > 0 ? intdiv((int)vsTelGet('budget.calls_rub_day') * 100, (int)$t['min_kop']) : 0;
    return [['k' => 'sms_day', 't' => 'SMS за сутки', 'used' => $u['sms_n'], 'cap' => $smsCap, 'unit' => 'шт.'],
            ['k' => 'voice_day', 't' => 'Звонки-коды и звонки через сайт за сутки (минуты сверх пакета)', 'used' => $u['out_min'], 'cap' => $minCap + max(0, (int)$B['pkg_left']), 'unit' => 'мин'],
            ['k' => 'month', 't' => 'Связь за месяц от потолка', 'pct' => min(100, (int)$B['month_pct'])]];
}

/* ---------- журнал попыток ---------- */
function vsdpFrom(string $period): string { return vsdDay(-(in_array($period, ['7', '30'], true) ? (int)$period - 1 : 0))['d0']; }
function vsdpAttempts(array $f, bool $all = false): array {
    $from = vsdpFrom($f['period']); $w = []; $p = ['from' => $from];
    if (in_array($f['method'], ['incoming', 'voice', 'sms'], true)) { $w[] = 'a.method = :m'; $p['m'] = $f['method']; }
    if (isset(VSDP_ST_BACK[$f['result']])) { $in = []; foreach (VSDP_ST_BACK[$f['result']] as $i => $s) { $in[] = ':s' . $i; $p['s' . $i] = $s; } $w[] = 'a.st IN (' . implode(',', $in) . ')'; }
    if (preg_match('/^\d{6,12}$/', $f['q'])) { $w[] = 'a.uid = :uid'; $p['uid'] = (int)$f['q']; }
    elseif (preg_match('/^\d{2}$/', $f['q'])) { $w[] = 'm.phone_mask LIKE :tail'; $p['tail'] = '%' . $f['q']; }
    $sql = 'SELECT a.*, m.phone_mask pmask, m.prefix5 pfx, (SELECT b.id FROM vs_phone_blocks b WHERE b.phone_hash = a.ph AND b.unblocked_at IS NULL AND (b.until_at IS NULL OR b.until_at > UTC_TIMESTAMP()) LIMIT 1) blocked,
            (SELECT 1 FROM vs_phone_conflicts k WHERE k.phone_hash = a.ph AND k.claimant_uid = a.uid LIMIT 1) conflict
            FROM (' . VSDP_ATT_SQL . ') a LEFT JOIN vs_phone_masks m ON m.phone_hash = a.ph' . ($w ? ' WHERE ' . implode(' AND ', $w) : '') . ' ORDER BY a.at DESC LIMIT ' . ($all ? 20000 : 2000);
    [$many, $sub] = vsdpGuardSets($from); $pref = vsdpPrefixes(); $out = [];
    foreach (vsdpRows($sql, $p) as $r) {
        $fl = vsdpFlags($r, $many, $sub, $pref);
        if ($f['sus'] === '1' && !array_intersect($fl, ['many', 'subnet', 'virtual'])) continue;
        $res = VSDP_ST_MAP[$r['st']] ?? 'wait';
        $out[] = ['id' => $r['rid'], 'at' => vsdMsk($r['at']), 'phone' => vsdpPretty($r['pmask']), 'uid' => (int)$r['uid'], 'user' => $r['uid'] ? vsdNameMask((int)$r['uid']) : 'Гость',
            'method' => $r['method'], 'result' => $res, 'reason' => vsdpReason($res, (int)$r['tries'], in_array('conflict', $fl, true)), 'flags' => $fl];
    }
    if ($all) return $out;
    $per = 20; $page = max(1, (int)$f['page']);
    return ['items' => array_slice($out, ($page - 1) * $per, $per), 'total' => count($out), 'pages' => max(1, (int)ceil(count($out) / $per))];
}
function vsdpReason(string $res, int $tries, bool $conflict): string {
    if ($conflict) return 'номер уже подтверждён в другом профиле';
    return ['ok' => '', 'fail' => $tries >= 5 ? '5 неверных кодов' : ($tries > 0 ? 'неверный код' : 'не завершил подтверждение'), 'locked' => '5 неверных кодов — блок на 15 минут', 'expired' => 'истёк срок кода (5 минут)', 'wait' => 'ждёт ввода кода'][$res] ?? '';
}
function vsdpSuspicious(): array {
    $d = vsdDay(); $rows = vsdpAttempts(['period' => '1', 'method' => '', 'result' => '', 'q' => '', 'sus' => '1', 'page' => 1], true); $n = ['many' => 0, 'subnet' => 0, 'virtual' => 0];
    foreach ($rows as $r) foreach ($r['flags'] as $f) if (isset($n[$f])) $n[$f]++;
    $g = [['many', 'Много попыток на один номер', 'больше ' . (function_exists('vsTelGet') ? (int)vsTelGet('limits.per_number_hour', 3) : 3) . ' за час'], ['subnet', 'Много номеров из одной сети', 'больше 5 разных номеров за сутки'], ['virtual', 'Виртуальные номера', 'по списку диапазонов из «Настроек»']];
    return ['groups' => array_values(array_filter(array_map(fn($x) => ['t' => $x[1], 'sub' => $x[2], 'n' => $n[$x[0]]], $g), fn($x) => $x['n'] > 0))];
}

/* ---------- блок-лист ---------- */
function vsdpBlocks(): array {
    $R = ['spam' => 'Рассылка и спам', 'fraud' => 'Мошенничество', 'virtual' => 'Виртуальный номер', 'collector' => 'Сборщик номеров', 'abuse' => 'Жалобы на звонки', 'conflict' => 'Спор за номер', 'other' => 'Другое'];
    return ['items' => array_map(fn($r) => ['id' => (int)$r['id'], 'phone' => vsdpPretty($r['phone_mask']), 'reason' => $R[$r['reason']] ?? 'Другое', 'until' => $r['until_at'] ? vsdMsk($r['until_at'], 'd.m.Y') : '', 'by' => vsdpAdminName((int)$r['admin_id']), 'at' => vsdMsk($r['created_at'])],
        vsdRows('SELECT * FROM vs_phone_blocks WHERE unblocked_at IS NULL AND (until_at IS NULL OR until_at > UTC_TIMESTAMP()) ORDER BY id DESC LIMIT 200'))];
}
function vsdpAdminName(int $id): string { $n = (string)(vsdOne('SELECT name FROM ' . VSDASH_ADMIN_TBL . ' WHERE id = :id', ['id' => $id]) ?? ''); return function_exists('vsdShortName') ? vsdShortName($n) : mb_substr($n, 0, 40); }
function vsdpRefHash(string $kind, string $ref): ?array {
    if ($kind === 'attempt' && preg_match('/^[vc]\d{1,18}$/', $ref)) { $r = vsdpRows('SELECT a.ph, a.uid FROM (' . VSDP_ATT_SQL . ') a WHERE a.rid = :rid', ['from' => '2000-01-01 00:00:00', 'rid' => $ref])[0] ?? null; return $r ? ['ph' => $r['ph'], 'uid' => (int)$r['uid']] : null; }
    if ($kind === 'conflict' && ctype_digit($ref)) { $r = vsdRows('SELECT phone_hash ph, claimant_uid uid FROM vs_phone_conflicts WHERE id = :id', ['id' => (int)$ref])[0] ?? null; return $r ? ['ph' => $r['ph'], 'uid' => (int)$r['uid']] : null; }
    if ($kind === 'call' && preg_match('/^k\d{1,18}$/', $ref)) { $r = vsdRows('SELECT s.buyer_phone_hash ph, c.buyer_user_id uid FROM vs_call_log c JOIN vs_phone_masking_sessions s ON s.id = c.session_id WHERE c.id = :id', ['id' => (int)substr($ref, 1)])[0] ?? null; return $r ? ['ph' => $r['ph'], 'uid' => (int)$r['uid']] : null; }
    return null;
}
function vsdpBlock(array $A, array $in): array {
    $reason = in_array($in['reason'] ?? '', ['spam', 'fraud', 'virtual', 'collector', 'abuse', 'conflict', 'other'], true) ? $in['reason'] : vslErr(422, 'BAD_REASON', 'Выберите причину');
    $days = (int)($in['days'] ?? 7); if (!in_array($days, [0, 1, 7, 30], true)) vslErr(422, 'BAD_TERM', 'Выберите срок');
    if (!empty($in['phone'])) { $p = vsdpNorm((string)$in['phone']) ?? vslErr(422, 'BAD_PHONE', 'Проверьте номер: 11 цифр, начинается с +7'); $ph = vsdpHash($p); $mask = vsdpMask11($p); vsdpSeen($p); }
    else { $r = vsdpRefHash((string)($in['ref_kind'] ?? ''), (string)($in['ref_id'] ?? '')) ?? vslErr(404, 'NOT_FOUND', 'Запись не найдена'); $ph = $r['ph']; $mask = (string)(vsdOne('SELECT phone_mask FROM vs_phone_masks WHERE phone_hash = :h', ['h' => $ph]) ?? '7*********'); }
    if ((int)vsdOne('SELECT COUNT(*) FROM vs_phone_blocks WHERE phone_hash = :h AND unblocked_at IS NULL AND (until_at IS NULL OR until_at > UTC_TIMESTAMP())', ['h' => $ph]) > 0) vslErr(409, 'ALREADY', 'Номер уже в блок-листе');
    vsdDb()->prepare('INSERT INTO vs_phone_blocks (phone_hash, phone_mask, reason, note, until_at, admin_id, created_at) VALUES (?, ?, ?, ?, ' . ($days ? 'UTC_TIMESTAMP() + INTERVAL ' . $days . ' DAY' : 'NULL') . ', ?, UTC_TIMESTAMP())')
        ->execute([$ph, $mask, $reason, mb_substr(vsdpClean((string)($in['note'] ?? '')), 0, 200), $A['id']]);
    vsdLog($A, 'phone_block', vsdpPretty($mask), ['reason' => $reason, 'days' => $days]); vsdOA($A, 'contact', 'change', 'Номер в блок-лист: ' . vsdpPretty($mask));
    return ['ok' => true, 'phone' => vsdpPretty($mask)];
}
function vsdpUnblock(array $A, int $id): void {
    $st = vsdDb()->prepare('UPDATE vs_phone_blocks SET unblocked_at = UTC_TIMESTAMP(), unblocked_by = ? WHERE id = ? AND unblocked_at IS NULL'); $st->execute([$A['id'], $id]);
    if ($st->rowCount() !== 1) vslErr(404, 'NOT_FOUND', 'Блок не найден или уже снят');
    vsdLog($A, 'phone_unblock', '#' . $id); vsdOA($A, 'contact', 'change', 'Снят блок номера #' . $id);
}

/* ---------- споры ---------- */
function vsdpConflicts(string $status): array {
    $D = ['keep' => 'номер остался у владельца', 'move' => 'номер передан новому профилю', 'block' => 'номер заблокирован'];
    $w = in_array($status, ['new', 'done'], true) ? 'WHERE status = :st' : '';
    return ['items' => array_map(fn($r) => ['id' => (int)$r['id'], 'at' => vsdMsk($r['created_at']), 'phone' => vsdpPretty($r['phone_mask']), 'owner' => vsdNameMask((int)$r['owner_uid']), 'owner_id' => (int)$r['owner_uid'],
        'claimant' => vsdNameMask((int)$r['claimant_uid']), 'claimant_id' => (int)$r['claimant_uid'], 'status' => $r['status'], 'decision_t' => $D[$r['decision']] ?? ''],
        vsdRows("SELECT * FROM vs_phone_conflicts $w ORDER BY id DESC LIMIT 300", ['st' => $status]))];
}
function vsdpConflictResolve(array $A, int $id, string $dec, string $reason): void {
    if (!in_array($dec, ['keep', 'move', 'block'], true)) vslErr(422, 'BAD_DECISION', 'Выберите решение');
    $reason = mb_substr(vsdpClean($reason), 0, 300); if (mb_strlen($reason) < 5) vslErr(422, 'REASON', 'Напишите, почему так решили');
    $pdo = vsdDb(); $pdo->beginTransaction();
    try {
        $st = $pdo->prepare("SELECT * FROM vs_phone_conflicts WHERE id = ? AND status = 'new' FOR UPDATE"); $st->execute([$id]); $k = $st->fetch(PDO::FETCH_ASSOC);
        if (!$k) { $pdo->rollBack(); vslErr(409, 'DONE', 'Спор уже разобран'); }
        if ($dec === 'move' || $dec === 'block') $pdo->prepare(VSDP_UNLINK)->execute(['uid' => (int)$k['owner_uid']]);
        if ($dec === 'block') $pdo->prepare("INSERT INTO vs_phone_blocks (phone_hash, phone_mask, reason, note, until_at, admin_id, created_at) VALUES (?, ?, 'conflict', ?, NULL, ?, UTC_TIMESTAMP())")->execute([$k['phone_hash'], $k['phone_mask'], 'спор #' . $id, $A['id']]);
        $pdo->prepare("UPDATE vs_phone_conflicts SET status = 'done', decision = ?, reason = ?, admin_id = ?, resolved_at = UTC_TIMESTAMP() WHERE id = ?")->execute([$dec, $reason, $A['id'], $id]);
        $pdo->commit();
    } catch (Throwable $e) { if ($pdo->inTransaction()) $pdo->rollBack(); error_log('dash59 conflict: ' . get_class($e)); vslErr(500, 'FAILED', 'Не получилось. Попробуйте ещё раз'); }
    $T = ['keep' => ['Номер остался в вашем профиле.', 'Номер уже подтверждён в другом профиле и остаётся там. Если номер ваш — напишите в поддержку.'],
          'move' => ['Номер отвязан от вашего профиля: его подтвердил новый владелец номера. Подтвердите свой актуальный номер в профиле.', 'Номер освобождён. Подтвердите его ещё раз в профиле — теперь получится.'],
          'block' => ['Номер заблокирован по решению поддержки. Подтвердите другой номер в профиле.', 'Номер заблокирован по решению поддержки. Подтвердите другой номер в профиле.']][$dec];
    vsdpUserMsg((int)$k['owner_uid'], 'Решение по номеру телефона', $T[0]); vsdpUserMsg((int)$k['claimant_uid'], 'Решение по номеру телефона', $T[1]);
    vsdLog($A, 'phone_conflict', '#' . $id, ['decision' => $dec]); vsdOA($A, 'contact', 'change', 'Спор за номер #' . $id . ': ' . $dec);
}

/* ---------- звонки через сайт ---------- */
function vsdpCalls(array $f, bool $all = false): array {
    $from = vsdpFrom($f['period']); $p = ['from' => $from]; $w = ["c.scheme IN ('callback','virtual')", 'c.started_at >= :from'];
    $RM = ['talked' => ['talked', 'routed'], 'missed' => ['missed'], 'nobody' => ['no_session'], 'failed' => ['failed']];
    if (isset($RM[$f['result']])) { $in = []; foreach ($RM[$f['result']] as $i => $s) { $in[] = ':r' . $i; $p['r' . $i] = $s; } $w[] = 'c.result IN (' . implode(',', $in) . ')'; }
    if ($f['complaint'] === '1') { $w = ["c.scheme IN ('callback','virtual')"]; unset($p['from']); $w[] = 'EXISTS (SELECT 1 FROM vs_phone_call_complaints q WHERE q.call_id = c.id)'; }
    if (preg_match('/^\d{1,12}$/', $f['q'])) { $w[] = '(c.buyer_user_id = :q OR c.seller_user_id = :q2 OR c.advert_id = :q3)'; $p['q'] = $p['q2'] = $p['q3'] = (int)$f['q']; }
    $rows = $f['result'] === 'limit' ? [] : vsdRows('SELECT c.*, (SELECT q.id FROM vs_phone_call_complaints q WHERE q.call_id = c.id ORDER BY q.id DESC LIMIT 1) compl FROM vs_call_log c WHERE ' . implode(' AND ', $w) . ' ORDER BY c.started_at DESC LIMIT ' . ($all ? 20000 : 2000), $p);
    $R = ['talked' => 'talked', 'routed' => 'talked', 'missed' => 'missed', 'no_session' => 'nobody', 'failed' => 'failed']; $out = [];
    foreach ($rows as $r) $out[] = ['id' => 'k' . $r['id'], 'at' => vsdMsk($r['started_at']), 'buyer' => vsdNameMask((int)$r['buyer_user_id']), 'buyer_id' => (int)$r['buyer_user_id'], 'seller' => vsdNameMask((int)$r['seller_user_id']), 'seller_id' => (int)$r['seller_user_id'],
        'ad_id' => (int)$r['advert_id'], 'ad_t' => mb_substr((string)(vsdOne(VSDP_AD_TITLE, ['id' => (int)$r['advert_id']]) ?? ''), 0, 60), 'sec' => (int)$r['talk_sec'], 'result' => $R[$r['result']] ?? 'failed', 'complaint' => (bool)$r['compl'], 'recorded' => (bool)$r['recorded']];
    if ($f['result'] === 'limit' || $f['result'] === '') foreach (vsdRows("SELECT * FROM vs_phone_reveals WHERE kind = 'limited' AND created_at >= :from ORDER BY id DESC LIMIT 500", ['from' => $from]) as $r)
        $out[] = ['id' => 'r' . $r['id'], 'at' => vsdMsk($r['created_at']), 'buyer' => vsdNameMask((int)$r['viewer_id']), 'buyer_id' => (int)$r['viewer_id'], 'seller' => vsdNameMask((int)$r['seller_id']), 'seller_id' => (int)$r['seller_id'], 'ad_id' => (int)$r['listing_id'], 'ad_t' => '', 'sec' => 0, 'result' => 'limit', 'complaint' => false, 'recorded' => false];
    if ($all) return $out;
    $per = 20; $page = max(1, (int)$f['page']);
    return ['items' => array_slice($out, ($page - 1) * $per, $per), 'total' => count($out), 'pages' => max(1, (int)ceil(count($out) / $per))];
}
function vsdpCallSide(): array {
    $b = function_exists('vsTelGet') ? (int)vsTelGet('masking.calls_buyer_day', 3) : 3; $s = function_exists('vsTelGet') ? (int)vsTelGet('masking.calls_seller_day', 20) : 20;
    $lim = [];
    foreach (vsdRows("SELECT buyer_user_id u, COUNT(*) n FROM vs_phone_masking_sessions WHERE created_at >= :d0 GROUP BY buyer_user_id HAVING n >= :b ORDER BY n DESC LIMIT 20", ['b' => $b]) as $r)
        $lim[] = ['uid' => (int)$r['u'], 'user' => vsdNameMask((int)$r['u']), 'kind' => 'buyer', 'used' => (int)$r['n'], 'cap' => $b, 'days' => (int)vsdOne("SELECT COUNT(DISTINCT DATE(created_at)) FROM vs_phone_masking_sessions WHERE buyer_user_id = :u AND created_at >= UTC_TIMESTAMP() - INTERVAL 7 DAY", ['u' => (int)$r['u']])];
    foreach (vsdRows("SELECT seller_user_id u, COUNT(*) n FROM vs_phone_masking_sessions WHERE created_at >= :d0 GROUP BY seller_user_id HAVING n >= :s ORDER BY n DESC LIMIT 20", ['s' => $s]) as $r)
        $lim[] = ['uid' => (int)$r['u'], 'user' => vsdNameMask((int)$r['u']), 'kind' => 'seller', 'used' => (int)$r['n'], 'cap' => $s, 'days' => 1];
    return ['complaints' => array_map(fn($r) => ['id' => (int)$r['id'], 'call_id' => 'k' . $r['call_id'], 'at' => vsdMsk($r['created_at']), 'from' => vsdNameMask((int)$r['from_uid']), 'about' => vsdNameMask((int)$r['about_uid']), 'reason' => (string)$r['reason'], 'status' => $r['status']],
            vsdRows('SELECT * FROM vs_phone_call_complaints ORDER BY status = \'new\' DESC, id DESC LIMIT 30')),
        'recording' => function_exists('vsTelGet') && (bool)vsTelGet('recording.enabled', false), 'limits' => ['buyer' => $b, 'seller' => $s], 'limited' => $lim];
}

/* ---------- номера ВикСейл ---------- */
function vsdpLines(): array {
    $vn = function_exists('vsTelVerifyNumber') ? vsTelVerifyNumber() : '';                       // ОТДЕЛЬНЫЙ номер подтверждения (17.10)
    $sup = function_exists('vsTelSupportNumber') ? vsTelSupportNumber() : '';                       // 653-95-47 — только техподдержка (робот)
    $pretty = fn($n) => strlen($n) === 11 ? '+7 ' . substr($n, 1, 3) . ' ' . substr($n, 4, 3) . '-' . substr($n, 7, 2) . '-' . substr($n, 9, 2) : $n;   // номера ВикСейл — свои, показываются полностью
    $L = function_exists('vsTelLamps') ? vsTelLamps() : ['mango' => ['tone' => 'wait', 'x' => 'Пакет 58 не установлен']];
    $tone = ['ok' => 'on', 'wait' => 'wait', 'off' => 'off', 'bad' => 'bad', 'broken' => 'broken'][$L['mango']['tone']] ?? 'wait';
    $c = vsdRows("SELECT COUNT(*) n, COALESCE(SUM(talk_sec),0) s FROM vs_call_log WHERE started_at >= :d0")[0] ?? ['n' => 0, 's' => 0];
    $pool = function_exists('vsTelPool') ? array_values(array_filter(vsTelPool(), fn($n) => $n !== $vn)) : [];
    $busy = []; foreach (vsdRows("SELECT virtual_number v, MIN(advert_id) ad FROM vs_phone_masking_sessions WHERE status IN ('active','connected') GROUP BY virtual_number") as $r) $busy[$r['v']] = (int)$r['ad'];
    $sess = array_map(fn($r) => ['id' => (int)$r['id'], 'ad_id' => (int)$r['advert_id'], 'buyer' => vsdNameMask((int)$r['buyer_user_id']), 'buyer_id' => (int)$r['buyer_user_id'], 'seller' => vsdNameMask((int)$r['seller_user_id']), 'seller_id' => (int)$r['seller_user_id'],
        'number' => $pretty((string)$r['virtual_number']), 'left_min' => max(0, (int)ceil((strtotime($r['expires_at'] . ' UTC') - time()) / 60)), 'status' => $r['status']],
        vsdRows("SELECT * FROM vs_phone_masking_sessions WHERE status IN ('active','connected') ORDER BY id DESC LIMIT 100"));
    return ['scheme' => function_exists('vsTelGet') ? (string)vsTelGet('masking.mode', 'callback') : 'callback',
        'lines' => array_values(array_filter([
            $sup ? ['number' => $pretty($sup), 'roles' => ['техподдержка для всех (отвечает робот)', 'контакты, Политика, подвал, «Помощь»'], 'state' => 'on', 'state_t' => 'линия поддержки', 'calls_today' => null, 'minutes_today' => null] : null,
            $vn ? ['number' => $pretty($vn), 'roles' => ['подтверждение номеров (входящий звонок, звонок-код)'], 'state' => $tone, 'state_t' => mb_strtolower((string)$L['mango']['x']), 'calls_today' => (int)$c['n'], 'minutes_today' => (int)ceil((int)$c['s'] / 60)]
                : ['number' => 'не задан', 'roles' => ['номер подтверждения — впишите в «Настройки → Подключение Манго»'], 'state' => 'off', 'state_t' => 'входящий звонок и звонок-код выключены', 'calls_today' => null, 'minutes_today' => null]])),
        'pool' => ['total' => count($pool), 'free' => count(array_filter($pool, fn($n) => !isset($busy[$n]))), 'busy' => count(array_filter($pool, fn($n) => isset($busy[$n]))),
                   'items' => array_map(fn($n) => ['number' => $pretty($n), 'busy' => isset($busy[$n]), 'ad_id' => $busy[$n] ?? 0], $pool)], 'sessions' => $sess];
}

/* ---------- бот «Связь-сторож» ---------- */
function vsdpRules(): array {
    $db = []; foreach (vsdRows('SELECT * FROM vs_phone_watch_rules') as $r) $db[$r['k']] = $r; $o = [];
    foreach (VSDP_RULES as $k => $x) { $on = isset($db[$k]) ? (bool)$db[$k]['is_on'] : true; $v = isset($db[$k]) ? (int)$db[$k]['v'] : $x[2];
        $hit = (int)vsdOne('SELECT COUNT(*) FROM vs_phone_watch_log WHERE rule = :r AND created_at >= UTC_TIMESTAMP() - INTERVAL 1 DAY', ['r' => $k]) > 0;
        $o[] = ['k' => $k, 't' => $x[0], 'sub' => $x[1], 'v' => $v, 'min' => $x[3], 'max' => $x[4], 'unit' => $x[5], 'on' => $on, 'state' => !$on ? 'off' : ($hit ? 'wait' : 'on'), 'state_t' => !$on ? 'выключено' : ($hit ? 'было срабатывание' : 'спокойно')]; }
    return $o;
}
function vsdpWatch(): array {
    $bot = function_exists('vsdBotRow') ? vsdBotRow('phone_watch') : null;                       // реестр 56: состояние бота
    $state = $bot ? (($bot['status'] ?? '') === 'error' ? 'broken' : (empty($bot['enabled']) ? 'off' : 'on')) : 'wait';
    return ['state' => $state, 'state_t' => ['on' => 'Работает', 'off' => 'Выключен', 'broken' => 'Сломан — мигает', 'wait' => 'Ждёт запуска'][$state], 'last_at' => vsdMsk($bot['last_run_at'] ?? null),
        'alerts' => (int)vsdOne('SELECT COUNT(*) FROM vs_phone_watch_log WHERE created_at >= UTC_TIMESTAMP() - INTERVAL 1 DAY'), 'notify' => ['bell' => true, 'mail' => true], 'rules' => vsdpRules(),
        'log' => array_map(fn($r) => ['at' => vsdMsk($r['created_at']), 'rule_t' => VSDP_RULES[$r['rule']][0] ?? $r['rule'], 'text' => (string)$r['text'], 'sev' => $r['sev'], 'sent' => (string)$r['sent']], vsdRows('SELECT * FROM vs_phone_watch_log ORDER BY id DESC LIMIT 50'))];
}
function vsdpWatchSave(array $A, string $k, bool $on, int $v): void {
    if (!isset(VSDP_RULES[$k])) vslErr(422, 'BAD_RULE'); $x = VSDP_RULES[$k]; $v = max($x[3], min($x[4], $v));
    vsdDb()->prepare('INSERT INTO vs_phone_watch_rules (k, is_on, v, updated_by, updated_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE is_on = VALUES(is_on), v = VALUES(v), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')->execute([$k, $on ? 1 : 0, $v, $A['id']]);
    vsdLog($A, 'phone_watch', $k, ['on' => $on, 'v' => $v]); vsdOA($A, 'contact', 'change', 'Связь-сторож: ' . $x[0] . ' → ' . ($on ? 'вкл' : 'выкл') . ', порог ' . $v);
}
/** Проверка правил (cron каждые 5 минут и кнопка «Проверить сейчас»). Тревога по правилу — не чаще раза в час. */
function vsdpWatchRun(): array {
    $R = []; foreach (vsdpRules() as $r) $R[$r['k']] = $r;
    $h1 = gmdate('Y-m-d H:i:s', time() - 3600); $found = [];
    $rows = vsdpRows('SELECT a.st FROM (' . VSDP_ATT_SQL . ') a', ['from' => $h1]); $tot = 0; $ok = 0;
    foreach ($rows as $r) { $s = VSDP_ST_MAP[$r['st']] ?? 'wait'; if ($s === 'wait') continue; $tot++; if ($s === 'ok') $ok++; }
    if ($R['rate_drop']['on'] && $tot >= 10 && $ok * 100 / $tot < $R['rate_drop']['v']) $found[] = ['rate_drop', 'bad', 'Доля успешных за час ' . (int)round($ok * 100 / $tot) . ' % (порог ' . $R['rate_drop']['v'] . ' %), попыток ' . $tot];
    $avg = (int)vsdpOne('SELECT COUNT(*) FROM (' . VSDP_ATT_SQL . ') a', ['from' => gmdate('Y-m-d H:i:s', time() - 7 * 86400)]) / (7 * 24);
    if ($R['attempts_up']['on'] && count($rows) >= 20 && $avg > 0 && count($rows) > $avg * $R['attempts_up']['v']) $found[] = ['attempts_up', 'warn', 'Попыток за час ' . count($rows) . ' — в ' . round(count($rows) / $avg, 1) . ' раза больше среднего'];
    if ($R['cap_near']['on'] && function_exists('vsTelBudget')) { $B = vsTelBudget(); $p = max($B['sms_pct'], $B['calls_pct'], $B['month_pct']); if ($p >= $R['cap_near']['v']) $found[] = ['cap_near', $p >= 100 ? 'bad' : 'warn', 'Израсходовано ' . $p . ' % потолка расходов на связь' . ($p >= 100 ? ' — платные способы выключены до следующих суток' : '')]; }
    if ($R['provider_err']['on']) { $last = vsdRows('SELECT http, result FROM vs_tel_api_log ORDER BY id DESC LIMIT ' . (int)$R['provider_err']['v']); $bad = count(array_filter($last, fn($x) => (int)$x['http'] === 0 || (int)$x['http'] >= 400 || ($x['result'] !== null && (int)$x['result'] !== 1000)));
        if ($last && $bad === count($last) && $bad >= $R['provider_err']['v']) $found[] = ['provider_err', 'bad', $bad . ' отказов провайдера подряд — сайт перешёл на входящий звонок и чат']; }
    if ($R['suspicious']['on']) { [$m, $n] = vsdpGuardSets($h1); $hs = count($m) + count($n); if ($hs >= $R['suspicious']['v']) $found[] = ['suspicious', 'warn', 'Подозрительных номеров и сетей за час: ' . $hs]; }
    $sent = 0;
    foreach ($found as $f) {
        if ((int)vsdOne('SELECT COUNT(*) FROM vs_phone_watch_log WHERE rule = :r AND created_at >= UTC_TIMESTAMP() - INTERVAL 1 HOUR', ['r' => $f[0]]) > 0) continue;   // не чаще раза в час на тему
        vsdDb()->prepare("INSERT INTO vs_phone_watch_log (rule, sev, text, sent, created_at) VALUES (?, ?, ?, 'колокольчик + письмо Владельцу', UTC_TIMESTAMP())")->execute([$f[0], $f[1], mb_substr($f[2], 0, 250)]);
        vsdpNotifyAdmins('phone_watch', 'Связь-сторож: ' . VSDP_RULES[$f[0]][0], $f[2], 'phone_watch:' . $f[0] . ':' . gmdate('YmdH'), $f[1] === 'bad' ? 'bad' : 'warn', true); $sent++;
    }
    return ['ok' => true, 'alerts' => $sent, 'checked' => count(VSDP_RULES)];
}

/* ---------- настройки (только Владелец; кодом — vsdConfirm) ---------- */
const VSDP_FLAGS = [                                                                              // выключатели: ключ → [название, пояснение, флаг ТЗ v7]
    'voice_codes' => ['Звонок-код', 'сайт звонит человеку для подтверждения', 'telephony.voice_codes'], 'sms_codes' => ['Коды в SMS', 'последний способ подтверждения', 'telephony.sms_codes'],
    'protected_calls' => ['Звонки через сайт', 'кнопка «Позвонить» у скрытых номеров', 'lk_contact.protected_calls'], 'masking' => ['Подменные номера', 'нужен пул номеров у провайдера', 'telephony.masking'],
    'require_choice' => ['Обязательный выбор «показывать ли номер»', 'окно пакета 42 после подтверждения телефона', 'lk_contact.require_choice'], 'reveal_need_phone' => ['Открытый номер — только с подтверждённым телефоном', 'защита от сборщиков номеров', 'lk_contact.reveal_need_phone']];
function vsdpFlagOn(string $f): bool {
    // feature() caches its initial SELECT for this request. Override only a verified SMS commit.
    if ($f === 'telephony.sms_codes' && is_bool($GLOBALS['vsdp_sms_flag_committed'] ?? null)) {
        return $GLOBALS['vsdp_sms_flag_committed'];
    }
    return function_exists('feature') && filter_var(feature($f), FILTER_VALIDATE_BOOLEAN);
}
/** Existing site feature storage; only this SMS flag is writable here. Call after the existing owner/confirmation gates. */
function vsdpSmsFlagSave(bool $on, int $adminId): void {
    $key = 'feature.telephony.sms_codes';
    $value = $on ? 'true' : 'false'; // vs_settings.v is JSON; persist a JSON boolean.
    $pdo = null; $started = false;
    try {
        $pdo = vsdDb();
        if ($pdo->inTransaction()) throw new RuntimeException('SMS_TRANSACTION_ACTIVE');
        if (!$pdo->beginTransaction()) throw new RuntimeException('SMS_TRANSACTION_START');
        $started = true;
        $write = $pdo->prepare('INSERT INTO vs_settings (k, v, updated_by, updated_at) VALUES (?, ?, ?, UTC_TIMESTAMP())
            ON DUPLICATE KEY UPDATE v = ?, updated_by = ?, updated_at = UTC_TIMESTAMP()');
        if (!$write || !$write->execute([$key, $value, $adminId, $value, $adminId])) throw new RuntimeException('SMS_WRITE_FAILED');
        // Exact key comparison also rejects a case/collation collision and rolls it back.
        $read = $pdo->prepare('SELECT v FROM vs_settings WHERE k = ? AND BINARY k = BINARY ? LIMIT 1');
        if (!$read || !$read->execute([$key, $key]) || $read->fetchColumn() !== $value) throw new RuntimeException('SMS_READBACK_FAILED');
        if (!$pdo->commit()) throw new RuntimeException('SMS_TRANSACTION_COMMIT');
        $started = false;
    } catch (Throwable $e) {
        if ($started && $pdo instanceof PDO && $pdo->inTransaction()) {
            try { $pdo->rollBack(); }
            catch (Throwable $rollbackError) { error_log('dash59 sms flag rollback: ' . get_class($rollbackError)); }
        }
        error_log('dash59 sms flag: ' . get_class($e));
        vslErr(503, 'SMS_FLAG_STORAGE_FAILED', 'Не удалось подтвердить сохранение выключателя SMS. Обновите страницу и проверьте его состояние.');
    }
    $GLOBALS['vsdp_sms_flag_committed'] = $on;
}
function vsdpSettings(array $A): array {
    $g = fn($k, $d) => function_exists('vsTelGet') ? vsTelGet($k, $d) : $d; $back = ['call' => 'incoming', 'voice' => 'voice', 'sms' => 'sms'];
    $order = []; foreach (['code.method', 'code.fallback', 'code.last'] as $k) { $m = $back[(string)$g($k, '')] ?? null; if ($m && !in_array($m, $order, true)) $order[] = $m; }
    foreach (['sms', 'incoming', 'voice'] as $m) if (!in_array($m, $order, true)) $order[] = $m;   // 18.10: SMS первым
    $L = vsdpLimits(); $cp = ['sms_day' => $L[0]['cap'] ?? 0, 'call_min_day' => $L[1]['cap'] ?? 0, 'alert_pct' => (int)$g('budget.warn_pct', 80)];
    $flags = []; foreach (VSDP_FLAGS as $k => $x) $flags[] = ['k' => $k, 't' => $x[0], 'sub' => $x[1], 'on' => vsdpFlagOn($x[2]), 'need' => $k === 'masking' ? 'Сначала купите номера и проверьте подключение в «Телефония и SMS»' : null, 'ready' => $k !== 'masking' || (function_exists('vsTelPool') && count(vsTelPool()) > 1 && vsTelReady())];
    return ['can_edit' => vsdpCan($A, 'set'), 'setup' => vsdSet('setup_mode') === '1', 'order' => $order, 'on' => ['incoming' => in_array('call', array_map('strval', [$g('code.method', ''), $g('code.fallback', ''), $g('code.last', '')]), true), 'voice' => vsdpFlagOn('telephony.voice_codes'), 'sms' => vsdpFlagOn('telephony.sms_codes')],
        'method_sub' => ['incoming' => 'человек звонит нам — бесплатно', 'voice' => 'мы звоним, человек набирает 4 цифры', 'sms' => 'код в SMS — дороже всего'],
        'limits' => ['code_hour' => (int)$g('limits.per_number_hour', 3), 'code_day' => (int)$g('limits.per_number_day', 5), 'ip_day' => (int)$g('limits.per_ip_day', 10), 'ip_block' => (int)$g('limits.per_ip_day_hard', 30),
                     'buyer_calls' => (int)$g('masking.calls_buyer_day', 3), 'seller_calls' => (int)$g('masking.calls_seller_day', 20), 'reveal_day' => (int)(function_exists('feature') ? (feature('contact.reveal_per_day') ?? 20) : 20), 'call_minutes' => (int)$g('masking.ttl_min', 15)],
        'caps_pieces' => $cp, 'texts' => ['voice' => (string)$g('code.voice_text', 'Здравствуйте! Это ВикСейл. Наберите на телефоне четыре цифры, которые видите на экране.'), 'sms' => str_replace('{code}', '{код}', (string)$g('code.sms_text', ''))],
        'quiet' => ['on' => (bool)$g('quiet.on', true), 'from' => (string)$g('quiet.from', '22:00'), 'to' => (string)$g('quiet.to', '08:00')], 'virtual_prefixes' => vsdpPrefixes(), 'flags' => $flags, 'recording' => (bool)$g('recording.enabled', false)];
}
function vsdpSettingsSave(array $A, array $in): void {
    vsdpNeed($A, 'set'); if (!function_exists('vsTelSet')) vslErr(409, 'NO_TEL', 'Сначала установите пакет 58');
    vsdConfirm($A, 'Связь и номер: настройки');                                                    // наладка — без кода; иначе код на почту Владельца
    $before = vsdpSettings($A); $set = fn($k, $v) => vsTelSet($k, $v, $A['id']);
    if (array_key_exists('recording', $in)) {                                                     // запись разговоров — отдельное решение Владельца
        $set('recording.enabled', (bool)$in['recording']); vsTelAudit($A['id'], 'recording', 'Запись разговоров: ' . ($in['recording'] ? 'включена' : 'выключена'));
        if ($in['recording']) vsdpNotifyAdmins('phone_recording', 'Включена запись разговоров', 'Владелец включил запись звонков через сайт (с предупреждением в начале звонка).', 'rec:' . gmdate('Ymd'), 'warn', true);
    }
    if (isset($in['order'])) {
        $map = ['incoming' => 'call', 'voice' => 'voice', 'sms' => 'sms']; $o = array_values(array_unique(array_filter(array_map(fn($x) => $map[$x] ?? null, (array)$in['order']))));
        if (count($o) !== 3) vslErr(422, 'BAD_ORDER', 'Порядок способов: три разных способа');
        if (empty(((array)($in['on'] ?? []))[array_search($o[0], $map, true)] ?? ($o[0] === 'call'))) vslErr(422, 'FIRST_OFF', 'Первый способ должен быть включён');
        $set('code.method', $o[0]); $set('code.fallback', $o[1]); $set('code.last', $o[2]);
        $LIM = ['code_hour' => ['limits.per_number_hour', 1, 10], 'code_day' => ['limits.per_number_day', 1, 20], 'ip_day' => ['limits.per_ip_day', 3, 100], 'ip_block' => ['limits.per_ip_day_hard', 5, 300],
                'buyer_calls' => ['masking.calls_buyer_day', 1, 50], 'seller_calls' => ['masking.calls_seller_day', 1, 200], 'call_minutes' => ['masking.ttl_min', 5, 60]];
        foreach ($LIM as $k => $x) { $v = (int)(((array)($in['limits'] ?? []))[$k] ?? -1); if ($v < $x[1] || $v > $x[2]) vslErr(422, 'BAD_LIMIT', 'Проверьте лимит: от ' . $x[1] . ' до ' . $x[2]); $set($x[0], $v); }
        $rd = (int)(((array)($in['limits'] ?? []))['reveal_day'] ?? 20); if ($rd < 1 || $rd > 100) vslErr(422, 'BAD_LIMIT', 'Показов номеров: от 1 до 100');
        if (function_exists('settingSet')) settingSet('contact.reveal_per_day', $rd);                // АДАПТЕР ТЗ v7: настройки сайта из админки
        $sms = vslText(((array)($in['texts'] ?? []))['sms'] ?? '', 70); $voice = vslText(((array)($in['texts'] ?? []))['voice'] ?? '', 300);
        if (!str_contains($sms, '{код}') || preg_match('~https?://|[<>]~iu', $sms . $voice)) vslErr(422, 'BAD_TEXT', 'В SMS нужно место для кода {код}; ссылки и знаки < > нельзя');
        $set('code.sms_text', str_replace('{код}', '{code}', $sms)); $set('code.voice_text', $voice);
        $q = (array)($in['quiet'] ?? []); $tm = fn($t) => preg_match('/^([01]\d|2[0-3]):[0-5]\d$/', (string)$t) ? (string)$t : vslErr(422, 'BAD_TIME', 'Проверьте часы тишины');
        $set('quiet.on', !empty($q['on'])); $set('quiet.from', $tm($q['from'] ?? '')); $set('quiet.to', $tm($q['to'] ?? ''));
        $set('guard.virtual_prefixes', array_slice(array_values(array_filter(array_map(fn($x) => preg_replace('/\D/', '', (string)$x), (array)($in['virtual_prefixes'] ?? [])), fn($x) => strlen($x) >= 4 && strlen($x) <= 8)), 0, 50));
        foreach ((array)($in['flags'] ?? []) as $k => $v) {
            if (!isset(VSDP_FLAGS[$k]) || vsdpFlagOn(VSDP_FLAGS[$k][2]) === (bool)$v) continue;
            if ($k === 'masking' && $v && !(function_exists('vsTelPool') && count(vsTelPool()) > 1 && vsTelReady())) vslErr(409, 'NO_POOL', 'Подменных номеров нет — сначала купите и проверьте подключение');
            if ($k === 'sms_codes') { vsdpSmsFlagSave((bool)$v, (int)$A['id']); continue; }
            if (!function_exists('settingSet')) vslErr(409, 'FLAGS_FILE', 'Выключатели на этом сайте меняются в файле настроек (config/tariffs_v7.php)');
            settingSet('flags.' . VSDP_FLAGS[$k][2], (bool)$v);
        }
    }
    $after = vsdpSettings($A); unset($before['caps_pieces'], $after['caps_pieces']);
    vsTelAudit($A['id'], 'settings', 'Связь и номер: настройки изменены в новом дашборде');
    vsdLog($A, 'phone_settings', '', []); vsdOA($A, 'contact', 'change', 'Связь и номер: настройки', $before, $after);
}

/* ---------- «Подключение Манго» (решение Игоря 17.10): ключи маской, номер подтверждения, адрес событий, пул, режим ----------
   Смотрят: Владелец, Администратор, Поддержка (раздел «Связь и номер») и Бухгалтер («Финансы → Связь: подключение Манго»).
   Рабочие ключи и режим «работает» — Владелец или Бухгалтер, ВСЕГДА кодом из письма (как в 60) + тревога обоим.
   Тестовые ключи — ещё и Администратор, но только в режиме наладки (без кода, письмо-тревога Владельцу и Бухгалтеру).
   Остальные поля — Владелец (в наладке без кода, иначе код). Номер +7 499 653-95-47 — только поддержка: в подтверждение и пул не пускаем. */
function vsdpMangoCan(array $A): array {
    $setup = vsdSet('setup_mode') === '1'; $r = $A['role'];
    return ['edit' => $r === 'owner', 'keys' => in_array($r, ['owner', 'accountant'], true), 'test_keys' => in_array($r, ['owner', 'accountant'], true) || ($r === 'admin' && $setup),
            'test_numbers' => $r === 'owner' || ($r === 'admin' && $setup), 'check' => in_array($r, ['owner', 'admin', 'accountant'], true),
            'modes' => $r === 'owner' || $r === 'accountant' ? ['off', 'test', 'work'] : ($r === 'admin' && $setup ? ['off', 'test'] : []), 'setup' => $setup];
}
function vsdpPretty11(string $n): string { return strlen($n) === 11 ? '+7 ' . substr($n, 1, 3) . ' ' . substr($n, 4, 3) . '-' . substr($n, 7, 2) . '-' . substr($n, 9, 2) : ''; }
function vsdpMango(array $A): array {
    if (!function_exists('vsTelStatus')) vslErr(409, 'NO_TEL', 'Сначала установите пакет 58');
    $c = vsTelConf(); $k = fn($n) => ['mask' => $c[$n]['mask'] ?? null, 'at' => !empty($c[$n]['updated_at']) ? vslMsk($c[$n]['updated_at'], 'Y-m-d H:i') : null];
    $t = vsTelGet('test.last', null); $st = vsTelStatus();
    return ['can' => vsdpMangoCan($A), 'status' => $st, 'mode' => vsTelMode(),
        'keys' => ['work' => ['key' => $k('mango.api_key'), 'salt' => $k('mango.api_salt')], 'test' => ['key' => $k('mango.test_api_key'), 'salt' => $k('mango.test_api_salt')]],
        'events_url' => VSTEL_EVENTS_URL, 'support' => vsdpPretty11(vsTelSupportNumber()),
        'verify' => ($v = PhoneUtil::to11((string)vsTelGet('mango.verify_number', ''))) !== '' ? vsdpPretty11($v) : '', 'verify_ok' => vsTelVerifyNumber() !== '',
        'extension' => (string)vsTelGet('mango.extension', ''), 'code_ivr' => (string)vsTelGet('mango.code_ivr', ''), 'sms_sender' => (string)vsTelGet('mango.sms_sender', ''),
        'pool' => array_map('vsdpPretty11', vsTelPool()), 'scheme' => (string)vsTelGet('masking.mode', 'callback'), 'trial' => (bool)vsTelGet('mango.trial', true),
        'test_numbers' => array_map(fn($n) => vsdpPretty11($n), vsTelTestNumbers()),
        'test' => is_array($t) ? ['ok' => !empty($t['ok']), 'at' => date('Y-m-d H:i', (int)($t['at'] ?? 0)), 'steps' => isset($t['steps']) ? (array)$t['steps'] : null] : null,
        // 17.10 вечер — «5 шагов»: шаг 2 — куда Манго переадресует звонки на номер поддержки (сайт это НЕ включает — памятка + сверка в «Проверить»)
        // 17.10 ночь — «Манго ДАСТ номера»: номер для переадресации, номер для SMS, номер подтверждения (галочка «тот же, что для SMS»)
        'fwd_line' => ($x = PhoneUtil::to11((string)vsTelGet('mango.fwd_line', ''))) !== '' ? vsdpPretty11($x) : '',
        'sms_number' => ($x = PhoneUtil::to11((string)vsTelGet('mango.sms_number', ''))) !== '' ? vsdpPretty11($x) : '', 'verify_same_sms' => (bool)vsTelGet('mango.verify_same_sms', false),
        'forward' => vsdpFwdOut(vsdpMangoCan($A)['edit']), 'hours' => (array)vsTelGet('support.hours', ['mode' => 'always', 'from' => '09:00', 'to' => '21:00', 'days' => [1, 2, 3, 4, 5, 6, 7]]),
        'after' => (string)vsTelGet('support.after', 'robot'), 'wait_sec' => (int)vsTelGet('support.wait_sec', 20),
        // шаг 4 — SMS: тот же выключатель, что «Настройки → Выключатели → Коды в SMS» (один флаг telephony.sms_codes); потолок — в штуках, рубли только в «Финансах»
        'sms_on' => vsdpFlagOn('telephony.sms_codes'), 'sms_cap_day' => (int)(vsdpLimits()[0]['cap'] ?? 0), 'sms_used_day' => (int)(vsdpLimits()[0]['used'] ?? 0),
        'fallback' => vsTelVerifyNumber() === '' ? (vsTelMethodOk('sms') ? 'sms' : 'email') : null];
}
/**
 * Owner-only, in-process diagnostics. No values, masks, paths, credentials,
 * provider requests or configuration writes are returned/performed here.
 */
function vsdpMangoDiagReason(Throwable $e): string {
    if ($e instanceof PDOException) return 'STORAGE_ERROR';
    if ($e instanceof RuntimeException && in_array($e->getMessage(), ['NO_SODIUM', 'KEY_FILE_PLACE', 'NO_KEY'], true)) return $e->getMessage();
    if ($e instanceof SodiumException) return 'DECRYPT_ERROR';
    if ($e instanceof Error) return 'PHP_ERROR';
    return 'UNEXPECTED';
}
/** Inspect only the actual configured file; never search, guess or escape the web root. */
function vsdpMangoDiagLog(): array {
    $out = ['source' => 'SAPI_DEFAULT', 'resolved' => false, 'regular_file' => false,
        'readable' => false, 'within_allowed_root' => null, 'scanned' => false,
        'scan_limited' => false, 'bytes_scanned' => 0, 'date' => '2026-12-02', 'matches' => []];
    $configured = (string)ini_get('error_log');
    if ($configured === '') return $out;
    if (strtolower($configured) === 'syslog') { $out['source'] = 'SYSLOG'; return $out; }
    if (preg_match('~^[a-z][a-z0-9+.-]*://~i', $configured)) { $out['source'] = 'STREAM_UNREAD'; return $out; }
    if ($configured[0] !== '/' && !preg_match('~^[A-Za-z]:[\\\\/]~', $configured)) { $out['source'] = 'RELATIVE_PATH_UNREAD'; return $out; }
    $out['source'] = 'CONFIGURED_FILE';
    $real = @realpath($configured);
    $rootValue = (string)($_SERVER['DOCUMENT_ROOT'] ?? '');
    $root = $rootValue !== '' ? @realpath($rootValue) : false;
    $out['resolved'] = is_string($real);
    if (!is_string($real)) return $out;
    $out['regular_file'] = @is_file($real); $out['readable'] = @is_readable($real);
    if (!is_string($root)) { $out['source'] = 'ROOT_UNKNOWN_UNREAD'; return $out; }
    $prefix = rtrim($root, DIRECTORY_SEPARATOR) . DIRECTORY_SEPARATOR;
    $out['within_allowed_root'] = $real === $root || str_starts_with($real, $prefix);
    if (!$out['within_allowed_root']) { $out['source'] = 'OUTSIDE_ALLOWED_ROOT_UNREAD'; return $out; }
    // A mistaken error_log setting must never turn a protected file into a log source.
    // Inspect names/realpaths only; never read or hash these excluded files.
    $secretName = static function (string $path): bool {
        $name = strtolower(basename(str_replace('\\', '/', $path)));
        return (bool)preg_match('/(?:^|[._-])(?:env|keys?|secrets?|credentials?|passwords?|tokens?)(?:[._-]|$)/', $name)
            || (bool)preg_match('/\\.(?:php[0-9]?|phtml|inc|env|ini|conf|cnf|json|ya?ml|pem|key|p12|pfx|sql|sqlite[0-9]?|db)$/', $name);
    };
    $blocked = $secretName($configured) || $secretName($real);
    $configDb = @realpath($prefix . 'config' . DIRECTORY_SEPARATOR . 'db.php');
    if (is_string($configDb) && $real === $configDb) $blocked = true;
    $keyFile = (string)getenv('VS_AI_KEYS_FILE');
    if ($keyFile !== '') { $keyReal = @realpath($keyFile); if (is_string($keyReal) && $real === $keyReal) $blocked = true; }
    unset($configDb, $keyFile, $keyReal);
    if ($blocked) { $out['source'] = 'PROTECTED_FILE_UNREAD'; return $out; }
    if (!$out['regular_file'] || !$out['readable']) return $out;
    $handle = @fopen($real, 'rb');
    if ($handle === false) { $out['source'] = 'FILE_OPEN_FAILED'; return $out; }
    try {
        $stat = fstat($handle); $size = is_array($stat) ? (int)($stat['size'] ?? 0) : 0;
        $limit = 1048576; $offset = max(0, $size - $limit);
        if ($offset > 0 && fseek($handle, $offset) !== 0) { $out['source'] = 'FILE_SEEK_FAILED'; return $out; }
        $tail = stream_get_contents($handle, $limit);
        if (!is_string($tail)) { $out['source'] = 'FILE_READ_FAILED'; return $out; }
        $out['scanned'] = true; $out['scan_limited'] = $offset > 0; $out['bytes_scanned'] = strlen($tail);
        $lines = explode("\n", $tail);
        if ($offset > 0) array_shift($lines); // never classify a partial leading line
        foreach ($lines as $line) {
            if (strpos($line, 'dash59 mango keys:') === false) continue;
            if (!preg_match('/\\b(?:02-Dec-2026|2026-12-02)[T ]([0-2][0-9]:[0-5][0-9]:[0-5][0-9])\\b/', $line, $when)) continue;
            if (!preg_match('/dash59 mango keys:\\s*([A-Za-z_\\\\\\\\][A-Za-z0-9_\\\\\\\\]*)/', $line, $kind)) continue;
            $class = ltrim($kind[1], '\\\\');
            if (!in_array($class, ['PDOException', 'RuntimeException', 'Error', 'TypeError', 'ErrorException', 'SodiumException', 'Exception'], true)) $class = 'OTHER';
            $zone = null;
            if (preg_match('/\\b(?:UTC|Europe\\/Moscow)\\b/', $line, $tz)) $zone = $tz[0];
            $out['matches'][] = ['date' => '2026-12-02', 'time' => $when[1], 'timezone' => $zone, 'marker' => 'dash59 mango keys:', 'class' => $class];
            if (count($out['matches']) > 20) { array_shift($out['matches']); $out['scan_limited'] = true; }
        }
        unset($tail, $lines, $line);
    } finally { fclose($handle); }
    return $out;
}
function vsdpMangoDiagnostics(array $A): array {
    // Exact owner role from vsdAdmin(); setup/admin and view-as never grant this action.
    if (($A['role'] ?? '') !== 'owner') vslErr(404, 'NOT_FOUND');
    if (!function_exists('vsTelKey') || !function_exists('vsTelDec')) vslErr(409, 'NO_TEL');
    $out = ['schema' => 'mango_key_diagnostics/v1', 'php' => ['sapi' => PHP_SAPI, 'version' => PHP_VERSION],
        'source' => 'EMPTY', 'sodium' => [
            'encrypt' => function_exists('sodium_crypto_aead_xchacha20poly1305_ietf_encrypt'),
            'decrypt' => function_exists('sodium_crypto_aead_xchacha20poly1305_ietf_decrypt'),
            'keybytes_constant' => defined('SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES'),
            'noncebytes_constant' => defined('SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES')],
        'encoding' => ['base64_valid' => null, 'decoded_32' => false, 'looks_hex_64' => false, 'accepted_format' => null],
        'resolver' => ['ok' => false, 'error' => null],
        'file' => ['configured' => false, 'selected' => false, 'resolved' => null, 'regular_file' => null, 'readable' => null, 'outside_document_root' => null, 'owner_only' => null],
        'storage' => ['read_ok' => false, 'error' => null], 'records' => [],
        'provider_requests' => 0, 'configuration_writes' => 0];
    $env = getenv('VS_AI_KEYS_KEY');
    $raw = (string)($env ?: ($_SERVER['VS_AI_KEYS_KEY'] ?? ''));
    $file = (string)getenv('VS_AI_KEYS_FILE');
    $out['file']['configured'] = $file !== '';
    if ($env) $out['source'] = 'ENV';
    elseif ($raw !== '') $out['source'] = 'SERVER';
    elseif ($file !== '') $out['source'] = 'FILE';
    if ($raw !== '') {
        $decoded = base64_decode($raw, true);
        $out['encoding']['base64_valid'] = $decoded !== false;
        $out['encoding']['decoded_32'] = is_string($decoded) && strlen($decoded) === 32;
        $out['encoding']['looks_hex_64'] = preg_match('/\A[0-9A-Fa-f]{64}\z/', $raw) === 1;
        $out['encoding']['accepted_format'] = $out['encoding']['decoded_32'] ? 'BASE64_32' : ($out['encoding']['looks_hex_64'] ? 'HEX_64' : null);
        if (is_string($decoded) && function_exists('sodium_memzero')) sodium_memzero($decoded);
        unset($decoded);
    }
    if ($out['source'] === 'FILE') {
        // The resolver reads the selected file; do not infer or re-read its encoding here.
        $out['encoding']['decoded_32'] = null; $out['encoding']['looks_hex_64'] = null;
        $out['file']['selected'] = true;
        $real = @realpath($file); $rootValue = (string)($_SERVER['DOCUMENT_ROOT'] ?? '');
        $root = $rootValue !== '' ? @realpath($rootValue) : false;
        $out['file']['resolved'] = is_string($real);
        if (is_string($real)) {
            $out['file']['regular_file'] = @is_file($real);
            $out['file']['readable'] = @is_readable($real);
            if (is_string($root)) $out['file']['outside_document_root'] = $real !== $root && !str_starts_with($real, rtrim($root, DIRECTORY_SEPARATOR) . DIRECTORY_SEPARATOR);
            $perms = @fileperms($real);
            $out['file']['owner_only'] = is_int($perms) ? ($perms & 0077) === 0 : null;
        }
        unset($real, $root, $perms);
    }
    unset($raw, $env, $file);
    try {
        // Use the existing resolver only; no direct secret-file reads or key alternatives.
        $out['resolver']['ok'] = strlen(@vsTelKey()) === 32;
    } catch (Throwable $e) { $out['resolver']['error'] = vsdpMangoDiagReason($e); }
    $names = ['mango.api_key', 'mango.api_salt', 'mango.test_api_key', 'mango.test_api_salt'];
    foreach ($names as $name) $out['records'][$name] = ['present' => false, 'enc_present' => false, 'plaintext_column_null' => null, 'decrypt_attempted' => false, 'decrypt_ok' => false, 'error' => 'ABSENT'];
    try {
        $q = vsTelDb()->prepare('SELECT k, enc, v IS NULL AS plaintext_column_null FROM vs_tel_conf WHERE k IN (?, ?, ?, ?)');
        if (!$q || !$q->execute($names)) throw new RuntimeException('STORAGE_READ_FAILED');
        $rows = $q->fetchAll(PDO::FETCH_ASSOC);
        $out['storage']['read_ok'] = true;
        foreach ($rows as $row) {
            $name = (string)($row['k'] ?? '');
            if (!in_array($name, $names, true)) continue;
            $d = &$out['records'][$name]; $d['present'] = true;
            $d['plaintext_column_null'] = (bool)$row['plaintext_column_null'];
            $blob = $row['enc'] ?? null; $d['enc_present'] = is_string($blob) && $blob !== '';
            $d['error'] = $d['enc_present'] ? 'KEY_UNAVAILABLE' : 'EMPTY_ENCRYPTED_VALUE';
            if ($d['enc_present'] && $out['resolver']['ok'] && $out['sodium']['decrypt']) {
                $plain = null; $d['decrypt_attempted'] = true;
                try {
                    // Exact names: vsTelSecret() would remap work names in test mode.
                    $plain = vsTelDec($name, $blob);
                    $d['decrypt_ok'] = is_string($plain) && $plain !== '';
                    $d['error'] = $d['decrypt_ok'] ? null : 'DECRYPT_FAILED';
                } catch (Throwable $e) { $d['error'] = vsdpMangoDiagReason($e); }
                finally { if (is_string($plain) && function_exists('sodium_memzero')) sodium_memzero($plain); }
            }
            unset($d, $blob, $row);
        }
        unset($rows, $q);
    } catch (Throwable $e) {
        $out['storage']['read_ok'] = false;
        $out['storage']['error'] = $e instanceof PDOException ? 'STORAGE_ERROR' : 'STORAGE_READ_FAILED';
        foreach ($names as $name) $out['records'][$name] = ['present' => null, 'enc_present' => null,
            'plaintext_column_null' => null, 'decrypt_attempted' => null, 'decrypt_ok' => null, 'error' => 'NOT_OBSERVED'];
    }
    $out['error_log'] = vsdpMangoDiagLog();
    return $out;
}


/** Шаг 2: список «куда переадресовывать» (до 5). Номера сотрудников — ПДн: полностью видит только Владелец (может править), остальным — маска. */
function vsdpFwdOut(bool $full): array {
    $o = [];
    foreach (array_slice((array)vsTelGet('support.forward', []), 0, 5) as $r) {
        if (!is_array($r)) continue; $k = in_array($r['kind'] ?? '', ['mobile', 'staff', 'group'], true) ? $r['kind'] : 'mobile'; $n = (string)($r['num'] ?? '');
        $shown = $k === 'staff' ? $n : (strlen($n) === 11 ? ($full ? vsdpPretty11($n) : '+7 ' . substr($n, 1, 3) . ' ***-**-' . substr($n, 9, 2)) : '');
        $o[] = ['num' => $shown, 'who' => (string)($r['who'] ?? ''), 'kind' => $k];
    }
    return $o;
}
/** Номер: «+7 (4xx) …» → 11 цифр или ''. 653-95-47 сюда не пускается ни в каком поле, кроме показа поддержки. */
function vsdpMangoNum($raw, string $what, bool $allowEmpty = true): string {
    $d = vsdpNorm(is_string($raw) ? $raw : '') ?? '';
    if ($d === '' && trim((string)$raw) !== '') vslErr(422, 'BAD_NUMBER', $what . ': 11 цифр, например +7 495 000-00-00');
    if ($d === '' && !$allowEmpty) vslErr(422, 'BAD_NUMBER', $what . ': впишите номер');
    if ($d !== '' && $d === vsTelSupportNumber()) vslErr(422, 'SUPPORT_NUMBER', 'Номер +7 499 653-95-47 — главный номер сайта (техподдержка). Для «' . $what . '» нужен отдельный номер Манго');
    return $d;
}
function vsdpMangoSave(array $A, array $in): void {
    if (!function_exists('vsTelSet')) vslErr(409, 'NO_TEL', 'Сначала установите пакет 58');
    $can = vsdpMangoCan($A); $ch = []; $set = fn($k, $v) => vsTelSet($k, $v, $A['id']); $conf = '';   // один код на всё сохранение
    if (array_key_exists('test_numbers', $in)) {                                                   // тестовые номера сотрудников: Владелец; Администратор — в наладке
        if (!$can['test_numbers']) vslErr(403, 'FORBIDDEN', 'Тестовые номера меняет Владелец (Администратор — только в режиме наладки)');
        $list = []; foreach (array_slice((array)$in['test_numbers'], 0, 10) as $n) { $d = vsdpMangoNum($n, 'Тестовый номер сотрудника'); if ($d !== '') $list[$d] = true; }
        $ch['mango.test_numbers'] = array_keys($list); $conf = $conf ?: 'normal';
    }
    if (array_key_exists('mode', $in)) {                                                           // режим: «работает» — только Владелец/Бухгалтер кодом
        $m = (string)$in['mode']; if (!in_array($m, ['off', 'test', 'work'], true) || !in_array($m, $can['modes'], true)) vslErr(403, 'FORBIDDEN', 'Этот режим включают Владелец или Бухгалтер');
        if ($m === 'work') { if (empty(vsTelConf()['mango.api_key']['enc'])) vslErr(409, 'NO_KEYS', 'Сначала введите рабочие ключи Манго'); $conf = 'always'; } else $conf = $conf ?: 'normal';
        if ($m === 'test' && !vsTelTestNumbers() && empty($ch['mango.test_numbers'])) vslErr(409, 'NO_TEST_NUMBERS', 'Сначала впишите хотя бы один тестовый номер сотрудника');
        $ch['mango.mode'] = $m;
    }
    $own = ['fwd_line' => 'mango.fwd_line', 'sms_number' => 'mango.sms_number', 'verify_same_sms' => 'mango.verify_same_sms', 'verify' => 'mango.verify_number', 'extension' => 'mango.extension', 'code_ivr' => 'mango.code_ivr', 'sms_sender' => 'mango.sms_sender', 'pool' => 'masking.pool', 'scheme' => 'masking.mode', 'trial' => 'mango.trial',
            'forward' => 'support.forward', 'hours' => 'support.hours', 'after' => 'support.after', 'wait_sec' => 'support.wait_sec', 'sms_on' => 'flags.telephony.sms_codes'];
    if (array_intersect(array_keys($own), array_keys($in))) {
        if (!$can['edit']) vslErr(403, 'FORBIDDEN', 'Номера и настройки Манго меняет только Владелец');
        if (array_key_exists('fwd_line', $in)) $ch['mango.fwd_line'] = vsdpMangoNum($in['fwd_line'], 'Номер для переадресации');
        if (array_key_exists('sms_number', $in)) $ch['mango.sms_number'] = vsdpMangoNum($in['sms_number'], 'Номер для SMS');
        if (array_key_exists('verify_same_sms', $in)) $ch['mango.verify_same_sms'] = $in['verify_same_sms'] === true;
        if (array_key_exists('verify', $in)) $ch['mango.verify_number'] = vsdpMangoNum($in['verify'], 'Номер подтверждения');
        if (!empty($ch['mango.verify_same_sms'])) $ch['mango.verify_number'] = $ch['mango.sms_number'] ?? PhoneUtil::to11((string)vsTelGet('mango.sms_number', ''));   // «тот же, что для SMS» — решает сервер
        if (array_key_exists('extension', $in)) { $s = trim((string)$in['extension']); if ($s !== '' && !preg_match('/^[0-9]{1,6}$/', $s)) vslErr(422, 'BAD_INPUT', 'Внутренний номер сотрудника — 1–6 цифр, например 1 или 101'); $ch['mango.extension'] = $s; }
        if (array_key_exists('code_ivr', $in)) { $s = trim((string)$in['code_ivr']); if ($s !== '' && !preg_match('/^\d{2,11}$/', $s)) vslErr(422, 'BAD_INPUT', 'Номер меню «Наберите код» — только цифры, например 500'); $ch['mango.code_ivr'] = $s; }
        if (array_key_exists('sms_sender', $in)) { $s = trim((string)$in['sms_sender']); if ($s !== '' && !preg_match('/^[A-Za-z0-9 ._-]{2,11}$/', $s)) vslErr(422, 'BAD_INPUT', 'Имя отправителя: латиница и цифры, до 11 знаков, как согласовано в Манго'); $ch['mango.sms_sender'] = $s; }
        if (array_key_exists('pool', $in)) { $p = []; foreach (array_slice((array)$in['pool'], 0, 200) as $n) { $d = vsdpMangoNum($n, 'Подменный номер'); if ($d !== '') $p[$d] = true; } $ch['masking.pool'] = array_keys($p); }
        if (array_key_exists('scheme', $in)) { if (!in_array($in['scheme'], ['callback', 'virtual'], true)) vslErr(422, 'BAD_INPUT', 'Схема звонков'); $ch['masking.mode'] = $in['scheme']; }
        if (array_key_exists('trial', $in)) $ch['mango.trial'] = $in['trial'] === true;
        if (array_key_exists('forward', $in)) {                                                   // шаг 2: до 5 номеров по очереди; маски (•••) от не-Владельца сюда не доходят — правит только Владелец
            $fw = [];
            foreach (array_slice((array)$in['forward'], 0, 5) as $r) {
                if (!is_array($r)) continue; $k = in_array($r['kind'] ?? '', ['mobile', 'staff', 'group'], true) ? $r['kind'] : 'mobile';
                if ($k === 'staff') { $n = preg_replace('/\D/', '', (string)($r['num'] ?? '')); if (!preg_match('/^\d{2,6}$/', $n)) vslErr(422, 'BAD_INPUT', 'Сотрудник Манго: короткий номер 2–6 цифр, например 101'); }
                else $n = vsdpMangoNum($r['num'] ?? '', 'Куда переадресовывать', false);
                $fw[] = ['num' => $n, 'who' => vslText((string)($r['who'] ?? ''), 40), 'kind' => $k];
            }
            $ch['support.forward'] = $fw;
        }
        if (array_key_exists('hours', $in)) {
            $hh = (array)$in['hours']; $tm = fn($t) => preg_match('/^([01]\d|2[0-3]):[0-5]\d$/', (string)$t) ? (string)$t : vslErr(422, 'BAD_TIME', 'Проверьте часы работы');
            $days = array_values(array_unique(array_filter(array_map('intval', (array)($hh['days'] ?? [])), fn($d) => $d >= 1 && $d <= 7)));
            $mode = ($hh['mode'] ?? '') === 'hours' ? 'hours' : 'always';
            if ($mode === 'hours' && !$days) vslErr(422, 'BAD_TIME', 'Отметьте хотя бы один рабочий день');
            $ch['support.hours'] = ['mode' => $mode, 'from' => $tm($hh['from'] ?? '09:00'), 'to' => $tm($hh['to'] ?? '21:00'), 'days' => $days ?: [1, 2, 3, 4, 5, 6, 7]];
        }
        if (array_key_exists('after', $in)) $ch['support.after'] = $in['after'] === 'voicemail' ? 'voicemail' : 'robot';
        if (array_key_exists('wait_sec', $in)) $ch['support.wait_sec'] = in_array((int)$in['wait_sec'], [15, 20, 30], true) ? (int)$in['wait_sec'] : 20;
        if (array_key_exists('sms_on', $in)) {                                                    // шаг 4: тот же флаг, что «Настройки → Выключатели → Коды в SMS»
            if ($in['sms_on'] === true && trim((string)($ch['mango.extension'] ?? vsTelGet('mango.extension', ''))) === '') vslErr(409, 'NO_EXTENSION', 'Сначала шаг 2 → «Дополнительно» → внутренний номер сотрудника «Сайт»: от его имени уходят SMS');
            $smsOn = $in['sms_on'] === true;
        }
        $vn = $ch['mango.verify_number'] ?? PhoneUtil::to11((string)vsTelGet('mango.verify_number', ''));
        foreach ((array)($ch['support.forward'] ?? vsTelGet('support.forward', [])) as $r) if (is_array($r) && $vn !== '' && ($r['num'] ?? '') === $vn) vslErr(422, 'BAD_INPUT', 'Номер подтверждения не может совпадать с вашим сотовым из шага 3');
        if ($vn !== '' && in_array($vn, $ch['masking.pool'] ?? vsTelPool(), true)) vslErr(422, 'BAD_INPUT', 'Номер подтверждения не может быть подменным — нужны разные номера');
        $conf = $conf ?: 'normal';
    }
    if (!$ch && !isset($smsOn)) vslErr(422, 'EMPTY', 'Нечего сохранять');
    if ($conf === 'always') vsdConfirm($A, 'Манго: режим «работает»', true);                     // «работает» — код ВСЕГДА (как ключи)
    elseif ($conf !== '') vsdConfirm($A, 'Манго: настройки подключения');                         // наладка — без кода, иначе код из письма
    $before = vsdpMango($A); foreach ($ch as $k => $v) $set($k, $v);
    if (isset($smsOn) && vsdpFlagOn('telephony.sms_codes') !== $smsOn) { vsdpSmsFlagSave($smsOn, (int)$A['id']); $ch['sms_on'] = $smsOn; }
    if (isset($ch['mango.mode']) || isset($ch['mango.verify_number'])) vsTelSet('test.last', ['ok' => false, 'at' => time()], $A['id']);   // новое состояние — снова «Проверить подключение»
    vsTelAudit($A['id'], 'settings', 'Подключение Манго (дашборд): ' . implode(', ', array_keys($ch)));
    vsdLog($A, 'phone_mango', implode(',', array_keys($ch))); $after = vsdpMango($A); unset($before['can'], $after['can'], $before['keys'], $after['keys']);
    $before['test_numbers'] = count($before['test_numbers']) . ' шт.'; $after['test_numbers'] = count($after['test_numbers']) . ' шт.';   // номера сотрудников в журнал не пишем
    $before['forward'] = count($before['forward']) . ' шт.'; $after['forward'] = count($after['forward']) . ' шт.'; unset($before['test'], $after['test'], $before['sms_used_day'], $after['sms_used_day']);
    vsdOA($A, 'contact', 'change', 'Подключение Манго', $before, $after);
    if (isset($ch['mango.mode']) || isset($ch['mango.verify_number']) || isset($ch['masking.pool'])) vsdAlarm($A, 'Манго: изменено ' . implode(', ', array_keys($ch)));
}
/** Ключи: set = work (Владелец/Бухгалтер, код ВСЕГДА) | test (ещё Администратор в наладке). clear — удалить набор. В ответ — только маски. */
function vsdpMangoKeys(array $A, array $in): array {
    if (!function_exists('vsTelSaveSecret')) vslErr(409, 'NO_TEL', 'Сначала установите пакет 58');
    $can = vsdpMangoCan($A); $set = ($in['set'] ?? '') === 'test' ? 'test' : 'work';
    $reuseWork = array_key_exists('reuse_work', $in);
    if ($reuseWork) {
        if ($in['reuse_work'] !== true) vslErr(422, 'BAD_INPUT', 'Использовать сохранённые ключи: требуется явное подтверждение действия');
        if ($set !== 'test' || !$can['keys']) vslErr(403, 'FORBIDDEN', 'Сохранённую рабочую пару могут использовать для теста только Владелец или Бухгалтер');
        if (array_key_exists('clear', $in) || array_key_exists('api_key', $in) || array_key_exists('api_salt', $in)) vslErr(422, 'BAD_INPUT', 'Выберите одно действие: использовать сохранённую пару, ввести ключи или удалить их');
    }
    if ($set === 'work' ? !$can['keys'] : !$can['test_keys']) vslErr(403, 'FORBIDDEN', $set === 'work' ? 'Рабочие ключи меняют только Владелец или Бухгалтер' : 'Тестовые ключи: Владелец, Бухгалтер или Администратор в режиме наладки');
    vslRate('phone_mango_keys', $A['id'], 10, 3600);
    if (session_status() !== PHP_SESSION_ACTIVE) session_start();
    if ($set === 'work' && (int)($_SESSION['vsd_code']['confirm'] ?? 0) < time() - 600 && function_exists('vsAlertRaise'))   // 62: «Попытка изменить ключи Манго» — запрос ДО кода из письма
        vsAlertRaise('tel.key_change_attempt', ['ref' => 'tel:keytry:' . (int)$A['id'] . ':' . intdiv(time(), 600)]);   // не чаще 1 письма за 10 мин на сотрудника
    if ($reuseWork || $A['role'] !== 'admin') vsdConfirm($A, 'Ключи Манго (' . ($set === 'work' ? 'рабочие' : 'тестовые') . ')', true);   // код ВСЕГДА, даже в наладке (как 60)
    $n1 = $set === 'work' ? 'mango.api_key' : 'mango.test_api_key'; $n2 = $set === 'work' ? 'mango.api_salt' : 'mango.test_api_salt';
    $clear = !empty($in['clear']); $k = ''; $s = ''; $workBlobs = []; $workQuery = null;
    if (!$clear && !$reuseWork) {
        $k = is_string($in['api_key'] ?? null) ? trim($in['api_key']) : ''; $s = is_string($in['api_salt'] ?? null) ? trim($in['api_salt']) : '';
        if (!preg_match('/^[A-Za-z0-9_-]{8,128}$/', $k) || !preg_match('/^[A-Za-z0-9_-]{8,128}$/', $s)) vslErr(422, 'BAD_INPUT', 'Ключи: латиница и цифры без пробелов — как в кабинете Манго (Интеграции → API коннектор)');
        if (hash_equals($k, $s)) vslErr(422, 'BAD_INPUT', 'Код АТС и ключ подписи совпадают — похоже, вставлено одно и то же');
    }
    $pdo = null; $started = false; $failure = null;
    try {
        // Resolve the existing master key before nonce constants or any database write.
        // No generation, rotation, mode or feature changes occur here.
        if (!$clear) vsTelKey();
        $pdo = vsTelDb();
        if ($pdo->inTransaction()) throw new RuntimeException('KEYS_TRANSACTION_ACTIVE');
        if (!$pdo->beginTransaction()) throw new RuntimeException('KEYS_TRANSACTION_START');
        $started = true;
        if ($clear) {
            $pdo->prepare('DELETE FROM vs_tel_conf WHERE k IN (?, ?)')->execute([$n1, $n2]);
            $m = ['', ''];
        } else {
            if ($reuseWork) {
                // Lock/read only the work pair. Explicit names avoid test-mode remapping in vsTelSecret().
                $workQuery = $pdo->prepare('SELECT k, enc FROM vs_tel_conf WHERE k IN (?, ?) FOR UPDATE');
                if (!$workQuery || !$workQuery->execute(['mango.api_key', 'mango.api_salt'])) throw new RuntimeException('WORK_KEYS_READ_FAILED');
                foreach ($workQuery->fetchAll(PDO::FETCH_ASSOC) as $row) {
                    $name = (string)($row['k'] ?? '');
                    if (in_array($name, ['mango.api_key', 'mango.api_salt'], true) && is_string($row['enc'] ?? null) && $row['enc'] !== '') $workBlobs[$name] = $row['enc'];
                }
                if (count($workBlobs) !== 2) throw new RuntimeException('WORK_KEYS_UNAVAILABLE');
                $k = vsTelDec('mango.api_key', $workBlobs['mango.api_key']) ?? '';
                $s = vsTelDec('mango.api_salt', $workBlobs['mango.api_salt']) ?? '';
                unset($workBlobs, $workQuery, $row);
                if (!preg_match('/^[A-Za-z0-9_-]{8,128}$/', $k) || !preg_match('/^[A-Za-z0-9_-]{8,128}$/', $s) || hash_equals($k, $s)) throw new RuntimeException('WORK_KEYS_UNAVAILABLE');
            }
            // vsTelDb() uses the same db() PDO singleton; each target name gets its own authenticated ciphertext.
            $m = [vsTelSaveSecret($n1, $k, $A['id']), vsTelSaveSecret($n2, $s, $A['id'])];
        }
        // A new pair must never retain a successful check for the preceding pair.
        vsTelSet('test.last', ['ok' => false, 'at' => time()], $A['id']);
        if (!$pdo->commit()) throw new RuntimeException('KEYS_TRANSACTION_COMMIT');
        $started = false;
    } catch (Throwable $e) {
        $reason = 'UNEXPECTED';
        if ($e instanceof PDOException) {
            $reason = 'STORAGE';
            $state = (string)$e->getCode();
            if (preg_match('/^[A-Z0-9]{5}$/', $state)) $reason .= ' SQLSTATE=' . $state;
            if (isset($e->errorInfo[1]) && is_numeric($e->errorInfo[1])) $reason .= ' DRIVER=' . (int)$e->errorInfo[1];
        } elseif ($reuseWork && $e instanceof SodiumException) {
            $reason = 'WORK_KEYS_UNAVAILABLE';
        } elseif ($e instanceof RuntimeException && in_array($e->getMessage(), ['NO_SODIUM', 'KEY_FILE_PLACE', 'NO_KEY', 'KEYS_TRANSACTION_ACTIVE', 'KEYS_TRANSACTION_START', 'KEYS_TRANSACTION_COMMIT', 'WORK_KEYS_READ_FAILED', 'WORK_KEYS_UNAVAILABLE'], true)) {
            $reason = $e->getMessage();
        }
        error_log('dash59 mango keys: ' . get_class($e) . ' ' . $reason);
        if (in_array($reason, ['NO_SODIUM', 'KEY_FILE_PLACE', 'NO_KEY'], true)) {
            $failure = [503, 'NO_KEY', 'Не готово серверное шифрование ключей Манго — проверьте Sodium и существующий общий ключ'];
        } elseif ($reason === 'WORK_KEYS_UNAVAILABLE') {
            $failure = [409, 'WORK_KEYS_UNAVAILABLE', 'Сохранённая рабочая пара недоступна или некорректна. Проверьте рабочие ключи Манго.'];
        } else {
            $failure = [503, 'KEYS_STORAGE_FAILED', 'Не удалось сохранить ключи Манго. Проверьте состояние хранилища перед повтором'];
        }
        if ($started && $pdo instanceof PDO && $pdo->inTransaction()) {
            try { if (!$pdo->rollBack()) throw new RuntimeException('KEYS_ROLLBACK_FAILED'); }
            catch (Throwable $rollbackError) {
                error_log('dash59 mango keys rollback: ' . get_class($rollbackError));
                $failure = [503, 'KEYS_STORAGE_UNCERTAIN', 'Не удалось подтвердить откат сохранения. Требуется проверка состояния хранилища'];
            }
        }
    } finally {
        if (function_exists('sodium_memzero')) { sodium_memzero($k); sodium_memzero($s); }
        unset($workBlobs, $workQuery, $row);
        // Remove any cached first write after a rollback, or refresh the committed pair.
        vsTelConf(true);
    }
    // vslErr exits; keep it outside catch so cleanup above always runs.
    if ($failure !== null) vslErr($failure[0], $failure[1], $failure[2]);
    $what = 'Ключи Манго (' . ($set === 'work' ? 'рабочие' : 'тестовые') . '): ' . ($clear ? 'удалены' : ($reuseWork ? 'подготовлены для теста из рабочей пары, ' : 'заменены, ') . $m[0]);
    vsTelAudit($A['id'], 'keys_saved', $what); vsdLog($A, 'phone_mango_keys', $set);
    vsdOA($A, 'contact', 'change', $what, null, null, true); vsdAlarm($A, $what);
    return ['ok' => true, 'masks' => ['key' => $m[0] ?: null, 'salt' => $m[1] ?: null]];
}
/**
 * One owner-approved test SMS. The nonce survives the normal confirmation retry
 * and is consumed before the provider call, including an uncertain outcome.
 */
function vsdpMangoSmsTest(array $A, array $in): array {
    if (!vsdpMangoCan($A)['edit']) vslErr(403, 'FORBIDDEN', 'Тестовую SMS отправляет только Владелец');
    if (array_diff(array_keys($in), ['phone', 'nonce']) || !is_string($in['phone'] ?? null) || strlen($in['phone']) > 32
        || !is_string($in['nonce'] ?? null) || !preg_match('/^[a-f0-9]{32}$/D', $in['nonce']))
        vslErr(422, 'BAD_INPUT', 'Выберите сохранённый тестовый номер');
    foreach (['vsTelConf', 'vsTelMode', 'vsTelModeAllows', 'vsTelReady', 'vsTelGet', 'vsTelBudget', 'vsTelBudgetOk', 'vsSmsSend'] as $fn)
        if (!function_exists($fn)) vslErr(409, 'NO_TEL', 'Пакет телефонии недоступен');
    $phone = PhoneUtil::normalize($in['phone']);
    if ($phone === null) vslErr(422, 'BAD_PHONE', 'Выберите корректный тестовый номер');
    $failure = null;
    try {
        vsTelConf(true);
        if (vsTelMode() !== 'test') $failure = [409, 'SMS_TEST_MODE', 'Для проверки сохраните режим «Тест»'];
        elseif (!vsTelModeAllows($phone)) $failure = [403, 'SMS_TEST_NUMBER', 'Этот номер отсутствует в сохранённом списке тестовых номеров'];
        elseif (!vsdpFlagOn('telephony.sms_codes')) $failure = [409, 'SMS_TEST_OFF', 'Сначала сохраните включённый переключатель «Коды подтверждения в SMS»'];
        elseif (!preg_match('/^[0-9]{1,6}$/D', (string)vsTelGet('mango.extension', ''))) $failure = [409, 'NO_EXTENSION', 'Сначала сохраните внутренний номер сотрудника «Сайт»'];
        elseif (!vsTelReady()) $failure = [409, 'SMS_TEST_NOT_READY', 'Сначала успешно выполните «Проверить подключение»'];
        else {
            // The native bool helper fails open on a read error; read the budget
            // first and reject an unknown value for this paid manual action.
            $budget = vsTelBudget();
            if (!isset($budget['sms_pct'], $budget['month_pct']) || !is_int($budget['sms_pct']) || !is_int($budget['month_pct'])
                || $budget['sms_pct'] < 0 || $budget['month_pct'] < 0)
                $failure = [503, 'SMS_TEST_BUDGET_UNKNOWN', 'Не удалось проверить лимиты расходов. Проверка остановлена'];
            elseif ($budget['sms_pct'] >= 100 || $budget['month_pct'] >= 100 || !vsTelBudgetOk('sms'))
                $failure = [409, 'SMS_TEST_BUDGET_LIMIT', 'Достигнут лимит расходов на связь'];
        }
    } catch (Throwable $e) {
        error_log('[dash-phone] sms_test_check: ' . get_class($e));
        $failure = [503, 'SMS_TEST_CHECK_FAILED', 'Не удалось проверить готовность SMS. Проверка остановлена'];
    }
    if ($failure !== null) vslErr($failure[0], $failure[1], $failure[2]);
    vsdConfirm($A, 'Манго: одна тестовая SMS'); // the normal settings guard, including setup mode
    if (session_status() !== PHP_SESSION_ACTIVE) vslErr(409, 'SMS_TEST_SESSION', 'Сессия проверки недоступна. Обновите страницу');
    $nonce = $in['nonce'];
    if (!isset($_SESSION['vsdp_mango_sms_once'])) $_SESSION['vsdp_mango_sms_once'] = [];
    if (!is_array($_SESSION['vsdp_mango_sms_once'])) vslErr(503, 'SMS_TEST_SESSION', 'Не удалось проверить состояние попытки');
    if (isset($_SESSION['vsdp_mango_sms_once'][$nonce]))
        vslErr(409, 'SMS_TEST_USED', 'Эта попытка уже была запущена. Проверьте получение SMS и журнал; повторная отправка этой попытки заблокирована');
    $_SESSION['vsdp_mango_sms_once'][$nonce] = true;
    // Persist while the native PHP session lock is held. Never remove a nonce
    // after a rate error, provider error, timeout, or a later logging failure.
    if (session_write_close() !== true)
        vslErr(503, 'SMS_TEST_RESERVE_FAILED', 'Не удалось подтвердить состояние попытки. Проверка остановлена');
    vslRate('phone_mango_sms_test', (int)$A['id'], 1, 600);
    $accepted = false;
    try {
        $accepted = vsSmsSend($phone, 'ВикСейл: проверка SMS. Сообщение отправлено из тестового режима.', 'test');
    } catch (Throwable $e) {
        // The provider may already have accepted the SMS before a log write failed.
        error_log('[dash-phone] sms_test_send: ' . get_class($e));
    }
    $status = $accepted ? 'accepted' : 'unknown';
    $masked = vsdpPretty(vsdpMask11(PhoneUtil::to11($phone)));
    try {
        vsTelAudit((int)$A['id'], 'sms_test', 'Тестовая SMS: ' . $masked . '; ' . $status . '; доставка не подтверждена');
        vsdLog($A, 'phone_mango_sms_test', $masked . ' ' . $status);
    } catch (Throwable $e) { error_log('[dash-phone] sms_test_audit: ' . get_class($e)); }
    return ['accepted' => $accepted, 'delivery_confirmed' => false, 'attempted' => true,
        'message' => $accepted ? 'Манго принял запрос на одну тестовую SMS. Доставка ещё не подтверждена.'
            : 'Отправку подтвердить не удалось. SMS могла быть принята Манго; проверьте получение и журнал. Повторная попытка сейчас заблокирована.'];
}


function vsdpMangoTest(array $A): array {
    if (!vsdpMangoCan($A)['check']) vslErr(403, 'FORBIDDEN', 'Недостаточно прав');
    if (!function_exists('vsTelTest')) vslErr(409, 'NO_TEL', 'Пакет 58 не установлен');
    vslRate('phone_test', $A['id'], 6, 600);
    if (vsTelMode() === 'off') return ['ok' => false, 'steps' => [['g' => 1, 't' => 'Режим', 'ok' => false, 'x' => 'Сейчас «не подключено» — в шаге 5 выберите «тест» или «работает» и нажмите «Применить режим»']], 'status' => vsTelStatus()];
    $t = vsTelTest($A['id']);
    $G = ['Ключи API' => 1, 'Подпись и доступ' => 1, 'Номера АТС' => 2, 'Телефон поддержки' => 2, 'Номер подтверждения' => 2, 'Подменные номера' => 2];
    $steps = array_map(fn($x) => ['g' => $G[$x['t']] ?? 1, 't' => $x['t'], 'ok' => (bool)$x['ok'], 'warn' => !empty($x['warn']), 'x' => (string)($x['x'] ?? '')], $t['steps']);
    $accessOk = (bool)array_filter($steps, fn($x) => $x['t'] === 'Подпись и доступ' && $x['ok']);
    /* шаг 2 — куда Манго ведёт 653-95-47: схема на номере (incominglines) и есть ли наши номера у сотрудников АТС (config/users/request, только чтение) */
    $fw = array_values(array_filter((array)vsTelGet('support.forward', []), 'is_array'));
    if ($accessOk && class_exists('VsMango')) {
        $sup = vsTelSupportNumber(); $sch = null;
        $l = VsMango::call('incominglines', []); foreach ((array)($l['data']['lines'] ?? []) as $x) if (is_array($x) && PhoneUtil::to11((string)($x['number'] ?? '')) === $sup) $sch = (string)($x['schema_name'] ?? '');
        $lines = []; foreach ((array)($l['data']['lines'] ?? []) as $x) if (is_array($x)) $lines[PhoneUtil::to11((string)($x['number'] ?? ''))] = true;
        foreach (['mango.fwd_line' => 'Номер для переадресации', 'mango.sms_number' => 'Номер для SMS'] as $ck => $ct) {
            $n = PhoneUtil::to11((string)vsTelGet($ck, ''));
            $steps[] = $n === '' ? ['g' => 2, 't' => $ct, 'ok' => true, 'warn' => true, 'x' => 'Пока не вписан — впишите, когда Манго выдаст']
                                 : ['g' => 2, 't' => $ct, 'ok' => isset($lines[$n]) || !$l['ok'], 'warn' => !$l['ok'], 'x' => !$l['ok'] ? 'Манго не отдал список номеров — сверьте в кабинете («Номера»)' : (isset($lines[$n]) ? 'Есть в АТС' : 'Нет среди номеров вашей АТС — проверьте цифры')];
        }
        if ($sch !== null) $steps[] = ['g' => 2, 't' => 'Номер сайта (поддержка)', 'ok' => true, 'warn' => false, 'x' => 'На номере 499 653-95-47 в Манго стоит схема «' . vslText($sch, 60) . '»'];
        if ($fw) {
            $u = VsMango::call('config/users/request', []); $have = []; $ext = [];
            foreach ((array)($u['data']['users'] ?? []) as $usr) {
                if (!is_array($usr)) continue; $tel = (array)($usr['telephony'] ?? []); if (!empty($tel['extension'])) $ext[(string)$tel['extension']] = true;
                foreach ((array)($tel['numbers'] ?? []) as $n) if (is_array($n) && ($n['status'] ?? 'on') === 'on' && ($n['protocol'] ?? 'tel') === 'tel') $have[PhoneUtil::to11((string)($n['number_normalized'] ?? $n['number'] ?? ''))] = true;
            }
            if (!$u['ok']) $steps[] = ['g' => 3, 't' => 'Куда переводятся разговоры', 'ok' => true, 'warn' => true, 'x' => 'Манго не отдал список сотрудников — сверьте вручную в кабинете Манго («Сотрудники»)'];
            else foreach ($fw as $i => $r) {
                $k = $r['kind'] ?? 'mobile'; $n = (string)($r['num'] ?? ''); $nm = ($i + 1) . '-й номер' . (!empty($r['who']) ? ' (' . vslText((string)$r['who'], 40) . ')' : '');
                if ($k === 'group') { $steps[] = ['g' => 3, 't' => $nm, 'ok' => true, 'warn' => true, 'x' => 'Группа — состав группы сверьте в кабинете Манго («Группы»)']; continue; }
                $ok = $k === 'staff' ? isset($ext[$n]) : isset($have[$n]);
                $steps[] = ['g' => 3, 't' => $nm, 'ok' => $ok, 'warn' => false, 'x' => $ok ? 'Есть у сотрудника в Манго — звонки могут на него идти' : 'В Манго ни у одного сотрудника нет этого номера: «Сотрудники» → карточка → номера телефонов → добавить'];
            }
        } else $steps[] = ['g' => 3, 't' => 'Куда переводятся разговоры', 'ok' => true, 'warn' => true, 'x' => 'Памятка пуста. Разговоры идут так, как настроено в кабинете Манго'];
    }
    /* шаг 4 — SMS */
    if (vsdpFlagOn('telephony.sms_codes')) { $e = trim((string)vsTelGet('mango.extension', '')); $sn = (string)vsTelGet('mango.sms_sender', '');
        $steps[] = ['g' => 4, 't' => 'SMS', 'ok' => $e !== '', 'warn' => false, 'x' => $e !== '' ? 'Включены, отправитель: ' . ($sn !== '' ? $sn : 'подпись Манго по умолчанию') : 'Включены, но нет сотрудника «Сайт» (шаг 2 → «Дополнительно») — SMS не уйдут']; }
    else $steps[] = ['g' => 4, 't' => 'SMS', 'ok' => true, 'warn' => true, 'x' => 'Выключены — запасного способа нет, только звонок или e-mail'];
    $ok = (bool)$t['ok'] && !in_array(false, array_column($steps, 'ok'), true);
    vsTelSet('test.last', ['ok' => $ok, 'at' => time(), 'steps' => $steps], $A['id']);       // в шагах — только маски и названия, без полных номеров
    vsdLog($A, 'phone_mango_test', $ok ? 'ok' : 'fail');
    return ['ok' => $ok, 'at' => vslMsk(gmdate('Y-m-d H:i:s'), 'Y-m-d H:i'), 'steps' => $steps, 'status' => vsTelStatus()];
}

/* ---------- карточка записи ---------- */
function vsdpNotes(string $kind, string $ref): array {
    return array_map(fn($r) => ['at' => vsdMsk($r['created_at']), 'who' => vsdpAdminName((int)$r['admin_id']), 'text' => (string)$r['text']], vsdRows('SELECT * FROM vs_phone_notes WHERE kind = :k AND ref = :r ORDER BY id DESC LIMIT 50', ['k' => $kind, 'r' => $ref]));
}
function vsdpRecord(array $A, string $kind, string $ref): array {
    $M = ['incoming' => 'Входящий звонок', 'voice' => 'Звонок-код', 'sms' => 'SMS']; $P = ['register' => 'Регистрация', 'login' => 'Вход', 'confirm' => 'Подтверждение в профиле'];
    $RS = ['ok' => ['on', 'подтверждён'], 'fail' => ['bad', 'не подтверждён'], 'locked' => ['broken', 'номер заблокирован'], 'expired' => ['off', 'истёк срок'], 'wait' => ['wait', 'ждёт ввода']];
    if ($kind === 'attempt' && preg_match('/^[vc]\d{1,18}$/', $ref)) {
        $r = vsdpRows('SELECT a.*, m.phone_mask pmask, m.prefix5 pfx FROM (' . VSDP_ATT_SQL . ') a LEFT JOIN vs_phone_masks m ON m.phone_hash = a.ph WHERE a.rid = :rid', ['from' => '2000-01-01 00:00:00', 'rid' => $ref])[0] ?? vslErr(404, 'NOT_FOUND', 'Запись не найдена');
        $res = VSDP_ST_MAP[$r['st']] ?? 'wait'; $uid = (int)$r['uid'];
        $blk = vsdOne('SELECT id FROM vs_phone_blocks WHERE phone_hash = :h AND unblocked_at IS NULL AND (until_at IS NULL OR until_at > UTC_TIMESTAMP()) LIMIT 1', ['h' => $r['ph']]);
        $conf = vsdOne('SELECT id FROM vs_phone_conflicts WHERE phone_hash = :h ORDER BY id DESC LIMIT 1', ['h' => $r['ph']]);
        [$many, $sub] = vsdpGuardSets(gmdate('Y-m-d H:i:s', strtotime($r['at'] . ' UTC') - 86400)); $fl = vsdpFlags($r + ['blocked' => $blk, 'conflict' => $conf && $res !== 'ok'], $many, $sub, vsdpPrefixes());
        $hour = (int)vsdpOne('SELECT COUNT(*) FROM (' . VSDP_ATT_SQL . ') a WHERE a.ph = :h AND a.at <= :at', ['from' => gmdate('Y-m-d H:i:s', strtotime($r['at'] . ' UTC') - 3600), 'h' => $r['ph'], 'at' => $r['at']]);
        $FT = ['many' => 'много попыток на номер за час', 'subnet' => 'много разных номеров из одной сети', 'virtual' => 'номер из диапазона виртуальных', 'blocked' => 'номер в блок-листе', 'conflict' => 'номер уже подтверждён в другом профиле'];
        $acts = ['note', $blk ? 'unblock' : 'block']; if ($uid) $acts[] = 'reverify'; if ($res === 'locked') $acts[] = 'unlock';
        $hist = array_map(fn($x) => ['at' => vsdMsk($x['at']), 't' => ($M[$x['method']] ?? '') . ' — ' . mb_strtolower($P[$x['purpose']] ?? 'подтверждение'), 'st' => (VSDP_ST_MAP[$x['st']] ?? 'wait') === 'ok' ? ['on', 'успех'] : ['bad', 'неудача']],
            vsdpRows('SELECT a.* FROM (' . VSDP_ATT_SQL . ') a WHERE a.ph = :h ORDER BY a.at DESC LIMIT 10', ['from' => gmdate('Y-m-d H:i:s', time() - 90 * 86400), 'h' => $r['ph']]));
        $links = $uid ? [['t' => 'Профиль пользователя', 'sub' => vsdNameMask($uid) . ' · ID ' . $uid, 'screen' => 'users', 'opt' => ['q' => (string)$uid]], ['t' => 'Объявления пользователя', 'sub' => 'все статусы', 'screen' => 'ads', 'opt' => ['uid' => $uid]], ['t' => 'Переписка пользователя', 'sub' => 'последние диалоги', 'screen' => 'messages']] : [];
        if ($conf) $links[] = ['t' => 'Спор за этот номер', 'sub' => 'один номер — один профиль', 'rec' => ['kind' => 'conflict', 'id' => (string)$conf], 'btn' => 'Открыть спор'];
        return ['id' => $ref, 'uid' => $uid, 'user' => $uid ? vsdNameMask($uid) : 'Гость', 'phone' => vsdpPretty($r['pmask']), 'block_id' => $blk ? (int)$blk : null, 'st' => $RS[$res],
            'alert' => $fl ? ['wait', 'Признаки: ' . implode('; ', array_map(fn($f) => $FT[$f], $fl))] : null,
            'facts' => [['Когда', vsdMsk($r['at'])], ['Номер', vsdpPretty($r['pmask'])], ['Пользователь', $uid ? vsdNameMask($uid) . ' · ID ' . $uid : 'гость (регистрация)'], ['Для чего', $P[$r['purpose']] ?? 'Подтверждение'], ['Способ', $M[$r['method']] ?? '—'],
                ['Результат', $RS[$res][1]], ['Причина', vsdpReason($res, (int)$r['tries'], in_array('conflict', $fl, true)) ?: '—'], ['Сеть', $r['iph'] ? 'отпечаток ' . substr((string)$r['iph'], 0, 6) . '… (адрес не хранится)' : '—'], ['Попыток на номер за час', (string)$hour]],
            'links' => $links, 'history' => $hist, 'notes' => vsdpNotes('attempt', $ref), 'actions' => $acts];
    }
    if ($kind === 'call' && preg_match('/^k\d{1,18}$/', $ref)) {
        $c = vsdRows('SELECT * FROM vs_call_log WHERE id = :id', ['id' => (int)substr($ref, 1)])[0] ?? vslErr(404, 'NOT_FOUND', 'Запись не найдена');
        $q = vsdRows('SELECT * FROM vs_phone_call_complaints WHERE call_id = :id ORDER BY id DESC LIMIT 1', ['id' => (int)$c['id']])[0] ?? null;
        $RT = ['talked' => ['on', 'состоялся'], 'routed' => ['on', 'соединили'], 'missed' => ['wait', 'пропущен'], 'no_session' => ['off', 'не дозвонились'], 'failed' => ['bad', 'ошибка связи']][$c['result']] ?? ['off', '—'];
        $b = (int)$c['buyer_user_id']; $s = (int)$c['seller_user_id']; $ad = (int)$c['advert_id']; $acts = ['note', 'block']; if ($q && $q['status'] === 'new') $acts[] = 'complaint';
        return ['id' => $ref, 'uid' => $b, 'user' => vsdNameMask($b), 'phone' => 'номер покупателя (маской)', 'st' => $RT, 'complaint_id' => $q ? (int)$q['id'] : null,
            'alert' => $q ? [$q['status'] === 'new' ? 'bad' : 'wait', 'Жалоба: «' . $q['reason'] . '»' . ($q['status'] === 'new' ? ' — ждёт разбора' : ' — разобрана')] : null,
            'facts' => [['Когда', vsdMsk($c['started_at'])], ['Кто звонил', vsdNameMask($b) . ' · ID ' . $b], ['Кому', vsdNameMask($s) . ' · ID ' . $s], ['Объявление', '№ ' . $ad . ' · ' . mb_substr((string)(vsdOne(VSDP_AD_TITLE, ['id' => $ad]) ?? ''), 0, 80)],
                ['Как соединили', $c['scheme'] === 'virtual' ? 'подменный номер' : 'звонок через сайт: сайт позвонил покупателю, затем продавцу'], ['Длительность', $c['talk_sec'] ? intdiv((int)$c['talk_sec'], 60) . ' мин ' . ((int)$c['talk_sec'] % 60) . ' с' : '—'], ['Исход', $RT[1]], ['Запись разговора', $c['recorded'] ? 'есть (слушает только Владелец)' : 'нет']],
            'links' => [['t' => 'Покупатель', 'sub' => vsdNameMask($b) . ' · ID ' . $b, 'screen' => 'users', 'opt' => ['q' => (string)$b]], ['t' => 'Продавец', 'sub' => vsdNameMask($s) . ' · ID ' . $s, 'screen' => 'users', 'opt' => ['q' => (string)$s]], ['t' => 'Объявление № ' . $ad, 'sub' => 'карточка объявления', 'screen' => 'ads', 'opt' => ['q' => (string)$ad]], ['t' => 'Переписка покупателя и продавца', 'sub' => 'по этому объявлению', 'screen' => 'messages']],
            'history' => array_map(fn($x) => ['at' => vsdMsk($x['started_at']), 't' => 'Звонок по объявлению № ' . (int)$x['advert_id'], 'st' => in_array($x['result'], ['talked', 'routed'], true) ? ['on', 'состоялся'] : ['off', 'не состоялся']], vsdRows('SELECT * FROM vs_call_log WHERE buyer_user_id = :b AND id <> :id ORDER BY id DESC LIMIT 10', ['b' => $b, 'id' => (int)$c['id']])),
            'notes' => vsdpNotes('call', $ref), 'actions' => $acts];
    }
    if ($kind === 'conflict' && ctype_digit($ref)) {
        $k = vsdRows('SELECT * FROM vs_phone_conflicts WHERE id = :id', ['id' => (int)$ref])[0] ?? vslErr(404, 'NOT_FOUND', 'Запись не найдена');
        $o = (int)$k['owner_uid']; $c = (int)$k['claimant_uid']; $D = ['keep' => 'номер остался у владельца', 'move' => 'номер передан новому профилю', 'block' => 'номер заблокирован'];
        return ['id' => (int)$k['id'], 'uid' => $c, 'user' => vsdNameMask($c), 'phone' => vsdpPretty($k['phone_mask']), 'owner' => vsdNameMask($o), 'claimant' => vsdNameMask($c), 'st' => $k['status'] === 'new' ? ['wait', 'ждёт разбора'] : ['on', $D[$k['decision']] ?? 'разобран'],
            'alert' => $k['status'] === 'new' ? ['wait', 'Номер уже подтверждён в профиле ' . vsdNameMask($o) . '. ' . vsdNameMask($c) . ' подтвердил его (' . ['incoming' => 'входящим звонком', 'voice' => 'звонком-кодом', 'sms' => 'кодом из SMS'][$k['method']] . ') — сайт отказал и создал спор.'] : null,
            'facts' => [['Когда', vsdMsk($k['created_at'])], ['Номер', vsdpPretty($k['phone_mask'])], ['Сейчас у', vsdNameMask($o) . ' · ID ' . $o], ['Хочет подтвердить', vsdNameMask($c) . ' · ID ' . $c], ['Решение', $D[$k['decision']] ?? 'ещё нет'], ['Почему', $k['reason'] ?: '—']],
            'links' => [['t' => 'Профиль владельца', 'sub' => vsdNameMask($o) . ' · ID ' . $o, 'screen' => 'users', 'opt' => ['q' => (string)$o]], ['t' => 'Профиль заявителя', 'sub' => vsdNameMask($c) . ' · ID ' . $c, 'screen' => 'users', 'opt' => ['q' => (string)$c]], ['t' => 'Обращения в поддержку', 'sub' => 'помощь и обращения', 'screen' => 'help']],
            'history' => array_map(fn($x) => ['at' => vsdMsk($x['created_at']), 't' => 'Спор: ' . vsdNameMask((int)$x['claimant_uid']), 'st' => $x['status'] === 'new' ? ['wait', 'ждёт'] : ['on', $D[$x['decision']] ?? 'разобран']], vsdRows('SELECT * FROM vs_phone_conflicts WHERE phone_hash = :h AND id <> :id ORDER BY id DESC LIMIT 10', ['h' => $k['phone_hash'], 'id' => (int)$k['id']])),
            'notes' => vsdpNotes('conflict', $ref), 'actions' => $k['status'] === 'new' ? ['resolve', 'note', 'block'] : ['note']];
    }
    vslErr(404, 'NOT_FOUND', 'Запись не найдена');
}
function vsdpNote(array $A, string $kind, string $ref, string $text): void {
    if (!in_array($kind, ['attempt', 'call', 'conflict'], true) || !preg_match('/^[a-z]?\d{1,18}$/', $ref)) vslErr(422, 'BAD_REF');
    $t = mb_substr(vsdpClean($text), 0, 500); if (mb_strlen($t) < 2) vslErr(422, 'EMPTY', 'Напишите заметку');
    vsdDb()->prepare('INSERT INTO vs_phone_notes (kind, ref, admin_id, text, created_at) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())')->execute([$kind, $ref, $A['id'], $t]); vsdLog($A, 'phone_note', $kind . ':' . $ref);
}
function vsdpUserMsg(int $uid, string $title, string $text): bool {                            // АДАПТЕР: уведомление в кабинет (пакет 09) от «ВикСейл Поддержка»
    try { if (function_exists('vslNotifyUser')) return (bool)vslNotifyUser($uid, 'support', $title, vsdpClean($text), '/account/profile/#phone'); } catch (Throwable $e) { error_log('dash59 user msg: ' . get_class($e)); }
    return false;
}
function vsdpUnlock(array $A, string $ref): void {
    if (!preg_match('/^v\d{1,18}$/', $ref)) vslErr(409, 'NOT_LOCKABLE', 'Снять можно только блок за неверные коды');
    $ph = vsdOne('SELECT phone_hash FROM vs_phone_verifications WHERE id = :id', ['id' => (int)substr($ref, 1)]) ?? vslErr(404, 'NOT_FOUND');
    vsdDb()->prepare("UPDATE vs_phone_verifications SET status = 'failed' WHERE phone_hash = ? AND status = 'locked' AND created_at >= UTC_TIMESTAMP() - INTERVAL 1 DAY")->execute([$ph]);
    vsdLog($A, 'phone_unlock', $ref); vsdOA($A, 'contact', 'change', 'Снят блок за неверные коды: ' . $ref);
}
function vsdpReverify(array $A, int $uid, string $reason): void {
    $reason = mb_substr(vsdpClean($reason), 0, 200); if (mb_strlen($reason) < 5) vslErr(422, 'REASON', 'Напишите причину');
    if ($uid < 1) vslErr(422, 'NO_USER'); vsdDb()->prepare(VSDP_REVERIFY)->execute(['uid' => $uid]);
    vsdpUserMsg($uid, 'Подтвердите номер телефона ещё раз', $reason); vsdLog($A, 'phone_reverify', 'uid ' . $uid); vsdOA($A, 'contact', 'change', 'Повторное подтверждение номера: ID ' . $uid);
}
/** CSV для Excel: UTF-8 с BOM, «;», защита от формул. */
function vsdpCsv(string $name, array $head, array $rows): void {
    header('Content-Type: text/csv; charset=utf-8'); header('Content-Disposition: attachment; filename="' . rawurlencode($name) . '.csv"; filename*=UTF-8\'\'' . rawurlencode($name) . '.csv');
    $c = fn($v) => '"' . str_replace('"', '""', preg_match('/^[=+\-@\t\r]/', (string)$v) ? "'" . $v : (string)$v) . '"';
    echo "\xEF\xBB\xBF" . implode(';', array_map($c, $head)) . "\r\n"; foreach ($rows as $r) echo implode(';', array_map($c, $r)) . "\r\n"; exit;
}
/** Сроки хранения своих таблиц (раз в сутки из cron). */
function vsdpRetention(): void {
    foreach (['DELETE FROM vs_phone_masks WHERE last_at < UTC_TIMESTAMP() - INTERVAL 1 YEAR LIMIT 5000', 'DELETE FROM vs_phone_watch_log WHERE created_at < UTC_TIMESTAMP() - INTERVAL 1 YEAR LIMIT 5000',
              'DELETE FROM vs_phone_notes WHERE created_at < UTC_TIMESTAMP() - INTERVAL 3 YEAR LIMIT 5000', "DELETE FROM vs_phone_conflicts WHERE status = 'done' AND resolved_at < UTC_TIMESTAMP() - INTERVAL 3 YEAR LIMIT 5000",
              "DELETE FROM vs_phone_call_complaints WHERE status = 'done' AND done_at < UTC_TIMESTAMP() - INTERVAL 3 YEAR LIMIT 5000", 'DELETE FROM vs_phone_blocks WHERE unblocked_at < UTC_TIMESTAMP() - INTERVAL 3 YEAR LIMIT 5000'] as $q)
        try { vsdDb()->exec($q); } catch (Throwable $e) { error_log('dash59 phone retention: ' . get_class($e)); }
}
