(function () {
  'use strict';
  var root = document.querySelector('[data-profile-phone]');
  if (!root) return;
  var sendForm = root.querySelector('[data-phone-send]');
  var codeForm = root.querySelector('[data-phone-confirm]');
  var phone = root.querySelector('#profile-phone-number');
  var code = root.querySelector('#profile-phone-code');
  var sendButton = sendForm.querySelector('button[type="submit"]');
  var codeButton = codeForm.querySelector('button[type="submit"]');
  var reload = root.querySelector('[data-phone-reload]');
  var message = root.querySelector('[data-phone-message]');
  var waitMessage = root.querySelector('[data-phone-wait]');
  var V = window.VSL;
  var ready = false, busy = false, verified = false, available = false, pending = false;
  var nextSend = 0, timer = null;
  var base = '/api/v7/lk/profile?action=';
  var errors = {
    BAD_PHONE: 'Введите российский мобильный номер: +7 и 10 цифр.',
    PHONE_PENDING_MISMATCH: 'Введите номер, указанный при регистрации. Смена номера здесь недоступна.',
    PHONE_CHANGE_REQUIRED: 'Для этого профиля первичное подтверждение недоступно. Смена номера выполняется отдельно.',
    PHONE_TAKEN: 'Не удалось привязать этот номер к профилю. Обновите состояние.',
    PHONE_UNAVAILABLE: 'Этот номер сейчас нельзя привязать к профилю.',
    PHONE_QUARANTINE: 'Этот номер сейчас нельзя привязать к профилю.',
    ACCOUNT_LOCKED: 'Подтверждение телефона для этого профиля недоступно.',
    NOT_VERIFIED: 'Номер не подтверждён. Обновите состояние перед новым запросом кода.',
    CHANNEL_OFF: 'Отправка SMS сейчас недоступна. Попробуйте позже.',
    NOT_AVAILABLE: 'Подтверждение телефона сейчас недоступно. Попробуйте позже.',
    RESEND_WAIT: 'Новый код можно запросить после завершения ожидания.',
    RATE_LIMIT: 'Лимит запросов достигнут. Попробуйте позже.',
    BAD_CODE: 'Код не подходит. Проверьте шесть цифр из SMS.',
    CODE_EXPIRED: 'Срок кода истёк. Запросите новый код.',
    NO_CODE: 'Нет действующего кода в этом сеансе. Запросите новый код.',
    TOO_MANY_TRIES: 'Лимит попыток исчерпан. Запросите новый код.',
    SEND_FAILED: 'Не удалось отправить SMS. Обновите состояние перед новым запросом.',
    CSRF: 'Защита сеанса устарела. Перезагрузите страницу.',
    AUTH: 'Войдите в профиль и повторно откройте этот раздел.'
  };

  function say(text) { message.textContent = text; }
  function seconds(value) {
    return typeof value === 'number' && isFinite(value) && value >= 0 && value <= 3600
      ? Math.ceil(value) : null;
  }
  function remaining() { return Math.max(0, Math.ceil((nextSend - Date.now()) / 1000)); }
  function render() {
    var wait = remaining();
    sendForm.hidden = !ready || verified || !available;
    codeForm.hidden = !ready || verified || !pending;
    phone.disabled = sendButton.disabled = !ready || busy || verified || !available || wait > 0;
    code.disabled = codeButton.disabled = !ready || busy || verified || !pending;
    reload.disabled = busy;
    waitMessage.textContent = wait > 0 ? 'Повторный запрос: через ' + wait + ' с.' : '';
    if (timer !== null) { clearTimeout(timer); timer = null; }
    if (wait > 0 && ready && !verified) timer = setTimeout(render, 1000);
  }
  function unavailableResponse() {
    ready = false;
    say('Не удалось получить состояние телефона. Нажмите «Обновить состояние».');
  }
  function unknownWrite() {
    ready = false;
    say('Ответ не получен. Нажмите «Обновить состояние», чтобы проверить результат. Запрос автоматически не повторяется.');
  }
  function errorCode(result) {
    var error = result && result.data && result.data.error;
    return error && typeof error.code === 'string' ? error.code : '';
  }
  function showError(result, action) {
    var name = errorCode(result);
    var error = result && result.data && result.data.error;
    var delay = error && error.details && seconds(error.details.wait);
    if (typeof delay === 'number') nextSend = Date.now() + delay * 1000;
    say(errors[name] || 'Не удалось выполнить действие. Обновите состояние и попробуйте позже.');
    if (action === 'state') { ready = false; return; }
    if (action === 'confirm' && name === 'BAD_CODE') return;
    if (name === 'CODE_EXPIRED' || name === 'NO_CODE' || name === 'TOO_MANY_TRIES') {
      pending = false;
      return;
    }
    if (action === 'send' && ['BAD_PHONE', 'PHONE_PENDING_MISMATCH', 'RESEND_WAIT', 'RATE_LIMIT'].indexOf(name) !== -1) return;
    // Other failures may have consumed a challenge: require a fresh read before another write.
    ready = false;
  }
  function stateMessage() {
    if (verified) return 'Телефон подтверждён.';
    if (pending) return 'Введите код из SMS, которое вы запросили в этом сеансе.';
    return available ? 'Введите свой мобильный номер и запросите код.' : 'Отправка SMS сейчас недоступна. Попробуйте позже.';
  }
  function loadState() {
    if (busy) return;
    busy = true;
    render();
    V.api(base + 'phone-state').then(function (result) {
      if (!result || !result.ok) { showError(result, 'state'); return; }
      var data = result.data;
      var retry = data && seconds(data.retry_after);
      if (!data || typeof data.available !== 'boolean' || typeof data.verified !== 'boolean' || typeof data.pending !== 'boolean' || retry === null || typeof retry !== 'number') {
        unavailableResponse(); return;
      }
      verified = data.verified;
      available = data.available;
      pending = !verified && data.pending;
      nextSend = Date.now() + retry * 1000;
      ready = true;
      code.value = '';
      if (verified) phone.value = '';
      say(stateMessage());
    }).catch(unavailableResponse).then(function () { busy = false; render(); });
  }

  sendForm.addEventListener('submit', function (event) {
    event.preventDefault();
    if (!ready || busy || verified || !available || remaining() > 0) return;
    var value = phone.value.trim();
    if (!value) { say(errors.BAD_PHONE); phone.focus(); return; }
    busy = true;
    render();
    V.api(base + 'phone-send', { phone: value }).then(function (result) {
      if (!result || !result.ok) { showError(result, 'send'); return; }
      var data = result.data;
      var retry = data && seconds(data.retry_after);
      if (!data || data.sent !== true || retry === null || typeof retry !== 'number') { unknownWrite(); return; }
      nextSend = Date.now() + retry * 1000;
      pending = true;
      phone.value = '';
      code.value = '';
      say('SMS отправлено. Введите код из шести цифр.');
    }).catch(unknownWrite).then(function () {
      busy = false; render();
      if (ready && pending && !code.disabled) code.focus();
    });
  });
  codeForm.addEventListener('submit', function (event) {
    event.preventDefault();
    if (!ready || busy || verified || !pending) return;
    var value = code.value.trim();
    if (!/^[0-9]{6}$/.test(value)) { say(errors.BAD_CODE); code.focus(); return; }
    code.value = '';
    busy = true;
    render();
    // Target and current user come exclusively from the server-side challenge.
    V.api(base + 'phone-confirm', { code: value }).then(function (result) {
      if (!result || !result.ok) { showError(result, 'confirm'); return; }
      if (!result.data || result.data.verified !== true) { unknownWrite(); return; }
      verified = true;
      pending = false;
      phone.value = '';
      say('Телефон подтверждён.');
    }).catch(unknownWrite).then(function () { busy = false; render(); });
  });
  reload.addEventListener('click', function () { loadState(); });
  if (!V || typeof V.api !== 'function') {
    say('Не удалось загрузить раздел. Перезагрузите страницу.');
    reload.disabled = true;
    return;
  }
  loadState();
}());
