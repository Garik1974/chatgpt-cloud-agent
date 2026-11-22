"""One memo2 pass with call-only, bounded metadata anchors; no source I/O.

The caller must pin the exact memo2 source module before creating its namespace.
No scanner globals, bytecode, cache keys or source bytes are modified. A hook is
installed only when no trace/profile hook already exists. Every captured finding
must equal the scanner's returned ordered metadata and the supplied full digests.
Offsets refer to characters in the scanner's decoded text, not source byte offsets.
"""
import bisect
from collections import Counter
import hashlib
import json
import re
import sys
import types

SCANNER_SHA256 = '001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0'
VERSION = 'stage1-secret-gate/3-candidates-memo2'
RULES = frozenset('protected_path text_scan_limit text_encoding_or_binary_review github_token '
    'aws_access_key openai_key slack_token private_key url_embedded_password query_credential '
    'encoded_query_credential authorization_header cookie_header unterminated_comment '
    'regular_expression_requires_review heredoc_requires_native_token_review unterminated_literal '
    'token_budget_exceeded nesting_depth_requires_review expression_scan_limit reviewed_names_label '
    'literal_assignment secret_function_return sql_authentication_literal sql_sensitive_column_literal '
    'dsn_embedded_password define_literal environment_literal environment_static_expression '
    'environment_name_requires_review call_literal call_variadic_requires_review '
    'dynamic_source_requires_review unquoted_assignment'.split())
FIELDS = frozenset('cookie password authorization secret key token ambiguous environment_key '
    'database_password hmac_key encryption_key signing_key'.split())
SINKS = frozenset('define putenv pdo mysqli mysqli_connect mysql_connect mysqli_real_connect '
    'real_connect hash_hmac createhmac openssl_encrypt openssl_decrypt setcookie setrawcookie '
    'password_hash password_verify ftp_login ldap_bind imap_open sodium_crypto_secretbox '
    'sodium_crypto_secretbox_open createcipheriv createdecipheriv sign encrypt decrypt '
    'curl_setopt eval create_function'.split())


def require(value, code):
    if not value:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def finding_digests(findings):
    counts = Counter(canonical(item).decode('utf-8') for item in findings)
    return {'count':len(findings), 'ordered_sha256':hashlib.sha256(canonical(findings)).hexdigest(),
            'multiset_sha256':hashlib.sha256(canonical(sorted(counts.items()))).hexdigest()}


def _child(code, name, args, freevars):
    items = [item for item in code.co_consts if isinstance(item, types.CodeType) and item.co_name == name]
    require(len(items) == 1, 'trace_nested_code_not_unique')
    child = items[0]
    require(child.co_varnames[:len(args)] == args and child.co_argcount == len(args)
            and child.co_kwonlyargcount == 0 and set(child.co_freevars) == set(freevars),
            'trace_nested_code_shape_changed')
    return child


def _codes(namespace):
    require(isinstance(namespace, dict) and namespace.get('VERSION') == VERSION
            and namespace.get('MAX_CANDIDATE_MEMO_STATES') == 65536
            and namespace.get('MAX_FINDINGS') == 512 and namespace.get('MAX_EXPR_TOKENS') == 512,
            'trace_scanner_identity_changed')
    scan = namespace.get('scan_secrets_v3')
    require(isinstance(scan, types.FunctionType) and scan.__globals__ is namespace
            and scan.__code__.co_name == 'scan_secrets_v3'
            and scan.__code__.co_argcount == 2 and scan.__code__.co_varnames[:2] == ('path','raw'),
            'trace_scanner_function_shape_changed')
    top = scan.__code__
    add = _child(top, 'add', ('rule','severity','offset'), ('findings','line_starts','path','seen'))
    require(add.co_flags & 8 and add.co_varnames[3] == 'metadata', 'trace_add_kwargs_shape_changed')
    segment = _child(top, 'scan_segment', ('segment','base','comments_allowed'), ('add','path','scan_segment'))
    candidates = _child(segment, 'candidates',
        ('start','end','field_class','rule','sink','argument','resolved','_memo'),
        ('add','base','bindings','candidates','comments_allowed','function_returns','label_ranges','pairs','tokens'))
    return scan,top,add,segment,candidates


