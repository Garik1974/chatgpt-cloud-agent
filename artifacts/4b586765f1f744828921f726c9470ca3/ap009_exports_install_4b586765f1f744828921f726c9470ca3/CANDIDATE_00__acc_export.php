<?php
/**
 * AP009 aggregate-summary serialization only. No queries, headers, output or files.
 * The native endpoint owns authorization, feature/Finance gates and export audit.
 * CSV and XLSX share the same bounded rows; amounts never pass through a float.
 */
declare(strict_types=1);

const VSACC_EXPORT_MAX_BODY = 2097152;
const VSACC_EXPORT_MAX_ROWS = 2048;
const VSACC_EXPORT_MAX_TEXT_BYTES = 2048;

/** @internal Errors deliberately contain no source values or customer data. */
function vsAccExportInvalid(): void {
    throw new InvalidArgumentException('INVALID_ACCOUNTING_SUMMARY');
}

/** @internal */
function vsAccExportArray($value): array {
    if (!is_array($value)) vsAccExportInvalid();
    return $value;
}

/** @internal No truncation: an oversized collection must fail as a whole. */
function vsAccExportList($value, int $max): array {
    $rows = vsAccExportArray($value);
    if (!array_is_list($rows)) vsAccExportInvalid();
    if (count($rows) > $max) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
    return $rows;
}

/** @internal Core PHP only: replace invalid UTF-8 / XML 1.0 characters safely. */
function vsAccExportText($value, int $max = VSACC_EXPORT_MAX_TEXT_BYTES, bool $allowEmpty = false): string {
    if (!is_string($value)) vsAccExportInvalid();
    if (strlen($value) > $max) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
    $value = html_entity_decode(htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE | ENT_XML1, 'UTF-8'), ENT_QUOTES | ENT_XML1, 'UTF-8');
    $value = str_replace(["\r\n", "\r"], "\n", $value);
    $clean = preg_replace('/[^\x09\x0A\x0D\x20-\x{D7FF}\x{E000}-\x{FFFD}\x{10000}-\x{10FFFF}]/u', "\xEF\xBF\xBD", $value);
    if ($clean === null) vsAccExportInvalid();
    if (strlen($clean) > $max) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
    if (!$allowEmpty && preg_match('/\A[\p{Z}\p{C}\x{FFFD}]*\z/u', $clean)) vsAccExportInvalid();
    return $clean;
}

/** @internal Exact decimal rubles, matching the native summary contract. */
function vsAccExportMoney($value): string {
    if (!is_string($value) || !preg_match('/\A-?(?:0|[1-9][0-9]{0,16})\.[0-9]{2}\z/D', $value)) vsAccExportInvalid();
    return $value;
}

/** @internal Same safe-integer bound used by the native client. */
function vsAccExportCount($value): int {
    if (!is_int($value) || $value < 0 || $value > 9007199254740991) vsAccExportInvalid();
    return $value;
}

/** @internal */
function vsAccExportPercent($value): string {
    if (!is_string($value) || !preg_match('/\A(?:0|[1-9][0-9]{0,8})\.[0-9]\z/D', $value)) vsAccExportInvalid();
    return $value;
}

/** @internal The dates are calendar labels in Moscow, not timestamp conversions. */
function vsAccExportDay($value): string {
    if (!is_string($value) || !preg_match('/\A[0-9]{4}-[0-9]{2}-[0-9]{2}\z/D', $value)) vsAccExportInvalid();
    if (!checkdate((int)substr($value, 5, 2), (int)substr($value, 8, 2), (int)substr($value, 0, 4))) vsAccExportInvalid();
    return $value;
}

/**
 * Uniform 8-column matrix including a header and explanatory metadata rows.
 * Each cell is a string or nonnegative safe integer. Rubles remain exact strings.
 * Only the named aggregate fields are read: no _raw, actor or arbitrary fields.
 */
