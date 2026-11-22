"""Complete bounded anonymous lexical evidence for four exact PHP contents.

No source I/O, network, project execution or allowance. The separately pinned
getter Model is reused unchanged. All names and literal values remain private.
"""
import bisect
import collections
import hashlib
import json
import re
import urllib.parse

QUERY = re.compile(r'(?i)[?&](password|passwd|pwd|api[_-]?key|access[_-]?token|secret|auth[_-]?token|token|key)=([^&\s<>"\']{1,512})')
PUBLIC_CALLS = {
    'define': 'constant_definition', 'defined': 'constant_existence',
    'is_array': 'array_type_test', 'array_key_exists': 'array_key_test',
    'is_string': 'string_type_test', 'is_numeric': 'numeric_type_test',
    'intval': 'integer_conversion', 'boolval': 'boolean_conversion',
    'strval': 'string_conversion', 'count': 'element_count',
    'strlen': 'string_length', 'strtolower': 'lowercase_conversion',
    'strtoupper': 'uppercase_conversion', 'sprintf': 'string_format',
    'getenv': 'environment_lookup', 'setcookie': 'cookie_set',
    'hash_hmac': 'hmac', 'hash_equals': 'constant_time_compare',
    'password_hash': 'password_hash', 'password_verify': 'password_verify',
    'file_get_contents': 'file_read', 'file_put_contents': 'file_write',
    'is_file': 'file_type_test', 'dirname': 'path_parent',
    'json_decode': 'json_decode', 'json_encode': 'json_encode',
    'random_bytes': 'random_bytes', 'bin2hex': 'hex_encode',
}
PUBLIC_NAMES = {'$_SERVER': 'server_superglobal', '$_GET': 'get_superglobal',
    '$_POST': 'post_superglobal', '$_COOKIE': 'cookie_superglobal',
    '__DIR__': 'source_directory_constant', '__FILE__': 'source_file_constant'}
PUBLIC_FIELDS = {x: x + '_field_name' for x in (
    'mode', 'driver', 'table', 'users_table', 'table_users', 'path', 'file',
    'json_file', 'session', 'session_name', 'cookie', 'cookie_name', 'secret',
    'key', 'hmac_key', 'salt', 'url', 'base_url', 'api_url', 'ttl', 'timeout',
    'token', 'password', 'value', 'default', 'enabled', 'name', 'id',
    'type', 'name', 'label', 'status', 'domain', 'secure', 'httponly', 'samesite')}
PUBLIC_VALUES = {x: x + '_public_enum' for x in (
    'sql', 'json', 'pdo', 'file', 'redis', 'none', 'auto', 'strict', 'lax',
    'true', 'false', 'on', 'off', 'get', 'post', 'put', 'delete', 'utf-8')}
SQL_WORDS = frozenset('select from where and or not null is as join left right inner outer on order by group having limit offset insert into values update set delete create table if exists primary key unique default alter add column index asc desc distinct count sum min max coalesce like in between case when then else end show tables describe pragma'.split())


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def findings_equal(left, right):
    def item(row):
        return canonical({k: v for k, v in row.items() if k != 'path'})
    return collections.Counter(map(item, left)) == collections.Counter(map(item, right))


def value_roles(value, v3):
    result = {
        'fixed_public_field_role': PUBLIC_FIELDS.get(value.lower()),
        'fixed_public_enum_role': PUBLIC_VALUES.get(value.lower()),
        'recognized_frozen_placeholder': bool(v3['_placeholder'](value)) if '_placeholder' in v3 else None,
        'relative_path_grammar': bool(re.fullmatch(r'(?:\.\.?/|/)?[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*', value)),
        'known_file_suffix': bool(re.search(r'(?i)\.(?:php|json|ini|sql|txt|log)$', value)),
        'credential_status_proven': False, 'values_or_individual_hashes_output': False,
    }
    if value.startswith(('/', './', '../')) or re.match(r'^[A-Za-z][A-Za-z0-9+.-]{1,20}:', value):
        try:
            u = urllib.parse.urlsplit(value)
            pairs = urllib.parse.parse_qsl(u.query, keep_blank_values=True, max_num_fields=64)
            result['url_structure'] = {'parse_complete': True, 'authority_present': bool(u.netloc),
                'userinfo_present': '@' in u.netloc, 'query_pair_count': len(pairs),
                'fragment_present': bool(u.fragment),
                'kind': 'network_path' if value.startswith('//') else 'absolute' if u.scheme else
                        'root_relative' if value.startswith('/') else 'relative',
                'credential_query_field_count': sum(v3['_classify'](k) is not None for k, unused in pairs)}
        except (ValueError, UnicodeError):
            result['url_structure'] = {'parse_complete': False}
    return result


