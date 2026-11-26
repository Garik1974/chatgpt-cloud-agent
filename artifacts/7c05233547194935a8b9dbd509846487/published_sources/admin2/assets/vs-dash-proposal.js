/* AP-125: isolated package-30 mock. Its controls never call business APIs. */
(function () {
  'use strict';
  function install(VD) {
    var root = document.querySelector('[data-vd-root]');
    if (!root || VD.demo || VD.role !== 'owner' || root.getAttribute('data-viewas')) return;
    var active = null;
    function theme() {
      var t = document.documentElement.getAttribute('data-theme');
      return t === 'light' || (t === 'system' && window.matchMedia &&
        window.matchMedia('(prefers-color-scheme: light)').matches) ? 'light' : 'dark';
    }
    function sendTheme() {
      if (active && active.frame && active.frame.isConnected && active.ready) {
        // Opaque sandbox origin: only this non-sensitive, validated theme word is sent.
        active.frame.contentWindow.postMessage({ vsTheme: theme() }, '*');
      }
    }
    function receive(event) {
      if (!active || !active.frame || !active.frame.isConnected ||
          event.source !== active.frame.contentWindow || event.origin !== 'null') return;
      var data = event.data;
      if (!data || data.type !== 'viksale-proposal-ready' || data.version !== 1 ||
          data.screens !== 21 || data.navigation !== 21) return;
      active.ready = true;
      window.clearTimeout(active.timer);
      active.status.textContent = 'Макет загружен. Все показанные данные вымышлены.';
      active.status.setAttribute('data-proposal-state', 'ready');
      active.retry.hidden = true;
      active.frame.style.visibility = 'visible';
      active.frame.removeAttribute('aria-hidden');
      active.frame.removeAttribute('aria-busy');
      sendTheme();
    }
    function screen(box) {
      if (active) window.clearTimeout(active.timer);
      var notice = document.createElement('div');
      notice.className = 'vd-note vd-note--info';
      notice.setAttribute('role', 'note');
      notice.setAttribute('data-proposal-notice', '');
      notice.textContent = 'Макет-предложение, пакет 30. Данные вымышлены. Кнопки показывают демонстрационные сценарии: они не изменяют сайт и не отправляют сообщения.';
      var tools = document.createElement('div');
      tools.className = 'vd-row';
      tools.style.margin = '12px 0';
      var status = document.createElement('p');
      status.className = 'vd-tx2';
      status.setAttribute('role', 'status');
      status.setAttribute('aria-live', 'polite');
      var retry = document.createElement('button');
      retry.type = 'button';
      retry.className = 'vd-btn vd-btn--sm';
      retry.textContent = 'Повторить загрузку макета';
      retry.setAttribute('data-proposal-retry', '');
      retry.hidden = true;
      var host = document.createElement('div');
      host.setAttribute('data-proposal-host', '');
      tools.appendChild(status);
      tools.appendChild(retry);
      box.appendChild(notice);
      box.appendChild(tools);
      box.appendChild(host);
      var state = { frame: null, status: status, retry: retry, ready: false, timer: null };
      active = state;
      function load() {
        window.clearTimeout(state.timer);
        while (host.firstChild) host.removeChild(host.firstChild);
        var frame = document.createElement('iframe');
        frame.className = 'vd-proposal-frame';
        frame.title = 'Макет админки, пакет 30 — вымышленные данные';
        frame.setAttribute('sandbox', 'allow-scripts');
        frame.setAttribute('referrerpolicy', 'no-referrer');
        frame.setAttribute('aria-busy', 'true');
        frame.style.cssText = 'display:block;width:100%;height:78vh;min-height:520px;border:1px solid var(--line);border-radius:12px;background:var(--bg)';
        frame.style.visibility = 'hidden';
        frame.setAttribute('aria-hidden', 'true');
        state.frame = frame;
        state.ready = false;
        status.textContent = 'Загружаем макет…';
        status.setAttribute('data-proposal-state', 'loading');
        retry.hidden = true;
        frame.src = '/admin2/proposal-frame.php?embed=1&theme=' + theme();
        host.appendChild(frame);
        state.timer = window.setTimeout(function () {
          if (active !== state || state.ready || !host.isConnected) return;
          status.textContent = 'Не удалось загрузить макет. Повторите загрузку; если сеанс закончился, снова откройте админку.';
          status.setAttribute('data-proposal-state', 'unavailable');
          retry.hidden = false;
          frame.style.visibility = 'hidden';
          frame.setAttribute('aria-hidden', 'true');
        }, 12000);
        if (VD.state && Array.isArray(VD.state.timers)) VD.state.timers.push(state.timer);
      }
      retry.addEventListener('click', load);
      load();
    }
    if (!VD.registerScreen('proposal', screen)) return;
    window.addEventListener('message', receive);
    if (window.MutationObserver) new MutationObserver(sendTheme).observe(document.documentElement,
      { attributes: true, attributeFilter: ['data-theme'] });
    if (window.matchMedia) {
      var media = window.matchMedia('(prefers-color-scheme: light)');
      if (media.addEventListener) media.addEventListener('change', sendTheme);
      else if (media.addListener) media.addListener(sendTheme);
    }
    if (VD.state && VD.state.screen === 'proposal' && VD.rerender) VD.rerender();
  }
  if (window.VSDash) install(window.VSDash);
  else (window.VSDashPlugins = window.VSDashPlugins || []).push(install);
})();
