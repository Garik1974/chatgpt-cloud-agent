"""Read-only AP-043 browser acceptance; caller owns the owner WebDriver.

Actual home/watchers responses are compared inside the browser. Reports contain
only counts, numeric aggregates and booleans. Fixtures are explicitly simulated.
No input values, records, cookies, response bodies or screenshots are exported.
"""
from __future__ import annotations
import json
import time
from pathlib import Path
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

HOME_URL = 'https://cc131013.tw1.ru/admin2/?s=shop_home'
_BOOT = r"""
(() => {
  'use strict';
  const mode=__MODE__, nativeFetch=window.fetch, xhrOpen=XMLHttpRequest.prototype.open,
    xhrSend=XMLHttpRequest.prototype.send, formSubmit=HTMLFormElement.prototype.submit,
    formRequest=HTMLFormElement.prototype.requestSubmit, beacon=navigator.sendBeacon;
  const xhrMeta=new WeakMap(), paths=new Set(['/api/v7/admin/dash-shop','/api/v7/admin-dash-shop.php','/admin2/api/dash-shop']);
  const actions=new Set(['home','watchers','orders','disputes','moder','sellers','reviews','flags','complaints']);
  const views=new Set(['','new','active','done','late','sus','shop','attn']);
  const codes=new Set(['SHOP_HOME_UNAVAILABLE','SHOP_WATCHERS_UNAVAILABLE','NAVIGATION_PROBE','NOT_FOUND','NOT_AVAILABLE','CODE_REQUIRED','FORBIDDEN','SERVER']);
  const allowedWatcher=['shop_watch','complaints_burst','review_guard'];
  const labels=['Ждут подтверждения','В работе у продавцов','В пути и к выдаче','Получены','Сроки продавцов','Возвраты и споры','Товары на проверке','Отзывы ждут решения','Рейтинг магазина','Жалобы магазина'];
  const guard={fetch:0,xhr:0,form:0,beacon:0};
  let blockedBrowserProtectionXHR=0;
  const kasperskyHost=h=>h==='kaspersky-labs.com'||h.endsWith('.kaspersky-labs.com');
  function knownProtectionStack(){
    const urls=[...String(new Error().stack||'').matchAll(/(?:https?:\/\/|chrome-extension:\/\/)[^\s)]+/g)];
    if(!urls.length)return false;
    return urls.every(m=>{try{const u=new URL(m[0]);return u.protocol==='https:'&&u.origin!==location.origin&&kasperskyHost(u.hostname.toLowerCase());}catch(_){return false;}});
  }
  let home=null,watchers=null,hs=0,ws=0,hc=0,wc=0,hm=0,wm=0,hp=0,wp=0,parseErrors=0,networkErrors=0;
  let releaseRetry=false, retryButton=null, retryListener=null;
  const homeStatuses={ok:0,unavailable:0,other:0}, watcherStatuses={ok:0,unavailable:0,other:0};
  let navigationOnly=false, navSuppressed=0, lastAction='', lastView='', lastReadStatus=0;
  function metadata(input,init) {
    try {
      const method=String(init?.method || input?.method || 'GET').toUpperCase();
      const u=new URL(typeof input==='string'?input:input.url,location.href);
      const action=u.searchParams.get('action')||'';
      return {method,shop:u.origin===location.origin&&paths.has(u.pathname),action,
        browserProtection:method==='POST'&&u.protocol==='https:'&&u.origin!==location.origin&&kasperskyHost(u.hostname.toLowerCase()),
        view:views.has(u.searchParams.get('view')||'')?(u.searchParams.get('view')||''):'OTHER',
        unsafe:!['GET','HEAD'].includes(method)||/^(export|download|mail|send|save|delete|remove|publish|read)$/.test(action)};
    } catch(_) { return {method:'OTHER',shop:false,unsafe:true}; }
  }
  const onSubmit=e=>{guard.form++;e.preventDefault();e.stopImmediatePropagation();};
  document.addEventListener('submit',onSubmit,true);
  HTMLFormElement.prototype.submit=function(){guard.form++;};
  if(formRequest)HTMLFormElement.prototype.requestSubmit=function(){guard.form++;};
  navigator.sendBeacon=function(){guard.beacon++;return false;};
  XMLHttpRequest.prototype.open=function(method,url){xhrMeta.set(this,metadata(String(url),{method}));return xhrOpen.apply(this,arguments);};
  XMLHttpRequest.prototype.send=function(){
    const m=xhrMeta.get(this);
    if(m?.unsafe){
      guard.xhr++;
      if(m.browserProtection===true&&knownProtectionStack())blockedBrowserProtectionXHR++;
      throw new DOMException('READ_ONLY_TEST_BLOCK','SecurityError');
    }
    return xhrSend.apply(this,arguments);
  };
  function error(code,message){return new Response(JSON.stringify({error:{code,message}}),{status:503,headers:{'Content-Type':'application/json'}});}
  function fakeWatchers(){return {items:[
    {code:'shop_watch',t:'Сторож сроков магазина',lamp:'wait',s:'Ждёт первого запуска',when:'каждую минуту',p:'55'},
    {code:'complaints_burst',t:'Счётчик всплеска жалоб',lamp:'wait',s:'Ждёт первого запуска',when:'каждые 10 минут',p:'59'},
    {code:'review_guard',t:'Проверка отзывов магазина',lamp:'wait',s:'Ждёт первого запуска',when:'при каждом отзыве + ночью',p:'55'}]};}
  function fakeHome(){return {stage:mode==='nonzero'?3:2,c:{o:{new:0,awaiting_payment:0,confirmed:0,packed:0,shipped:0,ready:0,done:0,cancelled:0},lateConfirm:0,lateShip:0,disp:0,dispLate:0,moder:0,revQ:0,cmp:0,cmpLate:0,sel:0},rating:{avg:mode==='nonzero'?4.3:0,rev30:0,sus:0},funnel:[['Оформлено',0],['Подтверждено продавцом',0],['Передано в доставку / к выдаче',0],['Получено покупателем',0],['Возврат или спор',0]],tasks:[],problem:[],watchers:fakeWatchers().items};}
  window.fetch=function(input,init){
    const m=metadata(input,init);
    if(m.unsafe){guard.fetch++;return Promise.reject(new Error('READ_ONLY_TEST_BLOCK'));}
    if(!m.shop)return nativeFetch.apply(this,arguments);
    lastAction=actions.has(m.action)?m.action:'OTHER';lastView=m.view;
    if(navigationOnly&&!['home','watchers'].includes(m.action)){
      navSuppressed++;return Promise.resolve(error('NAVIGATION_PROBE','Данные целевого модуля не запрашиваются в проверке навигации.'));
    }
    if(!['home','watchers'].includes(m.action)){
      lastReadStatus=0;
      return nativeFetch.apply(this,arguments).then(r=>{lastReadStatus=r.status;return r;});
    }
    const isHome=m.action==='home';if(isHome){hm++;hp++;}else{wm++;wp++;}
    let promise;
    if(mode==='real')promise=nativeFetch.apply(this,arguments);
    else if(mode==='unavailable_until_retry'&&isHome&&!releaseRetry)promise=Promise.resolve(error('SHOP_HOME_UNAVAILABLE','Сводка магазина временно недоступна. Повторите попытку позже.'));
    else if(mode==='watchers_unavailable'&&!isHome)promise=Promise.resolve(error('SHOP_WATCHERS_UNAVAILABLE','Наблюдатели магазина временно недоступны. Повторите попытку позже.'));
    else promise=Promise.resolve(new Response(JSON.stringify(isHome?fakeHome():fakeWatchers()),{status:200,headers:{'Content-Type':'application/json'}}));
    return promise.then(async r=>{
      let data=null;try{data=await r.clone().json();}catch(_){parseErrors++;}
      if(isHome){home=data;hs=r.status;hc++;hp--;}else{watchers=data;ws=r.status;wc++;wp--;}
      (isHome?homeStatuses:watcherStatuses)[r.status===200?'ok':r.status===503?'unavailable':'other']++;
      return r;
    },e=>{networkErrors++;if(isHome)hp--;else wp--;throw e;});
  };
  const number=x=>(typeof x==='number'||typeof x==='string')&&x!==''&&Number.isFinite(Number(x))?Number(x):null;
  const visibleNumber=e=>e?number(e.textContent.replace(/\s/g,'').replace(',','.')):null;
  const directText=e=>e?[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join(''):'';
  const noMoney=s=>String(s??'').replace(/\d[\d\s\u00a0.,]*\s?(₽|руб\.?|р\.|коп\.?)/gi,'[сумма — в «Финансах»]');
  const code=j=>j?.error?.code?(codes.has(j.error.code)?j.error.code:'OTHER'):'';
  function snapshot(){
    const root=document.querySelector('[data-vd-root]'),content=document.getElementById('vdContent');
    const card=t=>[...(content?.querySelectorAll('section.vd-card')||[])].find(c=>c.querySelector('h2')?.textContent===t);
    const h=home&&!home.error?home:{},c=h.c||{},o=c.o||{},r=h.rating||{};
    const nums=['lateConfirm','lateShip','disp','dispLate','moder','revQ','cmp','cmpLate','sel'];
    const orderKeys=['new','awaiting_payment','confirmed','packed','shipped','ready','done','cancelled'];
    const shape=nums.every(k=>number(c[k])!==null)&&orderKeys.every(k=>number(o[k])!==null)&&['avg','rev30','sus'].every(k=>number(r[k])!==null)&&[h.funnel,h.tasks,h.problem].every(Array.isArray)&&number(h.stage)!==null;
    const expected=[number(o.new),number(o.confirmed)+number(o.packed),number(o.shipped)+number(o.ready),number(o.done),number(c.lateShip)+number(c.lateConfirm),number(c.disp),number(c.moder),number(c.revQ),number(r.avg),number(c.cmp)];
    const tiles=[...(content?.querySelectorAll('.vds-tiles .vd-tile')||[])];
    const tileValues=tiles.map(t=>visibleNumber(t.querySelector('.vd-tile__v')));
    const funnel=[...(card('Воронка заказа')?.querySelectorAll('.vds-fun__r')||[])];
    const taskRows=[...(card('Задачи на сегодня')?.querySelectorAll('ul.vd-list > li')||[])];
    const problemRows=[...(card('Проблемные продавцы')?.querySelectorAll('ul.vd-list > li')||[])];
    const wsRows=[...(card('Боты-наблюдатели')?.querySelectorAll('.vds-watch__r')||[])];
    const wItems=Array.isArray(watchers?.items)?watchers.items.filter(x=>allowedWatcher.includes(x.code)):[];
    const stageValue=h.stage!=null&&Number.isFinite(Number(h.stage))?String(h.stage):'не определён';
    const stageText='Текущий этап магазина: '+stageValue+'. Условия этапа и выключатели — в разделе «Этапы и выключатели».';
    const stageNode=card('Этап магазина')?.querySelector('p.vd-tx2');
    const memo=document.querySelector('.vds-memo');
    const note=content?.querySelector('.vd-note--bad');
    const retry=[...(note?.querySelectorAll('button')||[])].filter(b=>b.textContent.trim()==='Повторить');
    const query=new URLSearchParams(location.search),screen=query.get('s')||'today';
    const routeAllowed=['shop_home','shop_orders','shop_flags','map'];
    return {simulated:mode!=='real',owner:!!(root&&root.dataset.role==='owner'&&!root.dataset.viewas),
      route_ok:location.origin==='https://cc131013.tw1.ru'&&location.pathname==='/admin2/',screen:routeAllowed.includes(screen)?screen:'OTHER',
      ready:document.readyState==='complete',home_status:hs,watchers_status:ws,home_code:code(home),watchers_code:code(watchers),
      home_calls:hc,watchers_calls:wc,home_matched:hm,watchers_matched:wm,
      home_status_counts:{...homeStatuses},watcher_status_counts:{...watcherStatuses},retry_released:releaseRetry,
      pending:hp+wp,parse_errors:parseErrors,network_errors:networkErrors,guard:{...guard},
      blocked_browser_protection:{xhr:blockedBrowserProtectionXHR,provider:'kaspersky',all_unsafe_requests_blocked:true},
      schema_valid:shape,api_stage:number(h.stage),api_rating:number(r.avg),tile_count:tiles.length,
      tile_values:tileValues,tiles_match:shape&&tileValues.length===10&&expected.every((v,i)=>v===tileValues[i]),
      tile_labels_match:tiles.length===10&&tiles.every((t,i)=>directText(t.querySelector('.vd-tile__l')).trim()===labels[i]),
      headings_match:['Воронка заказа','Задачи на сегодня','Проблемные продавцы','Боты-наблюдатели','Этап магазина'].every(t=>!!card(t)),
      funnel_count:funnel.length,funnel_match:Array.isArray(h.funnel)&&funnel.length===h.funnel.length&&h.funnel.every((x,i)=>funnel[i].querySelector('span')?.textContent===x[0]&&visibleNumber(funnel[i].querySelector('b'))===number(x[1])),
      task_count:taskRows.length,task_match:Array.isArray(h.tasks)&&taskRows.length===h.tasks.length&&h.tasks.every((x,i)=>taskRows[i].querySelector('span.vd-sp')?.textContent===noMoney(x.t)),
      problem_count:problemRows.length,problem_match:Array.isArray(h.problem)&&problemRows.length===h.problem.length&&h.problem.every((x,i)=>problemRows[i].querySelector('.vds-t1')?.textContent===x.name),
      watcher_count:wsRows.length,watchers_match:ws===200&&wsRows.length===wItems.length&&wItems.every((x,i)=>wsRows[i].querySelector('b')?.textContent===x.t&&wsRows[i].querySelector('.vd-lamp')?.classList.contains('vd-lamp--'+x.lamp)&&directText(wsRows[i].querySelector('span:not(.vd-lamp)'))===noMoney(x.s)),
      watcher_first_run_count:wItems.filter(x=>x.s==='Ждёт первого запуска').length,
      watcher_unavailable_notice:!!card('Боты-наблюдатели')?.textContent.includes('Наблюдатели недоступны — смотрите «Все боты».'),
      stage_exact:!!stageNode&&stageNode.textContent===stageText,
      funnel_note_exact:card('Воронка заказа')?.querySelector('p.vds-law')?.textContent==='Конверсия считается по количеству заказов за 30 дней, не по денежным суммам.',
      memo_open:!!memo,memo_stage_match:!!memo&&memo.textContent.includes(stageText)&&!memo.textContent.includes('Сейчас — этап 2'),
      error_visible:!!note,error_message_exact:note?.querySelector('span')?.textContent==='Сводка магазина временно недоступна. Повторите попытку позже.',retry_count:retry.length,
      disabled:!!content?.querySelector('[data-module-disabled]'),last_action:lastAction,last_view:lastView,last_read_status:lastReadStatus,
      target_list_present:!!content?.querySelector('.vds-list table.vd-table'),nav_suppressed:navSuppressed};
  }
  window.__shopHomeCheck={snapshot,navigationOnly(value){navigationOnly=!!value;},armRetry(button){
    if(mode!=='unavailable_until_retry'||!(button instanceof HTMLButtonElement)||!button.isConnected||
      !button.closest('#vdContent .vd-note--bad')||button.textContent.trim()!=='Повторить')return false;
    if(retryButton&&retryListener)retryButton.removeEventListener('click',retryListener,true);
    retryButton=button;retryListener=event=>{if(event.isTrusted)releaseRetry=true;};
    button.addEventListener('click',retryListener,{capture:true,once:true});return true;
  },restore(){
    if(retryButton&&retryListener)retryButton.removeEventListener('click',retryListener,true);
    window.fetch=nativeFetch;XMLHttpRequest.prototype.open=xhrOpen;XMLHttpRequest.prototype.send=xhrSend;
    HTMLFormElement.prototype.submit=formSubmit;if(formRequest)HTMLFormElement.prototype.requestSubmit=formRequest;
    navigator.sendBeacon=beacon;document.removeEventListener('submit',onSubmit,true);home=watchers=null;delete window.__shopHomeCheck;
  }};
})();
"""