function vsAccSummaryExportRows(array $summary): array {
    $period = vsAccExportArray($summary['period'] ?? null);
    $from = vsAccExportDay($period['from'] ?? null);
    $to = vsAccExportDay($period['to'] ?? null);
    if ($from > $to) vsAccExportInvalid();
    $utc = new DateTimeZone('UTC');
    $span = (new DateTimeImmutable($from, $utc))->diff(new DateTimeImmutable($to, $utc))->days;
    if ($span === false || $span + 1 > 366) vsAccExportInvalid();
    $segment = $summary['seg'] ?? null;
    $segments = ['all' => 'Все профили', 'private' => 'Частные лица', 'business' => 'Бизнес'];
    if (!is_string($segment) || !array_key_exists($segment, $segments)) vsAccExportInvalid();
    $range = $from . ' — ' . $to;
    $money = vsAccExportArray($summary['money'] ?? null);
    $coins = vsAccExportArray($summary['coins'] ?? null);
    $media = vsAccExportArray($summary['media'] ?? null);
    $alerts = vsAccExportArray($summary['alerts'] ?? null);
    foreach (['revenue','paid_in','paid_in_orders','paid_in_topups','refunds_card','refunds_wallet','fees','net','ads','fee3','usn6','usn_base'] as $key) {
        $money[$key] = vsAccExportMoney($money[$key] ?? null);
    }
    foreach (['credited_total','review_now','spent','expired','cancelled','restored','circulation','share_limit','over50_count','forbidden_count'] as $key) {
        $coins[$key] = vsAccExportCount($coins[$key] ?? null);
    }
    $coins['share_pct'] = vsAccExportPercent($coins['share_pct'] ?? null);
    if (!is_bool($money['fees_estimated'] ?? null) || !is_bool($money['fees_table_empty'] ?? null)) vsAccExportInvalid();
    // A real fee adapter does not depend on the optional estimated-rate table.
    $unknown = $money['fees_estimated'] && $money['fees_table_empty'];
    $feeNote = $unknown
        ? 'Недоступно: ставки комиссий не заполнены; комиссии и чистый приход не определены.'
        : ($money['fees_estimated']
            ? 'Оценка по ставкам из настроек; суммы не подтверждены банком.'
            : 'Комиссии получены из учёта эквайеров.');
    $methodNote = $money['fees_estimated']
        ? ' Для оплат услуг используется карточная ставка; для пополнений Кошелька — записанный способ оплаты. Разбивка услуг по карте и СБП не подтверждена.'
        : '';
    $rows = [['Раздел','Показатель','Период / дата (МСК)','Деньги, ₽','Количество','ВикКойны','Доля, %','Примечание']];
    $add = static function (string $section, string $label, string $when, $rubles = '', $count = '', $coinAmount = '', $percent = '', string $note = '') use (&$rows): void {
        if (count($rows) >= VSACC_EXPORT_MAX_ROWS) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
        $row = [$section, $label, $when, $rubles, $count, $coinAmount, $percent, $note];
        foreach ($row as $cell) {
            if (!is_int($cell) && !is_string($cell)) vsAccExportInvalid();
            if (is_string($cell) && strlen($cell) > VSACC_EXPORT_MAX_TEXT_BYTES) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
        }
        $rows[] = $row;
    };
    $add('Параметры', 'Бухгалтерская сводка', $range, '', '', '', '', 'Период включает обе даты. Часовой пояс: Europe/Moscow (МСК).');
    $add('Параметры', 'Тип профилей', $range, '', '', '', '', $segments[$segment] . ' (' . $segment . ')');
    $add('Параметры', 'Формат денежных сумм', '', '', '', '', '', 'Денежные суммы сохранены текстом, чтобы не терять копейки и большие значения. При импорте CSV выбирайте текстовый тип для сумм, количества, ВикКойнов и долей. Обычное открытие CSV может округлить большие числа; для сохранения типов и точности рекомендуется XLSX.');
    $add('Параметры', 'ВикКойны', '', '', '', '', '', 'ВикКойны — скидка, а не деньги; они не включены в денежную выручку.');
    $add('Комиссии', 'Статус расчёта', $range, '', '', '', '', $feeNote . $methodNote);
    if (array_key_exists('flags', $summary)) {
        $flags = vsAccExportArray($summary['flags']);
        $sourceNote = vsAccExportText($flags['fees_note'] ?? null, 2000, true);
        if ($sourceNote !== '') $add('Комиссии', 'Пояснение источника', $range, '', '', '', '', $sourceNote);
    }
    $add('Деньги', 'Выручка по услугам', $range, $money['revenue'], '', '', '', 'Деньги по оплаченным заказам: карта, СБП и Кошелёк. ВикКойны не включены.');
    $add('Деньги', 'Поступило денег', $range, $money['paid_in'], '', '', '', 'Оплата услуг картой / СБП плюс успешные пополнения Кошелька. Оплата из Кошелька повторно не учитывается.');
    $add('Деньги', 'Оплата услуг картой / СБП', $range, $money['paid_in_orders']);
    $add('Деньги', 'Пополнения Кошелька', $range, $money['paid_in_topups'], '', '', '', 'Только успешные пополнения Кошелька.');
    $add('Деньги', 'Возвраты на карту', $range, $money['refunds_card']);
    $add('Деньги', 'Возвраты в Кошелёк', $range, $money['refunds_wallet']);
    $add('Деньги', 'Комиссии', $range, $unknown ? 'Недоступно' : $money['fees'], '', '', '', $feeNote);
    $add('Деньги', 'Чистый приход', $range, $unknown ? 'Недоступно' : $money['net'], '', '', '', 'Поступило − возвраты на карту − комиссии. ' . $feeNote);

    $groups = vsAccExportList($money['groups'] ?? null, 64);
    if (!$groups) $add('Услуги', 'Выручка по группам', $range, '', '', '', '', 'В полученной сводке строк нет.');
    foreach ($groups as $group) {
        $group = vsAccExportArray($group);
        vsAccExportText($group['key'] ?? null, 320);
        vsAccExportMoney($group['price'] ?? null); // Native field validated, not an extra monetary total.
        $add('Услуги', vsAccExportText($group['title'] ?? null), $range,
            vsAccExportMoney($group['money'] ?? null), vsAccExportCount($group['count'] ?? null),
            vsAccExportCount($group['coins'] ?? null), vsAccExportPercent($group['coins_share'] ?? null), 'Оплаченные заказы выбранного периода.');
    }
    $feeRows = vsAccExportList($money['fees_by'] ?? null, 128);
    if (!$feeRows) $add('Комиссии по источникам', 'Разбивка', $range, '', '', '', '', 'В полученной сводке строк нет. ' . $feeNote);
    foreach ($feeRows as $fee) {
        $fee = vsAccExportArray($fee);
        $name = vsAccExportText($fee['provider'] ?? null, 512) . ' / ' . vsAccExportText($fee['method'] ?? null, 512);
        $amount = vsAccExportMoney($fee['amount'] ?? null);
        $commission = vsAccExportMoney($fee['fee'] ?? null);
        $net = vsAccExportMoney($fee['net'] ?? null);
        $count = vsAccExportCount($fee['count'] ?? null);
        $add('Комиссии по источникам', 'Сумма платежей: ' . $name, $range, $amount, $count, '', '', $feeNote . $methodNote);
        $add('Комиссии по источникам', 'Комиссия: ' . $name, $range, $unknown ? 'Недоступно' : $commission, '', '', '', $feeNote . $methodNote);
        $add('Комиссии по источникам', 'После комиссии: ' . $name, $range, $unknown ? 'Недоступно' : $net, '', '', '', $feeNote . $methodNote);
    }

    foreach (['credited_total'=>'Начислено всего','spent'=>'Списано на оплату','expired'=>'Сгорело','cancelled'=>'Отменено / отклонено','restored'=>'Возвращено'] as $key => $label) {
        $add('ВикКойны за период', $label, $range, '', '', $coins[$key]);
    }
    foreach (['circulation'=>'В обороте сейчас','review_now'=>'На проверке сейчас'] as $key => $label) {
        $add('ВикКойны сейчас', $label, 'Сейчас', '', '', $coins[$key], '', 'Текущий остаток выбранного типа профилей; не зависит от дат отчёта.');
    }
    $add('Контроль ВикКойнов', 'Доля в стоимости заказов', $range, '', '', '', $coins['share_pct']);
    $add('Контроль ВикКойнов', 'Порог доли ВикКойнов', 'Текущая настройка', '', '', '', $coins['share_limit'], 'Порог, с которым рассчитан контроль заказов выбранного периода.');
    $add('Контроль ВикКойнов', 'Заказов выше порога', $range, '', $coins['over50_count']);
    $add('Контроль ВикКойнов', 'Заказов в запрещённых категориях', $range, '', $coins['forbidden_count']);
    $credited = vsAccExportList($coins['credited'] ?? null, 64);
    if (!$credited) $add('Начисления ВикКойнов', 'По видам', $range, '', '', '', '', 'В полученной сводке строк нет.');
    foreach ($credited as $credit) {
        $credit = vsAccExportArray($credit);
        vsAccExportText($credit['key'] ?? null, 320);
        $add('Начисления ВикКойнов', vsAccExportText($credit['title'] ?? null), $range,
            '', vsAccExportCount($credit['count'] ?? null), vsAccExportCount($credit['amount'] ?? null));
    }
    $days = vsAccExportList($summary['days'] ?? null, 366);
    $validatedDays = [];
    foreach ($days as $day) {
        $day = vsAccExportArray($day);
        $label = vsAccExportDay($day['day'] ?? null);
        if ($label < $from || $label > $to || array_key_exists($label, $validatedDays)) vsAccExportInvalid();
        $validatedDays[$label] = [vsAccExportMoney($day['revenue'] ?? null), vsAccExportMoney($day['paid_in'] ?? null)];
    }
    ksort($validatedDays, SORT_STRING);
    if (!$validatedDays) $add('По дням', 'Выручка и пополнения', $range, '', '', '', '', 'В полученной сводке строк нет.');
    foreach ($validatedDays as $day => $values) {
        $add('По дням', 'Выручка по услугам', $day, $values[0]);
        $add('По дням', 'Пополнения Кошелька', $day, $values[1], '', '', '', 'Только пополнения Кошелька; оплата услуг картой / СБП в эту дневную сумму не включена.');
    }
    $mediaRows = vsAccExportList($media['rows'] ?? null, 128);
    if (!$mediaRows) $add('Фото и видео', 'Оплаченные услуги', $range, '', '', '', '', 'В полученной сводке строк нет.');
    foreach ($mediaRows as $item) {
        $item = vsAccExportArray($item);
        $add('Фото и видео', vsAccExportText($item['title'] ?? null), $range,
            vsAccExportMoney($item['money'] ?? null), vsAccExportCount($item['count'] ?? null), vsAccExportCount($item['coins'] ?? null));
    }
    $add('Фото и видео', 'Подарено ВикКойнов за фото', $range, '', vsAccExportCount($media['gift_count'] ?? null), vsAccExportCount($media['gift'] ?? null));
    $add('Фото и видео', 'Возвраты по фото и видео', $range, vsAccExportMoney($media['refunds'] ?? null), vsAccExportCount($media['refunds_count'] ?? null));
    $reference = 'Справочный расчёт по заложенным ставкам 6 % и 3 %. Применимость ставок и итоговые обязательства здесь не подтверждаются; требуется расчёт бухгалтера.';
    foreach (['usn_base'=>'База: поступило − возвраты на карту, не ниже нуля','usn6'=>'УСН 6 % · справочно','ads'=>'Выручка от рекламы','fee3'=>'Сбор 3 % с рекламы · справочно'] as $key => $label) {
        $add('Справочные расчёты', $label, $range, $money[$key], '', '', '', $reference);
    }
    foreach (['recon'=>'Новые сигналы сверки','rules'=>'Новые сигналы правил'] as $key => $label) {
        $add('Сигналы сейчас', $label, 'Сейчас · весь сайт', '', vsAccExportCount($alerts[$key] ?? null), '', '', 'Текущий счётчик по всему сайту; не ограничен периодом и типом профиля.');
    }
    return $rows;
}

