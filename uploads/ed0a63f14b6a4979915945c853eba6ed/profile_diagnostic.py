"""AP-002: one read-only process/window correlation snapshot, never browser control.

Raw command lines are read into memory solely for allowlisted switch classification.
No command line, path, window title, URL, cookie, lock or process identifier is exported.
The report NEVER establishes FREE or grants permission to launch/attach a browser.
Only the dedicated JSON output is written; PowerShell runs one local CIM query.
"""
import ctypes
from ctypes import wintypes
from collections import Counter
from datetime import datetime, timezone
import json
import ntpath
import os
from pathlib import Path
import subprocess
import sys
import time

STREAM = 'stream_224b355297'
MAX_ROWS = 512
MAX_QUERY_BYTES = 2 * 1024 * 1024
MAX_WINDOWS = 4096
MAX_WINDOW_SECONDS = 3.0
CHILD_TYPES = {'renderer', 'gpu-process', 'utility', 'crashpad-handler', 'zygote', 'broker'}


def absolute_local_path(value):
    if not isinstance(value, str) or not value or '\x00' in value or '%' in value:
        return False
    drive, tail = ntpath.splitdrive(value)
    return len(drive) == 2 and 'A' <= drive[0].upper() <= 'Z' and drive[1] == ':' and tail.startswith(('\\', '/'))


def windows_argv(command_line):
    if not isinstance(command_line, str) or not command_line.strip() or '\x00' in command_line or len(command_line) > 32768:
        raise ValueError('UNAVAILABLE')
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    parse = shell.CommandLineToArgvW
    parse.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    parse.restype = ctypes.POINTER(wintypes.LPWSTR)
    free = kernel.LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    count = ctypes.c_int()
    pointer = parse(command_line, ctypes.byref(count))
    if not pointer:
        raise ValueError('PARSE_FAILED')
    try:
        if not 1 <= count.value <= 4096:
            raise ValueError('ARGUMENT_COUNT')
        return [pointer[i] for i in range(count.value)]
    finally:
        free(ctypes.cast(pointer, ctypes.c_void_p))


def exact_switch(arguments, name):
    """Return a closed state plus a transient value; never a report-ready raw value."""
    values, malformed = [], False
    index = 1
    while index < len(arguments):
        argument = arguments[index]
        if not isinstance(argument, str):
            return 'INVALID_ARGV', None
        if argument == '--':
            break
        lower = argument.casefold()
        if argument == '--' + name:
            index += 1
            if index >= len(arguments) or not isinstance(arguments[index], str) or arguments[index].startswith(('-', '/')):
                malformed = True
            else:
                values.append(arguments[index])
        elif argument.startswith('--' + name + '='):
            values.append(argument[len(name) + 3:])
        elif any(lower.startswith(prefix + name) for prefix in ('--', '-', '/')):
            malformed = True
        index += 1
    if malformed:
        return 'NONCANONICAL_OR_MALFORMED', None
    if not values:
        return 'ABSENT', None
    if len(values) != 1:
        return 'MULTIPLE', None
    if not values[0]:
        return 'EMPTY', None
    return 'EXPLICIT', values[0]


def classify_arguments(arguments, profile, same_file=os.path.samefile):
    result = {'argv_state': 'PARSED', 'process_kind': 'UNKNOWN', 'type_state': 'UNKNOWN',
              'user_data_dir_state': 'UNKNOWN', 'explicit_argument_matches_target': None}
    if not arguments or not isinstance(arguments[0], str) or ntpath.basename(arguments[0]).casefold() != 'chrome.exe':
        result['argv_state'] = 'EXECUTABLE_TOKEN_NOT_CHROME'
        return result
    type_state, process_type = exact_switch(arguments, 'type')
    result['type_state'] = type_state
    if type_state == 'ABSENT':
        result['process_kind'] = 'BROWSER_NO_TYPE_SWITCH'
    elif type_state == 'EXPLICIT':
        result['process_kind'] = 'CHILD_' + process_type.upper().replace('-', '_') if process_type in CHILD_TYPES else 'CHILD_OTHER_TYPE'
    dir_state, directory = exact_switch(arguments, 'user-data-dir')
    result['user_data_dir_state'] = dir_state
    if dir_state == 'EXPLICIT':
        if not absolute_local_path(directory):
            result['user_data_dir_state'] = 'NOT_ABSOLUTE_LOCAL_PATH'
        else:
            try:
                result['explicit_argument_matches_target'] = bool(same_file(directory, profile))
                result['user_data_dir_state'] = 'DIRECTORY_IDENTITY_COMPARED'
            except OSError:
                result['user_data_dir_state'] = 'DIRECTORY_IDENTITY_UNAVAILABLE'
    return result


