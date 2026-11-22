"""Pure validation and secret metadata for the two pinned original index.php aliases.

Native results are accepted only as closed-schema position/type metadata. No
source bytes, token text, heredoc labels/bodies, literal values or value hashes
are returned. Frozen scanners are unchanged, and every original hold remains.
"""
import collections
import json
import re

MAX_SOURCE = 16384
MAX_TOKENS = 12000
SYMBOLS = set('(){}[];,:.=+-*/%&|!<>?@~^$\\`') | {'other_symbol'}
NAME_KINDS = {'T_STRING', 'T_VARIABLE', 'T_NAME_QUALIFIED', 'T_NAME_FULLY_QUALIFIED', 'T_NAME_RELATIVE'}
NATIVE_KEYS = {'schema', 'status', 'php_version_id', 'token_parse_flag_used', 'source_size_bytes', 'token_count',
               'token_kind_counts', 'tokens', 'heredoc_blocks', 'source_bytes_reconstructed_exactly',
               'full_source_coverage', 'source_code_executed', 'raw_token_text_output',
               'raw_identifiers_output', 'literal_values_or_value_hashes_output'}
TOKEN_KEYS = {'index', 'kind', 'start_byte', 'end_byte', 'lf_line', 'lf_end_line', 'native_line'}
BLOCK_KEYS = {'start_token_index', 'start_marker_byte', 'body_start_byte', 'start_lf_line', 'body_start_lf_line',
              'label_bytes', 'syntax_kind', 'interior_token_kind_counts', 'interpolation_marker_token_count',
              'end_token_index', 'body_end_byte', 'end_marker_byte', 'end_lf_line', 'body_bytes',
              'complete_native_token_pair', 'raw_label_or_body_output'}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def finding_set(rows):
    return collections.Counter(canonical({k: v for k, v in r.items() if k != 'path'}) for r in rows)


def token_kind(value):
    return isinstance(value, str) and (value == 'SINGLE_SYMBOL' or re.fullmatch('T_[A-Z0-9_]{1,64}', value))


def require_counts(value):
    require(isinstance(value, dict) and len(value) <= 256
            and all(token_kind(k) and type(v) is int and 0 < v <= MAX_TOKENS for k, v in value.items()),
            'phpindex2_token_kind_counts_invalid')


