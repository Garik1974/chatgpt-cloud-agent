"""Fresh exact-path read-only verification of 382 proven assets and admin entry.

The preflight mode exports metadata and literal-free diagnostic contexts only.
The final mode additionally requires a reviewed complete expected export set,
then exports sanitized copies; one held path prevents the entire payload export.
No network, project execution, filesystem walk or original-file write is used.
"""
import collections
import hashlib
import io
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import stat
import time

FIRST_ROOT = r'C:\Users\igor_\Desktop\КОД ВС интернет магазин'
FIRST_PREFIX = 'КОД ВС интернет магазин/'
EXTERNAL_ROOT = r'C:\Users\igor_\Desktop\ЛК ВикСейл — для Виктора (GPT)'
EXTERNAL_PREFIX = 'external_assets/ЛК ВикСейл — для Виктора (GPT)/'
ADMIN_NAME = FIRST_PREFIX + 'www/admin/index.php'
STATIC_EXTENSIONS = {'.css', '.html', '.js', '.png', '.svg', '.webp'}
SOURCE_LIMIT = 24 * 1024 * 1024
FILE_LIMIT = 2 * 1024 * 1024
INPUT_LIMIT = 100 * 1024
PART_LIMIT = 680 * 1024
OUTPUT_LIMIT = 80 * 1024 * 1024


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_sha(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def key(path):
    return ntpath.normcase(ntpath.normpath(str(path)))


def reparse(metadata):
    return stat.S_ISLNK(metadata.st_mode) or bool(getattr(metadata, 'st_file_attributes', 0) & 0x400)


def safe_error(exc):
    message = str(exc)
    code = message if type(exc) is ValueError and re.fullmatch('[a-z_]{1,90}', message) else 'exact_source_read_or_scan_failed'
    return {'error_type': type(exc).__name__, 'error_code': code}


def validate_mapping(row):
    name = row['repository_path']
    pure = PurePosixPath(name)
    if (str(pure) != name or pure.is_absolute()
            or any(part in {'', '.', '..'} or ':' in part or '\\' in part for part in pure.parts)
            or any(ord(char) < 32 or ord(char) == 127 for char in name)):
        raise ValueError('repository_path_invalid')
    if name == ADMIN_NAME:
        root, prefix = FIRST_ROOT, FIRST_PREFIX
    elif name.startswith(EXTERNAL_PREFIX) and pure.suffix.casefold() in STATIC_EXTENSIONS:
        root, prefix = EXTERNAL_ROOT, EXTERNAL_PREFIX
    else:
        raise ValueError('unapproved_source_mapping')
    expected = ntpath.join(root, *PurePosixPath(name[len(prefix):]).parts)
    if row['source_path'] != expected or ntpath.normpath(expected) != expected:
        raise ValueError('source_repository_mapping_mismatch')
    if (row['size_bytes'] < 0 or row['size_bytes'] > FILE_LIMIT
            or re.fullmatch('[0-9]{1,24}', row['mtime_ns']) is None
            or re.fullmatch('[0-9a-f]{64}', row['sha256']) is None
            or re.fullmatch('[0-9a-f]{40}', row['git_blob_sha1']) is None):
        raise ValueError('source_checkpoint_invalid')
    return root, prefix


def read_inputs():
    if os.environ.get('CLOUD_AGENT_JOB_ID') != EXTERNAL_JOB_ID:
        raise ValueError('job_identity_mismatch')
    directory = Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
    values = {}
    for entry in EXTERNAL_INPUTS:
        name = entry['name']
        if Path(name).name != name or '/' in name or '\\' in name or name in values:
            raise ValueError('input_name_invalid')
        path = directory / name
        meta = path.lstat()
        if reparse(meta) or not stat.S_ISREG(meta.st_mode) or meta.st_size != entry['size_bytes'] or meta.st_size > INPUT_LIMIT:
            raise ValueError('input_metadata_mismatch')
        raw = path.read_bytes()
        if sha(raw) != entry['sha256']:
            raise ValueError('input_hash_mismatch')
        values[name] = raw
    plan = json.loads(values['external_plan.json'])
    if (plan['schema'] != 'online-store-external383-plan/v1' or plan['job_id'] != EXTERNAL_JOB_ID
            or plan['stream_id'] != 'main' or plan['queue_repository'] != 'Garik1974/chatgpt-cloud-agent'
            or plan['queue_branch'] != 'main' or plan['target_repository'] != 'Garik1974/ONLINE-STORE'
            or plan['mode'] not in {'preflight_metadata', 'final_export'} or plan['source_files'] != 383):
        raise ValueError('plan_identity_invalid')
    rows = []
    for entry in plan['record_parts']:
        raw = values[entry['name']]
        part = json.loads(raw)
        if len(raw) != entry['size_bytes'] or sha(raw) != entry['sha256'] or len(part) != entry['records']:
            raise ValueError('record_part_mismatch')
        rows.extend(part)
    if (len(rows) != 383 or sha(canonical(rows)) != plan['record_set_sha256']
            or len({row['repository_path'].casefold() for row in rows}) != 383
            or len({key(row['source_path']) for row in rows}) != 383
            or sum(row['repository_path'] == ADMIN_NAME for row in rows) != 1
            or sum(row['repository_path'].startswith(EXTERNAL_PREFIX) for row in rows) != 382
            or sum(row['size_bytes'] for row in rows) != plan['source_bytes']
            or plan['source_bytes'] > SOURCE_LIMIT):
        raise ValueError('record_scope_or_totals_mismatch')
    for row in rows:
        validate_mapping(row)
    modules = {}
    for label, filename in [('BASE', 'sanitize_export.py'), ('V3', 'scan_secrets_v3.py'),
                            ('MEDIA', 'sanitize_media_extended.py'), ('EXTRA', 'additional_telemetry_gate.py'),
                            ('SCOPE', 'scoped_scan_driver.py')]:
        if sha(values[filename]) != plan['module_sha256'][label]:
            raise ValueError('scanner_hash_mismatch')
        namespace = {'__name__': 'external_metadata_' + label.lower()}
        exec(compile(values[filename].decode('utf-8'), filename, 'exec'), namespace)
        modules[label] = namespace
    allowance_data = json.loads(values['exact_allowances.json'])
    if allowance_data['scanner_sha256'] != plan['module_sha256']['V3']:
        raise ValueError('allowance_scanner_mismatch')
    allowances = {}
    names = {row['repository_path'] for row in rows}
    for record in allowance_data['reviews']:
        for name in record['repository_paths']:
            if name not in names or name in allowances:
                raise ValueError('allowance_scope_mismatch')
            allowances[name] = record
    return plan, rows, values, modules, allowances


def read_source(row, modules):
    root_text, unused_prefix = validate_mapping(row)
    path, root = Path(row['source_path']), Path(root_text)
    scope = modules['SCOPE']
    for ancestor in (path, *path.parents):
        if reparse(ancestor.lstat()):
            raise ValueError('source_reparse_not_read')
    if key(path.resolve(strict=True)) != key(path) or not key(path).startswith(key(root) + '\\'):
        raise ValueError('source_canonical_mapping_changed')
    # The tested exclusion rules and browser-profile metadata check are used on
    # this exact file and its ancestors only; never enumerate any directory.
    previous_root = scope['ROOT']
    scope['ROOT'] = root
    try:
        if scope['reason'](path, False) or modules['BASE']['_protected'](row['repository_path']):
            raise ValueError('protected_source_not_read')
        for ancestor in path.parents:
            if key(ancestor) != key(root) and not key(ancestor).startswith(key(root) + '\\'):
                break
            if scope['reason'](ancestor, True) or scope['structural_profile'](ancestor):
                raise ValueError('protected_source_ancestor_not_read')
    finally:
        scope['ROOT'] = previous_root
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_size != row['size_bytes']
            or str(before.st_mtime_ns) != row['mtime_ns']):
        raise ValueError('source_checkpoint_metadata_changed')
    with path.open('rb') as handle:
        opened = os.fstat(handle.fileno())
        if (opened.st_size, opened.st_mtime_ns, opened.st_ino) != (before.st_size, before.st_mtime_ns, before.st_ino):
            raise ValueError('source_open_race')
        raw = handle.read(FILE_LIMIT + 1)
        closed = os.fstat(handle.fileno())
    after = path.lstat()
    fingerprint = (before.st_size, before.st_mtime_ns, before.st_ino)
    if (len(raw) != before.st_size or (closed.st_size, closed.st_mtime_ns, closed.st_ino) != fingerprint
            or (after.st_size, after.st_mtime_ns, after.st_ino) != fingerprint
            or sha(raw) != row['sha256'] or git_sha(raw) != row['git_blob_sha1']):
        raise ValueError('source_checkpoint_content_changed')
    for ancestor in (path, *path.parents):
        if reparse(ancestor.lstat()):
            raise ValueError('source_reparse_changed_after_read')
    if key(path.resolve(strict=True)) != key(path):
        raise ValueError('source_path_changed_after_read')
    return raw


