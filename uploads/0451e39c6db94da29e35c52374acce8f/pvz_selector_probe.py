"""Closed private selector comparison: two pvz-bot paths and one Connections path.

No runtime/global-helper proof is claimed. The comparison establishes whether
the exact caller arguments equal public registry and schema keys of previously
reviewed pure UI descriptors. All compared spellings stay private. No execution
of PHP, source mutation, dependency traversal, network, or transfer decision.
"""
from pathlib import Path
import collections
import hashlib
import json
import os
import re
import stat

INPUT_SHA = '4b319bf5c853f05b20da3a8148beceac0484bc343e27c52ececb727f7a31de4e'
V3_SHA = 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab'
MODEL_SHA = '0bbc9289f13ee8623121b8ac5968de335452b0edf3279cab19f2448e853a0715'
PVZ_SHA = 'b372dcff149dc4c827c0b50d6a42bcb1772c13cf2a6d9dfb201fa54e675db299'
CONNECTIONS_SHA = 'b72a541cfbed32300c505a8191b93d9b46e9655e7da51f629f663ab121048e5b'
ROOTS = {n: Path('C:/Users/igor_/Desktop') / n for n in
         ('КОД ВС интернет магазин', 'интернет-магазин', 'АДМИНКА интернет магазина')}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def identity(s):
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_mode, getattr(s, 'st_file_attributes', 0)


def checked_read(row, exact_paths):
    require(row['repository_path'] in exact_paths, 'source_exact_path_scope')
    prefix, relative = row['repository_path'].split('/', 1)
    require(prefix in ROOTS and all(x not in ('', '.', '..') for x in relative.split('/')), 'source_scope')
    require(relative.split('/')[-1] in {'pvz-bot.php', 'Connections.php'}, 'source_basename')
    path = Path(row['source_path'])
    require(path.is_absolute() and path == ROOTS[prefix].joinpath(*relative.split('/')), 'source_mapping')
    for item in (path, *path.parents):
        s = item.lstat()
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s, 'st_file_attributes', 0) & 0x400, 'source_reparse')
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 < before.st_size < 200000, 'source_file_bound')
    require((before.st_size, str(before.st_mtime_ns)) == (row['size_bytes'], str(row['mtime_ns'])), 'source_metadata_changed')
    with path.open('rb') as f:
        opened = os.fstat(f.fileno())
        require(stat.S_ISREG(opened.st_mode) and identity(opened)[:4] == identity(before)[:4], 'source_open_race')
        raw = f.read(200001)
        finished = os.fstat(f.fileno())
        require(stat.S_ISREG(finished.st_mode) and identity(finished)[:4] == identity(before)[:4], 'source_read_race')
    require(identity(path.lstat()) == identity(before), 'source_path_race')
    require((len(raw), sha(raw), blob(raw)) == (row['size_bytes'], row['sha256'], row['git_blob_sha1']), 'source_hash_changed')
    return raw, identity(before)


def chunks(m, a, b):
    out, start, i = [], a, a
    while i < b:
        if m.tokens[i].value == ',':
            if i > start:
                out.append((start, i))
            start = i + 1
        if i in m.pairs and m.pairs[i] > i:
            i = m.pairs[i]
        i += 1
    if start < b:
        out.append((start, b))
    return out


def literal(m, i):
    require(m.tokens[i].kind == 'string', 'expected_private_literal')
    return m.v3['_unquote'](m.tokens[i])


def array_items(m, a, b):
    require(m.tokens[a].value == '[' and m.pairs[a] == b - 1, 'expected_complete_array')
    result = []
    for lo, hi in chunks(m, a + 1, b - 1):
        require(lo + 2 < hi and m.tokens[lo].kind == 'string' and m.tokens[lo + 1].value == '=>', 'expected_named_array_entry')
        result.append({'private_key': literal(m, lo), 'key_token': lo, 'start': lo + 2, 'end': hi})
    require(len({q['private_key'] for q in result}) == len(result), 'duplicate_static_array_key')
    return result


def function_map(m, class_name):
    cs = [c for c in m.classes if m.tokens[c['name_index']].value == class_name]
    require(len(cs) == 1, 'expected_named_class')
    fs = [f for f in m.functions if f['owner'] is cs[0] and not f['nested_named_function']]
    result = {m.tokens[f['name_index']].value: f for f in fs}
    require(len(result) == len(fs), 'duplicate_method_name')
    return result


