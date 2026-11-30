<?php
/**
 * ВикСейл — пакет 64. «НЕУЯЗВИМОЕ ХРАНИЛИЩЕ» дел проверок (v1.1, 17.10.2026, правка Игоря).
 *  - Файлы документов шифруются СРАЗУ при загрузке (XChaCha20-Poly1305 secretstream) ключом VS_OWNER_VAULT_KEY — ключ вне базы и вне сайта.
 *    На диске (VS_OWNER_DIR, вне корня сайта, 0700) нет ни одного открытого файла: только *.enc. Расшифровка — в память, на время распознавания/просмотра.
 *  - Дело проверки (vs_owner64_vault): решение, сверка, полные данные документа — одним зашифрованным полем; для поиска — только маска ФИО
 *    и HMAC-отпечатки (ФИО, VIN, кадастровый номер, ИНН): по отпечатку найти можно, восстановить данные нельзя.
 *  - Доступ — ТОЛЬКО Владелец и Бухгалтер, через вход в «Финансы» кодом (vsdFinanceEnter, ключ fin_vault). Каждое действие — журнал раздела + журнал Владельца.
 *  - Защита от массовой выгрузки: нет списка «всё подряд» (поиск только по признаку, до 20 строк), лимиты открытий/PDF/пересылок,
 *    превышение — блок на сутки и тревога Владельцу.
 *  - «Скачать PDF» (дело целиком: документ + результат проверки + журнал) и «Переслать» в госорган с официальной почты сайта (код из письма, копия Владельцу и Бухгалтеру).
 *  - Резервная копия — зашифрованная ОТДЕЛЬНЫМ ключом VS_OWNER_BACKUP_KEY, в отдельную папку VS_OWNER_BACKUP_DIR (бот owner_vault_backup).
 */
