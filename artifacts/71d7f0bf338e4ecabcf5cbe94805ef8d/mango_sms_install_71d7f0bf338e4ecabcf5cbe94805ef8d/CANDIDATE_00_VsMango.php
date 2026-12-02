<?php
/**
 * ВикСейл — пакет 58: КЛИЕНТ API Виртуальной АТС Манго Офис (16.10.2026). PHP 8.0+, ext-curl, ext-sodium.
 * Только официальные методы (docs.mango-office.ru → «API Виртуальной АТС», версия 16.02.2026):
 *   commands/sms (3.2.4), commands/callback (3.2.1), commands/route (3.2.7), commands/call/hangup (3.2.3),
 *   account/balance (3.7.6), incominglines (3.7.7), config/users/request (3.7.1 — только чтение: сверка «куда переадресовывать» в «Подключение Манго», 17.10). Формат: POST x-www-form-urlencoded vpbx_api_key, sign, json;
 *   sign = sha256(vpbx_api_key + json + vpbx_api_salt) — json ровно та строка, что отправлена.
 *
 *   VsMango::call('account/balance', [])          → ['ok'=>bool, 'http'=>int, 'result'=>?int, 'data'=>array, 'ms'=>int]
 *   VsMango::sign($key, $json, $salt)              → подпись (её же проверяет приём событий)
 *
 * Тайм-ауты: соединение 3 с, весь запрос 6 с (приём событий ждёт нас — долго держать нельзя).
 * Повторы: ТОЛЬКО для чтения (balance, incominglines, config/users/request) — до 2 повторов с паузой 0,4 / 1,2 с при сбое сети или 5xx.
 *   Команды (sms, callback, route) повторяются только если соединение НЕ установлено (запрос точно не ушёл) — иначе двойная SMS/звонок.
 * «Предохранитель»: 5 сбоев подряд → пауза 5 минут (запросы не отправляются) + колокольчик Владельцу.
 * Журнал vs_tel_api_log — путь, HTTP, result, мс. Тела запросов, номера, ключи, тексты SMS — НЕ пишутся (152-ФЗ).
 */
declare(strict_types=1);

defined('VSMANGO_BASE') || define('VSMANGO_BASE', 'https://app.mango-office.ru/vpbx/');     // только этот адрес (не из БД — защита от подмены адреса)
defined('VSMANGO_READ') || define('VSMANGO_READ', ['account/balance', 'incominglines', 'config/users/request']);    // безопасно повторять
defined('VSMANGO_PATHS') || define('VSMANGO_PATHS', ['commands/sms', 'commands/callback', 'commands/route', 'commands/call/hangup', 'account/balance', 'incominglines', 'config/users/request']);

