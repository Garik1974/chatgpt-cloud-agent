<?php
declare(strict_types=1);
/**
 * ВикСейл — пакет 70 «Чеки и касса (54-ФЗ)». Интерфейс поставщика чеков (18.10.2026).
 * Один интерфейс для любой кассы: «Чеки от ЮKassa», облачная касса через ЮKassa (АТОЛ Онлайн, Бизнес.Ру, Orange Data, МодульКасса, Кит Инвест…),
 * в будущем — своя облачная касса напрямую. Бот «Кассир» и API раздела работают ТОЛЬКО через этот интерфейс — смена поставщика без правки бота.
 *
 * Деньги — только копейки (int). Наружу (в админку, логи) — только короткие коды ошибок, без тел ответов, ключей и ПДн.
 * Чек строит ReceiptBuilder ТЗ v7 (§3.10.1, v7.6 §2.6) — здесь он НЕ дублируется: provider получает готовый payload из vs_receipts.payload.
 */
interface VsReceiptProvider
{
    public function code(): string;                                   // yookassa | yk_cloud | direct
    public function title(): string;
    /** true — данные чека уходят ВМЕСТЕ с платежом (ЮKassa сценарий «платёж и чек одновременно»); бот тогда только проверяет статус. */
    public function receiptWithPayment(): bool;
    /** Статус чека(ов) по платежу ЮKassa. → ['state' => 'pending'|'succeeded'|'canceled'|'none', 'receipts' => [[id, type(payment|refund), status, amount_kop, fiscal{fn,fd,fp,at}|null]], 'err' => код] */
    public function statusByPayment(string $paymentId): array;
    /** Статус одного чека → ['state' => …, 'fiscal' => {fn,fd,fp,at}|null, 'err' => код] */
    public function status(string $receiptId): array;
    /** Отдельный чек (сценарий «сначала платёж, потом чек»; чек возврата без возврата через сайт; повтор). $payload — формат ЮKassa receipt + type/payment_id|refund_id.
     *  $idemKey — тот же при повторах (второго чека не будет). → ['state' => 'pending'|'succeeded'|'canceled', 'id' => receiptId, 'fiscal' => …|null, 'err' => код] */
    public function send(array $payload, string $idemKey): array;
    /** Чек коррекции. Если поставщик через API не умеет — ['manual' => true] (Бухгалтер пробивает в кабинете кассы и вписывает ФД). */
    public function correction(array $payload, string $idemKey): array;
    /** Списки за сутки для сверки (МСК-день → UTC-границы). → ['payments' => [[id, amount_kop, test(bool)]], 'refunds' => [[id, payment_id, amount_kop]], 'ok' => bool, 'err' => код] */
    public function dayLists(string $fromUtc, string $toUtc): array;
    /** Проверка подключения → [['t' => шаг, 'ok' => bool, 'warn' => bool, 'x' => пояснение без секретов], …] */
    public function ping(): array;
}

/** Исключение «не настроено» — код наружу, без подробностей. */
final class VsRcNotReady extends RuntimeException
{
    public function __construct(public readonly string $codeShort) { parent::__construct($codeShort); }
}

/** Фабрика: какой поставщик выбран в «Финансы → Чеки и касса». */
function vsrcProvider(?string $code = null): VsReceiptProvider
{
    $code = $code ?? vsrcMeta('provider', 'yookassa');
    switch ($code) {
        case 'yookassa':
        case 'yk_cloud':
            require_once __DIR__ . '/VsRcptYookassa.php';
            return new VsRcptYookassa($code);
        case 'direct':
            throw new VsRcNotReady('DIRECT_NOT_READY');           // своя облачная касса напрямую — позже (выключатель receipts70.direct)
    }
    throw new VsRcNotReady('NO_PROVIDER');
}

/** v2 (19.10): касса магазина — облачная касса НАПРЯМУЮ (агентские чеки). №1 — АТОЛ Онлайн (v5), запасной №2 — Orange Data (адаптер не написан). */
function vsrcShopProvider(): VsReceiptProvider
{
    $code = vsrcMeta('shop_provider', 'atol'); $mode = vsrcMeta('shop_mode', 'off') === 'live' ? 'live' : 'test';
    if ($code === 'atol') { require_once __DIR__ . '/VsRcptAtol.php'; return new VsRcptAtol($mode); }
    throw new VsRcNotReady($code === 'orange' ? 'ORANGE_NOT_READY' : 'NO_SHOP_PROVIDER');
}
