"""Read-only exact PHP source-flow facts for the same 21 pinned source paths.

This imports only hash-pinned inspection modules. It never executes PHP, opens a
dependency/configuration, modifies a source, or produces an admission decision.
Strings/comments are omitted from the output. Ordinary identifier spellings
are emitted only in selected code-token views to explain static source flow.
"""
from pathlib import Path
import collections
import hashlib
import json
import os
import re
import stat

V3_SHA = 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab'
ROOTS = {name: Path('C:/Users/igor_/Desktop') / name for name in
         ('КОД ВС интернет магазин', 'интернет-магазин', 'АДМИНКА интернет магазина')}
KEYS = 'b6c8234ae3883f40509d534ec3c52cd09d217710f38f40506aa8b2572007a068'
CONNECTIONS = 'b72a541cfbed32300c505a8191b93d9b46e9655e7da51f629f663ab121048e5b'
ADDRESS = '21e56c01721734a65401cb009dda7ec8d668e86639d2eaf82575b402e795f6ac'
IMG = 'ba011b4f42d358946220e696c89a2a47ae972c3db386865e76fd084833990a01'
SELLER = 'ea757e51f641e22b459dda6585aabb5aa0684adf863af4d153e7a1fa0d330a68'
NAME = re.compile(r'[A-Za-z_\x80-\uffff][A-Za-z0-9_\x80-\uffff]*(?:\\[A-Za-z_\x80-\uffff][A-Za-z0-9_\x80-\uffff]*)*')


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


def checked_read(row):
    prefix, relative = row['repository_path'].split('/', 1)
    require(prefix in ROOTS and all(x not in ('', '.', '..') for x in relative.split('/')), 'source_scope')
    require(relative.startswith('www/shop/lib/') and relative.count('/') == 3, 'source_library_scope')
    expected = ROOTS[prefix].joinpath(*relative.split('/'))
    path = Path(row['source_path'])
    require(path == expected and path.is_absolute(), 'source_mapping')
    for item in (path, *path.parents):
        st = item.lstat()
        require(not stat.S_ISLNK(st.st_mode) and not getattr(st, 'st_file_attributes', 0) & 0x400,
                'source_reparse')
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_size < 200000, 'source_type_or_size')
    require((before.st_size, str(before.st_mtime_ns)) == (row['size_bytes'], row['mtime_ns']),
            'source_metadata_changed')
    with path.open('rb') as f:
        opened = os.fstat(f.fileno())
        require(stat.S_ISREG(opened.st_mode) and identity(opened)[:4] == identity(before)[:4], 'source_open_race')
        raw = f.read(200001)
        finished = os.fstat(f.fileno())
        require(stat.S_ISREG(finished.st_mode) and identity(finished)[:4] == identity(before)[:4], 'source_read_race')
    require(identity(path.lstat()) == identity(before), 'source_path_race')
    require((len(raw), sha(raw), blob(raw)) == (row['size_bytes'], row['sha256'], row['git_blob_sha1']),
            'source_hash_changed')
    return raw, identity(before)


def multiset(rows):
    return collections.Counter(canonical(row) for row in rows)


def word(token):
    return token.value.lower() if token.kind == 'identifier' else None


def global_indexes(model):
    result, i = [], 0
    while i < len(model.tokens):
        result.append(i)
        if model.tokens[i].value == '{':
            i = model.pairs[i] + 1
        else:
            i += 1
    return result


def split_clauses(tokens):
    clauses, current, depth = [], [], 0
    for t in tokens:
        if t.value == ',' and depth == 0:
            clauses.append(current)
            current = []
        else:
            current.append(t)
            depth += (t.value == '{') - (t.value == '}')
    if current:
        clauses.append(current)
    return clauses


