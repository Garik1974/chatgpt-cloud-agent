/* ВикСейл — пакет 59 «НОВЫЙ, полностью модернизированный дашборд — панель управления ВикСейл Admin». vs-dash.js v1.0 (16.10.2026)
   Без библиотек. Корень: <div class="vd" data-vd-root data-api="/api/v7/admin/dash" data-screen="today" data-role="owner"> + <script type="application/json" id="vdMenu">.
   Безопасность: данные выводятся ТОЛЬКО через textContent/атрибуты (никакого innerHTML из данных, eval, inline-обработчиков);
   ссылки — только свои пути (/admin…); запросы — same-origin + X-CSRF-Token из <meta name="csrf-token">. */
(function () {
  'use strict';
  if (window.VSDash) return;
  var D = document, root = D.querySelector('[data-vd-root]');
  if (!root) return;
  var API = root.getAttribute('data-api') || '/api/v7/admin/dash';
  var NOTIFY_API = root.getAttribute('data-notify-api') || '/api/v7/admin/notify';
  var BOTS_API = root.getAttribute('data-bots-api') || '/api/v7/admin/bots';
  var HELP = root.getAttribute('data-help') || '/admin2/help/';
  var DEMO = root.hasAttribute('data-demo');
  var ROLE = root.getAttribute('data-role') || 'owner';
  var VIEWAS = /^[a-z]{2,16}$/.test(root.getAttribute('data-viewas') || '') ? root.getAttribute('data-viewas') : '';   // 17.10: Владелец смотрит глазами роли (только просмотр)
  /* НАЛАДКА (17.10, решение Игоря): Администратор видит ВСЕ разделы для настройки, кроме кабинета Владельца и паролей. Зеркало VSDASH_SETUP_ADMIN_DENY (config59.php). */
  var SETUP_DENY = ['cabinet', 'owner_profile', 'owner_audit', 'owner_archive', 'fin_who', 'access', 'staff', 'team_edit', 'security', 'audit', 'messages', 'chat_archive', 'owner_vault', 'view_as', 'owner_req', 'social', 'mailings'];
  var REFRESH = Math.min(30, Math.max(15, parseInt(root.getAttribute('data-refresh') || '20', 10) || 20)) * 1000;
  var MENU = { groups: [] };
  try { MENU = JSON.parse((D.getElementById('vdMenu') || {}).textContent || '{"groups":[]}'); } catch (e) { MENU = { groups: [] }; }
  var ITEMS = []; MENU.groups.forEach(function (g) { (g.items || []).forEach(function (it) { it.group = g.key; ITEMS.push(it); }); });
  var BYKEY = {}; ITEMS.forEach(function (it) { BYKEY[it.key] = it; });
  var CAP = 'НОВЫЙ, полностью модернизированный дашборд — панель управления ВикСейл Admin';
  var state = { screen: root.getAttribute('data-screen') || '', badges: {}, timers: [], live: true, notifyLast: 0, seen: {} };
  var VD = window.VSDash = { go: go, toast: toast, refreshBadges: loadBadges, confirm: function (fn) { codeDialog('confirm', fn); } };

  /* geo-module-startup: defer scripts register cities/metro after the core. */
  var geoModulesReady = D.readyState === 'complete', geoPending = '';
  function waitForGeoModule(name) {
    if ((name !== 'cities' && name !== 'metro') || SCREENS[name]) return false;
    geoPending = name;
    if (!geoModulesReady) loading(content);
    else errorBox(content, { message: 'Не удалось загрузить раздел «' + (name === 'cities' ? 'Города' : 'Метро') + '». Обновите страницу, чтобы повторить загрузку.' }, function () { location.reload(); });
    return true;
  }
  function finishGeoModules() {
    if (geoModulesReady) return;
    geoModulesReady = true;
    if (geoPending && geoPending === scrName() && !SCREENS[geoPending]) render();
  }
  D.addEventListener('DOMContentLoaded', finishGeoModules, { once: true });
  window.addEventListener('load', finishGeoModules, { once: true });
  /* /geo-module-startup */

/* module-availability */
function showDisabledModule(name) {
  var flags = { lexicon: 'moder', avatars: 'avatar', analytics: 'growth', social: 'growth', yandex: 'growth', mailings: 'growth', seo: 'seo', connect: 'connect' };
  var flag = flags[name];
  if (!flag || root.getAttribute('data-' + flag + '-enabled') !== '0') return false;
  var box = D.createElement('div');
  box.className = 'vd-note vd-note--info';
  box.setAttribute('role', 'status');
  box.setAttribute('data-module-disabled', name);
  box.textContent = 'Этот модуль выключен в настройках сайта. Данные и действия станут доступны после его настройки и включения.';
  content.appendChild(box);
  return true;
}
/* /module-availability */

  /* ---------- 1. Мелкие помощники ---------- */
  var IC = {
    eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',   /* 17.10: «глазами роли» */
    pulse: 'M3 12h4l3-8 4 16 3-8h4', bell: 'M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0',
    megaphone: 'M3 11v3a1 1 0 0 0 1 1h3l5 4V6L7 10H4a1 1 0 0 0-1 1zM16 8a5 5 0 0 1 0 8', tag: 'M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8zM7.5 7.5h.01',
    list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01', car: 'M5 17h14M6 17v2M18 17v2M3 13l2-6h14l2 6v4H3zM7 13h.01M17 13h.01', play: 'M5 3l14 9-14 9V3z',
    shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z', doc: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h6',
    image: 'M3 5h18v14H3zM8.5 10a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM21 15l-5-5L5 19', clock: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 6v6l4 2',
    filter: 'M22 3H2l8 9.5V19l4 2v-8.5z', star: 'M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z', flag: 'M4 22V4M4 4h13l-2 4 2 4H4',
    bag: 'M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4zM3 6h18M16 10a4 4 0 0 1-8 0', box: 'M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8',
    scale: 'M12 3v18M5 21h14M6 7h12M6 7l-3 7h6zM18 7l-3 7h6z', check: 'M20 6L9 17l-5-5', store: 'M3 9l2-5h14l2 5M3 9v11h18V9M3 9h18M9 20v-6h6v6',
    sort: 'M3 6h18M6 12h12M10 18h4', power: 'M18.4 6.6a9 9 0 1 1-12.8 0M12 2v10', journal: 'M4 4h12a4 4 0 0 1 4 4v12H8a4 4 0 0 1-4-4zM8 8h8M8 12h8',
    users: 'M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM23 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8',
    chat: 'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z', archive: 'M21 8v13H3V8M1 3h22v5H1zM10 12h4', crown: 'M2 18h20M3 8l4 4 5-7 5 7 4-4-2 10H5z',
    gift: 'M20 12v10H4V12M2 7h20v5H2zM12 22V7M12 7H7.5a2.5 2.5 0 0 1 0-5C11 2 12 7 12 7zM12 7h4.5a2.5 2.5 0 0 0 0-5C13 2 12 7 12 7z',
    biz: 'M3 7h18v13H3zM16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2M3 13h18', phone: 'M7 2h10a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1zM11 18h2',
    ruble: 'M7 21V3h7a4.5 4.5 0 0 1 0 9H5M5 16h9', card: 'M2 5h20v14H2zM2 10h20M6 15h4', price: 'M12 1v22M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6',
    coin: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9 8h4.5a2 2 0 0 1 0 4H9V8zM9 12h5', plug: 'M9 2v6M15 2v6M6 8h12v4a6 6 0 0 1-12 0zM12 18v4',
    cards: 'M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3zM13 13h8v8h-8z', cursor: 'M4 4l7 17 2.5-7.5L21 11z', chart: 'M3 3v18h18M7 16l4-5 3 3 5-7',
    share: 'M18 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8.6 13.5l6.8 4M15.4 6.5l-6.8 4',
    search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3', mail: 'M3 5h18v14H3zM3 6l9 7 9-7',
    link: 'M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7',
    folder: 'M3 6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z', pen: 'M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',
    help: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01', news: 'M4 4h13v16H6a2 2 0 0 1-2-2zM17 8h3v10a2 2 0 0 1-2 2M8 8h5M8 12h5M8 16h3',
    'case': 'M3 7h18v13H3zM8 7V4h8v3', game: 'M6 11h4M8 9v4M15 12h.01M18 10h.01M17 5H7a5 5 0 0 0-5 5v3a4 4 0 0 0 7 2.6l.6-.6h4.8l.6.6A4 4 0 0 0 22 13v-3a5 5 0 0 0-5-5z',
    smile: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM8 14s1.5 2 4 2 4-2 4-2M9 9h.01M15 9h.01', globe: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20',
    city: 'M3 21h18M5 21V7l6-4v18M19 21V11l-8-4M9 9h.01M9 13h.01M9 17h.01', metro: 'M12 2a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM7 15l2.5-7L12 12l2.5-4L17 15',
    bot: 'M12 8V4H8M4 8h16v12H4zM2 14h2M20 14h2M9 13v2M15 13v2', sliders: 'M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6',
    cpu: 'M5 5h14v14H5zM9 9h6v6H9zM9 1v4M15 1v4M9 19v4M15 19v4M1 9h4M1 15h4M19 9h4M19 15h4', gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19 12l2-1-1-3-2 .2-1.3-1.3L17 5l-3-1-1 2h-2L10 4 7 5l.3 2L6 8.3 4 8 3 11l2 1v2l-2 1 1 3 2-.2 1.3 1.3L7 20l3 1 1-2h2l1 2 3-1-.3-2 1.3-1.3 2 .3 1-3-2-1z',
    sms: 'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2zM8 9h8M8 13h5', key: 'M15 7a4 4 0 1 1-3.5 6L4 20.5V23h3v-2h2v-2h2l1.5-1.5A4 4 0 0 1 15 7zM16 8h.01',
    layers: 'M12 2l10 5-10 5L2 7zM2 17l10 5 10-5M2 12l10 5 10-5', map: 'M1 6v16l7-4 8 4 7-4V2l-7 4-8-4zM8 2v16M16 6v16',
    menu: 'M3 6h18M3 12h18M3 18h18', x: 'M18 6L6 18M6 6l12 12', chev: 'M6 9l6 6 6-6', left: 'M15 18l-6-6 6-6', right: 'M9 18l6-6-6-6',
    sun: 'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
    moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z', back: 'M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3', ext: 'M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6M15 3h6v6M10 14L21 3',
    home: 'M3 10l9-7 9 7v11H3z', exit: 'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9', refresh: 'M21 2v6h-6M3 12a9 9 0 0 1 15-6.7L21 8M3 22v-6h6M21 12a9 9 0 0 1-15 6.7L3 16',
    upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12', trash: 'M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6', plus: 'M12 5v14M5 12h14',
    tool: 'M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9z', pin: 'M12 22s-7-6.5-7-12a7 7 0 0 1 14 0c0 5.5-7 12-7 12zM12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4z'
  };
  function svg(name) {
    var s = D.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
    var p = D.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', IC[name] || IC.doc); s.appendChild(p); return s;
  }
  /** h('div.vd-card', {attrs}, [children|text]) — всё через textContent, без innerHTML */
  function h(sel, attrs, kids) {
    var m = sel.split('.'), el = D.createElement(m[0] || 'div');
    if (m.length > 1) el.className = m.slice(1).join(' ');
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k]; if (v == null || v === false) return;
      if (k === 'text') el.textContent = String(v);
      else if (k === 'on') Object.keys(v).forEach(function (ev) { el.addEventListener(ev, v[ev]); });
      else if (k === 'cls') el.className += (el.className ? ' ' : '') + v;
      else if (k === 'value') el.value = v;
      else if (k === 'checked') el.checked = !!v;
      else if (k === 'disabled') el.disabled = !!v;
      else el.setAttribute(k, v === true ? '' : String(v));
    });
    add(el, kids); return el;
  }
  function add(el, kids) {
    if (kids == null) return el;
    if (!Array.isArray(kids)) kids = [kids];
    kids.forEach(function (k) { if (k == null || k === false) return; el.appendChild(typeof k === 'string' || typeof k === 'number' ? D.createTextNode(String(k)) : k); });
    return el;
  }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }
  function fmt(n) { n = Number(n) || 0; return n.toLocaleString('ru-RU'); }
  function rub(kop) { return (Math.round((Number(kop) || 0) / 100)).toLocaleString('ru-RU') + ' ₽'; }
  function dur(sec) { sec = Math.max(0, Math.round(sec || 0)); var m = Math.floor(sec / 60), s = sec % 60; return m + ' мин ' + (s < 10 ? '0' : '') + s + ' с'; }
  function badgeText(n) { n = Number(n) || 0; return n > 99 ? '99+' : String(n); }
  function badge(n, big) { var b = h('span.vd-badge' + (big ? '.vd-badge--big' : ''), { 'data-n': String(Number(n) || 0), 'aria-label': (Number(n) || 0) + ' требуют внимания' }); b.textContent = (Number(n) || 0) > 0 ? badgeText(n) : ''; return b; }
  function safePath(u) { u = String(u || ''); return /^\/(admin2?|account|pages)(\/|\?|$)[A-Za-z0-9\/_\-.?=&%#]*$/.test(u) ? u : ''; }
  function csrf() { var m = D.querySelector('meta[name="csrf-token"]'); return m ? m.getAttribute('content') : ''; }
  function finOk() { var g = state.badges && state.badges.gate; if (g && g.fin_allowed != null) return !!g.fin_allowed; return ROLE === 'owner' || ROLE === 'accountant' || (ROLE === 'admin' && root.getAttribute('data-fin') !== '0'); }
  function setupOn() { var g = state.badges && state.badges.gate; return g && g.setup != null ? !!g.setup : root.getAttribute('data-setup') === '1'; }
  function can(roles, key) { return !roles || roles.indexOf('all') > -1 || roles.indexOf(ROLE) > -1 || ROLE === 'owner' || (ROLE === 'admin' && !!key && SETUP_DENY.indexOf(key) < 0 && setupOn()); }   // + наладка (17.10)

  /* статус единого цвета: on — зелёный, wait — янтарный, off — серо-голубой, bad — красный, broken — красный мигает */
  var ST_LABEL = { on: 'работает', wait: 'ожидает', off: 'выключено', bad: 'отклонено', broken: 'сломано — мигает' };
  function status(kind, text) { return h('span.vs-status.vs-status--' + (ST_LABEL[kind] ? kind : 'off'), { text: text || ST_LABEL[kind] || '' }); }

  /* ---------- 2. Запросы ---------- */
  function req(url, opt) {
    opt = opt || {};
    var o = { method: opt.method || 'GET', credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (opt.body !== undefined) {
      if (opt.body instanceof FormData) o.body = opt.body; else { o.body = JSON.stringify(opt.body); o.headers['Content-Type'] = 'application/json'; }
      o.headers['X-CSRF-Token'] = csrf();
    }
    return fetch(url, o).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok || j.error) { var e = new Error((j.error && j.error.message) || 'Не получилось. Попробуйте ещё раз'); e.code = (j.error && j.error.code) || r.status; throw e; }
        return j;
      });
    });
  }
  function qs(p) { var a = []; Object.keys(p || {}).forEach(function (k) { if (p[k] !== '' && p[k] != null) a.push(encodeURIComponent(k) + '=' + encodeURIComponent(p[k])); }); return a.join('&'); }
  function get(action, p) { return req(API + '?action=' + encodeURIComponent(action) + (p ? '&' + qs(p) : '')); }
  function post(action, body) {
    return req(API + '?action=' + encodeURIComponent(action), { method: 'POST', body: body || {} }).catch(function (e) {
      if (e.code !== 'CONFIRM_REQUIRED') throw e;
      return new Promise(function (ok, no) {                                            // закон Игоря: важные действия — только кодом на почту Владельца/Бухгалтера
        var close = dialog('Подтвердите кодом из письма', codeBox('confirm', function () { close(); post(action, body).then(ok, no); }), [{ t: 'Отмена', fn: function () { no(new Error('Действие отменено')); } }]);
      });
    });
  }
  function fail(e) { toast(e && e.message ? e.message : 'Не получилось. Попробуйте ещё раз'); }

  /* ---------- 3. Тосты, окна, подсказки «?» ---------- */
  var toasts = h('div.vd-toasts', { role: 'status', 'aria-live': 'polite' });
  function toast(text, actText, act) {
    var t = h('div.vd-toast', null, [h('span', { text: text })]);
    if (actText) t.appendChild(h('button.vd-btn.vd-btn--sm', { type: 'button', text: actText, on: { click: function () { t.remove(); act(); } } }));
    toasts.appendChild(t); setTimeout(function () { if (t.parentNode) t.remove(); }, 6500);
  }
  var lastFocus = null;
  function dialog(title, body, buttons) {
    lastFocus = D.activeElement;
    var ovl = h('div.vd-ovl', { role: 'presentation' });
    var close = function () { ovl.remove(); D.removeEventListener('keydown', esc); if (lastFocus && lastFocus.focus) lastFocus.focus(); };
    var esc = function (e) { if (e.key === 'Escape') close(); };
    var dlg = h('div.vd-dlg', { role: 'dialog', 'aria-modal': 'true', 'aria-label': title }, [
      h('div.vd-dlg__h', null, [h('h2', { text: title }), h('button.vd-btn.vd-btn--ghost.vd-btn--ic', { type: 'button', 'aria-label': 'Закрыть', on: { click: close } }, svg('x'))]),
      body,
      h('div.vd-dlg__f', null, (buttons || [{ t: 'Закрыть' }]).map(function (b) {
        return h('button.vd-btn' + (b.main ? '.vd-btn--main' : '') + (b.bad ? '.vd-btn--bad' : ''), { type: 'button', text: b.t, on: { click: function () { if (!b.fn || b.fn(close) !== false) close(); } } });
      }))
    ]);
    ovl.appendChild(dlg); ovl.addEventListener('click', function (e) { if (e.target === ovl) close(); });
    root.appendChild(ovl); D.addEventListener('keydown', esc);
    var f = dlg.querySelector('input,select,textarea,button'); if (f) f.focus();
    return close;
  }
  /* подсказка «?»: наведение открывает, держится пока курсор на «?» или на окне, закрытие через ~200 мс; телефон — по нажатию; Esc закрывает */
  var HINTS = {
    setup_mode: ['Режим наладки', 'Пока идёт наладка сайта: все сотрудники входят без кода из письма, а Администратор видит ВСЕ разделы для настройки — кроме кабинета Владельца (профиль, журналы и архивы, «Кто что делал», хранилище дел проверок), паролей, ролей и «Безопасности входа». Каждое его действие — в журнале. Включает и выключает ТОЛЬКО Владелец; выключение — с паролем. После выключения: вход с кодом, Администратору — только его разделы и пропуска.'],
    view_as: ['Посмотреть глазами роли', 'Только у Владельца. Выберите роль — админка откроется так, как её видит этот сотрудник: его меню, его разделы, без сумм там, где ему их не положено. Это ТОЛЬКО просмотр: кнопки сохранения, выгрузки и письма отключены (сервер их не выполнит). Начало и конец просмотра записываются в журнал Владельца. Через 30 минут просмотр закончится сам; вернуться раньше — кнопка «Вернуться к себе» в полосе сверху.'],
    admins: ['Администрация', 'Кто есть кто в команде и что каждый делает — коротко. Имена хранит база, состав меняет Владелец в «Сотрудники и роли».'],
    roles: ['Роли сотрудников', 'Бухгалтер — финансовый директор: деньги, цены и тарифы, ключи, реквизиты, банки, доставка и Манго (с кодом из письма), ответы по оплатам и документам в «Переписке» и «Жалобах», проверка компаний, пароли сотрудников. Каждое действие — в журнал Владельца.'],
    today: ['Сегодня', 'Живая сводка сайта. Автообновление работает, пока вкладка открыта; интервал указан рядом с временем обновления. Плитки ведут к связанным разделам, а «Проблемы» прокручивает к списку ниже. Тире означает, что данные недоступны.'],
    online: ['Сейчас на сайте', 'Сколько людей открывали страницы за последние 5 минут. Гости — без входа, вошедшие — с входом в кабинет. Без сетевых адресов и без слежки: только обезличенная метка сессии.'],
    avg: ['Среднее время на сайте', 'Берётся из счётчика посещаемости (пакет 57) — только у тех, кто разрешил аналитику. Задержка до 5 минут.'],
    sus: ['Много объявлений с одного места', 'Если с одного устройства/сети или одного аккаунта за день подано много объявлений — это может быть спам или перекупщик. Проверьте и при необходимости ограничьте.'],
    clicks: ['Клики по рекламе', 'Переходы по рекламным карточкам и баннерам: какая кампания и на какой сайт ведёт ссылка. Подозрительные переходы отсеиваются и не списывают бюджет.'],
    orders: ['Оплаченных заказов', 'Сколько заказов оплачено сегодня — только количество. Все суммы — в «Финансах → Сводка» (видят Владелец и Бухгалтер).'],
    badge: ['Красный счётчик', 'Сколько заявок и проблем ждут в разделе: заявки из колокольчика, сломанные боты этого раздела и очередь на проверку. Пропадает, когда всё разобрано.'],
    bots: ['Все боты', 'Каждый робот сайта: за что отвечает, когда работает и где находится его раздел. Лампочка: зелёная — работает, янтарная — ждёт запуска, серо-голубая — выключен, красная мигает — сломан.'],
    fix: ['Починить', 'Перезапускает бота. Если не помогло — главный бот откатит его на последнюю рабочую версию и позовёт людей. Код сам не меняется.'],
    modbots: ['Боты-модераторы', 'Здесь настраиваются роботы, которые проверяют тексты и фото: слова-триггеры, исключения, строгость и что делать при срабатывании.'],
    sens: ['Чувствительность', '1 — мягко (ловит только явное), 5 — строго (ловит больше, но чаще отправляет на ручную проверку).'],
    onhit: ['Что делать при срабатывании', 'Действие робота, когда он нашёл нарушение. «На проверку» — самый безопасный вариант: решает человек.'],
    words: ['Слова-триггеры', 'Слова и фразы, на которые реагирует бот. Можно добавлять по одному, списком через запятую или загрузить файлом .txt/.csv (по одному слову в строке).'],
    except: ['Исключения', 'Слова, которые никогда не считаются нарушением, даже если похожи на запретные (например, «команда», «оскорбление» в цитате правил).'],
    clients: ['Клиенты', 'Каждый, кто зарегистрировался, попадает сюда сам. Все прежние пользователи перенесены разовым скриптом. Бот бухгалтера каждую минуту сверяет, что никто не потерялся.'],
    statuses: ['Цвета статусов', 'Зелёный — активно/работает. Янтарный — на модерации/ожидает. Серо-голубой — выключено/черновик. Красный — истекло/отклонено; мигает — сломано.'],
    view: ['Новый и прежний вид', 'Новый дашборд работает рядом со старой админкой на тех же данных. Переключиться можно в любой момент — ничего не теряется.'],
    plate: ['Затирка номеров', 'Робот закрывает номера автомобилей на фото. Ключи распознавания — в пуле: если один исчерпан, берётся следующий.'],
    bgpat: ['Узор на фоне', 'Лёгкий кофейный узор из рисунков вещей (как обои в мессенджере) — только в светлой теме и только там, где он помогает настроению: главная, вход и регистрация, «Помощь» и «О компании», витрины магазина и бизнеса, промо, пустые состояния. На выдаче с фильтрами, в объявлении, оплате, чатах, формах подачи и в админке узора нет — там важнее читать. Выключили — узор пропадает везде сразу, страницы не меняются. Тёмная тема — без узора.'],
    finance: ['Финансы', 'Всё про деньги в одном месте: платёжные системы, бухгалтерия, клиенты, тарифы, ВикКойны, касса, доходы рекламы, доставка. Видят только Владелец и Бухгалтер. Вход — один код на почту на всю категорию; 30 минут без действий — снова код.'],
    dim: ['Яркость светлой темы', 'Если светлая тема слишком яркая — притушите. Фон и карточки станут мягче, текст останется чётким. Запоминается в вашем профиле.'],
    login: ['Вход в админку', 'Логин и пароль — те же, что в прежней админке. Когда режим наладки выключен, после пароля придёт код на вашу почту. Забыли пароль — обратитесь к Владельцу или Бухгалтеру.'],
    confirm: ['Подтверждение кодом', 'Смена паролей, почт, ролей, ключей, реквизитов, банков и доставки подтверждается кодом на почту Владельца (или Бухгалтера, если меняет он). Пока идёт наладка — без кода.'],
    secret: ['Ключ хранится зашифрованным', 'Поле пустое специально: ключ не показывается. Оставьте пустым — сохранится текущий. Новый ключ сохраняется в зашифрованном виде.']
  };
  var pop = null, popT = 0, popFor = null;
  function closePop() { clearTimeout(popT); if (pop) { pop.remove(); pop = null; } if (popFor) popFor.setAttribute('aria-expanded', 'false'); popFor = null; }
  function openPop(btn) {
    var k = btn.getAttribute('data-q'), hint = HINTS[k] || [btn.getAttribute('aria-label') || 'Подсказка', btn.getAttribute('data-text') || ''];
    closePop(); popFor = btn; btn.setAttribute('aria-expanded', 'true');
    pop = h('div.vd-pop', { role: 'tooltip', id: 'vdPop' }, [
      h('button.vd-pop__x', { type: 'button', 'aria-label': 'Закрыть', text: '×', on: { click: closePop } }),
      h('b', { text: hint[0] }), h('p', { text: hint[1] }),
      h('a', { href: (btn.getAttribute('data-help') || HELP) + '#' + encodeURIComponent(k), target: DEMO ? '_blank' : null, rel: DEMO ? 'noopener noreferrer' : null, text: 'Подробнее →' })
    ]);
    pop.addEventListener('mouseenter', function () { clearTimeout(popT); });
    pop.addEventListener('mouseleave', function () { if (btn.__tch) return; clearTimeout(popT); popT = setTimeout(function () { if (popFor === btn) closePop(); }, 200); });   // касание: закрывают «×», повторное касание или касание мимо
    root.appendChild(pop);
    var r = btn.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
    var x = Math.min(Math.max(12, r.left + r.width / 2 - pw / 2), innerWidth - pw - 12), y = r.bottom + 8;
    if (y + ph > innerHeight - 8) y = Math.max(8, r.top - ph - 8);
    pop.style.left = x + 'px'; pop.style.top = y + 'px';
  }
  function q(key, label) {
    var b = h('button.vd-q', { type: 'button', 'data-q': key, 'aria-label': label || ('Что это: ' + ((HINTS[key] || [''])[0])), 'aria-expanded': 'false', 'aria-describedby': 'vdPop', text: '?' });
    var touch = false;
    b.addEventListener('touchstart', function () { touch = true; }, { passive: true });
    b.addEventListener('mouseenter', function () { if (!touch) { clearTimeout(popT); if (popFor !== b) { openPop(b); b.__at = Date.now(); } } });
    b.addEventListener('mouseleave', function () { if (touch) return; clearTimeout(popT); popT = setTimeout(function () { if (popFor === b) closePop(); }, 200); });   // 17.10: таймер закрывает только свою подсказку
    b.addEventListener('focus', function () { if (popFor !== b) { openPop(b); b.__at = Date.now(); } });
    b.addEventListener('blur', function () { popT = setTimeout(function () { if (pop && popFor === b && !pop.contains(D.activeElement)) closePop(); }, 200); });   // 17.10: не закрывать подсказку соседнего «?»
    b.addEventListener('click', function (e) { e.preventDefault(); b.__tch = touch; if (popFor === b) { if (Date.now() - (b.__at || 0) > 600) closePop(); } else { openPop(b); b.__at = Date.now(); } });   // 17.10: касание на телефоне = фокус + нажатие — не закрывать сразу
    return b;
  }
  D.addEventListener('keydown', function (e) { if (e.key === 'Escape') { closePop(); closeDrawer(); root.classList.remove('is-menu'); } });
  D.addEventListener('click', function (e) { if (pop && !pop.contains(e.target) && !(popFor && popFor.contains(e.target))) closePop(); });

  /* ---------- 4. Компоненты: вкладки без обрезки, плитки, таблица, переключатель ---------- */
  function tabs(list, active, onChange, label) {
    var inn = h('div.vd-tabs__in', { role: 'tablist', 'aria-label': label || 'Вкладки' });
    var left = h('button.vd-tabs__ar', { type: 'button', 'aria-label': 'Прокрутить вкладки влево' }, svg('left'));
    var right = h('button.vd-tabs__ar', { type: 'button', 'aria-label': 'Прокрутить вкладки вправо' }, svg('right'));
    var wrap = h('div.vd-tabs', null, [left, inn, right]);
    list.forEach(function (t) {
      var b = h('button.vd-tab', { type: 'button', role: 'tab', 'aria-selected': t[0] === active ? 'true' : 'false', 'data-tab': t[0] }, [t[1]]);
      if (t[2]) b.appendChild(badge(t[2]));
      b.addEventListener('click', function () {
        [].forEach.call(inn.children, function (x) { x.setAttribute('aria-selected', x === b ? 'true' : 'false'); });
        b.scrollIntoView({ block: 'nearest', inline: 'nearest' }); onChange(t[0]);
      });
      inn.appendChild(b);
    });
    function upd() {
      var ovf = inn.scrollWidth > inn.clientWidth + 2; wrap.classList.toggle('is-ovf', ovf);
      left.disabled = inn.scrollLeft <= 2; right.disabled = inn.scrollLeft + inn.clientWidth >= inn.scrollWidth - 2;
    }
    var tabUpdatePending = false;
    function scheduleTabsUpdate() {
      if (tabUpdatePending) return;
      tabUpdatePending = true;
      requestAnimationFrame(function () { tabUpdatePending = false; upd(); });
    }
    left.addEventListener('click', function () { inn.scrollLeft -= inn.clientWidth * 0.7; });
    right.addEventListener('click', function () { inn.scrollLeft += inn.clientWidth * 0.7; });
    inn.addEventListener('scroll', upd, { passive: true });
    if (window.ResizeObserver) new ResizeObserver(scheduleTabsUpdate).observe(inn); else window.addEventListener('resize', scheduleTabsUpdate);
    setTimeout(function () { upd(); var a = inn.querySelector('[aria-selected=true]'); if (a && inn.scrollWidth > inn.clientWidth) inn.scrollLeft = a.offsetLeft - 40; }, 0);
    return wrap;
  }
  function tile(label, value, sub, opt) {
    opt = opt || {};
    var t = h((opt.go ? 'button' : 'div') + '.vd-tile' + (opt.go ? '' : '.vd-tile--static') + (opt.tone ? '.vd-tile--' + opt.tone : ''), opt.go ? { type: 'button', 'aria-label': label + ': ' + value + (sub ? ', ' + sub : '') } : { role: 'group', 'aria-label': label + ': ' + value + (sub ? ', ' + sub : '') }, [   // аудит 17.10: плитка без действия — не кнопка (нет «пустых» кнопок)
      h('span.vd-tile__l', null, [opt.ic ? svg(opt.ic) : null, label, opt.badge ? badge(opt.badge) : null]),
      h('span.vd-tile__v', { text: value }), sub ? h('span.vd-tile__s', { text: sub }) : null
    ]);
    if (opt.go) t.addEventListener('click', function () { opt.go(); });
    return t;
  }
  function sw(on, label, onChange, opt) {
    opt = opt || {};
    var inp = h('input', { type: 'checkbox', role: 'switch', 'aria-label': label, checked: on, disabled: opt.disabled });
    inp.addEventListener('change', function () { var v = inp.checked; if (onChange) onChange(v, function (ok) { if (ok === false) inp.checked = !v; }); });
    return h('label.vsl-switch' + (opt.locked ? '.is-locked' : ''), null, [inp, h('i')]);
  }
  function swRow(title, sub, on, onChange, opt) { return h('div.vd-swrow', null, [h('div.vd-swrow__t', null, [h('span', { text: title }), sub ? h('small', { text: sub }) : null]), sw(on, title, onChange, opt)]); }
  /** таблица: cols = [{t:'Заголовок', k:'key' | f:(row)=>Node|string, cls}], rows */
  function table(cols, rows, opt) {
    opt = opt || {};
    var thead = h('tr', null, cols.map(function (c) { return h('th', { scope: 'col', text: c.t || '' }); }));
    var tb = h('tbody');
    if (!rows.length) tb.appendChild(h('tr', null, h('td', { colspan: String(cols.length), cls: 'vd-mute', text: opt.empty || 'Ничего не найдено по заданным фильтрам.' })));
    rows.forEach(function (r) {
      tb.appendChild(h('tr', null, cols.map(function (c) {
        var v = c.f ? c.f(r) : r[c.k]; var td = h('td' + (c.cls ? '.' + c.cls : ''));
        add(td, v == null ? '—' : (typeof v === 'object' ? v : String(v))); return td;
      })));
    });
    return h('div.vd-tw', null, h('table.vd-table', { style: opt.min ? 'min-width:' + opt.min + 'px' : null }, [h('thead', null, thead), tb]));
  }
  function card(title, kids, opt) {
    opt = opt || {};
    var hd = h('div.vd-card__h', null, [h('h2', { text: title }), opt.q ? q(opt.q) : null, h('span.vd-sp'), opt.right || null]);
    return h('section.vd-card', { 'aria-label': title }, [hd].concat(kids || []));
  }
  function btn(text, fn, cls, ic) { return h('button.vd-btn' + (cls || ''), { type: 'button', on: { click: fn } }, [ic ? svg(ic) : null, text]); }
  function field(label, input, help, qk) { return h('label.vd-field', null, [h('span', null, [label, qk ? q(qk) : null]), input, help ? h('small.vd-help', { text: help }) : null]); }
  function input(val, attrs) { var a = { type: 'text', value: val == null ? '' : val, cls: 'vd-in' }; Object.keys(attrs || {}).forEach(function (k) { a[k] = attrs[k]; }); return h('input', a); }
  function select(opts, val, attrs) {
    var s = h('select.vd-sel', attrs || null);
    opts.forEach(function (o) { var op = h('option', { value: o[0], text: o[1] }); if (String(o[0]) === String(val)) op.selected = true; s.appendChild(op); });
    return s;
  }
  function pager(page, pages, onGo) {
    if (pages <= 1) return null;
    var w = h('nav.vd-pager', { 'aria-label': 'Страницы' });
    var mk = function (p, t) { return h('button.vd-btn.vd-btn--sm' + (p === page ? '.vd-btn--main' : ''), { type: 'button', 'aria-current': p === page ? 'page' : null, text: t || String(p), on: { click: function () { onGo(p); } } }); };
    if (page > 1) w.appendChild(mk(page - 1, '‹ Назад'));
    var from = Math.max(1, page - 2), to = Math.min(pages, page + 2);
    if (from > 1) { w.appendChild(mk(1)); if (from > 2) w.appendChild(h('span.vd-mute', { text: '…' })); }
    for (var p = from; p <= to; p++) w.appendChild(mk(p));
    if (to < pages) { if (to < pages - 1) w.appendChild(h('span.vd-mute', { text: '…' })); w.appendChild(mk(pages)); }
    if (page < pages) w.appendChild(mk(page + 1, 'Вперёд ›'));
    return w;
  }
  function loading(box) { clear(box).appendChild(h('p.vd-mute', { text: 'Загружаем…' })); }
  function errorBox(box, e, retry) {
    var code = e && e.code === 'CODE_REQUIRED';
    clear(box).appendChild(h('div.vd-note' + (code ? '.vd-note--info' : '.vd-note--bad'), null, [h('span', { text: (e && e.message) || 'Не получилось загрузить' }),
      code ? btn('Ввести код из письма', function () { codeDialog(SCOPE[state.screen] || 'admin', function () { go(state.screen, state.opt); }); }, '.vd-btn--sm.vd-btn--main', 'key') : retry ? btn('Повторить', retry, '.vd-btn--sm') : null]));
  }

  /* ---------- 5. Каркас: меню слева со счётчиками + шапка ---------- */
  var side = D.getElementById('vdSide'), top = D.getElementById('vdTop'), content = D.getElementById('vdContent');
  var scrim = root.querySelector('.vd-scrim');
  if (scrim) scrim.addEventListener('click', function () { root.classList.remove('is-menu'); });
  function itemHref(it) { return DEMO ? '#' + it.key : (safePath(it.url) || '#'); }
  var closedGroups = {};
  try { closedGroups = JSON.parse(localStorage.getItem('vd_closed') || '{}') || {}; } catch (e) { closedGroups = {}; }
  function buildSide() {
    if (!side) return;
    clear(side);
    var logoLink = h('a.vd-brand', { href: DEMO ? '#today' : '/admin2/', 'aria-label': 'ВикСейл Admin — на «Сегодня»' }, [
      h('img.vs-logo.vs-logo--dark', { src: root.getAttribute('data-logo') || '/admin2/assets/viksale-logo-text-293x88.png', width: '133', height: '40', alt: 'ВикСейл' }),
      h('img.vs-logo.vs-logo--light', { src: root.getAttribute('data-logo-light') || '/admin2/assets/viksale-logo-text-293x88-light.png', width: '133', height: '40', alt: 'ВикСейл' }),
      h('span.vd-brand__t', null, [h('span', { text: 'Admin' })])
    ]);
    var sTop = h('div.vd-side__top', null, logoLink); side.appendChild(sTop);
    var find = h('input', { type: 'search', placeholder: 'Найти раздел', 'aria-label': 'Найти раздел меню', autocomplete: 'off' });
    find.addEventListener('input', function () {
      var v = find.value.trim().toLowerCase();
      side.querySelectorAll('.vd-grp').forEach(function (g) {
        var any = false;
        g.querySelectorAll('li').forEach(function (li) { var ok = !v || li.textContent.toLowerCase().indexOf(v) > -1; li.hidden = !ok; any = any || ok; });
        g.hidden = !any; if (v) g.classList.remove('is-closed'); else g.classList.toggle('is-closed', !!closedGroups[g.getAttribute('data-g')]);
      });
    });
    find.addEventListener('keydown', function (e) { if (e.key === 'Enter') { var a = side.querySelector('li:not([hidden]) .vd-item'); if (a) a.click(); } });
    sTop.appendChild(h('div.vd-find', null, [svg('search'), find]));
    var nav = h('nav.vd-side__nav', { 'aria-label': 'Разделы админки' });
    MENU.groups.forEach(function (g) {
      var list = h('ul.vd-grp__list'), vis = 0;
      (g.items || []).forEach(function (it) {
        if (!can(it.roles, it.key) || it.nomenu) return; vis++;
        var a = h('a.vd-item', { href: itemHref(it), 'data-key': it.key }, [h('span.vd-ic', null, svg(it.ic)), h('span.vd-item__t', { text: it.t }), badge(0)]);
        a.querySelector('.vd-badge').setAttribute('data-badge', it.key);
        a.addEventListener('click', function (e) { if (DEMO || isNative(it)) { e.preventDefault(); go(it.key); } root.classList.remove('is-menu'); });
        list.appendChild(h('li', null, a));
      });
      if (!vis || (g.roles && !can(g.roles)) || (g.scope === 'finance' && !finOk())) return;
      var gb = badge(0); gb.setAttribute('data-gbadge', g.key);
      var hd = h('button.vd-grp__h', { type: 'button', 'aria-expanded': closedGroups[g.key] ? 'false' : 'true' }, [h('span', { text: g.t }), gb, h('span.vd-chev', null, svg('chev'))]);
      var grp = h('div.vd-grp' + (closedGroups[g.key] ? '.is-closed' : ''), { 'data-g': g.key }, [hd, list]);
      hd.addEventListener('click', function () {
        var c = grp.classList.toggle('is-closed'); hd.setAttribute('aria-expanded', c ? 'false' : 'true'); closedGroups[g.key] = c;
        try { localStorage.setItem('vd_closed', JSON.stringify(closedGroups)); } catch (e) { /* без памяти — не страшно */ }
      });
      nav.appendChild(grp);
    });
    side.appendChild(nav);
    var foot = h('div.vd-side__foot');
    foot.appendChild(h('a.vd-item', { href: DEMO ? '#' : '/', target: DEMO ? null : '_blank', rel: 'noopener noreferrer', on: { click: function (e) { if (DEMO) { e.preventDefault(); toast('В демо сайт не открывается — на сайте ссылка ведёт на главную ВикСейл'); } } } }, [h('span.vd-ic', null, svg('ext')), h('span.vd-item__t', { text: 'На сайт' })]));
    foot.appendChild(oldViewLink(true));
    foot.appendChild(h('a.vd-item', { href: DEMO ? '#' : '/admin/logout.php', on: { click: function (e) { if (DEMO) { e.preventDefault(); toast('Демо: выход из админки отключён'); } } } }, [h('span.vd-ic', null, svg('exit')), h('span.vd-item__t', { text: 'Выход' })]));
    side.appendChild(foot);
    markActive();
    var cur = side.querySelector('.vd-item[aria-current=page]'); if (cur && cur.scrollIntoView) cur.scrollIntoView({ block: 'nearest' });
  }
  function oldViewLink(asItem) {
    var fn = function (e) {
      e.preventDefault();
      dialog('Прежний вид админки', h('div.vd-stack', null, [
        h('p', { text: 'Старая админка остаётся на месте и работает на тех же данных. Переключиться обратно на новый дашборд можно ссылкой «Новый дашборд» в старом меню.' }),
        h('p.vd-mute', { text: DEMO ? 'В демо прежний вид показан в видео Игоря; все его разделы перенесены сюда — см. «Карта: старое → новое».' : 'Выбор запоминается для этого браузера.' })
      ]), [{ t: 'Остаться здесь' }, { t: DEMO ? 'Открыть карту разделов' : 'Перейти в прежний вид', main: true, fn: function () { if (DEMO) go('map'); else switchView('old'); } }]);
    };
    if (asItem) return h('a.vd-item', { href: '#', on: { click: fn } }, [h('span.vd-ic', null, svg('back')), h('span.vd-item__t', { text: 'Прежний вид админки' })]);
    return h('button.vd-btn.vd-btn--ghost.vd-btn--sm.vd-hide-m', { type: 'button', on: { click: fn } }, [svg('back'), 'Прежний вид']);
  }
  function switchView(v) {
    var f = h('form', { method: 'post', action: '/admin2/switch.php' }, [h('input', { type: 'hidden', name: 'view', value: v }), h('input', { type: 'hidden', name: 'csrf', value: csrf() })]);
    D.body.appendChild(f); f.submit();
  }
  function isNative(it) { return !DEMO && /^\/admin2\//.test(it.url || ''); }
  function markActive() {
    if (!side) return;
    side.querySelectorAll('.vd-item[data-key]').forEach(function (a) { if (a.getAttribute('data-key') === state.screen) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  }
  var titleEl = null, liveEl = null, bellBadge = null;
  function buildTop() {
    if (!top) return;
    clear(top);
    top.appendChild(h('button.vd-btn.vd-btn--ghost.vd-btn--ic.vd-burger', { type: 'button', 'aria-label': 'Открыть меню', on: { click: function () { root.classList.add('is-menu'); var f = side && side.querySelector('input'); if (f) f.focus(); } } }, svg('menu')));
    titleEl = h('h1', { text: '' });
    top.appendChild(h('div.vd-top__t', null, [titleEl, h('p.vd-cap', { text: CAP })]));
    liveEl = h('span.vd-live', { title: 'Данные обновляются сами' }, [h('i'), h('span', { text: 'в реальном времени' })]);
    var bell = h('button.vd-btn.vd-btn--ic.vd-bell', { type: 'button', 'aria-label': 'Заявки и уведомления', on: { click: openDrawer } }, [svg('bell')]);
    bellBadge = badge(0); bell.appendChild(bellBadge);
    var th = h('button.vd-btn.vd-btn--ic', { type: 'button', 'aria-label': 'Тема оформления', on: { click: themeMenu } }, svg(isLight() ? 'sun' : 'moon'));
    var roleChip = h('span.vd-chip.vd-hide-m', { title: 'Ваша роль' }, [svg('key'), roleName(ROLE)]);
    top.appendChild(h('div.vd-top__a', null, [h('span.vd-hide-m', null, liveEl), q('view'), oldViewLink(false), teamBtn(), roleChip, dimCtl(), th, bell]));
  }
  /* «Администрация» — памятка «кто есть кто и что может»: наведение (держится на окне), телефон — нажатие. Имена — из админки (vs_dash_team), не из кода. */
  var team = null, teamBox = null, teamT = 0, teamFor = null;
  function teamClose() { clearTimeout(teamT); if (teamBox) { teamBox.remove(); teamBox = null; } if (teamFor) teamFor.setAttribute('aria-expanded', 'false'); teamFor = null; }
  function teamPaint(b) {
    clear(teamBox);
    teamBox.appendChild(h('button.vd-pop__x', { type: 'button', 'aria-label': 'Закрыть', text: '×', on: { click: teamClose } }));
    teamBox.appendChild(h('b', { text: 'Администрация ВикСейл — кто и что делает' }));
    if (!team) { teamBox.appendChild(h('p.vd-mute', { text: 'Загружаем…' })); return; }
    (team.members || []).forEach(function (m) {
      var blk = h('div.vd-team__m', null, [h('div.vd-row', null, [h('span.vd-chip', { text: m.role_t }), h('span', { text: m.name || 'не назначен' })])]);
      if ((m.can || []).length) blk.appendChild(h('ul.vd-team__l', null, m.can.map(function (x) { return h('li', null, [h('span.vd-team__y', { 'aria-hidden': 'true', text: '+' }), x]); })));
      /* «не может» не показываем (решение Игоря 17.10): памятка — только кто и что делает */
      if ((m.groups || []).length) blk.appendChild(h('div.vd-team__gs', null, m.groups.map(function (g) {   // все функции по группам — сворачиваются, чтобы памятка не была огромной
        return h('details.vd-team__g', null, [h('summary', null, [h('span', { text: g.t }), h('span.vd-team__c', { text: String((g.i || []).length) })]),
          h('ul.vd-team__l', null, (g.i || []).map(function (x) { return h('li', null, [h('span.vd-team__y', { 'aria-hidden': 'true', text: '•' }), x]); }))]);
      })));
      teamBox.appendChild(blk);
    });
    if (team.notice) teamBox.appendChild(h('p.vd-note.vd-note--info', { style: 'margin:10px 0 0;font-size:12.5px', text: team.notice }));
    teamBox.appendChild(h('p.vd-help', { text: 'Видят только сотрудники админки. Состав меняет Владелец: «Сотрудники и роли».' }));
    if (can(['owner'])) teamBox.appendChild(h('a', { href: DEMO ? '#staff' : '/admin2/?s=staff', text: 'Изменить состав →', on: { click: function (e) { e.preventDefault(); teamClose(); go('staff'); } } }));
    var r = b.getBoundingClientRect(), pw = teamBox.offsetWidth, ph = teamBox.offsetHeight;
    teamBox.style.left = Math.min(Math.max(12, r.right - pw), innerWidth - pw - 12) + 'px';
    teamBox.style.top = (r.bottom + 8 + ph > innerHeight - 8 ? Math.max(8, innerHeight - ph - 8) : r.bottom + 8) + 'px';
  }
  function teamOpen(b) {
    closePop(); teamClose(); teamFor = b; b.setAttribute('aria-expanded', 'true');
    teamBox = h('div.vd-pop.vd-team', { role: 'dialog', 'aria-label': 'Администрация: кто есть кто' });
    teamBox.addEventListener('mouseenter', function () { clearTimeout(teamT); });
    teamBox.addEventListener('mouseleave', function () { teamT = setTimeout(teamClose, 200); });
    root.appendChild(teamBox); teamPaint(b);
    if (!team) get('team').then(function (j) { team = j; if (teamBox && teamFor === b) teamPaint(b); }).catch(function (e) { if (teamBox) { clear(teamBox).appendChild(h('p', { text: e.message })); } });
  }
  function teamBtn() {
    var b = h('button.vd-btn.vd-btn--sm', { type: 'button', 'aria-haspopup': 'dialog', 'aria-expanded': 'false', 'aria-label': 'Администрация: кто есть кто и что делает' }, [svg('users'), h('span.vd-hide-m', { text: 'Администрация' })]);
    var touch = false;
    b.addEventListener('touchstart', function () { touch = true; }, { passive: true });
    b.addEventListener('mouseenter', function () { if (!touch) { clearTimeout(teamT); if (teamFor !== b) teamOpen(b); } });
    b.addEventListener('mouseleave', function () { teamT = setTimeout(teamClose, 200); });
    b.addEventListener('click', function () { if (teamFor === b) teamClose(); else teamOpen(b); });
    return b;
  }
  D.addEventListener('keydown', function (e) { if (e.key === 'Escape') teamClose(); });
  D.addEventListener('click', function (e) { if (teamBox && !teamBox.contains(e.target) && !(teamFor && teamFor.contains(e.target))) teamClose(); });
  var DIM_T = ['Обычная яркость', 'Чуть мягче', 'Мягче', 'Приглушённо'];
  function getDim() { var v = parseInt(D.documentElement.getAttribute('data-vd-dim') || '0', 10); return v >= 0 && v <= 3 ? v : 0; }
  function setDim(v, save) {
    v = Math.max(0, Math.min(3, v | 0));
    if (v) D.documentElement.setAttribute('data-vd-dim', String(v)); else D.documentElement.removeAttribute('data-vd-dim');
    try { localStorage.setItem('vs_admin_dim', String(v)); } catch (e) { /* без памяти */ }
    if (save) post('pref_save', { k: 'dim', v: String(v) }).catch(function () { /* сохранится в браузере */ });
    D.querySelectorAll('.vd-dim__s button').forEach(function (b) { b.setAttribute('aria-pressed', +b.getAttribute('data-dim') === v ? 'true' : 'false'); });
  }
  function dimCtl() {
    var seg = h('span.vd-dim__s', { role: 'group', 'aria-label': 'Яркость светлой темы' });
    [0, 1, 2, 3].forEach(function (i) { seg.appendChild(h('button', { type: 'button', 'data-dim': String(i), 'aria-pressed': getDim() === i ? 'true' : 'false', 'aria-label': DIM_T[i], title: DIM_T[i], text: ['☀', '◐', '◑', '●'][i], on: { click: function () { setDim(i, true); } } })); });
    return h('span.vd-dim.vd-hide-m', null, [seg, q('dim')]);
  }
  function roleName(r) { return { owner: 'Владелец', admin: 'Администратор', moderator: 'Модератор', accountant: 'Бухгалтер', support: 'Поддержка', ads: 'Реклама', editor: 'Редактор' }[r] || r; }   /* ОТВЕТЫ ИГОРЯ 18-10: роли «Безопасность» (security) больше нет */
  function isLight() { var t = D.documentElement.getAttribute('data-theme'); return t === 'light' || (t === 'system' && window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches); }
  function setTheme(t) {
    D.documentElement.setAttribute('data-theme', t);
    D.body.classList.toggle('light-theme', t === 'light' || (t === 'system' && isLight()));
  frameTheme();                                            // встроенные демо (embed) — та же тема без перезагрузки
    try { localStorage.setItem('vs_admin_theme', t); } catch (e) { /* без памяти */ }
    post('pref_save', { k: 'theme', v: t }).catch(function () {});
    buildTop(); setTitle();
  }
  function themeMenu() {
    var cur = D.documentElement.getAttribute('data-theme') || 'dark';
    var box = h('div.vd-stack');
    [['dark', 'Тёмная'], ['light', 'Светлая'], ['system', 'Как в системе']].forEach(function (o) {
      box.appendChild(h('button.vd-btn' + (cur === o[0] ? '.vd-btn--main' : ''), { type: 'button', style: 'width:100%', text: o[1], 'data-theme-set': o[0] }));
    });
    var close = dialog('Тема оформления', box, [{ t: 'Закрыть' }]);
    box.addEventListener('click', function (e) { var b = e.target.closest('[data-theme-set]'); if (b) { setTheme(b.getAttribute('data-theme-set')); close(); } });
  }
  function setTitle() {
    var it = BYKEY[state.screen]; var t = it ? it.t : (root.getAttribute('data-title') || 'Админка');
    if (titleEl) titleEl.textContent = t;
    var total = state.badges.problems || 0;
    D.title = (total ? '(' + badgeText(total) + ') ' : '') + t + ' — ВикСейл Admin';
  }

  /* ---------- 6. Счётчики у каждого пункта меню (vsAdminNotify + реестр ботов 56 + очереди) ---------- */
  var prefsApplied = false;
  function applyBadges(b) {
    state.badges = b || {};
    var pf = state.badges.prefs;                                                       // настройки сотрудника из профиля (тема, яркость) — один раз при загрузке
    if (pf && !prefsApplied) { prefsApplied = true; if (pf.theme && pf.theme !== D.documentElement.getAttribute('data-theme')) { D.documentElement.setAttribute('data-theme', pf.theme); D.body.classList.toggle('light-theme', isLight()); buildTop(); } if (pf.dim != null) setDim(+pf.dim, false); }
    var items = state.badges.items || {};
    D.querySelectorAll('[data-badge]').forEach(function (el) { var n = items[el.getAttribute('data-badge')] || 0; el.setAttribute('data-n', String(n)); el.textContent = n > 0 ? badgeText(n) : ''; });
    MENU.groups.forEach(function (g) {
      var s = 0; (g.items || []).forEach(function (it) { if (can(it.roles, it.key)) s += items[it.key] || 0; });
      D.querySelectorAll('[data-gbadge="' + g.key + '"]').forEach(function (el) { el.setAttribute('data-n', String(s)); el.textContent = s > 0 ? badgeText(s) : ''; });
    });
    finBanner();
    if (bellBadge) { var u = state.badges.notify_unread || 0; bellBadge.setAttribute('data-n', String(u)); bellBadge.textContent = u > 0 ? badgeText(u) : ''; }
    setTitle();
  }
  function loadBadges() {
    return get('badges').then(function (j) { applyBadges(j); if (liveEl) liveEl.classList.remove('is-off'); return j; })
      .catch(function () { if (liveEl) liveEl.classList.add('is-off'); });
  }

  /* ---------- 7. Колокольчик: выдвижная панель (данные — общий центр уведомлений пакета 53) ---------- */
  var drawer = null;
  function closeDrawer() { if (drawer) { drawer.remove(); drawer = null; } }
  function linkToKey(link) {
    link = String(link || ''); var best = null, len = 0;
    var lp = link.split('#')[0].split('?')[0], AL = { '/admin/business.php': 'business' };
ITEMS.forEach(function (it) { var full = it.url || '', u = full.split('?')[0], qs = full.split('?')[1] || '', sc = 0;
  if (!u) return;
  if (link.indexOf(full) === 0) sc = 1000 + full.length;                                             // точный адрес с параметрами (/admin2/?s=vip, shop.php?tab=disputes)
  else if (lp === u) sc = (qs && qs.split('&').every(function (x) { return link.indexOf(x) > -1; }) ? 500 : 100) + u.length;
  else if (u.length > 8 && /\/$/.test(u) && lp.indexOf(u) === 0) sc = u.length;                       // раздел-папка (/admin/automod/…)
  if (sc > len) { best = it.key; len = sc; } });
if (!best && AL[lp] && BYKEY[AL[lp]]) best = AL[lp];
var tb = /[?&]tab=([a-z_]{1,24})/.exec(link); if (lp === '/admin/shop.php' && tb && BYKEY['shop_' + tb[1]]) best = 'shop_' + tb[1];   // модуль магазина переводит пункты на /admin2/?s=shop_*                                                    // аудит 17.10: заявки колокольчика вели не туда (запрос в адресе не учитывался)
    return best;
  }
  function openLink(link) {
    var p = safePath(link); if (!p) return;
    if (DEMO) { var k = linkToKey(p); if (k) go(k); else toast('В демо этот адрес не открывается: ' + p); }
    else location.href = p;
  }
  function openDrawer() {
    closeDrawer();
    var body = h('div.vd-drawer__b', null, h('p.vd-mute', { text: 'Загружаем…' }));
    drawer = h('aside.vd-drawer', { role: 'dialog', 'aria-label': 'Заявки и уведомления' }, [
      h('div.vd-drawer__h', null, [h('h2', { text: 'Заявки и уведомления' }), h('span.vd-sp', { style: 'flex:1' }),
        btn('Прочитать всё', function () { req(NOTIFY_API + '?action=read', { method: 'POST', body: { all: true } }).then(function () { openDrawer(); loadBadges(); }).catch(fail); }, '.vd-btn--sm'),
        h('button.vd-btn.vd-btn--ghost.vd-btn--ic', { type: 'button', 'aria-label': 'Закрыть', on: { click: closeDrawer } }, svg('x'))]),
      body]);
    root.appendChild(drawer);
    req(NOTIFY_API + '?action=list').then(function (j) { clear(body); notifyList(body, j.items || []); }).catch(function (e) { errorBox(body, e, openDrawer); });
  }
  function sevStatus(s) { return s === 'bad' ? status('bad', 'срочно') : s === 'warn' ? status('wait', 'ждёт решения') : status('off', 'для сведения'); }
  var MONEY_RE = /\d[\d\s\u00a0.,]*\s?(₽|руб\.?|р\.|коп\.?)/gi, FIN_KINDS = { payout: 1, ad_refund: 1, paysys: 1, finance: 1 };
  function moneySafe(n) {                                                                  // сервер (53, правка 15) уже скрывает; здесь — вторая защита
    if (finOk()) return n;
    if (FIN_KINDS[n.kind]) return { id: n.id, kind: n.kind, severity: n.severity, label: 'Финансы', title: 'Новое событие в «Финансах»', text: '', link: '/admin2/', created_at: n.created_at, is_read: n.is_read };
    return Object.assign({}, n, { title: String(n.title || '').replace(MONEY_RE, '…'), text: String(n.text || '').replace(MONEY_RE, '…') });
  }
  function notifyList(box, items) {
    items = (items || []).map(moneySafe);
    if (!items.length) { box.appendChild(h('p.vd-mute', { text: 'Новых заявок нет — всё разобрано.' })); return; }
    items.forEach(function (n) {
      var row = h('div.vd-ntf' + (n.is_read ? '' : '.is-new'), { role: 'button', tabindex: '0' }, [
        h('div', { style: 'flex:1;min-width:0' }, [h('div.vd-row', null, [sevStatus(n.severity), h('span.vd-mute', { text: n.label || '' })]),
          h('p.vd-ntf__t', { text: n.title }), n.text ? h('p.vd-mute', { text: n.text }) : null, h('small.vd-mute', { text: n.created_at || '' })]),
        h('span.vd-btn.vd-btn--sm', { text: 'Открыть' })]);
      var open = function () { req(NOTIFY_API + '?action=read', { method: 'POST', body: { ids: [n.id] } }).catch(function () {}); closeDrawer(); openLink(n.link); setTimeout(loadBadges, 300); };
      row.addEventListener('click', open); row.addEventListener('keydown', function (e) { if (e.key === 'Enter') open(); });
      box.appendChild(row);
    });
  }

  /* ---------- 8. Переходы между разделами ---------- */
  function go(key, opt) {
    var it = BYKEY[key];
    if (!it) { key = 'today'; it = BYKEY.today; }
    var sc = SCOPE[key], gt = state.badges.gate;
    if (sc && gt && !gt.setup && !(gt.ok || {})[sc] && can(SCOPE_ROLES[sc])) { codeDialog(sc, function () { go(key, opt); }); return; }
    if (!DEMO && !/^\/admin2\//.test(it.url || '')) { location.href = safePath(it.url) || '/admin2/'; return; }
    if (DEMO && it.watch) setTimeout(function () { toast(ROLE === 'owner' ? 'Открытие записано в журнал Владельца' : 'Открытие записано в журнал; Владельцу отправлено уведомление'); }, 400);
    if (SCOPE[state.screen] === 'finance' && SCOPE[key] !== 'finance') post('fin_exit', {}).catch(function () {});
    state.screen = key; state.opt = opt || {};
    state.timers.forEach(clearInterval); state.timers = [];
    closePop(); markActive(); setTitle();
    if (DEMO) { if (location.hash !== '#' + key) history.replaceState(null, '', '#' + key); }
    else history.replaceState(null, '', key === 'today' ? '/admin2/' : '/admin2/?s=' + encodeURIComponent(key));
    render();
    window.scrollTo(0, 0);
  }
  function finBanner() {
    var gt = state.badges.gate, old = D.getElementById('vdFinBanner'); if (old) old.remove();
    if (SCOPE[state.screen] === 'finance' && gt && gt.setup && content) content.insertBefore(h('div.vd-note', { id: 'vdFinBanner', role: 'status' }, [svg('key'), h('span', { text: 'Наладка: код отключён, все действия записываются и видны Владельцу.' })]), content.firstChild);
  }
  function render() {
    if (!content) return;
    var it = BYKEY[state.screen] || {}; var d = String(it.demo || 'screen:today');
    clear(content);
    if (DEMO && d.indexOf('frame:') === 0) { frameScreen(it, d.slice(6)); finBanner(); return; }
    var name = d.indexOf('screen:') === 0 ? d.slice(7) : state.screen;
    if (showDisabledModule(name)) return;
    if (waitForGeoModule(name)) return;
    var fn = SCREENS[name] || (LEGACY[name] ? function (b) { legacyScreen(b, name); } : null);
    if (!fn) { content.appendChild(h('div.vd-note.vd-note--info', { text: 'Раздел открывается на своей странице.' })); return; }
    if (state.screen === 'cabinet' && ROLE === 'owner' && !VIEWAS) { content.appendChild(viewAsCard()); var sub = h('div'); content.appendChild(sub); fn(sub, state.opt || {}); finBanner(); return; }   // 17.10
    fn(content, state.opt || {});
    finBanner();
  }
  function embedTheme() { return isLight() ? 'light' : 'dark'; }
  function frameTheme() {                                                            // embed 17.10: postMessage {vsTheme} в каждую рамку; демо принимает только от window.parent
    var o = location.protocol === 'file:' ? '*' : location.origin, m = { vsTheme: embedTheme() };
    D.querySelectorAll('iframe.vd-frame').forEach(function (f) { try { if (f.contentWindow) f.contentWindow.postMessage(m, o); } catch (e) { /* рамка ещё не готова */ } });
  }
  function frameScreen(it, src) {
    if (it.watch) content.appendChild(h('div.vd-note.vd-note--info', { text: 'Раздел под наблюдением: каждое открытие записывается в журнал Владельца, а Владелец получает уведомление (если открыл не он).' }));
    if (/\/$/.test(src)) {                                                         // демо пакета ещё не положено в папку
      content.appendChild(card(it.t, [h('p', null, [h('span.vs-soon', { text: 'Раздел наполняет пакет ' + (it.pack || '') + ' — готовится, сообщим!' })]),
        h('p.vd-tx2', { style: 'margin-top:8px', text: 'Пункт меню, красный счётчик тревог, доступ (Владелец и Бухгалтер), код Бухгалтерии и запись в журнал уже работают. Когда демо пакета появится в папке «' + decodeURI(src) + '», оно откроется здесь само.' })]));
      return;
    }
    content.appendChild(h('div.vd-note.vd-note--info', null, [h('span', { style: 'flex:1;min-width:200px', text: 'Раздел готов в пакете ' + (it.pack || '') + '. Ниже — его демо внутри нового дашборда; на сайте он открывается в этом же новом оформлении (меню со счётчиками слева).' }),
      h('a.vd-btn.vd-btn--sm', { href: encodeURI(src), target: '_blank', rel: 'noopener noreferrer' }, [svg('ext'), 'Открыть отдельно'])]));
    var u = encodeURI(src), hi = u.indexOf('#'), hs = hi < 0 ? '' : u.slice(hi);                    // встроенный режим: ?embed=1&theme=light|dark (system → по системе)
  u = (hi < 0 ? u : u.slice(0, hi)); u += (u.indexOf('?') < 0 ? '?' : '&') + 'embed=1&theme=' + embedTheme() + '&role=' + encodeURIComponent(ROLE);   // 17.10: роль → демо прячет суммы не-финансовым ролям (на сайте роль решает сервер)
  var tm = /[?&]tab=([a-z0-9_-]{1,32})(&|$)/i.exec(it.url || ''); if (tm) u += '&tab=' + tm[1]; u += hs;   // вкладка раздела (shop.php?tab=log → демо откроет «Журнал»)
  content.appendChild(h('iframe.vd-frame', { src: u, title: it.t, loading: 'lazy', on: { load: frameTheme } }));
  }

  /* ---------- 9. Экраны ---------- */
  var SCREENS = {};
  /* модули разделов (vs-dash-docs.js и др.): регистрируют свои экраны и берут общие помощники ядра (правка docs1710) */
  VD.SCREENS = SCREENS; VD.HINTS = HINTS; VD.help = HELP; VD.state = state;            // общие объекты (VD.ui, VD.screen) не трогаем — их задаёт блок 10б
  VD.render = VD.rerender = function () { render(); };                                  // перерисовать текущий раздел (им пользуются kit, phone, shop, docs)

  /* 9.1 Сегодня — живые цифры, обновление раз в 20 с */
  SCREENS.today = /* Today renderer, 24.11.2026. Dependencies are injected by the patch builder.
   Preserve real zeros; unavailable data never becomes a successful zero. */
(function (el, help, toggle, button, loading, get, clear, fmt, tile, finOk,
  go, openLink, card, status, errorBox, applyBadges, state, doc, REFRESH) {
  return function (box) {
    var head = el('div.vd-row.vd-today-toolbar', { style: 'margin-bottom:12px' }, [
      help('today'), el('span.vd-mute', { text: 'Обновлено: —' }),
      el('span', { style: 'flex:1' }),
      el('span.vd-row', null, [el('span.vd-tx2', { text: 'Обновлять само' }),
        toggle(state.live, 'Обновлять само каждые ' + (REFRESH / 1000) + ' секунд', function (value) { state.live = value; })]),
      button('Обновить', function () { load(); }, '.vd-btn--sm', 'refresh')
    ]);
    var body = el('div.vd-today');
    box.appendChild(head); box.appendChild(body); loading(body);
    var updated = head.children[1];

    function load() {
      return get('today').then(function (data) {
        paint(data || {});
        updated.textContent = 'Обновлено: ' + new Date().toLocaleTimeString('ru-RU') + ' · следующее через ' + (REFRESH / 1000) + ' с';
        if (data && data.badges) applyBadges(data.badges);
      }).catch(function (err) {
        if (!body.firstChild || body.textContent === 'Загружаем…') errorBox(body, err, load);
        updated.textContent = 'Не удалось обновить данные — повторим через ' + (REFRESH / 1000) + ' с';
      });
    }

    function paint(data) {
      var oldDetails = body.querySelector('.vd-hourly-details');
      var detailsOpen = !!(oldDetails && oldDetails.open);
      var oldTableWrap = oldDetails && oldDetails.querySelector('.vd-hourly-table-wrap');
      var tableScrollTop = oldTableWrap ? oldTableWrap.scrollTop : 0;
      var restoreFocus = oldDetails && oldDetails.contains(doc.activeElement) ?
        (doc.activeElement.classList.contains('vd-hourly-table-wrap') ? 'table' : 'summary') : '';
      clear(body);
      var states = data.data_status || {};
      function unavailable(key, value) {
        return states[key] === 'unavailable' || value === null || value === undefined;
      }
      function numberUnavailable(key, value) {
        return unavailable(key, value) || !isFinite(Number(value)) || Number(value) < 0;
      }
      function count(key, value) { return numberUnavailable(key, value) ? '—' : fmt(value); }
      function caption(key, value, text) { if (!numberUnavailable(key, value)) return text; return key === 'avg_time_sec' && typeof data.avg_note === 'string' && data.avg_note.trim() ? data.avg_note : 'Данные недоступны'; }
      function duration(value) {
        if (numberUnavailable('avg_time_sec', value)) return '—';
        var seconds = Math.max(0, Math.round(Number(value)));
        return Math.floor(seconds / 60) + ' мин ' + (seconds % 60 < 10 ? '0' : '') + (seconds % 60) + ' с';
      }
      var problems = Array.isArray(data.problems) ? data.problems : [];
      var problemUnavailable = unavailable('problems', data.problems) || !Array.isArray(data.problems);
      var suspiciousUnavailable = unavailable('suspicious', data.sus_uid) || !Array.isArray(data.sus_uid) || !Array.isArray(data.sus_ip);
      var online = data.online || {}, clicks = data.clicks || {};
      var hours = Array.isArray(data.ads_by_hour) ? data.ads_by_hour : [];
      var hoursUnavailable = unavailable('ads_by_hour', data.ads_by_hour) || hours.length !== 24 ||
        hours.some(function (value) { return value === null || !isFinite(Number(value)) || Number(value) < 0; });
      var hasUnavailable = problemUnavailable || suspiciousUnavailable || hoursUnavailable ||
        numberUnavailable('online', online.total) || numberUnavailable('online', online.guests) || numberUnavailable('online', online.users) ||
        numberUnavailable('reg_today', data.reg_today) || numberUnavailable('users_in_today', data.users_in_today) ||
        numberUnavailable('avg_time_sec', data.avg_time_sec) || numberUnavailable('ads_today', data.ads_today) ||
        numberUnavailable('ads_moder', data.ads_moder) || numberUnavailable('clicks', clicks.total) ||
        numberUnavailable('orders_today', data.orders_today);

      if (problems.length) {
        var note = el('div.vd-note.vd-note--bad', null, [
          el('b', { text: (problemUnavailable ? 'Подтверждено событий: ' : 'Требует внимания: ') + problems.length }),
          el('span', { style: 'flex:1' })
        ]);
        problems.slice(0, 3).forEach(function (problem) {
          note.appendChild(el('button.vd-btn.vd-btn--sm', { type: 'button', text: problem.title, on: {
            click: function () { problem.s ? go(problem.s) : openLink(problem.link); }
          } }));
        });
        body.appendChild(note);
      }
      if (hasUnavailable) body.appendChild(el('div.vd-note.vd-note--info', {
        text: 'Часть данных сводки недоступна. Такие показатели отмечены тире; подтверждённые данные показаны ниже.'
      }));

      var tiles = el('div.vd-tiles');
      tiles.appendChild(tile('Сейчас на сайте', count('online', online.total),
        caption('online', online.total, 'гостей ' + count('online', online.guests) + ' · вошедших ' + count('online', online.users)),
        { ic: 'pulse', tone: numberUnavailable('online', online.total) ? 'wait' : 'ok', go: function () { go('stats'); } }));
      tiles.appendChild(tile('Гостей без регистрации', count('online', online.guests), caption('online', online.guests, 'за последние 5 минут'),
        { ic: 'users', go: function () { go('stats'); } }));
      tiles.appendChild(tile('Зарегистрировались сегодня', count('reg_today', data.reg_today), caption('reg_today', data.reg_today, 'все уже в «Клиентах»'),
        { ic: 'plus', go: function () { finOk() ? go('clients', { filter: 'today' }) : go('users'); } }));
      tiles.appendChild(tile('Зашли в кабинет', count('users_in_today', data.users_in_today), caption('users_in_today', data.users_in_today, 'зарегистрированные, сегодня'),
        { ic: 'key', go: function () { go('users'); } }));
      tiles.appendChild(tile('Среднее время на сайте', duration(data.avg_time_sec), caption('avg_time_sec', data.avg_time_sec, data.avg_note || 'по счётчику, задержка до 5 мин'),
        { ic: 'clock', go: function () { go('stats'); } }));
      var suspiciousCount = (data.sus_ip || []).length + (data.sus_uid || []).length;
      var adsNote = suspiciousUnavailable ? 'Данные об источниках недоступны' :
        (suspiciousCount ? 'подозрительных источников: ' + suspiciousCount : 'подозрительных нет');
      tiles.appendChild(tile('Объявлений подано сегодня', count('ads_today', data.ads_today), caption('ads_today', data.ads_today, adsNote),
        { ic: 'megaphone', tone: suspiciousCount ? 'wait' : '', go: function () { go('ads', { filter: 'today' }); } }));
      tiles.appendChild(tile('Клики по рекламе', count('clicks', clicks.total), caption('clicks', clicks.total, clicks.top ? 'больше всего: ' + clicks.top : 'за сегодня'),
        { ic: 'cursor', go: function () { go('adclicks'); } }));
      tiles.appendChild(tile('Оплаченных заказов', count('orders_today', data.orders_today), caption('orders_today', data.orders_today, finOk() ? 'суммы — в «Финансах → Сводка»' : 'за сегодня'),
        { ic: 'box', go: function () { finOk() ? go('fin_summary') : go('shop_orders'); } }));
      tiles.appendChild(tile('Проблемы', problemUnavailable ? '—' : fmt(problems.length),
        problemUnavailable ? 'Часть данных недоступна' : (problems.length ? 'нажмите, чтобы разобрать' : 'всё спокойно'),
        { ic: 'flag', tone: problems.length ? 'bad' : (problemUnavailable ? 'wait' : 'ok'), badge: problemUnavailable ? 0 : problems.length,
          go: function () { var list = doc.getElementById('vdProblems'); if (list) list.scrollIntoView({ behavior: 'smooth' }); } }));
      body.appendChild(tiles);

      var hourly = el('div.vd-hourly');
      if (hoursUnavailable) {
        hourly.appendChild(el('p.vd-mute', { text: 'Данные по часам недоступны.' }));
      } else {
        var maximum = Math.max.apply(null, hours.map(Number).concat([0]));
        hourly.appendChild(el('div.vd-hourly-scale', null, [
          el('span', { text: 'Объявления за час' }), el('span', { text: '0 — ' + fmt(maximum) })
        ]));
        var spark = el('div.vd-spark.vd-hourly-bars', { role: 'img', 'aria-label':
          'Объявления по часам сегодня, от 00 до 23 часов. Максимум за час: ' + fmt(maximum) + '. Точные значения доступны в таблице по часам.' });
        hours.forEach(function (value, index) {
          spark.appendChild(el('i', { style: 'height:' + (maximum ? Math.round(Number(value) / maximum * 100) : 0) + '%',
            title: (index < 10 ? '0' : '') + index + ':00 — ' + fmt(value), 'aria-hidden': 'true' }));
        });
        hourly.appendChild(spark);
        var axis = el('div.vd-hourly-axis', { 'aria-hidden': 'true' });
        [0, 6, 12, 18, 23].forEach(function (hour) {
          axis.appendChild(el('span', { style: 'grid-column:' + (hour + 1), text: (hour < 10 ? '0' : '') + hour }));
        });
        hourly.appendChild(axis);
        var values = el('table.vd-hourly-table', null, [
          el('caption', { text: 'Объявления сегодня по часам' }),
          el('thead', null, el('tr', null, [el('th', { scope: 'col', text: 'Час' }), el('th', { scope: 'col', text: 'Объявления' })]))
        ]);
        var rows = el('tbody');
        hours.forEach(function (value, hour) {
          var hourText = (hour < 10 ? '0' : '') + hour;
          rows.appendChild(el('tr', null, [el('th', { scope: 'row', text: hourText + ':00–' + hourText + ':59' }), el('td', { text: fmt(value) })]));
        });
        values.appendChild(rows);
        var tableWrap = el('div.vd-hourly-table-wrap', { tabindex: '0', role: 'region', 'aria-label': 'Прокручиваемая таблица объявлений по часам' }, values);
        hourly.appendChild(el('details.vd-hourly-details', { open: detailsOpen }, [
          el('summary', { text: 'Показать значения по часам' }), tableWrap
        ]));
      }

      var firstGrid = el('div.vd-grid2');
      firstGrid.appendChild(card('Объявления по часам', [hourly, el('p.vd-mute', {
        style: 'margin-top:8px', text: 'Всего сегодня: ' + count('ads_today', data.ads_today) + ' · на модерации: ' + count('ads_moder', data.ads_moder)
      })], { right: button('Все объявления', function () { go('ads', { filter: 'today' }); }, '.vd-btn--sm') }));
      var suspicious = el('div');
      (data.sus_uid || []).forEach(function (item) {
        suspicious.appendChild(el('div.vd-sus', null, [status('wait', 'один аккаунт'),
          el('span', { style: 'flex:1', text: 'ID ' + item.uid + ' · ' + (item.name || '') }), el('b.vd-num', { text: fmt(item.n) + ' объявл.' }),
          button('Показать', function () { go('ads', { uid: item.uid }); }, '.vd-btn--sm'),
          button('Профиль', function () { go('users', { q: String(item.uid) }); }, '.vd-btn--sm.vd-btn--ghost')
        ]));
      });
      (data.sus_ip || []).forEach(function (item) {
        suspicious.appendChild(el('div.vd-sus', null, [status('wait', 'одна сеть'),
          el('span', { style: 'flex:1', text: 'Сеть ' + item.net + ' · аккаунтов: ' + item.accounts }), el('b.vd-num', { text: fmt(item.n) + ' объявл.' }),
          button('Показать', function () { go('ads', { net: item.net }); }, '.vd-btn--sm')
        ]));
      });
      if (suspiciousUnavailable) suspicious.appendChild(el('p.vd-mute', { text: 'Часть данных об источниках объявлений недоступна.' }));
      else if (!suspicious.firstChild) suspicious.appendChild(el('p.vd-mute', { text: 'Сегодня никто не подавал подозрительно много объявлений.' }));
      firstGrid.appendChild(card('Много объявлений с одной сети или одного аккаунта', [suspicious], { q: 'sus' }));
      body.appendChild(firstGrid);

      var secondGrid = el('div.vd-grid2', { style: 'margin-top:14px' });
      var campaigns = el('div.vd-hbar');
      var campaignRows = clicks.by_campaign || [];
      var campaignMaximum = Math.max.apply(null, campaignRows.map(function (item) { return item.clicks; }).concat([1]));
      campaignRows.forEach(function (item) {
        campaigns.appendChild(el('span', null, [item.name, ' ', el('span.vd-mute', { text: '→ ' + (item.dest || '') })]));
        campaigns.appendChild(el('b.vd-num', { text: fmt(item.clicks) }));
        campaigns.appendChild(el('div.vd-bar', null, el('i', { style: 'width:' + Math.round(item.clicks / campaignMaximum * 100) + '%' })));
      });
      if (numberUnavailable('clicks', clicks.total)) campaigns.appendChild(el('p.vd-mute', { text: 'Данные по рекламным кликам недоступны.' }));
      else if (!campaignRows.length) campaigns.appendChild(el('p.vd-mute', { text: 'Сегодня кликов по рекламе ещё не было.' }));
      secondGrid.appendChild(card('Клики по рекламе: кампании и куда ведут', [campaigns], {
        q: 'clicks', right: button('Подробно', function () { go('adclicks'); }, '.vd-btn--sm')
      }));
      var problemList = el('ul.vd-list', { id: 'vdProblems' });
      problems.forEach(function (problem) {
        problemList.appendChild(el('li', null, [problem.sev === 'broken' ? status('broken', 'сломано') : problem.sev === 'bad' ? status('bad', 'срочно') : status('wait', 'ждёт'),
          el('span.vd-sp', null, [el('span', { text: problem.title }), problem.text ? el('small.vd-mute', { style: 'display:block', text: problem.text }) : null]),
          button('Открыть', function () { problem.s ? go(problem.s) : openLink(problem.link); }, '.vd-btn--sm')
        ]));
      });
      if (problemUnavailable) problemList.appendChild(el('li', null, [status('wait', 'данные неполные'), el('span.vd-sp', { text: 'Не удалось получить полный список проблем.' })]));
      else if (!problems.length) problemList.appendChild(el('li', null, [status('on', 'всё работает'), el('span.vd-sp', { text: 'Проблем нет.' })]));
      secondGrid.appendChild(card('Проблемы', [problemList], { q: 'statuses' }));
      body.appendChild(secondGrid);

      if (detailsOpen && oldTableWrap && !hoursUnavailable) {
        var newTableWrap = body.querySelector('.vd-hourly-table-wrap');
        if (newTableWrap) newTableWrap.scrollTop = tableScrollTop;
      }
      if (restoreFocus && !hoursUnavailable) {
        var target = body.querySelector(restoreFocus === 'table' ? '.vd-hourly-table-wrap' : '.vd-hourly-details > summary');
        if (target) target.focus({ preventScroll: true });
      }
    }
    load();
    state.timers.push(setInterval(function () { if (state.live && !doc.hidden) load(); }, REFRESH));
  };
})(h,q,sw,btn,loading,get,clear,fmt,tile,finOk,go,openLink,card,status,errorBox,applyBadges,state,D,REFRESH);

  /* 9.2 Заявки и уведомления */
  SCREENS.notify = function (box) {
    var list = h('div'); var mode = 'all';
    box.appendChild(h('div.vd-row', { style: 'margin-bottom:12px' }, [tabs([['all', 'Все'], ['new', 'Непрочитанные']], 'all', function (k) { mode = k; load(); }, 'Фильтр уведомлений'),
      btn('Прочитать всё', function () { req(NOTIFY_API + '?action=read', { method: 'POST', body: { all: true } }).then(function () { load(); loadBadges(); }).catch(fail); })]));
    box.appendChild(card('Заявки и события', [list], { q: 'badge' }));
    function load() { loading(list); req(NOTIFY_API + '?action=list').then(function (j) { clear(list); notifyList(list, (j.items || []).filter(function (n) { return mode === 'all' || !n.is_read; })); }).catch(function (e) { errorBox(list, e, load); }); }
    load();
  };

  /* 9.3 Жалобы — сводная очередь (жалобы из колокольчика + автомодератор + отзывы + споры магазина) */
  SCREENS.complaints = function (box) {
    var body = h('div'); box.appendChild(body); loading(body);
    get('complaints').then(function (j) {
      clear(body);
      var t = h('div.vd-tiles');
      (j.queues || []).forEach(function (x) { t.appendChild(tile(x.t, fmt(x.n), x.sub || '', { tone: x.n ? 'wait' : 'ok', badge: x.n, go: function () { go(x.s); } })); });
      body.appendChild(t);
      body.appendChild(card('Последние жалобы', [table([
        { t: 'Статус', f: function (r) { return r.state === 'new' ? status('wait', 'новая') : r.state === 'done' ? status('on', 'решена') : status('bad', 'отклонена'); } },
        { t: 'Что', k: 'title' }, { t: 'На что', k: 'target' }, { t: 'Когда', k: 'at' },
        { t: '', cls: 'vd-acts', f: function (r) { return btn('Разобрать', function () { go(r.s); }, '.vd-btn--sm'); } }], j.items || [])]));
    }).catch(function (e) { errorBox(body, e); });
  };

  /* 9.4 Все боты (реестр и API пакета 56 — не дублируем: читаем /api/v7/admin/bots?action=overview) */
  var BOT_PACK_KEY = { '00': 'map', '02': 'prices', '08': 'messages', '29': 'ads', '31': 'acc', '32': 'automod', '33': 'chat_archive', '34': 'vip', '37': 'catalog', '38': 'help', '40': 'sociallink',
    '41': 'admanager', '43': 'video', '45': 'games', '46': 'prices', '47': 'refguard', '49': 'mailings', '50': 'coins', '52': 'business', '53': 'adnative', '55': 'shop_home', '56': 'bots_main', '57': 'social', '59': 'today', 'live': 'mod_overview' };
  var MOD_BOTS = { automod: 1, ai_moderator: 1, spam_guard: 1, ref_guard: 1, live_text: 1, live_img: 1, live_plate: 1 };
  function botStatus(b) { if (!b.enabled) return status('off', 'выключен'); if (b.status === 'error') return status('broken', 'сломан'); if (b.status === 'wait') return status('wait', 'ждёт запуска'); return status('on', 'работает'); }
  function botLamp(b) { return h('span.vd-lamp.vd-lamp--' + (!b.enabled ? 'off' : b.status === 'error' ? 'bad' : b.status === 'wait' ? 'wait' : 'on'), { 'aria-hidden': 'true' }); }
  SCREENS.bots = function (box) {
    var body = h('div'); box.appendChild(body); loading(body);
    var f = { q: '', st: '' };
    req(BOTS_API + '?action=overview').then(function (j) {
      var bots = j.bots || [], tl = j.tiles || {};
      function draw() {
        clear(body);
        var t = h('div.vd-tiles');
        t.appendChild(tile('Работают', fmt(tl.ok), 'по расписанию', { tone: 'ok', go: function () { f.st = 'ok'; draw(); } }));
        t.appendChild(tile('Ждут запуска', fmt(tl.wait), 'или выключены', { tone: 'wait', go: function () { f.st = 'wait'; draw(); } }));
        t.appendChild(tile('Сломаны', fmt(tl.error), tl.error ? 'нажмите — покажем' : 'всё в порядке', { tone: tl.error ? 'bad' : 'ok', badge: tl.error, go: function () { f.st = 'error'; draw(); } }));
        t.appendChild(tile('Исправлено главным ботом', fmt(tl.fixed_24h), 'за сутки', { go: function () { go('bots_main'); } }));
        body.appendChild(t);
        var qi = input(f.q, { type: 'search', placeholder: 'Название или раздел', 'aria-label': 'Поиск бота' });
        var ss = select([['', 'Все состояния'], ['ok', 'Работают'], ['wait', 'Ждут запуска'], ['off', 'Выключены'], ['error', 'Сломаны']], f.st, { 'aria-label': 'Состояние' });
        qi.addEventListener('input', function () { f.q = qi.value; paintRows(); }); ss.addEventListener('change', function () { f.st = ss.value; paintRows(); });
        body.appendChild(h('div.vd-filters', null, [field('Поиск', qi), field('Состояние', ss), btn('Сбросить', function () { f.q = ''; f.st = ''; draw(); }, '.vd-btn--ghost')]));
        var holder = h('div'); body.appendChild(card('Все боты и роботы — ' + bots.length, [holder], { q: 'bots' }));
        function paintRows() {
          var rows = bots.filter(function (b) {
            var st = !b.enabled ? 'off' : b.status;
            if (f.st && !(f.st === st || (f.st === 'wait' && st === 'off'))) return false;
            var s = (b.title + ' ' + b.about + ' ' + (BYKEY[BOT_PACK_KEY[b.package]] || {}).t).toLowerCase();
            return !f.q || s.indexOf(f.q.toLowerCase()) > -1;
          });
          clear(holder).appendChild(table([
            { t: 'Лампочка', f: function (b) { return h('span.vd-row', null, [botLamp(b), botStatus(b)]); } },
            { t: 'Бот', f: function (b) { return h('div', null, [h('div', { text: b.title }), b.critical ? h('small.vd-mute', { text: 'важный: деньги или закон' }) : null]); } },
            { t: 'За что отвечает', f: function (b) { return h('span.vd-tx2', { text: b.about }); } },
            { t: 'Когда работает', k: 'schedule_h' },
            { t: 'Где находится', f: function (b) { var k = (window.VSBotsHome && window.VSBotsHome(b.code, BYKEY)) || BOT_PACK_KEY[b.package] || 'bots_main', it = BYKEY[k] || {};   /* 17.10: дом бота — из «Справочника ботов» (vs-dash-botsdir) */ return btn((it.t || 'Боты') + ' →', function () { go(k); }, '.vd-btn--sm.vd-btn--ghost', 'pin'); } },
            { t: '', cls: 'vd-acts', f: function (b) {
              return h('span.vd-row', { style: 'justify-content:flex-end' }, [
                b.status === 'error' && can(['owner', 'admin']) ? btn('Починить', function () { fixBot(b, draw); }, '.vd-btn--sm.vd-btn--bad', 'tool') : null,
                btn('Настройки', function () { botCard(b, draw); }, '.vd-btn--sm', 'sliders')]);
            } }], rows, { min: 980 }));
        }
        paintRows();
      }
      draw();
    }).catch(function (e) { errorBox(body, e); });
  };
  function fixBot(b, redraw) {
    req(BOTS_API + '?action=restart', { method: 'POST', body: { id: b.id } }).then(function (j) {
      if (j.bot) { Object.keys(j.bot).forEach(function (k) { b[k] = j.bot[k]; }); }
      toast('Перезапуск поставлен в очередь. Если не поможет — главный бот откатит версию и позовёт людей.', 'Журнал', function () { go('bots_main'); });
      loadBadges(); redraw();
    }).catch(fail);
  }
  function botCard(b, redraw) {
    var k = BOT_PACK_KEY[b.package] || 'bots_main';
    var kv = h('dl.vd-kv', null, [
      h('dt', { text: 'Состояние' }), h('dd', null, botStatus(b)),
      h('dt', { text: 'За что отвечает' }), h('dd', { text: b.about }),
      h('dt', { text: 'Когда работает' }), h('dd', { text: b.schedule_h || 'по событию' }),
      h('dt', { text: 'Последний запуск' }), h('dd', { text: b.last_run || '—' }),
      h('dt', { text: 'Последний успешный' }), h('dd', { text: b.last_ok || '—' }),
      h('dt', { text: 'Следующий запуск' }), h('dd', { text: b.next_run || '—' }),
      h('dt', { text: 'Ошибок за сутки' }), h('dd', { text: String(b.errors_24h || 0) }),
      h('dt', { text: 'Где находится' }), h('dd', { text: (BYKEY[k] || {}).t || 'Боты и нейросети' })]);
    var body = h('div.vd-stack', null, [kv,
      swRow('Бот включён', b.kind === 'guardian' ? 'Главного бота выключить нельзя' : b.critical ? 'Важный бот: при выключении позовём Владельца' : 'Выключенный бот не запускается по расписанию', !!b.enabled, function (v, done) {
        req(BOTS_API + '?action=' + (v ? 'enable' : 'disable'), { method: 'POST', body: { id: b.id } }).then(function () { b.enabled = v; toast(v ? 'Бот включён' : 'Бот выключен'); redraw(); loadBadges(); }).catch(function (e) { fail(e); done(false); });
      }, { disabled: b.kind === 'guardian' || !can(['owner', 'admin']), locked: b.kind === 'guardian' })]);
    var btns = [{ t: 'Закрыть' }, { t: 'Журнал и версии', fn: function () { go('bots_main'); } }, { t: 'Открыть раздел', main: true, fn: function () { go(k); } }];
    if (MOD_BOTS[b.code]) btns.splice(1, 0, { t: 'Настройки модератора', fn: function () { go('modbots', { bot: b.code }); } });
    dialog('Бот: ' + b.title, body, btns);
  }

  /* 9.5 Боты-модераторы: настройки (вкл/выкл, слова, файл, исключения, чувствительность, действие, журнал) */
  SCREENS.modbots = function (box, opt) {
    var body = h('div'); box.appendChild(body); loading(body);
    get('modbots').then(function (j) {
      var bots = j.bots || []; if (!bots.length) { clear(body).appendChild(h('p.vd-mute', { text: 'Боты-модераторы не найдены.' })); return; }
      var cur = (opt.bot && bots.some(function (x) { return x.code === opt.bot; })) ? opt.bot : bots[0].code;
      clear(body);
      body.appendChild(h('p.vd-tx2', { style: 'margin-bottom:12px' }, ['Роботы, которые проверяют тексты и фото. Включение, расписание и починка — общие для всех ботов (пакет 56); здесь — их правила. ', q('modbots')]));
      body.appendChild(tabs(bots.map(function (b) { return [b.code, b.title, b.hits_new]; }), cur, function (k) { cur = k; paint(); }, 'Боты-модераторы'));
      var holder = h('div'); body.appendChild(holder);
      function paint() { modBot(holder, bots.filter(function (b) { return b.code === cur; })[0]); }
      paint();
    }).catch(function (e) { errorBox(body, e); });
  };
  function modBot(box, b) {
    clear(box);
    var cfg = JSON.parse(JSON.stringify(b.cfg || {}));
    var head = card(b.title, [h('p.vd-tx2', { text: b.about }), h('div.vd-row', { style: 'margin-top:10px' }, [b.pack ? h('span.vd-chip', { text: 'пакет ' + b.pack }) : null,
      b.enabled ? (b.status === 'error' ? status('broken', 'сломан') : status('on', 'работает')) : status('off', 'выключен')]),
      swRow('Бот включён', b.lock_note || 'Выключенный бот пропускает проверку — тексты идут дальше по обычным правилам', !!b.enabled, function (v, done) {
        post('modbot_toggle', { bot: b.code, on: v }).then(function () { b.enabled = v; toast(v ? 'Бот включён' : 'Бот выключен'); modBot(box, b); loadBadges(); }).catch(function (e) { fail(e); done(false); });
      }, { disabled: !can(['owner', 'admin']) })], { right: btn('Карточка бота', function () { go('bots_all'); }, '.vd-btn--sm.vd-btn--ghost', 'bot') });
    box.appendChild(head);
    if (b.kind === 'step') {
      box.appendChild(card('Настройки шага модерации', [h('p.vd-tx2', { text: 'Этот робот — шаг модерации объявлений живого сайта. Его ключи и порог настраиваются на своём экране (ключи хранятся зашифрованными).' }),
        h('div.vd-row', { style: 'margin-top:10px' }, [btn('Открыть настройки шага', function () { go(b.screen); }, '.vd-btn--main', 'sliders')])]));
    } else {
      var sens = h('input', { type: 'range', min: '1', max: '5', step: '1', value: String(cfg.sensitivity || 3), 'aria-label': 'Чувствительность от 1 до 5', style: 'width:100%' });
      var sensL = h('span.vd-num', { text: String(cfg.sensitivity || 3) });
      sens.addEventListener('input', function () { cfg.sensitivity = +sens.value; sensL.textContent = sens.value; });
      var acts = [['review', 'Отправить на проверку модератору'], ['reject', 'Отклонить сразу'], ['hide', 'Скрыть до проверки'], ['warn', 'Только предупредить автора'], ['log', 'Только записать в журнал']];
      var radios = h('div.vd-checks', { role: 'radiogroup', 'aria-label': 'Что делать при срабатывании' });
      acts.forEach(function (a) {
        var r = h('input', { type: 'radio', name: 'onhit_' + b.code, value: a[0], checked: (cfg.on_hit || 'review') === a[0] });
        r.addEventListener('change', function () { cfg.on_hit = a[0]; });
        radios.appendChild(h('label.vd-check', null, [r, h('span', { text: a[1] })]));
      });
      var ctxs = h('div.vd-checks');
      [['listing', 'Объявления'], ['review', 'Отзывы'], ['reply', 'Ответы продавцов'], ['complaint', 'Жалобы'], ['chat', 'Чат']].forEach(function (c) {
        var on = (cfg.contexts || []).indexOf(c[0]) > -1;
        var ch = h('input', { type: 'checkbox', value: c[0], checked: on });
        ch.addEventListener('change', function () { cfg.contexts = (cfg.contexts || []).filter(function (x) { return x !== c[0]; }); if (ch.checked) cfg.contexts.push(c[0]); });
        ctxs.appendChild(h('label.vd-check', null, [ch, h('span', { text: c[1] })]));
      });
      var g = h('div.vd-grid2');
      g.appendChild(card('Строгость и действие', [
        h('div.vd-row', null, [h('span.vd-tx2', { text: 'Чувствительность:' }), sensL, q('sens')]),
        h('div', { style: 'margin:8px 0 4px' }, sens), h('div.vd-row.vd-mute', { style: 'justify-content:space-between;font-size:12px' }, [h('span', { text: '1 — мягко' }), h('span', { text: '5 — строго' })]),
        h('div.vd-row', { style: 'margin:14px 0 8px' }, [h('h3', { text: 'Что делать при срабатывании' }), q('onhit')]), radios,
        swRow('Сообщать в колокольчик', 'Каждое срабатывание «отклонить/скрыть» придёт уведомлением модераторам', cfg.notify !== false, function (v) { cfg.notify = v; })]));
      g.appendChild(card('Где проверять', [ctxs, h('p.vd-help', { style: 'margin-top:8px', text: 'Галочки — где этот бот смотрит тексты.' })]));
      box.appendChild(g);
      box.appendChild(wordsCard(b, 'trigger', b.word_cats));
      box.appendChild(wordsCard(b, 'except', null));
      box.appendChild(h('div.vd-row', { style: 'margin:14px 0' }, [btn('Сохранить настройки', function () {
        post('modbot_save', { bot: b.code, cfg: { sensitivity: cfg.sensitivity || 3, on_hit: cfg.on_hit || 'review', notify: cfg.notify !== false, contexts: cfg.contexts || [] } })
          .then(function () { b.cfg = cfg; toast('Настройки бота сохранены'); }).catch(fail);
      }, '.vd-btn--main', 'check')]));
    }
    box.appendChild(hitsCard(b));
  }
  function wordsCard(b, list, cats) {
    var title = list === 'trigger' ? 'Слова-триггеры' : 'Исключения — никогда не нарушение';
    var holder = h('div'), st = { q: '', page: 1, sel: {} };
    var ta = h('textarea.vd-ta', { rows: '3', style: 'min-height:84px', placeholder: list === 'trigger' ? 'Одно или несколько слов: через запятую или с новой строки' : 'Например: команда, оскорбление*', 'aria-label': 'Новые слова' });
    var cat = cats ? select(cats, cats[0][0], { 'aria-label': 'Категория' }) : null;
    var kind = list === 'trigger' ? select([['word', 'Слово целиком'], ['prefix', 'Начало слова'], ['phrase', 'Фраза']], 'word', { 'aria-label': 'Как искать' }) : null;
    var file = h('input', { type: 'file', accept: '.txt,.csv,text/plain,text/csv', hidden: true, 'aria-label': 'Файл со словами' });
    file.addEventListener('change', function () {
      var fl = file.files && file.files[0]; if (!fl) return;
      if (fl.size > 1048576) { toast('Файл больше 1 МБ — разделите на части'); file.value = ''; return; }
      var fd = new FormData(); fd.append('file', fl); fd.append('bot', b.code); fd.append('list', list); if (cat) fd.append('category', cat.value); if (kind) fd.append('kind', kind.value);
      req(API + '?action=words_upload', { method: 'POST', body: fd }).then(function (j) { toast('Загружено: ' + fmt(j.added) + ', уже было: ' + fmt(j.skipped) + (j.bad ? ', пропущено строк: ' + fmt(j.bad) : '')); file.value = ''; load(); })
        .catch(function (e) { fail(e); file.value = ''; });
    });
    var addBtn = btn('Добавить', function () {
      var terms = ta.value.split(/[\n,;]+/).map(function (s) { return s.trim(); }).filter(Boolean);
      if (!terms.length) { toast('Впишите хотя бы одно слово'); ta.focus(); return; }
      post('words_add', { bot: b.code, list: list, terms: terms.slice(0, 200), category: cat ? cat.value : '', kind: kind ? kind.value : '' }).then(function (j) { ta.value = ''; toast('Добавлено: ' + fmt(j.added) + (j.skipped ? ', уже было: ' + fmt(j.skipped) : '')); load(); }).catch(fail);
    }, '', 'plus');
    var search = input('', { type: 'search', placeholder: 'Найти в списке', 'aria-label': 'Найти в списке' });
    search.addEventListener('input', function () { st.q = search.value; st.page = 1; clearTimeout(search._t); search._t = setTimeout(load, 300); });
    var delBtn = btn('Удалить выбранные', function () {
      var ids = Object.keys(st.sel).filter(function (k) { return st.sel[k]; }).map(Number);
      if (!ids.length) { toast('Отметьте слова галочками'); return; }
      dialog('Удалить ' + ids.length + ' из списка?', h('p', { text: 'Слова перестанут учитываться сразу. Удаление записывается в журнал; вернуть можно, добавив слово снова.' }), [{ t: 'Отмена' }, { t: 'Удалить', bad: true, fn: function () {
        post('words_del', { bot: b.code, list: list, ids: ids }).then(function (j) { st.sel = {}; toast('Удалено: ' + fmt(j.removed)); load(); }).catch(fail);
      } }]);
    }, '.vd-btn--ghost', 'trash');
    var form = h('div.vd-stack', null, [field(list === 'trigger' ? 'Новые слова' : 'Новые исключения', ta), h('div.vd-filters', null, [cat ? field('Категория', cat) : null, kind ? field('Как искать', kind) : null, addBtn,
      btn('Загрузить файлом .txt / .csv', function () { file.click(); }, '.vd-btn--ghost', 'upload'), file]),
      h('p.vd-help', { text: 'Файл: по одному слову в строке (или через запятую), до 1 МБ и 5000 строк, кодировка UTF-8. Повторы пропускаются.' })]);
    function load() {
      loading(holder);
      get('words', { bot: b.code, list: list, q: st.q, page: st.page }).then(function (j) {
        clear(holder);
        var rows = j.items || [];
        holder.appendChild(h('div.vd-row', { style: 'margin-bottom:8px' }, [h('span.vd-mute', { text: 'В списке: ' + fmt(j.total) }), h('span', { style: 'flex:1' }), delBtn]));
        holder.appendChild(table([
          { t: '', f: function (r) { var c = h('input', { type: 'checkbox', 'aria-label': 'Выбрать ' + r.term, checked: !!st.sel[r.id] }); c.addEventListener('change', function () { st.sel[r.id] = c.checked; }); return c; } },
          { t: 'Слово', f: function (r) { return h('span.vd-mono', { text: r.term }); } },
          { t: 'Категория', f: function (r) { return r.category_t || '—'; } },
          { t: 'Как искать', f: function (r) { return { word: 'слово', prefix: 'начало', phrase: 'фраза', regex: 'шаблон', emoji: 'смайл' }[r.kind] || '—'; } },
          { t: 'Состояние', f: function (r) { return r.active ? status('on', 'учитывается') : status('off', 'выключено'); } },
          { t: 'Кто добавил', k: 'by' }], rows, { empty: 'Список пуст.', min: 640 }));
        var pg = pager(st.page, j.pages || 1, function (p) { st.page = p; load(); }); if (pg) holder.appendChild(pg);
      }).catch(function (e) { errorBox(holder, e, load); });
    }
    load();
    return card(title, [form, h('div', { style: 'margin:12px 0 8px' }, search), holder], { q: list === 'trigger' ? 'words' : 'except' });
  }
  function hitsCard(b) {
    var holder = h('div');
    function load() {
      loading(holder);
      get('modbot_hits', { bot: b.code }).then(function (j) {
        clear(holder).appendChild(table([{ t: 'Когда', k: 'at' }, { t: 'Где', k: 'ctx_t' }, { t: 'Что нашлось', f: function (r) { return h('span.vd-mono', { text: r.found }); } },
          { t: 'Решение', f: function (r) { return r.decision === 'reject' ? status('bad', 'отклонено') : r.decision === 'review' ? status('wait', 'на проверке') : r.decision === 'pass' ? status('on', 'пропущено') : status('off', r.decision_t || 'записано'); } },
          { t: '', cls: 'vd-acts', f: function (r) { return r.s ? btn('Открыть', function () { go(r.s, { id: r.object_id }); }, '.vd-btn--sm') : null; } }], j.items || [], { empty: 'Срабатываний пока не было.', min: 640 }));
      }).catch(function (e) { errorBox(holder, e, load); });
    }
    load();
    return card('Журнал срабатываний', [h('p.vd-help', { style: 'margin-bottom:8px', text: 'Найденное показано замаскированным — полный текст видит модератор в очереди проверки.' }), holder], { right: btn('Обновить', load, '.vd-btn--sm', 'refresh') });
  }

  /* 9.6 Бухгалтер → Клиенты */
  SCREENS.clients = function (box, opt) {
    var body = h('div'); box.appendChild(body);
    var st = { q: opt.q || '', type: '', vip: '', filter: opt.filter || '', page: 1 };
    function load() {
      loading(body);
      get('clients', st).then(function (j) {
        clear(body);
        var s = j.summary || {};
        if (s.sync) body.appendChild(h('div.vd-note' + (s.sync.ok ? '.vd-note--ok' : '.vd-note--bad'), null, [h('span', { style: 'flex:1;min-width:200px', text: s.sync.ok ? 'Сверка пройдена: зарегистрированных ' + fmt(s.sync.users) + ', в «Клиентах» ' + fmt(s.sync.clients) + ' — никто не потерялся. Последняя сверка ботом: ' + (s.sync.at || '—') + '.' : 'Не хватает ' + fmt(s.sync.users - s.sync.clients) + ' клиентов — бот бухгалтера добавит их при следующей сверке.' }),
          can(['owner']) ? btn('Сверить сейчас', function () { post('clients_sync', {}).then(function (r) { toast('Сверка: добавлено ' + fmt(r.added)); load(); }).catch(fail); }, '.vd-btn--sm', 'refresh') : null]));
        var t = h('div.vd-tiles');
        t.appendChild(tile('Всего клиентов', fmt(s.total), 'каждый зарегистрированный', { ic: 'users', go: function () { st.type = ''; st.filter = ''; st.page = 1; load(); } }));
        t.appendChild(tile('Частные лица', fmt(s.private), '', { go: function () { st.type = 'private'; st.page = 1; load(); } }));
        t.appendChild(tile('Бизнес', fmt(s.business), '', { go: function () { st.type = 'business'; st.page = 1; load(); } }));
        t.appendChild(tile('Новые сегодня', fmt(s.today), 'попали автоматически', { tone: 'ok', go: function () { st.filter = 'today'; st.page = 1; load(); } }));
        t.appendChild(tile('С VIP', fmt(s.vip), '', { go: function () { st.vip = '1'; st.page = 1; load(); } }));
        body.appendChild(t);
        var qi = input(st.q, { type: 'search', placeholder: 'ID ВикСейл, почта или телефон (точно)', 'aria-label': 'Поиск клиента' });
        var ty = select([['', 'Все типы'], ['private', 'Частные лица'], ['business', 'Бизнес']], st.type, { 'aria-label': 'Тип' });
        var vp = select([['', 'VIP: все'], ['1', 'Только с VIP'], ['0', 'Без VIP']], st.vip, { 'aria-label': 'VIP' });
        var fl = select([['', 'За всё время'], ['today', 'Сегодня'], ['week', '7 дней'], ['migrated', 'Перенесены скриптом']], st.filter, { 'aria-label': 'Когда попали' });
        var find = function () { st.q = qi.value.trim(); st.type = ty.value; st.vip = vp.value; st.filter = fl.value; st.page = 1; load(); };
        qi.addEventListener('keydown', function (e) { if (e.key === 'Enter') find(); });
        body.appendChild(h('div.vd-filters', null, [field('Поиск', qi), field('Тип', ty), field('VIP', vp), field('Когда попали', fl), btn('Найти', find, '', 'search'), btn('Сбросить', function () { st = { q: '', type: '', vip: '', filter: '', page: 1 }; load(); }, '.vd-btn--ghost')]));
        body.appendChild(card('Клиенты — ' + fmt(j.total), [table([
          { t: 'ID ВикСейл', f: function (r) { return h('span.vd-mono', { text: r.vs_id }); } },
          { t: 'Клиент', k: 'name' },
          { t: 'Тип', f: function (r) { return r.type === 'business' ? status('on', 'бизнес') : status('off', 'частное лицо'); } },
          { t: 'Подписки', f: function (r) { return (r.subs || []).length ? h('span.vd-chips', null, r.subs.map(function (s) { return h('span.vd-chip', { text: s }); })) : '—'; } },
          { t: 'VIP', f: function (r) { return r.vip ? status('on', 'до ' + r.vip) : status('off', 'нет'); } },
          { t: 'ВикКойны', f: function (r) { return h('span.vd-num', { text: fmt(r.coins) }); } },
          { t: 'Оплаты', f: function (r) { return rub(r.paid_kop); } },
          { t: 'Возвраты', f: function (r) { return r.refund_kop ? rub(r.refund_kop) : '—'; } },
          { t: 'С нами с', k: 'since' },
          { t: '', cls: 'vd-acts', f: function (r) { return btn('Карточка', function () { clientCard(r.id); }, '.vd-btn--sm'); } }], j.items || [], { min: 1040 }), pager(st.page, j.pages || 1, function (p) { st.page = p; load(); })], { q: 'clients' }));
      }).catch(function (e) { errorBox(body, e, load); });
    }
    load();
  };
  function clientCard(id) {
    get('client', { id: id }).then(function (c) {
      var pays = table([{ t: 'Дата', k: 'at' }, { t: 'Что', k: 'what' }, { t: 'Сумма', f: function (r) { return rub(r.kop); } }, { t: 'Статус', f: function (r) { return r.state === 'paid' ? status('on', 'оплачено') : r.state === 'refund' ? status('bad', 'возврат') : status('wait', 'ждём банк'); } }], c.payments || [], { empty: 'Оплат пока не было.', min: 480 });
      var body = h('div.vd-stack', null, [
        h('dl.vd-kv', null, [h('dt', { text: 'ID ВикСейл' }), h('dd.vd-mono', { text: c.vs_id }), h('dt', { text: 'Клиент' }), h('dd', { text: c.name }),
          h('dt', { text: 'Тип' }), h('dd', null, c.type === 'business' ? status('on', 'бизнес' + (c.company ? ' · ' + c.company : '')) : status('off', 'частное лицо')),
          h('dt', { text: 'С нами с' }), h('dd', { text: c.since + (c.source === 'migration' ? ' (перенесён скриптом)' : ' (регистрация)') }),
          h('dt', { text: 'Подписки' }), h('dd', { text: (c.subs || []).join(', ') || 'нет' }),
          h('dt', { text: 'VIP' }), h('dd', null, c.vip ? status('on', 'до ' + c.vip) : status('off', 'нет')),
          h('dt', { text: 'ВикКойны' }), h('dd', { text: fmt(c.coins) + (c.coins_expiring ? ' · сгорят скоро: ' + fmt(c.coins_expiring) : '') }),
          h('dt', { text: 'Оплачено всего' }), h('dd', { text: rub(c.paid_kop) + ' · заказов ' + fmt(c.orders) }),
          h('dt', { text: 'Возвраты' }), h('dd', { text: c.refund_kop ? rub(c.refund_kop) : 'нет' })]),
        h('h3', { text: 'Последние оплаты' }), pays,
        h('p.vd-help', { text: 'Контакты скрыты (152-ФЗ). Полные данные видит только Владелец в «Бухгалтере» с записью в журнал.' })]);
      dialog('Карточка клиента', body, [{ t: 'Закрыть' }, { t: 'Профиль', fn: function () { go('users', { q: String(c.id) }); } }, { t: 'Начислить ВикКойны', fn: function () { go('acc'); } }, { t: 'Выписка в «Бухгалтере»', main: true, fn: function () { go('acc'); } }]);
    }).catch(fail);
  }

  /* 9.7 Клики по рекламе */
  SCREENS.adclicks = function (box) {
    var body = h('div'), per = 'today', tab = 'camp';
    box.appendChild(tabs([['today', 'Сегодня'], ['7', '7 дней'], ['30', '30 дней']], per, function (k) { per = k; load(); }, 'Период'));
    box.appendChild(body);
    function load() {
      loading(body);
      get('adclicks', { period: per }).then(function (j) {
        clear(body);
        var t = h('div.vd-tiles');
        t.appendChild(tile('Кликов', fmt(j.total), 'засчитано', { ic: 'cursor' }));
        t.appendChild(tile('Отсеяно подозрительных', fmt(j.bad), 'бюджет не списан', { tone: j.bad ? 'wait' : '', go: function () { go('adnative'); } }));
        t.appendChild(tile('Кампаний с кликами', fmt((j.by_campaign || []).length), '', { go: function () { go('admanager'); } }));
        t.appendChild(tile('Доля кликов в среднем', (j.ctr || 0).toLocaleString('ru-RU') + ' %', 'клики / показы'));
        body.appendChild(t);
        var holder = h('div');
        body.appendChild(card('Подробно', [tabs([['camp', 'По кампаниям'], ['dest', 'Куда ведут ссылки'], ['day', 'По дням']], tab, function (k) { tab = k; paint(); }, 'Разрез'), holder], { q: 'clicks' }));
        function paint() {
          clear(holder);
          if (tab === 'camp') holder.appendChild(table([{ t: 'Кампания', k: 'name' }, { t: 'Вид', k: 'kind' }, { t: 'Куда ведёт', f: function (r) { return h('span.vd-mono', { text: r.dest }); } }, { t: 'Показы', f: function (r) { return fmt(r.views); } }, { t: 'Клики', f: function (r) { return h('b.vd-num', { text: fmt(r.clicks) }); } }, { t: 'Статус', f: function (r) { return r.state === 'on' ? status('on', 'идёт') : r.state === 'wait' ? status('wait', 'на проверке') : status('off', 'остановлена'); } },
            { t: '', cls: 'vd-acts', f: function (r) { return btn('Открыть', function () { go(r.kind_key === 'native' ? 'adnative' : 'admanager'); }, '.vd-btn--sm'); } }], j.by_campaign || [], { min: 820 }));
          if (tab === 'dest') holder.appendChild(table([{ t: 'Сайт', f: function (r) { return h('span.vd-mono', { text: r.host }); } }, { t: 'Проверка сайта', f: function (r) { return r.ok ? status('on', 'проверен') : status('wait', 'ждёт проверки'); } }, { t: 'Клики', f: function (r) { return h('b.vd-num', { text: fmt(r.clicks) }); } }], j.by_dest || []));
          if (tab === 'day') holder.appendChild(table([{ t: 'День', k: 'day' }, { t: 'Показы', f: function (r) { return fmt(r.views); } }, { t: 'Клики', f: function (r) { return fmt(r.clicks); } }, { t: 'Отсеяно', f: function (r) { return fmt(r.bad); } }], j.by_day || []));
        }
        paint();
      }).catch(function (e) { errorBox(body, e, load); });
    }
    load();
  };

  /* 9.8 Сотрудники и роли */
  var ROLES_DESC = [['owner', 'Владелец', 'Руководит ВикСейл: деньги, цены, ключи, роли, сотрудники и журнал действий. Вход — с обязательным вторым шагом.'], ['admin', 'Администратор', 'Ведёт сайт каждый день: модерация, боты, контент, настройки, магазин. Администраторов может быть несколько.'],
    ['moderator', 'Модератор', 'Объявления, отзывы, жалобы, автомодератор, переписка по своим категориям, магазин (споры, товары).'], ['accountant', 'Бухгалтер', 'Финансовый директор: деньги, касса, отчёты, цены и тарифы, ключи, реквизиты, банки, доставка и Манго (с кодом из письма). Отвечает по оплатам, возвратам и документам в «Переписке» и «Жалобах», проверяет компании. Пароли сотрудников. Всё — в журнал Владельца.'],
    ['support', 'Поддержка', 'Помогает пользователям: обращения, заказы, вопросы по сайту.'], ['ads', 'Реклама', 'Рекламный менеджер, нативная реклама, клики, соцсети, Яндекс.'],
    ['editor', 'Редактор', 'Страницы, блог, помощь, пресса.']];   /* ОТВЕТЫ ИГОРЯ 18-10: роли «Безопасность» (security) больше нет */
  SCREENS.staff = function (box) {
    var body = h('div'); box.appendChild(body); loading(body);
    get('staff').then(function (j) {
      clear(body);
      if ((j.items || []).some(function (s) { return s.role === 'owner' && !s.twofa; })) body.appendChild(h('div.vd-note.vd-note--bad', { text: 'У Владельца не включён второй шаг входа. Без него новый дашборд не откроется.' }));
      var mayCred = j.can_cred != null ? !!j.can_cred : (ROLE === 'owner' || ROLE === 'accountant');   // Администратор — НИКОГДА (и в наладке); сервер проверяет сам
      body.appendChild(h('div.vd-note.vd-note--info', { text: 'Пароли, почты и состав администраторов меняют только Владелец и Бухгалтер — всегда, в том числе в наладке; вне наладки — с кодом на почту. Пароль и почту Владельца меняет только Владелец, код — всегда на адрес Владельца из конфига. Администраторы паролей не меняют (ни свой, ни чужие). Восстановление пароля Администратора — через Владельца или Бухгалтера, Владельца — через его почту.' }));
      if (mayCred) body.appendChild(card('Мой пароль', [h('p.vd-tx2', { text: ROLE === 'owner' ? 'Личный пароль Владельца. Подтверждение — только кодом на адрес Владельца из конфига (и в наладке). Центральный пароль входа для администраторов — отдельно, в «Безопасность входа».' : 'Свой пароль Бухгалтера. Подтверждение кодом на вашу почту.' }),
        h('div.vd-row', { style: 'margin-top:10px' }, btn('Сменить мой пароль', function () { myPassDlg(); }, '', 'key'))]));
      body.appendChild(card('Сотрудники', [table([{ t: 'Сотрудник', k: 'name' }, { t: 'Роль', f: function (s) { return roleName(s.role); } },
        { t: 'Почта для кодов', f: function (s) { return h('span.vd-mono', { text: s.email || '—' }); } },
        { t: '2FA', f: function (s) { return s.twofa ? status('on', 'включена') : status('wait', 'не включена'); } }, { t: 'Последний вход', k: 'last' },
        { t: '', cls: 'vd-acts', f: function (s) { return h('span.vd-row', { style: 'justify-content:flex-end;flex-wrap:nowrap' }, [
          s.anchored ? h('span.vd-chip', { title: 'Задана в защищённом файле на хостинге (пакет 60) — из админки не меняется', text: 'почта защищена' }) : (mayCred && (s.role !== 'owner' || ROLE === 'owner')) ? btn('Почта', function () { mailDlg(s); }, '.vd-btn--sm', 'mail') : null,
          mayCred && s.role !== 'owner' && s.id !== j.me ? btn('Пароль', function () { passDlg(s); }, '.vd-btn--sm', 'key') : null,
          ROLE === 'owner' && s.role !== 'owner' ? btn('Роль', function () { roleDlg(s); }, '.vd-btn--sm') : null,
          mayCred && s.role !== 'owner' && s.role !== 'accountant' ? btn('Отключить', function () { delDlg(s); }, '.vd-btn--sm.vd-btn--bad', 'trash') : null]); } }], j.items || [], { min: 980 }),
        mayCred ? h('div.vd-row', { style: 'margin-top:10px' }, btn('Добавить администратора', function () { addDlg(); }, '.vd-btn--main', 'plus')) : null, h('p.vd-help', { style: 'margin-top:8px' }, ['Важные действия подтверждаются кодом на почту Владельца или Бухгалтера. ', q('confirm')])]));
      body.appendChild(card('Что делает каждая роль', [table([{ t: 'Роль', k: 1 }, { t: 'Что делает', k: 2 }], ROLES_DESC.map(function (r) { return { 1: r[1], 2: r[2] }; }))], { q: 'roles' }));
      var tm = h('div'); body.appendChild(card('Памятка «Администрация» в шапке', [h('p.vd-help', { style: 'margin-bottom:8px', text: 'Кто есть кто — показывается сотрудникам при наведении на «Администрация». Имена хранятся в базе, не в коде; меняет только Владелец.' }), tm]));
      get('team').then(function (t) {
        tm.appendChild(table([{ t: 'Роль', k: 'role_t' }, { t: 'Кто', f: function (m) { return m.name || 'не назначен'; } }, { t: 'Что делает', f: function (m) { return (m.can || []).join('; '); } },
          { t: '', cls: 'vd-acts', f: function (m) { return can(['owner']) ? btn('Изменить', function () { teamDlg(m); }, '.vd-btn--sm') : null; } }], t.members || [], { min: 720 }));
      }).catch(function (e) { errorBox(tm, e); });
    }).catch(function (e) { errorBox(body, e); });
    function teamDlg(m) {
      var nm = input(m.name || '', { 'aria-label': 'Фамилия, имя, отчество', maxlength: '120', autocomplete: 'off' });
      var sh = select([['1', 'Показывать в памятке'], ['0', 'Скрыть из памятки']], m.shown === false ? '0' : '1', { 'aria-label': 'Показ' });
      dialog('Администрация: ' + m.role_t, h('div.vd-stack', null, [field('Фамилия, имя, отчество', nm, 'Только для сотрудников админки — наружу не выводится.'), field('Показ', sh)]),
        [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function (close) { post('team_save', { role: m.role, name: nm.value.trim(), shown: sh.value === '1' }).then(function () { close(); team = null; toast('Памятка обновлена'); go('staff'); }).catch(fail); return false; } }]);
    }
    function addDlg() {
      var nm = input('', { 'aria-label': 'Фамилия, имя, отчество', autocomplete: 'off' }), lg = input('', { 'aria-label': 'Логин', autocomplete: 'off' }), em = input('', { type: 'email', 'aria-label': 'Почта для кодов', autocomplete: 'off' });
      dialog('Новый Администратор', h('div.vd-stack', null, [field('Фамилия, имя, отчество', nm), field('Логин', lg, 'Латиница, цифры, точка, дефис. У каждого администратора — свой логин и свой журнал.'), field('Почта для кодов входа', em),
        h('p.vd-help', { text: 'Пароль выдаётся отдельно кнопкой «Пароль» (Владелец или Бухгалтер). На наладку, «Финансы» и журнал Владельца действуют те же правила, что для всех администраторов. Владельцу и Бухгалтеру уйдёт письмо-тревога.' })]),
        [{ t: 'Отмена' }, { t: 'Добавить', main: true, fn: function (close) { post('staff_add', { name: nm.value.trim(), login: lg.value.trim(), email: em.value.trim() }).then(function () { close(); toast('Администратор добавлен — выдайте ему пароль'); go('staff'); }).catch(fail); return false; } }]);
    }
    function delDlg(s) {
      dialog('Отключить: ' + s.name + '?', h('p', { text: 'Учётка отключается, все сеансы закрываются, допуск в «Финансы» снимается. Журнал его действий остаётся. Владельцу и Бухгалтеру уйдёт письмо.' }),
        [{ t: 'Отмена' }, { t: 'Отключить', bad: true, fn: function () { post('staff_del', { id: s.id }).then(function () { toast('Сотрудник отключён'); go('staff'); }).catch(fail); } }]);
    }
    function myPassDlg() {
      var p0 = input('', { type: 'password', autocomplete: 'current-password', 'aria-label': 'Текущий пароль' }), p1 = input('', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Новый пароль' }), p2 = input('', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Повтор' });
      dialog('Сменить мой пароль', h('div.vd-stack', null, [field('Текущий пароль', p0), field('Новый пароль', p1, 'Не короче 12 знаков.'), field('Повтор', p2)]),
        [{ t: 'Отмена' }, { t: 'Сменить', main: true, fn: function (close) {
          if (p1.value.length < 12) { toast('Пароль — не короче 12 знаков'); return false; } if (p1.value !== p2.value) { toast('Пароли не совпадают'); return false; }
          post('my_pass', { old: p0.value, password: p1.value }).then(function () { close(); toast('Пароль изменён. Письмо-тревога ушло Владельцу и Бухгалтеру.'); }).catch(fail); return false; } }]);
    }
    function mailDlg(s) {
      var em = input(s.email || '', { type: 'email', 'aria-label': 'Почта для кодов', autocomplete: 'off' });
      dialog('Почта: ' + s.name, h('div.vd-stack', null, [field('Почта для кодов входа', em, 'На неё приходят коды входа этого сотрудника.')]),
        [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function (close) { post('staff_mail', { id: s.id, email: em.value.trim() }).then(function () { close(); toast('Почта сохранена'); go('staff'); }).catch(fail); return false; } }]);
    }
    function passDlg(s) {
      var p1 = input('', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Новый пароль' }), p2 = input('', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Повтор пароля' });
      dialog('Новый пароль: ' + s.name, h('div.vd-stack', null, [field('Новый пароль', p1, 'Не короче 12 знаков. Передайте сотруднику лично; после входа он сменит его сам.'), field('Повтор', p2)]),
        [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function (close) {
          if (p1.value.length < 12) { toast('Пароль — не короче 12 знаков'); return false; } if (p1.value !== p2.value) { toast('Пароли не совпадают'); return false; }
          post('staff_pass', { id: s.id, password: p1.value }).then(function () { close(); toast('Пароль изменён. Все сеансы сотрудника закрыты.'); }).catch(fail); return false; } }]);
    }
    function roleDlg(s) {
      var sel = select(ROLES_DESC.filter(function (r) { return r[0] !== 'owner'; }).map(function (r) { return [r[0], r[1]]; }), s.role, { 'aria-label': 'Новая роль' });
      var pw = input('', { type: 'password', autocomplete: 'current-password', 'aria-label': 'Ваш пароль' });
      dialog('Роль: ' + s.name, h('div.vd-stack', null, [field('Новая роль', sel), field('Ваш пароль (подтверждение)', pw, 'Смена роли записывается в журнал действий.')]),
        [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function (close) { post('role_set', { id: s.id, role: sel.value, password: pw.value }).then(function () { close(); toast('Роль изменена'); go('staff'); }).catch(fail); return false; } }]);
    }
  };

  /* 9.9 Журнал действий */
  SCREENS.audit = function (box) {
    var body = h('div'), page = 1; box.appendChild(body);
    function load() {
      loading(body);
      get('audit', { page: page }).then(function (j) {
        clear(body).appendChild(card('Журнал действий сотрудников', [h('p.vd-help', { style: 'margin-bottom:8px', text: 'Каждое изменение в новом дашборде: кто, когда, что. Хранится 3 года. Сетевой адрес — только обезличенно.' }),
          table([{ t: 'Когда', k: 'at' }, { t: 'Кто', k: 'who' }, { t: 'Роль', f: function (r) { return roleName(r.role); } }, { t: 'Действие', k: 'what' }, { t: 'Объект', k: 'target' }], j.items || [], { min: 720 }),
          pager(page, j.pages || 1, function (p) { page = p; load(); })]));
      }).catch(function (e) { errorBox(body, e, load); });
    }
    load();
  };

  /* 9.10 Карта: что было в живой админке → куда перенесено */
  var OLD_MAP = [['Дашборд (5 плиток: страниц, категорий, активных объявлений, на модерации, администраторов)', 'today', 'Плитки сохранены на «Сегодня» внизу + живые цифры'],
    ['Контент → Страницы', 'pages', ''], ['Контент → Категории', 'pagecats', ''], ['Объявления → Категории объявлений', 'adcats', ''], ['Объявления → Поля объявлений', 'adfields', ''],
    ['Объявления → Все объявления', 'ads', 'плитки-фильтры + массовые действия'], ['Локация → Страны', 'countries', ''], ['Локация → Города', 'cities', ''], ['Локация → Метро', 'metro', ''],
    ['Модерация → Обзор', 'mod_overview', ''], ['Модерация → Текстовая модерация', 'mod_text', 'ключ — зашифрован, как было'], ['Модерация → Модерация изображений', 'mod_img', '19 категорий'],
    ['Модерация → Запуск по расписанию', 'mod_cron', 'токен скрыт, «Генерировать» осталось'], ['Модерация → Затирка номеров', 'mod_overview', 'Старые настройки шага — через «Обзор модерации».'],
    ['Отзывы', 'reviews', '6 счётчиков, поиск, массовые действия'], ['Пользователи', 'users', ''], ['Переписка', 'messages', ''], ['Настройки (Параметры сайта; Безопасность и пароль)', 'settings', 'обе вкладки'],
    ['Изображения (Размеры; Водяной знак)', 'images', 'обе вкладки'], ['СМС-уведомления', 'sms', 'подтверждение звонком Манго; SMS — запасной способ пакета 58 (настройки — «Связь и номер»)'], ['На сайт', '__site', 'Главная страница сайта, в новой вкладке'], ['Выход', '__logout', 'Штатный выход из административной сессии']];
  SCREENS.map = function (box) {
    function mapDestination(row) {
      if (row[1] === '__site') return h('a.vd-btn.vd-btn--sm.vd-btn--ghost', {
        href: DEMO ? '#' : '/', target: DEMO ? null : '_blank', rel: 'noopener noreferrer', text: 'Открыть сайт',
        on: { click: function (event) { if (DEMO) { event.preventDefault(); toast('В демо сайт не открывается — на сайте ссылка ведёт на главную ВикСейл'); } } }
      });
      if (row[1] === '__logout') return h('span.vd-help', { text: 'Кнопка «Выход» находится внизу бокового меню.' });
      var item = BYKEY[row[1]];
      if (!item || item.nomenu) return h('span.vd-mute', { text: 'Недоступно текущей роли' });
      var group = MENU.groups.filter(function (entry) { return entry.key === item.group; })[0];
      return btn((group ? group.t + ' → ' : '') + item.t, function () { go(row[1]); }, '.vd-btn--sm.vd-btn--ghost');
    }
    box.appendChild(h('div.vd-note.vd-note--info', { text: 'Здесь сопоставлены пункты прежней админки и текущего меню. Эта карта помогает найти раздел; его рабочие функции проверяются отдельно по чек-листу.' }));
    box.appendChild(card('Было в живой админке → стало в новом дашборде', [table([
      { t: 'Было', k: 0 }, { t: 'Стало', f: mapDestination }, { t: 'Примечание', k: 2 }
    ], OLD_MAP, { min: 760 })]));
    var add_ = ITEMS.filter(function (item) { return !item.old && !item.nomenu && item.key !== 'map'; });
    box.appendChild(card('Новое — из наших пакетов и этого пакета: ' + add_.length, [table([
      { t: 'Раздел', f: function (item) { return btn(item.t, function () { go(item.key); }, '.vd-btn--sm.vd-btn--ghost'); } },
      { t: 'Группа', f: function (item) { return (MENU.groups.filter(function (group) { return group.key === item.group; })[0] || {}).t || '—'; } },
      { t: 'Пакет', f: function (item) { return item.pack || '59'; } }
    ], add_, { min: 560 })]));
  };

  /* 9.11 Интернет-магазин: короткие очереди (полные разделы — пакет 55) */
  function shopScreen(tabKey) {
    return function (box) {
      var body = h('div'); box.appendChild(body); loading(body);
      get('shop_queue', { tab: tabKey }).then(function (j) {
        clear(body);
        body.appendChild(h('p.vd-tx2', { style: 'margin-bottom:12px', text: 'Интернет-магазин — отдельно от доски объявлений: здесь только заказы, споры и товары магазинов.' }));
        var t = h('div.vd-tiles');
        (j.tiles || []).forEach(function (x) { t.appendChild(tile(x.t, fmt(x.n), x.sub, { tone: x.tone, badge: x.badge, go: function () { go(x.s); } })); });
        body.appendChild(t);
        var cols = tabKey === 'orders' ? [{ t: '№', k: 'id' }, { t: 'Товар', k: 'title' }, { t: 'Покупатель', k: 'buyer' }, { t: 'Статус', f: function (r) { return status(r.st, r.st_t); } }, { t: 'Создан', k: 'at' }]
          : tabKey === 'disputes' ? [{ t: '№', k: 'id' }, { t: 'Заказ', k: 'order' }, { t: 'Причина', k: 'reason' }, { t: 'Срок ответа', k: 'due' }, { t: 'Статус', f: function (r) { return status(r.st, r.st_t); } }]
          : [{ t: '№', k: 'id' }, { t: 'Товар', k: 'title' }, { t: 'Продавец', k: 'seller' }, { t: 'Ждёт', k: 'wait' }, { t: 'Статус', f: function (r) { return status(r.st, r.st_t); } }];
        cols.push({ t: '', cls: 'vd-acts', f: function () { return btn('Открыть', function () { go('shop_home'); }, '.vd-btn--sm'); } });
        body.appendChild(card(BYKEY['shop_' + tabKey].t, [table(cols, j.items || [], { min: 760 })], { right: btn('Полный раздел (пакет 55)', function () { go('shop_home'); }, '.vd-btn--sm', 'ext') }));
      }).catch(function (e) { errorBox(body, e); });
    };
  }
  SCREENS.shop_orders = shopScreen('orders'); SCREENS.shop_disputes = shopScreen('disputes'); SCREENS.shop_moder = shopScreen('moder');

  /* ---------- 10. Разделы живой админки в новом оформлении (то же содержимое, те же таблицы) ---------- */
  var ST_MAP = { active: ['on', 'активно'], on: ['on', 'включено'], moderation: ['wait', 'на модерации'], wait: ['wait', 'ожидает'], hidden: ['off', 'скрыто'], off: ['off', 'выключено'], draft: ['off', 'черновик'],
    rejected: ['bad', 'отклонено'], expired: ['bad', 'истекло'], blocked: ['bad', 'заблокирован'], error: ['broken', 'сломано'], published: ['on', 'опубликован'], failed_ai: ['bad', 'не прошёл ИИ'] };
  function stCell(v) { var m = ST_MAP[v] || ['off', v || '—']; return status(m[0], m[1]); }
  var LEGACY = {
    ads: { tiles: [['moderation', 'На модерации', 'wait'], ['active', 'Активные', 'ok'], ['rejected', 'Отклонённые', 'bad'], ['expired', 'Истёкшие', '']],
      filters: [['q', 'Поиск: заголовок, номер, автор'], ['status', 'Статус', [['', 'Все статусы'], ['moderation', 'На модерации'], ['active', 'Активные'], ['rejected', 'Отклонённые'], ['expired', 'Истёкшие']]], ['modtext', 'Текст модерации', [['', 'Все'], ['pass', 'Прошли ИИ'], ['fail', 'Не прошли ИИ']]]],
      mass: [['approve', 'Одобрить'], ['reject', 'Отклонить'], ['expire', 'Снять с публикации']],
      cols: [['id', 'ID'], ['photo', 'Фото', 'thumb'], ['title', 'Заголовок'], ['photos', 'Фото, шт.'], ['category', 'Категория'], ['author', 'Автор'], ['status', 'Статус', 'st']], acts: ['open', 'approve', 'reject'] },
    adcats: { add: 'Добавить категорию', filters: [['q', 'Поиск по названию'], ['parent', 'Родитель', [['', 'Все родительские категории'], ['0', 'Корневые']]], ['sort', 'Порядок', [['tree', 'По иерархии и сортировке'], ['name', 'По названию']]]],
      cols: [['id', 'ID'], ['name', 'Название'], ['slug', 'Slug', 'mono'], ['parent', 'Родитель'], ['status', 'Статус', 'sw']], acts: ['edit', 'del'], form: [['name', 'Название'], ['slug', 'Slug'], ['parent', 'Родитель', null, 'cat'], ['icon', 'Значок']] },
    adfields: { add: 'Добавить поле', filters: [['q', 'Поиск по названию или адресу']],
      cols: [['id', 'ID'], ['name', 'Название'], ['slug', 'Адрес поля', 'codeq'], ['type', 'Тип'], ['req', 'Обяз.'], ['glob', 'Глоб.'], ['width', 'Ширина'], ['cats', 'Категорий']], acts: ['edit', 'del'], form: [['name', 'Название'], ['slug', 'Slug'], ['type', 'Тип', [['select', 'Выпадающий список'], ['number', 'Число'], ['text', 'Текст'], ['checkbox', 'Чекбокс'], ['textarea', 'Текстовая область'], ['geo', 'Гео-каскад']]], ['width', 'Ширина']] },
    pages: { add: 'Добавить страницу', filters: [['q', 'Поиск по названию'], ['cat', 'Категория', [['', 'Все категории'], ['legal', 'Юридическая информация'], ['rules', 'Правила площадки'], ['business', 'Для бизнеса'], ['company', 'О компании'], ['help', 'Помощь и поддержка'], ['news', 'Новости и акции'], ['security', 'Безопасность']]], ['status', 'Статус', [['', 'Все статусы'], ['published', 'Опубликованы'], ['hidden', 'Скрыты']]]],
      cols: [['id', 'ID'], ['title', 'Заголовок'], ['slug', 'Slug', 'mono'], ['cat', 'Категория'], ['status', 'Статус', 'sw'], ['updated', 'Обновлено']], acts: ['edit', 'del'], form: [['title', 'Заголовок'], ['slug', 'Slug'], ['cat', 'Категория']] },
    pagecats: { add: 'Добавить категорию', cols: [['id', 'ID'], ['name', 'Название'], ['slug', 'Адрес в ссылке (связь со страницами)', 'mono'], ['pages', 'Страниц в категории'], ['sort', 'Сортировка'], ['status', 'Статус', 'sw']], acts: ['edit', 'del'], form: [['name', 'Название'], ['slug', 'Slug'], ['sort', 'Сортировка']] },
    countries: { add: 'Добавить страну', filters: [['q', 'Поиск по названию, адресу, коду страны']], cols: [['id', 'ID'], ['name', 'Название'], ['slug', 'Slug', 'mono'], ['iso2', 'ISO2'], ['iso3', 'ISO3'], ['phone', 'Тел. код'], ['cities', 'Городов'], ['sort', 'Сортировка'], ['status', 'Статус', 'sw']], acts: ['edit', 'del'], form: [['name', 'Название'], ['slug', 'Slug'], ['iso2', 'ISO2'], ['iso3', 'ISO3'], ['phone', 'Тел. код'], ['sort', 'Сортировка']] },
    cities: { add: 'Добавить город', filters: [['q', 'Поиск по названию, адресу'], ['country', 'Страна', [['', 'Все страны'], ['1', 'Россия']]]], cols: [['id', 'ID'], ['name', 'Название'], ['country', 'Страна'], ['slug', 'Slug', 'mono'], ['coords', 'Координаты', 'mono'], ['tz', 'Часовой пояс'], ['sort', 'Сортировка'], ['status', 'Статус', 'sw']], acts: ['edit', 'del'], form: [['name', 'Название'], ['slug', 'Slug'], ['coords', 'Координаты'], ['tz', 'Часовой пояс'], ['sort', 'Сортировка']] },
    metro: { add: 'Добавить станцию метро', filters: [['q', 'Поиск по названию, адресу, городу'], ['country', 'Страна', [['', 'Все страны'], ['1', 'Россия']]], ['city', 'Город', [['', 'Все города'], ['Москва', 'Москва'], ['Санкт-Петербург', 'Санкт-Петербург'], ['Казань', 'Казань'], ['Новосибирск', 'Новосибирск']]]], cols: [['id', 'ID'], ['name', 'Название'], ['country', 'Страна'], ['city', 'Город'], ['slug', 'Slug', 'mono'], ['coords', 'Координаты', 'mono'], ['sort', 'Сортировка'], ['status', 'Статус', 'sw']], acts: ['edit', 'del'], form: [['name', 'Название'], ['city', 'Город'], ['slug', 'Slug'], ['coords', 'Координаты'], ['sort', 'Сортировка']] },
    users: { filters: [['q', 'Поиск по почте или имени'], ['status', 'Статус', [['', 'Все статусы'], ['active', 'Активные'], ['blocked', 'Заблокированные']]], ['kind', 'Кто', [['', 'Все'], ['private', 'Частные'], ['business', 'Бизнес']]]], mass: [['block', 'Заблокировать'], ['unblock', 'Разблокировать']],
      cols: [['id', 'ID', 'mono'], ['name', 'Пользователь', 'ava'], ['email', 'Почта (скрыта)', 'mono'], ['status', 'Статус', 'sw'], ['ads', 'Объявления'], ['reg', 'Регистрация']], acts: ['client', 'edit'] },
    messages: { filters: [['q', 'Почта, имя или объявление']], cols: [['id', 'ID'], ['ad', 'Объявление'], ['buyer', 'Покупатель'], ['seller', 'Продавец'], ['n', 'Сообщений'], ['last', 'Последнее сообщение'], ['status', 'Статус', 'st']], acts: ['open'] },
    reviews: { tiles: [['', 'Всего', ''], ['moderation', 'На проверке', 'wait'], ['published', 'Опубликованы', 'ok'], ['failed_ai', 'Не прошли ИИ', 'bad'], ['rejected', 'Отклонены', 'bad'], ['hidden', 'Скрыты', '']],
      filters: [['q', 'Поиск (почта, имя, текст)'], ['rate', 'Оценка', [['', 'Все оценки'], ['5', '5'], ['4', '4'], ['3', '3'], ['2', '2'], ['1', '1']]], ['seller', 'Номер продавца']], mass: [['publish', 'Опубликовать'], ['hide', 'Скрыть'], ['reject', 'Отклонить']],
      cols: [['id', 'ID'], ['rate', 'Оценка'], ['text', 'Отзыв'], ['buyer', 'Покупатель'], ['seller', 'Продавец'], ['ad', 'Объявление'], ['status', 'Статус', 'st'], ['date', 'Дата']], acts: ['publish', 'hide'] }
  };
  function legacyScreen(box, name) {
    var def = LEGACY[name], st = { page: 1, sel: {} }, body = h('div');
    (def.filters || []).forEach(function (f) { st[f[0]] = ''; });
    var o = state.opt || {}; if (o.q) st.q = o.q; if (o.filter === 'today') st.today = '1'; if (o.uid) st.uid = String(o.uid); if (o.net) st.net = o.net;
    box.appendChild(body);
    function load() {
      loading(body);
      var p = { screen: name, page: st.page }; Object.keys(st).forEach(function (k) { if (k !== 'sel' && k !== 'page') p[k] = st[k]; });
      get('legacy_list', p).then(function (j) { paint(j); }).catch(function (e) { errorBox(body, e, load); });
    }
    function paint(j) {
      clear(body);
      if (st.today || st.uid || st.net) body.appendChild(h('div.vd-note.vd-note--info', null, [h('span', { style: 'flex:1', text: 'Фильтр: ' + (st.today ? 'поданы сегодня ' : '') + (st.uid ? 'аккаунт № ' + st.uid + ' ' : '') + (st.net ? 'сеть ' + st.net : '') }), btn('Снять фильтр', function () { st.today = st.uid = st.net = ''; load(); }, '.vd-btn--sm')]));
      if (def.tiles) {
        var t = h('div.vd-tiles');
        def.tiles.forEach(function (x) { t.appendChild(tile(x[1], fmt((j.counts || {})[x[0] || 'all']), st.status === x[0] && x[0] ? 'выбрано' : 'нажмите — отфильтровать', { tone: x[2], go: function () { st.status = x[0]; st.page = 1; load(); } })); });
        body.appendChild(t);
      }
      var fb = h('div.vd-filters');
      (def.filters || []).forEach(function (f) {
        var el = f[2] ? select(f[2], st[f[0]], { 'aria-label': f[1] }) : input(st[f[0]], { type: 'search', placeholder: f[1], 'aria-label': f[1] });
        el.addEventListener(f[2] ? 'change' : 'keydown', function (e) { if (f[2] || e.key === 'Enter') { st[f[0]] = el.value; st.page = 1; load(); } });
        el.setAttribute('data-f', f[0]); fb.appendChild(field(f[2] ? f[1] : 'Поиск', el));
      });
      if (def.filters) {
        fb.appendChild(btn('Найти', function () { fb.querySelectorAll('[data-f]').forEach(function (el) { st[el.getAttribute('data-f')] = el.value; }); st.page = 1; load(); }, '', 'search'));
        fb.appendChild(btn('Сбросить', function () { (def.filters || []).forEach(function (f) { st[f[0]] = ''; }); st.status = ''; st.page = 1; load(); }, '.vd-btn--ghost'));
      }
      if (def.add) fb.appendChild(btn(def.add, function () { editDlg(def, name, null, load); }, '.vd-btn--main', 'plus'));
      body.appendChild(fb);
      var cols = [];
      if (def.mass) cols.push({ t: '', f: function (r) { var c = h('input', { type: 'checkbox', 'aria-label': 'Выбрать ' + r.id, checked: !!st.sel[r.id] }); c.addEventListener('change', function () { st.sel[r.id] = c.checked; }); return c; } });
      def.cols.forEach(function (c) {
        cols.push({ t: c[1], f: function (r) {
          var v = r[c[0]];
          if (c[2] === 'st') return stCell(v);
          if (c[2] === 'sw') return h('span.vd-row', { style: 'flex-wrap:nowrap' }, [sw(v === 'active' || v === 'published' || v === 'on', 'Включить: ' + (r.name || r.title || r.id), function (on, done) {
            post('legacy_toggle', { screen: name, id: r.id, on: on }).then(function () { r[c[0]] = on ? 'active' : 'hidden'; toast(on ? 'Включено' : 'Выключено'); load(); }).catch(function (e) { fail(e); done(false); });
          }), stCell(v)]);
          if (c[2] === 'thumb') return h('span.vd-thumb', { role: 'img', 'aria-label': 'Фото' });
          if (c[2] === 'ava') return h('span.vd-row', { style: 'flex-wrap:nowrap' }, [h('span.vd-ava', { text: String(v || '?').charAt(0) }), h('span', { text: v })]);
          if (c[2] === 'codeq') { var qb = q('field_code', 'Служебный адрес поля'); qb.setAttribute('data-text', 'Служебный адрес поля для разработчика: ' + (v == null ? '—' : String(v)) + '. Менять не нужно — по нему поле связано с объявлениями.'); return qb; }   // 17.10: никакой латиницы в интерфейсе — код поля под «?»
          if (c[2] === 'mono') return h('span.vd-mono', { text: v == null ? '—' : String(v) });
          return v == null || v === '' ? '—' : String(v);
        } });
      });
      cols.push({ t: 'Действия', cls: 'vd-acts', f: function (r) {
        return h('span.vd-row', { style: 'justify-content:flex-end;flex-wrap:nowrap' }, (def.acts || []).map(function (a) {
          if (a === 'edit') return h('button.vd-btn.vd-btn--sm.vd-btn--ic', { type: 'button', 'aria-label': 'Изменить', on: { click: function () { editDlg(def, name, r, load); } } }, svg('pen'));
          if (a === 'del') return h('button.vd-btn.vd-btn--sm.vd-btn--ic.vd-btn--bad', { type: 'button', 'aria-label': 'Удалить', on: { click: function () { delDlg(name, r, load); } } }, svg('trash'));
          if (a === 'client') return btn('Клиент', function () { go('clients', { q: String(r.id).replace(/\D/g, '') }); }, '.vd-btn--sm.vd-btn--ghost');
          var lbl = { open: 'Открыть', approve: 'Одобрить', reject: 'Отклонить', publish: 'Опубликовать', hide: 'Скрыть' }[a];
          return btn(lbl, function () { if (a === 'open') openRow(name, r); else massDo(name, a, [r.id], load); }, '.vd-btn--sm' + (a === 'reject' ? '.vd-btn--bad' : ''));
        }));
      } });
      var tblCard = card((BYKEY[name] || {}).t + (j.total != null ? ' — ' + fmt(j.total) : ''), [], { q: 'statuses' });
      if (def.mass) {
        var ms = select([['', 'Массовое действие…']].concat(def.mass), '', { 'aria-label': 'Массовое действие', style: 'max-width:260px' });
        tblCard.appendChild(h('div.vd-row', { style: 'margin-bottom:10px' }, [h('span.vd-mute', { text: 'Выбрано: ' }), h('span.vd-num', { text: String(Object.keys(st.sel).filter(function (k) { return st.sel[k]; }).length) }), ms,
          btn('Применить', function () { var ids = Object.keys(st.sel).filter(function (k) { return st.sel[k]; }); if (!ms.value) { toast('Выберите действие'); return; } if (!ids.length) { toast('Отметьте строки галочками'); return; } massDo(name, ms.value, ids, function () { st.sel = {}; load(); }); }, '.vd-btn--sm')]));
      }
      tblCard.appendChild(table(cols, j.items || [], { min: 860 }));
      var pg = pager(st.page, j.pages || 1, function (p) { st.page = p; load(); }); if (pg) tblCard.appendChild(pg);
      body.appendChild(tblCard);
    }
    load();
  }
  function massDo(screen, act, ids, done) { post('legacy_action', { screen: screen, act: act, ids: ids.map(Number) }).then(function (j) { toast('Готово: ' + fmt(j.done || ids.length)); done(); loadBadges(); }).catch(fail); }
  function openRow(screen, r) {
    if (VD.openRecord) return VD.openRecord(screen, r);
    var RU = { id: 'Номер', name: 'Название', title: 'Заголовок', status: 'Состояние', author: 'Автор', category: 'Категория', parent: 'Родитель', buyer: 'Покупатель', seller: 'Продавец', text: 'Текст', rate: 'Оценка', date: 'Дата', updated: 'Обновлено', reg: 'Регистрация', city: 'Город', country: 'Страна' };
    var kv = h('dl.vd-kv'); Object.keys(r).forEach(function (k) { var v = r[k]; if (!RU[k] || v == null || v === '' || typeof v === 'object') return; kv.appendChild(h('dt', { text: RU[k] })); kv.appendChild(h('dd', null, k === 'status' ? stCell(v) : String(v))); });
    dialog((r.title || r.name || 'Подробно'), kv, [{ t: 'Закрыть' }]);
  }
  function editDlg(def, screen, r, done) {
    var form = h('div.vd-form'), els = {};
    (def.form || []).forEach(function (f) { var el = f[3] === 'cat' ? select([['', 'Корень — раздел первого уровня']].concat(r && r[f[0]] ? [[r[f[0]], r[f[0]]]] : []), r ? r[f[0]] || '' : '', { 'aria-label': f[1], 'data-vs-catpick': 'any', 'data-vs-catpick-val': 'id' })   /* 18.10: поле-категория — «Подсказчик категорий» ядра */
      : f[2] ? select(f[2], r ? r[f[0]] : '', { 'aria-label': f[1] }) : input(r ? r[f[0]] : '', { 'aria-label': f[1], maxlength: '190' }); els[f[0]] = el; form.appendChild(field(f[1], el)); });
    dialog(r ? 'Изменить № ' + r.id : (def.add || 'Добавить'), form, [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function (close) {
      var data = {}; Object.keys(els).forEach(function (k) { data[k] = els[k].value.trim(); });
      post('legacy_save', { screen: screen, id: r ? r.id : 0, data: data }).then(function () { close(); toast('Сохранено'); done(); }).catch(fail); return false;
    } }]);
  }
  function delDlg(screen, r, done) {
    dialog('Удалить «' + (r.name || r.title || r.id) + '»?', h('p', { text: 'Если запись где-то используется, удалить не получится — сначала выключите её. Действие записывается в журнал.' }),
      [{ t: 'Отмена' }, { t: 'Удалить', bad: true, fn: function () { post('legacy_delete', { screen: screen, id: r.id }).then(function () { toast('Удалено'); done(); }).catch(fail); } }]);
  }

  /* 10.2 Экраны-формы живой админки: модерация, настройки, изображения, SMS */
  function formScreen(name, build) {
    return function (box) {
      var body = h('div'); box.appendChild(body); loading(body);
      get('legacy_form', { screen: name }).then(function (j) { clear(body); build(body, j.values || {}, j); }).catch(function (e) { errorBox(body, e); });
    };
  }
  function saveForm(name, vals, note) { return post('legacy_form_save', { screen: name, values: vals }).then(function (r) { toast(note || 'Настройки сохранены'); return r; }).catch(function (e) { if (e.code === 'USE_OLD') toast('Этот экран пока сохраняется в прежнем виде', 'Открыть', function () { switchView('old'); }); else fail(e); }); }
  function secretField(label, k, vals, help) {
    var inp = input('', { type: 'password', placeholder: 'Оставьте пустым для сохранения текущего', autocomplete: 'new-password', 'aria-label': label });
    inp.addEventListener('input', function () { vals[k] = inp.value; });
    return field(label, inp, help || ('Сейчас: ' + (vals[k + '_mask'] || 'не задан') + ' · хранится зашифрованным'), 'secret');
  }
  function numField(label, k, vals, help, min, max) { var i = input(vals[k], { type: 'number', inputmode: 'numeric', min: String(min), max: String(max), 'aria-label': label }); i.addEventListener('input', function () { vals[k] = i.value; }); return field(label, i, help); }
  function txtField(label, k, vals, help, attrs) { var i = input(vals[k], attrs || { 'aria-label': label }); i.addEventListener('input', function () { vals[k] = i.value; }); return field(label, i, help); }
  function selField(label, k, vals, opts, help) { var s = select(opts, vals[k], { 'aria-label': label }); s.addEventListener('change', function () { vals[k] = s.value; }); return field(label, s, help); }
  function boolRow(title, sub, k, vals) { return swRow(title, sub, !!vals[k], function (v) { vals[k] = v; }); }
  function saveBtn(name, vals, text) { return h('div.vd-row', { style: 'margin-top:14px' }, btn(text || 'Сохранить настройки', function () { saveForm(name, vals); }, '.vd-btn--main', 'check')); }

  SCREENS.mod_overview = formScreen('mod_overview', function (b, v) {
    var t = h('div.vd-tiles');
    [['В очереди', v.queue, 'wait'], ['Проверено сегодня', v.done_today, 'ok'], ['Не прошли сегодня', v.failed_today, 'bad'], ['Ошибки шагов', v.errors, v.errors ? 'bad' : 'ok']].forEach(function (x) { t.appendChild(tile(x[0], fmt(x[1]), '', { tone: x[2] })); });
    b.appendChild(t);
    b.appendChild(card('Шаги модерации', [h('ul.vd-list', null, (v.steps || []).map(function (s) {
      return h('li', null, [s.state === 'on' ? status('on', 'включён') : s.state === 'error' ? status('broken', 'ошибка') : status('off', 'выключен'), h('span.vd-sp', null, [h('span', { text: s.t }), h('small.vd-mute', { style: 'display:block', text: s.note })]), btn('Настроить', function () { go(s.s); }, '.vd-btn--sm')]);
    })), h('p.vd-help', { style: 'margin-top:8px', text: 'Главный рубильник всей ИИ-модерации — на экране «Запуск по расписанию».' })], { right: btn('Запуск по расписанию', function () { go('mod_cron'); }, '.vd-btn--sm') }));
  });
  SCREENS.mod_text = formScreen('mod_text', function (b, v) {
    b.appendChild(h('div.vd-note.vd-note--info', { text: 'Режим работы: ' + (v.mode_t || 'прямой запрос к нейросети по ключу') + ' · ключ: ' + (v.key_mask || 'не задан') }));
    b.appendChild(card('Включение шага', [boolRow('Шаг «Текстовая модерация» включён', 'При выключении шаг пропускается для всех объявлений (состояние «пропущен»). Главный рубильник — «Запуск по расписанию».', 'enabled', v)]));
    b.appendChild(card('Порог и ключ', [h('div.vd-form', null, [numField('Минимальный балл для автоматической публикации, %', 'min_score', v, 'Ниже порога — «Не пройдено», объявление ждёт модератора.', 0, 100),
      secretField('Ключ доступа DeepSeek', 'api_key', v, 'Если ключ задан — прямой запрос к нейросети; если пусто — общий пул сессий. Хранится зашифрованным.')])]));
    var model = select([['deepseek-chat', 'DeepSeek Chat (рекомендуется)'], ['deepseek-reasoner', 'DeepSeek Reasoner']], v.model, { 'aria-label': 'Выбор модели' }); model.addEventListener('change', function () { v.model = model.value; });
    b.appendChild(card('Модель ИИ', [h('div.vd-form', null, [field('Выбор модели', model), txtField('Своя модель (имеет приоритет)', 'model_custom', v, 'Если заполнено — используется вместо выбранной.', { placeholder: 'Например: deepseek-chat', 'aria-label': 'Своя модель' })]), h('p.vd-help', { style: 'margin-top:6px', text: 'Текущая активная модель: ' + (v.model_custom || v.model || '—') })]));
    var ta = h('textarea.vd-ta', { rows: '10', 'aria-label': 'Шаблон промта текстовой модерации' }); ta.value = v.prompt || ''; ta.addEventListener('input', function () { v.prompt = ta.value; });
    b.appendChild(card('Промт для ИИ', [ta, h('p.vd-help', { style: 'margin-top:6px', text: 'Подстановки: {{title}} — заголовок, {{description}} — описание, {{category_id}} — номер категории, {{price_note}} — примечание о цене, {{city_note}} — примечание о городе. Пустое поле — встроенный промт по умолчанию.' })]));
    b.appendChild(saveBtn('mod_text', v, 'Сохранить настройки шага'));
  });
  var AIM = [['porn', 'Порнография'], ['extremism', 'Экстремизм'], ['csam', 'Материалы с насилием над детьми (запрещено законом)'], ['weapons', 'Оружие'], ['gore', 'Насилие и кровь'], ['drugs', 'Наркотики'], ['gestures', 'Неприличные жесты'], ['underwear', 'Нижнее бельё / купальники'], ['alcohol', 'Алкоголь'],
    ['gambling', 'Азартные игры'], ['genai', 'Сгенерированные ИИ изображения'], ['id', 'Личные документы (паспорта, карты)'], ['documents', 'Документы и текст'], ['qrcodes', 'QR-коды и штрихкоды'], ['currency', 'Деньги'], ['face', 'Обнаружение лиц'],
    ['face-description', 'Описание лиц (платно: +$0.0015/изобр.)'], ['ocr', 'Распознавание текста на изображении'], ['foundelsewhere', 'Поиск дубликатов в сети (платно: +$0.06/изобр.)']];
  SCREENS.mod_img = formScreen('mod_img', function (b, v) {
    b.appendChild(card('Включение шага', [boolRow('Шаг «Модерация изображений» включён', 'При выключении шаг пропускается для всех объявлений. Главный рубильник — «Запуск по расписанию».', 'enabled', v)]));
    b.appendChild(card('Порог и ключ', [h('div.vd-form', null, [numField('Максимально допустимая вероятность нежелательного контента, %', 'max_prob', v, 'Если по любой выбранной категории вероятность ≥ порога — фото не проходит.', 0, 100), secretField('Ключ доступа WebPurify', 'api_key', v)])]));
    var cats = h('div.vd-checks'); v.cats = v.cats || [];
    AIM.forEach(function (c) { var ch = h('input', { type: 'checkbox', checked: v.cats.indexOf(c[0]) > -1 }); ch.addEventListener('change', function () { v.cats = v.cats.filter(function (x) { return x !== c[0]; }); if (ch.checked) v.cats.push(c[0]); }); cats.appendChild(h('label.vd-check', null, [ch, h('span', { text: c[1] })])); });
    b.appendChild(card('Категории проверки', [h('p.vd-help', { style: 'margin-bottom:8px', text: 'Выбранные категории передаются в запросе проверки. Лучшее качество — для изображений от 300×300 пикс. (минимум 50×50).' }), cats]));
    b.appendChild(saveBtn('mod_img', v, 'Сохранить настройки шага'));
  });
  SCREENS.mod_cron = formScreen('mod_cron', function (b, v) {
    b.appendChild(card('Главный выключатель', [boolRow('Включить ИИ-модерацию', 'При выключении запуск по расписанию не обрабатывает объявления. Это общий рубильник для всех шагов; отдельные шаги — на своих экранах.', 'enabled', v)]));
    b.appendChild(card('Ключ запуска по расписанию', [h('div.vd-row', null, [h('span.vd-mono', { text: v.token_mask || 'не задан' }), btn('Генерировать', function () {
      dialog('Новый ключ запуска по расписанию?', h('p', { text: 'Старый токен сразу перестанет работать — строку запуска в планировщике хостинга нужно будет обновить.' }), [{ t: 'Отмена' }, { t: 'Генерировать', main: true, fn: function () { post('legacy_form_action', { screen: 'mod_cron', act: 'token_new' }).then(function (r) { toast('Новый токен создан: ' + (r.token_mask || '')); go('mod_cron'); }).catch(fail); } }]);
    }, '.vd-btn--sm', 'refresh')]), h('p.vd-help', { style: 'margin-top:8px', text: 'Запуск по расписанию на сервере: команда php …/moderation/runner.php или адрес …/moderation/runner.php?token=ВАШ_КЛЮЧ (ключ показывается только при создании).' })]));
    b.appendChild(card('Лимиты запуска', [numField('Максимум объявлений за один запуск по расписанию', 'limit', v, 'Сколько объявлений обрабатывается за один прогон (от 1 до 50).', 1, 50)]));
    b.appendChild(saveBtn('mod_cron', v, 'Сохранить настройки запуска'));
  });
  SCREENS.mod_plate = formScreen('mod_plate', function (b, v) {
    var s = v.stats || {};
    b.appendChild(h('div.vd-note' + (v.keys_free ? '.vd-note--ok' : '.vd-note--bad'), { text: 'Состояние модуля: ' + (v.enabled ? 'шаг включён' : 'шаг выключен') + ', доступных ключей: ' + fmt(v.keys_free) + '.' }));
    var t = h('div.vd-tiles');
    [['В очереди', s.queue], ['Обрабатывается', s.work], ['Без номеров', s.none], ['Затёрто', s.done], ['Ошибки', s.errors, s.errors ? 'bad' : ''], ['Затёрто областей', s.areas], ['Всего ключей', s.keys], ['Доступно ключей', s.keys_free, 'ok'], ['Заблокировано', s.keys_blocked, s.keys_blocked ? 'bad' : ''], ['Всего запросов', s.requests]]
      .forEach(function (x) { t.appendChild(tile(x[0], fmt(x[1]), '', { tone: x[2] })); });
    b.appendChild(card('Статистика', [t], { q: 'plate' }));
    b.appendChild(card('Настройки шага модерации', [boolRow('Шаг «Затирка номеров автомобилей» включён', 'При выключении шаг пропускается (состояние «пропущен»).', 'enabled', v),
      h('div.vd-form', { style: 'margin-top:10px' }, [numField('Изображений за один запуск', 'per_run', v, 'От 1 до 50.', 1, 50), selField('Метод затирки', 'method', v, [['pixel', 'Пикселизация (рекомендуется)'], ['fill', 'Сплошная заливка']], 'Как закрывается найденный номер.'),
        numField('Размер пикселя (для пикселизации)', 'pixel', v, 'Чем больше, тем сильнее эффект (4–64).', 4, 64), txtField('Цвет заливки (код цвета, например #1B1C33)', 'color', v, 'Для метода «Сплошная заливка».', { type: 'color', 'aria-label': 'Цвет заливки', cls: 'vd-in', style: 'padding:4px;height:42px' }),
        numField('Максимум попыток до статуса «Ошибка»', 'tries', v, 'Сколько раз пробовать фото до пометки «не прошло» (1–10).', 1, 10)]),
      boolRow('Повторная проверка после затирки', 'Фото проверяется ещё раз, чтобы дотереть остатки номера (расходует дополнительный запрос из пула).', 'recheck', v), saveBtn('mod_plate', v, 'Сохранить настройки шага')]));
    var kn = input('', { 'aria-label': 'Название ключа', placeholder: 'Например: основной' }), kk = input('', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Ключ' }), kl = input('2450', { type: 'number', 'aria-label': 'Лимит запросов' });
    b.appendChild(card('Добавить ключ', [h('div.vd-form', null, [field('Название', kn), field('Ключ', kk, 'Сохраняется зашифрованным, потом показывается только маской.', 'secret'), field('Лимит запросов', kl)]),
      h('div.vd-row', { style: 'margin-top:10px' }, btn('Добавить ключ', function () { post('legacy_form_action', { screen: 'mod_plate', act: 'key_add', name: kn.value, key: kk.value, limit: +kl.value }).then(function () { toast('Ключ добавлен'); go('mod_plate'); }).catch(fail); }, '', 'plus'))]));
    b.appendChild(card('Пул ключей', [table([{ t: '№', k: 'id' }, { t: 'Название', k: 'name' }, { t: 'Ключ', f: function (r) { return h('span.vd-mono', { text: r.mask }); } },
      { t: 'Использовано / лимит', f: function (r) { return h('div', { style: 'min-width:140px' }, [h('div.vd-bar', null, h('i', { style: 'width:' + Math.min(100, Math.round(r.used / Math.max(1, r.limit) * 100)) + '%' })), h('small.vd-mute', { text: fmt(r.used) + ' / ' + fmt(r.limit) })]); } },
      { t: 'Разблокировка', f: function (r) { return r.unlock || '—'; } }, { t: 'Статус', f: function (r) { return r.state === 'on' ? status('on', 'работает') : r.state === 'blocked' ? status('bad', 'заблокирован') : status('off', 'выключен'); } }, { t: 'Последний запрос', k: 'last' },
      { t: 'Действия', cls: 'vd-acts', f: function (r) { return h('span.vd-row', { style: 'justify-content:flex-end;flex-wrap:nowrap' }, [
        sw(r.state === 'on', 'Ключ включён', function (on, done) { post('legacy_form_action', { screen: 'mod_plate', act: 'key_toggle', id: r.id, on: on }).then(function () { toast(on ? 'Ключ включён' : 'Ключ выключен'); }).catch(function (e) { fail(e); done(false); }); }),
        h('button.vd-btn.vd-btn--sm.vd-btn--ic', { type: 'button', 'aria-label': 'Изменить ключ', on: { click: function () { keyEdit(r); } } }, svg('pen')),
        h('button.vd-btn.vd-btn--sm.vd-btn--ic', { type: 'button', 'aria-label': 'Сбросить счётчик', on: { click: function () { post('legacy_form_action', { screen: 'mod_plate', act: 'key_reset', id: r.id }).then(function () { toast('Счётчик сброшен'); go('mod_plate'); }).catch(fail); } } }, svg('refresh')),
        h('button.vd-btn.vd-btn--sm.vd-btn--ic.vd-btn--bad', { type: 'button', 'aria-label': 'Удалить ключ', on: { click: function () { dialog('Удалить ключ «' + r.name + '»?', h('p', { text: 'Запросы перейдут на другие ключи пула.' }), [{ t: 'Отмена' }, { t: 'Удалить', bad: true, fn: function () { post('legacy_form_action', { screen: 'mod_plate', act: 'key_del', id: r.id }).then(function () { toast('Ключ удалён'); go('mod_plate'); }).catch(fail); } }]); } } }, svg('trash'))]); } }], v.keys || [], { min: 900 })]));
    function keyEdit(r) {
      var nn = input(r.name, { 'aria-label': 'Новое название' }), nk = input('', { type: 'password', autocomplete: 'new-password', placeholder: 'Оставьте пустым, чтобы не менять', 'aria-label': 'Новый ключ' });
      dialog('Изменить ключ', h('div.vd-stack', null, [field('Новое название', nn), field('Новый ключ', nk, 'Пусто — ключ не меняется.', 'secret')]), [{ t: 'Отмена' }, { t: 'Сохранить изменения', main: true, fn: function () { post('legacy_form_action', { screen: 'mod_plate', act: 'key_edit', id: r.id, name: nn.value, key: nk.value }).then(function () { toast('Ключ изменён'); go('mod_plate'); }).catch(fail); } }]);
    }
  });
  SCREENS.settings = formScreen('settings', function (b, v) {
    var holder = h('div');
    b.appendChild(tabs([['main', 'Параметры сайта'], ['sec', 'Безопасность и пароль']], 'main', function (k) { paint(k); }, 'Настройки'));
    b.appendChild(holder);
    function paint(k) {
      clear(holder);
      if (k === 'main') holder.appendChild(card('Параметры сайта', [h('div.vd-form', null, [txtField('Название сайта', 'site_name', v), txtField('Контактная почта', 'email', v, '', { type: 'email', 'aria-label': 'Контактная почта' }),
        h('label.vd-field.vd-wide', null, [h('span', { text: 'Описание сайта для поисковиков' }), (function () { var t = h('textarea.vd-ta', { rows: '3', style: 'min-height:84px;font-family:inherit', 'aria-label': 'Описание сайта' }); t.value = v.descr || ''; t.addEventListener('input', function () { v.descr = t.value; }); return t; })(), h('small.vd-help', { text: '120–160 знаков, без переспама.' })]),
        txtField('Контактный телефон', 'phone', v, '', { type: 'tel', 'aria-label': 'Контактный телефон' })]), saveBtn('settings', v)]));
      if (k === 'main') { if (v.bg_pattern == null) v.bg_pattern = true; holder.appendChild(card('Оформление сайта', [boolRow('Узор на фоне (светлая тема)', 'Включён — на главной, во входе, «Помощи», витринах и пустых состояниях виден лёгкий узор. Выключен — везде чистый белый фон.', 'bg_pattern', v), saveBtn('settings', v, 'Сохранить оформление')], { q: 'bgpat' })); }
      else {
        var p1 = input('', { type: 'password', autocomplete: 'current-password', 'aria-label': 'Текущий пароль' }), p2 = input('', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Новый пароль' }), p3 = input('', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Повтор нового пароля' });
        holder.appendChild(card('Пароль администратора', [h('div.vd-form', null, [field('Текущий пароль', p1), field('Новый пароль', p2, 'Не короче 12 знаков.'), field('Повтор нового пароля', p3)]),
          h('div.vd-row', { style: 'margin-top:12px' }, btn('Сменить пароль', function () { if (p2.value.length < 12) { toast('Новый пароль — не короче 12 знаков'); return; } if (p2.value !== p3.value) { toast('Пароли не совпадают'); return; } post('legacy_form_action', { screen: 'settings', act: 'password', old: p1.value, pass: p2.value }).then(function () { p1.value = p2.value = p3.value = ''; toast('Пароль изменён. Другие устройства вышли из админки.'); }).catch(fail); }, '.vd-btn--main', 'key'))]));
        holder.appendChild(card('Вход и устройства', [h('dl.vd-kv', null, [h('dt', { text: 'Второй шаг входа (код из приложения)' }), h('dd', null, v.twofa ? status('on', 'включён') : status('wait', 'не включён')), h('dt', { text: 'Последний вход' }), h('dd', { text: v.last_login || '—' })]),
          h('div.vd-row', { style: 'margin-top:12px' }, btn('Выйти со всех устройств', function () { post('legacy_form_action', { screen: 'settings', act: 'logout_all' }).then(function () { toast('Готово: все другие сеансы закрыты'); }).catch(fail); }, '.vd-btn--ghost', 'exit'))]));
      }
    }
    paint('main');
  });
  SCREENS.images = formScreen('images', function (b, v) {
    var holder = h('div');
    b.appendChild(tabs([['size', 'Размеры и качество'], ['wm', 'Водяной знак']], 'size', function (k) { paint(k); }, 'Изображения'));
    b.appendChild(holder);
    function paint(k) {
      clear(holder);
      if (k === 'size') {
        holder.appendChild(card('Размеры генерируемых изображений', [h('p.vd-help', { style: 'margin-bottom:8px', text: 'Миниатюра — обрезка по центру. Средний и крупный размер — вписывание без обрезки.' }),
          h('div.vd-form', null, [numField('Миниатюра — ширина, пикс.', 'thumb_w', v, '', 50, 2000), numField('Миниатюра — высота, пикс.', 'thumb_h', v, '', 50, 2000), numField('Средний размер — ширина, пикс.', 'med_w', v, '', 100, 4000), numField('Средний размер — высота, пикс.', 'med_h', v, '', 100, 4000), numField('Крупный размер — ширина, пикс.', 'large_w', v, '', 200, 6000), numField('Крупный размер — высота, пикс.', 'large_h', v, '', 200, 6000)])]));
        holder.appendChild(card('Качество и лимиты', [h('div.vd-form', null, [numField('Качество сжатия изображений, %', 'webp_q', v, 'Рекомендуется 75–85 %.', 40, 100), numField('Макс. размер оригинала, пикс.', 'max_side', v, 'Изображения больше будут уменьшены.', 1000, 8000)]), saveBtn('images', v)]));
      } else {
        holder.appendChild(card('Водяной знак', [boolRow('Ставить водяной знак на фото объявлений', 'Логотип ВикСейл в углу фото — защищает от копирования.', 'wm_on', v),
          h('div.vd-form', { style: 'margin-top:10px' }, [selField('Положение', 'wm_pos', v, [['br', 'Справа внизу'], ['bl', 'Слева внизу'], ['c', 'По центру']]), numField('Прозрачность (%)', 'wm_opacity', v, '', 5, 100), numField('Размер (% ширины фото)', 'wm_size', v, '', 5, 40)]), saveBtn('images', v)]));
      }
    }
    paint('size');
  });
  SCREENS.sms = formScreen('sms', function (b, v) {                                   // сверка 17.10: SMS-центр не используется с 12.10
b.appendChild(card('Подтверждение телефона', [h('p.vd-tx2', { text: 'С 12.10 номер подтверждается звонком через Манго (входящий звонок или звонок-код). SMS — только последний запасной способ Манго (пакет 58), по умолчанию выключен. Прежний SMS-центр для кодов входа не используется — его ключи здесь не вводятся.' }),
  h('div.vd-row', { style: 'margin-top:14px' }, [btn('Связь и номер', function () { go('contact'); }, '.vd-btn--main', 'phone'), btn('Расходы на связь (Финансы)', function () { go('fin_phone'); }, '', 'ruble')])]));
});

  /* ---------- 10.3 Вход по коду из письма + «Журнал действий Владельца» (подготовлено, по умолчанию: наладка ВКЛ, журнал ВЫКЛ) ---------- */
  var SCOPE = {};                                                                     // заполняется ниже: все пункты группы «Финансы» → finance
  MENU.groups.forEach(function (g) { if (g.scope === 'finance') (g.items || []).forEach(function (it) { SCOPE[it.key] = 'finance'; }); });
  SCOPE.owner_audit = SCOPE.owner_audit || 'journal'; SCOPE.owner_archive = 'journal';
  var SCOPE_ROLES = { admin: ['owner'], journal: ['owner'], finance: ['owner', 'accountant'], login: ['all'], confirm: ['all'] };
  var SCOPE_T = { admin: 'вход в админку', journal: 'журнал действий', finance: 'категория «Финансы»', confirm: 'подтверждение важного действия', login: 'вход в админку' };
  function codeBox(scope, done) {
    var box = h('div.vd-stack'), msg = h('p.vd-tx2', { text: scope === 'confirm' ? 'Важное действие подтверждается кодом: нажмите «Отправить код» — 6 цифр придут на почту Владельца (или Бухгалтера, если действие делает Бухгалтер). Код действует 10 минут и только для этого действия.' : 'Для раздела «' + SCOPE_T[scope] + '» нужен код из письма. Нажмите «Отправить код» — придёт 6 цифр, они действуют 10 минут.' });
    var inp = input('', { inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '6', pattern: '[0-9]*', placeholder: '••••••', 'aria-label': 'Код из письма, 6 цифр', style: 'font-size:22px;letter-spacing:.4em;text-align:center' });
    var err = h('p.vd-help', { role: 'alert' });
    var send = btn('Отправить код', function () {
      send.disabled = true;
      post('code_send', { scope: scope }).then(function (r) { msg.textContent = 'Код отправлен на ' + r.sent_to + '. Проверьте почту (и папку «Спам»).' + (r.demo_code ? ' Демо: код ' + r.demo_code : ''); inp.focus(); setTimeout(function () { send.disabled = false; send.lastChild.textContent = 'Отправить ещё раз'; }, 30000); })
        .catch(function (e) { send.disabled = false; err.textContent = e.message; });
    }, '', 'mail');
    var ok = btn('Войти', function () {
      if (!/^\d{6}$/.test(inp.value)) { err.textContent = 'Введите 6 цифр из письма'; inp.focus(); return; }
      post('code_check', { scope: scope, code: inp.value }).then(function () {
        var g = state.badges.gate; if (g) { g.ok = g.ok || {}; g.ok[scope] = true; if (scope === 'admin' || (scope === 'login' && ROLE === 'owner')) { g.ok.login = g.ok.admin = g.ok.journal = true; } }
        toast('Код принят'); done();
      }).catch(function (e) { err.textContent = e.message; inp.value = ''; inp.focus(); });
    }, '.vd-btn--main', 'check');
    inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') ok.click(); });
    add(box, [msg, inp, err, h('div.vd-row', null, [send, ok]), h('p.vd-help', { text: '5 неверных кодов подряд — вход по коду закрывается на 15 минут. Сотрудники ВикСейл никогда не спрашивают этот код.' })]);
    return box;
  }
  function codeDialog(scope, done) { var close = dialog('Код из письма', codeBox(scope, function () { close(); done(); }), [{ t: 'Отмена' }]); }
  SCREENS.access = function (box) {
    var body = h('div'); box.appendChild(body); loading(body);
    get('access').then(function (v) {
      clear(body);
      body.appendChild(h('div.vd-note' + (v.setup ? '.vd-note--info' : '.vd-note--ok'), { text: v.setup ? 'Сейчас идёт наладка: все сотрудники входят без кода. Когда скажете — выключите режим наладки одной кнопкой ниже.' : 'Вход по коду включён: Владелец и Бухгалтерия входят с кодом из письма.' }));
      body.appendChild(card('Режим наладки', [swRow('Режим наладки: вход без кода', 'Включён — коды не спрашиваются. Выключить может только Владелец, с паролем.', v.setup, function (on, done) {
        if (on) { post('access_save', { setup_mode: true }).then(function () { toast('Режим наладки включён — коды не спрашиваются'); loadBadges().then(function () { go('access'); }); }).catch(function (e) { fail(e); done(false); }); return; }
        var pw = input('', { type: 'password', autocomplete: 'current-password', 'aria-label': 'Ваш пароль' });
        dialog('Выключить режим наладки?', h('div.vd-stack', null, [h('p', { text: 'После выключения: Владелец входит в админку и в журнал только с кодом на ' + v.email_owner + '; категория «Финансы» — с кодом (Владелец — на свою почту, Бухгалтер — на ' + v.email_accountant + ').' }),
          h('p.vd-tx2', { text: 'Проверьте, что почта открывается на вашем телефоне — иначе не получится войти. Вернуть наладку можно здесь же.' }), field('Ваш пароль (подтверждение)', pw)]),
          [{ t: 'Оставить наладку', fn: function () { done(false); } }, { t: 'Выключить наладку', bad: true, fn: function (close) { post('access_save', { setup_mode: false, password: pw.value }).then(function () { close(); toast('Вход по коду включён'); loadBadges().then(function () { go('access'); }); }).catch(fail); return false; } }]);
      }, { disabled: ROLE !== 'owner' })], { q: 'setup_mode' }));   // 17.10: только Владелец (сервер: vsdSetSave + раздел access — owner_only)
      if (ROLE === 'owner' && !VIEWAS) body.appendChild(viewAsCard());
      var eo = input(v.email_owner, { type: 'email', 'aria-label': 'Почта Владельца для кодов' }), ea = input(v.email_accountant, { type: 'email', 'aria-label': 'Почта Бухгалтера для кодов' }), pw2 = input('', { type: 'password', autocomplete: 'current-password', 'aria-label': 'Ваш пароль' });
      if (v.anchored) { eo.disabled = true; ea.disabled = true; }
      body.appendChild(card('Куда приходят коды', [v.anchored ? h('div.vd-note.vd-note--info', { text: 'Почты Владельца и Бухгалтера заданы в защищённом файле на хостинге (тот же файл, что у «Платёжных систем») — из админки не меняются. Сменить может Игорь в панели хостинга.' }) : null, h('div.vd-form', null, [field('Владелец (вход в админку, журнал, «Финансы»)', eo), field('Бухгалтер («Финансы»)', ea), field('Ваш пароль (нужен для смены адреса Владельца)', pw2)]),
        h('p.vd-help', { style: 'margin-top:8px', text: 'Адреса меняет только Владелец. Письма уходят через почтовый модуль рассылок (служебные письма, без отписки); бот «Коды входа» следит за доставкой.' }),
        h('div.vd-row', { style: 'margin-top:12px' }, btn('Сохранить адреса', function () { post('access_save', { email_owner: eo.value.trim(), email_accountant: ea.value.trim(), password: pw2.value }).then(function () { pw2.value = ''; toast('Адреса сохранены'); }).catch(fail); }, '', 'mail'))]));
      body.appendChild(card('Где спрашивается код', [table([{ t: 'Что', k: 0 }, { t: 'Кто', k: 1 }, { t: 'Куда код', k: 2 }, { t: 'Сейчас', f: function () { return v.setup ? status('off', 'наладка — без кода') : status('on', 'с кодом'); } }],
        [['Вход в админку целиком', 'Владелец', v.email_owner], ['Журнал действий Владельца', 'Владелец', v.email_owner], ['Категория «Финансы» целиком (один код, 30 минут без действий — снова код)', 'Владелец и Бухгалтер', 'Владелец — адрес Владельца из конфига, Бухгалтер — адрес Бухгалтера из конфига']], { min: 620 }),
        h('p.vd-help', { style: 'margin-top:8px', text: 'Код: 6 цифр, действует 10 минут; 5 неверных — пауза 15 минут; отправить можно не чаще 3 раз за 15 минут. После входа код не спрашивается 12 часов в этом браузере.' }),
        h('div.vd-row', { style: 'margin-top:10px' }, btn('Посмотреть, как выглядит вход по коду', function () { codeDialog('finance', function () { toast('Так выглядит вход по коду'); }); }, '.vd-btn--ghost', 'key'))]));
      var days = select([['90', '90 дней'], ['180', '180 дней'], ['365', '1 год'], ['1095', '3 года']], String(v.oa_days || 365), { 'aria-label': 'Срок хранения журнала' });
      days.addEventListener('change', function () { post('access_save', { oa_days: +days.value }).then(function () { toast('Срок хранения сохранён'); }).catch(fail); });
      body.appendChild(card('Журнал действий Владельца', [swRow('Вести журнал действий сотрудников', 'Входы и выходы, открытые разделы, изменения (было → стало), выгрузки, показ ключей. Только работа в админке. Записи нельзя изменить.', v.oa_on, function (on, done) {
        if (!on) {
          var pw3 = input('', { type: 'password', autocomplete: 'current-password', 'aria-label': 'Ваш пароль' });
          dialog('Выключить журнал?', h('div.vd-stack', null, [h('p', { text: 'Новые действия перестанут записываться. Уже записанное останется до конца срока хранения.' }), field('Ваш пароль', pw3)]),
            [{ t: 'Оставить', fn: function () { done(false); } }, { t: 'Выключить', bad: true, fn: function (close) { post('access_save', { oa_on: false, password: pw3.value }).then(function () { close(); toast('Журнал выключен'); go('access'); }).catch(fail); return false; } }]);
          return;
        }
        dialog('Включить журнал действий?', h('div.vd-stack', null, [h('p', { text: 'Перед включением сотрудники должны быть уведомлены (152-ФЗ, Трудовой кодекс): в памятке «Администрация» появится строка о журнале, текст регламента — в протоколе пакета 59 (раздел «Регламент для сотрудников»). Ознакомьте сотрудников под подпись.' }),
          h('p.vd-tx2', { text: 'Пишутся только действия в админке: сетевой адрес — маской, устройство — «браузер, система». Никакой слежки вне админки.' })]),
          [{ t: 'Отмена', fn: function () { done(false); } }, { t: 'Сотрудники уведомлены — включить', main: true, fn: function () { post('access_save', { oa_on: true }).then(function () { toast('Журнал включён'); go('access'); }).catch(function (e) { fail(e); done(false); }); } }]);
      }, { disabled: !can(['owner']) }), h('div.vd-filters', { style: 'margin-top:10px' }, [field('Срок хранения', days), btn('Открыть журнал', function () { go('owner_audit'); }, '', 'shield')])]));
    }).catch(function (e) { errorBox(body, e); });
  };
  var OA_ACT = { login: 'вход', logout: 'выход', view: 'просмотр', change: 'изменение', 'export': 'выгрузка', reveal: 'показ ключа/контактов', code_sent: 'код отправлен', code_ok: 'вход по коду', code_fail: 'неверный код', login_fail: 'неверный пароль', denied: 'чужая попытка входа', fin_in: 'вход в «Финансы»', fin_out: 'выход из «Финансов»', error: 'ошибка', danger: 'опасная кнопка' };
  var OA_F = { price: 'цена, ₽', route: 'маршрут', on: 'включено', enabled: 'включено', active: 'включено', key: 'ключ', value: 'значение', days: 'дней', hours: 'часов', limit: 'лимит', status: 'состояние', role: 'роль', email: 'почта', name: 'название', amount: 'сумма', percent: 'процент', provider: 'провайдер', mode: 'режим', coins: 'ВикКойны' };
  function oaVal(o) { if (o == null) return '—'; if (typeof o !== 'object') return String(o); var r = Object.keys(o).map(function (k) { var v = o[k]; v = v === true ? 'да' : v === false ? 'нет' : (v && typeof v === 'object') ? oaVal(v) : String(v); return (OA_F[k] || k) + ': ' + v; }).join(', '); return r || '—'; }
  function oaTable(items) {
    return table([{ t: 'Когда', k: 'at' }, { t: 'Кто', f: function (r) { return h('span', null, [r.who, h('small.vd-mute', { style: 'display:block', text: roleName(r.role) })]); } },
      { t: 'Откуда', f: function (r) { return h('span', null, [h('span.vd-mono', { text: r.ip }), h('small.vd-mute', { style: 'display:block', text: r.device })]); } },
      { t: 'Раздел', f: function (r) { return (BYKEY[r.section] || {}).t || ({ admin: 'Вход в админку', finance: 'Финансы (код)', journal: 'Журнал (код)', confirm: 'Подтверждение кодом' })[r.section] || r.section; } },
      { t: 'Действие', f: function (r) { var a = OA_ACT[r.action] || r.action; return (r.action === 'code_fail' || r.action === 'denied') ? status('bad', a) : (r.action === 'change' || r.action === 'export' || r.action === 'reveal') ? status('wait', a) : status('off', a); } },
      { t: 'Что', k: 'target' },
      { t: 'Было → стало', f: function (r) { return r.before || r.after ? h('span', { text: oaVal(r.before) + ' → ' + oaVal(r.after) }) : '—'; } }], items, { empty: 'Записей нет.', min: 1100 });
  }
  SCREENS.owner_audit = function (box) {
    var body = h('div'); box.appendChild(body); loading(body);
    get('owner_audit', { page: 1 }).then(function (j) {
      clear(body);
      if (j.off) { body.appendChild(h('div.vd-note.vd-note--info', null, [h('span', { style: 'flex:1;min-width:200px', text: 'Журнал подготовлен, но выключен. Включает Владелец в «Вход по коду и журнал» — после уведомления сотрудников.' }), btn('Открыть настройки', function () { go('access'); }, '.vd-btn--sm', 'key')])); return; }
      body.appendChild(h('p.vd-tx2', { style: 'margin-bottom:12px', text: 'Раздел видите только вы. Записи только дописываются (цепочка хэшей) — изменить или удалить задним числом нельзя.' }));
      body.appendChild(card('Последние действия', [oaTable((j.items || []).slice(0, 30))], { right: h('a.vd-btn.vd-btn--main.vd-btn--sm', { href: DEMO ? location.pathname + location.search + '#owner_archive' : '/admin2/owner-audit.php', target: '_blank', rel: 'noopener noreferrer' }, [svg('archive'), 'Показать архив']) }));
    }).catch(function (e) { errorBox(body, e); });
  };
  SCREENS.fin_summary = function (box) {
    var body = h('div'); box.appendChild(body); loading(body);
    get('fin_summary').then(function (s) {
      clear(body);
      body.appendChild(h('p.vd-tx2', { style: 'margin-bottom:12px', text: 'Все деньги — только здесь. В общих местах админки (Сегодня, счётчики, колокольчик, отчёты разделов) сумм нет.' }));
      var t = h('div.vd-tiles');
      t.appendChild(tile('Выручка за день', rub(s.today_kop), 'вчера к этому часу: ' + rub(s.yesterday_kop), { ic: 'ruble', tone: 'ok', go: function () { go('acc'); } }));
      t.appendChild(tile('Оплаченных заказов', fmt(s.orders), 'средний чек ' + rub(s.avg_kop), { ic: 'box', go: function () { go('acc'); } }));
      t.appendChild(tile('Возвраты', rub(s.refunds_kop), 'за сегодня', { ic: 'refresh', tone: s.refunds_kop ? 'wait' : '', go: function () { go('cassa'); } }));
      t.appendChild(tile('Комиссии банка', rub(s.fees_kop), 'оценка', { ic: 'card', go: function () { go('paysys'); } }));
      t.appendChild(tile('Доходы рекламы', rub(s.ads_kop), 'за сегодня', { ic: 'megaphone', go: function () { go('adrevenue'); } }));
      t.appendChild(tile('Выплаты продавцам', rub(s.payouts_kop), 'проведено сегодня', { ic: 'store', go: function () { go('paysys'); } }));
      t.appendChild(tile('ВикКойнов потрачено', fmt(s.coins_spent), 'учёт ТЗ v7', { ic: 'coin', go: function () { go('coins'); } }));
      body.appendChild(t);
      body.appendChild(card('Куда дальше', [h('div.vd-row', null, [btn('Платёжные системы', function () { go('paysys'); }, '', 'shield'), btn('Бухгалтерия', function () { go('acc'); }, '', 'ruble'), btn('Касса и чеки', function () { go('cassa'); }, '', 'card'), btn('Журнал финансовых действий', function () { go('fin_log'); }, '', 'journal')])]));
    }).catch(function (e) { errorBox(body, e); });
  };
  SCREENS.fin_who = function (box) {
    var f = { admin: '', section: '', from: '', to: '' }, body = h('div');
    var sAd = select([['', 'Все сотрудники'], ['2', 'Васильков В. В. (Администратор)'], ['3', 'Дружинина О. Н. (Бухгалтер)'], ['1', 'Заревнюк И. В. (Владелец)']], '', { 'aria-label': 'Сотрудник' });
    var fkeys = []; MENU.groups.forEach(function (g) { if (g.scope === 'finance') g.items.forEach(function (i) { fkeys.push([i.key, i.t]); }); });
    var sSec = select([['', 'Все подпункты']].concat(fkeys), '', { 'aria-label': 'Подпункт' });
    var dF = input('', { type: 'date', 'aria-label': 'С даты' }), dT = input('', { type: 'date', 'aria-label': 'По дату' });
    box.appendChild(h('p.vd-tx2', { style: 'margin-bottom:12px', text: 'Только для Владельца: каждое действие Администратора и Бухгалтера в «Финансах» — вход и выход, что открыл, что смотрел, что изменил (было → стало), выгрузки, опасные кнопки, ошибки. Журнал нельзя выключить, изменить или удалить; хранится не меньше года.' }));
    box.appendChild(h('div.vd-filters', null, [field('Сотрудник', sAd), field('Подпункт', sSec), field('С', dF), field('По', dT), btn('Показать', function () { f = { admin: sAd.value, section: sSec.value, from: dF.value, to: dT.value }; load(); }, '.vd-btn--main', 'search')]));
    box.appendChild(body);
    function more(r) {
      var kv = h('dl.vd-kv', null, [h('dt', { text: 'Когда' }), h('dd', { text: r.at }), h('dt', { text: 'Кто' }), h('dd', { text: r.who + ' · ' + roleName(r.role) }), h('dt', { text: 'Откуда' }), h('dd', { text: r.ip + ' · ' + r.device }),
        h('dt', { text: 'Подпункт' }), h('dd', { text: (BYKEY[r.section] || {}).t || r.section }), h('dt', { text: 'Действие' }), h('dd', { text: OA_ACT[r.action] || r.action }), h('dt', { text: 'Что' }), h('dd', { text: r.target }),
        h('dt', { text: 'Было' }), h('dd', { text: r.before ? oaVal(r.before) : '—' }), h('dt', { text: 'Стало' }), h('dd', { text: r.after ? oaVal(r.after) : '—' }),
        h('dt', { text: 'Отпечаток записи' }), h('dd.vd-mono', { text: (r.hash || '—') + '… (цепочка хэшей)' })]);
      dialog('Подробнее', kv, [{ t: 'Закрыть' }]);
    }
    function load() {
      loading(body);
      get('fin_who', f).then(function (j) {
        clear(body);
        var adminGrant = (j.grants || []).filter(function (g) { return g.admin_id === 2; })[0];
        body.appendChild(card('Доступ Администратора в «Финансы»', [h('p.vd-tx2', { text: j.setup ? 'Сейчас идёт наладка — Администратор входит в «Финансы», все его действия записываются. После наладки — только по пропуску: «Мой кабинет» → «Пропуска», раздел «Финансы» (выдают Владелец или Бухгалтер, письмо обоим при выдаче и при каждом входе).' : 'Наладка выключена: Администратор входит в «Финансы» только по пропуску с отмеченными пунктами «Финансов» — «Мой кабинет» → «Пропуска». Письмо обоим при выдаче и при каждом его входе; отозвать — в любой момент.' })]));   /* sec1710: допуск — пропуском из «Мой кабинет» */
        body.appendChild(card('Кто что делал — ' + fmt((j.items || []).length), [table([{ t: 'Когда', k: 'at' }, { t: 'Кто', f: function (r) { return h('span', null, [r.who, h('small.vd-mute', { style: 'display:block', text: roleName(r.role) })]); } },
          { t: 'Подпункт', f: function (r) { return (BYKEY[r.section] || {}).t || ({ finance: 'Финансы', confirm: 'Подтверждение кодом' })[r.section] || r.section; } },
          { t: 'Действие', f: function (r) { var a = OA_ACT[r.action] || r.action; return (r.action === 'denied' || r.action === 'code_fail') ? status('bad', a) : r.action === 'change' || r.action === 'export' ? status('wait', a) : status('off', a); } },
          { t: 'Что', k: 'target' }, { t: '', cls: 'vd-acts', f: function (r) { return btn('Подробнее', function () { more(r); }, '.vd-btn--sm'); } }], j.items || [], { min: 820, empty: 'За выбранное время действий нет.' })]));
      }).catch(function (e) { errorBox(body, e, load); });
    }
    load();
  };
  SCREENS.fin_log = function (box) {
    var body = h('div'); box.appendChild(body); loading(body);
    get('fin_log').then(function (j) {
      clear(body);
      body.appendChild(h('p.vd-tx2', { style: 'margin-bottom:12px', text: 'Все открытия и изменения в «Финансах»: кто, когда, откуда, что было и что стало. Пишется всегда (даже если общий журнал выключен), изменить нельзя. Бухгалтер видит свои действия, Владелец — все. Чужие попытки входа — красным, Владельцу уходит письмо.' }));
      body.appendChild(card('Журнал финансовых действий', [oaTable(j.items || [])], { right: ROLE === 'owner' ? btn('Весь журнал Владельца', function () { go('owner_audit'); }, '.vd-btn--sm', 'shield') : null }));
    }).catch(function (e) { errorBox(body, e); });
  };
  SCREENS.owner_archive = function (box) {
    var f = { admin: '', section: '', act: '', from: '', to: '', page: 1 }, body = h('div'), chain = h('span');
    var sAd = select([['', 'Все сотрудники'], ['1', 'Заревнюк И. В.'], ['2', 'Васильков В. В.'], ['3', 'Дружинина О. Н.'], ['5', 'Петров П. П. (2-й администратор, тест)']], '', { 'aria-label': 'Сотрудник' });
    var sSec = select([['', 'Все разделы']].concat(ITEMS.filter(function (i) { return !i.nomenu; }).map(function (i) { return [i.key, i.t]; })), '', { 'aria-label': 'Раздел' });
    var sAct = select([['', 'Все действия']].concat(Object.keys(OA_ACT).map(function (k) { return [k, OA_ACT[k]]; })), '', { 'aria-label': 'Действие' });
    var dF = input('', { type: 'date', 'aria-label': 'С даты' }), dT = input('', { type: 'date', 'aria-label': 'По дату' });
    box.appendChild(h('div.vd-filters', null, [field('Сотрудник', sAd), field('Раздел', sSec), field('Действие', sAct), field('С', dF), field('По', dT),
      btn('Показать', function () { f = { admin: sAd.value, section: sSec.value, act: sAct.value, from: dF.value, to: dT.value, page: 1 }; load(); }, '.vd-btn--main', 'search'),
      btn('CSV', function () { if (DEMO) { toast('В демо файл не скачивается — на сайте придёт таблица для Excel'); return; } location.href = API + '?action=owner_csv&' + qs(f); }, '', 'upload'),
      btn('PDF (печать)', function () { window.print(); }, '', 'doc')]));
    box.appendChild(h('div.vd-row', { style: 'margin-bottom:10px' }, [chain]));
    box.appendChild(body);
    get('owner_verify').then(function (v) { add(chain, v.off ? status('off', 'журнал выключен') : v.ok ? status('on', 'цепочка записей цела · проверено ' + fmt(v.checked)) : status('broken', 'нарушена цепочка: ' + v.bad)); }).catch(function () {});
    function load() {
      loading(body);
      get('owner_audit', f).then(function (j) { clear(body); if (j.off) { body.appendChild(h('div.vd-note.vd-note--info', { text: 'Журнал выключен.' })); return; } body.appendChild(card('Архив — ' + fmt(j.total), [oaTable(j.items || []), pager(f.page, j.pages || 1, function (p) { f.page = p; load(); })])); })
        .catch(function (e) { errorBox(body, e, load); });
    }
    load();
  };

  /* ---------- 10.4 Окно ВХОДА: логин + пароль (учётки и пароли прежней админки), затем код из письма (если наладка выключена) ---------- */
  var LOGIN_API = root.getAttribute('data-login-api') || '/api/v7/admin/login';
  function loginScreen() {
    D.body.classList.toggle('light-theme', isLight());
    var back = DEMO ? (root.getAttribute('data-login-back') || '') : (safePath(root.getAttribute('data-login-back')) || '/admin2/');
    var wrap = h('div.vd-login'), box = h('div.vd-login__box', { role: 'main' });
    var logo = h('div.vd-brand', null, [h('img.vs-logo.vs-logo--dark', { src: root.getAttribute('data-logo') || '/admin2/assets/viksale-logo-text-293x88.png', width: '133', height: '40', alt: 'ВикСейл' }),
      h('img.vs-logo.vs-logo--light', { src: root.getAttribute('data-logo-light') || '/admin2/assets/viksale-logo-text-293x88-light.png', width: '133', height: '40', alt: 'ВикСейл' })]);
    var body = h('div');
    add(box, [logo, h('h1', { text: 'Вход в админку' }), h('p.vd-login__cap', { text: CAP }), body]);
    wrap.appendChild(box); clear(root).appendChild(wrap); root.appendChild(toasts);
    function lreq(action, data) { return req(LOGIN_API + '?action=' + action, { method: 'POST', body: data }); }
    function stepPass() {
      clear(body);
      var lg = input('', { autocomplete: 'username', 'aria-label': 'Логин или почта', placeholder: 'Логин или почта' });
      var pw = input('', { type: 'password', autocomplete: 'current-password', 'aria-label': 'Пароль', placeholder: 'Пароль' });
      var err = h('p.vd-help', { role: 'alert' });
      var go_ = btn('Войти', function () {
        if (!lg.value.trim() || !pw.value) { err.textContent = 'Введите логин и пароль'; return; }
        go_.disabled = true;
        lreq('password', { login: lg.value.trim(), password: pw.value }).then(function (r) { if (r.need_code) stepCode(r); else location.href = DEMO ? back : (safePath(r.back) || back); })
          .catch(function (e) { go_.disabled = false; err.textContent = e.message; pw.value = ''; pw.focus(); });
      }, '.vd-btn--main', 'key');
      go_.style.width = '100%';
      [lg, pw].forEach(function (x) { x.addEventListener('keydown', function (e) { if (e.key === 'Enter') go_.click(); }); });
      add(body, [h('div.vd-stack', null, [field('Логин', lg, null, 'login'), field('Пароль', pw), err, go_,
        h('p.vd-help', { text: '5 неверных попыток — вход закрыт на 15 минут.' }),
        h('button.vd-btn.vd-btn--ghost.vd-btn--sm', { type: 'button', text: 'Забыли пароль?', on: { click: stepReset } })])]);
      lg.focus();
    }
    function stepReset() {                                                              // восстановление — ТОЛЬКО пароль Владельца, код на его почту; остальным — через Владельца/Бухгалтера
      clear(body);
      var lg = input('', { autocomplete: 'username', 'aria-label': 'Логин или почта' }), err = h('p.vd-help', { role: 'alert' });
      add(body, [h('div.vd-stack', null, [h('p.vd-tx2', { text: 'Пароль Администратора и Бухгалтера выдают только Владелец или Бухгалтер — напишите им. Владелец восстанавливает свой пароль кодом на свою почту.' }),
        field('Логин или почта', lg), err, btn('Отправить код Владельцу', function () {
          lreq('reset_send', { login: lg.value.trim() }).then(function (x) {
            clear(body); var c = input('', { inputmode: 'numeric', maxlength: '6', autocomplete: 'one-time-code', 'aria-label': 'Код из письма' }), p1 = input('', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Новый пароль' }), e2 = h('p.vd-help', { role: 'alert' });
            add(body, [h('div.vd-stack', null, [h('p.vd-tx2', { text: x.msg + (x.demo_code ? ' Демо: код ' + x.demo_code : '') }), field('Код из письма', c), field('Новый пароль (от 12 знаков)', p1), e2,
              btn('Сохранить пароль', function () { lreq('reset_set', { code: c.value, password: p1.value }).then(function () { toast('Пароль Владельца изменён — войдите с новым'); stepPass(); }).catch(function (e) { e2.textContent = e.message; }); }, '.vd-btn--main', 'check'),
              btn('Назад', stepPass, '.vd-btn--ghost.vd-btn--sm')])]);
          }).catch(function (e) { err.textContent = e.message; });
        }, '.vd-btn--main', 'mail'), btn('Назад', stepPass, '.vd-btn--ghost.vd-btn--sm')])]);
    }
    function stepCode(r) {
      clear(body);
      var msg = h('p.vd-tx2', { text: 'Пароль верный. Код из 6 цифр отправлен на ' + r.sent_to + ' — он действует 10 минут.' + (r.demo_code ? ' Демо: код ' + r.demo_code : '') });
      var inp = input('', { inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '6', 'aria-label': 'Код из письма, 6 цифр', placeholder: '••••••', style: 'font-size:22px;letter-spacing:.4em;text-align:center' });
      var err = h('p.vd-help', { role: 'alert' });
      var ok = btn('Войти', function () {
        if (!/^\d{6}$/.test(inp.value)) { err.textContent = 'Введите 6 цифр из письма'; return; }
        lreq('code', { code: inp.value }).then(function (x) { location.href = DEMO ? back : (safePath(x.back) || back); }).catch(function (e) { err.textContent = e.message; inp.value = ''; inp.focus(); if (e.code === 'CODE_PENDING_OLD') stepPass(); });
      }, '.vd-btn--main', 'check');
      ok.style.width = '100%';
      inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') ok.click(); });
      add(body, [h('div.vd-stack', null, [msg, inp, err, ok, h('div.vd-row', null, [btn('Отправить код ещё раз', function () { lreq('resend', {}).then(function (x) { msg.textContent = 'Новый код отправлен на ' + x.sent_to + '.' + (x.demo_code ? ' Демо: код ' + x.demo_code : ''); }).catch(function (e) { err.textContent = e.message; }); }, '.vd-btn--ghost.vd-btn--sm', 'mail'),
        btn('Другой логин', stepPass, '.vd-btn--ghost.vd-btn--sm')])])]);
      inp.focus();
    }
    stepPass();
  }

  /* ---------- 11. Запуск ---------- */
  root.appendChild(toasts);
  try { var th = localStorage.getItem('vs_admin_theme'); if (th) D.documentElement.setAttribute('data-theme', th); var dm = localStorage.getItem('vs_admin_dim'); if (dm) D.documentElement.setAttribute('data-vd-dim', dm === '0' ? '' : dm); } catch (e) { /* без памяти */ }
  if (D.documentElement.getAttribute('data-vd-dim') === '') D.documentElement.removeAttribute('data-vd-dim');
  D.body.classList.toggle('light-theme', isLight());
  if (root.hasAttribute('data-login')) { loginScreen(); return; }
  if (root.hasAttribute('data-code-scope')) {                                     // страница /admin2/code.php
    var cs = root.getAttribute('data-code-scope'), back = safePath(root.getAttribute('data-code-back')) || '/admin2/';
    content.appendChild(card('Код из письма', [codeBox(SCOPE_ROLES[cs] ? cs : 'admin', function () { location.href = back; })]));
    return;
  }
  /* ---------- 10а. «Посмотреть админку глазами роли» — ТОЛЬКО Владелец (17.10). Сервер: vsdViewAsStart/Stop, vsdViewAs (VsDash.php) ---------- */
  var VIEW_ROLES = [['admin', 'Администратор'], ['accountant', 'Бухгалтер'], ['moderator', 'Модератор'], ['support', 'Поддержка'], ['editor', 'Редактор'], ['ads', 'Реклама']];   /* ОТВЕТЫ ИГОРЯ 18-10: роли «Безопасность» (security) больше нет */
  function viewAsCard() {
    var sel = select(VIEW_ROLES, 'admin', { 'aria-label': 'Чьими глазами посмотреть' });
    return card('Посмотреть админку глазами роли', [
      h('p.vd-tx2', { text: 'Откроется админка так, как её видит выбранный сотрудник. Только просмотр: изменения, выгрузки и письма отключены. Начало и конец записываются в журнал Владельца. Через 30 минут — снова ваш вид.' }),
      h('div.vd-row', { style: 'gap:10px;flex-wrap:wrap;align-items:center;margin-top:10px' }, [sel, btn('Посмотреть', function () {
        var r = sel.value;
        post('view_as', { role: r }).then(function () { location.href = DEMO ? '?role=' + encodeURIComponent(r) + '&viewas=1#today' : '/admin2/'; }).catch(fail);
      }, '.vd-btn--main', 'eye')])], { q: 'view_as' });
  }
  if (VIEWAS) {
    var vt = (VIEW_ROLES.filter(function (r) { return r[0] === VIEWAS; })[0] || [VIEWAS, VIEWAS])[1];
    root.classList.add('vd-viewas');
    var vbar = h('div.vd-viewbar', { role: 'status' }, [svg('eye'), h('span', { text: 'Вы смотрите админку глазами роли «' + vt + '». Только просмотр — изменения, выгрузки и письма отключены; просмотр записан в журнал Владельца.' }),
      btn('Вернуться к себе', function () { post('view_as_stop', {}).catch(function () {}).then(function () { location.href = DEMO ? '?#access' : '/admin2/?s=cabinet'; }); }, '.vd-btn--sm')]);
    var vm = D.querySelector('.vd-main'); if (vm) vm.insertBefore(vbar, vm.firstChild);
    if (window.fetch) {                                                                // вторая защита (первая — сервер, 403 VIEW_ONLY): любой запрос с изменением — отказ
      var f0 = window.fetch;
      window.fetch = function (u, o) {
        var m = String((o && o.method) || (u && u.method) || 'GET').toUpperCase(), s = String((u && u.url) || u || '');
        if (m !== 'GET' && m !== 'HEAD' && !/[?&]action=view_as_stop(&|$)/.test(s)) {
          toast('Режим просмотра глазами роли: действия отключены');
          return Promise.resolve(new Response(JSON.stringify({ error: { code: 'VIEW_ONLY', message: 'Режим просмотра глазами роли: действия отключены' } }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
        }
        return f0.apply(this, arguments);
      };
    }
  }
  VD.viewAs = VIEWAS;

  /* ---------- 10б. Подключаемые разделы: window.VSDashPlugins = [fn(VSDash)] (17.10: «Бизнес-кабинеты» vs-dash-business.js). Бэкап *.bak_biz1710 ---------- */
  (function (mine) { VD.ui = VD.ui || {}; Object.keys(mine).forEach(function (k) { if (!(k in VD.ui)) VD.ui[k] = mine[k]; }); })({ h: h, add: add, clear: clear, svg: svg, IC: IC, HINTS: HINTS, q: q, tabs: tabs, tile: tile, sw: sw, swRow: swRow, table: table, card: card, btn: btn, field: field, input: input, select: select, pager: pager, loading: loading, errorBox: errorBox, status: status, dialog: dialog, fail: fail, fmt: fmt, req: req, qs: qs, safePath: safePath, openLink: openLink, codeDialog: codeDialog, csrf: csrf });   // только недостающие помощники — чужие не затираем
  VD.role = ROLE; VD.demo = DEMO; VD.can = can; VD.finOk = finOk; VD.item = function (k) { return BYKEY[k] || null; }; VD.badges = function () { return state.badges || {}; };
  VD.registerScreen = function (name, fn) { if (/^[a-z0-9_]{2,40}$/.test(name) && typeof fn === 'function' && !SCREENS[name]) { SCREENS[name] = fn; return true; } return false; };   // не затирает чужой экран
  if (typeof VD.screen !== 'function') VD.screen = VD.registerScreen;
  function scrName() { var d = String((BYKEY[state.screen] || {}).demo || ''); return d.indexOf('screen:') === 0 ? d.slice(7) : state.screen; }
  (Array.isArray(window.VSDashPlugins) ? window.VSDashPlugins : []).forEach(function (p) { try { if (typeof p === 'function') p(VD); } catch (e) { /* раздел не подключился — остальное работает */ } });
  window.VSDashPlugins = { push: function (p) { var had = !!SCREENS[scrName()]; try { if (typeof p === 'function') p(VD); } catch (e) { return; } if (!had && SCREENS[scrName()] && content && state.screen) render(); } };
  buildSide(); buildTop();
  if (DEMO) {
    var hk = (location.hash || '').slice(1);
    state.screen = BYKEY[hk] ? hk : (state.screen || 'today');
    window.addEventListener('hashchange', function () { var k = location.hash.slice(1); if (BYKEY[k] && k !== state.screen) go(k); });
    go(state.screen);
  } else if (state.screen && content && !content.hasAttribute('data-server')) { go(state.screen); }
  else { markActive(); setTitle(); }
  loadBadges().then(function (j) { var g = j && j.gate; if (g && !g.setup && !(g.ok || {}).login) codeDialog('login', function () { toast('Добро пожаловать'); }); });
  setInterval(function () { if (!D.hidden) loadBadges(); }, 30000);
  D.addEventListener('visibilitychange', function () { if (!D.hidden) loadBadges(); });
})();
