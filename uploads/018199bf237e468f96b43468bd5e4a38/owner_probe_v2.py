"""Read-only owner/no-view-as probe after the manual-login job is terminal.
Two ordinary admin GET navigations and one gated baseline state GET. No login
submission, credential/cookie/storage reads, raw rows, or business mutations.
Browser concurrency fails closed before any WebDriver is created.
"""
import contextlib
import ctypes
import io
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
QUEUE = 'Garik1974/chatgpt-cloud-agent'
REPORT_NAME = 'ap107_owner_probe_v2.json'
JOURNAL_NAME = 'ap107_owner_probe_v2_journal.jsonl'

class CheckError(RuntimeError): pass

def need(condition, code):
    if not condition: raise CheckError(code)

def error_info(exc):
    return {'code':str(exc)} if isinstance(exc,CheckError) else {'code':'external_error','exception_type':type(exc).__name__}

class Discard(io.TextIOBase):
    def __init__(self): self.count=0
    def write(self,value): self.count+=len(value);return len(value)
    def flush(self): pass

def concurrency_metadata(chrome):
    """Inspect executable names/paths only; never command lines or profiles.

    Any bundled Chrome or ChromeDriver blocks this launch. This intentionally
    also blocks another stream using the bundled binary. Unresolvable Chrome
    identities fail closed. Other installed Chrome binaries are not conflicts.
    No process is terminated or otherwise controlled by this check.
    """
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    for name in ("Process32FirstW", "Process32NextW"):
        method = getattr(kernel, name)
        method.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        method.restype = wintypes.BOOL
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL

    metadata = {"bundled_chrome": 0, "chromedriver": 0,
                "unresolved_chrome_identity": 0}
    target = os.path.normcase(os.path.abspath(str(chrome)))
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    need(snapshot != ctypes.c_void_p(-1).value,
         "process_inventory_unavailable")
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(entry)
        need(kernel.Process32FirstW(snapshot, ctypes.byref(entry)),
             "process_inventory_unavailable")
        while True:
            name = entry.szExeFile.casefold()
            if name == "chromedriver.exe":
                metadata["chromedriver"] += 1
            elif name == "chrome.exe":
                process = kernel.OpenProcess(0x1000, False, entry.th32ProcessID)
                if not process:
                    # ERROR_INVALID_PARAMETER means the process has vanished.
                    if ctypes.get_last_error() != 87:
                        metadata["unresolved_chrome_identity"] += 1
                else:
                    try:
                        size = wintypes.DWORD(32768)
                        buffer = ctypes.create_unicode_buffer(size.value)
                        if kernel.QueryFullProcessImageNameW(
                                process, 0, buffer, ctypes.byref(size)):
                            actual = os.path.normcase(os.path.abspath(buffer.value))
                            metadata["bundled_chrome"] += actual == target
                        else:
                            metadata["unresolved_chrome_identity"] += 1
                    finally:
                        kernel.CloseHandle(process)
            ctypes.set_last_error(0)
            if not kernel.Process32NextW(snapshot, ctypes.byref(entry)):
                need(ctypes.get_last_error() == 18,
                     "process_inventory_incomplete")
                break
    finally:
        kernel.CloseHandle(snapshot)
    return metadata

GUARD_JS = r"""
(() => {
 const stats={fetch:0,xhr:0,beacon:0,form:0};
 const okay=m=>['GET','HEAD'].includes(String(m||'GET').toUpperCase());
 const originalFetch=window.fetch;
 window.fetch=function(input,init){
   const method=(init&&init.method)||(input instanceof Request?input.method:'GET');
   if(!okay(method)){stats.fetch++;return Promise.reject(new Error('AP107_READ_ONLY'));}
   return originalFetch.apply(this,arguments);
 };
 const methods=new WeakMap(),open=XMLHttpRequest.prototype.open,send=XMLHttpRequest.prototype.send;
 XMLHttpRequest.prototype.open=function(method){methods.set(this,method);return open.apply(this,arguments);};
 XMLHttpRequest.prototype.send=function(){if(!okay(methods.get(this))){stats.xhr++;throw new Error('AP107_READ_ONLY');}return send.apply(this,arguments);};
 navigator.sendBeacon=()=>{stats.beacon++;return false;};
 document.addEventListener('submit',event=>{stats.form++;event.preventDefault();event.stopImmediatePropagation();},true);
 for(const name of ['submit','requestSubmit'])HTMLFormElement.prototype[name]=function(){stats.form++;throw new Error('AP107_NO_FORM_SUBMISSION');};
 Object.defineProperty(window,'__ap107ReadOnly',{value:{stats:()=>({...stats})},configurable:false});
})();
//# sourceURL=ap107-access-readonly-guard.js
"""

