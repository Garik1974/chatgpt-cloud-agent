"""Focused passive metadata probes. No I/O, source execution, values or clearance.

The V3 observer uses the exact add() emission frame and candidate ancestry. The
frozen scanner is never patched. Observed and unobserved results must agree.
The pinned root23 helper supplies lexical views and fixed public API categories.
"""
import bisect
import collections
import json
import re
import sys
import types

MAX_EVENTS = 512
MAX_RENDERED_TOKENS = 8192
MAX_SPAN_RENDER = 6144
MAX_BINDINGS = 128
MAX_CALLS = 96
MAX_USAGES = 256
MAX_RELEVANT_IDENTIFIERS = 128
MAX_MEMBER_ASSIGNMENTS = 128
FIELD_CLASSES = frozenset(('cookie', 'password', 'authorization', 'secret', 'key', 'token',
    'ambiguous', 'environment_key', 'hmac_key', 'database_password', 'encryption_key', 'signing_key'))
SINKS = frozenset(('hash_hmac', 'hash_equals', 'openssl_encrypt', 'openssl_decrypt',
    'sodium_crypto_secretbox', 'sodium_crypto_secretbox_open', 'password_hash',
    'password_verify', 'crypt', 'curl_setopt', 'pdo', 'mysqli', 'mysqli_connect',
    'pg_connect', 'define', 'putenv', 'eval', 'exec', 'Function', 'create_function',
    'setcookie', 'setrawcookie', 'mysql_connect', 'mysqli_real_connect', 'real_connect',
    'createhmac', 'ftp_login', 'ldap_bind', 'imap_open', 'createcipheriv', 'createdecipheriv',
    'sign', 'encrypt', 'decrypt'))
FIXED_PROPERTIES = {'src': 'image_source', 'srcset': 'image_source_set',
    'onload': 'load_handler', 'onerror': 'error_handler', 'width': 'image_width',
    'height': 'image_height', 'naturalWidth': 'intrinsic_width',
    'naturalHeight': 'intrinsic_height', 'complete': 'load_complete',
    'crossOrigin': 'cross_origin_mode', 'referrerPolicy': 'referrer_policy',
    'textContent': 'dom_text_content', 'innerHTML': 'dom_markup',
    'value': 'form_value', 'type': 'form_type', 'password': 'password_property',
    'apiKey': 'api_key_property', 'token': 'token_property', 'secret': 'secret_property'}
EXTRA_CALL_ROLES = {'appendchild': 'dom_append_child', 'append': 'append_named_method',
    'replacechild': 'dom_replace_child', 'createelement': 'dom_create_element',
    'image': 'image_constructor', 'removechild': 'dom_remove_child',
    'removeattribute': 'dom_attribute_remove', 'fetch': 'fetch_request',
    'open': 'open_named_call', 'settimeout': 'timer_schedule',
    'cleartimeout': 'timer_cancel', 'urlsearchparams': 'url_query_construct'}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def full_safe_finding(finding, path):
    """Preserve every field or fail. No silently omitted surface/sink/class."""
    allowed = {'path', 'rule', 'severity', 'count', 'line', 'argument', 'literal_length',
        'literal_values_omitted', 'literal_assignment_resolved', 'url_or_payload_omitted',
        'field_class', 'sink', 'surface'}
    require(type(finding) is dict and set(finding) <= allowed and finding.get('path') == path,
            'finding_schema_or_path_not_supported')
    require(isinstance(finding.get('rule'), str) and
            re.fullmatch(r'[A-Za-z0-9_.-]{1,160}', finding['rule']) is not None,
            'finding_rule_not_supported')
    require(finding.get('severity') in {'block', 'review', 'info'}, 'finding_severity_not_supported')
    for key in ('count', 'line', 'argument', 'literal_length'):
        require(key not in finding or type(finding[key]) is int and 0 <= finding[key] <= 100000000,
                'finding_number_not_supported')
    for key in ('literal_values_omitted', 'literal_assignment_resolved', 'url_or_payload_omitted'):
        require(key not in finding or type(finding[key]) is bool, 'finding_boolean_not_supported')
    require('field_class' not in finding or finding['field_class'] in FIELD_CLASSES,
            'finding_class_not_supported')
    require('sink' not in finding or finding['sink'] in SINKS, 'finding_sink_not_supported')
    require('surface' not in finding or finding['surface'] == 'comment', 'finding_surface_not_supported')
    return dict(finding)


