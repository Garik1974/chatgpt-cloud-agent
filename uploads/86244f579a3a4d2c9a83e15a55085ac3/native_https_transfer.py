"""Publish an exact ONLINE-STORE batch with a verified blob:none base fetch.

This module does not read project sources, scan or rewrite their content, load
credentials into Python, publish a queue job, or run anything on import. The
caller must independently verify every source and produce the byte payloads.
The complete record list and status bytes are pinned by the publication plan.
Only commit/tree metadata is fetched for the existing base. Every base path,
mode, type and object ID is preserved; new payload sizes/hashes remain exact.
Installed capabilities and actual zero-blob fetch are checked before commit.
HTTP-compatible variant with fixed-class diagnostics and a local pack probe.
The HTTP helper may ignore --no-thin, so process-local pack.window=0 disables
search for unavailable old blob delta bases. The local pack probe deliberately
uses --thin with the same zero window, covering that helper behavior.
No raw native messages or pack bytes are exported.
There is no automatic fallback and no implicit/lazy fetch; use the separate
original full-fetch core only after inspecting a failed capability result.
"""
from pathlib import Path
import hashlib
import io
import json
import ntpath
import os
import re
import shutil
import subprocess
import tempfile
import time

MAX_DIAGNOSTIC_BYTES_PER_STREAM = 256 * 1024
MAX_DIAGNOSTIC_LINE_BYTES = 8192
MAX_DIAGNOSTIC_COUNT = 10000

_RULES = (
    ('unsupported_option', rb'(?:unknown|unrecognized|unsupported) (?:option|switch)|does not support .{0,80}option'),
    ('missing_object', rb'bad object|missing (?:blob|tree|commit|object)|unable to read (?:sha1|sha-1|object|tree)|could not read [0-9a-f]{40}|cannot read [0-9a-f]{40}|unable to get object info|unable to read .{0,80}object'),
    ('promisor_message', rb'promisor remote|promisor object'),
    ('lazy_fetch_disabled', rb'lazy.{0,32}fetch.{0,32}disabl|fetch.{0,32}missing.{0,32}disabl'),
    ('pack_generation_failed', rb'pack-objects (?:died|failed)|pack-objects.{0,32}signal|failed to (?:generate|write) pack|pack generation failed'),
    ('object_or_pack_integrity_error', rb'bad pack|invalid (?:object|pack)|corrupt (?:object|pack)|object.{0,120}(?:corrupt|missing)|delta base|sha1 mismatch|hash mismatch|pack checksum'),
    ('index_pack_failed', rb'index-pack (?:died|failed)|index-pack.{0,32}signal|index-pack abnormal exit'),
    ('remote_unpack_failed', rb'remote unpack failed|unpacker error|unpack failed'),
    ('shallow_boundary_rejected', rb'shallow update not allowed|shallow.{0,64}(?:not supported|not allowed|reject)|(?:cannot|unable to).{0,64}shallow'),
    ('rpc_failed', rb'rpc failed'),
    ('http_client_error', rb'http(?:/[12](?:\.[01])?)?[^\r\n]{0,20}\b4[0-9]{2}\b|requested url returned error: 4[0-9]{2}'),
    ('http_server_error', rb'http(?:/[12](?:\.[01])?)?[^\r\n]{0,20}\b5[0-9]{2}\b|requested url returned error: 5[0-9]{2}'),
    ('http2_error', rb'http/2.{0,80}(?:error|cancel|closed)|http2.{0,80}(?:error|cancel|closed)'),
    ('tls_error', rb'ssl certificate problem|certificate verify failed|tls.{0,64}(?:failed|error)|ssl.{0,64}(?:failed|error)|schannel.{0,80}(?:failed|error)|curl (?:35|60)\b'),
    ('redirect_rejected', rb'redirect.{0,64}(?:denied|disallow|prohibit)|unable to update url base from redirection|maximum.{0,32}redirect'),
    ('dns_or_connect_error', rb'could not resolve host|could not resolve proxy|failed to connect|could not connect|connection refused'),
    ('transport_timeout', rb'operation timed out|connection timed out|request timed out|curl 28\b'),
    ('transport_disconnected', rb'remote end hung up|unexpected disconnect|connection reset|empty reply|broken pipe|curl (?:18|52|55|56)\b'),
    ('authentication_failed', rb'authentication failed|invalid username or password|invalid credentials|authentication required|could not read username|could not read password|terminal prompts disabled|interactive.{0,32}(?:disabled|not permitted)'),
    ('credential_manager_message', rb'git credential manager|git-credential-manager|credential.helper|credential manager'),
    ('repository_access_denied', rb'permission to .{0,200} denied|write access to repository not granted|repository not found|access denied|permission denied'),
    ('remote_policy_rejected', rb'gh00[136]:|gh01[34]:|repository rule violations|protected branch update failed|pre-receive hook declined|push declined due to'),
    ('remote_secret_protection', rb'push cannot contain secrets|push protection|secret scanning|secret detected|found secrets'),
    ('remote_file_size_rejected', rb'exceeds github.{0,80}file size limit|gh001: large files|file.{0,200}exceeds.{0,40}limit|maximum allowed size'),
    ('non_fast_forward', rb'non-fast-forward|fetch first|stale info|cannot lock ref.{0,200}expected'),
    ('remote_rejected', rb'\[remote rejected\]|\[rejected\]|remote rejected|failed to push some refs'),
    ('process_start_failed', rb'cannot (?:fork|spawn)|unable to fork|cannot create child process|cannot start .{0,80}process|cannot run .{0,80}no such file'),
    ('local_resource_error', rb'out of memory|cannot allocate memory|no space left on device|disk full|not enough space|allocation failed'),
    ('packet_or_protocol_error', rb'protocol error|bad line length|unexpected flush packet|invalid (?:status line|ref status|packet)|unable to parse remote unpack status|invalid index-pack output'),
    ('server_filter_ignored', rb'filtering not recognized by server'),
)
_COMPILED_RULES = tuple((label, re.compile(pattern, re.I)) for label, pattern in _RULES)


