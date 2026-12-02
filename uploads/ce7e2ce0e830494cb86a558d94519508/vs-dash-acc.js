/* AP009 · Native accounting summary and explicit CSV/XLSX downloads. GET only. */
(function (global, factory) {
  'use strict';
  var api = factory();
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
