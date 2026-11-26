"""AP107 cleanup after verified UI acceptance: exact owned inactive rows only.
No ordinary success receipt -> no DML. No retries or whole-table restore.
"""
import contextlib
import hashlib
import io
import json
import os
import time
import types
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

COMMON_SHA = '27e8abd2ea65e84e422012733f8ebd4381c608570b4938afb73b64f0f138a268'
JOB = 'c044e33b6c714f11ae7b105a054c6a4f'
PRIOR_JOB = '2f793dce42ae43adace760d71fb6f553'
PRIOR_FAILURE_SHA = '5d84ba013b08f1258eca07f1257edc686a0520fe8b0b57d38eff6beb036c895f'
PRIOR_FAILURE_SIZE = 3296
REPORT = 'ap107_owned_cleanup.json'

class Discard(io.TextIOBase):
    def write(self,value): return len(value)


def load_common():
    inp=Path(os.environ.get('CLOUD_AGENT_INPUT_DIR',''));path=inp/'ap107_db_common.py'
    if not inp.is_absolute() or not path.is_file() or path.is_symlink():raise RuntimeError('common_unavailable')
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=COMMON_SHA:raise RuntimeError('common_pin_mismatch')
    module=types.ModuleType('ap107_db_common')
    exec(compile(data,'ap107_db_common.py','exec'),module.__dict__)
    return module


def baseline_subset(c,baseline,current):
    c.need(type(baseline) is list and len(baseline)<=11 and all(type(r) is dict and set(r)=={'cat_id','pos'} for r in baseline),
           'baseline_popular_shape_invalid')
    wanted=[{'cat_id':c.integer(r['cat_id']),'pos':c.integer(r['pos'])} for r in baseline]
    c.need(len({r['cat_id'] for r in wanted})==len(wanted),'baseline_popular_duplicate')
    c.need(all(r in current for r in wanted),'baseline_popular_drift_requires_review')
    return [r for r in current if r not in wanted]



def prior_no_dml_gate(c,inp,execution,scope,final,baseline,report):
    descriptor=execution.get('prior_cleanup_evidence')
    c.need(type(descriptor) is dict and descriptor.get('input_name')=='ap107_cleanup_prior_no_dml.json'
           and descriptor.get('sha256')==PRIOR_FAILURE_SHA and descriptor.get('size_bytes')==PRIOR_FAILURE_SIZE,
           'prior_cleanup_failure_descriptor_invalid')
    prior=json.loads(c.load_pinned(inp,descriptor))
    c.need(prior.get('schema')=='viksale-ap107-owned-cleanup/v1' and prior.get('job_id')==PRIOR_JOB
           and prior.get('run_id')==c.RUN and prior.get('site')==c.SITE and prior.get('stream_id')==c.STREAM
           and prior.get('status')=='cleanup_blocked_before_DML' and prior.get('error_code')=='target_schema_drift',
           'prior_cleanup_failure_identity_unconfirmed')
    c.need(type(prior.get('db_execute_calls')) is int and prior['db_execute_calls']==0
           and prior.get('transaction_committed') is False and prior.get('site_file_writes')==0
           and prior.get('only_own_inactive_rows_deleted') is False and prior.get('public_api_gets')==0,
           'prior_cleanup_may_have_written_no_retry')
    c.need(prior.get('input_evidence')=={k:execution[k] for k in ('seed_evidence','live_evidence')}
           and prior.get('expected_final_objects')==final and prior.get('baseline_popular')==baseline,
           'prior_cleanup_lineage_or_expected_identities_changed')
    report['prior_cleanup_no_dml']={'job_id':PRIOR_JOB,'size_bytes':PRIOR_FAILURE_SIZE,'sha256':PRIOR_FAILURE_SHA,
        'zero_db_execute_calls':True,'transaction_not_committed':True,'expected_identities_match':True,
        'seed_live_lineage_unchanged':True,'fresh_exact_owned_readback_still_required':True}


