"""AP-125 Selenium checks for the existing Cloud Agent Chrome driver.

run_proposal_mock_preflight(driver, out, inputs_dir=None):
    Local loopback fixtures only. Never requests the site. Own temporary tab.
run_proposal_acceptance(driver, out, server_menu_path, inputs_dir=None):
    Real owner/native/direct route and read-only HTTP checks. Own temporary tab.

The caller owns sbx initialization, stream_224b355297, the chosen Chrome
profile, capabilities/source preflight, deployment, and driver shutdown.
Neither entry point constructs another driver, logs in, reads cookies, exports
storage, starts a Cloud Agent job, or changes site files/database.

No future import: safe to compile as its own module or import from a wrapper.
"""

import base64
import hashlib
import json
import re
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


SITE = "https://cc131013.tw1.ru"
PROPOSAL_URL = SITE + "/admin2/?s=proposal"
MAP_URL = SITE + "/admin2/?s=map"
FRAME_PATH = "/admin2/proposal-frame.php"
INPUT_NAMES = (
    "plugin.js", "proposal-frame.php", "menu-before.json", "menu-after.json",
    "checklist-before.html", "checklist-after.html",
)
NAV_IDS = (
    "today", "mod", "automod", "ads", "people", "complaints", "vip",
    "money", "acc", "growth", "adv", "adplaces", "flags", "integr", "excel",
    "law", "rel", "staff", "archive", "seo", "more",
)
STORAGE_KEY = "viksale-admin-checklist-v1"
PATTERN_PIN = {"size_bytes": 7682, "sha256": "e6f52375c066e933f357847b3abf37cb2bde18d88c20fb78bf2fb8456f60415a"}
OUTER_NOTICE = (
    "Макет-предложение, пакет 30. Данные вымышлены. Кнопки показывают "
    "демонстрационные сценарии: они не изменяют сайт и не отправляют сообщения."
)


# Guard counters and enum diagnostics. Document-start preload is requested.
# A missing opaque-frame guard is installed after load, before interactions;
# each frame's coverage is recorded without assuming initial-load coverage.
# CSP remains enabled. No request/response body, header value, cookie or URL is
# copied into the report. The concrete test clicks never submit business forms.
_GUARD_JS = r"""
(() => {
  'use strict';
  if (window.__ap125Guard) return;
  const allowed = new Set(__ORIGINS__);
  const nativeFetch=window.fetch, open=XMLHttpRequest.prototype.open,
    send=XMLHttpRequest.prototype.send, submit=HTMLFormElement.prototype.submit,
    requestSubmit=HTMLFormElement.prototype.requestSubmit, beacon=navigator.sendBeacon,
    websocket=window.WebSocket, eventSource=window.EventSource, windowOpen=window.open;
  const xhrMeta=new WeakMap(), xhrDiagnostics=new WeakMap();
  const counts={blocked_fetch:0,blocked_xhr:0,blocked_form:0,blocked_beacon:0,
    blocked_socket:0,blocked_popup:0,blocked_external_navigation:0,
    fetch_reads:0,xhr_reads:0,error_events:0,rejections:0};
  const requestDiagnostics=[], diagnosticLimit=12;
  let requestDiagnosticsTruncated=0, diagnosticErrors=0, protectionXHRCount=0;
  const methods=new Set(['GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS']);
  const protocols=new Set(['http','https','file','blob','data','chrome-extension']);
  // Diagnostic enums never take part in the allow/block decision below.
  function provider(u) {
    const h=u.hostname.toLowerCase();
    return (h==='kaspersky-labs.com'||h.endsWith('.kaspersky-labs.com'))?'kaspersky':'OTHER';
  }
  function protocol(u) {
    const value=u.protocol.slice(0,-1).toLowerCase();
    return protocols.has(value)?value:'OTHER';
  }
  function requestDiagnostic(input, init) {
    const result={provider:'OTHER',method:'OTHER',protocol:'OTHER',same_origin:false,
      outside_allowed_origin:true,unsafe_method:true,unsafe_action:false,url_parse_ok:false};
    try {
      const method=String(init?.method||input?.method||'GET').toUpperCase();
      result.method=methods.has(method)?method:'OTHER';
      result.unsafe_method=!['GET','HEAD'].includes(method);
      const u=new URL(typeof input==='string'?input:input.url,location.href);
      const action=(u.searchParams.get('action')||'').toLowerCase();
      result.provider=provider(u);result.protocol=protocol(u);
      result.same_origin=u.origin===location.origin;
      result.outside_allowed_origin=!allowed.has(u.origin);
      result.unsafe_action=/^(save|delete|remove|create|update|publish|reject|approve|send|mail|export|download|print|pdf|reveal|read|view_as|pref_save|code_send)(_|$)/.test(action);
      result.url_parse_ok=true;
    } catch (_) {}
    return result;
  }
  function stackDiagnostic() {
    const entries=[];
    let truncated=0;
    try {
      // Consume the complete URI token before classification, including file/blob.
      const tokens=String(new Error().stack||'').match(/\b[a-z][a-z0-9+.-]*:(?:\/\/)?[^\s)]+/gi)||[];
      for (const token of tokens) {
        if(entries.length>=diagnosticLimit){truncated++;continue;}
        let kind='other_scheme', sourceProvider='OTHER';
        try {
          const u=new URL(token);
          sourceProvider=provider(u);
          if(u.protocol==='chrome-extension:')kind='extension';
          else if(u.protocol==='http:'||u.protocol==='https:')kind=u.origin===location.origin?'same_origin':'external';
        } catch (_) {}
        entries.push({kind,provider:sourceProvider});
      }
    } catch (_) {diagnosticErrors++;}
    return {stack_entries:entries,stack_truncated_count:truncated};
  }
  function recordBlocked(transport, info) {
    try {
      const fallback={provider:'OTHER',method:'OTHER',protocol:'OTHER',same_origin:false,
        outside_allowed_origin:true,unsafe_method:true,unsafe_action:false,url_parse_ok:false};
      const entry={transport,...(info||fallback),...stackDiagnostic()};
      // Classification is accounting only: every call here stays blocked.
      entry.protection_classified=entry.transport==='xhr'&&entry.url_parse_ok===true&&
        entry.provider==='kaspersky'&&['http','https'].includes(entry.protocol)&&
        ['GET','POST'].includes(entry.method)&&entry.same_origin===false&&
        entry.outside_allowed_origin===true&&entry.unsafe_action===false&&
        entry.stack_entries.length>0&&entry.stack_truncated_count===0&&
        entry.stack_entries.every(item=>item.kind==='external'&&item.provider==='kaspersky');
      if(entry.protection_classified)protectionXHRCount++;
      // Classify every attempt before the report cap, including omitted entries.
      if(requestDiagnostics.length>=diagnosticLimit){requestDiagnosticsTruncated++;return;}
      requestDiagnostics.push(entry);
    } catch (_) {diagnosticErrors++;}
  }
  function meta(input, init) {
    try {
      const u=new URL(typeof input==='string'?input:input.url,location.href);
      const method=String(init?.method||input?.method||'GET').toUpperCase();
      const action=(u.searchParams.get('action')||'').toLowerCase();
      const unsafeAction=/^(save|delete|remove|create|update|publish|reject|approve|send|mail|export|download|print|pdf|reveal|read|view_as|pref_save|code_send)(_|$)/.test(action);
      return {ok:allowed.has(u.origin)&&['GET','HEAD'].includes(method)&&!unsafeAction};
    } catch (_) {return {ok:false};}
  }
  window.fetch=function(input, init) {
    if(!meta(input,init).ok){counts.blocked_fetch++;recordBlocked('fetch',requestDiagnostic(input,init));return Promise.reject(new Error('AP125_READ_ONLY_GUARD'));}
    counts.fetch_reads++;return nativeFetch.apply(this,arguments);
  };
  XMLHttpRequest.prototype.open=function(method,url){
    xhrMeta.set(this,meta(String(url),{method}));
    if(!xhrMeta.get(this).ok)xhrDiagnostics.set(this,requestDiagnostic(String(url),{method}));
    return open.apply(this,arguments);
  };
  XMLHttpRequest.prototype.send=function(){
    if(!xhrMeta.get(this)?.ok){counts.blocked_xhr++;recordBlocked('xhr',xhrDiagnostics.get(this));throw new DOMException('AP125_READ_ONLY_GUARD','SecurityError');}
    counts.xhr_reads++;return send.apply(this,arguments);
  };
  const onSubmit=e=>{counts.blocked_form++;e.preventDefault();e.stopImmediatePropagation();};
  const onClick=e=>{
    const a=e.target.closest && e.target.closest('a[href]');
    if(!a)return;
    try {if(allowed.has(new URL(a.href,location.href).origin))return;}catch(_){}
    counts.blocked_external_navigation++;e.preventDefault();e.stopImmediatePropagation();
  };
  const onError=()=>{counts.error_events++;}, onRejection=()=>{counts.rejections++;};
  document.addEventListener('submit',onSubmit,true);
  document.addEventListener('click',onClick,true);
  window.addEventListener('error',onError);
  window.addEventListener('unhandledrejection',onRejection);
  HTMLFormElement.prototype.submit=function(){counts.blocked_form++;};
  if(requestSubmit)HTMLFormElement.prototype.requestSubmit=function(){counts.blocked_form++;};
  navigator.sendBeacon=function(){counts.blocked_beacon++;return false;};
  window.WebSocket=function(){counts.blocked_socket++;throw new DOMException('AP125_READ_ONLY_GUARD','SecurityError');};
  window.EventSource=function(){counts.blocked_socket++;throw new DOMException('AP125_READ_ONLY_GUARD','SecurityError');};
  window.open=function(){counts.blocked_popup++;return null;};
  window.__ap125Guard={
    snapshot(){
      let external=0, resourceCount=0, unparsed=0, protectionExternal=0, unknownExternal=0;
      const resourceProviders={kaspersky:0,OTHER:0}, externalProviders={kaspersky:0,OTHER:0},
        ignoredProviders={kaspersky:0,OTHER:0};
      performance.getEntriesByType('resource').forEach(entry=>{
        try {
          const u=new URL(entry.name,location.href), sourceProvider=provider(u);
          if(u.protocol==='data:'||u.protocol==='blob:'){ignoredProviders[sourceProvider]++;return;}
          resourceCount++;resourceProviders[sourceProvider]++;
          if(!allowed.has(u.origin)){
            external++;externalProviders[sourceProvider]++;
            if(sourceProvider==='kaspersky'&&['http:','https:'].includes(u.protocol))protectionExternal++;
            else unknownExternal++;
          }
        }catch(_){external++;externalProviders.OTHER++;unparsed++;unknownExternal++;}
      });
      return {...counts,protection_xhr_count:protectionXHRCount,
        resource_count:resourceCount,external_resource_count:external,
        protection_external_resource_count:protectionExternal,unknown_external_resource_count:unknownExternal,
        request_diagnostics:requestDiagnostics.map(entry=>({...entry,stack_entries:entry.stack_entries.map(item=>({...item}))})),
        request_diagnostics_truncated:requestDiagnosticsTruncated,diagnostic_error_count:diagnosticErrors,
        resource_diagnostics:{counted_by_provider:resourceProviders,external_by_provider:externalProviders,
          ignored_by_provider:ignoredProviders,unparsed_count:unparsed}};
    },
    restore(){
      window.fetch=nativeFetch;XMLHttpRequest.prototype.open=open;XMLHttpRequest.prototype.send=send;
      HTMLFormElement.prototype.submit=submit;
      if(requestSubmit)HTMLFormElement.prototype.requestSubmit=requestSubmit;
      navigator.sendBeacon=beacon;window.WebSocket=websocket;window.EventSource=eventSource;window.open=windowOpen;
      document.removeEventListener('submit',onSubmit,true);document.removeEventListener('click',onClick,true);
      window.removeEventListener('error',onError);window.removeEventListener('unhandledrejection',onRejection);
      delete window.__ap125Guard;
    }
  };
})();
"""

