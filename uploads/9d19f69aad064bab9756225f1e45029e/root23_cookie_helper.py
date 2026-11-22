"""Exact metadata role probes; no I/O, project execution, source export or clearance."""
import bisect
import collections
import json
import re
import sys
import types
import urllib.parse

MAX_TOKENS = 120000
MAX_EVENTS = 128
MAX_EXPR = 512
MAX_RENDERED = 4096
MAX_BINDINGS = 96
MAX_CALLS = 64
MAX_USAGES = 96
ROLE_CALLS = {
    'sendbeacon': 'beacon_send', 'blob': 'blob_construct', 'stringify': 'json_serialize',
    'json_encode': 'json_serialize', 'json_decode': 'json_parse', 'parse': 'named_parse',
    'encodeuricomponent': 'url_component_encode', 'decodeuricomponent': 'url_component_decode',
    'queryselector': 'dom_selector', 'queryselectorall': 'dom_selector_all',
    'getelementbyid': 'dom_id_lookup', 'getattribute': 'dom_attribute_read',
    'setattribute': 'dom_attribute_write', 'addeventlistener': 'event_registration',
    'hash_hmac': 'hmac_call', 'hash_equals': 'constant_time_compare', 'hash': 'hash_call',
    'setcookie': 'cookie_set', 'setrawcookie': 'cookie_set_raw', 'eval': 'dynamic_evaluation',
    'require': 'include_dependency', 'require_once': 'include_dependency',
    'include': 'include_dependency', 'include_once': 'include_dependency',
    'getenv': 'environment_lookup', 'file_get_contents': 'file_read_call',
    'file_exists': 'file_exists_call', 'is_file': 'file_type_call', 'filemtime': 'file_mtime_call',
    'dirname': 'path_parent', 'basename': 'path_basename', 'realpath': 'path_resolve_call',
    'apcu_fetch': 'cache_fetch', 'apcu_store': 'cache_store', 'apcu_delete': 'cache_delete',
    'getitem': 'storage_get_named_method', 'setitem': 'storage_set_named_method',
    'removeitem': 'storage_remove_named_method', 'url': 'url_construct',
    'time': 'time_read', 'date': 'date_format', 'gmdate': 'date_format',
    'str_replace': 'string_replace', 'preg_replace': 'regex_replace',
    'sprintf': 'string_format', 'substr': 'string_slice', 'trim': 'string_trim',
    'htmlspecialchars': 'html_escape', 'urlencode': 'url_encode',
    'rawurlencode': 'url_encode', 'filter_input': 'input_filter',
}
IDENT_ROLES = {
    'document': 'document_name', 'window': 'window_name', 'navigator': 'navigator_name',
    'location': 'location_name', 'cookie': 'cookie_property_name',
    'localStorage': 'local_storage_name', 'sessionStorage': 'session_storage_name',
    'referrer': 'referrer_property_name', 'href': 'href_property_name',
    'pathname': 'pathname_property_name', 'origin': 'origin_property_name',
    'JSON': 'json_name', 'URL': 'url_name', 'Blob': 'blob_name',
    '__DIR__': 'source_directory_constant', '__FILE__': 'source_file_constant',
    '$_COOKIE': 'request_cookie_container', '$_GET': 'request_get_container',
    '$_POST': 'request_post_container', '$_REQUEST': 'request_container',
    '$_SERVER': 'server_container', 'this': 'receiver_this',
}
COOKIE_ATTRS = frozenset(('path', 'domain', 'expires', 'max-age', 'samesite', 'secure', 'httponly', 'partitioned'))


def require(ok, code):
    if not ok:
        raise ValueError(code)


def fixed_role(name):
    return ROLE_CALLS.get(name.lower().lstrip('\\').rsplit('\\', 1)[-1], 'unclassified_named_call')


