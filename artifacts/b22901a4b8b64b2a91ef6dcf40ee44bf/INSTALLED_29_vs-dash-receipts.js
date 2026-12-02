/* ВикСейл — пакет 70 «Чеки и касса (54-ФЗ)», экран «Финансы → Чеки и касса» дашборда 59 (модуль vs-dash-receipts.js, 18.10.2026).
   Подключается ПОСЛЕ vs-dash.min.js, регистрируется через VSDashPlugins (ядро не трогает). Экран 'fin_receipts' (группа «Финансы»:
   вход только по коду категории, видят Владелец и Бухгалтер; Администратор — только в наладке и только смотреть).
   Что здесь: кто выдаёт чеки (поставщик под выключателем), режим кассы, ключи (поля пустые — вставляет только Владелец),
   срок фискального накопителя и ОФД (напоминания за 30 и 7 дней), список чеков (приход, возврат, коррекция) со статусами,
   повтор отправки, сверка «оплаты ЮKassa ↔ чеки» по дням, отчёт за период с комиссией поставщика отдельной строкой,
   выгрузка для КУДиР и реестра чеков, бот «Кассир» с выключателями «?»+«Подробнее».
   Чеки берутся из ЕДИНОГО журнала ТЗ v7 vs_receipts (второго учёта нет). Рубли — только здесь, внутри «Финансов».
   API: /api/v7/admin/receipts (api/v7/admin-receipts.php, lib/receipts/VsReceipts.php). Вывод — только textContent (без innerHTML и eval). */
