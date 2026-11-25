"""Bounded Stage 9 access checks using an already authenticated Selenium driver.

No browser launch, credentials, cookie access, role assignment, business mutation,
fixture creation, approval, publication or deletion. The only stateful controls
are the site's owner-only view_as/editor and view_as_stop endpoints.

Caller requirements: fresh DB/session preflight, initially visible owner Today
page, a single verified non-owned public listing ID, and outer before/after
DB invariants for protected listing 28 and the foreign candidate's eligibility.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import time
from urllib.parse import urlsplit

ORIGIN = "https://cc131013.tw1.ru"
SOURCE_COMMIT = "8ea5a8495145d75d67e162bea3011eb8930ad918"
PROTECTED_LISTING_ID = 28


class AccessStop(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(ok, code):
    if not ok:
        raise AccessStop(code)


OWNER_JS = r"""
const r=document.querySelector('[data-vd-root][data-screen="today"]');
const h=document.querySelector('#vdTop h1');
const visible=e=>{if(!e)return false;const b=e.getBoundingClientRect(),s=getComputedStyle(e);
 return b.width>0&&b.height>0&&s.display!=='none'&&s.visibility!=='hidden';};
const out={same_origin:location.origin===arguments[0],today_path:location.pathname==='/admin2/'||location.pathname==='/admin2/index.php',
 owner_role:!!r&&r.getAttribute('data-role')==='owner',view_as_absent:!!r&&!r.hasAttribute('data-viewas'),
 ordinary_mode:!!r&&!r.hasAttribute('data-login')&&!r.hasAttribute('data-code-scope')&&!r.hasAttribute('data-demo'),
 visible_today:visible(r)&&visible(h)&&h.textContent.trim()==='Сегодня'&&!!document.querySelector('#vdContent'),
 api_paths:!!r&&r.getAttribute('data-api')==='/admin2/api/dash'&&r.getAttribute('data-kit-api')==='/admin2/api/dash-kit',
 password_absent:![...document.querySelectorAll('input[type=password]')].some(visible)};
out.confirmed=Object.values(out).every(x=>x===true);return out;
"""

PUBLIC_JS = r"""
const p=document.querySelector('.vs-page > p.sub'),h=document.querySelector('.vs-page > h1');
const last=p&&p.lastChild,suffix=' · ID '+String(arguments[1]);
// Read only the fixed public-ID suffix of the known template's last text node.
const idOK=!!last&&last.nodeType===Node.TEXT_NODE&&last.length>=suffix.length
 &&last.substringData(last.length-suffix.length,suffix.length)===suffix;
return location.origin===arguments[0]&&/^\/account\/?$/.test(location.pathname)
 &&!!h&&h.textContent.trim()==='Личный кабинет'&&idOK
 &&!!document.querySelector('.vs-page a[href="/account/add-ad"]')
 &&!!document.querySelector('.vs-page a[href="/logout"]');
"""

REQUEST_JS = r"""
const path=arguments[0],method=arguments[1],payload=arguments[2],want=arguments[3],kind=arguments[4];
const done=arguments[arguments.length-1],origin='https://cc131013.tw1.ru';
const controls={
 '/admin2/api/dash?action=view_as':{role:'editor'},
 '/admin2/api/dash?action=view_as_stop':{},
 '/admin2/api/dash-kit?action=act':{screen:'ads',act:'stage9_noop',ids:[]}
};
if(location.origin!==origin){done({http:0,local_error:'DOCUMENT_ORIGIN'});return;}
const readAllowed=/^\/api\/v7\/lk\/addad\/config\?id=[1-9][0-9]*$/.test(path)
 ||path==='/admin2/api/dash-kit?action=card&screen=ads&id=28';
