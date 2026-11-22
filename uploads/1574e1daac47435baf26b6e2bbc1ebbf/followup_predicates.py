"""Pure, bounded predicates for immutable reviewed JS/HTML positions.

This module neither approves a file nor runs a secret scan again. It reads no
files, executes no project code, resolves no imports and opens no network URL.
Only the caller's pinned byte string and the frozen lexical utility are used.
Literal values, names, value hashes and unrestricted snippets never leave it.
"""
import bisect
import collections
import html
import re
import urllib.parse

MAX_TEXT_BYTES = 1024 * 1024
MAX_TOKENS = 150000
MAX_REFERENCE_ROWS = 80
MAX_SCOPE_CALL_ROWS = 40
MAX_CONTEXT = 10
MIME = {
    'application/json': 'application_json', 'application/json; charset=utf-8': 'application_json_utf8',
    'application/x-www-form-urlencoded': 'form_urlencoded',
    'application/octet-stream': 'octet_stream', 'text/plain': 'text_plain',
    'text/html': 'text_html', 'text/css': 'text_css', 'text/javascript': 'text_javascript',
    'image/jpeg': 'image_jpeg', 'image/png': 'image_png', 'image/webp': 'image_webp',
}
PUBLIC_VALUES = {
    **{s: 'http_method_' + s.lower() for s in ('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS')},
    'same-origin': 'request_same_origin', 'include': 'request_include', 'omit': 'request_omit',
    'cors': 'request_cors', 'no-cors': 'request_no_cors', 'no-cache': 'request_no_cache',
    'no-store': 'request_no_store', 'application/json': 'mime_application_json',
    'Content-Type': 'header_content_type', 'content-type': 'header_content_type',
    'Accept': 'header_accept', 'accept': 'header_accept',
    'Authorization': 'header_authorization', 'authorization': 'header_authorization',
    'Cookie': 'header_cookie', 'cookie': 'header_cookie',
    'Bearer ': 'authorization_bearer_prefix_only', 'Basic ': 'authorization_basic_prefix_only',
    'true': 'boolean_word', 'false': 'boolean_word', 'null': 'null_word',
    'none': 'none_word', 'auto': 'automatic_option', 'dark': 'theme_dark', 'light': 'theme_light',
    'strict-origin-when-cross-origin': 'referrer_policy', 'no-referrer': 'referrer_policy',
    'no-referrer-when-downgrade': 'referrer_policy', 'origin': 'referrer_policy',
    'origin-when-cross-origin': 'referrer_policy', 'unsafe-url': 'referrer_policy',
    'nosniff': 'content_type_options', 'same-site': 'cross_origin_resource_policy',
    'width=device-width,initial-scale=1': 'viewport_width_and_scale',
    'width=device-width, initial-scale=1': 'viewport_width_and_scale',
    'width=device-width, initial-scale=1.0': 'viewport_width_and_scale',
}
API = {
    'fetch': 'fetch', 'sendBeacon': 'beacon', 'XMLHttpRequest': 'xhr_constructor',
    'WebSocket': 'websocket_constructor', 'EventSource': 'eventsource_constructor',
    'Image': 'image_constructor', 'FileReader': 'file_reader_constructor',
    'readAsDataURL': 'file_reader_data_url', 'getItem': 'storage_get',
    'setItem': 'storage_set', 'removeItem': 'storage_remove',
    'querySelector': 'dom_selector', 'querySelectorAll': 'dom_selector_all',
    'getElementById': 'dom_id_lookup', 'getAttribute': 'dom_attribute_get',
    'setAttribute': 'dom_attribute_set', 'createElement': 'dom_create_element',
    'addEventListener': 'event_listener', 'stringify': 'json_stringify', 'parse': 'named_parse',
    'encodeURIComponent': 'uri_encode', 'decodeURIComponent': 'uri_decode',
    'slice': 'sequence_slice', 'join': 'sequence_join', 'push': 'sequence_push',
    'filter': 'sequence_filter', 'map': 'sequence_map', 'forEach': 'sequence_for_each',
    'test': 'pattern_test', 'match': 'pattern_match', 'replace': 'string_replace',
    'getContext': 'canvas_context', 'drawImage': 'canvas_draw_image',
    'toDataURL': 'canvas_data_url', 'Date': 'date_constructor', 'now': 'clock_now',
    'setTimeout': 'timer_once', 'setInterval': 'timer_repeat', 'clearTimeout': 'timer_clear',
    'clearInterval': 'timer_clear', 'Number': 'number_conversion', 'String': 'string_conversion',
    'parseInt': 'integer_parse', 'parseFloat': 'float_parse', 'isNaN': 'number_test',
    'min': 'numeric_min', 'max': 'numeric_max', 'round': 'numeric_round',
    'floor': 'numeric_floor', 'ceil': 'numeric_ceil', 'random': 'math_random',
}
PUBLIC_IDENTIFIERS = {
    'document':'document', 'window':'window', 'navigator':'navigator', 'location':'location',
    'localStorage':'local_storage', 'sessionStorage':'session_storage', 'JSON':'json',
    'Math':'math', 'cookie':'cookie_property', 'src':'source_property',
    'href':'href_property', 'result':'result_property', 'onload':'load_handler',
    'onerror':'error_handler', 'width':'width_property', 'height':'height_property',
    'method':'request_method', 'headers':'request_headers', 'body':'request_body',
    'credentials':'request_credentials_option', 'mode':'request_mode', 'keepalive':'request_keepalive',
    'Content-Type':'header_content_type', 'Accept':'header_accept',
    'Authorization':'header_authorization', 'authorization':'header_authorization',
}
KEYWORDS = frozenset(('function','var','let','const','return','new','if','else','try','catch',
                      'throw','for','while','do','switch','case','break','continue','true','false',
                      'null','undefined','typeof','instanceof','this','async','await','class','of','in'))
