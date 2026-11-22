"""Pure, bounded diagnostics for the three pinned Markdown contents.

This module never reads or writes files, executes project snippets, creates an
allowance, or returns source text, arbitrary names, literal values or their
hashes. Fixed predicates describe syntax only. Every original hold survives.
The two immutable Markdown helpers remain unchanged; their limited structural
model is explicitly not a native CommonMark implementation.
"""
import bisect
import collections
import hashlib
import json
import math
import re
import sys
import types

MAX_FINDINGS = 256
MAX_OCCURRENCES = 32
MAX_INLINE_DETAILS = 32
MAX_CONTEXT_CHARACTERS = 4096
LEXER_RULES = {'secret.v3.unterminated_literal', 'secret.v3.unterminated_comment'}
HEURISTIC_RULES = {'markdown.credential_label_value', 'markdown.opaque_token_requires_review',
                   'markdown.header_candidate', 'markdown.query_candidate', 'markdown.url_userinfo_candidate'}
FIELD_CLASSES = {'cookie', 'password', 'authorization', 'secret', 'key', 'token', 'ambiguous',
                 'environment_key', 'hmac_key'}
PUBLIC_DECLARATIONS = {'function': 'function_declaration', 'class': 'class_declaration',
                       'interface': 'interface_declaration', 'trait': 'trait_declaration',
                       'const': 'constant_declaration', 'def': 'function_declaration'}
PUBLIC_CALLS = {'setcookie': 'cookie_set', 'setrawcookie': 'cookie_set_raw',
                'header': 'http_header_emit', 'ini_set': 'runtime_setting_set',
                'getenv': 'environment_lookup', 'define': 'constant_define',
                'hash_hmac': 'hmac_call', 'hash_equals': 'constant_time_compare'}
PUBLIC_HEADERS = {'cookie', 'set-cookie', 'authorization', 'proxy-authorization'}
PUBLIC_DOC_WORDS = {'value', 'name', 'cookie', 'token', 'password', 'passwd', 'secret',
                    'example', 'demo', 'test', 'changeme', 'change_me', 'replace_me',
                    'insert_here', 'example_password', 'demo_password', 'test_password',
                    'your_password', 'your_token', 'your_secret', 'your_api_key',
                    'пароль', 'значение', 'пример', 'имя'}
PUBLIC_EXTENSIONS = {'php', 'json', 'ini', 'js', 'css', 'sql', 'txt', 'log', 'md', 'html',
                     'xml', 'conf', 'yml', 'yaml', 'csv', 'dbf', '7z', 'zip'}
COOKIE_HEADER = re.compile(r'(?i)\bCookie\s*:\s*([A-Za-z0-9_-]{1,80}=([^\s;"\'<>]{1,512}))')
IDENTIFIER = re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*')


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def normalized_findings(rows):
    return collections.Counter(canonical({k: v for k, v in row.items() if k != 'path'}) for row in rows)


def metadata_truncated(value):
    """Aggregate every bounded detail, including original anchors and inlines."""
    flags = {'metadata_truncated', 'anomaly_details_truncated', 'anchors_truncated',
             'occurrences_truncated', 'intersecting_inline_details_truncated',
             'predicate_details_unavailable_due_to_length'}
    if isinstance(value, dict):
        return any(value.get(name) is True for name in flags) or any(metadata_truncated(v) for v in value.values())
    if isinstance(value, list):
        return any(metadata_truncated(v) for v in value)
    return False