_FRAME_STATE_JS = r"""
const nav=[...document.querySelectorAll('#nav button[data-go]')].map(b=>b.dataset.go);
const screens=[...document.querySelectorAll('section.scr[id^="s-"]')].map(s=>s.id.slice(2));
const on=[...document.querySelectorAll('section.scr.on')].map(s=>s.id.slice(2));
let storageDenied=false,parentDenied=false;
try{void window.localStorage;}catch(e){storageDenied=e.name==='SecurityError';}
try{void window.parent.document;}catch(e){parentDenied=e.name==='SecurityError';}
const scripts=[...document.querySelectorAll('script')];
const nonces=scripts.map(s=>s.nonce);
// The package intentionally paints no admin body pattern. Verify the exact
// embedded asset through its computed custom property, not unrelated paint.
function patternDiagnostic(expectedBase64) {
  const result={data_uri:false,decoded_bytes:0,matches_pinned_asset:false};
  try {
    const value=getComputedStyle(document.documentElement).getPropertyValue('--vs-pat').trim();
    const css=/^url\(\s*(?:"([^"]*)"|'([^']*)'|([^"'()\s]+))\s*\)$/.exec(value);
    const uri=css&&(css[1]||css[2]||css[3]);
    const data=uri&&/^data:image\/svg\+xml(;base64)?,([\s\S]*)$/i.exec(uri);
    if(!data)return result;
    const parsed=new URL(uri);
    if(parsed.protocol!=='data:'||parsed.hash||parsed.search)return result;
    result.data_uri=true;
    let binary;
    if(data[1])binary=atob(data[2]);
    else binary=Array.from(new TextEncoder().encode(decodeURIComponent(data[2])),b=>String.fromCharCode(b)).join('');
    result.decoded_bytes=binary.length;
    result.matches_pinned_asset=typeof expectedBase64==='string'&&expectedBase64.length>0&&btoa(binary)===expectedBase64;
  } catch (_) {}
  return result;
}
const pattern=patternDiagnostic(arguments[0]);
const bg=pattern.data_uri&&pattern.decoded_bytes===7682&&pattern.matches_pinned_asset;
return {
  ready:document.readyState==='complete',nav_ids:nav,screen_ids:screens,active_ids:on,
  opaque_origin:window.origin==='null',local_storage_denied:storageDenied,parent_dom_denied:parentDenied,
  notice_present:!!document.querySelector('#ap125-mock-notice'),
  notice_states_fiction:!!document.querySelector('#ap125-mock-notice')?.textContent.includes('Данные вымышлены'),
  theme:['light','dark'].includes(document.documentElement.dataset.theme)?document.documentElement.dataset.theme:'OTHER',
  script_count:scripts.length,all_scripts_have_nonce:nonces.length===4&&nonces.every(n=>!!n)&&new Set(nonces).size===1,
  forms:document.querySelectorAll('form').length,external_active_tags:document.querySelectorAll('script[src],iframe,object,embed,link[href]').length,
  embedded_svg_present:bg,pattern_svg:pattern,pattern_check_source:'computed_root_custom_property',
  viewport_width:innerWidth,scroll_width:document.documentElement.scrollWidth,
  dialog_open:document.getElementById('winBg')?.classList.contains('on')||false,
  guard:window.__ap125Guard?window.__ap125Guard.snapshot():null
};
"""


