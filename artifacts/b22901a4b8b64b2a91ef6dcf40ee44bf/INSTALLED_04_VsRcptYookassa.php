<?php
declare(strict_types=1);
/**
 * ВикСейл — пакет 70. Поставщик чеков через API ЮKassa v3 (18.10.2026). Подходит для ОБОИХ вариантов:
 *   'yookassa' — «Чеки от ЮKassa» (касса, ФН и ОФД — у ЮKassa; чек только на e-mail);
 *   'yk_cloud' — облачная касса, подключённая в кабинете ЮKassa (Настройки → Онлайн-касса; партнёры: Кит Инвест, АТОЛ, МодульКасса,
 *                Orange Data, Бизнес.Ру, Эвотор, aQsi online, Mertrade, Первый-ОФД — список ЮKassa на 18.10.2026).
 * Для сайта разницы нет: данные чека передаются в ЮKassa (вместе с платежом / отдельным POST /v3/receipts), дальше — касса.
 *
 * КЛЮЧЕЙ ЗДЕСЬ НЕТ: shopId и секретный ключ берутся в момент запроса из хранилища пакета 25/60 (vsIntegrationSecret('yookassa', …, режим)).
 * Режим (тест/бой) — режим ЮKassa в «Платёжные системы»; касса в режиме «тест» шлёт только при тестовом магазине.
 *
 * Документация (сверено 18.10.2026): yookassa.ru/developers/payment-acceptance/receipts/54fz/…
 *   POST /v3/receipts (type payment|refund, payment_id|refund_id, customer, items, settlements, send=true, tax_system_code),
 *   GET /v3/receipts?payment_id=…|refund_id=…, GET /v3/receipts/{id}; статус чека платежа — поле receipt_registration объекта платежа.
 *   Уведомлений (webhook) о чеках у ЮKassa НЕТ — статус опрашивает бот «Кассир». Чек в pending > 3 дней или canceled — в поддержку ЮKassa.
 *   Чек коррекции через API ЮKassa не поддерживается → correction() возвращает manual.
 * Правила: таймаут 10 с, TLS-проверка включена, Idempotence-Key обязателен у POST, ключи/заголовки/тела ответов НЕ логировать.
 */
final class VsRcptYookassa implements VsReceiptProvider
{
    private const API = 'https://api.yookassa.ru/v3';
    public function __construct(private string $code) {}
    public function code(): string { return $this->code; }
    public function title(): string { return $this->code === 'yookassa' ? 'Чеки от ЮKassa' : 'Облачная касса через ЮKassa'; }
    public function receiptWithPayment(): bool { return true; }       // ReceiptBuilder кладёт receipt в POST /v3/payments и /v3/refunds (ТЗ 3.10)