def trace_v3(path, raw, v3):
    """One unchanged scanner pass; record accepted add-call offsets, not locals."""
    scanner = v3['scan_secrets_v3']
    pending, codes = [scanner.__code__], collections.defaultdict(list)
    while pending:
        code = pending.pop()
        codes[code.co_name].append(code)
        pending.extend(c for c in code.co_consts if isinstance(c, types.CodeType))
    require(len(codes['add']) == 1 and len(codes['candidates']) == 1,
            'md7_trace_code_shape_changed')
    add_code, candidate_code = codes['add'][0], codes['candidates'][0]
    require(sys.gettrace() is None, 'md7_existing_trace_hook_preserved')
    events = []

    def hook(frame, event, unused):
        if event != 'call' or frame.f_code is not add_code:
            return None
        local = frame.f_locals
        rule, offset, meta = local['rule'], local['offset'], local['metadata']
        line = bisect.bisect_right(local['line_starts'], offset)
        identity = (rule, line, offset, meta.get('field_class'), meta.get('argument'))
        if identity in local['seen'] or len(local['findings']) >= v3['MAX_FINDINGS']:
            return None
        require(type(offset) is int and offset >= 0 and len(events) < MAX_FINDINGS,
                'md7_trace_limit_or_position')
        finding = {'path': local['path'], 'rule': 'secret.v3.' + rule, 'severity': local['severity'],
                   'count': 1, 'line': line, **meta}
        ancestry, parent, depth = [], frame.f_back, 0
        while parent is not None and parent.f_code is not scanner.__code__ and depth < 24:
            if parent.f_code is candidate_code:
                state = parent.f_locals
                left, right, tokens, origin = state['start'], state['end'], state['tokens'], state.get('base', 0)
                require(state['field_class'] in FIELD_CLASSES, 'md7_trace_field_class')
                if 0 <= left < right <= len(tokens):
                    ancestry.append({'start_char': origin + tokens[left].start,
                        'end_char': origin + tokens[right - 1].end,
                        'field_class': state['field_class'],
                        'source_surface': 'code' if state.get('comments_allowed', True) else 'comment',
                        'resolved_reference_count': len(state.get('resolved', ()))})
            parent, depth = parent.f_back, depth + 1
        require(parent is None or parent.f_code is scanner.__code__, 'md7_trace_depth_limit')
        events.append({'finding': finding, 'char_offset': offset, 'candidate_ancestry': ancestry})
        return None

    try:
        sys.settrace(hook)
        findings = scanner(path, raw)
    finally:
        sys.settrace(None)
    require([r['finding'] for r in events] == findings, 'md7_trace_finding_alignment')
    return findings, events


def normalized_map(text, helper):
    normalized, facts = helper['normalize_for_analysis'](text)
    built, origins, index = [], [], 0
    while index < len(text):
        char, code, consume = text[index], ord(text[index]), 1
        if char == '\r' and text[index:index + 2] == '\r\n':
            replacement, consume = '\n', 2
        elif char == '\r' or code in (0x2028, 0x2029):
            replacement = '\n'
        elif code < 32 and char not in '\t\n' or 0x7f <= code <= 0x9f:
            replacement = ' '
        else:
            replacement = char
        built.append(replacement)
        origins.append(index)
        index += consume
    require(''.join(built) == normalized, 'md7_normalization_mapping_changed')
    origins.append(len(text))
    return normalized, facts, origins


def position(text, start, end):
    require(0 <= start <= end <= len(text), 'md7_span_outside_view')
    line = text.count('\n', 0, start) + 1
    return {'view_start_char': start, 'view_end_char': end, 'view_line': line,
            'view_column': start - text.rfind('\n', 0, start),
            'view_end_line': text.count('\n', 0, end) + 1}