def inspect_copy(row, raw, plan, values, modules, allowances):
    candidate = raw
    replacement = plan['portable_admin_replacement']
    replaced = row['repository_path'] == replacement['repository_path']
    if replaced:
        if (len(raw), sha(raw), git_sha(raw)) != (replacement['source_size_bytes'], replacement['source_sha256'], replacement['source_git_blob_sha1']):
            raise ValueError('portable_admin_source_changed')
        candidate = values[replacement['input_name']]
        if (len(candidate), sha(candidate), git_sha(candidate)) != (replacement['export_size_bytes'], replacement['export_sha256'], replacement['export_git_blob_sha1']):
            raise ValueError('portable_admin_replacement_changed')
    cleaned, changes, findings, held, allowed = modules['SCOPE']['inspect_copy'](row['repository_path'], candidate, modules, allowances)
    extra = modules['EXTRA']['scan_client_telemetry_extra'](row['repository_path'], cleaned, modules['BASE'])
    findings.extend(extra)
    held = held or any(item.get('severity') in {'block', 'review'} for item in extra)
    if replaced:
        changes.insert(0, {'path': row['repository_path'], 'rule': 'portable.reviewed_external_assets_mapping',
                          'count': 1, 'sha256_before': sha(raw), 'sha256_after': sha(candidate),
                          'bytes_before': len(raw), 'bytes_after': len(candidate)})
    return cleaned, changes, findings, held, allowed


