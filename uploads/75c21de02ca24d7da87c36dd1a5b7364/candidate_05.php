<?php
/**
 * ВикСейл — пакет 64. ОБРАБОТКА ЗАЯВОК И БОТЫ (v1.1, 17.10.2026).
 *  vs64Process($id)  — расшифровать в память, распознать, сверить (бот owner_ocr; без распознавания — сразу модератору);
 *  vs64Decide(...)   — решение (бот или модератор): значок, база авто, перенос дела в зашифрованное хранилище;
 *  боты: owner_ocr, owner_purge (+full), owner_bank_fetch, owner_bank_match, owner_watch, owner_report, owner_vault_backup.
 */
declare(strict_types=1);
require_once __DIR__ . '/VsOwnerCore.php';
require_once __DIR__ . '/VsOwnerVault.php';
require_once __DIR__ . '/VsOwnerDocs.php';
require_once __DIR__ . '/VsOwnerBank.php';
if (!function_exists('vs64Process')) {

function vs64Check(int $id): ?array { $r = vs64Q('SELECT * FROM vs_owner64_checks WHERE id = ?', [$id])->fetch(PDO::FETCH_ASSOC); return $r ?: null; }
function vs64Files(array $c): array { return json_decode((string)$c['files_json'], true) ?: []; }

function vs64Process(int $id): string {
    $c = vs64Check($id); if (!$c || !in_array($c['status'], ['queued', 'ocr'], true)) return 'skip';
    $uid = (int)$c['user_id']; $kind = (string)$c['kind'];
    $user = vs64UserFacts($uid);
    // Missing private FIO is a deferred input requirement, not an OCR mismatch or rejection.
    if (empty($user['has_surname'])) return 'profile_incomplete';
    $ad = $c['ad_id'] ? vs64AdFacts((int)$c['ad_id']) : null;
    if ($ad && $ad['user_id'] !== $uid) $ad = null;
    $files = vs64Files($c); $t0 = microtime(true); $prov = '';
    $slot = fn(string $s) => array_values(array_filter($files, fn($f) => $f['slot'] === $s))[0] ?? null;
    try {
        $F = null; $sig = 'none';
        if ($kind === 'realty' && ($xml = $slot('xml')) && vs64Flag('egrn_xml')) {
            $xb = vs64Unseal((string)$xml['path']); $F = vs64ParseEgrnXml($xb); $prov = 'xml';
            if ($sg = $slot('sig')) $sig = vs64SigVerify($xb, vs64Unseal((string)$sg['path']));
            unset($xb);
        } elseif (vs64Flag('ocr') && vs64OcrOrder()) {
            $text = ''; $ent = [];
            if ($c['status'] === 'ocr' && $c['ocr_op']) { $r = vs64OcrFetch((string)$c['ocr_op']); if ($r === null) return 'wait'; $text = $r['text']; $prov = 'yandex'; }
            else foreach ($files as $f) {
                if (!in_array($f['slot'], ['main', 'side2'], true)) continue;
                $model = $kind === 'auto' && $c['doc_type'] === 'sts' ? ($f['slot'] === 'main' ? 'vehicle-registration-front' : 'vehicle-registration-back') : 'page';
                $b = vs64Unseal((string)$f['path']);
                $r = vs64Ocr($b, (string)$f['type'], $model, $f['type'] === 'pdf' && ($f['pages'] ?? 1) > 1);
                if ($r['op'] !== '') { vs64Q("UPDATE vs_owner64_checks SET status = 'ocr', ocr_op = ?, updated_at = UTC_TIMESTAMP() WHERE id = ?", [$r['op'], $id]); return 'wait'; }
                if ($model !== 'page' && !$r['entities'] && trim($r['text']) === '') $r = vs64Ocr($b, (string)$f['type'], 'page');
                unset($b); $prov = $r['provider'] ?? $prov;
                $text .= $r['text'] . "\n"; $ent += $r['entities'];
            }
            $F = $kind === 'realty' ? vs64ParseEgrn($text) : vs64ParseVehicle($text, $ent);
            unset($text, $ent);                                                          // полный текст дальше не живёт
        } else {
            if ($ad) {
                // This is a new pending review, never a migration of an approved badge's historical fingerprint.
                $print = vs64AdPrint($ad);
                if (preg_match('/\An1:[a-f0-9]{64}\z/D', $print) !== 1) return 'wait';
                $saved = vs64Q("UPDATE vs_owner64_checks SET status = 'review', ocr_provider = 'manual', reason_code = 'manual', fields_pub = JSON_SET(COALESCE(fields_pub, JSON_OBJECT()), '$.ad_print', ?), updated_at = UTC_TIMESTAMP() WHERE id = ? AND status IN ('queued','ocr')", [$print, $id]);
                return $saved->rowCount() === 1 ? 'manual' : 'skip';
            }
            vs64Q("UPDATE vs_owner64_checks SET status = 'review', ocr_provider = 'manual', reason_code = 'manual', updated_at = UTC_TIMESTAMP() WHERE id = ?", [$id]);
            return 'manual';
        }
        $M = vs64Match($kind, $F, $user, $ad, $id, $uid);
        if ($sig === 'bad') { $M['flags'][] = 'sig_bad'; $M['decision'] = 'review'; $M['reason'] = 'suspect'; }
        $pd = $kind === 'realty' ? ['holders' => $F['holders'] ?? [], 'address' => $F['address'] ?? '', 'cad' => $F['cad'] ?? ''] : ['owner' => $F['owner'] ?? '', 'vin' => $F['vin'] ?? '', 'plate' => $F['plate'] ?? ''];
        $pub = $kind === 'realty' ? ['area' => $F['area'] ?? null, 'date' => $F['date'] ?? null, 'right' => $F['right'] ?? '', 'encumbrance' => !empty($F['more_rights'])]
            : ['make' => $F['make'], 'model' => $F['model'], 'year' => $F['year'], 'color' => $F['color'], 'power_hp' => $F['power_hp'], 'power_kw' => $F['power_kw'], 'engine_cc' => $F['engine_cc'], 'body' => $F['body'], 'category' => $F['category'], 'eco' => $F['eco'], 'mass' => $F['mass'], 'doc_kind' => $F['doc_kind']];
        if ($ad) $pub['ad_print'] = vs64AdPrint($ad);
        $fioSrc = $kind === 'realty' ? (string)(($F['holders'] ?? [])[0] ?? '') : (string)($F['owner'] ?? '');
        vs64Q('UPDATE vs_owner64_checks SET fields_enc = ?, fields_pub = ?, match_json = ?, score = ?, fio_mask = ?, fio_hmac = ?, obj_hmac = ?, obj_mask = ?, ocr_provider = ?, ocr_ms = ?, sig_state = ?, flags_json = ?, ocr_op = NULL, updated_at = UTC_TIMESTAMP() WHERE id = ?',
            [vs64Enc($pd), json_encode($pub, JSON_UNESCAPED_UNICODE), json_encode($M['rows'], JSON_UNESCAPED_UNICODE), $M['score'], vs64FioMask($fioSrc), $fioSrc !== '' ? vs64Hmac('fio', implode(' ', vs64FioParts($fioSrc))) : null,
             $M['obj'] ?? null, $kind === 'realty' ? vs64CadMask((string)($F['cad'] ?? '')) : vs64VinMask((string)($F['vin'] ?? '')), $prov, (int)((microtime(true) - $t0) * 1000), $sig, json_encode(array_values(array_unique($M['flags']))), $id]);
        if (in_array('date_future', $M['flags'], true) || in_array('sig_bad', $M['flags'], true)) vs64Alert('fake_doc', ['kind' => $kind === 'realty' ? 'выписка ЕГРН' : 'документ на авто', 'item' => 'проверка №' . $id]);
        if ($M['decision'] === 'reject') { vs64Decide($id, 'reject', (string)$M['reason'], 0, ''); return 'rejected'; }
        if ($M['decision'] === 'approve' && vs64Flag('auto_approve') && $ad !== null) { vs64Decide($id, 'approve', 'ok', 0, ''); return 'approved'; }
        vs64Q("UPDATE vs_owner64_checks SET status = 'review', reason_code = ?, updated_at = UTC_TIMESTAMP() WHERE id = ?", [$M['decision'] === 'approve' ? 'ready' : (string)$M['reason'], $id]);
        return 'review';
    } catch (VsOwnerFail $e) {
        vs64Q("UPDATE vs_owner64_checks SET status = 'review', ocr_provider = 'manual', reason_code = ?, ocr_op = NULL, updated_at = UTC_TIMESTAMP() WHERE id = ?", [$e->reason === 'BAD_FILE' ? 'unreadable' : 'manual', $id]);
        return 'manual';
    }
}

/** Решение по заявке. approve: значок + база авто; любое решение → дело в хранилище (шифр), рабочая запись — только маска и итог. */
function vs64Decide(int $id, string $decision, string $reason, int $by, string $note): void {
    $c = vs64Check($id); if (!$c || !in_array($c['status'], ['queued', 'ocr', 'review'], true)) throw new VsOwnerFail('BAD_STATUS', 'Заявка уже решена');
    // Проверяем закрытое ФИО до решения, реестра, значка и архива.
    $user = vs64UserFacts((int)$c['user_id']);
    if (!$user['has_surname']) throw new VsOwnerFail('PROFILE_INCOMPLETE', 'Заполните закрытое ФИО в профиле');
    $reason = isset(VS64_REASONS[$reason]) ? $reason : ($decision === 'approve' ? 'ok' : 'unreadable');
    $text = VS64_REASONS[$reason] . ($note !== '' ? ' ' . mb_substr(preg_replace('/\s+/u', ' ', $note) ?? '', 0, 200) : '');
    if ($decision === 'approve') {
        if (!$c['ad_id']) throw new VsOwnerFail('NO_AD', 'Заявка не привязана к объявлению');
        $valid = gmdate('Y-m-d H:i:s', time() + vs64Num($c['kind'] === 'realty' ? 'realty_valid_days' : 'auto_valid_days') * 86400);
        if ($c['kind'] === 'auto') { $pub = json_decode((string)$c['fields_pub'], true) ?: []; $pd = vs64Dec($c['fields_enc']); vs64RegistrySave($pub + ['vin' => $pd['vin'] ?? '', 'plate' => $pd['plate'] ?? ''], (string)($pub['doc_kind'] ?? 'sts')); }
        vs64Q("UPDATE vs_owner64_checks SET status = 'approved', decided_by = ?, decided_at = UTC_TIMESTAMP(), reason_code = 'ok', reason_text = ?, valid_until = ?, purge_at = UTC_TIMESTAMP() + INTERVAL 3 YEAR, updated_at = UTC_TIMESTAMP() WHERE id = ?", [$by, $text, $valid, $id]);
        vs64BadgeSet((int)$c['ad_id'], (string)$c['kind'], $id, $valid);
        vs64Q("UPDATE vs_owner64_checks SET status = 'revoked', reason_code = 'replaced', updated_at = UTC_TIMESTAMP() WHERE ad_id = ? AND id <> ? AND status = 'approved'", [(int)$c['ad_id'], $id]);
    } else {
        $flags = json_decode((string)$c['flags_json'], true) ?: [];
        $hold = $reason === 'suspect' || in_array('date_future', $flags, true) || in_array('sig_bad', $flags, true);
        vs64Q("UPDATE vs_owner64_checks SET status = 'rejected', decided_by = ?, decided_at = UTC_TIMESTAMP(), reason_code = ?, reason_text = ?, hold_until = ?, purge_at = UTC_TIMESTAMP() + INTERVAL 3 YEAR, updated_at = UTC_TIMESTAMP() WHERE id = ?",
            [$by, $reason, $text, $hold ? gmdate('Y-m-d H:i:s', time() + 30 * 86400) : null, $id]);
    }
    try { vs64VaultFromCheck(vs64Check($id) ?? $c); } catch (Throwable $e) { error_log('owner64 vault: ' . get_class($e)); }   // не получилось — бот owner_purge повторит
    if (function_exists('vsNotifyUser')) {
        try { vsNotifyUser((int)$c['user_id'], $decision === 'approve' ? 'Значок «Собственник» выдан' : 'Значок «Собственник» не выдан', $text, '/account/owner/?check=' . $id); } catch (Throwable $e) { error_log('owner64 notify: ' . get_class($e)); }
    }
}
/** Удалить рабочие файлы заявки (без переноса в хранилище) — отзыв, просроченная очередь. */
function vs64PurgeFiles(array $c): int {
    $n = 0; foreach (vs64Files($c) as $f) if (vs64Shred((string)$f['path'])) $n++;
    vs64Q('UPDATE vs_owner64_checks SET files_json = NULL, files_deleted_at = UTC_TIMESTAMP(), fields_enc = NULL WHERE id = ?', [(int)$c['id']]);
    return $n;
}
/** Отзыв согласия: копии документов и полные данные в хранилище стираются, если нет legal_hold (запрос органа/спор/подделка — ст. 9 ч. 2 + ст. 6 ч. 1 п. 2, 7). */
function vs64VaultConsentOff(int $uid): int {
    $n = 0;
    foreach (vs64Q('SELECT v.* FROM vs_owner64_vault v JOIN vs_owner64_checks c ON c.vault_id = v.id WHERE c.user_id = ? AND v.legal_hold = 0', [$uid])->fetchAll(PDO::FETCH_ASSOC) as $v) {
        foreach ((json_decode((string)$v['files_json'], true) ?: []) as $f) vs64Shred((string)$f['path']);
        $P = vs64VDec($v['payload_enc']); unset($P['pd'], $P['profile_fio']); $P['consent_off'] = gmdate('Y-m-d H:i:s');
        vs64Q('UPDATE vs_owner64_vault SET files_json = NULL, image_until = NULL, fio_hmac = NULL, vin_hmac = NULL, cad_hmac = NULL, payload_enc = ? WHERE id = ?', [vs64VEnc($P), (int)$v['id']]);
        $n++;
    }
    return $n;
}

/* ---------------- боты ---------------- */
function vs64Run(string $bot, callable $fn): array {
    $id = 0;
    try { vs64Q('INSERT INTO vs_owner64_runs (bot, started_at) VALUES (?, UTC_TIMESTAMP())', [$bot]); $id = (int)vs64Db()->lastInsertId(); } catch (Throwable $e) { error_log('owner64 run: ' . get_class($e)); }
    try { $res = vs64On() ? $fn() : ['ok' => true, 'note' => 'пакет 64 выключен']; }
    catch (Throwable $e) { error_log('owner64 bot ' . $bot . ': ' . get_class($e) . ' ' . $e->getMessage()); $res = ['ok' => false, 'reason' => 'OTHER', 'note' => 'ошибка — см. журнал сервера']; }
    if ($id) vs64Q('UPDATE vs_owner64_runs SET finished_at = UTC_TIMESTAMP(), ok = ?, note = ? WHERE id = ?', [!empty($res['ok']) ? 1 : 0, mb_substr((string)($res['note'] ?? ''), 0, 300), $id]);
    if (function_exists('vsBotReportOk') && !empty($res['ok'])) { try { vsBotReportOk($bot); } catch (Throwable $e) { error_log('owner64 report: ' . get_class($e)); } }
    return $res;
}
function vs64BotOcr(): array {
    $st = ['approved' => 0, 'rejected' => 0, 'review' => 0, 'manual' => 0, 'wait' => 0, 'skip' => 0, 'profile_incomplete' => 0];
    $ids = vs64Q("SELECT id FROM vs_owner64_checks WHERE status IN ('queued','ocr') ORDER BY fast DESC, id LIMIT 20")->fetchAll(PDO::FETCH_COLUMN);
    foreach ($ids as $id) { $r = vs64Process((int)$id); $st[$r] = ($st[$r] ?? 0) + 1; }
    $q = (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_checks WHERE status = 'review'")->fetchColumn();
    if ($q > vs64Num('queue_alarm') && (int)vs64Get('alarm.queue_at', '0') < time() - 3 * 3600) { vs64Set('alarm.queue_at', (string)time()); vs64Alert('queue_big', ['n' => $q]); }
    $late = (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_checks WHERE status IN ('queued','review') AND fast = 1 AND created_at < UTC_TIMESTAMP() - INTERVAL ? HOUR", [vs64Num('fast_sla_hours')])->fetchColumn();
    if ($late && (int)vs64Get('alarm.fast_at', '0') < time() - 3600) { vs64Set('alarm.fast_at', (string)time()); vs64Alert('fast_sla', ['n' => $late]); }
    return ['ok' => true, 'note' => 'заявок ' . count($ids) . ': выдано ' . $st['approved'] . ', отказ ' . $st['rejected'] . ', модератору ' . ($st['review'] + $st['manual']) . ', ждут сервис ' . $st['wait'] . ', ожидают ФИО профиля ' . $st['profile_incomplete'] . '; в очереди ' . $q];
}
/** owner_purge — каждый час: недоперенесённое — в хранилище; просроченная очередь; сроки хранилища (копии и дела), кроме legal_hold. */
function vs64BotPurge(bool $full = false): array {
    $moved = 0; $files = 0; $exp = 0; $cases = 0;
    foreach (vs64Q("SELECT * FROM vs_owner64_checks WHERE vault_id IS NULL AND status IN ('approved','rejected') LIMIT 200")->fetchAll(PDO::FETCH_ASSOC) as $c) { vs64VaultFromCheck($c); $moved++; }
    foreach (vs64Q("SELECT * FROM vs_owner64_checks WHERE status IN ('queued','review','ocr','draft') AND created_at < UTC_TIMESTAMP() - INTERVAL ? HOUR LIMIT 500", [vs64Num('review_keep_hours')])->fetchAll(PDO::FETCH_ASSOC) as $c) {
        vs64Q("UPDATE vs_owner64_checks SET status = 'expired', reason_code = 'timeout', reason_text = ?, purge_at = UTC_TIMESTAMP() + INTERVAL 30 DAY, updated_at = UTC_TIMESTAMP() WHERE id = ?", [VS64_REASONS['timeout'], (int)$c['id']]);
        $files += vs64PurgeFiles($c); $exp++;                                           // не решено — дела нет, копия не хранится
    }
    foreach (vs64Q('SELECT id, files_json FROM vs_owner64_vault WHERE legal_hold = 0 AND image_until IS NOT NULL AND image_until < UTC_TIMESTAMP() LIMIT 500')->fetchAll(PDO::FETCH_ASSOC) as $v) {
        foreach ((json_decode((string)$v['files_json'], true) ?: []) as $f) if (vs64Shred((string)$f['path'])) $files++;
        vs64Q('UPDATE vs_owner64_vault SET files_json = NULL, image_until = NULL WHERE id = ?', [(int)$v['id']]);
    }
    foreach (vs64Q('SELECT id, files_json FROM vs_owner64_vault WHERE legal_hold = 0 AND keep_until < UTC_TIMESTAMP() LIMIT 500')->fetchAll(PDO::FETCH_ASSOC) as $v) {
        foreach ((json_decode((string)$v['files_json'], true) ?: []) as $f) vs64Shred((string)$f['path']);
        vs64Q('DELETE FROM vs_owner64_vault_log WHERE vault_id = ?', [(int)$v['id']]); vs64Q('DELETE FROM vs_owner64_vault WHERE id = ?', [(int)$v['id']]); $cases++;
    }
    vs64Q('DELETE FROM vs_owner64_checks WHERE purge_at IS NOT NULL AND purge_at < UTC_TIMESTAMP() LIMIT 1000');
    vs64Q("DELETE FROM vs_owner64_company WHERE status IN ('expired','cancelled') AND issued_at < UTC_TIMESTAMP() - INTERVAL 1 YEAR LIMIT 1000");
    $left = (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_checks WHERE vault_id IS NULL AND files_json IS NOT NULL AND status IN ('approved','rejected','expired','withdrawn','revoked') AND updated_at < UTC_TIMESTAMP() - INTERVAL 3 HOUR")->fetchColumn();
    if ($left > 0) vs64Alert('purge_fail', ['n' => $left]);
    if ($full) {                                                                        // «сироты»: файл есть, ссылки на него нет
        $known = [];
        foreach (vs64Q('SELECT files_json FROM vs_owner64_checks WHERE files_json IS NOT NULL UNION ALL SELECT files_json FROM vs_owner64_vault WHERE files_json IS NOT NULL')->fetchAll(PDO::FETCH_COLUMN) as $j) foreach ((json_decode((string)$j, true) ?: []) as $f) $known[(string)$f['path']] = 1;
        foreach (glob(vs64Dir() . '/*/*.enc') ?: [] as $a) { $rel = basename(dirname($a)) . '/' . basename($a); if (!isset($known[$rel]) && filemtime($a) < time() - 86400) { vs64Shred($rel); $files++; } }
    }
    return ['ok' => $left === 0, 'reason' => $left ? 'OTHER' : null, 'note' => 'в хранилище перенесено ' . $moved . ', удалено файлов ' . $files . ', очередь закрыта по сроку ' . $exp . ', дел удалено по сроку ' . $cases . ($left ? ', НЕ перенесено вовремя: ' . $left : '')];
}
function vs64BotBankFetch(): array {
    $r = vs64BankFetch();
    if ($r === null) return ['ok' => true, 'note' => 'банк по API ещё не подключён (пакет 60) — работает запасной путь: файл 1С'];
    return ['ok' => true, 'note' => 'входящих ' . $r['total'] . ', с кодом VS ' . $r['with_code'] . ', принято новых ' . $r['accepted']];
}
function vs64BotBankMatch(): array {
    vs64Q("UPDATE vs_owner64_company SET status = 'expired' WHERE status = 'issued' AND expires_at < UTC_TIMESTAMP() - INTERVAL 3 DAY");
    return ['ok' => true, 'note' => 'подтверждено компаний ' . vs64BankMatch()];
}
function vs64BotWatch(): array {
    $off = 0; $exp = 0; $deferred = 0;
    foreach (vs64Q('SELECT b.ad_id, b.kind, b.check_id, b.valid_until, c.fields_pub, c.user_id FROM vs_owner64_badges b JOIN vs_owner64_checks c ON c.id = b.check_id WHERE b.active = 1 LIMIT 5000')->fetchAll(PDO::FETCH_ASSOC) as $b) {
        $pub = json_decode((string)$b['fields_pub'], true);
        $stored = is_array($pub) ? ($pub['ad_print'] ?? null) : null;
        // Historical hashes have no proven native address/field basis. Never rebase or revoke them automatically.
        if (!is_string($stored) || preg_match('/\An1:[a-f0-9]{64}\z/D', $stored) !== 1) { $deferred++; continue; }
        try {
            $ad = vs64AdFacts((int)$b['ad_id']);
            $current = $ad ? vs64AdPrint($ad) : null;
            // New Watch can be installed before Core, and must also stay safe during a partial Core rollback.
            if ($ad && (!is_string($current) || preg_match('/\An1:[a-f0-9]{64}\z/D', $current) !== 1)) { $deferred++; continue; }
        } catch (Throwable $e) {
            $deferred++; continue;
        }
        if (!$ad || !in_array($ad['status'], ['active', 'moderation', 'paused'], true) || $ad['user_id'] !== (int)$b['user_id']) { vs64BadgeOff((int)$b['ad_id'], 'ad_closed'); $off++; continue; }
        if ($b['valid_until'] && strtotime($b['valid_until'] . ' UTC') < time()) {
            vs64BadgeOff((int)$b['ad_id'], 'expired'); $exp++;
            vs64Q("UPDATE vs_owner64_checks SET status = 'expired', reason_code = 'expired', reason_text = ? WHERE id = ?", [VS64_REASONS['expired'], (int)$b['check_id']]);
            if (function_exists('vsNotifyUser')) { try { vsNotifyUser((int)$b['user_id'], 'Срок значка «Собственник» истёк', VS64_REASONS['expired'], '/account/owner/'); } catch (Throwable $e) { error_log('owner64 notify: ' . get_class($e)); } }
            continue;
        }
        if ($stored !== $current) {
            vs64BadgeOff((int)$b['ad_id'], 'ad_changed'); $off++;
            vs64Q("UPDATE vs_owner64_checks SET status = 'revoked', reason_code = 'ad_changed', reason_text = ? WHERE id = ?", [VS64_REASONS['ad_changed'], (int)$b['check_id']]);
        }
    }
    $result = ['ok' => $deferred === 0, 'note' => 'снято: изменено/закрыто ' . $off . ', истёк срок ' . $exp, 'deferred' => $deferred];
    if ($deferred > 0) {
        $result['reason'] = 'AD_FACTS_UNAVAILABLE';
        $result['note'] .= ', отложено: нет совместимого отпечатка или данных ' . $deferred;
    }
    return $result;
}
function vs64BotReport(): array {
    $d = vs64Q("SELECT SUM(created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY) AS n_new, SUM(status = 'approved' AND decided_at > UTC_TIMESTAMP() - INTERVAL 1 DAY) AS n_ok,
                SUM(status = 'rejected' AND decided_at > UTC_TIMESTAMP() - INTERVAL 1 DAY) AS n_bad, SUM(status = 'review') AS n_q FROM vs_owner64_checks")->fetch(PDO::FETCH_ASSOC) ?: [];
    $comp = (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_company WHERE status = 'approved' AND decided_at > UTC_TIMESTAMP() - INTERVAL 1 DAY")->fetchColumn();
    $vo = (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_vault_log WHERE action IN ('open','pdf','forward') AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY")->fetchColumn();
    $what = 'заявок ' . (int)($d['n_new'] ?? 0) . ', выдано ' . (int)($d['n_ok'] ?? 0) . ', отказ ' . (int)($d['n_bad'] ?? 0) . ', ждут модератора ' . (int)($d['n_q'] ?? 0) . ', компаний подтверждено ' . $comp . ', открытий хранилища ' . $vo;
    vs64Alert('daily', ['what' => $what]);
    return ['ok' => true, 'note' => $what];
}
function vs64BotBackup(): array { $r = vs64VaultBackup(); return ['ok' => true, 'note' => 'копия ' . $r['name'] . ': дел ' . $r['cases'] . ', файлов ' . $r['files'] . ', ' . round($r['bytes'] / 1048576, 1) . ' МБ']; }

}
