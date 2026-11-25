"""Native homepage city selection, reload and semantic restoration only.

All browser mutation requests/beacons are blocked, including background ones.
Their sanitized pathname is diagnostic evidence, not a claim about their purpose.
No account form, draft, listing, DB API, login, GPS or address book is opened.
The caller owns the existing Selenium driver and must blank tabs then quit.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any

SITE = "https://cc131013.tw1.ru"
STREAM = "stream_224b355297"
SOURCE_COMMIT = "8ea5a8495145d75d67e162bea3011eb8930ad918"


class HomeCityProbeError(RuntimeError):
    pass


def _need(value: Any, code: str) -> None:
    if not value:
        raise HomeCityProbeError(code)


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_OBSERVER_JS = r"""
(()=>{
const SITE='https://cc131013.tw1.ru';if(location.origin!==SITE||window.__stage9home)return;
const S={seq:0,active:0,frozen:false,events:[],suppressed_mutations:0,suppressed_reads:0,overflow:false};
const originalFetch=fetch.bind(window),XO=XMLHttpRequest.prototype.open,XS=XMLHttpRequest.prototype.send;
function path(u){if(u.origin!==SITE)return 'external_origin';const p=u.pathname;
 if(p.length>200||!/^\/[A-Za-z0-9_./%-]*$/.test(p))return 'same_origin_redacted_path';
 return p.split('/').map(v=>/^\d+$/.test(v)?':id':v.length>40?':segment':v).join('/');}
function log(x){S.events.push(x);if(S.events.length>300){S.events.shift();S.overflow=true;S.frozen=true;}}
function classify(url,method,transport){let u;try{u=new URL(url,location.href);}catch(e){u=new URL('/invalid',SITE);}
 const m=String(method||'GET').toUpperCase(),read=['GET','HEAD','OPTIONS'].includes(m);
 const city=u.origin===SITE&&/^\/api\/v7\/cities\/(?:dict|suggest|where)$/.test(u.pathname);
 const publicRead=u.origin===SITE&&(/^\/api\/v7\/(?:cats|suggest|sgf|vip\/rail)$/.test(u.pathname)
  ||/^\/(?:js|assets|css)\/[A-Za-z0-9_./-]+\.(?:js|css|json)$/.test(u.pathname));
 return {seq:++S.seq,method:m,path:path(u),transport,city,read,
  allowed:read&&!S.frozen&&(city||publicRead)};}
function block(x){if(x.read)S.suppressed_reads++;else S.suppressed_mutations++;
 x.blocked=true;x.finished=true;x.reason=x.read?'outside_reviewed_read_scope':'all_mutations_blocked';log(x);}
function done(x,status){x.http=status;x.finished=true;x.success=status>=200&&status<300;log(x);}
window.fetch=async function(input,init){const url=typeof input==='string'||input instanceof URL?String(input):input?.url;
 const x=classify(url,init?.method||input?.method||'GET','fetch');
 if(!x.allowed){block(x);throw new Error('STAGE9_HOME_REQUEST_BLOCKED');}
 S.active++;try{const r=await originalFetch(input,init);done(x,r.status);return r;}
 catch(e){if(!x.finished){x.finished=true;x.transport_failed=true;log(x);}throw e;}finally{S.active--;}};
XMLHttpRequest.prototype.open=function(method,url){this.__s9home={method,url};return XO.apply(this,arguments);};
XMLHttpRequest.prototype.send=function(){const a=this.__s9home||{},x=classify(a.url,a.method,'xhr');
 if(!x.allowed){block(x);throw new Error('STAGE9_HOME_REQUEST_BLOCKED');}
 S.active++;this.addEventListener('loadend',()=>{done(x,this.status);S.active--;},{once:true});return XS.apply(this,arguments);};
if(navigator.sendBeacon)navigator.sendBeacon=function(url){const x=classify(url,'POST','beacon');block(x);return false;};
document.addEventListener('submit',e=>{e.preventDefault();e.stopImmediatePropagation();
 block({seq:++S.seq,method:'SUBMIT',path:'form',transport:'ui',read:false,allowed:false});},true);
if(window.HTMLFormElement){for(const name of ['submit','requestSubmit']){
 HTMLFormElement.prototype[name]=function(){block({seq:++S.seq,method:'SUBMIT',path:'form',
  transport:'programmatic_form',read:false,allowed:false});};}}
document.addEventListener('click',e=>{if(e.target.closest?.('a[href],#vaGo,[data-act="saved"],[data-act="map"],[data-act="geo"]')){
 e.preventDefault();e.stopImmediatePropagation();block({seq:++S.seq,method:'UI',path:'outside_city_controls',transport:'ui',read:false,allowed:false});}},true);
Object.defineProperty(window,'__stage9home',{value:{freeze:()=>{S.frozen=true;},summary:()=>({
 seq:S.seq,active:S.active,frozen:S.frozen,overflow:S.overflow,
 suppressed_mutations:S.suppressed_mutations,suppressed_reads:S.suppressed_reads,events:S.events.map(x=>({...x}))})},configurable:false});
})();
"""


def run_with_driver(driver: Any, cfg: dict[str, Any], journal_path: str | Path,
                    execute: bool = False) -> dict[str, Any]:
    """Select Moscow via native homepage UI, reload, then restore previous city.

    cfg requires base_url and stream_id; source_commit and timeout_seconds are
    optional. No account IDs, draft IDs, auth data or runtime config are needed.
    Background blocked mutations do not abort the independent GET-only picker.
    Their functions are explicitly outside this acceptance scope.
    """
    _need(isinstance(cfg, dict) and str(cfg.get("base_url", "")).rstrip("/") == SITE,
          "SITE_SCOPE")
    _need(cfg.get("stream_id") == STREAM, "STREAM_SCOPE")
    _need(cfg.get("source_commit", SOURCE_COMMIT) == SOURCE_COMMIT, "SOURCE_SCOPE")
    timeout = cfg.get("timeout_seconds", 45)
    _need(type(timeout) is int and 15 <= timeout <= 90, "TIMEOUT_SCOPE")
    state: dict[str, Any] = {
        "schema": "viksale-stage9-home-city/v1", "source_commit": SOURCE_COMMIT,
        "started_at_utc": _utc(), "execute": execute is True, "complete": False,
        "target_city": "Москва", "checks": {}, "network_pages": [],
        "pending_step": None, "home_city_restoration_pending": False,
        "browser_write_requests_allowed": 0, "business_records_checked": False,
        "background_mutations_policy": "all_blocked_without_stopping_city_picker",
        "acceptance_scope": "homepage_city_native_selection_reload_semantic_restore",
        "full_homepage_or_favorites_acceptance": False,
        "browser_owned_by_caller": True,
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
    import sbx
    wait = WebDriverWait(driver, timeout, poll_frequency=0.2,
                         ignored_exceptions=(NoSuchElementException, StaleElementReferenceException))
    hook_id = None
    page = "initial"
    previous = None

    def checkpoint() -> None:
        sbx.write_local_file(str(destination), json.dumps(state, ensure_ascii=False,
                             sort_keys=True, indent=2) + "\n", encoding="utf-8")

    def summary() -> dict[str, Any]:
        r = driver.execute_script("return window.__stage9home?.summary()||null")
        _need(isinstance(r, dict), "OBSERVER_MISSING")
        return r

    def until(predicate: Any) -> Any:
        def poll(_: Any) -> Any:
            _need(not summary()["overflow"], "OBSERVER_EVENT_LIMIT")
            return predicate()
        return wait.until(poll)

    def visible(css: str) -> Any:
        return until(lambda: next((e for e in driver.find_elements(By.CSS_SELECTOR, css)
                                  if e.is_displayed() and e.is_enabled()), False))

    def click(el: Any) -> None:
        driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})", el)
        driver.execute_async_script("const done=arguments[arguments.length-1];requestAnimationFrame(()=>requestAnimationFrame(()=>done(true)))")
        until(lambda: driver.execute_script("""