def code_by_name(function, required):
    codes, pending = {}, [function.__code__]
    while pending:
        code = pending.pop()
        codes.setdefault(code.co_name, []).append(code)
        pending.extend(item for item in code.co_consts if isinstance(item, types.CodeType))
    require(all(len(codes.get(name, [])) == 1 for name in required), 'frozen_trace_code_shape_changed')
    return {name: codes[name][0] for name in required}


def trace_v3(path, raw, v3, roles):
    scanner = v3['scan_secrets_v3']
    codes = code_by_name(scanner, ('add', 'candidates', 'scan_segment'))
    require(sys.gettrace() is None, 'existing_trace_hook_preserved')
    events = []

    def tracer(frame, event, unused_arg):
        if event != 'call' or frame.f_code is not codes['add']:
            return None
        local = frame.f_locals
        rule, offset, metadata = local['rule'], local['offset'], local['metadata']
        line = bisect.bisect_right(local['line_starts'], offset)
        identity = (rule, line, offset, metadata.get('field_class'), metadata.get('argument'))
        if identity in local['seen'] or len(local['findings']) >= v3['MAX_FINDINGS']:
            return None
        require(len(events) < MAX_EVENTS and type(offset) is int and offset >= 0,
                'trace_event_limit_or_position')
        expected = {'path': local['path'], 'rule': 'secret.v3.' + rule,
                    'severity': local['severity'], 'count': 1, 'line': line, **metadata}
        full_safe_finding(expected, path)
        record = {'expected_finding': expected, 'char_offset': offset, 'ancestry': [], 'origin': None,
                  'comment_segment_private': None}
        parent, depth = frame.f_back, 0
        while parent is not None and depth < 20:
            state = parent.f_locals
            if parent.f_code is codes['candidates']:
                left, right, tokens, base = state['start'], state['end'], state['tokens'], state.get('base', 0)
                if 0 <= left < right <= len(tokens):
                    record['ancestry'].append({
                        'start_char': base + tokens[left].start, 'end_char': base + tokens[right - 1].end,
                        'start_token_in_segment': left, 'end_token_in_segment': right,
                        'rule': state['rule'], 'field_class': state['field_class'],
                        'argument': state.get('argument'), 'named_api_role': roles['fixed_role'](state.get('sink') or ''),
                        'resolved_names_private': tuple(state.get('resolved', ())),
                        'source_surface': 'code' if state.get('comments_allowed', True) else 'comment'})
            if parent.f_code is codes['scan_segment'] and record['origin'] is None:
                tokens, i = state.get('tokens', ()), state.get('i')
                if type(i) is int and 0 <= i < len(tokens):
                    record['origin'] = state.get('base', 0) + tokens[i].start
                if not state.get('comments_allowed', True):
                    record['comment_segment_private'] = (state.get('base', 0), state['segment'])
            if parent.f_code is scanner.__code__:
                parent = None
                break
            parent, depth = parent.f_back, depth + 1
        require(parent is None, 'trace_ancestry_depth_limit')
        events.append(record)
        return None

    try:
        sys.settrace(tracer)
        result = scanner(path, raw)
    finally:
        sys.settrace(None)
    require([x['expected_finding'] for x in events] == result, 'trace_emission_alignment_failed')
    require(scanner(path, raw) == result, 'trace_changed_frozen_findings')
    return result, events


def trace_extra(path, raw, extra, base):
    scanner = extra['scan_client_telemetry_extra']
    add_code = code_by_name(scanner, ('add',))['add']
    require(sys.gettrace() is None, 'existing_trace_hook_preserved')
    events = []

    def tracer(frame, event, unused_arg):
        if event != 'call' or frame.f_code is not add_code:
            return None
        local = frame.f_locals
        rule, offset = local['rule'], local['offset']
        if (rule, offset) in local['seen'] or len(local['findings']) >= extra['MAX_FINDINGS'] - 1:
            return None
        require(len(events) < 256 and type(offset) is int and offset >= 0, 'extra_trace_event_limit')
        expected = {'path': local['path'], 'rule': rule, 'severity': 'review',
                    'line': bisect.bisect_right(local['lines'], offset), 'count': 1}
        full_safe_finding(expected, path)
        events.append({'expected_finding': expected, 'char_offset': offset})
        return None

    try:
        sys.settrace(tracer)
        found = scanner(path, raw, base)
    finally:
        sys.settrace(None)
    require([e['expected_finding'] for e in events] == found, 'extra_trace_emission_alignment_failed')
    require(scanner(path, raw, base) == found, 'extra_trace_changed_frozen_findings')
    return found, events