def parse_use_clause(ts, prefix='', default_kind='class'):
    require(bool(ts), 'empty_use_clause')
    kind = default_kind
    if word(ts[0]) in {'function', 'const'}:
        kind, ts = word(ts[0]), ts[1:]
    require(bool(ts), 'empty_use_target')
    if any(t.value == '{' for t in ts):
        require(len(ts) >= 4 and ts[0].kind == 'identifier' and ts[1].value == '{'
                and ts[-1].value == '}', 'unsupported_group_use')
        group_prefix = ts[0].value.lstrip('\\').rstrip('\\') + '\\'
        require(NAME.fullmatch(group_prefix.rstrip('\\')), 'invalid_group_use_name')
        result = []
        for clause in split_clauses(ts[2:-1]):
            result.extend(parse_use_clause(clause, prefix + group_prefix, kind))
        return result
    require(len(ts) in {1, 3} and ts[0].kind == 'identifier', 'unsupported_use_clause')
    target = (prefix + ts[0].value.lstrip('\\')).rstrip('\\')
    require(NAME.fullmatch(target), 'invalid_use_name')
    if len(ts) == 3:
        require(word(ts[1]) == 'as' and ts[2].kind == 'identifier' and '\\' not in ts[2].value,
                'unsupported_use_alias')
        alias = ts[2].value
    else:
        alias = target.rsplit('\\', 1)[-1]
    return [(kind, alias.casefold(), target.casefold())]


def namespace_context(model):
    ts, globals_ = model.tokens, set(global_indexes(model))
    declarations = [i for i in globals_ if word(ts[i]) == 'namespace']
    # Supported input grammar is one ordinary semicolon namespace per file.
    # Braced/multiple namespaces remain unresolved rather than guessed.
    require(len(declarations) <= 1, 'multiple_namespaces_not_supported')
    namespace = ''
    if declarations:
        i = declarations[0]
        require(i + 2 < len(ts) and ts[i + 1].kind == 'identifier' and ts[i + 2].value == ';'
                and NAME.fullmatch(ts[i + 1].value), 'unsupported_namespace_shape')
        namespace = ts[i + 1].value.casefold()
        require(all(c['start'] > i + 2 for c in model.classes), 'class_before_namespace')
    imports = {'class': {}, 'function': {}, 'const': {}}
    import_count = 0
    for i in sorted(globals_):
        if word(ts[i]) != 'use' or i + 1 >= len(ts) or ts[i + 1].value == '(':
            continue
        end = next((j for j in range(i + 1, len(ts)) if ts[j].value == ';'), None)
        require(end is not None, 'unterminated_use_clause')
        for clause in split_clauses(ts[i + 1:end]):
            for kind, alias, target in parse_use_clause(clause):
                require(alias not in imports[kind], 'duplicate_use_alias')
                imports[kind][alias] = target
                import_count += 1
    return {'namespace': namespace, 'imports': imports, 'import_count': import_count,
            'namespace_declaration_token': declarations[0] if declarations else None}


def class_name(model, ctx, class_record):
    short = model.tokens[class_record['name_index']].value.casefold()
    return (ctx['namespace'] + '\\' if ctx['namespace'] else '') + short


def containing_class(model, index):
    candidates = [c for c in model.classes if c['body'] < index < c['end']]
    return min(candidates, key=lambda c: c['end'] - c['start']) if candidates else None


def resolve_receiver(model, ctx, index):
    ts = model.tokens
    require(index >= 2 and ts[index - 1].value == '::' and ts[index - 2].kind == 'identifier',
            'not_static_call')
    raw = ts[index - 2].value
    receiver = raw.casefold()
    if receiver == 'self':
        cls = containing_class(model, index)
        require(cls is not None, 'self_outside_class')
        return class_name(model, ctx, cls), 'self_declaring_class'
    if receiver in {'parent', 'static'} or raw.startswith('$'):
        return None, 'late_or_dynamic_receiver_not_resolved'
    require(NAME.fullmatch(raw.lstrip('\\')), 'unsupported_receiver_name')
    if raw.startswith('\\'):
        return receiver.lstrip('\\'), 'fully_qualified_class'
    if receiver.startswith('namespace\\'):
        rest = receiver[len('namespace\\'):]
        return (ctx['namespace'] + '\\' if ctx['namespace'] else '') + rest, 'namespace_relative_class'
    parts = receiver.split('\\')
    if parts[0] in ctx['imports']['class']:
        return ctx['imports']['class'][parts[0]] + ('\\' + '\\'.join(parts[1:]) if len(parts) > 1 else ''), 'class_import_alias'
    return (ctx['namespace'] + '\\' if ctx['namespace'] else '') + receiver, 'current_namespace_class'