_SCREENSHOT_STATE_JS = r"""
const f=arguments[0],r=f.getBoundingClientRect(),style=getComputedStyle(f);
const names=['top_left','top_right','bottom_left','bottom_right','center'];
function radius(value) {
  const parts=String(value).trim().split(/\s+/);
  if(parts.length<1||parts.length>2||parts.some(v=>!/^\d+(?:\.\d+)?px$/.test(v)))return null;
  const values=parts.map(parseFloat);
  return values.length===1?[values[0],values[0]]:values;
}
const radii=[style.borderTopLeftRadius,style.borderTopRightRadius,style.borderBottomLeftRadius,style.borderBottomRightRadius].map(radius);
const radiiValid=radii.every(v=>v&&v.every(n=>Number.isFinite(n)&&n>=0));
// Move beyond each computed rounded corner's box, with a four-pixel margin.
const insets=radiiValid?radii.map(v=>v.map(n=>Math.ceil(n+4))):[];
const positive=r.width>0&&r.height>0;
const bounds=positive&&r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight;
const fit=positive&&radiiValid&&insets.every(v=>v[0]<r.width/2&&v[1]<r.height/2);
const points=fit?[
  [r.left+insets[0][0],r.top+insets[0][1]],
  [r.right-insets[1][0],r.top+insets[1][1]],
  [r.left+insets[2][0],r.bottom-insets[2][1]],
  [r.right-insets[3][0],r.bottom-insets[3][1]],
  [(r.left+r.right)/2,(r.top+r.bottom)/2]
]:[];
const hits=names.map((name,i)=>{
  const p=points[i],hit=p?document.elementFromPoint(p[0],p[1]):null;
  return {sample:name,hit:!p?'not_sampled':hit===f?'frame':hit?'other_element':'no_element'};
});
return {safe:bounds&&fit&&hits.length===5&&hits.every(v=>v.hit==='frame'),
  geometry:[r.x,r.y,r.width,r.height].map(Math.round),viewport:[innerWidth,innerHeight],
  radii:radiiValid?radii:[],insets,full_rect_in_viewport:bounds,insets_fit:fit,
  sampling_reason:!radiiValid?'unsupported_computed_radius':!fit?'insets_do_not_fit':'rounded_corner_insets',
  sample_results:hits,failed_samples:hits.filter(v=>v.hit!=='frame').map(v=>v.sample)};
"""

_PARENT_STATE_JS = r"""
const root=document.querySelector('[data-vd-root]');
const frame=document.querySelector('iframe.vd-proposal-frame');
const status=document.querySelector('[data-proposal-state]');
let childDenied=false;
if(frame)try{void frame.contentWindow.document;}catch(e){childDenied=e.name==='SecurityError';}
const t=document.documentElement.getAttribute('data-theme');
const theme=t==='light'||(t==='system'&&matchMedia('(prefers-color-scheme: light)').matches)?'light':'dark';
const item=document.querySelector('#vdSide a[data-key="proposal"]');
let menuValid=false,mapValid=false;
try {
 const all=JSON.parse(document.getElementById('vdMenu')?.textContent||'{}').groups.flatMap(g=>g.items||[]);
 const p=all.filter(i=>i.key==='proposal'),m=all.filter(i=>i.key==='map');
 menuValid=p.length===1&&p[0].url==='/admin2/?s=proposal';
 mapValid=m.length===1&&m[0].url==='/admin2/?s=map';
}catch(_){}
return {
  complete:document.readyState==='complete',
  owner_without_view_as:!!root&&root.dataset.role==='owner'&&!root.dataset.viewas,
  expected_origin:location.origin===__ORIGIN__,
  canonical_proposal:location.pathname==='/admin2/'&&new URLSearchParams(location.search).get('s')==='proposal',
  ready:status?.dataset.proposalState==='ready',
  unavailable:status?.dataset.proposalState==='unavailable',
  loading:status?.dataset.proposalState==='loading',
  notice_exact:document.querySelector('[data-proposal-notice]')?.textContent===__NOTICE__,
  frame_count:document.querySelectorAll('iframe.vd-proposal-frame').length,
  sandbox_exact:frame?.getAttribute('sandbox')==='allow-scripts',
  frame_source_expected:!!frame&&new URL(frame.src,location.href).origin===location.origin&&new URL(frame.src,location.href).pathname==='/admin2/proposal-frame.php',
  parent_cannot_read_frame_dom:childDenied,theme,
  active_proposal:!!item&&item.getAttribute('aria-current')==='page',
  menu_proposal_route:menuValid,menu_map_route:mapValid,
  viewport_width:innerWidth,scroll_width:document.documentElement.scrollWidth,
  guard:window.__ap125Guard?window.__ap125Guard.snapshot():null
};
"""

_HTTP_CHECK_JS = r"""
const anonymous=arguments[0],method=arguments[1],done=arguments[arguments.length-1];
if(location.origin!=='https://cc131013.tw1.ru'||!['GET','HEAD'].includes(method)){
  done({blocked:true});return;
}
const timer=new AbortController(),id=setTimeout(()=>timer.abort(),12000);
fetch('/admin2/proposal-frame.php',{method,credentials:anonymous?'omit':'same-origin',
  cache:'no-store',redirect:'manual',headers:{Accept:'text/html'},signal:timer.signal})
.then(async r=>{
 const body=await r.text();
 const csp=r.headers.get('Content-Security-Policy')||'';
 const nonce=/script-src 'nonce-([^']+)'/.exec(csp)?.[1]||'';
 const tags=[...body.matchAll(/<script\b([^>]*)>/gi)];
 const noPayload=!/ap125-mock-notice|id="s-today"|viksale-proposal-ready/.test(body);
 return {status:r.status,opaque_redirect:r.type==='opaqueredirect',anonymous,method,
   no_mock_payload:noPayload,head_body_empty:method==='HEAD'&&body.length===0,
   script_count:tags.length,nonce_bindings:method==='HEAD'||(!!nonce&&tags.length===4&&tags.every(m=>m[1].includes('nonce="'+nonce+'"'))),
   fixed_demo_notice:body.includes('id="ap125-mock-notice"'),
   csp_sandbox:csp.includes('sandbox allow-scripts')&&!csp.includes('allow-same-origin'),
   csp_connect_none:csp.includes("connect-src 'none'"),
   csp_form_none:csp.includes("form-action 'none'"),
   csp_frame_none:csp.includes("frame-src 'none'"),
   csp_base_none:csp.includes("base-uri 'none'"),
   csp_images_data_only:/img-src data:\s*;/.test(csp),
   csp_nonce:!!nonce,cache_no_store:(r.headers.get('Cache-Control')||'').includes('no-store'),
   nosniff:r.headers.get('X-Content-Type-Options')==='nosniff'};
}).then(r=>{clearTimeout(id);done(r);})
.catch(e=>{clearTimeout(id);done({error_type:e.name==='AbortError'?'timeout':'request_failed'});});
"""

_CHECKLIST_HTTP_JS = r"""
const done=arguments[arguments.length-1];
if(location.origin!=='https://cc131013.tw1.ru'){done({blocked:true});return;}
const timer=new AbortController(),id=setTimeout(()=>timer.abort(),12000);
fetch('/admin-checklist.html',{method:'GET',credentials:'omit',cache:'no-store',redirect:'error',signal:timer.signal})
.then(async r=>{
 const html=await r.text(),d=new DOMParser().parseFromString(html,'text/html');
 const keys=[...d.querySelectorAll('article.checklist-item[data-key]')].map(e=>e.dataset.key);
 return {status:r.status,count:keys.length,unique_keys:new Set(keys).size,
  proposal_link:d.querySelector('[data-key=proposal] .item-link')?.getAttribute('href')==='https://cc131013.tw1.ru/admin2/?s=proposal',
  map_link:d.querySelector('[data-key=map] .item-link')?.getAttribute('href')==='https://cc131013.tw1.ru/admin2/?s=map'};
}).then(r=>{clearTimeout(id);done(r);}).catch(e=>{clearTimeout(id);done({error_type:e.name==='AbortError'?'timeout':'request_failed'});});
"""


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _require(condition, name):
    if not condition:
        raise AssertionError(name)


