/* ВикСейл / VikSale — настройки согласия; клиентская аналитика отключена при импорте. Автор исходного файла: агент Claude, 25.10.2026. */
(function(){
'use strict';
function rd(k){try{return localStorage.getItem(k)}catch(e){return null}}
function ck(v){document.cookie='vs_ck=;path=/;max-age=0';document.cookie='vs_ck='+v+';path=/shop;max-age=31536000;samesite=lax'+(location.protocol==='https:'?';secure':'')}
/* согласие на cookies статистики → cookie vs_ck (сервер ставит vs_sid только при all) */
var c=rd('vs-ck');if(c==='all'||c==='min')ck(c);
document.addEventListener('click',function(e){var b=e.target.closest('[data-ck]');if(b)ck(b.getAttribute('data-ck')==='all'?'all':'min')});
// Сбор просмотров, поисковых запросов, кликов и показов отключён.
})();
