"""Value-free syntax and exact private-name links for admitted PHP sources.

The project is never executed.  This module does not read files or make any
admission decision.  Private class/method names are compared only in memory;
the output contains positions, anonymous IDs and fixed public syntax roles.
"""
import bisect
import collections
import hashlib
import json
import re

MAX_SOURCE_TOKENS = 20000
MAX_INTERVAL_TOKENS = 5000
MAX_OUTPUT_TOKENS = 16000
KEYWORDS = frozenset('php class final abstract extends implements interface trait function public protected private static self parent return if else elseif switch case default break continue try catch finally throw new null true false array string int bool float mixed void callable iterable object const namespace use as foreach for while do isset empty unset echo print yield from match fn clone instanceof and or xor'.split())
SYMBOLS = frozenset('! != !== % %= & && &= ( ) * ** *= + ++ += , - -- -= -> . ... .= / /= : :: ; < << <<= <= <=> = == === => > >= >> >>= ? ?? ??= @ [ ] ^ ^= { | || |= } ~ ?->'.split())
PUBLIC_CALLS = {
    'getenv': 'environment_lookup', 'hash_hmac': 'hmac', 'hash': 'digest',
    'hash_equals': 'constant_time_compare', 'substr': 'string_slice',
    'strlen': 'string_length', 'str_pad': 'string_padding', 'trim': 'string_trim',
    'strtolower': 'lowercase_conversion', 'strtoupper': 'uppercase_conversion',
    'str_replace': 'string_replace', 'str_starts_with': 'prefix_test',
    'preg_match': 'pattern_match', 'preg_replace': 'pattern_replace',
    'random_bytes': 'random_bytes', 'random_int': 'random_integer',
    'bin2hex': 'hex_encode', 'hex2bin': 'hex_decode', 'base64_encode': 'base64_encode',
    'base64_decode': 'base64_decode', 'json_encode': 'json_encode', 'json_decode': 'json_decode',
    'sodium_crypto_secretbox': 'secretbox_encrypt', 'sodium_crypto_secretbox_open': 'secretbox_decrypt',
    'file_get_contents': 'file_read_call', 'file_put_contents': 'file_write_call',
    'is_file': 'file_type_call', 'file_exists': 'file_exists_call',
    'apcu_fetch': 'cache_fetch', 'apcu_store': 'cache_store', 'apcu_delete': 'cache_delete',
    'class_alias': 'class_alias_call', 'eval': 'dynamic_evaluation',
    'extract': 'symbol_table_write', 'parse_str': 'query_parser',
}
PUBLIC_FIELD_ROLES = {
    'label': 'ui_label_property', 'title': 'ui_title_property',
    'ph': 'ui_placeholder_short_property', 'placeholder': 'ui_placeholder_property',
    'tip': 'ui_tip_property', 'hint': 'ui_hint_property', 'help': 'ui_help_property',
    'req': 'ui_required_short_property', 'required': 'ui_required_property',
    're': 'ui_pattern_short_property', 'pattern': 'ui_pattern_property',
    'type': 'type_property', 'name': 'name_property', 'id': 'identifier_property',
    'fields': 'fields_property', 'options': 'options_property',
    'secret': 'secret_property', 'secrets': 'secrets_property',
    'value': 'value_property', 'default': 'default_property',
    'fallback': 'fallback_property', 'key': 'key_property', 'code': 'code_property',
}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def findings_equal(left, right):
    def item(row):
        return canonical({k: v for k, v in row.items() if k != 'path'})
    return collections.Counter(map(item, left)) == collections.Counter(map(item, right))


