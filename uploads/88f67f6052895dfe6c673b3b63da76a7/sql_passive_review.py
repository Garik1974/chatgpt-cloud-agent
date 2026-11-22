"""Bounded, passive MySQL dump metadata analysis. No SQL execution or I/O.

All executable-comment bodies are tokenized as possible SQL, independent of a
target server version. This is a conservative union of conditional content.
Literal values are reduced to flags while lexing; they are never returned.
Unsupported syntax is reported and cannot produce a complete/clean conclusion.
The caller supplies frozen strong/secret helpers and exact whole-payload pins.
"""
import bisect
import collections
import math
import re

MAX_BYTES = 1024 * 1024
MAX_TOKENS = 500000
MAX_STATEMENTS = 10000
MAX_TABLES = 1000
IDENTIFIER = re.compile(r'^[A-Za-z_][A-Za-z0-9_$]{0,63}$')
SENSITIVE = re.compile(r'(?i)(?:^|[_.-])(?:pass(?:word|wd)?(?:_hash)?|passwordhash|pwd|passcode|api[_-]?key|apikey|secret(?:[_-]?key)?|client[_-]?secret|consumer[_-]?secret|access[_-]?token|refresh[_-]?token|auth(?:orization)?|cookie(?:s)?|session[_-]?id|sessionid|sid|token|(?:private|pii|sign|signing|mail|encryption|encrypt|enc|hmac|jwt|cookie|session)[_-]?key|salt)(?:$|[_.-])')
ACCOUNT = re.compile(r'(?i)(?:^|_)(?:users|admins|accounts|credentials|sessions|tokens|auth)(?:$|_)')
SETTINGS = re.compile(r'(?i)(?:^|_)(?:settings|config|configuration|options|preferences|params|parameters|keys|kv)(?:$|_)')
KEY_COLUMNS = {'key','name','k','code','option','option_name','option_key','setting','setting_name','setting_key','config_key','param','param_name','parameter','property'}
VALUE_COLUMNS = {'value','val','v','data','option_value','setting_value','config_value','param_value','parameter_value','content'}
STATES = ('nonempty','empty','null','default_keyword','computed_or_unparsed')
TYPE_NAMES = {'TINYINT','SMALLINT','MEDIUMINT','INT','INTEGER','BIGINT','DECIMAL','DEC','NUMERIC','FIXED','FLOAT','DOUBLE','REAL','BIT','BOOLEAN','BOOL','DATE','DATETIME','TIMESTAMP','TIME','YEAR','CHAR','VARCHAR','BINARY','VARBINARY','TINYBLOB','BLOB','MEDIUMBLOB','LONGBLOB','TINYTEXT','TEXT','MEDIUMTEXT','LONGTEXT','ENUM','SET','JSON','GEOMETRY','POINT','LINESTRING','POLYGON','MULTIPOINT','MULTILINESTRING','MULTIPOLYGON','GEOMETRYCOLLECTION'}
SESSION_SETTINGS = {'CHARACTER_SET_CLIENT','CHARACTER_SET_RESULTS','COLLATION_CONNECTION','TIME_ZONE','UNIQUE_CHECKS','FOREIGN_KEY_CHECKS','SQL_MODE','SQL_NOTES','SQL_LOG_BIN','GTID_PURGED','GTID_NEXT','AUTOCOMMIT','SQL_SAFE_UPDATES','CHARACTER_SET_CONNECTION','MAX_ALLOWED_PACKET'}


def normalized_name(value):
    return re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', value).casefold()


def sensitive(value):
    return bool(SENSITIVE.search(normalized_name(value)))


class SQLUnsupported(Exception):
    pass


def token_word(token):
    return token[1].upper() if token[0] in {'word','id'} else token[1] if token[0] == 'sym' else ''


def symbol(token, value):
    return token[0] == 'sym' and token[1] == value


