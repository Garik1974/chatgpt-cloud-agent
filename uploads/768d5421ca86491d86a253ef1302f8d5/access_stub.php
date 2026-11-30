<?php
declare(strict_types=1);
if (!function_exists('vslErr')) throw new RuntimeException('COMMON_MUST_LOAD_BEFORE_ACCESS');
$GLOBALS['trace'][] = ['access_loaded'];
function vsdOn(): bool {
    $GLOBALS['trace'][] = ['enabled'];
    return $GLOBALS['fixture']['enabled'] ?? true;
}
function vsdAdmin(): array {
    $GLOBALS['trace'][] = ['admin'];
    if (!empty($GLOBALS['fixture']['auth_denied'])) vslErr(401, 'AUTH');
    if (!empty($GLOBALS['fixture']['view_as']) && ($_GET['action'] ?? '') === 'export') vslErr(403, 'VIEW_ONLY');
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
