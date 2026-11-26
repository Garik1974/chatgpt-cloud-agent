"""AP-107: isolated PHP syntax and synthetic behavior validation.

Only the exact official portable PHP ZIP is downloaded. The candidate API is
linted, never executed. The pinned fixture has synthetic PDO and no site includes.
Runtime, copied sources and intentional error log are removed in finally.
No site SDK, database connection, browser, credential read or persistent install.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import types
from datetime import datetime, timezone
from pathlib import Path

CONTEXT = {
    'CLOUD_AGENT_STREAM_ID': 'stream_224b355297',
    'CLOUD_AGENT_REPOSITORY': 'Garik1974/chatgpt-cloud-agent',
    'CLOUD_AGENT_BRANCH': 'main',
    'CLOUD_AGENT_SITE_URL': 'https://cc131013.tw1.ru',
}
PINS = {
    'php_runtime_helpers.py': {'size_bytes': 42530, 'sha256': '326920c6966df8b6379fe8391fc09ad7e871387224fbe5dd866f7b477ef04299'},
    'admin-catpick.php': {'size_bytes': 9967, 'sha256': '7f6baac2149e41dbe18ea88f6422a2e013286407cdfdb0f9d362878099244909'},
    'ap107_isolated_php_regression.php': {'size_bytes': 9997, 'sha256': 'a9a9d7709d28bd8542814984533257c4a708c744d992be702d0d7ab18389aafe'},
}
RUNTIME_URL = 'https://downloads.php.net/~windows/releases/archives/php-8.3.37-nts-Win32-vs16-x64.zip'
RUNTIME_PIN = {'size_bytes': 34185054, 'sha256': '38808a798485e1c0938dfcce7e942131415fc6c7834f83a5a85a4c4edb5539d6'}
CHECK_NAMES = frozenset({
    'baseline_stale_request_cache_reproduced',
    'candidate_fresh_payload_after_mutation',
    'utc_to_moscow_day_rollover',
    'hidden_rows_separate_from_current',
    'invalid_suggestion_filtered',
    'baseline_popular_error_masked',
    'candidate_popular_error_not_false_empty',
    'miss_reads_are_category_scoped_and_bounded',
})
PROBE_FLAGS = ('cli', 'windows', 'x64', 'nts', 'pdo_statement', 'tokenizer', 'ini_ignored', 'no_url_fopen', 'no_url_include', 'open_basedir_set')
PROCESS_DIAGNOSTICS = frozenset({
    'php_process_timeout', 'runtime_dependency_missing', 'runtime_image_or_architecture_invalid',
    'runtime_architecture_invalid', 'runtime_side_by_side_dependency_missing',
    'runtime_process_launch_failed', 'runtime_initialization_failed',
    'runtime_dependency_entrypoint_missing', 'runtime_process_crashed',
})


class GateError(RuntimeError):
    def __init__(self, code):
        self.safe_code = code
        super().__init__(code)


def need(value, code):
    if not value:
        raise GateError(code)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def pin(raw):
    return {'size_bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def process_ok(meta):
    return (meta.get('status') == 'completed' and meta.get('returncode') == 0
            and meta.get('stderr_present') is False and meta.get('parse_error_present') is False)


def safe_process(meta):
    need(isinstance(meta, dict), 'process_metadata_invalid')
    safe = {'status': meta.get('status') if meta.get('status') in ('started', 'completed', 'unavailable') else 'unknown'}
    for key in ('returncode', 'stdout_bytes', 'stderr_bytes', 'parse_error_line', 'winerror'):
        if type(meta.get(key)) is int:
            safe[key] = meta[key]
    for key in ('stderr_present', 'parse_error_present'):
        if type(meta.get(key)) is bool:
            safe[key] = meta[key]
    if meta.get('diagnostic') in PROCESS_DIAGNOSTICS:
        safe['diagnostic'] = meta['diagnostic']
    return safe


def main():
    report = {
        'schema': 'viksale-ap107-isolated-php-gate/v1', 'stage_id': 'AP-107',
        'status': 'started', 'stage': 'scope', 'started_at': stamp(),
        'site_access': False, 'site_writes': False, 'database_connections': False,
        'browser_used': False, 'credentials_accessed': False, 'endpoint_execution': False,
        'candidate_executed': False, 'helper_main_called': False,
        'network_scope': 'exact_official_portable_php_archive_only',
        'installer_used': False, 'PATH_changed': False,
        'raw_process_output_saved': False, 'prepared_inputs': [],
        'lint': [], 'temporary_cleanup_verified': False,
    }
    output = report_path = temporary = work = None
    passed = False

    def save():
        if report_path is not None:
            with report_path.open('w', encoding='utf-8', newline='\n') as dest:
                json.dump(report, dest, ensure_ascii=False, indent=2)
                dest.write('\n')

    try:
        input_setting = os.environ.get('CLOUD_AGENT_INPUT_DIR')
        output_setting = os.environ.get('CLOUD_AGENT_OUTPUT_DIR')
        need(bool(input_setting) and bool(output_setting), 'job_directories_missing')
        source = Path(input_setting).resolve()
        output = Path(output_setting).resolve()
        need(source.is_dir() and output.is_dir() and source != output, 'job_directories_invalid')
        report_path = output / 'ap107_php_gate_report.json'
        need(not report_path.exists(), 'report_output_exists')
        report['job_id'] = os.environ.get('CLOUD_AGENT_JOB_ID', '')
        need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', report['job_id']) is not None, 'job_id_invalid')
        report['configuration_matches'] = {name: os.environ.get(name, '').rstrip('/') == expected for name, expected in CONTEXT.items()}
        need(all(report['configuration_matches'].values()), 'job_context_mismatch')
        need(os.name == 'nt' and sys.platform == 'win32' and struct.calcsize('P') == 8, 'windows_x64_required')

        report['stage'] = 'input_integrity'
        verified = {}
        for name, expected in PINS.items():
            path = source / name
            need(path.is_file() and not path.is_symlink() and path.resolve().parent == source, 'input_not_regular_file')
            raw = path.read_bytes()
            observed = pin(raw)
            need(observed == expected, 'input_integrity_mismatch')
            verified[name] = raw
            report['prepared_inputs'].append({'name': name, **observed, 'verified': True})
        helpers = types.ModuleType('ap107_verified_php_runtime_helpers')
        helpers.__file__ = str(source / 'php_runtime_helpers.py')
        # Its exact bytes were verified. No helper main, source reader, other
        # project oracle, SDK call or original preflight is invoked.
        exec(compile(verified.pop('php_runtime_helpers.py'), '<verified_php_runtime_helpers>', 'exec', dont_inherit=True), helpers.__dict__)
        need(helpers.RUNTIME_URL == RUNTIME_URL and helpers.RUNTIME_SHA256 == RUNTIME_PIN['sha256'], 'runtime_helper_constants_changed')
        report['runtime_helper'] = {**PINS['php_runtime_helpers.py'], 'verified': True, 'functions_used': ['download_runtime', 'run_php', 'fingerprint']}

        temporary = tempfile.TemporaryDirectory(prefix='ap107-isolated-php-', dir=str(source))
        work = Path(temporary.name)
        copies = {}
        for name, raw in verified.items():
            copied = work / name
            copied.write_bytes(raw)
            need(helpers.fingerprint(copied) == PINS[name], 'private_copy_mismatch')
            copies[name] = copied
        report['stage'] = 'official_runtime_download'
        save()
        runtime = {}
        php = helpers.download_runtime(work, runtime)
        archive = runtime.get('archive', {})
        need(archive.get('verified') is True and {k: archive.get(k) for k in RUNTIME_PIN} == RUNTIME_PIN, 'runtime_archive_unverified')
        report['runtime'] = {'url': RUNTIME_URL, **RUNTIME_PIN, 'verified': True, 'scope': 'job_private_temporary_directory'}

        report['stage'] = 'runtime_probe'
        probe_code = (
            'echo json_encode(["php_version"=>PHP_VERSION,"php_version_id"=>PHP_VERSION_ID,'
            '"cli"=>PHP_SAPI==="cli","windows"=>PHP_OS_FAMILY==="Windows","x64"=>PHP_INT_SIZE===8,'
            '"nts"=>!PHP_ZTS,"pdo_statement"=>class_exists("PDOStatement"),"tokenizer"=>function_exists("token_get_all"),'
            '"ini_ignored"=>php_ini_loaded_file()===false,"no_url_fopen"=>!ini_get("allow_url_fopen"),'
            '"no_url_include"=>!ini_get("allow_url_include"),"open_basedir_set"=>ini_get("open_basedir")!==""]);'
        )
        meta, raw = helpers.run_php(php, ['-r', probe_code], work)
        report['runtime_probe_process'] = safe_process(meta)
        need(process_ok(meta), 'runtime_probe_failed')
        probe = json.loads(raw.decode('utf-8'))
        need(isinstance(probe, dict) and probe.get('php_version') == '8.3.37'
             and probe.get('php_version_id') == 80337 and all(probe.get(k) is True for k in PROBE_FLAGS), 'runtime_probe_requirements_failed')
        report['runtime_probe'] = {'php_version': '8.3.37', 'php_version_id': 80337, **{k: True for k in PROBE_FLAGS}}

        report['stage'] = 'php_syntax'
        save()
        for name, copied in copies.items():
            need(helpers.fingerprint(copied) == PINS[name], 'lint_copy_changed')
            meta, raw = helpers.run_php(php, ['-l', str(copied)], work)
            report['lint'].append({'name': name, **safe_process(meta), 'passed': process_ok(meta)})
            need(process_ok(meta), 'php_syntax_failed')
        need(len(report['lint']) == 2, 'lint_count_invalid')

        report['stage'] = 'isolated_fixture'
        save()
        fixture_name = 'ap107_isolated_php_regression.php'
        need(helpers.fingerprint(copies[fixture_name]) == PINS[fixture_name], 'fixture_copy_changed')
        # The old baseline intentionally writes one known error_log entry.
        # Redirect only that PHP log into this private directory and verify
        # its exact message without exposing raw paths or stderr.
        log_file = work / 'fixture-expected-errors.log'
        need(not log_file.exists(), 'fixture_log_already_exists')
        meta, raw = helpers.run_php(php, ['-d', 'error_log=' + str(log_file), str(copies[fixture_name])], work)
        report['fixture_process'] = safe_process(meta)
        need(process_ok(meta), 'fixture_process_failed')
        need(log_file.is_file() and not log_file.is_symlink() and log_file.stat().st_size <= 4096, 'fixture_log_missing_or_large')
        log_text = log_file.read_text(encoding='utf-8')
        log_ok = re.fullmatch(r'\[[^\r\n\]]+\] admin catpick pop: RuntimeException\r?\n', log_text) is not None
        report['fixture_expected_log'] = {'verified': log_ok, 'expected_entry_count': 1, 'observed_entry_count': len(log_text.splitlines()), 'raw_saved': False}
        need(log_ok, 'fixture_log_unexpected')
        data = json.loads(raw.decode('utf-8'))
        need(isinstance(data, dict) and set(data) == {'schema', 'network_used', 'database_connected', 'live_acceptance', 'checks', 'passed'}, 'fixture_result_shape')
        need(data.get('schema') == 'viksale-ap107-isolated-php-regression/v1'
             and all(data.get(k) is False for k in ('network_used', 'database_connected', 'live_acceptance'))
             and data.get('passed') is True, 'fixture_result_contract')
        checks = data.get('checks')
        need(isinstance(checks, dict) and set(checks) == CHECK_NAMES and all(v is True for v in checks.values()), 'fixture_checks_failed')
        report['fixture'] = {'schema': data['schema'], 'passed': True, 'check_count': len(checks), 'checks': checks,
                             'network_used': False, 'database_connected': False, 'live_acceptance': False}
        passed = True
    except Exception as exc:
        report.update(status='failed', failure_stage=report['stage'], error_type=type(exc).__name__)
        if isinstance(exc, GateError):
            report['error_code'] = exc.safe_code
        elif hasattr(exc, 'code') and isinstance(exc.code, str) and re.fullmatch(r'[a-z][a-z0-9_]{0,99}', exc.code):
            report['error_code'] = exc.code
    finally:
        if temporary is None:
            report['temporary_cleanup_verified'] = True
        else:
            try:
                temporary.cleanup()
                report['temporary_cleanup_verified'] = work is not None and not work.exists()
            except Exception as exc:
                report['cleanup_error_type'] = type(exc).__name__
        report['status'] = 'passed' if passed and report['temporary_cleanup_verified'] else 'failed'
        if passed and not report['temporary_cleanup_verified']:
            report['error_code'] = 'temporary_cleanup_unverified'
        report.update(stage='finished', finished_at=stamp())
        try:
            save()
        except Exception as exc:
            report.update(status='failed', report_write_error_type=type(exc).__name__)
        print(json.dumps({'schema': report['schema'], 'status': report['status'], 'stage_id': 'AP-107',
                          'failure_stage': report.get('failure_stage'), 'error_code': report.get('error_code'),
                          'temporary_cleanup_verified': report['temporary_cleanup_verified'],
                          'site_access': False, 'database_connections': False, 'candidate_executed': False}))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    sys.exit(main())
