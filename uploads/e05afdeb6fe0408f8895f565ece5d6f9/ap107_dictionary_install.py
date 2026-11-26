"""AP107 original dictionary: create only after owned seed, or one owned rollback.

No DB mutations/browser/cache shortcuts. A successful file operation still
requires the separate ordinary owner UI refresh/compensation and acceptance.
"""
import hashlib
import importlib.util
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

SCOPE_SHA = 'f1a66fb77a84de1704925f326e3475790580e31c08d638425c7b68b6067f8fd9'
REPORT_NAME = 'ap107_dictionary_installation.json'
JOURNAL_NAME = 'ap107_dictionary_journal.jsonl'
DICT_PATH = 'content/cat-synonyms.json'
SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
RUN_ID = 'c59ecdf2e9e9423e8987933fa073080c'
MANAGED = ('vs_catpick_syn', 'vs_catpick_pop', 'vs_suggest_miss')
FIELDS = {
    'guard_synonym': ('id', 'word', 'cat_id', 'active', 'from_miss', 'added_by', 'created_at'),
    'miss': ('id', 'set_code', 'q_norm', 'cnt', 'status', 'sug_targets', 'sug_at', 'first_at', 'last_at'),
    'popular': ('cat_id', 'pos', 'added_by', 'created_at'),
}
NUMERIC = frozenset(('id', 'cat_id', 'active', 'from_miss', 'added_by', 'cnt', 'pos'))
NULLABLE = frozenset(('from_miss', 'added_by', 'sug_targets', 'sug_at'))


class DictionaryError(RuntimeError):
    pass


def need(ok, code):
    if not ok:
        raise DictionaryError(code)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def integer(value):
    need(type(value) is int or type(value) is str and re.fullmatch(r'[0-9]+', value), 'owned_number_invalid')
    result = int(value)
    need(0 <= result < 2 ** 53, 'owned_number_out_of_range')
    return result


def owned_row(kind, row):
    need(type(row) is dict and set(row) == set(FIELDS[kind]), 'owned_row_columns_invalid')
    result = {}
    for key in FIELDS[kind]:
        value = row[key]
        if value is None:
            need(key in NULLABLE, 'owned_unexpected_null')
        elif key in NUMERIC:
            value = integer(value)
        else:
            need(type(value) is str and len(value) <= 200, 'owned_string_invalid')
        result[key] = value
    return result


def bootstrap():
    job = os.environ.get('CLOUD_AGENT_JOB_ID', '')
    need(re.fullmatch(r'[0-9a-f]{32}', job), 'job_context_invalid')
    need(os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
        and os.environ.get('CLOUD_AGENT_BRANCH') == 'main'
        and os.environ.get('CLOUD_AGENT_STREAM_ID') == STREAM, 'queue_context_invalid')
    url = urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', ''))
    need(url.scheme == 'https' and url.netloc == 'cc131013.tw1.ru'
        and url.path in ('', '/') and not url.query and not url.fragment, 'site_context_invalid')
    inp = Path(os.environ.get('CLOUD_AGENT_INPUT_DIR', '')).resolve(strict=True)
    need(inp.is_absolute() and inp.is_dir(), 'input_directory_invalid')
    path = inp / 'dictionary_scope.json'
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 65536, 'scope_file_invalid')
    raw = path.read_bytes()
    need(digest(raw) == SCOPE_SHA, 'dictionary_scope_pin_mismatch')
    scope = json.loads(raw)
    need(scope.get('schema') == 'viksale-ap107-dictionary-scope/v1'
        and scope.get('run_id') == RUN_ID and scope['dictionary']['path'] == DICT_PATH, 'dictionary_scope_invalid')
    modules = {}
    expected = ('ap107_runtime_install.py', 'backup_adapter.py', 'ap107_dictionary_rollback.py')
    need(set(scope['modules']) == set(expected), 'module_allowlist_invalid')
    for index, name in enumerate(expected):
        file = inp / name
        meta = scope['modules'][name]
        need(file.is_file() and not file.is_symlink() and file.resolve().parent == inp, 'module_path_invalid')
        payload = file.read_bytes()
        need(len(payload) == meta['size_bytes'] and digest(payload) == meta['sha256'], 'module_pin_mismatch')
        spec = importlib.util.spec_from_file_location('ap107_dictionary_dependency_' + str(index), file)
        need(spec is not None and spec.loader is not None, 'module_import_unavailable')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        modules[name] = module
    return inp, scope, modules, job