declare(strict_types=1);
require_once __DIR__ . '/VsOwnerCore.php';
if (!function_exists('vs64Seal')) {

/* ---------------- файлы: только шифром ---------------- */
function vs64SealBytes(string $plain, string $ext, string $key = ''): string {
    $key = $key !== '' ? $key : vs64VaultKey();
    [$st, $hdr] = sodium_crypto_secretstream_xchacha20poly1305_init_push($key);
    $out = "VS64\x01" . $hdr; $len = strlen($plain); $chunk = 65536;
    for ($i = 0; $i < $len || $i === 0; $i += $chunk) {
        $part = substr($plain, $i, $chunk); $last = $i + $chunk >= $len;
        $c = sodium_crypto_secretstream_xchacha20poly1305_push($st, $part, '', $last ? SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL : SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_MESSAGE);
        $out .= pack('N', strlen($c)) . $c;
        if ($last) break;
    }
    return $out;
}
function vs64OpenBytes(string $blob, string $key = ''): string {
    $key = $key !== '' ? $key : vs64VaultKey();
    if (strncmp($blob, "VS64\x01", 5) !== 0) throw new VsOwnerFail('BAD_FILE', 'Файл хранилища повреждён');
    $hl = SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_HEADERBYTES;
    $st = sodium_crypto_secretstream_xchacha20poly1305_init_pull(substr($blob, 5, $hl), $key);
    $p = 5 + $hl; $out = ''; $n = strlen($blob);
    while ($p < $n) {
        $l = unpack('N', substr($blob, $p, 4))[1]; $p += 4;
        $r = sodium_crypto_secretstream_xchacha20poly1305_pull($st, substr($blob, $p, $l)); $p += $l;
        if ($r === false) throw new VsOwnerFail('BAD_FILE', 'Файл хранилища не расшифровывается');
        $out .= $r[0]; if ($r[1] === SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL) break;
    }
    return $out;
}
/** Зашифровать файл (результат щита загрузок) в хранилище и стереть открытый. Возвращает относительный путь «ГГГГММ/32hex.enc». */
function vs64Seal(string $plainAbs): string {
    $raw = (string)file_get_contents($plainAbs);
    $h = @fopen($plainAbs, 'r+'); if ($h) { fwrite($h, str_repeat("\0", min(strlen($raw), 8 * 1048576))); fclose($h); } @unlink($plainAbs);
    $sub = gmdate('Ym'); $dir = vs64Dir() . '/' . $sub;
    if (!is_dir($dir) && !@mkdir($dir, 0700, true)) throw new VsOwnerFail('SERVER', 'Папка хранилища недоступна');
    $name = bin2hex(random_bytes(16)) . '.enc';
    if (file_put_contents($dir . '/' . $name, vs64SealBytes($raw, '')) === false) throw new VsOwnerFail('SERVER', 'Не записалось');
    @chmod($dir . '/' . $name, 0600); unset($raw);
    return $sub . '/' . $name;
}
function vs64EncAbs(string $rel): string {
    if (!preg_match('#^\d{6}/[a-f0-9]{32}\.enc$#', $rel)) throw new VsOwnerFail('BAD_FILE', 'Файл не найден');
    return vs64Dir() . '/' . $rel;
}
function vs64Unseal(string $rel): string { $a = vs64EncAbs($rel); if (!is_file($a)) throw new VsOwnerFail('BAD_FILE', 'Файл удалён по сроку хранения'); return vs64OpenBytes((string)file_get_contents($a)); }
function vs64Shred(string $rel): bool {
    try { $a = vs64EncAbs($rel); } catch (Throwable $e) { return false; }
    if (!is_file($a)) return true;
    $h = @fopen($a, 'r+'); if ($h) { fwrite($h, random_bytes(min((int)filesize($a), 1048576))); fclose($h); }
    return @unlink($a);
}
/** Временный открытый файл для внешних функций (распознавание PDF, проверка подписи): 0600 в системной temp, удаляется вызывающим. */
function vs64TmpPlain(string $bytes, string $ext): string {
    $t = tempnam(sys_get_temp_dir(), 'o64'); if ($t === false) throw new VsOwnerFail('SERVER');
    @chmod($t, 0600); file_put_contents($t, $bytes); return $t;
}

/* ---------------- дело в хранилище ---------------- */
function vs64CaseNo(int $id): string { return 'ВС-64-' . str_pad((string)$id, 6, '0', STR_PAD_LEFT); }
/**
 * Перенести решённую заявку в хранилище: одно дело = полные данные шифром + отпечатки для поиска + файл (если копия хранится).
 * Рабочая заявка после этого остаётся только с маской и решением.
 */
function vs64VaultFromCheck(array $c, array $extra = []): int {
    $pd = vs64Dec($c['fields_enc']);
    $files = json_decode((string)$c['files_json'], true) ?: [];
    $imgDays = vs64Num('archive_image_days'); $caseDays = vs64Num('archive_case_days');
    $hold = $c['hold_until'] !== null;
    if ($imgDays === 0 && !$hold) { foreach ($files as $f) vs64Shred((string)$f['path']); $files = []; }
    $U = vs64UserFacts((int)$c['user_id']);
    $fioSrc = (string)(($pd['holders'] ?? [])[0] ?? ($pd['owner'] ?? ''));
    $payload = ['check_id' => (int)$c['id'], 'kind' => $c['kind'], 'user_id' => (int)$c['user_id'], 'ad_id' => $c['ad_id'] ? (int)$c['ad_id'] : null, 'doc_type' => $c['doc_type'],
        'status' => $c['status'], 'reason_code' => $c['reason_code'], 'reason_text' => $c['reason_text'], 'decided_by' => $c['decided_by'], 'decided_at' => $c['decided_at'], 'created_at' => $c['created_at'],
        'consent_ver' => $c['consent_ver'], 'consent_at' => $c['consent_at'], 'pd' => $pd, 'pub' => json_decode((string)$c['fields_pub'], true) ?: [], 'match' => json_decode((string)$c['match_json'], true) ?: [],
        'flags' => json_decode((string)$c['flags_json'], true) ?: [], 'profile_fio' => $U['fio'], 'ocr' => $c['ocr_provider'], 'sig' => $c['sig_state'], 'appeal' => $c['appeal_text']] + $extra;
    $vin = vs64VinNorm((string)($pd['vin'] ?? '')); $cad = (string)($pd['cad'] ?? '');
    vs64Q('INSERT INTO vs_owner64_vault (case_no, check_id, company_id, kind, result, decided_at, fio_mask, fio_hmac, vin_hmac, cad_hmac, inn_hmac, files_json, payload_enc, image_until, keep_until, legal_hold, created_at)
           VALUES (\'\', ?, NULL, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, UTC_TIMESTAMP() + INTERVAL ? DAY, ?, UTC_TIMESTAMP())',
        [(int)$c['id'], $c['kind'], $c['status'], $c['decided_at'] ?? gmdate('Y-m-d H:i:s'), vs64FioMask($fioSrc), $fioSrc !== '' ? vs64Hmac('fio', implode(' ', vs64FioParts($fioSrc))) : null,
         vs64VinOk($vin) ? vs64Hmac('vin', $vin) : null, vs64CadOk($cad) ? vs64Hmac('cad', $cad) : null, $files ? json_encode($files) : null, vs64VEnc($payload),
         $files ? gmdate('Y-m-d H:i:s', time() + max($imgDays, $hold ? 30 : 0) * 86400) : null, $caseDays, $hold ? 1 : 0]);
    $id = (int)vs64Db()->lastInsertId();
    vs64Q('UPDATE vs_owner64_vault SET case_no = ? WHERE id = ?', [vs64CaseNo($id), $id]);
    vs64Q('UPDATE vs_owner64_checks SET files_json = NULL, files_deleted_at = UTC_TIMESTAMP(), fields_enc = NULL, vault_id = ? WHERE id = ?', [$id, (int)$c['id']]);
    return $id;
}
/** Дело компании (перевод 1 ₽): ИНН/ОГРН плательщика, дата, результат. Других данных плательщика нет. */
function vs64VaultFromCompany(array $co): int {
    $payload = ['company_id' => (int)$co['company_id'], 'code' => $co['code'], 'inn' => $co['inn'], 'payer_inn' => $co['payer_inn'], 'payer_ogrn' => $co['payer_ogrn'] ?? null, 'doc_date' => $co['doc_date'],
        'sum_ok' => (bool)$co['sum_ok'], 'match' => json_decode((string)$co['match_json'], true) ?: [], 'status' => $co['status'], 'decided_by' => $co['decided_by'], 'reason' => $co['reason'], 'issued_at' => $co['issued_at']];
    vs64Q('INSERT INTO vs_owner64_vault (case_no, check_id, company_id, kind, result, decided_at, fio_mask, inn_hmac, payload_enc, keep_until, legal_hold, created_at)
           VALUES (\'\', NULL, ?, \'company\', ?, UTC_TIMESTAMP(), \'\', ?, ?, UTC_TIMESTAMP() + INTERVAL ? DAY, 0, UTC_TIMESTAMP())',
        [(int)$co['company_id'], $co['status'], vs64Hmac('inn', (string)$co['inn']), vs64VEnc($payload), vs64Num('archive_case_days')]);
    $id = (int)vs64Db()->lastInsertId(); vs64Q('UPDATE vs_owner64_vault SET case_no = ? WHERE id = ?', [vs64CaseNo($id), $id]);
    return $id;
}
function vs64VaultLog(int $vaultId, array $A, string $act, string $what): void {
    vs64Q('INSERT INTO vs_owner64_vault_log (vault_id, admin_id, role, action, what, ip_hash, created_at) VALUES (?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())',
        [$vaultId, (int)($A['id'] ?? 0), (string)($A['role'] ?? ''), $act, mb_substr($what, 0, 400), hash('sha256', (string)($_SERVER['REMOTE_ADDR'] ?? '') . '|' . date('Y-m'))]);
    vs64Audit($A, 'vault_' . $act, 'дело ' . vs64CaseNo($vaultId) . ': ' . mb_substr($what, 0, 200));      // + журнал Владельца (vsdOA внутри vs64Audit)
}
/** Лимиты против массовой выгрузки. Превысили — блок на сутки и тревога. */
function vs64VaultGuard(array $A, string $what): void {
    $blk = vs64Get('vault.block.' . (int)$A['id']); if ($blk !== null && (int)$blk > time()) throw new VsOwnerFail('BLOCKED', 'Доступ к хранилищу закрыт на сутки: слишком много действий. Снимает Владелец в «Хранилище → Доступ».');
    $lim = ['open' => [vs64Num('vault_opens_hour'), 'INTERVAL 1 HOUR'], 'pdf' => [vs64Num('vault_pdf_day'), 'INTERVAL 1 DAY'], 'forward' => [vs64Num('vault_fwd_day'), 'INTERVAL 1 DAY'], 'search' => [120, 'INTERVAL 1 HOUR']][$what] ?? [30, 'INTERVAL 1 HOUR'];
    $n = (int)vs64Q('SELECT COUNT(*) FROM vs_owner64_vault_log WHERE admin_id = ? AND action = ? AND created_at > UTC_TIMESTAMP() - ' . $lim[1], [(int)$A['id'], $what])->fetchColumn();
    if ($n >= $lim[0]) {
        vs64Set('vault.block.' . (int)$A['id'], (string)(time() + 86400), 0);
        vs64Alert('vault_bulk', ['what' => $what, 'n' => $n, 'item' => (string)($A['role'] ?? '')]);
        throw new VsOwnerFail('BLOCKED', 'Лимит превышен — доступ к хранилищу закрыт на сутки, Владельцу ушла тревога.');
    }
}
/** Поиск: хотя бы один признак. Номер дела/заявки, маска ФИО (начало фамилии), полное ФИО, VIN, кадастровый номер, ИНН, дата. До 20 строк. */
function vs64VaultSearch(array $q): array {
    $w = []; $p = [];
    $no = trim((string)($q['no'] ?? ''));
    if ($no !== '') { if (preg_match('/^(?:ВС-64-)?0*(\d{1,9})$/u', $no, $m)) { $w[] = '(id = ? OR check_id = ?)'; $p[] = (int)$m[1]; $p[] = (int)$m[1]; } else throw new VsOwnerFail('BAD_INPUT', 'Номер дела — ВС-64-000123 или номер заявки'); }
    $fio = trim((string)($q['fio'] ?? ''));
    if ($fio !== '') { $parts = vs64FioParts($fio); if (count($parts) >= 2) { $w[] = 'fio_hmac = ?'; $p[] = vs64Hmac('fio', implode(' ', $parts)); } elseif (mb_strlen($fio) >= 3) { $w[] = 'fio_mask LIKE ?'; $p[] = addcslashes(mb_convert_case($fio, MB_CASE_TITLE), '%_\\') . '%'; } else throw new VsOwnerFail('BAD_INPUT', 'Фамилия — от 3 букв'); }
    $vin = vs64VinNorm((string)($q['vin'] ?? '')); if ($vin !== '') { if (!vs64VinOk($vin)) throw new VsOwnerFail('BAD_INPUT', 'VIN — 17 знаков'); $w[] = 'vin_hmac = ?'; $p[] = vs64Hmac('vin', $vin); }
    $cad = vs64CadNorm((string)($q['cad'] ?? '')); if ($cad !== '') { if (!vs64CadOk($cad)) throw new VsOwnerFail('BAD_INPUT', 'Кадастровый номер — вида 77:01:0001001:1234'); $w[] = 'cad_hmac = ?'; $p[] = vs64Hmac('cad', $cad); }
    $inn = preg_replace('/\D/', '', (string)($q['inn'] ?? '')) ?? ''; if ($inn !== '') { if (!preg_match('/^(\d{10}|\d{12})$/', $inn)) throw new VsOwnerFail('BAD_INPUT', 'ИНН — 10 или 12 цифр'); $w[] = 'inn_hmac = ?'; $p[] = vs64Hmac('inn', $inn); }
    foreach (['from' => '>=', 'to' => '<='] as $k => $op) { $d = (string)($q[$k] ?? ''); if ($d !== '') { if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', $d)) throw new VsOwnerFail('BAD_INPUT', 'Дата — ГГГГ-ММ-ДД'); $w[] = 'DATE(decided_at) ' . $op . ' ?'; $p[] = $d; } }
    if (!$w) throw new VsOwnerFail('BAD_INPUT', 'Укажите хотя бы один признак: номер, ФИО, VIN, кадастровый номер, ИНН или дату');
    $k = (string)($q['kind'] ?? ''); if (in_array($k, ['realty', 'auto', 'company'], true)) { $w[] = 'kind = ?'; $p[] = $k; }
    return vs64Q('SELECT id, case_no, check_id, company_id, kind, result, decided_at, fio_mask, files_json IS NOT NULL AS has_file, image_until, keep_until, legal_hold FROM vs_owner64_vault WHERE ' . implode(' AND ', $w) . ' ORDER BY id DESC LIMIT 20', $p)->fetchAll(PDO::FETCH_ASSOC);
}
function vs64VaultRow(int $id): array { $r = vs64Q('SELECT * FROM vs_owner64_vault WHERE id = ?', [$id])->fetch(PDO::FETCH_ASSOC); if (!$r) throw new VsOwnerFail('NOT_FOUND', 'Дело не найдено'); return $r; }

/* ---------------- дело целиком: HTML → PDF ---------------- */
function vs64CaseHtml(array $v, bool $withImage = true): string {
    $P = vs64VDec($v['payload_enc']); $e = fn($s) => htmlspecialchars((string)$s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    $F = ['doc' => 'Документ', 'date' => 'Дата выписки', 'right' => 'Вид права', 'fio' => 'ФИО', 'cad' => 'Кадастровый номер', 'area' => 'Площадь', 'address' => 'Адрес', 'vin' => 'VIN', 'make' => 'Марка', 'model' => 'Модель', 'year' => 'Год', 'color' => 'Цвет', 'dup' => 'Дубль'];
    $to = vs64PayTo();
    $h = '<!doctype html><html lang="ru"><meta charset="utf-8"><title>' . $e($v['case_no']) . '</title><style>@page{size:A4;margin:14mm}body{font:10pt/1.45 "DejaVu Sans",Arial,sans-serif;color:#1b1c33}'
        . 'h1{font-size:14pt;margin:0 0 4pt}h2{font-size:11.5pt;margin:12pt 0 4pt;border-bottom:1px solid #ccc}table{width:100%;border-collapse:collapse}td,th{border:1px solid #ccc;padding:3pt 5pt;text-align:left;vertical-align:top}'
        . 'img{max-width:100%;border:1px solid #ccc}.m{color:#555}</style><body>'
        . '<h1>Дело проверки ' . $e($v['case_no']) . '</h1><p class="m">Оператор: ' . $e($to['name'] ?: (function_exists('vsOwnerReq') ? vsOwnerReq()['name_short'] : '')) . ', ИНН ' . $e($to['inn'] ?: (function_exists('vsOwnerReq') ? vsOwnerReq()['inn'] : '')) . ', сайт viksale.ru. Сформировано '
        . $e(vs64Msk(gmdate('Y-m-d H:i:s'))) . ' (МСК). Конфиденциально: содержит персональные данные.</p>';
    if ($v['kind'] === 'company') {
        $h .= '<h2>Проверка компании переводом 1 ₽</h2><table><tr><th>Компания (id)</th><td>' . $e($P['company_id'] ?? '') . '</td></tr><tr><th>ИНН компании</th><td>' . $e($P['inn'] ?? '') . '</td></tr>'
            . '<tr><th>ИНН плательщика</th><td>' . $e($P['payer_inn'] ?? '') . '</td></tr><tr><th>ОГРН плательщика</th><td>' . $e($P['payer_ogrn'] ?? '—') . '</td></tr><tr><th>Код</th><td>' . $e($P['code'] ?? '') . '</td></tr>'
            . '<tr><th>Дата платежа</th><td>' . $e($P['doc_date'] ?? '') . '</td></tr><tr><th>Сумма 1,00 ₽</th><td>' . (!empty($P['sum_ok']) ? 'да' : 'нет') . '</td></tr><tr><th>Итог</th><td>' . $e($P['status'] ?? '') . ' ' . $e($P['reason'] ?? '') . '</td></tr></table>';
    } else {
        $pd = $P['pd'] ?? [];
        $h .= '<h2>Заявка</h2><table><tr><th>Вид</th><td>' . ($v['kind'] === 'realty' ? 'Недвижимость — выписка ЕГРН' : 'Транспорт — СТС/ПТС/ЭПТС') . ' (' . $e($P['doc_type'] ?? '') . ')</td></tr>'
            . '<tr><th>Пользователь (id) / объявление</th><td>' . $e($P['user_id'] ?? '') . ' / ' . $e($P['ad_id'] ?? '—') . '</td></tr><tr><th>ФИО в профиле</th><td>' . $e($P['profile_fio'] ?? '') . '</td></tr>'
            . '<tr><th>Подана / решение</th><td>' . $e(vs64Msk($P['created_at'] ?? null)) . ' / ' . $e(vs64Msk($P['decided_at'] ?? null)) . ' (' . (($P['decided_by'] ?? 0) ? 'сотрудник id ' . $e($P['decided_by']) : 'бот') . ')</td></tr>'
            . '<tr><th>Итог</th><td>' . $e($P['status'] ?? '') . ': ' . $e($P['reason_text'] ?? '') . '</td></tr><tr><th>Согласие</th><td>редакция ' . $e($P['consent_ver'] ?? '') . ', дано ' . $e(vs64Msk($P['consent_at'] ?? null)) . '</td></tr></table>'
            . '<h2>Данные из документа</h2><table>';
        foreach (['holders' => 'Правообладатель(и)', 'owner' => 'Собственник', 'address' => 'Адрес', 'cad' => 'Кадастровый номер', 'vin' => 'VIN', 'plate' => 'Госномер'] as $k => $t)
            if (!empty($pd[$k])) $h .= '<tr><th>' . $t . '</th><td>' . $e(is_array($pd[$k]) ? implode('; ', $pd[$k]) : $pd[$k]) . '</td></tr>';
        foreach (($P['pub'] ?? []) as $k => $val) if ($k !== 'ad_print' && $val !== null && $val !== '') $h .= '<tr><th>' . $e($k) . '</th><td>' . $e(is_bool($val) ? ($val ? 'да' : 'нет') : $val) . '</td></tr>';
        $h .= '</table><h2>Сверка</h2><table><tr><th>Поле</th><th>Документ</th><th>Профиль/объявление</th><th>Итог</th><th>Почему</th></tr>';
        foreach (($P['match'] ?? []) as $r) $h .= '<tr><td>' . $e($F[$r['f']] ?? $r['f']) . '</td><td>' . $e($r['src']) . '</td><td>' . $e($r['ad']) . '</td><td>' . $e(['ok' => 'совпало', 'bad' => 'НЕ совпало', 'unk' => 'проверено человеком'][$r['res']] ?? $r['res']) . '</td><td>' . $e($r['why']) . '</td></tr>';
        $h .= '</table>' . (!empty($P['flags']) ? '<p>Признаки: ' . $e(implode(', ', $P['flags'])) . '</p>' : '');
        if ($withImage) foreach ((json_decode((string)$v['files_json'], true) ?: []) as $f) {
            try { $b = vs64Unseal((string)$f['path']); } catch (Throwable $x) { continue; }
            if (($f['type'] ?? '') === 'webp' && function_exists('imagecreatefromstring') && ($im = @imagecreatefromstring($b))) { ob_start(); imagejpeg($im, null, 85); $b = (string)ob_get_clean(); imagedestroy($im); $h .= '<h2>Копия документа (' . $e($f['slot']) . ')</h2><img src="data:image/jpeg;base64,' . base64_encode($b) . '" alt="документ">'; }
            elseif (($f['type'] ?? '') === 'pdf') $h .= '<h2>Копия документа</h2><p>PDF-файл документа приложен отдельно.</p>';
            unset($b);
        }
    }
    $h .= '<h2>Журнал дела</h2><table><tr><th>Когда</th><th>Кто</th><th>Действие</th></tr>';
    foreach (vs64Q('SELECT role, action, what, created_at FROM vs_owner64_vault_log WHERE vault_id = ? ORDER BY id', [(int)$v['id']])->fetchAll(PDO::FETCH_ASSOC) as $l)
        $h .= '<tr><td>' . $e(vs64Msk($l['created_at'])) . '</td><td>' . $e(['owner' => 'Владелец', 'accountant' => 'Бухгалтер'][$l['role']] ?? $l['role']) . '</td><td>' . $e($l['action'] . ': ' . $l['what']) . '</td></tr>';
    return $h . '</table></body></html>';
}
/** PDF: Dompdf (рекомендуется поставить, LGPL, чистый PHP) → vsPdfFromHtml() (АДАПТЕР сайта) → null (тогда отдаём HTML-файл дела). */
function vs64Pdf(string $html): ?string {
    if (class_exists('Dompdf\\Dompdf')) {
        $o = new Dompdf\Options(); $o->set('isRemoteEnabled', false); $o->set('isPhpEnabled', false); $o->set('defaultFont', 'DejaVu Sans');
        $d = new Dompdf\Dompdf($o); $d->loadHtml($html, 'UTF-8'); $d->setPaper('A4'); $d->render(); return $d->output();
    }
    if (function_exists('vsPdfFromHtml')) { $r = vsPdfFromHtml($html); return is_string($r) && str_starts_with($r, '%PDF') ? $r : null; }
    return null;
}
/** Файлы дела для скачивания/пересылки: [['name','mime','bytes']] — PDF дела (или HTML) + исходный PDF документа, если был. */
function vs64CaseFiles(array $v): array {
    $html = vs64CaseHtml($v, true); $pdf = vs64Pdf($html);
    $out = [$pdf !== null ? ['name' => $v['case_no'] . '.pdf', 'mime' => 'application/pdf', 'bytes' => $pdf] : ['name' => $v['case_no'] . '.html', 'mime' => 'text/html', 'bytes' => $html]];
    foreach ((json_decode((string)$v['files_json'], true) ?: []) as $f) if (($f['type'] ?? '') === 'pdf') { try { $out[] = ['name' => $v['case_no'] . '-dokument.pdf', 'mime' => 'application/pdf', 'bytes' => vs64Unseal((string)$f['path'])]; } catch (Throwable $e) { error_log('owner64 case pdf: ' . get_class($e)); } }
    return $out;
}

/* ---------------- официальная отправка в госорган ---------------- */
define('VS64_GOV_HINT', '/(\.gov\.ru|@mvd\.ru|\.mvd\.ru|sudrf\.ru|@fssp\.gov\.ru|@rosreestr\.ru|\.rosreestr\.ru|@sledcom\.ru|@genproc\.gov\.ru|@procrf\.ru|@nalog\.gov\.ru|@fsb\.ru|@rkn\.gov\.ru|@gibdd\.ru)$/i');
function vs64OfficialFrom(): string {
    $f = (string)(vs64Get('mail.official_from') ?? '');
    return preg_match('/^[a-z0-9._\-]{1,40}@viksale\.ru$/', $f) ? $f : '';
}
/** Письмо с вложениями от официального адреса сайта. АДАПТЕР: если на сайте есть SMTP-отправка с вложениями (vsMailSendAttach) — через неё. */
function vs64MailOfficial(string $to, array $cc, string $subject, string $text, array $files): bool {
    $from = vs64OfficialFrom(); if ($from === '') throw new VsOwnerFail('NO_FROM', 'Не задан официальный адрес отправки (Хранилище → Настройки)');
    if (!filter_var($to, FILTER_VALIDATE_EMAIL)) throw new VsOwnerFail('BAD_INPUT', 'Неверный адрес получателя');
    $cc = array_values(array_filter($cc, fn($x) => filter_var($x, FILTER_VALIDATE_EMAIL)));
    if (function_exists('vsMailSendAttach')) return (bool)vsMailSendAttach($from, $to, $cc, $subject, $text, $files);
    $b = 'vs64' . bin2hex(random_bytes(8)); $enc = fn($s) => '=?UTF-8?B?' . base64_encode($s) . '?=';
    $hdr = 'From: ' . $enc('ВикСейл') . ' <' . $from . ">\r\nReply-To: " . $from . ($cc ? "\r\nCc: " . implode(', ', $cc) : '') . "\r\nMIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=\"" . $b . '"';
    $body = '--' . $b . "\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: base64\r\n\r\n" . chunk_split(base64_encode($text));
    foreach ($files as $f) $body .= '--' . $b . "\r\nContent-Type: " . $f['mime'] . '; name="' . $enc($f['name']) . "\"\r\nContent-Transfer-Encoding: base64\r\nContent-Disposition: attachment; filename=\"" . $enc($f['name']) . "\"\r\n\r\n" . chunk_split(base64_encode($f['bytes']));
    $body .= '--' . $b . "--\r\n";
    return mail($to, $enc($subject), $body, $hdr, '-f' . $from);
}

/* ---------------- резервная копия (отдельный ключ) ---------------- */
function vs64BackupKey(): string { $b = base64_decode((string)getenv('VS_OWNER_BACKUP_KEY'), true); if ($b === false || strlen($b) !== 32) throw new VsOwnerFail('CONFIG', 'Не задан VS_OWNER_BACKUP_KEY'); return $b; }
function vs64BackupDir(): string {
    $d = rtrim((string)getenv('VS_OWNER_BACKUP_DIR'), '/'); if ($d === '' || str_contains($d, '..')) throw new VsOwnerFail('CONFIG', 'Не задана VS_OWNER_BACKUP_DIR');
    if (!is_dir($d) && !@mkdir($d, 0700, true)) throw new VsOwnerFail('CONFIG', 'VS_OWNER_BACKUP_DIR недоступна');
    $root = realpath((string)($_SERVER['DOCUMENT_ROOT'] ?? '')); if ($root && str_starts_with((realpath($d) ?: $d) . '/', rtrim($root, '/') . '/')) throw new VsOwnerFail('CONFIG', 'Резервная копия не может лежать внутри сайта');
    return realpath($d) ?: $d;
}
/** Строки хранилища (поля уже шифром) + файлы (уже шифром) → JSON-строки → ещё раз шифр ключом резервной копии. Хранит 7 последних. */
function vs64VaultBackup(): array {
    $lines = []; $n = 0; $files = 0;
    foreach (vs64Q('SELECT * FROM vs_owner64_vault ORDER BY id')->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $r['payload_enc'] = base64_encode((string)$r['payload_enc']); $lines[] = json_encode(['t' => 'case', 'r' => $r], JSON_UNESCAPED_UNICODE); $n++;
        foreach ((json_decode((string)$r['files_json'], true) ?: []) as $f) { try { $a = vs64EncAbs((string)$f['path']); if (is_file($a)) { $lines[] = json_encode(['t' => 'file', 'p' => $f['path'], 'b' => base64_encode((string)file_get_contents($a))]); $files++; } } catch (Throwable $e) { error_log('owner64 backup file: ' . get_class($e)); } }
    }
    foreach (vs64Q('SELECT * FROM vs_owner64_vault_log ORDER BY id')->fetchAll(PDO::FETCH_ASSOC) as $l) $lines[] = json_encode(['t' => 'log', 'r' => $l], JSON_UNESCAPED_UNICODE);
    $dir = vs64BackupDir(); $name = 'owner64-vault-' . gmdate('Ymd-His') . '.vsb';
    file_put_contents($dir . '/' . $name, vs64SealBytes(implode("\n", $lines), '', vs64BackupKey())); @chmod($dir . '/' . $name, 0600);
    $all = glob($dir . '/owner64-vault-*.vsb') ?: []; sort($all); foreach (array_slice($all, 0, max(0, count($all) - 7)) as $old) @unlink($old);
    return ['cases' => $n, 'files' => $files, 'name' => $name, 'bytes' => (int)filesize($dir . '/' . $name)];
}

}