def fixed_call(name, roles):
    return EXTRA_CALL_ROLES.get(name.lower(), roles['fixed_role'](name))


def make_view(text, suffix, core, v3, roles):
    class FocusView(roles['View']):
        def __init__(self):
            super().__init__(text, suffix, core, v3)
            self.selected_tokens, self.selection_limit = set(), False
            self.spans, self.span_keys = [], {}
            for call in self.calls:
                call['role'] = fixed_call(call['identifier_private'], roles)

        def span(self, left, right):
            require(0 <= left <= right <= len(self.tokens), 'focus_span_invalid')
            key = (left, right)
            if key in self.span_keys:
                return self.span_keys[key]
            # Exact boundaries are retained even for long expressions. The head and
            # tail are rendered explicitly; omission is never called complete.
            wanted = list(range(left, right)) if right - left <= MAX_SPAN_RENDER else (
                list(range(left, min(right, left + 4608))) + list(range(max(left + 4608, right - 1536), right)))
            actual = []
            for i in wanted:
                if i in self.selected_tokens or len(self.selected_tokens) < MAX_RENDERED_TOKENS:
                    self.selected_tokens.add(i)
                    actual.append(i)
                else:
                    self.selection_limit = True
            kinds = collections.Counter(t.kind for t in self.tokens[left:right])
            sensitive = collections.Counter(v3['_classify'](t.value) for t in self.tokens[left:right]
                                            if t.kind == 'identifier' and v3['_classify'](t.value) in FIELD_CLASSES)
            number = len(self.spans) + 1
            self.span_keys[key] = number
            self.spans.append({'span_id': number, 'token_start': left, 'token_end': right,
                'token_count': right - left, 'char_start': self.tokens[left].start if left < right else None,
                'char_end': self.tokens[right - 1].end if left < right else None,
                'token_kind_counts': dict(kinds), 'sensitive_identifier_class_counts': dict(sensitive),
                'rendered_token_indexes': actual, 'omitted_token_count': right - left - len(actual),
                'complete_token_rendering': len(actual) == right - left,
                'aggregate_counts_cover_complete_span': True})
            return number

        def token_metadata(self, i):
            t = self.tokens[i]
            result = {'token_index': i, 'kind': t.kind, **self.position(t.start),
                      'end_char': t.end, 'function_scope': self.scope(i)}
            if t.kind == 'identifier':
                result['identifier_id'] = self.ident(t.value)
                if t.value in core['KEYWORDS']:
                    result['keyword'] = t.value
                if t.value in roles['IDENT_ROLES']:
                    result['named_role'] = roles['IDENT_ROLES'][t.value]
                if t.value in FIXED_PROPERTIES:
                    result['named_property_role'] = FIXED_PROPERTIES[t.value]
                if fixed_call(t.value, roles) != 'unclassified_named_call':
                    result['named_api_role'] = fixed_call(t.value, roles)
                classified = v3['_classify'](t.value)
                if classified in FIELD_CLASSES:
                    result['sensitive_name_class'] = classified
            elif t.kind == 'symbol':
                result['symbol'] = t.value if t.value in core['SYMBOLS'] or t.value in {'++','--','+=','-='} else 'other_symbol'
            elif t.kind == 'string':
                if len(t.value) <= 16384:
                    value = v3['_unquote'](t)
                    result['literal_metadata'] = roles['literal_roles'](value, core, v3)
                    result['literal_metadata']['all_mask_characters'] = bool(value and re.fullmatch(r'[\s*•●xX#_-]+', value))
                    result['literal_metadata']['contains_mask_character'] = any(c in value for c in '*•●')
                else:
                    result['literal_metadata'] = {'source_chars': len(t.value), 'not_decoded_due_to_limit': True}
            elif t.kind == 'number':
                result['numeric_shape'] = {'source_chars': len(t.value),
                    'decimal_integer': re.fullmatch(r'[0-9]+', t.value) is not None,
                    'numeric_zero': re.fullmatch(r'0+(?:\.0+)?', t.value) is not None,
                    'hexadecimal_integer': re.fullmatch(r'0[xX][0-9a-fA-F]+', t.value) is not None,
                    'numeric_value_output': False}
            return result

        def call_fact(self, call):
            i = call['index']
            receiver = 'unqualified_name'
            if i >= 2 and self.tokens[i - 1].value in {'.','->','::'}:
                receiver = roles['IDENT_ROLES'].get(self.tokens[i - 2].value, 'other_receiver_name_or_expression')
            return {'token_index': i, **self.position(self.tokens[i].start), 'end_char': self.tokens[call['end'] - 1].end,
                'function_scope': call['scope'], 'callee_identifier_id': self.ident(call['identifier_private']),
                'named_api_role': call['role'], 'receiver_class': receiver,
                'argument_count': len(call['args']), 'argument_span_ids': [self.span(a, b) for a, b in call['args'][:12]],
                'arguments_truncated': len(call['args']) > 12, 'runtime_binding_proven': False,
                'dependency_opened_or_call_executed': False}

    return FocusView()


