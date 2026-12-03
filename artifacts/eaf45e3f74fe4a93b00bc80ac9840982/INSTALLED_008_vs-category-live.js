/* Progressive enhancement for the server category page. No demo routers or network writes. */
(function () {
 'use strict';
 var page = document.getElementById('vsCategoryPage'), data = document.getElementById('vsCategoryData');
 if (!page || !data) return;
 var config; try { config = JSON.parse(data.textContent); } catch (e) { return; }
 var base = typeof config.base === 'string' && /^(?:\/[a-zA-Z0-9_-]+)*$/.test(config.base) ? config.base : '';
 var tree = config.tree && Array.isArray(config.tree.n) ? config.tree : {n: []};
 var by = {};
 tree.n.forEach(function (r) { if (Array.isArray(r) && /^[a-z0-9_-]{1,120}$/.test(r[2])) by[r[2]] = r; });
 function href(node) { return base + '/category/' + (node && by[node.slug] ? node.slug + '/' : ''); }
 function icon(node, size) {
  var row = by[node.slug], path = row && row[4];
  if (typeof path === 'string' && /^(?:assets\/cat|uploads\/ad_categories\/icons)\/[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.(?:webp|png|jpe?g|avif|svg)$/.test(path) && path.indexOf('..') < 0) {
   var img = document.createElement('img'); img.width = size; img.height = size; img.alt = ''; img.decoding = 'async'; img.src = base + '/' + path;
   img.addEventListener('error', function () { img.replaceWith(fallback(size)); }, {once: true}); return img;
  }
  return fallback(size);
 }
 function fallback(size) { var span = document.createElement('span'); span.className = 'cat__ic--none'; span.setAttribute('aria-hidden', 'true'); span.style.width = size + 'px'; span.style.height = size + 'px'; span.textContent = '◇'; return span; }
 var mount = document.getElementById('vsAllCats');
 if (mount && tree.n.length && window.VSAllCats) {
  try {
   window.VS_CAT_TREE = tree;
   window.VSAllCats.mount(mount, {mode: config.mode, popular: Array.isArray(config.popular) ? config.popular : [], href: href, icon: icon, addHref: base + '/account/add-ad'});
   var fallbackBox = document.getElementById('vsCatalogFallback'); if (fallbackBox) fallbackBox.hidden = true;
  } catch (e) { mount.textContent = ''; }
 }
 var toggle = document.getElementById('cpFilterToggle'), filters = document.getElementById('cpFilters');
 if (toggle && filters) {
  page.classList.add('cp-enhanced');
  toggle.addEventListener('click', function () {
   var open = !filters.classList.contains('is-open'); filters.classList.toggle('is-open',open); toggle.setAttribute('aria-expanded',String(open));
   if (open) { var input = filters.querySelector('input'); if (input) input.focus(); }
  });
  filters.addEventListener('keydown', function (e) { if (e.key === 'Escape' && filters.classList.contains('is-open')) { filters.classList.remove('is-open'); toggle.setAttribute('aria-expanded','false'); toggle.focus(); } });
 }
 if (config.current && by[config.current]) {
  try {
   var recent = JSON.parse(localStorage.getItem('vs_cat_recent') || '[]');
   if (!Array.isArray(recent)) recent = [];
   recent = recent.filter(function (slug) { return typeof slug === 'string' && by[slug] && slug !== config.current; });
   recent.unshift(config.current); localStorage.setItem('vs_cat_recent',JSON.stringify(recent.slice(0,6)));
  } catch (e) {}
 }
})();
