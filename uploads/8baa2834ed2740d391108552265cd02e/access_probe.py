"""Read-only AP107 owner access observation in the selected Cloud Agent profile.
Exactly three ordinary GET navigations. No credentials, forms, site writes,
DB calls, cookie/storage reads, raw DOM export, or access-control changes.
"""
import contextlib
import ctypes
import io
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
QUEUE = 'Garik1974/chatgpt-cloud-agent'
REPORT_NAME = 'ap107_access_probe.json'

class CheckError(RuntimeError): pass

def need(condition, code):
    if not condition: raise CheckError(code)

def error_info(exc):
    return {'code':str(exc)} if isinstance(exc,CheckError) else {'code':'external_error','exception_type':type(exc).__name__}

class Discard(io.TextIOBase):
    def __init__(self): self.count=0
    def write(self,value): self.count+=len(value);return len(value)
    def flush(self): pass

def ensure_no_driver():
    from ctypes import wintypes
    need(os.name=='nt','windows_runtime_required')
    class Entry(ctypes.Structure):
        _fields_ = [('dwSize',wintypes.DWORD),('cntUsage',wintypes.DWORD),('th32ProcessID',wintypes.DWORD),
            ('th32DefaultHeapID',ctypes.c_size_t),('th32ModuleID',wintypes.DWORD),('cntThreads',wintypes.DWORD),
            ('th32ParentProcessID',wintypes.DWORD),('pcPriClassBase',wintypes.LONG),('dwFlags',wintypes.DWORD),
            ('szExeFile',wintypes.WCHAR*260)]
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes=[wintypes.DWORD,wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    for name in ('Process32FirstW','Process32NextW'):
        getattr(kernel,name).argtypes=[wintypes.HANDLE,ctypes.POINTER(Entry)]
        getattr(kernel,name).restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=[wintypes.HANDLE];kernel.CloseHandle.restype=wintypes.BOOL
    snapshot = kernel.CreateToolhelp32Snapshot(2,0)
    need(snapshot!=ctypes.c_void_p(-1).value,'process_inventory_unavailable')
    count = 0
    try:
        entry=Entry();entry.dwSize=ctypes.sizeof(entry)
        need(kernel.Process32FirstW(snapshot,ctypes.byref(entry)),'process_inventory_unavailable')
        while True:
            count += entry.szExeFile.lower()=='chromedriver.exe'
            ctypes.set_last_error(0)
            if not kernel.Process32NextW(snapshot,ctypes.byref(entry)):
                need(ctypes.get_last_error()==18,'process_inventory_incomplete');break
    finally: kernel.CloseHandle(snapshot)
    need(count==0,'existing_chromedriver_do_not_start_parallel')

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
 view_as_active:root?!!String(root.getAttribute('data-viewas')||'').trim():null,
 screen:['today','catpick'].includes(rawScreen)?rawScreen:null,
 password_input_present:password,login_form_present:login,login_control_present:!!loginControl,
 password_browser_autofill_observed:autofilled(passwordControl),login_browser_autofill_observed:autofilled(loginControl),
 catpick_try_present:!!document.querySelector('#vdcpTry'),
 readonly_guard_present:!!window.__ap107ReadOnly,blocked_mutation_attempts:window.__ap107ReadOnly?.stats()||null};
