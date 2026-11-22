"""Exact credential replacement in memory, with metadata-only return values.

This module never reads paths, executes PHP, queries environment values or
publishes bytes. The driver admits exact source hashes and performs native lint.
No scanner rule or finding is waived by this transformation.
"""
import bisect
import collections
import hashlib
import json
import re

FIXED_ENV_NAMES = frozenset(('VS_DB_PASSWORD', 'VS_BACKUP_SHOP_KEY_01', 'VS_BACKUP_SHOP_KEY_02',
    'VS_BACKUP_SHOP_KEY_03', 'VS_ADMIN_BACKUP_KEY_01', 'VS_ADMIN_BACKUP_KEY_02', 'VS_ADMIN_BACKUP_KEY_03'))
PUBLIC_KEY_ROLES = {'shop.pii_key': 'scoped_pii_key_name', 'shop.sign_key': 'scoped_signing_key_name',
                    'shop.mail_key': 'scoped_mail_key_name'}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def header_insertion(text, tokens):
    require(text.startswith('<?php') and len(tokens) > 3
            and [(t.kind, t.value.lower()) for t in tokens[:3]]
                == [('symbol', '<'), ('symbol', '?'), ('identifier', 'php')], 'clean_copy_php_header_unrecognized')
    require('?>' not in text and '<<<' not in text and text.count('<?php') == 1,
            'clean_copy_mixed_php_or_heredoc_unsupported')
    require(not any(t.kind == 'identifier' and t.value.lower() == 'namespace' for t in tokens),
            'clean_copy_namespace_unsupported')
    declares = [i for i, t in enumerate(tokens) if t.kind == 'identifier' and t.value.lower() == 'declare']
    if declares:
        require(declares == [3] and [t.value.lower() for t in tokens[3:10]]
                == ['declare', '(', 'strict_types', '=', '1', ')', ';'], 'clean_copy_declare_structure_unsupported')
        return tokens[9].end, {'strict_types_declare_preserved': True, 'namespace_absent': True,
                              'php_opening_tag_exact': True, 'guard_after_declare': True}
    return 5, {'strict_types_declare_preserved': False, 'namespace_absent': True,
               'php_opening_tag_exact': True, 'guard_after_declare': False}


def guard(env_name, newline):
    require(env_name in FIXED_ENV_NAMES, 'clean_copy_environment_name_not_fixed')
    return ("if (getenv('" + env_name + "') === false || getenv('" + env_name
            + "') === '') { throw new \\RuntimeException('Required environment setting is missing'); }" + newline)


def verify_new_getenv_syntax(clean, env_names, v3):
    text = clean.decode('utf-8-sig')
    tokens, _, errors = v3['_lex'](text, sql=False, js=False)
    require(not errors, 'clean_copy_new_lexer_errors')
    pairs = v3['_pairs'](tokens)
    counts = collections.Counter()
    for index, token in enumerate(tokens):
        if token.kind != 'string':
            continue
        value = v3['_unquote'](token)
        if value not in env_names:
            continue
        require(index >= 2 and tokens[index - 2].kind == 'identifier'
                and tokens[index - 2].value == 'getenv' and tokens[index - 1].value == '('
                and pairs.get(index - 1) == index + 1
                and (index < 3 or tokens[index - 3].value not in {'::', '->', '.'}),
                'clean_copy_environment_name_not_single_getenv_argument')
        counts[value] += 1
    require(dict(counts) == {name: 3 for name in env_names}, 'clean_copy_getenv_occurrence_count_changed')
    return {'all_new_environment_names_only_in_single_argument_getenv_calls': True,
            'calls_per_environment_name': 3, 'environment_name_count': len(env_names),
            'missing_or_empty_guard_added_per_name': True,
            'environment_values_read_by_probe': False, 'native_runtime_configuration_contract_proven': False}


