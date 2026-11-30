#!/usr/bin/env python3
"""AP008 calendar follow-up: exact endpoint/Vault comparative tests with synthetic PDO and real mbstring; no application HTTP/DB/config."""
from __future__ import annotations
import argparse, base64, copy, hashlib, hmac, json, os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ['lib/owner/VsOwnerVault.php', 'api/v7/admin-owner.php']
LINT = [*CANDIDATES, 'run_case.php', 'api/v7/_lk_common.php', 'lib/dash/VsDashAccess.php', 'lib/owner/VsOwnerCore.php']
ROW = {'id': '123', 'case_no': 'ВС-64-000123', 'check_id': '456', 'company_id': None,
       'kind': 'realty', 'result': 'approved', 'decided_at': '2026-11-30 00:30:00',
       'fio_mask': 'Семин Т.', 'has_file': '1', 'image_until': '2029-11-30 00:00:00',
       'keep_until': '2029-11-30 00:00:00', 'legal_hold': '0'}
CAPS = {'no': 20, 'fio': 120, 'vin': 20, 'cad': 30, 'inn': 14, 'from': 10, 'to': 10, 'kind': 7}

def check(ok, message):
    if not ok: raise AssertionError(message)

def pin(data):
    return {'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
            'git_blob_sha1': hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()}

def fixture(filters=None, **overrides):
    return {'get': {'action': 'vault_search', **({'no': '123'} if filters is None else filters)},
            'rows': [copy.deepcopy(ROW)], **overrides}

def searches(r):
    return [q for q in r['queries'] if q['kind'] == 'search']

def error(r, http, code, *, before_guard=False, no_search=False):
    check(r['status'] == http, f"HTTP {r['status']} != {http}: {r['data']}")
    check(r['data'].get('error', {}).get('code') == code, f"Wrong error: {r['data']}")
    check(not any(k in r['data'] for k in ('rows', 'limit', 'limit_reached', 'result')), 'Error contains partial success')
    check(b'synthetic_private' not in r['body'] and 'synthetic_private' not in r['stderr'], 'Dependency detail leaked')
    check(not any(w[0] == 'synthetic_search_log' for w in r['writes']), 'Failed search was logged as success')
    if no_search: check(searches(r) == [], 'Invalid/denied request reached search SQL')
    if before_guard:
        check(not any(t[0] == 'setting_read' for t in r['trace']) and r['queries'] == [], 'Invalid input reached vault guard/SQL')
        check(not any(t[0] == 'synthetic_key' for t in r['trace']), 'Invalid input reached HMAC key')

def success(r, count=1):
    check(r['status'] == 200, str(r['data']))
    check(set(r['data']) == {'rows', 'limit', 'limit_reached'}, 'Success envelope changed')
    check(isinstance(r['data']['rows'], list) and len(r['data']['rows']) == count, 'Wrong rows')
    check(type(r['data']['limit']) is int and r['data']['limit'] == 20, 'Limit is not exactly20')
    check(r['data']['limit_reached'] is (count == 20), 'Limit indicator overclaims or disagrees')
    check(len(searches(r)) == 1 and searches(r)[0]['sql'].endswith(' ORDER BY id DESC LIMIT 20'), 'Search cap/order/query count changed')
    check('OFFSET' not in searches(r)[0]['sql'] and 'COUNT(' not in searches(r)[0]['sql'], 'Enumeration/pagination introduced')
    check(['finance', 'fin_vault', True] in r['trace'], 'Existing financial gate missing')
    check(len([w for w in r['writes'] if w[0] == 'synthetic_search_log']) == 1, 'Existing search log delegation missing')

def query_equals(r, parts, params):
    success(r)
    q = searches(r)[0]
    check(all(part in q['sql'] for part in parts), 'Missing SQL predicate')
    check(q['args'] == params, f"Wrong bound params: {q['args']} != {params}")
    check('DATE(decided_at)' not in q['sql'], 'UTC DATE extraction remains')

