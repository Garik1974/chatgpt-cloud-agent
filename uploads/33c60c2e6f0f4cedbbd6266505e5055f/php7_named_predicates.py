"""Pure exact follow-up predicates for three already diagnosed PHP contents.

No project execution, file access, dependency inspection, waiver or payload
output. Token values stay private; only fixed syntax predicates are returned.
"""
import collections
import json
import re

ADMIN = '629f8c2c2645367b8363753c916e4cf5f60cb9d532649a77c120f2dc11554ef8'
SUGGEST = '9c72afb1365b8d8e080b051925534d5c9ea6bba86a828a11de008c695226533a'
CARRIERS = 'd8e22b2866f9627de645801daba8f50d35d3ee9a545ba29e230f071e3226b8b2'
QUERY = re.compile(r'(?i)[?&](password|passwd|pwd|api[_-]?key|access[_-]?token|secret|auth[_-]?token|token|key)=([^&\s<>"\']{1,512})')


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def findings_equal(left, right):
    def key(row):
        return canonical({k: v for k, v in row.items() if k != 'path'})
    return collections.Counter(map(key, left)) == collections.Counter(map(key, right))


def simple_literal(token, v3):
    require(token.kind == 'string' and len(token.value) >= 2
            and token.value[0] in {'"', "'"} and token.value[-1] == token.value[0],
            'php7_literal_token_shape_changed')
    require('\\' not in token.value and not (token.value[0] == '"' and '$' in token.value),
            'php7_literal_escape_or_interpolation')
    return v3['_unquote'](token)


def exact_call(tokens, pairs, v3, index, count):
    require(index + 1 in pairs and tokens[index].kind == 'identifier'
            and tokens[index + 1].value == '(', 'php7_named_call_shape_changed')
    args = v3['_arguments'](tokens, index + 1, pairs)
    require(len(args) == count, 'php7_argument_count_changed')
    return args, pairs[index + 1]


def admin_facts(tokens, pairs, v3):
    require((tokens[1227].start, tokens[1227].end) == (10032, 10067)
            and tokens[1221].start == 10008, 'php7_admin_anchor_changed')
    args, close = exact_call(tokens, pairs, v3, 1213, 2)
    require(args == [(1215, 1226), (1227, 1228)] and close == 1228,
            'php7_admin_argument_bounds_changed')
    values = [t.value for t in tokens[1213:1231]]
    syntax = (tokens[1213].value.lower().lstrip('\\') == 'stripos'
        and values[1:3] == ['(', '('] and values[3].lower() == 'string'
        and values[4:8] == [')', '(', '$_SERVER', '[']
        and values[9:11] == [']', '??'] and simple_literal(tokens[1224], v3) == ''
        and values[12:14] == [')', ','] and values[15:18] == [')', '===', '0'])
    return {'finding_index': 0, 'anchor_token_index': 1227, 'anchor_char_offset': 10032,
        'server_key_token_index': 1221, 'stripos_full_condition_exact': syntax,
        'exact_server_superglobal': tokens[1219].value == '$_SERVER',
        'exact_content_type_key': simple_literal(tokens[1221], v3) == 'CONTENT_TYPE',
        'exact_public_form_urlencoded_mime': simple_literal(tokens[1227], v3) == 'application/x-www-form-urlencoded',
        'condition_end_token_exclusive': 1231, 'runtime_binding_proven': False,
        'literal_values_output': False, 'automatic_clearance': False}


