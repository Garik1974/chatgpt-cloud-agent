<?php
/**
 * ВикСейл — помощники Гарик и Ника: общая библиотека v1.2 (пакет 54, 16.10.2026; 17.10 — анимация; 18.10 — приветствие в кабинете).
 * Хранение: таблица vs_mascot_versions (каждое сохранение админки = новая версия, текущая — is_current = 1; история и «вернуть версию»).
 * Публичные настройки кэшируются в файл VSM_CACHE (перезаписывается при сохранении) — страницы сайта не ходят в БД ради помощника.
 * БЕЗОПАСНОСТЬ: всё, что приходит из админки, проходит vsmClean() — белые списки ключей, длины, диапазоны; тексты — vslText() (без тегов);
 * на сайте тексты выводятся только через textContent; JSON в странице — с JSON_HEX_* (нельзя «закрыть» <script>).
 */
declare(strict_types=1);

if (!defined('VSM_T_VER'))   define('VSM_T_VER', 'vs_mascot_versions');
if (!defined('VSM_T_STAT'))  define('VSM_T_STAT', 'vs_mascot_stats');
if (!defined('VSM_T_USERS')) define('VSM_T_USERS', 'users');                       // АДАПТЕР: таблица пользователей (как VSR_T_USERS пакета 47)
if (!defined('VSM_CACHE'))   define('VSM_CACHE', ($_SERVER['DOCUMENT_ROOT'] ?? __DIR__) . '/../cache/vs_mascot.json');   // вне корня сайта

/** Разделы сайта, которые можно отдать помощнику. АДАПТЕР: заменить на чтение дерева категорий сайта (slug => название). */
function vsmCats(): array {
    return [
        'transport' => 'Транспорт (весь раздел)', 'avto' => 'Автомобили', 'moto' => 'Мотоциклы и мототехника', 'gruzoviki' => 'Грузовики и автобусы',
        'spectehnika' => 'Спецтехника', 'vodnyj' => 'Водный транспорт', 'zapchasti' => 'Запчасти и аксессуары',
        'lichnye_veschi' => 'Личные вещи (весь раздел)', 'odezhda' => 'Одежда', 'obuv' => 'Обувь', 'veschi' => 'Вещи для дома', 'detskie' => 'Детские вещи',
        'dom_dacha' => 'Для дома и дачи', 'mebel' => 'Мебель и интерьер', 'nedvizhimost' => 'Недвижимость (весь раздел)', 'kvartiry' => 'Квартиры',
        'komnaty' => 'Комнаты', 'doma' => 'Дома, дачи, коттеджи', 'elektronika' => 'Электроника', 'hobbi' => 'Хобби и отдых', 'zhivotnye' => 'Животные',
    ];
}
const VSM_FIELDS = ['avatar' => 'Фото профиля', 'city' => 'Город', 'about' => 'О себе', 'email' => 'Почта', 'phone' => 'Телефон'];

function vsmDefaults(): array {
    return [
        'on' => true, 'every_min' => 5, 'per_visit' => 3, 'mobile' => true, 'm_side' => 'left', 'm_bottom' => 76,
        'helpers' => [
            'garik' => ['cats' => ['transport', 'avto', 'moto', 'gruzoviki', 'spectehnika', 'vodnyj', 'zapchasti']],
            'nika'  => ['cats' => ['lichnye_veschi', 'odezhda', 'obuv', 'veschi', 'mebel', 'dom_dacha', 'kvartiry']],
        ],
        'lines' => [
            'garik' => ['Загляните в фото — там видно состояние кузова.', 'Сравните пробег и год — так проще выбрать.', 'Напишите продавцу, если остались вопросы.'],
            'nika'  => ['Посмотрите все фото — так видно ткань и цвет.', 'Уточните размеры у продавца — это быстро.', 'Сохраните в избранное, чтобы не потерять.'],
        ],
        'likes' => ['garik' => ['Класс!', 'Хороший вариант.'], 'nika' => ['Мило!', 'Хороший вариант.']],
        'welcome' => ['title' => 'Поздравляем с регистрацией!',
                      'text' => 'Я покажу, что ещё стоит заполнить в профиле — так покупателям проще вам доверять. Это займёт пару минут.'],
        'fields' => ['avatar' => 'Добавьте фото профиля — с ним вам отвечают охотнее.', 'city' => 'Укажите город — покажем объявления рядом с вами.',
                     'about' => 'Пара слов о себе — покупателям так спокойнее.', 'email' => 'Подтвердите почту — сюда придут важные письма.',
                     'phone' => 'Подтвердите телефон — это защищает аккаунт.'],
    ];
}

