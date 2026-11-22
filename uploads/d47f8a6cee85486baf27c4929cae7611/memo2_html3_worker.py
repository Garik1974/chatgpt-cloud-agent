"""One bounded child: separately named memo2 observation plus passive HTML facts."""
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import stat
import sys
import time

MEMO_SHA='001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0'
AUTH_SHA='4aad89ef11db870db97d0e20e9479dfc37cb96f619a98dc930d888cc9ad1710e'
ROOT=r'C:\Users\igor_\Desktop\ЛК ВикСейл — для Виктора (GPT)'
PREFIX='external_assets/ЛК ВикСейл — для Виктора (GPT)/'
MAX_INPUT=2*1024*1024
MAX_SOURCE=1024*1024
MAX_RESULT=8*1024*1024


def require(ok,code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def identity(s):
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_mode,getattr(s,'st_file_attributes',0))


def guarded_read(path,limit):
    for current in (path,*path.parents):
        s=current.lstat()
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400,'html3_worker_reparse_path')
    before=path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_size<limit,'html3_worker_file_bound')
    with path.open('rb') as f:
        opened=os.fstat(f.fileno())
        require(identity(opened)[:4]==identity(before)[:4] and stat.S_ISREG(opened.st_mode),
                'html3_worker_open_race')
        raw=f.read(limit+1)
        closed=os.fstat(f.fileno())
        require(identity(closed)[:4]==identity(before)[:4] and stat.S_ISREG(closed.st_mode),
                'html3_worker_read_race')
    for current in (path,*path.parents):
        s=current.lstat()
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400,
                'html3_worker_reparse_path_after')
    require(identity(path.lstat())==identity(before) and len(raw)==before.st_size,'html3_worker_path_race')
    return before,raw


