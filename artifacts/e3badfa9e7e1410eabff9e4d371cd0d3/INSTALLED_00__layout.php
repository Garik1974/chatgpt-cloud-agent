<?php
/**
 * ВикСейл — пакет 59. ОБЩИЙ КАРКАС нового дашборда: меню слева со счётчиками, шапка, колокольчик, «Администрация», тема.
 *   vsDashLayoutStart('Заголовок', 'ключ_пункта_меню', $nativeScreen = '')  …  vsDashLayoutEnd();
 * Используется: 1) страницами /admin2/ (родные экраны: Сегодня, Боты, Клиенты…); 2) ВСЕМИ старыми страницами админки и страницами пакетов,
 * когда выбран новый вид (cookie vs_admin_view=new) — через одну строку в adminLayoutStart()/adminLayoutEnd() (patch/EDITS, правка 7).
 * Старая админка НЕ удаляется: cookie vs_admin_view=old → всё как раньше.
 */
declare(strict_types=1);
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';

/** Выбран ли новый вид (по умолчанию — флаг dash.default_view: 'old' до приёмки Игорем, потом 'new'). */
function vsDashWanted(): bool {
    if (!vsdOn()) return false;
    $c = (string)($_COOKIE['vs_admin_view'] ?? '');
    if ($c === 'old') return false; if ($c === 'new') return true;
    return (string)vsdFlag('default_view', 'old') === 'new';
}
/** Ключ пункта меню по адресу страницы (для подсветки и кода Бухгалтерии на страницах пакетов). */
function vsDashKeyByUrl(string $uri, string $role): string {
    $best = ''; $len = 0;
    foreach (vsdMenu($role)['groups'] as $g) foreach ($g['items'] as $it) {
        $u = (string)$it['url']; $base = strtok($u, '?');
        if ($u !== '' && (str_starts_with($uri, $u) || ($base !== '/admin2/' && str_starts_with($uri, (string)$base))) && strlen($u) > $len) { $best = $it['key']; $len = strlen($u); }
    }
    return $best;
}
function vsDashLayoutStart(string $title, string $active = '', string $screen = ''): void {
    $A = vsdAdmin();                                                                                   // 401/403 → страница входа делает adminLayout сайта
    $uri = (string)($_SERVER['REQUEST_URI'] ?? '/admin2/');
    if ($active === '') $active = vsDashKeyByUrl($uri, $A['role']);
    vsdGate($A, 'login', false);                                                                       // код из письма при входе (если наладка выключена) — для всех сотрудников
    if (isset(VSDASH_OWNER_AREAS[$active])) vsdOwnerArea($A, $active, false);                         // разделы Владельца (fin_who и др.)
    if (in_array($active, vsdFinanceKeys(), true)) vsdFinanceEnter($A, $active, false);              // «Финансы»: 404 чужим + письмо Владельцу, код на всю категорию, журнал
    elseif (isset(VSDASH_SCOPE_ITEMS[$active])) vsdGate($A, VSDASH_SCOPE_ITEMS[$active], false);      // журнал Владельца
    vsdOA($A, $active ?: 'admin', 'view', mb_substr($title, 0, 120));                                  // журнал Владельца (если включён)
    foreach (vsdMenu($A['role'])['groups'] as $g) foreach ($g['items'] as $it) if ($it['key'] === $active && !empty($it['watch'])) {   // «под наблюдением» (Платёжные системы 60)
        vsdLog($A, 'watch_open', $it['t']);
        if ($A['role'] !== 'owner') {
            require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/admin/VsAdminNotify.php';                     // общий центр уведомлений 53 (вид watch_open — patch/EDITS, правка 8)
            vsAdminNotify('watch_open', 'Открыт раздел «' . $it['t'] . '»', '/admin2/?s=owner_audit', ['owner'], VSDASH_ROLE_T[$A['role']] . ' · ' . vsdMsk(gmdate('Y-m-d H:i:s'), 'd.m.Y H:i'), 'watch:' . $A['id'] . ':' . $it['key'] . ':' . intdiv(time(), 60), 'warn');
        }
    }
    $nonce = base64_encode(random_bytes(12));
    $cspH = $screen !== '' ? 'Content-Security-Policy' : 'Content-Security-Policy-Report-Only';     // старые страницы могут иметь встроенные скрипты — для них пока только отчёт
    header("$cspH: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'nonce-$nonce'; frame-src 'self'; frame-ancestors 'self'; base-uri 'self'; form-action 'self'");
    header('X-Robots-Tag: noindex, nofollow'); header('X-Frame-Options: SAMEORIGIN'); header('Referrer-Policy: same-origin'); header('X-Content-Type-Options: nosniff');
    header('Cache-Control: no-store, private');                                                        // АУДИТ-3 19-10 — исправлено: страницы админки (данные, csrf-token) не кэшируются браузером/прокси
    $e = fn($s) => htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8');
    $GLOBALS['vsd_nonce'] = $nonce;
    $vsdApiBase = vsdFlag('iso', false) ? '/admin2/api' : '/api/v7/admin';
    $vsdModuleOn = static fn(string $key): bool => !function_exists('feature') || filter_var(feature($key) ?? true, FILTER_VALIDATE_BOOLEAN);
    ?><!doctype html>
<html lang="ru" data-theme="dark">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">
<meta name="csrf-token" content="<?= $e(function_exists('csrfToken') ? csrfToken() : '') ?>">
<title><?= $e($title) ?> — ВикСейл Admin</title>
<link rel="stylesheet" href="/admin2/assets/vs-dash.min.css?v=59.20261124.3">
<link rel="stylesheet" href="/admin2/assets/vs-dash-acc.css?v=20261202.0128ad79acdb">
<link rel="stylesheet" href="/admin2/assets/vs-dash-receipts.css?v=20261202.d799b09a4a8d">
<link rel="stylesheet" href="/admin2/assets/vs-dash-rates-expiry.css?v=20261202.8316c86bbbd2">
<link rel="stylesheet" href="/admin2/assets/vs-dash-anim.min.css?v=67.1">
<link rel="stylesheet" href="/admin2/assets/vs-dash-kit.min.css?v=59.1">
<link rel="stylesheet" href="/admin2/assets/vs-dash-vip.min.css?v=59.1">
<link rel="stylesheet" href="/admin2/assets/vs-dash-docs.min.css?v=59.1">
<link rel="stylesheet" href="/admin2/assets/vs-dash-shop.min.css?v=59.1">
<link rel="stylesheet" href="/admin2/assets/vs-dash-shopmoney.css?v=55.1">
<link rel="stylesheet" href="/css/vs-suggest.min.css?v=20261124.2">
<link rel="stylesheet" href="/css/vs-pick.min.css?v=1.0"><link rel="stylesheet" href="/css/vs-catpick.min.css?v=1.0"><!-- 18.10: «Подсказчик категорий» ядра --><link rel="stylesheet" href="/admin2/assets/vs-dash-dicts.min.css?v=59.1"><!-- 18.10: «Справочники» (транспорт, профессии…) -->
<link rel="stylesheet" href="/admin2/assets/vs-dash-business.min.css?v=59.2"><link rel="stylesheet" href="/admin2/assets/vs-dash-suggest.min.css?v=59.1"><link rel="stylesheet" href="/admin2/assets/vs-dash-citysuggest.min.css?v=59.1"><link rel="stylesheet" href="/css/vs-travel.min.css?v=72.1"><!-- 59-modules-css -->
<?php if (!empty($GLOBALS['vsd_extra_css'])) foreach ((array)$GLOBALS['vsd_extra_css'] as $css) echo '<link rel="stylesheet" href="' . $e($css) . '">' . "\n"; ?>
</head>
<body class="vd-body">
<div class="vd" data-vd-root data-api="<?= $e($vsdApiBase) ?>/dash" data-acc-api="<?= $e($vsdApiBase) ?>/acc" data-receipts-api="<?= $e($vsdApiBase) ?>/receipts" data-receipts-help="/admin2/help/receipts.html" data-prices-api="<?= $e($vsdApiBase) ?>/prices" data-coin-expiry-api="<?= $e($vsdApiBase) ?>/coin-expiry" data-notify-api="<?= $e($vsdApiBase) ?>/notify" data-alerts-api="<?= $e($vsdApiBase) ?>/alerts" data-alerts-catalog-ready="<?= is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/alerts/alert_catalog.json') ? '1' : '0' ?>" data-sec-api="<?= $e($vsdApiBase) ?>/sec" data-kit-api="<?= $e($vsdApiBase) ?>/dash-kit" data-docs-api="<?= $e($vsdApiBase) ?>/docs" data-shopmoney-api="<?= $e($vsdApiBase) ?>/shop-money" data-shopmoney-help="/admin2/help/shop-money.html" data-biz-api="<?= $e($vsdApiBase) ?>/biz2" data-biz-help="/admin2/help/business.html" data-avatar-api="<?= $e($vsdApiBase) ?>/avatar" data-growth-api="<?= $e($vsdApiBase) ?>/growth2" data-travel-api="<?= $e($vsdApiBase) ?>/travel" data-helpdesk-api="<?= $e($vsdApiBase) ?>/helpdesk" data-pressadm-api="<?= $e($vsdApiBase) ?>/pressadm" data-publisher-api="<?= $e($vsdApiBase) ?>/publisher" data-moder-api="<?= $e($vsdApiBase) ?>/moder" data-seo-api="<?= $e($vsdApiBase) ?>/seo" data-suggestf-api="<?= $e($vsdApiBase) ?>/suggest-fields" data-connect-api="<?= $e($vsdApiBase) ?>/connect" data-moder-enabled="<?= $vsdModuleOn('moder66.enabled') ? '1' : '0' ?>" data-avatar-enabled="<?= ($vsdModuleOn('moder66.enabled') && $vsdModuleOn('avatar70.enabled')) ? '1' : '0' ?>" data-growth-enabled="<?= $vsdModuleOn('dash59.growth') ? '1' : '0' ?>" data-seo-enabled="<?= $vsdModuleOn('seo63.enabled') ? '1' : '0' ?>" data-connect-enabled="<?= $vsdModuleOn('connect74_enabled') ? '1' : '0' ?>"<?= vsdFlag('iso', false) ? ' data-logout-api="/admin2/api/logout"' : '' ?> data-help="/admin2/help/" data-role="<?= $e($A['role']) ?>" data-setup="<?= vsdSet('setup_mode') === '1' ? '1' : '0' ?>"<?= !empty($A['view_as']) ? ' data-viewas="' . $e($A['view_as']) . '"' : '' ?> data-screen="<?= $e($screen !== '' ? $screen : $active) ?>"
     data-title="<?= $e($title) ?>" data-refresh="<?= (int)vsdFlag('refresh_sec', 20) ?>">
 <div class="vd-app">
  <aside class="vd-side" id="vdSide" aria-label="Меню админки"><noscript><a href="/admin/?view=old">Прежний вид админки</a></noscript></aside>
  <div class="vd-scrim"></div>
  <div class="vd-main">
   <header class="vd-top" id="vdTop"><h1><?= $e($title) ?></h1></header>
   <main class="vd-content<?= $screen === '' ? ' vd-legacy-host' : '' ?>" id="vdContent"<?= $screen === '' ? ' data-server' : '' ?>>
<?php
}
function vsDashLayoutEnd(): void {
    $n = htmlspecialchars((string)($GLOBALS['vsd_nonce'] ?? ''), ENT_QUOTES, 'UTF-8');
    $A = vsdAdmin();
    $menuArr = vsdMenu($A['role']); if (function_exists('vsagMenuFilter')) $menuArr = vsagMenuFilter($A, $menuArr);   // sec1710: администратор с пропуском видит только разделы пропуска
    $menu = json_encode($menuArr, JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT);
    ?>
   </main>
  </div>
 </div>
</div>
<script type="application/json" id="vdMenu"><?= $menu ?></script>
<script src="/admin2/assets/vs-dash.min.js?v=59.fullcore.21da67a61f98" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-acc.js?v=20261202.0ee0a4c17824" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-receipts.js?v=20261202.bda0ff4e4f85" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-rates-expiry.js?v=20261202.938d5cd3f8b5" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-alerts.min.js?v=62.b1f1d07d2e14" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-proposal.js?v=125.20261125.r2" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-shopmoney.js?v=55.1" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-owner.min.js?v=64.1.ap008pdf.4bbc762e3345" nonce="<?= $n ?>" defer></script>
<?php if (vsdFlag('iso', false)): ?><script src="/admin2/assets/vs-dash-session.js?v=20261109.1" nonce="<?= $n ?>" defer></script><?php endif; ?>
<script src="/admin2/assets/vs-dash-promo.min.js?v=59.1" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-docs.min.js?v=59.1" nonce="<?= $n ?>" defer></script>
<script src="/js/vs-city-boot.min.js?v=20261124.2" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-kit.min.js?v=59.20261124.2" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-users.min.js?v=59.1" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-lists.min.js?v=59.20261124.2" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-chat.min.js?v=59.1" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-phone.min.js?v=59.20261202.sms3" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-vip.min.js?v=59.1" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-shop.min.js?v=59.20261126.shop1" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-sec.min.js?v=59.1" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-mascot.min.js?v=59.fullcore.8f4fac76f7be" nonce="<?= $n ?>" defer></script>
<script src="/admin2/assets/vs-dash-support.min.js?v=1.0" nonce="<?= $n ?>" defer></script><!-- 18.10: ВикДруг v2.2 — раздел «ВикДруг: плашка поддержки» -->
<script src="/js/vs-anim.min.js?v=1.1" nonce="<?= $n ?>" defer></script><!-- 67: механизм праздничного слоя (предпросмотр в «Анимации») -->
<script src="/admin2/assets/vs-dash-anim.min.js?v=67.fullcore.769441e4fd34" nonce="<?= $n ?>" defer></script><!-- 67: раздел «Анимация» -->
<script src="/js/vs-phone.min.js?v=1.0" nonce="<?= $n ?>" defer></script><!-- 17.10: общий компонент телефона ядра (+7 сам, маска) -->
<script src="/js/vs-pick.min.js?v=1.0" nonce="<?= $n ?>" defer></script><!-- 18.10: ядро «Помощник выбора» (сам догрузит vs-suggest.min.js, если его нет) -->
<script src="/admin2/assets/vs-dash-dicts.min.js?v=59.1" nonce="<?= $n ?>" defer></script><!-- 18.10: раздел «Справочники» -->
<script src="/js/vs-catpick.min.js?v=1.0" nonce="<?= $n ?>" defer></script><script src="/admin2/assets/vs-dash-catpick.min.js?v=59.1-catpick-r3-20261126" nonce="<?= $n ?>" defer></script><!-- 18.10: «Подсказчик категорий»: ядро (все поля «Категория» админки) + экран «Справочники → Подсказчик категорий» -->
<?php if (!function_exists('vsFilter') && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/VsHooks.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/VsHooks.php';   // 19.10 (пакет 74): точки расширения ядра
      $vsdJs = function_exists('vsFilter') ? vsFilter('admin2.scripts', []) : [];
      // Compatibility with bootstrap's inert vsHook/vsDo: load installed UI modules
      // without enabling business-event subscribers or changing access/feature gates.
      if (!function_exists('vsFilter')) {
          if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/hooks/59_modules.hook.php')) {
              $vsdJs = [
                  '/admin2/assets/vs-dash-business.min.js?v=59.2',
                  '/admin2/assets/vs-dash-content.min.js?v=59.1',
                  '/admin2/assets/vs-dash-growth.min.js?v=59.1',
                  '/admin2/assets/vs-dash-suggest.min.js?v=59.1',
                  '/admin2/assets/vs-dash-botsdir.min.js?v=59.1',
                  '/admin2/assets/vs-dash-citysuggest.min.js?v=59.1',
                  '/admin2/assets/vs-dash-avatar.min.js?v=71.1',
                  '/admin2/assets/vs-dash-media.min.js?v=73.1',
                  '/admin2/assets/vs-dash-travel.min.js?v=72.1',
              ];
          }
          $connectOn = !function_exists('feature') || filter_var(feature('connect74_enabled') ?? true, FILTER_VALIDATE_BOOLEAN);
          if ($connectOn && is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/hooks/74_connect.hook.php')) $vsdJs[] = '/admin2/assets/vs-dash-connect.min.js?v=74.1';
      }
      $vsdJs = array_merge((array)$vsdJs, [
          '/admin2/assets/vs-dash-moder.min.js?v=66.20261124.1',
          '/admin2/assets/vs-dash-seo.min.js?v=63.20261124.1',
          '/admin2/assets/vs-dash-suggestf.js?v=59.20261127.1082',
      ]);
      $vsdAssetVersions = [
          '/admin2/assets/vs-dash-growth.min.js' => '59.20261124.3',
          '/admin2/assets/vs-dash-content.min.js' => '59.20261124.3',
          '/admin2/assets/vs-dash-avatar.min.js' => '71.20261124.3',
          '/admin2/assets/vs-dash-travel.min.js' => '72.20261126.ap062race1',
          '/admin2/assets/vs-dash-moder.min.js' => '66.20261124.1',
          '/admin2/assets/vs-dash-seo.min.js' => '63.20261124.1',
          '/admin2/assets/vs-dash-suggestf.js' => '59.20261127.1082',
      ];
      $vsdPrinted = [];
      foreach (array_merge((array)($GLOBALS['vsd_extra_js'] ?? []), (array)$vsdJs) as $js) {
          if (!is_string($js) || !preg_match('~^(/[A-Za-z0-9/_.\-]+\.js)(\?v=[0-9.]+)?$~', $js, $parts)) continue;
          if (isset($vsdPrinted[$parts[1]]) || !is_file($_SERVER['DOCUMENT_ROOT'] . $parts[1])) continue;
          $vsdPrinted[$parts[1]] = true;
          if (isset($vsdAssetVersions[$parts[1]])) $js = $parts[1] . '?v=' . $vsdAssetVersions[$parts[1]];
          echo '<script src="' . htmlspecialchars($js, ENT_QUOTES, 'UTF-8') . '" nonce="' . $n . '" defer></script>' . "\n";
      } ?>
</body>
</html>
<?php
}