def literal_free_context(row, raw, findings, modules, known_lines):
    if not row['repository_path'].endswith('.js'):
        return []
    text = modules['BASE']['_decode'](raw)
    if text is None or len(text) > FILE_LIMIT:
        return []
    tokens, unused_comments, errors = modules['V3']['_lex'](text, js=True)
    if errors:
        return [{'repository_path': row['repository_path'], 'source_sha256': row['sha256'],
                 'context_omitted': True, 'reason': 'lexer_did_not_confirm_complete_tokenization'}]
    lines = sorted(set(known_lines) | {item['line'] for item in findings if item.get('severity') in {'block', 'review'} and isinstance(item.get('line'), int)})
    if len(lines) > 24:
        return [{'repository_path': row['repository_path'], 'source_sha256': row['sha256'],
                 'context_omitted': True, 'reason': 'diagnostic_context_count_limit'}]
    rendered = []
    for token in tokens:
        line = text.count('\n', 0, token.start) + 1
        # The finite lexer can misclassify nested-template/regex bytes without
        # an error. Export only token kinds and positions, never any token value.
        rendered.append((token, line))
    contexts = []
    assignment = modules['BASE']['ASSIGNMENT']
    for line in lines:
        spans = [(token, item_line) for token, item_line in rendered if line - 3 <= item_line <= line + 3]
        safe_tokens = [{'line': item_line, 'kind': token.kind, 'start': token.start, 'end': token.end}
                       for token, item_line in spans[:256]]
        matches = []
        for match in assignment.finditer(text):
            if text.count('\n', 0, match.start()) + 1 != line:
                continue
            value = match['dv'] if match['dv'] is not None else match['sv']
            containing = next((token for token in tokens if token.start <= match.start() < token.end), None)
            matches.append({'field_class': 'credential_name', 'literal_length': len(value),
                'literal_values_omitted': True,
                'enclosing_token_kind': containing.kind if containing else None,
                'inside_template_string': bool(containing and containing.kind == 'string' and containing.value.startswith('`')),
                'letters_cyrillic_and_whitespace_only': bool(re.fullmatch(r'[\u0400-\u04ff\s]+', value)),
                'ascii_identifier_shape': bool(re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$]*', value)),
                'contains_html_tag_syntax': bool(re.search(r'</?[A-Za-z][^>]{0,256}>', value)),
                'known_placeholder': bool(modules['BASE']['PLACEHOLDER'].fullmatch(value.strip()))})
        contexts.append({'repository_path': row['repository_path'], 'source_sha256': row['sha256'],
            'line': line, 'tokens': safe_tokens, 'token_context_truncated': len(spans) > 256,
            'candidate_metadata': matches, 'all_literals_comments_and_numeric_values_omitted': True})
    return contexts


def parts(prefix, records):
    files, metadata, pending, count = {}, [], [], 3
    def flush():
        nonlocal pending, count
        if not pending:
            return
        name = f'{prefix}_{len(metadata)+1:03d}.json'
        raw = b'[' + b','.join(pending) + b']\n'
        files[name] = raw
        metadata.append({'name': name, 'size_bytes': len(raw), 'sha256': sha(raw), 'records': len(pending)})
        pending, count = [], 3
    for row in records:
        raw = canonical(row)
        if len(raw) + 3 > PART_LIMIT:
            raise ValueError('output_record_exceeds_limit')
        if pending and count + len(raw) + 1 > PART_LIMIT:
            flush()
        pending.append(raw)
        count += len(raw) + 1
    flush()
    return files, metadata