class Model:
    def __init__(self, raw, v3):
        self.v3 = v3
        self.text = v3['_decode'](raw)
        require(self.text is not None and '<<<' not in self.text and '?>' not in self.text,
                'getter_unsupported_php_text_shape')
        self.tokens, self.comments, errors = v3['_lex'](self.text)
        require(not errors and len(self.tokens) <= MAX_SOURCE_TOKENS, 'getter_lexical_error_or_budget')
        self.pairs = v3['_pairs'](self.tokens)
        require(all(i in self.pairs for i, t in enumerate(self.tokens)
                    if t.kind == 'symbol' and t.value in {'(', ')', '[', ']', '{', '}'}),
                'getter_unpaired_delimiter')
        self.starts = [0] + [m.end() for m in re.finditer('\n', self.text)]
        self.ids, self.rendered = {}, 0
        for t in self.tokens:
            if t.kind == 'identifier' and t.value not in self.ids:
                self.ids[t.value] = len(self.ids) + 1
        self.classes, self.functions = [], []
        for i, t in enumerate(self.tokens):
            if t.kind != 'identifier' or t.value.lower() != 'class' or i and self.tokens[i - 1].value == '::':
                continue
            if i + 1 >= len(self.tokens) or self.tokens[i + 1].kind != 'identifier':
                continue
            opening = next((j for j in range(i + 2, min(len(self.tokens), i + 32))
                            if self.tokens[j].value in {'{', ';'}), None)
            require(opening is not None and self.tokens[opening].value == '{' and opening in self.pairs,
                    'getter_class_header_unresolved')
            outer_braces = [j for j, item in enumerate(self.tokens[:i])
                            if item.value == '{' and self.pairs.get(j, -1) > i]
            self.classes.append({'start': i, 'name_index': i + 1, 'body': opening,
                                 'end': self.pairs[opening] + 1, 'global_declaration': not outer_braces})
        for i, t in enumerate(self.tokens):
            if t.kind != 'identifier' or t.value.lower() != 'function':
                continue
            named = i + 1
            if named < len(self.tokens) and self.tokens[named].value == '&':
                named += 1
            if named + 1 >= len(self.tokens) or self.tokens[named].kind != 'identifier' or self.tokens[named + 1].value != '(':
                continue  # Anonymous functions remain visible in complete token intervals.
            closing = self.pairs[named + 1]
            opening = next((j for j in range(closing + 1, min(len(self.tokens), closing + 32))
                            if self.tokens[j].value in {'{', ';'}), None)
            require(opening is not None, 'getter_function_header_unresolved')
            if self.tokens[opening].value == ';':
                continue
            require(opening in self.pairs, 'getter_function_body_unresolved')
            owner = [c for c in self.classes if c['body'] < i < c['end']]
            owner = min(owner, key=lambda c: c['end'] - c['start']) if owner else None
            mods, cursor = [], i - 1
            while cursor >= 0 and self.tokens[cursor].kind == 'identifier' and self.tokens[cursor].value.lower() in {
                    'public', 'protected', 'private', 'final', 'static', 'abstract'}:
                mods.append(self.tokens[cursor].value.lower())
                cursor -= 1
            self.functions.append({'start': i, 'name_index': named, 'parameters_open': named + 1,
                'parameters_close': closing, 'body': opening, 'end': self.pairs[opening] + 1,
                'owner': owner, 'modifiers': sorted(mods)})
        for f in self.functions:
            f['nested_named_function'] = any(o['body'] < f['start'] < o['end'] for o in self.functions if o is not f)

    def position(self, index):
        t = self.tokens[index]
        line = bisect.bisect_right(self.starts, t.start)
        return {'token_index': index, 'char_offset': t.start, 'end_char': t.end,
                'line': line, 'column': t.start - self.starts[line - 1] + 1}

    def token(self, index):
        t = self.tokens[index]
        row = {**self.position(index), 'kind': t.kind}
        if t.kind == 'identifier':
            row['identifier_id'] = self.ids[t.value]
            row['variable_syntax'] = t.value.startswith('$')
            row['sensitive_name_class'] = self.v3['_classify'](t.value)
            word = t.value.lower()
            if word in KEYWORDS:
                row['keyword'] = word
            if word.lstrip('\\') in PUBLIC_CALLS and index + 1 < len(self.tokens) and self.tokens[index + 1].value == '(':
                row['fixed_call_spelling_role'] = PUBLIC_CALLS[word.lstrip('\\')]
        elif t.kind == 'symbol':
            row['symbol'] = t.value if t.value in SYMBOLS else 'other_symbol'
        elif t.kind == 'number':
            row['numeric_metadata'] = {'chars': len(t.value), 'decimal_integer': bool(re.fullmatch('[0-9]+', t.value)),
                                       'zero': t.value == '0', 'one': t.value == '1', 'value_output': False}
        elif t.kind == 'string':
            value = self.v3['_unquote'](t)
            row['literal_metadata'] = {
                'chars': len(value), 'empty': not value, 'escape_present': '\\' in t.value,
                'interpolation_marker_present': t.value.startswith(('"', '`')) and '$' in t.value,
                'name_like_sensitive_class': self.v3['_classify'](value),
                'identifier_grammar': bool(re.fullmatch('[A-Za-z_][A-Za-z0-9_.-]{0,127}', value)),
                'fixed_public_field_spelling_role': PUBLIC_FIELD_ROLES.get(value),
                'values_or_individual_hashes_output': False}
        else:
            require(False, 'getter_unexpected_token_kind')
        return row

    def interval(self, left, right):
        require(0 <= left <= right <= len(self.tokens) and right - left <= MAX_INTERVAL_TOKENS,
                'getter_interval_budget')
        require(self.rendered + right - left <= MAX_OUTPUT_TOKENS, 'getter_aggregate_metadata_token_budget')
        self.rendered += right - left
        return {'token_start': left, 'token_end': right, 'token_count': right - left,
                'tokens': [self.token(i) for i in range(left, right)], 'complete': True,
                'native_php_parser_used': False}

    def expression_end(self, start, limit):
        i = start
        while i < limit:
            t = self.tokens[i]
            if t.value in {',', ';', ')', ']', '}'}:
                return i
            if t.value in {'(', '[', '{'}:
                i = self.pairs[i] + 1
            else:
                i += 1
        return i

    def method_record(self, f):
        args = self.v3['_arguments'](self.tokens, f['parameters_open'], self.pairs)
        params = []
        for ordinal, (left, right) in enumerate(args, 1):
            variables = [i for i in range(left, right)
                         if self.tokens[i].kind == 'identifier' and self.tokens[i].value.startswith('$')]
            require(len(variables) == 1, 'getter_parameter_declaration_unresolved')
            variable = self.tokens[variables[0]].value
            uses = [i for i in range(f['body'] + 1, f['end'] - 1)
                    if self.tokens[i].kind == 'identifier' and self.tokens[i].value == variable]
            params.append({'ordinal': ordinal, 'variable_identifier_id': self.ids[variable],
                'declaration_token_start': left, 'declaration_token_end': right,
                'declaration_variable_token': variables[0], 'body_use_tokens': uses,
                'body_use_count': len(uses), 'body_uses_complete': True,
                'lexical_uses_are_not_control_flow_proof': True})
        nested = [(o['start'], o['end']) for o in self.functions
                  if f['body'] < o['start'] < f['end']]
        returns = []
        for i in range(f['body'] + 1, f['end'] - 1):
            if self.tokens[i].kind == 'identifier' and self.tokens[i].value.lower() == 'return':
                end = self.expression_end(i + 1, f['end'] - 1)
                returns.append({'return_token': i, 'expression_start': i + 1, 'expression_end': end,
                    'nested_named_function': any(a <= i < b for a, b in nested),
                    'control_flow_return_ownership_proven': False})
        return {'declaration_token': f['name_index'], 'function_token_start': f['start'],
            'function_token_end': f['end'], 'body_token_start': f['body'],
            'name_identifier_id': self.ids[self.tokens[f['name_index']].value],
            'modifiers': f['modifiers'], 'nested_named_function': f['nested_named_function'],
            'class_declaration_token': f['owner']['start'] if f['owner'] else None,
            'class_is_global_declaration': f['owner']['global_declaration'] if f['owner'] else False,
            'parameters': params, 'return_statements': returns,
            'complete_function_tokens': self.interval(f['start'], f['end']),
            'runtime_binding_proven': False}

    def binding_constraints(self):
        return {'namespace_declaration_present': any(t.kind == 'identifier' and t.value.lower() == 'namespace'
                                                    for t in self.tokens),
            'class_alias_spelling_present': any(t.kind == 'identifier' and t.value.lower().lstrip('\\') == 'class_alias'
                                               for t in self.tokens),
            'global_import_use_present': any(
                t.kind == 'identifier' and t.value.lower() == 'use'
                and i + 1 < len(self.tokens) and self.tokens[i + 1].value != '('
                and not any(x.value == '{' and self.pairs.get(j, -1) > i
                            for j, x in enumerate(self.tokens[:i]))
                for i, t in enumerate(self.tokens)),
            'dynamic_variable_tokens_present': any(t.kind == 'identifier' and t.value.startswith('$$') for t in self.tokens),
            'dynamic_evaluation_spelling_present': any(t.kind == 'identifier' and t.value.lower().lstrip('\\') in {'eval', 'extract'}
                                                      for t in self.tokens)}