CONTEXT_JS = r"""
const same=location.origin==='https://cc131013.tw1.ru',path=location.pathname;
const paths={'/admin2/login.php':'login','/admin2/':'dashboard','/admin2':'dashboard_no_slash','/admin2/index.php':'dashboard_index','/admin2/code.php':'code_gate','/':'site_root'};
const pathClass=same?(Object.prototype.hasOwnProperty.call(paths,path)?paths[path]:'other_site_path'):'other_origin';
const root=document.querySelector('[data-vd-root]'),rawRole=root?.getAttribute('data-role')||'';
const role=['owner','admin','accountant','moderator','support','ads','editor'].includes(rawRole)?rawRole:null;
const rawScreen=root?.getAttribute('data-screen')||'';
const title=String(document.title||'');
const titleClass=/privacy error|ошибка конфиденциальности|соединение не защищено/i.test(title)?'privacy_error':/404|not found|не найден/i.test(title)?'not_found':/вход|login|sign in/i.test(title)?'login':/виксейл|виксайл|viksale/i.test(title)?'site_title':'other';
const passwordControl=document.querySelector('input[type=password]'),password=!!passwordControl;
const loginControl=document.querySelector('input[autocomplete=username],input[type=email],input[name=login],input[name=email]');
const autofilled=e=>{try{return !!e&&e.matches(':-webkit-autofill');}catch(_){return false;}};
const forms=Array.from(document.forms||[]);
const login=forms.some(form=>!!form.querySelector('input[type=password]'));
const nav=performance.getEntriesByType('navigation')[0],status=nav&&nav.responseStatus;
return {same_origin:same,path_class:pathClass,known_pathname:same&&Object.prototype.hasOwnProperty.call(paths,path)?path:null,
 ready_state:document.readyState,title_class:titleClass,http_status:Number.isInteger(status)&&status>=100&&status<=599?status:null,
 root_present:!!root,role:role,unknown_nonempty_role:!!rawRole&&role===null,
 view_as_active:root?root.hasAttribute('data-viewas'):null,
 screen:['today','catpick'].includes(rawScreen)?rawScreen:null,
 password_input_present:password,login_form_present:login,login_control_present:!!loginControl,
 login_ui_present:!!(passwordControl&&loginControl),
 password_browser_autofill_observed:autofilled(passwordControl),login_browser_autofill_observed:autofilled(loginControl),
 catpick_try_present:!!document.querySelector('#vdcpTry'),
 readonly_guard_present:!!window.__ap107ReadOnly,blocked_mutation_attempts:window.__ap107ReadOnly?.stats()||null};
"""