def static_link(source_hash, index, models, contexts):
    model, ctx = models[source_hash], contexts[source_hash]
    try:
        receiver, form = resolve_receiver(model, ctx, index)
    except ValueError as exc:
        return {'call_token_index': index, 'static_declaration_resolved': False, 'reason': str(exc)}
    method = model.tokens[index].value.casefold()
    matches = []
    for digest, target in models.items():
        for f in target.functions:
            owner = f['owner']
            if owner is None or f['nested_named_function']:
                continue
            if class_name(target, contexts[digest], owner) == receiver and target.tokens[f['name_index']].value.casefold() == method:
                matches.append((digest, f))
    same = containing_class(model, index)
    same_fqn = class_name(model, ctx, same) if same else None
    exact = len(matches) == 1 and 'static' in matches[0][1]['modifiers']
    if exact and 'private' in matches[0][1]['modifiers']:
        exact = receiver == same_fqn
    return {'call_token_index': index, 'receiver_form': form,
            'receiver_identifier_spelling': model.tokens[index - 2].value,
            'method_identifier_spelling': model.tokens[index].value,
            'resolved_class_name': receiver, 'candidate_count': len(matches),
            'static_declaration_resolved': exact,
            'target_sha256': matches[0][0] if len(matches) == 1 else None,
            'target_declaration_token': matches[0][1]['name_index'] if len(matches) == 1 else None,
            'target_function_start': matches[0][1]['start'] if len(matches) == 1 else None,
            'target_function_end': matches[0][1]['end'] if len(matches) == 1 else None,
            'proof_scope': 'pinned_source_static_name_resolution',
            'runtime_autoload_or_global_program_binding_claimed': False}


def compact_token(model, i):
    t = model.tokens[i]
    base = model.token(i)
    row = {'i': i, 'line': base['line'], 'offset': t.start, 'kind': t.kind}
    if t.kind == 'identifier':
        require(re.fullmatch(r'[A-Za-z_$\\\x80-\uffff][A-Za-z0-9_$\\\x80-\uffff]{0,180}', t.value),
                'unsupported_identifier_spelling')
        row.update({'name': t.value, 'id': base['identifier_id']})
        if base.get('keyword'):
            row['keyword'] = base['keyword']
        if base.get('fixed_call_spelling_role'):
            row['call_role'] = base['fixed_call_spelling_role']
    elif t.kind == 'symbol':
        row['symbol'] = base['symbol']
    elif t.kind == 'number':
        row['number'] = base['numeric_metadata']
    else:
        v = base['literal_metadata']
        row['literal'] = {k: v[k] for k in ('chars', 'empty', 'escape_present', 'interpolation_marker_present',
                                           'identifier_grammar', 'fixed_public_field_spelling_role')}
    return row


def compact_interval(model, start, end):
    require(0 <= start <= end <= len(model.tokens) and end - start <= 5000, 'view_interval_budget')
    return {'start': start, 'end': end, 'complete': True,
            'tokens': [compact_token(model, i) for i in range(start, end)]}


def short_method(model, method):
    record = model.method_record(method)
    record.pop('complete_function_tokens')
    record['complete_tokens'] = compact_interval(model, method['start'], method['end'])
    return record