def links_for_call(source, index, targets):
    t = source.tokens
    require(index >= 2 and index + 1 in source.pairs and t[index].kind == 'identifier'
            and t[index + 1].value == '(', 'getter_call_anchor_shape')
    static_syntax = t[index - 1].value == '::' and t[index - 2].kind == 'identifier'
    method = t[index].value.casefold()
    receiver = t[index - 2].value.lstrip('\\').casefold() if static_syntax else None
    links = []
    for target_hash, target in targets.items():
        matches = []
        for f in target.functions:
            c = f['owner']
            if c is None or f['nested_named_function']:
                continue
            class_name = target.tokens[c['name_index']].value.casefold()
            local_receiver = False
            if source is target and receiver == 'self':
                local_receiver = c['body'] < index < c['end']
            if (static_syntax and (receiver == class_name or local_receiver)
                    and method == target.tokens[f['name_index']].value.casefold()):
                matches.append(f)
        constraints = [source.binding_constraints(), target.binding_constraints()]
        lexical_scope_clear = not any(v['namespace_declaration_present'] or v['class_alias_spelling_present']
                                      or v['global_import_use_present'] for v in constraints)
        exact = (len(matches) == 1 and lexical_scope_clear and 'static' in matches[0]['modifiers']
                 and matches[0]['owner']['global_declaration'])
        links.append({'target_sha256': target_hash, 'private_receiver_and_method_equality_match_count': len(matches),
            'lexical_namespace_and_alias_scope_clear': lexical_scope_clear,
            'exact_direct_static_declaration_match': exact,
            'declaration_token': matches[0]['name_index'] if len(matches) == 1 else None,
            'matched_function_token_start': matches[0]['start'] if len(matches) == 1 else None,
            'matched_function_token_end': matches[0]['end'] if len(matches) == 1 else None,
            'target_is_source_file': source is target, 'runtime_binding_proven': False})
    return links


