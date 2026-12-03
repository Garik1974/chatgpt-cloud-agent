/* Original 44 home strips, populated only by the existing public module reads. */
(function (root) {
  'use strict';
  function text(value, limit) { return typeof value === 'string' ? value.trim().slice(0, limit) : ''; }
  function money(value) { return typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1000000000000 ? value : null; }
  function photo(value) {
    if (typeof value !== 'string' || value.length > 1024 || !/^\/uploads\//.test(value) || /[\u0000-\u0020\u007f\\?#]/.test(value)) return '';
    try {
      var decoded = decodeURIComponent(value);
      if (/[\u0000-\u001f\u007f\\?#]/.test(decoded) || /%(?:2f|5c)/i.test(value) || /(?:^|\/)\.{1,2}(?:\/|$)/.test(decoded)) return '';
      return /\.(?:jpe?g|png|webp|avif)$/i.test(decoded) ? value : '';
    } catch (e) { return ''; }
  }
  function shopCards(data) {
    if (!data || data.enabled !== true || !Array.isArray(data.items)) return null;
    if (!Number.isSafeInteger(data.limit) || data.limit < 4 || data.limit > 8) return null;
    var seen = new Set(), out = [];
    data.items.forEach(function (item) {
      if (!item || !Number.isSafeInteger(item.id) || item.id < 1 || seen.has(item.id)) return;
      var title = text(item.title, 200), price = money(item.price);
      var src = photo(Array.isArray(item.imgs) ? item.imgs[0] : '');
      if (!title || price === null || !src || !Number.isFinite(item.stock) || item.stock < 1) return;
      seen.add(item.id);
      out.push({id: item.id, title: title, price: price, photo: src});
    });
    return out.slice(0, data.limit);
  }
  function travelCards(data) {
    if (!data || data.enabled !== true || !Array.isArray(data.dest) || !Number.isSafeInteger(data.total) || data.total < 0) return null;
    var out = [];
    data.dest.forEach(function (item) {
      if (!item) return;
      var place = text(item.place, 80), price = money(item.from_rub);
      if (!place) return;
      out.push({place: place, price: price, verified: item.verified === true});
    });
    return {total: data.total, city:text(data.city,60), cityKnown:data.city_known === true, items: out.slice(0, 5)};
  }
  function cityName(value) { var name = text(value, 80); return name === 'Вся Россия' ? '' : name; }
  function travelUrl(city) {
    return '/api/v7/home-strips?kind=travel' + (cityName(city) ? '&city=' + encodeURIComponent(cityName(city)) : '');
  }
  function offers(n) { var last = n % 10, hundred = n % 100; return n.toLocaleString('ru-RU') + ' ' + (last === 1 && hundred !== 11 ? 'предложение' : last >= 2 && last <= 4 && (hundred < 12 || hundred > 14) ? 'предложения' : 'предложений'); }
  var api = {shopCards:shopCards, travelCards:travelCards, photo:photo, travelUrl:travelUrl, offers:offers};
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (!root || !root.document) return;
  var D = root.document, shop = D.querySelector('[data-vs-live-shop]'), travel = D.querySelector('[data-vs-live-travel]');
  var initial = {};
  try { var source = D.getElementById('vhStripData'); if (source) initial = JSON.parse(source.textContent); } catch (e) {}
  function el(tag, cls, value) { var node = D.createElement(tag); if (cls) node.className = cls; if (value != null) node.textContent = value; return node; }
  function rub(n) { return n.toLocaleString('ru-RU', {maximumFractionDigits:2}) + ' ₽'; }
  function read(url) {
    return root.fetch(url, {method:'GET',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}}).then(function (r) {
      if (!r.ok) throw new Error('unavailable');
      return r.json();
    });
  }
  function shopState(items) {
    var run = shop.querySelector('.sl1__run'); if (!run) return;
    run.textContent = '';
    shop.setAttribute('data-live-state', items === null ? 'unavailable' : items.length ? 'ready' : 'empty');
    if (items === null) { shop.hidden = true; return; }
    shop.hidden = false;
    var strip = shop.querySelector('.sl__st'); if (strip) strip.hidden = items.length < 4;
    if (items.length < 4) return;
    // The original strip repeats one set for its seamless animation.
    items.concat(items).forEach(function (item) {
      var card = el('span','sl1__c'), label = el('span');
      if (item.photo) { var image = el('img'); image.src = item.photo; image.alt = ''; image.width = 42; image.height = 42; image.loading = 'lazy'; image.decoding = 'async'; card.appendChild(image); }
      var words = item.title.split(/\s+/), shortTitle = '';
      words.some(function (word) { var next = shortTitle ? shortTitle + ' ' + word : word; if (next.length > 18) return true; shortTitle = next; return false; });
      label.appendChild(el('em','',shortTitle || item.title)); label.appendChild(el('strong','',rub(item.price))); card.appendChild(label);
      var cart = el('i'), icon = D.createElementNS('http://www.w3.org/2000/svg','svg'); icon.setAttribute('viewBox','0 0 24 24');
      [['path','d','M3 4h2.4l2.3 11h10.4l2.1-8H6.4'],['path','d','M13 8.5v4M11 10.5h4']].forEach(function (spec) { var n=D.createElementNS('http://www.w3.org/2000/svg',spec[0]);n.setAttribute(spec[1],spec[2]);icon.appendChild(n); });
      [9.5,16.5].forEach(function (cx) { var circle=D.createElementNS('http://www.w3.org/2000/svg','circle');circle.setAttribute('cx',cx);circle.setAttribute('cy','19.5');circle.setAttribute('r','1.4');icon.appendChild(circle); });
      cart.appendChild(icon);card.appendChild(cart);run.appendChild(card);
    });
  }
  if (shop) shopState(shopCards(initial.shop));
  var sequence = 0;
  function travelState(data) {
    var dest = travel.querySelector('.tvba__d'), stamps = travel.querySelector('.tvba__sts'), count = travel.querySelector('.tvba__n');
    if (!dest || !stamps || !count) return;
    dest.textContent = ''; stamps.textContent = '';
    if (!data || !data.items.length) { travel.hidden = true; return; }
    travel.hidden = false;
    travel.setAttribute('data-live-items', String(data ? data.items.length : 0));
    travel.setAttribute('data-live-state', data === null ? 'unavailable' : data.items.length ? 'ready' : 'empty');
    var cityNode = travel.querySelector('.tvba__c'), cityLabel = travel.querySelector('.tvba__l');
    if (cityNode) cityNode.textContent = data.city || 'Москва';
    if (cityLabel) cityLabel.textContent = data.cityKnown ? 'ваш город' : 'отправление';
    count.hidden = data.total === 0; count.textContent = data.total > 0 ? offers(data.total) : '';
    stamps.hidden = !data.items.some(function (item) { return item.verified; });
    // The approved animation has five slots. Repeat real destinations, never fixtures.
    var slots = []; for (var slot=0;slot<5;slot++) slots.push(data.items[slot % data.items.length]);
    slots.forEach(function (item) {
      var line = el('span'); line.appendChild(el('b','',item.place)); line.appendChild(D.createTextNode(item.price === null ? 'есть предложения' : 'от ' + rub(item.price))); dest.appendChild(line);
      var wrap = el('span','tvba__sw');
      if (item.verified) { var stamp = el('span','tvba__st','ПРОВЕРЕНО'); stamp.appendChild(el('i','','по гос. реестру')); wrap.appendChild(stamp); }
      stamps.appendChild(wrap);
    });
  }
  function loadTravel(value) {
    var city = cityName(value), id = ++sequence;
    read(travelUrl(city)).then(function (data) { if (id === sequence) travelState(travelCards(data)); }).catch(function () { if (id === sequence) travelState(null); });
  }
  if (travel) {
    var current = ''; try { current = root.localStorage.getItem('vs_city') || ''; } catch (e) {}
    travelState(travelCards(initial.travel));
    if (cityName(current)) loadTravel(current);
    D.addEventListener('vs-city:change', function (e) { var detail = e.detail || {}; loadTravel(detail.all ? '' : detail.name); });
  }
}(typeof window === 'object' ? window : null));