def parameter_uses(model, method, ordinal):
    args = model.v3['_arguments'](model.tokens, method['parameters_open'], model.pairs)
    require(1 <= ordinal <= len(args), 'parameter_ordinal')
    left, right = args[ordinal - 1]
    names = [t.value for t in model.tokens[left:right] if t.kind == 'identifier' and t.value.startswith('$')]
    require(len(names) == 1, 'parameter_shape')
    return names[0], [i for i in range(method['body'] + 1, method['end'] - 1)
                      if model.tokens[i].kind == 'identifier' and model.tokens[i].value == names[0]]


def ui_constructor_fact(model):
    f = next(x for x in model.functions if x['name_index'] == 205)
    require('private' in f['modifiers'] and 'static' in f['modifiers'], 'ui_constructor_modifiers')
    fields = ['label', 'ph', 'tip', 'req', 're']
    expected = ['{', 'return', '[']
    param_facts = []
    for ordinal, field in enumerate(fields, 1):
        param, uses = parameter_uses(model, f, ordinal)
        expected.extend([('literal', field), '=>', param])
        if ordinal < len(fields):
            expected.append(',')
        param_facts.append({'argument_ordinal': ordinal, 'fixed_ui_field': field,
                            'parameter_body_use_tokens': uses, 'body_uses_complete': True})
    expected.extend([']', ';', '}'])
    actual = model.tokens[f['body']:f['end']]
    require(len(actual) == len(expected), 'ui_constructor_body_length')
    for t, e in zip(actual, expected):
        require(t.kind == 'string' and model.v3['_unquote'](t) == e[1] if isinstance(e, tuple)
                else t.value == e, 'ui_constructor_body_shape')
    require(all(len(x['parameter_body_use_tokens']) == 1 for x in param_facts), 'ui_constructor_use_count')
    return {'declaration_token': 205, 'body_is_only_ui_metadata_array_return': True,
            'parameters': param_facts, 'complete_tokens': compact_interval(model, f['start'], f['end'])}


def ui_defaults_fact(model, models, contexts):
    f = next(x for x in model.functions if x['name_index'] == 313)
    call = 427
    args = model.v3['_arguments'](model.tokens, call + 1, model.pairs)
    link = static_link(CONNECTIONS, call, models, contexts)
    rows = []
    for ordinal, expected_anchor, call_ordinal in [(8, 343, 1), (9, 348, 2)]:
        name, uses = parameter_uses(model, f, ordinal)
        param_bounds = model.v3['_arguments'](model.tokens, f['parameters_open'], model.pairs)[ordinal - 1]
        require(model.tokens[expected_anchor].kind == 'string' and param_bounds[1] == expected_anchor + 1
                and model.tokens[expected_anchor - 1].value == '=', 'ui_default_anchor')
        actual_arg = args[call_ordinal - 1]
        require(actual_arg[1] == actual_arg[0] + 1 and model.tokens[actual_arg[0]].value == name
                and uses == [actual_arg[0]], 'ui_default_parameter_use')
        rows.append({'default_anchor': expected_anchor, 'parameter_ordinal': ordinal, 'complete_use_tokens': uses,
                     'only_use_is_constructor_argument': call_ordinal,
                     'field_role': ['label', 'ph'][call_ordinal - 1]})
    return {'source_function_declaration': 313, 'constructor_call': call, 'link': link, 'defaults': rows}


