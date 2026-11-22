"""Passive, value-free PHP role facts. No source execution or clearance.

All returned text comes from fixed enums, the pinned scanner, or anonymous IDs.
Private token values are used only in memory to test narrowly stated predicates.
Names of calls describe syntax, never runtime binding or dependency behavior.
"""
import bisect
import collections
import json
import re

PUBLIC_CALLS = {
    'strpos': 'string_position', 'stripos': 'casefold_string_position',
    'str_starts_with': 'string_prefix_test', 'str_ends_with': 'string_suffix_test',
    'strcmp': 'string_compare', 'strcasecmp': 'casefold_string_compare',
    'strncmp': 'bounded_string_compare', 'strncasecmp': 'bounded_casefold_string_compare',
    'array_map': 'array_map', 'array_filter': 'array_filter', 'array_unique': 'array_unique',
    'array_values': 'array_values', 'array_keys': 'array_keys', 'array_merge': 'array_merge',
    'intval': 'integer_conversion', 'strval': 'string_conversion', 'boolval': 'boolean_conversion',
    'is_numeric': 'numeric_test', 'is_int': 'integer_test', 'ctype_digit': 'decimal_digit_test',
    'in_array': 'array_membership_test', 'isset': 'presence_test', 'empty': 'empty_test',
    'defined': 'constant_defined_test', 'define': 'constant_definition',
    'sprintf': 'string_format', 'vsprintf': 'array_string_format', 'str_pad': 'string_padding',
    'strlen': 'string_length', 'substr': 'string_slice', 'str_replace': 'string_replace',
    'trim': 'string_trim', 'ltrim': 'string_left_trim', 'rtrim': 'string_right_trim',
    'random_bytes': 'random_bytes', 'random_int': 'random_integer', 'mt_rand': 'pseudorandom_integer',
    'bin2hex': 'hex_encode', 'hex2bin': 'hex_decode', 'base64_encode': 'base64_encode',
    'base64_decode': 'base64_decode', 'hash_hmac': 'hmac', 'hash': 'digest',
    'hash_equals': 'constant_time_compare', 'sodium_crypto_secretbox': 'secretbox_encrypt',
    'sodium_crypto_secretbox_open': 'secretbox_decrypt', 'getenv': 'environment_lookup',
    'apcu_fetch': 'cache_fetch', 'apcu_store': 'cache_store', 'apcu_delete': 'cache_delete',
    'json_encode': 'json_encode', 'json_decode': 'json_decode', 'http_build_query': 'query_encode',
    'urlencode': 'url_component_encode', 'rawurlencode': 'url_component_encode',
    'parse_url': 'url_parse', 'preg_match': 'pattern_match', 'preg_replace': 'pattern_replace',
    'filter_var': 'value_filter', 'filter_input': 'input_filter',
}
STATIC_CALLS = {
    ('cfg', 'get'): 'named_configuration_lookup',
    ('config', 'get'): 'named_configuration_lookup',
    ('settings', 'get'): 'named_settings_lookup',
    ('connections', 'secretornull'): 'named_connection_secret_lookup',
    ('connections', 'getsecret'): 'named_connection_secret_lookup',
    ('db', 'one'): 'named_database_single_value',
    ('db', 'row'): 'named_database_row',
    ('db', 'value'): 'named_database_single_value',
    ('db', 'scalar'): 'named_database_single_value',
    ('csrf', 'check'): 'named_csrf_check',
    ('csrf', 'verify'): 'named_csrf_check',
}
SQL_WORDS = frozenset('select from where and or not null is limit order by asc desc as count coalesce'.split())
CONVERSION_CALLBACKS = frozenset(('intval', 'strval', 'boolval', 'floatval'))
COMPARISONS = frozenset(('===', '!==', '==', '!=', '<', '>', '<=', '>='))
MAX_SELECTED_CALLS = 32
MAX_USAGES = 256
MAX_FUNCTIONS = 16


def require(ok, code):
    if not ok:
        raise ValueError(code)


def role_of_call(view, call):
    index, name = call['index'], call['identifier_private'].lower().lstrip('\\')
    name = name.rsplit('\\', 1)[-1]
    qualified = index > 0 and view.tokens[index - 1].value in {'::', '->', '.'}
    if qualified:
        if index >= 2 and view.tokens[index - 1].value == '::':
            receiver = view.tokens[index - 2].value.lower().lstrip('\\').rsplit('\\', 1)[-1]
            return STATIC_CALLS.get((receiver, name), 'other_static_method')
        return 'other_member_method'
    return PUBLIC_CALLS.get(name, 'other_named_call')


