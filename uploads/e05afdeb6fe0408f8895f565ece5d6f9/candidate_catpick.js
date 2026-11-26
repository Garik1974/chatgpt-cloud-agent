/* ВикСейл/VikSale · vs-dash-catpick.js · сжатая версия; исходник — «Исходники_для_правок»  */
(function(){
'use strict';
function plug(VD){
if(!VD||!VD.ui||!(VD.registerScreen||VD.screen))return;
var U=VD.ui,h=U.h,clear=U.clear,card=U.card,btn=U.btn,input=U.input,dialog=U.dialog,req=U.req,tile=U.tile,table=U.table;
var D=document,W=window,root=D.querySelector('[data-vd-root]');
var ap=root&&root.getAttribute('data-catpick-api'),API=ap&&/^\/[\w\/\-.]{1,80}$/.test(ap)?ap:'/api/v7/admin/catpick';
var HT={
cp_main:['Подсказчик категорий','Один помощник во всех полях, где выбирают категорию: подача объявления, товар бизнес-кабинета, портфолио, раздел витрины, фильтры, '
+ 'нативная реклама, отчёты админки. Курсор встал в поле — сразу список наших категорий; набирает — список сужается; нажал — выбрано; ушёл — список свернулся. '
+ 'Понимает ё/е, начало и часть слова, окончания, синонимы, опечатки и неверную раскладку («ntktajy» → телефон). Подать объявление можно только в конечную категорию.'],
cp_try:['Проверить','То же поле, что у людей на сайте. Наберите что угодно — увидите, что предложит подсказчик (с учётом синонимов из админки).'],
cp_miss:['Что ищут и не находят','Слова, по которым подсказчик ничего не нашёл. Хранятся без цифр, почт и ссылок, без пользователя и IP, 90 дней. '
+ 'Бот «Подсказчик категорий» раз в сутки подбирает для частых слов до 3 похожих категорий — это предложение, решаете вы.'],
cp_add:['Добавить синоним','Слово → категория. Сразу работает на сайте: в следующем сеансе человек, набравший это слово, увидит выбранную категорию первой.'],
cp_hide:['Не нужно','Слово уходит в «Скрытые». Нажмите «Вернуть», чтобы снова рассмотреть его. В журнале админки видно, кто и когда изменил статус.'],
cp_syn:['Синонимы из админки','Добавленные здесь. Базовый словарь ядра (около 460 слов: «айфон», «тачка», «холодос»…) — в файле content/cat-synonyms.json, правится разработчиком. '
+ 'Выключенный синоним не работает, но остаётся в списке и журнале.'],
cp_pop:['Популярные','Показываются первыми, пока человек ничего не набрал (до 12, только конечные категории). Список пуст — подсказчик сам берёт категории, где больше всего активных объявлений (пересчёт раз в сутки). Работает со следующего сеанса посетителя.'],
cp_bot:['Бот «Подсказчик категорий»','Раз в сутки ночью: проверяет дерево категорий (не пусто, нет циклов и повторов адресов) и обновляет его для поля; не прошло проверку — '
+ 'остаётся вчерашнее и уходит тревога. Подбирает предложения для «не нашли». Отчитывается главному боту. Сам синонимы не добавляет.']
};
if(U.HINTS)Object.keys(HT).forEach(function(k){if(!U.HINTS[k])U.HINTS[k]=HT[k];});
function q(k){return U.q?U.q(k):null;}
function toast(t){if(VD.toast)VD.toast(t);}
function err(e){if(U.fail)U.fail(e);else toast((e&&e.message)||'Не получилось. Попробуйте ещё раз');}
function when(s){return String(s||'').replace(/^(\d{4})-(\d\d)-(\d\d)[ T](\d\d:\d\d).*$/,'$3.$2.$1 $4');}
function fitPicker(sel){if(!W.VsCatPick||!W.VsCatPick.enhance)return;var p=W.VsCatPick.enhance(sel),wrap=p&&p.input&&p.input.parentNode;if(wrap){wrap.style.width='100%';wrap.style.maxWidth='100%';}}
var PLACES=['Подача объявления (29)','Товар бизнес-кабинета и фильтр товаров (52)','Раздел витрины магазина (52)','Портфолио (20)','Фильтр «Подкатегория» на странице категории (44)',
'Нативная реклама: «Категория предложения» (53)','Админка: аналитика, проверка промокода, связь раздела магазина с доской (59)'];
function screen(box){
var showHidden=false,missCurrent,missHidden;
var S=null,popBox=h('div'),msg=h('div',{'aria-live':'polite'}),stats=h('div.vdcp-tiles',{style:'display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px'}),missBox=h('div'),synBox=h('div');
var head=card('Подсказчик категорий',[h('p.vd-tx2',{style:'margin:0 0 10px',text:HT.cp_main[1]}),stats,
h('p.vd-tx2',{style:'margin:10px 0 4px',text:'Где стоит:'}),h('ul.vdcp-places',{style:'margin:0;padding-left:18px;line-height:1.6'},PLACES.map(function(p){return h('li',{text:p});})),
h('p.vd-tx2',{style:'margin:8px 0 0'},[h('span',{text:'Бот «Подсказчик категорий» — раз в сутки ночью, отчёт главному боту '}),q('cp_bot')])],{q:'cp_main'});
var trySel=h('select.vd-sel',{'data-vs-catpick':'leaf','aria-label':'Проверить подсказчик',id:'vdcpTry'},[h('option',{value:'',text:'Выберите категорию'})]);
var tryOut=h('p.vd-tx2',{'aria-live':'polite',style:'margin:8px 0 0'});
trySel.addEventListener('change',function(){var n=W.VsCatPick&&W.VsCatPick.node(+trySel.value);tryOut.textContent=n?'Выбрано: ' + n.path + ' (id ' + n.id + ')':'';});
var tryCard=card('Проверить',[h('label.vd-field',null,[h('span',{text:'Категория — как у людей на сайте'}),trySel]),tryOut,
W.VsCatPick?null:h('p.vd-note.vd-note--info',{text:'Ядро vs-catpick.min.js не подключено на этой странице — поле обычное.'})],{q:'cp_try'});
var popSel=h('select.vd-sel',{'data-vs-catpick':'leaf','aria-label':'Добавить в популярные',id:'vdcpPop'},[h('option',{value:'',text:'Выберите категорию'})]);
popSel.addEventListener('change',function(){var v=+popSel.value;if(!v)return;post({action:'pop_add',cat_id:v},'Добавлено в популярные');setTimeout(function(){if(popSel.__vsCp)popSel.__vsCp.set('');},0);});
var popCard=card('Популярные',[popBox,h('label.vd-field',{style:'margin-top:10px'},[h('span',{text:'Добавить категорию'}),popSel])],{q:'cp_pop'});
var missControls=h('div.vd-row',{role:'group','aria-label':'Список слов без результата',style:'margin-bottom:10px'},[
missCurrent=btn('Текущие',function(){showHidden=false;paintMiss();},'.vd-btn--sm'),
missHidden=btn('Скрытые',function(){showHidden=true;paintMiss();},'.vd-btn--sm')
]);
var cards=[head,tryCard,popCard,card('Что ищут и не находят',[msg,missControls,missBox],{q:'cp_miss'}),card('Синонимы из админки',[h('div.vd-row',{style:'margin-bottom:10px'},[btn('Добавить синоним',function(){addDlg(null);},'.vd-btn--sm')]),synBox],{q:'cp_syn'})],wait=h('div.vd-mute',{text:'Загружаем…'}),shown=false;
box.appendChild(wait);
function add(b,list){list.forEach(function(x){if(x)b.appendChild(x);});}
function load(){req(API + '?action=get').then(paint).catch(function(e){if(U.errorBox)U.errorBox(shown?missBox:wait,e,load);else err(e);});}
function post(body,done){return req(API,{method:'POST',body:body}).then(function(j){paint(j);if(done)toast(done);return true;}).catch(function(e){err(e);return false;});}
function paint(j){
S=j||{};var t=S.tree||{};
clear(stats);add(stats,[tile('Категорий',String(t.n||0),'конечных ' +(t.leaf||0)),tile('Синонимов',String(t.syn||0),'базовых ' +(t.base_syn||0)+ ', из админки ' +(S.syn||[]).filter(function(s){return s.active;}).length),
tile('Не нашли',String((S.miss||[]).filter(function(m){return m.st==='new';}).length),'новых слов'),tile('Версия дерева',String(t.v||'—'),'обновляет бот')]);
if(S.picker&&W.VsCatPick&&W.VsCatPick.feed)W.VsCatPick.feed(S.picker);
else (S.syn||[]).forEach(function(s){if(s.active&&W.VsCatPick&&W.VsCatPick.syn)W.VsCatPick.syn(s.word,[s.cat_id]);});
paintMiss();paintSyn();paintPop();
if(!shown){shown=true;if(wait.parentNode)wait.parentNode.removeChild(wait);add(box,cards);fitPicker(trySel);fitPicker(popSel);}
}
function paintMiss(){
clear(missBox);
missCurrent.setAttribute('aria-pressed',String(!showHidden));
missHidden.setAttribute('aria-pressed',String(showHidden));
var rows=(showHidden?(S.miss_hidden||[]):(S.miss||[])).map(function(m){return m;});
missBox.appendChild(table([
{t:'Что набирали',f:function(m){return h('b',{text:m.q});}},
{t:'Раз',f:function(m){return String(m.n);}},
{t:'Последний раз, МСК',f:function(m){return when(m.at);}},
{t:'Предложение бота',f:function(m){return m.sg&&m.sg.length?h('span',null,m.sg.map(function(g,i){return h('span.vdcp-sg',{text:(i?' · ':'')+ g.path});})):h('span.vd-mute',{text:m.st==='done'?'добавлено':'пока нет'});}},
{t:'',f:function(m){
if(m.st==='hidden')return btn('Вернуть',function(){post({action:'miss_set',ids:[m.id],status:'new'},'Возвращено в текущие');},'.vd-btn--sm');
if(m.st==='done')return h('span.vd-mute',{text:'сделано'});
return h('span.vdcp-acts',{style:'display:inline-flex;gap:6px;align-items:center;flex-wrap:wrap'},[btn('Добавить синоним',function(){addDlg(m);},'.vd-btn--sm'),q('cp_add'),btn('Не нужно',function(){post({action:'miss_set',ids:[m.id],status:'hidden'},'Скрыто');},'.vd-btn--sm.vd-btn--ghost'),q('cp_hide')]);
}}
],rows,{empty:showHidden?'Скрытых слов нет.':'Слов без результата пока нет.',min:720}));
}
function paintSyn(){
clear(synBox);
synBox.appendChild(table([
{t:'Слово',f:function(s){return h('b',{text:s.word});}},
{t:'Категория',f:function(s){return s.path||('id ' + s.cat_id);}},
{t:'Добавлен, МСК',f:function(s){return when(s.at);}},
{t:'Работает',f:function(s){return U.sw?U.sw(!!s.active,'Синоним «' + s.word + '» работает',function(v,back){req(API,{method:'POST',body:{action:'syn_set',id:s.id,active:v?1:0}}).then(function(j){paint(j);toast(v?'Синоним включён':'Синоним выключен');}).catch(function(e){back(false);err(e);});}):(s.active?'да':'нет');}}
],S.syn||[],{empty:'Синонимов из админки пока нет. Базовый словарь ядра работает.',min:560}));
}
function paintPop(){
clear(popBox);var own=S.pop||[];
popBox.appendChild(h('p.vd-tx2',{style:'margin:0 0 8px',text:own.length?'Заданы здесь (по порядку):':'Не заданы — сейчас подсказчик показывает сам (по числу объявлений):'}));
var L=own.length?own:(S.pop_now||[]);
popBox.appendChild(h('ol',{style:'margin:0;padding-left:20px;line-height:1.8'},L.map(function(p){return h('li',null,[h('span',{text:p.path||('id ' + p.id)+ ' '}),own.length?btn('Убрать',function(){post({action:'pop_del',cat_id:p.id},'Убрано из популярных');},'.vd-btn--sm.vd-btn--ghost'):null]);})));
}
function addDlg(m){
var saving=false;
var w=input(m?m.q:'',{maxlength:'60','aria-label':'Слово или фраза',autocomplete:'off'});
var cs=h('select.vd-sel',{'data-vs-catpick':'any','aria-label':'Категория для синонима'},[h('option',{value:'',text:'Выберите категорию'})]);
if(m&&m.sg&&m.sg[0])cs.appendChild(h('option',{value:String(m.sg[0].id),text:m.sg[0].path})),cs.value=String(m.sg[0].id);
var body=h('div.vd-stack',null,[h('label.vd-field',null,[h('span',{text:'Слово (как набирают люди)'}),w]),h('label.vd-field',null,[h('span',{text:'Категория'}),cs]),
h('p.vd-help',{text:'Без цифр, почт и ссылок. Работает сразу после сохранения.'})]);
dialog('Добавить синоним',body,[{t:'Отмена'},{t:'Сохранить',main:true,fn:function(close){
if(saving)return false;
var submittedWord=w.value,submittedCat=cs.value;
var cleaned=submittedWord.replace(/\S+@\S+|https?:\/\/\S+|www\.\S+|\d+/gi,' ');
var word=W.VsCatPick?W.VsCatPick.norm(cleaned):cleaned.trim();
if(word.length<2){toast('Синоним — от 2 букв');w.focus();return false;}
if(!cs.value){toast('Выберите категорию');return false;}
saving=true;
post({action:'syn_add',word:word,cat_id:+submittedCat,from_miss:m?m.id:undefined},'Синоним «' + word + '» добавлен').then(function(ok){saving=false;if(ok&&w.value===submittedWord&&cs.value===submittedCat)close();});
return false;
}}]);
if(m&&m.sg&&m.sg[0]&&cs.__vsCp)cs.__vsCp.set(String(m.sg[0].id));
fitPicker(cs);
}
load();
}
var reg=VD.registerScreen||VD.screen;
reg('catpick',screen);
}
if(window.VSDashPlugins&&!Array.isArray(window.VSDashPlugins))window.VSDashPlugins.push(plug);
else if(window.VSDash&&window.VSDash.ui)plug(window.VSDash);
else(window.VSDashPlugins=window.VSDashPlugins||[]).push(plug);
})();