def transform(path, raw, spec, expected_v3, v3, role):
    prefix = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text = raw.decode('utf-8-sig')
    require(prefix + text.encode('utf-8') == raw and v3['_decode'](raw) == text,
            'clean_copy_utf8_offset_mapping_not_exact')
    tokens, comments, errors = v3['_lex'](text, sql=False, js=False)
    require(not errors and len(tokens) < 12000, 'clean_copy_original_lexer_incomplete')
    require(not any(t.kind == 'identifier' and t.value.lower().lstrip('\\') in
                    {'putenv', 'apache_setenv', 'dl'} for t in tokens), 'clean_copy_environment_mutation_syntax')
    token_starts = [t.start for t in tokens]
    lines = [0] + [m.end() for m in re.finditer('\n', text)]
    pairs = v3['_pairs'](tokens)
    found, traced = role['trace_frozen_v3'](path, raw, v3)
    require(collections.Counter(canonical(f) for f in found) == collections.Counter(canonical(f) for f in expected_v3),
            'clean_copy_frozen_v3_findings_changed')
    expected = spec['expected_secret_spans']
    require(len(traced) == len(expected), 'clean_copy_v3_event_scope_changed')
    insertion, header = header_insertion(text, tokens)
    edits, positions, removed, seen = [], [], [], set()
    for item in expected:
        env_name = item['env_name']
        require(env_name in FIXED_ENV_NAMES, 'clean_copy_environment_mapping_changed')
        matches = [event for event in traced if event['expected_finding']['line'] == item['line']
                   and event['expected_finding'].get('literal_length') == item['literal_length']]
        require(len(matches) == 1, 'clean_copy_finding_anchor_not_unique')
        event = matches[0]
        finding, offset = event['expected_finding'], event['char_offset']
        index = bisect.bisect_left(token_starts, offset)
        require(index < len(tokens) and tokens[index].start == offset and index not in seen,
                'clean_copy_finding_not_unique_token_start')
        seen.add(index)
        token = tokens[index]
        line = bisect.bisect_right(lines, token.start)
        column = token.start - lines[line - 1] + 1
        require(token.kind == 'string' and token.value[0] in {'"', "'"}
                and '\\' not in token.value and '$' not in token.value
                and (item['column'] is None or item['column'] == column), 'clean_copy_literal_shape_changed')
        value = v3['_unquote'](token)
        require(len(value) == item['literal_length'] and value.isascii() and len(value) >= 16,
                'clean_copy_credential_literal_length_changed')
        public_key_role = None
        if spec['kind'] == 'demo_seed':
            require(finding['rule'] == 'secret.v3.call_literal' and finding['sink'] == 'pdo'
                    and finding['argument'] == 3 and finding['severity'] == 'block', 'clean_copy_pdo_finding_changed')
            callers = []
            for callee in range(max(0, index - 64), index):
                if (tokens[callee].kind == 'identifier' and tokens[callee].value.lower().lstrip('\\') == 'pdo'
                        and callee > 0 and tokens[callee - 1].value.lower() == 'new'
                        and tokens[callee + 1].value == '('):
                    args = v3['_arguments'](tokens, callee + 1, pairs)
                    if len(args) >= 3 and args[2] == (index, index + 1):
                        callers.append(callee)
            require(len(callers) == 1, 'clean_copy_pdo_third_argument_role_unproven')
            expression_role = 'pdo_constructor_password_argument_three'
        else:
            require(finding['rule'] == 'secret.v3.literal_assignment' and finding['field_class'] == 'key'
                    and finding['severity'] == 'block' and index >= 2
                    and tokens[index - 1].value == '=>' and tokens[index - 2].kind == 'string'
                    and v3['_classify'](v3['_unquote'](tokens[index - 2])) == 'key',
                    'clean_copy_key_array_value_role_unproven')
            public_key_role = PUBLIC_KEY_ROLES.get(v3['_unquote'](tokens[index - 2]))
            expression_role = 'array_value_of_key_class_entry'
        require(index + 1 < len(tokens) and tokens[index + 1].value in {',', ')', ']'},
                'clean_copy_literal_not_whole_value_expression')
        left = len(prefix) + len(text[:token.start].encode('utf-8'))
        right = len(prefix) + len(text[:token.end].encode('utf-8'))
        replacement = ("getenv('" + env_name + "')").encode('ascii')
        require(raw[left:right] == token.value.encode('utf-8'), 'clean_copy_raw_span_mismatch')
        edits.append((left, right, replacement, 'credential_literal_replacement'))
        removed.append(value.encode('utf-8'))
        positions.append({'line': line, 'column': column, 'token_index': index,
            'source_char_start': token.start, 'source_char_end': token.end,
            'source_byte_start': left, 'source_byte_end': right, 'literal_length': len(value),
            'environment_name': env_name, 'source_expression_role': expression_role,
            'known_public_key_role_if_exact': public_key_role,
            'environment_mapping_limit': 'Declared archive export mapping; production configuration consumers are not opened.',
            'exact_frozen_finding_anchor': True, 'whole_value_expression': True,
            'original_literal_or_value_digest_output': False})
    require(len({item['environment_name'] for item in positions}) == len(positions),
            'clean_copy_duplicate_environment_mapping')
    newline = '\r\n' if '\r\n' in text else '\n'
    guards = (newline + ''.join(guard(item['environment_name'], newline) for item in positions)).encode('ascii')
    insertion_byte = len(prefix) + len(text[:insertion].encode('utf-8'))
    require(all(insertion_byte <= a for a, _, _, _ in edits), 'clean_copy_guard_after_secret_use')
    edits.append((insertion_byte, insertion_byte, guards, 'environment_guards'))
    edits.sort(key=lambda edit: (edit[0], edit[1]))
    clean, cursor, inverse = bytearray(), 0, []
    for left, right, replacement, kind in edits:
        require(cursor <= left <= right <= len(raw), 'clean_copy_overlapping_or_invalid_edits')
        clean.extend(raw[cursor:left])
        start = len(clean)
        clean.extend(replacement)
        inverse.append((start, len(clean), raw[left:right]))
        cursor = right
    clean.extend(raw[cursor:])
    clean = bytes(clean)
    reconstructed, cursor = bytearray(), 0
    for left, right, original in inverse:
        reconstructed.extend(clean[cursor:left])
        reconstructed.extend(original)
        cursor = right
    reconstructed.extend(clean[cursor:])
    require(bytes(reconstructed) == raw, 'clean_copy_unrelated_bytes_changed')
    require(not any(value in clean for value in removed), 'clean_copy_removed_material_still_present')
    getenv_syntax = verify_new_getenv_syntax(clean, {item['environment_name'] for item in positions}, v3)
    return clean, {'schema': 'online-store-exact-credential-copy-transform-facts/v1',
        'source_sha256': sha(raw), 'source_git_blob_sha1': blob(raw), 'source_size_bytes': len(raw),
        'export_sha256': sha(clean), 'export_git_blob_sha1': blob(clean), 'export_size_bytes': len(clean),
        'credential_replacement_count': len(positions), 'environment_guard_count': len(positions),
        'replacement_positions': positions, 'guard_source_insertion_char': insertion,
        'guard_source_insertion_byte': insertion_byte, 'guard_bytes_inserted': len(guards),
        'header_facts': header, 'getenv_syntax': getenv_syntax,
        'bom_preserved': bool(prefix), 'utf8_byte_mapping_exact': True,
        'exact_nonreplacement_source_bytes_preserved': True, 'inverse_edit_identity_verified': True,
        'removed_credential_values_absent_from_complete_export': True,
        'original_frozen_v3_findings': found, 'full_frozen_emission_trace_matched': True,
        'source_files_modified': False, 'literal_values_output': False,
        'individual_value_hashes_output': False, 'clean_payload_output_to_queue': False,
        'project_php_executed': False, 'automatic_allowance_created': False, 'transfer_allowed': False}


