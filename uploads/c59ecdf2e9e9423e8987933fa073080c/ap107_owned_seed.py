"""AP107 one-shot owned seed. Exact three INSERTs via protected Handler; no UI mutations."""
import contextlib
import hashlib
import io
import json
import os
import re
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

COMMON_SHA = '5eea22773b0a57d03286972053a58a6bf4a4dba05450c05f7019879cf2a55f1a'
REPORT = 'ap107_owned_seed.json'

class Discard(io.TextIOBase):
    def write(self,value): return len(value)


def load_common():
    inp = Path(os.environ.get('CLOUD_AGENT_INPUT_DIR',''))
    path = inp / 'ap107_db_common.py'
    if not inp.is_absolute() or not path.is_file() or path.is_symlink(): raise RuntimeError('common_unavailable')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != COMMON_SHA: raise RuntimeError('common_pin_mismatch')
    module = types.ModuleType('ap107_db_common')
    exec(compile(data,'ap107_db_common.py','exec'),module.__dict__)
    return module


OWNER_CATEGORY_JS = r"""
const done=arguments[arguments.length-1],cid=arguments[0],parent=arguments[1];
(async()=>{
 const root=document.querySelector('[data-vd-root]');
 if(location.origin!=='https://cc131013.tw1.ru'||!root||root.getAttribute('data-role')!=='owner'||
    root.hasAttribute('data-viewas')||root.getAttribute('data-screen')!=='catpick'||!window.__ap107ReadOnly){
  done({owner_context:false});return;
 }
 const result={owner_context:true,raw_rows_exported:false};
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),12000);
 try{
  const response=await fetch('/api/v7/admin/catpick?action=get',{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',signal:ctrl.signal});
  const url=new URL(response.url,location.origin);
  result.http_status=response.status;
  result.expected_route=url.origin===location.origin&&url.pathname==='/api/v7/admin/catpick'&&url.search==='?action=get';
  result.json_type=/^application\/json(?:\s*;|$)/i.test(response.headers.get('content-type')||'');
  if(!result.expected_route||!result.json_type||!response.body){done(result);return;}
  const reader=response.body.getReader(),decoder=new TextDecoder('utf-8');let text='',size=0;
  while(true){const part=await reader.read();if(part.done)break;size+=part.value.byteLength;
   if(size>2097152){await reader.cancel();done({owner_context:true,over_limit:true});return;}text+=decoder.decode(part.value,{stream:true});}
  text+=decoder.decode();const body=JSON.parse(text),nodes=body&&body.picker&&body.picker.n;
  result.can_edit=body&&body.can_edit===true;
  result.r3_shape=!!(Array.isArray(nodes)&&Array.isArray(body.miss_hidden)&&body.tree&&Number.isSafeInteger(body.tree.base_syn));
  if(result.r3_shape){
   const matching=nodes.filter(n=>Array.isArray(n)&&n[0]===cid);
   result.category_id=cid;result.category_matches=matching.length===1&&matching[0][1]===parent;
   result.category_is_leaf=!nodes.some(n=>Array.isArray(n)&&n[1]===cid);
   result.base_syn=body.tree.base_syn;
  }
  done(result);
 }catch(_){done({owner_context:true,request_failed:true});}finally{clearTimeout(timer);}
})().catch(()=>done({summary_failed:true}));
"""


