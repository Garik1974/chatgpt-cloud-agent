"""One read-only AP107 observation diagnosis; never arms or performs UI writes.

Reuses frozen common/owner/live-guard sources. The owner read-only guard is
installed outside the unchanged live guard, so every non-GET/HEAD fetch/XHR is
rejected even if page code tried to arm the inner guard. Only safe transport,
shape, source-pin and owned-row equality evidence leaves this worker.
"""
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SITE='https://cc131013.tw1.ru'
STREAM='stream_224b355297'
RUN='c59ecdf2e9e9423e8987933fa073080c'
JOB='528114012a9f4fa6b591ce6504b771da'
REPORT='ap107_observation_diagnostic.json'
DETAILS='ap107_observation_details.json'
PINS={
 'common':('ap107_db_common.py',19503,'5eea22773b0a57d03286972053a58a6bf4a4dba05450c05f7019879cf2a55f1a'),
 'owner':('owner_probe_v2.py',24987,'c428ee1b369c2a8aee222dc96fc1491f2596b25d7456be9b7aea1a4002a56e46'),
 'scope':('owned_scope.json',3651,'2db6559375be4090950b54d99f24129970f4ce5bdac6ff904bc13d8ca75edd96'),
 'guard':('ap107_live_guard.js',5713,'224b387362c14be5170fd7f00a1406b22ebc78f4418a799bf512dbf3cda7695f'),
 'seed':('ap107_owned_seed.json',15882,'9295f6b0b7d098aa32c39257c88d0b6b011ab9dc2e0322e07120304a3a90284c'),
 'diagnostic':('ap107_observation_diagnostic.js',5651,'fb13422a9d3451f96e28f8626ec554e7c2d4995c9991dcfdd506ecfa5d493df0'),
}

class Stop(RuntimeError):pass
def need(value,code):
    if not value:raise Stop(code)
def now():return datetime.now(timezone.utc).isoformat()
def failure(exc):
    trusted=isinstance(exc,Stop) or type(exc).__module__ in ('ap107_reviewed_db_common','ap107_reviewed_owner_helper')
    return {'code':str(exc)} if trusted and re.fullmatch(r'[a-z0-9_]+',str(exc)) else {'code':'external_error','exception_type':type(exc).__name__}
def save_new(path,value):
    with path.open('x',encoding='utf-8',newline='\n') as handle:
        json.dump(value,handle,ensure_ascii=False,indent=2);handle.write('\n');handle.flush();os.fsync(handle.fileno())
def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'module_loader_missing')
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result
def load_inputs(inp):
    result={}
    for role,(name,size,sha) in PINS.items():
        file=inp/name
        need(file.is_file() and not file.is_symlink() and file.stat().st_size==size,'input_file_invalid')
        raw=file.read_bytes();need(hashlib.sha256(raw).hexdigest()==sha,'input_pin_mismatch');result[role]=raw
    return result

CONTEXT_JS="""
const r=document.querySelector('[data-vd-root]'),n=performance.getEntriesByType('navigation')[0];
return {same_origin:location.origin==='https://cc131013.tw1.ru',http_status:n?.responseStatus||null,
 owner:!!r&&r.getAttribute('data-role')==='owner',no_viewas:!!r&&!r.hasAttribute('data-viewas'),
 catpick:!!r&&r.getAttribute('data-screen')==='catpick',
 live_guard:!!window.__ap107LiveGuard,readonly_guard:!!window.__ap107ReadOnly};
"""

