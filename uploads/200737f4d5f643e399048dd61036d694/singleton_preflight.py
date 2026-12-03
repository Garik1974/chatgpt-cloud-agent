"""Read-only Chrome process/singleton-directory correlation for one launch decision.

No launch, attach, close, messages, ports, profile contents or lockfile access.
Only Chrome_MessageWindow service names owned by known main Chrome processes are
read. Names, paths, PIDs, HWNDs and process creation timestamps stay in memory.
The positive predicate is new snapshot evidence, never a claim of global FREE.
"""
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import importlib.util
import ntpath
import os
from pathlib import Path
import stat
import sys
import time
from urllib.parse import urlsplit

PRIMITIVES_SHA256 = '5157b20169a74fc7d6a93b86fd01784d520e20b666bb5250fcf7d5c85d82b501'
MAX_WINDOWS = 128
MAX_WINDOW_SECONDS = 5.0
MAX_PREFLIGHT_SECONDS = 40.0
TEXT_CAPACITY = 32768


class _Stop(Exception):
    pass


def _require(ok, reason):
    if not ok:
        raise _Stop(reason)


def _load_primitives():
    path = Path(__file__).with_name('profile_diagnostic.py')
    data = path.read_bytes()
    _require(hashlib.sha256(data).hexdigest() == PRIMITIVES_SHA256,
             'PROFILE_PRIMITIVES_HASH_MISMATCH')
    spec = importlib.util.spec_from_file_location('_ap002_profile_primitives', path)
    _require(spec is not None and spec.loader is not None, 'PRIMITIVES_LOADER_UNAVAILABLE')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _directory_identity(path):
    value = os.stat(path)
    _require(stat.S_ISDIR(value.st_mode) and type(value.st_dev) is int
             and type(value.st_ino) is int and value.st_ino > 0,
             'DIRECTORY_IDENTITY_UNAVAILABLE')
    # This is the device/inode comparison used by os.path.samefile/samestat.
    return value.st_dev, value.st_ino


def _process_snapshot(pd, profile, job_session):
    rows = pd.query_processes()  # Existing bounded CIM query; timeout=12 seconds.
    records, pid_map = pd.classify_rows(rows, profile, job_session)
    by_ref = {r['process_ref']: r for r in records}
    main = {}
    unknown = 0
    for row in rows:
        record = by_ref[pid_map[row['ProcessId']]]
        if record['process_kind'] == 'UNKNOWN' or record['argv_state'] != 'PARSED':
            unknown += 1
        if record['process_kind'] != 'BROWSER_NO_TYPE_SWITCH':
            continue
        created = pd.creation_time(row.get('CreatedUtc'))
        session = row.get('SessionId')
        main[row['ProcessId']] = {
            'created': created.isoformat() if created is not None else None,
            'session': session if type(session) is int else None,
            'same_session': type(session) is int and session == job_session,
            'target_argument': record['explicit_argument_matches_target'] is True,
        }
    return {'main': main, 'unknown_count': unknown, 'process_count': len(records),
            'child_count': sum(r['process_kind'].startswith('CHILD_') for r in records)}