def _metadata(value, limit):
    require(type(value) is dict and set(value) <= {'field_class','literal_length','literal_values_omitted',
        'literal_assignment_resolved','sink','argument','surface'}, 'trace_metadata_keys_changed')
    result = {}
    for key,item in value.items():
        if key == 'field_class':
            valid = item in FIELDS
        elif key == 'sink':
            valid = item in SINKS
        elif key == 'surface':
            valid = item == 'comment'
        elif key in ('literal_values_omitted','literal_assignment_resolved'):
            valid = item is True
        else:
            valid = type(item) is int and (0 <= item <= limit if key == 'literal_length' else 1 <= item <= 64)
        require(valid, 'trace_metadata_value_not_fixed_or_numeric')
        result[key] = item
    return result


def trace_memo2(path, raw, namespace, expected):
    """Return {findings, emissions, ...}; one fresh memo2 call, no original V3.

    expected uses finding_digests' exact keys count/ordered_sha256/multiset_sha256.
    The namespace must come from caller-verified SCANNER_SHA256 bytes.
    """
    require(type(path) is str and type(raw) is bytes and 0 < len(raw) <= 1024*1024,
            'trace_input_shape_invalid')
    require(type(expected) is dict and set(expected) == {'count','ordered_sha256','multiset_sha256'}
            and type(expected['count']) is int and 0 <= expected['count'] < 512
            and all(type(expected[key]) is str and re.fullmatch('[a-f0-9]{64}',expected[key])
                    for key in ('ordered_sha256','multiset_sha256')), 'trace_expected_digests_invalid')
    scan,top_code,add_code,segment_code,candidate_code = _codes(namespace)
    prior_trace,prior_profile = sys.gettrace(),sys.getprofile()
    require(prior_trace is None and prior_profile is None, 'trace_existing_hook_requires_separate_review')
    captured,emissions = [],[]
    add_calls = 0
    limit = len(raw)

    def hook(frame,event,arg):
        nonlocal add_calls
        if event != 'call' or frame.f_code is not add_code:
            return None
        add_calls += 1
        # Read only selected fixed metadata/offset fields. No frame, locals
        # dictionary, token text, binding name or resolved identifier is retained.
        local = frame.f_locals
        rule,severity,offset = local['rule'],local['severity'],local['offset']
        original_metadata = local['metadata']
        line = bisect.bisect_right(local['line_starts'],offset)
        key = (rule,line,offset,original_metadata.get('field_class'),original_metadata.get('argument'))
        # Duplicate add calls do not emit findings in the pinned scanner.
        # Keep this hot path small; validate/copy only genuinely new emissions.
        if key in local['seen']:
            return None
        require(rule in RULES and severity in {'info','review','block'}
                and type(offset) is int and 0 <= offset <= limit, 'trace_add_metadata_shape_changed')
        metadata = _metadata(original_metadata,limit)
        require(len(local['findings']) == len(captured) < 511, 'trace_finding_limit_or_order_changed')
        finding = {'path':local['path'],'rule':'secret.v3.'+rule,'severity':severity,
                   'count':1,'line':line,**metadata}
        require(finding['path'] == namespace['_path'](path), 'trace_path_changed')
        ancestry,origin = [],offset
        current = frame.f_back
        seen_segment = False
        frame_count = 0
        while current is not None and current.f_code is not top_code:
            frame_count += 1
            require(frame_count <= 20, 'trace_scanner_stack_extent_exceeded')
            scope = current.f_locals
            if current.f_code is candidate_code:
                start,end,tokens,base = scope['start'],scope['end'],scope['tokens'],scope['base']
                require(type(start) is int and type(end) is int and type(base) is int
                        and 0 <= start < end <= len(tokens), 'trace_candidate_extent_invalid')
                left,right = base+tokens[start].start,base+tokens[end-1].end
                resolved_count = len(scope['resolved'])
                require(0 <= left < right <= limit and 0 <= resolved_count <= 8
                        and scope['field_class'] in FIELDS and scope['rule'] in RULES
                        and type(scope['comments_allowed']) is bool, 'trace_candidate_metadata_changed')
                ancestry.append({'start_char':left,'end_char':right,'field_class':scope['field_class'],
                    'rule':'secret.v3.'+scope['rule'], 'source_surface':'code' if scope['comments_allowed'] else 'comment',
                    'resolved_count':resolved_count})
            elif current.f_code is segment_code:
                if not seen_segment:
                    base,tokens,index = scope['base'],scope['tokens'],scope.get('i')
                    if type(index) is int and 0 <= index < len(tokens):
                        origin = base+tokens[index].start
                    else:
                        origin = base
                    require(type(origin) is int and 0 <= origin <= limit, 'trace_scan_origin_invalid')
                    seen_segment = True
            else:
                raise ValueError('trace_unexpected_scanner_ancestry')
            current = current.f_back
        require(current is not None and len(ancestry) <= 9, 'trace_scanner_root_or_depth_changed')
        emissions.append({'finding_index':len(captured),'char_offset':offset,
            'scan_origin_offset':origin,'candidate_ancestry':list(reversed(ancestry))})
        captured.append(finding)
        return None

    try:
        sys.settrace(hook)
        findings = scan(path,raw)
        require(sys.gettrace() is hook and sys.getprofile() is prior_profile, 'trace_hook_changed_during_scan')
    finally:
        sys.settrace(prior_trace)
    require(findings == captured and len(emissions) == len(findings), 'trace_emissions_differ_from_returned_findings')
    actual = finding_digests(findings)
    require(actual == expected, 'trace_findings_differ_from_pinned_evidence')
    return {'findings':findings,'emissions':emissions,'finding_digests':actual,
        'scanner_sha256':SCANNER_SHA256,'scanner_version':VERSION,'scanner_passes':1,
        'call_only_hook':True,'add_calls_observed':add_calls,'prior_hooks_preserved':True,
        'ancestry_order':'outer_to_inner','offset_basis':'scanner_decoded_text_characters',
        'source_values_returned':False,'individual_value_hashes_returned':False,
        'transfer_approved':False}


