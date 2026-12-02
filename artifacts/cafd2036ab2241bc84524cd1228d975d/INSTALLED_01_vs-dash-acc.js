(function () {
'use strict';
/* Native lifecycle/transport for the pinned package 31 interface; no demo adapter. */
function accountingSuiteFactory(strict) {
  'use strict';
  var RESOURCES = ['summary', 'meta', 'client', 'alerts', 'ads', 'coins', 'fees', 'log'];
  var TABS = ['summary', 'coinreport', 'clients', 'recon', 'rules', 'ads', 'coins', 'memo', 'log'];
  var SCREENS = { acc: 'summary', cassa: 'recon', coins: 'coinreport', adrevenue: 'ads' };
  var MAX_JSON = 2097152, MAX_DOWNLOAD = 2097152, TIMEOUT = 45000;

  function problem(code, message) { var e = new Error(message); e.code = code; return e; }
  function validBase(base, origin) {
    var u;
    try { u = new URL(base, origin); } catch (_) { throw problem('MODULE_CONFIG', 'Адрес бухгалтерии не настроен.'); }
    if (typeof base !== 'string' || !base || !/^https?:$/.test(u.protocol) || u.origin !== origin || u.username || u.password || u.search || u.hash ||
        !['/admin2/api/acc', '/api/v7/admin/acc'].includes(u.pathname)) throw problem('MODULE_CONFIG', 'Адрес бухгалтерии не настроен.');
    return u;
  }
  function resourceUrl(base, origin, path, params) {
    var u = validBase(base, origin), p;
    if (typeof path !== 'string' || !/^\/[a-z]+(?:\?[^#]*)?$/.test(path)) throw problem('MODULE_CONFIG', 'Неизвестная операция бухгалтерии.');
    p = new URL(path, origin);
    var resource = p.pathname.slice(1);
    if (!RESOURCES.includes(resource) || p.origin !== origin || p.hash) throw problem('MODULE_CONFIG', 'Неизвестная операция бухгалтерии.');
    var values = Object.assign({}, params || {});
    p.searchParams.forEach(function (value, key) {
      if (key !== 'provider' || Object.prototype.hasOwnProperty.call(values, key)) throw problem('MODULE_CONFIG', 'Неверные параметры бухгалтерии.');
      values[key] = value;
    });
    Object.keys(values).forEach(function (key) {
      var value = values[key];
      if (!/^[a-z_]{1,32}$/.test(key) || ['a', 'action', 'resource'].includes(key) ||
          (value != null && typeof value !== 'string' && typeof value !== 'number')) throw problem('MODULE_CONFIG', 'Неверные параметры бухгалтерии.');
      if (value != null && value !== '') {
        if (String(value).length > 512 || /[\x00-\x1f\x7f]/.test(String(value))) throw problem('MODULE_CONFIG', 'Неверные параметры бухгалтерии.');
        u.searchParams.set(key, String(value));
      }
    });
    if (resource === 'summary') u.searchParams.set('action', 'summary');
    else u.searchParams.set('resource', resource);
    return u.pathname + u.search;
  }
  function tabUrl(href, tab, screenKey) {
    if (!TABS.includes(tab)) throw problem('BAD_TAB', 'Неизвестная вкладка.');
    var u = new URL(href);
    if (!/^https?:$/.test(u.protocol) || !['/admin2/', '/admin2/index.php'].includes(u.pathname) || u.username || u.password) {
      throw problem('MODULE_CONFIG', 'Вкладки бухгалтерии доступны в native админке.');
    }
    screenKey = screenKey || u.searchParams.get('s') || 'acc';
    if (!Object.prototype.hasOwnProperty.call(SCREENS, screenKey)) throw problem('MODULE_CONFIG', 'Неизвестный маршрут бухгалтерии.');
    u.searchParams.set('s', screenKey); u.searchParams.set('tab', tab); u.hash = '';
    return u.pathname + u.search;
  }
  function parseMeta(value) {
    if (!value || value.schema !== 'accounting-native/v1' || !['owner', 'accountant'].includes(value.role) || !value.flags ||
        value.role_management !== 'protected_configuration' || value.role_edit !== false) throw problem('BAD_RESPONSE', 'Настройки бухгалтерии получены в неверном формате.');
    ['enabled', 'ads', 'manual_coins', 'recon_registry', 'refund_button', 'ad_report_links'].forEach(function (key) {
      if (typeof value.flags[key] !== 'boolean') throw problem('BAD_RESPONSE', 'Настройки бухгалтерии получены в неверном формате.');
    });
    return value;
  }
  function safeMessage(error) {
    if (error && ['AUTH', 'TWOFA', 'LOGIN_REQUIRED', 'CODE_REQUIRED', 'FINANCE_REQUIRED', 'FINANCE_LOCKED', 'VIEW_ONLY', 'FORBIDDEN', 'ACCOUNTANT_DISABLED'].includes(error.code)) {
      return strict.safeError(error).message;
    }
    return error && typeof error.message === 'string' && error.message.length <= 400 && !/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(error.message)
      ? error.message : 'Операция сейчас недоступна. Попробуйте ещё раз.';
  }
  function fromJsonError(value, status) {
    var e = value && value.error;
    if (e && typeof e.code === 'string' && /^[A-Z][A-Z0-9_]{0,63}$/.test(e.code)) {
      return problem(e.code, safeMessage(e));
    }
    return problem('HTTP_' + status, status === 401 ? 'Войдите в админку.' : status === 403 ? 'Недостаточно прав или истёк доступ к финансам.' : 'Сервер не смог выполнить операцию.');
  }
  async function bytes(response, maximum, current) {
    var declared = response.headers.get('Content-Length'), encoding = (response.headers.get('Content-Encoding') || 'identity').toLowerCase();
    if (declared !== null && (!/^(0|[1-9][0-9]*)$/.test(declared) || !Number.isSafeInteger(Number(declared)) || Number(declared) > maximum)) {
      if (response.body && response.body.cancel) await response.body.cancel();
      throw problem('REPORT_TOO_LARGE', 'Ответ превышает допустимый размер. Сократите период.');
    }
    if (!response.body || typeof response.body.getReader !== 'function') throw problem('BROWSER_UNSUPPORTED', 'Браузер не поддерживает ограничение размера ответа.');
    var reader = response.body.getReader(), chunks = [], total = 0;
    try {
      for (;;) {
        if (!current()) throw problem('STALE', 'Экран уже изменился.');
        var part = await reader.read();
        if (!current()) throw problem('STALE', 'Экран уже изменился.');
        if (part.done) break;
        if (!(part.value instanceof Uint8Array)) throw problem('BAD_RESPONSE', 'Неверный формат ответа.');
        total += part.value.byteLength;
        if (total > maximum) throw problem('REPORT_TOO_LARGE', 'Ответ превышает допустимый размер. Сократите период.');
        chunks.push(part.value);
      }
      if (!total || (encoding === 'identity' && declared !== null && Number(declared) !== total)) throw problem('BAD_RESPONSE', 'Ответ получен не полностью.');
      var out = new Uint8Array(total), offset = 0;
      chunks.forEach(function (chunk) { out.set(chunk, offset); offset += chunk.byteLength; });
      return out;
    } catch (e) { try { await reader.cancel(); } catch (_) {} throw e; }
    finally { reader.releaseLock(); }
  }
  function lifeCycle(win, host, dash, screenKey) {
    screenKey = screenKey || 'acc';
    var disposed = false, revision = 0, lanes = Object.create(null), controllers = new Set(), timers = new Set(), listeners = [], portals = new Set(), objectUrls = new Set(), observer = null;
    function active() { return !disposed && host.isConnected && (!dash.state || dash.state.screen === screenKey); }
    function ticket(lane) { var sequence = lane ? (lanes[lane] || 0) + 1 : 0; if (lane) lanes[lane] = sequence; return { revision: revision, lane: lane, sequence: sequence }; }
    function current(t) { return active() && t.revision === revision && (!t.lane || lanes[t.lane] === t.sequence); }
    function scoped(promise, t) {
      return {
        then: function (ok, bad) { return scoped(promise.then(function (v) { if (current(t)) return typeof ok === 'function' ? ok(v) : v; }, function (e) { if (current(t)) { if (typeof bad === 'function') return bad(e); throw e; } }), t); },
        catch: function (bad) { return this.then(undefined, bad); }
      };
    }
    function abort() { controllers.forEach(function (c) { try { c.abort(); } catch (_) {} }); controllers.clear(); }
    function nextView() { revision++; lanes = Object.create(null); abort(); }
    function controller() { var c = new win.AbortController(); controllers.add(c); return c; }
    function release(c) { controllers.delete(c); }
    function later(fn, ms) { var id = win.setTimeout(function () { timers.delete(id); if (active()) fn(); }, ms); timers.add(id); return id; }
    function cancel(id) { win.clearTimeout(id); timers.delete(id); }
    function listen(target, type, fn, options) {
      var wrapped = function (event) { if (active()) fn(event); };
      target.addEventListener(type, wrapped, options); listeners.push([target, type, wrapped, options]);
    }
    function portal(node) { portals.forEach(function (p) { if (!p.isConnected) portals.delete(p); }); node.classList.add('vsacc'); portals.add(node); win.document.body.appendChild(node); }
    function owns(node) { return !!node && (host.contains(node) || Array.from(portals).some(function (p) { return p.contains(node); })); }
    function objectUrl(blob) { var u = win.URL.createObjectURL(blob); objectUrls.add(u); return u; }
    function revoke(u) { if (objectUrls.delete(u)) win.URL.revokeObjectURL(u); }
    function dispose() {
      if (disposed) return; disposed = true; revision++; abort();
      if (observer) observer.disconnect();
      listeners.forEach(function (x) { x[0].removeEventListener(x[1], x[2], x[3]); }); listeners = [];
      timers.forEach(function (id) { win.clearTimeout(id); }); timers.clear();
      portals.forEach(function (node) { node.remove(); }); portals.clear();
      objectUrls.forEach(function (u) { win.URL.revokeObjectURL(u); }); objectUrls.clear();
    }
    if (typeof win.MutationObserver === 'function') { observer = new win.MutationObserver(function () { if (!host.isConnected || (dash.state && dash.state.screen !== screenKey)) dispose(); }); observer.observe(win.document.body, { childList: true, subtree: true }); }
    else throw problem('BROWSER_UNSUPPORTED', 'Браузер не поддерживает безопасное закрытие раздела.');
    return { active: active, ticket: ticket, current: current, scoped: scoped, nextView: nextView, controller: controller, release: release,
      later: later, cancel: cancel, listen: listen, portal: portal, owns: owns, objectUrl: objectUrl, revoke: revoke, dispose: dispose };
  }
  function transport(win, base, life) {
    validBase(base, win.location.origin);
    async function request(method, path, params, body, isForm, ticket) {
      if (!['GET', 'POST'].includes(method)) throw problem('METHOD', 'Метод не поддерживается.');
      var url = resourceUrl(base, win.location.origin, path, method === 'GET' ? params : {}), c = life.controller();
      var timeout = life.later(function () { c.abort(); }, TIMEOUT);
      var options = { method: method, credentials: 'same-origin', redirect: 'error', cache: 'no-store', signal: c.signal, headers: { Accept: 'application/json' } };
      try {
        if (!life.current(ticket)) throw problem('STALE', 'Экран уже изменился.');
        if (method === 'POST') {
          var m = win.document.querySelector('meta[name="csrf-token"]'), token = m && m.getAttribute('content');
          if (typeof token !== 'string' || !token || token.length > 1024) throw problem('CSRF', 'Обновите страницу для подтверждения запроса.');
          options.headers['X-CSRF-Token'] = token;
          if (isForm) options.body = body;
          else { options.headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(body || {}); }
        }
        var response = await win.fetch(url, options);
        if (response.redirected || (response.url && new URL(response.url, win.location.origin).href !== new URL(url, win.location.origin).href)) {
          if (response.body && response.body.cancel) await response.body.cancel();
          throw problem('BAD_RESPONSE', 'Сервер перенаправил запрос за пределы операции.');
        }
        var type = (response.headers.get('Content-Type') || '').toLowerCase();
        if (!/^application\/(?:json|problem\+json)(?:;|$)/.test(type)) { if (response.body && response.body.cancel) await response.body.cancel(); throw problem('BAD_RESPONSE', 'Сервер вернул страницу вместо данных.'); }
        var data;
        try { data = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(await bytes(response, MAX_JSON, function () { return life.current(ticket); }))); }
        catch (e) { if (e && e.code) throw e; throw problem('BAD_RESPONSE', 'Данные получены в неверном формате.'); }
        if (!response.ok || response.status !== 200 || (data && data.error)) throw fromJsonError(data, response.status);
        if (!data || typeof data !== 'object' || Array.isArray(data)) throw problem('BAD_RESPONSE', 'Данные получены в неверном формате.');
        if (path === '/summary') strict.summary(data, strict.period(params.from, params.to, params.seg));
        return data;
      } catch (e) {
        if (e && e.name === 'AbortError' && life.current(ticket)) throw problem('TIMEOUT', 'Сервер не ответил за 45 секунд. Повторите запрос вручную.');
        throw e;
      } finally { life.cancel(timeout); life.release(c); }
    }
    async function download(path, params, ticket) {
      var url = resourceUrl(base, win.location.origin, path, params), c = life.controller(), timeout = life.later(function () { c.abort(); }, TIMEOUT);
      try {
        if (!life.current(ticket)) throw problem('STALE', 'Экран уже изменился.');
        var response = await win.fetch(url, { method: 'GET', credentials: 'same-origin', redirect: 'error', cache: 'no-store', signal: c.signal, headers: { Accept: 'application/octet-stream' } });
        if (response.redirected || (response.url && new URL(response.url, win.location.origin).href !== new URL(url, win.location.origin).href)) { if (response.body && response.body.cancel) await response.body.cancel(); throw problem('BAD_RESPONSE', 'Неожиданный адрес выгрузки.'); }
        var type = (response.headers.get('Content-Type') || '').toLowerCase().replace(/\s/g, ''), data = await bytes(response, MAX_DOWNLOAD, function () { return life.current(ticket); });
        if (/^application\/(?:json|problem\+json)(?:;|$)/.test(type) && params.format !== 'json') {
          var j = null; try { j = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(data)); } catch (_) {}
          throw fromJsonError(j, response.status);
        }
        if (!response.ok || response.status !== 200) throw fromJsonError(null, response.status);
        var ext;
        if (params.format === 'csv' || (params.format === 'xlsx' && /^text\/csv(?:;|$)/.test(type))) {
          if (!/^text\/csv(?:;|$)/.test(type)) throw problem('BAD_RESPONSE', 'Вместо CSV получен другой ответ.');
          var csv = new TextDecoder('utf-8', { fatal: true }).decode(data).replace(/^\uFEFF/, '').trimStart();
          if (!csv || /^[<\[{]/.test(csv) || csv.indexOf('\u0000') !== -1) throw problem('BAD_RESPONSE', 'CSV получен в неверном формате.');
          ext = 'csv';
        } else if (params.format === 'xlsx') {
          if (type !== 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' || data[0] !== 80 || data[1] !== 75 || data[2] !== 3 || data[3] !== 4) throw problem('BAD_RESPONSE', 'Excel получен в неверном формате.');
          var eocd = false;
          for (var i = Math.max(0, data.length - 65557); i <= data.length - 22; i++) {
            if (data[i] === 80 && data[i + 1] === 75 && data[i + 2] === 5 && data[i + 3] === 6 && i + 22 + data[i + 20] + data[i + 21] * 256 === data.length) { eocd = true; break; }
          }
          if (!eocd) throw problem('BAD_RESPONSE', 'Excel получен не полностью.'); ext = 'xlsx';
        } else if (params.format === 'pdf') {
          if (type === 'application/pdf' && new TextDecoder().decode(data.slice(0, 5)) === '%PDF-') ext = 'pdf';
          else if (/^text\/html(?:;|$)/.test(type) && /^<!doctype html>/i.test(new TextDecoder('utf-8', { fatal: true }).decode(data.slice(0, 200)).trimStart())) ext = 'html';
          else throw problem('BAD_RESPONSE', 'Сервер не вернул PDF или страницу для печати.');
        } else if (params.format === 'json' && /^application\/json(?:;|$)/.test(type)) { JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(data)); ext = 'json'; }
        else throw problem('BAD_FORMAT', 'Формат выгрузки не поддерживается.');
        var disposition = response.headers.get('Content-Disposition') || '', m = /filename="([A-Za-z0-9_-]{1,160}\.[a-z]{2,5})"/.exec(disposition);
        var filename = m && m[1].endsWith('.' + ext) ? m[1] : 'viksale_accounting.' + ext;
        return { bytes: data, mime: type, filename: filename, fallback: ext === 'html' ? 'print' : params.format === 'xlsx' && ext === 'csv' ? 'csv' : '' };
      } finally { life.cancel(timeout); life.release(c); }
    }
    return { request: request, download: download };
  }
  function install(dash, win) {
    if (!dash || !dash.ui || typeof dash.registerScreen !== 'function') return;
    Object.keys(SCREENS).forEach(function (screenKey) {
    dash.registerScreen(screenKey, function (box) {
      var doc = win.document, config = doc.querySelector('[data-vd-root]'), base = config && config.getAttribute('data-acc-api');
      var host = doc.createElement('div'); host.className = 'vsacc vd-acc-suite'; host.id = 'vsAcc'; host.setAttribute('aria-label', 'Бухгалтерия'); box.appendChild(host);
      function notice(message) { host.textContent = ''; var p = doc.createElement('p'); p.className = 'vsacc-note'; p.setAttribute('role', 'status'); p.textContent = message; host.appendChild(p); }
      if (dash.demo) { notice('Бухгалтерия доступна после входа на рабочий сайт.'); return; }
      var life, net;
      try { validBase(base, win.location.origin); life = lifeCycle(win, host, dash, screenKey); net = transport(win, base, life); }
      catch (e) { notice(safeMessage(e)); return; }
      host._vsAccDispose = life.dispose;
      notice('Загружаем настройки бухгалтерии…');
      var ticket = life.ticket('meta');
      life.scoped(net.request('GET', '/meta', {}, null, false, ticket), ticket).then(function (value) {
        var meta = parseMeta(value);
        if (!meta.flags.enabled) { notice('Бухгалтерия выключена в настройках сайта. Данные пока недоступны.'); return; }
        host.setAttribute('data-role', meta.role); host.setAttribute('data-flags', JSON.stringify(meta.flags)); host.setAttribute('data-api', base);
        var tab = new URL(win.location.href).searchParams.get('tab'); host.setAttribute('data-tab', TABS.includes(tab) ? tab : SCREENS[screenKey]);
        try { mountReference(host, win, dash, life, net, meta, base, screenKey); }
        catch (e) { if (life.active()) notice(safeMessage(e)); }
      }).catch(function (e) { notice(safeMessage(e)); var retry = doc.createElement('button'); retry.type = 'button'; retry.className = 'vsacc-btn'; retry.textContent = 'Обновить страницу'; retry.addEventListener('click', function () { if (life.active()) win.location.reload(); }); host.appendChild(retry); });
    });
    });
  }
  function mountReference(root, window, dash, life, net, META, API, screenKey) {
    'use strict';
    var document = window.document, history = window.history, location = window.location, navigator = window.navigator;
    var matchMedia = window.matchMedia ? window.matchMedia.bind(window) : function () { return { matches: false }; };
    var setTimeout = life.later, clearTimeout = life.cancel, shownSummary = null, exportBusy = false;
    function request(method, path, params, body, isForm) {
      var lane = method === 'GET' ? path + '|' + ((params || {}).act || '') : '';
      var ticket = life.ticket(lane);
      var promise = net.request(method, path, params, body, isForm, ticket).then(function (data) {
        if (path === '/summary' && life.current(ticket)) shownSummary = { filters: strict.period(params.from, params.to, params.seg), ticket: ticket };
        return data;
      });
      return life.scoped(promise, ticket);
    }
    function download(path, params) {
      if (exportBusy || !life.active()) return;
      var ticket = life.ticket('download'), promise;
      if (path === '/summary') {
        var requested = strict.period(params.from, params.to, params.seg);
        if (!shownSummary || !life.current(shownSummary.ticket) || ['from', 'to', 'seg'].some(function (k) { return requested[k] !== shownSummary.filters[k]; })) { fail(problem('EXPORT_STALE', 'Сначала обновите сводку за выбранный период.')); return; }
        if (params.format === 'csv' || params.format === 'xlsx') {
          var exportWin = { fetch: window.fetch.bind(window), AbortController: function () { return life.controller(); }, setTimeout: life.later, clearTimeout: life.cancel };
          promise = strict.fetchExport(exportWin, API, location.origin, shownSummary.filters, params.format, function () { return life.current(ticket); });
        }
      }
      exportBusy = true; toast('Готовим файл…');
      if (!promise) promise = net.download(path, params, ticket);
      life.scoped(promise, ticket).then(function (file) {
        if (!life.current(ticket)) return;
        var blob = new window.Blob([file.bytes], { type: file.mime }), url = life.objectUrl(blob), a = document.createElement('a');
        a.href = url; a.download = file.filename; a.rel = 'noopener'; root.appendChild(a); a.click(); a.remove(); life.later(function () { life.revoke(url); }, 1500);
        toast(file.fallback === 'print' ? 'Сохранена страница для печати: откройте её и выберите «Сохранить как PDF».' : file.fallback === 'csv' ? 'На сервере доступен CSV. Сохранён файл CSV.' : 'Файл подготовлен.');
      }).catch(function (e) { fail(problem(e.code || 'EXPORT_FAILED', safeMessage(e))); });
      Promise.resolve(promise).then(function () { exportBusy = false; }, function () { exportBusy = false; });
    }
    function nativeAdjacent(base, key) { if (key !== 'ads') throw problem('MODULE_CONFIG', 'Неизвестный модуль.'); return validBase(base, location.origin).pathname.replace(/\/acc$/, '/ads'); }
  var ROLE = META.role, FLAGS = META.flags;
  /* ---------------- помощники ---------------- */
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"'`]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;', '`': '&#96;' }[c]; }); }
  function grp3(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ' '); }
  function rub(s) { return s == null || s === '' ? '—' : strict.money(String(s)); }
  function num(n) { if (typeof n === 'string' && /^-?(?:0|[1-9]\d{0,15})$/.test(n)) n = Number(n); if (!Number.isSafeInteger(n)) throw problem('BAD_RESPONSE', 'Неверное количество в ответе сервера.'); return (n < 0 ? '−' : '') + grp3(Math.abs(n)); }
  function coins(n) { return n == null ? '—' : num(n) + ' ВК'; }
  function sign(n) { n = Number(n); return n > 0 ? 'vsacc-plus' : n < 0 ? 'vsacc-minus' : ''; }
  function moneySign(s) { return s && String(s).charAt(0) === '-' ? 'vsacc-minus' : (s && Number(s) > 0 ? 'vsacc-plus' : ''); }
  function mskToday() { return new Date(Date.now() + 3 * 3600e3).toISOString().slice(0, 10); }
  function addDays(d, k) { var x = new Date(d + 'T00:00:00Z'); x.setUTCDate(x.getUTCDate() + k); return x.toISOString().slice(0, 10); }
  function monthStart(d) { return d.slice(0, 8) + '01'; }
  function prevMonth(d) { var x = new Date(monthStart(d) + 'T00:00:00Z'); x.setUTCDate(0); return [x.toISOString().slice(0, 8) + '01', x.toISOString().slice(0, 10)]; }
  function qs(o) { var a = []; Object.keys(o).forEach(function (k) { if (o[k] != null && o[k] !== '') a.push(encodeURIComponent(k) + '=' + encodeURIComponent(o[k])); }); return a.length ? '?' + a.join('&') : ''; }

  function req(method, path, params, body, isForm) { return request(method, path, params, body, isForm); }
  function get(path, params) { return req('GET', path, params); }
  function post(path, body) { return req('POST', path, null, body); }
  function dl(path, params) { download(path, params); }

  var toastT;
  function toast(t, bad) {
    var x = document.querySelector('.vsacc-toast'); if (x) x.remove();
    x = document.createElement('div'); x.className = 'vsacc-toast' + (bad ? ' vsacc-toast--bad' : ''); x.setAttribute('role', 'status'); x.textContent = t;
    life.portal(x); clearTimeout(toastT); toastT = setTimeout(function () { x.remove(); }, 4200);
  }
  function fail(e) { toast((e && e.message) || 'Ошибка', true); }

  /* ---------------- подсказки: «?» (окно) и при наведении (data-tip) ---------------- */
  var H = {
    section: ['Раздел «Бухгалтер»', 'Здесь видно все деньги и ВикКойны сайта: сколько пришло, за что, сколько вернули, где расхождения. Раздел только читает учёт сайта — свои суммы он не хранит и сам ничего не списывает.', 'Пример: утром открыть «Сводку» за вчера и «Сверку» — нет ли новых сигналов.'],
    role: ['Ваша роль', 'Владелец видит всё и может подтверждать возвраты и крупные начисления. Бухгалтер видит деньги и отчёты, но не видит переписку и полные контакты клиентов.', 'Доступ Владельца и Бухгалтера задаётся защищёнными настройками сайта.'],
    period: ['Период', 'За какие дни считать цифры. Дни — по московскому времени, обе даты включительно.', 'Пример: «Прошлый месяц» — для отчёта бухгалтеру.'],
    seg: ['Тип профиля', '«Частные лица» — обычные продавцы. «Бизнес» — профили с подпиской или проверкой бизнеса. «Все» — общая сводка.', 'Пример: сравнить, сколько приносят магазины.'],
    revenue: ['Выручка по услугам', 'Сколько клиенты заплатили ДЕНЬГАМИ (картой, СБП или из Кошелька) за услуги, оплаченные в этот период. ВикКойны сюда не входят — это скидка.', 'Пример: VIP за 300 ₽, из них 100 ВикКойнами → в выручку идёт 200 ₽.'],
    paid_in: ['Поступило денег', 'Деньги, которые реально пришли на счёт через банк: оплаты услуг картой/СБП плюс пополнения Кошелька. Оплата из Кошелька сюда не входит — эти деньги уже пришли раньше, при пополнении.', 'Пример: пополнение 1000 ₽ + VIP картой 300 ₽ = 1300 ₽.'],
    refunds: ['Возвраты', '«На карту» — деньги, ушедшие клиенту обратно в банк (есть чек возврата). «В Кошелёк» — вернули на баланс сайта, из банка ничего не ушло.', 'Пример: отказ от продвижения → остаток вернулся в Кошелёк.'],
    fees: ['Комиссии эквайеров', 'Сколько удержали банки за приём платежей. Если банк не присылает комиссию, считаем ОЦЕНКУ по ставкам из настроек (accountant.fees).', 'Пример: 10 000 ₽ картой при ставке 2,8 % → 280 ₽.'],
    net: ['Чистый приход', 'Поступило денег минус возвраты на карту минус комиссии банков. Это то, что остаётся на счёте.', 'Пример: 1300 − 0 − 36 = 1264 ₽.'],
    usn: ['Налог УСН 6 % (справочно)', 'Ориентир: 6 % от «поступило минус возвраты на карту». Настоящий налог считает бухгалтер: его уменьшают страховые взносы. Это подсказка, не декларация.', 'Пример: база 100 000 ₽ → около 6 000 ₽ до вычета взносов.'],
    fee3: ['Сбор 3 % с рекламы (оценка)', 'По закону о рекламе распространитель платит 3 % от выручки за интернет-рекламу, считается за квартал. Здесь — оценка за выбранный период.', 'Пример: реклама на 20 000 ₽ → сбор около 600 ₽.'],
    alerts: ['Сигналы', 'Сколько расхождений и нарушений правил ждут проверки. Нажмите — откроется список.', ''],
    g_count: ['Заказов', 'Сколько оплаченных заказов этой услуги за период.', ''],
    g_money: ['Деньгами', 'Оплачено деньгами (карта, СБП, Кошелёк).', ''],
    g_coins: ['ВикКойнами', 'Сколько скидки дали ВикКойнами. 1 ВикКойн = 1 ₽ скидки.', ''],
    g_share: ['Доля ВикКойнов', 'Какую часть цены оплатили ВикКойнами. По правилам — не больше 50 % в одном заказе.', 'Пример: цена 300, ВикКойнами 100 → 33,3 %.'],
    days: ['По дням', 'Фиолетовый столбик — выручка услуг, зелёный — пополнения Кошелька. Наведите на столбик, чтобы увидеть сумму.', ''],
    coin_report_credit: ['Начисления за период', 'Исходная сумма партий, созданных в выбранные дни по московскому времени. Партии на проверке и отклонённые не входят. Это не текущий остаток и не сумма движений выпуска из проверки.', 'Каждая партия учитывается один раз, даже если с ней связано несколько записей полезных действий.'],
    coin_report_cancel: ['Отменено / отклонено', 'Сумма отмен и отклонений, записанных в движениях ВикКойнов за выбранный период.', ''],
    coin_report_restore: ['Вернулось после отказов', 'Сумма возвратных движений ВикКойнов за выбранный период.', ''],
    c_cred: ['Начислено ВикКойнов', 'Сколько бонусов выдали за период по видам: новичкам, за полезные действия, за пополнение, за друзей, вручную. Лоты «на проверке» не входят.', ''],
    c_spent: ['Списано', 'Сколько ВикКойнов клиенты потратили на скидки.', ''],
    c_kinds: ['Виды начислений', 'Что сделать: смотрите строку нужного вида — сколько раз и сколько ВикКойнов выдано за период. Суммы задаются в «Функциях и тарифах» (не здесь): новичку 150 за первый подтверждённый телефон или e-mail и 150 за первое объявление; полезные действия — профиль 20, 5+ фото 20/5, быстрый ответ 5, всего не больше 100 в месяц на человека. Нулевые строки — вид учтён, просто за период начислений не было. Строка «Прочее» не пустая — откройте «Нарушения» → «ВикКойны из неизвестного источника».', ''],
    c_exp: ['Сгорело', 'ВикКойны, у которых закончился срок действия.', ''],
    c_circ: ['В обороте', 'Сколько ВикКойнов сейчас лежит у клиентов и может быть потрачено (действующие, не сгоревшие). Это будущие скидки, не долг деньгами.', ''],
    c_review: ['На проверке', 'Начисления, которые ждут антифрод-проверки (например, за друзей — 7 дней).', ''],
    c_share: ['Доля оплат ВикКойнами', 'Общая доля скидки ВикКойнами от цены всех оплаченных заказов. Красная черта — 50 %: в каждом заказе ВикКойнами нельзя оплатить больше половины.', ''],
    c_over: ['Нарушения 50 %', 'Заказы, где ВикКойнами оплачено больше половины. Должно быть 0 — иначе ошибка в расчёте.', ''],
    c_forb: ['ВикКойны где нельзя', 'Оплаты ВикКойнами рекламы, ссылки на сайт, ВикДруга, пополнения или акционных цен. Должно быть 0.', ''],
    search: ['Поиск клиента', 'Введите ID, точный e-mail, телефон или начало имени. Контакты показываются маской.', 'Пример: 10452 или ivan@mail.ru'],
    st_open: ['На начало', 'Остаток Кошелька и ВикКойнов на начало первого дня периода.', ''],
    st_close: ['На конец', 'Остаток на конец последнего дня периода.', ''],
    st_paid: ['Оплачено картой', 'Все успешные платежи клиента через банк за период: пополнения и оплаты услуг.', ''],
    st_ref: ['Возвращено', 'Сумма чеков возврата за период — деньги ушли клиенту на карту.', ''],
    st_check: ['Сверка ВикКойнов', 'Остаток по движениям сравнивается с официальным балансом сайта (bonusBalanceKop). Если не сходится — сигнал разработчику.', ''],
    st_filter: ['Что показать', 'Отберите только нужные операции: Кошелёк, платежи банка, заказы, ВикКойны, возвраты или чеки.', ''],
    saved: ['Сохранённые выписки', 'Каждый месяц (1–5 числа) сайт сам сохраняет выписку на каждого клиента, у которого были операции. Их можно скачать в любой момент.', ''],
    reveal: ['Показать контакты', 'Только Владельцу. Полные имя, почта и телефон. Каждый просмотр записывается в журнал.', ''],
    recon: ['Сверка', 'Сравниваем четыре стороны: платёж в кассе сайта, ответ банка, заказ и чек 54-ФЗ. Всё, что не сошлось, — в списке.', 'Пример: банк сказал «оплачено», а заказ не включился.'],
    rules: ['Контроль правил', 'Ищем то, чего быть не должно: ВикКойнами больше 50 %, ВикКойны на рекламу, двойные оплаты, крупные пополнения, «карусели» приглашений, минусовые остатки.', ''],
    rescan: ['Проверить сейчас', 'Запускает ту же проверку, что ночью делает сайт сам. Повтор не создаёт дублей.', ''],
    a_status: ['Статус сигнала', 'Новый — никто не смотрел. Проверен — посмотрели, всё в порядке. В задаче — кому-то поручено. Решён — исправлено.', ''],
    tasks: ['Задачи', 'Поручения «разобраться» по сигналам: кто, до какого числа.', ''],
    registry: ['Реестр эквайера', 'Загрузите CSV-реестр из кабинета банка (колонки payment_id;amount;fee). Сайт сравнит каждую строку с заказами.', ''],
    fix: ['Разобраться', 'Окно с подробностями: что не сошлось и что можно сделать.', ''],
    refund: ['Вернуть деньги', 'Только Владелец. Возврат делает функция сайта — та же, что при отказе от услуги: банк вернёт деньги, ВикКойны вернутся в партии, сформируется чек возврата.', ''],
    ads: ['Реклама', 'Показы, клики и оплаты по каждому рекламодателю, кампании (договору) и креативу. Данные считаются без персональных данных посетителей.', ''],
    shows: ['Показы', 'Сколько раз рекламу увидели на страницах.', ''],
    clicks: ['Клики', 'Сколько раз на рекламу нажали.', ''],
    ctr: ['CTR', 'Доля нажавших из увидевших: клики ÷ показы × 100 %.', 'Пример: 25 кликов на 1000 показов = 2,5 %.'],
    erid: ['erid', 'Номер маркировки рекламы из ОРД. Без него реклама не показывается.', ''],
    ad_amount: ['Сумма', 'Сколько рекламодатель заплатил деньгами через кассу сайта за размещения в периоде. ВикКойнами рекламу оплатить нельзя.', ''],
    link: ['Ссылка для заказчика', 'Отдельная страница отчёта только по кампаниям этого рекламодателя: без входа, без чужих данных. Ссылка действует выбранный срок и её можно отозвать.', ''],
    ord: ['Данные для ОРД', 'Показы и суммы по каждому креативу за месяц — для подачи статистики и акта в ОРД. Срок — 30 дней после месяца показа.', ''],
    manual: ['Ручное начисление ВикКойнов', 'Компенсация или исправление. Начисляет функция сайта, повтор невозможен. Больше порога — нужно второе подтверждение Владельца.', ''],
    m_uid: ['ID клиента', 'Номер профиля клиента. Найдите его во вкладке «Клиенты».', 'Пример: 10452'],
    m_amt: ['Сколько ВикКойнов', 'Целое число. 1 ВикКойн = 1 ₽ скидки на услуги сайта.', 'Пример: 150'],
    m_ttl: ['Срок действия', 'Через сколько дней бонусы сгорят, если не потратить.', ''],
    m_reason: ['Причина', 'Обязательно: за что начисляем и по какому обращению. Видно в журнале.', 'Пример: «Компенсация за сбой поднятия 14.10, обращение №512»'],
    memo: ['Памятка бухгалтера', 'Коротко: как считаются услуги, реклама, erid и ОРД, сбор 3 %, комиссии банков, ВикКойны, возвраты, УСН; чек-лист месяца с датами.', ''],
    calc: ['Калькулятор', 'Сколько останется ВикСейл с одной продажи после комиссии банка, сбора 3 % (для рекламы), УСН 6 % и erid.', 'Пример: ссылка на сайт 690 ₽ картой → 595,91 ₽.'],
    feetab: ['Комиссии банков', 'Ставки по каждому банку и способу оплаты. Из них сайт считает чистый доход с каждого платежа. Меняет Владелец, каждое изменение — в журнале.', 'Пример: ЮKassa, карта 2,8 % + 1 % за чек + НДС 22 % → с 1 000 ₽ комиссия 46,36 ₽.'],
    log: ['Журнал', 'Кто и что делал в разделе: выгрузки, просмотры выписок, начисления, возвраты, роли.', ''],
    roles: ['Сотрудники и роли', 'Здесь показаны записи ролей. Доступ Владельца и Бухгалтера определяется защищёнными настройками сайта.', '']
  };
  function q(k) { var h = H[k]; return h ? '<button type="button" class="vsacc-q" data-q="' + esc(k) + '" aria-label="Что это: ' + esc(h[0]) + '" aria-expanded="false">?</button>' : ''; }
  function tipOf(k) { var h = H[k]; return h ? h[1] : ''; }
  var tipEl = null, tipFor = null;
  function showTip(t) {
    hideTip(); var k = t.getAttribute('data-q'), h = k ? H[k] : null, text = t.getAttribute('data-tip') || (h ? h[1] : ''); if (!text) return;
    tipEl = document.createElement('div'); tipEl.className = 'vsacc-tip'; tipEl.id = 'vsAccTip'; tipEl.setAttribute('role', h ? 'dialog' : 'tooltip');
    if (h) { tipEl.setAttribute('aria-label', h[0]); var b = document.createElement('b'); b.textContent = h[0]; tipEl.appendChild(b); }
    var p = document.createElement('span'); p.id = 'vsAccTipT'; p.textContent = text; tipEl.appendChild(p);
    if (h && h[2] && !t.getAttribute('data-tip')) { var ex = document.createElement('i'); ex.textContent = h[2]; tipEl.appendChild(ex); }
    life.portal(tipEl);
    var r = t.getBoundingClientRect(), w = tipEl.offsetWidth, hh = tipEl.offsetHeight;
    var x = Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2)), y = r.top - hh - 6;
    if (y < 8) y = r.bottom + 6;
    tipEl.style.left = x + 'px'; tipEl.style.top = y + 'px';
    tipFor = t; t.setAttribute('aria-describedby', 'vsAccTipT'); if (t.classList.contains('vsacc-q')) t.setAttribute('aria-expanded', 'true');
  }
  function hideTip() {
    if (tipEl) { tipEl.remove(); tipEl = null; }
    if (tipFor) { tipFor.removeAttribute('aria-describedby'); if (tipFor.classList.contains('vsacc-q')) tipFor.setAttribute('aria-expanded', 'false'); tipFor = null; }
  }
  /* Поведение подсказок — как в ядре ЛК (VSL.popCtl, правило Игоря 16.10): мышь — открывается при наведении и держится, пока курсор
     на кнопке ИЛИ на окне; ушёл — закрывается через outMs (мост без мигания). Сенсор — по нажатию; закрытие — нажатие вне окна,
     повторное нажатие, крестик. Esc закрывает. Фокус клавиатурой открывает, уход фокуса (не внутрь окна) закрывает.
     o: {sel, inMs, outMs, show(el), hide(), box(), owner(), prevent: 'селектор, где гасить действие по умолчанию'} */
  function popCtl(o) {
    var FINE = !!(window.matchMedia && matchMedia('(hover: hover) and (pointer: fine)').matches), tIn = 0, tOut = 0, by = '', ptr = false, mute = false;
    life.listen(document, 'pointerdown', function () { ptr = true; setTimeout(function () { ptr = false; }, 700); }, true);
    function within(n) { var b = o.box(), w = o.owner(); return !!(n && n.nodeType === 1) && (!!(b && b.contains(n)) || !!(w && w.contains(n))); }
    function open(el, how) { clearTimeout(tIn); clearTimeout(tOut); if (o.owner() !== el) o.show(el); if (o.owner() === el) by = how || 'click'; }
    function close() { clearTimeout(tIn); clearTimeout(tOut); by = ''; o.hide(); }
    function closeFocus() { var f = o.owner(); close(); if (f && f.focus && document.body.contains(f)) { mute = true; f.focus(); mute = false; } }
    function trig(n) { var el = n && n.closest && n.closest(o.sel), b = o.box(); return el && life.owns(el) && !(b && b.contains(el)) ? el : null; }
    life.listen(document, 'mouseover', function (e) {
      if (!FINE) return;
      if (o.owner() && within(e.target)) { clearTimeout(tOut); return; }
      var el = trig(e.target); if (!el) return;
      clearTimeout(tIn); tIn = setTimeout(function () { open(el, 'hover'); }, o.inMs);
    });
    life.listen(document, 'mouseout', function (e) {
      if (!FINE) return;
      var el = trig(e.target), rt = e.relatedTarget;
      if (el && rt && el.contains(rt)) return;
      if (el) clearTimeout(tIn);
      if (!o.owner() || !within(e.target) || within(rt)) return;
      clearTimeout(tOut); tOut = setTimeout(close, o.outMs);
    });
    life.listen(document, 'click', function (e) {
      var el = trig(e.target);
      if (el) { if (o.prevent && el.matches(o.prevent)) e.preventDefault(); if (o.owner() === el) { if (by === 'click') close(); else by = 'click'; } else open(el, 'click'); return; }
      if (o.owner() && !within(e.target)) close();
    });
    life.listen(document, 'focusin', function (e) { if (mute || ptr) return; var el = trig(e.target); if (el) open(el, 'focus'); });
    life.listen(document, 'focusout', function (e) { var rt = e.relatedTarget; if (o.owner() && rt && within(e.target) && !within(rt)) close(); });
    life.listen(document, 'keydown', function (e) {
      if (e.key === 'Escape' && o.owner()) { closeFocus(); return; }
      if (e.key !== 'Tab' || !o.owner() || !o.box()) return;   // клавиатура: Tab с «?» — внутрь окна, с последнего — дальше по странице
      var b = o.box(), w = o.owner(), f = [].slice.call(b.querySelectorAll('a[href],button,input,select,textarea')).filter(function (x) { return !x.disabled; });
      if (!f.length) return;
      if (e.target === w && !e.shiftKey) { e.preventDefault(); f[0].focus(); return; }
      var i = f.indexOf(e.target); if (i < 0) return;
      if (e.shiftKey && i === 0) { e.preventDefault(); mute = true; w.focus(); mute = false; }
      else if (!e.shiftKey && i === f.length - 1) { close(); mute = true; w.focus(); mute = false; }
    });
    return { open: open, close: close, closeFocus: closeFocus };
  }
  var tipCtl = popCtl({ sel: '[data-tip],[data-q]', inMs: 150, outMs: 200, show: showTip, hide: hideTip, box: function () { return tipEl; }, owner: function () { return tipFor; }, prevent: '.vsacc-q' });
  life.listen(window, 'scroll', function () { tipCtl.close(); }, { passive: true });

  /* ---------------- окно ---------------- */
  var lastFocus = null;
  function modal(o) {
    closeModal(); tipCtl.close(); lastFocus = document.activeElement;
    var w = document.createElement('div'); w.className = 'vsacc vsacc-modal'; w.setAttribute('role', 'dialog'); w.setAttribute('aria-modal', 'true'); w.setAttribute('aria-label', o.title);
    var foot = (o.buttons || [{ text: 'Закрыть', act: 'close' }]).map(function (b, i) {
      return '<button type="button" class="vsacc-btn ' + (b.cls || '') + '" data-mb="' + i + '"' + (b.tip ? ' data-tip="' + esc(b.tip) + '"' : '') + '>' + esc(b.text) + '</button>';
    }).join('');
    w.innerHTML = '<div class="vsacc-modal__box"><div class="vsacc-modal__head"><h3 class="vsacc-modal__title">' + esc(o.title) + '</h3>' +
      '<button type="button" class="vsacc-btn vsacc-btn--ghost vsacc-btn--sm" data-mclose aria-label="Закрыть окно">✕</button></div>' +
      '<div class="vsacc-modal__body">' + (o.body || '') + '</div><div class="vsacc-modal__foot">' + foot + '</div></div>';
    life.portal(w);
    var api = { el: w, close: closeModal, val: function (n) { var f = w.querySelector('[name="' + n + '"]'); return f ? f.value : ''; } };
    w.addEventListener('click', function (e) {
      if (e.target === w || e.target.closest('[data-mclose]')) { closeModal(); return; }
      var b = e.target.closest('[data-mb]'); if (b) { var d = o.buttons[+b.getAttribute('data-mb')]; if (d.act === 'close') closeModal(); else d.act(api, b); return; }
      if (e.target.closest('[data-q]')) return;   // «?» — общая логика подсказок (popCtl)
      if (o.onClick) o.onClick(e, api);
    });
    w.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeModal(); });
    var f = w.querySelector('input,select,textarea,[data-mb]'); if (f) f.focus();
    if (o.onOpen) o.onOpen(api);
    return api;
  }
  function closeModal() { var m = document.querySelector('.vsacc-modal'); if (m) { m.remove(); hideTip(); if (lastFocus && lastFocus.focus) lastFocus.focus(); } }
  var hintBack = null;
  function hint(k, inModal) {
    var h = H[k]; if (!h) return;
    var body = '<p>' + esc(h[1]) + '</p>' + (h[2] ? '<p class="vsacc-muted" style="margin-top:8px">' + esc(h[2]) + '</p>' : '');
    if (inModal) { var box = document.querySelector('.vsacc-modal__body'); if (box) { var n = document.createElement('div'); n.className = 'vsacc-note'; n.innerHTML = '<b>' + esc(h[0]) + '.</b> ' + esc(h[1]); box.insertBefore(n, box.firstChild); } return; }
    modal({ title: h[0], body: body, buttons: [{ text: 'Понятно', cls: 'vsacc-btn--main', act: 'close' }] });
  }

  /* ---------------- каркас ---------------- */
  var TABS = [['summary', 'Сводка', 'Деньги и ВикКойны за период'], ['coinreport', 'Учёт ВикКойнов', 'Начисления, движения и текущие остатки'], ['clients', 'Клиенты', 'Выписка по любому клиенту'], ['recon', 'Сверка', 'Платежи ↔ банк ↔ заказы ↔ чеки'],
    ['rules', 'Контроль правил', 'Нарушения правил денег и ВикКойнов'], ['ads', 'Реклама', 'Показы, клики, отчёты заказчикам, ОРД'],
    ['coins', 'Ручные начисления', 'Компенсации с подтверждением'], ['memo', 'Памятка', 'Как всё считается, комиссии банков, калькулятор'], ['log', 'Журнал', 'Кто и что делал']];
  var S = { tab: root.getAttribute('data-tab') || 'summary', from: monthStart(mskToday()), to: mskToday(), preset: 'month', seg: 'all', client: null, clientFilter: 'all',
            alertStatus: 'new', alertRule: '', alertPage: 1, prefillUid: '' };
  if (!TABS.some(function (t) { return t[0] === S.tab; })) S.tab = 'summary';

  root.innerHTML = '<div class="vsacc-top"><div><h1 class="vsacc-h1">Бухгалтер ' + q('section') + '</h1><p class="vsacc-sub">Деньги, ВикКойны, сверки и отчёты — по учёту сайта, без второго учёта.</p></div>' +
    '<span class="vsacc-role" data-q="role">' + (ROLE === 'owner' ? 'Владелец' : 'Бухгалтер') + '</span></div>' +
    '<div class="vsacc-tabs" role="tablist" aria-label="Разделы">' + TABS.map(function (t) {
      return '<button type="button" class="vsacc-btn vsacc-btn--sm" role="tab" data-tab="' + t[0] + '" data-tip="' + esc(t[2]) + '">' + esc(t[1]) + '</button>';
    }).join('') + '</div><div id="vsAccView" aria-live="polite"></div>';
  var view = root.querySelector('#vsAccView');

  var actions = {};
  root.addEventListener('click', function (e) {
    var qb = e.target.closest('[data-q]');
    if (qb && qb.classList.contains('vsacc-q')) return;   // «?» — общая логика подсказок (popCtl)
    var tb = e.target.closest('button[data-tab]'); if (tb && root.contains(tb)) { go(tb.getAttribute('data-tab')); return; }
    var a = e.target.closest('[data-act]'); if (a && actions[a.getAttribute('data-act')]) { e.preventDefault(); actions[a.getAttribute('data-act')](a.getAttribute('data-arg'), a); }
  });
  root.addEventListener('change', function (e) { var a = e.target.closest('[data-change]'); if (a && actions[a.getAttribute('data-change')]) actions[a.getAttribute('data-change')](a.value, a); });
  root.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target.matches('[data-enter]')) { e.preventDefault(); actions[e.target.getAttribute('data-enter')](e.target.value, e.target); } });

  function go(tab) {
    if (!TABS.some(function (t) { return t[0] === tab; })) return;
    life.nextView(); shownSummary = null; tipCtl.close(); closeModal();
    S.tab = tab;
    root.querySelectorAll('button[data-tab]').forEach(function (b) { var on = b.getAttribute('data-tab') === tab; b.setAttribute('aria-pressed', on ? 'true' : 'false'); b.setAttribute('aria-selected', on ? 'true' : 'false'); });
    history.replaceState(null, '', tabUrl(location.href, tab, screenKey));
    actions = {}; bindCommon();
    if (tab === 'ads' && !FLAGS.ads) { periodReload = null; view.innerHTML = '<div class="vsacc-note">Вкладка «Реклама» выключена в настройках сайта. Данные и действия недоступны.</div>'; return; }
    ({ summary: rSummary, coinreport: rCoinReport, clients: rClients, recon: function () { rAlerts('recon'); }, rules: function () { rAlerts('rules'); }, ads: rAds, coins: rCoins, memo: rMemo, log: rLog })[tab]();
  }
  function loading() { life.nextView(); shownSummary = null; tipCtl.close(); closeModal(); view.innerHTML = '<div class="vsacc-load">Загружаем…</div>'; }
  function errBox(e, retry) {
    view.innerHTML = '<div class="vsacc-note vsacc-note--bad">' + esc((e && e.message) || 'Не получилось загрузить') + '</div><button type="button" class="vsacc-btn" data-act="retry">Повторить</button>';
    actions.retry = retry;
  }

  /* панель периода (сводка, выписка, реклама) */
  function periodBar(withSeg) {
    var P = [['today', 'Сегодня'], ['yesterday', 'Вчера'], ['month', 'Этот месяц'], ['prev', 'Прошлый месяц'], ['custom', 'Свой период']];
    return '<div class="vsacc-bar"><span class="vsacc-seg" role="group" aria-label="Период">' + P.map(function (p) {
      return '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="preset" data-arg="' + p[0] + '" aria-pressed="' + (S.preset === p[0]) + '">' + p[1] + '</button>';
    }).join('') + '</span>' + q('period') +
      '<span' + (S.preset === 'custom' ? '' : ' hidden') + ' data-custom style="display:inline-flex;gap:6px;align-items:end;flex-wrap:wrap"><label class="vsacc-field">С<input type="date" name="from" value="' + esc(S.from) + '" max="' + mskToday() + '"></label>' +
      '<label class="vsacc-field">По<input type="date" name="to" value="' + esc(S.to) + '" max="' + mskToday() + '"></label><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="applyPeriod">Показать</button></span>' +
      (withSeg ? '<span class="vsacc-seg" role="group" aria-label="Тип профиля">' + [['all', 'Все'], ['private', 'Частные лица'], ['business', 'Бизнес']].map(function (s) {
        return '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="seg" data-arg="' + s[0] + '" aria-pressed="' + (S.seg === s[0]) + '">' + s[1] + '</button>';
      }).join('') + '</span>' + q('seg') : '') + '</div>';
  }
  var periodReload = null;
  function bindCommon() {
    actions.preset = function (p) {
      var t = mskToday(); S.preset = p;
      if (p === 'today') { S.from = S.to = t; } else if (p === 'yesterday') { S.from = S.to = addDays(t, -1); }
      else if (p === 'month') { S.from = monthStart(t); S.to = t; } else if (p === 'prev') { var pm = prevMonth(t); S.from = pm[0]; S.to = pm[1]; }
      else { var c = view.querySelector('[data-custom]'); if (c) c.hidden = false; view.querySelectorAll('[data-act=preset]').forEach(function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-arg') === 'custom'); }); return; }
      if (periodReload) periodReload();
    };
    actions.applyPeriod = function () {
      var f = view.querySelector('input[name=from]').value, t = view.querySelector('input[name=to]').value;
      var checked; try { checked = strict.period(f, t, S.seg); } catch (e) { fail(e); return; }
      S.from = checked.from; S.to = checked.to; S.preset = 'custom'; if (periodReload) periodReload();
    };
    actions.seg = function (s) { S.seg = s; if (periodReload) periodReload(); };
  }
  function tile(key, val, label, act, arg, mod, small) {
    return '<button type="button" class="vsacc-tile' + (mod ? ' vsacc-tile--' + mod : '') + '" data-act="' + act + '"' + (arg != null ? ' data-arg="' + esc(arg) + '"' : '') +
      ' data-tip="' + esc(tipOf(key)) + '"><b>' + val + '</b><span>' + esc(label) + '</span>' + (small ? '<small>' + small + '</small>' : '') + '</button>';
  }
  function th(text, key, n) { return '<th' + (n ? ' class="n"' : '') + ' scope="col"' + (key ? ' data-tip="' + esc(tipOf(key)) + '"' : '') + '>' + esc(text) + (key ? ' ' + q(key) : '') + '</th>'; }

  /* ================= УЧЁТ ВИККОЙНОВ ================= */
  function rCoinReport() {
    periodReload = rCoinReport; loading();
    get('/summary', { from: S.from, to: S.to, seg: S.seg }).then(function (d) {
      var c = d.coins;
      var h = '<h2 class="vsacc-h2">Учёт ВикКойнов</h2>' + periodBar(true);
      h += '<div class="vsacc-note">Начисления и движения: с ' + esc(d.period.from) + ' по ' + esc(d.period.to) +
        ' включительно, по московскому времени. Суммы показаны в целых ВикКойнах. Дробная часть не показывается; итог считается по исходным суммам.</div>';
      h += '<div class="vsacc-panel"><h3 class="vsacc-h2">За выбранный период</h3><div class="vsacc-tiles">' +
        tile('coin_report_credit', coins(c.credited_total), 'Начислено', 'scrollTo', 'vsAccCoinReportKinds') +
        tile('c_spent', coins(c.spent), 'Списано на скидки', 'explain', 'c_spent') +
        tile('c_exp', coins(c.expired), 'Сгорело', 'explain', 'c_exp') +
        tile('coin_report_cancel', coins(c.cancelled), 'Отменено / отклонено', 'explain', 'coin_report_cancel') +
        tile('coin_report_restore', coins(c.restored), 'Вернулось после отказов', 'explain', 'coin_report_restore') + '</div>';
      h += '<div id="vsAccCoinReportKinds" tabindex="-1"><h3 class="vsacc-h2">Начисления по видам ' + q('coin_report_credit') + '</h3>' +
        '<div class="vsacc-tw"><table class="vsacc-t"><thead><tr>' + th('Вид начисления') + th('Начислений', null, 1) + th('ВикКойнов', null, 1) + '</tr></thead><tbody>' +
        c.credited.map(function (k) { return '<tr' + (k.amount ? '' : ' class="vsacc-muted"') + '><td>' + esc(k.title) + '</td><td class="n">' + num(k.count) + '</td><td class="n">' + coins(k.amount) + '</td></tr>'; }).join('') +
        '</tbody></table></div><p class="vsacc-muted">Начислено — исходная сумма партий, созданных в выбранные дни. Партии на проверке и отклонённые не входят. ' +
        'Последующее расходование и окончание срока не уменьшают эту сумму; они показаны в движениях за период. ' +
        'Если вид полезного действия не определён однозначно, начисление учитывается один раз в общей строке полезных действий.</p></div></div>';
      h += '<div class="vsacc-panel"><h3 class="vsacc-h2">Остатки сейчас</h3><div class="vsacc-tiles">' +
        tile('c_circ', coins(c.circulation), 'В обороте сейчас', 'explain', 'c_circ') +
        tile('c_review', coins(c.review_now), 'На проверке сейчас', 'explain', 'c_review') +
        '</div><p class="vsacc-muted">Текущие остатки выбранного типа профилей. Это состояние на момент запроса, а не остаток на конец выбранного периода.</p></div>';
      h += '<div class="vsacc-panel"><h3 class="vsacc-h2">Проверка правил за период</h3><p><b>Доля оплат ВикКойнами: ' + esc(c.share_pct) + ' %</b> ' + q('c_share') +
        '</p><p class="vsacc-muted">Доля рассчитана по всем оплаченным заказам периода. Ограничение 50 % проверяется отдельно в каждом заказе.</p><div class="vsacc-bar">' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm' + (c.over50_count ? ' vsacc-btn--bad' : '') + '" data-act="toRules" data-arg="rule_coins_over_50">Больше 50 %: ' + num(c.over50_count) + '</button>' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm' + (c.forbidden_count ? ' vsacc-btn--bad' : '') + '" data-act="toRules" data-arg="rule_coins_forbidden">Где нельзя: ' + num(c.forbidden_count) + '</button></div></div>';
      h += '<div class="vsacc-bar"><button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="openManual">Ручные начисления</button>' +
        '<span class="vsacc-muted">Заявки и подтверждения находятся в отдельной вкладке.</span></div>';
      view.innerHTML = h;
      actions.explain = function (k) { hint(k); };
      actions.scrollTo = function (id) { var t = document.getElementById(id); if (t) { t.scrollIntoView({ behavior: 'smooth', block: 'start' }); t.focus({ preventScroll: true }); } };
      actions.toRules = function (r) { S.alertRule = r; S.alertStatus = 'all'; go('rules'); };
      actions.openManual = function () { go('coins'); };
    }).catch(function (e) { errBox(e, rCoinReport); });
  }

  /* ================= СВОДКА ================= */
  function rSummary() {
    periodReload = rSummary; loading();
    get('/summary', { from: S.from, to: S.to, seg: S.seg }).then(function (d) {
      var m = d.money, c = d.coins, al = d.alerts || {}, feeUnknown = strict.feeState(m) === 'unknown';
      var openAlerts = (al.recon || 0) + (al.rules || 0);
      var maxV = 1; (d.days || []).forEach(function (x) { maxV = Math.max(maxV, Number(x.revenue), Number(x.paid_in)); });
      var h = periodBar(true);
      if (feeUnknown) h += '<div class="vsacc-note vsacc-note--warn">Ставки комиссий не заполнены. Комиссии и чистый приход пока не рассчитаны.</div>';
      if (Number(c.over50_count) || Number(c.forbidden_count)) h += '<div class="vsacc-note vsacc-note--bad">Есть нарушения правил ВикКойнов: больше 50 % — ' + num(c.over50_count) + ', где нельзя — ' + num(c.forbidden_count) + '. <button type="button" class="vsacc-btn vsacc-btn--sm" data-act="toRules" data-arg="rule_coins_over_50">Показать</button></div>';
      h += '<div class="vsacc-tiles">' +
        tile('revenue', rub(m.revenue), 'Выручка по услугам', 'scrollTo', 'vsAccGroups') +
        tile('paid_in', rub(m.paid_in), 'Поступило денег', 'explain', 'paid_in') +
        tile('refunds', rub(m.refunds_card), 'Возвраты на карту', 'explain', 'refunds', null, 'в Кошелёк: ' + rub(m.refunds_wallet)) +
        tile('fees', (feeUnknown ? '—' : rub(m.fees)), 'Комиссии эквайеров', 'explain', 'fees', null, m.fees_estimated ? 'оценка' : 'по данным банков') +
        tile('net', (feeUnknown ? '—' : rub(m.net)), 'Чистый приход', 'explain', 'net', 'ok') +
        tile('usn', rub(m.usn6), 'УСН 6 % (справочно)', 'explain', 'usn') +
        tile('fee3', rub(m.fee3), 'Сбор 3 % с рекламы', 'explain', 'fee3', null, 'оценка') +
        tile('alerts', num(openAlerts), 'Сигналов ждут проверки', 'toRecon', null, openAlerts ? 'warn' : 'ok') + '</div>';
      h += '<div class="vsacc-cols"><div class="vsacc-panel" id="vsAccGroups" tabindex="-1"><h2 class="vsacc-h2">Выручка по услугам ' + q('revenue') + '</h2>';
      if (!m.groups.length) h += '<div class="vsacc-empty">За этот период оплаченных услуг нет.</div>';
      else {
        h += '<div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('Услуга') + th('Заказов', 'g_count', 1) + th('Деньгами', 'g_money', 1) + th('ВикКойнами', 'g_coins', 1) + th('Доля ВК', 'g_share', 1) + '</tr></thead><tbody>';
        m.groups.forEach(function (g) {
          h += '<tr><td class="wide" data-l="Услуга"><b>' + esc(g.title) + '</b></td><td class="n" data-l="Заказов">' + num(g.count) + '</td><td class="n" data-l="Деньгами">' + rub(g.money) +
            '</td><td class="n" data-l="ВикКойнами">' + coins(g.coins) + '</td><td class="n" data-l="Доля ВК">' + esc(g.coins_share) + ' %</td></tr>';
        });
        h += '</tbody><tfoot><tr><td>Итого</td><td></td><td class="n">' + rub(m.revenue) + '</td><td></td><td></td></tr></tfoot></table></div>';
      }
      h += '<div class="vsacc-bar" style="margin:12px 0 0"><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="exp" data-arg="xlsx" data-tip="Сводка за период в Excel (защищено от формул)">Excel</button>' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm" data-act="exp" data-arg="pdf" data-tip="Сводка в PDF или страница для печати">PDF</button>' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="exp" data-arg="csv" data-tip="Таблица CSV для 1С и других программ">CSV</button></div></div>';
      var md = d.media;   // пакет 43: фото и видео к объявлению — по размерам пакетов, подарки, возвраты
      if (md && ((md.rows || []).length || Number(md.gift) || Number(md.refunds))) {
        h += '<div class="vsacc-panel"><h2 class="vsacc-h2">Фото и видео к объявлению</h2><div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('Позиция') + th('Заказов', null, 1) + th('Деньгами', null, 1) + th('ВикКойнами', null, 1) + '</tr></thead><tbody>' +
          (md.rows || []).map(function (r) { return '<tr><td class="wide" data-l="Позиция">' + esc(r.title) + '</td><td class="n" data-l="Заказов">' + num(r.count) + '</td><td class="n" data-l="Деньгами">' + rub(r.money) + '</td><td class="n" data-l="ВикКойнами">' + coins(r.coins) + '</td></tr>'; }).join('') +
          '</tbody></table></div><p class="vsacc-muted">Подарено ВикКойнов за пакеты фото: ' + coins(md.gift) + ' (' + num(md.gift_count) + ' начислений) · возвраты за отклонённые ролики и непрошедшие объявления: ' + rub(md.refunds) + ' (' + num(md.refunds_count) + ').</p></div>';
      }
      h += '<div class="vsacc-panel"><h2 class="vsacc-h2">По дням ' + q('days') + '</h2>';
      if (!(d.days || []).length) h += '<div class="vsacc-empty">Нет данных за период.</div>';
      else {
        h += '<div class="vsacc-chart" role="img" aria-label="Выручка и пополнения по дням">' + d.days.map(function (x) {
          return '<div data-tip="' + esc(x.day + ': услуги ' + rub(x.revenue) + ', пополнения ' + rub(x.paid_in)) + '"><i style="height:' + Math.round(Number(x.revenue) / maxV * 100) + '%"></i><i style="height:' + Math.round(Number(x.paid_in) / maxV * 100) + '%"></i></div>';
        }).join('') + '</div><div class="vsacc-legend"><span>Услуги</span><span>Пополнения Кошелька</span></div>';
      }
      h += '</div></div>';
      h += '<div class="vsacc-panel"><h2 class="vsacc-h2">ВикКойны ' + q('c_cred') + '</h2><div class="vsacc-tiles">' +
        tile('c_cred', coins(c.credited_total), 'Начислено', 'scrollTo', 'vsAccCoinKinds') + tile('c_spent', coins(c.spent), 'Списано на скидки', 'explain', 'c_spent') +
        tile('c_exp', coins(c.expired), 'Сгорело', 'explain', 'c_exp') + tile('c_circ', coins(c.circulation), 'В обороте сейчас', 'explain', 'c_circ') +
        tile('c_review', coins(c.review_now), 'На проверке', 'explain', 'c_review') + '</div>';
      var share = Math.min(100, Number(c.share_pct) || 0);
      h += '<div class="vsacc-cols"><div id="vsAccCoinKinds" tabindex="-1"><div class="vsacc-tw"><table class="vsacc-t"><thead><tr>' + th('Вид начисления') + th('Начислений', null, 1) + th('ВикКойнов', null, 1) + '</tr></thead><tbody>' +
        c.credited.map(function (k) { return '<tr' + (Number(k.amount) ? '' : ' class="vsacc-muted"') + '><td>' + esc(k.title) + '</td><td class="n">' + (k.count != null ? num(k.count) : '—') + '</td><td class="n">' + coins(k.amount) + '</td></tr>'; }).join('') +
        '<tr><td>Отменено / отклонено</td><td class="n">—</td><td class="n">' + coins(c.cancelled) + '</td></tr><tr><td>Вернулись после отказов</td><td class="n">—</td><td class="n">' + coins(c.restored) + '</td></tr></tbody></table></div>' +
        '<p class="vsacc-muted">Подтверждение телефона и e-mail — один подарок новичку (за первый подтверждённый контакт), поэтому это одна строка. ' + q('c_kinds') + '</p></div>' +
        '<div><p data-tip="' + esc(tipOf('c_share')) + '"><b>Доля оплат ВикКойнами: ' + esc(c.share_pct) + ' %</b> ' + q('c_share') + '</p>' +
        '<div class="vsacc-meter" aria-hidden="true"><i style="width:' + share + '%"></i><em></em></div><p class="vsacc-muted">Красная черта — предел 50 % в одном заказе.</p>' +
        '<div class="vsacc-bar" style="margin-top:10px">' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm' + (Number(c.over50_count) ? ' vsacc-btn--bad' : '') + '" data-act="toRules" data-arg="rule_coins_over_50" data-tip="' + esc(tipOf('c_over')) + '">Больше 50 %: ' + num(c.over50_count) + '</button>' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm' + (Number(c.forbidden_count) ? ' vsacc-btn--bad' : '') + '" data-act="toRules" data-arg="rule_coins_forbidden" data-tip="' + esc(tipOf('c_forb')) + '">Где нельзя: ' + num(c.forbidden_count) + '</button></div></div></div></div>';
      view.innerHTML = h;
      actions.explain = function (k) {
        var extra = '';
        if (k === 'paid_in') extra = dlist([['Оплаты услуг картой/СБП', rub(m.paid_in_orders)], ['Пополнения Кошелька', rub(m.paid_in_topups)], ['Итого', rub(m.paid_in)]]);
        if (k === 'refunds') extra = dlist([['На карту (чеки возврата)', rub(m.refunds_card)], ['В Кошелёк', rub(m.refunds_wallet)]]);
        if (k === 'fees') extra = (m.fees_table_empty ? '<div class="vsacc-note vsacc-note--warn">Таблица комиссий не заполнена — вкладка «Памятка».</div>' : '') + ((m.fees_by || []).length ? '<div class="vsacc-tw"><table class="vsacc-t"><thead><tr><th>Банк, способ</th><th class="n">Платежей</th><th class="n">Сумма</th><th class="n">Комиссия</th><th class="n">Чистыми</th></tr></thead><tbody>' + m.fees_by.map(function (f) { return '<tr><td>' + esc((PNAME[f.provider] || f.provider) + ', ' + (MNAME[f.method] || f.method)) + '</td><td class="n">' + num(f.count) + '</td><td class="n">' + rub(f.amount) + '</td><td class="n">' + (feeUnknown ? '—' : rub(f.fee)) + '</td><td class="n">' + (feeUnknown ? '—' : rub(f.net)) + '</td></tr>'; }).join('') + '</tbody></table></div>' : '');
        if (k === 'net') extra = dlist([['Поступило', rub(m.paid_in)], ['− возвраты на карту', rub(m.refunds_card)], ['− комиссии', (feeUnknown ? '—' : rub(m.fees))], ['= чистый приход', (feeUnknown ? '—' : rub(m.net))]]);
        if (k === 'usn') extra = dlist([['База (поступило − возвраты на карту)', rub(m.usn_base)], ['6 %', rub(m.usn6)]]);
        if (k === 'fee3') extra = dlist([['Выручка от рекламы', rub(m.ads)], ['3 %', rub(m.fee3)]]);
        var btns = [{ text: 'Закрыть', act: 'close' }];
        if (k === 'fee3' && FLAGS.ads) btns.unshift({ text: 'Открыть «Реклама»', cls: 'vsacc-btn--main', act: function () { closeModal(); go('ads'); } });
        if (k === 'fees') btns.unshift({ text: 'Ставки банков', cls: 'vsacc-btn--main', act: function () { closeModal(); go('memo'); } });
        if (k === 'refunds') btns.unshift({ text: 'Сверка возвратов', act: function () { closeModal(); S.alertRule = 'recon_refund_no_receipt'; go('recon'); } });
        modal({ title: H[k][0], body: '<p>' + esc(H[k][1]) + '</p>' + (H[k][2] ? '<p class="vsacc-muted" style="margin:6px 0 10px">' + esc(H[k][2]) + '</p>' : '') + extra, buttons: btns });
      };
      actions.scrollTo = function (id) { var t = document.getElementById(id); if (t) { t.scrollIntoView({ behavior: 'smooth', block: 'start' }); t.focus({ preventScroll: true }); } };
      actions.toRecon = function () { S.alertRule = ''; S.alertStatus = 'new'; go((al.recon || !al.rules) ? 'recon' : 'rules'); };
      actions.toRules = function (r) { S.alertRule = r; S.alertStatus = 'all'; go('rules'); };
      actions.exp = function (f) { dl('/summary', { from: S.from, to: S.to, seg: S.seg, format: f }); };
    }).catch(function (e) { errBox(e, rSummary); });
  }
  function dlist(rows) { return '<dl class="vsacc-kv">' + rows.map(function (r) { return '<dt>' + esc(r[0]) + '</dt><dd>' + esc(r[1]) + '</dd>'; }).join('') + '</dl>'; }

  /* ================= КЛИЕНТЫ И ВЫПИСКА ================= */
  function rClients() {
    life.nextView(); shownSummary = null;
    periodReload = function () { if (S.client) rStatement(S.client); };
    if (S.client) { rStatement(S.client); return; }
    view.innerHTML = '<div class="vsacc-panel"><h2 class="vsacc-h2">Найти клиента ' + q('search') + '</h2><div class="vsacc-bar"><label class="vsacc-field vsacc-grow">ID, e-mail, телефон или имя' +
      '<input type="search" name="q" autocomplete="off" maxlength="120" data-enter="search" placeholder="Например, 10452" data-tip="' + esc(tipOf('search')) + '"></label>' +
      '<button type="button" class="vsacc-btn vsacc-btn--main" data-act="search">Найти</button></div><div id="vsAccFound"></div></div>';
    var inp = view.querySelector('input[name=q]'); inp.focus();
    actions.search = function () {
      var v = inp.value.trim(), box = view.querySelector('#vsAccFound');
      if (v.length < 2) { toast('Введите хотя бы 2 символа', true); return; }
      box.innerHTML = '<div class="vsacc-load">Ищем…</div>';
      get('/client', { act: 'search', q: v }).then(function (d) {
        if (!d.items.length) { box.innerHTML = '<div class="vsacc-empty">Никого не нашли. Проверьте ID или введите почту полностью.</div>'; return; }
        box.innerHTML = '<div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('ID') + th('Имя') + th('Контакт') + th('Тип') + th('С нами с') + '<th></th></tr></thead><tbody>' +
          d.items.map(function (u) {
            return '<tr><td data-l="ID">' + esc(u.id) + '</td><td data-l="Имя">' + esc(u.name) + '</td><td data-l="Контакт">' + esc(u.contact) + '</td><td data-l="Тип">' + (u.seg === 'business' ? 'Бизнес' : 'Частное лицо') +
              '</td><td data-l="С нами с">' + esc(u.registered || '—') + '</td><td class="wide"><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="open" data-arg="' + esc(u.id) + '" data-tip="Все операции клиента по датам">Выписка</button></td></tr>';
          }).join('') + '</tbody></table></div>';
      }).catch(fail);
    };
    actions.open = function (id) { S.client = +id; S.clientFilter = 'all'; rStatement(S.client); };
  }
  var SRC = { wallet: 'Кошелёк', payment: 'Платёж банка', order: 'Заказ', coins: 'ВикКойны', refund: 'Возврат', receipt: 'Чек' };
  var ST = { done: ['Проведено', 'ok'], succeeded: ['Успешно', 'ok'], paid: ['Оплачен', 'ok'], active: ['Действует', 'ok'], completed: ['Завершён', 'ok'], expired: ['Закончился', ''], scheduled: ['Запланирован', 'info'],
    pending: ['Ждём', 'warn'], awaiting_payment: ['Ждёт оплату', 'warn'], canceled: ['Отменён', ''], cancelled: ['Отменён', ''], failed: ['Ошибка', 'bad'], refunded: ['Возвращён', 'info'], partially_refunded: ['Частичный возврат', 'info'] };
  function stBadge(s) { var x = ST[s] || [s || '—', '']; return '<span class="vsacc-st' + (x[1] ? ' vsacc-st--' + x[1] : '') + '">' + esc(x[0]) + '</span>'; }
  function rStatement(uid) {
    loading();
    get('/client', { act: 'statement', uid: uid, from: S.from, to: S.to }).then(function (d) {
      var u = d.user, f = S.clientFilter;
      var ops = d.ops.filter(function (o) { return f === 'all' || o.src === f || (f === 'payment' && o.src === 'payment'); });
      var h = '<div class="vsacc-bar"><button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="back" data-tip="Вернуться к поиску клиентов">← К поиску</button></div>' +
        '<div class="vsacc-panel"><h2 class="vsacc-h2">Выписка: ID ' + esc(u.id) + ' · ' + esc(u.name) + '</h2><p class="vsacc-muted" id="vsAccContact">' + esc(u.contact) + ' · ' + (u.seg === 'business' ? 'Бизнес' : 'Частное лицо') +
        ' · с ' + esc(u.registered || '—') + '</p></div>' + periodBar(false);
      if (!d.check.ok) h += '<div class="vsacc-note vsacc-note--bad" data-tip="' + esc(tipOf('st_check')) + '">ВикКойны не сходятся: по движениям ' + coins(d.check.coins_calc) + ', по балансу сайта ' + coins(d.check.coins_now) + '. Сообщите разработчику (ТЗ 2.5). ' + q('st_check') + '</div>';
      h += '<div class="vsacc-tiles">' + tile('st_open', rub(d.opening.wallet), 'Кошелёк на начало', 'explain2', 'st_open', null, 'ВикКойны: ' + coins(d.opening.coins)) +
        tile('st_close', rub(d.closing.wallet), 'Кошелёк на конец', 'explain2', 'st_close', null, 'ВикКойны: ' + coins(d.closing.coins)) +
        tile('st_paid', rub(d.totals.paid), 'Оплачено через банк', 'explain2', 'st_paid') + tile('st_ref', rub(d.totals.refunded), 'Возвращено на карту', 'explain2', 'st_ref') +
        tile('c_cred', '+' + num(d.totals.coins_in) + ' / −' + num(d.totals.coins_out), 'ВикКойны: пришло / ушло', 'filter', 'coins') + '</div>';
      h += '<div class="vsacc-panel"><div class="vsacc-bar"><span class="vsacc-seg" role="group" aria-label="Что показать">' + [['all', 'Всё'], ['wallet', 'Кошелёк'], ['payment', 'Платежи'], ['order', 'Заказы'], ['coins', 'ВикКойны'], ['refund', 'Возвраты'], ['receipt', 'Чеки']].map(function (x) {
        return '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="filter" data-arg="' + x[0] + '" aria-pressed="' + (f === x[0]) + '">' + x[1] + '</button>';
      }).join('') + '</span>' + q('st_filter') + '</div>';
      if (!ops.length) h += '<div class="vsacc-empty">Операций за период нет.</div>';
      else {
        h += '<div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('Дата (МСК)') + th('Вид') + th('Операция') + th('Деньги', null, 1) + th('ВикКойны', null, 1) + th('Статус', 'a_status') + th('Заказ / чек') + '</tr></thead><tbody>' +
          ops.map(function (o) {
            return '<tr><td data-l="Дата">' + esc(o.at) + '</td><td data-l="Вид">' + esc(SRC[o.src] || o.src) + '</td><td class="wide" data-l="Операция">' + esc(o.title) + (o.balance ? '<div class="vsacc-muted">остаток ' + rub(o.balance) + '</div>' : '') + (o.amount_info ? '<div class="vsacc-muted">сумма чека ' + rub(o.amount_info) + '</div>' : '') + (o.fee ? '<div class="vsacc-muted" data-tip="Комиссия банка по таблице «Памятки» и сколько осталось ВикСейл">комиссия банка ' + rub(o.fee) + ' · чистыми ' + rub(o.net) + '</div>' : '') +
              '</td><td class="n ' + moneySign(o.money) + '" data-l="Деньги">' + (o.money ? rub(o.money) : '—') + '</td><td class="n ' + sign(o.coins) + '" data-l="ВикКойны">' + (o.coins ? (o.coins > 0 ? '+' : '') + num(o.coins) : '—') +
              '</td><td data-l="Статус">' + stBadge(o.status) + '</td><td data-l="Заказ / чек">' + (o.order_id ? '№ ' + esc(o.order_id) : '') + (o.receipt_id ? ' чек ' + esc(o.receipt_id) : '') + (!o.order_id && !o.receipt_id ? '—' : '') + '</td></tr>';
          }).join('') + '</tbody></table></div>';
      }
      h += '<div class="vsacc-bar" style="margin-top:12px"><button type="button" class="vsacc-btn vsacc-btn--main" data-act="sexp" data-arg="pdf" data-tip="Выписка в PDF (контакты маской)">Скачать PDF</button>' +
        '<button type="button" class="vsacc-btn" data-act="sexp" data-arg="xlsx" data-tip="Выписка в Excel (защищено от формул)">Excel</button><button type="button" class="vsacc-btn vsacc-btn--ghost" data-act="sexp" data-arg="csv" data-tip="Выписка CSV">CSV</button>' +
        '<button type="button" class="vsacc-btn" data-act="saved" data-tip="' + esc(tipOf('saved')) + '">Сохранённые выписки (' + d.saved.length + ')</button>' +
        (FLAGS.manual_coins ? '<button type="button" class="vsacc-btn vsacc-btn--warm" data-act="toCoins" data-tip="' + esc(tipOf('manual')) + '">Начислить ВикКойны</button>' : '') +
        (d.can_reveal ? '<button type="button" class="vsacc-btn vsacc-btn--ghost" data-act="reveal" data-tip="' + esc(tipOf('reveal')) + '">Показать контакты</button>' : '') + '</div></div>';
      view.innerHTML = h;
      actions.back = function () { S.client = null; rClients(); };
      actions.filter = function (x) { S.clientFilter = x; rStatement(uid); };
      actions.explain2 = function (k) { hint(k); };
      actions.sexp = function (fm) { dl('/client', { act: 'export', uid: uid, from: S.from, to: S.to, format: fm }); };
      actions.saved = function () {
        modal({ title: 'Сохранённые выписки', body: '<p class="vsacc-muted" style="margin-bottom:10px">' + esc(tipOf('saved')) + '</p>' + (d.saved.length ? '<table class="vsacc-t"><tbody>' + d.saved.map(function (s) {
          return '<tr><td>' + esc(s.month) + '</td><td class="vsacc-muted">сохранена ' + esc(s.created_at) + '</td><td class="n"><button type="button" class="vsacc-btn vsacc-btn--sm" data-sv="' + esc(s.id) + '">Скачать</button></td></tr>';
        }).join('') + '</tbody></table>' : '<div class="vsacc-empty">Пока нет: первая сохранится 1-го числа следующего месяца.</div>'),
          onClick: function (e) { var b = e.target.closest('[data-sv]'); if (b) dl('/client', { act: 'saved', id: b.getAttribute('data-sv'), format: 'pdf' }); } });
      };
      actions.toCoins = function () { S.prefillUid = String(uid); go('coins'); };
      actions.reveal = function () {
        modal({ title: 'Показать контакты полностью?', body: '<p>Полные имя, почта и телефон клиента ID ' + esc(uid) + '. Просмотр запишется в журнал. Не копируйте данные во внешние сервисы.</p>',
          buttons: [{ text: 'Показать', cls: 'vsacc-btn--main', act: function () {
            get('/client', { act: 'reveal', uid: uid }).then(function (r) {
              closeModal(); var c = view.querySelector('#vsAccContact'); if (c) c.textContent = [r.name, r.email, r.phone].filter(Boolean).join(' · ');
              toast('Показано. Запись в журнале сделана.');
            }).catch(fail);
          } }, { text: 'Отмена', act: 'close' }] });
      };
    }).catch(function (e) { errBox(e, function () { rStatement(uid); }); });
  }

  /* ================= СВЕРКА и КОНТРОЛЬ ПРАВИЛ ================= */
  var HELP = {
    recon_bank_no_order: ['Банк прислал «оплачено», но сайт не провёл заказ (сумма не совпала, заказ не найден или уже отменён).', 'Проверьте платёж в кабинете банка. Если заказ отменён — нужен возврат клиенту. Если сумма другая — задача разработчику.'],
    recon_order_no_bank: ['Заказ отмечен оплаченным, а уведомления банка об оплате нет.', 'Найдите платёж в кабинете банка. Нет платежа — задача разработчику: услуга включилась без денег.'],
    recon_no_receipt: ['Оплата прошла больше часа назад, а чека 54-ФЗ нет.', 'Чек обязателен. Проверьте журнал кассы; если касса не ответила — повторная отправка чека (задача разработчику).'],
    recon_receipt_failed: ['Касса не приняла чек или он завис.', 'Проверьте кабинет кассы (ЮKassa → Чеки). Исправить данные и отправить повторно.'],
    recon_receipt_amount: ['Сумма в чеке не равна сумме, оплаченной деньгами.', 'Обычно ошибка учёта скидки ВикКойнами в чеке. Задача разработчику, при необходимости — чек коррекции.'],
    recon_topup_no_receipt: ['Пополнение Кошелька прошло, а чека «аванс» нет.', 'Как и для оплат: чек обязателен. Проверить кассу.'],
    recon_refund_no_receipt: ['Деньги вернули на карту, а чека возврата нет или он меньше суммы.', 'Сформировать чек возврата через кассу.'],
    recon_wallet_mismatch: ['Остаток на счёте Кошелька не равен остатку после последней операции.', 'Срочно задача разработчику: кто-то менял баланс мимо функций Кошелька.'],
    recon_registry: ['Строка реестра банка не нашлась на сайте или сумма другая.', 'Сравните платёж в кабинете банка и на сайте; при двойном списании — возврат.'],
    rule_coins_over_50: ['В заказе ВикКойнами оплачено больше половины цены — так нельзя по правилам.', 'Задача разработчику (проверка bonusMaxPayableKop). Клиенту ничего не делать — это ошибка сайта.'],
    rule_coins_forbidden: ['ВикКойнами оплачено то, что можно оплатить только деньгами: реклама, ссылка на сайт, ВикДруг, пополнение, акционная цена.', 'Задача разработчику: запрет должен стоять на сервере.'],
    rule_dup_payment: ['Два одинаковых платежа одного клиента подряд за несколько минут.', 'Свяжитесь с клиентом. Если второй платёж лишний — «Вернуть деньги».'],
    rule_topup_over: ['Пополнение крупнее порога из настроек.', 'Проверьте, нет ли признаков мошенничества или ошибки суммы. Если всё в порядке — «Проверено».'],
    rule_ref_carousel: ['Два профиля пригласили друг друга или один пригласил больше месячного лимита.', 'Проверьте профили. Если накрутка — отменить начисления в очереди проверки ВикКойнов.'],
    rule_negative: ['Минусовой остаток Кошелька или ошибка в партии ВикКойнов.', 'Срочно задача разработчику.'],
    rule_manual_bypass: ['ВикКойны начислены вручную не через Бухгалтера (без заявки и подтверждения).', 'Выясните, кто начислял. Все ручные начисления — только через вкладку «ВикКойны вручную».'],
    rule_big_credit: ['Крупное начисление ВикКойнов одной партией.', 'Убедитесь, что оно обосновано.'],
    rule_coins_unknown_src: ['ВикКойны начислены из источника, которого нет в списке видов отчёта (в сводке он попал в «Прочее»).', 'Сообщите разработчику: нужно дописать этот источник в список видов Бухгалтера (VSACC_COIN_KINDS), тогда он появится отдельной строкой.']
  };
  function rAlerts(grp) {
    periodReload = null; loading();
    var params = { grp: grp, status: S.alertStatus, rule: S.alertRule, page: S.alertPage };
    get('/alerts', params).then(function (d) {
      var counts = d.counts || {}, titles = d.titles || {};
      var rules = Object.keys(titles).filter(function (k) { return k.indexOf(grp === 'recon' ? 'recon_' : 'rule_') === 0; });
      var h = '<div class="vsacc-panel"><h2 class="vsacc-h2">' + (grp === 'recon' ? 'Сверка платежей ' + q('recon') : 'Контроль правил ' + q('rules')) + '</h2>' +
        '<p class="vsacc-muted">Последний найденный сигнал: ' + esc(d.last_found || '—') + '. Сайт проверяет сам каждое утро.</p></div>';
      h += '<div class="vsacc-tiles">' + rules.map(function (r) {
        var n = counts[r] || 0;
        return '<button type="button" class="vsacc-tile' + (n ? ' vsacc-tile--warn' : ' vsacc-tile--ok') + '" data-act="rule" data-arg="' + r + '" aria-pressed="' + (S.alertRule === r) + '" data-tip="' + esc((HELP[r] || [''])[0]) + '"><b>' + num(n) + '</b><span>' + esc(titles[r]) + '</span></button>';
      }).join('') + '</div>';
      h += '<div class="vsacc-bar"><span class="vsacc-seg" role="group" aria-label="Статус">' + [['new', 'Новые'], ['checked', 'Проверенные'], ['task', 'В задачах'], ['resolved', 'Решённые'], ['all', 'Все']].map(function (s) {
        return '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="ast" data-arg="' + s[0] + '" aria-pressed="' + (S.alertStatus === s[0]) + '">' + s[1] + '</button>';
      }).join('') + '</span>' + q('a_status') +
        (S.alertRule ? '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="rule" data-arg="" data-tip="Показать сигналы всех видов">Все виды ✕</button>' : '') +
        '<button type="button" class="vsacc-btn vsacc-btn--main vsacc-btn--sm" data-act="rescan" data-tip="' + esc(tipOf('rescan')) + '">Проверить сейчас</button>' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm" data-act="tasks" data-tip="' + esc(tipOf('tasks')) + '">Задачи</button>' +
        (grp === 'recon' && d.registry ? '<button type="button" class="vsacc-btn vsacc-btn--sm" data-act="registry" data-tip="' + esc(tipOf('registry')) + '">Загрузить реестр банка</button>' : '') + '</div>';
      if (!d.items.length) h += '<div class="vsacc-panel vsacc-empty">' + (S.alertStatus === 'new' ? 'Новых сигналов нет — всё сходится.' : 'Ничего не найдено.') + '</div>';
      else {
        h += '<div class="vsacc-panel"><div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('Что случилось') + th('Найдено') + th('Клиент') + th('Заказ / платёж') + th('Сумма', null, 1) + th('Статус', 'a_status') + '<th></th></tr></thead><tbody>' +
          d.items.map(function (a) {
            return '<tr><td class="wide" data-l="Что случилось"><span class="vsacc-st vsacc-st--' + (a.severity === 'high' ? 'bad' : a.severity === 'warn' ? 'warn' : 'info') + '">' + (a.severity === 'high' ? 'важно' : a.severity === 'warn' ? 'внимание' : 'к сведению') + '</span> ' + esc(a.title) +
              '</td><td data-l="Найдено">' + esc(a.found_at) + '</td><td data-l="Клиент">' + (a.user_id ? 'ID ' + esc(a.user_id) : '—') + '</td><td data-l="Заказ / платёж">' + (a.order_id ? '№ ' + esc(a.order_id) : a.topup_id ? 'пополн. ' + esc(a.topup_id) : '') + (a.payment_ref ? '<div class="vsacc-muted">' + esc(a.payment_ref) + '</div>' : '') +
              '</td><td class="n" data-l="Сумма">' + (a.amount != null ? rub(a.amount) : '—') + '</td><td data-l="Статус">' + stA(a.status) + '</td><td class="wide"><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="fix" data-arg="' + esc(a.id) + '" data-tip="' + esc(tipOf('fix')) + '">Разобраться</button></td></tr>';
          }).join('') + '</tbody></table></div>' +
          (d.pages > 1 ? '<div class="vsacc-pager"><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="pg" data-arg="-1"' + (d.page <= 1 ? ' disabled' : '') + '>← Назад</button><span>' + d.page + ' из ' + d.pages + '</span><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="pg" data-arg="1"' + (d.page >= d.pages ? ' disabled' : '') + '>Дальше →</button></div>' : '') + '</div>';
      }
      view.innerHTML = h;
      var byId = {}; d.items.forEach(function (a) { byId[a.id] = a; });
      actions.rule = function (r) { S.alertRule = S.alertRule === r ? '' : r; S.alertPage = 1; if (r) S.alertStatus = S.alertStatus === 'new' ? 'new' : S.alertStatus; rAlerts(grp); };
      actions.ast = function (s) { S.alertStatus = s; S.alertPage = 1; rAlerts(grp); };
      actions.pg = function (k) { S.alertPage = Math.max(1, S.alertPage + (+k)); rAlerts(grp); };
      actions.rescan = function (x, btn) { btn.disabled = true; post('/alerts', { action: 'rescan', grp: grp }).then(function (r) { toast(r.added ? 'Найдено новых сигналов: ' + r.added : 'Новых расхождений нет'); rAlerts(grp); }).catch(function (e) { btn.disabled = false; fail(e); }); };
      actions.tasks = function () { openTasks(); };
      actions.registry = function () { openRegistry(grp); };
      actions.fix = function (id) { openFix(byId[id], grp, d.can_refund); };
    }).catch(function (e) { errBox(e, function () { rAlerts(grp); }); });
  }
  function stA(s) { var x = { new: ['Новый', 'warn'], checked: ['Проверен', 'ok'], task: ['В задаче', 'info'], resolved: ['Решён', 'ok'] }[s] || [s, '']; return '<span class="vsacc-st vsacc-st--' + x[1] + '">' + esc(x[0]) + '</span>'; }
  var DET = { res: 'Результат обработки', ev: 'Событие банка', st: 'Статус чека', receipt_kop: 'Сумма чека', price_kop: 'Цена заказа', pt: 'Услуга', pr: 'Правило цены', first_order: 'Первый заказ / платёж',
    last_tx: 'Остаток по операциям', other_user: 'Второй профиль', lot: 'Партия ВикКойнов', src: 'Источник', registry_kop: 'Сумма в реестре', site_kop: 'Сумма на сайте' };
  function openFix(a, grp, canRefund) {
    if (!a) return;
    var hp = HELP[a.rule] || ['', ''];
    var rows = [['Найдено', a.found_at], ['Клиент', a.user_id ? 'ID ' + a.user_id : '—'], ['Заказ', a.order_id ? '№ ' + a.order_id : '—'], ['Платёж банка', a.payment_ref || '—'], ['Сумма', a.amount != null ? rub(a.amount) : '—']];
    Object.keys(a.details || {}).forEach(function (k) { if (a.details[k] != null && a.details[k] !== '') rows.push([DET[k] || k, String(a.details[k])]); });
    var btns = [];
    btns.push({ text: 'Отметить проверенным', cls: 'vsacc-btn--main', tip: 'Посмотрели — всё в порядке или уже исправлено', act: function (m) { act('check', { note: m.val('note') }); } });
    btns.push({ text: 'Создать задачу', tip: 'Поручить разобраться: кому и до какого числа', act: function () { openTask(a, grp); } });
    if (canRefund && FLAGS.refund_button && a.order_id) btns.push({ text: 'Вернуть деньги', cls: 'vsacc-btn--bad', tip: tipOf('refund'), act: function () { openRefund(a, grp); } });
    if (a.user_id) btns.push({ text: 'Выписка клиента', tip: 'Все операции этого клиента', act: function () { closeModal(); S.client = a.user_id; go('clients'); } });
    btns.push({ text: 'Решено', tip: 'Исправлено — закрыть сигнал (нужна заметка)', act: function (m) { act('resolve', { note: m.val('note') }); } });
    btns.push({ text: 'Закрыть', cls: 'vsacc-btn--ghost', act: 'close' });
    function act(action, extra) {
      post('/alerts', Object.assign({ action: action, id: a.id }, extra)).then(function () { closeModal(); toast(action === 'check' ? 'Отмечено как проверенное' : 'Сигнал закрыт'); rAlerts(grp); }).catch(fail);
    }
    modal({ title: a.title, body: '<div class="vsacc-note">' + esc(hp[0]) + '</div><p style="margin:0 0 10px"><b>Что сделать:</b> ' + esc(hp[1]) + '</p>' + dlist(rows) +
      (a.note ? '<p class="vsacc-muted">Заметка: ' + esc(a.note) + '</p>' : '') +
      '<label class="vsacc-field">Заметка (что проверили / что сделали)<input type="text" name="note" maxlength="500" placeholder="Например: платёж найден в кабинете банка, всё верно"></label>', buttons: btns });
  }
  function openTask(a, grp) {
    var due = addDays(mskToday(), 3);
    modal({ title: 'Задача: разобраться', body: '<label class="vsacc-field">Что сделать<input type="text" name="title" maxlength="200" value="' + esc(a.title + (a.order_id ? ' — заказ № ' + a.order_id : '')) + '"></label>' +
      '<label class="vsacc-field">Кому<select name="assignee"><option value="owner">Владельцу</option><option value="accountant">Бухгалтеру</option><option value="developer">Разработчику</option></select></label>' +
      '<label class="vsacc-field">Срок<input type="date" name="due" value="' + due + '"></label>',
      buttons: [{ text: 'Создать задачу', cls: 'vsacc-btn--main', act: function (m) {
        post('/alerts', { action: 'task', id: a.id, title: m.val('title'), assignee: m.val('assignee'), due: m.val('due') }).then(function () { closeModal(); toast('Задача создана. Список — кнопка «Задачи».'); rAlerts(grp); }).catch(fail);
      } }, { text: 'Отмена', act: 'close' }] });
  }
  function openRefund(a, grp) {
    var max = a.amount != null ? Math.floor(Number(a.amount)) : '';
    modal({ title: 'Вернуть деньги по заказу № ' + a.order_id, body: '<div class="vsacc-note vsacc-note--warn">' + esc(tipOf('refund')) + '</div>' +
      '<label class="vsacc-field">Сумма, ₽ (целые рубли)<input type="text" inputmode="numeric" name="amount" value="' + esc(max) + '" maxlength="9"></label>' +
      '<label class="vsacc-field">Причина<input type="text" name="reason" maxlength="200" placeholder="Например: двойная оплата, клиент подтвердил"></label>' +
      '<label class="vsacc-field">Для подтверждения впишите: <b data-phrase>ВЕРНУТЬ ' + esc(max) + '</b><input type="text" name="confirm" autocomplete="off"></label>',
      onOpen: function (m) { var am = m.el.querySelector('[name=amount]'); am.addEventListener('input', function () { m.el.querySelector('[data-phrase]').textContent = 'ВЕРНУТЬ ' + am.value.replace(/\D/g, ''); }); },
      buttons: [{ text: 'Вернуть', cls: 'vsacc-btn--bad', act: function (m, b) {
        b.disabled = true;
        post('/alerts', { action: 'refund', id: a.id, amount: m.val('amount'), reason: m.val('reason'), confirm: m.val('confirm') }).then(function (r) {
          modal({ title: 'Возврат отправлен', body: '<p>Сумма ' + rub(r.refund.amount) + '. Статус: ' + esc(r.refund.status === 'succeeded' ? 'выполнен' : 'банк обрабатывает (обычно до нескольких дней)') + '. Чек возврата придёт клиенту на почту, ВикКойны вернутся в его партии.</p>',
            buttons: [{ text: 'Готово', cls: 'vsacc-btn--main', act: function () { closeModal(); rAlerts(grp); } }] });
        }).catch(function (e) { b.disabled = false; fail(e); });
      } }, { text: 'Отмена', act: 'close' }] });
  }
  function openTasks() {
    get('/alerts', { act: 'tasks' }).then(function (d) {
      var who = { owner: 'Владелец', accountant: 'Бухгалтер', developer: 'Разработчик' };
      modal({ title: 'Задачи по сигналам', body: d.items.length ? '<div class="vsacc-tw"><table class="vsacc-t"><thead><tr><th>Задача</th><th>Кому</th><th>Срок</th><th></th></tr></thead><tbody>' + d.items.map(function (t) {
        return '<tr><td>' + esc(t.title) + '<div class="vsacc-muted">' + esc(t.created_at) + '</div></td><td>' + esc(who[t.assignee] || t.assignee) + '</td><td>' + esc(t.due_date || '—') + '</td><td class="n">' +
          (t.status === 'done' ? '<span class="vsacc-st vsacc-st--ok">Готово</span>' : '<button type="button" class="vsacc-btn vsacc-btn--sm" data-done="' + esc(t.id) + '">Выполнено</button>') + '</td></tr>';
      }).join('') + '</tbody></table></div>' : '<div class="vsacc-empty">Задач нет.</div>',
        onClick: function (e) { var b = e.target.closest('[data-done]'); if (b) post('/alerts', { action: 'task_done', task_id: +b.getAttribute('data-done') }).then(function () { toast('Задача выполнена'); openTasks(); }).catch(fail); } });
    }).catch(fail);
  }
  function openRegistry(grp) {
    modal({ title: 'Сверка с реестром банка', body: '<p>' + esc(tipOf('registry')) + '</p><label class="vsacc-field" style="margin-top:10px">Банк<select name="provider"><option value="yookassa">ЮKassa</option><option value="tbank">Т-Банк</option><option value="sber">СберБанк</option><option value="alfa">Альфа-Банк</option></select></label>' +
      '<label class="vsacc-field">Файл CSV (до 2 МБ, разделитель «;»)<input type="file" name="file" accept=".csv,text/csv"></label>',
      buttons: [{ text: 'Сверить', cls: 'vsacc-btn--main', act: function (m) {
        var f = m.el.querySelector('[name=file]').files[0]; if (!f) { toast('Выберите файл', true); return; }
        var fd = new FormData(); fd.append('action', 'registry'); fd.append('file', f);
        req('POST', '/alerts' + qs({ provider: m.val('provider') }), null, fd, true).then(function (r) { closeModal(); toast('Строк: ' + r.rows + ', расхождений: ' + r.mismatch + ', комиссии по реестру: ' + rub(r.fees)); rAlerts(grp); }).catch(fail);
      } }, { text: 'Отмена', act: 'close' }] });
  }

  /* ================= РЕКЛАМА ================= */
  function rAds() {
    periodReload = rAds; loading();
    get('/ads', { from: S.from, to: S.to }).then(function (d) {
      if (!d.installed) { view.innerHTML = '<div class="vsacc-note vsacc-note--warn">' + esc(d.message || 'Пакет «Реклама» не установлен') + '</div>'; return; }
      var T = d.totals;
      var h = periodBar(false) + '<div class="vsacc-tiles">' + tile('shows', num(T.shows), 'Показы', 'help', 'shows') + tile('clicks', num(T.clicks), 'Клики', 'help', 'clicks') +
        tile('ctr', esc(T.ctr) + ' %', 'CTR', 'help', 'ctr') + tile('ad_amount', rub(T.amount), 'Оплачено рекламодателями', 'help', 'ad_amount') + tile('fee3', rub(T.fee3), 'Сбор 3 % (оценка)', 'help', 'fee3') + '</div>';
      h += '<div class="vsacc-panel"><h2 class="vsacc-h2">Рекламодатели и кампании ' + q('ads') + '</h2>';
      if (!d.advertisers.length) h += '<div class="vsacc-empty">За период показов и оплат нет.</div>';
      d.advertisers.forEach(function (a) {
        h += '<div class="vsacc-adv"><div class="vsacc-adv__head"><div><b>' + esc(a.name) + '</b> <span class="vsacc-muted">ИНН ' + esc(a.inn_mask || '—') + '</span><div class="vsacc-muted">Показы ' + num(a.shows) + ' · клики ' + num(a.clicks) + ' · CTR ' + esc(a.ctr) + ' % · ' + rub(a.amount) + '</div></div>' +
          '<div class="vsacc-bar" style="margin:0">' + (FLAGS.ad_report_links ? '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--warm" data-act="links" data-arg="' + esc(a.id) + '" data-tip="' + esc(tipOf('link')) + '">Отчёт для заказчика</button>' : '') +
          '<button type="button" class="vsacc-btn vsacc-btn--sm" data-act="aexp" data-arg="' + esc(a.id) + ':xlsx" data-tip="Отчёт по этому рекламодателю в Excel">Excel</button><button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="aexp" data-arg="' + esc(a.id) + ':pdf" data-tip="Отчёт в PDF">PDF</button>' +
          '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="days" data-arg="a' + esc(a.id) + '" data-tip="Показы и клики рекламодателя по дням">По дням</button></div></div><div class="vsacc-adv__body">';
        a.campaigns.forEach(function (c) {
          h += '<p class="vsacc-camp">Кампания: договор ' + esc(c.number) + (c.date ? ' от ' + esc(c.date) : '') + ' <span class="vsacc-muted">· ' + num(c.shows) + ' показов · ' + rub(c.amount) + '</span></p>' +
            '<div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('Креатив') + th('erid', 'erid') + th('Показы', 'shows', 1) + th('Клики', 'clicks', 1) + th('CTR', 'ctr', 1) + th('Сумма', 'ad_amount', 1) + '<th></th></tr></thead><tbody>' +
            c.creatives.map(function (cr) {
              return '<tr><td class="wide" data-l="Креатив">' + esc(cr.name) + ' <span class="vsacc-muted">' + esc(({ banner: 'баннер', text: 'текст', video: 'видео', native: 'карточка в ленте', html5: 'HTML5-баннер', anim: 'анимированный баннер', image: 'картинка' })[cr.form] || cr.form) + '</span></td><td data-l="erid">' + (cr.erid ? esc(cr.erid) : '<span class="vsacc-st vsacc-st--bad">нет — не показывается</span>') +
                '</td><td class="n" data-l="Показы">' + num(cr.shows) + '</td><td class="n" data-l="Клики">' + num(cr.clicks) + '</td><td class="n" data-l="CTR">' + esc(cr.ctr) + ' %</td><td class="n" data-l="Сумма">' + rub(cr.amount) +
                '</td><td><button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="days" data-arg="c' + esc(cr.id) + '" data-tip="Статистика креатива по дням">По дням</button></td></tr>';
            }).join('') + '</tbody></table></div>';
        });
        h += '</div></div>';
      });
      h += '</div>';
      var months = []; var t = mskToday(); for (var i = 1; i <= 12; i++) { var pm = prevMonth(i === 1 ? t : months[months.length - 1] + '-15'); months.push(pm[0].slice(0, 7)); }
      h += '<div class="vsacc-panel"><h2 class="vsacc-h2">Данные для ОРД ' + q('ord') + '</h2><div class="vsacc-bar"><label class="vsacc-field">Месяц показа<select name="ordm" data-change="ord">' +
        months.map(function (mm) { return '<option value="' + mm + '">' + mm + '</option>'; }).join('') + '</select></label>' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm" data-act="ordexp" data-arg="xlsx" data-tip="Таблица для загрузки статистики в ОРД">Excel для ОРД</button><button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="ordexp" data-arg="csv" data-tip="То же в CSV">CSV</button></div><div id="vsAccOrd"><div class="vsacc-load">Загружаем…</div></div></div>';
      h += '<div class="vsacc-panel"><h2 class="vsacc-h2">Счета, акты и договоры рекламодателей</h2><div id="vsaccAdDocs"><div class="vsacc-muted">Загрузка…</div></div></div>';   // 17.10: архив документов пакета 41 — только здесь (Владелец, Бухгалтер)
      view.innerHTML = h;
      get('/ads', { act: 'docs' }).then(function (r) { var box = document.getElementById('vsaccAdDocs'); if (!box) return; var K = { contract: 'Договор', act: 'Акт', invoice: 'Счёт' };
        box.innerHTML = (r.items || []).length ? '<div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('Документ') + th('Рекламодатель') + th('Дата') + '<th></th></tr></thead><tbody>' + r.items.map(function (x) {
          return '<tr><td class="wide" data-l="Документ">' + esc(K[x.kind] || x.kind) + ': ' + esc(x.title) + '</td><td data-l="Рекламодатель">' + esc(x.advertiser || '—') + '</td><td data-l="Дата">' + esc(String(x.created_at || '').slice(0, 10)) + '</td><td>' +
            '<a class="vsacc-btn vsacc-btn--sm" rel="noopener" href="' + esc(nativeAdjacent(API, 'ads')) + '?action=doc&amp;id=' + (+x.id) + '">Открыть</a>' + '</td></tr>'; }).join('') + '</tbody></table></div>'
          : '<div class="vsacc-empty">Документов пока нет — они появятся, когда в «Рекламе» оформят договор, счёт или акт.</div>'; }).catch(function () { var box = document.getElementById('vsaccAdDocs'); if (box) box.innerHTML = '<div class="vsacc-muted">Архив документов рекламы недоступен (пакет 41 не установлен или выключен).</div>'; });
      actions.help = function (k) { hint(k); };
      actions.aexp = function (x) { var p = x.split(':'); dl('/ads', { act: 'export', kind: 'advertiser', advertiser_id: p[0], from: S.from, to: S.to, format: p[1] }); };
      actions.days = function (x) {
        var prm = { act: 'days', from: S.from, to: S.to }; if (x.charAt(0) === 'c') prm.creative_id = x.slice(1); else prm.advertiser_id = x.slice(1);
        get('/ads', prm).then(function (r) {
          modal({ title: 'По дням: ' + S.from + ' — ' + S.to, body: r.items.length ? '<div class="vsacc-tw"><table class="vsacc-t"><thead><tr>' + th('День') + th('Показы', 'shows', 1) + th('Клики', 'clicks', 1) + th('CTR', 'ctr', 1) + '</tr></thead><tbody>' +
            r.items.map(function (i) { return '<tr><td>' + esc(i.day) + '</td><td class="n">' + num(i.shows) + '</td><td class="n">' + num(i.clicks) + '</td><td class="n">' + esc(i.ctr) + ' %</td></tr>'; }).join('') + '</tbody></table></div>' : '<div class="vsacc-empty">Нет показов за период.</div>' });
        }).catch(fail);
      };
      actions.links = function (aid) { openLinks(aid, (d.advertisers.filter(function (a) { return String(a.id) === String(aid); })[0] || {}).name); };
      actions.ord = function () { loadOrd(); };
      actions.ordexp = function (f) { dl('/ads', { act: 'export', kind: 'ord', month: view.querySelector('[name=ordm]').value, format: f }); };
      loadOrd();
    }).catch(function (e) { errBox(e, rAds); });
  }
  function loadOrd() {
    var box = view.querySelector('#vsAccOrd'), m = view.querySelector('[name=ordm]').value;
    get('/ads', { act: 'ord', month: m }).then(function (o) {
      box.innerHTML = '<p class="vsacc-note">Подать статистику и акт за ' + esc(o.month) + ' — до ' + esc(o.deadline) + ' (30 дней после месяца показа).</p>' + (o.items.length ? '<div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' +
        th('Креатив') + th('erid', 'erid') + th('Рекламодатель') + th('Договор') + th('Показы', 'shows', 1) + th('Сумма', 'ad_amount', 1) + '</tr></thead><tbody>' + o.items.map(function (i) {
          return '<tr><td class="wide" data-l="Креатив">' + esc(i.name) + '</td><td data-l="erid">' + esc(i.erid || '—') + '</td><td data-l="Рекламодатель">' + esc(i.advertiser) + ' <span class="vsacc-muted">' + esc(i.inn_mask || '') + '</span></td><td data-l="Договор">' + esc(i.contract || '—') +
            '</td><td class="n" data-l="Показы">' + num(i.shows) + '</td><td class="n" data-l="Сумма">' + rub(i.amount) + '</td></tr>';
        }).join('') + '</tbody></table></div>' : '<div class="vsacc-empty">За этот месяц показов нет.</div>');
    }).catch(function (e) { box.innerHTML = '<div class="vsacc-note vsacc-note--bad">' + esc(e.message) + '</div>'; });
  }
  function openLinks(aid, name) {
    get('/ads', { act: 'links', advertiser_id: aid }).then(function (d) {
      var list = d.items.length ? '<table class="vsacc-t"><thead><tr><th>Создана</th><th>Действует до</th><th class="n">Открытий</th><th></th></tr></thead><tbody>' + d.items.map(function (l) {
        return '<tr><td>' + esc(l.created_at) + '</td><td>' + esc(l.expires_at) + '</td><td class="n">' + num(l.uses) + '</td><td class="n">' + (l.active ? '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--bad" data-rev="' + esc(l.id) + '" data-tip="Ссылка перестанет открываться сразу">Отозвать</button>' : '<span class="vsacc-st">' + (l.revoked ? 'отозвана' : 'истекла') + '</span>') + '</td></tr>';
      }).join('') + '</tbody></table>' : '<div class="vsacc-empty">Ссылок ещё не было.</div>';
      modal({ title: 'Отчёт для заказчика: ' + (name || ''), body: '<p>' + esc(tipOf('link')) + '</p><div class="vsacc-bar" style="margin:10px 0"><label class="vsacc-field">Срок действия<select name="days"><option value="7">7 дней</option><option value="30" selected>30 дней</option><option value="90">90 дней</option></select></label></div><div id="vsAccNewLink"></div><h4 style="margin:12px 0 6px">Выданные ссылки</h4>' + list,
        buttons: [{ text: 'Создать ссылку', cls: 'vsacc-btn--main', act: function (m, b) {
          b.disabled = true;
          post('/ads', { action: 'link_create', advertiser_id: +aid, days: +m.val('days') }).then(function (r) {
            m.el.querySelector('#vsAccNewLink').innerHTML = '<div class="vsacc-note vsacc-note--ok">Ссылка показывается ОДИН раз — скопируйте и отправьте заказчику. Действует до ' + esc(r.expires_at) + '.</div><div class="vsacc-link" data-url>' + esc(r.url) + '</div>' +
              '<div class="vsacc-bar" style="margin-top:8px"><button type="button" class="vsacc-btn vsacc-btn--warm" data-copy>Скопировать ссылку для заказчика</button></div>';
          }).catch(function (e) { b.disabled = false; fail(e); });
        } }, { text: 'Закрыть', act: 'close' }],
        onClick: function (e, m) {
          if (e.target.closest('[data-copy]')) {
            var u = m.el.querySelector('[data-url]').textContent;
            var node = m.el.querySelector('[data-url]');
            var fallback = function () { selectText(node); var okc = false; try { okc = document.execCommand('copy'); } catch (x) { } toast(okc ? 'Ссылка скопирована' : 'Ссылка выделена — нажмите Ctrl+C'); };
            if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(u).then(function () { toast('Ссылка скопирована'); }, fallback);
            else fallback();
          }
          var rv = e.target.closest('[data-rev]');
          if (rv) post('/ads', { action: 'link_revoke', id: +rv.getAttribute('data-rev') }).then(function () { toast('Ссылка отозвана'); openLinks(aid, name); }).catch(fail);
        } });
    }).catch(fail);
  }
  function selectText(n) { var r = document.createRange(); r.selectNodeContents(n); var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); }

  /* ================= ВикКойны вручную ================= */
  function rCoins() {
    periodReload = null; loading();
    get('/coins').then(function (d) {
      if (typeof d.manual_enabled !== 'boolean') throw problem('BAD_RESPONSE', 'Не получены права ручного начисления.');
      var L = d.limits, canWrite = FLAGS.manual_coins === true && d.manual_enabled === true;
      var h = '<div class="vsacc-panel"><h2 class="vsacc-h2">Начислить ВикКойны ' + q('manual') + '</h2>' +
        (canWrite ? '' : '<p class="vsacc-note">Ручные начисления выключены. История заявок и лимиты доступны для просмотра.</p>') +
        '<fieldset' + (canWrite ? '' : ' disabled') + ' style="border:0;padding:0;margin:0">' +
        '<p class="vsacc-note">До ' + num(L.threshold) + ' ВикКойнов — начисляется сразу. Больше — нужно второе подтверждение Владельца. За раз — не больше ' + num(L.max_one) + ', в день всем — ' + num(L.day_max) + ' (сегодня уже ' + num(L.day_used) + '), одному клиенту в месяц — ' + num(L.user_month) + '.</p>' +
        '<div class="vsacc-bar" style="align-items:end"><label class="vsacc-field" data-tip="' + esc(tipOf('m_uid')) + '">ID клиента ' + q('m_uid') + '<input type="text" inputmode="numeric" name="uid" maxlength="10" value="' + esc(S.prefillUid) + '"></label>' +
        '<label class="vsacc-field" data-tip="' + esc(tipOf('m_amt')) + '">Сколько ВикКойнов ' + q('m_amt') + '<input type="number" name="amount" min="1" max="' + L.max_one + '" step="1"></label>' +
        '<label class="vsacc-field">Срок действия ' + q('m_ttl') + '<select name="ttl">' + L.ttl.map(function (t) { return '<option value="' + t + '"' + (t === 90 ? ' selected' : '') + '>' + t + ' дней</option>'; }).join('') + '</select></label>' +
        '<label class="vsacc-field">Вид причины<select name="code">' + Object.keys(d.reasons).map(function (k) { return '<option value="' + esc(k) + '">' + esc(d.reasons[k]) + '</option>'; }).join('') + '</select></label></div>' +
        '<label class="vsacc-field" style="display:grid;margin:8px 0">Причина подробно ' + q('m_reason') + '<textarea name="reason" maxlength="500" placeholder="За что начисляем и по какому обращению"></textarea></label>' +
        '<button type="button" class="vsacc-btn vsacc-btn--main" data-act="create">Начислить…</button></fieldset></div>';
      h += '<div class="vsacc-panel"><h2 class="vsacc-h2">Заявки</h2>' + (d.items.length ? '<div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('№') + th('Клиент') + th('ВикКойнов', null, 1) + th('Причина') + th('Статус') + th('Создана') + '<th></th></tr></thead><tbody>' +
        d.items.map(function (r) {
          var st = { pending: ['Ждёт подтверждения', 'warn'], approved: ['Начислено', 'ok'], rejected: ['Отклонено', ''], failed: ['Ошибка', 'bad'] }[r.status] || [r.status, ''];
          var b = '';
          if (r.status === 'pending' && d.role === 'owner') b += '<button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--main" data-act="approve" data-arg="' + r.id + '" data-tip="Второе подтверждение Владельца"' + (canWrite ? '' : ' disabled') + '>Подтвердить</button>';
          if (r.status === 'pending' && (d.role === 'owner' || r.created_by === d.me)) b += ' <button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="reject" data-arg="' + r.id + '" data-tip="Не начислять"' + (canWrite ? '' : ' disabled') + '>Отклонить</button>';
          return '<tr><td data-l="№">' + r.id + '</td><td data-l="Клиент"><button type="button" class="vsacc-btn vsacc-btn--sm vsacc-btn--ghost" data-act="cl" data-arg="' + r.user_id + '" data-tip="Открыть выписку клиента">ID ' + r.user_id + '</button></td><td class="n" data-l="ВикКойнов">' + num(r.amount) + ' <span class="vsacc-muted">/ ' + r.ttl_days + ' дн.</span></td>' +
            '<td class="wide" data-l="Причина">' + esc(r.reason_title) + '<div class="vsacc-muted">' + esc(r.reason) + '</div></td><td data-l="Статус"><span class="vsacc-st vsacc-st--' + st[1] + '">' + esc(st[0]) + '</span></td><td data-l="Создана">' + esc(r.created_at) + '</td><td class="wide">' + b + '</td></tr>';
        }).join('') + '</tbody></table></div>' : '<div class="vsacc-empty">Заявок ещё не было.</div>') + '</div>';
      view.innerHTML = h;
      var byId = {}; d.items.forEach(function (r) { byId[r.id] = r; });
      actions.cl = function (u) { S.client = +u; go('clients'); };
      actions.create = function () {
        if (!canWrite) { toast('Ручные начисления выключены. История доступна для просмотра.'); return; }
        var g = function (n) { return view.querySelector('[name=' + n + ']').value.trim(); };
        var uid = g('uid'), amt = g('amount'), reason = g('reason');
        if (!/^\d{1,10}$/.test(uid)) { toast('Укажите ID клиента цифрами', true); return; }
        if (!/^\d+$/.test(amt) || +amt < 1 || +amt > L.max_one) { toast('Количество — целое число от 1 до ' + L.max_one, true); return; }
        if (reason.length < 10) { toast('Опишите причину подробнее (от 10 символов)', true); return; }
        var big = +amt > L.threshold;
        modal({ title: 'Проверьте начисление', body: dlist([['Клиент', 'ID ' + uid], ['ВикКойнов', num(amt)], ['Сгорят через', g('ttl') + ' дней'], ['Причина', reason]]) +
          '<div class="vsacc-note' + (big ? ' vsacc-note--warn' : '') + '">' + (big ? 'Больше ' + L.threshold + ' — заявка уйдёт Владельцу на второе подтверждение.' : 'Начислится сразу функцией сайта. Клиент получит уведомление.') + '</div>',
          buttons: [{ text: big ? 'Отправить на подтверждение' : 'Начислить', cls: 'vsacc-btn--main', act: function (m, b) {
            b.disabled = true;
            post('/coins', { action: 'create', user_id: +uid, amount: +amt, ttl_days: +g('ttl'), reason_code: g('code'), reason: reason }).then(function (r) {
              S.prefillUid = '';
              modal({ title: r.status === 'approved' ? 'Начислено' : 'Ждёт подтверждения', body: '<p>' + (r.status === 'approved' ? 'ВикКойны начислены, заявка № ' + esc(r.id) + (r.lot_id ? ', партия № ' + esc(r.lot_id) : '') + '.' : esc(r.message || 'Заявка № ' + r.id + ' ждёт Владельца.')) + '</p>',
                buttons: [{ text: 'Готово', cls: 'vsacc-btn--main', act: function () { closeModal(); rCoins(); } }] });
            }).catch(function (e) { b.disabled = false; fail(e); });
          } }, { text: 'Исправить', act: 'close' }] });
      };
      actions.approve = function (id) {
        if (!canWrite) { toast('Ручные начисления выключены. История доступна для просмотра.'); return; }
        var r = byId[id];
        modal({ title: 'Подтвердить начисление № ' + id, body: dlist([['Клиент', 'ID ' + r.user_id], ['ВикКойнов', num(r.amount)], ['Причина', r.reason_title + ': ' + r.reason]]) +
          '<label class="vsacc-field">Для подтверждения впишите количество цифрами: <b>' + r.amount + '</b><input type="text" inputmode="numeric" name="confirm" autocomplete="off"></label>',
          buttons: [{ text: 'Подтвердить и начислить', cls: 'vsacc-btn--main', act: function (m, b) {
            b.disabled = true; post('/coins', { action: 'approve', id: +id, confirm: m.val('confirm') }).then(function () { closeModal(); toast('Начислено'); rCoins(); }).catch(function (e) { b.disabled = false; fail(e); });
          } }, { text: 'Отмена', act: 'close' }] });
      };
      actions.reject = function (id) {
        if (!canWrite) { toast('Ручные начисления выключены. История доступна для просмотра.'); return; }
        modal({ title: 'Отклонить заявку № ' + id + '?', body: '<label class="vsacc-field">Почему (по желанию)<input type="text" name="note" maxlength="300"></label>',
          buttons: [{ text: 'Отклонить', cls: 'vsacc-btn--bad', act: function (m) { post('/coins', { action: 'reject', id: +id, note: m.val('note') }).then(function () { closeModal(); toast('Отклонено'); rCoins(); }).catch(fail); } }, { text: 'Отмена', act: 'close' }] });
      };
    }).catch(function (e) { errBox(e, rCoins); });
  }

  /* ================= ПАМЯТКА БУХГАЛТЕРА + КОМИССИИ + КАЛЬКУЛЯТОР ================= */
  var MEMO = [
    ['Главное правило', ['Учёт один — учёт сайта (ТЗ v7). Раздел только читает его и строит отчёты.', 'Деньги меняют только функции сайта: касса, возврат, начисление ВикКойнов bonusCredit.', 'Время — московское, суммы — в копейках.']],
    ['Услуги', ['Выручка — сколько заплатили ДЕНЬГАМИ (карта, СБП, Кошелёк) за услуги, оплаченные в периоде. ВикКойны — скидка, не выручка.', '«Поступило» (доход для УСН) = оплаты услуг картой/СБП + пополнения Кошелька. Оплата из Кошелька сюда не входит.', 'Пример: пополнение 1 000 ₽ + VIP 300 ₽ (100 ВикКойнами, 200 из Кошелька) → поступило 1 000, выручка VIP 200, остаток Кошелька 800 (аванс).']],
    ['Реклама по видам', ['Баннер, видео, текстовая ссылка, текст с картинкой, спецразмещение, рассылка, ссылка на сайт (690 ₽ / 30 дней). Сумма всегда из заказа.', 'Только деньгами через кассу. ВикКойнами — НЕЛЬЗЯ.', 'Показ только с erid и пометкой «Реклама». Статистика и акт в ОРД — до 30 дней после месяца показа.']],
    ['erid и ОРД', ['ОРД VK: 500 ₽/мес (erid 10 ₽ через кабинет) или 3 000 ₽/мес (erid 5 ₽ по API). Статистика и акты бесплатно.', 'Затраты с цены рекламы ≈ 13,6 %: банк ≈ 4,64 % + сбор 3 % + УСН 6 %; плюс erid и доля абонплаты ОРД.', 'Предложение: «ВикСейл получит erid за вас» — 149 ₽ за креатив (site_link.erid_fee = 149; для пакета 28 — ads.erid_fee). Чистыми 128,7 ₽ — покрывает erid и до ~118 ₽ абонплаты.', 'Ссылка на сайт 690 ₽ картой: банк 31,99 + сбор 20,70 + УСН 41,40 → остаётся 595,91 ₽.']],
    ['Сбор 3 % с рекламы', ['Платит ВикСейл как распространитель, с дохода от рекламы за квартал. Сумму считает РКН по данным ЕРИР.', 'РКН выставляет расчёт до 15-го числа 2-го месяца после квартала, 10 дней на проверку, уплата до 5-го числа 3-го месяца.', '4 кв. 2026 → уплата до 05.03.2027; 1 кв. 2027 → до 05.06.2027; 2 кв. → до 05.09.2027; 3 кв. → до 05.12.2027. Штраф ИП 4–20 тыс. ₽.']],
    ['Комиссии банков', ['ЮKassa (основной): карты, SberPay, ЮMoney, T-Pay, Mir Pay, Alfa Pay — 2,8 % + 1 % за чек, без НДС (yookassa.ru/fees, 16.10.2026). СБП — индивидуально (считаем 0,7 %).', 'Возврат бесплатный, но комиссия за исходный платёж не возвращается (кроме отмены в день оплаты до 23:59 МСК).', 'С каждого платежа: чистыми = сумма − комиссия(банк, способ). Таблица ниже; правит Владелец, всё в журнале.']],
    ['ВикКойны', ['1 ВикКойн = 1 ₽ скидки. Не деньги, не выводятся, не в выручке и не в налоге.', 'В заказе — не больше 50 % цены. Нельзя: реклама, ссылка на сайт, ВикДруг, пополнение, оплата за результат, акционные цены.', 'Вручную — только вкладкой «ВикКойны вручную»: причина, больше 500 — подтверждение Владельца.']],
    ['Возвраты', ['На карту — с чеком возврата, уменьшает доход УСН. В Кошелёк — деньги остаются на сайте.', 'Потраченные ВикКойны возвращаются в партии сами. Комиссия банка — расход ВикСейл.', 'Вернуть деньги из раздела может только Владелец (фраза «ВЕРНУТЬ N»).']],
    ['УСН 6 % (справочно)', ['База = поступило − возвраты на карту. Комиссии банка базу не уменьшают.', 'Налог уменьшают страховые взносы ИП. Авансы — до 28.04, 28.07, 28.10; за год — декларация до 25.04, налог до 28.04.', 'ИП без НДС: в чеках «без НДС».']],
    ['Чек-лист месяца', ['Каждое утро: письмо-отчёт → «Сверка», новых сигналов должно быть 0.', '1–5 число: выписки клиентов сохраняются сами; выгрузить «Сводку» за прошлый месяц. До 10-го: сверить «Поступило» с банком.', 'До 20-го: разобрать «Контроль правил». 25-го: данные для ОРД. До 30-го: статистика и акты в ОРД.', '28.04/28.07/28.10 — аванс УСН. 15-е 2-го месяца после квартала — расчёт сбора 3 % в ЕРИР, до 5-го 3-го месяца — оплата. Раз в квартал — обновить ставки.']]
  ];
  var MNAME = { card: 'Карта', sbp: 'СБП', sberpay: 'SberPay', tpay: 'T-Pay', yoomoney: 'ЮMoney', mirpay: 'Mir Pay', alfapay: 'Alfa Pay', qr: 'СБП по QR', 'default': 'Прочее' };
  var PNAME = { yookassa: 'ЮKassa', tbank: 'Т-Банк', sber: 'Сбер', alfa: 'Альфа-Банк', vtb: 'ВТБ', sovcom: 'Совкомбанк', gazprom: 'Газпромбанк', sbp: 'СБП напрямую', 'default': 'Прочие' };
  function pctTxt(x) { return String(x || '0').replace('.', ','); }
  /* комиссия в копейках так же, как сервер (vsAccFeeKop): half-up, без float на деньгах */
  function bp(s) { var m = /^(\d{1,2})(?:[.,](\d{1,2}))?$/.exec(String(s || '0')); return m ? (+m[1]) * 100 + +((m[2] || '0') + '0').slice(0, 2) : 0; }
  function pctOf(k, s) { return Math.floor((k * bp(s) + 5000) / 10000); }
  function feeKop(k, r) { if (!r || k <= 0) return 0; var f = pctOf(k, r.pct) + pctOf(k, r.check_pct) + (+r.fix_kop || 0); f = Math.max(f, +r.min_kop || 0); return f + pctOf(f, r.vat_pct); }
  function k2r(k) { var neg = k < 0; k = Math.abs(k); return (neg ? '-' : '') + Math.floor(k / 100) + '.' + ('0' + (k % 100)).slice(-2); }
  function rMemo() {
    periodReload = null; loading();
    get('/fees').then(function (d) {
      var T = d.table || {};
      var h = '<div class="vsacc-panel"><h2 class="vsacc-h2">Памятка бухгалтера ' + q('memo') + '</h2><p class="vsacc-muted">Как считается каждый рубль и каждый ВикКойн. Полная версия — файл «Памятка бухгалтера» (PDF) в пакете.</p></div>';
      h += '<div class="vsacc-cols"><div>' + MEMO.map(function (s, i) {
        return '<details class="vsacc-panel"' + (i < 2 ? ' open' : '') + '><summary class="vsacc-h2" style="cursor:pointer;margin:0">' + esc(s[0]) + '</summary><ul style="margin:10px 0 0;padding-left:18px">' +
          s[1].map(function (t) { return '<li style="margin:0 0 6px">' + esc(t) + '</li>'; }).join('') + '</ul></details>';
      }).join('') + '</div><div>';
      h += '<div class="vsacc-panel"><h2 class="vsacc-h2">Калькулятор: сколько останется ' + q('calc') + '</h2><div class="vsacc-bar" style="align-items:end">' +
        '<label class="vsacc-field">Цена, ₽<input type="text" inputmode="decimal" name="cprice" value="690" maxlength="10" data-change="calc"></label>' +
        '<label class="vsacc-field">Банк и способ<select name="cway" data-change="calc">' + Object.keys(T).filter(function (p) { return p !== '_meta'; }).map(function (p) {
          return Object.keys(T[p]).map(function (m) { return '<option value="' + esc(p + '|' + m) + '"' + (p === 'yookassa' && m === 'card' ? ' selected' : '') + '>' + esc((PNAME[p] || p) + ' — ' + (MNAME[m] || m)) + '</option>'; }).join('');
        }).join('') + '</select></label>' +
        '<label class="vsacc-field">Что продаём<select name="ckind" data-change="calc"><option value="ad">Реклама (сбор 3 %)</option><option value="ad_erid">Реклама, erid получает ВикСейл (+10 ₽)</option><option value="svc">Услуга (без сбора)</option></select></label>' +
        '<button type="button" class="vsacc-btn vsacc-btn--sm" data-act="calc">Посчитать</button></div><div id="vsAccCalc"></div></div>';
      h += '<div class="vsacc-panel"><h2 class="vsacc-h2">Комиссии банков ' + q('feetab') + '</h2><div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('Банк') + th('Способ') + th('%', null, 1) + th('+ за чек, %', null, 1) +
        th('Фикс/мин, ₽', null, 1) + th('НДС, %', null, 1) + th('С 1 000 ₽', null, 1) + th('Проверено') + (d.can_edit ? '<th></th>' : '') + '</tr></thead><tbody>';
      Object.keys(T).forEach(function (p) {
        if (p === '_meta') return;
        Object.keys(T[p]).forEach(function (m) {
          var r = T[p][m] || {};
          h += '<tr><td data-l="Банк"><b>' + esc(PNAME[p] || p) + '</b></td><td data-l="Способ">' + esc(MNAME[m] || m) + '</td><td class="n" data-l="%">' + esc(pctTxt(r.pct)) + '</td><td class="n" data-l="за чек">' + esc(pctTxt(r.check_pct)) +
            '</td><td class="n" data-l="Фикс/мин">' + esc(k2r(+r.fix_kop || 0).replace('.', ',')) + ' / ' + esc(k2r(+r.min_kop || 0).replace('.', ',')) + '</td><td class="n" data-l="НДС">' + esc(pctTxt(r.vat_pct)) + '</td><td class="n" data-l="С 1 000 ₽" data-tip="Комиссия с платежа 1 000 ₽ с НДС">' + rub(k2r(feeKop(100000, r))) +
            '</td><td data-l="Проверено">' + esc(r.checked || '—') + (r.source ? '<div class="vsacc-muted" style="word-break:break-all">' + esc(r.source.replace(/^https:\/\//, '')) + '</div>' : '') + '</td>' +
            (d.can_edit ? '<td><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="feeEdit" data-arg="' + esc(p + '|' + m) + '" data-tip="Изменить ставку (запишется в журнал)">Изменить</button></td>' : '') + '</tr>';
        });
      });
      h += '</tbody></table></div>' + (d.can_edit ? '<button type="button" class="vsacc-btn vsacc-btn--sm" data-act="feeEdit" data-arg="" style="margin-top:10px" data-tip="Добавить банк или способ оплаты">Добавить ставку</button>' : '<p class="vsacc-muted">Менять ставки может Владелец.</p>') + '</div></div></div>';
      view.innerHTML = h;
      actions.calc = function () {
        var box = view.querySelector('#vsAccCalc'), raw = view.querySelector('[name=cprice]').value.replace(/\s/g, '').replace(',', '.');
        if (!/^\d{1,7}(\.\d{1,2})?$/.test(raw)) { box.innerHTML = '<div class="vsacc-note vsacc-note--bad">Цена — число, например 690 или 149,50</div>'; return; }
        var pp = raw.split('.'), k = (+pp[0]) * 100 + +((pp[1] || '0') + '0').slice(0, 2);
        var w = view.querySelector('[name=cway]').value.split('|'), r = (T[w[0]] || {})[w[1]], kind = view.querySelector('[name=ckind]').value;
        if (!r) { box.innerHTML = '<div class="vsacc-note vsacc-note--warn">Для расчёта выберите заполненную ставку банка. Комиссия без ставки не считается.</div>'; return; }
        var bank = feeKop(k, r), levy = kind === 'svc' ? 0 : pctOf(k, '3'), usn = pctOf(k, '6'), erid = kind === 'ad_erid' ? 1000 : 0, net = k - bank - levy - usn - erid;
        box.innerHTML = dlist([['Цена', rub(k2r(k))], ['− комиссия банка', rub(k2r(bank))], ['− сбор 3 %', rub(k2r(levy))], ['− УСН 6 % (справочно)', rub(k2r(usn))], ['− erid', rub(k2r(erid))], ['= остаётся ВикСейл', rub(k2r(net))]]) +
          '<p class="vsacc-muted">Абонплата ОРД (500 или 3 000 ₽/мес) делится на все креативы месяца — её здесь нет.</p>';
      };
      actions.feeEdit = function (key) {
        var p = key ? key.split('|') : ['', 'card'], r = key ? (T[p[0]] || {})[p[1]] || {} : {};
        modal({ title: key ? 'Ставка: ' + (PNAME[p[0]] || p[0]) + ' — ' + (MNAME[p[1]] || p[1]) : 'Новая ставка', body:
          '<label class="vsacc-field">Банк (код)<input type="text" name="prov" maxlength="32" value="' + esc(p[0]) + '"' + (key ? ' readonly' : '') + ' placeholder="например, tbank"></label>' +
          '<label class="vsacc-field">Способ<select name="meth"' + (key ? ' disabled' : '') + '>' + (d.methods || []).map(function (m) { return '<option value="' + esc(m) + '"' + (m === p[1] ? ' selected' : '') + '>' + esc(MNAME[m] || m) + '</option>'; }).join('') + '</select></label>' +
          '<label class="vsacc-field">Процент с платежа<input type="text" name="pct" maxlength="5" value="' + esc(pctTxt(r.pct || '')) + '" placeholder="2,8"></label>' +
          '<label class="vsacc-field">Доп. процент за чек<input type="text" name="check_pct" maxlength="5" value="' + esc(pctTxt(r.check_pct || '0')) + '"></label>' +
          '<label class="vsacc-field">Фикс за платёж, коп.<input type="text" inputmode="numeric" name="fix_kop" maxlength="6" value="' + esc(r.fix_kop || 0) + '"></label>' +
          '<label class="vsacc-field">Минимум за платёж, коп.<input type="text" inputmode="numeric" name="min_kop" maxlength="6" value="' + esc(r.min_kop || 0) + '"></label>' +
          '<label class="vsacc-field">НДС сверху, %<input type="text" name="vat_pct" maxlength="5" value="' + esc(pctTxt(r.vat_pct || '0')) + '"></label>' +
          '<label class="vsacc-field">Дата проверки<input type="date" name="checked" value="' + esc(mskToday()) + '"></label>' +
          '<label class="vsacc-field">Источник (ссылка https://…)<input type="url" name="source" maxlength="200" value="' + esc(r.source || '') + '"></label>',
          buttons: [{ text: 'Сохранить', cls: 'vsacc-btn--main', act: function (mm, b) {
            b.disabled = true;
            post('/fees', { action: 'save', provider: mm.val('prov').trim(), method: key ? p[1] : mm.val('meth'), pct: mm.val('pct').trim(), check_pct: mm.val('check_pct').trim(), fix_kop: +mm.val('fix_kop') || 0,
              min_kop: +mm.val('min_kop') || 0, vat_pct: mm.val('vat_pct').trim(), checked: mm.val('checked'), source: mm.val('source').trim() })
              .then(function () { closeModal(); toast('Ставка сохранена, запись в журнале'); rMemo(); }).catch(function (e) { b.disabled = false; fail(e); });
          } }, { text: 'Отмена', act: 'close' }] });
      };
      actions.calc();
    }).catch(function (e) { errBox(e, rMemo); });
  }

  /* ================= ЖУРНАЛ и РОЛИ ================= */
  var ACT = { export_summary: 'Выгрузил сводку', statement_view: 'Открыл выписку', statement_export: 'Выгрузил выписку', statement_saved_download: 'Скачал сохранённую выписку', pii_reveal: 'Посмотрел контакты полностью',
    client_search: 'Искал клиента', rescan: 'Запустил проверку', alert_check: 'Отметил сигнал проверенным', alert_resolve: 'Закрыл сигнал', task_create: 'Создал задачу', task_done: 'Закрыл задачу',
    refund_request: 'Запросил возврат', coins_request: 'Создал заявку на ВикКойны', coins_credit: 'Начислил ВикКойны', coins_reject: 'Отклонил заявку', report_link_create: 'Создал ссылку для заказчика',
    report_link_revoke: 'Отозвал ссылку', fee_change: 'Изменил ставку банка', export_ord: 'Выгрузил данные для ОРД', export_advertiser: 'Выгрузил отчёт рекламодателя', set_role: 'Изменил роль', registry_upload: 'Загрузил реестр банка' };
  var logPage = 1;
  function rLog() {
    periodReload = null; loading();
    get('/log', { page: logPage }).then(function (d) {
      var h = '<div class="vsacc-panel"><h2 class="vsacc-h2">Журнал действий ' + q('log') + '</h2>' + (d.items.length ? '<div class="vsacc-tw"><table class="vsacc-t vsacc-t--cards"><thead><tr>' + th('Когда (МСК)') + th('Кто') + th('Действие') + th('Объект') + '</tr></thead><tbody>' +
        d.items.map(function (l) { return '<tr><td data-l="Когда">' + esc(l.at) + '</td><td data-l="Кто">Админ ' + esc(l.admin_id) + ' <span class="vsacc-muted">' + (l.role === 'owner' ? 'Владелец' : 'Бухгалтер') + '</span></td><td data-l="Действие">' + esc(ACT[l.action] || l.action) + '</td><td data-l="Объект">' + esc(l.object || '—') + '</td></tr>'; }).join('') +
        '</tbody></table></div>' : '<div class="vsacc-empty">Записей пока нет.</div>') +
        (d.pages > 1 ? '<div class="vsacc-pager"><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="lp" data-arg="-1"' + (d.page <= 1 ? ' disabled' : '') + '>← Новее</button><span>' + d.page + ' из ' + d.pages + '</span><button type="button" class="vsacc-btn vsacc-btn--sm" data-act="lp" data-arg="1"' + (d.page >= d.pages ? ' disabled' : '') + '>Старее →</button></div>' : '') + '</div>';
      if (ROLE === 'owner') h += '<div class="vsacc-panel" id="vsAccRoles"><h2 class="vsacc-h2">Сотрудники и роли ' + q('roles') + '</h2><div class="vsacc-load">Загружаем…</div></div>';
      view.innerHTML = h;
      actions.lp = function (k) { logPage = Math.max(1, logPage + (+k)); rLog(); };
      if (ROLE === 'owner') loadRoles();
    }).catch(function (e) { errBox(e, rLog); });
  }
  function loadRoles() {
    var box = view.querySelector('#vsAccRoles');
    get('/log', { act: 'roles' }).then(function (d) {
      box.innerHTML = '<h2 class="vsacc-h2">Сотрудники и роли ' + q('roles') + '</h2>' +
        '<p class="vsacc-note">Права Владельца и Бухгалтера задаются защищёнными настройками сайта. Запись в журнале ролей сама по себе не даёт и не снимает доступ.</p>' +
        '<table class="vsacc-t"><thead><tr><th>Администратор</th><th>Запись роли</th></tr></thead><tbody>' + d.items.map(function (r) {
          return '<tr><td>Админ ID ' + esc(r.admin_id) + (r.admin_id === d.me ? ' (вы)' : '') + '</td><td>' + esc(r.role === 'owner' ? 'Владелец' : r.role === 'accountant' ? 'Бухгалтер' : r.role) + '</td></tr>';
        }).join('') + '</tbody></table>';
    }).catch(function (e) { box.innerHTML = '<div class="vsacc-note vsacc-note--bad">' + esc(safeMessage(e)) + '</div>'; });
  }

  go(S.tab);

  }
  return { install: install, resourceUrl: resourceUrl, tabUrl: tabUrl, parseMeta: parseMeta, lifeCycle: lifeCycle, transport: transport, SCREENS: SCREENS,
    MAX_JSON: MAX_JSON, MAX_DOWNLOAD: MAX_DOWNLOAD, TIMEOUT: TIMEOUT };
}

/* AP009 · Native accounting summary and explicit CSV/XLSX downloads. GET only. */
(function (global, factory) {
  'use strict';
  var api = factory();
  api.installSummary = api.install;
  api.suite = accountingSuiteFactory(api);
  api.install = api.suite.install;
  if (typeof module === 'object' && module.exports) { module.exports = api; return; }
  if (global && global.document) {
    (global.VSDashPlugins = global.VSDashPlugins || []).push(function (dash) { api.install(dash, global); });
  }
}(typeof window !== 'undefined' ? window : null, function () {
  'use strict';
  var DAY = 86400000, SEGMENTS = { all: 'Все профили', private: 'Частные лица', business: 'Бизнес' };
  var MONEY_FIELDS = ['revenue', 'paid_in', 'paid_in_orders', 'paid_in_topups', 'refunds_card', 'refunds_wallet', 'fees', 'net', 'ads', 'fee3', 'usn6', 'usn_base'];
  var COIN_FIELDS = ['credited_total', 'review_now', 'spent', 'expired', 'cancelled', 'restored', 'circulation', 'share_limit', 'over50_count', 'forbidden_count'];
  var MAX_EXPORT_BYTES = 2097152, MAX_ERROR_BYTES = 16384, EXPORT_TIMEOUT_MS = 45000;
  var EXPORT_TYPES = { csv: 'text/csv;charset=UTF-8', xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' };

  function failure(code, message) { var e = new Error(message); e.code = code; return e; }
  function badData() { throw failure('BAD_RESPONSE', 'Сводка получена в неполном или неверном формате. Значения не показаны.'); }
  function object(value) { if (!value || typeof value !== 'object' || Array.isArray(value)) badData(); return value; }
  function rows(value, max) { if (!Array.isArray(value) || value.length > max) badData(); return value; }
  function text(value, max) {
    if (typeof value !== 'string' || !value.trim() || value.length > (max || 200) || /[\x00-\x1f\x7f]/.test(value)) badData();
    return value;
  }
  function groupDigits(value) { return value.replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0'); }
  // Money stays decimal text throughout: Number/parseFloat cannot round a server amount.
  function money(value) {
    if (typeof value !== 'string' || !/^-?(?:0|[1-9]\d{0,16})\.\d{2}(?![\s\S])/.test(value)) badData();
    var negative = value.charAt(0) === '-', parts = (negative ? value.slice(1) : value).split('.');
    return (negative && value !== '-0.00' ? '−' : '') + groupDigits(parts[0]) + ',' + parts[1] + '\u00a0₽';
  }
  function integer(value) {
    if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0) badData();
    return groupDigits(String(value));
  }
  function percent(value) {
    if (typeof value !== 'string' || !/^(?:0|[1-9]\d{0,8})\.\d(?![\s\S])/.test(value)) badData();
    return value.replace('.', ',') + '\u00a0%';
  }
  function calendarDay(value) {
    if (typeof value !== 'string' || value.length !== 10 || !/^\d{4}-\d{2}-\d{2}$/.test(value)) throw failure('BAD_PERIOD', 'Укажите обе даты периода.');
    var year = +value.slice(0, 4), month = +value.slice(5, 7), day = +value.slice(8, 10), date = new Date(0);
    date.setUTCHours(0, 0, 0, 0); date.setUTCFullYear(year, month - 1, day);
    if (year < 1 || date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) {
      throw failure('BAD_PERIOD', 'Укажите существующие календарные даты.');
    }
    return date.getTime();
  }
  function period(from, to, seg) {
    var a = calendarDay(from), b = calendarDay(to);
    if (!Object.prototype.hasOwnProperty.call(SEGMENTS, seg)) throw failure('BAD_SEG', 'Выберите тип профиля.');
    if (Math.abs(b - a) / DAY + 1 > 366) throw failure('BAD_PERIOD', 'Выберите не более 366 календарных дней, включая обе даты.');
    return a <= b ? { from: from, to: to, seg: seg } : { from: to, to: from, seg: seg };
  }
  function isoDate(date) {
    return String(date.getUTCFullYear()).padStart(4, '0') + '-' + String(date.getUTCMonth() + 1).padStart(2, '0') + '-' + String(date.getUTCDate()).padStart(2, '0');
  }
  function moscowToday(now) {
    var parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Moscow', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now || new Date());
    var result = {};
    parts.forEach(function (p) { result[p.type] = p.value; });
    return result.year + '-' + result.month + '-' + result.day;
  }
  function preset(name, today) {
    var day = calendarDay(today), first = today.slice(0, 8) + '01';
    if (name === 'today') return { from: today, to: today };
    if (name === 'month') return { from: first, to: today };
    if (name === 'previous') {
      var last = isoDate(new Date(calendarDay(first) - DAY));
      return { from: last.slice(0, 8) + '01', to: last };
    }
    if (name === 'yesterday') { var previous = isoDate(new Date(day - DAY)); return { from: previous, to: previous }; }
    throw failure('BAD_PERIOD', 'Выберите период.');
  }
  function same(a, b) { return !!a && !!b && a.from === b.from && a.to === b.to && a.seg === b.seg; }
  function feeState(m) { return !m.fees_estimated ? 'actual' : m.fees_table_empty ? 'unknown' : 'estimate'; }
  function summary(data, requested) {
    object(data); object(data.period); object(data.money); object(data.coins); object(data.alerts); object(data.media); object(data.flags);
    var echoed;
    try { echoed = period(data.period.from, data.period.to, data.seg); } catch (_) { badData(); }
    if (!same(echoed, requested) || data.period.from !== echoed.from || data.period.to !== echoed.to || !['owner', 'accountant'].includes(data.role)) badData();
    var m = data.money, c = data.coins, media = data.media;
    MONEY_FIELDS.forEach(function (key) { money(m[key]); });
    if (typeof m.fees_estimated !== 'boolean' || typeof m.fees_table_empty !== 'boolean') badData();
    rows(m.groups, 64).forEach(function (g) {
      object(g); text(g.key, 80); text(g.title); integer(g.count); money(g.money); money(g.price); integer(g.coins); percent(g.coins_share);
    });
    rows(m.fees_by, 128).forEach(function (f) {
      object(f); text(f.provider, 80); text(f.method, 80); integer(f.count); money(f.amount); money(f.fee); money(f.net);
    });
    COIN_FIELDS.forEach(function (key) { integer(c[key]); }); percent(c.share_pct);
    rows(c.credited, 64).forEach(function (r) { object(r); text(r.key, 80); text(r.title); integer(r.amount); integer(r.count); });
    var seen = Object.create(null);
    rows(data.days, 366).forEach(function (r) {
      object(r); try { calendarDay(r.day); } catch (_) { badData(); }
      if (r.day < echoed.from || r.day > echoed.to || seen[r.day]) badData(); seen[r.day] = true;
      money(r.revenue); money(r.paid_in);
    });
    integer(data.alerts.recon); integer(data.alerts.rules);
    rows(media.rows, 128).forEach(function (r) { object(r); text(r.title); integer(r.count); money(r.money); integer(r.coins); });
    integer(media.gift); integer(media.gift_count); money(media.refunds); integer(media.refunds_count);
    if (typeof data.flags.fees_note !== 'string' || data.flags.fees_note.length > 500 || /[\x00-\x1f\x7f]/.test(data.flags.fees_note)) badData();
    return data;
  }
  function endpoint(base, origin, filters) {
    if (typeof base !== 'string' || !base) throw failure('MODULE_CONFIG', 'Адрес бухгалтерской сводки не настроен.');
    var url;
    try { url = new URL(base, origin); } catch (_) { throw failure('MODULE_CONFIG', 'Адрес бухгалтерской сводки не настроен.'); }
    if (url.origin !== origin || url.username || url.password || url.hash || !['/admin2/api/acc', '/api/v7/admin/acc'].includes(url.pathname) || url.search) {
      throw failure('MODULE_CONFIG', 'Адрес бухгалтерской сводки не настроен.');
    }
    url.searchParams.set('action', 'summary'); url.searchParams.set('from', filters.from); url.searchParams.set('to', filters.to); url.searchParams.set('seg', filters.seg);
    return url.pathname + url.search;
  }
  function exportName(filters, format) {
    if (typeof format !== 'string' || !Object.prototype.hasOwnProperty.call(EXPORT_TYPES, format)) throw failure('BAD_FORMAT', 'Выберите CSV или XLSX.');
    var selected = period(filters.from, filters.to, filters.seg);
    return 'viksale_svodka_' + selected.from + '_' + selected.to + '_' + selected.seg + '.' + format;
  }
  function exportEndpoint(base, origin, filters, format) {
    exportName(filters, format);
    var selected = period(filters.from, filters.to, filters.seg);
    return endpoint(base, origin, selected) + '&format=' + format;
  }
  function responseError(bytes, status) {
    var code = status === 401 ? 'AUTH' : status === 403 ? 'FORBIDDEN' : status === 429 ? 'RATE_LIMIT' : 'EXPORT_FAILED';
    try {
      var data = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
      if (data && data.error && typeof data.error.code === 'string' && /^[A-Z][A-Z0-9_]{0,63}$/.test(data.error.code)) code = data.error.code;
    } catch (_) { /* Never display response text, HTML, debug details or arbitrary messages. */ }
    return failure(code, 'Не удалось подготовить выгрузку.');
  }
  async function discardResponse(response, error) {
    try { if (response.body && typeof response.body.cancel === 'function') await response.body.cancel(); } catch (_) { /* best effort */ }
    throw error;
  }
  async function exportBytes(response, maximum, current) {
    var declared = response.headers.get('Content-Length');
    var encoding = (response.headers.get('Content-Encoding') || 'identity').toLowerCase();
    if (declared !== null && (!/^(0|[1-9][0-9]*)$/.test(declared) || !Number.isSafeInteger(Number(declared)) || Number(declared) > maximum)) {
      return discardResponse(response, failure('EXPORT_TOO_LARGE', 'Выгрузка превышает допустимый размер.'));
    }
    // A bounded stream is required; an unbounded arrayBuffer/blob fallback is deliberately absent.
    if (!response.body || typeof response.body.getReader !== 'function') {
      return discardResponse(response, failure('EXPORT_UNAVAILABLE', 'Скачивание в этом браузере недоступно.'));
    }
    var reader = response.body.getReader(), chunks = [], total = 0;
    try {
      for (;;) {
        if (!current()) throw failure('EXPORT_STALE', 'Показанная сводка изменилась.');
        var part = await reader.read();
        if (!current()) throw failure('EXPORT_STALE', 'Показанная сводка изменилась.');
        if (part.done) break;
        if (!(part.value instanceof Uint8Array)) throw failure('EXPORT_BAD_RESPONSE', 'Неверный формат выгрузки.');
        total += part.value.byteLength;
        if (total > maximum) throw failure('EXPORT_TOO_LARGE', 'Выгрузка превышает допустимый размер.');
        chunks.push(part.value);
      }
      // Fetch exposes decoded chunks; gzip/br Content-Length describes the encoded transport.
      if (!total || (encoding === 'identity' && declared !== null && Number(declared) !== total)) throw failure('EXPORT_BAD_RESPONSE', 'Выгрузка получена не полностью.');
      var bytes = new Uint8Array(total), offset = 0;
      chunks.forEach(function (chunk) { bytes.set(chunk, offset); offset += chunk.byteLength; });
      return bytes;
    } catch (error) {
      try { await reader.cancel(); } catch (_) { /* no retry */ }
      throw error;
    } finally { reader.releaseLock(); }
  }
  async function readExport(win, base, origin, filters, format, current, signal) {
    var filename = exportName(filters, format), url = exportEndpoint(base, origin, filters, format);
    if (!current() || typeof win.fetch !== 'function') throw failure('EXPORT_UNAVAILABLE', 'Скачивание сейчас недоступно.');
    var response = await win.fetch(url, { method: 'GET', credentials: 'same-origin', redirect: 'error', cache: 'no-store', signal: signal, headers: { Accept: EXPORT_TYPES[format] } });
    if (!current()) return discardResponse(response, failure('EXPORT_STALE', 'Показанная сводка изменилась.'));
    if (response.redirected || (response.url && new URL(response.url, origin).href !== new URL(url, origin).href)) {
      return discardResponse(response, failure('EXPORT_BAD_RESPONSE', 'Неожиданный адрес выгрузки.'));
    }
    var contentType = (response.headers.get('Content-Type') || '').toLowerCase().replace(/\s/g, '');
    if (/^application\/(?:json|problem\+json)(?:;|$)/.test(contentType)) {
      throw responseError(await exportBytes(response, MAX_ERROR_BYTES, current), response.status);
    }
    if (!response.ok || response.status !== 200) return discardResponse(response, responseError(new Uint8Array(), response.status));
    var expectedType = EXPORT_TYPES[format].toLowerCase();
    if (contentType !== expectedType) return discardResponse(response, failure('EXPORT_BAD_RESPONSE', 'Сервер не вернул выбранный формат файла.'));
    var bytes = await exportBytes(response, MAX_EXPORT_BYTES, current);
    if (format === 'csv') {
      var csv;
      try { csv = new TextDecoder('utf-8', { fatal: true }).decode(bytes).replace(/^\uFEFF/, '').trimStart(); }
      catch (_) { throw failure('EXPORT_BAD_RESPONSE', 'CSV получен в неверной кодировке.'); }
      if (!csv || /^[\[{]/.test(csv)) throw responseError(bytes, response.status);
      if (csv.charAt(0) === '<' || csv.indexOf('\u0000') !== -1) throw failure('EXPORT_BAD_RESPONSE', 'Вместо CSV получен другой ответ.');
    } else {
      // Native writer uses an ordinary ZIP with no comment. This rejects JSON/HTML/truncated downloads;
      // complete workbook/XML correctness belongs to the backend's isolated writer tests.
      var end = bytes.length - 22;
      if (end < 4 || bytes[0] !== 80 || bytes[1] !== 75 || bytes[2] !== 3 || bytes[3] !== 4 ||
          bytes[end] !== 80 || bytes[end + 1] !== 75 || bytes[end + 2] !== 5 || bytes[end + 3] !== 6 || bytes[end + 20] || bytes[end + 21]) {
        throw failure('EXPORT_BAD_RESPONSE', 'XLSX получен не полностью или имеет неверный формат.');
      }
    }
    return { bytes: bytes, filename: filename, mime: EXPORT_TYPES[format] };
  }
  async function fetchExport(win, base, origin, filters, format, current) {
    if (typeof win.AbortController !== 'function' || typeof win.setTimeout !== 'function' || typeof win.clearTimeout !== 'function') {
      throw failure('EXPORT_UNAVAILABLE', 'Браузер не поддерживает безопасное ограничение скачивания.');
    }
    var controller = new win.AbortController(), expired = false, timeout;
    var deadline = new Promise(function (_, reject) {
      timeout = win.setTimeout(function () { expired = true; controller.abort(); reject(failure('EXPORT_TIMEOUT', 'Время ожидания выгрузки истекло.')); }, EXPORT_TIMEOUT_MS);
    });
    try { return await Promise.race([readExport(win, base, origin, filters, format, function () { return !expired && current(); }, controller.signal), deadline]); }
    catch (error) { if (expired) throw failure('EXPORT_TIMEOUT', 'Время ожидания выгрузки истекло.'); throw error; }
    finally { win.clearTimeout(timeout); }
  }
  function saveExport(win, file) {
    if (!win.URL || typeof win.URL.createObjectURL !== 'function' || typeof win.URL.revokeObjectURL !== 'function' ||
        typeof win.Blob !== 'function' || typeof win.setTimeout !== 'function') throw failure('EXPORT_UNAVAILABLE', 'Скачивание в этом браузере недоступно.');
    var link = win.document.createElement('a'), blob = new win.Blob([file.bytes], { type: file.mime }), url = win.URL.createObjectURL(blob), clicked = false;
    try {
      link.href = url; link.download = file.filename; link.hidden = true;
      win.document.body.appendChild(link); link.click(); clicked = true;
    } finally {
      try { link.remove(); } finally {
        if (clicked) win.setTimeout(function () { win.URL.revokeObjectURL(url); }, 1000);
        else win.URL.revokeObjectURL(url);
      }
    }
  }
  function safeError(error) {
    var messages = {
      CODE_REQUIRED: 'Подтвердите доступ к категории «Финансы» кодом из письма.',
      AUTH: 'Сессия завершена. Войдите в админку и откройте сводку снова.',
      TWOFA: 'Завершите подтверждение входа в админку.',
      VIEW_ONLY: 'Вернитесь к своей роли для просмотра бухгалтерской сводки.',
      FORBIDDEN: 'Бухгалтерская сводка доступна Владельцу и Бухгалтеру.',
      ACCOUNTANT_DISABLED: 'Бухгалтерия выключена в настройках сайта. Сводка пока недоступна.',
      NOT_AVAILABLE: 'Раздел сейчас недоступен.',
      REPORT_UNAVAILABLE: 'Не удалось загрузить бухгалтерскую сводку. Попробуйте позже.',
      REPORT_TOO_LARGE: 'Слишком много платежей для одного отчёта. Сократите период.',
      BAD_RESPONSE: 'Сводка получена в неполном или неверном формате. Значения не показаны.',
      BAD_PERIOD: 'Проверьте даты: период должен содержать не более 366 календарных дней.',
      BAD_SEG: 'Выберите тип профиля.',
      BAD_FORMAT: 'Выберите CSV или XLSX.',
      EXPORT_DENIED: 'Выгрузка недоступна для текущего доступа.',
      EXPORT_FAILED: 'Не удалось подготовить файл. Попробуйте скачать его ещё раз.',
      EXPORT_BAD_RESPONSE: 'Файл получен не полностью или сервер вернул другой ответ. Скачивание не начато.',
      EXPORT_TOO_LARGE: 'Выгрузка превышает 2 МиБ. Сократите период и обновите сводку.',
      EXPORT_UNAVAILABLE: 'Подготовка выбранного файла сейчас недоступна.',
      EXPORT_STALE: 'Обновите сводку перед скачиванием.',
      EXPORT_TIMEOUT: 'Сервер не передал файл за 45 секунд. Попробуйте скачать его снова вручную.',
      MODULE_CONFIG: 'Адрес бухгалтерской сводки не настроен.',
      RATE: 'Слишком много запросов. Подождите и обновите сводку вручную.',
      RATE_LIMIT: 'Слишком много запросов. Подождите и обновите сводку вручную.',
      429: 'Слишком много запросов. Подождите и обновите сводку вручную.'
    };
    var code = error && error.code;
    if (typeof code !== 'string' && typeof code !== 'number') code = 'UNAVAILABLE';
    return failure(code, Object.prototype.hasOwnProperty.call(messages, code) ? messages[code] : 'Не удалось загрузить сводку. Проверьте соединение и попробуйте ещё раз.');
  }

  function install(dash, win) {
    if (!dash || !dash.ui || typeof dash.registerScreen !== 'function') return;
    var ui = dash.ui, doc = win.document, lastFilters = null;
    dash.registerScreen('acc', function (box) {
      var root = doc.querySelector('[data-vd-root]'), base = root && root.getAttribute('data-acc-api');
      var h = ui.h, host = h('div.vd-acc', { 'data-acc-summary': '', 'aria-label': 'Бухгалтерская сводка' });
      box.appendChild(host);
      if (dash.demo) { host.appendChild(h('p.vd-note.vd-note--info', { text: 'Бухгалтерская сводка доступна после входа на рабочий сайт.' })); return; }
      var initial = lastFilters || Object.assign(preset('month', moscowToday()), { seg: 'all' });
      var applied = period(initial.from, initial.to, initial.seg), serial = 0, busy = false, exportBusy = false, shown = null, shownSerial = 0;
      var presetInput = ui.select([['month', 'Этот месяц'], ['today', 'Сегодня'], ['yesterday', 'Вчера'], ['previous', 'Прошлый месяц'], ['custom', 'Свой период']], lastFilters ? 'custom' : 'month');
      var from = ui.input(applied.from, { type: 'date', required: true, min: '0001-01-01', max: '9999-12-31' });
      var to = ui.input(applied.to, { type: 'date', required: true, min: '0001-01-01', max: '9999-12-31' });
      var segment = ui.select(Object.keys(SEGMENTS).map(function (key) { return [key, SEGMENTS[key]]; }), applied.seg);
      var filterNote = h('p.vd-help.vd-acc-filter-note', { role: 'status', 'aria-live': 'polite', text: 'Даты включены в период. Часовой пояс — Москва (МСК), максимум 366 дней.' });
      var validation = h('div.vd-acc-validation', { role: 'alert' });
      var status = h('p.vd-mute.vd-acc-updated', { role: 'status', 'aria-live': 'polite', text: 'Сводка ещё не загружена.' });
      var content = h('div.vd-acc-results', { 'aria-label': 'Данные сводки', 'aria-busy': 'false' });
      var apply = h('button.vd-btn.vd-btn--main', { type: 'submit', text: 'Применить' });
      var refresh = ui.btn('Обновить', function () { load(applied); }, '', 'refresh');
      var form = h('form.vd-acc-filters', { novalidate: true }, [
        h('fieldset', null, [h('legend', { text: 'Период и профили' }), h('div.vd-acc-filter-grid', null, [
          ui.field('Период', presetInput), ui.field('С', from), ui.field('По', to), ui.field('Тип профиля', segment)
        ])]), filterNote, validation, h('div.vd-acc-toolbar', null, [apply, refresh, status])
      ]);
      var csvButton = ui.btn('Скачать CSV', function () { download('csv'); }, '.vd-btn--ghost');
      var xlsxButton = ui.btn('Скачать XLSX', function () { download('xlsx'); }, '.vd-btn--ghost');
      csvButton.setAttribute('type', 'button'); xlsxButton.setAttribute('type', 'button');
      var exportNote = h('p.vd-help.vd-acc-export-note');
      var exportStatus = h('p.vd-mute.vd-acc-export-status', { role: 'status', 'aria-live': 'polite' });
      var exportErrors = h('div.vd-acc-export-errors', { role: 'alert' });
      var exports = h('div.vd-acc-exports', { role: 'group', 'aria-label': 'Выгрузка показанной сводки', hidden: true }, [
        h('div.vd-acc-toolbar', null, [csvButton, xlsxButton]), exportNote, exportStatus
      ]);
      exports.hidden = true;
      host.appendChild(form); host.appendChild(exports); host.appendChild(exportErrors); host.appendChild(content);

      function active(token) { return token === serial && host.isConnected && (!dash.state || dash.state.screen === 'acc'); }
      function dirty() { return from.value !== applied.from || to.value !== applied.to || segment.value !== applied.seg; }
      function controls() {
        var pending = busy || exportBusy;
        apply.disabled = pending || !dirty(); refresh.disabled = pending;
        [presetInput, from, to, segment].forEach(function (input) { input.disabled = pending; });
        csvButton.disabled = xlsxButton.disabled = pending || !shown || !active(shownSerial);
        exports.hidden = !shown;
        exports.setAttribute('aria-busy', exportBusy ? 'true' : 'false');
        if (shown) exportNote.textContent = 'Выгружается показанный период: ' + dateLabel(shown.from) + ' — ' + dateLabel(shown.to) + ' · МСК · ' + SEGMENTS[shown.seg] + '. Данные пересчитываются при скачивании.' + (dirty() ? ' Изменённые фильтры ещё не применены и в этот файл не попадут.' : '');
      }
      function changed() {
        ui.clear(validation); from.removeAttribute('aria-invalid'); to.removeAttribute('aria-invalid');
        filterNote.textContent = dirty() ? 'Фильтры изменены. Нажмите «Применить». «Обновить» повторяет показанный период.' : 'Даты включены в период. Часовой пояс — Москва (МСК), максимум 366 дней.';
        controls();
      }
      presetInput.addEventListener('change', function () {
        if (presetInput.value !== 'custom') { var next = preset(presetInput.value, moscowToday()); from.value = next.from; to.value = next.to; }
        changed();
      });
      [from, to].forEach(function (input) { input.addEventListener('input', function () { presetInput.value = 'custom'; changed(); }); });
      segment.addEventListener('change', changed);
      form.addEventListener('submit', function (event) {
        event.preventDefault(); if (busy || exportBusy) return;
        try {
          var next = period(from.value, to.value, segment.value); from.value = next.from; to.value = next.to;
          ui.clear(validation); from.removeAttribute('aria-invalid'); to.removeAttribute('aria-invalid'); load(next);
        } catch (error) {
          validation.textContent = error.message; from.setAttribute('aria-invalid', 'true'); to.setAttribute('aria-invalid', 'true'); from.focus();
        }
      });

      function load(filters) {
        if (exportBusy || !host.isConnected || (dash.state && dash.state.screen !== 'acc')) return;
        shown = null; controls(); ui.clear(exportErrors); exportStatus.textContent = '';
        var url;
        try { url = endpoint(base, win.location.origin, filters); }
        catch (error) { ui.errorBox(content, safeError(error)); status.textContent = 'Сводка недоступна.'; return; }
        applied = { from: filters.from, to: filters.to, seg: filters.seg }; lastFilters = applied;
        var requested = applied, token = ++serial;
        busy = true; controls(); content.setAttribute('aria-busy', 'true'); ui.loading(content);
        status.textContent = 'Загружаем сводку…'; changed();
        // The summary stays on the normal native JSON helper; binary downloads use the bounded reader.
        ui.req(url, { method: 'GET' }).then(function (data) {
          if (!active(token)) return;
          render(summary(data, requested));
          shown = { from: requested.from, to: requested.to, seg: requested.seg }; shownSerial = token;
          status.textContent = 'Обновлено: ' + new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Moscow', hour: '2-digit', minute: '2-digit', second: '2-digit' }).format(new Date()) + ' МСК';
        }).catch(function (error) {
          if (!active(token)) return;
          // Native errorBox retains the existing Finance CODE_REQUIRED flow.
          ui.errorBox(content, safeError(error), function () { if (active(token)) load(requested); });
          status.textContent = 'Сводка не загружена. Значения не показаны.';
        }).then(function () {
          if (!active(token)) return;
          busy = false; content.setAttribute('aria-busy', 'false'); controls();
        });
      }

      function download(format) {
        if (busy || exportBusy || !shown || !active(shownSerial)) return;
        var selected = { from: shown.from, to: shown.to, seg: shown.seg }, token = shownSerial;
        var current = function () { return active(token) && same(shown, selected); };
        exportBusy = true; controls(); ui.clear(exportErrors); exportStatus.textContent = 'Готовим ' + format.toUpperCase() + '…';
        fetchExport(win, base, win.location.origin, selected, format, current).then(function (file) {
          if (!current()) return;
          saveExport(win, file); exportStatus.textContent = 'Скачивание ' + format.toUpperCase() + ' начато.';
        }).catch(function (error) {
          if (!current()) return;
          exportStatus.textContent = 'Скачивание не начато.';
          if (['AUTH', 'TWOFA', 'CODE_REQUIRED', 'VIEW_ONLY', 'FORBIDDEN', 'EXPORT_DENIED', 'ACCOUNTANT_DISABLED', 'NOT_AVAILABLE'].includes(error && error.code)) {
            shown = null; ui.clear(exportErrors); ui.errorBox(content, safeError(error)); status.textContent = 'Доступ к сводке нужно подтвердить заново.';
          } else ui.errorBox(exportErrors, safeError(error && error.code ? error : failure('EXPORT_FAILED', '')));
        }).finally(function () {
          exportBusy = false;
          if (active(token)) controls();
        });
      }

      function note(value) { return h('p.vd-acc-note.vd-tx2', { text: value }); }
      function panel(title, children) { return ui.card(title, children); }
      function metric(title, value, detail) {
        return h('div.vd-acc-metric', null, [h('h3', { text: title }), h('p.vd-acc-value', { text: value }), note(detail)]);
      }
      function totals(items) {
        var list = h('dl.vd-acc-totals');
        items.forEach(function (item) { list.appendChild(h('div', null, [h('dt', { text: item[0] }), h('dd', { text: item[1] })])); });
        return list;
      }
      function table(caption, headings, values, empty) {
        if (!values.length) return note(empty);
        var body = h('tbody'), head = h('tr');
        headings.forEach(function (title, index) { head.appendChild(h('th', { scope: 'col', text: title, cls: index ? 'vd-acc-number' : '' })); });
        values.forEach(function (row) {
          var tr = h('tr'); row.forEach(function (value, index) {
            tr.appendChild(h(index ? 'td' : 'th', { scope: index ? null : 'row', text: value, 'data-label': headings[index], cls: index ? 'vd-acc-number' : '' }));
          }); body.appendChild(tr);
        });
        return h('div.vd-acc-table-wrap', null, [h('table.vd-acc-table', null, [h('caption.vd-acc-sr', { text: caption }), h('thead', null, head), body])]);
      }
      function dateLabel(value) { return value.slice(8, 10) + '.' + value.slice(5, 7) + '.' + value.slice(0, 4); }
      function render(data) {
        var m = data.money, c = data.coins, media = data.media, fees = feeState(m);
        var feeNote = fees === 'unknown' ? 'Ставки комиссий не заполнены. Комиссии и чистый приход пока недоступны.' : fees === 'estimate' ? 'Комиссии и чистый приход — оценка по ставкам из настроек, а не подтверждённые суммы банка.' : 'Комиссии получены из учёта эквайеров.';
        ui.clear(content);
        content.appendChild(h('p.vd-acc-period', { text: dateLabel(data.period.from) + ' — ' + dateLabel(data.period.to) + ' · МСК · ' + SEGMENTS[data.seg] }));
        content.appendChild(h('div.vd-acc-metrics', null, [
          metric('Выручка по услугам', money(m.revenue), 'Деньги по оплаченным заказам: карта, СБП и Кошелёк. ВикКойны в выручку не входят.'),
          metric('Поступило денег', money(m.paid_in), 'Оплата услуг картой / СБП плюс успешные пополнения Кошелька.'),
          metric('Чистый приход' + (fees === 'estimate' ? ' · оценка' : ''), fees === 'unknown' ? 'Недоступен' : money(m.net), 'Поступило − возвраты на карту − комиссии.'),
          metric('Начислено ВикКойнов', integer(c.credited_total), 'За выбранный период. ВикКойны — скидка, а не деньги.')
        ]));
        content.appendChild(panel('Деньги за период', [totals([
          ['Оплата услуг картой / СБП', money(m.paid_in_orders)], ['Пополнения Кошелька', money(m.paid_in_topups)],
          ['Возвраты на карту', money(m.refunds_card)], ['Возвраты в Кошелёк', money(m.refunds_wallet)],
          ['Комиссии' + (fees === 'estimate' ? ' · оценка' : ''), fees === 'unknown' ? 'Недоступны' : money(m.fees)]
        ]), note(feeNote), note('Оплата из Кошелька входит в выручку. В поступлениях она повторно не учитывается.') ]));
        content.appendChild(panel('Выручка по услугам', [table('Выручка по группам услуг', ['Услуги', 'Заказов', 'Деньгами', 'ВикКойнов', 'Доля ВикКойнов'], m.groups.map(function (r) {
          return [r.title, integer(r.count), money(r.money), integer(r.coins), percent(r.coins_share)];
        }), 'За выбранный период оплаченных услуг не найдено.')]));
        if (m.fees_by.length) content.appendChild(panel(m.fees_estimated ? 'Расчёт комиссий по способам оплаты' : 'Комиссии по способам оплаты', [note(feeNote), m.fees_estimated ? note('Для оплат услуг расчёт использует карточную ставку; для пополнений Кошелька — записанный способ оплаты. Разбивка услуг по карте и СБП здесь не подтверждена.') : null, table('Разбивка комиссий', ['Эквайер / способ', 'Платежей', 'Сумма платежей', 'Комиссия', 'После комиссии'], m.fees_by.map(function (r) {
          return [r.provider + ' / ' + r.method, integer(r.count), money(r.amount), fees === 'unknown' ? 'Недоступна' : money(r.fee), fees === 'unknown' ? 'Недоступно' : money(r.net)];
        }), '')]));
        content.appendChild(panel('ВикКойны', [
          totals([['Списано на оплату', integer(c.spent)], ['Сгорело', integer(c.expired)], ['Отменено / отклонено', integer(c.cancelled)], ['Возвращено', integer(c.restored)],
            ['В обороте сейчас', integer(c.circulation)], ['На проверке сейчас', integer(c.review_now)], ['Доля в стоимости заказов', percent(c.share_pct)]]),
          note('«В обороте» и «На проверке» — текущие остатки выбранного типа профилей, независимо от дат периода.'),
          table('Начисления ВикКойнов по видам', ['Вид начисления', 'Начислений', 'ВикКойнов'], c.credited.map(function (r) { return [r.title, integer(r.count), integer(r.amount)]; }), 'Начислений за период нет.'),
          note('Контроль за период: заказов с долей ВикКойнов выше ' + integer(c.share_limit) + '% — ' + integer(c.over50_count) + '; в запрещённых категориях — ' + integer(c.forbidden_count) + '.')
        ]));
        content.appendChild(panel('По дням · МСК', [
          note('В колонке «Пополнения Кошелька» показаны только пополнения. Оплата услуг картой / СБП в неё не включена.'),
          table('Выручка и пополнения по дням', ['Дата', 'Выручка по услугам', 'Пополнения Кошелька'], data.days.slice().sort(function (a, b) { return a.day.localeCompare(b.day); }).map(function (r) {
            return [dateLabel(r.day), money(r.revenue), money(r.paid_in)];
          }), 'За выбранный период выручки и пополнений нет.')
        ]));
        content.appendChild(panel('Фото и видео к объявлению', [
          table('Оплата пакетов фото и мест для видео', ['Услуга', 'Заказов', 'Деньгами', 'ВикКойнов'], media.rows.map(function (r) { return [r.title, integer(r.count), money(r.money), integer(r.coins)]; }), 'За выбранный период оплаченных пакетов фото и мест для видео нет.'),
          totals([['Подарено ВикКойнов за фото', integer(media.gift)], ['Начислений подарка', integer(media.gift_count)], ['Возвраты по фото и видео', money(media.refunds)], ['Возвратов', integer(media.refunds_count)]])
        ]));
        content.appendChild(panel('Справочные расчёты', [
          note('Оценки по заложенным ставкам 6 % и 3 %. Они не заменяют расчёт бухгалтера и проверку применимых налоговых правил.'),
          totals([['База расчёта: поступило − возвраты на карту, не ниже нуля', money(m.usn_base)], ['УСН 6 % · справочно', money(m.usn6)], ['Выручка от рекламы', money(m.ads)], ['Сбор 3 % с рекламы · справочно', money(m.fee3)]]),
          note('Суммы рассчитаны за выбранный период; итоговые обязательства и применимость ставок здесь не подтверждаются.')
        ]));
        content.appendChild(note('Новые сигналы сейчас по всему сайту: сверка — ' + integer(data.alerts.recon) + ', контроль правил — ' + integer(data.alerts.rules) + '. Эти счётчики не ограничены выбранным периодом и типом профиля.'));
      }
      controls(); load(applied);
    });
  }
  return { install: install, money: money, integer: integer, percent: percent, calendarDay: calendarDay, period: period, moscowToday: moscowToday, preset: preset, summary: summary, endpoint: endpoint, safeError: safeError, feeState: feeState,
    exportName: exportName, exportEndpoint: exportEndpoint, fetchExport: fetchExport, MAX_EXPORT_BYTES: MAX_EXPORT_BYTES, EXPORT_TIMEOUT_MS: EXPORT_TIMEOUT_MS };
}));

}());
