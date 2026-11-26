"""Historical, executed SDK backup adapter extracted without behavioral edits.
Source: Garik1974/chatgpt-cloud-agent/inbox/5f127997026e41e0829602be39ebe331.json
Commit: 710524173e163998f29af0238e70effeb0352ef8
The caller must set _BACKUP_ALLOWED to the exact new task paths before configure_backup_adapters().
This module does not deploy or restore anything on import.
"""
import os
import re
import json
import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

class AcceptanceError(RuntimeError):pass

_BACKUP_SCHEMA = "cloud-agent-site-file-backup/v1"
_BACKUP_CONTEXT = None
_BACKUP_ALLOWED = frozenset()
class BackupAdapterError(RuntimeError): pass


def _backup_runtime_identity():
    site = urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', ''))
    identity = {
        'repository': os.environ.get('CLOUD_AGENT_REPOSITORY'),
        'branch': os.environ.get('CLOUD_AGENT_BRANCH'),
        'stream_id': os.environ.get('CLOUD_AGENT_STREAM_ID'),
        'site_domain': site.hostname,
        'job_id': os.environ.get('CLOUD_AGENT_JOB_ID'),
    }
    if (identity['repository'] != 'Garik1974/chatgpt-cloud-agent'
            or identity['branch'] != 'main'
            or identity['stream_id'] != 'stream_224b355297'
            or identity['site_domain'] != 'cc131013.tw1.ru'
            or site.scheme != 'https' or site.port not in (None, 443)
            or site.username is not None or site.password is not None
            or site.path not in ('', '/') or site.query or site.fragment
            or not identity['job_id']):
        raise BackupAdapterError('backup_runtime_identity_mismatch')
    return identity

def configure_backup_adapters(backup_root=None):
    """Bind this process once to the verified current job and optional real root.

    backup_root, if provided, is the observed SDK *site_files* directory itself.
    If CLOUD_AGENT_BACKUP_DIR is set, its documented /site_files child is used.
    If neither is available, no default BASE location is invented.
    This function creates no directories and reads no credentials.
    """
    global _BACKUP_CONTEXT
    identity = _backup_runtime_identity()
    configured = str(os.environ.get('CLOUD_AGENT_BACKUP_DIR') or '').strip()
    root = Path(backup_root).expanduser().resolve() if backup_root else (
        (Path(configured).expanduser() / 'site_files').resolve() if configured else None)
    if root is not None and not root.is_absolute():
        raise BackupAdapterError('backup_root_not_absolute')
    if _BACKUP_CONTEXT is not None:
        if _BACKUP_CONTEXT['identity'] != identity or _BACKUP_CONTEXT['root'] != root:
            raise BackupAdapterError('backup_context_rebind_forbidden')
        return
    _BACKUP_CONTEXT = {
        'identity': identity, 'root': root, 'nonce': uuid.uuid4().hex,
        'attempts': {},
    }

def _backup_context():
    if _BACKUP_CONTEXT is None:
        raise BackupAdapterError('backup_context_not_configured')
    if _BACKUP_CONTEXT['identity'] != _backup_runtime_identity():
        raise BackupAdapterError('backup_runtime_identity_changed')
    return _BACKUP_CONTEXT

def _backup_remote_path(value):
    if not isinstance(value, str) or value not in _BACKUP_ALLOWED:
        raise BackupAdapterError('backup_remote_path_not_allowed')
    p = PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or str(p) != value:
        raise BackupAdapterError('backup_remote_path_not_canonical')
    return value

def register_backup_attempt(path, before):
    """Record the actual just-read baseline, not a stale manifest-only guess."""
    context = _backup_context()
    path = _backup_remote_path(path)
    sha = before.get('sha256') if isinstance(before, dict) else None
    size = before.get('size_bytes') if isinstance(before, dict) else None
    if not isinstance(sha, str) or re.fullmatch(r'[a-f0-9]{64}', sha) is None:
        raise BackupAdapterError('backup_attempt_digest_invalid')
    if type(size) is not int or size < 0:
        raise BackupAdapterError('backup_attempt_size_invalid')
    context['attempts'][path] = {'sha256': sha, 'size_bytes': size}

