<?php
declare(strict_types=1);
/**
 * ВикСейл — пакет 70 v2 (19.10.2026). Облачная касса АТОЛ Онлайн НАПРЯМУЮ — протокол v5 (ФФД 1.2), документ «Описание протокола v5» 3.16 от 21.08.2026,
 * официальный сайт https://atol.online/ (кабинет https://online.atol.ru/lk/). Используется для магазина 55 (деньги идут через банк номинального счёта,
 * не через ЮKassa): агентские чеки (agent_info + supplier_info в позиции), возвраты, частичные возвраты. Чек коррекции — sell_correction (вызов есть, но
 * коррекцию пробивает человек после решения Бухгалтера — см. VsReceipts::vsrcCorrection).
 *
 * КЛЮЧЕЙ В ФАЙЛЕ НЕТ: логин, пароль, group_code, ИНН, адрес расчётов — из vs_rc_meta (зашифровано, вставляет только Владелец), отдельно тест и бой.
 *   Прод: https://online.atol.ru/possystem/v5/   Тест: https://testonline.atol.ru/possystem/v5/ — АДАПТЕР: адрес тестового стенда подтвердить у АТОЛ (в PDF v5 не указан).
 *   Токен: POST getToken {login, pass} → token (24 ч, кэш в памяти процесса + vs_rc_meta зашифрованно не храним — просто берём новый при коде 10/11/12).
 *   Чек: POST {group_code}/{sell|sell_refund|sell_correction}; статус: GET {group_code}/report/{uuid} (wait|done|fail; хранится 30 суток).
 *   Идемпотентность: external_id + group_code уникальны; повтор → ошибка 33 «чек уже существует» = безопасно, берём uuid через report по external_id нельзя —
 *   поэтому uuid сохраняется при первом ответе; при коде 33 без uuid — статус «pending», бот повторит, Бухгалтер увидит в журнале.
 *   Колбэк: service.callback_url = /api/v7/receipts/callback/<секрет>; подписи у АТОЛ нет (не найдено) → колбэку не доверяем, перечитываем report.
 * Правила: таймаут 10 с, TLS-проверка, наружу — только коды ошибок (ATOL_<код>), без текстов ответа, без почты/телефона покупателя в логах.
 */