def literal_facts(token, v3, core):
    if token.kind == 'string':
        value = v3['_unquote'](token)
        return {'kind': 'string', 'chars': len(value), 'shape': core['value_shape'](value, v3),
                'numeric_flag_zero_or_one': value in {'0', '1'},
                'fixed_conversion_callback': value in CONVERSION_CALLBACKS,
                'single_printf_string_conversion': value == '%s',
                'single_printf_integer_conversion': value in {'%d', '%u'},
                'contains_php_interpolation_marker': token.value.startswith('"') and '$' in token.value,
                'escape_present': '\\' in token.value}
    if token.kind == 'number':
        return {'kind': 'number', 'chars': len(token.value),
                'numeric_flag_zero_or_one': token.value in {'0', '1'},
                'decimal_integer_syntax': bool(re.fullmatch('[0-9]+', token.value))}
    return {'kind': token.kind, 'literal': False}


def call_fact(view, call, anchor):
    containing = [i + 1 for i, (left, right) in enumerate(call['args']) if left <= anchor < right]
    return {'call_token_index': call['index'], 'call_end_token': call['end'],
            'callee_identifier_id': view.ident(call['identifier_private']),
            'role': role_of_call(view, call), 'function_scope': call['scope'],
            'argument_count': len(call['args']), 'anchor_in_arguments': containing,
            'anchor_is_whole_argument': [right - left == 1 and left == anchor
                                        for left, right in call['args']],
            'argument_bounds': [{'start': a, 'end': b} for a, b in call['args']],
            'runtime_binding_proven': False}


def direct_comparison(view, anchor):
    tokens = view.tokens
    results = []
    for operator_index, other in ((anchor - 1, anchor - 2), (anchor + 1, anchor + 2)):
        if not (0 <= other < len(tokens) and 0 <= operator_index < len(tokens)):
            continue
        if tokens[operator_index].value not in COMPARISONS:
            continue
        other_kind = tokens[other].kind
        results.append({'operator': tokens[operator_index].value, 'other_operand_token': other,
                        'other_operand_kind': other_kind,
                        'expression_result_is_comparison_syntax': True,
                        'adjacent_token_is_atomic_syntax_kind': other_kind in {'identifier', 'string', 'number'},
                        'full_operand_span_proven': False,
                        'runtime_binding_proven': False})
    return results


def result_comparison(view, call):
    end = call['end']
    tokens = view.tokens
    if end + 1 < len(tokens) and tokens[end].value in COMPARISONS:
        other = tokens[end + 1]
        return {'operator': tokens[end].value, 'other_operand_kind': other.kind,
                'other_is_literal_numeric_zero': other.kind == 'number' and other.value == '0',
                'call_result_used_by_comparison': True}
    return {'call_result_used_by_comparison': False}


def sql_structure(value, v3, core):
    if not re.match(r'(?is)^\s*SELECT\b', value) or len(value) > 4096:
        return None
    tokens, comments, errors = v3['_lex'](value, sql=True, js=False)
    require(len(tokens) <= 512, 'php_sql_metadata_token_budget')
    ids, rows = {}, []
    for i, token in enumerate(tokens):
        row = {'index': i, 'kind': token.kind}
        if token.kind == 'identifier':
            word = token.value.lower()
            if word in SQL_WORDS:
                row['public_sql_keyword'] = word
            else:
                if token.value not in ids:
                    ids[token.value] = len(ids) + 1
                row['identifier_id'] = ids[token.value]
                row['name_column_syntax'] = word in {'name', 'key', 'code'}
                row['material_column_syntax'] = word in {'value', 'secret', 'password', 'token'}
        elif token.kind in {'string', 'number'}:
            row['literal_metadata'] = literal_facts(token, v3, core)
            row['follows_name_column_equality'] = bool(i >= 2 and tokens[i - 1].value == '='
                and tokens[i - 2].kind == 'identifier' and tokens[i - 2].value.lower() in {'name', 'key', 'code'})
        elif token.kind == 'symbol':
            row['symbol'] = token.value if token.value in {'=', ',', '*', '.', ';', '(', ')', '?', ':'} else 'other_symbol'
        rows.append(row)
    return {'passive_select_syntax': True, 'tokens': rows, 'token_count': len(tokens),
            'comment_count': len(comments), 'lexer_error_count': len(errors),
            'select_keyword_count': sum(t.kind == 'identifier' and t.value.lower() == 'select' for t in tokens),
            'semicolon_count': sum(t.value == ';' for t in tokens),
            'contains_other_statement_keyword': any(t.kind == 'identifier' and t.value.lower() in
                {'insert', 'update', 'delete', 'replace', 'create', 'alter', 'drop', 'union'} for t in tokens),
            'statement_grammar_fully_proven': False, 'database_called': False,
            'table_column_names_and_literal_values_output': False}


