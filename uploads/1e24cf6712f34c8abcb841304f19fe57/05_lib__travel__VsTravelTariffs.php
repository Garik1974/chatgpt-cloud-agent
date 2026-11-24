<?php
/**
 * ВикСейл — пакет 72 «Путешествия». ТАРИФЫ ПАРТНЁРОВ без ручного ввода (задание Игоря 19.10).
 * Человек «разговаривает» с ботом в карточке партнёра: закидывает файл (PDF, DOCX, TXT) или вставляет текст письма.
 *  1) Файл — только через щит документов (п. 45): этап 1 здесь, этап 2 — бот «Проверка документов»; разбор — ТОЛЬКО после «чисто».
 *     Старый .doc — вежливый отказ («пришлите PDF или DOCX»). DOCX разбирается как zip + xml БЕЗ XML-парсера (нет XXE), с макросами — отказ, zip-бомба — отказ.
 *  2) Бот «Тарифы» (правила А) находит: модель (процент / фикс), ставки по видам, холд, минимальную выплату, cookie, сроки и порядок выплат, способ подключения.
 *  3) Бот «Сверка» (правила Б — другой способ) разбирает тот же текст независимо. Не совпало — тревога, применять можно только с отметкой «проверено вручную».
 *  4) Человеку — карточка «было → стало» и ответ бота. ПРИМЕНЯЕТ ТОЛЬКО Бухгалтер или Владелец кнопкой, с кодом из письма. Никаких автоприменений.
 * Распознавание — правилами на PHP. Нейросеть — только если подключена (выключатель travel.ai_tariffs, по умолчанию ВЫКЛ), только через НАШ сервер,
 * российская по умолчанию (АДАПТЕР vsAiExtract), и только текст БЕЗ персональных данных (вычищаются до отправки).
 */
declare(strict_types=1);
// Functions below are registered at compile time; only a runtime constant can test prior initialization.
if (defined('VSTR_T_TF')) return;

const VSTR_T_TF = 'vs_travel_tariff';
const VSTR_TF_KINDS = ['avia' => ['авиа', 'авиабилет', 'перелёт', 'перелет', 'рейс', 'самолёт', 'самолет'], 'rail' => ['ж/д', 'жд', 'железнодорож', 'поезд'],
    'bus' => ['автобус'], 'stay' => ['отел', 'гостиниц', 'жиль', 'проживан', 'размещен']];