/** Строгая проверка настроек из админки. $errs — понятные сообщения по полям (сервер повторяет проверки браузера). */
function vsmClean($in, array &$errs = []): array {
    $d = vsmDefaults(); $o = $d;
    if (!is_array($in)) { $errs['data'] = 'Нет данных'; return $o; }
    $int = function ($v, int $min, int $max, string $k) use (&$errs): int {
        if (!is_int($v) && !(is_string($v) && preg_match('/^\d{1,4}$/', $v))) { $errs[$k] = "Число от $min до $max"; return $min; }
        $v = (int)$v; if ($v < $min || $v > $max) { $errs[$k] = "Число от $min до $max"; return max($min, min($max, $v)); }
        return $v;
    };
    $o['on'] = ($in['on'] ?? false) === true;
    $o['mobile'] = ($in['mobile'] ?? false) === true;
    $o['every_min'] = $int($in['every_min'] ?? 5, 1, 240, 'every_min');
    $o['per_visit'] = $int($in['per_visit'] ?? 3, 0, 10, 'per_visit');
    $o['m_bottom'] = $int($in['m_bottom'] ?? 76, 0, 240, 'm_bottom');
    $o['m_side'] = in_array($in['m_side'] ?? '', ['left', 'right'], true) ? $in['m_side'] : 'left';
    $cats = vsmCats(); $taken = [];
    foreach (['garik', 'nika'] as $h) {
        $c = $in['helpers'][$h]['cats'] ?? [];
        $c = is_array($c) ? array_values(array_unique(array_filter($c, fn($s) => is_string($s) && isset($cats[$s])))) : [];
        foreach ($c as $s) { if (isset($taken[$s])) $errs["cats_$h"] = 'Раздел «' . $cats[$s] . '» уже отдан другому помощнику'; $taken[$s] = $h; }
        $o['helpers'][$h]['cats'] = array_slice($c, 0, 40);
        foreach (['lines' => [20, 90], 'likes' => [10, 40]] as $k => [$n, $max]) {
            $a = $in[$k][$h] ?? [];
            if (!is_array($a)) $a = [];
            $out = [];
            foreach ($a as $i => $s) {
                if (!is_string($s)) continue;
                if (mb_strlen(trim($s)) > $max) $errs["{$k}_$h"] = "Каждая реплика — до $max знаков";
                $s = vslText($s, $max); if ($s !== '') $out[] = $s;
            }
            if (count($out) > $n) $errs["{$k}_$h"] = "Не больше $n реплик";
            if (!$out) $errs["{$k}_$h"] = 'Нужна хотя бы одна реплика';
            $o[$k][$h] = array_slice($out, 0, $n) ?: $d[$k][$h];
        }
    }
    $t = vslText($in['welcome']['title'] ?? '', 60); $x = vslText($in['welcome']['text'] ?? '', 200);
    if ($t === '') $errs['welcome_title'] = 'Заголовок — от 1 до 60 знаков';
    if ($x === '') $errs['welcome_text'] = 'Текст — от 1 до 200 знаков';
    $o['welcome'] = ['title' => $t ?: $d['welcome']['title'], 'text' => $x ?: $d['welcome']['text']];
    foreach (VSM_FIELDS as $k => $_) {
        $v = vslText($in['fields'][$k] ?? '', 90);
        if ($v === '') $errs["field_$k"] = 'Подсказка — от 1 до 90 знаков';
        $o['fields'][$k] = $v ?: $d['fields'][$k];
    }
    return $o;
}

/** Текущая версия из БД (или значения по умолчанию). */
function vsmCurrent(): array {
    try {
        $r = db()->query('SELECT id, data FROM ' . VSM_T_VER . ' WHERE is_current = 1 ORDER BY id DESC LIMIT 1')->fetch(PDO::FETCH_ASSOC);
        if ($r) { $d = json_decode((string)$r['data'], true); if (is_array($d)) { $e = []; return ['id' => (int)$r['id'], 'data' => vsmClean($d, $e)]; } }
    } catch (Throwable $e) { error_log('vsm current: ' . $e->getMessage()); }
    return ['id' => 0, 'data' => vsmDefaults()];
}

