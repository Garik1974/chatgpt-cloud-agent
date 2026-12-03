<?php
/**
 * ВикСейл — bootstrap.php (загрузчик окружения) v0.2 — минимальный каркас для доски.
 * Читает ../private/vs.env (создаёт install.php), поднимает сессию, PDO, регистрирует
 * базовые функции ТЗ v7. Ключи БД — по именам install.php: VS_DB_HOST/PORT/NAME/USER/PASS.
 */
declare(strict_types=1);
ini_set('display_errors', '0');
ini_set('log_errors', '1');
error_reporting(E_ALL);

/* 1. env-файл (KEY=VALUE) — если есть */
// Fixed metadata from this existing loader pass; never values or actual paths.
$GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META'] = [
    'schema' => 'owner_key_env_provenance_v1', 'loader_completed' => false,
    'env_at_entry' => 'not_observed', 'loader_file_class' => 'not_observed',
    'loader_file_check' => 'not_observed', 'owner_key_line_seen' => false,
    'owner_key_import' => 'not_attempted'];
try {
    $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['env_at_entry'] =
        getenv('VS_OWNER_KEY') === false ? 'absent' : 'present';
} catch (Throwable $vsOwnerKeyProvenanceError) { }
unset($vsOwnerKeyProvenanceError);
// vs.env в private/ рядом с сайтом (в корне или в /test/)
if (getenv('VS_PRIVATE_DIR')) {
    $vsEnvFile = rtrim(getenv('VS_PRIVATE_DIR'), '/\\') . '/vs.env';
    $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['loader_file_class'] = 'private_dir_override';
} elseif (is_file(__DIR__ . '/private/vs.env')) {
    $vsEnvFile = __DIR__ . '/private/vs.env';
    $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['loader_file_class'] = 'site_root_private';
} else {
    $vsEnvFile = dirname(__DIR__) . '/private/vs.env';
    $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['loader_file_class'] = 'parent_root_private';
}
if (is_file($vsEnvFile)) {
    $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['loader_file_check'] = 'exists';
    foreach (file($vsEnvFile, FILE_IGNORE_NEW_LINES) as $line) {
        $line = trim($line);
        if ($line === '' || $line[0] === '#' || !str_contains($line, '=')) continue;
        [$k, $v] = explode('=', $line, 2);
        if ($k === 'VS_OWNER_KEY') $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['owner_key_line_seen'] = true;
        if ($k !== '' && getenv($k) === false) {
            putenv("$k=$v"); $_ENV[$k] = $v;
            if ($k === 'VS_OWNER_KEY') {
                $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['owner_key_import'] = 'observation_unavailable';
                try {
                    $vsOwnerKeyImportedObservation = getenv('VS_OWNER_KEY');
                    $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['owner_key_import'] =
                        $vsOwnerKeyImportedObservation === false ? 'selected_absent_after_assignment' :
                        ($vsOwnerKeyImportedObservation === $v ? 'selected_matches_imported_line' : 'selected_differs_from_imported_line');
                } catch (Throwable $vsOwnerKeyProvenanceError) { }
                unset($vsOwnerKeyImportedObservation, $vsOwnerKeyProvenanceError);
            }
        }
    }
} else {
    $GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['loader_file_check'] = 'missing';
}
$GLOBALS['VS64_OWNER_KEY_BOOTSTRAP_META']['loader_completed'] = true;

if (!defined('VS_BASE_PATH')) define('VS_BASE_PATH', ''); // пусто '' при переносе в корень
if (!function_exists('vsUrl')) {
    function vsUrl(string $path = ''): string {
        $path = '/' . ltrim($path, '/');
        return rtrim(VS_BASE_PATH, '/') . $path;
    }
}
if (!defined('VS_ROOT'))    define('VS_ROOT', __DIR__);
if (!defined('VS_PRIVATE')) define('VS_PRIVATE', getenv('VS_PRIVATE_DIR') ?: (dirname(__DIR__) . '/private'));

