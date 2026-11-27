"""Parse one pinned, generated AP124 MySQL fixture with PHP; never execute it.

The old, authorized archive supplies only its immutable runtime helper. No
candidate application source is extracted or loaded. The helper's standard
runtime probe uses an empty SQLite :memory: connection, not the AP124 suite.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import sys
import time
import zipfile

ARCHIVE_SIZE = 369551
ARCHIVE_SHA256 = '640d8108233196622d030bc7f32ed7307e7da78f99d3b6c5aee69c2f273cbaba'
HELPER_MEMBER = 'runtime/ap108_native_php.py'
HELPER_SIZE = 50176
HELPER_SHA256 = '605a4d40dcc9c8ede4bbf2d350bd98072392d57d2c50547623c3c41175a372ac'
HARNESS_SIZE = 27974
HARNESS_SHA256 = 'c5018289589a6f48f410ec0fe7272f58f0803c61a4418e6f9f5898c830ceda55'


class LintGateError(RuntimeError):
    pass


def require(value, code):
    if not value:
        raise LintGateError(code)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def pin(data):
    return {'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def exact_file(path, size, digest):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == size,
            'input_size_or_type_mismatch')
    data = path.read_bytes()
    require(pin(data) == {'size_bytes': size, 'sha256': digest}, 'input_hash_mismatch')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--helper-zip', type=Path, required=True)
    parser.add_argument('--harness', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--runtime-archive', type=Path)
    parser.add_argument('--allow-runtime-download', action='store_true')
    args = parser.parse_args()
    report = {
        'schema': 'ap124-mysql-fixture-lint/v1', 'status': 'NOT_RUN',
        'job_id': args.job_id, 'started_at_utc': stamp(), 'stage_completed': False,
        'fixture_execution': 'NOT_RUN', 'mysql_integration': 'NOT_RUN',
        'mysql_case_groups': {'expected': 14, 'executed': 0, 'passed': None},
        'candidate_sources_extracted': 0, 'candidate_sources_loaded': 0,
        'site_calls': 0, 'site_writes': 0, 'site_db_operations': 0,
        'browser_calls': 0, 'lint': [], 'cleanup': {},
        'runtime_probe_scope': 'Unchanged helper probe; SQLite :memory: SELECT 42 only, no AP124 DB',
        'inputs': {
            'prior_archive': {'size_bytes': ARCHIVE_SIZE, 'sha256': ARCHIVE_SHA256},
            'helper_only': {'path': HELPER_MEMBER, 'size_bytes': HELPER_SIZE, 'sha256': HELPER_SHA256},
            'generated_fixture': {'path': 'integration.php', 'size_bytes': HARNESS_SIZE, 'sha256': HARNESS_SHA256},
        },
    }
    native = work = bootstrap = output = None
    created_helper = False
    exit_code = 2
    try:
        require(os.name == 'nt' and struct.calcsize('P') == 8, 'windows_x64_required')
        require(re.fullmatch(r'[a-f0-9]{32}', args.job_id) is not None
                and os.environ.get('CLOUD_AGENT_JOB_ID') == args.job_id, 'job_binding_mismatch')
        require(os.environ.get('CLOUD_AGENT_STREAM_ID') == 'stream_224b355297'
                and os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
                and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'queue_context_mismatch')
        inp = Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
        out = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
        require(inp.is_absolute() and out.is_absolute() and inp.is_dir() and out.is_dir()
                and not inp.is_symlink() and not out.is_symlink()
                and inp.resolve() != out.resolve(), 'job_directories_invalid')
        inp, out = inp.resolve(), out.resolve()
        for path in (args.helper_zip, args.harness):
            require(path.is_absolute() and path.parent.resolve() == inp
                    and not path.is_symlink(), 'input_outside_job')
        require(args.output_dir.is_absolute() and args.output_dir.parent.resolve() == out
                and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', args.output_dir.name) is not None
                and not args.output_dir.exists() and not args.output_dir.is_symlink(), 'output_not_new_job_child')
        args.output_dir.mkdir()
        output = args.output_dir
        exact_file(args.helper_zip, ARCHIVE_SIZE, ARCHIVE_SHA256)
        harness = exact_file(args.harness, HARNESS_SIZE, HARNESS_SHA256)
        with zipfile.ZipFile(args.helper_zip) as archive:
            rows = archive.infolist()
            require(len(rows) == 10 and sum(row.filename == HELPER_MEMBER for row in rows) == 1,
                    'prior_archive_inventory_mismatch')
            member = archive.getinfo(HELPER_MEMBER)
            mode = member.external_attr >> 16
            require(not member.is_dir() and not member.flag_bits & 1
                    and stat.S_IFMT(mode) in (0, stat.S_IFREG)
                    and member.file_size == HELPER_SIZE, 'helper_member_invalid')
            helper = archive.read(member)
        require(pin(helper) == {'size_bytes': HELPER_SIZE, 'sha256': HELPER_SHA256}, 'helper_pin_mismatch')
        bootstrap = inp / ('ap124-lint-helper-' + args.job_id + '.py')
        require(not bootstrap.exists() and not bootstrap.is_symlink(), 'helper_destination_exists')
        with bootstrap.open('xb') as stream:
            created_helper = True
            stream.write(helper)
        exact_file(bootstrap, HELPER_SIZE, HELPER_SHA256)
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location('ap124_lint_pinned_runtime', bootstrap)
        require(spec is not None and spec.loader is not None, 'helper_loader_unavailable')
        native = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(native)
        work = native.private_directory()
        for name in ('control', 'run', 'run/temp', 'empty-ini'):
            (work / name).mkdir()
        run = work / 'run'
        fixture = run / 'integration.php'
        with fixture.open('xb') as stream:
            stream.write(harness)
        exact_file(fixture, HARNESS_SIZE, HARNESS_SHA256)
        supplied = args.runtime_archive
        if supplied is not None:
            require(supplied.is_absolute() and supplied.parent.resolve() == inp
                    and supplied.is_file() and not supplied.is_symlink(), 'runtime_archive_outside_job')
        archive_path = native.obtain_runtime_archive(work, supplied, args.allow_runtime_download)
        php, extensions, runtime = native.extract_runtime(archive_path, work)
        config = {'work': str(work), 'run_root': str(run), 'php': str(php), 'extensions': extensions}
        valid, probe = native.probe_runtime(config, work)
        report['runtime'] = {**runtime, 'probe': probe}
        require(valid and probe['capabilities'].get('version') == '8.3.37', 'runtime_probe_failed')
        # The only fixture invocation is -l. There is no execution code path.
        process, stdout, stderr = native.run_bounded(
            native.php_options(config) + ['-l', str(fixture)], run,
            native.child_environment(work, run / 'temp'), work / 'control', 25, 128 * 1024)
        passed = (process.get('status') == 'COMPLETED' and process.get('returncode') == 0
                  and not stderr and b'No syntax errors detected' in stdout)
        row = {'path': 'integration.php', 'process': process, 'passed': passed}
        if not passed:
            row['diagnostic'] = native.scrub_paths((stdout + stderr)[-4096:].decode('utf-8', 'replace'), work)
        report['lint'].append(row)
        require(passed, 'fixture_lint_failed')
        exact_file(fixture, HARNESS_SIZE, HARNESS_SHA256)
        exact_file(args.harness, HARNESS_SIZE, HARNESS_SHA256)
        exact_file(args.helper_zip, ARCHIVE_SIZE, ARCHIVE_SHA256)
        report['input_pins_unchanged'] = True
        report['status'] = 'PASSED_LINT_ONLY'
        exit_code = 0
    except Exception as exc:
        report['status'] = 'FAILED'
        report['error'] = {'type': type(exc).__name__}
        if isinstance(exc, LintGateError):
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
        helper_removed = not created_helper
        if created_helper:
            try:
                exact_file(bootstrap, HELPER_SIZE, HELPER_SHA256)
                bootstrap.unlink()
                helper_removed = not bootstrap.exists() and not bootstrap.is_symlink()
            except Exception:
                helper_removed = False
        report['cleanup']['bootstrap_helper_removed'] = helper_removed
        if not removed or not helper_removed:
            report['status'] = 'FAILED_CLEANUP'
            exit_code = 2
        report['finished_at_utc'] = stamp()
        if output is not None:
            raw = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
            require(len(raw) <= 65536, 'report_size_limit')
            with (output / 'ap124-mysql-fixture-lint.json').open('xb') as stream:
                stream.write(raw)
        print(json.dumps({'status': report['status'], 'fixture_execution': 'NOT_RUN',
                          'mysql_integration': 'NOT_RUN', 'report_written': output is not None,
                          'error': report.get('error')}))
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