def returned_array(m, f):
    ts, a = m.tokens, f['body'] + 1
    require(ts[a].value.casefold() == 'return' and ts[a + 1].value == '[', 'pure_factory_return_required')
    end = m.pairs[a + 1] + 1
    require(end + 2 == f['end'] and ts[end].value == ';' and ts[end + 1].value == '}', 'factory_extra_body_statement')
    return array_items(m, a + 1, end)


def parameters(m, f):
    names = []
    for a, b in m.v3['_arguments'](m.tokens, f['parameters_open'], m.pairs):
        ns = [t.value for t in m.tokens[a:b] if t.kind == 'identifier' and t.value.startswith('$')]
        require(len(ns) == 1, 'factory_parameter_shape')
        names.append(ns[0])
    return names


def verify_field_constructor(m, methods):
    f = methods['field']
    require(f['name_index'] == 205 and f['modifiers'] == ['private', 'static'], 'field_constructor_declaration')
    params = parameters(m, f)
    items = returned_array(m, f)
    require([q['private_key'] for q in items] == ['label', 'ph', 'tip', 'req', 're'] and len(params) == 5,
            'field_constructor_public_schema')
    for q, name in zip(items, params):
        require(q['end'] == q['start'] + 1 and m.tokens[q['start']].value == name, 'field_constructor_parameter_flow')
        uses = [i for i in range(f['body'] + 1, f['end'] - 1) if m.tokens[i].value == name]
        require(uses == [q['start']], 'field_constructor_extra_parameter_use')
    return f['name_index']


def descriptor_map(m, a, b):
    items = array_items(m, a, b)
    for q in items:
        i = q['start']
        require([t.value.casefold() for t in m.tokens[i:i + 3]] == ['self', '::', 'field']
                and m.tokens[i + 3].value == '(' and m.pairs.get(i + 3) == q['end'] - 1,
                'secret_value_not_ui_descriptor')
    return items


def registry_schema(m):
    methods = function_map(m, 'Connections')
    field_decl = verify_field_constructor(m, methods)
    root = array_items(m, 671, 4793)
    require(len(root) == 44, 'registry_entry_count')
    entries = []
    for entry in root:
        a, b = entry['start'], entry['end']
        if m.tokens[a].value == '[':
            values = array_items(m, a, b)
            sec = [q for q in values if q['private_key'] == 'secrets']
            require(len(sec) == 1, 'registry_secret_schema_missing')
            fields = descriptor_map(m, sec[0]['start'], sec[0]['end'])
            method_decl = None
        else:
            require([t.value.casefold() for t in m.tokens[a:a + 2]] == ['self', '::']
                    and m.tokens[a + 3].value == '(' and m.pairs[a + 3] == b - 1, 'registry_factory_call')
            name = m.tokens[a + 2].value
            require(name in {'dlvEntry', 'ordEntry', 'idEntry', 'bankSimple'}, 'registry_factory_scope')
            f = methods[name]
            require(f['modifiers'] == ['private', 'static'], 'registry_factory_visibility')
            method_decl = f['name_index']
            values = returned_array(m, f)
            sec = [q for q in values if q['private_key'] == 'secrets']
            require(len(sec) == 1, 'factory_secret_schema_missing')
            q = sec[0]
            if name in {'dlvEntry', 'ordEntry'}:
                params = parameters(m, f)
                require(len(params) >= 7 and q['end'] == q['start'] + 1 and m.tokens[q['start']].value == params[6], 'factory_secret_argument_flow')
                uses = [i for i in range(f['body'] + 1, f['end'] - 1) if m.tokens[i].value == params[6]]
                require(uses == [q['start']], 'factory_extra_secret_argument_use')
                args = chunks(m, a + 4, m.pairs[a + 3])
                require(len(args) >= 7, 'factory_call_arity')
                fields = descriptor_map(m, *args[6])
            else:
                fields = descriptor_map(m, q['start'], q['end'])
        entries.append({**entry, 'secret_descriptors': fields, 'factory_declaration_token': method_decl})
    return entries, field_decl


