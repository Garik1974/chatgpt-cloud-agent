<?php
// ВикСейл / VikSale /shop/ — AdsControllers: кабинет рекламодателя /shop/ads/…, счётчик POST /shop/api/ads/track/, редирект /shop/go/<кампания>/ (этап Э17). Автор: агент Claude, 25.10.2026.
// Вход — Auth (код на телефон/почту), как у покупателя. Всё в кабинете — только по client_id текущего пользователя (IDOR). CSRF на каждом POST.
declare(strict_types=1);

namespace Shop;

final class AdsControllers
{
    private static ?array $user = null;
    private static ?array $client = null;

    /** Принимает полный список сегментов: ads/…, go/<id>, api/ads/track. */
    public static function dispatch(array $segs): void
    {
        $first = $segs[0] ?? '';
        $post = ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'POST';
        if ($first === 'go') { self::go((int)($segs[1] ?? 0), count($segs)); return; }
        if ($first === 'api') { self::track($segs, $post); return; }
        if (!Flags::on('shop.ads.enabled')) { http_response_code(503); View::render('closed', ['title' => 'Кабинет рекламодателя временно недоступен', 'meta' => ['robots' => 'noindex']]); return; }
        $segs = array_slice($segs, 1);
        $a = $segs[0] ?? '';
        $n = count($segs);
        self::$user = Adapters::user();
        if ($n === 0) { self::landing(); return; }
        if ($a === 'offer' && $n === 1) { self::offer(); return; }
        if ($a === 'login' && $n === 1) { self::login($post); return; }
        if ($a === 'logout' && $n === 1 && $post) { self::needCsrf(); Auth::logout(); UserStore::redirectAfterLogout('/shop/ads/'); } // отчёт 08
        if (self::$user === null) Http::redirect('/shop/ads/login/?back=' . rawurlencode((string)parse_url((string)($_SERVER['REQUEST_URI'] ?? '/shop/ads/cabinet/'), PHP_URL_PATH)), 303);
        if ($a === 'map' && $n <= 2) { self::map(($segs[1] ?? '') === 'html'); return; }
        if (!Flags::on('shop.ads.self_service')) { http_response_code(503); View::render('closed', ['title' => 'Кабинет рекламодателя открывается позже — напишите в отдел', 'meta' => ['robots' => 'noindex']]); return; }
        if ($post) self::needCsrf();
        self::$client = Ads::client((int)self::$user['id']);
        if ($a === 'register' && $n === 1) { self::register($post); return; }
        if (self::$client === null) Http::redirect('/shop/ads/register/', 303);
        if ($a === 'cabinet' && $n === 1) { self::cabinet(); return; }
        if ($a === 'cabinet' && $n === 2 && $segs[1] === 'new') { self::create($post); return; }
        if ($a === 'cabinet' && $n === 2 && $segs[1] === 'profile') { self::profile($post); return; }
        if ($a === 'cabinet' && $n >= 2 && ctype_digit($segs[1])) { self::campaign((int)$segs[1], array_slice($segs, 2), $post); return; }
        Http::notFound();
    }

    // ---------- служебное ----------
    private static function needCsrf(): void
    {
        if (!Adapters::csrfCheck((string)($_POST['csrf'] ?? ''))) { http_response_code(400); View::render('404', ['title' => 'Форма устарела', 'meta' => ['robots' => 'noindex']]); exit; }
    }

    private static function flash(string $msg, string $kind = 'ok'): void
    {
        if (session_status() !== PHP_SESSION_ACTIVE) Adapters::csrfToken();
        $_SESSION['flash'] = [$kind, $msg];
    }

    private static function page(string $tpl, array $vars): void
    {
        $vars += ['user' => self::$user, 'client' => self::$client, 'tree' => Catalog::tree(), 'meta' => ['robots' => 'noindex,nofollow'], 'css' => ['account.css', 'ads.css'], 'js' => ['ads.js']];
        $vars['inner'] = View::part($tpl, $vars);
        $vars['title'] = ($vars['title'] ?? 'Кабинет рекламодателя') . ' — ВикСейл / VikSale';
        View::render('ads_frame', $vars);
    }