/* ---------------- файлы: DOCX и TXT ---------------- */
/** DOCX как zip + xml. $deep — этап 2: прочитать КАЖДЫЙ файл архива с лимитом (настоящий размер, а не заявленный), проверить CRC. null — чисто, иначе причина. */
function vstrDocxCheck(string $path, bool $deep = false): ?string {
    if (!class_exists('ZipArchive')) return 'на сервере нет модуля zip — пришлите PDF или текст';
    $z = new ZipArchive();
    if ($z->open($path, ZipArchive::CHECKCONS) !== true) return 'файл повреждён — пришлите заново или PDF';
    $n = $z->numFiles; if ($n < 3 || $n > 300) { $z->close(); return 'необычная структура файла'; }
    $total = 0; $hasDoc = false; $hasCt = false;
    for ($i = 0; $i < $n; $i++) {
        $st = $z->statIndex($i); $name = (string)$st['name']; $low = strtolower($name);
        if (str_contains($name, '..') || $name[0] === '/' || str_contains($name, '\\')) { $z->close(); return 'недопустимые пути внутри файла'; }
        if (preg_match('~vbaproject|vbadata|\.bin$|activex|/embeddings/|\.(exe|dll|js|vbs|ps1|bat|cmd|scr|jar|hta)$~', $low)) { $z->close(); return 'в документе есть макросы или встроенные объекты — сохраните как обычный DOCX без макросов или как PDF'; }
        $size = (int)$st['size']; $comp = max(1, (int)$st['comp_size']); $total += $size;
        if ($size > 20971520 || $total > 31457280 || $size / $comp > 100) { $z->close(); return 'подозрение на «zip-бомбу» (слишком сильное сжатие)'; }
        if ($low === 'word/document.xml') $hasDoc = true;
        if ($low === '[content_types].xml') $hasCt = true;
    }
    if (!$hasDoc || !$hasCt) { $z->close(); return 'это не документ Word (DOCX)'; }
    $ct = (string)$z->getFromName('[Content_Types].xml', 1048576);
    if (stripos($ct, 'macroEnabled') !== false || stripos($ct, 'vbaProject') !== false) { $z->close(); return 'документ с макросами — не принимаем'; }
    for ($i = 0; $i < $n; $i++) {                                                                  // xml: без DOCTYPE/ENTITY (нет XXE), без внешних подключений кроме гиперссылок
        $name = (string)$z->getNameIndex($i);
        if (!preg_match('~\.(xml|rels)$~i', $name)) continue;
        $x = $deep ? vstrZipRead($z, $i, 20971520) : (string)$z->getFromIndex($i, 2097152);
        if ($x === null) { $z->close(); return 'подозрение на «zip-бомбу»'; }
        if (stripos($x, '<!DOCTYPE') !== false || stripos($x, '<!ENTITY') !== false) { $z->close(); return 'внутри документа запрещённые XML-объявления'; }
        if (preg_match_all('~<Relationship\b[^>]*TargetMode="External"[^>]*>~i', $x, $m)) foreach ($m[0] as $rel)
            if (!preg_match('~/hyperlink"~i', $rel)) { $z->close(); return 'документ подключает внешние файлы или шаблоны — сохраните без них'; }
        if (preg_match(VSTR_POLY_RX, $x) && !preg_match('~\.rels$~i', $name)) { $z->close(); return 'внутри документа спрятан код'; }
    }
    if ($deep) for ($i = 0; $i < $n; $i++) if (vstrZipRead($z, $i, 20971520) === null) { $z->close(); return 'файл внутри архива повреждён или раздувается при распаковке'; }
    $z->close();
    return null;
}
/** Прочитать файл из архива потоком, не больше $max байт (защита от «бомбы»: настоящий размер, а не заявленный). */
function vstrZipRead(ZipArchive $z, int $i, int $max): ?string {
    $fp = $z->getStream((string)$z->getNameIndex($i)); if (!$fp) return null;
    $out = ''; while (!feof($fp)) { $out .= (string)fread($fp, 65536); if (strlen($out) > $max) { fclose($fp); return null; } }
    fclose($fp); return $out;
}
/** TXT: до 1 МБ, без нулевых байтов, UTF-8 (или cp1251 — переводится), без встроенного кода. null — чисто. */
function vstrTxtCheck(string $raw): ?string {
    if (strlen($raw) > 1048576) return 'текстовый файл больше 1 МБ';
    if (str_contains($raw, "\0")) return 'это не текстовый файл';
    $t = mb_check_encoding($raw, 'UTF-8') ? $raw : (string)mb_convert_encoding($raw, 'UTF-8', 'Windows-1251');
    if (preg_match(VSTR_POLY_RX, $t)) return 'в тексте спрятан код';
    if (preg_match(VSTR_SECRET_RX, $t)) return 'в тексте найден ключ или токен — удалите его';
    return null;
}
/** Этап 1 для тарифа: PDF / DOCX / TXT. Возвращает id документа (карантин), разбор — после этапа 2. */
function vstrTariffDocStage1(array $f, int $partnerId): int {
    if (($f['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_OK || !is_uploaded_file((string)($f['tmp_name'] ?? ''))) throw new DomainException('Файл не получен — попробуйте ещё раз');
    $tmp = (string)$f['tmp_name']; $size = (int)filesize($tmp);
    $ext = strtolower(pathinfo((string)($f['name'] ?? ''), PATHINFO_EXTENSION));
    $fh = fopen($tmp, 'rb'); $head = (string)fread($fh, 16); fclose($fh);
    $kind = vstrDocKind($head);
    if ($kind === 'doc_old' || $ext === 'doc') throw new DomainException('Старый формат .doc не принимаем — сохраните, пожалуйста, как PDF или DOCX (Файл → Сохранить как) и загрузите снова');
    if ($ext === 'txt' && $kind === null) $kind = 'txt';
    if (!in_array($kind, ['pdf', 'docx', 'txt'], true) || !in_array($ext, ['pdf', 'docx', 'txt'], true) || $kind !== $ext) throw new DomainException('Для тарифов принимаем PDF, DOCX или TXT (или вставьте текст письма)');
    if ($kind === 'pdf' && $size > max(1, vstrNum('doc_pdf_mb')) * 1048576) throw new DomainException('PDF больше ' . vstrNum('doc_pdf_mb') . ' МБ — вставьте текст письма или пришлите полегче');
    if ($size > 10485760 || $size < 20) throw new DomainException('Файл пустой или больше 10 МБ');
    $raw = (string)file_get_contents($tmp);
    if (preg_match(VSTR_SECRET_RX, $raw)) throw new DomainException('В файле найден ключ или токен доступа — удалите его и загрузите снова');
    $err = $kind === 'docx' ? vstrDocxCheck($tmp) : ($kind === 'txt' ? vstrTxtCheck($raw) : vstrPdfCheck($raw));
    if ($err !== null) throw new DomainException('Файл не прошёл проверку: ' . $err);
    $av = vstrAv($tmp); if ($av === 'infected') throw new DomainException('Антивирус нашёл угрозу — файл не принят');
    $store = bin2hex(random_bytes(20));
    if (!move_uploaded_file($tmp, vstrDocDir('q') . '/' . $store)) throw new DomainException('Не удалось сохранить файл');
    $name = mb_substr(preg_replace('/[^\p{L}\p{N} ._()-]+/u', '_', (string)($f['name'] ?? 'тариф')) ?? 'тариф', 0, 120);
    vstrExec('INSERT INTO ' . VSTR_T_DOC . " (company_id, purpose, partner_id, orig_name, store_name, kind, size_b, sha256, st, s1_json) VALUES (0, 'tariff', ?, ?, ?, ?, ?, ?, 's1_ok', ?)",
        [$partnerId, $name, $store, $kind, $size, hash('sha256', $raw), json_encode(['type' => $kind, 'size' => $size, 'av' => $av ?? 'не подключён'], JSON_UNESCAPED_UNICODE)]);
    return (int)vstrDb()->lastInsertId();
}
/** Проверка PDF этапа 1 (для тарифов): та же, что для документов компаний. null — чисто. */
function vstrPdfCheck(string $raw): ?string {
    if (strncmp($raw, '%PDF-', 5) !== 0 || strpos(substr($raw, -2048), '%%EOF') === false) return 'PDF повреждён';
    $err = null; $inf = vstrPdfInflate($raw, $err); if ($err) return $err;
    $txt = vstrPdfNames($raw . $inf); $hit = [];
    foreach (VSTR_PDF_DENY as $name => $t) if (preg_match('~/' . $name . '(?![A-Za-z0-9])~', $txt)) $hit[$t] = 1;
    if ($hit) return 'в PDF есть: ' . implode(', ', array_keys($hit));
    if (preg_match(VSTR_POLY_RX, $txt) || preg_match(VSTR_SECRET_RX, $inf)) return 'встроенный код или ключ';
    return null;
}
/** Текст из «чистого» файла. PDF — простое извлечение (строки текста из страниц); если не вышло — просим вставить текст письма. */
function vstrTariffText(array $d): string {
    $path = vstrDocDir('clean') . '/' . $d['store_name']; if (!is_file($path)) return '';
    if ($d['kind'] === 'txt') { $r = (string)file_get_contents($path, false, null, 0, 1048576); return mb_check_encoding($r, 'UTF-8') ? $r : (string)mb_convert_encoding($r, 'UTF-8', 'Windows-1251'); }
    if ($d['kind'] === 'docx') {
        $z = new ZipArchive(); if ($z->open($path) !== true) return '';
        $x = (string)$z->getFromName('word/document.xml', 20971520); $z->close();
        $x = preg_replace(['~</w:p>~', '~<w:tab/>~', '~<w:br/>~'], ["\n", "\t", "\n"], $x) ?? '';
        return html_entity_decode(strip_tags($x), ENT_QUOTES | ENT_XML1, 'UTF-8');                    // без XML-парсера — XXE невозможна
    }
    if (function_exists('vsPdfToText')) { $t = (string)vsPdfToText($path); if ($t !== '') return $t; }    // АДАПТЕР: pdftotext на сервере, если есть
    $raw = (string)file_get_contents($path); $err = null; $all = $raw . vstrPdfInflate($raw, $err); $out = '';
    if (preg_match_all('~\((?:\\\\.|[^\\\\)])*\)\s*Tj|\[(?:[^\]]*)\]\s*TJ~s', $all, $m)) foreach ($m[0] as $op) {
        if (preg_match_all('~\(((?:\\\\.|[^\\\\)])*)\)~s', $op, $ss)) foreach ($ss[1] as $str)
            $out .= stripcslashes($str); $out .= ' ';
    }
    $out = mb_check_encoding($out, 'UTF-8') ? $out : (string)mb_convert_encoding($out, 'UTF-8', 'Windows-1251');
    return preg_match_all('/\p{L}/u', $out) > 40 ? $out : '';
}
/** Убрать персональные данные и контакты до хранения и до любой нейросети: почты, телефоны, ИНН/счета/карты. */
function vstrTariffScrub(string $t): string {
    $t = preg_replace('~[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}~', '[почта]', $t) ?? $t;
    $t = preg_replace('~(\+7|8)[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}~', '[телефон]', $t) ?? $t;
    $t = preg_replace('~\b\d{16,20}\b|\b\d{4}(?:\s\d{4}){3}\b~', '[номер]', $t) ?? $t;
    return mb_substr(trim(preg_replace("~[ \t]+~", ' ', $t) ?? $t), 0, 60000);
}

/* ---------------- разбор: правила А (бот «Тарифы») ---------------- */
function vstrNum1(string $v): float { return (float)str_replace([' ', ' ', ','], ['', '', '.'], $v); }
function vstrTariffParseA(string $text): array {
    $t = mb_strtolower(str_replace('ё', 'е', $text));
    $r = ['model' => null, 'rates' => [], 'cpa_rub' => null, 'hold_days' => null, 'min_payout_rub' => null, 'cookie_days' => null, 'payout_terms' => null, 'connect_terms' => null, 'found' => 0];
    // проценты: «… авиабилет… 1,2 %» в окне 60 знаков до числа
    if (preg_match_all('~([^%\n]{0,60}?)(\d{1,2}(?:[.,]\d{1,2})?)\s*%~u', $t, $m, PREG_SET_ORDER)) foreach ($m as $x) {
        $ctx = $x[1]; $v = vstrNum1($x[2]); if ($v <= 0 || $v > 50) continue;
        if (preg_match('~ндс|налог|ндфл|скидк|кэшбэк|кешбэк|купон~u', $ctx)) continue;
        foreach (VSTR_TF_KINDS as $k => $words) foreach ($words as $w) if (str_contains($ctx, $w)) { $r['rates'][$k] ??= $v; break 2; }
        if (preg_match('~комисс|вознагражд|ставк|от стоимост|от суммы|от брони|от заказ~u', $ctx) && !$r['rates']) $r['rates']['all'] = $v;
    }
    if (preg_match('~(\d[\d  ]{0,6}(?:[.,]\d{1,2})?)\s*(?:₽|руб)[^\n.]{0,40}(?:за (?:каждый )?(?:заказ|бронирован|билет|бронь)|за подтвержден)~u', $t, $m)
        || preg_match('~(?:фикс\w*|фиксированн\w+)[^\n.]{0,40}?(\d[\d  ]{0,6}(?:[.,]\d{1,2})?)\s*(?:₽|руб)~u', $t, $m)) $r['cpa_rub'] = vstrNum1($m[1]);
    $r['model'] = $r['cpa_rub'] !== null ? ($r['rates'] ? 'mixed' : 'cpa') : ($r['rates'] ? 'pct' : null);
    if (preg_match('~(?:холд\w*|hold|период подтвержден\w*|подтвержда\w+ в течение)[^\d\n]{0,30}(\d{1,3})\s*(?:дн|сут|календарн)~u', $t, $m)) $r['hold_days'] = (int)$m[1];
    if (preg_match('~минимальн\w*\s+(?:сумм\w+\s+)?(?:выплат\w*|вывод\w*)[^\d\n]{0,30}(\d[\d  ]{0,9})\s*(?:₽|руб)~u', $t, $m)) $r['min_payout_rub'] = (int)vstrNum1($m[1]);
    if (preg_match('~(?:cookie|куки)[^\d\n]{0,25}(\d{1,3})\s*(?:дн|сут)~u', $t, $m)) $r['cookie_days'] = (int)$m[1];
    if (preg_match('~(раз в месяц|ежемесячно|еженедельно|раз в неделю|с \d{1,2} по \d{1,2} число|до \d{1,2} числа)[^\n.]{0,60}~u', $t, $m)) $r['payout_terms'] = mb_substr(trim($m[0]), 0, 200);
    $c = []; foreach (['ссылк' => 'ссылка с меткой', 'виджет' => 'виджет', 'форм' => 'форма поиска', 'api' => 'API', 'white label' => 'white label', 'вайт лейбл' => 'white label'] as $w => $lab) if (str_contains($t, $w)) $c[$lab] = 1;
    if ($c) $r['connect_terms'] = implode(', ', array_keys($c));
    $r['found'] = count($r['rates']) + (int)($r['cpa_rub'] !== null) + (int)($r['hold_days'] !== null) + (int)($r['min_payout_rub'] !== null) + (int)($r['cookie_days'] !== null);
    return $r;
}
/* ---------------- разбор: правила Б (бот «Сверка», независимо: по предложениям и словарю) ---------------- */
function vstrTariffParseB(string $text): array {
    $r = ['model' => null, 'rates' => [], 'cpa_rub' => null, 'hold_days' => null, 'min_payout_rub' => null, 'cookie_days' => null];
    $sent = preg_split('~(?<=[.;!?\n])\s+~u', mb_strtolower(str_replace('ё', 'е', $text))) ?: [];
    foreach ($sent as $s) {
        $tok = preg_split('~\s+~u', trim($s)) ?: []; $kind = null; $num = null;
        foreach ($tok as $i => $w) {
            foreach (VSTR_TF_KINDS as $k => $words) foreach ($words as $kw) if (str_starts_with($w, $kw) || $w === $kw) $kind = $k;
            if (preg_match('~^(\d{1,2}(?:[.,]\d{1,2})?)%?$~u', $w, $mm) && (str_ends_with($w, '%') || str_starts_with((string)($tok[$i + 1] ?? ''), '%'))) {
                if (preg_match('~ндс|налог|ндфл|скидк|кэшбэк|кешбэк|купон~u', $s)) continue;
                $num = vstrNum1($mm[1]); if ($num > 0 && $num <= 50) { $key = $kind ?? ((preg_match('~комисс|вознагражд|ставк~u', $s) && !$r['rates']) ? 'all' : null); if ($key) $r['rates'][$key] ??= $num; }
            }
        }
        if ($r['hold_days'] === null && preg_match('~холд|hold|период подтвержд|подтвержда\w+ в течение~u', $s) && preg_match('~(\d{1,3})\s*(?:дн|сут|календарн)~u', $s, $q)) $r['hold_days'] = (int)$q[1];
        if ($r['min_payout_rub'] === null && preg_match('~минимальн~u', $s) && preg_match('~выплат|вывод~u', $s) && preg_match('~(\d[\d  ]*)\s*(?:₽|руб)~u', $s, $q)) $r['min_payout_rub'] = (int)vstrNum1($q[1]);
        if ($r['cookie_days'] === null && preg_match('~cookie|куки~u', $s) && preg_match('~(\d{1,3})\s*(?:дн|сут)~u', $s, $q)) $r['cookie_days'] = (int)$q[1];
        if ($r['cpa_rub'] === null && preg_match('~фикс|за (?:каждый )?(?:заказ|бронирован|билет|бронь)|за подтвержден~u', $s) && preg_match('~(\d[\d  ]*(?:[.,]\d{1,2})?)\s*(?:₽|руб)~u', $s, $q) && !preg_match('~минимальн~u', $s)) $r['cpa_rub'] = vstrNum1($q[1]);
    }
    $r['model'] = $r['cpa_rub'] !== null ? ($r['rates'] ? 'mixed' : 'cpa') : ($r['rates'] ? 'pct' : null);
    return $r;
}
/** Совпали ли выводы ботов (ставки ±0,01 п.п., остальное — точно). Возврат: [согласны?, список расхождений]. */
function vstrTariffAgree(array $a, array $b): array {
    $d = [];
    foreach (['model', 'cpa_rub', 'hold_days', 'min_payout_rub', 'cookie_days'] as $k) if (($a[$k] ?? null) != ($b[$k] ?? null)) $d[] = $k;
    $ks = array_unique(array_merge(array_keys($a['rates'] ?? []), array_keys($b['rates'] ?? [])));
    foreach ($ks as $k) if (abs((float)($a['rates'][$k] ?? -1) - (float)($b['rates'][$k] ?? -1)) > 0.01) $d[] = 'ставка ' . $k;
    return [!$d, $d];
}
const VSTR_TF_LBL = ['model' => 'Модель', 'avia' => 'Ставка авиа, %', 'rail' => 'Ставка ж/д, %', 'bus' => 'Ставка автобусы, %', 'stay' => 'Ставка жильё, %', 'all' => 'Ставка (для всех), %',
    'cpa_rub' => 'Фикс за заказ, ₽', 'hold_days' => 'Холд, дней', 'min_payout_rub' => 'Минимальная выплата, ₽', 'cookie_days' => 'Cookie, дней', 'payout_terms' => 'Выплаты', 'connect_terms' => 'Подключение'];
/** «Было → стало» по текущим настройкам партнёра. */
function vstrTariffDiff(array $p, array $prop): array {
    $rates = json_decode((string)($p['rates_json'] ?? '{}'), true) ?: [];
    $was = ['model' => $p['reward_model'] ?? null, 'cpa_rub' => isset($rates['cpa_rub']) ? (float)$rates['cpa_rub'] : null, 'hold_days' => $p['hold_days'] !== null ? (int)$p['hold_days'] : null,
        'min_payout_rub' => isset($p['min_payout_kop']) ? intdiv((int)$p['min_payout_kop'], 100) : null, 'cookie_days' => $p['cookie_days'] !== null ? (int)$p['cookie_days'] : null,
        'payout_terms' => $p['payout_terms'] ?? null, 'connect_terms' => $p['connect_terms'] ?? null];
    foreach (['avia', 'rail', 'bus', 'stay', 'all'] as $k) $was[$k] = isset($rates[$k]) ? (float)$rates[$k] : null;
    $now = ['model' => $prop['model'], 'cpa_rub' => $prop['cpa_rub'], 'hold_days' => $prop['hold_days'], 'min_payout_rub' => $prop['min_payout_rub'], 'cookie_days' => $prop['cookie_days'],
        'payout_terms' => $prop['payout_terms'] ?? null, 'connect_terms' => $prop['connect_terms'] ?? null] + array_map('floatval', $prop['rates'] ?? []);
    $out = [];
    foreach (VSTR_TF_LBL as $k => $lab) { if (!array_key_exists($k, $now) || $now[$k] === null) continue; if ((string)($was[$k] ?? '') !== (string)$now[$k]) $out[] = ['k' => $k, 't' => $lab, 'was' => $was[$k] ?? null, 'now' => $now[$k]]; }
    return $out;
}
/** Ответ бота человеку (простыми словами). */
function vstrTariffReply(array $prop, array $diff, ?bool $agree, array $why = []): string {
    if (!$prop['found'] && !$prop['payout_terms'] && !$prop['connect_terms']) return 'Не нашёл в тексте ставок, холда и выплат. Вставьте текст письма с условиями или пришлите PDF/DOCX с тарифами.';
    $f = fn($v) => is_float($v) ? str_replace('.', ',', rtrim(rtrim(number_format($v, 2, '.', ''), '0'), '.')) : (string)$v;
    $got = [];
    foreach ($prop['rates'] as $k => $v) $got[] = (['avia' => 'авиа', 'rail' => 'ж/д', 'bus' => 'автобусы', 'stay' => 'жильё', 'all' => 'все виды'][$k] ?? $k) . ' ' . $f($v) . ' %';
    if ($prop['cpa_rub'] !== null) $got[] = 'фикс ' . $f($prop['cpa_rub']) . ' ₽ за заказ';
    if ($prop['hold_days'] !== null) $got[] = 'холд ' . $prop['hold_days'] . ' дн.';
    if ($prop['min_payout_rub'] !== null) $got[] = 'минимальная выплата ' . number_format($prop['min_payout_rub'], 0, ',', ' ') . ' ₽';
    if ($prop['cookie_days'] !== null) $got[] = 'cookie ' . $prop['cookie_days'] . ' дн.';
    if ($prop['payout_terms']) $got[] = 'выплаты: ' . $prop['payout_terms'];
    $s = 'Понял: ' . implode('; ', $got) . '.';
    $s .= $diff ? ' Предлагаю изменить: ' . implode('; ', array_map(fn($x) => $x['t'] . ' ' . ($x['was'] === null || $x['was'] === '' ? '—' : $f($x['was'])) . ' → ' . $f($x['now']), $diff)) . '.' : ' Всё совпадает с тем, что уже записано — менять нечего.';
    if ($agree === true) $s .= ' Второй бот («Сверка») разобрал независимо — совпало.';
    elseif ($agree === false) $s .= ' Второй бот («Сверка») понял иначе (' . implode(', ', $why) . ') — проверьте глазами, применять только с отметкой «проверено вручную».';
    return mb_substr($s . ' Применить может Бухгалтер или Владелец кнопкой.', 0, 1500);
}
/** Бот «Тарифы» (правила А): разбор сообщения, «было → стало», черновик ответа. Нейросеть — только если включена и подключена; текст уже без персональных данных. */
function vstrTariffProcess(int $tid): void {
    $t = vstrRow('SELECT t.*, p.reward_model, p.rates_json, p.hold_days, p.min_payout_kop, p.cookie_days, p.payout_terms, p.connect_terms FROM ' . VSTR_T_TF . ' t JOIN ' . VSTR_T_PA . ' p ON p.id = t.partner_id WHERE t.id = ?', [$tid]);
    if (!$t || $t['st'] !== 'new') return;
    $text = (string)$t['body'];
    $a = vstrTariffParseA($text);
    if (!$a['found'] && vstrFlag('ai_tariffs') && function_exists('vsAiExtract')) {                 // АДАПТЕР: российская нейросеть через наш сервер, вход — уже вычищенный текст
        try { $ai = vsAiExtract('travel_tariff', $text); if (is_array($ai)) $a = array_merge($a, array_intersect_key($ai, $a)); } catch (Throwable $e) { error_log('travel72 ai: ' . $e->getMessage()); }
    }
    $diff = vstrTariffDiff($t, $a);
    vstrExec('UPDATE ' . VSTR_T_TF . " SET st = 'parsed', proposal_json = ?, agree = NULL, reply = ? WHERE id = ? AND st = 'new'",
        [json_encode($a + ['diff' => $diff], JSON_UNESCAPED_UNICODE), vstrTariffReply($a, $diff, null), $tid]);
}
/** Бот «Сверка» (правила Б, независимо): разбирает тот же текст по-своему и сравнивает с ботом «Тарифы». Не совпало — пометка и тревога. */
function vstrTariffCheck(int $tid): ?bool {
    $t = vstrRow('SELECT * FROM ' . VSTR_T_TF . " WHERE id = ? AND st = 'parsed' AND agree IS NULL", [$tid]);
    if (!$t) return null;
    $a = json_decode((string)$t['proposal_json'], true) ?: []; $b = vstrTariffParseB((string)$t['body']);
    [$ok, $why] = vstrTariffAgree($a, $b);
    vstrExec('UPDATE ' . VSTR_T_TF . ' SET check_json = ?, agree = ?, reply = ? WHERE id = ?',
        [json_encode($b, JSON_UNESCAPED_UNICODE), $ok ? 1 : 0, vstrTariffReply($a, $a['diff'] ?? [], $ok, $why), $tid]);
    if (!$ok) { vstrFlagAdd('tariff', 0, 0, 'sverka', 'Тариф №' . $tid . ' партнёра №' . $t['partner_id'] . ': боты «Тарифы» и «Сверка» поняли по-разному (' . implode(', ', $why) . '). Проверить глазами.');
        vstrAlert('travel.tariff_mismatch', ['tariff' => $tid]); }
    return $ok;
}
/** Применить предложение (только человек: Бухгалтер или Владелец). */
function vstrTariffApply(int $tid, int $adminId, bool $manualOk): array {
    $t = vstrRow('SELECT * FROM ' . VSTR_T_TF . " WHERE id = ? AND st = 'parsed'", [$tid]) ?? throw new DomainException('Нечего применять — сообщение ещё не разобрано или уже решено');
    if ((int)$t['agree'] !== 1 && !$manualOk) throw new DomainException('Боты поняли тариф по-разному — сверьте глазами и отметьте «проверено вручную»');
    $p = vstrRow('SELECT * FROM ' . VSTR_T_PA . ' WHERE id = ?', [$t['partner_id']]) ?? throw new DomainException('Партнёр не найден');
    $a = json_decode((string)$t['proposal_json'], true) ?: [];
    $rates = json_decode((string)($p['rates_json'] ?? '{}'), true) ?: [];
    foreach ($a['rates'] ?? [] as $k => $v) $rates[$k] = (float)$v;
    if (($a['cpa_rub'] ?? null) !== null) $rates['cpa_rub'] = (float)$a['cpa_rub'];
    $before = array_intersect_key($p, array_flip(['reward_model', 'rates_json', 'hold_days', 'min_payout_kop', 'cookie_days', 'payout_terms', 'connect_terms', 'pct_hint']));
    $hint = implode(', ', array_map(fn($k, $v) => (['avia' => 'авиа', 'rail' => 'ж/д', 'bus' => 'автобусы', 'stay' => 'жильё', 'all' => 'все', 'cpa_rub' => 'фикс ₽'][$k] ?? $k) . ' ' . $v . ($k === 'cpa_rub' ? '' : ' %'), array_keys($rates), $rates));
    vstrExec('UPDATE ' . VSTR_T_PA . ' SET reward_model = COALESCE(?, reward_model), rates_json = ?, hold_days = COALESCE(?, hold_days), min_payout_kop = COALESCE(?, min_payout_kop), cookie_days = COALESCE(?, cookie_days),
        payout_terms = COALESCE(?, payout_terms), connect_terms = COALESCE(?, connect_terms), pct_hint = ?, tariff_at = UTC_TIMESTAMP(), tariff_by = ? WHERE id = ?',
        [$a['model'] ?? null, json_encode($rates), $a['hold_days'] ?? null, isset($a['min_payout_rub']) && $a['min_payout_rub'] !== null ? (int)$a['min_payout_rub'] * 100 : null, $a['cookie_days'] ?? null,
         $a['payout_terms'] ?? null, $a['connect_terms'] ?? null, mb_substr($hint, 0, 40), $adminId, $p['id']]);
    vstrExec('UPDATE ' . VSTR_T_TF . " SET st = 'applied', before_json = ?, decided_by = ?, decided_at = UTC_TIMESTAMP() WHERE id = ?", [json_encode($before, JSON_UNESCAPED_UNICODE), $adminId, $tid]);
    return ['partner_id' => (int)$p['id'], 'before' => $before];
}

/* ---------------- пересчёт ожидаемого по НАШИМ ставкам: А (SQL-агрегат) и Б (по каждому заказу) ---------------- */
function vstrCalcA(int $pid, string $per, array $rates, string $model): int {
    if ($model === 'cpa' && isset($rates['cpa_rub'])) return (int)vstrVal('SELECT COUNT(*) FROM ' . VSTR_T_PO . " WHERE partner_id = ? AND status IN ('confirmed','paid') AND cancelled_at IS NULL AND DATE_FORMAT(booked_at, '%Y-%m') = ?", [$pid, $per]) * (int)round($rates['cpa_rub'] * 100);
    $sum = 0;
    foreach (vstrRows('SELECT COALESCE(c.kind, \'\') k, SUM(o.order_kop) s, COUNT(*) n FROM ' . VSTR_T_PO . ' o LEFT JOIN ' . VSTR_T_CL . " c ON c.sub_id = o.sub_id WHERE o.partner_id = ? AND o.status IN ('confirmed','paid') AND o.cancelled_at IS NULL AND DATE_FORMAT(o.booked_at, '%Y-%m') = ? GROUP BY k", [$pid, $per]) as $r) {
        $rate = (float)($rates[$r['k']] ?? $rates['all'] ?? 0);
        $sum += (int)round((int)$r['s'] * $rate / 100) + ($model === 'mixed' && isset($rates['cpa_rub']) ? (int)$r['n'] * (int)round($rates['cpa_rub'] * 100) : 0);
    }
    return $sum;
}
function vstrCalcB(int $pid, string $per, array $rates, string $model): int {
    $sum = 0;
    foreach (vstrRows('SELECT o.order_kop, o.sub_id FROM ' . VSTR_T_PO . " o WHERE o.partner_id = ? AND o.status IN ('confirmed','paid') AND o.cancelled_at IS NULL AND o.booked_at >= ? AND o.booked_at < ? + INTERVAL 1 MONTH LIMIT 50000", [$pid, $per . '-01', $per . '-01']) as $o) {
        $k = $o['sub_id'] ? (string)(vstrVal('SELECT kind FROM ' . VSTR_T_CL . ' WHERE sub_id = ? LIMIT 1', [$o['sub_id']]) ?: '') : '';
        $fix = isset($rates['cpa_rub']) && $model !== 'pct' ? (int)round($rates['cpa_rub'] * 100) : 0;
        $sum += $model === 'cpa' ? $fix : (int)round((int)$o['order_kop'] * (float)($rates[$k] ?? $rates['all'] ?? 0) / 100) + $fix;
    }
    return $sum;
}