def write_outputs(files, summary):
    all_files = {**files, 'external383_summary.json': (json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode('utf-8')}
    if len(all_files) >= 190 or sum(map(len, all_files.values())) > OUTPUT_LIMIT or any(len(raw) > PART_LIMIT for raw in all_files.values()):
        raise ValueError('output_budget_exceeded_before_write')
    directory = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    directory.mkdir(parents=True, exist_ok=True)
    if any((directory / name).exists() for name in all_files):
        raise ValueError('output_path_already_exists')
    for name, raw in all_files.items():
        with (directory / name).open('xb') as handle:
            handle.write(raw)
        if (directory / name).read_bytes() != raw:
            raise ValueError('output_readback_mismatch')


def main():
    started = time.monotonic()
    plan, rows, values, modules, allowances = read_inputs()
    manifest, changes, findings, contexts, errors, blobs = [], [], [], [], [], {}
    for row in rows:
        try:
            raw = read_source(row, modules)
            cleaned, item_changes, item_findings, held, allowed = inspect_copy(row, raw, plan, values, modules, allowances)
            record = {'source_path': row['source_path'], 'repository_path': row['repository_path'],
                'source_size_bytes': len(raw), 'source_sha256': sha(raw), 'source_git_blob_sha1': git_sha(raw),
                'source_mtime_ns': row['mtime_ns'], 'export_size_bytes': len(cleaned), 'export_sha256': sha(cleaned),
                'export_git_blob_sha1': git_sha(cleaned), 'source_modified': False, 'source_checkpoint_matched': True,
                'review_required': bool(held), 'exact_v3_allowance_applied': bool(allowed),
                'changed_export_copy': cleaned != raw,
                'held_rules': sorted({item['rule'] for item in item_findings if item.get('severity') in {'block', 'review'}})}
            manifest.append(record)
            changes.extend(item_changes)
            findings.extend(item_findings)
            if held:
                contexts.extend(literal_free_context(row, cleaned, item_findings, modules,
                                                     plan['known_candidate_lines'].get(row['repository_path'], [])))
            if plan['mode'] == 'final_export':
                expected = row.get('reviewed_export')
                if held or not expected or (len(cleaned), sha(cleaned), git_sha(cleaned)) != (expected['size_bytes'], expected['sha256'], expected['git_blob_sha1']):
                    errors.append({'repository_path': row['repository_path'], 'error_code': 'final_export_not_reviewed_or_changed'})
                else:
                    blob = git_sha(cleaned)
                    if blob in blobs and blobs[blob] != cleaned:
                        raise ValueError('export_blob_collision')
                    blobs[blob] = cleaned
        except Exception as exc:
            errors.append({'repository_path': row['repository_path'], **safe_error(exc)})
    files, groups = {}, {}
    for label, records in [('external383_manifest', manifest), ('external383_findings', findings),
                           ('external383_changes', changes), ('external383_context', contexts), ('external383_errors', errors)]:
        output, metadata = parts(label, records)
        files.update(output)
        groups[label + '_parts'] = metadata
    summary = {'schema': 'online-store-external383-readiness/v1', 'job_id': EXTERNAL_JOB_ID,
        'status': 'failed' if errors else 'completed', 'mode': plan['mode'], 'planned_files': 383,
        'verified_files': len(manifest), 'review_required_files': sum(item['review_required'] for item in manifest),
        'ready_files': sum(not item['review_required'] for item in manifest), 'errors': len(errors),
        'record_set_sha256': plan['record_set_sha256'], 'module_sha256': plan['module_sha256'],
        'source_files_modified': False, 'network_requests': 0, 'recursive_directory_walks': 0,
        'project_code_executed': False, 'content_payloads_written': False,
        'literal_values_omitted_from_context': True, **groups,
        'elapsed_seconds': round(time.monotonic() - started, 3)}
    # Final payload assembly is deliberately unavailable until the parent has
    # inspected this preflight and supplied a complete reviewed export plan.
    if plan['mode'] == 'final_export' and not errors:
        raise ValueError('final_payload_assembly_requires_reviewed_build')
    write_outputs(files, summary)
    print(json.dumps({key: value for key, value in summary.items() if not key.endswith('_parts')}, ensure_ascii=False), flush=True)
    if errors:
        raise RuntimeError('exact_source_preflight_failed_see_metadata')


if __name__ == '__main__':
    main()
