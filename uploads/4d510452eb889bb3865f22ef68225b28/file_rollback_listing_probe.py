"""Bounded read-only rollback-contract supplement; no file mutation tests.

Call run_file_rollback_listing_contract_probe(output_dir, sanitizer_path).
Inspect four exact SDK method definitions and project only structural metadata
from capabilities() and list_all() for the two AP-125 parent directories.
No arbitrary directory-entry names, paths, contents, URLs or response text are
exported. A method definition or listing shape is not proof of deletion support.
"""
from __future__ import annotations

import contextlib
import hashlib
import inspect
import json
import os
import re
import types
from pathlib import Path


EXPECTED_CONTEXT = {
    'CLOUD_AGENT_STREAM_ID': 'stream_224b355297',
    'CLOUD_AGENT_REPOSITORY': 'Garik1974/chatgpt-cloud-agent',
    'CLOUD_AGENT_BRANCH': 'main',
    'CLOUD_AGENT_SITE_URL': 'https://cc131013.tw1.ru',
}
SANITIZER_PIN = {
    'size_bytes': 13318,
    'sha256': '33aa86139c7f6ddc844e0dd6b96eeaf7433db38ad22d7d81ffe1efdfed9917a5',
}
METHOD_NAMES = {'files': ('list', 'stat'), 'files_v2': ('list_all', 'backup_list')}
PARENTS = ('admin2', 'admin2/assets')
# This allowlist names structural fields, never arbitrary mapping keys. Unknown
# keys are counted without their values or identifiers being exported.
SHAPE_FIELDS = frozenset({
    'ok', 'outcome', 'status', 'error', 'error_code', 'fs', 'operation',
    'items', 'entries', 'files', 'data', 'result', 'features', 'capabilities',
    'name', 'filename', 'file_name', 'path', 'relative_path', 'full_path',
    'type', 'kind', 'is_dir', 'is_file', 'is_link', 'is_symlink', 'is_directory',
    'size', 'size_bytes', 'mtime', 'ctime', 'atime', 'modified', 'modified_at',
    'created_at', 'mode', 'permissions', 'readable', 'writable', 'exists',
    'sha256', 'hash', 'etag', 'has_more', 'next_cursor', 'cursor', 'offset',
    'limit', 'count', 'total', 'total_count', 'snapshot', 'snapshot_id',
    'version', 'api_version', 'handler_version', 'pagination', 'listing',
    'backup', 'backups', 'backup_id', 'id', 'remote_path', 'destination',
})
MAX_SHAPE_DEPTH = 5
MAX_SHAPE_NODES = 2048
MAX_SEQUENCE_SAMPLES = 24
MAX_SEQUENCE_LENGTH = 20000
MAX_MAPPING_FIELDS = 128
SAFE_CLASS = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,100}$')


class ListingContractError(RuntimeError):
    pass


def _require(value, code):
    if not value:
        raise ListingContractError(code)


def _safe_exception(exc):
    name = type(exc).__name__
    result = {'error_type': name if SAFE_CLASS.fullmatch(name) else 'OtherException'}
    if isinstance(exc, ListingContractError):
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


def _shape(value, budget, depth=0):
    """Describe bounded built-in JSON structure, never scalar values."""
    budget[0] += 1
    _require(budget[0] <= MAX_SHAPE_NODES, 'shape_node_limit')
    _require(depth <= MAX_SHAPE_DEPTH, 'shape_depth_limit')
    if value is None:
        return {'kind': 'null'}
    if type(value) is bool:
        return {'kind': 'boolean'}
    if type(value) is int:
        return {'kind': 'integer'}
    if type(value) is float:
        return {'kind': 'number'}
    if type(value) is str:
        return {'kind': 'string', 'value_exported': False}
    if type(value) is list:
        _require(len(value) <= MAX_SEQUENCE_LENGTH, 'shape_sequence_limit')
        shapes = {}
        for item in value[:MAX_SEQUENCE_SAMPLES]:
            projected = _shape(item, budget, depth + 1)
            identity = json.dumps(projected, sort_keys=True, separators=(',', ':'))
            shapes[identity] = projected
        return {
            'kind': 'list', 'length': len(value),
            'sample_count': min(len(value), MAX_SEQUENCE_SAMPLES),
            'all_item_shapes_examined': len(value) <= MAX_SEQUENCE_SAMPLES,
            'sampled_item_shapes': [shapes[key] for key in sorted(shapes)],
        }
    if type(value) is dict:
        _require(len(value) <= MAX_MAPPING_FIELDS, 'shape_mapping_limit')
        fields = {}
        unexported = 0
        for key, item in value.items():
            if type(key) is str and key in SHAPE_FIELDS:
                fields[key] = _shape(item, budget, depth + 1)
            else:
                unexported += 1
        return {'kind': 'object', 'field_count': len(value),
                'recognized_fields': {key: fields[key] for key in sorted(fields)},
                'unexported_field_name_count': unexported}
    # Object repr/type names are not a JSON contract and may contain user data.
    return {'kind': 'unsupported_non_json_value', 'value_exported': False}


