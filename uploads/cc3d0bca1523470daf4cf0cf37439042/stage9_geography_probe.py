"""Native desktop pickers on one already allocated owned, unsent Stage 9 draft.

No login, new draft, publication, photo, address-book selection/write, GPS, map,
admin write, SQL write, or browser creation/quit. The caller owns the driver.
Only execute=True operates the browser. Runtime journals use sbx.write_local_file.
Source contract: COPY-VikSale 8ea5a8495145d75d67e162bea3011eb8930ad918.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any


SOURCE_COMMIT = "8ea5a8495145d75d67e162bea3011eb8930ad918"
SITE = "https://cc131013.tw1.ru"
STREAM = "stream_224b355297"
CITY = "Москва"
ADDRESS = "Красная площадь"
CATEGORY = 575
_MARKER = re.compile(r"^QA-20261125-[A-Za-z0-9]{6,16}$")
_CITY_ID = re.compile(r"^(?:s)?[1-9][0-9]{0,9}$")
_HEX64 = re.compile(r"^[a-f0-9]{64}$")


class GeographyProbeError(RuntimeError):
    """Only fixed diagnostic codes; raw Selenium/server errors are never journaled."""


def _need(value: Any, code: str) -> None:
    if not value:
        raise GeographyProbeError(code)


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _integer(value: Any) -> int:
    _need(not isinstance(value, bool), "INTEGER_SHAPE")
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise GeographyProbeError("INTEGER_SHAPE") from None
    _need(str(result) == str(value) or type(value) is int, "INTEGER_SHAPE")
    return result


def _validate(cfg: dict[str, Any]) -> None:
    _need(isinstance(cfg, dict), "CONFIG_REQUIRED")
    _need(str(cfg.get("base_url", "")).rstrip("/") == SITE, "SITE_SCOPE")
    _need(cfg.get("stream_id") == STREAM, "STREAM_SCOPE")
    _need(cfg.get("source_commit", SOURCE_COMMIT) == SOURCE_COMMIT, "SOURCE_SCOPE")
    for key in ("expected_user_id", "expected_public_id", "draft_id"):
        _need(type(cfg.get(key)) is int and cfg[key] > 0, "CONFIG_ID_REQUIRED")
    _need(cfg.get("category_id") == CATEGORY, "CATEGORY_SCOPE")
    _need(isinstance(cfg.get("marker"), str) and _MARKER.fullmatch(cfg["marker"]),
          "MARKER_SCOPE")
    _need(not cfg.get("listing_id") and cfg.get("draft_id") not in (2, 3),
          "NEW_UNSENT_FIXTURE_REQUIRED")
    _need(cfg.get("city_name", CITY) == CITY and cfg.get("address_text", ADDRESS) == ADDRESS,
          "PUBLIC_LOCATION_SCOPE")
    _need(cfg.get("address_mode", "allow_typed_if_unavailable") in
          ("require_suggestion", "allow_typed_if_unavailable"), "ADDRESS_MODE")
    _need(type(cfg.get("check_home_city", True)) is bool, "HOME_CITY_MODE")
    _need(type(cfg.get("timeout_seconds", 45)) is int
          and 15 <= cfg.get("timeout_seconds", 45) <= 90, "TIMEOUT_SCOPE")
    for key in ("expected_initial_data_sha256", "expected_initial_row_sha256"):
        _need(isinstance(cfg.get(key), str) and _HEX64.fullmatch(cfg[key]),
              "INITIAL_HASH_REQUIRED")


class GeographyOracle:
    """Reuse the reviewed read-only SDK adapter; project only exact fixture data."""

    def __init__(self) -> None:
        from stage9_revision_probe import ReadOnlyDraftOracle
        self.reader = ReadOnlyDraftOracle()
        self.prepared = False
        self.ads_fingerprint = ""

    def prepare(self) -> None:
        if self.prepared:
            return
        self.reader.prepare()
        for table, required in (
            ("vs_user_addresses", {"user_id", "deleted_at", "is_default"}),
            ("ads", {"id", "user_id", "status", "title"}),
        ):
            columns = {row.get("Field") for row in self.reader.rows("DESCRIBE " + table)}
            _need(all(isinstance(c, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", c)
                      for c in columns) and required <= columns, "ORACLE_SCHEMA")
            if table == "ads":
                parts = ["CONCAT('" + c + "=',IFNULL(HEX(CAST(`" + c
                         + "` AS CHAR)),'NULL'))" for c in sorted(columns)]
                self.ads_fingerprint = "SHA2(CONCAT_WS('|'," + ",".join(parts) + "),256)"
        self.prepared = True

    def __call__(self, cfg: dict[str, Any]) -> dict[str, Any]:
        from stage9_revision_probe import fixture_data
        self.prepare()
        uid, draft_id, marker = cfg["expected_user_id"], cfg["draft_id"], cfg["marker"]
        one = self.reader.one
        account = one(
            "SELECT (public_id=?) AS public_matches,(status='active') AS active_ok,"
            "(email_verified_at IS NOT NULL) AS email_ok FROM users WHERE id=? LIMIT 2",
            [cfg["expected_public_id"], uid])
        _need(all(_integer(v) == 1 for v in account.values()), "ACCOUNT_MAPPING")
        addresses = one(
            "SELECT COUNT(*) AS n,COALESCE(MAX(is_default),0) AS has_default "
            "FROM vs_user_addresses WHERE user_id=? AND deleted_at IS NULL", [uid])
        counts = one(
            "SELECT COUNT(*) AS n,MAX(id) AS only_id FROM vs_addad_drafts "
            "WHERE user_id=? AND kind='draft' AND LOCATE(?,data)>0", [uid, marker])
        ads = one("SELECT COUNT(*) AS n FROM ads WHERE user_id=? AND LOCATE(?,title)>0",
                  [uid, marker])
        protected = one(
            "SELECT (status='closed') AS closed," + self.ads_fingerprint
            + " AS row_sha256 FROM ads WHERE id=28 AND user_id=? LIMIT 2", [uid])
        _need(isinstance(protected["row_sha256"], str)
              and _HEX64.fullmatch(protected["row_sha256"]), "PROTECTED_HASH_SHAPE")
        data = fixture_data(cfg)
        # JSON values are projected only as controlled public values or booleans.
        # No full draft JSON, address book, contact values, or user IDs leave SQL.
        q = lambda path: "JSON_UNQUOTE(JSON_EXTRACT(data,'$." + path + "'))"
        geo = "location."
        row = one(
            "SELECT id,(listing_id IS NULL) AS unsent,(kind='draft') AS kind_ok,"
            "SHA2(data,256) AS data_sha256," + self.reader.row_fingerprint + " AS row_sha256,"
            "created_at,updated_at,(" + q("title") + "=?) AS title_ok,(" + q("description")
            + "=?) AS description_ok,(CAST(" + q("category_id") + " AS UNSIGNED)=575) AS cat_ok,"
            "(JSON_LENGTH(JSON_EXTRACT(data,'$.photos'))=0) AS photos_empty,"
            "(JSON_EXTRACT(data,'$._vs_form') IS NULL) AS no_edit_envelope,"
            "(JSON_EXTRACT(data,'$.location') IS NOT NULL AND "
            "JSON_TYPE(JSON_EXTRACT(data,'$.location'))='OBJECT') AS has_location,"
            "(" + q(geo + "city") + "='Москва') AS city_ok,"
            "(" + q(geo + "address") + "='Красная площадь') AS address_ok,"
            "(COALESCE(" + q(geo + "address") + ",'') IN ('','Красная площадь')) AS address_safe,"
            "CASE WHEN " + q(geo + "city") + "='Москва' THEN " + q(geo + "city_id")
            + " ELSE NULL END AS city_id,"
            "(" + q(geo + "mode") + "='goods') AS mode_ok,"
            "(" + q(geo + "visibility") + "='area') AS visibility_ok,"
            "(COALESCE(" + q(geo + "address_id") + ",'null')='null') AS address_id_null,"
            "(COALESCE(" + q(geo + "lat") + ",'null')='null' AND COALESCE("
            + q(geo + "lng") + ",'null')='null') AS coords_null,"
            "(COALESCE(" + q(geo + "save_address") + ",'false')='false') AS save_address_false,"
            "CASE WHEN " + q(geo + "source") + " IN ('typed','suggest') THEN "
            + q(geo + "source") + " ELSE NULL END AS location_source "
            "FROM vs_addad_drafts WHERE id=? AND user_id=? AND LOCATE(?,data)>0 LIMIT 2",
            [data["title"], data["description"], draft_id, uid, marker])
        state: dict[str, Any] = {
            "controlled_account_matches": True, "draft_id": _integer(row["id"]),
            "marker_draft_count": _integer(counts["n"]),
            "marker_draft_id_if_unique": _integer(counts["only_id"]) if _integer(counts["n"]) == 1 else None,
            "marker_listing_count": _integer(ads["n"]),
            "address_book_count": _integer(addresses["n"]),
            "address_book_has_default": _integer(addresses["has_default"]) != 0,
            "protected_listing_28_closed": _integer(protected["closed"]) == 1,
            "protected_listing_28_row_sha256": protected["row_sha256"],
            "data_sha256": row["data_sha256"], "row_sha256": row["row_sha256"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "no_listing": _integer(row["unsent"]) == 1,
            "kind_draft": _integer(row["kind_ok"]) == 1,
            "title_matches_initial": _integer(row["title_ok"]) == 1,
            "description_matches_initial": _integer(row["description_ok"]) == 1,
            "category_matches": _integer(row["cat_ok"]) == 1,
            "no_photos": _integer(row["photos_empty"]) == 1,
            "no_edit_envelope": _integer(row["no_edit_envelope"]) == 1,
        }
        for key in ("data_sha256", "row_sha256"):
            _need(isinstance(state[key], str) and _HEX64.fullmatch(state[key]), "DRAFT_HASH_SHAPE")
        for key in ("has_location", "city_ok", "address_ok", "address_safe", "mode_ok",
                    "visibility_ok", "address_id_null", "coords_null", "save_address_false"):
            state[key] = row.get(key) is not None and _integer(row[key]) == 1
        state["city_id"] = str(row["city_id"]) if row.get("city_id") and _CITY_ID.fullmatch(str(row["city_id"])) else None
        state["location_source"] = row.get("location_source")
        return state


def _fixture_ok(s: dict[str, Any], cfg: dict[str, Any]) -> bool:
    return (s.get("draft_id") == cfg["draft_id"] and s.get("marker_draft_count") == 1
            and s.get("marker_draft_id_if_unique") == cfg["draft_id"]
            and s.get("marker_listing_count") == 0 and s.get("address_book_count") == 0
            and not s.get("address_book_has_default") and all(s.get(k) is True for k in (
                "controlled_account_matches", "protected_listing_28_closed", "no_listing",
                "kind_draft", "title_matches_initial", "description_matches_initial",
                "category_matches", "no_photos", "no_edit_envelope", "address_safe",
                "address_id_null", "coords_null", "save_address_false")))


_GUARD_JS = r"""
(() => {
const C=__CONFIG__;
if(location.origin!==C.site || window.__stage9geo)return;
const S={events:[],active:0,seq:0,blocked:0,critical_blocked:0,suppressed_background:0,
 halted:false,config:null,schema:null,
 nativeSaveEvent:null,nativeSaveClicks:0};
const nativeFetch=window.fetch.bind(window), XO=XMLHttpRequest.prototype.open,
 XS=XMLHttpRequest.prototype.send;
const rec=(x)=>{S.events.push(x);if(S.events.length>400){S.events.shift();S.halted=true;}};
const publicAddress=x=>typeof x==='string'&&'Красная площадь'.startsWith(x);
const locSafe=L=>L==null||(typeof L==='object'&&!Array.isArray(L)
 && L.mode==='goods' && typeof L.city==='string'&&L.city.length<=80
 && typeof L.address==='string'&&publicAddress(L.address)
 && (!L.address||L.city==='Москва') && L.visibility==='area'
 && L.address_id==null&&L.lat==null&&L.lng==null&&L.save_address===false
 && ['typed','suggest'].includes(L.source));
const finalLoc=L=>!!L&&locSafe(L)&&L.city==='Москва'&&L.address==='Красная площадь'
 && /^(?:s)?[1-9][0-9]{0,9}$/.test(String(L.city_id||''));
const publicLoc=L=>finalLoc(L)?{mode:L.mode,city:L.city,city_id:String(L.city_id),
 address:L.address,lat:null,lng:null,visibility:L.visibility,address_id:null,
 save_address:false,source:L.source}:null;
function key(L){return finalLoc(L)?JSON.stringify(publicLoc(L)):null;}
function shownPath(u){
 if(u.origin!==C.site)return 'external_origin';
 const p=u.pathname;
 if(p.length>200||!/^\/[A-Za-z0-9_./%-]*$/.test(p))return 'same_origin_redacted_path';
 return p.split('/').map(v=>/^\d+$/.test(v)?':id':v.length>40?':segment':v).join('/');
}
function criticalPath(u){
 let p=u.pathname.toLowerCase();
 try{p=decodeURIComponent(p);p=decodeURIComponent(p);}catch(e){return true;}
 p=p.replace(/\\/g,'/').replace(/\/+/g,'/');
 return /^\/api\/v7\/(?:lk\/(?:addad|location)|lk-(?:addad|location))/.test(p)
  ||/^\/(?:admin2\/|api\/v7\/admin)/.test(p);
}
function request(url,method,body){
 let u;try{u=new URL(url,location.href);}catch(e){return {allowed:false,path:'invalid',critical:true};}
 const m=String(method||'GET').toUpperCase(), p=u.pathname;
 const known=/^\/api\/v7\/(?:lk\/(?:addad|location)\/[a-z-]+|cities\/[a-z]+|cats)$/.test(p);
 const x={seq:++S.seq,method:m,path:shownPath(u),tracked:known,critical:criticalPath(u),
  allowed:true,location_key:null};
 if(['GET','HEAD','OPTIONS'].includes(m)){
   if(p==='/api/v7/lk/addad/config'&&(u.searchParams.get('draft_id')!==String(C.draft)
       ||u.searchParams.has('id')))x.allowed=false;
   return x;
 }
 x.allowed=false;if(S.halted||u.origin!==C.site||m!=='POST')return x;
 let b;try{b=typeof body==='string'?JSON.parse(body):null;}catch(e){return x;}
 if(!b||Array.isArray(b)||typeof b!=='object')return x;
 if(p==='/api/v7/lk/addad/draft'){
   const d=b.data;
   x.allowed=Number(b.draft_id)===C.draft&&b.listing_id==null&&d&&typeof d==='object'
    &&Number(d.category_id)===575&&d.title===C.title&&d.description===C.description
    &&Array.isArray(d.photos)&&d.photos.length===0&&d.contact==='chat'
    &&d.autorenew===false&&d.consent===false&&!d._vs_form
    &&locSafe(b.location)&&(!d.location||locSafe(d.location));
   x.location_key=key(b.location);x.exact_draft=x.allowed;
   x.native_save_click=!!S.nativeSaveEvent?.isTrusted&&S.nativeSaveEvent.eventPhase!==0;
   x.native_save_serial=S.nativeSaveClicks;
 }else if(p==='/api/v7/lk/location/check'){
   x.allowed=(b.category_id==null||Number(b.category_id)===575)&&locSafe(b.location);
   x.location_key=key(b.location);x.category_id=b.category_id==null?null:Number(b.category_id);
 }else if(p==='/api/v7/lk/location/suggest'){
   x.allowed=b.city==='Москва'&&typeof b.q==='string'&&b.q.length>=3
    &&'Красная площадь'.startsWith(b.q);
 }
 return x;
}
function blocked(x){
 S.blocked++;x.blocked=true;x.finished=true;
 if(x.critical){S.critical_blocked++;S.halted=true;x.block_reason='critical_scope_violation';}
 else{S.suppressed_background++;x.block_reason='background_mutation_suppressed';}
 rec(x);
}
async function observe(x,status,j){
 x.http=status;x.finished=true;x.json_ok=!!j&&typeof j==='object';
 x.success=status>=200&&status<300&&x.json_ok&&!j.error;
 if(x.path==='/api/v7/lk/location/config'&&x.success){
   S.config={addresses_count:Array.isArray(j.addresses)?j.addresses.length:null,
    has_default:Array.isArray(j.addresses)?j.addresses.some(a=>a.is_default===true):null,
    suggest:j.flags?.suggest===true,offline:j.offline===true};
   if(S.config.addresses_count!==0||S.config.has_default!==false)S.halted=true;
 }
 if(x.path==='/api/v7/lk/addad/config'&&x.success){
   x.exact_draft=Number(j.draft?.id)===C.draft&&j.listing==null
     &&j.draft?.data?.title===C.title&&Array.isArray(j.draft?.data?.photos)
     &&j.draft.data.photos.length===0;
   if(!x.exact_draft)S.halted=true;
 }
 if(x.path==='/api/v7/lk/addad/schema'&&x.success){
   S.schema={id:Number(j.category?.id),title:j.category?.title==='Книги',kind:j.category?.kind==='goods'};
 }
 if(x.path==='/api/v7/lk/addad/draft'&&x.success){
   x.returned_id=Number(j.id);x.draft_revision=/^[a-f0-9]{64}$/.test(j.draft_revision||'')?j.draft_revision:null;
   if(x.returned_id!==C.draft)S.halted=true;
 }
 if(x.path==='/api/v7/lk/location/check')x.public_present=!!j?.public&&typeof j.public.line==='string';
 if(x.path==='/api/v7/lk/location/suggest')x.item_count=Array.isArray(j?.items)?j.items.length:null;
 rec(x);
}
window.fetch=async function(input,init){
 const u=typeof input==='string'||input instanceof URL?String(input):input?.url;
 const m=init?.method||input?.method||'GET';
 const x=request(u,m,init?.body);
 x.transport='fetch';
 if(!x.allowed){blocked(x);throw new Error('STAGE9_GUARD');}
 const tracked=x.tracked===true;if(tracked)S.active++;
 try{const r=await nativeFetch(input,init);
   if(tracked){let j=null;try{j=await r.clone().json();}catch(e){}await observe(x,r.status,j);}return r;
 }catch(e){if(tracked&&!x.finished){x.finished=true;x.transport_failed=true;rec(x);}throw e;}
 finally{if(tracked)S.active--;}
};
XMLHttpRequest.prototype.open=function(method,url){this.__s9={method,url};return XO.apply(this,arguments);};
XMLHttpRequest.prototype.send=function(body){
 const a=this.__s9||{},x=request(a.url,a.method,body);
 x.transport='xhr';
 if(!x.allowed){blocked(x);throw new Error('STAGE9_GUARD');}
 const tracked=x.tracked===true;if(tracked){S.active++;this.addEventListener('loadend',()=>{
   let j=null;try{j=this.responseType==='json'?this.response:JSON.parse(this.responseText);}catch(e){}
   observe(x,this.status,j).finally(()=>{S.active--;});},{once:true});}
 return XS.apply(this,arguments);
};
if(navigator.sendBeacon){navigator.sendBeacon=function(url,body){const x=request(url,'POST',body);x.allowed=false;x.transport='beacon';blocked(x);return false;};}
document.addEventListener('submit',e=>{e.preventDefault();e.stopImmediatePropagation();
 blocked({seq:++S.seq,method:'SUBMIT',path:'form',allowed:false,critical:true,transport:'ui'});},true);
document.addEventListener('click',e=>{
 if(e.isTrusted&&e.target.closest?.('#vslAddAd [data-act="save"]')){
   S.nativeSaveEvent=e;S.nativeSaveClicks++;
 }
 if(e.target.closest?.('#vaGo,[data-act="draft-new"],[data-act="draft-delete"],[data-act="saved"],[data-act="map"],[data-act="geo"]')){
 e.preventDefault();e.stopImmediatePropagation();blocked({seq:++S.seq,method:'UI',path:'forbidden_control',allowed:false,critical:true,transport:'ui'});}},true);
const summary=()=>({events:S.events.map(x=>({...x})),active:S.active,seq:S.seq,blocked:S.blocked,
 critical_blocked:S.critical_blocked,suppressed_background:S.suppressed_background,
 halted:S.halted,config:S.config,schema:S.schema,native_save_clicks:S.nativeSaveClicks});
Object.defineProperty(window,'__stage9geo',{value:{summary,halt:()=>{S.halted=true;},key,
 finalLoc,publicLoc},configurable:false});
})();
"""

_ACCOUNT_JS = r"""
let publicId=null,n=document.querySelector('.vs-page p.sub')?.lastChild;
if(n&&n.nodeType===Node.TEXT_NODE){const m=n.textContent.match(/· ID ([0-9]{1,12})\s*$/);if(m)publicId=Number(m[1]);}
return {origin_ok:location.origin===arguments[1],account_path:/^\/account\/?$/.test(location.pathname),
 heading_ok:document.querySelector('.vs-page h1')?.textContent.trim()==='Личный кабинет',
 own_public_id_matches:publicId===arguments[0],csrf_available:!!document.querySelector('meta[name="csrf-token"]')?.content,
 no_editor:!document.getElementById('vslAddAd')};