QUERY_PATTERN = re.compile(r'(?i)[?&](password|passwd|pwd|api[_-]?key|access[_-]?token|secret|auth[_-]?token|token|key)=([^&\s<>"\']{1,512})')


def query_fact(event, view, core, v3):
    matches = [m for m in QUERY_PATTERN.finditer(view.text) if m.start() == event['char_offset']]
    require(len(matches) == 1, 'exact_query_span_not_unique')
    match = matches[0]
    require(len(match[2]) == event['expected_finding']['literal_length'], 'exact_query_length_changed')
    left, right = view.index_at(match.start()), view.index_at(match.end() - 1)
    result = {'match_start_char': match.start(), 'match_end_char': match.end(),
        'value_start_char': match.start(2), 'value_end_char': match.end(2),
        'value_shape': core['value_shape'](match[2], v3), 'raw_value_output': False,
        'capture_has_code_operator_punctuation': any(c in match[2] for c in '+(){};'),
        'single_primary_token': left is not None and left == right,
        'primary_token_kind': view.tokens[left].kind if left is not None and left == right else None}
    if left is not None:
        result['surrounding_span_id'] = view.span(max(0, left - 12), min(len(view.tokens), (right if right is not None else left) + 13))
    return result


def analyze(path, raw, findings, selected_indexes, core, v3, roles, extra, base):
    text = v3['_decode'](raw)
    require(text is not None and path.endswith('.js'), 'focus_probe_text_type')
    require(selected_indexes == sorted(set(selected_indexes)) and
            all(type(i) is int and 0 <= i < len(findings) for i in selected_indexes), 'selected_finding_indexes_invalid')
    for finding in findings:
        full_safe_finding(finding, path)
    view = make_view(text, '.js', core, v3, roles)
    frozen, traced = trace_v3(path, raw, v3, roles)
    actual_v3 = [(i, f) for i, f in enumerate(findings) if f['rule'].startswith('secret.v3.')]
    require(frozen == [f for i, f in actual_v3], 'focus_frozen_v3_order_changed')
    extra_findings, extra_events = trace_extra(path, raw, extra, base)
    actual_extra = [(i, f) for i, f in enumerate(findings) if f['rule'].startswith('telemetry.extra_')]
    require(extra_findings == [f for i, f in actual_extra], 'focus_extra_finding_order_changed')
    trace_map = {index: event for (index, unused), event in zip(actual_v3, traced)}
    extra_map = {index: event for (index, unused), event in zip(actual_extra, extra_events)}
    selected, focus, relevant, extra_records = [], [], set(), []
    utf8_exact = text.encode('utf-8') == raw

    def add_focus(a, b):
        if a is None or b is None:
            return None
        focus.append((a, b))
        return view.span(a, b)

    for index in selected_indexes:
        finding = findings[index]
        item = {'finding_index': index, 'finding': full_safe_finding(finding, path), 'source_surface': finding.get('surface', 'code_or_unclassified')}
        if index in trace_map:
            event = trace_map[index]
            offset = event['char_offset']
            item.update({**view.position(offset), 'offset_unit': 'decoded_unicode_codepoint',
                'raw_utf8_byte_offset': len(text[:offset].encode('utf-8')) if utf8_exact else None,
                'raw_utf8_offset_mapping_exact': utf8_exact, 'exact_frozen_add_emission': True,
                'candidate_ancestry': []})
            anchor = view.index_at(offset)
            item['anchor_token_index'] = anchor
            if anchor is not None:
                item['anchor_kind'] = view.tokens[anchor].kind
                item['anchor_context_span_id'] = add_focus(max(0, anchor - 12), min(len(view.tokens), anchor + 13))
            for chain in event['ancestry']:
                record = {k: v for k, v in chain.items() if k != 'resolved_names_private'}
                require(record['field_class'] in FIELD_CLASSES and re.fullmatch(r'[a-z_]{1,100}', record['rule']),
                        'trace_candidate_metadata_not_supported')
                record['resolved_identifier_ids'] = [view.ident(name) for name in chain['resolved_names_private']]
                record['boundary_is_exact_frozen_candidate_interval'] = True
                record['native_language_expression_boundary_proven'] = False
                relevant.update(chain['resolved_names_private'])
                a, b = view.index_at(chain['start_char']), view.index_at(chain['end_char'] - 1)
                if chain['source_surface'] == 'code' and a is not None and b is not None:
                    record['expression_span_id'] = add_focus(a, b + 1)
                else:
                    record['primary_code_expression_unavailable'] = True
                item['candidate_ancestry'].append(record)
            if event['origin'] is not None:
                origin = view.index_at(event['origin'])
                item['scan_loop_origin'] = {**view.position(event['origin']), 'token_index': origin}
                if origin is not None:
                    item['scan_loop_origin']['context_span_id'] = add_focus(max(0, origin - 12), min(len(view.tokens), origin + 13))
            if event['comment_segment_private'] is not None:
                base_offset, comment_text = event['comment_segment_private']
                comment_view = make_view(comment_text, '.js', core, v3, roles)
                local_anchor = comment_view.index_at(offset - base_offset)
                comment_tokens = []
                if local_anchor is not None:
                    for local_i in range(max(0, local_anchor - 24), min(len(comment_view.tokens), local_anchor + 25)):
                        token_record = comment_view.token_metadata(local_i)
                        token_record.update(view.position(base_offset + token_record['char_offset']))
                        token_record['end_char'] += base_offset
                        comment_tokens.append(token_record)
                item['comment_context'] = {'identifier_namespace': 'comment_emission',
                    'base_char_offset': base_offset, 'total_comment_tokens': len(comment_view.tokens),
                    'anchor_token_index_in_comment': local_anchor, 'tokens': comment_tokens,
                    'whole_comment_rendered': len(comment_tokens) == len(comment_view.tokens),
                    'comment_text_exported': False}
            if finding['rule'] == 'secret.v3.query_credential':
                item['query_match'] = query_fact(event, view, core, v3)
        elif index in extra_map:
            event = extra_map[index]
            anchor = view.index_at(event['char_offset'])
            item.update({**view.position(event['char_offset']), 'exact_extra_add_emission': True, 'anchor_token_index': anchor})
            if anchor is not None:
                item['anchor_context_span_id'] = add_focus(max(0, anchor - 12), min(len(view.tokens), anchor + 24))
                extra_records.append((index, anchor))
        elif finding['rule'] == 'telemetry.client_send_beacon':
            calls = [c for c in view.calls if c['role'] == 'beacon_send' and
                     view.position(view.tokens[c['index']].start)['line'] == finding['line']]
            item['all_named_call_candidate_token_indexes'] = [c['index'] for c in calls]
            item['binding_not_selected_by_first_line_token'] = True
            for call in calls:
                add_focus(call['index'], call['end'])
        else:
            item['exact_anchor_not_supported_for_this_rule'] = True
        selected.append(item)

    # Track Image receiver candidates from exact supplemental emissions, then
    # include simple assignments, aliases and all known member writes. No scope
    # inference is promoted to control-flow or runtime data-flow proof.
    image_names = set()
    for index, anchor in extra_records:
        if findings[index]['rule'] != 'telemetry.extra_image_instance_request':
            continue
        receiver = anchor - 1
        if receiver >= 1 and view.tokens[receiver].value == '?':
            receiver -= 1
        if receiver >= 0 and view.tokens[receiver].kind == 'identifier':
            image_names.add(view.tokens[receiver].value)
    for unused_depth in range(3):
        for assignment in view.assignments:
            if assignment['right'] - assignment['left'] == 1:
                right = view.tokens[assignment['left']]
                if right.kind == 'identifier' and (right.value in image_names or assignment['identifier_private'] in image_names):
                    image_names.add(right.value)
                    image_names.add(assignment['identifier_private'])
    relevant.update(image_names)
    members, member_total = [], 0
    for i in range(2, len(view.tokens) - 1):
        if view.tokens[i].kind != 'identifier' or view.tokens[i - 1].value != '.' or view.tokens[i - 2].value not in image_names:
            continue
        member_total += 1
        if len(members) >= MAX_MEMBER_ASSIGNMENTS:
            continue
        end = view.expression_end(i + 2) if view.tokens[i + 1].value == '=' else min(len(view.tokens), i + 4)
        members.append({'receiver_identifier_id': view.ident(view.tokens[i - 2].value),
            'property_identifier_id': view.ident(view.tokens[i].value), 'token_index': i,
            'named_property_role': FIXED_PROPERTIES.get(view.tokens[i].value, 'other_property'),
            'assignment_present': view.tokens[i + 1].value == '=', 'function_scope': view.scope(i),
            'context_span_id': add_focus(max(0, i - 2), end), 'candidate_not_runtime_flow_proof': True})

    for a, b in focus:
        relevant.update(t.value for t in view.tokens[a:min(b, a + 256)] if t.kind == 'identifier' and t.value not in core['KEYWORDS'])
    # Fixed public names do not need global variable-binding search.
    relevant = {name for name in relevant if name not in roles['IDENT_ROLES'] and
                fixed_call(name, roles) == 'unclassified_named_call'}
    relevant_limit = len(relevant) > MAX_RELEVANT_IDENTIFIERS
    relevant = set(sorted(relevant, key=lambda value: view.ident(value))[:MAX_RELEVANT_IDENTIFIERS])
    chosen, binding_limit = [], False
    for unused_depth in range(3):
        more = [a for a in view.assignments if a['identifier_private'] in relevant and a not in chosen]
        if not more:
            break
        available = MAX_BINDINGS - len(chosen)
        chosen.extend(more[:available])
        if len(more) > available:
            binding_limit = True
            break
        additions = {t.value for a in more for t in view.tokens[a['left']:min(a['right'], a['left'] + 256)]
                     if t.kind == 'identifier' and t.value not in core['KEYWORDS'] and t.value not in roles['IDENT_ROLES']
                     and fixed_call(t.value, roles) == 'unclassified_named_call'}
        relevant.update(additions)
        if len(relevant) > MAX_RELEVANT_IDENTIFIERS:
            relevant_limit = True
            relevant = set(sorted(relevant, key=lambda value: view.ident(value))[:MAX_RELEVANT_IDENTIFIERS])
    bindings = []
    for assignment in chosen:
        bindings.append({'identifier_id': view.ident(assignment['identifier_private']),
            'assignment_token': assignment['operator_index'], 'function_scope': assignment['scope'],
            'member_lhs': assignment['member_lhs'], 'right_span_id': add_focus(assignment['left'], assignment['right']),
            'candidate_not_control_flow_resolution': True})
    calls = [c for c in view.calls if any(a <= c['index'] < b or c['index'] <= a < c['end'] for a, b in focus)]
    call_records = [view.call_fact(c) for c in calls[:MAX_CALLS]]
    usages, usage_total = [], 0
    for i, token in enumerate(view.tokens):
        if token.kind != 'identifier' or token.value not in relevant:
            continue
        usage_total += 1
        if len(usages) < MAX_USAGES:
            usages.append({'identifier_id': view.ident(token.value), 'token_index': i,
                **view.position(token.start), 'function_scope': view.scope(i),
                'context_span_id': view.span(max(0, i - 4), min(len(view.tokens), i + 5))})
    token_records = [view.token_metadata(i) for i in sorted(view.selected_tokens)]
    used_scopes = {r['function_scope'] for r in token_records} | {0}
    return {'schema': 'online-store-exact-focused-code-role-probe/v1',
        'emissions': selected, 'spans': view.spans, 'tokens': token_records, 'calls': call_records,
        'bindings': bindings, 'usages': usages, 'image_members': members,
        'function_scopes': [scope for scope in view.functions if scope['scope_id'] in used_scopes],
        'full_finding_count': len(findings), 'selected_finding_indexes': selected_indexes,
        'frozen_v3_emissions_reproduced_exactly': True, 'full_v3_event_count': len(traced),
        'frozen_extra_emissions_reproduced_exactly': True, 'full_extra_event_count': len(extra_events),
        'selected_finding_count': len(selected), 'token_count': len(view.tokens),
        'rendered_unique_tokens': len(token_records), 'token_budget_exhausted': view.selection_limit,
        'truncated_span_count': sum(not x['complete_token_rendering'] for x in view.spans),
        'binding_candidate_limit_reached': binding_limit, 'relevant_identifier_limit_reached': relevant_limit,
        'binding_search_depth_limit': 3, 'call_count_before_limit': len(calls), 'calls_truncated': len(calls) > MAX_CALLS,
        'usage_count_before_limit': usage_total, 'usages_truncated': usage_total > MAX_USAGES,
        'image_member_count_before_limit': member_total, 'image_members_truncated': member_total > MAX_MEMBER_ASSIGNMENTS,
        'lexer_errors': [{'rule': rule, **view.position(pos)} for rule, pos in view.errors],
        'function_model_unresolved_count': view.function_model_unresolved,
        'arrow_function_model_unavailable_count': view.arrow_tokens,
        'scope_model_limitations': ['Function keyword scopes only; block, class-method and arrow bindings are not proven.',
            'Identifier references and assignments are candidates, not runtime or control-flow proof.',
            'Long spans keep complete aggregate counts but explicitly omit token details outside the bounded head and tail.',
            'All original findings remain held; no diagnostic fact is an export allowance.'],
        'source_text_exported': False, 'literal_values_exported': False, 'literal_value_hashes_exported': False,
        'raw_application_identifiers_exported': False, 'project_code_executed': False, 'network_operations': 0,
        'all_original_holds_retained': True, 'review_required': True, 'transfer_allowed': False,
        'automatic_allowance_created': False}