if(method==='POST'){
 const expected=controls[path];
 if(!Object.prototype.hasOwnProperty.call(controls,path)||!payload
    ||Object.keys(payload).length!==Object.keys(expected).length
    ||Object.keys(expected).some(key=>!Object.prototype.hasOwnProperty.call(payload,key)
       ||JSON.stringify(payload[key])!==JSON.stringify(expected[key]))){
   done({http:0,local_error:'REQUEST_SCOPE'});return;
 }
}else if(method!=='GET'||!readAllowed){done({http:0,local_error:'REQUEST_SCOPE'});return;}
const headers={Accept:'application/json'};
if(method==='POST'){
 const meta=document.querySelector('meta[name="csrf-token"]');
 if(!meta||!meta.content){done({http:0,local_error:'CSRF_META_MISSING'});return;}
 headers['Content-Type']='application/json';headers['X-CSRF-Token']=meta.content;
}
const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
(async()=>{
 try{
  const response=await fetch(path,{method,headers,credentials:'same-origin',cache:'no-store',
   redirect:'manual',signal:controller.signal,body:method==='POST'?JSON.stringify(payload):undefined});
  const out={http:response.status,body_read:false,redirected:response.type==='opaqueredirect'||response.redirected};
  if(out.redirected||response.status!==want){
   // Unexpected success must never cause a foreign listing body to be inspected/exported.
   if(response.body)await response.body.cancel();return out;
  }
  if(!/application\/json/i.test(response.headers.get('content-type')||''))return {...out,local_error:'NON_JSON'};
  const body=await response.json();out.body_read=true;
  if(kind==='error'){
   out.error_code=body&&body.error&&/^[A-Z0-9_]{1,80}$/.test(body.error.code)?body.error.code:null;
   out.error_only=!!body&&typeof body==='object'&&!Array.isArray(body)
    &&Object.keys(body).length===1&&Object.prototype.hasOwnProperty.call(body,'error');
   out.data_absent=!!body&&['listing','draft','user','item','items','history','notes','data']
    .every(key=>!Object.prototype.hasOwnProperty.call(body,key));
  }else{
   out.control_ok=!!body&&body.ok===true&&Object.keys(body).length===1;
  }
  return out;
 }catch(_){return {http:0,local_error:'NETWORK_OR_RESPONSE_UNCERTAIN'};}
 finally{clearTimeout(timer);}
})().then(done,()=>done({http:0,local_error:'REQUEST_FAILED'}));
"""


def run_with_driver(driver, cfg, journal, execute=False):
    """Return a typed report; caller owns DB oracle, blank tabs and driver.quit().

    cfg: expected_public_id (positive int), foreign_listing_id (one existing
    non-owned published+visible ad selected by caller); optional origin must
    equal ORIGIN. Call while the current tab shows verified owner Today.
    """
    missing = []
    for key in ("expected_public_id", "foreign_listing_id"):
        if type(cfg.get(key)) is not int or cfg[key] < 1:
            missing.append(key)
    if cfg.get("origin", ORIGIN) != ORIGIN:
        missing.append("origin")
    if cfg.get("foreign_listing_id") == PROTECTED_LISTING_ID:
        missing.append("foreign_listing_id_must_not_be_protected_fixture")
    if not execute or missing:
        return {"schema":"viksale-stage9-access/v1","status":"prepared_not_executed",
                "success":False,"missing_config":missing,"browser_actions_performed":False}
    path = Path(journal)
    if path.exists():
        return {"schema":"viksale-stage9-access/v1","status":"not_started","success":False,
                "error_code":"EXISTING_JOURNAL_REQUIRES_RECONCILIATION","browser_actions_performed":False}
    import sbx
    start = time.monotonic()
    report = {
        "schema":"viksale-stage9-access/v1","source_commit":SOURCE_COMMIT,
        "started_at":datetime.now(timezone.utc).isoformat(),"status":"running","success":False,
        "stage":"entry","checks":{},"cleanup":{"attempted":False,"view_as_stop_ok":False,"owner_restored":False},
        "scope":{"protected_listing_id":PROTECTED_LISTING_ID,"foreign_read_count":0,
                 "business_mutation_requested":False,"staff_role_assignment_requested":False,
                 "explicit_notification_requested":False,"credentials_or_cookies_read":False,
                 "csrf_exported":False,"routine_session_rate_audit_effects_possible":True,
                 "second_staff_principal_tested":False,"foreign_write_tested":False,
                 "database_invariants_verified_by_module":False,
                 "caller_oracle_required":["protected_listing28_unchanged","foreign_public_nonowner_eligibility_before_after"]}}
    view_as_may_be_active = False
    checks_passed = False

    def save(stage):
        report["stage"] = stage
        report["elapsed_seconds"] = round(time.monotonic()-start,3)
        path.parent.mkdir(parents=True,exist_ok=True)
        sbx.write_local_file(str(path),json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

    def owner():
        return driver.execute_script(OWNER_JS,ORIGIN)

    def navigate(target):
        require(target in ("/account/","/admin2/"),"NAVIGATION_SCOPE")
        driver.get(ORIGIN+target)
        parsed=urlsplit(driver.current_url)
        require(parsed.scheme+"://"+parsed.netloc==ORIGIN,"CROSS_ORIGIN_REDIRECT")

    def request(name, target, method, body, http, code=None, checkpoint=True):
        if checkpoint:
            save(name)
        result=driver.execute_async_script(REQUEST_JS,target,method,body,http,"error" if code else "control")
        require(isinstance(result,dict),"INVALID_SAFE_RESPONSE")
        report["checks"][name]=result
        if checkpoint:
            save(name)
        require(result.get("http")==http and not result.get("redirected") and not result.get("local_error"),
                "UNEXPECTED_HTTP_OR_TRANSPORT")
        if code:
            require(result.get("error_code")==code and result.get("error_only") is True
                    and result.get("data_absent") is True,"UNEXPECTED_ERROR_OR_DATA_DISCLOSURE")
        else:
            require(result.get("control_ok") is True,"MODE_CONTROL_NOT_CONFIRMED")
        return result

    try:
        save("verify_initial_owner")
        initial=owner()
        report["original_owner_display"]=initial
        require(isinstance(initial,dict) and initial.get("confirmed") is True,"INITIAL_OWNER_TODAY_REQUIRED")
        navigate("/account/")
        confirmed=driver.execute_script(PUBLIC_JS,ORIGIN,cfg["expected_public_id"])
        report["checks"]["controlled_public_session"]={"confirmed":confirmed is True}
        require(confirmed is True,"CONTROLLED_PUBLIC_SESSION_NOT_CONFIRMED")
        report["scope"]["foreign_read_count"]=1
        request("foreign_listing_read_denied","/api/v7/lk/addad/config?id="+str(cfg["foreign_listing_id"]),
                "GET",None,404,"NOT_FOUND")
        navigate("/admin2/")
        current=owner()
        report["owner_before_view_as"]=current
        require(isinstance(current,dict) and current.get("confirmed") is True,"OWNER_BEFORE_VIEW_AS_NOT_CONFIRMED")
        # Set intent first: even a lost response can leave the mode enabled.
        view_as_may_be_active=True
        request("view_as_editor_started","/admin2/api/dash?action=view_as","POST",{"role":"editor"},200)
        request("editor_read_denied","/admin2/api/dash-kit?action=card&screen=ads&id=28", "GET",None,403,"FORBIDDEN")
        # If VIEW_ONLY regressed, this unknown action/empty ID list cannot select
        # or mutate a listing in the reviewed handler. No real action is attempted.
        request("view_as_write_guard","/admin2/api/dash-kit?action=act","POST",
                {"screen":"ads","act":"stage9_noop","ids":[]},403,"VIEW_ONLY")
        checks_passed=True
    except Exception as exc:
        report["error_code"]=exc.code if isinstance(exc,AccessStop) else "SELENIUM_OR_LOCAL_FAILURE"
        report["error_class"]=type(exc).__name__
    finally:
        if view_as_may_be_active:
            report["cleanup"]["attempted"]=True
            try:
                # Do not let a journal I/O failure prevent the server-side exit.
                request("view_as_editor_stopped","/admin2/api/dash?action=view_as_stop","POST",{},200,checkpoint=False)
                report["cleanup"]["view_as_stop_ok"]=True
            except Exception as exc:
                report["cleanup"]["error_code"]=exc.code if isinstance(exc,AccessStop) else "MODE_STOP_UNCERTAIN"
            try:
                navigate("/admin2/")
                restored=owner()
                report["restored_owner_display"]=restored
                report["cleanup"]["owner_restored"]=isinstance(restored,dict) and restored.get("confirmed") is True
            except Exception:
                report["cleanup"]["owner_restored"]=False
        else:
            report["cleanup"]["view_as_never_requested"]=True
        report["success"]=bool(checks_passed and report["cleanup"]["view_as_stop_ok"]
                               and report["cleanup"]["owner_restored"] and "error_code" not in report
                               and "error_code" not in report["cleanup"])
        report["status"]="passed" if report["success"] else "stopped_needs_review"
        report["finished_at"]=datetime.now(timezone.utc).isoformat()
        save("finished")
    return report
