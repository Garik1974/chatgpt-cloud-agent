"""Bounded child for exact V3 equivalence diagnostics.

Only reviewed code modules and own metadata files are opened. Inspected source
bytes arrive through stdin and are never written to disk or stdout/stderr.
The caller enforces process deadlines. This worker never opens source paths,
starts another process, uses network, or creates a transfer allowance.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

CODE_PINS = {
    'sanitize_export.py': (39261,'ddb06d1747baba0ba4a3c289742894b2910ae53e5aca40c9b77a0a456ba983ae'),
    'sanitize_media_extended.py': (48956,'62c8d127c13d5f2a0929efc29b6e43f34fb73b05827d78b9c88b0d954f157bfe'),
    'scoped_scan_driver.py': (24073,'84879417ea751984a10f582d20bf8002b4d26cfd60c2a374ffae0c2cc94a5dba'),
    'additional_telemetry_gate.py': (8649,'2bc48b1829170a0b603939e9b608ee29fda5a90775ec5b0609e6c98a3cdc4f53'),
    'scan_secrets_v3.py': (35226,'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab'),
    'scan_secrets_v3_memo2.py': (36206,'001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0'),
    'v3_memo2_equivalence.py': (6521,'65bc889a8c8e854f9f3205f576b00146994cca21bbf40d31aac6aab3ecdf4e34'),
}
PREFIX = 'external_assets/ЛК ВикСейл — для Виктора (GPT)/'
MAX_SOURCE = 1024*1024
MAX_RESULT = 512*1024
V3_FIELDS = frozenset({'path','rule','severity','count','line','field_class','literal_length',
    'literal_values_omitted','literal_assignment_resolved','sink','argument','surface'})
ORIGINAL_OTHER_GATES = ('base_sanitize','extended_media_conditional','base_client_telemetry',
                        'additional_client_telemetry')


class WorkerValidation(ValueError):
    pass


def require(condition,code):
    if not condition:
        raise WorkerValidation(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def identity(meta):
    return meta.st_dev,meta.st_ino,meta.st_size,meta.st_mtime_ns


def no_reparse(path):
    for current in (path,*path.parents):
        meta = current.lstat()
        require(not stat.S_ISLNK(meta.st_mode) and not getattr(meta,'st_file_attributes',0)&0x400,
                'worker_reparse_path_forbidden')


def owned(path,root,directory=False):
    require(path.is_absolute(),'worker_path_not_absolute')
    no_reparse(path)
    require(path.resolve(strict=True) == path,'worker_path_not_canonical')
    require(path != root and path.is_relative_to(root),'worker_path_outside_owned_directory')
    require(path.is_dir() if directory else path.is_file(),'worker_path_type_invalid')


def read_owned(path,root,limit):
    owned(path,root)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 <= before.st_size < limit,'worker_file_extent_invalid')
    with path.open('rb') as handle:
        require(identity(os.fstat(handle.fileno())) == identity(before),'worker_file_open_race')
        raw = handle.read(before.st_size+1)
        require(identity(os.fstat(handle.fileno())) == identity(before),'worker_file_changed_during_read')
    no_reparse(path)
    require(identity(path.lstat()) == identity(before) and len(raw) == before.st_size,'worker_file_changed')
    return raw


def strict_json(raw):
    def pairs(items):
        result = {}
        for key,value in items:
            require(key not in result,'worker_duplicate_json_key')
            result[key] = value
        return result
    def constant(unused):
        raise ValueError('worker_non_finite_json')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=constant)


def load_modules(root):
    modules = {}
    for name,pin in CODE_PINS.items():
        raw = read_owned(root/name,root,2*1024*1024)
        require((len(raw),sha(raw)) == pin,'worker_code_pin_mismatch')
        module = {'__name__':'pinned_equivalence_'+name.replace('.','_')}
        exec(compile(raw.decode('utf-8'),name,'exec'),module)
        modules[name] = module
    require(modules['scan_secrets_v3.py']['VERSION'] == 'stage1-secret-gate/3'
            and modules['scan_secrets_v3_memo2.py']['VERSION'] == 'stage1-secret-gate/3-candidates-memo2'
            and modules['scan_secrets_v3_memo2.py']['BASE_SCANNER_SHA256'] == CODE_PINS['scan_secrets_v3.py'][1]
            and modules['scan_secrets_v3_memo2.py']['MAX_CANDIDATE_MEMO_STATES'] == 65536,
            'worker_scanner_contract_changed')
    return modules


def validate_v3_findings(findings,path):
    require(isinstance(findings,list) and len(findings) <= 512,'worker_v3_result_count_invalid')
    for finding in findings:
        require(isinstance(finding,dict) and set(finding) <= V3_FIELDS
                and finding.get('path') == path
                and isinstance(finding.get('rule'),str)
                and re.fullmatch(r'secret\.v3\.[a-z_]{1,100}',finding['rule'])
                and finding.get('severity') in {'info','review','block'},'worker_v3_output_schema_invalid')
        for key,value in finding.items():
            if key in {'count','line','literal_length','argument'}:
                require(type(value) is int and 0 <= value <= 100000000,'worker_v3_numeric_metadata_invalid')
            elif key in {'literal_values_omitted','literal_assignment_resolved'}:
                require(type(value) is bool,'worker_v3_boolean_metadata_invalid')
            elif key == 'surface':
                require(value == 'comment','worker_v3_surface_invalid')
            elif key in {'field_class','sink'}:
                require(isinstance(value,str) and re.fullmatch('[a-z_]{1,100}',value),
                        'worker_v3_fixed_label_invalid')
    return findings


def safe_other_findings(findings,path):
    require(isinstance(findings,list) and len(findings) <= 4096,'worker_other_findings_count_invalid')
    rows = []
    for finding in findings:
        require(isinstance(finding,dict),'worker_other_finding_type_invalid')
        rule = finding.get('rule')
        require(isinstance(rule,str) and re.fullmatch('[A-Za-z0-9_.-]{1,160}',rule),
                'worker_other_rule_invalid')
        row = {'path':path,'rule':rule}
        if finding.get('severity') in {'info','review','block'}:
            row['severity'] = finding['severity']
        for key in ('line','count','argument','literal_length'):
            value = finding.get(key)
            if type(value) is int and 0 <= value <= 100000000:
                row[key] = value
        rows.append(row)
    return rows


def multiset_sha(findings):
    counts = Counter(canonical(item).decode('utf-8') for item in findings)
    return sha(canonical(sorted(counts.items())))


def pipeline(path,raw,mode,modules):
    require(mode in {'baseline','memo'},'worker_mode_invalid')
    base,media,scope,extra = (modules[name] for name in ('sanitize_export.py',
        'sanitize_media_extended.py','scoped_scan_driver.py','additional_telemetry_gate.py'))
    times = {}
    started = time.monotonic()
    inspected,changes,old = base['sanitize_bytes'](path,raw)
    kind = base['_unreviewed_metadata_format'](path,raw)
    if kind in {'avif','svg','gif','mp4','iso_bmff'}:
        inspected,changes,found = media['sanitize_media_bytes'](path,raw)
        old = [finding for finding in old if finding['rule'] != 'metadata.format_review']+found
    require(isinstance(inspected,bytes) and len(inspected) < MAX_SOURCE,'worker_inspected_extent_invalid')
    times['frozen_preprocessing'] = round(time.monotonic()-started,6)
    scanner_name = 'scan_secrets_v3.py' if mode == 'baseline' else 'scan_secrets_v3_memo2.py'
    started = time.monotonic()
    modern = modules[scanner_name]['scan_secrets_v3'](path,inspected)
    times['v3_scanner'] = round(time.monotonic()-started,6)
    validate_v3_findings(modern,path)
    started = time.monotonic()
    telemetry = scope['client_telemetry_findings'](path,inspected,base)
    supplemental = extra['scan_client_telemetry_extra'](path,inspected,base)
    times['frozen_telemetry_gates'] = round(time.monotonic()-started,6)
    other = old+telemetry+supplemental
    full = old+modern+telemetry+supplemental
    return {'schema':'online-store-v3-equivalence-worker/v1','status':'completed',
        'mode':mode,'scanner_version':modules[scanner_name]['VERSION'],
        'scanner_sha256':CODE_PINS[scanner_name][1],
        'frozen_v3_completed':mode == 'baseline','separately_named_optimized_v3_completed':mode == 'memo',
        'source_size_bytes':len(raw),'source_sha256':sha(raw),
        'inspected_size_bytes':len(inspected),'inspected_sha256':sha(inspected),
        'in_memory_sanitizer_changed_bytes':inspected != raw,'sanitation_change_count':len(changes),
        'v3_findings':modern,'other_findings_safe_projection':safe_other_findings(other,path),
        'full_finding_count':len(full),'full_ordered_finding_metadata_sha256':sha(canonical(full)),
        'full_finding_multiset_metadata_sha256':multiset_sha(full),
        'other_finding_count':len(other),'other_ordered_finding_metadata_sha256':sha(canonical(other)),
        'other_finding_multiset_metadata_sha256':multiset_sha(other),
        'frozen_other_gates_completed':list(ORIGINAL_OTHER_GATES),'stage_seconds':times,
        'source_values_exported':False,'individual_value_hashes_exported':False,
        'project_code_executed':False,'source_payload_written_to_disk':False,
        'network_operations':0,'target_export_approved':False,'finding_waivers':0}


def write_result(directory,root,report):
    owned(directory,root,True)
    require(not list(directory.iterdir()),'worker_output_directory_not_empty')
    raw = canonical(report)+b'\n'
    require(len(raw) < MAX_RESULT,'worker_result_budget_exceeded')
    temp = directory/'result.json.next'
    with temp.open('xb') as handle:
        handle.write(raw)
    os.replace(temp,directory/'result.json')


def self_test(modules):
    helper = modules['v3_memo2_equivalence.py']
    scans = (modules['scan_secrets_v3.py'],modules['scan_secrets_v3_memo2.py'])
    result = helper['self_test'](scans)
    require(result['fixture_cases'] == 9 and result['all_ordered_lists_and_multisets_equal'],
            'worker_equivalence_fixtures_failed')
    path = PREFIX+'__synthetic_fixture_only__.html'
    raw = b'<script>var password="SyntheticFixtureOnly";</script>'
    first,second = pipeline(path,raw,'baseline',modules),pipeline(path,raw,'memo',modules)
    compared = helper['compare_lists'](first['v3_findings'],second['v3_findings'])
    require(compared['full_ordered_finding_lists_equal'] and compared['full_finding_multisets_equal']
            and first['full_ordered_finding_metadata_sha256'] == second['full_ordered_finding_metadata_sha256']
            and first['full_finding_multiset_metadata_sha256'] == second['full_finding_multiset_metadata_sha256'],
            'worker_pipeline_fixture_failed')
    stopped = False
    try:
        validate_v3_findings([{'path':path,'rule':'secret.v3.fixture','severity':'review',
                              'raw_value':'SyntheticFixtureOnly'}],path)
    except ValueError:
        stopped = True
    require(stopped,'worker_output_guard_fixture_failed')
    return {'schema':'online-store-v3-equivalence-worker-tests/v1','status':'completed',
        'equivalence_fixture_cases':9,'pipeline_fixture_cases':1,'output_guard_fixture_cases':1,
        'equivalence_results':result,'source_files_opened':0,'network_operations':0,
        'source_values_exported':False,'target_export_approved':False}


def main():
    root = Path(__file__).resolve(strict=True).parent
    no_reparse(root)
    modules = load_modules(root)
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == '--self-test':
        write_result(Path(args[1]),root,self_test(modules))
        return
    require(len(args) == 4 and args[0] in {'baseline','memo'},'worker_arguments_invalid')
    mode,spec_name,output_name,spec_sha = args
    spec_bytes = read_owned(Path(spec_name),root,16384)
    require(re.fullmatch('[a-f0-9]{64}',spec_sha) and sha(spec_bytes) == spec_sha,'worker_spec_pin_invalid')
    spec = strict_json(spec_bytes)
    require(set(spec) == {'candidate_index','repository_path','source_size_bytes','source_sha256',
        'source_git_blob_sha1','inspected_size_bytes','inspected_sha256'},'worker_spec_fields_invalid')
    require(type(spec['candidate_index']) is int and 1 <= spec['candidate_index'] <= 23
            and (spec['candidate_index'] < 23 or mode == 'memo'),'original_v3_retry_on_source23_forbidden')
    path = spec['repository_path']
    require(isinstance(path,str) and path.startswith(PREFIX) and path.endswith('.html')
            and not any(ord(c) < 32 or ord(c) == 127 for c in path),'worker_source_label_invalid')
    require(type(spec['source_size_bytes']) is int and 0 < spec['source_size_bytes'] < MAX_SOURCE
            and type(spec['inspected_size_bytes']) is int and 0 < spec['inspected_size_bytes'] < MAX_SOURCE,
            'worker_source_extent_invalid')
    for key,width in (('source_sha256',64),('source_git_blob_sha1',40),('inspected_sha256',64)):
        require(isinstance(spec[key],str) and re.fullmatch('[a-f0-9]{%d}'%width,spec[key]),'worker_source_digest_invalid')
    raw = sys.stdin.buffer.read(spec['source_size_bytes']+1)
    require(len(raw) == spec['source_size_bytes'] and sha(raw) == spec['source_sha256']
            and hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() == spec['source_git_blob_sha1'],
            'worker_stdin_source_pin_mismatch')
    report = pipeline(path,raw,mode,modules)
    require((report['inspected_size_bytes'],report['inspected_sha256']) ==
            (spec['inspected_size_bytes'],spec['inspected_sha256']),'worker_prior_inspected_pin_mismatch')
    report['candidate_index'] = spec['candidate_index']
    report['repository_path'] = path
    write_result(Path(output_name),root,report)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Only our own fixed validation codes may be recorded. No foreign
        # exception text, source snippet or command output is returned.
        try:
            root = Path(__file__).resolve(strict=True).parent
            args = sys.argv[1:]
            output = Path(args[1]) if len(args) == 2 and args[0] == '--self-test' else Path(args[2]) if len(args) == 4 else None
            if output is not None:
                code = str(exc) if type(exc) is WorkerValidation else 'worker_scanner_or_runtime_exception'
                require(re.fullmatch('[a-z][a-z0-9_]{0,99}',code),'worker_failure_code_invalid')
                write_result(output,root,{'schema':'online-store-v3-equivalence-worker/v1',
                    'status':'incomplete_held','error_code':code,'source_values_exported':False,
                    'project_code_executed':False,'target_export_approved':False})
        except Exception:
            pass
        raise SystemExit(1)