"""

def classify(pages):
    lookup={p['page_key']:p.get('context',{}) for p in pages}
    today=lookup.get('today',{});catpick=lookup.get('catpick',{});login=lookup.get('login',{})
    def owner(c,screen):
        return c.get('same_origin') is True and c.get('http_status')==200 and c.get('root_present') is True and c.get('role')=='owner' and c.get('view_as_active') is False and c.get('screen')==screen
    ready=owner(today,'today') and owner(catpick,'catpick')
    both404=today.get('http_status')==404 and catpick.get('http_status')==404
    login_available=login.get('same_origin') is True and login.get('login_form_present') is True and login.get('password_input_present') is True
    state='owner_ready' if ready else 'login_form_available_admin404' if login_available and both404 else 'owner_not_confirmed_login_available' if login_available else 'admin404_without_login_form' if both404 else 'owner_not_confirmed'
    return {'state':state,'owner_no_viewas_on_both_pages':ready,'ordinary_login_form_available':login_available,
            'both_admin_pages_404':both404,'cause_of_missing_access':'not_established' if not ready else None}

def main():
    job=os.environ.get('CLOUD_AGENT_JOB_ID','')
    need(re.fullmatch(r'[0-9a-f]{32}',job) is not None,'invalid_job_context')
    need(os.environ.get('CLOUD_AGENT_STREAM_ID')==STREAM,'stream_mismatch')
    need(os.environ.get('CLOUD_AGENT_REPOSITORY')==QUEUE,'queue_mismatch')
    need(os.environ.get('CLOUD_AGENT_BRANCH')=='main','branch_mismatch')
    u=urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL',''))
    need(u.scheme=='https' and u.netloc=='cc131013.tw1.ru' and u.path in ('','/') and not u.query and not u.fragment,'site_mismatch')
    out=Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    need(out.is_dir() and not (out/REPORT_NAME).exists(),'output_invalid_or_existing')
    report={'schema':'viksale-ap107-access-probe/v1','job_id':job,'stream_id':STREAM,'status':'started',
        'started_at':datetime.now(timezone.utc).isoformat(),'pages':[],'site_navigations':0,'clicks':0,
        'forms_submitted':False,'credentials_read_or_submitted':False,'cookies_or_storage_read':False,
        'raw_dom_values_or_titles_exported':False,'files_api_calls':0,'database_calls':0,'site_writes':False,
        'privacy':'whitelisted access metadata only; existing tabs and their URLs are not read'}
    driver=service=None;original_handle=task_handle=None;original_handles=[];sink=Discard()
    with contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
        try:
            ensure_no_driver()
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            from selenium.webdriver.support.ui import WebDriverWait
            bundle=Path(sys.executable).resolve().parent.parent/'browser'
            chrome,chromedriver=bundle/'chrome'/'chrome.exe',bundle/'chromedriver.exe'
            need(chrome.is_file() and chromedriver.is_file(),'bundled_browser_missing')
            raw_profile=os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR','')
            raw_downloads=os.environ.get('CLOUD_AGENT_BROWSER_DOWNLOAD_DIR','')
            profile,downloads=Path(raw_profile),Path(raw_downloads)
            need(bool(raw_profile) and profile.is_absolute() and profile.is_dir() and bool(raw_downloads) and downloads.is_absolute() and downloads.is_dir(),'selected_browser_directories_unavailable')
            options=Options();options.binary_location=str(chrome)
            for arg in ('--user-data-dir='+str(profile),'--restore-last-session','--no-first-run','--no-default-browser-check','--window-size=1440,1100'):options.add_argument(arg)
            options.add_experimental_option('prefs',{'download.default_directory':str(downloads),'download.prompt_for_download':True})
            options.set_capability('goog:loggingPrefs',{'browser':'ALL'})
            service=Service(str(chromedriver),log_output=os.devnull)
            driver=webdriver.Chrome(service=service,options=options)
            driver.set_page_load_timeout(40);driver.set_script_timeout(10)
            original_handles=list(driver.window_handles);original_handle=driver.current_window_handle
            driver.switch_to.new_window('tab');task_handle=driver.current_window_handle
            driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument',{'source':GUARD_JS})
            for key,path in (('login','/admin2/login.php'),('today','/admin2/'),('catpick','/admin2/?s=catpick')):
                row={'page_key':key,'requested_path':path};report['pages'].append(row)
                try:
                    report['site_navigations']+=1
                    driver.get(SITE+path)
                    WebDriverWait(driver,10).until(lambda d:d.execute_script('return document.readyState')=='complete')
                except Exception as exc:row['navigation_error']=error_info(exc)
                try:row['context']=driver.execute_script(CONTEXT_JS)
                except Exception as exc:row['context_error']=error_info(exc)
                try:
                    entries=driver.get_log('browser')
                    row['console']={'entries':len(entries),'javascript_severe':sum(x.get('level')=='SEVERE' and x.get('source')=='javascript' for x in entries),
                        'other_severe':sum(x.get('level')=='SEVERE' and x.get('source')!='javascript' for x in entries),'raw_messages_exported':False}
                except Exception as exc:row['console_error']=error_info(exc)
                c=row.get('context',{})
                # Do not interact with or investigate any off-site redirect or
                # browser security interstitial. The next action is cleanup.
                if c.get('same_origin') is not True or c.get('title_class')=='privacy_error':
                    report['navigation_stopped']='unexpected_origin_or_browser_interstitial';break
            report['access']=classify(report['pages'])
            report['status']='observed' if len(report['pages'])==3 and all('context' in p for p in report['pages']) else 'incomplete'
        except Exception as exc:report.update(status='incomplete',error=error_info(exc))
        finally:
            cleanup={'task_tab_closed':driver is None,'original_tab_preserved':driver is None,'browser_closed':driver is None}
            if driver is not None:
                try:
                    if task_handle and task_handle in driver.window_handles:
                        driver.switch_to.window(task_handle);driver.close()
                    cleanup['task_tab_closed']=not task_handle or task_handle not in driver.window_handles
                    if original_handle in driver.window_handles:
                        driver.switch_to.window(original_handle)
                        cleanup['original_tab_preserved']=all(h in driver.window_handles for h in original_handles)
                except Exception as exc:cleanup['tabs_error']=error_info(exc)
                try:driver.quit();cleanup['browser_closed']=True
                except Exception as exc:cleanup['browser_error']=error_info(exc)
            elif service is not None:
                try:service.stop();cleanup['browser_closed']=True
                except Exception as exc:cleanup['service_error']=error_info(exc)
            report['cleanup']=cleanup
    report['suppressed_output_characters']=sink.count
    report['finished_at']=datetime.now(timezone.utc).isoformat()
    if report['status']=='observed' and not all(report['cleanup'].get(k) is True for k in ('task_tab_closed','original_tab_preserved','browser_closed')):report['status']='observed_cleanup_incomplete'
    with (out/REPORT_NAME).open('x',encoding='utf-8',newline='\n') as file:
        json.dump(report,file,ensure_ascii=False,indent=2);file.write('\n')
    print(json.dumps({'status':report['status'],'report':REPORT_NAME,'access':report.get('access',{}).get('state')},ensure_ascii=False))
    return 0 if report['status']=='observed' else 2

if __name__=='__main__':raise SystemExit(main())