/** @internal All append operations are bounded before allocation of a larger body. */
function vsAccExportAppend(string &$body, string $part): void {
    if (strlen($part) > VSACC_EXPORT_MAX_BODY - strlen($body)) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
    $body .= $part;
}

/** @internal CSV guards text even after leading Unicode whitespace/control bytes. */
function vsAccExportCsvCell($value, int $column): string {
    if (is_int($value)) {
        $value = (string)vsAccExportCount($value);
    } else {
        $value = vsAccExportText($value, VSACC_EXPORT_MAX_TEXT_BYTES, true);
        // Column D alone contains strictly validated decimal money or an availability label.
        // A negative decimal is an inert numeric literal, never a general formula expression.
        $decimalMoney = $column === 3 && preg_match('/\A-?(?:0|[1-9][0-9]{0,16})\.[0-9]{2}\z/D', $value);
        if (!$decimalMoney && (preg_match('/\A[\p{Z}\p{C}\x{FFFD}]*[=+\-@＝＋－＠]/u', $value)
            || preg_match('/\A[\p{Z}\p{C}\x{FFFD}]*[\x09\x0A\x0D]/u', $value))) {
            $value = "'" . $value;
        }
    }
    return '"' . str_replace('"', '""', $value) . '"';
}

/** @internal */
function vsAccExportCsv(array $rows): string {
    if (count($rows) > VSACC_EXPORT_MAX_ROWS) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
    $body = "\xEF\xBB\xBF";
    foreach ($rows as $row) {
        $cells = [];
        foreach ($row as $column => $value) $cells[] = vsAccExportCsvCell($value, $column);
        vsAccExportAppend($body, implode(';', $cells) . "\r\n");
    }
    return $body;
}

