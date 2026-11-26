<?php
/**
 * ВикСейл — пакет 59 + ядро «Подсказчик категорий» v1.0 (18.10.2026). Раздел «Справочники → Подсказчик категорий: что ищут и не находят».
 *   GET  /api/v7/admin/catpick?action=get
 *        → {can_edit, tree:{v, n, leaf, syn, base_syn}, miss, miss_hidden, syn, pop, pop_now, picker}
 *        miss/miss_hidden: [{id,q,n,st,at,sg:[{id,path}]}]; syn: [{id,word,cat_id,path,active,at}].
 *        at — дата/время МСК; picker — точный публичный payload для обновления поля в этой странице.
 *   POST /api/v7/admin/catpick (JSON + X-CSRF-Token):
 *        {action:'syn_add', word, cat_id, from_miss?}   — синоним «слово → категория» (из «не нашли» — строка уходит в «сделано»)
 *        {action:'syn_set', id, active:0|1}             — выключить / включить синоним (не удаляется — видно, кто и когда)
 *        {action:'miss_set', ids[], status:'hidden'|'new'} — «не нужно» / вернуть
 *        {action:'pop_add', cat_id} · {action:'pop_del', cat_id} — «Популярные» (до 12 конечных категорий; пусто — считаются сами по объявлениям)
 *   Изменения уходят на сайт сразу: кэш дерева сбрасывается (vscatDrop), браузеры получат новую версию со следующим сеансом.
 * Маршрут: nginx  location = /api/v7/admin/catpick { rewrite ^ /api/v7/admin-catpick.php last; }
 *          apache RewriteRule ^api/v7/admin/catpick$ api/v7/admin-catpick.php [L,QSA]
 * Доступ: вход в админку + код входа (vsdGate) + роль: Владелец и Модератор (смотреть и менять). Каждое изменение — в журнал (vsdLog, «было → стало»).
 * Безопасность: только подготовленные запросы; id категории — по белому списку дерева (vscatValid); слово — нормализованный текст 2–60 знаков
 *   без цифр, почт и ссылок; списки ограничены; наружу — только текст (выводится в браузере через textContent).
 */