def compare_selector(service_value, field_value, entries):
    matched = [e for e in entries if e['private_key'] == service_value]
    direct = [q for e in matched for q in e['secret_descriptors'] if q['private_key'] == field_value]
    anywhere = [(e, q) for e in entries for q in e['secret_descriptors'] if q['private_key'] == field_value]
    return {'service_is_unique_public_registry_key': len(matched) == 1,
            'service_registry_key_token': matched[0]['key_token'] if len(matched) == 1 else None,
            'field_is_unique_secret_schema_key_for_same_service': len(direct) == 1,
            'same_service_field_key_token': direct[0]['key_token'] if len(direct) == 1 else None,
            'same_service_descriptor_call_token': direct[0]['start'] + 2 if len(direct) == 1 else None,
            'same_service_factory_declaration_token': matched[0]['factory_declaration_token'] if len(matched) == 1 else None,
            'other_public_secret_schema_match_count': len(anywhere),
            'other_public_schema_key_token_pairs': [[e['key_token'], q['key_token']] for e, q in anywhere],
            'same_service_selector_pair_proven': len(matched) == 1 and len(direct) == 1,
            'compared_values_or_individual_value_hashes_output': False}


def analyze(pvz, conn, v3, model):
    a, b = model['Model'](pvz, v3), model['Model'](conn, v3)
    require(len(a.tokens) == 1625, 'pvz_token_count')
    entries, field_decl = registry_schema(b)
    funcs = [f for f in a.functions if a.tokens[f['name_index']].value == 'pvzKey' and f['owner'] is None]
    require(len(funcs) == 1 and funcs[0]['name_index'] == 385, 'pvz_local_getter_declaration')
    f = funcs[0]
    params = parameters(a, f)
    require(len(params) == 2, 'pvz_local_getter_parameters')
    require(a.tokens[398].value == 'function_exists' and a.tokens[403].value == 'vsIntegrationSecret'
            and literal(a, 400) == a.tokens[403].value, 'pvz_function_existence_name')
    require(f['body'] == 396 and f['end'] == 413
            and a.tokens[397].value == 'return' and a.pairs[399] == 401
            and a.tokens[402].value == '?' and a.pairs[404] == 408
            and [a.tokens[i].value for i in (405, 407)] == params
            and a.tokens[406].value == ',' and a.tokens[409].value == ':'
            and a.tokens[410].value == 'null' and a.tokens[411].value == ';', 'pvz_getter_selector_forwarding')
    pairs = []
    for call, service, field, indexes in [(749, 751, 753, [6, 7]), (969, 971, 973, [11, 12])]:
        require(a.tokens[call].value == 'pvzKey' and a.tokens[call + 1].value == '(', 'pvz_call_name')
        args = a.v3['_arguments'](a.tokens, call + 1, a.pairs)
        require(args == [(service, service + 1), (field, field + 1)], 'pvz_whole_literal_arguments')
        comparison = compare_selector(literal(a, service), literal(a, field), entries)
        pairs.append({'call_token': call, 'service_argument_token': service, 'field_argument_token': field,
                      'full_finding_indexes': indexes, **comparison})
    return {'schema': 'online-store-pvz-private-registry-selector-proof/v1',
            'pvz_source_sha256': sha(pvz), 'Connections_source_sha256': sha(conn),
            'registry_entries_proven_pure_secret_schema': len(entries), 'field_constructor_declaration_token': field_decl,
            'local_getter_declaration_token': f['name_index'], 'local_getter_forwards_only_parameters': True,
            'existence_test_literal_equals_called_helper_identifier': True,
            'selector_pairs': pairs, 'all_four_selector_findings_proven': all(q['same_service_selector_pair_proven'] for q in pairs),
            'external_helper_implementation_opened_or_executed': False,
            'runtime_whole_program_binding_claimed': False,
            'private_comparison_values_or_hashes_output': False,
            'source_behavior_unchanged': True, 'automatic_allowance_created': False, 'transfer_allowed': False}