def exact_select_fact(model):
    t = model.tokens[5670]
    require(t.kind == 'string', 'sql_anchor')
    st, comments, errors = model.v3['_lex'](model.v3['_unquote'](t), sql=True, js=False)
    pattern = ['select', None, ',', None, 'from', None, 'where', None, '=', '?']
    ok = not errors and not comments and len(st) == len(pattern)
    if ok:
        for token, expected in zip(st, pattern):
            if expected is None:
                ok = ok and token.kind == 'identifier' and bool(NAME.fullmatch(token.value))
            else:
                ok = ok and token.value.casefold() == expected
    method = next(x for x in model.functions if x['name_index'] == 5653)
    first, uses1 = parameter_uses(model, method, 1)
    second, uses2 = parameter_uses(model, method, 2)
    args = model.v3['_arguments'](model.tokens, 5669, model.pairs)
    first_parameter_is_only_query_binding = (args == [(5670, 5671), (5672, 5675)]
                                            and [x.value for x in model.tokens[5672:5675]] == ['[', first, ']']
                                            and uses1 == [5673])
    second_parameter_is_only_result_subscript = (uses2 == [5712] and model.tokens[5711].value == '['
                                                 and model.tokens[5712].value == second
                                                 and model.tokens[5713].value == ']')
    return {'query_anchor': 5670, 'exact_select_columns_from_table_where_identifier_placeholder': ok,
            'query_executed': False, 'first_parameter_only_query_bind_value': first_parameter_is_only_query_binding,
            'second_parameter_only_result_subscript': second_parameter_is_only_result_subscript,
            'function_declaration_token': 5653, 'complete_getter_tokens': compact_interval(model, method['start'], method['end'])}


def offset_fact(model, anchor, call):
    ts = model.tokens
    args = model.v3['_arguments'](ts, call + 1, model.pairs)
    named = ts[call].kind == 'identifier' and ts[call].value.casefold().lstrip('\\') == 'substr'
    whole = len(args) == 3 and args[1] == (anchor, anchor + 1)
    return {'anchor': anchor, 'call_token': call, 'function_is_spelled_substr': named,
            'whole_second_argument': whole, 'numeric_zero': ts[anchor].kind == 'number' and ts[anchor].value == '0',
            'role': 'substring_offset', 'complete_tokens': compact_interval(model, call, model.pairs[call + 1] + 1)}


def run_fixtures(probe, v3):
    Model = probe['Model']
    cases = [
        (b'<?php namespace A; class C { private static function f($x){return $x;} public static function g(){return self::f("x");} }', None, True),
        (b'<?php namespace B; use A\\C as Q; class D {function x(){return Q::f("x");}}', b'<?php namespace A; class C {public static function f($x){return $x;}}', True),
        (b'<?php namespace B; class D {function x(){return C::f("x");}}', b'<?php namespace A; class C {public static function f($x){return $x;}}', False),
        (b'<?php namespace B; class D {function x(){return \\A\\C::f("x");}}', b'<?php namespace A; class C {public static function f($x){return $x;}}', True),
        (b'<?php namespace A; class C {public static function f($x){return $x;} public static function g(){return static::f("x");}}', None, False),
        (b'<?php namespace B; use A\\{C as Q}; class D {function x(){return Q::f("x");}}', b'<?php namespace A; class C {public static function f($x){return $x;}}', True),
        (b'<?php namespace B; use function A\\f; class D {function x(){return C::f("x");}}', b'<?php namespace A; class C {public static function f($x){return $x;}}', False),
        (b'<?php namespace B; use A\\C; class D {function x(){return C::f("x");}}', b'<?php namespace A; class C {private static function f($x){return $x;}}', False),
    ]
    for source, target, expected in cases:
        models = {'source': Model(source, v3)}
        if target is not None:
            models['target'] = Model(target, v3)
        contexts = {h: namespace_context(m) for h, m in models.items()}
        index = next(i for i, t in enumerate(models['source'].tokens)
                     if t.value == 'f' and i > 0 and models['source'].tokens[i - 1].value == '::')
        require(static_link('source', index, models, contexts)['static_declaration_resolved'] == expected,
                'namespace_fixture_failed')
    return {'passed': len(cases), 'failed': 0, 'project_source_used': False}