def query_facts(text, offset, view, anchor):
    pattern = re.compile(r'(?i)[?&](password|passwd|pwd|api[_-]?key|access[_-]?token|secret|auth[_-]?token|token|key)=([^&\s<>"\']{1,512})')
    match = pattern.match(text, offset)
    if not match:
        return {'exact_query_match_reproduced': False}
    value = match[2]
    containing = [c for c in view.calls if anchor is not None and any(a <= anchor < b for a, b in c['args'])]
    formatter = [c for c in containing if role_of_call(view, c) in {'string_format', 'array_string_format'}]
    result = {'exact_query_match_reproduced': True, 'query_value_chars': len(value),
              'query_value_is_exact_printf_string_placeholder': value == '%s',
              'query_value_is_exact_printf_integer_placeholder': value in {'%d', '%u'},
              'query_value_is_dynamic_braced_identifier': bool(re.fullmatch(r'\$\{[A-Za-z0-9_.]+\}', value)),
              'query_occurs_inside_string_token': anchor is not None and view.tokens[anchor].kind == 'string',
              'query_occurs_inside_comment': any(a <= offset < a + len(body) for a, body in view.comments),
              'enclosing_named_format_calls': [call_fact(view, c, anchor) for c in formatter],
              'url_and_query_values_output': False}
    if anchor is not None and view.tokens[anchor].kind == 'string':
        token = view.tokens[anchor]
        result['token_covers_entire_query_match'] = token.start <= match.start() and match.end() <= token.end
    return result


def constant_uses(view, call, v3):
    if role_of_call(view, call) != 'constant_definition' or len(call['args']) < 2:
        return None
    a, b = call['args'][0]
    if b - a != 1 or view.tokens[a].kind != 'string':
        return {'literal_constant_name_argument': False}
    name = v3['_unquote'](view.tokens[a])
    uses = []
    total = 0
    for index, token in enumerate(view.tokens):
        named_use = token.kind == 'identifier' and token.value == name
        string_use = token.kind == 'string' and v3['_unquote'](token) == name
        if not (named_use or string_use):
            continue
        total += 1
        if len(uses) >= MAX_USAGES:
            continue
        enclosing = [c for c in view.calls if any(left <= index < right for left, right in c['args'])]
        uses.append({'token_index': index, 'kind': token.kind,
                     'call_roles_and_arguments': [call_fact(view, c, index) for c in enclosing[:8]],
                     'enclosing_call_metadata_truncated': len(enclosing) > 8})
    return {'literal_constant_name_argument': True, 'same_name_use_count': total,
            'uses': uses, 'uses_truncated': total > MAX_USAGES, 'constant_name_output': False,
            'cross_file_uses_opened_or_proven': False}


def local_definitions(view, selected_calls):
    wanted = {c['identifier_private'].lower() for c in selected_calls}
    definitions = []
    total = 0
    for function in view.functions:
        start = function['token_start']
        named = start + 1
        if view.tokens[named].value == '&':
            named += 1
        if view.tokens[named].kind != 'identifier' or view.tokens[named + 1].value != '(':
            continue
        if view.tokens[named].value.lower() not in wanted:
            continue
        total += 1
        if len(definitions) >= MAX_FUNCTIONS:
            continue
        closing = view.pairs.get(named + 1)
        body = closing + 1
        while body < function['token_end'] and view.tokens[body].value != '{':
            body += 1
        returns = []
        for index in range(body + 1, function['token_end'] - 1):
            if view.tokens[index].value.lower() == 'return':
                end = view.expression_end(index + 1)
                returns.append({'return_token': index, 'expression': view.interval(index + 1, end)})
        definitions.append({'function_scope': function['scope_id'],
            'callee_identifier_id': view.ident(view.tokens[named].value),
            'named_definition_token': named, 'same_spelling_is_not_binding_proof': True,
            'parameters': view.interval(named + 2, closing), 'return_count': len(returns),
            'returns': returns, 'dependencies_opened': False})
    return {'definition_count_before_limit': total, 'definitions': definitions,
            'definitions_truncated': total > MAX_FUNCTIONS,
            'metadata_truncated': view.truncated, 'runtime_binding_proven': False}