STRONG_CLASSES = frozenset(('secret','token','password','cookie','key','authorization',
    'environment_key','hmac_key','database_password','encryption_key','signing_key',
    'private_key','connection','credential'))
SINK_ROLES = frozenset(('fetch','beacon','xhr_constructor','websocket_constructor','eventsource_constructor'))


def require(ok, code):
    if not ok:
        raise ValueError(code)


def url_facts(value, v3):
    if len(value) > 8192:
        return {'available': False, 'reason': 'literal_length_bound'}
    try:
        u = urllib.parse.urlsplit(value)
        pairs = urllib.parse.parse_qsl(u.query, keep_blank_values=True, max_num_fields=128)
        credential_fields = collections.Counter()
        for name, body in pairs:
            category = v3['_classify'](name)
            if category in STRONG_CLASSES or category == 'ambiguous':
                credential_fields[(category, bool(body))] += 1
        return {
            'available': True,
            'reference_kind': ('network_path' if value.startswith('//') else 'absolute' if u.scheme else
                               'root_relative' if value.startswith('/') else 'relative_reference'),
            'scheme_class': u.scheme.lower() if u.scheme.lower() in ('http','https','data','blob') else
                            'other_scheme' if u.scheme else 'none',
            'authority_present': bool(u.netloc), 'userinfo_present': '@' in u.netloc,
            'query_pair_count': len(pairs), 'fragment_present': bool(u.fragment),
            'credential_query_fields': [{'field_class': k, 'nonempty': nonempty, 'count': n}
                                        for (k, nonempty), n in sorted(credential_fields.items())],
            'url_or_query_values_output': False,
        }
    except (ValueError, UnicodeError):
        return {'available': False, 'reason': 'url_parse_incomplete'}


def literal_facts(value, v3):
    require(type(value) is str, 'literal_type')
    mask = set('*xX•●▪·')
    result = {
        'chars': len(value), 'empty': value == '',
        'fixed_public_literal_role': PUBLIC_VALUES.get(value),
        'standard_mime_role': MIME.get(value.lower()),
        'all_mask_characters': bool(value) and set(value) <= mask,
        'mask_character_count': sum(c in '*•●▪·' for c in value),
        'all_decimal_digits': bool(re.fullmatch(r'[0-9]+', value)),
        'all_one_repeated_digit': bool(value) and value.isascii() and value.isdecimal() and len(set(value)) == 1,
        'fixed_ascending_digit_sequence': bool(value) and len(value) <= 64 and
            any(value == (seed * 7)[:len(value)] for seed in ('0123456789','1234567890')),
        'identifier_key_grammar': bool(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.:-]{0,95}', value)),
        'css_single_selector_grammar': bool(re.fullmatch(r'[.#][A-Za-z_][A-Za-z0-9_-]{0,127}', value)),
        'css_identifier_list_grammar': bool(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]*(?:\s+[A-Za-z_][A-Za-z0-9_-]*)*', value)),
        'recognized_frozen_placeholder': bool(v3['PLACEHOLDER'].fullmatch(value)),
        'explicit_fixture_marker_classes': [x for x in ('demo','mock','example','sample','test')
            if re.search(r'(^|[^A-Za-z])' + x + r'([^A-Za-z]|$)', value, re.I)],
        'fixture_marker_alone_is_not_clearance': True,
        'values_output': False, 'value_hashes_output': False,
    }
    if len(value) <= 8192:
        result['url_structure'] = url_facts(value, v3)
    return result