def fresh_owner(c, inp, scope, report):
    raw = c.load_pinned(inp,scope['owner_helper'])
    helper = types.ModuleType('ap107_owner_probe_helpers')
    exec(compile(raw,'owner_probe_v2.py','exec'),helper.__dict__)
    c.need(os.name == 'nt','windows_browser_runtime_required')
    bundle = Path(sys.executable).resolve().parent.parent/'browser'
    chrome, binary = bundle/'chrome'/'chrome.exe', bundle/'chromedriver.exe'
    c.need(chrome.is_file() and binary.is_file(),'bundled_browser_missing')
    profile, download = (Path(os.environ.get(key,'')) for key in
        ('CLOUD_AGENT_BROWSER_PROFILE_DIR','CLOUD_AGENT_BROWSER_DOWNLOAD_DIR'))
    c.need(all(p.is_absolute() and p.is_dir() for p in (profile,download)),'selected_profile_unavailable')
    counts = helper.concurrency_metadata(chrome)
    report['preflight_process_counts'] = counts
    c.need(not any(counts.values()),'competing_browser_do_not_launch')
    driver = service = None
    original = task = None
    handles = []
    cleanup = report['owner_browser_cleanup'] = {'task_tab_closed':False,'original_tabs_preserved':False,'browser_closed':False}
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.support.ui import WebDriverWait
        options = Options(); options.binary_location = str(chrome)
        for arg in ('--user-data-dir='+str(profile),'--restore-last-session','--no-first-run','--no-default-browser-check','--window-size=1440,1100'):
            options.add_argument(arg)
        options.add_experimental_option('prefs',{'download.default_directory':str(download),'download.prompt_for_download':True})
        service = Service(str(binary),log_output=os.devnull)
        driver = webdriver.Chrome(service=service,options=options)
        driver.set_page_load_timeout(35); driver.set_script_timeout(18)
        handles=list(driver.window_handles); original=driver.current_window_handle
        driver.switch_to.new_window('tab'); task=driver.current_window_handle
        driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument',{'source':helper.GUARD_JS})
        driver.get(c.SITE+'/admin2/?s=catpick')
        WebDriverWait(driver,10).until(lambda d:d.execute_script('return document.readyState')=='complete')
        context=driver.execute_script(helper.CONTEXT_JS)
        report['initial_owner_context']=context
        c.need(helper.owner_context(context,'catpick'),'initial_owner_context_unconfirmed')
        # readyState does not await the screen's asynchronous initial API render.
        # Observe the real field with fresh selectors; never repeat navigation or mutation.
        WebDriverWait(driver,12).until(lambda d:d.execute_script('return !!document.querySelector("#vdcpTry")'))
        context=driver.execute_script(helper.CONTEXT_JS)
        report['fresh_owner_context']=context
        c.need(helper.owner_context(context,'catpick') and context.get('catpick_try_present') is True,'fresh_owner_context_unconfirmed')
        state=driver.execute_async_script(OWNER_CATEGORY_JS,scope['category']['id'],scope['category']['parent_id'])
        report['fresh_owner_api']=state
        c.need(state.get('owner_context') is True and state.get('http_status')==200 and state.get('expected_route') is True
               and state.get('json_type') is True and state.get('can_edit') is True and state.get('r3_shape') is True
               and state.get('category_matches') is True and state.get('category_is_leaf') is True
               and state.get('base_syn') == 0,'fresh_owner_category_unconfirmed')
        after=driver.execute_script(helper.CONTEXT_JS)
        report['post_owner_api_context']=after
        c.need(helper.owner_context(after,'catpick'),'owner_context_changed')
        report['owner_observed_at_utc']=c.now()
    finally:
        if driver is not None:
            try:
                if task and task in driver.window_handles:
                    driver.switch_to.window(task);driver.close()
                cleanup['task_tab_closed']=not task or task not in driver.window_handles
                if original in driver.window_handles:
                    driver.switch_to.window(original)
                    cleanup['original_tabs_preserved']=all(h in driver.window_handles for h in handles)
            except Exception:
                cleanup['tabs_error']=True
            try: driver.quit();cleanup['browser_closed']=True
            except Exception: cleanup['browser_error']=True
        elif service is not None:
            try: service.stop();cleanup['browser_closed']=True
            except Exception: cleanup['service_error']=True
    c.need(all(cleanup.get(k) is True for k in ('task_tab_closed','original_tabs_preserved','browser_closed')),'owner_browser_cleanup_unconfirmed')


def input_evidence(c,inp,scope,report):
    execution_file=inp/'seed_execution.json'
    c.need(execution_file.is_file() and not execution_file.is_symlink() and execution_file.stat().st_size<=8192,'execution_input_invalid')
    execution=json.loads(execution_file.read_bytes())
    c.need(execution.get('schema')=='viksale-ap107-seed-execution/v1' and execution.get('job_id')==c.RUN
           and execution.get('run_id')==c.RUN,'execution_scope_invalid')
    owner=json.loads(c.load_pinned(inp,execution['owner_evidence']))
    c.need(owner.get('schema')=='viksale-ap107-owner-probe/v2' and owner.get('job_id')==scope['owner_job_id']
           and owner.get('stream_id')==c.STREAM and owner.get('status')=='observed'
           and owner.get('owner_and_api_ready') is True
           and owner.get('access',{}).get('owner_no_viewas_on_both_pages') is True
           and all(owner.get('cleanup',{}).get(k) is True for k in ('task_tab_closed','original_tabs_preserved','browser_closed')),'owner_evidence_unconfirmed')
    runtime=json.loads(c.load_pinned(inp,execution['runtime_evidence']))
    c.need(runtime.get('schema')=='viksale-ap107-install-result/v1' and runtime.get('mode')=='runtime_overwrite'
           and runtime.get('status')=='runtime_installed_verified' and runtime.get('job_id')==scope['runtime_job_id']
           and runtime.get('run_id')==c.RUN and runtime.get('site')==c.SITE and runtime.get('stream_id')==c.STREAM,'runtime_evidence_unconfirmed')
    attempts=runtime.get('attempts')
    expected={'api/v7/admin-catpick.php','admin2/assets/vs-dash-catpick.min.js','admin2/_layout.php'}
    c.need(type(attempts) is list and len(attempts)==3 and {a.get('path') for a in attempts}==expected
           and all(a.get('verified') is True for a in attempts),'runtime_installation_receipts_unconfirmed')
    report['input_evidence']={k:execution[k] for k in ('owner_evidence','runtime_evidence')}
    report['accepted_prior_evidence']=scope['accepted_evidence']


