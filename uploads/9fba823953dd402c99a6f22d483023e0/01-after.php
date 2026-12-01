<?php
/** Own private FIO only; no role management, money, mail or settings. */
declare(strict_types=1);
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/owner/VsOwnerCore.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/owner/VsOwnerProfile.php';

$uid = (int)vslUid();
$action = vslGet('action', ['state', 'save', 'clear'], 'state');
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
if (($action === 'state' && $method !== 'GET') || ($action !== 'state' && $method !== 'POST')) vslErr(405, 'METHOD');
try {
    if ($action === 'state') {
        vslRate('owner_profile_r', $uid, 120, 600);
        vs64ProfileUser($uid);
        $readiness = vs64ProfileReadiness();
        // Unknown identity/revision stays null when storage prerequisites fail.
        vslOk(['profile' => $readiness['ready'] ? vs64ProfileRead($uid) : null, 'readiness' => $readiness]);
    }
    $in = vslInput(['POST']);
    $allowed = $action === 'save' ? ['last_name', 'first_name', 'middle_name', 'revision'] : ['revision', 'confirm'];
    if (array_diff(array_keys($in), $allowed) || !array_key_exists('revision', $in) || !is_int($in['revision']) ||
        ($action === 'clear' && ($in['confirm'] ?? null) !== true)) {
        vslErr(422, 'PROFILE_INPUT', 'Проверьте данные профиля');
    }
    vslRate('owner_profile_w', $uid, 10, 3600);
    $profile = vs64ProfileWrite($uid, $action === 'clear' ? null : $in, $in['revision']);
    vslOk(['profile' => $profile]);
} catch (VsOwnerFail $e) {
    $map = ['FACTS_UNAVAILABLE' => 503, 'USER_UNAVAILABLE' => 403, 'PROFILE_INPUT' => 422, 'PROFILE_CHANGED' => 409];
    $http = $map[$e->reason] ?? 500;
    vslErr($http, $e->reason, isset($map[$e->reason]) ? $e->getMessage() : 'Не получилось сохранить профиль');
} catch (VslFail $e) { throw $e; }
catch (Throwable $e) { vslErr(503, 'FACTS_UNAVAILABLE', 'Данные профиля временно недоступны'); }
