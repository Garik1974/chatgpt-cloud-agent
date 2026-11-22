"""Pinned read-only facts for two PHP test-counter candidates.

This helper does not clear findings or transfer any source. It exports only
positions, counts and closed-vocabulary predicates, never source strings.
"""
import bisect
import collections
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import stat


FROZEN_V3_SHA256 = 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab'
ROOTS = {
    'КОД ВС интернет магазин': r'C:\Users\igor_\Desktop\КОД ВС интернет магазин',
    'интернет-магазин': r'C:\Users\igor_\Desktop\интернет-магазин',
}
EXACT_CONTENTS = {
    '6dc59c9e0788905b58570f4a58d5d132fac79974f6a872e160119e4f11035140': (17371, 'www/shop/tests/fns_test.php', 17),
    '85f2ae77ac38b3c53fcfbaabc9f10fc1b88566d26f5dcb65262c190308250400': (16053, 'www/shop/tests/identity_test.php', 15),
}
MAX_SOURCE = 64 * 1024
MAX_TOKENS = 20000
MAX_USES = 96
MAX_REPORT = 256 * 1024


def require(condition, code):
    if not condition:
        raise ValueError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()


def counter_facts(raw, v3, expected_line=None):
    """A lexical fact check, with every unknown use retained as unresolved."""
    require(len(raw) <= MAX_SOURCE, 'counter_source_size_limit')
    text = raw.decode('utf-8-sig')
    tokens, comments, errors = v3['_lex'](text, sql=False, js=False)
    require(len(tokens) <= MAX_TOKENS, 'counter_token_budget')
    starts = [0] + [m.end() for m in re.finditer('\n', text)]
    pairs = v3['_pairs'](tokens)
    values = [t.value for t in tokens]
    counter = '$pass'
    uses, errors_safe = [], []
    for name, offset in errors:
        errors_safe.append({'rule': name if re.fullmatch('[a-z_]+', name) else 'other_lexer_error',
                            'line': bisect.bisect_right(starts, offset)})
    call_spans = []
    captures = []
    for i, token in enumerate(tokens):
        if token.kind == 'identifier' and i + 1 < len(tokens) and values[i + 1] == '(' and i + 1 in pairs:
            end = pairs[i + 1]
            name = token.value.lower().lstrip('\\')
            role = 'printf_output' if name in {'printf', 'fprintf'} else 'other_call'
            call_spans.append((i + 1, end, role, name))
            if name == 'use':
                captures.append((i + 1, end))
    initializers = []
    interpolation_uses = []
    for i, token in enumerate(tokens):
        line = bisect.bisect_right(starts, token.start)
        if token.kind == 'identifier' and token.value == counter:
            prev = values[i - 1] if i else ''
            following = values[i + 1:i + 5]
            role = 'unresolved_use'
            if following[:3] == ['=', '0', ';'] and tokens[i + 2].kind == 'number':
                role = 'zero_initializer'
                initializers.append(line)
            elif (following[:3] == ['+', '+', ';'] or i >= 2 and values[i - 2:i] == ['+', '+']
                  and following[:1] == [';']) and not any(left < i < right for left, right, _, _ in call_spans):
                role = 'unit_increment'
            elif (following[:3] == ['+', '=', '1'] and i + 4 < len(tokens) and values[i + 4] == ';'
                  and not any(left < i < right for left, right, _, _ in call_spans)):
                role = 'unit_increment'
            elif prev == '&' and any(left < i < right for left, right in captures):
                role = 'closure_reference_capture'
            elif any(left < i < right and role0 == 'printf_output' for left, right, role0, name in call_spans):
                enclosing = [(left, right, role0) for left, right, role0, name in call_spans if left < i < right]
                if min(enclosing, key=lambda x: x[1] - x[0])[2] == 'printf_output':
                    role = 'numeric_summary_output_candidate'
            else:
                # A direct echo is a known output sink; nested calls stay unresolved.
                j = i - 1
                while j >= 0 and values[j] not in {';', '{', '}'}:
                    if values[j].lower() == 'echo' and not any(left < i < right for left, right, _, _ in call_spans):
                        role = 'numeric_summary_output_candidate'
                        break
                    j -= 1
            uses.append({'line': line, 'token_index': i, 'role': role})
        elif token.kind == 'string' and token.value.startswith('"') and re.search(r'(?<!\\\\)\$pass(?![A-Za-z0-9_])', token.value):
            # Do not expose the string or surrounding identifiers.
            role = 'unresolved_interpolation'
            enclosing = [(left, right, role0) for left, right, role0, _ in call_spans if left < i < right]
            if enclosing and min(enclosing, key=lambda x: x[1] - x[0])[2] == 'printf_output':
                role = 'summary_string_interpolation'
            if not enclosing:
                j = i - 1
                while j >= 0 and values[j] not in {';', '{', '}'}:
                    if values[j].lower() == 'echo':
                        role = 'summary_string_interpolation'
                        break
                    j -= 1
            interpolation_uses.append({'line': line, 'token_index': i, 'role': role})
    all_uses = uses + interpolation_uses
    require(len(all_uses) <= MAX_USES, 'counter_use_budget')
    role_counts = dict(collections.Counter(u['role'] for u in all_uses))
    dynamic_constructs = {
        'variable_variable_tokens': any(t.kind == 'identifier' and t.value.startswith('$$') for t in tokens),
        'dynamic_symbol_table_calls': any(name in {'extract', 'eval', 'parse_str'} for _, _, _, name in call_spans),
        'global_container_reference': any(t.kind == 'identifier' and t.value == '$GLOBALS' for t in tokens),
        'heredoc_marker': '<<<' in text,
        'braced_counter_interpolation': bool(re.search(r'\$\{\s*pass\s*\}', text)),
        'php_close_tag': '?>' in text,
    }
    initializer_exact = len(initializers) == 1 and (expected_line is None or initializers == [expected_line])
    unresolved = sum('unresolved' in u['role'] for u in all_uses)
    # This is a fact check for a static zero value, not a general PHP security proof.
    result = {
        'schema': 'online-store-php-counter-facts/v1',
        'counter_name_matches_fixed_pass_identifier': bool(uses),
        'exact_single_zero_initializer': initializer_exact,
        'unit_increment_count': role_counts.get('unit_increment', 0),
        'use_count': len(all_uses), 'usage_roles': role_counts,
        'uses': all_uses, 'unresolved_use_count': unresolved,
        'dynamic_constructs': dynamic_constructs, 'lexer_errors': errors_safe,
        'complete_token_scan': len(tokens) < MAX_TOKENS and not errors,
        'token_count': len(tokens), 'comment_count': len(comments),
        'test_counter_syntax_predicate': bool(initializer_exact and role_counts.get('unit_increment', 0)
                                               and not unresolved and not errors and not any(dynamic_constructs.values())),
        'runtime_or_dependency_behavior_proven': False,
        'source_text_exported': False, 'literal_values_exported': False,
        'literal_value_hashes_exported': False, 'raw_application_identifiers_exported': False,
        'automatic_allowance_created': False, 'transfer_allowed': False,
        'all_original_holds_retained': True,
    }
    return result


