"""AP-107 read-only observation candidate; prepare locally, publish only after review.

Runtime: selected Windows Cloud Agent, Python job/v2. No file/DB business writes.
Browser writes are blocked at the page fetch/XHR/beacon/form APIs; the positive
selection probe restores the category-only browser recent preference afterwards.
No login submission, raw API rows, cookies, credentials, or full-page screenshots.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

SITE = "https://cc131013.tw1.ru"
STREAM = "stream_224b355297"
QUEUE = "Garik1974/chatgpt-cloud-agent"
SOURCE_REF = "87b715e2a5d658e54351bbd1b2b42c22f7f12d41"
REPORT_NAME = "ap107_readonly_preflight_report.json"
COLLECT_DB_SCHEMA = True
TARGET_TABLES = ("vs_catpick_syn", "vs_catpick_pop", "vs_suggest_miss", "ad_categories")
MAX_READ_BYTES = 1024 * 1024
FILES = (
    ("admin2/assets/vs-dash-catpick.min.js", 12673, "3a335439894cfcc974b95b8deadce0bf8c99212f530f1cd79a9ed69eae287cd6"),
    ("js/vs-catpick.min.js", 31113, "2b04db0322e9b58813f1e9198241e435c0b04dd051a1ad1f0e679b93090cd7c4"),
    ("css/vs-catpick.min.css", 7887, "3d9f423699aaec5dfc5eb131f3a45a3132df9b0422e6543bbc826d8ea659779a"),
    ("api/v7/admin-catpick.php", 9393, "026dcbefaebbd5ab4b2522a63a6a2d5b4f72350edd9f814370ecc51ea4e33dfe"),
    ("api/v7/cats.php", 2470, "cc4d4ec935b3e5d1fcdff1cb246fcf77e2b52aa2fbf641810af467b96c0ed4db"),
    ("lib/VsCatTree.php", 14291, "00c85a6df2b92718cc231eaa53b45942fbffac0d733e810270fa8ba2a602d56b"),
    # This optional dictionary is absent from the pinned COPY repository. Observe
    # live presence/size/hash only; do not export its content or invent a pin.
    ("content/cat-synonyms.json", None, None),
    # Accepted AP-001 deployment, job 011471f9e25d4aafaf4771bbb08898f4.
    ("admin2/_layout.php", 15973, "9d2155235dd10b9d28fc2eefc2c5485020936b13160019f1ceaa99bdf9f62c0b"),
    ("admin2/assets/vs-dash.min.js", 175896, "5c523ab06a36c79403bc1b68568441516cbb384777042cc0d1b84119efa92b3e"),
)
NATIVE_REQUIRED = ("admin2/assets/vs-dash-catpick.min.js", "js/vs-catpick.min.js", "admin2/_layout.php", "admin2/assets/vs-dash.min.js")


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


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def canonical_digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))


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


def list_entries(raw):
    need(type(raw) is list and len(raw) <= 20000, "listing_shape_unknown")
    entries = {}
    for row in raw:
        need(type(row) is dict, "listing_record_unknown")
        name = row.get("name")
        need(type(name) is str and name not in ("", ".", "..") and
             all(c not in name for c in ("/", "\\", "\x00")), "listing_name_invalid")
        need(type(row.get("path")) is str and type(row.get("type")) is str,
             "listing_metadata_unknown")
        size = row.get("size")
        need(size is None or type(size) is int and size >= 0, "listing_size_unknown")
        need(name not in entries, "listing_duplicate_name")
        entries[name] = row
    return entries


def source_observation(api, report):
    listings = {}
    report["directory_checks"] = []
    for parent in sorted({str(PurePosixPath(row[0]).parent) for row in FILES}):
        item = {"path": parent}
        try:
            report["sdk_read_calls"]["list_all"] += 1
            listings[parent] = list_entries(api.list_all(parent))
            item.update(status="complete", entry_count=len(listings[parent]))
        except Exception as exc:
            item.update(status="unavailable", **error_info(exc))
        report["directory_checks"].append(item)
    with tempfile.TemporaryDirectory(prefix="ap107-source-read-") as private:
        for index, (path, size, digest) in enumerate(FILES):
            item = {"path": path, "expected_size_bytes": size, "expected_sha256": digest}
            report["source_checks"].append(item)
            parent = str(PurePosixPath(path).parent)
            listing = listings.get(parent)
            if listing is None:
                item["status"] = "directory_unavailable"
                continue
            entry = listing.get(PurePosixPath(path).name)
            if entry is None:
                item["status"] = "absent"
                continue
            try:
                need(entry["type"] == "file", "source_is_not_regular_file")
                need(type(entry.get("size")) is int and entry["size"] <= MAX_READ_BYTES,
                     "source_size_unavailable_or_over_limit")
                dest = Path(private) / (str(index) + ".bin")
                report["sdk_read_calls"]["read_to_file"] += 1
                api.read_to_file(path, str(dest))
                need(dest.is_file() and not dest.is_symlink(), "source_readback_missing")
                need(dest.stat().st_size <= MAX_READ_BYTES, "source_readback_over_limit")
                data = dest.read_bytes()
                item.update(size_bytes=len(data), sha256=sha256(data), contents_exported=False)
                item["listing_size_matches_readback"] = entry["size"] == len(data)
                item["status"] = ("observed_unpinned" if digest is None else
                                  "match" if len(data) == size and item["sha256"] == digest else "drift")
            except Exception as exc:
                item.update(status="unavailable", **error_info(exc))
    report["source_pins_match"] = all(x["status"] == "match" for x in report["source_checks"] if x["expected_sha256"] is not None)
    report["source_drift_is_diagnostic"] = True


def php_presence():
    executable = shutil.which("php")
    if executable is None:
        return {"status": "not_on_path", "disk_scan_performed": False}
    try:
        result = subprocess.run([executable, "-n", "-v"], capture_output=True, timeout=10, check=False)
        match = re.search(rb"(?:^|\n)PHP ([0-9]+\.[0-9]+\.[0-9]+)", result.stdout[:16384])
        return {"status": "present" if result.returncode == 0 and match else "version_unconfirmed",
                "exit_code": result.returncode, "version": match.group(1).decode("ascii") if match else None,
                "disk_scan_performed": False, "php_application_code_executed": False}
    except Exception as exc:
        return {"status": "version_unavailable", "disk_scan_performed": False, **error_info(exc)}


def envelope(raw):
    need(type(raw) is dict, "sdk_response_not_object")
    # Known JSON-style data envelope only. No undocumented transport calls.
    return raw["data"] if type(raw.get("data")) is dict else raw


def key_names(value):
    return sorted(k for k in value if type(k) is str and re.fullmatch(r"[a-zA-Z0-9_]{1,80}", k)) if type(value) is dict else []


def schema_observation(api, features, report):
    result = {"status": "started", "rows_exported": False, "select_queries": 0, "dml_calls": 0,
              "complete": False, "pages": 0, "target_tables": [], "fk_dependencies": []}
    report["db_schema"] = result
    if not COLLECT_DB_SCHEMA:
        result["status"] = "not_requested"
        return
    if features.get("database") is not True:
        result["status"] = "database_capability_unavailable"
        return
    try:
        need(callable(getattr(api, "db_ping", None)) and callable(getattr(api, "db_schema", None)),
             "db_public_method_missing")
        report["sdk_read_calls"]["db_ping"] += 1
        ping = envelope(api.db_ping())
        result["ping_response_keys"] = key_names(ping)
        result["ping_explicit_failure"] = ping.get("ok") is False or ping.get("connected") is False
        need(not result["ping_explicit_failure"], "db_ping_explicit_failure")
        result["connected_verified"] = False
        cursor, seen_cursors, tables = 0, set(), {}
        for page_number in range(200):
            cursor_key = canonical_digest(cursor)
            need(cursor_key not in seen_cursors, "schema_cursor_cycle")
            seen_cursors.add(cursor_key)
            report["sdk_read_calls"]["db_schema"] += 1
            page = envelope(api.db_schema(limit=100, cursor=cursor))
            result["pages"] = page_number + 1
            result["last_page_key_names"] = key_names(page)
            need(type(page.get("tables")) is list and type(page.get("has_more")) is bool,
                 "schema_response_shape_unconfirmed")
            need(page.get("scan_truncated") is not True, "schema_scan_truncated")
            result["schema_read_success"] = True
            result["connected_verified"] = True
            for table in page["tables"]:
                need(type(table) is dict, "schema_table_shape_unconfirmed")
                name = table.get("table", table.get("name", table.get("table_name")))
                sql = table.get("create_sql")
                need(type(name) is str and re.fullmatch(r"[A-Za-z0-9_$]{1,64}", name) is not None,
                     "schema_table_name_unconfirmed")
                need(name not in tables, "schema_duplicate_table")
                tables[name] = sql if type(sql) is str and 0 < len(sql.encode("utf-8")) <= 131072 else None
            need(len(tables) <= 20000, "schema_table_limit")
            if page["has_more"] is False:
                result["complete"] = True
                break
            nxt = page.get("next_cursor")
            need(type(nxt) in (int, str) and nxt != cursor and not isinstance(nxt, bool),
                 "schema_next_cursor_unconfirmed")
            need(not isinstance(nxt, str) or len(nxt) <= 1024, "schema_cursor_over_limit")
            cursor = nxt
        need(result["complete"], "schema_page_limit_incomplete")
        result["table_count"] = len(tables)
        result["ddl_inventory_complete"] = all(sql is not None for sql in tables.values())
        result["ddl_unavailable_count"] = sum(sql is None for sql in tables.values())
        result["missing_target_tables"] = [name for name in TARGET_TABLES if name not in tables]
        result["target_ddl_unavailable"] = [name for name in TARGET_TABLES if name in tables and tables[name] is None]
        # Only the four requested definitions leave the job. Definitions for all
        # other tables are discarded after extracting FK endpoints.
        for name in TARGET_TABLES:
            if name in tables and tables[name] is not None:
                result["target_tables"].append({"name": name, "create_sql": tables[name],
                                                "sha256": sha256(tables[name].encode("utf-8"))})
        # This is a bounded dependency identifier index, NOT a SQL parser or a
        # proof of safe CRUD/cascades/triggers. Parent must review actual DDL.
        refs = re.compile(r"\bREFERENCES\s+(?:`?([A-Za-z0-9_$]+)`?\s*\.\s*)?`?([A-Za-z0-9_$]+)`?\s*\(", re.I)
        for name, sql in tables.items():
            if sql is None:
                continue
            for match in refs.finditer(sql):
                target = match.group(2)
                if name in TARGET_TABLES or target in TARGET_TABLES:
                    edge = {"from_table": name, "to_table": target}
                    if match.group(1):
                        edge["referenced_schema_identifier"] = match.group(1)
                    if edge not in result["fk_dependencies"]:
                        result["fk_dependencies"].append(edge)
        result["dependency_extraction"] = "references_identifier_index_only_not_full_sql_parser"
        result["crud_ready"] = False
        result["status"] = ("targets_missing" if result["missing_target_tables"] else
                            "target_ddl_incomplete" if result["target_ddl_unavailable"] else "observed")
    except Exception as exc:
        result.update(status="incomplete", **error_info(exc))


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
 const origFetch = window.fetch;
 window.fetch = function(input, init) {
   const method = init && init.method || (input instanceof Request ? input.method : 'GET');
   if (!okay(method)) {stats.fetch++; return Promise.reject(new Error('AP107_READ_ONLY'));}
   return origFetch.apply(this, arguments);
 };
 const methods = new WeakMap(), open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send;
 XMLHttpRequest.prototype.open = function(method) {methods.set(this, method); return open.apply(this, arguments);};
 XMLHttpRequest.prototype.send = function() {
   if (!okay(methods.get(this))) {stats.xhr++; throw new Error('AP107_READ_ONLY');}
   return send.apply(this, arguments);
 };
 if (navigator.sendBeacon) navigator.sendBeacon = function() {stats.beacon++; return false;};
 const allowedForm = form => okay(form && form.method);
 document.addEventListener('submit', e => {if (!allowedForm(e.target)) {stats.form++;e.preventDefault();e.stopImmediatePropagation();}}, true);
 for (const name of ['submit','requestSubmit']) {
   const original = HTMLFormElement.prototype[name];
   if (original) HTMLFormElement.prototype[name] = function() {
     if (!allowedForm(this)) {stats.form++;throw new Error('AP107_READ_ONLY');}
     return original.apply(this, arguments);
   };
 }
 let recent = null, readable = false;
 try {recent = localStorage.getItem('vs_cp_recent'); readable = true;} catch (_) {}
 Object.defineProperty(window, '__ap107ReadOnly', {value:{
   stats:() => Object.assign({}, stats),
   restoreRecent:() => {
     if (!readable) return false;
     try {if (recent === null) localStorage.removeItem('vs_cp_recent'); else localStorage.setItem('vs_cp_recent', recent); return true;} catch (_) {return false;}
   }
 }, configurable:false});
})();
"""