def _backup_identity(value):
    if not isinstance(value, str) or not value.strip():
        raise BackupAdapterError('backup_path_invalid')
    p = Path(value).expanduser()
    if not p.is_absolute():
        raise BackupAdapterError('backup_path_not_absolute')
    # Identity survives missing/broken old backups, so an old record cannot
    # become a false "new delta" merely because verification later succeeds.
    return os.path.normcase(str(p.resolve(strict=False)))

def _verify_local_backup(raw):
    """Validate both actual file bytes and the JSON that restore will consume."""
    context = _backup_context()
    if not isinstance(raw, dict) or raw.get('schema') != _BACKUP_SCHEMA:
        raise BackupAdapterError('backup_schema_invalid')
    remote_path = _backup_remote_path(raw.get('remote_path'))
    key = _backup_identity(raw.get('backup_path'))
    backup = Path(raw['backup_path']).expanduser()
    metadata_path = Path(str(backup) + '.json')
    if backup.is_symlink() or metadata_path.is_symlink():
        raise BackupAdapterError('backup_symlink_not_allowed')
    backup = backup.resolve(strict=True)
    metadata_path = metadata_path.resolve(strict=True)
    root = context['root']
    if root is not None and (not backup.is_relative_to(root)
                             or not metadata_path.is_relative_to(root)):
        raise BackupAdapterError('backup_outside_observed_root')
    if not backup.is_file() or not metadata_path.is_file():
        raise BackupAdapterError('backup_file_or_metadata_missing')
    if metadata_path.stat().st_size > 65536:
        raise BackupAdapterError('backup_metadata_too_large')
    try:
        metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
    except (ValueError, UnicodeError):
        raise BackupAdapterError('backup_metadata_invalid_json') from None
    if not isinstance(metadata, dict):
        raise BackupAdapterError('backup_metadata_not_object')
    for field in ('schema', 'remote_path', 'created_at', 'size_bytes', 'sha256'):
        if metadata.get(field) != raw.get(field):
            raise BackupAdapterError('backup_adjacent_metadata_mismatch')
    if _backup_identity(metadata.get('backup_path')) != key:
        raise BackupAdapterError('backup_adjacent_path_mismatch')
    sha = raw.get('sha256')
    size = raw.get('size_bytes')
    if not isinstance(sha, str) or re.fullmatch(r'[a-f0-9]{64}', sha) is None:
        raise BackupAdapterError('backup_digest_invalid')
    if type(size) is not int or size < 0:
        raise BackupAdapterError('backup_size_invalid')
    try:
        when = datetime.fromisoformat(raw['created_at'].replace('Z', '+00:00'))
    except (KeyError, AttributeError, TypeError, ValueError):
        raise BackupAdapterError('backup_created_at_invalid') from None
    if when.tzinfo is None:
        raise BackupAdapterError('backup_created_at_without_timezone')
    if backup.stat().st_size != size:
        raise BackupAdapterError('backup_actual_size_mismatch')
    digest = hashlib.sha256()
    with backup.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != sha:
        raise BackupAdapterError('backup_actual_digest_mismatch')
    return {
        'backup_path': str(backup), 'remote_path': remote_path,
        'schema': _BACKUP_SCHEMA, 'created_at': raw['created_at'],
        'size_bytes': size, 'sha256': sha, 'verified': True,
        'site_domain': context['identity']['site_domain'],
        'site_binding_confirmed': False,
        'site_binding_basis': 'runtime_context_only_not_historical_site_proof',
        '_backup_identity': key, '_context_nonce': context['nonce'],
    }