def analyze(contents, representatives, requests, v3):
    models, findings = {}, {}
    for digest, raw in contents.items():
        require(hashlib.sha256(raw).hexdigest() == digest, 'getter_content_hash_changed')
        row = representatives[digest]
        fresh = v3['scan_secrets_v3'](row['repository_path'], raw)
        require(findings_equal(fresh, row['prior_findings']), 'getter_full_v3_multiset_changed')
        findings[digest] = fresh
        models[digest] = Model(raw, v3)
    targets = {h: models[h] for h in requests['target_hashes']}
    selected = collections.defaultdict(set)
    call_facts, interval_facts = [], []
    for request in requests['calls']:
        digest, index = request['source_sha256'], request['call_token_index']
        model = models[digest]
        args = v3['_arguments'](model.tokens, index + 1, model.pairs)
        require(args == [(x['start'], x['end']) for x in request['argument_bounds']], 'getter_argument_bounds_changed')
        anchors = []
        for expected in request['anchors']:
            anchor = expected['token_index']
            require(model.tokens[anchor].start == expected['char_offset'], 'getter_exact_anchor_changed')
            anchors.append({'finding_indexes': expected['finding_indexes'], 'anchor': model.token(anchor),
                'argument_ordinals': [i + 1 for i, (a, b) in enumerate(args) if a <= anchor < b],
                'whole_argument_ordinals': [i + 1 for i, (a, b) in enumerate(args) if (a, b) == (anchor, anchor + 1)]})
        links = links_for_call(model, index, targets)
        for link in links:
            if link['private_receiver_and_method_equality_match_count'] == 1:
                selected[link['target_sha256']].add(link['declaration_token'])
        call_facts.append({'request_id': request['request_id'], 'source_sha256': digest,
            'call_token_index': index, 'argument_count': len(args), 'anchors': anchors,
            'complete_call_tokens': model.interval(max(0, index - 2), model.pairs[index + 1] + 1),
            'private_name_links': links, 'runtime_binding_proven': False})
    for request in requests['intervals']:
        model = models[request['source_sha256']]
        interval_facts.append({'request_id': request['request_id'], 'source_sha256': request['source_sha256'],
            'interval': model.interval(request['token_start'], request['token_end'])})
    for request in requests['definition_positions']:
        model = models[request['source_sha256']]
        if 'declaration_token' in request:
            matches = [f for f in model.functions if f['name_index'] == request['declaration_token']]
            require(len(matches) == 1, 'getter_requested_declaration_changed')
        else:
            matches = [f for f in model.functions if f['start'] == request['function_token_start']]
            require(len(matches) == 1 and matches[0]['end'] == request['function_token_end'],
                    'getter_requested_function_bounds_changed')
        selected[request['source_sha256']].add(matches[0]['name_index'])
    definitions = []
    for digest, indexes in selected.items():
        model = models[digest]
        for index in sorted(indexes):
            matches = [f for f in model.functions if f['name_index'] == index]
            require(len(matches) == 1, 'getter_requested_definition_changed')
            definitions.append({'source_sha256': digest, **model.method_record(matches[0])})
    return {'schema': 'online-store-exact-getter-syntax-facts/v1',
        'source_sha256s': sorted(models), 'original_full_v3_findings_by_sha': findings,
        'all_full_v3_finding_multisets_preserved': True,
        'calls': call_facts, 'definitions': definitions, 'intervals': interval_facts,
        'binding_constraints_by_sha': {h: m.binding_constraints() for h, m in models.items()},
        'rendered_token_count_by_sha': {h: m.rendered for h, m in models.items()},
        'metadata_truncated': False, 'native_php_parser_used': False,
        'project_code_executed': False, 'source_or_literal_values_or_identifiers_output': False,
        'individual_literal_hashes_output': False, 'all_original_holds_retained': True,
        'automatic_allowance_created': False, 'transfer_allowed': False}


