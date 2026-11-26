"""Read-only reconciliation of the already removed f480 AP-125 fixture.

Entry: run_native_backup_reconcile(out). Public reads only: capabilities,
list_all('admin2/assets'), at most 20 backup_list pages of 100 records.
Stop on the first page containing the exact unique job-owned fixture path.
No raw records, IDs, timestamps, URLs, filenames or unknown fields are exported.
"""
import contextlib
import hashlib
import inspect
import json
import os
import re
import textwrap
from pathlib import Path

CONTEXT = {'CLOUD_AGENT_REPOSITORY': 'Garik1974/chatgpt-cloud-agent',
           'CLOUD_AGENT_BRANCH': 'main', 'CLOUD_AGENT_STREAM_ID': 'stream_224b355297',
           'CLOUD_AGENT_SITE_URL': 'https://cc131013.tw1.ru'}
FIXTURE_JOB = 'f480c80b60b93ed6906ec2bf97afb07b'
PARENT = 'admin2/assets'
NAME = 'ap125-rollback-proof-' + FIXTURE_JOB + '.txt'
TARGET = PARENT + '/' + NAME
SIZE = 162
SHA256 = 'ed6fce59c83075913040993663d46632000f83b5bcf738f6c97ea7aa15f8b4c3'
SOURCE_PINS = {
    '_data': (957, '424bc8bfc9c8929ccc5b7a3af14a8c62793b979712accfd12fe7187719cee341'),
    'list_all': (545, '6de97c1a545d8541416510d48b3b5daa683f363ff9b40ff9151935ca980f54ed'),
    'backup_list': (140, '687bb3ae9272607040104935191168ef77906bf5ff7cb02aa447c9d5ed5d4281'),
}
PATH_FIELDS = frozenset({'path', 'remote_path', 'original_path', 'source_path', 'target_path',
                         'relative_path', 'file_path', 'original', 'source', 'target'})
ID_FIELDS = frozenset({'id', 'backup_id', 'backupId', 'backupID'})
SIZE_FIELDS = frozenset({'size', 'size_bytes', 'bytes', 'length'})
HASH_FIELDS = frozenset({'sha256', 'sha256_hex', 'hash', 'checksum', 'digest'})
OP_FIELDS = frozenset({'operation', 'op', 'action', 'reason', 'event'})
TIME_FIELDS = frozenset({'created_at', 'created', 'modified', 'mtime', 'time', 'timestamp'})
FIELDS = (PATH_FIELDS | ID_FIELDS | SIZE_FIELDS | HASH_FIELDS | OP_FIELDS | TIME_FIELDS
          | frozenset({'items', 'backups', 'records', 'data', 'files', 'has_more', 'next_cursor',
                       'cursor', 'limit', 'count', 'total', 'total_count', 'type', 'kind',
                       'meta', 'metadata', 'details', 'backup', 'name', 'filename'}))
OPERATIONS = frozenset({'delete', 'write', 'create', 'overwrite', 'copy', 'move', 'restore',
                       'backup', 'backup_restore', 'backup_list', 'list'})


class ReconcileError(RuntimeError):
    pass


def require(value, code):
    if not value:
        raise ReconcileError(code)


class Discard:
    def write(self, value):
        return len(value)
    def flush(self):
        pass


def kind(value):
    return 'null' if value is None else {dict: 'object', list: 'list', str: 'string', bool: 'boolean',
            int: 'integer', float: 'number'}.get(type(value), 'unsupported')


def shape(value, depth=0):
    require(depth <= 5, 'metadata_shape_depth_limit')
    result = {'kind': kind(value)}
    if type(value) is str:
        result['nonempty'] = bool(value)
    if type(value) is dict:
        require(len(value) <= 100, 'metadata_field_limit')
        result['fields'] = {key: shape(item, depth + 1) for key, item in value.items()
                            if type(key) is str and key in FIELDS}
        result['hidden_field_name_count'] = len(value) - len(result['fields'])
    if type(value) is list:
        require(len(value) <= 100, 'metadata_record_limit')
        result.update(length=len(value), first_item_shape=shape(value[0], depth + 1) if value else None)
    return result


def record_fields(record, prefix=(), depth=0):
    require(type(record) is dict and len(record) <= 100 and depth <= 3, 'backup_record_schema_unrecognized')
    for key, value in record.items():
        if type(key) is not str or key not in FIELDS:
            continue
        path = prefix + (key,)
        yield key, value, path
        if type(value) is dict:
            yield from record_fields(value, path, depth + 1)


def matching_record(record):
    fields = list(record_fields(record))
    matched = [list(path) for key, value, path in fields if key in PATH_FIELDS and type(value) is str and value == TARGET]
    if not matched:
        return None
    result = {'exact_fixture_path_fields': matched, 'record_shape': shape(record),
              'id_fields': [], 'operation_fields': [], 'size_fields': [], 'hash_fields': [], 'time_fields': []}
    for key, value, path in fields:
        row = {'field_path': list(path), 'kind': kind(value)}
        if key in ID_FIELDS:
            row['nonempty'] = type(value) is str and bool(value)
            result['id_fields'].append(row)
        if key in OP_FIELDS:
            row = dict(row)
            row.update(recognized_operation=value if type(value) is str and value in OPERATIONS else None,
                       is_delete=value == 'delete')
            result['operation_fields'].append(row)
        if key in SIZE_FIELDS:
            result['size_fields'].append({**row, 'matches_fixture': type(value) is int and value == SIZE})
        if key in HASH_FIELDS:
            result['hash_fields'].append({**row, 'matches_fixture': type(value) is str and value == SHA256})
        if key in TIME_FIELDS:
            result['time_fields'].append(row)
    result['delete_backup_metadata_complete'] = (
        any(row['nonempty'] for row in result['id_fields'])
        and any(row['is_delete'] for row in result['operation_fields'])
        and any(row['matches_fixture'] for row in result['size_fields'])
        and any(row['matches_fixture'] for row in result['hash_fields']))
    return result