    /** режим ЮKassa (test|live) из пакета 25; ключи — только в момент запроса */
    private function mode(): string { $g = function_exists('vsIntegrationGet') ? vsIntegrationGet('yookassa') : null; return ($g['mode'] ?? '') === 'live' ? 'live' : 'test'; }
    private function auth(): string
    {
        if (!function_exists('vsIntegrationSecret')) throw new VsRcNotReady('NO_PACK25');
        $m = $this->mode(); $id = vsIntegrationSecret('yookassa', 'shop_id', $m); $key = vsIntegrationSecret('yookassa', 'secret_key', $m);
        if (!$id || !$key) throw new VsRcNotReady('NO_KEYS');
        $a = 'Basic ' . base64_encode($id . ':' . $key);
        if (function_exists('sodium_memzero')) sodium_memzero($key);
        return $a;
    }
    /** HTTP к ЮKassa. → [код, массив|null]. Ошибки сети — [0, null]. Тело ответа не логируется. */
    private function http(string $method, string $path, ?array $body = null, string $idem = ''): array
    {
        $h = ['Authorization: ' . $this->auth(), 'Accept: application/json'];
        if ($body !== null) $h[] = 'Content-Type: application/json';
        if ($idem !== '') $h[] = 'Idempotence-Key: ' . substr(preg_replace('/[^A-Za-z0-9:_\-]/', '', $idem), 0, 64);
        $c = curl_init(self::API . $path);
        curl_setopt_array($c, [CURLOPT_CUSTOMREQUEST => $method, CURLOPT_HTTPHEADER => $h, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 10, CURLOPT_CONNECTTIMEOUT => 5,
            CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2, CURLOPT_FOLLOWLOCATION => false, CURLOPT_PROTOCOLS => CURLPROTO_HTTPS]);
        if ($body !== null) curl_setopt($c, CURLOPT_POSTFIELDS, json_encode($body, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR));
        $raw = curl_exec($c); $code = (int)curl_getinfo($c, CURLINFO_RESPONSE_CODE); curl_close($c);
        if ($raw === false) return [0, null];
        $j = json_decode((string)$raw, true);
        return [$code, is_array($j) ? $j : null];
    }
    private static function kop(?string $v): int { return preg_match('/^(\d+)(?:\.(\d{1,2}))?$/', (string)$v, $m) ? (int)$m[1] * 100 + (int)str_pad($m[2] ?? '0', 2, '0') : 0; }
    private static function fiscal(array $r): ?array
    {
        if (empty($r['fiscal_document_number'])) return null;
        return ['fn' => (string)($r['fiscal_storage_number'] ?? ''), 'fd' => (string)$r['fiscal_document_number'], 'fp' => (string)($r['fiscal_attribute'] ?? ''), 'at' => (string)($r['registered_at'] ?? '')];
    }
    private static function errCode(int $http, ?array $j): string
    {
        if ($http === 0) return 'NET';
        if ($http === 401 || $http === 403) return 'AUTH';
        if ($http === 429) return 'RATE';
        if ($http >= 500) return 'YK_5XX';
        return 'YK_' . substr(preg_replace('/[^a-z_]/', '', strtolower((string)($j['code'] ?? 'bad'))), 0, 30);   // invalid_request и т.п. — без текста описания
    }