/** @internal A complete ZIP using method 0, fixed ASCII paths, no extra/comment/ZIP64. */
function vsAccExportZipStored(array $parts): string {
    if (count($parts) !== 7) vsAccExportInvalid();
    $body = '';
    $central = '';
    foreach ($parts as $name => $data) {
        if (!is_string($name) || !is_string($data) || strlen($name) > 128
            || !preg_match('/\A[A-Za-z0-9_\[\]\.\/]+\z/D', $name) || str_contains($name, '..') || $name[0] === '/') vsAccExportInvalid();
        $size = strlen($data);
        $nameLength = strlen($name);
        $offset = strlen($body);
        // 1980-01-01 00:00:00 is deterministic ZIP metadata, not a report timestamp.
        $local = pack('VvvvvvVVVvv', 0x04034b50, 20, 0, 0, 0, 33, crc32($data), $size, $size, $nameLength, 0) . $name;
        $record = pack('VvvvvvvVVVvvvvvVV', 0x02014b50, 20, 20, 0, 0, 0, 33, crc32($data), $size, $size, $nameLength, 0, 0, 0, 0, 0, $offset) . $name;
        if ($size > VSACC_EXPORT_MAX_BODY - $offset - strlen($local) - strlen($central) - strlen($record) - 22) {
            throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
        }
        vsAccExportAppend($body, $local);
        vsAccExportAppend($body, $data);
        vsAccExportAppend($central, $record);
    }
    $centralOffset = strlen($body);
    vsAccExportAppend($body, $central);
    vsAccExportAppend($body, pack('VvvvvVVv', 0x06054b50, 0, 0, 7, 7, strlen($central), $centralOffset, 0));
    return $body;
}