API_STATE_JS = r"""
const done=arguments[arguments.length-1];
(async()=>{
 const root=document.querySelector('[data-vd-root]');
 if(location.origin!=='https://cc131013.tw1.ru'||!root||
    root.getAttribute('data-role')!=='owner'||root.hasAttribute('data-viewas')||
    root.getAttribute('data-screen')!=='catpick'||!window.__ap107ReadOnly){
   done({state:'skipped_owner_context_not_confirmed',request_sent:false});return;
 }
 const result={state:'unconfirmed',request_sent:true,method:'GET',
   requested_path:'/api/v7/admin/catpick?action=get',
   raw_response_exported:false,raw_rows_exported:false};
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),12000);
 try{
   const response=await fetch('/api/v7/admin/catpick?action=get',{
     method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',signal:ctrl.signal});
   result.http_status=response.status;
   result.redirected=response.redirected;
   const url=new URL(response.url,location.origin);
   result.expected_response_route=url.origin===location.origin&&
     url.pathname==='/api/v7/admin/catpick'&&url.search==='?action=get';
   result.json_content_type=/^application\/json(?:\s*;|$)/i.test(response.headers.get('content-type')||'');
   if(!result.expected_response_route||!result.json_content_type){
     result.state='unexpected_response_route_or_type';done(result);return;
   }
   if(!response.body){result.state='response_body_unavailable';done(result);return;}
   const reader=response.body.getReader(),decoder=new TextDecoder('utf-8');
   let size=0,text='';
   while(true){const part=await reader.read();if(part.done)break;
     size+=part.value.byteLength;
     if(size>2097152){await reader.cancel();result.state='response_over_limit';done(result);return;}
     text+=decoder.decode(part.value,{stream:true});
   }
   text+=decoder.decode();
   let body;try{body=JSON.parse(text);}catch(_){result.state='response_not_json';done(result);return;}
   const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
   const count=x=>Number.isSafeInteger(x)&&x>=0?x:null;
   // The reviewed baseline vslOk serializes its state directly. No outer
   // ok/data envelope or candidate R3 picker/miss_hidden fields are required.
   const tree=object(body)&&object(body.tree)?body.tree:null;
   result.baseline_shape_confirmed=!!(tree&&
     ['n','leaf','syn','base_syn'].every(k=>count(tree[k])!==null)&&
     typeof tree.v==='string'&&Array.isArray(body.miss)&&body.miss.length<=200&&
     Array.isArray(body.syn)&&body.syn.length<=1000&&
     Array.isArray(body.pop)&&body.pop.length<=12&&Array.isArray(body.pop_now)&&
     typeof body.can_edit==='boolean');
   result.can_edit=object(body)&&body.can_edit===true;
   if(result.baseline_shape_confirmed){
     result.tree={n:count(tree.n),leaf:count(tree.leaf),syn:count(tree.syn),
       base_syn:count(tree.base_syn),version_present:tree.v.length>0};
     result.returned_counts={miss:body.miss.length,syn:body.syn.length,
       configured_pop:body.pop.length,effective_pop:body.pop_now.length};
     result.counts_are_returned_rows_not_database_totals=true;
   }
   result.state=response.status===200&&result.baseline_shape_confirmed&&result.can_edit?
     'baseline_state_confirmed':'baseline_state_not_confirmed';
   done(result);
 }catch(error){result.state=error&&error.name==='AbortError'?'request_timeout':'request_failed';done(result);}
 finally{clearTimeout(timer);}
})().catch(()=>done({state:'summary_failed',raw_response_exported:false}));
"""


def owner_context(context, screen):
    return (context.get('same_origin') is True and context.get('http_status') == 200
            and context.get('root_present') is True and context.get('role') == 'owner'
            and context.get('view_as_active') is False and context.get('screen') == screen
            and context.get('readonly_guard_present') is True)


def classify(pages):
    rows = {row['page_key']: row.get('context', {}) for row in pages}
    ready = all(owner_context(rows.get(key, {}), key) for key in ('today', 'catpick'))
    login_ui = any(context.get('same_origin') is True
                   and context.get('http_status') == 200
                   and context.get('path_class') == 'login'
                   and context.get('login_ui_present') is True for context in rows.values())
    return {'state': 'owner_pages_ready' if ready else 'owner_access_unconfirmed',
            'owner_no_viewas_on_both_pages': ready,
            'ordinary_login_ui_observed': login_ui,
            'login_observation_scope': 'pages reached by two admin navigations only',
            'both_admin_pages_404': all(rows.get(key, {}).get('http_status') == 404
                                        for key in ('today', 'catpick')),
            'cause_of_missing_access': None if ready else 'not_established'}


