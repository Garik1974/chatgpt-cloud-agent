/* Native seller UI adaptation, 2026-12-01. Original package64 attribution retained below. */
/* ВикСейл — пакет 64, сторона продавца: «Получить значок „Собственник“» и «Проверка компании переводом 1 ₽» (vs-lk-owner.js, 17.10.2026).
   Где работает:
     [data-vs-owner-page]      — страница кабинета /account/owner/ «Значки и проверки» (мои заявки, отзыв согласия);
     [data-vs-owner-get]       — кнопка «Получить значок» (data-kind="realty|auto", data-ad="ID") в форме подачи 29, «Моих объявлениях» 01, карточке 48/51;
     [data-vs-owner-company]   — блок «Проверка компании переводом 1 ₽» в бизнес-кабинете 52;
     [data-vs-owner-plate]     — подсказка «госномер и VIN на фото скроем автоматически» в шаге фото формы подачи 29 (авто; затирание делает пакет «Затирка номеров»);
     window.VsOwner.open({kind, ad_id}) — открыть окно из любого места.
   API: /api/v7/lk/owner (api/v7/lk-owner.php). Вывод — только textContent (без innerHTML). Фото обрезается рамкой В БРАУЗЕРЕ — на сервер уходит только нужная часть.
   Согласие на обработку ПДн (ст. 9 152-ФЗ) — отдельная галочка, по умолчанию снята; без неё отправить нельзя. */