class LexicalView:
    def __init__(self, text, v3):
        self.text, self.v3 = text, v3
        self.tokens, self.comments, self.errors = v3['_lex'](text, js=True, sql=False)
        require(len(self.tokens) < MAX_TOKENS, 'predicate_token_budget')
        self.pairs = v3['_pairs'](self.tokens)
        self.starts = [t.start for t in self.tokens]
        self.ids = {}
        for token in self.tokens:
            if token.kind == 'identifier' and token.value not in self.ids:
                self.ids[token.value] = len(self.ids) + 1
        self.calls = []
        for i, t in enumerate(self.tokens[:-1]):
            if t.kind == 'identifier' and self.tokens[i + 1].value == '(' and i + 1 in self.pairs:
                self.calls.append({'index': i, 'end': self.pairs[i + 1] + 1,
                                   'args': v3['_arguments'](self.tokens, i + 1, self.pairs),
                                   'name_private': t.value})
        self.functions = []
        for i, t in enumerate(self.tokens):
            if t.value != 'function' or t.kind != 'identifier':
                continue
            opening = next((k for k in range(i + 1, min(i + 5, len(self.tokens)))
                            if self.tokens[k].value == '('), None)
            close = self.pairs.get(opening)
            if close is None or close + 1 >= len(self.tokens) or self.tokens[close + 1].value != '{':
                continue
            end = self.pairs.get(close + 1)
            if end is not None:
                self.functions.append({'start': i, 'end': end + 1,
                    'name_private': self.tokens[i + 1].value if opening == i + 2 else None,
                    'parameters_private': [self.tokens[k].value for k in range(opening + 1, close)
                                           if self.tokens[k].kind == 'identifier']})

    def at(self, offset):
        i = bisect.bisect_right(self.starts, offset) - 1
        return i if i >= 0 and self.tokens[i].start <= offset < self.tokens[i].end else None

    def scope(self, i):
        found = [(n + 1, f) for n, f in enumerate(self.functions) if f['start'] <= i < f['end']]
        return min(found, key=lambda x: x[1]['end'] - x[1]['start'])[0] if found else 0

    def token(self, i):
        t = self.tokens[i]
        result = {'token_index': i, 'char_start': t.start, 'char_end': t.end,
                  'kind': t.kind, 'function_scope': self.scope(i)}
        if t.kind == 'identifier':
            result['identifier_id'] = self.ids[t.value]
            result['fixed_public_role'] = PUBLIC_IDENTIFIERS.get(t.value, API.get(t.value))
            if t.value in KEYWORDS:
                result['keyword'] = t.value
            category = self.v3['_classify'](t.value)
            if category:
                result['sensitive_name_class'] = category
        elif t.kind == 'symbol':
            result['symbol'] = t.value if t.value in set('()[]{};:.,+-*/%<>=!?&|') | {
                '===','!==','=>','==','!=','<=','>=','??','&&','||','->','::'} else 'other_symbol'
        elif t.kind == 'string':
            result['literal_facts'] = literal_facts(self.v3['_unquote'](t), self.v3)
        elif t.kind == 'number':
            result['numeric_shape'] = {'decimal_integer': bool(re.fullmatch('[0-9]+', t.value)),
                                       'zero': bool(re.fullmatch(r'0+(?:\.0+)?', t.value)),
                                       'source_chars': len(t.value), 'value_output': False}
        return result

    def context(self, i, radius=MAX_CONTEXT):
        left, right = max(0, i - radius), min(len(self.tokens), i + radius + 1)
        return {'token_start': left, 'token_end': right,
                'tokens': [self.token(k) for k in range(left, right)]}

    def argument_role(self, i):
        candidates = [(c, n, a, b) for c in self.calls for n, (a, b) in enumerate(c['args']) if a <= i < b]
        if not candidates:
            return None
        c, n, a, b = min(candidates, key=lambda x: x[0]['end'] - x[0]['index'])
        index = c['index']
        receiver = self.tokens[index - 2].value if index >= 2 and self.tokens[index - 1].value == '.' else None
        result = {'callee_token_index': index, 'callee_identifier_id': self.ids[c['name_private']],
                  'fixed_api_role': API.get(c['name_private']),
                  'receiver_public_role': PUBLIC_IDENTIFIERS.get(receiver),
                  'argument_index': n, 'argument_token_count': b - a,
                  'argument_is_this_token_only': b - a == 1,
                  'runtime_binding_or_transitive_flow_proven': False}
        definitions = [f for f in self.functions if f['name_private'] == c['name_private']]
        if len(definitions) == 1 and n < len(definitions[0]['parameters_private']):
            f = definitions[0]
            parameter = f['parameters_private'][n]
            refs = [k for k in range(f['start'], f['end'])
                    if self.tokens[k].kind == 'identifier' and self.tokens[k].value == parameter]
            roles = []
            for k in refs:
                if k >= 4 and self.tokens[k - 1].value == '(' and self.tokens[k - 3].value == '.':
                    method, obj = self.tokens[k - 2].value, self.tokens[k - 4].value
                    if obj in ('localStorage','sessionStorage') and method in ('getItem','setItem','removeItem'):
                        roles.append({'token_index': k, 'role': API[method],
                                      'receiver': PUBLIC_IDENTIFIERS[obj], 'argument_index': 0})
            result['unique_named_wrapper'] = {'token_start': f['start'], 'token_end': f['end'],
                'parameter_index': n, 'parameter_reference_count': len(refs),
                'direct_storage_key_parameter_uses': roles,
                'scope_named_calls': self.calls_summary(f['start'], f['end'])}
        return result

    def calls_summary(self, left, right):
        calls = [c for c in self.calls if left <= c['index'] < right]
        roles = collections.Counter(API.get(c['name_private'], 'unclassified_call') for c in calls)
        return {'count': len(calls), 'fixed_role_counts': dict(sorted(roles.items())),
                'named_network_sink_count': sum(roles[r] for r in SINK_ROLES),
                'all_runtime_sinks_proven': False}

    def binding_uses(self, i):
        if i < 2 or self.tokens[i - 1].value != '=' or self.tokens[i - 2].kind != 'identifier':
            return None
        name = self.tokens[i - 2].value
        member = i >= 3 and self.tokens[i - 3].value == '.'
        refs = [k for k, t in enumerate(self.tokens) if t.kind == 'identifier' and t.value == name]
        rows = [{'token_index': k, 'function_scope': self.scope(k),
                 'argument_role': self.argument_role(k)} for k in refs[:MAX_REFERENCE_ROWS]]
        return {'identifier_id': self.ids[name], 'member_lhs': member,
                'binding_token_index': i - 1, 'binding_scope': self.scope(i),
                'same_spelling_reference_count': len(refs), 'references_truncated': len(refs) > MAX_REFERENCE_ROWS,
                'references': rows, 'shadowing_and_block_scope_proven': False,
                'assignments_to_same_spelling': [k for k in refs if k + 1 < len(self.tokens) and self.tokens[k + 1].value == '='][:80]}

    def native_boundary(self, i):
        t = self.tokens[i]
        if t.value not in ('{','[','(') or i not in self.pairs:
            return {'balanced_container_at_anchor': False}
        end = self.pairs[i] + 1
        kinds = collections.Counter(x.kind for x in self.tokens[i:end])
        literal_roles, sensitive_fields = collections.Counter(), []
        for k in range(i, end):
            token = self.tokens[k]
            if token.kind == 'string':
                facts = literal_facts(self.v3['_unquote'](token), self.v3)
                if facts['empty']:
                    role = 'empty'
                elif facts['all_mask_characters']:
                    role = 'all_mask'
                elif facts['standard_mime_role'] or facts['fixed_public_literal_role']:
                    role = facts['standard_mime_role'] or facts['fixed_public_literal_role']
                else:
                    role = 'frozen_placeholder' if facts['recognized_frozen_placeholder'] else 'unclassified_literal'
                literal_roles[role] += 1
            if k + 2 < end and token.kind in ('identifier','string') and self.tokens[k + 1].value in (':','='):
                name = token.value if token.kind == 'identifier' else self.v3['_unquote'](token)
                category = self.v3['_classify'](name)
                if category in STRONG_CLASSES or category == 'ambiguous':
                    item = {'name_token_index': k, 'field_class': category, 'value_token_index': k + 2,
                            'value_first_token': self.token(k + 2)}
                    sensitive_fields.append(item)
        return {'balanced_container_at_anchor': True, 'container_symbol': t.value,
                'token_start': i, 'token_end': end, 'token_count': end - i,
                'complete_aggregate_counts': True, 'kind_counts': dict(kinds),
                'literal_public_role_counts': dict(literal_roles),
                'sensitive_field_count': len(sensitive_fields),
                'sensitive_fields_truncated': len(sensitive_fields) > 64,
                'sensitive_fields': sensitive_fields[:64],
                'named_calls': self.calls_summary(i, end),
                'credential_absence_or_runtime_flow_proven': False}