def closed_value_predicates(value, base, v3, md, helper):
    """All labels are fixed vocabulary; a positive result grants no clearance."""
    result = {'shape': helper['shape'](value), 'literal_value_output': False,
              'literal_value_hash_output': False, 'predicates_are_syntax_only': True,
              'credential_status_proven': False}
    if len(value) > MAX_CONTEXT_CHARACTERS:
        result['predicate_details_unavailable_due_to_length'] = True
        return result
    trimmed = value.strip()
    # Matching markup delimiters are peeled only for an extra diagnostic view.
    peeled = trimmed
    if len(peeled) >= 2 and peeled[0] in {'`', '"', "'"} and peeled[-1] == peeled[0]:
        peeled = peeled[1:-1].strip()
    result.update({
        'existing_base_placeholder_match': bool(base['PLACEHOLDER'].fullmatch(trimmed)),
        'existing_v3_placeholder_match': bool(v3['PLACEHOLDER'].fullmatch(trimmed)),
        'existing_markdown_placeholder_match': md['explicit_placeholder'](value),
        'closed_documentation_word_match': peeled.casefold() in PUBLIC_DOC_WORDS,
        'ellipsis_only_match': bool(re.fullmatch(r'(?:\.{3,}|…+)', peeled)),
        'redaction_marker_only_match': bool(re.fullmatch(r'(?i)\[(?:redacted|masked|omitted)\]|\*{3,}', peeled)),
        'standard_http_header_name_match': peeled.casefold().rstrip(':') in PUBLIC_HEADERS,
        'identifier_only_shape': bool(IDENTIFIER.fullmatch(peeled)),
        'empty_cookie_name_assignment_shape': bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,80}=', peeled)),
        'nonempty_cookie_pair_shape': bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,80}=[^;\s]+', peeled)),
        'unicode_prose_with_whitespace': bool(re.search(r'[А-Яа-яЁё]', value) and re.search(r'\s', value)),
        'contains_literal_quote_syntax': any(c in value for c in ('"', "'")),
        'contains_inline_backtick_syntax': '`' in value,
    })
    if '/' in peeled or '\\' in peeled or '.' in peeled:
        match = re.fullmatch(r'(?:\.{1,2}[/\\])?[A-Za-z0-9_А-Яа-яЁё./\\ -]{1,240}\.([A-Za-z0-9]{1,8})', peeled)
        ext = match[1].casefold() if match else ''
        result['relative_file_reference_shape'] = bool(match and ext in PUBLIC_EXTENSIONS
            and not peeled.startswith(('/', '\\')) and ':' not in peeled)
        if result['relative_file_reference_shape']:
            result['public_file_suffix_class'] = ext
    result['glob_reference_shape'] = bool(re.fullmatch(r'(?:\.{1,2}/)?[A-Za-z0-9_./-]+/\*(?:\.[A-Za-z0-9]{1,8})?', peeled))
    return result


def model(text, md, helper):
    structure = md['markdown_structure'](text)
    old_spans, unmatched = helper['inline_spans'](text, structure)
    spans = []
    # Mirror the corrected helper's span selection while retaining full offsets.
    for unit in structure['units']:
        if unit['kind'] not in {'prose', 'heading'}:
            continue
        runs, index = list(re.finditer('`+', unit['text'])), 0
        while index < len(runs):
            opening = runs[index]
            before, slashes = opening.start(), 0
            while before and unit['text'][before - 1] == '\\':
                before, slashes = before - 1, slashes + 1
            if slashes % 2:
                index += 1
                continue
            close = next((j for j in range(index + 1, len(runs)) if len(runs[j][0]) == len(opening[0])), None)
            if close is None:
                index += 1
                continue
            closing = runs[close]
            spans.append({'start': unit['start'] + opening.start(), 'body_start': unit['start'] + opening.end(),
                          'body_end': unit['start'] + closing.start(), 'end': unit['start'] + closing.end(),
                          'delimiter_length': len(opening[0]), 'unit_kind': unit['kind'],
                          'body': unit['text'][opening.end():closing.start()]})
            index = close + 1
    require(len(spans) == len(old_spans) and [s['body'] for s in spans] == [s['body'] for s in old_spans],
            'md7_corrected_inline_spans_changed')
    return {'text': text, 'structure': structure, 'spans': spans, 'old_spans': old_spans, 'unmatched': unmatched}


