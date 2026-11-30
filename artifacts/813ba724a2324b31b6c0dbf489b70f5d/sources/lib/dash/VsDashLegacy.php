<?php
/**
 * ВикСейл — пакет 59. ЭТАП 2 (по желанию, экран за экраном): разделы живой админки в НОВОМ виде на ТЕХ ЖЕ таблицах.
 * До заполнения карты экран работает «мостом» (старый обработчик в новом оформлении — admin2/_layout.php) и API отвечает USE_OLD.
 * Карта VSDASH_LEGACY: экран → таблица, колонки (БЕЛЫЙ СПИСОК), поля поиска, колонка статуса, что можно править. Названия сверить на этапе 0.
 * Экраны с ключами/токенами (mod_text, mod_img, mod_cron, mod_plate, sms) и пароль — ВСЕГДА через старый обработчик (там шифрование AES-256-CBC): USE_OLD.
 */
declare(strict_types=1);
if (!function_exists('vsdLegacyList')) {

define('VSDASH_LEGACY', [
    // 'cities' => ['t' => 'geo_cities', 'cols' => ['id', 'name', 'country_id', 'slug', 'lat', 'lng', 'timezone', 'sort', 'status'], 'search' => ['name', 'slug'],
    //              'status' => ['col' => 'status', 'on' => 'active', 'off' => 'hidden'], 'edit' => ['name' => 'text:190', 'slug' => 'slug', 'sort' => 'int'], 'delete' => 'soft'],
]);
define('VSDASH_SECRET_SCREENS', ['mod_text', 'mod_img', 'mod_cron', 'mod_plate', 'sms', 'settings', 'images', 'mod_overview']);

function vsdLegacyDef(string $screen): array {
    if (!preg_match('/^[a-z_]{2,24}$/', $screen) || !isset(VSDASH_LEGACY[$screen])) vslErr(409, 'USE_OLD', 'Этот экран пока работает в прежнем виде');
    return VSDASH_LEGACY[$screen];
}
function vsdQi(string $col): string { if (!preg_match('/^[a-z_][a-z0-9_]{0,40}$/', $col)) throw new InvalidArgumentException('col'); return '`' . $col . '`'; }
function vsdLegacyList(string $screen, array $f): array {
    $d = vsdLegacyDef($screen); $T = vsdQi($d['t']); $w = ['1=1']; $p = [];
    $q = vslText($f['q'] ?? '', 100);
    if ($q !== '' && !empty($d['search'])) { $like = '%' . str_replace(['!', '%', '_'], ['!!', '!%', '!_'], $q) . '%'; $or = [];
        foreach ($d['search'] as $i => $c) { $or[] = vsdQi($c) . " LIKE :q$i ESCAPE '!'"; $p["q$i"] = $like; } $w[] = '(' . implode(' OR ', $or) . ')'; }
    if (!empty($d['status']) && ($f['status'] ?? '') !== '' && preg_match('/^[a-z_]{2,20}$/', (string)$f['status'])) { $w[] = vsdQi($d['status']['col']) . ' = :st'; $p['st'] = $f['status']; }
    $where = implode(' AND ', $w); $per = 30; $page = max(1, min(100000, (int)($f['page'] ?? 1)));
    $cols = implode(', ', array_map('vsdQi', $d['cols']));
    $total = (int)vsdOne("SELECT COUNT(*) FROM $T WHERE $where", $p);
    $rows = vsdRows("SELECT $cols FROM $T WHERE $where ORDER BY " . vsdQi($d['order'] ?? 'id') . " DESC LIMIT $per OFFSET " . (($page - 1) * $per), $p);
    return ['total' => $total, 'pages' => (int)ceil($total / $per), 'items' => $rows];
}
function vsdLegacyToggle(array $A, string $screen, int $id, bool $on): void {
    $d = vsdLegacyDef($screen); if (empty($d['status'])) vslErr(409, 'BAD_STATUS');
    $T = vsdQi($d['t']); $c = vsdQi($d['status']['col']); $v = $on ? $d['status']['on'] : $d['status']['off'];
    $old = vsdOne("SELECT $c FROM $T WHERE id = :id", ['id' => $id]); if ($old === null) vslErr(404, 'NOT_FOUND');
    vsdDb()->prepare("UPDATE $T SET $c = ? WHERE id = ?")->execute([$v, $id]);
    vsdLog($A, 'legacy_toggle', "$screen #$id"); if (function_exists('vsdOA')) vsdOA($A, $screen, 'change', "#$id статус", ['status' => $old], ['status' => $v]);
}
function vsdLegacySave(array $A, string $screen, int $id, array $data): int {
    $d = vsdLegacyDef($screen); $T = vsdQi($d['t']); $set = []; $vals = [];
    foreach ($d['edit'] ?? [] as $col => $rule) {
        if (!array_key_exists($col, $data)) continue; $v = (string)$data[$col];
        if (str_starts_with($rule, 'text:')) $v = vslText($v, (int)substr($rule, 5));
        elseif ($rule === 'int') { if (!preg_match('/^-?\d{1,9}$/', $v)) vslErr(422, 'BAD_' . strtoupper($col)); $v = (int)$v; }
        elseif ($rule === 'slug') { if (!preg_match('/^[a-z0-9-]{1,120}$/', $v)) vslErr(422, 'BAD_SLUG', 'Slug: латиница, цифры и дефис'); }
        else continue;
        $set[] = vsdQi($col) . ' = ?'; $vals[] = $v;
    }
    if (!$set) vslErr(422, 'EMPTY');
    if ($id > 0) { $before = vsdRows("SELECT * FROM $T WHERE id = :id", ['id' => $id]); if (!$before) vslErr(404, 'NOT_FOUND');
        vsdDb()->prepare("UPDATE $T SET " . implode(', ', $set) . ' WHERE id = ?')->execute(array_merge($vals, [$id])); }
    else { vsdDb()->prepare("INSERT INTO $T SET " . implode(', ', $set))->execute($vals); $id = (int)vsdDb()->lastInsertId(); $before = [[]]; }
    vsdLog($A, 'legacy_save', "$screen #$id"); if (function_exists('vsdOA')) vsdOA($A, $screen, 'change', "#$id", array_intersect_key($before[0] ?? [], $data), $data);
    return $id;
}
function vsdLegacyDelete(array $A, string $screen, int $id): void {
    $d = vsdLegacyDef($screen); $T = vsdQi($d['t']);
    if (($d['delete'] ?? '') === 'soft' && !empty($d['status'])) { vsdLegacyToggle($A, $screen, $id, false); return; }   // по умолчанию — не удаляем, а выключаем
    if (($d['delete'] ?? '') !== 'hard') vslErr(409, 'NO_DELETE', 'Удаление выключено — выключите запись');
    try { vsdDb()->prepare("DELETE FROM $T WHERE id = ?")->execute([$id]); } catch (Throwable $e) { vslErr(409, 'IN_USE', 'Запись используется — сначала выключите её'); }
    vsdLog($A, 'legacy_delete', "$screen #$id"); if (function_exists('vsdOA')) vsdOA($A, $screen, 'change', "#$id удалена");
}
}