"""

_CATEGORY_PREFLIGHT = r"""
const done=arguments[arguments.length-1];
(async()=>{try{
 const r=await fetch('/api/v7/cats',{credentials:'same-origin',cache:'no-store'}),j=await r.json();
 const rows=Array.isArray(j.n)?j.n:[],n=rows.find(x=>Number(x[0])===575),parents=[];
 let p=n;for(let i=0;p&&i<12;i++){parents.push(String(p[3]||''));p=rows.find(x=>Number(x[0])===Number(p[1]));}
 const s=await fetch('/api/v7/lk/addad/schema?category_id=575',{credentials:'same-origin',cache:'no-store'}),k=await s.json();
 done({http_ok:r.ok&&s.ok,leaf:!!n&&!rows.some(x=>Number(x[1])===575),
  title:!!n&&n[3]==='Книги',branch:parents.includes('Хобби и отдых'),
  schema_id:Number(k.category?.id)===575,schema_kind:k.category?.kind==='goods'});
}catch(e){done({transport_ok:false});}})();
"""

_DOM_STATE = r"""
const root=document.getElementById('vslAddAd'),G=window.__stage9geo;
let L=null;try{L=JSON.parse(document.getElementById('vslLocVal')?.value||'null');}catch(e){}
return {origin_ok:location.origin===arguments[2],path_ok:location.pathname==='/account/add-ad'
 ||location.pathname==='/account/add-ad/',url_draft:new URL(location.href).searchParams.get('draft')===String(arguments[0]),
 root_draft:root?.dataset.draft===String(arguments[0]),no_listing:root?.dataset.listing==='',
 title_matches:document.getElementById('vaTitle')?.value===arguments[1],
 category:document.getElementById('vaCat')?.value==='575',
 city_value:document.getElementById('vslLocCity')?.value==='Москва',
 city_id:document.getElementById('vslLocCity')?.getAttribute('data-vs-city-id-value')||null,
 address_value:document.getElementById('vslLocAddr')?.value==='Красная площадь',
 save_unchecked:!document.getElementById('vslLocSave')?.checked,
 final_location:!!G?.finalLoc(L),location:G?.publicLoc(L)||null,location_key:G?.key(L)||null};