API_SUMMARY_JS = r"""
const done = arguments[arguments.length - 1];
(async () => {
 const object = x => x && typeof x === 'object' && !Array.isArray(x);
 const unpack = x => object(x) && object(x.data) ? x.data : x;
 const number = x => Number.isSafeInteger(x) && x >= 0 ? x : null;
 const safeVersion = x => typeof x === 'string' && /^[a-zA-Z0-9._:-]{1,100}$/.test(x) ? x : null;
 async function get(path) {
   const control = new AbortController(), timer = setTimeout(() => control.abort(), 20000);
   try {
     const r = await fetch(path, {method:'GET', credentials:'same-origin', cache:'no-store', signal:control.signal});
     const text = await r.text();
     if (text.length > 2000000) return {status:r.status, error:'response_over_limit'};
     let body; try {body = unpack(JSON.parse(text));} catch (_) {return {status:r.status,error:'not_json'};}
     return {status:r.status, body};
   } catch (e) {return {status:null,error:e && e.name === 'AbortError' ? 'timeout' : 'request_failed'};}
   finally {clearTimeout(timer);}
 }
 const admin = await get('/api/v7/admin/catpick?action=get');
 const publicCats = await get('/api/v7/cats');
 const result = {admin:{http_status:admin.status}, public:{http_status:publicCats.status}};
 if (admin.error) result.admin.error = admin.error;
 if (publicCats.error) result.public.error = publicCats.error;
 const a = admin.body;
 if (admin.status === 200 && object(a) && object(a.tree) && Array.isArray(a.syn) && Array.isArray(a.miss) && Array.isArray(a.pop) && Array.isArray(a.pop_now)) {
   const missStatus = {new:0,done:0,hidden:0,other:0};
   a.miss.forEach(x => {const s = x && x.st; missStatus[Object.hasOwn(missStatus,s) ? s : 'other']++;});
   Object.assign(result.admin, {shape_confirmed:true, can_edit:a.can_edit === true,
     tree:{v:safeVersion(a.tree.v),n:number(a.tree.n),leaf:number(a.tree.leaf),syn:number(a.tree.syn),base_syn:number(a.tree.base_syn)},
     returned_miss_count:a.miss.length, returned_miss_status_counts:missStatus,
     returned_syn_count:a.syn.length, returned_active_syn_count:a.syn.filter(x => x && Number(x.active) === 1).length,
     configured_pop_count:a.pop.length, effective_pop_count:a.pop_now.length,
     row_limits:{miss:200,syn:1000,pop:12}, counts_are_returned_rows_only:true});
 } else result.admin.shape_confirmed = false;
 const p = publicCats.body;
 if (publicCats.status === 200 && object(p) && Array.isArray(p.n) && object(p.syn) && Array.isArray(p.pop)) {
   const rows = p.n.filter(x => Array.isArray(x) && Number.isSafeInteger(x[0]) && Number.isSafeInteger(x[1]) && typeof x[3] === 'string');
   const parents = new Set(rows.map(x => x[1]));
   const leaves = rows.filter(x => !parents.has(x[0]));
   Object.assign(result.public, {shape_confirmed:rows.length === p.n.length, v:safeVersion(p.v),
     nodes_count:rows.length, leaves_count:leaves.length, synonym_keys_count:Object.keys(p.syn).length,
     popular_count:p.pop.length});
   // These are public catalog labels retained only in this tab for a positive
   // lookup. No search/miss word or administrator identity leaves the browser.
   window.__ap107PublicCandidates = leaves.filter(x => /^[\p{L}][\p{L}\p{M}\s\-]{2,58}$/u.test(x[3])).map(x => ({id:x[0],title:x[3]}));
 } else result.public.shape_confirmed = false;
 done(result);
})().catch(() => done({error:'summary_failed'}));
"""