def validate_native(value, raw):
    require(type(value) is dict and set(value) == NATIVE_KEYS
            and value['schema'] == 'online-store-native-php-token-metadata/v1' and value['status'] == 'parsed',
            'phpindex2_native_result_schema')
    require(type(value['php_version_id']) is int and 70000 <= value['php_version_id'] < 100000
            and value['token_parse_flag_used'] is True and value['source_bytes_reconstructed_exactly'] is True
            and value['full_source_coverage'] is True and value['source_code_executed'] is False
            and value['raw_token_text_output'] is False and value['raw_identifiers_output'] is False
            and value['literal_values_or_value_hashes_output'] is False
            and value['source_size_bytes'] == len(raw) <= MAX_SOURCE, 'phpindex2_native_result_contract')
    text = raw.decode('utf-8', 'strict')
    require(text.encode('utf-8') == raw, 'phpindex2_native_utf8_roundtrip')
    tokens = value['tokens']
    require(type(tokens) is list and 0 < len(tokens) == value['token_count'] <= MAX_TOKENS,
            'phpindex2_native_token_count')
    position, line, names, starts, ends = 0, 1, {}, [], []
    counts = collections.Counter()
    for index, row in enumerate(tokens):
        require(type(row) is dict and row.get('index') == index and token_kind(row.get('kind')),
                'phpindex2_native_token_row')
        kind = row['kind']
        expected_keys = set(TOKEN_KEYS)
        if kind == 'SINGLE_SYMBOL':
            expected_keys.add('symbol')
        if kind in NAME_KINDS:
            expected_keys.add('anonymous_name_id')
        if kind == 'T_CONSTANT_ENCAPSED_STRING':
            expected_keys.add('quote_kind')
        require(set(row) == expected_keys and type(row['start_byte']) is int and type(row['end_byte']) is int
                and row['start_byte'] == position < row['end_byte'] <= len(raw),
                'phpindex2_native_token_coverage_or_fields')
        data = raw[position:row['end_byte']]
        require(row['lf_line'] == line and row['lf_end_line'] == line + data.count(b'\n'),
                'phpindex2_native_lf_mapping')
        require((row['native_line'] is None if kind == 'SINGLE_SYMBOL' else
                 type(row['native_line']) is int and 1 <= row['native_line'] <= len(raw) + 1),
                'phpindex2_native_engine_line_metadata')
        if kind == 'SINGLE_SYMBOL':
            require(len(data) == 1 and row['symbol'] in SYMBOLS, 'phpindex2_native_symbol_metadata')
            char = data.decode('ascii', 'ignore')
            expected_symbol = char if char and char in SYMBOLS - {'other_symbol'} else 'other_symbol'
            require(row['symbol'] == expected_symbol, 'phpindex2_native_symbol_changed')
        if kind in NAME_KINDS:
            if data not in names:
                names[data] = len(names) + 1
            require(type(row['anonymous_name_id']) is int and row['anonymous_name_id'] == names[data],
                    'phpindex2_native_identifier_ordinal_changed')
        if kind == 'T_CONSTANT_ENCAPSED_STRING':
            quote = 'single' if data[:1] == b"'" else 'double' if data[:1] == b'"' else 'other'
            require(row['quote_kind'] == quote, 'phpindex2_native_quote_metadata_changed')
        # Reject offsets that split a UTF-8 character before mapping to the
        # original V3 character coordinate system. The text itself stays private.
        data.decode('utf-8', 'strict')
        starts.append(position)
        position, line = row['end_byte'], row['lf_end_line']
        ends.append(position)
        counts[kind] += 1
    require(position == len(raw), 'phpindex2_native_source_not_fully_covered')
    require_counts(value['token_kind_counts'])
    require(dict(counts) == value['token_kind_counts'], 'phpindex2_native_token_totals_changed')
    blocks = value['heredoc_blocks']
    require(type(blocks) is list and len(blocks) <= 8, 'phpindex2_native_heredoc_count')
    pairs, previous_end = [], -1
    for block in blocks:
        require(type(block) is dict and set(block) == BLOCK_KEYS, 'phpindex2_native_heredoc_fields')
        i, j = block['start_token_index'], block['end_token_index']
        require(type(i) is int and type(j) is int and previous_end < i < j < len(tokens)
                and tokens[i]['kind'] == 'T_START_HEREDOC' and tokens[j]['kind'] == 'T_END_HEREDOC'
                and block['start_marker_byte'] == starts[i] and block['body_start_byte'] == ends[i]
                and block['body_end_byte'] == starts[j] and block['end_marker_byte'] == ends[j]
                and block['start_lf_line'] == tokens[i]['lf_line']
                and block['body_start_lf_line'] == tokens[i]['lf_end_line']
                and block['end_lf_line'] == tokens[j]['lf_line']
                and block['body_bytes'] == starts[j] - ends[i]
                and block['complete_native_token_pair'] is True and block['raw_label_or_body_output'] is False,
                'phpindex2_native_heredoc_pair_mapping')
        require(type(block['label_bytes']) is int and 1 <= block['label_bytes'] <= 128
                and block['syntax_kind'] in {'nowdoc_single_quoted', 'heredoc_double_quoted', 'heredoc_unquoted'},
                'phpindex2_native_marker_metadata')
        interior = collections.Counter(t['kind'] for t in tokens[i + 1:j])
        require(type(block['interior_token_kind_counts']) is dict
                and block['interior_token_kind_counts'] == dict(interior), 'phpindex2_native_body_token_counts')
        markers = sum(interior[k] for k in ('T_VARIABLE', 'T_DOLLAR_OPEN_CURLY_BRACES', 'T_CURLY_OPEN'))
        require(type(block['interpolation_marker_token_count']) is int
                and block['interpolation_marker_token_count'] == markers, 'phpindex2_native_interpolation_count')
        pairs.append((i, j))
        previous_end = j
    require(len(pairs) == counts['T_START_HEREDOC'] == counts['T_END_HEREDOC'],
            'phpindex2_native_unpaired_heredoc')
    return value