"""


def run_with_driver(driver: Any, cfg: dict[str, Any], journal_path: str | Path,
                    execute: bool = False) -> dict[str, Any]:
    """Run native UI only against cfg.draft_id; no automatic retries/new fixture.

    Required cfg: base_url, stream_id, expected_user_id, expected_public_id,
    draft_id, marker, category_id=575, expected_initial_data_sha256,
    expected_initial_row_sha256. Optional: source_commit, timeout_seconds,
    check_home_city=True, address_mode='allow_typed_if_unavailable'.
    Account flags never replace the live account, DB, and draft preflights.
    On return the caller must blank tabs before the next activity and finally quit.
    """
    _validate(cfg)
    state: dict[str, Any] = {
        "schema": "viksale-stage9-native-geography/v1", "source_commit": SOURCE_COMMIT,
        "started_at_utc": _utc(), "complete": False, "execute": execute is True,
        "draft_id": cfg["draft_id"], "marker": cfg["marker"], "listing_id": None,
        "category_id": CATEGORY, "city": CITY, "address": ADDRESS,
        "checks": {}, "snapshots": {}, "network_pages": [], "pending_step": None,
        "publication_requested": False, "address_book_write_requested": False,
        "browser_owned_by_caller": True, "caller_must_blank_before_next_module": True,
        "address_suggestion_selected": False,
        "background_mutations_policy": "blocked_without_stopping_independent_geography_ui",
        "guard_revision": "2026-11-25-background-suppression-1",
    }
    if execute is not True:
        state["status"] = "validated_plan_only_no_browser_or_db_access"
        return state
    destination = Path(journal_path)
    _need(not destination.exists() and destination.parent.is_dir(), "NEW_JOURNAL_REQUIRED")
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
    from stage9_revision_probe import fixture_data
    import sbx

    wait = WebDriverWait(driver, cfg.get("timeout_seconds", 45), poll_frequency=0.2,
                         ignored_exceptions=(NoSuchElementException, StaleElementReferenceException))
    reader = GeographyOracle()
    source_id = None
    previous_city = None
    page_name = "initial"
    page_halted = False
    data = fixture_data(cfg)

    def checkpoint() -> None:
        sbx.write_local_file(str(destination), json.dumps(state, ensure_ascii=False,
                             sort_keys=True, indent=2) + "\n", encoding="utf-8")

    def guard() -> dict[str, Any]:
        g = driver.execute_script("return window.__stage9geo?.summary()||null")
        _need(isinstance(g, dict), "OBSERVER_MISSING")
        _need(g.get("critical_blocked", 0) == 0 and not g["halted"], "GUARD_STOPPED")
        return g

    def until(predicate: Any) -> Any:
        def poll(_: Any) -> Any:
            guard()
            return predicate()
        return wait.until(poll)

    def visible(css: str) -> Any:
        return until(lambda: next((e for e in driver.find_elements(By.CSS_SELECTOR, css)
                                  if e.is_displayed() and e.is_enabled()), False))

    def native_click(element: Any) -> None:
        driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})", element)
        driver.execute_async_script("const done=arguments[arguments.length-1];requestAnimationFrame(()=>requestAnimationFrame(()=>done(true)))")
        until(lambda: driver.execute_script("""
