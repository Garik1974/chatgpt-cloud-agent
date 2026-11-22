"""Bounded child-process profiler of the exact frozen V3 scanner.

Reads inspected bytes only from stdin. Never opens an original source path.
Only fixed scanner function names, scanner-code line numbers and integer counts
are exported. Any interruption is incomplete, held, and not a gate clearance.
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

V3_BYTES = 35226
V3_SHA256 = 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab'
SCANNER_FILENAME = 'pinned_profile_scan_secrets_v3.py'
MAX_SECONDS = 45
MAX_EVENTS = 8000000
MAX_CANDIDATE_CALLS = 50000
FUNCTIONS = frozenset(('_path','_protected','_decode','_expected_text','_words','_classify',
    '_unquote','_lex','_pairs','_name','_lhs','_expression_end','_arguments',
    '_literal_references','scan_secrets_v3','add','scan_segment','candidates'))


def require(condition, code):
    if not condition:
        raise ValueError(code)


def no_reparse(path):
    for current in (path,*path.parents):
        meta = current.lstat()
        require(not stat.S_ISLNK(meta.st_mode) and not getattr(meta,'st_file_attributes',0) & 0x400,
                'reparse_forbidden')


def write_metadata(directory, name, value, replace=False):
    raw = (json.dumps(value,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
    require(len(raw) < 128*1024,'metadata_budget_exceeded')
    no_reparse(directory)
    target = directory/name
    temporary = directory/(name+'.next')
    with temporary.open('xb') as handle:
        handle.write(raw)
    if target.exists():
        no_reparse(target)
        require(replace and stat.S_ISREG(target.lstat().st_mode),'unexpected_existing_metadata')
    os.replace(temporary,target)


class BudgetStop(Exception):
    pass


class Profile:
    def __init__(self,directory,max_line):
        self.directory,self.max_line = directory,max_line
        self.started = time.monotonic()
        self.last_saved = self.started
        self.events,self.candidate_calls = 0,0
        self.calls,self.lines = Counter(),Counter()
        self.last_function,self.last_line = 'not_started',0
        self.max_resolved_depth,self.max_expression_tokens = 0,0
        self.max_token_count,self.max_binding_count,self.max_named_functions = 0,0,0
        self.reason = None

    def metadata(self,phase):
        return {'schema':'online-store-frozen-v3-profile/v1','phase':phase,
            'scanner_sha256':V3_SHA256,'scanner_code_lines':self.max_line,
            'elapsed_seconds':round(time.monotonic()-self.started,6),
            'python_trace_events':self.events,'candidate_calls':self.candidate_calls,
            'function_call_counts':dict(sorted(self.calls.items())),
            'scanner_line_event_counts':{str(k):v for k,v in sorted(self.lines.items())},
            'last_observed_scanner_function':self.last_function,
            'last_observed_scanner_code_line':self.last_line,
            'maximum_candidate_resolution_depth':self.max_resolved_depth,
            'maximum_candidate_expression_token_span':self.max_expression_tokens,
            'maximum_lexed_tokens_observed':self.max_token_count,
            'maximum_bindings_observed':self.max_binding_count,
            'maximum_named_functions_observed':self.max_named_functions,
            'stop_reason':self.reason,'max_seconds':MAX_SECONDS,'max_trace_events':MAX_EVENTS,
            'max_candidate_calls':MAX_CANDIDATE_CALLS,
            'trace_counts_change_timing_not_scanner_source':True,
            'last_checkpoint_is_not_proof_of_exact_blocking_c_call':True,
            'source_values_or_individual_value_hashes_exported':False,
            'all_gates_repeated':False,'target_export_approved':False,'finding_waivers':0}

    def checkpoint(self,phase):
        write_metadata(self.directory,'profile_checkpoint.json',self.metadata(phase),replace=True)
        self.last_saved = time.monotonic()

    def context_sizes(self,frame):
        for unused in range(16):
            if frame is None:
                break
            if frame.f_code.co_filename == SCANNER_FILENAME and frame.f_code.co_name == 'scan_segment':
                values = frame.f_locals
                for name,attribute,kind in (('tokens','max_token_count',list),
                        ('bindings','max_binding_count',dict),('function_returns','max_named_functions',dict)):
                    value = values.get(name)
                    if isinstance(value,kind):
                        setattr(self,attribute,max(getattr(self,attribute),len(value)))
                break
            frame = frame.f_back

    def trace(self,frame,event,arg):
        if frame.f_code.co_filename != SCANNER_FILENAME:
            return None
        self.events += 1
        function = frame.f_code.co_name
        label = function if function in FUNCTIONS else 'comprehension_or_lambda' if function in {
            '<genexpr>','<listcomp>','<dictcomp>','<setcomp>','<lambda>'} else 'other_scanner_function'
        self.last_function,self.last_line = label,frame.f_lineno
        require(1 <= self.last_line <= self.max_line,'scanner_line_outside_pinned_code')
        if event == 'call':
            self.calls[label] += 1
            if function == 'candidates':
                self.candidate_calls += 1
                local = frame.f_locals
                resolved,left,right = local.get('resolved'),local.get('start'),local.get('end')
                if isinstance(resolved,tuple):
                    self.max_resolved_depth = max(self.max_resolved_depth,len(resolved))
                if type(left) is int and type(right) is int:
                    self.max_expression_tokens = max(self.max_expression_tokens,max(0,right-left))
                if self.candidate_calls > MAX_CANDIDATE_CALLS:
                    self.reason = 'candidate_call_budget_exceeded'
                    self.context_sizes(frame)
                    self.checkpoint('budget_stopping')
                    raise BudgetStop()
        elif event == 'line':
            self.lines[frame.f_lineno] += 1
        if self.events % 1024 == 0 or self.events >= MAX_EVENTS:
            now = time.monotonic()
            if now-self.last_saved >= 1:
                self.context_sizes(frame)
                self.checkpoint('running')
            if self.events >= MAX_EVENTS or now-self.started >= MAX_SECONDS:
                self.reason = 'python_event_budget_exceeded' if self.events >= MAX_EVENTS else 'scanner_time_budget_exceeded'
                self.context_sizes(frame)
                self.checkpoint('budget_stopping')
                raise BudgetStop()
        return self.trace


def main():
    require(len(sys.argv) == 6,'worker_arguments_invalid')
    v3_path,output = Path(sys.argv[1]),Path(sys.argv[2])
    repository_path = sys.argv[3]
    expected_size,expected_sha = int(sys.argv[4]),sys.argv[5]
    require(0 <= expected_size <= 1024*1024 and re.fullmatch('[a-f0-9]{64}',expected_sha),
            'worker_payload_identity_invalid')
    require(v3_path.is_absolute() and output.is_absolute() and output.is_dir(),'worker_paths_invalid')
    no_reparse(v3_path); no_reparse(output)
    meta = v3_path.lstat()
    require(stat.S_ISREG(meta.st_mode) and meta.st_size == V3_BYTES,'scanner_input_metadata_invalid')
    source = v3_path.read_bytes()
    require(len(source) == V3_BYTES and hashlib.sha256(source).hexdigest() == V3_SHA256,'scanner_input_hash_mismatch')
    raw = sys.stdin.buffer.read(expected_size+1)
    require(len(raw) == expected_size and hashlib.sha256(raw).hexdigest() == expected_sha,'stdin_identity_mismatch')
    namespace = {'__name__':'pinned_profile_v3'}
    exec(compile(source.decode('utf-8'),SCANNER_FILENAME,'exec'),namespace)
    profile = Profile(output,len(source.decode('utf-8').splitlines()))
    profile.checkpoint('before_scanner')
    normal = False
    findings = []
    error_class = None
    try:
        sys.settrace(profile.trace)
        findings = namespace['scan_secrets_v3'](repository_path,raw)
        normal = True
    except BudgetStop:
        pass
    except Exception as exc:
        error_class = type(exc).__name__ if type(exc).__name__ in {
            'ValueError','TypeError','UnicodeError','UnicodeDecodeError','RecursionError','MemoryError'} else 'scanner_error'
        profile.reason = 'scanner_exception'
    finally:
        sys.settrace(None)
    report = profile.metadata('completed' if normal else 'incomplete_held')
    report.update(scanner_completed_normally=normal,complete_finding_count=len(findings) if normal else None,
        complete_findings_by_severity={name:sum(f.get('severity') == name for f in findings)
                                     for name in ('block','review','info')} if normal else None,
        error_class=error_class,all_candidates_remain_held=True)
    write_metadata(output,'profile_final.json',report)
    profile.checkpoint('after_scanner')
    return 0



def self_test(directory):
    global MAX_EVENTS,MAX_CANDIDATE_CALLS
    require(directory.is_absolute() and directory.is_dir(),'self_test_directory_invalid')
    marker = 'FixtureMarkerDoNotExport'
    cases = (
        ('def scan_secrets_v3(path, raw):\n    n = 0\n    while n < 100000:\n        n += 1\n    return []\n',
         'scan_secrets_v3',1024,50000,'python_event_budget_exceeded'),
        ('def candidates(start, end, resolved=()):\n    marker = "FixtureMarkerDoNotExport"\n    return candidates(start, end, resolved + (0,))\n',
         'candidates',10000,4,'candidate_call_budget_exceeded'),
    )
    for number,(source,function,events,calls,reason) in enumerate(cases,1):
        MAX_EVENTS,MAX_CANDIDATE_CALLS = events,calls
        target = directory/('case_'+str(number))
        target.mkdir(exist_ok=False)
        namespace = {}
        exec(compile(source,SCANNER_FILENAME,'exec'),namespace)
        profile = Profile(target,len(source.splitlines()))
        stopped = False
        try:
            sys.settrace(profile.trace)
            namespace[function](marker,marker)
        except BudgetStop:
            stopped = True
        finally:
            sys.settrace(None)
        require(stopped and profile.reason == reason,'profile_self_test_budget_failed')
        metadata = profile.metadata('synthetic_check')
        require(marker not in json.dumps(metadata),'profile_self_test_output_failed')
        require(profile.calls.get(function,0) > 0 and profile.lines,'profile_self_test_counter_failed')
    return 0


if __name__ == '__main__':
    try:
        if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
            raise SystemExit(self_test(Path(sys.argv[2])))
        raise SystemExit(main())
    except Exception:
        # No raw error, traceback, stdin, source or scanner values go to streams.
        raise SystemExit(2)
