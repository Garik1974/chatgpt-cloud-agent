/* AP009 · Native accounting summary. GET only; no background refresh or money actions. */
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
      var applied = period(initial.from, initial.to, initial.seg), serial = 0, busy = false;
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
      host.appendChild(form); host.appendChild(content);

      function active(token) { return token === serial && host.isConnected && (!dash.state || dash.state.screen === 'acc'); }
      function dirty() { return from.value !== applied.from || to.value !== applied.to || segment.value !== applied.seg; }
      function controls() {
        apply.disabled = busy || !dirty(); refresh.disabled = busy;
        [presetInput, from, to, segment].forEach(function (input) { input.disabled = busy; });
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
        event.preventDefault(); if (busy) return;
        try {
          var next = period(from.value, to.value, segment.value); from.value = next.from; to.value = next.to;
          ui.clear(validation); from.removeAttribute('aria-invalid'); to.removeAttribute('aria-invalid'); load(next);
        } catch (error) {
          validation.textContent = error.message; from.setAttribute('aria-invalid', 'true'); to.setAttribute('aria-invalid', 'true'); from.focus();
        }
      });

      function load(filters) {
        if (!host.isConnected || (dash.state && dash.state.screen !== 'acc')) return;
        var url;
        try { url = endpoint(base, win.location.origin, filters); }
        catch (error) { ui.errorBox(content, safeError(error)); status.textContent = 'Сводка недоступна.'; return; }
        applied = { from: filters.from, to: filters.to, seg: filters.seg }; lastFilters = applied;
        var requested = applied, token = ++serial;
        busy = true; controls(); content.setAttribute('aria-busy', 'true'); ui.loading(content);
        status.textContent = 'Загружаем сводку…'; changed();
        // ui.req owns the normal session/JSON handling. No direct fetch, retries or timers.
        ui.req(url, { method: 'GET' }).then(function (data) {
          if (!active(token)) return;
          render(summary(data, requested));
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
  return { install: install, money: money, integer: integer, percent: percent, calendarDay: calendarDay, period: period, moscowToday: moscowToday, preset: preset, summary: summary, endpoint: endpoint, safeError: safeError, feeState: feeState };
}));