def main():
    report={'schema':'viksale-ap107-observation-diagnostic/v1','status':'started','job_id':JOB,
      'run_id':RUN,'site':SITE,'stream_id':STREAM,'started_at_utc':now(),
      'select_queries':0,'db_execute_calls':0,'site_file_writes':0,'native_clicks':0,
      'native_text_inputs':0,'mutation_arming_calls':0,'business_mutation_requests':0,
      'raw_payload_or_rows_exported':False,'cookies_storage_credentials_or_csrf_read':False,
      'full_page_screenshots_taken':False,'automatic_mutation_retry':False,'cleanup_allowed':False}
    inp=Path(os.environ.get('CLOUD_AGENT_INPUT_DIR',''));out=Path(os.environ.get('CLOUD_AGENT_OUTPUT_DIR',''))
    driver=service=common=owner=api=scope=expected=sink=None
    task=original=None;original_handles=[];result=2
    try:
        need(inp.is_absolute() and inp.is_dir() and not inp.is_symlink() and
             out.is_absolute() and out.is_dir() and not out.is_symlink() and
             not any((out/name).exists() for name in (REPORT,DETAILS)),'job_directories_invalid')
        inputs=load_inputs(inp)
        report['input_evidence']={role:{'input_name':name,'size_bytes':size,'sha256':sha}
                                  for role,(name,size,sha) in PINS.items()}
        common=module(inp/'ap107_db_common.py','ap107_reviewed_db_common')
        owner=module(inp/'owner_probe_v2.py','ap107_reviewed_owner_helper')
        _,_,scope=common.context(JOB)
        seed=json.loads(inputs['seed']);objects=common.exact_seed(seed,scope)
        expected={'guard_synonym':[objects['guard_synonym']],'miss_synonym':[],
                  'miss':[objects['miss']],'popular':[objects['popular']]}
        config={'origin':SITE,'mode':'acceptance','categoryId':scope['category']['id'],
                'guardWord':scope['guard_word'],'missWord':scope['miss_word'],
                'guardSynId':objects['guard_synonym']['id'],'missId':objects['miss']['id']}
        guard=inputs['guard'].decode('utf-8')
        need(guard.count('__AP107_GUARD_CONFIGURATION__')==1,'guard_placeholder_invalid')
        guard=guard.replace('__AP107_GUARD_CONFIGURATION__',json.dumps(config,ensure_ascii=True))
        # The outer frozen read-only guard always rejects non-read methods.
        guard+='\n'+owner.GUARD_JS
        sink=owner.Discard()
        with contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
            import sbx
            api=sbx.files_v2
            capabilities=common.unpack(api.capabilities())
            need(type(capabilities.get('features')) is dict and capabilities['features'].get('database') is True,
                 'database_read_capability_missing')
            ping=common.unpack(api.db_ping());need(ping.get('connected') is not False,'database_ping_explicit_failure')
            report['database_read_capability_confirmed']=True
            report['database_ping_completed_without_explicit_failure']=True
            common.source_gate(api,scope,report,True)
            report['owned_rows_equal_seed_before']=common.read_owned(api,report,scope)==expected
            need(report['owned_rows_equal_seed_before'],'owned_rows_drifted_before_diagnostic')
            need(os.name=='nt','windows_runtime_required')
            bundle=Path(sys.executable).resolve().parent.parent/'browser'
            chrome=bundle/'chrome'/'chrome.exe';chromedriver=bundle/'chromedriver.exe'
            need(chrome.is_file() and chromedriver.is_file(),'bundled_browser_missing')
            processes=owner.concurrency_metadata(chrome);report['preflight_process_counts']=processes
            need(not any(processes.values()),'competing_browser_or_driver')
            profile=Path(os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR',''))
            downloads=Path(os.environ.get('CLOUD_AGENT_BROWSER_DOWNLOAD_DIR',''))
            need(profile.is_absolute() and profile.is_dir() and downloads.is_absolute() and downloads.is_dir(),
                 'selected_browser_directories_invalid')
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            from selenium.webdriver.support.ui import WebDriverWait
            options=Options();options.binary_location=str(chrome)
            for arg in ('--user-data-dir='+str(profile),'--restore-last-session','--no-first-run',
                        '--no-default-browser-check','--window-size=1440,1100'):options.add_argument(arg)
            options.add_experimental_option('prefs',{'download.default_directory':str(downloads),'download.prompt_for_download':True})
            service=Service(str(chromedriver),log_output=os.devnull);driver=webdriver.Chrome(service=service,options=options)
            driver.set_page_load_timeout(40);driver.set_script_timeout(30)
            original_handles=list(driver.window_handles);original=driver.current_window_handle
            driver.switch_to.new_window('tab');task=driver.current_window_handle
            driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument',{'source':guard})
            driver.get(SITE+'/admin2/?s=catpick')
            WebDriverWait(driver,15,poll_frequency=.2).until(
                lambda d:d.execute_script("return !!document.querySelector('#vdcpTry-cp');"))
            report['owner_context']=driver.execute_script(CONTEXT_JS)
            need(report['owner_context']=={'same_origin':True,'http_status':200,'owner':True,'no_viewas':True,
                 'catpick':True,'live_guard':True,'readonly_guard':True},'owner_context_unconfirmed')
            observed=driver.execute_async_script(inputs['diagnostic'].decode('utf-8'),{'origin':SITE})
            # Preserve the fixed-script safe summary BEFORE any shape/status assertion.
            save_new(out/DETAILS,{'schema':'viksale-ap107-observation-details/v1','job_id':JOB,
                     'site':SITE,'stream_id':STREAM,'observed_at_utc':now(),'observation':observed})
            report['observation']=observed
            need(type(observed) is dict and observed.get('raw_payload_or_rows_exported') is False,
                 'safe_diagnostic_summary_invalid')
            need(observed.get('state')=='diagnostic_observed','diagnostic_script_did_not_complete')
            report['owned_rows_equal_seed_after']=common.read_owned(api,report,scope)==expected
            need(report['owned_rows_equal_seed_after'],'owned_rows_drifted_after_diagnostic')
            state=driver.execute_script('return window.__ap107LiveGuard.state();')
            report['guard_state']=state
            report['readonly_guard_state']=driver.execute_script('return window.__ap107ReadOnly.stats();')
            need(state.get('events')==[] and state.get('armed_step') is None and state.get('armed_consumed') is False,
                 'unexpected_guard_activity')
            report['interpretation']='review_transport_or_shape_details'
            if (observed.get('original_admin_shape') is True and observed.get('original_public_shape') is False
                and observed.get('initial_public_shape_allowing_only_empty_syn_array') is True
                and observed.get('public_fields',{}).get('public_syn_empty_array') is True
                and observed.get('tree',{}).get('syn')==0):
                report['interpretation']='initial_empty_cached_syn_array_explains_original_shape_rejection'
            elif observed.get('original_observation_shape_passes') is True:
                report['interpretation']='original_shape_now_passes_review_prior_transient_state'
            report['status']='diagnostic_completed_review_required';result=0
    except Exception as exc:
        report.update(status='diagnostic_failed_review_required',error=failure(exc))
    finally:
        if driver is not None:
            try:
                report['last_guard_state']=driver.execute_script('return window.__ap107LiveGuard?.state()||null;')
                report['last_readonly_guard_state']=driver.execute_script('return window.__ap107ReadOnly?.stats()||null;')
            except Exception as exc:report['guard_readback_error']=failure(exc)
        cleanup={'task_tab_closed':driver is None,'original_tabs_preserved':driver is None,'browser_closed':driver is None}
        if driver is not None:
            try:
                if task in driver.window_handles:driver.switch_to.window(task);driver.close()
                cleanup['task_tab_closed']=task not in driver.window_handles
                if original in driver.window_handles:
                    driver.switch_to.window(original)
                    cleanup['original_tabs_preserved']=all(handle in driver.window_handles for handle in original_handles)
            except Exception as exc:cleanup['tabs_error']=failure(exc)
            try:driver.quit();cleanup['browser_closed']=True
            except Exception as exc:cleanup['browser_error']=failure(exc)
        elif service is not None:
            try:service.stop();cleanup['browser_closed']=True
            except Exception as exc:cleanup['service_error']=failure(exc)
        report['cleanup']=cleanup
        if not all(cleanup.get(key) is True for key in ('task_tab_closed','original_tabs_preserved','browser_closed')):
            report['status']='cleanup_incomplete_review_required';result=2
        if sink is not None:report['suppressed_output_characters']=sink.count
        report['finished_at_utc']=now()
        report['limitations']=['Normal GETs may update normal cache/rate counters.',
          'A completed diagnostic is not live acceptance and does not permit cleanup.',
          'The task does not inspect credentials, cookies, storage, auth headers or raw real search rows.']
        if out.is_absolute() and out.is_dir() and not (out/REPORT).exists():save_new(out/REPORT,report)
    print(json.dumps({'status':report['status'],'report':REPORT,'cleanup_allowed':False}))
    return result

if __name__=='__main__':raise SystemExit(main())