def inline_reference_facts(span, candidate_start, candidate_end, base, v3, md, helper):
    text = span['body']
    result = {'span_start_char': span['start'], 'span_end_char': span['end'],
        'body_start_char': span['body_start'], 'body_end_char': span['body_end'],
        'delimiter_length': span['delimiter_length'], 'same_line': '\n' not in text,
        'candidate_wholly_inside_body': span['body_start'] <= candidate_start <= candidate_end <= span['body_end'],
        'candidate_equals_complete_span_with_delimiters': candidate_start == span['start'] and candidate_end == span['end'],
        'body_shape_predicates': closed_value_predicates(text, base, v3, md, helper)}
    if len(text) <= MAX_CONTEXT_CHARACTERS:
        call = re.fullmatch(r'\s*(?:[A-Za-z_$][A-Za-z0-9_$]*(?:::|->|\.|\\))*[A-Za-z_$][A-Za-z0-9_$]*\(\s*\)\s*;?\s*', text)
        result['complete_zero_argument_call_reference_shape'] = bool(call)
        result['complete_identifier_reference_shape'] = bool(IDENTIFIER.fullmatch(text.strip()))
        result['complete_empty_array_access_reference_shape'] = bool(re.fullmatch(r'\s*\$?[A-Za-z_][A-Za-z0-9_]*\[\]\s*', text))
    return result


def context_facts(view_model, start, end, base, v3, md, helper):
    text, structure = view_model['text'], view_model['structure']
    intersect = [u for u in structure['units'] if u['start'] < end and start < u['end']]
    spans = [s for s in view_model['spans'] if s['start'] < end and start < s['end']]
    contains = [s for s in spans if s['start'] <= start <= end <= s['end']]
    return {'structural_model': 'frozen_bounded_markdown_helper_not_native_commonmark',
        'unit_kinds': sorted({u['kind'] for u in intersect}),
        'unit_languages': sorted({u['language'] for u in intersect if u['language']}),
        'complete_inline_container_count': len(contains),
        'intersecting_inline_span_count': len(spans),
        'intersecting_inline_details_truncated': len(spans) > MAX_INLINE_DETAILS,
        'inline_references': [inline_reference_facts(s, start, end, base, v3, md, helper)
                              for s in spans[:MAX_INLINE_DETAILS]],
        'source_text_output': False}


def lexical_facts(value, v3):
    if len(value) > MAX_CONTEXT_CHARACTERS:
        return {'available': False, 'reason': 'bounded_span_length', 'metadata_truncated': True}
    tokens, comments, errors = v3['_lex'](value)
    counts = collections.Counter(t.kind for t in tokens)
    roles = collections.Counter()
    for index, token in enumerate(tokens):
        if token.kind != 'identifier':
            continue
        if index and tokens[index - 1].value.lower() in PUBLIC_DECLARATIONS:
            roles[PUBLIC_DECLARATIONS[tokens[index - 1].value.lower()]] += 1
        if index + 1 < len(tokens) and tokens[index + 1].value == '(':
            roles[PUBLIC_CALLS.get(token.value.casefold(), 'other_named_call_syntax')] += 1
    return {'available': True, 'token_count': len(tokens),
        'token_kind_counts': {k: counts[k] for k in ('identifier', 'string', 'number', 'regex', 'symbol') if counts[k]},
        'other_token_count': sum(v for k, v in counts.items() if k not in {'identifier','string','number','regex','symbol'}),
        'comment_count': len(comments), 'lexer_error_count': len(errors),
        'public_syntactic_role_counts': dict(roles), 'native_parser_used': False,
        'project_code_executed': False, 'metadata_truncated': False}


def occurrence(view_model, start, end, scopes, base, v3, md, helper, original_text=None, origins=None):
    body = view_model['text'][start:end]
    result = {**position(view_model['text'], start, end), 'match_scopes': sorted(scopes),
        'value_predicates': closed_value_predicates(body, base, v3, md, helper),
        'markdown_context': context_facts(view_model, start, end, base, v3, md, helper),
        'passive_lexical_shape': lexical_facts(body, v3)}
    if original_text is not None and origins is not None:
        result['original_source_span_exact'] = True
        result['original_start_char'], result['original_end_char'] = origins[start], origins[end]
        result['original_lf_line'] = original_text.count('\n', 0, origins[start]) + 1
        result['original_lf_end_line'] = original_text.count('\n', 0, origins[end]) + 1
    else:
        result['original_source_span_exact'] = False
    return result