def _message_snapshot(pd, main, target_identity, total_deadline):
    user = ctypes.WinDLL('user32', use_last_error=True)
    find = user.FindWindowExW
    find.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    find.restype = wintypes.HWND
    owner = user.GetWindowThreadProcessId
    owner.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    owner.restype = wintypes.DWORD
    get_text = user.GetWindowTextW
    get_text.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    get_text.restype = ctypes.c_int
    get_class = user.GetClassNameW
    get_class.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    get_class.restype = ctypes.c_int
    deadline = min(total_deadline, time.monotonic() + MAX_WINDOW_SECONDS)
    previous, seen, entries, reasons = None, set(), [], set()
    inspected = 0

    def get_owner(handle):
        pid = wintypes.DWORD()
        tid = int(owner(handle, ctypes.byref(pid)))
        _require(tid > 0 and pid.value > 0, 'WINDOW_OWNER_UNAVAILABLE')
        return int(pid.value), tid

    def check_class(handle):
        buffer = ctypes.create_unicode_buffer(64)
        length = get_class(handle, buffer, len(buffer))
        _require(0 < length < len(buffer) - 1 and buffer.value == 'Chrome_MessageWindow',
                 'WINDOW_CLASS_CHANGED_OR_UNAVAILABLE')

    while inspected < MAX_WINDOWS:
        _require(time.monotonic() < deadline, 'WINDOW_SNAPSHOT_TIME_LIMIT')
        ctypes.set_last_error(0)
        handle = find(wintypes.HWND(-3), previous, 'Chrome_MessageWindow', None)
        if not handle:
            _require(ctypes.get_last_error() == 0, 'WINDOW_LOOKUP_ERROR')
            return {'entries': entries, 'reasons': sorted(reasons),
                    'windows_inspected_count': inspected, 'complete': True}
        _require(handle not in seen, 'WINDOW_ENUMERATION_CHANGED')
        seen.add(handle)
        previous = handle
        inspected += 1
        pid, tid = get_owner(handle)
        if pid not in main:
            continue  # Do not read names owned by children or other applications.
        _require(pid != os.getpid(), 'UNEXPECTED_SELF_OWNED_WINDOW')
        check_class(handle)
        buffer = ctypes.create_unicode_buffer(TEXT_CAPACITY)
        ctypes.set_last_error(0)
        length = get_text(handle, buffer, TEXT_CAPACITY)
        _require(ctypes.get_last_error() == 0, 'SERVICE_WINDOW_NAME_UNAVAILABLE')
        _require(0 <= length < TEXT_CAPACITY - 1, 'SERVICE_WINDOW_NAME_LIMIT')
        _require(get_owner(handle) == (pid, tid), 'WINDOW_OWNER_CHANGED')
        check_class(handle)
        name = buffer.value  # Service-window name, never a page/tab title or output.
        if not name:
            continue  # MessageWindow::Create also makes unnamed service windows.
        if not pd.absolute_local_path(name):
            if ntpath.isabs(name) or ntpath.splitdrive(name)[0]:
                reasons.add('UNSUPPORTED_SINGLETON_DIRECTORY_NAME')
            continue  # Non-directory names are not a ProcessSingleton candidate.
        try:
            identity = _directory_identity(name)
        except (OSError, _Stop):
            reasons.add('SINGLETON_DIRECTORY_IDENTITY_UNAVAILABLE')
            continue
        _require(time.monotonic() < deadline, 'WINDOW_SNAPSHOT_TIME_LIMIT')
        entries.append({'pid': pid, 'hwnd': int(handle), 'thread': tid,
                        'identity': identity, 'matches_target': identity == target_identity})
    raise _Stop('WINDOW_SNAPSHOT_COUNT_LIMIT')


def _evaluate(before, after, first, second, target_before, target_after):
    """Pure decision on private metadata; returns only sanitized fields."""
    reasons = set(first['reasons']) | set(second['reasons'])
    mains = before['main']
    stable_main = mains == after['main']
    stable_target = target_before == target_after
    if not first['complete'] or not second['complete']:
        reasons.add('MESSAGE_WINDOW_SNAPSHOT_INCOMPLETE')
    if before['unknown_count'] or after['unknown_count']:
        reasons.add('UNCLASSIFIED_CHROME_PROCESS')
    if not mains or not after['main']:
        reasons.add('NO_MAIN_BROWSER_POSITIVELY_IDENTIFIED')
    if not stable_main:
        reasons.add('MAIN_PROCESS_SET_OR_IDENTITY_CHANGED')
    if not stable_target:
        reasons.add('TARGET_DIRECTORY_IDENTITY_CHANGED')
    entries = first['entries'] + second['entries']
    if any(e['matches_target'] for e in entries):
        reasons.add('TARGET_SINGLETON_DIRECTORY_OBSERVED')
    if any(m['target_argument'] for m in list(mains.values()) + list(after['main'].values())):
        reasons.add('MAIN_TARGET_PROFILE_ARGUMENT_OBSERVED')
    main_reports = []
    for index, pid in enumerate(sorted(mains)):
        item = mains[pid]
        a = [e for e in first['entries'] if e['pid'] == pid]
        b = [e for e in second['entries'] if e['pid'] == pid]
        session_ok = item['same_session'] and item['session'] is not None
        creation_ok = item['created'] is not None
        if not session_ok:
            reasons.add('MAIN_PROCESS_SESSION_NOT_CORRELATED')
        if not creation_ok:
            reasons.add('MAIN_PROCESS_CREATION_TIME_UNAVAILABLE')
        single = len(a) == len(b) == 1
        stable_window = single and a[0] == b[0]
        if not single:
            reasons.add('MAIN_SINGLETON_DIRECTORY_MISSING_OR_AMBIGUOUS')
        elif not stable_window:
            reasons.add('SINGLETON_WINDOW_OR_DIRECTORY_CHANGED')
        other = single and not a[0]['matches_target'] and not b[0]['matches_target']
        main_reports.append({'browser_ref': 'b' + str(index + 1).zfill(3),
                             'same_session_as_job': session_ok,
                             'creation_time_available': creation_ok,
                             'singleton_candidates_per_snapshot': [len(a), len(b)],
                             'singleton_window_owner_and_directory_stable': stable_window,
                             'singleton_directory_relation': 'OTHER' if other else 'UNCONFIRMED_OR_TARGET'})
    return {'launch_eligible_snapshot': not reasons,
            'status': 'OTHER_SINGLETON_DIRECTORIES_CONFIRMED' if not reasons else 'INCONCLUSIVE_OR_IN_USE',
            'reason': 'ALL_CURRENT_MAIN_BROWSERS_CORRELATED_TO_OTHER_DIRECTORIES' if not reasons else sorted(reasons)[0],
            'reasons': sorted(reasons), 'main_process_identity_stable': stable_main,
            'target_directory_identity_stable': stable_target,
            'main_browser_count_before': len(mains), 'main_browser_count_after': len(after['main']),
            'chrome_process_counts': [before['process_count'], after['process_count']],
            'child_process_counts': [before['child_count'], after['child_count']],
            'main_browsers': main_reports,
            'message_windows_inspected_per_snapshot': [first['windows_inspected_count'], second['windows_inspected_count']]}