/** Публичная часть для страниц сайта: имена, позы, картинки — константы; из БД — только проверенные настройки и тексты. */
function vsmPublic(?array $data = null): array {
    $d = $data ?? vsmCurrentCached();
    $poseG = ['peek' => 'garik_peek', 'point' => 'garik_point', 'like' => 'garik_like', 'shrug' => 'garik_shrug', 'wave' => 'garik_wave', 'joy' => 'garik_joy', 'down' => 'garik_point'];
    $poseN = array_fill_keys(array_keys($poseG), 'nika_base');   // новые позы Ники — дописать сюда имена файлов (см. NOTES, «Позы»)
    return [
        'on' => (bool)$d['on'] && vsmFlag(), 'every_min' => $d['every_min'], 'per_visit' => $d['per_visit'], 'mobile' => (bool)$d['mobile'],
        'm_side' => $d['m_side'], 'm_bottom' => $d['m_bottom'], 'base' => '/img/mascot/', 'v' => '1',
        'helpers' => ['garik' => ['name' => 'Гарик', 'cats' => $d['helpers']['garik']['cats'], 'poses' => $poseG],
                      'nika'  => ['name' => 'Ника',  'cats' => $d['helpers']['nika']['cats'],  'poses' => $poseN]],
        'lines' => $d['lines'], 'likes' => $d['likes'], 'welcome' => $d['welcome'], 'fields' => $d['fields'],
        'anim' => vsmAnim(),                                                                          // 17.10: живая анимация (вкл/выкл, сценарий 1–3); пути движка — в коде vs-mascot.js
        'greet' => vsmGreet(),                                                                        // 18.10: приветствие в кабинете (время, частота, пауза, ночь)
    ];
}
/* ---------- 17.10.2026: «Живая анимация Гарика и Ники» — выключатель и сценарий (админка 59, Владелец/Бухгалтер) ---------- */
if (!defined('VSM_T_ANIM'))     define('VSM_T_ANIM', 'vs_mascot_anim');
if (!defined('VSM_ANIM_CACHE')) define('VSM_ANIM_CACHE', ($_SERVER['DOCUMENT_ROOT'] ?? __DIR__) . '/../cache/vs_mascot_anim.json');   // вне корня сайта
/** Текущие настройки анимации: кэш-файл (без запроса к БД на страницах сайта) → таблица → по умолчанию (вкл, сценарий 1). */
function vsmAnim(): array {
    return vsmSettingCached('anim');
}
/** Сохранить (вызывает только API админки после проверки роли Владелец/Бухгалтер и записи в журнал). */
function vsmAnimSave(bool $on, int $sc, int $adminId): void {
    if (!in_array($sc, [1, 2, 3], true)) $sc = 1;
    db()->prepare('INSERT INTO ' . VSM_T_ANIM . ' (id, on_flag, scenario, updated_by, updated_at) VALUES (1, ?, ?, ?, UTC_TIMESTAMP())
                   ON DUPLICATE KEY UPDATE on_flag = VALUES(on_flag), scenario = VALUES(scenario), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')
        ->execute([$on ? 1 : 0, $sc, $adminId]);
    @file_put_contents(VSM_ANIM_CACHE, json_encode(['on' => $on, 'scenario' => $sc]), LOCK_EX);
}

/* ---------- 18.10.2026: «Приветствие в кабинете» — помощник выходит, здоровается и уходит (админка 59, Владелец/Бухгалтер) ----------
   Хранение: таблица vs_mascot_greet (одна строка id = 1, JSON) + кэш-файл. Сайт получает через vsmPublic() → 'greet'.
   Что настраивается: вкл/выкл, повторные приветствия, время показа (первый/повторный вход), «не чаще раза в N дней»,
   «отказов подряд до паузы», «пауза, дней», «ночью тише». Тексты кнопок и меню помощи — константы кода (без HTML). */
if (!defined('VSM_T_GREET'))     define('VSM_T_GREET', 'vs_mascot_greet');
if (!defined('VSM_GREET_CACHE')) define('VSM_GREET_CACHE', ($_SERVER['DOCUMENT_ROOT'] ?? __DIR__) . '/../cache/vs_mascot_greet.json');   // вне корня сайта
function vsmGreetDefaults(): array {
    return ['on' => true, 'repeat' => true, 'first_s' => 12, 'repeat_s' => 7, 'every_days' => 3, 'no_limit' => 3, 'pause_days' => 7, 'night' => true,
            'games' => true, 'games_s' => 7, 'games_every' => 1, 'games_who' => 'user',
            'ingame' => true, 'ingame_s' => 4, 'ingame_win' => true, 'ingame_limit' => true];   // 19.10: помощник внутри игр (похвала / лимит)   // 19.10: приглашение в «Играх» (vs-mascot v1.3)
}
/** Строгая проверка (сервер повторяет проверки админки). $errs — понятные сообщения по полям. */
function vsmGreetClean($in, array &$errs = []): array {
    $d = vsmGreetDefaults(); $o = $d;
    if (!is_array($in)) { $errs['greet'] = 'Нет данных'; return $o; }
    foreach (['on', 'repeat', 'night', 'games', 'ingame', 'ingame_win', 'ingame_limit'] as $k) {
        if (array_key_exists($k, $in) && !is_bool($in[$k])) $errs[$k] = 'Включено или выключено';
        $o[$k] = array_key_exists($k, $in) ? ($in[$k] === true) : $d[$k];
    }
    foreach (['first_s' => [8, 20], 'repeat_s' => [5, 12], 'every_days' => [0, 30], 'no_limit' => [2, 5], 'pause_days' => [1, 30], 'games_s' => [5, 12], 'games_every' => [0, 30], 'ingame_s' => [3, 6]] as $k => [$min, $max]) {
        $v = $in[$k] ?? $d[$k];
        if (!is_int($v) || $v < $min || $v > $max) { $errs[$k] = "Число от $min до $max"; $v = is_int($v) ? max($min, min($max, $v)) : $d[$k]; }
        $o[$k] = $v;
    }
    $w = $in['games_who'] ?? $d['games_who'];                                                       // 19.10: только из белого списка
    if (!is_string($w) || !in_array($w, ['user', 'garik', 'nika'], true)) { if (array_key_exists('games_who', $in)) $errs['games_who'] = 'Кто приглашает: user, garik или nika'; $w = $d['games_who']; }
    $o['games_who'] = $w;
    return $o;
}
/** Текущие настройки: кэш-файл (без запроса к БД на страницах) → таблица → по умолчанию. */
function vsmGreet(): array {
    return vsmSettingCached('greet');
}
/** Сохранить (вызывает только API админки после проверки роли Владелец/Бухгалтер; запись в журнал делает API). */
function vsmGreetSave(array $g, int $adminId): void {
    $e = []; $g = vsmGreetClean($g, $e);
    db()->prepare('INSERT INTO ' . VSM_T_GREET . ' (id, data, updated_by, updated_at) VALUES (1, ?, ?, UTC_TIMESTAMP())
                   ON DUPLICATE KEY UPDATE data = VALUES(data), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)')
        ->execute([json_encode($g), $adminId]);
    @file_put_contents(VSM_GREET_CACHE, json_encode($g), LOCK_EX);
}
/* AP-094: единая граница записи настройки и обязательного аудита.
 * Файловый кеш — только производная от подтверждённой строки БД. */
function vsmSettingCachePath(string $kind): string {
    if ($kind === 'anim') return VSM_ANIM_CACHE;
    if ($kind === 'greet') return VSM_GREET_CACHE;
    throw new InvalidArgumentException('MASCOT_SETTING_KIND');
}
function vsmSettingClean(string $kind, $value): array {
    if ($kind === 'greet') { $e = []; return vsmGreetClean($value, $e); }
    if ($kind !== 'anim') throw new InvalidArgumentException('MASCOT_SETTING_KIND');
    if (!is_array($value)) return ['on' => true, 'scenario' => 1];
    $sc = (int)($value['scenario'] ?? 1);
    return ['on' => !empty($value['on']), 'scenario' => in_array($sc, [1, 2, 3], true) ? $sc : 1];
}
function vsmSettingReadDb(string $kind, bool $forUpdate = false): array {
    $sql = $kind === 'anim' ? 'SELECT on_flag, scenario FROM ' . VSM_T_ANIM . ' WHERE id = 1'
        : 'SELECT data FROM ' . VSM_T_GREET . ' WHERE id = 1';
    if ($kind !== 'anim' && $kind !== 'greet') throw new InvalidArgumentException('MASCOT_SETTING_KIND');
    $st = db()->query($sql . ($forUpdate ? ' FOR UPDATE' : ''));
    if (!$st) throw new RuntimeException('MASCOT_READ_FAILED');
    $r = $st->fetch(PDO::FETCH_ASSOC);
    if (!$r) return vsmSettingClean($kind, null);
    return vsmSettingClean($kind, $kind === 'anim' ? ['on' => (int)$r['on_flag'] === 1, 'scenario' => (int)$r['scenario']]
        : json_decode((string)$r['data'], true));
}
/** Отдельный постоянный lock-файл: чтение, инвалидация и обновление используют один замок. */
function vsmSettingCacheLock(string $file, bool $wait = false) {
    $path = $file . '.lock';
    clearstatcache(true, $path);
    if (is_link($path) || (file_exists($path) && !is_file($path))) return null;
    $h = @fopen($path, 'c+b');
    if (!$h) return null;
    for ($i = 0; $i < ($wait ? 50 : 1); $i++) {
        if (@flock($h, LOCK_EX | LOCK_NB)) return $h;
        if ($wait) usleep(20000);
    }
    fclose($h);
    return null;
}
function vsmSettingCacheRelease($h): void {
    if (is_resource($h)) { flock($h, LOCK_UN); fclose($h); }
}
function vsmSettingCacheInvalidate(string $file): void {
    clearstatcache(true, $file);
    if (is_link($file) || (file_exists($file) && (!is_file($file) || !@unlink($file)))) {
        throw new RuntimeException('MASCOT_CACHE_INVALIDATE_FAILED');
    }
}
function vsmSettingCacheWrite(string $file, array $data): bool {
    clearstatcache(true, $file);
    if (is_link($file) || (file_exists($file) && !is_file($file))) return false;
    $json = json_encode($data, JSON_THROW_ON_ERROR);
    $n = @file_put_contents($file, $json, LOCK_EX);
    if ($n === strlen($json)) return true;
    if (is_file($file) && !is_link($file)) @unlink($file);
    return false;
}
function vsmSettingCached(string $kind): array {
    $file = vsmSettingCachePath($kind);
    $lock = vsmSettingCacheLock($file);
    try {
        clearstatcache(true, $file);
        if ($lock !== null && !is_link($file) && is_file($file) && filemtime($file) > time() - 86400) {
            $data = json_decode((string)@file_get_contents($file), true);
            if (is_array($data)) return vsmSettingClean($kind, $data);
        }
        $data = vsmSettingReadDb($kind);
        if ($lock !== null) vsmSettingCacheWrite($file, $data);
        return $data;
    } catch (Throwable $e) {
        error_log('vsm setting: ' . get_class($e));
        return vsmSettingClean($kind, null);
    } finally { vsmSettingCacheRelease($lock); }
}
function vsmSettingSaveAtomic(array $A, string $kind, array $new, string $note): array {
    $file = vsmSettingCachePath($kind);
    $new = vsmSettingClean($kind, $new);
    $lock = vsmSettingCacheLock($file, true);
    if ($lock === null) throw new RuntimeException('MASCOT_CACHE_LOCK_UNAVAILABLE');
    $pdo = db();
    $own = false;
    try {
        if ($pdo->inTransaction() || !$pdo->beginTransaction()) throw new RuntimeException('MASCOT_TRANSACTION_UNAVAILABLE');
        $own = true;
        $before = vsmSettingReadDb($kind, true);
        $changed = $before !== $new;
        if ($changed) {
            if ($kind === 'anim') {
                $st = $pdo->prepare('INSERT INTO ' . VSM_T_ANIM . ' (id, on_flag, scenario, updated_by, updated_at) VALUES (1, ?, ?, ?, UTC_TIMESTAMP())
                       ON DUPLICATE KEY UPDATE on_flag = VALUES(on_flag), scenario = VALUES(scenario), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)');
                $args = [$new['on'] ? 1 : 0, $new['scenario'], (int)$A['id']];
                $section = 'mascot_anim'; $target = 'Живая анимация помощников';
            } else {
                $st = $pdo->prepare('INSERT INTO ' . VSM_T_GREET . ' (id, data, updated_by, updated_at) VALUES (1, ?, ?, UTC_TIMESTAMP())
                       ON DUPLICATE KEY UPDATE data = VALUES(data), updated_by = VALUES(updated_by), updated_at = VALUES(updated_at)');
                $args = [json_encode($new, JSON_THROW_ON_ERROR), (int)$A['id']];
                $section = 'mascot_greet'; $target = 'Приветствие помощника в кабинете';
            }
            if (!$st || !$st->execute($args)) throw new RuntimeException('MASCOT_SAVE_FAILED');
            vsdOARequired($pdo, $A, $section, 'change', $target . ($note !== '' ? ' · ' . $note : ''), $before, $new);
        }
        // Удаляем только старую производную под замком перед commit. При откате
        // кеш будет восстановлен чтением прежней строки; старый файл не переживёт commit.
        vsmSettingCacheInvalidate($file);
        if (!$pdo->commit()) throw new RuntimeException('MASCOT_COMMIT_UNCONFIRMED');
        $own = false;
        $cacheOk = false;
        try { $cacheOk = vsmSettingCacheWrite($file, $new); }
        catch (Throwable $e) { error_log('vsm cache after commit: ' . get_class($e)); }
        return ['changed' => $changed, 'cache_ok' => $cacheOk];
    } catch (Throwable $e) {
        if ($own && $pdo->inTransaction()) $pdo->rollBack();
        throw $e;
    } finally { vsmSettingCacheRelease($lock); }
}

/** АДАПТЕР (этап 0): у человека открыта жалоба или спор → помощник в кабинете молчит. Таблицы жалоб/споров — сверить на сайте
    (пакеты 04 «Заказы и сделки», 32 «Автомодератор», 66 «Модерация»). Пока функций нет — false (помощник смотрит ещё и на страницу). */
function vsmUserQuiet(int $uid): bool {
    if ($uid <= 0) return false;
    try {
        if (function_exists('vsUserHasOpenDispute') && vsUserHasOpenDispute($uid)) return true;
        if (function_exists('vsUserHasOpenComplaint') && vsUserHasOpenComplaint($uid)) return true;
    } catch (Throwable $e) { error_log('vsm quiet: ' . get_class($e)); }
    return false;
}

function vsmFlag(): bool { return function_exists('feature') ? vslOn('mascot') : true; }   // общий выключатель сайта 'mascot' (config_flags)

function vsmCurrentCached(): array {
    $f = VSM_CACHE;
    if (is_file($f) && filemtime($f) > time() - 86400) {
        $d = json_decode((string)@file_get_contents($f), true);
        if (is_array($d)) { $e = []; return vsmClean($d, $e); }
    }
    $c = vsmCurrent()['data']; vsmCacheWrite($c); return $c;
}
function vsmCacheWrite(array $data): void {
    $f = VSM_CACHE; $dir = dirname($f);
    if (!is_dir($dir)) @mkdir($dir, 0750, true);
    $tmp = $f . '.' . bin2hex(random_bytes(4));
    if (@file_put_contents($tmp, json_encode($data, JSON_UNESCAPED_UNICODE), LOCK_EX) !== false) @rename($tmp, $f); else error_log('vsm cache: write failed');
}

/** Помощник вошедшего пользователя: helper ('garik'|'nika'|null), off (bool); 18.10: greet (здороваться в кабинете), steps_off (строка «Первые шаги» скрыта), quiet (открыта жалоба/спор). */
function vsmUserPref(int $uid): ?array {
    if ($uid <= 0) return null;
    try {
        $st = db()->prepare('SELECT mascot_helper, mascot_off, mascot_greet, mascot_steps_off FROM ' . VSM_T_USERS . ' WHERE id = ? LIMIT 1'); $st->execute([$uid]);
        $r = $st->fetch(PDO::FETCH_ASSOC);
        if ($r) return ['helper' => in_array($r['mascot_helper'], ['garik', 'nika'], true) ? $r['mascot_helper'] : null, 'off' => (int)$r['mascot_off'] === 1,
                        'greet' => (int)$r['mascot_greet'] !== 0, 'steps_off' => (int)$r['mascot_steps_off'] === 1, 'quiet' => vsmUserQuiet($uid)];   // 18.10
    } catch (Throwable $e) { error_log('vsm pref: ' . $e->getMessage()); }
    return null;
}
/** Для регистрации (пакет 47): выбор человека или случайный. Пол не спрашиваем. */
function vsmPickHelper($v): string { return in_array($v, ['garik', 'nika'], true) ? $v : (random_int(0, 1) ? 'garik' : 'nika'); }
