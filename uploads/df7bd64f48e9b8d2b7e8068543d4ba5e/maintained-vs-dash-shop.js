/* ВикСейл — пакет 59, модуль «Интернет-магазин и Жалобы» для нового дашборда. vs-dash-shop.js v1.1 (18.10.2026, правки shop1710 + shop2: отзывы, каталог, ранжирование, выключатели, журнал)
   Экраны: shop_home, shop_orders, shop_disputes, shop_moder, shop_sellers, shop_reviews, shop_catalog, shop_docs, shop_rank, shop_flags, shop_log, complaints.
   Подключение: ПОСЛЕ vs-dash(.min).js — берёт ядро из window.VSDash (VD.ui, VD.SCREENS, VD.HINTS). Данные — /api/v7/admin/dash-shop (admin-dash-shop.php).
   Закон «Финансы»: денежных сумм здесь нет — только количества и статусы; ссылка «Суммы — в Финансах». Вывод — только textContent/атрибуты. */
(function () {
  'use strict';
  var VD = window.VSDash;
  if (!VD || !VD.ui || !VD.SCREENS || VD.shopReady) return;
  if (!VD.ui.codeDialog) VD.ui.codeDialog = function (s, fn) { if (VD.confirm) VD.confirm(fn); else fn(); };
  VD.shopReady = true;
  var U = VD.ui, h = U.h, svg = U.svg, clear = U.clear, fmt = U.fmt, status = U.status, toast = U.toast || VD.toast, dialog = U.dialog, q = function (k, l) { var b = U.q(k, l); if (/^(shop_|rank_|flag_|complaints_)/.test(k)) b.setAttribute('data-help', VD.demo ? 'help-shop.html' : '/admin2/help/shop.html'); return b; }, card = function (t, k, o) { var c = U.card(t, k, o); [].forEach.call(c.querySelectorAll('.vd-q:not([data-help])'), function (b) { if (/^(shop_|rank_|flag_|complaints_)/.test(b.getAttribute('data-q') || '')) b.setAttribute('data-help', VD.demo ? 'help-shop.html' : '/admin2/help/shop.html'); }); return c; }, btn = U.btn, table = U.table, tile = U.tile, sw = U.sw, field = U.field, input = U.input, select = U.select, fail = U.fail;
  var D = document, root = D.querySelector('[data-vd-root]');
  var API = (root && root.getAttribute('data-shop-api')) || '/api/v7/admin/dash-shop';
  var ROLE = VD.role || 'owner';
  function can(roles) { return roles.indexOf(ROLE) > -1 || ROLE === 'owner'; }
  // 17.10 связи (протокол 07, 5.8–5.10): переход в раздел — только если он есть в меню роли
  function canGo(k) { var it = VD.item ? VD.item(k) : null; return !!it && (!VD.can || VD.can(it.roles, k)); }
  function uidOf(s) { var m = /профиль № (\d{1,10})/.exec(String(s || '')); return m ? m[1] : ''; }
  function userBtn(text, id, name, ic) { if (!canGo('users') || (!id && !name)) return null; return btn(text, function () { VD.go('users', id ? { id: String(id) } : { q: String(name) }); }, '.vd-btn--sm', ic || 'users'); }
  function shipBtn(o) { if (!o.track || !canGo('delivery')) return null; return btn('Отправление ' + o.track, function () { VD.go('delivery', { q: o.track }); setTimeout(function () { toast('Отправление ' + o.track + ' — откройте его поиском в «Службах доставки»'); }, 350); }, '.vd-btn--sm', 'box'); }
  function finOk() { return ROLE === 'owner' || ROLE === 'accountant' || (ROLE === 'admin' && root && root.getAttribute('data-fin') !== '0'); }

  /* ---------- запросы ---------- */
  function qs(p) { var a = []; Object.keys(p || {}).forEach(function (k) { if (p[k] !== '' && p[k] != null) a.push(encodeURIComponent(k) + '=' + encodeURIComponent(p[k])); }); return a.join('&'); }
  function get(action, p) { return U.req(API + '?action=' + encodeURIComponent(action) + (p ? '&' + qs(p) : '')); }
  function post(action, body) {
    return U.req(API + '?action=' + encodeURIComponent(action), { method: 'POST', body: body || {} }).catch(function (e) {
      if (e.code !== 'CONFIRM_REQUIRED') throw e;
      return new Promise(function (ok, no) { U.codeDialog('confirm', function () { post(action, body).then(ok, no); }); });
    });
  }
  function act(action, body, okText, after) {
    return post(action, body).then(function (j) { if (okText) toast(okText); if (after) after(j); if (VD.refreshBadges) VD.refreshBadges(); return j; }).catch(fail);
  }

  /* ---------- мелочи ---------- */
  var MONEY_RE = /\d[\d\s .,]*\s?(₽|руб\.?|р\.|коп\.?)/gi;
  function noMoney(s) { return String(s == null ? '' : s).replace(MONEY_RE, '[сумма — в «Финансах»]'); }   // вторая защита: сервер денег не присылает
  function tx(s) { return noMoney(s); }
  function plural(n, a, b, c) { n = Math.abs(n) % 100; var n1 = n % 10; if (n > 10 && n < 20) return c; if (n1 > 1 && n1 < 5) return b; if (n1 === 1) return a; return c; }
  function cnt(n, pulse) { var b = h('span.vds-cnt' + (pulse && n ? '.vds-pulse' : ''), { 'data-n': String(n || 0), 'aria-label': (n || 0) + ' требуют внимания' }); b.textContent = n ? (n > 99 ? '99+' : String(n)) : ''; return b; }
  function hrs(hh) { if (hh == null) return '—'; var neg = hh < 0; hh = Math.abs(hh); var d = Math.floor(hh / 24), r = Math.round(hh % 24); var s = d ? d + ' дн ' + (r ? r + ' ч' : '') : (hh < 1 ? Math.max(1, Math.round(hh * 60)) + ' мин' : Math.round(hh) + ' ч'); return neg ? 'просрочено на ' + s.trim() : s.trim(); }
  function due(hh) {                                                               // срок: красный — просрочено, янтарный — < 24 ч
    var cls = hh == null ? '' : hh < 0 ? '.vds-late' : hh < 24 ? '.vds-soonish' : '.vds-okish';
    return h('span' + cls, { text: hh == null ? '—' : hh < 0 ? hrs(hh) : 'осталось ' + hrs(hh) });
  }
  function t2(a, b) { return h('span', null, [h('span.vds-t1', { text: tx(a), title: tx(a) }), b ? h('span.vds-t2', { text: tx(b) }) : null]); }
  function stars(n) { n = Math.max(0, Math.min(5, Math.round(n || 0))); return h('span.vds-stars', { 'aria-label': 'Оценка ' + n + ' из 5', text: '★★★★★'.slice(0, n) + '☆☆☆☆☆'.slice(0, 5 - n) }); }
  function kv(pairs) { var dl = h('dl.vds-kv'); pairs.forEach(function (p) { if (p == null) return; dl.appendChild(h('dt', { text: p[0] })); var dd = h('dd'); U.add(dd, p[1] == null || p[1] === '' ? '—' : (typeof p[1] === 'object' ? p[1] : tx(p[1]))); dl.appendChild(dd); }); return dl; }
  function st(kind, text) { return status(kind, text); }
  function moneyLink(label) {
    return h('button.vds-money', { type: 'button', title: 'Денежные суммы есть только в «Финансах»', on: { click: function () { if (finOk()) VD.go('fin_summary'); else toast('Суммы видят Владелец и Бухгалтер — в «Финансах → Сводка»'); } } }, [svg('ruble'), label || 'Суммы — в «Финансах»']);
  }
  function hint(key, title, text) { if (VD.HINTS && !VD.HINTS[key]) VD.HINTS[key] = [title, text]; return q(key); }
  function ta(val, ph, label) { var t = h('textarea.vds-ta', { placeholder: ph || '', 'aria-label': label || ph || 'Текст', maxlength: '2000' }); t.value = val || ''; return t; }
  function rowBtns(list) { return h('div.vds-acts', null, list.filter(Boolean)); }
  function lamp(kind) { return h('span.vd-lamp.vd-lamp--' + kind, { 'aria-hidden': 'true' }); }

  /* ---------- картинки-заглушки товаров (без внешних файлов): цветной фон + значок ---------- */
  var PH_IC = { tool: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z', box: 'M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8',
    paint: 'M19 11H5V4h14zM12 11v4M10 15h4v6h-4z', home: 'M3 11l9-8 9 8M5 10v10h14V10', shirt: 'M8 3l-5 3 2 5 3-1v11h8V10l3 1 2-5-5-3a4 4 0 0 1-8 0z', drop: 'M12 3s7 7.5 7 12a7 7 0 0 1-14 0c0-4.5 7-12 7-12z',
    bulb: 'M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.8.8 1 1.5 1 2.5h6c0-1 .2-1.7 1-2.5A6 6 0 0 0 12 3z', car: 'M5 17h14M3 13l2-6h14l2 6v4H3z', phone: 'M7 2h10v20H7zM11 18h2', sofa: 'M4 10V7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v3M2 12h20v6H2zM5 18v2M19 18v2' };
  var PH_BG = ['#6C5CBC', '#2F8F83', '#B8742E', '#4E6FA8', '#8A4E8F', '#5B7F3A', '#A2514B', '#3F6E8C'];
  function ph(kind, n, label) {
    var NS = 'http://www.w3.org/2000/svg', s = D.createElementNS(NS, 'svg'); s.setAttribute('viewBox', '0 0 48 48'); s.setAttribute('role', 'img'); s.setAttribute('aria-label', label || 'Фото товара');
    var r = D.createElementNS(NS, 'rect'); r.setAttribute('width', '48'); r.setAttribute('height', '48'); r.setAttribute('fill', PH_BG[(n || 0) % PH_BG.length]); s.appendChild(r);
    var p = D.createElementNS(NS, 'path'); p.setAttribute('d', PH_IC[kind] || PH_IC.box); p.setAttribute('transform', 'translate(12 12)'); p.setAttribute('fill', 'none'); p.setAttribute('stroke', 'rgba(255,255,255,.92)'); p.setAttribute('stroke-width', '1.6'); p.setAttribute('stroke-linecap', 'round'); p.setAttribute('stroke-linejoin', 'round'); s.appendChild(p);
    return s;
  }
  /* общий просмотр фото: если другой модуль дал window.vsGallery — берём его, иначе своё окно */
  function gallery(list, i) {
    if (typeof window.vsGallery === 'function') { try { window.vsGallery(list.map(function (x) { return { svg: ph(x.k, x.n, x.t), title: x.t }; }), i); return; } catch (e) { /* своё окно */ } }
    var idx = i || 0, big = h('div.vds-big'), cap = h('p.vd-tx2', { style: 'text-align:center;margin:8px 0 0' });
    function paint() { clear(big).appendChild(ph(list[idx].k, list[idx].n, list[idx].t)); cap.textContent = (idx + 1) + ' из ' + list.length + ' · ' + list[idx].t; }
    var prev = btn('‹', function () { idx = (idx + list.length - 1) % list.length; paint(); }, '.vd-btn--ic'), next = btn('›', function () { idx = (idx + 1) % list.length; paint(); }, '.vd-btn--ic');
    prev.setAttribute('aria-label', 'Предыдущее фото'); next.setAttribute('aria-label', 'Следующее фото');
    var body = h('div', null, [h('div.vds-gal', null, [prev, big, next]), cap]);
    var close = dialog('Фото и доказательства', body, [{ t: 'Закрыть' }]);
    var key = function (e) { if (!body.isConnected) { D.removeEventListener('keydown', key); return; } if (e.key === 'ArrowLeft') prev.click(); if (e.key === 'ArrowRight') next.click(); };
    D.addEventListener('keydown', key); paint(); return close;
  }
  function photos(list) {
    var w = h('div.vds-ph');
    (list || []).forEach(function (x, i) { w.appendChild(h('button', { type: 'button', 'aria-label': 'Открыть фото: ' + x.t, on: { click: function () { gallery(list, i); } } }, ph(x.k, x.n, x.t))); });
    if (!(list || []).length) w.appendChild(h('span.vd-mute', { text: 'Фото нет' }));
    return w;
  }

  /* ---------- печать / PDF / письмо ---------- */
  function printRec() { D.body.classList.add('vds-printing'); var off = function () { D.body.classList.remove('vds-printing'); window.removeEventListener('afterprint', off); }; window.addEventListener('afterprint', off); window.print(); setTimeout(off, 1500); }
  function mailRec(subject, text, links) {
    if (typeof window.vsSendMail === 'function') { try { var pr = window.vsSendMail({ title: subject, subject: subject, text: text, links: links || [], context: 'shop', ref: { what: subject } }); if (pr && pr.catch) pr.catch(function () {}); return; } catch (e) { /* своё окно */ } }
    var to = input('', { type: 'email', 'aria-label': 'Кому (e-mail)', placeholder: 'name@mail.ru', autocomplete: 'email', maxlength: '120' });
    var note = ta('', 'Сопроводительный текст (необязательно)', 'Сопроводительный текст');
    var err = h('p.vd-help', { role: 'alert' });
    dialog('Отправить на почту', h('div.vd-stack', null, [field('Кому', to), field('Тема', input(subject, { disabled: true, 'aria-label': 'Тема' })), field('Текст', note), err,
      h('p.vd-help', { text: 'Письмо уходит с адреса сайта, в журнал записывается, кто и кому отправил. Личные данные покупателя в письме — только маской.' })]), [
      { t: 'Отмена' }, { t: 'Отправить', main: true, fn: function () { if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(to.value)) { err.textContent = 'Проверьте адрес почты'; return false; } act('mail', { subject: subject, to: to.value, note: note.value, text: text }, 'Отправлено на ' + to.value); } }]);
  }
  function docBtns(subject, textFn) {
    return [btn('Печать', printRec, '.vd-btn--sm', 'doc'), btn('PDF', function () { toast('В окне печати выберите «Сохранить как PDF»'); printRec(); }, '.vd-btn--sm', 'doc'), btn('На почту', function () { mailRec(subject, textFn ? textFn() : subject); }, '.vd-btn--sm', 'mail')];
  }

  /* ---------- сохранённые виды фильтров (у каждого сотрудника свои; на сайте — vs_dash_staff.prefs_json) ---------- */
  function viewsLoad(screen) { try { return JSON.parse(localStorage.getItem('vds_views_' + screen) || '[]'); } catch (e) { return []; } }
  function viewsSave(screen, list) { try { localStorage.setItem('vds_views_' + screen, JSON.stringify(list.slice(0, 12))); } catch (e) { /* без памяти */ } post('view_save', { screen: screen, views: list.slice(0, 12) }).catch(function () {}); }

  /* ---------- общий «список со всем»: поиск, фильтры, виды, массовые действия, строка → карточка-страница ---------- */
  /* cfg: { screen, views:[[key,title,filterObj]], filters:[{k,t,opts}], cols:[{t,f}], load(params)→Promise({items,total}), open(row), mass:[{t, fn(ids, done), bad, ic}], rowLate(row), search:'подсказка', empty } */
  function listView(box, cfg, opt) {
    opt = opt || {};
    var f = { q: opt.q || '', view: opt.view || (cfg.views && cfg.views[0] ? cfg.views[0][0] : '') };
    (cfg.filters || []).forEach(function (x) { f[x.k] = opt[x.k] || ''; });
    var sel = {}, rows = [];
    var wrap = h('div.vds-list');
    var vbar = h('div.vds-views', { role: 'group', 'aria-label': 'Готовые и сохранённые виды' });
    var bar = h('div.vds-bar.vds-noprint');
    var s = input(f.q, { type: 'search', placeholder: cfg.search || 'Поиск', 'aria-label': cfg.search || 'Поиск', cls: 'vd-in vds-search' });
    var tm = 0; s.addEventListener('input', function () { clearTimeout(tm); tm = setTimeout(function () { f.q = s.value.trim(); load(); }, 220); });
    bar.appendChild(s);
    (cfg.filters || []).forEach(function (x) {
      var se = select([['', x.t + ': все']].concat(x.opts), f[x.k], { 'aria-label': x.t }); se.addEventListener('change', function () { f[x.k] = se.value; load(); }); bar.appendChild(se);
    });
    bar.appendChild(btn('Сохранить вид', function () {
      var name = input('', { 'aria-label': 'Название вида', placeholder: 'например: «Мои просрочки»', maxlength: '40' });
      dialog('Сохранить текущий фильтр как вид', h('div.vd-stack', null, [field('Название', name), h('p.vd-help', { text: 'Вид появится кнопкой над списком — у вас, на этом и других устройствах.' })]), [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function () {
        var n = name.value.trim(); if (!n) return false; var v = viewsLoad(cfg.screen); var o = {}; Object.keys(f).forEach(function (k) { o[k] = f[k]; }); v.push({ t: n.slice(0, 40), f: o }); viewsSave(cfg.screen, v); paintViews(); toast('Вид «' + n.slice(0, 40) + '» сохранён');
      } }]);
    }, '.vd-btn--sm.vd-btn--ghost', 'plus'));
    if (cfg.extraBar) cfg.extraBar(bar);
    var mass = h('div.vds-mass.vds-noprint', { role: 'region', 'aria-label': 'Действия с выбранными' });
    var tbox = h('div');
    add([vbar, bar, mass, tbox]);
    function add(list) { list.forEach(function (x) { wrap.appendChild(x); }); }
    function paintViews() {
      clear(vbar);
      (cfg.views || []).forEach(function (v) {
        var b = h('button.vds-view', { type: 'button', 'aria-pressed': f.view === v[0] ? 'true' : 'false', on: { click: function () { f.view = v[0]; Object.keys(v[2] || {}).forEach(function (k) { f[k] = v[2][k]; }); paintViews(); load(); } } }, [v[1]]);
        if (v[3] != null) b.appendChild(cnt(v[3], v[4]));
        vbar.appendChild(b);
      });
      viewsLoad(cfg.screen).forEach(function (v, i) {
        var b = h('button.vds-view', { type: 'button', 'aria-pressed': 'false', on: { click: function (e) { if (e.target.classList.contains('vds-x')) return; Object.keys(v.f || {}).forEach(function (k) { f[k] = v.f[k]; }); s.value = f.q || ''; paintViews(); load(); } } }, [svg('star'), v.t,
          h('button.vds-x', { type: 'button', 'aria-label': 'Удалить вид ' + v.t, text: '×', on: { click: function () { var l = viewsLoad(cfg.screen); l.splice(i, 1); viewsSave(cfg.screen, l); paintViews(); } } })]);
        vbar.appendChild(b);
      });
    }
    function paintMass() {
      var ids = Object.keys(sel).filter(function (k) { return sel[k]; });
      clear(mass); mass.classList.toggle('is-on', ids.length > 0);
      if (!ids.length) return;
      mass.appendChild(h('b', { text: 'Выбрано: ' + ids.length }));
      (cfg.mass || []).forEach(function (m) { mass.appendChild(btn(m.t, function () { m.fn(ids, function () { sel = {}; load(); }); }, '.vd-btn--sm' + (m.bad ? '.vd-btn--bad' : m.main ? '.vd-btn--main' : ''), m.ic)); });
      mass.appendChild(btn('Снять выбор', function () { sel = {}; paint(); }, '.vd-btn--sm.vd-btn--ghost'));
    }
    function paint() {
      clear(tbox);
      var cols = [];
      if ((cfg.mass || []).length) {
        var all = h('input.vds-cb', { type: 'checkbox', 'aria-label': 'Выбрать все на странице' });
        all.checked = rows.length > 0 && rows.every(function (r) { return sel[r.id]; });
        all.addEventListener('click', function (e) { e.stopPropagation(); rows.forEach(function (r) { sel[r.id] = all.checked; }); paint(); });
        cols.push({ t: '', th: all, f: function (r) { var c = h('input.vds-cb', { type: 'checkbox', 'aria-label': 'Выбрать: ' + (r.title || r.id) }); c.checked = !!sel[r.id]; c.addEventListener('click', function (e) { e.stopPropagation(); sel[r.id] = c.checked; paintMass(); c.closest('tr').classList.toggle('is-sel', c.checked); }); return c; } });
      }
      cols = cols.concat(cfg.cols);
      var thead = h('tr', null, cols.map(function (c) { return h('th', { scope: 'col' }, c.th ? c.th : c.t || ''); }));
      var tb = h('tbody');
      if (!rows.length) tb.appendChild(h('tr', null, h('td', { colspan: String(cols.length) }, h('div.vds-empty', { text: cfg.empty || 'Ничего не найдено. Измените фильтр или вид.' }))));
      rows.forEach(function (r) {
        var tr = h('tr' + (cfg.rowLate && cfg.rowLate(r) ? '.is-late' : '') + (sel[r.id] ? '.is-sel' : ''), { tabindex: '0', 'aria-label': 'Открыть: ' + tx(r.title || r.id) });
        cols.forEach(function (c) { var td = h('td' + (c.cls ? '.' + c.cls : '')); var v = c.f ? c.f(r) : r[c.k]; U.add(td, v == null || v === '' ? '—' : (typeof v === 'object' ? v : tx(v))); tr.appendChild(td); });
        tr.addEventListener('click', function (e) { if (e.target.closest('button,input,a,select')) return; cfg.open(r); });
        tr.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target === tr) cfg.open(r); });
        tb.appendChild(tr);
      });
      tbox.appendChild(h('div.vd-tw', null, h('table.vd-table', { style: 'min-width:' + (cfg.min || 720) + 'px' }, [h('thead', null, thead), tb])));
      if (cfg.after) cfg.after(tbox, rows);
      paintMass();
    }
    function load() {
      U.loading(tbox);
      var p = {}; Object.keys(f).forEach(function (k) { p[k] = f[k]; });
      return cfg.load(p).then(function (j) { rows = j.items || []; paint(); if (cfg.onLoad) cfg.onLoad(j); }).catch(function (e) { U.errorBox(tbox, e, load); });
    }
    paintViews(); load();
    box.appendChild(wrap);
    return { reload: load, filter: f };
  }

  /* ---------- шапка экрана: заголовок-пояснение, «?», памятка, наблюдатели ---------- */
  function head(box, text, hk, extra) {
    var hd = h('div.vds-head', null, [h('div.vds-head__t', null, [hk ? q(hk) : null, h('p', { text: text })])].concat(extra || []).concat([btn('Как работает магазин', memo, '.vd-btn--sm.vd-btn--ghost', 'help')]));
    box.appendChild(hd); return hd;
  }
  /* «карточка-страница» записи: заменяет список, «← К списку» возвращает (никаких окон с сырыми ключами) */
  function recPage(box, back, title, stChip, meta) {
    clear(box);
    var top = h('div.vds-rec__top.vds-noprint', null, [btn('← К списку', back, '.vd-btn--sm.vd-btn--ghost')]);
    var hh = h('div.vds-rec__top', null, [h('h2', { text: tx(title) }), stChip || null]);
    box.appendChild(top); box.appendChild(hh);
    var mt = h('div.vds-rec__meta', null, (meta || []).filter(Boolean).map(function (m) { return h('span', { text: tx(m) }); })); box.appendChild(mt);
    window.scrollTo(0, 0);
    var body = h('div.vds'); body._head = hh; body._meta = mt; box.appendChild(body); return body;
  }

  var shopHomeStage = null;
  function shopStageText(stage) { return 'Текущий этап магазина: ' + (stage != null && Number.isFinite(Number(stage)) ? String(stage) : 'не определён') + '. Условия этапа и выключатели — в разделе «Этапы и выключатели».'; }
  var SCREENS = VD.SCREENS;
  /* ---------- памятка «Как работает магазин» ---------- */
  var DEMO55 = '../../55_Интернет-магазин ВикСейл/2_Демо/';
  function memo() {
    var links = VD.demo
      ? [h('a.vd-btn.vd-btn--sm', { href: encodeURI(DEMO55 + 'Демо_Магазин.html'), target: '_blank', rel: 'noopener noreferrer' }, [svg('ext'), 'Глазами покупателя (демо 55)']),
        h('a.vd-btn.vd-btn--sm', { href: encodeURI(DEMO55 + 'Демо_Кабинет_продавца_Магазин.html'), target: '_blank', rel: 'noopener noreferrer' }, [svg('ext'), 'Глазами продавца (демо 55)'])]
      : [h('a.vd-btn.vd-btn--sm', { href: '/market/', target: '_blank', rel: 'noopener noreferrer' }, [svg('ext'), 'Витрина магазина']), h('a.vd-btn.vd-btn--sm', { href: '/pages/shop-terms/', target: '_blank', rel: 'noopener noreferrer' }, [svg('doc'), 'Условия покупки и возврата'])];
    var steps = [
      ['Этапы.', shopStageText(shopHomeStage) + ' На этапе 2 покупатель платит продавцу при получении или по счёту продавца, чек выдаёт продавец. Этап 3 (оплата на сайте) включает только Владелец после договора с банком.'],
      ['Заказ.', 'Создан → продавец подтверждает за 24 часа (на половине срока — напоминание, по истечении — автоотмена) → собран → передан в доставку или готов к выдаче → покупатель нажимает «Я получил».'],
      ['Возврат.', 'Только после получения. Не подошёл или передумал — 7 дней (ЗоЗПП, ст. 26.1); брак — в гарантийный срок, без гарантии — 2 года (ст. 18–22). Продавец отвечает за 5 дней.'],
      ['Спор.', 'Если продавец отказал или молчит — покупатель открывает спор. Продавец даёт пояснения за 3 дня, ВикСейл решает за 10 календарных дней с открытия спора. Решение с обоснованием видят обе стороны; право на суд у покупателя остаётся.'],
      ['Товары.', 'Каждый новый товар и каждая правка проходят проверку: запрещённое к дистанционной продаже, контакты, маркировка, честная скидка. Причина отказа уходит продавцу с кнопкой «Исправить».'],
      ['Отзывы.', 'Только купившие, один отзыв на покупку, с меткой «Купил на ВикСейл». Продавец отвечает, но не удаляет. Подозрительные (одно устройство с продавцом, сотрудник продавца, всплеск) — на проверку.'],
      ['Меры к продавцам (Оферта, разд. 12).', 'Предупреждение → снятие товаров с показа → ограничение показа магазина → приостановка приёма заказов до 30 дней → прекращение участия. Без предупреждения — при угрозе жизни, запрещённых товарах, мошенничестве.'],
      ['Деньги.', 'Здесь их нет: только количества и статусы. Суммы заказов, возвратов, выплат и актов — в «Финансах» (Владелец и Бухгалтер).']];
    dialog('Как работает магазин', h('div.vds-memo.vd-stack', null, [h('ol', null, steps.map(function (s) { return h('li', null, [h('b', { text: s[0] + ' ' }), s[1]]); })), h('div.vds-acts', null, links)]), [{ t: 'Понятно' }]);
  }
  /* ---------- боты-наблюдатели (реестр 56) ---------- */
  function watchCard(codes) {
    var w = h('div.vds-watch'); U.loading(w);
    get('watchers').then(function (j) {
      clear(w);
      (j.items || []).filter(function (b) { return !codes || codes.indexOf(b.code) > -1; }).forEach(function (b) {
        w.appendChild(h('div.vds-watch__r', null, [lamp(b.lamp), h('span', null, [h('b', { text: b.t }), tx(b.s), h('span.vds-t2', { text: 'проверяет ' + b.when + ' · пакет ' + b.p })])]));
      });
    }).catch(function () { clear(w).appendChild(h('p.vd-mute', { text: 'Наблюдатели недоступны — смотрите «Все боты».' })); });
    return card('Боты-наблюдатели', [w], { q: 'shop_watch', right: btn('Все боты', function () { VD.go('bots_all'); }, '.vd-btn--sm.vd-btn--ghost', 'bot') });
  }
  hint('shop_watch', 'Боты-наблюдатели', 'Роботы из реестра ботов (пакет 56) следят за сроками продавцов, всплесками жалоб и подозрительными отзывами. Они только предупреждают людей и ставят задачи — решения принимают сотрудники.');
  hint('shop_home', 'Сводка магазина', 'Главное о магазине одним экраном: заказы по статусам, споры, товары на проверке, просрочки продавцов и задачи на сегодня. Денежных сумм здесь нет — они в «Финансах».');
  hint('shop_funnel', 'Воронка заказа', 'Сколько заказов дошло до каждого шага за 30 дней. Резкое падение между шагами — повод посмотреть продавцов с просрочками.');

  /* ================= 1. Сводка магазина ================= */
  SCREENS.shop_home = function (box) {
    head(box, 'Интернет-магазин — отдельно от доски объявлений: заказы, споры, товары и продавцы магазина. Только количества и статусы.', 'shop_home', [moneyLink()]);
    var body = h('div.vds'); box.appendChild(body);
    function loadHome() {
      shopHomeStage = null; U.loading(body);
      return get('home').then(function (j) {
      shopHomeStage = j.stage; clear(body); var c = j.c, o = c.o;
      var tl = h('div.vds-tiles');
      function T(label, n, sub, go, tone, pulse) { var t = tile(label, fmt(n), sub, { tone: tone, go: go }); if (pulse && n) { var b = cnt(n, true); t.querySelector('.vd-tile__l').appendChild(b); } tl.appendChild(t); }
      T('Ждут подтверждения', o['new'], 'заказы, созданные за 30 дней', function () { VD.go('shop_orders', { view: 'new' }); });
      T('В работе у продавцов', o.confirmed + o.packed, 'заказы, созданные за 30 дней', function () { VD.go('shop_orders', { view: 'active' }); });
      T('В пути и к выдаче', o.shipped + o.ready, 'заказы, созданные за 30 дней', function () { VD.go('shop_orders', { view: 'active' }); });
      T('Получены', o.done, 'заказы, созданные за 30 дней', function () { VD.go('shop_orders', { view: 'done' }); }, 'ok');
      T('Сроки продавцов', c.lateShip + c.lateConfirm, 'Подтверждение <12 ч или просрочено; без отправки >2 суток', function () { VD.go('shop_orders', { view: 'late' }); }, c.lateShip ? 'bad' : c.lateConfirm ? 'wait' : 'ok', c.lateShip);
      T('Возвраты и споры', c.disp, c.dispLate ? 'срок < 24 ч: ' + c.dispLate : 'сроки в норме', function () { VD.go('shop_disputes'); }, c.dispLate ? 'bad' : 'wait', c.dispLate);
      T('Товары на проверке', c.moder, 'новые и правки', function () { VD.go('shop_moder'); }, c.moder ? 'wait' : 'ok');
      T('Отзывы ждут решения', c.revQ, 'проверка и жалобы', function () { VD.go('shop_reviews'); }, c.revQ ? 'wait' : 'ok');
      T('Рейтинг магазина', j.rating.avg, 'отзывов за 30 дней: ' + j.rating.rev30 + (j.rating.sus ? ' · подозрительных: ' + j.rating.sus : ''), function () { VD.go('shop_reviews', { view: 'sus' }); }, j.rating.sus ? 'wait' : 'ok');
      T('Жалобы магазина', c.cmp, 'открытые' + (c.cmpLate ? ' · просрочено: ' + c.cmpLate : ''), function () { VD.go('complaints', { view: 'shop' }); }, c.cmpLate ? 'bad' : '', c.cmpLate);
      body.appendChild(tl);
      var g = h('div.vds-g2');
      var colL = h('div.vds-col'), colR = h('div.vds-col');
      var fun = h('div.vds-fun'), mx = Math.max.apply(null, j.funnel.map(function (x) { return x[1]; }).concat([1]));
      j.funnel.forEach(function (x, i) { fun.appendChild(h('div.vds-fun__r', null, [h('span', { text: x[0] }), h('div.vds-fun__b', { role: 'img', 'aria-label': x[0] + ': ' + x[1] }, h('i', { style: 'width:' + Math.max(3, Math.round(x[1] / mx * 100)) + '%' + (i === j.funnel.length - 1 ? ';background:var(--wait)' : '') })), h('b', { text: fmt(x[1]) })])); });
      colL.appendChild(card('Воронка заказа', [fun, h('p.vds-law', { text: 'Конверсия считается по количеству заказов за 30 дней, не по денежным суммам.' })], { q: 'shop_funnel' }));
      var tk = h('ul.vd-list');
      j.tasks.forEach(function (t) { tk.appendChild(h('li', null, [t.bad ? st('bad', 'срочно') : st('wait', 'сегодня'), h('span.vd-sp', { text: tx(t.t) }), btn('Открыть', function () { VD.go(t.s, { id: t.id, view: t.view }); }, '.vd-btn--sm')])); });
      colL.appendChild(card('Задачи на сегодня', [tk]));
      var pr = h('ul.vd-list');
      j.problem.forEach(function (s) {
        var why = [s.sla < 80 ? 'сроки ' + s.sla + ' %' : '', s.compl30 >= 5 ? 'жалоб ' + s.compl30 + ' за 30 дн.' : '', s.ver === 'failed' ? 'не прошёл проверку' : '', s.cancel > 8 ? 'отмен ' + String(s.cancel).replace('.', ',') + ' %' : ''].filter(Boolean).join(' · ');
        pr.appendChild(h('li', null, [s.st === 'limited' ? st('bad', 'ограничен') : st('wait', 'внимание'), h('span.vd-sp', null, [h('span.vds-t1', { text: s.name, title: s.name }), h('span.vds-t2', { text: why })]), btn('Карточка', function () { VD.go('shop_sellers', { id: s.id }); }, '.vd-btn--sm')]));
      });
      colR.appendChild(card('Проблемные продавцы', [pr], { right: btn('Все продавцы', function () { VD.go('shop_sellers', { view: 'attn' }); }, '.vd-btn--sm.vd-btn--ghost') }));
      colR.appendChild(watchCard(['shop_watch', 'review_guard', 'complaints_burst']));
      colR.appendChild(card('Этап магазина', [h('p.vd-tx2', { text: shopStageText(j.stage) }), h('div.vds-acts', { style: 'margin-top:10px' }, [btn('Этапы и выключатели', function () { VD.go('shop_flags'); }, '.vd-btn--sm', 'power'), moneyLink('Куда идут деньги — в «Финансах»')])]));
      g.appendChild(colL); g.appendChild(colR); body.appendChild(g);
      }).catch(function (e) { U.errorBox(body, e, loadHome); });
    }
    loadHome();
  };

  /* ================= 2. Заказы ================= */
  var OST = { 'new': ['wait', 'ждёт подтверждения'], awaiting_payment: ['wait', 'ждёт оплаты'], confirmed: ['on', 'подтверждён'], packed: ['on', 'собран'], shipped: ['on', 'передан в доставку'], ready: ['on', 'готов к выдаче'], done: ['on', 'получен'], cancelled: ['off', 'отменён'] };
  var PAY_T = { on_receipt: 'при получении — продавцу', direct: 'по счёту продавца', online: 'через ВикСейл (этап 3)' };
  hint('shop_orders', 'Заказы', 'Все заказы магазина. Продавец подтверждает за 24 часа (иначе автоотмена), собирает и отправляет за 2 рабочих дня. Красная полоса слева — срок прошёл или горит. Строка открывает карточку заказа со всей историей.');
  hint('shop_chain', 'Цепочка статусов', 'Создан → оплата (на этапе 2 — без денег через ВикСейл: при получении или по счёту продавца) → продавец подтвердил → собран → отправлен → доставлен/готов к выдаче → получен. Ветки: отмена или возврат/спор.');
  function oStatus(o) { var s = OST[o.status] || ['off', o.status]; return st(s[0], s[1]); }
  function oDue(o) { if (o.confirm_left != null) return h('span', null, [h('span.vds-t2', { text: 'подтвердить' }), due(o.confirm_left)]); if (o.ship_left != null) return h('span', null, [h('span.vds-t2', { text: 'отправить' }), due(o.ship_left)]); return '—'; }
  function oLate(o) { return (o.confirm_left != null && o.confirm_left < 2) || (o.ship_left != null && o.ship_left < 0); }
  function chain(o) {
    var steps = [['created', 'Создан'], ['pay', o.pay === 'online' ? 'Оплачен' : 'Без денег (этап 2)'], ['confirmed', 'Подтверждён продавцом'], ['packed', 'Собран'], ['shipped', 'Отправлен'], ['ready', o.del === 'pickup' ? 'Готов к выдаче' : 'Доставлен'], ['done', 'Получен']];
    var pos = { 'new': 2, awaiting_payment: 1, confirmed: 3, packed: 4, shipped: 5, ready: 6, done: 7, cancelled: -1 }[o.status];
    var ul = h('ol.vds-chain', { 'aria-label': 'Путь заказа' });
    steps.forEach(function (s, i) { var cl = pos === -1 ? (i < 2 ? '.is-done' : '') : i < pos ? '.is-done' : i === pos ? '.is-now' : ''; ul.appendChild(h('li' + cl, null, [h('i'), s[1]])); });
    if (o.status === 'cancelled') ul.appendChild(h('li.is-bad', null, [h('i'), 'Отменён']));
    if (o.ret) ul.appendChild(h('li.is-bad', null, [h('i'), 'Возврат / спор']));
    return ul;
  }
  SCREENS.shop_orders = function (box, opt) {
    if (opt && opt.id) return orderPage(box, opt.id, function () { VD.go('shop_orders'); });
    head(box, 'Заказы магазина: сроки, доставка, участники и переписка. Суммы заказов — только в «Финансах».', 'shop_orders', [moneyLink()]);
    var L = listView(box, {
      screen: 'shop_orders', search: 'Номер заказа, товар, покупатель или продавец',
      views: [['active', 'В работе', {}], ['new', 'Ждут подтверждения', {}], ['late', 'Просрочки', {}], ['ret', 'С возвратом', {}], ['done', 'Получены', {}], ['cancelled', 'Отменены', {}], ['all', 'Все', {}]],
      filters: [{ k: 'status', t: 'Статус', opts: Object.keys(OST).filter(function (k) { return k !== 'awaiting_payment'; }).map(function (k) { return [k, OST[k][1]]; }) }, { k: 'del', t: 'Доставка', opts: [['pickup', 'самовывоз'], ['courier', 'курьер продавца'], ['service', 'служба доставки']] }],
      cols: [{ t: 'Заказ', f: function (o) { return h('span', null, [h('span.vds-t1', { text: o.id }), h('span.vds-t2', { text: o.created })]); } },
        { t: 'Товар', f: function (o) { return h('span', { style: 'display:flex;gap:8px;align-items:center;min-width:200px' }, [h('span', { style: 'width:36px;height:36px;border-radius:8px;overflow:hidden;flex:none' }, ph(o.k, o.n, o.title)), t2(o.title, o.qty > 1 ? o.qty + ' шт.' : '')]); } },
        { t: 'Покупатель → продавец', f: function (o) { return t2(o.buyer, o.seller); } },
        { t: 'Статус', f: oStatus }, { t: 'Срок', f: oDue },
        { t: 'Доставка', f: function (o) { return t2({ pickup: 'самовывоз', courier: 'курьер продавца', service: 'служба доставки' }[o.del], o.track ? 'трек ' + o.track : o.city); } }],
      rowLate: oLate, min: 980,
      load: function (p) { return get('orders', p); },
      open: function (o) { orderPage(box, o.id, function () { clear(box); SCREENS.shop_orders(box, { view: L.filter.view }); }); },
      mass: [{ t: 'Напомнить продавцам', ic: 'bell', fn: function (ids, done) { Promise.all(ids.map(function (id) { return post('order_act', { id: id, act: 'contact', to: 'seller', text: 'Напоминаем о сроках по заказу ' + id + '. Подтвердите или отправьте заказ — иначе он будет отменён автоматически.' }); })).then(function () { toast('Напоминания отправлены: ' + ids.length); done(); }).catch(fail); } },
        { t: 'Выгрузить список', ic: 'doc', fn: function (ids) { csv('zakazy', [['Номер заказа']].concat(ids.map(function (x) { return [x]; }))); } }]
    }, opt);
  };
  function orderPage(box, id, back) {
    var body = recPage(box, back, 'Заказ ' + id, null, ['загружаем…']);
    get('order', { id: id }).then(function (o) {
      var top = body._head; if (top) top.appendChild(oStatus(o));
      var meta = body._meta; if (meta) { clear(meta); ['Оформлен ' + o.created, 'Оплата: ' + PAY_T[o.pay], o.city].forEach(function (m) { meta.appendChild(h('span', { text: m })); }); }
      var acts = h('div.vds-acts.vds-noprint', { style: 'margin-bottom:12px' }, [
        btn('Связаться', function () { contactDlg(o); }, '.vd-btn--sm.vd-btn--main', 'chat'),
        btn('Переписка по заказу', function () { VD.go('messages', { q: o.id }); }, '.vd-btn--sm', 'ext'),
        userBtn('Покупатель', o.buyer_id, o.buyer), shipBtn(o),
        (o.confirm_left != null || o.ship_left != null) ? btn('Продлить срок', function () { extendDlg(o); }, '.vd-btn--sm', 'clock') : null,
        ['new', 'confirmed', 'packed'].indexOf(o.status) > -1 ? btn('Отменить заказ', function () { cancelDlg(o); }, '.vd-btn--sm.vd-btn--bad', 'x') : null,
        !o.ret && o.status !== 'cancelled' ? btn('Открыть спор', function () { disputeDlg(o); }, '.vd-btn--sm', 'scale') : btn('Открыть спор ' + (o.ret || ''), function () { if (o.ret) VD.go('shop_disputes', { id: o.ret }); }, '.vd-btn--sm', 'scale'),
        btn('Заметка', function () { noteDlg(o); }, '.vd-btn--sm.vd-btn--ghost', 'pen')].concat(docBtns('Заказ ' + o.id, function () { return 'Заказ ' + o.id + '\nТовар: ' + o.title + '\nСтатус: ' + OST[o.status][1] + '\nПокупатель: ' + o.buyer + '\nПродавец: ' + o.seller; })));
      body.appendChild(acts);
      body.appendChild(card('Путь заказа', [chain(o), oLate(o) ? h('div.vd-note.vd-note--bad', { style: 'margin:10px 0 0' }, [svg('clock'), h('span', { text: o.confirm_left != null ? 'Срок подтверждения горит: ' + hrs(o.confirm_left) : 'Срок отправки: ' + hrs(o.ship_left) + '. Сторож сроков уже напомнил продавцу.' })]) : null], { q: 'shop_chain' }));
      var g = h('div.vds-g2'), L = h('div.vds-col'), R = h('div.vds-col');
      var tl = h('ul.vds-tl'); (o.tl || []).slice().reverse().forEach(function (e) { tl.appendChild(h('li.' + (e.c || 'ok'), null, [tx(e.t), h('small', { text: e.at + ' · ' + e.who })])); });
      L.appendChild(card('История заказа', [tl]));
      var ch = h('div.vds-chat'); (o.msgs || []).forEach(function (m) { ch.appendChild(h('div.vds-msg' + (m.side === 's' ? '.vds-msg--r' : m.side === 'a' ? '.vds-msg--sys' : ''), null, [h('small', { text: m.who + ' · ' + m.at }), tx(m.t)])); });
      L.appendChild(card('Переписка по заказу', [ch, h('p.vds-law', { text: 'Последние сообщения. Полная переписка — в разделе «Переписка»; сотрудник видит её только по заказу или жалобе, просмотр записывается в журнал.' })], { right: btn('Вся переписка', function () { VD.go('messages', { q: o.id }); }, '.vd-btn--sm.vd-btn--ghost', 'ext') }));
      R.appendChild(card('Товар', [h('div', { style: 'display:flex;gap:12px;align-items:center' }, [h('span', { style: 'width:64px;height:64px;border-radius:10px;overflow:hidden;flex:none' }, ph(o.k, o.n, o.title)), t2(o.title, o.qty + ' шт.')]), h('div', { style: 'margin-top:10px' }, moneyLink('Цена и сумма заказа — в «Финансах»'))]));
      var s = o.seller_full || {};
      R.appendChild(card('Участники', [kv([['Покупатель', userBtn(o.buyer, o.buyer_id, o.buyer) ? h('span', null, [userBtn(o.buyer, o.buyer_id, o.buyer), h('small.vd-mute', { text: ' телефон и адрес скрыты — 152-ФЗ' })]) : o.buyer + ' (имя и инициал; телефон и адрес скрыты — 152-ФЗ)'], ['Продавец', h('button.vd-btn.vd-btn--sm.vd-btn--ghost', { type: 'button', on: { click: function () { VD.go('shop_sellers', { id: o.seller_id }); } } }, [o.seller])], ['Проверка продавца', s.ver_t || '—'], ['Соблюдение сроков', s.sla != null ? s.sla + ' %' : '—'], ['Менеджер', s.mgr || 'не назначен']])]));
      R.appendChild(card('Доставка', [kv([['Способ', o.del_t], ['Город', o.city], ['Трек-номер', o.track || (o.del === 'service' ? 'появится после передачи в службу' : 'не нужен')], ['Статус', OST[o.status][1]]]),
        o.del === 'service' ? h('p.vds-law', { text: 'Трек и статусы службы — из раздела «Службы доставки» (пакет 61), когда он подключён. Стоимость доставки — в «Финансах».' }) : null, shipBtn(o)]));
      if (o.note) R.appendChild(card('Заметка сотрудника', [h('p.vd-tx2', { text: o.note })]));
      g.appendChild(L); g.appendChild(R); body.appendChild(g);
    }).catch(function (e) { U.errorBox(body, e); });
    function reopen() { orderPage(box, id, back); }
    function contactDlg(o) {
      var to = select([['seller', 'Продавцу'], ['buyer', 'Покупателю'], ['both', 'Обеим сторонам']], 'seller', { 'aria-label': 'Кому' });
      var t = ta('', 'Текст сообщения', 'Текст сообщения');
      var tpl = h('div.vds-tpl', null, [['Напомнить о сроке', 'Напоминаем о сроке по заказу ' + o.id + '. Пожалуйста, подтвердите и отправьте заказ — иначе он будет отменён автоматически.'], ['Попросить трек', 'Пришлите, пожалуйста, номер для отслеживания по заказу ' + o.id + ' — покупатель ждёт.'], ['Уточнить у покупателя', 'Подскажите, пожалуйста, получили ли вы заказ ' + o.id + '? Если есть вопросы — ответьте на это сообщение.']].map(function (x) { return btn(x[0], function () { t.value = x[1]; }, '.vd-btn--sm.vd-btn--ghost'); }));
      dialog('Связаться по заказу ' + o.id, h('div.vd-stack', null, [field('Кому', to), tpl, field('Сообщение', t), h('p.vd-help', { text: 'Сообщение уйдёт в «Сообщения» от имени ВикСейл и появится в истории заказа.' })]), [{ t: 'Отмена' }, { t: 'Отправить', main: true, fn: function () { if (t.value.trim().length < 5) { toast('Напишите сообщение'); return false; } act('order_act', { id: o.id, act: 'contact', to: to.value, text: t.value.trim() }, 'Отправлено', reopen); } }]);
    }
    function extendDlg(o) {
      var hh = select([['12', 'на 12 часов'], ['24', 'на 24 часа'], ['48', 'на 2 дня'], ['72', 'на 3 дня']], '24', { 'aria-label': 'На сколько продлить' });
      var why = ta('', 'Причина (например: продавец предупредил о задержке поставки)', 'Причина');
      dialog('Продлить срок по заказу ' + o.id, h('div.vd-stack', null, [field('Продлить', hh), field('Причина', why), h('p.vd-help', { text: 'Покупатель получит уведомление о новом сроке. Продление видно в истории заказа и в журнале.' })]), [{ t: 'Отмена' }, { t: 'Продлить', main: true, fn: function () { if (why.value.trim().length < 5) { toast('Укажите причину'); return false; } act('order_act', { id: o.id, act: 'extend', hours: Number(hh.value), reason: why.value.trim() }, 'Срок продлён', reopen); } }]);
    }
    function cancelDlg(o) {
      if (ROLE !== 'owner' && ROLE !== 'admin') { toast('Отменяют заказ Владелец и Администратор. Вы можете открыть спор или написать сторонам.'); return; }
      var r = select([['Продавец не может выполнить заказ (нет товара)', 'Нет товара у продавца'], ['Нарушение правил продавцом (Оферта, разд. 12)', 'Нарушение правил продавцом'], ['Подозрение на мошенничество', 'Подозрение на мошенничество'], ['Запрещённый к дистанционной продаже товар', 'Запрещённый товар'], ['По просьбе покупателя через поддержку', 'Просьба покупателя']], '', { 'aria-label': 'Причина отмены' });
      var t = ta('', 'Пояснение — его увидят покупатель и продавец (от 10 знаков)', 'Пояснение');
      dialog('Отменить заказ ' + o.id, h('div.vd-stack', null, [field('Причина', r), field('Пояснение', t), h('p.vds-law', { text: 'Отмена от имени ВикСейл записывается в журнал. Резерв товара снимется. На этапе 2 деньги через ВикСейл не проходили — возвращать нечего; на этапе 3 возврат денег делает только Владелец в «Финансах».' })]), [{ t: 'Не отменять' }, { t: 'Отменить заказ', bad: true, fn: function () { var txt = r.value + (t.value.trim() ? ': ' + t.value.trim() : ''); if (txt.length < 10) { toast('Опишите причину'); return false; } act('order_act', { id: o.id, act: 'cancel', reason: txt }, 'Заказ отменён', reopen); } }]);
    }
    function disputeDlg(o) {
      var r = select([['defect', 'Брак или недостаток'], ['wrong', 'Не тот товар'], ['damaged', 'Повреждён при доставке'], ['not_fit', 'Не подошёл'], ['changed', 'Передумал']], 'defect', { 'aria-label': 'Основание' });
      var t = ta('', 'Что произошло (со слов покупателя)', 'Описание');
      dialog('Открыть спор по заказу ' + o.id, h('div.vd-stack', null, [field('Основание', r), field('Описание', t), h('p.vd-help', { text: 'Используйте, когда покупатель обратился в поддержку. Продавец получит уведомление и 3 дня (72 часа) на пояснения.' })]), [{ t: 'Отмена' }, { t: 'Открыть спор', main: true, fn: function () { if (t.value.trim().length < 10) { toast('Опишите ситуацию (от 10 знаков)'); return false; } post('order_act', { id: o.id, act: 'dispute', reason: r.value, text: t.value.trim() }).then(function (j) { toast('Спор открыт'); VD.go('shop_disputes', { id: j.id }); }).catch(fail); } }]);
    }
    function noteDlg(o) { var t = ta(o.note || '', 'Заметка видна только сотрудникам', 'Заметка'); dialog('Заметка к заказу', h('div.vd-stack', null, [t]), [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function () { act('order_act', { id: o.id, act: 'note', text: t.value.trim() }, 'Заметка сохранена', reopen); } }]); }
  }
  /* выгрузка CSV: «;», BOM, защита от формул (=,+,-,@ в начале ячейки) */
  function csv(name, rows) {
    var s = '﻿' + rows.map(function (r) { return r.map(function (c) { c = String(c == null ? '' : c); if (/^[=+\-@\t\r]/.test(c)) c = "'" + c; return '"' + c.replace(/"/g, '""') + '"'; }).join(';'); }).join('\r\n');
    var a = h('a', { href: URL.createObjectURL(new Blob([s], { type: 'text/csv;charset=utf-8' })), download: name + '_' + new Date().toISOString().slice(0, 10) + '.csv' });
    D.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    post('export', { what: name, rows: rows.length - 1 }).catch(function () {});
    toast('Выгрузка готова: ' + (rows.length - 1) + ' строк · записано в журнал');
  }

  /* ================= 3. Возвраты и споры ================= */
  var RS_T = { 'new': ['wait', 'ждёт ответа продавца'], seller_ok: ['on', 'продавец согласен'], seller_refused: ['bad', 'продавец отказал'], dispute: ['bad', 'спор — решить'], ask: ['wait', 'ждём пояснений продавца'], admin_ok: ['on', 'решено в пользу покупателя'], admin_refused: ['off', 'в возврате отказано'], refunded: ['on', 'возврат завершён'], closed: ['off', 'закрыто'], escalated: ['bad', 'у Владельца'] };
  var REASON_T = { not_fit: 'Не подошёл', changed: 'Передумал', defect: 'Брак или недостаток', wrong: 'Не тот товар', damaged: 'Повреждён при доставке' };
  hint('shop_disputes', 'Возвраты и споры', 'Заявки на возврат после получения заказа. Продавец отвечает за 5 дней; если отказал или молчит — покупатель открывает спор. Пояснения продавца — 3 дня, решение ВикСейл — 10 календарных дней с открытия спора (срок продавца по закону — 10 дней — спор не продлевает). Очередь отсортирована по сроку: красное — просрочено или < 24 ч.');
  hint('shop_decide', 'Решение по спору', 'Выберите шаблон — он подставит обоснование со ссылкой на закон; поправьте под случай. Обоснование видят обе стороны. Решение ВикСейл — рекомендация продавцу; при неисполнении — меры по Оферте (разд. 12). Покупатель сохраняет право на суд и Роспотребнадзор.');
  var TPL = [
    ['Брак в гарантийный срок', 'ok', 'Требование обосновано: недостаток проявился в гарантийный срок, доказательств нарушения правил эксплуатации продавец не представил. Продавец возвращает деньги в течение 10 дней и принимает товар за свой счёт (ЗоЗПП, ст. 18, 22; при сомнении — проверка качества за счёт продавца, ст. 18 п. 5).'],
    ['Отказ в 7 дней', 'ok', 'Требование обосновано: покупатель отказался от товара надлежащего качества в течение 7 дней после получения, товарный вид и ярлыки сохранены. Продавец возвращает деньги не позднее 10 дней, кроме расходов на обратную доставку (ЗоЗПП, ст. 26.1 п. 4; Правила продажи дистанционным способом, ПП № 2463).'],
    ['Не тот товар', 'ok', 'Требование обосновано: передан товар, не соответствующий заказу (другой цвет/артикул). Продавец заменяет товар или возвращает деньги по выбору покупателя и забирает товар за свой счёт (ГК РФ, ст. 468; ЗоЗПП, ст. 18).'],
    ['Повреждён в доставке', 'ok', 'Требование обосновано: до передачи покупателю риск повреждения несёт продавец, повреждение зафиксировано при получении. Продавец заменяет товар или возвращает деньги (ГК РФ, ст. 459; ЗоЗПП, ст. 18).'],
    ['Частичный возврат', 'partial', 'Требование обосновано частично: возврат по позициям, указанным покупателем; остальные позиции остаются у покупателя. Продавец возвращает деньги за возвращаемые позиции в течение 10 дней (ЗоЗПП, ст. 26.1 п. 4). Сумма рассчитывается в «Финансах».'],
    ['Пропущен срок 7 дней', 'refuse', 'Отказано: заявление о возврате товара надлежащего качества подано позже 7 дней после получения; о порядке возврата покупатель был уведомлён при оформлении (ЗоЗПП, ст. 26.1 п. 4). Если обнаружится недостаток — покупатель может подать новую заявку по основанию «брак».'],
    ['Индивидуальный заказ', 'refuse', 'Отказано: товар изготовлен по индивидуальным меркам покупателя и может быть использован только им — такой товар надлежащего качества возврату не подлежит (ЗоЗПП, ст. 26.1 п. 4). Требования о качестве покупатель сохраняет.'],
    ['Нужны пояснения', 'ask', 'Просим продавца в течение 3 дней (72 часа) дать пояснения и приложить доказательства (фото, акт проверки, переписку) — Оферта для продавцов, п. 8.3. Без ответа решение будет принято по материалам покупателя.']];
  SCREENS.shop_disputes = function (box, opt) {
    if (opt && opt.id) return disputePage(box, opt.id, function () { VD.go('shop_disputes'); });
    head(box, 'Очередь со сроками: сначала то, что горит. Денежная часть возврата оформляется в «Финансах».', 'shop_disputes', [moneyLink('Возвраты денег — в «Финансах»')]);
    var L = listView(box, {
      screen: 'shop_disputes', search: 'Номер заявки, заказ, товар, покупатель или продавец',
      views: [['open', 'Открытые', {}], ['decide', 'Ждут решения ВикСейл', {}], ['late', 'Срок < 24 ч и просрочки', {}], ['closed', 'Закрытые', {}]],
      filters: [{ k: 'reason', t: 'Основание', opts: Object.keys(REASON_T).map(function (k) { return [k, REASON_T[k]]; }) }],
      cols: [{ t: 'Заявка', f: function (d) { return t2(d.id, 'заказ ' + d.order); } }, { t: 'Товар', f: function (d) { return t2(d.title, d.part ? 'частичный: ' + d.items + ' поз.' : ''); } },
        { t: 'Основание', f: function (d) { return d.reason_t; } }, { t: 'Стороны', f: function (d) { return t2(d.buyer, d.seller); } },
        { t: 'Статус', f: function (d) { return st(d.st[0], d.st[1]); } }, { t: 'Срок', f: function (d) { return due(d.due); } }],
      rowLate: function (d) { return d.due != null && d.due < 24; }, min: 900,
      load: function (p) { return get('disputes', p); },
      open: function (d) { disputePage(box, d.id, function () { clear(box); SCREENS.shop_disputes(box, { view: L.filter.view }); }); },
      mass: [{ t: 'Запросить пояснения продавцов', ic: 'mail', fn: function (ids, done) { Promise.all(ids.map(function (id) { return post('dispute_act', { id: id, act: 'ask', text: TPL[7][2] }); })).then(function () { toast('Запросы отправлены: ' + ids.length); done(); }).catch(fail); } }]
    }, opt);
    box.appendChild(h('div', { style: 'margin-top:14px' }, watchCard(['shop_watch'])));
  };
  function disputePage(box, id, back) {
    var body = recPage(box, back, 'Возврат и спор ' + id, null, ['загружаем…']);
    get('dispute', { id: id }).then(function (d) {
      var top = body._head; if (top) top.appendChild(st(d.st[0], d.st[1]));
      var meta = body._meta; if (meta) { clear(meta); ['Заказ ' + d.order, 'Основание: ' + d.reason_t, 'Подана ' + d.opened].forEach(function (m) { meta.appendChild(h('span', { text: m })); }); if (d.due != null) meta.appendChild(due(d.due)); }
      var closed = ['admin_ok', 'admin_refused', 'refunded', 'closed'].indexOf(d.status) > -1;
      body.appendChild(h('div.vds-acts.vds-noprint', { style: 'margin-bottom:12px' }, [btn('Карточка заказа', function () { VD.go('shop_orders', { id: d.order }); }, '.vd-btn--sm', 'box'), userBtn('Покупатель', d.buyer_id, d.buyer), btn('Продавец', function () { VD.go('shop_sellers', { id: d.seller_id }); }, '.vd-btn--sm', 'store'), btn('Переписка', function () { VD.go('messages', { q: d.order }); }, '.vd-btn--sm', 'ext')].concat(docBtns('Спор ' + d.id, function () { return 'Спор ' + d.id + ' по заказу ' + d.order + '\nОснование: ' + d.reason_t + '\nПокупатель: ' + d.buyer_pos + '\nПродавец: ' + (d.seller_pos || 'не ответил'); }))));
      if (d.hintLaw) body.appendChild(h('div.vd-note.vd-note--info', null, [svg('scale'), h('span', { text: 'Подсказка юриста: ' + d.hintLaw })]));
      var g = h('div.vds-g2'), L = h('div.vds-col'), R = h('div.vds-col');
      L.appendChild(card('Позиции сторон', [h('div.vds-g2e', null, [
        h('div.vds-side', null, [h('h3', { text: 'Покупатель · ' + d.buyer }), h('p', { text: tx(d.buyer_pos) }), photos((d.ph || []).map(function (x) { return { k: x[0], n: x[1], t: x[2] }; }))]),
        h('div.vds-side', null, [h('h3', { text: 'Продавец · ' + d.seller }), h('p', { text: d.seller_pos ? tx(d.seller_pos) : 'Продавец пока не ответил.' }), photos((d.seller_ph || []).map(function (x) { return { k: x[0], n: x[1], t: x[2] }; }))])])]));
      var ch = h('div.vds-chat'); (d.msgs || []).forEach(function (m) { ch.appendChild(h('div.vds-msg' + (m.side === 's' ? '.vds-msg--r' : ''), null, [h('small', { text: m.who + ' · ' + m.at }), tx(m.t)])); });
      L.appendChild(card('Переписка по заявке', [ch]));
      var hs = h('ul.vds-tl'); (d.hist || []).slice().reverse().forEach(function (e) { hs.appendChild(h('li.' + (e.c || 'ok'), null, [tx(e.t), h('small', { text: e.at + ' · ' + e.who })])); });
      L.appendChild(card('История', [hs]));
      R.appendChild(card('Товар и заказ', [h('div', { style: 'display:flex;gap:12px;align-items:center;margin-bottom:10px' }, [h('span', { style: 'width:56px;height:56px;border-radius:10px;overflow:hidden;flex:none' }, ph(d.k, d.oi, d.title)), t2(d.title, d.part ? 'возврат ' + d.items + ' поз. — частичный' : 'возврат всего заказа')]),
        kv([['Заказ', d.order], ['Получен', d.order_full && d.order_full.status === 'done' ? 'да, покупатель подтвердил' : '—'], ['Основание', d.reason_t], ['Срок для этого основания', d.reason === 'not_fit' || d.reason === 'changed' ? '7 дней после получения (ст. 26.1)' : 'гарантийный срок, без гарантии — 2 года (ст. 19)']]), h('div', { style: 'margin-top:10px' }, moneyLink('Сумма возврата — в «Финансах»'))]));
      if (!closed) R.appendChild(decideCard(d)); else R.appendChild(card('Решение принято', [h('p.vd-tx2', { text: 'Заявка закрыта. Новое решение — только через «Передать Владельцу» (пересмотр).' }), btn('Передать Владельцу на пересмотр', function () { decide(d, 'escalate', 'Прошу пересмотреть решение: '); }, '.vd-btn--sm', 'flag')]));
      g.appendChild(L); g.appendChild(R); body.appendChild(g);
    }).catch(function (e) { U.errorBox(body, e); });
    function reopen() { disputePage(box, id, back); }
    function decideCard(d) {
      var t = ta('', 'Обоснование решения — увидят покупатель и продавец (от 10 знаков)', 'Обоснование');
      var kind = 'ok', part = input('1', { type: 'number', min: '1', max: String(d.items || 1), inputmode: 'numeric', 'aria-label': 'Сколько позиций вернуть', style: 'max-width:120px' });
      var tpl = h('div.vds-tpl', null, TPL.map(function (x) { return btn(x[0], function () { t.value = x[2]; kind = x[1]; }, '.vd-btn--sm.vd-btn--ghost'); }));
      return card('Решение', [tpl, field('Обоснование', t), d.items > 1 ? field('Частичный возврат: позиций из ' + d.items, part) : null,
        h('p.vds-law', { text: 'Денежная часть (полный или частичный возврат) не оформляется здесь: после решения заявка уходит в «Финансы → Возвраты», возврат денег делает только Владелец. На этапе 2 деньги возвращает продавец за 10 дней.' }),
        h('div.vds-acts', { style: 'margin-top:10px' }, [
          btn('В пользу покупателя', function () { decide(d, kind === 'partial' ? 'partial' : 'ok', t.value, part.value); }, '.vd-btn--sm.vd-btn--main', 'check'),
          d.items > 1 ? btn('Частичный возврат', function () { decide(d, 'partial', t.value, part.value); }, '.vd-btn--sm', 'box') : null,
          btn('Отказать', function () { decide(d, 'refuse', t.value); }, '.vd-btn--sm.vd-btn--bad', 'x'),
          btn('Запросить пояснения', function () { decide(d, 'ask', t.value || TPL[7][2]); }, '.vd-btn--sm', 'mail'),
          btn('Передать Владельцу', function () { decide(d, 'escalate', t.value || 'Сложный случай — нужен взгляд Владельца'); }, '.vd-btn--sm.vd-btn--ghost', 'flag')])], { q: 'shop_decide' });
    }
    function decide(d, a, text, items) {
      if ((a === 'ok' || a === 'refuse' || a === 'partial') && String(text || '').trim().length < 10) { toast('Напишите обоснование — его увидят обе стороны'); return; }
      var T = { ok: 'Решить в пользу покупателя?', refuse: 'Отказать покупателю?', partial: 'Оформить частичный возврат?', ask: 'Запросить пояснения продавца?', escalate: 'Передать спор Владельцу?' }[a];
      dialog(T, h('div.vd-stack', null, [h('p.vd-tx2', { text: tx(text) }), h('p.vd-help', { text: 'Обе стороны получат уведомление. Решение записывается в журнал магазина.' })]), [{ t: 'Отмена' }, { t: 'Подтвердить', main: true, fn: function () { act('dispute_act', { id: d.id, act: a, text: String(text || '').trim(), items: Number(items) || 1 }, 'Решение записано', reopen); } }]);
    }
  }

  /* ================= 4. Товары на проверке ================= */
  hint('shop_moder', 'Товары на проверке', 'Новые товары и правки продавцов. Слева очередь (сначала рискованные и старые), справа — товар целиком: фото, описание с подсветкой найденного автомодератором, сравнение правок. Горячие клавиши работают при любой раскладке.');
  /* подсветка того, что нашёл автомодератор (пакет 32) и правила магазина: контакты, ссылки, запрещённое, «копии» брендов, завышенные скидки */
  var HIT_RE = [[/(\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]?\d{2}[\s-]?\d{2}/g, 'bad'], [/@[a-z0-9_]{3,}/gi, 'bad'], [/(мессенджер\S*|в личк[уеи]|звоните|пишите в\s\S+)/gi, 'bad'],
    [/(сигарет|никотин|вейп|алкогол|водк|лекарств|оружи)/gi, 'bad'], [/(точная копия|копия известной|реплик|как у известного)/gi, 'bad'], [/(скидка\s?\d{2}\s?%|дешевле,? чем на сайте)/gi, 'warn'], [/(покупные|привезла|фабричные)/gi, 'warn']];
  function marked(text) {
    var wrap = h('span'), s = String(text || ''), hits = [];
    HIT_RE.forEach(function (r) { s.replace(r[0], function (m, a, i) { var idx = arguments[arguments.length - 2]; hits.push([idx, idx + m.length, r[1]]); return m; }); });
    hits.sort(function (a, b) { return a[0] - b[0]; });
    var pos = 0; hits.forEach(function (x) { if (x[0] < pos) return; wrap.appendChild(D.createTextNode(s.slice(pos, x[0]))); wrap.appendChild(h('mark.vds-hit' + (x[2] === 'warn' ? 'w' : ''), { text: s.slice(x[0], x[1]) })); pos = x[1]; });
    wrap.appendChild(D.createTextNode(s.slice(pos))); return wrap;
  }
  /* сравнение правок по словам: удалённое — зачёркнуто красным, добавленное — зелёным */
  function diffWords(a, b) {
    var A = String(a || '').split(/(\s+)/), B = String(b || '').split(/(\s+)/), n = A.length, m = B.length, L = [], i, j;
    for (i = 0; i <= n; i++) { L.push(new Array(m + 1).fill(0)); }
    for (i = n - 1; i >= 0; i--) for (j = m - 1; j >= 0; j--) L[i][j] = A[i] === B[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    var out = h('span'); i = 0; j = 0;
    while (i < n && j < m) { if (A[i] === B[j]) { out.appendChild(D.createTextNode(A[i])); i++; j++; } else if (L[i + 1][j] >= L[i][j + 1]) { out.appendChild(h('del.vds-del', { text: A[i] })); i++; } else { out.appendChild(h('ins.vds-ins', { text: B[j] })); j++; } }
    while (i < n) out.appendChild(h('del.vds-del', { text: A[i++] })); while (j < m) out.appendChild(h('ins.vds-ins', { text: B[j++] }));
    return out;
  }
  SCREENS.shop_moder = function (box, opt) {
    head(box, 'Очередь проверки товаров магазина. Причина отказа уходит продавцу с кнопкой «Исправить».', 'shop_moder');
    var view = (opt && opt.view) || 'queue', items = [], reasons = [], cur = 0, sel = {};
    var vb = h('div.vds-views.vds-noprint'), mass = h('div.vds-mass.vds-noprint');
    var s = input('', { type: 'search', placeholder: 'Товар, продавец или раздел', 'aria-label': 'Поиск товара', cls: 'vd-in vds-search' });
    var tm = 0; s.addEventListener('input', function () { clearTimeout(tm); tm = setTimeout(load, 220); });
    var lst = h('div.vds-mq__list', { role: 'listbox', 'aria-label': 'Очередь товаров' }), pv = h('div.vds-col');
    box.appendChild(vb); box.appendChild(h('div.vds-bar.vds-noprint', null, [s])); box.appendChild(mass);
    box.appendChild(h('div.vds-mq', null, [h('div', null, [lst, h('div.vds-keys', { 'aria-label': 'Горячие клавиши' }, [[ 'J / ↓', 'следующий'], ['K / ↑', 'предыдущий'], ['A', 'одобрить'], ['D', 'отклонить'], ['X', 'отметить'], ['1–9', 'причина отказа']].map(function (k) { return h('span', null, [h('kbd', { text: k[0] }), ' ' + k[1]]); }))]), pv]));
    [['queue', 'Вся очередь'], ['risk', 'Рискованные'], ['edit', 'Правки'], ['done', 'Решённые']].forEach(function (v) {
      vb.appendChild(h('button.vds-view', { type: 'button', 'aria-pressed': v[0] === view ? 'true' : 'false', on: { click: function (e) { view = v[0]; [].forEach.call(vb.children, function (x) { x.setAttribute('aria-pressed', x === e.currentTarget ? 'true' : 'false'); }); cur = 0; sel = {}; load(); } } }, [v[1]]));
    });
    function load() { U.loading(lst); get('moder', { view: view, q: s.value.trim() }).then(function (j) { items = j.items || []; reasons = j.reasons || []; if (cur >= items.length) cur = 0; paint(); }).catch(function (e) { U.errorBox(lst, e, load); }); }
    function waitT(min) { return min < 60 ? min + ' мин' : Math.floor(min / 60) + ' ч ' + (min % 60) + ' мин'; }
    function paint() {
      clear(lst);
      if (!items.length) { lst.appendChild(h('div.vds-empty', { text: view === 'queue' ? 'Очередь пуста — все товары проверены.' : 'Ничего нет в этом виде.' })); clear(pv); paintMass(); return; }
      items.forEach(function (p, i) {
        var cb = h('input.vds-cb', { type: 'checkbox', 'aria-label': 'Отметить: ' + p.title }); cb.checked = !!sel[p.id];
        cb.addEventListener('click', function (e) { e.stopPropagation(); sel[p.id] = cb.checked; paintMass(); });
        var it = h('button.vds-mq__it' + (i === cur ? '.is-on' : ''), { type: 'button', role: 'option', 'aria-selected': i === cur ? 'true' : 'false', on: { click: function () { cur = i; paint(); } } }, [cb, ph(p.k, p.id, p.title),
          h('span', null, [h('span.vds-t1', { text: p.title, title: p.title }), h('span.vds-t2', { text: p.seller + ' · ждёт ' + waitT(p.wait_min) + (p.kind === 'edit' ? ' · правка' : '') })]), p.status !== 'moderation' ? st(p.status === 'active' ? 'on' : 'bad', p.status === 'active' ? 'одобрен' : 'отклонён') : p.risk === 'bad' ? st('bad', 'риск') : p.risk === 'wait' ? st('wait', 'проверить') : null]);
        lst.appendChild(it);
      });
      paintPv(items[cur]); paintMass();
    }
    function paintMass() {
      var ids = Object.keys(sel).filter(function (k) { return sel[k]; }); clear(mass); mass.classList.toggle('is-on', ids.length > 0); if (!ids.length) return;
      mass.appendChild(h('b', { text: 'Отмечено: ' + ids.length }));
      mass.appendChild(btn('Одобрить отмеченные', function () { decide(ids, 'ok'); }, '.vd-btn--sm.vd-btn--main', 'check'));
      mass.appendChild(btn('Отклонить отмеченные', function () { reasonDlg(ids); }, '.vd-btn--sm.vd-btn--bad', 'x'));
      mass.appendChild(btn('Снять отметки', function () { sel = {}; paint(); }, '.vd-btn--sm.vd-btn--ghost'));
    }
    function paintPv(p) {
      clear(pv); if (!p) return;
      var acts = p.status === 'moderation' ? h('div.vds-acts', null, [btn('Одобрить (A)', function () { decide([p.id], 'ok'); }, '.vd-btn--main', 'check'), btn('Отклонить (D)', function () { reasonDlg([p.id]); }, '.vd-btn--bad', 'x'), btn('Продавец', function () { VD.go('shop_sellers', { id: p.seller_id }); }, '.vd-btn--ghost', 'store')]) : h('p.vd-tx2', { text: p.status === 'active' ? 'Одобрен.' : 'Отклонён: ' + (p.reason || '') });
      pv.appendChild(card(p.title, [h('div.vds-rec__meta', { style: 'margin:0 0 10px' }, [h('span', { text: p.cat }), h('span', { text: p.seller + ' (' + ({ ul: 'организация', ip: 'ИП', npd: 'самозанятый' }[p.form] || '') + ')' }), h('span', { text: p.kind === 'edit' ? 'правка товара' : 'новый товар' })]),
        (p.flags || []).length ? h('div.vd-note.vd-note--bad', null, [svg('flag'), h('span', { text: 'Нашёл автомодератор: ' + p.flags.join('; ') })]) : h('div.vd-note.vd-note--ok', null, [svg('check'), h('span', { text: 'Автомодератор ничего не нашёл — проверьте фото и описание глазами.' })]),
        p.form === 'npd' ? h('div.vd-note.vd-note--info', null, [svg('help'), h('span', { text: 'Самозанятый: можно продавать только собственное производство; подакцизные и маркируемые товары — нельзя (422-ФЗ, ст. 4).' })]) : null,
        photos(p.ph.map(function (x) { return { k: x[0], n: x[1], t: x[2] }; })), h('h3', { style: 'font-size:14px;font-weight:470;margin:12px 0 4px', text: 'Описание' }), h('p.vd-tx2', { style: 'line-height:1.55' }, marked(p.text)),
        kv(p.attrs), acts], { right: h('span.vd-mute', { text: 'ждёт ' + waitT(p.wait_min) }) }));
      if (p.before) pv.appendChild(card('Что изменил продавец', [h('div.vds-diff', null, [h('div', null, [h('h4', { text: 'Название' }), diffWords(p.before.title, p.title)]), h('div', null, [h('h4', { text: 'Описание' }), diffWords(p.before.text, p.text)])])]));
      pv.appendChild(card('Справочник причин отказа', [h('ol', { style: 'margin:0;padding-left:20px;color:var(--tx2);font-size:13px;line-height:1.7' }, reasons.map(function (r) { return h('li', { text: r }); })), h('p.vds-law', { text: 'Запрещено к дистанционной продаже: алкоголь, табак и никотинсодержащая продукция, лекарства без разрешения, оружие (ПП № 2463, п. 4); контрафакт; маркируемые товары без кода маркировки.' })]));
    }
    function decide(ids, a, reason) {
      post('moder_act', { ids: ids.map(Number), act: a, reason: reason || '' }).then(function (j) { toast((a === 'ok' ? 'Одобрено: ' : 'Отклонено: ') + (j.done || ids.length)); sel = {}; if (VD.refreshBadges) VD.refreshBadges(); load(); }).catch(fail);
    }
    function reasonDlg(ids, quick) {
      if (quick != null) { if (reasons[quick]) decide(ids, 'no', reasons[quick]); return; }
      var r = select([['', 'Выберите причину']].concat(reasons.map(function (x) { return [x, x]; })), '', { 'aria-label': 'Причина отказа' });
      var t = ta('', 'Что исправить (необязательно, увидит продавец)', 'Пояснение');
      dialog(ids.length > 1 ? 'Отклонить отмеченные: ' + ids.length : 'Отклонить товар', h('div.vd-stack', null, [field('Причина', r), field('Пояснение', t), h('p.vd-help', { text: 'Причина уйдёт продавцу с кнопкой «Исправить».' })]), [{ t: 'Отмена' }, { t: 'Отклонить', bad: true, fn: function () { if (!r.value) { toast('Выберите причину'); return false; } decide(ids, 'no', r.value + (t.value.trim() ? ': ' + t.value.trim() : '')); } }]);
    }
    function key(e) {
      if (!lst.isConnected) { D.removeEventListener('keydown', key); return; }
      if (e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test((e.target || {}).tagName) || D.querySelector('.vd-ovl')) return;
      var p = items[cur]; if (!p) return;
      var c = e.code;
      if (c === 'KeyJ' || c === 'ArrowDown') { cur = Math.min(items.length - 1, cur + 1); paint(); e.preventDefault(); }
      else if (c === 'KeyK' || c === 'ArrowUp') { cur = Math.max(0, cur - 1); paint(); e.preventDefault(); }
      else if (c === 'KeyA' && p.status === 'moderation') { decide([p.id], 'ok'); e.preventDefault(); }
      else if (c === 'KeyD' && p.status === 'moderation') { reasonDlg([p.id]); e.preventDefault(); }
      else if (c === 'KeyX') { sel[p.id] = !sel[p.id]; paint(); e.preventDefault(); }
      else if (/^Digit[1-9]$/.test(c) && p.status === 'moderation') { reasonDlg([p.id], Number(c.slice(5)) - 1); e.preventDefault(); }
    }
    D.addEventListener('keydown', key);
    load();
  };

  /* ================= 5. Продавцы ================= */
  hint('shop_sellers', 'Продавцы', 'Все продавцы магазина: проверка по ФНС, рейтинг, соблюдение сроков, отмены, жалобы и споры. Меры — строго по Оферте (разд. 12), по шагам и с причиной, которую видит продавец. Обжаловать продавец может за 10 рабочих дней.');
  var LADDER = [['warn', 'Предупреждение', 'Первый шаг. Продавец видит причину и что исправить.'], ['hide_goods', 'Снять товары с показа', 'Указанные товары перестают показываться до исправления.'], ['limit_show', 'Ограничить показ магазина', 'Магазин ниже в выдаче на срок меры (см. «Ранжирование»).'], ['pause_orders', 'Приостановить приём заказов', 'До 30 дней; начатые заказы доводятся до конца.'], ['block', 'Прекратить участие в магазине', 'Крайняя мера; без предупреждения — при угрозе жизни, запрещённых товарах, мошенничестве.']];
  var TEAM = [];   /* [[admin_id, «Менеджер №07 — Роль»]] — приходит с сервера в ответах sellers/seller; ФИО сотрудников не показываем (17.10) */
function teamOpts() { return TEAM.length ? TEAM : [[0, 'Список менеджеров не загружен']]; }
  function meter(v, good, warn) { var k = v >= good ? '' : v >= warn ? '.wait' : '.bad'; return h('span', null, [h('span.vds-meter' + k, { 'aria-hidden': 'true' }, h('i', { style: 'width:' + Math.max(3, Math.min(100, v)) + '%' })), v + ' %']); }
  function sellerSt(s) { return s.st === 'blocked' ? st('bad', 'участие прекращено') : s.st === 'limited' ? st('wait', 'ограничен') : st('on', 'работает'); }
  SCREENS.shop_sellers = function (box, opt) {
    if (opt && opt.id) return sellerPage(box, opt.id, function () { VD.go('shop_sellers'); });
    head(box, 'Продавцы магазина и их качество работы. Выплаты и комиссии продавцов — в «Финансах».', 'shop_sellers', [moneyLink('Выплаты продавцам — в «Финансах»')]);
    var L = listView(box, {
      screen: 'shop_sellers', search: 'Название, город или раздел',
      views: [['all', 'Все', {}], ['attn', 'Требуют внимания', {}], ['verify', 'Ждут проверки', {}], ['limited', 'С ограничениями', {}]],
      filters: [{ k: 'form', t: 'Форма', opts: [['ul', 'организация'], ['ip', 'ИП'], ['npd', 'самозанятый']] }],
      cols: [{ t: 'Продавец', f: function (s) { return t2(s.name, s.form_t + ' · ' + s.city + ' · ' + s.cat); } }, { t: 'Проверка', f: function (s) { return st(s.ver_k, s.ver_t); } },
        { t: 'Рейтинг', f: function (s) { return h('span', null, [stars(s.rating), h('span.vds-t2', { text: String(s.rating).replace('.', ',') + ' · ' + s.rev + ' ' + plural(s.rev, 'отзыв', 'отзыва', 'отзывов') })]); } },
        { t: 'Сроки', f: function (s) { return meter(s.sla, 90, 80); } }, { t: 'Отмены', f: function (s) { return h('span' + (s.cancel > 8 ? '.vds-late' : ''), { text: String(s.cancel).replace('.', ',') + ' %' }); } },
        { t: 'Жалобы / споры', f: function (s) { return h('span' + (s.compl30 >= 5 ? '.vds-late' : ''), { text: s.compl30 + ' / ' + s.disp }); } }, { t: 'Статус', f: sellerSt }, { t: 'Менеджер', f: function (s) { return s.mgr || '—'; } }],
      rowLate: function (s) { return s.sla < 80 || s.compl30 >= 5 || s.st !== 'active'; }, min: 1020,
      load: function (p) { return get('sellers', p).then(function (j) { if (j && Array.isArray(j.team)) TEAM = j.team; return j; }); },
      open: function (s) { sellerPage(box, s.id, function () { clear(box); SCREENS.shop_sellers(box, { view: L.filter.view }); }); },
      mass: [{ t: 'Назначить менеджера', ic: 'users', fn: function (ids, done) { var m = select(teamOpts(), String(teamOpts()[0][0]), { 'aria-label': 'Менеджер' }); dialog('Назначить менеджера: ' + ids.length, h('div.vd-stack', null, [field('Менеджер', m)]), [{ t: 'Отмена' }, { t: 'Назначить', main: true, fn: function () { Promise.all(ids.map(function (id) { return post('seller_act', { id: Number(id), act: 'manager', admin_id: Number(m.value) }); })).then(function () { toast('Менеджер назначен'); done(); }).catch(fail); } }]); } },
        { t: 'Предупредить', ic: 'flag', fn: function (ids, done) { measureDlg(ids, 'warn', done); } }]
    }, opt);
  };
  function measureDlg(ids, kind, done) {
    if (kind !== 'warn' && ROLE !== 'owner' && ROLE !== 'admin') { toast('Ограничивают и прекращают участие Владелец и Администратор'); return; }
    var k = select(LADDER.map(function (x) { return [x[0], x[1]]; }), kind, { 'aria-label': 'Мера' });
    var days = select([['', 'без срока'], ['3', '3 дня'], ['7', '7 дней'], ['14', '14 дней'], ['30', '30 дней']], '7', { 'aria-label': 'Срок' });
    var why = ta('', 'Причина — увидит продавец (от 10 знаков). Пример: «Просрочено 6 из 33 заказов за 30 дней, Оферта п. 6.2, 12.1»', 'Причина');
    var d = h('p.vd-help', { text: LADDER.filter(function (x) { return x[0] === kind; })[0][2] });
    k.addEventListener('change', function () { d.textContent = LADDER.filter(function (x) { return x[0] === k.value; })[0][2]; });
    dialog(ids.length > 1 ? 'Мера к продавцам: ' + ids.length : 'Мера к продавцу', h('div.vd-stack', null, [field('Мера (Оферта, разд. 12)', k), d, field('Срок', days), field('Причина', why), h('p.vds-law', { text: 'Продавец получит уведомление с причиной и кнопкой «Обжаловать» (10 рабочих дней). Штрафов нет. Всё записывается в журнал магазина и в историю продавца.' })]), [{ t: 'Отмена' }, { t: 'Применить', bad: k.value === 'block', main: k.value !== 'block', fn: function () {
      if (why.value.trim().length < 10) { toast('Причина — не короче 10 знаков'); return false; }
      var a = k.value === 'warn' ? 'warn' : k.value === 'block' ? 'block' : 'limit', t = LADDER.filter(function (x) { return x[0] === k.value; })[0][1];
      Promise.all(ids.map(function (id) { return post('seller_act', { id: Number(id), act: a, kind: t, days: Number(days.value) || 0, reason: why.value.trim() }); })).then(function () { toast('Мера применена: ' + t); if (done) done(); }).catch(fail);
    } }]);
  }
  function sellerPage(box, id, back) {
    var body = recPage(box, back, 'Продавец', null, ['загружаем…']);
    get('seller', { id: id }).then(function (s) { if (s && Array.isArray(s.team)) TEAM = s.team;
      body._head.firstChild.textContent = s.name; body._head.appendChild(sellerSt(s)); clear(body._meta); [s.form_t, s.city, s.cat, 'на ВикСейл с ' + s.since].forEach(function (m) { body._meta.appendChild(h('span', { text: m })); });
      function reopen() { sellerPage(box, id, back); }
      body.appendChild(h('div.vds-acts.vds-noprint', { style: 'margin-bottom:12px' }, [
        btn('Предупредить', function () { measureDlg([s.id], 'warn', reopen); }, '.vd-btn--sm', 'flag'),
        btn('Ограничить', function () { measureDlg([s.id], 'pause_orders', reopen); }, '.vd-btn--sm', 'clock'),
        s.st !== 'blocked' ? btn('Прекратить участие', function () { measureDlg([s.id], 'block', reopen); }, '.vd-btn--sm.vd-btn--bad', 'x') : null,
        s.st !== 'active' ? btn('Снять ограничения', function () { var w = ta('', 'Причина снятия (от 10 знаков)', 'Причина'); dialog('Снять ограничения', h('div.vd-stack', null, [w]), [{ t: 'Отмена' }, { t: 'Снять', main: true, fn: function () { if (w.value.trim().length < 10) { toast('Опишите причину'); return false; } act('seller_act', { id: s.id, act: 'unblock', reason: w.value.trim() }, 'Ограничения сняты', reopen); } }]); }, '.vd-btn--sm', 'check') : null,
        (s.ver === 'manual' || s.ver === 'failed' || s.ver === 'pending') ? btn('Проверка: подтвердить', function () { act('seller_act', { id: s.id, act: 'verify_ok' }, 'Продавец проверен', reopen); }, '.vd-btn--sm.vd-btn--main', 'check') : null,
        (s.ver === 'manual' || s.ver === 'pending') ? btn('Проверка: отказать', function () { var w = ta('', 'Что не сходится (ИНН, наименование, статус в ФНС)', 'Причина'); dialog('Отказать в проверке', h('div.vd-stack', null, [w]), [{ t: 'Отмена' }, { t: 'Отказать', bad: true, fn: function () { if (w.value.trim().length < 10) { toast('Опишите причину'); return false; } act('seller_act', { id: s.id, act: 'verify_no', reason: w.value.trim() }, 'Отказ отправлен продавцу', reopen); } }]); }, '.vd-btn--sm', 'x') : null,
        btn('Менеджер', function () { var m = select(teamOpts(), String(s.mgr_id || teamOpts()[0][0]), { 'aria-label': 'Менеджер' }); dialog('Менеджер продавца', h('div.vd-stack', null, [field('Менеджер', m), h('p.vd-help', { text: 'Менеджер получает уведомления о просрочках и жалобах на этого продавца.' })]), [{ t: 'Отмена' }, { t: 'Назначить', main: true, fn: function () { act('seller_act', { id: s.id, act: 'manager', admin_id: Number(m.value) }, 'Менеджер назначен', reopen); } }]); }, '.vd-btn--sm.vd-btn--ghost', 'users'),
        btn('Написать', function () { VD.go('messages', { q: s.name }); }, '.vd-btn--sm.vd-btn--ghost', 'chat')].concat(docBtns('Продавец ' + s.name, function () { return s.name + '\nРейтинг: ' + s.rating + '\nСроки: ' + s.sla + ' %\nЖалоб за 30 дней: ' + s.compl30; }))));
      if (s.limit) body.appendChild(h('div.vd-note.vd-note--bad', null, [svg('clock'), h('span', { text: s.limit })]));
      var tl = h('div.vds-tiles');
      [['Рейтинг', String(s.rating).replace('.', ','), s.rev + ' отзывов', s.rating < 4 ? 'wait' : 'ok', function () { VD.go('shop_reviews', { q: s.name }); }], ['Заказов за 30 дней', fmt(s.orders30), 'по количеству', '', function () { VD.go('shop_orders', { q: s.name, view: 'all' }); }],
        ['Соблюдение сроков', s.sla + ' %', 'подтверждение и отправка', s.sla < 80 ? 'bad' : s.sla < 90 ? 'wait' : 'ok', null], ['Отмены', String(s.cancel).replace('.', ',') + ' %', 'по вине продавца', s.cancel > 8 ? 'bad' : '', null],
        ['Жалобы за 30 дней', fmt(s.compl30), 'на товары и продавца', s.compl30 >= 5 ? 'bad' : '', function () { VD.go('complaints', { q: s.name, view: 'open' }); }], ['Открытые споры', fmt(s.disp), 'возвраты', s.disp ? 'wait' : 'ok', function () { VD.go('shop_disputes', { q: s.name }); }]].forEach(function (x) { tl.appendChild(tile(x[0], x[1], x[2], { tone: x[3], go: x[4] || function () {} })); });
      body.appendChild(tl);
      var g = h('div.vds-g2'), L = h('div.vds-col'), R = h('div.vds-col');
      L.appendChild(card('Заказы продавца', [table([{ t: 'Заказ', k: 'id' }, { t: 'Товар', k: 'title' }, { t: 'Статус', f: oStatus }, { t: '', cls: 'vd-acts', f: function (o) { return btn('Открыть', function () { VD.go('shop_orders', { id: o.id }); }, '.vd-btn--sm'); } }], s.orders || [], { min: 560, empty: 'Заказов нет' })]));
      L.appendChild(card('Споры и жалобы', [table([{ t: 'Что', f: function (x) { return t2(x.id, x.title || x.why); } }, { t: 'Статус', f: function (x) { return st(x.st[0], x.st[1]); } }, { t: '', cls: 'vd-acts', f: function (x) { return btn('Открыть', function () { if (/^R-/.test(x.id)) VD.go('shop_disputes', { id: x.id }); else VD.go('complaints', { id: x.cid }); }, '.vd-btn--sm'); } }], (s.disputes || []).concat((s.complaints || []).map(function (c) { return { id: 'Жалоба № ' + c.id, why: c.why, st: c.st, cid: c.id }; })), { min: 480, empty: 'Споров и жалоб нет' })]));
      var hs = h('ul.vds-tl'); (s.history || []).slice().reverse().forEach(function (e) { hs.appendChild(h('li.' + (/Предупрежд|Ограничен|Приостанов|Прекращ/.test(e.t) ? 'bad' : 'ok'), null, [tx(e.t), h('small', { text: e.at + ' · ' + e.who })])); });
      L.appendChild(card('История мер и событий', [hs]));
      R.appendChild(card('Данные продавца', [kv([['Форма', s.form_t], ['Проверка ФНС', st(s.ver_k, s.ver_t)], ['Товаров', fmt(s.goods)], ['Сотрудников в кабинете', fmt(s.staff)], ['Менеджер ВикСейл', s.mgr || 'не назначен'], ['Реквизиты и счёт', 'скрыты — в «Финансах» (видят Владелец и Бухгалтер)']]), h('p.vds-law', { text: 'Значок «Проверенный продавец» — проверка по ФНС, не гарантия качества. Контакты владельца не показываются в общих разделах (152-ФЗ).' })]));
      R.appendChild(card('Лестница мер (Оферта, разд. 12)', [h('ol', { style: 'margin:0;padding-left:20px;font-size:13px;line-height:1.6;color:var(--tx2)' }, LADDER.map(function (x) { return h('li', null, [h('span', { style: 'color:var(--tx)', text: x[1] }), ' — ' + x[2]]); }))]));
      R.appendChild(card('Последние отзывы', [h('ul.vd-list', null, (s.reviews || []).slice(0, 4).map(function (r) { return h('li', null, [stars(r.rating), h('span.vd-sp', { text: tx(r.text) }), st(r.st[0], r.st[1])]); }))]));
      g.appendChild(L); g.appendChild(R); body.appendChild(g);
    }).catch(function (e) { U.errorBox(body, e); });
  }

  /* ================= 6. Отзывы о товарах (правка shop2 18.10: полный набор действий модератора) ================= */
  hint('shop_reviews', 'Отзывы о товарах', 'Оставить отзыв может только покупатель, получивший заказ, — один на покупку, с меткой «Купил на ВикСейл». Продавец отвечает, но не удаляет и не меняет отзыв. Скрытые не влияют на оценку. Сигналы накрутки считает «Проверка отзывов магазина».');
  hint('shop_signals', 'Сигналы накрутки', 'Баллы 0–100: автор — сотрудник продавца (+100, отзыв скрывается сразу), то же устройство или сеть, что у продавца (+50), 4 и больше отзывов о продавце за час (+30), аккаунту меньше 7 дней (+20). От 50 — уведомление в колокольчик.');
  hint('shop_rev_tools', 'Что может модератор', 'Написать автору или продавцу лично (придёт в «Сообщения», есть шаблоны), предложить ответ ВикСейл под отзывом, попросить автора исправить (3 дня, потом отзыв скрывается), скрыть или вернуть с причиной, отметить «проверено», связать со спором, пометить накрутку, оставить заметку для коллег. Всё пишется в историю отзыва и журнал магазина.');
  hint('shop_rev_public', 'Ответ ВикСейл под отзывом', 'Публичный ответ площадки — только нейтральные факты: покупка подтверждена, отзыв проверен, как открыть возврат или написать в поддержку. Нельзя: спорить с автором, оценивать товар или продавца, писать о мерах к продавцу, о жалобах и жалобщиках, личные данные, суммы, контакты и ссылки на другие сайты. Модератор предлагает текст, публикуют Владелец или Администратор. Подпись — «Ответ ВикСейл»; оценку и место отзыва ответ не меняет. Выключатель — «Этапы и выключатели».');
  hint('shop_rev_fraud', 'Пометка «накрутка»', 'Ставит человек, когда уверен: отзыв написал сотрудник продавца, заказ «самому себе», отзыв за вознаграждение или один человек с разных профилей. Отзыв скрывается и не считается в оценке; продавцу уходит предупреждение по Оферте (п. 9.2); пометку видно в карточке продавца. Снять пометку можно с причиной.');
  hint('shop_rev_hist', 'История отзыва', 'Все действия с отзывом по порядку: кто, когда и что сделал, с причиной. Записи не меняются и не удаляются. Заметки видят только сотрудники.');
  var RST_T = { pending: ['wait', 'на проверке'], published: ['on', 'опубликован'], hidden: ['off', 'скрыт'], rejected: ['bad', 'отклонён'] };
  var RTPL = {
    author: [['Спасибо за отзыв', 'Спасибо, что рассказали о покупке. Отзыв проверен и опубликован — он поможет другим покупателям.'], ['Как вернуть товар', 'Если товар не подошёл или с ним что-то не так — откройте возврат в «Заказы → Вернуть». Не подошёл — 7 дней после получения, брак — в гарантийный срок.'],
      ['Уберите контакты', 'В отзыве есть телефон или ссылка — их публиковать нельзя. Исправьте текст в течение 3 дней, иначе отзыв будет скрыт.'], ['Только о товаре', 'Отзыв должен рассказывать о товаре и покупке. Пожалуйста, уберите то, что к ним не относится.'], ['Без грубых слов', 'Опишите проблему без грубых слов — тогда отзыв увидят другие покупатели. Суть можно оставить.']],
    seller: [['Ответьте покупателю', 'Покупатель оставил отзыв о вашем товаре. Ответьте вежливо и по делу — ответ увидят все покупатели.'], ['Решите проблему', 'В отзыве описана проблема с товаром. Напишите покупателю через заказ и предложите решение: обмен, ремонт или возврат.'],
      ['Ответ без личных данных', 'В вашем ответе есть личные данные покупателя. Уберите их — иначе ответ будет скрыт (152-ФЗ).'], ['Не просите изменить оценку', 'Нельзя просить покупателя изменить или удалить отзыв за скидку, подарок или другую выгоду (Оферта п. 9.2). Повтор — предупреждение.']],
    pub: [['Покупка подтверждена', 'Покупка подтверждена: автор получил этот товар по заказу на ВикСейл. Отзыв проверен модератором.'], ['Как открыть возврат', 'Если с товаром возникла проблема, откройте возврат в разделе «Заказы». Если продавец не ответит за 5 дней — откройте спор, ВикСейл рассмотрит его за 10 дней.'],
      ['Напишите в поддержку', 'Мы видим ваш отзыв. Напишите в поддержку из раздела «Заказы» — поможем разобраться.']],
    hide: [['Контакты в тексте', 'В отзыве телефон, ссылка или другой способ связи вне ВикСейл (правила отзывов).'], ['Оскорбления', 'В отзыве оскорбления или грубые слова (Соглашение п. 10.4.5).'], ['Личные данные', 'В отзыве личные данные другого человека (152-ФЗ).'], ['Не о товаре', 'Отзыв не о товаре и не о покупке (Соглашение п. 10.1).'], ['Накрутка', 'Отзыв оставлен с нарушением правил честных отзывов (Условия п. 11.3).']],
    show: [['Скрыт по ошибке', 'Отзыв скрыт по ошибке: нарушений нет — возвращён.'], ['Автор исправил', 'Автор исправил отзыв — нарушений больше нет.'], ['Жалоба не подтвердилась', 'Жалоба на отзыв не подтвердилась — отзыв возвращён.']],
    edit: [['Уберите контакты', 'Уберите из отзыва телефон, ссылки и мессенджеры — остальное можно оставить.'], ['Уберите грубые слова', 'Перепишите отзыв без грубых слов — суть можно оставить.'], ['Уберите личные данные', 'Уберите из отзыва имя, телефон или адрес продавца или другого человека.'], ['Пишите о товаре', 'Оставьте в отзыве только то, что касается товара и покупки.']] };
  var FRAUD_K = [['staff', 'автор — сотрудник продавца'], ['self', 'заказ «самому себе»'], ['paid', 'отзыв за вознаграждение'], ['multi', 'один человек с разных профилей'], ['other', 'другое (опишите)']];
  var CONTACT_RE = /(\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]?\d{2}[\s-]?\d{2}|@[a-z0-9_]{3,}|https?:\/\/|www\.|\.ru\b|\.com\b/i;
  /* окно «текст с шаблонами»: кнопки-шаблоны заполняют поле; min — минимум знаков; noContacts — запрет контактов и ссылок */
  function tplDlg(title, list, opt, onOk) {
    opt = opt || {};
    var t = ta(opt.val || '', opt.ph || 'Текст (от ' + (opt.min || 10) + ' знаков)', opt.label || 'Текст'), err = h('p.vd-help', { role: 'alert' });
    var tpl = h('div.vds-tpl', null, (list || []).map(function (x) { return btn(x[0], function () { t.value = x[1]; t.focus(); }, '.vd-btn--sm.vd-btn--ghost'); }));
    dialog(title, h('div.vd-stack', null, [list && list.length ? h('p.vd-help', { text: 'Шаблоны — нажмите, текст можно поправить:' }) : null, tpl, t].concat(opt.extra || []).concat([err, opt.note ? h('p.vds-law', { text: opt.note }) : null])), [{ t: 'Отмена' }, { t: opt.ok || 'Отправить', main: !opt.bad, bad: !!opt.bad, fn: function () {
      var v = t.value.trim();
      if (v.length < (opt.min || 10)) { err.textContent = 'Нужно не меньше ' + (opt.min || 10) + ' знаков'; return false; }
      if (opt.noContacts && CONTACT_RE.test(v)) { err.textContent = 'Уберите телефоны, ссылки и @-адреса — в этом тексте их быть не может'; return false; }
      if (opt.noContacts && MONEY_RE.test(v)) { MONEY_RE.lastIndex = 0; err.textContent = 'Уберите суммы — деньги обсуждаются только в «Финансах»'; return false; }
      MONEY_RE.lastIndex = 0; return onOk(v);
    } }]);
  }
  function sigs(r) { var w = h('span.vds-sig'); (r.sig || []).forEach(function (x) { w.appendChild(h('span' + (x[0] === 'bad' ? '.bad' : ''), { text: x[1] })); }); if (!(r.sig || []).length) w.appendChild(h('span.vd-mute', { text: 'нет' })); return w; }
  SCREENS.shop_reviews = function (box, opt) {
    if (opt && opt.id) return reviewPage(box, opt.id, function () { VD.go('shop_reviews'); });
    head(box, 'Модерация отзывов о товарах: ответы автору и продавцу, ответ ВикСейл, просьба исправить, скрыть или вернуть, «проверено», накрутка, заметки и история.', 'shop_reviews');
    var L = listView(box, {
      screen: 'shop_reviews', search: 'Товар, текст, продавец или автор',
      views: [['queue', 'На проверке', {}], ['sus', 'Подозрительные', {}], ['cmp', 'С жалобами', {}], ['edit', 'На исправлении', {}], ['fraud', 'Накрутка', {}], ['published', 'Опубликованы', {}], ['hidden', 'Скрыты и отклонены', {}], ['all', 'Все', {}]],
      filters: [{ k: 'rating', t: 'Оценка', opts: [['5', '5'], ['4', '4'], ['3', '3'], ['2', '2'], ['1', '1']] }, { k: 'checked', t: 'Проверено', opts: [['1', 'проверено'], ['0', 'не проверено']] }],
      cols: [{ t: 'Отзыв', f: function (r) { return h('span', { style: 'display:block;max-width:360px' }, [stars(r.rating), h('span.vds-t1.vds-ell', { text: tx(r.text), title: tx(r.text) })]); } },
        { t: 'Товар · продавец', f: function (r) { return t2(r.title, r.seller); } }, { t: 'Автор', f: function (r) { return t2(r.author, 'Купил на ВикСейл · получен ' + r.received); } },
        { t: 'Сигналы', f: function (r) { return r.score ? h('span', null, [h('span' + (r.score >= 50 ? '.vds-late' : '.vds-soonish'), { text: 'балл ' + r.score }), sigs(r)]) : sigs(r); } },
        { t: 'Жалобы', f: function (r) { return r.complaints.length ? h('span.vds-late', { text: r.complaints.length + ': ' + r.complaints[0].why }) : '—'; } },
        { t: 'Статус', f: function (r) { return h('span', null, [st(RST_T[r.status][0], RST_T[r.status][1]), r.fraud ? h('span.vds-t2.vds-late', { text: 'накрутка' }) : r.checked ? h('span.vds-t2', { text: 'проверено ✓' }) : null, r.edit_req ? h('span.vds-t2', { text: 'ждём исправления' }) : null]); } }],
      rowLate: function (r) { return r.score >= 50 || r.complaints.length > 0; }, min: 1040,
      load: function (p) { return get('reviews', p); },
      open: function (r) { reviewPage(box, r, function () { clear(box); SCREENS.shop_reviews(box, { view: L.filter.view }); }); },
      mass: [{ t: 'Опубликовать', ic: 'check', main: true, fn: function (ids, done) { act('review_act', { ids: ids.map(Number), act: 'publish' }, 'Опубликовано: ' + ids.length, done); } },
        { t: 'Отметить «проверено»', ic: 'check', fn: function (ids, done) { act('review_act', { ids: ids.map(Number), act: 'checked' }, 'Отмечено «проверено»: ' + ids.length, done); } },
        { t: 'Скрыть', ic: 'x', bad: true, fn: function (ids, done) { tplDlg('Скрыть отзывы: ' + ids.length, RTPL.hide, { ok: 'Скрыть', bad: true, min: 5, ph: 'Причина (увидит автор)', note: 'Автор получит уведомление с причиной и может один раз возразить в течение 30 дней.' }, function (v) { act('review_act', { ids: ids.map(Number), act: 'hide', reason: v }, 'Скрыто: ' + ids.length, done); }); } }]
    }, opt);
    box.appendChild(h('div', { style: 'margin-top:14px' }, watchCard(['review_guard', 'automod'])));
  };
  function reviewPage(box, r, back) {
    if (typeof r !== 'object') { get('reviews', { view: 'all' }).then(function (j) { var x = (j.items || []).filter(function (y) { return String(y.id) === String(r); })[0]; if (x) reviewPage(box, x, back); else toast('Отзыв не найден'); }).catch(fail); return; }
    var body = recPage(box, back, 'Отзыв № ' + r.id + ' о «' + r.title + '»', st(RST_T[r.status][0], RST_T[r.status][1]), ['Автор: ' + r.author, 'Оставлен ' + r.at, 'Заказ ' + r.order, r.checked ? 'проверено: ' + r.checked.who + ', ' + r.checked.at : '']);
    var boss = ROLE === 'owner' || ROLE === 'admin';
    function after() { get('reviews', { view: 'all' }).then(function (j) { var x = (j.items || []).filter(function (y) { return y.id === r.id; })[0]; reviewPage(box, x || r, back); }); }
    function A(a, extra, ok) { var b = { ids: [r.id], act: a }; Object.keys(extra || {}).forEach(function (k) { b[k] = extra[k]; }); act('review_act', b, ok || 'Готово', after); }
    /* главные решения */
    body.appendChild(h('div.vds-acts.vds-noprint', { style: 'margin-bottom:12px' }, [
      r.status === 'pending' ? btn('Опубликовать', function () { A('publish'); }, '.vd-btn--sm.vd-btn--main', 'check') : null,
      r.status === 'pending' ? btn('Отклонить', function () { tplDlg('Отклонить отзыв', RTPL.hide, { ok: 'Отклонить', bad: true, ph: 'Причина (увидит автор, от 10 знаков)' }, function (v) { A('reject', { reason: v }, 'Отзыв отклонён'); }); }, '.vd-btn--sm.vd-btn--bad', 'x') : null,
      r.status === 'published' ? btn('Скрыть', function () { tplDlg('Скрыть отзыв', RTPL.hide, { ok: 'Скрыть', bad: true, min: 5, ph: 'Причина (увидит автор)', note: 'Скрытый отзыв не влияет на оценку. Автор может один раз возразить в течение 30 дней.' }, function (v) { A('hide', { reason: v }, 'Отзыв скрыт'); }); }, '.vd-btn--sm', 'x') : null,
      r.status === 'hidden' || r.status === 'rejected' ? btn('Вернуть', function () { tplDlg('Вернуть отзыв на витрину', RTPL.show, { ok: 'Вернуть', min: 5, ph: 'Почему возвращаем (увидит автор)' }, function (v) { A('show', { reason: v }, 'Отзыв возвращён'); }); }, '.vd-btn--sm.vd-btn--main', 'refresh') : null,
      !r.checked ? btn('Проверено', function () { A('checked', null, 'Отмечено «проверено»'); }, '.vd-btn--sm', 'shield') : btn('Снять «проверено»', function () { A('unchecked', null, 'Отметка снята'); }, '.vd-btn--sm.vd-btn--ghost', 'shield'),
      btn('Заказ', function () { VD.go('shop_orders', { id: r.order }); }, '.vd-btn--sm.vd-btn--ghost', 'box'), btn('Продавец', function () { VD.go('shop_sellers', { id: r.seller_id }); }, '.vd-btn--sm.vd-btn--ghost', 'store')]));
    /* инструменты модератора */
    var tools = h('div.vds-tools', null, [
      btn('Написать автору', function () { tplDlg('Личное сообщение автору отзыва', RTPL.author, { ok: 'Отправить', noContacts: true, note: 'Придёт в «Сообщения» автора от имени «Модерация ВикСейл». Текст жалобы и жалобщика не называйте.' }, function (v) { A('msg_author', { text: v }, 'Сообщение автору отправлено'); }); }, '.vd-btn--sm', 'chat'),
      btn('Написать продавцу', function () { tplDlg('Личное сообщение продавцу', RTPL.seller, { ok: 'Отправить', noContacts: true, note: 'Придёт в бизнес-кабинет продавца (раздел «Магазин → Отзывы»). Контакты покупателя не передаются.' }, function (v) { A('msg_seller', { text: v }, 'Сообщение продавцу отправлено'); }); }, '.vd-btn--sm', 'chat'),
      btn(boss ? 'Ответ ВикСейл' : 'Предложить ответ ВикСейл', function () { tplDlg(boss ? 'Ответ ВикСейл под отзывом (публично)' : 'Предложить ответ ВикСейл', RTPL.pub, { ok: boss ? 'Опубликовать' : 'Отправить на согласование', noContacts: true, val: r.pub ? r.pub.text : '', note: 'Только нейтральные факты: без оценок товара и продавца, без мер, жалоб, личных данных, сумм и ссылок. ' + (boss ? 'Ответ появится под отзывом с подписью «Ответ ВикСейл».' : 'Опубликуют Владелец или Администратор — после проверки.') }, function (v) { A(boss ? 'pub_on' : 'pub_draft', { text: v }, boss ? 'Ответ ВикСейл опубликован' : 'Отправлено на согласование'); }); }, '.vd-btn--sm', 'megaphone'),
      btn('Попросить исправить', function () { tplDlg('Попросить автора исправить отзыв', RTPL.edit, { ok: 'Отправить просьбу', noContacts: true, note: 'Автор получит просьбу с пояснением. Не исправит за 3 дня — отзыв будет скрыт автоматически, автор узнает причину.' }, function (v) { A('ask_edit', { text: v }, 'Просьба отправлена: срок 3 дня'); }); }, '.vd-btn--sm', 'pen'),
      !r.fraud ? btn('Пометить накрутку', function () {
        var se = select(FRAUD_K, 'staff', { 'aria-label': 'Что именно' });
        tplDlg('Пометить отзыв как накрутку', null, { ok: 'Пометить и скрыть', bad: true, ph: 'На чём основано решение (от 10 знаков) — видят сотрудники', extra: [field('Что именно', se)], note: 'Отзыв скроется и не будет считаться в оценке; продавцу — предупреждение по Оферте (п. 9.2). Решает человек — сигналы бота только подсказка.' }, function (v) { A('fraud', { kind: se.value, reason: v }, 'Помечено: накрутка, отзыв скрыт'); });
      }, '.vd-btn--sm.vd-btn--bad', 'flag') : btn('Снять пометку «накрутка»', function () { tplDlg('Снять пометку «накрутка»', null, { ok: 'Снять', ph: 'Почему снимаем (от 10 знаков)' }, function (v) { A('fraud_off', { reason: v }, 'Пометка снята'); }); }, '.vd-btn--sm', 'flag'),
      btn('Связать со спором', function () {
        var opts = (r.disputes || []).map(function (d) { return [d, d]; });
        var se = opts.length ? select(opts, opts[0][0], { 'aria-label': 'Спор' }) : input('', { 'aria-label': 'Номер спора', placeholder: 'R-000000-00000', maxlength: '16' });
        dialog('Связать отзыв со спором', h('div.vd-stack', null, [field(opts.length ? 'Спор по этому заказу' : 'Номер спора или возврата', se), h('p.vd-help', { text: 'Связь видна в карточке спора и здесь. Пока спор открыт, отзыв не скрывается по жалобе продавца «неправда» — сначала решение по спору.' })]), [{ t: 'Отмена' }, { t: 'Связать', main: true, fn: function () { if (!/^R-\d{6}-\d{5}$/.test(se.value.trim())) { toast('Номер в виде R-000000-00000'); return false; } A('link_dispute', { ref: se.value.trim() }, 'Связано со спором ' + se.value.trim()); } }]);
      }, '.vd-btn--sm.vd-btn--ghost', 'link'),
      btn('Заметка', function () { tplDlg('Заметка для коллег', null, { ok: 'Сохранить', min: 3, ph: 'Видят только сотрудники', note: 'Автор и продавец заметку не видят. Без личных данных сверх нужного.' }, function (v) { A('note', { text: v }, 'Заметка сохранена'); }); }, '.vd-btn--sm.vd-btn--ghost', 'pen'),
      btn('Предупредить продавца', function () { tplDlg('Предупредить продавца (Оферта п. 9.2, 12.1)', RTPL.seller.slice(2), { ok: 'Предупредить', ph: 'Пояснение — увидит продавец (от 10 знаков)' }, function (v) { A('warn', { reason: v }, 'Предупреждение отправлено'); }); }, '.vd-btn--sm.vd-btn--ghost', 'flag')]);
    body.appendChild(card('Действия модератора', [tools], { q: 'shop_rev_tools' }));
    var g = h('div.vds-g2', { style: 'margin-top:14px' }), L = h('div.vds-col'), R = h('div.vds-col');
    var pubBox = null;
    if (r.pub) {
      pubBox = h('div.vds-side' + (r.pub.state === 'draft' ? '.vds-side--wait' : ''), null, [h('h3', { text: r.pub.state === 'draft' ? 'Ответ ВикСейл — ждёт согласования' : 'Ответ ВикСейл (виден всем)' }), h('p', { text: tx(r.pub.text) }), h('p.vds-t2', { text: (r.pub.state === 'draft' ? 'предложил ' : 'опубликовал ') + r.pub.who + ', ' + r.pub.at }),
        boss ? h('div.vds-acts', null, [r.pub.state === 'draft' ? btn('Опубликовать', function () { A('pub_ok', null, 'Ответ ВикСейл опубликован'); }, '.vd-btn--sm.vd-btn--main', 'check') : null, btn('Убрать ответ', function () { tplDlg('Убрать ответ ВикСейл', null, { ok: 'Убрать', min: 5, ph: 'Почему убираем' }, function (v) { A('pub_del', { reason: v }, 'Ответ убран'); }); }, '.vd-btn--sm.vd-btn--ghost', 'x')]) : null]);
    }
    L.appendChild(card('Текст отзыва', [stars(r.rating), h('p.vd-tx2', { style: 'line-height:1.55;margin:8px 0' }, marked(r.text)), r.auto ? h('div.vd-note.vd-note--bad', null, [svg('filter'), h('span', { text: r.auto })]) : null,
      r.edit_req ? h('div.vd-note.vd-note--info', null, [svg('clock'), h('span', { text: 'Автора попросили исправить: «' + tx(r.edit_req.text) + '». Срок — до ' + r.edit_req.till + ', потом отзыв скроется.' })]) : null,
      r.reply ? h('div.vds-side', null, [h('h3', { text: 'Ответ продавца' }), h('p', { text: tx(r.reply) })]) : h('p.vd-mute', { text: 'Продавец ещё не ответил.' }), pubBox], { q: 'shop_rev_public' }));
    if (r.complaints.length) {
      L.appendChild(card('Жалобы на отзыв', r.complaints.map(function (c) { return h('div.vds-side', { style: 'margin-bottom:8px' }, [h('h3', { text: c.grp + ' → ' + c.why }), h('p', { text: 'Жалуется: ' + c.from + ' · ' + c.at })]); }).concat([h('div.vds-acts', null, [
        btn('Скрыть отзыв', function () { tplDlg('Принять жалобу и скрыть отзыв', RTPL.hide, { ok: 'Скрыть', bad: true }, function (v) { A('cmp_hide', { reason: v }); }); }, '.vd-btn--sm.vd-btn--bad', 'x'),
        btn('Оставить', function () { tplDlg('Отклонить жалобу и оставить отзыв', [['Нарушений нет', 'Отзыв описывает личный опыт покупки и не нарушает правила — оставлен.']], { ok: 'Оставить' }, function (v) { A('cmp_keep', { reason: v }); }); }, '.vd-btn--sm', 'check'),
        btn('Попросить автора исправить', function () { tplDlg('Попросить автора исправить отзыв', RTPL.edit, { ok: 'Отправить просьбу', noContacts: true }, function (v) { A('cmp_edit', { reason: v }); }); }, '.vd-btn--sm.vd-btn--ghost', 'pen')]),
        h('p.vds-law', { text: 'Автор отзыва не видит ни текста жалобы, ни жалобщика; может один раз возразить в течение 30 дней. Жалоба «неправда / не моя вина» сама отзыв не скрывает.' })]), { right: btn('Все жалобы', function () { VD.go('complaints', { view: 'shop' }); }, '.vd-btn--sm.vd-btn--ghost') }));
    }
    var notes = h('div'), hist = h('ol.vds-hist'); U.loading(notes);
    L.appendChild(card('Заметки сотрудников', [notes]));
    L.appendChild(card('История отзыва', [hist], { q: 'shop_rev_hist' }));
    R.appendChild(card('Проверка покупки', [kv([['Заказ', r.order], ['Получен покупателем', r.received + ' ✓'], ['Отзывов на эту покупку', '1 из 1 разрешённого'], ['Метка', 'Купил на ВикСейл'], ['Проверено человеком', r.checked ? r.checked.who + ', ' + r.checked.at : 'ещё нет']])]));
    R.appendChild(card('Связи', [h('ul.vd-list', null, [h('li', null, [st('off', 'заказ'), h('span.vd-sp', { text: r.order }), btn('Открыть', function () { VD.go('shop_orders', { id: r.order }); }, '.vd-btn--sm')]),
      r.dispute ? h('li', null, [st('wait', 'спор'), h('span.vd-sp', { text: r.dispute }), btn('Открыть', function () { VD.go('shop_disputes', { id: r.dispute }); }, '.vd-btn--sm')]) : h('li', null, [st('off', 'спор'), h('span.vd-sp.vd-mute', { text: (r.disputes || []).length ? 'есть спор по заказу — можно связать' : 'споров по заказу нет' })]),
      h('li', null, [st('off', 'продавец'), h('span.vd-sp', { text: r.seller }), btn('Карточка', function () { VD.go('shop_sellers', { id: r.seller_id }); }, '.vd-btn--sm')])])]));
    R.appendChild(card('Сигналы накрутки', [h('p', { style: 'margin:0 0 8px' }, [h('span' + (r.score >= 50 ? '.vds-late' : r.score ? '.vds-soonish' : '.vds-okish'), { text: 'Балл: ' + r.score + ' из 100' })]), sigs(r),
      r.fraud ? h('div.vd-note.vd-note--bad', { style: 'margin-top:8px' }, [svg('flag'), h('span', { text: 'Помечено как накрутка: ' + r.fraud.kind_t + ' — ' + r.fraud.who + ', ' + r.fraud.at })]) : null,
      h('p.vds-law', { text: 'Сигнал — не приговор: решает человек. Сотрудник продавца не может оценивать его товары (Условия, п. 11.3: отзывы за вознаграждение не публикуются).' })], { q: 'shop_signals' }));
    g.appendChild(L); g.appendChild(R); body.appendChild(g);
    get('review_hist', { id: r.id }).then(function (j) {
      clear(notes);
      if (!(j.notes || []).length) notes.appendChild(h('p.vd-mute', { text: 'Заметок нет. «Заметка» — оставить коллегам.' }));
      (j.notes || []).forEach(function (n) { notes.appendChild(h('div.vds-side', { style: 'margin-bottom:6px' }, [h('p', { text: tx(n.t) }), h('p.vds-t2', { text: n.who + ', ' + n.at })])); });
      (j.hist || []).forEach(function (x) { hist.appendChild(h('li', null, [h('span.vds-t2', { text: x.at }), h('span', { text: tx(x.t) }), h('span.vds-t2', { text: x.who })])); });
      if (!(j.hist || []).length) hist.appendChild(h('li', null, h('span.vd-mute', { text: 'Действий ещё не было.' })));
    }).catch(function () { clear(notes).appendChild(h('p.vd-mute', { text: 'История недоступна — обновите страницу.' })); });
  }

  /* ================= 7. Каталог магазина (правка shop2 18.10: раскрытие, фильтры, порядок, иконка, SEO, массово) ================= */
  hint('shop_catalog', 'Каталог магазина', 'Разделы витрины магазина — свои названия ВикСейл, до трёх уровней. Нажмите на раздел — он раскроется, справа появятся настройки. Каждый раздел связан с категорией доски: оттуда берутся характеристики. Без связи раздел не включить; подраздел без своей связи берёт связь родителя; раздел виден, только если включён его корень.');
  hint('shop_cat_flt', 'Характеристики и фильтры', 'Характеристики приходят из категории доски (поля объявлений, пакет 29) — так продавцу не надо заполнять их дважды. Здесь вы выбираете, какие из них показывать покупателю фильтрами на витрине этого раздела, и в каком порядке. Цена, наличие, срок доставки, продавец и оценка — фильтры всегда. Новое поле добавляется в «Поля объявлений».');
  hint('shop_cat_seo', 'SEO раздела', 'Заголовок и описание страницы раздела для поисковиков. Пусто — подставляется общий шаблон из раздела «SEO и продвижение» (пакет 63). Заголовок — до 60 знаков, описание — до 160. Без чужих брендов и обещаний скидок.');
  hint('shop_cat_icon', 'Иконка раздела', 'Значок в меню витрины и на плитке раздела. Берётся из общего набора иконок категорий (пакет 36) — те же картинки, что у категорий доски, единый стиль. По умолчанию — иконка связанной категории доски.');
  SCREENS.shop_catalog = function (box) {
    head(box, 'Дерево разделов витрины: нажмите на раздел — он раскроется. Справа — показ, связь с доской, иконка, порядок, фильтры, SEO; отметьте несколько — массовые действия.', 'shop_catalog');
    var tree = [], site = [], icons = [], cur = null, flt = '', sel = {};
    var canEdit = ROLE === 'owner' || ROLE === 'admin';
    var tb = h('div.vd-card'), pn = h('div.vds-col'), mass = h('div.vds-mass.vds-noprint', { role: 'region', 'aria-label': 'Действия с отмеченными разделами' });
    var s = input('', { type: 'search', placeholder: 'Найти раздел', 'aria-label': 'Найти раздел', cls: 'vd-in' }); s.addEventListener('input', function () { flt = s.value.trim().toLowerCase(); paintTree(); });
    var onlyOn = false;
    box.appendChild(h('div.vds-g2', null, [h('div.vds-col', null, [h('div.vds-bar', null, [s, h('label.vds-swl', null, [sw(false, 'Только включённые', function (v) { onlyOn = v; paintTree(); }), h('span.vd-tx2', { text: 'только включённые' })])]), mass, tb]), pn]));
    function all() { var a = []; tree.forEach(function (n) { a.push([n, null]); n.kids.forEach(function (k) { a.push([k, n]); }); }); return a; }
    function byId(id) { return all().filter(function (x) { return x[0].id === id; })[0]; }
    function load(keep) { U.loading(tb); get('catalog').then(function (j) { tree = j.tree || []; site = j.site || []; icons = j.icons || []; if (keep) cur = (byId(keep) || [null])[0]; paintTree(); paintPanel(); }).catch(function (e) { U.errorBox(tb, e, load); }); }
    var open = {};
    function nFlt(n) { return (n.attrs || []).filter(function (a) { return a.f; }).length; }
    function paintMass() {
      var ids = Object.keys(sel).filter(function (k) { return sel[k]; }).map(Number);
      clear(mass); mass.classList.toggle('is-on', ids.length > 0); if (!ids.length) return;
      function M(op, ok) { act('catalog_act', { act: 'mass', ids: ids, op: op }, ok, function (j) { sel = {}; if (j && j.skipped) toast('Пропущено без связи с доской: ' + j.skipped); load(cur && cur.id); }); }
      mass.appendChild(h('b', { text: 'Отмечено: ' + ids.length }));
      if (canEdit) {
        mass.appendChild(btn('Включить', function () { M('on', 'Включено'); }, '.vd-btn--sm.vd-btn--main', 'check'));
        mass.appendChild(btn('Выключить', function () { M('off', 'Выключено'); }, '.vd-btn--sm', 'x'));
        mass.appendChild(btn('В меню витрины', function () { M('menu_on', 'Показаны в меню'); }, '.vd-btn--sm.vd-btn--ghost', 'menu'));
        mass.appendChild(btn('Убрать из меню', function () { M('menu_off', 'Убраны из меню'); }, '.vd-btn--sm.vd-btn--ghost', 'menu'));
      } else mass.appendChild(h('span.vd-tx2', { text: 'Менять каталог могут Владелец и Администратор' }));
      mass.appendChild(btn('Снять отметки', function () { sel = {}; paintTree(); }, '.vd-btn--sm.vd-btn--ghost'));
    }
    function paintTree() {
      clear(tb);
      var on = tree.filter(function (n) { return n.on; }).length;
      tb.appendChild(h('div.vd-card__h', null, [h('h2', { text: 'Разделы витрины' }), q('shop_catalog'), h('span.vd-sp'), h('span.vd-mute', { text: 'включено ' + on + ' из ' + tree.length })]));
      var ul = h('ul.vds-tree', { role: 'tree', 'aria-label': 'Разделы витрины' });
      tree.forEach(function (n) {
        var kids = n.kids.filter(function (k) { return !flt || k.t.toLowerCase().indexOf(flt) > -1; });
        if (flt && n.t.toLowerCase().indexOf(flt) < 0 && !kids.length) return; if (onlyOn && !n.on) return;
        var isOpen = !!(open[n.id] || flt);
        var li = h('li', { role: 'treeitem', 'aria-expanded': n.kids.length ? (isOpen ? 'true' : 'false') : null });
        li.appendChild(node(n, true));
        if (isOpen && n.kids.length) {
          var sub = h('ul', { role: 'group' }); (flt ? kids : n.kids).forEach(function (k) { if (onlyOn && !k.on) return; sub.appendChild(h('li', { role: 'treeitem' }, node(k, false, n))); });
          if (!flt) sub.appendChild(h('li.vds-tree__sum', null, h('span.vds-t2', { text: n.kids.length + ' ' + plural(n.kids.length, 'подраздел', 'подраздела', 'подразделов') + ' · включено ' + n.kids.filter(function (k) { return k.on; }).length + ' · товаров ' + fmt(n.kids.reduce(function (a, k) { return a + (k.goods || 0); }, 0)) })));
          li.appendChild(sub);
        }
        ul.appendChild(li);
      });
      tb.appendChild(ul); paintMass();
    }
    function ico(n, size) {
      if (n.icon_url) return h('img.vds-ico', { src: n.icon_url, alt: '', width: String(size || 22), height: String(size || 22), loading: 'lazy', decoding: 'async' });
      return h('span.vds-ico.vds-ico--none', { 'aria-hidden': 'true' }, svg('tag'));
    }
    function node(n, root, parent) {
      var cb = h('input.vds-cb', { type: 'checkbox', 'aria-label': 'Отметить раздел ' + n.t }); cb.checked = !!sel[n.id];
      cb.addEventListener('click', function (e) { e.stopPropagation(); sel[n.id] = cb.checked; paintMass(); });
      function choose() { if (cur === n && root && n.kids.length) { open[n.id] = !open[n.id]; paintTree(); return; } cur = n; if (root && n.kids.length) open[n.id] = true; paintTree(); paintPanel(); }   // «Игрушки» → раскрыть и показать настройки; второй щелчок — свернуть
      var d = h('div.vds-node' + (cur === n ? '.is-on' : ''), { tabindex: '0', on: { click: function (e) { if (e.target.closest('.vds-tg,.vsl-switch,.vds-cb')) return; choose(); }, keydown: function (e) { if (e.target !== d) return; if (e.key === 'Enter') choose(); if (e.key === 'ArrowRight' && root) { open[n.id] = true; paintTree(); } if (e.key === 'ArrowLeft' && root) { open[n.id] = false; paintTree(); } } } }, [
        cb, root && n.kids.length ? h('button.vds-tg', { type: 'button', 'aria-label': (open[n.id] ? 'Свернуть ' : 'Развернуть ') + n.t, text: open[n.id] ? '▾' : '▸', on: { click: function () { open[n.id] = !open[n.id]; paintTree(); } } }) : h('span', { style: 'width:24px;display:inline-block' }),
        ico(n), h('span.vds-node__t', { text: n.t }), h('span.vds-t2', { text: (n.goods ? fmt(n.goods) + ' тов.' : 'пусто') + (root && n.kids.length ? ' · ' + n.kids.length + ' подр.' : '') + (nFlt(n) ? ' · ' + nFlt(n) + ' фильтр.' : '') }), n.on ? st('on', 'включён') : st('off', 'выключен')]);
      return d;
    }
    function paintPanel() {
      clear(pn);
      if (!cur) { pn.appendChild(card('Выберите раздел', [h('p.vd-tx2', { text: 'Нажмите на раздел слева — он раскроется, а здесь появятся показ, связь с категорией доски, иконка, порядок, фильтры, SEO, перенос и слияние.' }), h('p.vds-law', { text: 'На запуске включаем минимум: Ремонт и стройка, Электроника, Товары для дома, Бытовая техника, Мебель, Одежда.' })])); return; }
      var n = cur, par = byId(n.id)[1];
      function A(body, ok) { act('catalog_act', body, ok, function () { load(n.id); }); }
      function need() { if (!canEdit) { toast('Менять каталог могут Владелец и Администратор'); return false; } return true; }
      var sibs = par ? par.kids : tree, pos = sibs.indexOf(n);
      pn.appendChild(card(n.t, [
        h('div.vd-swrow', null, [h('div.vd-swrow__t', null, [h('span', { text: 'Показывать на витрине' }), h('small', { text: par && !par.on ? 'Корень «' + par.t + '» выключен — раздел не будет виден' : 'Товаров в разделе: ' + fmt(n.goods) })]), sw(n.on, 'Показывать раздел', function (v, back) { if (!need()) { back(false); return; } post('catalog_act', { id: n.id, act: 'on', on: v }).then(function () { toast(v ? 'Раздел включён' : 'Раздел выключен'); load(n.id); }).catch(function (e) { fail(e); back(false); }); })]),
        h('div.vd-swrow', null, [h('div.vd-swrow__t', null, [h('span', { text: 'В меню витрины' }), h('small', { text: 'Выключено — раздел доступен по ссылке и в поиске, но не в меню' })]), sw(n.menu !== false, 'В меню витрины', function (v, back) { if (!need()) { back(false); return; } post('catalog_act', { id: n.id, act: 'menu', on: v }).then(function () { toast(v ? 'Показан в меню' : 'Убран из меню'); n.menu = v; }).catch(function (e) { fail(e); back(false); }); })]),
        kv([['Связь с категорией доски', n.map || (par && par.map ? 'берёт связь родителя «' + par.t + '»' : 'не связан')], ['Уровень', par ? 'подраздел «' + par.t + '»' : 'раздел первого уровня'], ['Адрес на витрине', n.slug ? '/market/' + n.slug + '/' : '—'],
          ['Порядок', h('span.vds-ord', null, [h('span', { text: 'место ' + (pos + 1) + ' из ' + sibs.length }), btn('Выше', function () { if (need()) A({ id: n.id, act: 'sort', dir: 'up' }, 'Передвинут выше'); }, '.vd-btn--sm.vd-btn--ghost', 'left'), btn('Ниже', function () { if (need()) A({ id: n.id, act: 'sort', dir: 'down' }, 'Передвинут ниже'); }, '.vd-btn--sm.vd-btn--ghost', 'right')])],
          ['Иконка', h('span.vds-ord', null, [ico(n, 32), h('span.vds-t2', { text: n.icon_own ? 'своя' : 'как у категории доски' }), btn('Сменить', function () { if (need()) iconDlg(n); }, '.vd-btn--sm.vd-btn--ghost', 'image')]), 'shop_cat_icon']].map(function (p) { return p.length > 2 ? [p[0], h('span', null, [p[1], q(p[2])])] : p; })),
        h('div.vds-acts', { style: 'margin-top:10px' }, [btn('Связать с категорией', function () { if (!need()) return; var se = select(site.map(function (x) { return [x, x]; }), site[0], { 'aria-label': 'Категория доски', 'data-vs-catpick': 'any', 'data-vs-catpick-src': 'opts' }); dialog('Связать «' + n.t + '»', h('div.vd-stack', null, [field('Категория доски объявлений', se), h('p.vd-help', { text: 'Из категории берутся характеристики, фильтры и форма подачи (пакет 29).' })]), [{ t: 'Отмена' }, { t: 'Связать', main: true, fn: function () { A({ id: n.id, act: 'map', site: se.value }, 'Связь сохранена'); } }]); }, '.vd-btn--sm', 'link'),
          btn('Переименовать', function () { if (!need()) return; var i = input(n.t, { 'aria-label': 'Название раздела', maxlength: '60' }); dialog('Переименовать раздел', h('div.vd-stack', null, [field('Название', i), h('p.vd-help', { text: 'Только свои названия ВикСейл, без чужих брендов.' })]), [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function () { if (i.value.trim().length < 2) return false; A({ id: n.id, act: 'rename', t: i.value.trim() }, 'Переименовано'); } }]); }, '.vd-btn--sm.vd-btn--ghost', 'pen'),
          btn('Перенести', function () { if (need()) pick('Перенести «' + n.t + '» в раздел', 'move', 'Товары и характеристики переедут вместе с разделом.'); }, '.vd-btn--sm.vd-btn--ghost', 'folder'),
          btn('Слить с другим', function () { if (need()) pick('Слить «' + n.t + '» с разделом', 'merge', 'Товары и характеристики перейдут в выбранный раздел, этот раздел исчезнет. Адреса старых страниц перенаправятся.'); }, '.vd-btn--sm.vd-btn--ghost', 'layers')]),
        canEdit ? null : h('p.vds-law', { text: 'Вы видите каталог для работы; менять его могут Владелец и Администратор.' })], { q: 'shop_catalog' }));
      function pick(title, a, note) {
        var opts = all().filter(function (x) { return x[0] !== n && (a === 'merge' || !x[1]); }).map(function (x) { return [String(x[0].id), (x[1] ? x[1].t + ' › ' : '') + x[0].t]; });
        var se = select(opts, opts[0] && opts[0][0], { 'aria-label': 'Раздел' });
        dialog(title, h('div.vd-stack', null, [field('Куда', se), h('p.vd-help', { text: note })]), [{ t: 'Отмена' }, { t: a === 'merge' ? 'Слить' : 'Перенести', main: true, fn: function () { act('catalog_act', { id: n.id, act: a, to: Number(se.value) }, a === 'merge' ? 'Разделы слиты' : 'Раздел перенесён', function () { cur = null; load(); }); } }]);
      }
      function iconDlg(n) {
        var chosen = n.icon || '', grid = h('div.vds-icons', { role: 'radiogroup', 'aria-label': 'Иконка раздела' });
        [['', 'как у категории доски', n.icon_site_url || '']].concat(icons.map(function (x) { return [x.k, x.t, x.url]; })).forEach(function (x) {
          var b = h('button.vds-icons__i' + (x[0] === chosen ? '.is-on' : ''), { type: 'button', role: 'radio', 'aria-checked': x[0] === chosen ? 'true' : 'false', title: x[1], 'aria-label': x[1], on: { click: function () { chosen = x[0]; [].forEach.call(grid.children, function (c) { c.classList.toggle('is-on', c === b); c.setAttribute('aria-checked', c === b ? 'true' : 'false'); }); } } },
            [x[2] ? h('img', { src: x[2], alt: '', width: '40', height: '40', loading: 'lazy', decoding: 'async' }) : h('span.vds-ico.vds-ico--none', null, svg('tag')), h('small', { text: x[1] })]);
          grid.appendChild(b);
        });
        dialog('Иконка раздела «' + n.t + '»', h('div.vd-stack', null, [grid, h('p.vd-help', { text: 'Набор иконок категорий (пакет 36): единый стиль, свои картинки ВикСейл.' })]), [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function () { A({ id: n.id, act: 'icon', icon: chosen }, 'Иконка сохранена'); } }]);
      }
      /* характеристики → фильтры витрины */
      var list = (n.attrs || []).map(function (a) { return { t: a.t, type: a.type, req: a.req, f: !!a.f }; });
      var fbox = h('div');
      function paintF() {
        clear(fbox);
        if (!list.length) { fbox.appendChild(h('p.vd-mute', { text: par && !n.map ? 'Подраздел берёт характеристики родителя «' + par.t + '».' : 'У связанной категории доски пока нет характеристик.' })); return; }
        list.forEach(function (a, i) {
          fbox.appendChild(h('div.vds-fr', null, [h('span.vds-fr__t', null, [a.t, h('small', { text: (a.type || 'список') + (a.req ? ' · обязательная в форме' : '') })]),
            h('label.vds-swl', null, [sw(a.f, 'Фильтр: ' + a.t, function (v, back) { if (!canEdit) { back(false); toast('Менять каталог могут Владелец и Администратор'); return; } a.f = v; dirty(); }), h('span.vd-tx2', { text: 'фильтр' })]),
            h('span.vds-fr__m', null, [btn('↑', function () { if (!canEdit || !i) return; var x = list[i - 1]; list[i - 1] = a; list[i] = x; paintF(); dirty(); }, '.vd-btn--sm.vd-btn--ghost.vd-btn--ic'), btn('↓', function () { if (!canEdit || i === list.length - 1) return; var x = list[i + 1]; list[i + 1] = a; list[i] = x; paintF(); dirty(); }, '.vd-btn--sm.vd-btn--ghost.vd-btn--ic')])]));
          var bs = fbox.lastChild.querySelectorAll('.vds-fr__m button'); bs[0].setAttribute('aria-label', 'Выше: ' + a.t); bs[1].setAttribute('aria-label', 'Ниже: ' + a.t);
        });
      }
      var saveF = btn('Сохранить фильтры', function () { if (!canEdit) return; A({ id: n.id, act: 'filters', list: list.map(function (a) { return { t: a.t, f: a.f }; }) }, 'Фильтры раздела сохранены'); }, '.vd-btn--sm.vd-btn--main', 'check'); saveF.disabled = true;
      function dirty() { saveF.disabled = !canEdit; }
      paintF();
      pn.appendChild(card('Характеристики и фильтры', [fbox, h('div.vds-acts', { style: 'margin-top:10px' }, [saveF, btn('Поля объявлений', function () { VD.go('adfields'); }, '.vd-btn--sm.vd-btn--ghost', 'sliders')]),
        h('p.vds-law', { text: 'Всегда есть фильтры: цена, наличие, срок доставки, продавец, оценка. Цвет и размер — варианты одного товара, а не отдельные товары.' })], { q: 'shop_cat_flt' }));
      /* SEO */
      var se = n.seo || {}, ti = input(se.title || '', { 'aria-label': 'Заголовок страницы', maxlength: '70', placeholder: n.t + ' — купить в магазинах ВикСейл' }), de = ta(se.desc || '', 'Описание для поисковиков (до 160 знаков)', 'Описание страницы'), h1 = input(se.h1 || '', { 'aria-label': 'Заголовок на странице', maxlength: '70', placeholder: n.t });
      var cnt1 = h('small.vd-help'), cnt2 = h('small.vd-help');
      function cc() { cnt1.textContent = ti.value.length + ' из 60' + (ti.value.length > 60 ? ' — длинно, поисковик обрежет' : ''); cnt2.textContent = de.value.length + ' из 160' + (de.value.length > 160 ? ' — длинно' : ''); cnt1.style.color = ti.value.length > 60 ? 'var(--bad-tx)' : ''; cnt2.style.color = de.value.length > 160 ? 'var(--bad-tx)' : ''; }
      ti.addEventListener('input', cc); de.addEventListener('input', cc); de.setAttribute('maxlength', '200'); cc();
      if (!canEdit) { ti.disabled = true; de.disabled = true; h1.disabled = true; }
      pn.appendChild(card('SEO раздела', [h('div.vd-stack', null, [field('Заголовок страницы (title)', ti), cnt1, field('Описание (description)', de), cnt2, field('Заголовок на странице (H1)', h1)]),
        h('div.vds-acts', { style: 'margin-top:10px' }, [canEdit ? btn('Сохранить SEO', function () {
          if (CONTACT_RE.test(ti.value + ' ' + de.value + ' ' + h1.value)) { toast('Без телефонов и ссылок'); return; }
          if (ti.value.length > 70 || de.value.length > 200) { toast('Слишком длинно'); return; }
          A({ id: n.id, act: 'seo', title: ti.value.trim(), desc: de.value.trim(), h1: h1.value.trim() }, 'SEO раздела сохранено');
        }, '.vd-btn--sm.vd-btn--main', 'check') : null, canEdit ? btn('По шаблону', function () { ti.value = n.t + ' — купить в магазинах ВикСейл'; de.value = n.t + ': товары от проверенных продавцов, доставка или самовывоз, возврат по закону. Отзывы только от купивших.'; h1.value = n.t; cc(); }, '.vd-btn--sm.vd-btn--ghost', 'pen') : null,
          btn('SEO и продвижение', function () { VD.go('seo'); }, '.vd-btn--sm.vd-btn--ghost', 'globe')]),
        h('p.vds-law', { text: 'Пусто — берётся шаблон раздела «SEO и продвижение» (пакет 63). Своё название ВикСейл, без чужих брендов и обещаний скидок.' })], { q: 'shop_cat_seo' }));
      if (!par && n.kids.length) pn.appendChild(card('Подразделы', [h('ul.vd-list', null, n.kids.map(function (k) { return h('li', null, [k.on ? st('on', 'вкл') : st('off', 'выкл'), h('span.vd-sp', null, [h('span.vds-t1', { text: k.t }), h('span.vds-t2', { text: (k.goods ? fmt(k.goods) + ' тов.' : 'пусто') + (nFlt(k) ? ' · фильтров ' + nFlt(k) : '') })]), btn('Открыть', function () { cur = k; open[n.id] = true; paintTree(); paintPanel(); }, '.vd-btn--sm')]); }))]));
    }
    load();
  };

  /* ================= 8. Документы магазина ================= */
  hint('shop_docs', 'Документы магазина', 'Действующие редакции документов магазина и запланированные новые. Новая редакция: для покупателей — не раньше чем через 7 дней, для продавцов — через 15 дней, существенные изменения — через 45 дней. Текст редакции готовится в редакторе согласий (пакет 49).');
  var DOC_FILE = { 'shop-terms': '01_Условия_покупки_и_возврата', 'shop-seller-offer': '02_Оферта_для_продавцов', 'shop-ranking': '03_Правила_ранжирования', 'return-blank': '01_Условия_покупки_и_возврата' };
  SCREENS.shop_docs = function (box) {
    head(box, 'Оферта, правила продажи и ранжирования, акты продавцам. Открыть, скачать, напечатать, отправить на почту.', 'shop_docs');
    var body = h('div.vds'); box.appendChild(body); U.loading(body);
    get('docs').then(function (j) {
      clear(body);
      (j.items || []).forEach(function (d) {
        var base = VD.demo && DOC_FILE[d.k] ? '../../55_Интернет-магазин ВикСейл/4_Документы и правки правил/' + DOC_FILE[d.k] : '';
        var pdf = base ? encodeURI(base + '.pdf') : d.url || '', txt = base ? encodeURI(base + '.txt') : '';
        var acts = [
          pdf ? h('a.vd-btn.vd-btn--sm', { href: pdf, target: '_blank', rel: 'noopener noreferrer' }, [svg('ext'), 'Открыть']) : btn('Открыть', function () { if (d.acts) { if (finOk()) VD.go('acc'); else toast('Акты с суммами — в «Финансах» (Владелец и Бухгалтер)'); } }, '.vd-btn--sm', 'ext'),
          pdf ? h('a.vd-btn.vd-btn--sm', { href: pdf, download: '' }, [svg('upload'), 'Скачать PDF']) : null,
          txt ? h('a.vd-btn.vd-btn--sm.vd-btn--ghost', { href: txt, download: '' }, [svg('doc'), 'Текст TXT']) : null,
          btn('Печать', function () { if (pdf) { var w = window.open(pdf, '_blank', 'noopener'); if (!w) toast('Разрешите всплывающие окна — или нажмите «Открыть» и напечатайте'); } else printRec(); }, '.vd-btn--sm.vd-btn--ghost', 'doc'),
          btn('Отправить', function () { mailRec(d.t, d.t, d.url ? [{ t: d.t, url: 'https://viksale.ru' + d.url }] : []); }, '.vd-btn--sm.vd-btn--ghost', 'mail'),
          !d.acts && ROLE === 'owner' ? btn('Новая редакция', function () { edDlg(d); }, '.vd-btn--sm', 'pen') : null];
        body.appendChild(card(d.t, [kv([['Для кого', d.who], ['Действует', d.ver], ['Новая редакция', d.next || 'не запланирована'], ['Основание', d.law], d.min ? ['Вступление новой редакции', d.min] : null]), h('div.vds-acts', { style: 'margin-top:12px' }, acts)], d.acts ? { right: moneyLink('Суммы актов — в «Финансах»') } : null));
      });
    }).catch(function (e) { U.errorBox(body, e); });
    function edDlg(d) {
      var min = d.k === 'shop-terms' ? 7 : 15;
      var kind = select([['regular', 'обычное изменение'], ['major', 'существенное (за 45 дней)']], 'regular', { 'aria-label': 'Вид изменения' });
      var dt = new Date(Date.now() + min * 864e5), di = input(dt.toISOString().slice(0, 10), { type: 'date', 'aria-label': 'Дата вступления' });
      var sm = ta('', 'Что меняется — кратко, для уведомления (от 10 знаков)', 'Что меняется');
      dialog('Новая редакция: ' + d.t, h('div.vd-stack', null, [field('Вид', kind), field('Вступает в силу', di, 'Не раньше чем через ' + min + ' дней; существенное — через 45'), field('Что меняется', sm), h('p.vds-law', { text: 'После публикации ' + d.who + ' получат уведомление. Прежняя редакция и согласия хранятся 5 лет (архив пакета 49).' })]), [{ t: 'Отмена' }, { t: 'Опубликовать и уведомить', main: true, fn: function () {
        var need = kind.value === 'major' ? 45 : min, ok = new Date(di.value) - Date.now() >= (need - 1) * 864e5;
        if (!ok) { toast('Слишком рано: не раньше чем через ' + need + ' дней'); return false; }
        if (sm.value.trim().length < 10) { toast('Опишите изменения'); return false; }
        act('doc_act', { k: d.k, kind: kind.value, date: di.value.split('-').reverse().join('.'), summary: sm.value.trim() }, 'Редакция запланирована, уведомления уйдут', function () { VD.go('shop_docs'); });
      } }]);
    }
  };

  /* ================= 9. Ранжирование (правка shop2 18.10: 11 факторов, «?» у каждого, «почему этот товар здесь», разнообразие, рекомендации) ================= */
  hint('shop_rank', 'Ранжирование', 'Порядок товаров в обычной выдаче магазина. Деньги на него не влияют, индивидуальных условий показа нет. Платные места — отдельные позиции с пометкой «Реклама». Новые веса вступают через 45 дней после публикации новой редакции «Правил ранжирования» — её видят все (ст. 10.2-2 149-ФЗ).');
  hint('shop_rank_why', 'Почему этот товар здесь', 'Нажмите на товар в предпросмотре: видно, сколько баллов он набрал по каждому фактору, какие правила его сдвинули (нет в наличии, понижение мерой, разнообразие продавцов). Такое же объяснение продавец видит в кабинете — без чужих данных.');
  hint('shop_rank_div', 'Разнообразие продавцов', 'В первой двадцатке выдачи подряд может стоять не больше указанного числа товаров одного продавца — следующие сдвигаются ниже. Так крупный продавец не занимает всю страницу, а покупатель видит выбор.');
  hint('shop_rank_pers', 'Персональные рекомендации', 'Закон (ст. 10.2-2 149-ФЗ): если сайт подбирает товары под человека, правила подбора должны быть опубликованы, а человек — знать, какие данные используются. Сейчас обычная выдача одинакова для всех в городе; блок «Рекомендуем» — общий для города. Персональный подбор включается отдельным выключателем только после публикации правил; в нём не используются данные о здоровье, взглядах и т. п., а человек может отключить подбор в «Настройках».');
  var FACT = [
    ['match', 'Совпадение с запросом', 'Название, характеристики и раздел совпадают с тем, что ищут.', 'Сравниваем слова запроса с названием, характеристиками и разделом товара. Синонимы и опечатки учитываются. Повтор слов в названии не помогает — считается один раз.'],
    ['stock', 'Наличие', 'Товары в наличии выше; нет в наличии — в конце.', 'Остаток из карточки продавца. Ноль — товар уходит в конец выдачи независимо от остальных баллов. Ложное «в наличии» ловит доля отмен.'],
    ['delivery', 'Срок доставки в город', 'Чем быстрее покупатель получит товар — тем выше.', 'Срок отправки продавца + срок службы доставки до города покупателя (пакет 61). Самовывоз в том же городе — максимум.'],
    ['rating', 'Оценки покупателей', 'Только при 5+ оценках и только от купивших.', 'Средняя оценка товара; скрытые отзывы и отзывы с пометкой «накрутка» не считаются. Меньше 5 оценок — фактор нейтральный (50 баллов), чтобы новые товары не проигрывали.'],
    ['card', 'Качество карточки', 'Фото, характеристики, понятное описание.', 'Есть ли 3+ фото без водяных знаков и контактов, заполнены ли обязательные характеристики раздела, есть ли описание от 300 знаков. Не про красоту — про полноту.'],
    ['seller_sla', 'Продавец соблюдает сроки', 'Доля заказов, подтверждённых вовремя, за 30 дней.', 'Сколько заказов продавец подтвердил за 24 часа и отправил в обещанный срок. Меньше 5 заказов — нейтрально.'],
    ['reply', 'Скорость ответа продавца', 'Как быстро продавец отвечает на вопросы и сообщения.', 'Среднее время первого ответа на вопрос о товаре или сообщение по заказу за 30 дней (ночь 23–8 по местному времени не считается).'],
    ['cancel', 'Мало отмен', 'Чем реже продавец отменяет заказы — тем выше.', 'Доля заказов, отменённых продавцом (не покупателем) за 30 дней. Отмена «нет в наличии» — самый частый случай.'],
    ['returns', 'Мало возвратов и споров', 'Возвраты по браку и проигранные споры снижают.', 'Доля возвратов «брак», «не то прислали», «повреждён» и споров, решённых в пользу покупателя, за 90 дней. Возвраты «не подошёл / передумал» не считаются — это право покупателя.'],
    ['price', 'Цена среди похожих', 'Честная цена относительно похожих товаров раздела.', 'Сравниваем цену с похожими товарами того же раздела и характеристик — без чисел на экране. Скачок цены перед скидкой (честная скидка: цена держалась 14 из 60 дней) — фактор обнуляется. Реклама и платные услуги не влияют.'],
    ['fresh', 'Свежесть карточки', 'Новые и обновлённые товары — немного выше.', 'Новый товар получает небольшой плюс на 14 дней; обновление цены или фото без изменений по сути свежесть не продлевает.']];
  FACT.forEach(function (f) { hint('rank_' + f[0], f[1], f[3]); });
  var FDEF = { match: 25, stock: 15, delivery: 12, rating: 12, card: 10, seller_sla: 6, reply: 5, cancel: 5, returns: 4, price: 3, fresh: 3 };
  var SAMPLE = [
    ['Дрель-шуруповёрт 18 В', 'tool', 'ООО «СеверСтрой»', { match: 90, stock: 100, delivery: 70, rating: 92, card: 85, seller_sla: 97, reply: 90, cancel: 98, returns: 95, price: 70, fresh: 40 }],
    ['Перфоратор SDS-plus', 'tool', 'ИП Ковалёв А. С.', { match: 80, stock: 100, delivery: 90, rating: 85, card: 70, seller_sla: 92, reply: 75, cancel: 96, returns: 90, price: 60, fresh: 90 }],
    ['Шуруповёрт 12 В компактный', 'tool', 'ООО «СеверСтрой»', { match: 85, stock: 0, delivery: 60, rating: 95, card: 90, seller_sla: 100, reply: 90, cancel: 98, returns: 95, price: 80, fresh: 60 }],
    ['Набор бит 32 шт.', 'box', 'ООО «СеверСтрой»', { match: 55, stock: 100, delivery: 95, rating: 70, card: 60, seller_sla: 97, reply: 90, cancel: 98, returns: 95, price: 85, fresh: 30 }],
    ['Дрель ударная 750 Вт', 'tool', 'ООО «ТехноДом»', { match: 88, stock: 100, delivery: 40, rating: 60, card: 55, seller_sla: 64, reply: 40, cancel: 70, returns: 60, price: 75, fresh: 70 }, 'down'],
    ['Аккумулятор 18 В 4 А·ч', 'bulb', 'ООО «СеверСтрой»', { match: 60, stock: 100, delivery: 80, rating: 88, card: 80, seller_sla: 97, reply: 90, cancel: 98, returns: 95, price: 65, fresh: 20 }],
    ['Дрель-миксер для смесей', 'tool', 'ООО «СеверСтрой»', { match: 70, stock: 100, delivery: 75, rating: 50, card: 75, seller_sla: 97, reply: 90, cancel: 98, returns: 95, price: 60, fresh: 85 }],
    ['Сверлильный станок настольный', 'tool', 'ИП Гасанов Р. М.', { match: 65, stock: 100, delivery: 50, rating: 50, card: 40, seller_sla: 86, reply: 60, cancel: 90, returns: 85, price: 90, fresh: 95 }]];
  function rankCalc(w, div) {
    var list = SAMPLE.map(function (p, i) { var parts = FACT.map(function (f) { return [f, p[3][f[0]] || 0, w[f[0]] || 0, (w[f[0]] || 0) * (p[3][f[0]] || 0) / 100]; }); var base = parts.reduce(function (a, x) { return a + x[3]; }, 0); var sc = p[4] === 'down' ? base / 2 : base; return { p: p, i: i, parts: parts, base: base, score: sc, rules: [] }; });
    list.forEach(function (x) { if (x.p[4] === 'down') x.rules.push('Понижение мерой по Оферте (разд. 12): балл × 0,5 до срока меры.'); if (!x.p[3].stock) x.rules.push('Нет в наличии — в конец выдачи, какими бы ни были баллы.'); });
    list.sort(function (a, b) { var sa = a.p[3].stock ? 1 : 0, sb = b.p[3].stock ? 1 : 0; if (sa !== sb) return sb - sa; return b.score - a.score; });
    if (div > 0) {                                                                              // разнообразие: не больше div подряд от одного продавца
      for (var k = 0; k < list.length; k++) {
        var run = 1; for (var m = k - 1; m >= 0 && list[m].p[2] === list[k].p[2]; m--) run++;
        if (run > div && list[k].p[3].stock) { for (var t = k + 1; t < list.length; t++) if (list[t].p[2] !== list[k].p[2] && list[t].p[3].stock) { var x = list.splice(t, 1)[0]; list.splice(k, 0, x); list[k + 1].rules.push('Разнообразие: подряд было уже ' + div + ' товара этого продавца — сдвинут на одно место ниже.'); break; } }
      }
    }
    return list;
  }
  function whyDlg(x, pos, total) {
    var mx = Math.max.apply(null, x.parts.map(function (p) { return p[3]; }).concat([1]));
    var rows = x.parts.slice().sort(function (a, b) { return b[3] - a[3]; }).map(function (p) {
      return h('div.vds-why__r', null, [h('span', null, [p[0][1], h('small', { text: 'оценка ' + Math.round(p[1]) + ' из 100 × вес ' + p[2] })]), h('div.vds-fun__b', { role: 'img', 'aria-label': p[0][1] + ': ' + p[3].toFixed(1) + ' балла' }, h('i', { style: 'width:' + Math.max(2, Math.round(p[3] / mx * 100)) + '%' })), h('b', { text: '+' + p[3].toFixed(1).replace('.', ',') })]);
    });
    dialog('Почему «' + x.p[0] + '» на ' + pos + '-м месте', h('div.vd-stack', null, [h('p.vd-tx2', { text: 'Итог: ' + x.score.toFixed(1).replace('.', ',') + ' балла' + (x.score !== x.base ? ' (до понижения ' + x.base.toFixed(1).replace('.', ',') + ')' : '') + ' · место ' + pos + ' из ' + total + ' · продавец ' + x.p[2] }), h('div.vds-why', null, rows),
      x.rules.length ? h('div.vd-note.vd-note--info', null, [svg('sliders'), h('span', { text: x.rules.join(' ') })]) : h('p.vds-law', { text: 'Особых правил к товару не применялось.' }),
      h('p.vds-law', { text: 'Реклама, платные услуги и личные договорённости на место в обычной выдаче не влияют. Продавец видит такое же объяснение о своём товаре в кабинете (без данных других продавцов).' })]), [{ t: 'Понятно' }]);
  }
  SCREENS.shop_rank = function (box) {
    head(box, 'Факторы порядка выдачи простыми словами («?» у каждого), живой предпросмотр с «почему этот товар здесь», поправки с причиной и защита от накруток.', 'shop_rank');
    var body = h('div.vds'); box.appendChild(body); U.loading(body);
    get('rank').then(function (R) {
      clear(body); var w = {}; FACT.forEach(function (f) { w[f[0]] = R.w && R.w[f[0]] != null ? Number(R.w[f[0]]) : FDEF[f[0]]; });
      var div = R.div != null ? Number(R.div) : 3;
      var sum = h('b'), list = h('div'), serp = h('ol.vds-serp', { 'aria-live': 'polite', 'aria-label': 'Предпросмотр выдачи' });
      FACT.forEach(function (f) {
        var val = h('b', { text: w[f[0]] }), r = h('input', { type: 'range', min: '0', max: '60', step: '1', value: String(w[f[0]]), 'aria-label': f[1] });
        r.addEventListener('input', function () { w[f[0]] = Number(r.value); val.textContent = r.value; upd(); });
        if (ROLE !== 'owner') r.disabled = true;
        list.appendChild(h('div.vds-w', null, [h('span', null, [h('span.vds-w__t', null, [f[1], q('rank_' + f[0], 'Как считается: ' + f[1])]), h('small', { text: f[2] })]), r, val]));
      });
      var dv = select([['0', 'без ограничения'], ['2', 'не больше 2 подряд'], ['3', 'не больше 3 подряд'], ['4', 'не больше 4 подряд']], String(div), { 'aria-label': 'Разнообразие продавцов' });
      dv.addEventListener('change', function () { div = Number(dv.value); upd(); }); if (ROLE !== 'owner') dv.disabled = true;
      function upd() {
        var t = 0; Object.keys(w).forEach(function (k) { t += w[k]; }); sum.textContent = 'Сумма весов: ' + t + (t === 100 ? ' — хорошо' : ' — должна быть 100'); sum.style.color = t === 100 ? 'var(--ok-tx)' : 'var(--bad-tx)';
        clear(serp); var L = rankCalc(w, div);
        L.forEach(function (x, i) {
          serp.appendChild(h('li', null, [h('button.vds-serp__b', { type: 'button', 'aria-label': 'Почему здесь: ' + x.p[0], on: { click: function () { whyDlg(x, i + 1, L.length); } } }, [ph(x.p[1], x.i, x.p[0]), h('span.vds-serp__t', null, [h('span.vds-t1', { text: x.p[0] + (x.p[3].stock ? '' : ' (нет в наличии)') }), h('span.vds-t2', { text: x.p[2] + (x.p[4] === 'down' ? ' · понижен мерой' : '') + (x.rules.some(function (r) { return r.indexOf('Разнообразие') === 0; }) ? ' · сдвинут: разнообразие' : '') })]), h('span.vds-t2', { text: 'балл ' + Math.round(x.score) }), h('span.vds-serp__why', { text: 'почему?' })])]));
        });
      }
      var save = btn('Сохранить — вступит через 45 дней', function () {
        var t = 0; Object.keys(w).forEach(function (k) { t += w[k]; }); if (t !== 100) { toast('Сумма весов должна быть 100'); return; }
        var ch = FACT.filter(function (f) { return Number(R.w && R.w[f[0]] != null ? R.w[f[0]] : FDEF[f[0]]) !== w[f[0]]; }).map(function (f) { return f[1] + ': ' + (R.w && R.w[f[0]] != null ? R.w[f[0]] : FDEF[f[0]]) + ' → ' + w[f[0]]; });
        if (div !== (R.div != null ? Number(R.div) : 3)) ch.push('Разнообразие: ' + (R.div != null ? R.div : 3) + ' → ' + div);
        dialog('Новые правила выдачи', h('div.vd-stack', null, [ch.length ? h('ul.vds-chg', null, ch.map(function (c) { return h('li', { text: c }); })) : h('p.vd-tx2', { text: 'Изменений нет.' }), h('p.vd-tx2', { text: 'Будет опубликована новая редакция «Правил ранжирования»; продавцы и покупатели увидят её сразу, веса вступят через 45 дней. Подтверждение — код из письма.' })]), [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function () { if (!ch.length) return; act('rank_act', { act: 'weights', w: w, div: div }, 'Новые правила выдачи запланированы', function () { VD.go('shop_rank'); }); } }]);
      }, '.vd-btn--main', 'check');
      if (ROLE !== 'owner') { save.disabled = true; save.title = 'Веса меняет только Владелец'; }
      var g = h('div.vds-g2');
      g.appendChild(card('Факторы и веса', [list, h('div.vds-w', null, [h('span', null, [h('span.vds-w__t', null, ['Разнообразие продавцов', q('shop_rank_div')]), h('small', { text: 'правило поверх весов' })]), dv, h('span')]),
        h('div.vds-row', { style: 'display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:12px' }, [sum, h('span', { style: 'flex:1' }), save]), R.pending ? h('div.vd-note.vd-note--info', { style: 'margin:12px 0 0' }, [svg('clock'), h('span', { text: 'Новые веса вступят ' + R.pending.from })]) : null,
        ROLE !== 'owner' ? h('p.vds-law', { text: 'Двигать ползунки для пробы можно; сохранить новые веса может только Владелец.' }) : null], { q: 'shop_rank' }));
      g.appendChild(card('Предпросмотр: запрос «дрель», Красноярск', [serp, h('p.vds-law', { text: 'Нажмите на товар — «почему он здесь». Пример на восьми товарах: двигайте ползунки и смотрите, как меняется порядок. Рекламные места в обычную выдачу не входят.' })], { q: 'shop_rank_why' }));
      body.appendChild(g); upd();
      var rules = h('ul', { style: 'margin:0;padding-left:20px;color:var(--tx2);font-size:13px;line-height:1.7' }, ['нет в наличии — всегда в конце;', 'понижение мерой по Оферте (разд. 12) — балл × 0,5 до срока меры, продавец видит причину;', 'разнообразие продавцов — не больше выбранного числа подряд;', 'оценка — только от купивших и при 5+ оценках; накрутка и скрытые отзывы не считаются;', 'цена — только сравнение с похожими, чисел на экране нет; скачок цены перед скидкой обнуляет фактор;', 'обычная выдача одинакова для всех покупателей города — без персонального подбора;', 'реклама — отдельные места с пометкой «Реклама», в обычный порядок не входит.'].map(function (x) { return h('li', { text: x }); }));
      var pers = R.personal || {};
      var g2 = h('div.vds-g2e', { style: 'margin-top:14px' });
      g2.appendChild(card('Правила поверх весов', [rules]));
      g2.appendChild(card('Персональные рекомендации', [h('p', { style: 'margin:0 0 8px' }, [pers.on ? st('on', 'включены') : st('off', 'выключены'), ' ', h('span.vd-tx2', { text: pers.on ? 'Подбор в блоке «Рекомендуем» по просмотрам и покупкам на ВикСейл.' : 'Обычная выдача и «Рекомендуем» — общие для города.' })]),
        h('p.vds-law', { text: 'Включение — выключатель «Персональные рекомендации» (Этапы и выключатели), только Владелец и только после публикации правил рекомендаций (ст. 10.2-2 149-ФЗ). Человек может отключить подбор в «Настройках».' }),
        h('div.vds-acts', { style: 'margin-top:8px' }, [btn('Этапы и выключатели', function () { VD.go('shop_flags'); }, '.vd-btn--sm', 'power'), btn('Правила ранжирования', function () { VD.go('shop_docs'); }, '.vd-btn--sm.vd-btn--ghost', 'doc')])], { q: 'shop_rank_pers' }));
      body.appendChild(g2);
      var adj = h('div');
      function paintAdj() {
        clear(adj).appendChild(table([{ t: 'Когда', k: 'at' }, { t: 'Что', k: 'what' }, { t: 'Поправка', f: function (a) { return a.kind === 'down' ? st('wait', 'понижение') : st('on', 'исправление ошибки'); } }, { t: 'До', f: function (a) { return a.till || 'бессрочно'; } }, { t: 'Причина', k: 'why' }, { t: 'Кто', k: 'who' },
          { t: '', cls: 'vd-acts', f: function (a) { return ROLE === 'owner' ? btn('Снять', function () { act('rank_act', { act: 'adj_del', id: a.id }, 'Поправка снята', function () { R.adj = R.adj.filter(function (x) { return x.id !== a.id; }); paintAdj(); }); }, '.vd-btn--sm.vd-btn--ghost') : ''; } }], R.adj, { min: 900, empty: 'Поправок нет' }));
      }
      paintAdj();
      body.appendChild(h('div', { style: 'margin-top:14px' }, card('Ручные поправки выдачи', [h('p.vds-law', { style: 'margin:0 0 10px', text: 'Платных и «индивидуальных» поднятий нет (Правила ранжирования). Разрешены только: понижение как мера к продавцу по Оферте (разд. 12) — со сроком; исправление ошибки (вернуть позицию, испорченную сбоем). Каждая поправка — с причиной, в журнале и видна продавцу.' }), adj,
        ROLE === 'owner' ? h('div.vds-acts', { style: 'margin-top:10px' }, [btn('Добавить поправку', function () {
          var what = input('', { 'aria-label': 'Товар или продавец', placeholder: 'Товар или продавец', maxlength: '80' });
          var kind = select([['down', 'Понизить (мера по Оферте, разд. 12)'], ['restore', 'Исправить ошибку (вернуть позицию)']], 'down', { 'aria-label': 'Вид поправки' });
          var days = select([['7', '7 дней'], ['14', '14 дней'], ['30', '30 дней'], ['', 'без срока']], '14', { 'aria-label': 'Срок' });
          var why = ta('', 'Причина (от 10 знаков) — увидит продавец', 'Причина');
          dialog('Поправка выдачи', h('div.vd-stack', null, [field('Что', what), field('Вид', kind), field('Срок', days), field('Причина', why)]), [{ t: 'Отмена' }, { t: 'Добавить', main: true, fn: function () { if (what.value.trim().length < 2 || why.value.trim().length < 10) { toast('Заполните «что» и причину'); return false; } act('rank_act', { act: 'adj', what: what.value.trim(), kind: kind.value, days: days.value, why: why.value.trim() }, 'Поправка добавлена', function () { VD.go('shop_rank'); }); } }]);
        }, '.vd-btn--sm', 'plus')]) : null])));
      var gd = R.guard || {};
      body.appendChild(h('div', { style: 'margin-top:14px' }, card('Защита от накруток', [h('div.vds-tiles', null, [tile('Скрыто фейковых отзывов', fmt(gd.fake_reviews), 'за 30 дней', { go: function () { VD.go('shop_reviews', { view: 'fraud' }); } }), tile('Скачков цены перед скидкой', fmt(gd.price_jump), 'зачёркнутая цена не показана', { go: function () { VD.go('shop_moder'); } }), tile('Заказов «самому себе»', fmt(gd.self_orders), 'не учтены в рейтинге', { go: function () { VD.go('shop_orders', { view: 'all' }); } }), tile('Заблокировано попыток', fmt(gd.blocked), 'накрутка оценок', { go: function () { VD.go('shop_log', { q: 'накрут' }); } })]),
        h('ul', { style: 'margin:0;padding-left:20px;color:var(--tx2);font-size:13px;line-height:1.7' }, ['оценка в ранге — только от купивших и только при 5+ оценках; скрытые и «накрутка» не считаются;', 'баллы подозрительности отзывов (сотрудник продавца, одно устройство, всплеск, новый аккаунт);', 'честная скидка: цена должна держаться 14 из 60 дней, иначе зачёркнутая цена не показывается;', 'заказы с того же устройства или сети, что у продавца, в рейтинг и в «мало отмен» не идут;', 'быстрые ответы шаблоном «ок» без сути в «скорость ответа» не засчитываются.'].map(function (x) { return h('li', { text: x }); }))])));
    }).catch(function (e) { U.errorBox(body, e); });
  };

  /* ================= 10. Этапы и выключатели (правка shop2 18.10: простыми словами, «что изменится», «?» у каждого выключателя) ================= */
  hint('shop_stage', 'Этапы магазина', 'Этап 1 — только доска объявлений. Этап 2 — заказы без денег: покупатель и продавец договариваются об оплате при получении, ВикСейл ведёт заказ, сроки и споры. Этап 3 — оплата товаров через ВикСейл: деньги покупателя ждут на отдельном счёте магазина и уходят продавцу после получения. Сменить этап может только Владелец, с кодом из письма.');
  hint('shop_flags_q', 'Выключатели магазина', 'Каждый выключатель включает или прячет одну возможность магазина для всех покупателей и продавцов сразу. Нажмите «?» у строки — что именно изменится. Переключение спрашивает подтверждение и пишется в журнал магазина и журнал Владельца.');
  var STG = [
    [1, 'Этап 1 — только доска', 'Магазина нет: работают объявления и переписка. Кнопки «Купить» скрыты.', ['доска объявлений и переписка', 'отзывы о продавцах', 'жалобы'],
      { buyer: 'Видит только объявления; договаривается с продавцом в чате.', seller: 'Подаёт объявления; витрины и заказов нет.', staff: 'Модерация объявлений и жалобы.' }],
    [2, 'Этап 2 — заказы без денег', 'Покупатель оформляет заказ, оплата — при получении или напрямую продавцу. ВикСейл ведёт сроки, доставку, споры и отзывы; деньги через ВикСейл не идут, комиссии нет.', ['заказы и статусы', 'сроки продавца и сторож сроков', 'споры и возвраты товара (без денег)', 'отзывы о товарах после получения'],
      { buyer: 'Кнопка «Купить», заказ со статусами, возврат и спор через ВикСейл. Платит продавцу при получении или по его счёту.', seller: 'Витрина магазина, заказы, сроки 24 ч на подтверждение, отзывы о товарах. Чек выдаёт сам.', staff: 'Заказы, споры, товары на проверке, продавцы, отзывы — без денег.' }],
    [3, 'Этап 3 — оплата через ВикСейл', 'Деньги покупателя ждут на отдельном счёте магазина и уходят продавцу через несколько дней после получения; при споре — придерживаются. Нужны правила площадки и договор с банком.', ['оплата на сайте', 'возвраты денег (только Владелец)', 'выплаты продавцам — в «Финансах»'],
      { buyer: 'Платит на сайте; деньги защищены до получения товара; возврат денег — через ВикСейл.', seller: 'Получает выплату после получения товара покупателем; акты и сверки — в кабинете.', staff: 'Суммы, выплаты и возвраты денег — только в «Финансах» (Владелец и Бухгалтер).' }]];
  function stFeat(n) { var a = []; STG.forEach(function (s) { if (s[0] <= n) a = a.concat(s[3]); }); return a; }
  var FLAG_HELP = {
    'shop.enabled': ['Весь магазин: витрина, корзина, кнопка «Купить», кабинет покупателя и продавца.', 'Витрина и кнопка «Купить» исчезают у всех; начатые заказы доводятся до конца; объявления доски работают как раньше.', 'Нужны бизнес-кабинеты (пакет 52).'],
    'shop.reviews': ['Покупатели, получившие заказ, могут оставить отзыв о товаре (один на покупку).', 'Новые отзывы оставить нельзя; уже опубликованные остаются видны; ответ продавца работает.', ''],
    'shop.questions': ['Кнопка «Задать вопрос» на товаре; ответ продавца виден всем.', 'Новые вопросы задать нельзя; старые ответы остаются видны.', ''],
    'shop.promo_codes': ['Продавцы создают свои промокоды на скидку в своём магазине.', 'Новые промокоды не принимаются в корзине; созданные не удаляются и вернутся при включении.', 'Скидку даёт продавец, ВикСейл денег не добавляет.'],
    'shop.recs': ['Блок «Рекомендуем» на витрине — общий для города (популярное, без персональных данных).', 'Блок исчезает; обычная выдача не меняется.', ''],
    'shop.recs_personal': ['Персональный подбор в блоке «Рекомендуем» по просмотрам и покупкам на ВикСейл.', 'Подбор снова общий для города.', 'Только Владелец; только после публикации правил рекомендаций (ст. 10.2-2 149-ФЗ); человек может отключить подбор у себя.'],
    'shop.review_platform_reply': ['Под отзывом можно опубликовать «Ответ ВикСейл» — нейтральный факт (покупка подтверждена, как открыть возврат).', 'Ответы ВикСейл скрываются с витрины; модераторы по-прежнему пишут автору и продавцу лично.', 'Публикуют Владелец и Администратор; модератор только предлагает.'],
    'shop.delivery_services': ['Трек-номера и расчёт доставки службами (пакет 61).', 'Продавец указывает доставку вручную.', 'Нужны подключённые службы доставки.'],
    'shop.pay_online': ['Оплата товаров на сайте через ВикСейл (этап 3).', 'Оплата снова только продавцу напрямую.', 'Только Владелец, после договора с банком и новых правил площадки.'],
    'shop.returns_online': ['Возврат денег покупателю через ВикСейл (этап 3).', 'Возвраты денег — через продавца.', 'Только вместе с оплатой через ВикСейл.'] };
  SCREENS.shop_flags = function (box) {
    head(box, 'Что включено в магазине сейчас и что изменится, если переключить. Этап 3 зависит от раздела «Платёжные системы → Куда идут деньги».', 'shop_stage');
    var body = h('div.vds'); box.appendChild(body); U.loading(body);
    get('flags').then(function (j) {
      clear(body);
      var cur = j.stage || 2, curS = STG[cur - 1];
      /* простыми словами */
      body.appendChild(card('Простыми словами', [h('div.vds-plain', null, [
        h('p.vds-plain__now', null, [st('on', 'сейчас'), h('b', { text: ' ' + curS[1] + '.' }), ' ' + curS[2]]),
        h('dl.vds-kv', null, [h('dt', { text: 'Покупатель' }), h('dd', { text: curS[4].buyer }), h('dt', { text: 'Продавец' }), h('dd', { text: curS[4].seller }), h('dt', { text: 'Сотрудники' }), h('dd', { text: curS[4].staff })]),
        h('p.vds-law', { text: 'Этап — это «насколько глубоко ВикСейл участвует в покупке»: 1 — только знакомит, 2 — ведёт заказ без денег, 3 — принимает оплату. Выключатели ниже включают и прячут отдельные возможности внутри этапа.' })])], { q: 'shop_stage' }));
      var g = h('div.vds-stages');
      STG.forEach(function (s) {
        var on = s[0] === cur, now = stFeat(cur), then = stFeat(s[0]);
        var add = then.filter(function (x) { return now.indexOf(x) < 0; }), lose = now.filter(function (x) { return then.indexOf(x) < 0; });
        var c = h('div.vds-stage' + (on ? '.is-now' : ''), null, [h('h3', { text: s[1] }), on ? st('on', 'сейчас') : s[0] < cur ? st('off', 'было раньше') : st('wait', 'следующий'), h('p', { text: s[2] }), h('ul', null, s[3].map(function (x) { return h('li', { text: x }); })),
          !on ? h('div.vds-chg', null, [h('b', { text: 'Что изменится при переходе:' }), add.length ? h('p', { text: 'Появится: ' + add.join(', ') + '.' }) : null, lose.length ? h('p', { text: 'Пропадёт: ' + lose.join(', ') + (s[0] < cur ? '. Начатые заказы доводятся до конца.' : '.') }) : null]) : null]);
        if (!on) {
          var b = btn('Перейти на этот этап', function () { stageDlg(s, cur, add, lose); }, '.vd-btn--sm' + (ROLE === 'owner' ? '' : '.vd-btn--ghost'), 'power');
          if (ROLE !== 'owner') { b.disabled = true; b.title = 'Этап меняет только Владелец'; }
          c.appendChild(b);
        }
        g.appendChild(c);
      });
      var lock = j.lock || [];
      body.appendChild(card('Этап магазина', [g, lock.length ? h('div.vds-side', { style: 'margin-top:12px' }, [h('h3', { text: 'Что нужно для этапа 3' }), h('ul.vds-lock', null, lock.map(function (x) { return h('li', null, [x.ok ? st('on', 'готово') : st('off', 'нет'), ' ', x.t]); }))]) : null,
        h('p.vds-law', { text: 'Этап 3 включается только когда в «Платёжных системах» включён маршрут «Оплата товаров» на номинальный или специальный счёт и разрешена оплата товаров (правила площадки + договор с банком). Иначе кнопка ответит, чего не хватает.' })], { right: moneyLink('Куда идут деньги — в «Финансах»') }));
      var list = h('div.vd-stack');
      (j.flags || []).forEach(function (f) {
        var H = FLAG_HELP[f.k] || [f.d, '', ''], hk = 'flag_' + f.k.replace(/[^a-z_]/g, '_');
        hint(hk, f.t, 'Что делает: ' + H[0] + (H[1] ? ' Если выключить: ' + H[1] : '') + (H[2] ? ' Важно: ' + H[2] : ''));
        var row = h('div.vd-swrow', null, [h('div.vd-swrow__t', null, [h('span', null, [f.t, q(hk, 'Что делает: ' + f.t), f.soon ? h('span.vs-soon', { style: 'margin-left:8px', text: 'скоро' }) : null]), h('small', { text: f.d + (f.last ? ' · менял: ' + f.last : '') })]),
          f.soon ? st('off', 'готовится') : sw(!!f.on, f.t, function (v, back) {
            if (ROLE !== 'owner' && ROLE !== 'admin') { toast('Выключатели меняют Владелец и Администратор'); back(false); return; }
            if (f.owner && ROLE !== 'owner') { toast('Этот выключатель меняет только Владелец'); back(false); return; }
            if (f.need && cur < f.need) { toast('Доступно с этапа ' + f.need); back(false); return; }
            var done = false;
            dialog((v ? 'Включить' : 'Выключить') + ': ' + f.t, h('div.vd-stack', null, [h('p.vd-tx2', { text: v ? 'Что появится: ' + H[0] : 'Что изменится: ' + (H[1] || 'возможность пропадёт у всех покупателей и продавцов.') }), H[2] ? h('p.vds-law', { text: H[2] }) : null, h('p.vds-law', { text: 'Переключение увидят все сразу; запись — в журнал магазина и журнал Владельца.' })]),
              [{ t: 'Отмена', fn: function () { done = true; back(false); } }, { t: v ? 'Включить' : 'Выключить', main: v, bad: !v, fn: function () { done = true; post('flag_set', { key: f.k, on: v }).then(function () { f.on = v; toast((v ? 'Включено: ' : 'Выключено: ') + f.t + ' · записано в журнал'); }).catch(function (e) { fail(e); back(false); }); } }]);
            setTimeout(function () { var ov = D.querySelectorAll('.vd-ovl'), o = ov[ov.length - 1]; if (o) new MutationObserver(function (m, ob) { if (!o.isConnected) { ob.disconnect(); if (!done) back(false); } }).observe(o.parentNode, { childList: true }); }, 0);   // закрыли крестиком/Esc — вернуть переключатель
          }, { disabled: !!(f.need && cur < f.need) })]);
        list.appendChild(row);
      });
      body.appendChild(card('Выключатели магазина', [list, h('p.vds-law', { text: 'Оранжевое «скоро» — функция заложена, но ждёт своего этапа или пакета. «?» у строки — что именно делает и что будет, если выключить. Каждое переключение пишется в журнал магазина и журнал Владельца.' })], { q: 'shop_flags_q' }));
    }).catch(function (e) { U.errorBox(body, e); });
    function stageDlg(s, cur, add, lose) {
      if (ROLE !== 'owner') { toast('Этап меняет только Владелец'); return; }
      var why = ta('', 'Причина смены этапа (обязательно)', 'Причина');
      var chk = h('input', { type: 'checkbox', 'aria-label': 'Подтверждаю' });
      dialog('Сменить этап: ' + s[1], h('div.vd-stack', null, [h('p.vd-tx2', { text: s[0] > cur ? 'Переход вперёд. Покупатели и продавцы получат уведомление, оферта и правила покажут новую редакцию.' : 'Возврат на меньший этап: новые заказы перестанут приниматься, начатые — доводятся до конца.' }),
        add.length ? h('p.vd-tx2', { text: 'Появится: ' + add.join(', ') + '.' }) : null, lose.length ? h('p.vd-tx2', { text: 'Пропадёт: ' + lose.join(', ') + '.' }) : null,
        field('Причина', why), h('label.vd-check', null, [chk, h('span', { text: 'Понимаю последствия; смена подтверждается кодом из письма' })])]), [{ t: 'Отмена' }, { t: 'Подтвердить кодом', main: true, fn: function () {
          if (why.value.trim().length < 5 || !chk.checked) { toast('Укажите причину и поставьте галочку'); return false; }
          U.codeDialog('confirm', function () { act('stage_set', { stage: s[0], reason: why.value.trim() }, 'Этап сменён: ' + s[1], function () { VD.go('shop_flags'); }); });
        } }]);
    }
  };

  /* ================= 11. Журнал магазина (правка shop2 18.10: фильтры, «было → стало», закладки, переход к объекту) ================= */
  hint('shop_log', 'Журнал магазина', 'Все действия людей и ботов в магазине: решения по спорам, модерация, меры к продавцам, выключатели, этапы, выгрузки. Записи не меняются и не удаляются. Фильтры — по разделу, человеку и периоду; «было → стало» показывает, что именно поменяли; звёздочка — закладка (у каждого сотрудника своя). Выгрузка — CSV для Excel, тоже записывается в журнал.');
  var LOG_GRP = [['orders', 'Заказы'], ['disputes', 'Споры и возвраты'], ['moder', 'Товары'], ['reviews', 'Отзывы'], ['sellers', 'Продавцы'], ['catalog', 'Каталог'], ['rank', 'Ранжирование'], ['flags', 'Выключатели и этапы'], ['docs', 'Документы'], ['export', 'Выгрузки']];
  function marksLoad() { try { return JSON.parse(localStorage.getItem('vds_log_marks') || '[]'); } catch (e) { return []; } }
  function marksSave(l) { l = l.slice(-200); try { localStorage.setItem('vds_log_marks', JSON.stringify(l)); } catch (e) { /* без памяти */ } post('log_mark', { ids: l }).catch(function () {}); }
  function markBtn(x, after) {
    var on = marksLoad().indexOf(x.id) > -1;
    var b = h('button.vds-star' + (on ? '.is-on' : ''), { type: 'button', 'aria-pressed': on ? 'true' : 'false', 'aria-label': (on ? 'Убрать закладку: ' : 'В закладки: ') + x.what, title: on ? 'Убрать из закладок' : 'В закладки', text: on ? '★' : '☆', on: { click: function (e) { e.stopPropagation(); var l = marksLoad(), i = l.indexOf(x.id); if (i > -1) l.splice(i, 1); else l.push(x.id); marksSave(l); if (after) after(); else { var o = l.indexOf(x.id) > -1; b.textContent = o ? '★' : '☆'; b.classList.toggle('is-on', o); b.setAttribute('aria-pressed', o ? 'true' : 'false'); } } } });
    return b;
  }
  function diffShort(x) { return (x.diff || []).slice(0, 2).map(function (d) { return d[0] + ': ' + (d[1] === '' || d[1] == null ? '—' : d[1]) + ' → ' + (d[2] === '' || d[2] == null ? '—' : d[2]); }).join('; '); }
  SCREENS.shop_log = function (box, opt) {
    head(box, 'Кто, что и когда сделал в магазине. Фильтры по разделу, человеку и периоду, «было → стало», закладки, переход к объекту.', 'shop_log');
    var host = h('div'); box.appendChild(host); U.loading(host);
    get('log', { view: 'all', period: '30' }).then(function (j0) {
      clear(host);
      var rows = [], L;
      L = listView(host, {
        screen: 'shop_log', search: 'Кто, действие или объект',
        views: [['all', 'Все', {}], ['person', 'Люди', {}], ['bot', 'Боты', {}], ['changes', 'Изменения настроек', {}], ['mark', 'Закладки', {}]],
        filters: [{ k: 'grp', t: 'Раздел', opts: LOG_GRP }, { k: 'who', t: 'Кто', opts: (j0.people || []).map(function (p) { return [String(p[0]), p[1]]; }) }, { k: 'period', t: 'Период', opts: [['1', 'сегодня'], ['7', '7 дней'], ['30', '30 дней'], ['90', '90 дней']] }],
        cols: [{ t: '', f: function (x) { return markBtn(x); } }, { t: 'Когда', k: 'at' }, { t: 'Кто', f: function (x) { return h('span', null, [x.kind === 'bot' ? st('off', 'бот') : st('on', 'человек'), ' ', x.who]); } },
          { t: 'Что сделано', f: function (x) { return t2(x.what, diffShort(x)); } }, { t: 'Объект', f: function (x) { return x.link ? btn(x.obj || 'открыть', function () { VD.go(x.link.s, x.link.id ? { id: x.link.id } : { q: x.obj }); }, '.vd-btn--sm.vd-btn--ghost.vds-objb', 'ext') : tx(x.obj); } },
          { t: '', cls: 'vd-acts', f: function (x) { return btn('Подробнее', function () { logRec(x); }, '.vd-btn--sm'); } }],
        min: 960, load: function (p) {
          p.kind = p.view === 'person' || p.view === 'bot' ? p.view : '';
          if (p.view === 'mark') p.ids = marksLoad().join(',');
          return get('log', p).then(function (j) { rows = j.items || []; if (p.view === 'mark') { var m = marksLoad(); rows = rows.filter(function (x) { return m.indexOf(x.id) > -1; }); j.items = rows; } return j; });
        },
        empty: 'Записей нет. Измените фильтр или период.',
        open: function (x) { logRec(x); },
        extraBar: function (bar) { bar.appendChild(btn('Выгрузить CSV', function () { csv('zhurnal_magazina', [['Когда', 'Кто', 'Тип', 'Раздел', 'Что сделано', 'Было → стало', 'Объект']].concat(rows.map(function (x) { return [x.at, x.who, x.kind === 'bot' ? 'бот' : 'человек', (LOG_GRP.filter(function (g) { return g[0] === x.grp; })[0] || ['', ''])[1], x.what, (x.diff || []).map(function (d) { return d[0] + ': ' + d[1] + ' → ' + d[2]; }).join('; '), x.obj]; }))); }, '.vd-btn--sm', 'doc')); }
      }, (function () { var o = { view: 'all', period: '30' }; Object.keys(opt || {}).forEach(function (k) { o[k] = opt[k]; }); if (o.q) o.period = ''; return o; })());
    }).catch(function (e) { U.errorBox(host, e); });
    function logRec(x) {
      var body = recPage(box, function () { VD.go('shop_log'); }, x.what, x.kind === 'bot' ? st('off', 'бот') : st('on', 'человек'), [x.at, x.who]);
      body._head.appendChild(markBtn(x, function () { logRec(x); }));
      var kids = [kv([['Когда', x.at], ['Кто', x.who], ['Тип', x.kind === 'bot' ? 'бот из реестра (пакет 56)' : 'сотрудник'], ['Раздел', (LOG_GRP.filter(function (g) { return g[0] === x.grp; })[0] || ['', '—'])[1]], ['Действие', x.what], ['Объект', x.obj || '—'], ['Подробности', x.more || '—']])];
      if ((x.diff || []).length) kids.push(h('div.vd-tw', { style: 'margin-top:12px' }, h('table.vd-table.vds-difft', null, [h('thead', null, h('tr', null, [h('th', { scope: 'col', text: 'Что' }), h('th', { scope: 'col', text: 'Было' }), h('th', { scope: 'col', text: 'Стало' })])), h('tbody', null, x.diff.map(function (d) { return h('tr', null, [h('td', { text: tx(d[0]) }), h('td.vds-was', { text: tx(d[1] === '' || d[1] == null ? '—' : d[1]) }), h('td.vds-now', { text: tx(d[2] === '' || d[2] == null ? '—' : d[2]) })]); }))])));
      kids.push(h('div.vds-acts.vds-noprint', { style: 'margin-top:12px' }, [x.link ? btn('Открыть объект', function () { VD.go(x.link.s, x.link.id ? { id: x.link.id } : { q: x.obj }); }, '.vd-btn--sm.vd-btn--main', 'ext') : null].concat(docBtns('Журнал магазина: ' + x.what, function () { return x.at + ' · ' + x.who + ' · ' + x.what + ' · ' + x.obj + ((x.diff || []).length ? '\n' + x.diff.map(function (d) { return d[0] + ': ' + d[1] + ' → ' + d[2]; }).join('\n') : ''); }))));
      body.appendChild(card('Запись журнала', kids));
    }
  };

  /* ================= 12. Жалобы (общие) ================= */
  hint('complaints_q', 'Жалобы', 'Единая очередь жалоб: «Окно Пожаловаться» (7 групп, 34 причины), автомодератор, магазин. Порядок — приоритет × вес жалобщика, затем срок. Сроки по причине: угрозы, мошенничество, запрещённое — 4 ч; оскорбления, спам, данные детей — 24 ч; личные данные — 72 ч; остальное — 5 дней. Скрытие до проверки (решение 17.10): явно запрещённое и опасное (наркотики, оружие, сексуальное с участием детей, экстремизм и терроризм, призывы к самоубийству, мошенничество с признаками, угрозы, чужие личные данные) — сразу по первой жалобе с весом 1; остальное — только при 3 жалобах с весом 1 от разных людей и устройств за 7 дней или решением модератора; отзывы по причинам «неправда» и «не моя вина» сами не скрываются. Вес 1 — профиль старше 7 дней, телефон подтверждён, нет 5 отклонённых жалоб подряд. Один объект автоматически скрывается один раз; ложная жалоба — объект вернуть, время скрытия добавить к платным услугам. Требования Роскомнадзора и суда — скрыть сразу, без порога.');
  hint('complaints_w', 'Вес жалобщика', 'Если у человека 5 жалоб подряд отклонены — вес становится 0: его жалобы не скрывают объект сразу и стоят в конце очереди. Так защищаемся от «жалоб-войн».');
  var CST_T = { 'new': ['wait', 'новая'], in_review: ['wait', 'в работе'], accepted: ['on', 'принята'], rejected: ['off', 'отклонена'], duplicate: ['off', 'дубль'], escalated: ['bad', 'у Владельца'] };
  var DEC = [['hide', 'Скрыть объект', 'Нарушение подтвердилось: объект скрыт. Автор получит уведомление с причиной и может один раз возразить в течение 30 дней.'], ['keep', 'Оставить', 'Нарушения не нашли: объект оставлен. Жалоба закрыта, заявитель получит ответ с пояснением.'],
    ['edit_request', 'Попросить исправить', 'Автору отправлена просьба исправить текст: убрать то, что нарушает правила. Если не исправит за 3 дня — объект будет скрыт.'], ['support', 'В поддержку', 'Вопрос не к модерации, а к работе сайта — передан в поддержку, ответ придёт в «Сообщения».'],
    ['duplicate', 'Дубль', 'Такая жалоба на этот объект уже разобрана — решение то же.'], ['escalate', 'Передать Владельцу', 'Сложный или рискованный случай (угроза, мошенничество, запрос госоргана) — нужен взгляд Владельца.']];
  SCREENS.complaints = function (box, opt) {
    if (opt && opt.id) return cmpPage(box, opt.id, function () { VD.go('complaints'); });
    head(box, 'Очередь жалоб по группам и причинам, сроки, связанные объекты, повторные нарушители и статистика.', 'complaints_q'); if (ROLE === 'accountant') box.appendChild(h('div.vd-note.vd-note--info', { style: 'margin-bottom:12px', text: 'Здесь жалобы по деньгам: заказы, оплата, доставка, мошенничество. Вы берёте их в работу и решаете с пояснением — его получит заявитель. Всё пишется в журнал Владельца.' }));
    var stats = h('div'); var groups = [];
    var L = listView(box, {
      screen: 'complaints', search: 'Причина, объект или текст',
      views: [['open', 'Открытые', {}], ['urgent', 'Срочные', {}], ['late', 'Срок < 4 ч и просрочки', {}], ['shop', 'Магазин', {}], ['done', 'Решённые', {}]],
      filters: [{ k: 'grp', t: 'Группа', opts: [['untrue', 'Обо мне написали неправду'], ['not_me', 'Это не моя вина'], ['abuse', 'Оскорбляют, угрожают, давят'], ['privacy', 'Выложили личные данные'], ['danger', 'Здесь что-то опасное'], ['account', 'Меня взломали или подделали'], ['other', 'Что-то другое']] },
        { k: 'target', t: 'На что', opts: [['review', 'отзыв о продавце'], ['shop_review', 'отзыв о товаре'], ['listing', 'объявление'], ['product', 'товар магазина'], ['seller', 'продавец'], ['message', 'сообщение в чате'], ['order', 'заказ']] }],
      cols: [{ t: 'Приоритет', f: function (c) { return c.prio && c.weight ? h('span.vds-cnt.vds-pulse', { 'data-n': '1', text: 'срочно' }) : c.weight ? st('off', 'обычный') : st('off', 'вес 0'); } },
        { t: 'Группа → причина', f: function (c) { return t2(c.why, c.grp_t); } }, { t: 'На что', f: function (c) { return t2(c.obj, c.target_t); } }, { t: 'Кто жалуется', f: function (c) { return c.from; } },
        { t: 'Срок', f: function (c) { return c.status === 'new' || c.status === 'in_review' ? due(c.left) : '—'; } }, { t: 'Повторно', f: function (c) { return c.repeat ? h('span.vds-late', { text: c.repeat + ' ' + plural(c.repeat, 'нарушение', 'нарушения', 'нарушений') }) : '—'; } },
        { t: 'Статус', f: function (c) { return st(c.st[0], c.st[1]); } }],
      rowLate: function (c) { return (c.status === 'new' || c.status === 'in_review') && (c.left < 4 || c.prio); }, min: 1060,
      load: function (p) { return get('complaints', p).then(function (j) { paintStats(j); return j; }); },
      open: function (c) { cmpPage(box, c.id, function () { clear(box); SCREENS.complaints(box, { view: L.filter.view }); }, c); },
      mass: [{ t: 'Взять в работу', ic: 'check', main: true, fn: function (ids, done) { act('complaint_act', { ids: ids.map(Number), act: 'take' }, 'Взято в работу: ' + ids.length, done); } },
        { t: 'Решить шаблоном', ic: 'list', fn: function (ids, done) { var se = select(DEC.filter(function (d) { return d[0] !== 'escalate'; }).map(function (d) { return [d[0], d[1]]; }), 'keep', { 'aria-label': 'Решение' }); var t = ta(DEC[1][2], '', 'Пояснение'); se.addEventListener('change', function () { t.value = DEC.filter(function (d) { return d[0] === se.value; })[0][2]; }); dialog('Решение по жалобам: ' + ids.length, h('div.vd-stack', null, [field('Решение', se), field('Пояснение заявителям', t)]), [{ t: 'Отмена' }, { t: 'Применить', main: true, fn: function () { act('complaint_act', { ids: ids.map(Number), act: se.value, text: t.value.trim() }, 'Решено: ' + ids.length, done); } }]); } }]
    }, opt);
    box.appendChild(stats);
    function paintStats(j) {
      clear(stats);
      var g = h('div.vds-g3', { style: 'margin-top:14px' });
      var mx = Math.max.apply(null, (j.stat || []).map(function (x) { return x[1]; }).concat([1]));
      var hb = h('div.vds-fun'); (j.stat || []).forEach(function (x) { hb.appendChild(h('div.vds-fun__r', null, [h('span', { text: x[0] }), h('div.vds-fun__b', { role: 'img', 'aria-label': x[0] + ': ' + x[1] }, h('i', { style: 'width:' + Math.max(3, Math.round(x[1] / mx * 100)) + '%' })), h('b', { text: fmt(x[1]) })])); });
      g.appendChild(card('По группам', [hb]));
      var wk = j.week || [], wm = Math.max.apply(null, wk.concat([1])), avg = wk.reduce(function (a, b) { return a + b; }, 0) / (wk.length || 1);
      var bars = h('div.vds-bars', { role: 'img', 'aria-label': 'Жалобы по дням за неделю: ' + wk.join(', ') }); wk.forEach(function (n) { bars.appendChild(h('i' + (n > avg * 1.6 ? '.is-hi' : ''), { style: 'height:' + Math.max(6, Math.round(n / wm * 100)) + '%', title: n + ' жалоб' })); });
      g.appendChild(card('За 7 дней', [bars, h('p.vds-law', { text: 'Красный столбик — всплеск (в 1,6 раза выше среднего). Всплески ловит «Счётчик всплеска жалоб» и сообщает в колокольчик.' })]));
      g.appendChild(card('Повторные нарушители', [h('ul.vd-list', null, (j.repeat || []).map(function (r) { return h('li', null, [st('bad', r.n + ' за 30 дн.'), h('span.vd-sp', null, [h('span.vds-t1', { text: r.who, title: r.who }), h('span.vds-t2', { text: r.t })])]); })), h('p.vds-law', { text: 'Баллы автомодератора (пакет 32): 3 за 7 дней — ограничение на сутки, 6 за 30 дней — на 7 суток, 10 за 90 дней — на 30 суток. Объявления и покупки не ограничиваются.' })]));
      stats.appendChild(g);
      stats.appendChild(h('div', { style: 'margin-top:14px' }, watchCard(['complaints_burst', 'automod'])));
    }
  };
  function cmpPage(box, id, back, pre) {
    if (!pre) { get('complaints', { view: 'all' }).then(function (j) { var x = (j.items || []).filter(function (c) { return String(c.id) === String(id); })[0]; if (x) cmpPage(box, id, back, x); else toast('Жалоба не найдена'); }).catch(fail); return; }
    var c = pre, open = c.status === 'new' || c.status === 'in_review' || c.status === 'escalated';
    var body = recPage(box, back, 'Жалоба № ' + c.id + ': ' + c.why, st(c.st[0], c.st[1]), [c.grp_t, 'подана ' + c.at, c.from]);
    if (open) body._meta.appendChild(due(c.left));
    function reopen() { get('complaints', { view: 'all' }).then(function (j) { var x = (j.items || []).filter(function (y) { return y.id === c.id; })[0]; cmpPage(box, c.id, back, x || c); }); }
    body.appendChild(h('div.vds-acts.vds-noprint', { style: 'margin-bottom:12px' }, [open && c.status === 'new' ? btn('Взять в работу', function () { act('complaint_act', { ids: [c.id], act: 'take' }, 'Взято в работу', reopen); }, '.vd-btn--sm.vd-btn--main', 'check') : null,
      btn('Открыть объект', function () { VD.go(c.link, { q: c.obj }); }, '.vd-btn--sm', 'ext'),
      userBtn('На кого жалуются' + (c.about_t ? ': ' + c.about_t : ''), c.about_uid, c.about_t, 'users'), userBtn('Кто пожаловался', c.from_uid || uidOf(c.from), '', 'flag')].concat(docBtns('Жалоба № ' + c.id, function () { return 'Жалоба № ' + c.id + '\n' + c.grp_t + ' → ' + c.why + '\nОбъект: ' + c.obj + '\nОснование: ' + c.law; }))));
    if (c.prio && open) body.appendChild(h('div.vd-note.vd-note--bad', null, [svg('flag'), h('span', { text: 'Срочная причина: проверить в первую очередь. Если есть угроза жизни прямо сейчас — заявитель видит подсказку звонить 112.' })]));
    var g = h('div.vds-g2'), L = h('div.vds-col'), R = h('div.vds-col');
    L.appendChild(card('Суть жалобы', [kv([['Группа', c.grp_t], ['Причина', c.why], ['Основание', c.law], ['Объект', c.target_t + ': ' + c.obj], ['Жалуется', c.from], ['Вес жалобщика', c.weight ? 'обычный' : '0 — 5 жалоб подряд отклонены'], ['Объект на время проверки', c.hidden ? 'скрыт автоматически (первая жалоба, причина с авто-скрытием)' : 'виден']]),
      h('div.vds-side', { style: 'margin-top:10px' }, [h('h3', { text: 'Рассказ заявителя' }), h('p', null, marked(c.text))])], { q: 'complaints_w' }));
    if (open) {
      var t = ta('', 'Пояснение к решению — получит заявитель (от 10 знаков)', 'Пояснение'), dec = 'hide';
      var tpl = h('div.vds-tpl', null, DEC.map(function (d) { return btn(d[1], function () { dec = d[0]; t.value = d[2]; [].forEach.call(tpl.children, function (b) { b.classList.toggle('vd-btn--main', b.textContent === d[1]); }); }, '.vd-btn--sm.vd-btn--ghost'); }));
      L.appendChild(card('Решение', [tpl, field('Пояснение', t), h('div.vds-acts', { style: 'margin-top:10px' }, [btn('Записать решение', function () {
        if (['hide', 'keep', 'edit_request'].indexOf(dec) > -1 && t.value.trim().length < 10) { toast('Пояснение — от 10 знаков'); return; }
        act('complaint_act', { ids: [c.id], act: dec, text: t.value.trim() }, 'Решение записано', reopen);
      }, '.vd-btn--main', 'check')]), h('p.vds-law', { text: 'Автор объекта не видит ни текста жалобы, ни заявителя. Настоящее решение закрывает как «дубль» другие открытые жалобы на тот же объект с той же причиной. Хранение — 1 год после решения.' })]));
    } else L.appendChild(card('Решение', [h('p.vd-tx2', { text: c.decision || 'Решение записано.' })]));
    R.appendChild(card('Связанные объекты', [h('ul.vd-list', null, [h('li', null, [st('off', c.target_t), h('span.vd-sp', { text: c.obj }), btn('Открыть', function () { VD.go(c.link, { q: c.obj }); }, '.vd-btn--sm')]),
      canGo('users') && (c.about_uid || c.about_t) ? h('li', null, [st('off', 'на кого'), h('span.vd-sp', { text: c.about_t || ('профиль № ' + c.about_uid) }), userBtn('Профиль', c.about_uid, c.about_t)]) : null,
      canGo('users') && (c.from_uid || uidOf(c.from)) ? h('li', null, [st('off', 'заявитель'), h('span.vd-sp', { text: c.from }), userBtn('Профиль', c.from_uid || uidOf(c.from), '')]) : null,
      c.target === 'shop_review' || c.target === 'product' || c.target === 'order' || c.target === 'seller' ? h('li', null, [st('off', 'магазин'), h('span.vd-sp', { text: 'Продавец и его история мер' }), btn('Продавцы', function () { VD.go('shop_sellers', { view: 'attn' }); }, '.vd-btn--sm')]) : null])]));
    R.appendChild(card('Повторные нарушения', [c.repeat ? h('p', null, [h('span.vds-late', { text: 'У автора объекта ' + c.repeat + ' ' + plural(c.repeat, 'нарушение', 'нарушения', 'нарушений') + ' за 30 дней.' }), h('span.vds-t2', { text: 'При решении «скрыть» автомодератор добавит баллы; на пороге — ограничение на отзывы, ответы и чат.' })]) : h('p.vd-tx2', { text: 'Раньше нарушений не было.' })]));
    g.appendChild(L); g.appendChild(R); body.appendChild(g);
  }

  /* ---------- регистрация: пункты меню магазина и «Жалобы» → экраны этого модуля (на сайте — menu59.json, правка shop1710) ---------- */
  var MINE = ['shop_home', 'shop_orders', 'shop_disputes', 'shop_moder', 'shop_sellers', 'shop_reviews', 'shop_catalog', 'shop_docs', 'shop_rank', 'shop_flags', 'shop_log', 'complaints'];
  MINE.forEach(function (k) { var it = VD.item ? VD.item(k) : null; if (it) { it.demo = 'screen:' + k; it.url = k === 'complaints' ? '/admin2/?s=complaints' : '/admin2/?s=' + k; it.pack = it.pack || '55/59'; } });
  var cur = VD.state && VD.state.screen;
  if (cur && MINE.indexOf(cur) > -1 && typeof VD.render === 'function') VD.render();
})();
