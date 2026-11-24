"""Prepared VikSale free-listing Selenium cycle. NEVER logs in or requests OTP.

This module performs real writes only when run_with_driver(..., execute=True) is
called with a completed local configuration, an already authenticated driver, and
a read-only fixture oracle. Every execution writes a separate journal; a failed
pre-submit draft can be resumed only after an explicit read-only reconciliation.

Preferred integration: reuse the driver's ordinary authenticated session in the
selected Cloud Agent stream. The optional CLI attaches only to an explicitly
supplied, already-running local Chrome debugging address. It never starts Chrome,
restores tabs, reads cookies/storage, or submits credentials.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable
from urllib.parse import urlparse, parse_qs, quote

ORIGIN = "https://cc131013.tw1.ru"
STREAM = "stream_224b355297"
QUEUE_REPOSITORY = "Garik1974/chatgpt-cloud-agent"
PUBLIC_API = "/api/v7/lk/addad"
KIT_API = "/admin2/api/dash-kit"
SAFE_CODE = re.compile(r"^[A-Z0-9_]{1,80}$")


class Stop(RuntimeError):
    """Contains only a fixed, non-personal error code."""
    def __init__(self, code: str):
        super().__init__(code if SAFE_CODE.fullmatch(code) else "UNCLASSIFIED_STOP")
        self.code = str(self)


def need(condition: Any, code: str) -> None:
    if not condition:
        raise Stop(code)


def validate_config(cfg: dict[str, Any]) -> list[str]:
    missing = []
    for key in (
        "controlled_public_account_confirmed",
        "publication_consent_authorized",
        "test_owner_notifications_authorized",
        "notification_recipient_scope_reviewed",
        "fixture_category_and_location_reviewed",
    ):
        if cfg.get(key) is not True:
            missing.append(key)
    for key in ("expected_public_id", "expected_user_id", "category_id"):
        if not isinstance(cfg.get(key), int) or isinstance(cfg.get(key), bool) or cfg[key] < 1:
            missing.append(key)
    resume = cfg.get("resume_draft_id")
    if resume is not None:
        if type(resume) is not int or resume < 1:
            missing.append("resume_draft_id")
        if cfg.get("resume_draft_readonly_verified") is not True:
            missing.append("resume_draft_readonly_verified")
    approved = cfg.get("resume_after_first_approval")
    if approved is not None:
        if resume is not None:
            missing.append("exclusive_resume_mode")
        if not isinstance(approved, dict):
            missing.append("resume_after_first_approval")
        else:
            for key in ("listing_id", "source_draft_id"):
                if type(approved.get(key)) is not int or approved[key] < 1:
                    missing.append("resume_after_first_approval." + key)
            if approved.get("readonly_verified") is not True:
                missing.append("resume_after_first_approval.readonly_verified")
            for key in ("preserved", "baseline"):
                if not isinstance(approved.get(key), dict):
                    missing.append("resume_after_first_approval." + key)
            if "editing_draft_id" not in approved or approved["editing_draft_id"] is not None:
                missing.append("resume_after_first_approval.editing_draft_id")
            if not isinstance(approved.get("form_photos"), list) or len(approved["form_photos"]) != 2:
                missing.append("resume_after_first_approval.form_photos")
    if cfg.get("origin") != ORIGIN:
        missing.append("origin")
    if cfg.get("stream_id") != STREAM:
        missing.append("stream_id")
    marker = cfg.get("marker", "")
    if not isinstance(marker, str) or not re.fullmatch(r"QA-[0-9]{8}-[A-Za-z0-9]{6,16}", marker):
        missing.append("marker")
    for key in ("title_initial", "title_edited"):
        val = cfg.get(key, "")
        if not isinstance(val, str) or not (5 <= len(val) <= 80) or marker not in val:
            missing.append(key)
    for key in ("description_initial", "description_edited"):
        val = cfg.get(key, "")
        if not isinstance(val, str) or not (20 <= len(val) <= 5000) or marker not in val:
            missing.append(key)
    if cfg.get("title_initial") == cfg.get("title_edited"):
        missing.append("distinct_edited_title")
    for key in ("price_initial", "price_edited"):
        if not isinstance(cfg.get(key), int) or not 1 <= cfg[key] <= 999999999:
            missing.append(key)
    loc = cfg.get("location", {})
    if not isinstance(loc, dict):
        missing.append("location")
    else:
        if not loc.get("city") or not loc.get("city_id") or len(str(loc.get("address", ""))) < 3:
            missing.append("location.city_city_id_address")
        if loc.get("visibility") != "area" or loc.get("save_address") is not False:
            missing.append("location.area_and_no_addressbook_write")
        if loc.get("mode") != "goods" or loc.get("address_id") is not None:
            missing.append("location.goods_and_no_existing_address")
    photos = cfg.get("photos", [])
    if not isinstance(photos, list) or len(photos) != 2:
        missing.append("two_controlled_fixture_photos")
    else:
        for i, item in enumerate(photos):
            if not isinstance(item, dict):
                missing.append("photo_" + str(i))
                continue
            path = Path(str(item.get("path", "")))
            expected = item.get("sha256", "")
            if not path.is_absolute() or not path.is_file():
                missing.append("photo_" + str(i) + "_local_file")
            elif not re.fullmatch(r"[a-f0-9]{64}", str(expected)) or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                missing.append("photo_" + str(i) + "_sha256")
    return sorted(set(missing))


# This JavaScript handles only fixed application endpoints and returns a
# projection. CSRF remains inside the page; neither it nor raw responses leave
# the browser. Server errors are reduced to stable codes.
REQUEST_JS = r"""
const method=arguments[0], path=arguments[1], payload=arguments[2],
      kind=arguments[3], expected=arguments[4], done=arguments[5];
const allowedGet=/^\/api\/v7\/lk\/addad\/(?:config|schema)(?:\?|$)|^\/admin2\/api\/dash-kit\?action=card&screen=ads&id=[1-9][0-9]*$/;
const allowedPost=/^\/api\/v7\/lk\/addad\/(?:draft|publish)$|^\/api\/v7\/my-ads\/close$/;
if(location.origin!==expected.origin ||
   !(method==="GET"?allowedGet.test(path):method==="POST"&&allowedPost.test(path))) {
  done({ok:false,code:"REQUEST_SCOPE"}); return;
}
const headers={"Accept":"application/json"};
if(method==="POST"){
 const meta=document.querySelector('meta[name="csrf-token"]');
 if(!meta||!meta.content){done({ok:false,code:"CSRF_NOT_PRESENT"});return;}
 headers["Content-Type"]="application/json";
 headers["X-CSRF-Token"]=meta.content;
}
fetch(path,{method:method,headers:headers,credentials:"same-origin",
            body:method==="POST"?JSON.stringify(payload):undefined})
