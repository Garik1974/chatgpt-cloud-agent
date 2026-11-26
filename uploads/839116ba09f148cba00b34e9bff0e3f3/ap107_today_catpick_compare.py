"""AP-107 compare: two Registry URLs in one profile, no clicks/login/site writes.
Prepared locally; caller publishes separately. No files_v2 or DB operations.
"""
import contextlib
import io
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

SITE = "https://cc131013.tw1.ru"
STREAM = "stream_224b355297"
QUEUE = "Garik1974/chatgpt-cloud-agent"
REPORT_NAME = "ap107_today_catpick_compare.json"

class CheckFailed(Exception):
    pass

class Discard(io.TextIOBase):
    def __init__(self):
        self.characters = 0

    def write(self, text):
        self.characters += len(text)
        return len(text)

    def flush(self):
        return None

def need(value, code):
    if not value:
        raise CheckFailed(code)

def error_info(exc):
    # Never export str(external_exception): it can contain URLs, HTML or secrets.
    if isinstance(exc, CheckFailed):
        return {"code": str(exc)}
    return {"code": "external_error", "exception_type": type(exc).__name__[:80]}

def context():
    job = os.environ.get("CLOUD_AGENT_JOB_ID", "")
    need(re.fullmatch(r"[0-9a-f]{32}", job) is not None, "job_context_invalid")
    need(os.environ.get("CLOUD_AGENT_STREAM_ID") == STREAM, "stream_context_mismatch")
    need(os.environ.get("CLOUD_AGENT_REPOSITORY") == QUEUE, "queue_context_mismatch")
    need(os.environ.get("CLOUD_AGENT_BRANCH") == "main", "branch_context_mismatch")
    u = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
    need(u.scheme == "https" and u.netloc == "cc131013.tw1.ru" and u.path in ("", "/")
         and not u.query and not u.fragment, "site_context_mismatch")
    raw = os.environ.get("CLOUD_AGENT_OUTPUT_DIR", "")
    need(bool(raw), "output_context_missing")
    out = Path(raw)
    need(out.is_absolute() and out.is_dir(), "output_directory_invalid")
    out = out.resolve()
    need(not (out / REPORT_NAME).exists(), "report_already_exists")
    return job, out

def ensure_no_driver():
    import ctypes
    from ctypes import wintypes
    need(os.name == "nt", "windows_runtime_required")
    class ProcessEntry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
    kernel.Process32FirstW.restype = wintypes.BOOL
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
    kernel.Process32NextW.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    snap = kernel.CreateToolhelp32Snapshot(2, 0)
    need(snap and snap != wintypes.HANDLE(-1).value, "process_inventory_unavailable")
    found = False
    try:
        entry = ProcessEntry()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == "chromedriver.exe":
                found = True
            ok = kernel.Process32NextW(snap, ctypes.byref(entry))
        need(ctypes.get_last_error() == 18, "process_inventory_incomplete")
    finally:
        kernel.CloseHandle(snap)
    need(not found, "existing_chromedriver_do_not_start_parallel")


GUARD_JS = r"""
(() => {
 if (location.origin !== 'https://cc131013.tw1.ru') return;
 const stats = {fetch:0,xhr:0,beacon:0,form:0};
 const okay = m => ['GET','HEAD'].includes(String(m || 'GET').toUpperCase());
 const originalFetch = window.fetch;
 window.fetch = function(input, init) {
   const method = init && init.method || (input instanceof Request ? input.method : 'GET');
   if (!okay(method)) {stats.fetch++; return Promise.reject(new Error('AP107_READ_ONLY'));}
   return originalFetch.apply(this, arguments);
 };
 const methods = new WeakMap(), open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send;
 XMLHttpRequest.prototype.open = function(method) {methods.set(this, method); return open.apply(this, arguments);};
 XMLHttpRequest.prototype.send = function() {
   if (!okay(methods.get(this))) {stats.xhr++; throw new Error('AP107_READ_ONLY');}
   return send.apply(this, arguments);
 };
 if (navigator.sendBeacon) navigator.sendBeacon = function() {stats.beacon++; return false;};
 document.addEventListener('submit', e => {if (!okay(e.target && e.target.method)) {stats.form++;e.preventDefault();e.stopImmediatePropagation();}}, true);
 for (const name of ['submit','requestSubmit']) {
   const original = HTMLFormElement.prototype[name];
   if (original) HTMLFormElement.prototype[name] = function() {
     if (!okay(this.method)) {stats.form++;throw new Error('AP107_READ_ONLY');}
     return original.apply(this, arguments);
   };
 }
 Object.defineProperty(window, '__ap107ReadOnly', {value:{stats:() => Object.assign({}, stats)},configurable:false});
})();
"""

