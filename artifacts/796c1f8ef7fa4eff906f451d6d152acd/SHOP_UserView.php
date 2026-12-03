<?php
// ВикСейл / VikSale /shop/ — UserView: «Посмотреть глазами пользователя» (Э35, 26.10.2026). Автор: агент Claude.
// Это НЕ вход под пользователем: его сеанс не создаётся (vs_shop_sessions не трогаем), last_login_at не меняется, писем о входе нет.
// В сессии АДМИНИСТРАТОРА лежит метка vs_view {uid, vid, admin, until}. Кабинеты /shop/account/ и /shop/seller/ (по одной строке в их диспетчерах)
// подставляют пользователя только для чтения: любой POST там отклоняется на сервере (deny → 403 + журнал), центр уведомлений не синхронизируется.
// Метка действует, пока: флаг shop.users.view_as включён, текущий вход — тот же администратор с полными правами, не прошло 30 минут.
declare(strict_types=1);

namespace Shop;

final class UserView
{
    public const TTL = 1800;
    private static ?array $cache = null;
    private static bool $counted = false;

    private static function sess(): void
    {
        if (session_status() !== PHP_SESSION_ACTIVE) Adapters::csrfToken();
    }

    /** Начать просмотр (из админки, после CSRF). Причина обязательна. Возвращает id записи журнала. */
    public static function start(array $admin, int $uid, string $reason): int
    {
        if (!Flags::on('shop.users.view_as')) throw new \RuntimeException('Режим просмотра выключен (выключатель shop.users.view_as).');
        if (!Users::full($admin)) throw new \RuntimeException('Смотреть глазами пользователя могут владелец и администратор.');
        $u = Users::user($uid);
        if ($u === null) throw new \RuntimeException('Пользователь не найден.');
        if ($uid === (int)$admin['id']) throw new \RuntimeException('Это ваш собственный аккаунт — откройте кабинет обычным способом.');
        if (str_starts_with($u['phone'], 'del:')) throw new \RuntimeException('Аккаунт удалён — смотреть нечего.');
        $reason = trim(preg_replace('~\s+~u', ' ', $reason) ?? '');
        if (mb_strlen($reason) < 10) throw new \RuntimeException('Укажите причину просмотра (не короче 10 знаков): это требование 152-ФЗ о доступе к персональным данным.');
        $reason = mb_substr($reason, 0, 500);
        self::end($admin); // предыдущий просмотр закрываем
        Db::exec('INSERT INTO vs_shop_user_views (admin_id, user_id, reason) VALUES (?,?,?)', [(int)$admin['id'], $uid, $reason]);
        $vid = (int)Db::pdo()->lastInsertId();
        self::sess();
        $_SESSION['vs_view'] = ['uid' => $uid, 'vid' => $vid, 'admin' => (int)$admin['id'], 'until' => time() + self::TTL];
        Admin::log($admin, 'users.view', 'user', $uid, 'Просмотр глазами пользователя № ' . $vid . '. Причина: ' . $reason);
        self::$cache = null;
        return $vid;
    }

    /** Закончить просмотр (кнопка на плашке или новый просмотр). */
    public static function end(?array $admin): void
    {
        self::sess();
        $v = $_SESSION['vs_view'] ?? null;
        if (is_array($v)) {
            Db::exec('UPDATE vs_shop_user_views SET ended_at = NOW() WHERE id = ? AND ended_at IS NULL', [(int)$v['vid']]);
            if ($admin !== null) Admin::log($admin, 'users.view_end', 'user', (int)$v['uid'], 'Просмотр № ' . (int)$v['vid'] . ' завершён');
        }
        unset($_SESSION['vs_view']);
        self::$cache = null;
    }

    /** Пользователь для кабинета в режиме просмотра или null (обычная работа). */
    public static function target(): ?array
    {
        if (self::$cache !== null) return self::$cache['u'];
        self::$cache = ['u' => null, 'v' => null];
        self::sess();
        $v = $_SESSION['vs_view'] ?? null;
        if (!is_array($v)) return null;
        $admin = Adapters::user();
        $ok = Flags::on('shop.users.view_as') && $admin !== null && (int)$admin['id'] === (int)$v['admin'] && Users::full($admin) && (int)$v['until'] > time();
        if (!$ok) { self::end($admin !== null && Admin::can($admin) ? $admin : null); return null; }
        $u = Users::user((int)$v['uid']);
        if ($u === null) { self::end($admin); return null; }
        if (class_exists(Inbox::class)) Inbox::noSync((int)$u['id']); // чтение не должно дописывать ленту пользователя
        if (!self::$counted && ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'GET') { self::$counted = true; Db::exec('UPDATE vs_shop_user_views SET pages = pages + 1 WHERE id = ?', [(int)$v['vid']]); }
        self::$cache = ['u' => $u, 'v' => $v, 'admin' => $admin];
        return $u;
    }