def browser_observation(report, out):
    browser = {"status": "started", "login_submitted": False, "raw_payloads_exported": False,
               "screenshots": [], "positive_probe": {"status": "not_started"}}
    report["browser"] = browser
    driver = service = None
    try:
        ensure_no_driver()
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support.ui import WebDriverWait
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
        options.add_experimental_option("prefs", {"download.default_directory": str(downloads), "download.prompt_for_download": True})
        options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
        service = Service(str(chromedriver), log_output=os.devnull)
        driver = webdriver.Chrome(service=service, options=options)
        driver.set_page_load_timeout(60)
        driver.set_script_timeout(50)
        for handle in list(driver.window_handles):
            driver.switch_to.window(handle)
            driver.get("about:blank")
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": GUARD_JS})
        driver.get(SITE + "/admin2/?s=catpick")
        role = driver.execute_script("""
          if(location.origin !== 'https://cc131013.tw1.ru' || location.pathname !== '/admin2/') return null;
          const root=document.querySelector('[data-vd-root]'); if(!root) return null;
          const role=root.getAttribute('data-role')||'';
          if(!['owner','admin','accountant','moderator','support','ads','editor'].includes(role)) return null;
          return {role,viewas:!!(root.getAttribute('data-viewas')||'').trim()};
        """)
        browser["owner_context"] = role
        if not role or role.get("role") != "owner" or role.get("viewas"):
            browser["status"] = "owner_session_not_confirmed"
            return
        need(driver.execute_script("return !!window.__ap107ReadOnly"), "page_readonly_guard_missing")
        wait = WebDriverWait(driver, 25)
        try:
            wait.until(lambda d: d.execute_script("return !!document.querySelector('#vdcpTry')"))
            browser["screen_ready"] = True
        except Exception:
            browser["screen_ready"] = False
        browser["api"] = driver.execute_async_script(API_SUMMARY_JS)
        browser["api_summary_sha256"] = canonical_digest(browser["api"])
        checks = {x["path"]: x["status"] for x in report["source_checks"]}
        if not all(checks.get(path) == "match" for path in NATIVE_REQUIRED):
            browser["positive_probe"] = {"status": "skipped", "reason": "source_pin_drift_or_unavailable"}
            browser["status"] = "observed_with_source_drift"
            return
        need(browser.get("screen_ready") is True, "catpick_screen_not_ready")
        field = driver.find_element(By.CSS_SELECTOR, "#vdcpTry + input.vs-cp__in")
        field.click()
        wait.until(lambda d: d.execute_script("return !!(window.VsCatPick && VsCatPick.ready())"))
        probe = driver.execute_script("""
          for (const c of window.__ap107PublicCandidates || []) {
            const found = VsCatPick.find(c.title,{mode:'leaf'});
            if(found.length && found[0].leaf && found[0].id === c.id) return c;
          } return null;
        """)
        need(type(probe) is dict and type(probe.get("id")) is int and type(probe.get("title")) is str,
             "positive_public_category_unavailable")
        field.send_keys(Keys.CONTROL, "a")
        field.send_keys(probe["title"])
        wait.until(lambda d: d.execute_script("""
          const input=document.querySelector('#vdcpTry + input.vs-cp__in');
          const active=input && document.getElementById(input.getAttribute('aria-activedescendant')||'');
          return !!(active && active.querySelector('.vs-cp__n') && active.querySelector('.vs-cp__n').textContent === arguments[0]);
        """, probe["title"]))
        field.send_keys(Keys.ENTER)
        wait.until(lambda d: d.execute_script("return document.querySelector('#vdcpTry').value === arguments[0]", str(probe["id"])))
        field.click()
        wait.until(lambda d: d.execute_script("return document.querySelector('#vdcpTry + input.vs-cp__in').getAttribute('aria-expanded')==='true'"))
        field.send_keys(Keys.ESCAPE)
        wait.until(lambda d: d.execute_script("return document.querySelector('#vdcpTry + input.vs-cp__in').getAttribute('aria-expanded')==='false'"))
        browser["positive_probe"] = {"status": "observed", "category_id": probe["id"],
                                     "native_positive_search": True, "native_enter_selected": True,
                                     "native_reopen_escape_closed": True, "unknown_searches": 0}
        card = driver.execute_script("return document.querySelector('#vdcpTry').closest('.vd-card')")
        if card is not None:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'})", card)
            safe_crop = driver.execute_script("""
              const card=arguments[0], r=card.getBoundingClientRect(), top=document.querySelector('#vdTop');
              const h=top && top.getBoundingClientRect();
              return card.querySelectorAll('select').length===1 && !!card.querySelector('#vdcpTry') &&
                !card.querySelector('#vdTop,input[type=password],table') && r.width>0 && r.height>0 &&
                r.top>=0 && r.bottom<=innerHeight && r.left>=0 && r.right<=innerWidth &&
                !(h && r.top<h.bottom && r.bottom>h.top && r.left<h.right && r.right>h.left);
            """, card)
            if safe_crop:
                picture = card.screenshot_as_png
                need(len(picture) <= 3 * 1024 * 1024, "screenshot_size_limit")
                filename = "ap107_try_card_only.png"
                with (out / filename).open("xb") as target:
                    target.write(picture)
                browser["screenshots"].append({"filename": filename, "size_bytes": len(picture),
                                                "sha256": sha256(picture), "scope": "try_card_only_no_header_or_search_history"})
        browser["status"] = "observed"
    except Exception as exc:
        browser.update(status="incomplete", **error_info(exc))
    finally:
        if driver is not None:
            try:
                cleanup = driver.execute_script("""
                  const guard=window.__ap107ReadOnly;
                  return guard ? {blocked_write_attempts:guard.stats(),recent_restored:guard.restoreRecent()} : null;
                """)
                browser["guard_and_cleanup"] = cleanup
            except Exception as exc:
                browser["guard_cleanup_error"] = error_info(exc)
            try:
                entries = driver.get_log("browser")
                browser["console"] = {"entries_count": len(entries),
                  "javascript_severe_count": sum(x.get("level") == "SEVERE" and x.get("source") == "javascript" for x in entries),
                  "other_severe_count": sum(x.get("level") == "SEVERE" and x.get("source") != "javascript" for x in entries),
                  "raw_messages_exported": False}
            except Exception as exc:
                browser["console"] = {"status": "unavailable", **error_info(exc)}
            try:
                driver.get("about:blank")
            except Exception:
                pass
            try:
                driver.quit()
                browser["driver_closed"] = True
            except Exception as exc:
                browser["driver_cleanup_error"] = error_info(exc)
        if service is not None:
            try:
                service.stop()
            except Exception:
                pass


