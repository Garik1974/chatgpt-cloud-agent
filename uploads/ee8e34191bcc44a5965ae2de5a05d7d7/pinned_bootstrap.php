<?php
/**
 * ВРЕМЕННАЯ ЗАГЛУШКА ЯДРА — только для просмотра СТАРОГО магазина пакета 55 на 127.0.0.1:8091.
 * Это НЕ часть пакета. Подставляет минимум функций ТЗ v7 (db, feature, currentUserId, csrfCheck, tariff…),
 * которых в отдельном запуске нет. База — временная viksale_old55. Демо-покупатель — id 501 (всегда «вошёл»).
 */
declare(strict_types=1);
date_default_timezone_set('UTC');
if (session_status() !== PHP_SESSION_ACTIVE && PHP_SAPI !== 'cli') { @session_start(); }

// ключ шифра данных получателя (только для локального показа)
// VS_SHOP_PD_KEY must be supplied through local environment configuration.

if (!function_exists('db')) {
    function db(): PDO {
        static $pdo = null;
        if ($pdo) return $pdo;
        $vsDbDsn = getenv('VS_DB_DSN');
        $vsDbUser = getenv('VS_DB_USER');
        $vsDbPassword = getenv('VS_DB_PASSWORD');
        if ($vsDbDsn === false || $vsDbDsn === '' || $vsDbUser === false || $vsDbUser === '' || $vsDbPassword === false || $vsDbPassword === '') {
            throw new RuntimeException('Database environment configuration is required: VS_DB_DSN, VS_DB_USER, VS_DB_PASSWORD.');
        }
        $pdo = new PDO($vsDbDsn, $vsDbUser, $vsDbPassword,
            [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION, PDO::ATTR_EMULATE_PREPARES => true]);
        $pdo->exec("SET time_zone = '+00:00'");
        return $pdo;
    }
}
const VS_DEMO_UID = 501;
function feature(string $flag) {
    $on = ['shop.enabled'=>1, 'shop.questions'=>1, 'shop.reviews'=>1, 'shop.promo_codes'=>1, 'shop.brands'=>1, 'shop.recs'=>1,
           'shop.delivery_services'=>0, 'shop.pay_online'=>0, 'shop.returns_online'=>0, 'biz.enabled'=>1];
    return $on[$flag] ?? 0;
}
function currentUserId(): ?int { return VS_DEMO_UID; }
function csrfToken(): string { if (empty($_SESSION['csrf'])) $_SESSION['csrf'] = bin2hex(random_bytes(16)); return $_SESSION['csrf']; }
function csrfCheck(string $t): bool { return true; }   // локальный показ
function tariff(string $path, $def = null) {
    $t = ['shop_limits'=>['confirm_hours'=>24, 'return_answer_days'=>5, 'unpaid_minutes'=>15, 'dispute_days'=>10, 'quality_return_days'=>7, 'defect_days'=>730],
          'shop_rank'=>['match'=>30, 'stock'=>25, 'delivery'=>15, 'rating'=>15, 'fresh'=>10, 'seller_sla'=>5]];
    $cur = $t; foreach (explode('.', $path) as $k) { if (!is_array($cur) || !array_key_exists($k, $cur)) return $def; $cur = $cur[$k]; }
    return $cur;
}
function isLaunch(): bool { return false; }
function userDisplayName(int $uid): string { return $uid === VS_DEMO_UID ? 'Игорь В.' : 'Пользователь'; }
function businessProfileLegal(int $cid): array {
    $n = [9001=>['ООО «Домашний уют»','ul','7701234567','1027700000001'], 9002=>['ИП Смирнова А. В.','ip','770212345678','319774600000012'], 9003=>['ООО «ТехноМир»','ul','7803456789','1037800000003']][$cid] ?? ['Магазин','ip','',''];
    return ['legal_form'=>$n[1], 'name'=>$n[0], 'inn'=>$n[2], 'ogrn'=>$n[3], 'verify_status'=>'verified', 'legal_address'=>'г. Москва, ул. Тверская, д. 1'];
}
function vslbCardPublic(int $cid): array { return ['name'=>[9001=>'Домашний уют', 9002=>'Мастерская Анны', 9003=>'ТехноМир'][$cid] ?? 'Магазин']; }
function vslbShopUrl(int $cid): string { return '/market/?seller=' . $cid; }
function siteErrorPage(int $code): void { echo '<div style="padding:40px;font:16px sans-serif">Страница не найдена (' . $code . ') — в старом магазине такой страницы нет или она требует ядро сайта.</div>'; }
function userVerifiedContacts(int $uid): array { return ['phone'=>'+79990000000', 'email'=>'demo@example.test']; }   // выдуманный демо-номер
