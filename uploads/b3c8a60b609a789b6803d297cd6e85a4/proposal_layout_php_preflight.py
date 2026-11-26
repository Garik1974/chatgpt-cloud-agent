"""AP-125: isolated version probe and exactly one prepared layout PHP syntax check.

Root calls run_proposal_layout_php_preflight(prepared_dir, out, helper_path) before
browser work. No site SDK, database, endpoint execution, includes or oracles.
The verified helper is used only for fingerprint, download_runtime and run_php.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import tempfile
import types
from datetime import datetime, timezone
from pathlib import Path

EXPECTED_JOB_ID = 'b3c8a60b609a789b6803d297cd6e85a4'
EXPECTED_CONTEXT = {
    'stream_id': 'stream_224b355297',
    'repository': 'Garik1974/chatgpt-cloud-agent',
    'branch': 'main',
    'site': 'https://cc131013.tw1.ru',
}
HELPER_PIN = {'size_bytes': 42530, 'sha256': '326920c6966df8b6379fe8391fc09ad7e871387224fbe5dd866f7b477ef04299'}
RUNTIME_SHA256 = '38808a798485e1c0938dfcce7e942131415fc6c7834f83a5a85a4c4edb5539d6'
PREPARED_PINS = {
    'after/admin2/_layout.php': {
        'size_bytes': 15973,
        'sha256': '66d59fe253057438b2e29015310874fe31267086d7235ae22ee212d97c51dfee',
    },
}
PROBE_FLAGS = ('cli', 'windows', 'x64', 'nts', 'pdo_statement', 'tokenizer', 'ini_ignored')
PROCESS_DIAGNOSTICS = frozenset({
    'php_process_timeout', 'runtime_dependency_missing', 'runtime_image_or_architecture_invalid',
    'runtime_architecture_invalid', 'runtime_side_by_side_dependency_missing',
    'runtime_process_launch_failed', 'runtime_initialization_failed',
    'runtime_dependency_entrypoint_missing', 'runtime_process_crashed',
})


class ProposalPhpFailure(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.safe_code = code


def _require(value, code):
    if not value:
        raise ProposalPhpFailure(code)


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def _safe_process(meta):
    """Project only fixed status values, booleans and numeric process metadata."""
    _require(isinstance(meta, dict), 'php_process_result_shape')
    safe = {'status': meta.get('status') if meta.get('status') in
            ('started', 'completed', 'unavailable') else 'unknown'}
    for key in ('returncode', 'stdout_bytes', 'stderr_bytes', 'parse_error_line', 'winerror'):
        if type(meta.get(key)) is int:
            safe[key] = meta[key]
    for key in ('stderr_present', 'parse_error_present'):
        if type(meta.get(key)) is bool:
            safe[key] = meta[key]
    if meta.get('diagnostic') in PROCESS_DIAGNOSTICS:
        safe['diagnostic'] = meta['diagnostic']
    return safe


def _successful_process(meta):
    return (meta.get('status') == 'completed' and meta.get('returncode') == 0
            and meta.get('stderr_present') is False
            and meta.get('parse_error_present') is False)


def run_proposal_layout_php_preflight(prepared_dir, out, helper_path):
    report = {
        'schema': 'viksale-proposal-php-preflight/v1',
        'stage_id': 'AP-125',
        'job_id': EXPECTED_JOB_ID,
        'stream_id': EXPECTED_CONTEXT['stream_id'],
        'context': dict(EXPECTED_CONTEXT),
        'started_at': _stamp(),
        'status': 'started',
        'stage': 'output_scope',
        'site_writes': False,
        'database_connections': False,
        'browser_used': False,
        'endpoint_execution': False,
        'oracles_called': False,
        'helper_main_called': False,
        'raw_process_output_saved': False,
        'prepared_inputs': [],
        'php_validation': {'status': 'started', 'lint': []},
        'temporary_cleanup_verified': False,
    }
    output = None
    report_destination = None
    temporary = None
    work = None
    validation_passed = False

    def save():
        if report_destination is None:
            return
        with report_destination.open('w', encoding='utf-8', newline='\n') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')

    try:
        output_setting = os.environ.get('CLOUD_AGENT_OUTPUT_DIR')
        _require(bool(output_setting), 'output_directory_missing')
        output_root = Path(output_setting).resolve()
        candidate = Path(out).resolve()
        _require(candidate == output_root or output_root in candidate.parents, 'output_directory_outside_job_scope')
        output = candidate
        output.mkdir(parents=True, exist_ok=True)
        candidate_report = output / 'proposal_layout_php_preflight_report.json'
        _require(not candidate_report.exists(), 'proposal_php_report_already_exists')
        report_destination = candidate_report

        report['stage'] = 'context'
        expected_environment = {
            'CLOUD_AGENT_STREAM_ID': EXPECTED_CONTEXT['stream_id'],
            'CLOUD_AGENT_REPOSITORY': EXPECTED_CONTEXT['repository'],
            'CLOUD_AGENT_BRANCH': EXPECTED_CONTEXT['branch'],
            'CLOUD_AGENT_SITE_URL': EXPECTED_CONTEXT['site'],
            'CLOUD_AGENT_JOB_ID': EXPECTED_JOB_ID,
        }
        report['configuration_matches'] = {
            name: os.environ.get(name, '').rstrip('/') == expected
            for name, expected in expected_environment.items()
        }
        _require(all(report['configuration_matches'].values()), 'proposal_php_context_mismatch')
        _require(os.name == 'nt' and sys.platform == 'win32' and struct.calcsize('P') == 8,
                 'windows_x64_runtime_required')
        input_setting = os.environ.get('CLOUD_AGENT_INPUT_DIR')
        _require(bool(input_setting), 'input_directory_missing')
        input_root = Path(input_setting).resolve()
        _require(input_root.is_dir(), 'input_directory_unavailable')
        prepared_root = Path(prepared_dir).resolve()
        _require(prepared_root.is_dir(), 'prepared_directory_unavailable')

        report['stage'] = 'helper_integrity'
        helper_bytes = Path(helper_path).read_bytes()
        helper_observed = {'size_bytes': len(helper_bytes), 'sha256': hashlib.sha256(helper_bytes).hexdigest()}
        _require(helper_observed == HELPER_PIN, 'runtime_helper_integrity_mismatch')
        report['runtime_helper'] = {**helper_observed, 'verified': True,
                                    'functions_used': ['download_runtime', 'run_php', 'fingerprint']}
        helpers = types.ModuleType('verified_ap125_layout_php_runtime_helpers')
        helpers.__file__ = str(Path(helper_path).resolve())
        # The fixed helper hash is verified before compilation. Its __main__
        # guard remains false; no helper main, SDK reader or oracle is invoked.
        exec(compile(helper_bytes, '<verified_php_runtime_helpers>', 'exec', dont_inherit=True), helpers.__dict__)
        helper_bytes = None

        report['stage'] = 'prepared_integrity'
        prepared_sources = []
        for relative, expected in PREPARED_PINS.items():
            file = (prepared_root / relative).resolve()
            _require(prepared_root in file.parents and file.is_file(), 'prepared_php_path_invalid')
            observed = helpers.fingerprint(file)
            _require(observed == expected, 'prepared_php_integrity_mismatch')
            report['prepared_inputs'].append({'path': relative, **observed, 'verified': True})
            prepared_sources.append((relative, file))
        save()

        # All runtime binaries and lint copies stay in a job-private temporary
        # directory beneath the job input, outside the collected output tree.
        temporary = tempfile.TemporaryDirectory(prefix='ap125-layout-php-lint-', dir=str(input_root))
        work = Path(temporary.name)
        lint_files = []
        for relative, source_file in prepared_sources:
            copied = work / relative
            copied.parent.mkdir(parents=True, exist_ok=True)
            copied.write_bytes(source_file.read_bytes())
            _require(helpers.fingerprint(copied) == PREPARED_PINS[relative], 'prepared_php_copy_mismatch')
            lint_files.append((relative, copied))

        report['stage'] = 'download_runtime'
        save()
        private_runtime = {}
        php = helpers.download_runtime(work, private_runtime)
        archive = private_runtime.get('archive', {})
        _require(archive.get('verified') is True and archive.get('sha256') == RUNTIME_SHA256
                 and type(archive.get('size_bytes')) is int and archive['size_bytes'] > 0,
                 'official_php_runtime_unverified')
        report['php_validation']['archive'] = {
            'size_bytes': archive['size_bytes'], 'sha256': RUNTIME_SHA256, 'verified': True,
        }
        report['php_validation']['runtime_scope'] = 'job_private_temporary_directory'
        report['php_validation']['open_basedir_covers_lint_copies'] = True

        report['stage'] = 'runtime_probe'
        save()
        probe_code = (
            'echo json_encode(["php_version"=>PHP_VERSION,"php_version_id"=>PHP_VERSION_ID,'
            '"cli"=>PHP_SAPI==="cli","windows"=>PHP_OS_FAMILY==="Windows",'
            '"x64"=>PHP_INT_SIZE===8,"nts"=>!PHP_ZTS,'
            '"pdo_statement"=>class_exists("PDOStatement"),"tokenizer"=>function_exists("token_get_all"),'
            '"ini_ignored"=>php_ini_loaded_file()===false]);'
        )
        meta, raw = helpers.run_php(php, ['-r', probe_code], work)
        report['php_validation']['probe_process'] = _safe_process(meta)
        _require(_successful_process(meta), 'runtime_probe_failed')
        probe = json.loads(raw.decode('utf-8'))
        raw = None
        _require(isinstance(probe, dict) and probe.get('php_version') == '8.3.37'
                 and probe.get('php_version_id') == 80337
                 and all(probe.get(key) is True for key in PROBE_FLAGS), 'runtime_probe_requirements_failed')
        report['php_validation']['probe'] = {
            'php_version': '8.3.37', 'php_version_id': 80337,
            **{key: probe[key] for key in PROBE_FLAGS},
        }

        report['stage'] = 'php_lint'
        save()
        # Exactly this one copied layout is passed to -l; it is not included
        # or executed. The helper supplies -n and the same private open_basedir.
        for relative, copied in lint_files:
            item = {'file': relative, 'passed': False}
            try:
                _require(helpers.fingerprint(copied) == PREPARED_PINS[relative], 'lint_copy_changed')
                meta, raw = helpers.run_php(php, ['-l', str(copied)], work)
                raw = None
                item.update(_safe_process(meta))
                item['passed'] = _successful_process(meta)
            except Exception as exc:
                item.update(status='failed', error_type=type(exc).__name__)
                if isinstance(exc, ProposalPhpFailure):
                    item['error_code'] = exc.safe_code
            report['php_validation']['lint'].append(item)
            save()
        lint = report['php_validation']['lint']
        _require(len(lint) == 1 and {item['file'] for item in lint} == set(PREPARED_PINS)
                 and all(item['passed'] is True for item in lint), 'proposal_php_lint_failed')
        report['php_validation']['status'] = 'passed'
        validation_passed = True
    except Exception as exc:
        report.update(status='failed', failure_stage=report['stage'], error_type=type(exc).__name__)
        report['php_validation']['status'] = 'failed'
        if isinstance(exc, ProposalPhpFailure):
            report['error_code'] = exc.safe_code
    finally:
        if temporary is None:
            report['temporary_cleanup_verified'] = True
        else:
            try:
                temporary.cleanup()
                report['temporary_cleanup_verified'] = work is not None and not work.exists()
            except Exception as exc:
                report['temporary_cleanup_verified'] = False
                report['cleanup_error_type'] = type(exc).__name__
        report['status'] = 'passed' if validation_passed and report['temporary_cleanup_verified'] else 'failed'
        if validation_passed and not report['temporary_cleanup_verified']:
            report['failure_stage'] = 'temporary_cleanup'
            report['error_code'] = 'temporary_cleanup_unverified'
        report['finished_at'] = _stamp()
        report['stage'] = 'finished'
        try:
            save()
        except Exception as exc:
            report.update(status='failed', report_write_error_type=type(exc).__name__)
    return report
