<?php
/** AP009: native Accounting31 routes; preserved summary and bounded CSV/XLSX/PDF downloads. */
declare(strict_types=1);
define('VSACC_NATIVE_ROUTE', true);
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
require_once __DIR__ . '/_acc_lib.php';
require_once __DIR__ . '/_acc_export.php';
require_once __DIR__ . '/_acc_native.php';

/** One native actor and the same login, Finance and feature gates for every format. */
function vsAccNativeSummaryRequest(): array {
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') vslErr(405, 'METHOD', 'Разрешён только просмотр сводки');
    $action = $_GET['action'] ?? 'summary';
    if (!is_string($action) || $action !== 'summary') vslErr(404, 'NOT_FOUND');
    if (array_key_exists('a', $_GET)) vslErr(404, 'NOT_FOUND');
    $format = $_GET['format'] ?? 'json';
    if (!is_string($format) || !in_array($format, ['json', 'csv', 'xlsx', 'pdf'], true)) {
        vslErr(422, 'BAD_FORMAT', 'Доступны сводка JSON и выгрузки CSV, Excel, PDF или страница для печати');
    }
    if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');

    $actor = vsdAdmin();
    if (!is_int($actor['id'] ?? null) || $actor['id'] < 1 || $actor['id'] > 4294967295) vslErr(401, 'AUTH');
    if (isset($actor['view_as']) || isset($actor['real_role'])) {
        vslErr(403, 'VIEW_ONLY', 'Вернитесь к своей роли для просмотра бухгалтерской сводки');
    }
    if (!in_array($actor['role'] ?? null, ['owner', 'accountant'], true)) vslErr(403, 'FORBIDDEN');
    vsdGate($actor, 'login', true);
    vsdFinanceEnter($actor, 'acc', true);
    if (!vsAccFlag('enabled')) vslErr(404, 'ACCOUNTANT_DISABLED', 'Раздел бухгалтерии выключен. Сводка пока недоступна.');

    $segment = $_GET['seg'] ?? 'all';
    if (!is_string($segment) || !in_array($segment, ['all', 'private', 'business'], true)) {
        vslErr(422, 'BAD_SEG', 'Выберите тип профиля');
    }
    $period = vsAccPeriod();
    vslRate($format === 'json' ? 'acc_summary' : 'acc_export_summary', $actor['id'], $format === 'json' ? 120 : 30, 600);
    $summary = vsAccSummary($period, $segment);
    unset($summary['_raw']);
    $summary['role'] = $actor['role'];
    $summary['flags'] = ['fees_note' => !empty($summary['money']['fees_estimated']) && !empty($summary['money']['fees_table_empty'])
        ? 'Ставки комиссий не заполнены; расчёт комиссий недоступен'
        : (!empty($summary['money']['fees_estimated']) ? 'оценка по ставкам из настроек' : '')];
    return ['format' => $format, 'actor' => $actor, 'summary' => $summary];
}

/** Existing accounting journal, bound to the already checked native actor. */
function vsAccNativeSummaryExportAudit(array $actor, array $summary, string $format, int $bytes): void {
    $meta = json_encode(['format' => $format, 'seg' => $summary['seg'], 'size_bytes' => $bytes,
        'stage' => 'generated'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
    $pdo = db();
    if ($pdo->inTransaction()) throw new RuntimeException('ACCOUNTING_EXPORT_TRANSACTION_BUSY');
    $owned = false;
    try {
        if ($pdo->beginTransaction() !== true) throw new RuntimeException('ACCOUNTING_EXPORT_AUDIT_UNAVAILABLE');
        $owned = true;
        $statement = $pdo->prepare('INSERT INTO vs_acc_log (admin_id, role, action, object, meta, ip, created_at) VALUES (?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())');
        if (!$statement || $statement->execute([$actor['id'], $actor['role'], 'export_summary',
            $summary['period']['from'] . '..' . $summary['period']['to'], $meta,
            @inet_pton((string)($_SERVER['REMOTE_ADDR'] ?? '')) ?: null]) !== true || $statement->rowCount() !== 1) {
            throw new RuntimeException('ACCOUNTING_EXPORT_AUDIT_UNAVAILABLE');
        }
        if ($pdo->commit() !== true) throw new RuntimeException('ACCOUNTING_EXPORT_AUDIT_UNAVAILABLE');
        $owned = false;
    } catch (Throwable $error) {
        // Never touch a caller-owned transaction or retry an uncertain audit commit.
        if ($owned && $pdo->inTransaction()) {
            try { $pdo->rollBack(); } catch (Throwable $rollbackError) { error_log('ap009 export rollback: ' . get_class($rollbackError)); }
        }
        throw $error;
    }
}

$export = null;
$stage = 'summary';
try {
    vsAccNativeDispatch();
    $request = vsAccNativeSummaryRequest();
    if ($request['format'] !== 'json') {
        $stage = 'export';
        $export = $request['format'] === 'pdf' ? vsAccNativeSummaryPdf($request['summary']) : vsAccBuildSummaryExport($request['summary'], $request['format']);
        // Do not emit partial files or acknowledge a download before its audit is durable.
        if (headers_sent()) throw new RuntimeException('EXPORT_HEADERS_ALREADY_SENT');
        vsAccNativeSummaryExportAudit($request['actor'], $request['summary'], $request['format'], strlen($export['body']));
    }
} catch (VslFail $error) {
    throw $error;
} catch (LengthException $error) {
    vslErr(422, 'REPORT_TOO_LARGE', 'Выгрузка превышает допустимый размер. Выберите меньший период.');
} catch (Throwable $error) {
    error_log('ap009 ' . $stage . ': ' . get_class($error));
    vslErr(500, $stage === 'export' ? 'EXPORT_UNAVAILABLE' : 'REPORT_UNAVAILABLE',
        $stage === 'export' ? 'Не удалось подготовить выгрузку. Попробуйте позже.' : 'Не удалось загрузить бухгалтерскую сводку. Попробуйте позже.');
}

if ($export !== null) {
    header('Content-Type: ' . $export['content_type']);
    if ($export['content_type'] === 'text/html;charset=UTF-8') header("Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");
    header('Content-Disposition: attachment; filename="' . $export['filename'] . '"');
    header('X-Content-Type-Options: nosniff');
    header('Cache-Control: no-store, private');
    header('Pragma: no-cache');
    echo $export['body'];
    exit;
}
vslOk($request['summary']);
