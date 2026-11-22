"""Read-only source-flow facts for 21 pinned held paths and 9 exact support paths.

Only inspection Python modules execute. PHP, configurations and referenced files
are never executed or opened. All strings, numeric values other than 0/1, and
comments are omitted; ordinary code identifiers are permitted in token views.
No source or target write, network access, suppression, or clearance decision.
"""
from pathlib import Path
import collections
import hashlib
import json
import os
import re
import stat

MODULES = {
    'scan_secrets_v3.py': 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab',
    'php_getter_metadata_probe.py': '0bbc9289f13ee8623121b8ac5968de335452b0edf3279cab19f2448e853a0715',
    'getter_followup_driver.py': 'cbedb39769ba23143c2a8c244269a9511e069966590963bdfda8d5b87617f2dc',
    'php13_lexical_probe.py': '1b845ce404fd24f832a526b157029c0d28771b996846589fcd6ef301ee5a48f3',
}
INPUTS = {
    'php21_records.json': '040b46f22d0e37174c4f2e27caa5c91d8af3c43d7cdd1ef14f56e30f166258d7',
    'php21_spec.json': 'be2c56fb21aa9d1db1234899efbab33417db443bb302465894946449048bbbbd',
}
ROOTS = {n: Path('C:/Users/igor_/Desktop') / n for n in
         ('КОД ВС интернет магазин', 'интернет-магазин', 'АДМИНКА интернет магазина')}
CANDIDATES = {'Controllers.php', 'TestPay.php', '_biz_lib.php', 'Geo.php', 'Logistics.php', 'UserStore.php', 'pvz-bot.php'}
DEPENDENCIES = {'Flags.php', 'Db.php', 'Keys.php'}
NONCALL = {'if', 'while', 'for', 'foreach', 'switch', 'catch', 'function', 'fn', 'match', 'array', 'list', 'isset', 'empty', 'unset', 'echo', 'exit', 'die'}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def identity(s):
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_mode, getattr(s, 'st_file_attributes', 0)


def checked_read(row, exact_paths):
    require(row['repository_path'] in exact_paths, 'source_outside_exact_scope')
    prefix, relative = row['repository_path'].split('/', 1)
    require(prefix in ROOTS and all(x not in ('', '.', '..') for x in relative.split('/')), 'source_scope')
    name = relative.split('/')[-1]
    require(name in (CANDIDATES if row['role'] == 'candidate' else DEPENDENCIES), 'source_kind')
    expected = ROOTS[prefix].joinpath(*relative.split('/'))
    path = Path(row['source_path'])
    require(path.is_absolute() and path == expected, 'source_path_mapping')
    for item in (path, *path.parents):
        state = item.lstat()
        require(not stat.S_ISLNK(state.st_mode) and not getattr(state, 'st_file_attributes', 0) & 0x400,
                'source_reparse')
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 < before.st_size < 200000, 'source_type_or_size')
    require(before.st_size == row['size_bytes'], 'source_size_changed')
    if row.get('mtime_ns') is not None:
        require(str(before.st_mtime_ns) == str(row['mtime_ns']), 'source_mtime_changed')
    else:
        require(row['role'] == 'dependency' and row.get('target_evidence_commit') ==
                '9e6084e55dfbd27f5a0cc66c3bb464f90e65335f', 'missing_candidate_time_pin')
    with path.open('rb') as f:
        opened = os.fstat(f.fileno())
        require(stat.S_ISREG(opened.st_mode) and identity(opened)[:4] == identity(before)[:4], 'source_open_race')
        raw = f.read(200001)
        finished = os.fstat(f.fileno())
        require(stat.S_ISREG(finished.st_mode) and identity(finished)[:4] == identity(before)[:4], 'source_read_race')
    require(identity(path.lstat()) == identity(before), 'source_path_race')
    require((len(raw), sha(raw), blob(raw)) == (row['size_bytes'], row['sha256'], row['git_blob_sha1']), 'source_hash_changed')
    return raw, identity(before)


def multiset(rows):
    return collections.Counter(canonical(row) for row in rows)