def fixtures():
    entries = [{'private_key': 'FixtureService', 'key_token': 12, 'factory_declaration_token': 50,
                'secret_descriptors': [{'private_key': 'FixtureField', 'key_token': 20, 'start': 22}]}]
    yes = compare_selector('FixtureService', 'FixtureField', entries)
    no_service = compare_selector('OtherService', 'FixtureField', entries)
    no_field = compare_selector('FixtureService', 'OtherField', entries)
    require(yes['same_service_selector_pair_proven'] and not no_service['same_service_selector_pair_proven']
            and not no_field['same_service_selector_pair_proven'], 'selector_fixture_cases')
    require(b'FixtureService' not in canonical(yes) and b'FixtureField' not in canonical(yes), 'selector_fixture_privacy')
    return {'passed': 4, 'failed': 0, 'synthetic_only': True}


def main():
    require(os.name == 'nt' and os.environ.get('CLOUD_AGENT_STREAM_ID') == 'main'
            and os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
            and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'runtime_context')
    inp, out = Path(os.environ['CLOUD_AGENT_INPUT_DIR']), Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    loaded = []
    for name, digest in [('scan_secrets_v3.py', V3_SHA), ('php_getter_metadata_probe.py', MODEL_SHA)]:
        raw = (inp / name).read_bytes()
        require(sha(raw) == digest, 'inspection_module_hash')
        namespace = {'__name__': 'pinned_pvz_selector_inspection'}
        exec(compile(raw, name, 'exec'), namespace)
        loaded.append(namespace)
    v3, model = loaded
    records_raw = (inp / 'pvz_selector_records.json').read_bytes()
    require(sha(records_raw) == INPUT_SHA, 'records_hash')
    rows = json.loads(records_raw)
    require(len(rows) == 3 and len({r['repository_path'] for r in rows}) == 3
            and sum(r['sha256'] == PVZ_SHA for r in rows) == 2 and sum(r['sha256'] == CONNECTIONS_SHA for r in rows) == 1,
            'source_scope_count')
    exact = {r['repository_path'] for r in rows}
    contents, states, findings = {}, {}, {}
    for row in rows:
        raw, state = checked_read(row, exact)
        found = v3['scan_secrets_v3'](row['repository_path'], raw)
        require(collections.Counter(canonical(f) for f in found) == collections.Counter(canonical(f) for f in row['prior_findings']),
                'full_frozen_findings_changed')
        contents[row['sha256']] = raw
        states[row['repository_path']] = state
        findings[row['repository_path']] = found
    tests = fixtures()
    facts = analyze(contents[PVZ_SHA], contents[CONNECTIONS_SHA], v3, model)
    for row in rows:
        raw, state = checked_read(row, exact)
        require(state == states[row['repository_path']] and raw == contents[row['sha256']], 'source_changed_after_analysis')
    report = {'schema': 'online-store-pvz-selector-readonly/v1', 'job_id': os.environ['CLOUD_AGENT_JOB_ID'],
              'status': 'completed_readonly_holds_retained', 'candidate_paths': 2, 'exact_dependency_paths': 1,
              'source_paths_verified_before': 3, 'source_paths_verified_after': 3, 'self_tests': tests,
              'facts': facts, 'full_original_findings_by_path': findings, 'all_full_finding_multisets_preserved': True,
              'all_original_holds_retained': True, 'source_modified': False, 'target_written': False,
              'network_operations': 0, 'project_executed': False, 'protected_configs_opened': False,
              'source_payload_or_literal_values_output': False, 'transfer_allowed': False}
    data = canonical(report) + b'\n'
    require(len(data) < 100000, 'metadata_output_bound')
    with (out / 'pvz_selector_facts.json').open('xb') as f:
        f.write(data)
    summary = {'job_id': report['job_id'], 'status': report['status'], 'source_paths_verified_after': 3,
               'all_four_selector_findings_proven': facts['all_four_selector_findings_proven'],
               'facts_sha256': sha(data), 'facts_size_bytes': len(data), 'self_tests': tests,
               'all_original_holds_retained': True, 'transfer_allowed': False}
    with (out / 'pvz_selector_summary.json').open('xb') as f:
        f.write(canonical(summary) + b'\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_]{1,80}', str(exc)) else 'probe_failed'
        print(json.dumps({'status': 'failed', 'code': code, 'type': type(exc).__name__}))
        raise RuntimeError('pvz_selector_readonly_failed') from None
