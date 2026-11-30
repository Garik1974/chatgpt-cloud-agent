<?php
/**
 * ВикСейл — пакет 64. ПРОВЕРКА КОМПАНИИ ПЕРЕВОДОМ 1 ₽ — АВТОМАТИЧЕСКИ (v1.1, 17.10.2026, правка Игоря).
 * Компания получает код VS-XXXXXX и переводит 1 ₽ со СВОЕГО расчётного счёта на счёт ИП с кодом в назначении.
 * Два бота:
 *   owner_bank_fetch — забирает входящие платежи по API банков пакета 60 («Куда идут деньги», адаптер vsprBankIncoming). Из каждого платежа
 *                      берёт ТОЛЬКО: код VS-… из назначения, ИНН и ОГРН плательщика (если банк их даёт), дату, «сумма = 1,00». Остальное (имя, счёт, банк
 *                      плательщика, другие платежи) — не сохраняется вообще. Платежи без нашего кода — не сохраняются.
 *   owner_bank_match — сверяет принятое с выданными кодами: код + ИНН (+ ОГРН, если есть с двух сторон) + сумма → «реквизиты подтверждены».
 * Запасной путь — файл выписки 1С (загружает Владелец или Бухгалтер), разбирается так же и тоже сохраняет только код/ИНН/ОГРН/дату.
 * Реквизиты для перевода — «Финансы → Реквизиты для проверки 1 ₽» (меняют Владелец/Бухгалтер по коду). Пока не заполнены — способ выключен и скрыт.
 * Деньги: 1 ₽ — плата за услугу проверки по оферте (без НДС, УСН 6 %, доход по дате поступления); учёт — в «Финансах», здесь сумм нет.
 */
