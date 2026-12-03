/* ВикСейл — страница «Все категории» (/category/ без раздела), 19.10.2026. Без библиотек.
   Три вида (выключатель админки catalog_view; по умолчанию — победитель спора):
     grid    — «Витрина 10+2»: ровная сетка 12 плиток (10 разделов + «Подать объявление» + «Найти раздел»), раздел раскрывается панелью под своим рядом;
     rail    — «Проводник»: слева список разделов, справа подкатегории; на телефоне — два экрана (список → раздел), «Назад» работает;
     compact — «Поиск первым»: большая строка поиска, 10 компактных плиток (5×2), панель под рядом.
   Общее: мгновенный поиск по всем узлам дерева (ё=е, раскладка qwerty→йцукен, синонимы), «Недавно смотрели» (localStorage), все ссылки — /category/<slug>/.
   Данные: window.VS_CAT_TREE.n = [id, родитель, slug, название, иконка]. На сайте дерево и ссылки отдаёт сервер (catalog.php / category.php).
   Безопасность: текст пользователя попадает в страницу только через textContent (никакого innerHTML с вводом). */
(function () {
 'use strict';
 var D = document, W = window;
 var MODES = ['grid', 'rail', 'compact'];
 /* Услуги: 32 подраздела → 6 смысловых групп (по названиям; новые подразделы без группы попадут в «Другое») */
 var GROUPS = {uslugi: [
  ['Транспорт и перевозки', ['Автосервис, аренда', 'Перевозки и доставка', 'Пассажирские перевозки', 'Грузчики, складские услуги', 'Услуги эвакуатора']],
  ['Дом, ремонт, стройка', ['Ремонт и отделка', 'Строительство', 'Сад, благоустройство', 'Уборка', 'Дезинфекция, дезинсекция, спецуборка', 'Вывоз мусора и вторсырья', 'Монтаж и установка техники', 'Бытовые услуги']],
  ['Техника и производство', ['Ремонт и обслуживание техники', 'Компьютерная помощь', 'Оборудование, производство', 'Ремонт спортинвентаря']],
  ['Красота, здоровье, забота', ['Красота', 'Здоровье', 'Няни, сиделки', 'Уход за животными']],
  ['Обучение и бизнес', ['Обучение, курсы', 'Деловые услуги', 'Страхование', 'Услуги посредников', 'Полиграфия, наружная реклама', 'Охрана, безопасность']],
  ['Праздники и творчество', ['Праздники, мероприятия', 'Доставка продуктов, десертов, кейтеринг', 'Фото- и видеосъёмка', 'Искусство', 'Другое']]
 ]};
 /* синонимы: слово → точное название узла (если узла нет в дереве — синоним молча пропускается) */
 var SYN = {'машин': 'Автомобили', 'тачк': 'Автомобили', 'авто': 'Автомобили', 'айфон': 'Телефоны', 'смартфон': 'Телефоны', 'мобильн': 'Телефоны',
  'квартир': 'Купить жильё', 'аренд': 'Снять долгосрочно', 'вакансии': 'Ищу сотрудника', 'резюме': 'Ищу работу', 'сантехник': 'Ремонт и отделка',
  'электрик': 'Ремонт и отделка', 'мастер': 'Ремонт и отделка', 'диван': 'Мебель и интерьер', 'шкаф': 'Мебель и интерьер', 'коляск': 'Товары для детей и игрушки',
  'игрушк': 'Товары для детей и игрушки', 'кроссовк': 'Одежда, обувь, аксессуары', 'куртк': 'Одежда, обувь, аксессуары', 'щен': 'Собаки', 'котен': 'Кошки',
  'холодильник': 'Бытовая техника', 'стиральн': 'Бытовая техника', 'пк': 'Настольные компьютеры', 'комп': 'Товары для компьютера', 'шин': 'Запчасти и аксессуары',
  'колес': 'Запчасти и аксессуары', 'велик': 'Велосипеды', 'репетитор': 'Обучение, курсы', 'маникюр': 'Красота', 'грузоперевоз': 'Перевозки и доставка', 'дача': 'Купить жильё'};
 var EN = "qwertyuiop[]asdfghjkl;'zxcvbnm,.`", RU = 'йцукенгшщзхъфывапролджэячсмитьбюё';
 var RKEY = 'vs_cat_recent';

 function el(t, c, x) { var e = D.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
 function norm(s) { return String(s || '').toLowerCase().replace(/ё/g, 'е').replace(/\s+/g, ' ').trim(); }
 function swap(s) { var o = ''; for (var i = 0; i < s.length; i++) { var k = EN.indexOf(s[i]); o += k >= 0 ? RU[k] : s[i]; } return o; }
 function plural(n, a, b, c) { var m = n % 10, h = n % 100; return n + ' ' + (m === 1 && h !== 11 ? a : m >= 2 && m <= 4 && (h < 12 || h > 14) ? b : c); }
 function lsGet() { try { var a = JSON.parse(localStorage.getItem(RKEY) || '[]'); return Array.isArray(a) ? a.filter(function (s) { return typeof s === 'string' && /^[a-z0-9_-]{1,120}$/.test(s); }) : []; } catch (e) { return []; } }
 function lsSet(a) { try { if (a.length) localStorage.setItem(RKEY, JSON.stringify(a.slice(0, 6))); else localStorage.removeItem(RKEY); } catch (e) {} }
 var reduce = W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches;
 var CHEV = 'M6 9l6 6 6-6', ARR = 'M5 12h14M13 6l6 6-6 6';
 function svg(d, c) { var s = D.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('class', c || 'ac-i'); var p = D.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', d); s.appendChild(p); return s; }

 function mount(box, opt) {
  opt = opt || {};
  var T = W.VS_CAT_TREE || {n: []}, byId = {}, bySlug = {}, kids = {}, all = [];
  T.n.forEach(function (r) { var o = {id: r[0], p: r[1], slug: r[2], t: r[3], f: r[4] || r[2] + '.webp'}; byId[o.id] = o; bySlug[o.slug] = o; (kids[o.p] = kids[o.p] || []).push(o); all.push(o); });
  function kidsOf(o) { return kids[o ? o.id : 0] || []; }
  function chain(o) { var a = []; while (o) { a.unshift(o); o = byId[o.p]; } return a; }
  function leafCount(o) { var children = kidsOf(o); if (!children.length) return 1; return children.reduce(function (n, child) { return n + leafCount(child); }, 0); }
  var url = opt.href || function (o) { return '/category/' + (o ? o.slug + '/' : ''); };
  var icon = opt.icon || function (o, s) { var i = el('img'); i.width = s; i.height = s; i.alt = ''; i.src = '/uploads/ad_categories/icons/' + o.f; return i; };
  var addHref = opt.addHref || '/account/add-ad';
  var mode = MODES.indexOf(opt.mode) >= 0 ? opt.mode : 'grid';
  var secs = kidsOf(null);

  function link(o, cls, txt) { var a = el('a', cls, txt == null ? o.t : txt); a.href = url(o); a.setAttribute('data-c', o.slug); return a; }
  function ic(o, s) { var i = icon(o, s); if (i && i.className !== undefined && !i.className) i.className = 'ac-ic'; return i; }

  var root = el('div', 'ac ac--' + mode); root.setAttribute('data-mode', mode);

  /* ---------- поиск ---------- */
  var top = el('div', 'ac-top'), find = el('div', 'ac-find'); find.setAttribute('role', 'search');
  find.appendChild(svg('M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4', 'ac-i ac-find__i'));
  var q = el('input'); q.type = 'search'; q.id = 'acQ'; q.autocomplete = 'off'; q.spellcheck = false; q.maxLength = 60;
  q.placeholder = mode === 'compact' ? 'Найти раздел, например: коляска' : 'Найти раздел: шины, коляска…';
  q.setAttribute('aria-label', 'Поиск по категориям'); q.setAttribute('aria-controls', 'acRes');
  var qx = el('button', 'ac-find__x'); qx.type = 'button'; qx.hidden = true; qx.setAttribute('aria-label', 'Очистить поиск'); qx.textContent = '×';
  find.appendChild(q); find.appendChild(qx); top.appendChild(find);
  var st = el('p', 'ac-st'); st.setAttribute('aria-live', 'polite'); top.appendChild(st);
  var rec = el('div', 'ac-rec'); rec.hidden = true; top.appendChild(rec);
  /* «Популярное»: список задаёт админка (catalog_popular — названия или адреса разделов; пусто = строки нет). Это подборка редакции, не статистика. */
  var POP = (Array.isArray(opt.popular) ? opt.popular : []).map(function (t) { return bySlug[t] || all.filter(function (o) { return o.t === t; })[0]; }).filter(Boolean).slice(0, 8);
  if (POP.length) { var pop = el('div', 'ac-rec ac-pop'); pop.appendChild(el('span', 'ac-rec__t', 'Популярное:')); POP.forEach(function (o) { var a = link(o, 'ac-chip'); a.insertBefore(ic(o, 20), a.firstChild); pop.appendChild(a); }); top.appendChild(pop); }
  var res = el('ol', 'ac-res'); res.id = 'acRes'; res.hidden = true; res.setAttribute('aria-label', 'Найденные категории');
  root.appendChild(top); root.appendChild(res);

  function drawRecent() {
   while (rec.firstChild) rec.removeChild(rec.firstChild);
   var list = lsGet().map(function (s) { return bySlug[s]; }).filter(Boolean);
   rec.hidden = !list.length; if (!list.length) return;
   rec.appendChild(el('span', 'ac-rec__t', 'Недавно смотрели:'));
   list.forEach(function (o) { var a = link(o, 'ac-chip'); a.insertBefore(ic(o, 20), a.firstChild); rec.appendChild(a); });
   var c = el('button', 'ac-rec__x', 'Очистить'); c.type = 'button'; c.addEventListener('click', function () { lsSet([]); drawRecent(); q.focus(); }); rec.appendChild(c);
  }
  drawRecent();
  W.addEventListener('pageshow', function (e) { if (e.persisted) drawRecent(); });   // «Назад» из категории: страница из кэша браузера — недавние обновить
  /* запоминаем до перехода: pointerdown / Enter (обработчик click ссылок может забрать маршрутизатор сайта) */
  function remember(e) {
   if (e.type === 'keydown' && e.key !== 'Enter') return;
   var a = e.target.closest && e.target.closest('a[data-c]'); if (!a) return;
   var s = a.getAttribute('data-c'), l = lsGet().filter(function (x) { return x !== s; }); l.unshift(s); lsSet(l);
  }
  root.addEventListener('pointerdown', remember); root.addEventListener('keydown', remember);

  /* индекс поиска: название узла + синонимы */
  var IDX = all.map(function (o) { return {o: o, n: norm(o.t)}; });
  var SYNI = Object.keys(SYN).map(function (k) { var t = SYN[k], o = null; all.some(function (x) { if (x.t === t) { o = x; return true; } return false; }); return o ? {k: k, o: o} : null; }).filter(Boolean);
  Object.keys(T.syn || {}).forEach(function (word) { var ids = T.syn[word]; if (!Array.isArray(ids)) return; ids.forEach(function (id) { if (byId[id] && norm(word)) SYNI.push({k: norm(word), o: byId[id]}); }); });
  function score(n, w) { var i = n.indexOf(w); if (i < 0) return -1; return i === 0 ? 0 : n.charAt(i - 1) === ' ' || n.charAt(i - 1) === '-' ? 1 : 2; }
  function search(raw) {
   var P = W.VsCatPick, w0 = norm(raw);   // 18.10: тот же поиск, что в полях «Категория» (ядро vs-catpick: окончания, синонимы, опечатки, раскладка); нет ядра — свой, как раньше
   if (P && P.ready && P.ready() && w0.length >= 2) { var by = {}; all.forEach(function (o) { by[o.id] = o; });
    return P.find(raw, {mode: 'any', limit: 60}).filter(function (r) { return by[r.id]; }).map(function (r, i) { var o = by[r.id]; return {o: o, s: i, w: norm(o.t).indexOf(w0) > -1 ? w0 : ''}; }); }
   var a = norm(raw), b = swap(a), out = [], seen = {};
   if (a.length < 2) return out;
   [a, b].forEach(function (w, k) {
    if (k && w === a) return;
    SYNI.forEach(function (x) { if ((x.k.indexOf(w) === 0 || w.indexOf(x.k) === 0) && !seen[x.o.id]) { seen[x.o.id] = 1; out.push({o: x.o, s: 1.5 + k * 3, w: ''}); } });
    IDX.forEach(function (x) { var s = score(x.n, w); if (s >= 0 && !seen[x.o.id]) { seen[x.o.id] = 1; out.push({o: x.o, s: s + k * 3, w: w}); } });
   });
   /* совпадения с середины слова («отдЕЛКА» на «ёлка») — только для слов от 5 букв и только если по началу слова ничего нет */
   if (a.length < 5 || out.some(function (x) { return x.s % 3 < 2; })) out = out.filter(function (x) { return x.s % 3 < 2; });
   out.sort(function (p, r) { return p.s - r.s || chain(p.o).length - chain(r.o).length || p.o.t.length - r.o.t.length; });
   return out;
  }
  function marked(t, w) {
   var f = D.createDocumentFragment(), i = w ? norm(t).indexOf(w) : -1;
   if (i < 0) { f.appendChild(D.createTextNode(t)); return f; }
   f.appendChild(D.createTextNode(t.slice(0, i))); f.appendChild(el('mark', null, t.slice(i, i + w.length))); f.appendChild(D.createTextNode(t.slice(i + w.length)));
   return f;
  }
  var hits = {};
  function runSearch() {
   var v = q.value; qx.hidden = !v;
   while (res.firstChild) res.removeChild(res.firstChild);
   var r = search(v); hits = {};
   if (norm(v).length < 2) { res.hidden = true; st.textContent = ''; root.classList.remove('is-q'); mark(); return; }
   root.classList.add('is-q');
   r.slice(0, 40).forEach(function (x, i) {
    var path = chain(x.o), li = el('li'), a = el('a', 'ac-hit'); a.href = url(x.o); a.setAttribute('data-c', x.o.slug); li.style.setProperty('--i', String(Math.min(i, 12)));
    a.appendChild(ic(x.o, 32));
    var tx = el('span', 'ac-hit__t'), nm = el('b'); nm.appendChild(marked(x.o.t, x.w)); tx.appendChild(nm);
    if (path.length > 1 || !x.w) tx.appendChild(el('small', null, (path.length > 1 ? path.slice(0, -1).map(function (o) { return o.t; }).join(' › ') : '') + (x.w ? '' : (path.length > 1 ? ' · ' : '') + 'подходит по смыслу')));
    a.appendChild(tx); a.appendChild(svg(ARR, 'ac-i ac-hit__go')); li.appendChild(a); res.appendChild(li);
    hits[path[0].id] = (hits[path[0].id] || 0) + 1;
   });
   var ns = Object.keys(hits).length;
   res.hidden = false;
   if (r.length) st.textContent = 'Нашли ' + plural(r.length, 'категорию', 'категории', 'категорий') + ' в ' + plural(ns, 'разделе', 'разделах', 'разделах') + (r.length > 40 ? ' — показаны первые 40, уточните слово' : '');
   else {
    st.textContent = '';
    var li = el('li', 'ac-none'); li.appendChild(el('b', null, 'Такого раздела пока нет.'));
    var p = el('span', null, 'Можно подать объявление «Ищу: ' + v.trim().slice(0, 40) + '» — продавцы сами откликнутся. ');
    li.appendChild(p); var go = el('a', 'ac-btn', 'Подать объявление'); go.href = addHref; li.appendChild(go); res.appendChild(li);
   }
   mark();
  }
  var tmr = 0;
  q.addEventListener('input', function () { clearTimeout(tmr); tmr = setTimeout(runSearch, 60); });
  q.addEventListener('focus', function () { if (W.VsCatPick) W.VsCatPick.data(function () { if (q.value) runSearch(); }); });   // 18.10: дерево подсказчика — при первом фокусе
  qx.addEventListener('click', function () { q.value = ''; runSearch(); q.focus(); });
  q.addEventListener('keydown', function (e) {
   if (e.key === 'Escape' && q.value) { q.value = ''; runSearch(); return; }
   if (e.key === 'ArrowDown') { var f = res.querySelector('a'); if (f) { e.preventDefault(); f.focus(); } }
   if (e.key === 'Enter') { var g = res.querySelector('a.ac-hit'); if (g) { e.preventDefault(); g.click(); } }
  });
  res.addEventListener('keydown', function (e) {
   if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
   var ls = Array.prototype.slice.call(res.querySelectorAll('a')), i = ls.indexOf(D.activeElement); if (i < 0) return;
   e.preventDefault(); if (e.key === 'ArrowUp' && i === 0) q.focus(); else if (ls[i + (e.key === 'ArrowDown' ? 1 : -1)]) ls[i + (e.key === 'ArrowDown' ? 1 : -1)].focus();
  });
  var marks = [];   // [{id, el}] — плитки/пункты разделов, которые гаснут без совпадений
  function mark() { var on = root.classList.contains('is-q'); marks.forEach(function (m) { m.el.classList.toggle('is-dim', on && !hits[m.id]); }); }

  /* ---------- содержимое раздела (общая «сцена» для панели и проводника) ---------- */
  function item(o, i) {
   var li = el('li', 'ac-li'); li.style.setProperty('--i', String(Math.min(i, 16)));
   var a = link(o, 'ac-it'); a.insertBefore(ic(o, 32), a.firstChild); li.appendChild(a);
   var ks = kidsOf(o);
   if (ks.length) {
    var p = el('p', 'ac-lv');
    ks.slice(0, 4).forEach(function (k, j) { if (j) p.appendChild(el('span', 'ac-sep', ' · ')); p.appendChild(link(k, null)); });
    if (ks.length > 4) { p.appendChild(el('span', 'ac-sep', ' · ')); p.appendChild(link(o, 'ac-more', 'ещё ' + (ks.length - 4))); }
    li.appendChild(p);
   }
   return li;
  }
  function scene(s, withBack) {
   var w = el('div', 'ac-sc'), h = el('div', 'ac-sc__h');
   if (withBack) { var bk = el('button', 'ac-back'); bk.type = 'button'; bk.appendChild(svg('M15 6l-6 6 6 6')); bk.appendChild(D.createTextNode('Все разделы')); w.appendChild(bk); }
   h.appendChild(ic(s, 48)); var tx = el('div', 'ac-sc__tx'); tx.appendChild(el('h2', null, s.t));
   var ks = kidsOf(s); tx.appendChild(el('p', null, plural(ks.length, 'подраздел', 'подраздела', 'подразделов') + ' · ' + plural(leafCount(s), 'вид', 'вида', 'видов') + ' объявлений'));
   h.appendChild(tx); var allA = link(s, 'ac-btn ac-btn--main', 'Все объявления раздела'); allA.appendChild(svg(ARR)); h.appendChild(allA); w.appendChild(h);
   var g = GROUPS[s.slug], n = 0;
   if (g) {
    var used = {}, gs = el('div', 'ac-gs');
    var rest = ks.slice();
    g.forEach(function (grp) {
     var mine = ks.filter(function (k) { return grp[1].indexOf(k.t) >= 0; }); if (!mine.length) return;
     mine.forEach(function (k) { used[k.id] = 1; });
     var box = el('section', 'ac-g'); box.appendChild(el('h3', null, grp[0])); var ul = el('ul', 'ac-ls ac-ls--one');
     mine.forEach(function (k) { ul.appendChild(item(k, n++)); }); box.appendChild(ul); gs.appendChild(box);
    });
    rest = rest.filter(function (k) { return !used[k.id]; });
    if (rest.length) { var bx = el('section', 'ac-g'); bx.appendChild(el('h3', null, 'Ещё')); var u2 = el('ul', 'ac-ls ac-ls--one'); rest.forEach(function (k) { u2.appendChild(item(k, n++)); }); bx.appendChild(u2); gs.appendChild(bx); }
    w.appendChild(gs);
   } else {
    var ul = el('ul', 'ac-ls' + (ks.length <= 3 ? ' ac-ls--few' : '')); ks.forEach(function (k) { ul.appendChild(item(k, n++)); }); w.appendChild(ul);
   }
   var add = el('p', 'ac-sc__add'); add.appendChild(D.createTextNode('Продаёте или предлагаете что-то из раздела «' + s.t + '»? '));
   var aa = el('a', null, 'Подать объявление'); aa.href = addHref + '?cat=' + encodeURIComponent(s.slug); add.appendChild(aa); w.appendChild(add);
   return w;
  }
  function hashSlug() { var h = (location.hash || '').slice(1); return /^[a-z0-9_-]{1,120}$/.test(h) && bySlug[h] && !bySlug[h].p ? bySlug[h] : null; }
  function setHash(s) { try { history.replaceState(history.state, '', location.pathname + location.search + (s ? '#' + s.slug : '')); } catch (e) {} }

  /* ---------- вид 1 и 3: сетка плиток + панель под рядом ---------- */
  function gridView() {
   var grid = el('div', 'ac-grid'), cells = [], pn = el('div', 'ac-pn'), pin = el('div', 'ac-pn__in'), open = null;
   pn.id = 'acPanel'; pn.setAttribute('role', 'region'); pn.hidden = true; pn.appendChild(pin);
   secs.forEach(function (s) {
    var b = el('button', 'ac-t'); b.type = 'button'; b.setAttribute('aria-expanded', 'false'); b.setAttribute('aria-controls', 'acPanel'); b.setAttribute('data-s', s.slug);
    b.appendChild(ic(s, mode === 'compact' ? 48 : 64)); b.appendChild(el('span', 'ac-t__n', s.t));
    if (mode !== 'compact') b.appendChild(el('span', 'ac-t__s', kidsOf(s).slice(0, 3).map(function (k) { return k.t.replace(/,.*$/, ''); }).join(' · ')));
    b.appendChild(svg(CHEV, 'ac-i ac-t__ch'));
    b.addEventListener('click', function () { toggle(s, b); });
    grid.appendChild(b); cells.push(b); marks.push({id: s.id, el: b});
   });
   if (mode === 'grid') {
    var ad = el('a', 'ac-t ac-t--add'); ad.href = addHref; ad.appendChild(svg('M12 5v14M5 12h14', 'ac-i ac-t__plus')); ad.appendChild(el('span', 'ac-t__n', 'Подать объявление')); ad.appendChild(el('span', 'ac-t__s', 'Раздел подскажем в форме'));
    var fd = el('button', 'ac-t ac-t--find'); fd.type = 'button'; fd.appendChild(svg('M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4', 'ac-i ac-t__plus')); fd.appendChild(el('span', 'ac-t__n', 'Не нашли раздел?')); fd.appendChild(el('span', 'ac-t__s', 'Найдём по слову'));
    fd.addEventListener('click', function () { q.focus(); try { find.scrollIntoView({block: 'center', behavior: reduce ? 'auto' : 'smooth'}); } catch (e) {} });
    grid.appendChild(ad); grid.appendChild(fd); cells.push(ad, fd);
   }
   grid.appendChild(pn);
   function cols() { return Math.max(1, getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length); }
   function place(b) {
    var i = cells.indexOf(b), c = cols(), end = Math.min(Math.ceil((i + 1) / c) * c, cells.length) - 1;
    cells[end].after(pn);
    var gr = grid.getBoundingClientRect(), br = b.getBoundingClientRect();
    pn.style.setProperty('--ax', Math.round(br.left - gr.left + br.width / 2) + 'px');
   }
   function shut(now) {
    if (!open) return; var b = open.b; open = null; b.setAttribute('aria-expanded', 'false'); b.classList.remove('is-on'); grid.classList.remove('has-open');
    pn.classList.remove('is-on'); setHash(null);
    if (now || reduce) pn.hidden = true; else setTimeout(function () { if (!open) pn.hidden = true; }, 300);
   }
   function toggle(s, b, quiet) {
    if (open && open.s === s) { shut(); b.focus(); return; }
    var sameRow = false;
    if (open) { var c = cols(); sameRow = Math.floor(cells.indexOf(open.b) / c) === Math.floor(cells.indexOf(b) / c); open.b.setAttribute('aria-expanded', 'false'); open.b.classList.remove('is-on'); }
    open = {s: s, b: b}; b.setAttribute('aria-expanded', 'true'); b.classList.add('is-on'); grid.classList.add('has-open');
    pn.setAttribute('aria-label', s.t);
    while (pin.firstChild) pin.removeChild(pin.firstChild); pin.appendChild(scene(s));
    place(b); setHash(s);
    if (sameRow && !pn.hidden) { pn.classList.remove('is-sw'); void pn.offsetWidth; pn.classList.add('is-sw'); return; }
    pn.classList.remove('is-on', 'is-sw'); pn.hidden = false;
    if (quiet || reduce) { pn.classList.add('is-on'); }
    else { void pn.offsetWidth; requestAnimationFrame(function () { pn.classList.add('is-on'); }); }
    if (!quiet) setTimeout(function () {
     var r = pn.getBoundingClientRect(), vh = W.innerHeight;
     if (W.innerWidth < 640 || r.top > vh - 160 || r.top < 0) try { b.scrollIntoView({block: 'start', behavior: reduce ? 'auto' : 'smooth'}); } catch (e) {}
    }, 60);
   }
   pn.addEventListener('keydown', function (e) { if (e.key === 'Escape' && open) { var b = open.b; shut(); b.focus(); } });
   /* стрелки между плитками (как в приложении) */
   grid.addEventListener('keydown', function (e) {
    var i = cells.indexOf(D.activeElement); if (i < 0) return; var c = cols(), j = -1;
    if (e.key === 'ArrowRight') j = i + 1; else if (e.key === 'ArrowLeft') j = i - 1; else if (e.key === 'ArrowDown') j = i + c; else if (e.key === 'ArrowUp') j = i - c; else return;
    if (cells[j]) { e.preventDefault(); cells[j].focus(); }
   });
   var rz = 0; W.addEventListener('resize', function () { clearTimeout(rz); rz = setTimeout(function () { if (open) place(open.b); }, 120); });
   root.appendChild(grid);
   var h0 = hashSlug(); if (h0) { var b0 = grid.querySelector('[data-s="' + h0.slug + '"]'); if (b0) requestAnimationFrame(function () { toggle(h0, b0, true); }); }
  }

  /* ---------- вид 2: проводник ---------- */
  function railView() {
   var wrap = el('div', 'ac-rl'), rail = el('div', 'ac-rail'), ind = el('i', 'ac-rail__ind'), sc = el('div', 'ac-scene'), btns = [], cur = null, hov = 0;
   rail.setAttribute('role', 'tablist'); rail.setAttribute('aria-orientation', 'vertical'); rail.setAttribute('aria-label', 'Разделы');
   sc.id = 'acScene'; sc.setAttribute('role', 'tabpanel'); sc.tabIndex = -1;
   rail.appendChild(ind);
   var wide = W.matchMedia('(min-width: 900px)');
   secs.forEach(function (s, i) {
    var b = el('button', 'ac-r'); b.type = 'button'; b.id = 'acTab' + i; b.setAttribute('role', 'tab'); b.setAttribute('aria-controls', 'acScene'); b.setAttribute('aria-selected', 'false'); b.tabIndex = -1;
    b.appendChild(ic(s, 40)); var t = el('span', 'ac-r__t'); t.appendChild(el('b', null, s.t)); t.appendChild(el('small', null, plural(kidsOf(s).length, 'подраздел', 'подраздела', 'подразделов'))); b.appendChild(t);
    b.appendChild(svg('M9 6l6 6-6 6', 'ac-i ac-r__go'));
    b.addEventListener('click', function () { pick(s, b, true); if (!wide.matches) toStage(); });
    b.addEventListener('mouseenter', function () { if (!wide.matches || !W.matchMedia('(hover: hover)').matches) return; clearTimeout(hov); hov = setTimeout(function () { pick(s, b); }, 220); });
    b.addEventListener('mouseleave', function () { clearTimeout(hov); });
    rail.appendChild(b); btns.push(b); marks.push({id: s.id, el: b});
   });
   function moveInd() { if (!cur) return; ind.style.transform = 'translateY(' + cur.b.offsetTop + 'px)'; ind.style.height = cur.b.offsetHeight + 'px'; }
   function pick(s, b, user) {
    if (cur && cur.s === s) return;
    if (cur) { cur.b.setAttribute('aria-selected', 'false'); cur.b.tabIndex = -1; cur.b.classList.remove('is-on'); }
    cur = {s: s, b: b}; b.setAttribute('aria-selected', 'true'); b.tabIndex = 0; b.classList.add('is-on'); sc.setAttribute('aria-labelledby', b.id);
    moveInd(); if (user) setHash(s);
    var n = scene(s, true); n.querySelector('.ac-back').addEventListener('click', toRail);
    if (reduce || !sc.firstChild) { while (sc.firstChild) sc.removeChild(sc.firstChild); sc.appendChild(n); sc.classList.add('is-on'); return; }
    sc.classList.remove('is-on'); while (sc.firstChild) sc.removeChild(sc.firstChild); sc.appendChild(n); void sc.offsetWidth; sc.classList.add('is-on');
   }
   rail.addEventListener('keydown', function (e) {
    var i = btns.indexOf(D.activeElement); if (i < 0) return; var j = -1;
    if (e.key === 'ArrowDown') j = (i + 1) % btns.length; else if (e.key === 'ArrowUp') j = (i - 1 + btns.length) % btns.length; else if (e.key === 'Home') j = 0; else if (e.key === 'End') j = btns.length - 1;
    else if (e.key === 'ArrowRight' && wide.matches) { e.preventDefault(); var f = sc.querySelector('a'); if (f) f.focus(); return; } else return;
    e.preventDefault(); btns[j].focus(); if (wide.matches) pick(secs[j], btns[j], true);
   });
   sc.addEventListener('keydown', function (e) { if ((e.key === 'Escape' || (e.key === 'ArrowLeft' && wide.matches && e.target.closest('.ac-li'))) && cur) { e.preventDefault(); if (wide.matches) cur.b.focus(); else toRail(); } });
   /* телефон: экран 2 «раздел»; системная «Назад» возвращает к списку */
   var pushed = false;
   function toStage() { wrap.classList.add('is-2'); try { history.pushState({ac: 1}, '', location.pathname + location.search + '#' + cur.s.slug); pushed = true; } catch (e) {} try { wrap.scrollIntoView({block: 'start'}); } catch (e) {} sc.focus({preventScroll: true}); }
   function toRail(fromPop) { if (!wrap.classList.contains('is-2')) return; wrap.classList.remove('is-2'); if (pushed && fromPop !== true) { pushed = false; history.back(); } pushed = false; if (cur) cur.b.focus({preventScroll: false}); }
   W.addEventListener('popstate', function () { if (wrap.classList.contains('is-2')) { pushed = false; toRail(true); } });
   wrap.appendChild(rail); wrap.appendChild(sc); root.appendChild(wrap);
   var h0 = hashSlug(), i0 = h0 ? secs.indexOf(h0) : 0; if (i0 < 0) i0 = 0;
   pick(secs[i0], btns[i0]); btns[i0].tabIndex = 0;
   if (h0 && !wide.matches) wrap.classList.add('is-2');
   var rz = 0; W.addEventListener('resize', function () { clearTimeout(rz); rz = setTimeout(moveInd, 100); });
   requestAnimationFrame(moveInd);
  }

  if (mode === 'rail') railView(); else gridView();
  while (box.firstChild) box.removeChild(box.firstChild);
  box.appendChild(root);
  return {mode: mode};
 }
 W.VSAllCats = {mount: mount, modes: MODES};
})();