const e=arguments[0],r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
const h=document.elementFromPoint(x,y);return r.width>0&&r.height>0&&x>=0&&y>=0
 &&x<innerWidth&&y<innerHeight&&!e.disabled&&(h===e||e.contains(h));""", element))
        element.click()

    def type_text(element: Any, text: str) -> None:
        native_click(element)
        element.send_keys(Keys.CONTROL, "a", Keys.NULL)
        element.send_keys(Keys.BACKSPACE)
        element.send_keys(text)

    def flush_page() -> None:
        g = driver.execute_script("return window.__stage9geo?.summary()||null")
        if isinstance(g, dict):
            state["network_pages"].append({"page": page_name, **g})

    def navigate(url: str, label: str) -> None:
        nonlocal page_name, page_halted
        if page_name != "initial":
            if page_halted:
                wait.until(lambda _: driver.execute_script("return window.__stage9geo?.summary().active===0"))
            else:
                until(lambda: guard()["active"] == 0)
            flush_page()
        page_name = label
        driver.get(url)
        page_halted = False
        until(lambda: driver.execute_script("return document.readyState==='complete'"))

    def halt_and_drain() -> None:
        nonlocal page_halted
        _need(driver.execute_script("if(!window.__stage9geo)return false;window.__stage9geo.halt();return true"),
              "OBSERVER_HALT_MISSING")
        page_halted = True
        wait.until(lambda _: driver.execute_script("return window.__stage9geo?.summary().active===0"))
        state["live_document_guard_halted"] = True
        state["checks"]["observed_requests_quiescent"] = True

    def pick_row(input_element: Any, name: str, row_class: str,
                 name_class: str, region: str | None = None) -> Any:
        list_id = until(lambda: input_element.get_attribute("aria-controls") or False)
        _need(bool(list_id) and re.fullmatch(r"[A-Za-z0-9_-]+", list_id), "PICKER_LIST_ID")
        def exact() -> Any:
            options = driver.find_elements(By.CSS_SELECTOR, "#" + list_id + " ." + row_class + "[role=option]")
            hits = []
            for option in options:
                names = option.find_elements(By.CSS_SELECTOR, "." + name_class)
                if not option.is_displayed() or not names or names[0].text.strip() != name:
                    continue
                if region:
                    detail = ".vs-cp__p" if row_class == "vs-cp__o" else ".vs-city__r"
                    tails = option.find_elements(By.CSS_SELECTOR, detail)
                    if not tails or region not in tails[0].text:
                        continue
                hits.append(option)
            _need(len(hits) < 2, "AMBIGUOUS_PICKER_OPTION")
            return hits[0] if hits else False
        return until(exact)

    def choose_home(name: str, region: str | None = None) -> None:
        native_click(visible("#cityBtn"))
        visible("#cityDlg[open]")
        inp = visible("#cityFilter")
        until(lambda: driver.execute_script("return !!window.VsCity?.__real"))
        type_text(inp, "" if name == "Вся Россия" else name)
        native_click(pick_row(inp, name, "vs-city__o", "vs-city__n", region))
        until(lambda: not driver.find_element(By.ID, "cityDlg").get_attribute("open"))
        until(lambda: driver.find_element(By.ID, "cityName").text.strip() == name)

    def dom() -> dict[str, Any]:
        return driver.execute_script(_DOM_STATE, cfg["draft_id"], data["title"], SITE)

    checkpoint()
    try:
        state["pending_step"] = "fresh_owned_fixture_preflight"
        before = reader(cfg)
        state["snapshots"]["before"] = before
        _need(_fixture_ok(before, cfg), "FRESH_FIXTURE_PREFLIGHT")
        _need(not before["has_location"], "PRISTINE_GEOGRAPHY_REQUIRED")
        _need(before["data_sha256"] == cfg["expected_initial_data_sha256"]
              and before["row_sha256"] == cfg["expected_initial_row_sha256"],
              "INITIAL_FIXTURE_HASH_CHANGED")
        checkpoint()
        guard_cfg = {"site": SITE, "draft": cfg["draft_id"], "title": data["title"],
                     "description": data["description"]}
        script = _GUARD_JS.replace("__CONFIG__", json.dumps(guard_cfg, ensure_ascii=False))
        source_id = driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": script}).get("identifier")
        _need(isinstance(source_id, str) and source_id, "PRE_DOCUMENT_GUARD_REQUIRED")
        driver.set_script_timeout(45)
        driver.set_window_size(1280, 900)
        navigate(SITE + "/account/", "account_preflight")
        account = driver.execute_script(_ACCOUNT_JS, cfg["expected_public_id"], SITE)
        state["account"] = account
        _need(isinstance(account, dict) and all(v is True for v in account.values()), "PUBLIC_SESSION_SCOPE")
        category = driver.execute_async_script(_CATEGORY_PREFLIGHT)
        state["category_preflight"] = category
        _need(isinstance(category, dict) and all(v is True for v in category.values()), "CATEGORY_PREFLIGHT")
        state["checks"]["fresh_owned_unsent_draft"] = True
        checkpoint()

        if cfg.get("check_home_city", True):
            state["pending_step"] = "home_native_city"
            navigate(SITE + "/", "home_choose")
            original_name = visible("#cityName").text.strip()
            _need(bool(original_name) and len(original_name) <= 80, "HOME_CITY_INITIAL")
            native_click(visible("#cityBtn"))
            visible("#cityDlg[open]")
            until(lambda: driver.execute_script("return !!window.VsCity?.__real"))
            previous_city = driver.execute_script("return window.VsCity.current()")
            if previous_city is not None:
                _need(isinstance(previous_city, dict) and previous_city.get("kind", "settlement") == "settlement",
                      "HOME_ORIGINAL_KIND_UNSUPPORTED")
            previous_city = {"name": original_name, "region": (previous_city or {}).get("region", "")}
            state["home_city_restoration_pending"] = original_name != CITY
            inp = visible("#cityFilter")
            type_text(inp, CITY)
            native_click(pick_row(inp, CITY, "vs-city__o", "vs-city__n"))
            until(lambda: driver.find_element(By.ID, "cityName").text.strip() == CITY)
            navigate(SITE + "/", "home_reload")
            _need(visible("#cityName").text.strip() == CITY
                  and driver.find_element(By.ID, "cityInput").get_attribute("value") == CITY,
                  "HOME_CITY_RELOAD")
            state["checks"]["home_native_city_and_reload"] = True
            checkpoint()

        state["pending_step"] = "draft_native_category"
        draft_url = SITE + "/account/add-ad?draft=" + str(cfg["draft_id"])
        navigate(draft_url, "draft_choose")
        cat_input = visible("#vaCat-cp[role=combobox]")
        visible("#vslLocCity")
        until(lambda: guard().get("config") is not None)
        _need(guard()["config"]["addresses_count"] == 0 and not guard()["config"]["offline"],
              "LOCATION_CONFIG_REQUIRED")
        initial_dom = dom()
        _need(all(initial_dom.get(k) is True for k in ("origin_ok", "path_ok", "url_draft",
              "root_draft", "no_listing", "title_matches", "save_unchecked")), "EXACT_DRAFT_UI")
        type_text(cat_input, "Книги")
        native_click(pick_row(cat_input, "Книги", "vs-cp__o", "vs-cp__n", "Хобби и отдых"))
        until(lambda: driver.find_element(By.ID, "vaCat").get_attribute("value") == "575")
        until(lambda: guard().get("schema") == {"id": 575, "title": True, "kind": True})
        state["checks"]["native_category_selected"] = True
        checkpoint()

        state["pending_step"] = "draft_native_city_address"
        city_input = visible("#vslLocCity")
        type_text(city_input, CITY)
        native_click(pick_row(city_input, CITY, "vs-city__o", "vs-city__n"))
        until(lambda: bool(_CITY_ID.fullmatch(driver.find_element(By.ID, "vslLocCity")
                                            .get_attribute("data-vs-city-id-value") or "")))
        address_input = visible("#vslLocAddr")
        type_text(address_input, ADDRESS)
        config = guard()["config"]
        if config["suggest"]:
            until(lambda: any(e["path"] == "/api/v7/lk/location/suggest" and e.get("finished")
                              for e in guard()["events"]))
            suggestions = [e for e in guard()["events"] if e["path"] == "/api/v7/lk/location/suggest"]
            _need(suggestions[-1].get("success") is True, "ADDRESS_SUGGEST_REQUEST")
            if suggestions[-1].get("item_count", 0) > 0:
                def address_row() -> Any:
                    rows = [e for e in driver.find_elements(By.CSS_SELECTOR, "#vslLocSug [role=option]")
                            if e.is_displayed() and e.text.splitlines()[0].strip() == ADDRESS]
                    _need(len(rows) < 2, "ADDRESS_SUGGEST_AMBIGUOUS")
                    return rows[0] if rows else False
                native_click(until(address_row))
                state["address_suggestion_selected"] = True
            else:
                _need(cfg.get("address_mode", "allow_typed_if_unavailable") == "allow_typed_if_unavailable",
                      "ADDRESS_SUGGESTION_UNAVAILABLE")
                state["address_suggestion_unavailable_reason"] = "server_returned_empty_items"
        else:
            _need(cfg.get("address_mode", "allow_typed_if_unavailable") == "allow_typed_if_unavailable",
                  "ADDRESS_SUGGESTION_DISABLED")
            state["address_suggestion_unavailable_reason"] = "flag_disabled"
        area = driver.find_element(By.CSS_SELECTOR, 'input[name="vslLocVis"][value="area"]')
        if not area.is_selected():
            native_click(area.find_element(By.XPATH, "ancestor::label[1]"))
        _need(not driver.find_elements(By.CSS_SELECTOR, "#vslLocSave:checked"), "ADDRESS_SAVE_MUST_STAY_FALSE")
        current = until(lambda: dom() if dom().get("final_location") else False)
        _need(current["city_value"] and current["address_value"] and current["save_unchecked"], "LOCATION_UI")
        state["selected_location"] = current["location"]
        key = current["location_key"]
        checked = until(lambda: next((e for e in reversed(guard()["events"])
                        if e["path"] == "/api/v7/lk/location/check" and e.get("location_key") == key
                        and e.get("category_id") == 575 and e.get("success") is True
                        and e.get("public_present") is True), False))
        state["location_check"] = checked
        state["checks"]["native_city_selected"] = True
        state["checks"]["normal_location_check_success"] = True
        checkpoint()

        state["pending_step"] = "native_save_and_reload"
        until(lambda: guard()["active"] == 0)
        pre_save_seq = guard()["seq"]
        native_click(visible('#vslAddAd [data-act="save"]'))
        saved = until(lambda: next((e for e in reversed(guard()["events"])
                      if e["seq"] > pre_save_seq and e["path"] == "/api/v7/lk/addad/draft"
                      and e.get("location_key") == key and e.get("success") is True
                      and e.get("native_save_click") is True
                      and e.get("returned_id") == cfg["draft_id"]), False))
        state["manual_save"] = saved
        until(lambda: guard()["active"] == 0)
        saved_state = reader(cfg)
        state["snapshots"]["saved"] = saved_state
        _need(_fixture_ok(saved_state, cfg) and all(saved_state[k] for k in
              ("has_location", "city_ok", "address_ok", "mode_ok", "visibility_ok")), "SAVED_GEOGRAPHY")
        _need(saved_state["city_id"] == current["location"]["city_id"], "SAVED_CITY_ID")
        _need(saved_state["data_sha256"] == saved["draft_revision"], "SAVED_REVISION_HASH")
        navigate(draft_url, "draft_reload")
        visible("#vslLocCity")
        until(lambda: guard().get("config") is not None)
        restored = until(lambda: dom() if dom().get("final_location") else False)
        _need(all(restored.get(k) is True for k in ("origin_ok", "path_ok", "url_draft", "root_draft",
              "no_listing", "title_matches", "category", "city_value", "address_value", "save_unchecked")),
              "EXACT_RELOAD_UI")
        _need(restored["location"] == current["location"] and restored["city_id"] == current["location"]["city_id"],
              "RELOAD_LOCATION_EQUALITY")
        state["checks"]["native_save_success"] = True
        state["checks"]["exact_draft_reload_equal"] = True
        halt_and_drain()
        reloaded = reader(cfg)
        state["snapshots"]["reloaded"] = reloaded
        _need(_fixture_ok(reloaded, cfg) and reloaded["data_sha256"] == saved_state["data_sha256"],
              "RELOAD_PERSISTED_DATA")
        _need(reloaded["protected_listing_28_row_sha256"] == before["protected_listing_28_row_sha256"],
              "CLOSED_28_CHANGED")
        checkpoint()

        if previous_city is not None:
            state["pending_step"] = "restore_home_city_semantics"
            navigate(SITE + "/", "home_restore")
            if visible("#cityName").text.strip() != previous_city["name"]:
                choose_home(previous_city["name"], previous_city["region"] or None)
            state["checks"]["home_city_semantics_restored"] = True
            state["home_city_restoration_pending"] = False
        if not page_halted:
            halt_and_drain()
        flush_page()
        final = reader(cfg)
        state["snapshots"]["final"] = final
        _need(_fixture_ok(final, cfg) and final["data_sha256"] == reloaded["data_sha256"]
              and final["row_sha256"] == reloaded["row_sha256"]
              and final["protected_listing_28_row_sha256"] == before["protected_listing_28_row_sha256"],
              "FINAL_FIXTURE_CHANGED")
        state["checks"]["one_unsent_draft_no_listing_no_photos"] = True
        state["checks"]["address_book_still_empty"] = True
        state["checks"]["closed_28_unchanged"] = True
        state["complete"] = True
        state["pending_step"] = None
        state["status"] = "native_geography_draft_saved_reloaded_unsent"
    except Exception as exc:
        state["status"] = "paused_requires_exact_draft_reconciliation"
        state["error_code"] = str(exc) if isinstance(exc, GeographyProbeError) else type(exc).__name__
        try:
            halt_and_drain()
        except Exception:
            state["failure_quiescence_pending"] = True
        try:
            flush_page()
        except Exception:
            state["observer_capture_failed"] = True
        try:
            state["snapshots"]["after_failure"] = reader(cfg)
        except Exception:
            state["failure_reconciliation_pending"] = True
    finally:
        # Keep the live document guarded until the caller blanks it. Removing the
        # new-document hook permits later reviewed modules after that navigation.
        try:
            state["live_document_guard_halted"] = driver.execute_script(
                "if(!window.__stage9geo)return false;window.__stage9geo.halt();return true") is True
        except Exception:
            state["live_document_guard_halted"] = False
        if state["complete"] and not state["live_document_guard_halted"]:
            state["complete"] = False
            state["status"] = "paused_guard_cleanup_required"
        if source_id:
            try:
                driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": source_id})
                state["future_document_hook_removed"] = True
            except Exception:
                state["future_document_hook_removed"] = False
                state["complete"] = False
                state["status"] = "paused_hook_cleanup_required"
        state["finished_at_utc"] = _utc()
        checkpoint()
    return state