def self_test(v3):
    cases = [
        (b'<?php\n$pass = 0;\n$test = static function () use (&$pass) { $pass++; };\necho "passed $pass";\n', True),
        (b'<?php\n$pass = 0;\n++$pass;\nprintf("%d", $pass);\n', True),
        (b'<?php\n$pass = 0;\n$pass += 1;\necho $pass;\n', True),
        (b'<?php\n$pass = 0;\n$pass++;\nnew PDO("fixture", "fixture", $pass);\n', False),
        (b'<?php\n$pass = "SYNTHETIC_PRIVATE_MARKER";\n$pass++;\n', False),
        (b'<?php\n$pass = 0;\n$pass++;\n$copy = $pass;\n', False),
        (b'<?php\n$pass = 0;\n$pass++;\n$pass = 0;\n', False),
        (b'<?php\n$pass = 0;\n$pass++;\neval("fixture");\n', False),
        (b'<?php\n$pass = 0;\n$pass++;\n$hidden = "value $pass";\n', False),
        (b'<?php\n$pass = 0;\n$pass++;\nprintf("%s", secret_sink($pass));\n', False),
        (b'<?php\n$pass = 0;\nsecret_sink($pass++);\n', False),
        (b'<?php\n$pass = 0;\nsecret_sink(++$pass);\n', False),
        (b'<?php\n$pass = 0;\n$pass++;\necho "${pass}";\n', False),
        (b'<?php\n$pass = 0;\n$pass++;\n?>\n', False),
    ]
    for raw, expected in cases:
        facts = counter_facts(raw, v3)
        require(facts['test_counter_syntax_predicate'] is expected, 'counter_selftest_failed')
        report = json.dumps(facts, ensure_ascii=False)
        require('SYNTHETIC_PRIVATE_MARKER' not in report and 'secret_sink' not in report and '$pass' not in report,
                'counter_selftest_output_leak')
    return {'case_count': len(cases), 'passed': True}