def load_receipts(c,inp,scope,report):
    path=inp/'cleanup_execution.json'
    c.need(path.is_file() and not path.is_symlink() and path.stat().st_size<=8192,'execution_input_invalid')
    execution=json.loads(path.read_bytes())
    c.need(execution.get('schema')=='viksale-ap107-cleanup-execution/v1' and execution.get('job_id')==JOB
           and execution.get('run_id')==c.RUN,'execution_scope_invalid')
    seed=json.loads(c.load_pinned(inp,execution['seed_evidence']))
    initial=c.exact_seed(seed,scope)
    live=json.loads(c.load_pinned(inp,execution['live_evidence']))
    c.need(live.get('schema')=='viksale-ap107-live-crud/v1' and live.get('status')=='live_crud_verified'
           and live.get('job_id')==scope['live_job_id'] and live.get('run_id')==c.RUN
           and live.get('site')==c.SITE and live.get('stream_id')==c.STREAM
           and live.get('cleanup_allowed') is True and live.get('public_synthetic_absent') is True,'live_acceptance_unconfirmed')
    obj=live.get('objects')
    c.need(type(obj) is dict and set(obj)=={'guard_synonym','miss_synonym','miss','popular'} and obj['popular'] is None,
           'live_objects_shape_invalid')
    final={'guard_synonym':c.row_normalize('vs_catpick_syn',obj['guard_synonym']),
           'miss_synonym':c.row_normalize('vs_catpick_syn',obj['miss_synonym']),
           'miss':c.row_normalize('vs_suggest_miss',obj['miss']),'popular':None}
    c.need(final['guard_synonym']==initial['guard_synonym'],'guard_identity_or_state_changed')
    expected_miss=dict(initial['miss'],status='done')
    c.need(final['miss']==expected_miss,'miss_immutable_fields_or_final_state_changed')
    new=final['miss_synonym']
    c.need(new['id']!=initial['guard_synonym']['id'] and new['word']==scope['miss_word'] and new['cat_id']==scope['category']['id']
           and new['active']==0 and new['from_miss']==initial['miss']['id'] and type(new['added_by']) is int and new['added_by']>0,
           'from_miss_synonym_identity_or_state_invalid')
    baseline=seed.get('baseline_popular')
    c.need(live.get('baseline_popular')==baseline,'live_baseline_mismatch')
    actual=live.get('manual_popular_after')
    c.need(type(actual) is list and all(type(r) is dict and set(r)=={'cat_id','pos'} for r in actual),'live_popular_shape_invalid')
    c.need(all(r['cat_id']!=scope['category']['id'] for r in actual),'own_popular_not_absent_in_live_receipt')
    baseline_subset(c,baseline,actual)
    report['input_evidence']={k:execution[k] for k in ('seed_evidence','live_evidence')}
    report['seed_transaction_id']=seed.get('transaction_id')
    report['baseline_popular']=baseline
    report['expected_final_objects']=final
    report['live_public_absence_verified_at_utc']=live.get('finished_at_utc')
    prior_no_dml_gate(c,inp,execution,scope,final,baseline,report)
    return final,baseline


def current_exact(c,api,scope,report,final):
    owned=c.read_owned(api,report,scope)
    report['before_objects']=owned
    c.need(owned['popular']==[],'own_popular_reappeared_do_not_delete')
    for key in ('guard_synonym','miss_synonym','miss'):
        c.need(owned[key]==[final[key]],'own_row_drift_requires_review')
    extra=c.one(api,report,'SELECT COUNT(*) AS n FROM vs_suggest_miss WHERE set_code = ? AND q_norm = ?',
                [scope['set_code'],scope['guard_word']])
    c.need(c.integer(extra['n'])==0,'unexpected_owned_guard_miss_requires_review')
    report['guard_miss_absent']=True


def statements_for(final):
    guard,child,miss=final['guard_synonym'],final['miss_synonym'],final['miss']
    return [
      {'sql':'DELETE FROM vs_catpick_syn WHERE id = ? AND word = ? AND cat_id = ? AND active = 0 AND from_miss IS NULL AND added_by IS NULL AND created_at = ?',
       'params':[guard['id'],guard['word'],guard['cat_id'],guard['created_at']]},
      {'sql':'DELETE FROM vs_catpick_syn WHERE id = ? AND word = ? AND cat_id = ? AND active = 0 AND from_miss = ? AND added_by = ? AND created_at = ?',
       'params':[child['id'],child['word'],child['cat_id'],child['from_miss'],child['added_by'],child['created_at']]},
      {'sql':"DELETE FROM vs_suggest_miss WHERE id = ? AND set_code = ? AND q_norm = ? AND cnt = 1 AND status = 'done' AND sug_targets IS NULL AND sug_at IS NULL AND first_at = ? AND last_at = ?",
       'params':[miss['id'],miss['set_code'],miss['q_norm'],miss['first_at'],miss['last_at']]}
    ]



