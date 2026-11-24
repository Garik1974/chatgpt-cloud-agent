/* ВикСейл — пакет 59 + ядро «Подсказки в полях» v1.1 (18.10.2026). Экран «Справочники → Подсказки в полях» (ключ suggestf).
   1) «Как работает» — где стоит бот-подсказчик, сколько запросов к сервису подсказок сегодня;
   2) «Источники» — выключатели (у каждого «?»: для чего, что при вкл/выкл, кого касается): все подсказки в полях, самоподключение по признакам
      поля, «Недавние» в браузере, помощник орфографии, улицы и адреса, банки по БИК, компании по ИНН, пункты выдачи (+ каждая служба), внешний
      сервис, сбор «не нашли»;
   3) «Ключи» — ТОЛЬКО Владелец: ключ сервиса подсказок (DaData). Значение ключа наружу не отдаётся никогда — только «задан ••••1234»;
   4) «Проверить» — те же поля, что у людей (город, улица, отделение, банк);
   5) «Что ищут и не находят» — слова без ответа в полях (без адресов и компаний, без цифр, почт, ссылок; без пользователя и IP);
   6) «Словарь синонимов и ошибок» — ОБЩИЙ с «Подсказчиком категорий»: синонимы категорий (vs_catpick_syn) и полей (марки, города, улицы,
      профессии, банки) + «ошибка → как правильно» для помощника орфографии. Выключить/включить (без удаления, всё в журнале).
   Права (сервер проверяет сам): смотреть — Владелец, Администратор, Модератор; выключатели — Владелец и Администратор; ключи — Владелец.
   Данные: GET/POST /api/v7/admin/suggest-fields (admin-suggest-fields.php). Вывод — только textContent. POST — ui.req (same-origin + X-CSRF-Token). */