declare(strict_types=1);
ini_set('display_errors', '0');
require_once __DIR__ . '/_lk_common.php';                                   // ядро API (АДАПТЕР: путь)
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';      // + VsDash.php (vsdAdmin, vsdLog)
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsCitySuggest.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsCitySuggest.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsSuggest.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsSuggest.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsCatTree.php';
header('X-Robots-Tag: noindex, nofollow'); header('Cache-Control: no-store'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin');
set_exception_handler(function (Throwable $e) { error_log('admin catpick: ' . get_class($e) . ' ' . $e->getMessage()); vslErr(500, 'SERVER'); });
if (!vsdOn()) vslErr(404, 'NOT_AVAILABLE');
if (session_status() !== PHP_SESSION_ACTIVE) session_start();
$A = vsdAdmin();
$isGet = ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET';
vslRate('cp_adm_' . ($isGet ? 'r' : 'w'), (int)$A['id'], $isGet ? 300 : 120, 600);
vsdGate($A, 'login');
$canEdit = in_array($A['role'], ['owner', 'moderator'], true);              // решение 18.10: Владелец и Модератор
if (!$canEdit) vslErr(403, 'ROLE');
$T_MISS = defined('VSSG_T_MISS') ? VSSG_T_MISS : 'vs_suggest_miss';

function vscaPath(int $id): string { $n = vscatNode($id); return $n ? $n['path'] : ''; }
/** Exact miss view: current and hidden rows are separately bounded. */
function vscaMissRows(PDO $pdo, string $T_MISS, bool $hidden = false): array {
    $condition = $hidden ? "status = 'hidden'" : "status <> 'hidden'";
    $miss = [];
    foreach ($pdo->query('SELECT id, q_norm AS q, cnt AS n, status AS st, last_at AS at, sug_targets AS sg FROM ' . $T_MISS . " WHERE set_code = 'dict:cats' AND " . $condition . " ORDER BY (status = 'new') DESC, cnt DESC, last_at DESC LIMIT 200")->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $sg = []; foreach (array_filter(explode(',', (string)$r['sg'])) as $i) if (vscatValid((int)$i, 'any')) $sg[] = ['id' => (int)$i, 'path' => vscaPath((int)$i)];
        $miss[] = ['id' => (int)$r['id'], 'q' => (string)$r['q'], 'n' => (int)$r['n'], 'st' => (string)$r['st'], 'at' => vsdMsk((string)$r['at']), 'sg' => $sg];
    }
    return $miss;
}
function vscaState(string $T_MISS, bool $fresh = false): array {
    $pdo = db(); $P = vscatPayload($fresh); $leaf = 0; $has = [];
    foreach ($P['n'] as $n) if ($n[1]) $has[$n[1]] = 1; foreach ($P['n'] as $n) if (empty($has[$n[0]])) $leaf++;
    $miss = vscaMissRows($pdo, $T_MISS);
    $hidden = vscaMissRows($pdo, $T_MISS, true);
    $syn = [];
    foreach ($pdo->query('SELECT id, word, cat_id, active, created_at AS at FROM ' . VSCAT_T_SYN . ' ORDER BY id DESC LIMIT 1000')->fetchAll(PDO::FETCH_ASSOC) as $r)
        $syn[] = ['id' => (int)$r['id'], 'word' => (string)$r['word'], 'cat_id' => (int)$r['cat_id'], 'path' => vscaPath((int)$r['cat_id']), 'active' => (int)$r['active'], 'at' => vsdMsk((string)$r['at'])];
    $base = is_file(VSCAT_BASE_SYN) ? count((array)(json_decode((string)file_get_contents(VSCAT_BASE_SYN), true)['syn'] ?? [])) : 0;
    $pop = []; foreach ($pdo->query('SELECT cat_id FROM ' . VSCAT_T_POP . ' ORDER BY pos, created_at LIMIT 12')->fetchAll(PDO::FETCH_COLUMN) as $c) $pop[] = ['id' => (int)$c, 'path' => vscaPath((int)$c)];
    $auto = array_map(fn($c) => ['id' => (int)$c, 'path' => vscaPath((int)$c)], (array)$P['pop']);
    return ['pop' => $pop, 'pop_now' => $auto, 'tree' => ['v' => (string)$P['v'], 'n' => count($P['n']), 'leaf' => $leaf, 'syn' => count((array)$P['syn']), 'base_syn' => $base], 'miss' => $miss, 'miss_hidden' => $hidden, 'syn' => $syn, 'picker' => $P, 'can_edit' => true];
}

if ($isGet) {
    if (vslGet('action', ['get'], '') !== 'get') vslErr(404, 'NOT_FOUND');
    vslOk(vscaState($T_MISS));
}

$in = vslInput(['POST']);                                                   // CSRF, только JSON, ≤ 64 КБ
$act = (string)($in['action'] ?? '');
if ($act === 'syn_add') {
    $raw = vslText($in['word'] ?? '', 60);
    $word = vscatNorm(preg_replace('/\S+@\S+|https?:\/\/\S+|www\.\S+|\d+/iu', ' ', $raw) ?? '');
    if (mb_strlen($word, 'UTF-8') < 2) vslErr(400, 'BAD_WORD', 'Синоним — от 2 букв, без цифр, почт и ссылок');
    $cat = vslId($in['cat_id'] ?? 0);
    if (!vscatValid($cat, 'any')) vslErr(400, 'BAD_CATEGORY', 'Такой категории нет на сайте');
    $fromMiss = isset($in['from_miss']) ? vslId($in['from_miss']) : null;
    DB::transaction(function () use ($word, $cat, $fromMiss, $A, $T_MISS) {   // транзакции — только DB::transaction() (ЕР-17)
        db()->prepare('INSERT INTO ' . VSCAT_T_SYN . ' (word, cat_id, active, from_miss, added_by, created_at) VALUES (?, ?, 1, ?, ?, UTC_TIMESTAMP())
            ON DUPLICATE KEY UPDATE active = 1')->execute([$word, $cat, $fromMiss, (int)$A['id']]);
        if ($fromMiss) db()->prepare('UPDATE ' . $T_MISS . " SET status = 'done' WHERE id = ? AND set_code = 'dict:cats'")->execute([$fromMiss]);
    });
    vscatDrop();
    vsdLog($A, 'catpick_syn_add', 'catpick', ['word' => $word, 'cat_id' => $cat, 'path' => vscaPath($cat), 'from_miss' => $fromMiss]);
    vslOk(['ok' => true] + vscaState($T_MISS, true));
}
if ($act === 'syn_set') {
    $id = vslId($in['id'] ?? 0); $on = !empty($in['active']) ? 1 : 0;
    $st = db()->prepare('SELECT word, cat_id, active FROM ' . VSCAT_T_SYN . ' WHERE id = ?'); $st->execute([$id]); $old = $st->fetch(PDO::FETCH_ASSOC);
    if (!$old) vslErr(404, 'NOT_FOUND');
    db()->prepare('UPDATE ' . VSCAT_T_SYN . ' SET active = ? WHERE id = ?')->execute([$on, $id]);
    vscatDrop();
    vsdLog($A, 'catpick_syn_set', 'catpick', ['before' => $old, 'after' => ['active' => $on]]);
    vslOk(['ok' => true] + vscaState($T_MISS, true));
}
if ($act === 'miss_set') {
    $ids = vslIds($in['ids'] ?? null, 200);
    $stt = in_array($in['status'] ?? '', ['hidden', 'new'], true) ? (string)$in['status'] : '';
    if ($stt === '' || !$ids) vslErr(400, 'BAD_STATUS');
    $ph = implode(',', array_fill(0, count($ids), '?'));
    db()->prepare('UPDATE ' . $T_MISS . " SET status = ? WHERE set_code = 'dict:cats' AND id IN ($ph)")->execute(array_merge([$stt], $ids));
    vsdLog($A, 'catpick_miss_set', 'catpick', ['ids' => $ids, 'status' => $stt]);
    vslOk(['ok' => true] + vscaState($T_MISS));
}
if ($act === 'pop_add' || $act === 'pop_del') {
    $cat = vslId($in['cat_id'] ?? 0);
    if ($act === 'pop_add') {
        if (!vscatValid($cat, 'leaf')) vslErr(400, 'BAD_CATEGORY', 'Только конечная категория дерева');
        if ((int)vsdOne('SELECT COUNT(*) FROM ' . VSCAT_T_POP) >= 12) vslErr(400, 'TOO_MANY', 'Популярных — не больше 12');
        $pos = (int)vsdOne('SELECT IFNULL(MAX(pos), 0) + 1 FROM ' . VSCAT_T_POP);
        db()->prepare('INSERT IGNORE INTO ' . VSCAT_T_POP . ' (cat_id, pos, added_by, created_at) VALUES (?, ?, ?, UTC_TIMESTAMP())')->execute([$cat, $pos, (int)$A['id']]);
    } else db()->prepare('DELETE FROM ' . VSCAT_T_POP . ' WHERE cat_id = ?')->execute([$cat]);
    vscatDrop();
    vsdLog($A, 'catpick_' . $act, 'catpick', ['cat_id' => $cat, 'path' => vscaPath($cat)]);
    vslOk(['ok' => true] + vscaState($T_MISS, true));
}
vslErr(400, 'BAD_ACTION');
