<?php
/** AP009: native accounting summary. GET JSON only; original package31 calculations. */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';
require_once __DIR__ . '/_acc_lib.php';

/** A single native actor and Finance gate; no legacy role/session bridge. */
function vsAccNativeSummaryResponse(): array {
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') vslErr(405, 'METHOD', 'Разрешён только просмотр сводки');
    $action = $_GET['action'] ?? 'summary';
    if (!is_string($action) || $action !== 'summary') vslErr(404, 'NOT_FOUND');
    if (array_key_exists('a', $_GET)) vslErr(404, 'NOT_FOUND'); // no legacy subroutes or export routes
    $format = $_GET['format'] ?? 'json';
    if (!is_string($format) || $format !== 'json') vslErr(422, 'BAD_FORMAT', 'Доступна только сводка JSON');
    if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');

    $actor = vsdAdmin();
    if (!is_int($actor['id'] ?? null) || $actor['id'] < 1) vslErr(401, 'AUTH');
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
    vslRate('acc_summary', $actor['id'], 120, 600);
    $summary = vsAccSummary($period, $segment);
    unset($summary['_raw']);
    $summary['role'] = $actor['role'];
    $summary['flags'] = ['fees_note' => !empty($summary['money']['fees_estimated']) && !empty($summary['money']['fees_table_empty'])
        ? 'Ставки комиссий не заполнены; расчёт комиссий недоступен'
        : (!empty($summary['money']['fees_estimated']) ? 'оценка по ставкам из настроек' : '')];
    return $summary;
}

try {
    $summary = vsAccNativeSummaryResponse();
} catch (VslFail $error) {
    // Preserve native, deliberate JSON error semantics without exposing SQL details.
    throw $error;
} catch (Throwable $error) {
    error_log('ap009 summary: ' . get_class($error));
    vslErr(500, 'REPORT_UNAVAILABLE', 'Не удалось загрузить бухгалтерскую сводку. Попробуйте позже.');
}
vslOk($summary);
