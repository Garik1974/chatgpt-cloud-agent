<?php
/**
 * ВикСейл — пакет 46: API раздела админки «Деньги → Цены и тарифы». Адрес: /api/v7/admin/prices (rewrite как у /api/v7/admin/acc, пакет 31).
 * GET  ?action=tree | history&id= | feed&… | scheduled | preview&id=&value=&when=&at= | export&…(XLSX)
 * POST {action: change | revert | cancel | email_code | flag | verify, …}  — CSRF (заголовок X-CSRF-Token) + JSON.
 * Ответы и ошибки — формат ядра ЛК ({"error":{"code","message","details"}}); подробности ошибок — только в журнал сервера.
 */
declare(strict_types=1);
require_once __DIR__ . '/_prices_lib.php';
header('X-Frame-Options: DENY');
vsPrcNativeEnter('prices');
vsPrcNativeTariffBridge();

if (!vslOn('prices.enabled')) vslErr(503, 'NOT_AVAILABLE', 'Раздел «Цены и тарифы» выключен (prices.enabled)');
$me = vsPrcAdmin();
vsPrcNeed('view');
$groups = vsPrcGroupsFor($me['role']);
$item = function (string $id) use ($groups): array {
    $it = vsPrcItem($id);
    if (!$it || !in_array($it['g'], $groups, true)) vslErr(404, 'NOT_FOUND', 'Такой цены нет — обновите страницу');
    return $it;
};
$feedFilters = function (array $src): array {
    return ['grp' => is_string($src['grp'] ?? null) ? $src['grp'] : '', 'item' => is_string($src['item'] ?? null) ? $src['item'] : '', 'who' => (int)($src['who'] ?? 0),
            'kind' => is_string($src['kind'] ?? null) ? $src['kind'] : '', 'from' => is_string($src['from'] ?? null) ? $src['from'] : '', 'to' => is_string($src['to'] ?? null) ? $src['to'] : '',
            'q' => is_string($src['q'] ?? null) ? $src['q'] : '', 'before' => (int)($src['before'] ?? 0)];
};