CONTEXT_JS = r"""
const expectedOrigin = location.origin === 'https://cc131013.tw1.ru';
const path = location.pathname;
const known = {'/admin2/':'admin2_slash','/admin2':'admin2_no_slash','/admin2/index.php':'admin2_index_php','/':'site_root'};
let pathClass = Object.prototype.hasOwnProperty.call(known,path) ? known[path] :
  /^\/admin2\//.test(path) ? 'within_admin2_other' : /\/(?:login|signin|auth)(?:[/.]|$)/i.test(path) ? 'login_or_auth_path' : 'other_path';
if (!expectedOrigin) pathClass = 'different_origin';
const root = document.querySelector('[data-vd-root]');
const rawRole = root && root.getAttribute('data-role') || '';
const role = ['owner','admin','accountant','moderator','support','ads','editor'].includes(rawRole) ? rawRole : null;
const navigation = performance.getEntriesByType('navigation')[0];
const status = navigation && navigation.responseStatus;
const guard = window.__ap107ReadOnly;
const forms = Array.from(document.forms || []);
const hasPassword = !!document.querySelector('input[type=password]');
const hasLoginForm = forms.some(form => !!form.querySelector('input[type=password]') ||
  /(?:^|[\s_-])(?:login|signin|auth)(?:$|[\s_-])/i.test((form.id || '') + ' ' + (form.getAttribute('name') || '')));
return {
  expected_origin:expectedOrigin,
  pathname_classification:pathClass,
  known_pathname:expectedOrigin && Object.prototype.hasOwnProperty.call(known,path) ? path : null,
  pathname_equals_previous_strict_check:expectedOrigin && path === '/admin2/',
  ready_state:['loading','interactive','complete'].includes(document.readyState) ? document.readyState : 'unknown',
  root_present:!!root,
  role_attribute_present:!!(root && root.hasAttribute('data-role')),
  role_whitelisted:role,
  role_unrecognized_nonempty:!!rawRole && role === null,
  viewas:root ? !!(root.getAttribute('data-viewas') || '').trim() : null,
  password_input_present:hasPassword,
  login_form_present:hasLoginForm,
  navigation_http_status:Number.isInteger(status) && status >= 100 && status <= 599 ? status : null,
  navigation_http_status_available:Number.isInteger(status) && status >= 100 && status <= 599,
  page_guard_present:!!guard,
  blocked_write_attempts:guard ? guard.stats() : null
};
"""


