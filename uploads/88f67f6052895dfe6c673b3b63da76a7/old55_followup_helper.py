"""Passive, metadata-only diagnostics for the exact old55 SQL payload.

No I/O, source execution, SQL execution, database connection or approval.
Identifiers outside the already reviewed schema are ordinal labels. Literal
values, rows and hashes of values are never returned. Original gate failures
remain visible; analysis views never become a substitute source-gate pass.
"""
import bisect
import collections
import json
import re

MAX_BYTES = 1024 * 1024
MAX_LITERAL_DETAILS = 128
MAX_ENCODING_DETAILS = 128
MAX_ENCODING_ERRORS = 4096
MAX_SHAPE_TOKENS = 512
KEYWORDS = frozenset('ALTER AND AS ASC BEFORE BEGIN BY CALL CASCADE CASE CHARACTER CHECK COLLATE COLUMN COMMIT CONSTRAINT CREATE DATABASE DEFAULT DEFINER DELETE DESC DISABLE DISTINCT DO DROP EACH ELSE ELSEIF ENABLE END ENGINE EVENT EXISTS FALSE FOR FOREIGN FROM FUNCTION GENERATED GRANT IF IGNORE IN INDEX INSERT INTO IS KEY KEYS LIKE LIMIT LOCK MATCH NEW NOT NULL OLD ON OR ORDER PRIMARY PROCEDURE REFERENCES REPLACE RETURN REVOKE ROW SCHEMA SECURITY SELECT SET SIGNAL SQL SQLSTATE TABLE THEN TRIGGER TRUE TRUNCATE UNLOCK UPDATE USE USING VALUE VALUES VIEW WHEN WHERE WHILE WITH NAMES CURRENT_TIMESTAMP AUTO_INCREMENT DELIMITER TEMPORARY AFTER'.split())
SYMBOLS = frozenset('(),;.=+-*/<>!:%|&^~?')
MUTATING = frozenset(('INSERT','REPLACE','UPDATE','DELETE','SET','TRUNCATE','ALTER','DROP','CREATE','CALL'))
ROLE_NAMES = {
    'CHARACTER_SET_CLIENT':'client_charset', 'CHARACTER_SET_RESULTS':'result_charset',
    'CHARACTER_SET_CONNECTION':'connection_charset', 'COLLATION_CONNECTION':'connection_collation',
    'SQL_MODE':'sql_mode', 'TIME_ZONE':'time_zone', 'SQL_NOTES':'sql_notes',
    'UNIQUE_CHECKS':'unique_checks', 'FOREIGN_KEY_CHECKS':'foreign_key_checks',
    'SQL_LOG_BIN':'binary_log', 'AUTOCOMMIT':'autocommit',
    'SAVED_CS_CLIENT':'saved_client_charset', 'SAVED_CS_RESULTS':'saved_result_charset',
    'SAVED_COL_CONNECTION':'saved_connection_collation', 'SAVED_SQL_MODE':'saved_sql_mode',
    'SAVED_TIME_ZONE':'saved_time_zone',
    'OLD_CHARACTER_SET_CLIENT':'saved_client_charset', 'OLD_CHARACTER_SET_RESULTS':'saved_result_charset',
    'OLD_COLLATION_CONNECTION':'saved_connection_collation', 'OLD_SQL_MODE':'saved_sql_mode',
    'OLD_TIME_ZONE':'saved_time_zone', 'OLD_SQL_NOTES':'saved_sql_notes',
    'OLD_UNIQUE_CHECKS':'saved_unique_checks', 'OLD_FOREIGN_KEY_CHECKS':'saved_foreign_key_checks',
    'OLD_SQL_LOG_BIN':'saved_binary_log', 'OLD_AUTOCOMMIT':'saved_autocommit',
}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def lexical_report():
    return {'ordinary_line_comments': 0, 'ordinary_block_comments': 0, 'optimizer_hint_comments': 0,
            'conditional_comments': [], 'warnings': set(),
            'decoded_literal_rule_counts': collections.Counter(), 'literal_tokens': 0}