def literal_roles(value, core, v3):
    result = {'shape': core['value_shape'](value, v3), 'values_output': False}
    if len(value) > 4096:
        result['roles_unavailable_due_to_length'] = True
        return result
    trimmed = value.strip()
    result['known_file_suffix_shape'] = bool(re.search(r'(?i)\.(?:php|json|ini|js|css|sql|txt)$', trimmed))
    result['css_selector_prefix_shape'] = bool(re.fullmatch(r'[.#][A-Za-z_][A-Za-z0-9_-]{0,127}', trimmed))
    result['cookie_name_prefix_shape'] = bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,80}=', trimmed))
    parts = trimmed.split(';')
    first_pair = re.fullmatch(r'([A-Za-z0-9_.-]{1,80})=([^;]*)', parts[0])
    suffix_only = parts[0] == ''
    attributes, valid, deletion = [], bool(suffix_only or first_pair), False
    for part in parts[1:]:
        if not part.strip():
            continue
        name, equals, body = part.strip().partition('=')
        attr = name.strip().lower()
        if attr not in COOKIE_ATTRS or (attr in {'secure','httponly','partitioned'} and equals):
            valid = False
            continue
        if attr not in {'secure','httponly','partitioned'} and not equals:
            valid = False
        attributes.append(attr)
        if attr == 'max-age' and re.fullmatch(r'-?[0-9]{1,12}', body.strip()):
            deletion = deletion or int(body.strip()) <= 0
    if valid and attributes:
        result['cookie_grammar'] = {
            'complete_attribute_suffix': suffix_only,
            'leading_pair_present': first_pair is not None,
            'leading_value_state': ('empty' if first_pair[2] == '' else 'nonempty') if first_pair else None,
            'attribute_classes': sorted(set(attributes)), 'nonpositive_max_age': deletion,
            'cookie_name_and_values_output': False,
        }
        result['cookie_value_predicates'] = cookie_value_predicates(value)
    url_like = bool(re.match(r'^[A-Za-z][A-Za-z0-9+.-]{1,20}:', trimmed) or trimmed.startswith(('/', './', '../')))
    if url_like:
        try:
            parsed = urllib.parse.urlsplit(trimmed)
            query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True, max_num_fields=64)
            classes = collections.Counter()
            for key, val in query:
                category = v3['_classify'](key)
                if category in core['FIELD_CLASSES']:
                    classes[(category, 'nonempty' if val else 'empty')] += 1
            result['url_structure'] = {
                'kind': 'network_path' if trimmed.startswith('//') else
                        'absolute' if parsed.scheme else 'root_relative' if trimmed.startswith('/') else 'relative',
                'scheme_class': parsed.scheme.lower() if parsed.scheme.lower() in {'http','https'} else
                                'other_scheme' if parsed.scheme else 'none',
                'authority_present': bool(parsed.netloc), 'userinfo_present': '@' in parsed.netloc,
                'query_pairs': len(query), 'fragment_present': bool(parsed.fragment),
                'credential_query_classes': [{'field_class': k, 'value_state': state, 'count': count}
                                              for (k, state), count in sorted(classes.items())],
                'endpoint_and_query_values_output': False,
            }
        except (ValueError, UnicodeError):
            result['url_structure'] = {'parse_complete': False}
    return result