def run_native_backup_reconcile(out):
    require(all(os.environ.get(key, '').rstrip('/') == value for key, value in CONTEXT.items()), 'job_context_mismatch')
    job = os.environ.get('CLOUD_AGENT_JOB_ID', '')
    require(re.fullmatch(r'[a-f0-9]{32}', job) is not None, 'job_id_invalid')
    root = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    output = Path(out).resolve()
    require((output == root or root in output.parents) and output.is_dir(), 'output_scope_invalid')
    destination = output / 'native_backup_reconcile_report.json'
    require(not destination.exists(), 'report_already_exists')
    report = {'schema': 'viksale-native-backup-reconcile/v1', 'job_id': job, 'fixture_job_id': FIXTURE_JOB,
              'stream_id': CONTEXT['CLOUD_AGENT_STREAM_ID'], 'fixture_path': TARGET, 'status': 'started',
              'site_writes': False, 'delete_calls': 0, 'write_calls': 0, 'database_access': False,
              'browser_used': False, 'original_fixture_job_status_rewritten': False,
              'raw_records_or_ids_exported': False, 'fixture_absence_verified': False,
              'global_backup_record_uniqueness_asserted': False, 'pages': [], 'matches': []}
    try:
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
            import sbx
            api = sbx.files_v2
            for name, expected in SOURCE_PINS.items():
                definition = inspect.getattr_static(api, name)
                if isinstance(definition, (staticmethod, classmethod)):
                    definition = definition.__func__
                source = textwrap.dedent(inspect.getsource(definition)).encode('utf-8')
                require((len(source), hashlib.sha256(source).hexdigest()) == expected, 'sdk_contract_source_changed')
            report['sdk_source_pins_verified'] = True
            capabilities = api.capabilities()
            require(type(capabilities) is dict, 'capabilities_schema_unrecognized')
            report['capabilities_returned'] = True
            capabilities = None
            entries = api.list_all(PARENT)
            require(type(entries) is list and len(entries) <= 20000, 'directory_list_schema_unrecognized')
            seen = set()
            for row in entries:
                require(type(row) is dict and set(row) == {'modified', 'name', 'path', 'size', 'type'}, 'directory_record_fields_changed')
                require(type(row['modified']) is int and type(row['name']) is str and type(row['path']) is str
                        and type(row['type']) is str and (row['size'] is None or type(row['size']) is int and row['size'] >= 0), 'directory_record_types_changed')
                name = row['name']
                require(name and name not in ('.', '..') and '/' not in name and '\\' not in name
                        and '\x00' not in name and name not in seen, 'directory_entry_name_invalid_or_duplicate')
                seen.add(name)
            report['directory'] = {'parent': PARENT, 'entry_count': len(entries), 'all_entry_schemas_checked': True,
                                   'complete_list_all_returned': True, 'fixture_exact_name_present': NAME in seen}
            report['fixture_absence_verified'] = NAME not in seen
            entries = None
            cursor = 0
            for number in range(20):
                page = api.backup_list(limit=100, cursor=cursor)
                summary = {'page_number': number + 1, 'requested_cursor': cursor}
                report['pages'].append(summary)
                if number == 0:
                    report['first_page_shape'] = shape(page)
                require(type(page) is dict, 'backup_page_schema_unrecognized')
                collections = [key for key in ('items', 'backups', 'records') if type(page.get(key)) is list]
                require(len(collections) == 1, 'backup_collection_schema_unrecognized')
                records = page[collections[0]]
                require(len(records) <= 100, 'backup_page_record_limit')
                summary.update(collection_field=collections[0], record_count=len(records))
                matches = []
                for record in records:
                    match = matching_record(record)
                    if match is not None:
                        matches.append(match)
                if matches:
                    report['matches'] = matches
                    report['matching_records_on_observed_page'] = len(matches)
                    report['search_stopped_on_exact_fixture_path'] = True
                    report['status'] = 'exact_fixture_backup_records_observed'
                    break
                require(type(page.get('has_more')) is bool, 'backup_pagination_schema_unrecognized')
                summary['has_more'] = page['has_more']
                if not page['has_more']:
                    report['status'] = 'backup_inventory_exhausted_without_exact_match'
                    report['inventory_exhausted'] = True
                    break
                nxt = page.get('next_cursor')
                require(type(nxt) is int and nxt > cursor, 'backup_next_cursor_schema_unrecognized')
                cursor = nxt
            else:
                report['status'] = 'bounded_page_limit_reached'
    except Exception as exc:
        report.update(status='stopped_on_unrecognized_or_failed_read', error_type=type(exc).__name__)
        if isinstance(exc, ReconcileError):
            report['error_code'] = str(exc)
    with destination.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    return report
