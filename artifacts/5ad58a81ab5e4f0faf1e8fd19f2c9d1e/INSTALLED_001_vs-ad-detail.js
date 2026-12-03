/* Photo switching only. No API, auth, storage, favourite, contact or payment behavior. */
(function () {
  'use strict';
  function init(root) {
    if (root.hasAttribute('data-vs-ad-gallery-ready')) return;
    root.setAttribute('data-vs-ad-gallery-ready', '');
    var photo = root.querySelector('[data-vs-ad-photo]');
    var slot = root.querySelector('[data-vs-ad-photo-slot]');
    var fallback = root.querySelector('[data-vs-ad-photo-fallback]');
    var status = root.querySelector('[data-vs-ad-photo-status]');
    var links = Array.prototype.slice.call(root.querySelectorAll('[data-vs-ad-photo-link]'));
    if (!photo || !slot || !fallback) return;
    function loaded() {
      photo.hidden = false;
      fallback.hidden = true;
      slot.classList.remove('ph--none');
    }
    function failed() {
      photo.hidden = true;
      fallback.textContent = 'Не удалось загрузить фото';
      fallback.hidden = false;
      slot.classList.add('ph--none');
      if (status) status.textContent = 'Не удалось загрузить фотографию';
    }
    function select(index, focus) {
      var link = links[index], url;
      if (!link) return false;
      try { url = new URL(link.getAttribute('href'), window.location.href); }
      catch (_) { return false; }
      if (!/^https?:$/.test(url.protocol) || url.origin !== window.location.origin) return false;
      photo.alt = link.getAttribute('data-vs-ad-photo-alt') || '';
      fallback.hidden = true;
      slot.classList.remove('ph--none');
      photo.hidden = false;
      photo.src = url.href;
      links.forEach(function (item, n) {
        if (n === index) item.setAttribute('aria-current', 'true');
        else item.removeAttribute('aria-current');
      });
      if (status) status.textContent = 'Фотография ' + (index + 1) + ' из ' + links.length;
      if (focus) link.focus();
      return true;
    }
    photo.addEventListener('load', loaded);
    photo.addEventListener('error', failed);
    if (photo.complete && photo.naturalWidth === 0) failed();
    links.forEach(function (link, index) {
      link.addEventListener('click', function (event) {
        if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        if (select(index, false)) event.preventDefault();
      });
      link.addEventListener('keydown', function (event) {
        if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
        var target;
        if (event.key === 'ArrowRight') target = (index + 1) % links.length;
        else if (event.key === 'ArrowLeft') target = (index + links.length - 1) % links.length;
        else if (event.key === 'Home') target = 0;
        else if (event.key === 'End') target = links.length - 1;
        else return;
        if (select(target, true)) event.preventDefault();
      });
    });
  }
  function ready() {
    document.querySelectorAll('.vs-ad-detail [data-vs-ad-gallery]').forEach(init);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready, { once: true });
  else ready();
})();