def trace_frozen_v3(path, raw, v3):
    """Observe unchanged add calls, then require byte-for-byte equivalent finding data."""
    scanner = v3['scan_secrets_v3']
    codes = {}
    pending = [scanner.__code__]
    while pending:
        code = pending.pop()
        codes.setdefault(code.co_name, []).append(code)
        pending.extend(item for item in code.co_consts if isinstance(item, types.CodeType))
    require(len(codes.get('add', [])) == 1 and len(codes.get('candidates', [])) == 1
            and len(codes.get('scan_segment', [])) == 1, 'frozen_trace_code_shape_changed')
    add_code, candidate_code, segment_code = codes['add'][0], codes['candidates'][0], codes['scan_segment'][0]
    require(sys.gettrace() is None, 'existing_trace_hook_preserved')
    events = []

    def tracer(frame, event, unused_arg):
        if event != 'call' or frame.f_code is not add_code:
            return None
        local = frame.f_locals
        rule, offset, metadata = local['rule'], local['offset'], local['metadata']
        line = bisect.bisect_right(local['line_starts'], offset)
        identity = (rule, line, offset, metadata.get('field_class'), metadata.get('argument'))
        if identity in local['seen'] or len(local['findings']) >= v3['MAX_FINDINGS']:
            return None
        require(len(events) < MAX_EVENTS and type(offset) is int and offset >= 0, 'trace_event_limit_or_position')
        expected = {'path': local['path'], 'rule': 'secret.v3.' + rule, 'severity': local['severity'],
                    'count': 1, 'line': line, **metadata}
        event_record = {'expected_finding': expected, 'char_offset': offset, 'ancestry': [], 'origin': None}
        parent, depth = frame.f_back, 0
        while parent is not None and depth < 20:
            state = parent.f_locals
            if parent.f_code is candidate_code:
                left, right, tokens = state['start'], state['end'], state['tokens']
                base = state.get('base', 0)
                if 0 <= left < right <= len(tokens):
                    event_record['ancestry'].append({
                        'start_char': base + tokens[left].start, 'end_char': base + tokens[right - 1].end,
                        'start_token': left, 'end_token': right,
                        'rule': state['rule'], 'field_class': state['field_class'],
                        'argument': state.get('argument'),
                        'named_api_role': fixed_role(state.get('sink') or ''),
                        'resolved_names_private': tuple(state.get('resolved', ())),
                        'source_surface': 'code' if state.get('comments_allowed', True) else 'comment',
                    })
            if parent.f_code is segment_code and event_record['origin'] is None:
                tokens, index = state.get('tokens', ()), state.get('i')
                if type(index) is int and 0 <= index < len(tokens):
                    event_record['origin'] = {'char_offset': state.get('base', 0) + tokens[index].start,
                                              'token_index_in_segment': index}
            if parent.f_code is scanner.__code__:
                parent = None
                break
            parent, depth = parent.f_back, depth + 1
        require(parent is None, 'trace_ancestry_depth_limit')
        events.append(event_record)
        return None

    try:
        sys.settrace(tracer)
        found = scanner(path, raw)
    finally:
        sys.settrace(None)
    require([entry['expected_finding'] for entry in events] == found, 'trace_emission_alignment_failed')
    require(scanner(path, raw) == found, 'trace_changed_frozen_findings')
    return found, events


