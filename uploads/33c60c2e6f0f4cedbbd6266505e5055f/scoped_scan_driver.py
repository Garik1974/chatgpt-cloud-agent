"""Fresh inventory of the ONE currently confirmed source root.

Source handles are read-only. Approved sanitation transforms in-memory export
copies; this scan exports metadata only, never project source content. The job
does not publish to Git, alter git configuration, inspect credentials, execute
project code, or walk any external or formerly requested source root.
"""
import collections
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time

ROOT = Path(r'C:\Users\igor_\Desktop\КОД ВС интернет магазин')
PREFIX = 'КОД ВС интернет магазин/'
MEMORY_LIMIT = 16 * 1024 * 1024
PART_LIMIT = 680 * 1024
OUTPUT_LIMIT = 80 * 1024 * 1024
PROFILE_NAMES = {'snap-profile', 'qtip-profile2', 'qtip-profile', 'forms-profile2',
                 'dynuse-profile2', 'dynuse-profile', 'dbg-profile'}
PRIVATE_DIRS = {'.git', '.ssh', '.gnupg', 'browser_profile', 'browser_profiles',
                'chrome_profile', 'chrome_profiles', 'sessions', 'auth_cache'}
PRIVATE_FILES = {'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519', 'credentials',
    'credentials.json', 'secrets.json', 'secrets.yml', 'secrets.yaml', 'token',
    'token.txt', 'token.json', 'github_token.txt', 'hosting_key.txt', 'cookies',
    'cookies.txt', 'cookies.json', 'cookies.sqlite', 'cookies.sqlite3', 'login data',
    'web data', 'key4.db', 'logins.json', '.npmrc', '.pypirc', '.netrc',
    '.git-credentials', '.my.cnf'}