def analyze(contents, representatives, specs, probe, v3):
    models = {h: probe['Model'](raw, v3) for h, raw in contents.items()}
    contexts = {h: namespace_context(m) for h, m in models.items()}
    calls = []
    for request in specs['calls']:
        digest, index = request['source_sha256'], request['call_token_index']
        model = models[digest]
        args = v3['_arguments'](model.tokens, index + 1, model.pairs)
        require(args == [(x['start'], x['end']) for x in request['argument_bounds']], 'request_arguments_changed')
        for anchor in request['anchors']:
            require(model.tokens[anchor['token_index']].start == anchor['char_offset'], 'request_anchor_changed')
        calls.append({'source_sha256': digest, 'request_id': request['request_id'],
                      'anchor_findings': request['anchors'], **static_link(digest, index, models, contexts)})
    key_model = models[KEYS]
    key_functions = [short_method(key_model, f) for f in key_model.functions if not f['nested_named_function']]
    key_internal_calls = []
    for i, t in enumerate(key_model.tokens):
        if t.kind == 'identifier' and i >= 2 and i + 1 < len(key_model.tokens) and key_model.tokens[i - 1].value == '::' and key_model.tokens[i + 1].value == '(':
            key_internal_calls.append(static_link(KEYS, i, models, contexts))
    context_facts = {}
    for digest, ctx in contexts.items():
        m = models[digest]
        context_facts[digest] = {'namespace_name': ctx['namespace'],
            'namespace_declaration_token': ctx['namespace_declaration_token'],
            'imports': ctx['imports'], 'import_count': ctx['import_count'],
            'classes': [{'declaration_token': c['start'], 'name': class_name(m, ctx, c)} for c in m.classes],
            'source_sha256': digest, 'braced_or_multiple_namespaces': False}
    c = models[CONNECTIONS]
    return {'context_facts': context_facts, 'calls': calls,
            'keys_complete_function_views': key_functions, 'keys_internal_static_calls': key_internal_calls,
            'ui_constructor': ui_constructor_fact(c), 'ui_defaults': ui_defaults_fact(c, models, contexts),
            'connection_query_and_getter': exact_select_fact(c),
            'offsets': {IMG: [offset_fact(models[IMG], 3045, 3034), offset_fact(models[IMG], 3533, 3522)],
                        SELLER: [offset_fact(models[SELLER], 4936, 4932)],
                        CONNECTIONS: [offset_fact(c, 7696, 7692)]},
            'connection_key_calls': [short_method(c, next(f for f in c.functions if f['name_index'] == i)) for i in (4991, 7674)],
            'registry_expression': {'start': 671, 'end': 4793,
                'complete_literal_array_tokens': compact_interval(c, 671, 4793),
                'other_dynamic_includes_not_read_or_executed': True},
            'automatic_allowance_created': False, 'all_original_holds_retained': True,
            'runtime_whole_program_binding_claimed': False, 'source_literals_and_comments_output': False}