class View:
    def __init__(self, text, suffix, core, v3):
        self.text, self.core, self.v3 = text, core, v3
        self.tokens, self.comments, self.errors = v3['_lex'](text, js=suffix == '.js', sql=False)
        require(len(self.tokens) <= MAX_TOKENS, 'role_probe_token_limit')
        self.pairs = v3['_pairs'](self.tokens)
        self.starts = [0] + [m.end() for m in re.finditer('\n', text)]
        self.token_starts = [t.start for t in self.tokens]
        self.ids, self.rendered, self.truncated = {}, 0, False
        for t in self.tokens:
            if t.kind == 'identifier':
                self.ident(t.value)
        self.functions, self.function_model_unresolved = [], 0
        for i, t in enumerate(self.tokens):
            if t.kind != 'identifier' or t.value.lower() != 'function':
                continue
            opening = next((j for j in range(i + 1, min(len(self.tokens), i + 5))
                            if self.tokens[j].value == '('), None)
            closing = self.pairs.get(opening)
            if closing is None:
                self.function_model_unresolved += 1
                continue
            body = closing + 1
            while body < min(len(self.tokens), closing + 24) and self.tokens[body].value not in {'{',';'}:
                if self.tokens[body].value == '(' and body in self.pairs:
                    body = self.pairs[body] + 1
                else:
                    body += 1
            if body >= len(self.tokens) or self.tokens[body].value != '{' or body not in self.pairs:
                self.function_model_unresolved += 1
                continue
            self.functions.append({'scope_id': len(self.functions) + 1, 'token_start': i,
                                   'token_end': self.pairs[body] + 1,
                                   'parameter_identifier_ids': sorted({self.ident(self.tokens[j].value)
                                       for j in range(opening + 1, closing)
                                       if self.tokens[j].kind == 'identifier'})})
        self.arrow_tokens = sum(t.value == '=>' for t in self.tokens) if suffix == '.js' else 0
        self.assignments, self.calls = [], []
        for i, t in enumerate(self.tokens):
            if t.value == '=' and i and self.tokens[i - 1].kind == 'identifier':
                end = self.expression_end(i + 1)
                self.assignments.append({'identifier_private': self.tokens[i - 1].value,
                    'operator_index': i, 'left': i + 1, 'right': end, 'scope': self.scope(i),
                    'member_lhs': i >= 2 and self.tokens[i - 2].value in {'.','->','::'}})
            if (t.kind == 'identifier' and i + 1 < len(self.tokens)
                    and self.tokens[i + 1].value == '(' and i + 1 in self.pairs):
                self.calls.append({'index': i, 'end': self.pairs[i + 1] + 1,
                    'args': v3['_arguments'](self.tokens, i + 1, self.pairs),
                    'role': fixed_role(t.value), 'identifier_private': t.value,
                    'scope': self.scope(i)})
            elif t.kind == 'identifier' and t.value.lower() in {'require','require_once','include','include_once'}:
                self.calls.append({'index': i, 'end': self.expression_end(i + 1),
                    'args': [(i + 1, self.expression_end(i + 1))],
                    'role': 'include_dependency', 'identifier_private': t.value, 'scope': self.scope(i)})

    def ident(self, value):
        if value not in self.ids:
            self.ids[value] = len(self.ids) + 1
        return self.ids[value]

    def position(self, offset):
        line = bisect.bisect_right(self.starts, offset)
        return {'char_offset': offset, 'line': line, 'column': offset - self.starts[line - 1] + 1}

    def scope(self, index):
        matches = [s for s in self.functions if s['token_start'] <= index < s['token_end']]
        return min(matches, key=lambda s: s['token_end'] - s['token_start'])['scope_id'] if matches else 0

    def expression_end(self, start):
        index, visited = start, 0
        while index < len(self.tokens):
            if self.tokens[index].value in {',',';',')',']','}'}:
                break
            if self.tokens[index].value in {'(','[','{'} and index in self.pairs:
                index = self.pairs[index] + 1
            else:
                index += 1
            visited += 1
            if visited >= MAX_EXPR:
                self.truncated = True
                break
        return index

    def index_at(self, offset):
        i = bisect.bisect_right(self.token_starts, offset) - 1
        return i if i >= 0 and self.tokens[i].start <= offset < self.tokens[i].end else None

    def interval(self, left, right):
        require(0 <= left <= right <= len(self.tokens), 'role_probe_interval')
        budget = max(0, min(MAX_EXPR, MAX_RENDERED - self.rendered))
        end = min(right, left + budget)
        self.rendered += end - left
        self.truncated = self.truncated or end != right
        shapes = []
        for i in range(left, end):
            t = self.tokens[i]
            item = {'token_index': i, 'kind': t.kind, **self.position(t.start),
                    'end_char': t.end, 'function_scope': self.scope(i)}
            if t.kind == 'identifier':
                item['identifier_id'] = self.ident(t.value)
                if t.value in self.core['KEYWORDS']:
                    item['keyword'] = t.value
                if t.value in IDENT_ROLES:
                    item['named_role'] = IDENT_ROLES[t.value]
                if fixed_role(t.value) != 'unclassified_named_call':
                    item['named_api_role'] = fixed_role(t.value)
                category = self.v3['_classify'](t.value)
                if category in self.core['FIELD_CLASSES']:
                    item['sensitive_name_class'] = category
            elif t.kind == 'symbol':
                item['symbol'] = t.value if t.value in self.core['SYMBOLS'] else 'other_symbol'
            elif t.kind == 'string':
                if len(t.value) <= 16384:
                    item['literal_metadata'] = literal_roles(self.v3['_unquote'](t), self.core, self.v3)
                else:
                    item['literal_metadata'] = {'source_chars': len(t.value), 'not_decoded_due_to_limit': True}
            shapes.append(item)
        return {'token_start': left, 'token_end': right, 'token_count': right - left,
                'truncated': end != right, 'tokens': shapes}

    def call_record(self, call):
        i = call['index']
        receiver = 'unqualified_name'
        if i >= 2 and self.tokens[i - 1].value in {'.','->','::'}:
            receiver = IDENT_ROLES.get(self.tokens[i - 2].value, 'other_receiver_name_or_expression')
        return {'token_index': i, **self.position(self.tokens[i].start), 'function_scope': call['scope'],
                'callee_identifier_id': self.ident(call['identifier_private']), 'named_api_role': call['role'],
                'receiver_class': receiver, 'runtime_binding_proven': False,
                'arguments': [self.interval(a, b) for a, b in call['args'][:12]],
                'argument_count': len(call['args']), 'arguments_truncated': len(call['args']) > 12,
                'dependency_opened_or_call_executed': False}