def run_shop_home_checks(driver, out):
    directory=Path(out); directory.mkdir(parents=True,exist_ok=True)
    report={'schema':'viksale-shop-home-acceptance/v1','stage_id':'AP-043','ok':False,
            'real':{},'simulated':{},'checks':[],'javascript_errors':0,
            'scope':'Overview reads only; linked modules and business actions are not accepted'}
    wait=WebDriverWait(driver,10,poll_frequency=0.1); started=time.monotonic()
    original=driver.get_window_rect(); script_ids=[]; active=None; mobile=False; phase='initial'; failed=False

    def ensure(value,name):
        if not value: raise AssertionError(name)
        report['checks'].append(name)

    def snapshot():
        return driver.execute_script('return window.__shopHomeCheck ? window.__shopHomeCheck.snapshot() : null;')

    def until(predicate):
        def poll(d):
            state=snapshot(); return state if state and predicate(state) else False
        return wait.until(poll)

    def guard_ok(state):
        guard=state['guard']; protection=state.get('blocked_browser_protection',{})
        classified=protection.get('xhr')
        ensure(type(classified) is int and classified>=0
               and protection.get('provider')=='kaspersky'
               and protection.get('all_unsafe_requests_blocked') is True
               and guard.get('xhr')==classified
               and all(guard.get(key)==0 for key in ('fetch','form','beacon')),
               'no_site_or_unknown_outgoing_actions_'+phase)

    def errors():
        report['javascript_errors']+=sum(x.get('level')=='SEVERE' and x.get('source')=='javascript' for x in driver.get_log('browser'))

    def install(mode):
        nonlocal active
        if active:
            driver.execute_cdp_cmd('Page.removeScriptToEvaluateOnNewDocument',{'identifier':active});script_ids.remove(active)
        active=driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument',{'source':_BOOT.replace('__MODE__',json.dumps(mode))})['identifier'];script_ids.append(active)
        driver.get(HOME_URL)

    def healthy():
        state=until(lambda s:s['ready'] and s['pending']==0 and (s['error_visible'] or
            (s['tiles_match'] and s['tile_labels_match'] and s['watchers_calls']>=1 and
             (s['watchers_match'] or s['watcher_unavailable_notice']))))
        guard_ok(state)
        for name,condition in {
            'owner_home':state['owner'] and state['route_ok'] and state['screen']=='shop_home',
            'home_and_watchers_200':state['home_status']==200 and state['watchers_status']==200,
            'api_schema':state['schema_valid'], 'tiles_exact':state['tiles_match'] and state['tile_labels_match'],
            'headings':state['headings_match'],'funnel_exact':state['funnel_match'],'tasks_exact':state['task_match'],
            'problems_exact':state['problem_match'],'watchers_exact':state['watchers_match'],
            'stage_truthful':state['stage_exact'] and state['funnel_note_exact'],
            'no_unavailable':not state['disabled'] and not state['error_visible'],
            'responses_parse':state['parse_errors']==0 and state['network_errors']==0}.items(): ensure(condition,phase+'_'+name)
        return state

    def click(button):
        driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});",button)
        wait.until(lambda d:d.execute_script("""
            const e=arguments[0],r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
            if(!r.width||!r.height||x<0||y<0||x>=innerWidth||y>=innerHeight)return false;
            const top=document.elementFromPoint(x,y);return top===e||!!(top&&e.contains(top));
        """,button));button.click()

    def text_button(selector,text):
        matches=[b for b in driver.find_elements(By.CSS_SELECTOR,selector) if b.text.strip()==text]
        ensure(len(matches)==1,'unique_control_'+phase);return matches[0]

    def memo():
        click(text_button('#vdContent .vds-head button','Как работает магазин'))
        state=until(lambda s:s['memo_open']);ensure(state['memo_stage_match'],'memo_stage_'+phase);guard_ok(state)
        click(text_button('.vd-dlg .vd-dlg__f button','Понятно'))
        until(lambda s:not s['memo_open'])

    def viewport(name):
        state=driver.execute_script("""
            const d=document.documentElement,b=document.body,c=document.getElementById('vdContent');
            const boxes=[...c.querySelectorAll('.vds-tiles,.vds-g2,.vd-card')].map(e=>e.getBoundingClientRect());
            return {width:innerWidth,client:d.clientWidth,scroll:Math.max(d.scrollWidth,b.scrollWidth),
              boxes_inside:boxes.every(r=>r.left>=-1&&r.right<=innerWidth+1)};
        """)
        ensure(state['scroll']<=state['client']+1 and state['boxes_inside'],name+'_no_body_overflow')
        if name=='mobile':ensure(state['width']==390,'mobile_width_390')
        report['real'][name+'_viewport']=state

    try:
        driver.get_log('browser');driver.set_window_size(1440,1050)
        phase='real_home';install('real');report['real']['home']=healthy();memo()
        phase='desktop';viewport('desktop')
        phase='mobile';driver.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':True});mobile=True;viewport('mobile')
        driver.execute_cdp_cmd('Emulation.clearDeviceMetricsOverride',{});mobile=False
        report['real']['navigation']=[]
        # Orders list GET has no manager allocation, notifications or write path.
        for tile_index,view in [(0,'new'),(3,'done')]:
            phase='native_orders_'+view
            click(driver.find_elements(By.CSS_SELECTOR,'#vdContent .vds-tiles .vd-tile')[tile_index])
            state=until(lambda s:s['route_ok'] and s['screen']=='shop_orders' and s['last_action']=='orders' and s['last_view']==view and s['last_read_status']>0 and (s['target_list_present'] or s['error_visible']))
            guard_ok(state);ensure(state['last_read_status']==200 and not state['error_visible'],'read_only_orders_target_opened_'+view)
            report['real']['navigation'].append({'route_matches':True,'requested_view':view,'native_click':True,'target_get_status':state['last_read_status'],'linked_module_acceptance':False})
            errors();driver.get(HOME_URL);healthy()
        # The flags endpoint may allocate manager labels in existing code. Observe
        # the real button/route, but suppress target data as a labelled UI probe.
        phase='native_stage_route_probe'
        driver.execute_script('window.__shopHomeCheck.navigationOnly(true);')
        click(text_button('#vdContent button','Этапы и выключатели'))
        state=until(lambda s:s['route_ok'] and s['screen']=='shop_flags' and s['last_action']=='flags' and s['nav_suppressed']>0)
        guard_ok(state);report['simulated']['stage_navigation']={'native_click':True,'route_matches':True,'target_get_suppressed':True,'linked_module_acceptance':False}
        errors()
        phase='simulated_empty';install('empty');state=healthy()
        ensure(state['tile_values']==[0]*10 and state['task_count']==0 and state['problem_count']==0,'empty_zero_counts_no_records')
        report['simulated']['empty']=state
        phase='simulated_nonzero';install('nonzero');state=healthy();memo()
        ensure(state['api_rating']==4.3 and state['tile_values'][8]==4.3 and state['api_stage']==3,'controlled_fractional_rating_and_stage_3')
        report['simulated']['nonzero']=state
        phase='simulated_503';install('unavailable_until_retry')
        unavailable=until(lambda s:s['ready'] and s['pending']==0 and s['error_visible'] and s['retry_count']==1)
        ensure(unavailable['home_status']==503 and unavailable['home_code']=='SHOP_HOME_UNAVAILABLE' and unavailable['error_message_exact'] and unavailable['tile_count']==0,'503_is_visible_not_successful_zero')
        ensure(unavailable['simulated'] and not unavailable['retry_released'] and unavailable['home_matched']>=1 and
               unavailable['home_calls']==unavailable['home_matched']==unavailable['home_status_counts']['unavailable'] and
               unavailable['home_status_counts']['ok']==0,'503_persists_until_native_retry')
        guard_ok(unavailable);report['simulated']['unavailable']=unavailable
        phase='native_retry';button=text_button('#vdContent .vd-note--bad button','Повторить')
        ensure(driver.execute_script('return window.__shopHomeCheck.armRetry(arguments[0]);',button),'retry_armed_for_native_click')
        click(button)
        until(lambda s:s['home_matched']>unavailable['home_matched'] and s['home_calls']>unavailable['home_calls'] and
              s['pending']==0 and s['retry_released'] and s['home_status']==200 and
              s['home_status_counts']['ok']>unavailable['home_status_counts']['ok'] and
              not s['error_visible'] and s['tiles_match'] and s['watchers_status']==200 and s['watchers_match'])
        state=healthy()
        ensure(state['simulated'] and state['home_matched']==unavailable['home_matched']+1 and
               state['home_calls']==unavailable['home_calls']+1 and
               state['home_status_counts']['unavailable']==unavailable['home_status_counts']['unavailable'] and
               state['home_status_counts']['ok']==unavailable['home_status_counts']['ok']+1,
               'retry_performs_one_new_simulated_home_get');report['simulated']['retry']=state
        phase='simulated_watchers_unavailable';install('watchers_unavailable')
        state=until(lambda s:s['ready'] and s['pending']==0 and s['home_status']==200 and s['watchers_status']==503 and s['watcher_unavailable_notice'])
        ensure(state['tiles_match'] and state['watcher_count']==0 and state['watchers_code']=='SHOP_WATCHERS_UNAVAILABLE','watchers_failure_is_not_healthy_lamps')
        guard_ok(state);report['simulated']['watchers_unavailable']=state
        errors();ensure(report['javascript_errors']==0,'no_shop_home_javascript_errors');report['ok']=True
    except Exception as exc:
        failed=True;report.update(ok=False,error_phase=phase,error_type=type(exc).__name__)
        if isinstance(exc,AssertionError):report['failed_check']=str(exc)
        try:report['failure_state']=snapshot();errors()
        except Exception as diagnostic:report['diagnostic_error_type']=type(diagnostic).__name__
    finally:
        cleanup=[]
        try:driver.execute_script('if(window.__shopHomeCheck)window.__shopHomeCheck.restore();')
        except Exception as exc:cleanup.append(type(exc).__name__)
        for identifier in list(script_ids):
            try:driver.execute_cdp_cmd('Page.removeScriptToEvaluateOnNewDocument',{'identifier':identifier});script_ids.remove(identifier)
            except Exception as exc:cleanup.append(type(exc).__name__)
        try:
            if mobile:driver.execute_cdp_cmd('Emulation.clearDeviceMetricsOverride',{})
            driver.set_window_rect(**original);driver.get(HOME_URL)
            wait.until(lambda d:d.execute_script("""
                const r=document.querySelector('[data-vd-root]');return document.readyState==='complete'&&r&&
                    r.dataset.role==='owner'&&!r.dataset.viewas&&!window.__shopHomeCheck&&new URLSearchParams(location.search).get('s')==='shop_home';
            """));report['fixture_removed_and_real_home_reloaded']=True
        except Exception as exc:cleanup.append(type(exc).__name__);report['fixture_removed_and_real_home_reloaded']=False
        report['cleanup_error_count']=len(cleanup)
        if cleanup:failed=True;report['ok']=False;report['cleanup_error_types']=sorted(set(cleanup))
        report['elapsed_seconds']=round(time.monotonic()-started,2)
        (directory/'shop_home_acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    if failed:raise AssertionError('shop_home_acceptance_failed_at_'+report.get('error_phase','cleanup')) from None
    return report