def final_public_readback(c,scope,report):
    """One anonymous, bounded public GET after confirmed deletion; never retry DML."""
    import requests
    result=report['final_public']={'http_200':False,'expected_route':False,'json_content_type':False,
        'flat_payload_confirmed':False,'synthetic_guard_absent':False,'synthetic_miss_absent':False,
        'anonymous_request':True,'redirects_allowed':False,'raw_payload_exported':False}
    report['public_api_gets']=1
    started=time.monotonic()
    with requests.Session() as session:
        session.trust_env=False
        with session.get(c.SITE+'/api/v7/cats',allow_redirects=False,stream=True,
                         timeout=(10,20),headers={'Cache-Control':'no-cache','Accept':'application/json'}) as response:
            url=urlsplit(response.url)
            result['http_200']=response.status_code==200
            result['expected_route']=(url.scheme=='https' and url.netloc=='cc131013.tw1.ru'
                and url.path=='/api/v7/cats' and not url.query and not url.fragment)
            result['json_content_type']=response.headers.get('Content-Type','').split(';',1)[0].strip().lower()=='application/json'
            c.need(result['http_200'] and result['expected_route'] and result['json_content_type'],'public_route_or_response_unconfirmed')
            body=bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                c.need(time.monotonic()-started<30,'public_read_deadline_exceeded')
                body.extend(chunk)
                c.need(len(body)<=2*1024*1024,'public_response_over_limit')
            c.need(time.monotonic()-started<30,'public_read_deadline_exceeded')
            payload=json.loads(body.decode('utf-8'))
    c.need(type(payload) is dict and set(payload)=={'n','syn','pop','base','v'}
        and type(payload['n']) is list and 0<len(payload['n'])<=20000
        and type(payload['syn']) is dict and len(payload['syn'])<=20000
        and type(payload['pop']) is list and len(payload['pop'])<=12
        and type(payload['base']) is str and type(payload['v']) is str and bool(payload['v']),
        'public_flat_payload_shape_invalid')
    nodes=payload['n']
    c.need(all(type(n) is list and len(n)==5 and type(n[0]) is int and n[0]>0
        and type(n[1]) is int and n[1]>=0 and type(n[2]) is str and type(n[3]) is str
        and (type(n[4]) is str or type(n[4]) is int and n[4]==0) for n in nodes),'public_node_shape_invalid')
    ids={n[0] for n in nodes}
    c.need(len(ids)==len(nodes) and scope['category']['id'] in ids,'public_category_set_invalid')
    c.need(all(type(k) is str and type(v) is list and all(type(i) is int and i in ids for i in v)
        for k,v in payload['syn'].items()) and all(type(i) is int and i in ids for i in payload['pop']),
        'public_mapping_shape_invalid')
    result.update(flat_payload_confirmed=True,category_count=len(nodes),synonym_word_count=len(payload['syn']),
        popular_count=len(payload['pop']),synthetic_guard_absent=scope['guard_word'] not in payload['syn'],
        synthetic_miss_absent=scope['miss_word'] not in payload['syn'])
    c.need(result['synthetic_guard_absent'] and result['synthetic_miss_absent'],'public_synthetic_mapping_remains')
    report['public_synthetic_absent']=True
    report['final_public_verified_at_utc']=c.now()