def risky_opaque(value, md):
    if md['explicit_placeholder'](value):
        return False
    counts = collections.Counter(value)
    entropy = -sum(n / len(value) * math.log2(n / len(value)) for n in counts.values())
    return bool(len(value) > 2048 or len(value) >= 32 and re.fullmatch('[a-fA-F0-9]+', value)
        or entropy >= 3.5 and (any(c.islower() for c in value) and any(c.isupper() for c in value)
                              or any(c.isalpha() for c in value) and any(c.isdigit() for c in value)))


def locate_additional(finding, text, md):
    """Keep line views and whole-document views; a global view can leave a line unchanged."""
    rule, wanted_view, wanted_line = finding['rule'], finding.get('view'), finding.get('line')
    if rule not in HEURISTIC_RULES or wanted_view is None:
        return []
    matches = {}
    patterns = {'markdown.credential_label_value': md['ASSIGNED'],
                'markdown.header_candidate': md['HEADER'], 'markdown.query_candidate': md['QUERY'],
                'markdown.url_userinfo_candidate': md['USERINFO'],
                'markdown.opaque_token_requires_review': md['OPAQUE']}

    def add(view_name, body, offset, match, scope):
        group = 0 if rule == 'markdown.opaque_token_requires_review' else 1
        value = match[group]
        if wanted_view != view_name or (not risky_opaque(value, md) if group == 0 else md['explicit_placeholder'](value)):
            return
        start, end = offset + match.start(group), offset + match.end(group)
        key = (view_name, body, start, end)
        matches.setdefault(key, set()).add(scope)

    global_views = dict(md['text_views'](text))
    # Full views supply one consistent offset system even for an unchanged line.
    for view_name, body in global_views.items():
        if view_name != wanted_view:
            continue
        if rule == 'markdown.credential_label_value':
            for match in md['ASSIGNED'].finditer(body):
                if body.count('\n', 0, match.start()) + 1 == wanted_line:
                    add(view_name, body, 0, match, 'whole_document')
        line_starts = [0] + [m.end() for m in re.finditer('\n', body)]
        lines = body.splitlines()
        if type(wanted_line) is int and 1 <= wanted_line <= len(lines):
            current = lines[wanted_line - 1]
            for match in patterns[rule].finditer(current):
                add(view_name, body, line_starts[wanted_line - 1], match, 'line_in_full_view')
    # A normalization may occur only in one line. Normally it matches a full
    # view; distinct transformed line offsets remain explicitly local.
    plain_lines = text.splitlines()
    if type(wanted_line) is int and 1 <= wanted_line <= len(plain_lines):
        for view_name, current in md['text_views'](plain_lines[wanted_line - 1]):
            if view_name != wanted_view or view_name in global_views:
                continue
            for match in patterns[rule].finditer(current):
                add(view_name, current, 0, match, 'transformed_line_only')
    return [{'view': key[0], 'body': key[1], 'start': key[2], 'end': key[3], 'scopes': scopes}
            for key, scopes in matches.items()]


