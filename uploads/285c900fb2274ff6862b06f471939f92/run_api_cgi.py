"""Execute exact candidate API and Vault PHP under synthetic CGI; never start HTTP server."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode


def pin(data):
    return {'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def expected_pdf(slot):
    return ('%PDF-1.4\n% AP008 SYNTHETIC ' + slot + '\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n').encode()


def cases():
    result = []
    def add(name, groups, status, code=None, config=None, query=None, method='GET', identity=False, no_metadata=False, no_inserts=False, headers=None):
        result.append({'id': name, 'contract_cases': groups.split(), 'expected_http': status, 'expected_code': code,
                       'config': config or {}, 'query': query or [('action', 'vault_original_pdf'), ('id', '7'), ('slot', 'main')],
                       'method': method, 'requires_identity': identity, 'no_metadata': no_metadata, 'no_inserts': no_inserts,
                       'request_headers': headers or {}})
    add('AUTH_NO_SESSION', 'AUTH01 HTTP02', 401, 'AUTH', {'authenticated': False}, no_metadata=True)
    add('AUTH_TWOFA', 'AUTH02 HTTP02', 403, 'TWOFA', {'twofa_missing': True}, no_metadata=True)
    for role in ('admin', 'moderator', 'support', 'editor', 'ads'):
        for setup in (False, True):
            add('ROLE_' + role.upper() + ('_SETUP' if setup else ''), 'AUTH03 HTTP02', 403 if role in ('admin', 'moderator') else 404,
                'FORBIDDEN' if role in ('admin', 'moderator') else 'NOT_FOUND', {'role': role, 'setup': setup}, no_metadata=True)
    for role in ('owner', 'accountant'):
        add('FINANCE_DENIED_' + role.upper(), 'AUTH04 HTTP02', 403, 'CODE_REQUIRED', {'role': role, 'finance_denied': True}, no_metadata=True)
        add('VIEW_AS_' + role.upper(), 'AUTH05 HTTP02', 403, 'VIEW_ONLY', {'role': role, 'real_role': 'owner', 'view_as': True}, no_metadata=True)
        add('VALID_' + role.upper(), 'AUTH07 INPUT01 PATH01 CRYPTO01 AUDIT03 HTTP01 UI02', 200, config={'role': role}, identity=True)
    add('FINANCE_DEPENDENCY_ABSENT', 'AUTH06 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'finance_dependency_missing': True}, no_metadata=True)
    for method in ('POST', 'PUT', 'DELETE', 'HEAD'):
        add('METHOD_' + method, 'METHOD01 HTTP02', 405, 'METHOD', method=method, no_metadata=True)
    bad_ids = ['', '0', '01', '+7', '-7', ' 7', '7 ', '7.0', '7e0', '9007199254740992', '99999999999999999999999999999']
    for n, value in enumerate(bad_ids):
        add('BAD_ID_' + str(n), 'INPUT02 HTTP02', 400, 'BAD_IDS', query=[('action', 'vault_original_pdf'), ('id', value), ('slot', 'main')], no_metadata=True)
    add('BAD_ID_ARRAY', 'INPUT02 HTTP02', 400, 'BAD_IDS', query=[('action', 'vault_original_pdf'), ('id[]', '7'), ('slot', 'main')], no_metadata=True)
    add('BAD_ID_MISSING', 'INPUT02 HTTP02', 400, 'BAD_IDS', query=[('action', 'vault_original_pdf'), ('slot', 'main')], no_metadata=True)
    for n, value in enumerate(('', 'xml', 'sig', 'other')):
        add('BAD_SLOT_' + str(n), 'INPUT03 HTTP02', 422, 'BAD_INPUT', query=[('action', 'vault_original_pdf'), ('id', '7'), ('slot', value)], no_metadata=True)
    add('BAD_SLOT_ARRAY', 'INPUT03 HTTP02', 422, 'BAD_INPUT', query=[('action', 'vault_original_pdf'), ('id', '7'), ('slot[]', 'main')], no_metadata=True)
    add('BAD_SLOT_MISSING', 'INPUT03 HTTP02', 422, 'BAD_INPUT', query=[('action', 'vault_original_pdf'), ('id', '7')], no_metadata=True)
    for extra in ('path', 'url', 'file', 'key', 'name', 'format'):
        add('UNSUPPORTED_' + extra.upper(), 'INPUT04 HTTP02', 422, 'BAD_INPUT', query=[('action', 'vault_original_pdf'), ('id', '7'), ('slot', 'main'), (extra, 'SYNTHETIC')], no_metadata=True)
    add('MISSING_CASE', 'META01 HTTP02', 404, 'NOT_FOUND', {'case_missing': True}, no_inserts=True)
    for metadata in ('sql_null', 'empty_list'):
        add('META_' + metadata.upper(), 'META01 HTTP02', 404, 'NOT_FOUND', {'metadata': metadata}, no_inserts=True)
    for metadata in ('invalid_json', 'json_null', 'json_object', 'duplicate_slot'):
        add('META_' + metadata.upper(), 'META02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'metadata': metadata}, no_inserts=True)
    add('META_NON_PDF', 'META03 HTTP02', 404, 'NOT_FOUND', {'metadata': 'non_pdf_type'}, no_inserts=True)
    add('SECOND_SLOT', 'INPUT01 META04 HTTP01', 200, query=[('action', 'vault_original_pdf'), ('id', '7'), ('slot', 'side2')], identity=True)
    add('RETENTION_EXPIRED', 'TIME01 HTTP02', 404, 'NOT_FOUND', {'expired': True}, no_inserts=True)
    add('RETENTION_NULL', 'TIME02 HTTP02', 404, 'NOT_FOUND', {'image_null': True}, no_inserts=True)
    add('HOLD_VALID', 'TIME03 HTTP01', 200, config={'expired': True, 'hold': True}, identity=True)
    add('STALE_METADATA', 'TIME04 HTTP02 AUDIT01', 404, 'NOT_FOUND', {'stale_row': True}, identity=True, no_inserts=True)
    add('EXPIRED_FRESH_ROW', 'TIME04 HTTP02 AUDIT01', 404, 'NOT_FOUND', {'expired_second_row': True}, identity=True, no_inserts=True)
    add('TRAVERSAL_METADATA', 'PATH02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'metadata': 'traversal'}, no_inserts=True)
    for failure in ('metadata_prepare', 'metadata_execute', 'metadata_errorcode', 'metadata_throw', 'metadata_fetch_scalar'):
        add('SQL_' + failure.upper(), 'META02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'fail': failure}, no_inserts=True)
    add('PDO_SILENT_MODE_DENIED', 'QUOTA02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'silent_mode': True}, no_metadata=True)
    add('PDO_MODE_UNAVAILABLE', 'QUOTA02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'attribute_failure': True}, no_metadata=True)
    add('QUOTA_QUERY_FAILURE', 'QUOTA02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'quota_query_failure': True}, no_inserts=True)
    add('SETTINGS_QUERY_FAILURE', 'QUOTA02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'setting_failure': True}, no_inserts=True)
    add('API_RATE_LIMIT', 'QUOTA02 HTTP02', 429, 'RATE_LIMIT', {'rate_denied': True}, no_metadata=True)
    add('VAULT_ALREADY_BLOCKED', 'QUOTA02 HTTP02', 429, 'BLOCKED', {'blocked': True}, no_inserts=True)
    add('QUOTA_BOUNDARY', 'QUOTA01 QUOTA02 HTTP02', 429, 'BLOCKED', {'quota_count': 10}, no_inserts=True)
    add('QUOTA_BELOW_BOUNDARY', 'QUOTA01 HTTP01', 200, config={'quota_count': 9}, identity=True)
    for variant, group in (('corrupt', 'CRYPTO02'), ('wrong_key', 'CRYPTO02'), ('truncated', 'CRYPTO03'), ('trailing', 'CRYPTO03'), ('non_pdf', 'CRYPTO04')):
        add('READ_' + variant.upper(), group + ' HTTP02 AUDIT01', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'file_variant': variant}, identity=True, no_inserts=True)
    add('KEY_FAILURE', 'CRYPTO05 HTTP02 AUDIT01', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'key_failure': True}, identity=True, no_inserts=True)
    for failure in ('vault_log_prepare', 'vault_log_execute', 'vault_log_rowcount', 'package_audit_prepare', 'package_audit_execute', 'package_audit_rowcount'):
        add('AUDIT_' + failure.upper(), 'AUDIT02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'fail': failure}, identity=True)
    add('ACTIVE_TRANSACTION', 'AUDIT02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'active_transaction': True}, identity=True, no_inserts=True)
    add('INVALID_ACTOR', 'AUDIT02 HTTP02', 503, 'VAULT_ORIGINAL_UNAVAILABLE', {'actor_id': 0}, identity=True, no_inserts=True)
    add('GLOBAL_AUDIT_INHERITED_LIMIT', 'AUDIT04 HTTP01', 200, config={'global_audit_failure': True}, identity=True)
    add('RANGE_FULL_RESPONSE', 'HTTP03 HTTP01', 200, identity=True, headers={'HTTP_RANGE': 'bytes=0-9'})
    return result


def parse_cgi(raw):
    marker = b'\r\n\r\n' if b'\r\n\r\n' in raw else b'\n\n'
    if marker not in raw:
        raise ValueError('CGI_HEADER_BOUNDARY_MISSING')
    head, body = raw.split(marker, 1)
    headers = {}
    for line in head.decode('latin-1').splitlines():
        if ':' not in line:
            raise ValueError('CGI_HEADER_LINE_INVALID')
        name, value = line.split(':', 1)
        headers.setdefault(name.lower().strip(), []).append(value.strip())
    status = int(headers.get('status', ['200'])[0].split()[0])
    return status, headers, body


def execute_case(case, args, source_api, source_vault, stub):
    with tempfile.TemporaryDirectory(prefix='api_' + case['id'].lower() + '_', dir=args.work_dir) as temp:
        work = Path(temp); web = work / 'web'; private = work / 'private'; sessions = work / 'sessions'
        for rel in ('api/v7', 'lib/owner', 'lib/dash'):
            (web / rel).mkdir(parents=True, exist_ok=True)
        private.mkdir(); sessions.mkdir()
        api = web / 'api/v7/admin-owner.php'; api.write_bytes(source_api)
        (web / 'lib/owner/VsOwnerVault.php').write_bytes(source_vault)
        (web / 'lib/owner/VsOwnerCore.php').write_bytes(stub)
        (web / 'api/v7/_lk_common.php').write_text("<?php require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/owner/VsOwnerCore.php';\n")
        (web / 'lib/dash/VsDashAccess.php').write_text('<?php // Controlled auth/finance functions are in synthetic Core.\n')
        (web / 'lib/VsUploadShield.php').write_text('<?php // Unused by the original-PDF route.\n')
        (web / 'lib/owner/VsOwnerBots.php').write_text("<?php require_once __DIR__ . '/VsOwnerVault.php'; ap008PrepareFixtures();\n")
        scenario = work / 'scenario.json'; scenario.write_text(json.dumps(case['config']))
        trace_path = work / 'trace.json'; error_log = work / 'php-errors.log'
        query = urlencode(case['query'])
        env = {key: os.environ[key] for key in ('SystemRoot', 'SYSTEMROOT', 'WINDIR') if key in os.environ}
        env.update({'PATH': str(Path(args.php_cgi).parent), 'TEMP': str(work), 'TMP': str(work),
                    'REDIRECT_STATUS': '200', 'GATEWAY_INTERFACE': 'CGI/1.1', 'SERVER_PROTOCOL': 'HTTP/1.1',
                    'SERVER_NAME': 'ap008.invalid', 'SERVER_PORT': '80', 'REMOTE_ADDR': '192.0.2.123',
                    'REQUEST_METHOD': case['method'], 'QUERY_STRING': query, 'REQUEST_URI': '/api/v7/admin-owner.php?' + query,
                    'SCRIPT_NAME': '/api/v7/admin-owner.php', 'SCRIPT_FILENAME': str(api), 'DOCUMENT_ROOT': str(web),
                    'CONTENT_LENGTH': '0', 'VS_OWNER_DIR': str(private), 'AP008_HARNESS_SCENARIO': str(scenario),
                    'AP008_HARNESS_TRACE': str(trace_path), **case['request_headers']})
        command = [args.php_cgi, '-n', '-d', 'cgi.force_redirect=0', '-d', 'cgi.fix_pathinfo=0',
                   '-d', 'display_errors=0', '-d', 'log_errors=1', '-d', 'error_log=' + str(error_log),
                   '-d', 'session.save_path=' + str(sessions), '-d', 'session.use_cookies=0',
                   '-d', 'allow_url_fopen=0', '-d', 'allow_url_include=0', '-d', 'open_basedir=' + str(work)]
        if args.php_extension_dir:
            command += ['-d', 'extension_dir=' + args.php_extension_dir]
        for ext in args.php_extension:
            command += ['-d', 'extension=' + ext]
        process = subprocess.run(command, input=b'', stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 cwd=work, env=env, shell=False, timeout=15, check=False)
        trace = json.loads(trace_path.read_bytes()) if trace_path.exists() else {'events': [], 'platform': None}
        events = trace['events']; checks = []
        def check(name, condition): checks.append({'name': name, 'pass': bool(condition)})
        check('process_exit_zero', process.returncode == 0)
        check('stderr_empty', process.stderr == b'')
        check('exact_api_bytes_preserved', api.read_bytes() == source_api)
        check('exact_vault_bytes_preserved', (web / 'lib/owner/VsOwnerVault.php').read_bytes() == source_vault)
        status, headers, body = parse_cgi(process.stdout)
        platform = trace.get('platform') or {}
        identity_blocked = case['requires_identity'] and not platform.get('fixture_identity_provable', False)
        expected_status = 503 if identity_blocked else case['expected_http']
        expected_code = 'VAULT_ORIGINAL_UNAVAILABLE' if identity_blocked else case['expected_code']
        check('expected_http_status', status == expected_status)
        check('cgi_sapi', platform.get('php_sapi') == 'cgi-fcgi')
        check('real_sodium', platform.get('sodium') is True)
        check('no_sensitive_error_marker', b'SYNTHETIC_SECRET_MARKER' not in body and b'SYNTHETIC_SQL_MARKER' not in body)
        check('no_private_path_in_body', str(private).encode() not in body and str(web).encode() not in body)
        check('no_store', any('no-store' in x for x in headers.get('cache-control', [])))
        check('nosniff', headers.get('x-content-type-options') == ['nosniff'])
        error_code = None
        if expected_status == 200:
            slot = dict(case['query']).get('slot', 'main')
            expected = expected_pdf(slot)
            check('exact_complete_pdf_body', body == expected)
            check('application_pdf', headers.get('content-type') == ['application/pdf'])
            check('exact_content_length', headers.get('content-length') == [str(len(expected))])
            check('stable_attachment_name', headers.get('content-disposition') == ['attachment; filename="delo-7-original-' + slot + '.pdf"'])
            check('sandbox_csp', any("default-src 'none'" in x and 'sandbox' in x for x in headers.get('content-security-policy', [])))
            check('full_200_not_partial', 'content-range' not in headers and status == 200)
            inserts = [e for e in events if e['event'] == 'synthetic_insert']
            check('two_mandatory_insert_calls', [e['kind'] for e in inserts] == ['vault_log', 'package_audit'])
            check('two_metadata_reads', len([e for e in events if e['event'] == 'metadata_fetch']) == 2)
            check('quota_pdf_namespace', any(e['event'] == 'quota_count' and e['action'] == 'pdf' for e in events))
            check('log_slot_and_prepared_wording', slot in inserts[0]['params'][4] and 'подготовлен' in inserts[0]['params'][4] and inserts[0]['params'][3] == 'pdf' if inserts else False)
            event_names = [e['event'] for e in events]
            check('finance_before_metadata', event_names.index('finance_gate') < event_names.index('metadata_fetch'))
            check('key_read_before_issue_log', event_names.index('synthetic_key_lookup') < event_names.index('synthetic_insert'))
        else:
            check('no_attachment_header', 'content-disposition' not in headers)
            check('no_pdf_content_type', all('application/pdf' not in value for value in headers.get('content-type', [])))
            check('no_pdf_content_length', 'content-length' not in headers)
            check('no_pdf_bytes_or_report_fallback', b'%PDF-' not in body and b'<html' not in body.lower())
            if case['method'] == 'HEAD' and not body:
                error_code = next((e.get('code') for e in reversed(events) if e['event'] == 'error_response'), None)
                check('head_body_suppressed_by_cgi', True)
            else:
                payload = json.loads(body)
                error_code = payload.get('error', {}).get('code')
                check('json_error_response', isinstance(payload.get('error'), dict))
            check('expected_neutral_error_code', error_code == expected_code)
        if case['no_metadata']:
            check('no_metadata_queries', not any(e['event'] == 'prepare' and e['kind'] == 'metadata' for e in events))
            check('no_key_lookup', not any(e['event'] == 'synthetic_key_lookup' for e in events))
        if case['no_inserts'] or identity_blocked:
            check('no_success_insert', not any(e['event'] == 'synthetic_insert' for e in events))
        if case['id'] == 'QUOTA_BOUNDARY':
            check('existing_block_effect', any(e['event'] == 'block_set' for e in events))
            check('existing_alert_effect', any(e['event'] == 'alert' for e in events))
            check('quota_namespace_pdf', any(e['event'] == 'quota_count' and e['action'] == 'pdf' for e in events))
        all_pass = all(check['pass'] for check in checks)
        return {'id': case['id'], 'contract_cases': case['contract_cases'],
                'status': ('BLOCKED_PLATFORM_FILE_IDENTITY' if identity_blocked else 'PASS') if all_pass else 'FAIL',
                'observed_http': status, 'observed_error_code': error_code, 'response_body_pin': pin(body),
                'headers': headers, 'platform': platform, 'assertions': checks, 'events': events,
                'stderr_pin': pin(process.stderr), 'php_error_log_pin': pin(error_log.read_bytes()) if error_log.exists() else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate-root', required=True, type=Path)
    parser.add_argument('--php-cgi', required=True)
    parser.add_argument('--php-extension-dir')
    parser.add_argument('--php-extension', action='append', default=[])
    parser.add_argument('--work-dir', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(); args.work_dir.mkdir(parents=True, exist_ok=True)
    source_api = (args.candidate_root / 'source/api/v7/admin-owner.php').read_bytes()
    source_vault = (args.candidate_root / 'source/lib/owner/VsOwnerVault.php').read_bytes()
    stub = (Path(__file__).parent / 'api_core_stub.php').read_bytes()
    results = []
    for case in cases():
        try:
            results.append(execute_case(case, args, source_api, source_vault, stub))
        except Exception as error:
            results.append({'id': case['id'], 'contract_cases': case['contract_cases'], 'status': 'FAIL',
                            'harness_error_type': type(error).__name__, 'harness_error_code': str(error)[:200]})
    counts = {status: sum(r['status'] == status for r in results) for status in ('PASS', 'FAIL', 'BLOCKED_PLATFORM_FILE_IDENTITY')}
    status = 'FAIL' if counts['FAIL'] else 'BLOCKED_PLATFORM_FILE_IDENTITY' if counts['BLOCKED_PLATFORM_FILE_IDENTITY'] else 'PASS_ISOLATED_CGI'
    report = {'schema': 'viksale-ap008-original-pdf-api-cgi/v1', 'status': status, 'counts': counts, 'cases': results,
              'source_pins': {'api/v7/admin-owner.php': pin(source_api), 'lib/owner/VsOwnerVault.php': pin(source_vault)},
              'harness_stub_pin': pin(stub), 'proof_class': 'ISOLATED_CGI_EXACT_API_AND_VAULT_WITH_SYNTHETIC_DEPENDENCIES',
              'scope': {'exact_whole_api': True, 'exact_whole_vault': True, 'product_source_mutations': 0,
                        'real_sodium': any(case.get('platform', {}).get('sodium') is True and case.get('platform', {}).get('php_sapi') == 'cgi-fcgi' for case in results),
                        'synthetic_key_only': True, 'real_database_access': False,
                        'site_requests': 0, 'http_server_started': False, 'real_sessions_or_finance_validation': False,
                        'real_cases_or_pdfs_read': False, 'live_acceptance': False},
              'limitations': ['Auth, finance, PDO, settings, alerts and owner global audit are controlled seams.',
                              'Actual API branch, Vault selector/reader/guard/log, CGI headers and body execute unchanged.',
                              'Concurrent quota, production MySQL commit durability, real sessions/storage and browser download remain open.',
                              'QUOTA01 proves shared pdf action and controlled serial count boundary, not full report-generation execution.',
                              'Unprovable filesystem inode identity blocks physical success cases without weakening product code.']}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': status, 'counts': counts, 'cases': len(results)}))
    raise SystemExit(0 if status == 'PASS_ISOLATED_CGI' else 3 if status == 'BLOCKED_PLATFORM_FILE_IDENTITY' else 2)


if __name__ == '__main__':
    main()