def checked_read(record):
    rp = PurePosixPath(record['repository_path'])
    require(len(rp.parts) >= 2 and rp.parts[0] in ROOTS and not any(p in {'', '.', '..'} for p in rp.parts),
            'counter_source_scope_invalid')
    expected = ntpath.join(ROOTS[rp.parts[0]], *rp.parts[1:])
    require(ntpath.normcase(ntpath.normpath(record['source_path'])) == ntpath.normcase(expected),
            'counter_source_mapping_invalid')
    require(record['sha256'] in EXACT_CONTENTS, 'counter_source_hash_scope_invalid')
    size, relative, line = EXACT_CONTENTS[record['sha256']]
    require('/'.join(rp.parts[1:]) == relative and record['size_bytes'] == size, 'counter_source_identity_invalid')
    path = Path(record['source_path'])
    root = Path(ROOTS[rp.parts[0]])
    require(os.name == 'nt' and ntpath.normcase(os.path.realpath(path)) == ntpath.normcase(str(path)),
            'counter_source_canonical_path_changed')
    for current in [path] + list(path.parents):
        info = current.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, 'st_file_attributes', 0) & 0x400),
                'counter_source_reparse_path')
        if current == root:
            break
    before = path.stat()
    require(stat.S_ISREG(before.st_mode) and before.st_size == size and str(before.st_mtime_ns) == record['mtime_ns'],
            'counter_source_stat_changed')
    raw = path.read_bytes()
    after = path.stat()
    require(after.st_size == before.st_size and after.st_mtime_ns == before.st_mtime_ns
            and len(raw) == size and digest(raw) == record['sha256'] and blob(raw) == record['git_blob_sha1'],
            'counter_source_content_changed')
    return raw


def run(records, v3):
    require(len(records) == 4 and {r['sha256'] for r in records} == set(EXACT_CONTENTS), 'counter_records_scope_invalid')
    require(len({r['repository_path'] for r in records}) == 4, 'counter_duplicate_path')
    expected_paths = {root + '/' + item[1] for root in ROOTS for item in EXACT_CONTENTS.values()}
    require({r['repository_path'] for r in records} == expected_paths, 'counter_exact_paths_changed')
    tests = self_test(v3)
    facts, aliases = {}, []
    for record in records:
        raw = checked_read(record)
        h = record['sha256']
        found = v3['scan_secrets_v3'](record['repository_path'], raw)
        require(found == record['prior_v3_findings'], 'counter_frozen_findings_changed')
        if h not in facts:
            facts[h] = counter_facts(raw, v3, EXACT_CONTENTS[h][2])
        aliases.append({k: record[k] for k in ('source_path', 'repository_path', 'sha256', 'git_blob_sha1', 'size_bytes', 'mtime_ns')})
        require(checked_read(record) == raw, 'counter_source_final_readback_changed')
    return {
        'schema': 'online-store-two-counter-readonly-result/v1', 'stream_id': 'main',
        'status': 'completed', 'source_paths': 4, 'unique_source_hashes': 2,
        'representative_bytes': sum(item[0] for item in EXACT_CONTENTS.values()),
        'aliases_live_rehashed': aliases, 'source_facts': facts, 'self_tests': tests,
        'frozen_v3_sha256': FROZEN_V3_SHA256, 'original_findings_reproduced': True,
        'source_files_modified': False, 'source_payload_exported': False,
        'project_code_executed': False, 'network_operations': 0, 'target_written': False,
        'all_original_holds_retained': True, 'transfer_allowed': False, 'automatic_allowance_created': False,
    }


def main():
    inputs = Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
    output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    v3_raw = (inputs / 'scan_secrets_v3.py').read_bytes()
    require(digest(v3_raw) == FROZEN_V3_SHA256, 'counter_frozen_scanner_pin_changed')
    v3 = {'__name__': 'counter_probe_frozen_scanner'}
    exec(compile(v3_raw, 'scan_secrets_v3.py', 'exec'), v3)
    records_raw = (inputs / 'counter_records.json').read_bytes()
    require(digest(records_raw) == os.environ['COUNTER_RECORDS_SHA256'] and len(records_raw) <= MAX_SOURCE,
            'counter_record_pin_changed')
    result = run(json.loads(records_raw), v3)
    result['job_id'] = os.environ['CLOUD_AGENT_JOB_ID']
    raw = (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')
    require(len(raw) <= MAX_REPORT, 'counter_report_budget')
    with (output / 'counter_facts.json').open('xb') as handle:
        handle.write(raw)
    print(json.dumps({'status': 'completed', 'source_paths': 4, 'unique_source_hashes': 2,
                      'source_payload_exported': False, 'transfer_allowed': False}, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_]{1,100}', str(exc)) else 'counter_probe_failed'
        print(json.dumps({'status': 'failed', 'error_type': type(exc).__name__, 'error_code': code}, sort_keys=True))
        raise SystemExit(2)
