"""AP001 read-only native Today acceptance in caller-owned existing driver.

No SDK, driver creation, queue publication, business writes, mail/code actions,
profile rows, raw API payload, cookies, headers, or financial amounts in output.
Normal GET handlers may update their existing service cache/rate records.
The caller owns source preflight/readback, backup/install, browser profile/quit.
"""

import hashlib
import json
import re
import time
import types
from pathlib import Path


SITE = "https://cc131013.tw1.ru"
MENU_PIN = (78042, "d79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d")
SUPPORT_PIN = (64835, "b999ecf240260f1e77fb00e05bd6fd3b4104565ad9e0c4d538d1e371bcbb69b5")
OBSERVE_JS = "\n(() => {\n  'use strict';\n  if(window.__ap001Observe)return;\n  const originalSet=window.setInterval, originalClear=window.clearInterval,\n        originalFormat=Date.prototype.toLocaleTimeString;\n  const timers=new Map();\n  const clockSamples=[];\n  let trustedClicks=0, untrustedClicks=0, trustedChanges=0,\n      hiddenTransitions=0, visibleTransitions=0, clockCalls=0, clock=null;\n  // Inspect only the first actual URL caller frame; keep query versions.\n  // Stack text is discarded and never copied to a snapshot/report.\n  function coreCaller(stack){\n    for(const token of String(stack||'').match(/\\bhttps?:\\/\\/[^\\s)]+/g)||[]){\n      try{\n        const caller=new URL(token.replace(/:\\d+:\\d+$/,''));\n        return caller.origin===location.origin&&caller.pathname==='/admin2/assets/vs-dash.min.js';\n      }catch(_){}\n    }\n    return false;\n  }\n  window.setInterval=function(callback, delay, ...args) {\n    const core=coreCaller(new Error().stack);\n    const record={ms:Number(delay),core,active:true,ticks:0,hiddenTicks:0};\n    const wrapped=typeof callback==='function'?function(...values){\n      record.ticks++;if(document.hidden)record.hiddenTicks++;\n      return callback.apply(this,values);\n    }:callback;\n    const id=originalSet.call(this,wrapped,delay,...args);timers.set(id,record);return id;\n  };\n  window.clearInterval=function(id){\n    const record=timers.get(id);if(record)record.active=false;\n    return originalClear.call(this,id);\n  };\n  Date.prototype.toLocaleTimeString=function(locale,options){\n    const result=originalFormat.apply(this,arguments);\n    if(!coreCaller(new Error().stack)||locale!=='ru-RU'||!options||options.timeZone!=='Europe/Moscow')return result;\n    clockCalls++;\n    clock={locale:locale==='ru-RU'?'ru-RU':'OTHER',\n      explicit_zone:options&&options.timeZone==='Europe/Moscow'?'Europe/Moscow':'OTHER',\n      text:/^\\d{1,2}:\\d{2}:\\d{2}$/.test(result)?result:'OTHER'};\n    clockSamples.push({...clock});if(clockSamples.length>4)clockSamples.shift();\n    return result;\n  };\n  document.addEventListener('click',e=>{\n    if(!e.target.closest||!e.target.closest('#vdContent,#vdSide,#vdTop'))return;\n    if(e.isTrusted)trustedClicks++;else untrustedClicks++;\n  },true);\n  document.addEventListener('change',e=>{if(e.isTrusted&&e.target.closest('#vdContent'))trustedChanges++;},true);\n  document.addEventListener('visibilitychange',()=>{\n    if(document.hidden)hiddenTransitions++;else visibleTransitions++;\n  });\n  window.__ap001Observe={snapshot(){\n    const all=[...timers.values()], core20=all.filter(t=>t.core&&t.ms===20000),\n          active=core20.filter(t=>t.active), state=window.VSDash?.state;\n    const nativeState=(state?.timers||[]).map(id=>timers.get(id));\n    return {core20_created:core20.length,core20_active:active.length,\n      core20_cleared:core20.filter(t=>!t.active).length,\n      core20_ticks:core20.reduce((n,t)=>n+t.ticks,0),\n      core20_hidden_ticks:core20.reduce((n,t)=>n+t.hiddenTicks,0),\n      active20_min_ticks:active.length?Math.min(...active.map(t=>t.ticks)):null,\n      core30_active:all.filter(t=>t.core&&t.ms===30000&&t.active).length,\n      other20_active:all.filter(t=>!t.core&&t.ms===20000&&t.active).length,\n      state_timer_count:nativeState.length,\n      state_active_core20:nativeState.filter(t=>t?.core&&t.active&&t.ms===20000).length,\n      state_timer_unique:new Set(state?.timers||[]).size===nativeState.length,\n      live:state?.live===true,hidden:document.hidden,hidden_transitions:hiddenTransitions,\n      visible_transitions:visibleTransitions,trusted_clicks:trustedClicks,\n      untrusted_clicks:untrustedClicks,trusted_changes:trustedChanges,\n      clock_calls:clockCalls,clock,clock_samples:clockSamples.map(item=>({...item})),\n      default_timezone:['UTC','Europe/Moscow'].includes(Intl.DateTimeFormat().resolvedOptions().timeZone)?Intl.DateTimeFormat().resolvedOptions().timeZone:'OTHER'};\n  }};\n})();\n"
API_JS = "/* AP001 live acceptance observer. Install after the R5 fetch guard and before\n * page scripts. No requests are initiated here; original fetch responses and\n * network rejections pass through. Only exact configured Today GETs are parsed.\n * Success means HTTP ok plus a valid aggregate projection. failures includes\n * HTTP/API/schema failures, network rejection and clone/JSON parse failure;\n * parse_failures is the subset for clone/JSON failure. last_seq is the request\n * ordinal of the last delivered Today response (not necessarily monotonic when\n * responses arrive out of order). No raw payload is retained in observer state.\n */\n(function () {\n  'use strict';\n\n  if (Object.prototype.hasOwnProperty.call(window, '__ap001Live')) {\n    throw new Error('ap001_live_observer_already_installed');\n  }\n  var originalFetch = window.fetch;\n  if (typeof originalFetch !== 'function') {\n    throw new Error('ap001_live_fetch_unavailable');\n  }\n  var statusKeys = [\n    'online', 'reg_today', 'users_in_today', 'avg_time_sec', 'ads_today',\n    'ads_moder', 'ads_by_hour', 'suspicious', 'clicks', 'orders_today', 'problems'\n  ];\n  var valueKeys = [\n    'online_total', 'online_guests', 'online_users', 'reg_today',\n    'users_in_today', 'avg_time_sec', 'ads_today', 'ads_moder',\n    'clicks_total', 'orders_today', 'problems_count'\n  ];\n  var counts = {\n    today_started: 0, today_completed: 0, inflight: 0,\n    successes: 0, failures: 0, parse_failures: 0, badges_reads: 0,\n    api_config_valid: false, last_seq: 0\n  };\n  var lastProjection = null;\n\n  function record(value) {\n    return value !== null && typeof value === 'object' && !Array.isArray(value);\n  }\n\n  function countValue(value) {\n    return typeof value === 'number' && Number.isFinite(value) &&\n      Number.isInteger(value) && value >= 0;\n  }\n\n  function emptyProjection() {\n    var values = {}, status = {};\n    valueKeys.forEach(function (key) { values[key] = null; });\n    statusKeys.forEach(function (key) { status[key] = 'INVALID'; });\n    return {valid: false, values: values, status: status, hours: null,\n      avg_note_present: false};\n  }\n\n  function project(body) {\n    var result = emptyProjection();\n    if (!record(body) || body.error) return result;\n    var valid = true;\n    var online = record(body.online) ? body.online : {};\n    var clicks = record(body.clicks) ? body.clicks : {};\n    var status = record(body.data_status) ? body.data_status : {};\n    function nullable(key, value) {\n      if (value === null || countValue(value)) result.values[key] = value;\n      else valid = false;\n    }\n    nullable('online_total', online.total);\n    nullable('online_guests', online.guests);\n    nullable('online_users', online.users);\n    nullable('reg_today', body.reg_today);\n    nullable('users_in_today', body.users_in_today);\n    nullable('avg_time_sec', body.avg_time_sec);\n    nullable('ads_today', body.ads_today);\n    nullable('ads_moder', body.ads_moder);\n    nullable('clicks_total', clicks.total);\n    nullable('orders_today', body.orders_today);\n    // The server can retain confirmed partial problems when its status is\n    // unavailable. Only length is copied; entries are never traversed.\n    if (Array.isArray(body.problems)) result.values.problems_count = body.problems.length;\n    else valid = false;\n    statusKeys.forEach(function (key) {\n      if (status[key] === 'ok' || status[key] === 'unavailable') result.status[key] = status[key];\n      else valid = false;\n    });\n    if (body.ads_by_hour === null) result.hours = null;\n    else if (Array.isArray(body.ads_by_hour) && body.ads_by_hour.length === 24 &&\n             body.ads_by_hour.every(countValue)) result.hours = body.ads_by_hour.slice();\n    else valid = false;\n    result.avg_note_present = typeof body.avg_note === 'string' && body.avg_note.trim().length > 0;\n    result.valid = valid;\n    return result;\n  }\n\n  function configuredAPI() {\n    counts.api_config_valid = false;\n    try {\n      var root = document.querySelector('[data-vd-root]');\n      if (!root) return null;\n      var raw = root.getAttribute('data-api');\n      if (typeof raw !== 'string' || raw.length === 0) return null;\n      var api = new URL(raw, location.href);\n      if (api.origin !== location.origin || api.username || api.password || api.search || api.hash ||\n          (api.pathname !== '/admin2/api/dash' && api.pathname !== '/api/v7/admin/dash')) return null;\n      counts.api_config_valid = true;\n      return api;\n    } catch (_) {\n      return null;\n    }\n  }\n\n  function classify(input, init) {\n    try {\n      // The configured branch is resolved at request time, not at preload;\n      // the root element can be absent while the document is being created.\n      var api = configuredAPI();\n      if (!api) return null;\n      var method = 'GET', raw;\n      if (typeof input === 'string') raw = input;\n      else if (typeof Request === 'function' && input instanceof Request) {\n        raw = input.url; method = input.method;\n      } else if (input instanceof URL) raw = input.href;\n      else return null;\n      if (init && init.method !== undefined) {\n        if (typeof init.method !== 'string') return null;\n        method = init.method;\n      }\n      if (typeof method !== 'string' || method.toUpperCase() !== 'GET') return null;\n      var requested = new URL(raw, location.href);\n      if (requested.origin !== api.origin || requested.pathname !== api.pathname ||\n          requested.username || requested.password || requested.hash) return null;\n      var actions = requested.searchParams.getAll('action');\n      if (actions.length !== 1) return null;\n      return actions[0] === 'today' || actions[0] === 'badges' ? actions[0] : null;\n    } catch (_) {\n      // Observation must not alter native fetch validation or exception data.\n      return null;\n    }\n  }\n\n  function finish(sequence, projection, successful, parseFailed) {\n    counts.today_completed += 1;\n    counts.inflight -= 1;\n    counts.last_seq = sequence;\n    if (successful) counts.successes += 1;\n    else counts.failures += 1;\n    if (parseFailed) counts.parse_failures += 1;\n    lastProjection = projection;\n  }\n\n  function snapshot() {\n    configuredAPI();\n    var output = {};\n    Object.keys(counts).forEach(function (key) { output[key] = counts[key]; });\n    output.last_projection = null;\n    if (lastProjection) {\n      var copy = emptyProjection();\n      copy.valid = lastProjection.valid;\n      valueKeys.forEach(function (key) { copy.values[key] = lastProjection.values[key]; });\n      statusKeys.forEach(function (key) { copy.status[key] = lastProjection.status[key]; });\n      copy.hours = lastProjection.hours === null ? null : lastProjection.hours.slice();\n      copy.avg_note_present = lastProjection.avg_note_present;\n      output.last_projection = copy;\n    }\n    return output;\n  }\n\n  window.fetch = function (input, init) {\n    var kind = classify(input, init);\n    if (kind === 'badges') counts.badges_reads += 1;\n    if (kind !== 'today') return originalFetch.apply(this, arguments);\n    counts.today_started += 1;\n    counts.inflight += 1;\n    var sequence = counts.today_started;\n    var originalPromise;\n    try {\n      originalPromise = originalFetch.apply(this, arguments);\n    } catch (networkError) {\n      finish(sequence, emptyProjection(), false, false);\n      throw networkError;\n    }\n    return originalPromise.then(function (response) {\n      var parsed;\n      try {\n        parsed = response.clone().json();\n      } catch (_) {\n        finish(sequence, emptyProjection(), false, true);\n        return response;\n      }\n      return parsed.then(function (body) {\n        var projection;\n        try { projection = project(body); }\n        catch (_) { projection = emptyProjection(); }\n        finish(sequence, projection, response.ok === true && projection.valid, false);\n        // Projection is committed before the unchanged response reaches the\n        // application. Its body has not been consumed by this observer.\n        return response;\n      }, function (_) {\n        finish(sequence, emptyProjection(), false, true);\n        return response;\n      });\n    }, function (networkError) {\n      finish(sequence, emptyProjection(), false, false);\n      throw networkError;\n    });\n  };\n\n  Object.defineProperty(window, '__ap001Live', {\n    value: Object.freeze({snapshot: snapshot}), configurable: true, writable: false\n  });\n}());\n"


