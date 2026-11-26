"""One explicitly scoped AP-125 native-backup/delete fixture; inert on import.

Entry: run_native_rollback_fixture(output_dir, backup_adapter_path).
Only the fixed job-owned .txt path may be created, overwritten with identical
bytes, or deleted. No production file, browser or database is accessed.

Public delete(path) has no expected-hash argument. The final comparison and
deletion are not atomic; observed changes block deletion, and backups remain.
This fixture captures a real response shape for later review. It does not
predeclare the location or semantics of an undocumented server backup ID.
"""
from __future__ import annotations

import contextlib
import hashlib
import inspect
import json
import os
import re
import tempfile
import textwrap
import types
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


EXPECTED_JOB_ID = 'f480c80b60b93ed6906ec2bf97afb07b'
EXPECTED_ENVIRONMENT = {
    'CLOUD_AGENT_JOB_ID': EXPECTED_JOB_ID,
    'CLOUD_AGENT_STREAM_ID': 'stream_224b355297',
    'CLOUD_AGENT_REPOSITORY': 'Garik1974/chatgpt-cloud-agent',
    'CLOUD_AGENT_BRANCH': 'main',
    'CLOUD_AGENT_SITE_URL': 'https://cc131013.tw1.ru',
}
PARENT = 'admin2/assets'
FIXTURE_NAME = 'ap125-rollback-proof-' + EXPECTED_JOB_ID + '.txt'
FIXTURE_PATH = PARENT + '/' + FIXTURE_NAME
FIXTURE_BYTES = (
    'AP-125 temporary native rollback proof.\n'
    'job_id=' + EXPECTED_JOB_ID + '\n'
    'stream_id=stream_224b355297\n'
    'Harmless plain text. No application logic or secrets.\n'
).encode('utf-8')
EXPECTED_PIN = {'size_bytes': len(FIXTURE_BYTES),
                'sha256': hashlib.sha256(FIXTURE_BYTES).hexdigest()}
ADAPTER_PIN = {'size_bytes': 13141,
               'sha256': '6f8b579814f1eb81368b2d573d6442e2fc170b23fb6a93bd3bd71e2eeb02acc4'}
DELETE_SOURCE_PIN = {'size_bytes': 90,
                     'sha256': '6c083b072bf6b81ef717240e1346c443ba6f721e970fc1f9daacfafacfdfc54b'}
LIST_SOURCE_PIN = {'size_bytes': 545,
                   'sha256': '6de97c1a545d8541416510d48b3b5daa683f363ff9b40ff9151935ca980f54ed'}
LIST_FIELDS = frozenset({'modified', 'name', 'path', 'size', 'type'})
SAFE_FIELD = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')
SAFE_CLASS = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,100}$')
RESPONSE_FIELDS = frozenset({
    'ok', 'outcome', 'status', 'fs', 'operation', 'op', 'data', 'result',
    'backup', 'backups', 'backup_id', 'backupId', 'backupID', 'id',
    'backup_path', 'backup_file', 'backup_name', 'backup_ref', 'backup_reference',
    'backup_created', 'backup_verified', 'backup_metadata', 'backup_info',
    'file', 'file_id', 'path', 'name', 'source', 'source_path', 'original_path',
    'target', 'target_path', 'destination', 'deleted', 'removed', 'type', 'kind',
    'size', 'size_bytes', 'sha256', 'hash', 'checksum', 'verified', 'created_at',
    'modified', 'timestamp', 'time', 'meta', 'metadata', 'details',
    'error', 'error_code', 'message', 'code', 'request_id', 'operation_id',
})


class FixtureError(RuntimeError):
    pass


def _require(value, code):
    if not value:
        raise FixtureError(code)


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def _pin(path):
    digest = hashlib.sha256()
    size = 0
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(65536), b''):
            size += len(block)
            digest.update(block)
    return {'size_bytes': size, 'sha256': digest.hexdigest()}


def _safe_exception(exc):
    name = type(exc).__name__
    result = {'error_type': name if SAFE_CLASS.fullmatch(name) else 'OtherException'}
    if isinstance(exc, FixtureError):
        result['error_code'] = str(exc)
    return result