def main():
    job = os.environ.get('CLOUD_AGENT_JOB_ID', '')
    need(re.fullmatch(r'[0-9a-f]{32}', job) is not None, 'invalid_job_context')
    need(os.environ.get('CLOUD_AGENT_STREAM_ID') == STREAM, 'stream_mismatch')
    need(os.environ.get('CLOUD_AGENT_REPOSITORY') == QUEUE, 'queue_mismatch')
    need(os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'branch_mismatch')
    u = urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', ''))
    need(u.scheme == 'https' and u.netloc == 'cc131013.tw1.ru' and u.path in ('', '/')
         and not u.query and not u.fragment, 'site_mismatch')
    out = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    need(out.is_dir() and not (out / REPORT_NAME).exists()
         and not (out / JOURNAL_NAME).exists(), 'output_invalid_or_existing')
    report = {'schema': 'viksale-ap107-owner-probe/v2', 'job_id': job,
        'stream_id': STREAM, 'status': 'started',
        'started_at': datetime.now(timezone.utc).isoformat(), 'pages': [],
        'site_navigations': 0, 'explicit_api_gets': 0, 'clicks': 0,
        'forms_submitted': False, 'credentials_read_or_submitted': False,
        'cookies_or_storage_read': False, 'profile_file_contents_read': False,
        'process_command_lines_read': False,
        'raw_dom_values_titles_or_api_rows_exported': False,
        'files_api_calls': 0, 'direct_database_calls': 0,
        'automated_business_mutations_requested': False,
        'privacy': 'whitelisted booleans, known route/screen/role labels and aggregate counts only',
        'baseline_api_only': True, 'candidate_r3_fields_required': False,
        'resume': {'automatic_retry': False,
                   'requires_manual_job_terminal_and_browser_closed': True,
                   'recheck_process_guard_before_any_browser_start': True,
                   'restart_fresh_readonly_observation_after_blocker_resolved': True}}
    started = time.monotonic()
    driver = service = None
    original_handle = task_handle = None
    original_handles = []
    sink = Discard()
    with (out / JOURNAL_NAME).open('x', encoding='utf-8', newline='\n') as journal:
        def checkpoint(stage):
            report['last_stage'] = stage
            journal.write(json.dumps({'at': datetime.now(timezone.utc).isoformat(),
                'stage': stage, 'status': report['status'],
                'completed_page_keys': [row['page_key'] for row in report['pages']],
                'site_navigations': report['site_navigations'],
                'explicit_api_gets': report['explicit_api_gets']}, ensure_ascii=False) + '\n')
            journal.flush()
            os.fsync(journal.fileno())

        def time_remaining():
            need(time.monotonic() - started < 240, 'worker_stage_deadline_reached')

        checkpoint('preflight_started')
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            try:
                need(os.name == 'nt', 'windows_runtime_required')
                bundle = Path(sys.executable).resolve().parent.parent / 'browser'
                chrome, chromedriver = bundle / 'chrome' / 'chrome.exe', bundle / 'chromedriver.exe'
                need(chrome.is_file() and chromedriver.is_file(), 'bundled_browser_missing')
                profile_raw = os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR', '')
                downloads_raw = os.environ.get('CLOUD_AGENT_BROWSER_DOWNLOAD_DIR', '')
                profile, downloads = Path(profile_raw), Path(downloads_raw)
                need(bool(profile_raw) and profile.is_absolute() and profile.is_dir()
                     and bool(downloads_raw) and downloads.is_absolute() and downloads.is_dir(),
                     'selected_browser_directories_unavailable')
                report['preflight_process_counts'] = concurrency_metadata(chrome)
                need(not any(report['preflight_process_counts'].values()),
                     'potential_competing_browser_or_driver_do_not_launch')
                checkpoint('process_guard_passed')
                time_remaining()
                from selenium import webdriver
                from selenium.webdriver.chrome.options import Options
                from selenium.webdriver.chrome.service import Service
                from selenium.webdriver.support.ui import WebDriverWait
                options = Options()
                options.binary_location = str(chrome)
                for argument in ('--user-data-dir=' + str(profile), '--restore-last-session',
                                 '--no-first-run', '--no-default-browser-check', '--window-size=1440,1100'):
                    options.add_argument(argument)
                options.add_experimental_option('prefs', {
                    'download.default_directory': str(downloads), 'download.prompt_for_download': True})
                service = Service(str(chromedriver), log_output=os.devnull)
                driver = webdriver.Chrome(service=service, options=options)
                driver.set_page_load_timeout(35)
                driver.set_script_timeout(18)
                original_handles = list(driver.window_handles)
                original_handle = driver.current_window_handle
                driver.switch_to.new_window('tab')
                task_handle = driver.current_window_handle
                driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': GUARD_JS})
                checkpoint('isolated_task_tab_created')
                for key, path in (('today', '/admin2/'), ('catpick', '/admin2/?s=catpick')):
                    time_remaining()
                    row = {'page_key': key, 'requested_path': path}
                    report['pages'].append(row)
                    try:
                        report['site_navigations'] += 1
                        driver.get(SITE + path)
                        WebDriverWait(driver, 8).until(
                            lambda current: current.execute_script('return document.readyState') == 'complete')
                    except Exception as exc:
                        row['navigation_error'] = error_info(exc)
                    try:
                        row['context'] = driver.execute_script(CONTEXT_JS)
                    except Exception as exc:
                        row['context_error'] = error_info(exc)
                    checkpoint('observed_' + key)
                    current = row.get('context', {})
                    if current.get('same_origin') is not True or current.get('title_class') == 'privacy_error':
                        report['navigation_stopped'] = 'unexpected_origin_or_browser_interstitial'
                        break
                report['access'] = classify(report['pages'])
                if report['access']['owner_no_viewas_on_both_pages']:
                    time_remaining()
                    report['explicit_api_gets'] = None
                    report['api'] = driver.execute_async_script(API_STATE_JS)
                    report['explicit_api_gets'] = int(report['api'].get('request_sent') is True)
                    report['post_api_context'] = driver.execute_script(CONTEXT_JS)
                    report['api_owner_context_preserved'] = owner_context(report['post_api_context'], 'catpick')
                    report['owner_and_api_ready'] = bool(
                        report['api'].get('state') == 'baseline_state_confirmed'
                        and report['api_owner_context_preserved'])
                    report['access']['state'] = ('owner_and_api_ready' if report['owner_and_api_ready']
                                                else 'owner_pages_ready_api_unconfirmed')
                    checkpoint('baseline_api_observed')
                else:
                    report['api'] = {'state': 'skipped_owner_context_not_confirmed', 'request_sent': False}
                    report['owner_and_api_ready'] = False
                report['status'] = ('observed' if len(report['pages']) == 2
                                    and all('context' in row for row in report['pages']) else 'incomplete')
            except Exception as exc:
                report['status'] = ('blocked_browser_busy' if isinstance(exc, CheckError)
                                    and str(exc) == 'potential_competing_browser_or_driver_do_not_launch'
                                    else 'incomplete')
                report['error'] = error_info(exc)
                report['owner_and_api_ready'] = False
            finally:
                cleanup = {'task_tab_closed': driver is None,
                           'original_tabs_preserved': driver is None, 'browser_closed': driver is None}
                if driver is not None:
                    try:
                        if task_handle and task_handle in driver.window_handles:
                            driver.switch_to.window(task_handle)
                            driver.close()
                        cleanup['task_tab_closed'] = not task_handle or task_handle not in driver.window_handles
                        if original_handle in driver.window_handles:
                            driver.switch_to.window(original_handle)
                            cleanup['original_tabs_preserved'] = all(
                                handle in driver.window_handles for handle in original_handles)
                    except Exception as exc:
                        cleanup['tabs_error'] = error_info(exc)
                    try:
                        driver.quit()
                        cleanup['browser_closed'] = True
                    except Exception as exc:
                        cleanup['browser_error'] = error_info(exc)
                elif service is not None:
                    try:
                        service.stop()
                        cleanup['browser_closed'] = True
                    except Exception as exc:
                        cleanup['service_error'] = error_info(exc)
                report['cleanup'] = cleanup
                checkpoint('cleanup_finished')
    report['suppressed_output_characters'] = sink.count
    report['finished_at'] = datetime.now(timezone.utc).isoformat()
    report['elapsed_seconds'] = round(time.monotonic() - started, 3)
    report['limitations'] = [
        'Only the two admin routes are navigated; a login UI is detected semantically if reached.',
        'GET requests and restored tabs may cause ordinary cache/rate-counter/page activity.',
        'The task-tab guard blocks known non-GET browser APIs; it is not general network isolation.',
        'Journal and report are normal output artifacts, not a documented live-progress channel.',
        'Fresh owner/API observations confirm access only, not candidate acceptance or permission drift after this job.',
    ]
    if report['status'] == 'observed' and not all(report['cleanup'].get(key) is True
            for key in ('task_tab_closed', 'original_tabs_preserved', 'browser_closed')):
        report['status'] = 'observed_cleanup_incomplete'
        report['owner_and_api_ready'] = False
    with (out / REPORT_NAME).open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    print(json.dumps({'status': report['status'], 'report': REPORT_NAME,
                      'owner_and_api_ready': report.get('owner_and_api_ready', False)}))
    return 0 if report['status'] == 'observed' else 2


if __name__ == '__main__':
    raise SystemExit(main())