def run_singleton_preflight(profile: str):
    """Return a sanitized snapshot basis; this function never starts a browser."""
    report = {'schema': 'viksale-ap002-singleton-directory-correlation/v1',
              'started_at_utc': datetime.now(timezone.utc).isoformat(),
              'launch_eligible_snapshot': False, 'status': 'INCONCLUSIVE',
              'reason': 'NOT_STARTED', 'reasons': [],
              'profile_free_established': False, 'snapshot_is_atomic': False,
              'all_desktops_or_sessions_covered': False, 'lock_acquired': False,
              'browser_actions': 0, 'site_requests': 0,
              'profile_contents_or_locks_accessed': False,
              'page_or_tab_titles_read': False, 'ports_inspected': False,
              'raw_names_paths_pids_hwnds_creation_times_exported': False,
              'explicit_window_messages_sent': False,
              'source_contract': 'Chromium ProcessSingleton named MessageWindow(user_data_dir), current published source; installed build not pinned.'}
    started = time.monotonic()
    deadline = started + MAX_PREFLIGHT_SECONDS
    try:
        _require(sys.platform == 'win32'
                 and os.environ.get('CLOUD_AGENT_STREAM_ID') == 'stream_224b355297'
                 and os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
                 and os.environ.get('CLOUD_AGENT_BRANCH') == 'main'
                 and urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', '')).hostname == 'cc131013.tw1.ru',
                 'SCOPE_MISMATCH')
        sys.dont_write_bytecode = True
        pd = _load_primitives()
        env_profile = os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR', '')
        _require(pd.absolute_local_path(profile) and pd.absolute_local_path(env_profile),
                 'TARGET_PROFILE_PATH_UNAVAILABLE')
        target_before = _directory_identity(profile)
        _require(_directory_identity(env_profile) == target_before, 'TARGET_PROFILE_ENVIRONMENT_MISMATCH')
        session = pd.session_id_for_self()
        _require(type(session) is int, 'JOB_SESSION_UNAVAILABLE')
        before = _process_snapshot(pd, profile, session)
        _require(time.monotonic() < deadline, 'PREFLIGHT_TIME_LIMIT')
        first = _message_snapshot(pd, before['main'], target_before, deadline)
        second = _message_snapshot(pd, before['main'], target_before, deadline)
        after = _process_snapshot(pd, profile, session)
        target_after = _directory_identity(profile)
        _require(time.monotonic() < deadline, 'PREFLIGHT_TIME_LIMIT')
        report.update(_evaluate(before, after, first, second, target_before, target_after))
    except _Stop as error:
        report.update(status='INCONCLUSIVE', reason=str(error), reasons=[str(error)],
                      launch_eligible_snapshot=False)
    except Exception:
        report.update(status='INCONCLUSIVE', reason='LOCAL_METADATA_UNAVAILABLE',
                      reasons=['LOCAL_METADATA_UNAVAILABLE'], launch_eligible_snapshot=False)
    finally:
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        report['limits'] = [
            'Only observed current main chrome.exe processes are correlated; this is not an atomic global profile-free assertion.',
            'A positive result is an immediate basis for at most one separately authorized standard launch using the exact target profile and Chrome native profile locking.',
            'No window, unknown process metadata, missing ownership, other-session main browser, unavailable directory identity, changed snapshots or any target match never enables launch.',
            'Do not remove locks, retry a busy profile, attach to an existing browser, notify it deliberately or terminate existing processes based on this report.',
            'The report expires as a decision basis when its job or immediate launch sequence ends; do not reuse it for a later job.',
        ]
    return report
