/* Пакет 67: приватный предпросмотр на существующей публичной странице. */
(function (W, D) {
'use strict';
var url = new URL(W.location.href);
if (url.searchParams.get('vs_anim_preview') !== '1') return;
var match = /^#vs_anim_test=([a-f0-9]{24})$/.exec(url.hash);
function notice() {
    var p = D.createElement('p');
    p.setAttribute('role', 'status');
    p.textContent = 'Предпросмотр недоступен. Откройте новую ссылку «Показать мне» из админки.';
    p.style.cssText = 'position:fixed;bottom:12px;left:12px;right:12px;z-index:2147480002;padding:10px;background:#1e2330;color:#fff;text-align:center;border-radius:8px';
    D.body.appendChild(p);
}
if (!match) { notice(); return; }
var token = match[1];
url.hash = ''; url.searchParams.delete('vs_anim_preview');
try { W.history.replaceState(W.history.state, '', url.pathname + url.search); } catch (e) { notice(); return; }
if (!W.VSAnim || typeof W.VSAnim.test !== 'function') { notice(); return; }
var controller = new AbortController();
var timer = W.setTimeout(function () { controller.abort(); }, 10000);
W.fetch('/admin2/api/anim?action=test_preview', {
    method: 'GET', credentials: 'same-origin', mode: 'same-origin', redirect: 'error',
    cache: 'no-store', referrerPolicy: 'no-referrer', signal: controller.signal,
    headers: {'Accept': 'application/json', 'X-VS-Anim-Preview': token}
}).then(function (res) {
    if (!res.ok || !/application\/json/i.test(res.headers.get('Content-Type') || '')) throw new Error('PREVIEW_UNAVAILABLE');
    return res.json();
}).then(function (cfg) {
    if (!cfg || !Array.isArray(cfg.boxes) || cfg.boxes.length !== 1 || cfg.boxes[0].preview !== true) throw new Error('PREVIEW_INVALID');
    var box = cfg.boxes[0];
    if (!box || typeof box !== 'object') throw new Error('PREVIEW_INVALID');
    // Нативный test принудительно помечает бокс preview, не меняет лимиты/статистику посетителя.
    var slot = null;
    if (box.kind === 'topbar' && !D.querySelector('.vsa-t-slot')) {
        var header = D.querySelector('[data-vs-header],header.top');
        if (header) { slot = D.createElement('div'); slot.className = 'vsa-t-slot'; header.insertAdjacentElement('afterend', slot); }
    }
    var result = W.VSAnim.test(box, {cap: cfg.cap || {}, boxes: [box]});
    if (!result) { if (slot) slot.remove(); notice(); }
}).catch(function () { notice(); }).finally(function () { W.clearTimeout(timer); });
})(window, document);
