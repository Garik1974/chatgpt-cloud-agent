<?php
declare(strict_types=1);
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: private, no-store');
header('X-Content-Type-Options: nosniff');
if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'GET') {
    http_response_code(405); header('Allow: GET');
    echo json_encode(['error'=>['code'=>'METHOD']]); exit;
}
$kind = $_GET['kind'] ?? '';
$city = $_GET['city'] ?? '';
if ($kind !== 'travel' || !is_string($city)
    || strlen($city) > 240 || preg_match('/[\x00-\x1f\x7f]/', $city)) {
    http_response_code(400); echo json_encode(['error'=>['code'=>'BAD_INPUT']]); exit;
}
require_once __DIR__ . '/../../lib/VsHomeStripRead.php';
require_once __DIR__ . '/../../bootstrap.php';
echo json_encode(vsHomeStripRead($kind, mb_substr(trim($city),0,60)), JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
