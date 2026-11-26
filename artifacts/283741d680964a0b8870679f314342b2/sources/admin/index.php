<?php
declare(strict_types=1);
header("X-Robots-Tag: noindex, nofollow");
$page = (string)($_GET["page"] ?? "");
$map = [
    "moderation"        => "/admin2/?s=complaints",
    "moderation_text"   => "/admin2/?s=lexicon",
    "moderation_images" => "/admin2/?s=avatars",
    "moderation_cron"   => "/admin2/?s=modbots",
    "moderation_plate"  => "/admin2/?s=plates",
    "settings"          => "/admin2/?s=connect",
    "image_settings"    => "/admin2/?s=mediaguard",
    "sms_settings"      => "/admin2/?s=connect",
];
if (isset($map[$page])) { header("Location: " . $map[$page], true, 302); exit; }
header("Location: /admin2/", true, 302);
exit;