def scope_before(c,api,scope,report):
    syn=c.one(api,report,'SELECT COUNT(*) AS n FROM vs_catpick_syn WHERE word IN (?, ?)',[scope['guard_word'],scope['miss_word']])
    miss=c.one(api,report,'SELECT COUNT(*) AS n FROM vs_suggest_miss WHERE set_code = ? AND q_norm IN (?, ?)',
               [scope['set_code'],scope['guard_word'],scope['miss_word']])
    c.need(c.integer(syn.get('n'))==0 and c.integer(miss.get('n'))==0,'synthetic_words_not_absent')
    baseline=c.manual_popular(api,report)
    c.need(len(baseline)<12 and all(p['cat_id']!=scope['category']['id'] for p in baseline),'popular_scope_unavailable')
    max_pos=max((p['pos'] for p in baseline),default=0)
    c.need(max_pos<65535,'popular_position_overflow')
    cat=c.query(api,report,"SELECT c.id,c.parent_id,c.slug FROM categories c WHERE c.id = ? AND c.slug = ? AND c.active = 1 AND c.name <> '' AND NOT EXISTS (SELECT 1 FROM categories child WHERE child.active = 1 AND child.parent_id = c.id)",
                [scope['category']['id'],scope['category']['slug']],1)
    c.need(len(cat)==1 and set(cat[0])=={'id','parent_id','slug'} and c.integer(cat[0]['id'])==scope['category']['id']
           and c.integer(cat[0]['parent_id'])==scope['category']['parent_id'] and cat[0]['slug']==scope['category']['slug'],'category_scope_drift')
    for label,condition in (('current',"(status = 'new' OR (status = 'done' AND cnt > 1))"),('hidden',"status = 'hidden' AND cnt > 1")):
        count=c.integer(c.one(api,report,'SELECT COUNT(*) AS n FROM vs_suggest_miss WHERE set_code = ? AND '+condition,[scope['set_code']])['n'])
        report[label+'_miss_rows_ranking_ahead']=count
        c.need(count<200,'own_miss_bounded_visibility_unavailable')
    report['before']={'guard_synonym_absent':True,'miss_absent':True,'popular_absent':True,'miss_synonym_absent':True}
    report['baseline_popular']=baseline
    report['category']=scope['category']
    return max_pos+1