UI_STATE_JS = r"""
(() => {
  let captured=false,oldMenu=null,menuTouched=false,theme=null;
  try{oldMenu=localStorage.getItem('vd_closed');captured=true;}catch(_){}
  window.__ap001LiveUI={
    markMenuChange(){menuTouched=true;},
    rememberTheme(){if(!theme)theme={attribute:document.documentElement.getAttribute('data-theme'),light:document.body.classList.contains('light-theme')};},
    restore(){
      let menuOk=true,themeOk=true;
      if(menuTouched){
        if(!captured)menuOk=false;
        else try{if(oldMenu===null)localStorage.removeItem('vd_closed');else localStorage.setItem('vd_closed',oldMenu);menuTouched=false;}catch(_){menuOk=false;}
      }
      if(theme)try{
        if(theme.attribute===null)document.documentElement.removeAttribute('data-theme');else document.documentElement.setAttribute('data-theme',theme.attribute);
        document.body.classList.toggle('light-theme',theme.light);theme=null;
      }catch(_){themeOk=false;}
      return {menu_restored:menuOk,theme_restored:themeOk};
    }
  };
})();
"""


STATE_JS = r"""
const shell=document.querySelector('[data-vd-root]'),main=document.getElementById('vdContent'),
  api=window.__ap001Live?.snapshot()||null,p=api?.last_projection,
  observe=window.__ap001Observe?.snapshot()||null,
  head=main?.querySelector('.vd-today-toolbar'),toolbar=head?.children[1]?.textContent||'',
  normalize=s=>String(s||'').replace(/[\s\u00a0\u202f]+/g,' ').trim(),
  format=v=>normalize(Number(v).toLocaleString('ru-RU'));
const fields=[
  ['online_total','Сейчас на сайте','online'],['online_guests','Гостей без регистрации','online'],
  ['reg_today','Зарегистрировались сегодня','reg_today'],['users_in_today','Зашли в кабинет','users_in_today'],
  ['avg_time_sec','Среднее время на сайте','avg_time_sec'],['ads_today','Объявлений подано сегодня','ads_today'],
  ['clicks_total','Клики по рекламе','clicks'],['orders_today','Оплаченных заказов','orders_today'],
  ['problems_count','Проблемы','problems']
];
const tiles=[...main?.querySelectorAll('.vd-today .vd-tiles > .vd-tile')||[]];
const labelOf=e=>normalize([...e.querySelector('.vd-tile__l')?.childNodes||[]].filter(node=>node.nodeType===3).map(node=>node.textContent).join(''));
const displays={},matches={};let labelsValid=tiles.length===9;
for(const [key,label,status] of fields){
  const found=tiles.filter(e=>labelOf(e)===label);
  labelsValid=labelsValid&&found.length===1;
  const raw=normalize(found[0]?.querySelector('.vd-tile__v')?.textContent);
  const safe=/^(?:—|[0-9][0-9 ]*|[0-9]+ мин [0-9]{2} с)$/.test(raw)?raw:'INVALID';
  displays[key]=safe;
  const value=p?.values?.[key], unavailable=p?.status?.[status]==='unavailable'||value===null||value===undefined;
  let expected='—';
  if(!unavailable){
    if(key==='avg_time_sec'){const sec=Math.round(Number(value));expected=Math.floor(sec/60)+' мин '+String(sec%60).padStart(2,'0')+' с';}
    else expected=format(value);
  }
  matches[key]=!!p&&safe===expected;
}
const hourly=main?.querySelector('.vd-hourly'),details=hourly?.querySelector('.vd-hourly-details'),wrap=hourly?.querySelector('.vd-hourly-table-wrap'),
      rows=[...hourly?.querySelectorAll('.vd-hourly-table tbody tr')||[]],
      hours=rows.map(row=>{const v=normalize(row.querySelector('td')?.textContent);return /^[0-9][0-9 ]*$/.test(v)?Number(v.replaceAll(' ','')):null;});
const hourHeaders=rows.every((row,i)=>normalize(row.querySelector('th')?.textContent)===String(i).padStart(2,'0')+':00–'+String(i).padStart(2,'0')+':59');
const captions=[...hourly?.closest('.vd-card')?.querySelectorAll('p.vd-mute')||[]];
const adsCaption=p?'Всего сегодня: '+(p.values.ads_today===null?'—':format(p.values.ads_today))+' · на модерации: '+(p.values.ads_moder===null?'—':format(p.values.ads_moder)):'';
const refresh=[...head?.querySelectorAll('button')||[]].find(e=>normalize(e.textContent)==='Обновить');
const active=document.activeElement,focusKind=active===wrap?'table':active===details?.querySelector('summary')?'summary':active===refresh?'refresh_button':'OTHER';
const clockMatches=!!observe?.clock_samples?.some(c=>c.locale==='ru-RU'&&c.explicit_zone==='Europe/Moscow'&&toolbar.includes(c.text+' МСК'));
const coreScripts=[...document.querySelectorAll('script[src]')].filter(e=>{try{const u=new URL(e.src,location.href);return u.origin===location.origin&&u.pathname==='/admin2/assets/vs-dash.min.js';}catch(_){return false;}});
const version=coreScripts.length===1?new URL(coreScripts[0].src).searchParams.get('v'):null;
return {ready:document.readyState==='complete',expected_origin:location.origin===arguments[0],
  owner:shell?.getAttribute('data-role')==='owner'&&!shell?.getAttribute('data-viewas')&&!shell?.hasAttribute('data-login'),
  demo:shell?.hasAttribute('data-demo')||false,screen:window.VSDash?.state?.screen==='today'?'today':window.VSDash?.state?.screen==='proposal'?'proposal':'OTHER',
  native_today_route:location.pathname==='/admin2/'&&(!new URLSearchParams(location.search).get('s')||new URLSearchParams(location.search).get('s')==='today'),
  active_today:document.querySelector('#vdSide a[aria-current=page][data-key=today]')!==null,
  blocking_dialog_count:document.querySelectorAll('.vd-ovl[role=presentation]').length,
  core_script_count:coreScripts.length,core_version:/^59\.[0-9]{8}\.today[0-9]{1,2}$/.test(version||'')?version:'INVALID',
  tiles_count:tiles.length,tile_labels_valid:labelsValid,tile_values:displays,tile_matches:matches,
  avg_note_present:!!tiles.find(e=>labelOf(e)==='Среднее время на сайте')?.querySelector('.vd-tile__s')?.textContent.trim(),
  hour_rows:rows.length,hour_values:hours,hour_headers_valid:hourHeaders,
  hours_match:!!p?.hours&&JSON.stringify(hours)===JSON.stringify(p.hours),ads_caption_matches:captions.some(e=>normalize(e.textContent)===adsCaption),
  details_open:!!details?.open,table_scroll:wrap?.scrollTop||0,focus_kind:focusKind,
  toolbar_on:toolbar.includes('автообновление включено'),toolbar_off:toolbar.includes('автообновление выключено'),
  toolbar_success:toolbar.startsWith('Обновлено:'),toolbar_error:toolbar.startsWith('Не удалось обновить данные'),
  clock_MSK_matches:clockMatches,checkbox:head?.querySelector('input[type=checkbox]')?.checked??null,
  api,observer:observe,guard:window.__ap125Guard?.snapshot()||null};
"""