declare(strict_types=1);
require_once __DIR__ . '/VsOwnerCore.php';
if (!function_exists('vs64CodeNew')) {

define('VS64_CODE_ABC', 'ACEHKMPTX3479');                                           // без похожих букв/цифр — легко продиктовать бухгалтеру
define('VS64_PAYTO_FIELDS', [
    'name' => ['Получатель', '/^.{5,160}$/u', 'Как в банке: «ИП Фамилия Имя Отчество».'],
    'inn' => ['ИНН получателя', '/^\d{12}$/', '12 цифр ИНН ИП. Из свидетельства или выписки ЕГРИП.'],
    'acc' => ['Расчётный счёт', '/^40802\d{15}$/', '20 цифр, у ИП начинается с 40802. Из договора с банком или интернет-банка → «Реквизиты счёта».'],
    'bank' => ['Банк получателя', '/^.{3,160}$/u', 'Полное название банка из тех же «Реквизитов счёта».'],
    'bik' => ['БИК банка', '/^04\d{7}$/', '9 цифр, начинается с 04. Там же, в «Реквизитах счёта».'],
    'corr' => ['Корреспондентский счёт', '/^301\d{17}$/', '20 цифр, начинается с 301; последние 3 цифры совпадают с последними 3 цифрами БИК.'],
    'purpose' => ['Назначение платежа (шаблон)', '/\{code\}/u', 'Обязательно с {code} — туда подставится код компании. Например: «Оплата проверки компании на ВикСейл по оферте, код {code}. НДС не облагается».'],
]);

/** Реквизиты: «Финансы → Реквизиты для проверки 1 ₽» (vs_owner64_settings 'payto.json'); пока нет — из config (owner64.pay_to). */
function vs64PayTo(): array {
    $s = json_decode((string)(vs64Get('payto.json') ?? ''), true);
    if (!is_array($s)) { $c = function_exists('feature') ? (feature('owner64.pay_to') ?: []) : []; $s = is_array($c) ? $c : []; }
    $out = []; foreach (array_keys(VS64_PAYTO_FIELDS) as $k) $out[$k] = (string)($s[$k] ?? '');
    if ($out['name'] === '') $out['name'] = (function_exists('vsOwnerReq') ? vsOwnerReq()['name_full'] : '');   // 19.10: по умолчанию — конфиг
    if ($out['inn'] === '') $out['inn'] = (function_exists('vsOwnerReq') ? vsOwnerReq()['inn'] : '');
    if ($out['purpose'] === '') $out['purpose'] = 'Оплата проверки компании на ВикСейл по оферте, код {code}. НДС не облагается';
    return $out;
}
/** Готовы ли реквизиты: все поля по формату + корр. счёт сходится с БИК. Нет — способ «1 ₽» выключен и скрыт у пользователей. */
function vs64PayReady(?array $p = null): bool {
    $p = $p ?? vs64PayTo();
    foreach (VS64_PAYTO_FIELDS as $k => $d) if (!preg_match($d[1], $p[$k])) return false;
    return substr($p['corr'], -3) === substr($p['bik'], -3);
}
function vs64PayToSave(array $in, int $by): array {
    $p = []; $err = [];
    foreach (VS64_PAYTO_FIELDS as $k => $d) { $v = trim(preg_replace('/\s+/u', $k === 'name' || $k === 'bank' || $k === 'purpose' ? ' ' : '', (string)($in[$k] ?? '')) ?? ''); if ($v !== '' && !preg_match($d[1], $v)) $err[] = $d[0]; $p[$k] = mb_substr($v, 0, 300); }
    if ($p['corr'] !== '' && $p['bik'] !== '' && substr($p['corr'], -3) !== substr($p['bik'], -3)) $err[] = 'Корр. счёт не сходится с БИК';
    if ($err) throw new VsOwnerFail('BAD_INPUT', 'Проверьте: ' . implode(', ', $err));
    vs64Set('payto.json', json_encode($p, JSON_UNESCAPED_UNICODE), $by);
    return $p;
}
function vs64CodeNew(): string {
    for ($i = 0; $i < 20; $i++) {
        $s = 'VS-'; for ($j = 0; $j < 6; $j++) $s .= VS64_CODE_ABC[random_int(0, strlen(VS64_CODE_ABC) - 1)];
        if (!vs64Q('SELECT 1 FROM vs_owner64_company WHERE code = ?', [$s])->fetchColumn()) return $s;
    }
    throw new VsOwnerFail('SERVER', 'Не получилось создать код');
}
function vs64InnOk(string $inn): bool {
    if (!preg_match('/^(\d{10}|\d{12})$/', $inn)) return false;
    $d = array_map('intval', str_split($inn));
    $ck = function (array $w) use ($d) { $s = 0; foreach ($w as $i => $k) $s += $k * $d[$i]; return $s % 11 % 10; };
    if (strlen($inn) === 10) return $ck([2, 4, 10, 3, 5, 9, 4, 6, 8]) === $d[9];
    return $ck([7, 2, 4, 10, 3, 5, 9, 4, 6, 8]) === $d[10] && $ck([3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8]) === $d[11];
}
function vs64CompanyOn(): bool { return vs64Flag('company_pay') && vs64PayReady(); }
/** Выдать код компании (или вернуть живой). Самозанятым — нельзя (нет расчётного счёта): им проверка документами (52). */
function vs64CompanyCode(int $companyId, int $uid, string $inn, ?string $bizKind, ?string $ogrn = null): array {
    if (!vs64CompanyOn()) throw new VsOwnerFail('OFF', 'Проверка переводом сейчас недоступна');
    if (!in_array($bizKind, ['ul', 'ip'], true)) throw new VsOwnerFail('NOT_BIZ', 'Перевод 1 ₽ — для компаний и ИП с расчётным счётом. Самозанятым — проверка документами.');
    if (!vs64InnOk($inn)) throw new VsOwnerFail('INN', 'В бизнес-профиле нет верного ИНН — заполните его в «Реквизитах»');
    vs64Q("UPDATE vs_owner64_company SET status = 'expired' WHERE company_id = ? AND status = 'issued' AND expires_at < UTC_TIMESTAMP()", [$companyId]);
    $live = vs64Q("SELECT * FROM vs_owner64_company WHERE company_id = ? AND status IN ('issued','found','approved','mismatch') ORDER BY id DESC LIMIT 1", [$companyId])->fetch(PDO::FETCH_ASSOC);
    if ($live) return $live;
    $code = vs64CodeNew();
    vs64Q('INSERT INTO vs_owner64_company (company_id, code, inn, ogrn, status, issued_by, issued_at, expires_at) VALUES (?, ?, ?, ?, \'issued\', ?, UTC_TIMESTAMP(), UTC_TIMESTAMP() + INTERVAL ? DAY)',
        [$companyId, $code, $inn, $ogrn !== null && preg_match('/^\d{13}(\d{2})?$/', $ogrn) ? $ogrn : null, $uid, vs64Num('code_days')]);
    return vs64Q('SELECT * FROM vs_owner64_company WHERE code = ?', [$code])->fetch(PDO::FETCH_ASSOC) ?: [];
}
function vs64PayPurpose(string $code): string { return str_replace('{code}', $code, vs64PayTo()['purpose']); }
function vs64Dmy(string $s): ?string { return preg_match('/^(\d{2})\.(\d{2})\.(\d{4})$/', trim($s), $m) && checkdate((int)$m[2], (int)$m[1], (int)$m[3]) ? $m[3] . '-' . $m[2] . '-' . $m[1] : null; }
function vs64CodeIn(string $purpose): ?string {
    return preg_match('/VS-[' . VS64_CODE_ABC . ']{6}/u', mb_strtoupper(strtr($purpose, ['ВС-' => 'VS-', 'вс-' => 'VS-'])), $m) ? $m[0] : null;
}
/** Принять строку платежа: только код, ИНН, ОГРН, дата, «сумма = 1». Повтор того же платежа — не дублируется (uniq). */
function vs64BankAccept(string $src, string $code, string $inn, ?string $ogrn, ?string $date, bool $sumOk, string $uniq): bool {
    $inn = preg_replace('/\D/', '', $inn) ?? ''; $ogrn = $ogrn !== null ? (preg_replace('/\D/', '', $ogrn) ?: null) : null;
    return vs64Q('INSERT IGNORE INTO vs_owner64_bank_in (uniq, src, code, payer_inn, payer_ogrn, doc_date, sum_ok, received_at) VALUES (?, ?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())',
        [hash('sha256', $uniq), $src, $code, $inn !== '' ? $inn : null, $ogrn, $date, $sumOk ? 1 : 0])->rowCount() > 0;
}

/** Запасной путь: файл выписки 1С. Возвращает ['total','with_code','accepted','from','to']. */
function vs64Parse1C(string $raw): array {
    if (strlen($raw) > 5 * 1048576) throw new VsOwnerFail('TOO_BIG', 'Файл больше 5 МБ');
    if (!str_starts_with(ltrim($raw, "\xEF\xBB\xBF \r\n"), '1CClientBankExchange')) throw new VsOwnerFail('BAD_FILE', 'Это не выписка в формате 1С (первая строка — 1CClientBankExchange)');
    if (preg_match('/[\x00-\x08\x0E-\x1F]/', $raw)) throw new VsOwnerFail('BAD_FILE', 'В файле есть двоичные данные');
    if (!mb_check_encoding($raw, 'UTF-8')) $raw = (string)mb_convert_encoding($raw, 'UTF-8', 'Windows-1251');
    $our = vs64PayTo()['inn']; $total = 0; $wc = 0; $acc = 0; $from = $to = null;
    if (preg_match('/^ДатаНачала=(\d{2}\.\d{2}\.\d{4})/mu', $raw, $m)) $from = vs64Dmy($m[1]);
    if (preg_match('/^ДатаКонца=(\d{2}\.\d{2}\.\d{4})/mu', $raw, $m)) $to = vs64Dmy($m[1]);
    if (preg_match_all('/^СекцияДокумент=[^\r\n]*\r?\n(.*?)^КонецДокумента/msu', $raw, $docs)) foreach ($docs[1] as $body) {
        $f = [];
        foreach (preg_split('/\r?\n/', $body) as $l) { $p = strpos($l, '='); if ($p !== false) $f[substr($l, 0, $p)] = trim(substr($l, $p + 1)); }
        if ((preg_replace('/\D/', '', $f['ПолучательИНН'] ?? '') ?? '') !== $our) continue;
        $total++;
        $code = vs64CodeIn((string)($f['НазначениеПлатежа'] ?? '')); if ($code === null) continue;                  // чужие платежи — дальше не читаются
        $wc++;
        if (vs64BankAccept('1c', $code, (string)($f['ПлательщикИНН'] ?? ''), null, vs64Dmy((string)($f['Дата'] ?? '')), abs((float)str_replace(',', '.', (string)($f['Сумма'] ?? '0')) - 1.0) < 0.001,
            '1c|' . ($f['Номер'] ?? '') . '|' . ($f['Дата'] ?? '') . '|' . $code)) $acc++;
    }
    return ['total' => $total, 'with_code' => $wc, 'accepted' => $acc, 'from' => $from, 'to' => $to];
}
/** Бот owner_bank_fetch: банк по API (адаптер пакета 60). null — адаптера нет (тогда — только файл 1С). */
function vs64BankFetch(): ?array {
    if (!function_exists('vsprBankIncoming')) return null;                               // АДАПТЕР 60: входящие по всем подключённым счетам ИП
    $since = (string)(vs64Get('bank.cursor') ?? gmdate('Y-m-d', time() - 3 * 86400));
    $list = vsprBankIncoming($since, gmdate('Y-m-d'));
    $total = 0; $wc = 0; $acc = 0;
    foreach ((array)$list as $p) {
        $total++; $code = vs64CodeIn((string)($p['purpose'] ?? '')); if ($code === null) continue;
        $wc++;
        if (vs64BankAccept('api', $code, (string)($p['payer_inn'] ?? ''), isset($p['payer_ogrn']) ? (string)$p['payer_ogrn'] : null, isset($p['date']) ? substr((string)$p['date'], 0, 10) : null,
            abs((float)($p['amount'] ?? 0) - 1.0) < 0.001, 'api|' . ($p['id'] ?? (($p['doc_no'] ?? '') . '|' . ($p['date'] ?? ''))) . '|' . $code)) $acc++;
    }
    vs64Set('bank.cursor', gmdate('Y-m-d', time() - 86400));                         // день назад — запас на поздние проводки
    vs64Set('bank.last_fetch', gmdate('Y-m-d H:i:s'));
    return ['total' => $total, 'with_code' => $wc, 'accepted' => $acc];
}
/** Бот owner_bank_match: сверка принятого с кодами. */
function vs64BankMatch(): int {
    $n = 0;
    foreach (vs64Q('SELECT * FROM vs_owner64_bank_in WHERE done_at IS NULL ORDER BY id LIMIT 200')->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $c = vs64Q("SELECT * FROM vs_owner64_company WHERE code = ? AND status IN ('issued','expired')", [$r['code']])->fetch(PDO::FETCH_ASSOC);
        if (!$c) { vs64Q('UPDATE vs_owner64_bank_in SET done_at = UTC_TIMESTAMP(), result = \'no_code\' WHERE id = ?', [(int)$r['id']]); continue; }
        $late = strtotime($c['expires_at'] . ' UTC') < time() - 3 * 86400;
        $m = ['code' => 'ok', 'inn' => $r['payer_inn'] === $c['inn'] ? 'ok' : 'bad', 'sum' => (int)$r['sum_ok'] ? 'ok' : 'bad', 'term' => $late ? 'bad' : 'ok'];
        if ($r['payer_ogrn'] && $c['ogrn']) $m['ogrn'] = $r['payer_ogrn'] === $c['ogrn'] ? 'ok' : 'bad';
        $good = !in_array('bad', $m, true);
        vs64Q('UPDATE vs_owner64_company SET status = ?, found_at = UTC_TIMESTAMP(), payer_inn = ?, payer_ogrn = ?, doc_date = ?, sum_ok = ?, match_json = ? WHERE id = ?',
            [$good ? 'found' : 'mismatch', $r['payer_inn'], $r['payer_ogrn'], $r['doc_date'], (int)$r['sum_ok'], json_encode($m), (int)$c['id']]);
        vs64Q('UPDATE vs_owner64_bank_in SET done_at = UTC_TIMESTAMP(), result = ? WHERE id = ?', [$good ? 'ok' : 'mismatch', (int)$r['id']]);
        if ($good) { vs64CompanyApprove((int)$c['id'], 0, 'платёж найден ботом: код, ИНН' . (isset($m['ogrn']) ? ', ОГРН' : '') . ' и сумма совпали'); $n++; }
        else vs64Alert('bank_unmatched', ['item' => $r['code'], 'what' => implode(', ', array_keys(array_filter($m, fn($x) => $x === 'bad')))]);
    }
    vs64Q('DELETE FROM vs_owner64_bank_in WHERE done_at IS NOT NULL AND done_at < UTC_TIMESTAMP() - INTERVAL 30 DAY');   // принятые строки — 30 дней, потом в деле компании
    return $n;
}
/** Подтвердить компанию: шаг к значку «Проверенная компания» (52/59). Дело — в хранилище. */
function vs64CompanyApprove(int $id, int $by, string $why): void {
    vs64Q("UPDATE vs_owner64_company SET status = 'approved', decided_by = ?, decided_at = UTC_TIMESTAMP(), reason = ? WHERE id = ?", [$by, mb_substr($why, 0, 300), $id]);
    $c = vs64Q('SELECT * FROM vs_owner64_company WHERE id = ?', [$id])->fetch(PDO::FETCH_ASSOC); if (!$c) return;
    try {
        vs64Q('INSERT INTO vs_biz_company_meta (company_id, verified_at) VALUES (?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE verified_at = COALESCE(verified_at, UTC_TIMESTAMP())', [(int)$c['company_id']]);   // АДАПТЕР 59
        if (function_exists('vsBizBadgeEvaluate')) vsBizBadgeEvaluate((int)$c['company_id']);
    } catch (Throwable $e) { error_log('owner64 company meta: ' . get_class($e)); }
    try { if (function_exists('vs64VaultFromCompany')) vs64VaultFromCompany($c); } catch (Throwable $e) { error_log('owner64 company vault: ' . get_class($e)); }
    if (function_exists('vsNotifyUser')) { try { vsNotifyUser((int)$c['company_id'], 'Реквизиты компании подтверждены', 'Перевод 1 ₽ найден, ИНН совпал. Значок «Проверенная компания» появится, когда выполнены остальные условия.', '/account/business/verify/'); } catch (Throwable $e) { error_log('owner64 notify: ' . get_class($e)); } }
}

}