class _DiscardOutput:
    def __init__(self):
        self.characters = 0

    def write(self, value):
        self.characters += len(value)
        return len(value)

    def flush(self):
        return None


def _method_pin(service, name):
    definition = inspect.getattr_static(service, name, None)
    if isinstance(definition, (staticmethod, classmethod)):
        definition = definition.__func__
    _require(inspect.isfunction(definition), 'sdk_public_method_definition_unavailable')
    source = textwrap.dedent(inspect.getsource(definition)).encode('utf-8')
    return {'size_bytes': len(source), 'sha256': hashlib.sha256(source).hexdigest()}


def _load_adapter(path, input_root):
    candidate = Path(path)
    _require(not candidate.is_symlink(), 'backup_adapter_symlink_forbidden')
    resolved = candidate.resolve()
    _require(input_root in resolved.parents and resolved.is_file(), 'backup_adapter_outside_input')
    content = resolved.read_bytes()
    _require({'size_bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest()} == ADAPTER_PIN,
             'backup_adapter_integrity_mismatch')
    adapter = types.ModuleType('verified_ap125_native_fixture_backup_adapter')
    adapter.__file__ = str(resolved)
    exec(compile(content, '<verified_native_fixture_backup_adapter>', 'exec', dont_inherit=True), adapter.__dict__)
    adapter._BACKUP_ALLOWED = frozenset({FIXTURE_PATH})
    adapter.configure_backup_adapters()
    return adapter


def _full_listing(api):
    """Validate every row in the SDK's complete flat list, not a sample."""
    rows = api.list_all(PARENT)
    _require(type(rows) is list and len(rows) <= 20000, 'full_listing_not_bounded_flat_list')
    seen = set()
    matches = []
    for row in rows:
        _require(type(row) is dict and set(row) == LIST_FIELDS, 'full_listing_record_fields_changed')
        _require(type(row['modified']) is int and type(row['name']) is str
                 and type(row['path']) is str and type(row['type']) is str
                 and (row['size'] is None or type(row['size']) is int and row['size'] >= 0),
                 'full_listing_record_types_changed')
        name = row['name']
        _require(bool(name) and name not in ('.', '..') and '/' not in name
                 and '\\' not in name and '\x00' not in name
                 and PurePosixPath(name).name == name, 'full_listing_name_not_basename')
        _require(name not in seen, 'full_listing_duplicate_name')
        seen.add(name)
        if name == FIXTURE_NAME:
            matches.append(row)
    _require(len(matches) <= 1, 'fixture_listing_ambiguous')
    return {'parent': PARENT, 'entry_count': len(rows), 'all_entry_schemas_checked': True,
            'complete_public_list_all_returned': True, 'exact_name_match_count': len(matches),
            'fixture_present': bool(matches),
            'fixture_size_matches_expected': bool(matches) and matches[0]['size'] == EXPECTED_PIN['size_bytes']}


def _read_fixture_pin(api, work, label):
    destination = work / (label + '.txt')
    _require(not destination.exists(), 'fixture_snapshot_exists')
    api.read_to_file(FIXTURE_PATH, str(destination))
    _require(destination.is_file() and not destination.is_symlink(), 'fixture_snapshot_not_regular')
    return _pin(destination)


def _kind(value):
    if value is None:
        return 'null'
    return {bool: 'boolean', int: 'integer', float: 'number', str: 'string',
            dict: 'object', list: 'list'}.get(type(value), 'unsupported_non_json_value')


def _response_shape(value, budget, backup_fields, path=(), depth=0):
    """Only safe field names, scalar types and nonempty-string metadata."""
    budget[0] += 1
    _require(budget[0] <= 1024 and depth <= 7, 'response_shape_limit')
    kind = _kind(value)
    result = {'kind': kind}
    if type(value) is str:
        result.update(value_exported=False, nonempty=bool(value))
    elif type(value) is dict:
        _require(len(value) <= 128, 'response_field_limit')
        fields = {}
        hidden = 0
        for key, item in value.items():
            if (type(key) is not str or key not in RESPONSE_FIELDS or not SAFE_FIELD.fullmatch(key)
                    or re.fullmatch(r'[A-Fa-f0-9]{24,}', key)):
                hidden += 1
                continue
            next_path = path + (key,)
            fields[key] = _response_shape(item, budget, backup_fields, next_path, depth + 1)
            if 'backup' in key.lower() or (key.lower() == 'id'
                    and any('backup' in segment.lower() for segment in path)):
                entry = {'field_path': list(next_path), 'present': True, 'kind': _kind(item),
                         'interpretation': 'field_name_metadata_only'}
                if type(item) is str:
                    entry['nonempty'] = bool(item)
                backup_fields.append(entry)
        result.update(fields={key: fields[key] for key in sorted(fields)},
                      unexported_field_name_count=hidden)
    elif type(value) is list:
        _require(len(value) <= 10000, 'response_list_limit')
        result.update(length=len(value), sampled_count=min(8, len(value)),
                      item_shapes=[_response_shape(item, budget, backup_fields,
                                                   path + ('list_item',), depth + 1)
                                   for item in value[:8]])
    return result


def _delete_response_evidence(raw):
    is_object = type(raw) is dict
    fs = raw.get('fs') if is_object else None
    fs_object = type(fs) is dict
    checks = {
        'ok_is_true': is_object and raw.get('ok') is True,
        'outcome_is_success': is_object and raw.get('outcome') == 'success',
        'fs_operation_is_delete': fs_object and fs.get('operation') == 'delete',
    }
    checks['documented_success'] = all(checks.values())
    fields = []
    try:
        shape = _response_shape(raw, [0], fields)
        projection_ok = True
    except Exception as exc:
        shape = {'status': 'projection_failed', **_safe_exception(exc)}
        projection_ok = False
    return {'documented_fields': checks, 'shape': shape, 'shape_projected': projection_ok,
            'backup_named_fields': fields,
            'raw_values_exported': False, 'server_backup_identifier_location_predeclared': False,
            'server_backup_identifier_semantics_require_review': True}


def run_native_rollback_fixture(output_dir, backup_adapter_path):
    report = {
        'schema': 'viksale-native-rollback-fixture/v1', 'stage_id': 'AP-125',
        'job_id': EXPECTED_JOB_ID, 'stream_id': EXPECTED_ENVIRONMENT['CLOUD_AGENT_STREAM_ID'],
        'status': 'started', 'phase': 'context', 'started_at': _stamp(),
        'fixture_path': FIXTURE_PATH, 'fixture_pin': dict(EXPECTED_PIN),
        'allowed_remote_mutation_paths': [FIXTURE_PATH],
        'reference_scope': 'Unique job-owned plain text fixture; this job creates no application references.',
        'site_writes': False, 'production_files_changed': False,
        'database_access': False, 'browser_used': False,
        'create_calls': 0, 'protected_overwrite_calls': 0, 'delete_calls': 0,
        'create_returned': False, 'native_backup_verified': False,
        'delete_response_confirmed': False, 'fixture_absence_verified': False,
        'deletion_succeeded': False,
        'fixture_cycle_verified': False,
        'atomic_delete_comparison_supported': False,
        'delete_race_limitation': 'Public delete(path) has no expected-hash parameter. A change between the final verified read and deletion cannot be excluded. Observed mismatches block deletion; verified backups are retained.',
        'raw_sdk_response_values_exported': False,
        'production_delete_contract_ready': False,
        'server_backup_identifier_review_required': True,
        'backup_adapter_pin': dict(ADAPTER_PIN),
    }
    destination = journal = temporary = work = api = adapter = None
    discarded = _DiscardOutput()
    journal_sequence = 0
    journal_broken = False

    def checkpoint(phase, details=None):
        nonlocal journal_sequence, journal_broken
        report['phase'] = phase
        _require(journal is not None and not journal_broken, 'journal_unavailable')
        journal_sequence += 1
        event = {'sequence': journal_sequence, 'at': _stamp(), 'phase': phase,
                 'job_id': EXPECTED_JOB_ID, 'fixture_path': FIXTURE_PATH}
        if details is not None:
            event['details'] = details
        try:
            journal.write(json.dumps(event, ensure_ascii=False, separators=(',', ':')) + '\n')
            journal.flush()
            os.fsync(journal.fileno())
        except Exception:
            journal_broken = True
            raise FixtureError('durable_journal_failed') from None

    def retain_listing(label):
        observation = _full_listing(api)
        report[label] = observation
        checkpoint(label, observation)
        return observation

    def post_delete_checkpoint(phase, details):
        # A logging failure after the single mutation must not suppress the
        # remaining read-only reconciliation. It still prevents a passed result.
        try:
            checkpoint(phase, details)
        except Exception as exc:
            report.setdefault('post_delete_journal_errors', []).append(_safe_exception(exc))

    try:
        _require(re.fullmatch(r'[a-f0-9]{32}', EXPECTED_JOB_ID) is not None, 'fixed_job_id_invalid')
        _require(all(os.environ.get(key, '').rstrip('/') == expected
                     for key, expected in EXPECTED_ENVIRONMENT.items()), 'fixture_job_context_mismatch')
        output_root = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
        output = Path(output_dir).resolve()
        input_root = Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve()
        _require((output == output_root or output_root in output.parents)
                 and output.is_dir() and input_root.is_dir(), 'fixture_job_directories_invalid')
        destination = output / 'native_rollback_fixture_report.json'
        journal_path = output / 'native_rollback_fixture_journal.jsonl'
        _require(not destination.exists() and not journal_path.exists(), 'fixture_report_or_journal_exists')
        journal = journal_path.open('x', encoding='utf-8', newline='\n')
        checkpoint('context_verified', {'fixture_pin': EXPECTED_PIN})
        adapter = _load_adapter(backup_adapter_path, input_root)
        checkpoint('backup_adapter_verified', ADAPTER_PIN)
        temporary = tempfile.TemporaryDirectory(prefix='ap125-native-rollback-', dir=str(input_root))
        work = Path(temporary.name)
        source = work / 'fixture-source.txt'
        with source.open('xb') as stream:
            stream.write(FIXTURE_BYTES)
        _require(_pin(source) == EXPECTED_PIN, 'fixture_source_integrity_mismatch')

        with contextlib.redirect_stdout(discarded), contextlib.redirect_stderr(discarded):
            import sbx

            api = sbx.files_v2
            legacy = sbx.files
            _require(_method_pin(legacy, 'delete') == DELETE_SOURCE_PIN, 'sdk_delete_definition_changed')
            _require(_method_pin(api, 'list_all') == LIST_SOURCE_PIN, 'sdk_listing_definition_changed')
            report['sdk_definition_pins'] = {'files.delete': DELETE_SOURCE_PIN,
                                             'files_v2.list_all': LIST_SOURCE_PIN}
            for name in ('capabilities', 'list_all', 'read_to_file', 'write_file', 'site_file_backups'):
                _require(callable(getattr(api, name, None)), 'required_public_sdk_method_missing')
            capabilities = api.capabilities()
            _require(type(capabilities) is dict and type(capabilities.get('features')) is dict
                     and capabilities['features'].get('sha256') is True, 'sdk_sha256_capability_unconfirmed')
            capabilities = None
            checkpoint('public_sdk_contract_verified', report['sdk_definition_pins'])
            before = retain_listing('before_create_listing')
            _require(before['fixture_present'] is False, 'fixture_path_preexists')

            report['create_calls'] += 1
            report['site_writes'] = True
            checkpoint('fixture_create_attempted', {'overwrite': False, 'expected': EXPECTED_PIN})
            try:
                api.write_file(FIXTURE_PATH, str(source), overwrite=False)
                report['create_returned'] = True
            except Exception as exc:
                report['create_error'] = _safe_exception(exc)
                checkpoint('fixture_create_response_ambiguous', report['create_error'])
                retain_listing('after_ambiguous_create_listing')
                raise FixtureError('ambiguous_create_no_followup_mutation') from None
            created = _read_fixture_pin(api, work, 'created-readback')
            report['created_readback'] = created
            checkpoint('fixture_create_readback', created)
            _require(created == EXPECTED_PIN, 'created_fixture_bytes_changed')
            present = retain_listing('before_native_backup_listing')
            _require(present['fixture_present'] and present['fixture_size_matches_expected'],
                     'fixture_not_present_with_expected_size')
            before_backup = _read_fixture_pin(api, work, 'before-native-backup')
            _require(before_backup == EXPECTED_PIN and _pin(source) == EXPECTED_PIN,
                     'fixture_changed_before_native_backup')
            prior = adapter.normalize_backup_inventory(api.site_file_backups(limit=100))
            adapter.register_backup_attempt(FIXTURE_PATH, before_backup)
            report['protected_overwrite_calls'] += 1
            checkpoint('identical_protected_overwrite_attempted', {'overwrite': True, 'expected': EXPECTED_PIN})
            raw_write = None
            try:
                raw_write = api.write_file(FIXTURE_PATH, str(source), overwrite=True)
                report['protected_overwrite_returned'] = True
            except Exception as exc:
                report['protected_overwrite_returned'] = False
                report['protected_overwrite_error'] = _safe_exception(exc)
                checkpoint('protected_overwrite_response_ambiguous', report['protected_overwrite_error'])
            try:
                receipt = adapter.resolve_write_backup(raw_write, prior, [], FIXTURE_PATH)
                report['backup_inventory_fallback_used'] = False
            except Exception as first:
                report['backup_initial_resolution_error'] = _safe_exception(first)
                later = adapter.normalize_backup_inventory(api.site_file_backups(limit=100))
                receipt = adapter.resolve_write_backup(raw_write, prior, later, FIXTURE_PATH)
                report['backup_inventory_fallback_used'] = True
            raw_write = None
            safe_receipt = adapter.backup_record_safe(receipt)
            report['native_backup_receipt'] = safe_receipt
            # This durable receipt MUST precede the guard assertion: an explicit
            # receipt can contain intervening bytes captured by the SDK itself.
            checkpoint('native_backup_receipt_verified', {'receipt': safe_receipt})
            report['native_backup_guard_match'] = (
                receipt.get('guard_match') is True
                and {'size_bytes': safe_receipt['size_bytes'], 'sha256': safe_receipt['sha256']} == EXPECTED_PIN)
            _require(report['native_backup_guard_match'], 'native_backup_captured_intervening_content_no_delete')
            report['native_backup_verified'] = True
            after_backup = _read_fixture_pin(api, work, 'after-native-backup')
            report['after_native_backup_readback'] = after_backup
            checkpoint('native_backup_and_readback', {'readback': after_backup})
            _require(after_backup == EXPECTED_PIN, 'fixture_changed_after_native_backup_no_delete')

            before_delete = retain_listing('before_delete_listing')
            _require(before_delete['fixture_present'] and before_delete['fixture_size_matches_expected'],
                     'fixture_missing_or_size_changed_before_delete')
            rechecked = adapter._verify_local_backup(safe_receipt)
            _require(rechecked['remote_path'] == FIXTURE_PATH
                     and {'size_bytes': rechecked['size_bytes'], 'sha256': rechecked['sha256']} == EXPECTED_PIN,
                     'native_backup_changed_before_delete')
            final_pin = _read_fixture_pin(api, work, 'immediately-before-delete')
            report['immediately_before_delete_pin'] = final_pin
            _require(final_pin == EXPECTED_PIN, 'fixture_content_changed_before_delete_no_delete')
            _require(report['delete_calls'] == 0 and report['create_returned'] is True
                     and report['native_backup_verified'] is True, 'delete_preconditions_not_met')
            report['delete_calls'] = 1
            checkpoint('documented_public_delete_attempted', {
                'method': 'sbx.files.delete', 'expected': EXPECTED_PIN,
                'atomic_compare_supported': False, 'native_backup_preverified': True})
            raw_delete = None
            try:
                raw_delete = legacy.delete(FIXTURE_PATH)
                report['delete_returned'] = True
            except Exception as exc:
                report['delete_returned'] = False
                report['delete_error'] = _safe_exception(exc)
            report['delete_response'] = _delete_response_evidence(raw_delete)
            raw_delete = None
            report['delete_response_confirmed'] = report['delete_response']['documented_fields']['documented_success']
            post_delete_checkpoint('delete_response_observed', {
                'delete_returned': report['delete_returned'], 'evidence': report['delete_response'],
                'error': report.get('delete_error')})
            # A failed or ambiguous delete is never retried. Reconciliation is
            # read-only. If absent, no hash/stat/read-to-file follows deletion.
            after_delete = _full_listing(api)
            report['after_delete_listing'] = after_delete
            report['fixture_absence_verified'] = after_delete['fixture_present'] is False
            report['deletion_succeeded'] = (report['delete_response_confirmed'] is True
                                             and report['fixture_absence_verified'] is True)
            post_delete_checkpoint('after_delete_listing', {
                **after_delete, 'deletion_succeeded': report['deletion_succeeded']})
            if after_delete['fixture_present']:
                residual = _read_fixture_pin(api, work, 'after-delete-present')
                report['residual_fixture_pin'] = residual
                report['residual_content_matches_fixture'] = residual == EXPECTED_PIN
                post_delete_checkpoint('residual_file_preserved_no_retry', {'observed_pin': residual,
                           'matches_fixture': report['residual_content_matches_fixture']})
                raise FixtureError('fixture_still_present_after_one_delete_no_retry')
            _require(report['delete_returned'] is True and report['delete_response_confirmed'] is True,
                     'fixture_absent_delete_response_unconfirmed_no_retry')
            _require(report['delete_response']['shape_projected'] is True, 'delete_response_shape_unavailable')
            _require(not journal_broken and not report.get('post_delete_journal_errors'),
                     'post_delete_durable_journal_unavailable')
            report['status'] = 'passed_fixture_removed_receipt_review_required'
            report['fixture_cycle_verified'] = True
            checkpoint('fixture_cycle_verified_receipt_review_required', {
                'absence_verified': True, 'native_backup_retained': True,
                'server_backup_identifier_semantics_require_review': True})
    except Exception as exc:
        report.update(status='failed', failure_phase=report['phase'], **_safe_exception(exc))
        if journal is not None and not journal_broken:
            try:
                checkpoint('fixture_stopped_without_retry', {
                    'failure_phase': report['failure_phase'], **_safe_exception(exc),
                    'create_calls': report['create_calls'], 'delete_calls': report['delete_calls'],
                    'native_backup_receipt_retained': 'native_backup_receipt' in report})
            except Exception as journal_exc:
                report['failure_journal_error'] = _safe_exception(journal_exc)
    finally:
        cleanup = {'private_workspace_removed': temporary is None,
                   'native_backup_deleted_by_probe': False, 'remote_cleanup_retries': 0}
        if temporary is not None:
            try:
                temporary.cleanup()
                cleanup['private_workspace_removed'] = work is not None and not work.exists()
            except Exception as exc:
                cleanup['private_workspace_removed'] = False
                cleanup['error'] = _safe_exception(exc)
        report['cleanup'] = cleanup
        if not cleanup['private_workspace_removed']:
            report['status'] = 'failed'
            report['cleanup_incomplete'] = True
        report['suppressed_sdk_output_characters'] = discarded.characters
        report['finished_at'] = _stamp()
        report['phase'] = 'finished'
        if journal is not None:
            try:
                if not journal_broken:
                    checkpoint('finished', {'status': report['status'], 'cleanup': cleanup,
                        'fixture_absence_verified': report['fixture_absence_verified']})
                journal.close()
            except Exception as exc:
                journal_broken = True
                report['status'] = 'failed'
                report['final_journal_error'] = _safe_exception(exc)
        report['journal_record_count'] = journal_sequence
        report['journal_durable'] = journal is not None and not journal_broken
        if destination is not None and not destination.exists():
            try:
                with destination.open('x', encoding='utf-8', newline='\n') as stream:
                    json.dump(report, stream, ensure_ascii=False, indent=2)
                    stream.write('\n')
                    stream.flush()
                    os.fsync(stream.fileno())
            except Exception as exc:
                report['status'] = 'failed'
                report['report_write_error'] = _safe_exception(exc)
    return report
