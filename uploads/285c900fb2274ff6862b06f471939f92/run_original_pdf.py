"""Run exact synthetic Vault CLI and API CGI suites with an explicitly supplied PHP runtime."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path


def pin(data):
    return {'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate-root', type=Path, required=True)
    parser.add_argument('--php', required=True)
    parser.add_argument('--php-cgi', required=True)
    parser.add_argument('--php-extension-dir')
    parser.add_argument('--php-extension', action='append', default=[])
    parser.add_argument('--work-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    args.work_dir.mkdir(parents=True, exist_ok=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    scripts = args.candidate_root / 'tests'
    helper_work = args.work_dir / 'vault'; helper_work.mkdir()
    command = [args.php, '-n', '-d', 'display_errors=0', '-d', 'allow_url_fopen=0', '-d', 'allow_url_include=0']
    if args.php_extension_dir:
        command += ['-d', 'extension_dir=' + args.php_extension_dir]
    for extension in args.php_extension:
        command += ['-d', 'extension=' + extension]
    command += [str(scripts / 'vault_original_pdf.php'), str(args.candidate_root), str(helper_work)]
    process = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             shell=False, cwd=args.work_dir, timeout=180, check=False)
    try:
        helper = json.loads(process.stdout)
        if helper.get('schema') != 'viksale-ap008-original-pdf-vault-tests/v1':
            raise ValueError('VAULT_RESULT_SCHEMA')
    except (ValueError, UnicodeError):
        helper = {'schema': 'viksale-ap008-original-pdf-vault-tests/v1', 'status': 'FAIL',
                  'error': 'HELPER_DID_NOT_RETURN_VALID_JSON', 'stdout_pin': pin(process.stdout),
                  'stderr_excerpt_synthetic_runtime_only': process.stderr.decode('utf-8', 'replace')[:4096]}
    helper['process_exit'] = process.returncode
    helper['stderr_pin'] = pin(process.stderr)
    (args.output_dir / 'VAULT_ISOLATED_TESTS.json').write_text(json.dumps(helper, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    api_output = args.output_dir / 'API_CGI_ISOLATED_TESTS.json'
    argv = [str(scripts / 'run_api_cgi.py'), '--candidate-root', str(args.candidate_root), '--php-cgi', args.php_cgi,
            '--work-dir', str(args.work_dir / 'api'), '--output', str(api_output)]
    if args.php_extension_dir:
        argv += ['--php-extension-dir', args.php_extension_dir]
    for extension in args.php_extension:
        argv += ['--php-extension', extension]
    saved_argv = sys.argv
    api_exit = 0
    try:
        sys.argv = argv
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                runpy.run_path(argv[0], run_name='__main__')
            except SystemExit as error:
                api_exit = int(error.code or 0)
    finally:
        sys.argv = saved_argv
    api = json.loads(api_output.read_bytes())
    source_api = (args.candidate_root / 'source/api/v7/admin-owner.php').read_bytes()
    source_vault = (args.candidate_root / 'source/lib/owner/VsOwnerVault.php').read_bytes()
    same_sources = api['source_pins']['api/v7/admin-owner.php'] == pin(source_api) and api['source_pins']['lib/owner/VsOwnerVault.php'] == pin(source_vault)
    same_sources = same_sources and all(helper.get('source', {}).get(k) == pin(source_vault)[k] for k in ('size_bytes', 'sha256'))
    helper_ok = helper.get('status') == 'PASS' and process.returncode == 0 and process.stderr == b''
    api_ok = api.get('status') == 'PASS_ISOLATED_CGI' and api_exit == 0
    helper_process_bad = process.returncode != {'PASS': 0, 'FAIL': 1, 'BLOCKED': 2}.get(helper.get('status'), -999) or process.stderr != b''
    api_process_bad = api_exit != {'PASS_ISOLATED_CGI': 0, 'FAIL': 2, 'BLOCKED_PLATFORM_FILE_IDENTITY': 3}.get(api.get('status'), -999)
    failure = helper.get('status') == 'FAIL' or api.get('status') == 'FAIL' or not same_sources or helper_process_bad or api_process_bad
    status = 'PASS_ISOLATED_ORIGINAL_PDF' if helper_ok and api_ok and same_sources else 'FAIL' if failure else 'BLOCKED_RUNTIME_CAPABILITY'
    cgi_execution_observed = any(case.get('platform', {}).get('php_sapi') == 'cgi-fcgi' for case in api.get('cases', []))
    sodium_execution_observed = any(case.get('platform', {}).get('sodium') is True and case.get('platform', {}).get('php_sapi') == 'cgi-fcgi' for case in api.get('cases', []))
    report = {'schema': 'viksale-ap008-original-pdf-combined-isolated-tests/v1', 'status': status,
              'same_exact_candidate_sources': same_sources, 'source_pins': api.get('source_pins'),
              'vault_status': helper.get('status'), 'api_status': api.get('status'),
              'vault_counts': {k: helper.get(k) for k in ('passed', 'failed', 'blocked', 'total')},
              'api_counts': api.get('counts'), 'real_php_execution': cgi_execution_observed or bool(helper.get('platform', {}).get('php_version')),
              'real_sodium_execution': sodium_execution_observed, 'cgi_without_http_server': True,
              'sodium_evidence_note': 'Observed API case platform data is emitted only after real synthetic vs64SealBytes fixture generation.',
              'helper_process_contract_valid': not helper_process_bad, 'api_process_contract_valid': not api_process_bad,
              'real_database_access': False, 'real_key_access': False, 'real_case_pdf_access': False,
              'site_writes': 0, 'live_acceptance': False,
              'outputs': {name: pin((args.output_dir / name).read_bytes()) for name in ('VAULT_ISOLATED_TESTS.json', 'API_CGI_ISOLATED_TESTS.json')},
              'open_acceptance': ['real_roles_sessions_finance', 'production_storage_and_keys', 'web_php_hosting',
                                  'real_mysql_audit_durability', 'concurrent_quota', 'browser_download', 'network_delivery',
                                  'filesystem_substitution_race_not_deterministically_injected']}
    (args.output_dir / 'ORIGINAL_PDF_ISOLATED_TESTS.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': status, 'vault_status': helper.get('status'), 'api_status': api.get('status')}))
    raise SystemExit(0 if status == 'PASS_ISOLATED_ORIGINAL_PDF' else 3 if status == 'BLOCKED_RUNTIME_CAPABILITY' else 2)


if __name__ == '__main__':
    main()
