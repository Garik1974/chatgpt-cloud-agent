"""Passive missing-role facts for the exact coins HTML; no scanner calls."""
import re

SOURCE_SHA = '1df1f303ea16c2cf54e109422f4b3531529cce4868a80fbf46daa07a2e20e7e3'
PUBLIC_CALLS = {'URL': 'url_constructor', 'Response': 'response_constructor',
    'createElementNS': 'dom_create_element_namespace', 'createElement': 'dom_create_element',
    'querySelector': 'dom_selector', 'querySelectorAll': 'dom_selector_all',
    'getElementById': 'dom_id_lookup', 'getAttribute': 'dom_attribute_get'}


def require(value, code):
    if not value:
        raise ValueError(code)


def dynamic_member_origin(view, start, end):
    index = view.at(start)
    require(index is not None and view.tokens[index].start == start and index + 2 < len(view.tokens),
            'coins_origin_start')
    t = view.tokens
    require(t[index].kind == 'identifier' and t[index + 1].value == '.' and
            t[index + 2].kind == 'identifier' and t[index + 2].end == end, 'coins_origin_member_grammar')
    scope_id = view.scope(index)
    require(scope_id > 0, 'coins_origin_function_scope')
    scope = view.functions[scope_id - 1]
    name = t[index].value
    refs = [i for i in range(scope['start'], scope['end']) if t[i].kind == 'identifier'
            and t[i].value == name and view.scope(i) == scope_id]
    require(len(refs) <= 128, 'coins_origin_reference_budget')
    assignments = [i for i in refs if i + 1 < len(t) and t[i + 1].value in
                   ('=', '+=', '-=', '*=', '/=', '++', '--') or i > 0 and
                   t[i - 1].value in ('++', '--')]
    declaration = None
    if len(assignments) == 1:
        at = assignments[0]
        if (at > 0 and t[at - 1].value == 'var' and t[at + 1].value == '=' and at + 8 < len(t)
                and t[at + 2].kind == 'identifier' and t[at + 3].value == '.'
                and t[at + 4].value == 'querySelector' and t[at + 5].value == '('
                and t[at + 6].kind == 'string' and t[at + 7].value == ')' and t[at + 8].value == ';'):
            declaration = {'token_start': at - 1, 'token_end': at + 9,
                'direct_query_selector_call': True, 'precedes_origin': at < index,
                'selector_facts': view.token(at + 6)['literal_facts'],
                'tokens': [view.token(i) for i in range(at - 1, at + 9)]}
    property_writes = [i for i in refs if i + 3 < len(t) and t[i + 1].value == '.'
        and t[i + 2].value == t[index + 2].value and t[i + 3].value in ('=', '+=', '-=', '*=', '/=')]
    return {'expression_token_start': index, 'expression_token_end': index + 3,
        'expression_contains_string_or_number_literal': False,
        'member_spelling_is_value': t[index + 2].value == 'value', 'function_scope': scope_id,
        'same_innermost_function_reference_count': len(refs), 'receiver_assignments': assignments,
        'receiver_name_is_function_parameter': name in scope['parameters_private'],
        'same_spelling_property_write_count': len(property_writes), 'dom_selector_declaration': declaration,
        'expression_tokens': [view.token(i) for i in range(index, index + 3)],
        'runtime_dom_binding_aliasing_or_credential_absence_proven': False,
        'source_names_and_values_output': False}