    public static function active(): bool
    {
        return self::target() !== null;
    }

    /** Любая попытка изменить что-то в режиме просмотра: отказ 403 и запись в журнал. Не возвращается. */
    public static function deny(bool $log = true): never
    {
        $v = self::$cache['v'] ?? null;
        $admin = self::$cache['admin'] ?? null;
        $path = mb_substr((string)parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH), 0, 120);
        if (is_array($v) && $log) { // счётчики статистики и рекламы (/api/ev/, /api/ads/track/) отклоняются без записи — иначе журнал засорится
            Db::exec('UPDATE vs_shop_user_views SET denied = denied + 1 WHERE id = ?', [(int)$v['vid']]);
            Admin::log($admin, 'users.view_denied', 'user', (int)$v['uid'], 'Попытка изменения в режиме просмотра отклонена: POST ' . $path);
        }
        http_response_code(403);
        header('Cache-Control: no-store');
        $msg = 'Режим просмотра администратором — изменения запрещены. Действие не выполнено.';
        if (str_contains((string)($_SERVER['HTTP_ACCEPT'] ?? ''), 'json') || str_contains($path, '/toggle/')) {
            header('Content-Type: application/json; charset=utf-8');
            echo View::json(['ok' => false, 'msg' => $msg, 'view_mode' => true]);
            exit;
        }
        View::render('admin_msg', ['title' => 'Изменения запрещены — ВикСейл / VikSale', 'h' => 'Изменения запрещены', 'msg' => $msg . ' Вернитесь назад или закончите просмотр на жёлтой плашке.', 'logout' => false, 'meta' => ['robots' => 'noindex'], 'css' => ['admin.css']]);
        exit;
    }

    /** Жёлтая плашка для каркасов кабинета покупателя и продавца. Пусто, если режим не включён. */
    public static function banner(): string
    {
        $u = self::target();
        if ($u === null) return '';
        $v = self::$cache['v'];
        $left = max(0, (int)ceil(((int)$v['until'] - time()) / 60));
        $hasShop = Users::companies((int)$u['id']) !== [];
        $csrf = Adapters::csrfToken();
        $name = Users::displayName($u);
        return '<style>.uvbar{position:sticky;top:0;z-index:50;background:#F6D860;color:#2A2100;border-bottom:2px solid #B8940E;padding:10px 16px;font-size:14px;line-height:1.4;display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center}'
            . '.uvbar b{font-weight:700}.uvbar a{color:#2A2100;text-decoration:underline}.uvbar form{margin:0}.uvbar button{background:#2A2100;color:#FFF7D1;border:0;border-radius:8px;padding:6px 12px;font:inherit;cursor:pointer}'
            . '.uv-off{opacity:.55;cursor:not-allowed!important}</style>'
            . '<div class="uvbar" role="alert" data-uvbar><b>Режим просмотра администратором — изменения запрещены.</b>'
            . '<span>Вы видите кабинет пользователя № ' . (int)$u['id'] . ' (' . View::e($name) . ') так, как видит он. Это не вход под ним; осталось ' . $left . ' мин.</span>'
            . '<span><a href="/shop/account/">Кабинет покупателя</a>' . ($hasShop ? ' · <a href="/shop/seller/">Кабинет продавца</a>' : '') . ' · <a href="/shop/admin/users/' . (int)$u['id'] . '/">Карточка в админке</a></span>'
            . '<form method="post" action="/shop/admin/users/view-end/" data-uv-allow><input type="hidden" name="csrf" value="' . View::e($csrf) . '"><input type="hidden" name="uid" value="' . (int)$u['id'] . '"><button type="submit">Закончить просмотр</button></form></div>'
            . '<script src="/shop/assets/userview.js?v=' . (int)@filemtime(__DIR__ . '/../assets/userview.js') . '" defer></script>';
    }
}