    // ---------- открытые страницы ----------
    private static function landing(): void
    {
        View::render('ads_landing', ['title' => 'Реклама на ВикСейл / VikSale — места, цены, как разместить', 'meta' => ['description' => 'Рекламные места интернет-магазина ВикСейл / VikSale: главный баннер, плашка, полоса, вертикальные карточки. Цены за день, неделю, месяц, CPM на видимых показах. Маркировка по закону.', 'canonical' => '/shop/ads/'], 'tree' => Catalog::tree(), 'places' => Ads::places(true), 'packages' => Ads::PACKAGES, 'user' => self::$user, 'self' => Flags::on('shop.ads.self_service'), 'css' => ['ads.css'], 'js' => ['ads.js']]);
    }

    private static function offer(): void
    {
        if (Docs::get('oferta-reklamodatelya') !== null) Http::redirect('/shop/info/oferta-reklamodatelya/', 301); // деф. 28 РКН: оферта — документ с редакциями (docs/oferta-reklamodatelya), журнал согласий ссылается на редакцию
        View::render('ads_offer', ['title' => 'Оферта на распространение рекламы — ВикСейл / VikSale', 'meta' => ['robots' => 'noindex'], 'tree' => Catalog::tree(), 'css' => ['ads.css']]);
    }

    /** PDF-карта мест (копия в docs/ads/) — только для вошедших. */
    public static function map(bool $html): void
    {
        $f = dirname(__DIR__) . '/docs/ads/' . ($html ? 'map.html' : 'map.pdf');
        if (!is_file($f)) Http::notFound('Схема ещё не загружена');
        header('Content-Type: ' . ($html ? 'text/html; charset=utf-8' : 'application/pdf'));
        header('Content-Disposition: inline; filename="viksale-ads-map.' . ($html ? 'html' : 'pdf') . '"');
        header('Content-Length: ' . (string)filesize($f));
        header('Cache-Control: private, max-age=3600');
        header('X-Robots-Tag: noindex');
        readfile($f);
        exit;
    }

    private static function login(bool $post): void
    {
        $back = (string)($_GET['back'] ?? $_POST['back'] ?? '/shop/ads/cabinet/');
        if (!str_starts_with($back, '/shop/ads/') || str_starts_with($back, '//') || str_contains($back, "\n")) $back = '/shop/ads/cabinet/';
        if (self::$user !== null && !$post) Http::redirect($back, 303);
        if (UserStore::isCore()) Http::redirect(UserStore::loginUrl($back), 303); // отчёт 08: core — вход на сайте
        $v = ['title' => 'Вход для рекламодателей — ВикСейл / VikSale', 'back' => $back, 'step' => 'phone', 'phone' => '', 'err' => '', 'devcode' => null];
        if ($post) {
            if (!Adapters::csrfCheck((string)($_POST['csrf'] ?? ''))) { $v['err'] = 'Форма устарела, попробуйте ещё раз.'; }
            else {
                $ident = Auth::normalizeIdent((string)($_POST['phone'] ?? ''));
                $phone = $ident['id'] ?? '';
                if ($ident === null) { $v['err'] = 'Введите телефон +7 900 000-00-00 или почту.'; }
                elseif (($_POST['step'] ?? '') === 'code') {
                    if (Auth::verify($phone, (string)($_POST['code'] ?? ''))) { Consent::loginDone('ads_login'); Http::redirect($back, 303); }
                    $v['step'] = 'code'; $v['phone'] = $phone; $v['err'] = 'Код не подошёл или устарел. Запросите новый.';
                } elseif (!Consent::loginGate($_POST)) { $v['err'] = Consent::NEED_PDN;
                } else {
                    try { $v['devcode'] = Auth::sendCode($phone); $v['step'] = 'code'; $v['phone'] = $phone; }
                    catch (\RuntimeException $e) { $e = View::safeErr($e); $v['err'] = $e->getMessage(); }
                    catch (\PDOException $e) { error_log('[shop-ads-login] ' . $e->getMessage()); $v['err'] = 'Не удалось отправить код. Попробуйте через минуту.'; }
                }
            }
        }
        View::render('ads_login', $v + ['meta' => ['robots' => 'noindex'], 'tree' => Catalog::tree(), 'css' => ['account.css', 'ads.css'], 'js' => ['ads.js']]);
    }