def rule_counts(findings):
    counts = collections.Counter()
    for finding in findings:
        rule, severity, count = finding.get('rule'), finding.get('severity'), finding.get('count', 1)
        require(isinstance(rule, str) and re.fullmatch('[A-Za-z0-9_.-]{1,160}', rule)
                and severity in {'info','review','block'} and type(count) is int and 0 <= count <= 1000000,
                'unexpected_frozen_finding_metadata')
        counts[(rule, severity)] += count
    return [{'rule': rule, 'severity': severity, 'count': count}
            for (rule, severity), count in sorted(counts.items())]


def tokenize(raw, parser, base, v3):
    report = lexical_report()
    tokens = list(parser['lex_sql'](raw, base, v3, report))
    return tokens, report


def statements(tokens, parser):
    result, current = [], []
    for token in tokens:
        if parser['symbol'](token, ';'):
            if current:
                result.append(current)
                current = []
        else:
            current.append(token)
    if current:
        result.append(current)
    return result


def role(token):
    if token[0] not in {'word','id'}:
        return None
    value = token[1]
    name = value.lstrip('@').upper()
    known = ROLE_NAMES.get(name)
    if known:
        return {'role': known, 'reference': 'system_variable' if value.startswith('@@') else
                'user_variable' if value.startswith('@') else 'session_variable'}
    return None


class Shape:
    def __init__(self):
        self.identifiers = {}

    def token(self, token):
        kind, value, metadata, unused_origin = token
        if kind == 'word' and value.upper() in KEYWORDS:
            return {'kind': 'keyword', 'name': value.upper()}
        if kind in {'word','id'}:
            known = role(token)
            if known:
                return {'kind': 'standard_session_role', **known}
            key = value.casefold()
            if key not in self.identifiers:
                self.identifiers[key] = 'identifier_' + str(len(self.identifiers) + 1)
            return {'kind': 'identifier', 'ordinal': self.identifiers[key],
                    'quoted': kind == 'id', 'variable_reference': value.startswith('@')}
        if kind == 'str':
            return {'kind': 'literal', 'state': 'nonempty' if metadata['nonempty'] else 'empty',
                    'literal_kind': metadata['literal_kind'], 'credential_key_label': metadata['credential_key_label'],
                    'fixed_rule_categories': metadata['rules']}
        if kind == 'num':
            return {'kind': 'number'}
        if kind == 'sym' and value in SYMBOLS:
            return {'kind': 'symbol', 'symbol': value}
        return {'kind': 'unsupported_token'}

    def sequence(self, tokens):
        return {'tokens': [self.token(token) for token in tokens[:MAX_SHAPE_TOKENS]],
                'token_count': len(tokens), 'truncated': len(tokens) > MAX_SHAPE_TOKENS}


def set_diagnostic(tokens, ordinal, parser, shapes):
    assignments = []
    for assignment in parser['split_comma'](tokens[1:]):
        eq = next((i for i, token in enumerate(assignment) if parser['symbol'](token, '=')), None)
        if eq is None:
            assignments.append({'grammar': 'unsupported_no_assignment', 'shape': shapes.sequence(assignment)})
            continue
        lhs, rhs = assignment[:eq], assignment[eq + 1:]
        left = role(lhs[-1]) if lhs else None
        right = role(rhs[0]) if len(rhs) == 1 else None
        category = 'other_requires_review'
        if left and right:
            if left['role'] == 'saved_' + right['role'] and left['reference'] == 'user_variable' and right['reference'] == 'system_variable':
                category = 'capture_standard_session_role'
            elif right['role'] == 'saved_' + left['role'] and right['reference'] == 'user_variable':
                category = 'restore_standard_session_role'
        state, unused_label = parser['value_state'](rhs)
        assignments.append({'grammar': category, 'left_standard_role': left, 'right_standard_role': right,
                            'right_value_state': state, 'shape': shapes.sequence(assignment)})
    return {'statement_ordinal': ordinal, 'line': tokens[0][3]['line'], 'assignments': assignments}


