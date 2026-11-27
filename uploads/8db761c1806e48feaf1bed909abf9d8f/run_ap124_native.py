"""AP124 native-only PHP acceptance in a private Windows Cloud Agent workspace.

Run the immutable worker PHP harness directly through the proven AP108 runtime
helpers. Never initialize its AP108 suite runner or import application bootstrap.
No site SDK, browser, live database, provider or queue API is used.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import sys
import time
from urllib.parse import urlsplit
import zipfile

SOURCE_COMMIT = '51c8792ac7c7a5e85f54c284ecce34046aba465d'
WORKER_BASE = '96d1b05d76150d2398a23817120ebdebd003c001'
PKG = '59_Новый дашборд ВикСейл Admin/1_Файлы_для_сайта/'
HELPER = 'runtime/ap108_native_php.py'
HARNESS = 'tests/backend/native_harness.php'
MODULE_SHA = '605a4d40dcc9c8ede4bbf2d350bd98072392d57d2c50547623c3c41175a372ac'
PACKAGE_FILES = {
    'candidate/lib/dash/VsDashAccess.php': (49867, 'ba22cbe22b2fa3cec1bdd54100d7ad33407139ee283550a6cbd8379f4ffa1689'),
    'candidate/' + PKG + 'lib/dash/VsDashAccess.php': (49867, 'ba22cbe22b2fa3cec1bdd54100d7ad33407139ee283550a6cbd8379f4ffa1689'),
    'candidate/api/v7/admin-dash.php': (30382, '4cfadad4b66e1cedc8077447ee7917ebd5d49778c6fc5619a27be1a49fce83a1'),
    'candidate/' + PKG + 'api/v7/admin-dash.php': (31193, 'f439d23f0fc91ef650aac7afebbf20c4bbe038ffd9472e6c07d89b49f6ffc819'),
    'sources/lib/dash/VsDashAccess.php': (42848, '3fbd199c209d958091fc0bbab369791672210e688fdf5d6d063849b4105e34bc'),
    'sources/lib/dash/VsDash.php': (57918, 'e1faa8395a23333cb2bfe278c7756737d50de71f95c9bea47a7e4bde547ed1e2'),
    'sources/api/v7/_lk_common.php': (27998, '91a998cc064f2a5e99e075f64a0d060795d648fc37fcaa23324ecc91c7724bf4'),
    'fixtures/backend/chain.json': (2008629, 'bc87c31f9153a0f7c0e2efba9a349721bc7af4466e03573189408a04ced353a9'),
    HARNESS: (26728, 'a5440462d795233b57d9ae50bdeff09e68f5bace9895b3f021af5308c03b0709'),
    HELPER: (50176, MODULE_SHA),
}
CANDIDATE_PHP = tuple(path for path in PACKAGE_FILES if path.startswith('candidate/'))
CASE_NAMES = [
    'baseline_COUNT_error_is_false_empty',
    'baseline_verify_error_is_false_ok',
    *['query_total_' + str(n) for n in (0, 1, 50, 51)],
    'query_clamps_last_and_invalid_page',
    'query_failed_COUNT_never_success_zero',
    'query_failed_SELECT_never_success_empty',
    'query_failed_SELECT_at_total_zero_is_not_empty_success',
    'strict_helpers_reject_false_ok_even_valid_zero_and_empty',
    'query_retention_count_change_is_error',
    'query_wrong_cardinality_is_error',
    'UTC_filters_leap_date_and_action_binding',
    'invalid_date_range_and_filters_rejected',
    'JSON_null_false_zero_object_and_deleted_actor',
    'malformed_JSON_and_unsafe_id_fail_closed',
    'actors_actual_history_deleted_names_and_limit',
    'actors_source_failure_is_error',
    *['verify_coverage_' + str(n) for n in (0, 4999, 5000, 5001)],
    'verify_corrupt_inside_and_beyond_cap',
    'verify_preserves_nonzero_first_anchor_and_detects_link',
    'verify_read_failure_is_not_empty_ok',
    'CSV_formula_UTF8_false_zero_and_receipt',
    'CSV_zero_is_header_only_success',
    'CSV_100000_limit_200_pages',
    'CSV_100001_refused_before_headers',
    'CSV_later_page_failure_has_no_partial_output',
    'CSV_short_BOM_write_is_failure',
    'package_readers_same_behavior',
    *[namespace + suffix for namespace in ('AP124RuntimeRoute', 'AP124PackageRoute') for suffix in (
        '_off_has_coherent_metadata_no_DB',
        '_act_maps_to_action_and_no_max_id_input',
        '_accountant_export_early403',
        '_admin_setup_owner_gate404_inert_alert',
        '_login_and_journal_gates_before_reads',
        '_CSV_writer_before_stub_unchanged',
        '_read_failure_maps503',
        '_all_nonowner_fixture_roles_setup_modes_and_verify',
        '_owner_real_gates_valid_and_session_actor_mismatch')],
    'view_as_denies_CSV_before_owner_route',
    'view_as_admin_read_still_owner_only404',
    'unbound_DB_HTTP_mail_writer_tripwires',
]
CASE_CATEGORIES = {'baseline_reproduction': 2, 'candidate': 31, 'route': 20, 'isolation': 1}
EXPECTED_SCHEMA = 'ap124-native-php-results/v1'
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_MANIFEST_BYTES = 128 * 1024
MAX_REPORT_BYTES = 2 * 1024 * 1024


class AP124GateError(RuntimeError):
    pass


def require(ok, code):
    if not ok:
        raise AP124GateError(code)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def fingerprint(data):
    return {'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def expected_pin(name):
    size, digest = PACKAGE_FILES[name]
    return {'size_bytes': size, 'sha256': digest}


def read_regular(path, limit):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= limit,
            'file_not_regular_or_outside_size_limit')
    data = path.read_bytes()
    require(0 < len(data) <= limit, 'file_read_size_limit')
    return data


def validate_manifest(value):
    require(type(value) is dict and value.get('schema') == 'ap124-native-input-manifest/v1'
            and value.get('source_commit') == SOURCE_COMMIT and value.get('worker_base_commit') == WORKER_BASE,
            'manifest_identity_mismatch')
    rows = value.get('files')
    require(type(rows) is list and len(rows) == len(PACKAGE_FILES)
            and {row['path'] for row in rows} == set(PACKAGE_FILES), 'manifest_inventory_mismatch')
    require(all({k: row[k] for k in ('size_bytes', 'sha256')} == expected_pin(row['path']) for row in rows),
            'manifest_source_pin_mismatch')
    contract = value.get('native_contract', {})
    require(contract.get('schema') == EXPECTED_SCHEMA and contract.get('case_names') == CASE_NAMES
            and contract.get('categories') == CASE_CATEGORIES and contract.get('case_count') == 54
            and contract.get('harness_changed') is False, 'manifest_harness_contract_mismatch')


def unpack_verified(archive, manifest, package_sha):
    require(re.fullmatch(r'[0-9a-f]{64}', package_sha) is not None, 'archive_digest_invalid')
    raw = read_regular(archive, MAX_ARCHIVE_BYTES)
    require(hashlib.sha256(raw).hexdigest() == package_sha, 'archive_digest_mismatch')
    payload = {}
    with zipfile.ZipFile(archive) as z:
        rows = z.infolist()
        require(len(rows) == len(PACKAGE_FILES) and {row.filename for row in rows} == set(PACKAGE_FILES),
                'archive_inventory_mismatch')
        require(len({row.filename.casefold() for row in rows}) == len(rows), 'archive_case_collision')
        for row in rows:
            name = row.filename
            parts = PurePosixPath(name).parts
            mode = row.external_attr >> 16
            require(not name.startswith('/') and '\\' not in name
                    and all(part not in ('', '.', '..') for part in parts)
                    and not row.is_dir() and not row.flag_bits & 1
                    and stat.S_IFMT(mode) in (0, stat.S_IFREG) and not stat.S_ISLNK(mode)
                    and row.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    and row.file_size == PACKAGE_FILES[name][0], 'archive_member_invalid')
            data = z.read(row)
            require(fingerprint(data) == expected_pin(name), 'archive_member_pin_mismatch')
            payload[name] = data
    return payload


def validate_harness_result(result):
    require(type(result) is dict and result.get('schema') == EXPECTED_SCHEMA
            and result.get('php') == '8.3.37'
            and result.get('execution') == 'ACTUAL_CANDIDATE_FUNCTIONS', 'harness_result_identity_invalid')
    require(all(result.get(name) is False for name in ('bootstrap_loaded', 'real_db', 'real_http',
                                                      'real_mail', 'real_audit_write')), 'harness_isolation_receipt_invalid')
    rows = result.get('results')
    require(type(rows) is list and len(rows) == 54 and [row.get('name') for row in rows] == CASE_NAMES,
            'harness_case_inventory_mismatch')
    require(dict(Counter(row.get('category') for row in rows)) == CASE_CATEGORIES,
            'harness_case_categories_mismatch')
    require(type(result.get('passed')) is int and type(result.get('failed')) is int
            and result['passed'] == 54 and result['failed'] == 0
            and all(row.get('status') == 'PASS' for row in rows), 'harness_cases_failed')


def save_exclusive(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--package-zip', type=Path, required=True)
    parser.add_argument('--package-sha256', required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--runtime-archive', type=Path)
    parser.add_argument('--allow-runtime-download', action='store_true')
    args = parser.parse_args()
    report = {'schema': 'ap124-isolated-native-php/v1', 'status': 'NOT_RUN', 'native_tests_status': 'NOT_RUN',
              'job_id': args.job_id, 'started_at_utc': stamp(), 'source_commit': SOURCE_COMMIT,
              'worker_base_commit': WORKER_BASE, 'stage_completed': False,
              'site_calls': 0, 'site_writes': 0, 'direct_site_db_operations': 0, 'browser_calls': 0,
              'input_package_sha256': args.package_sha256, 'input_manifest_sha256': args.manifest_sha256,
              'lint': [], 'cases': {'expected': 54, 'executed': 0, 'passed': None, 'failed': None},
              'cleanup': {}, 'scope': 'Four AP124 PHP candidates and the immutable worker harness with synthetic dependencies only',
              'coverage': {'actual_php_functions': 'NOT_RUN', 'real_sql_or_pdo_for_ap124': 'NOT_RUN',
                           'full_application_bootstrap': 'NOT_RUN', 'native_browser': 'NOT_RUN', 'live_acceptance': 'NOT_RUN'}}
    native = work = output = bootstrap = run = None
    bootstrap_created = False
    exit_code = 2
    try:
        require(os.name == 'nt' and struct.calcsize('P') == 8, 'windows_x64_required')
        require(re.fullmatch(r'[0-9a-f]{32}', args.job_id) is not None
                and os.environ.get('CLOUD_AGENT_JOB_ID') == args.job_id, 'job_id_mismatch')
        require(os.environ.get('CLOUD_AGENT_STREAM_ID') == 'stream_224b355297'
                and os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
                and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'queue_context_mismatch')
        site = urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', ''))
        require(site.scheme == 'https' and site.netloc == 'cc131013.tw1.ru'
                and site.path in ('', '/') and not site.query and not site.fragment, 'site_context_mismatch')
        inp, out = Path(os.environ['CLOUD_AGENT_INPUT_DIR']), Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
        require(inp.is_absolute() and out.is_absolute() and inp.is_dir() and out.is_dir()
                and not inp.is_symlink() and not out.is_symlink() and inp.resolve() != out.resolve(),
                'job_directories_invalid')
        inp, out = inp.resolve(), out.resolve()
        for path in (args.package_zip, args.manifest):
            require(path.is_absolute() and path.parent.resolve() == inp and not path.is_symlink(), 'input_path_outside_job')
        require(args.output_dir.is_absolute() and args.output_dir.parent.resolve() == out
                and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', args.output_dir.name) is not None
                and not args.output_dir.exists() and not args.output_dir.is_symlink(), 'output_not_new_job_child')
        args.output_dir.mkdir()
        output = args.output_dir
        raw_manifest = read_regular(args.manifest, MAX_MANIFEST_BYTES)
        require(re.fullmatch(r'[0-9a-f]{64}', args.manifest_sha256) is not None
                and hashlib.sha256(raw_manifest).hexdigest() == args.manifest_sha256, 'manifest_digest_mismatch')
        manifest = json.loads(raw_manifest)
        validate_manifest(manifest)
        payload = unpack_verified(args.package_zip, manifest, args.package_sha256)
        report['input_files'] = manifest['files']

        # Only the immutable, pinned helper is briefly materialized in job input.
        # All project source files are extracted later into the helper's private DACL directory.
        bootstrap = inp / ('ap124-runtime-helper-' + args.job_id + '.py')
        require(not bootstrap.exists() and not bootstrap.is_symlink(), 'helper_destination_exists')
        with bootstrap.open('xb') as stream:
            bootstrap_created = True
            stream.write(payload[HELPER])
        require(fingerprint(read_regular(bootstrap, 128 * 1024)) == expected_pin(HELPER), 'helper_write_pin_mismatch')
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location('ap124_pinned_runtime_helpers', bootstrap)
        require(spec is not None and spec.loader is not None, 'helper_loader_unavailable')
        native = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(native)
        work = native.private_directory()
        for name in ('control', 'run', 'run/temp', 'empty-ini'):
            (work / name).mkdir()
        run = work / 'run'
        for name, data in payload.items():
            if name == HELPER:
                continue
            target = run / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(data)
        (run / 'results/backend').mkdir(parents=True)
        report['input_source_files_verified_before_execution'] = all(
            fingerprint(read_regular(run / name, 4 * 1024 * 1024)) == expected_pin(name)
            for name in PACKAGE_FILES if name != HELPER)
        require(report['input_source_files_verified_before_execution'], 'private_source_pin_mismatch')

        supplied = args.runtime_archive
        if supplied is not None:
            require(supplied.is_absolute() and supplied.parent.resolve() == inp
                    and supplied.is_file() and not supplied.is_symlink(), 'runtime_archive_outside_job')
        runtime_archive = native.obtain_runtime_archive(work, supplied, args.allow_runtime_download)
        php, extensions, runtime = native.extract_runtime(runtime_archive, work)
        config = {'work': str(work), 'run_root': str(run), 'php': str(php), 'extensions': extensions}
        valid, probe = native.probe_runtime(config, work)
        report['runtime'] = {**runtime, 'probe': probe}
        require(valid and probe['capabilities'].get('version') == '8.3.37', 'isolated_php_runtime_unavailable')
        env = native.child_environment(work, run / 'temp')
        for path in (*CANDIDATE_PHP, HARNESS):
            process, stdout, stderr = native.run_bounded(native.php_options(config) + ['-l', str(run / path)],
                                                       run, env, work / 'control', 25, 128 * 1024)
            passed = process.get('status') == 'COMPLETED' and process.get('returncode') == 0
            passed = passed and not stderr and b'No syntax errors detected' in stdout
            lint = {'path': path, 'kind': 'candidate' if path in CANDIDATE_PHP else 'harness',
                    'process': process, 'passed': passed}
            if not passed:
                lint['diagnostic'] = native.scrub_paths((stdout + stderr)[-8192:].decode('utf-8', 'replace'), work)
            report['lint'].append(lint)
            require(passed, 'native_php_lint_failed')

        report['native_tests_status'] = 'RUNNING'
        report['coverage']['actual_php_functions'] = 'ATTEMPTED'
        process, stdout, stderr = native.run_bounded(native.php_options(config) + [str(run / HARNESS)],
                                                   run, env, work / 'control', 90, MAX_REPORT_BYTES)
        report['native_process'] = process
        if process.get('returncode') != 0 or stderr:
            report['native_diagnostic'] = native.scrub_paths((stdout + stderr)[-8192:].decode('utf-8', 'replace'), work)
        result_file = run / 'results/backend/native_results.json'
        if result_file.is_file() and not result_file.is_symlink():
            raw_result = read_regular(result_file, MAX_REPORT_BYTES)
            result = json.loads(raw_result)
            report['native_report_raw_pin'] = fingerprint(raw_result)
            if type(result) is dict and type(result.get('results')) is list:
                report['cases'] = {'expected': 54, 'executed': len(result['results']),
                                   'passed': result.get('passed'), 'failed': result.get('failed')}
                report['coverage']['actual_php_functions'] = 'EXECUTED_RESULT_RECORDED'
            sanitized = native.scrub_paths(result, work)
            save_exclusive(output / 'ap124-native-results.json', sanitized)
            report['exported_native_report'] = {'path': 'ap124-native-results.json',
                **fingerprint((output / 'ap124-native-results.json').read_bytes()), 'private_paths_scrubbed': True}
        else:
            result = None
        if process.get('returncode') == 77:
            report['native_tests_status'] = 'NOT_RUN'
            raise AP124GateError('harness_required_php_capability_unavailable')
        require(process.get('status') == 'COMPLETED' and process.get('returncode') == 0
                and not stderr and result is not None, 'native_php_harness_process_failed')
        try:
            echoed_result = json.loads(stdout)
        except (ValueError, UnicodeError):
            report['native_diagnostic'] = native.scrub_paths(stdout[:8192].decode('utf-8', 'replace'), work)
            raise AP124GateError('native_stdout_not_json') from None
        require(echoed_result == result, 'native_stdout_result_disagreement')
        validate_harness_result(result)
        report['case_categories'] = CASE_CATEGORIES
        report['native_tests_status'] = 'PASSED'
        report['coverage']['actual_php_functions'] = 'PASSED_54_CASE_GROUPS'
        report['input_source_files_unchanged'] = all(
            fingerprint(read_regular(run / name, 4 * 1024 * 1024)) == expected_pin(name)
            for name in PACKAGE_FILES if name != HELPER)
        require(report['input_source_files_unchanged'], 'native_source_files_changed')
        report['status'] = 'PASSED'
        exit_code = 0
    except Exception as exc:
        report['status'] = 'FAILED'
        if report['native_tests_status'] == 'RUNNING':
            report['native_tests_status'] = 'FAILED'
        report['error'] = {'type': type(exc).__name__}
        if isinstance(exc, AP124GateError):
            report['error']['code'] = str(exc)
        elif native is not None:
            report['error'] = native.safe_error(exc)
    finally:
        removed = work is None
        if work is not None:
            for _ in range(20):
                try:
                    shutil.rmtree(work)
                    removed = not work.exists()
                except OSError:
                    pass
                if removed:
                    break
                time.sleep(0.2)
        report['cleanup']['private_work_removed'] = removed
        helper_removed = not bootstrap_created
        if bootstrap_created:
            try:
                if bootstrap.is_file() and not bootstrap.is_symlink() and fingerprint(bootstrap.read_bytes()) == expected_pin(HELPER):
                    bootstrap.unlink()
                helper_removed = not bootstrap.exists() and not bootstrap.is_symlink()
            except OSError:
                helper_removed = False
        report['cleanup']['bootstrap_helper_removed'] = helper_removed
        if not removed or not helper_removed:
            report['status'] = 'CLEANUP_FAILED'
            exit_code = 2
        report['finished_at_utc'] = stamp()
        if output is not None:
            try:
                save_exclusive(output / 'ap124-native-report.json', report)
            except Exception:
                print(json.dumps({'status': 'FAILED', 'error': 'final_report_unavailable'}))
                return 2
        print(json.dumps({'status': report['status'], 'native_tests_status': report['native_tests_status'],
                          'cases': report['cases'], 'report_written': output is not None, 'error': report.get('error')}))
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
