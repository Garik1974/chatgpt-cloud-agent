"""Pinned local PHP validation and five allowlisted Site Files SDK reads.

No site writes, database methods, browser, installers or persistent runtime.
The input bundle is prepared locally and must be pinned before publication.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path


EXPECTED_BUNDLE_SHA256 = 'ca0d5fab8eb8e86c995e28040afb2b08f729f6a424928f6550153280b25a5258'
EXPECTED_BUNDLE_SIZE = 367542
EXPECTED_MANIFEST_SHA256 = 'd2761f7d2023681284fc2fca4d52e5cd2c71f4b45a85108bff77714171671d9b'
EXPECTED_CONTEXT = {
    'stream_id': 'stream_224b355297',
    'repository': 'Garik1974/chatgpt-cloud-agent',
    'branch': 'main',
    'site': 'https://cc131013.tw1.ru',
}
PHP_VERSION = '8.3.37'
RUNTIME_URL = 'https://downloads.php.net/~windows/releases/archives/php-8.3.37-nts-Win32-vs16-x64.zip'
RUNTIME_SHA256 = '38808a798485e1c0938dfcce7e942131415fc6c7834f83a5a85a4c4edb5539d6'
RUNTIME_MAX_BYTES = 50 * 1024 * 1024
RUNTIME_MAX_EXPANDED = 256 * 1024 * 1024
DOWNLOAD_TIMEOUT = 20
DOWNLOAD_DEADLINE = 150
PROCESS_TIMEOUT = 25
PROCESS_OUTPUT_LIMIT = 256 * 1024
AUDIT_SOURCE_SHA256 = '6137750eeba161ea53769ac4a7a90c040645ff1582e320218ad0dca195e5c9f0'
INPUT_NAMES = frozenset({
    'after/api/v7/admin-dash-shop.php',
    'after/lib/dash/VsDashShop.php',
    'before/lib/dash/VsDashShop.php',
    'after/admin2/assets/vs-dash-shop.min.js',
    'after/Исходники_для_правок/vs-dash-shop.js',
    'after/admin-dash.php',
    'verify_reads.php',
    'audit_harness.php',
    'shop_home_acceptance.py',
    'patch_manifest.json',
    'README.md',
    'fin/verify_reads.php',
    'fin/after/admin-dash.php',
    'fin/reference/VsDashAccess.php',
    'fin/after/vs-dash.js',
    'fin/after/vs-dash.min.js',
    'fin/patch_manifest.json',
    'fin/source_manifest.json',
    'fin/README.md',
})
PHP_INPUTS = (
    'after/api/v7/admin-dash-shop.php', 'after/lib/dash/VsDashShop.php',
    'before/lib/dash/VsDashShop.php',
    'after/admin-dash.php', 'verify_reads.php', 'audit_harness.php',
    'fin/after/admin-dash.php', 'fin/verify_reads.php', 'fin/reference/VsDashAccess.php',
)
SOURCE_PINS = (
    ('api/v7/admin-dash-shop.php', 7858, '3bcfc3275ff8c5ed651408641c91b50983c48e95995594c366b24d52b930eb98'),
    ('lib/dash/VsDashShop.php', 111009, 'f5d23d50c1f88426e703282bafe1570209d4e8f50865b0760a9eae7ad3d78c0e'),
    ('admin2/assets/vs-dash-shop.min.js', 181109, '1fbdc55de59d15ccb7b09ea44bd4e58094350ffe6750c2c2ff871046cf41e574'),
    ('admin2/_layout.php', 15859, '9599a94ed7bfcebc83b6ada84a5e3c72281608ba73dbacc78a37de3dcba3e675'),
    ('api/v7/_shop_lib.php', 57717, 'f0c4d3192430e6eb7c372dc8eb26e9dafc606669685d03dba715cc3b4b257076'),
)
SHOP_REQUIRED_CHECKS = frozenset({
    'successful_zero_is_zero', 'successful_empty_rows_are_empty',
    'scope_restored_after_success', 'empty_aggregate_null_preserved',
    *('strict_rows_fail_' + x for x in ('prepare_throw', 'prepare_false', 'execute_throw', 'execute_false', 'rows_throw', 'silent_rows')),
    *('strict_value_fail_' + x for x in ('prepare_throw', 'prepare_false', 'execute_throw', 'execute_false', 'value_throw', 'silent_value')),
    'nonselect_blocked_before_prepare', 'outer_scope_enabled', 'nested_scope_enabled',
    'outer_scope_survives_inner_exit', 'nested_scope_restored',
    'legacy_helpers_keep_fallbacks_outside_scope', 'summary_does_not_allocate_manager',
    'existing_manager_number_read_only', 'manager_adapter_unchanged_outside_scope',
    'api_home_success', 'api_home_503', 'api_home_permission_precedes_read',
    'api_watchers_success', 'api_watchers_503', 'api_watchers_permission_precedes_read',
    'other_endpoint_fallback_preserved',
    'baseline_global_complaint_counts_reproduced', 'only_open_shop_complaints_counted',
    'two_complaint_selects_no_write', 'exact_shop_types_and_open_statuses',
    'overdue_strictly_before_now_not_future_window', 'business_deadline_sql_byte_identical',
    'complaints_endpoint_function_byte_identical', 'home_fixture_has_only_expected_tasks',
    'shipping_task_describes_age_not_deadline', 'complaint_task_routes_to_shop_category',
    'non_shop_only_fixture_is_zero',
})
AUDIT_CASES = (
    'empty_success_page_normalized', 'count_51_page_2_nonempty', 'count_query_failed',
    'count_success_null_value', 'rows_query_failed', 'count_51_page_2_empty_rows_success',
    'permission_denied_before_sql',
)
AUDIT_CHECKS = frozenset({
    'terminal_response', 'http_status', 'body_exact', 'query_sequence',
    'permission_first', 'no_sql_after_denial', 'no_rows_after_count_error',
    'no_internal_data_in_body', 'formatter_invocations', 'pages', 'items_shape',
})
FIN_CASES = (
    'owner_rows', 'accountant_rows', 'admin_rows', 'non_owner_id_cast_and_ignored_client_filters',
    'successful_empty', 'prepare_throw', 'prepare_false', 'execute_throw', 'execute_false',
    'fetch_throw', 'fetch_false', 'fetch_silent', 'gate_before_read', 'source_finance_gate_semantics',
)
DIAGNOSTIC_CLASSES = frozenset({
    'RuntimeException', 'Exception', 'Error', 'TypeError', 'ParseError', 'PDOException',
    'ErrorException', 'ValueError', 'ArgumentCountError', 'DivisionByZeroError', 'AssertionError',
    'UnhandledMatchError', 'AuditHarnessFailure', 'AuditHarnessResponse', 'FinLogResponse', 'ShopCapturedResult',
})
DIAGNOSTIC_IDS = SHOP_REQUIRED_CHECKS | frozenset({
    'complaint_status_predicate_missing', 'status_constant_extraction',
    'finance_gate_arguments', 'associative_rows', 'original_read_query_shape', 'source_case_found',
    'single_case_only', 'source_helper_found', 'role_row_count', 'gate_and_one_select', 'sections_bound',
    'non_owner_own_rows', 'name_adapter_preserved', 'json_projection_preserved', 'actor_id_cast',
    'successful_empty', 'explicit_unavailable', 'safe_error_message', 'gate_before_read',
    'finance_scope_even_in_setup', 'finance_allowed_role', 'admin_pass', 'response_missing',
    'wrong_permission_resource', 'wrong_actor', 'count_sql_changed', 'count_params_changed',
    'count_status_not_requested', 'rows_sql_order_limit_offset_changed', 'rows_params_changed',
    'rows_status_not_requested', 'time_mapping_changed', 'name_mapping_changed', 'tokenizer_unavailable',
    'audit_case_boundary_changed', 'unexpected_include', 'buffer_unbalanced', 'source_missing',
    'source_unreadable', 'source_hash_mismatch', 'audit_case_fallthrough', 'harness_warning',
})
DIAGNOSTIC_MAP = {name: name for name in DIAGNOSTIC_IDS}
DIAGNOSTIC_MAP.update({
    'function extraction failed': 'function_extraction_failed',
    'API switch extraction failed': 'api_switch_extraction_failed',
    'response missing': 'response_missing',
    'Shop read unavailable': 'unexpected_shop_read_unavailable',
    'Shop read-only scope': 'unexpected_shop_read_only_rejection',
    'synthetic': 'uncaught_synthetic_fixture_exception',
    'synthetic_response': 'uncaught_synthetic_response',
})


class PreflightError(RuntimeError):
    """Code is a fixed local enum, never a server exception message."""
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def require(condition: bool, code: str) -> None:
    if not condition:
        raise PreflightError(code)


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def fingerprint(path: Path) -> dict:
    digest = hashlib.sha256()
    size = 0
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            size += len(block)
            digest.update(block)
    return {'size_bytes': size, 'sha256': digest.hexdigest()}


def valid_pin(value) -> bool:
    return (isinstance(value, dict) and type(value.get('size_bytes')) is int and
            0 < value['size_bytes'] <= 4 * 1024 * 1024 and
            isinstance(value.get('sha256'), str) and
            re.fullmatch(r'[a-f0-9]{64}', value['sha256']) is not None)


def exception_safe(exc: BaseException) -> dict:
    result = {'error_type': type(exc).__name__}
    if isinstance(exc, PreflightError):
        result['error_code'] = exc.code
    if isinstance(exc, OSError) and type(getattr(exc, 'winerror', None)) is int:
        result['winerror'] = exc.winerror
    if isinstance(exc, urllib.error.HTTPError):
        result['http_status'] = exc.code
    return result


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as destination:
        json.dump(value, destination, ensure_ascii=False, indent=2)
        destination.write('\n')


def validate_environment(report: dict) -> tuple[Path, Path]:
    mapping = {
        'stream_id': 'CLOUD_AGENT_STREAM_ID', 'repository': 'CLOUD_AGENT_REPOSITORY',
        'branch': 'CLOUD_AGENT_BRANCH', 'site': 'CLOUD_AGENT_SITE_URL',
    }
    checks = {}
    for key, variable in mapping.items():
        value = os.environ.get(variable, '')
        if key == 'site':
            value = value.rstrip('/')
        checks[key] = value == EXPECTED_CONTEXT[key]
    report['context'] = dict(EXPECTED_CONTEXT)
    report['context_matches'] = checks
    require(all(checks.values()), 'job_context_mismatch')
    identifier = os.environ.get('CLOUD_AGENT_JOB_ID', '')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', identifier) is not None, 'job_id_invalid')
    report['job_id'] = identifier
    source = Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve()
    output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    require(source.is_dir() and output.is_dir() and source != output, 'job_directories_invalid')
    return source, output


def checked_members(archive: zipfile.ZipFile, allowed: frozenset | None,
                    max_entries: int, max_total: int, max_file: int) -> list:
    members = archive.infolist()
    require(0 < len(members) <= max_entries, 'archive_entry_limit')
    names, files, checked = set(), set(), []
    total = 0
    reserved = {'con', 'prn', 'aux', 'nul'} | {f'{prefix}{n}' for prefix in ('com', 'lpt') for n in range(1, 10)}
    for item in members:
        raw = item.filename
        require(raw and '\\' not in raw and not raw.startswith('/') and '\x00' not in raw,
                'archive_path_invalid')
        name = raw[:-1] if item.is_dir() else raw
        pieces = name.split('/')
        require(all(piece and piece not in ('.', '..') and piece == piece.rstrip(' .') and
                    not re.search(r'[<>:"|?*\x00-\x1f]', piece) and
                    piece.split('.')[0].casefold() not in reserved for piece in pieces), 'archive_path_invalid')
        folded = name.casefold()
        require(folded not in names, 'archive_duplicate_path')
        names.add(folded)
        mode = (item.external_attr >> 16) & 0xffff
        require(not stat.S_ISLNK(mode) and stat.S_IFMT(mode) in (0, stat.S_IFREG, stat.S_IFDIR),
                'archive_non_regular_entry')
        require(not item.flag_bits & 1, 'archive_encrypted_entry')
        require(item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), 'archive_compression_unknown')
        require(0 <= item.file_size <= max_file and item.compress_size >= 0, 'archive_file_limit')
        require(item.file_size <= max(1, item.compress_size) * 250, 'archive_ratio_limit')
        total += item.file_size
        require(total <= max_total, 'archive_total_limit')
        if allowed is not None:
            require(not item.is_dir() and name in allowed, 'input_archive_not_allowlisted')
        if not item.is_dir():
            files.add(folded)
        checked.append((item, name))
    for _, name in checked:
        parts = name.split('/')
        require(all('/'.join(parts[:n]).casefold() not in files for n in range(1, len(parts))),
                'archive_file_directory_collision')
    if allowed is not None:
        require({name for _, name in checked} == set(allowed), 'input_archive_member_set_mismatch')
    return checked


def extract_one(archive: zipfile.ZipFile, item: zipfile.ZipInfo, name: str, root: Path) -> None:
    target = root.joinpath(*name.split('/'))
    require(target.resolve().is_relative_to(root.resolve()), 'archive_escape')
    target.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with archive.open(item, 'r') as source, target.open('xb') as destination:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            count += len(block)
            require(count <= item.file_size, 'archive_expansion_mismatch')
            destination.write(block)
    require(count == item.file_size, 'archive_expansion_mismatch')


def prepare_bundle(input_dir: Path, work: Path, report: dict) -> tuple[Path, dict]:
    require(re.fullmatch(r'[a-f0-9]{64}', EXPECTED_BUNDLE_SHA256) is not None and EXPECTED_BUNDLE_SIZE > 0,
            'bundle_pin_not_frozen')
    archive_path = input_dir / 'test_bundle.zip'
    require(archive_path.is_file() and not archive_path.is_symlink(), 'bundle_not_regular_file')
    require(archive_path.stat().st_size == EXPECTED_BUNDLE_SIZE <= 12 * 1024 * 1024, 'bundle_size_mismatch')
    observed = fingerprint(archive_path)
    report['input_bundle'] = observed
    require(observed['sha256'] == EXPECTED_BUNDLE_SHA256, 'bundle_hash_mismatch')
    prepared = work / 'prepared'
    prepared.mkdir()
    with zipfile.ZipFile(archive_path) as archive:
        members = checked_members(archive, INPUT_NAMES | {'manifest.json'}, 32, 8 * 1024 * 1024, 4 * 1024 * 1024)
        for item, name in members:
            extract_one(archive, item, name, prepared)
    manifest_path = prepared / 'manifest.json'
    require(fingerprint(manifest_path)['sha256'] == EXPECTED_MANIFEST_SHA256, 'manifest_hash_mismatch')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    require(manifest.get('schema') == 'viksale-php-validation-bundle/v1' and
            manifest.get('context') == EXPECTED_CONTEXT, 'manifest_context_invalid')
    listed = manifest.get('files')
    require(isinstance(listed, list) and len(listed) == len(INPUT_NAMES), 'manifest_files_invalid')
    require(all(isinstance(entry, dict) and entry.get('path') in INPUT_NAMES for entry in listed), 'manifest_input_not_allowlisted')
    require({entry['path'] for entry in listed} == INPUT_NAMES, 'manifest_files_mismatch')
    report['input_files'] = []
    for entry in listed:
        require(valid_pin(entry), 'manifest_input_pin_invalid')
        expected = {key: entry[key] for key in ('size_bytes', 'sha256')}
        actual = fingerprint(prepared / entry['path'])
        require(actual == expected, 'input_file_integrity_mismatch')
        report['input_files'].append({'path': entry['path'], **actual, 'verified': True})
    require(fingerprint(prepared / 'after/admin-dash.php')['sha256'] == AUDIT_SOURCE_SHA256,
            'audit_source_pin_mismatch')
    required_source_pins = [{'remote_path': path, 'size_bytes': size, 'sha256': sha} for path, size, sha in SOURCE_PINS]
    require(manifest.get('source_reads') == required_source_pins, 'source_allowlist_mismatch')
    require(manifest.get('runtime', {}).get('sha256') == RUNTIME_SHA256 and
            manifest.get('runtime', {}).get('url') == RUNTIME_URL, 'runtime_manifest_mismatch')
    return prepared, manifest


def read_sources(work: Path, output: Path, report: dict) -> list[tuple[str, Path]]:
    result = {'status': 'started', 'sdk': 'sbx.files_v2', 'files': []}
    report['source_reads'] = result
    verified = []
    try:
        import sbx
        api = sbx.files_v2
        require(callable(getattr(api, 'capabilities', None)) and callable(getattr(api, 'read_to_file', None)),
                'sdk_read_methods_unavailable')
        caps = api.capabilities()
        features = caps.get('features') if isinstance(caps, dict) else None
        require(isinstance(features, dict) and features.get('sha256') is True, 'sdk_sha256_capability_unavailable')
        result['sha256_capability_verified'] = True
        for remote_path, size, sha in SOURCE_PINS:
            row = {'remote_path': remote_path, 'expected': {'size_bytes': size, 'sha256': sha}, 'status': 'started'}
            result['files'].append(row)
            try:
                local = work / 'source_reads' / Path(remote_path)
                local.parent.mkdir(parents=True, exist_ok=True)
                api.read_to_file(remote_path, str(local))
                require(local.is_file() and not local.is_symlink(), 'source_snapshot_not_regular_file')
                row['observed'] = fingerprint(local)
                row['matches_pin'] = row['observed'] == row['expected']
                row['snapshot_saved'] = False
                if row['matches_pin']:
                    target = output / 'source_snapshots' / Path(remote_path)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    require(not target.exists(), 'snapshot_output_exists')
                    shutil.copyfile(local, target)
                    require(fingerprint(target) == row['expected'], 'snapshot_output_hash_mismatch')
                    row.update(status='verified', snapshot_saved=True, artifact='source_snapshots/' + remote_path)
                    if remote_path.endswith('.php'):
                        verified.append(('source/' + remote_path, local))
                else:
                    # Unknown changed source stays private and is removed in finally.
                    row['status'] = 'baseline_mismatch'
            except Exception as exc:
                row.update(status='read_failed', **exception_safe(exc))
        result['status'] = 'verified' if all(row['status'] == 'verified' for row in result['files']) else 'incomplete'
    except Exception as exc:
        result.update(status='unavailable', **exception_safe(exc))
    return verified


class PinnedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        self.redirect_count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.redirect_count += 1
        parsed = urllib.parse.urlsplit(newurl)
        require(self.redirect_count <= 3 and parsed.scheme == 'https' and parsed.netloc == 'downloads.php.net'
                and not parsed.query and not parsed.fragment and parsed.path.endswith('/' + RUNTIME_URL.rsplit('/', 1)[1]),
                'runtime_redirect_not_allowed')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_runtime(work: Path, result: dict) -> Path:
    archive_path = work / 'php-runtime.zip'
    opener = urllib.request.build_opener(PinnedRedirectHandler())
    request = urllib.request.Request(RUNTIME_URL, headers={'Accept-Encoding': 'identity', 'User-Agent': 'VikSale-PHP-Preflight/1'})
    digest = hashlib.sha256()
    size = 0
    start = time.monotonic()
    with opener.open(request, timeout=DOWNLOAD_TIMEOUT) as response, archive_path.open('xb') as destination:
        require(response.status == 200, 'runtime_http_status')
        declared = response.headers.get('Content-Length')
        if declared is not None:
            require(declared.isdigit() and 0 < int(declared) <= RUNTIME_MAX_BYTES, 'runtime_content_length_invalid')
        require(response.headers.get('Content-Encoding', 'identity').lower() in ('', 'identity'), 'runtime_encoded_response')
        for block in iter(lambda: response.read(1024 * 1024), b''):
            require(time.monotonic() - start <= DOWNLOAD_DEADLINE, 'runtime_download_deadline')
            size += len(block)
            require(size <= RUNTIME_MAX_BYTES, 'runtime_download_size_limit')
            digest.update(block)
            destination.write(block)
    require(declared is None or size == int(declared), 'runtime_download_incomplete')
    require(size > 0 and digest.hexdigest() == RUNTIME_SHA256, 'runtime_archive_hash_mismatch')
    result['archive'] = {'size_bytes': size, 'sha256': digest.hexdigest(), 'verified': True}
    root = work / 'php-runtime'
    root.mkdir()
    with zipfile.ZipFile(archive_path) as archive:
        entries = checked_members(archive, None, 512, RUNTIME_MAX_EXPANDED, 96 * 1024 * 1024)
        selected = [(item, name) for item, name in entries if not item.is_dir() and '/' not in name
                    and (name.casefold() == 'php.exe' or name.casefold().endswith('.dll'))]
        require(any(name.casefold() == 'php.exe' for _, name in selected) and
                any(name.casefold() == 'php8.dll' for _, name in selected), 'runtime_root_files_missing')
        for item, name in selected:
            extract_one(archive, item, name, root)
    result['root_dll_count'] = sum(name.casefold().endswith('.dll') for _, name in selected)
    result['extracted_root_file_count'] = len(selected)
    result['exe'] = fingerprint(root / 'php.exe')
    return root / 'php.exe'


def php_environment(work: Path) -> dict:
    # Do not pass the Cloud Agent environment/credentials into the PHP child.
    child = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR') if key in os.environ}
    private_temp = work / 'php-temp'
    private_temp.mkdir(exist_ok=True)
    child.update(TEMP=str(private_temp), TMP=str(private_temp), PHP_INI_SCAN_DIR=str(private_temp))
    return child


def expected_oracle_logs(name: str) -> list[str]:
    """Exact intentional error_log output from the pinned synthetic cases."""
    require(name in ('shop_reads', 'audit', 'fin_log'), 'oracle_name_invalid')
    if name == 'audit':
        return []
    if name == 'fin_log':
        return ['dash59 fin_log read: RuntimeException'] * 7
    classes = ['PDOException', 'RuntimeException', 'PDOException',
               'RuntimeException', 'PDOException', 'RuntimeException']
    rows = lambda cls: 'dash59 shop rows: ' + cls + ' 072c7c72'
    val = lambda cls: 'dash59 shop val: ' + cls
    return ([rows(cls) for cls in classes] + [val(cls) for cls in classes] +
            [rows('PDOException'), val('PDOException'), val('RuntimeException'),
             'shop59 api home: RuntimeException', rows('RuntimeException'),
             'shop59 api watchers: RuntimeException', rows('PDOException')])


def run_php(php: Path, arguments: list[str], work: Path, oracle_name: str | None = None) -> tuple[dict, bytes]:
    # Error text is captured privately; only fixed enums and line numbers are
    # reported. No PHP process output is printed or saved verbatim.
    options = [str(php), '-n', '-d', 'display_errors=1', '-d', 'log_errors=0', '-d', 'html_errors=0',
               '-d', 'allow_url_fopen=0', '-d', 'allow_url_include=0', '-d', 'auto_prepend_file=',
               '-d', 'auto_append_file=', '-d', 'memory_limit=128M', '-d', 'max_execution_time=20',
               '-d', 'open_basedir=' + str(work)]
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    result = {'status': 'started'}
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.SetErrorMode.argtypes = [ctypes.c_uint]
    kernel32.SetErrorMode.restype = ctypes.c_uint
    previous_mode = kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    try:
        try:
            process = subprocess.run(options + arguments, cwd=str(php.parent), env=php_environment(work),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     timeout=PROCESS_TIMEOUT, check=False, creationflags=flags)
        except subprocess.TimeoutExpired:
            result.update(status='unavailable', diagnostic='php_process_timeout')
            return result, b''
        except OSError as exc:
            diagnostic = {126: 'runtime_dependency_missing', 193: 'runtime_image_or_architecture_invalid',
                          216: 'runtime_architecture_invalid', 14001: 'runtime_side_by_side_dependency_missing'}.get(
                              getattr(exc, 'winerror', None), 'runtime_process_launch_failed')
            result.update(status='unavailable', diagnostic=diagnostic, **exception_safe(exc))
            return result, b''
        unsigned = process.returncode & 0xffffffff
        result.update(returncode=process.returncode, stdout_bytes=len(process.stdout), stderr_bytes=len(process.stderr),
                      stderr_present=bool(process.stderr))
        require(len(process.stdout) <= PROCESS_OUTPUT_LIMIT and len(process.stderr) <= PROCESS_OUTPUT_LIMIT,
                'php_output_limit')
        diagnostic = {
            0xc0000135: 'runtime_dependency_missing', 0xc000007b: 'runtime_image_or_architecture_invalid',
            0xc0000142: 'runtime_initialization_failed', 0xc0000139: 'runtime_dependency_entrypoint_missing',
            0xc0000005: 'runtime_process_crashed',
        }.get(unsigned)
        if diagnostic:
            result.update(status='unavailable', diagnostic=diagnostic)
            return result, b''
        result['status'] = 'completed'
        if oracle_name is not None:
            expected_logs = expected_oracle_logs(oracle_name)
            try:
                observed_logs = process.stderr.decode('utf-8').splitlines()
                expected_logs_verified = observed_logs == expected_logs
            except UnicodeError:
                observed_logs = []
                expected_logs_verified = False
            result['expected_fixture_logs_verified'] = expected_logs_verified
            result['expected_fixture_log_count'] = len(expected_logs)
            result['observed_stderr_line_count'] = len(observed_logs)
            # Never export unknown text, local paths or fixture contents.
        message = (process.stdout + b'\n' + process.stderr).decode('utf-8', errors='replace')
        result['parse_error_present'] = bool(re.search(r'\bParse error\b|\bsyntax error\b', message, re.I))
        if result['parse_error_present']:
            lines = re.findall(r'\b(?:on\s+)?line\s+(\d+)\b', message)
            if lines:
                result['parse_error_line'] = int(lines[-1])
        return result, process.stdout
    finally:
        kernel32.SetErrorMode(previous_mode)


def inspect_shop_result(raw: bytes) -> dict:
    data = json.loads(raw.decode('utf-8'))
    require(isinstance(data, dict) and data.get('schema') == 'viksale-shop-isolated-reads/v1' and
            type(data.get('ok')) is bool and data.get('fake_database_only') is True, 'shop_oracle_output_shape')
    checks = data.get('checks')
    require(isinstance(checks, list) and len(checks) <= 128 and
            all(isinstance(name, str) and re.fullmatch(r'[a-z][a-z0-9_]{0,99}', name) for name in checks),
            'shop_oracle_checks_shape')
    return {'schema': data['schema'], 'ok': data['ok'], 'fake_database_only': True,
            'required_checks_present': SHOP_REQUIRED_CHECKS.issubset(checks) and
            checks.count('exact_shop_types_and_open_statuses') == 2, 'check_count': len(checks), 'checks': checks}


def php_string(value: str) -> str:
    return "'" + value.replace('\\', '\\\\').replace("'", "\\'") + "'"


def oracle_launcher(name: str) -> str:
    require(name in ('shop_reads', 'audit', 'fin_log'), 'oracle_name_invalid')
    # This wrapper includes only the already-pinned test harness. Each harness
    # reads site source as text and executes its isolated, fake-helper fragment.
    code_map = php_string(json.dumps(DIAGNOSTIC_MAP, separators=(',', ':')))
    classes = php_string(json.dumps(sorted(DIAGNOSTIC_CLASSES)))
    return (
        '$codes=json_decode(' + code_map + ',true);$classes=json_decode(' + classes + ',true);'
        '$oracle=' + php_string(name) + ';'
        'set_exception_handler(static function(Throwable $e)use($codes,$classes,$oracle){'
        '$class=get_class($e);$id=$codes[$e->getMessage()]??"unclassified_failure";'
        '$where=strpos($e->getFile(),"eval()\'d code")!==false?"extracted_source":"harness";'
        'echo json_encode(["schema"=>"viksale-isolated-oracle-failure/v1","oracle"=>$oracle,'
        '"status"=>"failed","error_class"=>in_array($class,$classes,true)?$class:"OtherThrowable",'
        '"error_line"=>$e->getLine(),"check"=>$id,"location"=>$where,"database_connections"=>false]);exit(10);});'
        '$target=$argv[1];array_shift($argv);$argc=count($argv);require $target;'
    )


def inspect_oracle_failure(raw: bytes, name: str) -> dict | None:
    try:
        data = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeError):
        return None
    if not isinstance(data, dict) or data.get('schema') != 'viksale-isolated-oracle-failure/v1':
        return None
    require(data.get('oracle') == name and data.get('status') == 'failed' and
            data.get('error_class') in DIAGNOSTIC_CLASSES | {'OtherThrowable'} and
            type(data.get('error_line')) is int and 0 <= data['error_line'] < 1000000 and
            data.get('check') in set(DIAGNOSTIC_MAP.values()) | {'unclassified_failure'} and
            data.get('location') in ('harness', 'extracted_source') and data.get('database_connections') is False,
            'oracle_failure_output_shape')
    return {key: data[key] for key in ('schema', 'oracle', 'status', 'error_class', 'error_line', 'check', 'location', 'database_connections')}


def inspect_fin_result(raw: bytes) -> dict:
    data = json.loads(raw.decode('utf-8'))
    require(isinstance(data, dict) and data.get('stage_id') == 'AP-024' and
            data.get('mode') == 'isolated_synthetic_stubs' and data.get('database_access') is False and
            data.get('mail_access') is False and type(data.get('passed')) is bool, 'fin_oracle_output_shape')
    cases = data.get('cases')
    require(isinstance(cases, list) and len(cases) == len(FIN_CASES) and
            all(isinstance(row, dict) and type(row.get('passed')) is bool for row in cases) and
            [row.get('case') for row in cases] == list(FIN_CASES), 'fin_oracle_cases_mismatch')
    return {'stage_id': 'AP-024', 'mode': 'isolated_synthetic_stubs', 'database_access': False, 'mail_access': False,
            'passed': data['passed'], 'case_count': len(cases),
            'cases': [{'case': row['case'], 'passed': row['passed']} for row in cases]}


def inspect_audit_result(raw: bytes) -> dict:
    data = json.loads(raw.decode('utf-8'))
    require(isinstance(data, dict) and data.get('schema') == 'viksale-audit-isolated-tests/v1' and
            data.get('status') in ('passed', 'failed', 'blocked') and data.get('uses_real_database') is False,
            'audit_oracle_output_shape')
    if data['status'] == 'blocked':
        reason = data.get('reason')
        return {'schema': data['schema'], 'status': 'blocked', 'uses_real_database': False,
                'test_count': 7, 'passed_count': 0, 'diagnostic': 'audit_harness_blocked',
                'reason': reason if reason in DIAGNOSTIC_IDS | DIAGNOSTIC_CLASSES else 'unclassified_failure'}
    require(data.get('source_sha256') == AUDIT_SOURCE_SHA256 and data.get('php_version') == PHP_VERSION and
            data.get('full_source_parsed') is True and data.get('test_count') == 7 and
            type(data.get('passed_count')) is int and 0 <= data['passed_count'] <= 7,
            'audit_oracle_metadata_mismatch')
    rows = data.get('results')
    require(isinstance(rows, list) and len(rows) == 7 and
            [row.get('case') for row in rows if isinstance(row, dict)] == list(AUDIT_CASES), 'audit_oracle_cases_mismatch')
    safe = []
    for row in rows:
        checks = row.get('checks')
        require(isinstance(checks, dict) and set(checks) == AUDIT_CHECKS and
                all(type(value) is bool for value in checks.values()) and type(row.get('passed')) is bool and
                row.get('status') in (200, 403, 503) and type(row.get('query_count')) is int and
                0 <= row['query_count'] <= 2 and row.get('query_sequence') in ([], ['count'], ['count', 'rows']) and
                row.get('offset') in (None, 0, 50), 'audit_oracle_case_shape')
        safe.append({key: row[key] for key in ('case', 'passed', 'status', 'checks', 'query_count', 'query_sequence', 'offset')})
        safe[-1]['failure_present'] = row.get('failure') is not None
        # Body is deliberately not exported; body_exact/items_shape/pages were
        # checked by the pinned harness against its synthetic fixture values.
    return {'schema': data['schema'], 'status': data['status'], 'php_version': PHP_VERSION,
            'source_sha256': AUDIT_SOURCE_SHA256, 'full_source_parsed': True,
            'uses_real_database': False, 'formatters_are_doubles': data.get('formatters_are_doubles') is True,
            'test_count': 7, 'passed_count': data['passed_count'], 'results': safe}


def validate_php(work: Path, prepared: Path, sources: list, output: Path, report: dict) -> None:
    result = {'status': 'started', 'php_version_expected': PHP_VERSION, 'runtime_scope': 'temporary_job_directory',
              'installer_used': False, 'parent_path_changed': False, 'site_blocker': False}
    report['php_validation'] = result
    try:
        require(os.name == 'nt' and struct.calcsize('P') == 8, 'windows_x64_runtime_required')
        result['stage'] = 'download_runtime'
        php = download_runtime(work, result)
        result['stage'] = 'runtime_probe'
        probe_code = ('echo json_encode(["php_version"=>PHP_VERSION,"php_version_id"=>PHP_VERSION_ID,'
                      '"cli"=>PHP_SAPI==="cli","windows"=>PHP_OS_FAMILY==="Windows",'
                      '"x64"=>PHP_INT_SIZE===8,"nts"=>!PHP_ZTS,'
                      '"pdo_statement"=>class_exists("PDOStatement"),"tokenizer"=>function_exists("token_get_all"),'
                      '"ini_ignored"=>php_ini_loaded_file()===false]);')
        meta, raw = run_php(php, ['-r', probe_code], work)
        result['probe_process'] = meta
        require(meta.get('status') == 'completed' and meta.get('returncode') == 0 and not meta.get('stderr_present'),
                'runtime_probe_failed')
        probe = json.loads(raw.decode('utf-8'))
        require(isinstance(probe, dict) and probe.get('php_version') == PHP_VERSION and probe.get('php_version_id') == 80337,
                'runtime_version_mismatch')
        keys = ('cli', 'windows', 'x64', 'nts', 'pdo_statement', 'tokenizer', 'ini_ignored')
        require(all(type(probe.get(key)) is bool for key in keys), 'runtime_probe_shape')
        result['probe'] = {'php_version': PHP_VERSION, **{key: probe[key] for key in keys}}
        require(all(probe[key] for key in keys), 'runtime_required_component_missing')
        result['stage'] = 'php_lint'
        result['lint'] = []
        for label, file in [(name, prepared / name) for name in PHP_INPUTS] + sources:
            meta, _ = run_php(php, ['-l', str(file)], work)
            meta.update(file=label, passed=meta.get('status') == 'completed' and meta.get('returncode') == 0
                        and not meta.get('stderr_present') and not meta.get('parse_error_present'))
            result['lint'].append(meta)
        if not all(item['passed'] for item in result['lint']):
            unavailable = any(item['status'] == 'unavailable' for item in result['lint'])
            result.update(status='unavailable' if unavailable else 'failed',
                          diagnostic='php_lint_runtime_unavailable' if unavailable else 'php_lint_failed',
                          failure_scope='local_runtime' if unavailable else 'local_source_syntax')
            return
        result['stage'] = 'isolated_oracles'
        result['oracles'] = []
        cases = (
            ('shop_reads', ['verify_reads.php'], inspect_shop_result, 'shop_isolated_tests.json'),
            ('audit', ['audit_harness.php', 'after/admin-dash.php', AUDIT_SOURCE_SHA256], inspect_audit_result, 'audit_isolated_tests.json'),
            ('fin_log', ['fin/verify_reads.php'], inspect_fin_result, 'fin_isolated_tests.json'),
        )
        for name, args, inspect_result, artifact in cases:
            argv = ['-r', oracle_launcher(name), '--', str(prepared / args[0])] + ([str(prepared / args[1]), args[2]] if name == 'audit' else [])
            meta, raw = run_php(php, argv, work, oracle_name=name)
            item = {'name': name, 'process': meta, 'passed': False}
            result['oracles'].append(item)
            if meta.get('status') != 'completed':
                item['diagnostic'] = 'oracle_process_unavailable'
                continue
            try:
                failure = inspect_oracle_failure(raw, name)
                if failure is not None:
                    item['diagnostic'] = 'isolated_harness_failure'
                    item['failure'] = failure
                    failure['process'] = meta
                    save_json(output / artifact, failure)
                    item['artifact'] = artifact
                    continue
                safe = inspect_result(raw)
                if name == 'shop_reads':
                    item['passed'] = meta.get('returncode') == 0 and meta.get('expected_fixture_logs_verified') is True and safe['ok'] and safe['required_checks_present']
                elif name == 'audit':
                    item['passed'] = (meta.get('returncode') == 0 and meta.get('expected_fixture_logs_verified') is True and safe['status'] == 'passed' and
                                      safe['passed_count'] == 7 and all(row['passed'] and all(row['checks'].values()) and
                                      not row['failure_present'] for row in safe.get('results', [])))
                else:
                    item['passed'] = meta.get('returncode') == 0 and meta.get('expected_fixture_logs_verified') is True and safe['passed'] and all(row['passed'] for row in safe['cases'])
                safe['process'] = meta
                save_json(output / artifact, safe)
                item['artifact'] = artifact
            except Exception as exc:
                item.update(diagnostic='oracle_output_not_accepted', **exception_safe(exc))
        runtime_unavailable = any(item['process']['status'] == 'unavailable' for item in result['oracles'])
        result.update(status='unavailable' if runtime_unavailable else 'passed' if all(item['passed'] for item in result['oracles']) else 'failed', stage='finished')
        if result['status'] != 'passed':
            result['failure_scope'] = 'local_runtime' if runtime_unavailable else 'isolated_prepared_patch_contract'
    except Exception as exc:
        # Missing runtime/DLL/tooling is not a defect found on the live site.
        result.update(status='unavailable', failure_scope='local_runtime', **exception_safe(exc))


def main() -> int:
    report = {'schema': 'viksale-php-preflight/v1', 'started_at': stamp(), 'status': 'started',
              'site_writes': False, 'database_connections': False, 'browser_used': False,
              'test_database': 'synthetic_stubs_only', 'raw_process_output_saved': False,
              'prepared_stages': ['AP-043', 'AP-024'], 'regression_stage': 'AP-122'}
    temporary = None
    output = None
    exit_code = 2
    try:
        source, output = validate_environment(report)
        require(not (output / 'php_preflight_report.json').exists(), 'report_output_exists')
        # Temporary binaries stay under this job's input directory, never under
        # Cloud Agent's installation, PATH or collected artifact directory.
        temporary = tempfile.TemporaryDirectory(prefix='php-preflight-', dir=str(source))
        work = Path(temporary.name)
        prepared, _ = prepare_bundle(source, work, report)
        report['stage'] = 'source_reads'
        save_json(output / 'php_preflight_report.json', report)
        print(json.dumps({'stage': 'source_reads', 'input_bundle_verified': True}))
        sources = read_sources(work, output, report)
        report['stage'] = 'php_validation'
        save_json(output / 'php_preflight_report.json', report)
        print(json.dumps({'stage': 'php_validation', 'source_reads_status': report['source_reads']['status']}))
        validate_php(work, prepared, sources, output, report)
        php_status = report['php_validation']['status']
        source_status = report['source_reads']['status']
        if php_status == 'passed' and source_status == 'verified':
            report.update(status='passed', failure_scope='none')
            exit_code = 0
        elif php_status == 'failed':
            report.update(status='failed', failure_scope='prepared_patch_validation')
            exit_code = 1
        else:
            report.update(status='incomplete', failure_scope='local_runtime' if php_status == 'unavailable' else 'source_baseline')
    except Exception as exc:
        report.update(status='blocked', failure_scope='job_input_or_context', **exception_safe(exc))
    finally:
        if temporary is not None:
            try:
                temporary.cleanup()
                report['temporary_cleanup_verified'] = not Path(temporary.name).exists()
                if not report['temporary_cleanup_verified']:
                    report.update(status='incomplete', failure_scope='job_cleanup')
                    exit_code = 2
            except Exception as exc:
                report.update(status='incomplete', temporary_cleanup_verified=False,
                              cleanup_error_type=type(exc).__name__, failure_scope='job_cleanup')
                exit_code = 2
        else:
            report['temporary_cleanup_verified'] = True
        report['finished_at'] = stamp()
        report['stage'] = 'finished'
        if output is not None:
            try:
                save_json(output / 'php_preflight_report.json', report)
            except Exception as exc:
                report.update(status='incomplete', report_write_error_type=type(exc).__name__)
                exit_code = 2
        print(json.dumps({'schema': report['schema'], 'status': report['status'],
                          'failure_scope': report.get('failure_scope'),
                          'error_code': report.get('error_code'), 'error_type': report.get('error_type'),
                          'temporary_cleanup_verified': report['temporary_cleanup_verified'],
                          'site_writes': False, 'database_connections': False, 'browser_used': False}))
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
