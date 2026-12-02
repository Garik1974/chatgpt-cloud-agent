(function(){
'use strict';
if(window.vsAcct)return;
var D=document,login=null,box=null;
var MENU=[['Кабинет','/account/'],['Сообщения','/messages/'],['Избранное','/account/favorites/']];
function el(t,c,x){var e=D.createElement(t);if(c)e.className=c;if(x)e.textContent=x;return e;}
function csrf(){var m=D.querySelector('meta[name="csrf-token"]');return(m&&m.content)||window.VS_CSRF||'';}
function build(name){
var w=el('div','acct'),b=el('button','acct__btn'),av=el('span','acct__av',(name.charAt(0)||'?').toUpperCase()),nm=el('span','acct__nm',name);
b.type='button';b.setAttribute('aria-haspopup','true');b.setAttribute('aria-expanded','false');b.setAttribute('aria-label','Профиль: ' + name);
av.setAttribute('aria-hidden','true');b.appendChild(av);b.appendChild(nm);
var m=el('ul','acct__menu');m.hidden=true;var pid=el('li');pid.setAttribute('data-vs-pid','menu');m.appendChild(pid);if(window.VSPid)window.VSPid.scan(pid);
MENU.forEach(function(x){var li=el('li'),a=el('a','',x[0]);a.href=x[1];li.appendChild(a);m.appendChild(li);});
m.appendChild(el('li','acct__sep'));
var f=el('form');f.method='post';f.action='/account/logout.php';
var h=el('input');h.type='hidden';h.name='csrf';h.value=csrf();f.appendChild(h);
var out=el('button','','Выйти');out.type='submit';f.appendChild(out);
var li2=el('li');li2.appendChild(f);m.appendChild(li2);
function close(){m.hidden=true;b.setAttribute('aria-expanded','false');if(window.vsUi&&vsUi.unplace)vsUi.unplace(m);}
function fit(){if(window.vsUi&&vsUi.place){vsUi.place(m,b,{sheet:false,close:close});return;}m.style.left='';m.style.right='';var r=m.getBoundingClientRect(),W=D.documentElement.clientWidth||innerWidth;if(r.left<8){m.style.right='auto';m.style.left='0';r=m.getBoundingClientRect();}if(r.right>W-8)m.style.left=(parseFloat(m.style.left||0)-(r.right-W+8))+'px';}
b.addEventListener('click',function(){var o=m.hidden;m.hidden=!o;b.setAttribute('aria-expanded',o?'true':'false');if(o){fit();var a=m.querySelector('a');if(a)a.focus();}});
D.addEventListener('click',function(e){if(!w.contains(e.target))close();});
w.addEventListener('keydown',function(e){if(e.key==='Escape'&&!m.hidden){close();b.focus();}});
w.appendChild(b);w.appendChild(m);
return w;
}
function paint(){
var body=D.body;if(!body)return;
login=login||D.querySelector('.top__login');if(!login)return;
var on=body.getAttribute('data-auth')==='1',name=(body.getAttribute('data-user-name')||'').trim().slice(0,40)||'Профиль';
if(box){box.remove();box=null;}
login.hidden=on;
if(on){box=build(name);login.parentNode.insertBefore(box,login);}
}
D.addEventListener('vs:auth',paint);
if(D.readyState==='loading')D.addEventListener('DOMContentLoaded',paint);else paint();
window.vsAcct={v:1,paint:paint};
})();
