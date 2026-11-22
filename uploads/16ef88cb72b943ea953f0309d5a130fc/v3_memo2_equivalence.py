"""Pure comparison support for separately named V3 candidate-memo diagnostic.

This module performs no filesystem, subprocess or network operations. The caller
must pin the two reviewed scanner byte strings and run this helper in a bounded
worker with exact-source admission and fresh before/after source hashes.
It never returns raw source, literal values, or hashes of individual values.
"""
import collections
import hashlib
import json
import time

BASE_SHA256 = 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab'
MEMO_SHA256 = '001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0'
BASE_VERSION = 'stage1-secret-gate/3'
MEMO_VERSION = 'stage1-secret-gate/3-candidates-memo2'


def require(condition,code):
    if not condition:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def load_scanners(base_bytes,memo_bytes):
    namespaces = []
    for label,raw,digest,version in (
        ('frozen_v3',base_bytes,BASE_SHA256,BASE_VERSION),
        ('candidate_memo_v3',memo_bytes,MEMO_SHA256,MEMO_VERSION),
    ):
        require(isinstance(raw,bytes) and hashlib.sha256(raw).hexdigest() == digest,'scanner_input_pin_invalid')
        namespace = {'__name__':'reviewed_equivalence_'+label}
        exec(compile(raw.decode('utf-8'),label+'.py','exec'),namespace)
        require(namespace['VERSION'] == version,'scanner_version_identity_invalid')
        namespaces.append(namespace)
    require(namespaces[1]['BASE_SCANNER_SHA256'] == BASE_SHA256
            and namespaces[1]['MAX_CANDIDATE_MEMO_STATES'] == 65536,'memo_candidate_contract_changed')
    return tuple(namespaces)


def compare_lists(baseline,candidate):
    require(isinstance(baseline,list) and isinstance(candidate,list)
            and all(isinstance(item,dict) for item in baseline+candidate),'finding_result_type_invalid')
    first,second = canonical(baseline),canonical(candidate)
    first_multiset = collections.Counter(canonical(item) for item in baseline)
    second_multiset = collections.Counter(canonical(item) for item in candidate)
    return {'full_ordered_finding_lists_equal':first == second,
        'full_finding_multisets_equal':first_multiset == second_multiset,
        'baseline_finding_count':len(baseline),'candidate_finding_count':len(candidate),
        'baseline_metadata_list_sha256':hashlib.sha256(first).hexdigest(),
        'candidate_metadata_list_sha256':hashlib.sha256(second).hexdigest(),
        'all_original_finding_fields_compared':True,'source_values_returned':False,
        'individual_value_hashes_returned':False,'transfer_approved':False}


def compare_on_bytes(path,raw,namespaces):
    require(isinstance(path,str) and isinstance(raw,bytes),'comparison_input_type_invalid')
    before = hashlib.sha256(raw).digest()
    start = time.monotonic()
    baseline = namespaces[0]['scan_secrets_v3'](path,raw)
    baseline_seconds = time.monotonic()-start
    start = time.monotonic()
    candidate = namespaces[1]['scan_secrets_v3'](path,raw)
    candidate_seconds = time.monotonic()-start
    require(hashlib.sha256(raw).digest() == before,'in_memory_source_bytes_changed')
    report = compare_lists(baseline,candidate)
    report.update(baseline_seconds=round(baseline_seconds,6),candidate_seconds=round(candidate_seconds,6),
                  optimized_scanner_version=MEMO_VERSION,unchanged_frozen_scan_claimed=False)
    return report,baseline


def fixtures():
    base = 'synthetic_review/'
    yield 'repeated_identical_recursive_state',base+'repeat.php',(
        "function sample(){return 'SyntheticLiteralOnly';}\n"
        "$password=sample()+sample()+sample();\n").encode()
    yield 'bindings_change_between_outer_invocations',base+'rebind.php',(
        "function sample(){return $holder;}\n"
        "$holder='SyntheticFirst';$password=sample();\n"
        "$holder='SyntheticSecond';$password=sample();\n").encode()
    yield 'define_changes_between_outer_invocations',base+'define.php',(
        "define('FIXTURE_VALUE','SyntheticFirst');$password=FIXTURE_VALUE;\n"
        "define('FIXTURE_VALUE','SyntheticSecond');$password=FIXTURE_VALUE;\n").encode()
    yield 'binding_cycle_terminates',base+'cycle.php',b"$a=$b;$b=$a;$password=$a;\n"
    pieces = ["function f%d(){return f%d()+f%d();}\n" % (i,i+1,i+1) for i in range(8)]
    pieces += ["function f8(){return 'SyntheticTerminal';}\n","$password=f0()+f0();\n"]
    yield 'resolved_depth_limit_and_repeated_functions',base+'depth.php',''.join(pieces).encode()
    yield 'first_seen_metadata_sink_argument_and_field',base+'sink.php',(
        "function sample(){return 'SyntheticLiteralOnly';}\n"
        "mysqli_connect('host','user',sample());openssl_encrypt('data','cipher',sample());\n").encode()
    yield 'environment_and_random_arguments_excluded',base+'environment.php',(
        "$secret=getenv('NOT_A_SECRET_NAME');$key=random_bytes(32);"
        "$password=getenv('PUBLIC_SETTING') ?: 'SyntheticFallback';\n").encode()
    yield 'comment_surface_and_non_source_order',base+'comment.php',(
        "/* $password='SyntheticComment'; */\n$password='SyntheticLive';\n").encode()
    yield 'findings_limit_exact_seen_count',base+'limit.php',''.join(
        "$password_%d='SyntheticLiteral';\n" % i for i in range(600)).encode()


def self_test(namespaces):
    reports = []
    for label,path,raw in fixtures():
        report,baseline = compare_on_bytes(path,raw,namespaces)
        require(report['full_ordered_finding_lists_equal'] and report['full_finding_multisets_equal'],
                'synthetic_equivalence_failed')
        if label in {'bindings_change_between_outer_invocations','define_changes_between_outer_invocations'}:
            require(len(baseline) >= 2,'rebinding_fixture_not_exercised')
        if label == 'comment_surface_and_non_source_order':
            require(any(item.get('surface') == 'comment' for item in baseline),'comment_fixture_not_exercised')
        if label == 'findings_limit_exact_seen_count':
            require(len(baseline) == 512 and baseline[-1].get('rule') == 'secret.v3.findings_limit'
                    and baseline[-1].get('count') == 89,'finding_limit_fixture_not_exercised')
        reports.append({'fixture':label,**report})
    return {'fixture_cases':len(reports),'reports':reports,'fixtures_are_synthetic_only':True,
            'all_ordered_lists_and_multisets_equal':True,'actual_source_comparison_performed':False}