def probe(raw, record, v3):
    require(len(raw) <= MAX_TEXT_BYTES, 'predicate_source_size_bound')
    text = raw.decode('utf-8')
    require(text.encode('utf-8') == raw, 'predicate_utf8_roundtrip')
    views, outputs = {}, []
    for request in record['requests']:
        result = {'finding_index': request['finding_index'], 'rule': request['rule'],
                  'line': request['line'], 'char_offset': request['char_offset'],
                  'all_original_holds_retained': True, 'automatic_allowance_created': False}
        mode = request['anchor_mode']
        if mode == 'html_attribute_value':
            region = request['region']
            name = text[region['name_start_char']:region['name_end_char']]
            if region['public_attribute_name'] is not None:
                require(name.lower() == region['public_attribute_name'], 'attribute_name_position_mismatch')
            elif region['attribute_class'] in ('data_attribute','aria_attribute'):
                require(name.lower().startswith('data-' if region['attribute_class']=='data_attribute' else 'aria-'),
                        'attribute_class_position_mismatch')
            else:
                require(region['attribute_class']=='other_attribute' and re.fullmatch(r'[A-Za-z_:][A-Za-z0-9_:.-]*',name),
                        'attribute_other_name_grammar')
            value = html.unescape(text[region['value_start_char']:region['value_end_char']])
            require(len(value) == region['decoded_value_chars'], 'attribute_value_length_mismatch')
            fixed_attribute_roles={
                'width':'dimension_width','height':'dimension_height','x':'svg_x','y':'svg_y',
                'cx':'svg_center_x','cy':'svg_center_y','r':'svg_radius','rx':'svg_radius_x','ry':'svg_radius_y',
                'fill':'svg_fill','stroke':'svg_stroke','viewbox':'svg_viewbox','d':'svg_path_data',
                'xmlns':'xml_namespace','aria-hidden':'accessibility_hidden','aria-label':'accessibility_label',
                'aria-current':'accessibility_current','aria-selected':'accessibility_selected',
                'aria-controls':'accessibility_controls','aria-labelledby':'accessibility_label_reference',
                'data-url':'application_url','data-href':'application_href','data-src':'application_src',
                'data-action':'application_action','data-tab':'application_tab','data-type':'application_type',
                'data-id':'application_identifier','data-key':'application_identifier',
            }
            result.update({'owner_kind': 'html_attribute', 'public_attribute_name': region['public_attribute_name'],
                           'attribute_class':region['attribute_class'],
                           'fixed_attribute_role':fixed_attribute_roles.get(name.lower()),
                           'attribute_sensitive_name_class':v3['_classify'](name),
                           'tag_class': region['tag_class'], 'literal_facts': literal_facts(value, v3),
                           'native_attribute_bounds_verified': True,
                           'scanner_interval_crosses_native_owners': request['scanner_interval_crosses_native_owners']})
        elif mode in ('javascript_token','html_script_token'):
            start, end = request.get('region_start', 0), request.get('region_end', len(text))
            key = (start, end)
            if key not in views:
                views[key] = LexicalView(text[start:end], v3)
            view = views[key]
            index = view.at(request['char_offset'] - start)
            require(index is not None and index == request['expected_token_index'], 'anchor_native_token_mismatch')
            if request.get('expected_token_kind'):
                require(view.tokens[index].kind == request['expected_token_kind'], 'anchor_native_kind_mismatch')
            result.update({'owner_kind': mode, 'native_region_start': start, 'native_region_end': end,
                           'native_token_index': index, 'anchor': view.token(index),
                           'anchor_context': view.context(index), 'direct_argument_role': view.argument_role(index),
                           'direct_binding_uses': view.binding_uses(index),
                           'native_boundary': view.native_boundary(index),
                           'lexical_error_codes': sorted({e[0] for e in view.errors}),
                           'source_or_value_output': False})
        elif mode == 'html_text':
            region = request['region']
            value = html.unescape(text[region['char_start']:region['char_end']])
            result.update({'owner_kind': 'html_text', 'text_region_chars': len(value),
                           'native_text_is_not_js_assignment': True,
                           'contains_markup_delimiters': '<' in value or '>' in value,
                           'scanner_interval_crosses_native_owners': request['scanner_interval_crosses_native_owners']})
        else:
            raise ValueError('unknown_predicate_request_mode')
        outputs.append(result)
    return {'schema':'online-store-targeted-static-predicates/v1',
            'repository_path':record['repository_path'], 'source_sha256':record['sha256'],
            'source_size_bytes':len(raw), 'prior_full_findings_sha256':record['prior_full_findings_sha256'],
            'prior_full_finding_count':len(record['prior_findings']),
            'targeted_finding_count':len(outputs), 'facts':outputs,
            'all_original_findings_preserved':True, 'all_original_holds_retained':True,
            'secret_gates_repeated':False, 'prior_verified_complete_scan_reused_for_identical_hash':True,
            'transfer_allowed':False, 'project_code_executed':False, 'network_operations':0,
            'literal_values_output':False, 'literal_value_hashes_output':False}


