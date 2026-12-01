/* Private owner FIO. No persistence in URL, browser storage or logs. Uses native VSL API/CSRF. */
(function () {
  'use strict';
  var root = document.getElementById('owner-identity');
  if (!root || !window.VSL) return;
  var V = window.VSL, revision = null, busy = false, ready = false, loaded = false;
  var dirty = false, editVersion = 0, requestId = 0;
  var api = '/api/v7/lk/owner-profile';
  var out = root.querySelector('[data-owner-identity-message]');
  var form = root.querySelector('form');
  var clear = root.querySelector('[data-owner-identity-clear]');
  var reload = root.querySelector('[data-owner-identity-reload]');
  var names = ['last_name', 'first_name', 'middle_name'];
  var saved = null;
  var unavailable = 'Защищённое хранение ФИО временно недоступно. Сохранение отключено. Введённые данные остаются в этой форме; проверьте состояние кнопкой «Обновить» позже.';

  function message(text, error) {
    out.textContent = text;
    out.setAttribute('role', error ? 'alert' : 'status');
  }
  function values() {
    var result = {};
    names.forEach(function (name) { result[name] = form.elements[name].value; });
    return result;
  }
  function same(a, b) { return !!a && !!b && names.every(function (name) { return a[name] === b[name]; }); }
  function working(on) {
    busy = on;
    form.setAttribute('aria-busy', on ? 'true' : 'false');
    Array.prototype.forEach.call(form.elements, function (e) {
      e.disabled = names.indexOf(e.name) >= 0 ? on || !loaded : on || !ready;
    });
    reload.disabled = on;
  }
  function profile(r) {
    var p = r && r.ok && r.data && r.data.profile;
    if (!p || !Number.isInteger(p.revision) || p.revision < 0 || p.revision > 4294967295 || typeof p.present !== 'boolean') return null;
    if (p.present) {
      if (!p.identity || !names.every(function (name) { return typeof p.identity[name] === 'string'; })) return null;
    } else if (p.identity !== null) return null;
    return p;
  }
  function storageReady(r) {
    var s = r && r.ok && r.data && r.data.readiness;
    return !!s && s.ready === true && s.status === 'ready' && s.sodium_ready === true && s.transaction_ready === true && s.key_ready === true;
  }
  function apply(p) {
    revision = p.revision;
    names.forEach(function (name) { form.elements[name].value = p.identity ? p.identity[name] : ''; });
    saved = values(); dirty = false; loaded = true; clear.hidden = !p.present;
  }
  function changed() { editVersion += 1; dirty = !same(values(), saved); }
  names.forEach(function (name) {
    form.elements[name].addEventListener('input', changed);
    form.elements[name].addEventListener('change', changed);
  });
  function load(manual) {
    if (busy) return;
    var id = ++requestId, edits = editVersion;
    ready = false; working(true);
    V.api(api + '?action=state').then(function (r) {
      if (id !== requestId) return;
      if (!storageReady(r)) { message(unavailable, true); return; }
      var p = profile(r);
      if (!p) { message('Не удалось получить сохранённые ФИО. Поля оставлены без изменений; нажмите «Обновить» позже.', true); return; }
      if (dirty || editVersion !== edits) {
        if (revision === p.revision) {
          // Keep the existing revision and unsaved inputs; do not silently rebase edits.
          ready = true;
          message('Состояние проверено. Несохранённые изменения оставлены в форме.', false);
          return;
        }
        if (!manual || !window.confirm('Профиль на сервере изменился. Заменить несохранённые поля сохранёнными ФИО? Если отменить, ваши поля останутся без изменений, а сохранение будет отключено.')) {
          message('Профиль на сервере изменился. Ваши поля не заменены. Нажмите «Обновить», чтобы явно выбрать сохранённую версию перед новой записью.', true);
          return;
        }
      }
      apply(p); ready = true;
      message(p.present ? 'ФИО сохранено для проверки собственности' : 'Укажите ФИО перед проверкой собственности', false);
    }, function () {
      if (id === requestId) message('Не удалось проверить состояние хранения. Поля оставлены без изменений; нажмите «Обновить» позже.', true);
    }).then(function () { if (id === requestId) working(false); });
  }
  function write(action, data) {
    if (busy || !ready || !Number.isInteger(revision)) return;
    var id = ++requestId, edits = editVersion, submitted = values();
    ready = false; working(true); data.revision = revision;
    V.api(api + '?action=' + action, data).then(function (r) {
      if (id !== requestId) return;
      var p = profile(r);
      if (!p) {
        message('Сохранение не подтверждено. Введённые данные остаются в форме. Нажмите «Обновить», чтобы проверить результат; повторная отправка автоматически не выполняется.', true);
        return;
      }
      if (editVersion !== edits || !same(values(), submitted)) {
        message('Получен ответ на предыдущую отправку. Новые изменения в форме не заменены; нажмите «Обновить» перед следующей записью.', true);
        return;
      }
      apply(p); ready = true;
      message(action === 'clear' ? 'ФИО удалено из профиля' : 'ФИО сохранено для проверки собственности', false);
    }, function () {
      if (id === requestId) message('Ответ на сохранение не получен. Поля оставлены без изменений. Нажмите «Обновить», чтобы проверить результат; повторная отправка автоматически не выполняется.', true);
    }).then(function () { if (id === requestId) working(false); });
  }
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (busy || !ready || !form.reportValidity()) return;
    write('save', values());
  });
  clear.addEventListener('click', function () {
    if (!busy && ready && window.confirm('Удалить ФИО из закрытого профиля? Для новой проверки собственности его потребуется заполнить снова.')) write('clear', { confirm: true });
  });
  reload.addEventListener('click', function () { if (!busy) load(true); });
  load(false);
}());