def literal_and_region_scan(raw, base, v3):
    """Track exact lexical regions and probe decoded literals without retaining values."""
    text = raw.decode('latin1')
    starts = [0] + [m.end() for m in re.finditer('\n', text)]
    regions, client_opaque, literal_details = [], [], []
    aggregate = collections.Counter()
    literal_count, detail_count = 0, 0
    decode_modes = collections.Counter()
    errors = []
    escape_map = {'0':'\0','b':'\b','n':'\n','r':'\r','t':'\t','Z':'\x1a'}

    def line(position):
        return bisect.bisect_right(starts, position)

    def quoted(pos, end, quote):
        value, index = [], pos + 1
        while index < end:
            char = text[index]
            if char == '\\' and quote != '`':
                if index + 1 >= end:
                    raise ValueError('followup_unterminated_literal_escape')
                value.append(escape_map.get(text[index + 1], text[index + 1]))
                index += 2
            elif char == quote:
                if index + 1 < end and text[index + 1] == quote:
                    value.append(quote)
                    index += 2
                else:
                    return ''.join(value), index + 1
            else:
                value.append(char)
                index += 1
        raise ValueError('followup_unterminated_literal')

    def probe(data, ordinal, position):
        nonlocal detail_count
        views = [('decoded_original_bytes', data),
                 ('decoded_latin1_utf8_analysis_only', data.decode('latin1').encode('utf-8'))]
        if b'\0' in data:
            views.append(('decoded_nul_escaped_analysis_only', data.decode('latin1').replace('\0', '\\0').encode('utf-8')))
        for label, view in views:
            found = base['scan_secrets']('old55_followup/literal.txt', view)
            found += v3['scan_secrets_v3']('old55_followup/literal.txt', view)
            for f in rule_counts(found):
                aggregate[(label, f['rule'], f['severity'])] += f['count']
                detail_count += 1
                if len(literal_details) < MAX_LITERAL_DETAILS:
                    literal_details.append({'literal_ordinal': ordinal, 'source_line': line(position),
                                            'view': label, **f})
        try:
            decoded = data.decode('utf-8', 'strict')
            decode_modes['utf8'] += 1
        except UnicodeDecodeError:
            try:
                decoded = data.decode('cp1251', 'strict')
                decode_modes['cp1251'] += 1
            except UnicodeDecodeError:
                decoded = None
                decode_modes['unsupported_binary_or_encoding'] += 1
        if decoded is not None and decoded.lstrip().startswith(('{','[')):
            try:
                parsed = json.loads(decoded)
            except (ValueError, RecursionError):
                decode_modes['container_like_not_valid_json'] += 1
            else:
                # The JSON text was already scanned in full; this pass records
                # only key/category/value-state counts, never names or values.
                pending, visited = [parsed], 0
                while pending:
                    item = pending.pop()
                    visited += 1
                    require(visited <= 20000, 'decoded_json_node_limit')
                    if isinstance(item, dict):
                        for key, value in item.items():
                            category = v3['_classify'](key) if isinstance(key, str) else None
                            if category:
                                fixed = category if category in {'cookie','password','authorization','secret','key','token','ambiguous','environment_key','hmac_key'} else 'other_sensitive'
                                state = 'null' if value is None else 'empty' if value == '' else 'nonempty_or_container'
                                aggregate[('decoded_json_roles', 'json.' + fixed + '.' + state, 'review')] += 1
                            if isinstance(value, (dict, list)):
                                pending.append(value)
                    elif isinstance(item, list):
                        pending.extend(v for v in item if isinstance(v, (dict, list)))

    def walk(begin, end, conditional=False):
        nonlocal literal_count
        index = begin
        while index < end:
            if text.startswith('/*', index):
                stop = text.find('*/', index + 2, end)
                require(stop >= 0, 'followup_unterminated_comment')
                is_conditional = text.startswith('/*!', index)
                client_opaque.append((index, stop + 2, 'conditional_comment' if is_conditional else 'ordinary_comment'))
                if is_conditional:
                    walk(index + 3, stop, True)
                else:
                    regions.append((index, stop + 2, 'ordinary_comment'))
                index = stop + 2
            elif text[index] == '#' or text.startswith('--', index) and (index + 2 == end or ord(text[index + 2]) <= 32):
                stop = text.find('\n', index, end)
                stop = end if stop < 0 else stop
                regions.append((index, stop, 'ordinary_comment'))
                client_opaque.append((index, stop, 'ordinary_comment'))
                index = stop
            elif text[index] in "'\"`":
                quote, start = text[index], index
                value, index = quoted(index, end, quote)
                kind = 'quoted_identifier' if quote == '`' else 'literal'
                regions.append((start, index, kind))
                if not conditional:
                    client_opaque.append((start, index, kind))
                if kind == 'literal':
                    literal_count += 1
                    probe(value.encode('latin1'), literal_count, start)
                # The decoded value is discarded on the next iteration.
            else:
                index += 1
    walk(0, len(text))
    regions.sort()
    client_opaque.sort()
    return {'regions': regions, 'client_opaque': client_opaque,
            'literal_count': literal_count, 'decoded_literal_decode_counts': dict(decode_modes),
            'decoded_literal_rule_counts': [{'view': view, 'rule': rule, 'severity': severity, 'count': count}
                for (view, rule, severity), count in sorted(aggregate.items())],
            'decoded_literal_finding_details': literal_details,
            'decoded_literal_detail_count': detail_count,
            'decoded_literal_details_truncated': detail_count > MAX_LITERAL_DETAILS,
            'errors': errors}