def merge_ranges(ranges):
    merged = []
    for a, b in sorted(set(tuple(x) for x in ranges)):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def unqualified_link(digest, index, models, contexts, context):
    model, ctx = models[digest], contexts[digest]
    raw = model.tokens[index].value
    if raw.startswith('$'):
        return {'resolved': False, 'kind': 'dynamic_callable'}
    if index and model.tokens[index - 1].value in {'->', '?->'}:
        return {'resolved': False, 'kind': 'object_method'}
    name = raw.casefold()
    if raw.startswith('\\'):
        targets = [name.lstrip('\\')]
    elif name.startswith('namespace\\'):
        targets = [(ctx['namespace'] + '\\' if ctx['namespace'] else '') + name[10:]]
    elif name in ctx['imports']['function']:
        targets = [ctx['imports']['function'][name]]
    else:
        targets = [(ctx['namespace'] + '\\' if ctx['namespace'] else '') + name]
        if ctx['namespace'] and '\\' not in name:
            targets.append(name)
    matches = []
    for target_name in targets:
        for sh, other in models.items():
            for f in other.functions:
                if f['owner'] is None and not f['nested_named_function']:
                    fqn = (contexts[sh]['namespace'] + '\\' if contexts[sh]['namespace'] else '') + other.tokens[f['name_index']].value.casefold()
                    if fqn == target_name:
                        matches.append((sh, f))
        if matches:
            break
    return {'resolved': len(matches) == 1, 'kind': 'named_function', 'candidate_count': len(matches),
            'target_sha256': matches[0][0] if len(matches) == 1 else None,
            'target_declaration_token': matches[0][1]['name_index'] if len(matches) == 1 else None}


def calls_for(digest, models, contexts, context):
    model = models[digest]
    declarations = {f['name_index'] for f in model.functions}
    calls = []
    for i, t in enumerate(model.tokens):
        if t.kind != 'identifier' or i in declarations or i + 1 not in model.pairs or model.tokens[i + 1].value != '(' or t.value.casefold() in NONCALL:
            continue
        static = i >= 2 and model.tokens[i - 1].value == '::'
        if static:
            link = context['static_link'](digest, i, models, contexts)
            link = {'resolved': link['static_declaration_resolved'], 'kind': 'static_method',
                    'receiver_form': link.get('receiver_form'), 'resolved_class_name': link.get('resolved_class_name'),
                    'target_sha256': link.get('target_sha256'), 'target_declaration_token': link.get('target_declaration_token'),
                    'candidate_count': link.get('candidate_count'), 'reason': link.get('reason')}
        else:
            link = unqualified_link(digest, i, models, contexts, context)
        args = model.v3['_arguments'](model.tokens, i + 1, model.pairs)
        calls.append({'call_token': i, 'end': model.pairs[i + 1] + 1, 'callee_identifier': t.value,
                      'receiver_identifier': model.tokens[i - 2].value if static else None,
                      'arguments': [list(a) for a in args], 'link': link})
    return calls


