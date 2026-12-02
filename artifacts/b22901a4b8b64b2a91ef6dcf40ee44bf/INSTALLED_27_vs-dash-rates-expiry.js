/* Native package46/50: original renderers, existing server ledgers, isolated lifecycle. */
(function (global, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) { module.exports = api; return; }
  if (global && global.document) (global.VSDashPlugins = global.VSDashPlugins || []).push(function (dash) { api.install(dash, global); });
}(typeof window !== 'undefined' ? window : null, function () {
  'use strict';
  var SCREENS = { prices: { id: 'vsPrc', cls: 'vsprc', tab: 'prices' }, coin_expiry: { id: 'vsCe', cls: 'vsce-adm', tab: 'terms' } };
  var TABS = { prices: ['prices', 'feed', 'scheduled', 'settings'], coin_expiry: ['terms', 'remind', 'report'] };
  var MIME = { prices: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', coin_expiry: 'text/csv' };
  var MAX_JSON = 2097152, MAX_EXPORT = 16777216, TIMEOUT = 45000;
  function failure(code, message) { var e = new Error(message); e.code = code; return e; }
  function endpoint(origin, value, name) {
    var u = new URL(value || '/admin2/api/' + name, origin);
    if (u.origin !== origin || !/^https?:$/.test(u.protocol) || u.username || u.password || u.search || u.hash ||
        ['/admin2/api/' + name, '/api/v7/admin/' + name].indexOf(u.pathname) < 0) throw failure('BAD_ENDPOINT', 'Не удалось подключить раздел.');
    return u.href;
  }
  function tabURL(origin, screen, tab) {
    if (!SCREENS[screen] || TABS[screen].indexOf(tab) < 0) throw failure('BAD_TAB', 'Неизвестная вкладка.');
    var u = new URL('/admin2/', origin); u.searchParams.set('s', screen); u.searchParams.set('tab', tab); return u.pathname + u.search;
  }
  function object(x) { return x !== null && typeof x === 'object' && !Array.isArray(x); }
  function validResponse(action, name, data) {
    if (!object(data)) return false;
    if (action === 'tree') return Array.isArray(data.groups) && object(data.tiles) && object(data.me) && object(data.settings) &&
      ['total', 'changed30', 'scheduled'].every(function (k) { return Number.isSafeInteger(data.tiles[k]) && data.tiles[k] >= 0; }) &&
      ['can_edit', 'can_settings', 'can_export'].every(function (k) { return typeof data.me[k] === 'boolean'; }) &&
      Number.isSafeInteger(data.settings.big_pct) && Number.isSafeInteger(data.settings.big_rub) &&
      data.groups.every(function (g) { return object(g) && typeof g.g === 'string' && Array.isArray(g.items) && g.items.every(function (i) {
        return object(i) && typeof i.id === 'string' && typeof i.t === 'string' && typeof i.u === 'string' && typeof i.txt === 'string' && (i.n === null || Number.isSafeInteger(i.n));
      }); });
    if (action === 'report' && name === 'coin_expiry') {
      var sums = ['credited', 'spent', 'restored', 'expired', 'cancelled'];
      function totals(x) { return object(x) && sums.every(function (k) { return Number.isSafeInteger(x[k]) && x[k] >= 0; }); }
      return typeof data.month === 'string' && totals(data.total) && Array.isArray(data.rows) && data.rows.every(function (r) {
        return totals(r) && typeof r.source === 'string' && typeof r.title === 'string' && Number.isSafeInteger(r.people_expired);
      }) && Array.isArray(data.ended) && data.ended.every(function (r) { return object(r) && typeof r.title === 'string' &&
        ['lots', 'amount', 'expired'].every(function (k) { return Number.isSafeInteger(r[k]) && r[k] >= 0; }) &&
        (r.used_pct === null || (Number.isFinite(r.used_pct) && r.used_pct >= 0 && r.used_pct <= 100)); }) &&
        object(data.ended_total) && Number.isSafeInteger(data.ended_total.amount) && Number.isSafeInteger(data.ended_total.expired) &&
        (data.ended_total.used_pct === null || (Number.isFinite(data.ended_total.used_pct) && data.ended_total.used_pct >= 0 && data.ended_total.used_pct <= 100)) && object(data.live) &&
        ['d7', 'd30', 'd90', 'more', 'people', 'big_people', 'big_from'].every(function (k) { return Number.isSafeInteger(data.live[k]) && data.live[k] >= 0; });
    }
    if (action === 'flags') return Array.isArray(data.flags) && object(data.start) && typeof data.can_edit === 'boolean' && data.flags.every(function (x) { return object(x) && typeof x.key === 'string' && typeof x.on === 'boolean'; });
    if (action === 'history') return object(data.item) && Array.isArray(data.rows) && typeof data.can_edit === 'boolean';
    if (action === 'feed' || action === 'scheduled') return Array.isArray(data.rows);
    if (action === 'preview') return typeof data.old === 'string' && typeof data.new === 'string' && typeof data.big === 'boolean' && typeof data.same === 'boolean' && object(data.impact);
    return true;
  }
  async function boundedBytes(response, limit) {
    var declared = response.headers.get('Content-Length');
    if (declared && (!/^\d+$/.test(declared) || Number(declared) > limit)) throw failure('TOO_LARGE', 'Ответ превышает допустимый размер.');
    if (!response.body || typeof response.body.getReader !== 'function') throw failure('BAD_RESPONSE', 'Не удалось прочитать ответ сервера.');
    var reader = response.body.getReader(), chunks = [], size = 0;
    try { while (true) { var part = await reader.read(); if (part.done) break; size += part.value.byteLength;
      if (size > limit) { await reader.cancel(); throw failure('TOO_LARGE', 'Ответ превышает допустимый размер.'); } chunks.push(part.value); }
    } finally { reader.releaseLock(); }
    var bytes = new Uint8Array(size), at = 0; chunks.forEach(function (part) { bytes.set(part, at); at += part.byteLength; }); return bytes;
  }
  function transport(options) {
    var controllers = new Set(), active = true;
    async function request(url, body, method, download) {
      if (!active || !options.active()) throw failure('STALE_VIEW', 'Раздел уже закрыт.');
      var u = new URL(url, options.origin), which = Object.keys(options.endpoints).find(function (key) {
        return new URL(options.endpoints[key]).pathname === u.pathname;
      });
      if (!which || u.origin !== options.origin || u.username || u.password || u.hash) throw failure('BAD_ENDPOINT', 'Недопустимый адрес раздела.');
      var verb = method || (body ? 'POST' : 'GET');
      if (['GET', 'POST'].indexOf(verb) < 0 || (download && verb !== 'GET')) throw failure('BAD_METHOD', 'Недопустимое действие.');
      var headers = { Accept: download ? MIME[which] : 'application/json' };
      if (verb === 'POST') { var csrf = options.csrf(); if (typeof csrf !== 'string' || !csrf) throw failure('CSRF', 'Обновите страницу для подтверждения действия.'); headers['X-CSRF-Token'] = csrf; headers['Content-Type'] = 'application/json'; }
      var controller = new AbortController(); controllers.add(controller);
      var timer = options.setTimeout(function () { controller.abort(); }, TIMEOUT);
      try {
        var response = await options.fetch(u.href, { method: verb, body: body ? JSON.stringify(body) : undefined, credentials: 'same-origin', cache: 'no-store', redirect: 'error', headers: headers, signal: controller.signal });
        if (response.redirected || (response.url && new URL(response.url).href !== u.href)) throw failure('BAD_RESPONSE', 'Неожиданный адрес ответа.');
        var type = String(response.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase();
        var bytes = await boundedBytes(response, download && response.ok ? MAX_EXPORT : MAX_JSON);
        if (!active || !options.active()) throw failure('STALE_VIEW', 'Раздел уже закрыт.');
        if (download && response.ok) {
          if (type !== MIME[which] || bytes.length === 0 || (which === 'prices' && (bytes[0] !== 80 || bytes[1] !== 75))) throw failure('BAD_RESPONSE', 'Сервер не вернул выбранный файл.');
          return { bytes: bytes, mime: MIME[which], filename: which === 'prices' ? 'viksale_prices_history.xlsx' : 'vikcoins-expiry.csv' };
        }
        if (type !== 'application/json') throw failure('BAD_RESPONSE', 'Сервер не вернул данные раздела.');
        var data; try { data = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)); } catch (_) { throw failure('BAD_RESPONSE', 'Ответ сервера повреждён.'); }
        if (!object(data)) throw failure('BAD_RESPONSE', 'Ответ сервера неполный.');
        if (response.ok && !validResponse(u.searchParams.get('action') || (body && body.action) || (which === 'prices' ? 'tree' : 'report'), which, data)) throw failure('BAD_RESPONSE', 'Ответ сервера неполный. Значения не показаны.');
        if (download) { var er = data.error || {}; throw failure(er.code || 'EXPORT_FAILED', er.message || 'Не удалось подготовить выгрузку.'); }
        return { ok: response.ok, status: response.status, data: data };
      } finally { options.clearTimeout(timer); controllers.delete(controller); }
    }
    return { request: request, dispose: function () { active = false; controllers.forEach(function (c) { c.abort(); }); controllers.clear(); } };
  }
  function createContext(dash, win, host, screen, urls) {
    var real = win.document, disposed = false, listeners = [], timers = new Set(), frames = new Set(), portals = new Set(), observers = [];
    var apiRoot = real.querySelector('[data-vd-root]'), root = real.createElement('div');
    root.id = SCREENS[screen].id; root.className = 'vsl vd-finance-package ' + SCREENS[screen].cls;
    root.setAttribute('data-vsl-root', ''); root.setAttribute('data-api', urls[screen]); root.setAttribute('data-prices-api', urls.prices);
    root.setAttribute('data-help', '/admin2/help/' + (screen === 'prices' ? 'prices' : 'coin-expiry') + '.html');
    var chosen = new URL(win.location.href).searchParams.get('tab'); root.setAttribute('data-tab', TABS[screen].indexOf(chosen) >= 0 ? chosen : SCREENS[screen].tab);
    host.appendChild(root);
    function alive() { return !disposed && host.isConnected && (!dash.state || dash.state.screen === screen); }
    function owns(node) { return !!node && (root.contains(node) || Array.from(portals).some(function (p) { return p.contains(node); })); }
    function listen(target, event, fn, options, restricted) { var wrapped = function (e) { if (alive() && (!restricted || owns(e.target) || event === 'keydown' || event === 'focusout')) return fn.call(target, e); }; target.addEventListener(event, wrapped, options); listeners.push([target, event, wrapped, options]); return wrapped; }
    function later(fn, ms) { var id = win.setTimeout(function () { timers.delete(id); if (alive()) fn(); }, ms); timers.add(id); return id; }
    function cancel(id) { win.clearTimeout(id); timers.delete(id); }
    function frame(fn) { var id = win.requestAnimationFrame(function () { frames.delete(id); if (alive()) fn(); }); frames.add(id); return id; }
    function lookup(sel, all) { var pools = [root].concat(Array.from(portals)), found = []; pools.forEach(function (p) { if (p.matches(sel)) found.push(p); found = found.concat(Array.from(p.querySelectorAll(sel))); }); return all ? found : (found[0] || null); }
    var body = new Proxy(real.body, { get: function (target, key) {
      if (key === 'appendChild') return function (node) { if (!alive()) return node; portals.add(node); node.setAttribute('data-vd-finance-portal', screen); return target.appendChild(node); };
      var value = Reflect.get(target, key, target); return typeof value === 'function' ? value.bind(target) : value;
    } });
    var doc = new Proxy(real, { get: function (target, key) {
      if (key === 'body') return body;
      if (key === 'getElementById') return function (id) { return lookup('[id="' + String(id).replace(/[^A-Za-z0-9_-]/g, '') + '"]', false); };
      if (key === 'querySelector') return function (sel) { if (sel === 'meta[name="csrf-token"]' || sel === 'meta[name="csrf"]') return target.querySelector(sel); return lookup(sel, false); };
      if (key === 'querySelectorAll') return function (sel) { return lookup(sel, true); };
      if (key === 'addEventListener') return function (event, fn, options) { listen(target, event, fn, options, true); };
      var value = Reflect.get(target, key, target); return typeof value === 'function' ? value.bind(target) : value;
    } });
    var local = Object.create(null);
    var scopedWindow = new Proxy(win, { get: function (target, key) {
      if (key === 'VSL') return local.VSL;
      if (key === 'document') return doc;
      if (key === 'addEventListener') return function (event, fn, options) { listen(target, event, fn, options, false); };
      if (key === 'setTimeout') return later;
      if (key === 'clearTimeout') return cancel;
      if (key === 'requestAnimationFrame') return frame;
      var value = Reflect.get(target, key, target); return typeof value === 'function' ? value.bind(target) : value;
    }, set: function (_, key, value) { if (key === 'VSL') { local.VSL = value; return true; } throw failure('GLOBAL_WRITE', 'Недопустимое изменение общего интерфейса.'); } });
    var net = transport({ origin: win.location.origin, endpoints: urls, active: alive, fetch: win.fetch.bind(win),
      setTimeout: win.setTimeout.bind(win), clearTimeout: win.clearTimeout.bind(win), csrf: function () { return dash.ui.csrf(); } });
    var context = { window: scopedWindow, document: doc, location: win.location, history: win.history, navigator: win.navigator,
      setTimeout: later, clearTimeout: cancel, requestAnimationFrame: frame,
      fetch: function () { return Promise.reject(failure('UNUSED_TRANSPORT', 'Дополнительные запросы не разрешены.')); },
      routeTab: function (tab) { if (alive()) win.history.replaceState(null, '', tabURL(win.location.origin, screen, tab)); },
      request: function (url, body, method) { return net.request(url, body, method).catch(function (error) {
        if (error.code === 'STALE_VIEW' || !alive()) return new Promise(function () {});
        return { ok: false, status: 0, data: { error: { code: error.code || 'NETWORK', message: error.message || 'Не удалось связаться с сервером.' } } };
      }); },
      active: alive };
    function dispose() { if (disposed) return; disposed = true; net.dispose(); listeners.forEach(function (x) { x[0].removeEventListener(x[1], x[2], x[3]); }); listeners = []; timers.forEach(function (id) { win.clearTimeout(id); }); timers.clear(); frames.forEach(function (id) { win.cancelAnimationFrame(id); }); frames.clear(); observers.forEach(function (o) { o.disconnect(); }); portals.forEach(function (p) { p.remove(); }); portals.clear(); root.removeAttribute('inert'); if (host._vsDispose === dispose) delete host._vsDispose; }
    host._vsDispose = dispose; context.dispose = dispose;
    if (typeof win.MutationObserver === 'function') { var observer = new win.MutationObserver(function () { if (!host.isConnected || (dash.state && dash.state.screen !== screen)) dispose(); }); observer.observe(real.body, { childList: true, subtree: true }); observers.push(observer); }
    var exporting = false;
    listen(root, 'click', function (event) {
      var link = event.target.closest('a[href]'); if (!link || !root.contains(link)) return;
      var u = new URL(link.href, win.location.origin);
      if (u.origin !== win.location.origin || u.searchParams.get('action') !== 'export' || !Object.keys(urls).some(function (k) { return new URL(urls[k]).pathname === u.pathname; })) return;
      event.preventDefault(); if (exporting) return; exporting = true; link.setAttribute('aria-busy', 'true');
      net.request(u.href, null, 'GET', true).then(function (file) {
        if (!alive()) return; var blob = new win.Blob([file.bytes], { type: file.mime }), href = win.URL.createObjectURL(blob), a = real.createElement('a');
        a.href = href; a.download = file.filename; a.hidden = true; real.body.appendChild(a); a.click(); a.remove(); win.setTimeout(function () { win.URL.revokeObjectURL(href); }, 1000);
      }).catch(function (error) { if (alive()) context.VSL.toast(error.message); }).finally(function () { exporting = false; if (alive()) link.removeAttribute('aria-busy'); });
    }, true, false);
    return context;
  }
  function originalCore(env) {
    var window = env.window, document = env.document, location = env.location, navigator = env.navigator, fetch = env.fetch;
    var setTimeout = env.setTimeout, clearTimeout = env.clearTimeout, requestAnimationFrame = env.requestAnimationFrame;
    var innerWidth = window.innerWidth, innerHeight = window.innerHeight, VSL;
    /* ВикСейл/VikSale · vs-lk-core.js · сжатая версия; исходник для правок — папка «Исходники_для_правок» */
(function(){'use strict';if(window.VSL)return;var IC={img:'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 17-5-5-9 8"/>',dots:'<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',check:'<path d="m5 12 5 5 9-10"/>',x:'<path d="M6 6l12 12M18 6 6 18"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',bell:'<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',chat:'<path d="M4 5h16v11H8l-4 4z"/>',heart:'<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',star:'<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',shield:'<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/>',key:'<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M17 6l3 3"/>',pin:'<path d="M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11z"/><circle cx="12" cy="10" r="2"/>',wallet:'<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M16 12h3M3 9h18"/>',coin:'<circle cx="12" cy="12" r="8"/><path d="M10 9h3a2 2 0 0 1 0 4h-3V9zm0 4v3"/>',doc:'<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>',gift:'<rect x="4" y="9" width="16" height="11" rx="1"/><path d="M12 9v11M4 13h16M12 9c-3 0-5-1-5-3s3-2 5 3c2-5 5-5 5-3s-2 3-5 3z"/>',chart:'<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',mail:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',user:'<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>',gear:'<circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.4 1a7 7 0 0 0-2-1.2L14 3h-4l-.5 2.7a7 7 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.5A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.4 2.4-1a7 7 0 0 0 2 1.2L10 21h4l.5-2.7a7 7 0 0 0 2-1.2l2.4 1 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"/>',rocket:'<path d="M5 15c-1 2-1 5-1 5s3 0 5-1M9 12l3 3M15 4c3 0 5 2 5 5 0 5-6 9-6 9l-4-4s4-6 9-6"/>',truck:'<path d="M3 6h11v10H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',box:'<path d="m3 7 9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10"/>',tag:'<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/>',users:'<circle cx="9" cy="8" r="3.5"/><path d="M2 20c.8-3.5 3.5-5 7-5s6.2 1.5 7 5M16 4a3.5 3.5 0 0 1 0 7M18 15c2 .6 3.4 2.2 4 5"/>',copy:'<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',plus:'<path d="M12 5v14M5 12h14"/>',arrow:'<path d="M5 12h14M13 6l6 6-6 6"/>',lock:'<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',phone:'<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/>',eye:'<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1"/>',grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'};function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function safeUrl(u){u=String(u||'');return/^\/(?![\/\\])[^\s"'<>\\]*$/.test(u)?u:'';}
function safeImg(u){u=String(u||'');return/^data:image\/(webp|png|jpeg)[;,][^"'<>\s]*$/.test(u)?u:safeUrl(u);}
function ic(n){return IC[n]?'<svg viewBox="0 0 24 24" aria-hidden="true">'+IC[n]+'</svg>':'';}
function num(n){return Number(n||0).toLocaleString('ru-RU');}
function rub(n){return Number(n||0).toLocaleString('ru-RU',{minimumFractionDigits:0,maximumFractionDigits:2})+' ₽';}
function pl(n,a,b,c){n=Math.abs(n)%100;var m=n%10;return(n>10&&n<20)?c:m===1?a:(m>1&&m<5)?b:c;}
function parseD(s){if(!s)return null;var p=String(s).replace('T',' ').split(/[- :]/);var d=new Date(+p[0],p[1]-1,+p[2],+(p[3]||0),+(p[4]||0));return isNaN(d)?null:d;}
function date(s){var d=parseD(s);if(!d)return'';var o={day:'numeric',month:'long'};if(d.getFullYear()!==new Date().getFullYear())o.year='numeric';return d.toLocaleDateString('ru-RU',o);}
function dateTime(s){var d=parseD(s);return d?date(s)+', '+('0'+d.getHours()).slice(-2)+':'+('0'+d.getMinutes()).slice(-2):'';}
function store(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v);}catch(e){}return null;}
function backUrl(){var b=location.pathname+location.search;return b.length<=300&&/^\/(?!\/)[A-Za-z0-9\/_\-.?=&%]*$/.test(b)?b:'/account/';}
function csrf(){var m=document.querySelector('meta[name="csrf-token"]');return(m&&m.content)||window.VS_CSRF||'';}
function idOf(x){return String(x==null?'':x).replace(/\D/g,'');}
function api(url,body,method){var o={credentials:'same-origin',headers:{'Accept':'application/json'}};if(body||method){o.method=method||'POST';o.headers['X-CSRF-Token']=csrf();if(body){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body);}}
return fetch(url,o).then(function(r){if(r.status===401){location.href='/login?back='+encodeURIComponent(backUrl());throw new Error('auth');}
return r.json().catch(function(){return{};}).then(function(d){if(r.ok&&d&&d.vikcoin_balance!=null)setCoins(d.vikcoin_balance);return{ok:r.ok,status:r.status,data:d||{}};});});}
var COIN_API={summary:'/api/v7/bonus/summary',seen:'/api/v7/bonus/seen'};function coinN(b){var n=Math.floor(Number(b));return isFinite(n)&&n>=0?n:null;}
function paintCoins(b){var n=coinN(b);if(n===null)return;[].forEach.call(document.querySelectorAll('[data-vsl-coins]'),function(el){var c=el.querySelector('.vs-coin');el.textContent=num(n);if(c)el.insertBefore(c,el.firstChild);});}
function setCoins(b){var n=coinN(b);if(n===null)return;paintCoins(n);store('vs_vikcoin',String(n));try{document.dispatchEvent(new CustomEvent('vs:vikcoin',{detail:{balance:n,from:'lk'}}));}catch(e){}}
document.addEventListener('vs:vikcoin',function(e){if(e.detail&&e.detail.from!=='lk')paintCoins(e.detail.balance);});window.addEventListener('storage',function(e){if(e.key==='vs_vikcoin'&&e.newValue!=null)paintCoins(e.newValue);});function refreshCoins(){return fetch(COIN_API.summary,{credentials:'same-origin',headers:{'Accept':'application/json'}}).then(function(r){return r.ok?r.json():null;}).then(function(s){if(s)setCoins(s.balance);return s;}).catch(function(){return null;});}
function coinsAfter(data,why,plain){var b=data&&data.bonus,n=b?coinN(b.amount):null;if(!n){if(plain)toast(plain);return;}
if(b.state==='review'){toast((plain?plain+'. ':'')+'ВикКойны начислим после проверки');return;}
refreshCoins().then(function(s){var lc=s&&s.last_credit,id=lc&&Number(idOf(lc.id));if(id&&lc.seen===false&&coinN(lc.amount)===n){toast('+'+num(n)+' '+pl(n,'ВикКойн','ВикКойна','ВикКойнов')+(why?' за '+why:''));api(COIN_API.seen,{id:id}).catch(function(){});}else if(plain)toast(plain);});}
function errCode(res){return(res&&res.data&&res.data.error&&res.data.error.code)||'NET';}
var MSG={NOT_FOUND:'Не найдено — обновите страницу',BAD_STATUS:'Состояние изменилось — обновите страницу',CSRF:'Сессия устарела — обновите страницу',PHONE_REQUIRED:'Сначала подтвердите телефон в профиле',RATE_LIMIT:'Слишком часто. Попробуйте чуть позже',BAD_INPUT:'Проверьте поля — что-то заполнено неверно',NOT_AVAILABLE:'Функция пока недоступна',NET:'Нет связи. Проверьте интернет и попробуйте ещё раз',SERVER:'Не получилось, попробуйте ещё раз'};function msg(res,extra){var c=errCode(res);return(extra&&extra[c])||MSG[c]||(res&&res.data&&res.data.error&&res.data.error.message)||MSG.SERVER;}
var toastT;function toast(text,bad){var t=document.getElementById('vslToast');if(!t){t=document.createElement('div');t.id='vslToast';t.setAttribute('role','status');t.setAttribute('aria-live','polite');document.body.appendChild(t);}
t.className='vsl-toast'+(bad?' is-bad':'');t.textContent=String(text);t.hidden=false;t.removeAttribute('data-coin-done');if(window.VSL&&VSL.coins)VSL.coins(t);clearTimeout(toastT);toastT=setTimeout(function(){t.hidden=true;},4000);}
var lastFocus=null,inertRoot=null;function dialog(title,text,body,buttons,opts){closeDialog();lastFocus=(opts&&opts.returnFocus)||document.activeElement;var d=document.createElement('div');d.className='vsl-dlg vsl';d.id='vslDlg';d.innerHTML='<div class="vsl-dlg__box" role="dialog" aria-modal="true" aria-labelledby="vslDlgT"><h2 class="vsl-dlg__t" id="vslDlgT">'+esc(title)+'</h2>'+(text?'<p class="vsl-dlg__x">'+text+'</p>':'')+(body||'')+'<div class="vsl-dlg__acts">'+(buttons||'')+'</div></div>';document.body.appendChild(d);inertRoot=document.querySelector('.vsl[data-vsl-root]');if(inertRoot)inertRoot.setAttribute('inert','');var f=d.querySelector('input:checked,input,select,textarea,[data-go],button');if(f)f.focus();var locked=!!(opts&&opts.locked);if(locked)d.classList.add('is-locked');d.addEventListener('click',function(e){if((e.target===d&&!locked)||e.target.closest('[data-dlg-x]'))closeDialog();});d.addEventListener('change',function(e){if(e.target.type==='radio')d.querySelectorAll('.vsl-opt').forEach(function(o){var i=o.querySelector('input');o.classList.toggle('is-on',!!(i&&i.checked));});});d.addEventListener('keydown',function(e){if(e.key==='Escape'){if(!pop&&!card&&!locked)closeDialog();return;}
if(e.key!=='Tab')return;var f=d.querySelectorAll('button:not([disabled]),a[href],input:not([disabled]),select,textarea'),a=f[0],z=f[f.length-1];if(!a)return;if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus();}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus();}});return d;}
function closeDialog(){var d=document.getElementById('vslDlg');if(!d)return;d.remove();if(inertRoot)inertRoot.removeAttribute('inert');if(lastFocus&&document.body.contains(lastFocus))lastFocus.focus();}
function busy(d,on){var b=d&&d.querySelector('[data-go]');if(b){b.disabled=on!==false;b.setAttribute('aria-busy',String(on!==false));}}
var CANCEL='<button type="button" class="vsl-btn vsl-btn--ghost" data-dlg-x>Отмена</button>';function closeMenus(scope,except){(scope||document).querySelectorAll('.vsl-menu').forEach(function(m){if(m!==except){m.hidden=true;if(window.vsUi&&vsUi.unplace)vsUi.unplace(m);var b=m.previousElementSibling;if(b)b.setAttribute('aria-expanded','false');}});}
function bindMenus(root){root.addEventListener('click',function(e){var t=e.target.closest('[data-menu]');if(!t){if(!e.target.closest('.vsl-menu'))closeMenus(root);return;}
var m=t.nextElementSibling,open=m.hidden;closeMenus(root,m);m.hidden=!open;t.setAttribute('aria-expanded',String(open));if(open){if(window.vsUi&&vsUi.place)vsUi.place(m,t,{close:function(){m.hidden=true;t.setAttribute('aria-expanded','false');}});else m.classList.toggle('is-down',t.getBoundingClientRect().top<m.offsetHeight+80);var f=m.querySelector('a,button');if(f)f.focus();}});root.addEventListener('keydown',function(e){var m=e.target.closest('.vsl-menu');if(e.key==='Escape'){var o=root.querySelector('.vsl-menu:not([hidden])');if(o){closeMenus(root);o.previousElementSibling.focus();}return;}
if(m&&(e.key==='ArrowDown'||e.key==='ArrowUp')){e.preventDefault();var it=[].slice.call(m.querySelectorAll('a,button')),i=it.indexOf(e.target);it[(i+(e.key==='ArrowDown'?1:-1)+it.length)%it.length].focus();}});document.addEventListener('click',function(e){if(!root.contains(e.target))closeMenus(root);});}
var FINE=!!(window.matchMedia&&matchMedia('(hover: hover) and (pointer: fine)').matches),ptrDown=false,muteFocus=false;document.addEventListener('pointerdown',function(){ptrDown=true;setTimeout(function(){ptrDown=false;},700);},true);function desc(el,id,on){var v=(el.getAttribute('aria-describedby')||'').split(/\s+/).filter(function(x){return x&&x!==id;});if(on)v.push(id);if(v.length)el.setAttribute('aria-describedby',v.join(' '));else el.removeAttribute('aria-describedby');}
function popCtl(o){var tIn=0,tOut=0,by='';function within(n){var b=o.box(),w=o.owner();return!!(n&&n.nodeType===1)&&(!!(b&&b.contains(n))||!!(w&&w.contains(n)));}
function open(el,how){clearTimeout(tIn);clearTimeout(tOut);if(o.owner()!==el)o.show(el);if(o.owner()===el)by=how||'click';}
function close(){clearTimeout(tIn);clearTimeout(tOut);by='';o.hide();}
function closeFocus(){var f=o.owner();close();if(f&&f.focus&&document.body.contains(f)){muteFocus=true;f.focus();muteFocus=false;}}
function trig(n){var el=n&&n.closest&&n.closest(o.sel),b=o.box();return el&&!(b&&b.contains(el))?el:null;}
document.addEventListener('mouseover',function(e){if(!FINE)return;if(o.owner()&&within(e.target)){clearTimeout(tOut);return;}
var el=trig(e.target);if(!el)return;clearTimeout(tIn);tIn=setTimeout(function(){open(el,'hover');},o.inMs);});document.addEventListener('mouseout',function(e){if(!FINE)return;var el=trig(e.target),rt=e.relatedTarget;if(el&&rt&&el.contains(rt))return;if(el)clearTimeout(tIn);if(!o.owner()||!within(e.target)||within(rt))return;clearTimeout(tOut);tOut=setTimeout(close,o.outMs);});document.addEventListener('click',function(e){var el=trig(e.target);if(el){if(o.prevent)e.preventDefault();if(o.owner()===el){if(by==='click')close();else by='click';}else open(el,'click');return;}
if(o.owner()&&!within(e.target))close();});document.addEventListener('focusin',function(e){if(muteFocus||ptrDown)return;var el=trig(e.target);if(el)open(el,'focus');});document.addEventListener('focusout',function(e){var rt=e.relatedTarget;if(o.owner()&&rt&&within(e.target)&&!within(rt))close();});document.addEventListener('keydown',function(e){if(e.key==='Escape'&&o.owner()){closeFocus();return;}
if(e.key!=='Tab'||!o.owner()||!o.box())return;var b=o.box(),w=o.owner(),f=[].slice.call(b.querySelectorAll('a[href],button,input,select,textarea')).filter(function(x){return!x.disabled;});if(!f.length)return;if(e.target===w&&!e.shiftKey){e.preventDefault();f[0].focus();return;}
var i=f.indexOf(e.target);if(i<0)return;if(e.shiftKey&&i===0){e.preventDefault();muteFocus=true;w.focus();muteFocus=false;}
else if(!e.shiftKey&&i===f.length-1){close();muteFocus=true;w.focus();muteFocus=false;}});return{open:open,close:close,closeFocus:closeFocus};}
var HINTS=Object.create(null),pop=null,popFor=null;function hintOf(k){var S=window.VS_HINTS,o=S&&Object.prototype.hasOwnProperty.call(S,k)?S[k]:null;if(o&&typeof o==='object'&&o.text)return[String(o.title||''),String(o.text),o.link?String(o.link):'',o.linkText?String(o.linkText):''];return Array.isArray(HINTS[k])?HINTS[k]:null;}
function q(key,label){return'<button type="button" class="vsl-q" data-hint="'+esc(key)+'" aria-label="'+esc(label||'Подсказка')+'" aria-expanded="false">?</button>';}
function hideHint(){if(pop){pop.remove();pop=null;}
if(popFor){popFor.setAttribute('aria-expanded','false');popFor.removeAttribute('aria-controls');desc(popFor,'vslPopT',false);popFor=null;}}
function showHint(btn){var h=hintOf(btn.getAttribute('data-hint'));if(!h)return;hideHint();pop=document.createElement('div');pop.className='vsl-pop vsl';pop.setAttribute('role','dialog');pop.id='vslPop';pop.setAttribute('aria-label',h[0]);var x=document.createElement('button');x.type='button';x.className='vsl-pop__x';x.setAttribute('aria-label','Закрыть подсказку');x.textContent='×';x.addEventListener('click',function(e){e.stopPropagation();hintCtl.closeFocus();});pop.appendChild(x);var b=document.createElement('b');b.textContent=h[0];pop.appendChild(b);var p=document.createElement('span');p.id='vslPopT';p.textContent=h[1];pop.appendChild(p);var link=safeUrl(h[2]);if(link){var a=document.createElement('a');a.href=link;a.textContent=' '+(h[3]||'Подробнее');pop.appendChild(a);}
document.body.appendChild(pop);pop.setAttribute('data-coin-once','');if(window.VSL&&VSL.coins)VSL.coins(pop);btn.setAttribute('aria-expanded','true');btn.setAttribute('aria-controls','vslPop');desc(btn,'vslPopT',true);popFor=btn;placeHint();requestAnimationFrame(placeHint);setTimeout(placeHint,250);}
function placeHint(){if(!pop||!popFor)return;if(!document.body.contains(popFor)){hideHint();return;}
var r=popFor.getBoundingClientRect(),w=pop.offsetWidth,hgt=pop.offsetHeight;var left=Math.max(12,Math.min(r.left+r.width/2-w/2,window.innerWidth-w-12));var top=r.bottom+6+hgt>window.innerHeight?r.top-hgt-6:r.bottom+6;pop.style.left=left+'px';pop.style.top=Math.max(8,Math.min(top,window.innerHeight-hgt-8))+'px';}
var hintCtl=popCtl({sel:'.vsl-q',inMs:150,outMs:200,show:showHint,hide:hideHint,box:function(){return pop;},owner:function(){return popFor;},prevent:true});function hints(dict){for(var k in dict)if(Object.prototype.hasOwnProperty.call(dict,k))HINTS[k]=dict[k];}
window.addEventListener('scroll',placeHint,{passive:true,capture:true});window.addEventListener('resize',placeHint);var tip=null,tipFor=null;function hideTip(){if(tip){tip.remove();tip=null;}if(tipFor){desc(tipFor,'vslTip',false);tipFor=null;}}
function showTip(el){hideTip();var t=el.getAttribute('data-tip');if(!t)return;tip=document.createElement('div');tip.className='vsl-tip';tip.id='vslTip';tip.setAttribute('role','tooltip');tip.textContent=t;document.body.appendChild(tip);desc(el,'vslTip',true);tipFor=el;var r=el.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;tip.style.left=Math.max(8,Math.min(r.left+r.width/2-w/2,window.innerWidth-w-8))+'px';tip.style.top=(r.top-h-6<8?r.bottom+6:r.top-h-6)+'px';}
var tipCtl=popCtl({sel:'[data-tip]',inMs:300,outMs:200,show:showTip,hide:hideTip,box:function(){return tip;},owner:function(){return tipFor;},prevent:false});window.addEventListener('scroll',function(){tipCtl.close();},{passive:true});var CARDS=Object.create(null),card=null,cardFor=null;function cards(dict){for(var k in dict)if(Object.prototype.hasOwnProperty.call(dict,k))CARDS[k]=dict[k];}
function hideCard(){if(card){card.remove();card=null;}
if(cardFor){cardFor.setAttribute('aria-expanded','false');cardFor.removeAttribute('aria-controls');desc(cardFor,'vslHcT',false);cardFor=null;}}
function showCard(el){var f=CARDS[el.getAttribute('data-card')];if(typeof f!=='function')return;var c=f(el);if(!c)return;hideCard();card=document.createElement('div');card.className='vsl-hc vsl';card.id='vslHc';card.setAttribute('role','dialog');card.setAttribute('aria-label',c.title||'');var head=document.createElement('div');head.className='vsl-hc__h';if(c.icon&&IC[c.icon]){var i=document.createElement('span');i.className='vsl-hc__i';i.innerHTML=ic(c.icon);head.appendChild(i);}
var b=document.createElement('b');b.textContent=c.title||'';head.appendChild(b);if(c.toggle){var sw=document.createElement('label');sw.className='vsl-switch';var inp=document.createElement('input');inp.type='checkbox';inp.setAttribute('role','switch');inp.checked=!!c.toggle.on;inp.setAttribute('aria-label',c.toggle.label||c.title||'');var ii=document.createElement('i');sw.appendChild(inp);sw.appendChild(ii);head.appendChild(sw);inp.addEventListener('change',function(){inp.disabled=true;if(typeof c.toggle.onChange==='function')c.toggle.onChange(inp.checked,function(ok){inp.disabled=false;if(!ok)inp.checked=!inp.checked;});else inp.disabled=false;});}
card.appendChild(head);if(c.text){var p=document.createElement('p');p.id='vslHcT';p.textContent=c.text;card.appendChild(p);}
var link=c.link&&safeUrl(c.link[1]);if(link){var a=document.createElement('a');a.href=link;a.textContent=c.link[0];card.appendChild(a);}
document.body.appendChild(card);var r=el.getBoundingClientRect(),w=card.offsetWidth,h=card.offsetHeight;card.style.left=Math.max(8,Math.min(r.left,window.innerWidth-w-8))+'px';card.style.top=(r.bottom+6+h>window.innerHeight&&r.top-h-6>8?r.top-h-6:r.bottom+6)+'px';el.setAttribute('aria-expanded','true');el.setAttribute('aria-controls','vslHc');if(c.text)desc(el,'vslHcT',true);cardFor=el;}
var cardCtl=popCtl({sel:'[data-card]',inMs:250,outMs:300,show:showCard,hide:hideCard,box:function(){return card;},owner:function(){return cardFor;},prevent:true});window.addEventListener('resize',function(){cardCtl.close();});document.addEventListener('mousemove',function(e){var s=e.target.closest&&e.target.closest('.vsl-scrub');if(!s)return;var list;try{list=JSON.parse(s.getAttribute('data-imgs')||'[]');}catch(x){return;}
if(!Array.isArray(list))return;list=list.map(safeImg).filter(Boolean).slice(0,5);if(list.length<2)return;var r=s.getBoundingClientRect(),i=Math.min(list.length-1,Math.floor((e.clientX-r.left)/r.width*list.length));var img=s.querySelector('img');if(img&&img.getAttribute('src')!==list[i])img.setAttribute('src',list[i]);var dots=s.querySelectorAll('.vsl-scrub__d i');dots.forEach(function(d,k){d.classList.toggle('on',k===i);});});document.addEventListener('mouseout',function(e){var s=e.target.closest&&e.target.closest('.vsl-scrub');if(!s||s.contains(e.relatedTarget))return;var list;try{list=JSON.parse(s.getAttribute('data-imgs')||'[]');}catch(x){return;}
if(!Array.isArray(list))return;var first=safeImg(list[0]),img=s.querySelector('img');if(first&&img)img.setAttribute('src',first);s.querySelectorAll('.vsl-scrub__d i').forEach(function(d,k){d.classList.toggle('on',k===0);});});function bindSeg(seg,onPick){seg.addEventListener('click',function(e){var b=e.target.closest('[data-tab]');if(b)onPick(b.getAttribute('data-tab'));});seg.addEventListener('keydown',function(e){if(e.key!=='ArrowRight'&&e.key!=='ArrowLeft')return;var bs=[].slice.call(seg.querySelectorAll('[data-tab]')),i=bs.indexOf(document.activeElement);if(i<0)return;var n=bs[(i+(e.key==='ArrowRight'?1:-1)+bs.length)%bs.length];n.focus();onPick(n.getAttribute('data-tab'));});}
function paintSeg(seg,current,counts){seg.querySelectorAll('[data-tab]').forEach(function(b){var k=b.getAttribute('data-tab'),sel=k===current;b.setAttribute('aria-selected',String(sel));b.tabIndex=sel?0:-1;var n=b.querySelector('.vsl-seg__n');if(n&&counts)n.textContent=counts[k]!=null?counts[k]:'·';});}
function copy(text,okMsg){if(navigator.clipboard&&window.isSecureContext)navigator.clipboard.writeText(text).then(function(){toast(okMsg||'Скопировано');},function(){toast(text);});else toast(text);}
window.VSL={esc:esc,safeUrl:safeUrl,safeImg:safeImg,ic:ic,num:num,rub:rub,pl:pl,date:date,dateTime:dateTime,store:store,idOf:idOf,api:api,errCode:errCode,msg:msg,MSG:MSG,toast:toast,dialog:dialog,closeDialog:closeDialog,busy:busy,CANCEL:CANCEL,bindMenus:bindMenus,closeMenus:closeMenus,q:q,hints:hints,hideHint:hideHint,bindSeg:bindSeg,paintSeg:paintSeg,copy:copy,cards:cards,hideCard:hideCard,popCtl:popCtl,coinsAfter:coinsAfter,setCoins:setCoins,refreshCoins:refreshCoins,on:function(flags,k){return!!(flags&&flags[k]===true);}};})();
    VSL = window.VSL; VSL.api = env.request;
    VSL.coins = function (scope) { if (!env.active()) return; scope.querySelectorAll('[data-vsl-coins]').forEach(function (node) {
      if (node.querySelector('.vs-coin')) return; var coin = document.createElement('span'); coin.className = 'vs-coin'; coin.setAttribute('aria-hidden', 'true'); coin.innerHTML = '<b><i></i><i></i>' + new Array(19).join('<s></s>') + '</b>'; node.insertBefore(coin, node.firstChild);
    }); };
    env.VSL = VSL; return VSL;
  }
  function prices(env) {
    var window = env.window, document = env.document, location = env.location, history = env.history;
    var setTimeout = env.setTimeout, clearTimeout = env.clearTimeout, innerWidth = window.innerWidth, innerHeight = window.innerHeight;
    var routeTab = env.routeTab;
    /* ВикСейл Admin — «Деньги → Цены и тарифы» (пакет 46 v1.0, 16.10.2026). Модуль на window.VSL (ядро ЛК), без библиотек, CSP-safe.
   Данные — только /api/v7/admin/prices. Любой текст сервера — через VSL.esc() или textContent; ссылки — VSL.safeUrl().
   Цены здесь НЕ считаются: сервер присылает готовые тексты, браузер только показывает и отправляет ввод (проверка — на сервере). */
(function () {
  'use strict';
  var V = window.VSL, root = document.getElementById('vsPrc');
  if (!V || !root) return;
  var API = V.safeUrl(root.getAttribute('data-api') || '') || '/admin2/api/prices';
  var HELP = V.safeUrl(root.getAttribute('data-help') || '') || '/admin2/help/prices.html';
  var esc = V.esc;
  var S = { tab: root.getAttribute('data-tab') || 'prices', data: null, g: '', q: '', items: {},
            feed: { rows: [], next: null, f: { grp: '', kind: '', per: '30', q: '' }, busy: false }, sched: null, verify: null };
  var TABS = [['prices', 'Цены'], ['feed', 'Лента изменений'], ['scheduled', 'Запланировано'], ['settings', 'Настройки']];
  var MUL = { rub: 100, kop: 100, pct: 100, k: 1000 };

  /* ---------- подсказки «?»: [заголовок, что это, что сделать, что дальше] ---------- */
  var H = {
    page: ['Цены и тарифы', 'Все платные услуги и суммы сайта в одном месте: размещения, продвижение, VIP, реклама, комиссии, ВикКойны, скидки.', 'Выберите группу слева или найдите цену поиском → «Изменить» → новое значение и причина → посмотрите оценку → подтвердите.', 'Новая цена действует для новых заказов сразу или с выбранной даты. Оплаченные заказы не меняются.'],
    roles: ['Кто что может', 'Владелец и Бухгалтер — меняют цены (Бухгалтер — всегда с кодом из письма), смотрят и выгружают историю. Реклама — смотрит цены рекламы. Администратор — смотрит.', '', 'Роли назначает Владелец в разделе сотрудников.'],
    tiles: ['Сводка', 'Сколько цен в разделе, сколько изменений было за 30 дней и сколько ждут своей даты.', 'Нажмите на плитку — откроется нужная вкладка.', ''],
    tree: ['Группы цен', 'Цены разложены по разделам сайта. Число — сколько цен в группе.', 'Выберите группу — справа появится список.', 'Нет нужной цены — посмотрите «Настройки → Не найдено в конфиге».'],
    search: ['Поиск', 'Ищет по названию цены и по месту, где она действует, во всех группах.', 'Начните вводить: «VIP», «фото», «СБП».', ''],
    value: ['Текущее значение', 'Это значение сейчас берёт касса для новых заказов.', '', 'После изменения оно обновится сразу — кэш цен сбрасывается.'],
    change: ['Новое значение', 'Число в указанных единицах. Можно с запятой: 2,8.', 'Введите число — ниже сразу появится оценка.', 'Проверка допустимых границ — на сервере; если вышли за них, появится подсказка.'],
    reason: ['Причина', 'Коротко — почему меняем. Причину видят Владелец и Бухгалтер в истории и в выгрузке.', 'Например: «Сезон, решение от 16.10».', 'Без причины сохранить нельзя.'],
    when: ['Когда вступает', '«Сейчас» — для новых заказов с этой минуты. «Запланировать» — в выбранные дату и время по Москве.', 'Ухудшение условий для бизнеса — не раньше чем через 15 дней, для программы VIP-клиентов — через 30.', 'Запланированное видно во вкладке «Запланировано»; до даты его можно отменить.'],
    preview: ['Оценка влияния', 'Сколько было заказов за прошлый месяц и на какую сумму — по старой и по новой цене.', '', 'Это прикидка при том же числе покупок; спрос может измениться.'],
    big: ['Крупное изменение', 'Больше чем на 30 % или на 1000 ₽ и более. Нужно второе подтверждение: пароль от админки или код из письма.', 'Выберите способ и введите пароль или код.', 'Способ подтверждения записывается в историю.'],
    orders: ['Что будет с заказами', 'Созданные и оплаченные заказы хранят свою цену — их никто не пересчитывает.', 'Если человек открыл оплату со старой ценой, касса покажет новую сумму и попросит подтвердить.', 'Автопродления при изменении цены останавливаются: по новой цене без согласия человека не продлим.'],
    history: ['История цены', 'Все версии: было → стало, кто, когда, почему и как подтверждено.', '«Вернуть эту версию» создаёт новую запись с тем значением. Старые записи не меняются и не удаляются.', ''],
    revert: ['Вернуть версию', 'Значение из выбранной строки станет текущим (или с выбранной даты). Это новая запись в истории.', 'Напишите причину и подтвердите.', ''],
    feed: ['Лента изменений', 'Все изменения цен и настроек раздела, в том числе сделанные в других разделах админки.', 'Фильтры: группа, период, действие, поиск по причине и названию.', '«Скачать XLSX» — та же лента файлом для Бухгалтера.'],
    external: ['Изменено в другом разделе', 'Запись сделал другой раздел админки (например, «Бухгалтер» или «Скидки»). Причина там может быть не указана.', '', ''],
    xlsx: ['Выгрузка XLSX', 'Файл с историей по текущим фильтрам. Ячейки защищены от формул.', '', ''],
    scheduled: ['Запланированные цены', 'Изменения, которые вступят в указанное время (по Москве).', 'Передумали — «Отменить» с причиной. Чтобы поменять дату — отмените и запланируйте заново.', 'Вступление делает сайт сам, каждую минуту.'],
    settings: ['Настройки раздела', 'Кто может менять цены, порог крупного изменения, проверка журнала, цены, которых нет в конфиге.', '', ''],
    acc_edit: ['Бухгалтер меняет цены', 'Бухгалтер (финансовый директор) меняет цены и тарифы так же, как Владелец: с причиной и кодом из письма на каждое изменение. Всё видно в истории «было → стало» и в журнале Владельца.', 'Решение Владельца от 17.10 — переключатель больше не нужен.', 'Каждое изменение Бухгалтера — уведомление Владельцу.'],
    limits: ['Порог крупного изменения', 'Изменение больше чем на этот процент или на эту сумму требует второго подтверждения.', 'Порог задаётся в конфиге сайта (раздел prices).', ''],
    verify: ['Проверить журнал', 'Каждая запись подписана и связана с предыдущей. Если запись изменят или удалят прямо в базе, проверка покажет где.', 'Нажмите «Проверить».', 'Записи других разделов без подписи — это нормально, они считаются отдельно.'],
    missing: ['Не найдено в конфиге', 'Эти цены описаны в разделе, но в конфиге сайта их нет — возможно, у них другое имя.', 'Передайте список программисту: он сверит имена.', ''],
    guess: ['Без описания', 'Похоже на цену, но описания нет. Единица подобрана по названию.', 'Перед изменением уточните у программиста, где она действует.', ''],
    pending: ['Запланировано', 'У этой цены уже есть изменение с будущей датой.', 'Новое изменение — после отмены запланированного (вкладка «Запланировано»).', '']
  };
  var GH = {
    placement: 'Разовые размещения и пакеты размещений.', promo: 'Услуги продвижения объявлений и пакеты.', vip: 'VIP-статус, подписки «Бизнес», условия программы VIP-клиентов.',
    supporter: 'Суммы ВикДруга и цель сбора.', site_link: 'Платная ссылка на сайт компании (реклама, только деньги).', media: 'Фото сверх бесплатных и места для видео.',
    ads: 'Тарифы рекламных мест: сутки, неделя, 30 дней, 1000 показов (вся Россия).', regions: 'Коэффициенты регионов для цены рекламы.',
    bank: 'Комиссии банков (для отчётов Бухгалтера) и пределы пополнения Кошелька.', coins: 'Сколько ВикКойнов дарим и лимиты ручных начислений.',
    discounts: 'Правила скидок на продвижение.', other: 'Похоже на цены, но описания нет — уточните у программиста.'
  };
  var pop = null, popFor = null;
  function q(k) { return H[k] ? '<button type="button" class="vsprc-q" data-h="' + k + '" aria-label="Подсказка: ' + esc(H[k][0]) + '" aria-expanded="false">?</button>' : ''; }
  function hideHint() { if (pop) pop.remove(); pop = null; if (popFor) { popFor.setAttribute('aria-expanded', 'false'); popFor.removeAttribute('aria-controls'); } popFor = null; }
  function showHint(btn) {
    var key = btn.getAttribute('data-h'), h = H[key]; if (!h) return;
    hideHint();
    pop = document.createElement('div'); pop.className = 'vsprc-pop vsl'; pop.id = 'vsprcPop'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', h[0]);
    var x = document.createElement('button'); x.type = 'button'; x.className = 'vsprc-pop__x'; x.setAttribute('aria-label', 'Закрыть подсказку'); x.textContent = '×'; pop.appendChild(x);
    var t = document.createElement('b'); t.textContent = h[0]; pop.appendChild(t);
    [[h[1], ''], [h[2], 'vsprc-pop__do'], [h[3], 'vsprc-pop__next']].forEach(function (z) {
      if (!z[0]) return; var p = document.createElement('p'); if (z[1]) p.className = z[1];
      if (z[1] === 'vsprc-pop__next') { var s = document.createElement('strong'); s.textContent = 'Что дальше? '; p.appendChild(s); }
      p.appendChild(document.createTextNode(z[0])); pop.appendChild(p);
    });
    var a = document.createElement('a'); a.href = HELP + '#' + key; a.textContent = 'Подробнее — полная инструкция'; pop.appendChild(a);
    document.body.appendChild(pop);
    var r = btn.getBoundingClientRect(), w = pop.offsetWidth, hh = pop.offsetHeight;
    pop.style.left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - 8)) + 'px';
    pop.style.top = Math.max(8, r.bottom + 8 + hh > window.innerHeight ? r.top - hh - 8 : r.bottom + 8) + 'px';
    btn.setAttribute('aria-expanded', 'true'); btn.setAttribute('aria-controls', 'vsprcPop'); popFor = btn;
    x.addEventListener('click', function (e) { e.stopPropagation(); hintCtl.closeFocus(); });
  }
  /* Поведение — ядро VSL.popCtl (правило Игоря 16.10): наведение открывает, окно держится, пока курсор на «?» или на окне; ушёл — закрывается
     через 200 мс; телефон — по нажатию (закрыть — нажатие вне окна / ×); Esc; фокус клавиатуры открывает, уход фокуса закрывает. */
  var hintCtl = V.popCtl({ sel: '.vsprc-q', inMs: 150, outMs: 200, show: showHint, hide: hideHint, box: function () { return pop; }, owner: function () { return popFor; }, prevent: true });
  window.addEventListener('scroll', function () { if (pop && popFor && !document.body.contains(popFor)) hideHint(); }, { passive: true });

  /* ---------- мелочи ---------- */
  function plain(u, n) {
    if (n == null) return '';
    var m = MUL[u] || 1; if (m === 1) return String(n);
    var a = Math.abs(n), d = String(m).length - 1, f = String(a % m); while (f.length < d) f = '0' + f;
    var s = Math.floor(a / m) + '.' + f; s = s.replace(/0+$/, '').replace(/\.$/, '');
    return (n < 0 ? '-' : '') + s;
  }
  function human(s) { return String(s).replace('.', ','); }
  function dt(s) { var m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}:\d{2})/.exec(String(s || '')); return m ? m[3] + '.' + m[2] + '.' + m[1] + ' ' + m[4] : String(s || ''); }
  function err(res, extra) { return V.msg(res, extra); }
  var EMSG = { NOT_AVAILABLE: 'Раздел выключен', FORBIDDEN: 'Нет прав на это действие', NO_ROLE: 'Нет доступа к разделу', TWOFA: 'Нужна двухфакторная проверка — войдите заново' };
  function api(params, body) { return V.api(API + (params ? '?' + params : ''), body || null, body ? 'POST' : null); }
  function qs(o) { return Object.keys(o).filter(function (k) { return o[k] !== '' && o[k] != null; }).map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(o[k]); }).join('&'); }
  function loading() { root.innerHTML = '<div class="vsl-panel"><div class="vsl-skel" style="height:22px;width:40%"></div><div class="vsl-skel" style="height:80px;margin-top:12px"></div></div>'; }
  function fail(res, where) {
    (where || root).innerHTML = '<div class="vsl-empty"><b>Не получилось загрузить</b><span>' + esc(err(res, EMSG)) + '</span><button type="button" class="vsl-btn" data-act="reload">Обновить</button></div>';
  }

  /* ---------- загрузка и каркас ---------- */
  function load(keep) {
    if (!keep) loading();
    return api('action=tree').then(function (res) {
      if (!res.ok) return fail(res);
      S.data = res.data; S.items = {};
      (S.data.groups || []).forEach(function (g) { g.items.forEach(function (it) { it.g = g.g; S.items[it.id] = it; }); });
      if (!S.g || !S.data.groups.some(function (g) { return g.g === S.g; })) { var f = S.data.groups.filter(function (g) { return g.items.length; })[0] || S.data.groups[0]; S.g = f ? f.g : ''; }
      if (S.tab === 'settings' && !S.data.me.can_settings) S.tab = 'prices';
      render();
    }, function () { fail({ data: {} }); });
  }
  function render() {
    var d = S.data, t = d.tiles, me = d.me;
    var h = '<div class="vsl-top"><div><h1 class="vsl-h1">Цены и тарифы ' + q('page') + '</h1><p class="vsl-sub">Все платные услуги и суммы сайта. Ваша роль: ' + esc(me.role_txt) +
      (me.can_edit ? ' — можно менять' : ' — только просмотр') + ' ' + q('roles') + '</p></div></div>';
    h += '<div class="vsl-tiles vsprc-tiles">' + q('tiles') +
      '<button type="button" class="vsl-tile" data-go-tab="prices"><b>' + V.num(t.total) + '</b><span>цен в разделе</span></button>' +
      '<button type="button" class="vsl-tile" data-go-tab="feed"><b>' + V.num(t.changed30) + '</b><span>изменений за 30 дней</span></button>' +
      '<button type="button" class="vsl-tile" data-go-tab="scheduled"><b>' + V.num(t.scheduled) + '</b><span>запланировано</span></button>' +
      '<button type="button" class="vsl-tile" data-go-tab="feed"><b class="vsprc-tile-s">' + (t.last ? esc(t.last.at) : '—') + '</b><span>' + (t.last ? 'последнее: ' + esc(t.last.who) : 'изменений ещё не было') + '</span></button></div>';
    if (me.can_edit && me.role === 'accountant') h += '<div class="vsl-note vsl-note--info"><span>Вы меняете цены так же, как Владелец: причина и код из письма на каждое изменение. История «было → стало» и журнал Владельца пишутся сами.</span></div>';
    if (!d.settings.scheduling_ready) h += '<div class="vsl-note vsl-note--info"><span>Запланированные изменения сейчас не выполняются автоматически. Создание новых планов временно недоступно.</span></div>';
    if (t.scheduled) h += '<div class="vsl-note vsl-note--warn"><span>Ждут своей даты: ' + V.num(t.scheduled) + ' ' + V.pl(t.scheduled, 'изменение', 'изменения', 'изменений') + '. Проверьте даты до вступления.</span><button type="button" class="vsl-btn vsl-btn--sm" data-go-tab="scheduled">Посмотреть</button></div>';
    h += '<div class="vsl-seg vsprc-tabs" role="tablist" aria-label="Разделы">' + TABS.filter(function (x) { return x[0] !== 'settings' || me.can_settings; }).map(function (x) {
      return '<button type="button" class="vsl-seg__b" role="tab" data-tab="' + x[0] + '">' + x[1] + '</button>'; }).join('') + '</div>';
    h += '<div id="vsprcBody"></div><div class="vsl-panel vsprc-next" id="vsprcNext"></div>';
    root.innerHTML = h;
    var seg = root.querySelector('.vsprc-tabs');
    V.bindSeg(seg, function (k) { go(k); });
    go(S.tab, true);
  }
  function go(tab, first) {
    hideHint(); S.tab = tab;
    V.paintSeg(root.querySelector('.vsprc-tabs'), tab);
    try { if (!first) routeTab(tab); } catch (e) {}
    var b = document.getElementById('vsprcBody');
    if (tab === 'feed') feedTab(b); else if (tab === 'scheduled') schedTab(b); else if (tab === 'settings') settingsTab(b); else pricesTab(b);
    nextBlock(tab);
  }
  function nextBlock(tab) {
    var me = S.data.me;
    var L = {
      prices: me.can_edit ? ['Выберите группу и цену → «Изменить». Причина обязательна.', 'После изменения откройте услугу на сайте: касса должна показать новую сумму (для новых заказов).', 'Изменение уже видно Бухгалтеру в ленте — отдельно сообщать не нужно.']
        : ['Выберите группу и цену → «История»: видно, кто, когда и почему её менял.', 'Нужно поменять цену — напишите Владельцу: что, на сколько и почему.', me.role === 'accountant' ? 'Для отчёта — вкладка «Лента изменений» → «Скачать XLSX».' : 'Все изменения — во вкладке «Лента изменений».'],
      feed: ['Найдите изменение по группе, периоду или слову из причины.', 'Нажмите на название — откроется история этой цены с кнопкой «Вернуть эту версию».', 'Для отчёта — «Скачать XLSX».'],
      scheduled: ['Проверьте дату и новое значение каждой записи.', 'Передумали — «Отменить» (с причиной). Запись останется в истории как отменённая.', 'В назначенное время цена вступит сама.'],
      settings: ['Бухгалтер меняет цены сам, с кодом из письма — следите за лентой.', 'Раз в месяц нажимайте «Проверить журнал».', 'Список «Не найдено в конфиге» передайте программисту.']
    }[tab] || [];
    document.getElementById('vsprcNext').innerHTML = '<h2 class="vsl-h2">Что дальше?</h2><ol class="vsprc-steps">' + L.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ol>' +
      '<div class="vsprc-links"><button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-go-tab="' + (tab === 'feed' ? 'prices' : 'feed') + '">' + (tab === 'feed' ? 'К ценам' : 'Лента изменений') + '</button>' +
      (me.role === 'owner' || me.role === 'accountant' ? '<a class="vsl-btn vsl-btn--sm vsl-btn--ghost" href="/admin/accountant.php">Раздел «Бухгалтер»</a>' : '') +
      (me.role === 'ads' ? '<a class="vsl-btn vsl-btn--sm vsl-btn--ghost" href="/admin/ads-manager.php?tab=tariffs">Раздел «Реклама» → Тарифы</a>' : '') +
      '<a class="vsl-btn vsl-btn--sm vsl-btn--ghost" href="' + esc(HELP) + '">Подробная инструкция</a></div>';
  }

  /* ---------- вкладка «Цены» ---------- */
  function pricesTab(b) {
    var d = S.data;
    b.innerHTML = '<div class="vsprc-wrap"><nav class="vsprc-tree" aria-label="Группы цен"><div class="vsprc-tree__h">Группы ' + q('tree') + '</div>' +
      d.groups.map(function (g) {
        return '<button type="button" class="vsprc-g" data-g="' + esc(g.g) + '" aria-pressed="' + (g.g === S.g && !S.q) + '"><span>' + esc(g.title) + '</span><i>' + g.items.length + '</i></button>';
      }).join('') + '</nav><div class="vsprc-list"><div class="vsprc-find"><label class="vsl-sr" for="vsprcQ">Найти цену</label><input type="search" id="vsprcQ" class="vsl-input" placeholder="Найти цену: VIP, фото, СБП…" maxlength="60" value="' + esc(S.q) + '">' + q('search') + '</div>' +
      '<div id="vsprcItems" class="vsl-panel"></div></div></div>';
    var inp = b.querySelector('#vsprcQ'), tm = 0;
    inp.addEventListener('input', function () { clearTimeout(tm); tm = setTimeout(function () { S.q = inp.value.trim(); paintTree(b); items(); }, 150); });
    items();
  }
  function paintTree(b) { b.querySelectorAll('.vsprc-g').forEach(function (x) { x.setAttribute('aria-pressed', String(x.getAttribute('data-g') === S.g && !S.q)); }); }
  function items() {
    var box = document.getElementById('vsprcItems'); if (!box) return;
    var list = [], title = '', ql = S.q.toLowerCase();
    if (ql) { S.data.groups.forEach(function (g) { g.items.forEach(function (it) { if ((it.t + ' ' + it.w).toLowerCase().indexOf(ql) > -1) list.push(it); }); }); title = 'Найдено: ' + list.length; }
    else { var g = S.data.groups.filter(function (x) { return x.g === S.g; })[0]; list = g ? g.items : []; title = g ? g.title : ''; }
    var me = S.data.me;
    var h = '<div class="vsprc-list__h"><h2 class="vsl-h2">' + esc(title) + '</h2>' + (!ql && GH[S.g] ? '<p class="vsl-sub">' + esc(GH[S.g]) + '</p>' : '') + '</div>';
    if (!list.length) h += '<div class="vsl-empty"><b>' + (ql ? 'Ничего не нашлось' : 'В этой группе пока нет цен') + '</b><span>' + (ql ? 'Попробуйте другое слово.' : 'Цены появятся, когда они будут в конфиге сайта или в таблицах рекламы.') + '</span>' +
      (me.can_settings ? '<button type="button" class="vsl-btn vsl-btn--sm" data-go-tab="settings">Что не нашлось в конфиге</button>' : '') + '</div>';
    else h += '<div class="vsl-rows">' + list.map(row).join('') + '</div>';
    box.innerHTML = h;
  }
  function row(it) {
    var me = S.data.me, id = esc(it.id), meta = [];
    if (it.w) meta.push(esc(it.w));
    if (it.last) meta.push('изменено ' + esc(it.last.at) + ', ' + esc(it.last.who));
    return '<div class="vsl-row vsprc-item"><div class="vsl-row__t">' + esc(it.t) + (it.guess ? ' ' + q('guess') : '') + (it.notice ? ' <span class="vsl-st vsl-st--neu" data-tip="Ухудшение — с предупреждением за ' + it.notice + ' дн.">за ' + it.notice + ' дн.</span>' : '') + '</div>' +
      '<div class="vsl-row__x">' + meta.join(' · ') + (it.pending ? '<br><span class="vsl-st vsl-st--info">с ' + esc(it.pending.at) + ' → ' + esc(it.pending.txt) + '</span> ' + q('pending') : '') + '</div>' +
      '<div class="vsl-row__a"><b class="vsprc-val">' + esc(it.txt) + '</b>' +
      (me.can_edit && !it.native_conflict ? '<button type="button" class="vsl-btn vsl-btn--sm" data-act="edit" data-id="' + id + '"' + (it.pending ? ' disabled title="Сначала отмените запланированное"' : '') + '>Изменить</button>' : '') +
      '<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-act="hist" data-id="' + id + '">История</button></div></div>';
  }

  /* ---------- окно «Изменить» / «Вернуть версию» ---------- */
  var E = null, prevSeq = 0, prevT = 0;
  function openEdit(id, rev, focusBack) {
    var it = S.items[id]; if (!it) return V.toast('Цена не найдена — обновите страницу', true);
    E = { rm: S.data.me.role === 'accountant' ? 'email' : '', it: it, mode: rev ? 'revert' : 'change', audit: rev ? rev.id : null, value: rev ? plain(it.u, rev.new_n) : '', revTxt: rev ? (rev.ver ? 'версия v' + rev.ver + ', ' : '') + rev.at : '', reason: '', when: 'now', at: '', big: false, minAt: null, back: focusBack || document.activeElement };
    step1();
  }
  function step1() {
    var it = E.it, isRev = E.mode === 'revert';
    var body = '<div class="vsprc-dlg"><p class="vsprc-cur">Сейчас: <b>' + esc(it.txt) + '</b> ' + q('value') + '</p>' +
      (isRev ? '<p class="vsprc-cur">Вернуть значение: <b>' + esc(human(E.value)) + ' ' + esc(it.ut) + '</b> (' + esc(E.revTxt) + ') ' + q('revert') + '</p>'
             : '<div class="vsl-field"><label class="vsl-label" for="pNew">Новое значение' + (it.ut ? ', ' + esc(it.ut) : '') + ' ' + q('change') + '</label><input id="pNew" class="vsl-input" inputmode="decimal" autocomplete="off" maxlength="14" value="' + esc(human(E.value)) + '" placeholder="' + esc(human(it.val)) + '"></div>') +
      '<div class="vsl-field"><label class="vsl-label" for="pWhy">Причина (обязательно) ' + q('reason') + '</label><textarea id="pWhy" class="vsl-textarea" rows="2" maxlength="500">' + esc(E.reason) + '</textarea></div>' +
      '<div class="vsl-field"><span class="vsl-label">Когда вступает ' + q('when') + '</span><div class="vsl-seg vsprc-when" role="tablist" aria-label="Когда вступает">' +
      '<button type="button" class="vsl-seg__b" role="tab" data-tab="now">Сейчас</button><button type="button" class="vsl-seg__b" role="tab" data-tab="at">Запланировать</button></div>' +
      '<label class="vsl-sr" for="pAt">Дата и время по Москве</label><input type="datetime-local" id="pAt" class="vsl-input" value="' + esc(E.at) + '"' + (E.when === 'at' ? '' : ' hidden') + '><small class="vsprc-small" id="pAtNote">' + (E.when === 'at' ? 'Время — по Москве.' : '') + '</small></div>' +
      '<div class="vsprc-prev" id="pPrev" aria-live="polite">' + (E.value ? 'Считаем оценку…' : 'Введите новое значение — покажем оценку.') + '</div>' +
      '<p class="vsprc-small">Уже созданные заказы не пересчитываются ' + q('orders') + '</p><p class="vsl-err" id="pErr" role="alert" hidden></p></div>';
    var d = V.dialog(isRev ? 'Вернуть версию: ' + it.t : 'Изменить: ' + it.t, '', body, V.CANCEL + '<button type="button" class="vsl-btn vsl-btn--main" data-go>Проверить</button>', { returnFocus: E.back });
    d.querySelector('.vsl-dlg__box').classList.add('vsprc-box');
    var ff = d.querySelector('#pNew') || d.querySelector('#pWhy'); if (ff) ff.focus();
    var seg = d.querySelector('.vsprc-when'), at = d.querySelector('#pAt'), inp = d.querySelector('#pNew'), why = d.querySelector('#pWhy');
    V.paintSeg(seg, E.when);
    V.bindSeg(seg, function (k) { E.when = k; V.paintSeg(seg, k); at.hidden = k !== 'at'; d.querySelector('#pAtNote').textContent = k === 'at' ? 'Время — по Москве.' + (E.minAt ? ' Не раньше ' + dt(E.minAt) + '.' : '') : ''; if (k === 'at' && !at.value && E.minAt) at.value = E.minAt; E.at = at.value; preview(); });
    at.addEventListener('change', function () { E.at = at.value; });
    why.addEventListener('input', function () { E.reason = why.value; });
    if (inp) inp.addEventListener('input', function () { E.value = inp.value.replace(/\s/g, '').replace(',', '.'); clearTimeout(prevT); prevT = setTimeout(preview, 350); });
    d.querySelector('[data-go]').addEventListener('click', function () { check(d); });
    if (E.value) preview();
  }
  function preview() {
    var box = document.getElementById('pPrev'); if (!box || !E) return;
    if (!E.value) { box.textContent = 'Введите новое значение — покажем оценку.'; return; }
    var seq = ++prevSeq;
    api(qs({ action: 'preview', id: E.it.id, value: E.value })).then(function (res) {
      if (seq !== prevSeq || !document.getElementById('pPrev')) return;
      if (!res.ok) { box.innerHTML = '<span class="vsl-err">' + esc(err(res)) + '</span>'; E.big = false; return; }
      var p = res.data, im = p.impact || {};
      E.big = !!p.big || S.data.me.role === 'accountant'; E.minAt = p.min_at || null; E.same = !!p.same;
      var h = '<div class="vsprc-prev__h">Было <b>' + esc(p.old) + '</b> → станет <b>' + esc(p.new) + '</b>' + (p.diff_pct != null ? ' <span class="vsl-st ' + (p.diff_pct >= 0 ? 'vsl-st--warn' : 'vsl-st--info') + '">' + (p.diff_pct > 0 ? '+' : '') + p.diff_pct + ' %</span>' : '') + ' ' + q('preview') + '</div>';
      if (p.same) h += '<p class="vsl-err">Это то же значение, что сейчас.</p>';
      if (im.ok) h += '<p>' + esc(im.period) + ': ' + V.num(im.count) + ' ' + esc(im.what) + ' на <b>' + esc(im.old_sum) + '</b> → по новой цене ≈ <b>' + esc(im.new_sum) + '</b> (' + esc(im.diff) + ')</p><p class="vsprc-small">' + esc(im.note) + '</p>';
      else if (im.why) h += '<p class="vsprc-small">' + esc(im.why) + '</p>';
      if (p.big) h += '<div class="vsl-note vsl-note--warn vsprc-big"><span>Крупное изменение — понадобится пароль или код из письма. ' + q('big') + '</span></div>';
      if (p.worse && p.notice_days && p.min_at) {
        h += '<div class="vsl-note vsl-note--warn"><span>Условия ухудшаются: по правилам — предупреждение за ' + p.notice_days + ' дн. Вступит не раньше ' + esc(dt(p.min_at)) + ' (МСК). ' + q('when') + '</span></div>';
        if (E.when !== 'at') { var sb = document.querySelector('.vsprc-when [data-tab="at"]'); if (sb) sb.click(); }
      }
      box.innerHTML = h;
    });
  }
  function check(d) {
    var e = d.querySelector('#pErr'); e.hidden = true;
    var why = (E.reason || '').trim();
    function bad(t, el) { e.textContent = t; e.hidden = false; if (el) { el.setAttribute('aria-invalid', 'true'); el.focus(); } }
    if (E.mode === 'change' && !/^\d{1,9}(\.\d{1,3})?$/.test(E.value)) return bad('Введите число, например 1250 или 2,8', d.querySelector('#pNew'));
    if (E.same) return bad('Это то же значение, что сейчас');
    if (why.length < 5) return bad('Напишите причину — хотя бы несколько слов', d.querySelector('#pWhy'));
    if (E.when === 'at' && !E.at) return bad('Укажите дату и время вступления', d.querySelector('#pAt'));
    step2();
  }
  function step2(reauthOnly) {
    var it = E.it, isRev = E.mode === 'revert';
    var body = '<div class="vsprc-dlg"><dl class="vsprc-dl"><dt>Цена</dt><dd>' + esc(it.t) + '</dd><dt>Было</dt><dd>' + esc(it.txt) + '</dd><dt>Станет</dt><dd><b>' + esc(human(E.value)) + ' ' + esc(it.ut) + '</b></dd>' +
      '<dt>Когда</dt><dd>' + (E.when === 'at' ? esc(dt(E.at)) + ' (МСК)' : 'сразу, для новых заказов') + '</dd><dt>Причина</dt><dd>' + esc(E.reason.trim()) + '</dd></dl>' +
      (E.big || reauthOnly ? reauthBox() : '') +
      '<p class="vsprc-small">Оплаченные и созданные заказы сохранят свою цену. Запись попадёт в историю и ленту.</p><p class="vsl-err" id="pErr2" role="alert" hidden></p></div>';
    var d = V.dialog(isRev ? 'Подтвердите возврат версии' : 'Подтвердите изменение', '', body,
      '<button type="button" class="vsl-btn vsl-btn--ghost" data-back>Назад</button><button type="button" class="vsl-btn vsl-btn--main" data-go>' + (E.when === 'at' ? 'Запланировать' : 'Сохранить цену') + '</button>', { returnFocus: E.back });
    d.querySelector('.vsl-dlg__box').classList.add('vsprc-box');
    d.querySelector('[data-back]').addEventListener('click', step1);
    var fp = d.querySelector('#pPw'); if (fp) fp.focus();
    bindReauth(d, function () { return { id: it.id, value: isRev ? undefined : E.value, audit_id: isRev ? E.audit : undefined, when: E.when, at: E.when === 'at' ? E.at.replace('T', ' ') : '' }; });
    d.querySelector('[data-go]').addEventListener('click', function () { save(d); });
  }
  function reauthBox() {
    return '<div class="vsprc-re" data-re><div class="vsl-label">Второе подтверждение ' + q('big') + '</div><div class="vsl-seg vsprc-rem" role="tablist" aria-label="Способ подтверждения">' +
      (S.data.me.role === 'accountant' ? '' : '<button type="button" class="vsl-seg__b" role="tab" data-tab="password">Пароль</button>') + '<button type="button" class="vsl-seg__b" role="tab" data-tab="email">Код на e-mail</button></div>' +   // Бухгалтер — только код из письма
      '<div data-m="password"><label class="vsl-sr" for="pPw">Пароль от админки</label><input type="password" id="pPw" class="vsl-input" autocomplete="current-password" maxlength="200" placeholder="Пароль от админки"></div>' +
      '<div data-m="email" hidden><div class="vsprc-code"><label class="vsl-sr" for="pCode">Код из письма</label><input id="pCode" class="vsl-input" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="6 цифр">' +
      '<button type="button" class="vsl-btn vsl-btn--sm" data-send>Отправить код</button></div><small class="vsprc-small" data-sent></small></div></div>';
  }
  function bindReauth(d, params) {
    var box = d.querySelector('[data-re]'); if (!box) return;
    var seg = box.querySelector('.vsprc-rem'); E.rm = S.data.me.role === 'accountant' ? 'email' : (E.rm || 'password');
    function pick(k) { E.rm = k; V.paintSeg(seg, k); box.querySelectorAll('[data-m]').forEach(function (x) { x.hidden = x.getAttribute('data-m') !== k; }); }
    pick(E.rm); V.bindSeg(seg, pick);
    box.querySelector('[data-send]').addEventListener('click', function (ev) {
      var b = ev.currentTarget; b.disabled = true;
      var p = params(); p.action = 'email_code';
      api('', p).then(function (res) {
        b.disabled = false;
        if (!res.ok) return V.toast(err(res, { NO_EMAIL: 'У вашей учётной записи нет e-mail — подтвердите паролем', NO_MAIL: 'Почта сайта не настроена — подтвердите паролем' }), true);
        box.querySelector('[data-sent]').textContent = 'Код отправлен на ' + (res.data.sent_to || 'вашу почту') + '. Действует 10 минут.';
        b.textContent = 'Отправить ещё раз';
      });
    });
  }
  function reauthData(d) {
    var box = d.querySelector('[data-re]'); if (!box) return null;
    if (E.rm === 'email') return { method: 'email', code: (box.querySelector('#pCode').value || '').replace(/\D/g, '') };
    return { method: 'password', password: box.querySelector('#pPw').value || '' };
  }
  function save(d) {
    var e = d.querySelector('#pErr2'); e.hidden = true;
    var it = E.it, ra = reauthData(d);
    if (ra && ra.method === 'password' && !ra.password) { e.textContent = 'Введите пароль от админки'; e.hidden = false; return; }
    if (ra && ra.method === 'email' && ra.code.length !== 6) { e.textContent = 'Введите 6 цифр из письма'; e.hidden = false; return; }
    var body = { action: E.mode, id: it.id, reason: E.reason.trim(), when: E.when, at: E.when === 'at' ? E.at.replace('T', ' ') : '', expect: it.n };
    if (E.mode === 'revert') body.audit_id = E.audit; else body.value = E.value;
    if (ra) body.reauth = ra;
    V.busy(d, true);
    api('', body).then(function (res) {
      V.busy(d, false);
      if (res.ok) {
        V.closeDialog();
        V.toast(res.data.scheduled ? 'Запланировано на ' + res.data.at + ' (МСК)' : 'Готово. Новая цена действует для новых заказов');
        E = null; return load(true);
      }
      var c = V.errCode(res), m = (res.data && res.data.error) || {};
      if (c === 'REAUTH') { E.big = true; return step2(true); }
      if (c === 'NOTICE') { E.when = 'at'; E.minAt = (m.details && m.details.min_at) || null; E.at = E.minAt || ''; step1(); var x = document.getElementById('pErr'); if (x) { x.textContent = m.message || 'Нужно запланировать позже'; x.hidden = false; } return; }
      if (c === 'CHANGED') { V.closeDialog(); V.toast('Цену только что изменили — список обновлён, откройте окно заново', true); return load(true); }
      e.textContent = err(res, { REAUTH_BAD: 'Пароль или код не подошёл', CODE_EXPIRED: 'Код устарел — запросите новый', RATE_LIMIT: 'Слишком много попыток. Подождите 15 минут' }); e.hidden = false;
    });
  }

  /* ---------- история цены ---------- */
  function openHist(id, focusBack) {
    var it = S.items[id]; if (!it) return;
    var d = V.dialog('История: ' + it.t, '', '<div class="vsprc-dlg" id="hBody"><div class="vsl-skel" style="height:60px"></div></div>', '<button type="button" class="vsl-btn" data-dlg-x>Закрыть</button>', { returnFocus: focusBack });
    d.querySelector('.vsl-dlg__box').classList.add('vsprc-box', 'vsprc-wide');
    api(qs({ action: 'history', id: id })).then(function (res) {
      var b = document.getElementById('hBody'); if (!b) return;
      if (!res.ok) return fail(res, b);
      var r = res.data, can = r.can_edit && !r.pending;
      var h = '<p class="vsprc-cur">Сейчас: <b>' + esc(r.item.txt) + '</b> ' + q('history') + '</p>';
      if (r.pending) h += '<div class="vsl-note vsl-note--info"><span>Есть запланированное изменение — возврат версии станет доступен после его отмены или вступления.</span><button type="button" class="vsl-btn vsl-btn--sm" data-go-tab="scheduled" data-dlg-x>Запланировано</button></div>';
      if (!r.rows.length) h += '<div class="vsl-empty"><b>Изменений ещё не было</b><span>Значение взято из конфига сайта.</span></div>';
      else h += '<ol class="vsprc-hist">' + r.rows.map(function (x) {
        var canRev = can && x.new_n != null && x.new_n !== r.item.n && ['change', 'revert', 'apply', 'external'].indexOf(x.kind) > -1;
        return '<li>' + hrow(x, true) + (canRev ? '<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-rev="' + x.id + '">Вернуть эту версию</button>' : '') + '</li>';
      }).join('') + '</ol>';
      if (S.data.me.can_export && r.rows.length) h += '<p><a class="vsl-btn vsl-btn--sm vsl-btn--ghost" href="' + esc(API + '?' + qs({ action: 'export', item: id })) + '">Скачать историю этой цены (XLSX)</a> ' + q('xlsx') + '</p>';
      b.innerHTML = h;
      b.querySelectorAll('[data-rev]').forEach(function (btn) {
        btn.addEventListener('click', function () { var rid = +btn.getAttribute('data-rev'), row = r.rows.filter(function (x) { return x.id === rid; })[0]; if (row) openEdit(id, row, focusBack); });
      });
      b.querySelectorAll('[data-go-tab]').forEach(function (btn) { btn.addEventListener('click', function () { go(btn.getAttribute('data-go-tab')); }); });
    });
  }
  function hrow(x, inItem) {
    var st = { change: 'vsl-st--neu', revert: 'vsl-st--info', apply: 'vsl-st--ok', schedule: 'vsl-st--warn', cancel: 'vsl-st--bad', setting: 'vsl-st--neu', external: 'vsl-st--neu' }[x.kind] || 'vsl-st--neu';
    var state = x.kind === 'schedule' ? ({ pending: ' · ждёт ' + (x.eff || ''), applied: ' · вступило', cancelled: ' · отменено' }[x.state] || '') : '';
    var title = inItem ? '' : (x.item && S.items[x.item] ? '<button type="button" class="vsprc-link" data-act="hist" data-id="' + esc(x.item) + '">' + esc(x.title) + '</button>' : '<span class="vsprc-t">' + esc(x.title) + '</span>');
    return '<div class="vsprc-h1">' + (x.ver ? '<b>v' + x.ver + '</b> ' : '') + '<span class="vsl-st ' + st + '">' + esc(x.kind_txt + state) + '</span>' + (x.kind === 'external' ? ' ' + q('external') : '') +
      ' <span class="vsprc-small">' + esc(x.at) + ' · ' + esc(x.who) + (x.role ? ' (' + esc(x.role) + ')' : '') + (x.reauth ? ' · подтверждено: ' + esc(x.reauth) : '') + '</span></div>' + title +
      '<div class="vsprc-h2">' + esc(x.old) + ' → <b>' + esc(x.new) + '</b>' + (x.eff && x.kind === 'schedule' ? ' <span class="vsprc-small">с ' + esc(x.eff) + '</span>' : '') + '</div>' +
      (x.reason ? '<div class="vsprc-why">«' + esc(x.reason) + '»</div>' : '');
  }

  /* ---------- лента ---------- */
  function feedTab(b) {
    var f = S.feed.f, me = S.data.me;
    b.innerHTML = '<div class="vsl-panel"><div class="vsprc-list__h"><h2 class="vsl-h2">Лента изменений ' + q('feed') + '</h2></div><div class="vsprc-filters">' +
      '<label class="vsl-sr" for="fG">Группа</label><select id="fG" class="vsl-select"><option value="">Все группы</option>' + S.data.groups.map(function (g) { return '<option value="' + esc(g.g) + '"' + (f.grp === g.g ? ' selected' : '') + '>' + esc(g.title) + '</option>'; }).join('') +
      (me.can_settings ? '<option value="settings"' + (f.grp === 'settings' ? ' selected' : '') + '>Настройки раздела</option>' : '') + '</select>' +
      '<label class="vsl-sr" for="fK">Действие</label><select id="fK" class="vsl-select"><option value="">Все действия</option>' +
      [['change', 'Изменения'], ['revert', 'Возвраты версий'], ['schedule', 'Запланировано'], ['apply', 'Вступило по расписанию'], ['cancel', 'Отмены'], ['external', 'Из других разделов'], ['setting', 'Настройки']].map(function (k) {
        return '<option value="' + k[0] + '"' + (f.kind === k[0] ? ' selected' : '') + '>' + k[1] + '</option>'; }).join('') + '</select>' +
      '<div class="vsl-seg vsprc-per" role="tablist" aria-label="Период">' + [['7', '7 дней'], ['30', '30 дней'], ['90', '90 дней'], ['all', 'Всё']].map(function (p) { return '<button type="button" class="vsl-seg__b" role="tab" data-tab="' + p[0] + '">' + p[1] + '</button>'; }).join('') + '</div>' +
      '<label class="vsl-sr" for="fQ">Поиск</label><input type="search" id="fQ" class="vsl-input" placeholder="Слово из причины или названия" maxlength="60" value="' + esc(f.q) + '">' +
      (me.can_export ? '<a class="vsl-btn vsl-btn--ghost" id="fX" href="#">Скачать XLSX</a>' + q('xlsx') : '') + '</div><div id="fRows"></div></div>';
    var per = b.querySelector('.vsprc-per'); V.paintSeg(per, f.per);
    V.bindSeg(per, function (k) { f.per = k; V.paintSeg(per, k); feedLoad(); });
    b.querySelector('#fG').addEventListener('change', function (e) { f.grp = e.target.value; feedLoad(); });
    b.querySelector('#fK').addEventListener('change', function (e) { f.kind = e.target.value; feedLoad(); });
    var tm = 0; b.querySelector('#fQ').addEventListener('input', function (e) { clearTimeout(tm); tm = setTimeout(function () { f.q = e.target.value.trim(); feedLoad(); }, 350); });
    feedLoad();
  }
  function feedParams(extra) {
    var f = S.feed.f, p = { grp: f.grp, kind: f.kind, q: f.q };
    if (f.per !== 'all') { var d = new Date(Date.now() - (+f.per) * 864e5); p.from = d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
    for (var k in extra) if (Object.prototype.hasOwnProperty.call(extra, k)) p[k] = extra[k];
    return p;
  }
  function feedLoad(more) {
    var box = document.getElementById('fRows'); if (!box || S.feed.busy) return;
    var x = document.getElementById('fX'); if (x) x.setAttribute('href', API + '?' + qs(feedParams({ action: 'export' })));
    S.feed.busy = true; if (!more) box.innerHTML = '<div class="vsl-skel" style="height:80px"></div>';
    api(qs(feedParams({ action: 'feed', before: more ? S.feed.next : '' }))).then(function (res) {
      S.feed.busy = false;
      if (!res.ok) return fail(res, box);
      S.feed.rows = more ? S.feed.rows.concat(res.data.rows) : res.data.rows; S.feed.next = res.data.next;
      box.innerHTML = !S.feed.rows.length ? '<div class="vsl-empty"><b>Записей нет</b><span>Измените фильтры или период.</span></div>'
        : '<ol class="vsprc-hist">' + S.feed.rows.map(function (r) { return '<li>' + hrow(r, false) + '</li>'; }).join('') + '</ol>' +
          (S.feed.next ? '<button type="button" class="vsl-btn vsl-btn--ghost vsprc-more" data-act="more">Показать ещё</button>' : '');
    });
  }

  /* ---------- запланировано ---------- */
  function schedTab(b) {
    b.innerHTML = '<div class="vsl-panel"><div class="vsprc-list__h"><h2 class="vsl-h2">Запланированные изменения ' + q('scheduled') + '</h2></div><div id="sRows"><div class="vsl-skel" style="height:80px"></div></div></div>';
    api('action=scheduled').then(function (res) {
      var box = document.getElementById('sRows'); if (!box) return;
      if (!res.ok) return fail(res, box);
      S.sched = res.data.rows;
      box.innerHTML = !S.sched.length ? '<div class="vsl-empty"><b>Ничего не запланировано</b><span>Запланировать можно в окне «Изменить» → «Запланировать».</span><button type="button" class="vsl-btn vsl-btn--sm" data-go-tab="prices">К ценам</button></div>'
        : '<ol class="vsprc-hist">' + S.sched.map(function (r) {
          return '<li>' + hrow(r, false) + (S.data.me.can_edit ? '<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-act="cancel" data-sid="' + r.id + '">Отменить</button>' : '') + '</li>'; }).join('') + '</ol>';
    });
  }
  function openCancel(sid, back) {
    var r = (S.sched || []).filter(function (x) { return x.id === sid; })[0]; if (!r) return;
    var d = V.dialog('Отменить запланированное', '', '<div class="vsprc-dlg"><p class="vsprc-cur">' + esc(r.title) + ': ' + esc(r.old) + ' → <b>' + esc(r.new) + '</b>, с ' + esc(r.eff || '') + '</p>' +
      '<div class="vsl-field"><label class="vsl-label" for="cWhy">Причина отмены (обязательно)</label><textarea id="cWhy" class="vsl-textarea" rows="2" maxlength="500"></textarea></div>' +
      '<p class="vsprc-small">Запись не удаляется: в истории останутся и план, и отмена.</p><p class="vsl-err" id="cErr" role="alert" hidden></p></div>',
      '<button type="button" class="vsl-btn" data-dlg-x>Не отменять</button><button type="button" class="vsl-btn vsl-btn--main" data-go>Отменить изменение</button>', { returnFocus: back });
    d.querySelector('[data-go]').addEventListener('click', function () {
      var why = d.querySelector('#cWhy').value.trim(), e = d.querySelector('#cErr');
      if (why.length < 5) { e.textContent = 'Напишите причину — хотя бы несколько слов'; e.hidden = false; return; }
      V.busy(d, true);
      api('', { action: 'cancel', schedule_id: sid, reason: why }).then(function (res) {
        V.busy(d, false);
        if (!res.ok) { e.textContent = err(res, { ALREADY_CLOSED: 'Это изменение уже вступило или отменено' }); e.hidden = false; return; }
        V.closeDialog(); V.toast('Запланированное изменение отменено'); S.tab = 'scheduled'; load(true);
      });
    });
  }

  /* ---------- настройки (Владелец) ---------- */
  function settingsTab(b) {
    var st = S.data.settings, miss = S.data.missing || [];
    b.innerHTML = '<div class="vsl-panel"><h2 class="vsl-h2">Доступ ' + q('settings') + '</h2><p><b>Бухгалтер меняет цены</b> ' + q('acc_edit') + '</p><p class="vsprc-small">Как Владелец: с причиной и кодом из письма на каждое изменение; история «было → стало», журнал Владельца и уведомление Владельцу. Переключатель снят 17.10.</p></div>' +
      '<div class="vsl-panel"><h2 class="vsl-h2">Крупное изменение ' + q('limits') + '</h2><p>Второе подтверждение нужно, если цена меняется больше чем на <b>' + st.big_pct + ' %</b> или на <b>' + V.num(st.big_rub) + ' ₽</b> и более (ВикКойны — от ' + V.num(st.big_rub) + ').</p></div>' +
      '<div class="vsl-panel"><h2 class="vsl-h2">Журнал ' + q('verify') + '</h2><p class="vsprc-small">Записи журнала нельзя изменить или удалить — ни в разделе, ни в базе.</p><div class="vsprc-links"><button type="button" class="vsl-btn" data-act="verify">Проверить журнал</button></div><div id="sVer" aria-live="polite"></div></div>' +
      '<div class="vsl-panel"><h2 class="vsl-h2">Не найдено в конфиге ' + q('missing') + '</h2>' + (miss.length ? '<ul class="vsprc-miss">' + miss.map(function (m) { return '<li><code>' + esc(m) + '</code></li>'; }).join('') + '</ul>' : '<p class="vsprc-small">Все описанные цены найдены.</p>') + '</div>';
  }
  function verify(btn) {
    btn.disabled = true; var box = document.getElementById('sVer'); box.textContent = 'Проверяем…';
    api('', { action: 'verify' }).then(function (res) {
      btn.disabled = false;
      if (!res.ok) { box.textContent = err(res); return; }
      var r = res.data;
      box.innerHTML = r.ok ? '<div class="vsl-note vsl-note--info"><span>Журнал цел: подписанных записей ' + V.num(r.signed) + ', записей других разделов без подписи ' + V.num(r.unsigned) + '.</span></div>'
        : '<div class="vsl-note vsl-note--warn"><span>' + esc(r.why) + '. Сообщите программисту и сохраните выгрузку XLSX.</span></div>';
    });
  }

  /* ---------- клики ---------- */
  root.addEventListener('click', function (e) {
    var t = e.target.closest('[data-go-tab],[data-g],[data-act]'); if (!t || !root.contains(t)) return;
    if (t.hasAttribute('data-go-tab')) { go(t.getAttribute('data-go-tab')); return; }
    if (t.hasAttribute('data-g')) { S.g = t.getAttribute('data-g'); S.q = ''; var qi = document.getElementById('vsprcQ'); if (qi) qi.value = ''; paintTree(root); items(); return; }
    var a = t.getAttribute('data-act');
    if (a === 'edit') openEdit(t.getAttribute('data-id'), null, t);
    else if (a === 'hist') openHist(t.getAttribute('data-id'), t);
    else if (a === 'more') feedLoad(true);
    else if (a === 'cancel') openCancel(+t.getAttribute('data-sid'), t);
    else if (a === 'verify') verify(t);
    else if (a === 'reload') load();
  });
  load();
})();

  }
  function expiry(env) {
    var window = env.window, document = env.document, location = env.location, routeTab = env.routeTab;
    /* ВикСейл Admin — «ВикКойны → Сроки действия» (пакет 50 v1.0, 16.10.2026). Модуль на window.VSL (ядро ЛК), без библиотек, CSP-safe.
   Сроки (дни) ЧИТАЕТ и МЕНЯЕТ через API пакета 46 (/api/v7/admin/prices: tree / change) — одна история цен и сроков (vs_settings_audit).
   Выключатели напоминаний и отчёт «Истекло за месяц» — /api/v7/admin/coin-expiry. Тексты сервера — VSL.esc()/textContent; ссылки — VSL.safeUrl(). */
(function () {
  'use strict';
  var V = window.VSL, root = document.getElementById('vsCe');
  if (!V || !root) return;
  var esc = V.esc;
  var API = V.safeUrl(root.getAttribute('data-api') || '') || '/admin2/api/coin-expiry';
  var PAPI = V.safeUrl(root.getAttribute('data-prices-api') || '') || '/admin2/api/prices';
  var HELP = V.safeUrl(root.getAttribute('data-help') || '') || '/admin2/help/coin-expiry.html';
  var PRICES = '/admin2/?s=prices';
  var S = { tab: 'terms', items: null, me: null, flags: null, canFlags: false, rep: null, month: '', err: '' };
  var TABS = [['terms', 'Сроки по видам'], ['remind', 'Напоминания'], ['report', 'Истекло за месяц']];

  /* Виды начислений → ключи tariff() (в каталоге пакета 46 id = 'cfg:' + путь). rec — решение пакета 50. */
  var KINDS = [
    { id: 'bonuses.newcomer.on_register.ttl_days', amt: 'bonuses.newcomer.on_register.amount', t: 'Подарок новичку', w: 'за подтверждение телефона', rec: 30 },
    { id: 'bonuses.referral.invitee_on_register.ttl_days', amt: 'bonuses.referral.invitee_on_register.amount', t: 'По промокоду друга', w: 'новичку сразу, вместе с подарком', rec: 30 },
    { id: 'bonuses.newcomer.on_first_listing.ttl_days', amt: 'bonuses.newcomer.on_first_listing.amount', t: 'За первое объявление', w: 'после модерации', rec: 30 },
    { id: 'useful_actions.ttl_days', amt: 'useful_actions.monthly_cap', amtTxt: 'до {n} в месяц', t: 'За объявления с фото, профиль, быстрые ответы', w: 'полезные действия', rec: 30 },
    { id: 'social.reward_ttl_days', amt: 'social.reward_amount', t: 'За привязку ВКонтакте и Telegram', w: 'за каждую сеть один раз', rec: 30 },
    { id: 'vip_program.coins_ttl_days', amt: 'vip_program.monthly_coins', t: 'VIP-клиентам каждый месяц', w: 'программа VIP-клиентов', rec: 35 },
    { id: 'bonuses.referral.inviter.ttl_days', amt: 'bonuses.referral.inviter.amount', t: 'За приглашённого друга', w: 'пригласившему, не больше 10 в месяц', rec: 30 },
    { id: 'wallet.topup_bonus_days', t: 'ВикКойны за пополнение Кошелька', w: 'подарок +5/+10 %; сами деньги срока не имеют', rec: 90 },
    { id: 'listing_media.photo_coins_days', t: 'Подарок к пакету фото', w: 'к покупке — не сокращаем', rec: 90 },
    { id: 'bonuses.default_days', t: 'Если срок не указан', w: 'акции, подарок к оплате', rec: 30 }
  ];
  var START = [   // «Стартовый период»: в эти даты новые начисления этих видов действуют не меньше указанного
    { id: 'bonuses.start_period.ttl.welcome_register', t: 'Подарок новичку', w: 'в стартовый период', rec: 60 },
    { id: 'bonuses.start_period.ttl.referral_invitee', t: 'По промокоду друга', w: 'в стартовый период', rec: 60 },
    { id: 'bonuses.start_period.ttl.welcome_listing', t: 'За первое объявление', w: 'в стартовый период', rec: 60 },
    { id: 'bonuses.start_period.ttl.referral_inviter', t: 'За приглашённого друга', w: 'в стартовый период', rec: 60 }
  ];
  var REMIND = [
    { id: 'bonuses.expiry.notice_days.0', t: 'Первое напоминание', w: 'за сколько дней до окончания срока', rec: 7 },
    { id: 'bonuses.expiry.notice_days.1', t: 'Второе напоминание', w: 'за сколько дней (1 — накануне)', rec: 1 },
    { id: 'bonuses.expiry.banner_days', t: 'Плашка в Кошельке и оплате', w: 'показывать за столько дней', rec: 7 },
    { id: 'bonuses.expiry.min_amount', t: 'Не напоминать о сумме меньше', w: 'ВикКойнов', rec: 10, unit: 'coins' },
    { id: 'bonuses.expiry.restore_min_days', t: 'Вернулись после отказа от услуги', w: 'действуют не меньше, дней', rec: 7 },
    { id: 'bonuses.expiry.cap', t: 'Потолок подарочных ВикКойнов', w: 'работает, только если включён выключатель «Потолок»', rec: 1000, unit: 'coins' }
  ];

  V.hints({
    'ce-what': ['Срок действия ВикКойнов', 'У каждого начисления свой срок. Он записывается в начисление в момент выдачи, поэтому новый срок действует только для новых начислений — у уже выданных ВикКойнов срок не меняется.', HELP],
    'ce-edit': ['Как поменять срок', '1. Нажмите «Изменить». 2. Введите число дней и причину. 3. Если срок становится короче, по правилам о нём предупреждают за 15 дней — выберите дату вступления. 4. Сохраните. Изменение попадёт в историю раздела «Цены и тарифы».', HELP],
    'ce-remind': ['Напоминания', 'В Профиле напоминание приходит всегда — это сведения о вашем счёте. Копия на e-mail — только тем, кто согласился получать рассылки. В день — не больше одного сообщения.', HELP],
    'ce-report': ['Отчёт «Истекло за месяц»', 'Сколько ВикКойнов начислили, сколько оплатили ими услуги и у скольких закончился срок. «Использовано» — доля ВикКойнов из партий, чей срок закончился в этом месяце, которую люди успели применить. Только суммы, без имён.', HELP],
    'ce-start': ['Стартовый период', 'Первые месяцы после запуска подарки действуют дольше — чтобы люди успели зайти и попробовать. Суммы не меняются. В даты периода новые начисления получают срок не меньше указанного здесь; после даты окончания — сами собой обычные сроки. Уже выданные ВикКойны свой срок сохраняют.', HELP],
    'ce-cap': ['Потолок', 'Если включён: подарочных ВикКойнов у человека не может быть больше потолка. Начисление сверх потолка уменьшается до остатка или не делается; человек заранее видит «у вас 950 из 1 000». ВикКойны за пополнение и компенсации в потолок не входят.', HELP],
    'ce-live': ['Сейчас действуют', 'Остаток всех действующих ВикКойнов по дате окончания. Это обещанная скидка, не деньги: вывести их нельзя, оплатить можно не больше половины цены.', HELP]
  });

  function n(x) { return V.num(Math.round(Number(x) || 0)); }
  function days(x) { x = Number(x) || 0; return V.num(x) + ' ' + V.pl(x, 'день', 'дня', 'дней'); }
  /* VSL.api не бросает ошибку: ответ {ok, status, data}. Здесь неудача → reject с тем же объектом (для V.errCode / V.msg). */
  function api(url, body) { return V.api(url, body).then(function (r) { if (!r || !r.ok) throw r || {}; return r.data || {}; }); }
  function msgOf(r) { return V.msg(r); }

  /* ---------- загрузка ---------- */
  function loadTree() {
    return api(PAPI + '?action=tree').then(function (d) {
      var map = {};
      (d.groups || []).forEach(function (g) { (g.items || []).forEach(function (it) { map[it.id] = it; }); });
      S.items = map; S.me = d.me || {};
    });
  }
  function loadFlags() { return api(API + '?action=flags').then(function (d) { S.flags = d.flags || []; S.canFlags = !!d.can_edit; S.start = d.start || {}; }); }
  function loadReport() { return api(API + '?action=report&month=' + encodeURIComponent(S.month)).then(function (d) { S.rep = d; }); }
  function months() {
    var out = [], d = new Date(); d.setDate(1);
    for (var i = 0; i < 12; i++) { var y = d.getFullYear(), m = d.getMonth() + 1; out.push(y + '-' + (m < 10 ? '0' : '') + m); d.setMonth(d.getMonth() - 1); }
    return out;
  }
  var MN = ['январь', 'февраль', 'март', 'апрель', 'май', 'июнь', 'июль', 'август', 'сентябрь', 'октябрь', 'ноябрь', 'декабрь'];
  function monthTxt(s) { var p = String(s).split('-'); return MN[(+p[1] || 1) - 1] + ' ' + p[0]; }

  /* ---------- оболочка ---------- */
  function paint() {
    var h = '<div class="vsl-top"><div><h1 class="vsl-h1">Сроки действия ВикКойнов ' + V.q('ce-what', 'Что это') + '</h1>' +
      '<p class="vsl-sub">Сколько живут ВикКойны каждого вида, напоминания и отчёт. Учёт один — ТЗ v7; здесь только настройки и цифры.</p></div>' +
      '<a class="vsl-link" href="' + esc(HELP) + '">Инструкция</a></div>' +
      '<div class="vsl-seg" role="tablist" aria-label="Разделы">' + TABS.map(function (t) {
        return '<button type="button" class="vsl-seg__b" role="tab" data-tab="' + t[0] + '" aria-selected="' + (S.tab === t[0]) + '">' + esc(t[1]) + '</button>';
      }).join('') + '</div><div data-body></div>';
    root.innerHTML = h;
    V.bindSeg(root.querySelector('.vsl-seg'), function (t) { S.tab = t; routeTab(t); V.paintSeg(root.querySelector('.vsl-seg'), t); body(); });
    body();
  }
  function body() {
    var b = root.querySelector('[data-body]');
    if (S.tab === 'report') return report(b);
    if (!S.items) { b.innerHTML = '<div class="vsl-skel"></div><div class="vsl-skel"></div>'; loadTree().then(body, function (e) { b.innerHTML = errBox(msgOf(e)); }); return; }
    if (S.tab === 'remind') return remind(b);
    terms(b);
  }
  function errBox(t) { return '<div class="vsl-note vsl-note--warn" role="alert"><div>' + esc(t) + '</div><button type="button" class="vsl-btn vsl-btn--sm" data-retry>Повторить</button></div>'; }
  root.addEventListener('click', function (e) {
    if (e.target.closest('[data-retry]')) { S.items = null; S.flags = null; S.rep = null; body(); }
  });

  /* ---------- сроки по видам ---------- */
  function rowHtml(k) {
    var it = S.items['cfg:' + k.id], a = k.amt && S.items['cfg:' + k.amt];
    var amt = a && a.n != null ? (k.amtTxt ? k.amtTxt.replace('{n}', n(a.val)) : '+' + n(a.val)) + ' ВикКойнов' : '';
    var h = '<div class="vsl-row vsce-row"><div><div class="vsl-row__t">' + esc(k.t) + (amt ? ' <span class="vsce-amt">' + esc(amt) + '</span>' : '') + '</div>' +
      '<div class="vsl-row__x">' + esc(k.w || '') + '</div>';
    if (!it) return h + '<div class="vsl-row__x"><span class="vsl-st vsl-st--warn">не найдено в настройках — уточнить у программиста (этап 0)</span></div></div></div>';
    if (it.native_conflict || it.n === null) return h + '<div class="vsl-row__x"><span class="vsl-st vsl-st--warn">Требуется сверка настроек. Изменение временно недоступно.</span></div></div></div>';
    var cur = Number(it.val);
    h += '<div class="vsl-row__x">' + (it.last ? 'Изменено ' + esc(it.last.at) + ', ' + esc(it.last.who) : 'Не менялось') +
      (cur !== k.rec ? ' · <span class="vsl-st vsl-st--info">решение пакета 50: ' + esc(days(k.rec)) + '</span>' : '') +
      (it.pending ? ' · <span class="vsl-st vsl-st--warn">с ' + esc(it.pending.at) + ': ' + esc(it.pending.txt) + '</span>' : '') + '</div></div>' +
      '<div class="vsl-row__a"><b class="vsce-val">' + esc(k.unit === 'coins' ? n(cur) + ' ВикКойнов' : days(cur)) + '</b>' +
      (S.me && S.me.can_edit ? '<button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-edit="' + esc(k.id) + '">Изменить</button>' : '') +
      '<a class="vsl-btn vsl-btn--sm vsl-btn--ghost" href="' + esc(PRICES + '&tab=feed&item=' + encodeURIComponent('cfg:' + k.id)) + '">История</a></div></div>';
    return h;
  }
  function startHtml() {
    var f = (S.flags || []).filter(function (x) { return x.key === 'start'; })[0], st = S.start || {};
    var on = !!(f && f.on), dates = st.from && st.to ? 'с ' + V.date(st.from) + ' по ' + V.date(st.to) + ' (не включая)' : 'даты не заданы';
    return '<section class="vsl-panel"><h2 class="vsl-h2">Стартовый период ' + V.q('ce-start', 'Что это') + '</h2>' +
      '<div class="vsl-row"><div><div class="vsl-row__t">' + esc(on ? (st.active ? 'Идёт сейчас' : 'Включён') : 'Выключен') + '</div><div class="vsl-row__x">' + esc(dates) + '</div></div>' +
      '<div class="vsl-row__a"><button type="button" class="vsl-btn vsl-btn--sm vsl-btn--ghost" data-dates' + (S.canFlags ? '' : ' disabled') + '>Изменить даты</button>' +
      '<label class="vsl-switch"><input type="checkbox" role="switch" data-flag="start" aria-label="Стартовый период"' + (on ? ' checked' : '') + (S.canFlags ? '' : ' disabled') + '><i></i></label></div></div>' +
      '<div class="vsl-rows">' + START.map(rowHtml).join('') + '</div></section>';
  }
  function datesDlg() {
    var st = S.start || {};
    var d = V.dialog('Даты стартового периода', esc('По умолчанию — 2 месяца от запуска сайта. Время — московское; день окончания уже не входит.'),
      '<div class="vsl-grid2"><div class="vsl-field"><label class="vsl-label" for="ceFrom">Начало</label><input class="vsl-input" id="ceFrom" type="date" value="' + esc(st.from || '') + '"></div>' +
      '<div class="vsl-field"><label class="vsl-label" for="ceTo">Окончание</label><input class="vsl-input" id="ceTo" type="date" value="' + esc(st.to || '') + '"></div></div>' +
      '<div class="vsl-field"><label class="vsl-label" for="ceDr">Причина (увидят в истории)</label><textarea class="vsl-textarea" id="ceDr" rows="2" maxlength="500"></textarea></div><p class="vsl-err" role="alert" data-err></p>',
      V.CANCEL + '<button type="button" class="vsl-btn vsl-btn--main" data-go>Сохранить</button>');
    d.querySelector('[data-go]').addEventListener('click', function () {
      var from = d.querySelector('#ceFrom').value, to = d.querySelector('#ceTo').value, why = String(d.querySelector('#ceDr').value || '').trim(), err = d.querySelector('[data-err]');
      if (!from || !to || to <= from) { err.textContent = 'Окончание должно быть позже начала'; return; }      // повторено на сервере (BAD_DATES)
      if (why.length < 5) { err.textContent = 'Напишите причину — хотя бы несколько слов'; return; }
      V.busy(d, true);
      api(API, { action: 'dates', from: from, to: to, reason: why }).then(function (r) {
        V.closeDialog(); S.start = { from: r.from, to: r.to, active: r.active }; V.toast('Даты сохранены'); body();
      }, function (e) { V.busy(d, false); err.textContent = msgOf(e); });
    });
  }
  function terms(b) {
    if (!S.flags) { b.innerHTML = '<div class="vsl-skel"></div>'; loadFlags().then(function () { terms(b); }, function (e) { b.innerHTML = errBox(msgOf(e)); }); return; }
    b.innerHTML = '<div class="vsl-note vsl-note--info"><div>Новый срок действует для новых начислений. У уже выданных ВикКойнов срок не меняется — так честно и по правилам.' +
      '<small>Сначала всегда списываются ВикКойны, у которых срок заканчивается раньше. Срок идёт до 23:59 по Москве последнего дня.</small></div></div>' +
      '<section class="vsl-panel"><h2 class="vsl-h2">Сколько действуют ' + V.q('ce-edit', 'Как поменять срок') + '</h2><div class="vsl-rows">' + KINDS.map(rowHtml).join('') + '</div></section>' +
      startHtml() +
      '<p class="vsl-help">За отзывы ВикКойны не начисляются. Деньги на Кошельке срока и потолка не имеют — всё здесь только про ВикКойны. Потолок подарочных ВикКойнов — во вкладке «Напоминания» (выключен, пока не выбран вариант) ' + V.q('ce-cap', 'Как работает потолок') + '.</p>';
  }

  /* ---------- окно изменения срока (через API пакета 46) ---------- */
  function editDlg(id, kinds) {
    var k = kinds.filter(function (x) { return x.id === id; })[0], it = S.items['cfg:' + id]; if (!k || !it) return;
    var unit = k.unit === 'coins' ? 'ВикКойнов' : 'дней';
    var d = V.dialog('Изменить: ' + k.t, esc('Сейчас: ' + (k.unit === 'coins' ? n(it.val) + ' ВикКойнов' : days(it.val)) + '. Новое значение — для новых начислений.'),
      '<div class="vsl-field"><label class="vsl-label" for="ceVal">Новое значение, ' + unit + '</label><input class="vsl-input" id="ceVal" type="text" inputmode="numeric" maxlength="4" autocomplete="off" value="' + esc(it.val) + '"></div>' +
      '<div class="vsl-field"><label class="vsl-label" for="ceWhy">Причина (увидят в истории)</label><textarea class="vsl-textarea" id="ceWhy" rows="2" maxlength="500"></textarea></div>' +
      '<fieldset class="vsl-field vsce-when"><legend class="vsl-label">Когда вступает</legend>' +
      '<label class="vsl-chk"><input type="radio" name="ceWhen" value="now" checked> Сразу</label>' +
      '<label class="vsl-chk"><input type="radio" name="ceWhen" value="at"> С даты</label>' +
      '<input class="vsl-input" id="ceAt" type="datetime-local" aria-label="Дата и время вступления (Москва)" hidden></fieldset>' +
      '<p class="vsl-help">Срок короче — это ухудшение условий: по правилам о нём предупреждают за 15 дней, система сама предложит дату.</p>' +
      '<div class="vsl-field" data-reauth hidden><label class="vsl-label" for="cePw">Пароль администратора — крупное изменение</label><input class="vsl-input" id="cePw" type="password" autocomplete="current-password"></div>' +
      '<p class="vsl-err" role="alert" data-err></p>',
      V.CANCEL + '<button type="button" class="vsl-btn vsl-btn--main" data-go>Сохранить</button>');
    var at = d.querySelector('#ceAt');
    d.addEventListener('change', function (e) { if (e.target.name === 'ceWhen') at.hidden = e.target.value !== 'at'; });
    d.querySelector('[data-go]').addEventListener('click', function () {
      var err = d.querySelector('[data-err]'); err.textContent = '';
      var v = String(d.querySelector('#ceVal').value || '').trim(), why = String(d.querySelector('#ceWhy').value || '').trim();
      var when = (d.querySelector('input[name=ceWhen]:checked') || {}).value === 'at' ? 'at' : 'now';
      if (!/^\d{1,4}$/.test(v) || +v < 1) { err.textContent = 'Введите целое число от 1'; return; }        // проверка повторена на сервере (пакет 46, min/max)
      if (why.length < 5) { err.textContent = 'Напишите причину — хотя бы несколько слов'; return; }
      if (when === 'at' && !at.value) { err.textContent = 'Укажите дату вступления'; return; }
      var payload = { action: 'change', id: 'cfg:' + id, value: v, reason: why, when: when, at: when === 'at' ? at.value : null, expect: it.n };
      var pw = d.querySelector('#cePw'); if (!d.querySelector('[data-reauth]').hidden && pw.value) payload.reauth = { method: 'password', password: pw.value };
      V.busy(d, true);
      api(PAPI, payload).then(function (r) {
        V.closeDialog(); V.toast(r.scheduled ? 'Запланировано на ' + (r.at || 'выбранную дату') : 'Сохранено: ' + (r.value || v));
        S.items = null; body();
      }, function (e) {
        V.busy(d, false);
        var c = V.errCode(e), det = (e && e.data && e.data.error && e.data.error.details) || {};
        if (c === 'NOTICE') { d.querySelector('input[value=at]').checked = true; at.hidden = false; if (det.min_at) { at.value = det.min_at; at.min = det.min_at; } }
        if (c === 'REAUTH') { d.querySelector('[data-reauth]').hidden = false; pw.focus(); }
        if (c === 'CHANGED') { S.items = null; }
        err.textContent = msgOf(e);
      });
    });
  }
  root.addEventListener('click', function (e) {
    var b = e.target.closest('[data-edit]'); if (b) editDlg(b.getAttribute('data-edit'), KINDS.concat(START, REMIND));
    if (e.target.closest('[data-dates]')) datesDlg();
  });

  /* ---------- напоминания ---------- */
  function remind(b) {
    if (!S.flags) { b.innerHTML = '<div class="vsl-skel"></div>'; loadFlags().then(function () { remind(b); }, function (e) { b.innerHTML = errBox(msgOf(e)); }); return; }
    var sw = S.flags.filter(function (f) { return f.key !== 'start'; }).map(function (f) {
      return '<div class="vsl-row"><div><div class="vsl-row__t">' + esc(f.title) + '</div></div><div class="vsl-row__a">' +
        '<label class="vsl-switch"><input type="checkbox" role="switch" data-flag="' + esc(f.key) + '" aria-label="' + esc(f.title) + '"' + (f.on ? ' checked' : '') + (S.canFlags ? '' : ' disabled') + '><i></i></label></div></div>';
    }).join('');
    b.innerHTML = '<section class="vsl-panel"><h2 class="vsl-h2">Включено ' + V.q('ce-remind', 'Как работают напоминания') + '</h2><div class="vsl-rows">' + sw + '</div></section>' +
      '<section class="vsl-panel"><h2 class="vsl-h2">Когда и о чём</h2><div class="vsl-rows">' + REMIND.map(rowHtml).join('') + '</div></section>' +
      '<section class="vsl-panel"><h2 class="vsl-h2">Что увидит человек</h2><div class="vsce-prev">' +
      '<div><span class="vsl-st vsl-st--info">за 7 дней</span><p><b>ВикКойны скоро закончат действие</b><br>120 ВикКойнов действуют до 25 октября. Их можно применить к продвижению объявлений — до половины цены услуги.</p></div>' +
      '<div><span class="vsl-st vsl-st--info">за 1 день</span><p><b>Завтра заканчивается срок 120 ВикКойнов</b><br>Успейте применить их к поднятию объявления — до половины цены услуги.</p></div>' +
      '<div><span class="vsl-st vsl-st--neu">после срока</span><p>Сообщений нет. В истории ВикКойнов — спокойная строка «Срок закончился».</p></div></div></section>';
    if (window.VSL && V.coins) V.coins(b);
  }
  root.addEventListener('change', function (e) {
    var i = e.target.closest('[data-flag]'); if (!i) return;
    var key = i.getAttribute('data-flag'), on = i.checked; i.checked = !on;           // меняем только после ответа сервера
    var d = V.dialog(on ? 'Включить' : 'Выключить', esc('«' + ((S.flags.filter(function (f) { return f.key === key; })[0] || {}).title || '') + '»'),
      '<div class="vsl-field"><label class="vsl-label" for="ceFr">Причина (увидят в истории)</label><textarea class="vsl-textarea" id="ceFr" rows="2" maxlength="500"></textarea></div><p class="vsl-err" role="alert" data-err></p>',
      V.CANCEL + '<button type="button" class="vsl-btn vsl-btn--main" data-go>' + (on ? 'Включить' : 'Выключить') + '</button>', { returnFocus: i });
    d.querySelector('[data-go]').addEventListener('click', function () {
      var why = String(d.querySelector('#ceFr').value || '').trim(), err = d.querySelector('[data-err]');
      if (why.length < 5) { err.textContent = 'Напишите причину — хотя бы несколько слов'; return; }
      V.busy(d, true);
      api(API, { action: 'flag', key: key, on: on, reason: why }).then(function () {
        V.closeDialog(); i.checked = on; S.flags.forEach(function (f) { if (f.key === key) f.on = on; }); V.toast(on ? 'Включено' : 'Выключено'); if (key === 'start') body();
      }, function (er) { V.busy(d, false); err.textContent = msgOf(er); });
    });
  });

  /* ---------- отчёт ---------- */
  function report(b) {
    if (!S.month) S.month = months()[1];
    if (!S.rep || S.rep.month !== S.month) {
      b.innerHTML = '<div class="vsl-skel"></div><div class="vsl-skel"></div>';
      loadReport().then(function () { report(b); }, function (e) { b.innerHTML = errBox(msgOf(e)); }); return;
    }
    var r = S.rep, t = r.total || {}, et = r.ended_total || {}, lv = r.live || {};
    var sel = '<label class="vsl-label" for="ceM">Месяц</label> <select class="vsl-select vsce-month" id="ceM">' + months().map(function (m) {
      return '<option value="' + esc(m) + '"' + (m === S.month ? ' selected' : '') + '>' + esc(monthTxt(m)) + '</option>'; }).join('') + '</select>';
    var rows = (r.rows || []).map(function (x) {
      return '<div class="vsl-row"><div><div class="vsl-row__t">' + esc(x.title) + '</div><div class="vsl-row__x">начислено ' + n(x.credited) + ' · оплачено ' + n(x.spent) +
        ' · вернулось ' + n(x.restored) + (x.cancelled ? ' · отменено ' + n(x.cancelled) : '') + '</div></div>' +
        '<div class="vsl-row__a"><span class="vsl-help">закончился срок</span><b>' + n(x.expired) + '</b></div></div>';
    }).join('') || '<p class="vsl-help">В этом месяце движений не было.</p>';
    var ended = (r.ended || []).map(function (x) {
      return '<div class="vsl-row"><div><div class="vsl-row__t">' + esc(x.title) + '</div><div class="vsl-row__x">' + n(x.lots) + ' ' + V.pl(x.lots, 'партия', 'партии', 'партий') +
        ' на ' + n(x.amount) + ' · срок закончился у ' + n(x.expired) + '</div></div><div class="vsl-row__a"><b>' + (x.used_pct == null ? '—' : esc(String(x.used_pct).replace('.', ',')) + '%') + '</b><span class="vsl-help">использовано</span></div></div>';
    }).join('') || '<p class="vsl-help">В этом месяце сроки ни у кого не заканчивались.</p>';
    b.innerHTML = '<div class="vsce-bar">' + sel + ' <a class="vsl-btn vsl-btn--sm vsl-btn--ghost" href="' + esc(API + '?action=export&month=' + encodeURIComponent(S.month)) + '" download>Выгрузить CSV</a> ' + V.q('ce-report', 'Что в отчёте') + '</div>' +
      '<div class="vsl-tiles">' +
      '<div class="vsl-tile"><b data-vsl-coins>' + n(t.credited) + '</b><span>начислено ВикКойнов</span></div>' +
      '<div class="vsl-tile"><b>' + n(t.spent) + '</b><span>оплачено ими услуг</span></div>' +
      '<div class="vsl-tile"><b>' + n(t.expired) + '</b><span>закончился срок</span></div>' +
      '<div class="vsl-tile"><b>' + (et.used_pct == null ? '—' : esc(String(et.used_pct).replace('.', ',')) + '%') + '</b><span>успели применить из закончившихся партий</span></div></div>' +
      '<section class="vsl-panel"><h2 class="vsl-h2">По видам начислений за ' + esc(monthTxt(S.month)) + '</h2><div class="vsl-rows">' + rows + '</div></section>' +
      '<section class="vsl-panel"><h2 class="vsl-h2">Партии, срок которых закончился в этом месяце</h2><div class="vsl-rows">' + ended + '</div></section>' +
      '<section class="vsl-panel"><h2 class="vsl-h2">Сейчас действуют ' + V.q('ce-live', 'Что это') + '</h2><div class="vsl-tiles">' +
      '<div class="vsl-tile"><b>' + n(lv.d7) + '</b><span>заканчиваются за 7 дней</span></div><div class="vsl-tile"><b>' + n(lv.d30) + '</b><span>за 8–30 дней</span></div>' +
      '<div class="vsl-tile"><b>' + n(lv.d90) + '</b><span>за 31–90 дней</span></div><div class="vsl-tile"><b>' + n(lv.more) + '</b><span>позже 90 дней</span></div></div>' +
      '<p class="vsl-help">ВикКойны есть у ' + n(lv.people) + ' ' + V.pl(lv.people, 'человека', 'человек', 'человек') + '; баланс от ' + n(lv.big_from) + ' — у ' + n(lv.big_people) + '.</p></section>';
    b.querySelector('#ceM').addEventListener('change', function (e) { S.month = e.target.value; report(b); });
  }

  if (/[?&]tab=(remind|report)/.test(location.search)) S.tab = RegExp.$1;
  paint();
})();

  }
  function install(dash, win) {
    if (!dash || !dash.ui || typeof dash.registerScreen !== 'function') return;
    ['prices', 'coin_expiry'].forEach(function (screen) {
      dash.registerScreen(screen, function (host) {
        if (typeof host._vsDispose === 'function') host._vsDispose();
        if (dash.demo) { var note = win.document.createElement('p'); note.textContent = 'Раздел доступен после входа на рабочий сайт.'; host.appendChild(note); return; }
        var shared = win.document.querySelector('[data-vd-root]'), urls;
        try { urls = { prices: endpoint(win.location.origin, shared && shared.getAttribute('data-prices-api'), 'prices'), coin_expiry: endpoint(win.location.origin, shared && shared.getAttribute('data-coin-expiry-api'), 'coin-expiry') }; }
        catch (error) { dash.ui.errorBox(host, error); return; }
        var env = createContext(dash, win, host, screen, urls);
        try { originalCore(env); (screen === 'prices' ? prices : expiry)(env); }
        catch (error) { env.dispose(); dash.ui.errorBox(host, failure('MODULE_UNAVAILABLE', 'Не удалось открыть раздел. Обновите страницу.')); }
      });
    });
  }
  return { install: install, endpoint: endpoint, tabURL: tabURL, validResponse: validResponse, boundedBytes: boundedBytes, transport: transport };
}));