def encoding_diagnostic(raw, regions):
    starts = [0] + [m.end() for m in re.finditer(b'\n', raw)]
    bounds = [r[0] for r in regions]

    def location(pos):
        index = bisect.bisect_right(bounds, pos) - 1
        region = regions[index][2] if index >= 0 and regions[index][0] <= pos < regions[index][1] else 'outside_classified_literal_or_comment'
        return {'byte_offset': pos, 'line': bisect.bisect_right(starts, pos), 'region': region}

    failures, cursor, byte_count, category_counts = [], 0, 0, collections.Counter()
    complete, strict_utf8 = True, True
    while cursor < len(raw):
        try:
            raw[cursor:].decode('utf-8', 'strict')
            break
        except UnicodeDecodeError as exc:
            strict_utf8 = False
            begin, end = cursor + exc.start, cursor + exc.end
            require(end > begin, 'encoding_progress_invalid')
            category_counts[location(begin)['region']] += 1
            byte_count += end - begin
            if len(failures) < MAX_ENCODING_DETAILS:
                failures.append({**location(begin), 'invalid_sequence_bytes': end - begin})
            cursor = end
            if sum(category_counts.values()) >= MAX_ENCODING_ERRORS:
                complete = cursor >= len(raw)
                break
    cp_positions = [i for i, value in enumerate(raw) if value == 0x98]
    nul_positions = [i for i, value in enumerate(raw) if value == 0]
    controls = [i for i, value in enumerate(raw) if value < 32 and value not in (9, 10, 13)]
    def positions(values):
        return {'count': len(values), 'positions': [location(p) for p in values[:MAX_ENCODING_DETAILS]],
                'details_truncated': len(values) > MAX_ENCODING_DETAILS,
                'region_counts': dict(collections.Counter(location(p)['region'] for p in values))}
    return {'strict_utf8_valid': strict_utf8, 'utf8_invalid_sequence_count': sum(category_counts.values()),
            'utf8_invalid_bytes': byte_count, 'utf8_error_regions': dict(category_counts),
            'utf8_error_details': failures, 'utf8_error_enumeration_complete': complete,
            'strict_cp1251_valid': not cp_positions, 'cp1251_undefined_byte_positions': positions(cp_positions),
            'nul_positions': positions(nul_positions), 'non_text_c0_controls': positions(controls),
            'literal_bytes_or_values_returned': False}