def self_test(v3):
    passed = 0
    raw = b'<?php class Fixture { public static function read(string $name, string $field) { $row = Store::row($name); return $row[$field] ?? ""; } }'
    model = Model(raw, v3)
    method = model.functions[0]
    facts = model.method_record(method)
    require(len(facts['parameters']) == 2 and facts['parameters'][1]['body_use_count'] == 1
            and facts['complete_function_tokens']['complete'], 'getter_fixture_parameter_index')
    passed += 1
    caller = Model(b'<?php $key = Fixture::read("SYNTHETIC_PRIVATE_NAME", "SYNTHETIC_PRIVATE_FIELD");', v3)
    call = next(i for i, t in enumerate(caller.tokens) if t.value == 'read')
    link = links_for_call(caller, call, {'fixture': model})[0]
    require(link['exact_direct_static_declaration_match'], 'getter_fixture_direct_link')
    passed += 1
    wrong = Model(b'<?php $key = Other::read("SYNTHETIC_PRIVATE_NAME", "SYNTHETIC_PRIVATE_FIELD");', v3)
    require(not links_for_call(wrong, call, {'fixture': model})[0]['exact_direct_static_declaration_match'], 'getter_fixture_wrong_receiver')
    passed += 1
    namespaced = Model(b'<?php namespace Hidden; $key = Fixture::read("a", "b");', v3)
    ni = next(i for i, t in enumerate(namespaced.tokens) if t.value == 'read')
    require(not links_for_call(namespaced, ni, {'fixture': model})[0]['exact_direct_static_declaration_match'], 'getter_fixture_namespace_hold')
    passed += 1
    duplicate = Model(raw[:-1] + b' public static function read($x) {return $x;} }', v3)
    require(not links_for_call(caller, call, {'fixture': duplicate})[0]['exact_direct_static_declaration_match'], 'getter_fixture_duplicate_hold')
    passed += 1
    unqualified = Model(b'<?php $key = read("a", "b");', v3)
    ui = next(i for i, t in enumerate(unqualified.tokens) if t.value == 'read')
    require(not links_for_call(unqualified, ui, {'fixture': model})[0]['exact_direct_static_declaration_match'], 'getter_fixture_unqualified_hold')
    passed += 1
    fallback = Model(b'<?php class Fixture { public static function read($name, $fallback="PRIVATE_FALLBACK_LITERAL") {return $fallback;} }', v3)
    fr = fallback.method_record(fallback.functions[0])
    require(fr['parameters'][1]['body_use_count'] == 1 and fr['return_statements'][0]['expression_end'] - fr['return_statements'][0]['expression_start'] == 1,
            'getter_fixture_fallback_visible')
    passed += 1
    encoded = canonical({'direct': facts, 'caller': caller.interval(0, len(caller.tokens)), 'fallback': fr})
    require(all(x not in encoded for x in [b'SYNTHETIC_PRIVATE_NAME', b'SYNTHETIC_PRIVATE_FIELD',
            b'PRIVATE_FALLBACK_LITERAL', b'Fixture', b'$name', b'$field', b'$fallback']), 'getter_fixture_privacy')
    passed += 1
    require([t['token_index'] for t in facts['complete_function_tokens']['tokens']]
            == list(range(method['start'], method['end'])), 'getter_fixture_complete_interval')
    passed += 1
    try:
        Model(b'<?php class X { function x() { return [1; } }', v3)
    except ValueError as exc:
        require(str(exc) == 'getter_unpaired_delimiter', 'getter_fixture_unpaired_wrong_error')
    else:
        require(False, 'getter_fixture_unpaired_accepted')
    passed += 1
    return {'passed': passed, 'failed': 0, 'project_source_used': False}
