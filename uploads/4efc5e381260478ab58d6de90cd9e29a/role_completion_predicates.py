"""Additional passive roles for exact existing JS/HTML metadata anchors.

No source execution, scanners, imports from project, network, file I/O or export
approval. Literal and identifier text stays private; only fixed categories,
counts, offsets and the previously reviewed redacted token format are returned.
"""
import collections
from html.parser import HTMLParser
import re
import urllib.parse

FIXED_NAMES = {
    'key': 'fixed_key_name', 'old': 'previous_value_name', 'new': 'next_value_name',
    'before': 'previous_value', 'after': 'next_value', 'id': 'record_identifier',
    'by': 'actor_label', 'actor': 'actor_label', 'user': 'actor_label',
    'at': 'timestamp', 'ts': 'timestamp', 'time': 'timestamp', 'date': 'timestamp',
    'pass': 'successful_count_candidate', 'passed': 'successful_count_candidate',
    'success': 'successful_count_candidate', 'ok': 'successful_count_candidate',
    'warn': 'warning_count_candidate', 'warning': 'warning_count_candidate',
    'review': 'review_count_candidate', 'hold': 'review_count_candidate',
    'block': 'blocked_count_candidate', 'blocked': 'blocked_count_candidate',
    'reject': 'rejected_count_candidate', 'rejected': 'rejected_count_candidate',
    'fail': 'failed_count_candidate', 'failed': 'failed_count_candidate',
    'total': 'total_count_candidate', 'count': 'count_candidate',
    'json': 'response_json_member', 'text': 'text_member', 'status': 'status_member',
    'value': 'value_member', 'label': 'display_label', 'title': 'display_title',
    'name': 'name_member', 'type': 'type_member', 'placeholder': 'input_placeholder',
    'min': 'minimum_bound', 'max': 'maximum_bound', 'step': 'numeric_step',
    'length': 'sequence_length', 'checked': 'input_checked', 'disabled': 'input_disabled',
    'innerHTML': 'dom_inner_html', 'textContent': 'dom_text_content',
    'classList': 'dom_class_list', 'dataset': 'dom_dataset',
    'Response': 'response_constructor', 'URL': 'url_constructor', 'Promise': 'promise',
    'resolve': 'promise_resolve_named_method',
}
FIXTURE_WORDS = frozenset(('demo mock test testing sample example placeholder not real dummy '
    'key token secret password pin api client app public private access refresh sign signature '
    'webhook hmac bot shop widget sandbox mango delivery payment paysys vk telegram cdek sdek '
    'boxberry yookassa robokassa tbank tinkoff ya pay sbp masked redacted hidden').split())
FIXTURE_MARKERS = frozenset(('demo', 'mock', 'test', 'testing', 'sample', 'example', 'placeholder', 'dummy'))
FRAGMENT_TAGS = frozenset('input label select option textarea button div span p a form table tr td th img'.split())
MAX_WRAPPER_TOKENS = 256
MAX_MEMBERS = 32
MAX_SCOPES = 5


def require(value, code):
    if not value:
        raise ValueError(code)


def fixture_shape(value):
    if len(value) > 4096:
        return {'available': False, 'reason': 'literal_bound'}
    words = re.findall('[A-Za-z]+|[0-9]+', value)
    lower = [w.lower() for w in words]
    letters = [w for w in lower if w.isalpha()]
    numbers = [w for w in lower if w.isdigit()]
    digit_roles = []
    for word in numbers:
        if len(set(word)) == 1:
            digit_roles.append('one_repeated_digit')
        elif word in ('123', '1234', '12345', '123456', '1234567', '12345678', '123456789', '1234567890', '0123456789'):
            digit_roles.append('fixed_ascending_sequence')
        else:
            digit_roles.append('other_digits')
    recognized = [w for w in letters if w in FIXTURE_WORDS]
    markers = sorted(set(letters) & FIXTURE_MARKERS)
    allowed_punctuation = all(c.isascii() and (c.isalnum() or c in '_- .:*') for c in value)
    return {'available': True, 'word_count': len(words), 'alphabetic_word_count': len(letters),
        'recognized_public_fixture_word_count': len(recognized), 'unknown_word_count': len(letters) - len(recognized),
        'fixture_marker_classes': markers, 'digit_component_classes': digit_roles,
        'all_nonmarker_components_are_fixed_public_fixture_words_or_simple_digits':
            bool(markers) and len(recognized) == len(letters) and
            'other_digits' not in digit_roles and allowed_punctuation,
        'all_mask_characters': bool(value) and all(c in '*xX•●▪·' for c in value),
        'mask_character_count': sum(c in '*xX•●▪·' for c in value),
        'fixture_shape_alone_is_not_clearance': True, 'values_output': False}