def client_segments(raw, opaque):
    """Split client SQL; raw spans and semantic spans remain separate."""
    text = raw.decode('latin1')
    starts = [0] + [m.end() for m in re.finditer('\n', text)]
    by_start = {a: (b, kind) for a, b, kind in opaque}
    index, begin, seen, delimiter = 0, 0, False, ';'
    semantic_begin, semantic_end = None, None
    result, directives = [], []
    while index < len(text):
        if index == 0 or text[index - 1] == '\n':
            stop = text.find('\n', index)
            stop = len(text) if stop < 0 else stop
            match = re.fullmatch(r'[ \t]*DELIMITER[ \t]+(\S{1,16})[ \t\r]*', text[index:stop], re.I)
            if match:
                require(not seen, 'delimiter_inside_pending_statement')
                require(match[1] in {';', ';;'}, 'unsupported_client_delimiter')
                delimiter = match[1]
                directives.append({'line': bisect.bisect_right(starts, index),
                                   'delimiter_class': 'single_semicolon' if delimiter == ';' else 'double_semicolon'})
                index = stop + (stop < len(text))
                begin, seen = index, False
                semantic_begin, semantic_end = None, None
                continue
        region = by_start.get(index)
        if region:
            stop, kind = region
            if kind != 'ordinary_comment':
                if semantic_begin is None:
                    semantic_begin = index
                semantic_end = stop
                seen = True
            index = stop
            continue
        if text.startswith(delimiter, index):
            if seen:
                require(semantic_begin is not None and
                        begin <= semantic_begin < semantic_end <= index,
                        'client_semantic_span_invalid')
                result.append({'start': begin, 'end': index,
                               'start_line': bisect.bisect_right(starts, begin),
                               'end_line': bisect.bisect_right(starts, index),
                               'semantic_start': semantic_begin, 'semantic_end': semantic_end,
                               'semantic_start_line': bisect.bisect_right(starts, semantic_begin),
                               'semantic_end_line': bisect.bisect_right(starts, semantic_end - 1)})
            index += len(delimiter)
            begin, seen = index, False
            semantic_begin, semantic_end = None, None
        else:
            if not text[index].isspace():
                if semantic_begin is None:
                    semantic_begin = index
                semantic_end = index + 1
                seen = True
            index += 1
    require(not seen, 'unterminated_client_statement')
    return result, directives, delimiter == ';'


def semantic_segment_candidates(segments, source_line):
    """A line-only source location may remain ambiguous; never guess."""
    return [seg for seg in segments
            if seg['semantic_start_line'] <= source_line <= seg['semantic_end_line']]


