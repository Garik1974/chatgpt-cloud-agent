"""AP008 read-only native UI inspection. Root must bind EXPECTED_JOB_ID.
No clicks, form edits, login, POST, response/header/cookie reads, or screenshots.
Two ordinary GET navigations. Existing per-stream Chrome profile only.
"""
import contextlib
import hashlib
import importlib.util
import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

EXPECTED_JOB_ID = 'f8ca092ec57c46ebac3a1213abd48355'
SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
MAX_GET = 512
INNER_SECONDS = 190
INPUT_PINS = {
 'profile_diagnostic.py': (17254, '5157b20169a74fc7d6a93b86fd01784d520e20b666bb5250fcf7d5c85d82b501'),
 'singleton_preflight.py': (13961, '6dedf68d992db856682363563133b9744da2a4b2d81e7b6f9479239e1d094905'),
}

class CheckFailure(Exception): pass
class Discard:
 def write(self,s): return len(s)
 def flush(self): pass

def require(ok,code):
 if not ok: raise CheckFailure(code)

def utc(): return datetime.now(timezone.utc).isoformat()

DOM_PROFILE = r"""
return (() => {
 const visible=e=>!!(e&&e.getClientRects().length&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden');
 const root=document.getElementById('owner-identity');
 const fields=['owner-last-name','owner-first-name','owner-middle-name'].map(id=>document.getElementById(id));
 const msg=root&&root.querySelector('[data-owner-identity-message]');
 const submit=root&&root.querySelector('button[type="submit"]');
 const clear=root&&root.querySelector('[data-owner-identity-clear]');
 const known=new Map([
  ['Укажите ФИО перед проверкой собственности','EMPTY_READY'],
  ['ФИО сохранено для проверки собственности','PRESENT_READY'],
  ['Загружаем ФИО…','LOADING'],
  ['Не удалось проверить состояние хранения. Поля оставлены без изменений; нажмите «Обновить» позже.','STATE_REQUEST_FAILED'],
  ['Защищённое хранение ФИО временно недоступно. Сохранение отключено. Введённые данные остаются в этой форме; проверьте состояние кнопкой «Обновить» позже.','STORAGE_UNAVAILABLE']
 ]);
 return {
  exact_profile_path:location.pathname==='/account/profile/',
  login_path_observed:/(^|\/)(login|auth|sign-in)(\/|\.|$)/i.test(location.pathname),
  visible_password_input:Array.from(document.querySelectorAll('input[type="password"]')).some(visible),
  section_present:!!root,section_visible:visible(root),
  fields_all_present:fields.every(Boolean),
  fields_all_empty:fields.every(e=>e&&e.value===''),
  fields_all_enabled:fields.every(e=>e&&!e.disabled),
  save_enabled:!!submit&&!submit.disabled,
  clear_visible:visible(clear),
  message_state:known.get(msg&&msg.textContent.trim())||'OTHER_OR_ABSENT'
 };
})();
"""
DOM_CHECKLIST = r"""
return (() => {
 const el=id=>document.getElementById(id);
 const visible=e=>!!(e&&e.getClientRects().length&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden');
 const num=(e,a)=>{const s=e&&e.getAttribute(a);return typeof s==='string'&&/^\d{1,6}$/.test(s)?Number(s):null;};
 const textnum=id=>{const e=el(id),s=e&&e.textContent.trim();return typeof s==='string'&&/^\d{1,6}$/.test(s)?Number(s):null;};
 const p=el('published-summary'),g=el('r231-gate-summary'),a=el('published-owner_vault');
 const events=Array.from(document.querySelectorAll('.coordinator-event'));
 const newest=events[0];
 return {
  exact_checklist_path:location.pathname==='/admin-checklist.html',
  published_summary_visible:visible(p),published_completed:num(p,'data-completed'),published_total:num(p,'data-total'),
  r231_summary_visible:visible(g),r231_requirements:num(g,'data-requirements'),r231_pass:num(g,'data-pass'),r231_blocked:num(g,'data-blocked'),r231_product_fail:num(g,'data-product-fail'),r231_no_go:!!g&&g.getAttribute('data-release-decision')==='NO_GO',
  ap008_status_verifying:!!a&&a.getAttribute('data-published-status')==='verifying',
  event_count:events.length,newest_event43:!!newest&&newest.getAttribute('data-coordinator-key')==='ap008-exacthex64-owner-key-code-fix-event43',
  newest_event_visible:visible(newest),newest_ap008_verifying:!!newest&&newest.getAttribute('data-ap008-stage-status')==='verifying',
  newest_pdf_gets:num(newest,'data-live-pdf-requests'),newest_synthetic_cases:num(newest,'data-synthetic-cases-created'),
  personal_checked_count:textnum('checked-count'),personal_remaining_count:textnum('remaining-count')
 };
})();
"""


