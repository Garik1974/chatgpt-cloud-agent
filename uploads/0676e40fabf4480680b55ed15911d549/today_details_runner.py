"""AP-001 read-only details diagnostic caller; no site file or DB operations.

Exact configured Cloud Agent profile, inherited accepted owner/browser helpers,
and caller-owned driver shutdown. Import is inert. Only the diagnostic entry is
called; its success is a completed observation, never page acceptance.
"""
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
QUEUE = 'Garik1974/chatgpt-cloud-agent'
JOB_ID = '0676e40fabf4480680b55ed15911d549'
INPUT_PINS = {'today_details_diagnostic.py': {'size_bytes': 24001, 'sha256': 'a5a6199c1c6ead25a3d54970631559b046c97b49cfee3744ab3d96b49621317b'}, 'acceptance_support_r5.py': {'size_bytes': 64835, 'sha256': 'b999ecf240260f1e77fb00e05bd6fd3b4104565ad9e0c4d538d1e371bcbb69b5'}, 'menu59.json': {'size_bytes': 78042, 'sha256': 'd79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d'}}
driver = service = None
REPORT = IN = OUT = None

class DeploymentError(RuntimeError):
    pass

def require(ok, code):
    if not ok:
        raise DeploymentError(code)

def stamp():
    return datetime.now(timezone.utc).isoformat()

def fingerprint(path):
    p = Path(path)
    digest = hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return {'size_bytes': p.stat().st_size, 'sha256': digest.hexdigest()}

def pinned(value):
    require(isinstance(value, dict), 'manifest_fingerprint_not_object')
    size = value.get('size_bytes', value.get('size'))
    sha = value.get('sha256')
    require(type(size) is int and size >= 0 and isinstance(sha, str)
            and re.fullmatch(r'[a-f0-9]{64}', sha), 'manifest_fingerprint_invalid')
    return {'size_bytes': size, 'sha256': sha}