/** @internal Amounts and text are inlineStr; only <=15-digit integers are numeric. */
function vsAccExportXlsx(array $rows): string {
    if (count($rows) > VSACC_EXPORT_MAX_ROWS) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
    $xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
    $ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
    $rels = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
    $sheet = $xml . '<worksheet xmlns="' . $ns . '"><dimension ref="A1:H' . count($rows) . '"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/><cols><col min="1" max="1" width="27" customWidth="1"/><col min="2" max="2" width="49" customWidth="1"/><col min="3" max="3" width="28" customWidth="1"/><col min="4" max="7" width="22" customWidth="1"/><col min="8" max="8" width="90" customWidth="1"/></cols><sheetData>';
    foreach ($rows as $index => $row) {
        $number = $index + 1;
        vsAccExportAppend($sheet, '<row r="' . $number . '">');
        foreach ($row as $column => $value) {
            $address = chr(65 + $column) . $number;
            if (is_int($value) && vsAccExportCount($value) <= 999999999999999) {
                $cell = '<c r="' . $address . '" t="n"><v>' . $value . '</v></c>';
            } else {
                if (is_int($value)) $value = (string)vsAccExportCount($value);
                $value = vsAccExportText($value, VSACC_EXPORT_MAX_TEXT_BYTES, true);
                // Escape the OOXML _xHHHH_ convention so literal source strings stay literal.
                $value = preg_replace('/_x([0-9A-Fa-f]{4})_/', '_x005F_x$1_', $value);
                if ($value === null) vsAccExportInvalid();
                $cell = '<c r="' . $address . '" t="inlineStr"><is><t xml:space="preserve">' . htmlspecialchars($value, ENT_QUOTES | ENT_XML1, 'UTF-8') . '</t></is></c>';
            }
            vsAccExportAppend($sheet, $cell);
        }
        vsAccExportAppend($sheet, '</row>');
    }
    vsAccExportAppend($sheet, '</sheetData></worksheet>');
    return vsAccExportZipStored([
        '[Content_Types].xml' => $xml . '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/><Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>',
        '_rels/.rels' => $xml . '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="' . $rels . '/officeDocument" Target="xl/workbook.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/><Relationship Id="rId3" Type="' . $rels . '/extended-properties" Target="docProps/app.xml"/></Relationships>',
        'docProps/core.xml' => $xml . '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Бухгалтерская сводка ВикСейл</dc:title><dc:creator>ВикСейл</dc:creator><dc:description>Денежные суммы сохранены текстом, чтобы не терять копейки и большие значения.</dc:description></cp:coreProperties>',
        'docProps/app.xml' => $xml . '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>ВикСейл</Application></Properties>',
        'xl/workbook.xml' => $xml . '<workbook xmlns="' . $ns . '" xmlns:r="' . $rels . '"><bookViews><workbookView/></bookViews><sheets><sheet name="Сводка" sheetId="1" r:id="rId1"/></sheets></workbook>',
        'xl/_rels/workbook.xml.rels' => $xml . '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="' . $rels . '/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        'xl/worksheets/sheet1.xml' => $sheet,
    ]);
}

/** Pure download value; the caller must send nothing until this fully succeeds. */
function vsAccBuildSummaryExport(array $summary, string $format): array {
    if (!in_array($format, ['csv', 'xlsx'], true)) throw new InvalidArgumentException('INVALID_ACCOUNTING_EXPORT_FORMAT');
    $rows = vsAccSummaryExportRows($summary);
    $body = $format === 'csv' ? vsAccExportCsv($rows) : vsAccExportXlsx($rows);
    return [
        'body' => $body,
        'content_type' => $format === 'csv' ? 'text/csv;charset=UTF-8' : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'filename' => 'viksale_svodka_' . $summary['period']['from'] . '_' . $summary['period']['to'] . '_' . $summary['seg'] . '.' . $format,
    ];
}