def analyze(path, raw, findings, core, v3):
    text = v3['_decode'](raw)
    require(text is not None and path.endswith(('.js','.php')), 'role_probe_text_type')
    view = View(text, '.js' if path.endswith('.js') else '.php', core, v3)
    frozen, traced = trace_frozen_v3(path, raw, v3)
    expected = [f for f in findings if f['rule'].startswith('secret.v3.')]
    require(collections.Counter(json.dumps(x, sort_keys=True, ensure_ascii=False) for x in frozen)
            == collections.Counter(json.dumps(x, sort_keys=True, ensure_ascii=False) for x in expected),
            'role_probe_frozen_finding_set_changed')
    focus, events, relevant = [], [], set()
    utf8_exact = text.encode('utf-8') == raw
    for ordinal, event in enumerate(traced):
        f = event['expected_finding']
        item = {'v3_finding_index': ordinal, 'finding': core['safe_finding'](f, path),
                **view.position(event['char_offset']), 'offset_unit': 'decoded_unicode_codepoint',
                'raw_utf8_byte_offset': len(text[:event['char_offset']].encode('utf-8')) if utf8_exact else None,
                'raw_utf8_offset_mapping_exact': utf8_exact, 'candidate_ancestry': []}
        for chain in event['ancestry']:
            entry = {k: v for k, v in chain.items() if k not in {'resolved_names_private','field_class','rule'}}
            entry['field_class'] = chain['field_class'] if chain['field_class'] in core['FIELD_CLASSES'] else 'other_class'
            entry['rule'] = chain['rule'] if re.fullmatch(r'[a-z_]{1,100}', chain['rule']) else 'other_rule'
            entry['resolved_identifier_ids'] = [view.ident(name) for name in chain['resolved_names_private']]
            relevant.update(chain['resolved_names_private'])
            a, b = view.index_at(chain['start_char']), view.index_at(chain['end_char'] - 1)
            if chain['source_surface'] == 'code' and a is not None and b is not None:
                focus.append((a, b + 1))
                entry['expression'] = view.interval(a, b + 1)
            else:
                entry['expression_unavailable_in_primary_code_lexer'] = True
            item['candidate_ancestry'].append(entry)
        if event['origin'] is not None:
            offset = event['origin']['char_offset']
            i = view.index_at(offset)
            item['scan_loop_origin'] = {**view.position(offset), 'primary_token_index': i,
                                       'function_scope': view.scope(i) if i is not None else None}
            if i is not None:
                focus.append((max(0, i - 4), min(len(view.tokens), i + 5)))
                item['scan_loop_context'] = view.interval(max(0, i - 4), min(len(view.tokens), i + 5))
        anchor = view.index_at(event['char_offset'])
        item['anchor_token_index'] = anchor
        item['anchor_function_scope'] = view.scope(anchor) if anchor is not None else None
        if anchor is not None and not event['ancestry']:
            focus.append((max(0, anchor - 4), min(len(view.tokens), anchor + 5)))
        events.append(item)
    telemetry_lines = {f.get('line') for f in findings if f['rule'] in
                       {'telemetry.client_send_beacon','telemetry.extra_member_send_beacon'}}
    beacon_calls = [c for c in view.calls if c['role'] == 'beacon_send'
                    and view.position(view.tokens[c['index']].start)['line'] in telemetry_lines]
    for call in beacon_calls:
        focus.append((call['index'], call['end']))
    for a, b in focus:
        relevant.update(t.value for t in view.tokens[a:min(b, a + MAX_EXPR)]
                        if t.kind == 'identifier' and t.value not in core['KEYWORDS'])
    chosen = []
    for unused_depth in range(3):
        more = [a for a in view.assignments if a['identifier_private'] in relevant and a not in chosen]
        if not more:
            break
        remaining = MAX_BINDINGS - len(chosen)
        chosen.extend(more[:remaining])
        if len(more) > remaining:
            view.truncated = True
            break
        for a in more:
            relevant.update(t.value for t in view.tokens[a['left']:min(a['right'], a['left'] + MAX_EXPR)]
                            if t.kind == 'identifier' and t.value not in core['KEYWORDS'])
    bindings = []
    for a in chosen:
        focus.append((a['left'], a['right']))
        bindings.append({'identifier_id': view.ident(a['identifier_private']),
                         'assignment_token': a['operator_index'], 'function_scope': a['scope'],
                         'member_lhs': a['member_lhs'], 'candidate_not_control_flow_resolution': True,
                         'right_expression': view.interval(a['left'], a['right'])})
    calls = [c for c in view.calls if c in beacon_calls or any(a <= c['index'] < b or c['index'] <= a < c['end']
                                                             for a, b in focus)]
    usages, usage_count = [], 0
    for i, t in enumerate(view.tokens):
        if t.kind == 'identifier' and t.value in relevant:
            usage_count += 1
            if len(usages) < MAX_USAGES:
                usages.append({'token_index': i, **view.position(t.start),
                               'identifier_id': view.ident(t.value), 'function_scope': view.scope(i)})
    call_records = [view.call_record(c) for c in calls[:MAX_CALLS]]
    used_scopes = {0}
    for event in events:
        used_scopes.add(event.get('anchor_function_scope'))
        if event.get('scan_loop_origin'):
            used_scopes.add(event['scan_loop_origin']['function_scope'])
    used_scopes.update(x['function_scope'] for x in bindings)
    used_scopes.update(x['function_scope'] for x in call_records)
    return {'schema': 'online-store-exact-code-role-probe/v1',
        'frozen_v3_emissions_reproduced_exactly': True, 'v3_event_count': len(events), 'v3_events': events,
        'telemetry_finding_lines': sorted(telemetry_lines), 'matching_beacon_call_count': len(beacon_calls),
        'calls': call_records, 'call_count_before_limit': len(calls), 'calls_truncated': len(calls) > MAX_CALLS,
        'binding_candidates': bindings, 'binding_search_depth_limit': 3, 'binding_scope_is_not_flow_proof': True,
        'identifier_usages': usages, 'identifier_usage_count': usage_count, 'usages_truncated': usage_count > MAX_USAGES,
        'function_scopes': [s for s in view.functions if s['scope_id'] in used_scopes],
        'function_model_unresolved_count': view.function_model_unresolved,
        'arrow_function_model_unavailable_count': view.arrow_tokens,
        'scope_model_limitations': ['Function keyword scopes only; block, class-method and arrow binding are not proven.',
                                    'Named API roles describe syntax; runtime binding and control flow are not executed.'],
        'lexer_errors': [{'rule': k, **view.position(p)} for k, p in view.errors],
        'token_count': len(view.tokens), 'rendered_tokens': view.rendered, 'metadata_truncated': view.truncated,
        'project_code_executed': False, 'referenced_dependencies_opened': False, 'network_operations': 0,
        'source_text_exported': False, 'literal_values_exported': False, 'literal_value_hashes_exported': False,
        'raw_application_identifiers_exported': False, 'all_original_holds_retained': True,
        'review_required': True, 'transfer_allowed': False, 'automatic_allowance_created': False}