def table_position(prefix, suffix, v3):
    # One fixed neutral identifier permits locating the interpolated table
    # position without returning either SQL fragment or the real table name.
    neutral = 'offline_review_table_identifier'
    require(neutral not in prefix + suffix and len(prefix) + len(suffix) < 1024,
            'php7_sql_neutral_or_length_changed')
    text = prefix + neutral + suffix
    tokens, comments, errors = v3['_lex'](text, sql=True, js=False)
    start, end = len(prefix), len(prefix) + len(neutral)
    matches = [i for i, t in enumerate(tokens) if t.start <= start and end <= t.end
               and (t.kind == 'identifier' and t.value == neutral
                    or t.kind == 'string' and t.value == '`' + neutral + '`')]
    position_ok, quoting = False, 'unresolved'
    if len(matches) == 1:
        index = matches[0]
        token = tokens[index]
        quoting = 'backtick_identifier' if token.kind == 'string' else 'bare_identifier'
        position_ok = (index > 0 and index + 1 < len(tokens)
            and tokens[index - 1].kind == 'identifier'
            and tokens[index - 1].value.lower() in {'from', 'join'}
            and tokens[index + 1].kind == 'identifier'
            and tokens[index + 1].value.lower() in {'where', 'join', 'left', 'right', 'inner', 'order', 'limit'}
            and tokens[0].kind == 'identifier' and tokens[0].value.lower() == 'select'
            and not comments and not errors and not any(t.value == ';' for t in tokens))
    return {'neutral_identifier_unique': len(matches) == 1,
        'selected_table_operand_between_sql_keywords': position_ok,
        'table_quoting': quoting, 'prefix_suffix_token_count': len(tokens),
        'prefix_suffix_lexer_error_count': len(errors), 'prefix_suffix_comment_count': len(comments),
        'prefix_suffix_values_output': False, 'full_dynamic_sql_parsed': False,
        'native_sql_parser_used': False, 'sql_executed': False}


def suggest_facts(tokens, pairs, v3):
    require(tokens[121].start == 2318 and tokens[1964].start == 9904,
            'php7_suggest_anchor_changed')
    args, close = exact_call(tokens, pairs, v3, 117, 2)
    require(args == [(119, 120), (121, 122)] and close == 122,
            'php7_define_argument_bounds_changed')
    name, value = simple_literal(tokens[119], v3), simple_literal(tokens[121], v3)
    uses = [index for index, token in enumerate(tokens)
            if token.kind == 'identifier' and token.value == name
            or token.kind == 'string' and v3['_unquote'](token) == name]
    query_args, query_close = exact_call(tokens, pairs, v3, 1960, 1)
    require(query_args == [(1962, 1971)] and query_close == 1971,
            'php7_query_argument_bounds_changed')
    prefix, suffix = simple_literal(tokens[1962], v3), simple_literal(tokens[1966], v3)
    concatenation = (tokens[1963].value == tokens[1965].value == tokens[1967].value == tokens[1969].value == '.'
        and tokens[1964].kind == tokens[1968].kind == 'identifier' and tokens[1970].kind == 'string'
        and tokens[1964].value == name and tokens[1959].value == '->')
    return {'finding_index': 0, 'anchor_token_index': 121, 'anchor_char_offset': 2318,
        'named_define_call': tokens[117].value.lower().lstrip('\\') == 'define',
        'constant_is_complete_second_argument': True,
        'constant_value_sql_identifier_syntax': bool(re.fullmatch('[A-Za-z_][A-Za-z0-9_]{0,63}', value)),
        'constant_name_uses_complete': True, 'constant_name_use_count': len(uses),
        'constant_name_uses_exact_prior_indices': uses == [114, 119, 1964],
        'query_call_is_named_member_query': tokens[1960].value.lower() == 'query' and tokens[1959].value == '->',
        'query_call_argument_count': 1, 'query_concatenation_exact': concatenation,
        'query_table_constant_token_index': 1964, 'table_position': table_position(prefix, suffix, v3),
        'runtime_database_binding_proven': False, 'cross_file_constant_uses_proven': False,
        'constant_name_or_value_output': False, 'automatic_clearance': False}


def placeholder_predicates(value):
    return {'bare_php_variable_syntax': bool(re.fullmatch(r'\$[A-Za-z_][A-Za-z0-9_]*', value)),
        'ellipsis_only': bool(re.fullmatch(r'(?:\.{3,}|…+)', value)),
        'ellipsis_with_one_documentation_closer': bool(re.fullmatch(r'(?:\.{3,}|…+)[)\]}`]', value)),
        'fixed_redaction_marker': value.casefold() in {'[redacted]', '[masked]', '[omitted]'},
        'fixed_two_character_upper_x_placeholder': value == 'XX',
        'short_punctuation_only': bool(value and re.fullmatch(r'[^\w\s]+', value)),
        'credential_status_proven': False, 'automatic_clearance': False}