def original_metadata(path, text, findings, events, base, v3, md, helper, normalized, origins, vm):
    output = []
    full_tokens, unused_comments, unused_errors = v3['_lex'](text)
    by_offset = {token.start: token for token in full_tokens}
    for finding in findings:
        row = {'finding': finding, 'all_original_holds_retained': True, 'transfer_approved': False}
        anchors = []
        if finding['rule'] == 'secret.literal_credential_candidate':
            for match in base['ASSIGNMENT'].finditer(text):
                if text.count('\n', 0, match.start()) + 1 != finding['line']:
                    continue
                group = 'dv' if match['dv'] is not None else 'sv'
                value = match[group].strip()
                if len(value) < 4 or base['PLACEHOLDER'].fullmatch(value):
                    continue
                anchors.append((match.start(group), match.end(group), value, 'base_assignment_pattern'))
        else:
            associated = [e for e in events if e['finding'] == finding]
            row['trace_event_count'] = len(associated)
            row['trace_events'] = [{k: v for k, v in e.items() if k != 'finding'} for e in associated]
            for event in associated:
                start = event['char_offset']
                if finding['rule'] == 'secret.v3.cookie_header':
                    match = COOKIE_HEADER.match(text, start)
                    require(match is not None and len(match[2]) == finding['literal_length'],
                            'md7_cookie_header_anchor_changed')
                    anchors.append((match.start(2), match.end(2), match[2], 'frozen_cookie_header_pattern'))
                elif finding['rule'] == 'secret.v3.literal_assignment':
                    token = by_offset.get(start)
                    if token is not None and token.kind in {'string', 'number'}:
                        value = v3['_unquote'](token) if token.kind == 'string' else token.value
                        require(len(value) == finding['literal_length'], 'md7_literal_anchor_length_changed')
                        anchors.append((token.start, token.end, value, 'frozen_token_exact_offset'))
                elif finding['rule'] in LEXER_RULES:
                    length = 2 if finding['rule'].endswith('comment') else 1
                    anchors.append((start, start + length, text[start:start + length], 'generic_lexer_opener'))
        row['anchor_count'], row['anchors_truncated'] = len(anchors), len(anchors) > MAX_OCCURRENCES
        row['anchor_uniquely_resolved'] = len(anchors) == 1
        row['anchors'] = []
        for start, end, value, kind in anchors[:MAX_OCCURRENCES]:
            norm_start = bisect.bisect_left(origins, start)
            norm_end = bisect.bisect_left(origins, end)
            require(origins[norm_start] == start and origins[norm_end] == end, 'md7_original_offset_mapping_changed')
            result = occurrence(vm, norm_start, norm_end, {kind}, base, v3, md, helper, text, origins)
            result['decoded_value_predicates'] = closed_value_predicates(value, base, v3, md, helper)
            result['original_scanner_line'] = finding['line']
            row['anchors'].append(result)
        output.append(row)
    return output