def main():
    c=None;out=None;api=None;scope=None;attempted=False
    report={'schema':'viksale-ap107-owned-cleanup/v1','status':'started','started_at_utc':datetime.now(timezone.utc).isoformat(),
        'job_id':JOB,'run_id':'c59ecdf2e9e9423e8987933fa073080c','site':'https://cc131013.tw1.ru','stream_id':'stream_224b355297',
        'select_queries':0,'transaction_committed':False,'db_execute_calls':0,'site_file_writes':0,
        'browser_started':False,'automatic_retry':False,'audit_deleted':False,'backups_retained':True,
        'raw_real_searches_exported':False,'credentials_or_cookies_read':False,
        'baseline_popular_restored_by_write':False,'only_own_inactive_rows_deleted':False,
        'public_api_gets':0,'public_synthetic_absent':False}
    with contextlib.redirect_stdout(Discard()),contextlib.redirect_stderr(Discard()):
        try:
            c=load_common();inp,out,scope=c.context(JOB)
            for name in (REPORT,'ap107_cleanup_attempt.json','ap107_cleanup_handler_receipt.json'):
                c.need(not (out/name).exists(),'cleanup_artifact_already_exists')
            final,baseline=load_receipts(c,inp,scope,report)
            import sbx
            api=sbx.files_v2
            c.database_gate(api,scope,report)
            c.source_gate(api,scope,report,dictionary_present=True)
            current_exact(c,api,scope,report,final)
            before_popular=c.manual_popular(api,report)
            report['manual_popular_before_cleanup']=before_popular
            c.need(all(r['cat_id']!=scope['category']['id'] for r in before_popular),'own_popular_reappeared_before_DML')
            report['additional_popular_before_cleanup']=baseline_subset(c,baseline,before_popular)
            rows=statements_for(final)
            c.save_new(out/'ap107_cleanup_attempt.json',{'schema':'viksale-ap107-db-attempt/v1','job_id':JOB,'run_id':c.RUN,
                'site':c.SITE,'stream_id':c.STREAM,'at_utc':c.now(),'automatic_retry':False,'handler_full_backups_required':True,
                'statements':rows,'expected_final_objects':final,'baseline_popular':baseline,
                'manual_popular_before_cleanup':before_popular,'live_public_absence_verified':True})
            attempted=True;report['db_execute_calls']=1
            raw=api.db_execute(rows)
            c.save_new(out/'ap107_cleanup_handler_receipt.json',{'schema':'viksale-ap107-db-handler-receipt/v1','job_id':JOB,
                'run_id':c.RUN,'site':c.SITE,'stream_id':c.STREAM,'at_utc':c.now(),'result':c.safe_execute_metadata(raw)})
            receipt=c.validate_execute(raw,['vs_catpick_syn','vs_catpick_syn','vs_suggest_miss'])
            report.update(transaction_committed=True,transaction_id=receipt['transaction_id'],backups=receipt['backups'],statements=receipt['statements'])
            after=c.read_owned(api,report,scope)
            report['after_objects']=after
            c.need(all(rows==[] for rows in after.values()),'owned_rows_remain_after_cleanup')
            extra=c.one(api,report,'SELECT COUNT(*) AS n FROM vs_suggest_miss WHERE set_code = ? AND q_norm = ?',
                        [scope['set_code'],scope['guard_word']])
            c.need(c.integer(extra['n'])==0,'unexpected_owned_guard_miss_after_cleanup')
            actual=c.manual_popular(api,report)
            report['manual_popular_after_cleanup']=actual
            c.need(all(r['cat_id']!=scope['category']['id'] for r in actual),'own_popular_reappeared_after_DML')
            report['additional_popular_after_cleanup']=baseline_subset(c,baseline,actual)
            report['concurrent_popular_changed_during_cleanup']=actual!=before_popular
            report['only_own_inactive_rows_deleted']=True
            report['own_objects_absent']=True
            # DB deletion is known complete here. A public GET failure must never
            # be confused with permission to repeat the DELETE transaction.
            report['status']='cleanup_committed_public_unconfirmed'
            try:
                final_public_readback(c,scope,report)
                report['status']='cleanup_committed_verified'
            except Exception as public_error:
                report['public_error_code']=str(public_error) if isinstance(public_error,c.Stop) else 'public_read_or_parse_failed'
                if not isinstance(public_error,c.Stop):report['public_error_type']=type(public_error).__name__
                report['delete_retry_allowed']=False
        except Exception as exc:
            report['status']='cleanup_write_outcome_requires_review' if attempted else 'cleanup_blocked_before_DML'
            report['error_code']=str(exc) if c and isinstance(exc,c.Stop) else 'worker_or_SDK_exception'
            if not (c and isinstance(exc,c.Stop)):report['error_type']=type(exc).__name__
            if attempted and c and api and scope:
                try:report['reconciliation_own_readback']=c.read_owned(api,report,scope)
                except Exception as read_error:report['reconciliation_error_type']=type(read_error).__name__
    report['finished_at_utc']=datetime.now(timezone.utc).isoformat()
    if out is not None and c:c.save_new(out/REPORT,report)
    print(json.dumps({'status':report['status'],'report':REPORT if out is not None else None,'own_objects_absent':report.get('own_objects_absent',False)}))
    return 0 if report['status']=='cleanup_committed_verified' else 2

if __name__=='__main__':
    try:code=main()
    except Exception:
        print(json.dumps({'status':'cleanup_unconfirmed','error_code':'report_unavailable_no_retry'}));code=2
    raise SystemExit(code)