def validate_native_error(value):
    fields = {'schema', 'status', 'error_class', 'error_line', 'error_message_output',
              'source_code_executed', 'literal_values_output'}
    require(type(value) is dict and set(value) == fields
            and value['schema'] == 'online-store-native-php-error/v1' and value['status'] == 'failed'
            and value['error_class'] in {'ParseError', 'Error', 'RuntimeException', 'Exception', 'OtherError'}
            and type(value['error_line']) is int and 0 <= value['error_line'] <= 100000
            and value['error_message_output'] is False and value['source_code_executed'] is False
            and value['literal_values_output'] is False, 'phpindex2_native_error_schema')
    return value


def validate_native_tests(value):
    require(type(value) is dict and set(value) == {'schema', 'status', 'php_version_id', 'cases',
                'synthetic_only', 'project_code_executed', 'literal_values_output'}
            and value['schema'] == 'online-store-native-php-selftests/v1'
            and value['status'] == 'selftests_passed' and value['cases'] == 7
            and type(value['php_version_id']) is int and 70000 <= value['php_version_id'] < 100000
            and value['synthetic_only'] is True and value['project_code_executed'] is False
            and value['literal_values_output'] is False, 'phpindex2_native_selftests_failed')
    return value


def body_scans(raw, body_start_line, base, v3):
    rows = []
    text = raw.decode('utf-8', 'strict')
    for region, body, offset in [('native_complete_body', raw, body_start_line - 1)]:
        found = base['scan_secrets']('native_heredoc_data.txt', body) + v3['scan_secrets_v3']('native_heredoc_data.txt', body)
        rows.extend({**{k: v for k, v in f.items() if k != 'path'},
                     'line': f.get('line', 1) + offset, 'region': region} for f in found)
    # Native anchor comparison and both frozen scanners use LF coordinates.
    # Do not let str.splitlines() treat a bare CR or Unicode separator as an
    # additional source line and silently shift reported original positions.
    source_lines = text.split('\n')
    if text.endswith('\n'):
        source_lines.pop()
    for number, line in enumerate(source_lines, body_start_line):
        body = line.encode('utf-8')
        found = base['scan_secrets']('native_heredoc_line.txt', body) + v3['scan_secrets_v3']('native_heredoc_line.txt', body)
        rows.extend({**{k: v for k, v in f.items() if k != 'path'},
                     'line': f.get('line', 1) + number - 1, 'region': 'native_body_independent_line'} for f in found)
    require(len(rows) <= 512, 'phpindex2_body_metadata_budget')
    return {'complete_body_and_every_line_scanned': True, 'body_lines': len(source_lines),
            'line_coordinate_system': 'original_lf_lines',
            'findings': rows, 'finding_count': len(rows), 'source_values_output': False,
            'finding_waivers': 0, 'body_payload_exported': False}


def analyze(name, raw, expected, native, prior, base, v3, telemetry):
    cleaned, changes, base_findings = base['sanitize_bytes'](name, raw)
    v3_findings = v3['scan_secrets_v3'](name, raw)
    original = base_findings + v3_findings
    require(cleaned == raw and not changes and finding_set(original) == finding_set(expected),
            'phpindex2_original_frozen_findings_changed')
    extra = telemetry['scan_client_telemetry_extra'](name, raw, base)
    require(not extra, 'phpindex2_supplemental_telemetry_changed')
    native = validate_native(native, raw)
    text = raw.decode('utf-8', 'strict')
    require(base['_decode'](raw) == text and v3['_decode'](raw) == text, 'phpindex2_source_decode_mismatch')
    lexed, unused_comments, errors = v3['_lex'](text)
    require(len(lexed) == 1090 and errors == [('heredoc_requires_native_token_review', 4645)],
            'phpindex2_historical_generic_lexer_metadata_changed')
    require(prior['source_sha256'] == '191c0e7b71eb49b1db7b5b6bc13e63ba069c7d01dd76ee1349ab2bed36fe1ac6'
            and prior['heuristic_only_not_native_php_parse'] is True and len(prior['blocks']) == 1,
            'phpindex2_prior_heuristic_identity')
    old = prior['blocks'][0]
    require(len(native['heredoc_blocks']) == 1, 'phpindex2_expected_one_native_heredoc')
    block = native['heredoc_blocks'][0]
    a, b = block['body_start_byte'], block['body_end_byte']
    marker_char = len(raw[:block['start_marker_byte']].decode('utf-8'))
    body = raw[a:b]
    body_chars = len(body.decode('utf-8'))
    historical = {'native_opener_matches_generic_lexer_offset': marker_char == 4645,
        'native_start_line_matches': block['start_lf_line'] == old['start_line'] == 100,
        'native_body_start_line_matches': block['body_start_lf_line'] == old['body_start_line'] == 101,
        'native_end_line_matches': block['end_lf_line'] == old['possible_end_line'] == 122,
        'native_body_characters_match': body_chars == old['body_chars'] == 728,
        'native_label_length_matches': block['label_bytes'] == old['label_chars'] == 4,
        'native_quoted_marker_matches': (block['syntax_kind'] != 'heredoc_unquoted') == old['quoted_label']}
    scans = body_scans(body, block['body_start_lf_line'], base, v3)
    return {'schema': 'online-store-phpindex2-native-review/v1', 'original_full_findings': original,
        'original_frozen_findings_exact': True, 'supplemental_telemetry_findings': extra,
        'native_metadata': native, 'native_body_characters': body_chars,
        'historical_heuristic_comparison': historical,
        'original_finding_native_anchor_uniquely_resolved': all(historical.values()),
        'old_generic_lexer_token_count': len(lexed), 'old_generic_lexer_error_count': len(errors),
        'native_body_secret_metadata': scans, 'native_body_scan_adds_no_allowance': True,
        'all_original_holds_retained': True, 'all_body_findings_retained': True,
        'source_payload_exported': False, 'native_body_exported': False,
        'literal_values_or_individual_hashes_output': False,
        'source_code_executed': False, 'project_dependencies_opened': False,
        'automatic_allowance_created': False, 'target_export_approved': False}