def session_id_for_self():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    call = kernel.ProcessIdToSessionId
    call.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    call.restype = wintypes.BOOL
    sid = wintypes.DWORD()
    return int(sid.value) if call(os.getpid(), ctypes.byref(sid)) else None


def query_processes():
    system_root = os.environ.get('SystemRoot', '')
    if not absolute_local_path(system_root):
        raise ValueError('SYSTEM_DIRECTORY_UNAVAILABLE')
    executable = Path(system_root) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    if not executable.is_file():
        raise ValueError('CIM_QUERY_EXECUTABLE_UNAVAILABLE')
    query = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
try {
    $rows = @(Get-CimInstance -ClassName Win32_Process -Filter "Name = 'chrome.exe'" -Property ProcessId,ParentProcessId,SessionId,CreationDate,CommandLine -ErrorAction Stop | ForEach-Object {
        [PSCustomObject]@{
            ProcessId = [int64]$_.ProcessId
            ParentProcessId = [int64]$_.ParentProcessId
            SessionId = [int64]$_.SessionId
            CreatedUtc = $(if ($null -ne $_.CreationDate) { $_.CreationDate.ToUniversalTime().ToString('o') } else { $null })
            CommandLine = $_.CommandLine
        }
    })
    if ($rows.Count -gt 512) { exit 3 }
    ConvertTo-Json -InputObject $rows -Depth 3 -Compress
} catch { exit 2 }
'''
    response = subprocess.run([str(executable), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', query],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=12, check=False, creationflags=0x08000000)
    if response.returncode != 0:
        raise ValueError('PROCESS_QUERY_COUNT_LIMIT' if response.returncode == 3 else 'PROCESS_QUERY_UNAVAILABLE')
    if len(response.stdout) > MAX_QUERY_BYTES:
        raise ValueError('PROCESS_QUERY_OUTPUT_LIMIT')
    rows = json.loads(response.stdout.decode('utf-8-sig'))
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError('PROCESS_QUERY_SHAPE_INVALID')
    return rows


def creation_time(value):
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return result if result.tzinfo is not None else None
    except ValueError:
        return None


def classify_rows(rows, profile, job_session, parser=windows_argv, same_file=os.path.samefile):
    """Return sanitized records plus private PID mapping for this one snapshot."""
    records, metadata, pid_map = [], {}, {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get('ProcessId'), int) or row['ProcessId'] <= 0 or row['ProcessId'] in metadata:
            raise ValueError('PROCESS_ROWS_INVALID')
        ref = 'p' + str(index + 1).zfill(3)
        pid = row['ProcessId']
        pid_map[pid] = ref
        sid = row.get('SessionId')
        state = {'argv_state': 'UNAVAILABLE', 'process_kind': 'UNKNOWN', 'type_state': 'UNKNOWN',
                 'user_data_dir_state': 'UNKNOWN', 'explicit_argument_matches_target': None}
        if isinstance(row.get('CommandLine'), str) and row['CommandLine'].strip():
            try:
                state = classify_arguments(parser(row['CommandLine']), profile, same_file)
            except Exception:
                state['argv_state'] = 'PARSE_OR_CLASSIFICATION_FAILED'
        record = {'process_ref': ref, **state,
                  'same_session_as_job': (sid == job_session) if isinstance(sid, int) and job_session is not None else None,
                  'parent_ref': None, 'parent_snapshot_relation': 'NOT_IN_SNAPSHOT',
                  'parent_has_matching_explicit_argument': False,
                  'top_level_window_count': 0, 'ws_visible_window_count': 0}
        records.append(record)
        metadata[pid] = {'record': record, 'parent_pid': row.get('ParentProcessId'),
                         'session_id': sid, 'creation': creation_time(row.get('CreatedUtc'))}
    for item in metadata.values():
        parent = metadata.get(item['parent_pid'])
        if parent is None:
            continue
        record = item['record']
        record['parent_ref'] = parent['record']['process_ref']
        if item['creation'] is None or parent['creation'] is None:
            record['parent_snapshot_relation'] = 'CREATION_ORDER_UNKNOWN'
        elif parent['creation'] > item['creation']:
            record['parent_snapshot_relation'] = 'PID_REUSE_OR_INCONSISTENT_CREATION_ORDER'
        elif not isinstance(item['session_id'], int) or parent['session_id'] != item['session_id']:
            record['parent_snapshot_relation'] = 'SESSION_RELATION_UNCONFIRMED'
        else:
            record['parent_snapshot_relation'] = 'SAME_SESSION_CREATION_ORDER_CONSISTENT'
            record['parent_has_matching_explicit_argument'] = parent['record']['explicit_argument_matches_target'] is True
    return records, pid_map


def window_counts(pid_map):
    """Enumerate top-level windows in current context; never read captions or send input."""
    user = ctypes.WinDLL('user32', use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    enum = user.EnumWindows
    enum.argtypes = [callback_type, wintypes.LPARAM]
    enum.restype = wintypes.BOOL
    get_pid = user.GetWindowThreadProcessId
    get_pid.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    get_pid.restype = wintypes.DWORD
    is_visible = user.IsWindowVisible
    is_visible.argtypes = [wintypes.HWND]
    is_visible.restype = wintypes.BOOL
    counts = {ref: [0, 0] for ref in pid_map.values()}
    details = {'status': 'STARTED', 'windows_inspected_count': 0,
               'unavailable_pid_count': 0, 'all_desktops_or_sessions_covered': False}
    deadline = time.monotonic() + MAX_WINDOW_SECONDS

    def inspect(handle, unused):
        try:
            if details['windows_inspected_count'] >= MAX_WINDOWS or time.monotonic() >= deadline:
                details['status'] = 'BOUNDED_ENUMERATION_LIMIT'
                return False
            details['windows_inspected_count'] += 1
            pid = wintypes.DWORD()
            if not get_pid(handle, ctypes.byref(pid)):
                details['unavailable_pid_count'] += 1
                return True
            ref = pid_map.get(int(pid.value))
            if ref is not None:
                counts[ref][0] += 1
                counts[ref][1] += int(bool(is_visible(handle)))
            return True
        except Exception:
            details['status'] = 'WINDOW_METADATA_ERROR'
            return False

    callback = callback_type(inspect)
    success = bool(enum(callback, 0))
    if details['status'] == 'STARTED':
        details['status'] = 'COMPLETE_IN_CURRENT_CONTEXT' if success else 'ENUMERATION_FAILED'
    return counts, details


def summarize(records, window_detail):
    direct = [r for r in records if r['explicit_argument_matches_target'] is True]
    linked_windows = sum(r['top_level_window_count'] for r in direct)
    if linked_windows:
        status = 'MATCHING_PROFILE_ARGUMENT_AND_TOP_LEVEL_WINDOW_OBSERVED'
    elif direct:
        status = 'MATCHING_PROFILE_ARGUMENT_PROCESS_OBSERVED'
    else:
        status = 'NO_MATCHING_PROFILE_ARGUMENT_OBSERVED_IN_SNAPSHOT'
    return {'status': status, 'records': records, 'window_enumeration': window_detail,
            'process_count': len(records), 'direct_argument_matches': len(direct),
            'direct_matches_same_session_as_job': sum(r['same_session_as_job'] is True for r in direct),
            'direct_matches_other_session': sum(r['same_session_as_job'] is False for r in direct),
            'matching_argument_top_level_window_count': linked_windows,
            'child_without_explicit_user_data_dir_count': sum(r['process_kind'].startswith('CHILD_') and r['user_data_dir_state'] == 'ABSENT' for r in records),
            'browser_without_explicit_user_data_dir_count': sum(r['process_kind']=='BROWSER_NO_TYPE_SWITCH' and r['user_data_dir_state']=='ABSENT' for r in records),
            'unknown_process_kind_count': sum(r['process_kind']=='UNKNOWN' for r in records),
            'argument_classification_counts': dict(Counter(r['user_data_dir_state'] for r in records)),
            'profile_free_established': False, 'safe_to_launch': False,
            'effective_user_data_dir_verified': False, 'snapshot_is_atomic': False}


def run_profile_diagnostic():
    report = {'schema': 'viksale-ap002-profile-process-window-diagnostic/v1',
              'started_at_utc': datetime.now(timezone.utc).isoformat(),
              'status': 'NOT_RUN', 'browser_actions': 0, 'profile_diagnostic_site_requests': 0,
              'browser_launch_attach_close_attempted': False, 'profile_contents_or_locks_accessed': False,
              'cookie_or_auth_data_read': False, 'window_titles_read': False,
              'raw_commandlines_paths_urls_pids_exported': False,
              'safe_to_launch': False, 'profile_free_established': False}
    try:
        if sys.platform != 'win32' or os.environ.get('CLOUD_AGENT_STREAM_ID') != STREAM or os.environ.get('CLOUD_AGENT_REPOSITORY') != 'Garik1974/chatgpt-cloud-agent' or os.environ.get('CLOUD_AGENT_BRANCH') != 'main':
            report['status'] = 'SCOPE_MISMATCH'
            return report
        profile = os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR', '')
        if not absolute_local_path(profile) or not os.path.isdir(profile):
            report['status'] = 'PROFILE_DIRECTORY_METADATA_UNAVAILABLE'
            return report
        rows = query_processes()
        records, pid_map = classify_rows(rows, profile, session_id_for_self())
        rows = None
        try:
            counts, detail = window_counts(pid_map)
            for record in records:
                record['top_level_window_count'], record['ws_visible_window_count'] = counts[record['process_ref']]
        except Exception:
            detail = {'status': 'WINDOW_API_UNAVAILABLE', 'all_desktops_or_sessions_covered': False}
        report.update(summarize(records, detail))
    except subprocess.TimeoutExpired:
        report['status'] = 'LOCAL_CIM_QUERY_TIMEOUT'
    except ValueError as error:
        allowed = {'SYSTEM_DIRECTORY_UNAVAILABLE', 'CIM_QUERY_EXECUTABLE_UNAVAILABLE',
                   'PROCESS_QUERY_COUNT_LIMIT', 'PROCESS_QUERY_UNAVAILABLE',
                   'PROCESS_QUERY_OUTPUT_LIMIT', 'PROCESS_QUERY_SHAPE_INVALID', 'PROCESS_ROWS_INVALID'}
        report['status'] = 'LOCAL_DIAGNOSTIC_INCONCLUSIVE'
        report['reason'] = error.args[0] if error.args and error.args[0] in allowed else 'LOCAL_DATA_UNAVAILABLE'
    except Exception:
        # No exception text, provider stderr or raw captured rows escape.
        report['status'] = 'LOCAL_DIAGNOSTIC_INCONCLUSIVE'
    finally:
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        report['limits'] = [
            'A matching explicit --user-data-dir argument and its process/window are observed metadata, not proof of the effective runtime directory or authentication.',
            'Missing switch on a child and missing switch on a browser process are different categories; neither establishes FREE.',
            'No match, unreadable command line, unavailable directory identity or another session remains bounded uncertainty, not a general prohibition on further diagnostics.',
            'Parent links require consistent creation order and session in this snapshot; PID reuse and concurrent changes remain possible.',
            'EnumWindows covers the current context only; WS_VISIBLE is a window style, not proof of unobscured UI.',
            'No browser launch, attach, close, notification, input, lock operation, port inspection or profile-content read occurs.',
            'This diagnostic does not perform the GET/list acceptance or grant permissions for it.',
        ]
    return report


if __name__ == '__main__':
    final = run_profile_diagnostic()
    output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    output.mkdir(parents=True, exist_ok=True)
    (output / 'AP002_PROFILE_PROCESS_WINDOW_DIAGNOSTIC.json').write_text(json.dumps(final, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'status': final['status'], 'safe_to_launch': False, 'browser_actions': 0}))
