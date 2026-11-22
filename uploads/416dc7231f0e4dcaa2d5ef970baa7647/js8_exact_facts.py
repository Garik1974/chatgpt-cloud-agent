"""Redacted roles at one exact memo2 pass for three pinned JavaScript contents.

No source I/O, network, source execution, secret clearance or value export.
The caller compares every finding to the completed original V3 evidence.
"""
from collections import Counter


def require(value, code):
    if not value:
        raise ValueError(code)


def interval(view, left, right, roles):
    first, last = view.at(left), view.at(right - 1)
    require(first is not None and last is not None and first <= last, 'js8_interval_tokens')
    stop = last + 1
    tokens = view.tokens[first:stop]
    out = {'char_start': left, 'char_end': right, 'token_start': first, 'token_end': stop,
        'token_count': stop - first, 'token_kind_counts': dict(Counter(t.kind for t in tokens)),
        'starts_at_token_boundary': view.tokens[first].start == left,
        'ends_at_token_boundary': view.tokens[last].end == right,
        'first_innermost_function_scope': view.scope(first),
        'last_innermost_function_scope': view.scope(last),
        'native_balanced_container': view.native_boundary(first),
        'runtime_binding_or_credential_absence_proven': False}
    if len(tokens) <= 96:
        out['complete_tokens'] = [roles['token'](view, i) for i in range(first, stop)]
    else:
        out['tokens_truncated'] = True
        out['boundary_contexts'] = [view.context(first, 6), view.context(last, 6)]
    if stop - first == 1 and tokens[0].kind == 'identifier':
        scope_id = view.scope(first)
        scope = view.functions[scope_id - 1] if scope_id else None
        start, end = (scope['start'], scope['end']) if scope else (0, len(view.tokens))
        name = tokens[0].value
        refs = [i for i in range(start, end) if view.tokens[i].kind == 'identifier'
                and view.tokens[i].value == name and view.scope(i) == scope_id]
        out['single_identifier_syntactic_scope'] = {
            'identifier_id': view.ids[name], 'function_scope': scope_id,
            'spelling_in_function_parameters': bool(scope and name in scope['parameters_private']),
            'same_spelling_reference_count': len(refs), 'references_truncated': len(refs) > 128,
            'references': [{'token_index': i, 'argument_role': roles['extended_argument'](view, i),
                'token_metadata': roles['token'](view, i)} for i in refs[:128]],
            'same_spelling_assignment_indexes': [i for i in refs if i + 1 < len(view.tokens)
                and view.tokens[i + 1].value in ('=', '+=', '-=', '*=', '/=', '++', '--')][:128],
            'lexical_same_spelling_is_not_runtime_binding_proof': True}
    return out


def analyze(raw, row, trace, memo, predicates, roles):
    text = raw.decode('utf-8')
    require(text.encode('utf-8') == raw and memo['_decode'](raw) == text,
            'js8_decode_coordinate_equivalence')
    findings, emissions = trace['findings'], trace['emissions']
    require(findings == row['prior_findings'] and len(findings) == len(emissions),
            'js8_full_findings_equality')
    view = predicates['LexicalView'](text, memo)
    require(not view.errors, 'js8_lexer_errors')
    facts, regions, origins = [], {}, {}
    for index, (finding, emission) in enumerate(zip(findings, emissions)):
        require(emission['finding_index'] == index, 'js8_emission_index')
        position = view.at(emission['char_offset'])
        require(position is not None, 'js8_exact_anchor_token')
        fact = roles['analyze_anchor'](view, position)
        fact.update({'finding_index': index, 'rule': finding['rule'], 'line': finding['line'],
            'char_offset': emission['char_offset'], 'anchor_proven_exact_memo2_emission': True,
            'anchor_context': view.context(position), 'binding_uses': view.binding_uses(position),
            'native_boundary': view.native_boundary(position), 'source_values_output': False})
        origin = emission['scan_origin_offset']
        origin_index = view.at(origin)
        require(origin_index is not None, 'js8_scan_origin_token')
        if origin not in origins:
            origins[origin] = {'scan_origin_offset': origin, 'token_index': origin_index,
                'context': view.context(origin_index, 12), 'roles': roles['analyze_anchor'](view, origin_index),
                'finding_indexes': []}
        origins[origin]['finding_indexes'].append(index)
        interval_ids = []
        for chain in emission['candidate_ancestry']:
            bounds = (chain['start_char'], chain['end_char'])
            if bounds not in regions:
                regions[bounds] = {'interval_id': len(regions) + 1, **interval(view, *bounds, roles)}
            interval_ids.append(regions[bounds]['interval_id'])
        fact['candidate_interval_ids_outer_to_inner'] = interval_ids
        fact['scan_origin_offset'] = origin
        facts.append(fact)
    return {'schema': 'online-store-js8-exact-memo2-facts/v1',
        'repository_path': row['repository_path'], 'source_sha256': row['sha256'],
        'source_size_bytes': len(raw), 'source_git_blob_sha1': row['git_blob_sha1'],
        'source_mtime_ns': row['mtime_ns'], 'prior_evidence_job_id': row['evidence_job_id'],
        'original_candidate_index': row['original_candidate_index'],
        'finding_count': len(findings), 'finding_digests': trace['finding_digests'],
        'full_findings': findings, 'exact_emissions': emissions, 'facts': facts,
        'candidate_intervals': list(regions.values()), 'scan_origins': list(origins.values()),
        'memo2_trace_metadata': {k: v for k, v in trace.items() if k not in ('findings', 'emissions', 'finding_digests')},
        'historical_original_v3_completed_for_this_source': True,
        'fresh_original_v3_executed': False, 'fresh_memo2_passes': 1,
        'all_original_findings_preserved': True, 'exact_source_ordered_and_multiset_equality_required': True,
        'prior22_corpus_source_equivalence_reused': False,
        'other_frozen_gates_repeated_this_job': False,
        'other_gates_prior_exact_hash_evidence_reused': True,
        'source_values_output': False, 'individual_value_hashes_output': False,
        'source_files_modified': False, 'project_code_executed': False, 'network_operations': 0,
        'all_original_holds_retained': True, 'finding_waivers': 0,
        'target_written': False, 'transfer_allowed': False}


def self_test(memo, predicates, roles):
    view = predicates['LexicalView']('function f(input){return input;}var x="privateSynthetic";', memo)
    start = view.text.index('input') if hasattr(view, 'text') else 11
    out = interval(view, start, start + 5, roles)
    require(out['single_identifier_syntactic_scope']['spelling_in_function_parameters'], 'js8_parameter_test')
    require(out['single_identifier_syntactic_scope']['same_spelling_reference_count'] == 2, 'js8_references_test')
    long_source = '(' + ','.join('1' for unused in range(100)) + ')'
    long_view = predicates['LexicalView'](long_source, memo)
    long_out = interval(long_view, 0, len(long_source), roles)
    require(long_out['tokens_truncated'] and 'complete_tokens' not in long_out, 'js8_interval_bound_test')
    import json
    require('privateSynthetic' not in json.dumps(out) and 'input' not in json.dumps(out), 'js8_private_output_test')
    return {'all_passed': True, 'case_count': 4, 'synthetic_only': True, 'source_bytes_used': False}
