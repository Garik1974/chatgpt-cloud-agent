<?php
/**
 * ВикСейл — пакет 70, бот «Кассир» (receipts_cashier, реестр 56; важный — Главный бот его НЕ отключает). 18.10.2026
 * Каждые 5 минут: чек на каждую оплату (проверка ФД в ЮKassa, повторы ≈ сутки, затем «нужен человек»), чеки возврата,
 * сторож «оплаты идут — касса выключена»; в 07:20 МСК — сверка «оплаты ЮKassa ↔ чеки» за вчера; в 09:00 — сроки ФН/ОФД и порог НДС.
 * Тревоги — через Бота-диспетчера 62 (события rc.*): Владельцу и Бухгалтеру, письмо + колокольчик. Деньги не двигает.
 * Запуск: crontab  0-59/5 * * * *  php /путь/к/сайту/cron/receipts-cashier.php   (или диспетчер 56 — строка реестра в patch/EDITS_70)
 */
declare(strict_types=1);
if (PHP_SAPI !== 'cli') { http_response_code(404); exit; }
$_SERVER['DOCUMENT_ROOT'] = $_SERVER['DOCUMENT_ROOT'] ?? dirname(__DIR__);
if ($_SERVER['DOCUMENT_ROOT'] === '') $_SERVER['DOCUMENT_ROOT'] = dirname(__DIR__);
require_once $_SERVER['DOCUMENT_ROOT'] . '/api/v7/_lk_common.php';                                    // АДАПТЕР: ядро (db(), vslErr, feature)
if (!vslOn('receipts70.enabled') || !vslOn('receipts70.cron')) {
    echo "receipts_cashier: автоматический запуск выключен\n";
    exit(0);
}
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDash.php';
foreach (['/lib/Integrations.php', '/lib/alerts/VsAlerts.php', '/lib/admin/VsAdminNotify.php', '/lib/bots/VsBots.php'] as $f)
    if (is_file($_SERVER['DOCUMENT_ROOT'] . $f)) require_once $_SERVER['DOCUMENT_ROOT'] . $f;          // 25 (ключи ЮKassa), 62 (тревоги), 53, 56
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/receipts/VsReceipts.php';
if (is_file($_SERVER['DOCUMENT_ROOT'] . '/lib/bots/VsBotReport.php')) require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/bots/VsBotReport.php';   // 19-10: отчёт главному боту (62\ПРАВИЛА ОТЧЁТОВ БОТОВ)
$vsbCode = 'receipts_cashier';                                                                               // код в реестре ботов 56 (важный — Главный бот не отключает)
if (function_exists('vsBotStart') && !vsBotStart($vsbCode)) exit(0);                                        // отключён человеком — ждёт «Включить»
try {
    if (!vslOn('receipts70.enabled')) { echo "receipts_cashier: раздел выключен\n";
        if (function_exists('vsBotReport')) vsBotReport($vsbCode, 'ok', 0, 0, null, 'выключено: раздел 70');   // 19-10: отчёт
        exit(0); }
    $r = vsrcBotRun();
    echo 'receipts_cashier: ' . (!empty($r['busy']) ? 'уже работает' : (!empty($r['off']) ? 'выключен' : 'проверено ' . $r['checked'] . ', зарегистрировано ' . $r['fiscal'] . ', ошибок ' . $r['failed'] . ($r['recon'] ? ', сверка: ' . ($r['recon']['ok'] ? 'совпало' : 'расхождений ' . $r['recon']['diff_cnt']) : ''))) . "\n";
    if (function_exists('vsBotReport')) vsBotReport($vsbCode, 'ok', (int)($r['checked'] ?? 0), (int)($r['failed'] ?? 0), null,
        'проверено: ' . (int)($r['checked'] ?? 0) . ', зарегистрировано: ' . (int)($r['fiscal'] ?? 0) . ', ошибок: ' . (int)($r['failed'] ?? 0));   // 19-10: отчёт (был vsBotReportOk)
    exit(0);
} catch (Throwable $e) {
    error_log('receipts_cashier: ' . get_class($e));                                                  // без текста (может содержать данные запроса)
    if (function_exists('vsBotReport')) vsBotReport($vsbCode, 'fail', 0, 1, null, get_class($e));   // 19-10: отчёт о сбое
    exit(1);
}