def digest(kind, text):
    return hmac.new(b'T' * 32, (kind + '|' + text).encode(), hashlib.sha256).hexdigest()

class Harness:
    def __init__(self, php, options, work):
        self.php, self.options, self.work, self.calls = php, options, work, 0
        for rel in ('api/v7', 'lib/owner', 'lib/dash', 'sessions', 'tmp'):
            (work / rel).mkdir(parents=True, exist_ok=True)
        for rel in CANDIDATES:
            shutil.copyfile(ROOT / rel, work / rel)
            check((ROOT / rel).read_bytes() == (work / rel).read_bytes(), 'Candidate copy changed')
        for src, dst in [('run_case.php', 'run_case.php'), ('common_stub.php', 'api/v7/_lk_common.php'),
                         ('access_stub.php', 'lib/dash/VsDashAccess.php'), ('core_stub.php', 'lib/owner/VsOwnerCore.php')]:
            shutil.copyfile(ROOT / 'tests' / src, work / dst)
        shutil.copyfile(ROOT / 'baseline/lib/owner/VsOwnerVault.php', work / 'lib/owner/VsOwnerVaultBaseline.php')
        (work / 'lib/VsUploadShield.php').write_text('<?php /* No upload action is allowed in search fixtures. */\n', encoding='utf-8')
        (work / 'lib/owner/VsOwnerBots.php').write_text("<?php require_once __DIR__ . '/VsOwnerVault.php';\n", encoding='utf-8')

    def command(self, script, *args):
        return [self.php, *self.options, '-d', 'allow_url_fopen=0', '-d', 'allow_url_include=0', '-d', 'display_errors=0',
                '-d', 'memory_limit=128M', '-d', f'open_basedir={self.work}', '-d', f"sys_temp_dir={self.work / 'tmp'}",
                '-d', 'disable_functions=mail,exec,system,passthru,shell_exec,proc_open,popen,curl_exec,curl_multi_exec,fsockopen,pfsockopen,stream_socket_client',
                str(script), *args]

    def run(self, data):
        self.calls += 1
        path = self.work / 'fixture.json'
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        env = {k: os.environ[k] for k in ('SystemRoot', 'SYSTEMROOT', 'WINDIR', 'PATH') if k in os.environ}
        env.update(TEMP=str(self.work / 'tmp'), TMP=str(self.work / 'tmp'))
        p = subprocess.run(self.command(self.work / 'run_case.php', str(path), str(self.work)), shell=False,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=15, env=env, cwd=str(self.work))
        check(p.returncode == 0, f'PHP exit {p.returncode}: {p.stderr[:800]}')
        r = json.loads(p.stdout); r['body'] = base64.b64decode(r.pop('body_b64')); r['stderr'] = p.stderr
        check(r['fatal'] is None, f"Unexpected PHP diagnostic: {r['fatal']}")
        r['data'] = json.loads(r['body'])
        check(all(q['kind'] in ('guard', 'search', 'log') for q in r['queries']), 'Unexpected synthetic SQL scope')
        return r