    // ---------- анкета ----------
    private static function register(bool $post): void
    {
        if (self::$client !== null) Http::redirect('/shop/ads/cabinet/', 303);
        $d = ['kind' => 'ip', 'name' => '', 'inn' => '', 'ogrn' => '', 'contact_name' => (string)(self::$user['name'] ?? ''), 'phone' => (string)(self::$user['phone'] ?? ''), 'email' => (string)(self::$user['email'] ?? '')];
        $err = '';
        if ($post) {
            foreach ($d as $k => $_) $d[$k] = (string)($_POST[$k] ?? '');
            try { Ads::saveClient((int)self::$user['id'], $_POST, true); Consent::record('offer', (int)self::$user['id'], 'ads_register', 'oferta-reklamodatelya'); Consent::record('pdn', (int)self::$user['id'], 'ads_register'); self::flash('Анкета принята. Теперь создайте первую кампанию.'); Http::redirect('/shop/ads/cabinet/new/', 303); }
            catch (\RuntimeException $e) { $e = View::safeErr($e); $err = $e->getMessage(); }
            catch (\PDOException $e) { error_log('[shop-ads] ' . $e->getMessage()); $err = 'Не удалось сохранить. Попробуйте через минуту.'; }
        }
        View::render('ads_register', ['title' => 'Стать рекламодателем — ВикСейл / VikSale', 'd' => $d, 'err' => $err, 'meta' => ['robots' => 'noindex'], 'tree' => Catalog::tree(), 'user' => self::$user, 'css' => ['account.css', 'ads.css'], 'js' => ['ads.js']]);
    }

    private static function profile(bool $post): void
    {
        $err = '';
        if ($post) {
            try { Ads::saveClient((int)self::$user['id'], $_POST, false); self::flash('Анкета сохранена.'); Http::redirect('/shop/ads/cabinet/profile/', 303); }
            catch (\RuntimeException $e) { $e = View::safeErr($e); $err = $e->getMessage(); }
        }
        self::page('ads_profile', ['title' => 'Анкета рекламодателя', 'd' => self::$client, 'err' => $err]);
    }

    // ---------- кампании ----------
    private static function cabinet(): void
    {
        $cid = (int)self::$client['id'];
        $items = Ads::campaigns($cid);
        $inv = Db::rows('SELECT * FROM vs_shop_ad_invoices WHERE client_id = ? ORDER BY id DESC LIMIT 50', [$cid]);
        self::page('ads_campaigns', ['title' => 'Мои кампании', 'items' => $items, 'invoices' => $inv]);
    }

    /** Шаг 1 мастера: выбор места → черновик → шаг 2. */
    private static function create(bool $post): void
    {
        if ($post) {
            try { $id = Ads::createDraft(self::$client, (string)($_POST['place'] ?? ''), (int)self::$user['id']); Http::redirect('/shop/ads/cabinet/' . $id . '/period/', 303); }
            catch (\RuntimeException $e) { $e = View::safeErr($e); self::flash($e->getMessage(), 'err'); Http::redirect('/shop/ads/cabinet/new/', 303); }
        }
        self::page('ads_new', ['title' => 'Новая кампания — шаг 1 из 3: место', 'places' => Ads::places(true), 'packages' => Ads::PACKAGES]);
    }

