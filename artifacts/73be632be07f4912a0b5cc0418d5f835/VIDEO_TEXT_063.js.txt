/* ВикСейл/VikSale · vs-lk-core.js · сжатая версия; исходник для правок — папка «Исходники_для_правок» */
(function(){'use strict';if(window.VSL)return;var IC={img:'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 17-5-5-9 8"/>',dots:'<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',check:'<path d="m5 12 5 5 9-10"/>',x:'<path d="M6 6l12 12M18 6 6 18"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',bell:'<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',chat:'<path d="M4 5h16v11H8l-4 4z"/>',heart:'<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',star:'<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',shield:'<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/>',key:'<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M17 6l3 3"/>',pin:'<path d="M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11z"/><circle cx="12" cy="10" r="2"/>',wallet:'<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M16 12h3M3 9h18"/>',coin:'<circle cx="12" cy="12" r="8"/><path d="M10 9h3a2 2 0 0 1 0 4h-3V9zm0 4v3"/>',doc:'<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>',gift:'<rect x="4" y="9" width="16" height="11" rx="1"/><path d="M12 9v11M4 13h16M12 9c-3 0-5-1-5-3s3-2 5 3c2-5 5-5 5-3s-2 3-5 3z"/>',chart:'<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',mail:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',user:'<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>',gear:'<circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.4 1a7 7 0 0 0-2-1.2L14 3h-4l-.5 2.7a7 7 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.5A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.4 2.4-1a7 7 0 0 0 2 1.2L10 21h4l.5-2.7a7 7 0 0 0 2-1.2l2.4 1 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"/>',rocket:'<path d="M5 15c-1 2-1 5-1 5s3 0 5-1M9 12l3 3M15 4c3 0 5 2 5 5 0 5-6 9-6 9l-4-4s4-6 9-6"/>',truck:'<path d="M3 6h11v10H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',box:'<path d="m3 7 9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10"/>',tag:'<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/>',users:'<circle cx="9" cy="8" r="3.5"/><path d="M2 20c.8-3.5 3.5-5 7-5s6.2 1.5 7 5M16 4a3.5 3.5 0 0 1 0 7M18 15c2 .6 3.4 2.2 4 5"/>',copy:'<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',plus:'<path d="M12 5v14M5 12h14"/>',arrow:'<path d="M5 12h14M13 6l6 6-6 6"/>',lock:'<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',phone:'<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/>',eye:'<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1"/>',grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'};function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function safeUrl(u){u=String(u||'');return/^\/(?![\/\\])[^\s"'<>\\]*$/.test(u)?u:'';}
function safeImg(u){u=String(u||'');return/^data:image\/(webp|png|jpeg)[;,][^"'<>\s]*$/.test(u)?u:safeUrl(u);}
function ic(n){return IC[n]?'<svg viewBox="0 0 24 24" aria-hidden="true">'+IC[n]+'</svg>':'';}
function num(n){return Number(n||0).toLocaleString('ru-RU');}
function rub(n){return Number(n||0).toLocaleString('ru-RU',{minimumFractionDigits:0,maximumFractionDigits:2})+' ₽';}
function pl(n,a,b,c){n=Math.abs(n)%100;var m=n%10;return(n>10&&n<20)?c:m===1?a:(m>1&&m<5)?b:c;}
function parseD(s){if(!s)return null;var p=String(s).replace('T',' ').split(/[- :]/);var d=new Date(+p[0],p[1]-1,+p[2],+(p[3]||0),+(p[4]||0));return isNaN(d)?null:d;}
function date(s){var d=parseD(s);if(!d)return'';var o={day:'numeric',month:'long'};if(d.getFullYear()!==new Date().getFullYear())o.year='numeric';return d.toLocaleDateString('ru-RU',o);}
function dateTime(s){var d=parseD(s);return d?date(s)+', '+('0'+d.getHours()).slice(-2)+':'+('0'+d.getMinutes()).slice(-2):'';}
function store(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v);}catch(e){}return null;}
function backUrl(){var b=location.pathname+location.search;return b.length<=300&&/^\/(?!\/)[A-Za-z0-9\/_\-.?=&%]*$/.test(b)?b:'/account/';}
function csrf(){var m=document.querySelector('meta[name="csrf-token"]');return(m&&m.content)||window.VS_CSRF||'';}
function idOf(x){return String(x==null?'':x).replace(/\D/g,'');}
function api(url,body,method){var o={credentials:'same-origin',headers:{'Accept':'application/json'}};if(body||method){o.method=method||'POST';o.headers['X-CSRF-Token']=csrf();if(body){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body);}}
return fetch(url,o).then(function(r){if(r.status===401){location.href='/login?back='+encodeURIComponent(backUrl());throw new Error('auth');}
return r.json().catch(function(){return{};}).then(function(d){if(r.ok&&d&&d.vikcoin_balance!=null)setCoins(d.vikcoin_balance);return{ok:r.ok,status:r.status,data:d||{}};});});}
var COIN_API={summary:'/api/v7/bonus/summary',seen:'/api/v7/bonus/seen'};function coinN(b){var n=Math.floor(Number(b));return isFinite(n)&&n>=0?n:null;}
function paintCoins(b){var n=coinN(b);if(n===null)return;[].forEach.call(document.querySelectorAll('[data-vsl-coins]'),function(el){var c=el.querySelector('.vs-coin');el.textContent=num(n);if(c)el.insertBefore(c,el.firstChild);});}
function setCoins(b){var n=coinN(b);if(n===null)return;paintCoins(n);store('vs_vikcoin',String(n));try{document.dispatchEvent(new CustomEvent('vs:vikcoin',{detail:{balance:n,from:'lk'}}));}catch(e){}}
document.addEventListener('vs:vikcoin',function(e){if(e.detail&&e.detail.from!=='lk')paintCoins(e.detail.balance);});window.addEventListener('storage',function(e){if(e.key==='vs_vikcoin'&&e.newValue!=null)paintCoins(e.newValue);});function refreshCoins(){return fetch(COIN_API.summary,{credentials:'same-origin',headers:{'Accept':'application/json'}}).then(function(r){return r.ok?r.json():null;}).then(function(s){if(s)setCoins(s.balance);return s;}).catch(function(){return null;});}
function coinsAfter(data,why,plain){var b=data&&data.bonus,n=b?coinN(b.amount):null;if(!n){if(plain)toast(plain);return;}
if(b.state==='review'){toast((plain?plain+'. ':'')+'ВикКойны начислим после проверки');return;}
refreshCoins().then(function(s){var lc=s&&s.last_credit,id=lc&&Number(idOf(lc.id));if(id&&lc.seen===false&&coinN(lc.amount)===n){toast('+'+num(n)+' '+pl(n,'ВикКойн','ВикКойна','ВикКойнов')+(why?' за '+why:''));api(COIN_API.seen,{id:id}).catch(function(){});}else if(plain)toast(plain);});}
function errCode(res){return(res&&res.data&&res.data.error&&res.data.error.code)||'NET';}
var MSG={NOT_FOUND:'Не найдено — обновите страницу',BAD_STATUS:'Состояние изменилось — обновите страницу',CSRF:'Сессия устарела — обновите страницу',PHONE_REQUIRED:'Сначала подтвердите телефон в профиле',RATE_LIMIT:'Слишком часто. Попробуйте чуть позже',BAD_INPUT:'Проверьте поля — что-то заполнено неверно',NOT_AVAILABLE:'Функция пока недоступна',NET:'Нет связи. Проверьте интернет и попробуйте ещё раз',SERVER:'Не получилось, попробуйте ещё раз'};function msg(res,extra){var c=errCode(res);return(extra&&extra[c])||MSG[c]||(res&&res.data&&res.data.error&&res.data.error.message)||MSG.SERVER;}
var toastT;function toast(text,bad){var t=document.getElementById('vslToast');if(!t){t=document.createElement('div');t.id='vslToast';t.setAttribute('role','status');t.setAttribute('aria-live','polite');document.body.appendChild(t);}
t.className='vsl-toast'+(bad?' is-bad':'');t.textContent=String(text);t.hidden=false;t.removeAttribute('data-coin-done');if(window.VSL&&VSL.coins)VSL.coins(t);clearTimeout(toastT);toastT=setTimeout(function(){t.hidden=true;},4000);}
var lastFocus=null,inertRoot=null;function dialog(title,text,body,buttons,opts){closeDialog();lastFocus=(opts&&opts.returnFocus)||document.activeElement;var d=document.createElement('div');d.className='vsl-dlg vsl';d.id='vslDlg';d.innerHTML='<div class="vsl-dlg__box" role="dialog" aria-modal="true" aria-labelledby="vslDlgT"><h2 class="vsl-dlg__t" id="vslDlgT">'+esc(title)+'</h2>'+(text?'<p class="vsl-dlg__x">'+text+'</p>':'')+(body||'')+'<div class="vsl-dlg__acts">'+(buttons||'')+'</div></div>';document.body.appendChild(d);inertRoot=document.querySelector('.vsl[data-vsl-root]');if(inertRoot)inertRoot.setAttribute('inert','');var f=d.querySelector('input:checked,input,select,textarea,[data-go],button');if(f)f.focus();var locked=!!(opts&&opts.locked);if(locked)d.classList.add('is-locked');d.addEventListener('click',function(e){if((e.target===d&&!locked)||e.target.closest('[data-dlg-x]'))closeDialog();});d.addEventListener('change',function(e){if(e.target.type==='radio')d.querySelectorAll('.vsl-opt').forEach(function(o){var i=o.querySelector('input');o.classList.toggle('is-on',!!(i&&i.checked));});});d.addEventListener('keydown',function(e){if(e.key==='Escape'){if(!pop&&!card&&!locked)closeDialog();return;}
if(e.key!=='Tab')return;var f=d.querySelectorAll('button:not([disabled]),a[href],input:not([disabled]),select,textarea'),a=f[0],z=f[f.length-1];if(!a)return;if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus();}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus();}});return d;}
function closeDialog(){var d=document.getElementById('vslDlg');if(!d)return;d.remove();if(inertRoot)inertRoot.removeAttribute('inert');if(lastFocus&&document.body.contains(lastFocus))lastFocus.focus();}
function busy(d,on){var b=d&&d.querySelector('[data-go]');if(b){b.disabled=on!==false;b.setAttribute('aria-busy',String(on!==false));}}
var CANCEL='<button type="button" class="vsl-btn vsl-btn--ghost" data-dlg-x>Отмена</button>';function closeMenus(scope,except){(scope||document).querySelectorAll('.vsl-menu').forEach(function(m){if(m!==except){m.hidden=true;if(window.vsUi&&vsUi.unplace)vsUi.unplace(m);var b=m.previousElementSibling;if(b)b.setAttribute('aria-expanded','false');}});}
function bindMenus(root){root.addEventListener('click',function(e){var t=e.target.closest('[data-menu]');if(!t){if(!e.target.closest('.vsl-menu'))closeMenus(root);return;}
var m=t.nextElementSibling,open=m.hidden;closeMenus(root,m);m.hidden=!open;t.setAttribute('aria-expanded',String(open));if(open){if(window.vsUi&&vsUi.place)vsUi.place(m,t,{close:function(){m.hidden=true;t.setAttribute('aria-expanded','false');}});else m.classList.toggle('is-down',t.getBoundingClientRect().top<m.offsetHeight+80);var f=m.querySelector('a,button');if(f)f.focus();}});root.addEventListener('keydown',function(e){var m=e.target.closest('.vsl-menu');if(e.key==='Escape'){var o=root.querySelector('.vsl-menu:not([hidden])');if(o){closeMenus(root);o.previousElementSibling.focus();}return;}
if(m&&(e.key==='ArrowDown'||e.key==='ArrowUp')){e.preventDefault();var it=[].slice.call(m.querySelectorAll('a,button')),i=it.indexOf(e.target);it[(i+(e.key==='ArrowDown'?1:-1)+it.length)%it.length].focus();}});document.addEventListener('click',function(e){if(!root.contains(e.target))closeMenus(root);});}
var FINE=!!(window.matchMedia&&matchMedia('(hover: hover) and (pointer: fine)').matches),ptrDown=false,muteFocus=false;document.addEventListener('pointerdown',function(){ptrDown=true;setTimeout(function(){ptrDown=false;},700);},true);function desc(el,id,on){var v=(el.getAttribute('aria-describedby')||'').split(/\s+/).filter(function(x){return x&&x!==id;});if(on)v.push(id);if(v.length)el.setAttribute('aria-describedby',v.join(' '));else el.removeAttribute('aria-describedby');}
function popCtl(o){var tIn=0,tOut=0,by='';function within(n){var b=o.box(),w=o.owner();return!!(n&&n.nodeType===1)&&(!!(b&&b.contains(n))||!!(w&&w.contains(n)));}
function open(el,how){clearTimeout(tIn);clearTimeout(tOut);if(o.owner()!==el)o.show(el);if(o.owner()===el)by=how||'click';}
function close(){clearTimeout(tIn);clearTimeout(tOut);by='';o.hide();}
function closeFocus(){var f=o.owner();close();if(f&&f.focus&&document.body.contains(f)){muteFocus=true;f.focus();muteFocus=false;}}
function trig(n){var el=n&&n.closest&&n.closest(o.sel),b=o.box();return el&&!(b&&b.contains(el))?el:null;}
document.addEventListener('mouseover',function(e){if(!FINE)return;if(o.owner()&&within(e.target)){clearTimeout(tOut);return;}
var el=trig(e.target);if(!el)return;clearTimeout(tIn);tIn=setTimeout(function(){open(el,'hover');},o.inMs);});document.addEventListener('mouseout',function(e){if(!FINE)return;var el=trig(e.target),rt=e.relatedTarget;if(el&&rt&&el.contains(rt))return;if(el)clearTimeout(tIn);if(!o.owner()||!within(e.target)||within(rt))return;clearTimeout(tOut);tOut=setTimeout(close,o.outMs);});document.addEventListener('click',function(e){var el=trig(e.target);if(el){if(o.prevent)e.preventDefault();if(o.owner()===el){if(by==='click')close();else by='click';}else open(el,'click');return;}
if(o.owner()&&!within(e.target))close();});document.addEventListener('focusin',function(e){if(muteFocus||ptrDown)return;var el=trig(e.target);if(el)open(el,'focus');});document.addEventListener('focusout',function(e){var rt=e.relatedTarget;if(o.owner()&&rt&&within(e.target)&&!within(rt))close();});document.addEventListener('keydown',function(e){if(e.key==='Escape'&&o.owner()){closeFocus();return;}
if(e.key!=='Tab'||!o.owner()||!o.box())return;var b=o.box(),w=o.owner(),f=[].slice.call(b.querySelectorAll('a[href],button,input,select,textarea')).filter(function(x){return!x.disabled;});if(!f.length)return;if(e.target===w&&!e.shiftKey){e.preventDefault();f[0].focus();return;}
var i=f.indexOf(e.target);if(i<0)return;if(e.shiftKey&&i===0){e.preventDefault();muteFocus=true;w.focus();muteFocus=false;}
else if(!e.shiftKey&&i===f.length-1){close();muteFocus=true;w.focus();muteFocus=false;}});return{open:open,close:close,closeFocus:closeFocus};}
var HINTS=Object.create(null),pop=null,popFor=null;function hintOf(k){var S=window.VS_HINTS,o=S&&Object.prototype.hasOwnProperty.call(S,k)?S[k]:null;if(o&&typeof o==='object'&&o.text)return[String(o.title||''),String(o.text),o.link?String(o.link):'',o.linkText?String(o.linkText):''];return Array.isArray(HINTS[k])?HINTS[k]:null;}
function q(key,label){return'<button type="button" class="vsl-q" data-hint="'+esc(key)+'" aria-label="'+esc(label||'Подсказка')+'" aria-expanded="false">?</button>';}
function hideHint(){if(pop){pop.remove();pop=null;}
if(popFor){popFor.setAttribute('aria-expanded','false');popFor.removeAttribute('aria-controls');desc(popFor,'vslPopT',false);popFor=null;}}
function showHint(btn){var h=hintOf(btn.getAttribute('data-hint'));if(!h)return;hideHint();pop=document.createElement('div');pop.className='vsl-pop vsl';pop.setAttribute('role','dialog');pop.id='vslPop';pop.setAttribute('aria-label',h[0]);var x=document.createElement('button');x.type='button';x.className='vsl-pop__x';x.setAttribute('aria-label','Закрыть подсказку');x.textContent='×';x.addEventListener('click',function(e){e.stopPropagation();hintCtl.closeFocus();});pop.appendChild(x);var b=document.createElement('b');b.textContent=h[0];pop.appendChild(b);var p=document.createElement('span');p.id='vslPopT';p.textContent=h[1];pop.appendChild(p);var link=safeUrl(h[2]);if(link){var a=document.createElement('a');a.href=link;a.textContent=' '+(h[3]||'Подробнее');pop.appendChild(a);}
document.body.appendChild(pop);pop.setAttribute('data-coin-once','');if(window.VSL&&VSL.coins)VSL.coins(pop);btn.setAttribute('aria-expanded','true');btn.setAttribute('aria-controls','vslPop');desc(btn,'vslPopT',true);popFor=btn;placeHint();requestAnimationFrame(placeHint);setTimeout(placeHint,250);}
function placeHint(){if(!pop||!popFor)return;if(!document.body.contains(popFor)){hideHint();return;}
var r=popFor.getBoundingClientRect(),w=pop.offsetWidth,hgt=pop.offsetHeight;var left=Math.max(12,Math.min(r.left+r.width/2-w/2,innerWidth-w-12));var top=r.bottom+6+hgt>innerHeight?r.top-hgt-6:r.bottom+6;pop.style.left=left+'px';pop.style.top=Math.max(8,Math.min(top,innerHeight-hgt-8))+'px';}
var hintCtl=popCtl({sel:'.vsl-q',inMs:150,outMs:200,show:showHint,hide:hideHint,box:function(){return pop;},owner:function(){return popFor;},prevent:true});function hints(dict){for(var k in dict)if(Object.prototype.hasOwnProperty.call(dict,k))HINTS[k]=dict[k];}
window.addEventListener('scroll',placeHint,{passive:true,capture:true});window.addEventListener('resize',placeHint);var tip=null,tipFor=null;function hideTip(){if(tip){tip.remove();tip=null;}if(tipFor){desc(tipFor,'vslTip',false);tipFor=null;}}
function showTip(el){hideTip();var t=el.getAttribute('data-tip');if(!t)return;tip=document.createElement('div');tip.className='vsl-tip';tip.id='vslTip';tip.setAttribute('role','tooltip');tip.textContent=t;document.body.appendChild(tip);desc(el,'vslTip',true);tipFor=el;var r=el.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;tip.style.left=Math.max(8,Math.min(r.left+r.width/2-w/2,innerWidth-w-8))+'px';tip.style.top=(r.top-h-6<8?r.bottom+6:r.top-h-6)+'px';}
var tipCtl=popCtl({sel:'[data-tip]',inMs:300,outMs:200,show:showTip,hide:hideTip,box:function(){return tip;},owner:function(){return tipFor;},prevent:false});window.addEventListener('scroll',function(){tipCtl.close();},{passive:true});var CARDS=Object.create(null),card=null,cardFor=null;function cards(dict){for(var k in dict)if(Object.prototype.hasOwnProperty.call(dict,k))CARDS[k]=dict[k];}
function hideCard(){if(card){card.remove();card=null;}
if(cardFor){cardFor.setAttribute('aria-expanded','false');cardFor.removeAttribute('aria-controls');desc(cardFor,'vslHcT',false);cardFor=null;}}
function showCard(el){var f=CARDS[el.getAttribute('data-card')];if(typeof f!=='function')return;var c=f(el);if(!c)return;hideCard();card=document.createElement('div');card.className='vsl-hc vsl';card.id='vslHc';card.setAttribute('role','dialog');card.setAttribute('aria-label',c.title||'');var head=document.createElement('div');head.className='vsl-hc__h';if(c.icon&&IC[c.icon]){var i=document.createElement('span');i.className='vsl-hc__i';i.innerHTML=ic(c.icon);head.appendChild(i);}
var b=document.createElement('b');b.textContent=c.title||'';head.appendChild(b);if(c.toggle){var sw=document.createElement('label');sw.className='vsl-switch';var inp=document.createElement('input');inp.type='checkbox';inp.setAttribute('role','switch');inp.checked=!!c.toggle.on;inp.setAttribute('aria-label',c.toggle.label||c.title||'');var ii=document.createElement('i');sw.appendChild(inp);sw.appendChild(ii);head.appendChild(sw);inp.addEventListener('change',function(){inp.disabled=true;if(typeof c.toggle.onChange==='function')c.toggle.onChange(inp.checked,function(ok){inp.disabled=false;if(!ok)inp.checked=!inp.checked;});else inp.disabled=false;});}
card.appendChild(head);if(c.text){var p=document.createElement('p');p.id='vslHcT';p.textContent=c.text;card.appendChild(p);}
var link=c.link&&safeUrl(c.link[1]);if(link){var a=document.createElement('a');a.href=link;a.textContent=c.link[0];card.appendChild(a);}
document.body.appendChild(card);var r=el.getBoundingClientRect(),w=card.offsetWidth,h=card.offsetHeight;card.style.left=Math.max(8,Math.min(r.left,innerWidth-w-8))+'px';card.style.top=(r.bottom+6+h>innerHeight&&r.top-h-6>8?r.top-h-6:r.bottom+6)+'px';el.setAttribute('aria-expanded','true');el.setAttribute('aria-controls','vslHc');if(c.text)desc(el,'vslHcT',true);cardFor=el;}
var cardCtl=popCtl({sel:'[data-card]',inMs:250,outMs:300,show:showCard,hide:hideCard,box:function(){return card;},owner:function(){return cardFor;},prevent:true});window.addEventListener('resize',function(){cardCtl.close();});document.addEventListener('mousemove',function(e){var s=e.target.closest&&e.target.closest('.vsl-scrub');if(!s)return;var list;try{list=JSON.parse(s.getAttribute('data-imgs')||'[]');}catch(x){return;}
if(!Array.isArray(list))return;list=list.map(safeImg).filter(Boolean).slice(0,5);if(list.length<2)return;var r=s.getBoundingClientRect(),i=Math.min(list.length-1,Math.floor((e.clientX-r.left)/r.width*list.length));var img=s.querySelector('img');if(img&&img.getAttribute('src')!==list[i])img.setAttribute('src',list[i]);var dots=s.querySelectorAll('.vsl-scrub__d i');dots.forEach(function(d,k){d.classList.toggle('on',k===i);});});document.addEventListener('mouseout',function(e){var s=e.target.closest&&e.target.closest('.vsl-scrub');if(!s||s.contains(e.relatedTarget))return;var list;try{list=JSON.parse(s.getAttribute('data-imgs')||'[]');}catch(x){return;}
if(!Array.isArray(list))return;var first=safeImg(list[0]),img=s.querySelector('img');if(first&&img)img.setAttribute('src',first);s.querySelectorAll('.vsl-scrub__d i').forEach(function(d,k){d.classList.toggle('on',k===0);});});function bindSeg(seg,onPick){seg.addEventListener('click',function(e){var b=e.target.closest('[data-tab]');if(b)onPick(b.getAttribute('data-tab'));});seg.addEventListener('keydown',function(e){if(e.key!=='ArrowRight'&&e.key!=='ArrowLeft')return;var bs=[].slice.call(seg.querySelectorAll('[data-tab]')),i=bs.indexOf(document.activeElement);if(i<0)return;var n=bs[(i+(e.key==='ArrowRight'?1:-1)+bs.length)%bs.length];n.focus();onPick(n.getAttribute('data-tab'));});}
function paintSeg(seg,current,counts){seg.querySelectorAll('[data-tab]').forEach(function(b){var k=b.getAttribute('data-tab'),sel=k===current;b.setAttribute('aria-selected',String(sel));b.tabIndex=sel?0:-1;var n=b.querySelector('.vsl-seg__n');if(n&&counts)n.textContent=counts[k]!=null?counts[k]:'·';});}
function copy(text,okMsg){if(navigator.clipboard&&window.isSecureContext)navigator.clipboard.writeText(text).then(function(){toast(okMsg||'Скопировано');},function(){toast(text);});else toast(text);}
window.VSL={esc:esc,safeUrl:safeUrl,safeImg:safeImg,ic:ic,num:num,rub:rub,pl:pl,date:date,dateTime:dateTime,store:store,idOf:idOf,api:api,errCode:errCode,msg:msg,MSG:MSG,toast:toast,dialog:dialog,closeDialog:closeDialog,busy:busy,CANCEL:CANCEL,bindMenus:bindMenus,closeMenus:closeMenus,q:q,hints:hints,hideHint:hideHint,bindSeg:bindSeg,paintSeg:paintSeg,copy:copy,cards:cards,hideCard:hideCard,popCtl:popCtl,coinsAfter:coinsAfter,setCoins:setCoins,refreshCoins:refreshCoins,on:function(flags,k){return!!(flags&&flags[k]===true);}};})();(function(){'use strict';var V=window.VSL||(window.VSL={});if(V.coins)return;var RE=/ВикКойн/,NUM=/[+\-−]?\d[\d   ]*[\s ]*$/,ROOTS='[data-vsl-root],[data-vs-coins]';var SKIP=/^(INPUT|TEXTAREA|SELECT|OPTION|CODE|PRE|SCRIPT|STYLE|NOSCRIPT|SVG|TITLE)$/;var VSC='<b><i></i><i></i>'+new Array(19).join('<s></s>')+'</b>';function fill(r){if(r&&r.querySelectorAll)[].forEach.call(r.querySelectorAll('.vs-coin:empty'),function(s){s.innerHTML=VSC;});}function mk(){var s=document.createElement('span');s.className='vs-coin';s.setAttribute('aria-hidden','true');s.innerHTML=VSC;return s;}
function done(el,stop){for(;el&&el!==stop&&el.nodeType===1;el=el.parentNode){if(el.hasAttribute('data-coin-done')||SKIP.test(el.nodeName.toUpperCase())||el.isContentEditable||el.classList.contains('vsl-q'))return true;}
return false;}
function isCoinSvg(n){return n&&n.nodeName.toLowerCase()==='svg'&&n.innerHTML.indexOf('M10 9h3')>-1;}
function lead(el){if(!el||el.querySelector('.vs-coin'))return;var c=mk();el.insertBefore(c,el.firstChild);}
function coins(root){if(!root){[].forEach.call(document.querySelectorAll(ROOTS),function(r){coins(r);});return;}
if(root.nodeType!==1)return;fill(root);[].forEach.call(root.querySelectorAll('[data-vsl-coins],.vsl-tile'),function(el){if(el.hasAttribute('data-coin-done'))return;var tile=el.classList.contains('vsl-tile')?el:(el.closest&&el.closest('.vsl-tile'));var n=el.hasAttribute('data-vsl-coins')?el:el.querySelector('[data-vsl-coins]')||el.querySelector('.vsl-num')||el.querySelector('b');if(!n)return;var about=el.hasAttribute('data-vsl-coins')||el.querySelector('[data-vsl-coins]')||RE.test(el.textContent)||RE.test(n.getAttribute('data-tip')||'');if(!about||!/\d/.test(n.textContent))return;lead(n);el.setAttribute('data-coin-done','');if(tile)tile.setAttribute('data-coin-done','');});var w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,null),list=[],t;while((t=w.nextNode()))if(RE.test(t.nodeValue))list.push(t);list.forEach(function(node){var p=node.parentNode;if(!p||done(p,root.parentNode))return;var one=p.closest&&p.closest('[data-coin-once]');if(one&&one.querySelector('.vs-coin'))return;var s=node.nodeValue,i=s.search(RE),m=NUM.exec(s.slice(0,i));if(m&&i-m[0].length>=0)i-=m[0].length;else if(i===0||/^\s*$/.test(s.slice(0,i))){var prev=node.previousSibling;if(isCoinSvg(prev)){p.replaceChild(mk(),prev);p.setAttribute('data-coin-done','');return;}
if(prev&&prev.nodeType===1&&/^[+\-−]?\d[\d\s  ]*$/.test(prev.textContent)&&!prev.querySelector('.vs-coin')){p.insertBefore(mk(),prev);p.setAttribute('data-coin-done','');return;}}
var at=i>0?node.splitText(i):node;p.insertBefore(mk(),at);p.setAttribute('data-coin-done','');});}
var watched=typeof WeakSet==='function'?new WeakSet():null;function watch(r){if(!window.MutationObserver||!watched||watched.has(r))return;watched.add(r);var q=false;new MutationObserver(function(){if(q)return;q=true;requestAnimationFrame(function(){q=false;coins(r);});}).observe(r,{childList:true,subtree:true});}
function start(){fill(document);[].forEach.call(document.querySelectorAll(ROOTS),function(r){coins(r);watch(r);});}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();V.coins=coins;V.coinFill=function(r){fill(r||document);};})();(function(){'use strict';if(window.vsFav)return;var D=document,demo=location.protocol==='file:';var C={open:'/account/favorites/',login:'/login/',guest:true,authed:null,onLogin:null,onOpen:null,api:{add:'/api/v7/lk/favorites/add',remove:'/api/v7/lk/favorites/remove',merge:'/api/v7/lk/favorites/merge'}};var LS='vs_fav_demo',GL='vs_fav_guest',PEND='vs_fav_pending',cnt=null;function ss(k,v){try{if(v===undefined)return JSON.parse(sessionStorage.getItem(k)||'null');if(v===null)sessionStorage.removeItem(k);else sessionStorage.setItem(k,JSON.stringify(v));}catch(e){}return null;}
function lsGet(k,def){try{var v=JSON.parse(localStorage.getItem(k)||'null');return v==null?def:v;}catch(e){return def;}}
function lsSet(k,v){try{if(v==null)localStorage.removeItem(k);else localStorage.setItem(k,JSON.stringify(v));}catch(e){}}
function okId(s){s=String(s||'');return/^[A-Za-z0-9_-]{1,64}$/.test(s)?s:'';}
function guestIds(){var a=lsGet(GL,[]);return Array.isArray(a)?a.filter(okId).slice(0,200):[];}
function idOf(b){var a=b.getAttribute('data-fav-id')||b.getAttribute('data-fav')||'',c;if(!a&&(c=b.closest('[data-id]')))a=c.getAttribute('data-id');return okId(a);}
function isOn(b){return b.getAttribute('aria-pressed')==='true';}
function label(b){var t=b.querySelector('.vs-fav__t');if(t)return t;for(var n=b.lastChild;n;n=n.previousSibling){if(n.nodeType===3&&n.nodeValue.trim())return n;if(n.nodeType===1){if(n.tagName==='SPAN'&&!n.querySelector('svg')&&n.textContent.trim())return n;break;}}
return null;}
function paint(b,on,pulse){b.classList.add('vs-fav');b.setAttribute('aria-pressed',on?'true':'false');var tip=on?'В избранном':'В избранное';b.setAttribute('title',tip+(on?' — нажмите, чтобы убрать':''));var t=label(b);if(t){if(t.nodeType===3)t.nodeValue=' '+tip;else t.textContent=(/^\s/.test(t.textContent)?' ':'')+tip;}else b.setAttribute('aria-label',tip);if(pulse){b.classList.remove('is-pulse');void b.offsetWidth;b.classList.add('is-pulse');}}
function each(id,fn){if(!id)return;D.querySelectorAll('.vs-fav').forEach(function(x){if(idOf(x)===id&&!x.hasAttribute('data-fav-own'))fn(x);});}
function authed(){if(typeof C.authed==='function')return!!C.authed();var a=D.body.getAttribute('data-auth')||D.documentElement.getAttribute('data-auth');return a===null?true:a==='1';}
function count(delta){if(cnt===null){cnt=0;D.querySelectorAll('[data-vs-fav-count]').forEach(function(e){var n=parseInt(e.getAttribute('data-n'),10);if(n>cnt)cnt=n;});if(!authed())cnt=Math.max(cnt,guestIds().length);}
if(typeof delta==='number')cnt=Math.max(0,cnt+delta);D.querySelectorAll('[data-vs-fav-count]').forEach(function(e){e.textContent=cnt>99?'99+':String(cnt);e.hidden=cnt===0;e.setAttribute('data-n',String(cnt));var a=e.closest('a,button');if(a)a.setAttribute('aria-label',cnt?'Избранное, '+cnt:'Избранное');if(typeof delta==='number'&&delta>0){e.classList.remove('is-pop');void e.offsetWidth;e.classList.add('is-pop');}});return cnt;}
var tbox,tmr;function toast(text,act,fn){if(!tbox){tbox=D.createElement('div');tbox.className='vs-fav-toast';tbox.setAttribute('role','status');tbox.setAttribute('aria-live','polite');D.body.appendChild(tbox);}
tbox.textContent='';var s=D.createElement('span');s.textContent=text;tbox.appendChild(s);if(act){var a=D.createElement('button');a.type='button';a.className='vs-fav-toast__a';a.textContent=act;a.addEventListener('click',function(){hide();fn();});tbox.appendChild(a);}
tbox.classList.add('is-on');clearTimeout(tmr);tmr=setTimeout(hide,5000);}
function hide(){if(tbox)tbox.classList.remove('is-on');}
function back(id){var p=location.pathname+location.search;return/^\/(?!\/)[\w\-./?=&%]*$/.test(p)?p+(id?'#fav='+id:''):'/';}
function loginBox(id,on,title,text,ret){if(id)ss(PEND,{id:id,on:on,path:location.pathname});if(typeof C.onLogin==='function')return C.onLogin(function(){resume();});var w=D.createElement('div');w.className='vs-fav-login';w.setAttribute('role','dialog');w.setAttribute('aria-modal','true');w.setAttribute('aria-label','Вход');var c=D.createElement('div');c.className='vs-fav-login__c';var h=D.createElement('b');h.textContent=title||'Войдите, чтобы сохранить в избранное';var p=D.createElement('p');p.textContent=text||'После входа объявление сразу добавится в «Избранное» и будет на всех ваших устройствах.';var go=D.createElement('a');go.className='vs-fav-login__go';go.textContent='Войти или зарегистрироваться';go.href=C.login+(C.login.indexOf('?')<0?'?':'&')+'return='+encodeURIComponent(ret||back(id));var no=D.createElement('button');no.type='button';no.className='vs-fav-login__no';no.textContent='Не сейчас';function close(){w.remove();D.removeEventListener('keydown',esc);if(id)ss(PEND,null);}
function esc(e){if(e.key==='Escape')close();}
no.addEventListener('click',close);w.addEventListener('click',function(e){if(e.target===w)close();});D.addEventListener('keydown',esc);if(demo)go.addEventListener('click',function(e){e.preventDefault();w.remove();D.body.setAttribute('data-auth','1');merge();resume();});c.appendChild(h);c.appendChild(p);c.appendChild(go);c.appendChild(no);w.appendChild(c);D.body.appendChild(w);go.focus();}
function resume(){var p=ss(PEND);if(!p||p.path!==location.pathname||!authed())return;ss(PEND,null);var b=null;each(okId(p.id),function(x){b=b||x;});if(b&&isOn(b)!==!!p.on)toggle(b);}
function post(url,body){var meta=D.querySelector('meta[name="csrf-token"]');return fetch(url,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':meta?meta.content:''},body:JSON.stringify(body)});}
function send(id,on,undo){if(!authed()){var g=guestIds().filter(function(x){return x!==id;});if(on)g.unshift(id);lsSet(GL,g.slice(0,200));return;}
if(demo||!C.api){var m=lsGet(LS,{});if(on)m[id]=1;else delete m[id];lsSet(LS,m);return;}
post(on?C.api.add:C.api.remove,on?{id:id}:{ids:[id]}).then(function(r){if(r.status===401){undo();loginBox(id,on);return;}
if(r.status===409)return r.json().then(function(d){undo();toast((d&&d.error&&d.error.message)||'Достигнут предел избранного');});if(!r.ok)throw 0;}).catch(function(){undo();toast('Не получилось сохранить. Проверьте интернет и нажмите ещё раз.');});}
function merge(){var g=guestIds();if(!g.length||!authed())return;if(demo||!C.api){var m=lsGet(LS,{});g.forEach(function(x){m[x]=1;});lsSet(LS,m);lsSet(GL,null);toast('Сохранённое на этом устройстве перенесли в «Избранное»: '+g.length);return;}
post(C.api.merge,{ids:g.map(Number).filter(function(x){return x>0;})}).then(function(r){return r.ok?r.json():null;}).then(function(d){if(!d)return;lsSet(GL,null);if(d.added){count(d.added);toast('Сохранённое на этом устройстве перенесли в «Избранное»: '+d.added,'Открыть',open);}}).catch(function(){});}
function toggle(b){var id=idOf(b),on=!isOn(b),g=!authed();if(g&&!C.guest){loginBox(id,on);return;}
var set=function(v,pulse){paint(b,v,pulse);each(id,function(x){if(x!==b)paint(x,v,false);});};set(on,true);count(on?1:-1);send(id,on,function(){set(!on,false);count(on?-1:1);});try{b.dispatchEvent(new CustomEvent('vs-fav-change',{bubbles:true,detail:{id:id,on:on}}));}catch(e){}
if(g&&on)toast('Сохранено на этом устройстве','Войти, чтобы не потерять',function(){loginBox(null,true,'Сохраним навсегда','Войдите — объявления, сохранённые на этом устройстве, перенесутся в «Избранное» и будут на всех ваших устройствах.',back(''));});else if(on)toast('Добавлено в избранное','Открыть',open);else toast('Убрано из избранного','Вернуть',function(){if(!isOn(b))toggle(b);});}
function open(){if(typeof C.onOpen==='function')return C.onOpen();if(!authed())return headGuest();if(demo)return toast('Демо: откроется Кабинет → «Избранное» ('+C.open+')');location.href=C.open;}
function headGuest(){var n=guestIds().length;loginBox(null,true,'Избранное',(n?'На этом устройстве сохранено: '+n+'. ':'')+'Войдите — избранное будет на всех ваших устройствах, а мы подскажем, если цена снизится.',C.open);}
D.addEventListener('click',function(e){var h=e.target.closest&&e.target.closest('[data-vs-favhead]');if(h&&!authed()){e.preventDefault();headGuest();return;}
var b=e.target.closest&&e.target.closest('.vs-fav');if(!b||b.hasAttribute('data-fav-own')||b.disabled)return;e.preventDefault();e.stopPropagation();if(e.stopImmediatePropagation)e.stopImmediatePropagation();toggle(b);},true);function prep(root){var g=!authed()?guestIds():null,m=demo?lsGet(LS,{}):null;(root.querySelectorAll?root.querySelectorAll('.vs-fav'):[]).forEach(function(b){if(b._vsf)return;b._vsf=1;var on=isOn(b),id=idOf(b);if(!b.hasAttribute('data-fav-own')&&id){if(g&&g.indexOf(id)>-1)on=true;else if(m&&(id in m))on=true;}
paint(b,on,false);});}
var mo=window.MutationObserver&&new MutationObserver(function(rs){rs.forEach(function(r){if(r.type==='attributes'){var b=r.target;if(b.hasAttribute('data-fav-own')&&r.oldValue!==b.getAttribute('aria-pressed'))paint(b,isOn(b),true);return;}
r.addedNodes.forEach(function(n){if(n.nodeType===1){if(n.classList.contains('vs-fav'))prep(n.parentNode||n);else prep(n);if(n.querySelector&&n.querySelector('[data-vs-fav-count]'))count();}});});});function start(){prep(D);count();if(mo)mo.observe(D.body,{childList:true,subtree:true,attributes:true,attributeFilter:['aria-pressed'],attributeOldValue:true});var m=/#fav=([A-Za-z0-9_-]{1,64})$/.exec(location.hash);if(m&&!ss(PEND)&&authed())ss(PEND,{id:m[1],on:true,path:location.pathname});merge();resume();}
if(D.readyState==='loading')D.addEventListener('DOMContentLoaded',start);else start();window.vsFav={toggle:toggle,paint:paint,init:prep,resume:resume,toast:toast,merge:merge,count:function(d){return count(typeof d==='number'?d:undefined);},config:function(o){for(var k in o)if(Object.prototype.hasOwnProperty.call(o,k))C[k]=o[k];return C;}};})();(function(){'use strict';if(window.vsSoon&&window.vsSoon.v>=1.1)return;var D=document,LIM=90,EM=/^сообщим/i;function done(el){return!!el.querySelector('.vs-soon__v')&&!texts(el).length;}
function texts(el){var out=[],w=D.createTreeWalker(el,NodeFilter.SHOW_TEXT,null),n;while((n=w.nextNode())){var p=n.parentNode;if(p&&p.closest&&p.closest('svg,script,style,textarea,.vs-sr,.vs-soon__v'))continue;if(n.nodeValue&&n.nodeValue.trim())out.push(n);}
return out;}
function paint(el){if(!el||el.nodeType!==1||done(el))return;var full=(el.textContent||'').replace(/\s+/g,' ').trim();if(!full)return;var wave=full.length<=LIM,i=0;texts(el).forEach(function(t){var s=t.nodeValue,vis=D.createElement('span'),sr=D.createElement('span'),fr=D.createDocumentFragment();vis.className='vs-soon__v';vis.setAttribute('aria-hidden','true');sr.className='vs-sr';sr.textContent=s;s.split(/(\s+)/).forEach(function(wd){if(!wd)return;if(/^\s+$/.test(wd)){vis.appendChild(D.createTextNode(wd));return;}
var ws=D.createElement('span');ws.className='vs-soon__w'+(EM.test(wd)?' vs-soon__em':'');if(wave)Array.from(wd).forEach(function(ch){var l=D.createElement('span');l.className='vs-soon__l';l.textContent=ch;l.style.setProperty('--i',String(i++));ws.appendChild(l);});else ws.textContent=wd;vis.appendChild(ws);});fr.appendChild(sr);fr.appendChild(vis);t.parentNode.replaceChild(fr,t);});}
var STORE='.vsl-store,.vs-stores>li,.vsl-app__st',dlg=null,back=null;function liveLink(el){var a=el.closest('a[href]');if(!a)return false;var h=a.getAttribute('href')||'';return h!==''&&h!=='#'&&h.indexOf('javascript:')!==0;}
function isGate(el){return!!el&&!el.closest('[data-apps-live]')&&!liveLink(el);}
function prepStores(root){if(!root.querySelectorAll)return;Array.prototype.forEach.call(root.querySelectorAll(STORE),function(el){if(el.getAttribute('data-vs-soon-store')||!isGate(el))return;el.setAttribute('data-vs-soon-store','1');el.classList.add('vs-soon-store');if(!el.closest('a,button')){el.setAttribute('role','button');el.setAttribute('tabindex','0');el.setAttribute('aria-haspopup','dialog');}});}
function csrf(){var m=D.querySelector('meta[name="csrf-token"]');return(m&&m.content)||window.VS_CSRF||'';}
function backUrl(){var b=location.pathname+location.search;return b.length<=300&&/^\/(?!\/)[A-Za-z0-9\/_\-.?=&%]*$/.test(b)?b:'/account/';}
function mk(tag,cls,txt){var e=D.createElement(tag);if(cls)e.className=cls;if(txt)e.textContent=txt;return e;}
function close(){if(!dlg)return;if(dlg.parentNode)dlg.parentNode.removeChild(dlg);dlg=null;D.removeEventListener('keydown',onKey,true);if(back&&back.focus)back.focus();}
function onKey(e){if(!dlg)return;if(e.key==='Escape'){e.preventDefault();close();return;}
if(e.key==='Tab'){var f=dlg.querySelectorAll('button:not([disabled]):not([hidden])');if(!f.length)return;var a=f[0],z=f[f.length-1];if(e.shiftKey&&D.activeElement===a){e.preventDefault();z.focus();}else if(!e.shiftKey&&D.activeElement===z){e.preventDefault();a.focus();}}}
function open(store){close();back=D.activeElement;var name=store&&store!==D.body?(store.textContent||'').replace(/\s+/g,' ').trim().slice(0,40):'';dlg=mk('div','vs-sd');dlg.setAttribute('role','dialog');dlg.setAttribute('aria-modal','true');dlg.setAttribute('aria-labelledby','vsSdT');var c=mk('div','vs-sd__c'),t=mk('b','vs-sd__t vs-soon','Приложение ВикСейл готовится — сообщим!');t.id='vsSdT';var x=mk('p','vs-sd__x','Как только приложение появится'+(name?' в '+name:' в магазинах')+', пришлём одно уведомление в кабинет и на почту.');var bs=mk('div','vs-sd__b'),ok=mk('button','vs-sd__ok','Сообщить мне'),no=mk('button','vs-sd__no','Закрыть');ok.type='button';no.type='button';bs.appendChild(ok);bs.appendChild(no);c.appendChild(t);c.appendChild(x);c.appendChild(bs);dlg.appendChild(c);dlg.addEventListener('click',function(e){if(e.target===dlg)close();});no.addEventListener('click',close);ok.addEventListener('click',function(){ok.disabled=true;var fin=function(){x.textContent='Готово: сообщим, как только приложение появится. Это будет одно уведомление.';x.classList.add('is-ok');ok.hidden=true;no.textContent='Хорошо';no.focus();var sw=D.querySelector('[data-vsl-app-notify]');if(sw)sw.checked=true;};if(location.protocol==='file:'){setTimeout(fin,150);return;}
fetch('/api/v7/lk/app-notify',{method:'POST',credentials:'same-origin',headers:{'Accept':'application/json','Content-Type':'application/json','X-CSRF-Token':csrf()},body:JSON.stringify({on:true})}).then(function(r){if(r.status===401){location.href='/login?back='+encodeURIComponent(backUrl());return;}
if(!r.ok)throw new Error(String(r.status));fin();}).catch(function(){ok.disabled=false;x.textContent='Не получилось сохранить. Проверьте интернет и попробуйте ещё раз.';});});D.body.appendChild(dlg);paint(t);D.addEventListener('keydown',onKey,true);ok.focus();}
function hit(e){var s=e.target&&e.target.closest?e.target.closest('[data-vs-soon-store]'):null;if(!s||!isGate(s))return;if(e.type==='keydown'&&e.key!=='Enter'&&e.key!==' ')return;e.preventDefault();open(s);}
function scan(root){root=root||D;prepStores(root);if(root.nodeType===1&&root.classList.contains('vs-soon'))paint(root);if(root.querySelectorAll)Array.prototype.forEach.call(root.querySelectorAll('.vs-soon'),paint);}
var q=false;function later(){if(q)return;q=true;(window.requestAnimationFrame||setTimeout)(function(){q=false;scan(D);});}
function start(){scan(D);D.addEventListener('click',hit);D.addEventListener('keydown',function(e){if(e.target&&e.target.getAttribute&&e.target.getAttribute('data-vs-soon-store'))hit(e);});if(window.MutationObserver)new MutationObserver(function(ms){for(var k=0;k<ms.length;k++){var m=ms[k],t=m.target;if(m.addedNodes.length&&!(t.closest&&t.closest('.vs-soon__v,.vs-sr,.vs-sd'))){later();return;}}}).observe(D.body||D.documentElement,{childList:true,subtree:true});}
window.vsSoon={v:1.1,scan:scan,paint:paint,open:function(el){open(el||D.body);}};if(D.readyState==='loading')D.addEventListener('DOMContentLoaded',start);else start();})();(function(){'use strict';var W=window,D=document,H=D.documentElement;if(W.vsEmbed)return;var q=null,inFrame=false;try{q=new URLSearchParams(W.location.search);}catch(e){q=null;}
try{inFrame=W.parent!==W;}catch(e){inFrame=true;}
if(!q||q.get('embed')!=='1'||!inFrame){W.vsEmbed={on:false};return;}
var th=q.get('theme');th=th==='light'||th==='dark'?th:null;H.classList.add('vs-embed');var st=D.createElement('style');st.setAttribute('data-vs-embed','');var BAR='[data-vs-demo-bar],#demoTheme,#dmTheme,#dTheme,button.demo-theme';st.textContent=BAR.split(',').map(function(x){return'html.vs-embed '+x;}).join(',')+'{display:none!important}html.vs-embed body{margin:0!important}';var csp=D.querySelector('meta[http-equiv="Content-Security-Policy"]'),cc=csp?csp.getAttribute('content')||'':'';if(!/style-src[^;]*'self'/.test(cc)||/style-src[^;]*'unsafe-inline'/.test(cc))(D.head||H).appendChild(st);function apply(){if(!H.classList.contains('vs-embed'))H.classList.add('vs-embed');if(!th)return;if(H.getAttribute('data-theme')!==th)H.setAttribute('data-theme',th);if(th==='dark'&&H.classList.contains('pre-light'))H.classList.remove('pre-light');var b=D.body;if(b&&b.classList.contains('light-theme')!==(th==='light'))b.classList.toggle('light-theme',th==='light');}
function hide(){var l=D.querySelectorAll(BAR);for(var i=0;i<l.length;i++)l[i].style.setProperty('display','none','important');}
var tabDone=false;function openTab(){var t=q.get('tab');if(tabDone||!t||!/^[a-z0-9_-]{1,32}$/i.test(t))return;var b=D.querySelector('[role=tab][data-tab="'+t+'"],[data-tab="'+t+'"]');if(b){tabDone=true;b.click();}}
function pad(){var b=D.body;if(!b)return;var cs=getComputedStyle(b);if((parseFloat(cs.paddingLeft)||0)>12){b.style.paddingLeft='12px';b.style.paddingRight='12px';}
if((parseFloat(cs.paddingTop)||0)>12)b.style.paddingTop='12px';}
var mo=W.MutationObserver?new MutationObserver(apply):null;function watchBody(){apply();if(mo&&D.body)mo.observe(D.body,{attributes:true,attributeFilter:['class']});}
if(mo)mo.observe(H,{attributes:true,attributeFilter:['data-theme','class']});apply();if(D.body)watchBody();else if(W.MutationObserver){var mb=new MutationObserver(function(){if(D.body){mb.disconnect();watchBody();}});mb.observe(H,{childList:true});}
D.addEventListener('DOMContentLoaded',function(){apply();hide();pad();});W.addEventListener('load',function(){apply();hide();openTab();setTimeout(openTab,400);setTimeout(openTab,1200);});W.addEventListener('message',function(e){if(e.source!==W.parent)return;var file=W.location.protocol==='file:';if(file?e.origin!=='null':e.origin!==W.location.origin)return;var d=e.data;if(!d||typeof d!=='object')return;var v=d.vsTheme;if(v!=='light'&&v!=='dark')return;if(v!==th){th=v;H.removeAttribute('data-vs-tone');}
apply();});W.vsEmbed={on:true,theme:function(){return th;}};})();(function(){'use strict';if(window.vsUi&&window.vsUi.v>=1)return;var D=document,H=D.documentElement;var RM=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;function rgb(s){var m=/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/.exec(s||'');return m&&(m[4]===undefined||+m[4]>0.5)?[+m[1],+m[2],+m[3]]:null;}
function lum(c){return(0.2126*c[0]+0.7152*c[1]+0.0722*c[2])/255;}
function tone(){H.removeAttribute('data-vs-tone');var c=rgb(getComputedStyle(D.body||H).backgroundColor)||rgb(getComputedStyle(H).backgroundColor);var t=c?(lum(c)>0.5?'light':'dark'):(/light/.test((D.body&&D.body.className)+' '+H.className+' '+H.getAttribute('data-theme'))?'light':'dark');if(H.getAttribute('data-vs-tone')!==t)H.setAttribute('data-vs-tone',t);}
var TAB_SEL='.vsl-seg,[role=tablist],.vs-tabs__list,[class*="tabs"],[class*="Tabs"],[class*="chips"],[class*="-seg"],[class*="__seg"],[class*="filters"],[class*="pills"],[class*="shelf"]';var ITEM=/^(BUTTON|A|LABEL)$/;function isItem(c){return ITEM.test(c.tagName)||c.getAttribute('role')==='tab'||/(^|[\s_-])(tab|chip|seg|pill|filter)/i.test(c.className&&c.className.baseVal===undefined?c.className:'');}
function isStrip(el){if(el.closest('.vs-tabs__ar')||el.classList.contains('vs-tabs')||el.hasAttribute('data-vs-tabs-no'))return false;var k=el.children,n=0,it=0;for(var i=0;i<k.length;i++){var c=k[i];if(c.tagName==='SCRIPT'||c.tagName==='TEMPLATE'||c.hidden)continue;n++;if(isItem(c)&&c.offsetHeight<170)it++;}
return n>=2&&it>=Math.max(2,Math.ceil(n*0.7));}
function overflowing(el){if(el.scrollWidth>el.clientWidth+1)return true;var k=el.children;for(var i=0;i<k.length;i++){var c=k[i];if(c.offsetWidth&&c.scrollWidth>c.clientWidth+1&&getComputedStyle(c).overflow!=='visible')return true;}
return false;}
var AR={l:'M15 18l-6-6 6-6',r:'M9 6l6 6-6 6'};function arrow(side){var b=D.createElement('button');b.type='button';b.className='vs-tabs__ar vs-tabs__ar--'+side;b.tabIndex=-1;b.setAttribute('aria-label',side==='l'?'Предыдущие вкладки':'Следующие вкладки');var NS='http://www.w3.org/2000/svg',s=D.createElementNS(NS,'svg'),p=D.createElementNS(NS,'path');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');p.setAttribute('d',AR[side]);s.appendChild(p);b.appendChild(s);return b;}
function activeOf(list){var q='[aria-selected=true],[aria-current]:not([aria-current=false]),.is-active,.active,.is-on,.on,.is-cur,.cur,.sel,.selected,[aria-pressed=true],input:checked+label';try{return list.querySelector(q+',label:has(input:checked)');}catch(e){return list.querySelector(q);}}
function reveal(list,smooth){var a=activeOf(list);if(!a||a.parentNode!==list&&!list.contains(a))return;var lr=list.getBoundingClientRect(),ar=a.getBoundingClientRect(),pad=40,dx=0;if(ar.left<lr.left+pad)dx=ar.left-lr.left-pad;else if(ar.right>lr.right-pad)dx=ar.right-lr.right+pad;if(Math.abs(dx)>1){if(list.scrollBy)list.scrollBy({left:dx,behavior:smooth&&!RM?'smooth':'auto'});else list.scrollLeft+=dx;}}
function upd(w,list){var max=list.scrollWidth-list.clientWidth;w.classList.toggle('is-l',list.scrollLeft>2);w.classList.toggle('is-r',max>2&&list.scrollLeft<max-2);}
function tabs(list){if(!list||list.__vsTabs)return;list.__vsTabs=1;var w=list.parentNode&&list.parentNode.classList&&list.parentNode.classList.contains('vs-tabs')?list.parentNode:null;var cs=getComputedStyle(list);if(!w){w=D.createElement('div');w.className='vs-tabs';w.style.margin=cs.marginTop+' '+cs.marginRight+' '+cs.marginBottom+' '+cs.marginLeft;if(cs.gridArea&&cs.gridArea!=='auto / auto / auto / auto'&&cs.gridArea!=='auto')w.style.gridArea=cs.gridArea;if(cs.flexGrow!=='0')w.style.flex=cs.flex;if(cs.position==='sticky'){w.style.position='sticky';w.style.top=cs.top;w.style.zIndex=cs.zIndex==='auto'?'3':cs.zIndex;}
list.parentNode.insertBefore(w,list);w.appendChild(list);list.style.margin='0';}
if(!list.classList.contains('vs-tabs__list'))list.classList.add('vs-tabs__scroll');if(/grid/.test(cs.display))list.classList.add('vs-tabs__scroll--grid');w.insertBefore(arrow('l'),list);w.appendChild(arrow('r'));var step=function(dir){var d=Math.max(120,list.clientWidth*0.7)*dir;if(list.scrollBy)list.scrollBy({left:d,behavior:RM?'auto':'smooth'});else list.scrollLeft+=d;};w.querySelector('.vs-tabs__ar--l').addEventListener('click',function(){step(-1);});w.querySelector('.vs-tabs__ar--r').addEventListener('click',function(){step(1);});var raf=0,u=function(){if(!raf)raf=requestAnimationFrame(function(){raf=0;upd(w,list);});};list.addEventListener('scroll',u,{passive:true});list.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('button,a,label,[role=tab]');if(t&&list.contains(t))setTimeout(function(){reveal(list,true);},30);});list.addEventListener('focusin',function(){reveal(list,true);});if(window.ResizeObserver)new ResizeObserver(u).observe(list);if(window.MutationObserver)new MutationObserver(function(){u();reveal(list,true);}).observe(list,{subtree:true,attributes:true,attributeFilter:['aria-selected','class','aria-current','aria-pressed']});upd(w,list);reveal(list,false);upd(w,list);}
function scanTabs(root){var els=(root.querySelectorAll?root:D).querySelectorAll(TAB_SEL);for(var i=0;i<els.length;i++){var el=els[i];if(el.__vsTabs||!el.offsetParent&&getComputedStyle(el).position!=='fixed')continue;if(el.classList.contains('vs-tabs__list')||el.classList.contains('vsl-seg')){tabs(el);continue;}
if(!isStrip(el))continue;var cs=getComputedStyle(el);if(/flex/.test(cs.display)&&cs.flexDirection.indexOf('column')===0)continue;var scroller=/auto|scroll|hidden|clip/.test(cs.overflowX);if(overflowing(el)||(scroller&&cs.flexWrap!=='wrap'))tabs(el);}}
var DICT=[
['broken',/^(сломан[оаы]?|не работает|авария|сбой|упал[оа]?|недоступ[ен]+[оа]?)$/],['bad',/^(истекл[оаи]?|истёк|просрочен[оаы]?|отклонен[оаы]?|отклонён|заблокирован[оаы]?|блокировк[аи]|ошибк[аи]|ошибка оплаты|не оплачен[оаы]?|не прошл[оа]|отменен[оаы]?|отменён|отказ(ано)?|удален[оаы]?|удалён|бан|забанен|спор|возврат отклонён|не доставлен[оа]?|просрочка)$/],['wait',/^(на модерации|модерация|ожида(ет|ют|ние)( оплаты| ответа| подтверждения| проверки| банк[а]?| доставки| отправки)?|на проверке|проверка|в обработке|обрабатывается|в работе|в пути|готовится к отправке|ждёт( оплаты| ответа| проверки| банк[а]?)?|ждём( банк[а]?| ответа)?|запланирован[оаы]?|по расписанию|частично|на согласовании|рассматривается|в очереди|требует внимания|скоро истечёт|истекает)$/],['off',/^(выключен[оаы]?|выкл\.?|отключен[оаы]?|отключён|черновик|черновики|в архиве|архив|архивирован[оаы]?|приостановлен[оаы]?|на паузе|пауза|скрыт[оаы]?|снят[оаы]? с публикации|снят[оаы]?|неактивн[оаы]?[ея]?|не активн[оаы]?|закрыт[оаы]?|завершен[оаы]?|завершён|продан[оаы]?|не начат[оаы]?|ключ не задан|не подключен[оаы]?|не подключён)$/],['ok',/^(актив(но|на|ен|ные|ный|ное)|работает|работают|опубликован[оаы]?|включен[оаы]?|включён|вкл\.?|онлайн|в сети|оплачен[оаы]?|оплата прошла|доставлен[оаы]?|получен[оаы]?|выполнен[оаы]?|подтвержден[оаы]?|подтверждён|проверен[оаы]?|одобрен[оаы]?|принят[оаы]?|готово|готов|подключен[оаы]?|подключён|в продаже|идёт|запущен[оаы]?|успешно|зачислен[оаы]?|вручен[оаы]?|норма|ок|ok)$/]
];var ST_SEL='.vsl-st,.vs-status,[class*="status"],[class*="Status"],[class*="badge"],[class*="state"],[class*="pill"],[class*="chip"],[class*="tag"],[class*="-st "],[class$="-st"],[class*="__st"],[class*="-st--"],[class*="lbl"]';function norm(t){return t.replace(/[ \s]+/g,' ').replace(/^[\s●•·✓✔✕✖×!—–-]+|[\s.!…:]+$/g,'').trim().toLowerCase().replace(/ё/g,'ё');}
function toneOf(text){var t=norm(text);if(!t||t.length>32)return'';for(var i=0;i<DICT.length;i++)if(DICT[i][1].test(t))return DICT[i][0];return'';}
var TONES=['ok','wait','off','bad','broken'];function status(el,t){if(!t)return;var c=el.classList;for(var i=0;i<TONES.length;i++)if(TONES[i]!==t&&c.contains('vs-status--'+TONES[i]))c.remove('vs-status--'+TONES[i]);if(!c.contains('vs-status'))c.add('vs-status');if(!c.contains('vs-status--'+t))c.add('vs-status--'+t);}
function scanStatus(root){var els=(root.querySelectorAll?root:D).querySelectorAll(ST_SEL);for(var i=0;i<els.length;i++){var el=els[i];if(el.getAttribute('data-vs-status')==='no'||el.classList.contains('vs-soon'))continue;if(/\bvs-status--/.test(el.className)&&!el.__vsSt)continue;if(/^(BUTTON|A|LABEL|INPUT|SELECT|OPTION|TEXTAREA|SVG|BODY|HTML|MAIN|SECTION|TABLE|TR|UL|OL|FORM)$/i.test(el.tagName))continue;if(el.closest('button,a,label,[role=tab],[role=tablist],.vs-tabs,select,[contenteditable=true]'))continue;if(el.querySelector('div,p,table,ul,ol,button,input,select,img'))continue;var t=toneOf(el.textContent||'');if(t){status(el,t);el.__vsSt=1;}
else if(el.__vsSt){for(var j=0;j<TONES.length;j++)if(el.classList.contains('vs-status--'+TONES[j]))el.classList.remove('vs-status--'+TONES[j]);el.classList.remove('vs-status');el.__vsSt=0;}}}
function scan(root){root=root||D;try{tone();scanTabs(root);scanStatus(root);}catch(e){}}
var tmr=0;function later(){if(!tmr)tmr=setTimeout(function(){tmr=0;scan(D);},120);}
function start(){scan(D);if(window.MutationObserver){new MutationObserver(function(ms){for(var i=0;i<ms.length;i++){var m=ms[i];if(m.type==='attributes'||m.addedNodes.length||m.type==='characterData'){later();return;}}}).observe(D.body,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['hidden','open','aria-hidden','aria-expanded']});new MutationObserver(later).observe(H,{attributes:true,attributeFilter:['class','data-theme','style']});new MutationObserver(later).observe(D.body,{attributes:true,attributeFilter:['class','data-theme','style']});}
var rt=0;window.addEventListener('resize',function(){clearTimeout(rt);rt=setTimeout(function(){scan(D);},150);},{passive:true});if(window.matchMedia){var mq=matchMedia('(prefers-color-scheme: light)');if(mq.addEventListener)mq.addEventListener('change',later);}}
window.vsUi={v:1,scan:scan,tabs:tabs,status:status,toneOf:toneOf};if(D.readyState==='loading')D.addEventListener('DOMContentLoaded',start);else start();})();
/* ВикСейл · vs-place v1.0 · общий слой всплывающих окон (vsUi.place); исходник — vs-ui.js */
(function () {
'use strict';
var U = window.vsUi = window.vsUi || {};
if (U.place) return;
var D = document, L = [], raf = 0, M = 8;
function find(pop) { for (var i = 0; i < L.length; i++) if (L[i].pop === pop) return L[i]; return null; }
function setXY(el, x, y) {   // fixed внутри предка с transform/filter считается от предка — поправка на сдвиг
css(el, 'left', x + 'px'); css(el, 'top', y + 'px');
var r = el.getBoundingClientRect(), dx = r.left - x, dy = r.top - y;
if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5) { css(el, 'left', (x - dx) + 'px'); css(el, 'top', (y - dy) + 'px'); }
}
var KEEP = ['position', 'left', 'top', 'right', 'bottom', 'width', 'max-height', 'margin', 'transform', 'z-index', 'overflow-y', 'overscroll-behavior',
'border-radius', 'min-width', 'max-width', 'box-shadow', 'padding-bottom'];
function css(el, k, v) { el.style.setProperty(k, v, 'important'); }
function shown(el) {
if (!el.isConnected || el.hidden) return false;
var cs = getComputedStyle(el); return cs.display !== 'none' && cs.visibility !== 'hidden';
}
function close(it) {
var o = it.o, a = it.a; unplace(it.pop);
if (o.watch) return;   // меню пакета закрывает сам пакет
if (typeof o.close === 'function') o.close(); else { it.pop.hidden = true; if (a && a.hasAttribute('aria-expanded')) a.setAttribute('aria-expanded', 'false'); }
}
function put(it) {
var pop = it.pop, a = it.a, o = it.o, W = D.documentElement.clientWidth || innerWidth, H = innerHeight, G = o.gap == null ? 6 : o.gap;
if (!shown(pop) || !a.isConnected) { unplace(pop); return; }
var r = a.getBoundingClientRect();
if (r.bottom < 0 || r.top > H || (!r.width && !r.height)) { close(it); return; }
var sheet = o.sheet !== false && W <= 600;
pop.classList.add('vs-pop-fixed'); pop.classList.toggle('vs-pop-sheet', sheet);
css(pop, 'position', 'fixed'); css(pop, 'right', 'auto'); css(pop, 'bottom', 'auto'); css(pop, 'margin', '0'); css(pop, 'transform', 'none');
css(pop, 'z-index', '1200'); css(pop, 'overscroll-behavior', 'contain');
pop.style.removeProperty('max-height'); pop.style.removeProperty('width'); pop.style.removeProperty('overflow-y');
if (sheet) {
if (!it.bd) {
it.bd = D.createElement('div'); it.bd.className = 'vs-pop-bd'; it.bd.setAttribute('aria-hidden', 'true');
css(it.bd, 'position', 'fixed'); css(it.bd, 'z-index', '1199'); css(it.bd, 'margin', '0'); css(it.bd, 'background', 'rgba(8,8,20,.5)');
it.bd.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); close(it); });
pop.parentNode.insertBefore(it.bd, pop.nextSibling);
}
it.bd.style.width = W + 'px'; it.bd.style.height = H + 'px'; setXY(it.bd, 0, 0);
css(pop, 'width', W + 'px'); css(pop, 'min-width', '0'); css(pop, 'max-width', 'none'); css(pop, 'max-height', Math.round(H * 0.8) + 'px');
css(pop, 'overflow-y', 'auto'); css(pop, 'border-radius', '16px 16px 0 0'); css(pop, 'box-shadow', '0 -10px 30px rgba(0,0,0,.35)');
css(pop, 'padding-bottom', 'calc(10px + env(safe-area-inset-bottom, 0px))');
setXY(pop, 0, H - pop.offsetHeight); return;
}
if (it.bd) { it.bd.remove(); it.bd = null; ['min-width', 'max-width', 'border-radius', 'box-shadow', 'padding-bottom'].forEach(function (k) { pop.style.removeProperty(k); }); }
if (pop.offsetWidth > W - 2 * M) css(pop, 'width', (W - 2 * M) + 'px');
var w = pop.offsetWidth, h = pop.offsetHeight, x, y;
var endX = r.right - w, startX = r.left;
if (o.align === 'start') x = startX + w <= W - M ? startX : (endX >= M ? endX : W - M - w);
else x = endX >= M ? endX : (startX + w <= W - M ? startX : W - M - w);
x = Math.max(M, Math.min(x, W - M - w));
var below = H - r.bottom - G - M, above = r.top - G - M, down;
if (o.up) down = !(h <= above) && (h <= below || below > above); else down = h <= below || !(h <= above) && below >= above;
var room = down ? below : above;
if (h > room) { css(pop, 'max-height', Math.max(room, 96) + 'px'); css(pop, 'overflow-y', 'auto'); h = pop.offsetHeight; }
y = down ? r.bottom + G : r.top - G - h;
y = Math.max(M, Math.min(y, H - M - h));
setXY(pop, x, y);
var fr = pop.getBoundingClientRect();   // контрольный замер: что-то в окне выросло после расчёта — сдвигаем внутрь экрана
if (fr.bottom > H - M + 1 || fr.top < M - 1 || fr.right > W - M + 1 || fr.left < M - 1)
setXY(pop, x - Math.max(0, fr.right - (W - M)) + Math.max(0, M - fr.left), y - Math.max(0, fr.bottom - (H - M)) + Math.max(0, M - fr.top));
}
function place(pop, anchor, o) {
if (!pop || !anchor) return null;
var it = find(pop);
if (it) { it.a = anchor; it.o = o || {}; } else { it = { pop: pop, a: anchor, o: o || {}, bd: null }; L.push(it); }
put(it); return it;
}
function unplace(pop) {
var it = find(pop); if (!it) return;
L.splice(L.indexOf(it), 1); if (it.bd) it.bd.remove();
pop.classList.remove('vs-pop-fixed', 'vs-pop-sheet');
KEEP.forEach(function (k) { pop.style.removeProperty(k); });
}
function all() { raf = 0; L.slice().forEach(put); }
function later() { if (L.length && !raf) raf = requestAnimationFrame(all); }
window.addEventListener('scroll', later, { passive: true, capture: true });
window.addEventListener('resize', later, { passive: true });
D.addEventListener('keydown', function (e) {
if (e.key !== 'Escape') return;
for (var i = L.length - 1; i >= 0; i--) if (!L[i].o.watch) { var it = L[i]; close(it); if (it.a && it.a.focus) it.a.focus(); return; }
});
D.addEventListener('click', function (e) {   // клик мимо открытого окна — закрыть (кнопка и само окно не считаются)
if (!L.length) return;
L.slice().forEach(function (it) { if (!it.pop.contains(e.target) && !it.a.contains(e.target) && it.o.auto) close(it); });
}, true);
function clipped(el) {
var r = el.getBoundingClientRect(), W = D.documentElement.clientWidth || innerWidth, H = innerHeight;
if (r.left < -1 || r.right > W + 1 || r.top < -1 || r.bottom > H + 1) return true;
var pos = getComputedStyle(el).position;
if (pos === 'fixed') return false;
var cb = el.offsetParent;
for (var x = el.parentElement; x && x !== D.body && x !== D.documentElement; x = x.parentElement) {
if (pos === 'absolute' && cb && !x.contains(cb)) continue;
var cs = getComputedStyle(x); if (cs.overflowX === 'visible' && cs.overflowY === 'visible') continue;
var a = x.getBoundingClientRect();
var l = a.left + x.clientLeft, t = a.top + x.clientTop, rr = l + x.clientWidth, b = t + x.clientHeight;
if ((cs.overflowX !== 'visible' && (r.left < l - 2 || r.right > rr + 2)) || (cs.overflowY !== 'visible' && (r.top < t - 2 || r.bottom > b + 2))) return true;
}
return false;
}
function popOf(btn) {
var id = btn.getAttribute('aria-controls'), p = id ? D.getElementById(id) : null;
if (!p) { p = btn.nextElementSibling; if (p && !/menu|pop|drop|list|sheet|dialog|tooltip|panel/i.test((p.className && p.className.baseVal == null ? p.className : '') + ' ' + (p.getAttribute('role') || ''))) p = null; }
return p && p !== btn && !p.contains(btn) ? p : null;
}
function guard() {
L.slice().forEach(function (it) { if (!shown(it.pop) || (it.o.watch && it.a.getAttribute('aria-expanded') !== 'true')) unplace(it.pop); });
var bs = D.querySelectorAll('[aria-expanded="true"]');
for (var i = 0; i < bs.length; i++) {
var p = popOf(bs[i]); if (!p || !shown(p)) continue;
var it = find(p); if (it) { put(it); continue; }
if (getComputedStyle(p).position !== 'absolute') continue;   // fixed-окна (подсказки ядра и т. п.) ставят себя сами
if (clipped(p)) place(p, bs[i], { sheet: false, watch: true });
}
}
D.addEventListener('click', function () { setTimeout(function () { requestAnimationFrame(guard); }, 0); }, false);
D.addEventListener('keyup', function (e) { if (e.key === 'Enter' || e.key === ' ' || e.key === 'Escape') setTimeout(guard, 0); }, false);
var NOTE = '#vsCityGeo,[data-vs-bottom-note]', MOD = '[aria-modal="true"],dialog[open],.vs-pop-sheet,.vs-pop-bd,[role="dialog"],[role="alertdialog"],[class*="dlg"],[class*="modal"],[class*="sheet"],[class*="ovl"],[class*="overlay"],[class*="backdrop"],[class*="-win"]';
var nt = 0;
function bigModal(notes) {
var ms = D.querySelectorAll(MOD), A = innerWidth * innerHeight;
for (var i = 0; i < ms.length; i++) {
var m = ms[i]; if (notes.some(function (n) { return n === m || n.contains(m) || m.contains(n); })) continue;
if (!shown(m)) continue;
var cs = getComputedStyle(m); if (cs.position !== 'fixed' && cs.position !== 'absolute' && m.tagName !== 'DIALOG') continue;
if (+cs.opacity < 0.05) continue;
var r = m.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
if (m.getAttribute('aria-modal') === 'true' || m.tagName === 'DIALOG' || r.width * r.height >= A * 0.25) return true;
}
return false;
}
function lift(n) {   // подъём — через transform: он не сдвигает вёрстку и не даёт CLS
var cur = +(n.getAttribute('data-vs-note-dy') || 0), r = n.getBoundingClientRect(); if (!r.height) return;
var nt0 = r.top + cur, nb0 = r.bottom + cur;   // место плашки без подъёма
var top = Infinity, xs = [0.08, 0.3, 0.5, 0.7, 0.92], ys = [0.25, 0.75];
xs.forEach(function (fx) { ys.forEach(function (fy) {
var x = r.left + r.width * fx, y = nt0 + r.height * fy; if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return;
(D.elementsFromPoint ? D.elementsFromPoint(x, y) : []).forEach(function (e) {
if (n.contains(e) || e === D.body || e === D.documentElement) return;
for (var z = e; z && z !== D.body; z = z.parentElement) {
var p = getComputedStyle(z).position;
if (p === 'fixed' || p === 'sticky') { if (e.closest('button,a,input,select,textarea,[role="button"]') || z.querySelector('button,a')) top = Math.min(top, z.getBoundingClientRect().top); break; }
}
});
}); });
var dy = top < Infinity && top < nb0 ? Math.round(nb0 - top + 8) : 0;
if (dy !== cur) { n.setAttribute('data-vs-note-dy', String(dy)); if (dy) css(n, 'transform', 'translateY(-' + dy + 'px)'); else n.style.removeProperty('transform'); }
}
function hold(n) { if (n.hasAttribute('data-vs-note-seen')) return; n.setAttribute('data-vs-note-seen', '0'); css(n, 'visibility', 'hidden'); n.setAttribute('aria-hidden', 'true'); later2(n, 0, ''); }
function later2(n, k, prev) {
setTimeout(function () {
if (!n.isConnected) return;
var r = n.getBoundingClientRect(), key = [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)].join();
if (key !== prev && k < 16) { later2(n, k + 1, key); return; }
n.setAttribute('data-vs-note-seen', '1'); notes();
}, k ? 120 : 60);
}
function notes() {
nt = 0; var ns = [].slice.call(D.querySelectorAll(NOTE)); if (!ns.length) return;
var hide = bigModal(ns);
ns.forEach(function (n) {
if (!n.hasAttribute('data-vs-note-seen')) { hold(n); return; }
if (n.getAttribute('data-vs-note-seen') !== '1') return;
css(n, 'z-index', '1000');   // ниже окон, меню и шторок (они 1100–1200)
if (!hide && shown(n)) lift(n);
if (hide) { css(n, 'visibility', 'hidden'); n.setAttribute('aria-hidden', 'true'); }
else { n.style.removeProperty('visibility'); n.removeAttribute('aria-hidden'); }
});
}
var FAB = '.vmd-pill,.vs38-botbtn,[data-vs-fab]', ft = 0;
function fabOn(f) { if (!shown(f)) return false; var cs = getComputedStyle(f); return cs.position === 'fixed' && +cs.opacity > 0.3 && cs.pointerEvents !== 'none'; }
function fabs() {
ft = 0;
var fs = [].slice.call(D.querySelectorAll(FAB)), placed = [];
fs.sort(function (a, b) { return (a.matches('.vmd-pill') ? 0 : 1) - (b.matches('.vmd-pill') ? 0 : 1); });
fs.forEach(function (f) {
var cur = +(f.getAttribute('data-vs-fab-dy') || 0);
if (!fabOn(f)) { if (cur) { f.removeAttribute('data-vs-fab-dy'); f.style.removeProperty('translate'); } return; }
var q = f.getBoundingClientRect(), r = { l: q.left, r: q.right, t: q.top + cur, b: q.bottom + cur }, dy = 0;
for (var k = 0; k < 6; k++) {
var hit = null;
placed.forEach(function (p) { if (r.l < p.r - 2 && r.r > p.l + 2 && r.t - dy < p.b - 2 && r.b - dy > p.t + 2) hit = p; });
if (!hit) break; dy = Math.round(r.b - hit.t + 8);
}
placed.push({ l: r.l, r: r.r, t: r.t - dy, b: r.b - dy });
if (dy !== cur) { if (dy) { f.setAttribute('data-vs-fab-dy', String(dy)); css(f, 'translate', '0 -' + dy + 'px'); } else { f.removeAttribute('data-vs-fab-dy'); f.style.removeProperty('translate'); } }
});
}
function fabsLater() { if (!ft && D.querySelector(FAB)) ft = setTimeout(function () { requestAnimationFrame(fabs); }, 120); }
function notesLater() { if (!nt) nt = setTimeout(function () { requestAnimationFrame(notes); }, 60); }
function notesStart() {
if (!D.body || !window.MutationObserver) return;
new MutationObserver(function (ms) {
fabsLater();
var ns = D.querySelectorAll(NOTE); if (!ns.length) return;
for (var q = 0; q < ns.length; q++) hold(ns[q]);   // новая плашка — сразу невидима, до первой отрисовки
for (var i = 0; i < ms.length; i++) { var t = ms[i].target, own = false;   // свои правки плашки не считаем — иначе цикл
for (var k = 0; k < ns.length; k++) if (ns[k] === t || ns[k].contains(t)) { own = true; break; }
if (!own) { notesLater(); return; } }
})
.observe(D.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'hidden', 'open', 'style', 'aria-modal', 'aria-expanded'] });
window.addEventListener('resize', function () { notesLater(); fabsLater(); }, { passive: true });
window.addEventListener('transitionend', fabsLater, true);
window.addEventListener('scroll', function () { if (D.querySelector(NOTE)) notesLater(); fabsLater(); }, { passive: true });
notesLater(); fabsLater();
}
if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', notesStart); else notesStart();
U.place = place; U.unplace = unplace; U.placeAll = all; U.notes = notes; U.fabs = fabs;
})();