def simple_select(value, v3):
    ts, comments, errors = v3['_lex'](value)
    def ident(i):
        return ts[i].kind == 'identifier' and bool(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', ts[i].value))
    ok = (not comments and not errors and len(ts) == 8 and
          ts[0].value.casefold() == 'select' and ident(1) and ts[2].value.casefold() == 'from' and ident(3)
          and ts[4].value.casefold() == 'where' and ident(5) and ts[6].value == '='
          and (ts[7].value == '?' or ts[7].kind == 'number' and ts[7].value in {'0', '1'}))
    return {'exact_single_column_select_where_identifier_equals_placeholder_or_zero_one': bool(ok),
            'statement_executed': False, 'table_column_and_value_spelling_output': False}


def analyze(contents, specs, model_module, v3, context, lexical):
    models = {sh: model_module['Model'](raw, v3) for sh, raw in contents.items()}
    contexts = {sh: context['namespace_context'](m) for sh, m in models.items()}
    for m in models.values():
        require(not any(m.tokens[i].value == '?' and m.tokens[i + 1].value == '>' for i in range(len(m.tokens) - 1)),
                'mixed_php_surface_not_supported')
    catalogues = {sh: calls_for(sh, models, contexts, context) for sh in models}
    selected = {sh: set() for sh in models}
    seed_ranges = {sh: [] for sh in models}
    anchor_facts = {}
    for sh, spec in specs['sources'].items():
        m = models[sh]
        require(len(m.tokens) == spec['expected_token_count'], 'source_token_count_changed')
        seed_ranges[sh].extend(spec['ancestry_intervals'])
        anchor_facts[sh] = []
        for a in spec['anchors']:
            item = dict(a)
            if a['token_index'] is None:
                item['query_metadata'] = lexical['query_metadata'](m, a['char_offset'], a['literal_length'])
            else:
                i = a['token_index']
                require(m.tokens[i].start == a['char_offset'], 'anchor_offset_changed')
                seed_ranges[sh].append([max(0, i - 8), min(len(m.tokens), i + 9)])
                item['token_kind'] = m.tokens[i].kind
                if m.tokens[i].kind == 'string':
                    value = v3['_unquote'](m.tokens[i])
                    item['value_roles'] = lexical['value_roles'](value, v3)
                    if re.match(r'(?is)^\s*(?:select|show|insert|update|delete)\b', value):
                        item['sql_structure'] = lexical['sql_metadata'](value, v3)
                        item['sql_exact_grammar'] = simple_select(value, v3)
            anchor_facts[sh].append(item)
        if spec['name'] == 'pvz-bot.php':
            seed_ranges[sh] = [[0, len(m.tokens)]]
        for a, b in seed_ranges[sh]:
            require(0 <= a < b <= len(m.tokens), 'source_interval_scope')
            for f in m.functions:
                if f['start'] <= a < f['end'] or f['start'] <= b - 1 < f['end']:
                    selected[sh].add(f['name_index'])

    # Only the already hash-pinned model set may supply a callee definition.
    for iteration in range(30):
        changed = False
        for sh, m in models.items():
            intervals = seed_ranges[sh] + [[f['start'], f['end']] for f in m.functions if f['name_index'] in selected[sh]]
            for call in catalogues[sh]:
                if not any(a <= call['call_token'] < b for a, b in intervals):
                    continue
                link = call['link']
                if link['resolved'] and link.get('target_sha256') in selected:
                    target, decl = link['target_sha256'], link['target_declaration_token']
                    if decl not in selected[target]:
                        selected[target].add(decl)
                        changed = True
        if not changed:
            break
    else:
        require(False, 'local_definition_closure_limit')

    facts = {}
    for sh, m in models.items():
        intervals = merge_ranges(seed_ranges[sh] + [[f['start'], f['end']] for f in m.functions if f['name_index'] in selected[sh]])
        literal_ids, literal_meta = {}, {}
        for token in m.tokens:
            if token.kind == 'string':
                value = v3['_unquote'](token)
                literal_ids.setdefault(value, len(literal_ids) + 1)
        views, line_bounds = [], []
        for a, b in intervals:
            rows = []
            for i in range(a, b):
                t = m.tokens[i]
                if t.kind == 'identifier':
                    require(bool(re.fullmatch(r'[A-Za-z_$\\\x80-\uffff][A-Za-z0-9_$\\\x80-\uffff]{0,180}', t.value)), 'identifier_shape')
                    rows.append([i, 'id', t.value])
                elif t.kind == 'symbol':
                    rows.append([i, 's', t.value])
                elif t.kind == 'number':
                    meta = m.token(i)['numeric_metadata']
                    rows.append([i, 'n', {'chars': meta['chars'], 'zero': meta['zero'], 'one': meta['one'], 'decimal_integer': meta['decimal_integer']}])
                else:
                    require(t.kind == 'string', 'unhandled_token_kind')
                    value = v3['_unquote'](t)
                    lid = literal_ids[value]
                    rows.append([i, 'L', lid])
                    if lid not in literal_meta:
                        literal_meta[lid] = {'id': lid, **lexical['value_roles'](value, v3),
                                            'empty': value == '', 'chars': len(value),
                                            'single_zero_character': value == '0',
                                            'single_one_character': value == '1'}
                line = m.token(i)['line']
                if line_bounds and line_bounds[-1][0] == line and line_bounds[-1][2] == i:
                    line_bounds[-1][2] = i + 1
                else:
                    line_bounds.append([line, i, i + 1])
            views.append({'start': a, 'end': b, 'complete': True, 'tokens': rows})
        funcs = []
        for f in m.functions:
            if f['name_index'] not in selected[sh]:
                continue
            args = v3['_arguments'](m.tokens, f['parameters_open'], m.pairs)
            params = []
            for ordinal, (a, b) in enumerate(args, 1):
                names = sorted({t.value for t in m.tokens[a:b] if t.kind == 'identifier' and t.value.startswith('$')})
                params.append({'ordinal': ordinal, 'declaration': [a, b], 'names': names,
                               'body_uses': [i for i in range(f['body'] + 1, f['end'] - 1) if m.tokens[i].kind == 'identifier' and m.tokens[i].value in names]})
            funcs.append({'declaration_token': f['name_index'], 'name': m.tokens[f['name_index']].value,
                          'start': f['start'], 'end': f['end'], 'body_start': f['body'], 'modifiers': f['modifiers'],
                          'declaring_class': context['class_name'](m, contexts[sh], f['owner']) if f['owner'] else None,
                          'nested_named_function': f['nested_named_function'], 'parameters': params,
                          'all_function_tokens_in_views': True})
        facts[sh] = {'source_sha256': sh, 'context': contexts[sh], 'original_token_count': len(m.tokens),
                     'anchors': anchor_facts.get(sh, []), 'views': views, 'line_bounds': line_bounds,
                     'literal_metadata': list(literal_meta.values()), 'functions': funcs,
                     'calls': [c for c in catalogues[sh] if any(a <= c['call_token'] < b for a, b in intervals)],
                     'selected_token_count': sum(b - a for a, b in intervals),
                     'source_strings_comments_or_full_numbers_output': False,
                     'namespace_and_declaration_links_are_static_only': True}
    return {'schema': 'online-store-php21-static-source-flow/v1', 'sources': facts,
            'definition_closure_iterations': iteration + 1, 'automatic_clearance': False,
            'all_original_holds_retained': True, 'runtime_whole_program_binding_claimed': False,
            'literal_equality_ids_are_local_labels_not_hashes': True}


def fixtures(model_module, v3, context, lexical):
    inherited = context['run_fixtures'](model_module, v3)
    raw = b'<?php namespace Fixture; class Source { public static function value($name) { return self::lookup($name); } private static function lookup($name) { return "PrivateLiteralMarkerZ9"; } } $x=Source::value("PrivateLiteralMarkerZ9");'
    m = model_module['Model'](raw, v3)
    index = next(i for i, t in enumerate(m.tokens) if t.kind == 'string')
    sh = sha(raw)
    spec = {'sources': {sh: {'name': 'Fixture.php', 'expected_token_count': len(m.tokens),
                            'ancestry_intervals': [[index, index + 1]],
                            'anchors': [{'token_index': index, 'char_offset': m.tokens[index].start,
                                         'literal_length': 22, 'finding_indexes': [0]}]}}}
    result = analyze({sh: raw}, spec, model_module, v3, context, lexical)
    encoded = canonical(result)
    require(b'PrivateLiteralMarkerZ9' not in encoded, 'fixture_literal_privacy')
    source = result['sources'][sh]
    require(any(f['name'] == 'lookup' for f in source['functions']), 'fixture_complete_named_view')
    require(all(view['end'] - view['start'] == len(view['tokens']) for view in source['views']), 'fixture_complete_tokens')
    require(simple_select('SELECT private_col FROM private_table WHERE private_id = 1', v3)['exact_single_column_select_where_identifier_equals_placeholder_or_zero_one'], 'fixture_select_grammar')
    require(not simple_select('SELECT private_col FROM private_table WHERE private_id = 1; DELETE FROM private_table', v3)['exact_single_column_select_where_identifier_equals_placeholder_or_zero_one'], 'fixture_select_tail_rejected')
    return {'namespace_fixtures': inherited, 'new_source_view_and_privacy_cases': 5, 'passed': True, 'synthetic_only': True}


def main():
    require(os.name == 'nt' and os.environ.get('CLOUD_AGENT_STREAM_ID') == 'main'
            and os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
            and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'runtime_context')
    inp, out = Path(os.environ['CLOUD_AGENT_INPUT_DIR']), Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    loaded = {}
    for name, digest in MODULES.items():
        raw = (inp / name).read_bytes()
        require(sha(raw) == digest, 'inspection_module_hash')
        scope = {'__name__': 'pinned_php21_inspection_module'}
        exec(compile(raw, name, 'exec'), scope)
        loaded[name] = scope
    inputs = {}
    for name, digest in INPUTS.items():
        raw = (inp / name).read_bytes()
        require(sha(raw) == digest, 'input_hash')
        inputs[name] = json.loads(raw)
    records, specs = inputs['php21_records.json'], inputs['php21_spec.json']
    exact_paths = {r['repository_path'] for r in records}
    require(len(records) == 30 and len(exact_paths) == 30 and sum(r['role'] == 'candidate' for r in records) == 21
            and sum(r['role'] == 'dependency' for r in records) == 9, 'input_scope_count')
    require({r['sha256'] for r in records if r['role'] == 'candidate'} == set(specs['sources']), 'input_content_scope')
    v3 = loaded['scan_secrets_v3.py']
    model_module = loaded['php_getter_metadata_probe.py']
    context = loaded['getter_followup_driver.py']
    lexical = loaded['php13_lexical_probe.py']
    tests = fixtures(model_module, v3, context, lexical)
    contents, states, aliases, original, support_findings = {}, {}, [], {}, {}
    for row in records:
        raw, state = checked_read(row, exact_paths)
        found = v3['scan_secrets_v3'](row['repository_path'], raw)
        if row['role'] == 'candidate':
            require(multiset(found) == multiset(row['prior_findings']), 'complete_frozen_findings_changed')
            original.setdefault(row['sha256'], found)
        else:
            support_findings.setdefault(row['sha256'], found)
        contents.setdefault(row['sha256'], raw)
        states[row['repository_path']] = state
        aliases.append({**{k: row[k] for k in ('role', 'repository_path', 'source_path', 'size_bytes', 'sha256', 'git_blob_sha1')},
                        'verified_mtime_ns': str(state[3])})
    facts = analyze(contents, specs, model_module, v3, context, lexical)
    for row in records:
        raw, state = checked_read(row, exact_paths)
        require(state == states[row['repository_path']] and raw == contents[row['sha256']], 'source_changed_after_analysis')
    report = {'schema': 'online-store-php21-readonly/v1', 'job_id': os.environ['CLOUD_AGENT_JOB_ID'],
              'status': 'completed_readonly_holds_retained', 'source_paths_verified_before': 30,
              'source_paths_verified_after': 30, 'candidate_paths': 21, 'exact_dependency_paths': 9,
              'aliases': aliases, 'source_facts': facts, 'self_tests': tests,
              'original_full_candidate_findings_by_sha': original, 'dependency_findings_by_sha': support_findings,
              'all_full_candidate_finding_multisets_preserved': True, 'all_original_holds_retained': True,
              'source_modified': False, 'project_executed': False, 'target_written': False,
              'network_operations': 0, 'protected_configs_opened': False, 'source_payload_output': False,
              'string_values_and_comments_output': False, 'automatic_allowance_created': False,
              'transfer_allowed': False}
    data = canonical(report)
    require(len(data) < 6000000, 'metadata_output_budget')
    text = data.decode('utf-8')
    parts = [text[i:i + 45000] for i in range(0, len(text), 45000)]
    output_files = []
    for i, part in enumerate(parts, 1):
        name = 'php21_facts_' + str(i).zfill(3) + '.json'
        payload = canonical({'schema': 'online-store-php21-fragment/v1', 'fragment_index': i,
                             'fragment_count': len(parts), 'logical_canonical_sha256': sha(data),
                             'logical_canonical_size_bytes': len(data), 'content_fragment_utf8': part,
                             'source_payload_output': False}) + b'\n'
        with (out / name).open('xb') as f:
            f.write(payload)
        output_files.append({'name': name, 'size_bytes': len(payload), 'sha256': sha(payload)})
    summary = {'schema': report['schema'], 'job_id': report['job_id'], 'status': report['status'],
               'source_paths_verified_before': 30, 'source_paths_verified_after': 30,
               'candidate_paths': 21, 'exact_dependency_paths': 9, 'self_tests': tests,
               'logical_canonical_sha256': sha(data), 'logical_canonical_size_bytes': len(data),
               'metadata_files': output_files, 'all_full_candidate_finding_multisets_preserved': True,
               'all_original_holds_retained': True, 'source_modified': False, 'target_written': False,
               'project_executed': False, 'source_payload_output': False, 'transfer_allowed': False}
    with (out / 'php21_summary.json').open('xb') as f:
        f.write(canonical(summary) + b'\n')
    print(json.dumps({k: summary[k] for k in ('status', 'source_paths_verified_after', 'logical_canonical_sha256',
                                           'logical_canonical_size_bytes', 'self_tests')}))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_]{1,80}', str(exc)) else 'probe_failed'
        print(json.dumps({'status': 'failed', 'code': code, 'type': type(exc).__name__}))
        raise RuntimeError('php21_readonly_failed') from None
