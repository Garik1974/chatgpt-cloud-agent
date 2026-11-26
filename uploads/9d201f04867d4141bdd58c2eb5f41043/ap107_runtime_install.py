"""AP107 R3: three protected runtime overwrites, or explicit owned rollback.

No DB, browser, dictionary creation/deletion, Git or direct network operations.
All mutations use the documented SDK backup/CAS route. Unknown outcomes are
read back and never blindly retried. Each receipt is fsynced before assertions.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

SCOPE_SHA = 'c51c0f00c9533ba247b28a0c46c88f1226e5f25815f1e6d33d771d8bca065b9a'
REPORT_NAME = 'ap107_runtime_installation.json'
JOURNAL_NAME = 'ap107_runtime_journal.jsonl'
RUNTIME_PATHS = ('api/v7/admin-catpick.php', 'admin2/assets/vs-dash-catpick.min.js', 'admin2/_layout.php')
SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
RUN_ID = 'c59ecdf2e9e9423e8987933fa073080c'
INSTALL_JOB = '9d201f04867d4141bdd58c2eb5f41043'


class DeploymentError(RuntimeError):
    pass


class Discard(io.TextIOBase):
    def write(self, value):
        return len(value)


def require(ok, code):
    if not ok:
        raise DeploymentError(code)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(value):
    require(type(value) is dict, 'pin_not_object')
    size, digest = value.get('size_bytes'), value.get('sha256')
    require(type(size) is int and 0 <= size <= 1048576 and type(digest) is str
            and re.fullmatch(r'[0-9a-f]{64}', digest), 'pin_invalid')
    return {'size_bytes': size, 'sha256': digest}


def fingerprint(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 1048576, 'local_file_invalid')
    data = path.read_bytes()
    return {'size_bytes': len(data), 'sha256': sha(data)}


def quiet(function, *args, **kwargs):
    with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
        return function(*args, **kwargs)


class Installer:
    def __init__(self):
        self.report = {'schema': 'viksale-ap107-install-result/v1', 'status': 'started',
            'site': SITE, 'stream_id': STREAM, 'run_id': RUN_ID, 'started_at_utc': stamp(),
            'candidate_revision': 'R3', 'site_file_writes': 0, 'database_writes': 0,
            'dictionary_writes': 0, 'browser_started': False, 'config_or_secrets_read': False,
            'attempts': [], 'rollback': [], 'input_evidence': {}, 'ready_for_live_crud': False}
        self.out = None
        self.journal = None
        self.sequence = 0
        self.read_counter = 0
        self.api = None
        self.helper = None

    def checkpoint(self, event):
        require(self.journal is not None, 'journal_not_open')
        self.sequence += 1
        row = {'sequence': self.sequence, 'at_utc': stamp(), 'event': event,
            'job_id': self.report['job_id'], 'run_id': RUN_ID,
            'attempts': self.report['attempts'], 'rollback': self.report['rollback']}
        self.journal.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
        self.journal.flush()
        os.fsync(self.journal.fileno())

    def local(self, name):
        require(type(name) is str and re.fullmatch(r'[a-zA-Z0-9_.-]{1,80}', name)
                and name not in ('.', '..'), 'input_name_invalid')
        p = self.inp / name
        require(p.is_file() and not p.is_symlink() and p.resolve().parent == self.inp,
                'input_path_invalid')
        return p

    def read_evidence(self, key, expected_name):
        spec = self.execution.get(key)
        require(type(spec) is dict and spec.get('file') == expected_name, 'evidence_descriptor_invalid')
        path = self.local(expected_name)
        require(fingerprint(path) == pin(spec), 'evidence_pin_mismatch')
        body = json.loads(path.read_text(encoding='utf-8'))
        require(type(body) is dict and body.get('job_id') == spec.get('job_id')
                and re.fullmatch(r'[0-9a-f]{32}', str(body.get('job_id', ''))), 'evidence_job_mismatch')
        require(body.get('site') == SITE and body.get('stream_id') == STREAM, 'evidence_site_or_stream_mismatch')
        self.report['input_evidence'][key] = {'job_id': body['job_id'], **pin(spec)}
        return body

    def initialize(self):
        job = os.environ.get('CLOUD_AGENT_JOB_ID', '')
        require(re.fullmatch(r'[0-9a-f]{32}', job), 'job_context_invalid')
        require(os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
                and os.environ.get('CLOUD_AGENT_BRANCH') == 'main'
                and os.environ.get('CLOUD_AGENT_STREAM_ID') == STREAM, 'queue_context_invalid')
        url = urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', ''))
        require(url.scheme == 'https' and url.netloc == 'cc131013.tw1.ru'
                and url.path in ('', '/') and not url.query and not url.fragment, 'site_context_invalid')
        self.inp = Path(os.environ.get('CLOUD_AGENT_INPUT_DIR', '')).resolve(strict=True)
        out = Path(os.environ.get('CLOUD_AGENT_OUTPUT_DIR', ''))
        require(self.inp.is_absolute() and self.inp.is_dir() and out.is_absolute()
                and out.is_dir() and not out.is_symlink(), 'job_directories_invalid')
        require(not (out / REPORT_NAME).exists() and not (out / JOURNAL_NAME).exists(), 'output_already_exists_no_retry')
        self.out = out
        self.report['job_id'] = job
        raw = self.local('runtime_scope.json').read_bytes()
        require(sha(raw) == SCOPE_SHA, 'scope_pin_mismatch')
        self.scope = json.loads(raw)
        require(self.scope.get('schema') == 'viksale-ap107-runtime-scope/v1'
                and self.scope.get('run_id') == RUN_ID
                and tuple(row['path'] for row in self.scope['files']) == RUNTIME_PATHS, 'scope_invalid')
        self.entries = {row['path']: row for row in self.scope['files']}
        self.allowed = set(RUNTIME_PATHS) | {row['path'] for row in self.scope['dependencies']}
        self.execution = json.loads(self.local('execution.json').read_text(encoding='utf-8'))
        require(type(self.execution) is dict and self.execution.get('schema') == 'viksale-ap107-runtime-execution/v1'
                and self.execution.get('job_id') == job and self.execution.get('run_id') == RUN_ID,
                'execution_context_invalid')
        mode = self.execution.get('mode')
        require(mode in ('runtime_overwrite', 'runtime_rollback'), 'execution_mode_invalid')
        require((mode == 'runtime_overwrite' and job == INSTALL_JOB)
                or (mode == 'runtime_rollback' and job != INSTALL_JOB), 'execution_job_mode_mismatch')
        self.report.update(mode=mode, scope_sha256=SCOPE_SHA,
            accepted_native_evidence=self.scope['accepted_native_evidence'])
        for entry in self.scope['files']:
            require(fingerprint(self.local(entry['input_name'])) == pin(entry['after']), 'candidate_pin_mismatch')
        helper_path = self.local('backup_adapter.py')
        require(fingerprint(helper_path) == pin(self.scope['backup_adapter']), 'backup_adapter_pin_mismatch')
        owner = self.read_evidence('owner_evidence', 'owner_evidence.json')
        require(owner.get('schema') == 'viksale-ap107-owner-proof/v1' and owner.get('status') == 'verified'
                and owner.get('role') == 'owner' and owner.get('view_as') is False
                and all(owner.get(k) is True for k in ('admin_route_loaded', 'admin_catpick_get_ok', 'can_edit')),
                'owner_proof_not_verified')
        require(type(owner.get('source_report_sha256')) is str
                and re.fullmatch(r'[0-9a-f]{64}', owner['source_report_sha256']), 'owner_source_proof_missing')
        observed = datetime.fromisoformat(owner['observed_at_utc'].replace('Z', '+00:00'))
        require(observed.tzinfo is not None and -30 <= (datetime.now(timezone.utc) - observed).total_seconds()
                <= self.scope['owner_evidence_max_age_seconds'], 'owner_proof_stale')
        self.report['owner_proof_verified'] = True
        module_spec = importlib.util.spec_from_file_location('ap107_pinned_backup_adapter', helper_path)
        require(module_spec is not None and module_spec.loader is not None, 'backup_adapter_import_unavailable')
        self.helper = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(self.helper)
        self.helper._BACKUP_ALLOWED = frozenset(RUNTIME_PATHS)
        self.helper.configure_backup_adapters()
        import sbx
        self.api = sbx.files_v2
        caps = quiet(self.api.capabilities)
        require(type(caps) is dict and type(caps.get('features')) is dict, 'capabilities_shape_invalid')
        require(caps['features'].get('sha256') is True and caps['features'].get('backup_list_restore') is True,
                'file_backup_capabilities_missing')
        self.report['capabilities'] = {'sha256': True, 'backup_list_restore': True}
        self.journal = (out / JOURNAL_NAME).open('x', encoding='utf-8', newline='\n')
        self.private_manager = tempfile.TemporaryDirectory(prefix='ap107-runtime-')
        self.private = Path(self.private_manager.name)
        self.checkpoint('validated_inputs_and_owner')

    def read_server(self, path):
        require(path in self.allowed, 'server_read_outside_scope')
        self.read_counter += 1
        dest = self.private / ('read-' + str(self.read_counter) + '.bin')
        quiet(self.api.read_to_file, path, str(dest))
        return fingerprint(dest)

    def dependencies(self):
        checks = []
        for row in self.scope['dependencies']:
            actual = self.read_server(row['path'])
            checks.append({'path': row['path'], **actual, 'matches': actual == pin(row)})
        self.report.setdefault('dependency_checks', []).append(checks)
        require(all(row['matches'] for row in checks), 'dependency_drift')

    def dictionary_absent(self):
        entries = quiet(self.api.list_all, 'content')
        require(type(entries) is list and len(entries) <= 20000, 'content_listing_incomplete')
        names = []
        for item in entries:
            require(type(item) is dict and type(item.get('name')) is str, 'content_listing_invalid')
            names.append(item['name'])
        require(len(names) == len(set(names)), 'content_listing_duplicate')
        absent = 'cat-synonyms.json' not in names
        self.report['dictionary_preflight'] = {'parent_listing_complete': True,
            'entry_count': len(names), 'absent': absent}
        require(absent, 'dictionary_already_present_no_overwrite')

    def inventory(self):
        return self.helper.normalize_backup_inventory(quiet(self.api.site_file_backups, limit=100))

    def apply(self, entry):
        path = entry['path']
        before = self.read_server(path)
        require(before == pin(entry['before']), 'runtime_changed_before_write')
        prior = self.inventory()
        self.helper.register_backup_attempt(path, before)
        attempt = {'path': path, 'kind': 'existing', 'before': before,
            'expected_after': pin(entry['after']), 'write_attempted': True,
            'write_returned': False, 'verified': False}
        self.report['attempts'].append(attempt)
        self.report['site_file_writes'] += 1
        self.checkpoint('protected_write_attempt')
        raw = None
        try:
            raw = quiet(self.api.write_file, path, str(self.local(entry['input_name'])), overwrite=True)
            attempt['write_returned'] = True
            receipt = self.helper.resolve_write_backup(raw, prior, [], path)
            attempt['backup'] = self.helper.backup_record_safe(receipt)
            attempt['backup_guard_match'] = receipt.get('guard_match') is True
            self.checkpoint('verified_write_backup_durable')
            require(pin(receipt) == before and attempt['backup_guard_match'], 'runtime_changed_at_backup')
            attempt['readback'] = self.read_server(path)
            require(attempt['readback'] == attempt['expected_after'], 'runtime_write_readback_mismatch')
            attempt['verified'] = True
            self.checkpoint('runtime_write_verified')
        except Exception as exc:
            attempt['error_type'] = type(exc).__name__
            if isinstance(exc, DeploymentError):
                attempt['error_code'] = str(exc)
            if 'backup' not in attempt:
                try:
                    receipt = self.helper.resolve_write_backup(raw, prior, self.inventory(), path)
                    attempt['backup'] = self.helper.backup_record_safe(receipt)
                    attempt['backup_guard_match'] = receipt.get('guard_match') is True
                except Exception as lookup:
                    attempt['backup_lookup_error_type'] = type(lookup).__name__
            self.checkpoint('failed_write_receipt_reconciled_no_retry')
            raise

    def restore_attempt(self, attempt):
        path = attempt['path']
        require(path in self.entries and pin(attempt['before']) == pin(self.entries[path]['before'])
                and pin(attempt['expected_after']) == pin(self.entries[path]['after']), 'rollback_attempt_scope_invalid')
        row = {'path': path, 'restore_attempted': False, 'undo_backup_verified': False}
        self.report['rollback'].append(row)
        try:
            current = self.read_server(path)
            row['current_before_restore'] = current
            if current == pin(attempt['before']):
                row['status'] = ('already_original' if attempt.get('write_returned') is True
                    else 'original_observed_after_unknown_write_no_retry')
                return
            require(current == pin(attempt['expected_after']), 'rollback_current_changed_preserved')
            backup = attempt.get('backup')
            require(type(backup) is dict and backup.get('site_domain') == 'cc131013.tw1.ru'
                    and backup.get('site_binding_confirmed') is True, 'rollback_verified_backup_missing')
            checked = self.helper._verify_local_backup(backup)
            require(checked['remote_path'] == path and pin(checked) == pin(backup), 'rollback_backup_changed')
            prior = self.inventory()
            self.helper.register_backup_attempt(path, current)
            require(self.read_server(path) == current, 'rollback_changed_immediately_before_restore')
            row['restore_attempted'] = True
            self.report['site_file_writes'] += 1
            self.checkpoint('protected_restore_attempt')
            restore_returned = False
            try:
                quiet(self.api.restore_site_file_backup, backup['backup_path'])
                restore_returned = True
            except Exception as exc:
                row['restore_error_type'] = type(exc).__name__
            row['restore_returned'] = restore_returned
            # No invented restore response parser: corroborate the documented
            # undo backup through the accepted inventory-delta adapter.
            try:
                undo = self.helper.resolve_write_backup(None, prior, self.inventory(), path)
                row['undo_backup'] = self.helper.backup_record_safe(undo)
                row['undo_backup_verified'] = pin(undo) == current and undo.get('guard_match') is True
            except Exception as exc:
                row['undo_backup_error_type'] = type(exc).__name__
            self.checkpoint('restore_undo_receipt_durable')
            row['readback'] = self.read_server(path)
            require(row['readback'] == pin(backup), 'restore_readback_mismatch')
            row['matches_prewrite_guard'] = row['readback'] == pin(attempt['before'])
            if restore_returned and row['undo_backup_verified']:
                row['status'] = ('restored_original' if row['matches_prewrite_guard']
                    else 'restored_captured_concurrent_version')
            else:
                row['status'] = 'restored_effect_observed_receipt_unconfirmed_no_retry'
        except Exception as exc:
            row.update(status='blocked_or_failed', error_type=type(exc).__name__)
            if isinstance(exc, DeploymentError):
                row['error_code'] = str(exc)
        finally:
            self.checkpoint('runtime_restore_observed')

    def restore_all(self):
        for attempt in reversed(self.report['attempts']):
            self.restore_attempt(attempt)
        checks = []
        for path in RUNTIME_PATHS:
            try:
                actual = self.read_server(path)
                checks.append({'path': path, **actual, 'matches': actual == pin(self.entries[path]['before'])})
            except Exception as exc:
                checks.append({'path': path, 'matches': False, 'error_type': type(exc).__name__})
        self.report['originals_restored_pins'] = checks
        self.report['originals_restored'] = all(row['matches'] for row in checks)
        self.report['runtime_rollback_complete'] = self.report['originals_restored'] and all(
            row['status'] in ('already_original', 'restored_original') for row in self.report['rollback'])
        self.checkpoint('runtime_rollback_result')

    def run(self):
        self.initialize()
        self.dependencies()
        if self.report['mode'] == 'runtime_overwrite':
            self.dictionary_absent()
            for path in RUNTIME_PATHS:
                require(self.read_server(path) == pin(self.entries[path]['before']), 'initial_runtime_pin_drift')
            self.checkpoint('all_preconditions_verified')
            for path in RUNTIME_PATHS:
                self.apply(self.entries[path])
            self.dependencies()
            pins = []
            for path in RUNTIME_PATHS:
                actual = self.read_server(path)
                require(actual == pin(self.entries[path]['after']), 'final_runtime_pin_drift')
                pins.append({'path': path, **actual})
            self.report['runtime_after_pins'] = pins
            self.report['status'] = 'runtime_installed_verified'
            self.report['dictionary_create_pending'] = True
        else:
            previous = self.read_evidence('runtime_receipt', 'runtime_receipt.json')
            require(previous.get('schema') == 'viksale-ap107-install-result/v1'
                    and previous.get('mode') == 'runtime_overwrite' and previous.get('job_id') == INSTALL_JOB
                    and previous.get('run_id') == RUN_ID and previous.get('scope_sha256') == SCOPE_SHA,
                    'runtime_receipt_identity_invalid')
            attempts = previous.get('attempts')
            require(type(attempts) is list and 1 <= len(attempts) <= 3
                    and len({row.get('path') for row in attempts}) == len(attempts)
                    and all(row.get('path') in RUNTIME_PATHS for row in attempts), 'runtime_receipt_attempts_invalid')
            self.report['attempts'] = attempts
            self.restore_all()
            self.report['status'] = ('runtime_restored_verified' if self.report['runtime_rollback_complete']
                else 'runtime_rollback_incomplete')
        self.checkpoint('stage_finished')

    def finish(self):
        self.report['finished_at_utc'] = stamp()
        if self.journal is not None:
            self.journal.close()
        if hasattr(self, 'private_manager'):
            self.private_manager.cleanup()
        if self.out is not None:
            with (self.out / REPORT_NAME).open('x', encoding='utf-8', newline='\n') as output:
                json.dump(self.report, output, ensure_ascii=False, indent=2)
                output.write('\n')
                output.flush()
                os.fsync(output.fileno())


def main():
    task = Installer()
    try:
        quiet(task.run)
    except Exception as exc:
        task.report['status'] = 'failed'
        task.report['error_type'] = type(exc).__name__
        if isinstance(exc, DeploymentError):
            task.report['error_code'] = str(exc)
        if task.report.get('mode') == 'runtime_overwrite' and task.report['attempts']:
            try:
                quiet(task.restore_all)
                task.report['status'] = ('failed_runtime_restored_verified'
                    if task.report.get('runtime_rollback_complete') else 'failed_runtime_rollback_incomplete')
            except Exception as rollback:
                task.report['rollback_error_type'] = type(rollback).__name__
    try:
        task.finish()
    except Exception:
        print(json.dumps({'status': 'failed', 'error_code': 'result_write_failed_check_durable_journal'}))
        return 2
    print(json.dumps({'status': task.report['status'], 'report': REPORT_NAME if task.out else None}))
    return 0 if task.report['status'] in ('runtime_installed_verified', 'runtime_restored_verified') else 2


if __name__ == '__main__':
    raise SystemExit(main())