def base_role_self_test(core, v3):
    checked = 0
    value = literal_roles('; Path=/; SameSite=Lax; Secure', core, v3)
    require(value['cookie_grammar']['complete_attribute_suffix'], 'selftest_cookie_suffix')
    checked += 1
    value = literal_roles('fixture_cookie=; Max-Age=0; Path=/', core, v3)
    require(value['cookie_grammar']['leading_value_state'] == 'empty'
            and value['cookie_grammar']['nonpositive_max_age'], 'selftest_cookie_deletion_shape')
    checked += 1
    value = literal_roles('/local-fixture?token=SYNTHETIC_QUERY_MARKER', core, v3)
    require(value['url_structure']['kind'] == 'root_relative'
            and value['url_structure']['credential_query_classes'][0]['value_state'] == 'nonempty',
            'selftest_url_structure')
    require('SYNTHETIC_QUERY_MARKER' not in json.dumps(value), 'selftest_value_redaction')
    checked += 1
    source = b'var token = "SYNTHETIC_LITERAL_MARKER_ABC";'
    found = v3['scan_secrets_v3']('probe.js', source)
    result = analyze('probe.js', source, found, core, v3)
    require(result['v3_event_count'] >= 1 and any(e['candidate_ancestry'] for e in result['v3_events']),
            'selftest_trace_ancestry')
    require('SYNTHETIC_LITERAL_MARKER_ABC' not in json.dumps(result), 'selftest_trace_value_redaction')
    checked += 1
    source = b'function a(){var x=".fixture";} function b(){document.cookie=x;}'
    result = analyze('probe.js', source, v3['scan_secrets_v3']('probe.js', source), core, v3)
    require(len(result['function_scopes']) == 2 and any(
        e.get('scan_loop_origin') and e['anchor_function_scope'] != e['scan_loop_origin']['function_scope']
        for e in result['v3_events']), 'selftest_cross_function_binding_observable')
    checked += 1
    source = b'navigator.sendBeacon("/fixture", JSON.stringify({kind: document.referrer}));'
    finding = {'path':'probe.js','rule':'telemetry.client_send_beacon','severity':'review','count':1,'line':1}
    result = analyze('probe.js', source, v3['scan_secrets_v3']('probe.js', source) + [finding], core, v3)
    require(result['matching_beacon_call_count'] == 1 and any(c['named_api_role'] == 'beacon_send'
            and len(c['arguments']) == 2 for c in result['calls']), 'selftest_beacon_arguments')
    require('/fixture' not in json.dumps(result), 'selftest_endpoint_redaction')
    checked += 1
    require(checked == 6, 'selftest_case_count')
    return {'case_count': checked, 'all_passed': True, 'synthetic_only': True,
            'source_bytes_used': False, 'project_code_executed': False}