def main():
    job, out = context()
    report = {"schema":"viksale-ap107-today-catpick-compare/v1", "job_id":job,
              "stream_id":STREAM, "status":"started", "site_navigation_count":0,
              "clicks":0, "login_submitted":False, "files_api_calls":0, "database_calls":0,
              "raw_dom_text_or_values_exported":False, "started_at_utc":datetime.now(timezone.utc).isoformat(),
              "pages":[]}
    sink = Discard()
    driver = service = None
    with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        try:
            ensure_no_driver()
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            bundle = Path(sys.executable).resolve().parent.parent / "browser"
            chrome, chromedriver = bundle / "chrome" / "chrome.exe", bundle / "chromedriver.exe"
            need(chrome.is_file() and chromedriver.is_file(), "bundled_browser_unavailable")
            profile = Path(os.environ.get("CLOUD_AGENT_BROWSER_PROFILE_DIR", ""))
            downloads = Path(os.environ.get("CLOUD_AGENT_BROWSER_DOWNLOAD_DIR", ""))
            need(profile.is_absolute() and profile.is_dir() and downloads.is_absolute() and downloads.is_dir(),
                 "selected_browser_directories_unavailable")
            options = Options()
            options.binary_location = str(chrome)
            options.add_argument("--user-data-dir=" + str(profile))
            options.add_argument("--no-first-run")
            options.add_argument("--no-default-browser-check")
            options.add_argument("--window-size=1440,1100")
            options.add_experimental_option("prefs", {"download.default_directory":str(downloads), "download.prompt_for_download":True})
            options.set_capability("goog:loggingPrefs", {"browser":"ALL"})
            service = Service(str(chromedriver), log_output=os.devnull)
            driver = webdriver.Chrome(service=service, options=options)
            driver.set_page_load_timeout(60)
            driver.set_script_timeout(15)
            for handle in list(driver.window_handles):
                driver.switch_to.window(handle)
                driver.get("about:blank")
            driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source":GUARD_JS})
            # Exact accepted URLs from docs/project/admin-pages/REGISTRY.json.
            # One browser/profile, no retries/reloads, no custom API requests.
            for page_key, path in (("today", "/admin2/"), ("catpick", "/admin2/?s=catpick")):
                item = {"page_key":page_key}
                report["pages"].append(item)
                try:
                    report["site_navigation_count"] += 1
                    driver.get(SITE + path)
                except Exception as exc:
                    item["navigation_error"] = error_info(exc)
                try:
                    item["page_context"] = driver.execute_script(CONTEXT_JS)
                    item["screen_markers"] = driver.execute_script("""
                      const root=document.querySelector('[data-vd-root]');
                      const screen=root && root.getAttribute('data-screen');
                      return {screen_whitelisted:['today','catpick'].includes(screen)?screen:null,
                        catpick_try_select_present:!!document.querySelector('#vdcpTry')};
                    """)
                except Exception as exc:
                    item["context_error"] = error_info(exc)
                try:
                    entries = driver.get_log("browser")
                    item["console"] = {"entry_count":len(entries),
                        "javascript_severe_count":sum(x.get("level") == "SEVERE" and x.get("source") == "javascript" for x in entries),
                        "other_severe_count":sum(x.get("level") == "SEVERE" and x.get("source") != "javascript" for x in entries),
                        "raw_messages_exported":False}
                except Exception as exc:
                    item["console"] = {"status":"unavailable", **error_info(exc)}
            report["status"] = "observed"
        except Exception as exc:
            report.update(status="incomplete", **error_info(exc))
        finally:
            if driver is not None:
                try:
                    entries = driver.get_log("browser")
                    report["console"] = {"entry_count":len(entries),
                        "javascript_severe_count":sum(x.get("level") == "SEVERE" and x.get("source") == "javascript" for x in entries),
                        "other_severe_count":sum(x.get("level") == "SEVERE" and x.get("source") != "javascript" for x in entries),
                        "raw_messages_exported":False}
                except Exception as exc:
                    report["console"] = {"status":"unavailable", **error_info(exc)}
                try:
                    driver.get("about:blank")
                except Exception:
                    pass
                try:
                    driver.quit()
                    report["driver_closed"] = True
                except Exception as exc:
                    report["driver_cleanup_error"] = error_info(exc)
            if service is not None:
                try:
                    service.stop()
                except Exception:
                    pass
    report["suppressed_stdout_stderr_characters"] = sink.characters
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    with (out / REPORT_NAME).open("x", encoding="utf-8", newline="\n") as target:
        json.dump(report, target, ensure_ascii=False, indent=2)
        target.write("\n")
    print(json.dumps({"report":REPORT_NAME, "status":report["status"]}))
    return 0 if report["status"] == "observed" else 2


if __name__ == "__main__":
    raise SystemExit(main())