    public function statusByPayment(string $paymentId): array
    {
        if (!preg_match('/^[a-f0-9\-]{36}$/', $paymentId)) return ['state' => 'none', 'receipts' => [], 'err' => 'BAD_ID'];
        [$c, $j] = $this->http('GET', '/receipts?payment_id=' . rawurlencode($paymentId));
        if ($c !== 200 || !$j) return ['state' => 'none', 'receipts' => [], 'err' => self::errCode($c, $j)];
        $out = []; $state = 'none';
        foreach ((array)($j['items'] ?? []) as $r) {
            if (!is_array($r)) continue;
            $sum = 0; foreach ((array)($r['items'] ?? []) as $it) $sum += self::kop($it['amount']['value'] ?? null) * max(1, (int)round((float)($it['quantity'] ?? 1)));
            $out[] = ['id' => (string)($r['id'] ?? ''), 'type' => (string)($r['type'] ?? ''), 'status' => (string)($r['status'] ?? ''), 'amount_kop' => $sum, 'fiscal' => self::fiscal($r)];
            if (($r['type'] ?? '') === 'payment') $state = (string)($r['status'] ?? 'pending');
        }
        return ['state' => $state, 'receipts' => $out, 'err' => ''];
    }
    public function status(string $receiptId): array
    {
        if (!preg_match('/^[A-Za-z0-9\-]{10,64}$/', $receiptId)) return ['state' => 'none', 'fiscal' => null, 'err' => 'BAD_ID'];
        [$c, $j] = $this->http('GET', '/receipts/' . rawurlencode($receiptId));
        if ($c !== 200 || !$j) return ['state' => 'none', 'fiscal' => null, 'err' => self::errCode($c, $j)];
        return ['state' => (string)($j['status'] ?? 'pending'), 'fiscal' => self::fiscal($j), 'err' => ''];
    }
    public function send(array $payload, string $idemKey): array
    {
        $type = ($payload['type'] ?? '') === 'refund' ? 'refund' : 'payment';
        $b = ['type' => $type, 'send' => true, 'customer' => $payload['customer'] ?? [], 'items' => $payload['items'] ?? [],
              'settlements' => $payload['settlements'] ?? [['type' => 'cashless', 'amount' => $payload['amount'] ?? null]]];
        if (!empty($payload['tax_system_code'])) $b['tax_system_code'] = (int)$payload['tax_system_code'];
        if ($type === 'payment') $b['payment_id'] = (string)($payload['payment_id'] ?? ''); else $b['refund_id'] = (string)($payload['refund_id'] ?? '');
        if (empty($b['customer']['email']) && empty($b['customer']['phone'])) return ['state' => 'canceled', 'id' => '', 'fiscal' => null, 'err' => 'NO_CONTACT'];
        [$c, $j] = $this->http('POST', '/receipts', $b, $idemKey);
        if (($c !== 200 && $c !== 201) || !$j) return ['state' => 'canceled', 'id' => '', 'fiscal' => null, 'err' => self::errCode($c, $j)];
        return ['state' => (string)($j['status'] ?? 'pending'), 'id' => (string)($j['id'] ?? ''), 'fiscal' => self::fiscal($j), 'err' => ''];
    }
    public function correction(array $payload, string $idemKey): array { return ['manual' => true]; }
    public function dayLists(string $fromUtc, string $toUtc): array
    {
        $P = []; $R = []; $ok = true; $err = '';
        foreach (['payments' => '/payments?status=succeeded', 'refunds' => '/refunds?status=succeeded'] as $what => $base) {
            $cursor = ''; $guard = 0;
            do {
                $q = $base . '&limit=100&created_at.gte=' . rawurlencode(gmdate('Y-m-d\TH:i:s.000\Z', strtotime($fromUtc . ' UTC'))) . '&created_at.lt=' . rawurlencode(gmdate('Y-m-d\TH:i:s.000\Z', strtotime($toUtc . ' UTC'))) . ($cursor !== '' ? '&cursor=' . rawurlencode($cursor) : '');
                [$c, $j] = $this->http('GET', $q);
                if ($c !== 200 || !$j) { $ok = false; $err = self::errCode($c, $j); break; }
                foreach ((array)($j['items'] ?? []) as $x) {
                    if ($what === 'payments') $P[] = [(string)$x['id'], self::kop($x['amount']['value'] ?? null), !empty($x['test'])];
                    else $R[] = [(string)$x['id'], (string)($x['payment_id'] ?? ''), self::kop($x['amount']['value'] ?? null)];
                }
                $cursor = (string)($j['next_cursor'] ?? '');
            } while ($cursor !== '' && ++$guard < 200);
        }
        return ['payments' => $P, 'refunds' => $R, 'ok' => $ok, 'err' => $err];
    }
    public function ping(): array
    {
        $st = [];
        try { $this->auth(); $st[] = ['t' => 'Ключи ЮKassa (раздел «Платёжные системы»)', 'ok' => true, 'warn' => false, 'x' => $this->mode() === 'live' ? 'боевой магазин' : 'тестовый магазин']; }
        catch (VsRcNotReady $e) { return [['t' => 'Ключи ЮKassa (раздел «Платёжные системы»)', 'ok' => false, 'warn' => false, 'x' => 'не заданы — вставляет Владелец в «Платёжные системы»']]; }
        [$c, $j] = $this->http('GET', '/me');
        $st[] = ['t' => 'Связь с ЮKassa', 'ok' => $c === 200, 'warn' => false, 'x' => $c === 200 ? 'магазин отвечает' : 'ошибка ' . self::errCode($c, $j)];
        $fz = $c === 200 && is_array($j) ? ($j['fiscalization'] ?? null) : null;                // сведения о кассе в /me (если ЮKassa их отдаёт)
        $on = is_array($fz) ? !empty($fz['enabled']) : (is_array($j) ? !empty($j['fiscalization_enabled']) : false);
        $st[] = ['t' => 'Касса подключена в кабинете ЮKassa', 'ok' => $on, 'warn' => !$on && $c === 200, 'x' => $on ? (is_array($fz) && !empty($fz['provider']) ? 'касса: ' . preg_replace('/[^\w\- ]/u', '', (string)$fz['provider']) : 'включена') : 'не видно — проверьте «Настройки → Онлайн-касса / Чеки от ЮKassa»'];
        return $st;
    }
}
