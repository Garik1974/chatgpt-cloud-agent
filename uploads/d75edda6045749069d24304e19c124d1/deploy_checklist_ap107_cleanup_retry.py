"""One-file checklist publication with native browser fixtures and protected SDK rollback.
No DB, credentials, login, admin routes, or user-note exports. Only the reviewed
candidate and backup adapter are accepted; AP107 is added without resetting earlier choices.
"""
import contextlib
import ctypes
import hashlib
import importlib.util
import json
import os
import re
import sys
import tempfile
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

JOB = 'd75edda6045749069d24304e19c124d1'
STREAM = 'stream_224b355297'
SITE = 'https://cc131013.tw1.ru'
REMOTE = 'admin-checklist.html'
BEFORE = {'size_bytes': 378556, 'sha256': '9cb01eace9e5cd4f3c41bf40a0385dd26d998cc645a89918ee544eb8ee5928d7'}
AFTER = {'size_bytes': 378835, 'sha256': '8c575c183ddfd8d2ed2bad8d307b29c12cce04c897f772c4e3073dad87445c85'}
HELPER = {'size_bytes':13141,'sha256':'6f8b579814f1eb81368b2d573d6442e2fc170b23fb6a93bd3bd71e2eeb02acc4'}
COMPLETED = ('today','shop_home','audit','proposal','catpick')
KEY = 'viksale-admin-checklist-v1'
MARKER = 'viksale-admin-checklist-published-revision'
REVISION = '2026-11-26.completed5.v1'
REPORT = {'schema':'viksale-checklist-deployment/v1','job_id':JOB,'stream_id':STREAM,
    'status':'started','stage':'context','site_file':REMOTE,'completed_keys':list(COMPLETED),
    'before':BEFORE,'expected_after':AFTER,'database_access':False,'login_attempted':False,
    'admin_routes_requested':False,'raw_user_notes_exported':False,'site_writes':False,
    'attempts':[],'fixtures':[],'browser_launch_attempted':False,'rollback':[]}
IN = OUT = private = api = helper = driver = service = server = temporary = None
work_handle = original_handle = None
original_handles = []
live_before = live_last = None
write_started = False
read_index = 0

class CheckError(RuntimeError): pass

def require(condition, code):
    if not condition: raise CheckError(code)

def stamp(): return datetime.now(timezone.utc).isoformat()