LAYOUT_JS = r"""
const root=document.documentElement,shell=document.querySelector('[data-vd-root]'),side=document.getElementById('vdSide'),
 main=document.getElementById('vdContent'),tiles=main.querySelector('.vd-today .vd-tiles'),hourly=main.querySelector('.vd-hourly'),head=main.querySelector('.vd-today-toolbar');
const rect=e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom,r.width,r.height];};
const sr=rect(side);let points=0,covered=0;
for(const e of tiles.querySelectorAll('.vd-tile')){const r=e.getBoundingClientRect(),x=r.left+Math.min(12,r.width/2),y=r.top+Math.min(12,r.height/2);
 if(x<0||x>=innerWidth||y<0||y>=innerHeight)continue;points++;const hit=document.elementFromPoint(x,y);if(!hit||!main.contains(hit))covered++;}
return {width:innerWidth,document_width:root.scrollWidth,main_client:main.clientWidth,main_scroll:main.scrollWidth,
 tiles_box:rect(tiles),hourly_box:rect(hourly),toolbar_box:rect(head),sidebar_box:sr,
 sidebar_closed:!shell.classList.contains('is-menu'),sidebar_right:sr[2],content_hit_points:points,content_covered_points:covered,
 theme:root.dataset.theme,background:getComputedStyle(tiles.querySelector('.vd-tile')).backgroundColor};
"""


