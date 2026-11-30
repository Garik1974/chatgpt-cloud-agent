<?php
/** Guard interfaces only; assertions test delegation/order, not real authentication. */
declare(strict_types=1);
if (!function_exists('vslErr')) throw new RuntimeException('COMMON_REQUIRED');
$GLOBALS['trace'][] = ['access'];
function vsdOn(): bool { return $GLOBALS['fixture']['dash_on'] ?? true; }
function vsdAdmin(): array {
    $GLOBALS['trace'][] = ['admin'];
    if (!empty($GLOBALS['fixture']['auth_denied'])) vslErr(401, 'AUTH');
    if (!empty($GLOBALS['fixture']['view_as']) && !in_array($_SERVER['REQUEST_METHOD'] ?? 'GET', ['GET', 'HEAD'], true)) vslErr(403, 'VIEW_ONLY');
    return ['id' => 7, 'role' => $GLOBALS['fixture']['role'] ?? 'owner'];
}
function vsdGate(array $admin, string $scope, bool $api = true): void {
    $GLOBALS['trace'][] = ['gate', $scope, $api];
    if (($GLOBALS['fixture']['denied_scope'] ?? '') === $scope) vslErr(403, 'CODE_REQUIRED', '', ['scope' => $scope]);
}
function vsdFinanceEnter(array $admin, string $key, bool $api): void {
    $GLOBALS['trace'][] = ['finance', $key, $api];
    if (!empty($GLOBALS['fixture']['finance_denied'])) vslErr(404, 'NOT_FOUND');
    if (($GLOBALS['fixture']['denied_scope'] ?? '') === 'finance') vslErr(403, 'CODE_REQUIRED', '', ['scope' => 'finance']);
}
function vsdConfirm(array $admin, string $what, bool $always = false): void {
    $GLOBALS['trace'][] = ['confirm', $what, $always];
    if (!empty($GLOBALS['fixture']['confirm_denied'])) vslErr(403, 'CONFIRM_REQUIRED');
}
function vsdFinChange(array $admin, string $key, string $title, $before, $after): void {
    $GLOBALS['trace'][] = ['fin_change', $key, $before, $after];
    if (!empty($GLOBALS['fixture']['fin_change_throw'])) throw new RuntimeException('synthetic_private_finchange_detail');
}