def _load_sanitizer(sanitizer_path, input_root):
    candidate = Path(sanitizer_path)
    _require(not candidate.is_symlink(), 'sanitizer_symlink_forbidden')
    path = candidate.resolve()
    _require(input_root in path.parents and path.is_file(), 'sanitizer_outside_job_input')
    content = path.read_bytes()
    observed = {'size_bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest()}
    _require(observed == SANITIZER_PIN, 'sanitizer_integrity_mismatch')
    module = types.ModuleType('verified_file_rollback_sanitizer')
    module.__file__ = str(path)
    # The exact pinned file has only imports, constants and definitions at
    # import time. Its __main__ guard is false; its SDK entry is never invoked.
    exec(compile(content, '<verified_file_rollback_sanitizer>', 'exec', dont_inherit=True), module.__dict__)
    return module


def run_file_rollback_listing_contract_probe(output_dir, sanitizer_path):
    report = {
        'schema': 'viksale-file-rollback-listing-contract/v1',
        'status': 'started', 'phase': 'context',
        'stream_id': EXPECTED_CONTEXT['CLOUD_AGENT_STREAM_ID'],
        'site_writes': False, 'database_access': False, 'browser_used': False,
        'mutating_sdk_methods_invoked': False, 'deletion_or_rollback_tested': False,
        'instance_state_serialized': False, 'credential_values_exported': False,
        'directory_entry_names_exported': False, 'raw_response_values_exported': False,
        'listing_projection_is_structural_only': True,
        'absence_or_completeness_inferred_from_shape': False,
        'sanitizer': dict(SANITIZER_PIN),
        'method_definitions': {}, 'sdk_read_calls': [], 'listings': [],
    }
    destination = None
    discarded = _DiscardOutput()
    try:
        _require(all(os.environ.get(key, '').rstrip('/') == expected
                     for key, expected in EXPECTED_CONTEXT.items()), 'job_context_mismatch')
        identifier = os.environ.get('CLOUD_AGENT_JOB_ID', '')
        _require(re.fullmatch(r'[a-f0-9]{32}', identifier) is not None, 'job_id_invalid')
        report['job_id'] = identifier
        output_root = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
        output = Path(output_dir).resolve()
        _require(output == output_root or output_root in output.parents, 'output_outside_job_scope')
        _require(output.is_dir(), 'output_directory_missing')
        destination = output / 'file_rollback_listing_contract.json'
        _require(not destination.exists(), 'report_already_exists')
        input_root = Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve()
        _require(input_root.is_dir(), 'input_directory_missing')

        report['phase'] = 'sanitizer_integrity'
        sanitizer = _load_sanitizer(sanitizer_path, input_root)
        report['phase'] = 'sdk_method_definitions'
        with contextlib.redirect_stdout(discarded), contextlib.redirect_stderr(discarded):
            import sbx

            source_budget = 0
            services = {}
            for service_name, names in METHOD_NAMES.items():
                service = inspect.getattr_static(sbx, service_name, None)
                _require(service is not None, 'sdk_service_unavailable')
                services[service_name] = service
                definitions = sanitizer._method_definitions(service)
                for method_name in names:
                    _require(method_name in definitions, 'sdk_method_definition_unavailable')
                    function = definitions[method_name]
                    key = service_name + '.' + method_name
                    row, source_budget = sanitizer._redacted_source(function, source_budget)
                    row['parameters'] = sanitizer._signature(function)
                    report['method_definitions'][key] = row
            report['source_bytes_inspected'] = source_budget

            api = services['files_v2']
            report['phase'] = 'capabilities_metadata'
            report['sdk_read_calls'].append({'method': 'files_v2.capabilities', 'status': 'attempted'})
            capabilities = api.capabilities()
            report['capabilities_shape'] = _shape(capabilities, [0])
            capabilities = None
            report['sdk_read_calls'][-1]['status'] = 'returned'

            report['phase'] = 'parent_listing_metadata'
            for parent in PARENTS:
                row = {'parent': parent, 'method': 'files_v2.list_all', 'status': 'started'}
                report['listings'].append(row)
                call = {'method': 'files_v2.list_all', 'parent': parent, 'status': 'attempted'}
                report['sdk_read_calls'].append(call)
                try:
                    raw = api.list_all(parent)
                    call['status'] = 'returned'
                    row['shape'] = _shape(raw, [0])
                    raw = None
                    row['status'] = 'projected'
                except Exception as exc:
                    row.update(status='failed', **_safe_exception(exc))
            _require(len(report['listings']) == 2 and all(row['status'] == 'projected'
                     for row in report['listings']), 'listing_projection_incomplete')
        report['status'] = 'completed_read_only_contract_probe'
    except Exception as exc:
        report.update(status='failed', failure_phase=report['phase'], **_safe_exception(exc))
    finally:
        report['suppressed_sdk_output_characters'] = discarded.characters
        report['phase'] = 'finished'
        if destination is not None and not destination.exists():
            with destination.open('x', encoding='utf-8', newline='\n') as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
    return report