def task_type(base, helper, native):
    class DictionaryInstaller(base.Installer):
        quiet = staticmethod(base.quiet)
        fingerprint = staticmethod(base.fingerprint)

        def __init__(self, inp, scope, job):
            super().__init__()
            self.inp, self.scope = inp, scope
            self.report.update(job_id=job, scope_sha256=SCOPE_SHA, database_read_queries=0,
                dictionary_writes=0, creation_ownership_verified=False, cache_refresh_pending=False)
            self.helper = helper
            self.native_runtime_verified = False
            self.entries = {row['path']: row for row in scope['runtime_files']}
            self.allowed = set(self.entries) | {row['path'] for row in scope['dependencies']} | {DICT_PATH}
            self.dictionary_pin = base.pin(scope['dictionary']['after'])
            self.dictionary_source = self.local(scope['dictionary']['input_name'])

        def initialize_dictionary(self):
            out = Path(os.environ.get('CLOUD_AGENT_OUTPUT_DIR', ''))
            need(out.is_absolute() and out.is_dir() and not out.is_symlink(), 'output_directory_invalid')
            need(not (out / REPORT_NAME).exists() and not (out / JOURNAL_NAME).exists(), 'output_already_exists_no_retry')
            self.out = out
            self.execution = json.loads(self.local('execution.json').read_text(encoding='utf-8'))
            need(type(self.execution) is dict and self.execution.get('schema') == 'viksale-ap107-dictionary-execution/v1'
                and self.execution.get('job_id') == self.report['job_id']
                and self.execution.get('run_id') == RUN_ID, 'execution_context_invalid')
            mode = self.execution.get('mode')
            expected_job = {'dictionary_create': self.scope['dictionary_create_job_id'],
                'dictionary_rollback': self.scope['dictionary_rollback_job_id']}
            need(mode in expected_job and self.report['job_id'] == expected_job[mode], 'execution_mode_or_job_invalid')
            self.report['mode'] = mode
            need(self.fingerprint(self.dictionary_source) == self.dictionary_pin, 'dictionary_source_pin_mismatch')
            for row in self.scope['runtime_files']:
                need(self.fingerprint(self.local(row['input_name'])) == base.pin(row['after']), 'runtime_candidate_pin_mismatch')
            owner = self.read_evidence('owner_evidence', 'owner_evidence.json')
            need(owner.get('schema') == 'viksale-ap107-owner-proof/v1' and owner.get('status') == 'verified'
                and owner.get('role') == 'owner' and owner.get('view_as') is False
                and all(owner.get(k) is True for k in ('admin_route_loaded', 'admin_catpick_get_ok', 'can_edit')),
                'owner_proof_not_verified')
            need(type(owner.get('source_report_sha256')) is str
                and re.fullmatch(r'[0-9a-f]{64}', owner['source_report_sha256']), 'owner_source_proof_missing')
            self.fresh(owner['observed_at_utc'], self.scope['owner_evidence_max_age_seconds'], 'owner_proof_stale')
            self.report['owner_proof_verified'] = True
            self.helper._BACKUP_ALLOWED = frozenset((DICT_PATH,))
            self.helper.configure_backup_adapters()
            import sbx
            self.api, self.legacy = sbx.files_v2, sbx.files
            caps = self.quiet(self.api.capabilities)
            need(type(caps) is dict and type(caps.get('features')) is dict, 'capabilities_shape_invalid')
            need(all(caps['features'].get(k) is True for k in ('sha256', 'backup_list_restore', 'database')),
                'dictionary_read_or_backup_capabilities_missing')
            self.report['capabilities'] = {k: True for k in ('sha256', 'backup_list_restore', 'database')}
            self.journal = (out / JOURNAL_NAME).open('x', encoding='utf-8', newline='\n')
            self.private_manager = tempfile.TemporaryDirectory(prefix='ap107-dictionary-')
            self.private = Path(self.private_manager.name)
            native.verify_runtime(self)
            self.checkpoint('dictionary_inputs_owner_native_contract_verified')

        def fresh(self, value, seconds, code):
            observed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            need(observed.tzinfo is not None and -30 <= (datetime.now(timezone.utc) - observed).total_seconds() <= seconds, code)

        def db_result(self, value):
            need(type(value) is dict and value.get('ok') is not False and not value.get('error'), 'db_read_failed')
            data = value['data'] if type(value.get('data')) is dict else value
            need(data.get('ok') is not False and not data.get('error'), 'db_read_failed')
            return data

        def read_owned(self, kind, sql, params):
            self.report['database_read_queries'] += 1
            data = self.db_result(self.quiet(self.api.db_query, sql, params=params, max_rows=2, offset=0, max_bytes=4096))
            rows = data.get('rows')
            need(not data.get('truncated') and type(rows) is list and len(rows) == 1, 'owned_row_missing_or_ambiguous')
            return owned_row(kind, rows[0])

        def load_seed(self, creating):
            seed = self.read_evidence('seed_receipt', 'seed_receipt.json')
            need(seed.get('schema') == 'viksale-ap107-owned-seed/v1' and seed.get('status') == 'seed_committed_verified'
                and seed.get('job_id') == self.scope['seed_job_id'] and seed.get('run_id') == RUN_ID
                and seed.get('transaction_committed') is True and seed.get('dictionary_create_allowed') is True,
                'owned_seed_not_committed_verified')
            need(type(seed.get('transaction_id')) is str and 0 < len(seed['transaction_id']) <= 1024,
                'seed_transaction_identity_missing')
            backups = seed.get('backups')
            need(type(backups) is list and len(backups) == 3
                and {row.get('table_name') for row in backups} == set(MANAGED)
                and all(type(row.get('backup_id')) is str and 0 < len(row['backup_id']) <= 1024 for row in backups),
                'seed_backup_descriptors_missing')
            before = seed.get('before')
            need(type(before) is dict and all(before.get(k) is True for k in
                ('guard_synonym_absent', 'miss_absent', 'popular_absent')), 'seed_before_absence_unconfirmed')
            if creating:
                self.fresh(seed['finished_at_utc'], self.scope['seed_evidence_max_age_seconds'], 'seed_receipt_stale')
            objects = seed.get('objects')
            need(type(objects) is dict and set(objects) == set(FIELDS), 'owned_seed_objects_invalid')
            self.owned = {kind: owned_row(kind, objects[kind]) for kind in FIELDS}
            suffix = RUN_ID.translate(str.maketrans('0123456789abcdef', 'abcdefghijklmnop'))
            guard, miss, pop = self.owned['guard_synonym'], self.owned['miss'], self.owned['popular']
            need(guard['word'] == 'apcheck' + suffix[:20] and miss['q_norm'] == 'apmiss' + suffix[12:]
                and guard['id'] > 0 and miss['id'] > 0 and guard['cat_id'] == pop['cat_id'] == self.scope['category_id'],
                'owned_seed_keys_outside_scope')
            need(guard['active'] == 0 and guard['from_miss'] is None and guard['added_by'] is None
                and pop['added_by'] is None and 0 < pop['pos'] <= 65535
                and miss['set_code'] == 'dict:cats' and miss['status'] == 'new' and miss['cnt'] == 1
                and miss['sug_targets'] is None and miss['sug_at'] is None, 'owned_seed_initial_shape_changed')
            ping = self.db_result(self.quiet(self.api.db_ping))
            need(ping.get('connected') is not False, 'database_ping_failed')
            current_guard = self.read_owned('guard_synonym',
                'SELECT id, word, cat_id, active, from_miss, added_by, created_at FROM vs_catpick_syn WHERE word = ?',
                [guard['word']])
            if creating:
                need(current_guard == guard, 'guard_seed_changed_before_dictionary_create')
                current_miss = self.read_owned('miss',
                    'SELECT id, set_code, q_norm, cnt, status, sug_targets, sug_at, first_at, last_at '
                    'FROM vs_suggest_miss WHERE set_code = ? AND q_norm = ?', ['dict:cats', miss['q_norm']])
                current_pop = self.read_owned('popular',
                    'SELECT cat_id, pos, added_by, created_at FROM vs_catpick_pop WHERE cat_id = ?', [pop['cat_id']])
                need(current_miss == miss and current_pop == pop, 'owned_seed_changed_before_dictionary_create')
            else:
                comparable = dict(current_guard)
                comparable['active'] = guard['active']
                need(current_guard['active'] in (0, 1) and comparable == guard,
                    'owned_cache_guard_missing_or_changed_no_delete')
            self.report['seed_receipt_sha256'] = self.execution['seed_receipt']['sha256']
            self.report['owned_seed_readback_verified'] = True
            self.retained_guard = current_guard
            return seed

        def check_runtime_receipt(self):
            prior = self.read_evidence('runtime_receipt', 'runtime_receipt.json')
            need(prior.get('schema') == 'viksale-ap107-install-result/v1'
                and prior.get('mode') == 'runtime_overwrite' and prior.get('status') == 'runtime_installed_verified'
                and prior.get('job_id') == self.scope['runtime_install_job_id'] and prior.get('run_id') == RUN_ID
                and prior.get('scope_sha256') == self.scope['runtime_scope_sha256'], 'runtime_install_receipt_invalid')
            rows = prior.get('attempts')
            need(type(rows) is list and len(rows) == 3 and {r.get('path') for r in rows} == set(self.entries),
                'runtime_receipt_paths_invalid')
            for row in rows:
                entry = self.entries[row['path']]
                need(row.get('verified') is True and row.get('write_returned') is True
                    and row.get('backup_guard_match') is True
                    and row.get('before') == base.pin(entry['before'])
                    and row.get('readback') == base.pin(entry['after']), 'runtime_receipt_not_verified')
            for path, entry in self.entries.items():
                need(self.read_server(path) == base.pin(entry['after']), 'runtime_after_pin_drift')

        def originals_guard(self):
            rows = []
            for path, entry in self.entries.items():
                actual = self.read_server(path)
                rows.append({'path': path, **actual, 'matches': actual == base.pin(entry['before'])})
            self.report['originals_restored_pins'] = rows
            self.report['originals_restored'] = all(row['matches'] for row in rows)
            need(self.report['originals_restored'], 'runtime_originals_not_restored_no_dictionary_delete')
            self.checkpoint('runtime_original_reference_guard')

        def protected_dictionary_backup(self, result):
            count = len(self.report['attempts'])
            result['protected_overwrite_attempted'] = False
            try:
                super().apply({'path': DICT_PATH, 'input_name': self.scope['dictionary']['input_name'],
                    'before': self.dictionary_pin, 'after': self.dictionary_pin})
            except Exception as exc:
                result['backup_error_type'] = type(exc).__name__
            if len(self.report['attempts']) == count + 1:
                row = self.report['attempts'][-1]
                result['protected_overwrite_attempted'] = row.get('write_attempted') is True
                if result['protected_overwrite_attempted']:
                    self.report['dictionary_writes'] += 1
                result['protected_overwrite_returned'] = row.get('write_returned') is True
                if 'backup' in row:
                    result['native_backup_receipt'] = row['backup']
                    result['native_backup_guard_match'] = row.get('backup_guard_match') is True

        def preserve_captured_dictionary(self, backup, result):
            current = self.read_server(DICT_PATH)
            if current == base.pin(backup):
                result['concurrent_content_preservation'] = 'already_captured_version'
                return
            if current != self.dictionary_pin:
                result['concurrent_content_preservation'] = 'other_current_bytes_preserved_backup_retained'
                return
            checked = self.helper._verify_local_backup(backup)
            need(checked['remote_path'] == DICT_PATH and base.pin(checked) == base.pin(backup), 'captured_backup_changed')
            prior = self.inventory()
            self.helper.register_backup_attempt(DICT_PATH, current)
            need(self.read_server(DICT_PATH) == current, 'captured_restore_current_changed')
            result['captured_version_restore_attempted'] = True
            self.report['site_file_writes'] += 1
            self.report['dictionary_writes'] += 1
            self.checkpoint('captured_dictionary_restore_attempt')
            returned = False
            try:
                self.quiet(self.api.restore_site_file_backup, backup['backup_path'])
                returned = True
            except Exception as exc:
                result['captured_restore_error_type'] = type(exc).__name__
            try:
                undo = self.helper.resolve_write_backup(None, prior, self.inventory(), DICT_PATH)
                result['captured_restore_undo_backup'] = self.helper.backup_record_safe(undo)
                result['captured_restore_undo_verified'] = base.pin(undo) == current and undo.get('guard_match') is True
            except Exception as exc:
                result['captured_restore_undo_error_type'] = type(exc).__name__
            self.checkpoint('captured_dictionary_restore_receipt_durable')
            result['captured_restore_readback'] = self.read_server(DICT_PATH)
            need(result['captured_restore_readback'] == base.pin(backup), 'captured_restore_readback_failed')
            result['concurrent_content_preservation'] = ('captured_version_restored_verified'
                if returned and result.get('captured_restore_undo_verified') is True
                else 'captured_version_restore_effect_observed_receipt_unconfirmed')

        def create(self):
            self.check_runtime_receipt()
            self.load_seed(creating=True)
            listing = native.full_listing(self)
            self.report['before_create_listing'] = listing
            need(listing['target_present'] is False, 'dictionary_already_exists_no_overwrite')
            attempt = {'path': DICT_PATH, 'kind': 'new', 'before_absent': True,
                'expected_after': self.dictionary_pin, 'write_attempted': True,
                'create_returned': False, 'verified': False, 'native_delete': None}
            self.report['attempts'].append(attempt)
            self.report['site_file_writes'] += 1
            self.report['dictionary_writes'] += 1
            self.checkpoint('dictionary_create_only_attempt')
            self.quiet(self.api.write_file, DICT_PATH, str(self.dictionary_source), overwrite=False)
            attempt['create_returned'] = True
            self.report['creation_ownership_verified'] = True
            self.checkpoint('dictionary_create_returned_ownership_durable')
            attempt['readback'] = self.read_server(DICT_PATH)
            need(attempt['readback'] == self.dictionary_pin, 'dictionary_create_readback_mismatch')
            attempt['verified'] = True
            self.report['dictionary'] = {'path': DICT_PATH, **self.dictionary_pin}
            self.report['cache_refresh_pending'] = True
            self.report['initial_cache_refresh'] = {'action': 'normal_UI_pop_del',
                'owned_category_id': self.owned['popular']['cat_id'], 'seed_receipt_sha256': self.report['seed_receipt_sha256']}
            self.report['status'] = 'dictionary_created_verified_cache_pending'
            self.checkpoint('dictionary_created_verified')

        def rollback_dictionary(self):
            self.load_seed(creating=False)
            creation = self.read_evidence('creation_receipt', 'creation_receipt.json')
            restored = self.read_evidence('runtime_rollback_receipt', 'runtime_rollback_receipt.json')
            need(creation.get('schema') == 'viksale-ap107-install-result/v1'
                and creation.get('mode') == 'dictionary_create'
                and creation.get('job_id') == self.scope['dictionary_create_job_id']
                and creation.get('run_id') == RUN_ID and creation.get('scope_sha256') == SCOPE_SHA,
                'dictionary_creation_receipt_identity_invalid')
            need(creation.get('input_evidence', {}).get('seed_receipt') == self.report['input_evidence']['seed_receipt'],
                'dictionary_creation_seed_receipt_mismatch')
            need(restored.get('schema') == 'viksale-ap107-install-result/v1'
                and restored.get('mode') == 'runtime_rollback' and restored.get('status') == 'runtime_restored_verified'
                and restored.get('run_id') == RUN_ID and restored.get('runtime_rollback_complete') is True
                and restored.get('originals_restored') is True
                and restored.get('scope_sha256') == self.scope['runtime_scope_sha256'],
                'runtime_rollback_not_verified')
            need(restored.get('input_evidence', {}).get('runtime_receipt')
                == creation.get('input_evidence', {}).get('runtime_receipt'), 'runtime_rollback_lineage_mismatch')
            attempts = creation.get('attempts')
            need(type(attempts) is list and len(attempts) == 1, 'dictionary_create_attempts_invalid')
            attempt = attempts[0]
            need(attempt.get('path') == DICT_PATH and attempt.get('kind') == 'new'
                and attempt.get('before_absent') is True and attempt.get('create_returned') is True
                and attempt.get('expected_after') == self.dictionary_pin and attempt.get('native_delete') is None,
                'dictionary_create_ownership_unconfirmed_no_delete')
            self.report['attempts'] = [attempt]
            self.report['creation_receipt_sha256'] = self.execution['creation_receipt']['sha256']
            self.report['creation_ownership_verified'] = True
            self.originals_guard()
            result = native.remove_owned_dictionary(self, attempt)
            self.report['rollback'].append({'path': DICT_PATH, 'kind': 'new', **result})
            self.report['dictionary'] = {'path': DICT_PATH, **self.dictionary_pin}
            self.report['cache_compensation'] = {'required': True, 'state': 'pending',
                'normal_ui_only': True, 'guard_synonym': self.retained_guard}
            self.report['cache_refresh_pending'] = True
            self.report['status'] = ('dictionary_removed_verified_cache_pending'
                if result['status'] == 'removed_verified' else 'dictionary_rollback_incomplete_no_retry')
            self.checkpoint('dictionary_rollback_file_result_cache_pending')

        def run_dictionary(self):
            self.initialize_dictionary()
            self.dependencies()
            if self.report['mode'] == 'dictionary_create':
                self.create()
            else:
                self.rollback_dictionary()

        def reconcile_failed_create(self):
            if self.report.get('mode') != 'dictionary_create' or not self.report['attempts']:
                return
            try:
                listing = native.full_listing(self)
                self.report['failed_create_readonly_listing'] = listing
                if listing['target_present'] and listing['target_regular_file']:
                    self.report['failed_create_readback'] = self.read_server(DICT_PATH)
                    self.report['cache_refresh_pending'] = True
            except Exception as exc:
                self.report['failed_create_readonly_error_type'] = type(exc).__name__
            self.checkpoint('failed_create_readonly_reconciled_no_retry')

        def finish_dictionary(self):
            self.report['finished_at_utc'] = base.stamp()
            if self.journal is not None:
                self.journal.close()
            if hasattr(self, 'private_manager'):
                self.private_manager.cleanup()
            if self.out is not None:
                with (self.out / REPORT_NAME).open('x', encoding='utf-8', newline='\n') as target:
                    json.dump(self.report, target, ensure_ascii=False, indent=2)
                    target.write('\n')
                    target.flush()
                    os.fsync(target.fileno())
    return DictionaryInstaller