def build_cases():
    cases = []
    def add(name, data, verify): cases.append((name, lambda h, f=data, v=verify: v(h.run(f))))
    def bad(name, filters, **kwargs):
        add(name, fixture(filters, **kwargs), lambda r: error(r, 422, 'BAD_INPUT', before_guard=True, no_search=True))

    def basic(r):
        success(r)
        row = r['data']['rows'][0]
        expected = {'id': 123, 'case_no': ROW['case_no'], 'kind': 'realty', 'kind_t': 'Недвижимость',
                    'result': 'approved', 'decided': '30.11.2026 03:30', 'fio': 'Семин Т.', 'file': True,
                    'image_until': '30.11.2029', 'keep_until': '30.11.2029', 'hold': False}
        check(row == expected and type(row['id']) is int and type(row['file']) is bool and type(row['hold']) is bool, 'Row mapping/types changed')
    add('owner_search_exact_envelope_and_row', fixture(), basic)
    add('accountant_search_retains_role', fixture(role='accountant'), basic)
    add('real_empty_result_is_success', fixture(rows=[]), lambda r: success(r, 0))
    for count in (19, 20):
        rows = [{**ROW, 'id': str(123 - n), 'case_no': f'ВС-64-{123-n:06d}'} for n in range(count)]
        add('bounded_rows_' + str(count), fixture(rows=rows), lambda r, count=count: success(r, count))
    add('no_file_and_empty_mask_keep_existing_semantics', fixture(rows=[{**ROW, 'fio_mask': '', 'has_file': 0, 'image_until': None, 'legal_hold': 1}]),
        lambda r: (success(r), check(r['data']['rows'][0]['fio'] == '—' and r['data']['rows'][0]['file'] is False and r['data']['rows'][0]['image_until'] is None and r['data']['rows'][0]['hold'] is True, 'Nullable/empty semantics changed')))
    add('result_is_not_new_business_status_whitelist', fixture(rows=[{**ROW, 'result': 'custom_state'}]), lambda r: success(r))
    add('nullable_source_ids_and_integer_pdo_flags', fixture(rows=[{**ROW, 'id': 123, 'check_id': None, 'company_id': None, 'has_file': 1, 'legal_hold': 0}]), basic)
    add('javascript_safe_integer_boundary_is_exact', fixture(rows=[{**ROW, 'id': '9007199254740991'}]),
        lambda r: (success(r), check(r['data']['rows'][0]['id'] == 9007199254740991, 'Safe integer was changed')))
    add('audit_records_keys_not_filter_values', fixture({'fio': 'Сёмин', 'kind': 'realty'}),
        lambda r: (success(r), check(all('Сёмин' not in str(w) and 'Семин' not in str(w) for w in r['writes']), 'Search values entered log'),
                   check(any(t[0] == 'audit' and 'fio, kind' in t[2] for t in r['trace']), 'Criterion names omitted from audit')))

    for role, status in [('admin', 403), ('moderator', 403), ('viewer', 404)]:
        add('role_denied_' + role, fixture(role=role), lambda r, status=status: error(r, status, 'FORBIDDEN' if status == 403 else 'NOT_FOUND', no_search=True))
    for name, changes, http, code in [
        ('auth', {'auth_denied': True}, 401, 'AUTH'), ('login_code', {'denied_scope': 'login'}, 403, 'CODE_REQUIRED'),
        ('finance_code', {'denied_scope': 'finance'}, 403, 'CODE_REQUIRED'), ('finance_role_scope', {'finance_denied': True}, 404, 'NOT_FOUND'),
        ('rate', {'rate_denied': True}, 429, 'RATE_LIMIT'), ('dashboard_disabled', {'dash_on': False}, 404, 'NOT_AVAILABLE'),
        ('owner_module_disabled', {'owner_on': False}, 404, 'NOT_AVAILABLE')]:
        add('delegation_' + name, fixture(**changes), lambda r, http=http, code=code: error(r, http, code, no_search=True))
    for method in ('POST', 'PUT', 'HEAD', 'OPTIONS'):
        add('method_' + method, fixture(method=method), lambda r: error(r, 405, 'METHOD', no_search=True))
    add('unknown_action_rejected', fixture(get={'action': 'not_an_action', 'no': '123'}), lambda r: error(r, 404, 'NOT_FOUND', no_search=True))
    add('existing_active_vault_block_retained', fixture(block_until=2147483647), lambda r: error(r, 429, 'BLOCKED', no_search=True))
    add('existing_guard_limit_blocks_and_alerts', fixture(guard_count=120),
        lambda r: (error(r, 429, 'BLOCKED', no_search=True), check(['alert', 'vault_bulk'] in r['trace'] and any(w[0] == 'synthetic_block' for w in r['writes']), 'Actual guard behavior changed')))
    add('guard_below_limit_keeps_search', fixture(guard_count=119), basic)

    bad('no_criterion', {})
    bad('kind_alone_cannot_enumerate', {'kind': 'auto'})
    bad('unknown_kind_not_silently_dropped', {'no': '123', 'kind': 'other'})
    for key in CAPS:
        bad('raw_array_' + key, {'no': '123', key: []})
        bad('raw_null_' + key, {'no': '123', key: None})
        bad('raw_oversize_' + key, {'no': '123', key: 'я' * (CAPS[key] + 1)})
    for name, value in [('object', {'x': 1}), ('bool', False), ('integer', 123), ('float', 1.25)]:
        bad('raw_nonstring_' + name, {'no': '123', 'inn': value})
    for key in ('no', 'fio', 'vin', 'cad', 'inn', 'from', 'to', 'kind'):
        bad('invalid_utf8_' + key, {'no': '123'}, invalid_utf8_key=key)
    for name, key, value in [('vin_separators', 'vin', '--'), ('inn_letters', 'inn', 'abc'), ('cad_invisible', 'cad', '\u200b'),
                             ('fio_tags', 'fio', '<b></b>'), ('fio_nul', 'fio', '\x00'), ('fio_feff', 'fio', '\ufeff'),
                             ('kind_invisible', 'kind', '\u200b'), ('fio_digits', 'fio', '123'), ('fio_hyphens', 'fio', '---')]:
        bad('invalid_cannot_disappear_' + name, {'no': '123', key: value})
    add('unicode_whitespace_can_be_absent_filter', fixture({'no': '123', 'fio': '\u0085\u00a0\t '}),
        lambda r: query_equals(r, ['(id = ? OR check_id = ?)'], [123, 123]))
    for value in ('0', 'ВС-64-000000', '1234567890', 'VS-64-000123', 'no123'):
        bad('case_number_invalid_' + value, {'no': value})
    add('case_number_prefix_and_leading_zero', fixture({'no': 'ВС-64-000123'}), lambda r: query_equals(r, ['(id = ? OR check_id = ?)'], [123, 123]))
    for value in ('Ли', 'А--', '--- ---'):
        bad('surname_invalid_' + value, {'fio': value})
    for label, name in [('ye', 'Семин'), ('yo', 'Сёмин'), ('upper_yo', 'СЁМИН'), ('html', '<b>Сёмин</b>')]:
        add('surname_storage_normalization_' + label, fixture({'fio': name}), lambda r: query_equals(r, ['fio_mask LIKE ?'], ['Семин%']))
    add('surname_hyphen_uses_same_mask_as_storage', fixture({'fio': 'Иванов-Петров'}), lambda r: query_equals(r, ['fio_mask LIKE ?'], ['Иванов-петров%']))
    add('full_fio_hmac_preserves_core_normalization', fixture({'fio': 'Сёмин Иван'}), lambda r: query_equals(r, ['fio_hmac = ?'], [digest('fio', 'СЕМИН ИВАН')]))
    add('vin_existing_cyrillic_mapping', fixture({'vin': 'ХТА12345678901234'}), lambda r: query_equals(r, ['vin_hmac = ?'], [digest('vin', 'XTA12345678901234')]))
    add('vin_existing_separator_normalization', fixture({'vin': 'XTA-12345678901234'}), lambda r: query_equals(r, ['vin_hmac = ?'], [digest('vin', 'XTA12345678901234')]))
    bad('vin_lowercase_cyrillic_is_not_new_unicode_case_rule', {'vin': 'хта12345678901234'})
    bad('vin_invalid_symbol', {'vin': 'XTI12345678901234'})
    add('cadastral_space_normalization', fixture({'cad': '77:01:0001001: 1234'}), lambda r: query_equals(r, ['cad_hmac = ?'], [digest('cad', '77:01:0001001:1234')]))
    bad('cadastral_invalid_format', {'cad': '77:1:1:1234'})
    add('inn_formatted_digits_preserved', fixture({'inn': '1234 5678 9012'}), lambda r: query_equals(r, ['inn_hmac = ?'], [digest('inn', '123456789012')]))
    bad('inn_invalid_length', {'inn': '12345678901'})
    add('kind_is_additional_predicate', fixture({'no': '123', 'kind': 'company'}), lambda r: query_equals(r, ['kind = ?'], [123, 123, 'company']))
    bad('date_range_reversed', {'no': '123', 'from': '2026-12-01', 'to': '2026-11-30'})
    for day in ('2026-02-30', '2026-13-01', '2026-00-01', '2026-11-31', '2025-02-29', '10000-01-01', '0999-12-31', '0000-01-01', '2026-1-01', '2026-11-3'):
        bad('calendar_invalid_' + day, {'no': '123', 'from': day})
    bad('minimum_lower_utc_underflow_rejected', {'from': '1000-01-01'})
    oracle = json.loads((ROOT / 'tests/DATE_ORACLE.json').read_bytes())
    for row in oracle['fixtures']:
        key, op = ('to', '<') if row['upper'] else ('from', '>=')
        add('calendar_oracle_' + row['name'], fixture({key: row['day']}),
            lambda r, op=op, expected=row['utc']: query_equals(r, ['decided_at ' + op + ' ?'], [expected]))
    add('inclusive_same_moscow_day_has_half_open_utc_range', fixture({'from': '2026-11-30', 'to': '2026-11-30'}),
        lambda r: query_equals(r, ['decided_at >= ?', 'decided_at < ?'], ['2026-11-29 21:00:00', '2026-11-30 21:00:00']))
    add('historical_transition_day_is_25_hours', fixture({'from': '2014-10-26', 'to': '2014-10-26'}),
        lambda r: query_equals(r, ['decided_at >= ?', 'decided_at < ?'], ['2014-10-25 20:00:00', '2014-10-26 21:00:00']))

    for mode in ('prepare_false', 'prepare_throw', 'execute_false', 'execute_throw', 'execute_state', 'execute_null_state',
                 'fetch_throw', 'fetch_false', 'fetch_state', 'fetch_null_state', 'error_code_throw'):
        add('checked_pdo_' + mode, fixture(sql_failure=mode, rows=[]), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE'))
    add('hmac_key_failure_is_sanitized_unavailable', fixture({'inn': '1234567890'}, key_failure=True), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE', no_search=True))
    add('direct_search_db_failure_is_sanitized', {'target': 'query', 'query': {'no': '123'}, 'db_exception': True},
        lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE', no_search=True))
    for key in ROW:
        add('row_required_' + key, fixture(rows=[{k: v for k, v in ROW.items() if k != key}]), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE'))
    for name, changes in [
        ('zero_id', {'id': 0}), ('negative_id', {'id': -1}), ('bool_id', {'id': True}), ('float_id', {'id': 1.5}),
        ('unsafe_js_id', {'id': '9007199254740992'}), ('overflow_id', {'id': '18446744073709551616'}),
        ('source_id_float', {'check_id': 1.5}), ('source_id_overflow', {'company_id': '18446744073709551616'}),
        ('empty_case', {'case_no': ''}), ('oversize_case', {'case_no': 'x' * 17}), ('null_case', {'case_no': None}),
        ('null_result', {'result': None}), ('oversize_result', {'result': 'x' * 17}), ('null_mask', {'fio_mask': None}),
        ('mask_array', {'fio_mask': []}), ('oversize_mask', {'fio_mask': 'я' * 61}), ('bad_kind', {'kind': 'unknown'}),
        ('bool_file', {'has_file': True}), ('null_file', {'has_file': None}), ('string_bool_hold', {'legal_hold': 'true'}),
        ('float_hold', {'legal_hold': 0.0}), ('null_decided', {'decided_at': None}), ('bad_decided', {'decided_at': '2026-02-30 00:00:00'}),
        ('fractional_decided', {'decided_at': '2026-11-30 00:00:00.123'}), ('bad_image', {'image_until': 'tomorrow'}),
        ('null_keep', {'keep_until': None}), ('bad_keep', {'keep_until': '0000-00-00 00:00:00'})]:
        add('row_malformed_' + name, fixture(rows=[{**ROW, **changes}]), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE'))
    add('row_invalid_utf8', fixture(invalid_utf8_row=True), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE'))
    add('fetch_associative_rows_rejected', fixture(rows={'unexpected': ROW}), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE'))
    add('fetch_scalar_row_rejected', fixture(rows=['not a row']), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE'))
    add('fetch_21_rows_rejected_not_truncated', fixture(rows=[ROW] * 21), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE'))
    add('later_malformed_row_never_returns_partial_results', fixture(rows=[ROW, {**ROW, 'id': False}]), lambda r: error(r, 503, 'VAULT_SEARCH_UNAVAILABLE'))
    add('direct_input_unknown_key_rejected', {'target': 'input', 'query': {'no': '123', 'unexpected': 'x'}},
        lambda r: error(r, 422, 'BAD_INPUT', before_guard=True, no_search=True))
    gaps = json.loads((ROOT / 'tests/GAP_DATE_ORACLE.json').read_bytes())['fixtures']
    def baseline_gap(r, row):
        check(r['status'] == 200 and set(r['data']) == {'result'}, 'Baseline helper did not return a date')
        check(set(r['data']['result']) == {'lower','upper'} and r['data']['result']['lower'] == row['expected_lower_utc'], 'Original lower boundary changed from independent oracle')
        observed = r['data']['result']['upper']
        check(observed == row['previous_algorithm_model_utc'] and observed != row['expected_upper_utc'], 'Original-gap hypothesis not reproduced exactly')
        check(r['queries'] == [] and r['writes'] == [], 'Calendar-only baseline performed synthetic database work')
        return {'calendar_observation': {'revision': 'installed_first', 'day': row['day'], 'observed_upper_utc': observed,
                'observed_lower_utc': r['data']['result']['lower'], 'expected_lower_utc': row['expected_lower_utc'],
                'expected_upper_utc': row['expected_upper_utc'], 'excess_seconds': row['excess_seconds'], 'defect_reproduced': True}}
    def corrected_gap(r, row):
        query_equals(r, ['decided_at >= ?', 'decided_at < ?'], [row['expected_lower_utc'], row['expected_upper_utc']])
        return {'calendar_observation': {'revision': 'calendar_candidate', 'day': row['day'], 'observed_upper_utc': searches(r)[0]['args'][1],
                'observed_lower_utc': searches(r)[0]['args'][0], 'expected_lower_utc': row['expected_lower_utc'],
                'expected_upper_utc': row['expected_upper_utc'], 'correct': True}}
    for row in gaps:
        add('baseline_midnight_gap_' + row['day'], {'target': 'baseline_pair', 'day': row['day']}, lambda r, row=row: baseline_gap(r, row))
        add('corrected_midnight_gap_' + row['day'], fixture({'from': row['day'], 'to': row['day']}), lambda r, row=row: corrected_gap(r, row))
    return cases

def bounded_scope():
    scope = json.loads((ROOT / 'tests/BOUNDED_SCOPE.json').read_bytes())
    for row in scope['files']:
        data = (ROOT / row['path']).read_bytes(); check(pin(data) == row['after'], 'Candidate pin changed')
        text = data.decode(); a = text.index(row['candidate_start_marker']); b = text.index(row['end_marker'], a)
        check(pin(text[:a].encode()) == row['unchanged_prefix'] and pin(text[b:].encode()) == row['unchanged_suffix'], 'Bytes outside bounded sections changed')
    baseline = scope['baseline_vault']; check(pin((ROOT / baseline['path']).read_bytes()) == {k: baseline[k] for k in ('size_bytes','sha256','git_blob_sha1')}, 'Installed baseline changed')
    for row in scope['files']:
        if row.get('no_changes_expected'): check(pin((ROOT / row['path']).read_bytes()) == row['before'], 'Unchanged API bytes changed')
    stub = (ROOT / 'tests/core_stub.php').read_text()
    piece = stub.split('/* EXACT_PURE_CORE_HELPERS_BEGIN */\n', 1)[1].split('\n/* EXACT_PURE_CORE_HELPERS_END */', 1)[0]
    check(pin(piece.encode()) == scope['exact_pure_core_helpers'], 'Pure helpers changed from pinned Core')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--php'); p.add_argument('--php-extension-dir'); p.add_argument('--output', required=True); p.add_argument('--inventory', action='store_true')
    args = p.parse_args(); cases = build_cases()
    names = ['lint:' + x for x in LINT] + ['outside_bounded_sections_and_exact_pure_helpers'] + [n for n, _ in cases]
    check(len(names) == len(set(names)), 'Duplicate test identifiers')
    if args.inventory:
        Path(args.output).write_text(json.dumps({'schema': 'viksale-ap008-calendar-backend-test-inventory/v1', 'status': 'PREPARED_NOT_EXECUTED',
                                              'total': len(names), 'tests': names}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'status': 'PREPARED_NOT_EXECUTED', 'total': len(names)})); return 0
    check(args.php and args.php_extension_dir, 'Explicit portable PHP and real mbstring extension directory required')
    php = shutil.which(args.php) or args.php
    options = ['-n', '-d', f'extension_dir={args.php_extension_dir}', '-d', 'extension=mbstring']
    version = subprocess.run([php, *options, '-r', "echo json_encode(['version'=>PHP_VERSION,'pdo'=>class_exists('PDO'),'mbstring'=>extension_loaded('mbstring')]);"],
                             shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
    check(version.returncode == 0, version.stderr); runtime = json.loads(version.stdout)
    check(runtime['pdo'] and runtime['mbstring'], 'Actual PDO class and mbstring are required')
    results = []
    def case(name, fn):
        try:
            details = fn(); results.append({'case': name, 'status': 'PASS', **(details if isinstance(details, dict) else {})})
        except Exception as e: results.append({'case': name, 'status': 'FAIL', 'reason': str(e)[:1800]})
    with tempfile.TemporaryDirectory(prefix='ap008-synthetic-') as temporary:
        h = Harness(php, options, Path(temporary))
        for rel in LINT:
            def lint(rel=rel):
                result = subprocess.run([php, *options, '-l', str(h.work / rel)], shell=False, stdin=subprocess.DEVNULL,
                                        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
                check(result.returncode == 0, result.stderr or result.stdout)
            case('lint:' + rel, lint)
        case('outside_bounded_sections_and_exact_pure_helpers', bounded_scope)
        for name, fn in cases: case(name, lambda fn=fn: fn(h))
        calls = h.calls
    result = {'schema': 'viksale-ap008-calendar-synthetic-backend-results/v1', 'status': 'PASS' if all(x['status'] == 'PASS' for x in results) else 'FAIL',
              'passed': sum(x['status'] == 'PASS' for x in results), 'total': len(results), 'runtime': runtime,
              'candidate': [{'path': p, **pin((ROOT / p).read_bytes())} for p in CANDIDATES], 'tests': results,
              'synthetic_php_processes': calls, 'isolation': {'application_http_requests': 0, 'real_database_connections': 0,
              'protected_config_reads': 0, 'mail_calls': 0, 'bank_calls': 0, 'site_writes': 0, 'sql_engine_executed': False,
              'real_authentication_tested': False, 'php_files_loaded': 'Exact candidate endpoint/Vault and pure Core helpers, synthetic infrastructure/PDO'}}
    result['baseline_candidate'] = {'path': 'baseline/lib/owner/VsOwnerVault.php', **pin((ROOT / 'baseline/lib/owner/VsOwnerVault.php').read_bytes())}
    result['calendar_observations'] = [row['calendar_observation'] for row in results if 'calendar_observation' in row]
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'passed': result['passed'], 'total': result['total'], 'synthetic_php_processes': calls}))
    return 0 if result['status'] == 'PASS' else 2

if __name__ == '__main__': raise SystemExit(main())
