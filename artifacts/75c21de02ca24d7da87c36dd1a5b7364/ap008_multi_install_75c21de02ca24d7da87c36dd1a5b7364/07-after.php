<?php
/**
 * ВикСейл — пакет 64, сторона продавца. Маршрут: /api/v7/lk/owner?action=…  (RewriteRule ^api/v7/lk/owner$ /api/v7/lk-owner.php [L,QSA])
 *  GET  state(&ad_id)        — что включено, условия (телефон, фамилия в профиле), мои заявки (без ПДн, только маски), компания (1 ₽)
 *  GET  check(&id)           — моя заявка: статус, что сошлось / не сошлось (маски), причина
 *  POST start {kind, ad_id, consent:true, consent_ver}        — JSON + X-CSRF-Token; согласие ст. 9 152-ФЗ — ОТДЕЛЬНОЙ галочкой, без неё — 422
 *  POST upload (multipart: check_id, slot, doc_type, file)    — CSRF из заголовка; файл — через Общий щит загрузок (VsUploadShield) и СРАЗУ шифруется в хранилище (вне сайта)
 *  POST submit {check_id, fast}   — в очередь; fast — платная срочная проверка (только бизнес и только если включено) → ответ pay для VS7Pay
 *  POST withdraw {check_id}       — отозвать заявку: значок снят, файл и распознанные данные удаляются
 *  POST consent_off {}            — отозвать согласие целиком: все заявки закрыты, значки сняты, данные удалены (ст. 9 ч. 2 152-ФЗ)
 *  POST appeal {check_id, text}   — оспорить отказ (до 1000 знаков, ответ модератора — до 3 рабочих дней)
 *  GET  vin_hint(&vin)         — подсказка формы подачи 29 из базы автомобилей (флаг autofill): только техданные машины, без ПДн
 *  GET  company | POST company_code {} — проверка компании переводом 1 ₽ (только владелец/администратор компании, пакет 52)
 * Ошибки — только код и общий текст; подробности — в журнал сервера.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                                                // ядро ЛК (vslErr, vslOk, vslUid, csrfCheck)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsUploadShield.php';                                     // Общий щит загрузок (00_Безопасность)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/owner/VsOwnerBots.php';
header('Cache-Control: no-store'); header('X-Robots-Tag: noindex');
if (!vs64On()) vslErr(404, 'NOT_AVAILABLE', 'Раздел готовится');
$GET = ['state', 'check', 'company', 'vin_hint']; $POST = ['start', 'upload', 'submit', 'withdraw', 'consent_off', 'appeal', 'company_code'];
$action = vslGet('action', array_merge($GET, $POST), '');
if ($action === '') vslErr(404, 'NOT_FOUND');
$uid = (int)vslUid();                                                                                   // 401, если не вошёл
$isGet = in_array($action, $GET, true);
if ($isGet !== (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET')) vslErr(405, 'METHOD');
vslRate('owner64_' . ($isGet ? 'r' : 'w'), $uid, $isGet ? 120 : 30, 600);
$in = ($isGet || $action === 'upload') ? [] : vslInput(['POST']);
$own = function (int $id) use ($uid): array { $c = vs64Check($id); if (!$c || (int)$c['user_id'] !== $uid) vslErr(404, 'NOT_FOUND', 'Заявка не найдена'); return $c; };
$pubCheck = function (array $c): array {
    $files = vs64Files($c);
    return ['id' => (int)$c['id'], 'kind' => $c['kind'], 'ad_id' => $c['ad_id'] ? (int)$c['ad_id'] : null, 'status' => $c['status'], 'doc_type' => $c['doc_type'],
        'slots' => array_values(array_map(fn($f) => $f['slot'], $files)), 'fio' => $c['fio_mask'], 'obj' => $c['obj_mask'], 'score' => (int)$c['score'], 'fast' => (bool)$c['fast'],
        'reason' => $c['reason_text'] !== '' ? $c['reason_text'] : null, 'reason_code' => $c['reason_code'], 'created' => vs64Msk($c['created_at']), 'decided' => $c['decided_at'] ? vs64Msk($c['decided_at']) : null,
        'valid_until' => $c['valid_until'] ? vs64Msk($c['valid_until'], 'd.m.Y') : null, 'appeal' => $c['appeal_at'] !== null,
        'can_appeal' => $c['status'] === 'rejected' && $c['appeal_at'] === null && strtotime($c['decided_at'] . ' UTC') > time() - 30 * 86400,
        'files_deleted' => $c['files_deleted_at'] !== null];
};

try {
    switch ($action) {
        case 'state': {
            $U = vs64UserFacts($uid);
            $rows = vs64Q("SELECT * FROM vs_owner64_checks WHERE user_id = ? AND status <> 'withdrawn' ORDER BY id DESC LIMIT 50", [$uid])->fetchAll(PDO::FETCH_ASSOC);
            $ad = null;
            if (($aid = (int)($_GET['ad_id'] ?? 0)) > 0) { $a = vs64AdFacts($aid); if ($a && $a['user_id'] === $uid) $ad = ['id' => $aid, 'kind' => $a['kind'], 'badge' => isset(vs64Badges([$aid])[$aid])]; }
            vslOk([
                'flags' => ['realty' => vs64Flag('realty'), 'auto' => vs64Flag('auto'), 'auto_pts' => vs64Flag('auto_pts'), 'company_pay' => vs64CompanyOn(), 'fast' => $U['biz'] && vs64Flag('paid_fast_biz'), 'egrn_xml' => vs64Flag('egrn_xml'), 'plate_hint' => vs64Flag('plate_hint')],
                'need' => ['phone' => $U['phone'], 'surname' => $U['has_surname']], 'fio_mask' => vs64FioMask($U['fio']), 'biz' => $U['biz'],
                'consent_ver' => VS64_CONSENT_VER, 'egrn_days' => vs64Num('egrn_max_days'), 'keep_hours' => vs64Num('review_keep_hours'),
                'archive_days' => vs64Num('archive_case_days'), 'image_days' => vs64Num('archive_image_days'),
                'ad' => $ad, 'checks' => array_map($pubCheck, $rows),
            ]);
        }
        case 'check': vslOk(['check' => $pubCheck($own(vslId($_GET['id'] ?? 0)))]);
        case 'vin_hint': {
            if (!vs64Flag('autofill')) vslOk(['found' => false]);
            vslRate('owner64_vin', $uid, 20, 3600);                                        // не перебирать базу
            $vin = vs64VinNorm((string)($_GET['vin'] ?? ''));
            if (!vs64VinOk($vin)) vslErr(422, 'BAD_INPUT', 'VIN — 17 знаков: латиница без I, O, Q и цифры');
            $r = vs64Q('SELECT make, model, year, body, color, power_hp, engine_cc FROM vs_vehicle_registry WHERE vin_hmac = ?', [vs64Hmac('vin', $vin)])->fetch(PDO::FETCH_ASSOC);
            vslOk($r ? ['found' => true] + $r : ['found' => false]);
        }
        case 'start': {
            $kind = vslText($in['kind'] ?? '', 10); $adId = vslId($in['ad_id'] ?? 0);
            if (!in_array($kind, ['realty', 'auto'], true) || !vs64Flag($kind)) vslErr(422, 'BAD_INPUT', 'Проверка для этого раздела сейчас недоступна');
            if (($in['consent'] ?? false) !== true || ($in['consent_ver'] ?? '') !== VS64_CONSENT_VER) vslErr(422, 'CONSENT_REQUIRED', 'Без согласия на обработку данных документа проверить его нельзя');
            $U = vs64UserFacts($uid);
            if (!$U['phone']) vslErr(409, 'NEED_PHONE', 'Сначала подтвердите телефон в «Профиле»');
            if (!$U['has_surname']) vslErr(409, 'NEED_SURNAME', 'Впишите фамилию в «Профиле» — её видите только вы и модератор');
            $a = vs64AdFacts($adId);
            if (!$a || $a['user_id'] !== $uid) vslErr(404, 'NOT_FOUND', 'Объявление не найдено');
            if ($a['kind'] !== $kind) vslErr(422, 'BAD_INPUT', 'Объявление из другого раздела');
            $open = vs64Q("SELECT id FROM vs_owner64_checks WHERE user_id = ? AND ad_id = ? AND status IN ('draft','queued','ocr','review') ORDER BY id DESC LIMIT 1", [$uid, $adId])->fetchColumn();
            if ($open) vslOk(['check_id' => (int)$open, 'existing' => true]);
            vs64Q('INSERT INTO vs_owner64_checks (kind, user_id, ad_id, status, consent_ver, consent_at, created_at, updated_at) VALUES (?, ?, ?, \'draft\', ?, UTC_TIMESTAMP(), UTC_TIMESTAMP(), UTC_TIMESTAMP())', [$kind, $uid, $adId, VS64_CONSENT_VER]);
            $checkId = (int)vs64Db()->lastInsertId();
            if (function_exists('vslAudit')) vslAudit($uid, 'owner64_consent', ['ver' => VS64_CONSENT_VER, 'kind' => $kind]);            // факт согласия — в журнал ядра (без ПДн)
            vslOk(['check_id' => $checkId, 'existing' => false]);
        }
        case 'upload': {
            if (!function_exists('csrfCheck') || !csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403, 'CSRF');
            $c = $own(vslId($_POST['check_id'] ?? 0));
            if ($c['status'] !== 'draft') vslErr(409, 'BAD_STATUS', 'Заявка уже отправлена');
            $slot = vslGet('slot', ['main', 'side2', 'xml', 'sig'], ''); $dt = vslText($_POST['doc_type'] ?? '', 12);
            $allowedDt = $c['kind'] === 'realty' ? ['egrn_pdf', 'egrn_photo', 'egrn_xml'] : (vs64Flag('auto_pts') ? ['sts', 'pts', 'epts'] : ['sts']);   // авто: основной путь — один СТС
            if ($slot === '' || !in_array($dt, $allowedDt, true)) vslErr(422, 'BAD_INPUT');
            if (in_array($slot, ['xml', 'sig'], true) && ($c['kind'] !== 'realty' || !vs64Flag('egrn_xml'))) vslErr(422, 'BAD_INPUT');
            $day = (int)vs64Q("SELECT COUNT(*) FROM vs_owner64_checks WHERE user_id = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 1 DAY AND files_json IS NOT NULL", [$uid])->fetchColumn();
            if ($day >= vs64Num('uploads_per_day')) vslErr(429, 'LIMIT', 'На сегодня загрузок достаточно — попробуйте завтра');
            $f = $_FILES['file'] ?? null; if (!is_array($f)) vslErr(422, 'NO_FILE', 'Выберите файл');
            $tmpDir = sys_get_temp_dir() . '/vs-o64-' . bin2hex(random_bytes(6));            // щит пишет открытый файл во временную папку 0700 — тут же шифруем и стираем
            if (!@mkdir($tmpDir, 0700)) vslErr(500, 'SERVER');
            $pages = 1;
            try {
                if ($slot === 'xml' || $slot === 'sig') {                                   // исключение щита по месту: только здесь, наружу не отдаётся
                    $tmp = vsShieldFile($f, $slot === 'xml' ? 3 * 1048576 : 65536);
                    $raw = (string)file_get_contents($tmp);
                    if ($slot === 'xml' && (!preg_match('/^\xEF?\xBB?\xBF?\s*<\?xml/', $raw) || preg_match('/<!DOCTYPE|<!ENTITY|<\?php|<script/i', $raw))) vslErr(415, 'BAD_TYPE', 'Нужен файл выписки XML из Росреестра');
                    if ($slot === 'sig' && !(ord($raw[0] ?? "\0") === 0x30 || str_starts_with($raw, '-----BEGIN'))) vslErr(415, 'BAD_TYPE', 'Нужен файл подписи .sig к выписке');
                    $plain = $tmpDir . '/' . bin2hex(random_bytes(8)); if (!move_uploaded_file($tmp, $plain)) vslErr(500, 'SERVER'); $type = $slot; unset($raw);
                } else {
                    $tmp = vsShieldFile($f, VSS_MAX_PDF); $t = vsShieldSniff($tmp);
                    if ($t === 'pdf') { $name = vsShieldPdf($f, $tmpDir); $type = 'pdf'; $plain = $tmpDir . '/' . $name; $pages = max(1, min(30, preg_match_all('/\/Type\s*\/Page[^s]/', (string)file_get_contents($plain)))); }
                    elseif (in_array($t, ['jpeg', 'png', 'webp'], true)) { $name = vsShieldImage($f, $tmpDir, 2560, 'doc'); $type = 'webp'; $plain = $tmpDir . '/' . $name; }   // пересохранение: EXIF/GPS/«хвосты» исчезают
                    else vslErr(415, 'BAD_TYPE', 'Подходят PDF или фото JPEG, PNG, WebP');
                }
                $rel = vs64Seal($plain);                                                    // шифр ключом хранилища, открытый файл стёрт
            } finally { foreach (glob($tmpDir . '/*') ?: [] as $x) @unlink($x); @rmdir($tmpDir); }
            $files = array_values(array_filter(vs64Files($c), fn($x) => $x['slot'] !== $slot));
            foreach (vs64Files($c) as $old) if ($old['slot'] === $slot) vs64Shred((string)$old['path']);
            $files[] = ['slot' => $slot, 'path' => $rel, 'type' => $type, 'pages' => $pages];
            vs64Q('UPDATE vs_owner64_checks SET files_json = ?, doc_type = ?, updated_at = UTC_TIMESTAMP() WHERE id = ?', [json_encode($files), $dt, (int)$c['id']]);
            vslOk(['ok' => true, 'slots' => array_map(fn($x) => $x['slot'], $files)]);
        }
        case 'submit': {
            $c = $own(vslId($in['check_id'] ?? 0));
            if ($c['status'] !== 'draft') vslErr(409, 'BAD_STATUS', 'Заявка уже отправлена');
            $slots = array_map(fn($x) => $x['slot'], vs64Files($c));
            $need = $c['kind'] === 'realty' ? (in_array('main', $slots, true) || in_array('xml', $slots, true)) : in_array('main', $slots, true);
            if (!$need) vslErr(422, 'NO_FILE', 'Загрузите документ');
            if ($c['kind'] === 'auto' && $c['doc_type'] === 'sts' && !in_array('side2', $slots, true)) vslErr(422, 'NO_FILE', 'Загрузите обе стороны СТС: с машиной и с собственником');
            if ($c['kind'] === 'auto' && $c['doc_type'] !== 'sts' && !vs64Flag('auto_pts')) vslErr(422, 'BAD_INPUT', 'Нужно СТС (обе стороны)');
            $fast = !empty($in['fast']);
            if ($fast) {
                $U = vs64UserFacts($uid);
                if (!($U['biz'] && vs64Flag('paid_fast_biz')) && !vs64Flag('paid_citizens')) vslErr(422, 'BAD_INPUT', 'Срочная проверка сейчас недоступна');
                vs64Q("UPDATE vs_owner64_checks SET status = 'draft', fast = 1, updated_at = UTC_TIMESTAMP() WHERE id = ?", [(int)$c['id']]);
                vslOk(['pay' => ['product' => 'owner_fast', 'ref_id' => (int)$c['id'], 'return_url' => '/account/owner/?check=' . (int)$c['id']]]);   // касса 26: VS7Pay.open(pay); после оплаты касса ставит заявку в очередь (patch 26)
            }
            vs64Q("UPDATE vs_owner64_checks SET status = 'queued', updated_at = UTC_TIMESTAMP() WHERE id = ? AND status = 'draft'", [(int)$c['id']]);
            vslOk(['ok' => true, 'status' => 'queued', 'eta' => vs64Flag('ocr') ? 'обычно 1–2 минуты' : 'до 1 рабочего дня']);
        }
        case 'withdraw': {
            $c = $own(vslId($in['check_id'] ?? 0));
            if (in_array($c['status'], ['withdrawn'], true)) vslOk(['ok' => true]);
            if ($c['ad_id'] && $c['status'] === 'approved') vs64BadgeOff((int)$c['ad_id'], 'withdrawn');
            vs64Q("UPDATE vs_owner64_checks SET status = 'withdrawn', reason_code = 'withdrawn', reason_text = ?, fields_enc = NULL, fio_hmac = NULL, obj_hmac = NULL, purge_at = UTC_TIMESTAMP() + INTERVAL 30 DAY, updated_at = UTC_TIMESTAMP() WHERE id = ?", [VS64_REASONS['withdrawn'], (int)$c['id']]);
            vs64PurgeFiles(vs64Check((int)$c['id']) ?? $c);
            vslOk(['ok' => true]);
        }
        case 'consent_off': {
            foreach (vs64Q("SELECT * FROM vs_owner64_checks WHERE user_id = ? AND status <> 'withdrawn'", [$uid])->fetchAll(PDO::FETCH_ASSOC) as $c) {
                if ($c['ad_id'] && $c['status'] === 'approved') vs64BadgeOff((int)$c['ad_id'], 'consent_off');
                vs64Q("UPDATE vs_owner64_checks SET status = 'withdrawn', reason_code = 'withdrawn', reason_text = ?, fields_enc = NULL, fio_hmac = NULL, fio_mask = '', obj_hmac = NULL, obj_mask = '', match_json = NULL, purge_at = UTC_TIMESTAMP() + INTERVAL 30 DAY, updated_at = UTC_TIMESTAMP() WHERE id = ?", [VS64_REASONS['withdrawn'], (int)$c['id']]);
                vs64PurgeFiles(vs64Check((int)$c['id']) ?? $c);                          // опечатанное (подозрение на подделку) — по сроку hold_until, ст. 6 ч. 1 п. 7 152-ФЗ
            }
            vs64VaultConsentOff($uid);                                                       // копии и полные данные в хранилище — стереть (кроме удержания по запросу/спору)
            if (function_exists('vslAudit')) vslAudit($uid, 'owner64_consent_off', []);
            vslOk(['ok' => true]);
        }
        case 'appeal': {
            $c = $own(vslId($in['check_id'] ?? 0)); $t = vslText($in['text'] ?? '', 1000, true);
            if ($c['status'] !== 'rejected' || $c['appeal_at'] !== null) vslErr(409, 'BAD_STATUS', 'Оспорить можно один раз и только отказ');
            if (mb_strlen($t) < 10) vslErr(422, 'BAD_INPUT', 'Напишите, что не так (от 10 знаков)');
            vs64Q('UPDATE vs_owner64_checks SET appeal_text = ?, appeal_at = UTC_TIMESTAMP(), updated_at = UTC_TIMESTAMP() WHERE id = ?', [$t, (int)$c['id']]);
            if (function_exists('vsAdminNotify')) { try { vsAdminNotify('owner', 'Оспорен отказ в значке «Собственник»', 'Заявка №' . (int)$c['id'], '/admin2/?s=ownerbadge&tab=queue&appeal=1'); } catch (Throwable $e) { error_log('owner64 appeal: ' . get_class($e)); } }
            vslOk(['ok' => true]);
        }
        case 'company':
        case 'company_code': {
            if (!function_exists('vsbNeed')) vslErr(404, 'NOT_AVAILABLE', 'Бизнес-кабинет ещё не подключён');
            $ctx = vsbNeed('company');                                                     // пакет 52: вход + компания + право
            if ($action === 'company_code' && !in_array($ctx['role'], ['owner', 'admin'], true)) vslErr(403, 'FORBIDDEN', 'Код берёт владелец или администратор компании');
            $U = vs64UserFacts((int)$ctx['cid']);
            if ($action === 'company') {
                $r = vs64Q('SELECT code, status, issued_at, expires_at, found_at, decided_at, reason FROM vs_owner64_company WHERE company_id = ? ORDER BY id DESC LIMIT 1', [(int)$ctx['cid']])->fetch(PDO::FETCH_ASSOC);
                vslOk(['on' => vs64CompanyOn(), 'kind' => $U['biz_kind'], 'inn_ok' => vs64InnOk((string)$U['inn']), 'last' => $r ? ['code' => $r['code'], 'status' => $r['status'], 'expires' => vs64Msk($r['expires_at'], 'd.m.Y'),
                    'found' => $r['found_at'] ? vs64Msk($r['found_at']) : null, 'reason' => $r['reason'] ?: null] : null]);
            }
            $ogrn = (string)(vs64Q('SELECT ogrn FROM vs_biz_requisites WHERE company_id = ?', [(int)$ctx['cid']])->fetchColumn() ?: '');   // АДАПТЕР 52
            $r = vs64CompanyCode((int)$ctx['cid'], $uid, (string)$U['inn'], $U['biz_kind'], $ogrn !== '' ? $ogrn : null);
            $to = vs64PayTo();
            vslOk(['code' => $r['code'], 'status' => $r['status'], 'expires' => vs64Msk($r['expires_at'], 'd.m.Y'), 'purpose' => vs64PayPurpose($r['code']), 'amount' => '1,00',
                'to' => ['name' => $to['name'], 'inn' => $to['inn'], 'acc' => $to['acc'], 'bik' => $to['bik'], 'bank' => $to['bank'], 'corr' => $to['corr']]]);
        }
    }
} catch (VsOwnerFail $e) {
    $map = ['OFF' => 409, 'NOT_BIZ' => 409, 'INN' => 409, 'BAD_INPUT' => 422, 'BAD_FILE' => 422, 'BAD_STATUS' => 409, 'FACTS_UNAVAILABLE' => 503, 'AD_FACTS_UNAVAILABLE' => 503, 'PROFILE_INCOMPLETE' => 503, 'USER_UNAVAILABLE' => 403];
    vslErr($map[$e->reason] ?? 500, $e->reason, isset($map[$e->reason]) ? $e->getMessage() : 'Не получилось. Попробуйте позже');
} catch (VslFail $e) { throw $e; }
catch (Throwable $e) { error_log('lk-owner: ' . get_class($e) . ' ' . $e->getMessage()); vslErr(500, 'SERVER', 'Не получилось. Попробуйте позже'); }