HASH_CORE_JS = r"""
const done=arguments[arguments.length-1];
const items=[...document.querySelectorAll('script[src]')].filter(e=>{try{const u=new URL(e.src,location.href);return u.origin===location.origin&&u.pathname==='/admin2/assets/vs-dash.min.js';}catch(_){return false;}});
if(items.length!==1){done({ok:false,reason:'core_script_not_unique'});return;}
fetch(items[0].src,{method:'GET',credentials:'same-origin',cache:'no-store'}).then(async response=>{
 if(!response.ok){done({ok:false,reason:'core_asset_HTTP_error'});return;}
 const bytes=await response.arrayBuffer(),digest=await crypto.subtle.digest('SHA-256',bytes);
 done({ok:true,size_bytes:bytes.byteLength,sha256:Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('')});
}).catch(()=>done({ok:false,reason:'core_asset_hash_failed'}));
"""


def _require(condition, name):
    if not condition:
        raise AssertionError(name)


def _pin(raw):
    return {"size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def run_today_acceptance(driver, out, server_menu_path, inputs_dir, expected_core):
    """Returns saved safe report; raises controlled failure after cleanup otherwise."""
    _require(isinstance(expected_core, dict) and set(expected_core) == {"size_bytes", "sha256"} and
             type(expected_core["size_bytes"]) is int and 0 < expected_core["size_bytes"] < 10_000_000 and
             isinstance(expected_core["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", expected_core["sha256"]), "expected_core_pin_required")
    support_raw = (Path(inputs_dir) / "acceptance_support_r5.py").read_bytes()
    _require((len(support_raw), hashlib.sha256(support_raw).hexdigest()) == SUPPORT_PIN, "live_support_pin_mismatch")
    menu_raw = Path(server_menu_path).read_bytes()
    _require((len(menu_raw), hashlib.sha256(menu_raw).hexdigest()) == MENU_PIN, "live_menu_pin_mismatch")
    menu = json.loads(menu_raw)
    entries = {item["key"]: item for group in menu["groups"] for item in group.get("items", []) if item.get("key") in {"today", "proposal"}}
    _require(set(entries) == {"today", "proposal"} and entries["today"]["url"] == "/admin2/" and
             entries["proposal"]["url"] == "/admin2/?s=proposal", "known_native_navigation_contract")
    support = types.ModuleType("ap001_live_pinned_support")
    exec(compile(support_raw, "acceptance_support_r5.py", "exec"), support.__dict__)
    run = support._Run(driver, out, "ap001_live")
    run.report.update(schema="viksale-today-live-acceptance/v1", stage_id="AP-001", scope="real_owner_read_only_today",
                      business_writes=False, explicit_POSTs=False, sends=False, SDK_calls=0,
                      normal_GET_service_cache_effects="possible_existing_cache_and_rate_records",
                      expected_core=expected_core, menu_source_pin=_pin(menu_raw),
                      harness_revision="r2_native_scroll_settle",
                      personal_rows_or_payloads_exported=False, snapshots=[], timer_observations=[],
                      theme_scope="presentation_attributes_only_no_pref_save", screenshots=[])
    preload = None
    cache_disabled = False

    def save_report():
        (run.output / "ap001_live_acceptance.json").write_text(json.dumps(run.report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    run.save_report = save_report

    def state():
        return driver.execute_script(STATE_JS, SITE)

    def wait_for(predicate, seconds=35):
        from selenium.webdriver.support.ui import WebDriverWait
        return WebDriverWait(driver, seconds, poll_frequency=0.15).until(lambda _d: predicate())

    def safe_snapshot(label):
        current = state()
        run.report["snapshots"].append({"phase": label, **current})
        save_report()
        return current

    def owner_ready():
        current = run.wait.until(lambda _d: (lambda s: s if s["ready"] else False)(state()))
        run.check(current["expected_origin"] and current["owner"] and not current["demo"], run.phase + "_actual_owner_without_view_as")
        run.check(current["blocking_dialog_count"] == 0, run.phase + "_no_code_or_action_dialog")
        run.check(current["observer"] is not None and current["api"] is not None, run.phase + "_document_start_observers_present")
        return current

    def today_ready():
        owner_ready()
        return wait_for(lambda: (lambda s: s if s["tiles_count"] == 9 and s["api"]["inflight"] == 0 and
                                              s["api"]["successes"] >= 1 and
                                              s["observer"]["clock_calls"] >= s["api"]["successes"] else False)(state()))

    def metrics(label):
        current = safe_snapshot(label)
        api = current["api"]
        projection = api["last_projection"]
        run.check(api["api_config_valid"] and projection and projection["valid"] and
                  api["parse_failures"] == 0 and api["failures"] == 0, label + "_valid_actual_today_API")
        remaining = [key for key, value in projection["status"].items() if key != "avg_time_sec" and value != "ok"]
        run.report["remaining_unavailable_metrics"] = remaining
        save_report()
        run.check(not remaining, label + "_all_ten_ordinary_statuses_ok")
        required_values = ("online_total", "online_guests", "online_users", "reg_today", "users_in_today", "ads_today", "ads_moder", "clicks_total", "orders_today", "problems_count")
        run.check(all(type(projection["values"][key]) is int and projection["values"][key] >= 0 for key in required_values),
                  label + "_ordinary_counters_are_available_numbers")
        avg = projection["values"]["avg_time_sec"]
        run.check((projection["status"]["avg_time_sec"] == "ok" and type(avg) is int and avg >= 0) or
                  (projection["status"]["avg_time_sec"] == "unavailable" and avg is None and projection["avg_note_present"] and current["avg_note_present"]),
                  label + "_average_available_or_honest_explained_null")
        run.check(current["native_today_route"] and current["active_today"] and current["screen"] == "today", label + "_canonical_native_today")
        run.check(current["tiles_count"] == 9 and current["tile_labels_valid"] and all(current["tile_matches"].values()), label + "_nine_DOM_values_equal_API_projection")
        run.check(current["hour_rows"] == 24 and current["hours_match"] and current["hour_headers_valid"] and current["ads_caption_matches"],
                  label + "_24_hour_DOM_values_and_caption_equal_API")
        run.check(current["clock_MSK_matches"] and current["toolbar_success"] and not current["toolbar_error"], label + "_explicit_MSK_update")
        return current

    def timer(label):
        observed = state()["observer"]
        run.report["timer_observations"].append({"phase": label, **observed})
        return observed

    def native_nav(key):
        run.check(key in {"today", "proposal"}, "only_reviewed_native_navigation")
        link = driver.find_element(run.By.CSS_SELECTOR, '#vdSide a[data-key="' + key + '"]')
        burger = driver.find_element(run.By.CSS_SELECTOR, 'button[aria-label="Открыть меню"]')
        if burger.is_displayed() and not driver.execute_script("return document.querySelector('[data-vd-root]').classList.contains('is-menu');"):
            run.click(burger)
        group = link.find_element(run.By.XPATH, 'ancestor::div[contains(concat(" ",normalize-space(@class)," ")," vd-grp ")][1]')
        if "is-closed" in group.get_attribute("class").split():
            driver.execute_script("window.__ap001LiveUI.markMenuChange();")
            run.click(group.find_element(run.By.CSS_SELECTOR, "button.vd-grp__h"))
        run.click(link)
        wait_for(lambda: state()["screen"] == key)

    def refresh_button():
        matches = [element for element in driver.find_elements(run.By.CSS_SELECTOR, ".vd-today-toolbar button") if element.text.strip() == "Обновить"]
        run.check(len(matches) == 1, run.phase + "_one_refresh_button")
        return matches[0]

    def toggle(value):
        element = driver.find_element(run.By.CSS_SELECTOR, ".vd-today-toolbar input[type=checkbox]")
        if element.is_selected() != value:
            run.click(driver.find_element(run.By.CSS_SELECTOR, ".vd-today-toolbar label.vsl-switch"))
        current = state()
        run.check(current["checkbox"] is value and current["toolbar_on"] is value and current["toolbar_off"] is (not value),
                  run.phase + "_immediate_native_switch_and_label")

    def manual():
        before = state()
        button = refresh_button()
        run.click(button)
        wait_for(lambda: (lambda s: s["api"]["today_started"] > before["api"]["today_started"] and
                                      s["api"]["inflight"] == 0 and s["observer"]["clock_calls"] > before["observer"]["clock_calls"])(state()))
        after = state()
        run.check(after["api"]["today_started"] == before["api"]["today_started"] + 1 and
                  after["api"]["today_completed"] == before["api"]["today_completed"] + 1 and
                  after["api"]["successes"] == before["api"]["successes"] + 1, run.phase + "_exactly_one_native_manual_GET")
        return after

    def settled_details(label, timeout_seconds=4.0):
        # Actual diagnostic 0676 showed native PageDown scroll begins after the
        # immediate WebDriver snapshot. Observe its completion; never set focus
        # or scroll. Bind the poll baseline to an idle API and completed paint.
        started = time.monotonic()
        previous = None
        stable = 0
        observations = run.report.setdefault("details_observations", [])
        while True:
            current = state()
            api = current["api"]
            observer = current["observer"]
            elapsed = time.monotonic() - started
            idle_painted = (api is not None and observer is not None and api["inflight"] == 0 and
                            api["today_started"] == api["today_completed"] == api["successes"] and
                            observer["clock_calls"] >= api["successes"])
            valid = (current["details_open"] and current["table_scroll"] > 0 and
                     current["focus_kind"] == "table" and idle_painted)
            signature = (current["details_open"], current["table_scroll"], current["focus_kind"],
                         api["today_started"] if api else None, api["today_completed"] if api else None,
                         api["successes"] if api else None, observer["clock_calls"] if observer else None)
            stable = stable + 1 if valid and signature == previous else (1 if valid else 0)
            previous = signature
            observations.append({"phase": label, "elapsed_seconds": round(elapsed, 3),
                                 "details_open": current["details_open"], "table_scroll": current["table_scroll"],
                                 "focus_kind": current["focus_kind"], "API_idle_and_paint_complete": idle_painted,
                                 "today_started": api["today_started"] if api else None,
                                 "today_completed": api["today_completed"] if api else None,
                                 "today_successes": api["successes"] if api else None,
                                 "clock_calls": observer["clock_calls"] if observer else None,
                                 "stable_samples": stable})
            # Save before either the success return or the bounded failure.
            save_report()
            if elapsed >= 0.6 and stable >= 3:
                run.report["snapshots"].append({"phase": label, **current})
                save_report()
                return current
            if elapsed >= timeout_seconds:
                run.report["snapshots"].append({"phase": label + "_timeout", **current})
                save_report()
                raise AssertionError(label + "_native_scroll_did_not_settle")
            time.sleep(0.1)

    def settled_layout(width, theme):
        previous = None
        stable = []

        def sample(_driver):
            nonlocal previous, stable
            current = driver.execute_script(LAYOUT_JS)
            run.report["pending_layout_observation"] = current
            signature = json.dumps(current, sort_keys=True)
            valid = (current["width"] == width and current["theme"] == theme and current["content_hit_points"] > 0 and
                     current["content_covered_points"] == 0 and (width > 1023 or (current["sidebar_closed"] and current["sidebar_right"] <= 0)))
            stable = stable + [current] if valid and signature == previous else ([current] if valid else [])
            previous = signature
            if len(stable) < 3:
                return False
            current["stable_samples"] = 3
            run.report.pop("pending_layout_observation", None)
            return current

        return run.wait.until(sample)

    def crop(kind, width, theme):
        run.check(kind in {"toolbar", "hourly"}, "aggregate_element_crop_allowlist")
        if kind == "toolbar":
            element = driver.find_element(run.By.CSS_SELECTOR, "#vdContent .vd-today-toolbar")
        else:
            element = driver.execute_script("return document.querySelector('#vdContent .vd-hourly').closest('.vd-card');")
        driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});", element)
        safe = driver.execute_script("""
const e=arguments[0],kind=arguments[1],r=e.getBoundingClientRect(),side=document.getElementById('vdSide').getBoundingClientRect();
const correct=kind==='toolbar'?e.matches('#vdContent .vd-today-toolbar'):
  e.classList.contains('vd-card')&&e.querySelectorAll('.vd-hourly').length===1&&e.querySelectorAll('.vd-sus,.vd-hbar,#vdProblems').length===0;
const points=[[r.left+8,r.top+8],[r.right-8,r.top+8],[r.left+8,Math.min(r.bottom-8,innerHeight-8)]];
return {correct,origin:location.origin===arguments[2],width:r.width,height:r.height,left:r.left,right:r.right,
  horizontally_inside:r.left>=0&&r.right<=innerWidth,closed_sidebar_clear:innerWidth>1023||(!document.querySelector('[data-vd-root]').classList.contains('is-menu')&&side.right<=0),
  visible_point_count:points.filter(([x,y])=>x>=0&&x<innerWidth&&y>=0&&y<innerHeight).length,
  visible_points_uncovered:points.filter(([x,y])=>x>=0&&x<innerWidth&&y>=0&&y<innerHeight).every(([x,y])=>{const hit=document.elementFromPoint(x,y);return !!hit&&(e===hit||e.contains(hit));})};
""", element, kind, SITE)
        run.check(safe["correct"] and safe["origin"] and safe["width"] > 0 and safe["height"] > 0 and
                  safe["horizontally_inside"] and safe["closed_sidebar_clear"] and safe["visible_point_count"] >= 2 and safe["visible_points_uncovered"], "safe_native_crop_" + kind + "_" + str(width))
        raw = element.screenshot_as_png
        run.check(raw.startswith(b"\x89PNG\r\n\x1a\n"), "native_crop_PNG_" + kind + "_" + str(width))
        filename = "ap001_live_" + kind + "_" + str(width) + "_" + theme + ".png"
        (run.output / filename).write_bytes(raw)
        run.report["screenshots"].append({"path": filename, **_pin(raw), "element": kind,
                                           "native_element_capture": True, "postprocessing": False, "redacted": False})

    try:
        run.phase = "owner_and_native_route"
        run.open(SITE)
        preload = driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": OBSERVE_JS + "\n" + API_JS + "\n" + UI_STATE_JS})["identifier"]
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": True})
        cache_disabled = True
        driver.get(SITE + "/admin2/?s=proposal")
        owner_ready()
        source = driver.execute_async_script(HASH_CORE_JS)
        run.report["browser_core_source"] = source
        run.check(source.get("ok") is True and {key: source.get(key) for key in ("size_bytes", "sha256")} == expected_core,
                  "browser_served_core_equals_installed_pin")
        native_nav("today")
        today_ready()
        first = metrics("native_today")
        initial = timer("native_today")
        run.check(initial["core20_active"] == 1 and initial["state_active_core20"] == 1 and initial["core30_active"] >= 1,
                  "native_today_has_one_poll_interval")
        run.guard(first["guard"], "native_today")

        run.phase = "reload"
        restored = driver.execute_script("return window.__ap001LiveUI.restore();")
        run.check(restored["menu_restored"] and restored["theme_restored"], "UI_preferences_restored_before_reload")
        run.drain_errors()
        driver.refresh()
        today_ready()
        reloaded = metrics("reload_today")
        baseline = timer("full_native_reload")
        run.check(baseline["core20_active"] == 1 and baseline["state_active_core20"] == 1 and baseline["core30_active"] >= 1,
                  "full_native_reload_has_one_poll_interval_independent_of_render_count")
        run.check(reloaded["core_script_count"] == 1 and reloaded["core_version"] != "INVALID", "one_versioned_runtime_core")

        run.phase = "off_and_manual"
        toggle(False)
        quiet = state()
        tick = quiet["observer"]["active20_min_ticks"]
        wait_for(lambda: state()["observer"]["active20_min_ticks"] > tick)
        run.check(state()["api"]["today_started"] == quiet["api"]["today_started"], "actual_off_tick_makes_no_today_GET")
        manual()
        metrics("off_manual")
        run.check(state()["checkbox"] is False and state()["toolbar_off"], "manual_refresh_preserves_off")

        run.phase = "details_and_focus"
        summary = driver.find_element(run.By.CSS_SELECTOR, ".vd-hourly-details > summary")
        if not state()["details_open"]:
            run.click(summary)
        summary.send_keys(run.Keys.TAB)
        table = driver.find_element(run.By.CSS_SELECTOR, ".vd-hourly-table-wrap")
        table.send_keys(run.Keys.PAGE_DOWN)
        before_manual = settled_details("before_manual")
        run.check(before_manual["details_open"] and before_manual["table_scroll"] > 0 and before_manual["focus_kind"] == "table",
                  "native_details_expand_scroll_and_focus")
        after_manual = manual()
        run.check(after_manual["details_open"] and abs(after_manual["table_scroll"] - before_manual["table_scroll"]) <= 1 and
                  after_manual["focus_kind"] == "refresh_button", "manual_preserves_expansion_scroll_and_native_button_focus")
        metrics("details_after_manual")
        toggle(True)
        table = driver.find_element(run.By.CSS_SELECTOR, ".vd-hourly-table-wrap")
        run.click(table)
        table.send_keys(run.Keys.PAGE_DOWN)
        before_poll = settled_details("before_poll")
        run.check(before_poll["focus_kind"] == "table" and before_poll["table_scroll"] > 0, "table_has_native_focus_before_poll")
        wait_for(lambda: (lambda s: s["api"]["today_started"] > before_poll["api"]["today_started"] and
                                      s["api"]["inflight"] == 0 and s["observer"]["clock_calls"] > before_poll["observer"]["clock_calls"])(state()))
        after_poll = metrics("after_real_poll")
        run.check(after_poll["api"]["today_started"] == before_poll["api"]["today_started"] + 1 and
                  after_poll["api"]["successes"] == before_poll["api"]["successes"] + 1,
                  "one_real_poll_GET_and_successful_paint")
        run.check(after_poll["details_open"] and abs(after_poll["table_scroll"] - before_poll["table_scroll"]) <= 1 and
                  after_poll["focus_kind"] == "table", "real_poll_preserves_details_scroll_and_focus")
        toggle(False)

        run.phase = "responsive_aggregate_crops"
        # Closed details gives a compact complete hourly-card crop on both widths.
        if state()["details_open"]:
            run.click(driver.find_element(run.By.CSS_SELECTOR, ".vd-hourly-details > summary"))
        driver.execute_script("window.__ap001LiveUI.rememberTheme();")
        run.report["layout_observations"] = []
        for width in (1280, 375):
            driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
            run.metrics = True
            for theme in ("light", "dark"):
                driver.execute_script("document.documentElement.dataset.theme=arguments[0];document.body.classList.toggle('light-theme',arguments[0]==='light');window.scrollTo(0,0);", theme)
                geometry = settled_layout(width, theme)
                run.report["layout_observations"].append(geometry)
                run.check(geometry["stable_samples"] == 3 and geometry["document_width"] <= width + 1 and
                          geometry["main_scroll"] <= geometry["main_client"] + 1 and
                          geometry["tiles_box"][0] >= -1 and geometry["tiles_box"][2] <= width + 1 and
                          geometry["toolbar_box"][0] >= -1 and geometry["toolbar_box"][2] <= width + 1,
                          "stable_no_overflow_" + str(width) + "_" + theme)
                metrics("layout_" + str(width) + "_" + theme)
                if (width, theme) in {(1280, "light"), (375, "dark")}:
                    crop("toolbar", width, theme)
                    crop("hourly", width, theme)
        run.check(all(run.report["layout_observations"][index]["background"] != run.report["layout_observations"][index + 1]["background"] for index in (0, 2)),
                  "both_live_CSS_palettes_observed_without_pref_save")

        run.phase = "leave_cleanup"
        final_today = safe_snapshot("before_leaving_today")
        native_nav("proposal")
        left = timer("after_native_leave")
        run.check(left["core20_active"] == 0 and left["state_active_core20"] == 0 and left["core30_active"] == baseline["core30_active"],
                  "leaving_today_removes_only_today_polling_preserves_existing_badges")
        run.check(final_today["observer"]["untrusted_clicks"] == 0 and final_today["observer"]["trusted_clicks"] >= 6,
                  "native_trusted_interactions_only")
        run.guard(driver.execute_script("return window.__ap125Guard.snapshot();"), "final_live")
        run.drain_errors()
        run.report["ok"] = True
    except Exception as exc:
        run.error(exc)
    finally:
        cleanup_errors = []
        if run.owned_handle is not None:
            try:
                driver.switch_to.window(run.owned_handle)
                driver.switch_to.default_content()
                own_site = driver.execute_script("return location.origin===arguments[0];", SITE)
                if own_site:
                    # Projection is finite by construction; no raw DOM/API data.
                    run.report["final_safe_observation"] = state()
                    restored = driver.execute_script("return window.__ap001LiveUI?.restore()||{menu_restored:false,theme_restored:false};")
                    run.report["UI_preferences_cleanup"] = restored
                    if not restored["menu_restored"] or not restored["theme_restored"]:
                        cleanup_errors.append("UI_restore_failed")
                if preload:
                    driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": preload})
                if cache_disabled:
                    driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": False})
            except Exception as exc:
                cleanup_errors.append(type(exc).__name__)
        if cleanup_errors:
            run.failed = True
            run.report.update(ok=False, live_cleanup_error_types=sorted(set(cleanup_errors)))
        run.cleanup()
    if run.failed:
        raise AssertionError("ap001_live_failed_at_" + run.report.get("error_phase", "cleanup")) from None
    return run.report