def pin(path):
    data = Path(path).read_bytes()
    return {'size_bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}

def pins(row): return {key:row[key] for key in ('size_bytes','sha256')}

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()

def checkpoint(stage=None):
    if stage is not None: REPORT['stage'] = stage
    REPORT['updated_at'] = stamp()
    # Atomic replacement of this job-owned journal, never a user-owned file.
    pending = OUT/'checklist_deployment_report.pending.json'
    with pending.open('w',encoding='utf-8',newline='\n') as stream:
        json.dump(REPORT,stream,ensure_ascii=False,indent=2)
        stream.write('\n');stream.flush();os.fsync(stream.fileno())
    os.replace(pending,OUT/'checklist_deployment_report.json')

class Discard:
    def __init__(self): self.count = 0
    def write(self,value): self.count += len(value);return len(value)
    def flush(self): pass

def sdk_call(function,*args,**kwargs):
    sink = Discard()
    try:
        with contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
            return function(*args,**kwargs)
    finally:
        REPORT['suppressed_sdk_output_characters'] = REPORT.get('suppressed_sdk_output_characters',0)+sink.count

def read_server():
    global read_index
    read_index += 1
    destination = private/('server-%02d.html'%read_index)
    sdk_call(api.read_to_file,REMOTE,str(destination))
    return pin(destination)

def ensure_no_driver():
    from ctypes import wintypes
    require(os.name=='nt','windows_runtime_required')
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
    require(snapshot!=ctypes.c_void_p(-1).value,'process_inventory_unavailable')
    count = 0
    try:
        entry=Entry();entry.dwSize=ctypes.sizeof(entry)
        require(kernel.Process32FirstW(snapshot,ctypes.byref(entry)),'process_inventory_unavailable')
        while True:
            count += entry.szExeFile.lower()=='chromedriver.exe'
            ctypes.set_last_error(0)
            if not kernel.Process32NextW(snapshot,ctypes.byref(entry)):
                require(ctypes.get_last_error()==18,'process_inventory_incomplete');break
    finally: kernel.CloseHandle(snapshot)
    require(count==0,'existing_chromedriver_do_not_start_parallel')

def start_browser():
    global driver, service, original_handles, original_handle, work_handle, By, Wait, EC
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait as Wait
    from selenium.webdriver.support import expected_conditions as EC
    ensure_no_driver()
    root=Path(sys.executable).resolve().parent.parent/'browser'
    chrome,chromedriver=root/'chrome'/'chrome.exe',root/'chromedriver.exe'
    profile=os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR','')
    require(chrome.is_file() and chromedriver.is_file(),'bundled_browser_unavailable')
    require(bool(profile) and Path(profile).is_absolute() and Path(profile).is_dir(),'selected_profile_unavailable')
    options=Options();options.binary_location=str(chrome)
    for argument in ('--user-data-dir='+profile,'--restore-last-session','--no-first-run','--no-default-browser-check','--window-size=1440,1100'):
        options.add_argument(argument)
    options.set_capability('goog:loggingPrefs',{'browser':'ALL'})
    service=Service(str(chromedriver),log_output=os.devnull)
    REPORT['browser_launch_attempted']=True;checkpoint('browser_launch')
    driver=webdriver.Chrome(service=service,options=options)
    driver.set_page_load_timeout(45);driver.set_script_timeout(25)
    original_handles=list(driver.window_handles);original_handle=driver.current_window_handle
    driver.switch_to.new_window('tab');work_handle=driver.current_window_handle
    # This task tab must never submit a form or a mutation request. Source reads
    # below are GET-only, and all UI changes are localStorage on the checklist.
    driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument',{'source':r"""
      window.__checklistGuard={blocked:0,events:[]};
      const record=(kind,target)=>{
        const prior=Error.stackTraceLimit;let stack='';
        try {Error.stackTraceLimit=80;stack=String(new Error().stack||'');} finally {Error.stackTraceLimit=prior;}
        const lines=stack.trim().split('\n').slice(1),frames=[],unknownLabels=[];let unknown=0;
        for(const line of lines){
          const matches=Array.from(line.matchAll(/https?:\/\/[^\s)]+/g));
          if(matches.length!==1){
            if(!(matches.length===0&&(line.includes('checklist-readonly-guard.js:')||/^\s*at Array\.forEach \(<anonymous>\)$/.test(line)))){unknown++;unknownLabels.push(line.replace(/\([^)]*\)/g,'(location)').slice(0,100));}
            continue;
          }
          try {const u=new URL(matches[0][0].replace(/:\d+(?::\d+)?$/,''));frames.push({host:u.hostname,file:u.pathname.split('/').pop(),scheme:u.protocol});}
          catch (_){unknown++;}
        }
        let destination=null;
        try {destination=new URL(typeof target==='string'?target:(target&&target.url)||'',location.href);}catch(_){}
        const complete=lines.length>0&&lines.length<80&&unknown===0;
        const allowedScheme=p=>p==='https:'||(p==='http:'&&location.hostname==='127.0.0.1'&&location.protocol==='http:');
        const known=['beacon','fetch','xhr'].includes(kind)&&destination&&allowedScheme(destination.protocol)&&destination.hostname==='gc.kis.v2.scr.kaspersky-labs.com'
          &&complete&&frames.length>0&&frames.every(f=>allowedScheme(f.scheme)&&f.host==='gc.kis.v2.scr.kaspersky-labs.com'&&f.file==='main.js');
        const g=window.__checklistGuard;g.blocked++;
        if(g.events.length<30)g.events.push({kind,known_security_script:Boolean(known),destination_origin:destination?destination.origin:'unparsed',
          stack_hosts:[...new Set(frames.map(f=>f.host))],stack_files:[...new Set(frames.map(f=>f.file))],stack_complete:complete,unknown_frames:unknown,unknown_labels:unknownLabels});
      };
      const reject=(kind,target)=>{record(kind,target);throw new Error('checklist_read_only_network');};
      const f=window.fetch;
      window.fetch=function(input,options){const method=(options&&options.method)||(input&&input.method)||'GET';
        if(!['GET','HEAD'].includes(String(method).toUpperCase())){record('fetch',input);return Promise.reject(new Error('checklist_read_only_network'));}
        return f.apply(this,arguments);};
      const xo=XMLHttpRequest.prototype.open;
      XMLHttpRequest.prototype.open=function(method){if(!['GET','HEAD'].includes(String(method).toUpperCase()))reject('xhr',arguments[1]);return xo.apply(this,arguments);};
      navigator.sendBeacon=target=>{record('beacon',target);return false;};
      HTMLFormElement.prototype.submit=()=>reject('form_submit');HTMLFormElement.prototype.requestSubmit=()=>reject('form_request_submit');
      document.addEventListener('submit',event=>{event.preventDefault();record('submit_event');},true);
      //# sourceURL=checklist-readonly-guard.js
    """})

def navigate(url):
    require(url.startswith(loopback+'/') or url.startswith(SITE+'/'+REMOTE+'?'),'navigation_outside_public_checklist')
    driver.get(url)
    Wait(driver,15).until(lambda d:d.execute_script('return document.readyState')=='complete')
    require(driver.execute_script('return location.origin+location.pathname') in (loopback+'/blank.html',loopback+'/'+REMOTE,SITE+'/'+REMOTE),
            'unexpected_redirect')

def snapshot():
    value=driver.execute_script("""
      const result={items:{},raw:localStorage.getItem(arguments[0]),marker:localStorage.getItem(arguments[1]),
        warning:document.querySelector('#storage-status')?.classList.contains('is-warning')===true,
        blocked:window.__checklistGuard?.blocked||0,guard_events:window.__checklistGuard?.events||[]};
      for(const item of document.querySelectorAll('.checklist-item[data-key]'))result.items[item.dataset.key]={
        checked:item.querySelector('[data-check]').checked,note:item.querySelector('[data-note]').value};
      return result;
    """,KEY,MARKER)
    require(type(value) is dict and len(value['items'])==126 and all(k in value['items'] for k in COMPLETED+('catpick',)),
            'checklist_dom_incomplete')
    if value['blocked']:
        events=value['guard_events']
        REPORT.setdefault('blocked_network_observations',[]).append({'blocked':value['blocked'],'events':events})
        require(len(events)==value['blocked'] and all(event.get('known_security_script') is True for event in events),
                'unknown_browser_mutation_request_blocked')
    return value

def validate_storage(value):
    raw=value['raw']
    if raw is None: return None
    require(type(raw) is str and len(raw.encode('utf-16-le'))//2<=2*1024*1024,'existing_storage_invalid')
    try: payload=json.loads(raw)
    except (ValueError,TypeError): raise CheckError('existing_storage_invalid') from None
    require(type(payload) is dict and set(payload)=={'schema','version','site','savedAt','items'},'existing_storage_invalid')
    require(payload['schema']=='viksale-admin-checklist' and type(payload['version']) is int and payload['version']==1 and payload['site']==SITE,
            'existing_storage_invalid')
    require(type(payload['savedAt']) is str and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z',payload['savedAt']) is not None,
            'existing_storage_invalid')
    try: datetime.fromisoformat(payload['savedAt'].replace('Z','+00:00'))
    except ValueError: raise CheckError('existing_storage_invalid') from None
    items=payload['items']
    require(type(items) is dict and set(items)==set(value['items']),'existing_storage_invalid')
    require(all(type(v) is dict and set(v)=={'checked','note'} and type(v['checked']) is bool and type(v['note']) is str
                and len(v['note'].encode('utf-16-le'))//2<=4000 for v in items.values()),'existing_storage_invalid')
    return items

def assert_persisted(value):
    items=validate_storage(value)
    require(items==value['items'] and value['marker']==REVISION,'dom_storage_not_persisted')

def summary(value):
    items=value['items']
    notes={key:item['note'] for key,item in items.items()}
    others={key:item['checked'] for key,item in items.items() if key not in COMPLETED}
    return {'item_count':len(items),'checked_count':sum(item['checked'] for item in items.values()),
        'completed_checked_count':sum(items[key]['checked'] for key in COMPLETED),
        'note_count':sum(bool(note) for note in notes.values()),'notes_sha256':digest(notes),
        'other_checks_sha256':digest(others),'catpick_checked':items['catpick']['checked'],
        'storage_present':value['raw'] is not None,'revision_current':value['marker']==REVISION}

def native_click(element):
    # Smooth document scrolling can move a target between WebDriver's scroll
    # and pointer action. Center the real control and wait for its hit target.
    driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'center',behavior:'instant'});",element)
    Wait(driver,5).until(lambda d:d.execute_script("""
      const e=arguments[0],r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
      const hit=document.elementFromPoint(x,y);
      return r.width>0&&r.height>0&&x>=0&&y>=0&&x<innerWidth&&y<innerHeight&&(hit===e||e.contains(hit));
    """,element))
    element.click()

def native_checkbox(key):
    element=driver.find_element(By.ID,'check-'+key)
    group=element.find_element(By.XPATH,'ancestor::details[1]')
    if not group.get_property('open'):
        native_click(group.find_element(By.CSS_SELECTOR,'summary'))
        Wait(driver,5).until(lambda d:group.get_property('open') is True)
    native_click(element.find_element(By.XPATH,'ancestor::label[1]'))

def fixtures(candidate):
    global server, loopback
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            path=self.path.split('?',1)[0]
            if path=='/'+REMOTE: body=candidate
            elif path=='/blank.html': body=b'<!doctype html><meta charset="utf-8"><title>Checklist fixture</title>'
            else: self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    loopback='http://127.0.0.1:'+str(server.server_address[1])
    threading.Thread(target=server.serve_forever,daemon=True).start()
    def seed(raw=None,marker=None):
        navigate(loopback+'/blank.html')
        driver.execute_script("for(const [key,value] of [[arguments[0],arguments[2]],[arguments[1],arguments[3]]]){if(value===null)localStorage.removeItem(key);else localStorage.setItem(key,value);}",KEY,MARKER,raw,marker)
        navigate(loopback+'/'+REMOTE)
    seed();fresh=snapshot();assert_persisted(fresh)
    require({key for key,item in fresh['items'].items() if item['checked']}==set(COMPLETED)
        and all(item['note']=='' for item in fresh['items'].values()),'fixture_fresh_five_failed')
    REPORT['fixtures'].append({'name':'fresh_five_marks_persisted','passed':True})
    others=sorted(set(fresh['items'])-set(COMPLETED)-{'catpick'})
    state={key:{'checked':False,'note':''} for key in fresh['items']}
    state[others[0]]={'checked':True,'note':'Тестовая заметка 🧪\nЁжик — «сохранить» <&>'}
    state['today']['note']='Заметка завершённой страницы — не стирать.'
    payload={'schema':'viksale-admin-checklist','version':1,'site':SITE,'savedAt':'2026-11-26T00:00:00.000Z','items':state}
    seed(json.dumps(payload,ensure_ascii=False));merged=snapshot();assert_persisted(merged)
    expected={key:dict(item) for key,item in state.items()}
    for key in COMPLETED: expected[key]['checked']=True
    require(merged['items']==expected,'fixture_existing_state_merge_failed')
    REPORT['fixtures'].append({'name':'existing_false_five_other_true_unicode_notes_preserved','passed':True})
    native_checkbox('today');driver.refresh();manual=snapshot();assert_persisted(manual)
    expected['today']['checked']=False
    require(manual['items']==expected,'fixture_manual_uncheck_reload_failed')
    REPORT['fixtures'].append({'name':'manual_uncheck_survives_reload','passed':True})
    # Simulate a valid previous publication after the user changed earlier marks.
    previous={key:dict(item) for key,item in expected.items()}
    previous['catpick']['checked']=False
    previous['proposal']['checked']=False
    payload['items']=previous
    seed(json.dumps(payload,ensure_ascii=False),'2026-11-26.completed4.v1')
    migrated=snapshot();assert_persisted(migrated)
    expected={key:dict(item) for key,item in previous.items()}
    expected['catpick']['checked']=True
    require(migrated['items']==expected,'fixture_previous_revision_delta_failed')
    REPORT['fixtures'].append({'name':'previous_revision_only_catpick_added_manual_choices_and_notes_preserved','passed':True})
    native_checkbox('catpick');driver.refresh();manual_catpick=snapshot();assert_persisted(manual_catpick)
    expected['catpick']['checked']=False
    require(manual_catpick['items']==expected,'fixture_catpick_manual_uncheck_reload_failed')
    REPORT['fixtures'].append({'name':'catpick_manual_uncheck_survives_reload','passed':True})
    native_click(driver.find_element(By.ID,'reset-progress'));Wait(driver,5).until(EC.alert_is_present()).accept()
    driver.refresh();reset=snapshot()
    require(all(not item['checked'] and item['note']=='' for item in reset['items'].values()) and reset['marker']==REVISION,
            'fixture_reset_reload_failed')
    imported={key:{'checked':False,'note':''} for key in state}
    imported[others[1]]={'checked':True,'note':'Импортная заметка ✓'}
    payload['items']=imported
    synthetic=private/'synthetic-checklist-import.json';synthetic.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    driver.find_element(By.ID,'import-file').send_keys(str(synthetic))
    Wait(driver,10).until(lambda d:snapshot()['items']==imported)
    driver.refresh();after_import=snapshot();assert_persisted(after_import)
    require(after_import['items']==imported,'fixture_import_reload_failed')
    REPORT['fixtures'].append({'name':'explicit_reset_and_import_survive_reload','passed':True})
    seed(None,'2026-11-26.completed4.v1');previous_reset=snapshot();assert_persisted(previous_reset)
    require({key for key,item in previous_reset['items'].items() if item['checked']}=={'catpick'}
        and all(item['note']=='' for item in previous_reset['items'].values()),'fixture_previous_reset_delta_failed')
    REPORT['fixtures'].append({'name':'previous_revision_explicit_reset_adds_only_catpick','passed':True})
    corrupt='{"synthetic_corrupt":"НЕ УДАЛЯТЬ",'
    seed(corrupt);bad=snapshot();driver.refresh();bad_again=snapshot()
    require(bad['raw']==bad_again['raw']==corrupt and bad['warning'] and bad_again['warning'] and bad['marker'] is None and bad_again['marker'] is None,
            'fixture_corrupt_raw_not_preserved')
    REPORT['fixtures'].append({'name':'corrupted_storage_raw_preserved','passed':True})
    navigate(loopback+'/blank.html')
    driver.execute_script('localStorage.removeItem(arguments[0]);localStorage.removeItem(arguments[1]);',KEY,MARKER)
    REPORT['fixture_candidate_pin']=AFTER;checkpoint('fixtures_passed')

def served_pin():
    # Additional public HTTP read; the page CSP forbids in-page fetch. No
    # cookies, credentials, redirects, or browser security overrides are used.
    import requests
    from urllib.parse import urlsplit
    REPORT['public_source_reads']=REPORT.get('public_source_reads',0)+1
    url=SITE+'/'+REMOTE+'?checklist_source='+JOB+'-'+str(REPORT['public_source_reads'])
    with requests.Session() as session:
        session.trust_env=False
        with session.get(url,allow_redirects=False,timeout=(10,30),headers={'Cache-Control':'no-cache'}) as response:
            parsed=urlsplit(response.url)
            require(response.status_code==200 and parsed.scheme=='https' and parsed.netloc=='cc131013.tw1.ru'
                and parsed.path=='/'+REMOTE,'public_source_unavailable')
            body=response.content
            return {'size_bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}


def apply_candidate():
    global write_started
    before=read_server();require(before==BEFORE,'source_changed_before_write')
    prior=helper.normalize_backup_inventory(sdk_call(api.site_file_backups,limit=100))
    helper.register_backup_attempt(REMOTE,before)
    attempt={'path':REMOTE,'before':before,'expected_after':AFTER,'write_attempted':True,'verified':False}
    REPORT['attempts'].append(attempt);REPORT['site_writes']=True;write_started=True
    checkpoint('protected_existing_write');raw=None
    try:
        raw=sdk_call(api.write_file,REMOTE,str(IN/'candidate.html'),overwrite=True)
        receipt=helper.resolve_write_backup(raw,prior,[],REMOTE)
        attempt['backup']=helper.backup_record_safe(receipt)
        attempt['backup_guard_match']=receipt.get('guard_match') is True
        checkpoint('verified_backup_receipt_recorded')
        require(pins(attempt['backup'])==before and attempt['backup_guard_match'],'source_changed_at_native_backup')
        attempt['readback']=read_server();require(attempt['readback']==AFTER,'protected_write_readback_mismatch')
        attempt['verified']=True;checkpoint('protected_write_verified')
    except Exception:
        if 'backup' not in attempt:
            try:
                later=helper.normalize_backup_inventory(sdk_call(api.site_file_backups,limit=100))
                receipt=helper.resolve_write_backup(raw,prior,later,REMOTE)
                attempt['backup']=helper.backup_record_safe(receipt)
                attempt['backup_guard_match']=receipt.get('guard_match') is True
            except Exception as exc: attempt['backup_lookup_error_type']=type(exc).__name__
        checkpoint('protected_write_failed');raise

def rollback_file():
    attempt=REPORT['attempts'][0];row={'path':REMOTE}
    try:
        current=read_server()
        if current==BEFORE: row['status']='already_original'
        elif current!=AFTER: row['status']='blocked_unexpected_current_content'
        elif 'backup' not in attempt: row['status']='blocked_verified_backup_missing'
        else:
            receipt=attempt['backup'];verified=helper._verify_local_backup(receipt)
            require(verified['remote_path']==REMOTE and pins(verified)==pins(receipt),'rollback_backup_changed')
            sdk_call(api.restore_site_file_backup,receipt['backup_path'])
            row['readback']=read_server();require(row['readback']==pins(receipt),'rollback_readback_mismatch')
            row['status']='restored_original' if row['readback']==BEFORE else 'restored_captured_concurrent_version'
    except Exception as exc: row.update(status='failed',error_type=type(exc).__name__)
    REPORT['rollback'].append(row);checkpoint('rollback_file')

def rollback_storage():
    # Compare and restore only the two task keys, retaining any concurrent edits.
    if live_before is None or live_last is None or driver is None: return
    try:
        require(driver.execute_script('return location.origin')==SITE,'storage_rollback_wrong_origin')
        restored=driver.execute_script("""
          const [key,marker,lastRaw,lastMarker,oldRaw,oldMarker]=arguments;
          if(localStorage.getItem(key)!==lastRaw||localStorage.getItem(marker)!==lastMarker)return false;
          for(const [k,v] of [[key,oldRaw],[marker,oldMarker]]){if(v===null)localStorage.removeItem(k);else localStorage.setItem(k,v);}return true;
        """,KEY,MARKER,live_last['raw'],live_last['marker'],live_before['raw'],live_before['marker'])
        REPORT['storage_rollback']='restored_original' if restored else 'blocked_concurrent_storage_change'
    except Exception as exc: REPORT['storage_rollback']='failed';REPORT['storage_rollback_error_type']=type(exc).__name__

def run():
    global IN,OUT,private,temporary,api,helper,live_before,live_last
    import sbx
    IN=Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve();OUT=Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    OUT.mkdir(parents=True,exist_ok=True);REPORT['started_at']=stamp()
    try:
        expected={'CLOUD_AGENT_JOB_ID':JOB,'CLOUD_AGENT_STREAM_ID':STREAM,'CLOUD_AGENT_REPOSITORY':'Garik1974/chatgpt-cloud-agent',
            'CLOUD_AGENT_BRANCH':'main','CLOUD_AGENT_SITE_URL':SITE}
        require(all(os.environ.get(k,'').rstrip('/')==v for k,v in expected.items()),'job_context_mismatch')
        gate=json.loads((IN/'acceptance_gate.json').read_text(encoding='utf-8'))
        require(gate.get('schema')=='viksale-ap107-publication-gate/v1' and gate.get('stage_id')=='AP-107'
            and gate.get('status')=='accepted' and gate.get('site')==SITE and gate.get('stream_id')==STREAM,
            'ap107_acceptance_gate_missing')
        for field in ('runtime_installed','dictionary_installed','live_crud_passed','exact_cleanup_passed','synthetic_mappings_absent'):
            require(gate.get(field) is True,'ap107_acceptance_gate_not_passed')
        evidence=gate.get('evidence')
        require(type(evidence) is list and len(evidence)==4 and {e.get('kind') for e in evidence}=={'runtime','dictionary','live_crud','cleanup'},
            'ap107_evidence_set_invalid')
        require(all(re.fullmatch(r'[a-f0-9]{32}',e.get('job_id','')) and re.fullmatch(r'[a-f0-9]{64}',e.get('sha256','')) for e in evidence),
            'ap107_evidence_pins_invalid')
        expected_receipts={
          'runtime':('runtime_receipt.json','9d201f04867d4141bdd58c2eb5f41043','viksale-ap107-install-result/v1','runtime_installed_verified','runtime_overwrite'),
          'dictionary':('dictionary_receipt.json','e05afdeb6fe0408f8895f565ece5d6f9','viksale-ap107-install-result/v1','dictionary_created_verified_cache_pending','dictionary_create'),
          'live_crud':('live_receipt.json','79dde960d64f480699bc36cb4821581a','viksale-ap107-live-crud/v1','live_crud_verified',None),
          'cleanup':('cleanup_receipt.json','c044e33b6c714f11ae7b105a054c6a4f','viksale-ap107-owned-cleanup/v1','cleanup_committed_verified',None)}
        REPORT['acceptance_receipts']=[]
        for descriptor in evidence:
            kind=descriptor['kind'];name,job_id,schema,status,mode=expected_receipts[kind]
            require(descriptor.get('input_name')==name and descriptor['job_id']==job_id,'ap107_receipt_identity_invalid')
            source=IN/name
            require(source.is_file() and not source.is_symlink() and source.stat().st_size<=1048576,'ap107_receipt_file_invalid')
            require(pin(source)=={'size_bytes':descriptor.get('size_bytes'),'sha256':descriptor['sha256']},'ap107_receipt_hash_mismatch')
            receipt=json.loads(source.read_text(encoding='utf-8'))
            require(type(receipt) is dict and receipt.get('schema')==schema and receipt.get('status')==status
                and receipt.get('job_id')==job_id and receipt.get('run_id')=='c59ecdf2e9e9423e8987933fa073080c'
                and receipt.get('site')==SITE and receipt.get('stream_id')==STREAM,'ap107_receipt_not_accepted')
            if mode is not None: require(receipt.get('mode')==mode,'ap107_receipt_mode_invalid')
            if kind=='runtime':
                attempts=receipt.get('attempts')
                require(type(attempts) is list and len(attempts)==3 and {a.get('path') for a in attempts}==
                    {'api/v7/admin-catpick.php','admin2/assets/vs-dash-catpick.min.js','admin2/_layout.php'}
                    and all(a.get('verified') is True and a.get('backup_guard_match') is True
                        and a.get('backup',{}).get('verified') is True and a.get('backup',{}).get('site_binding_confirmed') is True
                        for a in attempts),'ap107_runtime_backups_not_verified')
            elif kind=='dictionary':
                require(receipt.get('creation_ownership_verified') is True and receipt.get('owned_seed_readback_verified') is True
                    and receipt.get('dictionary',{}).get('path')=='content/cat-synonyms.json'
                    and receipt.get('dictionary',{}).get('size_bytes')==19114
                    and receipt.get('dictionary',{}).get('sha256')=='f64540cd67c4e0b614cb43628036ab6015053f77bc55d4e0fceb29a0455c4e34',
                    'ap107_dictionary_create_unconfirmed')
            elif kind=='live_crud':
                require(receipt.get('cleanup_allowed') is True and receipt.get('public_synthetic_absent') is True,
                    'ap107_live_crud_postconditions_missing')
            elif kind=='cleanup':
                require(all(receipt.get(k) is True for k in ('transaction_committed','own_objects_absent','only_own_inactive_rows_deleted','public_synthetic_absent')),
                    'ap107_cleanup_postconditions_missing')
            REPORT['acceptance_receipts'].append({'kind':kind,'job_id':job_id,'sha256':descriptor['sha256'],'verified':True})
        REPORT['acceptance_gate_sha256']=pin(IN/'acceptance_gate.json')['sha256']
        require(pin(IN/'candidate.html')==AFTER and pin(IN/'backup_adapter.py')==HELPER,'input_pin_mismatch')
        REPORT['input_pins']={'candidate.html':AFTER,'backup_adapter.py':HELPER}
        temporary=tempfile.TemporaryDirectory(prefix='checklist-deploy-',dir=str(IN));private=Path(temporary.name)
        spec=importlib.util.spec_from_file_location('checklist_backup_adapter',IN/'backup_adapter.py')
        helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
        helper._BACKUP_ALLOWED=frozenset({REMOTE});helper.configure_backup_adapters()
        api=sbx.files_v2;caps=sdk_call(api.capabilities)
        require(type(caps) is dict and caps.get('features',{}).get('sha256') is True and caps.get('features',{}).get('backup_list_restore') is True,
                'required_sdk_capabilities_missing')
        initial=read_server();require(initial==BEFORE,'server_baseline_pin_mismatch');REPORT['initial_source']=initial
        start_browser();checkpoint('native_browser_fixtures');fixtures((IN/'candidate.html').read_bytes())
        navigate(SITE+'/'+REMOTE+'?checklist_before='+JOB)
        require(served_pin()==BEFORE,'public_baseline_pin_mismatch')
        live_before=snapshot();stored=validate_storage(live_before)
        require((stored is None and all(not v['checked'] and not v['note'] for v in live_before['items'].values())) or stored==live_before['items'],
                'live_before_dom_storage_mismatch')
        REPORT['live_before']=summary(live_before);checkpoint('live_state_preserved_in_memory')
        apply_candidate()
        navigate(SITE+'/'+REMOTE+'?checklist_after='+JOB)
        live_last=snapshot()
        require(served_pin()==AFTER,'public_candidate_pin_mismatch')
        require(driver.execute_script("return document.querySelectorAll('[data-published-status=completed]').length===5 && document.querySelector('#published-catpick')?.dataset.publishedStatus==='completed'") is True,
                'published_summary_incorrect')
        for key in ('catpick',):
            if not live_last['items'][key]['checked']:
                native_checkbox(key);live_last=snapshot()
        expected_items={key:dict(value) for key,value in live_before['items'].items()}
        expected_items['catpick']['checked']=True
        require(live_last['items']==expected_items,'live_other_checks_or_notes_changed');assert_persisted(live_last)
        driver.refresh();live_last=snapshot();assert_persisted(live_last)
        require(live_last['items']==expected_items,'live_reload_preservation_failed')
        REPORT['live_after']=summary(live_last)
        REPORT['live_acceptance']={'new_catpick_mark_persisted':True,'reload_verified':True,'all_notes_preserved':True,
            'all_other_checks_preserved':True,'previous_completed_choices_preserved':all(live_last['items'][k]==live_before['items'][k] for k in COMPLETED if k!='catpick'),
            'public_source_pin':AFTER,'storage_retained_on_success':True}
        # Static publication summary contains no note editors or live user data.
        try:
            element=driver.find_element(By.ID,'published-summary')
            require(driver.execute_script('return arguments[0].querySelectorAll("textarea,input,[data-note]").length===0',element) is True,
                    'screenshot_contains_user_fields')
            destination=OUT/'checklist_published_summary.png';element.screenshot(str(destination))
            REPORT['screenshot']={'path':destination.name,**pin(destination),'scope':'static_published_summary_no_user_notes'}
        except Exception as exc: REPORT['screenshot']={'status':'unavailable','error_type':type(exc).__name__}
        REPORT['final_source']=read_server();require(REPORT['final_source']==AFTER,'final_source_pin_mismatch')
        REPORT['status']='deployed_and_verified';checkpoint('completed')
    except Exception as exc:
        REPORT.update(status='failed',failure_stage=REPORT['stage'],error_type=type(exc).__name__)
        if isinstance(exc,CheckError): REPORT['error_code']=str(exc)
        if write_started:
            rollback_file();rollback_storage()
            REPORT['status']='failed_rolled_back' if all(row['status'] in ('already_original','restored_original','restored_captured_concurrent_version') for row in REPORT['rollback']) else 'failed_rollback_incomplete'
        checkpoint('failed')
    finally:
        cleanup={'task_tab_closed':driver is None,'original_tab_restored':driver is None,'browser_closed':driver is None,
            'temporary_removed':temporary is None,'fixture_server_closed':server is None}
        if server is not None:
            try: server.shutdown();server.server_close();cleanup['fixture_server_closed']=True
            except Exception as exc: cleanup['server_error_type']=type(exc).__name__
        if driver is not None:
            try:
                if work_handle in driver.window_handles: driver.switch_to.window(work_handle);driver.close()
                cleanup['task_tab_closed']=work_handle not in driver.window_handles
                if original_handle in driver.window_handles: driver.switch_to.window(original_handle);cleanup['original_tab_restored']=True
            except Exception as exc: cleanup['tabs_error_type']=type(exc).__name__
            try: driver.quit();cleanup['browser_closed']=True
            except Exception as exc: cleanup['browser_error_type']=type(exc).__name__
        elif service is not None:
            try: service.stop();cleanup['browser_closed']=True
            except Exception as exc: cleanup['service_error_type']=type(exc).__name__
        if temporary is not None:
            try:
                directory=Path(temporary.name);temporary.cleanup();cleanup['temporary_removed']=not directory.exists()
            except Exception as exc: cleanup['temporary_error_type']=type(exc).__name__
        REPORT['cleanup']=cleanup;REPORT['finished_at']=stamp()
        if REPORT['status']=='deployed_and_verified' and not all(cleanup[key] is True for key in ('task_tab_closed','original_tab_restored','browser_closed','temporary_removed','fixture_server_closed')):
            REPORT['status']='deployed_verified_cleanup_failed'
        checkpoint()
    print(json.dumps({'schema':REPORT['schema'],'job_id':JOB,'status':REPORT['status'],'report':'checklist_deployment_report.json'},ensure_ascii=False))
    if REPORT['status']!='deployed_and_verified': raise SystemExit(1)

if __name__=='__main__': run()