def main():
    task, trusted = None, (DictionaryError,)
    try:
        inp, scope, modules, job = bootstrap()
        base, helper, native = (modules[name] for name in
            ('ap107_runtime_install.py', 'backup_adapter.py', 'ap107_dictionary_rollback.py'))
        trusted = (DictionaryError, base.DeploymentError, native.DeploymentError)
        task = task_type(base, helper, native)(inp, scope, job)
        base.quiet(task.run_dictionary)
    except Exception as exc:
        if task is None:
            print(json.dumps({'status': 'failed', 'error_code': str(exc) if isinstance(exc, trusted)
                else 'dictionary_bootstrap_failed'}))
            return 2
        task.report['status'] = 'failed'
        task.report['error_type'] = type(exc).__name__
        if isinstance(exc, trusted):
            task.report['error_code'] = str(exc)
        try:
            task.quiet(task.reconcile_failed_create)
        except Exception as reconcile:
            task.report['reconciliation_error_type'] = type(reconcile).__name__
    try:
        task.finish_dictionary()
    except Exception:
        print(json.dumps({'status': 'failed', 'error_code': 'result_write_failed_check_durable_journal'}))
        return 2
    print(json.dumps({'status': task.report['status'], 'report': REPORT_NAME if task.out else None}))
    return 0 if task.report['status'] in ('dictionary_created_verified_cache_pending',
        'dictionary_removed_verified_cache_pending') else 2


if __name__ == '__main__':
    raise SystemExit(main())