def analyze(path, raw, expected, base, v3, telemetry, md, helper, prior=None):
    require(0 < len(raw) <= 128 * 1024, 'md7_source_size_outside_bound')
    cleaned, changes, baseline = base['sanitize_bytes'](path, raw)
    v3_findings, events = trace_v3(path, raw, v3)
    found = baseline + v3_findings
    require(cleaned == raw and changes == [] and normalized_findings(found) == normalized_findings(expected),
            'md7_original_full_finding_set_changed')
    supplemental = telemetry['scan_client_telemetry_extra'](path, raw, base)
    require(not supplemental, 'md7_supplemental_telemetry_changed')
    try:
        text = raw.decode('utf-8-sig', 'strict')
    except UnicodeDecodeError:
        raise ValueError('md7_utf8_encoding_changed') from None
    require(base['_decode'](raw) == text and v3['_decode'](raw) == text, 'md7_scanner_decode_disagreement')
    normalized, format_info, origins = normalized_map(text, helper)
    vm = model(normalized, md, helper)
    structure = vm['structure']
    if prior is not None:
        a = prior['analysis']
        # This is a whole-source pin, never an individual literal/value hash.
        require(prior['source']['sha256'] == hashlib.sha256(raw).hexdigest()
                and normalized_findings(a['original_findings']) == normalized_findings(found)
                and a['original_frozen_gates_rerun_unchanged'] and a['original_lexer_holds_retained']
                and a['source_transfer_approved'] is False and a['source_prior_metadata_exact']
                and a['format_diagnostics'] == format_info and a['coverage_complete'] == structure['coverage_complete']
                and a['analysis_lines'] == structure['line_count'] and a['section_count'] == structure['section_count']
                and a['fence_count'] == structure['fence_count'] and a['corrected_inline_span_count'] == len(vm['spans'])
                and a['unmatched_inline_markers'] == vm['unmatched'] and a['structural_uncertainty'] == structure['uncertainty']
                and not a['additional_candidates_truncated']
                and a['additional_candidate_count'] == len(a['additional_candidates'])
                and a['additional_lexer_diagnostic_count'] == len(a['additional_lexer_diagnostics']),
                'md7_immutable_structure_evidence_changed')
        additional, lexical = a['additional_candidates'], a['additional_lexer_diagnostics']
        evidence_mode = 'immutable_additional_findings_reused_after_fresh_source_and_structure_match'
    else:
        additional, lexical = helper['additional_probes'](normalized, base, v3, md, structure, vm['old_spans'])
        evidence_mode = 'fresh_complete_additional_probes'
    require(len(additional) <= MAX_FINDINGS and len(lexical) <= MAX_FINDINGS, 'md7_additional_metadata_budget')
    additional_rows, models = [], {('plain', normalized): vm}
    for index, finding in enumerate(additional):
        anchored = locate_additional(finding, normalized, md)
        rows = []
        for item in anchored[:MAX_OCCURRENCES]:
            key = (item['view'], item['body'])
            if key not in models:
                models[key] = model(item['body'], md, helper)
            current = models[key]
            exact = item['body'] == normalized
            facts = occurrence(current, item['start'], item['end'], item['scopes'], base, v3, md, helper,
                               text if exact else None, origins if exact else None)
            facts['candidate_length_equals_recorded_first_occurrence'] = (
                finding.get('candidate_length') == item['end'] - item['start'])
            facts['pattern_reached_512_character_capture_limit'] = (
                finding['rule'] == 'markdown.credential_label_value' and item['end'] - item['start'] == 512)
            rows.append(facts)
        additional_rows.append({'finding_index': index, 'finding': finding, 'occurrence_count': len(anchored),
            'occurrences_truncated': len(anchored) > MAX_OCCURRENCES,
            'anchor_available': bool(anchored), 'occurrences': rows,
            'unresolved_finding_retained': True, 'automatic_clearance': False})
    result = {'schema': 'online-store-md7-semantic-metadata/v1',
        'original_full_findings': found, 'original_full_findings_exact': True,
        'unchanged_v3_one_pass_trace': True, 'supplemental_telemetry_findings': supplemental,
        'source_encoding': 'utf8_sig_strict', 'format_diagnostics': format_info,
        'structure': {'model': 'frozen_bounded_markdown_helper_not_native_commonmark',
            'coverage_complete': structure['coverage_complete'], 'analysis_lines': structure['line_count'],
            'section_count': structure['section_count'], 'fence_count': structure['fence_count'],
            'corrected_inline_span_count': len(vm['spans']), 'structural_uncertainty': structure['uncertainty'],
            'unmatched_inline_markers': vm['unmatched'], 'native_commonmark_parser_used': False},
        'original_finding_metadata': original_metadata(path, text, found, events, base, v3, md, helper, normalized, origins, vm),
        'additional_evidence_mode': evidence_mode, 'additional_findings': additional,
        'additional_finding_count': len(additional), 'additional_finding_metadata': additional_rows,
        'additional_lexer_diagnostics': lexical, 'additional_lexer_diagnostic_count': len(lexical),
        'all_original_holds_retained': True, 'all_additional_candidates_retained': True,
        'allowance_creation': False, 'target_export_approved': False, 'source_bytes_changed': False,
        'project_code_executed': False, 'raw_or_sanitized_source_copy_exported': False,
        'literal_values_output': False, 'literal_value_hashes_output': False,
        'references_opened': False, 'view_normalization_is_analysis_only': True}
    result['metadata_truncated'] = metadata_truncated(result)
    return result