def self_test(v3):
    require(literal_facts('application/json',v3)['standard_mime_role']=='application_json', 'selftest_mime')
    require(literal_facts('unlistedSensitiveValue-8f12',v3)['standard_mime_role'] is None, 'selftest_unknown_not_mime')
    require(url_facts('/submit',v3)['reference_kind']=='root_relative', 'selftest_root_relative')
    require(url_facts('/submit?token=synthetic',v3)['credential_query_fields'][0]['nonempty'], 'selftest_query_hold')
    require(url_facts('/submit?api_key=synthetic',v3)['credential_query_fields'][0]['field_class']=='key',
            'selftest_api_key_query_hold')
    require(url_facts('https://user:synthetic@example.invalid/x',v3)['userinfo_present'], 'selftest_userinfo')
    require(literal_facts('********',v3)['all_mask_characters'], 'selftest_mask')
    view=LexicalView('const K="sample_namespace";localStorage.setItem(K,JSON.stringify({a:1}));',v3)
    index=next(i for i,t in enumerate(view.tokens) if t.kind=='string')
    facts=view.binding_uses(index)
    require(facts['same_spelling_reference_count']==2 and not facts['references_truncated'], 'selftest_binding')
    require(facts['references'][1]['argument_role']['receiver_public_role']=='local_storage', 'selftest_storage_role')
    import json
    dumped=json.dumps(view.context(index),ensure_ascii=False)
    require('sample_namespace' not in dumped and 'unlistedSensitiveValue' not in dumped, 'selftest_no_literal_leak')
    object_view=LexicalView('{headers:{"Content-Type":"application/json"}}',v3)
    require(object_view.native_boundary(0)['literal_public_role_counts']==
            {'header_content_type':1,'application_json':1},'selftest_public_role_precedence')
    attribute_source=b'<img width="12">'
    synthetic_record={'repository_path':'synthetic.html','sha256':'0'*64,
        'prior_full_findings_sha256':'0'*64,'prior_findings':[{}],
        'requests':[{'finding_index':0,'rule':'synthetic','line':1,'char_offset':11,
            'anchor_mode':'html_attribute_value','scanner_interval_crosses_native_owners':False,
            'region':{'name_start_char':5,'name_end_char':10,'value_start_char':12,'value_end_char':14,
                'decoded_value_chars':2,'public_attribute_name':None,'attribute_class':'other_attribute','tag_class':'img'}}]}
    require(probe(attribute_source,synthetic_record,v3)['facts'][0]['fixed_attribute_role']=='dimension_width',
            'selftest_html_attribute_boundary')
    return {'all_passed':True,'case_count':12,'synthetic_only':True,'source_bytes_used':False}