def module_from(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def context():
    """A root element alone is not evidence of an authenticated session."""
    return driver.execute_script("""
        if (location.origin !== 'https://cc131013.tw1.ru' || location.pathname !== '/admin2/') return null;
        const r=document.querySelector('[data-vd-root]');
        if (!r) return null;
        const role=r.getAttribute('data-role') || '';
        if (!['owner','admin','accountant','moderator','support','ads','editor'].includes(role)) return null;
        return {role:role, viewas:!!(r.getAttribute('data-viewas')||'').trim()};
    """)

def wait_owner():
    driver.get(SITE + '/admin2/?s=audit')
    REPORT['owner_on_protected_page'] = context() == {'role': 'owner', 'viewas': False}
    if REPORT['owner_on_protected_page']:
        REPORT['owner_wait'] = {'status': 'owner_confirmed', 'timeout_seconds': 900, 'prefilled_form_submitted': False}
        checkpoint('owner_confirmed')
        return
    driver.get(SITE + '/admin2/login.php')
    deadline = time.monotonic() + 900
    attempted_autofill_submit = False
    REPORT['owner_wait'] = {'status': 'waiting', 'timeout_seconds': 900,
                            'prefilled_form_submitted': False}
    checkpoint('awaiting_local_owner_login')
    print(json.dumps({'stage': 'awaiting_local_owner_login', 'timeout_seconds': 900}))
    while time.monotonic() < deadline:
        ctx = context()
        if ctx and ctx['role'] == 'owner' and not ctx['viewas']:
            REPORT['owner_wait']['status'] = 'owner_confirmed'
            REPORT['owner_on_protected_page'] = True
            checkpoint('owner_confirmed')
            return
        # Inspect only browser-computed validity booleans, never field values.
        if not attempted_autofill_submit:
            prefilled = driver.execute_script("""
                const visible=e=>e && e.getClientRects().length>0 && !e.disabled;
                const p=[...document.querySelectorAll('input[type=password]')].find(visible);
                const f=p && p.form;
                const u=f && [...f.querySelectorAll('input[type=email],input[type=text]')].find(visible);
                return !!(p && u && p.required && u.required && p.validity.valid && u.validity.valid
                    && !p.validity.valueMissing && !u.validity.valueMissing);
            """)
            if prefilled:
                buttons = driver.find_elements(By.XPATH, "//button[normalize-space()='Войти'] | //input[@type='submit' and @value='Войти']")
                buttons = [b for b in buttons if b.is_displayed() and b.is_enabled()]
                if len(buttons) == 1:
                    buttons[0].click()
                    attempted_autofill_submit = True
                    REPORT['owner_wait']['prefilled_form_submitted'] = True
                    checkpoint()
        time.sleep(0.5)
    REPORT['owner_wait']['status'] = 'timed_out'
    raise DeploymentError('owner_session_not_available')

def ensure_no_driver():
    import ctypes
    from ctypes import wintypes
    if os.name != "nt":
        raise RuntimeError("windows_runtime_required")
    class _ProcessEntry(ctypes.Structure):
        _fields_ = [("dwSize",wintypes.DWORD),("cntUsage",wintypes.DWORD),("th32ProcessID",wintypes.DWORD),
                    ("th32DefaultHeapID",ctypes.c_size_t),("th32ModuleID",wintypes.DWORD),("cntThreads",wintypes.DWORD),
                    ("th32ParentProcessID",wintypes.DWORD),("pcPriClassBase",wintypes.LONG),("dwFlags",wintypes.DWORD),
                    ("szExeFile",wintypes.WCHAR*260)]
    _kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    _kernel.CreateToolhelp32Snapshot.argtypes=[wintypes.DWORD,wintypes.DWORD]
    _kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    _kernel.Process32FirstW.argtypes=[wintypes.HANDLE,ctypes.POINTER(_ProcessEntry)]
    _kernel.Process32FirstW.restype=wintypes.BOOL
    _kernel.Process32NextW.argtypes=[wintypes.HANDLE,ctypes.POINTER(_ProcessEntry)]
    _kernel.Process32NextW.restype=wintypes.BOOL
    _kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    _kernel.CloseHandle.restype=wintypes.BOOL
    _snapshot=_kernel.CreateToolhelp32Snapshot(2,0)
    if _snapshot == ctypes.c_void_p(-1).value:
        raise RuntimeError("process_inventory_unavailable")
    _driver_count=0
    try:
        _entry=_ProcessEntry();_entry.dwSize=ctypes.sizeof(_entry)
        if not _kernel.Process32FirstW(_snapshot,ctypes.byref(_entry)):
            raise RuntimeError("process_inventory_unavailable")
        while True:
            if _entry.szExeFile.lower()=="chromedriver.exe":
                _driver_count+=1
            ctypes.set_last_error(0)
            if not _kernel.Process32NextW(_snapshot,ctypes.byref(_entry)):
                if ctypes.get_last_error()!=18:
                    raise RuntimeError("process_inventory_incomplete")
                break
    finally:
        _kernel.CloseHandle(_snapshot)
    if _driver_count:
        raise RuntimeError("existing_chromedriver_do_not_start_parallel")



def checkpoint(phase=None):
    if phase:
        REPORT['phase'] = phase
    REPORT['updated_at'] = stamp()
    pending = OUT/'ap001_details_runner.pending.json'
    with pending.open('w',encoding='utf-8',newline='\n') as handle:
        handle.write(json.dumps(REPORT,ensure_ascii=False,indent=2)+'\n')
        handle.flush();os.fsync(handle.fileno())
    os.replace(pending,OUT/'ap001_details_runner_report.json')


def start_browser():
    global driver,service,By
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    ensure_no_driver()
    browser_root = Path(sys.executable).resolve().parent.parent/'browser'
    chrome,chromedriver = browser_root/'chrome'/'chrome.exe',browser_root/'chromedriver.exe'
    profile = os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR','')
    downloads = os.environ.get('CLOUD_AGENT_BROWSER_DOWNLOAD_DIR','')
    require(chrome.is_file() and chromedriver.is_file(),'bundled_browser_unavailable')
    require(bool(profile) and Path(profile).is_absolute() and Path(profile).is_dir(),'configured_profile_unavailable')
    require(bool(downloads) and Path(downloads).is_absolute() and Path(downloads).is_dir(),'configured_download_directory_unavailable')
    options = Options();options.binary_location = str(chrome)
    options.add_argument('--user-data-dir='+profile);options.add_argument('--restore-last-session')
    options.add_argument('--no-first-run');options.add_argument('--no-default-browser-check')
    options.add_argument('--window-size=1440,1100')
    options.add_experimental_option('prefs',{'download.default_directory':downloads,'download.prompt_for_download':True})
    options.set_capability('goog:loggingPrefs',{'browser':'ALL'})
    service = Service(str(chromedriver),log_output=os.devnull)
    REPORT['browser_launch_attempted'] = True;checkpoint('browser_launch')
    driver = webdriver.Chrome(service=service,options=options)
    driver.set_page_load_timeout(60);driver.set_script_timeout(30)
    for handle in list(driver.window_handles):
        driver.switch_to.window(handle);driver.get('about:blank')
    wait_owner()
    driver.get(SITE+'/admin2/?s=audit')
    require(context()=={'role':'owner','viewas':False},'protected_audit_owner_not_confirmed')
    require(driver.execute_script("return location.search==='?s=audit';") is True,
            'protected_audit_route_not_confirmed')
    REPORT['owner_protected_audit_confirmed'] = True



def run_details_diagnostic_job():
    global REPORT,IN,OUT
    require(REPORT is None,'diagnostic_runner_already_used')
    IN = Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve()
    OUT = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve();OUT.mkdir(parents=True,exist_ok=True)
    require(not (OUT/'ap001_details_runner_report.json').exists(),'diagnostic_runner_report_already_exists')
    REPORT = {'schema':'viksale-today-details-runner/v1','stage_id':'AP-001','job_id':JOB_ID,
        'stream_id':STREAM,'status':'started','phase':'context','started_at':stamp(),
        'scope':'real_owner_today_read_only_details_diagnostic','diagnostic_only':True,
        'candidate_installed':False,'live_acceptance':False,'site_file_writes':False,
        'business_writes_requested':False,'SDK_API_calls':0,'database_access':False,
        'cookies_read_or_exported':False,'browser_launch_attempted':False,'input_pins':[],
        'browser_scope':'Configured visible profile; existing tabs blanked before diagnostic. Restored-tab background traffic before blanking is not measured.',
        'normal_GET_service_cache_effects':'possible_existing_cache_and_rate_records'}
    try:
        import sbx
        expected = {'CLOUD_AGENT_JOB_ID':JOB_ID,'CLOUD_AGENT_STREAM_ID':STREAM,
            'CLOUD_AGENT_REPOSITORY':QUEUE,'CLOUD_AGENT_BRANCH':'main','CLOUD_AGENT_SITE_URL':SITE}
        require(all(os.environ.get(key,'').rstrip('/')==value for key,value in expected.items()),'diagnostic_context_mismatch')
        require(sys.platform=='win32','windows_runtime_required')
        for name,expected_pin in INPUT_PINS.items():
            require(Path(name).name==name and '/' not in name and '\\' not in name,'diagnostic_input_name_invalid')
            actual = fingerprint(IN/name)
            require(actual==expected_pin,'diagnostic_input_integrity_mismatch')
            REPORT['input_pins'].append({'name':name,**actual})
        module = module_from(IN/'today_details_diagnostic.py','ap001_verified_details_diagnostic')
        require(callable(getattr(module,'run_today_details_diagnostic',None)),'diagnostic_entry_missing')
        checkpoint('owner_preflight');start_browser()
        checkpoint('native_details_observation')
        result = module.run_today_details_diagnostic(driver,OUT,IN)
        require(type(result) is dict and result.get('schema')=='viksale-today-details-diagnostic/v1' and
                result.get('stage_id')=='AP-001' and result.get('diagnostic_only') is True and
                result.get('diagnostic_completed') is True and result.get('page_acceptance') is False and
                result.get('candidate_installed') is False and
                result.get('ok') is True and result.get('business_writes') is False and
                result.get('SDK_calls')==0,'details_diagnostic_not_completed')
        require(result.get('temporary_tab_closed') is True and result.get('original_tab_restored') is True and
                result.get('cleanup_error_count')==0,'details_diagnostic_tab_cleanup_failed')
        REPORT['status'] = 'passed';checkpoint('observation_completed')
    except Exception as exc:
        REPORT.update(status='failed',error_phase=REPORT['phase'],error_type=type(exc).__name__)
        if isinstance(exc,DeploymentError):
            REPORT['error_code'] = str(exc)
    finally:
        saved = OUT/'ap001_details_diagnostic.json'
        if saved.is_file():
            try:
                value = json.loads(saved.read_text(encoding='utf-8'))
                REPORT['diagnostic_artifact'] = {'path':saved.name,**fingerprint(saved),
                    'schema':value.get('schema'),'ok':value.get('ok'),'diagnostic_only':value.get('diagnostic_only')}
            except Exception as exc:
                REPORT.update(status='failed',artifact_error_type=type(exc).__name__)
        else:
            REPORT.update(status='failed',artifact_error_code='diagnostic_report_missing')
        cleanup = {'tabs_blank':not REPORT['browser_launch_attempted'],'browser_closed':not REPORT['browser_launch_attempted'],
            'partial_launch_service_stop_attempted':False}
        if driver is not None:
            try:
                for handle in list(driver.window_handles):
                    driver.switch_to.window(handle);driver.get('about:blank')
                cleanup['tabs_blank'] = True
            except Exception as exc:
                cleanup['tabs_error_type'] = type(exc).__name__
            try:
                driver.quit();cleanup['browser_closed'] = True
            except Exception as exc:
                cleanup['browser_error_type'] = type(exc).__name__
        elif service is not None and REPORT['browser_launch_attempted']:
            try:
                cleanup['partial_launch_service_stop_attempted'] = True
                service.stop();cleanup['partial_launch_service_stopped'] = True
            except Exception as exc:
                cleanup['service_error_type'] = type(exc).__name__
        REPORT['cleanup'] = cleanup;REPORT['finished_at'] = stamp()
        if not all(cleanup[key] is True for key in ('tabs_blank','browser_closed')):
            REPORT['status'] = 'failed'
        checkpoint('finished')
    return REPORT


if __name__=='__main__':
    result = run_details_diagnostic_job()
    completed = result.get('status')=='passed'
    print(json.dumps({'stage_id':'AP-001','status':result.get('status'),
        'diagnostic_completed':completed,'candidate_installed':False,'live_acceptance':False}))
    if not completed:
        raise SystemExit(1)