def self_test():
    raw = b'X'
    base = {'schema': 'online-store-native-php-token-metadata/v1', 'status': 'parsed', 'php_version_id': 80300,
        'token_parse_flag_used': True, 'source_size_bytes': 1, 'token_count': 1,
        'token_kind_counts': {'T_INLINE_HTML': 1}, 'tokens': [{'index': 0, 'kind': 'T_INLINE_HTML',
            'start_byte': 0, 'end_byte': 1, 'lf_line': 1, 'lf_end_line': 1, 'native_line': 1}],
        'heredoc_blocks': [], 'source_bytes_reconstructed_exactly': True, 'full_source_coverage': True,
        'source_code_executed': False, 'raw_token_text_output': False, 'raw_identifiers_output': False,
        'literal_values_or_value_hashes_output': False}
    require(validate_native(base, raw) == base, 'phpindex2_fixture_valid_metadata')
    cases = 1
    mutations = []
    x = json.loads(json.dumps(base)); x['tokens'][0]['raw_value'] = 'SyntheticSecretNotAllowed'; mutations.append(x)
    x = json.loads(json.dumps(base)); x['tokens'][0]['start_byte'] = 1; mutations.append(x)
    x = json.loads(json.dumps(base)); x['token_kind_counts']['T_INLINE_HTML'] = 2; mutations.append(x)
    x = json.loads(json.dumps(base)); x['tokens'][0]['lf_end_line'] = 2; mutations.append(x)
    x = json.loads(json.dumps(base)); x['source_code_executed'] = True; mutations.append(x)
    for x in mutations:
        rejected = False
        try:
            validate_native(x, raw)
        except ValueError:
            rejected = True
        require(rejected, 'phpindex2_fixture_mutation_not_rejected')
        cases += 1
    require(validate_native_tests({'schema': 'online-store-native-php-selftests/v1', 'status': 'selftests_passed',
        'php_version_id': 80300, 'cases': 7, 'synthetic_only': True, 'project_code_executed': False,
        'literal_values_output': False})['cases'] == 7, 'phpindex2_fixture_native_tests_schema')
    cases += 1
    line_inputs = []
    def capture(path, data):
        if path == 'native_heredoc_line.txt':
            line_inputs.append(data)
        return []
    result = body_scans('a\rb\u2028c\nd\n'.encode('utf-8'), 10,
                       {'scan_secrets': capture}, {'scan_secrets_v3': lambda path, data: []})
    require(line_inputs == ['a\rb\u2028c'.encode('utf-8'), b'd'] and result['body_lines'] == 2,
            'phpindex2_fixture_body_lf_coordinates')
    cases += 1
    return {'cases': cases, 'passed': True, 'synthetic_only': True, 'native_php_executed_locally': False}
