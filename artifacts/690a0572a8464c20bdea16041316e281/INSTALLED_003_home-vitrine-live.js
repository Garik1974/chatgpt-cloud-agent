/* ВикСейл — Главная, вариант А «Витрина-лента» (16.10.2026). Без библиотек. Данные — только через textContent/атрибуты (без innerHTML из данных). */
(function () {
 'use strict';
 var D = readHomeData();
 var $ = function (s, r) { return (r || document).querySelector(s); };
 var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
 var store = {
  get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
 };
 var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
 function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
 function svg(id) { var s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('class', 'i'); s.setAttribute('aria-hidden', 'true'); var u = document.createElementNS('http://www.w3.org/2000/svg', 'use'); u.setAttribute('href', '#' + id); s.appendChild(u); return s; }
 function fmt(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ' '); }
 function ago(m) { if (!Number.isFinite(m)) return ''; if (m < 1) return 'только что'; if (m < 60) return m + ' мин назад'; var h = Math.floor(m / 60); if (h < 24) return h + ' ч назад'; var d = Math.floor(h / 24); return d === 1 ? 'вчера' : d + ' дн назад'; }
 function catById(id) { for (var i = 0; i < D.cats.length; i++) if (D.cats[i].id === id) return D.cats[i]; return null; }
 function safeSlug(s) { return /^[a-z0-9-]+$/.test(s) ? s : ''; }
 function safeKey(s) { return /^[a-z0-9_]+$/i.test(s || '') ? s : ''; }

 function localPreview(path) {
  if (typeof path !== 'string' || path.length > 1024 || !/^\/(?!\/)/.test(path) || /[\u0000-\u0020\u007f\\?#]/.test(path)) return null;
  try {
   var decoded = decodeURIComponent(path);
   if (/[\u0000-\u001f\u007f\\?#]/.test(decoded) || /%(?:2f|5c)/i.test(path) || /(?:^|\/)\.{1,2}(?:\/|$)/.test(decoded)) return null;
   return /\.(?:jpe?g|png|webp|gif|avif)$/i.test(decoded) ? path : null;
  } catch (e) { return null; }
 }
 function readHomeData() {
  var result = {available: false, cities: [], cats: [], ads: [], vip: [], popular: []};
  var element = document.getElementById('vhData'), data;
  if (!element) return result;
  try { data = JSON.parse(element.textContent); } catch (e) { return result; }
  if (!data || typeof data !== 'object') return result;
  result.available = data.available === true && Array.isArray(data.ads);
  if (result.available) result.ads = publicCards(data.ads);
  result.vip = publicCards(data.vip);
  result.cities = Array.isArray(data.cities) ? data.cities.filter(isText) : [];
  result.popular = Array.isArray(data.popular) ? data.popular.filter(isText) : [];
  if (Array.isArray(data.cats)) {
   result.cats = data.cats.filter(function (cat) {
    return cat && Number.isSafeInteger(cat.id) && cat.id > 0 && isText(cat.t) && typeof cat.slug === 'string' && safeSlug(cat.slug);
   }).map(function (cat) {
    return {id: cat.id, t: cat.t, slug: cat.slug, ic: typeof cat.ic === 'string' ? safeKey(cat.ic) : '',
     n: Number.isFinite(cat.n) && cat.n >= 0 ? cat.n : 0, subs: Array.isArray(cat.subs) ? cat.subs.filter(isText) : []};
   });
  }
  return result;
 }
 function isText(value) { return typeof value === 'string' && value.length > 0; }
 function publicCards(items) {
  if (!Array.isArray(items)) return [];
  var seen = new Set(), cards = [];
  items.forEach(function (ad) {
   if (!ad || !Number.isSafeInteger(ad.id) || ad.id < 1 || !isText(ad.t) || seen.has(ad.id)) return;
   seen.add(ad.id);
   cards.push({id: ad.id, t: ad.t, p: Number.isFinite(ad.p) ? ad.p : 0, u: typeof ad.u === 'string' ? ad.u : '',
    c: typeof ad.c === 'string' ? ad.c : '', m: Number.isFinite(ad.m) && ad.m >= 0 ? Math.floor(ad.m) : null,
     today: ad.today === true, ph: localPreview(ad.ph), cat: Number.isSafeInteger(ad.cat) ? ad.cat : null});
  });
  return cards;
 }

 /* ---------- тост ---------- */
 var toastT; function toast(msg) { var t = $('#toast'); t.textContent = msg; t.hidden = false; clearTimeout(toastT); toastT = setTimeout(function () { t.hidden = true; }, 2800); }

 /* ---------- тема: клавиша ---------- */
 var key = $('#themeKey');
 function syncKey() { var light = document.documentElement.getAttribute('data-theme') === 'light'; key.setAttribute('aria-pressed', String(light)); key.setAttribute('aria-label', light ? 'Включить тёмную тему' : 'Включить светлую тему'); key.title = light ? 'Светлая тема' : 'Тёмная тема'; }
 key.addEventListener('click', function () { var nt = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light'; document.documentElement.setAttribute('data-theme', nt); store.set('vs_theme', nt); syncKey(); });
 syncKey();

 /* ---------- подсказки «?» (наведение + держится на окне; телефон — нажатие; Esc) ---------- */
 var HINTS = window.VS_HINTS || {};
 var LOCAL = {
  free: ['Что бесплатно', 'Размещать объявления можно бесплатно в пределах лимитов вашей категории. Платные только дополнительные услуги — их цена всегда видна до оплаты.', '/pages/listing-limits/'],
  vip: ['VIP-объявления', 'Платное размещение: объявление показывается в этой полосе и выше в выдаче на выбранный срок. Цена и срок видны до оплаты, часть можно оплатить ВикКойнами.', '/pages/vip-rules/'],
  biz: ['ВикСейл для бизнеса', 'Магазин, Профи-профиль, реклама и статистика — в одном кабинете. Подключается по тарифу; условия заранее на странице тарифов.', '/pages/business-subscriptions/'],
  vikcoin: ['Что такое ВикКойны', 'Бонусы ВикСейл: 1 ВикКойн = 1 ₽ скидки на платные услуги сайта. Это не деньги — их нельзя вывести или передать.', '/pages/vikcoins/'],
  earn: ['Как получить', 'За полезные действия на сайте: подтверждение профиля, первые объявления, приглашение друзей и другие. Полный список — на странице ВикКойнов.', '/pages/vikcoins/'],
  balance: ['Баланс и срок', 'Баланс виден в кошельке. У каждого начисления свой срок — о сгорании напомним заранее.', '/account/wallet/'],
  pay: ['Оплата ВикКойнами', 'ВикКойнами можно оплатить до 50 % цены платной услуги, остальное — деньгами. На акционные цены и пополнение не действует.', '/pages/vikcoins/']
 };
 function hintData(k) { var h = HINTS[k]; if (h && h.title) return [h.title, h.text, h.link]; return LOCAL[k] || ['Подсказка', '', '']; }
 var pop = null, popBtn = null, closeT = null;
 function hideHint() { if (pop) { pop.remove(); pop = null; } if (popBtn) { popBtn.setAttribute('aria-expanded', 'false'); popBtn = null; } }
 function showHint(btn) {
  clearTimeout(closeT); if (popBtn === btn) return; hideHint();
  var d = hintData(btn.getAttribute('data-q'));
  pop = el('div', 'pop'); pop.id = 'vhPop'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', d[0]);
  var x = el('button', 'x', '×'); x.type = 'button'; x.setAttribute('aria-label', 'Закрыть'); x.addEventListener('click', hideHint);
  pop.appendChild(x); pop.appendChild(el('b', null, d[0])); pop.appendChild(el('p', null, d[1]));
  if (d[2] && /^\/[a-z0-9\-\/?=&_]*$/i.test(d[2])) { var a = el('a', null, 'Подробнее'); a.href = d[2]; pop.appendChild(a); }
  pop.addEventListener('mouseenter', function () { clearTimeout(closeT); });
  pop.addEventListener('mouseleave', schedule);
  document.body.appendChild(pop);
  var r = btn.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
  var left = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8);
  var top = r.bottom + 8; if (top + h > window.innerHeight - 8) top = Math.max(8, r.top - h - 8);
  pop.style.left = left + 'px'; pop.style.top = top + 'px';
  popBtn = btn; btn.setAttribute('aria-expanded', 'true'); btn.setAttribute('aria-controls', 'vhPop');
 }
 function schedule() { clearTimeout(closeT); closeT = setTimeout(hideHint, 200); }
 var finePointer = window.matchMedia && matchMedia('(hover: hover) and (pointer: fine)').matches;
 document.addEventListener('mouseover', function (e) { var b = e.target.closest && e.target.closest('.q'); if (b && finePointer) showHint(b); });
 document.addEventListener('mouseout', function (e) { var b = e.target.closest && e.target.closest('.q'); if (b && finePointer && !(e.relatedTarget && pop && pop.contains(e.relatedTarget))) schedule(); });
 document.addEventListener('click', function (e) {
  var b = e.target.closest && e.target.closest('.q');
  if (b) { e.preventDefault(); if (popBtn === b && !finePointer) hideHint(); else showHint(b); return; }
  if (pop && !pop.contains(e.target)) hideHint();
 });
 document.addEventListener('focusin', function (e) { if (e.target.classList && e.target.classList.contains('q')) showHint(e.target); });
 document.addEventListener('focusout', function (e) { if (e.target.classList && e.target.classList.contains('q') && !(e.relatedTarget && pop && pop.contains(e.relatedTarget))) schedule(); });
 document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && pop) { var b = popBtn; hideHint(); if (b) b.focus(); } });
 window.addEventListener('scroll', function () { if (pop && !finePointer) hideHint(); }, {passive: true});
 window.addEventListener('resize', hideHint);

 /* ---------- город ---------- 17.10: общий помощник ядра «Подсказка городов» (VsCity, js/vs-city.min.js) — с первой буквы, раскладка, опечатки,
    «Вся Россия» и «Определить автоматически»; без ядра — прежний простой список (запасной путь) */
 var city = store.get('vs_city') || 'Вся Россия';
 if (!window.VsCity && !window.VsCityBoot && D.cities.indexOf(city) < 0) city = 'Вся Россия';
 if (typeof city !== 'string' || city.length > 80) city = 'Вся Россия';
 var dlg = $('#cityDlg'), list = $('#cityList'), filt = $('#cityFilter');
 function applyCity() {
  $('#cityName').textContent = city;
  $('#cityInput').value = city === 'Вся Россия' ? '' : city;
  $('#heroCity').textContent = city === 'Вся Россия' ? 'по всей России' : 'в городе ' + city;
  var near = $('#seg [data-f="near"]'); near.textContent = city === 'Вся Россия' ? 'Рядом' : 'В городе';
 }
 function pickCity(c) { city = c; store.set('vs_city', c); applyCity(); if (dlg.open) dlg.close(); renderFeed(); toast('Город: ' + c); }
 var vc = null;
 function vcAttach() { if (!vc && window.VsCity) vc = window.VsCity.attach(filt, { list: list, all: true, geo: true, onPick: function (c) { pickCity(c.all ? 'Вся Россия' : c.name); if (window.VsCity.setCurrent) window.VsCity.setCurrent(c); } }); return vc; }
 vcAttach();   /* 17.10: на сайте помощник грузится лёгким загрузчиком vs-city-boot только по нажатию «Вся Россия» — главная не тяжелеет */
 /* плашка «Ваш город — …? Да» и выбор в других местах (ядро vs-city) → шапка и лента главной */
 document.addEventListener('vs-city:change', function (e) { var n = e.detail && (e.detail.all ? 'Вся Россия' : e.detail.name); if (!n || n === city) return; city = n; store.set('vs_city', n); applyCity(); renderFeed(); });
 function drawCities() {
  if (vc) { vc.refresh(); return; }
  var q = filt.value.trim().toLowerCase(); list.textContent = '';
  D.cities.filter(function (c) { return !q || c.toLowerCase().indexOf(q) >= 0; }).forEach(function (c) {
   var li = el('li'), b = el('button', null, c); b.type = 'button'; if (c === city) b.setAttribute('aria-current', 'true');
   b.addEventListener('click', function () { pickCity(c); });
   li.appendChild(b); list.appendChild(li);
  });
  if (!list.children.length) { var li2 = el('li', null, 'Не нашли такой город. Проверьте написание.'); li2.style.cssText = 'padding:10px;color:var(--mute)'; list.appendChild(li2); }
 }
 $('#cityBtn').addEventListener('click', function () {
  filt.value = ''; if (dlg.showModal) dlg.showModal(); else dlg.setAttribute('open', ''); filt.focus();
  if (!vc && window.VsCityBoot) { list.textContent = ''; window.VsCityBoot.load(function () { if (vcAttach()) vc.refresh(); else drawCities(); }); return; }
  drawCities();
 });
 $('#cityClose').addEventListener('click', function () { dlg.close(); });
 dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
 filt.addEventListener('input', function () { if (!vc) drawCities(); });
 applyCity();

 /* ---------- поиск: короткая подсказка на телефоне; пустой запрос не отправляем ---------- */
 if (window.innerWidth < 640 && !$('#q').hasAttribute('data-ph-short')) $('#q').placeholder = 'Что ищем?';   // 18.10: есть число объявлений (data-ph-short) — подсказку ставит vs-coinbar.js
 $('.find').addEventListener('submit', function (e) { var q = $('#q'); q.value = q.value.trim().slice(0, 120); syncSearchFilter(e.currentTarget); if (!q.value) { e.preventDefault(); q.focus(); toast('Напишите, что ищете — например, «диван»'); } });

 /* ---------- быстрые категории ---------- */
 var shelf = $('#shelf'), subs = $('#subs'), selCat = null;
 D.cats.forEach(function (c) {
  var a = el('a', 'cat'); var slug = safeSlug(c.slug); a.href = '/category/' + slug + '/'; a.setAttribute('role', 'tab'); a.setAttribute('aria-selected', 'false'); a.dataset.id = c.id;
  if (c.ic) { var img = el('img'); img.src = 'assets/cat/' + c.ic + '.webp'; img.width = 56; img.height = 56; img.alt = ''; img.decoding = 'async'; a.appendChild(img); }
  a.appendChild(el('span', 'cat__t', c.t)); a.appendChild(el('span', 'cat__n num', fmt(c.n)));
  a.setAttribute('aria-label', c.t + ', ' + fmt(c.n) + ' объявлений');
  shelf.appendChild(a);
 });
 function drawSubs(c) {
  subs.textContent = '';
  if (!c) {
   subs.appendChild(el('span', 'subs__lbl', 'Часто ищут:'));
   D.popular.forEach(function (p) { var a = el('a', 'chip', p); a.href = '/search/?q=' + encodeURIComponent(p); subs.appendChild(a); });
   return;
  }
  subs.appendChild(el('span', 'subs__lbl', c.t + ':'));
  c.subs.forEach(function (s) { var a = el('a', 'chip', s); a.href = '/category/' + safeSlug(c.slug) + '/?sub=' + encodeURIComponent(s); subs.appendChild(a); });
  var all = el('a', 'subs__all', 'Все в «' + c.t + '» →'); all.href = '/category/' + safeSlug(c.slug) + '/'; subs.appendChild(all);
 }
 function pick(a) {
  $$('.cat', shelf).forEach(function (x) { x.setAttribute('aria-selected', String(x === a)); });
  selCat = a ? catById(+a.dataset.id) : null; drawSubs(selCat);
 }
 /* ПК: наведение показывает подкатегории, клик ведёт в категорию. Касание: первое — показать подкатегории, второе — перейти. */
 shelf.addEventListener('mouseover', function (e) { var a = e.target.closest('.cat'); if (a && finePointer) pick(a); });
 shelf.addEventListener('focusin', function (e) { var a = e.target.closest('.cat'); if (a) pick(a); });
 shelf.addEventListener('click', function (e) { var a = e.target.closest('.cat'); if (a && !finePointer && a.getAttribute('aria-selected') !== 'true') { e.preventDefault(); pick(a); } });
 drawSubs(null);

 /* ---------- карточка объявления ---------- */
 function card(ad, vip) {
  var c = catById(ad.cat);
  var art = el('article', 'card' + (vip ? ' card--vip' : ''));
  var ph = el('div', 'card__ph'), preview = localPreview(ad.ph);
  function showNoPhoto() {
   ph.classList.add('card__ph--none');
   var label = el('span', null, 'без фото');
   ph.insertBefore(label, ph.firstChild);
   if (c && c.ic) {
    var icon = el('img'); icon.alt = ''; icon.width = 64; icon.height = 64;
    icon.loading = 'lazy'; icon.decoding = 'async';
    icon.addEventListener('error', function () { icon.remove(); }, {once: true});
    icon.src = 'assets/cat/' + c.ic + '.webp';
    ph.insertBefore(icon, label);
   }
  }
  if (preview) {
   var img = el('img'); img.loading = 'lazy'; img.decoding = 'async';
   img.alt = ad.t; img.width = 320; img.height = 240;
   img.addEventListener('error', function () { img.remove(); showNoPhoto(); }, {once: true});
   img.src = preview; ph.appendChild(img);
  } else showNoPhoto();
  var fav = el('button', 'card__fav vs-fav'); fav.type = 'button'; fav.setAttribute('data-fav-id', ad.id); var fs = el('span'); fs.appendChild(svg('i-heart')); fav.appendChild(fs);
  fav.setAttribute('aria-pressed', 'false'); fav.setAttribute('aria-label', 'В избранное');
  ph.appendChild(fav); art.appendChild(ph);
  var b = el('div', 'card__b');
  var price = ad.p > 0 ? fmt(ad.p) + ' ' + (ad.u || '₽') : (ad.u || 'Цена не указана');
  b.appendChild(el('div', 'card__p num', price));
  var t = el('a', 'card__t', ad.t); t.href = '/ad/' + (+ad.id) + '/'; b.appendChild(t);
  var m = el('div', 'card__m'); m.appendChild(el('span', null, ad.c)); m.appendChild(el('span', null, ago(ad.m))); b.appendChild(m);
  art.appendChild(b);
  return art;
 }

 /* ---------- VIP-полоса: бесконечная карусель (17.10) ----------
    Почему раньше «стрелки не двигали»: карточки растягивались (1fr) и все 6 VIP помещались в ширину — прокручивать было нечего;
    на 1280 px запас был 226 px — первый клик доходил до упора, дальше полоса стояла.
    Сейчас: круг без упора — копии карточек по краям + тихий перенос позиции на длину круга (кадр тот же, перескока не видно).
    Стрелки, клавиши ← → и автошаг — по ОДНОЙ карточке (частые нажатия складываются), свайп и тачпад — родная прокрутка с прилипанием.
    Автошаг: ПК 5 с, телефон/планшет 6 с; сдвиг 700/800 мс; пауза — наведение мыши, касание, фокус внутри, вкладка скрыта, полоса не на экране;
    продолжение через 7 с после последнего действия человека; «уменьшить движение» — автошага нет (кнопка ▶ включает по желанию).
    Порядок карточек выдаёт сервер («справедливая очередь», GET /api/v7/vip/rail — протокол 44, раздел 7), настройки — window.VH_VIP из админки. */
 var rail = $('#vipRail'), vipBox = rail.closest('.vip'), vipLive = $('#vipLive'), vipPlay = $('#vipPlay');
 var VC = window.VH_VIP || {};
 function vnum(v, d, lo, hi) { v = +v; return v === v && v >= lo && v <= hi ? v : d; }
 var coarse = !!(window.matchMedia && matchMedia('(pointer: coarse)').matches);
 var VIP = {
  auto: VC.auto !== false,
  step: vnum(coarse ? VC.stepTouch : VC.step, coarse ? 6000 : 5000, 3000, 15000),
  anim: vnum(coarse ? VC.animTouch : VC.anim, coarse ? 800 : 700, 300, 1200),
  resume: vnum(VC.resume, 7000, 3000, 30000),
  portion: vnum(VC.portion, 24, 6, 60),
  cap: 60,
  api: typeof VC.endpoint === 'string' && /^\/[a-z0-9\/_.-]+$/i.test(VC.endpoint) && VC.endpoint.indexOf('//') < 0 ? VC.endpoint : '',
  beacon: typeof VC.beacon === 'string' && /^\/[a-z0-9\/_.-]+$/i.test(VC.beacon) && VC.beacon.indexOf('//') < 0 ? VC.beacon : ''
 };
 var vItems = [], vNext = typeof VC.next === 'string' ? VC.next : null, vPending = null, vLoading = false;
 function okAd(a) { return a && (+a.id) > 0 && typeof a.t === 'string' && a.t.length < 300; }
 (Array.isArray(VC.items) ? VC.items : D.vip).forEach(function (a) { if (okAd(a)) vItems.push(a); });
 var L = 0, C = 0, pitch = 0, cards = [], busy = null, vTimer = 0, vHold = 0;
 var st = {hover: false, focus: false, hidden: document.hidden, off: false, user: !VIP.auto || reduce};
 if (VIP.auto) try { if (store.get('vs_vip_auto') === '0') st.user = true; else if (store.get('vs_vip_auto') === '1') st.user = false; } catch (e) {}

 function mod(a, n) { return ((a % n) + n) % n; }
 function vBuild(anchorId, offset) {
  var n = vItems.length; rail.textContent = ''; cards = [];
  if (!n) { vipBox.closest('section').hidden = true; return; }
  L = n; while (L < 10) L += n;           /* круг не короче 10 карточек: при 1–9 VIP список повторяется, повторы — «эхо», скрыты от чтения экрана */
  C = Math.min(L, 12);                     /* копий с каждой стороны: хватает и на широкий экран, и на быстрый свайп */
  var f = document.createDocumentFragment();
  for (var i = -C; i < L + C; i++) {
   var k = mod(i, L), ad = vItems[k % n], c = card(ad, true), echo = i < 0 || i >= L || k >= n;
   c.setAttribute('data-k', String(k % n));
   if (echo) { c.setAttribute('aria-hidden', 'true'); $$('a,button', c).forEach(function (x) { x.tabIndex = -1; }); }
   else { c.setAttribute('role', 'group'); c.setAttribute('aria-roledescription', 'слайд'); c.setAttribute('aria-label', (k + 1) + ' из ' + n); }
   cards.push(c); f.appendChild(c);
  }
  rail.appendChild(f); vMeasure();
  var start = 0; if (anchorId != null) for (var j = 0; j < n; j++) if (vItems[j].id === anchorId) { start = j; break; }
  vJump((C + start) * pitch + (offset || 0));
 }
 function vMeasure() { if (cards.length > 1) { var a = cards[0].getBoundingClientRect(), b = cards[cards.length - 1].getBoundingClientRect(); pitch = (b.left - a.left) / (cards.length - 1); } }
 function vJump(x) { rail.style.scrollSnapType = 'none'; rail.scrollLeft = x; rail.style.scrollSnapType = ''; }
 function vIdx() { return pitch ? Math.round(rail.scrollLeft / pitch) : 0; }
 function vVis() { return pitch ? Math.ceil(rail.clientWidth / pitch) : 1; }
 /* тихий перенос: позиция в копиях → та же картинка в основном круге */
 function vNorm() {
  if (!pitch || busy) return;
  var i = vIdx(), d = 0;
  if (i < C) d = L; else if (i >= C + L) d = -L;
  if (d) vJump(rail.scrollLeft + d * pitch);
  vApplyPending();
 }
 function ease(t) { return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }
 function easeOut(t) { return 1 - Math.pow(1 - t, 3); }
 function vGo(dir, byUser) {
  if (!pitch || !L) return;
  var from = rail.scrollLeft, to;
  if (busy) { to = busy.to + dir * pitch; } else { vNorm(); from = rail.scrollLeft; to = Math.round(from / pitch) * pitch + dir * pitch; }
  /* цель ушла далеко в копии (частые нажатия) — переносим и текущую позицию, и цель на длину круга, на экране ничего не меняется */
  var lim = (C + L + C - vVis() - 1) * pitch;
  if (to > lim || to < pitch) { var s = (to > lim ? -L : L) * pitch; rail.style.scrollSnapType = 'none'; rail.scrollLeft = rail.scrollLeft + s; from = rail.scrollLeft; to += s; }
  else from = rail.scrollLeft;
  var first = !busy, t0 = performance.now(), dur = VIP.anim;
  if (busy) cancelAnimationFrame(busy.id);
  if (reduce) { vJump(to); busy = null; vDone(byUser); return; }
  rail.style.scrollSnapType = 'none';
  busy = {to: to, id: 0};
  var b = busy;
  (function frame(now) {
   if (busy !== b) return;
   var p = Math.min(1, (now - t0) / dur);
   rail.scrollLeft = from + (to - from) * (first ? ease(p) : easeOut(p));
   if (p < 1) b.id = requestAnimationFrame(frame);
   else { rail.scrollLeft = to; rail.style.scrollSnapType = ''; busy = null; vNorm(); vDone(byUser); }
  })(t0);
 }
 function vDone(byUser) {
  var i = mod(vIdx() - C, L), n = vItems.length, ad = vItems[i % n];
  if (byUser && vipLive && ad) vipLive.textContent = 'VIP ' + (i % n + 1) + ' из ' + n + ': ' + ad.t;
  if (VIP.api && vNext && !vLoading && !vPending && (i % n) >= n - 2 * vVis() - 4) vLoad();
  vPlan();
 }
 /* ---- подгрузка следующей порции (сайт: если VIP больше, чем в первой порции) ---- */
 function vLoad() {
  vLoading = true;
  var u = VIP.api + '?cursor=' + encodeURIComponent(vNext) + '&limit=' + VIP.portion;
  fetch(u, {credentials: 'same-origin', headers: {'Accept': 'application/json'}}).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
   vLoading = false; if (!j || !Array.isArray(j.items)) { vNext = null; return; }
   var have = {}; vItems.forEach(function (a) { have[a.id] = 1; });
   var add = j.items.filter(function (a) { return okAd(a) && !have[a.id]; });
   vNext = typeof j.next === 'string' && j.next.length < 200 ? j.next : null;
   if (add.length) vPending = add; vNorm();
  }).catch(function () { vLoading = false; vNext = null; });
 }
 /* новые карточки вставляем, только когда место стыка круга за краем экрана — видимые карточки не меняются */
 function vApplyPending() {
  if (!vPending || busy) return;
  var n = vItems.length, i = mod(vIdx() - C, L) % n, drop = Math.max(0, n + vPending.length - VIP.cap);
  if (i + vVis() + 1 > n || i < drop + 1 || L !== n) return;
  var off = rail.scrollLeft - vIdx() * pitch, id = vItems[i].id;
  vItems = vItems.slice(drop).concat(vPending); vPending = null;
  vBuild(id, off);
 }
 /* ---- автошаг ---- */
 function vCan() { return !(st.hover || st.focus || st.hidden || st.off || st.user) && L > 1; }
 function vPlan() {
  clearTimeout(vTimer);
  if (!vCan() || busy) return;
  var wait = Math.max(VIP.step, vHold - Date.now());
  vTimer = setTimeout(function () { if (vCan() && !busy) vGo(1, false); else vPlan(); }, wait);
 }
 function vTouch() { vHold = Date.now() + VIP.resume; vPlan(); }
 function vPaint() {
  if (!vipPlay) return;
  var on = !st.user;
  vipPlay.setAttribute('aria-pressed', String(!on));
  vipPlay.setAttribute('aria-label', on ? 'Остановить автопрокрутку VIP' : 'Включить автопрокрутку VIP');
  vipPlay.title = on ? 'Остановить автопрокрутку' : 'Включить автопрокрутку';
  var u = vipPlay.querySelector('use'); if (u) u.setAttribute('href', on ? '#i-pause' : '#i-play');
 }

 vBuild(null, 0);
 if (L) {
  $$('[data-rail]').forEach(function (b) { b.addEventListener('click', function () { vTouch(); vGo(+b.getAttribute('data-rail') < 0 ? -1 : 1, true); }); });
  if (vipPlay) vipPlay.addEventListener('click', function () { st.user = !st.user; store.set('vs_vip_auto', st.user ? '0' : '1'); vPaint(); vHold = 0; vPlan(); });
  vPaint();
  vipBox.addEventListener('keydown', function (e) {
   if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight' || e.altKey || e.ctrlKey || e.metaKey) return;
   if (e.target.closest('input,textarea,select,[contenteditable]')) return;
   e.preventDefault(); vTouch(); vGo(e.key === 'ArrowLeft' ? -1 : 1, true);
  });
  vipBox.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') { st.hover = true; vPlan(); } });
  vipBox.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') { st.hover = false; vTouch(); } });
  vipBox.addEventListener('focusin', function () { st.focus = true; vPlan(); });
  vipBox.addEventListener('focusout', function (e) { if (!vipBox.contains(e.relatedTarget)) { st.focus = false; vTouch(); } });
  /* касание, свайп, колесо/тачпад — человек сам листает: пауза и продолжение через 7 с */
  ['pointerdown', 'touchstart', 'wheel'].forEach(function (t) { rail.addEventListener(t, function () { if (busy) { cancelAnimationFrame(busy.id); busy = null; rail.style.scrollSnapType = ''; } vTouch(); }, {passive: true}); });
  var endT = 0;
  rail.addEventListener('scroll', function () { if (busy) return; clearTimeout(endT); endT = setTimeout(vNorm, 160); }, {passive: true});
  rail.addEventListener('click', function (e) {
   var b = e.target.closest('.card__fav'); if (!b) return;
   setTimeout(function () { var id = b.getAttribute('data-fav-id'), p = b.getAttribute('aria-pressed'), l = b.getAttribute('aria-label');
    $$('.card__fav', rail).forEach(function (x) { if (x !== b && x.getAttribute('data-fav-id') === id) { x.setAttribute('aria-pressed', p); if (l) x.setAttribute('aria-label', l); } }); }, 0);
  }, true);
  document.addEventListener('visibilitychange', function () { st.hidden = document.hidden; if (!st.hidden) vHold = Date.now(); vPlan(); });
  if ('IntersectionObserver' in window) new IntersectionObserver(function (es) { st.off = !es[0].isIntersecting; vPlan(); }, {threshold: .5}).observe(rail);
  var rzT = 0, rzI = 0;
  window.addEventListener('resize', function () { if (!rzT) rzI = mod(vIdx() - C, L); clearTimeout(rzT); rzT = setTimeout(function () { rzT = 0; vMeasure(); vJump((C + rzI) * pitch); }, 150); }, {passive: true});
  /* учёт показов (сайт): карточка видна наполовину 1 с — один показ за просмотр страницы; отправка пачкой */
  if (VIP.beacon && 'IntersectionObserver' in window && navigator.sendBeacon) {
   var seen = {}, queue = [], tm = {};
   var io = new IntersectionObserver(function (es) { es.forEach(function (en) { var ad = vItems[+en.target.getAttribute('data-k')]; if (!ad) return; var id = +ad.id; if (en.isIntersecting) { if (!seen[id] && !tm[id]) tm[id] = setTimeout(function () { seen[id] = 1; queue.push(id); tm[id] = 0; }, 1000); } else if (tm[id]) { clearTimeout(tm[id]); tm[id] = 0; } }); }, {root: rail, threshold: .5});
   var watch = function () { io.disconnect(); cards.forEach(function (c) { io.observe(c); }); };
   watch(); new MutationObserver(watch).observe(rail, {childList: true});
   var flush = function () { if (queue.length) { navigator.sendBeacon(VIP.beacon, new Blob([JSON.stringify({ids: queue.splice(0, 100)})], {type: 'application/json'})); } };
   setInterval(flush, 15000); window.addEventListener('pagehide', flush);
  }
  vPlan();
 }

 /* ---------- первая порция ленты ---------- */
 var ROWS = 30, ADS = window.VH_ADS || {sideMax: 4, sideMin: 2, nativePer150: 8, allow: [], native: []};
 var grid = $('#grid'), moreBtn = $('#moreBtn'), filter = 'all', cols = 0, feed = D.ads;
 var hasNativeAds = Array.isArray(ADS.native) && ADS.native.length > 0;
 var mqNarrow = window.matchMedia ? matchMedia('(max-width:1000px)') : {matches: false};
 function pass(ad) {
  if (filter === 'photo') return !!ad.ph;
  if (filter === 'today') return ad.today === true;
  if (filter === 'near') return city === 'Вся Россия' ? true : ad.c === city;
  return true;
 }
 function searchFilter() { return filter === 'photo' || filter === 'today' ? filter : ''; }
 function syncSearchFilter(form) {
  $$('input[data-vs-search-filter]', form).forEach(function (input) { input.parentNode.removeChild(input); });
  var name = searchFilter(); if (!name) return;
  var input = el('input'); input.type = 'hidden'; input.name = name; input.value = '1';
  input.setAttribute('data-vs-search-filter', ''); form.appendChild(input);
 }
 function searchUrl() {
  var params = [], name = searchFilter();
  if (city && city !== 'Вся Россия') params.push('city=' + encodeURIComponent(city));
  if (name) params.push(name + '=1');
  return '/search/' + (params.length ? '?' + params.join('&') : '');
 }
 function getCols() { var t = getComputedStyle(grid).gridTemplateColumns; return t && t !== 'none' ? Math.max(1, t.trim().split(/\s+/).length) : 1; }
 /* 19.10 CLS: заглушка content-visibility у каждой карточки = реальная высота её ряда (замер только новых карточек, при смене ширины — всех; без рамок и отступов — заглушка задаёт размер содержимого). Было: 300px на всех → при прокрутке лента «сжималась» и сдвигала рекламу справа (.ad-seg, CLS до 0,1 на ПК) */
 function fixCI(all) { var c = grid.children, n = c.length, i, k, s, ex = -1, t = [], h = [], row = {}, cv = []; for (i = 0; i < n; i++) { cv[i] = c[i].classList && c[i].classList.contains('card') && (all || !c[i].style.containIntrinsicSize); if (cv[i]) { c[i].style.contentVisibility = 'visible'; c[i].style.alignSelf = 'start'; } } for (i = 0; i < n; i++) { if (!cv[i]) continue; t[i] = c[i].offsetTop; h[i] = c[i].getBoundingClientRect().height; row[t[i]] = Math.max(row[t[i]] || 0, h[i]); } for (i = 0; i < n; i++) if (cv[i]) { if (ex < 0) { s = getComputedStyle(c[i]); ex = parseFloat(s.borderTopWidth) + parseFloat(s.borderBottomWidth) + parseFloat(s.paddingTop) + parseFloat(s.paddingBottom) || 0; } c[i].style.contentVisibility = c[i].style.alignSelf = ''; k = row[t[i]] - ex; if (k > 50) c[i].style.containIntrinsicSize = 'auto ' + k.toFixed(2) + 'px'; } }
 /* ---------- нативная рекламная карточка home_feed_native: размер как у объявления, пометка «Реклама», рекламодатель, erid ----------
    Ссылка рекламодателя — ТОЛЬКО https и только домен из белого списка (на сайте — из админки «Реклама»); иначе — наша страница /pages/advertise/. */
 function adUrl(u) {
  var m = /^https:\/\/([a-z0-9.-]+)(?::\d{2,5})?(?:[\/?#][^\s"'<>\\]*)?$/i.exec(String(u || ''));
  if (!m) return '';
  var host = m[1].toLowerCase(), allow = ADS.allow || [];
  for (var i = 0; i < allow.length; i++) { var d = String(allow[i]).toLowerCase(); if (host === d || host.slice(-(d.length + 1)) === '.' + d) return m[0]; }
  return '';
 }
 function nativeCard(n) {
  var list = ADS.native || []; var ad = list[n % Math.max(1, list.length)] || {};
  var href = adUrl(ad.url), ext = !!href;
  var art = el('article', 'card card--ad'); art.setAttribute('data-slot', 'home_feed_native'); art.setAttribute('data-ad', '');   /* data-ad — по нему полоса №5 держит 2 ряда */ art.setAttribute('aria-label', 'Реклама');
  var preview = localPreview(ad.ph);
  var ph = el('div', 'card__ph' + (preview ? '' : ' card__ph--none'));
  var img = el('img'); img.loading = 'lazy'; img.decoding = 'async';
  if (preview) { img.src = preview; img.alt = ''; img.width = 320; img.height = 240; }
  else { img.src = 'assets/img/cube.webp'; img.alt = ''; img.width = 64; img.height = 64; }
  ph.appendChild(img); ph.appendChild(el('span', 'card__adtag', 'Реклама')); art.appendChild(ph);
  var b = el('div', 'card__b');
  var t = el('a', 'card__t', ad.t || 'Место для рекламы в ленте');
  t.href = ext ? href : '/pages/advertise/';
  if (ext) { t.target = '_blank'; t.rel = 'sponsored noopener noreferrer'; }
  b.appendChild(t);
  b.appendChild(el('div', 'card__adv', (ad.adv || 'Рекламодатель: <из договора>') + ' · erid: ' + (ad.erid || '<из ОРД>')));
  b.appendChild(el('span', 'card__go', ext ? 'Перейти на сайт ↗' : 'Как разместить'));
  art.appendChild(b); return art;
 }
 /* где стоят рекламные карточки в порции из 30 рядов: не в первом ряду ленты, не в соседних рядах, в разных колонках подряд;
    «случайно», но одинаково при каждой перерисовке (зерно = номер порции + число колонок). Сколько — ADS.nativePer150 на 150 ячеек. */
 var planCache = {}, SF = (ADS.strip || {}).f || [8, 8, 4, 3], SS = (ADS.strip || {}).s || [12, 12, 6, 5];
 /* ряд R (с начала ленты) в пределах 2 рядов от полосы №5: полосы — после f рядов и дальше через s (как в vs-infeed.min.js) */
 function nearStrip(R) { var c = Math.min(cols, 3), f = SF[c], s = SS[c], d; if (R < f - 2) return false; d = ((R - f) % s + s) % s; return d >= s - 2 || d <= 1; }
 function plan(page) {
  var key = page + ':' + cols; if (planCache[key]) return planCache[key];
  var cells = ROWS * cols, K = Math.floor(cells * (+ADS.nativePer150 || 0) / 150), out = {};
  var seed = (page + 1) * 9301 + cols * 49297, rnd = function () { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  var band = K ? ROWS / K : 0, lastRow = -1, lastCol = -1; /* -1: первый ряд порции пустой от рекламы — нет соседства на стыке порций и в первом ряду ленты */
  for (var k = 0; k < K; k++) {
   var r0 = Math.floor(k * band), r1 = Math.max(r0, Math.floor((k + 1) * band) - 1), r = r0 + Math.floor(rnd() * (r1 - r0 + 1));
   if (r - lastRow < 2) r = lastRow + 2;
   while (r <= r1 && nearStrip(page * ROWS + r)) r++;   /* 19.10: не ближе 2 рядов к полосе №5 (консилиум) */
   if (r > r1 || r >= ROWS) continue;
   var c = Math.floor(rnd() * cols); if (c === lastCol) c = (c + 1) % cols;
   out[r * cols + c] = 1; lastRow = r; lastCol = c;
  }
  return (planCache[key] = out);
 }
 function isAdCell(cell) { var per = ROWS * cols; return !!plan(Math.floor(cell / per))[cell % per]; }
 function build(list) {
  var frag = document.createDocumentFragment(), i = 0, nAd = 0;
  for (var cell = 0; i < list.length; cell++) {
   if (hasNativeAds && isAdCell(cell)) frag.appendChild(nativeCard(nAd++));
   else frag.appendChild(card(list[i++], false));
  }
  return frag;
 }
 function renderTick() {
  /* «Только что добавили»: 8 последних. Б и В показывают 3 строки (CSS), А — бегущая строка: вторая копия списка (aria-hidden) для бесшовной прокрутки. */
  var t = $('#tick'); t.textContent = '';
  var top = feed.slice(0, 8);
  function item(ad, dup) {
   var li = el('li', dup ? 'tick__dup' : null), a = el('a'); a.href = '/ad/' + (+ad.id) + '/';
   if (dup) { li.setAttribute('aria-hidden', 'true'); a.tabIndex = -1; }
   a.appendChild(el('span', 'tick__t', ad.t)); a.appendChild(el('span', 'tick__p num', ad.p > 0 ? fmt(ad.p) + ' ' + (ad.u || '₽') : (ad.u || '')));
   a.appendChild(el('span', 'tick__m', [ad.c, ago(ad.m)].filter(isText).join(' · '))); li.appendChild(a); return li;
  }
  top.forEach(function (ad) { t.appendChild(item(ad, false)); });
  top.forEach(function (ad) { t.appendChild(item(ad, true)); });
  t.style.setProperty('--marq', Math.max(30, top.length * 6) + 's');
 }
 /* 19.10 приёмка (клик ≤ 100 мс): после нажатия «Все / Рядом / С фото / За сегодня» карточки рисуются сразу, а подгонка высот рядов (fixCI) и боковой колонки — после отрисовки. Сдвиг от клика CLS не считает (это реакция на действие человека), при загрузке страницы — как было, сразу. */
var uiAct=0;function afterFeed(){if(uiAct){uiAct=0;requestAnimationFrame(function(){setTimeout(function(){fixCI();layoutSide();},0);});}else{fixCI();layoutSide();}}
 function renderFeed() {
  renderTick();
  cols = getCols();
  var list = feed.filter(pass);
  grid.textContent = '';
  if (list.length) grid.appendChild(build(list));
  else {
   var e = el('div', 'empty'); e.style.gridColumn = '1/-1';
   var message = !D.available ? 'Объявления временно недоступны.' :
    (feed.length ? 'В загруженной порции по этому фильтру пока пусто.' : 'Пока нет опубликованных объявлений.');
   e.appendChild(el('p', null, message));
   if (D.available) {
    var a = el('a', 'btn btn--sm', 'Открыть поиск'); a.href = searchUrl(); a.style.marginTop = '12px'; e.appendChild(a);
   }
   grid.appendChild(e);
  }
  if (moreBtn) moreBtn.hidden = list.length === 0;
  afterFeed();
 }
 $('#seg').addEventListener('click', function (e) {
  var b = e.target.closest('button'); if (!b) return; filter = b.getAttribute('data-f'); syncSearchFilter($('.find'));
  $$('#seg button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); }); uiAct=1;renderFeed();
 });
 if (moreBtn) moreBtn.addEventListener('click', function () { location.assign(searchUrl()); });
 /* смена ширины: другое число колонок → перестроить те же ряды; планшет↔ПК — реклама в ленте/справа */
 var rT; window.addEventListener('resize', function () { clearTimeout(rT); rT = setTimeout(function () { if (getCols() !== cols) renderFeed(); else { fixCI(true); layoutSide(); } }, 120); });
 if (mqNarrow.addEventListener) mqNarrow.addEventListener('change', renderFeed);

 /* ---------- правая колонка: липкие рекламные места home_right_1…4 (2–4 по высоте ленты) ---------- */
 var adRail = $('#adRail'), sideCount = 0;
 function sideSlot(i, size) {
  var seg = el('div', 'ad-seg'), box = el('div', 'adslot adslot--side'); box.setAttribute('data-slot', 'home_right_' + i); box.setAttribute('data-size', size);
  box.setAttribute('role', 'complementary'); box.setAttribute('aria-label', 'Реклама');
  var a = el('a', 'adslot__ph adslot__ph--' + size); a.href = '/pages/advertise/';
  a.appendChild(el('b', null, 'Место для рекламы')); a.appendChild(el('span', null, 'home_right_' + i + ' · ' + size.replace('x', '×')));
  box.appendChild(el('span', 'adslot__lab', 'Реклама')); box.appendChild(a); box.appendChild(el('span', 'adslot__erid', 'Рекламодатель: <из договора> · erid: <из ОРД>'));
  seg.appendChild(box); return seg;
 }
 /* 19.10 приёмка (CLS 0): высоту каждого рекламного места справа фиксируем в px при раскладке ленты — когда над лентой появляется
    кнопка «N новых объявлений», колонка не растягивает места и реклама не «едет». Раскладка та же: пересчёт при каждой перестройке ленты. */
 function layoutSide(){layoutSide0();if(!adRail)return;var c=adRail.children,i,h=[];for(i=0;i<c.length;i++){c[i].style.height='';c[i].style.flex='';}
 for(i=0;i<c.length;i++)h[i]=c[i].getBoundingClientRect().height;for(i=0;i<c.length;i++)if(h[i]>0){c[i].style.height=h[i]+'px';c[i].style.flex='0 0 auto';}}
 function layoutSide0() {
  if (!adRail) return;
  if (mqNarrow.matches) { if (sideCount) { adRail.textContent = ''; sideCount = 0; } return; }
  var feedH = $('#feed').offsetHeight, size = adRail.clientWidth >= 300 ? '300x600' : '240x400';
  var n = Math.max(+ADS.sideMin || 2, Math.min(+ADS.sideMax || 4, Math.floor(feedH / 1800)));
  if (n === sideCount && adRail.getAttribute('data-size') === size) return;
  adRail.textContent = ''; adRail.setAttribute('data-size', size); sideCount = n;
  for (var i = 1; i <= n; i++) adRail.appendChild(sideSlot(i, size));
 }
 var fresh = $('#fresh');
 if (fresh) fresh.hidden = true;
 renderFeed();

 /* ---------- баннерная карусель: «умный кадр» + ленивая загрузка, пауза, уважение к «меньше движения» ----------
    18.10: 9 баннеров-городов (2048×768, 2,67:1; AVIF/WebP 800/1280/2048). Сценарий (психолог + маркетолог):
    7 с на слайд, плавная смена 0,8 с, круг 9 × 7 = 63 с; первым — город посетителя (или ближайший регион), гость — «честная очередь»
    (каждый заход начинается со следующего; решает маленький скрипт в <head> → window.VS_HERO). Пауза: наведение, фокус, касание (12 с),
    баннер вне экрана, вкладка в фоне, кнопка «Пауза»; «уменьшить движение» — без автопрокрутки. Подпись города — мелко, слева внизу.
    У каждого баннера в разметке — рамки надписей в пикселях картинки: data-main (главная надпись — всегда целиком)
    и data-txt (подписи и ориентиры: либо целиком в кадре, либо целиком за кадром — никогда не режем пополам).
    Подбираем самый крупный масштаб, при котором это выполняется; свободные края закрывает размытый тот же баннер.
    Кадр ставится через transform (размер картинки в раскладке не меняется → сдвигов вёрстки нет, CLS 0).
    data-minw — баннер не показываем, если место уже этой ширины (широкий баннер на телефоне — мелкий текст). */
 var board = $('#board'), slides = $$('.board__s', board), nav = $('.board__nav', board), cur = 0, timer = null, paused = reduce, active = slides.slice();
 var cityTag = $('#boardCity'), hold = {hover: false, focus: false, touch: false, off: false}, touchT = null, SLIDE_MS = 7000, ready = false;
 function boxes(str) { var out = []; String(str || '').split(';').forEach(function (b) { var n = b.split(',').map(Number); if (n.length === 4 && n.every(isFinite)) out.push(n); }); return out; }
 function inside(b, v, pad) { return b[0] >= v[0] + pad && b[1] >= v[1] + pad && b[2] <= v[2] - pad && b[3] <= v[3] - pad; }
 function apart(b, v) { return b[2] <= v[0] + 1 || b[0] >= v[2] - 1 || b[3] <= v[1] + 1 || b[1] >= v[3] - 1; }
 /* сдвиги кадра: сетка + точные положения «край кадра вплотную к краю надписи» (чтобы подпись целиком вошла или целиком ушла) */
 function steps(W, iw, sc, all, a) {
  if (iw <= W + 0.5) return [(W - iw) / 2, 0, W - iw];
  var r = [], lo = W - iw, k;
  for (k = 0; k <= 20; k++) r.push(lo * k / 20);
  all.forEach(function (b) { [b[a] - 4, b[a + 2] + 1].forEach(function (e) { r.push(-e * sc); }); [b[a + 2] + 4, b[a] - 1].forEach(function (e) { r.push(W - e * sc); }); });
  return r.filter(function (o) { return o <= 0 && o >= lo; });
 }
 /* препятствия — кнопки карусели и подпись города поверх баннера: надписи под ними не прячем */
 function hits(b, sc, ox, oy, obst) {
  for (var i = 0; obst && i < obst.length; i++) { var o = obst[i]; if (b[0] * sc + ox < o[2] && b[2] * sc + ox > o[0] && b[1] * sc + oy < o[3] && b[3] * sc + oy > o[1]) return true; }
  return false;
 }
 function frameSlide(s, W, H, obst) {
  var img = $('img', s), w = +img.getAttribute('width'), h = +img.getAttribute('height');
  if (!w || !h || !W || !H) return;
  var main = boxes(s.getAttribute('data-main'))[0] || [0, 0, w, h], txt = boxes(s.getAttribute('data-txt'));
  /* data-crop="soft" (фото-баннеры городов): кадр без размытых краёв важнее — подпись/ориентир у края можно срезать, но это штраф;
     увеличение не больше ~27 %. Главная надпись — по-прежнему всегда целиком и не под кнопками. */
  var soft = s.getAttribute('data-crop') === 'soft', UP = soft ? 16 : 32;
  /* масштабы: от «крупнее заполнения» (можно увеличить, чтобы лишняя подпись ушла за край целиком) до «весь баннер виден».
     Приоритет: 1) кадр заполнен без размытых краёв и больше подписей в кадре, меньше увеличение; 2) иначе — самый крупный допустимый масштаб. */
  var sCover = Math.max(W / w, H / h), sFit = Math.min(W / w, H / h), best = null, scales = [], k;
  for (k = 0; k <= UP; k++) scales.push({sc: sCover * Math.pow(1.015, k), up: k, down: 0});
  for (k = 1; sCover * Math.pow(0.97, k) > sFit; k++) scales.push({sc: sCover * Math.pow(0.97, k), up: 0, down: k});
  scales.push({sc: sFit, up: 0, down: k});
  scales.forEach(function (S) {
   var sc = S.sc, iw = w * sc, ih = h * sc, pad = 4 / sc, fill = iw >= W - 1 && ih >= H - 1;
   var all = [main].concat(txt), xs = steps(W, iw, sc, all, 0), ys = steps(H, ih, sc, all, 1);
   xs.forEach(function (ox) {
    ys.forEach(function (oy) {
     var v = [-ox / sc, -oy / sc, (W - ox) / sc, (H - oy) / sc];
     if (!inside(main, v, Math.min(pad, 3)) || hits(main, sc, ox, oy, obst)) return;
     var n = 0, cut = 0, u = main.slice();
     for (var i = 0; i < txt.length; i++) {
      var t = txt[i];
      if (inside(t, v, 0)) { if (hits(t, sc, ox, oy, obst)) { if (!soft) return; cut++; continue; } n++; u = [Math.min(u[0], t[0]), Math.min(u[1], t[1]), Math.max(u[2], t[2]), Math.max(u[3], t[3])]; }
      else if (!apart(t, v)) { if (!soft) return; cut++; }
     }
     var dx = (v[0] + v[2]) / 2 - (u[0] + u[2]) / 2, dy = (v[1] + v[3]) / 2 - (u[1] + u[3]) / 2;
     var score = (fill ? 1e10 + n * 1e7 - cut * 1.5e7 - S.up * (soft ? 1e6 : 1e5) : -S.down * 1e7 + n * 1e6 - cut * 1.5e6) - Math.abs(dx) - Math.abs(dy);
     if (!best || score > best.score) best = {score: score, ox: ox, oy: oy, iw: iw, ih: ih, n: n, cut: cut};
    });
   });
  });
  if (!best && obst) return frameSlide(s, W, H, null);
  if (!best) best = {ox: (W - w * sFit) / 2, oy: (H - h * sFit) / 2, iw: w * sFit, ih: h * sFit, n: 0};
  img.style.width = w + 'px'; img.style.height = h + 'px';
  img.style.transform = 'translate(' + best.ox.toFixed(1) + 'px,' + best.oy.toFixed(1) + 'px) scale(' + (best.iw / w).toFixed(5) + ')';
  /* браузер берёт файл нужного размера: ширина картинки на экране, а не ширина места */
  var sz = Math.ceil(best.iw) + 'px'; $$('source', s).concat([img]).forEach(function (e) { if (e.getAttribute('sizes') !== sz) e.setAttribute('sizes', sz); });
  s.setAttribute('data-frame', (best.iw / w).toFixed(3) + '|' + (best.iw >= W - 1 && best.ih >= H - 1 ? 'fill' : 'fit') + '|' + best.n + '/' + txt.length + (best.cut ? '|срез ' + best.cut : ''));
  var bg = $('.board__bg', s); if (bg) bg.hidden = best.iw >= W - 1 && best.ih >= H - 1;
 }
 function bgFor(s) {
  var bg = $('.board__bg', s), q = s.getAttribute('data-lqip'), img = $('img', s), src = q || (img && img.getAttribute('src'));
  if (bg && src && /^assets\/img\/(hero\/)?[a-z0-9_-]+\.webp$/.test(src) && !bg.style.backgroundImage) bg.style.backgroundImage = 'url("' + src + '")';
 }
 function load(s) {
  $$('source[data-srcset]', s).forEach(function (e) { e.setAttribute('srcset', e.getAttribute('data-srcset')); e.removeAttribute('data-srcset'); });
  var i = $('img[data-src]', s); if (i) { i.src = i.getAttribute('data-src'); i.removeAttribute('data-src'); } bgFor(s);
 }
 function drawDots() {
  nav.textContent = '';
  active.forEach(function (s, i) {
   var d = el('button', 'board__dot'), c = s.getAttribute('data-city'); d.type = 'button';
   d.setAttribute('aria-label', 'Баннер ' + (i + 1) + ' из ' + active.length + (c ? ': ' + c : ''));
   if (c) d.title = c;
   d.addEventListener('click', function () { go(i); play(); }); nav.appendChild(d);
  });
  $('.board__ctl', board).hidden = active.length < 2;
 }
 function go(i) {
  cur = (i + active.length) % active.length; load(active[cur]); if (ready && active.length > 1) load(active[(cur + 1) % active.length]);
  slides.forEach(function (s) { var on = s === active[cur]; s.classList.toggle('on', on); s.setAttribute('aria-hidden', String(!on)); s.tabIndex = on ? 0 : -1; });
  $$('.board__dot', nav).forEach(function (d, k) { d.setAttribute('aria-current', String(k === cur)); });
  if (cityTag) { var c = active[cur].getAttribute('data-city') || ''; cityTag.lastChild.textContent = c; cityTag.hidden = !c; }
 }
 var lastW = -1, lastH = -1;
 function layoutBoard() {
  var area = slides[0], W = area.clientWidth, H = area.clientHeight; if (!W || !H) return;
  if (W === lastW && H === lastH) return; lastW = W; lastH = H;
  var was = active[cur];
  active = slides.filter(function (s) { var m = +s.getAttribute('data-minw') || 0; return W >= m; });
  if (!active.length) active = [slides[0]];
  drawDots();
  /* кнопки карусели и подпись города поверх баннера (ПК/планшет) — надписи баннера не должны под ними оказаться */
  var obst = [], br = area.getBoundingClientRect();
  [$('.board__ctl', board), cityTag].forEach(function (e) {
   if (!e || e.hidden || getComputedStyle(e).position !== 'absolute') return;
   var cr = e.getBoundingClientRect(); if (cr.bottom <= br.top || cr.top >= br.bottom) return;
   obst.push([cr.left - br.left - 6, cr.top - br.top - 6, cr.right - br.left + 6, cr.bottom - br.top + 6]);
  });
  slides.forEach(function (s) { s.classList.toggle('off', active.indexOf(s) < 0); frameSlide(s, W, H, obst.length ? obst : null); }); var k = active.indexOf(was); go(k < 0 ? 0 : k);
 }
 function held() { return paused || hold.hover || hold.focus || hold.touch || hold.off || active.length < 2; }
 function play() { clearTimeout(timer); timer = null; if (!held()) timer = setTimeout(function () { if (!document.hidden) go(cur + 1); play(); }, SLIDE_MS); }
 var pb = $('#boardPause');
 function syncPause() { pb.textContent = paused ? 'Листать' : 'Пауза'; pb.setAttribute('aria-pressed', String(paused)); pb.setAttribute('aria-label', paused ? 'Листать баннеры' : 'Остановить баннеры'); board.setAttribute('aria-live', paused ? 'polite' : 'off'); }
 pb.addEventListener('click', function () { paused = !paused; syncPause(); play(); });
 $$('.board__arr', board).forEach(function (b) { b.addEventListener('click', function () { go(cur + (+b.getAttribute('data-d') || 1)); play(); }); });
 board.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') { hold.hover = true; play(); } });
 board.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') { hold.hover = false; play(); } });
 board.addEventListener('focusin', function () { hold.focus = true; play(); });
 board.addEventListener('focusout', function (e) { if (!board.contains(e.relatedTarget)) { hold.focus = false; play(); } });
 /* касание: пауза на 12 с после последнего касания; свайп влево/вправо — следующий/предыдущий (тап по баннеру — переход по ссылке) */
 var tx = null, ty = 0, swiped = false;
 board.addEventListener('touchstart', function (e) { hold.touch = true; clearTimeout(touchT); play(); var t = e.touches[0]; tx = t.clientX; ty = t.clientY; swiped = false; }, {passive: true});
 board.addEventListener('touchend', function (e) {
  var t = e.changedTouches[0]; if (tx !== null && t) { var dx = t.clientX - tx, dy = t.clientY - ty; if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.5) { swiped = true; go(cur + (dx < 0 ? 1 : -1)); } }
  tx = null; clearTimeout(touchT); touchT = setTimeout(function () { hold.touch = false; play(); }, 12000);
 }, {passive: true});
 board.addEventListener('click', function (e) { if (swiped && e.target.closest('.board__s')) { e.preventDefault(); swiped = false; } }, true);
 if ('IntersectionObserver' in window) new IntersectionObserver(function (en) { hold.off = !en[0].isIntersecting; play(); }, {threshold: 0.35}).observe(board);
 document.addEventListener('visibilitychange', play);
 /* город посетителя выбран/подтверждён — сразу показываем его баннер (или ближайшего региона) */
 document.addEventListener('vs-city:change', function (e) {
  var d = e.detail || {}, k = d.all || !window.VS_HERO || !window.VS_HERO.geo ? '' : window.VS_HERO.geo(d.name, d.region);
  for (var i = 0; k && i < active.length; i++) if (active[i].getAttribute('data-geo') === k) { if (active[cur].getAttribute('data-geo') !== k) go(i); play(); return; }
 });
 syncPause();
 var startSlug = window.VS_HERO && window.VS_HERO.start, s0 = slides.filter(function (s) { return s.getAttribute('data-slug') === startSlug; })[0] || $('.board__s.on', board) || slides[0];
 cur = Math.max(0, active.indexOf(s0));
 bgFor(s0);
 layoutBoard();
 if ('ResizeObserver' in window) new ResizeObserver(function () { requestAnimationFrame(layoutBoard); }).observe(board);
 else window.addEventListener('resize', function () { requestAnimationFrame(layoutBoard); });
 /* остальные — по очереди и лениво: следующий после загрузки страницы, дальше — за шаг до показа (go грузит текущий и следующий) */
 function idle(f) { if ('requestIdleCallback' in window) requestIdleCallback(f, {timeout: 4000}); else setTimeout(f, 2500); }
 window.addEventListener('load', function () { idle(function () { ready = true; if (active.length > 1) load(active[(cur + 1) % active.length]); }); });
 play();

 /* ---------- «ВикСейл для бизнеса»: вкладки (клик, стрелки, Home/End) ---------- */
 var bTabs = $$('.biz__tabs [role=tab]');
 function bizTab(t, focus) {
  bTabs.forEach(function (x) { var on = x === t; x.setAttribute('aria-selected', String(on)); x.tabIndex = on ? 0 : -1; var p = document.getElementById(x.getAttribute('aria-controls')); if (p) p.hidden = !on; });
  if (focus) t.focus();
 }
 bTabs.forEach(function (t, i) {
  t.addEventListener('click', function () { bizTab(t); });
  t.addEventListener('keydown', function (e) {
   var k = e.key, j = k === 'ArrowRight' ? i + 1 : k === 'ArrowLeft' ? i - 1 : k === 'Home' ? 0 : k === 'End' ? bTabs.length - 1 : null;
   if (j === null) return; e.preventDefault(); bizTab(bTabs[(j + bTabs.length) % bTabs.length], true);
  });
 });

 /* ---------- демо-панель: вид первого экрана А/Б/В (только демо; на сайт ставится один выбранный вариант) ---------- */
 var HERO_HINT = {a: 'А — баннер полосой во всю ширину и бегущая строка свежих', b: 'Б — две колонки: три свежих объявления и баннер', b20: 'Б · −20 % — та же раскладка, ниже на пятую часть', b40: 'Б · −40 % — основной (утверждён 16.10): две строки свежих и баннер', c: 'В — только баннер; свежие — сразу под категориями'};
 function setHero(v, save) {
  if (!HERO_HINT[v]) v = 'b40';
  document.documentElement.setAttribute('data-hero', v);
  $$('.demo-bar__seg button').forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-hero') === v)); });
  var hint = $('#heroHint'); if (hint) hint.textContent = HERO_HINT[v];
  if (save) {
   store.set('vs_demo_hero', v);
   try { var u = new URL(location.href); u.searchParams.set('hero', v); history.replaceState(null, '', u.pathname + u.search + u.hash); } catch (e) {}
  }
  lastW = -1; requestAnimationFrame(layoutBoard);
 }
 $$('.demo-bar__seg button').forEach(function (b) { b.addEventListener('click', function () { setHero(b.getAttribute('data-hero'), true); }); });
 setHero(document.documentElement.getAttribute('data-hero'), false);
})();