PRIVATE_SUFFIXES = {'.key', '.p12', '.pfx', '.jks', '.keystore', '.ppk'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_sha(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()


def key(path):
    return ntpath.normcase(ntpath.normpath(str(path)))


def reparse(metadata):
    return stat.S_ISLNK(metadata.st_mode) or bool(getattr(metadata, 'st_file_attributes', 0) & 0x400)


def no_reparse(path):
    for parent in (path, *path.parents):
        if reparse(parent.lstat()):
            raise ValueError('reparse_path_not_read')


def reason(path, is_dir):
    relative = path.relative_to(ROOT).as_posix()
    pieces = relative.casefold().split('/')
    name = pieces[-1]
    if name in PRIVATE_DIRS or name in PROFILE_NAMES:
        return 'private_session_profile_or_git_metadata'
    if name == '.env' or name.startswith('.env.') or name.endswith('.env'):
        return 'environment_secrets'
    if len(pieces) > 1 and pieces[-2] == 'config' and name in {'db.php', 'shop.php', 'db.local.php'}:
        return 'protected_configuration'
    if name in PRIVATE_FILES or path.suffix.casefold() in PRIVATE_SUFFIXES:
        if not (is_dir and name == 'cookies' and relative in {'www/shop/docs/cookies', 'tmp/docs_bak_2610_fix/cookies'}):
            return 'credential_or_private_key'
    if pieces[:2] == ['tmp', 'cache']:
        return 'generated_application_cache'
    if not is_dir and pieces[:2] == ['tmp', 'css_work'] and path.suffix.casefold() in {'.txt', '.json', '.log'}:
        return 'generated_css_diagnostic_output'
    if not is_dir and re.fullmatch(r'tmp/proc_[0-9a-f]{12}\.(?:err|out)', relative, re.I):
        return 'temporary_process_stdout_stderr'
    if not is_dir and (re.fullmatch(r'tmp/[^/]+\.log', relative, re.I) or relative.casefold() == 'logs/server.log'):
        return 'runtime_log'
    if not is_dir and relative.casefold() == 'tmp/crawl_2610_fix.txt':
        return 'temporary_crawl_diagnostic'
    if not is_dir and re.fullmatch(r'tmp/ffmpeg_(?:ffmpeg|ffprobe)\.ok', relative, re.I):
        return 'ffmpeg_runtime_probe_marker'
    if name in {'.ds_store', 'thumbs.db', 'desktop.ini'}:
        return 'filesystem_metadata'
    return None


def structural_profile(directory):
    try:
        state = (directory / 'Local State').lstat()
        default = (directory / 'Default').lstat()
        return not reparse(state) and not reparse(default) and stat.S_ISREG(state.st_mode) and stat.S_ISDIR(default.st_mode)
    except FileNotFoundError:
        return False


def load_inputs():
    directory = Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
    values = {}
    for entry in SCOPED_INPUTS:
        name = entry['name']
        if Path(name).name != name or '/' in name or '\\' in name:
            raise ValueError('input_name_invalid')
        path = directory / name
        metadata = path.lstat()
        if reparse(metadata) or not stat.S_ISREG(metadata.st_mode) or metadata.st_size != entry['size_bytes']:
            raise ValueError('input_metadata_invalid')
        raw = path.read_bytes()
        if sha(raw) != entry['sha256']:
            raise ValueError('input_sha256_mismatch')
        values[name] = raw
    plan = json.loads(values['plan.json'])
    if (plan['job_id'] != SCOPED_JOB_ID or os.environ.get('CLOUD_AGENT_JOB_ID') != SCOPED_JOB_ID
            or plan['stream_id'] != 'main' or plan['source_root'] != str(ROOT)
            or plan['repository_prefix'] != PREFIX or plan['schema'] != 'online-store-one-root-fresh-scan-plan/v1'):
        raise ValueError('plan_identity_mismatch')
    modules = {}
    for module_name, filename in [('V3', 'scan_secrets_v3.py'), ('BASE', 'sanitize_export.py'), ('MEDIA', 'sanitize_media_extended.py')]:
        # Execute only the exact, hash-pinned scanner implementations supplied
        # as job inputs. Never import, eval, compile or execute project source.
        namespace = {'__name__': 'scoped_' + module_name.lower()}
        exec(compile(values[filename].decode('utf-8'), filename, 'exec'), namespace)
        modules[module_name] = namespace
    return plan, values, modules


class Reports:
    def __init__(self, directory):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.parts, self.pending, self.lengths, self.bytes = {}, {}, {}, 0
    def add(self, prefix, record):
        raw = json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        if len(raw) > PART_LIMIT - 3:
            raise ValueError('metadata_record_too_large')
        if self.pending.get(prefix) and self.lengths[prefix] + len(raw) + 1 > PART_LIMIT:
            self.flush(prefix)
        self.pending.setdefault(prefix, []).append(raw)
        self.lengths[prefix] = self.lengths.get(prefix, 3) + len(raw) + 1
    def flush(self, prefix):
        records = self.pending.get(prefix, [])
        if not records:
            return
        raw = b'[' + b','.join(records) + b']\n'
        entries = self.parts.setdefault(prefix, [])
        if self.bytes + len(raw) > OUTPUT_LIMIT - 1024 * 1024 or sum(len(v) for v in self.parts.values()) >= 190:
            raise ValueError('output_budget_exceeded')
        name = f'{prefix}_{len(entries)+1:03d}.json'
        with (self.directory / name).open('xb') as handle:
            handle.write(raw)
        entries.append({'name': name, 'size_bytes': len(raw), 'sha256': sha(raw), 'records': len(records)})
        self.bytes += len(raw)
        self.pending[prefix], self.lengths[prefix] = [], 3
    def finish(self):
        for prefix in list(self.pending):
            self.flush(prefix)
        return self.parts


def read_source(path):
    no_reparse(path)
    if key(path.resolve(strict=True)) != key(path) or not key(path).startswith(key(ROOT) + '\\'):
        raise ValueError('source_canonical_scope_changed')
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('source_not_regular')
    digest = hashlib.sha256()
    blob = hashlib.sha1(b'blob ' + str(before.st_size).encode('ascii') + b'\0')
    total, pieces = 0, []
    with path.open('rb') as handle:
        opened = os.fstat(handle.fileno())
        if (opened.st_size, opened.st_mtime_ns, opened.st_ino) != (before.st_size, before.st_mtime_ns, before.st_ino):
            raise ValueError('source_open_race')
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > before.st_size:
                raise ValueError('source_grew_during_read')
            digest.update(chunk)
            blob.update(chunk)
            if before.st_size <= MEMORY_LIMIT:
                pieces.append(chunk)
        closed = os.fstat(handle.fileno())
    after = path.lstat()
    expected = (before.st_size, before.st_mtime_ns, before.st_ino)
    if (total != before.st_size or (closed.st_size, closed.st_mtime_ns, closed.st_ino) != expected
            or (after.st_size, after.st_mtime_ns, after.st_ino) != expected):
        raise ValueError('source_changed_during_read')
    no_reparse(path)
    if key(path.resolve(strict=True)) != key(path):
        raise ValueError('source_path_changed_after_read')
    return before, digest.hexdigest(), blob.hexdigest(), b''.join(pieces) if before.st_size <= MEMORY_LIMIT else None


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def check_allowance(name, raw, findings, allowances):
    held = [f for f in findings if f.get('severity') in {'block', 'review'}]
    record = allowances.get(name)
    if not record or record['source_sha256'] != sha(raw) or record['source_git_blob_sha1'] != git_sha(raw):
        return held, False
    actual = collections.Counter(canonical({k: v for k, v in f.items() if k != 'path'}) for f in held)
    expected = collections.Counter(canonical(f) for f in record['matched_finding_metadata'])
    return ([], True) if actual == expected else (held, False)


def client_telemetry_findings(name, raw, base):
    """Metadata-only catches for telemetry that need not use a third party."""
    if base['_kind'](name, raw) not in {'js', 'mjs', 'cjs', 'jsx', 'ts', 'tsx', 'html', 'htm', 'php', 'phtml'}:
        return []
    decoded = base['_decode'](raw)
    if decoded is None:
        return []
    text = decoded[0] if isinstance(decoded, tuple) else decoded
    masked, unused = base['_mask_code'](text)
    found = []
    for label, pattern in [
        ('telemetry.client_send_beacon', r'\b(?:navigator\s*\.\s*)?sendBeacon\s*\('),
        ('telemetry.client_image_request', r'\bnew\s+Image\s*\([^)]*\)\s*\)?\s*\.\s*src\s*=')]:
        for match in re.finditer(pattern, masked):
            found.append({'path': name, 'rule': label, 'severity': 'review', 'count': 1,
                          'line': text.count('\n', 0, match.start()) + 1, 'url_or_payload_omitted': True})
    request = re.compile(r'''\b(?:fetch|axios\.(?:get|post)|\w+\.open)\s*\(\s*(['"])([^'"\r\n]{1,2048})\1''')
    endpoint = re.compile(r'(?:^|[/_.-])(?:telemetry|analytics|stats?|tracking|track|beacon|collect|pixels?|events?|counter|metrics)(?:[/_.?-]|$)', re.I)
    for match in request.finditer(text):
        if masked[match.start():match.start() + 5].strip() and endpoint.search(match[2]):
            found.append({'path': name, 'rule': 'telemetry.client_collection_endpoint', 'severity': 'review',
                          'count': 1, 'line': text.count('\n', 0, match.start()) + 1, 'url_or_payload_omitted': True})
    return found


def inspect_copy(name, raw, modules, allowances):
    base, v3, media = modules['BASE'], modules['V3'], modules['MEDIA']
    cleaned, changes, old_findings = base['sanitize_bytes'](name, raw)
    original_format = base['_unreviewed_metadata_format'](name, raw)
    if original_format in {'avif', 'svg', 'gif', 'mp4', 'iso_bmff'}:
        candidate, media_changes, media_findings = media['sanitize_media_bytes'](name, raw)
        cleaned, changes = candidate, media_changes
        old_findings = [f for f in old_findings if f['rule'] != 'metadata.format_review'] + media_findings
    v3_findings = v3['scan_secrets_v3'](name, cleaned)
    v3_held, allowed = check_allowance(name, cleaned, v3_findings, allowances)
    held_old = [f for f in old_findings if f.get('severity') in {'block', 'review'}]
    telemetry = client_telemetry_findings(name, cleaned, base)
    findings = old_findings + v3_findings + telemetry
    return cleaned, changes, findings, bool(held_old or v3_held or telemetry), allowed


def transport_preflight():
    # Use only an existing credential helper. No credential discovery or changes.
    result = {'schema': 'online-store-git-readonly-preflight/v1', 'git_present': bool(shutil.which('git')),
              'gh_present': bool(shutil.which('gh')), 'configuration_changed': False,
              'credentials_read_or_exported': False, 'network_operations': 0}
    executable = shutil.which('git')
    if not executable:
        return result
    environment = os.environ.copy()
    environment.update(GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never')
    commands = [('ls_remote', [executable, '-c', 'credential.interactive=false', 'ls-remote',
                              'https://github.com/Garik1974/ONLINE-STORE.git', 'refs/heads/main']),
                ('git_lfs', [executable, 'lfs', 'version'])]
    for label, command in commands:
        try:
            value = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env=environment, timeout=60, check=False)
            entry = {'exit_code': value.returncode, 'stdout_bytes': len(value.stdout), 'stderr_bytes': len(value.stderr)}
            if label == 'ls_remote':
                result['network_operations'] += 1
                match = re.fullmatch(rb'([0-9a-f]{40})\s+refs/heads/main\s*', value.stdout)
                entry['head_sha'] = match[1].decode('ascii') if value.returncode == 0 and match else None
            else:
                match = re.search(rb'git-lfs/(\d+\.\d+(?:\.\d+)?)', value.stdout)
                entry['version'] = match[1].decode('ascii') if value.returncode == 0 and match else None
            result[label] = entry
        except subprocess.TimeoutExpired:
            result[label] = {'timed_out': True, 'timeout_seconds': 60}
        except Exception as exc:
            result[label] = {'error_type': type(exc).__name__}
    return result


def main():
    started = time.monotonic()
    plan, inputs, modules = load_inputs()
    no_reparse(ROOT)
    if not ROOT.is_dir() or key(ROOT.resolve(strict=True)) != key(ROOT):
        raise ValueError('confirmed_source_root_missing_or_changed')
    reports = Reports(Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']))
    transport = transport_preflight() if plan.get('include_transport_preflight', False) else {
        'status': 'separate_readonly_job', 'configuration_changed': False,
        'credentials_read_or_exported': False, 'network_operations': 0}
    with (reports.directory / 'transport_preflight.json').open('xb') as handle:
        handle.write((json.dumps(transport, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({'stage': 'transport_preflight', **transport}), flush=True)
    allowance_data = json.loads(inputs['exact_allowances.json'])
    if allowance_data['scanner_sha256'] != sha(inputs['scan_secrets_v3.py']):
        raise ValueError('allowance_scanner_mismatch')
    allowances = {}
    for row in allowance_data['reviews']:
        for name in row['repository_paths']:
            if not name.startswith(PREFIX) or name in allowances:
                raise ValueError('allowance_scope_or_duplicate')
            allowances[name] = row
    replacements = {r['repository_path']: r for r in plan['pinned_export_replacements']}
    alias_replacements = {(r['source_sha256'], r['source_git_blob_sha1'], r['source_size_bytes']): r
                          for r in plan.get('pinned_alias_replacements', [])}
    baseline = {r['repository_path']: r for r in plan['previous_inventory']}
    counts, rules, seen, errors = collections.Counter(), collections.Counter(), set(), 0
    stack = [ROOT]
    while stack:
        directory = stack.pop()
        try:
            no_reparse(directory)
            if structural_profile(directory):
                reports.add('exclusions', {'source_path': str(directory), 'reason': 'browser_profile_structure'})
                counts['excluded_entries'] += 1
                continue
            with os.scandir(directory) as iterator:
                entries = sorted(iterator, key=lambda e: e.name.casefold())
            counts['directories'] += 1
            if not entries:
                reports.add('empty_directories', {'source_path': str(directory), 'repository_path': PREFIX + directory.relative_to(ROOT).as_posix()})
            for entry in entries:
                path = Path(entry.path)
                name = PREFIX + path.relative_to(ROOT).as_posix()
                try:
                    metadata = entry.stat(follow_symlinks=False)
                    is_dir = stat.S_ISDIR(metadata.st_mode)
                    exclusion = reason(path, is_dir)
                    if reparse(metadata):
                        exclusion = 'reparse_point_not_followed'
                    if exclusion:
                        reports.add('exclusions', {'source_path': str(path), 'repository_path': name, 'reason': exclusion,
                                                   'is_directory': is_dir, 'size_bytes': None if is_dir else metadata.st_size})
                        counts['excluded_entries'] += 1
                        continue
                    if is_dir:
                        stack.append(path)
                        if entry.name.casefold() in {'vendor', 'node_modules'}:
                            counts['dependency_directories_included'] += 1
                        continue
                    if not stat.S_ISREG(metadata.st_mode):
                        reports.add('exclusions', {'source_path': str(path), 'repository_path': name, 'reason': 'nonregular_object'})
                        continue
                    before, source_sha, source_git, raw = read_source(path)
                    seen.add(name)
                    record = {'source_path': str(path), 'repository_path': name, 'source_id': 'confirmed_root_1',
                              'size_bytes': before.st_size, 'mtime_ns': str(before.st_mtime_ns),
                              'sha256': source_sha, 'git_blob_sha1': source_git, 'source_modified': False}
                    previous = baseline.get(name)
                    record['previous_snapshot'] = ('not_compared' if not baseline else 'not_present' if previous is None else
                        'unchanged_hash_and_size' if (previous['size_bytes'], previous['sha256'], previous['git_blob_sha1']) ==
                        (before.st_size, source_sha, source_git) else 'changed')
                    if raw is None:
                        record.update(export_sha256=None, export_git_blob_sha1=None, export_size=None,
                                      export_changed=False, review_required=True, scan_complete=False,
                                      reason='large_file_requires_streamed_format_review')
                        findings, changes = [], []
                    else:
                        pinned = replacements.get(name) or alias_replacements.get((source_sha, source_git, before.st_size))
                        pinned_applied = False
                        candidate = raw
                        if pinned and (source_sha, source_git, before.st_size) == (pinned['source_sha256'], pinned['source_git_blob_sha1'], pinned['source_size_bytes']):
                            candidate = inputs[pinned['input_name']]
                            if (sha(candidate), git_sha(candidate), len(candidate)) != (pinned['export_sha256'], pinned['export_git_blob_sha1'], pinned['export_size_bytes']):
                                raise ValueError('pinned_replacement_hash_mismatch')
                            pinned_applied = True
                        cleaned, changes, findings, held, allowed = inspect_copy(name, candidate, modules, allowances)
                        if pinned_applied:
                            changes.insert(0, {'path': name, 'rule': pinned.get('change_rule', 'security.exact_reviewed_export_replacement'),
                                               'count': 1, 'sha256_before': source_sha, 'sha256_after': sha(candidate),
                                               'bytes_before': before.st_size, 'bytes_after': len(candidate)})
                        record.update(export_sha256=sha(cleaned), export_git_blob_sha1=git_sha(cleaned), export_size=len(cleaned),
                                      export_changed=cleaned != raw, review_required=held, exact_allowance_applied=allowed,
                                      pinned_replacement_applied=pinned_applied, source_bytes_exported=False,
                                      scan_complete=not held)
                        if pinned_applied:
                            counts['pinned_export_replacements'] += 1
                        if allowed:
                            counts['exact_allowances_applied'] += 1
                    for finding in findings:
                        reports.add('scan_findings', finding)
                        rules[finding['rule']] += finding.get('count', 1)
                    for change in changes:
                        reports.add('sanitization_changes', change)
                    reports.add('inventory', record)
                    counts['files'] += 1
                    counts['bytes'] += before.st_size
                    counts['review_required' if record['review_required'] else 'eligible_after_scanned_rules'] += 1
                    counts['changed_export_copies'] += bool(record['export_changed'])
                    if counts['files'] % 500 == 0:
                        print(json.dumps({'stage': 'one_root_scan', 'files': counts['files'], 'errors': errors}), flush=True)
                except Exception as exc:
                    errors += 1
                    reports.add('errors', {'repository_path': name, 'error_type': type(exc).__name__,
                        'error_code': str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_]{1,80}', str(exc)) else 'file_inspection_failed'})
        except Exception as exc:
            errors += 1
            reports.add('errors', {'source_path': str(directory), 'error_type': type(exc).__name__, 'error_code': 'directory_inspection_failed'})
    for name in sorted(set(baseline) - seen):
        reports.add('previous_paths_not_in_fresh_inventory', {'repository_path': name,
            'status': 'not_seen_or_now_excluded', 'searched_elsewhere': False})
    summary = {'schema': 'online-store-one-root-fresh-scan/v1', 'job_id': SCOPED_JOB_ID, 'stream_id': 'main',
        'status': 'completed' if not errors else 'failed', 'source_root': str(ROOT), 'repository_prefix': PREFIX,
        'counts': dict(counts), 'errors': errors, 'parts': reports.finish(), 'rule_counts': dict(rules),
        'source_files_modified': False, 'source_content_exported': False, 'project_code_executed': False,
        'external_directories_walked': False, 'other_source_roots_read': False, 'archives_extracted': False,
        'raw_values_or_credentials_output': False, 'module_sha256': plan['module_sha256'],
        'transport_preflight': transport, 'elapsed_seconds': round(time.monotonic() - started, 3),
        'limitations': ['Scan metadata is not a completed transfer.',
            'Large files, archives and unresolved findings require a separate format-specific review.',
            'Only exact reviewed byte-level allowances are applied.',
            'Sanitized copies exist in memory only; exporter must reproduce and verify these hashes.',
            'No old missing path was searched or substituted.']}
    with (reports.directory / 'scoped_scan_summary.json').open('xb') as handle:
        handle.write((json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({'status': summary['status'], 'counts': dict(counts), 'errors': errors}), flush=True)
    if errors:
        raise RuntimeError('scoped_inventory_failed_see_error_metadata')


if __name__ == '__main__':
    main()