final class VsRcptAtol implements VsReceiptProvider
{
    private const PROD = 'https://online.atol.ru/possystem/v5/';
    private const TEST = 'https://testonline.atol.ru/possystem/v5/';     // подтверждено 19.10: «Параметры тестовой среды», atol.online/library/?tab=devs
    private ?string $token = null;
    public function __construct(private string $mode) {}
    public function code(): string { return 'atol'; }
    public function title(): string { return 'АТОЛ Онлайн (API v5)'; }
    public function receiptWithPayment(): bool { return false; }
    /** Поля для экрана «Касса магазина»: что вставляет Владелец (отдельно тест и бой). rx — проверка на сервере. */
    public function fields(): array
    {
        return [['k' => 'login', 'l' => 'Логин API', 'req' => true, 'rx' => '/^[\x21-\x7E]{2,100}$/'],
                ['k' => 'password', 'l' => 'Пароль API', 'req' => true, 'secret' => true, 'rx' => '/^[\x21-\x7E]{2,100}$/'],
                ['k' => 'group_code', 'l' => 'Код группы касс (group_code)', 'req' => true, 'rx' => '/^[A-Za-z0-9_\-]{2,64}$/', 'bad' => 'латиница, цифры, «_» и «-»'],
                ['k' => 'payment_address', 'l' => 'Адрес расчётов', 'help' => 'Как в карточке кассы у АТОЛ, обычно https://viksale.ru', 'rx' => '/^https:\/\/[a-z0-9.\-]{3,100}\/?$/i', 'bad' => 'адрес сайта, начинается с https://'],
                ['k' => 'company_email', 'l' => 'Почта продавца в чеке', 'help' => 'Почта ИП для чеков (как в договоре с АТОЛ)', 'rx' => '/^[^@\s]{1,64}@[^@\s]{1,100}$/', 'bad' => 'адрес почты']];
    }
    private function base(): string { return $this->mode === 'live' ? self::PROD : self::TEST; }
    private function key(string $k): string { $v = vsrcShopSecret($k, $this->mode); if ($v === null || $v === '') { if (in_array($k, ['login', 'password', 'group_code'], true)) throw new VsRcNotReady('NO_KEYS'); return ''; } return $v; }
    private function http(string $method, string $path, ?array $body, bool $auth = true): array
    {
        $h = ['Accept: application/json', 'Content-Type: application/json; charset=utf-8'];
        if ($auth) $h[] = 'Token: ' . $this->tok();
        $c = curl_init($this->base() . ltrim($path, '/'));
        curl_setopt_array($c, [CURLOPT_CUSTOMREQUEST => $method, CURLOPT_HTTPHEADER => $h, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 10, CURLOPT_CONNECTTIMEOUT => 5,
            CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2, CURLOPT_FOLLOWLOCATION => false, CURLOPT_PROTOCOLS => CURLPROTO_HTTPS]);
        if ($body !== null) curl_setopt($c, CURLOPT_POSTFIELDS, json_encode($body, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR));
        $raw = curl_exec($c); $code = (int)curl_getinfo($c, CURLINFO_RESPONSE_CODE); curl_close($c);
        if ($raw === false) return [0, null];
        $j = json_decode((string)$raw, true);
        return [$code, is_array($j) ? $j : null];
    }
    private function tok(bool $fresh = false): string
    {
        if ($this->token !== null && !$fresh) return $this->token;
        $pass = $this->key('password');
        [$c, $j] = $this->http('POST', 'getToken', ['login' => $this->key('login'), 'pass' => $pass], false);
        if (function_exists('sodium_memzero')) sodium_memzero($pass);
        if ($c !== 200 || empty($j['token'])) throw new VsRcNotReady('ATOL_AUTH' . (isset($j['error']['code']) ? '_' . (int)$j['error']['code'] : ''));
        return $this->token = (string)$j['token'];
    }
    /** Запрос с повтором при протухшем токене (коды 10, 11, 12). */
    private function call(string $method, string $path, ?array $body): array
    {
        [$c, $j] = $this->http($method, $path, $body);
        $e = (int)($j['error']['code'] ?? 0);
        if (in_array($e, [10, 11, 12], true)) { $this->tok(true); [$c, $j] = $this->http($method, $path, $body); }
        return [$c, $j];
    }
    private static function rub(int $kop): float { return round($kop / 100, 2); }
    private static function err(int $http, ?array $j): string { if ($http === 0) return 'NET'; $e = (int)($j['error']['code'] ?? 0); return $e ? 'ATOL_' . $e : ($http >= 500 ? 'ATOL_5XX' : 'ATOL_HTTP' . $http); }
    private static function fiscal(?array $p): ?array
    {
        if (!$p || empty($p['fiscal_document_number'])) return null;
        return ['fn' => (string)($p['fn_number'] ?? ''), 'fd' => (string)$p['fiscal_document_number'], 'fp' => (string)($p['fiscal_document_attribute'] ?? ''), 'at' => (string)($p['receipt_datetime'] ?? '')];
    }
    private static function state(?array $j): string { $s = (string)($j['status'] ?? ''); return $s === 'done' ? 'succeeded' : ($s === 'fail' ? 'canceled' : 'pending'); }

