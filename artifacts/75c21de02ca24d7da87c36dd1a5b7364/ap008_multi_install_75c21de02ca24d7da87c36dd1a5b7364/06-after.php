<?php
/**
 * ВикСейл — пакет 64, админка (v1.1, 17.10.2026). API /api/v7/admin/owner?action=…
 *  «Модерация → Значки»: GET summary | queue | card | doc | company | registry | flags | ocr | stats | journal
 *                        POST decide | company_decide | flag_save | num_save | ocr_key_save | ocr_set | ocr_test | run_now | registry_fix | bank_upload
 *  «Финансы → Хранилище дел» (Владелец и Бухгалтер, вход в «Финансы» кодом): GET vault_search | vault_open | vault_pdf | vault_original_pdf | vault_settings
 *                        POST vault_forward | vault_hold | vault_settings_save | vault_unblock
 *  «Финансы → Реквизиты для проверки 1 ₽» (Владелец и Бухгалтер, код): GET payto | POST payto_save
 * Доступ: вход + роль + код (vsdAdmin/vsdGate 59). Денег (сумм) нет. Документы — только расшифровкой в память и скачиванием; каждое открытие — журнал Владельца.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsUploadShield.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/owner/VsOwnerBots.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
if (!vsdOn() || !vs64On()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
$ROLE = (string)$A['role'];
if (!in_array($ROLE, ['owner', 'admin', 'moderator', 'accountant'], true)) vslErr(404, 'NOT_FOUND', 'Страница не найдена');
vsdGate($A, 'login');
$GET = ['summary', 'queue', 'card', 'doc', 'company', 'registry', 'flags', 'ocr', 'stats', 'journal', 'vault_search', 'vault_open', 'vault_pdf', 'vault_original_pdf', 'vault_settings', 'payto'];
$POST = ['decide', 'company_decide', 'flag_save', 'num_save', 'ocr_key_save', 'ocr_set', 'ocr_test', 'run_now', 'registry_fix', 'hold_release', 'bank_upload',
    'vault_forward', 'vault_hold', 'vault_settings_save', 'vault_unblock', 'payto_save'];
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('owner64a_' . ($isGet ? 'r' : 'w'), (int)$A['id'], $isGet ? 600 : 90, 600);
$in = ($isGet || $action === 'bank_upload') ? [] : vslInput(['POST']);
$owner = $ROLE === 'owner'; $edit = in_array($ROLE, ['owner', 'admin'], true); $mod = in_array($ROLE, ['owner', 'admin', 'moderator'], true); $fin = in_array($ROLE, ['owner', 'accountant'], true);
$need = function (bool $ok, string $msg = 'Это действие вам недоступно') { if (!$ok) vslErr(403, 'FORBIDDEN', $msg); };
$finGate = function (string $key) use ($A, $fin, $need) { $need($fin, 'Только Владелец и Бухгалтер'); if (function_exists('vsdFinanceEnter')) vsdFinanceEnter($A, $key, true); };   // код входа в «Финансы»
$ACC = ['summary', 'company', 'bank_upload', 'journal', 'vault_search', 'vault_open', 'vault_pdf', 'vault_original_pdf', 'vault_settings', 'vault_forward', 'payto', 'payto_save'];
if ($ROLE === 'accountant' && !in_array($action, $ACC, true)) vslErr(403, 'FORBIDDEN', 'Бухгалтеру доступны «Компании», «Хранилище дел» и «Реквизиты 1 ₽»');
$KIND = ['realty' => 'Недвижимость', 'auto' => 'Авто', 'company' => 'Компания (1 ₽)'];
$row = function (array $c) use ($KIND): array {
    return ['id' => (int)$c['id'], 'kind' => $c['kind'], 'kind_t' => $KIND[$c['kind']] ?? $c['kind'], 'status' => $c['status'], 'doc_type' => $c['doc_type'], 'ad_id' => $c['ad_id'] ? (int)$c['ad_id'] : null,
        'fio' => $c['fio_mask'] ?: '—', 'obj' => $c['obj_mask'] ?: '—', 'score' => (int)$c['score'], 'reason_code' => $c['reason_code'], 'fast' => (bool)$c['fast'], 'flags' => json_decode((string)$c['flags_json'], true) ?: [],
        'provider' => $c['ocr_provider'], 'created' => vs64Msk($c['created_at']), 'decided' => $c['decided_at'] ? vs64Msk($c['decided_at']) : null, 'appeal' => $c['appeal_at'] !== null,
        'files' => $c['files_json'] !== null, 'hold' => $c['hold_until'] !== null && strtotime($c['hold_until'] . ' UTC') > time(), 'case_no' => $c['vault_id'] ? vs64CaseNo((int)$c['vault_id']) : null];
};
$serve = function (string $bytes, string $type, string $name) {                       // документ — только скачиванием, без встраивания
    $mime = ['webp' => 'image/webp', 'pdf' => 'application/pdf', 'xml' => 'application/octet-stream', 'sig' => 'application/octet-stream', 'html' => 'text/html'][$type] ?? 'application/octet-stream';
    header_remove('Content-Type'); header('Content-Type: ' . $mime); header('X-Content-Type-Options: nosniff'); header("Content-Security-Policy: default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox");
    header('Content-Disposition: attachment; filename="' . preg_replace('/[^A-Za-z0-9._\-]/', '_', $name) . '"'); header('Content-Length: ' . strlen($bytes)); echo $bytes; exit;
};

try {
    switch ($action) {
        case 'summary': {
            $q = vs64Q("SELECT kind, COUNT(*) n FROM vs_owner64_checks WHERE status IN ('queued','ocr','review') GROUP BY kind")->fetchAll(PDO::FETCH_KEY_PAIR);
            $old = vs64Q("SELECT MIN(created_at) FROM vs_owner64_checks WHERE status = 'review'")->fetchColumn();
            vslOk([
                'queue' => ['realty' => (int)($q['realty'] ?? 0), 'auto' => (int)($q['auto'] ?? 0), 'oldest' => $old ? vs64Msk((string)$old) : null, 'appeals' => (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_checks WHERE appeal_at IS NOT NULL AND status = 'rejected'")->fetchColumn(),
                    'fast' => (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_checks WHERE fast = 1 AND status IN ('queued','review')")->fetchColumn()],
                'badges' => ['realty' => (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_badges WHERE active = 1 AND kind = 'realty'")->fetchColumn(), 'auto' => (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_badges WHERE active = 1 AND kind = 'auto'")->fetchColumn()],
                'today' => vs64Q("SELECT SUM(status = 'approved') ok, SUM(status = 'rejected') bad, SUM(decided_by = 0 AND status IN ('approved','rejected')) bot FROM vs_owner64_checks WHERE decided_at > UTC_TIMESTAMP() - INTERVAL 1 DAY")->fetch(PDO::FETCH_ASSOC),
                'company' => ['issued' => (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_company WHERE status = 'issued'")->fetchColumn(), 'mismatch' => (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_company WHERE status IN ('mismatch','found')")->fetchColumn(),
                    'approved' => (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_company WHERE status = 'approved'")->fetchColumn(), 'ready' => vs64PayReady(), 'api' => function_exists('vsprBankIncoming'), 'last_fetch' => vs64Msk(vs64Get('bank.last_fetch'))],
                'vault' => ['cases' => (int)vs64Q('SELECT COUNT(*) FROM vs_owner64_vault')->fetchColumn(), 'hold' => (int)vs64Q('SELECT COUNT(*) FROM vs_owner64_vault WHERE legal_hold = 1')->fetchColumn()],
                'registry' => (int)vs64Q('SELECT COUNT(*) FROM vs_vehicle_registry')->fetchColumn(),
                'ocr' => ['on' => vs64Flag('ocr'), 'key' => (bool)vs64OcrOrder(), 'fail_streak' => max(array_map(fn($c) => (int)vs64Get('ocr.fail.' . $c, '0'), array_keys(VS64_OCR_PROVIDERS)))], 'auto_approve' => vs64Flag('auto_approve'),
                'role' => $ROLE, 'edit' => $edit, 'owner' => $owner, 'mod' => $mod, 'fin' => $fin,
            ]);
        }
        case 'queue': {
            $need($mod);
            $k = vslGet('kind', ['', 'realty', 'auto'], ''); $s = vslGet('status', ['', 'review', 'queued', 'approved', 'rejected', 'expired', 'revoked', 'withdrawn'], 'review');
            $pg = max(1, (int)($_GET['page'] ?? 1)); $w = []; $p = [];
            if ($k !== '') { $w[] = 'kind = ?'; $p[] = $k; }
            if ($s !== '') { $w[] = $s === 'queued' ? "status IN ('queued','ocr')" : 'status = ?'; if ($s !== 'queued') $p[] = $s; }
            if (!empty($_GET['appeal'])) $w[] = 'appeal_at IS NOT NULL';
            $ad = (string)($_GET['ad'] ?? ''); if ($ad !== '' && preg_match('/^\d{1,10}$/', $ad)) { $w[] = 'ad_id = ?'; $p[] = (int)$ad; }   // 17.10: из карточки объявления (59)
            $rows = vs64Q('SELECT * FROM vs_owner64_checks' . ($w ? ' WHERE ' . implode(' AND ', $w) : '') . ' ORDER BY fast DESC, ' . (in_array($s, ['review', 'queued'], true) ? 'id ASC' : 'id DESC') . ' LIMIT 31 OFFSET ' . (($pg - 1) * 30), $p)->fetchAll(PDO::FETCH_ASSOC);
            vslOk(['rows' => array_map($row, array_slice($rows, 0, 30)), 'more' => count($rows) > 30]);
        }
        case 'card': {
            $need($mod);
            $c = vs64Check(vslId($_GET['id'] ?? 0)); if (!$c) vslErr(404, 'NOT_FOUND');
            $live = in_array($c['status'], ['review', 'queued', 'ocr'], true);
            $pd = $live ? vs64Dec($c['fields_enc']) : [];                                       // полные данные — только пока ждёт решения; после — только в хранилище
            $U = $live ? vs64UserFacts((int)$c['user_id']) : null; vs64Audit($A, 'card_view', 'заявка №' . (int)$c['id']);
            $ad = $c['ad_id'] ? vs64AdFacts((int)$c['ad_id']) : null;
            vslOk(['row' => $row($c), 'files' => $live ? array_map(fn($f) => ['slot' => $f['slot'], 'type' => $f['type'], 'pages' => $f['pages'] ?? 1], vs64Files($c)) : [],
                'match' => json_decode((string)$c['match_json'], true) ?: [], 'pub' => json_decode((string)$c['fields_pub'], true) ?: [],
                'pd' => $pd ? ['holders' => $pd['holders'] ?? null, 'owner' => $pd['owner'] ?? null, 'address' => $pd['address'] ?? null] : null,
                'profile' => $U === null ? ['available' => false, 'fio' => null, 'phone' => null, 'email' => null, 'biz' => null]
                    : ['available' => true, 'fio' => $U['fio'], 'phone' => $U['phone'], 'email' => $U['email'], 'biz' => $U['biz']],
                'ad' => $ad ? ['id' => $ad['id'], 'status' => $ad['status'], 'url' => '/ad/' . $ad['id'] . '/'] : null,
                'appeal' => $c['appeal_text'], 'reason_text' => $c['reason_text'], 'sig' => $c['sig_state'], 'reasons' => VS64_REASONS]);
        }
        case 'doc': {                                                                          // модератор — только пока заявка ждёт решения
            $need($mod);
            $c = vs64Check(vslId($_GET['id'] ?? 0)); if (!$c) vslErr(404, 'NOT_FOUND');
            if (!in_array($c['status'], ['review', 'queued', 'ocr'], true)) vslErr(403, 'FORBIDDEN', 'Решённые дела — в «Финансы → Хранилище дел» (Владелец и Бухгалтер)');
            $slot = vslGet('slot', ['main', 'side2', 'xml', 'sig'], 'main');
            $f = array_values(array_filter(vs64Files($c), fn($x) => $x['slot'] === $slot))[0] ?? null; if (!$f) vslErr(404, 'NOT_FOUND', 'Файла нет');
            vs64Audit($A, 'doc_view', 'заявка №' . (int)$c['id'] . ', ' . $slot);
            $serve(vs64Unseal((string)$f['path']), (string)$f['type'], 'zayavka-' . (int)$c['id'] . '-' . $slot . '.' . $f['type']);
        }
        case 'decide': {
            $need($mod);
            $id = vslId($in['id'] ?? 0); $d = vslText($in['decision'] ?? '', 10);
            if (!in_array($d, ['approve', 'reject', 'ask'], true)) vslErr(422, 'BAD_INPUT');
            $reason = vslText($in['reason'] ?? '', 32); $note = vslText($in['note'] ?? '', 200);
            if ($d !== 'approve' && !isset(VS64_REASONS[$reason])) vslErr(422, 'BAD_INPUT', 'Выберите причину');
            if ($d === 'reject' && $reason === 'suspect' && !$edit) vslErr(403, 'FORBIDDEN', '«Подозрение на подделку» ставит Администратор или Владелец');
            vs64Decide($id, $d === 'approve' ? 'approve' : 'reject', $d === 'approve' ? 'ok' : $reason, (int)$A['id'], $note);
            vs64Audit($A, 'decide', 'заявка №' . $id . ': ' . ['approve' => 'значок выдан', 'reject' => 'отказ', 'ask' => 'попросили другой документ'][$d] . ($d !== 'approve' ? ' (' . $reason . ')' : ''));
            vslOk(['ok' => true]);
        }
        case 'hold_release': vslErr(410, 'MOVED', 'Удержание снимается в «Финансы → Хранилище дел»');
        case 'company': {
            $need($mod || $fin);
            $s = vslGet('status', ['', 'issued', 'found', 'approved', 'mismatch', 'expired'], ''); $pg = max(1, (int)($_GET['page'] ?? 1));
            $rows = vs64Q('SELECT id, company_id, code, status, issued_at, expires_at, found_at, payer_inn, payer_ogrn, doc_date, match_json, reason, inn FROM vs_owner64_company'
                . ($s !== '' ? ' WHERE status = ?' : '') . ' ORDER BY id DESC LIMIT 31 OFFSET ' . (($pg - 1) * 30), $s !== '' ? [$s] : [])->fetchAll(PDO::FETCH_ASSOC);
            $mask = fn(?string $x) => $x ? substr($x, 0, 4) . str_repeat('•', max(0, strlen($x) - 6)) . substr($x, -2) : null;
            vslOk(['rows' => array_map(fn($r) => ['id' => (int)$r['id'], 'company_id' => (int)$r['company_id'], 'code' => $r['code'], 'status' => $r['status'], 'issued' => vs64Msk($r['issued_at'], 'd.m.Y'),
                'expires' => vs64Msk($r['expires_at'], 'd.m.Y'), 'found' => $r['found_at'] ? vs64Msk($r['found_at']) : null, 'inn' => $mask($r['inn']), 'payer_inn' => $mask($r['payer_inn']), 'payer_ogrn' => $mask($r['payer_ogrn']),
                'date' => $r['doc_date'] ? vs64Msk($r['doc_date'] . ' 12:00:00', 'd.m.Y') : null, 'match' => json_decode((string)$r['match_json'], true) ?: null, 'reason' => $r['reason'] ?: null], array_slice($rows, 0, 30)), 'more' => count($rows) > 30,
                'last_fetch' => vs64Msk(vs64Get('bank.last_fetch')), 'api' => function_exists('vsprBankIncoming'), 'ready' => vs64PayReady(), 'can_upload' => $fin,
                'inbox' => (int)vs64Q('SELECT COUNT(*) FROM vs_owner64_bank_in WHERE done_at IS NULL')->fetchColumn()]);
        }
        case 'company_decide': {
            $need($edit, 'Решение по компании принимает Владелец или Администратор');
            $id = vslId($in['id'] ?? 0); $d = vslText($in['decision'] ?? '', 10); $note = vslText($in['note'] ?? '', 200);
            $c = vs64Q('SELECT id, status FROM vs_owner64_company WHERE id = ?', [$id])->fetch(PDO::FETCH_ASSOC);
            if (!$c || !in_array($c['status'], ['found', 'mismatch'], true)) vslErr(409, 'BAD_STATUS', 'Решать можно только найденный платёж');
            if ($d === 'approve') vs64CompanyApprove($id, (int)$A['id'], $note !== '' ? $note : 'подтвердил сотрудник');
            elseif ($d === 'reject') vs64Q("UPDATE vs_owner64_company SET status = 'cancelled', decided_by = ?, decided_at = UTC_TIMESTAMP(), reason = ? WHERE id = ?", [(int)$A['id'], $note !== '' ? $note : 'платёж не от этой компании', $id]);
            else vslErr(422, 'BAD_INPUT');
            vs64Audit($A, 'company_decide', 'проверка компании №' . $id . ': ' . ($d === 'approve' ? 'подтверждена' : 'отклонена'));
            vslOk(['ok' => true]);
        }
        case 'bank_upload': {                                                                  // ЗАПАСНОЙ путь (основной — бот по API банка)
            $need($fin, 'Выписку банка загружают Владелец или Бухгалтер');
            if (!function_exists('csrfCheck') || !csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');
            if (function_exists('vsdFinanceEnter')) vsdFinanceEnter($A, 'fin_bank_statement', true);
            $tmp = vsShieldFile($_FILES['file'] ?? [], 5 * 1048576); $raw = (string)file_get_contents($tmp); @unlink($tmp);
            $sha = hash('sha256', $raw);
            if (vs64Q('SELECT 1 FROM vs_owner64_bank_files WHERE file_sha = ?', [$sha])->fetchColumn()) vslErr(409, 'DUPLICATE', 'Эта выписка уже загружалась');
            $r = vs64Parse1C($raw); unset($raw);
            $n = vs64BankMatch();
            vs64Q('INSERT INTO vs_owner64_bank_files (source, uploaded_by, file_sha, period_from, period_to, rows_total, rows_code, rows_matched, created_at) VALUES (\'1c\', ?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())',
                [(int)$A['id'], $sha, $r['from'], $r['to'], $r['total'], $r['with_code'], $n]);
            vs64Audit($A, 'bank_upload', 'выписка 1С за ' . ($r['from'] ?? '?') . '—' . ($r['to'] ?? '?') . ': с кодом ' . $r['with_code'] . ', подтверждено ' . $n);
            vslOk(['ok' => true, 'total' => $r['total'], 'with_code' => $r['with_code'], 'matched' => $n]);
        }
        case 'registry': {
            $need($mod);
            $qv = vslText($_GET['q'] ?? '', 40); $pg = max(1, (int)($_GET['page'] ?? 1)); $w = ''; $p = [];
            if ($qv !== '') { $w = ' WHERE make LIKE ? OR model LIKE ? OR vin_prefix LIKE ?'; $like = '%' . addcslashes(mb_strtoupper($qv), '%_\\') . '%'; $p = [$like, $like, $like]; }
            $rows = vs64Q('SELECT id, vin_prefix, make, model, year, body, category, color, power_hp, power_kw, engine_cc, eco_class, region_code, source, seen_count, last_seen, fixed_by FROM vs_vehicle_registry' . $w . ' ORDER BY last_seen DESC LIMIT 31 OFFSET ' . (($pg - 1) * 30), $p)->fetchAll(PDO::FETCH_ASSOC);
            vslOk(['rows' => array_map(fn($r) => $r + ['last' => vs64Msk($r['last_seen'], 'd.m.Y')], array_slice($rows, 0, 30)), 'more' => count($rows) > 30,
                'top' => vs64Q('SELECT make, COUNT(*) n FROM vs_vehicle_registry GROUP BY make ORDER BY n DESC LIMIT 8')->fetchAll(PDO::FETCH_ASSOC), 'total' => (int)vs64Q('SELECT COUNT(*) FROM vs_vehicle_registry')->fetchColumn()]);
        }
        case 'registry_fix': {
            $need($edit);
            $id = vslId($in['id'] ?? 0); $mk = mb_strtoupper(vslText($in['make'] ?? '', 60)); $md = mb_strtoupper(vslText($in['model'] ?? '', 80));
            if ($mk === '' || $md === '') vslErr(422, 'BAD_INPUT', 'Марка и модель обязательны');
            vs64Q('UPDATE vs_vehicle_registry SET make = ?, model = ?, fixed_by = ? WHERE id = ?', [$mk, $md, (int)$A['id'], $id]);
            vs64Audit($A, 'registry_fix', 'база авто №' . $id . ': ' . $mk . ' ' . $md);
            vslOk(['ok' => true]);
        }
        case 'flags': {
            $f = []; foreach (VS64_FLAGS as $k => $d) $f[] = ['name' => $k, 't' => $d[0], 'why' => $d[1], 'on_t' => $d[2], 'off_t' => $d[3], 'who' => $d[4], 'on' => vs64Flag($k), 'owner_only' => in_array($k, ['paid_fast_biz', 'paid_citizens', 'auto_approve', 'ocr', 'auto_pts'], true)];
            $n = []; foreach (VS64_NUMS as $k => $d) $n[] = ['name' => $k, 't' => $d[0], 'min' => $d[1], 'max' => $d[2], 'help' => $d[3], 'v' => vs64Num($k), 'owner_only' => str_starts_with($k, 'archive_') || str_starts_with($k, 'vault_')];
            vslOk(['flags' => $f, 'nums' => $n, 'pay_ready' => vs64PayReady()]);
        }
        case 'flag_save': {
            $need($edit, 'Выключатели меняют Владелец и Администратор');
            $name = vslText($in['name'] ?? '', 30); $on = !empty($in['on']);
            if (!isset(VS64_FLAGS[$name])) vslErr(422, 'BAD_INPUT');
            if (in_array($name, ['paid_fast_biz', 'paid_citizens', 'auto_approve', 'ocr', 'auto_pts'], true)) { $need($owner, 'Этот выключатель меняет только Владелец'); vsdConfirm($A, 'owner64.flag.' . $name, true); }
            if ($name === 'ocr' && $on && !vs64OcrOrder()) vslErr(409, 'NO_KEY', 'Сначала вставьте ключ хотя бы одного сервиса распознавания');
            if ($name === 'company_pay' && $on && !vs64PayReady()) vslErr(409, 'NO_PAYTO', 'Сначала заполните «Финансы → Реквизиты для проверки 1 ₽»');
            if ($name === 'paid_citizens' && $on) vslErr(409, 'LAW', 'Решение юриста 17.10: для граждан проверка бесплатна. Включение — только после новой редакции оферты (протокол, раздел 9).');
            vs64Set('flag.' . $name, $on ? '1' : '0', (int)$A['id']); vs64Audit($A, 'flag', VS64_FLAGS[$name][0] . ': ' . ($on ? 'вкл' : 'выкл'));
            vslOk(['ok' => true]);
        }
        case 'num_save': {
            $need($edit, 'Числа меняют Владелец и Администратор');
            $name = vslText($in['name'] ?? '', 30); if (!isset(VS64_NUMS[$name])) vslErr(422, 'BAD_INPUT');
            if (str_starts_with($name, 'archive_') || str_starts_with($name, 'vault_')) { $need($owner, 'Сроки и лимиты хранилища меняет только Владелец'); vsdConfirm($A, 'owner64.num.' . $name, true); }
            $v = (int)($in['value'] ?? 0); [$t, $min, $max] = VS64_NUMS[$name];
            if ($v < $min || $v > $max) vslErr(422, 'BAD_INPUT', 'От ' . $min . ' до ' . $max);
            vs64Set('num.' . $name, (string)$v, (int)$A['id']); vs64Audit($A, 'num', $t . ': ' . $v);
            vslOk(['ok' => true]);
        }
        case 'ocr': {
            $need($edit);
            $day = (new DateTimeImmutable('now', new DateTimeZone('Europe/Moscow')))->format('Y-m-d');
            $list = [];
            foreach (VS64_OCR_PROVIDERS as $code => [$t, $kind, $fields, $d])
                $list[] = ['code' => $code, 't' => $t, 'kind' => $kind, 'd' => $d, 'on' => vs64Get('ocr.on.' . $code, $code === 'yandex' ? '1' : '0') === '1', 'mask' => vs64Get('ocr.mask.' . $code), 'fail' => (int)vs64Get('ocr.fail.' . $code, '0'),
                    'fields' => array_map(fn($f, $x) => ['name' => $f, 'label' => $x[0], 'hint' => $x[2], 'secret' => $f !== 'url'], array_keys($fields), $fields)];
            vslOk(['on' => vs64Flag('ocr'), 'today' => (int)vs64Get('ocr.count.' . $day, '0'), 'limit' => vs64Num('ocr_daily_limit'), 'primary' => vs64Get('ocr.primary', 'yandex'), 'backup' => vs64Get('ocr.backup', ''),
                'providers' => $list, 'from_56' => function_exists('vsAiSecret') && vsAiSecret('yandexgpt', 'api_key') !== null]);
        }
        case 'ocr_key_save': {
            $need($owner, 'Ключ вставляет только Владелец'); vsdConfirm($A, 'owner64.ocr_key', true);
            $code = vslText($in['code'] ?? 'yandex', 20); $fields = is_array($in['fields'] ?? null) ? $in['fields'] : [];
            if (!empty($in['from_56']) && function_exists('vsAiSecret')) { $code = 'yandex'; $fields = ['api_key' => (string)vsAiSecret('yandexgpt', 'api_key'), 'folder_id' => (string)vsAiSecret('yandexgpt', 'folder_id')]; }
            vs64OcrKeySave($code, $fields, (int)$A['id']);
            vs64Audit($A, 'ocr_key', 'ключ распознавания заменён: ' . (VS64_OCR_PROVIDERS[$code][0] ?? $code));
            vslOk(['ok' => true, 'mask' => vs64Get('ocr.mask.' . $code)]);
        }
        case 'ocr_set': {
            $need($owner, 'Порядок сервисов меняет только Владелец');
            $p = vslText($in['primary'] ?? '', 20); $b = vslText($in['backup'] ?? '', 20);
            if (!isset(VS64_OCR_PROVIDERS[$p]) || ($b !== '' && (!isset(VS64_OCR_PROVIDERS[$b]) || $b === $p))) vslErr(422, 'BAD_INPUT', 'Основной и запасной — разные сервисы из списка');
            vs64Set('ocr.primary', $p, (int)$A['id']); vs64Set('ocr.backup', $b, (int)$A['id']);
            foreach (($in['on'] ?? []) as $c => $v) if (isset(VS64_OCR_PROVIDERS[$c])) vs64Set('ocr.on.' . $c, !empty($v) ? '1' : '0', (int)$A['id']);
            vs64Audit($A, 'ocr_set', 'основной ' . $p . ', запасной ' . ($b ?: 'нет'));
            vslOk(['ok' => true]);
        }
        case 'ocr_test': {
            $need($edit);
            $code = vslText($in['code'] ?? 'yandex', 20); if (!vs64OcrKey($code)) vslErr(409, 'NO_KEY', 'Ключа нет');
            $img = imagecreatetruecolor(320, 60); imagefill($img, 0, 0, 0xFFFFFF); imagestring($img, 5, 10, 20, 'VIKSALE TEST 2026', 0x000000);   // проверочная картинка без ПДн
            ob_start(); imagepng($img); $png = (string)ob_get_clean(); imagedestroy($img);
            vs64OcrBudget(); [$m, $bin] = vs64OcrPrepare($png, 'png');
            $r = vs64OcrCall($code, $m, $bin, 'page', false);
            $ok = stripos($r['text'], 'VIKSALE') !== false; vs64Audit($A, 'ocr_test', $code . ': ' . ($ok ? 'работает' : 'текст не распознан'));
            vslOk(['ok' => $ok, 'msg' => $ok ? 'Сервис отвечает, текст распознан' : 'Сервис ответил, но текст не распознан — проверьте права ключа']);
        }
        case 'run_now': {
            $need($edit);
            $bot = vslText($in['bot'] ?? '', 24); if (!isset(VS64_BOTS[$bot])) vslErr(422, 'BAD_INPUT');
            if (function_exists('vsBotRunNow')) vsBotRunNow($bot); else vs64Set('run_now.' . $bot, (string)time(), (int)$A['id']);   // АДАПТЕР 56
            vs64Audit($A, 'run_now', VS64_BOTS[$bot][0]);
            vslOk(['ok' => true, 'msg' => 'Бот запустится в течение минуты']);
        }
        case 'stats': {
            $need($mod);
            $by = vs64Q("SELECT kind, reason_code, COUNT(*) n FROM vs_owner64_checks WHERE decided_at > UTC_TIMESTAMP() - INTERVAL 30 DAY AND status IN ('approved','rejected') GROUP BY kind, reason_code ORDER BY n DESC")->fetchAll(PDO::FETCH_ASSOC);
            $speed = vs64Q("SELECT kind, ROUND(AVG(TIMESTAMPDIFF(MINUTE, created_at, decided_at))) m, SUM(decided_by = 0) bot, COUNT(*) n FROM vs_owner64_checks WHERE decided_at > UTC_TIMESTAMP() - INTERVAL 30 DAY GROUP BY kind")->fetchAll(PDO::FETCH_ASSOC);
            $days = vs64Q("SELECT DATE(created_at) d, COUNT(*) n, SUM(status = 'approved') ok FROM vs_owner64_checks WHERE created_at > UTC_TIMESTAMP() - INTERVAL 14 DAY GROUP BY DATE(created_at) ORDER BY d")->fetchAll(PDO::FETCH_ASSOC);
            $runs = vs64Q('SELECT r.bot, r.finished_at at, r.ok FROM vs_owner64_runs r JOIN (SELECT bot, MAX(id) id FROM vs_owner64_runs GROUP BY bot) x ON x.id = r.id')->fetchAll(PDO::FETCH_ASSOC);
            vslOk(['reasons' => $by, 'speed' => $speed, 'days' => $days, 'bots' => array_map(fn($b) => ['code' => $b, 't' => VS64_BOTS[$b][0], 'd' => VS64_BOTS[$b][1]], array_keys(VS64_BOTS)),
                'runs' => array_map(fn($r) => ['bot' => $r['bot'], 'at' => vs64Msk($r['at']), 'ok' => (int)$r['ok'] === 1], $runs), 'reason_t' => VS64_REASONS]);
        }
        case 'journal': {
            $pg = max(1, (int)($_GET['page'] ?? 1));
            $rows = vs64Q('SELECT role, action, what, created_at FROM vs_owner64_audit ORDER BY id DESC LIMIT 41 OFFSET ' . (($pg - 1) * 40))->fetchAll(PDO::FETCH_ASSOC);
            if ($ROLE === 'accountant') $rows = array_values(array_filter($rows, fn($r) => in_array($r['action'], ['bank_upload', 'company_decide', 'payto_save'], true) || str_starts_with($r['action'], 'vault_')));
            $runs = $ROLE === 'accountant' ? [] : vs64Q('SELECT bot, started_at, finished_at, ok, note FROM vs_owner64_runs ORDER BY id DESC LIMIT 40')->fetchAll(PDO::FETCH_ASSOC);
            vslOk(['people' => array_map(fn($r) => ['role' => $r['role'], 'act' => $r['action'], 'what' => $r['what'], 'at' => vs64Msk($r['created_at'])], array_slice($rows, 0, 40)), 'more' => count($rows) > 40,
                'runs' => array_map(fn($r) => ['bot_t' => VS64_BOTS[$r['bot']][0] ?? $r['bot'], 'at' => vs64Msk($r['started_at']), 'ok' => (int)$r['ok'], 'sec' => $r['finished_at'] ? max(0, strtotime($r['finished_at']) - strtotime($r['started_at'])) : null, 'note' => $r['note']], $runs)]);
        }

        /* ---------- Финансы → Хранилище дел ---------- */
        case 'vault_search': {
            $finGate('fin_vault');
            $q = [];
            foreach (['no', 'fio', 'vin', 'cad', 'inn', 'from', 'to', 'kind'] as $key) $q[$key] = array_key_exists($key, $_GET) ? $_GET[$key] : '';
            $q = vs64VaultSearchInput($q);
            vs64VaultGuard($A, 'search');
            try { $rows = vs64VaultSearch($q); }
            catch (VsOwnerFail $e) { if ($e->reason === 'VAULT_SEARCH_UNAVAILABLE') vslErr(503, $e->reason, $e->getMessage()); throw $e; }
            vs64VaultLog(0, $A, 'search', 'поиск: ' . implode(', ', array_keys(array_filter($q))) . ' → ' . count($rows));      // ЧТО искали (признаки), без самих значений
            vslOk(['rows' => array_map(fn($r) => ['id' => (int)$r['id'], 'case_no' => $r['case_no'], 'kind' => $r['kind'], 'kind_t' => $KIND[$r['kind']] ?? $r['kind'], 'result' => $r['result'], 'decided' => vs64Msk($r['decided_at']),
                'fio' => $r['fio_mask'] ?: '—', 'file' => (bool)$r['has_file'], 'image_until' => $r['image_until'] ? vs64Msk($r['image_until'], 'd.m.Y') : null, 'keep_until' => vs64Msk($r['keep_until'], 'd.m.Y'), 'hold' => (bool)$r['legal_hold']], $rows),
                'limit' => 20, 'limit_reached' => count($rows) === 20]);
        }

        case 'vault_open': {
            $finGate('fin_vault'); vs64VaultGuard($A, 'open');
            $v = vs64VaultRow(vslId($_GET['id'] ?? 0)); $P = vs64VDec($v['payload_enc']);
            vs64VaultLog((int)$v['id'], $A, 'open', 'открыто дело');
            $files = json_decode((string)$v['files_json'], true) ?: [];
            $preview = null;
            foreach ($files as $f) if (($f['type'] ?? '') === 'webp') { try { $im = @imagecreatefromstring(vs64Unseal((string)$f['path'])); if ($im) { $k = min(1, 900 / max(imagesx($im), imagesy($im))); $s = imagescale($im, max(1, (int)(imagesx($im) * $k))); ob_start(); imagejpeg($s ?: $im, null, 70); $preview = 'data:image/jpeg;base64,' . base64_encode((string)ob_get_clean()); imagedestroy($im); if ($s) imagedestroy($s); } } catch (Throwable $e) { error_log('owner64 preview: ' . get_class($e)); } break; }
            $log = vs64Q('SELECT role, action, what, created_at FROM vs_owner64_vault_log WHERE vault_id = ? ORDER BY id DESC LIMIT 50', [(int)$v['id']])->fetchAll(PDO::FETCH_ASSOC);
            vslOk(['case' => ['id' => (int)$v['id'], 'case_no' => $v['case_no'], 'kind' => $v['kind'], 'kind_t' => $KIND[$v['kind']] ?? $v['kind'], 'result' => $v['result'], 'decided' => vs64Msk($v['decided_at']),
                'image_until' => $v['image_until'] ? vs64Msk($v['image_until'], 'd.m.Y') : null, 'keep_until' => vs64Msk($v['keep_until'], 'd.m.Y'), 'hold' => (bool)$v['legal_hold'], 'hold_reason' => $v['hold_reason']],
                'data' => $P, 'files' => array_map(fn($f) => ['slot' => $f['slot'], 'type' => $f['type']], $files), 'preview' => $preview,
                'log' => array_map(fn($l) => ['at' => vs64Msk($l['created_at']), 'role' => $l['role'], 'act' => $l['action'], 'what' => $l['what']], $log), 'pdf_ready' => class_exists('Dompdf\\Dompdf') || function_exists('vsPdfFromHtml'),
                'official_from' => vs64OfficialFrom()]);
        }
        case 'vault_original_pdf': {
            // Original bytes have a separate route: no report renderer, payload decryption or fallback.
            $need($fin, 'Только Владелец и Бухгалтер');
            if (!empty($A['view_as'])) vslErr(403, 'VIEW_ONLY', 'В режиме просмотра глазами роли скачивание отключено.');
            foreach (['vsdFinanceEnter', 'vs64Db', 'vs64VaultGuard', 'vs64OriginalPdfInput', 'vs64OriginalPdfSelect', 'vs64OriginalPdfRead', 'vs64OriginalPdfRecheck', 'vs64OriginalPdfLog'] as $dependency) {
                if (!function_exists($dependency)) vslErr(503, 'VAULT_ORIGINAL_UNAVAILABLE', 'Исходный PDF сейчас недоступен. Повторите запрос позже.');
            }
            try {
                vsdFinanceEnter($A, 'fin_vault', true);
                $original = vs64OriginalPdfInput($_GET);
                // The inherited quota helper uses vs64Q, so silent PDO failures must not look like an empty count.
                if (vs64Db()->getAttribute(PDO::ATTR_ERRMODE) !== PDO::ERRMODE_EXCEPTION) throw new VsOwnerFail('VAULT_ORIGINAL_UNAVAILABLE');
                $originalRow = static function (int $id): array {
                    $st = vs64Db()->prepare('SELECT id, files_json, image_until, keep_until, legal_hold FROM vs_owner64_vault WHERE id = ? LIMIT 1');
                    if ($st === false || $st->execute([$id]) !== true) throw new VsOwnerFail('VAULT_ORIGINAL_UNAVAILABLE');
                    $row = $st->fetch(PDO::FETCH_ASSOC);
                    if ($st->errorCode() !== '00000') throw new VsOwnerFail('VAULT_ORIGINAL_UNAVAILABLE');
                    if ($row === false) throw new VsOwnerFail('NOT_FOUND');
                    if (!is_array($row)) throw new VsOwnerFail('VAULT_ORIGINAL_UNAVAILABLE');
                    return $row;
                };
                $selected = vs64OriginalPdfSelect($originalRow($original['id']), $original['id'], $original['slot']);
                vs64VaultGuard($A, 'pdf');
                $bytes = vs64OriginalPdfRead($selected);
                $freshRow = $originalRow($original['id']);
                vs64OriginalPdfRecheck($selected, $freshRow);
                vs64OriginalPdfLog($original['id'], $A, $original['slot']);
                // A deadline can pass while the mandatory journals are being written.
                vs64OriginalPdfRecheck($selected, $freshRow);
            } catch (VsOwnerFail $e) {
                $errors = [
                    'BAD_IDS' => [400, 'Неверный номер дела.'],
                    'BAD_INPUT' => [422, 'Неверные параметры исходного PDF.'],
                    'NOT_FOUND' => [404, 'Исходный PDF недоступен.'],
                    'TOO_BIG' => [413, 'Размер исходного PDF превышает допустимый.'],
                    'LIMIT' => [429, 'Лимит скачиваний исчерпан.'],
                    'BLOCKED' => [429, 'Доступ к хранилищу временно заблокирован.'],
                ];
                $code = isset($errors[$e->reason]) ? $e->reason : 'VAULT_ORIGINAL_UNAVAILABLE';
                [$http, $message] = $errors[$code] ?? [503, 'Исходный PDF сейчас недоступен. Повторите запрос позже.'];
                vslErr($http, $code, $message);
            } catch (VslFail $e) { throw $e; }
            catch (Throwable $e) {
                vslErr(503, 'VAULT_ORIGINAL_UNAVAILABLE', 'Исходный PDF сейчас недоступен. Повторите запрос позже.');
            }
            header('Cache-Control: private, no-store');
            $serve($bytes, 'pdf', 'delo-' . $original['id'] . '-original-' . $original['slot'] . '.pdf');
        }
        case 'vault_pdf': {
            $finGate('fin_vault'); vs64VaultGuard($A, 'pdf');
            $v = vs64VaultRow(vslId($_GET['id'] ?? 0)); vs64VaultLog((int)$v['id'], $A, 'pdf', 'скачано дело целиком');
            $f = vs64CaseFiles($v)[0];
            $serve($f['bytes'], $f['mime'] === 'application/pdf' ? 'pdf' : 'html', $f['name'] === $v['case_no'] . '.pdf' ? 'delo-' . $v['id'] . '.pdf' : 'delo-' . $v['id'] . '.html');
        }
        case 'vault_forward': {
            $finGate('fin_vault');
            $id = vslId($in['id'] ?? 0); $to = mb_strtolower(trim((string)($in['to'] ?? ''))); $agency = vslText($in['agency'] ?? '', 160); $reqNo = vslText($in['req_no'] ?? '', 60); $reqDate = vslText($in['req_date'] ?? '', 10);
            $note = vslText($in['note'] ?? '', 500, true); $checked = !empty($in['checked']);
            if (!filter_var($to, FILTER_VALIDATE_EMAIL)) vslErr(422, 'BAD_INPUT', 'Неверный адрес получателя');
            if ($agency === '' || $reqNo === '' || !preg_match('/^\d{4}-\d{2}-\d{2}$/', $reqDate)) vslErr(422, 'BAD_INPUT', 'Укажите орган, номер и дату запроса — основание передачи');
            if (!preg_match(VS64_GOV_HINT, $to) && !$checked) vslErr(409, 'NOT_GOV', 'Адрес не похож на адрес госоргана. Сверьте с официальным запросом и отметьте «Адрес проверен по запросу».');
            vs64VaultGuard($A, 'forward');
            vsdConfirm($A, 'owner64.vault_forward', true);                                     // код из письма — всегда
            $v = vs64VaultRow($id);
            $files = vs64CaseFiles($v); $to0 = vs64PayTo();
            $text = "В ответ на запрос " . $agency . " № " . $reqNo . " от " . implode('.', array_reverse(explode('-', $reqDate))) . " направляем сведения по делу проверки " . $v['case_no'] . ".\n\n"
                . "Оператор: " . $to0['name'] . ", ИНН " . $to0['inn'] . ", сайт viksale.ru.\nОснование передачи: ст. 6 ч. 1 п. 2 Федерального закона № 152-ФЗ (исполнение обязанности, возложенной законом, по запросу уполномоченного органа).\n"
                . ($note !== '' ? "\n" . $note . "\n" : '') . "\nВложения: " . implode(', ', array_column($files, 'name')) . ".\nДокумент содержит персональные данные — конфиденциально.\n\nВикСейл, " . vs64OfficialFrom();
            $cc = array_values(array_filter([function_exists('vsdAnchorEmail') ? (string)vsdAnchorEmail('owner') : '', function_exists('vsdAnchorEmail') ? (string)vsdAnchorEmail('accountant') : '']));
            $ok = vs64MailOfficial($to, $cc, 'Ответ на запрос № ' . $reqNo . ' — ВикСейл, дело ' . $v['case_no'], $text, $files);
            if (!$ok) vslErr(502, 'MAIL', 'Письмо не ушло — проверьте почту сайта');
            vs64Q('UPDATE vs_owner64_vault SET legal_hold = 1, hold_reason = ? WHERE id = ?', [mb_substr('запрос ' . $agency . ' № ' . $reqNo . ' от ' . $reqDate, 0, 200), $id]);   // по запросу — удержание
            $dom = substr((string)strrchr($to, '@'), 1);
            vs64VaultLog($id, $A, 'forward', 'отправлено в ' . $agency . ' (@' . $dom . ') по запросу № ' . $reqNo . ' от ' . $reqDate . '; копия Владельцу и Бухгалтеру');
            vs64Alert('vault_forward', ['item' => $v['case_no'], 'what' => $agency . ', запрос № ' . $reqNo]);
            vslOk(['ok' => true, 'msg' => 'Отправлено официально с ' . vs64OfficialFrom() . ', копия Владельцу и Бухгалтеру']);
        }
        case 'vault_hold': {
            $need($owner, 'Удержание ставит и снимает только Владелец'); $finGate('fin_vault'); vsdConfirm($A, 'owner64.vault_hold', true);
            $id = vslId($in['id'] ?? 0); $on = !empty($in['on']); $why = vslText($in['reason'] ?? '', 200);
            if ($on && $why === '') vslErr(422, 'BAD_INPUT', 'Укажите основание удержания (запрос, спор, подделка)');
            vs64Q('UPDATE vs_owner64_vault SET legal_hold = ?, hold_reason = ? WHERE id = ?', [$on ? 1 : 0, $on ? $why : '', $id]);
            vs64VaultLog($id, $A, 'hold', $on ? 'удержание: ' . $why : 'удержание снято — сроки хранения снова действуют');
            vslOk(['ok' => true]);
        }
        case 'vault_settings': {
            $finGate('fin_vault');
            $bl = []; foreach (vs64Q("SELECT k, v FROM vs_owner64_settings WHERE k LIKE 'vault.block.%'")->fetchAll(PDO::FETCH_KEY_PAIR) as $k => $t) if ((int)$t > time()) $bl[] = ['admin_id' => (int)substr($k, 12), 'until' => vs64Msk(gmdate('Y-m-d H:i:s', (int)$t))];
            vslOk(['official_from' => vs64OfficialFrom(), 'case_days' => vs64Num('archive_case_days'), 'image_days' => vs64Num('archive_image_days'), 'blocked' => $bl, 'owner' => $owner,
                'pdf_ready' => class_exists('Dompdf\\Dompdf') || function_exists('vsPdfFromHtml'), 'backup_last' => vs64Msk((string)vs64Q("SELECT MAX(finished_at) FROM vs_owner64_runs WHERE bot = 'owner_vault_backup' AND ok = 1")->fetchColumn() ?: null)]);
        }
        case 'vault_settings_save': {
            $need($owner, 'Официальный адрес меняет только Владелец'); vsdConfirm($A, 'owner64.mail_from', true);
            $f = mb_strtolower(trim((string)($in['official_from'] ?? '')));
            if (!preg_match('/^[a-z0-9._\-]{1,40}@viksale\.ru$/', $f)) vslErr(422, 'BAD_INPUT', 'Только адрес на viksale.ru, например official@viksale.ru');
            vs64Set('mail.official_from', $f, (int)$A['id']); vs64VaultLog(0, $A, 'settings', 'официальный адрес отправки: ' . $f);
            vslOk(['ok' => true]);
        }
        case 'vault_unblock': {
            $need($owner, 'Снимает блок только Владелец'); vsdConfirm($A, 'owner64.vault_unblock', true);
            $aid = vslId($in['admin_id'] ?? 0); vs64Q('DELETE FROM vs_owner64_settings WHERE k = ?', ['vault.block.' . $aid]);
            vs64VaultLog(0, $A, 'settings', 'снят блок хранилища сотрудника id ' . $aid);
            vslOk(['ok' => true]);
        }

        /* ---------- Финансы → Реквизиты для проверки 1 ₽ ---------- */
        case 'payto': {
            $finGate('fin_payto');
            try {
                $p = vs64PayTo(); $flag = vs64PayFlag(); $f = [];
                foreach (VS64_PAYTO_FIELDS as $k => $d) $f[] = ['name' => $k, 'label' => $d[0], 'hint' => $d[2], 'v' => $p[$k], 'ok' => mb_strlen($p[$k], 'UTF-8') <= 300 && preg_match($d[1], $p[$k]) === 1];
                vslOk(['fields' => $f, 'ready' => vs64PayReady($p), 'flag' => $flag, 'example' => str_replace('{code}', 'VS-K7M3PX', $p['purpose'])]);
            } catch (VsOwnerFail $e) {
                if ($e->reason === 'PAYTO_UNAVAILABLE') vslErr(503, $e->reason, $e->getMessage());
                throw $e;
            }
        }
        case 'payto_save': {
            $finGate('fin_payto');
            if (!array_key_exists('fields', $in) || !is_array($in['fields'])) throw new VsOwnerFail('BAD_INPUT', 'Передайте все семь полей реквизитов.');
            $fields = vs64PayToNormalize($in['fields']);
            vsdConfirm($A, 'owner64.payto', true);
            $saved = false;
            try {
                $before = vs64PayTo(); $p = vs64PayToSave($fields, (int)$A['id']); $saved = true;
                $flag = vs64PayFlag();
                $chg = array_keys(array_filter($p, fn($v, $k) => ($before[$k] ?? '') !== $v, ARRAY_FILTER_USE_BOTH));
                vs64Audit($A, 'payto_save', 'реквизиты 1 ₽ изменены: ' . (implode(', ', $chg) ?: 'без изменений'));
                if (function_exists('vsdFinChange')) { try { vsdFinChange($A, 'owner64_payto', 'Реквизиты для проверки 1 ₽', null, null); } catch (Throwable $e) { error_log('owner64 finchange: ' . get_class($e)); } }
                vslOk(['ok' => true, 'ready' => vs64PayReady($p), 'flag' => $flag]);
            } catch (VsOwnerFail $e) {
                if ($saved || in_array($e->reason, ['PAYTO_UNAVAILABLE', 'SAVE_UNCONFIRMED'], true)) {
                    $uncertain = $saved || $e->reason === 'SAVE_UNCONFIRMED';
                    vslErr(503, $uncertain ? 'SAVE_UNCONFIRMED' : 'PAYTO_UNAVAILABLE', $uncertain ? 'Не удалось подтвердить результат сохранения. Данные могли сохраниться. Обновите реквизиты перед повторной отправкой.' : $e->getMessage());
                }
                throw $e;
            } catch (VslFail $e) { throw $e; }
            catch (Throwable $e) {
                vslErr(503, $saved ? 'SAVE_UNCONFIRMED' : 'PAYTO_UNAVAILABLE', $saved ? 'Не удалось подтвердить результат сохранения. Данные могли сохраниться. Обновите реквизиты перед повторной отправкой.' : 'Реквизиты сейчас недоступны. Обновите страницу позже.');
            }
        }
    }
} catch (VsOwnerFail $e) {
    $map = ['BAD_INPUT' => 422, 'BAD_STATUS' => 409, 'NO_AD' => 409, 'BAD_FILE' => 422, 'TOO_BIG' => 413, 'KEY' => 502, 'DOWN' => 502, 'QUOTA' => 502, 'LIMIT' => 429, 'OFF' => 409, 'BLOCKED' => 429, 'NOT_FOUND' => 404, 'NO_FROM' => 409, 'FACTS_UNAVAILABLE' => 503, 'AD_FACTS_UNAVAILABLE' => 503, 'PROFILE_INCOMPLETE' => 503, 'USER_UNAVAILABLE' => 403];
    vslErr($map[$e->reason] ?? 500, $e->reason, isset($map[$e->reason]) ? $e->getMessage() : 'Не получилось. Попробуйте позже');
} catch (VslFail $e) { throw $e; }
catch (Throwable $e) { error_log('admin-owner: ' . get_class($e) . ' ' . $e->getMessage()); vslErr(500, 'SERVER', 'Не получилось. Попробуйте позже'); }