def _inputs(directory=None):
    base = Path(directory) if directory is not None else Path(__file__).resolve().parent / "acceptance_inputs"
    raw_manifest = (base / "manifest.json").read_bytes()
    manifest = json.loads(raw_manifest)
    _require(manifest.get("schema") == "ap125-selenium-inputs/v1", "inputs_schema")
    _require(set(manifest.get("files", {})) == set(INPUT_NAMES), "inputs_file_set")
    files = {}
    for name in INPUT_NAMES:
        data = (base / name).read_bytes()
        expected = manifest["files"][name]
        _require(len(data) == expected["size_bytes"] and _hash(data) == expected["sha256"], "input_pin_" + name.replace(".", "_").replace("-", "_"))
        files[name] = data
    before = json.loads(files["menu-before.json"])
    after = json.loads(files["menu-after.json"])
    old_items = [i for g in before["groups"] for i in g["items"]]
    new_items = [i for g in after["groups"] for i in g["items"]]
    _require(len(old_items) == len(new_items) == 128, "menu_total_128")
    _require([i["key"] for i in old_items] == [i["key"] for i in new_items], "menu_keys_preserved")
    _require(sum(not i.get("nomenu") for i in new_items) == 126, "menu_visible_126")
    for old, new in zip(old_items, new_items):
        expected = dict(old, url="/admin2/?s=proposal", owner_only=True) if old["key"] == "proposal" else old
        _require(new == expected, "only_proposal_menu_changed")
    proposal = next(i for i in new_items if i["key"] == "proposal")
    _require(proposal["roles"] == ["owner"] and proposal["owner_only"] is True, "menu_owner_only_source")
    old = files["checklist-before.html"].decode("utf-8")
    new = files["checklist-after.html"].decode("utf-8")
    match = re.search(r'<article class="checklist-item" data-key="proposal">[\s\S]*?</article>', old)
    _require(match is not None and match.group().count("/admin2/?s=map") == 2, "checklist_original_article")
    _require(new == old[:match.start()] + match.group().replace("/admin2/?s=map", "/admin2/?s=proposal") + old[match.end():], "checklist_only_two_urls")
    endpoint = files["proposal-frame.php"].decode("utf-8")
    payload = re.search(r"\$html = base64_decode\('([A-Za-z0-9+/=]+)', true\);", endpoint)
    bridge = re.search(r"\$bridge = base64_decode\('([A-Za-z0-9+/=]+)', true\);", endpoint)
    csp = re.search(r'header\("(Content-Security-Policy: [^"\n]+)"\);', endpoint)
    _require(payload is not None and bridge is not None and csp is not None, "prepared_endpoint_literals")
    files["_demo"] = base64.b64decode(payload.group(1), validate=True).decode("utf-8")
    patterns = re.findall(r'--vs-pat\s*:\s*url\("data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)"\)', files["_demo"])
    _require(len(patterns) == 1, "one_embedded_pattern_asset")
    pattern_bytes = base64.b64decode(patterns[0], validate=True)
    _require(len(pattern_bytes) == PATTERN_PIN["size_bytes"] and _hash(pattern_bytes) == PATTERN_PIN["sha256"],
             "embedded_pattern_source_pin")
    files["_pattern_base64"] = patterns[0]
    files["_bridge"] = base64.b64decode(bridge.group(1), validate=True).decode("utf-8")
    files["_csp"] = csp.group(1).split(": ", 1)[1]
    _require(files["_csp"].count("$nonce") == 1 and "$" not in files["_csp"].replace("$nonce", ""), "csp_only_nonce_variable")
    _require(len(re.findall(r"<script\b", files["_demo"], re.I)) == 3, "three_original_scripts")
    _require(not re.search(r"\b(?:fetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|document\.cookie)", files["_demo"]), "mock_no_business_network_code")
    files["_summary"] = {"manifest_sha256": _hash(raw_manifest), "files_verified": len(INPUT_NAMES),
                          "menu_owner_only_source": True, "menu_keys_preserved": True,
                          "checklist_only_two_urls": True, "embedded_pattern_source_pin": dict(PATTERN_PIN),
                          "site_source_freshness": "caller SDK responsibility"}
    return files


class _Fixture:
    """One bounded loopback server; only six fixed static routes, no disk serving."""
    def __init__(self, files):
        self.files = files
        self.failed_frame = False
        self.frame_counts = {"ok": 0, "unavailable": 0}
        self.request_counts = {"get": 0, "head": 0, "other": 0, "unknown_path": 0}
        self.nonce = "YXAxMjVmaXh0dXJlbm9uY2U="
        frame = re.sub(r"<script(?=\s|>)", '<script nonce="' + self.nonce + '"', files["_demo"], flags=re.I)
        self.frame = frame.replace("</body>", '<script nonce="' + self.nonce + '">' + files["_bridge"] + "</script></body>").encode("utf-8")
        self.csp = files["_csp"].replace("$nonce", self.nonce)
        body = """<!doctype html><html lang="ru" data-theme="dark"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>*{box-sizing:border-box}body{margin:0;font:15px sans-serif;background:#17172b;color:#e3e3f0}
main{padding:12px;max-width:1440px;margin:auto;--line:#666;--bg:#17172b}.vd-note{padding:12px;border:1px solid #888;border-radius:8px}
.vd-row{display:flex;gap:12px;flex-wrap:wrap;align-items:center}button{min-height:42px}
html[data-theme=light] body{background:white;color:#222}.fixture-tools{padding:8px 12px}</style></head><body>
<div class="fixture-tools"><button type="button" data-fixture-theme="light">Светлая</button>
<button type="button" data-fixture-theme="dark">Тёмная</button></div>
<div data-vd-root data-role="owner"><main id="vdContent"></main></div>
<script nonce="NONCE">
window.VSDash={role:'owner',demo:false,state:{screen:'proposal',timers:[]},screens:{},
registerScreen:function(k,f){if(this.screens[k])return false;this.screens[k]=f;return true},
rerender:function(){document.getElementById('vdContent').textContent='';this.screens.proposal(document.getElementById('vdContent'));}};
document.querySelectorAll('[data-fixture-theme]').forEach(function(b){b.addEventListener('click',function(){document.documentElement.setAttribute('data-theme',b.dataset.fixtureTheme);});});
</script><script nonce="NONCE" src="/admin2/assets/vs-dash-proposal.js"></script></body></html>"""
        self.page = body.replace("NONCE", self.nonce).encode("utf-8")
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def _reply(self, status, body=b"", kind="text/html; charset=utf-8", frame=False):
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store, private")
                self.send_header("X-Content-Type-Options", "nosniff")
                if frame:
                    self.send_header("Content-Security-Policy", outer.csp)
                    self.send_header("X-Frame-Options", "SAMEORIGIN")
                elif urlsplit(self.path).path == "/fixture":
                    self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'nonce-" + outer.nonce + "'; style-src 'unsafe-inline'; frame-src 'self'; base-uri 'none'; form-action 'none'")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def do_GET(self):
                outer.request_counts["get"] += 1
                route = urlsplit(self.path).path
                if route == "/fixture":
                    self._reply(200, outer.page)
                elif route == "/admin2/assets/vs-dash-proposal.js":
                    self._reply(200, outer.files["plugin.js"], "application/javascript; charset=utf-8")
                elif route == FRAME_PATH:
                    if outer.failed_frame:
                        outer.frame_counts["unavailable"] += 1
                        self._reply(503, "Макет временно недоступен".encode("utf-8"))
                    else:
                        outer.frame_counts["ok"] += 1
                        self._reply(200, outer.frame, frame=True)
                elif route in ("/checklist-before", "/checklist-after"):
                    self._reply(200, outer.files[route[1:] + ".html"])
                elif route == "/blank":
                    self._reply(200, b"<!doctype html><title>Fixture</title>")
                elif route == "/favicon.ico":
                    self._reply(204)
                else:
                    outer.request_counts["unknown_path"] += 1
                    self._reply(404)

            def do_HEAD(self):
                outer.request_counts["head"] += 1
                self._reply(405)

            def do_POST(self):
                outer.request_counts["other"] += 1
                self._reply(405)

            do_PUT = do_PATCH = do_DELETE = do_POST

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.origin = "http://127.0.0.1:" + str(self.server.server_address[1])
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        _require(not self.thread.is_alive(), "fixture_server_stopped")