const e=arguments[0],r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2,h=document.elementFromPoint(x,y);
return r.width>0&&r.height>0&&x>=0&&y>=0&&x<innerWidth&&y<innerHeight&&!e.disabled&&(h===e||e.contains(h));""", el))
        el.click()

    def freeze_and_drain() -> None:
        _need(driver.execute_script("if(!window.__stage9home)return false;window.__stage9home.freeze();return true"),
              "OBSERVER_FREEZE_FAILED")
        wait.until(lambda _: summary()["active"] == 0)
        state["live_document_guard_halted"] = True

    def capture() -> None:
        state["network_pages"].append({"page": page, **summary()})

    def navigate(label: str) -> None:
        nonlocal page
        if page != "initial":
            freeze_and_drain()
            capture()
        page = label
        driver.get(SITE + "/")
        until(lambda: driver.execute_script("return document.readyState==='complete'&&location.origin===arguments[0]&&location.pathname==='/'", SITE))
        _need(not driver.find_elements(By.ID, "vslAddAd"), "HOME_ONLY_SCOPE")

    def open_city() -> Any:
        click(visible("#cityBtn"))
        visible("#cityDlg[open]")
        until(lambda: driver.execute_script("return !!window.VsCity?.__real"))
        return visible("#cityFilter")

    def choose(name: str, region: str = "", already_open: bool = False) -> None:
        inp = visible("#cityFilter") if already_open else open_city()
        click(inp)
        inp.send_keys(Keys.CONTROL, "a", Keys.NULL)
        inp.send_keys(Keys.BACKSPACE)
        if name != "Вся Россия":
            inp.send_keys(name)
        list_id = until(lambda: inp.get_attribute("aria-controls") or False)
        _need(re.fullmatch(r"[A-Za-z0-9_-]+", list_id), "CITY_LIST_ID")
        def row() -> Any:
            matches = []
            for el in driver.find_elements(By.CSS_SELECTOR, "#" + list_id + " .vs-city__o[role=option]"):
                ns = el.find_elements(By.CSS_SELECTOR, ".vs-city__n")
                if not el.is_displayed() or not ns or ns[0].text.strip() != name:
                    continue
                if region:
                    tail = el.find_elements(By.CSS_SELECTOR, ".vs-city__r")
                    if not tail or region not in tail[0].text:
                        continue
                matches.append(el)
            _need(len(matches) < 2, "CITY_OPTION_AMBIGUOUS")
            return matches[0] if matches else False
        click(until(row))
        until(lambda: not driver.find_element(By.ID, "cityDlg").get_attribute("open"))
        until(lambda: driver.find_element(By.ID, "cityName").text.strip() == name)

    checkpoint()
    try:
        state["pending_step"] = "native_city_selection"
        hook_id = driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": _OBSERVER_JS}).get("identifier")
        _need(isinstance(hook_id, str) and hook_id, "PRE_DOCUMENT_GUARD_REQUIRED")
        driver.set_script_timeout(45)
        driver.set_window_size(1280, 900)
        navigate("home_choose")
        name = visible("#cityName").text.strip()
        _need(bool(name) and len(name) <= 80, "ORIGINAL_CITY_SHAPE")
        open_city()
        current = driver.execute_script("return window.VsCity.current()")
        _need(current is None or (isinstance(current, dict) and current.get("kind", "settlement") == "settlement"),
              "ORIGINAL_PREFERENCE_KIND_UNSUPPORTED")
        previous = {"name": name, "region": (current or {}).get("region", "")}
        state["home_city_restoration_pending"] = name != "Москва"
        checkpoint()
        choose("Москва", already_open=True)
        picked = driver.execute_script("return window.VsCity.current()")
        _need(isinstance(picked, dict) and picked.get("name") == "Москва"
              and re.fullmatch(r"(?:s)?[1-9][0-9]{0,9}", str(picked.get("id", ""))), "CITY_SELECTION_ID")
        state["selected_city_id"] = str(picked["id"])
        state["checks"]["native_city_selected"] = True
        checkpoint()

        state["pending_step"] = "city_reload"
        navigate("home_reload")
        _need(visible("#cityName").text.strip() == "Москва"
              and driver.find_element(By.ID, "cityInput").get_attribute("value") == "Москва", "CITY_RELOAD_UI")
        open_city()
        restored = driver.execute_script("return window.VsCity.current()")
        _need(isinstance(restored, dict) and restored.get("name") == "Москва"
              and str(restored.get("id")) == state["selected_city_id"], "CITY_RELOAD_ID")
        state["checks"]["city_reload_equal"] = True
        checkpoint()

        state["pending_step"] = "restore_original_city_semantics"
        choose(previous["name"], previous["region"], already_open=True)
        state["home_city_restoration_pending"] = False
        state["checks"]["original_city_semantics_restored"] = True
        navigate("home_restored_reload")
        _need(visible("#cityName").text.strip() == previous["name"]
              and driver.find_element(By.ID, "cityInput").get_attribute("value")
              == ("" if previous["name"] == "Вся Россия" else previous["name"]), "RESTORED_CITY_RELOAD")
        state["checks"]["restored_semantics_survive_reload"] = True
        freeze_and_drain()
        capture()
        state["checks"]["all_browser_mutation_requests_blocked"] = True
        state["checks"]["observed_requests_quiescent"] = True
        state["complete"] = True
        state["pending_step"] = None
        state["status"] = "native_home_city_selected_reloaded_and_restored"
    except Exception as exc:
        state["status"] = "paused_home_city_scope_only"
        state["error_code"] = str(exc) if isinstance(exc, HomeCityProbeError) else type(exc).__name__
        try:
            freeze_and_drain()
            capture()
        except Exception:
            state["failure_quiescence_or_observer_pending"] = True
    finally:
        try:
            state["live_document_guard_halted"] = driver.execute_script(
                "if(!window.__stage9home)return false;window.__stage9home.freeze();return true") is True
        except Exception:
            state["live_document_guard_halted"] = False
        if hook_id:
            try:
                driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": hook_id})
                state["future_document_hook_removed"] = True
            except Exception:
                state["future_document_hook_removed"] = False
        if state["complete"] and not (state["live_document_guard_halted"]
                                       and state.get("future_document_hook_removed")):
            state["complete"] = False
            state["status"] = "paused_guard_cleanup_required"
        state["finished_at_utc"] = _utc()
        checkpoint()
    return state
