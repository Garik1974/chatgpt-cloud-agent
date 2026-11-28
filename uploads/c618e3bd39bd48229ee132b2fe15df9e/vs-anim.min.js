/* ВикСейл — пакет 67 «Анимация и праздники». vs-anim.js v1.1 (17.10.2026; v1.1 — сценки Гарика и Ники, гирлянда по карточке, колпачок с огоньками, «иногда») — праздничный слой сайта. */
(function(W,D){
'use strict';
if(W.VSAnim)return;
var LS='vsAnim',SS='vsAnimV',DAY=864e5,NS='http://www.w3.org/2000/svg';
var RM=W.matchMedia&&W.matchMedia('(prefers-reduced-motion: reduce)').matches;
var CN=navigator.connection||{},WEAK=!!CN.saveData||(navigator.deviceMemory&&navigator.deviceMemory<=2);
var PHONE=W.matchMedia&&W.matchMedia('(max-width: 767px)').matches;
var CAP={visit:1,day:2,gap_min:30,delay_s:3};
var live=[],cfgNow=null,timers=[];
function rd(st,k){try{var v=JSON.parse(W[st].getItem(k)||'null');return v&&typeof v==='object'?v:{};}catch(e){return{};}}
function wr(st,k,v){try{W[st].setItem(k,JSON.stringify(v));}catch(e){}}
function today(){var d=new Date();return d.getFullYear()+ '-' +(d.getMonth()+ 1)+ '-' + d.getDate();}
function mem(){var m=rd('localStorage',LS);m.b=m.b||{};if(m.d!==today()){m.d=today();m.dn=0;}return m;}
var CSS='.vsa-sc,.vsa-c,.vsa-t,.vsa-cl,.vsa-bn{font-family:Inter,Manrope,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}' +
'.vsa-x{position:fixed;inset:0;pointer-events:none;z-index:2147480000;overflow:hidden;contain:strict}' +
'.vsa-in .vsa-x{position:absolute}' +
'.vsa-f{position:absolute;top:-12px;left:0;width:var(--s,6px);height:var(--s,6px);border-radius:50%;background:#fff;opacity:.85;box-shadow:0 0 3px rgba(120,150,190,.6);' +
'animation:vsa-fall var(--t,9s) linear var(--dl,0s) infinite;will-change:transform}' +
'@keyframes vsa-fall{0%{transform:translate3d(var(--x0),-10px,0)}100%{transform:translate3d(var(--x1),105vh,0)}}' +
'.vsa-in .vsa-f{animation-name:vsa-fall2}@keyframes vsa-fall2{0%{transform:translate3d(var(--x0),-10px,0)}100%{transform:translate3d(var(--x1),var(--hh,600px),0)}}' +
'.vsa-x.is-melt{opacity:0;transition:opacity 2s}' +
'.vsa-g{position:absolute;left:0;right:0;bottom:-7px;height:14px;pointer-events:none;z-index:3}' +
'.vsa-g svg{display:block;width:100%;height:14px}.vsa-g circle{animation:vsa-tw 2.4s ease-in-out infinite}.vsa-g circle:nth-child(3n){animation-delay:.8s}.vsa-g circle:nth-child(3n+1){animation-delay:1.6s}' +
'@keyframes vsa-tw{0%,100%{opacity:1}50%{opacity:.35}}' +
'.vsa-lg{position:absolute;pointer-events:none;z-index:3;width:38px;height:32px;top:-20px;left:-5px;transform:rotate(-14deg);transform-origin:50% 100%}' +
'.vsa-hl{animation:vsa-tw 1.4s ease-in-out infinite}' +
'.vsa-gb{position:absolute;left:-4px;top:-4px;pointer-events:none;overflow:visible}.vsa-gb rect{fill:none;stroke-width:5;stroke-linecap:round;animation:vsa-run 1.2s linear infinite}' +
'@keyframes vsa-run{to{stroke-dashoffset:-18px}}' +
'.vsa-sc{position:fixed;inset:0;pointer-events:none;z-index:2147480001}.vsa-in .vsa-sc{position:absolute}' +
'.vsa-scs{position:absolute;bottom:calc(8px + env(safe-area-inset-bottom,0px));display:flex;align-items:flex-end;gap:2px}.vsa-sc--r .vsa-scs{right:12px}.vsa-sc--l .vsa-scs{left:12px;flex-direction:row-reverse}' +
'.vsa-chw{position:relative;transition:transform .9s cubic-bezier(.25,.8,.3,1),opacity .6s}.vsa-chw img{display:block;height:var(--chh,260px);width:auto}' +
'.vsa-chw2{transition-delay:.7s}.vsa-sc.is-pre .vsa-chw,.vsa-sc.is-out .vsa-chw{opacity:0}.vsa-sc--r.is-pre .vsa-chw,.vsa-sc--r.is-out .vsa-chw{transform:translate3d(160%,0,0)}.vsa-sc--l.is-pre .vsa-chw,.vsa-sc--l.is-out .vsa-chw{transform:translate3d(-160%,0,0)}' +
'.vsa-sc.is-out .vsa-chw2{transition-delay:0s}.vsa-sc.is-walk .vsa-chw img{animation:vsa-bob .32s ease-in-out 6 alternate}@keyframes vsa-bob{to{transform:translateY(-4px)}}' +
'.vsa-sc--l .vsa-bn{margin-left:42%}.vsa-sc--r .vsa-bn{margin-left:-42%}' +
'.vsa-bn{position:absolute;left:50%;bottom:34%;transform:translate(-50%,0) scale(1);pointer-events:auto;text-align:center;transition:transform .45s cubic-bezier(.3,1.4,.5,1) 1.1s,opacity .35s 1.1s;z-index:2}' +
'.vsa-sc.is-pre .vsa-bn,.vsa-sc.is-out .vsa-bn{opacity:0;transform:translate(-50%,0) scale(.6);transition-delay:0s}' +
'.vsa-bn--snow{width:var(--bnw,112px);height:var(--bnw,112px);border-radius:50%;background:radial-gradient(circle at 35% 30%,#fff 0,#f2f7fd 55%,#d9e6f5 100%);color:#1f3a63;box-shadow:0 8px 22px rgba(20,40,80,.28);display:flex;flex-direction:column;justify-content:center;padding:14px 12px}' +
'.vsa-bn--card{width:var(--bcw,170px);border-radius:14px;background:#fffaf3;color:#2b2620;box-shadow:0 8px 22px rgba(0,0,0,.25);padding:12px 26px 12px 12px;bottom:34%}' +
'.vsa-bn--star{width:var(--bcw,170px);border-radius:14px;background:#fbf6ea;color:#3a3020;box-shadow:0 8px 24px rgba(150,110,30,.25);padding:12px 26px 12px 12px;bottom:34%;border:1px solid #e9d8a8}' +
'.vsa-bn--card,.vsa-bn--star{margin:0!important;transform:scale(1)!important;transform-origin:50% 100%}.vsa-sc--r .vsa-bn--card,.vsa-sc--r .vsa-bn--star{left:auto;right:calc(100% - 16px)}.vsa-sc--l .vsa-bn--card,.vsa-sc--l .vsa-bn--star{left:calc(100% - 16px)}' +
'.vsa-sc.is-pre .vsa-bn--card,.vsa-sc.is-out .vsa-bn--card,.vsa-sc.is-pre .vsa-bn--star,.vsa-sc.is-out .vsa-bn--star{transform:scale(.6)!important}.vsa-sc--calm .vsa-bn--star,.vsa-in.vsa-rm .vsa-bn--card,.vsa-in.vsa-rm .vsa-bn--star{transform:none!important}' +
'.vsa-bn b{display:block;font-size:var(--bnf,13px);line-height:1.25;font-weight:700}.vsa-bn p{margin:4px 0 0;font-size:calc(var(--bnf,13px) - 1.5px);line-height:1.3;opacity:.85}' +
'.vsa-bn .vsa-k{top:2px;right:2px;width:28px;height:28px;color:#4a5568;font-size:18px}.vsa-bn--snow .vsa-k{top:-6px;right:-6px;background:#fff;border-radius:50%;box-shadow:0 2px 6px rgba(0,0,0,.2)}' +
'.vsa-sc--l .vsa-cl{left:0}.vsa-sc--r .vsa-cl{right:0}' +
'.vsa-cl{position:absolute;bottom:calc(100% + 22px);transform:translate(0,-12px);text-align:center;opacity:0;transition:opacity .6s 1.3s,transform .8s 1.3s;background:#fff;color:#24446f;font-weight:700;font-size:var(--clf,16px);' +
'padding:10px 20px;border-radius:999px;box-shadow:0 8px 24px rgba(30,60,110,.22);width:max-content;max-width:min(300px,calc(100vw - 40px))}' +
'.vsa-cl:before,.vsa-cl:after{content:"";position:absolute;background:#fff;border-radius:50%;z-index:-1}.vsa-cl:before{width:46px;height:46px;top:-18px;left:22%}.vsa-cl:after{width:34px;height:34px;top:-12px;right:20%}' +
'.vsa-sc:not(.is-pre):not(.is-out) .vsa-cl{opacity:1;transform:translate(0,0)}.vsa-sc.is-out .vsa-cl{transition-delay:0s}' +
'.vsa-spk{position:absolute;width:5px;height:5px;border-radius:50%;box-shadow:0 0 6px 2px currentColor;background:#fff;animation:vsa-tw 1.1s ease-in-out infinite;pointer-events:none}' +
'.vsa-sc--calm .vsa-chw,.vsa-sc--calm .vsa-cl{transform:none!important;transition:opacity 1.2s!important}.vsa-sc--calm .vsa-cl{transform:none!important}.vsa-sc--calm .vsa-bn{transform:translate(-50%,0)!important;transition:opacity 1.2s .6s!important}' +
'.vsa-t--calm{background:#1f2430!important;color:#e9ebf0!important;letter-spacing:.02em;border-top:1px solid rgba(255,255,255,.08);border-bottom:1px solid rgba(255,255,255,.08)}' +
'[data-theme=light] .vsa-t--calm,.light-theme .vsa-t--calm{background:#ece6dc!important;color:#2f2a25!important;border-color:rgba(70,50,30,.12)}' +
'.vsa-c{--bg:#1e2330;--tx:#f1f3f7;--t2:#c3c9d4;--bd:rgba(255,255,255,.12);--ac:#e07a96;' +
'position:fixed;right:16px;bottom:calc(16px + env(safe-area-inset-bottom,0px));z-index:2147480001;width:min(320px,calc(100vw - 32px));' +
'background:var(--bg);color:var(--tx);border:1px solid var(--bd);border-radius:16px;box-shadow:0 10px 30px rgba(0,0,0,.28);' +
'font-size:14px;line-height:1.45;display:flex;gap:12px;padding:14px 40px 14px 14px;align-items:center;' +
'transform:translate3d(0,0,0);opacity:1;transition:transform .7s cubic-bezier(.2,.8,.2,1),opacity .5s}' +
'.vsa-c.is-off{transform:translate3d(30px,40px,0) scale(.92);opacity:0}' +
'.vsa-in .vsa-c{position:absolute}' +
'[data-theme=light] .vsa-c,.light-theme .vsa-c,.vsa-c.vsa-lt{--bg:#fffaf3;--tx:#2b2620;--t2:#5d554b;--bd:rgba(80,60,30,.16);--ac:#b4436a}' +
'.vsa-c b{display:block;font-size:15px;margin-bottom:2px}.vsa-c p{margin:0;color:var(--t2)}' +
'.vsa-c a.vsa-b{display:inline-block;margin-top:8px;padding:6px 12px;border-radius:10px;background:var(--ab,#a83d63);color:#fff;text-decoration:none;font-weight:600;font-size:13px}' +
'.vsa-c a.vsa-b:focus-visible,.vsa-k:focus-visible,.vsa-s:focus-visible{outline:2px solid var(--ac);outline-offset:2px}' +
'.vsa-k{position:absolute;top:6px;right:6px;width:32px;height:32px;border:0;border-radius:8px;background:transparent;color:var(--t2);font-size:20px;line-height:1;cursor:pointer}' +
'.vsa-k:hover{background:var(--bd)}.vsa-ic{flex:0 0 auto;width:64px;height:72px}.vsa-ic img{width:100%;height:100%;object-fit:contain}' +
'.vsa-c--calm{--ac:#8a96a8}.vsa-c--calm .vsa-ic{width:44px;height:44px}' +
'.vsa-t{position:relative;z-index:2;font-size:13px;text-align:center;padding:6px 40px;min-height:34px;box-sizing:border-box;display:flex;align-items:center;justify-content:center;gap:6px;background:var(--vsa-tb,#243049);color:#eef2f8}' +
'[data-theme=light] .vsa-t,.light-theme .vsa-t{background:#f3ece2;color:#3a3229}.vsa-t a{color:inherit;font-weight:600}' +
'.vsa-s{position:fixed;left:12px;bottom:calc(12px + env(safe-area-inset-bottom,0px));z-index:2147480001;width:36px;height:36px;border-radius:50%;' +
'border:1px solid rgba(127,140,160,.35);background:rgba(30,35,48,.72);color:#fff;font-size:16px;cursor:pointer;opacity:.75}' +
'.vsa-s[aria-pressed=false]{opacity:.45}.vsa-s:hover{opacity:1}.vsa-in .vsa-s{position:absolute}' +
'@media (max-width:767px){.vsa-sc{--chh:170px;--bnw:88px;--bnf:11px;--bcw:132px;--clf:13px}.vsa-scs{bottom:calc(70px + env(safe-area-inset-bottom,0px))}.vsa-c{right:12px;left:12px;width:auto;bottom:calc(76px + env(safe-area-inset-bottom,0px))}.vsa-s{bottom:calc(76px + env(safe-area-inset-bottom,0px))}}' +
'.vsa-in.vsa-ph .vsa-c{right:10px;left:10px;width:auto;bottom:60px}.vsa-in.vsa-ph .vsa-s{bottom:60px}.vsa-in.vsa-ph .vsa-sc{--chh:170px;--bnw:88px;--bnf:11px;--bcw:132px;--clf:13px}.vsa-in.vsa-ph .vsa-scs{bottom:60px}' +
'@media (prefers-reduced-motion:reduce){.vsa-bn--card,.vsa-bn--star{transform:none!important}.vsa-c{transition:none}.vsa-g circle,.vsa-hl,.vsa-gb rect,.vsa-spk,.vsa-chw img{animation:none!important}.vsa-chw{transform:none!important;transition:opacity .3s!important}.vsa-cl{transform:none!important;transition:opacity .3s!important}.vsa-bn{transform:translate(-50%,0)!important;transition:opacity .3s!important}}' +
'.vsa-in.vsa-rm .vsa-c{transition:none}.vsa-in.vsa-rm .vsa-g circle,.vsa-in.vsa-rm .vsa-hl,.vsa-in.vsa-rm .vsa-gb rect,.vsa-in.vsa-rm .vsa-spk,.vsa-in.vsa-rm .vsa-chw img{animation:none!important}.vsa-in.vsa-rm .vsa-chw{transform:none!important;transition:opacity .3s!important}.vsa-in.vsa-rm .vsa-cl{transform:none!important;transition:opacity .3s!important}.vsa-in.vsa-rm .vsa-bn{transform:translate(-50%,0)!important;transition:opacity .3s!important}' +
'.vsa-art,.vsa-g svg,svg.vsa-lg{stroke:none!important;stroke-width:0;overflow:visible}.vsa-ic svg.vsa-art{width:100%!important;height:100%!important}.vsa-g svg{width:100%!important;height:14px!important}svg.vsa-lg{width:38px!important;height:32px!important}' +
'.vsa-c.vsa-dk{--bg:#1e2330;--tx:#f1f3f7;--t2:#c3c9d4;--bd:rgba(255,255,255,.12);--ac:#e07a96}.vsa-c--calm.vsa-dk,.vsa-c--calm.vsa-lt{--ac:#8a96a8}' +
'@media print{.vsa-x,.vsa-c,.vsa-s,.vsa-g,.vsa-lg,.vsa-sc{display:none!important}}';
function css(){if(D.getElementById('vsaCss'))return;var s=D.createElement('style');s.id='vsaCss';s.textContent=CSS;(D.head||D.documentElement).appendChild(s);}
function el(tag,cls,txt){var e=D.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=String(txt);return e;}
function sv(tag,a,kids){var e=D.createElementNS(NS,tag);for(var k in a)e.setAttribute(k,a[k]);(kids||[]).forEach(function(c){e.appendChild(c);});return e;}
function safeHref(u){u=String(u||'');return /^\/(?!\/)[A-Za-z0-9\/_\-.?=&%#]*$/.test(u)?u:'';}
function safeImg(u){u=String(u||'');return /^\/(media|uploads|img)\/[A-Za-z0-9\/_\-.]+\.(webp|png|jpg)$/.test(u)||/^(assets|\.\.?)\/[A-Za-z0-9\/_\-. %()а-яёА-ЯЁ—]+\.(webp|png|jpg)$/.test(u)?u:'';}
function artBouquet(){
var g=sv('svg',{viewBox:'0 0 64 72','aria-hidden':'true',width:'64',height:'72','class':'vsa-art'});
[['M32 64V30','#5b8c4e'],['M32 64C30 50 22 42 18 32','#5b8c4e'],['M32 64C34 50 42 42 46 32','#5b8c4e']].forEach(function(s){g.appendChild(sv('path',{d:s[0],stroke:s[1],'stroke-width':'2.5',fill:'none','stroke-linecap':'round'}));});
g.appendChild(sv('path',{d:'M24 52c-6-4-8-10-7-15 5 3 8 8 7 15z',fill:'#6fa35f'}));
g.appendChild(sv('path',{d:'M40 52c6-4 8-10 7-15-5 3-8 8-7 15z',fill:'#6fa35f'}));
[[18,30,'#e98aa6'],[46,30,'#f2b36b'],[32,25,'#d9577a']].forEach(function(t){
var x=t[0],y=t[1];
g.appendChild(sv('path',{d:'M' +(x - 7)+ ' ' +(y - 9)+ 'q0 12 7 12q7 0 7-12l-3.5 4-3.5-6-3.5 6z',fill:t[2]}));
});
g.appendChild(sv('path',{d:'M18 48h28l-9 22h-10z',fill:'#c8a272'}));
g.appendChild(sv('path',{d:'M24 56h16',stroke:'#e07a96','stroke-width':'3','stroke-linecap':'round'}));
return g;
}
function artStar(c){
return sv('svg',{viewBox:'0 0 44 44','aria-hidden':'true',width:'44',height:'44','class':'vsa-art'},[sv('circle',{cx:'22',cy:'22',r:'20',fill:'none',stroke:c||'#8a96a8','stroke-width':'2'}),
sv('path',{d:'M22 9l3.6 8.2 8.9.8-6.8 5.9 2 8.7L22 28.1 14.3 32.6l2-8.7-6.8-5.9 8.9-.8z',fill:c||'#8a96a8'})]);
}
function artCandle(){
return sv('svg',{viewBox:'0 0 44 44','aria-hidden':'true',width:'44',height:'44','class':'vsa-art'},[sv('rect',{x:'17',y:'18',width:'10',height:'20',rx:'2',fill:'#d9cbb3'}),
sv('path',{d:'M22 6c3 4 4 7 0 11-4-4-3-7 0-11z',fill:'#e8a54b'}),sv('path',{d:'M12 40h20',stroke:'#8a96a8','stroke-width':'2','stroke-linecap':'round'})]);
}
function artGift(){
return sv('svg',{viewBox:'0 0 64 64','aria-hidden':'true',width:'64',height:'64','class':'vsa-art'},[sv('rect',{x:'10',y:'26',width:'44',height:'30',rx:'3',fill:'#4f7fbf'}),
sv('rect',{x:'7',y:'18',width:'50',height:'10',rx:'2',fill:'#5d8fd1'}),sv('rect',{x:'29',y:'18',width:'6',height:'38',fill:'#e8c25a'}),
sv('path',{d:'M32 18c-8-10-16-6-12-1 3 3 12 1 12 1zm0 0c8-10 16-6 12-1-3 3-12 1-12 1z',fill:'none',stroke:'#e8c25a','stroke-width':'3'})]);
}
function artHat(){
var g=sv('svg',{viewBox:'0 0 40 34','aria-hidden':'true','class':'vsa-lg'},[sv('path',{d:'M5 27C8 13 16 4 27 3c4 0 8 3 9 7-5-1-8 2-9 6l-2 11z',fill:'#c93c46'}),
sv('path',{d:'M10 22C13 14 18 9 25 7',stroke:'#e0606a','stroke-width':'2',fill:'none','stroke-linecap':'round'}),
sv('rect',{x:'2',y:'24',width:'27',height:'8',rx:'4',fill:'#f6f6f8'}),sv('circle',{cx:'36',cy:'11',r:'3.6',fill:'#f6f6f8'})]);
[[9,21,'#f7d35a'],[13,15,'#6fc3ef'],[18,10.5,'#ef6f8f'],[23,7,'#8fd67a'],[28,5.5,'#f7d35a'],[20,18,'#6fc3ef'],[15,23,'#ef6f8f']].forEach(function(l,i){
g.appendChild(sv('circle',{cx:String(l[0]),cy:String(l[1]),r:'1.5',fill:l[2],'class':'vsa-hl',style:'animation-delay:' +(i*0.2).toFixed(1)+ 's'}));
});
return g;
}
var ART={bouquet:artBouquet,star:artStar,candle:artCandle,gift:artGift};
function okDevice(b){var d=b.device||'all';return d==='all'||(d==='phone')===PHONE;}
function okFreq(b,m){
var r=m.b[b.id]||{},now=Date.now();
if(r.cl&&r.cl>now)return false;
if(b.max&&(r.n||0)>=b.max)return false;
if(b.pause_h&&r.l&&now - r.l<b.pause_h*36e5)return false;
var f=b.freq||'day';
if(f==='once')return!r.n;
if(f==='day')return r.dd!==today();
if(f==='visit')return(rd('sessionStorage',SS).s||[]).indexOf(b.id)<0;
return true;
}
function mark(b,ev){
if(b.preview)return;
var m=mem(),r=m.b[b.id]=m.b[b.id]||{};
if(ev==='show'){r.n=(r.n||0)+ 1;r.l=Date.now();r.dd=today();if(b.layer==='moment'){m.dn=(m.dn||0)+ 1;m.lm=Date.now();}var v=rd('sessionStorage',SS);v.s=(v.s||[]).concat([b.id]).slice(-30);if(b.layer==='moment')v.m=(v.m||0)+ 1;wr('sessionStorage',SS,v);}
if(ev==='close'){var c=b.close||'today',end=new Date();end.setHours(23,59,59,0);
r.cl=c==='never'?4e12:c==='event'?(b.until?Date.parse(b.until)||end.getTime():end.getTime()):end.getTime();}
m.b[b.id]=r;wr('localStorage',LS,m);beacon(b,ev);
}
function beacon(b,ev){
var u=cfgNow&&cfgNow.beacon;if(!u||!/^\/api\/v7\/anim/.test(u)||!b.id||b.preview)return;
try{var body=JSON.stringify({id:b.id,ev:ev});if(navigator.sendBeacon)navigator.sendBeacon(u,new Blob([body],{type:'application/json'}));}catch(e){}
}
function host(opt){return opt&&opt.host?opt.host:D.body;}
function snow(b,opt){
var h=host(opt),box=el('div','vsa-x');box.setAttribute('aria-hidden','true');
var n=(opt&&opt.host?(opt.phone?12:22):(PHONE?14:28))*(b.density==='low'?0.6:1)|0;
var hh=opt&&opt.host?h.clientHeight + 20 + 'px':'';
for(var i=0;i<n;i++){
var f=el('i','vsa-f'),x=Math.random()*100,s=3 + Math.random()*5;
f.style.cssText='--s:' + s.toFixed(1)+ 'px;--t:' +(7 + Math.random()*7).toFixed(1)+ 's;--dl:-' +(Math.random()*10).toFixed(1)+ 's;--x0:' + x.toFixed(1)+ 'vw;--x1:' +(x +(Math.random()*10 - 5)).toFixed(1)+ 'vw;' +(hh?'--hh:' + hh + ';':'')+ 'opacity:' +(0.5 + Math.random()*0.45).toFixed(2);
if(opt&&opt.host){f.style.setProperty('--x0',(x*h.clientWidth / 100).toFixed(0)+ 'px');f.style.setProperty('--x1',((x +(Math.random()*10 - 5))*h.clientWidth / 100).toFixed(0)+ 'px');}
box.appendChild(f);
}
h.appendChild(box);
var dur=Math.min(+b.dur_s||30,120)*1000;
var t1=setTimeout(function(){box.classList.add('is-melt');},dur),t2=setTimeout(function(){box.remove();},dur + 2100);
timers.push(t1,t2);
return{node:box,stop:function(){clearTimeout(t1);clearTimeout(t2);box.remove();}};
}
function snowBtn(b,opt,cfg){
var m=mem(),on=m.snow!==0,h=host(opt),cur=null;
var k=el('button','vsa-s','❄');k.type='button';
function upd(){k.setAttribute('aria-pressed',on?'true':'false');k.setAttribute('aria-label',on?'Снег включён. Нажмите, чтобы выключить':'Снег выключен. Нажмите, чтобы включить');k.title=on?'Снег: вкл':'Снег: выкл';}
k.addEventListener('click',function(){on=!on;var mm=mem();mm.snow=on?1:0;wr('localStorage',LS,mm);upd();if(cur){cur.stop();cur=null;}if(on)cur=snow(b,opt);});
upd();h.appendChild(k);
if(on)cur=snow(b,opt);
return{node:k,stop:function(){if(cur)cur.stop();k.remove();}};
}
function find(sel,opt){var r=opt&&opt.host?opt.host:D;try{return r.querySelector(sel);}catch(e){return null;}}
function garland(b,opt,cfg){
var top=find((cfg&&cfg.sel&&cfg.sel.header)||'[data-vs-header],header.top,header',opt);if(!top)return null;
if(getComputedStyle(top).position==='static')top.style.position='relative';
var w=el('div','vsa-g');w.setAttribute('aria-hidden','true');
var s=sv('svg',{viewBox:'0 0 400 14',preserveAspectRatio:'none'});
s.appendChild(sv('path',{d:'M0 3Q25 12 50 3T100 3T150 3T200 3T250 3T300 3T350 3T400 3',stroke:'rgba(120,130,150,.6)',fill:'none','stroke-width':'1'}));
var col=['#e8c25a','#e07a96','#6fb3e0','#86c47a'];
for(var i=0;i<16;i++){var x=12.5 + i*25;s.appendChild(sv('circle',{cx:String(x),cy:i%2?'4':'8.5',r:'2.6',fill:col[i%4]}));}
w.appendChild(s);top.appendChild(w);
return{node:w,stop:function(){w.remove();}};
}
function logo(b,opt,cfg){
var lg=find((cfg&&cfg.sel&&cfg.sel.logo)||'[data-vs-logo],a.logo',opt);if(!lg)return null;
if(getComputedStyle(lg).position==='static')lg.style.position='relative';
var n,img=safeImg(b.img);
if(img){n=el('img','vsa-lg');n.src=img;n.alt='';n.width=38;n.height=32;}else n=artHat();
lg.appendChild(n);
return{node:n,stop:function(){n.remove();}};
}
function topbar(b,opt,cfg){
var top=find((cfg&&cfg.sel&&cfg.sel.header)||'[data-vs-header],header.top,header',opt);if(!top)return null;
var t=el('div','vsa-t' +(b.tone==='calm'?' vsa-t--calm':''));t.setAttribute('role','note');
t.appendChild(D.createTextNode(String(b.text||'').slice(0,140)));
var href=safeHref(b.btn&&b.btn.href);if(href&&b.btn.t&&b.tone!=='calm'){t.appendChild(D.createTextNode(' '));var a=el('a',null,String(b.btn.t).slice(0,40));a.href=href;a.addEventListener('click',function(){mark(b,'click');});t.appendChild(a);}
var k=el('button','vsa-k','×');k.type='button';k.setAttribute('aria-label','Скрыть поздравление');k.style.color='inherit';
k.addEventListener('click',function(){mark(b,'close');t.remove();});t.appendChild(k);
var slot=find('.vsa-t-slot',opt);
if(!slot)return card(b,opt,cfg);
slot.appendChild(t);
return{node:t,stop:function(){t.remove();}};
}
function card(b,opt,cfg){
var lt=opt&&opt.light,calm=b.tone==='calm';
var c=el('aside','vsa-c is-off' +(calm?' vsa-c--calm':'')+(lt?' vsa-lt':opt&&opt.host?' vsa-dk':''));
c.setAttribute('role','complementary');c.setAttribute('aria-label',String(b.title||'Поздравление').slice(0,60));
var ic=el('div','vsa-ic'),img=safeImg(b.img);
if(img){var im=el('img');im.src=img;im.alt='';im.loading='lazy';im.decoding='async';ic.appendChild(im);}
else if(b.kind==='mascot')return null;
else ic.appendChild((ART[b.art]||ART[b.kind==='bouquet'?'bouquet':'gift'])(calm?'#8a96a8':null));
var tx=el('div');tx.appendChild(el('b',null,String(b.title||'').slice(0,60)));if(b.text)tx.appendChild(el('p',null,String(b.text).slice(0,180)));
var href=safeHref(b.btn&&b.btn.href);
if(href&&b.btn.t&&!calm){var a=el('a','vsa-b',String(b.btn.t).slice(0,40));a.href=href;a.addEventListener('click',function(){mark(b,'click');});tx.appendChild(a);}
var k=el('button','vsa-k','×');k.type='button';k.setAttribute('aria-label','Закрыть поздравление');
c.appendChild(ic);c.appendChild(tx);c.appendChild(k);
host(opt).appendChild(c);
if(b.garland&&!calm)lights(c,18);
var gone=false,hold=false,left=Math.min(Math.max(+b.dur_s||10,4),30)*1000,t0=0,tm=0;
function leave(by){if(gone)return;gone=true;clearTimeout(tm);D.removeEventListener('keydown',esc);if(by)mark(b,'close');c.classList.add('is-off');setTimeout(function(){c.remove();},RM||(opt&&opt.rm)?0:700);}
function run(){t0=Date.now();tm=setTimeout(function(){leave(false);},left);}
function esc(e){if(e.key==='Escape'&&(c.contains(D.activeElement)||!opt||!opt.host))leave(true);}
k.addEventListener('click',function(){leave(true);});
c.addEventListener('mouseenter',function(){hold=true;clearTimeout(tm);left -=Date.now()- t0;});
c.addEventListener('mouseleave',function(){if(hold){hold=false;run();}});
c.addEventListener('focusin',function(){clearTimeout(tm);});
D.addEventListener('keydown',esc);
requestAnimationFrame(function(){requestAnimationFrame(function(){c.classList.remove('is-off');});});
run();
return{node:c,stop:function(){leave(false);}};
}
function lights(box,rad){
var w=box.offsetWidth + 8,h=box.offsetHeight + 8;if(w<20)return;
var s=sv('svg',{'class':'vsa-gb vsa-art',width:String(w),height:String(h),viewBox:'0 0 ' + w + ' ' + h,'aria-hidden':'true'});
['#f7d35a','#ef6f8f','#6fc3ef','#8fd67a'].forEach(function(col,i){s.appendChild(sv('rect',{x:'4',y:'4',width:String(w - 8),height:String(h - 8),rx:String(rad),stroke:col,style:'stroke-dasharray:0 18px;stroke-dashoffset:' +(-i*4.5)+ 'px;animation-delay:' +(-i*0.3)+ 's'}));});
box.appendChild(s);
}
function scene(b,opt,cfg){
var chars=(b.chars||[]).map(safeImg).filter(Boolean).slice(0,2);
if(!chars.length){var nb={};for(var k0 in b)nb[k0]=b[k0];nb.kind='card';return card(nb,opt,cfg);}
var side=b.side==='l'||b.side==='r'?b.side:(Math.random()<0.5?'l':'r'),calm=b.tone==='calm',rm=RM||(opt&&opt.rm);
var r=el('div','vsa-sc is-pre vsa-sc--' + side +(calm?' vsa-sc--calm':''));
r.setAttribute('role','complementary');r.setAttribute('aria-label',String(b.title||'Поздравление').slice(0,60));
var st=el('div','vsa-scs');
chars.forEach(function(src,i){
var w=el('div','vsa-chw' +(i?' vsa-chw2':'')),im=el('img');im.src=src;im.alt='';im.decoding='async';w.appendChild(im);
if(!i){
var bn=el('div','vsa-bn vsa-bn--' +({snow:'snow',card:'card',star:'star'}[b.shape]||'snow'));
bn.appendChild(el('b',null,String(b.title||'').slice(0,60)));if(b.text)bn.appendChild(el('p',null,String(b.text).slice(0,90)));
var k=el('button','vsa-k','×');k.type='button';k.setAttribute('aria-label','Закрыть поздравление');k.addEventListener('click',function(){leave(true);});
bn.appendChild(k);w.appendChild(bn);
}
if(b.sparkle&&!calm)for(var j=0;j<6;j++){var sp=el('i','vsa-spk');sp.style.cssText='left:' +(15 + Math.random()*70).toFixed(0)+ '%;top:' +(28 + Math.random()*60).toFixed(0)+ '%;color:' +['#f7d35a','#ef6f8f','#6fc3ef','#8fd67a'][j%4]+ ';animation-delay:' +(j*0.18).toFixed(2)+ 's';w.appendChild(sp);}
st.appendChild(w);
});
r.appendChild(st);
if(b.cloud){var cl=el('div','vsa-cl',String(b.cloud).slice(0,60));cl.setAttribute('aria-hidden','true');st.appendChild(cl);}
host(opt).appendChild(r);
var gone=false,tm=0,left=Math.min(Math.max(+b.dur_s||8,6),12)*1000,t0=0;
function esc(e){if(e.key==='Escape'&&(!opt||!opt.host||r.contains(D.activeElement)))leave(true);}
function leave(by){if(gone)return;gone=true;clearTimeout(tm);D.removeEventListener('keydown',esc);if(by)mark(b,'close');r.classList.add('is-out');setTimeout(function(){r.remove();},rm?350:1000);}
function go(){t0=Date.now();tm=setTimeout(function(){leave(false);},left);}
var bnEl=r.querySelector('.vsa-bn');
if(bnEl){bnEl.addEventListener('mouseenter',function(){clearTimeout(tm);left -=Date.now()- t0;});bnEl.addEventListener('mouseleave',function(){if(!gone)go();});bnEl.addEventListener('focusin',function(){clearTimeout(tm);});}
D.addEventListener('keydown',esc);
requestAnimationFrame(function(){requestAnimationFrame(function(){r.classList.remove('is-pre');if(!rm&&!calm)r.classList.add('is-walk');});});
go();
return{node:r,stop:function(){leave(false);}};
}
var BUILD={snow:snowBtn,garland:garland,logo:logo,topbar:topbar,bouquet:card,card:card,mascot:card,scene:scene};
function pick(cfg){
var m=mem(),v=rd('sessionStorage',SS),cap=cfg.cap||CAP,out=[],moment=null;
(cfg.boxes||[]).slice().sort(function(a,b){return(b.prio||0)-(a.prio||0);}).forEach(function(b){
if(!b||!BUILD[b.kind]||!okDevice(b)||!okFreq(b,m))return;
if(b.trigger&&b.trigger!=='visit')return;
if(b.kind==='snow'&&(RM||WEAK))return;
if(b.chance&&b.chance<100){
var ro=v.r||{};if(ro[b.id]==null){ro[b.id]=Math.random()*100<b.chance?1:0;v.r=ro;wr('sessionStorage',SS,v);}
if(!ro[b.id])return;
}
if(b.layer==='moment'){
if(moment||(v.m||0)>=(cap.visit||1)||(m.dn||0)>=(cap.day||2)||(m.lm&&Date.now()- m.lm<(cap.gap_min||30)*6e4))return;
moment=b;
}else if(out.some(function(x){return x.kind===b.kind;}))return;
out.push(b);
});
return out;
}
function show(b,opt,cfg){
var r=null;try{r=BUILD[b.kind](b,opt,cfg);}catch(e){r=null;}
if(r){live.push(r);if(!opt||!opt.host)mark(b,'show');}
return r;
}
function run(cfg){
if(!cfg||cfg.off||!Array.isArray(cfg.boxes))return;
cfgNow=cfg;if(cfg.cap)CAP=cfg.cap;css();
var list=pick(cfg);
if(!list.length)return;
var go=function(){list.forEach(function(b){if(b.layer!=='moment')show(b,null,cfg);});var mo=list.filter(function(b){return b.layer==='moment';})[0];
if(mo)timers.push(setTimeout(function(){if(!D.hidden)show(mo,null,cfg);},Math.max(1,+CAP.delay_s||3)*1000));};
if(D.readyState==='complete')(W.requestIdleCallback||setTimeout)(go);else W.addEventListener('load',function(){(W.requestIdleCallback||setTimeout)(go);});
}
function trigger(name){
if(!cfgNow)return;
var m=mem(),v=rd('sessionStorage',SS);
var b=(cfgNow.boxes||[]).filter(function(x){return x.trigger===name&&BUILD[x.kind]&&okDevice(x)&&okFreq(x,m);}).sort(function(a,c){return(c.prio||0)-(a.prio||0);})[0];
if(!b)return;
if(b.layer==='moment'&&((v.m||0)>=(CAP.visit||1)||(m.dn||0)>=(CAP.day||2)))return;
css();show(b,null,cfgNow);
}
function stop(){timers.forEach(clearTimeout);timers=[];live.forEach(function(r){try{r.stop();}catch(e){}});live=[];}
function preview(b,cfg,opt){
css();opt=opt||{};var h=opt.host;if(!h)return null;
h.classList.add('vsa-in');h.classList.toggle('vsa-ph',!!opt.phone);h.classList.toggle('vsa-rm',!!opt.rm);
var bb={};for(var k in b)bb[k]=b[k];bb.preview=true;if(opt.rm&&bb.kind==='snow')return{stop:function(){}};
if(bb.kind==='snow'){var s=snow(bb,opt);var kk=el('button','vsa-s','❄');kk.type='button';kk.setAttribute('aria-pressed','true');kk.setAttribute('aria-label','Снег: вкл (выключатель посетителя)');h.appendChild(kk);return{stop:function(){s.stop();kk.remove();}};}
var r=null;try{r=BUILD[bb.kind](bb,opt,cfg||{});}catch(e){r=null;}
return r;
}
function test(b,cfg){
css();var bb={};for(var k in b)bb[k]=b[k];bb.preview=true;
if(bb.kind==='snow'){if(RM)return null;var s=snow(bb,null);live.push(s);return s;}
var r=null;try{r=BUILD[bb.kind]?BUILD[bb.kind](bb,null,cfg||{}):null;}catch(e){r=null;}
if(r)live.push(r);return r;
}
W.VSAnim={v:'1.1',run:run,trigger:trigger,stop:stop,preview:preview,test:test,art:ART,_pick:pick};
if(W.VS_ANIM)run(W.VS_ANIM);
})(window,document);