def sql_metadata(value, v3):
    tokens, comments, errors = v3['_lex'](value, sql=True)
    require(len(tokens) <= 1024, 'php13_sql_token_budget')
    ids, rendered = {}, []
    for i, token in enumerate(tokens):
        row = {'index': i, 'kind': token.kind, 'start': token.start, 'end': token.end}
        if token.kind == 'identifier':
            word = token.value.lower()
            if word in SQL_WORDS:
                row['keyword'] = word
            else:
                ids.setdefault(token.value, len(ids) + 1)
                row['anonymous_identifier_id'] = ids[token.value]
        elif token.kind == 'symbol':
            row['symbol'] = token.value if token.value in set('(),.*=<>+-/?;[]') | {'<=','>=','!=','<>','::'} else 'other_symbol'
        elif token.kind == 'string':
            decoded = v3['_unquote'](token)
            row.update(chars=len(decoded), empty=not decoded, backtick_quoted=token.value.startswith('`'),
                       identifier_grammar=bool(re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', decoded)))
        elif token.kind == 'number':
            row.update(chars=len(token.value), decimal_integer=bool(re.fullmatch('[0-9]+', token.value)),
                       zero=token.value == '0', one=token.value == '1')
        rendered.append(row)
    return {'tokens': rendered, 'token_count': len(tokens), 'complete': True,
        'comment_count': len(comments), 'lexer_error_count': len(errors),
        'sql_executed': False, 'native_sql_parser_used': False,
        'source_identifiers_and_values_output': False}


def query_metadata(model, offset, expected_length):
    match = QUERY.match(model.text, offset)
    require(match is not None and len(match[2]) == expected_length, 'php13_query_exact_anchor_changed')
    value = match[2]
    containers = [(start, start + len(body)) for start, body in model.comments
                  if start <= match.start() and match.end() <= start + len(body)]
    return {'anchor_char_offset': offset, 'value_chars': len(value),
        'entire_query_in_one_comment': len(containers) == 1,
        'bare_php_variable_syntax': bool(re.fullmatch(r'\$[A-Za-z_][A-Za-z0-9_]*', value)),
        'template_open_brace_only': value == '{',
        'template_closed_empty_braces': value == '{}',
        'ellipsis_only': bool(re.fullmatch(r'(?:\.{3,}|…+)', value)),
        'placeholder_angle_open_only': value == '<',
        'query_value_and_context_output': False, 'automatic_clearance': False}


def model_facts(model, request, v3, getter):
    require(len(model.tokens) == request['expected_token_count'], 'php13_token_count_changed')
    require(len(model.tokens) <= 14000, 'php13_full_metadata_token_budget')
    literal_ids, tokens = {}, []
    anchors = {r['token_index'] for r in request['anchors'] if r['token_index'] is not None}
    for i, token in enumerate(model.tokens):
        row = model.token(i)
        if token.kind == 'identifier':
            if token.value in PUBLIC_NAMES:
                row['public_identifier_role'] = PUBLIC_NAMES[token.value]
            if token.value.lower().lstrip('\\') in PUBLIC_CALLS:
                row['additional_fixed_public_spelling_role'] = PUBLIC_CALLS[token.value.lower().lstrip('\\')]
        elif token.kind == 'string':
            value = v3['_unquote'](token)
            literal_ids.setdefault(value, len(literal_ids) + 1)
            row['anonymous_literal_equality_id'] = literal_ids[value]
            row['literal_metadata'].update(value_roles(value, v3))
            if i in anchors and re.match(r'(?is)^\s*(?:select|show|insert|update|delete)\b', value):
                row['whole_sql_literal_metadata'] = sql_metadata(value, v3)
        tokens.append(row)
    functions = []
    for f in model.functions:
        params = v3['_arguments'](model.tokens, f['parameters_open'], model.pairs)
        functions.append({'function_token_start': f['start'], 'function_token_end': f['end'],
            'declaration_token': f['name_index'], 'name_identifier_id': model.ids[model.tokens[f['name_index']].value],
            'body_token_start': f['body'], 'modifiers': f['modifiers'],
            'class_declaration_token': f['owner']['start'] if f['owner'] else None,
            'nested_named_function': f['nested_named_function'],
            'parameter_bounds': [{'start': a, 'end': b} for a,b in params],
            'complete_function_tokens_refer_to_full_token_table': True})
    declarations = {f['name_index'] for f in model.functions}
    calls = []
    for i, token in enumerate(model.tokens):
        if (token.kind != 'identifier' or i in declarations or i + 1 not in model.pairs
                or model.tokens[i + 1].value != '('):
            continue
        args = v3['_arguments'](model.tokens, i + 1, model.pairs)
        args = [{'start': a, 'end': b} for a,b in args]
        static = i >= 2 and model.tokens[i-1].value == '::'
        member = i >= 2 and model.tokens[i-1].value in {'->','?->','::'}
        local = []
        if static:
            local = getter['links_for_call'](model, i, {'same_exact_source': model})
        elif not member and not token.value.startswith('$'):
            matched = [f['name_index'] for f in model.functions if f['owner'] is None
                and not f['nested_named_function'] and model.tokens[f['name_index']].value.casefold() == token.value.casefold()]
            local = [{'unqualified_same_file_name_matches': matched, 'runtime_binding_proven': False}]
        calls.append({'call_token_index': i, 'end_token_exclusive': model.pairs[i+1]+1,
            'argument_bounds': args, 'static_member_syntax': static, 'member_syntax': member,
            'dynamic_variable_callee_syntax': token.value.startswith('$'),
            'local_private_name_links': local, 'runtime_binding_proven': False})
    exact = []
    for anchor in request['anchors']:
        if anchor['token_index'] is None:
            extra = query_metadata(model, anchor['char_offset'], anchor['literal_length'])
        else:
            i = anchor['token_index']
            require(model.tokens[i].start == anchor['char_offset'], 'php13_exact_anchor_changed')
            extra = {'token_table_index': i}
        exact.append({**anchor, **extra})
    return {'schema': 'online-store-complete-anonymous-php-lexical-facts/v1',
        'token_count': len(tokens), 'tokens': tokens, 'function_catalogue': functions,
        'named_function_catalogue_complete': True, 'call_catalogue': calls,
        'lexically_named_call_catalogue_complete': True, 'exact_original_anchors': exact,
        'binding_constraints': model.binding_constraints(),
        'native_php_parser_used': False, 'all_token_values_anonymized_or_fixed_public_syntax': True,
        'anonymous_literal_ids_are_local_equality_labels_not_hashes': True,
        'full_character_or_comment_text_coverage_claimed': False,
        'lexical_relationships_are_not_runtime_binding_or_control_flow_proof': True,
        'metadata_truncated': False, 'automatic_clearance': False}


def analyze(contents, representatives, requests, v3, getter):
    facts = {}
    require(set(contents) == set(requests), 'php13_request_scope_changed')
    for digest, raw in contents.items():
        require(hashlib.sha256(raw).hexdigest() == digest, 'php13_source_hash_changed')
        row = representatives[digest]
        found = v3['scan_secrets_v3'](row['repository_path'], raw)
        require(findings_equal(found, row['prior_findings']), 'php13_complete_full_finding_multiset_changed')
        model = getter['Model'](raw, v3)
        facts[digest] = {'source_sha256': digest, 'source_size_bytes': len(raw),
            'original_full_v3_findings': found, 'all_original_finding_fields_retained': True,
            'facts': model_facts(model, requests[digest], v3, getter)}
    return {'schema': 'online-store-php13-complete-lexical-review/v1', 'contents': facts,
        'project_code_executed': False, 'source_or_literal_values_or_identifiers_output': False,
        'individual_literal_hashes_output': False, 'all_original_holds_retained': True,
        'automatic_allowance_created': False, 'transfer_allowed': False}


def self_test(v3, getter):
    tests = getter['self_test'](v3)
    raw = b'<?php const X="PrivateLiteralA7"; class LocalFixture { public static function choice() { return "json"; } public static function call() { return self::choice(); } } function local_fn($p){return $p;} $x=local_fn("PrivateLiteralA7");'
    model = getter['Model'](raw,v3)
    string_index = next(i for i,t in enumerate(model.tokens) if t.kind=='string')
    request = {'expected_token_count':len(model.tokens),'anchors':[{'token_index':string_index,
        'char_offset':model.tokens[string_index].start,'literal_length':16,'finding_indexes':[0]}]}
    out = model_facts(model,request,v3,getter)
    require(len(out['tokens'])==len(model.tokens) and [t['token_index'] for t in out['tokens']]==list(range(len(model.tokens))), 'php13_selftest_complete_tokens')
    matched = [link for call in out['call_catalogue'] for link in call['local_private_name_links']]
    require(any(x.get('exact_direct_static_declaration_match') for x in matched), 'php13_selftest_static_link')
    require(any(x.get('unqualified_same_file_name_matches') for x in matched), 'php13_selftest_local_link')
    literals=[t for t in out['tokens'] if t['kind']=='string']
    require(literals[0]['anonymous_literal_equality_id']==literals[-1]['anonymous_literal_equality_id'], 'php13_selftest_private_equality')
    require(literals[1]['literal_metadata']['fixed_public_enum_role']=='json_public_enum', 'php13_selftest_fixed_enum')
    encoded=canonical(out)
    require(all(marker not in encoded for marker in [b'PrivateLiteralA7',b'LocalFixture',b'local_fn',b'$p']), 'php13_selftest_privacy')
    sql=sql_metadata('SELECT PrivateColumn FROM PrivateTable WHERE id = ?',v3)
    require(not sql['lexer_error_count'] and b'PrivateColumn' not in canonical(sql) and b'PrivateTable' not in canonical(sql), 'php13_selftest_sql_privacy')
    comment=getter['Model'](b'<?php // https://example.invalid/?token={\n$x=1;',v3)
    pos=comment.text.index('?token=')
    require(query_metadata(comment,pos,1)['template_open_brace_only'], 'php13_selftest_query_placeholder_shape')
    try:
        model_facts(model,{**request,'expected_token_count':len(model.tokens)+1},v3,getter)
    except ValueError:
        pass
    else:
        require(False,'php13_selftest_wrong_token_count_accepted')
    return {'getter_model':tests,'additional_cases':9,'passed':True,'synthetic_only':True}