(function () {
  'use strict';
  if (window.VsOwner) return;
  var D = document;
  var API = (D.querySelector('[data-vs-owner-api]') || { getAttribute: function () { return null; } }).getAttribute('data-vs-owner-api') || '/api/v7/lk/owner';
  var HELP = '/help/owner-badge/';
  var CONSENT_VER = '2026-10-17.2';

  /* ---------- мелочи ---------- */
  function h(sel, attrs, kids) {
    var m = sel.split('.'), el = D.createElement(m[0] || 'div'); if (m.length > 1) el.className = m.slice(1).join(' ');
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k]; if (v == null || v === false) return;
      if (k === 'text') el.textContent = String(v); else if (k === 'on') Object.keys(v).forEach(function (e) { el.addEventListener(e, v[e]); });
      else if (k === 'checked' || k === 'disabled') el[k] = !!v; else el.setAttribute(k, v === true ? '' : String(v));
    });
    (Array.isArray(kids) ? kids : (kids == null ? [] : [kids])).forEach(function (k) { if (k == null || k === false) return; el.appendChild(typeof k === 'string' ? D.createTextNode(k) : k); });
    return el;
  }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }
  function csrf() { var m = D.querySelector('meta[name="csrf-token"]'); return (m && m.content) || window.VS_CSRF || ''; }
  var writePending = false;
  function requestError(message, code, ambiguous) {
    var e = new Error(message); e.code = code || ''; e.ambiguous = !!ambiguous; return e;
  }
  function api(action, body, query, form) {
    var write = !!(body || form), token = write ? csrf() : '';
    if (write && writePending) return Promise.reject(requestError('Дождитесь результата текущей отправки.', 'BUSY', false));
    if (write && !token) return Promise.reject(requestError('Сеанс истёк. Войдите в кабинет и проверьте статус заявки перед новой отправкой.', 'CSRF', false));
    var endpoint;
    try { endpoint = new URL(API, location.href); if (endpoint.origin !== location.origin) throw new Error('origin'); }
    catch (e) { return Promise.reject(requestError('Адрес проверки временно недоступен.', 'API_ADDRESS', false)); }
    var controller = typeof AbortController === 'function' ? new AbortController() : null;
    var o = { credentials: 'same-origin', mode: 'same-origin', redirect: 'error', cache: 'no-store', headers: { 'Accept': 'application/json' } };
    if (controller) o.signal = controller.signal;
    if (write) { o.method = 'POST'; o.headers['X-CSRF-Token'] = token; if (form) o.body = form; else { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(body); } }
    endpoint.searchParams.set('action', action);
    Object.keys(query || {}).forEach(function (k) { endpoint.searchParams.set(k, query[k]); });
    if (write) writePending = true;
    var timer, timedOut = false;
    var timeout = new Promise(function (_, reject) { timer = setTimeout(function () {
      timedOut = true; if (controller) controller.abort();
      reject(requestError(write ? 'Ответ на отправку не получен. Сначала проверьте статус заявки.' : 'Ответ не получен. Обновите статус вручную.', 'TIMEOUT', write));
    }, 30000); });
    var request = Promise.resolve().then(function () { return fetch(endpoint.href, o); }).then(function (r) {
      return r.json().catch(function () { throw requestError('Получен неполный ответ. Проверьте статус заявки.', 'BAD_RESPONSE', write); }).then(function (j) {
        if (!j || typeof j !== 'object' || Array.isArray(j)) throw requestError('Получен неполный ответ. Проверьте статус заявки.', 'BAD_RESPONSE', write);
        if (!r.ok || j.error) {
          var code = j.error && j.error.code;
          var message = (j.error && j.error.message) || 'Операция не подтверждена. Проверьте статус заявки.';
          if (r.status === 401 || code === 'CSRF') message = 'Сеанс истёк. Войдите в кабинет и проверьте статус заявки перед новой отправкой.';
          throw requestError(message, code || String(r.status), write && r.status >= 500);
        }
        return j;
      });
    }).catch(function (e) {
      if (e && typeof e.ambiguous === 'boolean') throw e;
      throw requestError(timedOut ? 'Ответ не получен. Проверьте статус заявки.' : 'Связь прервалась. Проверьте статус заявки перед дальнейшими действиями.', 'NETWORK', write);
    });
    return Promise.race([request, timeout]).then(function (j) { clearTimeout(timer); if (write) writePending = false; return j; }, function (e) { clearTimeout(timer); if (write) writePending = false; throw e; });
  }
  var toastT;
  function toast(t, bad) {
    var el = D.getElementById('vsoToast'); if (!el) { el = h('div.vso-toast', { id: 'vsoToast', role: 'status', 'aria-live': 'polite' }); D.body.appendChild(el); }
    el.textContent = t; el.classList.toggle('is-bad', !!bad); el.hidden = false; clearTimeout(toastT); toastT = setTimeout(function () { el.hidden = true; }, 6000);
  }
  function svg(path) { var s = D.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); path.split('|').forEach(function (d) { var p = D.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', d); s.appendChild(p); }); return s; }
  var IC_SHIELD = 'M12 2.5 4.5 5.5v6c0 4.6 3.1 8.6 7.5 10 4.4-1.4 7.5-5.4 7.5-10v-6z|m8.5 12 2.4 2.4 4.6-4.8';

  /* ---------- подсказки «?»: по нажатию (и наведению мышью), не исчезают сами; «Подробнее» ведёт в справку ---------- */
  var HINTS = {
    owner_what: ['Значок «Собственник»', 'Покупатель видит, что вы — владелец по документу: выписке ЕГРН (недвижимость) или СТС/ПТС (авто). Значок бесплатный и одинаковый для всех — его нельзя купить. Перед сделкой покупателю всё равно стоит проверить документы.'],
    owner_store: ['Что мы храним и зачем', 'Документ сразу шифруется и хранится вне сайта. После проверки сведения о деле и, если это предусмотрено условиями проверки, копия документа хранятся в закрытом архиве. Сроки показаны перед отправкой; доступ — только у владельца сайта и бухгалтера, каждое открытие записывается. Для авто в нашу базу попадают только данные машины, без ФИО и госномера.'],
    owner_consent: ['Согласие на обработку данных', 'По закону о персональных данных (ст. 9) для проверки документа нужно ваше отдельное согласие. Отозвать его можно в любой момент кнопкой «Отозвать согласие» на странице «Значки и проверки» — значок снимется, данные обрабатываются по условиям согласия и обязательного хранения.'],
    owner_crop: ['Рамка', 'Проведите пальцем или мышью по фото — оставьте только нужное: для выписки — кадастровый номер, адрес, площадь, правообладатель и дата; для СТС — сторону с машиной и строку «Собственник». Остальное (паспорт, СНИЛС, адрес прописки) к нам не попадёт.'],
    owner_egrn: ['Где взять выписку ЕГРН', 'На Госуслугах: «Выписка из ЕГРН об объекте недвижимости» — приходит на почту или в личный кабинет обычно за 1–3 дня (электронная — PDF или XML с подписью). Или в МФЦ. Выписка должна быть не старше 30 дней.'],
    owner_sts: ['Какой документ нужен', 'Достаточно одного СТС — свидетельства о регистрации (пластиковая карточка): загрузите обе стороны, каждую отдельным PDF или фото. Если СТС нет (машина снята с учёта, новая), может быть доступна загрузка ПТС или выписки ЭПТС.'],
    owner_fast: ['Срочная проверка', 'Только для компаний и ИП: проверка вне очереди за 2 рабочих часа. Значок тот же и бесплатный — платите только за скорость. Не успели — деньги вернутся сами.'],
    owner_company: ['Проверка компании переводом 1 ₽', 'Вы переводите 1 ₽ со счёта компании с кодом в назначении. Мы находим платёж в выписке банка и сверяем ИНН — так видно, что реквизиты настоящие и счёт принадлежит компании. 1 ₽ — плата за проверку, без НДС.'],
    owner_plate: ['Госномер и VIN на фото', 'Номер машины и табличку VIN на фото объявления мы скрываем автоматически — делать ничего не нужно. Так мошенники не сделают «двойника» вашей машины. Покупатель увидит VIN частично, полный — по запросу.'],
    owner_badge_pub: ['Что значит «Собственник»', 'ВикСейл проверил документ: продавец указан в нём владельцем, данные совпадают с объявлением. Дата — когда проверили. Это не гарантия сделки: перед покупкой закажите свежую выписку ЕГРН или проверьте историю машины.']
  };
  var pop = null, popFor = null;
  function closePop() { if (pop) { pop.remove(); pop = null; } if (popFor) popFor.setAttribute('aria-expanded', 'false'); popFor = null; }
  function openPop(b) {
    var k = b.getAttribute('data-vso-hint'), t = HINTS[k]; if (!t) return;
    closePop(); popFor = b; b.setAttribute('aria-expanded', 'true');
    pop = h('div.vso-pop', { role: 'dialog', 'aria-label': t[0] }, [h('button.vso-pop__x', { type: 'button', 'aria-label': 'Закрыть', text: '×', on: { click: closePop } }), h('b', { text: t[0] }), h('p', { text: t[1] }),
      h('a', { href: HELP + '#' + k, target: '_blank', rel: 'noopener', text: 'Подробнее →' })]);
    D.body.appendChild(pop);
    var r = b.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
    var x = Math.min(Math.max(8, r.left + r.width / 2 - pw / 2), innerWidth - pw - 8), y = r.bottom + 8; if (y + ph > innerHeight - 8) y = Math.max(8, r.top - ph - 8);
    pop.style.left = x + 'px'; pop.style.top = y + 'px';
  }
  function q(k) { return h('button.vso-q', { type: 'button', 'data-vso-hint': k, 'aria-label': 'Подсказка: ' + (HINTS[k] || [''])[0], 'aria-expanded': 'false', text: '?' }); }
  D.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-vso-hint]');
    if (b) { e.preventDefault(); if (popFor === b) closePop(); else openPop(b); return; }
    if (pop && !pop.contains(e.target)) closePop();
  });
  D.addEventListener('keydown', function (e) { if (e.key !== 'Escape') return; if (pop) { closePop(); return; } if (D.getElementById('vsoDlg')) closeModal(); });   // Esc работает, даже если фокус ушёл с окна
  if (window.VSL && window.VSL.hints) window.VSL.hints({ owner_badge_pub: [HINTS.owner_badge_pub[0], HINTS.owner_badge_pub[1], HELP, 'Подробнее'] });   // «?» значка на страницах 48/51 (разметка vs64BadgeHtml)

  /* ---------- окно ---------- */
  var lastFocus = null;
  function modal(title) {
    closeModal(); lastFocus = D.activeElement;
    var body = h('div.vso-dlg__b'), box = h('div.vso-dlg__box', { role: 'dialog', 'aria-modal': 'true', 'aria-label': title }, [
      h('div.vso-dlg__h', null, [h('span.vso-ic', null, svg(IC_SHIELD)), h('h2', { text: title }), h('button.vso-x', { type: 'button', 'aria-label': 'Закрыть окно', text: '×', on: { click: closeModal } })]), body]);
    var ov = h('div.vso-dlg.vso', { id: 'vsoDlg' }, box);
    ov.addEventListener('click', function (e) { if (e.target === ov) closeModal(); });
    ov.addEventListener('keydown', function (e) {
      if (e.key !== 'Tab') return;
      var f = box.querySelectorAll('button:not([disabled]),a[href],input:not([disabled]),select,textarea'), a = f[0], z = f[f.length - 1];
      if (e.shiftKey && D.activeElement === a) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && D.activeElement === z) { e.preventDefault(); a.focus(); }
    });
    D.body.appendChild(ov); D.body.classList.add('vso-lock');
    setTimeout(function () { var f = box.querySelector('button.vso-btn,input,button'); if (f) f.focus(); }, 30);
    return body;
  }
  function closeModal() { var d = D.getElementById('vsoDlg'); if (!d) return; if (typeof d.vsoOnClose === 'function') d.vsoOnClose(); d.remove(); D.body.classList.remove('vso-lock'); closePop(); if (lastFocus && D.body.contains(lastFocus)) lastFocus.focus(); }
  function steps(n, list) { return h('ol.vso-steps', { 'aria-label': 'Шаги' }, list.map(function (t, i) { return h('li' + (i < n ? '.is-done' : (i === n ? '.is-on' : '')), { 'aria-current': i === n ? 'step' : null }, [h('i', { text: String(i + 1) }), h('span', { text: t })]); })); }
  function btn(t, fn, cls) { return h('button.vso-btn' + (cls || ''), { type: 'button', text: t, on: { click: fn } }); }

  /* ---------- рамка (обрезка фото в браузере) ---------- */
  function cropper(file, onReady) {
    var wrap = h('div.vso-crop'), cv = h('canvas.vso-crop__c', { 'aria-label': 'Фото документа: проведите, чтобы оставить нужную часть', role: 'img' }), ctx = cv.getContext('2d');
    var img = new Image(), url = URL.createObjectURL(file), sel = null, drag = null, k = 1;
    var info = h('p.vso-help', { text: 'Проведите по фото, чтобы оставить только нужную часть. Без рамки уйдёт всё фото.' });
    wrap.appendChild(cv); wrap.appendChild(info);
    wrap.appendChild(h('div.vso-row', null, [btn('Всё фото', function () { sel = null; draw(); emit(); }, '.vso-btn--ghost.vso-btn--sm'), q('owner_crop')]));
    function draw() {
      ctx.clearRect(0, 0, cv.width, cv.height); ctx.drawImage(img, 0, 0, cv.width, cv.height);
      if (sel && sel.w > 4 && sel.h > 4) {
        ctx.fillStyle = 'rgba(20,20,40,.55)'; ctx.beginPath(); ctx.rect(0, 0, cv.width, cv.height); ctx.rect(sel.x, sel.y, sel.w, sel.h); ctx.fill('evenodd');
        ctx.strokeStyle = '#8f86ff'; ctx.lineWidth = 2; ctx.strokeRect(sel.x, sel.y, sel.w, sel.h);
      }
    }
    function emit() {
      var s = sel && sel.w > 20 && sel.h > 20 ? sel : { x: 0, y: 0, w: cv.width, h: cv.height };
      var o = D.createElement('canvas'), sw = Math.round(s.w / k), sh = Math.round(s.h / k), sc = Math.min(1, 2560 / Math.max(sw, sh));
      o.width = Math.max(1, Math.round(sw * sc)); o.height = Math.max(1, Math.round(sh * sc));
      o.getContext('2d').drawImage(img, Math.round(s.x / k), Math.round(s.y / k), sw, sh, 0, 0, o.width, o.height);
      o.toBlob(function (b) { onReady(b); info.textContent = sel && sel.w > 20 ? 'Отправим только выделенную часть (' + o.width + '×' + o.height + ').' : 'Без рамки уйдёт всё фото.'; }, 'image/jpeg', 0.92);
    }
    function pt(e) { var r = cv.getBoundingClientRect(); return { x: (e.clientX - r.left) * cv.width / r.width, y: (e.clientY - r.top) * cv.height / r.height }; }
    cv.addEventListener('pointerdown', function (e) { cv.setPointerCapture(e.pointerId); drag = pt(e); sel = { x: drag.x, y: drag.y, w: 0, h: 0 }; e.preventDefault(); });
    cv.addEventListener('pointermove', function (e) { if (!drag) return; var p = pt(e); sel = { x: Math.min(drag.x, p.x), y: Math.min(drag.y, p.y), w: Math.abs(p.x - drag.x), h: Math.abs(p.y - drag.y) }; draw(); });
    cv.addEventListener('pointerup', function () { drag = null; emit(); });
    img.onload = function () { k = Math.min(1, 900 / img.naturalWidth); cv.width = Math.round(img.naturalWidth * k); cv.height = Math.round(img.naturalHeight * k); draw(); emit(); URL.revokeObjectURL(url); };
    img.onerror = function () { URL.revokeObjectURL(url); info.textContent = 'Это фото не открывается в браузере — отправим исходный файл для проверки.'; onReady(file); };
    img.src = url;
    return wrap;
  }

  /* ---------- мастер «Получить значок» ---------- */
  function add(el, kids) { kids.forEach(function (k) { if (k) el.appendChild(k); }); return el; }
  // An in-memory receipt survives closing/reopening a modal; no document or token is stored.
  var attempts = Object.create(null);
  function validId(id) { return typeof id === 'number' && Number.isSafeInteger(id) && id > 0; }
  function sameCheck(c, kind, adId) { return c && validId(c.id) && c.kind === kind && c.ad_id === adId; }
  function activeCheck(c) { return ['draft', 'queued', 'ocr', 'review'].indexOf(c.status) > -1; }
  function stateForAd(st, kind, adId) {
    if (!st || !st.need || !st.flags || !Array.isArray(st.checks) || typeof st.consent_ver !== 'string' || !['archive_days', 'image_days', 'keep_hours', 'egrn_days'].every(function (k) { return Number.isSafeInteger(st[k]) && st[k] >= 0; })) throw requestError('Условия проверки не удалось получить полностью. Обновите страницу.', 'BAD_STATE', false);
    if (!st.ad || st.ad.id !== adId || st.ad.kind !== kind || st.flags[kind] !== true) throw requestError('Это объявление сейчас недоступно для проверки собственника. Выберите своё объявление о квартире или автомобиле.', 'AD_UNAVAILABLE', false);
    if (st.consent_ver !== CONSENT_VER) throw requestError('Текст согласия обновлён. Обновите страницу, чтобы прочитать актуальную редакцию.', 'CONSENT_VERSION', false);
    return st;
  }
  function attemptView(body, a) {
    clear(body);
    body.appendChild(steps(3, ['Что это', 'Документ', 'Загрузка', 'Проверка']));
    var c = a.check || null, title = a.busy ? 'Отправляем документ' : (a.blocked ? 'Отправка остановлена' : 'Заявка отправлена');
    if (c) title = 'Статус: ' + (STT[c.status] || c.status);
    var note = h('div.vso-note' + (a.blocked ? '.is-bad' : ''), { role: 'status', 'aria-live': 'polite', 'data-vs-owner-status': true }, [
      h('b', { text: title }), h('p', { text: a.message || 'Статус можно проверить кнопкой ниже.' })]);
    if (a.checkId) note.appendChild(h('p.vso-help', { text: 'Заявка № ' + a.checkId + ' · объявление № ' + a.adId }));
    if (a.uploaded && a.uploaded.length) note.appendChild(h('p.vso-help', { text: 'Загрузка подтверждена: ' + a.uploaded.map(function (slot) { return slot === 'side2' ? 'вторая сторона' : (slot === 'main' ? 'основной документ' : slot); }).join(', ') + '.' }));
    if (c && c.reason) note.appendChild(h('p.vso-help', { text: c.reason }));
    if (c && c.status === 'approved') note.appendChild(h('p.vso-help', { text: 'Значок выдан' + (c.valid_until ? ' до ' + c.valid_until : '') + '. Хранение дела и документов регулируется вашим согласием.' }));
    body.appendChild(note);
    if (a.blocked) body.appendChild(h('p.vso-help', { text: 'Новая отправка из этого окна не выполняется. Сначала проверьте сохранённый результат. Обновление статуса не загружает файлы и не создаёт заявку.' }));
    var refresh = btn('Обновить статус', function () {
      if (a.busy || a.refreshing) return;
      a.refreshing = true; refresh.disabled = true;
      var read = a.checkId ? api('check', null, { id: a.checkId }) : api('state', null, { ad_id: a.adId });
      read.then(function (j) {
        if (a.checkId) {
          if (!sameCheck(j.check, a.kind, a.adId) || j.check.id !== a.checkId || typeof j.check.status !== 'string') throw requestError('Получен неполный статус заявки.', 'BAD_RESPONSE', false);
          a.check = j.check;
          a.message = a.blocked ? 'Статус обновлён. Прерванная отправка автоматически не возобновляется.' : 'Статус обновлён.';
        } else {
          stateForAd(j, a.kind, a.adId);
          var found = j.checks.filter(function (c) { return sameCheck(c, a.kind, a.adId) && a.beforeIds.indexOf(c.id) < 0; });
          if (found.length === 1) { a.checkId = found[0].id; a.check = found[0]; a.message = 'Найдена заявка. Отправка остановлена; файлы не загружаются повторно.'; }
          else a.message = found.length ? 'Найдены несколько заявок. Проверьте список «Мои проверки»; новая отправка не выполняется.' : 'Новая заявка пока не найдена. Повторная отправка не выполняется; проверьте статус позже.';
        }
      }).catch(function (e) { a.message = e.message; }).then(function () { a.refreshing = false; if (D.body.contains(body)) attemptView(body, a); });
    }, '.vso-btn--main');
    refresh.setAttribute('data-vs-owner-refresh', ''); refresh.disabled = !!(a.busy || a.refreshing);
    body.appendChild(h('div.vso-acts', null, [btn('Закрыть', closeModal, '.vso-btn--ghost'), refresh,
      h('a.vso-btn.vso-btn--ghost', { href: '/account/owner/' + (a.checkId ? '?check=' + a.checkId : ''), text: 'Мои проверки' })]));
  }
  function open(o) {
    o = o || {};
    var kind = o.kind, adId = typeof o.ad_id === 'number' ? o.ad_id : (/^[1-9][0-9]*$/.test(String(o.ad_id)) ? Number(o.ad_id) : 0);
    var body = modal(kind === 'auto' ? 'Значок «Собственник» — автомобиль' : 'Значок «Собственник» — недвижимость');
    if ((kind !== 'auto' && kind !== 'realty') || !validId(adId)) { body.appendChild(h('p.vso-note.is-bad', { text: 'Выберите своё объявление о квартире или автомобиле.' })); return; }
    var key = kind + ':' + adId;
    if (attempts[key]) { attemptView(body, attempts[key]); return; }
    var LIST = ['Что это', 'Документ', 'Загрузка', 'Проверка'];
    var S = { doc: kind === 'realty' ? 'egrn_pdf' : 'sts', files: {}, consent: false, state: null, closed: false, attempt: null };
    var dialog = D.getElementById('vsoDlg');
    dialog.vsoOnClose = function () {
      S.closed = true;
      if (S.attempt && S.attempt.busy) { S.attempt.blocked = true; S.attempt.message = 'Окно закрыто во время отправки. Дальнейшая загрузка остановлена; проверьте статус заявки.'; }
      S.files = {};
    };
    body.appendChild(h('p.vso-help', { text: 'Загружаем условия проверки…' }));
    api('state', null, { ad_id: adId }).then(function (st) {
      if (S.closed) return;
      S.state = stateForAd(st, kind, adId);
      var existing = st.checks.filter(function (c) { return sameCheck(c, kind, adId) && activeCheck(c); });
      if (existing.length) {
        var a = { kind: kind, adId: adId, checkId: existing[0].id, check: existing[0], beforeIds: st.checks.map(function (c) { return c.id; }), uploaded: [], busy: false, blocked: true, message: 'Для этого объявления уже есть незавершённая заявка. Её файлы не будут перезаписаны.' };
        attempts[key] = a; attemptView(body, a); return;
      }
      step1();
    }).catch(function (e) { if (!S.closed) clear(body).appendChild(h('p.vso-note.is-bad', { role: 'status', text: e.message })); });

    function step1() {
      clear(body); var st = S.state, need = [];
      if (st.need.phone !== true) need.push(h('li', null, ['Подтвердите телефон — ', h('a', { href: '/account/profile/#phone', text: 'в профиле' })]));
      if (st.need.surname !== true) need.push(h('li', null, ['Заполните ФИО — ', h('a', { href: '/account/profile/#owner-identity', text: 'в приватном профиле' }), '. Покупателям оно не показывается.']));
      body.appendChild(steps(0, LIST));
      body.appendChild(h('div.vso-badge-demo', null, [h('span.vs-owner-b', null, [svg(IC_SHIELD), h('b', { text: 'Собственник' }), h('small', { text: 'документ проверен' })]), q('owner_what')]));
      body.appendChild(h('ul.vso-list', null, [
        h('li', { text: kind === 'realty' ? 'Проверим, что собственник квартиры в документе совпадает с вашим приватным профилем и объявлением.' : 'Проверим, что собственник и сведения об автомобиле в документе совпадают с вашим приватным профилем и объявлением.' }),
        h('li', { text: 'Проверка бесплатная. Значок одинаковый для всех — купить его нельзя.' }),
        h('li', { text: kind === 'realty' ? 'Нужна выписка ЕГРН не старше ' + st.egrn_days + ' дней — PDF, фото или электронная.' : 'Нужно СТС: обе стороны, каждая отдельным PDF или фото.' }),
        h('li', null, ['Документ сразу шифруется. Срок хранения дела: ' + st.archive_days + ' дней; копии документа в архиве: ' + st.image_days + ' дней' + (st.image_days === 0 ? ' (без архивной копии)' : '') + '. Срок хранения документа незавершённой проверки: ' + st.keep_hours + ' часов. Доступ к архиву — у владельца сайта и бухгалтера. ', q('owner_store')])]));
      if (need.length) { body.appendChild(h('div.vso-note', null, [h('b', { text: 'Сначала:' }), h('ul', null, need)])); body.appendChild(h('div.vso-acts', null, [btn('Закрыть', closeModal, '.vso-btn--ghost')])); return; }
      if (st.ad.badge) body.appendChild(h('p.vso-note.is-ok', { text: 'У этого объявления значок уже есть. Новая проверка заменит старую.' }));
      body.appendChild(h('div.vso-acts', null, [btn('Отмена', closeModal, '.vso-btn--ghost'), btn('Дальше', step2, '.vso-btn--main')]));
    }
    function step2() {
      clear(body); body.appendChild(steps(1, LIST));
      var opts = kind === 'realty' ? [['egrn_pdf', 'Электронная выписка PDF', 'с Госуслуг или из письма Росреестра'], ['egrn_photo', 'Фото бумажной выписки', 'страница с данными объекта и правообладателя']].concat(S.state.flags.egrn_xml ? [['egrn_xml', 'Электронная выписка XML + подпись', 'файл .xml и при наличии файл подписи .sig']] : [])
        : [['sts', 'СТС — свидетельство о регистрации', 'обе стороны, PDF или фото']].concat(S.state.flags.auto_pts ? [['pts', 'Нет СТС: ПТС — бумажный паспорт', 'разворот с последним собственником'], ['epts', 'Нет СТС: ЭПТС — электронный паспорт', 'выписка PDF']] : []);
      var grp = h('div.vso-opts', { role: 'radiogroup', 'aria-label': 'Какой документ' });
      opts.forEach(function (x) {
        var id = 'vsoDoc_' + x[0];
        grp.appendChild(h('label.vso-opt' + (S.doc === x[0] ? '.is-on' : ''), { for: id }, [h('input', { type: 'radio', name: 'vsoDoc', id: id, value: x[0], checked: S.doc === x[0], on: { change: function () { S.doc = x[0]; [].forEach.call(grp.children, function (l) { l.classList.toggle('is-on', l.querySelector('input').checked); }); } } }), h('span', null, [h('b', { text: x[1] }), h('small', { text: x[2] })])]));
      });
      add(body, [h('h3.vso-h', null, ['Какой документ у вас есть? ', q(kind === 'realty' ? 'owner_egrn' : 'owner_sts')]), grp,
        h('p.vso-help', { text: 'Нужен документ, в котором вы указаны собственником объекта из объявления.' }),
        h('div.vso-acts', null, [btn('Назад', step1, '.vso-btn--ghost'), btn('Дальше', step3, '.vso-btn--main')])]);
    }
    function slotsFor() {
      if (S.doc === 'egrn_xml') return [['xml', 'Файл выписки (.xml)', '.xml,application/xml,text/xml'], ['sig', 'Файл подписи (.sig) — необязательно', '.sig,application/octet-stream']];
      var accept = '.pdf,application/pdf,image/jpeg,image/png,image/webp';
      if (S.doc === 'sts') return [['main', 'СТС: сторона с машиной — PDF или фото', accept], ['side2', 'СТС: сторона с собственником — PDF или фото', accept]];
      return [['main', S.doc === 'pts' ? 'Разворот ПТС с собственником — PDF или фото' : 'Документ — PDF или фото', accept]];
    }
    function step3() {
      clear(body); body.appendChild(steps(2, LIST)); S.files = {}; S.consent = false;
      var revisions = {}, send = btn('Отправить на проверку', submit, '.vso-btn--main'); send.disabled = true; send.setAttribute('data-vs-owner-submit', '');
      function upd() { var ready = slotsFor().filter(function (slot) { return slot[0] !== 'sig'; }).every(function (slot) { return S.files[slot[0]]; }); send.disabled = !!S.attempt || !ready || !S.consent; }
      slotsFor().forEach(function (slot) {
        var id = 'vsoF_' + slot[0], area = h('div.vso-up__area');
        var inp = h('input.vso-file', { type: 'file', id: id, accept: slot[2], on: { change: function () {
          if (S.attempt || S.closed) return;
          var f = inp.files[0], revision = (revisions[slot[0]] || 0) + 1; revisions[slot[0]] = revision;
          clear(area); S.files[slot[0]] = null; upd(); if (!f || S.attempt) return;
          var max = slot[0] === 'xml' ? 3 * 1048576 : (slot[0] === 'sig' ? 65536 : 10 * 1048576);
          if (!f.size || f.size > max) { area.appendChild(h('p.vso-note.is-bad', { text: !f.size ? 'Выбран пустой файл.' : 'Файл превышает допустимый размер: ' + (max < 1048576 ? '64 КБ' : (max / 1048576) + ' МБ') + '.' })); return; }
          var image = /^(image\/(jpeg|png|webp))$/i.test(f.type) || (!f.type && /\.(jpe?g|png|webp)$/i.test(f.name));
          var pdf = f.type === 'application/pdf' || ((!f.type || f.type === 'application/octet-stream') && /\.pdf$/i.test(f.name));
          if (slot[0] !== 'xml' && slot[0] !== 'sig' && !image && !pdf) { area.appendChild(h('p.vso-note.is-bad', { text: 'Подходят PDF или фото JPEG, PNG, WebP.' })); return; }
          function ready(blob, name) { if (revisions[slot[0]] !== revision || S.closed || S.attempt) return; if (!blob) { area.appendChild(h('p.vso-note.is-bad', { text: 'Не удалось подготовить фото. Выберите файл снова.' })); return; } S.files[slot[0]] = { blob: blob, name: name }; upd(); }
          if (image && slot[0] !== 'xml' && slot[0] !== 'sig') area.appendChild(cropper(f, function (blob) { ready(blob, blob === f ? f.name.replace(/[^\w.\-]/g, '_').slice(-60) : 'doc.jpg'); }));
          else { ready(f, f.name.replace(/[^\w.\-]/g, '_').slice(-60) || 'document'); area.appendChild(h('p.vso-help', { text: 'Выбран файл: ' + f.name + ' (' + Math.round(f.size / 1024) + ' КБ)' })); }
        } } });
        body.appendChild(h('div.vso-up', null, [h('label.vso-up__l', { for: id }, [h('b', { text: slot[1] }), h('span.vso-btn.vso-btn--ghost.vso-btn--sm', { text: 'Выбрать файл' })]), inp, area]));
      });
      body.appendChild(h('p.vso-help', { text: 'PDF загружается без изменения. Фото можно обрезать рамкой: оставьте сведения, необходимые для проверки собственности. Размер PDF или фото — до 10 МБ.' }));
      var cb = h('input', { type: 'checkbox', id: 'vsoConsent', checked: false, on: { change: function (e) { S.consent = e.target.checked === true; upd(); } } });
      body.appendChild(h('div.vso-consent', null, [h('div.vso-chk', null, [cb, h('label', { for: 'vsoConsent', text: 'Согласен(на) на обработку персональных данных из документа для проверки права собственности' }), q('owner_consent')]), h('details', null, [h('summary', { text: 'Текст согласия' }), consentText()])]));
      add(body, [h('div.vso-acts', null, [btn('Назад', step2, '.vso-btn--ghost'), send])]);
    }
    function submit() {
      var required = slotsFor().filter(function (slot) { return slot[0] !== 'sig'; });
      if (S.closed || S.attempt || attempts[key] || !S.consent || !required.every(function (slot) { return S.files[slot[0]]; })) return;
      stateForAd(S.state, kind, adId);
      if (S.state.need.phone !== true || S.state.need.surname !== true) return;
      var files = {}, selectedSlots = slotsFor(), docType = S.doc, consentVersion = S.state.consent_ver;
      selectedSlots.forEach(function (slot) { var f = S.files[slot[0]]; if (f) files[slot[0]] = { blob: f.blob, name: f.name }; });
      var a = { kind: kind, adId: adId, checkId: null, beforeIds: S.state.checks.map(function (c) { return c.id; }), uploaded: [], busy: true, blocked: false, phase: 'start', message: 'Создаём заявку. Дождитесь подтверждения.' };
      S.attempt = a; attempts[key] = a; attemptView(body, a);
      function proceed() { if (S.closed || a.blocked) throw requestError('Окно отправки закрыто. Дальнейшая загрузка остановлена; проверьте статус заявки.', 'CLOSED', true); }
      function progress(message) { a.message = message; if (!S.closed) attemptView(body, a); }
      api('start', { kind: kind, ad_id: adId, consent: true, consent_ver: consentVersion }).then(function (r) {
        if (validId(r.check_id)) a.checkId = r.check_id;
        if (!a.checkId || typeof r.existing !== 'boolean') throw requestError('Создание заявки не подтверждено полностью. Проверьте её статус.', 'BAD_START', true);
        if (r.existing !== false) throw requestError('Для объявления уже есть заявка. Её файлы не будут перезаписаны; проверьте статус.', 'EXISTING', false);
        proceed();
        var chain = Promise.resolve();
        selectedSlots.forEach(function (slot) {
          var f = files[slot[0]]; if (!f) return;
          chain = chain.then(function () {
            proceed(); a.phase = 'upload:' + slot[0]; progress('Загружаем ' + (slot[0] === 'side2' ? 'вторую сторону документа' : 'документ') + '. Дождитесь подтверждения.');
            var fd = new FormData(); fd.append('check_id', a.checkId); fd.append('slot', slot[0]); fd.append('doc_type', docType); fd.append('file', f.blob, f.name);
            return api('upload', null, { slot: slot[0] }, fd).then(function (j) {
              var expected = a.uploaded.concat([slot[0]]);
              if (j.ok !== true || !Array.isArray(j.slots) || j.slots.length !== expected.length || !j.slots.every(function (name, i) { return expected.indexOf(name) >= 0 && j.slots.indexOf(name) === i; })) throw requestError('Загрузка файла не подтверждена полностью. Проверьте статус заявки.', 'BAD_UPLOAD', true);
              a.uploaded.push(slot[0]);
            });
          });
        });
        return chain.then(function () { proceed(); a.phase = 'submit'; progress('Передаём заявку на проверку. Дождитесь подтверждения.'); return api('submit', { check_id: a.checkId, fast: false }); }).then(function (j) {
          if (j.ok !== true || j.status !== 'queued' || j.pay) throw requestError('Отправка на проверку не подтверждена полностью. Проверьте статус заявки.', 'BAD_SUBMIT', true);
          a.busy = false; a.phase = 'queued'; a.check = { id: a.checkId, kind: kind, ad_id: adId, status: 'queued' };
          a.message = 'Заявка принята в очередь. ' + (typeof j.eta === 'string' ? j.eta + '. ' : '') + 'Обновляйте статус кнопкой ниже.';
          S.files = {}; files = {}; if (!S.closed) attemptView(body, a);
        });
      }).catch(function (e) { a.busy = false; a.blocked = true; a.message = e.message; S.files = {}; files = {}; if (!S.closed) attemptView(body, a); });
    }
  }

  function consentText() {
    return h('div.vso-ctext', null, [
      h('p', { text: 'Я, действуя свободно, своей волей и в своём интересе, даю ИП Заревнюк И. В. (ВикСейл, viksale.ru) согласие на обработку моих персональных данных из загружаемого документа (выписка ЕГРН, СТС, ПТС или ЭПТС).' }),
      h('p', { text: 'Цель: проверить, что я собственник объекта из объявления, и показать на объявлении значок «Собственник».' }),
      h('p', { text: 'Данные: фамилия, имя, отчество; адрес и кадастровый номер объекта, площадь, дата выписки, вид права; для авто — VIN, госномер, марка, модель, год, цвет, мощность; изображение документа.' }),
      h('p', { text: 'Действия: сбор, запись, систематизация, хранение (в зашифрованном виде), сопоставление с профилем и объявлением, использование, распознавание текста по поручению ВикСейл российским сервисом (Yandex Cloud или другой российский сервис из списка в Политике), передача по официальному запросу, удаление. Не распространяются.' }),
      h('p', { text: 'Цели также: защита прав сторон в спорах и исполнение официальных запросов государственных органов. Для этого после проверки дело проверки (данные документа, результат, копия документа) хранится в зашифрованном виде вне сайта 3 года (срок исковой давности, ст. 196 ГК РФ), доступ — только у оператора (владельца сайта) и бухгалтера, каждое обращение записывается. Если проверка не завершена — документ удаляется не позже чем через 7 суток. Данные машины (без ФИО и госномера) сохраняются обезличенно.' }),
      h('p', { text: 'Передача: по поручению — сервису распознавания (российский, серверы в РФ); по официальному запросу — государственному органу в случаях, предусмотренных законом. Иным лицам не передаются и не публикуются.' }),
      h('p', { text: 'Отзыв: кнопкой «Отозвать согласие» на странице «Значки и проверки» или письмом на почту из раздела «Контакты». После отзыва значок снимается, копия документа и данные удаляются, кроме случаев, когда хранение требуется по запросу органа или для спора (ст. 9 ч. 2, ст. 6 ч. 1 п. 2 и 7 152-ФЗ) — до их завершения.' }),
      h('p.vso-help', { text: 'Редакция ' + CONSENT_VER + ' (утверждено 17.10.2026).' })]);
  }

  /* ---------- страница «Значки и проверки» ---------- */
  var STT = { draft: 'черновик', queued: 'в очереди', ocr: 'распознаём', review: 'у модератора', approved: 'значок выдан', rejected: 'не выдан', expired: 'срок истёк', withdrawn: 'отозвана', revoked: 'значок снят' };
  var STC = { approved: 'ok', rejected: 'bad', review: 'wait', queued: 'wait', ocr: 'wait' };
  function page(root) {
    if (root.vsoLoading) return; root.vsoLoading = true;
    clear(root).appendChild(h('p.vso-help', { role: 'status', text: 'Загружаем ваши проверки…' }));
    api('state').then(function (st) {
      if (!Array.isArray(st.checks)) throw requestError('Не удалось получить список проверок.', 'BAD_RESPONSE', false);
      clear(root);
      var list = h('div.vso-card', null, [h('h2.vso-h', { text: 'Мои проверки' }), btn('Обновить список', function () { page(root); }, '.vso-btn--ghost.vso-btn--sm')]);
      if (!st.checks.length) list.appendChild(h('p.vso-help', { text: 'Проверок пока не было. Начать проверку можно у подходящего собственного объявления выше.' }));
      st.checks.forEach(function (c) {
        if (!validId(c.id)) return;
        var acts = h('div.vso-acts.vso-acts--row');
        if (c.can_appeal) acts.appendChild(btn('Оспорить', function () { appeal(c, root); }, '.vso-btn--ghost.vso-btn--sm'));
        if (['approved', 'queued', 'review', 'draft'].indexOf(c.status) > -1) acts.appendChild(btn(c.status === 'approved' ? 'Снять значок' : 'Отозвать', function () {
          ask('Отозвать заявку?', 'Значок будет снят. Документы и данные обрабатываются по условиям согласия и обязательного хранения.', 'Отозвать', function () { return api('withdraw', { check_id: c.id }).then(function () { toast('Заявка отозвана'); page(root); }); });
        }, '.vso-btn--ghost.vso-btn--sm'));
        if (['rejected', 'expired', 'revoked'].indexOf(c.status) > -1 && c.ad_id) acts.appendChild(btn('Загрузить снова', function () { open({ kind: c.kind, ad_id: c.ad_id }); }, '.vso-btn--sm'));
        acts.appendChild(btn('Открыть статус', function () { var saved = attempts[c.kind + ':' + c.ad_id]; var a = (saved && saved.checkId === c.id ? saved : null) || { kind: c.kind, adId: c.ad_id, checkId: c.id, beforeIds: [], uploaded: [], busy: false, blocked: false }; a.check = c; a.message = 'Это последний полученный статус. Для актуального нажмите «Обновить статус».'; attemptView(modal('Моя проверка'), a); }, '.vso-btn--ghost.vso-btn--sm'));
        list.appendChild(h('div.vso-item', null, [h('div', null, [h('b', { text: 'Заявка № ' + c.id + ' · ' + (c.kind === 'realty' ? 'Недвижимость' : 'Автомобиль') + (c.ad_id ? ' · объявление № ' + c.ad_id : '') }),
          h('div.vso-meta', null, [h('span.vso-st.vso-st--' + (STC[c.status] || 'off'), { text: STT[c.status] || c.status }), ' ' + (c.created || '') + (c.valid_until && c.status === 'approved' ? ' · действует до ' + c.valid_until : '') + (c.obj ? ' · ' + c.obj : '')]),
          c.reason && c.status !== 'approved' ? h('p.vso-help', { text: c.reason }) : null, c.appeal ? h('p.vso-help', { text: 'Ваше обращение передано модератору.' }) : null]), acts]));
      });
      root.appendChild(list);
      root.appendChild(h('div.vso-card', null, [h('h3.vso-h', null, ['Ваши данные ', q('owner_consent')]),
        h('p.vso-help', { text: 'Дело проверки и копии документов могут храниться в закрытом архиве по условиям согласия. Статус проверки сам по себе не означает, что архив удалён. Отзыв согласия снимает значки; обязательное хранение по запросу или спору может продолжаться.' }),
        btn('Отозвать согласие', function () { ask('Отозвать согласие?', 'Все значки «Собственник» будут сняты. Документы и данные удаляются по условиям согласия, кроме случаев обязательного хранения.', 'Отозвать согласие', function () { return api('consent_off', {}).then(function () { toast('Согласие отозвано'); page(root); }); }); }, '.vso-btn--ghost.vso-btn--sm')]));
    }).catch(function (e) { clear(root).appendChild(h('div.vso-note.is-bad', { role: 'status' }, [h('p', { text: e.message }), btn('Обновить список', function () { page(root); }, '.vso-btn--ghost')])); }).then(function () { root.vsoLoading = false; });
  }
  function ask(title, text, okT, fn) {
    var body = modal(title), started = false, action = btn(okT, function () {
      if (started) return; started = true; action.disabled = true;
      fn().then(closeModal).catch(function (e) { body.appendChild(h('p.vso-note.is-bad', { role: 'status', text: e.message + ' Повторная отправка из этого окна не выполняется. Обновите список проверок.' })); });
    }, '.vso-btn--main');
    add(body, [h('p', { text: text }), h('div.vso-acts', null, [btn('Отмена', closeModal, '.vso-btn--ghost'), action])]);
  }
  function appeal(c, root) {
    var body = modal('Оспорить решение'), ta = h('textarea.vso-ta', { maxlength: '1000', rows: '5', 'aria-label': 'Что не так', placeholder: 'Опишите, с чем вы не согласны' }), started = false;
    var send = btn('Отправить', function () {
      if (started) return; var text = ta.value.trim(); if (text.length < 10) { toast('Напишите не менее 10 знаков.', true); return; }
      started = true; send.disabled = true; ta.disabled = true;
      api('appeal', { check_id: c.id, text: text }).then(function () { closeModal(); toast('Отправлено модератору'); page(root); }).catch(function (e) { body.appendChild(h('p.vso-note.is-bad', { role: 'status', text: e.message + ' Повторная отправка из этого окна не выполняется.' })); });
    }, '.vso-btn--main');
    add(body, [h('p', { text: c.reason || '' }), ta, h('p.vso-help', { text: 'Оспорить отказ можно один раз.' }), h('div.vso-acts', null, [btn('Отмена', closeModal, '.vso-btn--ghost'), send])]);
  }

  /* ---------- бизнес-кабинет: перевод 1 ₽ ---------- */
  var CST = { issued: ['wait', 'Ждём перевод'], found: ['wait', 'Платёж найден — проверяем'], approved: ['ok', 'Реквизиты подтверждены'], mismatch: ['bad', 'ИНН плательщика не совпал — проверит сотрудник'], expired: ['off', 'Код истёк'], cancelled: ['bad', 'Проверка не прошла'] };
  function company(root) {
    clear(root).appendChild(h('p.vso-help', { text: 'Загружаем…' }));
    api('company').then(function (j) {
      clear(root);
      var card = h('div.vso-card', null, [h('h3.vso-h', null, ['Проверка компании переводом 1 ₽ ', q('owner_company')])]); root.appendChild(card);
      if (!j.on) { root.hidden = true; return; }                                              // способ выключен или реквизиты не заполнены — блок скрыт
      if (j.kind !== 'ul' && j.kind !== 'ip') { card.appendChild(h('p.vso-help', { text: 'Перевод 1 ₽ — для компаний и ИП с расчётным счётом. Самозанятым — проверка документами.' })); return; }
      if (!j.inn_ok) { card.appendChild(h('p.vso-note', null, ['В профиле компании нет верного ИНН. ', h('a', { href: '/account/business/requisites/', text: 'Заполнить реквизиты' })])); return; }
      add(card, [h('ol.vso-list', null, [h('li', { text: 'Нажмите «Получить код» — появятся реквизиты и назначение платежа с кодом.' }), h('li', { text: 'Переведите 1 ₽ с расчётного счёта компании (не с карты директора).' }), h('li', { text: 'Бот сам найдёт платёж (обычно в течение дня после зачисления) и сверит ИНН. Результат — в «Уведомления».' })])]);
      var L = j.last;
      if (L && L.status !== 'expired' && L.status !== 'cancelled') { requisites(card, L); return; }
      if (L) card.appendChild(h('p.vso-help', { text: CST[L.status][1] + (L.reason ? ': ' + L.reason : '') }));
      card.appendChild(h('div.vso-acts', null, [btn('Получить код', function () { api('company_code', {}).then(function (x) { clear(card); card.appendChild(h('h3.vso-h', null, ['Проверка компании переводом 1 ₽ ', q('owner_company')])); requisites(card, x); }).catch(function (e) { toast(e.message, true); }); }, '.vso-btn--main')]));
    }).catch(function (e) { clear(root).appendChild(h('p.vso-note.is-bad', { text: e.message })); });
  }
  function requisites(card, x) {
    var s = CST[x.status] || ['off', x.status];
    card.appendChild(h('p', null, [h('span.vso-st.vso-st--' + s[0], { text: s[1] }), x.found ? ' · найден ' + x.found : '', x.expires && x.status === 'issued' ? ' · код действует до ' + x.expires : '']));
    if (x.status === 'approved') { card.appendChild(h('p.vso-help', { text: 'Готово. Значок «Проверенная компания» появится, когда выполнены остальные условия (ФНС: компания действующая).' })); return; }
    if (!x.to) { card.appendChild(h('p.vso-help', { text: 'Код: ' + x.code + '. Назначение платежа и реквизиты — по кнопке ниже.' })); card.appendChild(btn('Показать реквизиты', function () { api('company_code', {}).then(function (r) { clear(card); requisites(card, r); }).catch(function (e) { toast(e.message, true); }); }, '.vso-btn--ghost.vso-btn--sm')); return; }
    var rows = [['Получатель', x.to.name], ['ИНН', x.to.inn], ['КПП', x.to.kpp], ['Расчётный счёт', x.to.acc], ['Банк', x.to.bank], ['БИК', x.to.bik], ['Корр. счёт', x.to.corr], ['Сумма', x.amount + ' ₽'], ['Назначение платежа', x.purpose]];
    var t = h('dl.vso-req');
    rows.forEach(function (r) { if (!r[1]) return; t.appendChild(h('dt', { text: r[0] })); t.appendChild(h('dd', null, [h('span', { text: r[1] }), btn('Копировать', function () { copy(r[1]); }, '.vso-btn--ghost.vso-btn--xs')])); });
    add(card, [h('p', null, ['Ваш код: ', h('b.vso-code', { text: x.code })]), t, h('p.vso-help', { text: 'Код в назначении обязателен — по нему мы найдём платёж. 1 ₽ — плата за проверку по оферте, без НДС; не возвращается.' })]);
  }
  function copy(t) { (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () { toast('Скопировано'); }).catch(function () { toast('Выделите и скопируйте вручную'); }); }

  /* ---------- подсказка про госномер на фото (29, авто) ---------- */
  function plate(root) {
    clear(root).appendChild(h('div.vso-note.vso-plate', null, [h('b', null, ['Госномер и VIN на фото мы скроем автоматически ', q('owner_plate')]),
      h('p', { text: 'Ничего делать не нужно: номера закрываются сами при публикации. Так мошенники не сделают «двойника» вашей машины.' })]));   // затирание — пакет «Затирка номеров», всегда автоматически
  }

  function boot() {
    [].forEach.call(D.querySelectorAll('[data-vs-owner-page]'), page);
    [].forEach.call(D.querySelectorAll('[data-vs-owner-company]'), company);
    [].forEach.call(D.querySelectorAll('[data-vs-owner-plate]'), plate);
    D.addEventListener('click', function (e) { var b = e.target.closest && e.target.closest('[data-vs-owner-get]'); if (!b) return; e.preventDefault(); open({ kind: b.getAttribute('data-kind'), ad_id: b.getAttribute('data-ad') }); });
  }
  window.VsOwner = { open: open, page: page, company: company, plate: plate };
  if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', boot); else boot();
})();