def self_test(base, v3, telemetry, md, helper):
    passed = []

    def test(name, condition):
        require(condition, 'md7_self_test_failed')
        passed.append(name)

    fixture = 'alpha\r\nbeta\rgamma\u2028delta\x01end'
    norm, info, mapping = normalized_map(fixture, helper)
    test('line_mapping_crlf_barecr_unicode_control', norm == 'alpha\nbeta\ngamma\ndelta end'
         and mapping[6] == 7 and info['category_counts']['bare_cr'] == 1)
    vm = model('plain `path/*` and ``x`y``\n', md, helper)
    test('backtick_pairs_and_glob', len(vm['spans']) == 2 and vm['spans'][0]['body'] == 'path/*')
    vm = model('`foo\\`bar`\n', md, helper)
    test('backslash_inside_code_not_escape', vm['spans'][0]['body'] == 'foo\\')
    vm = model('\\`unopened\n\n```txt\n`data`\n```\n', md, helper)
    test('escaped_opener_and_fence_data', not vm['spans'] and vm['structure']['fence_count'] == 1)
    value = 'SyntheticSecretQ7R8NeverExpose'
    facts = closed_value_predicates(value, base, v3, md, helper)
    test('secret_shaped_identifier_no_clearance', facts['identifier_only_shape'] and not facts['credential_status_proven']
         and not facts['closed_documentation_word_match'] and value.encode() not in canonical(facts))
    facts = closed_value_predicates('YOUR_PASSWORD', base, v3, md, helper)
    test('closed_placeholder_is_diagnostic_only', facts['closed_documentation_word_match']
         and not facts['credential_status_proven'])
    facts = closed_value_predicates('docs/example_20260101.sql', base, v3, md, helper)
    test('relative_public_suffix_shape', facts['relative_file_reference_shape'] and facts['public_file_suffix_class'] == 'sql')
    facts = closed_value_predicates('https://invalid.example/private.txt?token=abcd', base, v3, md, helper)
    test('url_not_relative_file_predicate', not facts.get('relative_file_reference_shape'))
    text = 'auth: text\nfullwidth Ａ\n'
    findings = md['extra_candidates'](text, base, v3)
    target = next(r for r in findings if r['line'] == 1 and r['view'] == 'unicode_normalized')
    anchors = locate_additional(target, text, md)
    test('whole_unicode_view_unchanged_line_anchor', len(anchors) == 1 and anchors[0]['body'][anchors[0]['start']:anchors[0]['end']] == 'text')
    raw = b'Cookie: sample=opaque\n'
    found, events = trace_v3('fixture.md', raw, v3)
    test('call_only_trace_same_findings', found == v3['scan_secrets_v3']('fixture.md', raw)
         and len(events) == len(found) and sys.gettrace() is None)
    previous = lambda *args: None
    try:
        sys.settrace(previous)
        rejected = False
        try:
            trace_v3('fixture.md', raw, v3)
        except ValueError as exc:
            rejected = str(exc) == 'md7_existing_trace_hook_preserved'
        test('existing_trace_hook_not_replaced', rejected and sys.gettrace() is previous)
    finally:
        sys.settrace(None)
    raw = ('# Probe\n\nCookie: sample=' + value + '\n\n`path/*`\n').encode()
    cleaned, changes, baseline = base['sanitize_bytes']('fixture.md', raw)
    expected = baseline + v3['scan_secrets_v3']('fixture.md', raw)
    result = analyze('fixture.md', raw, expected, base, v3, telemetry, md, helper)
    test('complete_metadata_does_not_contain_synthetic_value', value.encode() not in canonical(result)
         and result['all_original_holds_retained'] and not result['target_export_approved'])
    rejected = False
    try:
        analyze('fixture.md', raw, [], base, v3, telemetry, md, helper)
    except ValueError as exc:
        rejected = str(exc) == 'md7_original_full_finding_set_changed'
    test('finding_mismatch_rejected', rejected)
    long_model = model('a' * 4097, md, helper)
    long_anchor = occurrence(long_model, 0, 4097, {'synthetic_original'}, base, v3, md, helper)
    test('original_anchor_nested_truncation_aggregated', metadata_truncated(
        {'original_finding_metadata': [{'anchors': [long_anchor]}]})
         and long_anchor['passive_lexical_shape']['metadata_truncated']
         and long_anchor['value_predicates']['predicate_details_unavailable_due_to_length'])
    return {'passed': len(passed), 'failed': 0, 'cases': passed,
            'synthetic_only': True, 'source_payloads_read': False}