/* 3. PDO singleton */
if (!function_exists('db')) {
    function db(): PDO {
        static $pdo = null;
        if ($pdo instanceof PDO) return $pdo;
        $host = getenv('VS_DB_HOST') ?: (getenv('DB_HOST') ?: 'localhost');
        $port = getenv('VS_DB_PORT') ?: (getenv('DB_PORT') ?: '3306');
        $name = getenv('VS_DB_NAME') ?: (getenv('DB_NAME') ?: '');
        $user = getenv('VS_DB_USER') ?: (getenv('DB_USER') ?: '');
        $pass = getenv('VS_DB_PASS') ?: (getenv('DB_PASS') ?: '');
        $cs   = getenv('VS_DB_CHARSET') ?: 'utf8mb4';
        $dsn  = "mysql:host=$host;port=$port;dbname=$name;charset=$cs";
        $pdo  = new PDO($dsn, $user, $pass, [
            PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
            PDO::ATTR_EMULATE_PREPARES   => false,
        ]);
        return $pdo;
    }
}

/* 3.5. Таблицы ядра VsCatTree/VsSuggest — соответствие боевой БД */
if (!defined('VSCAT_T'))        define('VSCAT_T', 'categories');
if (!defined('VSCAT_WHERE'))    define('VSCAT_WHERE', 'active = 1');
if (!defined('VSCAT_T_ADS'))    define('VSCAT_T_ADS', 'ads');
if (!defined('VSCAT_ADS_WHERE')) define('VSCAT_ADS_WHERE', "status = 'published' AND hidden = 0");
/* 4. Фичефлаги */
if (!function_exists('feature')) {
    function feature(string $name): bool {
        static $cache = null;
        if ($cache === null) {
            $cache = [];
            try {
                $rows = db()->query("SELECT `k`,`v` FROM `vs_settings` WHERE `k` LIKE 'feature.%'")->fetchAll();
                foreach ($rows as $r) $cache[$r['k']] = (string)$r['v'];
            } catch (Throwable $e) { }
        }
        return filter_var($cache['feature.' . $name] ?? '0', FILTER_VALIDATE_BOOLEAN);
    }

if (!function_exists('vsFlag')) {
    /** Универсальная обёртка для vscOn()/vslOn() — алиас feature(). */
    function vsFlag(string $name): bool { return feature($name); }
}

}

/* 4.5. Сессия */
$vsAdminPath = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
/* 2026-11-18: изоляция включена и для прежней админки /admin/* — иначе currentAdmin() там
   никогда не возвращает админа, и все старые страницы уводили на /admin/login.php (которого нет). */
$vsAdminIsolated = is_string($vsAdminPath)
    && ($vsAdminPath === '/admin2' || str_starts_with($vsAdminPath, '/admin2/') || str_starts_with($vsAdminPath, '/api/v7/admin/')
        || $vsAdminPath === '/admin' || str_starts_with($vsAdminPath, '/admin/'))
    && feature('dash.iso');


if ($vsAdminIsolated) {
    require_once __DIR__ . '/lib/dash/VsAdminGuard.php';
    require_once __DIR__ . '/lib/dash/VsAdminSessionBridge.php';
    session_name('vssid');
    vsdAdminSessionBegin();
}

if (session_status() !== PHP_SESSION_ACTIVE) {
    session_set_cookie_params([
        'lifetime' => 0,
        'path'     => '/',
        'secure'   => (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off'),
        'httponly' => true,
        'samesite' => 'Strict',
    ]);
    session_name('vssid');
    @session_start();
}

/* 5. CSRF */
if (!function_exists('csrfToken')) {
    function csrfToken(): string {
        if (empty($_SESSION['csrf'])) $_SESSION['csrf'] = bin2hex(random_bytes(32));
        return $_SESSION['csrf'];
    }
}
if (!function_exists('csrfCheck')) {
    function csrfCheck(string $t): bool {
        return $t !== '' && !empty($_SESSION['csrf']) && hash_equals($_SESSION['csrf'], $t);
    }
}

/* 6. Пользователь */
if (!function_exists('currentUserId')) {
    function currentUserId(): ?int { return !empty($_SESSION['uid']) ? (int)$_SESSION['uid'] : null; }
}
if (!function_exists('isAdmin')) {
    function isAdmin(): bool { return !empty($_SESSION['admin_id']); }
}

/* 7. DB::transaction */
if (!class_exists('DB')) {
    final class DB {
        public static function transaction(callable $fn) {
            $pdo = db();
            $pdo->beginTransaction();
            try { $r = $fn($pdo); $pdo->commit(); return $r; }
            catch (Throwable $e) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $e; }
        }
    }
}