if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET') {
    vslRate('prc_read', $me['id'], 120, 600);
    $a = vslGet('action', ['tree', 'history', 'feed', 'scheduled', 'preview', 'export'], 'tree');

    if ($a === 'tree') {
        // Native GET is read-only. Scheduled application is a separately reviewed CLI integration.
        $cat = vsPrcCatalog();
        $pend = []; foreach (vsPrcPendingAll($groups) as $p) $pend[$p['item']] = $p;
        $last = [];
        $st = db()->query("SELECT a.item_id, a.created_at, a.admin_id FROM vs_settings_audit a JOIN (SELECT item_id, MAX(id) mid FROM vs_settings_audit
                           WHERE item_id IS NOT NULL AND kind IN ('change', 'revert', 'apply') GROUP BY item_id) m ON m.mid = a.id");
        $lr = $st->fetchAll(PDO::FETCH_ASSOC); $names = vsPrcAdminNames(array_column($lr, 'admin_id'));
        foreach ($lr as $r) $last[(string)$r['item_id']] = ['at' => vsPrcMskTxt((string)$r['created_at']), 'who' => $names[(int)$r['admin_id']] ?? ('Сотрудник №' . (int)$r['admin_id'])];
        $canEdit = vsPrcCan('edit'); $out = [];
        foreach (VSPRC_GROUPS as $g => $title) {
            if (!in_array($g, $groups, true)) continue;
            $rows = [];
            foreach ($cat['items'] as $it) {
                if ($it['g'] !== $g) continue;
                $rows[] = ['id' => $it['id'], 't' => $it['t'], 'w' => $it['w'], 'native_conflict' => !empty($it['native_conflict']), 'txt' => !empty($it['native_conflict']) ? 'Требуется сверка настроек' : vsPrcFmt($it['u'], $it['n']), 'val' => $it['n'] === null ? '' : vsPrcPlain($it['u'], $it['n']), 'n' => $it['n'],
                           'u' => $it['u'], 'ut' => vsPrcUnitTxt($it['u']), 'notice' => $it['notice'], 'guess' => $it['guess'], 'imp' => (bool)$it['imp'],
                           'pending' => isset($pend[$it['id']]) ? ['id' => $pend[$it['id']]['id'], 'at' => $pend[$it['id']]['eff'], 'txt' => $pend[$it['id']]['new'], 'who' => $pend[$it['id']]['who']] : null,
                           'last' => $last[$it['id']] ?? null];
            }
            $out[] = ['g' => $g, 'title' => $title, 'items' => $rows];
        }
        $c30 = db()->prepare("SELECT COUNT(*) FROM vs_settings_audit WHERE kind IN ('change', 'revert', 'apply') AND created_at >= UTC_TIMESTAMP() - INTERVAL 30 DAY" . ($me['role'] === 'ads' ? " AND grp IN ('ads', 'regions')" : ''));
        $c30->execute();
        $lastAll = null;
        $lt = db()->query("SELECT created_at, admin_id, title_snap FROM vs_settings_audit WHERE kind IN ('change', 'revert', 'apply')" . ($me['role'] === 'ads' ? " AND grp IN ('ads', 'regions')" : '') . ' ORDER BY id DESC LIMIT 1')->fetch(PDO::FETCH_ASSOC);
        if ($lt) { $n2 = vsPrcAdminNames([(int)$lt['admin_id']]); $lastAll = ['at' => vsPrcMskTxt((string)$lt['created_at']), 'who' => $n2[(int)$lt['admin_id']] ?? 'Сотрудник', 'title' => (string)$lt['title_snap']]; }
        vslOk(['ok' => true, 'groups' => $out, 'tiles' => ['total' => count(array_filter($cat['items'], fn($i) => in_array($i['g'], $groups, true))), 'changed30' => (int)$c30->fetchColumn(),
                                                         'scheduled' => count($pend), 'last' => $lastAll],
               'me' => ['role' => $me['role'], 'role_txt' => VSPRC_ROLES[$me['role']], 'can_edit' => $canEdit, 'can_settings' => vsPrcCan('settings'), 'can_export' => vsPrcCan('export')],
               'settings' => ['scheduling_ready' => vsPrcNativeScheduleReady(), 'accountant_edit' => true,   /* 17.10: переключатель снят — Бухгалтер меняет цены всегда (с кодом) */ 'big_pct' => (int)vsPrcCfg('big_pct', 30), 'big_rub' => (int)vsPrcCfg('big_rub', 1000)],
               'missing' => vsPrcCan('settings') ? array_slice($cat['missing'], 0, 100) : []]);
    }
    if ($a === 'history') {
        $it = $item(vslGet('id'));
        $p = vsPrcPending($it['id']);
        vslOk(['ok' => true, 'item' => ['id' => $it['id'], 't' => $it['t'], 'txt' => vsPrcFmt($it['u'], $it['n']), 'n' => $it['n']], 'rows' => vsPrcHistory($it), 'pending' => $p ? (int)$p['id'] : null,
               'can_edit' => vsPrcCan('edit') && empty($it['native_conflict'])]);
    }
    if ($a === 'feed') {
        vslRate('prc_feed', $me['id'], 120, 600);
        [$rows, $next] = vsPrcFeed($feedFilters($_GET), 50);
        vslOk(['ok' => true, 'rows' => $rows, 'next' => $next]);
    }
    if ($a === 'scheduled') vslOk(['ok' => true, 'rows' => vsPrcPendingAll($groups)]);
    if ($a === 'preview') {
        vslRate('prc_preview', $me['id'], 120, 600);
        $it = $item(vslGet('id'));
        $new = vsPrcParseIn($it, vslGet('value'));
        $old = vsPrcReadN($it, false);
        $minAt = vsPrcMinAt($it, $old, $new);
        $diff = ($old !== null && $old !== 0) ? (int)round(($new - $old) * 100 / abs($old)) : null;
        vslOk(['ok' => true, 'old' => vsPrcFmt($it['u'], $old), 'new' => vsPrcFmt($it['u'], $new), 'diff_pct' => $diff, 'big' => $me['role'] === 'accountant' || vsPrcIsBig($it, $old, $new), 'worse' => vsPrcWorse($it, $old, $new),
               'notice_days' => $it['notice'], 'min_at' => $minAt ? $minAt->setTimezone(new DateTimeZone('Europe/Moscow'))->format('Y-m-d\TH:i') : null, 'same' => $old === $new,
               'impact' => vsPrcImpact($it, $old, $new)]);
    }
    if ($a === 'export') {
        vsPrcNeed('export'); vslRate('prc_export', $me['id'], 10, 600);
        [$rows] = vsPrcFeed($feedFilters($_GET), 20000);
        $out = [];
        foreach ($rows as $r) $out[] = [$r['id'], $r['ver'] ?? '', $r['at'], VSPRC_GROUPS[$r['grp']] ?? $r['grp'], $r['title'], $r['item'], $r['old'], $r['new'], $r['kind_txt'], $r['eff'] ?? '', $r['who'], $r['role'], $r['reauth'], $r['reason']];
        vsPrcNativeExport('XLSX');
        vsPrcSendXlsx('viksale_prices_history_' . gmdate('Y-m-d'), ['№ записи', 'Версия', 'Когда (МСК)', 'Группа', 'Цена', 'Ключ', 'Было', 'Стало', 'Действие', 'Вступает (МСК)', 'Кто', 'Роль', 'Подтверждение', 'Причина'], $out);
    }
    vslErr(404, 'NOT_FOUND');
}

