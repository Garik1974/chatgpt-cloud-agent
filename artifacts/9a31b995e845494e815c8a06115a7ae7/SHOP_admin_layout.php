<?php
// ВикСейл / VikSale — каркас админки без шапки витрины. 31.10.2026. Откат: _backup_admin_2026-10-31 + прежний layout.php.
/** @var array $cfg @var string $content @var string $title @var array $meta @var array $ld */
use Shop\View;
use Shop\Adapters;
$meta = $meta ?? [];
$ld = $ld ?? [];
$csrf = Adapters::csrfToken();
$workplace = (($adminWorkplace ?? 'shop') === 'desk') ? 'desk' : 'shop';
?><!DOCTYPE html>
<html lang="ru" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?= View::e($title ?? 'Админка — ВикСейл / VikSale') ?></title>
<?php if (!empty($meta['robots'])): ?><meta name="robots" content="<?= View::e($meta['robots']) ?>"><?php endif; ?>
<meta name="csrf" content="<?= View::e($csrf) ?>">
<link rel="icon" href="/shop/assets/favicon.ico" sizes="any">
<link rel="stylesheet" href="/shop/assets/base.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/base.css') ?>">
<?php if (is_file(__DIR__ . '/../assets/cabinet.css')): ?><link rel="stylesheet" href="/shop/assets/cabinet.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/cabinet.css') ?>"><?php endif; ?>
<link rel="stylesheet" href="/shop/assets/admin_shell.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/admin_shell.css') ?>">
<?php foreach ($css ?? [] as $one): ?><link rel="stylesheet" href="/shop/assets/<?= View::e(basename($one)) ?>?v=<?= (int)@filemtime(__DIR__ . '/../assets/' . basename($one)) ?>"><?php endforeach; ?>
<script src="/shop/assets/theme.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/theme.js') ?>"></script>
<?php foreach ($ld as $one): ?>
<script type="application/ld+json"><?= json_encode($one, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_HEX_TAG | JSON_HEX_AMP) ?></script>
<?php endforeach; ?>
<link rel="stylesheet" href="/shop/assets/password-visibility.css?v=6bfa4988d9bd">
</head>
<body class="admin-shell admin-<?= View::e($workplace) ?>">
<?= View::part('admin_switch', ['workplace' => $workplace, 'cfg' => $cfg, 'csrf' => $csrf]) ?>
<main id="main" class="ashell-main">
<?= $content ?>
</main>
<div class="toast" id="toast" role="status" aria-live="polite"></div>
<script src="/shop/assets/shop.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/shop.js') ?>" defer></script><?php // 31.10: подсказки «?» — qtip из shop.js (ОТЧЁТЫ/20); без него кружки немые, ::after в base.css выключен ?>
<script src="/shop/assets/admin_switch.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/admin_switch.js') ?>" defer></script>
<?php foreach ($js ?? [] as $one): ?><script src="/shop/assets/<?= View::e(basename($one)) ?>?v=<?= (int)@filemtime(__DIR__ . '/../assets/' . basename($one)) ?>" defer></script><?php endforeach; ?>
<script src="/shop/assets/password-visibility.js?v=d5d61cccb271" defer></script>
</body>
</html>