def _utc_filetime_ticks(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise CheckFailure('OWNED_BROWSER_LAUNCH_TIME_REQUIRED')
    delta = value.astimezone(timezone.utc) - datetime(1601, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 10000000 + delta.microseconds * 10

def _validate_owned_browser_identity(pid, image, created, launch_start, observed_at, same_session, handle_pid):
    import ntpath
    if type(pid) is not int or not 0 < pid <= 4294967295 or handle_pid != pid:
        raise CheckFailure('OWNED_BROWSER_PID_NOT_CONFIRMED')
    if not isinstance(image, str) or ntpath.basename(image).casefold() != 'chrome.exe':
        raise CheckFailure('OWNED_BROWSER_EXECUTABLE_NOT_CONFIRMED')
    if not launch_start <= created <= observed_at or not same_session:
        raise CheckFailure('OWNED_BROWSER_CREATION_OR_SESSION_MISMATCH')

class _OwnedBrowserProcess:
    """Pin one newly launched Chrome process before navigation, by kernel HANDLE.

    The handle keeps termination tied to this process object, not a later PID
    lookup. Raw PID, path, creation time and capabilities are never reported.
    """

    def __init__(self, driver, launch_started_at_utc, observed_at_utc):
        if sys.platform != 'win32':
            raise CheckFailure('OWNED_BROWSER_WINDOWS_HANDLE_REQUIRED')
        import ctypes
        from ctypes import wintypes
        self._ctypes, self._wintypes = (ctypes, wintypes)
        self._kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self._handle = None
        self._kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.GetProcessId.argtypes = [wintypes.HANDLE]
        self._kernel.GetProcessId.restype = wintypes.DWORD
        self._kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        self._kernel.GetProcessTimes.restype = wintypes.BOOL
        self._kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
        self._kernel.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.ProcessIdToSessionId.restype = wintypes.BOOL
        self._kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._kernel.WaitForSingleObject.restype = wintypes.DWORD
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel.CloseHandle.restype = wintypes.BOOL
        caps = driver.capabilities
        self._pid = caps.get('goog:processID') if isinstance(caps, dict) else None
        if not isinstance(caps, dict) or caps.get('browserName') != 'chrome' or type(self._pid) is not int or (not 0 < self._pid <= 4294967295):
            raise CheckFailure('LOCAL_CHROMEDRIVER_MAIN_PID_REQUIRED')
        start = _utc_filetime_ticks(launch_started_at_utc)
        observed = _utc_filetime_ticks(observed_at_utc)
        if start > observed:
            raise CheckFailure('OWNED_BROWSER_LAUNCH_INTERVAL_INVALID')
        self._handle = self._kernel.OpenProcess(1048576 | 4096, False, self._pid)
        if not self._handle:
            raise CheckFailure('OWNED_BROWSER_HANDLE_UNAVAILABLE')
        try:
            self._created = self._creation_time()
            self._image = self._image_path()
            _validate_owned_browser_identity(self._pid, self._image, self._created, start, observed, self._session(self._pid) == self._session(os.getpid()), int(self._kernel.GetProcessId(self._handle)))
            if self.wait_for_exit(0):
                raise CheckFailure('OWNED_BROWSER_ALREADY_EXITED')
        except BaseException:
            self.close()
            raise

    def _creation_time(self):
        times = [self._wintypes.FILETIME() for _ in range(4)]
        if not self._kernel.GetProcessTimes(self._handle, *(self._ctypes.byref(value) for value in times)):
            raise CheckFailure('OWNED_BROWSER_CREATION_QUERY_FAILED')
        return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime

    def _image_path(self):
        length = self._wintypes.DWORD(32768)
        value = self._ctypes.create_unicode_buffer(length.value)
        if not self._kernel.QueryFullProcessImageNameW(self._handle, 0, value, self._ctypes.byref(length)):
            raise CheckFailure('OWNED_BROWSER_IMAGE_QUERY_FAILED')
        return value.value

    def _session(self, pid):
        value = self._wintypes.DWORD()
        if not self._kernel.ProcessIdToSessionId(pid, self._ctypes.byref(value)):
            raise CheckFailure('OWNED_BROWSER_SESSION_QUERY_FAILED')
        return value.value

    def wait_for_exit(self, timeout_ms):
        result = int(self._kernel.WaitForSingleObject(self._handle, timeout_ms))
        if result == 0:
            return True
        if result == 258:
            return False
        raise CheckFailure('OWNED_BROWSER_EXIT_WAIT_FAILED')

    def close(self):
        if self._handle:
            self._kernel.CloseHandle(self._handle)
            self._handle = None

def main():
 started=time.monotonic()
 report={'schema':'ap008-local-native-readonly-observation/v1','job_id':EXPECTED_JOB_ID,'stream_id':STREAM,
  'started_at_utc':utc(),'status':'STARTED','navigations':0,'clicks':0,'form_edits':0,'login_actions':0,
  'raw_response_exports':0,'cookie_header_or_token_reads':0,'screenshots':0,'site_file_writes':0,
  'profile_contents_or_locks_accessed':False,'existing_browser_attach_attempted':False,
  'profile_save_attempts':0,'synthetic_cases_created':0,'original_pdf_gets':0,
  'limitations':['Only this newly launched target after guard installation is covered; no claim about unrelated browser processes.',
  'Ordinary GET page loading may have native logging/session side effects; this is not a zero-database-writes claim.',
  'Readiness comes from the verified native UI guard, not a raw captured API response.',
  'A prior cloud browser login does not prove this local stream profile is authenticated.']}
 output=None;driver=None;connection=None;owned=None;devtools=None
 command_lock=threading.Lock();guard_lock=threading.Lock()
 guard={'continued_get':0,'blocked_non_get':0,'blocked_get_budget':0,'active_error_count':0,'closing_error_count':0,'closing':False}
 def request_paused(event):
  # Same request-stage Fetch transport as completed 5dd2c777...; no login exceptions.
  try:
   method=str(event.request.method).upper()
   require(command_lock.acquire(timeout=7),'GUARD_LOCK_TIMEOUT')
   try:
    with guard_lock:
     permitted=method=='GET' and not guard['closing'] and guard['continued_get']<MAX_GET and time.monotonic()-started<INNER_SECONDS
     if permitted:guard['continued_get']+=1
    if permitted:connection.execute(devtools.fetch.continue_request(event.request_id))
    else:
     connection.execute(devtools.fetch.fail_request(event.request_id,devtools.network.ErrorReason.BLOCKED_BY_CLIENT))
     with guard_lock:guard['blocked_non_get' if method!='GET' else 'blocked_get_budget']+=1
   finally:command_lock.release()
  except Exception:
   with guard_lock:guard['closing_error_count' if guard['closing'] else 'active_error_count']+=1
 def guard_ok():
  with guard_lock:return guard['active_error_count']==0 and guard['blocked_get_budget']==0
 try:
  require(re.fullmatch(r'[0-9a-f]{32}',EXPECTED_JOB_ID) is not None,'ROOT_JOB_ID_BINDING_REQUIRED')
  for key,value in {'CLOUD_AGENT_JOB_ID':EXPECTED_JOB_ID,'CLOUD_AGENT_STREAM_ID':STREAM,'CLOUD_AGENT_REPOSITORY':'Garik1974/chatgpt-cloud-agent','CLOUD_AGENT_BRANCH':'main'}.items():
   require(os.environ.get(key)==value,'SCOPE_MISMATCH')
  site=urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL',''))
  require(site.scheme=='https' and site.netloc=='cc131013.tw1.ru' and site.path in ('','/') and not site.query and not site.fragment,'SITE_MISMATCH')
  require(sys.platform=='win32' and socket.gethostname().upper()=='GARIK','MACHINE_MISMATCH')
  output=Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']);require(output.is_absolute() and output.is_dir(),'OUTPUT_DIR_INVALID')
  input_dir=Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
  for name,(size,sha) in INPUT_PINS.items():
   data=(input_dir/name).read_bytes();require(len(data)==size and hashlib.sha256(data).hexdigest()==sha,'INPUT_HASH_MISMATCH')
  sys.dont_write_bytecode=True
  spec=importlib.util.spec_from_file_location('ap008_singleton_preflight',input_dir/'singleton_preflight.py')
  require(spec is not None and spec.loader is not None,'PREFLIGHT_IMPORT_UNAVAILABLE')
  singleton=importlib.util.module_from_spec(spec);spec.loader.exec_module(singleton)
  profile=Path(os.environ['CLOUD_AGENT_BROWSER_PROFILE_DIR']);downloads=Path(os.environ['CLOUD_AGENT_BROWSER_DOWNLOAD_DIR'])
  require(profile.is_absolute() and profile.is_dir() and downloads.is_absolute() and downloads.is_dir(),'EXISTING_PROFILE_OR_DOWNLOADS_MISSING')
  python_exe=Path(sys.executable).resolve()
  require(python_exe.parent.name.lower()=='python' and python_exe.parent.parent.name.lower()=='sandbox','DOCUMENTED_RUNTIME_LAYOUT_NOT_CONFIRMED')
  browser_root=python_exe.parent.parent/'browser';chrome=browser_root/'chrome'/'chrome.exe';chromedriver=browser_root/'chromedriver.exe'
  require(chrome.is_file() and chromedriver.is_file(),'EXISTING_BROWSER_BINARIES_NOT_FOUND')
  require(importlib.util.find_spec('selenium') is not None,'SELENIUM_UNAVAILABLE')
  from selenium import webdriver
  from selenium.webdriver.chrome.service import Service
  from selenium.common.exceptions import TimeoutException
  logging.getLogger('selenium').setLevel(logging.CRITICAL);logging.getLogger('websocket').setLevel(logging.CRITICAL)
  options=webdriver.ChromeOptions();options.binary_location=str(chrome)
  options.add_argument('--user-data-dir='+str(profile));options.add_argument('--no-first-run');options.add_argument('--no-default-browser-check')
  options.add_experimental_option('prefs',{'download.default_directory':str(downloads)})
  report['profile_preflight']=singleton.run_singleton_preflight(str(profile))
  require(report['profile_preflight'].get('launch_eligible_snapshot') is True,'PROFILE_SNAPSHOT_NOT_ELIGIBLE')
  launched=utc();report['browser_launch_attempted']=True
  try:driver=webdriver.Chrome(service=Service(str(chromedriver),log_output=subprocess.DEVNULL),options=options)
  except Exception:raise CheckFailure('PROFILE_LOCK_OR_BROWSER_START_FAILED') from None
  owned=_OwnedBrowserProcess(driver,launched,utc())
  report['browser_started']=True
  require(driver.current_url in ('data:,','about:blank','chrome://newtab/','chrome://new-tab-page/') and len(driver.window_handles)==1,'OWNED_SINGLE_BLANK_TARGET_REQUIRED')
  driver.set_page_load_timeout(30);driver.set_script_timeout(5)
  config=getattr(driver.command_executor,'client_config',None)
  require(config is not None and hasattr(config,'timeout'),'BOUNDED_DRIVER_TIMEOUT_API_UNAVAILABLE');config.timeout=40
  require(isinstance(getattr(config,'websocket_timeout',None),(int,float)),'BOUNDED_CDP_STARTUP_TIMEOUT_API_UNAVAILABLE');config.websocket_timeout=5
  devtools,connection=driver.start_devtools()
  require(isinstance(getattr(connection,'response_wait_timeout',None),(int,float)),'BOUNDED_CDP_RESPONSE_TIMEOUT_UNAVAILABLE');connection.response_wait_timeout=5
  target=driver.execute_cdp_cmd('Target.getTargetInfo',{})['targetInfo']['targetId']
  require(str(connection.execute(devtools.target.get_target_info()).target_id)==target,'CDP_TARGET_ATTACHMENT_MISMATCH')
  connection.add_callback(devtools.fetch.RequestPaused,request_paused)
  connection.execute(devtools.fetch.enable(patterns=[devtools.fetch.RequestPattern(url_pattern='*',request_stage=devtools.fetch.RequestStage.REQUEST)],handle_auth_requests=False))
  driver.execute_cdp_cmd('Network.setBypassServiceWorker',{'bypass':True})
  report['controlled_target_non_get_guard_installed']=True
  for name,path,js in [('checklist','/admin-checklist.html',DOM_CHECKLIST),('profile','/account/profile/',DOM_PROFILE)]:
   require(time.monotonic()-started<INNER_SECONDS and guard_ok(),'DEADLINE_OR_GUARD_FAILURE')
   report['navigations']+=1
   try:driver.get(SITE+path)
   except TimeoutException:raise CheckFailure('NAVIGATION_TIMEOUT_NO_RETRY') from None
   require(len(driver.window_handles)==1,'UNEXPECTED_WINDOW_COUNT')
   observation=None
   for _ in range(20):
    require(guard_ok(),'REQUEST_GUARD_FAILURE')
    observation=driver.execute_script(js)
    require(type(observation) is dict,'DOM_OBSERVATION_SHAPE')
    if name=='checklist' or observation.get('message_state')!='LOADING':break
    time.sleep(.5)
   report[name]=observation;report[name+'_observed_at_utc']=utc()
  report['status']='OBSERVED'
  if not report['profile'].get('section_present'):
   report['status']='CHECKLIST_OBSERVED_PROFILE_AUTH_OR_RENDER_REQUIRED'
  if report['profile'].get('login_path_observed') or (not report['profile'].get('section_present') and report['profile'].get('visible_password_input')):
   report['status']='CHECKLIST_OBSERVED_LOCAL_LOGIN_REQUIRED'
  require(guard_ok(),'REQUEST_GUARD_FAILURE')
 except CheckFailure as error:
  report['status']='STOPPED';report['stop_code']=str(error)
 except BaseException as error:
  report['status']='STOPPED';report['stop_code']='UNEXPECTED_LOCAL_ERROR';report['error_class']=type(error).__name__
 finally:
  with guard_lock:guard['closing']=True
  cleanup={'quit_requested':False,'owned_exit_confirmed':False,'process_kills':0,'lockfile_changes':0}
  if driver is not None:
   try:
    from selenium.webdriver.remote.command import Command
    config=getattr(driver.command_executor,'client_config',None)
    if config is not None:config.timeout=5
    cleanup['quit_requested']=True;driver.execute(Command.QUIT)
    cleanup['quit_acknowledged']=True
    cleanup['owned_exit_confirmed']=bool(owned and owned.wait_for_exit(3000))
    if cleanup['owned_exit_confirmed'] or (owned is None and report['navigations']==0):
     driver.quit()
     if connection is not None:connection.close()
     if owned is not None:owned.close()
    else:
     report['status']='OWNED_BROWSER_EXIT_UNCONFIRMED'
   except BaseException as error:
    cleanup['error_class']=type(error).__name__;report['status']='OWNED_BROWSER_CLEANUP_UNCONFIRMED'
  report['cleanup']=cleanup
  with guard_lock:report['request_guard']=dict(guard)
  report['finished_at_utc']=utc();report['elapsed_seconds']=round(time.monotonic()-started,3)
  if output is not None:
   with (output/'AP008_LOCAL_NATIVE_OBSERVATION.json').open('x',encoding='utf-8') as handle:json.dump(report,handle,ensure_ascii=False,indent=2)
  print(json.dumps({'status':report['status'],'navigations':report['navigations'],'form_edits':0,'profile_save_attempts':0,'original_pdf_gets':0}))
 return 0 if report['status'] in ('OBSERVED','CHECKLIST_OBSERVED_PROFILE_AUTH_OR_RENDER_REQUIRED','CHECKLIST_OBSERVED_LOCAL_LOGIN_REQUIRED') else 2

if __name__=='__main__':
 raise SystemExit(main())