def self_test_client_segments():
    """Synthetic bytes only; no I/O, project code, SQL execution or values output."""
    checked = 0

    def opaque_blocks(raw, marker, closing, kind):
        regions, begin = [], 0
        while True:
            begin = raw.find(marker, begin)
            if begin < 0:
                return regions
            end = raw.find(closing, begin + len(marker))
            require(end >= 0, 'selftest_opaque_fixture')
            end += len(closing)
            regions.append((begin, end, kind))
            begin = end

    for raw in (b'SET x=1;\nSET y=2;\n', b'SET x=1;\r\nSET y=2;\r\n'):
        seg, dirs, restored = client_segments(raw, [])
        require(len(seg) == 2 and not dirs and restored and
                sum(s['start_line'] <= 1 <= s['end_line'] for s in seg) == 2 and
                len(semantic_segment_candidates(seg, 1)) == 1 and
                len(semantic_segment_candidates(seg, 2)) == 1,
                'selftest_newline_boundary')
        checked += 1
    raw = (b'DELIMITER ;;\n'
           b'CREATE TRIGGER t BEFORE INSERT ON q FOR EACH ROW BEGIN SET x=1; SET y=2; END;;\n'
           b'DELIMITER ;\nSET x=0;\nSET y=0;\n')
    seg, dirs, restored = client_segments(raw, [])
    require(len(seg) == 3 and [d['line'] for d in dirs] == [1, 3] and restored and
            len(semantic_segment_candidates(seg, 2)) == 1 and
            len(semantic_segment_candidates(seg, 4)) == 1 and
            len(semantic_segment_candidates(seg, 5)) == 1,
            'selftest_custom_delimiter')
    checked += 1
    raw = b'/* lead */\nSET x=1 /* tail */;\n/* next */\nSET y=2;\n'
    seg, unused, restored = client_segments(raw, opaque_blocks(raw, b'/*', b'*/', 'ordinary_comment'))
    require(len(seg) == 2 and restored and
            [s['semantic_start_line'] for s in seg] == [2, 4] and
            [s['semantic_end_line'] for s in seg] == [2, 4],
            'selftest_ordinary_comments')
    checked += 1
    raw = b'/*!50003 SET x=1 */;\n/*!50003 SET y=2 */;\n'
    seg, unused, restored = client_segments(raw, opaque_blocks(raw, b'/*!', b'*/', 'conditional_comment'))
    require(len(seg) == 2 and restored and len(semantic_segment_candidates(seg, 1)) == 1 and
            len(semantic_segment_candidates(seg, 2)) == 1, 'selftest_conditional_comments')
    checked += 1
    raw = b"SET x='a; b';\nSET y=2;\n"
    first, last = raw.index(b"'"), raw.rindex(b"'") + 1
    seg, unused, restored = client_segments(raw, [(first, last, 'literal')])
    require(len(seg) == 2 and restored and len(semantic_segment_candidates(seg, 1)) == 1,
            'selftest_literal_delimiter')
    checked += 1
    seg, unused, restored = client_segments(b'SET x=1; SET y=2;\n', [])
    require(restored and len(semantic_segment_candidates(seg, 1)) == 2,
            'selftest_same_line_remains_ambiguous')
    checked += 1
    raw = b'/*!\n50003 SET x=1\n*/;\nSET y=2;\n'
    seg, unused, restored = client_segments(raw, opaque_blocks(raw, b'/*!', b'*/', 'conditional_comment'))
    require(len(seg) == 2 and restored and len(semantic_segment_candidates(seg, 2)) == 1 and
            len(semantic_segment_candidates(seg, 4)) == 1,
            'selftest_multiline_conditional')
    checked += 1
    for raw, expected in (
        (b'SET x=1\nDELIMITER ;;\n', 'delimiter_inside_pending_statement'),
        (b'DELIMITER $$\n', 'unsupported_client_delimiter'),
        (b'SET x=1', 'unterminated_client_statement'),
    ):
        try:
            client_segments(raw, [])
        except ValueError as exc:
            require(str(exc) == expected, 'selftest_failure_code')
        else:
            require(False, 'selftest_expected_failure')
        checked += 1
    raw = b'DELIMITER ;;\nSET x=1;;\n'
    seg, dirs, restored = client_segments(raw, [])
    require(len(seg) == 1 and len(dirs) == 1 and not restored,
            'selftest_unrestored_delimiter')
    checked += 1
    require(checked == 12, 'selftest_case_count')
    return {'case_count': checked, 'all_passed': True, 'synthetic_only': True,
            'source_bytes_used': False, 'sql_executed': False}