def self_tests(v3, role):
    password = 'SyntheticOnlyPassword1234'
    assert len(password) == 25
    key = 'a1' * 32
    fixtures = []
    raw = ('<?php\ndeclare(strict_types=1);\n$db = new PDO("fixture", "fixture", "' + password + '");\n').encode()
    fixtures.append((raw, {'kind': 'demo_seed', 'expected_secret_spans': [
        {'line': 3, 'column': None, 'literal_length': len(password), 'env_name': 'VS_DB_PASSWORD'}]}, 1))
    raw = ("<?php\nreturn ['secrets' => [\n'shop.pii_key' => '" + key + "',\n'shop.sign_key' => '" + key
           + "',\n'shop.mail_key' => '" + key + "',\n]];\n").encode()
    fixtures.append((raw, {'kind': 'shop_backup', 'expected_secret_spans': [
        {'line': line, 'column': None, 'literal_length': 64, 'env_name': 'VS_BACKUP_SHOP_KEY_%02d' % index}
        for index, line in enumerate((3, 4, 5), 1)]}, 3))
    first_raw, first_spec, _ = fixtures[0]
    fixtures.append((b'\xef\xbb\xbf' + first_raw.replace(b'\n', b'\r\n'), first_spec, 1))
    for raw, spec, count in fixtures:
        findings = v3['scan_secrets_v3']('fixture.php', raw)
        clean, metadata = transform('fixture.php', raw, spec, findings, v3, role)
        require(metadata['credential_replacement_count'] == count and not v3['scan_secrets_v3']('fixture.php', clean),
                'clean_copy_fixture_postscan_failed')
        report = json.dumps(metadata)
        require(password not in report and key not in report and password.encode() not in clean and key.encode() not in clean,
                'clean_copy_fixture_secret_leak')
    negatives = []
    raw, spec, _ = fixtures[0]
    changed = json.loads(json.dumps(spec));changed['expected_secret_spans'][0]['line'] = 2
    negatives.append((raw, changed, 'clean_copy_finding_anchor_not_unique'))
    negatives.append((raw.replace(b'<?php', b'<?php namespace Example;'), spec, 'clean_copy_namespace_unsupported'))
    negatives.append((raw + ('// ' + password + '\n').encode(), spec, 'clean_copy_removed_material_still_present'))
    escaped = raw.replace(password.encode(), (r'\x41' * len(password)).encode())
    negatives.append((escaped, spec, 'clean_copy_literal_shape_changed'))
    key_raw = ("<?php\n$key = '" + key + "';\n").encode()
    negatives.append((key_raw, {'kind': 'shop_backup', 'expected_secret_spans': [
        {'line': 2, 'column': None, 'literal_length': 64, 'env_name': 'VS_BACKUP_SHOP_KEY_01'}]},
        'clean_copy_key_array_value_role_unproven'))
    for raw, spec, expected_error in negatives:
        try:
            transform('fixture.php', raw, spec, v3['scan_secrets_v3']('fixture.php', raw), v3, role)
        except ValueError as exc:
            require(str(exc) == expected_error, 'clean_copy_fixture_wrong_rejection')
        else:
            raise ValueError('clean_copy_fixture_not_rejected')
    return {'synthetic_cases': len(fixtures) + len(negatives), 'passed': True,
            'source_marker_leak_checks_passed': True, 'unchanged_v3_postscan_passed': True,
            'bom_crlf_and_strict_declare_case_passed': True}