def native_output_diagnostic(stdout, stderr, failed):
    """Return fixed-class counts only. Native bytes remain private to caller."""
    if stdout is not None and not isinstance(stdout, bytes):
        raise TypeError('diagnostic_bytes_required')
    if not isinstance(stderr, bytes) or type(failed) is not bool:
        raise TypeError('diagnostic_bytes_required')
    counts = {label: 0 for label, unused in _RULES}
    error_lines = 0
    unclassified_error_lines = 0
    warning_lines = 0
    discarded_middle = False
    line_windows = False
    last_error_classes = []
    for raw in (stdout or b'', stderr):
        if len(raw) > MAX_DIAGNOSTIC_BYTES_PER_STREAM:
            half = MAX_DIAGNOSTIC_BYTES_PER_STREAM // 2
            # Separate windows so unrelated fragments never become one line.
            windows = (raw[:half], raw[-half:])
            discarded_middle = True
        else:
            windows = (raw,)
        for window in windows:
            for line in re.split(rb'[\r\n]', window):
                if not line:
                    continue
                if len(line) > MAX_DIAGNOSTIC_LINE_BYTES:
                    half = MAX_DIAGNOSTIC_LINE_BYTES // 2
                    samples = (line[:half], line[-half:])
                    line_windows = True
                else:
                    samples = (line,)
                matches = [label for label, pattern in _COMPILED_RULES
                           if any(pattern.search(sample) for sample in samples)]
                for label in matches:
                    counts[label] = min(MAX_DIAGNOSTIC_COUNT, counts[label] + 1)
                prefix = line[:128].lower()
                is_error = re.search(rb'(?:^|\b)(?:fatal|error):', prefix) is not None
                if is_error:
                    error_lines = min(MAX_DIAGNOSTIC_COUNT, error_lines + 1)
                    if not matches:
                        unclassified_error_lines = min(MAX_DIAGNOSTIC_COUNT,
                                                       unclassified_error_lines + 1)
                    last_error_classes = matches or ['unclassified_error']
                if re.search(rb'(?:^|\b)warning:', prefix):
                    warning_lines = min(MAX_DIAGNOSTIC_COUNT, warning_lines + 1)
    classes = [{'class': label, 'matching_lines': counts[label]}
               for label, unused in _RULES if counts[label]]
    return {
        'schema': 'online-store-native-output-classes/v1',
        'classification_is_root_cause': False,
        'classes': classes,
        'last_error_classes': last_error_classes,
        'error_lines': error_lines,
        'unclassified_error_lines': unclassified_error_lines,
        'warning_lines': warning_lines,
        'failed_without_recognized_class': failed and not classes,
        'bounded_windows_used': discarded_middle or line_windows,
        'raw_text_exported': False,
        'raw_output_hashed': False,
    }