def self_test(core, v3, roles, extra, base, scope):
    """Finite adversarial synthetic fixtures; no original source data or I/O."""
    checked = []

    def probe(source, selected=None):
        raw = source.encode('utf-8')
        found = (v3['scan_secrets_v3']('fixture.js', raw)
                 + scope['client_telemetry_findings']('fixture.js', raw, base)
                 + extra['scan_client_telemetry_extra']('fixture.js', raw, base))
        result = analyze('fixture.js', raw, found, list(range(len(found))) if selected is None else selected,
                         core, v3, roles, extra, base)
        require(not result['transfer_allowed'] and result['all_original_holds_retained'], 'selftest_hold_retention')
        require(sys.gettrace() is None, 'selftest_trace_hook_leaked')
        return found, result

    source = 'const fixtureOtherName="SYNTHETIC_AAA_12345";const password="SYNTHETIC_BBB_12345";'
    found, result = probe(source)
    exact = [e for e in result['emissions'] if e['finding']['rule'] == 'secret.v3.literal_assignment']
    require(len(exact) == 1 and exact[0]['char_offset'] == source.index('"SYNTHETIC_BBB'), 'selftest_equal_length_anchor')
    require('SYNTHETIC_' not in canonical(result) and 'fixtureOtherName' not in canonical(result), 'selftest_no_values_or_identifiers')
    checked.append('exact_equal_length_anchor')

    found, result = probe('for(let password=0;password<10;password++){const x=1;}')
    require(any(e.get('anchor_kind') == 'number' for e in result['emissions']), 'selftest_numeric_anchor')
    require(any(t.get('numeric_shape', {}).get('numeric_zero') for t in result['tokens']), 'selftest_numeric_shape')
    checked.append('numeric_loop_anchor')

    found, result = probe('const fixtureStoredKey="SYNTHETIC_PRIVATE_12345";const password=fixtureStoredKey;')
    require(any(e['finding'].get('literal_assignment_resolved') and len(e.get('candidate_ancestry', [])) >= 2
                for e in result['emissions']), 'selftest_indirection_ancestry')
    require('fixtureStoredKey' not in canonical(result), 'selftest_binding_name_redaction')
    checked.append('indirect_assignment_ancestry')

    found, result = probe('// password="SYNTHETIC_COMMENT_12345";\nconst x=0;')
    comments = [e for e in result['emissions'] if e['finding'].get('surface') == 'comment']
    require(comments and all(e.get('comment_context', {}).get('tokens') for e in comments), 'selftest_comment_surface_and_context')
    require('SYNTHETIC_COMMENT' not in canonical(result), 'selftest_comment_redaction')
    checked.append('comment_surface_preserved')

    found, result = probe('const fixtureUrl="/fixture-route?token=SYNTHETIC_QUERY_123";')
    queries = [e for e in result['emissions'] if 'query_match' in e]
    require(len(queries) == 1 and queries[0]['query_match']['primary_token_kind'] == 'string', 'selftest_exact_query_span')
    require('SYNTHETIC_QUERY' not in canonical(result) and '/fixture-route' not in canonical(result), 'selftest_query_redaction')
    checked.append('exact_query_span')

    found, result = probe('navigator.sendBeacon("/fixture-beacon",JSON.stringify({kind:document.referrer}));')
    require(any(c['named_api_role'] == 'beacon_send' and c['argument_count'] == 2 for c in result['calls']), 'selftest_beacon_arguments')
    require(result['full_extra_event_count'] == 1 and '/fixture-beacon' not in canonical(result), 'selftest_beacon_trace_redaction')
    checked.append('beacon_destination_payload_metadata')

    found, result = probe('var fixtureImage=new Image();fixtureImage.onload=function(){var w=fixtureImage.naturalWidth;};fixtureImage.src="/fixture-image";')
    member_roles = {m['named_property_role'] for m in result['image_members']}
    require({'load_handler', 'intrinsic_width', 'image_source'} <= member_roles, 'selftest_image_member_roles')
    require('/fixture-image' not in canonical(result) and 'fixtureImage' not in canonical(result), 'selftest_image_redaction')
    checked.append('image_source_handler_dimensions')

    source = 'var password=(' + '+'.join('fixtureTerm' for unused in range(4000)) + ');'
    found, result = probe(source)
    require(any(e['finding']['rule'] == 'secret.v3.expression_scan_limit' for e in result['emissions'])
            and result['truncated_span_count'] > 0, 'selftest_expression_limit_retained')
    checked.append('long_expression_explicit_omission')

    source = ';'.join('password="SYNTHETIC_VALUE_%03d"' % i for i in range(170)) + ';'
    found, result = probe(source, [0, 169])
    require(result['full_v3_event_count'] == 170 and len(result['emissions']) == 2, 'selftest_full_trace_selected_subset')
    checked.append('more_than_old_event_budget')

    finding = {'path':'fixture.js','rule':'secret.v3.call_literal','severity':'block','count':1,
               'line':1,'field_class':'database_password','sink':'pdo','surface':'comment'}
    require(full_safe_finding(finding, 'fixture.js') == finding, 'selftest_complete_finding_schema')
    try:
        full_safe_finding({**finding, 'unexpected_raw': 'SYNTHETIC_SECRET'}, 'fixture.js')
    except ValueError as exc:
        require(str(exc) == 'finding_schema_or_path_not_supported', 'selftest_unknown_field_error')
    else:
        raise ValueError('selftest_unknown_field_accepted')
    checked.append('full_findings_or_fail_closed')
    require(len(checked) == 10, 'selftest_case_count')
    return {'case_count': len(checked), 'case_names': checked, 'all_passed': True,
            'synthetic_only': True, 'source_bytes_used': False, 'project_code_executed': False}
