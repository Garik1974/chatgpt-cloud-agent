<?php
declare(strict_types=1);
header('Cache-Control: no-store');
header('X-Robots-Tag: noindex, nofollow');
$target = '/admin2/?s=prices';
$tab = $_GET['tab'] ?? '';
if (is_string($tab) && in_array($tab, ['prices', 'feed', 'scheduled', 'settings'], true)) $target .= '&tab=' . rawurlencode($tab);
header('Location: ' . $target, true, 302);
exit;