if (!class_exists('VsMango')) {
final class VsMango
{
    public static function sign(string $key, string $json, string $salt): string
    {
        return hash('sha256', $key . $json . $salt);
    }

    /** Вызов метода API. Ключи берутся из админки (vsTelSecret). Никогда не бросает наружу текст ответа Манго. */
    public static function call(string $path, array $payload): array
    {
        if (!in_array($path, VSMANGO_PATHS, true)) return self::out(false, 0, null, [], 0, 'BAD_PATH');
        // Enforce recipient policy for every SMS caller before keys or transport.
        if ($path === 'commands/sms') {
            try {
                if (!function_exists('vsTelMode')) return self::out(false, 0, null, [], 0, 'SMS_MODE_UNAVAILABLE');
                $mode = vsTelMode();
                if ($mode !== 'work') {
                    $recipient = $payload['to_number'] ?? null;
                    if ($mode !== 'test' || !is_string($recipient)
                        || !function_exists('vsTelModeAllows') || !vsTelModeAllows($recipient)) {
                        return self::out(false, 0, null, [], 0, 'SMS_MODE_DENIED');
                    }
                }
            } catch (\Throwable $e) {
                return self::out(false, 0, null, [], 0, 'SMS_MODE_UNAVAILABLE');
            }
        }
        if (!function_exists('curl_init')) return self::out(false, 0, null, [], 0, 'NO_CURL');
        $key = vsTelSecret('mango.api_key'); $salt = vsTelSecret('mango.api_salt');
        if ($key === null || $salt === null) return self::out(false, 0, null, [], 0, 'NO_KEYS');
        if (self::paused()) return self::out(false, 0, null, [], 0, 'PAUSED');

        $json = $payload === [] ? '{}' : (string)json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        $body = http_build_query(['vpbx_api_key' => $key, 'sign' => self::sign($key, $json, $salt), 'json' => $json], '', '&');
        sodium_memzero($salt);
        $read = in_array($path, VSMANGO_READ, true);
        $delays = [0, 400000, 1200000];
        $res = self::out(false, 0, null, [], 0, 'NET');
        for ($i = 0; $i < 3; $i++) {
            if ($delays[$i] > 0) usleep($delays[$i]);
            $t0 = microtime(true);
            $ch = curl_init(VSMANGO_BASE . $path);
            curl_setopt_array($ch, [
                CURLOPT_POST => true, CURLOPT_POSTFIELDS => $body, CURLOPT_RETURNTRANSFER => true,
                CURLOPT_CONNECTTIMEOUT => 3, CURLOPT_TIMEOUT => 6, CURLOPT_FOLLOWLOCATION => false,
                CURLOPT_PROTOCOLS => CURLPROTO_HTTPS, CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2,
                CURLOPT_HTTPHEADER => ['Content-Type: application/x-www-form-urlencoded', 'Accept: application/json'],
            ]);
            $raw = curl_exec($ch);
            $errno = curl_errno($ch);
            $http = (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
            curl_close($ch);
            $ms = (int)round((microtime(true) - $t0) * 1000);
            $data = is_string($raw) ? json_decode($raw, true, 8) : null;
            $data = is_array($data) ? $data : [];
            $result = isset($data['result']) && is_numeric($data['result']) ? (int)$data['result'] : null;
            $ok = $errno === 0 && $http >= 200 && $http < 300 && ($result === null || $result === 1000);
            self::log($path, $errno ? 0 : $http, $result, $ms, $i + 1);
            $res = self::out($ok, $errno ? 0 : $http, $result, $data, $ms, $ok ? '' : ($errno ? 'NET' : 'API'));
            if ($ok) break;
            $notSent = in_array($errno, [6, 7], true);                          // CURLE_COULDNT_RESOLVE_HOST, CURLE_COULDNT_CONNECT — запрос не ушёл
            $retry = $read ? ($errno !== 0 || $http >= 500) : $notSent;
            if (!$retry) break;
        }
        sodium_memzero($key);
        self::breaker($res['ok']);
        return $res;
    }

    private static function out(bool $ok, int $http, ?int $result, array $data, int $ms, string $err): array
    {
        return ['ok' => $ok, 'http' => $http, 'result' => $result, 'data' => $data, 'ms' => $ms, 'error' => $err];
    }

    private static function log(string $path, int $http, ?int $result, int $ms, int $attempt): void
    {
        try {
            vsTelDb()->prepare('INSERT INTO vs_tel_api_log (path, http, result, ms, attempt, created_at) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP())')
                ->execute([$path, $http, $result, $ms, $attempt]);
        } catch (Throwable $e) { error_log('[tel] api log: ' . get_class($e)); }
    }

    /** Пауза после серии сбоев: значение breaker.until в vs_tel_conf. */
    private static function paused(): bool
    {
        $u = (int)vsTelGet('breaker.until', 0);
        return $u > time();
    }

    private static function breaker(bool $ok): void
    {
        $n = (int)vsTelGet('breaker.fails', 0);
        if ($ok) { if ($n !== 0) vsTelSet('breaker.fails', 0, null); return; }
        $n++;
        vsTelSet('breaker.fails', $n, null);
        if ($n >= 5) {
            vsTelSet('breaker.until', time() + 300, null); vsTelSet('breaker.fails', 0, null);
            vsTelAlert('tel_error', 'Телефония: Манго не отвечает — пауза 5 минут', 'Пять запросов подряд не прошли. Коды по SMS временно идут запасным способом, подменные номера — «попросить перезвонить». Проверьте баланс и ключи.', 'mango_breaker:' . date('YmdH'));
        }
    }
}
}