def main():
    require(os.name == 'nt' and os.environ.get('CLOUD_AGENT_STREAM_ID') == 'main'
            and os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
            and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'runtime_context')
    inp, out = Path(os.environ['CLOUD_AGENT_INPUT_DIR']), Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    scanner = (inp / 'scan_secrets_v3.py').read_bytes()
    require(sha(scanner) == V3_SHA, 'frozen_scanner_hash')
    v3 = {'__name__': 'frozen_v3_getter_followup'}
    exec(compile(scanner, 'scan_secrets_v3.py', 'exec'), v3)
    probe_raw = (inp / 'php_getter_metadata_probe.py').read_bytes()
    require(sha(probe_raw) == PROBE_SHA256, 'frozen_probe_hash')
    probe = {'__name__': 'frozen_getter_model'}
    exec(compile(probe_raw, 'php_getter_metadata_probe.py', 'exec'), probe)
    records_raw = (inp / 'getter_followup_records.json').read_bytes()
    specs_raw = (inp / 'getter_followup_spec.json').read_bytes()
    require(sha(records_raw) == RECORDS_SHA256 and sha(specs_raw) == SPECS_SHA256, 'input_pin_changed')
    records, specs = json.loads(records_raw), json.loads(specs_raw)
    require(len(records) == 21 and len({r['repository_path'] for r in records}) == 21
            and len({r['sha256'] for r in records}) == 7
            and sorted({r['sha256'] for r in records}) == sorted(specs['source_sha256s']), 'input_scope_changed')
    require({r['repository_path'].split('/')[-1] for r in records}
            == {'Address.php', 'Connections.php', 'Geo.php', 'ImgMod.php', 'Keys.php', 'Logistics.php', 'SellerControllers.php'},
            'input_filenames_changed')
    fixtures = run_fixtures(probe, v3)
    contents, representatives, states, aliases, findings_by_sha = {}, {}, {}, [], {}
    for row in records:
        raw, state = checked_read(row)
        found = v3['scan_secrets_v3'](row['repository_path'], raw)
        require(multiset(found) == multiset(row['prior_findings']), 'full_frozen_findings_changed')
        contents.setdefault(row['sha256'], raw)
        representatives.setdefault(row['sha256'], row)
        findings_by_sha.setdefault(row['sha256'], found)
        states[row['repository_path']] = state
        aliases.append({k: row[k] for k in ('repository_path', 'source_path', 'size_bytes', 'mtime_ns', 'sha256', 'git_blob_sha1')})
    facts = analyze(contents, representatives, specs, probe, v3)
    for row in records:
        raw, state = checked_read(row)
        require(state == states[row['repository_path']] and raw == contents[row['sha256']], 'source_changed_after_analysis')
    report = {'schema': 'online-store-getter-followup-readonly/v1', 'job_id': os.environ['CLOUD_AGENT_JOB_ID'],
              'status': 'completed_readonly_holds_retained', 'source_paths_verified_before': 21,
              'source_paths_verified_after': 21, 'aliases': aliases,
              'source_facts': facts, 'self_tests': fixtures, 'original_full_v3_findings_by_sha': findings_by_sha,
              'all_full_finding_multisets_preserved': True, 'only_same_21_source_paths_read': True,
              'source_modified': False, 'project_executed': False, 'target_written': False,
              'network_operations': 0, 'protected_configs_opened': False, 'source_payload_output': False,
              'source_literals_or_comments_output': False, 'all_original_holds_retained': True, 'transfer_allowed': False}
    data = canonical(report)
    require(len(data) < 1500000, 'metadata_output_budget')
    text = data.decode('utf-8')
    fragments = [text[i:i + 45000] for i in range(0, len(text), 45000)]
    output_files = []
    for i, fragment in enumerate(fragments, 1):
        name = 'getter_followup_facts_' + str(i).zfill(3) + '.json'
        content = canonical({'schema': 'online-store-getter-followup-fragment/v1', 'fragment_index': i,
                             'fragment_count': len(fragments), 'logical_canonical_sha256': sha(data),
                             'logical_canonical_size_bytes': len(data), 'content_fragment_utf8': fragment,
                             'source_payload_output': False}) + b'\n'
        with (out / name).open('xb') as f:
            f.write(content)
        output_files.append({'name': name, 'size_bytes': len(content), 'sha256': sha(content)})
    summary = {'schema': report['schema'], 'status': report['status'], 'job_id': report['job_id'],
               'source_paths_verified_before': 21, 'source_paths_verified_after': 21,
               'self_tests': fixtures, 'logical_canonical_sha256': sha(data),
               'logical_canonical_size_bytes': len(data), 'metadata_files': output_files,
               'all_full_finding_multisets_preserved': True, 'all_original_holds_retained': True,
               'source_modified': False, 'target_written': False, 'project_executed': False,
               'source_payload_output': False, 'transfer_allowed': False}
    with (out / 'getter_followup_summary.json').open('xb') as f:
        f.write(canonical(summary) + b'\n')
    print(json.dumps({k: summary[k] for k in ('status', 'source_paths_verified_after', 'logical_canonical_sha256',
                                           'logical_canonical_size_bytes', 'self_tests')}))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_]{1,80}', str(exc)) else 'probe_failed'
        print(json.dumps({'status': 'failed', 'code': code, 'type': type(exc).__name__}))
        raise RuntimeError('getter_followup_readonly_failed') from None
