/* Private owner FIO. No persistence in URL, browser storage or logs. Uses native VSL API/CSRF. */
(function () {
  'use strict';
  var root = document.getElementById('owner-identity');
  if (!root || !window.VSL) return;
  var V = window.VSL, revision = 0, busy = false, ready = false;
  var api = '/api/v7/lk/owner-profile';
  var out = root.querySelector('[data-owner-identity-message]');
  var form = root.querySelector('form');
  var clear = root.querySelector('[data-owner-identity-clear]');
  var names = ['last_name', 'first_name', 'middle_name'];

  function message(text, error) {
    out.textContent = text;
    out.setAttribute('role', error ? 'alert' : 'status');
  }
  function working(on) {
    busy = on;
    form.setAttribute('aria-busy', on ? 'true' : 'false');
    Array.prototype.forEach.call(form.elements, function (e) { e.disabled = on || !ready; });
  }
  function accept(r) {
    var p = r && r.data && r.data.profile;
    if (!r || !r.ok || !p || !Number.isInteger(p.revision)) {
      message(r ? V.msg(r) : 'Не удалось загрузить ФИО. Попробуйте ещё раз', true);
      return false;
    }
    revision = p.revision;
    names.forEach(function (name) { form.elements[name].value = p.identity ? p.identity[name] || '' : ''; });
    clear.hidden = !p.present;
    ready = true;
    return true;
  }
  function load() {
    ready = false;
    working(true);
    V.api(api + '?action=state').then(function (r) {
      if (accept(r)) message(r.data.profile.present ? 'ФИО сохранено для проверки собственности' : 'Укажите ФИО перед проверкой собственности', false);
    }, function () { message('Не удалось загрузить ФИО. Попробуйте ещё раз', true); }).then(function () { working(false); });
  }
  function write(action, data) {
    if (busy || !ready) return;
    working(true);
    data.revision = revision;
    V.api(api + '?action=' + action, data).then(function (r) {
      if (accept(r)) message(action === 'clear' ? 'ФИО удалено из профиля' : 'ФИО сохранено для проверки собственности', false);
    }, function () { message('Не удалось сохранить ФИО. Попробуйте ещё раз', true); }).then(function () { working(false); });
  }
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (!form.reportValidity()) return;
    var data = {};
    names.forEach(function (name) { data[name] = form.elements[name].value; });
    write('save', data);
  });
  clear.addEventListener('click', function () {
    if (!busy && window.confirm('Удалить ФИО из закрытого профиля? Для новой проверки собственности его потребуется заполнить снова.')) write('clear', { confirm: true });
  });
  root.querySelector('[data-owner-identity-reload]').addEventListener('click', function () { if (!busy) load(); });
  load();
}());