(function () {
  'use strict';
  function plug(VD) {
    if (!VD || !VD.ui || !(VD.registerScreen || VD.screen)) return;
    var U = VD.ui, h = U.h, clear = U.clear, card = U.card, btn = U.btn, input = U.input, dialog = U.dialog, req = U.req, tile = U.tile, table = U.table;
    var D = document, W = window, root = D.querySelector('[data-vd-root]');
    var ap = root && root.getAttribute('data-suggestf-api'), API = ap && /^\/[\w\/\-.]{1,80}$/.test(ap) ? ap : '/api/v7/admin/suggest-fields';
    var HT = {
      sf_main: ['Подсказки в полях', 'Один «бот-подсказчик» ядра во всех полях, где человек что-то набирает: город, улица и дом, отделение и пункт выдачи, банк по БИК, '
        + 'компания по ИНН, бренд, профессия, отрасль, регион, страна, поиск по сайту. Курсор встал в поле — сразу «Недавние» и «Популярные»; первая буква — список сужается '
        + '(ё/е, раскладка, опечатки). Пароли, коды, суммы, телефоны, почты и свободный текст не трогаем — там работает помощник орфографии.'],
      sf_on: ['Подсказки в полях', 'Главный выключатель. Выключено — все поля работают как обычный ввод (подсказки текстов «Помощи» и города — отдельно, в своих разделах).'],
      sf_auto: ['Самоподключение', 'Включено — подсказчик сам узнаёт поле по подписи и названию (например «Улица», «БИК», «Отделение»). Выключено — только поля, где разработчик явно поставил data-vs-suggest.'],
      sf_recent: ['«Недавние» в браузере', 'Что человек выбирал в этом поле — до 5 строк, только в ЕГО браузере, на сервер не уходит. Для адресов и компаний не хранится никогда.'],
      sf_spell: ['Помощник орфографии', 'Во всех полях свободного текста («О себе», описание, отзывы, обращения, переписка): подчёркивание, «Исправить?», «Исправить всё», продолжение слова. Всё в браузере, текст никуда не уходит.'],
      sf_addr: ['Улицы и адреса', 'Подсказка улицы и дома. До ключа — сохранённые адреса самого человека и города справочника. С ключом — весь адресный справочник (сервис подсказок).'],
      sf_bank: ['Банки по БИК', 'Бизнес-кабинет, реквизиты: название банка по БИК и наоборот, корсчёт дописывается сам. До ключа — список крупных банков.'],
      sf_party: ['Компании по ИНН', 'Название компании или ИП по ИНН (открытые данные ЕГРЮЛ/ЕГРИП через сервис подсказок). Дописывает КПП, ОГРН, адрес. Только с ключом.'],
      sf_pvz: ['Пункты выдачи', 'Подсказка «Улица или номер отделения» по своему кэшу пунктов служб доставки. Бот «Пункты выдачи» обновляет кэш раз в сутки, отчёт — главному боту. Ключ службы вводится в «Службы доставки — подключения».'],
      sf_ext: ['Внешний сервис подсказок', 'Разрешить запросы к сервису подсказок (DaData). Уходит ТОЛЬКО набранная строка адреса, названия, ИНН или БИК — без имени, телефона, почты и IP человека (запрос с нашего сервера). Выключено — только свои данные.'],
      sf_miss: ['Собирать «не нашли»', 'Что набирали и не нашли — для пополнения справочников. Только слово (без цифр, почт, ссылок), без человека и IP, 90 дней. Адреса и компании не собираются.'],
      sf_keys: ['Ключи', 'Ключ вставляет и меняет ТОЛЬКО Владелец. Хранится зашифрованным на сервере, в браузер не попадает никогда — видно только «задан ••••1234». Проверяется одним запросом.'],
      sf_try: ['Проверить', 'Те же поля, что у людей на сайте. Наберите что угодно — увидите, что предложит подсказчик.'],
      sf_miss_t: ['Что ищут и не находят', 'Слова из полей (марки, профессии, отделения, банки, справочники фильтров), по которым ничего не нашлось. Добавьте синоним — и в следующий раз найдётся.'],
      sf_syn: ['Словарь синонимов и ошибок', 'Общий для всех подсказчиков: «мерс» → Mercedes-Benz, «питер» → Санкт-Петербург, «холодос» → категория «Холодильники», «извените» → «извините» (помощник орфографии). '
        + 'Синонимы категорий — те же, что в разделе «Подсказчик категорий».']
    };
    if (U.HINTS) Object.keys(HT).forEach(function (k) { if (!U.HINTS[k]) U.HINTS[k] = HT[k]; });
    function q(k) { return U.q ? U.q(k) : null; }
    function toast(t) { if (VD.toast) VD.toast(t); }
    function err(e) { if (U.fail) U.fail(e); else toast((e && e.message) || 'Не получилось. Попробуйте ещё раз'); }
    function when(s) { return String(s || '').replace(/^(\d{4})-(\d\d)-(\d\d)[ T](\d\d:\d\d).*$/, '$3.$2.$1 $4'); }
    var OPTS = [['on', 'Подсказки в полях', 'sf_on'], ['auto', 'Самоподключение по признакам поля', 'sf_auto'], ['recent', '«Недавние» в браузере человека', 'sf_recent'],
      ['spell', 'Помощник орфографии', 'sf_spell'], ['addr', 'Улицы и адреса', 'sf_addr'], ['bank', 'Банки по БИК', 'sf_bank'], ['party', 'Компании по ИНН', 'sf_party'],
      ['pvz', 'Пункты выдачи', 'sf_pvz'], ['ext', 'Внешний сервис подсказок (DaData)', 'sf_ext'], ['miss', 'Собирать «не нашли»', 'sf_miss']];
    var SCOPES = { cats: 'Категория', brand: 'Бренд', city: 'Город', street: 'Улица', profession: 'Профессия', industry: 'Отрасль', bank: 'Банк', spell: 'Ошибка → как правильно' };
    var KINDS = { 'field:pvz': 'Отделение', 'field:bank': 'Банк', 'field:region': 'Регион', 'field:country': 'Страна', 'field:list': 'Список', 'dict:brands_electronics': 'Бренд', 'dict:professions': 'Профессия', 'dict:industries': 'Отрасль' };
    var PLACES = ['ЛК: Доставка («Улица или номер отделения»), Адреса (город, улица, дом), Управление профилем (город), Настройки (мой город)',
      'Подача объявления и недвижимость: город, адрес, бренд', 'Бизнес-кабинет и магазин: компания по ИНН, банк по БИК, город курьера, бренд',
      'Фильтры: марка, модель, бренд, профессия, отрасль, метро, застройщик (справочники 48)', 'Поиск в шапке: популярные запросы, категории, раскладка и опечатки',
      'Все поля свободного текста: помощник орфографии'];

    function screen(box) {
      var S = null, stats = h('div', { style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px' }), optBox = h('div'), keyBox = h('div'), pvzBox = h('div'), missBox = h('div'), synBox = h('div');
      var head = card('Подсказки в полях', [h('p.vd-tx2', { style: 'margin:0 0 10px', text: HT.sf_main[1] }), stats,
        h('p.vd-tx2', { style: 'margin:10px 0 4px', text: 'Где стоит:' }), h('ul', { style: 'margin:0;padding-left:18px;line-height:1.6' }, PLACES.map(function (p) { return h('li', { text: p }); }))], { q: 'sf_main' });
      function fld(label, ph, kind, extra) {
        var a = { type: 'text', placeholder: ph, 'aria-label': label, autocomplete: 'off', 'data-vs-suggest': kind }; for (var k in (extra || {})) a[k] = extra[k];
        var i = input('', a), o = h('p.vd-tx2', { 'aria-live': 'polite', style: 'margin:4px 0 0;min-height:20px' });
        i.addEventListener('vs-suggest:pick', function (e) { o.textContent = 'Выбрано: ' + (e.detail.t || ''); });
        i.addEventListener('vs-city:pick', function (e) { o.textContent = 'Выбрано: ' + (e.detail.name || ''); });
        return h('label.vd-field', null, [h('span', { text: label }), i, o]);
      }
      var tryCard = card('Проверить', [h('div', { style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px' }, [
        fld('Город', 'Например: нор', 'city'), fld('Улица и дом', 'Например: ленинский 35', 'street', { 'data-vs-suggest-city': 'Норильск' }),
        fld('Отделение или пункт', 'Улица, номер или индекс', 'pvz', { 'data-vs-suggest-city': 'Норильск' }), fld('Банк', 'БИК или название', 'bank')]),
        W.VsSuggest && W.VsSuggest.field ? null : h('p.vd-note.vd-note--info', { text: 'Ядро vs-suggest.min.js (v1.1) не подключено на этой странице — поля обычные.' })], { q: 'sf_try' });
      var cards = [head, card('Источники и выключатели', [optBox, h('h3', { style: 'margin:14px 0 6px;font-size:15px', text: 'Пункты выдачи по службам' }), pvzBox], { q: 'sf_pvz' }),
        card('Ключи', [keyBox], { q: 'sf_keys' }), tryCard, card('Что ищут и не находят', [missBox], { q: 'sf_miss_t' }), card('Словарь синонимов и ошибок', [synBox], { q: 'sf_syn' })];
      var wait = h('div.vd-mute', { text: 'Загружаем…' }), shown = false;
      box.appendChild(wait);
      function add(b, list) { list.forEach(function (x) { if (x) b.appendChild(x); }); }
      function load() { req(API + '?action=get').then(paint).catch(function (e) { if (U.errorBox) U.errorBox(shown ? optBox : wait, e, load); else err(e); }); }
      function post(body, done) { return req(API, { method: 'POST', body: body }).then(function (j) { paint(j); if (done) toast(done); return j; }).catch(function (e) { err(e); throw e; }); }
      function sw(on, label, fn, dis) { if (U.sw) { var s = U.sw(!!on, label, fn); if (dis && s.querySelector) { var i = s.querySelector('input'); if (i) i.disabled = true; } return s; } return h('span', { text: on ? 'вкл' : 'выкл' }); }
      function paint(j) {
        S = j || {}; var o = S.opt || {}, ed = !!S.can_edit;
        clear(stats); add(stats, [tile('Подсказки', o.on ? 'включены' : 'выключены', ''), tile('Ключ сервиса', S.keys && S.keys.dadata && S.keys.dadata.set ? 'задан' : 'нет', 'до ключа — свои данные'),
          tile('Запросов сегодня', String((S.use || {}).today || 0), 'из ' + ((S.use || {}).max || 0) + ' в сутки'), tile('Не нашли', String((S.miss || []).filter(function (m) { return m.st === 'new'; }).length), 'новых слов')]);
        clear(optBox);
        OPTS.forEach(function (x) {
          optBox.appendChild(h('div', { style: 'display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 0;border-top:1px solid var(--vd-line,rgba(127,127,160,.2));flex-wrap:wrap' }, [
            h('span', { style: 'display:inline-flex;gap:6px;align-items:center;min-width:0' }, [h('span', { text: x[1] }), q(x[2])]),
            sw(o[x[0]], x[1], function (v, back) { if (!ed) { back(!v); toast('Менять может Владелец или Администратор'); return; } post({ action: 'opt_set', k: x[0], v: v ? 1 : 0 }, x[1] + (v ? ': включено' : ': выключено')).catch(function () { back(!v); }); }, !ed)]));
        });
        clear(pvzBox);
        pvzBox.appendChild(table([
          { t: 'Служба', f: function (p) { return h('b', { text: p.title }); } },
          { t: 'Ключ', f: function (p) { return p.key === 'file' ? 'открытый справочник (файл)' : p.key === 'yes' ? 'есть' : 'нет — «Службы доставки»'; } },
          { t: 'Пунктов', f: function (p) { return String(p.rows || 0); } },
          { t: 'Обновлено', f: function (p) { return p.at ? when(p.at) : '—'; } },
          { t: 'Работает', f: function (p) { return sw(p.on, 'Пункты выдачи: ' + p.title, function (v, back) { if (!ed) { back(!v); return; } post({ action: 'opt_set', k: 'pvz_' + p.code, v: v ? 1 : 0 }, p.title + (v ? ': включено' : ': выключено')).catch(function () { back(!v); }); }, !ed); } }
        ], S.pvz || [], { empty: 'Службы не подключены.', min: 560 }));
        clear(keyBox);
        var k = (S.keys || {}).dadata || {};
        keyBox.appendChild(h('p.vd-tx2', { style: 'margin:0 0 8px', text: 'Сервис подсказок адресов, банков и компаний — DaData «Подсказки» (российский, бесплатно до 10 000 запросов в сутки — сверьте тариф на dadata.ru).' }));
        keyBox.appendChild(h('p', { style: 'margin:0 0 8px' }, [h('b', { text: 'Ключ API: ' }), h('span', { text: k.set ? 'задан ' + (k.hint || '') + (k.at ? ' · ' + when(k.at) : '') : 'не задан' })]));
        if (S.can_keys) keyBox.appendChild(h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap' }, [btn(k.set ? 'Заменить ключ' : 'Вставить ключ', keyDlg), k.set ? btn('Удалить ключ', function () { post({ action: 'key_del', provider: 'dadata' }, 'Ключ удалён — работают свои данные'); }, '.vd-btn--ghost') : null].filter(Boolean)));
        else keyBox.appendChild(h('p.vd-note.vd-note--info', { text: 'Ключи вставляет и меняет только Владелец.' }));
        paintMiss(); paintSyn();
        if (!shown) { shown = true; if (wait.parentNode) wait.parentNode.removeChild(wait); add(box, cards); }
      }
      function keyDlg() {
        var i = input('', { type: 'password', autocomplete: 'off', 'aria-label': 'Ключ API сервиса подсказок', maxlength: '64', spellcheck: 'false' });
        dialog('Ключ сервиса подсказок', h('div.vd-stack', null, [h('label.vd-field', null, [h('span', { text: 'Ключ API (из личного кабинета dadata.ru → «API-ключи»)' }), i]),
          h('p.vd-help', { text: 'Ключ сохранится зашифрованным на сервере и больше нигде не покажется. Проверим одним запросом.' })]),
          [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function () {
            if (!/^[A-Za-z0-9]{20,64}$/.test(i.value.trim())) { toast('Ключ — латинские буквы и цифры, 20–64 знака'); i.focus(); return false; }
            post({ action: 'key_set', provider: 'dadata', key: i.value.trim() }).then(function (j) { i.value = ''; toast(j && j.check ? 'Ключ сохранён и работает' : 'Ключ сохранён, но сервис не ответил — проверьте ключ'); }).catch(function () { });
          } }]);
      }
      function paintMiss() {
        clear(missBox);
        missBox.appendChild(table([
          { t: 'Что набирали', f: function (m) { return h('b', { text: m.q }); } },
          { t: 'Где', f: function (m) { return KINDS[m.set] || m.set.replace(/^(field|dict):/, ''); } },
          { t: 'Раз', f: function (m) { return String(m.n); } },
          { t: 'Последний раз', f: function (m) { return when(m.at); } },
          { t: '', f: function (m) { return m.st === 'done' ? h('span.vd-mute', { text: 'сделано' }) : h('span', { style: 'display:inline-flex;gap:6px;flex-wrap:wrap' }, [btn('Добавить синоним', function () { synDlg(m.q, m.set); }, '.vd-btn--sm'), btn('Не нужно', function () { post({ action: 'miss_set', ids: [m.id], status: 'hidden' }, 'Скрыто'); }, '.vd-btn--sm.vd-btn--ghost')]); } }
        ], S.miss || [], { empty: 'Пока всё находится.', min: 640 }));
      }
      function paintSyn() {
        clear(synBox);
        synBox.appendChild(h('div', { style: 'margin:0 0 10px' }, [btn('Добавить синоним или ошибку', function () { synDlg('', ''); })]));
        synBox.appendChild(table([
          { t: 'Слово', f: function (s) { return h('b', { text: s.word }); } },
          { t: 'Где', f: function (s) { return SCOPES[s.scope] || s.scope; } },
          { t: 'Куда ведёт / как правильно', f: function (s) { return s.target; } },
          { t: 'Добавлен', f: function (s) { return when(s.at); } },
          { t: 'Работает', f: function (s) { return sw(s.active, 'Синоним «' + s.word + '»', function (v, back) { post({ action: 'syn_set', id: s.id, src: s.src, active: v ? 1 : 0 }, v ? 'Включено' : 'Выключено').catch(function () { back(!v); }); }); } }
        ], S.syn || [], { empty: 'Синонимов из админки пока нет. Базовые словари ядра работают.', min: 640 }));
      }
      function synDlg(word, set) {
        var w = input(word || '', { maxlength: '60', 'aria-label': 'Как набирают', autocomplete: 'off' });
        var sc = h('select.vd-sel', { 'aria-label': 'Где' }, Object.keys(SCOPES).map(function (k) { return h('option', { value: k, text: SCOPES[k] }); }));
        sc.value = /brand/.test(set) ? 'brand' : /prof/.test(set) ? 'profession' : /indus/.test(set) ? 'industry' : /bank/.test(set) ? 'bank' : 'cats';
        var tg = input('', { maxlength: '120', 'aria-label': 'Куда ведёт', autocomplete: 'off' });
        var cs = h('select.vd-sel', { 'data-vs-catpick': 'any', 'aria-label': 'Категория' }, [h('option', { value: '', text: 'Выберите категорию' })]);
        var tgWrap = h('label.vd-field', null, [h('span', { text: 'Куда ведёт (как правильно)' }), tg]), csWrap = h('label.vd-field', null, [h('span', { text: 'Категория' }), cs]);
        function sync() { var c = sc.value === 'cats'; tgWrap.hidden = c; csWrap.hidden = !c; }
        sc.addEventListener('change', sync); sync();
        dialog('Синоним или ошибка', h('div.vd-stack', null, [h('label.vd-field', null, [h('span', { text: 'Как набирают люди' }), w]), h('label.vd-field', null, [h('span', { text: 'Где' }), sc]), tgWrap, csWrap,
          h('p.vd-help', { text: 'Без цифр, почт и ссылок. Работает сразу; синонимы категорий — те же, что в «Подсказчике категорий».' })]),
          [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function () {
            var t = sc.value === 'cats' ? cs.value : tg.value.trim();
            if (w.value.trim().length < 2) { toast('Слово — от 2 букв'); w.focus(); return false; }
            if (!t) { toast(sc.value === 'cats' ? 'Выберите категорию' : 'Напишите, куда ведёт'); return false; }
            post({ action: 'syn_add', scope: sc.value, word: w.value.trim(), target: sc.value === 'cats' ? +t : t }, 'Добавлено: «' + w.value.trim() + '»').catch(function () { });
          } }]);
      }
      load();
    }
    var reg = VD.registerScreen || VD.screen;
    reg('suggestf', screen);
  }
  if (window.VSDashPlugins && !Array.isArray(window.VSDashPlugins)) window.VSDashPlugins.push(plug);
  else if (window.VSDash && window.VSDash.ui) plug(window.VSDash);
  else (window.VSDashPlugins = window.VSDashPlugins || []).push(plug);
})();