def main():
    job, out = context()
    report = {"schema": "viksale-ap107-readonly-preflight/v1", "stage_id": "AP-107", "job_id": job,
              "stream_id": STREAM, "source_repository": "Garik1974/COPY-VikSale", "source_ref": SOURCE_REF,
              "started_at_utc": datetime.now(timezone.utc).isoformat(), "status": "started",
              "source_checks": [], "site_file_writes": 0, "db_dml_calls": 0, "business_mutations_requested": 0,
              "raw_sdk_values_exported": False, "private_data_exported": False,
              "sdk_read_calls": {"capabilities": 0, "list_all": 0, "read_to_file": 0, "db_ping": 0, "db_schema": 0},
              "acceptance_scope": "read_only_baseline_not_crud_or_deployment_acceptance"}
    sink = Discard()
    with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        try:
            import sbx
            api = sbx.files_v2
            for method in ("capabilities", "list_all", "read_to_file"):
                need(callable(getattr(api, method, None)), "public_sdk_method_missing")
            report["sdk_read_calls"]["capabilities"] += 1
            caps = api.capabilities()
            need(type(caps) is dict and type(caps.get("features")) is dict, "capabilities_shape_unknown")
            features = caps["features"]
            feature_keys = ("pagination", "sha256", "database", "database_write", "database_table_backups",
                            "database_group_restore", "database_idempotency")
            report["capabilities"] = {"api_version": caps.get("api_version") if type(caps.get("api_version")) is int else None,
                                      "features": {k: features[k] if type(features.get(k)) is bool else None for k in feature_keys}}
            source_observation(api, report)
            report["php_cli"] = php_presence()
            schema_observation(api, features, report)
            browser_observation(report, out)
            report["status"] = "observation_completed"
        except Exception as exc:
            report.update(status="observation_incomplete", **error_info(exc))
    report["suppressed_stdout_stderr_characters"] = sink.characters
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    report["limitations"] = [
        "No CRUD, source deployment, migrations, or login submission was performed.",
        "GET requests can update ordinary application caches/rate counters; no claim that all server state is unchanged.",
        "Returned admin counts describe capped response rows, not complete database totals.",
        "Page network guard covers fetch/XHR/beacon/forms; it is not a general browser/network sandbox.",
        "Schema FK identifier extraction is not a trigger/cascade/uniqueness review or proof of safe CRUD.",
    ]
    with (out / REPORT_NAME).open("x", encoding="utf-8", newline="\n") as target:
        json.dump(report, target, ensure_ascii=False, indent=2)
        target.write("\n")
    print(json.dumps({"report": REPORT_NAME, "status": report["status"]}, ensure_ascii=False))
    return 0 if report["status"] == "observation_completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