def main():
    c=None; out=None; api=None; scope=None; attempted=False
    report={'schema':'viksale-ap107-owned-seed/v1','status':'started','started_at_utc':datetime.now(timezone.utc).isoformat(),
        'job_id':'c59ecdf2e9e9423e8987933fa073080c','run_id':'c59ecdf2e9e9423e8987933fa073080c',
        'site':'https://cc131013.tw1.ru','stream_id':'stream_224b355297','select_queries':0,
        'dictionary_create_allowed':False,'transaction_committed':False,'site_file_writes':0,'db_execute_calls':0,
        'automatic_retry':False,'raw_real_searches_exported':False,'credentials_or_cookies_read':False,'backups_retained':True}
    with contextlib.redirect_stdout(Discard()),contextlib.redirect_stderr(Discard()):
        try:
            c=load_common();inp,out,scope=c.context(c.RUN)
            c.need(not (out/REPORT).exists(),'report_already_exists')
            for name in ('ap107_seed_attempt.json','ap107_seed_handler_receipt.json'):
                c.need(not (out/name).exists(),'seed_artifact_already_exists')
            input_evidence(c,inp,scope,report)
            dictionary=json.loads(c.load_pinned(inp,scope['dictionary']))
            c.need(type(dictionary.get('syn')) is dict and len(dictionary['syn'])==458
                   and scope['guard_word'] not in dictionary['syn'] and scope['miss_word'] not in dictionary['syn'],'dictionary_scope_invalid')
            import sbx
            api=sbx.files_v2
            # File and schema evidence before profile startup; fresh UI owner immediately before scope checks/DML.
            c.database_gate(api,scope,report)
            c.source_gate(api,scope,report,dictionary_present=False)
            fresh_owner(c,inp,scope,report)
            pos=scope_before(c,api,scope,report)
            statements=[
                {'sql':'INSERT INTO vs_catpick_syn (word,cat_id,active,from_miss,added_by,created_at) VALUES (?, ?, 0, NULL, NULL, UTC_TIMESTAMP())',
                 'params':[scope['guard_word'],scope['category']['id']]},
                {'sql':"INSERT INTO vs_suggest_miss (set_code,q_norm,cnt,status,sug_targets,sug_at,first_at,last_at) VALUES (?, ?, 1, 'new', NULL, NULL, UTC_TIMESTAMP(), UTC_TIMESTAMP())",
                 'params':[scope['set_code'],scope['miss_word']]},
                {'sql':'INSERT INTO vs_catpick_pop (cat_id,pos,added_by,created_at) VALUES (?, ?, NULL, UTC_TIMESTAMP())',
                 'params':[scope['category']['id'],pos]}]
            c.save_new(out/'ap107_seed_attempt.json',{'schema':'viksale-ap107-db-attempt/v1','job_id':c.RUN,'run_id':c.RUN,
                'site':c.SITE,'stream_id':c.STREAM,'at_utc':c.now(),'automatic_retry':False,
                'handler_full_backups_required':True,'before':report['before'],'baseline_popular':report['baseline_popular'],
                'statements':statements,'owner_observed_at_utc':report['owner_observed_at_utc']})
            attempted=True;report['db_execute_calls']=1
            raw=api.db_execute(statements)
            c.save_new(out/'ap107_seed_handler_receipt.json',{'schema':'viksale-ap107-db-handler-receipt/v1','job_id':c.RUN,
                'run_id':c.RUN,'site':c.SITE,'stream_id':c.STREAM,'at_utc':c.now(),'result':c.safe_execute_metadata(raw)})
            receipt=c.validate_execute(raw,['vs_catpick_syn','vs_suggest_miss','vs_catpick_pop'])
            report.update(transaction_committed=True,transaction_id=receipt['transaction_id'],backups=receipt['backups'],statements=receipt['statements'])
            owned=c.read_owned(api,report,scope)
            c.need(all(len(owned[k])==1 for k in ('guard_synonym','miss','popular')) and owned['miss_synonym']==[], 'seed_own_readback_counts_invalid')
            report['objects']={k:owned[k][0] for k in ('guard_synonym','miss','popular')}
            # Validate receipt's proposed final shape only after recording the actual readback.
            prospective=dict(report,status='seed_committed_verified',dictionary_create_allowed=True)
            objects=c.exact_seed(prospective,scope)
            c.need(objects['guard_synonym']['id']==receipt['statements'][0]['last_insert_id']
                   and objects['miss']['id']==receipt['statements'][1]['last_insert_id']
                   and objects['popular']['pos']==pos,'seed_auto_id_or_position_mismatch')
            after=c.manual_popular(api,report)
            expected=sorted(report['baseline_popular']+[{'cat_id':scope['category']['id'],'pos':pos}],key=lambda x:(x['pos'],x['cat_id']))
            report['manual_popular_after']=after
            c.need(after==expected,'parallel_popular_drift_requires_review')
            report['status']='seed_committed_verified';report['dictionary_create_allowed']=True
        except Exception as exc:
            report['status']='seed_write_outcome_requires_review' if attempted else 'seed_blocked_before_DML'
            report['dictionary_create_allowed']=False
            report['error_code']=str(exc) if c and isinstance(exc,c.Stop) else 'worker_or_SDK_exception'
            if not (c and isinstance(exc,c.Stop)):report['error_type']=type(exc).__name__
            if attempted and c and api and scope:
                try:report['reconciliation_own_readback']=c.read_owned(api,report,scope)
                except Exception as read_error:report['reconciliation_error_type']=type(read_error).__name__
    report['finished_at_utc']=datetime.now(timezone.utc).isoformat()
    if out is not None and c:c.save_new(out/REPORT,report)
    print(json.dumps({'status':report['status'],'report':REPORT if out is not None else None,'dictionary_create_allowed':report['dictionary_create_allowed']}))
    return 0 if report['status']=='seed_committed_verified' else 2

if __name__=='__main__':
    try:code=main()
    except Exception:
        print(json.dumps({'status':'seed_unconfirmed','error_code':'report_unavailable_no_retry'}));code=2
    raise SystemExit(code)