def cookie_value_predicates(value):
    """Return fixed roles only; never a cookie name, value, or value digest."""
    require(isinstance(value, str) and len(value) <= 4096, 'cookie_predicate_input_limit')
    parts = value.split(';')
    pair = re.fullmatch(r'[A-Za-z0-9_.-]{1,80}=([^;]*)', parts[0])
    category = 'not_a_leading_pair'
    value_length = None
    if pair:
        body = pair[1]
        value_length = len(body)
        folded = body.casefold()
        if re.fullmatch(r'[0-9]', body):
            category = 'single_decimal_digit'
        elif folded in {'true', 'false', 'yes', 'no', 'on', 'off', 'enabled', 'disabled'}:
            category = 'fixed_boolean_word'
        elif folded in {'auto', 'system', 'light', 'dark', 'normal', 'default', 'compact', 'comfortable',
                        'contrast', 'high-contrast', 'ru', 'en', 'de', 'fr', 'es'}:
            category = 'fixed_preference_word'
        elif folded in {'all', 'min'}:
            category = 'fixed_cookie_consent_choice'
        elif folded in {'rub', 'usd', 'eur', 'gbp', 'cny', 'jpy', 'kzt', 'byn', 'uah',
                        'amd', 'gel', 'aud', 'cad', 'chf', 'krw', 'try', 'inr'}:
            category = 'fixed_currency_code'
        elif not body:
            category = 'empty'
        else:
            category = 'unclassified'
    attribute_roles = []
    valid_attributes = True
    seen = set()
    for part in parts[1:]:
        if not part.strip():
            continue
        name, equals, body = part.strip().partition('=')
        name = name.strip().casefold()
        duplicate = name in seen
        seen.add(name)
        role = name if name in {'max-age', 'path', 'samesite', 'secure'} else 'other'
        valid = False
        if name == 'max-age':
            valid = bool(equals and re.fullmatch(r'-?[0-9]{1,12}', body.strip()))
        elif name == 'path':
            path = body.strip()
            valid = bool(equals and len(path) <= 128
                         and re.fullmatch(r'/(?:[A-Za-z0-9_-]+/?)*', path))
        elif name == 'samesite':
            valid = bool(equals and body.strip().casefold() in {'lax', 'strict', 'none'})
        elif name == 'secure':
            valid = not equals
        valid_attributes = valid_attributes and valid and not duplicate
        attribute_roles.append({'attribute_class': role, 'fixed_value_grammar_valid': valid,
                                'duplicate': duplicate})
    expected_attributes = seen == {'max-age', 'path', 'samesite'}
    supported = bool(pair and category in {'single_decimal_digit', 'fixed_boolean_word', 'fixed_preference_word',
                                                 'fixed_cookie_consent_choice', 'fixed_currency_code'}
                     and valid_attributes and expected_attributes)
    return {'leading_pair_present': pair is not None, 'leading_value_category': category,
            'leading_value_length': value_length, 'attribute_roles': attribute_roles,
            'expected_three_attributes_only': expected_attributes,
            'all_attribute_value_grammars_valid': valid_attributes,
            'low_information_preference_or_flag_predicate': supported,
            'cookie_name_or_value_returned': False, 'value_hash_returned': False,
            'automatic_transfer_allowance': False}