def analyze_supplement(path, raw, metadata, core, v3, role):
    text = v3['_decode'](raw)
    require(text is not None, 'php_short_text_decode_failed')
    view = role['View'](text, '.php', core, v3)
    require(not view.errors, 'php_short_lexer_changed')
    events, selected_calls = [], []
    for source in metadata['v3_events']:
        offset = source['char_offset']
        anchor = view.index_at(offset)
        event = {'v3_finding_index': source['v3_finding_index'], 'char_offset': offset,
                 'anchor_token_index': anchor, 'anchor_is_exact_token_start': anchor is not None and view.tokens[anchor].start == offset,
                 'source_finding_matches_unchanged_trace': True}
        if source['finding']['rule'] == 'secret.v3.query_credential':
            event['query_structure'] = query_facts(text, offset, view, anchor)
        if anchor is None:
            event['anchor_unresolved'] = True
            events.append(event)
            continue
        token = view.tokens[anchor]
        event['anchor_metadata'] = literal_facts(token, v3, core)
        containing = [c for c in view.calls if any(a <= anchor < b for a, b in c['args'])]
        containing.sort(key=lambda c: c['end'] - c['index'])
        event['containing_calls'] = [call_fact(view, c, anchor) for c in containing[:MAX_SELECTED_CALLS]]
        event['containing_calls_truncated'] = len(containing) > MAX_SELECTED_CALLS
        event['direct_comparisons'] = direct_comparison(view, anchor)
        event['nearest_call_result_comparison'] = result_comparison(view, containing[0]) if containing else None
        event['callback_position_facts'] = [
            {'call_token_index': c['index'], 'callback_argument_is_whole_literal': b - a == 1 and a == anchor,
             'literal_is_fixed_conversion_function': token.kind == 'string' and v3['_unquote'](token) in CONVERSION_CALLBACKS,
             'runtime_binding_proven': False}
            for c in containing if role_of_call(view, c) in {'array_map', 'array_filter'}
            for a, b in c['args'][:1] if a <= anchor < b]
        event['constant_definitions'] = [constant_uses(view, c, v3) for c in containing
                                          if role_of_call(view, c) == 'constant_definition']
        if token.kind == 'string':
            event['sql_literal_structure'] = sql_structure(v3['_unquote'](token), v3, core)
        selected_calls.extend(c for c in containing if c not in selected_calls)
        events.append(event)
    definitions = local_definitions(view, selected_calls)
    constants_truncated = any(
        entry.get('uses_truncated', False)
        or any(use.get('enclosing_call_metadata_truncated', False) for use in entry.get('uses', []))
        for event in events for entry in event.get('constant_definitions', []))
    return {'schema': 'online-store-php-short-public-role-predicates/v1', 'events': events,
            'same_file_named_definition_candidates': definitions,
            'dynamic_constructs': {
                'variable_variable_tokens': any(t.kind == 'identifier' and t.value.startswith('$$') for t in view.tokens),
                'dynamic_call_names': any(c['identifier_private'].startswith('$') for c in view.calls),
                'symbol_table_or_eval_calls': any(c['identifier_private'].lower().lstrip('\\') in
                    {'eval', 'extract', 'parse_str', 'assert', 'create_function'} for c in view.calls),
                'heredoc_marker_present': '<<<' in text,
                'php_close_tag_present': '?>' in text,
            }, 'metadata_truncated': (view.truncated or definitions['definitions_truncated'] or constants_truncated
                                      or any(e.get('containing_calls_truncated', False) for e in events)),
            'native_php_parser_used': False, 'project_code_executed': False,
            'source_values_or_identifiers_output': False, 'literal_value_hashes_output': False,
            'scope_and_call_names_are_not_runtime_binding_proof': True,
            'all_original_holds_retained': True, 'transfer_allowed': False, 'automatic_allowance_created': False}