def run(incoming,plan_sha,index):
    unused,raw=guarded_read(incoming/'plan.json',MAX_INPUT)
    require(sha(raw)==plan_sha,'html3_worker_plan_pin')
    plan=json.loads(raw)
    require(plan['schema']=='online-store-memo2-html3-semantic-plan/v1','html3_worker_plan_schema')
    require(plan['read_only'] is True and plan['transfer_allowed'] is False,'html3_worker_read_only_contract')
    values={}
    for name,pin in plan['input_pins'].items():
        require(re.fullmatch(r'[a-z][a-z0-9_]*\.(?:py|json)',name),'html3_worker_input_name')
        unused,value=guarded_read(incoming/name,MAX_INPUT)
        require(len(value)==pin['size_bytes'] and sha(value)==pin['sha256'],'html3_worker_input_pin')
        values[name]=value
    require(sha(values['scan_secrets_v3_memo2.py'])==MEMO_SHA and
            sha(values['external_authorized_382_paths.json'])==AUTH_SHA,'html3_worker_frozen_pins')
    records=json.loads(values['html3_records.json'])
    require(len(records)==3 and sha(canonical(records))==plan['record_set_sha256'],'html3_worker_records_pin')
    require(index in range(3),'html3_worker_index')
    row=records[index]
    authorization=json.loads(values['external_authorized_382_paths.json'])
    require(len(authorization)==382,'html3_worker_authorization_count')
    exact=next((x for x in authorization if x['repository_path']==row['repository_path']),None)
    require(exact is not None and all(row[k]==v for k,v in exact.items()),'html3_worker_authorized_six_pins')
    relative=row['repository_path'][len(PREFIX):]
    require(row['repository_path'].startswith(PREFIX) and row['source_path']==ntpath.join(ROOT,*relative.split('/'))
            and row['repository_path'].endswith('.html'),'html3_worker_source_mapping')
    namespaces={}
    for name in ('scan_secrets_v3_memo2.py','memo2_semantic_trace.py','followup_predicates.py',
                 'native_html_owners.py','memo2_html3_facts.py','memo2_resume_validation.py',
                 'memo2_html3_evidence.py'):
        ns={'__name__':'pinned_html3_'+name.replace('.','_')}
        exec(compile(values[name].decode('utf-8'),name,'exec'),ns)
        namespaces[name]=ns
    memo=namespaces['scan_secrets_v3_memo2.py']
    observer=namespaces['memo2_semantic_trace.py']
    predicates=namespaces['followup_predicates.py']
    parser=namespaces['native_html_owners.py']
    facts=namespaces['memo2_html3_facts.py']
    require(memo['VERSION']=='stage1-secret-gate/3-candidates-memo2','html3_worker_scanner_identity')
    evidence=namespaces['memo2_html3_evidence.py']['validate'](
        json.loads(values['memo2_equivalence_context.json']),json.loads(values['memo2_resume_evidence.json']),
        namespaces['memo2_resume_validation.py'],records)
    tests={'predicates':predicates['self_test'](memo),'native_html':facts['self_test'](memo,predicates,parser),
           'observer':observer['self_test'](memo)}
    path=Path(row['source_path'])
    before,source=guarded_read(path,MAX_SOURCE)
    require(len(source)==row['size_bytes'] and str(before.st_mtime_ns)==row['mtime_ns']
            and sha(source)==row['sha256'] and
            hashlib.sha1(b'blob '+str(len(source)).encode('ascii')+b'\0'+source).hexdigest()==row['git_blob_sha1'],
            'html3_worker_source_pin')
    started=time.monotonic()
    trace=observer['trace_memo2'](row['repository_path'],source,memo,
        {'count':row['expected_finding_count'],'ordered_sha256':row['expected_ordered_digest'],
         'multiset_sha256':row['expected_multiset_digest']})
    trace_seconds=round(time.monotonic()-started,6)
    observed=facts['analyze'](row['repository_path'],source,trace,memo,predicates,parser,row)
    after,again=guarded_read(path,MAX_SOURCE)
    require(identity(before)==identity(after) and sha(again)==row['sha256'],'html3_worker_source_changed_after')
    observed.update({'status':'completed_still_held','source_before_after_verified':True,
        'source_git_blob_sha1':row['git_blob_sha1'],'source_mtime_ns':row['mtime_ns'],
        'memo2_trace_seconds':trace_seconds,'synthetic_self_tests':tests,
        'validated_prior_evidence':evidence,
        'other_frozen_gates_repeated_this_job':False,
        'other_gates_prior_exact_hash_evidence_reused':True,
        'source_payload_written_to_disk':False,'source_files_modified':False,
        'network_operations':0,'target_written':False,'transfer_approved':False})
    return observed


def main():
    require(os.name=='nt' and len(sys.argv)==5,'html3_worker_runtime_or_arguments')
    incoming=Path(sys.argv[1]);plan_sha=sys.argv[2];index=int(sys.argv[3]);output=Path(sys.argv[4])
    require(incoming.is_absolute() and output.is_absolute() and output.name=='result.json',
            'html3_worker_owned_paths')
    require(re.fullmatch('[a-f0-9]{64}',plan_sha),'html3_worker_plan_hash_shape')
    require(output.parent.is_dir() and not output.exists(),'html3_worker_output_not_empty')
    require(not ntpath.normcase(str(output)).startswith(ntpath.normcase(ROOT)+'\\'),
            'html3_worker_output_source_overlap')
    try:
        result=run(incoming,plan_sha,index)
    except Exception as exc:
        code=str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_0-9]{1,100}',str(exc)) else 'html3_worker_failed'
        result={'status':'failed_still_held','error_code':code,'error_type':type(exc).__name__,
                'transfer_approved':False,'source_values_output':False}
    raw=canonical(result)+b'\n'
    require(len(raw)<MAX_RESULT,'html3_worker_result_bound')
    with output.open('xb') as handle:
        handle.write(raw)
    return 0 if result['status']=='completed_still_held' else 2


if __name__=='__main__':
    raise SystemExit(main())