def computed_cells(statement_list, previous, parser, shapes):
    schemas = {t['name'].casefold(): t for t in previous['tables']}
    output = []
    row_numbers = collections.Counter()
    for ordinal, tokens in enumerate(statement_list, 1):
        if parser['token_word'](tokens[0]) not in {'INSERT','REPLACE'}:
            continue
        pos = 1
        while pos < len(tokens) and parser['token_word'](tokens[pos]) in {'LOW_PRIORITY','DELAYED','HIGH_PRIORITY','IGNORE','INTO'}:
            pos += 1
        name, pos = parser['identifier'](tokens, pos)
        require(name.casefold() in schemas, 'insert_schema_not_in_previous_review')
        schema = schemas[name.casefold()]
        columns = [c['name'] for c in schema['columns']]
        if pos < len(tokens) and parser['symbol'](tokens[pos], '('):
            groups, pos = parser['group'](tokens, pos)
            columns = []
            for entry in groups:
                column, end = parser['identifier'](entry, 0)
                require(end == len(entry) and column in {c['name'] for c in schema['columns']}, 'insert_columns_not_in_previous_review')
                columns.append(column)
        require(parser['token_word'](tokens[pos]) in {'VALUES','VALUE'}, 'insert_not_values_in_followup')
        pos += 1
        while pos < len(tokens) and parser['symbol'](tokens[pos], '('):
            cells, pos = parser['group'](tokens, pos)
            row_numbers[name] += 1
            require(len(cells) == len(columns), 'insert_row_shape_changed')
            for column, cell in zip(columns, cells):
                state, unused = parser['value_state'](cell)
                if state != 'computed_or_unparsed':
                    continue
                declared = next(c for c in schema['columns'] if c['name'] == column)
                binary = (len(cell) == 2 and cell[0][0] == 'word' and cell[0][1].casefold() == '_binary'
                          and cell[1][0] == 'str')
                output.append({'table': schema['name'], 'column': column, 'column_type': declared['type'],
                    'row_ordinal_in_table': row_numbers[name], 'statement_ordinal': ordinal,
                    'source_line': cell[0][3]['line'] if cell else tokens[0][3]['line'],
                    'recognized_shape': 'binary_introducer_then_string' if binary else 'unresolved_expression',
                    'decoded_literal_nonempty': cell[1][2]['nonempty'] if binary else None,
                    'decoded_literal_rule_categories': cell[1][2]['rules'] if binary else None,
                    'shape': shapes.sequence(cell), 'literal_values_returned': False})
            if pos < len(tokens) and parser['symbol'](tokens[pos], ','):
                pos += 1
            else:
                break
    require(sum(row_numbers.values()) == previous['insert_rows'], 'insert_row_count_changed')
    return output


