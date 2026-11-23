"""Exact source overlay for the specifically authorized COPY-VikSale task.

No operation runs at import.  prepare() makes only isolated local Git objects.
apply() requires the reviewed state checksum and expected remote head/commit.
Git's installed credential manager handles authentication; Python never asks
for, reads, copies, exports, or logs credential values.  No checkout, source
write, project execution, force push, filters, LFS conversion, or deletion.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import unicodedata
from pathlib import Path, PurePosixPath

TARGET = 'Garik1974/COPY-VikSale'
URL = 'https://github.com/' + TARGET + '.git'
BRANCH = 'main'
ROOT = Path('C:/Users/igor_/Desktop/ЛК ВикСейл — для Виктора (GPT)')
PREFIX = 'copy_viksale_exact_'
MAX_GIT_FILE = 100 * 1024 * 1024
HEX40 = re.compile(r'^[0-9a-f]{40}$')
HEX64 = re.compile(r'^[0-9a-f]{64}$')


class SyncFailure(Exception):
    def __init__(self, code, report=None):
        super().__init__(code)
        self.code = code
        self.report = report or {}


def require(condition, code):
    if not condition:
        raise SyncFailure(code)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def valid_path(value):
    require(isinstance(value, str) and value and '\\' not in value and '\x00' not in value, 'invalid_relative_path')
    parts = value.split('/')
    require(not value.startswith('/') and all(x not in ('', '.', '..') for x in parts), 'invalid_relative_path')
    require(all(':' not in x and x.casefold() != '.git' for x in parts), 'unsafe_relative_path')
    return value


def clean_environment():
    env = os.environ.copy()
    for key in tuple(env):
        if key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                   'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES',
                   'GIT_NAMESPACE', 'GIT_PREFIX', 'GIT_SHALLOW_FILE', 'GIT_REPLACE_REF_BASE',
                   'GIT_CONFIG_COUNT', 'GIT_CONFIG_PARAMETERS', 'GIT_SSH', 'GIT_SSH_COMMAND',
                   'GIT_ASKPASS', 'SSH_ASKPASS', 'GIT_SSL_NO_VERIFY') or key.startswith(('GIT_CONFIG_KEY_', 'GIT_CONFIG_VALUE_')):
            env.pop(key, None)
        elif key.startswith(('GIT_TRACE', 'GCM_TRACE')):
            env[key] = '0'
    env.update(GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='0', GCM_GUI_PROMPT='0',
               GCM_GITHUB_AUTHMODES='browser', GCM_PROVIDER='github',
               GIT_TRACE='0', GIT_TRACE_CURL='0', GIT_CURL_VERBOSE='0', GIT_TRACE_PACKET='0',
               GIT_TRACE2='0', GIT_TRACE2_EVENT='0', GIT_TRACE2_PERF='0', GCM_TRACE='0',
               GCM_TRACE_SECRETS='0', GCM_TRACE_MSAUTH='0', GCM_DEBUG='0',
               GIT_NO_REPLACE_OBJECTS='1', GIT_NO_LAZY_FETCH='1', GIT_PAGER='', PAGER='',
               LANG='C', LC_ALL='C', GIT_AUTHOR_NAME='COPY-VikSale file synchronization',
               GIT_AUTHOR_EMAIL='file-sync@users.noreply.github.com',
               GIT_COMMITTER_NAME='COPY-VikSale file synchronization',
               GIT_COMMITTER_EMAIL='file-sync@users.noreply.github.com')
    return env


def diagnostic(data):
    text = data.lower()
    patterns = {'authentication_failed': (b'authentication failed', b'could not read username'),
                'access_denied': (b'403', b'permission denied', b'access denied'),
                'secret_protection': (b'push protection', b'secret scanning'),
                'non_fast_forward': (b'non-fast-forward', b'fetch first'),
                'file_size_rejected': (b'exceeds github', b'large files detected'),
                'timeout': (b'timed out', b'timeout')}
    return [k for k, tokens in patterns.items() if any(t in text for t in tokens)]


def runtime_guard():
    require(os.name == 'nt', 'windows_runtime_required')
    require(os.environ.get('CLOUD_AGENT_STREAM_ID') == 'main', 'wrong_stream')
    require(os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent', 'wrong_queue')
    require(os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'wrong_queue_branch')


class Git:
    def __init__(self, work, report, repo_name='repo.git'):
        self.work = Path(work)
        self.repo = self.work / repo_name
        self.report = report
        self.git = shutil.which('git')
        require(self.git is not None, 'git_unavailable')
        self.env = clean_environment()
        self.common = [self.git, '--no-pager', '-c', 'core.hooksPath=' + str(self.work / 'empty-hooks'),
            '-c', 'core.fsmonitor=false', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false',
            '-c', 'core.autocrlf=false', '-c', 'core.askPass=', '-c', 'credential.helper=',
            '-c', 'credential.helper=manager', '-c', 'credential.interactive=never',
            '-c', 'commit.gpgSign=false', '-c', 'http.sslVerify=true',
            '-c', 'http.followRedirects=false', '-c', 'protocol.allow=never',
            '-c', 'protocol.https.allow=always', '-c', 'fetch.recurseSubmodules=false',
            '-c', 'push.recurseSubmodules=no', '-c', 'protocol.version=2',
            '-c', 'pack.window=0', '-c', 'pack.threads=2', '-c', 'core.quotePath=false']

    def command(self, args, bare=True):
        return self.common + (['--git-dir=' + str(self.repo)] if bare else []) + args

    def terminate(self, proc):
        if proc.poll() is not None:
            return
        if os.name == 'nt':
            taskkill = Path(os.environ['SystemRoot']) / 'System32' / 'taskkill.exe'
            subprocess.run([str(taskkill), '/PID', str(proc.pid), '/T', '/F'],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20, check=False)
        else:
            proc.kill()

    def run(self, label, args, data=None, timeout=600, bare=True):
        p = subprocess.Popen(self.command(args, bare), cwd=self.work, env=self.env,
                             stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            out, err = p.communicate(data, timeout=timeout)
        except subprocess.TimeoutExpired:
            self.terminate(p)
            p.communicate(timeout=20)
            raise SyncFailure('git_' + label + '_timeout') from None
        entry = {'operation': label, 'exit_code': p.returncode, 'stdout_bytes': len(out),
                 'stderr_bytes': len(err), 'diagnostic_classes': diagnostic(err[:262144])}
        self.report['operations'].append(entry)
        require(p.returncode == 0, 'git_' + label + '_failed')
        return out

    def init(self):
        self.run('init', ['init', '--bare', '--template=' + str(self.work / 'empty-template'), str(self.repo)], bare=False)
        self.run('remote_add', ['remote', 'add', 'origin', URL])
        self.guard_urls()

    def guard_urls(self):
        for flag in ([], ['--push']):
            urls = self.run('remote_url_guard', ['remote', 'get-url', '--all'] + flag + ['origin']).splitlines()
            require(urls == [URL.encode()], 'remote_url_rewrite_rejected')

    def head(self):
        self.guard_urls()
        data = self.run('remote_read', ['ls-remote', '--refs', 'origin', 'refs/heads/main'])
        match = re.fullmatch(rb'([0-9a-f]{40})\trefs/heads/main\r?\n?', data)
        require(match is not None, 'unexpected_remote_head_reply')
        return match.group(1).decode()

    def fetch(self, partial):
        self.guard_urls()
        args = ['fetch', '--depth=1', '--no-tags', '--no-recurse-submodules']
        if partial:
            args += ['--filter=blob:none']
        args += ['origin', 'refs/heads/main:refs/remotes/origin/main']
        self.run('fetch_partial' if partial else 'fetch_full', args, timeout=1800)
        return self.run('fetched_head', ['rev-parse', 'refs/remotes/origin/main']).decode().strip()


def tree(git, ref):
    result = {}
    for record in git.run('tree_read', ['ls-tree', '-r', '-z', '--full-tree', ref]).split(b'\0'):
        if not record:
            continue
        meta, name = record.split(b'\t', 1)
        mode, kind, sha = meta.decode('ascii').split(' ')
        path = name.decode('utf-8')
        valid_path(path)
        require(path not in result and HEX40.fullmatch(sha), 'invalid_tree')
        result[path] = {'mode': mode, 'type': kind, 'sha': sha}
    return result


def inventory(scan):
    require(scan.get('success') is True and scan.get('stable') is True, 'source_scan_not_complete_and_safe')
    require(Path(scan['root']).resolve() == ROOT.resolve(), 'wrong_source_root')
    records = {}
    for f in scan['files']:
        path = valid_path(f['path'])
        require(path not in records, 'duplicate_source_path')
        require(f.get('allowed_for_sync') is True, 'source_file_not_allowed')
        require(f.get('stable_during_read') is True and f.get('stable_at_end') is True, 'unstable_source_file')
        require(isinstance(f['size_bytes'], int) and 0 <= f['size_bytes'] < MAX_GIT_FILE, 'git_file_size_limit')
        require(HEX64.fullmatch(f['sha256']) and HEX40.fullmatch(f['git_blob_sha1']), 'invalid_source_hash')
        records[path] = {k: f[k] for k in ('path', 'size_bytes', 'sha256', 'git_blob_sha1')}
    require(records, 'source_empty')
    by_oid = {}
    for f in records.values():
        identity = (f['size_bytes'], f['sha256'])
        old = by_oid.setdefault(f['git_blob_sha1'], identity)
        require(old == identity, 'source_oid_collision')
    return records


def record_hash(records):
    return digest(encoded([records[p] for p in sorted(records)]))


def path_guard(path):
    require(ROOT.is_dir(), 'source_root_missing')
    cur = ROOT
    for part in (None,) + tuple(PurePosixPath(path).parts):
        if part is not None:
            cur = cur / part
        st = cur.lstat()
        require(not stat.S_ISLNK(st.st_mode) and not (getattr(st, 'st_file_attributes', 0) & 0x400), 'reparse_path_rejected')
    require(cur.resolve().is_relative_to(ROOT.resolve()), 'source_path_escape')
    require(stat.S_ISREG(st.st_mode), 'source_not_regular_file')
    return cur, st


def stable_read_metadata(path_before, path_after, handle_before, handle_after, windows=None):
    """Compare ctime within one API; Windows 3.13 differs across stat/fstat.

    The observed Windows runtime reports birth time as Path.lstat().st_ctime_ns,
    whereas os.fstat().st_ctime_ns is the actual change time.  Birth time itself,
    identity, size, mtime, mode and attributes agree.  Keep both APIs' ctime
    stability checks without requiring these different meanings to be equal.
    """
    if windows is None:
        windows = os.name == 'nt'
    fields = ('st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_dev', 'st_ino',
              'st_mode', 'st_file_attributes', 'st_birthtime_ns')
    def same(a, b, keys):
        return all(getattr(a, k, None) == getattr(b, k, None) for k in keys)
    cross_fields = tuple(k for k in fields if not (windows and k == 'st_ctime_ns'))
    return (same(path_before, path_after, fields)
            and same(handle_before, handle_after, fields)
            and same(path_before, handle_before, cross_fields)
            and same(path_after, handle_after, cross_fields))


def read_verified(record):
    path, before = path_guard(record['path'])
    require(before.st_size == record['size_bytes'], 'source_size_changed')
    with path.open('rb') as handle:
        opened = os.fstat(handle.fileno())
        require((opened.st_dev, opened.st_ino) == (before.st_dev, before.st_ino), 'source_identity_changed')
        raw = handle.read(MAX_GIT_FILE + 1)
        after_fd = os.fstat(handle.fileno())
    _, after = path_guard(record['path'])
    require(stable_read_metadata(before, after, opened, after_fd), 'source_changed_during_read')
    require(len(raw) == record['size_bytes'] and digest(raw) == record['sha256'], 'source_sha256_changed')
    oid = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
    require(oid == record['git_blob_sha1'], 'source_git_hash_changed')
    return raw


def import_blobs(git, records):
    """One native process; raw blob stream has no filenames, commits or refs."""
    unique = {}
    for record in records:
        unique.setdefault(record['git_blob_sha1'], record)
    if not unique:
        return 0
    marks = git.work / 'import.marks'
    require(not marks.exists(), 'marks_already_exists')
    err_parts = []
    err_count = [0]
    proc = subprocess.Popen(git.command(['fast-import', '--quiet', '--done', '--export-marks=' + str(marks)]),
                            cwd=git.work, env=git.env, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    def drain():
        for block in iter(lambda: proc.stderr.read(8192), b''):
            err_count[0] += len(block)
            if sum(map(len, err_parts)) < 262144:
                err_parts.append(block)
    thread = threading.Thread(target=drain, daemon=True)
    thread.start()
    timer = threading.Timer(1800, lambda: git.terminate(proc))
    timer.start()
    expected = {}
    try:
        for mark, (oid, record) in enumerate(unique.items(), 1):
            raw = read_verified(record)
            proc.stdin.write(('blob\nmark :' + str(mark) + '\ndata ' + str(len(raw)) + '\n').encode())
            proc.stdin.write(raw)
            proc.stdin.write(b'\n')
            expected[str(mark)] = oid
        proc.stdin.write(b'done\n')
        proc.stdin.close()
        code = proc.wait(timeout=1800)
        thread.join(timeout=10)
        git.report['operations'].append({'operation': 'import_raw_blobs', 'exit_code': code,
            'unique_blobs': len(unique), 'stderr_bytes': err_count[0],
            'diagnostic_classes': diagnostic(b''.join(err_parts))})
        require(code == 0, 'git_blob_import_failed')
    except BaseException:
        git.terminate(proc)
        raise
    finally:
        timer.cancel()
    actual = {}
    for line in marks.read_text(encoding='ascii').splitlines():
        mark, oid = line.split(' ')
        actual[mark.removeprefix(':')] = oid
    require(actual == expected, 'imported_blob_oid_mismatch')
    return len(unique)


def collision_guard(base, source):
    paths = set(base) | set(source)
    normalized = {}
    names = set(paths)
    for path in paths:
        for parent in PurePosixPath(path).parents:
            if str(parent) != '.':
                require(str(parent) not in paths, 'file_directory_collision')
                names.add(str(parent))
    for path in names:
        key = unicodedata.normalize('NFC', path).casefold()
        require(key not in normalized or normalized[key] == path, 'case_or_unicode_path_collision')
        normalized[key] = path
    for path in set(source) & set(base):
        require(base[path]['type'] == 'blob' and base[path]['mode'] in ('100644', '100755'), 'nonregular_repository_path_collision')


def new_report(stage):
    return {'schema': 'copy-viksale-exact-sync/v1', 'stage': stage, 'status': 'started',
            'repository': TARGET, 'branch': BRANCH, 'source_root': str(ROOT),
            'source_files_modified': False, 'project_code_executed': False, 'checkout_used': False,
            'force_push_used': False, 'credential_values_read_by_python': False,
            'persistent_git_configuration_modified': False, 'operations': []}


def prepare(scan, expected_head):
    """Create a reviewed local candidate; never writes a remote branch."""
    report = new_report('prepare')
    try:
        runtime_guard()
        require(HEX40.fullmatch(expected_head), 'invalid_expected_head')
        records = inventory(scan)
        work = Path(tempfile.mkdtemp(prefix=PREFIX))
        (work / 'empty-hooks').mkdir()
        (work / 'empty-template').mkdir()
        git = Git(work, report)
        git.init()
        require(git.head() == expected_head, 'remote_head_changed')
        require(git.fetch(partial=True) == expected_head, 'fetched_head_changed')
        base = tree(git, expected_head)
        collision_guard(base, records)
        # Git's index cannot retain manually constructed empty Git trees.
        all_trees = git.run('empty_tree_guard', ['ls-tree', '-r', '-t', '-z', expected_head])
        for entry in all_trees.split(b'\0'):
            if not entry:
                continue
            meta, path = entry.split(b'\t', 1)
            if b' tree ' in meta:
                prefix = path.decode('utf-8') + '/'
                require(any(x.startswith(prefix) for x in base), 'repository_empty_tree_requires_manual_preservation')
        desired = dict(base)
        added, replaced, unchanged, pending = [], [], [], []
        for path, f in records.items():
            old = base.get(path)
            if old and old['sha'] == f['git_blob_sha1']:
                unchanged.append(path)
            else:
                (replaced if old else added).append(path)
                pending.append(f)
            desired[path] = {'mode': old['mode'] if old else '100644', 'type': 'blob', 'sha': f['git_blob_sha1']}
        import_blobs(git, pending)
        git.run('load_base_index', ['read-tree', expected_head])
        data = b''.join((desired[f['path']]['mode'] + ' ' + f['git_blob_sha1'] + '\t').encode('ascii') + f['path'].encode('utf-8') + b'\0' for f in pending)
        if data:
            git.run('overlay_index', ['update-index', '-z', '--index-info'], data=data)
        tree_sha = git.run('write_tree', ['write-tree', '--missing-ok']).decode().strip()
        require(tree(git, tree_sha) == desired, 'prepared_tree_differs_from_exact_overlay')
        commit = expected_head
        if pending:
            message = ('Sync original Desktop files exactly\n\nSource: ЛК ВикСейл — для Виктора (GPT)\n'
                       'Preserve original paths and bytes; retain repository-only files.\n')
            commit = git.run('create_local_commit', ['commit-tree', tree_sha, '-p', expected_head], data=message.encode('utf-8')).decode().strip()
            require(HEX40.fullmatch(commit), 'invalid_prepared_commit')
        require(git.head() == expected_head, 'remote_head_changed_after_prepare')
        state = {'schema': 'copy-viksale-prepared/v1', 'repository': TARGET, 'branch': BRANCH,
                 'source_root': str(ROOT), 'expected_head': expected_head, 'prepared_commit': commit,
                 'prepared_tree': tree_sha, 'files': records, 'source_record_sha256': record_hash(records),
                 'base_entries': base, 'desired_entries': desired, 'added': sorted(added),
                 'replaced': sorted(replaced), 'unchanged': sorted(unchanged),
                 'empty_source_directories': scan.get('empty_directories', [])}
        raw_state = encoded(state)
        state_path = work / 'prepared.json'
        with state_path.open('xb') as handle:
            handle.write(raw_state)
        report.update(status='prepared', state_path=str(state_path), state_sha256=digest(raw_state),
                      expected_head=expected_head, prepared_commit=commit, prepared_tree=tree_sha,
                      source_record_sha256=state['source_record_sha256'],
                      checked_files=len(records), added_files=len(added), replaced_files=len(replaced),
                      unchanged_files=len(unchanged), uploaded_files=0,
                      repository_only_files=len(set(base) - set(records)),
                      final_repository_files=len(desired), added_paths=sorted(added), replaced_paths=sorted(replaced),
                      empty_source_directories=state['empty_source_directories'], remote_modified=False)
        return report
    except SyncFailure as exc:
        report.update(status='failed', error_code=exc.code)
        raise SyncFailure(exc.code, report) from None


def verify_blob_sha256(git, records):
    unique = {}
    for f in records.values():
        old = unique.setdefault(f['git_blob_sha1'], f)
        require(old['sha256'] == f['sha256'] and old['size_bytes'] == f['size_bytes'], 'source_oid_collision')
    proc = subprocess.Popen(git.command(['cat-file', '--batch']), cwd=git.work, env=git.env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    timer = threading.Timer(1800, lambda: git.terminate(proc))
    timer.start()
    try:
        for oid, f in unique.items():
            proc.stdin.write((oid + '\n').encode('ascii'))
            proc.stdin.flush()
            header = proc.stdout.readline(200)
            require(header == (oid + ' blob ' + str(f['size_bytes']) + '\n').encode(), 'remote_blob_header_mismatch')
            remain, sha = f['size_bytes'], hashlib.sha256()
            while remain:
                block = proc.stdout.read(min(1024 * 1024, remain))
                require(bool(block), 'remote_blob_truncated')
                sha.update(block)
                remain -= len(block)
            require(proc.stdout.read(1) == b'\n' and sha.hexdigest() == f['sha256'], 'remote_blob_sha256_mismatch')
        proc.stdin.close()
        require(proc.wait(timeout=30) == 0, 'remote_blob_readback_failed')
    except BaseException:
        git.terminate(proc)
        raise
    finally:
        timer.cancel()
    git.report['operations'].append({'operation': 'remote_blob_sha256_readback', 'unique_blobs': len(unique),
                                    'verified_source_paths': len(records), 'status': 'all_match'})


def apply(state_path, state_sha256, expected_head, prepared_commit, fresh_scan):
    """Push the pinned candidate once and read back all source bytes from GitHub."""
    report = new_report('apply')
    try:
        runtime_guard()
        require(HEX64.fullmatch(state_sha256) and HEX40.fullmatch(expected_head) and HEX40.fullmatch(prepared_commit), 'invalid_apply_pins')
        path = Path(state_path)
        work = path.parent
        require(path.name == 'prepared.json' and work.name.startswith(PREFIX), 'invalid_state_path')
        require(work.resolve().parent == Path(tempfile.gettempdir()).resolve(), 'state_outside_task_temp')
        require(not work.is_symlink() and not (getattr(work.lstat(), 'st_file_attributes', 0) & 0x400), 'state_directory_reparse')
        state_stat = path.lstat()
        require(stat.S_ISREG(state_stat.st_mode) and not (getattr(state_stat, 'st_file_attributes', 0) & 0x400), 'state_file_not_regular')
        with path.open('rb') as handle:
            opened = os.fstat(handle.fileno())
            require((opened.st_dev, opened.st_ino) == (state_stat.st_dev, state_stat.st_ino), 'state_file_identity_changed')
            raw = handle.read(50 * 1024 * 1024 + 1)
        require(len(raw) <= 50 * 1024 * 1024, 'state_file_unexpected_size')
        require(digest(raw) == state_sha256, 'prepared_state_hash_mismatch')
        state = json.loads(raw)
        require(state['schema'] == 'copy-viksale-prepared/v1' and state['repository'] == TARGET and state['branch'] == BRANCH, 'prepared_state_identity_mismatch')
        require(state['expected_head'] == expected_head and state['prepared_commit'] == prepared_commit, 'prepared_state_pin_mismatch')
        records = inventory(fresh_scan)
        require(record_hash(records) == state['source_record_sha256'] and records == state['files'], 'source_changed_after_prepare')
        git = Git(work, report)
        desired = state['desired_entries']
        require(tree(git, prepared_commit) == desired, 'prepared_commit_tree_changed')
        if prepared_commit != expected_head:
            parent = git.run('prepared_parent', ['rev-parse', prepared_commit + '^']).decode().strip()
            require(parent == expected_head, 'prepared_commit_parent_mismatch')
        remote_head = git.head()
        report.update(expected_head=expected_head, prepared_commit=prepared_commit,
                      source_record_sha256=state['source_record_sha256'], push_attempted=False,
                      checked_files=len(records), added_files=len(state['added']), replaced_files=len(state['replaced']),
                      unchanged_files=len(state['unchanged']), repository_only_files=len(set(state['base_entries']) - set(records)))
        require(remote_head in (expected_head, prepared_commit), 'remote_head_changed_before_push')
        if remote_head == expected_head and prepared_commit != expected_head:
            git.guard_urls()
            report['push_attempted'] = True
            try:
                git.run('push', ['push', '--porcelain', '--no-verify', '--no-thin', '--recurse-submodules=no',
                                 'origin', prepared_commit + ':refs/heads/main'], timeout=1800)
            except SyncFailure:
                # Network errors can occur after GitHub accepted the atomic ref update.
                require(git.head() == prepared_commit, 'push_unconfirmed')
        require(git.head() == prepared_commit, 'remote_head_mismatch_after_push')
        report['remote_commit_confirmed'] = prepared_commit
        # A distinct, empty repository prevents local source objects from being
        # mistaken for server readback.  This fetch uses no filter or alternates.
        verify_name = Path(tempfile.mkdtemp(prefix='verify-', dir=work)).name
        verifier = Git(work, report, verify_name)
        verifier.init()
        require(verifier.fetch(partial=False) == prepared_commit, 'remote_head_changed_during_readback')
        observed = tree(verifier, prepared_commit)
        require(observed == desired, 'remote_tree_not_exact_overlay')
        require(all(observed[p] == f for p, f in state['base_entries'].items() if p not in records), 'repository_only_files_changed')
        verify_blob_sha256(verifier, records)
        require(verifier.head() == prepared_commit, 'remote_head_changed_after_readback')
        report.update(status='verified', uploaded_files=len(state['added']) + len(state['replaced']),
                      final_repository_files=len(observed), source_paths_match=len(records),
                      sha256_readback_verified=True, repository_only_files_preserved=True,
                      source_snapshot_rechecked_before_push=True, source_recheck_after_readback_required=True,
                      commit=prepared_commit, state_path=str(path), state_sha256=state_sha256,
                      empty_source_directories=state.get('empty_source_directories', []))
        return report
    except SyncFailure as exc:
        report.update(status='failed', error_code=exc.code)
        raise SyncFailure(exc.code, report) from None


def cleanup(state_path, state_sha256):
    """Optional cleanup only after the caller has verified the final result."""
    runtime_guard()
    path = Path(state_path)
    work = path.parent
    require(path.name == 'prepared.json' and work.name.startswith(PREFIX), 'invalid_cleanup_path')
    require(work.resolve().parent == Path(tempfile.gettempdir()).resolve(), 'cleanup_outside_task_temp')
    require(not work.is_symlink() and not (getattr(work.lstat(), 'st_file_attributes', 0) & 0x400), 'cleanup_directory_reparse')
    require(not path.is_symlink() and stat.S_ISREG(path.lstat().st_mode), 'cleanup_state_not_regular')
    require(digest(path.read_bytes()) == state_sha256, 'cleanup_state_hash_mismatch')
    shutil.rmtree(work)
    return {'status': 'removed_owned_temporary_git_repositories', 'source_files_modified': False}