def self_test(core, v3):
    old = base_role_self_test(core, v3)
    require(old['case_count'] == 6 and old['all_passed'], 'cookie_baseline_selftests_failed')
    cases = [
        ('fixture=1; Max-Age=123; Path=/; SameSite=Lax', 'single_decimal_digit', True),
        ('fixture=true; Max-Age=123; Path=/; SameSite=Strict', 'fixed_boolean_word', True),
        ('fixture=dark; Max-Age=123; Path=/; SameSite=Lax', 'fixed_preference_word', True),
        ('fixture=SYNTHETIC_VALUE_MARKER_ABC; Max-Age=123; Path=/; SameSite=Lax', 'unclassified', False),
        ('fixture=dark; Max-Age=123; Path=/SYNTHETIC_PATH_MARKER?query=1; SameSite=Lax', 'fixed_preference_word', False),
        ('; Max-Age=123; Path=/; SameSite=Lax', 'not_a_leading_pair', False),
        ('fixture=RUB; Max-Age=123; Path=/shop; SameSite=Lax', 'fixed_currency_code', True),
        ('fixture=min; Max-Age=123; Path=/shop/; SameSite=Lax', 'fixed_cookie_consent_choice', True),
        ('fixture=dark; Max-Age=123; Path=//SYNTHETIC_HOST; SameSite=Lax', 'fixed_preference_word', False),
        ('fixture=dark; Max-Age=123; Path=/shop?token=SYNTHETIC_QUERY; SameSite=Lax', 'fixed_preference_word', False),
    ]
    for value, category, supported in cases:
        facts = cookie_value_predicates(value)
        require(facts['leading_value_category'] == category
                and facts['low_information_preference_or_flag_predicate'] is supported,
                'cookie_predicate_selftest_failed')
        encoded = json.dumps(facts, ensure_ascii=False)
        require('SYNTHETIC_VALUE_MARKER_ABC' not in encoded
                and 'SYNTHETIC_PATH_MARKER' not in encoded and 'fixture' not in encoded
                and 'SYNTHETIC_HOST' not in encoded and 'SYNTHETIC_QUERY' not in encoded,
                'cookie_predicate_selftest_value_leak')
    return {'case_count': 16, 'all_passed': True, 'synthetic_only': True,
            'source_bytes_used': False, 'project_code_executed': False}
