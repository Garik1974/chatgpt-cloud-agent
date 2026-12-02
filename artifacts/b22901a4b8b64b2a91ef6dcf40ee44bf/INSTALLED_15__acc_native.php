<?php
/** Package 31 native adapter. Included only by the existing isolated admin/acc route. */
declare(strict_types=1);
if (!defined('VSACC_NATIVE_ROUTE') || VSACC_NATIVE_ROUTE !== true) { http_response_code(404); exit; }

/** Use the native actor without replacing the legacy actor contract in other entry points. */
function vsAccNativeActor(bool $requireEnabled = true): array {
    static $actor = null;
    if ($actor === null) {
        if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
        $candidate = vsdAdmin();
        if (!is_int($candidate['id'] ?? null) || $candidate['id'] < 1 || $candidate['id'] > 4294967295) vslErr(401, 'AUTH');
        if (isset($candidate['view_as']) || isset($candidate['real_role'])) {
            vslErr(403, 'VIEW_ONLY', 'Вернитесь к своей роли для работы с бухгалтерией');
        }
        if (!in_array($candidate['role'] ?? null, ['owner', 'accountant'], true)) vslErr(403, 'FORBIDDEN');
        vsdGate($candidate, 'login', true);
        vsdFinanceEnter($candidate, 'acc', true);
        $actor = $candidate;
    }
    if ($requireEnabled && !vsAccFlag('enabled')) {
        vslErr(404, 'ACCOUNTANT_DISABLED', 'Бухгалтерия выключена в настройках сайта. Данные пока недоступны.');
    }
    return $actor;
}

/** Exact resource allowlist. No filename or REQUEST_URI is supplied by the request. */
function vsAccNativeResource(): string {
    if (array_key_exists('a', $_GET)) vslErr(404, 'NOT_FOUND');
    $resource = $_GET['resource'] ?? 'summary';
    if (!is_string($resource) || !in_array($resource, ['summary', 'meta', 'client', 'alerts', 'ads', 'coins', 'fees', 'log'], true)) {
        vslErr(404, 'NOT_FOUND');
    }
    if ($resource !== 'summary' && array_key_exists('action', $_GET)) vslErr(404, 'NOT_FOUND');
    return $resource;
}

function vsAccNativeMeta(): array {
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') vslErr(405, 'METHOD');
    $actor = vsAccNativeActor(false);
    vslRate('acc_meta', $actor['id'], 120, 600);
    $flags = [];
    foreach (['enabled', 'ads', 'manual_coins', 'recon_registry', 'refund_button', 'ad_report_links'] as $name) {
        $flags[$name] = vsAccFlag($name);
    }
    return ['schema' => 'accounting-native/v1', 'role' => $actor['role'], 'flags' => $flags,
        'role_management' => 'protected_configuration', 'role_edit' => false,
        'exports' => ['summary' => ['csv', 'xlsx', 'pdf'], 'pdf_fallback' => 'printable_html']];
}

/** Returning means the unchanged summary flow should continue; included handlers terminate. */
function vsAccNativeDispatch(): void {
    $resource = vsAccNativeResource();
    if ($resource === 'summary') return;
    if ($resource === 'meta') vslOk(vsAccNativeMeta());
    $actor = vsAccNativeActor();
    if (!in_array($_SERVER['REQUEST_METHOD'] ?? '', ['GET', 'POST'], true)) vslErr(405, 'METHOD');
    $files = ['client' => '_acc_client.php', 'alerts' => '_acc_alerts.php', 'ads' => '_acc_ads.php',
        'coins' => '_acc_coins.php', 'fees' => '_acc_fees.php', 'log' => '_acc_log.php'];
    require __DIR__ . '/' . $files[$resource];
    vslErr(500, 'ACCOUNTING_HANDLER_INCOMPLETE');
}

/** PDF uses the same validated summary rows. Existing CSV/XLSX writer stays byte-for-byte unchanged. */
function vsAccNativeSummaryPdf(array $summary): array {
    $rows = vsAccSummaryExportRows($summary);
    $head = array_shift($rows);
    $html = vsAccDoc('Сводка ВикСейл', 'Период ' . $summary['period']['from'] . ' — ' . $summary['period']['to'] . ' (МСК)',
        $head, $rows, ['УСН и сбор с рекламы — справочные оценки. Применимость ставок и итоговые обязательства проверяет бухгалтер.']);
    if (strlen($html) > VSACC_EXPORT_MAX_BODY) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
    $pdf = vsAccPdfBinary($html);
    $body = $pdf ?? $html;
    if ($body === '' || strlen($body) > VSACC_EXPORT_MAX_BODY) throw new LengthException('ACCOUNTING_EXPORT_TOO_LARGE');
    if ($pdf !== null && substr($pdf, 0, 5) !== '%PDF-') throw new RuntimeException('INVALID_ACCOUNTING_PDF');
    return ['body' => $body, 'content_type' => $pdf === null ? 'text/html;charset=UTF-8' : 'application/pdf',
        'filename' => 'viksale_svodka_' . $summary['period']['from'] . '_' . $summary['period']['to'] . '_' . $summary['seg'] . ($pdf === null ? '.html' : '.pdf')];
}