def probe(raw, record, v3, existing, roles):
    require(record['sha256'] == SOURCE_SHA and len(raw) == 330598, 'coins_exact_source_scope')
    result = roles['probe'](raw, record, v3, existing)
    text = raw.decode('utf-8')
    views = {}
    for request, fact in zip(record['requests'], result['facts']):
        require(fact['request_index'] == request['request_index'], 'coins_fact_request_relation')
        bounds = (request['region_start'], request['region_end'])
        if bounds not in views:
            views[bounds] = existing['LexicalView'](text[bounds[0]:bounds[1]], v3)
        view = views[bounds]
        i = request['expected_token_index']
        current = view.tokens[i]
        if current.kind == 'string':
            value = v3['_unquote'](current)
            fact['additional_literal_fixed_roles'] = {
                'equals_standard_svg_namespace_literal': value == 'http://www.w3.org/2000/svg',
                'values_output': False}
        direct = fact.get('direct_argument')
        if direct:
            call = view.tokens[direct['callee_token_index']]
            direct['finite_public_call_spelling'] = PUBLIC_CALLS.get(call.value)
        bindings = existing['LexicalView'].binding_uses(view, i)
        if bindings:
            fixed = []
            for ref in bindings['references']:
                call = ref.get('argument_role')
                if call:
                    fixed.append({'token_index': ref['token_index'], 'argument_index': call['argument_index'],
                        'argument_is_this_token_only': call['argument_is_this_token_only'],
                        'receiver_public_role': call.get('receiver_public_role'),
                        'finite_public_call_spelling': PUBLIC_CALLS.get(view.tokens[call['callee_token_index']].value)})
            fact['binding_named_calls'] = {'reference_count': bindings['same_spelling_reference_count'],
                'references_truncated': bindings['references_truncated'], 'calls': fixed,
                'runtime_binding_proven': False}
        fact['anchor_proven_exact_memo2_emission'] = fact.pop('anchor_proven_exact_frozen_emission')
        fact.pop('historical_candidate_mapping_not_unique_proof', None)
        fact['emission_scanner'] = 'separately_named_memo2'
        fact['original_v3_executed_this_job'] = False
    special = record['password_origin_request']
    bounds = (special['region_start'], special['region_end'])
    if bounds not in views:
        views[bounds] = existing['LexicalView'](text[bounds[0]:bounds[1]], v3)
    origin = dynamic_member_origin(views[bounds], special['expression_start'] - bounds[0],
                                   special['expression_end'] - bounds[0])
    require(origin['expression_token_start'] == special['expected_native_token_start']
            and origin['expression_token_end'] == special['expected_native_token_end'], 'coins_origin_exact_tokens')
    result['password_origin_facts'] = {'source_sha256': SOURCE_SHA,
        'finding_indexes': special['finding_indexes'], 'scan_origin_offset': special['scan_origin_offset'],
        'expression_start': special['expression_start'], 'expression_end': special['expression_end'],
        'native_region_start': bounds[0], 'native_region_end': bounds[1], **origin,
        'all_original_findings_preserved': True, 'transfer_allowed': False}
    result['schema'] = 'online-store-coins-html-passive-role-delta/v1'
    result['prior_memo2_full_findings_reused'] = True
    result['original_v3_executed_this_job'] = False
    result['memo2_executed_this_job'] = False
    result['original_scanner_completed_historically_for_exact_source'] = True
    return result


def self_test(v3, existing):
    source = 'function run(){var p=box.querySelector("#pwd");return p.value;}'
    view = existing['LexicalView'](source, v3)
    start = source.index('p.value')
    out = dynamic_member_origin(view, start, start + len('p.value'))
    require(out['member_spelling_is_value'] and out['dom_selector_declaration']['direct_query_selector_call']
            and len(out['receiver_assignments']) == 1 and out['same_spelling_property_write_count'] == 0,
            'coins_origin_self_test')
    altered = 'function run(){var p=box.querySelector("#pwd");p=other;return p.value;}'
    view = existing['LexicalView'](altered, v3)
    start = altered.index('p.value')
    out = dynamic_member_origin(view, start, start + len('p.value'))
    require(out['dom_selector_declaration'] is None and len(out['receiver_assignments']) == 2,
            'coins_reassignment_self_test')
    altered = 'function run(){var p=box.querySelector("#pwd");p.value="synthetic";return p.value;}'
    view = existing['LexicalView'](altered, v3)
    start = altered.rindex('p.value')
    out = dynamic_member_origin(view, start, start + len('p.value'))
    require(out['same_spelling_property_write_count'] == 1, 'coins_property_write_self_test')
    import json
    encoded = json.dumps(out)
    require('synthetic' not in encoded and '#pwd' not in encoded and 'querySelector(' not in encoded,
            'coins_no_value_output_self_test')
    return {'all_passed': True, 'case_count': 4, 'synthetic_only': True, 'source_bytes_used': False}