def carriers_facts(text, comments):
    match = QUERY.match(text, 15516)
    require(match is not None and len(match[2]) == 2, 'php7_query_anchor_changed')
    containers = [(start, start + len(body)) for start, body in comments
                  if start <= match.start() and match.end() <= start + len(body)]
    return {'finding_index': 0, 'anchor_char_offset': 15516,
        'exact_frozen_query_match': True, 'query_value_length': 2,
        'complete_query_inside_comment': len(containers) == 1,
        'query_value_start_char': match.start(2), 'query_value_end_char': match.end(2),
        'placeholder_syntax': placeholder_predicates(match[2]),
        'url_query_or_comment_values_output': False, 'automatic_clearance': False}


def analyze(path, raw, source_sha, expected, v3):
    found = v3['scan_secrets_v3'](path, raw)
    require(findings_equal(found, expected) and len(found) == 1,
            'php7_full_frozen_findings_changed')
    text = v3['_decode'](raw)
    require(type(text) is str, 'php7_decode_failed')
    tokens, comments, errors = v3['_lex'](text)
    require(not errors and len(tokens) < 30000, 'php7_lexer_or_token_budget')
    pairs = v3['_pairs'](tokens)
    if source_sha == ADMIN:
        facts = admin_facts(tokens, pairs, v3)
    elif source_sha == SUGGEST:
        facts = suggest_facts(tokens, pairs, v3)
    else:
        require(source_sha == CARRIERS, 'php7_content_outside_exact_scope')
        facts = carriers_facts(text, comments)
    return {'schema': 'online-store-php7-named-predicates/v1', 'source_sha256': source_sha,
        'source_size_bytes': len(raw), 'original_full_frozen_v3_findings': found,
        'frozen_findings_reproduced_exactly': True, 'lexer_error_count': 0,
        'facts': facts, 'literal_values_or_individual_hashes_output': False,
        'source_text_output': False, 'project_code_executed': False,
        'dependencies_or_protected_configs_opened': False, 'metadata_truncated': False,
        'all_original_holds_retained': True, 'automatic_allowance_created': False, 'transfer_allowed': False}


def self_test(v3):
    tests = []

    def test(name, value):
        require(value, 'php7_synthetic_test_failed')
        tests.append(name)
    test('bare_php_variable_syntax', placeholder_predicates('$x')['bare_php_variable_syntax'])
    test('ordinary_short_literal_not_variable', not placeholder_predicates('a7')['bare_php_variable_syntax'])
    test('ellipsis_with_backtick_metadata_only', placeholder_predicates('…`')['ellipsis_with_one_documentation_closer']
         and not placeholder_predicates('…`')['credential_status_proven'])
    test('short_punctuation_not_clearance', placeholder_predicates('??')['short_punctuation_only']
         and not placeholder_predicates('??')['automatic_clearance'])
    test('bare_table_position', table_position('SELECT id FROM ', ' WHERE ', v3)['selected_table_operand_between_sql_keywords'])
    test('quoted_table_position', table_position('SELECT id FROM `', '` WHERE ', v3)['selected_table_operand_between_sql_keywords'])
    test('select_expression_not_table', not table_position('SELECT ', ' FROM other', v3)['selected_table_operand_between_sql_keywords'])
    test('semicolon_reject', not table_position('SELECT id FROM ', '; WHERE ', v3)['selected_table_operand_between_sql_keywords'])
    marker = 'SyntheticPrivateColumnNeverOutput'
    result = table_position('SELECT ' + marker + ' FROM ', ' WHERE ', v3)
    test('private_sql_identifier_not_output', marker.encode() not in canonical(result))
    test('unknown_credential_not_output', b'SyntheticSecretA7' not in canonical(placeholder_predicates('SyntheticSecretA7')))
    return {'passed': len(tests), 'failed': 0, 'cases': tests,
            'synthetic_only': True, 'source_payloads_read': False}