def literal_metadata(value, base, v3, literal_kind='string'):
    """Transient decoded literal -> categorical metadata; no value retention."""
    if isinstance(value, str):
        data = value.encode('latin1', 'strict')
        text = value
    else:
        data = value
        text = value.decode('latin1')
    rules = set()
    for name, pattern in base['TOKEN_PATTERNS']:
        if pattern.search(data):
            rules.add('decoded_literal.strong_' + name)
    for name, pattern in v3['STRONG']:
        if pattern.search(text):
            rules.add('decoded_literal.strong_' + name)
    for match in base['ASSIGNMENT'].finditer(text):
        candidate = match['dv'] if match['dv'] is not None else match['sv']
        if candidate and not base['PLACEHOLDER'].fullmatch(candidate.strip()):
            rules.add('decoded_literal.credential_assignment_candidate')
    if re.search(r'(?i)\b(?:cookie|set-cookie|authorization|proxy-authorization)\s*:\s*\S+', text):
        rules.add('decoded_literal.header_candidate')
    if re.search(r'(?i)[?&](?:password|passwd|pwd|api[_-]?key|secret|access[_-]?token|token|auth[_-]?token)=\S+', text):
        rules.add('decoded_literal.query_credential_candidate')
    key_label = len(text) <= 256 and bool(re.fullmatch(r'[A-Za-z0-9_.-]+', text)) and sensitive(text)
    modes = []
    if len(text) <= 512 and re.fullmatch(r'[A-Za-z0-9_, ]*', text):
        words = {v.strip().upper() for v in text.split(',')}
        modes = sorted(words & {'ANSI_QUOTES','NO_BACKSLASH_ESCAPES'})
    return {'nonempty': bool(data), 'credential_key_label': key_label,
            'mode_flags': modes, 'rules': sorted(rules), 'literal_kind': literal_kind}