    /** $payload: type sell|sell_refund, items[{name, qty, price_kop, sum_kop}], supplier{name, inn, phone}, subject commodity|service, customer{email|phone}. */
    public function send(array $payload, string $idemKey): array
    {
        $op = ($payload['type'] ?? 'sell') === 'sell_refund' ? 'sell_refund' : 'sell';
        $sup = (array)($payload['supplier'] ?? []); $agent = !empty($sup['inn']);
        $email = (string)($payload['customer']['email'] ?? ''); $phone = (string)($payload['customer']['phone'] ?? '');
        if ($email === 'masked') $email = '';                                                          // повтор из журнала: контакт заново берёт 55 (АДАПТЕР vssmBuyerContact)
        if ($email === '' && $phone === '') return ['state' => 'canceled', 'id' => '', 'fiscal' => null, 'err' => 'NO_CONTACT'];
        $items = []; $total = 0;
        foreach ((array)($payload['items'] ?? []) as $it) {
            $sum = (int)($it['sum_kop'] ?? 0); $total += $sum;
            $x = ['name' => mb_substr((string)$it['name'], 0, 128), 'price' => self::rub((int)$it['price_kop']), 'quantity' => (float)($it['qty'] ?? 1), 'measure' => 0, 'sum' => self::rub($sum),
                  'payment_method' => 'full_payment', 'payment_object' => ($payload['subject'] ?? 'commodity') === 'service' ? 4 : 1, 'vat' => ['type' => 'none']];   // 1 — товар, 4 — услуга (ФФД 1.2, числом); НДС: продавец сам (АДАПТЕР при НДС у продавца)
            if ($agent) { $x['agent_info'] = ['type' => 'another']; $x['supplier_info'] = ['name' => mb_substr((string)$sup['name'], 0, 239), 'inn' => (string)$sup['inn'], 'phones' => $sup['phone'] ? [(string)$sup['phone']] : []]; }   // АДАПТЕР: тип агента — по договору-оферте (юрист)
            $items[] = $x;
        }
        if (!$items || $total <= 0) return ['state' => 'canceled', 'id' => '', 'fiscal' => null, 'err' => 'NO_ITEMS'];
        $cb = vsrcCbUrl();                                                                              // АУДИТ-3: секрет хранится зашифрованным
        $body = ['timestamp' => gmdate('d.m.Y H:i:s', time() + 3 * 3600), 'external_id' => substr(preg_replace('/[^A-Za-z0-9:_\-]/', '', $idemKey), 0, 128),
            'receipt' => ['client' => array_filter(['email' => $email, 'phone' => $phone]), 'company' => ['email' => $this->key('company_email') ?: 'info@viksale.ru', 'sno' => 'usn_income', 'inn' => (function_exists('vsOwnerReq') ? vsOwnerReq()['inn'] : ''),   /* 19.10: ИНН — конфиг */
                'payment_address' => $this->key('payment_address') ?: 'https://viksale.ru'], 'items' => $items, 'payments' => [['type' => 1, 'sum' => self::rub($total)]], 'total' => self::rub($total)]];   // ИНН ИП — АДАПТЕР: из реквизитов 60
        if ($cb !== '') $body['service'] = ['callback_url' => $cb];
        [$c, $j] = $this->call('POST', $this->key('group_code') . '/' . $op, $body);
        if (function_exists('sodium_memzero')) { sodium_memzero($email); sodium_memzero($phone); }
        $e = (int)($j['error']['code'] ?? 0);
        if ($e === 33) return ['state' => 'pending', 'id' => '', 'fiscal' => null, 'err' => 'ATOL_33'];  // чек с этим external_id уже есть — второго не будет
        if (($c !== 200 && $c !== 201) || !$j || empty($j['uuid'])) return ['state' => 'canceled', 'id' => '', 'fiscal' => null, 'err' => self::err($c, $j)];
        return ['state' => self::state($j), 'id' => (string)$j['uuid'], 'fiscal' => self::fiscal($j['payload'] ?? null), 'err' => ''];
    }
    public function status(string $uuid): array
    {
        if (!preg_match('/^[A-Za-z0-9\-]{8,64}$/', $uuid)) return ['state' => 'none', 'fiscal' => null, 'err' => 'BAD_ID'];
        [$c, $j] = $this->call('GET', $this->key('group_code') . '/report/' . rawurlencode($uuid), null);
        if ($c !== 200 || !$j) return ['state' => 'none', 'fiscal' => null, 'err' => self::err($c, $j)];
        return ['state' => self::state($j), 'fiscal' => self::fiscal($j['payload'] ?? null), 'err' => ($j['status'] ?? '') === 'fail' ? self::err(400, $j) : ''];
    }
    public function statusByPayment(string $paymentId): array { return ['state' => 'none', 'receipts' => [], 'err' => 'NOT_YK']; }
    public function correction(array $payload, string $idemKey): array { return ['manual' => true]; }   // коррекцию решает Бухгалтер; вызов sell_correction — после её решения (протокол 70)
    public function dayLists(string $fromUtc, string $toUtc): array { return ['payments' => [], 'refunds' => [], 'ok' => false, 'err' => 'NOT_YK']; }   // сверка магазина — по банку номинального счёта (55)
    public function ping(): array
    {
        $st = [];
        try { $this->tok(true); $st[] = ['t' => 'Ключи кассы и вход в АТОЛ (' . ($this->mode === 'live' ? 'бой' : 'тест') . ')', 'ok' => true, 'warn' => false, 'x' => 'токен получен'];
              $st[] = ['t' => 'Группа касс', 'ok' => true, 'warn' => false, 'x' => 'group_code задан']; }
        catch (VsRcNotReady $e) { $st[] = ['t' => 'Ключи кассы и вход в АТОЛ', 'ok' => false, 'warn' => false, 'x' => $e->codeShort === 'NO_KEYS' ? 'не вставлены — вставляет Владелец' : 'отказ: ' . $e->codeShort]; }
        $cbOn = vsrcMeta('cb_secret_hash') !== '';
        $st[] = ['t' => 'Адрес колбэка о статусе чека', 'ok' => $cbOn, 'warn' => !$cbOn, 'x' => $cbOn ? 'задан' : 'нажмите «Новый адрес колбэка» (без него бот сам опрашивает статус)'];
        $st[] = ['t' => 'Агентские чеки включены (receipts70.agent)', 'ok' => vslOn('receipts70.agent'), 'warn' => !vslOn('receipts70.agent'), 'x' => 'включается, когда магазин начнёт принимать оплату'];
        return $st;
    }
}