(function () {
  'use strict';
  function plug(VD) {
  if (!VD || !VD.SCREENS || !VD.ui || VD.SCREENS.fin_receipts) return;
  var U = VD.ui, h = U.h, add = U.add, clear = U.clear, svg = U.svg, fmt = U.fmt, status = U.status, tabs = U.tabs,
    tile = U.tile, sw = U.sw, table = U.table, card = U.card, btn = U.btn, field = U.field, input = U.input, select = U.select, pager = U.pager,
    loading = U.loading, dialog = U.dialog;
  function errorBox(box, error, retry) { if (!error || error.code !== 'STALE_RECEIPTS_VIEW') U.errorBox(box, error, retry); }
  var D = document, root = D.querySelector('[data-vd-root]');
  var toast = VD.toast || U.toast || function () {};
  var ROLE = VD.role || '', DEMO = false;
  var API = (root && root.getAttribute('data-receipts-api')) || '/admin2/api/receipts';
  var HELP = (root && root.getAttribute('data-receipts-help')) || (DEMO ? 'help-receipts.html' : '/admin2/help/receipts.html');
  var KEY = 'fin_receipts';
  var CAN = ROLE === 'owner' || ROLE === 'accountant';        // действия: Владелец и Бухгалтер (сервер проверяет сам)
  var OWNER = ROLE === 'owner';                               // поставщик, режим, ключи, главный выключатель бота — только Владелец

  /* ---------- подсказки «?» (окно держится, «Подробнее» → справка раздела) ---------- */
  var HT = {
    rc_section: ['Чеки и касса', 'По закону (54-ФЗ) на каждую оплату картой или СБП покупатель должен получить кассовый чек — на почту или телефон. Выдаёт его не банк, а наша онлайн-касса (облачная, у поставщика). Здесь видно, какой поставщик подключён, все чеки, ошибки, сверка с ЮKassa и отчёты для бухгалтерии.'],
    rc_kassa: ['Касса', 'Онлайн-касса — это аппарат (у нас — облачный, стоит у поставщика), который регистрирует чек в налоговой через оператора фискальных данных (ОФД). Лампочка: зелёная — работает; янтарная — тест или скоро кончается срок накопителя; красная — касса выключена или не отвечает, а оплаты идут.'],
    rc_provider: ['Кто выдаёт чеки', 'Поставщик облачной кассы. Через ЮKassa можно выбрать «Чеки от ЮKassa» (касса ЮKassa) или подключённую к ЮKassa облачную кассу. Сайт в любом случае отправляет данные чека вместе с платежом в ЮKassa — менять код при смене поставщика не нужно. Выбирает Владелец, с кодом из письма.'],
    rc_mode: ['Режим кассы', '«Не подключено» — чеки не отправляются (принимать оплаты так нельзя: сторож поднимет тревогу). «Тест» — чеки уходят в тестовую кассу, в налоговую не попадают. «Работает» — настоящие чеки. Включает только Владелец, кодом из письма.'],
    rc_keys: ['Ключи кассы', 'Поля пустые специально: ключи не показываются никому. Вставляет только Владелец; хранятся зашифрованными; после сохранения видна лишь маска. При работе через ЮKassa отдельные ключи не нужны — используются ключи из «Платёжные системы».'],
    rc_fn: ['Фискальный накопитель (ФН)', 'Чип внутри кассы, в котором хранятся чеки. У него есть срок (у нас — до 36 месяцев). В облачной кассе его меняет поставщик, но дату надо знать: после срока касса перестаёт пробивать чеки. Бот напомнит Владельцу и Бухгалтеру за 30 и за 7 дней.'],
    rc_ofd: ['ОФД', 'Оператор фискальных данных — передаёт чеки из кассы в налоговую и отправляет копию покупателю. Договор с ОФД оплачивается раз в год (у «Чеков от ЮKassa» он обычно уже внутри услуги — уточнить в договоре). Бот напомнит о сроке оплаты за 30 и 7 дней.'],
    rc_tax: ['Что пишется в чеке', 'Система налогообложения — УСН «доходы». НДС — по решению Бухгалтера (сейчас «без НДС»). Способ расчёта — «полный расчёт» для услуг, которые включаются сразу после оплаты (решение 12.10); для пополнения кошелька — «аванс». Предмет расчёта — «услуга». Меняет Бухгалтер или Владелец кодом из письма.'],
    rc_send: ['Куда уходит чек', 'Чек уходит на почту покупателя (бесплатно). У «Чеков от ЮKassa» — только почта, поэтому без почты оплата деньгами не начинается. SMS — только с облачной кассой, платно. Почта и телефон в админке видны только маской.'],
    rc_shop: ['Касса магазина (агентские чеки)', 'Оплаты интернет-магазина идут через банк номинального счёта, поэтому чек пробивает облачная касса напрямую: с признаком «агент» и данными продавца (ИНН, имя, телефон) — так требует 54-ФЗ, когда ВикСейл принимает деньги за чужой товар. Ключи (тестовые и боевые раздельно) и адрес колбэка вставляет только Владелец кодом из письма; хранятся зашифрованными. «Проверить соединение» — запрос к тестовому стенду кассы. Чеки возврата и частичного возврата — тоже здесь, их заказывает бот «Возвраты и споры» через «Кассира».'],
    rc_vat: ['Порог НДС', 'ИП на УСН не платит НДС, пока доход с начала года не больше 20 млн ₽ (с 2026 года). Бот считает приход по чекам нарастающим итогом и предупреждает Владельца и Бухгалтера на 16 и 18 млн ₽ — чтобы вовремя сменить ставку в чеке (решает Бухгалтер).'],
    rc_list: ['Список чеков', 'Каждый чек сайта: приход (оплата), возврат прихода, коррекция. Видно сумму, сколько оплачено ВикКойнами (это скидка — в чек не входит), статус и номер фискального документа (ФД).'],
    rc_status: ['Статусы чека', '«Ждёт отправки» — оплата прошла, чек в очереди. «Отправлен» — касса приняла, ждём номер ФД. «Фискализирован» — чек зарегистрирован в налоговой, покупатель его получил. «Ошибка» — касса не приняла, бот повторит сам. «Нужен человек» — бот повторял сутки и не смог: откройте чек и нажмите «Повторить» или сделайте чек коррекции.'],
    rc_retry: ['Повторить отправку', 'Отправить чек в кассу ещё раз с тем же ключом повтора — второй чек на одну оплату не появится. Если чек опоздал больше чем на сутки — правильнее сделать чек коррекции.'],
    rc_refund: ['Чек возврата', 'При возврате денег покупателю нужен чек «возврат прихода». Обычно его делает бот сам вместе с возвратом. Вручную — только если возврат сделали в кабинете ЮKassa мимо сайта.'],
    rc_corr: ['Чек коррекции', 'Если чек не пробили вовремя или пробили с ошибкой — делают чек коррекции. Сделанный САМИ (до того, как налоговая заметила) освобождает от штрафа. Нужна причина; подтверждается кодом из письма.'],
    rc_recon: ['Сверка', 'Каждое утро бот сравнивает вчерашние оплаты и возвраты в ЮKassa с чеками. Всё совпало — зелёный. Есть оплата без чека или суммы не сходятся — тревога Владельцу и Бухгалтеру (письмо и колокольчик).'],
    rc_report: ['Отчёт за период', 'Сколько чеков и на какую сумму: приход, возвраты, коррекции, итог. Отдельной строкой — комиссия поставщика чеков и оплата ВикКойнами (это не деньги, в доход не входит).'],
    rc_kudir: ['Выгрузка для КУДиР', 'Файл для книги учёта доходов (УСН): по дням — приход по чекам, возвраты и итог. Доход в книге — полная сумма оплаты покупателя (комиссия ЮKassa доход не уменьшает), возвраты уменьшают доход. Дату поступления на счёт Бухгалтер сверяет с выпиской банка и реестром ЮKassa.'],
    rc_fee: ['Комиссия поставщика', 'Сколько берёт поставщик чеков: абонплата в месяц, плата за чек или процент — как в договоре. Показывается отдельной строкой в отчёте. Для УСН «доходы» расходы базу не уменьшают — строка для контроля.'],
    rc_bonus: ['ВикКойны в чеке', 'Часть цены, оплаченная ВикКойнами, — это скидка: в чек и в доход она не входит, в чеке — только деньги покупателя. Если услуга оплачена ВикКойнами целиком, денег нет — чек не нужен.'],
    rc_bot: ['Бот «Кассир»', 'Следит, чтобы на каждую оплату был чек: выдаёт, повторяет при сбое, делает чек возврата, каждое утро сверяет ЮKassa с чеками и напоминает о сроках ФН и ОФД. Деньги не двигает. Сообщает через Бота-диспетчера тревог Владельцу и Бухгалтеру.'],
    rc_b_issue: ['Выдавать чек на каждую оплату', 'Главная работа бота: после каждой успешной оплаты проверяет, что чек ушёл в кассу и получил номер ФД. Выключать нельзя, пока сайт принимает оплаты (закон). Выключение — только Владелец, и сторож сразу поднимет тревогу.'],
    rc_b_retry: ['Повторять при сбое', 'Касса не ответила — бот повторит через 1, 5, 15 минут, через час, 3 часа и дальше раз в 6 часов, всего сутки. Не получилось — статус «Нужен человек» и тревога. Повтор идёт с тем же ключом: двойного чека не будет.'],
    rc_b_refund: ['Чек возврата автоматически', 'Когда покупателю вернули деньги, бот проверяет, что есть чек «возврат прихода», и если нет — делает его сам. Выключили — чеки возврата делает Бухгалтер кнопкой в карточке чека.'],
    rc_b_recon: ['Сверка каждый день', 'В 07:20 по Москве бот берёт из ЮKassa вчерашние оплаты и возвраты и сравнивает с чеками. Расхождение — тревога Владельцу и Бухгалтеру со списком.'],
    rc_b_fn: ['Напоминания о сроках', 'За 30 и за 7 дней до конца срока фискального накопителя и оплаты ОФД — письмо и колокольчик Владельцу и Бухгалтеру. В день окончания — авария.'],
    rc_b_guard: ['Сторож кассы', 'Если оплаты на сайте включены, а касса выключена, не отвечает или чек не получил номер за 2 часа — сразу тревога. Этот сторож не выключается: без чеков принимать оплаты нельзя.']
  };
  Object.keys(HT).forEach(function (k) { if (VD.HINTS && !VD.HINTS[k]) VD.HINTS[k] = HT[k]; });
  function q(k) { var b = U.q(k); b.setAttribute('data-help', HELP); return b; }

  /* ---------- помощники ---------- */
  function rub(kop) { var n = (Number(kop) || 0) / 100; return n.toLocaleString('ru-RU', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' ₽'; }
  var generation = 0, requestSerial = {}, screenBox = null, confirmOwner = null, viewObserver = null, writePending = false;
  function viewActive(g) {
    return g === generation && screenBox && screenBox.isConnected !== false && (!VD.state || VD.state.screen === KEY);
  }
  function staleView() { var e = new Error('Экран уже изменился'); e.code = 'STALE_RECEIPTS_VIEW'; return e; }
  function beginView(box) {
    generation += 1; screenBox = box;
    if (confirmOwner) confirmOwner.abort();
    if (viewObserver) viewObserver.disconnect();
    confirmOwner = typeof AbortController === 'function' ? new AbortController() : null;
    viewObserver = null;
    if (typeof MutationObserver === 'function' && D.body) {
      var owner = confirmOwner, g = generation;
      viewObserver = new MutationObserver(function () {
        if (!viewActive(g)) { if (owner) owner.abort(); if (viewObserver) viewObserver.disconnect(); }
      });
      viewObserver.observe(root || D.body, { childList: true, subtree: true });
    }
  }
  function rget(a, p) {
    var g = generation, serial = requestSerial[a] = (requestSerial[a] || 0) + 1;
    return U.req(API + '?action=' + encodeURIComponent(a) + (p ? '&' + U.qs(p) : '')).then(function (value) {
      if (!viewActive(g) || requestSerial[a] !== serial) throw staleView();
      return value;
    }, function (error) {
      if (!viewActive(g) || requestSerial[a] !== serial) throw staleView();
      throw error;
    });
  }
  function rpost(a, b) {
    if (writePending) return Promise.reject(new Error('Дождитесь результата предыдущего действия'));
    var g = generation, owner = confirmOwner, confirmations = 0, payload = JSON.parse(JSON.stringify(b || {}));
    if (!viewActive(g)) return Promise.reject(staleView());
    writePending = true;
    function submit() {
      if (!viewActive(g)) return Promise.reject(staleView());
      return U.req(API + '?action=' + encodeURIComponent(a), { method: 'POST', body: payload }).catch(function (e) {
        if (!viewActive(g)) throw staleView();
        if (e.code !== 'CONFIRM_REQUIRED' || !U.codeDialog || confirmations >= 1) throw e;
        confirmations += 1;
        return new Promise(function (ok, no) {
          U.codeDialog('confirm', function () { submit().then(ok, no); }, function () { no(staleView()); }, owner ? owner.signal : undefined);
        });
      });
    }
    return submit().then(function (value) {
      if (!viewActive(g)) throw staleView();
      return value;
    }).finally(function () { writePending = false; });
  }
  function fail(e) { if (e && e.code === 'STALE_RECEIPTS_VIEW') return; toast(e && e.message ? e.message : 'Не получилось. Попробуйте ещё раз'); }
  var ST = { wait: ['wait', 'ждёт отправки'], sent: ['wait', 'отправлен, ждёт ФД'], fiscal: ['on', 'фискализирован'], error: ['bad', 'ошибка — бот повторит'], stop: ['broken', 'нужен человек'], none: ['off', 'чек не нужен'] };
  function stOf(s) { var v = ST[s] || ['off', s || '—']; return status(v[0], v[1]); }
  var LAMP = { on: ['on', 'работает'], wait: ['wait', 'ожидает'], test: ['wait', 'тест'], off: ['off', 'выключено'], bad: ['bad', 'ошибка'], broken: ['broken', 'сломано — мигает'] };
  function lamp(k, t) { var v = LAMP[k] || ['off', '—']; return status(v[0], t || v[1]); }
  function swRow(t, sub, on, fn, opt, qk) {
    return h('div.vd-swrow', null, [h('div.vd-swrow__t', null, [h('span', null, [t, qk ? q(qk) : null]), sub ? h('small', { text: sub }) : null]), sw(on, t, fn, opt)]);
  }
  function csvCell(v) { v = v == null ? '' : String(v); if (/^[=+\-@\t\r]/.test(v)) v = "'" + v; return '"' + v.replace(/"/g, '""') + '"'; }
  function exportCsv(name, head, rows, action, params) {
    if (!DEMO && action) { location.href = API + '?action=' + encodeURIComponent(action) + '&' + U.qs(params || {}); return; }   // сайт: файл отдаёт сервер (журнал выгрузок)
    var lines = [head.map(csvCell).join(';')].concat(rows.map(function (r) { return r.map(csvCell).join(';'); }));
    var blob = new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    var a = h('a', { href: URL.createObjectURL(blob), download: name + '.csv' }); D.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    toast('Файл «' + name + '.csv» сохранён');
  }
  function printNow() { D.body.classList.add('vdrc-printing'); setTimeout(function () { window.print(); D.body.classList.remove('vdrc-printing'); }, 50); }
  function sendMail(title, lines) {
    if (typeof window.vsSendMail === 'function') {
      try { var pr = window.vsSendMail({ title: title, subject: 'ВикСейл: ' + title, text: lines.join('\n'), context: 'Финансы → Чеки и касса', ref: { section: KEY, title: title },
        files: [{ name: title, fmt: 'pdf', ref: { section: KEY, title: title } }, { name: title, fmt: 'txt', ref: { section: KEY, title: title } }] }); if (pr && pr.catch) pr.catch(function () { /* отменено */ }); } catch (e) { fail(e); }
      return;
    }
    toast('Отправка на почту подключится вместе с модулем «Документы». Пока — «Печать / PDF».');
  }
  function note(lvl, text, act) { return h('div.vd-note' + (lvl === 'bad' ? '.vd-note--bad' : lvl === 'ok' ? '.vd-note--ok' : '.vd-note--info'), { role: lvl === 'bad' ? 'alert' : 'status' }, [h('span', { style: 'flex:1;min-width:200px', text: text }), act || null]); }
  function kv(pairs) { var dl = h('dl.vd-kv'); pairs.forEach(function (p) { if (!p) return; dl.appendChild(h('dt', { text: p[0] })); dl.appendChild(h('dd', null, [p[1] == null || p[1] === '' ? '—' : p[1]])); }); return dl; }
  function iso(d) { var z = function (n) { return (n < 10 ? '0' : '') + n; }; return d.getFullYear() + '-' + z(d.getMonth() + 1) + '-' + z(d.getDate()); }
  function ru(isoD) { var m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(String(isoD || '')); return m ? m[3] + '.' + m[2] + '.' + m[1] : String(isoD || '—'); }

  /* ---------- экран ---------- */
  var TAB = 'sum', F = { kind: 'all', status: 'all', period: '30', q: '', page: 1 }, RF = { from: '', to: '' }, CNT = {};
  function go(o) { o = o || {}; if (o.tab) TAB = o.tab; VD.go(KEY, o); }

  VD.SCREENS.fin_receipts = function (box, opt) {
    beginView(box);
    opt = opt || {};
    if (opt.tab) TAB = opt.tab;
    if (opt.status) { F.status = opt.status; F.page = 1; }
    var head = h('div.vd-row.vdrc-mb', null, [q('rc_section'), h('span.vd-mute', { text: 'Финансы → Бухгалтерия → Касса и чеки: кто выдаёт чеки, все чеки, сверка, отчёты для бухгалтерии' }), h('span', { style: 'flex:1' }),
      VD.can && VD.item && VD.item('paysys') ? btn('Платёжные системы', function () { VD.go('paysys'); }, '.vd-btn--sm.vd-btn--ghost', 'shield') : null]);
    add(box, [head]);
    if (!CAN) box.appendChild(note('info', 'Раздел Владельца и Бухгалтера. В режиме наладки Администратор может только смотреть: кнопки изменений скрыты, сервер их не выполнит.'));
    if (opt.rec) { recordPage(box, opt.rec); return; }
    var body = h('div');
    add(box, [tabs([['sum', 'Обзор', CNT.alerts], ['list', 'Чеки', CNT.errors], ['recon', 'Сверка', CNT.recon], ['report', 'Отчёт и выгрузка'], ['kassa', 'Касса и подключение', CNT.kassa], ['bot', 'Бот «Кассир»']], TAB, function (t) { go({ tab: t }); }, 'Вкладки раздела «Чеки и касса»'), body]);
    draw(body);
  };
  function draw(b) {
    clear(b);
    ({ sum: drawSum, list: drawList, recon: drawRecon, report: drawReport, kassa: drawKassa, bot: drawBot }[TAB] || drawSum)(b);
  }


  /* ===== Живые цифры «Кассира», лента событий и «Прогнать день» (v2, 19.10) ===== */
  var SRC_T = { board: 'Доска', shop: 'Магазин', travel: 'Путешествия' }, TYPE_T = { paid: 'оплата', refund: 'возврат', partial_refund: 'частичный возврат', cancel: 'отмена' };
  var EV_ST = { new: ['wait', 'в очереди'], done: ['on', 'чек выдан'], skip: ['off', 'чек не нужен'], error: ['bad', 'ошибка'] };
  function liveCard() {
    var nums = h('div.vd-tiles.vdrc-live'), feed = h('ul.vd-list.vdrc-feed'), runBox = h('div');
    function load() {
      rget('live').then(function (j) {
        clear(nums); clear(feed);
        add(nums, [tile('Чеков сегодня', fmt(j.today || 0), 'зарегистрировано', { ic: 'doc' }), tile('В очереди', fmt(j.queue || 0), 'ждут кассу', { ic: 'clock', tone: j.queue ? 'wait' : 'ok' }),
          tile('Ошибок', fmt(j.errors || 0), 'за 30 дней', { ic: 'flag', tone: j.errors ? 'bad' : 'ok' }), tile('Без чека > 1 ч', fmt(j.nocheck_1h || 0), j.nocheck_1h ? 'тревога ушла' : 'всё в срок', { ic: 'bell', tone: j.nocheck_1h ? 'bad' : 'ok' })]);
        (j.feed || []).forEach(function (e) {
          var st = EV_ST[e.state] || ['off', e.state];
          feed.appendChild(h('li', null, [h('span.vd-mono.vd-mute', { text: e.at + ' ' }), h('span.vd-sp', null, [h('b', { text: (SRC_T[e.src] || e.src) + ': ' + (TYPE_T[e.type] || e.type) }), h('span', { text: e.amount_kop ? ' · ' + rub(e.amount_kop) : '' }), e.err ? h('small.vd-mute', { text: ' · ' + e.err }) : null]),
            status(st[0], st[1]), e.rec ? btn('Чек № ' + e.rec, function () { go({ tab: 'list', rec: e.rec }); }, '.vd-btn--sm', 'ext') : null]));
        });
        if (!(j.feed || []).length) feed.appendChild(h('li', null, h('span.vd-mute', { text: 'Событий пока нет — платёжные боты пришлют их при первой оплате.' })));
      }).catch(function (e) { errorBox(nums, e, load); });
    }
    load();
    var runBtn = CAN ? btn('Прогнать день', function () { runDay(runBox, load); }, '.vd-btn--sm.vd-btn--main', 'play') : null;
    return card('«Кассир» сейчас: один исполнитель чеков для доски, магазина и Путешествий', [nums,
      h('div.vd-row', { style: 'gap:8px;flex-wrap:wrap;align-items:center;margin:6px 0 10px' }, [runBtn, h('span.vd-help', { text: DEMO ? 'Демо: оплата → чек, возврат → чек возврата, агентский чек магазина, сбой кассы → повтор → тревога.' : 'Только в тестовом режиме: проверка всей цепочки по текущим настройкам, без записи и без запросов к кассе.' })]),
      runBox, h('h3.vdrc-h3', { text: 'Лента событий' }), feed], { q: 'rc_bot' });
  }
  function runDay(box, after) {
    var runGeneration = generation;
    clear(box); var list = h('ol.vdrc-run'); box.appendChild(list);
    rpost('simulate_day', {}).then(function (j) {
      var i = 0;
      (function next() {
        if (!viewActive(runGeneration)) return;
        var st = (j.steps || [])[i++]; if (!st) { box.appendChild(note(j.ok ? 'ok' : 'bad', j.ok ? 'Настройки цепочки проверены. Чеки не выпускались, запросы к кассе и уведомления не отправлялись.' : 'Цепочка не готова — смотрите строки с «нет».')); if (after) after(); return; }
        list.appendChild(h('li', null, [status(st.ok ? (st.warn ? 'wait' : 'on') : 'bad', st.ok ? (st.warn ? 'внимание' : 'да') : 'нет'), h('span', { text: ' ' + st.t + (st.x ? ' — ' + st.x : '') })]));
        setTimeout(next, DEMO ? 420 : 0);
      })();
    }).catch(function (e) { errorBox(box, e); });
  }

  /* ===== Обзор ===== */
  function drawSum(b) {
    loading(b);
    rget('summary').then(function (s) {
      clear(b);
      CNT.alerts = (s.alerts || []).filter(function (a) { return a.lvl === 'bad'; }).length; CNT.errors = (s.today || {}).errors || 0; CNT.recon = s.recon && !s.recon.ok ? 1 : 0;
      (s.alerts || []).forEach(function (a) {
        b.appendChild(note(a.lvl, a.text, a.go ? btn(a.btn || 'Открыть', function () { go(a.go); }, '.vd-btn--sm' + (a.lvl === 'bad' ? '.vd-btn--main' : ''), 'ext') : null));
      });
      var k = s.kassa || {}, t = s.today || {}, r = s.recon || {}, fn = k.fn || {}, bot = s.bot || {};
      var tiles = h('div.vd-tiles');
      add(tiles, [
        tile('Касса', k.mode_t || '—', k.provider_t || 'поставщик не выбран', { ic: 'card', tone: k.lamp === 'on' ? 'ok' : k.lamp === 'bad' || k.lamp === 'broken' ? 'bad' : 'wait', go: function () { go({ tab: 'kassa' }); } }),
        tile('Чеков сегодня', fmt(t.receipts || 0), rub(t.sum_kop), { ic: 'doc', go: function () { F.period = '1'; F.status = 'all'; F.kind = 'all'; go({ tab: 'list' }); } }),
        tile('Возвраты сегодня', fmt(t.refunds || 0), rub(t.refunds_kop), { ic: 'back', go: function () { F.period = '1'; F.kind = 'refund'; F.status = 'all'; go({ tab: 'list' }); } }),
        tile('Ошибки', fmt(t.errors || 0), (t.stop ? fmt(t.stop) + ' ждут человека' : 'бот повторяет сам'), { ic: 'flag', tone: t.stop ? 'bad' : t.errors ? 'wait' : 'ok', badge: t.stop || 0, go: function () { F.status = 'problem'; F.period = '30'; F.kind = 'all'; go({ tab: 'list' }); } }),
        tile('Ждут номер ФД', fmt(t.waiting || 0), 'отправлены в кассу', { ic: 'clock', tone: (t.waiting_old || 0) ? 'wait' : null, go: function () { F.status = 'sent'; F.period = '1'; F.kind = 'all'; go({ tab: 'list' }); } }),
        tile('Сверка за ' + (r.day_t || 'вчера'), r.ok ? 'совпало' : (r.ok === false ? 'расхождение' : 'ещё не было'), r.ok === false ? fmt(r.diff_cnt || 0) + ' шт · ' + rub(r.diff_kop) : (r.at ? 'в ' + r.at : ''), { ic: 'scale', tone: r.ok ? 'ok' : r.ok === false ? 'bad' : 'wait', go: function () { go({ tab: 'recon' }); } }),
        tile('Срок ФН', fn.days_left != null ? fmt(fn.days_left) + ' дн.' : (fn.managed ? 'у поставщика' : 'не указан'), fn.until_t ? 'до ' + fn.until_t + (fn.owner === 'provider' ? ' (у поставщика)' : '') : (fn.managed ? 'следит касса поставщика' : 'впишите дату'), { ic: 'key', tone: fn.days_left == null ? (fn.managed ? 'ok' : 'wait') : fn.days_left <= 7 ? 'bad' : fn.days_left <= 30 ? 'wait' : 'ok', go: function () { go({ tab: 'kassa' }); } }),
        s.vat ? tile('Доход с начала года', rub(s.vat.ytd_kop), 'порог НДС ' + rub(s.vat.limit_kop) + ' · ' + (s.vat.pct || 0) + ' %', { ic: 'chart', tone: s.vat.pct >= 90 ? 'bad' : s.vat.pct >= 80 ? 'wait' : 'ok', go: function () { go({ tab: 'report' }); } }) : null,
        tile('Бот «Кассир»', (LAMP[bot.lamp] || ['', '—'])[1], bot.last_t ? 'был ' + bot.last_t : '', { ic: 'bot', tone: bot.lamp === 'on' ? 'ok' : bot.lamp === 'bad' || bot.lamp === 'broken' ? 'bad' : 'wait', go: function () { go({ tab: 'bot' }); } })
      ]);
      b.appendChild(tiles);
      b.appendChild(liveCard());
      var steps = h('ol.vdrc-steps');
      [['Покупатель платит', 'картой или СБП через ЮKassa; часть можно оплатить ВикКойнами — это скидка, в чек не входит.'],
        ['Сайт передаёт данные чека', 'вместе с платежом: что куплено, сумма, «полный расчёт», «услуга», «без НДС», почта покупателя.'],
        ['Касса поставщика пробивает чек', 'и через ОФД отправляет его в налоговую и покупателю на почту. Банк чек не выдаёт.'],
        ['Бот «Кассир» проверяет', 'что чек получил номер (ФД); при сбое повторяет; при возврате — чек возврата; утром — сверка с ЮKassa.']].forEach(function (x, i) {
        steps.appendChild(h('li', null, [h('b', { text: (i + 1) + '. ' + x[0] }), h('span', { text: ' — ' + x[1] })]));
      });
      add(b, [h('div.vd-grid2.vdrc-mb', null, [
        card('Как выдаётся чек', [steps], { q: 'rc_section' }),
        card('Касса сейчас', [kv([
          ['Кто выдаёт чеки', k.provider_t || 'не выбран'], ['Режим', lamp(k.lamp, k.mode_t)], ['Оплаты на сайте', k.pay_live ? 'принимаются (боевой режим ЮKassa)' : 'не принимаются / тест'],
          ['Фискальный накопитель', fn.until_t ? 'до ' + fn.until_t + (fn.days_left != null ? ' (осталось ' + fn.days_left + ' дн.)' : '') : 'дата не указана'],
          ['ОФД', k.ofd_t || '—'], ['Отправка чека', k.send_t || 'на почту покупателя']]),
          h('div.vd-row', { style: 'margin-top:10px' }, [btn('Касса и подключение', function () { go({ tab: 'kassa' }); }, '.vd-btn--sm', 'gear')])], { q: 'rc_kassa' })])]);
    }).catch(function (e) { errorBox(b, e, function () { draw(b); }); });
  }

  /* ===== Список чеков ===== */
  function drawList(b) {
    var per = select([['1', 'Сегодня'], ['7', '7 дней'], ['30', '30 дней'], ['90', '90 дней'], ['month', 'Этот месяц'], ['prev', 'Прошлый месяц'], ['365', 'Год']], F.period, { 'aria-label': 'Период' });
    var kind = select([['all', 'Все виды'], ['sale', 'Приход'], ['advance', 'Приход — аванс (кошелёк)'], ['refund', 'Возврат прихода'], ['correction', 'Коррекция']], F.kind, { 'aria-label': 'Вид чека' });
    var st = select([['all', 'Все статусы'], ['fiscal', 'Фискализирован'], ['sent', 'Отправлен, ждёт ФД'], ['wait', 'Ждёт отправки'], ['problem', 'Ошибка или нужен человек'], ['stop', 'Нужен человек'], ['none', 'Чек не нужен (только ВикКойны)']], F.status, { 'aria-label': 'Статус' });
    var qi = input(F.q, { placeholder: '№ чека, платежа ЮKassa или заказа', 'aria-label': 'Поиск', maxlength: '60' });
    var res = h('div');
    function apply() { F.period = per.value; F.kind = kind.value; F.status = st.value; F.q = qi.value.trim(); F.page = 1; load(); }
    qi.addEventListener('keydown', function (e) { if (e.key === 'Enter') apply(); });
    [per, kind, st].forEach(function (s) { s.addEventListener('change', apply); });
    add(b, [card('Чеки', [h('div.vd-filters.vdrc-filters', null, [per, kind, st, qi, btn('Найти', apply, '.vd-btn--sm.vd-btn--main', 'search'),
      CAN ? btn('Повторить все ошибки', function () {
        rpost('retry_all', {}).then(function (r) { toast('В очередь на повтор: ' + fmt(r.queued || 0)); load(); }).catch(fail);
      }, '.vd-btn--sm', 'refresh') : null,
      btn('Реестр чеков (CSV)', function () { exportReg(); }, '.vd-btn--sm', 'upload')]), res], { q: 'rc_list' })]);
    var last = [];
    function exportReg() {
      exportCsv('Реестр_чеков', ['Дата и время (МСК)', '№ чека', 'Вид', 'Что оплачено', 'Сумма, ₽', 'ВикКойнами (скидка), ₽', 'Статус', 'ФД', 'ФП', 'Платёж ЮKassa', 'Заказ'],
        last.map(function (r) { return [r.at, r.id, r.kind_t, r.title, ((r.amount_kop || 0) / 100).toFixed(2).replace('.', ','), ((r.bonus_kop || 0) / 100).toFixed(2).replace('.', ','), (ST[r.status] || ['', r.status])[1], r.fd || '', r.fp || '', r.payment || '', r.order || '']; }),
        'export_registry', { period: F.period, kind: F.kind, status: F.status, q: F.q });
    }
    function load() {
      loading(res);
      rget('list', { period: F.period, kind: F.kind, status: F.status, q: F.q, page: F.page }).then(function (j) {
        clear(res); last = j.items || [];
        add(res, [table([
          { t: 'Когда', k: 'at', cls: 'vd-mono' }, { t: '№', f: function (r) { return '№ ' + r.id; }, cls: 'vd-mono' },
          { t: 'Вид', k: 'kind_t' }, { t: 'Что оплачено', f: function (r) { return h('span', null, [r.title || '—', r.who ? h('small.vd-mute', { text: ' · ' + r.who }) : null]); } },
          { t: 'Сумма', f: function (r) { return h('span.vd-num', { text: (r.kind === 'refund' ? '− ' : '') + rub(r.amount_kop) }); } },
          { t: 'ВикКойнами', f: function (r) { return r.bonus_kop ? h('span.vd-num.vd-mute', { text: rub(r.bonus_kop) }) : '—'; } },
          { t: 'Статус', f: function (r) { return h('span', null, [stOf(r.status), r.tries > 1 ? h('small.vd-mute', { text: ' попыток: ' + r.tries }) : null]); } },
          { t: 'ФД', f: function (r) { return r.fd || '—'; }, cls: 'vd-mono' },
          { t: '', f: function (r) { return btn('Открыть', function () { go({ tab: 'list', rec: r.id }); }, '.vd-btn--sm', 'ext'); } }
        ], last, { min: 860, empty: 'Чеков с такими условиями нет.' }),
        h('p.vd-help', { text: 'Итого на странице и за период: приход ' + rub((j.sums || {}).sale_kop) + ', возвраты ' + rub((j.sums || {}).refund_kop) + ', ВикКойнами (скидка, не в чеке) ' + rub((j.sums || {}).bonus_kop) + '. Всего чеков: ' + fmt(j.total || 0) + '.' }),
        pager(j.page || 1, j.pages || 1, function (p) { F.page = p; load(); })]);
      }).catch(function (e) { errorBox(res, e, load); });
    }
    load();
  }

  /* ===== Карточка чека ===== */
  function recordPage(box, id) {
    var wrap = h('div.vdrc-print'); box.appendChild(wrap); loading(wrap);
    rget('view', { id: id }).then(function (r) {
      clear(wrap);
      var lines = ['Чек № ' + r.id + ' — ' + r.kind_t, 'Статус: ' + (ST[r.status] || ['', r.status])[1]];
      (r.facts || []).forEach(function (f) { lines.push(f[0] + ': ' + f[1]); });
      var head = h('div.vd-row.vdrc-head', null, [btn('← К списку', function () { go({ tab: 'list' }); }, '.vd-btn--sm.vd-btn--ghost.vdrc-noprint'),
        h('h1', { text: 'Чек № ' + r.id + ' · ' + r.kind_t }), stOf(r.status), q('rc_status'), h('span', { style: 'flex:1' }),
        h('span.vd-row.vdrc-noprint', null, [btn('Печать', printNow, '.vd-btn--sm', 'doc'), btn('PDF', function () { toast('В окне печати выберите «Сохранить как PDF»'); printNow(); }, '.vd-btn--sm', 'doc'),
          btn('На почту', function () { sendMail('Чек № ' + r.id, lines); }, '.vd-btn--sm', 'mail')])]);
      var items = table([{ t: 'Позиция', k: 'name' }, { t: 'Кол-во', k: 'qty' }, { t: 'Цена', f: function (x) { return rub(x.price_kop); } }, { t: 'Сумма', f: function (x) { return rub(x.sum_kop); } },
        { t: 'НДС', k: 'vat_t' }, { t: 'Способ расчёта', k: 'mode_t' }, { t: 'Предмет', k: 'subject_t' }], r.items || [], { min: 720, empty: 'Позиции не переданы.' });
      var fis = r.fiscal ? kv([['Фискальный документ (ФД)', r.fiscal.fd], ['Фискальный признак (ФП)', r.fiscal.fp], ['Накопитель (ФН)', r.fiscal.fn], ['Зарегистрирован', r.fiscal.at], ['Касса / поставщик', r.fiscal.provider_t]])
        : h('p.vd-mute', { text: r.status === 'none' ? 'Денег в оплате нет (всё оплачено ВикКойнами) — чек не нужен.' : 'Номера фискального документа ещё нет — чек не зарегистрирован в налоговой.' });
      var hist = table([{ t: 'Когда', k: 'at', cls: 'vd-mono' }, { t: 'Что', k: 't' }, { t: 'Итог', f: function (x) { return x.st ? status(x.st[0], x.st[1]) : '—'; } }], r.history || [], { empty: 'Событий нет.' });
      var links = h('ul.vd-list');
      (r.links || []).forEach(function (l) { links.appendChild(h('li', null, [h('span.vd-sp', null, [h('span', { text: l.t }), l.sub ? h('br') : null, l.sub ? h('small.vd-mute', { text: l.sub }) : null]),
        l.rec ? btn('Открыть', function () { go({ tab: 'list', rec: l.rec }); }, '.vd-btn--sm.vdrc-noprint', 'ext') : (l.screen && VD.item && VD.item(l.screen) && VD.can(VD.item(l.screen).roles, l.screen) ? btn('Открыть', function () { VD.go(l.screen, l.opt || {}); }, '.vd-btn--sm.vdrc-noprint', 'ext') : null)])); });
      if (!(r.links || []).length) links.appendChild(h('li', null, h('span.vd-mute', { text: 'Связанных чеков нет.' })));
      var acts = h('div.vd-row.vdrc-noprint'), A = r.actions || [];
      if (!CAN) acts.appendChild(h('span.vd-help', { text: 'Действия — у Владельца и Бухгалтера. Вы можете смотреть и печатать.' }));
      else {
        if (A.indexOf('retry') > -1) acts.appendChild(h('span.vd-row', null, [btn('Повторить отправку', function () {
          rpost('retry', { id: r.id }).then(function (x) { toast(x.msg || 'Чек отправлен в кассу повторно'); go({ tab: 'list', rec: r.id }); }).catch(fail); }, '.vd-btn--sm.vd-btn--main', 'refresh'), q('rc_retry')]));
        if (A.indexOf('refund') > -1) acts.appendChild(h('span.vd-row', null, [btn('Чек возврата', function () { refundDialog(r); }, '.vd-btn--sm', 'back'), q('rc_refund')]));
        if (A.indexOf('correction') > -1) acts.appendChild(h('span.vd-row', null, [btn('Чек коррекции', function () { corrDialog(r); }, '.vd-btn--sm', 'pen'), q('rc_corr')]));
        if (A.indexOf('resend') > -1) acts.appendChild(btn('Копию покупателю', function () {
          rpost('resend', { id: r.id }).then(function (x) { toast('Копия чека отправлена: ' + (x.to || 'на почту покупателя')); }).catch(fail); }, '.vd-btn--sm', 'mail'));
        if (!A.length) acts.appendChild(h('span.vd-help', { text: 'С этим чеком всё в порядке — действий не нужно.' }));
      }
      add(wrap, [head, r.alert ? note(r.alert[0], r.alert[1]) : null,
        h('div.vd-grid2.vdrc-mb', null, [card('Что за чек', [kv(r.facts || [])]), card('Регистрация в налоговой', [fis], { q: 'rc_fn' })]),
        card('Позиции чека', [items, r.bonus_kop ? h('p.vd-help', null, ['Оплачено ВикКойнами: ' + rub(r.bonus_kop) + ' — это скидка, в чек и в доход не входит. ', q('rc_bonus')]) : null]),
        h('div.vd-grid2.vdrc-mb', { style: 'margin-top:14px' }, [card('История', [hist]), card('Связи', [links])]),
        card('Действия', [acts, h('p.vd-help', { text: 'Каждое действие записывается в «Журнал финансовых действий» и журнал Владельца. Чек возврата и коррекции — с кодом из письма.' })])]);
      D.title = 'Чек № ' + r.id + ' — ВикСейл Admin';
    }).catch(function (e) { errorBox(wrap, e, function () { go({ tab: 'list', rec: id }); }); });
  }
  function refundDialog(r) {
    var sum = input(((r.refund_left_kop != null ? r.refund_left_kop : r.amount_kop) / 100).toFixed(2), { inputmode: 'decimal', 'aria-label': 'Сумма возврата, ₽', maxlength: '12' });
    var why = h('textarea.vd-ta', { rows: '3', maxlength: '300', 'aria-label': 'Почему чек делается вручную', style: 'font-family:inherit;min-height:70px' });
    var rfid = input('', { maxlength: '64', placeholder: 'например 2e3f…-0015-5000-…', 'aria-label': 'Номер возврата в ЮKassa' });
    dialog('Чек возврата прихода', h('div.vd-stack', null, [
      h('p', { text: 'Только если деньги уже вернули покупателю (например, в кабинете ЮKassa мимо сайта), а чека возврата нет. Сам возврат денег здесь не делается.' }),
      field('Сумма возврата, ₽', sum, 'Не больше суммы чека прихода' + (r.refund_left_kop != null ? ' (можно ещё ' + rub(r.refund_left_kop) + ')' : '')),
      field('Номер возврата в ЮKassa', rfid, 'Если возврат делали в кабинете ЮKassa — вставьте его номер: тогда второй чек на этот возврат сделать нельзя.'),
      field('Причина', why, 'Обязательно. Попадёт в журнал.')]),
      [{ t: 'Отмена' }, { t: 'Пробить чек возврата', main: true, fn: function (close) {
        var kop = Math.round(parseFloat(String(sum.value).replace(',', '.').replace(/\s/g, '')) * 100);
        if (!(kop > 0)) { toast('Укажите сумму'); return false; }
        if (why.value.trim().length < 5) { toast('Напишите причину'); return false; }
        rpost('refund_receipt', { id: r.id, amount_kop: kop, reason: why.value.trim().slice(0, 300), yk_refund_id: rfid.value.trim().slice(0, 64) }).then(function (x) { toast('Чек возврата № ' + (x.id || '') + ' отправлен в кассу'); close(); go({ tab: 'list', rec: r.id }); }).catch(fail);
        return false; } }]);
  }
  function corrDialog(r) {
    var type = select([['income', 'Коррекция прихода (чек не пробит / пробит на меньшую сумму)'], ['refund', 'Коррекция возврата прихода']], 'income', { 'aria-label': 'Вид коррекции' });
    var base = select([['self', 'Самостоятельно (сами нашли ошибку)'], ['order', 'По предписанию налоговой']], 'self', { 'aria-label': 'Основание' });
    var why = h('textarea.vd-ta', { rows: '3', maxlength: '300', 'aria-label': 'Что исправляем', style: 'font-family:inherit;min-height:70px' });
    var docn = input('', { maxlength: '40', placeholder: 'например: служебная записка № 3 от 18.10.2026', 'aria-label': 'Документ-основание' });
    dialog('Чек коррекции', h('div.vd-stack', null, [
      h('p', { text: 'Чек коррекции делают, когда чек не пробили вовремя или пробили с ошибкой. Если сделать его САМИМ до того, как налоговая заметила, — штрафа нет (примечание к ст. 14.5 КоАП). Сумма — та, что должна была быть в чеке: ' + rub(r.amount_kop) + '.' }),
      field('Вид', type), field('Основание', base), field('Документ-основание (номер и дата)', docn), field('Что исправляем', why, 'Обязательно: дата расчёта, что пошло не так.'),
      h('p.vd-help', { text: 'Через ЮKassa чек коррекции может быть недоступен — тогда сайт запишет задачу, а Бухгалтер пробьёт коррекцию в кабинете кассы и впишет сюда номер ФД.' })]),
      [{ t: 'Отмена' }, { t: 'Сделать чек коррекции', main: true, fn: function (close) {
        if (why.value.trim().length < 10) { toast('Опишите, что исправляем (от 10 символов)'); return false; }
        rpost('correction', { id: r.id, type: type.value, base: base.value, doc: docn.value.trim().slice(0, 40), reason: why.value.trim().slice(0, 300) }).then(function (x) {
          toast(x.manual ? 'Задача записана: пробейте коррекцию в кабинете кассы и впишите номер ФД' : 'Чек коррекции № ' + (x.id || '') + ' отправлен в кассу'); close(); go({ tab: 'list', rec: r.id }); }).catch(fail);
        return false; } }]);
  }

  /* ===== Сверка ===== */
  function drawRecon(b) {
    var per = select([['7', '7 дней'], ['30', '30 дней'], ['90', '90 дней']], '7', { 'aria-label': 'Период сверки' });
    var res = h('div');
    add(b, [card('Сверка «оплаты ЮKassa ↔ чеки»', [h('div.vd-filters.vdrc-filters', null, [per,
      CAN ? btn('Сверить сейчас', function () { rpost('recon_run', {}).then(function (r) { toast(r.ok ? 'Сверка за ' + (r.day_t || 'вчера') + ': всё совпало' : 'Сверка за ' + (r.day_t || 'вчера') + ': есть расхождения — смотрите таблицу'); load(); }).catch(fail); }, '.vd-btn--sm.vd-btn--main', 'scale') : null,
      btn('Выгрузить (CSV)', function () { exportCsv('Сверка_ЮKassa_и_чеков', ['День', 'Оплат в ЮKassa', 'Сумма оплат, ₽', 'Чеков прихода', 'Сумма чеков, ₽', 'Возвратов', 'Сумма возвратов, ₽', 'Чеков возврата', 'Сумма чеков возврата, ₽', 'Расхождений', 'Итог'],
        last.map(function (d) { return [d.day_t, d.pay_cnt, (d.pay_kop / 100).toFixed(2).replace('.', ','), d.rc_cnt, (d.rc_kop / 100).toFixed(2).replace('.', ','), d.ref_cnt, (d.ref_kop / 100).toFixed(2).replace('.', ','), d.rref_cnt, (d.rref_kop / 100).toFixed(2).replace('.', ','), d.diff_cnt, d.ok ? 'совпало' : 'расхождение']; }), 'export_recon', { period: per.value }); }, '.vd-btn--sm', 'upload')]),
      h('p.vd-help', { text: 'Бот «Кассир» сверяет каждый день в 07:20 по Москве четыре стороны: оплаты и возвраты банка (ЮKassa; для магазина — банк номинального счёта) ↔ чеки ↔ заказы сайта ↔ сумма для КУДиР. Расхождение — тревога Владельцу и Бухгалтеру.' }), res], { q: 'rc_recon' })]);
    var last = [];
    per.addEventListener('change', load);
    function load() {
      loading(res);
      rget('recon', { period: per.value }).then(function (j) {
        clear(res); last = j.days || [];
        add(res, [table([
          { t: 'День', k: 'day_t', cls: 'vd-mono' },
          { t: 'Оплаты ЮKassa', f: function (d) { return fmt(d.pay_cnt) + ' · ' + rub(d.pay_kop); } },
          { t: 'Чеки прихода', f: function (d) { return fmt(d.rc_cnt) + ' · ' + rub(d.rc_kop); } },
          { t: 'Возвраты', f: function (d) { return fmt(d.ref_cnt) + ' · ' + rub(d.ref_kop); } },
          { t: 'Чеки возврата', f: function (d) { return fmt(d.rref_cnt) + ' · ' + rub(d.rref_kop); } },
          { t: 'Заказы сайта', f: function (d) { return d.ord_cnt == null ? '—' : fmt(d.ord_cnt) + ' · ' + rub(d.ord_kop); } },
          { t: 'В КУДиР', f: function (d) { return d.kudir_kop == null ? '—' : rub(d.kudir_kop); } },
          { t: 'Итог', f: function (d) { return d.ok ? status('on', 'совпало') : status('bad', 'расхождений: ' + d.diff_cnt); } },
          { t: '', f: function (d) { return d.ok ? null : btn('Подробно', function () { dayDialog(d); }, '.vd-btn--sm', 'search'); } }
        ], last, { min: 1040, empty: 'Сверок ещё не было. Первая — завтра в 07:20 или кнопкой «Сверить сейчас».' }), j.last_t ? h('p.vd-help', { text: 'Последняя сверка: ' + j.last_t }) : null]);
      }).catch(function (e) { errorBox(res, e, load); });
    }
    load();
  }
  function dayDialog(d) {
    var box = h('div.vd-stack'); loading(box);
    var close = dialog('Расхождения за ' + d.day_t, box, [{ t: 'Закрыть' }]);
    rget('recon_day', { day: d.day }).then(function (j) {
      clear(box);
      add(box, [table([{ t: 'Что не так', k: 't' }, { t: 'Платёж ЮKassa', k: 'payment', cls: 'vd-mono' }, { t: 'Сумма', f: function (x) { return rub(x.amount_kop); } },
        { t: '', f: function (x) { return x.rec ? btn('Чек № ' + x.rec, function () { close(); go({ tab: 'list', rec: x.rec }); }, '.vd-btn--sm', 'ext') : (CAN && x.fix ? btn('Выдать чек', function () {
          rpost('recon_fix', { day: d.day, payment: x.payment }).then(function (r) { toast('Чек поставлен в очередь: № ' + (r.id || '')); close(); }).catch(fail); }, '.vd-btn--sm.vd-btn--main', 'refresh') : null); } }], j.diffs || [], { min: 560, empty: 'Расхождений нет.' }),
        h('p.vd-help', { text: 'Чек, выданный позже дня оплаты, по закону лучше оформить чеком коррекции — кнопка в карточке чека.' })]);
    }).catch(function (e) { errorBox(box, e); });
  }

  /* ===== Отчёт и выгрузка ===== */
  function drawReport(b) {
    var now = new Date(), m0 = new Date(now.getFullYear(), now.getMonth(), 1);
    if (!RF.from) { RF.from = iso(m0); RF.to = iso(now); }
    var from = input(RF.from, { type: 'date', 'aria-label': 'С даты' }), to = input(RF.to, { type: 'date', 'aria-label': 'По дату' });
    var res = h('div'), cur = null;
    function quick(t, a, z) { return btn(t, function () { from.value = iso(a); to.value = iso(z); load(); }, '.vd-btn--sm.vd-btn--ghost'); }
    var qy = Math.floor(now.getMonth() / 3) * 3;
    add(b, [card('Отчёт за период', [h('div.vd-filters.vdrc-filters', null, [field('С', from), field('По', to), btn('Показать', load, '.vd-btn--sm.vd-btn--main', 'chart'),
      quick('Этот месяц', m0, now), quick('Прошлый месяц', new Date(now.getFullYear(), now.getMonth() - 1, 1), new Date(now.getFullYear(), now.getMonth(), 0)),
      quick('Квартал', new Date(now.getFullYear(), qy, 1), now), quick('Год', new Date(now.getFullYear(), 0, 1), now)]), res], { q: 'rc_report' })]);
    function load() {
      RF.from = from.value; RF.to = to.value;
      if (!RF.from || !RF.to || RF.from > RF.to) { toast('Проверьте даты периода'); return; }
      loading(res);
      rget('report', { from: RF.from, to: RF.to }).then(function (j) {
        clear(res); cur = j;
        var rows = (j.rows || []).map(function (r) { return r; });
        add(res, [table([{ t: 'Показатель', f: function (r) { return h('span', null, [r.bold ? h('b', { text: r.t }) : r.t, r.q ? q(r.q) : null]); } },
          { t: 'Чеков', f: function (r) { return r.cnt == null ? '—' : fmt(r.cnt); } },
          { t: 'Сумма', f: function (r) { return r.kop == null ? (r.note || '—') : h(r.bold ? 'b.vd-num' : 'span.vd-num', { text: (r.minus ? '− ' : '') + rub(r.kop) }); } }], rows, { min: 520 }),
          h('p.vd-help', { text: j.note || 'Доход для КУДиР = приход − возвраты (полная сумма оплаты покупателя; комиссии ЮKassa и поставщика чеков доход не уменьшают). ВикКойны — скидка, в доход не входят.' }),
          h('div.vd-row.vdrc-noprint', { style: 'gap:8px;flex-wrap:wrap;margin-top:8px' }, [
            h('span.vd-row', null, [btn('Выгрузка для КУДиР (CSV)', function () {
              exportCsv('КУДиР_доходы_' + RF.from + '_' + RF.to, ['№', 'Дата', 'Документ', 'Содержание операции', 'Доходы, ₽', 'Чеков прихода', 'Чеков возврата'],
                (j.kudir || []).map(function (k, i) { return [i + 1, k.day_t, k.doc, k.what, (k.kop / 100).toFixed(2).replace('.', ','), k.rc_cnt, k.rref_cnt]; }), 'export_kudir', { from: RF.from, to: RF.to });
            }, '.vd-btn--sm.vd-btn--main', 'upload'), q('rc_kudir')]),
            btn('Реестр чеков (CSV)', function () { exportCsv('Реестр_чеков_' + RF.from + '_' + RF.to, ['Дата', 'Чеков прихода', 'Приход, ₽', 'Чеков возврата', 'Возвраты, ₽', 'Коррекций', 'ВикКойнами (скидка), ₽'],
              (j.kudir || []).map(function (k) { return [k.day_t, k.rc_cnt, (k.in_kop / 100).toFixed(2).replace('.', ','), k.rref_cnt, (k.out_kop / 100).toFixed(2).replace('.', ','), k.corr_cnt || 0, ((k.bonus_kop || 0) / 100).toFixed(2).replace('.', ',')]; }), 'export_registry', { from: RF.from, to: RF.to, period: 'custom' }); }, '.vd-btn--sm', 'upload'),
            btn('Печать / PDF', printNow, '.vd-btn--sm', 'doc'),
            btn('На почту Бухгалтеру', function () { sendMail('Отчёт по чекам ' + ru(RF.from) + '–' + ru(RF.to), (j.rows || []).map(function (r) { return r.t + ': ' + (r.cnt == null ? '' : r.cnt + ' шт, ') + (r.kop == null ? (r.note || '—') : (r.minus ? '− ' : '') + rub(r.kop)); })); }, '.vd-btn--sm', 'mail')])]);
      }).catch(function (e) { errorBox(res, e, load); });
    }
    load();
  }

  /* ===== Касса и подключение ===== */
  function drawKassa(b) {
    loading(b);
    rget('settings').then(function (s) {
      clear(b);
      CNT.kassa = s.provider ? 0 : 1;
      (s.alerts || []).forEach(function (a) { b.appendChild(note(a.lvl, a.text)); });
      /* 1. поставщик */
      var pick = s.provider || '', provBox = h('div.vdrc-provs', { role: 'radiogroup', 'aria-label': 'Кто выдаёт чеки' });
      (s.providers || []).forEach(function (p) {
        var r = h('input', { type: 'radio', name: 'vdrcProv', value: p.code, checked: p.code === pick, disabled: !OWNER || !p.ready });
        r.addEventListener('change', function () { pick = p.code; });
        provBox.appendChild(h('label.vdrc-prov' + (p.code === s.provider ? '.is-on' : '') + (!p.ready ? '.is-soon' : ''), null, [r, h('span.vdrc-prov__b', null, [
          h('b', null, [p.t, p.rec ? h('span.vdrc-rec', { text: 'рекомендуем на старт' }) : null, !p.ready ? h('span.vdrc-soon', { text: 'позже' }) : null]),
          h('small', { text: p.sub || '' }), p.price_t ? h('small.vdrc-price', { text: p.price_t }) : null])]));
      });
      var provSave = OWNER ? btn('Сохранить выбор', function () {
        if (!pick) { toast('Выберите поставщика'); return; }
        rpost('provider_save', { provider: pick }).then(function () { toast('Поставщик чеков сохранён. Запись — в журнале Владельца'); draw(b); }).catch(fail);
      }, '.vd-btn--sm.vd-btn--main', 'check') : h('span.vd-help', { text: 'Выбирает Владелец (код из письма).' });
      /* 2. режим */
      var mode = select([['off', 'Не подключено'], ['test', 'Тест (чеки в тестовую кассу)'], ['live', 'Работает (настоящие чеки)']], s.mode || 'off', { 'aria-label': 'Режим кассы', disabled: !OWNER });
      var modeBtn = OWNER ? btn('Применить режим', function () {
        rpost('mode_save', { mode: mode.value }).then(function (x) { toast(x.msg || 'Режим кассы изменён'); draw(b); }).catch(fail);
      }, '.vd-btn--sm', 'power') : null;
      /* 3. ключи */
      var keysBox = h('div.vd-stack');
      var pv = (s.providers || []).filter(function (p) { return p.code === s.provider; })[0] || {};
      if (!s.provider) keysBox.appendChild(h('p.vd-mute', { text: 'Сначала выберите поставщика.' }));
      else if (pv.via === 'yookassa') {
        add(keysBox, [h('p', { text: 'Отдельные ключи не нужны: сайт передаёт данные чека вместе с платежом в ЮKassa, а ЮKassa — в кассу. Используются ключи ЮKassa из «Платёжные системы» (shopId и секретный ключ).' }),
          h('ol.vdrc-steps', null, (pv.steps || []).map(function (t, i) { return h('li', { text: (i + 1) + '. ' + t }); })),
          h('div.vd-row', null, [VD.item && VD.item('paysys') ? btn('Открыть «Платёжные системы»', function () { VD.go('paysys'); }, '.vd-btn--sm', 'shield') : null])]);
      } else {
        var kf = {};
        (pv.fields || []).forEach(function (f) {
          kf[f.k] = input('', { type: f.secret ? 'password' : 'text', autocomplete: 'off', maxlength: '200', placeholder: s.keys && s.keys[f.k] ? 'сохранено: ' + s.keys[f.k] : 'не задано', 'aria-label': f.l, disabled: !OWNER });
          keysBox.appendChild(field(f.l, kf[f.k], f.help || null, f.secret ? 'secret' : null));
        });
        if (OWNER) keysBox.appendChild(h('div.vd-row', null, [btn('Сохранить ключи', function () {
          var o = {}; Object.keys(kf).forEach(function (k) { o[k] = kf[k].value; });
          rpost('keys_save', { fields: o }).then(function (x) { Object.keys(kf).forEach(function (k) { kf[k].value = ''; }); toast('Ключи сохранены зашифрованными: ' + (x.masks || []).join(', ')); draw(b); }).catch(fail);
        }, '.vd-btn--sm.vd-btn--main', 'key'), btn('Удалить ключи', function () {
          dialog('Удалить ключи кассы?', h('p', { text: 'Касса перестанет пробивать чеки, пока не вставите новые. Если оплаты включены — сторож поднимет тревогу.' }), [{ t: 'Отмена' }, { t: 'Удалить', bad: true, fn: function () { rpost('keys_save', { clear: true }).then(function () { toast('Ключи удалены'); draw(b); }).catch(fail); } }]);
        }, '.vd-btn--sm.vd-btn--bad', 'trash')]));
        else keysBox.appendChild(h('p.vd-help', { text: 'Ключи вставляет только Владелец.' }));
      }
      /* 4. ФН и ОФД */
      var k = s.kkt || {};
      var fnOwner = select([['provider', 'Касса поставщика (ФН меняет поставщик)'], ['own', 'Своя касса (ФН меняем сами)']], k.fn_owner || 'provider', { 'aria-label': 'Чья касса', disabled: !CAN });
      var rn = input(k.reg_num || '', { maxlength: '20', inputmode: 'numeric', placeholder: '16 цифр из карточки регистрации ККТ', 'aria-label': 'Регистрационный номер ККТ', disabled: !CAN });
      var fnn = input(k.fn_num || '', { maxlength: '16', inputmode: 'numeric', placeholder: '16 цифр', 'aria-label': 'Номер ФН', disabled: !CAN });
      var fnu = input(k.fn_until || '', { type: 'date', 'aria-label': 'ФН действует до', disabled: !CAN });
      var ofd = input(k.ofd || '', { maxlength: '60', placeholder: 'название ОФД из договора', 'aria-label': 'ОФД', disabled: !CAN });
      var ofu = input(k.ofd_until || '', { type: 'date', 'aria-label': 'ОФД оплачен до', disabled: !CAN });
      var kktSave = CAN ? btn('Сохранить', function () {
        rpost('kkt_save', { fn_owner: fnOwner.value, reg_num: rn.value.trim(), fn_num: fnn.value.trim(), fn_until: fnu.value, ofd: ofd.value.trim(), ofd_until: ofu.value }).then(function () { toast('Сохранено. Напоминания — за 30 и 7 дней'); draw(b); }).catch(fail);
      }, '.vd-btn--sm.vd-btn--main', 'check') : null;
      /* 5. что в чеке */
      var t = s.tax || {};
      var vat = select((s.vat_opts || [['none', 'Без НДС']]), t.vat || 'none', { 'aria-label': 'НДС', disabled: !CAN });
      var sendSel = select(s.send_opts || [['email', 'Только почта (бесплатно)']], t.send || 'email', { 'aria-label': 'Куда уходит чек', disabled: !CAN });
      var taxSave = CAN ? btn('Сохранить', function () { rpost('tax_save', { vat: vat.value, send: sendSel.value }).then(function () { toast('Сохранено'); draw(b); }).catch(fail); }, '.vd-btn--sm.vd-btn--main', 'check') : null;
      /* 6. комиссия */
      var fe = s.fee || {};
      var fm = select([['none', 'Нет / входит в другие тарифы'], ['monthly', 'Абонплата в месяц'], ['per', 'Плата за каждый чек'], ['pct', 'Процент от суммы чека'], ['mixed', 'Абонплата + за чек']], fe.model || 'none', { 'aria-label': 'Как платим поставщику', disabled: !CAN });
      var fmon = input(fe.monthly_kop ? (fe.monthly_kop / 100).toFixed(2) : '', { inputmode: 'decimal', maxlength: '10', placeholder: '0,00', 'aria-label': 'Абонплата в месяц, ₽', disabled: !CAN });
      var fper = input(fe.per_kop ? (fe.per_kop / 100).toFixed(2) : '', { inputmode: 'decimal', maxlength: '8', placeholder: '0,00', 'aria-label': 'За чек, ₽', disabled: !CAN });
      var fpct = input(fe.pct ? String(fe.pct) : '', { inputmode: 'decimal', maxlength: '5', placeholder: '0', 'aria-label': 'Процент', disabled: !CAN });
      var money = function (v) { var n = parseFloat(String(v || '0').replace(',', '.').replace(/\s/g, '')); return isFinite(n) && n >= 0 ? Math.round(n * 100) : 0; };
      var feeSave = CAN ? btn('Сохранить', function () {
        rpost('fee_save', { model: fm.value, monthly_kop: money(fmon.value), per_kop: money(fper.value), pct: Math.max(0, Math.min(10, parseFloat(String(fpct.value || '0').replace(',', '.')) || 0)) }).then(function () { toast('Комиссия сохранена — видна в отчёте отдельной строкой'); }).catch(fail);
      }, '.vd-btn--sm.vd-btn--main', 'check') : null;
      var testRes = h('div');
      add(b, [
        h('div.vdrc-route', null, [h('div', null, [h('b', { text: 'Доска объявлений' }), 'ЮKassa → касса из п. 1 → чек «услуга, полный расчёт»']),
          h('div', null, [h('b', { text: 'Путешествия' }), 'тот же путь, что доска (оплата размещения через Кассу ВикСейл)']),
          h('div', null, [h('b', { text: 'Интернет-магазин' }), 'банк номинального счёта → облачная касса напрямую → агентский чек (п. 7)'])]),
        card('1. Кто выдаёт чеки', [h('p.vd-tx2', { text: 'Чек выдаёт не банк, а онлайн-касса продавца (наша). Мы берём облачную кассу у поставщика — аппарат стоит у него, ФН и ОФД он обслуживает. Цены — на ' + (s.prices_at || 'дату проверки') + ', сверить с договором.' }), provBox, h('div.vd-row', { style: 'margin-top:10px' }, [provSave])], { q: 'rc_provider' }),
        h('div.vd-grid2.vdrc-mb', { style: 'margin-top:14px' }, [
          card('2. Режим кассы', [h('div.vd-form', null, [field('Режим', mode, OWNER ? '«Работает» — только когда касса зарегистрирована в налоговой и тест прошёл' : 'Меняет Владелец кодом из письма')]), h('div.vd-row', { style: 'margin-top:8px;gap:8px' }, [modeBtn,
            CAN ? btn('Проверить подключение', function () {
              loading(testRes);
              rpost('test', {}).then(function (x) { clear(testRes); add(testRes, [h('ul.vd-list', null, (x.steps || []).map(function (st) { return h('li', null, [status(st.ok ? 'on' : (st.warn ? 'wait' : 'bad'), st.ok ? 'да' : (st.warn ? 'внимание' : 'нет')), h('span', { text: ' ' + st.t + (st.x ? ' — ' + st.x : '') })]); }))]); }).catch(function (e) { errorBox(testRes, e); });
            }, '.vd-btn--sm', 'plug') : null]), testRes], { q: 'rc_mode' }),
          card('3. Ключи', [keysBox], { q: 'rc_keys' })]),
        h('div.vd-grid2.vdrc-mb', null, [
          card('4. Касса, ФН и ОФД', [h('div.vd-form', null, [field('Чья касса', fnOwner), field('Регистрационный номер ККТ', rn), field('Номер ФН', fnn), field('ФН действует до', fnu, k.fn_left_t || 'Из карточки кассы у поставщика или в кабинете налоговой', 'rc_fn'),
            field('ОФД', ofd), field('ОФД оплачен до', ofu, k.ofd_left_t || '', 'rc_ofd')]), h('div.vd-row', { style: 'margin-top:8px' }, [kktSave])], { q: 'rc_fn' }),
          card('5. Что пишется в чеке', [kv([['Продавец', (s.seller || {}).name], ['ИНН', (s.seller || {}).inn], ['Система налогообложения', t.sno_t || 'УСН «доходы»'], ['Способ расчёта (услуги)', t.mode_t || 'Полный расчёт'], ['Способ расчёта (кошелёк)', t.topup_t || 'Аванс'], ['Предмет расчёта', t.subject_t || 'Услуга'], ['Адрес расчётов', t.place || 'viksale.ru']]),
            h('div.vd-form', { style: 'margin-top:10px' }, [field('НДС', vat, t.vat_help || 'Решает Бухгалтер. Сейчас — без НДС (ИП на УСН, освобождение).'), field('Куда уходит чек', sendSel, null, 'rc_send')]), h('div.vd-row', { style: 'margin-top:8px' }, [taxSave])], { q: 'rc_tax' })]),
        card('6. Комиссия поставщика', [h('div.vd-form', null, [field('Как платим', fm), field('Абонплата в месяц, ₽', fmon), field('За каждый чек, ₽', fper), field('Процент от суммы, %', fpct)]), h('div.vd-row', { style: 'margin-top:8px' }, [feeSave]),
          h('p.vd-help', { text: 'Вписать по договору с поставщиком. В отчёте — отдельной строкой. Комиссию ЮKassa за приём платежей считает «Бухгалтерия» по реестру ЮKassa.' })], { q: 'rc_fee' }),
        h('div', { style: 'margin-top:14px' }, shopCard(s.shop, function () { draw(b); }))]);
    }).catch(function (e) { errorBox(b, e, function () { draw(b); }); });
  }


  /* ===== Касса магазина — облачная касса напрямую, агентские чеки (v2, 19.10) ===== */
  function shopCard(sh, redraw) {
    sh = sh || {};
    var set = select([['test', 'Тестовые ключи'], ['live', 'Боевые ключи']], 'test', { 'aria-label': 'Какие ключи', disabled: !OWNER });
    var box = h('div.vd-form'), inputs = {};
    function fieldsFor() {
      clear(box); inputs = {};
      (sh.fields || []).forEach(function (f) {
        var m = set.value === 'live' ? f.mask_live : f.mask_test;
        inputs[f.k] = input('', { type: f.secret ? 'password' : 'text', autocomplete: 'off', maxlength: '200', placeholder: m ? 'сохранено: ' + m : 'не задано', 'aria-label': f.l, disabled: !OWNER });
        box.appendChild(field(f.l + (f.req ? ' *' : ''), inputs[f.k], f.help || null, f.secret ? 'secret' : null));
      });
      if (!(sh.fields || []).length) box.appendChild(h('p.vd-mute', { text: 'Поставщик кассы магазина не выбран.' }));
    }
    set.addEventListener('change', fieldsFor); fieldsFor();
    var mode = select([['off', 'Не подключено'], ['test', 'Тест (тестовый стенд кассы)'], ['live', 'Работает (настоящие агентские чеки)']], sh.mode || 'off', { 'aria-label': 'Режим кассы магазина', disabled: !OWNER });
    var res = h('div'), cbOut = h('div');
    return card('7. Магазин: облачная касса напрямую — агентские чеки', [
      h('p.vd-tx2', { text: 'Деньги магазина идут через банк номинального счёта, а не через ЮKassa, поэтому чеки магазина сайт отправляет в облачную кассу сам: признак агента и данные продавца (ИНН, имя, телефон). Касса — ' + (sh.title || '—') + '. Включается выключателем «агентские чеки» (сейчас ' + (sh.agent_on ? 'включён' : 'выключен — магазин ещё не принимает оплату') + ').' }),
      h('div.vd-row', { style: 'gap:8px;flex-wrap:wrap;align-items:flex-end' }, [field('Ключи', set), field('Режим', mode),
        OWNER ? btn('Применить режим', function () { rpost('shop_mode_save', { mode: mode.value }).then(function (x) { toast(x.msg || 'Режим изменён'); redraw(); }).catch(fail); }, '.vd-btn--sm', 'power') : null]),
      box,
      OWNER ? h('div.vd-row', { style: 'gap:8px;flex-wrap:wrap;margin-top:8px' }, [
        btn('Сохранить ключи', function () { var o = {}; Object.keys(inputs).forEach(function (k) { o[k] = inputs[k].value; });
          rpost('shop_keys_save', { set: set.value, fields: o }).then(function (x) { toast('Сохранено зашифрованным: ' + (x.masks || []).join(', ')); redraw(); }).catch(fail); }, '.vd-btn--sm.vd-btn--main', 'key'),
        btn('Удалить ключи', function () { dialog('Удалить ключи кассы магазина?', h('p', { text: 'Агентские чеки перестанут выдаваться, пока не вставите новые. Бот поднимет тревогу на каждую оплату магазина.' }), [{ t: 'Отмена' }, { t: 'Удалить', bad: true, fn: function () { rpost('shop_keys_save', { set: set.value, clear: true }).then(function () { toast('Ключи удалены'); redraw(); }).catch(fail); } }]); }, '.vd-btn--sm.vd-btn--bad', 'trash'),
        btn('Новый адрес колбэка', function () { rpost('cb_secret', {}).then(function (x) { clear(cbOut); cbOut.appendChild(note('info', 'Вставьте этот адрес в кабинет кассы («адрес для уведомлений о статусе чека»). Он показан один раз: ' + x.url)); }).catch(fail); }, '.vd-btn--sm', 'link')]) : h('p.vd-help', { text: 'Ключи и адрес колбэка вставляет только Владелец (код из письма).' }),
      cbOut, h('p.vd-help', { text: 'Колбэк: ' + (sh.cb_set ? sh.cb_mask : 'не задан') + '. Касса сообщает, что чек зарегистрирован; сайт не верит сообщению на слово — сам перечитывает статус у кассы.' }),
      h('div.vd-row', { style: 'margin-top:8px' }, [CAN ? btn('Проверить соединение', function () {
        loading(res); rpost('shop_test', {}).then(function (x) { clear(res); add(res, [h('ul.vd-list', null, (x.steps || []).map(function (st) { return h('li', null, [status(st.ok ? (st.warn ? 'wait' : 'on') : 'bad', st.ok ? (st.warn ? 'внимание' : 'да') : 'нет'), h('span', { text: ' ' + st.t + (st.x ? ' — ' + st.x : '') })]); }))]); }).catch(function (e) { errorBox(res, e); });
      }, '.vd-btn--sm', 'plug') : null]), res], { q: 'rc_shop' });
  }

  /* ===== Бот «Кассир» ===== */
  function drawBot(b) {
    loading(b);
    rget('bot').then(function (s) {
      clear(b);
      if (s.automation_ready === false) b.appendChild(note('info', 'Автоматический запуск кассира ещё не подключён. Перед включением нужно проверить кассу, обработку событий оплаты и расписание. Открытие этого раздела не выпускает чеки.'));
      var sws = h('div.vd-stack');
      (s.switches || []).forEach(function (x) {
        var locked = !!x.locked || !OWNER && x.k === 'on';
        sws.appendChild(swRow(x.t, x.sub, !!x.on, function (v, back) {
          if (!CAN) { back(false); return; }
          rpost('bot_switch', { k: x.k, on: v }).then(function (r) { toast(r.msg || (v ? 'Включено' : 'Выключено')); }).catch(function (e) { back(false); fail(e); });
        }, { disabled: locked || !CAN, locked: locked }, x.q));
      });
      var log = table([{ t: 'Когда', k: 'at', cls: 'vd-mono' }, { t: 'Что сделал', k: 'text' }, { t: 'Итог', f: function (x) { return status(x.lvl === 'bad' ? 'bad' : x.lvl === 'warn' ? 'wait' : 'on', x.lvl === 'bad' ? 'ошибка' : x.lvl === 'warn' ? 'внимание' : 'готово'); } }], s.log || [], { empty: 'Бот ещё не работал.' });
      var alerts = table([{ t: 'Событие', k: 't' }, { t: 'Кому', k: 'to' }, { t: 'Как', k: 'how' }], s.alerts || [], { min: 520 });
      b.appendChild(liveCard());
      add(b, [h('div.vd-grid2.vdrc-mb', null, [
        card('Бот «Кассир»', [kv([['Состояние', lamp(s.lamp)], ['Работает', s.when_t || 'каждые 5 минут; сверка — 07:20 МСК'], ['Последний запуск', s.last_t || '—'], ['Следующий', s.next_t || '—'], ['За сутки', s.day_t || '—'], ['Главный над ним', 'Главный бот (56): перезапускает и зовёт людей, но не отключает — бот важный (закон)']]),
          h('div.vd-row', { style: 'margin-top:10px;gap:8px' }, [CAN ? btn('Запустить сейчас', function () { rpost('bot_run', {}).then(function (r) { toast(r.msg || 'Бот отработал'); draw(b); }).catch(fail); }, '.vd-btn--sm.vd-btn--main', 'play') : null,
            VD.item && VD.item('botsdir') ? btn('Справочник ботов', function () { VD.go('botsdir'); }, '.vd-btn--sm.vd-btn--ghost', 'bot') : null])], { q: 'rc_bot' }),
        card('Выключатели', [sws, h('p.vd-help', { text: 'Главный выключатель и «Выдавать чек на каждую оплату» — только Владелец. Сторож кассы не выключается.' })])]),
        card('Что бот делал', [log]),
        h('div', { style: 'margin-top:14px' }, card('Куда бот сообщает (через Бота-диспетчера тревог 62)', [alerts]))]);
    }).catch(function (e) { errorBox(b, e, function () { draw(b); }); });
  }

  if (VD.state && VD.state.screen === KEY && VD.render && !(window.VSDashPlugins && !Array.isArray(window.VSDashPlugins))) VD.render();
  }
  if (window.VSDashPlugins && !Array.isArray(window.VSDashPlugins)) window.VSDashPlugins.push(plug);   // ядро уже загружено
  else if (window.VSDash && window.VSDash.SCREENS) plug(window.VSDash);
  else (window.VSDashPlugins = window.VSDashPlugins || []).push(plug);
})();