    private static function campaign(int $id, array $rest, bool $post): void
    {
        $uid = (int)self::$user['id'];
        $k = Ads::campaign($id, (int)self::$client['id']);
        if ($k === null) Http::notFound('Кампания не найдена');
        $sub = $rest[0] ?? '';
        try {
            if ($sub === 'period') {
                if ($post) { Ads::savePeriod($k, $_POST, $uid); self::flash('Период и цена сохранены. Шаг 3 — креатив.'); Http::redirect('/shop/ads/cabinet/' . $id . '/creative/', 303); }
                self::page('ads_period', ['title' => 'Кампания № ' . $id . ' — шаг 2 из 3: период и цена', 'k' => $k, 'place' => Ads::place($k['place_code']), 'packages' => Ads::PACKAGES, 'seller' => Ads::isSeller($uid), 'video_on' => Flags::on('shop.ads.video') && in_array($k['place_code'], ['main', 'V', 'strip'], true)]);
                return;
            }
            if ($sub === 'creative') {
                if ($post) { Ads::saveCreative($k, $_POST, $_FILES, $uid); self::flash('Креатив сохранён. Проверьте и отправьте на модерацию.'); Http::redirect('/shop/ads/cabinet/' . $id . '/', 303); }
                self::page('ads_creative', ['title' => 'Кампания № ' . $id . ' — шаг 3 из 3: креатив', 'k' => $k, 'place' => Ads::place($k['place_code']), 'kktu' => Ads::KKTU]);
                return;
            }
            if ($sub === 'invoice' || $sub === 'act') {
                $inv = Db::row('SELECT id FROM vs_shop_ad_invoices WHERE campaign_id = ? AND client_id = ? ORDER BY id DESC LIMIT 1', [$id, (int)self::$client['id']]);
                if ($inv === null) Http::notFound('Счёта ещё нет');
                self::printDoc((int)$inv['id'], $sub, (int)self::$client['id']);
                return;
            }
            if ($sub === 'report-csv') {
                header('Content-Type: text/csv; charset=utf-8'); header('Content-Disposition: attachment; filename="viksale-ads-' . $id . '-report-csv"'); header('Cache-Control: no-store');
                echo Ads::reportCsv($k); exit;
            }
            if ($sub !== '') Http::notFound();
            if ($post) {
                $act = (string)($_POST['act'] ?? '');
                match ($act) {
                    'send' => Ads::send($k, $uid),
                    'pay_test' => Ads::payTest($k, $uid),
                    'erid' => Ads::setErid($k, (string)($_POST['erid'] ?? ''), 'client', $uid),
                    'pause' => Ads::clientPause($k, true, $uid),
                    'resume' => Ads::clientPause($k, false, $uid),
                    'note' => Ads::note($k, 'client', (string)($_POST['text'] ?? ''), $uid),
                    'delete' => self::deleteDraft($k, $uid),
                    default => throw new \RuntimeException('Неизвестное действие.'),
                };
                self::flash(['send' => 'Заявка отправлена на модерацию. Ответ — до 2 рабочих дней.', 'pay_test' => 'Тестовая оплата прошла. Дальше — erid и установка.', 'erid' => 'erid записан.', 'pause' => 'Кампания приостановлена.', 'resume' => 'Кампания возобновлена.', 'note' => 'Заметка отправлена модератору.', 'delete' => 'Черновик удалён.'][$act]);
                Http::redirect($act === 'delete' ? '/shop/ads/cabinet/' : '/shop/ads/cabinet/' . $id . '/', 303);
            }
        } catch (\RuntimeException $e) { $e = View::safeErr($e);
            self::flash($e->getMessage(), 'err');
            Http::redirect('/shop/ads/cabinet/' . $id . '/' . ($sub !== '' ? $sub . '/' : ''), 303);
        }
        $k = Ads::campaign($id, (int)self::$client['id']);
        self::page('ads_campaign', ['title' => 'Кампания № ' . $id . ' — ' . $k['title'], 'k' => $k, 'place' => Ads::place($k['place_code']), 'stats' => in_array($k['status'], ['running', 'paused', 'finished', 'archived'], true) ? Ads::stats($id, 30) : null, 'timer' => Ads::timer($k), 'notes' => Ads::notes($id), 'invoice' => Db::row('SELECT * FROM vs_shop_ad_invoices WHERE campaign_id = ? ORDER BY id DESC LIMIT 1', [$id]), 'pay_test' => Flags::payTestAllowed(View::$cfg), 'kktu' => Ads::KKTU]);
    }

    private static function deleteDraft(array $k, int $uid): void
    {
        if ($k['status'] !== 'draft') throw new \RuntimeException('Удалить можно только черновик.');
        foreach (['creative_img', 'creative_mobile', 'creative_video'] as $f) { if ($k[$f] !== '' && str_starts_with($k[$f], 'ads/')) { $p = Media::root() . '/' . $k[$f]; if (is_file($p)) @unlink($p); } }
        Db::exec('DELETE FROM vs_shop_ad_campaigns WHERE id = ? AND client_id = ? AND status = "draft"', [(int)$k['id'], (int)$k['client_id']]);
        Ads::log('client', 'campaign.archive', (int)$k['id'], 'черновик удалён', $uid);
    }