def diagnose(raw, base, v3, parser, scope, previous):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, 'followup_byte_limit')
    old = previous['analysis']['structure']
    tokens, lexical = tokenize(raw, parser, base, v3)
    parsed = statements(tokens, parser)
    require(len(parsed) == old['statement_total'], 'original_statement_segmentation_changed')
    shapes, sets = Shape(), []
    for target in scope['targets']['set_statements']:
        ordinal = target['statement_ordinal']
        current = parsed[ordinal - 1]
        require(parser['token_word'](current[0]) == 'SET' and current[0][3]['line'] == target['line'], 'set_scope_position_changed')
        sets.append(set_diagnostic(current, ordinal, parser, shapes))
    group_counts = collections.Counter()
    for entry in sets:
        for assignment in entry['assignments']:
            left, right = assignment.get('left_standard_role'), assignment.get('right_standard_role')
            group_counts[(assignment['grammar'], left['role'] if left else None, right['role'] if right else None)] += 1
    regions = literal_and_region_scan(raw, base, v3)
    segments, directives, delimiter_restored = client_segments(raw, regions['client_opaque'])
    special, special_seen = [], set()
    for target in scope['targets']['special_statements']:
        ordinal = target['statement_ordinal']
        current = parsed[ordinal - 1]
        require(current[0][3]['line'] == target['line'], 'special_scope_position_changed')
        entry = {'original_statement_ordinal': ordinal, 'source_line': target['line'], 'original_rule': target['rule']}
        if parser['token_word'](current[0]) == 'DELIMITER':
            exact = [d for d in directives if d['line'] == target['line']]
            require(len(exact) == 1, 'delimiter_directive_scope_changed')
            entry.update(kind='client_delimiter_directive', metadata=exact[0])
        else:
            matching = semantic_segment_candidates(segments, target['line'])
            legacy_matches = [seg for seg in segments
                              if seg['start_line'] <= target['line'] <= seg['end_line']]
            entry['segment_binding'] = {
                'method': 'semantic_line_bounds_v1',
                'candidate_count': len(matching),
                'legacy_inclusive_line_candidate_count': len(legacy_matches),
                'candidate_bounds': [{key: seg[key] for key in (
                    'start', 'end', 'start_line', 'end_line', 'semantic_start',
                    'semantic_end', 'semantic_start_line', 'semantic_end_line')}
                    for seg in matching[:16]],
                'candidate_details_truncated': len(matching) > 16,
                'binding_is_export_approval': False,
            }
            if len(matching) != 1:
                entry.update(kind='unresolved_client_segment_binding',
                             diagnostic_rule='special_client_segment_not_unique',
                             review_required=True, transfer_allowed=False)
                special.append(entry)
                continue
            seg = matching[0]
            sequence, unused_lexical = tokenize(raw[seg['start']:seg['end']], parser, base, v3)
            words = [parser['token_word'](t) for t in sequence if t[0] == 'word']
            kind = next((word for word in words[1:12] if word in {'TRIGGER','VIEW','PROCEDURE','FUNCTION','EVENT'}), None) if words and words[0] == 'CREATE' else None
            entry.update(kind='passive_statement_shape', client_statement_lines=[seg['start_line'], seg['end_line']],
                create_object_kind=kind, definer_clause_present='DEFINER' in words,
                fixed_mutating_keyword_counts=dict(collections.Counter(w for w in words if w in MUTATING)),
                shape=shapes.sequence(sequence), database_execution=False)
            if words and words[0] == 'SET':
                entry['set_roles'] = set_diagnostic(sequence, ordinal, parser, shapes)['assignments']
            special_seen.add((seg['start'], seg['end']))
        special.append(entry)
    cells = computed_cells(parsed, old, parser, shapes)
    require(len(cells) == previous['analysis']['unparsed_insert_cell_count'] == 3, 'computed_cell_count_changed')
    views = []
    for label, view in [('latin1_utf8_analysis_only', raw.decode('latin1').encode('utf-8')),
                        ('latin1_nul_escaped_analysis_only', raw.decode('latin1').replace('\0', '\\0').encode('utf-8'))]:
        findings = base['scan_secrets']('old55_followup/view.sql', view) + v3['scan_secrets_v3']('old55_followup/view.sql', view)
        views.append({'view': label, 'bytes': len(view), 'original_source_gate_pass': False,
                      'analysis_view_exported': False, 'rule_counts': rule_counts(findings)})
    public_regions = {k: v for k, v in regions.items() if k not in {'regions','client_opaque'}}
    return {'schema': 'online-store-old55-narrow-passive-diagnostic/v1',
        'original_statement_count_reconfirmed': len(parsed), 'selected_set_statement_count': len(sets),
        'set_grammar_groups': [{'grammar': grammar, 'left_role': left, 'right_role': right, 'count': count}
                               for (grammar, left, right), count in sorted(group_counts.items(), key=lambda item: str(item[0]))],
        'set_statement_metadata': sets, 'special_statements': special,
        'client_script_segmentation': {
            'complete': delimiter_restored and not any(e['kind'] == 'unresolved_client_segment_binding' for e in special),
            'segment_boundaries_complete': True,
            'selected_scope_binding_complete': not any(e['kind'] == 'unresolved_client_segment_binding' for e in special),
            'unresolved_selected_statement_count': sum(e['kind'] == 'unresolved_client_segment_binding' for e in special),
            'statement_segments': len(segments),
            'delimiter_directives': directives, 'delimiter_restored_to_semicolon': delimiter_restored,
            'special_sql_segments': len(special_seen), 'sql_executed': False},
        'computed_cells': cells, 'encoding': encoding_diagnostic(raw, regions['regions']),
        'decoded_literal_probes': public_regions, 'whole_payload_analysis_views': views,
        'original_frozen_holds_retained': True, 'original_schema_parse_complete': False,
        'review_required': True, 'transfer_allowed': False, 'automatic_allowance_created': False,
        'source_or_sql_content_exported': False, 'literal_values_returned': False, 'literal_value_hashes_returned': False,
        'limitations': ['Statement roles and shapes are metadata, not database execution or an export approval.',
                       'Analysis-view results do not replace the original frozen encoding/binary holds.',
                       'Any unresolved expression, truncation, scan coverage gap or sensitive candidate remains held.']}