/* Form routes use the actual common library, never bootstrap placeholders. */
$vsFormPath = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
$vsPublicAuthContext = in_array($vsFormPath, ['/api/v7/auth/enter/send','/api/v7/auth/enter/check','/api/v7/auth/enter/register'], true);
$vsReceiptCallbackContext = is_string($vsFormPath) && preg_match('~^/api/v7/receipts/callback/[A-Za-z0-9]{32,64}$~D', $vsFormPath) === 1;
$vsListingFormContext = is_string($vsFormPath) && (
    in_array(rtrim($vsFormPath, '/'), ['/account/add-ad','/account/edit-ad'], true)
    || str_starts_with($vsFormPath, '/api/v7/lk/addad/')
    || str_starts_with($vsFormPath, '/api/v7/lk/location/')
);
if ($vsListingFormContext) require_once __DIR__ . '/lib/listings/VsListingRuntime.php';

/* Public browse uses the real common library only on its finite native routes. */
require_once __DIR__ . '/lib/VsPublicBrowse.php';
$vsBrowseNativeContext = is_string($vsFormPath) && vsBrowseNeedsNativeCommon($vsFormPath, $_GET, (string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));

/* 8. Хелперы (базовые) */
if (!$vsAdminIsolated && !$vsListingFormContext && !$vsPublicAuthContext && !$vsReceiptCallbackContext && !$vsBrowseNativeContext && !function_exists('vslText')) {
    function vslText(string $s): string { return trim(preg_replace('/\s+/u', ' ', $s) ?? ''); }
}
if (!$vsAdminIsolated && !$vsListingFormContext && !$vsPublicAuthContext && !$vsReceiptCallbackContext && !$vsBrowseNativeContext && !function_exists('vslRateIp')) { function vslRateIp(string $b, int $l, int $s): void { } }
if (!$vsAdminIsolated && !$vsListingFormContext && !$vsPublicAuthContext && !$vsReceiptCallbackContext && !$vsBrowseNativeContext && !function_exists('vslImage')) { function vslImage($f): ?string { return null; } }
if (!function_exists('vsDo'))     { function vsDo(string $e, array $p = []): void { } }
if (!function_exists('vsHook'))   { function vsHook(string $e, ...$a) { return null; } }


if (!$vsAdminIsolated && !$vsListingFormContext && !$vsPublicAuthContext && !$vsReceiptCallbackContext && !$vsBrowseNativeContext && !function_exists('vslSafeBack')) {
    function vslSafeBack(string $v, string $def = '/account/'): string {
        $v = trim($v);
        if ($v === '' || $v[0] !== '/') return $def;
        if (str_contains($v, '//') || str_contains($v, '\\')) return $def;
        return $v;
    }
}

if ($vsAdminIsolated) {
    if (!str_starts_with((string)$vsAdminPath, '/admin2/api/')) {
        if (!defined('VSL_NO_JSON')) define('VSL_NO_JSON', true);
        require_once __DIR__ . '/api/v7/_lk_common.php';
    }
    vsdAdminSessionGate();
}

if ($vsListingFormContext && !str_starts_with($vsFormPath, '/api/v7/')) {
    if (!defined('VSL_NO_JSON')) define('VSL_NO_JSON', true);
    require_once __DIR__ . '/api/v7/_lk_common.php';
}

/* 2026-11-24: operational dashboard activity, only public HTML GET requests. */
if (PHP_SAPI !== 'cli' && ($_SERVER['REQUEST_METHOD'] ?? '') === 'GET'
    && is_string($vsFormPath) && !preg_match('~^/(?:test/)?(?:admin2?|api)(?:/|$)~', $vsFormPath)) {
    try {
        if (feature('dash.enabled')) {
            require_once __DIR__ . '/lib/dash/VsDash.php';
            vsdTouch(max(0, (int)(currentUserId() ?? 0)));
        }
    } catch (Throwable $e) { error_log('dash59 public activity: ' . get_class($e)); }
}