    /** Печатный документ (счёт / акт) — общий для кабинета и админки. */
    public static function printDoc(int $invoiceId, string $kind, ?int $clientId): void
    {
        $i = Ads::invoice($invoiceId, $clientId);
        if ($i === null) Http::notFound('Документ не найден');
        if ($kind === 'act' && !$i['act_number']) Http::notFound('Акт ещё не выставлен');
        $st = $kind === 'act' ? Ads::stats((int)$i['campaign_id'], 90) : null;
        header('X-Robots-Tag: noindex');
        echo View::part('ads_doc', ['i' => $i, 'kind' => $kind, 'cfg' => View::$cfg, 'stats' => $st]);
        exit;
    }

    // ---------- счётчики ----------
    /** POST /shop/api/ads/track/ {c, k:'view'|'click', p} → 204. Белый список полей, лимит в Ads::track. */
    private static function track(array $segs, bool $post): void
    {
        if (($segs[1] ?? '') !== 'ads' || ($segs[2] ?? '') !== 'track' || count($segs) !== 3) Http::notFound();
        http_response_code(204);
        header('Cache-Control: no-store');
        if (!$post || !Flags::on('shop.ads.enabled')) return;
        $site = (string)($_SERVER['HTTP_SEC_FETCH_SITE'] ?? ''); // 26.10 безопасность: показ рекламы без CSRF-токена — только со своих страниц (накрутка с чужих сайтов)
        if ($site !== '' && !in_array($site, ['same-origin', 'none'], true)) return;
        $raw = (string)file_get_contents('php://input', false, null, 0, 512);
        $in = json_decode($raw, true);
        if (!is_array($in)) $in = $_POST;
        $cid = (int)($in['c'] ?? 0); $kind = (string)($in['k'] ?? '');
        if ($cid <= 0 || $cid > 2147483647 || !in_array($kind, ['view'], true)) return; // клики — только через /shop/go/
        $page = (string)parse_url((string)($in['p'] ?? ''), PHP_URL_PATH);
        if (!str_starts_with($page, '/shop/')) $page = '';
        try { Ads::track($cid, 'view', $page); } catch (\Throwable $e) { error_log('[shop-ads-track] ' . $e->getMessage()); }
    }

    /** GET /shop/go/<кампания>/?s=<подпись> → клик + редирект на ссылку кампании (внутрь сайта или наружу по https с подписью). */
    private static function go(int $cid, int $n): void
    {
        if ($n !== 2 || $cid <= 0) Http::notFound();
        if (!Flags::on('shop.ads.enabled')) Http::redirect('/shop/', 302);
        $k = Db::row("SELECT id, link, status FROM vs_shop_ad_campaigns WHERE id = ?", [$cid]);
        if ($k === null) Http::notFound();
        $sig = (string)($_GET['s'] ?? '');
        $link = (string)$k['link'];
        $ok = Ads::goCheck($cid, $sig);
        if ($ok && $k['status'] === 'running') { try { Ads::track($cid, 'click', (string)parse_url((string)($_SERVER['HTTP_REFERER'] ?? ''), PHP_URL_PATH)); } catch (\Throwable $e) { error_log('[shop-ads-go] ' . $e->getMessage()); } }
        header('Cache-Control: no-store');
        header('Referrer-Policy: strict-origin-when-cross-origin');
        if (str_starts_with($link, '/shop/') && !str_starts_with($link, '//')) Http::redirect($link, 302);
        if ($ok && in_array($k['status'], ['running', 'paused'], true) && preg_match('~^https://[a-z0-9][a-z0-9.-]+\.[a-z]{2,}(/[^\s"\'<>]*)?$~i', $link)) { http_response_code(302); header('Location: ' . $link); exit; } // наружу — только с верной подписью (защита от открытого редиректа)
        Http::redirect('/shop/', 302);
    }
}