def self_test(core, v3, role):
    fixtures = [
        ('<?php $token = strpos($input, "SYNTHETIC_PRIVATE_MARKER") === 0;', 'string_position'),
        ('<?php $secret = array_map("intval", $input);', 'array_map'),
        ('<?php $key = Cfg::get("SYNTHETIC_PRIVATE_MARKER", "PRIVATE_FALLBACK_MARKER");', 'named_configuration_lookup'),
        ('<?php hash_hmac("sha256", $input, "SYNTHETIC_PRIVATE_MARKER");', 'hmac'),
        ('<?php $token = "1" === $input;', None),
        ('<?php $token = private_app_function("SYNTHETIC_PRIVATE_MARKER");', 'other_named_call'),
        ('<?php $token = $obj->strpos("SYNTHETIC_PRIVATE_MARKER");', 'other_member_method'),
        ('<?php $token = str_pad((string) random_int(0, 99), 2, "0");', 'string_padding'),
    ]
    count = 0
    for fixture, expected_role in fixtures:
        raw = fixture.encode('utf-8')
        findings = v3['scan_secrets_v3']('fixture.php', raw)
        require(bool(findings), 'php_short_fixture_has_no_findings')
        metadata = role['analyze']('fixture.php', raw, findings, core, v3)
        facts = analyze_supplement('fixture.php', raw, metadata, core, v3, role)
        encoded = json.dumps({'metadata': metadata, 'facts': facts}, ensure_ascii=False)
        require(all(marker not in encoded for marker in ('SYNTHETIC_PRIVATE_MARKER', 'PRIVATE_FALLBACK_MARKER',
                    'private_app_function', '$input', '$token', '$secret', '$key', '$obj')), 'php_short_fixture_leak')
        if expected_role:
            require(any(c['role'] == expected_role for event in facts['events'] for c in event.get('containing_calls', [])),
                    'php_short_fixture_role_failed')
        require(facts['all_original_holds_retained'] and not facts['transfer_allowed'], 'php_short_fixture_clearance')
        count += 1
    for query, expected in [('https://example.invalid/path?token=%s', True),
                            ('https://example.invalid/path?token=SYNTHETIC_PRIVATE_MARKER', False)]:
        fixture = '<?php $x = sprintf("' + query + '", $dynamic);'
        view = role['View'](fixture, '.php', core, v3)
        offset = fixture.index('?token=')
        facts = query_facts(fixture, offset, view, view.index_at(offset))
        require(facts['query_value_is_exact_printf_string_placeholder'] is expected,
                'php_short_fixture_query_failed')
        require('SYNTHETIC_PRIVATE_MARKER' not in json.dumps(facts), 'php_short_fixture_query_leak')
        count += 1
    sql = sql_structure("SELECT value FROM private_table WHERE name='SYNTHETIC_PRIVATE_MARKER'", v3, core)
    require(sql is not None and any(t.get('follows_name_column_equality') for t in sql['tokens'])
            and 'private_table' not in json.dumps(sql) and 'SYNTHETIC_PRIVATE_MARKER' not in json.dumps(sql),
            'php_short_fixture_sql_failed')
    composite = '<?php $token = "x" === $obj->field;'
    view = role['View'](composite, '.php', core, v3)
    index = next(i for i, token in enumerate(view.tokens) if token.kind == 'string')
    comparison = direct_comparison(view, index)
    require(len(comparison) == 1 and comparison[0]['full_operand_span_proven'] is False,
            'php_short_composite_operand_overclaim')
    fixture = ('<?php define("SYNTHETIC_TOKEN", "SYNTHETIC_PRIVATE_MARKER");' + '$x = SYNTHETIC_TOKEN;' * 270).encode()
    findings = v3['scan_secrets_v3']('fixture.php', fixture)
    metadata = role['analyze']('fixture.php', fixture, findings, core, v3)
    supplemented = analyze_supplement('fixture.php', fixture, metadata, core, v3, role)
    require(supplemented['metadata_truncated'] is True and any(d.get('uses_truncated', False)
            for event in supplemented['events'] for d in event.get('constant_definitions', [])),
            'php_short_aggregate_truncation_not_reported')
    require('SYNTHETIC_TOKEN' not in json.dumps(supplemented)
            and 'SYNTHETIC_PRIVATE_MARKER' not in json.dumps(supplemented), 'php_short_constant_name_leak')
    return {'synthetic_cases': count + 3, 'passed': True,
            'actual_key_and_fallback_literals_not_cleared': True, 'source_marker_leak_checks_passed': True}
