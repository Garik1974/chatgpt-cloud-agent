import hashlib
import stat
from pathlib import Path

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git_sha(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()

def check_source_path(row, scope):
    path = Path(row['source_path'])
    root = scope['ROOT']
    scope['no_reparse'](path)
    if scope['reason'](path, False):
        raise ValueError('source_became_excluded')
    for parent in path.parents:
        if parent == root:
            if scope['structural_profile'](parent):
                raise ValueError('source_root_became_browser_profile')
            break
        if not scope['key'](parent).startswith(scope['key'](root) + '\\'):
            raise ValueError('source_ancestor_outside_root')
        if scope['reason'](parent, True) or scope['structural_profile'](parent):
            raise ValueError('source_ancestor_became_excluded')
    metadata = path.lstat()
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_size != row['size_bytes']
            or str(metadata.st_mtime_ns) != row['mtime_ns']):
        raise ValueError('source_checkpoint_metadata_changed')
    return path

def verified_copy(row, values, scope, modules, extra, scope_plan, allowances):
    path = check_source_path(row, scope)
    metadata, source_sha, source_git, raw = scope['read_source'](path)
    if raw is None:
        raise ValueError('source_exceeds_memory_review_limit')
    if (metadata.st_size, str(metadata.st_mtime_ns), source_sha, source_git) != (
            row['size_bytes'], row['mtime_ns'], row['sha256'], row['git_blob_sha1']):
        raise ValueError('source_checkpoint_content_changed')
    pinned = next((record for record in scope_plan['pinned_export_replacements'] if record['repository_path'] == row['repository_path']), None)
    if pinned is None:
        pinned = next((record for record in scope_plan.get('pinned_alias_replacements', [])
                       if (record['source_sha256'], record['source_git_blob_sha1'], record['source_size_bytes']) ==
                       (source_sha, source_git, len(raw))), None)
    candidate = raw
    pinned_applied = False
    if pinned and (source_sha, source_git, len(raw)) == (pinned['source_sha256'], pinned['source_git_blob_sha1'], pinned['source_size_bytes']):
        candidate = values[pinned['input_name']]
        if (sha(candidate), git_sha(candidate), len(candidate)) != (pinned['export_sha256'], pinned['export_git_blob_sha1'], pinned['export_size_bytes']):
            raise ValueError('pinned_replacement_content_mismatch')
        pinned_applied = True
    cleaned, changes, findings, held, allowed = scope['inspect_copy'](row['repository_path'], candidate, modules, allowances)
    supplemental = extra['scan_client_telemetry_extra'](row['repository_path'], cleaned, modules['BASE'])
    findings.extend(supplemental)
    if held or any(finding.get('severity') in {'block', 'review'} for finding in supplemental):
        return None, changes, findings, {'repository_path': row['repository_path'], 'error_type': 'ReviewRequired',
            'error_code': 'unresolved_findings_during_export',
            'rules': sorted({f['rule'] for f in findings if f.get('severity') in {'block', 'review'}})}
    if (len(cleaned), sha(cleaned), git_sha(cleaned)) != (row['export_size'], row['export_sha256'], row['export_git_blob_sha1']):
        raise ValueError('cleaned_bytes_differ_from_reviewed_scan')
    if pinned_applied:
        changes.insert(0, {'path': row['repository_path'], 'rule': pinned.get('change_rule', 'security.exact_reviewed_export_replacement'),
                          'count': 1, 'sha256_before': source_sha, 'sha256_after': sha(candidate),
                          'bytes_before': len(raw), 'bytes_after': len(candidate)})
    return cleaned, changes, findings, None