$in = vslInput(['POST']);
$a = is_string($in['action'] ?? null) ? $in['action'] : '';
$reason = vslText($in['reason'] ?? '', 500, true);
$when = $in['when'] ?? 'now';
if (!is_string($when) || !in_array($when, ['now', 'at'], true)) vslErr(422, 'BAD_DATE', 'Выберите время вступления');

switch ($a) {
    case 'change':
    case 'revert':
        vsPrcNeed('edit'); vslRate('prc_change', $me['id'], 30, 600);
        $it = $item(is_string($in['id'] ?? null) ? $in['id'] : '');
        $revertOf = 0;
        if ($a === 'revert') {
            $rid = vslId($in['audit_id'] ?? '');
            $ok = false;
            foreach (vsPrcHistory($it, 500) as $h) if ($h['id'] === $rid && $h['new_n'] !== null && in_array($h['kind'], ['change', 'revert', 'apply', 'external'], true)) { $new = $h['new_n']; $ok = true; break; }
            if (!$ok) vslErr(404, 'NOT_FOUND', 'Эту версию вернуть нельзя — обновите историю');
            $revertOf = $rid;
        } else {
            $new = vsPrcParseIn($it, $in['value'] ?? '');
        }
        $atUtc = vsPrcAtUtc($when, $in['at'] ?? null);
        if (!array_key_exists('expect', $in) || !(is_int($in['expect']) || is_string($in['expect'])) || preg_match('/\A-?\d{1,12}\z/D', (string)$in['expect']) !== 1) vslErr(422, 'EXPECT_REQUIRED', 'Обновите значение перед изменением');
        $expect = (int)$in['expect'];
        vslOk(vsPrcDo($me, $it, $new, $reason, $a, $when, $atUtc, $expect, $revertOf, $in['reauth'] ?? null));

    case 'email_code':
        vsPrcNeed('edit');
        if (($in['id'] ?? '') === 'flag:prices.accountant_edit') { vsPrcNeed('settings'); $fp = vsPrcFp('flag:prices.accountant_edit', !empty($in['on']) ? 1 : 0, 'now', null); }
        else {
            $it = $item(is_string($in['id'] ?? null) ? $in['id'] : '');
            if (!empty($in['audit_id'])) {
                $rid = vslId($in['audit_id']); $new = null;
                foreach (vsPrcHistory($it, 500) as $h) if ($h['id'] === $rid) { $new = $h['new_n']; break; }
                if ($new === null) vslErr(404, 'NOT_FOUND');
            } else $new = vsPrcParseIn($it, $in['value'] ?? '');
            $fp = vsPrcFp($it['id'], $new, $when, vsPrcAtUtc($when, $in['at'] ?? null));
        }
        vslOk(['ok' => true, 'sent_to' => vsPrcSendCode($me, $fp)]);

    case 'cancel':
        vslRate('prc_change', $me['id'], 30, 600);
        vslOk(vsPrcCancel($me, vslId($in['schedule_id'] ?? ''), $reason));

    case 'flag':
        vslRate('prc_change', $me['id'], 30, 600);
        vslOk(vsPrcSetFlag($me, !empty($in['on']) && $in['on'] === true, $reason, $in['reauth'] ?? null));

    case 'verify':
        vsPrcNeed('settings'); vslRate('prc_verify', $me['id'], 10, 600);
        vslOk(vsPrcVerify());
}
vslErr(400, 'BAD_ACTION');