class _Run:
    def __init__(self, driver, out, kind):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support.ui import WebDriverWait
        self.driver, self.By, self.Keys = driver, By, Keys
        self.wait = WebDriverWait(driver, 20, poll_frequency=0.1)
        self.output = Path(out)
        self.output.mkdir(parents=True, exist_ok=True)
        self.kind = kind
        self.phase = "initialization"
        self.started = time.monotonic()
        self.report = {"schema": "viksale-proposal-checks/v1", "stage_id": "AP-125", "kind": kind,
                       "ok": False, "checks": [], "screenshots": [], "javascript_severe": 0,
                       "other_severe": 0, "guard_snapshots": [], "business_writes": False,
                       "cookies_read_or_exported": False, "created_driver": False,
                       "started_at_utc": datetime.now(timezone.utc).isoformat()}
        self.original_handle = driver.current_window_handle
        self.original_rect = driver.get_window_rect()
        self.owned_handle = None
        self.preload = None
        self.metrics = False
        self.failed = False
        self.guard_origin = None
        self.pattern_base64 = None

    def check(self, condition, name):
        _require(condition, name)
        self.report["checks"].append(name)

    def open(self, origin):
        self.driver.switch_to.new_window("tab")
        self.owned_handle = self.driver.current_window_handle
        self.check(self.owned_handle != self.original_handle, "temporary_tab_created")
        self.driver.set_window_size(1440, 1100)
        self.driver.get_log("browser")
        self.guard_origin = origin
        source = _GUARD_JS.replace("__ORIGINS__", json.dumps([origin]))
        self.preload = self.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": source})["identifier"]

    def parent(self, origin):
        self.driver.switch_to.default_content()
        return self.driver.execute_script(_PARENT_STATE_JS.replace("__ORIGIN__", json.dumps(origin)).replace("__NOTICE__", json.dumps(OUTER_NOTICE, ensure_ascii=False)))

    def ready(self, origin, live=False):
        state = self.wait.until(lambda _d: (lambda s: s if s["complete"] and s["ready"] else False)(self.parent(origin)))
        for key in ("owner_without_view_as", "expected_origin", "notice_exact", "sandbox_exact", "frame_source_expected", "parent_cannot_read_frame_dom"):
            self.check(state[key], self.phase + "_" + key)
        self.check(state["frame_count"] == 1, self.phase + "_one_frame")
        if live:
            for key in ("canonical_proposal", "active_proposal", "menu_proposal_route", "menu_map_route"):
                self.check(state[key], self.phase + "_" + key)
        self.guard(state["guard"], self.phase + "_parent")
        return state

    def frame(self):
        self.driver.switch_to.default_content()
        element = self.wait.until(lambda d: d.find_element(self.By.CSS_SELECTOR, "iframe.vd-proposal-frame"))
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});", element)
        self.driver.switch_to.frame(element)
        # CDP document-start preload was observed missing in the opaque frame.
        # Instrument that same pinned frame before any native demo interaction.
        self.check(self.guard_origin is not None and self.driver.execute_script(
            "return location.origin===arguments[0]&&location.pathname==='/admin2/proposal-frame.php'&&window.origin==='null';",
            self.guard_origin) is True, self.phase + "_guard_target_is_expected_opaque_frame")
        existing = self.driver.execute_script("""
const g=window.__ap125Guard;
return {present:!!g,post_load:!!g&&g.__ap125CoverageMode==='post_load_before_interactions'};
""")
        self.check(isinstance(existing, dict) and type(existing.get("present")) is bool and
                   type(existing.get("post_load")) is bool, self.phase + "_frame_guard_probe_valid")
        installed_now = not existing["present"]
        if installed_now:
            self.driver.execute_script(_GUARD_JS.replace("__ORIGINS__", json.dumps([self.guard_origin])))
            self.driver.execute_script("""
if(!window.__ap125Guard)throw new Error('AP125_FRAME_GUARD_MISSING');
Object.defineProperty(window.__ap125Guard,'__ap125CoverageMode',{value:'post_load_before_interactions'});
""")
        snapshot = self.driver.execute_script("return window.__ap125Guard?window.__ap125Guard.snapshot():null;")
        coverage = "post_load_before_interactions" if installed_now or existing["post_load"] else "document_start_preload_present"
        self.report.setdefault("frame_guard_coverage", []).append({
            "phase": self.phase, "coverage": coverage, "installed_now": installed_now,
            "preload_present": coverage == "document_start_preload_present",
            "initial_load_network_guard_observed": coverage == "document_start_preload_present",
            "initial_load_checks": "separate_pinned_payload_CSP_nonce_static_resource_assertions",
            "dom_scripts_added": False, "csp_changed": False})
        if installed_now:
            zero_keys = ("blocked_fetch", "blocked_xhr", "blocked_form", "blocked_beacon", "blocked_socket",
                         "blocked_popup", "blocked_external_navigation", "fetch_reads", "xhr_reads",
                         "error_events", "rejections", "protection_xhr_count", "diagnostic_error_count")
            self.check(isinstance(snapshot, dict) and all(type(snapshot.get(key)) is int and snapshot[key] == 0
                       for key in zero_keys), self.phase + "_new_frame_guard_counters_zero")
        self.guard(snapshot, self.phase + "_frame_before_interactions")
        return element

    def frame_state(self):
        self.check(isinstance(self.pattern_base64, str) and bool(self.pattern_base64), "expected_pattern_asset_initialized")
        return self.driver.execute_script(_FRAME_STATE_JS, self.pattern_base64)

    def guard(self, state, label):
        # Preserve safe diagnostics even when the first guard assertion fails.
        self.report["guard_snapshots"].append(
            {"phase": label, **state} if isinstance(state, dict)
            else {"phase": label, "guard_present": False})
        self.check(isinstance(state, dict), label + "_guard_present")
        blocked_keys = ("blocked_fetch", "blocked_xhr", "blocked_form", "blocked_beacon",
                        "blocked_socket", "blocked_popup", "blocked_external_navigation")
        self.check(all(type(state.get(key)) is int and state[key] >= 0 for key in blocked_keys),
                   label + "_complete_blocked_counters")
        classified = state.get("protection_xhr_count")
        self.check(type(classified) is int and 0 <= classified <= state["blocked_xhr"],
                   label + "_valid_protection_xhr_count")
        self.check(state["blocked_xhr"] == classified and
                   all(value == 0 for key, value in state.items()
                       if key.startswith("blocked_") and key != "blocked_xhr"),
                   label + "_no_site_or_unknown_attempts")
        resource_keys = ("external_resource_count", "protection_external_resource_count",
                         "unknown_external_resource_count")
        self.check(all(type(state.get(key)) is int and state[key] >= 0 for key in resource_keys),
                   label + "_complete_resource_counters")
        self.check(state["unknown_external_resource_count"] == 0 and
                   state["external_resource_count"] == state["protection_external_resource_count"],
                   label + "_only_classified_protection_resources")
        resources = state.get("resource_diagnostics")
        providers = resources.get("external_by_provider") if isinstance(resources, dict) else None
        self.check(isinstance(providers, dict) and type(providers.get("kaspersky")) is int and
                   providers["kaspersky"] == state["external_resource_count"] and
                   type(providers.get("OTHER")) is int and providers["OTHER"] == 0 and
                   type(resources.get("unparsed_count")) is int and resources["unparsed_count"] == 0,
                   label + "_no_unknown_resource_diagnostics")
        self.check(type(state.get("diagnostic_error_count")) is int and state["diagnostic_error_count"] == 0,
                   label + "_no_diagnostic_errors")
        self.check(all(type(state.get(key)) is int and state[key] == 0
                       for key in ("error_events", "rejections")), label + "_no_js_errors")

    def click(self, element):
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});", element)
        self.wait.until(lambda d: d.execute_script("""
const e=arguments[0],r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
if(!r.width||!r.height||x<0||y<0||x>=innerWidth||y>=innerHeight)return false;
const top=document.elementFromPoint(x,y);return top===e||!!(top&&e.contains(top));
""", element) and element.is_enabled())
        element.click()

    def nav(self, target):
        self.check(target in NAV_IDS, "whitelisted_demo_target")
        button = self.driver.find_element(self.By.CSS_SELECTOR, '#nav button[data-go="' + target + '"]')
        burger = self.driver.find_element(self.By.ID, "burger")
        if burger.is_displayed() and not self.driver.execute_script("return document.querySelector('.side').classList.contains('open');"):
            self.click(burger)
        self.click(button)
        self.wait.until(lambda d: d.execute_script("return document.querySelectorAll('section.scr.on').length===1&&document.querySelector('section.scr.on').id===arguments[0];", "s-" + target))
        self.check(self.driver.execute_script("return document.querySelector('#nav button[aria-current=page]')?.dataset.go===arguments[0];", target), "native_demo_" + target)

    def popup_checks(self):
        self.nav("today")
        self.click(self.driver.find_element(self.By.CSS_SELECTOR, '#s-today [data-win="support"]'))
        self.wait.until(lambda d: d.find_element(self.By.ID, "winBg").get_attribute("class").split().count("on") == 1)
        self.check(self.driver.execute_script("return document.getElementById('winT')?.textContent==='Обращения'&&document.querySelector('#win [data-hint=\"w.close\"]')!==null;"), "demo_support_info_dialog")
        self.driver.switch_to.active_element.send_keys(self.Keys.ESCAPE)
        self.wait.until(lambda d: not d.execute_script("return document.getElementById('winBg').classList.contains('on');"))
        self.check(True, "native_escape_closes_dialog")
        self.nav("automod")
        self.click(self.driver.find_element(self.By.CSS_SELECTOR, '#s-automod [data-win="pkg32"]'))
        self.wait.until(lambda d: d.execute_script("return document.getElementById('winBg').classList.contains('on');"))
        self.check(self.driver.execute_script("return document.getElementById('winT')?.textContent==='Автомодератор';"), "demo_package_info_dialog")
        self.click(self.driver.find_element(self.By.CSS_SELECTOR, '#win [data-hint="w.close"]'))
        self.wait.until(lambda d: not d.execute_script("return document.getElementById('winBg').classList.contains('on');"))
        self.check(True, "native_close_closes_dialog")
        self.nav("today")

    def viewport(self, width):
        self.driver.switch_to.default_content()
        self.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
        self.metrics = True
        self.wait.until(lambda d: d.execute_script("return innerWidth;") == width)

    def validate_frame(self, label):
        state = self.frame_state()
        # The fixed frame-state schema contains IDs, flags, counts, theme and safe guard enums.
        # Preserve it before any assertion; never include HTML, nonces, headers or storage.
        self.report.setdefault("frame_snapshots", []).append(
            {"phase": label, **state} if isinstance(state, dict)
            else {"phase": label, "frame_state_present": False})
        self.check(state["ready"] and len(state["screen_ids"]) == 21 and set(state["screen_ids"]) == set(NAV_IDS) and state["nav_ids"] == list(NAV_IDS), label + "_21_screens_and_sidebar")
        for key in ("opaque_origin", "local_storage_denied", "parent_dom_denied", "notice_present",
                    "notice_states_fiction", "all_scripts_have_nonce", "embedded_svg_present"):
            self.check(state[key], label + "_" + key)
        self.check(state["script_count"] == 4 and state["forms"] == 0 and state["external_active_tags"] == 0, label + "_static_resources")
        self.check(state["scroll_width"] <= state["viewport_width"] + 1, label + "_no_horizontal_overflow")
        self.guard(state["guard"], label + "_frame")
        return state

    def screenshot(self, width):
        self.driver.switch_to.default_content()
        frame = self.driver.find_element(self.By.CSS_SELECTOR, "iframe.vd-proposal-frame")
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});", frame)
        last = None
        last_diagnostic = None
        attempts = 0

        def safe(_d):
            nonlocal last, last_diagnostic, attempts
            value = self.driver.execute_script(_SCREENSHOT_STATE_JS, frame)
            attempts += 1
            layout = [value["geometry"], value["viewport"], value["insets"]]
            stable = value["safe"] and last is not None and last["safe"] and layout == last["layout"]
            last = {"safe": value["safe"], "layout": layout}
            self.report.setdefault("screenshot_diagnostics", {})[str(width)] = {
                "phase": self.phase, "attempts": attempts, "stable": stable, **value}
            diagnostic = json.dumps(value, sort_keys=True)
            if attempts == 1 or diagnostic != last_diagnostic or stable:
                self.save_report()
            last_diagnostic = diagnostic
            return value if stable else False

        try:
            geometry = self.wait.until(safe)
        finally:
            # Preserve the last safe numeric/enumerated sample even on timeout.
            self.save_report()
        name = "proposal-" + self.kind + "-" + str(width) + ".png"
        data = frame.screenshot_as_png
        (self.output / name).write_bytes(data)
        self.report["screenshots"].append({"path": name, "size_bytes": len(data), "sha256": _hash(data),
                                           "static_demo_iframe_only": True, "geometry": geometry["geometry"]})

    def interactive(self, origin, live=False):
        original_theme = self.driver.execute_script("return document.documentElement.getAttribute('data-theme');")
        try:
            self.phase = "theme"
            for theme in ("light", "dark"):
                self.driver.switch_to.default_content()
                if live:
                    # Test plugin's observer only in this temporary document.
                    # Never call the real theme control: it persists preferences.
                    self.driver.execute_script("document.documentElement.setAttribute('data-theme',arguments[0]);", theme)
                else:
                    self.click(self.driver.find_element(self.By.CSS_SELECTOR, '[data-fixture-theme="' + theme + '"]'))
                self.frame()
                self.wait.until(lambda d: d.execute_script("return document.documentElement.getAttribute('data-theme');") == theme)
                self.validate_frame("theme_" + theme)
            self.report["themes"] = {"light": True, "dark": True, "persistent_preferences_changed": False,
                                     "mode": "temporary_document_attribute" if live else "native_fixture_controls"}
        finally:
            self.driver.switch_to.default_content()
            self.driver.execute_script("if(arguments[0]===null)document.documentElement.removeAttribute('data-theme');else document.documentElement.setAttribute('data-theme',arguments[0]);", original_theme)
        views = []
        self.report["viewports"] = views
        self.report["native_navigation_total"] = 0
        for width in (1280, 768, 375):
            self.phase = "viewport_" + str(width)
            self.viewport(width)
            parent = self.ready(origin, live=live)
            self.check(parent["scroll_width"] <= width + 1, self.phase + "_outer_no_overflow")
            self.frame()
            self.wait.until(lambda d: d.execute_script("return document.documentElement.getAttribute('data-theme');") == parent["theme"])
            for target in NAV_IDS:
                self.nav(target)
                self.check(self.driver.execute_script("return document.documentElement.scrollWidth<=innerWidth+1;"), self.phase + "_overflow_" + target)
            self.popup_checks()
            inner = self.validate_frame(self.phase)
            self.check(inner["theme"] == parent["theme"], self.phase + "_theme_inherited")
            views.append({"width": width, "iframe_viewport_width": inner["viewport_width"], "native_navigation_count": len(NAV_IDS),
                          "popups_escape_close": True, "no_horizontal_overflow": True, "screenshot_verified": False})
            self.report["native_navigation_total"] = sum(view["native_navigation_count"] for view in views)
            self.save_report()
            self.screenshot(width)
            views[-1]["screenshot_verified"] = True
            self.save_report()
        self.report["viewports"] = views
        self.report["native_navigation_total"] = len(NAV_IDS) * len(views)

    def drain_errors(self):
        rows = self.driver.get_log("browser")
        self.report["javascript_severe"] += sum(r.get("level") == "SEVERE" and r.get("source") == "javascript" for r in rows)
        self.report["other_severe"] += sum(r.get("level") == "SEVERE" and r.get("source") != "javascript" for r in rows)
        self.check(self.report["javascript_severe"] == 0, self.phase + "_no_browser_javascript_errors")

    def error(self, exc):
        self.failed = True
        self.report.update(ok=False, error_phase=self.phase, error_type=type(exc).__name__)
        if isinstance(exc, AssertionError) and re.fullmatch(r"[a-zA-Z0-9_:.-]{1,180}", str(exc)):
            self.report["failed_check"] = str(exc)

    def cleanup(self):
        errors = []
        if self.owned_handle is not None:
            try:
                self.driver.switch_to.window(self.owned_handle)
                self.driver.switch_to.default_content()
                if self.preload:
                    self.driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": self.preload})
                    self.preload = None
                if self.metrics:
                    self.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
                    self.metrics = False
            except Exception as exc:
                errors.append(type(exc).__name__)
            try:
                self.driver.switch_to.window(self.owned_handle)
                self.driver.close()
                self.report["temporary_tab_closed"] = True
            except Exception as exc:
                errors.append(type(exc).__name__)
        try:
            self.driver.switch_to.window(self.original_handle)
            self.driver.set_window_rect(**self.original_rect)
            self.report["original_tab_restored"] = True
        except Exception as exc:
            errors.append(type(exc).__name__)
        self.report["cleanup_error_count"] = len(errors)
        if errors:
            self.failed = True
            self.report.update(ok=False, cleanup_error_types=sorted(set(errors)))
        self.report["elapsed_seconds"] = round(time.monotonic() - self.started, 2)
        self.save_report()

    def save_report(self):
        path = "proposal_mock_preflight.json" if self.kind == "mock" else "proposal_acceptance.json"
        (self.output / path).write_text(json.dumps(self.report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def finish(self):
        if self.failed:
            raise AssertionError("ap125_" + self.kind + "_failed_at_" + self.report.get("error_phase", "cleanup")) from None
        return self.report


def _check_nonce_policy(run):
    run.phase = "nonce_policy_probe"
    run.frame()
    run.driver.execute_script("""
window.__ap125NonceProbe={ran:false,blocked:0};
window.__ap125NonceListener=function(e){if(e.violatedDirective.indexOf('script-src')===0&&e.blockedURI==='inline')window.__ap125NonceProbe.blocked++;};
document.addEventListener('securitypolicyviolation',window.__ap125NonceListener);
const s=document.createElement('script');s.id='ap125-invalid-nonce-probe';s.textContent='window.__ap125NonceProbe.ran=true;';
document.head.appendChild(s);
""")
    try:
        run.wait.until(lambda d: d.execute_script("return window.__ap125NonceProbe.blocked>0||window.__ap125NonceProbe.ran;"))
        values = run.driver.execute_script("return {blocked:window.__ap125NonceProbe.blocked,ran:window.__ap125NonceProbe.ran};")
        run.check(values["blocked"] >= 1 and not values["ran"], "browser_blocks_script_without_nonce")
        run.report["nonce_policy"] = {"valid_scripts_run": True, "missing_nonce_script_blocked": True,
                                     "expected_security_violations": values["blocked"]}
    finally:
        run.driver.execute_script("""
document.getElementById('ap125-invalid-nonce-probe')?.remove();
document.removeEventListener('securitypolicyviolation',window.__ap125NonceListener);
delete window.__ap125NonceListener;delete window.__ap125NonceProbe;
""")
        run.driver.switch_to.default_content()


def _check_retry(run, fixture):
    run.phase = "fixture_http503"
    fixture.failed_frame = True
    before = dict(fixture.frame_counts)
    run.driver.get(fixture.origin + "/fixture")
    run.wait.until(lambda d: run.parent(fixture.origin)["loading"])
    run.driver.execute_script("window.postMessage({type:'viksale-proposal-ready',version:1,screens:21,navigation:21},'*');")
    run.check(not run.parent(fixture.origin)["ready"], "foreign_ready_message_ignored")
    run.wait.until(lambda d: run.parent(fixture.origin)["unavailable"])
    failed_counts = dict(fixture.frame_counts)
    run.check(failed_counts["unavailable"] == before["unavailable"] + 1 and failed_counts["ok"] == before["ok"], "one_real_fixture_http503_no_auto_retry")
    button = run.driver.find_element(run.By.CSS_SELECTOR, "[data-proposal-retry]")
    run.check(button.is_displayed(), "native_retry_visible")
    run.driver.execute_script("""
window.__ap125TrustedRetry=0;arguments[0].addEventListener('click',function(e){if(e.isTrusted)window.__ap125TrustedRetry++;},{capture:true,once:true});
""", button)
    fixture.failed_frame = False
    run.phase = "fixture_native_retry"
    run.click(button)
    state = run.ready(fixture.origin)
    run.check(run.driver.execute_script("return window.__ap125TrustedRetry===1;"), "retry_click_is_trusted")
    run.check(fixture.frame_counts["ok"] == failed_counts["ok"] + 1 and fixture.frame_counts["unavailable"] == failed_counts["unavailable"], "retry_one_new_get_200")
    run.frame()
    run.validate_frame("retry")
    run.nav("people")
    run.nav("today")
    run.driver.switch_to.default_content()
    run.report["retry"] = {"scope": "local HTTP fixture; not PHP failure injection", "http503": 1,
                            "native_trusted_click": True, "new_http200": 1, "ready": state["ready"]}


def _check_fixture_storage(run, fixture):
    run.phase = "fixture_checklist_storage"
    driver = run.driver
    original = None
    captured = False
    try:
        driver.get(fixture.origin + "/checklist-before")
        run.wait.until(lambda d: d.execute_script("return document.readyState==='complete'&&document.querySelectorAll('.checklist-item[data-key]').length===126;"))
        original = driver.execute_script("return localStorage.getItem(arguments[0]);", STORAGE_KEY)
        captured = True
        keys = driver.execute_script("return [...document.querySelectorAll('.checklist-item[data-key]')].map(e=>e.dataset.key);")
        run.check(len(keys) == len(set(keys)) == 126 and "proposal" in keys and "map" in keys, "fixture_126_unique_keys")
        items = {key: {"checked": key == "proposal",
                       "note": "fixture-proposal" if key == "proposal" else "fixture-map" if key == "map" else ""} for key in keys}
        raw = json.dumps({"schema": "viksale-admin-checklist", "version": 1, "site": SITE,
                          "savedAt": "2026-11-25T00:00:00.000Z", "items": items}, ensure_ascii=False, separators=(",", ":"))
        driver.execute_script("localStorage.setItem(arguments[0],arguments[1]);", STORAGE_KEY, raw)
        driver.get(fixture.origin + "/checklist-after")
        run.wait.until(lambda d: d.execute_script("return document.readyState==='complete'&&document.getElementById('check-proposal')?.checked===true;"))
        state = driver.execute_script("""
return {proposal:document.getElementById('check-proposal').checked,map:document.getElementById('check-map').checked,
notes:document.getElementById('note-proposal').value==='fixture-proposal'&&document.getElementById('note-map').value==='fixture-map',
storage_unchanged:localStorage.getItem(arguments[0])===arguments[1],
proposal_link:document.querySelector('[data-key=proposal] .item-link').getAttribute('href')===arguments[2]+'/admin2/?s=proposal',
map_link:document.querySelector('[data-key=map] .item-link').getAttribute('href')===arguments[2]+'/admin2/?s=map'};
""", STORAGE_KEY, raw, SITE)
        run.check(state["proposal"] and not state["map"] and all(state[k] for k in ("notes", "storage_unchanged", "proposal_link", "map_link")), "existing_fixture_progress_survives_url_change")
        run.guard(driver.execute_script("return window.__ap125Guard.snapshot();"), "checklist_fixture")
        run.report["checklist_storage"] = {"scope": "loopback fixture only", "keys": 126,
                                           "proposal_and_map_independent": True, "progress_preserved": True,
                                           "real_site_storage_accessed": False}
    finally:
        if captured:
            driver.switch_to.default_content()
            driver.get(fixture.origin + "/blank")
            driver.execute_script("if(arguments[1]===null)localStorage.removeItem(arguments[0]);else localStorage.setItem(arguments[0],arguments[1]);", STORAGE_KEY, original)
            restored = driver.execute_script("return localStorage.getItem(arguments[0])===arguments[1];", STORAGE_KEY, original)
            run.check(restored, "fixture_storage_exactly_restored")
            run.report["fixture_storage_exactly_restored"] = True


def run_proposal_mock_preflight(driver, out, inputs_dir=None):
    """Pre-installation mock test. One existing driver; no requests to SITE."""
    import sbx  # Cloud Agent SDK presence; this module calls no SDK methods.
    run = _Run(driver, out, "mock")
    fixture = None
    try:
        files = _inputs(inputs_dir)
        run.pattern_base64 = files["_pattern_base64"]
        run.report["inputs"] = files["_summary"]
        run.report["scope"] = "Local HTTP fixture of the pinned payload/plugin; no PHP auth or site acceptance"
        run.report["site_requested"] = False
        fixture = _Fixture(files)
        run.open(fixture.origin)
        run.phase = "mock_initial"
        driver.get(fixture.origin + "/fixture")
        run.ready(fixture.origin)
        run.interactive(fixture.origin)
        _check_nonce_policy(run)
        _check_retry(run, fixture)
        _check_fixture_storage(run, fixture)
        run.drain_errors()
        run.check(fixture.request_counts["other"] == fixture.request_counts["unknown_path"] == 0, "fixture_only_whitelisted_gets")
        run.report["fixture_http"] = {"frame_status_counts": dict(fixture.frame_counts),
                                     "requests": dict(fixture.request_counts), "nonce_source": "exact prepared endpoint CSP"}
        run.report["ok"] = True
    except Exception as exc:
        run.error(exc)
    finally:
        if fixture is not None:
            try:
                if run.owned_handle is not None:
                    driver.switch_to.window(run.owned_handle)
                    driver.switch_to.default_content()
                    driver.get("about:blank")
            except Exception as exc:
                run.error(exc)
            try:
                fixture.close()
                run.report["fixture_server_stopped"] = True
            except Exception as exc:
                run.error(exc)
        run.cleanup()
    return run.finish()


def _native_menu(run, key, title):
    run.driver.switch_to.default_content()
    run.viewport(1280)
    search = run.driver.find_element(run.By.CSS_SELECTOR, "#vdSide .vd-find input[type=search]")
    run.click(search)
    search.send_keys(run.Keys.CONTROL, "a", run.Keys.NULL)
    search.send_keys(title)
    link = run.driver.find_element(run.By.CSS_SELECTOR, '#vdSide a[data-key="' + key + '"]')
    run.check(link.get_attribute("href") == SITE + "/admin2/?s=" + key, "native_menu_href_" + key)
    run.click(link)
    run.wait.until(lambda d: urlsplit(d.current_url).scheme == "https" and urlsplit(d.current_url).netloc == "cc131013.tw1.ru"
                   and urlsplit(d.current_url).path == "/admin2/" and parse_qs(urlsplit(d.current_url).query).get("s") == [key])
    run.check(True, "native_menu_route_" + key)


def run_proposal_acceptance(driver, out, server_menu_path, inputs_dir=None):
    """After deployment. server_menu_path must be a fresh SDK readback, not a repo copy."""
    import sbx  # Caller has checked SDK/profile/stream; no SDK calls are made here.
    run = _Run(driver, out, "live")
    try:
        files = _inputs(inputs_dir)
        run.pattern_base64 = files["_pattern_base64"]
        run.report["inputs"] = files["_summary"]
        actual_menu = Path(server_menu_path).read_bytes()
        run.check(actual_menu == files["menu-after.json"], "fresh_server_menu_exact_prepared_bytes")
        run.report["server_menu"] = {"source": "caller-supplied fresh SDK readback", "size_bytes": len(actual_menu),
                                    "sha256": _hash(actual_menu), "owner_only": True,
                                    "canonical_proposal": True, "map_unchanged": True}
        run.report["scope"] = "Real owner route and static mock; native interactions are confined to the mock"
        run.report["role_limitations"] = {"real_other_staff_session": "not_tested", "view_as_not_entered": True}
        run.open(SITE)
        run.phase = "owner_and_native_route"
        driver.get(MAP_URL)
        run.wait.until(lambda d: d.execute_script("const r=document.querySelector('[data-vd-root]');return document.readyState==='complete'&&r&&r.dataset.role==='owner'&&!r.dataset.viewas&&document.querySelector('#vdSide a[data-key=proposal]');"))
        _native_menu(run, "proposal", "Макет-предложение")
        run.ready(SITE, live=True)
        run.phase = "direct_proposal"
        driver.get(PROPOSAL_URL)
        run.ready(SITE, live=True)
        run.phase = "reload_proposal"
        driver.refresh()
        run.ready(SITE, live=True)
        run.phase = "endpoint_read_contract"
        owner = driver.execute_async_script(_HTTP_CHECK_JS, False, "GET")
        head = driver.execute_async_script(_HTTP_CHECK_JS, False, "HEAD")
        anon = driver.execute_async_script(_HTTP_CHECK_JS, True, "GET")
        header_keys = ("csp_sandbox", "csp_connect_none", "csp_form_none", "csp_frame_none",
                       "csp_base_none", "csp_images_data_only", "csp_nonce", "cache_no_store", "nosniff")
        run.check(owner.get("status") == 200 and owner.get("fixed_demo_notice") and owner.get("script_count") == 4
                  and owner.get("nonce_bindings") and all(owner.get(k) for k in header_keys), "owner_endpoint_html_headers_nonce")
        run.check(head.get("status") == 200 and head.get("head_body_empty") and all(head.get(k) for k in header_keys), "owner_endpoint_head_headers")
        run.check(anon.get("status") == 404 and anon.get("no_mock_payload") and not anon.get("opaque_redirect"), "unauthenticated_endpoint_404_without_payload")
        run.report["endpoint_http"] = {"owner_get": owner, "owner_head": head, "anonymous_get": anon}
        checklist = driver.execute_async_script(_CHECKLIST_HTTP_JS)
        run.check(checklist.get("status") == 200 and checklist.get("count") == checklist.get("unique_keys") == 126
                  and checklist.get("proposal_link") and checklist.get("map_link"), "live_checklist_links_126")
        run.report["checklist_http"] = checklist
        run.ready(SITE, live=True)
        run.interactive(SITE, live=True)
        run.phase = "map_stays_separate"
        _native_menu(run, "map", "Карта: старое")
        run.wait.until(lambda d: d.execute_script("return !document.querySelector('iframe.vd-proposal-frame')&&window.VSDash?.state?.screen==='map';"))
        run.check(True, "map_is_not_proposal")
        _native_menu(run, "proposal", "Макет-предложение")
        run.ready(SITE, live=True)
        run.frame()
        run.validate_frame("final_live")
        run.driver.switch_to.default_content()
        run.drain_errors()
        run.report["site_storage_read_or_written_by_test"] = False
        run.report["ok"] = True
    except Exception as exc:
        run.error(exc)
    finally:
        run.cleanup()
    return run.finish()