.then(async response=>{
 let data; try{data=await response.json();}catch(_){return {ok:false,code:"NON_JSON",http:response.status};}
 if(!response.ok||data.error) return {ok:false,http:response.status,
   code:String(data.error&&data.error.code||"API_ERROR").replace(/[^A-Z0-9_]/g,"").slice(0,80)};
 const out={ok:true,http:response.status};
 if(kind==="ready"){
   out.email_ok=!!(data.user&&data.user.email_ok);
   out.available=!!(data.publishing&&data.publishing.available);
   out.category_present=Array.isArray(data.categories)&&data.categories.some(x=>Number(x.id)===expected.category);
   out.optional_features_disabled=Object.values(data.flags||{}).every(x=>x===false);
   out.has_preexisting_draft=!!data.draft;
   out.term_days=Number(data.terms&&data.terms.default||0);
 } else if(kind==="schema"){
   out.kind=data.category&&data.category.kind;
   out.no_dynamic_required=Array.isArray(data.fields)&&data.fields.every(x=>!x.required);
 } else if(kind==="draft_receipt"){
   out.id=Number(data.id||0);
 } else if(kind==="resume_draft"){
   const draft=data.draft, value=draft&&draft.data, location=value&&value.location;
   out.id=Number(draft&&draft.id||0);
   out.listing_absent=data.listing===null;
   out.marker_ok=!!value&&typeof value.title==='string'&&value.title.includes(expected.marker);
   out.title_known=!!value&&[expected.title,expected.marker+' Черновик проверки'].includes(value.title);
   out.description_known=!!value&&[undefined,null,'',expected.description].includes(value.description);
   out.price_known=!!value&&([undefined,null,''].includes(value.price)||Number(value.price)===expected.price);
   out.category_ok=!!value&&Number(value.category_id)===expected.category;
   out.photos_empty=!!value&&Array.isArray(value.photos)&&value.photos.length===0;
   out.no_missing_photos=!!draft&&draft.missing_photo_count===0
       &&Array.isArray(draft.missing_photo_ids)&&draft.missing_photo_ids.length===0;
   out.safe_controls=!!value&&value.contact==='chat'&&value.autorenew===false;
   const wanted=expected.location;
   out.location_matches=!!location&&location.mode==='goods'&&location.city===wanted.city
       &&String(location.city_id)===String(wanted.city_id)&&location.address===wanted.address
       &&location.visibility==='area'&&location.save_address===false&&location.address_id===null;
 } else if(kind==="resume_listing"){
   const listing=data.listing, draft=data.draft, value=listing&&listing.data;
   const location=value&&value.location, wanted=expected.location;
   out.id=Number(listing&&listing.id||0);out.status=String(listing&&listing.status||'');
   out.category_locked=!!(listing&&listing.category_locked);
   out.expires_at=listing&&listing.expires_at||null;
   out.draft_id=draft?Number(draft.id):null;
   out.draft_absent=data.draft===null;
   out.no_stale_draft=!!listing&&listing.stale_draft_preserved===false;
   out.revision_present=!!listing&&/^[a-f0-9]{64}$/.test(String(listing.revision||''));
   out.marker_ok=!!value&&String(value.title||'').includes(expected.marker);
   out.category_ok=!!value&&Number(value.category_id)===expected.category;
   out.initial_content=!!value&&value.title===expected.initial.title
       &&value.description===expected.initial.description&&Number(value.price)===expected.initial.price;
   out.safe_controls=!!value&&value.contact==='chat'&&value.autorenew===false;
   out.location_matches=!!location&&location.mode==='goods'&&location.city===wanted.city
       &&String(location.city_id)===String(wanted.city_id)&&location.address===wanted.address
       &&location.visibility==='area'&&location.save_address===false&&location.address_id===null;
   out.photos=value&&Array.isArray(value.photos)?value.photos.map(p=>({id:Number(p.id),rotation:Number(p.rot||0)})):[];
 } else if(kind==="photo_ui"){
   const root=document.querySelector('#vslAddAd'), listing=data.listing, value=listing&&listing.data;
   out.form_matches=!!root&&Number(root.getAttribute('data-listing'))===expected.listing_id
       &&Number(listing&&listing.id)===expected.listing_id;
   out.marker_ok=!!value&&String(value.title||'').includes(expected.marker);
   const photos=value&&Array.isArray(value.photos)?value.photos:[];
   const rows=[...document.querySelectorAll('#vaPh li[data-i]')];
   out.photos=rows.map((row,index)=>{
     const img=row.querySelector('img'),src=img&&img.src;
     const matched=photos.filter(p=>src&&typeof p.url==='string'&&new URL(p.url,location.origin).href===src);
     const rotation=img&&[...img.classList].find(c=>/^r(?:0|90|180|270)$/.test(c));
     return {id:Number(row.dataset.i)===index&&matched.length===1?Number(matched[0].id):0,
             rotation:rotation?Number(rotation.slice(1)):-1};
   });
 } else if(kind==="publish_receipt"){
   out.id=Number(data.id||0);out.duplicate=data.duplicate===true;
   out.status=String(data.status||"");out.edited=data.edited===true;
 } else if(kind==="draft_check"||kind==="listing_check"){
   const block=kind==="listing_check"?data.listing:data.draft;
   const body=block&&block.data;
   out.id=Number(block&&block.id||0);
   out.title_ok=!!body&&body.title===expected.title;
   out.description_ok=!!body&&body.description===expected.description;
   out.price_ok=!!body&&Number(body.price)===expected.price;
   out.category_ok=!!body&&Number(body.category_id)===expected.category;
   out.marker_ok=!!body&&String(body.title||"").includes(expected.marker);
   out.photos=body&&Array.isArray(body.photos)?body.photos.map(p=>({id:Number(p.id),rotation:Number(p.rot||0)})):[];
   if(kind==="listing_check"){
     out.status=String(block&&block.status||"");
     out.category_locked=!!(block&&block.category_locked);
     out.expires_at=block&&block.expires_at||null;
   }
 } else if(kind==="admin_card"){
   const item=data.item||{};
   out.id=Number(item.id||0);
   out.owner_matches=Number(item.uid)===expected.user_id;
   out.marker_ok=String(item.title||"").includes(expected.marker);
   out.status=String(item.status||"");
 } else if(kind==="close"){
   out.closed=Number(data.closed||0);
   out.review_wait=data.review_wait===true;
 } else return {ok:false,code:"UNKNOWN_PROJECTION"};
 return out;
}).then(done).catch(()=>done({ok:false,code:"NETWORK_OR_RESPONSE_UNCERTAIN"}));
"""

# Observe existing VSL calls without changing responses. Reject only a harness
# mistake targeting an unrelated draft or listing; this does not bypass a guard.
HOOK_JS = r"""
const expected=arguments[0];
if(!window.VSL||typeof window.VSL.api!=="function") return false;
window.__qaFixtureExpected=expected;
if(window.__qaFixtureEvents) return true;
window.__qaFixtureEvents=[];
window.__qaFixtureStarted=0;
window.__qaFixtureInflight=0;
const original=window.VSL.api;
window.VSL.api=function(){
 const args=Array.from(arguments), path=String(args[0]||""), body=args[1]||{};
 const tracked=/\/lk\/addad\/(?:draft|publish)$/.test(path);
 const spec=window.__qaFixtureExpected;
 let requestId=0, matchesExpected=false;
 if(tracked){
  const listing=Number(body.listing_id||0), draft=Number(body.draft_id||0);
  const value=body.data||{};
  matchesExpected=value.title===spec.title&&value.description===spec.description
     &&Number(value.price)===spec.price&&Number(value.category_id)===spec.category_id;
  if(listing!==Number(spec.listing_id||0) ||
     (spec.draft_id && draft!==Number(spec.draft_id)) ||
     spec.stop_writes || (spec.require_expected&&!matchesExpected) ||
     (body.data&&!String(body.data.title||"").includes(spec.marker))) {
    window.__qaFixtureEvents.push({path:path,ok:false,code:"HARNESS_SCOPE"});
    return Promise.reject(new Error("HARNESS_SCOPE"));
  }
  requestId=++window.__qaFixtureStarted;
  window.__qaFixtureInflight++;
 }
 let operation;
 try{operation=original.apply(this,args);}catch(error){
   if(tracked)window.__qaFixtureInflight--;throw error;
 }
 return Promise.resolve(operation).then(response=>{
  if(tracked){
   const data=response&&response.data||{};
   const ev={path:path,ok:!!(response&&response.ok),id:Number(data.id||0),
       draft_id:Number(body.draft_id||0),listing_id:Number(body.listing_id||0),
       status:String(data.status||""),edited:data.edited===true,
       duplicate:data.duplicate===true,
       request_id:requestId,matches_expected_fields:matchesExpected,
       code:String(data.error&&data.error.code||"").replace(/[^A-Z0-9_]/g,"").slice(0,80)};
   window.__qaFixtureEvents.push(ev);
   if(/\/draft$/.test(path)&&ev.ok&&ev.id)
     window.__qaFixtureExpected.draft_id=ev.id;
  }
  return response;
 }).finally(()=>{if(tracked)window.__qaFixtureInflight--;});
};
return true;
"""


class FreeCycle:
    def __init__(self, driver: Any, cfg: dict[str, Any], journal: Path,
                 snapshot_reader: Callable[[int, int, str, int], dict[str, Any]]):
        self.driver = driver
        self.cfg = cfg
        self.path = journal
        self.oracle = snapshot_reader
        self.state: dict[str, Any] = {
            "schema": "viksale-free-cycle/v1",
            "stream_id": STREAM,
            "site_origin": ORIGIN,
            "fixture_marker": cfg["marker"],
            "phase": "prepared",
            "complete": False,
            "draft_id": None,
            "resume_draft_id": cfg.get("resume_draft_id"),
            "resume_listing_id": (cfg.get("resume_after_first_approval") or {}).get("listing_id"),
            "listing_id": None,
            "edit_draft_id": None,
            "pending_mutation": None,
            "last_ui_control": None,
            "events": [],
            "planned_coverage": {
                "credential_submission": False,
                "otp_request": False,
                "category_picker_interaction": False,
                "location_picker_interaction": False,
                "category_location_fixture_restoration": True,
                "my_ads_exact_fixture_ui": True,
                "edit_opened_from_own_card": True,
                "payment_or_paid_services": False,
                "public_create_edit_submit_ui": True,
                "admin_approve_ui": True,
                "duplicate_publish_api": True,
                "cleanup_close_api": True,
            },
        }
        self.wait_seconds = 35

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(self.state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.path)

    def event(self, step: str, **values: Any) -> None:
        self.state["phase"] = step
        self.state["events"].append({"step": step, "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **values})
        self.save()

    def intent(self, name: str) -> None:
        self.state["pending_mutation"] = name
        self.event("intent_" + name)

    def settled(self, name: str, **values: Any) -> None:
        self.state["pending_mutation"] = None
        self.event(name, **values)

    def until(self, fn: Callable[[], Any], code: str) -> Any:
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.common.exceptions import TimeoutException
        try:
            return WebDriverWait(self.driver, self.wait_seconds, poll_frequency=0.3).until(lambda _: fn())
        except TimeoutException:
            raise Stop(code) from None

    def navigate(self, path: str) -> None:
        need(path.startswith("/") and not path.startswith("//"), "NAVIGATION_SCOPE")
        self.driver.get(ORIGIN + path)
        parsed = urlparse(self.driver.current_url)
        need(parsed.scheme + "://" + parsed.netloc == ORIGIN, "CROSS_ORIGIN_REDIRECT")
        self.until(lambda: self.driver.execute_script("return document.readyState==='complete'"), "DOCUMENT_TIMEOUT")

    def request(self, method: str, path: str, payload: dict | None, projection: str, **expected: Any) -> dict:
        expected = {"origin": ORIGIN, "marker": self.cfg["marker"],
                    "category": self.cfg["category_id"], **expected}
        result = self.driver.execute_async_script(REQUEST_JS, method, path, payload, projection, expected)
        need(isinstance(result, dict), "BAD_SAFE_RESPONSE")
        if not result.get("ok"):
            raise Stop(result.get("code") or "API_FAILED")
        return result

    def preflight(self) -> None:
        need(os.environ.get("CLOUD_AGENT_STREAM_ID") == STREAM, "STREAM_MISMATCH")
        need(os.environ.get("CLOUD_AGENT_REPOSITORY") == QUEUE_REPOSITORY, "QUEUE_REPOSITORY_MISMATCH")
        need(os.environ.get("CLOUD_AGENT_BRANCH") == "main", "QUEUE_BRANCH_MISMATCH")
        need(callable(self.oracle), "READ_ONLY_FIXTURE_ORACLE_REQUIRED")
        self.navigate("/account/")
        public_ok = self.driver.execute_script(
            """const p=document.querySelector('.vs-page > p.sub');
               const h=document.querySelector('.vs-page > h1');
               const m=p&&String(p.textContent||'').match(/\\bID\\s+(\\d+)\\s*$/);
               return !!(h&&h.textContent.trim()==='Личный кабинет'&&m&&Number(m[1])===arguments[0]);""",
            self.cfg["expected_public_id"],
        )
        need(public_ok, "CONTROLLED_PUBLIC_SESSION_NOT_CONFIRMED")
        ready = self.request("GET", PUBLIC_API + "/config", None, "ready")
        need(ready["email_ok"] and ready["available"], "PUBLICATION_NOT_READY")
        need(ready["category_present"] and ready["optional_features_disabled"], "FREE_FIXTURE_CONFIG_CHANGED")
        need(isinstance(ready.get("term_days"), int) and 1 <= ready["term_days"] <= 999,
             "TERM_CONFIGURATION_UNVERIFIED")
        self.state["expected_term_days"] = ready["term_days"]
        schema = self.request("GET", PUBLIC_API + "/schema?category_id=" + str(self.cfg["category_id"]), None, "schema")
        need(schema.get("kind") == "goods" and schema["no_dynamic_required"], "SIMPLE_GOODS_SCHEMA_REQUIRED")
        oracle_ready = self.oracle(0, self.cfg["expected_user_id"], self.cfg["marker"], self.cfg["expected_public_id"])
        need(isinstance(oracle_ready, dict) and oracle_ready.get("ready") is True
             and oracle_ready.get("controlled_account_matches") is True
             and oracle_ready.get("marker_listing_count") == (1 if self.cfg.get("resume_after_first_approval") else 0),
             "READ_ONLY_ORACLE_NOT_READY_OR_MARKER_COLLISION")
        self.navigate("/admin2/")
        admin_ok = self.driver.execute_script(
            """const r=document.querySelector('[data-vd-root][data-screen="today"]');
               const h=document.querySelector('#vdTop h1');
               return !!(r&&h&&h.textContent.trim()==='Сегодня'&&document.querySelector('#vdContent')
                &&!r.hasAttribute('data-login')&&!r.hasAttribute('data-code-scope')
                &&!r.hasAttribute('data-viewas')&&!r.hasAttribute('data-demo')
                &&['owner','admin','moderator'].includes(r.getAttribute('data-role'))
                &&r.getAttribute('data-kit-api')==='/admin2/api/dash-kit');"""
        )
        need(admin_ok, "WRITABLE_ADMIN_SESSION_NOT_CONFIRMED")
        self.navigate("/account/")
        self.settled("preflight_passed", preexisting_draft_present=ready["has_preexisting_draft"])

    def ui_control(self, selector: str, action: str) -> None:
        # Fixed selectors and intent only: never values, DOM text or errors.
        self.state["last_ui_control"] = {"selector": selector, "action": action}
        self.save()

    def field(self, selector: str, *, action: str = "wait_visible"):
        from selenium.webdriver.common.by import By
        self.ui_control(selector, action)
        return self.until(
            lambda: next((el for el in self.driver.find_elements(By.CSS_SELECTOR, selector) if el.is_displayed()), None),
            "VISIBLE_CONTROL_MISSING",
        )

    def native_click(self, target: Any, selector: str, action: str) -> None:
        """Center a visible target and hit-test it, then use WebDriver click."""
        self.ui_control(selector, action)
        need(target.is_displayed() and target.is_enabled(), "UI_CONTROL_NOT_INTERACTABLE")
        clear_center = self.driver.execute_async_script(
            """const target=arguments[0], done=arguments[arguments.length-1];
               target.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
               requestAnimationFrame(()=>requestAnimationFrame(()=>{
                 const r=target.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
                 const inside=r.width>0&&r.height>0&&x>=0&&y>=0&&x<innerWidth&&y<innerHeight;
                 const hit=inside?document.elementFromPoint(x,y):null;
                 done(!!(hit&&(hit===target||target.contains(hit))));
               }));""", target,
        )
        need(clear_center is True, "UI_CONTROL_CENTER_OBSCURED")
        target.click()

    def click_control(self, selector: str, action: str) -> None:
        self.native_click(self.field(selector, action=action), selector, action)

    def fill_text(self, selector: str, value: Any) -> None:
        from selenium.webdriver.common.keys import Keys
        element = self.field(selector, action="fill_text")
        self.native_click(element, selector, "focus_for_fill_text")
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(str(value))

    def check(self, selector: str, desired: bool, optional: bool = False) -> None:
        from selenium.webdriver.common.by import By
        self.ui_control(selector, "check" if desired else "uncheck")
        elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
        if not elements and optional:
            return
        need(len(elements) == 1, "CHECK_CONTROL_MISSING_OR_AMBIGUOUS")
        element = elements[0]
        if element.is_selected() != desired:
            label = element.find_elements(By.XPATH, "./ancestor::label[1]")
            target = label[0] if label and label[0].is_displayed() else element
            if label and "vsl-add-pill" in (label[0].get_attribute("class") or "").split():
                spans = label[0].find_elements(By.XPATH, "./span")
                need(len(spans) == 1 and spans[0].is_displayed(), "CHECK_VISIBLE_LABEL_SPAN_MISSING")
                target = spans[0]
            need(target.is_displayed() and element.is_enabled(), "CHECK_CONTROL_NOT_INTERACTABLE")
            self.native_click(target, selector, "center_and_native_check" if desired else "center_and_native_uncheck")
        need(element.is_selected() == desired, "CHECK_CONTROL_NOT_APPLIED")

    def hook(self, *, editing: bool) -> None:
        need(self.driver.execute_script(HOOK_JS, {
            "marker": self.cfg["marker"],
            "listing_id": self.state["listing_id"] if editing else 0,
            "draft_id": self.state["edit_draft_id"] if editing else self.state["draft_id"],
            "category_id": self.cfg["category_id"],
            **self.expected_content(editing),
            "require_expected": False,
            "stop_writes": False,
        }), "FORM_API_NOT_AVAILABLE")

    def event_cursor(self) -> int:
        return self.driver.execute_script("return window.__qaFixtureStarted||0")

    def wait_saves_idle(self) -> None:
        self.until(lambda: self.driver.execute_script("return (window.__qaFixtureInflight||0)===0"),
                   "INFLIGHT_FORM_WRITE_UNCERTAIN")

    def wait_form_event(self, cursor: int, suffix: str) -> dict:
        event = self.until(
            lambda: self.driver.execute_script(
                """return (window.__qaFixtureEvents||[])
                         .find(e=>e.request_id>arguments[0]&&e.path.endsWith(arguments[1])
                              &&e.matches_expected_fields)||null;""", cursor, suffix),
            "FORM_RESULT_UNCERTAIN",
        )
        need(event.get("ok"), event.get("code") or "FORM_API_REJECTED")
        return event

    def expected_content(self, edited: bool) -> dict[str, Any]:
        suffix = "edited" if edited else "initial"
        return {"title": self.cfg["title_" + suffix],
                "description": self.cfg["description_" + suffix],
                "price": self.cfg["price_" + suffix]}

    def create_draft(self) -> None:
        need(self.cfg.get("resume_draft_id") is None and not self.cfg.get("resume_after_first_approval"),
             "RESUME_MUST_NOT_CREATE_DRAFT")
        self.intent("create_distinct_test_draft")
        data = {
            "title": self.cfg["marker"] + " Черновик проверки",
            "category_id": self.cfg["category_id"],
            "location": self.cfg["location"],
            "contact": "chat", "autorenew": False, "photos": [], "f": {},
        }
        receipt = self.request("POST", PUBLIC_API + "/draft",
                               {"draft_id": None, "listing_id": None, "data": data}, "draft_receipt")
        need(receipt["id"] > 0, "DRAFT_RECEIPT_MISSING")
        self.state["draft_id"] = receipt["id"]
        self.settled("distinct_test_draft_created", draft_id=receipt["id"])

    def reuse_reconciled_draft(self) -> None:
        """Select only the reviewed unsent, photo-free fixture. Never create.

        The explicit config route is owner-scoped in vsfDraftLoad and requires
        listing_id IS NULL. Public session identity and zero marker listings
        have already been verified in preflight. No fallback to the latest
        draft or a newly-created draft is allowed on any mismatch.
        """
        draft_id = self.cfg.get("resume_draft_id")
        need(type(draft_id) is int and draft_id > 0
             and self.cfg.get("resume_draft_readonly_verified") is True,
             "RESUME_RECONCILIATION_REQUIRED")
        result = self.request("GET", PUBLIC_API + "/config?draft_id=" + str(draft_id),
                              None, "resume_draft", location=self.cfg["location"],
                              **self.expected_content(False))
        need(result["id"] == draft_id and all(result.get(key) is True for key in (
            "listing_absent", "marker_ok", "title_known", "description_known", "price_known",
            "category_ok", "photos_empty", "no_missing_photos", "safe_controls", "location_matches",
        )), "RESUME_DRAFT_IDENTITY_OR_STATE_MISMATCH")
        self.state["draft_id"] = draft_id
        self.settled("reconciled_existing_draft_selected", draft_id=draft_id,
                     new_draft_created=False, prior_listing_absent=True, prior_photos_empty=True)

    def resume_approved_listing(self) -> dict[str, Any]:
        """Resume only the reviewed, first-approved fixture; never republish it."""
        review = self.cfg["resume_after_first_approval"]
        need(review["readonly_verified"] is True, "APPROVED_RESUME_RECONCILIATION_REQUIRED")
        self.state["listing_id"] = review["listing_id"]
        self.state["draft_id"] = review["source_draft_id"]
        fresh = self.snapshot()
        frozen = review["baseline"]
        need(set(fresh) <= set(frozen) and all(fresh[key] == frozen[key] for key in fresh),
             "APPROVED_RESUME_FRESH_BASELINE_CHANGED")
        preserved = review["preserved"]
        for key in ("listing_id", "category_id", "created_at", "expires_at", "first_published_at", "rights_fingerprint"):
            need(key in preserved and fresh[key] == preserved[key], "APPROVED_RESUME_PRIOR_" + key.upper())
        self.assert_content(fresh, edited=False)
        need(fresh["status"] in ("published", "active") and fresh["hidden"] == 0
             and fresh["published_at"] == fresh["first_published_at"]
             and all(photo["rotation"] == 0 for photo in fresh["photos"]),
             "APPROVED_RESUME_REQUIRES_INITIAL_ACTIVE_STATE")
        initial = [{"id": photo["id"], "rotation": photo["rotation"]} for photo in fresh["photos"]]
        form = self.request("GET", PUBLIC_API + "/config?id=" + str(review["listing_id"]),
                            None, "resume_listing", location=self.cfg["location"],
                            initial=self.expected_content(False))
        need(form["id"] == review["listing_id"] and form["status"] == fresh["status"]
             and form["expires_at"] == fresh["expires_at"]
             and form["draft_id"] == review["editing_draft_id"]
             and form["photos"] == review["form_photos"]
             and all(form.get(key) is True for key in (
                 "category_locked", "no_stale_draft", "revision_present", "draft_absent",
                 "marker_ok", "category_ok", "initial_content", "safe_controls", "location_matches",
             )), "APPROVED_RESUME_FORM_IDENTITY_OR_STATE_CHANGED")
        need(form["draft_id"] is None and form["photos"] == initial,
             "APPROVED_RESUME_REQUIRES_REVIEWED_NO_EDIT_DRAFT")
        self.state["edit_draft_id"] = form["draft_id"]
        self.state["resume_expected_ui_photos"] = form["photos"]
        self.state["baseline_origin"] = "fresh_oracle_after_prior_attempt_preserved_fields_verified"
        self.state["first_approved_baseline"] = fresh
        self.state["preservation_baseline"] = {key: fresh[key] for key in preserved if key in fresh}
        self.settled("first_approved_fixture_reconciled", listing_id=review["listing_id"],
                     editing_draft_id=None, existing_edit_prepared=False,
                     prior_photo_baseline_reconstructed=True, new_draft_or_listing_created=False)
        return fresh

    def read_photo_ui(self) -> list[dict[str, int]]:
        result = self.request("GET", PUBLIC_API + "/config?id=" + str(self.state["listing_id"]),
                              None, "photo_ui", listing_id=self.state["listing_id"])
        need(result["form_matches"] and result["marker_ok"] and len(result["photos"]) == 2,
             "RESUME_PHOTO_UI_SCOPE_MISMATCH")
        return result["photos"]

    def open_form(self, editing: bool, *, from_current: bool = False) -> None:
        if from_current:
            current = urlparse(self.driver.current_url)
            need(editing and current.scheme + "://" + current.netloc == ORIGIN
                 and current.path.rstrip("/") == "/account/edit-ad"
                 and parse_qs(current.query).get("id") == [str(self.state["listing_id"])],
                 "OWN_LIST_EDIT_NAVIGATION_MISMATCH")
        elif editing:
            self.navigate("/account/edit-ad?id=" + str(self.state["listing_id"]))
        else:
            self.navigate("/account/add-ad?draft=" + str(self.state["draft_id"]))
        self.field("#vaTitle")
        correct = self.driver.execute_script(
            """const r=document.querySelector('#vslAddAd'), c=document.querySelector('#vaCat');
               return !!(r&&c&&Number(c.value)===arguments[2]
                 &&Number(r.getAttribute('data-listing')||0)===arguments[0]
                 &&(arguments[0]||Number(r.getAttribute('data-draft')||0)===arguments[1])
                 &&(!arguments[0]||c.disabled));""",
            self.state["listing_id"] if editing else 0, self.state["draft_id"], self.cfg["category_id"],
        )
        need(correct, "FORM_IDENTITY_OR_CATEGORY_MISMATCH")
        location_ok = self.until(
            lambda: self.driver.execute_script(
                """if(!window.VSLLocation||typeof VSLLocation.value!=='function')return false;
                   const l=VSLLocation.value(), x=arguments[0];
                   return l.city===x.city&&String(l.city_id)===String(x.city_id)
                    &&l.address===x.address&&l.visibility==='area'&&l.save_address===false;""",
                self.cfg["location"],
            ), "FIXTURE_LOCATION_NOT_RESTORED",
        )
        need(location_ok, "FIXTURE_LOCATION_NOT_RESTORED")
        self.hook(editing=editing)

    def fill_and_save(self, editing: bool) -> list[dict[str, int]]:
        from selenium.webdriver.common.by import By
        expected = self.expected_content(editing)
        self.intent("edit_test_draft" if editing else "fill_test_draft")
        self.fill_text("#vaTitle", expected["title"])
        self.fill_text("#vaDesc", expected["description"])
        self.fill_text("#vaPr", expected["price"])
        self.check('input[name="cond"][value="used"]', True)
        self.check('input[name="contact"][value="chat"]', True)
        self.check('input[name="consent"]', True, optional=True)
        self.check('input[name="autorenew"]', False, optional=True)
        self.check("#vslLocSave", False, optional=True)
        if not editing:
            files = "\n".join(str(Path(photo["path"]).resolve()) for photo in self.cfg["photos"])
            self.ui_control("#vaFile", "upload_two_controlled_photos")
            self.driver.find_element(By.CSS_SELECTOR, "#vaFile").send_keys(files)
            self.until(
                lambda: self.driver.execute_script(
                    "return document.querySelectorAll('#vaPh li[data-i]:not(.is-up)').length===2"
                    "&&!document.querySelector('#vaPh .is-up')"), "PHOTO_UPLOAD_UNCERTAIN",
            )
        else:
            self.click_control('#vaPh [data-i="0"] [data-ph="rot"]', "rotate_photo")
            self.click_control('#vaPh [data-i="1"] [data-ph="main"]', "set_main_photo")
        self.wait_saves_idle()
        self.driver.execute_script("window.__qaFixtureExpected.require_expected=true")
        cursor = self.event_cursor()
        self.click_control('[data-act="save"]', "save_fixture")
        receipt = self.wait_form_event(cursor, "/draft")
        self.wait_saves_idle()
        if editing:
            need(receipt["id"] > 0, "EDIT_DRAFT_RECEIPT_MISSING")
            need(self.state["edit_draft_id"] is None or receipt["id"] == self.state["edit_draft_id"],
                 "EDIT_DRAFT_ID_CHANGED")
            self.state["edit_draft_id"] = receipt["id"]
        else:
            need(receipt["id"] == self.state["draft_id"], "UNEXPECTED_DRAFT_ID")
        self.settled("edit_draft_saved" if editing else "test_draft_saved", draft_id=receipt["id"])
        path = PUBLIC_API + ("/config?id=" + str(self.state["listing_id"]) if editing else "/config?draft_id=" + str(self.state["draft_id"]))
        result = self.request("GET", path, None, "listing_check" if editing else "draft_check", **expected)
        need(all(result[k] for k in ("title_ok", "description_ok", "price_ok", "category_ok", "marker_ok")),
             "SAVED_FIXTURE_CONTENT_MISMATCH")
        need(len(result["photos"]) == 2 and all(p["id"] > 0 for p in result["photos"]), "SAVED_PHOTOS_MISMATCH")
        return result["photos"]

    def submit(self, editing: bool) -> None:
        need(editing or not self.cfg.get("resume_after_first_approval"), "RESUME_MUST_NOT_SUBMIT_NEW")
        self.wait_saves_idle()
        self.driver.execute_script("window.__qaFixtureExpected.require_expected=true")
        cursor = self.event_cursor()
        self.intent("submit_edit" if editing else "submit_new")
        self.click_control("#vaGo", "submit_fixture")
        receipt = self.wait_form_event(cursor, "/publish")
        self.wait_saves_idle()
        need(receipt["id"] > 0 and receipt["status"] == "moderation" and not receipt["duplicate"], "PUBLISH_RECEIPT_MISMATCH")
        need(receipt["edited"] == editing, "PUBLISH_MODE_MISMATCH")
        if editing:
            need(receipt["id"] == self.state["listing_id"], "EDIT_CREATED_ANOTHER_LISTING")
        else:
            self.state["listing_id"] = receipt["id"]
        self.settled("submitted_edit" if editing else "submitted_new", listing_id=receipt["id"])
        # Cancel the page's optional success redirect before it can open the
        # broad /account/ads/ page and mark unrelated moderation notices seen.
        self.navigate("/account/")

    def snapshot(self) -> dict[str, Any]:
        # Adapter MUST be read-only, exact-ID scoped and must not export identity.
        raw = self.oracle(int(self.state["listing_id"]), int(self.cfg["expected_user_id"]),
                          self.cfg["marker"], int(self.cfg["expected_public_id"]))
        required = {
            "listing_id", "owner_matches", "marker_matches", "marker_listing_count",
            "status", "hidden", "category_id", "created_at", "published_at", "expires_at",
            "first_published_at", "free_standard", "rights_fingerprint",
            "title", "description", "price", "photos", "notification_count", "notification_other_owner_count",
        }
        need(isinstance(raw, dict) and required <= set(raw), "ORACLE_CONTRACT_INCOMPLETE")
        # Do not retain arbitrary additional keys from the adapter.
        snap = {key: raw[key] for key in required}
        need(snap["listing_id"] == self.state["listing_id"] and snap["owner_matches"] is True
             and snap["marker_matches"] is True and snap["marker_listing_count"] == 1,
             "ORACLE_FIXTURE_OWNERSHIP_MISMATCH")
        need(snap["free_standard"] is True and snap["category_id"] == self.cfg["category_id"], "ORACLE_FREE_SCOPE_MISMATCH")
        need(snap["notification_other_owner_count"] == 0, "NOTIFICATION_RECIPIENT_MISMATCH")
        need(isinstance(snap["rights_fingerprint"], str) and re.fullmatch(r"[a-f0-9]{64}", snap["rights_fingerprint"]),
             "ORACLE_RIGHTS_FINGERPRINT_INVALID")
        need(isinstance(snap["photos"], list) and len(snap["photos"]) == 2, "ORACLE_PHOTO_COUNT")
        for photo in snap["photos"]:
            need(set(photo) == {"id", "position", "rotation", "owner_matches"} and photo["owner_matches"] is True,
                 "ORACLE_PHOTO_SCOPE")
            need(type(photo["id"]) is int and photo["id"] > 0
                 and type(photo["position"]) is int and type(photo["rotation"]) is int
                 and photo["rotation"] in (0, 90, 180, 270), "ORACLE_PHOTO_VALUES")
        need(len({p["id"] for p in snap["photos"]}) == 2
             and [p["position"] for p in snap["photos"]] == [0, 1], "ORACLE_PHOTO_ORDER")
        return snap

    def assert_content(self, snap: dict, edited: bool) -> None:
        for key, expected in self.expected_content(edited).items():
            need(snap[key] == expected, "ORACLE_CONTENT_MISMATCH")

    def approve_ui(self, phase: str) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        listing = int(self.state["listing_id"])
        need(phase != "first" or not self.cfg.get("resume_after_first_approval"), "RESUME_MUST_NOT_APPROVE_FIRST_AGAIN")
        need(self.cfg["test_owner_notifications_authorized"] is True
             and self.cfg["notification_recipient_scope_reviewed"] is True, "TEST_OWNER_NOTIFICATION_SCOPE_REQUIRED")
        self.navigate("/admin2/?s=ads")
        self.until(lambda: self.driver.execute_script(
            "return !!document.querySelector('[data-vd-root][data-screen=\"ads\"]')"
            "&&!!document.querySelector('#vdContent input[data-f=\"q\"]')"), "ADS_SCREEN_UNAVAILABLE")
        card = self.request("GET", KIT_API + "?action=card&screen=ads&id=" + str(listing), None,
                            "admin_card", user_id=self.cfg["expected_user_id"])
        need(card["id"] == listing and card["owner_matches"] and card["marker_ok"] and card["status"] == "moderation",
             "ADMIN_FIXTURE_CARD_MISMATCH")
        search = self.field('#vdContent input[data-f="q"]', action="search_exact_fixture_id")
        self.native_click(search, '#vdContent input[data-f="q"]', "focus_exact_fixture_search")
        search.send_keys(Keys.CONTROL, "a")
        search.send_keys(str(listing))
        search.send_keys(Keys.ENTER)
        self.ui_control('tr.vk-tr input[data-id]', "wait_exact_fixture_row")
        checkbox = self.until(
            lambda: next((el for el in self.driver.find_elements(By.CSS_SELECTOR, 'tr.vk-tr input[data-id="' + str(listing) + '"]') if el.is_displayed()), None),
            "EXACT_ADMIN_ROW_NOT_FOUND",
        )
        row = checkbox.find_element(By.XPATH, "./ancestor::tr[1]")
        need(self.driver.execute_script("return arguments[0].textContent.includes(arguments[1])", row, self.cfg["marker"]),
             "ADMIN_ROW_MARKER_MISMATCH")
        buttons = row.find_elements(By.XPATH, ".//button[normalize-space(.)='Одобрить']")
        need(len(buttons) == 1 and buttons[0].is_displayed(), "APPROVE_ROW_ACTION_UNAVAILABLE")
        self.native_click(buttons[0], "tr.vk-tr button", "open_exact_fixture_approval")
        dialog = self.field('[role="dialog"][aria-modal="true"]')
        need(self.driver.execute_script(
            "return (arguments[0].getAttribute('aria-label')||'').includes(arguments[1])",
            dialog, self.cfg["marker"]), "APPROVAL_DIALOG_SCOPE_MISMATCH")
        confirm = dialog.find_elements(By.XPATH, ".//button[normalize-space(.)='Одобрить']")
        need(len(confirm) == 1, "APPROVAL_CONFIRMATION_AMBIGUOUS")
        self.intent(phase + "_approval")
        self.native_click(confirm[0], '[role="dialog"][aria-modal="true"] button', "confirm_exact_fixture_approval")
        self.until(lambda: self.snapshot()["status"] in ("published", "active"), "APPROVAL_RESULT_UNCERTAIN")
        approved = self.snapshot()
        need(approved["hidden"] == 0 and approved["expires_at"] and approved["first_published_at"], "APPROVED_TERM_MISSING")
        self.settled(phase + "_approved", listing_id=listing)
        self.navigate("/account/")

    def compare_preserved(self, before: dict, after: dict) -> None:
        for key in ("listing_id", "category_id", "created_at", "expires_at", "first_published_at", "rights_fingerprint"):
            need(before[key] == after[key], "PRESERVATION_" + key.upper())
        # published_at intentionally omitted: the current admin approval writes
        # it again on each successful approval. first_published_at is the anchor.

    def public_card(self, edited: bool) -> None:
        self.navigate("/ad/" + str(self.state["listing_id"]) + "/")
        expected = self.expected_content(edited)
        ok = self.driver.execute_script(
            """const h=document.querySelector('.vs-detail h1'), d=document.querySelector('.vs-detail .desc');
               return !!(h&&d&&h.textContent.trim()===arguments[0]&&d.textContent.trim()===arguments[1]);""",
            expected["title"], expected["description"],
        )
        need(ok, "PUBLIC_FIXTURE_CARD_MISMATCH")
        self.event("public_card_checked_edited" if edited else "public_card_checked_initial")

    def own_list(self, *, edited: bool, open_edit: bool = False, status: str = "active") -> None:
        """Open the supported title filter before list scripts load.

        Normal mod-seen for this controlled account is an accepted UI side
        effect. No financial, promotion, trial, message or bulk action is used.
        """
        from selenium.webdriver.common.by import By
        need(status in ("active", "done"), "OWN_LIST_STATUS_SCOPE")
        listing = int(self.state["listing_id"])
        self.navigate("/account/ads/?status=" + status + "&q=" + quote(self.cfg["marker"], safe=""))
        selector = '#vsAds article.vsa-card[data-id="' + str(listing) + '"]'
        card = self.field(selector)
        correct = self.driver.execute_script(
            """const root=document.querySelector('#vsAds');
               const tab=document.querySelector('#vsaT-'+arguments[1]);
               return !!(root&&tab&&tab.getAttribute('aria-selected')==='true'
                 &&root.querySelectorAll('article.vsa-card').length===1
                 &&arguments[0].textContent.includes(arguments[2]));""",
            card, status, self.expected_content(edited)["title"],
        )
        need(correct, "OWN_LIST_FIXTURE_MISMATCH")
        self.event("own_list_fixture_" + status, listing_id=listing, edited=edited,
                   moderation_seen_ui_side_effect_permitted=True)
        if not open_edit:
            return
        href = '/account/edit-ad?id=' + str(listing)
        links = card.find_elements(By.CSS_SELECTOR, 'a[href="' + href + '"]')
        visible = [link for link in links if link.is_displayed()]
        if not visible:
            menus = card.find_elements(By.CSS_SELECTOR, '[data-menu]')
            need(len(menus) == 1 and menus[0].is_displayed(), "OWN_CARD_MENU_UNAVAILABLE")
            self.native_click(menus[0], '#vsAds article.vsa-card [data-menu]', "open_exact_fixture_menu")
            visible = self.until(
                lambda: [link for link in card.find_elements(By.CSS_SELECTOR, 'a[href="' + href + '"]')
                         if link.is_displayed()], "OWN_CARD_EDIT_ACTION_UNAVAILABLE")
        need(len(visible) == 1, "OWN_CARD_EDIT_ACTION_AMBIGUOUS")
        self.native_click(visible[0], '#vsAds article.vsa-card a[href^="/account/edit-ad?id="]', "open_exact_fixture_edit")
        self.until(lambda: urlparse(self.driver.current_url).path.rstrip("/") == "/account/edit-ad",
                   "OWN_CARD_EDIT_NAVIGATION_TIMEOUT")
        self.open_form(editing=True, from_current=True)
        self.event("edit_opened_from_own_listing", listing_id=listing)

    def replay(self, baseline: dict) -> None:
        self.navigate("/account/")
        self.intent("replay_submitted_edit_snapshot")
        result = self.request("POST", PUBLIC_API + "/publish", {
            "draft_id": self.state["edit_draft_id"], "listing_id": self.state["listing_id"],
        }, "publish_receipt")
        need(result["duplicate"] and result["edited"] and result["id"] == self.state["listing_id"]
             and result["status"] in ("published", "active"), "DUPLICATE_RECEIPT_MISMATCH")
        after = self.snapshot()
        self.state["duplicate_after_snapshot"] = after
        self.save()
        need(after["status"] in ("published", "active") and after["hidden"] == 0, "DUPLICATE_REHID_LISTING")
        self.compare_preserved(baseline, after)
        for key in ("title", "description", "price", "photos", "published_at", "notification_count"):
            need(baseline[key] == after[key], "DUPLICATE_CHANGED_" + key.upper())
        self.settled("duplicate_publish_verified", listing_id=self.state["listing_id"])

    def close_fixture(self) -> None:
        self.navigate("/account/")
        self.intent("close_only_test_listing_paused")
        result = self.request("POST", "/api/v7/my-ads/close", {
            "ids": [self.state["listing_id"]], "reason": "paused",
        }, "close")
        need(result["closed"] == 1 and result["review_wait"] is False, "CLOSE_RECEIPT_MISMATCH")
        snap = self.snapshot()
        self.state["closed_snapshot"] = snap
        self.save()
        need(snap["status"] in ("closed", "archived"), "CLOSE_STATE_MISMATCH")
        self.settled("test_listing_closed_paused", listing_id=self.state["listing_id"])

    def quiesce(self) -> dict[str, bool]:
        """Stop future page submissions, then leave this tab without flushing it.

        Already-sent requests may have committed. This is containment, never a
        rollback claim; pending_mutation remains for exact-fixture reconciliation.
        """
        result = {"future_writes_blocked": False, "tracked_writes_settled": False,
                  "left_form_for_blank": False, "inflight_outcome_may_need_reconciliation": True}
        try:
            self.driver.execute_script(r"""
              if(window.__qaFixtureExpected)window.__qaFixtureExpected.stop_writes=true;
              const denied=()=>Promise.reject(new Error('QA_STOPPED'));
              if(window.VSL&&typeof VSL.api==='function'){
                const old=VSL.api;
                VSL.api=function(path,body){return body!==undefined?denied():old.apply(this,arguments);};
              }
              if(window.fetch){const old=window.fetch;window.fetch=function(input,opts){
                const method=String(opts&&opts.method||input&&input.method||'GET').toUpperCase();
                return ['GET','HEAD'].includes(method)?old.apply(this,arguments):denied();
              };}
              if(window.XMLHttpRequest){
                const open=XMLHttpRequest.prototype.open,send=XMLHttpRequest.prototype.send;
                XMLHttpRequest.prototype.open=function(method){this.__qaMethod=String(method).toUpperCase();return open.apply(this,arguments);};
                XMLHttpRequest.prototype.send=function(){
                  if(!['GET','HEAD'].includes(this.__qaMethod||''))throw new Error('QA_STOPPED');
                  return send.apply(this,arguments);
                };
              }
              try{navigator.sendBeacon=function(){return false;};}catch(_){}
              window.onbeforeunload=null;
            """)
            result["future_writes_blocked"] = True
            until = time.monotonic() + 10
            while time.monotonic() < until:
                if self.driver.execute_script("return (window.__qaFixtureInflight||0)===0"):
                    result["tracked_writes_settled"] = True
                    break
                time.sleep(0.2)
            self.driver.get("about:blank")
            result["left_form_for_blank"] = self.driver.current_url == "about:blank"
        except Exception:
            pass
        return result

    def run(self) -> dict[str, Any]:
        need(not self.path.exists(), "EXISTING_RUN_REQUIRES_RECONCILIATION")
        self.save()
        try:
            self.driver.set_script_timeout(25)
            self.driver.set_page_load_timeout(45)
            self.driver.set_window_size(1400, 1050)
            self.preflight()
            if self.cfg.get("resume_after_first_approval"):
                baseline = self.resume_approved_listing()
                initial_photos = [{"id": photo["id"], "rotation": photo["rotation"]}
                                  for photo in baseline["photos"]]
            else:
                if self.cfg.get("resume_draft_id") is not None:
                    self.reuse_reconciled_draft()
                else:
                    self.create_draft()
                self.open_form(editing=False)
                initial_photos = self.fill_and_save(editing=False)
                # Reload only the exact fixture to check its saved UI restoration.
                self.open_form(editing=False)
                self.submit(editing=False)
                submitted = self.snapshot()
                self.assert_content(submitted, edited=False)
                need(submitted["status"] == "moderation" and submitted["hidden"] == 1
                     and submitted["expires_at"] is None and submitted["first_published_at"] is None
                     and submitted["published_at"] is None, "NEW_LISTING_STATE_MISMATCH")
                need([(p["id"], p["rotation"]) for p in submitted["photos"]]
                     == [(p["id"], p["rotation"]) for p in initial_photos],
                     "INITIAL_PHOTO_ATTACH_MISMATCH")
                self.approve_ui("first")
                baseline = self.snapshot()
                self.assert_content(baseline, edited=False)
                try:
                    first = datetime.strptime(baseline["first_published_at"], "%Y-%m-%d %H:%M:%S")
                    expiry = datetime.strptime(baseline["expires_at"], "%Y-%m-%d %H:%M:%S")
                except (ValueError, TypeError):
                    raise Stop("FIRST_TERM_DATE_FORMAT") from None
                need(expiry - first == timedelta(days=self.state["expected_term_days"])
                     and baseline["published_at"] == baseline["first_published_at"],
                     "FIRST_TERM_RULE_MISMATCH")
                need(baseline["notification_count"] == submitted["notification_count"] + 1,
                     "FIRST_APPROVAL_NOTIFICATION_COUNT")
            self.state["preservation_baseline"] = {
                key: baseline[key] for key in (
                    "listing_id", "category_id", "created_at", "expires_at",
                    "first_published_at", "rights_fingerprint",
                )
            }
            self.state["first_approved_baseline"] = baseline
            self.state.setdefault("baseline_origin", "fresh_snapshot_at_first_approval")
            self.state["initial_photo_state"] = initial_photos
            self.save()
            self.public_card(edited=False)
            self.own_list(edited=False, open_edit=True)
            if "resume_expected_ui_photos" in self.state:
                need(self.read_photo_ui() == self.state["resume_expected_ui_photos"],
                     "RESUME_PHOTO_UI_DIFFERS_FROM_REVIEWED_FORM")
            edited_photos = self.fill_and_save(editing=True)
            draft_only = self.snapshot()
            self.state["draft_only_snapshot"] = draft_only
            self.save()
            for key in ("status", "hidden", "title", "description", "price", "photos",
                        "created_at", "published_at", "expires_at", "first_published_at", "rights_fingerprint"):
                need(draft_only[key] == baseline[key], "DRAFT_CHANGED_LIVE_" + key.upper())
            need([p["id"] for p in edited_photos] == list(reversed([p["id"] for p in initial_photos])),
                 "EDIT_PHOTO_REORDER_MISMATCH")
            need(edited_photos == [initial_photos[1], {
                "id": initial_photos[0]["id"], "rotation": (initial_photos[0]["rotation"] + 90) % 360,
            }], "EDIT_PHOTO_ROTATION_MISMATCH")
            self.submit(editing=True)
            remoderated = self.snapshot()
            self.state["remoderated_snapshot"] = remoderated
            self.save()
            self.assert_content(remoderated, edited=True)
            need(remoderated["status"] == "moderation" and remoderated["hidden"] == 1, "EDIT_NOT_REMODERATED")
            self.compare_preserved(baseline, remoderated)
            need([(p["id"], p["rotation"]) for p in remoderated["photos"]]
                 == [(p["id"], p["rotation"]) for p in edited_photos],
                 "EDIT_PHOTO_ATTACH_MISMATCH")
            self.approve_ui("second")
            final_active = self.snapshot()
            self.state["final_active_snapshot"] = final_active
            self.save()
            self.assert_content(final_active, edited=True)
            self.compare_preserved(baseline, final_active)
            need(final_active["notification_count"] == remoderated["notification_count"] + 1,
                 "SECOND_APPROVAL_NOTIFICATION_COUNT")
            self.public_card(edited=True)
            self.own_list(edited=True)
            self.replay(final_active)
            self.close_fixture()
            self.own_list(edited=True, status="done")
            self.state["complete"] = True
            self.state["phase"] = "free_cycle_verified_and_fixture_closed"
            self.save()
            return self.state
        except Exception as exc:
            self.state["complete"] = False
            self.state["phase"] = "stopped_needs_review"
            self.state["error_code"] = exc.code if isinstance(exc, Stop) else "SELENIUM_OR_ADAPTER_FAILURE"
            self.state["error_class"] = type(exc).__name__
            self.state["browser_quiescence"] = self.quiesce()
            # Do not print Selenium messages, response bodies, page source,
            # screenshots, contact fields or credentials.
            self.save()
            raise Stop(self.state["error_code"]) from None


def run_with_driver(driver: Any, cfg: dict[str, Any], journal: str | Path,
                    snapshot_reader: Callable[[int, int, str, int], dict[str, Any]],
                    *, execute: bool = False) -> dict[str, Any]:
    missing = validate_config(cfg)
    if not execute or missing:
        return {
            "status": "prepared_not_executed",
            "missing_local_details": missing,
            "requires": [
                "ordinary public and admin sessions in the selected stream",
                "controlled account and test recipient details",
                "read-only exact-ID fixture oracle",
            ],
            "browser_actions_performed": False,
        }
    return FreeCycle(driver, cfg, Path(journal), snapshot_reader).run()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--journal", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--debugger-address")
    parser.add_argument("--chromedriver")
    parser.add_argument("--oracle", help="Trusted local module:function implementing the read-only snapshot contract")
    args = parser.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    missing = validate_config(cfg)
    if not args.execute:
        print(json.dumps({"status": "prepared_not_executed", "missing_local_details": missing}, ensure_ascii=False))
        return 0
    if missing:
        print(json.dumps({"status": "not_started", "code": "LOCAL_DETAILS_REQUIRED", "missing_local_details": missing}, ensure_ascii=False))
        return 2
    need(re.fullmatch(r"127\.0\.0\.1:[1-9][0-9]{0,4}", args.debugger_address or ""), "EXPLICIT_LOCAL_DEBUGGER_REQUIRED")
    need(args.chromedriver and Path(args.chromedriver).is_file(), "INSTALLED_CHROMEDRIVER_REQUIRED")
    need(args.oracle and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*", args.oracle),
         "TRUSTED_READ_ONLY_ORACLE_REQUIRED")
    module_name, function_name = args.oracle.split(":")
    oracle = getattr(importlib.import_module(module_name), function_name)
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    options = webdriver.ChromeOptions()
    options.debugger_address = args.debugger_address
    service = Service(executable_path=str(Path(args.chromedriver)), log_output=os.devnull)
    driver = webdriver.Chrome(service=service, options=options)
    try:
        expected_profile = os.environ.get("CLOUD_AGENT_BROWSER_PROFILE_DIR", "")
        attached_profile = driver.capabilities.get("chrome", {}).get("userDataDir", "")
        need(expected_profile and attached_profile
             and Path(expected_profile).resolve() == Path(attached_profile).resolve(), "ATTACHED_PROFILE_UNVERIFIED")
        result = run_with_driver(driver, cfg, args.journal, oracle, execute=True)
        print(json.dumps({"status": result["phase"], "complete": result["complete"],
                          "listing_id": result["listing_id"], "journal": str(Path(args.journal))}, ensure_ascii=False))
        return 0
    finally:
        # The explicitly attached Chrome belongs to the user. Stop this driver
        # service; do not call driver.quit(), logout or close the user's tabs.
        service.stop()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Stop as error:
        print(json.dumps({"status": "not_completed", "code": error.code}))
        raise SystemExit(2)
    except Exception as error:
        print(json.dumps({"status": "not_completed", "code": "LOCAL_RUNTIME_FAILURE",
                          "error_class": type(error).__name__}))
        raise SystemExit(2)