def normalize_backup_inventory(raw):
    """Map the confirmed SDK list while preserving old identities on failures.

    Only the six approved remote paths are relevant. Invalid records for those
    paths remain in the inventory with verified=False and a fixed error code;
    they can never be selected for restore. Inventory alone is not site proof.
    """
    context = _backup_context()
    if not isinstance(raw, list):
        raise BackupAdapterError('backup_inventory_not_list')
    normalized = []
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            raise BackupAdapterError('backup_inventory_record_not_object')
        if item.get('remote_path') not in _BACKUP_ALLOWED:
            continue
        key = _backup_identity(item.get('backup_path'))
        if key in seen:
            raise BackupAdapterError('backup_inventory_identity_duplicate')
        seen.add(key)
        try:
            record = _verify_local_backup(item)
            # The SDK list calls its own verifier; a negative result must never
            # be silently replaced by our separate successful check.
            if item.get('verified') is not True:
                raise BackupAdapterError('backup_inventory_sdk_not_verified')
        except (BackupAdapterError, OSError) as error:
            record = {
                'backup_path': str(item.get('backup_path')),
                'remote_path': item['remote_path'], 'verified': False,
                '_backup_identity': key, '_context_nonce': context['nonce'],
                'verification_error': str(error) if isinstance(error, BackupAdapterError)
                else 'backup_local_file_unavailable',
            }
        normalized.append(record)
    return normalized

def resolve_write_backup(write_response, before_records, after_records, path):
    """Resolve the exact current receipt, or one new matching baseline backup.

    Explicit receipt takes precedence and needs no after-inventory request.
    It is returned even when its old hash differs from our guard: the caller
    MUST store it in the already-journaled attempt BEFORE reporting that race.
    That verified backup is the only correct rollback target for such a race.

    Fallback is deliberately stricter: one identity absent before, exact path,
    exact immediately-before size and SHA, same current context. No timestamp
    guessing, newest-record shortcut, or historical cross-site inference.
    """
    context = _backup_context()
    path = _backup_remote_path(path)
    expected = context['attempts'].get(path)
    if expected is None:
        raise BackupAdapterError('backup_attempt_not_registered')
    if isinstance(write_response, dict) and write_response.get('backup') is not None:
        receipt = _verify_local_backup(write_response['backup'])
        if receipt['remote_path'] != path:
            raise BackupAdapterError('backup_receipt_target_mismatch')
        receipt['site_binding_confirmed'] = True
        receipt['site_binding_basis'] = 'current_job_explicit_sdk_write_receipt'
        receipt['guard_match'] = (receipt['sha256'] == expected['sha256']
                                   and receipt['size_bytes'] == expected['size_bytes'])
        return receipt
    for records in (before_records, after_records):
        if not isinstance(records, list) or any(
                not isinstance(record, dict)
                or record.get('_context_nonce') != context['nonce']
                for record in records):
            raise BackupAdapterError('backup_inventory_context_mismatch')
    before_ids = {record['_backup_identity'] for record in before_records}
    candidates = [record for record in after_records
                  if record.get('verified') is True
                  and record.get('remote_path') == path
                  and record.get('_backup_identity') not in before_ids
                  and record.get('sha256') == expected['sha256']
                  and record.get('size_bytes') == expected['size_bytes']]
    if len(candidates) != 1:
        raise BackupAdapterError('backup_unique_current_delta_not_found')
    # Recheck bytes + adjacent JSON immediately before returning, because an
    # inventory object is evidence of an observation, not a permanent guarantee.
    result = _verify_local_backup(candidates[0])
    result['site_binding_confirmed'] = True
    result['site_binding_basis'] = 'current_job_unique_inventory_delta_exact_old_hash'
    result['guard_match'] = True
    return result

def backup_record_safe(record):
    required = ('backup_path', 'remote_path', 'site_domain', 'sha256', 'size_bytes', 'verified',
        'schema', 'created_at', 'site_binding_confirmed', 'site_binding_basis')
    if not isinstance(record, dict) or any(k not in record for k in required):
        raise AcceptanceError('verified_backup_descriptor_missing')
    if record['verified'] is not True or record['site_domain'] != 'cc131013.tw1.ru' or record['site_binding_confirmed'] is not True:
        raise AcceptanceError('backup_verification_or_site_mismatch')
    if not re.fullmatch(r'[a-f0-9]{64}', record['sha256']):
        raise AcceptanceError('backup_digest_invalid')
    return {k:record[k] for k in required}