def lex_sql(raw, base, v3, report):
    if len(raw) > MAX_BYTES:
        raise SQLUnsupported('sql_byte_limit')
    text = raw.decode('latin1')
    lines = [0] + [m.end() for m in re.finditer('\n', text)]
    emitted = 0
    escape_map = {'0':'\0','b':'\b','n':'\n','r':'\r','t':'\t','Z':'\x1a'}

    def origin(position, comment_id):
        return {'line': bisect.bisect_right(lines, position), 'conditional_comment': comment_id}

    def quoted(pos, end, quote):
        output, pos = [], pos + 1
        while pos < end:
            char = text[pos]
            if char == '\\' and quote != '`':
                if pos + 1 >= end:
                    raise SQLUnsupported('unterminated_sql_escape')
                escaped = text[pos + 1]
                output.append(escape_map.get(escaped, escaped))
                pos += 2
            elif char == quote:
                if pos + 1 < end and text[pos + 1] == quote:
                    output.append(quote)
                    pos += 2
                else:
                    return ''.join(output), pos + 1
            else:
                output.append(char)
                pos += 1
        raise SQLUnsupported('unterminated_sql_quote')

    def walk(start, end, comment_id=None, depth=0):
        if depth > 4:
            raise SQLUnsupported('comment_recursion_limit')
        pos = start
        while pos < end:
            char = text[pos]
            if char.isspace():
                pos += 1
                continue
            if char == '#' or text.startswith('--', pos) and (pos + 2 == end or ord(text[pos + 2]) <= 32):
                stop = text.find('\n', pos, end)
                pos = end if stop < 0 else stop + 1
                report['ordinary_line_comments'] += 1
                continue
            if text.startswith('/*', pos):
                stop = text.find('*/', pos + 2, end)
                if stop < 0:
                    raise SQLUnsupported('unterminated_sql_comment')
                if text.find('/*', pos + 2, stop) >= 0:
                    report['warnings'].add('nested_sql_comment_requires_review')
                if text.startswith('/*!', pos):
                    inner = pos + 3
                    digit_match = re.match(r'[0-9]+', text[inner:stop])
                    version, valid = None, True
                    if digit_match:
                        digits = digit_match[0]
                        if len(digits) >= 6 and inner + 6 < stop and text[inner + 6].isspace():
                            version, inner = int(digits[:6]), inner + 6
                        elif len(digits) >= 5:
                            version, inner = int(digits[:5]), inner + 5
                        else:
                            valid, inner = False, inner + len(digits)
                            report['warnings'].add('nonstandard_executable_comment_version')
                    conditional_id = len(report['conditional_comments']) + 1
                    report['conditional_comments'].append({'ordinal': conditional_id,
                        'line': bisect.bisect_right(lines, pos), 'minimum_version': version,
                        'version_syntax_supported': valid, 'body_bytes': stop - inner})
                    yield from walk(inner, stop, conditional_id, depth + 1)
                elif text.startswith('/*+', pos):
                    report['optimizer_hint_comments'] += 1
                    # Hints/client commands are not interpreted or executed here.
                    report['warnings'].add('optimizer_hint_comment_requires_review')
                else:
                    report['ordinary_block_comments'] += 1
                pos = stop + 2
                continue
            began = pos
            if char in "'\"`":
                value, pos = quoted(pos, end, char)
                if char == '`':
                    if len(value) > 256:
                        raise SQLUnsupported('sql_identifier_length_limit')
                    yield ('id', value, None, origin(began, comment_id))
                else:
                    yield ('str', None, literal_metadata(value, base, v3), origin(began, comment_id))
                continue
            if char.isascii() and (char.isalpha() or char in '_$@'):
                pos += 1
                while pos < end and text[pos].isascii() and (text[pos].isalnum() or text[pos] in '_$@'):
                    pos += 1
                word = text[began:pos]
                if len(word) > 256:
                    raise SQLUnsupported('sql_word_length_limit')
                look = pos
                while look < end and text[look].isspace():
                    look += 1
                if (word.casefold() in {'x','b','n'} or word.startswith('_')) and look == pos and look < end and text[look] in "'\"":
                    value, pos = quoted(look, end, text[look])
                    prefix = word.casefold()
                    try:
                        if prefix == 'x':
                            if not re.fullmatch(r'(?:[0-9a-fA-F]{2})*', value):
                                raise SQLUnsupported('malformed_hex_literal')
                            value = bytes.fromhex(value)
                        elif prefix == 'b':
                            if not re.fullmatch('[01]*', value):
                                raise SQLUnsupported('malformed_bit_literal')
                            value = int(value or '0', 2).to_bytes((len(value) + 7) // 8, 'big')
                    except (ValueError, OverflowError):
                        raise SQLUnsupported('malformed_typed_literal') from None
                    yield ('str', None, literal_metadata(value, base, v3, 'typed'), origin(began, comment_id))
                else:
                    yield ('word', word, None, origin(began, comment_id))
                continue
            number = re.match(r'(?:0[xX][0-9a-fA-F]+|0[bB][01]+|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)', text[pos:end])
            if number:
                spelling = number[0]
                pos += len(spelling)
                if spelling.lower().startswith('0x'):
                    digits = spelling[2:]
                    value = bytes.fromhex(('0' if len(digits) % 2 else '') + digits)
                    yield ('str', None, literal_metadata(value, base, v3, 'hex'), origin(began, comment_id))
                else:
                    yield ('num', None, None, origin(began, comment_id))
                continue
            if char in '(),;.=+-*/<>!:%|&^~?':
                yield ('sym', char, None, origin(began, comment_id))
                pos += 1
                continue
            # Preserve a boundary token and keep looking for later statements.
            report['warnings'].add('unsupported_sql_token')
            yield ('unsupported', None, None, origin(began, comment_id))
            pos += 1

    for token in walk(0, len(text)):
        emitted += 1
        if emitted > MAX_TOKENS:
            raise SQLUnsupported('sql_token_limit')
        if token[0] == 'str':
            report['decoded_literal_rule_counts'].update(token[2]['rules'])
            report['literal_tokens'] += 1
        yield token


def identifier(tokens, pos):
    if pos >= len(tokens) or tokens[pos][0] not in {'word','id'}:
        raise SQLUnsupported('sql_identifier_expected')
    name, pos = tokens[pos][1], pos + 1
    if pos < len(tokens) and symbol(tokens[pos], '.'):
        if pos + 1 >= len(tokens) or tokens[pos + 1][0] not in {'word','id'}:
            raise SQLUnsupported('qualified_identifier_expected')
        name += '.' + tokens[pos + 1][1]
        pos += 2
    return name, pos


def group(tokens, pos):
    if pos >= len(tokens) or not symbol(tokens[pos], '('):
        raise SQLUnsupported('sql_group_expected')
    level, current, parts = 1, [], []
    pos += 1
    while pos < len(tokens):
        token = tokens[pos]
        if symbol(token, '('):
            level += 1
        elif symbol(token, ')'):
            level -= 1
            if level == 0:
                parts.append(current)
                return parts, pos + 1
        if symbol(token, ',') and level == 1:
            parts.append(current)
            current = []
        else:
            current.append(token)
        pos += 1
    raise SQLUnsupported('unterminated_sql_group')


def split_comma(tokens):
    parts, current, level = [], [], 0
    for token in tokens:
        if symbol(token, '('):
            level += 1
        elif symbol(token, ')'):
            level -= 1
        if level < 0:
            raise SQLUnsupported('unbalanced_sql_group')
        if symbol(token, ',') and level == 0:
            parts.append(current)
            current = []
        else:
            current.append(token)
    if level:
        raise SQLUnsupported('unbalanced_sql_group')
    parts.append(current)
    return parts


def value_state(tokens):
    if tokens and symbol(tokens[0], '('):
        parts, end = group(tokens, 0)
        if end == len(tokens) and len(parts) == 1:
            return value_state(parts[0])
    label = any(t[0] == 'str' and t[2]['credential_key_label'] for t in tokens)
    if len(tokens) == 1:
        token = tokens[0]
        if token[0] == 'str':
            return ('nonempty' if token[2]['nonempty'] else 'empty'), label
        if token_word(token) == 'NULL':
            return 'null', False
        if token_word(token) == 'DEFAULT':
            return 'default_keyword', False
        if token[0] == 'num' or token_word(token) in {'TRUE','FALSE'}:
            return 'nonempty', False
    if len(tokens) == 2 and token_word(tokens[0]) in {'+','-'} and tokens[1][0] == 'num':
        return 'nonempty', False
    return 'computed_or_unparsed', label


def review_sql(raw, base, v3):
    lexical = {'ordinary_line_comments': 0, 'ordinary_block_comments': 0, 'optimizer_hint_comments': 0,
               'conditional_comments': [], 'warnings': set(), 'decoded_literal_rule_counts': collections.Counter(),
               'literal_tokens': 0}
    tables, counts, warnings = {}, collections.Counter(), lexical['warnings']
    unsupported, conditional_classes, settings_states = [], collections.Counter(), collections.Counter()
    unsupported_ordinals, warning_events = set(), 0
    redacted_names, schema_names, statement_number = {}, [], 0
    mode_unknown = False

    def display(name):
        parts = name.split('.')
        safe = all(IDENTIFIER.fullmatch(p) for p in parts)
        if safe:
            data = name.encode('ascii')
            safe = not any(pattern.search(data) for unused, pattern in base['TOKEN_PATTERNS'])
            for part in parts:
                if len(part) >= 24:
                    chars = collections.Counter(part)
                    entropy = -sum((n / len(part)) * math.log2(n / len(part)) for n in chars.values())
                    if re.fullmatch('[a-fA-F0-9]{32,}', part) or entropy >= 3.5 and any(c.isdigit() for c in part):
                        safe = False
        if safe:
            return name
        if name not in redacted_names:
            redacted_names[name] = 'redacted_identifier_' + str(len(redacted_names) + 1)
        return redacted_names[name]

    def table(name):
        if name.casefold() not in tables:
            if len(tables) >= MAX_TABLES:
                raise SQLUnsupported('table_count_limit')
            tables[name.casefold()] = {'internal_name': name, 'name': display(name), 'columns': [],
                'create_statements': 0, 'insert_statements': 0, 'insert_rows': 0,
                'unknown_row_count_insert_statements': 0, 'rows_with_credential_key_label': 0,
                'all_insert_cell_states': collections.Counter(),
                'credential_setting_rows': 0, 'credential_setting_value_cells': collections.Counter(),
                'sensitive_cells': {}, 'sensitive_default_cells': collections.Counter(),
                'sensitive_generated_columns': 0, 'account_related_name': bool(ACCOUNT.search(normalized_name(name))),
                'settings_related_name': bool(SETTINGS.search(normalized_name(name)))}
        return tables[name.casefold()]

    def add_warning(code, tokens):
        nonlocal warning_events
        warning_events += 1
        unsupported_ordinals.add(statement_number)
        warnings.add(code)
        if len(unsupported) < 256:
            unsupported.append({'statement_ordinal': statement_number,
                                'line': tokens[0][3]['line'] if tokens else None, 'rule': code})

    def default_expression(tokens, start):
        tail = tokens[start:]
        if not tail:
            return []
        if symbol(tail[0], '('):
            unused, end = group(tail, 0)
            return tail[:end]
        level = 0
        stops = {'NOT','NULL','COMMENT','COLLATE','CHARACTER','ON','AUTO_INCREMENT','PRIMARY','UNIQUE','CHECK','REFERENCES','GENERATED','INVISIBLE','VISIBLE'}
        for index, token in enumerate(tail):
            if symbol(token, '('):
                level += 1
            elif symbol(token, ')'):
                level -= 1
            if index and level == 0 and token_word(token) in stops:
                return tail[:index]
        return tail

    def insert_row(t, columns, cells, tokens):
        t['insert_rows'] += 1
        if not columns or len(cells) != len(columns):
            add_warning('insert_column_count_or_order_unknown', tokens)
        states = [value_state(cell) for cell in cells]
        t['all_insert_cell_states'].update(state for state, unused in states)
        if any(label for unused, label in states):
            t['rows_with_credential_key_label'] += 1
        credential_key_positions, value_positions = [], []
        for index, column in enumerate(columns):
            normalized = normalized_name(column)
            state, label = states[index] if index < len(states) else ('computed_or_unparsed', False)
            declared_sensitive = any(c['internal_name'].casefold() == column.casefold() and c['sensitive'] for c in t['columns'])
            if sensitive(column) or declared_sensitive:
                t['sensitive_cells'].setdefault(display(column), collections.Counter())[state] += 1
            if normalized in KEY_COLUMNS and label:
                credential_key_positions.append(index)
            if normalized in VALUE_COLUMNS:
                value_positions.append(index)
        if credential_key_positions:
            t['credential_setting_rows'] += 1
            if value_positions:
                for index in value_positions:
                    state = states[index][0] if index < len(states) else 'computed_or_unparsed'
                    t['credential_setting_value_cells'][state] += 1
            else:
                add_warning('credential_key_without_recognized_value_column', tokens)
        elif any(label for unused, label in states) and t['settings_related_name']:
            add_warning('credential_label_in_unmapped_settings_row', tokens)

    def statement(tokens):
        nonlocal statement_number, mode_unknown
        if not tokens:
            return
        statement_number += 1
        if statement_number > MAX_STATEMENTS:
            raise SQLUnsupported('statement_count_limit')
        op = token_word(tokens[0])
        known = {'CREATE','INSERT','REPLACE','ALTER','SET','LOCK','UNLOCK','DROP','USE','START','COMMIT','BEGIN','TRUNCATE','UPDATE','DELETE','GRANT','REVOKE','DELIMITER'}
        counts[op if op in known else 'OTHER'] += 1
        warnings_before_statement = warning_events
        comment_ids = {token[3]['conditional_comment'] for token in tokens if token[3]['conditional_comment'] is not None}
        classification = 'unsupported_or_other'
        try:
            if mode_unknown and op in {'CREATE','INSERT','REPLACE','ALTER','UPDATE','DELETE'}:
                add_warning('data_after_unknown_quote_mode_restore', tokens)
            if op == 'CREATE':
                pos = 1
                if token_word(tokens[pos]) == 'TEMPORARY':
                    pos += 1
                kind = token_word(tokens[pos])
                pos += 1
                if [token_word(t) for t in tokens[pos:pos + 3]] == ['IF','NOT','EXISTS']:
                    pos += 3
                if kind in {'DATABASE','SCHEMA'}:
                    name, pos = identifier(tokens, pos)
                    schema_names.append(display(name))
                    classification = 'database_schema_create'
                elif kind != 'TABLE':
                    add_warning('non_table_create_not_supported', tokens)
                    if kind == 'USER':
                        add_warning('account_or_credential_statement_requires_review', tokens)
                else:
                    name, pos = identifier(tokens, pos)
                    t = table(name)
                    groups, pos = group(tokens, pos)
                    columns = []
                    for definition in groups:
                        if not definition:
                            raise SQLUnsupported('empty_column_definition')
                        if definition[0][0] == 'word' and token_word(definition[0]) in {'PRIMARY','KEY','UNIQUE','CONSTRAINT','INDEX','CHECK','FOREIGN','FULLTEXT','SPATIAL'}:
                            continue
                        column, offset = identifier(definition, 0)
                        typ = token_word(definition[offset]) if offset < len(definition) else ''
                        if typ not in TYPE_NAMES:
                            add_warning('unsupported_column_type', tokens)
                            typ = 'UNKNOWN'
                        is_sensitive = sensitive(column) or (t['account_related_name'] and normalized_name(column) in {'hash','key','session'})
                        generated = any(token_word(x) in {'GENERATED','AS'} for x in definition[offset + 1:])
                        columns.append({'internal_name': column, 'name': display(column), 'type': typ,
                                        'sensitive': is_sensitive, 'generated_expression_present': generated})
                        if is_sensitive and generated:
                            t['sensitive_generated_columns'] += 1
                        if is_sensitive:
                            for index, token in enumerate(definition):
                                if token_word(token) == 'DEFAULT':
                                    state, unused = value_state(default_expression(definition, index + 1))
                                    t['sensitive_default_cells'][state] += 1
                    if t['columns'] and t['columns'] != columns:
                        add_warning('redefined_table_schema', tokens)
                    t['columns'], t['create_statements'] = columns, t['create_statements'] + 1
                    if any(token_word(token) in {'SELECT','VALUES','LIKE'} for token in tokens[pos:]):
                        add_warning('create_with_query_or_unknown_schema_source', tokens)
                    classification = 'table_schema_create'
            elif op in {'INSERT','REPLACE'}:
                pos = 1
                while pos < len(tokens) and token_word(tokens[pos]) in {'LOW_PRIORITY','DELAYED','HIGH_PRIORITY','IGNORE'}:
                    pos += 1
                if pos < len(tokens) and token_word(tokens[pos]) == 'INTO':
                    pos += 1
                name, pos = identifier(tokens, pos)
                t = table(name)
                t['insert_statements'] += 1
                columns = None
                if pos < len(tokens) and symbol(tokens[pos], '('):
                    groups, pos = group(tokens, pos)
                    columns = []
                    for item in groups:
                        name, end = identifier(item, 0)
                        if end != len(item):
                            raise SQLUnsupported('insert_column_expression')
                        columns.append(name)
                if pos >= len(tokens) or token_word(tokens[pos]) not in {'VALUES','VALUE'}:
                    t['unknown_row_count_insert_statements'] += 1
                    add_warning('insert_not_literal_values', tokens)
                    return
                pos += 1
                if columns is None:
                    columns = [c['internal_name'] for c in t['columns']]
                before = t['insert_rows']
                while pos < len(tokens) and symbol(tokens[pos], '('):
                    cells, pos = group(tokens, pos)
                    insert_row(t, columns, cells, tokens)
                    if pos < len(tokens) and symbol(tokens[pos], ','):
                        pos += 1
                    else:
                        break
                if pos < len(tokens):
                    add_warning('insert_suffix_not_supported', tokens)
                if t['insert_rows'] == before:
                    t['unknown_row_count_insert_statements'] += 1
                    add_warning('insert_without_literal_rows', tokens)
                classification = 'literal_data_insert'
            elif op == 'ALTER':
                if len(tokens) < 3 or token_word(tokens[1]) != 'TABLE':
                    raise SQLUnsupported('alter_non_table_not_supported')
                unused_name, pos = identifier(tokens, 2)
                tail = [token_word(t) for t in tokens[pos:]]
                if tail in (['DISABLE','KEYS'], ['ENABLE','KEYS']):
                    classification = 'table_key_control'
                elif len(tail) == 3 and tail[:2] == ['AUTO_INCREMENT','='] and tokens[-1][0] == 'num':
                    classification = 'table_auto_increment_control'
                else:
                    add_warning('alter_schema_not_supported', tokens)
            elif op == 'SET':
                if len(tokens) > 1 and token_word(tokens[1]) == 'NAMES':
                    classification = 'session_setting'
                else:
                    for assignment in split_comma(tokens[1:]):
                        eq = next((i for i, token in enumerate(assignment) if symbol(token, '=')), None)
                        if eq is None:
                            add_warning('set_assignment_not_supported', tokens)
                            continue
                        lhs, rhs = assignment[:eq], assignment[eq + 1:]
                        names = [t[1] for t in lhs if t[0] in {'word','id'}]
                        target = names[-1].lstrip('@').upper() if names else ''
                        state, unused = value_state(rhs)
                        if sensitive(target):
                            settings_states[state] += 1
                        canonical_target = target[4:] if target.startswith('OLD_') else target
                        if canonical_target not in SESSION_SETTINGS:
                            add_warning('non_mysqldump_session_setting', tokens)
                        if target == 'SQL_MODE':
                            if len(rhs) == 1 and rhs[0][0] == 'str':
                                mode_unknown = False
                                if rhs[0][2]['mode_flags']:
                                    add_warning('quote_changing_sql_mode_not_supported', tokens)
                            elif any(t[0] == 'word' and 'OLD_SQL_MODE' in t[1].upper() for t in rhs):
                                mode_unknown = True
                            else:
                                add_warning('sql_mode_expression_not_supported', tokens)
                    classification = 'session_setting'
            elif op in {'LOCK','UNLOCK','DROP','USE','START','COMMIT','BEGIN'}:
                classification = 'dump_control'
                if op == 'DROP' and (len(tokens) < 2 or token_word(tokens[1]) not in {'TABLE','DATABASE','SCHEMA','VIEW'}):
                    add_warning('drop_non_schema_object_requires_review', tokens)
            else:
                add_warning('unsupported_statement_kind', tokens)
                if op in {'GRANT','REVOKE'} or any(token_word(t) in {'IDENTIFIED','PASSWORD'} for t in tokens):
                    add_warning('account_or_credential_statement_requires_review', tokens)
        except (SQLUnsupported, IndexError) as exc:
            add_warning(str(exc) if isinstance(exc, SQLUnsupported) else 'truncated_statement_syntax', tokens)
        finally:
            if warning_events > warnings_before_statement:
                classification = 'unsupported_or_other'
            for unused_id in comment_ids:
                conditional_classes[classification] += 1

    current, lexical_complete = [], True
    try:
        for token in lex_sql(raw, base, v3, lexical):
            if symbol(token, ';'):
                statement(current)
                current = []
            else:
                current.append(token)
        if current:
            statement(current)
    except SQLUnsupported as exc:
        lexical_complete = False
        warnings.add(str(exc))
    public_tables = []
    for t in sorted(tables.values(), key=lambda t: t['name'].casefold()):
        public = {k: v for k, v in t.items() if k not in {'internal_name','columns'}}
        public['columns'] = [{k: v for k, v in c.items() if k != 'internal_name'} for c in t['columns']]
        public_tables.append(public)
    nonempty = sum(c.get('nonempty',0) + c.get('computed_or_unparsed',0) + c.get('default_keyword',0)
                   for t in public_tables for c in t['sensitive_cells'].values())
    setting_values = sum(t['credential_setting_value_cells'].get(s,0) for t in public_tables
                         for s in ('nonempty','computed_or_unparsed','default_keyword'))
    defaults = sum(t['sensitive_default_cells'].get(s,0) for t in public_tables for s in ('nonempty','computed_or_unparsed','default_keyword'))
    lexical_public = {k: v for k, v in lexical.items() if k != 'warnings'}
    return {'schema': 'online-store-passive-mysql-metadata/v2', 'format': 'sql',
        'all_versioned_comment_bodies_analyzed_as_possible_sql': True,
        'sql_executed': False, 'database_connection_used': False,
        'tables': public_tables, 'database_schema_names': sorted(set(schema_names)),
        'statement_counts': dict(counts), 'statement_total': statement_number,
        'conditional_statement_class_counts': dict(conditional_classes),
        'comment_and_literal_metadata': lexical_public,
        'warnings': sorted(warnings), 'unsupported_statements': unsupported,
        'unsupported_statement_count': len(unsupported_ordinals),
        'unsupported_statement_metadata_truncated': len(unsupported_ordinals) > 256,
        'lexical_parse_complete': lexical_complete, 'schema_parse_complete': lexical_complete and not warnings,
        'ddl_sensitive_columns': sum(c['sensitive'] for t in public_tables for c in t['columns']),
        'insert_rows': sum(t['insert_rows'] for t in public_tables),
        'insert_rows_unknown_statements': sum(t['unknown_row_count_insert_statements'] for t in public_tables),
        'inserted_sensitive_nonempty_or_computed_cells': nonempty,
        'credential_key_label_insert_rows': sum(t['rows_with_credential_key_label'] for t in public_tables),
        'credential_setting_rows': sum(t['credential_setting_rows'] for t in public_tables),
        'credential_setting_nonempty_or_computed_cells': setting_values,
        'sensitive_nonempty_or_computed_defaults': defaults,
        'sensitive_set_assignment_states': dict(settings_states),
        'account_related_insert_rows': sum(t['insert_rows'] for t in public_tables if t['account_related_name']),
        'redacted_schema_identifier_count': len(redacted_names),
        'review_required': True, 'export_allowance_created': False,
        'literal_values_returned': False, 'value_hashes_returned': False,
        'limitations': ['Conditional bodies are included conservatively; no target-server version is simulated.',
                       'Unsupported statements, altered quoting modes, and computed values remain review-required.',
                       'Schema and row counts describe recognized dump statements, not an executed database state.']}