TARGET = 'Garik1974/ONLINE-STORE'
REPOSITORY = 'https://Garik1974@github.com/Garik1974/ONLINE-STORE.git'
BRANCH = 'refs/heads/main'
STATUS_NAME = 'IMPORT_STATUS.md'
MAX_BLOB_BYTES = 50 * 1024 * 1024
MAX_BATCH_BYTES = 80 * 1024 * 1024
MAX_RECORDS = 10000
ROOTS = {
    'КОД ВС интернет магазин/': r'C:\Users\igor_\Desktop\КОД ВС интернет магазин',
    'интернет-магазин/': r'C:\Users\igor_\Desktop\интернет-магазин',
    'АДМИНКА интернет магазина/': r'C:\Users\igor_\Desktop\АДМИНКА интернет магазина',
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_sha(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()


def record_set_sha(records):
    return sha(json.dumps(records, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')).encode('utf-8'))


def normal_head(stdout):
    rows = stdout.splitlines()
    if len(rows) != 1:
        raise ValueError('remote_main_identity_unavailable')
    fields = rows[0].split()
    if (len(fields) != 2 or fields[1] != BRANCH.encode()
            or not re.fullmatch(rb'[a-f0-9]{40}', fields[0])):
        raise ValueError('remote_main_identity_unavailable')
    return fields[0].decode('ascii')


def tree_entries(stdout):
    entries = {}
    for record in stdout.split(b'\0'):
        if not record:
            continue
        fields, path = record.split(b'\t', 1)
        parts = fields.split()
        if (len(parts) != 3 or parts[1] not in (b'blob', b'commit')
                or not re.fullmatch(rb'[a-f0-9]{40}', parts[2])):
            raise ValueError('git_tree_record_invalid')
        name = path.decode('utf-8', 'strict')
        if name in entries:
            raise ValueError('duplicate_git_tree_path')
        entries[name] = (parts[0].decode(), parts[1].decode(), parts[2].decode())
    return entries


def local_object_types(stdout):
    """Parse cat-file's inventory of locally stored objects, never blob bytes."""
    objects = {}
    for line in stdout.splitlines():
        fields = line.split()
        if (len(fields) != 2 or not re.fullmatch(rb'[a-f0-9]{40}', fields[0])
                or fields[1] not in (b'commit', b'tree', b'blob', b'tag')):
            raise ValueError('local_object_inventory_invalid')
        oid = fields[0].decode('ascii')
        if oid in objects:
            raise ValueError('duplicate_local_object_inventory_entry')
        objects[oid] = fields[1].decode('ascii')
    return objects


def quoted_path(name):
    if (not isinstance(name, str) or not name
            or any(ord(c) < 32 or ord(c) == 127 for c in name)
            or '\\' in name or ':' in name or name.startswith('/')):
        raise ValueError('unsafe_git_path')
    if any(p in ('', '.', '..') or p.casefold() == '.git' for p in name.split('/')):
        raise ValueError('unsafe_git_path')
    return json.dumps(name, ensure_ascii=False).encode('utf-8')


def _hash_string(value, width):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{' + str(width) + '}', value) is not None


def validate_inputs(plan, records, payloads, status_bytes, auth_proof_bytes, job_id):
    """Pure validation. Never accesses files, credentials or network."""
    if (not re.fullmatch('[a-f0-9]{32}', job_id or '')
            or plan.get('schema') != 'online-store-native-transfer-plan/v2'
            or plan.get('job_id') != job_id or plan.get('stream_id') != 'main'
            or plan.get('target_repository') != TARGET or plan.get('target_branch') != 'main'):
        raise ValueError('publication_identity_invalid')
    if (not _hash_string(plan.get('expected_main_sha'), 40)
            or not _hash_string(plan.get('expected_old_status_git_sha'), 40)):
        raise ValueError('target_base_pin_invalid')
    count = len(records)
    if (not isinstance(records, list) or not 1 <= count <= MAX_RECORDS
            or type(plan.get('source_files')) is not int or plan['source_files'] != count
            or record_set_sha(records) != plan.get('source_record_set_sha256')):
        raise ValueError('record_set_identity_invalid')
    base_count = plan.get('expected_base_file_count')
    result_count = plan.get('expected_result_file_count')
    if (type(base_count) is not int or base_count < 1 or type(result_count) is not int
            or result_count != base_count + count):
        raise ValueError('publication_counts_invalid')
    if (not isinstance(status_bytes, bytes) or len(status_bytes) > 100 * 1024
            or b'\0' in status_bytes or sha(status_bytes) != plan.get('import_status_sha256')):
        raise ValueError('reviewed_status_bytes_mismatch')
    status_bytes.decode('utf-8', 'strict')
    if (not isinstance(auth_proof_bytes, bytes) or len(auth_proof_bytes) > 100 * 1024
            or sha(auth_proof_bytes) != plan.get('auth_proof_sha256')):
        raise ValueError('auth_proof_identity_mismatch')
    auth = json.loads(auth_proof_bytes)
    if (auth.get('schema') != 'online-store-gcm-browser-login/v1'
            or auth.get('repository_read_confirmed') is not True
            or auth.get('repository') != TARGET or auth.get('branch') != 'main'
            or auth.get('account') != 'Garik1974'
            or auth.get('job_id') != plan.get('auth_job_id')
            or not isinstance(auth.get('job_id'), str)
            or not re.fullmatch('[A-Za-z0-9_-]{1,96}', auth['job_id'])
            or auth.get('outcome') != 'github_https_read_confirmed'
            or auth.get('login', {}).get('exit_code') != 0
            or auth.get('https_verification', {}).get('exit_code') != 0):
        raise ValueError('successful_https_gcm_auth_proof_required')
    if not isinstance(payloads, dict):
        raise ValueError('payload_mapping_required')
    selected, folded, source_names, total = set(), set(), set(), 0
    for row in records:
        name = row['repository_path']
        quoted_path(name)
        matches = [(prefix, root) for prefix, root in ROOTS.items() if name.startswith(prefix)]
        if len(matches) != 1 or row.get('scan_complete') is not True or row.get('review_required') is not False:
            raise ValueError('source_outside_reviewed_project_scope')
        prefix, root = matches[0]
        relative = name[len(prefix):]
        if not relative:
            raise ValueError('source_relative_path_missing')
        source = ntpath.join(root, *relative.split('/'))
        if row.get('source_path') != source or ntpath.normpath(source) != source:
            raise ValueError('source_repository_mapping_mismatch')
        source_key = ntpath.normcase(source)
        if name in selected or name.casefold() in folded or source_key in source_names:
            raise ValueError('source_count_or_duplicates')
        selected.add(name)
        folded.add(name.casefold())
        source_names.add(source_key)
        size = row.get('export_size')
        if (type(size) is not int or not 0 <= size < MAX_BLOB_BYTES
                or not _hash_string(row.get('export_sha256'), 64)
                or not _hash_string(row.get('export_git_blob_sha1'), 40)):
            raise ValueError('export_metadata_invalid')
        raw = payloads.get(name)
        if (not isinstance(raw, bytes)
                or (len(raw), sha(raw), git_sha(raw)) != (size, row['export_sha256'], row['export_git_blob_sha1'])):
            raise ValueError('verified_source_export_identity_mismatch')
        total += len(raw)
    if set(payloads) != selected:
        raise ValueError('payload_set_not_exact')
    if (type(plan.get('export_bytes')) is not int or plan['export_bytes'] != total
            or total + len(status_bytes) >= MAX_BATCH_BYTES):
        raise ValueError('batch_export_budget_exceeded')
    for name in selected:
        pieces = name.casefold().split('/')
        if any('/'.join(pieces[:n]) in folded for n in range(1, len(pieces))):
            raise ValueError('selected_file_directory_collision')
    message = plan.get('commit_message')
    if not isinstance(message, str) or not message.strip() or '\0' in message or len(message.encode('utf-8')) > 1024:
        raise ValueError('commit_message_invalid')
    return selected


class NativeImportFailure(Exception):
    def __init__(self, code, report):
        super().__init__(code)
        self.report = report


def noninteractive_environment():
    # Preserve the installed system/global configuration and GCM credential store.
    environment = os.environ.copy()
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES',
                'GIT_NAMESPACE', 'GIT_PREFIX', 'GIT_SHALLOW_FILE',
                'GIT_REPLACE_REF_BASE', 'GIT_CONFIG_COUNT', 'GIT_CONFIG_PARAMETERS',
                'GIT_SSH', 'GIT_SSH_COMMAND', 'GIT_ASKPASS',
                'SSH_ASKPASS', 'GIT_SSL_NO_VERIFY'):
        environment.pop(key, None)
    for key in tuple(environment):
        if key.startswith('GIT_CONFIG_KEY_') or key.startswith('GIT_CONFIG_VALUE_'):
            environment.pop(key, None)
        elif key.startswith('GIT_TRACE') or key.startswith('GCM_TRACE'):
            environment[key] = '0'
    environment.update(GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='0', GCM_GUI_PROMPT='0',
                       GCM_GITHUB_AUTHMODES='browser', GCM_PROVIDER='github',
                       GIT_TRACE='0', GIT_TRACE_CURL='0', GIT_CURL_VERBOSE='0',
                       GIT_TRACE_PACKET='0', GIT_TRACE2='0', GIT_TRACE2_EVENT='0',
                       GIT_TRACE2_PERF='0', GCM_TRACE='0', GCM_TRACE_SECRETS='0',
                       GCM_TRACE_MSAUTH='0', GCM_DEBUG='0', GIT_NO_REPLACE_OBJECTS='1',
                       GIT_NO_LAZY_FETCH='1', GIT_PAGER='', PAGER='', LANG='C', LC_ALL='C')
    return environment


def transfer_verified_files(plan, records, payloads, status_bytes, auth_proof_bytes, checkpoint=None):
    """Add exact new paths and replace only the pinned IMPORT_STATUS.md.

    Sources and scanner results must be rechecked by the caller before invoking
    this function. There is no source read, source mutation, project execution,
    checkout, LFS upload, credential extraction or forced push in this module.
    This variant requires installed partial-fetch/no-lazy-fetch support and
    rejects a server that returns base blob contents before creating a commit.
    A NativeImportFailure after a commit/push requires remote-state readback.
    """
    report = {'schema': 'online-store-native-transfer-result/v2', 'status': 'not_pushed',
              'target_repository': TARGET, 'branch': 'main', 'stream_id': 'main',
              'job_id': os.environ.get('CLOUD_AGENT_JOB_ID'),
              'source_files_modified': False, 'project_code_executed': False,
              'checkout_used': False, 'force_push_used': False,
              'persistent_configuration_modified': False,
              'existing_gcm_configuration_preserved': True,
              'credential_values_read_or_exported_by_python': False,
              'base_fetch_filter': 'blob:none', 'implicit_lazy_fetch_disabled': True,
              'push_pack_mode': 'zero_delta_search_window',
              'requested_push_thin': False, 'http_helper_may_select_thin': True,
              'push_delta_search_window': 0,
              'diagnostic_mode': 'fixed_classes_and_local_pack_discard',
              'base_comparison': 'all_paths_modes_types_object_ids_and_count',
              'native_operations': []}

    def save():
        if checkpoint is not None:
            checkpoint(json.loads(json.dumps(report)))

    try:
        job_id = os.environ.get('CLOUD_AGENT_JOB_ID', '')
        selected = validate_inputs(plan, records, payloads, status_bytes, auth_proof_bytes, job_id)
        if os.name != 'nt' or os.environ.get('CLOUD_AGENT_STREAM_ID') != 'main':
            raise ValueError('windows_main_stream_runtime_required')
        if (os.environ.get('CLOUD_AGENT_REPOSITORY') != 'Garik1974/chatgpt-cloud-agent'
                or os.environ.get('CLOUD_AGENT_BRANCH') != 'main'):
            raise ValueError('queue_runtime_identity_mismatch')
        count = len(records)
        base = plan['expected_main_sha']
        report.update(source_files=count, expected_main_sha=base,
                      source_record_set_sha256=plan['source_record_set_sha256'],
                      export_bytes=plan['export_bytes'], auth_proof_job_id=plan['auth_job_id'])
        git = shutil.which('git')
        taskkill = Path(os.environ.get('SystemRoot', '')) / 'System32' / 'taskkill.exe'
        if not git or not taskkill.is_file():
            raise ValueError('native_runtime_unavailable')
        remote = 'online-store-' + job_id
        local_ref = 'refs/heads/automation/import-' + job_id
        with tempfile.TemporaryDirectory(prefix='online_store_verified_https_') as temporary:
            temporary_root = Path(temporary)
            repo = temporary_root / 'repo.git'
            hooks = temporary_root / 'empty-hooks'
            hooks.mkdir()
            template = temporary_root / 'empty-template'
            template.mkdir()
            environment = noninteractive_environment()
            common = [git, '--no-pager', '-c', 'core.hooksPath=' + str(hooks), '-c', 'core.fsmonitor=false',
                      '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-c', 'core.autocrlf=false',
                      '-c', 'core.askPass=', '-c', 'credential.helper=', '-c', 'credential.helper=manager',
                      '-c', 'http.sslVerify=true', '-c', 'http.followRedirects=false',
                      '-c', 'protocol.allow=never', '-c', 'protocol.https.allow=always',
                      '-c', 'fetch.recurseSubmodules=false', '-c', 'push.recurseSubmodules=no',
                      '-c', 'protocol.version=2']

            def run(label, args, data=None, timeout=300, bare=True, allowed_codes=(0,), required_help=(), discard_stdout=False):
                if discard_stdout and (label != 'local_pack_probe' or required_help):
                    raise ValueError('invalid_discarded_output_operation')
                command = common + (['--git-dir=' + str(repo)] if bare else []) + args
                process = subprocess.Popen(command, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL if discard_stdout else subprocess.PIPE, stderr=subprocess.PIPE,
                                           cwd=temporary_root, env=environment)
                try:
                    stdout, stderr = process.communicate(input=data, timeout=timeout)
                except subprocess.TimeoutExpired:
                    cleanup = {'operation': label, 'status': 'timeout', 'own_process_tree_stop_attempted': True}
                    if process.poll() is None:
                        stopped = subprocess.run([str(taskkill), '/PID', str(process.pid), '/T', '/F'],
                                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                 stdin=subprocess.DEVNULL, timeout=15, check=False)
                        cleanup['tree_stop_exit_code'] = stopped.returncode
                    try:
                        process.communicate(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                        cleanup['root_kill_fallback'] = True
                    report['native_operations'].append(cleanup)
                    raise ValueError('native_' + label + '_timeout') from None
                operation = {'operation': label, 'exit_code': process.returncode,
                             'stdout_bytes': None if discard_stdout else len(stdout),
                             'stderr_bytes': len(stderr)}
                if discard_stdout:
                    operation['stdout_discarded_to_null'] = True
                if process.returncode not in allowed_codes or label in (
                        'local_pack_probe', 'push', 'fetch', 'initial_remote_read',
                        'pre_push_remote_read', 'post_push_remote_read'):
                    operation['diagnostic'] = native_output_diagnostic(
                        stdout, stderr, process.returncode not in allowed_codes)
                report['native_operations'].append(operation)
                if process.returncode not in allowed_codes:
                    raise ValueError('native_' + label + '_failed')
                if required_help:
                    if len(stdout) + len(stderr) > 256 * 1024:
                        raise ValueError('native_capability_help_budget_exceeded')
                    help_text = stdout + b'\n' + stderr
                    if b'error: unknown option' in help_text.lower() or b'error: unrecognized option' in help_text.lower():
                        raise ValueError('native_partial_fetch_capability_unavailable')
                    for token in required_help:
                        # Newer Git prints --[no-]filter/--[no-]thin; older
                        # help may spell the same recognized option --filter.
                        spelling = rb'--(?:\[no-\])?' + re.escape(token[2:]) if token.startswith(b'--') else re.escape(token)
                        if not re.search(rb'(?<![A-Za-z0-9_-])' + spelling + rb'(?![A-Za-z0-9_-])', help_text):
                            raise ValueError('native_partial_fetch_capability_unavailable')
                    report['native_operations'][-1]['recognized_flags'] = [token.decode('ascii') for token in required_help]
                if label == 'fetch' and b'filtering not recognized by server' in stderr.lower():
                    raise ValueError('server_partial_fetch_filter_unsupported')
                return stdout if stdout is not None else b''

            def guard_urls():
                fetch_urls = run('fetch_url_guard', ['remote', 'get-url', '--all', remote]).splitlines()
                push_urls = run('push_url_guard', ['remote', 'get-url', '--push', '--all', remote]).splitlines()
                if fetch_urls != [REPOSITORY.encode()] or push_urls != [REPOSITORY.encode()]:
                    raise ValueError('configured_remote_url_rewrite_rejected')

            def network(label, args):
                guard_urls()
                return run(label, args)

            # Harmless installed capability discovery happens before any network
            # request or commit. Native stdout/stderr are never exported.
            run('global_help', ['--help'], bare=False, required_help=(b'--no-lazy-fetch',))
            version_output = run('no_lazy_fetch_capability', ['--no-lazy-fetch', '--version'], bare=False)
            version_match = re.fullmatch(rb'git version ([0-9]+\.[0-9]+\.[0-9]+(?:\.[A-Za-z0-9._-]+)?)\s*', version_output)
            if not version_match:
                raise ValueError('native_git_version_not_recognized')
            report['native_git_version'] = version_match[1].decode('ascii')
            common.insert(1, '--no-lazy-fetch')
            run('init', ['init', '--bare', '--template=' + str(template), str(repo)], bare=False)
            run('fetch_filter_help', ['fetch', '-h'], allowed_codes=(0, 129), required_help=(b'--filter',))
            run('local_object_help', ['cat-file', '-h'], allowed_codes=(0, 129),
                required_help=(b'--batch-all-objects', b'--batch-check'))
            run('non_thin_push_help', ['push', '--no-thin', '-h'], allowed_codes=(0, 129),
                required_help=(b'--thin',))
            run('pack_probe_help', ['pack-objects', '-h'], allowed_codes=(0, 129),
                required_help=(b'--revs', b'--stdout', b'--shallow', b'--delta-base-offset', b'--thin', b'--window'))
            run('remote_add', ['remote', 'add', remote, REPOSITORY])
            if normal_head(network('initial_remote_read', ['ls-remote', '--exit-code', remote, BRANCH])) != base:
                raise ValueError('remote_main_changed_before_import')
            network('fetch', ['fetch', '--filter=blob:none', '--no-tags', '--no-recurse-submodules', '--depth=1', remote,
                              BRANCH + ':refs/remotes/source/main'])
            fetched = run('fetched_head', ['rev-parse', '--verify', 'refs/remotes/source/main']).strip().decode('ascii')
            if fetched != base:
                raise ValueError('remote_main_changed_during_fetch')
            # Do not use ls-tree -l or ask cat-file for missing base blob sizes.
            # --batch-all-objects enumerates only actual local object stores.
            stored = local_object_types(run('local_object_inventory',
                ['cat-file', '--batch-all-objects', '--batch-check=%(objectname) %(objecttype)']))
            if (stored.get(base) != 'commit' or any(kind not in ('commit', 'tree') for kind in stored.values())
                    or not list((repo / 'objects' / 'pack').glob('*.promisor'))):
                raise ValueError('server_partial_fetch_filter_not_honored')
            report.update(partial_fetch_verified=True, fetched_base_blob_objects=0,
                          fetched_metadata_objects=len(stored))
            before = tree_entries(run('base_tree', ['ls-tree', '-r', '-z', '--full-tree', base]))
            if len(before) != plan['expected_base_file_count']:
                raise ValueError('base_file_count_changed')
            if (STATUS_NAME not in before or before[STATUS_NAME][0:2] != ('100644', 'blob')
                    or before[STATUS_NAME][2] != plan['expected_old_status_git_sha']):
                raise ValueError('base_status_document_changed')
            before_folded = {name.casefold() for name in before}
            selected_folded = {name.casefold() for name in selected}
            if selected_folded & before_folded:
                raise ValueError('selected_path_already_in_target')
            for name in selected_folded:
                pieces = name.split('/')
                if any('/'.join(pieces[:n]) in before_folded for n in range(1, len(pieces))):
                    raise ValueError('selected_path_has_existing_file_ancestor')
            for name in before_folded:
                pieces = name.split('/')
                if any('/'.join(pieces[:n]) in selected_folded for n in range(1, len(pieces))):
                    raise ValueError('selected_file_would_replace_existing_directory')
            contents = [(row['repository_path'], payloads[row['repository_path']]) for row in records]
            contents.append((STATUS_NAME, status_bytes))
            stream = io.BytesIO()
            for index, (name, raw) in enumerate(contents, 1):
                stream.write(b'blob\nmark :' + str(index).encode() + b'\ndata ' + str(len(raw)).encode() + b'\n' + raw + b'\n')
            message = (plan['commit_message'].rstrip('\n') + '\n').encode('utf-8')
            stream.write(b'commit ' + local_ref.encode() + b'\ncommitter Cloud Agent <cloud-agent@localhost> '
                         + str(int(time.time())).encode() + b' +0000\ndata ' + str(len(message)).encode()
                         + b'\n' + message + b'from ' + base.encode() + b'\n')
            for index, (name, unused) in enumerate(contents, 1):
                stream.write(b'M 100644 :' + str(index).encode() + b' ' + quoted_path(name) + b'\n')
            stream.write(b'\ndone\n')
            run('fast_import', ['fast-import', '--quiet', '--done'], stream.getvalue())
            commit = run('new_commit', ['rev-parse', '--verify', local_ref]).strip().decode('ascii')
            if not re.fullmatch('[a-f0-9]{40}', commit):
                raise ValueError('new_commit_identity_invalid')
            if run('new_parent', ['rev-list', '--parents', '-n', '1', commit]).split() != [commit.encode(), base.encode()]:
                raise ValueError('new_commit_parent_mismatch')
            after = tree_entries(run('new_tree', ['ls-tree', '-r', '-z', '--full-tree', commit]))
            expected = dict(before)
            for name, raw in contents:
                expected[name] = ('100644', 'blob', git_sha(raw))
            if after != expected or len(after) != plan['expected_result_file_count']:
                raise ValueError('full_tree_or_unrelated_base_preservation_failed')
            report.update(new_commit=commit,
                          new_tree=run('new_tree_sha', ['rev-parse', commit + '^{tree}']).strip().decode('ascii'),
                          base_files=len(before), result_files=len(after), verified_new_paths=count,
                          unrelated_base_preserved=True, status='verified_before_push')
            save()
            # Read-only pack construction from the exact new commit minus the
            # exact fetched base. Payload pack bytes are discarded by the OS,
            # never captured, persisted, hashed or put into stdout/artifacts.
            # This isolates local pack-generation errors before any push; it
            # does not prove the later network/remote receive will succeed.
            # The HTTP helper may select thin despite push --no-thin. Use a
            # zero delta search window both here and in the native push; keep
            # lazy fetch disabled, and test the more demanding thin mode here.
            run('local_pack_probe', ['-c', 'pack.window=0', 'pack-objects', '--revs',
                                    '--stdout', '--shallow', '--delta-base-offset', '--thin'],
                data=('^' + base + '\n' + commit + '\n').encode('ascii'), discard_stdout=True)
            report['local_pack_probe_passed'] = True
            save()
            if normal_head(network('pre_push_remote_read', ['ls-remote', '--exit-code', remote, BRANCH])) != base:
                raise ValueError('remote_main_changed_before_push')
            report['status'] = 'push_attempt_started'
            save()
            network('push', ['-c', 'pack.window=0', 'push', '--no-thin', '--porcelain', '--recurse-submodules=no', remote, local_ref + ':' + BRANCH])
            report['status'] = 'push_returned_success'
            save()
            observed = normal_head(network('post_push_remote_read', ['ls-remote', '--exit-code', remote, BRANCH]))
            report['observed_main_sha'] = observed
            report['status'] = 'completed' if observed == commit else 'push_completed_head_changed_requires_readback'
        report['temporary_git_removed'] = True
        save()
        return report
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_]{1,100}', str(exc)) else 'native_import_failed'
        report['error_code'] = code
        report['error_type'] = type(exc).__name__
        report['last_phase'] = report['status']
        report['status'] = 'failed_requires_remote_readback' if 'new_commit' in report else 'failed_before_commit'
        try:
            save()
        except Exception:
            pass
        raise NativeImportFailure(code, report) from None


if __name__ == '__main__':
    raise SystemExit('Library only: caller must verify exact sources and supply a pinned publication plan.')