def self_test(namespace):
    """Synthetic inputs only; ordinary scans provide independent expected metadata."""
    count = 0
    def check(value):
        nonlocal count
        require(value,'trace_self_test_failed'); count += 1
    fixtures = [
        ('trace.js',b'const secret = "SyntheticTraceValueA123";'),
        ('trace.js',b'function copy(){return "SyntheticTraceValueB456";} const secret=copy(); const api_key=copy();'),
        ('trace.html','<!-- текст -->\nconst key = "SyntheticTraceValueC789";\n// password = "SyntheticCommentValue123"\napi_key = SyntheticUnquotedValue123'.encode()),
    ]
    for path,raw in fixtures:
        findings = namespace['scan_secrets_v3'](path,raw)
        result = trace_memo2(path,raw,namespace,finding_digests(findings))
        check(result['findings'] == findings and len(result['emissions']) == len(findings) > 0)
        check(all(set(row) == {'finding_index','char_offset','scan_origin_offset','candidate_ancestry'} for row in result['emissions']))
        check(b'SyntheticTraceValue' not in canonical(result) and b'SyntheticCommentValue' not in canonical(result))
        check(sys.gettrace() is None and result['scanner_passes'] == 1)
    expected = finding_digests(namespace['scan_secrets_v3'](*fixtures[0]))
    for field in ('count','ordered_sha256','multiset_sha256'):
        bad = {**expected,field:expected['count']+1 if field == 'count' else '0'*64}
        rejected = False
        try:
            trace_memo2(*fixtures[0],namespace,bad)
        except ValueError as exc:
            rejected = str(exc) == 'trace_findings_differ_from_pinned_evidence'
        check(rejected and sys.gettrace() is None)
    def prior(frame,event,arg):
        return None
    sys.settrace(prior)
    rejected = False
    try:
        try:
            trace_memo2(*fixtures[0],namespace,expected)
        except ValueError as exc:
            rejected = str(exc) == 'trace_existing_hook_requires_separate_review'
        check(rejected and sys.gettrace() is prior)
    finally:
        sys.settrace(None)
    bad_namespace = dict(namespace)
    rejected = False
    try:
        trace_memo2(*fixtures[0],bad_namespace,expected)
    except ValueError as exc:
        rejected = str(exc) == 'trace_scanner_function_shape_changed'
    check(rejected and sys.gettrace() is None)
    return count
