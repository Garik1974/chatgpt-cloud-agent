<?php
/** Native46/50 access adapter. This file does not run expiry, accrual or scheduled price application. */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';

function vsPrcNativeEnter(string $screen): array {
    set_exception_handler(function (Throwable $error): void {
        if ($error instanceof VslFail) vslErr($error->http, $error->codeStr, $error->msg, $error->details);
        error_log('native prices/expiry: ' . get_class($error));
        vslErr(503, 'SECTION_UNAVAILABLE', 'Раздел временно недоступен. Попробуйте позже.');
    });
    if (!in_array($screen, ['prices', 'coin_expiry'], true)) vslErr(404, 'NOT_FOUND');
    if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
    $actor = vsdAdmin();
    if (!is_int($actor['id'] ?? null) || $actor['id'] < 1 || $actor['id'] > 4294967295) vslErr(401, 'AUTH');
    if (isset($actor['view_as']) || isset($actor['real_role'])) vslErr(403, 'VIEW_ONLY', 'Вернитесь к своей роли для работы с финансовыми настройками');
    if (!in_array($actor['role'] ?? null, ['owner', 'accountant', 'admin'], true)) vslErr(403, 'FORBIDDEN');
    vsdGate($actor, 'login', true);
    vsdFinanceEnter($actor, $screen, true);
    $actor['email'] = vsdCodeTo($actor, 'finance');
    $GLOBALS['VSPRC_NATIVE_ACTOR'] = $actor;
    $GLOBALS['VSPRC_NATIVE_SCREEN'] = $screen;
    header('Cache-Control: no-store, private, max-age=0');
    header('X-Content-Type-Options: nosniff');
    header('X-Robots-Tag: noindex, nofollow');
    return $actor;
}
function vsPrcNativeActor(): array {
    $actor = $GLOBALS['VSPRC_NATIVE_ACTOR'] ?? null;
    if (!is_array($actor)) vslErr(401, 'AUTH');
    return $actor;
}
function vsPrcNativeTariffBridge(): void {
    if (!defined('VSPRC_SHARED_TARIFF_BRIDGE') || VSPRC_SHARED_TARIFF_BRIDGE !== true) {
        vslErr(503, 'TARIFF_ADAPTER_REQUIRED', 'Раздел тарифов ещё не подключён к действующим настройкам сайта');
    }
}
function vsPrcNativeBeforePriceWrite(array $item, string $when = 'now'): void {
    vsPrcNativeTariffBridge();
    if (!empty($item['native_conflict'])) vslErr(409, 'AMBIGUOUS_TARIFF', 'У этой настройки несколько источников. Изменение временно недоступно; нужна сверка настроек.');
    if ($when === 'at' && !vsPrcNativeScheduleReady()) vslErr(503, 'SCHEDULER_UNAVAILABLE', 'Создание запланированных изменений временно недоступно: автоматическое вступление ещё не подключено');
    if (in_array($item['u'], ['rub', 'kop'], true) && !function_exists(VSPRC_TZ_HOOK)) {
        vslErr(503, 'PRICE_CONSUMER_REQUIRED', 'Обновление цен временно недоступно: требуется подключение кассы и автопродлений');
    }
    if (in_array($item['drv'], ['ad_tariff', 'ad_region'], true) && !function_exists('vsAdsTariffBackup')) {
        vslErr(503, 'PRICE_CONSUMER_REQUIRED', 'Обновление рекламных тарифов временно недоступно');
    }
}
function vsPrcNativeScheduleReady(): bool { return defined('VSPRC_SHARED_PRICE_SCHEDULER') && VSPRC_SHARED_PRICE_SCHEDULER === true; }
function vsPrcNativeStaffTable(): string {
    if (!defined('VSDASH_ADMIN_TBL') || !is_string(VSDASH_ADMIN_TBL) || preg_match('/\A[A-Za-z0-9_]{1,64}\z/D', VSDASH_ADMIN_TBL) !== 1) {
        throw new RuntimeException('NATIVE_STAFF_TABLE_UNAVAILABLE');
    }
    return VSDASH_ADMIN_TBL;
}
function vsPrcNativePassword(int $id, string $password): bool {
    if ($id !== vsPrcNativeActor()['id'] || $password === '' || strlen($password) > 200) return false;
    $statement = db()->prepare('SELECT password_hash FROM ' . vsPrcNativeStaffTable() . ' WHERE id = ?');
    $statement->execute([$id]); $hash = (string)($statement->fetchColumn() ?: '');
    return $hash !== '' && password_verify($password, $hash);
}
function vsPrcNativeMail(string $to, string $subject, string $body): void {
    if ($to !== vsPrcNativeActor()['email'] || !filter_var($to, FILTER_VALIDATE_EMAIL)
        || !vsdMailSystem($to, $subject, $body)) vslErr(503, 'NO_MAIL', 'Не удалось отправить код подтверждения');
}
function vsPrcNativeAudit(string $title, array $before, array $after): void {
    vsdFinChange(vsPrcNativeActor(), (string)($GLOBALS['VSPRC_NATIVE_SCREEN'] ?? 'prices'), $title, $before, $after);
}
function vsPrcNativeExport(string $format): void {
    vsdFinAct(vsPrcNativeActor(), (string)($GLOBALS['VSPRC_NATIVE_SCREEN'] ?? 'prices'), 'export_requested', 'Запрошена выгрузка ' . $format);
}