def string_roles(value, v3):
    result = {'fixture_shape': fixture_shape(value),
        'dot_separated_identifier_path': bool(re.fullmatch('[A-Za-z_][A-Za-z0-9_]*(?:[.][A-Za-z_][A-Za-z0-9_]*)+', value)),
        'snake_identifier': bool(re.fullmatch('[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+', value)),
        'identifier_component_count': len(re.findall('[A-Za-z0-9]+', value)),
        'credential_query_value_categories': [], 'values_output': False}
    try:
        url = urllib.parse.urlsplit(value)
        pairs = urllib.parse.parse_qsl(url.query, keep_blank_values=True, max_num_fields=64)
        for name, body in pairs:
            field = v3['_classify'](name)
            if field:
                result['credential_query_value_categories'].append({'field_class': field,
                    'value_chars': len(body), 'fixture_shape': fixture_shape(body), 'value_output': False})
    except (ValueError, UnicodeError):
        result['query_parse_incomplete'] = True
    if '<' in value and '>' in value and len(value) <= 16384:
        class Fragment(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.tags = collections.Counter()
                self.inputs, self.secret_values, self.dynamic, self.duplicates = 0, 0, False, 0
            def handle_starttag(self, tag, attrs):
                self.tags[tag if tag in FRAGMENT_TAGS else 'other_tag'] += 1
                pairs = list(attrs)
                attrs = dict(pairs)
                self.duplicates += len(pairs) - len(attrs)
                if tag in ('input', 'textarea', 'select'):
                    self.inputs += 1
                    sensitive = any((n == 'type' and (v or '').casefold() == 'password') or
                                    (n in ('name', 'id') and v3['_classify'](v or '')) for n, v in pairs)
                    if sensitive and any(n == 'value' and v not in (None, '') for n, v in pairs):
                        self.secret_values += 1
                self.dynamic |= any('${' in (v or '') or '{{' in (v or '') for _, v in pairs)
            def handle_startendtag(self, tag, attrs):
                self.handle_starttag(tag, attrs)
        parser = Fragment()
        parser.feed(value)
        parser.close()
        result['html_fragment'] = {'tag_counts': dict(parser.tags), 'input_count': parser.inputs,
            'credential_named_input_nonempty_value_count': parser.secret_values,
            'duplicate_attribute_count': parser.duplicates,
            'dynamic_template_marker_in_attributes': parser.dynamic,
            'non_attribute_control_values_not_inspected': True,
            'complete_template_or_runtime_binding_proven': False, 'fragment_values_output': False}
    return result


def fixed_name_role(view, i):
    current = view.tokens[i]
    if current.kind != 'identifier':
        return None
    if current.value == 'new' and (i + 1 >= len(view.tokens) or view.tokens[i + 1].value != ':'):
        return 'fixed_new_spelling'
    return FIXED_NAMES.get(current.value)


def token(view, i):
    out = view.token(i)
    role = fixed_name_role(view, i)
    if role is not None:
        out['additional_fixed_name_role'] = role
    return out


def object_members(view, opening, end, anchor):
    tokens, pairs = view.tokens, view.pairs
    position, rows, complete = opening + 1, [], True
    while position < end - 1:
        if len(rows) >= MAX_MEMBERS:
            complete = False
            break
        name = tokens[position]
        if name.kind not in ('identifier', 'string') or position + 1 >= end or tokens[position + 1].value != ':':
            complete = False
            break
        raw_name = name.value if name.kind == 'identifier' else view.v3['_unquote'](name)
        start = position + 2
        stop = start
        while stop < end - 1 and tokens[stop].value != ',':
            if tokens[stop].value in ('{', '[', '(') and stop in pairs:
                stop = pairs[stop] + 1
            else:
                stop += 1
        require(stop >= start and stop <= end - 1, 'role_object_member_extent')
        if stop == start:
            complete = False
            break
        item = {'name_token_index': position, 'fixed_name_role': FIXED_NAMES.get(raw_name),
            'sensitive_name_class': view.v3['_classify'](raw_name),
            'value_token_start': start, 'value_token_end': stop,
            'value_token_count': stop - start, 'contains_anchor': start <= anchor < stop,
            'single_value_kind': tokens[start].kind if stop - start == 1 else None}
        if stop - start == 1 and start <= anchor < stop:
            item['value_metadata'] = token(view, start)
        rows.append(item)
        position = stop + 1 if stop < end - 1 and tokens[stop].value == ',' else stop
    return {'token_start': opening, 'token_end': end, 'members_complete': complete and position >= end - 1,
            'members': rows, 'raw_member_names_output': False}


def extended_argument(view, anchor):
    role = view.argument_role(anchor)
    if role is None:
        return None
    role = dict(role)
    index = role['callee_token_index']
    name = view.tokens[index].value
    role['additional_fixed_callee_role'] = FIXED_NAMES.get(name)
    role['new_constructor_syntax'] = index > 0 and view.tokens[index - 1].value == 'new'
    wrapper = role.get('unique_named_wrapper')
    if wrapper and wrapper['token_end'] - wrapper['token_start'] <= MAX_WRAPPER_TOKENS:
        left, right = wrapper['token_start'], wrapper['token_end']
        role['complete_wrapper_tokens'] = [token(view, i) for i in range(left, right)]
    return role


def analyze_anchor(view, index):
    current = view.tokens[index]
    out = {'anchor': token(view, index), 'direct_argument': extended_argument(view, index),
        'containing_objects': [], 'containing_function_prefixes': [],
        'fixed_name_matches_are_not_runtime_binding_proof': True,
        'all_original_holds_retained': True, 'transfer_allowed': False}
    if current.kind == 'string':
        out['additional_literal_roles'] = string_roles(view.v3['_unquote'](current), view.v3)
    containers = [(left, right + 1) for left, right in view.pairs.items()
                  if left < index < right and view.tokens[left].value == '{']
    for left, right in sorted(containers, key=lambda p: p[1] - p[0])[:3]:
        out['containing_objects'].append(object_members(view, left, right, index))
    functions = [f for f in view.functions if f['start'] <= index < f['end']]
    for f in sorted(functions, key=lambda f: f['end'] - f['start'])[:MAX_SCOPES]:
        left = max(0, f['start'] - 6)
        prefix = view.tokens[left:f['start']]
        fetch_override = len(prefix) >= 4 and [x.value for x in prefix[-4:]] == ['window', '.', 'fetch', '=']
        out['containing_function_prefixes'].append({'function_token_start': f['start'], 'function_token_end': f['end'],
            'assigned_to_window_fetch': fetch_override,
            'prefix_tokens': [token(view, i) for i in range(left, f['start'])],
            'runtime_mock_only_behavior_proven': False})
    left, right = max(0, index - 12), min(len(view.tokens), index + 13)
    out['additional_fixed_roles_near_anchor'] = {
        'token_start': left, 'token_end': right,
        'roles': [{'token_index': i, 'additional_fixed_name_role': fixed_name_role(view, i)}
                  for i in range(left, right) if view.tokens[i].kind == 'identifier' and
                  view.tokens[i].value in FIXED_NAMES],
        'context_token_metadata_already_available_in_prior_exact_or_candidate_evidence': True}
    out['lexical_error_codes'] = sorted({e[0] for e in view.errors})
    return out


def probe(raw, record, v3, existing):
    require(len(raw) <= 1024 * 1024, 'role_source_extent')
    text = raw.decode('utf-8')
    require(text.encode('utf-8') == raw, 'role_utf8_roundtrip')
    require(v3['_decode'](raw) == text, 'role_decode_coordinate_equivalence')
    starts = [0] + [m.end() for m in re.finditer('\n', text)]
    views, results, wrappers = {}, [], {}
    for request in record['requests']:
        left, right = request.get('region_start', 0), request.get('region_end', len(text))
        require(type(left) is int and type(right) is int and 0 <= left < right <= len(text),
                'role_region_bounds')
        if (left, right) not in views:
            views[(left, right)] = existing['LexicalView'](text[left:right], v3)
        view = views[(left, right)]
        if 'char_offset' in request:
            offset = request['char_offset']
        else:
            line, column = request['anchor_line'], request['anchor_column']
            require(1 <= line <= len(starts) and column >= 1, 'role_anchor_line_or_column')
            offset = starts[line - 1] + column - 1
            line_end = starts[line] - 1 if line < len(starts) else len(text)
            require(offset < line_end, 'role_anchor_column_past_line')
        require(type(offset) is int and left <= offset < right, 'role_anchor_offset_bounds')
        index = view.at(offset - left)
        require(index is not None and index == request['expected_token_index'], 'role_anchor_token_mismatch')
        if request.get('expected_token_kind'):
            require(view.tokens[index].kind == request['expected_token_kind'], 'role_anchor_kind_mismatch')
        if 'expected_token_source_chars' in request:
            require(view.tokens[index].end - view.tokens[index].start == request['expected_token_source_chars'],
                    'role_anchor_source_extent')
        if 'expected_literal_chars' in request:
            require(view.tokens[index].kind == 'string' and len(v3['_unquote'](view.tokens[index])) ==
                    request['expected_literal_chars'], 'role_anchor_literal_extent')
        result = analyze_anchor(view, index)
        direct = result.get('direct_argument')
        if direct and 'complete_wrapper_tokens' in direct:
            wrapper = direct['unique_named_wrapper']
            wrapper_key = (left, right, wrapper['token_start'], wrapper['token_end'])
            if wrapper_key in wrappers:
                direct.pop('complete_wrapper_tokens')
                direct['complete_wrapper_metadata_ref_request_index'] = wrappers[wrapper_key]
            else:
                wrappers[wrapper_key] = request['request_index']
        result.update({'request_index': request['request_index'], 'finding_indexes': request['finding_indexes'],
            'char_offset': offset, 'native_region_start': left, 'native_region_end': right,
            'anchor_proven_exact_frozen_emission': request['anchor_proven_exact_frozen_emission'],
            'historical_candidate_mapping_not_unique_proof': not request['anchor_proven_exact_frozen_emission']})
        if not request['anchor_proven_exact_frozen_emission']:
            result['historical_mapping_links'] = request.get('historical_mapping_links', [])
        results.append(result)
    return {'schema': 'online-store-remaining-role-completion/v1', 'repository_path': record['repository_path'],
        'source_sha256': record['sha256'], 'source_size_bytes': len(raw),
        'prior_full_findings_sha256': record['prior_full_findings_sha256'],
        'full_original_finding_count': len(record['prior_findings']), 'requested_anchor_count': len(record['requests']),
        'facts': results, 'source_values_or_individual_value_hashes_output': False,
        'source_scanners_executed': 0, 'project_code_executed': False, 'network_operations': 0,
        'all_original_holds_retained': True, 'transfer_allowed': False}


def self_test(v3, existing):
    count = 0
    def check(value):
        nonlocal count
        require(value, 'role_self_test_failed')
        count += 1
    check(fixture_shape('demo_mango_api_key_1234')['all_nonmarker_components_are_fixed_public_fixture_words_or_simple_digits'])
    check(not fixture_shape('demo_UnknownSecretFragment9')['all_nonmarker_components_are_fixed_public_fixture_words_or_simple_digits'])
    check(not fixture_shape('actual_long_random_password_928374')['all_nonmarker_components_are_fixed_public_fixture_words_or_simple_digits'])
    check(string_roles('/x?token=demo_token', v3)['credential_query_value_categories'][0]['fixture_shape']['fixture_marker_classes'] == ['demo'])
    view = existing['LexicalView']('window.fetch=function(){return mock({pass:12345,warn:2,block:0});};', v3)
    index = next(i for i, t in enumerate(view.tokens) if t.kind == 'number')
    out = analyze_anchor(view, index)
    check(out['containing_objects'][0]['members_complete'])
    check([r['fixed_name_role'] for r in out['containing_objects'][0]['members']] ==
          ['successful_count_candidate', 'warning_count_candidate', 'blocked_count_candidate'])
    check(out['containing_function_prefixes'][0]['assigned_to_window_fetch'])
    view = existing['LexicalView']('const rows=[{key:"settings.video.limit",old:"2",new:"3"}];', v3)
    index = next(i for i, t in enumerate(view.tokens) if t.kind == 'string')
    out = analyze_anchor(view, index)
    check(out['additional_literal_roles']['dot_separated_identifier_path'])
    check([r['fixed_name_role'] for r in out['containing_objects'][0]['members']] ==
          ['fixed_key_name', 'previous_value_name', 'next_value_name'])
    import json
    dumped = json.dumps(out, ensure_ascii=False)
    check('settings.video.limit' not in dumped and 'UnknownSecretFragment' not in dumped)
    fragment = string_roles('<input type="password" name="password" value="">', v3)
    check(fragment['html_fragment']['credential_named_input_nonempty_value_count'] == 0)
    fragment = string_roles('<input type="password" value="synthetic-only">', v3)
    check(fragment['html_fragment']['credential_named_input_nonempty_value_count'] == 1)
    fragment = string_roles('<input type="PASSWORD" value="synthetic-only" value="">', v3)
    check(fragment['html_fragment']['credential_named_input_nonempty_value_count'] == 1 and
          fragment['html_fragment']['duplicate_attribute_count'] == 1)
    # Candidate-only anchors stay explicitly separate from exact scanner emissions.
    raw = b'const x="sample";'
    synthetic = {'repository_path': 'synthetic.js', 'sha256': '0' * 64,
        'prior_full_findings_sha256': '0' * 64, 'prior_findings': [{}], 'requests': [{
            'request_index': 1, 'finding_indexes': [0], 'anchor_line': 1, 'anchor_column': 9,
            'expected_token_index': 3, 'expected_token_kind': 'string', 'expected_token_source_chars': 8,
            'expected_literal_chars': 6, 'anchor_proven_exact_frozen_emission': False}]}
    checked = probe(raw, synthetic, v3, existing)
    check(checked['facts'][0]['historical_candidate_mapping_not_unique_proof'] is True and
          checked['facts'][0]['anchor_proven_exact_frozen_emission'] is False)
    view = existing['LexicalView']('new URL("synthetic")', v3)
    check(token(view, 0)['additional_fixed_name_role'] == 'fixed_new_spelling')
    view = existing['LexicalView']('obj.new()', v3)
    check(token(view, 2)['additional_fixed_name_role'] == 'fixed_new_spelling')
    view = existing['LexicalView']('{key:,old:1}', v3)
    check(not object_members(view, 0, len(view.tokens), 7)['members_complete'])
    return {'all_passed': True, 'case_count': count, 'synthetic_only': True, 'source_bytes_used': False}
