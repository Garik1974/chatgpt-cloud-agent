<?php
/**
 * ВикСейл «Бухгалтер» — ЖУРНАЛ действий и РОЛИ.
 *   GET  ?page=N                                  — журнал vs_acc_log (Владелец и Бухгалтер; без ПДн)
 *   ОТВЕТЫ ИГОРЯ 18-10: Бухгалтер журнал действий ТОЛЬКО СМОТРИТ — выгрузки (CSV/XLSX/печать) и удаления/очистки журнала нет и не добавлять (только Владелец)
 *   GET  ?act=roles                               — сотрудники и роли (только Владелец)
 *   POST {action:'set_role', admin_id, role: owner|accountant|none}   — только Владелец; себя снять нельзя
 */
declare(strict_types=1);
require_once __DIR__ . '/_acc_lib.php';

$me = vsAccAdmin(); vsAccNeed('view');
if (!vsAccFlag('enabled')) vslErr(404, 'NOT_AVAILABLE');

if (($_SERVER['REQUEST_METHOD'] ?? '') === 'GET') {
    vsAccRate('log', 120, 600);
    if (vslGet('act') === 'roles') {
        vsAccNeed('roles');
        vslOk(['items' => array_map(fn($r) => ['admin_id' => (int)$r['admin_id'], 'role' => $r['role'], 'created_at' => vsAccMsk($r['created_at'])],
            vsAccRows('SELECT admin_id, role, created_at FROM vs_admin_roles ORDER BY role, admin_id')), 'me' => $me['id']]);
    }
    $page = max(1, min(500, (int)vslGet('page', null, '1')));
    $total = (int)vsAccVal('SELECT COUNT(*) FROM vs_acc_log');
    $items = array_map(fn($r) => ['at' => vsAccMsk($r['created_at']), 'admin_id' => (int)$r['admin_id'], 'role' => $r['role'], 'action' => $r['action'], 'object' => $r['object']],
        vsAccRows('SELECT admin_id, role, action, object, created_at FROM vs_acc_log ORDER BY id DESC LIMIT 50 OFFSET ' . (($page - 1) * 50)));
    vslOk(['items' => $items, 'page' => $page, 'pages' => max(1, (int)ceil($total / 50)), 'role' => $me['role']]);
}

$in = vslInput(['POST']);
vsAccNeed('roles'); vsAccRate('roles', 10, 600);
if (($in['action'] ?? '') !== 'set_role') vslErr(400, 'BAD_ACTION');
$aid = vslId($in['admin_id'] ?? null);
$role = (string)($in['role'] ?? '');
if (!in_array($role, ['owner', 'accountant', 'none'], true)) vslErr(422, 'BAD_ROLE');
if ($aid === $me['id'] && $role !== 'owner') vslErr(409, 'SELF', 'Свою роль Владельца снять нельзя');
if (function_exists('adminExists') && !adminExists($aid)) vslErr(404, 'NOT_FOUND', 'Нет такого администратора');   // АДАПТЕР
if ($role === 'none') db()->prepare('DELETE FROM vs_admin_roles WHERE admin_id = ?')->execute([$aid]);
else db()->prepare('INSERT INTO vs_admin_roles (admin_id, role, created_by, created_at) VALUES (?, ?, ?, UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE role = VALUES(role), created_by = VALUES(created_by)')
        ->execute([$aid, $role, $me['id']]);
vsAccLog('set_role', 'admin' . $aid, ['role' => $role]);
vslOk(['ok' => true]);
