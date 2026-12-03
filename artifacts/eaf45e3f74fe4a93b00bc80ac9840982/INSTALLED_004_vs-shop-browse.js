/* ВикСейл — пакет 55 «Интернет-магазин ВикСейл» v1.0 (16.10.2026). Витрина /market/, карточка товара, корзина + оформление на одной
   странице, кабинет покупателя /account/purchases/. На ядре ЛК (window.VSL), без библиотек, без eval/inline-обработчиков.
   Безопасность: всё с сервера — через VSL.esc/textContent; ссылки — VSL.safeUrl; картинки — VSL.safeImg; цены и суммы считает ТОЛЬКО сервер
   (страница показывает ответ quote/checkout и отправляет коды выбора, а не суммы). Вкладки — history.pushState (на сайте) / #адрес (демо-файл).
   Корзина и избранное синхронны между вкладками (BroadcastChannel + событие storage); гостевая корзина сливается с серверной при входе. */
(function () {
  'use strict';
  var V = window.VSL; if (!V || window.VSS) return;
  var E = V.esc, U = V.safeUrl, I = V.safeImg, IC = V.ic;
  var root = document.getElementById('vss'); if (!root) return;
  root.setAttribute('data-vs-zone', 'shop');   // ВикКойны в магазине не используются (решение Игоря 19.10): полоса и монета vs-coinbar здесь не показываются
  var CFG = {
    api: root.getAttribute('data-api') || '/api/v7/shop/',
    base: root.getAttribute('data-base') || '/market/',
    acc: root.getAttribute('data-acc') || '/account/purchases/',
    hash: root.getAttribute('data-hash') === '1'
  };
  var S = { me: { auth: false }, flags: {}, stage: 2, tree: null, cartN: 0, fav: {}, cmp: [], view: '', listQ: null, prod: null, co: null };
  var K = { cart: 'vss_cart', fav: 'vss_fav', cmp: 'vss_cmp', seen: 'vss_seen', hist: 'vss_hist', city: 'vss_city' };
  var bc = null; try { bc = new BroadcastChannel('vss'); } catch (e) {}
  var MONTH = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];

  /* ---------- служебное ---------- */
  function jget(k, d) { try { var v = JSON.parse(V.store(k) || 'null'); return v == null ? d : v; } catch (e) { return d; } }
  function jset(k, v) { V.store(k, JSON.stringify(v)); }
  function qs(o) { var a = []; for (var k in o) if (o[k] !== '' && o[k] != null && o[k] !== false) a.push(encodeURIComponent(k) + '=' + encodeURIComponent(o[k])); return a.length ? '?' + a.join('&') : ''; }
  /* запрос к API магазина: как VSL.api (CSRF, JSON), плюс заголовок Idempotency-Key и мягкая ошибка сети (без исключений наружу) */
  function req(url, body, hdr) {
    var o = { credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (body) { o.method = 'POST'; o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(body); var m = document.querySelector('meta[name="csrf-token"]'); o.headers['X-CSRF-Token'] = (m && m.content) || window.VS_CSRF || ''; }
    if (hdr) for (var k in hdr) if (/^[A-Za-z-]{1,40}$/.test(k)) o.headers[k] = String(hdr[k]).replace(/[^\w-]/g, '').slice(0, 64);
    return fetch(url, o).then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, status: r.status, data: d || {} }; }); })
      .catch(function () { return { ok: false, status: 0, data: { error: { code: 'NET' } } }; });
  }
  function get(act, q) { return req(CFG.api + act + qs(q || {})); }
  function post(act, body, hdr) { return req(CFG.api + act, body || {}, hdr); }
  function rub(n) { return V.rub(n); }
  function pid(x) { return parseInt(V.idOf(x), 10) || 0; }
  function star(n) { var s = ''; for (var i = 1; i <= 5; i++) s += '<svg viewBox="0 0 24 24" class="' + (i <= Math.round(n) ? '' : 'is-off') + '" aria-hidden="true"><path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/></svg>'; return '<span class="vss-stars" aria-label="Оценка ' + E(n) + ' из 5">' + s + '</span>'; }
  function dayTxt(d) {
    if (!d) return ''; var t = V.date(d), x = new Date(), dt = new Date(d + 'T00:00:00');
    var diff = Math.round((dt - new Date(x.getFullYear(), x.getMonth(), x.getDate())) / 864e5);
    return diff === 0 ? 'сегодня' : diff === 1 ? 'завтра, ' + t : diff === 2 ? 'послезавтра, ' + t : t;
  }
  function link(path) { return CFG.hash ? '#' + path : path; }
  function a(path, text, cls, attrs) { return '<a href="' + E(link(U(path))) + '" data-nav' + (cls ? ' class="' + cls + '"' : '') + (attrs || '') + '>' + text + '</a>'; }
  function toast(t, bad) { V.toast(t, bad); }
  function ask(res, extra) { toast(V.msg(res, extra), true); }
  function busy(btn, on) { if (!btn) return; btn.setAttribute('aria-busy', on ? 'true' : 'false'); btn.classList.toggle('is-busy', !!on); }
  function idem() { var b = new Uint8Array(16); (window.crypto || window.msCrypto).getRandomValues(b); return [].map.call(b, function (x) { return ('0' + x.toString(16)).slice(-2); }).join(''); }
  function sync(kind) { if (bc) try { bc.postMessage({ t: kind }); } catch (e) {} }
  function isFine() { return window.matchMedia && matchMedia('(hover:hover) and (pointer:fine)').matches; }

  /* ---------- подсказки «?» (тексты страницы) ---------- */
  V.hints({
    vss_disc: ['Честная скидка', 'Зачёркнутая цена показывается, только если товар действительно продавался по ней на ВикСейл не меньше 14 дней за последние 60. Если такой истории нет — скидки не будет, даже если продавец её укажет.', '/pages/shop-terms/#prices'],
    vss_verified: ['Проверенный продавец', 'Продавец — ИП, самозанятый или организация, реквизиты сверены с данными ФНС. Это проверка реквизитов, а не гарантия качества товара. Сведения о продавце — на его витрине.', '/pages/shop-terms/#seller'],
    vss_reviews: ['Отзывы только от покупателей', 'Оставить отзыв о товаре можно только после получения заказа — один отзыв на одну покупку. Продавец может ответить, но не может удалить отзыв.', '/pages/shop-terms/#reviews'],
    vss_rank: ['Как мы сортируем товары', 'По умолчанию — совпадение с запросом, наличие, срок доставки, оценки покупателей и свежесть. Деньги на порядок обычной выдачи не влияют; платные места подписаны «Реклама».', '/pages/shop-ranking/'],
    vss_pay: ['Как оплатить', 'Сейчас ВикСейл не принимает деньги за товары. Вы платите продавцу при получении или по счёту продавца — только на реквизиты компании из счёта. Не переводите деньги на карты частных лиц по просьбе в чате.', '/pages/shop-terms/#order'],
    vss_pay_online: ['Оплата через ВикСейл', 'Оплата картой или через СБП на сайте появится позже. Мы сообщим заранее и обновим условия покупки.', '/pages/shop-terms/#order'],
    vss_return: ['Возврат товара', 'Товар надлежащего качества можно вернуть в течение 7 дней после получения, если сохранены его вид и потребительские свойства. Товар с недостатком — в гарантийный срок. Заявку оформляйте в разделе «Возвраты».', '/pages/shop-terms/#return'],
    vss_promo: ['Промокод магазина', 'Промокод выдаёт сам продавец, он действует только на его товары. Скидку по промокоду оплачивает продавец.', '/pages/shop-terms/#prices'],
    vss_delivery: ['Доставка', 'Срок и цену доставки называет продавец или служба доставки. Самовывоз — из точки продавца. Курьер и службы доставки — если продавец их подключил.', '/pages/shop-terms/#delivery'],
    vss_ad: ['Реклама', 'Платное размещение рекламодателя. Помечено «Реклама», у него есть идентификатор (erid) по закону о рекламе.', '/pages/shop-ranking/#ads'],
    vss_wallet: ['Вход в Кошелёк', 'Раздел с деньгами открывается после подтверждения кодом — так никто, кроме вас, не увидит баланс и операции, даже если откроет ваш аккаунт.', '/pages/shop-terms/#wallet'],
    vss_seller: ['Сведения о продавце', 'Наименование, ИНН и ОГРН (ОГРНИП) продавца, адрес организации. Договор купли-продажи заключается с продавцом; ВикСейл — площадка, которая помогает оформить заказ.', '/pages/shop-terms/#seller'],
    vss_reserve: ['Товар отложен', 'После заказа товар откладывается для вас. Если продавец не подтвердит заказ за 24 часа, заказ отменится сам и товар вернётся в продажу.', '/pages/shop-terms/#order'],
    vss_agree: ['Условия покупки и возврата', 'Отметка подтверждает, что вы ознакомились с условиями: как оформляется заказ, кто продавец, как оплатить, получить и вернуть товар. Мы сохраняем, когда и с какой редакцией вы согласились.', '/pages/shop-terms/']
  });

  /* ---------- навигация (вкладки без перезагрузки) ---------- */
  function curPath() { if (CFG.hash) { var h = location.hash.slice(1); return h || CFG.base; } return location.pathname + location.search; }
  function go(path, replace) {
    path = U(path) || CFG.base;
    if (CFG.hash) { if (replace) history.replaceState(null, '', '#' + path); else history.pushState(null, '', '#' + path); }
    else { if (replace) history.replaceState(null, '', path); else history.pushState(null, '', path); }
    render(); window.scrollTo(0, 0);
  }
  window.addEventListener('popstate', function () { render(); });
  if (CFG.hash) window.addEventListener('hashchange', function () { render(); });
  document.addEventListener('click', function (e) {
    var el = e.target.closest && e.target.closest('a[data-nav]'); if (!el || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    var h = el.getAttribute('href') || ''; if (CFG.hash && h.charAt(0) === '#') h = h.slice(1);
    if (!U(h)) return; e.preventDefault(); closeOverlays(); go(h);
  });
  function parse() {
    var p = curPath(), q = {}, i = p.indexOf('?');
    if (i >= 0) { p.slice(i + 1).split('&').forEach(function (x) { var kv = x.split('='); if (kv[0]) try { q[decodeURIComponent(kv[0])] = decodeURIComponent((kv[1] || '').replace(/\+/g, ' ')); } catch (e) {} }); p = p.slice(0, i); }
    var r = { q: q, path: p };
    if (p.indexOf(CFG.acc) === 0) { r.v = 'acc'; r.tab = (p.slice(CFG.acc.length).split('/')[0] || 'home').replace(/[^a-z]/g, ''); return r; }
    var rest = p.indexOf(CFG.base) === 0 ? p.slice(CFG.base.length) : '', seg = rest.split('/');
    if (!rest) r.v = 'home';
    else if (seg[0] === 'c') { r.v = 'list'; r.sec = (seg[1] || '').replace(/[^a-z0-9-]/g, ''); }
    else if (seg[0] === 'search') { r.v = 'list'; r.sec = ''; }
    else if (seg[0] === 'p') { r.v = 'prod'; r.id = pid((seg[1] || '').split('-').pop()); }
    else if (seg[0] === 's') { r.v = 'seller'; r.id = pid((seg[1] || '').split('-').pop()); }
    else if (seg[0] === 'cart') r.v = 'cart';
    else if (seg[0] === 'done') { r.v = 'done'; r.id = pid(seg[1]); }
    else if (seg[0] === 'compare') r.v = 'compare';
    else if (seg[0] === 'rules') { r.v = 'doc'; r.key = (seg[1] || 'shop-terms').replace(/[^a-z-]/g, ''); }
    else r.v = 'home';
    return r;
  }

  /* ---------- каркас: шапка, каталог, подвал ---------- */
  var main, cartBadge, favBadge, ordBadge, sugBox, searchIn;
  function frame() {
    bkDetect();
    var lg = '<img class="vs-logo--dark" src="/assets/img/logo-text.webp" width="133" height="40" alt="ВикСейл">' +
             '<img class="vs-logo--light" src="/assets/img/logo-text-light.webp" width="133" height="40" alt="ВикСейл">';
    root.innerHTML =
      '<div class="vss-bar"><div class="vss-bar__l">' + backA('bar') + '<button type="button" data-act="city">' + IC('pin') + '<span data-city>' + E(jget(K.city, 'Красноярск')) + '</span></button>' +
      '<a class="vss-bar__opt" href="/pages/shop-terms/">Покупателям</a><a class="vss-bar__opt" href="/pages/shop-ranking/">Как устроена выдача</a></div>' +
      '<div class="vss-bar__r"><a href="#" data-act="seller">' + IC('box') + 'Стать продавцом</a><a href="/help/">Помощь</a></div></div>' +
      '<header class="vss-hd">' + backA('hd') + '<a class="vss-logo" href="' + E(link('/')) + '" aria-label="ВикСейл — на главную">' + lg + '</a>' +
      '<button type="button" class="vsl-btn vsl-btn--main vss-cat-btn" data-act="catalog" aria-haspopup="dialog">' + IC('list') + '<span>Каталог</span></button>' +
      '<form class="vss-search" role="search" data-search><label class="vsl-sr" for="vssQ">Поиск товаров</label>' +
      '<input id="vssQ" type="search" name="q" maxlength="100" autocomplete="off" placeholder="Искать в магазине ВикСейл" aria-autocomplete="list" aria-controls="vssSug">' +
      '<button class="vss-search__go" type="submit" aria-label="Найти">' + IC('search') + '</button><div class="vss-sug" id="vssSug" role="listbox" hidden></div></form>' +
      '<nav class="vss-icons" aria-label="Покупки">' +
      '<a class="vss-ib" href="' + E(link(CFG.acc + 'orders/')) + '" data-nav>' + IC('truck') + '<span>Заказы</span><i class="vss-ib__n" data-n="ord"></i></a>' +
      '<a class="vss-ib" href="' + E(link(CFG.acc + 'favorites/')) + '" data-nav>' + IC('heart') + '<span>Избранное</span><i class="vss-ib__n" data-n="fav"></i></a>' +
      '<a class="vss-ib" href="' + E(link(CFG.base + 'cart/')) + '" data-nav>' + IC('box') + '<span>Корзина</span><i class="vss-ib__n" data-n="cart"></i></a>' +
      '<a class="vss-ib" href="' + E(link(CFG.acc)) + '" data-nav data-me>' + IC('user') + '<span>Войти</span></a></nav></header>' +
      '<main id="vssMain" tabindex="-1"></main>' + footer();
    main = root.querySelector('#vssMain'); cartBadge = root.querySelector('[data-n=cart]'); favBadge = root.querySelector('[data-n=fav]'); ordBadge = root.querySelector('[data-n=ord]');
    sugBox = root.querySelector('#vssSug'); searchIn = root.querySelector('#vssQ');
    bindSearch();
  }
  function footer() {
    var st = function (f, t, pl) { return '<span class="vsl-store"><img class="vsl-store__ic' + (pl ? ' vsl-store__ic--plate' : '') + '" src="' + f + '" width="20" height="20" alt="">' + t + '</span>'; };
    return '<footer class="vss-ft"><div class="vss-ft__g">' +
      '<div><b>Покупателям</b><a href="/pages/shop-terms/">Условия покупки и возврата</a><a href="/pages/shop-ranking/">Правила ранжирования</a><a href="/pages/safe-deal/">Безопасность покупок</a><a href="/pages/privacy-policy/">Политика конфиденциальности</a><a href="/pages/cookie-consent/">Настройки cookie</a><a href="/help/">Частые вопросы</a></div>' +
      '<div><b>Продавцам</b><a href="#" data-act="seller">Продавать в магазине ВикСейл</a><a href="/pages/shop-seller-offer/">Оферта для продавцов магазина</a><a href="/pages/business-subscriptions/">Бизнес-подписки</a><a href="/business/help/">Помощь бизнес-кабинета</a></div>' +
      '<div><b>ВикСейл</b><a href="/">Объявления</a><a href="/pages/about/">О компании</a><a href="/pages/contacts/">Контакты</a><a href="/rules/">Все документы</a></div>' +
      '<div><b>Приложение ВикСейл</b><div class="vss-ft__apps">' + st('/assets/img/stores/store-rustore.svg', 'RuStore') + st('/assets/img/stores/store-googleplay.svg', 'Google Play') + st('/assets/img/stores/store-appgallery.svg', 'AppGallery') + st('/assets/img/stores/store-galaxy.webp', 'Galaxy Store') + st('/assets/img/stores/store-appstore.svg', 'App Store', true) + '</div><small class="vs-soon vs-soon-line">Приложение ВикСейл готовится — сообщим!</small></div>' +
      '</div><p class="vss-ft__c">ВикСейл — площадка. Договор купли-продажи заключается между покупателем и продавцом; сведения о продавце — на странице товара и витрине продавца. ИП Заревнюк И. В.</p></footer>';
  }
  function badges() {
    cartBadge.textContent = S.cartN > 0 ? (S.cartN > 99 ? '99+' : S.cartN) : '';
    var fn = Object.keys(S.fav).length; favBadge.textContent = fn ? fn : '';
    ordBadge.textContent = S.me.orders_active ? S.me.orders_active : '';
    var me = root.querySelector('[data-me] span'); if (me) me.textContent = S.me.auth ? (S.me.name || 'Профиль') : 'Войти';
  }

  /* ---------- 18.10 — кнопка «Вернуться на доску» (вариант 1): откуда пришли → куда вернуть ----------
     В sessionStorage (ключ vss_from) — только вид (lk | board) и путь сайта без запроса: никаких персональных данных.
     Из кабинета (/account/…, /messages/, /business/…) → «← В кабинет» (туда же, где был); с доски/главной/выдачи → «← На доску объявлений»;
     иначе → «← Доска объявлений ВикСейл» на главную. Гость — всегда на главную; вход общий для всего сайта (одна учётная запись).
     Блеск — один мягкий отблеск при загрузке и при прокрутке вверх (не чаще раза в 30 с); в корзине и оформлении — сдержанно, без блеска;
     «уменьшить движение» — без блеска. Огонёк при наведении — ядра (a[href]), свой ::after не занимаем. */
  var BK = 'vss_from', BK_AR = '<svg class="vss-back__ar" viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>';
  function bkGet() { try { return JSON.parse(sessionStorage.getItem(BK) || 'null'); } catch (e) { return null; } }
  function bkSet(v) { try { sessionStorage.setItem(BK, JSON.stringify(v)); } catch (e) {} }
  function bkPath(p) { p = String(p || ''); return /^\/[A-Za-z0-9\/._-]{0,160}$/.test(p) && p.indexOf('//') < 0 && p.indexOf('..') < 0 ? p : ''; }
  function bkKind(p) {
    if (!p || p.indexOf(CFG.base) === 0 || p.indexOf(CFG.acc) === 0 || /^\/(login|register|signin|signup|logout|account\/(login|logout|register))/.test(p)) return '';
    return /^\/(account|messages|business)(\/|$)/.test(p) ? 'lk' : 'board';
  }
  function bkDetect() {
    var f = '', ref = window.VSS_REF_PATH, p, k;
    try { f = new URLSearchParams(location.search).get('from') || ''; } catch (e) {}
    if (!f) f = parse().q.from || '';
    if (f === 'lk' || f === 'board') { bkSet({ k: f, u: f === 'lk' ? '/account/' : '/' }); return; }
    if (typeof ref !== 'string') { ref = ''; try { if (document.referrer) { var a = new URL(document.referrer); if (a.origin === location.origin) ref = a.pathname; } } catch (e) {} }
    p = bkPath(ref); k = bkKind(p); if (k) bkSet({ k: k, u: p });
  }
  function bkState() {
    var s = bkGet() || {}, k = s.k, u = bkPath(s.u), guest = S.meKnown && !S.me.auth;
    if (k === 'lk' && guest) k = '';
    if (k === 'lk') return { k: k, u: bkKind(u) === 'lk' ? u : '/account/', l: 'В кабинет', s: 'В кабинет', a: 'Вернуться в личный кабинет ВикСейл' };
    if (k === 'board') return { k: k, u: !guest && bkKind(u) === 'board' ? u : '/', l: 'На доску объявлений', s: 'На доску', a: 'Вернуться на доску объявлений ВикСейл' };
    return { k: '', u: '/', l: 'Доска объявлений ВикСейл', s: 'На доску', a: 'Перейти на доску объявлений ВикСейл' };
  }
  function backA(w) {
    var st = bkState();
    return '<a class="vss-back vss-back--' + w + (w === 'bar' ? ' vss-board' : '') + '" href="' + E(st.u) + '" data-board aria-label="' + E(st.a) + '">' + BK_AR +
      '<span class="vss-back__l">' + E(st.l) + '</span><span class="vss-back__s" aria-hidden="true">' + E(st.s) + '</span></a>';
  }
  function paintBack() {
    var st = bkState(), quiet = S.view === 'cart';
    root.querySelectorAll('.vss-back').forEach(function (el) {
      el.setAttribute('href', st.u); el.setAttribute('aria-label', st.a); el.classList.toggle('is-quiet', quiet);
      var l = el.querySelector('.vss-back__l'), s = el.querySelector('.vss-back__s');
      if (l && l.textContent !== st.l) l.textContent = st.l; if (s && s.textContent !== st.s) s.textContent = st.s;
    });
    if (quiet) root.querySelectorAll('.vss-back.is-glint').forEach(function (el) { el.classList.remove('is-glint'); });
  }
  var glT = 0;
  function bkVisible() { return [].filter.call(root.querySelectorAll('.vss-back'), function (x) { return x.offsetParent !== null || getComputedStyle(x).position === 'fixed'; })[0] || null; }
  function glint() {
    if (S.view === 'cart' || Date.now() - glT < 30000) return;
    if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    var el = bkVisible(); if (!el) return;
    glT = Date.now(); el.classList.remove('is-glint'); void el.offsetWidth; el.classList.add('is-glint');
  }
  root.addEventListener('animationend', function (e) { if (e.animationName === 'vss-glint' && e.target.classList) e.target.classList.remove('is-glint'); });
  (function () {
    var peak = 0, tk = 0;
    window.addEventListener('scroll', function () {
      if (tk) return;
      tk = requestAnimationFrame(function () {
        tk = 0; var y = window.pageYOffset || 0, el = bkVisible(); if (y > peak) peak = y;
        if (peak < 600 || !el) return;
        if (el.classList.contains('vss-back--bar') ? y < 60 : peak - y > 160) { peak = y; glint(); }
      });
    }, { passive: true });
  })();

  /* поиск: подсказки (разделы и запросы), история — только в этом браузере */
  var sugT = 0;
  function bindSearch() {
    var f = root.querySelector('[data-search]');
    f.addEventListener('submit', function (e) { e.preventDefault(); var v = searchIn.value.trim().slice(0, 100); if (!v) { searchIn.focus(); toast('Введите, что ищете'); return; } hist(v); sugBox.hidden = true; go(CFG.base + 'search/' + qs({ q: v })); });
    searchIn.addEventListener('input', function () { clearTimeout(sugT); sugT = setTimeout(suggest, 180); });
    searchIn.addEventListener('focus', suggest);
    searchIn.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { sugBox.hidden = true; return; }
      if (e.key === 'ArrowDown' && !sugBox.hidden) { var b = sugBox.querySelector('button'); if (b) { e.preventDefault(); b.focus(); } }
    });
    sugBox.addEventListener('keydown', function (e) {
      var bs = [].slice.call(sugBox.querySelectorAll('button')), i = bs.indexOf(document.activeElement);
      if (e.key === 'ArrowDown' && i < bs.length - 1) { e.preventDefault(); bs[i + 1].focus(); }
      if (e.key === 'ArrowUp') { e.preventDefault(); if (i > 0) bs[i - 1].focus(); else searchIn.focus(); }
      if (e.key === 'Escape') { sugBox.hidden = true; searchIn.focus(); }
    });
    sugBox.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return; sugBox.hidden = true;
      if (b.hasAttribute('data-clear')) { jset(K.hist, []); toast('История поиска очищена'); return; }
      var s = b.getAttribute('data-sec'); if (s) { go(CFG.base + 'c/' + s + '/'); return; }
      var q = b.getAttribute('data-q'); searchIn.value = q; hist(q); go(CFG.base + 'search/' + qs({ q: q }));
    });
    document.addEventListener('click', function (e) { if (!e.target.closest('[data-search]')) sugBox.hidden = true; });
  }
  function hist(v) { var h = jget(K.hist, []).filter(function (x) { return x !== v; }); h.unshift(v); jset(K.hist, h.slice(0, 8)); }
  function suggest() {
    var v = searchIn.value.trim();
    if (!v) {
      var h = jget(K.hist, []); if (!h.length) { sugBox.hidden = true; return; }
      sugBox.innerHTML = '<div class="vss-sug__h">Вы искали</div>' + h.map(function (x) { return '<button type="button" role="option" data-q="' + E(x) + '">' + IC('clock') + E(x) + '</button>'; }).join('') + '<button type="button" data-clear>' + IC('x') + 'Очистить историю</button>';
      sugBox.hidden = false; return;
    }
    get('suggest', { q: v.slice(0, 100) }).then(function (r) {
      if (!r.ok || searchIn.value.trim() !== v) return;
      var it = r.data.items || [];
      sugBox.innerHTML = it.length ? it.map(function (x) {
        return x.s ? '<button type="button" role="option" data-sec="' + E(x.s) + '">' + IC('list') + E(x.t) + '<small>раздел</small></button>'
          : '<button type="button" role="option" data-q="' + E(x.t) + '">' + IC('search') + E(x.t) + '</button>';
      }).join('') : '<div class="vss-sug__h">Нажмите «Найти» — поищем по всем товарам</div>';
      sugBox.hidden = false;
    });
  }

  /* каталог-панель: разделы слева, подразделы колонками справа; телефон — по шагам */
  var catEl = null;
  function catalog() {
    if (catEl) { closeCatalog(); return; }
    loadTree().then(function (tree) {
      catEl = document.createElement('div'); catEl.className = 'vss-cat vsl'; catEl.setAttribute('role', 'dialog'); catEl.setAttribute('aria-modal', 'true'); catEl.setAttribute('aria-label', 'Каталог магазина');
      catEl.innerHTML = '<div class="vss-cat__box"><div class="vss-cat__l">' + tree.map(function (s, i) {
        return '<button type="button" data-i="' + i + '" aria-current="' + (i === 0) + '"><span class="vss-cat__ic">' + IC(s.ic || 'tag') + '</span>' + E(s.t) + '</button>';
      }).join('') + '</div><div class="vss-cat__r" data-r></div></div>';
      document.body.appendChild(catEl);
      var paint = function (i) {
        var s = tree[i]; catEl.querySelectorAll('.vss-cat__l button').forEach(function (b) { b.setAttribute('aria-current', String(+b.getAttribute('data-i') === i)); });
        catEl.querySelector('[data-r]').innerHTML = '<div class="vss-cat__top"><button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--sm vss-cat__back" data-back>← Все разделы</button>' +
          a(CFG.base + 'c/' + s.s + '/', 'Все товары раздела «' + E(s.t) + '» →', 'vsl-link') + '<button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--ic" data-close aria-label="Закрыть каталог">' + IC('x') + '</button></div>' +
          '<div class="vss-cat__cols">' + (s.c || []).map(function (g) {
            return '<div class="vss-cat__g">' + a(CFG.base + 'c/' + g.s + '/', E(g.t)) + (g.c || []).slice(0, 12).map(function (x) { return a(CFG.base + 'c/' + x.s + '/', E(x.t)); }).join('') +
              ((g.c || []).length > 12 ? a(CFG.base + 'c/' + g.s + '/', 'Ещё ' + ((g.c.length - 12)) + ' →') : '') + '</div>';
          }).join('') + '</div>';
      };
      paint(0);
      catEl.addEventListener('mouseover', function (e) { var b = e.target.closest('.vss-cat__l button'); if (b && isFine()) paint(+b.getAttribute('data-i')); });
      catEl.addEventListener('click', function (e) {
        if (e.target === catEl || e.target.closest('[data-close]')) { closeCatalog(); return; }
        if (e.target.closest('[data-back]')) { catEl.classList.remove('is-sub'); return; }
        var b = e.target.closest('.vss-cat__l button'); if (b) { paint(+b.getAttribute('data-i')); catEl.classList.add('is-sub'); var f = catEl.querySelector('[data-r] a'); if (f) f.focus(); }
      });
      catEl.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeCatalog(); });
      var f = catEl.querySelector('.vss-cat__l button'); if (f) f.focus();
    });
  }
  function closeCatalog() { if (catEl) { catEl.remove(); catEl = null; var b = root.querySelector('[data-act=catalog]'); if (b) b.focus(); } }
  function closeOverlays() { closeCatalog(); closeSheet(); V.closeDialog(); }
  function loadTree() {
    if (S.tree) return Promise.resolve(S.tree);
    return get('tree').then(function (r) { S.tree = r.ok ? (r.data.tree || []) : []; return S.tree; });
  }
  function findSec(slug) {
    var out = null;
    (function walk(list, path) { (list || []).forEach(function (n) { if (out) return; var p = path.concat([n]); if (n.s === slug) out = p; else walk(n.c, p); }); })(S.tree || [], []);
    return out;
  }

  /* ---------- карточка товара в ленте ---------- */
  function card(p, opt) {
    opt = opt || {};
    var imgs = (p.imgs || []).map(I).filter(Boolean).slice(0, 5), href = CFG.base + 'p/' + (p.slug ? p.slug + '-' : '') + p.id + '/';
    var inCart = S.cartQty && S.cartQty[p.id] ? S.cartQty[p.id] : 0, fav = !!S.fav[p.id];
    var badgesH = (p.disc ? '<span class="vss-badge vss-badge--disc">−' + E(p.disc) + ' %</span>' : '') + (p.stock > 0 ? '' : '<span class="vss-badge vss-badge--out">Нет в наличии</span>') +
      (p.ad ? '<span class="vss-badge vss-badge--ad">Реклама</span>' : '');
    var btn;
    if (!(p.stock > 0)) btn = '<button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--sm" data-act="notify" data-id="' + E(p.id) + '">' + IC('bell') + 'Сообщить о поступлении</button>';
    else if (p.variants_n > 1) btn = '<a class="vsl-btn vsl-btn--sm" href="' + E(link(href)) + '" data-nav>Выбрать ' + E(p.axis_t || 'вариант') + '</a>';
    else if (inCart) btn = stepper(p.id, inCart, p.stock);
    else btn = '<button type="button" class="vsl-btn vsl-btn--sm" data-act="add" data-id="' + E(p.id) + '">' + IC('box') + 'В корзину</button>';
    return '<article class="vss-card" data-pc="' + E(p.id) + '">' +
      '<a class="vss-card__ph vsl-scrub" href="' + E(link(href)) + '" data-nav data-imgs="' + E(JSON.stringify(imgs)) + '" aria-label="' + E(p.title) + '">' +
      '<img src="' + E(imgs[0] || '') + '" alt="" loading="' + (opt.eager ? 'eager' : 'lazy') + '" width="300" height="400">' +
      (imgs.length > 1 ? '<span class="vsl-scrub__d">' + imgs.map(function (x, i) { return '<i' + (i ? '' : ' class="on"') + '></i>'; }).join('') + '</span>' : '') +
      '<span class="vss-card__b">' + badgesH + '</span></a>' +
      '<button type="button" class="vss-fav" data-act="fav" data-id="' + E(p.id) + '" aria-pressed="' + fav + '" aria-label="' + (fav ? 'Убрать из избранного' : 'В избранное') + '">' + IC('heart') + '</button>' +
      '<div class="vss-price"><b>' + rub(p.price) + '</b>' + (p.old ? '<s>' + rub(p.old) + '</s>' : '') + '</div>' +
      (p.brand_t ? '<span class="vss-card__bd">' + E(p.brand_t) + '</span>' : '') +
      '<a class="vss-card__t" href="' + E(link(href)) + '" data-nav>' + E(p.title) + '</a>' +
      '<div class="vss-card__m">' + (p.reviews_n ? '<span class="vss-rate">' + IC('star') + E(String(p.rating).replace('.', ',')) + ' · ' + V.num(p.reviews_n) + ' ' + V.pl(p.reviews_n, 'оценка', 'оценки', 'оценок') + '</span>' : '<span>Пока без оценок</span>') +
      '<span>' + E(p.seller_name || '') + '</span></div>' +
      (p.ad ? '<div class="vss-ad">Реклама · ' + E(p.ad.adv || '') + ' · erid ' + E(p.ad.erid || '') + ' ' + V.q('vss_ad') + '</div>' : (p.dlv ? '<div class="vss-dlv">' + E(p.dlv) + '</div>' : '')) +
      btn + '</article>';
  }
  function stepper(id, q, max, sm) {
    return '<div class="vss-step' + (sm ? ' vss-step--sm' : '') + '" data-step="' + E(id) + '"><button type="button" data-act="dec" data-id="' + E(id) + '" aria-label="Меньше">−</button>' +
      '<span aria-live="polite">' + E(q) + ' шт</span><button type="button" data-act="inc" data-id="' + E(id) + '" data-max="' + E(max || 99) + '" aria-label="Больше">+</button></div>';
  }
  function grid(items, cls, eager) { return '<div class="vss-grid ' + (cls || '') + '">' + items.map(function (p, i) { return card(p, { eager: eager && i < 4 }); }).join('') + '</div>'; }
  function skel(n) { var s = ''; for (var i = 0; i < (n || 8); i++) s += '<div class="vss-card vss-card--sk" aria-hidden="true"><div class="vss-card__ph vsl-skel"></div><div class="vsl-skel vss-sk__b"></div></div>'; return '<div class="vss-grid">' + s + '</div>'; }

  /* ---------- корзина: гость — в браузере, вошедший — на сервере ---------- */
  function localCart() { var c = jget(K.cart, {}); return c && typeof c === 'object' ? c : {}; }
  function refreshCart() {
    if (!S.me.auth) { var c = localCart(); S.cartQty = {}; S.cartN = 0; Object.keys(c).forEach(function (k) { var q = +c[k] || 0; if (q > 0) { S.cartQty[k] = q; S.cartN += q; } }); badges(); return Promise.resolve(); }
    return get('cart-count').then(function (r) { if (r.ok) { S.cartQty = r.data.qty || {}; S.cartN = r.data.n || 0; badges(); } });
  }
  function setQty(id, q, btn) {
    q = Math.max(0, Math.min(999, q | 0));
    if (!S.me.auth) {
      var c = localCart(); if (q) c[id] = q; else delete c[id]; jset(K.cart, c); sync('cart');
      return refreshCart().then(function () { paintStep(id); return true; });
    }
    busy(btn, true);
    return post('cart-set', { pid: id, qty: q }).then(function (r) {
      busy(btn, false);
      if (!r.ok) { ask(r, { STOCK: 'Столько нет в наличии', NOT_FOUND: 'Товар больше не продаётся' }); return false; }
      if (r.data.qty !== q && q) toast('В наличии только ' + r.data.qty + ' шт');
      sync('cart'); return refreshCart().then(function () { paintStep(id); return true; });
    });
  }
  function paintStep(id) {
    root.querySelectorAll('[data-pc="' + id + '"]').forEach(function (c) {
      var q = S.cartQty[id] || 0, st = c.querySelector('[data-step]'), add = c.querySelector('[data-act=add]');
      if (q && add) add.outerHTML = stepper(id, q, 99);
      else if (q && st) st.querySelector('span').textContent = q + ' шт';
      else if (!q && st) st.outerHTML = '<button type="button" class="vsl-btn vsl-btn--sm" data-act="add" data-id="' + E(id) + '">' + IC('box') + 'В корзину</button>';
    });
  }
  function mergeGuestCart() {
    var c = localCart(), items = Object.keys(c).map(function (k) { return { pid: pid(k), qty: +c[k] || 0 }; }).filter(function (x) { return x.pid && x.qty > 0; });
    var f = jget(K.fav, []).map(pid).filter(Boolean);
    if (!items.length && !f.length) return Promise.resolve();
    return post('cart-merge', { items: items.slice(0, 100), fav: f.slice(0, 200) }).then(function (r) {
      if (r.ok) { jset(K.cart, {}); jset(K.fav, []); if (items.length) toast('Корзина объединена: товары из этого браузера добавлены в вашу корзину'); sync('cart'); sync('fav'); }
    });
  }

  /* избранное */
  function loadFav() {
    if (!S.me.auth) { S.fav = {}; jget(K.fav, []).forEach(function (x) { S.fav[x] = 1; }); badges(); return Promise.resolve(); }
    return get('fav-ids').then(function (r) { S.fav = {}; if (r.ok) (r.data.ids || []).forEach(function (x) { S.fav[x] = 1; }); badges(); });
  }
  function toggleFav(id, btn) {
    var on = !S.fav[id];
    var done = function () { if (on) S.fav[id] = 1; else delete S.fav[id]; sync('fav'); badges(); paintFav(id); toast(on ? 'Добавлено в избранное' : 'Убрано из избранного'); };
    if (!S.me.auth) { var l = jget(K.fav, []).filter(function (x) { return x !== id; }); if (on) l.unshift(id); jset(K.fav, l.slice(0, 200)); done(); return; }
    busy(btn, true);
    post('fav-toggle', { pid: id, on: on }).then(function (r) { busy(btn, false); if (!r.ok) { ask(r); return; } done(); });
  }
  function paintFav(id) {
    root.querySelectorAll('[data-act=fav][data-id="' + id + '"]').forEach(function (b) { var on = !!S.fav[id]; b.setAttribute('aria-pressed', String(on)); b.setAttribute('aria-label', on ? 'Убрать из избранного' : 'В избранное'); });
  }
  /* синхронизация между вкладками браузера */
  function onSync(kind) {
    if (kind === 'cart') refreshCart().then(function () { if (S.view === 'cart') render(); else Object.keys(S.cartQty || {}).forEach(paintStep); });
    if (kind === 'fav') loadFav().then(function () { Object.keys(S.fav).forEach(paintFav); if (S.view === 'acc') render(); });
    if (kind === 'auth') boot(true);
  }
  if (bc) bc.onmessage = function (e) { if (e && e.data && e.data.t) onSync(e.data.t); };
  window.addEventListener('storage', function (e) { if (e.key === K.cart) onSync('cart'); if (e.key === K.fav) onSync('fav'); });

  /* ---------- общий обработчик кнопок ---------- */
  root.addEventListener('click', function (e) {
    var b = e.target.closest('[data-act]'); if (!b || !root.contains(b)) return;
    var act = b.getAttribute('data-act'), id = pid(b.getAttribute('data-id'));
    if (b.tagName === 'A') e.preventDefault();
    switch (act) {
      case 'catalog': catalog(); break;
      case 'city': cityDlg(); break;
      case 'seller': becomeSeller(); break;
      case 'fav': toggleFav(id, b); break;
      case 'add': setQty(id, (S.cartQty[id] || 0) + 1, b).then(function (ok) { if (ok) toast('Товар в корзине'); }); break;
      case 'inc': if ((S.cartQty[id] || 0) >= +b.getAttribute('data-max')) { toast('Больше нет в наличии'); break; } setQty(id, (S.cartQty[id] || 0) + 1, b); break;
      case 'dec': setQty(id, (S.cartQty[id] || 0) - 1, b); break;
      case 'notify': needAuth('Чтобы сообщить о поступлении, войдите', function () { post('notify-stock', { pid: id }).then(function (r) { if (r.ok) toast('Сообщим в уведомлениях, когда товар появится'); else ask(r); }); }); break;
      case 'more': loadMore(b); break;
      case 'filters': filtersSheet(); break;
      case 'chip': chipToggle(b); break;
      case 'dense': S.dense = !S.dense; V.store('vss_dense', S.dense ? '1' : '0'); root.querySelectorAll('.vss-grid').forEach(function (g) { g.classList.toggle('is-dense', S.dense); }); b.setAttribute('aria-pressed', String(!!S.dense)); break;
      default: if (ACT[act]) ACT[act](b, id, e);
    }
  });
  root.addEventListener('change', function (e) {
    var t = e.target;
    if (t.matches('[data-sort]')) { S.listQ.sort = t.value; go(listUrl(S.listQ), true); }
    if (CHG[t.getAttribute('data-chg')]) CHG[t.getAttribute('data-chg')](t, e);
  });
  var ACT = {}, CHG = {};

  function needAuth(why, then) {
    if (S.me.auth) { then(); return; }
    var back = '/login?back=' + encodeURIComponent((location.pathname + location.search).slice(0, 300));
    V.dialog('Войдите в ВикСейл', E(why) + '. После входа вы вернётесь сюда, корзина и избранное сохранятся.', '',
      '<a class="vsl-btn vsl-btn--main" data-go href="' + E(back) + '" data-login>Войти или зарегистрироваться</a><button type="button" class="vsl-btn vsl-btn--ghost" data-dlg-x>Не сейчас</button>');
    var d = document.getElementById('vslDlg'), l = d && d.querySelector('[data-login]');
    if (l && window.VSS_DEMO_LOGIN) l.addEventListener('click', function (ev) { ev.preventDefault(); V.closeDialog(); window.VSS_DEMO_LOGIN(then); });
  }
  function becomeSeller() {
    var to = S.me.seller_url || '/account/register.php?kind=business';
    V.dialog('Продавать в магазине ВикСейл', 'Продавать в магазине могут только проверенные ИП, самозанятые и организации (ООО, АО). Покупать может любой.',
      '<ol class="vsl-sub" style="padding-left:18px;line-height:1.6"><li>Оформите бизнес-профиль: форма, название и ИНН — сверим с данными ФНС.</li><li>Заполните компанию в бизнес-кабинете и добавьте товары — вручную или файлом.</li><li>Товары пройдут обычную проверку и появятся в магазине и на вашей витрине.</li></ol>' +
      '<p class="vsl-sub">Условия — в <a class="vsl-link" href="/pages/shop-seller-offer/">Оферте для продавцов магазина</a>. Продажи в магазине без комиссии, пока ВикСейл не принимает оплату за товары.</p>',
      '<a class="vsl-btn vsl-btn--main" data-go href="' + E(U(to) || '/account/register.php?kind=business') + '">' + (S.me.is_business ? 'Открыть бизнес-кабинет' : 'Оформить бизнес-профиль') + '</a><button type="button" class="vsl-btn vsl-btn--ghost" data-dlg-x>Позже</button>');
  }
  function cityDlg() {
    var cur = jget(K.city, 'Красноярск'), list = ['Красноярск', 'Норильск', 'Ачинск', 'Канск', 'Новосибирск', 'Москва', 'Санкт-Петербург'];
    V.dialog('Город доставки', 'Сроки и способы доставки зависят от города. Точный адрес выберете при оформлении.',
      '<div class="vsl-opts">' + list.map(function (c) { return '<label class="vsl-opt' + (c === cur ? ' is-on' : '') + '"><input type="radio" name="vssCity" value="' + E(c) + '"' + (c === cur ? ' checked' : '') + '> ' + E(c) + '</label>'; }).join('') + '</div>',
      '<button type="button" class="vsl-btn vsl-btn--main" data-go data-city-ok>Выбрать</button>' + V.CANCEL);
    var d = document.getElementById('vslDlg');
    d.querySelector('[data-city-ok]').addEventListener('click', function () {
      var c = d.querySelector('input:checked'); if (!c) return; jset(K.city, c.value); root.querySelector('[data-city]').textContent = c.value; V.closeDialog(); toast('Город доставки: ' + c.value); render();
    });
  }

  /* ---------- ГЛАВНАЯ МАГАЗИНА ---------- */
  /* 17.10: приветственная полоса, разделы плитками со своими иконками (SIC — по коду раздела, иначе ic из дерева), «Подборки» — быстрые фильтры */
  var SIC={"remont-i-stroyka":"<path d=\"M4 20l9-9\"/><path d=\"M12 5l3-2 6 6-2 3-3-1-3 3-3-3 3-3z\"/>","elektronika":"<rect x=\"7\" y=\"3\" width=\"10\" height=\"18\" rx=\"2\"/><path d=\"M11 18h2\"/>","tovary-dlya-doma":"<path d=\"M4 11 12 4l8 7v9H4z\"/><path d=\"M10 20v-5h4v5\"/>","bytovaya-tekhnika":"<rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"2\"/><circle cx=\"12\" cy=\"13\" r=\"4\"/><path d=\"M8 6h2\"/>","mebel":"<path d=\"M5 11V8a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v3\"/><path d=\"M3 12a2 2 0 0 1 4 0v2h10v-2a2 2 0 0 1 4 0v5H3z\"/><path d=\"M5 17v2M19 17v2\"/>","sad-i-dacha":"<path d=\"M12 21v-9\"/><path d=\"M12 12c0-4 3-7 7-7 0 4-3 7-7 7Z\"/><path d=\"M12 14c0-3-2-5-6-5 0 3 2 5 6 5Z\"/>","zhenskaya-odezhda":"<path d=\"M9 3h6l-1 5 4 13H6l4-13z\"/>","muzhskaya-odezhda":"<path d=\"M8 4 4 7l2 4 2-1v10h8V10l2 1 2-4-4-3-2 2h-4z\"/>","obuv":"<path d=\"M3 17v-7l5 1 3 3 7 1a3 3 0 0 1 3 3v1H3z\"/><path d=\"M8 11v3\"/>","detskie-tovary":"<path d=\"M9 8h6v11a2 2 0 0 1-2 2h-2a2 2 0 0 1-2-2z\"/><path d=\"M10 8V6a2 2 0 0 1 4 0v2\"/><path d=\"M9 12h3M9 15h3\"/>","vse-dlya-shkoly":"<path d=\"M6 9a6 6 0 0 1 12 0v11H6z\"/><path d=\"M9 4h6\"/><path d=\"M9 14h6v3H9z\"/>","krasota-i-ukhod":"<path d=\"M10 3h4v4h-4z\"/><path d=\"M8 7h8v14H8z\"/><path d=\"M8 12h8\"/>","aksessuary":"<circle cx=\"7\" cy=\"14\" r=\"3.5\"/><circle cx=\"17\" cy=\"14\" r=\"3.5\"/><path d=\"M10.5 14h3M3.5 14 5 8M20.5 14 19 8\"/>","igrushki":"<rect x=\"4\" y=\"12\" width=\"7\" height=\"7\" rx=\"1\"/><rect x=\"13\" y=\"12\" width=\"7\" height=\"7\" rx=\"1\"/><rect x=\"8.5\" y=\"4\" width=\"7\" height=\"7\" rx=\"1\"/>","produkty-pitaniya":"<path d=\"M12 7c-2-1.5-7-1-7 4 0 4 3 9 5 9 1 0 1.5-.5 2-.5s1 .5 2 .5c2 0 5-5 5-9 0-5-5-5.5-7-4Z\"/><path d=\"M12 7c0-2 1-3.5 3-4\"/>","tovary-dlya-zhivotnykh":"<circle cx=\"6.5\" cy=\"10\" r=\"1.8\"/><circle cx=\"17.5\" cy=\"10\" r=\"1.8\"/><circle cx=\"9.5\" cy=\"5.5\" r=\"1.8\"/><circle cx=\"14.5\" cy=\"5.5\" r=\"1.8\"/><path d=\"M12 12c-3 0-5 3.5-5 5.5S9 20 12 19s5 .5 5-1.5-2-5.5-5-5.5Z\"/>","sport-i-otdykh":"<path d=\"M6 7v10M18 7v10M3 10v4M21 10v4M6 12h12\"/>","avtotovary":"<path d=\"M5 16v-4l2-5h10l2 5v4\"/><path d=\"M3 16h18v2H3z\"/><circle cx=\"7.5\" cy=\"13\" r=\"1\"/><circle cx=\"16.5\" cy=\"13\" r=\"1\"/>","knigi":"<path d=\"M4 19V5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z\"/><path d=\"M8 7h7\"/>","ukrasheniya":"<path d=\"M6 4h12l3 5-9 11L3 9z\"/><path d=\"M3 9h18M9 4l3 16M15 4l-3 16\"/>","zdorove-i-medtekhnika":"<path d=\"M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.5-7 10-7 10Z\"/><path d=\"M12 9v5M9.5 11.5h5\"/>","tovary-dlya-osobykh-potrebnostey":"<circle cx=\"12\" cy=\"4.5\" r=\"1.5\"/><path d=\"M12 7v6h4l2 5\"/><path d=\"M8.5 10.5a5 5 0 1 0 6.5 7\"/>","kantstovary":"<path d=\"M4 20l1-5L16 4l4 4L9 19z\"/><path d=\"M13 7l4 4\"/>"};function secIc(s){var p=Object.prototype.hasOwnProperty.call(SIC,s.s)?SIC[s.s]:'';return p?'<svg viewBox="0 0 24 24" aria-hidden="true">'+p+'</svg>':IC(s.ic||'tag');}var PICKS=[['disc','Со скидкой','Цена ниже, чем была','tag'],['fast','Доставка завтра','Привезут или заберёте завтра','truck'],['rate','Оценка 4 и выше','Хвалят покупатели','star'],['new','Новинки','Только что добавили','gift']];function homeTop(){return'<section class="vss-hello" aria-labelledby="vssHelloH"><div class="vss-hello__t"><h1 class="vss-hello__h" id="vssHelloH">Интернет-магазин ВикСейл</h1><p>Новые товары от проверенных продавцов — ИП, самозанятых и компаний</p></div>'+'<ul class="vss-hello__pts"><li>'+IC('truck')+'Доставка и самовывоз</li><li>'+IC('shield')+'Продавцы проверены по ФНС</li><li>'+IC('check')+'Возврат по закону</li>'+'<li class="vss-hello__pay">'+IC('wallet')+'<span><span class="vs-soon">Оплата через ВикСейл — скоро</span><small>Сейчас — продавцу при получении или по его счёту</small></span></li></ul></section>'+'<div class="vss-ctiles" data-cats role="list" aria-label="Разделы магазина"></div>'+'<section class="vss-sec" aria-labelledby="vssPicksH"><div class="vss-sec__h"><h2 class="vsl-h2" id="vssPicksH">Подборки</h2></div><div class="vss-picks">'+PICKS.map(function(x){var q={};if(x[0]==='new')q.sort='new';else q[x[0]]=1;return a(listUrl(q),'<span class="vss-pick__ic">'+IC(x[3])+'</span><span class="vss-pick__t"><b>'+x[1]+'</b><small>'+x[2]+'</small></span>','vss-pick');}).join('')+'</div></section>';}
  /* CLS 18.10: «Вы недавно смотрели» — место под раздел сразу (скелетон того же размера), иначе раздел вставал над лентой и толкал её вниз */
  function seenSk() { var n = Math.min(jget(K.seen, []).length, 5); return n ? '<section class="vss-sec"><div class="vss-sec__h"><h2 class="vsl-h2">Вы недавно смотрели</h2><button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--sm" data-act="seenClear">Очистить</button></div>' + skel(n).replace('class="vss-grid"', 'class="vss-grid vss-grid--home"') + '</section>' : ''; }
  function vHome() {
    main.innerHTML = homeTop() + '<div data-seen>' + seenSk() + '</div>' +
      '<section class="vss-sec"><div class="vss-sec__h"><h2 class="vsl-h2">Рекомендуем ' + V.q('vss_rank', 'Как подобраны товары') + '</h2></div><div data-feed>' + skel(10) + '</div><div class="vss-more" data-more-wrap></div></section>';
    loadTree().then(function (t) {
      root.querySelector('[data-cats]').innerHTML=t.map(function(s){return a(CFG.base+'c/'+s.s+'/','<span class="vss-ctile__ic">'+secIc(s)+'</span><span class="vss-ctile__t">'+E(s.t)+'</span>','vss-ctile',' role="listitem"');}).join('');
    });
    var seen = jget(K.seen, []).slice(0, 10);
    var feed = { page: 1 };
    S.listQ = { home: 1, page: 1 };
    get('home', { city: jget(K.city, '') }).then(function (r) {
      if (!r.ok) { root.querySelector('[data-seen]').innerHTML = ''; root.querySelector('[data-feed]').innerHTML = errBox(r); return; }
      var d = r.data;
      root.querySelector('[data-feed]').innerHTML = grid(d.items || [], 'vss-grid--home', true);
      S.listQ.pages = d.pages || 1; moreBtn();
      if (seen.length) get('cards', { ids: seen.join(',') }).then(function (x) {
        if (!(x.ok && (x.data.items || []).length)) { root.querySelector('[data-seen]').innerHTML = ''; return; }
        root.querySelector('[data-seen]').innerHTML = '<section class="vss-sec"><div class="vss-sec__h"><h2 class="vsl-h2">Вы недавно смотрели</h2><button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--sm" data-act="seenClear">Очистить</button></div>' + grid(x.data.items.slice(0, 5), 'vss-grid--home') + '</section>';
      });
      observeMore();
    });
  }
  ACT.seenClear = function () { jset(K.seen, []); var s = root.querySelector('[data-seen]'); if (s) s.innerHTML = ''; toast('Список просмотренных очищен'); };
  function errBox(r) { return '<div class="vsl-empty"><b>Не получилось загрузить</b><span>' + E(V.msg(r)) + '</span><button type="button" class="vsl-btn" data-act="reload">Обновить</button></div>'; }
  ACT.reload = function () { render(); };
  function moreBtn() {
    var w = root.querySelector('[data-more-wrap]'); if (!w) return;
    w.innerHTML = S.listQ.page < (S.listQ.pages || 1) ? '<button type="button" class="vsl-btn" data-act="more">Показать ещё</button>' : '';
  }
  var io = null;
  function observeMore() {
    if (io) io.disconnect(); if (!('IntersectionObserver' in window)) return;
    io = new IntersectionObserver(function (en) { en.forEach(function (x) { if (x.isIntersecting) { var b = root.querySelector('[data-act=more]'); if (b && !b.classList.contains('is-busy')) loadMore(b); } }); }, { rootMargin: '400px' });
    var w = root.querySelector('[data-more-wrap]'); if (w) io.observe(w);
  }
  function loadMore(b) {
    var q = S.listQ; if (!q || q.page >= (q.pages || 1)) return;
    busy(b, true); q.page++;
    var req = q.home ? get('home', { page: q.page, city: jget(K.city, '') }) : get('list', listParams(q));
    req.then(function (r) {
      busy(b, false); if (!r.ok) { q.page--; ask(r); return; }
      var g = root.querySelector('[data-feed] .vss-grid'); if (g) g.insertAdjacentHTML('beforeend', (r.data.items || []).map(function (p) { return card(p); }).join(''));
      q.pages = r.data.pages || q.pages; moreBtn();
    });
  }

  /* ---------- ВЫДАЧА КАТЕГОРИИ / ПОИСКА ---------- */
  var SORTS = [['', 'По умолчанию'], ['price_asc', 'Сначала дешевле'], ['price_desc', 'Сначала дороже'], ['rating', 'По оценкам покупателей'], ['new', 'Новинки'], ['disc', 'С большей скидкой']];
  var QUICK = [['stock', 'В наличии'], ['disc', 'Со скидкой'], ['fast', 'Доставка завтра'], ['rate', 'Оценка 4 и выше']];
  function listParams(q) {
    var o = { sec: q.sec || '', q: q.q || '', sort: q.sort || '', page: q.page || 1, pmin: q.pmin || '', pmax: q.pmax || '', city: jget(K.city, '') };
    QUICK.forEach(function (x) { if (q[x[0]]) o[x[0]] = 1; });
    ['seller', 'color', 'size'].forEach(function (k) { if (q[k]) o[k] = q[k]; });
    if (q.brand) o.brand = q.brand;
    return o;
  }
  function listUrl(q) {
    var p = listParams(q); delete p.sec; delete p.page; delete p.city;
    return CFG.base + (q.sec ? 'c/' + q.sec + '/' : 'search/') + qs(p);
  }
  function vList(r) {
    var q = { sec: r.sec, q: r.q.q || '', sort: r.q.sort || '', page: 1, pmin: r.q.pmin || '', pmax: r.q.pmax || '' };
    QUICK.forEach(function (x) { if (r.q[x[0]] === '1') q[x[0]] = 1; }); ['seller', 'color', 'size'].forEach(function (k) { if (r.q[k]) q[k] = String(r.q[k]).slice(0, 120); });
    var bq = brandList(r.q.brand); if (bq.length) q.brand = bq.join(',');
    S.listQ = q; if (searchIn && q.q) searchIn.value = q.q;
    /* CLS 18.10: шапка выдачи (путь, заголовок, подразделы, фильтры) рисуется вместе с данными — до них только скелетон ленты */
    var shell = '<nav class="vss-crumbs" aria-label="Путь" data-crumbs></nav><div class="vsl-top"><h1 class="vsl-h1" data-title>Загружаем…</h1></div><div class="vss-chips" data-subs></div>' +
      '<div class="vss-tools"><div class="vss-chips" data-fchips style="margin:0"></div><div style="display:flex;gap:8px;align-items:center"><label class="vsl-sr" for="vssSort">Сортировка</label><select class="vsl-select" id="vssSort" data-sort>' +
      SORTS.map(function (s) { return '<option value="' + s[0] + '"' + (s[0] === q.sort ? ' selected' : '') + '>' + s[1] + '</option>'; }).join('') + '</select>' + V.q('vss_rank', 'Как сортируем') +
      '<button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--ic" data-act="dense" aria-pressed="' + !!S.dense + '" aria-label="Мелкая плитка">' + IC('grid') + '</button></div></div>' +
      '<div data-feed>' + skel(8) + '</div><div class="vss-more" data-more-wrap></div>';
    main.innerHTML = '<div class="vss-ld" aria-busy="true">' + skel(8) + '</div>';
    loadTree().then(function () {
      get('list', listParams(q)).then(function (x) {
        if (S.listQ !== q || S.view !== 'list') return;
        main.innerHTML = shell; pickSel(main.querySelector('[data-sort]'));
        if (!x.ok) { main.querySelector('[data-feed]').innerHTML = errBox(x); return; }
        var d = x.data; q.pages = d.pages || 1; S.facets = d.facets || {}; brandNames(S.facets);
        var path = q.sec ? (findSec(q.sec) || []) : [];
        main.querySelector('[data-crumbs]').innerHTML = a('/', 'Магазин') + path.map(function (n, i) { return ' / ' + (i < path.length - 1 ? a(CFG.base + 'c/' + n.s + '/', E(n.t)) : '<span>' + E(n.t) + '</span>'); }).join('') + (q.q ? ' / <span>Поиск</span>' : '');
        main.querySelector('[data-title]').innerHTML = E(q.q ? '«' + q.q + '»' : (path.length ? path[path.length - 1].t : 'Все товары')) + '<span class="vss-count">' + V.num(d.total) + ' ' + V.pl(d.total, 'товар', 'товара', 'товаров') + '</span>';
        var kids = path.length ? (path[path.length - 1].c || []) : [];
        main.querySelector('[data-subs]').innerHTML = kids.slice(0, 40).map(function (k) { return a(CFG.base + 'c/' + k.s + '/', E(k.t), 'vss-chip'); }).join('');
        paintFChips();
        main.querySelector('[data-feed]').innerHTML = d.items && d.items.length ? grid(d.items, S.dense ? 'is-dense' : '', true)
          : '<div class="vsl-empty"><b>Ничего не нашли</b><span>' + (hasFilters(q) ? 'Попробуйте убрать часть фильтров.' : 'В этом разделе пока нет товаров — продавцы добавляют их каждый день.') + '</span>' +
            (hasFilters(q) ? '<button type="button" class="vsl-btn" data-act="resetF">Сбросить фильтры</button>' : a('/', 'На главную магазина', 'vsl-btn')) + '</div>';
        moreBtn(); observeMore();
        document.title = (q.q ? 'Поиск «' + q.q + '»' : (path.length ? path[path.length - 1].t : 'Товары')) + ' — магазин ВикСейл';
      });
    });
  }
  /* помощник выбора ядра (VsPick, правка 18.10): сортировка — поле со списком; над списками «Продавец / Цвет / Размер» — строка «Найти…».
     Значения идут в фильтр как раньше (select.value / отмеченные флажки data-f). Ядра нет — всё остаётся обычным. */
  function pickSel(sel) { if (sel && window.VsPick) try { window.VsPick.enhance(sel); } catch (e) { } }
  function pickFind(grp, k, list, dn) {
    var P = window.VsPick, box = grp && grp.querySelector('.vss-checks'); if (!P || !box) return;
    var hb = grp.querySelector('b'), title = hb ? hb.textContent : '';
    var inp = document.createElement('input'); inp.type = 'text'; inp.className = 'vsl-input vss-find'; inp.placeholder = 'Найти: ' + title.toLowerCase();
    inp.setAttribute('aria-label', 'Найти в списке «' + title + '»'); inp.setAttribute('autocomplete', 'off'); box.parentNode.insertBefore(inp, box);
    var boxes = function () { return [].slice.call(box.querySelectorAll('input[data-f="' + k + '"]')); };
    var on = function () { return boxes().filter(function (c) { return c.checked; }).map(function (c) { return c.value; }); };
    var own = list.map(function (x) { return { id: String(x.v != null ? x.v : x.id), n: String(x.t || x.name || ''), cnt: typeof x.n === 'number' ? x.n : undefined, p: 2 }; }).filter(function (x) { return x.n; });
    P.attach(inp, { multi: true, value: on(), label: title, popular: 0,
      items: !dn ? own : function (cb) {   /* справочник ядра: синонимы для своих значений + остальные значения со счётчиком 0 */
        P.dict(dn, function (l) {
          var by = {}; own.forEach(function (o) { by[P.norm(o.n)] = o; });
          cb(own.concat(l.filter(function (x) { var o = by[P.norm(x.n)]; if (o) { o.syn = x.syn; return false; } return true; }).map(function (x) { return { id: String(x.n), n: String(x.n), syn: x.syn, cnt: 0 }; })));
        });
      },
      onChange: function (ids) {
        var have = {}; boxes().forEach(function (c) { have[c.value] = 1; c.checked = ids.indexOf(c.value) >= 0; });
        ids.forEach(function (id) { if (have[id]) return; var lb = document.createElement('label'), c = document.createElement('input'); lb.className = 'vsl-chk'; c.type = 'checkbox'; c.setAttribute('data-f', k); c.value = id; c.checked = true; lb.appendChild(c); lb.appendChild(document.createTextNode(' ' + id)); box.appendChild(lb); });
        box.dispatchEvent(new Event('change', { bubbles: true }));
      } });
    var sync = function () { if (inp.__vsPk) inp.__vsPk.set(on()); };
    box.addEventListener('change', function (e) { if (e.target !== box) sync(); }); inp.addEventListener('focus', sync);
  }
  function pickAll(s, f) { [['seller', 'sellers', ''], ['color', 'colors', 'colors'], ['size', 'sizes', '']].forEach(function (x) { var c = s.querySelector('[data-f=' + x[0] + ']'); if (c && f[x[1]] && f[x[1]].length) pickFind(c.closest('.vss-fgrp'), x[0], f[x[1]], x[2]); }); }
  /* бренд товара (правка 18.10): фильтр «Бренд» — множественный выбор с помощником ядра VsPick (byCount: сначала бренды с товарами по убыванию,
     затем серым «0» — «Товаров пока нет»); бренды подходящей разделу группы (facets.brand_hint: справочники d, группы k) — первыми.
     Значение — ?brand=код[,код] (до 20 кодов, формат как у справочника). Ядра нет — остаются флажки с самыми частыми брендами. */
  var BRAND_RE = /^[a-z0-9_-]{1,60}$/;
  function brandList(v) { return String(v || '').split(',').filter(function (x) { return BRAND_RE.test(x); }).slice(0, 20); }
  function brandNames(f) { S.bn = S.bn || {}; ((f && f.brands) || []).forEach(function (x) { if (x && BRAND_RE.test(x.id)) S.bn[x.id] = String(x.name || x.id); }); }
  function brandItems(hint, cb) {   // справочники из hint.d (подходящие первыми), внутри — бренды групп hint.k первыми (по популярности), остальные — по алфавиту
    var P = window.VsPick, d = ((hint && hint.d) || []).filter(function (x) { return /^brands_[a-z]{1,20}$/.test(x); }).slice(0, 3), k = (hint && hint.k) || [], parts = [], left = d.length;
    if (!P || !left) { cb([]); return; }
    var done = function () {
      var seen = {}, fit = [], rest = [];
      parts.forEach(function (l) { (l || []).forEach(function (x) {
        if (!x || typeof x.id !== 'string' || typeof x.n !== 'string' || seen[x.id]) return; seen[x.id] = 1;
        var m = Array.isArray(x.k) && x.k.some(function (g) { return k.indexOf(g) >= 0; });
        (m ? fit : rest).push({ id: x.id, n: x.n, syn: x.syn, g: x.g, p: (+x.p || 0) + (m ? 3 : 0) });
      }); });
      var abc = function (a, b) { return a.n.localeCompare(b.n, 'ru', { sensitivity: 'base' }); };
      fit.sort(function (a, b) { return b.p - a.p || abc(a, b); }); rest.sort(abc);
      cb(fit.concat(rest));
    };
    d.forEach(function (name, i) { P.dict(name, function (l) { parts[i] = l; if (--left === 0) done(); }); });
  }
  function brandGrp(q, f) {
    if (!f.brands) return '';
    var cur = brandList(q.brand), top = f.brands.slice(0, 8), ids = top.map(function (x) { return x.id; });
    cur.forEach(function (id) { if (ids.indexOf(id) < 0) top.push(f.brands.filter(function (b) { return b.id === id; })[0] || { id: id, name: (S.bn && S.bn[id]) || id, n: 0 }); });
    if (!top.length && !window.VsPick) return '';
    return '<div class="vss-fgrp" data-brand-grp><b>Бренд</b><div class="vss-checks">' + top.map(function (x) {
      return '<label class="vsl-chk"><input type="checkbox" data-f="brand" value="' + E(x.id) + '"' + (cur.indexOf(x.id) >= 0 ? ' checked' : '') + '> ' + E(x.name) + ' <span class="vss-chip__n">' + E(x.n || '') + '</span></label>';
    }).join('') + '</div></div>';
  }
  function brandRead(s, n) { var v = brandList([].slice.call(s.querySelectorAll('[data-f=brand]:checked')).map(function (c) { return c.value; }).join(',')); if (v.length) n.brand = v.join(','); }
  function brandChip(q) {
    var f = S.facets || {}, cur = brandList(q.brand); if (!f.brands || (!f.brands.length && !cur.length)) return '';
    var t = cur.map(function (id) { return (S.bn && S.bn[id]) || id; });
    return '<button type="button" class="vss-chip" data-act="filters" aria-pressed="' + !!cur.length + '">Бренд' + (t.length ? ': ' + E(t.length > 2 ? t.slice(0, 2).join(', ') + ' +' + (t.length - 2) : t.join(', ')) : '') + '</button>';
  }
  function pickBrand(s, f) {
    var P = window.VsPick, grp = s.querySelector('[data-brand-grp]'), box = grp && grp.querySelector('.vss-checks'); if (!P || !box) return;
    var inp = document.createElement('input'); inp.type = 'text'; inp.className = 'vsl-input vss-find'; inp.placeholder = 'Найти бренд';
    inp.setAttribute('aria-label', 'Найти бренд'); inp.setAttribute('autocomplete', 'off'); box.parentNode.insertBefore(inp, box);
    var boxes = function () { return [].slice.call(box.querySelectorAll('input[data-f="brand"]')); };
    var on = function () { return boxes().filter(function (c) { return c.checked; }).map(function (c) { return c.value; }); };
    var cnt = {}; (f.brands || []).forEach(function (x) { cnt[x.id] = +x.n || 0; });
    P.attach(inp, { multi: true, byCount: true, order: 'keep', value: on(), label: 'Бренд', ph: 'Найти бренд', popular: 0, empty: 'Такого бренда нет — проверьте написание',
      items: function (cb) {
        brandItems(f.brand_hint, function (l) {
          var have = {}; l.forEach(function (x) { have[x.id] = 1; x.cnt = cnt[x.id] || 0; });
          Object.keys(cnt).forEach(function (id) { if (!have[id]) l.unshift({ id: id, n: (S.bn && S.bn[id]) || id, cnt: cnt[id] }); });   // бренд есть у товаров, а справочник не загрузился
          cb(l);
        });
      },
      onChange: function (ids, its) {
        var have = {}; boxes().forEach(function (c) { have[c.value] = 1; c.checked = ids.indexOf(c.value) >= 0; });
        its.forEach(function (it) {
          if (have[it.id] || !BRAND_RE.test(it.id)) return; S.bn = S.bn || {}; S.bn[it.id] = it.n;
          var lb = document.createElement('label'), c = document.createElement('input'); lb.className = 'vsl-chk'; c.type = 'checkbox'; c.setAttribute('data-f', 'brand'); c.value = it.id; c.checked = true;
          lb.appendChild(c); lb.appendChild(document.createTextNode(' ' + it.n)); box.appendChild(lb);
        });
        box.dispatchEvent(new Event('change', { bubbles: true }));
      } });
    var sync = function () { if (inp.__vsPk) inp.__vsPk.set(on()); };
    box.addEventListener('change', function (e) { if (e.target !== box) sync(); }); inp.addEventListener('focus', sync);
  }
  function brandRow(p) {
    var b = p.brand_info; if (!b || !b.n) return '';
    var sec = String(p.brand_sec || '').replace(/[^a-z0-9-]/g, '');
    return '<div><dt>Бренд</dt><dd>' + (b.id && BRAND_RE.test(b.id) ? a(CFG.base + (sec ? 'c/' + sec + '/' : 'search/') + '?brand=' + b.id, E(b.n), 'vsl-link') : E(b.n)) + '</dd></div>';
  }
  function brandAttrs(p) { return (p.attrs || []).filter(function (x) { return !(p.brand_info && p.brand_info.n && /^бренд$/i.test(String(x[0]))); }); }
  (function () {   // подписи помощника в магазине: «объявлений» → «товаров» (слово ядра — для доски объявлений)
    if (!window.MutationObserver) return;
    var T = { 'Объявлений пока нет': 'Товаров пока нет', 'Есть объявления': 'Есть товары' }, plan = 0;
    var fix = function () {
      plan = 0;
      [].forEach.call(document.querySelectorAll('.vs-pk__list .vs-sg__cap'), function (c) { var t = T[c.textContent]; if (t) c.textContent = t; });
      [].forEach.call(document.querySelectorAll('.vs-pk__list .vs-pk--zero'), function (li) {
        if (li.title === 'Объявлений пока нет') li.title = 'Товаров пока нет';
        var al = li.getAttribute('aria-label'); if (al && al.indexOf('объявлений пока нет') >= 0) li.setAttribute('aria-label', al.replace('объявлений пока нет', 'товаров пока нет'));
      });
    };
    new MutationObserver(function () { if (!plan) plan = requestAnimationFrame(fix); }).observe(document.body, { childList: true, subtree: true });
  })();
  function hasFilters(q) { return !!(q.pmin || q.pmax || q.seller || q.color || q.size || q.brand || QUICK.some(function (x) { return q[x[0]]; })); }
  ACT.resetF = function () { var q = S.listQ; go(listUrl({ sec: q.sec, q: q.q, sort: q.sort })); };
  function paintFChips() {
    var q = S.listQ, n = 0; ['pmin', 'pmax', 'seller', 'color', 'size', 'brand'].forEach(function (k) { if (q[k]) n++; });
    main.querySelector('[data-fchips]').innerHTML = '<button type="button" class="vss-chip" data-act="filters">' + IC('gear') + 'Все фильтры' + (n ? ' <span class="vss-chip__n">' + n + '</span>' : '') + '</button>' +
      '<button type="button" class="vss-chip" data-act="filters" aria-pressed="' + !!(q.pmin || q.pmax) + '">Цена' + (q.pmin || q.pmax ? ': ' + E((q.pmin || '0') + '–' + (q.pmax || '…')) : '') + '</button>' + brandChip(q) +
      QUICK.map(function (x) { return '<button type="button" class="vss-chip" data-act="chip" data-k="' + x[0] + '" aria-pressed="' + !!q[x[0]] + '">' + x[1] + '</button>'; }).join('');
  }
  function chipToggle(b) { var k = b.getAttribute('data-k'), q = S.listQ; q[k] = q[k] ? 0 : 1; go(listUrl(q), true); }

  /* шторка «Все фильтры» */
  var sheetEl = null;
  function sheet(title, body, foot) {
    closeSheet();
    sheetEl = document.createElement('div'); sheetEl.className = 'vss-sheet vsl'; sheetEl.setAttribute('role', 'dialog'); sheetEl.setAttribute('aria-modal', 'true'); sheetEl.setAttribute('aria-labelledby', 'vssShT');
    sheetEl.innerHTML = '<div class="vss-sheet__box"><div class="vss-sheet__h"><h2 id="vssShT">' + E(title) + '</h2><button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--ic" data-sh-x aria-label="Закрыть">' + IC('x') + '</button></div>' +
      '<div class="vss-sheet__b">' + body + '</div>' + (foot ? '<div class="vss-sheet__f">' + foot + '</div>' : '') + '</div>';
    document.body.appendChild(sheetEl);
    sheetEl.addEventListener('click', function (e) { if (e.target === sheetEl || e.target.closest('[data-sh-x]')) closeSheet(); });
    sheetEl.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeSheet(); });
    var f = sheetEl.querySelector('input,button'); if (f) f.focus();
    return sheetEl;
  }
  function closeSheet() { if (sheetEl) { sheetEl.remove(); sheetEl = null; } }
  function filtersSheet() {
    var q = S.listQ, f = S.facets || {};
    var checks = function (k, list, title) {
      if (!list || !list.length) return '';
      var cur = String(q[k] || '').split(',');
      return '<div class="vss-fgrp"><b>' + title + '</b><div class="vss-checks">' + list.map(function (x) {
        var v = String(x.v != null ? x.v : x.id); return '<label class="vsl-chk"><input type="checkbox" data-f="' + k + '" value="' + E(v) + '"' + (cur.indexOf(v) >= 0 ? ' checked' : '') + '> ' + E(x.t || x.name) + ' <span class="vss-chip__n">' + E(x.n || '') + '</span></label>';
      }).join('') + '</div></div>';
    };
    var s = sheet('Все фильтры',
      '<div class="vss-fgrp"><b>Цена, ₽</b><div class="vss-range"><input class="vsl-input" inputmode="numeric" maxlength="9" data-f="pmin" placeholder="от ' + E(f.price ? f.price.min : 0) + '" value="' + E(q.pmin || '') + '" aria-label="Цена от">' +
      '<input class="vsl-input" inputmode="numeric" maxlength="9" data-f="pmax" placeholder="до ' + E(f.price ? f.price.max : '') + '" value="' + E(q.pmax || '') + '" aria-label="Цена до"></div></div>' +
      '<div class="vss-fgrp"><b>Быстрые</b><div class="vss-checks">' + QUICK.map(function (x) { return '<label class="vsl-chk"><input type="checkbox" data-f="' + x[0] + '"' + (q[x[0]] ? ' checked' : '') + '> ' + x[1] + '</label>'; }).join('') + '</div></div>' +
      brandGrp(q, f) + checks('seller', f.sellers, 'Продавец') + checks('color', f.colors, 'Цвет') + checks('size', f.sizes, 'Размер'),
      '<button type="button" class="vsl-btn vsl-btn--ghost" data-f-reset>Сбросить</button><button type="button" class="vsl-btn vsl-btn--main" data-f-ok>Показать</button>');
    var read = function () {
      var n = { sec: q.sec, q: q.q, sort: q.sort };
      var num = function (v) { v = String(v || '').replace(/\D/g, '').slice(0, 9); return v ? String(+v) : ''; };
      n.pmin = num(s.querySelector('[data-f=pmin]').value); n.pmax = num(s.querySelector('[data-f=pmax]').value);
      if (n.pmin && n.pmax && +n.pmin > +n.pmax) { var t = n.pmin; n.pmin = n.pmax; n.pmax = t; }
      QUICK.forEach(function (x) { var c = s.querySelector('[data-f=' + x[0] + ']'); if (c && c.checked) n[x[0]] = 1; });
      ['seller', 'color', 'size'].forEach(function (k) { var v = [].slice.call(s.querySelectorAll('[data-f=' + k + ']:checked')).map(function (c) { return c.value; }); if (v.length) n[k] = v.join(',').slice(0, 120); });
      brandRead(s, n);
      return n;
    };
    var cnt = function () { get('list', Object.assign(listParams(read()), { count: 1 })).then(function (r) { var b = s.querySelector('[data-f-ok]'); if (r.ok && b) b.textContent = 'Показать ' + V.num(r.data.total) + ' ' + V.pl(r.data.total, 'товар', 'товара', 'товаров'); }); };
    s.addEventListener('change', cnt); s.addEventListener('input', function (e) { if (e.target.matches('.vsl-input:not(.vss-find)')) { clearTimeout(sugT); sugT = setTimeout(cnt, 300); } });
    s.querySelector('[data-f-ok]').addEventListener('click', function () { var n = read(); closeSheet(); go(listUrl(n)); });
    s.querySelector('[data-f-reset]').addEventListener('click', function () { s.querySelectorAll('input[type=checkbox]').forEach(function (c) { c.checked = false; }); s.querySelectorAll('.vsl-input').forEach(function (i) { i.value = ''; }); cnt(); });
    cnt(); pickAll(s, f); pickBrand(s, f);
  }

  /* ---------- КАРТОЧКА ТОВАРА ---------- */
  function vProd(r) {
    main.innerHTML = '<div class="vss-pp"><div class="vsl-skel" style="aspect-ratio:3/4;border-radius:16px"></div><div><div class="vsl-skel" style="height:28px"></div></div></div>';
    get('product', { id: r.id, city: jget(K.city, '') }).then(function (x) {
      if (!x.ok) { main.innerHTML = x.status === 404 || V.errCode(x) === 'NOT_FOUND' ? '<div class="vsl-empty"><b>Товар не найден</b><span>Возможно, продавец снял его с продажи.</span>' + a('/', 'В магазин', 'vsl-btn') + '</div>' : errBox(x); return; }
      var p = x.data; S.prod = p; S.pick = {};
      var seen = jget(K.seen, []).filter(function (v) { return v !== p.id; }); seen.unshift(p.id); jset(K.seen, seen.slice(0, 20));
      if (p.variants && p.variants.length) { var cur = p.variants.filter(function (v) { return v.id === (r.q.v ? pid(r.q.v) : p.default_vid); })[0] || p.variants.filter(function (v) { return v.stock > 0; })[0] || p.variants[0]; (p.axes || []).forEach(function (ax) { S.pick[ax[0]] = cur[ax[0]]; }); }
      paintProd(); document.title = p.title + ' — купить в магазине ВикСейл';
    });
  }
  function curVar() {
    var p = S.prod; if (!p.variants || !p.variants.length) return { id: p.id, price: p.price, old: p.old, stock: p.stock, disc: p.disc };
    return p.variants.filter(function (v) { return (p.axes || []).every(function (ax) { return v[ax[0]] === S.pick[ax[0]]; }); })[0] || null;
  }
  function paintProd() {
    var p = S.prod, v = curVar(), path = p.crumbs || [];
    var gal = (v && v.gallery) || p.gallery || [];
    var cmp = jget(K.cmp, []).indexOf(p.id) >= 0;
    main.innerHTML = '<nav class="vss-crumbs" aria-label="Путь">' + a('/', 'Магазин') + path.map(function (n) { return ' / ' + a(CFG.base + 'c/' + n.s + '/', E(n.t)); }).join('') + '</nav>' +
      '<div class="vss-pp">' +
      '<div class="vss-gal"><div class="vss-gal__th" role="list">' + gal.map(function (g, i) { return '<button type="button" data-act="gal" data-i="' + i + '" aria-current="' + (i === 0) + '" aria-label="Фото ' + (i + 1) + '"><img src="' + E(I(g.thumb || g.src)) + '" alt="" loading="lazy"></button>'; }).join('') + '</div>' +
      '<button type="button" class="vss-gal__big" data-act="galOpen" aria-label="Открыть фото во весь экран"><img src="' + E(I(gal[0] && gal[0].src)) + '" alt="' + E(p.title) + '" fetchpriority="high" width="600" height="800"><span class="vss-gal__n" data-galn>1 / ' + gal.length + '</span></button></div>' +
      '<div class="vss-info">' + (p.brand ? a(CFG.base + 's/' + p.seller.id + '/', E(p.brand), 'vss-brand') : '') + '<h1>' + E(p.title) + '</h1>' +
      '<div class="vss-meta">' + (p.rating_n ? star(p.rating) + '<button type="button" data-act="toRev">' + E(String(p.rating).replace('.', ',')) + ' · ' + V.num(p.rating_n) + ' ' + V.pl(p.rating_n, 'отзыв', 'отзыва', 'отзывов') + '</button>' : '<span>Пока без отзывов</span>') +
      '<button type="button" data-act="toQ">Вопросы: ' + V.num(p.q_n || 0) + '</button><button type="button" class="vss-sku" data-act="copySku" title="Скопировать артикул">Артикул ' + E(p.article) + ' ' + IC('copy') + '</button></div>' +
      variantsHtml(p) +
      '<dl class="vss-attrs">' + brandRow(p) + brandAttrs(p).slice(0, p.brand_info ? 4 : 5).map(function (x) { return '<div><dt>' + E(x[0]) + '</dt><dd>' + E(x[1]) + '</dd></div>'; }).join('') + '</dl>' +
      '<button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--sm" data-act="about">О товаре: все характеристики и описание →</button></div>' +
      '<aside class="vss-buy" aria-label="Покупка">' + buyHtml(p, v, cmp) + '</aside></div>' +
      '<section class="vss-tabs" id="vssRev" aria-label="Отзывы"><div class="vss-sec__h"><h2 class="vsl-h2">Отзывы покупателей ' + V.q('vss_reviews') + '</h2></div><div data-rev>' + skelRows() + '</div></section>' +
      '<section class="vss-tabs" id="vssQ"><div class="vss-sec__h"><h2 class="vsl-h2">Вопросы о товаре</h2><button type="button" class="vsl-btn vsl-btn--sm" data-act="askQ">Задать вопрос продавцу</button></div><div data-qa>' + skelRows() + '</div></section>' +
      '<section class="vss-sec"><div class="vss-sec__h"><h2 class="vsl-h2">Похожие товары</h2></div>' + grid(p.similar || [], 'vss-grid--home') + '</section>' +
      '<div class="vss-mbar"><div class="vss-price"><b>' + rub(v ? v.price : p.price) + '</b></div><button type="button" class="vsl-btn vsl-btn--main" data-act="buyNow">Купить сейчас</button></div>';
    root.classList.add('has-mbar');
    sellerButtons(p);
    loadReviews(); loadQa();
  }
  function skelRows() { return '<div class="vsl-skel" style="height:64px;margin:8px 0"></div><div class="vsl-skel" style="height:64px"></div>'; }
  function variantsHtml(p) {
    if (!p.axes || !p.axes.length) return '';
    return p.axes.map(function (ax) {
      var vals = []; p.variants.forEach(function (v) { if (vals.indexOf(v[ax[0]]) < 0) vals.push(v[ax[0]]); });
      return '<div class="vss-var"><p class="vss-var__t">' + E(ax[1]) + ': <b>' + E(S.pick[ax[0]] || 'выберите') + '</b></p><div class="vss-var__l" role="group" aria-label="' + E(ax[1]) + '">' + vals.map(function (val) {
        var any = p.variants.filter(function (v) { return v[ax[0]] === val; }), sample = any[0];
        var fit = p.variants.filter(function (v) { return v[ax[0]] === val && (p.axes || []).every(function (o) { return o[0] === ax[0] || !S.pick[o[0]] || v[o[0]] === S.pick[o[0]]; }); })[0];
        var out = !fit || !(fit.stock > 0), on = S.pick[ax[0]] === val, isC = ax[0] === 'color' && sample.hex;
        return '<button type="button" class="vss-sw' + (isC ? ' vss-sw--c' : '') + (out ? ' is-out' : '') + '" data-act="pick" data-ax="' + E(ax[0]) + '" data-val="' + E(val) + '" aria-pressed="' + on + '"' +
          (isC ? ' aria-label="' + E(val) + (out ? ', нет в наличии' : '') + '" data-tip="' + E(val + (out ? ' — нет в наличии' : '')) + '"><span class="vss-sw__c" style="background:' + E(/^#[0-9A-Fa-f]{6}$/.test(sample.hex) ? sample.hex : '#999999') + '"></span>' : (out ? ' aria-label="' + E(val) + ', нет в наличии"' : '') + '>' + E(val)) + '</button>';
      }).join('') + '</div></div>';
    }).join('');
  }
  function buyHtml(p, v, cmp) {
    var q = v ? (S.cartQty[v.id] || 0) : 0, s = p.seller || {};
    var price = v ? '<div class="vss-price"><b>' + rub(v.price) + '</b>' + (v.old ? '<s>' + rub(v.old) + '</s><span class="vss-badge vss-badge--disc">−' + E(v.disc) + ' %</span>' + V.q('vss_disc') : '') + '</div>'
      : '<div class="vss-price"><b>' + rub(p.price) + '</b></div><p class="vsl-sub">Выберите ' + E((p.axes || []).map(function (x) { return x[1].toLowerCase(); }).join(' и ')) + '</p>';
    var stock = !v ? '' : v.stock > 0 ? '<p class="vsl-sub">' + (v.stock <= 5 ? 'Осталось ' + E(v.stock) + ' шт' : 'В наличии') + '</p>' : '<p class="vsl-sub">Нет в наличии</p>';
    var dl = (p.delivery || []).map(function (d) { return '<div class="vss-sum__r"><span>' + E(d.title) + '</span><b>' + E(dayTxt(d.date)) + (d.price ? ' · ' + rub(d.price) : ' · бесплатно') + '</b></div>'; }).join('');
    var acts = !v || v.stock > 0 ? '<button type="button" class="vsl-btn vsl-btn--main" data-act="buyNow">Купить сейчас</button>' +
      (q ? stepper(v.id, q, v.stock) + a(CFG.base + 'cart/', 'Перейти в корзину →', 'vsl-btn vsl-btn--ghost') : '<button type="button" class="vsl-btn" data-act="toCart">' + IC('box') + 'В корзину</button>')
      : '<button type="button" class="vsl-btn vsl-btn--main" data-act="notify" data-id="' + E(v.id) + '">' + IC('bell') + 'Сообщить о поступлении</button>';
    return price + stock + '<div class="vss-buy__acts" data-pc="' + E(v ? v.id : p.id) + '">' + acts + '</div>' +
      '<div class="vss-buy__mini"><button type="button" class="vss-ib" data-act="fav" data-id="' + E(p.id) + '" aria-pressed="' + !!S.fav[p.id] + '">' + IC('heart') + '<span>' + (S.fav[p.id] ? 'В избранном' : 'В избранное') + '</span></button>' +
      '<button type="button" class="vss-ib" data-act="cmp" aria-pressed="' + cmp + '">' + IC('chart') + '<span>' + (cmp ? 'В сравнении' : 'Сравнить') + '</span></button>' +
      '<button type="button" class="vss-ib" data-act="share">' + IC('arrow') + '<span>Поделиться</span></button></div>' +
      '<div><p class="vss-var__t">Доставка в ' + E(jget(K.city, 'Красноярск')) + ' ' + V.q('vss_delivery') + '</p>' + dl + '</div>' +
      '<div class="vss-seller"><span class="vss-seller__av" aria-hidden="true">' + E((s.name || '?').charAt(0)) + '</span>' + a(CFG.base + 's/' + s.id + '/', E(s.name)) +
      '<small>' + (s.verified ? '<span class="vss-ver">' + IC('shield') + 'Проверенный продавец</span> ' + V.q('vss_verified') + ' · ' : '') + (s.reviews ? '★ ' + E(String(s.rating).replace('.', ',')) + ' · ' + V.num(s.reviews) + ' ' + V.pl(s.reviews, 'отзыв', 'отзыва', 'отзывов') : 'новый продавец') + '</small>' +
      '<small style="grid-column:1/-1">' + E(s.legal || '') + (s.inn ? ' · ИНН ' + E(s.inn) : '') + (s.ogrn ? ' · ' + (s.form === 'ИП' ? 'ОГРНИП ' : 'ОГРН ') + E(s.ogrn) : '') + ' ' + V.q('vss_seller') + '</small>' +
      '<div class="vss-seller__c" data-contacts></div></div>' +
      '<p class="vsl-sub">' + (S.stage === 3 ? 'Оплата на сайте картой или через СБП.' : 'Оплата при получении или по счёту продавца.') + ' ' + V.q('vss_pay') + ' Возврат — 7 дней ' + V.q('vss_return') + '</p>';
  }
  /* «Написать» + «Позвонить» (общий компонент ядра vsCallButton — всегда рядом и всегда активен) */
  function sellerButtons(p) {
    var box = main.querySelector('[data-contacts]'); if (!box) return;
    var w = document.createElement('a'); w.className = 'vsl-btn vsl-btn--sm'; w.setAttribute('data-own', ''); w.href = '/account/messages/?listing=' + (+p.listing_id || 0); w.innerHTML = IC('chat') + 'Написать';
    w.addEventListener('click', function (e) { if (!S.me.auth) { e.preventDefault(); needAuth('Чтобы написать продавцу, войдите', function () { location.href = w.href; }); } else if (window.VSS_DEMO_LOGIN) { e.preventDefault(); toast('В демо: откроется чат с продавцом (пакет 08)'); } });
    box.appendChild(w);
    if (window.vsCallButton) {
      var c = p.contact || {};
      box.appendChild(window.vsCallButton.create({ id: +p.listing_id || p.id, title: p.title, seller: (p.seller || {}).name, mode: c.call_mode || 'callback', mask: c.phone_mask || '', cls: 'vsl-btn vsl-btn--sm',
        auth: function () { return !!S.me.auth; }, login: function (why, then) { needAuth(why || 'Чтобы позвонить, войдите', then); }, toast: toast, onWrite: function () { w.click(); },
        api: {
          reveal: function (id) { return post('phone', { listing_id: id }).then(function (r) { if (!r.ok) throw { message: V.msg(r) }; return r.data; }); },
          virtual: function (id) { return post('phone', { listing_id: id, virtual: 1 }).then(function (r) { if (!r.ok) throw { message: V.msg(r) }; return r.data; }); },
          protected: function (id) { return post('call', { listing_id: id }).then(function (r) { if (!r.ok) throw r; return r.data; }); },
          callback: function (id, d) { return post('callback', { listing_id: id, when: d.when, note: d.note }).then(function (r) { if (!r.ok) throw r; return r.data; }); }
        } }));
    }
  }
  ACT.pick = function (b) { S.pick[b.getAttribute('data-ax')] = b.getAttribute('data-val'); var v = curVar(); paintProd(); if (v && !CFG.hash) history.replaceState(null, '', location.pathname + '?v=' + v.id); };
  ACT.gal = function (b) {
    var i = +b.getAttribute('data-i'), v = curVar(), gal = (v && v.gallery) || S.prod.gallery || [];
    main.querySelectorAll('.vss-gal__th button').forEach(function (x, k) { x.setAttribute('aria-current', String(k === i)); });
    var big = main.querySelector('.vss-gal__big'); big.setAttribute('data-i', i); big.querySelector('img').src = I(gal[i].src); main.querySelector('[data-galn]').textContent = (i + 1) + ' / ' + gal.length;
  };
  ACT.galOpen = function (b) {
    var v = curVar(), gal = ((v && v.gallery) || S.prod.gallery || []).map(function (g) { return { type: g.type || 'image', src: I(g.src), thumb: I(g.thumb || g.src), alt: S.prod.title }; });
    if (window.vsGallery) window.vsGallery.open(gal, +(b.getAttribute('data-i') || 0), { title: S.prod.title }); else toast('Галерея ядра не подключена');
  };
  ACT.copySku = function () { V.copy(String(S.prod.article), 'Артикул скопирован'); };
  ACT.toRev = function () { var s = document.getElementById('vssRev'); if (s) s.scrollIntoView({ behavior: 'smooth' }); };
  ACT.toQ = function () { var s = document.getElementById('vssQ'); if (s) s.scrollIntoView({ behavior: 'smooth' }); };
  ACT.about = function () {
    var p = S.prod;
    sheet('О товаре', '<dl class="vss-attrs">' + (p.attrs || []).map(function (x) { return '<div><dt>' + E(x[0]) + '</dt><dd>' + E(x[1]) + '</dd></div>'; }).join('') +
      '<div><dt>Артикул продавца</dt><dd>' + E(p.article) + '</dd></div><div><dt>Номер на ВикСейл</dt><dd>' + E(p.id) + '</dd></div></dl><h3 class="vsl-h2">Описание</h3><p style="white-space:pre-line;line-height:1.55">' + E(p.description || '') + '</p>' +
      '<p class="vsl-sub" style="margin-top:12px">Описание и характеристики предоставил продавец. Если они не совпадают с товаром — вы можете вернуть его (раздел «Возвраты»).</p>',
      '<button type="button" class="vsl-btn vsl-btn--main" data-sh-x>Понятно</button>');
  };
  function needVar() {
    var v = curVar(); if (v) return v;
    var miss = (S.prod.axes || []).filter(function (ax) { return !S.pick[ax[0]]; })[0];
    toast(miss ? 'Выберите ' + miss[1].toLowerCase() : 'Такого сочетания нет — выберите другой вариант', true);
    var g = main.querySelector('.vss-var'); if (g) g.scrollIntoView({ behavior: 'smooth', block: 'center' }); return null;
  }
  ACT.toCart = function (b) { var v = needVar(); if (!v) return; if (!(v.stock > 0)) { toast('Этого варианта нет в наличии', true); return; } setQty(v.id, (S.cartQty[v.id] || 0) + 1, b).then(function (ok) { if (ok) { toast('Товар в корзине'); paintProd(); } }); };
  ACT.buyNow = function (b) {
    var v = needVar(); if (!v) return; if (!(v.stock > 0)) { toast('Этого варианта нет в наличии', true); return; }
    var q = S.cartQty[v.id] || 0, step = q ? Promise.resolve(true) : setQty(v.id, 1, b);
    step.then(function (ok) { if (!ok) return; V.store('vss_only', String(v.id)); go(CFG.base + 'cart/'); });
  };
  ACT.cmp = function () {
    var l = jget(K.cmp, []), id = S.prod.id, on = l.indexOf(id) < 0;
    l = l.filter(function (x) { return x !== id; }); if (on) l.unshift(id); if (l.length > 4) { l = l.slice(0, 4); toast('В сравнении до 4 товаров — самый старый убран'); }
    jset(K.cmp, l); paintProd();
    V.toast(on ? 'Добавлено к сравнению' : 'Убрано из сравнения');
    if (on) setTimeout(function () { var t = document.getElementById('vslToast'); if (t) t.textContent = 'Добавлено к сравнению — откройте «Сравнение» в кабинете покупок'; }, 10);
  };
  ACT.share = function () {
    var url = location.href.split('#')[0] + (CFG.hash ? location.hash : '');
    if (navigator.share) navigator.share({ title: S.prod.title, url: url }).catch(function () {}); else V.copy(url, 'Ссылка на товар скопирована');
  };
  ACT.askQ = function () {
    needAuth('Чтобы задать вопрос, войдите', function () {
      V.dialog('Вопрос продавцу', 'Ответ появится здесь и в уведомлениях. Не пишите телефон, почту и ссылки — такие вопросы не публикуются.',
        '<div class="vsl-field"><label class="vsl-label" for="vssQt">Ваш вопрос</label><textarea class="vsl-textarea" id="vssQt" rows="4" maxlength="1000"></textarea><span class="vsl-err" data-err hidden></span></div>',
        '<button type="button" class="vsl-btn vsl-btn--main" data-go data-q-ok>Отправить</button>' + V.CANCEL);
      var d = document.getElementById('vslDlg');
      d.querySelector('[data-q-ok]').addEventListener('click', function () {
        var t = d.querySelector('#vssQt').value.trim(), er = d.querySelector('[data-err]');
        if (t.length < 10) { er.hidden = false; er.textContent = 'Напишите вопрос подробнее — от 10 знаков'; return; }
        V.busy(d, true);
        post('question-ask', { pid: S.prod.id, text: t }).then(function (r) {
          V.busy(d, false);
          if (!r.ok) { er.hidden = false; er.textContent = V.msg(r, { CONTACTS_IN_TEXT: 'Уберите телефон, почту или ссылку из вопроса' }); return; }
          V.closeDialog(); toast('Вопрос отправлен продавцу — появится после проверки'); loadQa();
        });
      });
    });
  };
  var revF = { stars: 0, photo: 0 };
  function loadReviews() {
    var box = main.querySelector('[data-rev]'); if (!box) return;
    get('reviews', { id: S.prod.id, stars: revF.stars || '', photo: revF.photo ? 1 : '' }).then(function (r) {
      if (!r.ok) { box.innerHTML = errBox(r); return; }
      var d = r.data, sm = d.sum || { avg: 0, n: 0, dist: {} };
      if (!sm.n) { box.innerHTML = '<div class="vsl-empty"><b>Отзывов пока нет</b><span>Отзыв может оставить только покупатель, который получил этот товар.</span></div>'; return; }
      box.innerHTML = '<div class="vss-rv"><div class="vss-rv__sum"><b>' + E(String(sm.avg).replace('.', ',')) + '</b>' + star(sm.avg) + '<p class="vsl-sub">' + V.num(sm.n) + ' ' + V.pl(sm.n, 'оценка', 'оценки', 'оценок') + ' от покупателей</p>' +
        '<div class="vss-dist">' + [5, 4, 3, 2, 1].map(function (k) { var n = (sm.dist || {})[k] || 0, pc = sm.n ? Math.round(n / sm.n * 100) : 0; return '<button type="button" data-act="revStars" data-k="' + k + '" aria-pressed="' + (revF.stars === k) + '"><span>' + k + ' ★</span><i><span style="width:' + pc + '%"></span></i><span>' + n + '</span></button>'; }).join('') + '</div>' +
        '<label class="vsl-chk"><input type="checkbox" data-chg="revPhoto"' + (revF.photo ? ' checked' : '') + '> Только с фото</label></div>' +
        '<div>' + ((d.items || []).length ? d.items.map(revHtml).join('') : '<p class="vsl-sub">С такими условиями отзывов нет.</p>') + '</div></div>';
    });
  }
  function revHtml(x) {
    return '<article class="vss-rev"><div class="vss-rev__h"><b>' + E(x.author) + '</b>' + star(x.rating) + '<span>' + E(V.date(x.date)) + '</span>' + (x.variant ? '<span>' + E(x.variant) + '</span>' : '') + '<span class="vsl-st vsl-st--ok">Купил на ВикСейл</span></div>' +
      (x.plus ? '<p><b>Достоинства:</b> ' + E(x.plus) + '</p>' : '') + (x.minus ? '<p><b>Недостатки:</b> ' + E(x.minus) + '</p>' : '') + (x.text ? '<p>' + E(x.text) + '</p>' : '') +
      ((x.photos || []).length ? '<div class="vss-rev__ph">' + x.photos.map(function (ph, i) { return '<button type="button" data-act="revPh" data-i="' + i + '" data-rid="' + E(x.id) + '"><img src="' + E(I(ph)) + '" alt="Фото покупателя" loading="lazy"></button>'; }).join('') + '</div>' : '') +
      (x.answer ? '<div class="vss-rev__ans"><b>Ответ продавца:</b> ' + E(x.answer) + '</div>' : '') +
      '<div class="vss-ord__acts"><button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--sm" data-act="revComplain" data-id="' + E(x.id) + '">Пожаловаться</button></div></article>';
  }
  ACT.revStars = function (b) { var k = +b.getAttribute('data-k'); revF.stars = revF.stars === k ? 0 : k; loadReviews(); };
  CHG.revPhoto = function (t) { revF.photo = t.checked; loadReviews(); };
  ACT.revPh = function (b) { toast('Фото откроется в галерее'); if (window.vsGallery) window.vsGallery.open([{ type: 'image', src: b.querySelector('img').getAttribute('src') }], 0, { title: 'Фото покупателя' }); };
  ACT.revComplain = function (b) {
    needAuth('Чтобы пожаловаться, войдите', function () {
      if (window.VSComplain && window.VSComplain.open) { window.VSComplain.open({ kind: 'review', id: pid(b.getAttribute('data-id')) }); return; }   /* окно «Пожаловаться» v2 (пакет 06) */
      post('review-report', { id: pid(b.getAttribute('data-id')) }).then(function (r) { if (r.ok) toast('Жалоба отправлена модератору'); else ask(r); });
    });
  };
  function loadQa() {
    var box = main.querySelector('[data-qa]'); if (!box) return;
    get('questions', { id: S.prod.id }).then(function (r) {
      if (!r.ok) { box.innerHTML = errBox(r); return; }
      var it = r.data.items || [];
      box.innerHTML = it.length ? it.map(function (x) { return '<article class="vss-rev"><div class="vss-rev__h"><b>Покупатель</b><span>' + E(V.date(x.date)) + '</span></div><p>' + E(x.text) + '</p>' + (x.answer ? '<div class="vss-rev__ans"><b>Ответ продавца:</b> ' + E(x.answer) + '</div>' : '<p class="vsl-sub">Продавец ещё не ответил</p>') + '</article>'; }).join('')
        : '<div class="vsl-empty"><b>Вопросов пока нет</b><span>Спросите продавца о размере, комплектации или доставке.</span><button type="button" class="vsl-btn" data-act="askQ">Задать вопрос</button></div>';
    });
  }

  /* ---------- ВИТРИНА ПРОДАВЦА (на сайте — /shop/<название>-<id>/ пакета 52; здесь — её магазинная часть) ---------- */
  function vSeller(r) {
    main.innerHTML = skel(4);
    get('seller', { id: r.id }).then(function (x) {
      if (!x.ok) { main.innerHTML = errBox(x); return; }
      var s = x.data.seller, items = x.data.items || [];
      main.innerHTML = '<nav class="vss-crumbs">' + a('/', 'Магазин') + ' / <span>' + E(s.name) + '</span></nav>' +
        '<div class="vsl-panel"><div class="vsl-top" style="margin:0"><div><h1 class="vsl-h1">' + E(s.name) + '</h1><p class="vsl-sub">' + (s.verified ? '<span class="vss-ver">' + IC('shield') + 'Проверенный продавец</span> ' + V.q('vss_verified') + ' · ' : '') +
        (s.reviews ? '★ ' + E(String(s.rating).replace('.', ',')) + ' · ' + V.num(s.reviews) + ' ' + V.pl(s.reviews, 'отзыв', 'отзыва', 'отзывов') : 'новый продавец') + ' · на ВикСейл с ' + E(V.date(s.since)) + '</p></div>' +
        '<button type="button" class="vsl-btn" data-act="follow" data-id="' + E(s.id) + '" aria-pressed="' + !!s.followed + '">' + IC('heart') + (s.followed ? 'В любимых магазинах' : 'В любимые магазины') + '</button></div>' +
        (s.about ? '<p style="margin-top:10px">' + E(s.about) + '</p>' : '') +
        '<div class="vsl-grid2" style="margin-top:12px"><div><p class="vss-var__t">Точки самовывоза</p>' + (s.points || []).map(function (p) { return '<p class="vsl-sub">' + IC('pin') + ' ' + E(p.title) + ': ' + E(p.address) + ', ' + E(p.hours) + '</p>'; }).join('') + '</div>' +
        '<div><p class="vss-var__t">Сведения о продавце ' + V.q('vss_seller') + '</p><p class="vsl-sub">' + E(s.legal) + '<br>ИНН ' + E(s.inn) + (s.ogrn ? '<br>' + (s.form === 'ИП' ? 'ОГРНИП ' : 'ОГРН ') + E(s.ogrn) : '') + (s.address ? '<br>' + E(s.address) : '') + '</p></div></div></div>' +
        '<section class="vss-sec"><div class="vss-sec__h"><h2 class="vsl-h2">Товары продавца <span class="vss-count">' + V.num(items.length) + '</span></h2></div>' + grid(items) + '</section>';
      document.title = s.name + ' — магазин на ВикСейл';
    });
  }
  ACT.follow = function (b, id) {
    needAuth('Чтобы добавить магазин в любимые, войдите', function () {
      var on = b.getAttribute('aria-pressed') !== 'true';
      post('shop-follow', { cid: id, on: on }).then(function (r) { if (!r.ok) { ask(r); return; } b.setAttribute('aria-pressed', String(on)); b.innerHTML = IC('heart') + (on ? 'В любимых магазинах' : 'В любимые магазины'); toast(on ? 'Магазин в любимых — новинки появятся в кабинете' : 'Магазин убран из любимых'); });
    });
  };

  /* ---------- КОРЗИНА + ОФОРМЛЕНИЕ (одна страница) ---------- */
  function vCart() {
    main.innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Корзина и оформление</h1></div><div data-co>' + skelRows() + '</div>';
    var only = pid(V.store('vss_only')); V.store('vss_only', '');
    var load = S.me.auth ? (only ? post('cart-only', { pid: only }) : Promise.resolve({ ok: true })).then(function () { return get('cart'); }) : guestCart();
    load.then(function (r) {
      if (!r.ok) { main.querySelector('[data-co]').innerHTML = errBox(r); return; }
      S.co = { groups: r.data.groups || [], sel: S.co && S.co.sel || {}, guest: !S.me.auth };
      if (!S.co.groups.length) { main.querySelector('[data-co]').innerHTML = '<div class="vsl-empty"><b>В корзине пусто</b><span>Добавьте товары из каталога — они сохранятся, даже если закроете страницу.</span>' + a('/', 'Перейти в магазин', 'vsl-btn vsl-btn--main') + '</div>'; return; }
      quote();
    });
  }
  function guestCart() { var c = localCart(), ids = Object.keys(c); return ids.length ? get('cart-guest', { items: ids.map(function (k) { return pid(k) + ':' + (+c[k] || 0); }).join(',') }) : Promise.resolve({ ok: true, data: { groups: [] } }); }
  /* Пересчёт — ВСЕГДА на сервере: отправляем только выбор (коды), получаем суммы */
  function quote() {
    var body = { sel: S.co.sel, city: jget(K.city, '') };
    if (S.co.guest) { var c = localCart(); body.items = Object.keys(c).map(function (k) { return { pid: pid(k), qty: +c[k] || 0, on: !(S.co.off || {})[k] }; }); }
    post('quote', body).then(function (r) {
      if (!r.ok) { main.querySelector('[data-co]').innerHTML = errBox(r); return; }
      S.co.q = r.data; paintCo();
    });
  }
  function paintCo() {
    var q = S.co.q, box = main.querySelector('[data-co]'), any = q.groups.some(function (g) { return g.items.some(function (i) { return i.on; }); });
    var keep = { agree: S.co.agree, name: S.co.name, comment: S.co.comment };
    box.innerHTML = '<div class="vss-co"><div>' +
      (q.changed ? '<div class="vsl-note vsl-note--warn"><span>' + E(q.changed) + '</span></div>' : '') +
      '<div class="vss-grp__h" style="margin:0 0 10px"><label class="vsl-chk"><input type="checkbox" data-chg="allOn"' + (q.groups.every(function (g) { return g.items.every(function (i) { return i.on || !i.stock; }); }) ? ' checked' : '') + '> Выбрать все</label>' +
      '<button type="button" class="vsl-btn vsl-btn--ghost vsl-btn--sm" data-act="delSel">Удалить выбранные</button></div>' +
      q.groups.map(groupHtml).join('') +
      '<div class="vss-grp"><div class="vss-grp__h"><h2>Получатель</h2></div>' + (S.me.auth ?
        '<div class="vsl-grid2"><div class="vsl-field"><label class="vsl-label" for="vssRn">Имя получателя</label><input class="vsl-input" id="vssRn" maxlength="60" autocomplete="name" value="' + E(keep.name != null ? keep.name : (q.receiver && q.receiver.name) || '') + '" data-chg="rname"><span class="vsl-err" data-err-name hidden></span></div>' +
        '<div class="vsl-field"><span class="vsl-label">Телефон</span><p class="vsl-sub" style="padding:10px 0">' + E((q.receiver && q.receiver.phone_mask) || 'подтверждённый номер профиля') + ' — продавец увидит его только для этого заказа</p></div></div>' +
        '<div class="vsl-field"><label class="vsl-label" for="vssCm">Комментарий продавцу (необязательно)</label><textarea class="vsl-textarea" id="vssCm" rows="2" maxlength="300" data-chg="comment">' + E(keep.comment || '') + '</textarea></div>'
        : '<p class="vsl-sub">Чтобы оформить заказ, войдите — продавцу нужен ваш подтверждённый телефон. Корзина сохранится.</p><button type="button" class="vsl-btn" data-act="login">Войти или зарегистрироваться</button>') + '</div>' +
      '</div><div class="vss-co__r"><div class="vss-sum" aria-live="polite">' +
      '<div class="vss-sum__r"><span>Товары, ' + V.num(q.totals.n) + ' шт</span><b>' + rub(q.totals.items_full) + '</b></div>' +
      (q.totals.disc ? '<div class="vss-sum__r"><span>Скидка продавцов</span><b>−' + rub(q.totals.disc) + '</b></div>' : '') +
      (q.totals.promo ? '<div class="vss-sum__r"><span>Промокоды</span><b>−' + rub(q.totals.promo) + '</b></div>' : '') +
      '<div class="vss-sum__r"><span>Доставка</span><b>' + (q.totals.delivery ? rub(q.totals.delivery) : 'бесплатно') + '</b></div>' +
      '<div class="vss-sum__t"><span>Итого</span><b>' + rub(q.totals.total) + '</b></div>' +
      '<p class="vsl-sub">' + (q.stage === 3 ? 'Оплата на сайте после нажатия «Заказать».' : 'Сейчас ничего не списываем: оплата продавцу при получении или по его счёту.') + ' ' + V.q('vss_pay') + '</p>' +
      '<p class="vsl-sub">Кошелёк ВикСейл — только для услуг ВикСейл, товары им не оплачиваются. ' + V.q('vss_wallet') + '</p>' +
      '<label class="vss-agree" data-agree-box><input type="checkbox" data-chg="agree"' + (keep.agree ? ' checked' : '') + '><span>Принимаю <a class="vsl-link" href="/pages/shop-terms/" data-doc>Условия покупки и возврата в магазинах ВикСейл</a> ' + V.q('vss_agree') + '</span></label>' +
      '<button type="button" class="vsl-btn vsl-btn--main" data-act="order"' + (any ? '' : ' data-empty="1"') + '>Заказать</button>' +
      '<p class="vsl-sub">Заказов будет столько, сколько продавцов: ' + V.num(q.groups.filter(function (g) { return g.items.some(function (i) { return i.on; }); }).length) + '.</p></div></div></div>';
  }
  function groupHtml(g) {
    var sel = S.co.sel[g.cid] || {};
    return '<section class="vss-grp" aria-label="Продавец ' + E(g.seller.name) + '"><div class="vss-grp__h"><h2>' + a(CFG.base + 's/' + g.cid + '/', E(g.seller.name)) + '</h2><small class="vsl-sub">' + E(g.seller.legal) + ' · ИНН ' + E(g.seller.inn) + '</small></div>' +
      g.items.map(function (i) {
        var href = CFG.base + 'p/' + i.group_id + '/?v=' + i.pid;
        return '<div class="vss-li' + (i.on ? '' : ' is-off') + '" data-pc="' + E(i.pid) + '"><label class="vsl-chk"><input type="checkbox" data-chg="itemOn" data-id="' + E(i.pid) + '"' + (i.on ? ' checked' : '') + (i.stock ? '' : ' disabled') + ' aria-label="Выбрать: ' + E(i.title) + '"></label>' +
          '<a class="vss-li__ph" href="' + E(link(href)) + '" data-nav><img src="' + E(I(i.img)) + '" alt="" loading="lazy"></a><div>' +
          '<a class="vss-li__t" href="' + E(link(href)) + '" data-nav>' + E(i.title) + '</a><div class="vss-li__x">' + E(i.variant || '') + (i.stock ? (i.stock <= 5 ? ' · осталось ' + E(i.stock) + ' шт' : '') : ' · нет в наличии') + '</div>' +
          (i.price_changed ? '<p class="vsl-why vsl-why--warn" style="margin-top:6px">Цена изменилась: было ' + rub(i.price_was) + ', сейчас ' + rub(i.price) + '</p>' : '') +
          '<div class="vss-li__row"><div class="vss-price"><b>' + rub(i.price * i.qty) + '</b>' + (i.old ? '<s>' + rub(i.old * i.qty) + '</s>' : '') + (i.qty > 1 ? '<small class="vsl-sub">' + rub(i.price) + ' за шт</small>' : '') + '</div>' +
          (i.stock ? stepper(i.pid, i.qty, i.stock, true) : '') +
          '<div class="vss-li__acts"><button type="button" data-act="toFav" data-id="' + E(i.pid) + '" data-g="' + E(i.group_id) + '">' + IC('heart') + ' В избранное</button><button type="button" data-act="delOne" data-id="' + E(i.pid) + '">' + IC('x') + ' Удалить</button></div></div></div></div>';
      }).join('') +
      '<div class="vss-grp__h" style="margin-top:12px"><h2>Получение ' + V.q('vss_delivery') + '</h2></div><div class="vss-opts" role="radiogroup">' + (g.delivery_opts || []).map(function (d) {
        var on = (sel.delivery || g.delivery) === d.code;
        if (d.soon) return '<div class="vss-opt is-soon" tabindex="0" data-act="soon" data-what="' + E(d.title) + '"><span>' + IC('clock') + '</span><span><b>' + E(d.title) + '</b></span><span class="vsl-st vsl-st--neu vs-soon">готовится</span><small>' + E(d.note || '') + '</small></div>';
        return '<label class="vss-opt' + (on ? ' is-on' : '') + '"><input type="radio" name="dl' + E(g.cid) + '" data-chg="dlv" data-cid="' + E(g.cid) + '" value="' + E(d.code) + '"' + (on ? ' checked' : '') + '><span><b>' + E(d.title) + '</b></span><span>' + (d.price ? rub(d.price) : 'бесплатно') + '</span><small>' + E(d.where || '') + (d.date ? ' · ' + E(dayTxt(d.date)) : '') + '</small></label>';
      }).join('') + '</div>' +
      '<div class="vss-grp__h" style="margin-top:12px"><h2>Оплата ' + V.q('vss_pay') + '</h2></div><div class="vss-opts" role="radiogroup">' + (g.pay_opts || []).map(function (p) {
        var on = (sel.pay || g.pay) === p.code;
        if (p.soon) return '<div class="vss-opt is-soon" tabindex="0" data-act="soon" data-what="' + E(p.title) + '"><span>' + IC('lock') + '</span><span><b>' + E(p.title) + '</b></span><span class="vsl-st vsl-st--neu vs-soon">готовится</span><small>' + E(p.note || '') + '</small></div>';
        return '<label class="vss-opt' + (on ? ' is-on' : '') + '"><input type="radio" name="pay' + E(g.cid) + '" data-chg="pay" data-cid="' + E(g.cid) + '" value="' + E(p.code) + '"' + (on ? ' checked' : '') + '><span><b>' + E(p.title) + '</b></span><span></span><small>' + E(p.note || '') + '</small></label>';
      }).join('') + '</div>' +
      '<div class="vss-grp__h" style="margin-top:12px"><h2>Промокод магазина ' + V.q('vss_promo') + '</h2></div><div class="vss-promo"><label class="vsl-sr" for="pr' + E(g.cid) + '">Промокод</label><input class="vsl-input" id="pr' + E(g.cid) + '" maxlength="20" autocapitalize="characters" value="' + E(sel.promo || '') + '" placeholder="Если продавец дал вам код">' +
      '<button type="button" class="vsl-btn" data-act="promo" data-cid="' + E(g.cid) + '">Применить</button></div>' +
      (g.promo ? '<p class="vsl-why vsl-why--' + (g.promo.ok ? 'ok' : 'warn') + '" style="margin-top:6px">' + E(g.promo.msg) + '</p>' : '') +
      '<div class="vss-sum__r" style="margin-top:12px"><span>Итого у продавца</span><b>' + rub(g.total) + '</b></div></section>';
  }
  CHG.itemOn = function (t) {
    var id = pid(t.getAttribute('data-id'));
    if (S.co.guest) { S.co.off = S.co.off || {}; if (t.checked) delete S.co.off[id]; else S.co.off[id] = 1; quote(); return; }
    post('cart-check', { pids: [id], on: t.checked }).then(function (r) { if (!r.ok) ask(r); quote(); });
  };
  CHG.allOn = function (t) {
    var ids = []; S.co.q.groups.forEach(function (g) { g.items.forEach(function (i) { if (i.stock) ids.push(i.pid); }); });
    if (S.co.guest) { S.co.off = {}; if (!t.checked) ids.forEach(function (i) { S.co.off[i] = 1; }); quote(); return; }
    post('cart-check', { pids: ids, on: t.checked }).then(function () { quote(); });
  };
  CHG.dlv = function (t) { var c = t.getAttribute('data-cid'); S.co.sel[c] = Object.assign({}, S.co.sel[c], { delivery: t.value }); quote(); };
  CHG.pay = function (t) { var c = t.getAttribute('data-cid'); S.co.sel[c] = Object.assign({}, S.co.sel[c], { pay: t.value }); quote(); };
  CHG.agree = function (t) { S.co.agree = t.checked; var b = main.querySelector('[data-agree-box]'); if (b) b.classList.remove('is-err'); };
  CHG.rname = function (t) { S.co.name = t.value; };
  CHG.comment = function (t) { S.co.comment = t.value; };
  ACT.promo = function (b) {
    var c = b.getAttribute('data-cid'), v = main.querySelector('#pr' + c).value.trim().toUpperCase().replace(/[^A-Z0-9А-ЯЁ-]/g, '').slice(0, 20);
    S.co.sel[c] = Object.assign({}, S.co.sel[c], { promo: v }); quote();
  };
  ACT.soon = function (b) { V.dialog(b.getAttribute('data-what'), 'Этот способ готовится. Когда он заработает, мы сообщим и обновим условия покупки. Сейчас выберите другой способ.', '', '<button type="button" class="vsl-btn vsl-btn--main" data-dlg-x>Понятно</button>'); };
  ACT.delOne = function (b, id) { setQty(id, 0, b).then(function () { toast('Товар удалён из корзины'); vCart(); }); };
  ACT.delSel = function () {
    var ids = []; S.co.q.groups.forEach(function (g) { g.items.forEach(function (i) { if (i.on) ids.push(i.pid); }); });
    if (!ids.length) { toast('Отметьте товары, которые хотите удалить'); return; }
    V.dialog('Удалить выбранные товары?', 'Из корзины уйдёт ' + ids.length + ' ' + V.pl(ids.length, 'товар', 'товара', 'товаров') + '.', '', '<button type="button" class="vsl-btn vsl-btn--danger" data-go data-del-ok>Удалить</button>' + V.CANCEL);
    document.querySelector('[data-del-ok]').addEventListener('click', function () {
      V.closeDialog();
      if (S.co.guest) { var c = localCart(); ids.forEach(function (i) { delete c[i]; }); jset(K.cart, c); sync('cart'); refreshCart().then(vCart); return; }
      post('cart-remove', { pids: ids }).then(function () { sync('cart'); refreshCart().then(vCart); });
    });
  };
  ACT.toFav = function (b, id) {
    var g = pid(b.getAttribute('data-g'));
    if (!S.fav[g]) toggleFav(g, b); setQty(id, 0, b).then(function () { toast('Перенесено в избранное'); vCart(); });
  };
  ACT.login = function () { needAuth('Войдите, чтобы оформить заказ', function () { vCart(); }); };
  ACT.order = function (b) {
    if (!S.me.auth) { ACT.login(); return; }
    if (b.getAttribute('data-empty')) { toast('Отметьте товары, которые хотите заказать', true); return; }
    var nm = (S.co.name != null ? S.co.name : (S.co.q.receiver && S.co.q.receiver.name) || '').trim();
    if (nm.length < 2) { var en = main.querySelector('[data-err-name]'), inp = main.querySelector('#vssRn'); if (en) { en.hidden = false; en.textContent = 'Укажите имя получателя'; } if (inp) { inp.setAttribute('aria-invalid', 'true'); inp.focus(); } return; }
    if (!S.co.agree) { var ab = main.querySelector('[data-agree-box]'); ab.classList.add('is-err'); ab.querySelector('input').focus(); toast('Отметьте согласие с условиями покупки и возврата', true); return; }
    S.co.key = S.co.key || idem();   /* ключ идемпотентности — один на попытку: повторный клик/повтор запроса не создаст второй заказ */
    busy(b, true); b.textContent = 'Оформляем…';
    post('checkout', { sel: S.co.sel, receiver: { name: nm.slice(0, 60) }, comment: (S.co.comment || '').slice(0, 300), agree: true, expect_total: S.co.q.totals.total, quote_id: S.co.q.quote_id, city: jget(K.city, '') }, { 'Idempotency-Key': S.co.key })
      .then(function (r) {
        busy(b, false); b.textContent = 'Заказать';
        if (!r.ok) {
          var c = V.errCode(r);
          if (c === 'PRICE_CHANGED' || c === 'STOCK') { S.co.key = null; S.co.q = r.data.error.details.quote; paintCo(); toast(c === 'STOCK' ? 'Часть товаров закончилась — проверьте корзину' : 'Цена или доставка изменились — проверьте итог', true); return; }
          if (c === 'CONSENT_REQUIRED') { S.co.agree = false; paintCo(); toast('Отметьте согласие с условиями', true); return; }
          ask(r, { EMPTY: 'Отметьте товары, которые хотите заказать', PHONE_REQUIRED: 'Подтвердите телефон в профиле — он нужен продавцу для связи' }); return;
        }
        var d = r.data; S.co = null; sync('cart'); refreshCart();
        if (d.pay && d.pay.need) { payOrder(null, d.checkout_id, CFG.base + 'done/' + d.checkout_id + '/'); return; }
        go(CFG.base + 'done/' + d.checkout_id + '/');
      });
  };
  function vDone(r) {
    main.innerHTML = skelRows();
    get('checkout-info', { id: r.id }).then(function (x) {
      if (!x.ok) { main.innerHTML = errBox(x); return; }
      var d = x.data;
      main.innerHTML = '<div class="vsl-panel" style="max-width:760px;margin:0 auto"><h1 class="vsl-h1">' + IC('check') + ' Заказ оформлен</h1><p class="vsl-sub">Мы передали ' + (d.orders.length > 1 ? d.orders.length + ' заказа продавцам' : 'заказ продавцу') + '. Продавец подтвердит его в течение 24 часов ' + V.q('vss_reserve') + ' — пришлём уведомление.</p>' +
        d.orders.map(function (o) { return '<div class="vsl-row"><div class="vsl-row__t">№ ' + E(o.number) + ' · ' + E(o.seller) + '</div><div class="vsl-row__x">' + E(o.items_n) + ' ' + V.pl(o.items_n, 'товар', 'товара', 'товаров') + ' · ' + rub(o.total) + ' · ' + E(o.pay_t) + ' · ' + E(o.delivery_t) + '</div><div class="vsl-row__a">' + a(CFG.acc + 'orders/?id=' + o.id, 'Открыть', 'vsl-btn vsl-btn--sm') + '</div></div>'; }).join('') +
        '<div class="vsl-note vsl-note--info" style="margin-top:12px"><span>Оплачивайте только продавцу — при получении или по счёту на реквизиты компании. Сотрудники ВикСейл и продавцы не просят переводить деньги на карту по ссылке из чата.</span></div>' +
        '<div class="vsl-acts" style="display:flex;gap:8px;flex-wrap:wrap">' + a(CFG.acc + 'orders/', 'Мои заказы', 'vsl-btn vsl-btn--main') + a('/', 'Продолжить покупки', 'vsl-btn') + '</div></div>';
    });
  }

  /* ---------- СРАВНЕНИЕ ---------- */
  function vCompare() {
    var ids = jget(K.cmp, []);
    if (!ids.length) { main.innerHTML = '<div class="vsl-empty"><b>Сравнивать пока нечего</b><span>Нажмите «Сравнить» на странице товара — до 4 товаров.</span>' + a('/', 'В магазин', 'vsl-btn') + '</div>'; return; }
    get('compare', { ids: ids.join(',') }).then(function (r) {
      if (!r.ok) { main.innerHTML = errBox(r); return; }
      var it = r.data.items || [], keys = []; it.forEach(function (p) { (p.attrs || []).forEach(function (x) { if (keys.indexOf(x[0]) < 0) keys.push(x[0]); }); });
      var val = function (p, k) { var f = (p.attrs || []).filter(function (x) { return x[0] === k; })[0]; return f ? f[1] : '—'; };
      main.innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Сравнение товаров</h1><button type="button" class="vsl-btn vsl-btn--ghost" data-act="cmpClear">Очистить сравнение</button></div><div class="vss-cmp vsl-panel"><table><tr><th></th>' +
        it.map(function (p) { return '<td>' + a(CFG.base + 'p/' + p.id + '/', '<img src="' + E(I(p.imgs[0])) + '" alt="" width="90" style="border-radius:10px">') + a(CFG.base + 'p/' + p.id + '/', E(p.title), 'vss-card__t') + '</td>'; }).join('') + '</tr>' +
        '<tr><th>Цена</th>' + it.map(function (p) { return '<td><b>' + rub(p.price) + '</b></td>'; }).join('') + '</tr><tr><th>Оценка</th>' + it.map(function (p) { return '<td>' + (p.reviews_n ? E(String(p.rating).replace('.', ',')) + ' ★' : '—') + '</td>'; }).join('') + '</tr>' +
        '<tr><th>Продавец</th>' + it.map(function (p) { return '<td>' + E(p.seller_name) + '</td>'; }).join('') + '</tr>' +
        keys.map(function (k) { return '<tr><th>' + E(k) + '</th>' + it.map(function (p) { return '<td>' + E(val(p, k)) + '</td>'; }).join('') + '</tr>'; }).join('') +
        '<tr><th></th>' + it.map(function (p) { return '<td><button type="button" class="vsl-btn vsl-btn--sm" data-act="cmpDel" data-id="' + E(p.id) + '">Убрать</button></td>'; }).join('') + '</tr></table></div>';
    });
  }
  ACT.cmpClear = function () { jset(K.cmp, []); vCompare(); toast('Сравнение очищено'); };
  ACT.cmpDel = function (b, id) { jset(K.cmp, jget(K.cmp, []).filter(function (x) { return x !== id; })); vCompare(); };

  /* ---------- ДОКУМЕНТЫ (на сайте — /pages/shop-terms/ и др.; в магазине — та же версия из админки) ---------- */
  function vDoc(r) {
    get('doc', { key: r.key }).then(function (x) {
      if (!x.ok) { main.innerHTML = errBox(x); return; }
      var d = x.data;
      main.innerHTML = '<article class="vss-doc vsl-panel"><h1 class="vsl-h1">' + E(d.title) + '</h1><p class="vsl-sub">Редакция от ' + E(V.date(d.version_date)) + '. Действует с ' + E(V.date(d.effective)) + '.</p>' +
        (d.sections || []).map(function (s) { return '<h2 id="' + E(s.id || '') + '">' + E(s.h) + '</h2>' + (s.p || []).map(function (p) { return '<p>' + E(p) + '</p>'; }).join(''); }).join('') + '</article>';
    });
  }

  /* ---------- КАБИНЕТ ПОКУПАТЕЛЯ /account/purchases/<вкладка>/ ---------- */
  var TABS = [['home', 'Главная', 'user'], ['orders', 'Заказы', 'truck'], ['purchases', 'Покупки', 'box'], ['favorites', 'Избранное', 'heart'], ['shops', 'Любимые магазины', 'star'],
    ['returns', 'Возвраты', 'arrow'], ['feedback', 'Отзывы и вопросы', 'chat'], ['receipts', 'Чеки', 'doc'], ['compare', 'Сравнение', 'chart']];
  function vAcc(r) {
    if (!S.me.auth) {
      main.innerHTML = '<div class="vsl-empty"><b>Покупки, заказы и избранное</b><span>Войдите, чтобы видеть заказы и оформлять покупки. Избранное и корзина из этого браузера сохранятся.</span><button type="button" class="vsl-btn vsl-btn--main" data-act="login">Войти</button></div>'; return;
    }
    var tab = TABS.some(function (t) { return t[0] === r.tab; }) ? r.tab : 'home';
    if (tab === 'compare') { go(CFG.base + 'compare/', true); return; }
    main.innerHTML = '<div class="vss-acc"><nav class="vss-anav" aria-label="Разделы покупок">' + TABS.map(function (t) {
      return '<a href="' + E(link(CFG.acc + (t[0] === 'home' ? '' : t[0] + '/'))) + '" data-nav' + (t[0] === tab ? ' aria-current="page"' : '') + '>' + IC(t[2]) + t[1] + '<span class="vss-anav__n" data-cnt="' + t[0] + '" hidden></span></a>';
    }).join('') + '</nav><div data-tab>' + skelRows() + '</div></div>';
    get('summary').then(function (x) {
      if (!x.ok) return; var c = x.data.counts || {};
      Object.keys(c).forEach(function (k) { var el = main.querySelector('[data-cnt=' + k + ']'); if (el && c[k]) { el.hidden = false; el.textContent = c[k]; } });
      S.me.orders_active = c.orders || 0; badges(); S.sum = x.data;
      if (tab === 'home') accHome(x.data);
    });
    if (tab !== 'home') ({ orders: accOrders, purchases: accPurchases, favorites: accFav, shops: accShops, returns: accReturns, feedback: accFeedback, receipts: accReceipts })[tab](r);
    document.title = TABS.filter(function (t) { return t[0] === tab; })[0][1] + ' — покупки на ВикСейл';
  }
  function tabBox() { return main.querySelector('[data-tab]'); }
  function accHome(d) {
    var c = d.counts || {}, t = function (href, n, label, act) { return act ? '<button type="button" class="vss-tile" data-act="' + act + '"><b>' + n + '</b><span>' + label + '</span></button>' : '<a class="vss-tile" href="' + E(link(href)) + '" data-nav><b>' + n + '</b><span>' + label + '</span></a>'; };
    tabBox().innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Покупки</h1></div>' +
      (c.wait_review ? '<div class="vsl-note vsl-note--info"><span>Ждут вашей оценки: ' + c.wait_review + ' ' + V.pl(c.wait_review, 'товар', 'товара', 'товаров') + '. Отзыв помогает другим покупателям.</span>' + a(CFG.acc + 'feedback/', 'Оценить', 'vsl-btn vsl-btn--sm') + '</div>' : '') +
      '<div class="vss-tiles4">' + t(CFG.acc + 'orders/', V.num(c.orders || 0), 'Активные заказы') + t(CFG.acc + 'purchases/', V.num(c.purchases || 0), 'Покупки') + t(CFG.acc + 'favorites/', V.num(c.favorites || 0), 'В избранном') +
      t(CFG.acc + 'shops/', V.num(c.shops || 0), 'Любимые магазины') + t(CFG.acc + 'returns/', V.num(c.returns || 0), 'Возвраты') + t(CFG.base + 'cart/', V.num(S.cartN), 'В корзине') + '</div>' +
      '<div class="vsl-panel"><h2 class="vsl-h2">Деньги и чеки</h2>' +
      '<div class="vsl-row"><div class="vsl-row__t">Кошелёк ВикСейл ' + V.q('vss_wallet') + '</div><div class="vsl-row__x">Баланс скрыт. Вход в раздел — с подтверждением кодом.</div><div class="vsl-row__a"><button type="button" class="vsl-btn vsl-btn--sm" data-act="wallet">' + IC('lock') + 'Открыть</button></div></div>' +
      '<div class="vsl-row"><div class="vsl-row__t">Чеки</div><div class="vsl-row__x">' + (S.stage === 3 ? 'Чеки за товары, оплаченные на сайте, и за услуги ВикСейл.' : 'Чеки за услуги ВикСейл. За товары чек выдаёт продавец при оплате.') + '</div><div class="vsl-row__a">' + a(CFG.acc + 'receipts/', 'Открыть', 'vsl-btn vsl-btn--sm') + '</div></div></div>' +
      '<div class="vsl-panel"><h2 class="vsl-h2">Помощь</h2><div class="vsl-row"><div class="vsl-row__t">Сообщения и поддержка</div><div class="vsl-row__x">Переписка с продавцами и службой поддержки ВикСейл.</div><div class="vsl-row__a"><a class="vsl-btn vsl-btn--sm" href="/account/messages/">Открыть</a></div></div>' +
      '<div class="vsl-row"><div class="vsl-row__t">Как вернуть товар</div><div class="vsl-row__x">7 дней на возврат товара надлежащего качества, товар с недостатком — в гарантийный срок.</div><div class="vsl-row__a"><a class="vsl-btn vsl-btn--sm" href="/pages/shop-terms/#return">Условия</a></div></div></div>';
  }
  ACT.wallet = function () {
    V.dialog('Вход в Кошелёк', 'Отправим код в SMS на подтверждённый номер. Без кода раздел с деньгами не откроется.',
      '<div class="vsl-field" data-code-box hidden><label class="vsl-label" for="vssCode">Код из SMS</label><input class="vsl-input" id="vssCode" inputmode="numeric" autocomplete="one-time-code" maxlength="6"><span class="vsl-err" data-err hidden></span></div>',
      '<button type="button" class="vsl-btn vsl-btn--main" data-go data-w-ok>Получить код</button>' + V.CANCEL);
    var d = document.getElementById('vslDlg'), step = 1, btn = d.querySelector('[data-w-ok]');
    btn.addEventListener('click', function () {
      var er = d.querySelector('[data-err]');
      if (step === 1) { V.busy(d, true); post('wallet-code', {}).then(function (r) { V.busy(d, false); if (!r.ok) { toast(V.msg(r), true); return; } step = 2; d.querySelector('[data-code-box]').hidden = false; btn.textContent = 'Открыть Кошелёк'; d.querySelector('#vssCode').focus(); toast('Код отправлен'); }); return; }
      var code = d.querySelector('#vssCode').value.replace(/\D/g, '');
      if (code.length !== 6 /* АУДИТ 19-10 — исправлено: код Кошелька 6 цифр */) { er.hidden = false; er.textContent = 'Введите код из SMS'; return; }
      V.busy(d, true);
      post('wallet-verify', { code: code }).then(function (r) { V.busy(d, false); if (!r.ok) { er.hidden = false; er.textContent = V.msg(r, { CODE_BAD: 'Неверный код', CODE_EXPIRED: 'Код устарел — запросите новый' }); return; } V.closeDialog(); if (window.VSS_DEMO_LOGIN) toast('В демо: откроется Кошелёк (пакет 10) — вход подтверждён на 15 минут'); else location.href = '/account/wallet/'; });
    });
  };
  var ST = { new: ['Ждёт подтверждения продавца', 'warn'], awaiting_payment: ['Ждёт оплаты', 'warn'], confirmed: ['Подтверждён продавцом', 'info'], packed: ['Собран', 'info'], shipped: ['Передан в доставку', 'info'], ready: ['Готов к выдаче', 'ok'], done: ['Получен', 'ok'], cancelled: ['Отменён', 'neu'] };
  var FLOW = ['new', 'confirmed', 'packed', 'shipped', 'ready', 'done'];
  function accOrders(r) {
    var seg = r.q.tab === 'archive' ? 'archive' : 'active', one = pid(r.q.id);
    tabBox().innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Заказы</h1></div><div class="vsl-seg" role="tablist" data-oseg><button type="button" class="vsl-seg__b" role="tab" data-tab="active">Текущие</button><button type="button" class="vsl-seg__b" role="tab" data-tab="archive">Архив</button></div><div data-list>' + skelRows() + '</div>';
    var sg = tabBox().querySelector('[data-oseg]'); V.paintSeg(sg, seg); V.bindSeg(sg, function (k) { go(CFG.acc + 'orders/' + (k === 'archive' ? '?tab=archive' : '')); });
    get('orders', { tab: seg }).then(function (x) {
      var box = tabBox().querySelector('[data-list]'); if (!x.ok) { box.innerHTML = errBox(x); return; }
      var it = x.data.items || [];
      box.innerHTML = it.length ? it.map(orderHtml).join('') : '<div class="vsl-empty"><b>' + (seg === 'active' ? 'Текущих заказов нет' : 'Архив пуст') + '</b><span>Здесь будут заказы — подскажем, когда их можно будет получить.</span>' + a(CFG.base + 'cart/', 'Перейти в корзину', 'vsl-btn') + '</div>';
      if (one) { var el = box.querySelector('[data-order="' + one + '"]'); if (el) { el.scrollIntoView({ block: 'start' }); el.style.borderColor = 'var(--acc)'; } }
      bindCallButtons(box, it);
    });
  }
  function orderHtml(o) {
    var st = ST[o.status] || [o.status, 'neu'], k = FLOW.indexOf(o.status);
    var acts = [];
    if (o.can_cancel) acts.push('<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-act="oCancel" data-id="' + E(o.id) + '">Отменить заказ</button>');
    if (o.can_receive) acts.push('<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--main" data-act="oGot" data-id="' + E(o.id) + '">Я получил заказ</button>');
    if (o.can_pay) acts.push('<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--main" data-act="oPay" data-id="' + E(o.id) + '">Оплатить</button>');
    if (o.can_return) acts.push('<button type="button" class="vsl-btn vsl-btn--sm" data-act="oReturn" data-id="' + E(o.id) + '">Вернуть товар</button>');
    if (o.can_review) acts.push(a(CFG.acc + 'feedback/', 'Оценить товары', 'vsl-btn vsl-btn--sm'));
    acts.push('<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-act="oRepeat" data-id="' + E(o.id) + '">Повторить заказ</button>');
    acts.push('<a class="vsl-btn vsl-btn--sm vsl-btn--ghost" href="/account/messages/?order=' + E(o.id) + '">' + IC('chat') + 'Написать продавцу</a><span data-call="' + E(o.id) + '"></span>');
    return '<article class="vss-ord" data-order="' + E(o.id) + '"><div class="vss-ord__h"><div><b>№ ' + E(o.number) + '</b> <span class="vsl-sub">от ' + E(V.date(o.date)) + ' · ' + a(CFG.base + 's/' + o.cid + '/', E(o.seller)) + '</span></div><span class="vsl-st vsl-st--' + st[1] + '">' + E(st[0]) + '</span></div>' +
      '<div class="vss-ord__ph">' + (o.items || []).map(function (i) { return a(CFG.base + 'p/' + i.group_id + '/?v=' + i.pid, '<img src="' + E(I(i.img)) + '" alt="' + E(i.title) + '" loading="lazy">'); }).join('') + '</div>' +
      '<p class="vsl-sub">' + (o.items || []).map(function (i) { return E(i.title) + (i.variant ? ' (' + E(i.variant) + ')' : '') + ' × ' + E(i.qty); }).join('; ') + '</p>' +
      '<p class="vsl-sub">' + E(o.delivery_t) + (o.date_get ? ' · ' + E(dayTxt(o.date_get)) : '') + ' · ' + E(o.pay_t) + ' · <b>' + rub(o.total) + '</b>' + (o.tracking ? ' · трек ' + E(o.tracking) : '') + '</p>' +
      (o.status === 'new' ? '<p class="vsl-sub">Продавец подтвердит до ' + E(V.dateTime(o.deadline)) + ', иначе заказ отменится сам ' + V.q('vss_reserve') + '</p>' : '') +
      (o.status !== 'cancelled' ? '<ol class="vss-tl">' + FLOW.map(function (f, i) { return '<li class="' + (i <= k ? 'on' : '') + '">' + E(ST[f][0]) + '</li>'; }).join('') + '</ol>' : '<p class="vsl-why vsl-why--info">' + E(o.cancel_reason || 'Заказ отменён') + '</p>') +
      (o.return_status ? '<p class="vsl-why vsl-why--info">Возврат: ' + E(o.return_status) + '</p>' : '') +
      '<div class="vss-ord__acts">' + acts.join('') + '</div></article>';
  }
  function bindCallButtons(box, list) {
    if (!window.vsCallButton) return;
    list.forEach(function (o) {
      var slot = box.querySelector('[data-call="' + o.id + '"]'); if (!slot) return;
      slot.replaceWith(window.vsCallButton.create({ id: 'o' + o.id, title: 'Заказ № ' + o.number, seller: o.seller, mode: o.call_mode || 'callback', mask: o.phone_mask || '', cls: 'vsl-btn vsl-btn--sm vsl-btn--ghost',
        auth: function () { return true; }, login: function (w, t) { t(); }, toast: toast, onWrite: function () { location.href = '/account/messages/?order=' + o.id; },
        api: { reveal: function () { return post('phone', { order_id: o.id }).then(function (r) { if (!r.ok) throw { message: V.msg(r) }; return r.data; }); },
          virtual: function () { return post('phone', { order_id: o.id, virtual: 1 }).then(function (r) { if (!r.ok) throw r; return r.data; }); },
          protected: function () { return post('call', { order_id: o.id }).then(function (r) { if (!r.ok) throw r; return r.data; }); },
          callback: function (id, d) { return post('callback', { order_id: o.id, when: d.when, note: d.note }).then(function (r) { if (!r.ok) throw r; return r.data; }); } } }));
    });
  }
  ACT.oCancel = function (b, id) {
    V.dialog('Отменить заказ?', 'Товар вернётся в продажу. Если вы уже заплатили продавцу напрямую — деньги возвращает продавец.',
      '<div class="vsl-opts">' + ['Передумал', 'Нашёл дешевле', 'Долго ждать подтверждения', 'Ошибся в заказе', 'Другое'].map(function (t, i) { return '<label class="vsl-opt' + (i ? '' : ' is-on') + '"><input type="radio" name="vssCr" value="' + i + '"' + (i ? '' : ' checked') + '> ' + t + '</label>'; }).join('') + '</div>',
      '<button type="button" class="vsl-btn vsl-btn--danger" data-go data-c-ok>Отменить заказ</button><button type="button" class="vsl-btn" data-dlg-x>Не отменять</button>');
    var d = document.getElementById('vslDlg');
    d.querySelector('[data-c-ok]').addEventListener('click', function () {
      V.busy(d, true);
      post('order-cancel', { id: id, reason: +d.querySelector('input:checked').value }).then(function (r) { V.busy(d, false); if (!r.ok) { toast(V.msg(r, { BAD_STATUS: 'Заказ уже передан в доставку — отменить нельзя, оформите возврат после получения' }), true); return; } V.closeDialog(); toast('Заказ отменён'); render(); });
    });
  };
  ACT.oGot = function (b, id) { busy(b, true); post('order-received', { id: id }).then(function (r) { busy(b, false); if (!r.ok) { ask(r); return; } toast('Отметили получение. Оцените товары — это займёт минуту'); render(); }); };
  /* АУДИТ-3 (О2): оплата товаров — только через банк-партнёра ВикСейл (сервер: order-pay → vssmPayStart). Касса 26 для товаров не используется. */
  function payOrder(orderId, checkoutId, fallback) {
    post('order-pay', orderId ? { id: orderId } : { checkout_id: checkoutId }).then(function (r) {
      if (r.ok && r.data && /^https:\/\//.test(String(r.data.confirm_url || ''))) { location.href = r.data.confirm_url; return; }
      var m = (r.data && r.data.error && r.data.error.message) || 'Оплата на сайте сейчас недоступна. Оплатите заказ при получении или по счёту продавца.';
      toast(m, true); if (fallback) go(fallback);
    });
  }
  ACT.oPay = function (b, id) { payOrder(id, null, null); };
  ACT.oRepeat = function (b, id) { busy(b, true); post('order-repeat', { id: id }).then(function (r) { busy(b, false); if (!r.ok) { ask(r); return; } sync('cart'); refreshCart(); toast(r.data.added ? 'Добавили в корзину: ' + r.data.added + ' ' + V.pl(r.data.added, 'товар', 'товара', 'товаров') : 'Этих товаров сейчас нет в наличии'); }); };
  var RR = [['not_fit', 'Не подошёл (размер, цвет, фасон)', 0], ['changed', 'Передумал', 0], ['defect', 'Брак или недостаток', 1], ['wrong', 'Привезли не тот товар или не всё', 1], ['damaged', 'Повреждён при доставке', 1]];
  ACT.oReturn = function (b, id) {
    get('order', { id: id }).then(function (x) {
      if (!x.ok) { ask(x); return; }
      var o = x.data;
      V.dialog('Возврат по заказу № ' + o.number, 'Товар надлежащего качества — 7 дней после получения (до ' + E(V.date(o.return_until)) + '), если сохранены вид и ярлыки. Товар с недостатком — в гарантийный срок. ' + V.q('vss_return'),
        '<fieldset class="vsl-field" style="border:0;padding:0"><legend class="vsl-label">Что возвращаете</legend>' + o.items.map(function (i) {
          return '<label class="vsl-chk"><input type="checkbox" data-ri="' + E(i.id) + '"' + (o.items.length === 1 ? ' checked' : '') + '> ' + E(i.title) + (i.variant ? ' (' + E(i.variant) + ')' : '') + ' · ' + E(i.qty) + ' шт</label>';
        }).join('') + '</fieldset>' +
        '<fieldset class="vsl-field" style="border:0;padding:0"><legend class="vsl-label">Причина</legend><div class="vsl-opts">' + RR.map(function (x, i) { return '<label class="vsl-opt' + (i ? '' : ' is-on') + '"><input type="radio" name="vssRr" value="' + x[0] + '"' + (i ? '' : ' checked') + '> ' + x[1] + '</label>'; }).join('') + '</div></fieldset>' +
        '<div class="vsl-field"><label class="vsl-label" for="vssRt">Опишите, что не так</label><textarea class="vsl-textarea" id="vssRt" rows="3" maxlength="1000" placeholder="Для брака и пересорта — обязательно"></textarea></div>' +
        '<div class="vsl-field"><span class="vsl-label">Фото (до 5, для брака — желательно)</span><label class="vsl-btn vsl-btn--sm" style="width:max-content">' + IC('img') + 'Добавить фото<input type="file" accept="image/jpeg,image/png,image/webp" multiple hidden data-rph></label><span class="vsl-sub" data-rph-n></span></div>' +
        '<p class="vsl-sub">Деньги вернёт продавец в течение 10 дней после получения возвращённого товара или требования — тем же способом, каким вы платили. Расходы на обратную доставку товара надлежащего качества могут быть удержаны (закон о защите прав потребителей, ст. 26.1).</p><span class="vsl-err" data-err hidden></span>',
        '<button type="button" class="vsl-btn vsl-btn--main" data-go data-r-ok>Отправить заявку</button>' + V.CANCEL);
      var d = document.getElementById('vslDlg'), files = [];
      d.querySelector('[data-rph]').addEventListener('change', function (e) { files = [].slice.call(e.target.files || []).filter(function (f) { return /^image\/(jpeg|png|webp)$/.test(f.type) && f.size <= 10485760; }).slice(0, 5); d.querySelector('[data-rph-n]').textContent = files.length ? 'Выбрано фото: ' + files.length : 'Подходят JPG, PNG, WebP до 10 МБ'; });
      d.querySelector('[data-r-ok]').addEventListener('click', function () {
        var er = d.querySelector('[data-err]'), items = [].slice.call(d.querySelectorAll('[data-ri]:checked')).map(function (c) { return { item_id: pid(c.getAttribute('data-ri')) }; });
        var rs = d.querySelector('[name=vssRr]:checked').value, txt = d.querySelector('#vssRt').value.trim(), need = RR.filter(function (x) { return x[0] === rs; })[0][2];
        if (!items.length) { er.hidden = false; er.textContent = 'Отметьте товар'; return; }
        if (need && txt.length < 10) { er.hidden = false; er.textContent = 'Опишите недостаток — от 10 знаков'; return; }
        V.busy(d, true);
        post('return-create', { order_id: o.id, items: items, reason: rs, text: txt.slice(0, 1000), photos_n: files.length }, { 'Idempotency-Key': idem() }).then(function (r) {
          V.busy(d, false);
          if (!r.ok) { er.hidden = false; er.textContent = V.msg(r, { RETURN_PERIOD: 'Срок возврата товара надлежащего качества прошёл. Если у товара недостаток — выберите «Брак или недостаток»', RETURN_EXISTS: 'По этому товару заявка уже есть' }); return; }
          V.closeDialog(); toast('Заявка отправлена продавцу — ответ в течение 5 дней'); go(CFG.acc + 'returns/');
        });
      });
    });
  };
  function accPurchases() {
    tabBox().innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Покупки</h1></div><div data-list>' + skelRows() + '</div>';
    get('purchases').then(function (x) {
      var box = tabBox().querySelector('[data-list]'); if (!x.ok) { box.innerHTML = errBox(x); return; }
      var it = x.data.items || [];
      box.innerHTML = it.length ? '<div class="vsl-panel vsl-rows">' + it.map(function (i) {
        return '<div class="vsl-row"><div class="vsl-row__t">' + a(CFG.base + 'p/' + i.group_id + '/?v=' + i.pid, E(i.title)) + '</div><div class="vsl-row__x">' + E(i.variant || '') + ' · получен ' + E(V.date(i.got)) + ' · ' + rub(i.price) + ' · ' + E(i.seller) + '</div>' +
          '<div class="vsl-row__a">' + (i.can_review ? a(CFG.acc + 'feedback/', 'Оценить', 'vsl-btn vsl-btn--sm') : '') + '<button type="button" class="vsl-btn vsl-btn--sm" data-act="add" data-id="' + E(i.pid) + '">Купить снова</button></div></div>';
      }).join('') + '</div>' : '<div class="vsl-empty"><b>Покупок пока нет</b><span>Здесь появятся товары из полученных заказов.</span>' + a('/', 'В магазин', 'vsl-btn') + '</div>';
    });
  }
  function accFav() {
    tabBox().innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Избранное</h1></div><div data-feed>' + skel(4) + '</div>';
    get('favorites').then(function (x) {
      var box = tabBox().querySelector('[data-feed]'); if (!x.ok) { box.innerHTML = errBox(x); return; }
      box.innerHTML = (x.data.items || []).length ? grid(x.data.items) : '<div class="vsl-empty"><b>В избранном пока пусто</b><span>Нажимайте ♡ на товарах — они сохранятся здесь и в любой вкладке.</span>' + a('/', 'Перейти в магазин', 'vsl-btn') + '</div>';
    });
  }
  function accShops() {
    tabBox().innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Любимые магазины</h1></div><div data-list>' + skelRows() + '</div>';
    get('shops').then(function (x) {
      var box = tabBox().querySelector('[data-list]'); if (!x.ok) { box.innerHTML = errBox(x); return; }
      var it = x.data.items || [];
      box.innerHTML = it.length ? '<div class="vss-shops">' + it.map(function (s) {
        return '<div class="vsl-card"><b>' + a(CFG.base + 's/' + s.id + '/', E(s.name)) + '</b><span class="vsl-sub">★ ' + E(String(s.rating).replace('.', ',')) + ' · ' + V.num(s.items) + ' ' + V.pl(s.items, 'товар', 'товара', 'товаров') + (s.fresh ? ' · новинок: ' + E(s.fresh) : '') + '</span>' +
          '<div style="display:flex;gap:8px">' + a(CFG.base + 's/' + s.id + '/', 'Открыть витрину', 'vsl-btn vsl-btn--sm') + '<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-act="unfollow" data-id="' + E(s.id) + '">Убрать</button></div></div>';
      }).join('') + '</div>' : '<div class="vsl-empty"><b>Любимых магазинов пока нет</b><span>На витрине продавца нажмите «В любимые магазины» — здесь появятся его новинки.</span>' + a('/', 'В магазин', 'vsl-btn') + '</div>';
    });
  }
  ACT.unfollow = function (b, id) { post('shop-follow', { cid: id, on: false }).then(function (r) { if (!r.ok) { ask(r); return; } toast('Магазин убран из любимых'); accShops(); }); };
  var RS = { new: ['Ждёт ответа продавца', 'warn'], seller_ok: ['Продавец согласен — отправьте товар', 'info'], seller_refused: ['Продавец отказал', 'bad'], dispute: ['Спор у ВикСейл', 'warn'], admin_ok: ['ВикСейл: требование обосновано', 'ok'], admin_refused: ['ВикСейл: отказано', 'bad'], refunded: ['Деньги возвращены', 'ok'], closed: ['Закрыт', 'neu'], cancelled: ['Отозвана вами', 'neu'] };
  function accReturns() {
    tabBox().innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Возвраты</h1>' + a(CFG.acc + 'orders/?tab=archive', 'Вернуть товар', 'vsl-btn') + '</div><div data-list>' + skelRows() + '</div>' +
      '<div class="vsl-panel"><h2 class="vsl-h2">Что и как можно вернуть</h2><p class="vsl-sub">Товар надлежащего качества — в течение 7 дней после получения, если сохранены вид, ярлыки и документ о покупке. Нельзя вернуть товар надлежащего качества, сделанный по вашим индивидуальным меркам или пожеланиям. Товар с недостатком — в гарантийный срок (если его нет — в течение двух лет). Деньги возвращает продавец в течение 10 дней. Если продавец не ответит за 5 дней или откажет — откройте спор, ВикСейл рассмотрит его за 10 дней.</p><a class="vsl-link" href="/pages/shop-terms/#return">Подробнее в условиях</a></div>';
    get('returns').then(function (x) {
      var box = tabBox().querySelector('[data-list]'); if (!x.ok) { box.innerHTML = errBox(x); return; }
      var it = x.data.items || [];
      box.innerHTML = it.length ? it.map(function (r) {
        var st = RS[r.status] || [r.status, 'neu'];
        return '<article class="vss-ord"><div class="vss-ord__h"><div><b>Заявка № ' + E(r.number) + '</b> <span class="vsl-sub">по заказу № ' + E(r.order_number) + ' · ' + E(r.seller) + ' · ' + E(V.date(r.date)) + '</span></div><span class="vsl-st vsl-st--' + st[1] + '">' + E(st[0]) + '</span></div>' +
          '<p class="vsl-sub">' + (r.items || []).map(function (i) { return E(i.title) + ' × ' + E(i.qty); }).join('; ') + ' · причина: ' + E(r.reason_t) + (r.refund ? ' · к возврату ' + rub(r.refund) : '') + '</p>' +
          (r.answer ? '<div class="vss-rev__ans"><b>' + E(r.answer_by) + ':</b> ' + E(r.answer) + '</div>' : '') + (r.deadline ? '<p class="vsl-sub">Ответ продавца — до ' + E(V.dateTime(r.deadline)) + '</p>' : '') +
          '<div class="vss-ord__acts">' + (r.can_dispute ? '<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--main" data-act="rDispute" data-id="' + E(r.id) + '">Открыть спор у ВикСейл</button>' : '') +
          (r.can_cancel ? '<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-act="rCancel" data-id="' + E(r.id) + '">Отозвать заявку</button>' : '') +
          (r.can_sent ? '<button type="button" class="vsl-btn vsl-btn--sm" data-act="rSent" data-id="' + E(r.id) + '">Я отправил товар</button>' : '') +
          '<a class="vsl-btn vsl-btn--sm vsl-btn--ghost" href="/account/messages/?return=' + E(r.id) + '">' + IC('chat') + 'Написать продавцу</a></div></article>';
      }).join('') : '<div class="vsl-empty"><b>Заявок на возврат нет</b><span>Если хотите что-то вернуть — откройте заказ и нажмите «Вернуть товар».</span></div>';
    });
  }
  ACT.rDispute = function (b, id) {
    V.dialog('Спор у ВикСейл', 'Модератор ВикСейл посмотрит заявку, переписку и фото и предложит решение в течение 10 дней. Решение ВикСейл не лишает вас права обратиться в суд.',
      '<div class="vsl-field"><label class="vsl-label" for="vssDt">Что пошло не так</label><textarea class="vsl-textarea" id="vssDt" rows="3" maxlength="1000"></textarea><span class="vsl-err" data-err hidden></span></div>',
      '<button type="button" class="vsl-btn vsl-btn--main" data-go data-d-ok>Открыть спор</button>' + V.CANCEL);
    var d = document.getElementById('vslDlg');
    d.querySelector('[data-d-ok]').addEventListener('click', function () {
      var t = d.querySelector('#vssDt').value.trim(), er = d.querySelector('[data-err]'); if (t.length < 10) { er.hidden = false; er.textContent = 'Опишите ситуацию — от 10 знаков'; return; }
      V.busy(d, true); post('return-dispute', { id: id, text: t }).then(function (r) { V.busy(d, false); if (!r.ok) { er.hidden = false; er.textContent = V.msg(r); return; } V.closeDialog(); toast('Спор открыт — модератор ответит в течение 10 дней'); accReturns(); });
    });
  };
  ACT.rCancel = function (b, id) { post('return-cancel', { id: id }).then(function (r) { if (!r.ok) { ask(r); return; } toast('Заявка отозвана'); accReturns(); }); };
  ACT.rSent = function (b, id) { post('return-sent', { id: id }).then(function (r) { if (!r.ok) { ask(r); return; } toast('Отметили отправку — продавец проверит товар'); accReturns(); }); };
  function accFeedback(r) {
    var seg = ['wait', 'reviews', 'questions'].indexOf(r.q.tab) >= 0 ? r.q.tab : 'wait';
    tabBox().innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Отзывы и вопросы</h1></div><div class="vsl-seg" role="tablist" data-fseg><button type="button" class="vsl-seg__b" role="tab" data-tab="wait">Ждут отзыва</button><button type="button" class="vsl-seg__b" role="tab" data-tab="reviews">Мои отзывы</button><button type="button" class="vsl-seg__b" role="tab" data-tab="questions">Мои вопросы</button></div><div data-list>' + skelRows() + '</div>';
    var sg = tabBox().querySelector('[data-fseg]'); V.paintSeg(sg, seg); V.bindSeg(sg, function (k) { go(CFG.acc + 'feedback/?tab=' + k); });
    get('feedback', { tab: seg }).then(function (x) {
      var box = tabBox().querySelector('[data-list]'); if (!x.ok) { box.innerHTML = errBox(x); return; }
      var it = x.data.items || [];
      if (!it.length) { box.innerHTML = '<div class="vsl-empty"><b>' + (seg === 'wait' ? 'Нечего оценивать' : seg === 'reviews' ? 'Отзывов пока нет' : 'Вопросов пока нет') + '</b><span>' + (seg === 'wait' ? 'Отзыв можно оставить после получения заказа.' : 'Здесь будет всё, что вы написали.') + '</span></div>'; return; }
      if (seg === 'wait') box.innerHTML = '<div class="vsl-panel vsl-rows">' + it.map(function (i) {
        return '<div class="vsl-row"><div class="vsl-row__t">' + E(i.title) + '</div><div class="vsl-row__x">' + E(i.variant || '') + ' · получен ' + E(V.date(i.got)) + '</div><div class="vsl-row__a"><button type="button" class="vsl-btn vsl-btn--sm vsl-btn--main" data-act="review" data-id="' + E(i.item_id) + '" data-t="' + E(i.title) + '">Оценить</button></div></div>';
      }).join('') + '</div>';
      else if (seg === 'reviews') box.innerHTML = it.map(function (rv) { return '<div class="vsl-panel"><p class="vss-var__t">' + E(rv.title) + ' · <span class="vsl-st vsl-st--' + (rv.status === 'published' ? 'ok">Опубликован' : rv.status === 'moderation' ? 'warn">На проверке' : 'bad">Не опубликован') + '</span></p>' + revHtml(rv) + '</div>'; }).join('');
      else box.innerHTML = it.map(function (q) { return '<div class="vsl-panel"><p class="vss-var__t">' + a(CFG.base + 'p/' + q.pid + '/', E(q.title)) + '</p><p>' + E(q.text) + '</p>' + (q.answer ? '<div class="vss-rev__ans"><b>Ответ продавца:</b> ' + E(q.answer) + '</div>' : '<p class="vsl-sub">Ждём ответа продавца</p>') + '</div>'; }).join('');
    });
  }
  ACT.review = function (b, id) {
    V.dialog('Отзыв: ' + b.getAttribute('data-t'), 'Отзыв увидят все покупатели. Не пишите телефоны, ссылки и данные других людей.',
      '<fieldset class="vsl-field" style="border:0;padding:0"><legend class="vsl-label">Оценка</legend><div class="vsl-opts" style="display:flex;gap:6px;flex-wrap:wrap">' + [5, 4, 3, 2, 1].map(function (n) { return '<label class="vsl-opt' + (n === 5 ? ' is-on' : '') + '"><input type="radio" name="vssRs" value="' + n + '"' + (n === 5 ? ' checked' : '') + '> ' + n + ' ★</label>'; }).join('') + '</div></fieldset>' +
      '<div class="vsl-field"><label class="vsl-label" for="vssRp">Достоинства</label><input class="vsl-input" id="vssRp" maxlength="300"></div>' +
      '<div class="vsl-field"><label class="vsl-label" for="vssRm">Недостатки</label><input class="vsl-input" id="vssRm" maxlength="300"></div>' +
      '<div class="vsl-field"><label class="vsl-label" for="vssRc">Комментарий</label><textarea class="vsl-textarea" id="vssRc" rows="3" maxlength="2000"></textarea></div>' +
      '<label class="vsl-chk"><input type="checkbox" id="vssRa"> Показать вместо имени «Покупатель»</label><span class="vsl-err" data-err hidden></span>',
      '<button type="button" class="vsl-btn vsl-btn--main" data-go data-rv-ok>Опубликовать</button>' + V.CANCEL);
    var d = document.getElementById('vslDlg');
    d.querySelector('[data-rv-ok]').addEventListener('click', function () {
      var er = d.querySelector('[data-err]'), body = { item_id: id, rating: +d.querySelector('[name=vssRs]:checked').value, plus: d.querySelector('#vssRp').value.trim(), minus: d.querySelector('#vssRm').value.trim(), text: d.querySelector('#vssRc').value.trim(), anon: d.querySelector('#vssRa').checked };
      if (body.rating < 4 && (body.minus + body.text).length < 10) { er.hidden = false; er.textContent = 'Расскажите, что не понравилось — продавцу важно это знать'; return; }
      V.busy(d, true);
      post('review-create', body).then(function (r) { V.busy(d, false); if (!r.ok) { er.hidden = false; er.textContent = V.msg(r, { REVIEW_EXISTS: 'Вы уже оценили эту покупку', NOT_RECEIVED: 'Отзыв можно оставить после получения', CONTACTS_IN_TEXT: 'Уберите телефон, почту или ссылку' }); return; } V.closeDialog(); toast('Спасибо! Отзыв появится после проверки'); go(CFG.acc + 'feedback/?tab=reviews'); });
    });
  };
  function accReceipts() {
    tabBox().innerHTML = '<div class="vsl-top"><h1 class="vsl-h1">Чеки</h1></div><div data-list>' + skelRows() + '</div>';
    get('receipts').then(function (x) {
      var box = tabBox().querySelector('[data-list]'); if (!x.ok) { box.innerHTML = errBox(x); return; }
      var d = x.data;
      box.innerHTML = (d.stage === 3 && (d.items || []).length ? '<div class="vsl-panel vsl-rows">' + d.items.map(function (c) {
        return '<div class="vsl-row"><div class="vsl-row__t">Чек № ' + E(c.number) + ' · ' + rub(c.sum) + '</div><div class="vsl-row__x">' + E(V.dateTime(c.date)) + ' · заказ № ' + E(c.order) + ' · продавец ' + E(c.supplier) + ' (ИНН ' + E(c.supplier_inn) + '), ВикСейл — агент</div><div class="vsl-row__a"><a class="vsl-btn vsl-btn--sm" href="/account/receipts/?order=' + E(c.order_id) + '">Открыть</a></div></div>';
      }).join('') + '</div>' : '<div class="vsl-note vsl-note--info"><span>' + (d.stage === 3 ? 'Чеков за товары пока нет.' : 'Сейчас за товары платят продавцу напрямую — кассовый чек выдаёт продавец при оплате (при получении или по счёту). Попросите его, если не получили.') + '</span></div>') +
        '<div class="vsl-panel"><div class="vsl-row"><div class="vsl-row__t">Чеки за услуги ВикСейл</div><div class="vsl-row__x">Продвижение, VIP, подписки — в разделе «Чеки» профиля.</div><div class="vsl-row__a"><a class="vsl-btn vsl-btn--sm" href="/account/receipts/">Открыть</a></div></div></div>';
    });
  }

  /* ---------- отрисовка по адресу ---------- */
  function render() {
    var r = parse(); S.view = r.v; root.classList.remove('has-mbar'); if (io) io.disconnect();
    var f = { home: vHome, list: vList, prod: vProd, seller: vSeller, cart: vCart, done: vDone, compare: vCompare, acc: vAcc, doc: vDoc }[r.v] || vHome;
    f(r); paintBack();
    if (r.v !== 'home' && r.v !== 'prod') { if (r.v !== 'list') document.title = 'Магазин ВикСейл'; }
    if (r.v === 'home') document.title = 'Магазин ВикСейл — товары от проверенных продавцов';
  }
  function boot(again) {
    return get('me').then(function (r) {
      if (r.ok) { S.me = r.data.me || { auth: false }; S.flags = r.data.flags || {}; S.stage = r.data.stage || 2; }
      return (S.me.auth ? mergeGuestCart() : Promise.resolve()).then(function () { return Promise.all([refreshCart(), loadFav()]); });
    }).then(function () { badges(); S.meKnown = true; paintBack(); if (again) render(); });
  }
  S.dense = V.store('vss_dense') === '1';
  frame(); boot().then(render).then(function () { setTimeout(glint, 700); });
  window.VSS = { reload: function () { return boot(true); }, sync: sync, version: '1.0' };
})();
