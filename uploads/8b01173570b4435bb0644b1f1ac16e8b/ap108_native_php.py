#!/usr/bin/env python3
"""AP108 offline PHP fixture executor for an authorized Windows Cloud Agent job.

No site SDK, deployment, database credentials or live-site call exists here.
Native execution has NOT been performed while preparing this file in scratch.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes as wt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from datetime import datetime, timezone

PHP_VERSION = '8.3.37'
RUNTIME_URL = 'https://downloads.php.net/~windows/releases/archives/php-8.3.37-nts-Win32-vs16-x64.zip'
RUNTIME_SHA256 = '38808a798485e1c0938dfcce7e942131415fc6c7834f83a5a85a4c4edb5539d6'
MAX_RUNTIME_BYTES = 50 * 1024 * 1024
RUNTIME_EXTENSIONS = ('php_pdo_sqlite.dll', 'php_mbstring.dll', 'php_sodium.dll')
REQUIRED_FILES = frozenset((
    'candidate/api/v7/admin-suggest-fields.php',
    'snapshot/api/v7/admin-suggest-fields.php', 'snapshot/api/v7/_lk_common.php',
    'snapshot/lib/VsSuggestFields.php', 'snapshot/lib/Integrations.php',
    'snapshot/lib/providers/Base.php', 'snapshot/lib/providers/PaymentProvider.php',
    'snapshot/lib/providers/DeliveryProvider.php', 'snapshot/lib/dlv/dlv61_catalog.php',
    'snapshot/tests/admin_dashboard/suggest_fields/run.py',
    'snapshot/tests/admin_dashboard/suggest_fields/api_get_contract.php',
    'snapshot/tests/admin_dashboard/suggest_fields/db_adapter_contract.php',
    'snapshot/tests/admin_dashboard/suggest_fields/observed_schema.json',
    'fixtures/api/cases.json', 'tests/api/run.py', 'tests/api/dispatch_fixture.php',
    'tests/package/run_existing.py',
))
STRICT_FILES = frozenset((
    'tests/api/run_strict_pdo.py', 'tests/api/strict_pdo_fixture.php',
    'fixtures/api/strict_pdo_cases.json', 'worker_candidate/api/v7/admin-suggest-fields.php',
))
ROUTING_FILES = frozenset((
    'candidate/index.php', 'candidate/api/v7/suggest-f.php', 'snapshot/index.php',
    'tests/routing/run_routing.py', 'tests/routing/dispatch.php', 'fixtures/routing/cases.json',
))
UNCHANGED_RUNNERS = {
    'tests/api/run.py': '14fca80056be2d804f8659f876cdd4954b3f5683a5df5e4b46a9db80bb60130f',
    'tests/package/run_existing.py': '09c8a95e550d7fe4fd53bea8603e38e19f1eef2860385f1fea653604b1e53a79',
    'snapshot/tests/admin_dashboard/suggest_fields/run.py': '8f29462183e61be3f779e4a39b9f54c49a92741d83c0c24066fb62fd58901904',
}
DISABLED = tuple(sorted(set((
    'exec', 'shell_exec', 'system', 'passthru', 'proc_open', 'popen', 'pcntl_exec',
    'pcntl_fork', 'dl', 'mail', 'mb_send_mail', 'fsockopen', 'pfsockopen',
    'stream_socket_client', 'stream_socket_server', 'stream_socket_accept',
    'stream_socket_pair', 'stream_socket_sendto', 'stream_socket_recvfrom',
    'socket_create', 'socket_create_pair', 'socket_create_listen', 'socket_connect',
    'socket_bind', 'socket_listen', 'socket_accept', 'socket_send', 'socket_sendto',
    'curl_init', 'curl_exec', 'curl_multi_init', 'curl_multi_exec', 'curl_multi_add_handle',
    'ftp_connect', 'ftp_ssl_connect', 'gethostbyname', 'gethostbynamel', 'gethostbyaddr',
    'dns_get_record', 'dns_check_record', 'checkdnsrr', 'getmxrr',
    'symlink', 'link', 'apache_child_terminate', 'virtual',
))))
FORBIDDEN_EXTENSIONS = (
    'ffi', 'com_dotnet', 'curl', 'sockets', 'ftp', 'mysqli', 'pgsql', 'odbc',
    'pdo_mysql', 'pdo_pgsql', 'pdo_odbc', 'pdo_sqlsrv', 'pdo_dblib', 'sqlsrv',
)
API_PROBE = 'echo json_encode(["version"=>PHP_VERSION,"version_id"=>PHP_VERSION_ID,"sqlite"=>class_exists("PDO")&&in_array("sqlite",PDO::getAvailableDrivers(),true),"mbstring"=>extension_loaded("mbstring"),"sodium"=>extension_loaded("sodium"),"tokenizer"=>function_exists("token_get_all"),"ctype"=>function_exists("ctype_digit"),"session"=>function_exists("session_start")]);'


class GateError(Exception):
    pass


def require(ok, code):
    if not ok:
        raise GateError(code)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pin(path):
    data = Path(path).read_bytes()
    return {'bytes': len(data), 'sha256': digest(data)}


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def safe_error(exc):
    result = {'type': type(exc).__name__}
    if isinstance(exc, GateError):
        result['code'] = str(exc)
    if isinstance(exc, urllib.error.HTTPError):
        result['http_status'] = exc.code
    if isinstance(getattr(exc, 'winerror', None), int):
        result['winerror'] = exc.winerror
    return result


def canonical_member(name):
    require(isinstance(name, str) and name and '\\' not in name and '\x00' not in name,
            'invalid_archive_member')
    name = name.removesuffix('/')
    parts = name.split('/')
    require(not name.startswith('/') and all(p not in ('', '.', '..') for p in parts),
            'unsafe_archive_path')
    for part in parts:
        require(not re.search(r'[<>:"|?*\x00-\x1f]', part) and not part.endswith((' ', '.'))
                and not re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', part, re.I),
                'unsafe_windows_name')
    return '/'.join(parts)


def checked_zip(archive, max_entries, max_total, max_file):
    rows, seen, total = [], set(), 0
    require(len(archive.infolist()) <= max_entries, 'archive_entry_limit')
    for item in archive.infolist():
        name = canonical_member(item.filename)
        key = name.casefold()
        require(key not in seen, 'archive_case_collision')
        seen.add(key)
        mode = item.external_attr >> 16
        require(not stat.S_ISLNK(mode) and stat.S_IFMT(mode) in (0, stat.S_IFDIR, stat.S_IFREG),
                'archive_special_file')
        require(not item.flag_bits & 1 and item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                'archive_encoding_unsupported')
        require(item.file_size <= max_file and item.file_size <= max(1, item.compress_size) * 250,
                'archive_file_limit')
        total += item.file_size
        require(total <= max_total, 'archive_expansion_limit')
        rows.append((item, name))
    files = {n.casefold() for i, n in rows if not i.is_dir()}
    for _, name in rows:
        require(not any('/'.join(name.casefold().split('/')[:i]) in files
                        for i in range(1, len(name.split('/')))), 'archive_directory_collision')
    return rows


def child_environment(work, temp):
    # Only OS locations cross the boundary; no Cloud, proxy, DB or integration variables.
    system = Path(os.environ['SystemRoot']).resolve()
    require(system.is_dir() and system.drive and not str(system).startswith('\\\\'), 'system_root_invalid')
    return {
        'SystemRoot': str(system), 'WINDIR': str(system),
        'PATH': str(system / 'System32'), 'TEMP': str(temp), 'TMP': str(temp), 'TMPDIR': str(temp),
        'USERPROFILE': str(temp), 'APPDATA': str(temp), 'LOCALAPPDATA': str(temp),
        'PHP_INI_SCAN_DIR': str(work / 'empty-ini'), 'PHPRC': str(work / 'empty-ini'),
        'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'TZ': 'UTC',
    }


def private_directory():
    """Create an NTFS directory atomically with protected current-user/SYSTEM DACL."""
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    a = ctypes.WinDLL('advapi32', use_last_error=True)
    k.GetCurrentProcess.restype = wt.HANDLE
    k.CloseHandle.argtypes = [wt.HANDLE]
    k.LocalFree.argtypes = [ctypes.c_void_p]
    a.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE)]
    a.GetTokenInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
    a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.LPWSTR)]
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wt.DWORD)]
    class SA(ctypes.Structure):
        _fields_ = [('nLength', wt.DWORD), ('lpSecurityDescriptor', ctypes.c_void_p), ('bInheritHandle', wt.BOOL)]
    k.CreateDirectoryW.argtypes = [wt.LPCWSTR, ctypes.POINTER(SA)]
    token, sid_text, sd = wt.HANDLE(), wt.LPWSTR(), ctypes.c_void_p()
    parent = Path(tempfile.gettempdir()).resolve()
    require(parent.is_dir() and parent.drive and not str(parent).startswith('\\\\')
            and ';' not in str(parent), 'private_temp_parent_invalid')
    target = parent / ('ap108-native-' + uuid.uuid4().hex)
    try:
        require(a.OpenProcessToken(k.GetCurrentProcess(), 0x0008, ctypes.byref(token)), 'token_open_failed')
        size = wt.DWORD()
        a.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))
        require(0 < size.value < 65536, 'token_info_size_invalid')
        buf = ctypes.create_string_buffer(size.value)
        require(a.GetTokenInformation(token, 1, buf, size, ctypes.byref(size)), 'token_info_failed')
        sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
        require(a.ConvertSidToStringSidW(sid, ctypes.byref(sid_text)), 'sid_conversion_failed')
        sddl = 'D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;' + sid_text.value + ')'
        require(a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None),
                'private_dacl_failed')
        sa = SA(ctypes.sizeof(SA), sd, False)
        require(k.CreateDirectoryW(str(target), ctypes.byref(sa)), 'private_directory_create_failed')
        return target
    finally:
        if sd.value:
            k.LocalFree(sd)
        if sid_text:
            k.LocalFree(sid_text)
        if token.value:
            k.CloseHandle(token)


def run_bounded(command, cwd, env, control, timeout, limit=2 * 1024 * 1024):
    """Start suspended, assign a kill-on-close Job Object, then resume.

    Descendant Python/PHP processes inherit the job. Assignment failure is a stop,
    never a fallback to an unbounded process. Standard handles are explicitly scoped.
    """
    import msvcrt
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    SIZE_T = ctypes.c_size_t
    class BASIC(ctypes.Structure):
        _fields_ = [('per_process', ctypes.c_int64), ('per_job', ctypes.c_int64), ('flags', wt.DWORD),
                    ('min_ws', SIZE_T), ('max_ws', SIZE_T), ('active', wt.DWORD), ('affinity', SIZE_T),
                    ('priority', wt.DWORD), ('scheduling', wt.DWORD)]
    class IO(ctypes.Structure):
        _fields_ = [(x, ctypes.c_uint64) for x in ('read_ops', 'write_ops', 'other_ops', 'read_bytes', 'write_bytes', 'other_bytes')]
    class LIMITS(ctypes.Structure):
        _fields_ = [('basic', BASIC), ('io', IO), ('process_memory', SIZE_T), ('job_memory', SIZE_T),
                    ('peak_process', SIZE_T), ('peak_job', SIZE_T)]
    class STARTUP(ctypes.Structure):
        _fields_ = [('cb', wt.DWORD), ('reserved', wt.LPWSTR), ('desktop', wt.LPWSTR), ('title', wt.LPWSTR),
                    ('x', wt.DWORD), ('y', wt.DWORD), ('xsize', wt.DWORD), ('ysize', wt.DWORD),
                    ('xchars', wt.DWORD), ('ychars', wt.DWORD), ('fill', wt.DWORD), ('flags', wt.DWORD),
                    ('show', wt.WORD), ('reserved2_size', wt.WORD), ('reserved2', ctypes.c_void_p),
                    ('stdin', wt.HANDLE), ('stdout', wt.HANDLE), ('stderr', wt.HANDLE)]
    class STARTUP_EX(ctypes.Structure):
        _fields_ = [('startup', STARTUP), ('attributes', ctypes.c_void_p)]
    class PI(ctypes.Structure):
        _fields_ = [('process', wt.HANDLE), ('thread', wt.HANDLE), ('pid', wt.DWORD), ('tid', wt.DWORD)]
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wt.LPCWSTR]
    k.CreateJobObjectW.restype = wt.HANDLE
    k.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
    k.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
    k.TerminateJobObject.argtypes = [wt.HANDLE, wt.UINT]
    k.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
    k.CloseHandle.argtypes = [wt.HANDLE]
    k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    k.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
    k.ResumeThread.argtypes = [wt.HANDLE]
    k.ResumeThread.restype = wt.DWORD
    k.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wt.DWORD, wt.DWORD, ctypes.POINTER(SIZE_T)]
    k.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wt.DWORD, SIZE_T, ctypes.c_void_p, SIZE_T, ctypes.c_void_p, ctypes.c_void_p]
    k.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    k.CreateProcessW.argtypes = [wt.LPCWSTR, wt.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wt.BOOL,
                                wt.DWORD, ctypes.c_void_p, wt.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(PI)]
    k.SetErrorMode.argtypes = [wt.UINT]
    k.SetErrorMode.restype = wt.UINT
    identifier = uuid.uuid4().hex
    out_path, err_path = control / (identifier + '.out'), control / (identifier + '.err')
    job = k.CreateJobObjectW(None, None)
    require(job, 'process_job_create_failed')
    info = LIMITS()
    info.basic.flags = 0x2000 | 0x400 | 0x8 | 0x100 | 0x200
    info.basic.active = 24
    info.process_memory, info.job_memory = 384 * 1024 * 1024, 1536 * 1024 * 1024
    pi, attributes, attributes_ready, started = PI(), None, False, False
    previous_mode = k.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    result = {'status': 'NOT_RUN'}
    try:
        require(k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)), 'process_job_limits_failed')
        with open(os.devnull, 'rb') as stdin, out_path.open('xb') as stdout, err_path.open('xb') as stderr:
            handles = [msvcrt.get_osfhandle(f.fileno()) for f in (stdin, stdout, stderr)]
            for handle in handles:
                os.set_handle_inheritable(handle, True)
            try:
                size = SIZE_T()
                k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
                require(0 < size.value < 65536, 'process_attribute_size_invalid')
                attributes = ctypes.create_string_buffer(size.value)
                require(k.InitializeProcThreadAttributeList(attributes, 1, 0, ctypes.byref(size)), 'process_attribute_init_failed')
                attributes_ready = True
                handle_array = (wt.HANDLE * len(handles))(*handles)
                require(k.UpdateProcThreadAttribute(attributes, 0, 0x00020002, handle_array,
                                                    ctypes.sizeof(handle_array), None, None), 'process_handle_scope_failed')
                si = STARTUP_EX()
                si.startup.cb, si.startup.flags = ctypes.sizeof(si), 0x100
                si.startup.stdin, si.startup.stdout, si.startup.stderr = handles
                si.attributes = ctypes.cast(attributes, ctypes.c_void_p)
                environment = ctypes.create_unicode_buffer('\0'.join(k + '=' + v for k, v in sorted(env.items(), key=lambda x: x[0].casefold())) + '\0\0')
                line = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(x) for x in command]))
                flags = 0x4 | 0x400 | 0x80000 | 0x08000000
                require(k.CreateProcessW(str(command[0]), line, None, None, True, flags, environment,
                                         str(cwd), ctypes.byref(si), ctypes.byref(pi)), 'process_create_failed')
                require(k.AssignProcessToJobObject(job, pi.process), 'process_job_assignment_failed')
                require(k.ResumeThread(pi.thread) != 0xffffffff, 'process_resume_failed')
                started = True
            finally:
                for handle in handles:
                    os.set_handle_inheritable(handle, False)
            end = time.monotonic() + timeout
            stop = None
            while True:
                wait = k.WaitForSingleObject(pi.process, 50)
                require(wait in (0, 258), 'process_wait_failed')
                if max(out_path.stat().st_size, err_path.stat().st_size) > limit:
                    stop = 'output_limit'; break
                if wait == 0:
                    break
                if time.monotonic() > end:
                    stop = 'timeout'; break
            if stop:
                k.TerminateJobObject(job, 124)
                k.WaitForSingleObject(pi.process, 5000)
                result.update(status='FAILED', reason=stop)
            else:
                code = wt.DWORD()
                require(k.GetExitCodeProcess(pi.process, ctypes.byref(code)), 'process_exit_query_failed')
                result.update(status='COMPLETED', returncode=code.value)
            # Kill any lingering descendants even if the top-level runner has exited.
            k.TerminateJobObject(job, 124)
        raw_out = out_path.read_bytes()
        raw_err = err_path.read_bytes()
        result.update(stdout_bytes=len(raw_out), stderr_bytes=len(raw_err))
        require(len(raw_out) <= limit and len(raw_err) <= limit, 'process_output_limit')
        return result, raw_out, raw_err
    finally:
        if pi.process:
            if not started:
                k.TerminateProcess(pi.process, 124)
            k.TerminateJobObject(job, 124)
            k.WaitForSingleObject(pi.process, 5000)
        if pi.thread:
            k.CloseHandle(pi.thread)
        if pi.process:
            k.CloseHandle(pi.process)
        if attributes_ready:
            k.DeleteProcThreadAttributeList(attributes)
        k.CloseHandle(job)
        k.SetErrorMode(previous_mode)
        for path in (out_path, err_path):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                # A terminated descendant may be closing its inherited handle.
                # The outer cleanup retries and refuses PASS if any file remains.
                pass


class PinnedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        self.count = 0

    def redirect_request(self, req, fp, code, msg, headers, url):
        self.count += 1
        parsed = urllib.parse.urlsplit(url)
        require(self.count <= 3 and parsed.scheme == 'https' and parsed.netloc == 'downloads.php.net'
                and not parsed.query and not parsed.fragment
                and parsed.path.endswith('/' + RUNTIME_URL.rsplit('/', 1)[1]), 'runtime_redirect_rejected')
        return super().redirect_request(req, fp, code, msg, headers, url)


def obtain_runtime_archive(work, supplied, allow_download):
    if supplied:
        require(0 < supplied.stat().st_size <= MAX_RUNTIME_BYTES, 'runtime_archive_size_invalid')
        data = supplied.read_bytes()
        require(digest(data) == RUNTIME_SHA256, 'runtime_archive_hash_mismatch')
        target = work / 'runtime.zip'
        target.write_bytes(data)
        return target
    require(allow_download, 'pinned_runtime_not_supplied_download_not_authorized')
    target = work / 'runtime.zip'
    # No proxy credentials or authenticated handlers. Failure stops; no mirror fallback.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), PinnedRedirect())
    request = urllib.request.Request(RUNTIME_URL, headers={'Accept-Encoding': 'identity', 'User-Agent': 'AP108-Offline-PHP/1'})
    size, hasher, deadline = 0, hashlib.sha256(), time.monotonic() + 150
    with opener.open(request, timeout=20) as response, target.open('xb') as destination:
        require(response.status == 200, 'runtime_http_status')
        declared = response.headers.get('Content-Length')
        require(declared is None or (declared.isdigit() and 0 < int(declared) <= MAX_RUNTIME_BYTES),
                'runtime_content_length_invalid')
        require(response.headers.get('Content-Encoding', 'identity').lower() in ('', 'identity'),
                'runtime_encoding_invalid')
        for block in iter(lambda: response.read(1024 * 1024), b''):
            size += len(block)
            require(size <= MAX_RUNTIME_BYTES and time.monotonic() <= deadline, 'runtime_download_limit')
            hasher.update(block); destination.write(block)
    require((declared is None or size == int(declared)) and size > 0, 'runtime_download_incomplete')
    require(hasher.hexdigest() == RUNTIME_SHA256, 'runtime_archive_hash_mismatch')
    return target


def pe_imports(data):
    """Read normal/delay import names from the already hash-verified x64 PE bytes."""
    require(len(data) >= 64 and data[:2] == b'MZ', 'runtime_pe_header_invalid')
    pe = struct.unpack_from('<I', data, 60)[0]
    require(pe + 24 <= len(data) and data[pe:pe + 4] == b'PE\0\0', 'runtime_pe_signature_invalid')
    machine, sections = struct.unpack_from('<HH', data, pe + 4)
    optional_size = struct.unpack_from('<H', data, pe + 20)[0]
    opt = pe + 24
    require(machine == 0x8664 and sections <= 96 and optional_size >= 240
            and opt + optional_size + sections * 40 <= len(data)
            and struct.unpack_from('<H', data, opt)[0] == 0x20b, 'runtime_pe_architecture_invalid')
    image_base = struct.unpack_from('<Q', data, opt + 24)[0]
    ranges = []
    for index in range(sections):
        section = opt + optional_size + 40 * index
        virtual_size, rva, raw_size, raw = struct.unpack_from('<IIII', data, section + 8)
        ranges.append((rva, max(virtual_size, raw_size), raw, raw_size))

    def offset(rva, width=1):
        for start, size, raw, raw_size in ranges:
            if start <= rva and rva - start + width <= size:
                require(rva - start + width <= raw_size and raw + rva - start + width <= len(data),
                        'runtime_pe_rva_invalid')
                return raw + rva - start
        raise GateError('runtime_pe_rva_missing')

    imports = set()
    for directory, width, field in ((1, 20, 12), (13, 32, 4)):
        rva, length = struct.unpack_from('<II', data, opt + 112 + directory * 8)
        if not rva:
            continue
        require(0 < length <= 1024 * 1024, 'runtime_pe_import_size_invalid')
        for i in range(512):
            pos = offset(rva + i * width, width)
            row = data[pos:pos + width]
            if not any(row):
                break
            name_rva = struct.unpack_from('<I', row, field)[0]
            if directory == 13 and not struct.unpack_from('<I', row)[0] & 1:
                name_rva -= image_base
            name_pos = offset(name_rva)
            end = data.find(b'\0', name_pos, name_pos + 256)
            require(end > name_pos, 'runtime_pe_import_name_invalid')
            name = data[name_pos:end].decode('ascii').lower()
            require(re.fullmatch(r'[a-z0-9_.-]+\.dll', name), 'runtime_pe_import_path_invalid')
            imports.add(name)
        else:
            raise GateError('runtime_pe_import_count_limit')
    return imports


def extract_runtime(archive_path, work):
    runtime = work / 'php-runtime'
    runtime.mkdir()
    with zipfile.ZipFile(archive_path) as archive:
        entries = checked_zip(archive, 512, 256 * 1024 * 1024, 96 * 1024 * 1024)
        by_lower = {name.casefold(): (item, name) for item, name in entries if not item.is_dir()}
        pending = ['php.exe', 'php8.dll'] + ['ext/' + name for name in RUNTIME_EXTENSIONS]
        selected, external = {}, set()
        while pending:
            key = pending.pop()
            if key in selected:
                continue
            require(key in by_lower, 'runtime_required_file_missing')
            item, name = by_lower[key]
            data = archive.read(item)
            selected[key] = (name, data)
            for dependency in pe_imports(data):
                if dependency in by_lower:
                    require('/' not in by_lower[dependency][1] and dependency.endswith('.dll'),
                            'runtime_dependency_scope_invalid')
                    pending.append(dependency)
                else:
                    external.add(dependency)
        records = []
        for name, data in sorted(selected.values()):
            path = runtime / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            records.append({'path': name, 'bytes': len(data), 'sha256': digest(data)})
    return runtime / 'php.exe', [str(runtime / 'ext' / name) for name in RUNTIME_EXTENSIONS], {
        'kind': 'official_pinned_portable', 'expected_version': PHP_VERSION,
        'archive': {'sha256': RUNTIME_SHA256, 'bytes': archive_path.stat().st_size},
        'files': records, 'system_dependency_names': sorted(external),
        'extraction_policy': 'php.exe/php8.dll/three explicit extensions plus recursive root DLL PE imports only',
    }


def php_options(config):
    run_root = Path(config['run_root'])
    settings = {
        'display_errors': '1', 'display_startup_errors': '1', 'log_errors': '0', 'html_errors': '0',
        'allow_url_fopen': '0', 'allow_url_include': '0', 'enable_dl': '0',
        'auto_prepend_file': '', 'auto_append_file': '', 'doc_root': '', 'include_path': '.',
        'open_basedir': str(run_root), 'sys_temp_dir': str(run_root / 'temp'),
        'session.save_path': str(run_root / 'temp'), 'session.use_cookies': '0',
        'memory_limit': '128M', 'max_execution_time': '20', 'max_input_time': '20',
        'default_socket_timeout': '1', 'date.timezone': 'UTC', 'ffi.enable': '0',
        'disable_functions': ','.join(DISABLED), 'disable_classes': 'FFI,COM,DOTNET',
        'zend.exception_ignore_args': '1', 'opcache.enable_cli': '0',
    }
    args = [config['php'], '-n']
    for extension in config['extensions']:
        args.extend(['-d', 'extension=' + extension])
    for key, value in settings.items():
        args.extend(['-d', key + '=' + value])
    return args


def security_probe():
    disabled = json.dumps(DISABLED)
    forbidden = json.dumps(FORBIDDEN_EXTENSIONS)
    return (' $d=json_decode(' + json.dumps(disabled) + ',true);$x=json_decode(' + json.dumps(forbidden) + ',true);'
            '$off=true;foreach($d as $f){if(function_exists($f))$off=false;}'
            '$clean=true;foreach($x as $e){if(extension_loaded($e))$clean=false;}'
            '$sqlite=false;try{$p=new PDO("sqlite::memory:");$sqlite=(int)$p->query("SELECT 42")->fetchColumn()===42;}catch(Throwable $e){}'
            '$r=["version"=>PHP_VERSION,"version_id"=>PHP_VERSION_ID,"sqlite"=>$sqlite,'
            '"drivers"=>class_exists("PDO")?PDO::getAvailableDrivers():[],'
            '"mbstring"=>extension_loaded("mbstring"),"sodium"=>extension_loaded("sodium"),'
            '"tokenizer"=>function_exists("token_get_all"),"ctype"=>function_exists("ctype_digit"),'
            '"session"=>function_exists("session_start"),"disabled_functions_verified"=>$off,'
            '"network_extensions_absent"=>$clean,"ini_ignored"=>php_ini_loaded_file()===false,'
            '"ini_scan_empty"=>php_ini_scanned_files()===false,'
            '"urls_disabled"=>!ini_get("allow_url_fopen")&&!ini_get("allow_url_include"),'
            '"dl_disabled"=>!ini_get("enable_dl"),"basedir_matches"=>realpath(ini_get("open_basedir"))===realpath(getcwd()),'
            '"temp_inside"=>str_starts_with(realpath(sys_get_temp_dir()),realpath(getcwd()).DIRECTORY_SEPARATOR)];echo json_encode($r);')


def probe_runtime(config, work):
    result, out, err = run_bounded(php_options(config) + ['-r', security_probe()],
                                  Path(config['run_root']), child_environment(work, Path(config['run_root']) / 'temp'),
                                  work / 'control', 18, 256 * 1024)
    capability = {}
    if result.get('returncode') == 0 and not err:
        try:
            capability = json.loads(out)
        except (ValueError, UnicodeError):
            pass
    required = ('sqlite', 'mbstring', 'sodium', 'tokenizer', 'ctype', 'session', 'disabled_functions_verified',
                'network_extensions_absent', 'ini_ignored', 'ini_scan_empty', 'urls_disabled', 'dl_disabled',
                'basedir_matches', 'temp_inside')
    valid = (isinstance(capability, dict) and 80000 <= capability.get('version_id', 0) < 90000
             and capability.get('drivers') == ['sqlite'] and all(capability.get(k) is True for k in required))
    return valid, {'process': result, 'capabilities': capability, 'passed': valid}


def guarded_php(config_path, arguments):
    config = json.loads(Path(config_path).read_text(encoding='utf-8'))
    work, package = Path(config['work']), Path(config['package'])
    # The actual API runner supplies these three -d settings. Discard only these
    # whitelisted settings and enforce the stronger fixed policy in php_options.
    while arguments[:1] == ['-d']:
        require(len(arguments) >= 2 and arguments[1].split('=', 1)[0] in
                ('allow_url_fopen', 'allow_url_include', 'disable_functions'), 'caller_ini_override_rejected')
        arguments = arguments[2:]
    require(arguments, 'php_arguments_empty')
    if arguments[0] == '-r':
        require(arguments == ['-r', API_PROBE], 'php_inline_code_rejected')
        timeout = 15
    elif arguments[0] == '-l':
        require(len(arguments) == 2, 'php_lint_arguments_invalid')
        file = Path(arguments[1]).resolve()
        allowed = {package / p for p in (
            'candidate/api/v7/admin-suggest-fields.php', 'snapshot/lib/VsSuggestFields.php',
            'tests/api/dispatch_fixture.php', 'snapshot/lib/Integrations.php',
            'snapshot/tests/admin_dashboard/suggest_fields/api_get_contract.php',
            'snapshot/tests/admin_dashboard/suggest_fields/db_adapter_contract.php',
        )}
        if config.get('strict_case_ids'):
            allowed.add(package / 'tests/api/strict_pdo_fixture.php')
        if config.get('routing_case_ids'):
            allowed.update(package / p for p in ('candidate/index.php', 'candidate/api/v7/suggest-f.php',
                                                 'tests/routing/dispatch.php'))
        require(file in allowed and file.is_file(), 'php_lint_path_rejected')
        timeout = 15
    else:
        file = Path(arguments[0]).resolve()
        if file == package / 'tests/api/dispatch_fixture.php':
            require(len(arguments) == 3 and Path(arguments[1]).resolve() in (package / 'candidate', package / 'snapshot')
                    and arguments[2] in config['case_ids'], 'php_api_fixture_arguments_rejected')
        elif config.get('strict_case_ids') and file == package / 'tests/api/strict_pdo_fixture.php':
            require(len(arguments) == 3 and Path(arguments[1]).resolve() in (package / 'candidate', package / 'worker_candidate')
                    and arguments[2] in config['strict_case_ids'], 'php_strict_fixture_arguments_rejected')
        elif config.get('routing_case_ids') and file == package / 'tests/routing/dispatch.php':
            require(len(arguments) == 3 and Path(arguments[1]).resolve() in (package / 'candidate', package / 'snapshot')
                    and arguments[2] in config['routing_case_ids'], 'php_routing_fixture_arguments_rejected')
        elif file == package / 'snapshot/tests/admin_dashboard/suggest_fields/api_get_contract.php':
            require(len(arguments) == 5 and Path(arguments[1]).resolve() == package / 'snapshot'
                    and Path(arguments[2]).resolve() == package / 'snapshot', 'php_existing_fixture_arguments_rejected')
            overlay = Path(arguments[3]).resolve()
            require(overlay.is_relative_to(package / 'tests/.tmp') and overlay.name == 'module',
                    'php_existing_overlay_rejected')
            require(arguments[4] in ('owner', 'admin', 'moderator', 'support', 'feature_off', 'anonymous',
                                    'twofa_required', 'gate_required', 'invalid_action', 'post_csrf', 'key_owner_guard'),
                    'php_existing_case_rejected')
        elif file == package / 'snapshot/tests/admin_dashboard/suggest_fields/db_adapter_contract.php':
            require(len(arguments) == 3 and Path(arguments[1]).resolve() == package / 'snapshot/lib/Integrations.php'
                    and arguments[2] in ('legacy_class', 'legacy_global', 'modern_db', 'invalid_global',
                                         'missing_adapter', 'invalid_db', 'db_error'), 'php_adapter_arguments_rejected')
        else:
            raise GateError('php_script_rejected')
        timeout = 25
    result, out, err = run_bounded(php_options(config) + arguments, Path(config['run_root']),
                                  child_environment(work, Path(config['run_root']) / 'temp'), work / 'control',
                                  timeout, 512 * 1024)
    if result.get('status') != 'COMPLETED':
        return 124
    sys.stdout.buffer.write(out)
    sys.stderr.buffer.write(err)
    return 0 if result.get('returncode') == 0 else 1


def prepare_package(args, work):
    manifest_bytes = args.manifest.read_bytes()
    require(len(manifest_bytes) <= 128 * 1024 and digest(manifest_bytes) == args.manifest_sha256,
            'input_manifest_hash_mismatch')
    manifest = json.loads(manifest_bytes)
    records = manifest.get('files', {})
    allowed_files = REQUIRED_FILES | (STRICT_FILES if args.include_strict_pdo else frozenset())
    allowed_files |= ROUTING_FILES if args.include_routing else frozenset()
    require(manifest.get('schema') == 'ap108-native-input/v1' and set(records) == allowed_files,
            'input_manifest_scope_mismatch')
    for path, record in records.items():
        require(canonical_member(path) == path and isinstance(record, dict)
                and re.fullmatch(r'[0-9a-f]{64}', record.get('sha256', ''))
                and isinstance(record.get('bytes'), int) and 0 < record['bytes'] <= 2 * 1024 * 1024,
                'input_manifest_entry_invalid')
    for path, expected in UNCHANGED_RUNNERS.items():
        require(records[path]['sha256'] == expected, 'unchanged_runner_pin_mismatch')
    require(args.package_zip.stat().st_size <= 8 * 1024 * 1024, 'input_zip_too_large')
    package_bytes = args.package_zip.read_bytes()
    require(digest(package_bytes) == args.package_sha256, 'input_zip_hash_mismatch')
    package = work / 'run/package'
    package.mkdir()
    with zipfile.ZipFile(args.package_zip) as archive:
        rows = checked_zip(archive, 128, 16 * 1024 * 1024, 2 * 1024 * 1024)
        require({n for i, n in rows if not i.is_dir()} == allowed_files, 'input_zip_scope_mismatch')
        for item, name in rows:
            if item.is_dir():
                require(any(p.startswith(name + '/') for p in allowed_files), 'input_extra_directory')
                continue
            data = archive.read(item)
            require({'bytes': len(data), 'sha256': digest(data)} == records[name], 'input_file_pin_mismatch')
            target = package / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return package, manifest


def matrix_cases(package, path):
    matrix = json.loads((package / path).read_text(encoding='utf-8'))
    cases = matrix['cases']
    require(isinstance(cases, list) and 0 < len(cases) <= 256 and
            all(isinstance(c.get('id'), str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', c['id']) for c in cases),
            'input_matrix_invalid')
    require(len({c['id'] for c in cases}) == len(cases), 'input_duplicate_case_id')
    return cases


def validate_context(args):
    require(os.name == 'nt' and struct.calcsize('P') == 8, 'windows_x64_required')
    expected = {
        'CLOUD_AGENT_STREAM_ID': 'stream_224b355297',
        'CLOUD_AGENT_REPOSITORY': 'Garik1974/chatgpt-cloud-agent',
        'CLOUD_AGENT_BRANCH': 'main', 'CLOUD_AGENT_SITE_URL': 'https://cc131013.tw1.ru',
    }
    require(all(os.environ.get(k, '').rstrip('/') == v for k, v in expected.items()), 'cloud_job_context_mismatch')
    input_root = Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve()
    output_root = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    require(input_root.is_dir() and output_root.is_dir() and input_root != output_root, 'cloud_directories_invalid')
    for path in (args.package_zip, args.manifest, args.runtime_archive):
        if path:
            require(path.resolve().is_relative_to(input_root) and path.is_file() and not path.is_symlink(),
                    'input_outside_job_inputs')
    require(args.output_dir.resolve().is_relative_to(output_root), 'output_outside_job_outputs')
    require(not args.output_dir.exists(), 'output_directory_already_exists')
    require(all(re.fullmatch(r'[0-9a-f]{64}', value) for value in (args.package_sha256, args.manifest_sha256)),
            'input_pin_invalid')
    identifier = os.environ.get('CLOUD_AGENT_JOB_ID', '')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', identifier) is not None, 'cloud_job_id_invalid')
    return identifier


def verify_report_sources(result, manifest, mode):
    rows = result.get('sources', [])
    if mode in ('api', 'strict_pdo', 'routing'):
        expected = ['candidate/api/v7/admin-suggest-fields.php', 'snapshot/lib/VsSuggestFields.php',
                    'snapshot/api/v7/_lk_common.php', 'fixtures/api/cases.json', 'tests/api/dispatch_fixture.php']
        if mode == 'strict_pdo':
            expected = ['candidate/api/v7/admin-suggest-fields.php', 'snapshot/lib/VsSuggestFields.php',
                        'snapshot/api/v7/_lk_common.php', 'snapshot/lib/Integrations.php',
                        'fixtures/api/strict_pdo_cases.json', 'tests/api/strict_pdo_fixture.php']
        if mode == 'routing':
            expected = ['candidate/index.php', 'candidate/api/v7/suggest-f.php', 'snapshot/index.php',
                        'snapshot/api/v7/_lk_common.php', 'snapshot/lib/VsSuggestFields.php',
                        'tests/routing/dispatch.php', 'fixtures/routing/cases.json']
        mapping = {path: path for path in expected}
    else:
        mapping = {'api/v7/admin-suggest-fields.php': 'candidate/api/v7/admin-suggest-fields.php',
                   'lib/VsSuggestFields.php': 'snapshot/lib/VsSuggestFields.php',
                   'lib/Integrations.php': 'snapshot/lib/Integrations.php'}
    if not isinstance(rows, list) or len(rows) != len(mapping):
        return False
    seen = set()
    for row in rows:
        path = row.get('path', '').replace('\\', '/')
        if path not in mapping or path in seen:
            return False
        seen.add(path)
        if {'sha256': row.get('sha256'), 'bytes': row.get('bytes')} != manifest['files'][mapping[path]]:
            return False
    return seen == set(mapping)


def report_valid(result, process, manifest, cases, mode):
    checks = result.get('checks', [])
    if (process.get('returncode') != 0 or not isinstance(checks, list) or not checks
            or not all(isinstance(c, dict) and c.get('passed') is True for c in checks)
            or not verify_report_sources(result, manifest, mode)):
        return False
    if mode in ('api', 'strict_pdo', 'routing'):
        baseline = [c for c in cases if 'baseline_expected' in c]
        count = 3 + sum(3 + len(c['expected']) for c in cases) + sum(2 + len(c['baseline_expected']) for c in baseline)
        schema = 'ap108-native-api-results/v1' if mode == 'api' else 'ap108-strict-pdo-regression/v1'
        if mode == 'routing':
            count = 3 + sum(4 + len(c['expected']) for c in cases) + sum(4 + len(c['baseline_expected']) for c in baseline)
            schema = 'ap108-public-routing-results/v1'
        return (result.get('schema') == schema and result.get('status') == 'PASSED'
                and result.get('candidate_cases_declared') == len(cases)
                and result.get('baseline_cases_declared') == len(baseline)
                and result.get('executed_cases') == len(cases) + len(baseline)
                and result.get('failed') == 0 and result.get('passed') == len(checks) == count)
    return (result.get('schema') == 'viksale-suggest-fields-contracts/v1' and result.get('status') == 'passed'
            and result.get('passed') == result.get('total') == len(checks) == 43 and result.get('syntax_checks') == 3)


def scrub_paths(value, work):
    if isinstance(value, dict):
        return {k: scrub_paths(v, work) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub_paths(v, work) for v in value]
    if isinstance(value, str):
        for prefix, replacement in ((str(work), '<private-work>'),
                                    (str(Path(sys.executable)), '<python-executable>')):
            # The unchanged existing runner embeds a JSON-encoded command array
            # inside its result, so both raw and JSON-escaped paths must be scrubbed.
            for variant in (json.dumps(prefix)[1:-1], prefix.replace('\\', '/'), prefix):
                value = value.replace(variant, replacement)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package-zip', type=Path, required=True)
    parser.add_argument('--package-sha256', required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--runtime-archive', type=Path)
    parser.add_argument('--allow-runtime-download', action='store_true')
    parser.add_argument('--prefer-installed-php', action='store_true')
    parser.add_argument('--include-strict-pdo', action='store_true',
                        help='Require the four separately reviewed strict-PDO files and execute their real native runner')
    parser.add_argument('--include-routing', action='store_true',
                        help='Require the six separately reviewed public-routing files and execute their real native runner')
    args = parser.parse_args()
    report = {'schema': 'ap108-isolated-native-php/v1', 'status': 'NOT_RUN', 'started_at_utc': stamp(),
              'native_tests_status': 'NOT_RUN', 'site_calls': 0, 'site_writes': 0, 'direct_site_db_operations': 0,
              'input_package_sha256': args.package_sha256, 'input_manifest_sha256': args.manifest_sha256,
              'runtime_attempts': [], 'suites': {}, 'cleanup': {},
              'scope': 'Only immutable received Python runners and synthetic local PHP/SQLite fixtures; no live acceptance'}
    work, output_ready, exit_code = None, False, 3
    try:
        report['job_id'] = validate_context(args)
        args.output_dir.mkdir(parents=True)
        output_ready = True
        work = private_directory()
        for path in ('control', 'run', 'run/temp', 'empty-ini'):
            (work / path).mkdir()
        package, manifest = prepare_package(args, work)
        cases = matrix_cases(package, 'fixtures/api/cases.json')
        strict_cases = matrix_cases(package, 'fixtures/api/strict_pdo_cases.json') if args.include_strict_pdo else []
        routing_cases = matrix_cases(package, 'fixtures/routing/cases.json') if args.include_routing else []
        report['input_files'] = manifest['files']
        report['expected_candidate_cases'] = len(cases)
        report['expected_baseline_cases'] = sum('baseline_expected' in c for c in cases)
        config = {'work': str(work), 'run_root': str(work / 'run'), 'package': str(package),
                  'case_ids': [c['id'] for c in cases], 'strict_case_ids': [c['id'] for c in strict_cases], 'extensions': []}
        config['routing_case_ids'] = [c['id'] for c in routing_cases]
        if strict_cases:
            report['expected_strict_candidate_cases'] = len(strict_cases)
            report['expected_strict_baseline_cases'] = sum('baseline_expected' in c for c in strict_cases)
        if routing_cases:
            report['expected_routing_candidate_cases'] = len(routing_cases)
            report['expected_routing_baseline_cases'] = sum('baseline_expected' in c for c in routing_cases)
        valid = False
        if args.prefer_installed_php:
            installed = shutil.which('php.exe')
            if installed:
                exe = Path(installed).resolve()
                require(exe.is_file() and not str(exe).startswith('\\\\'), 'installed_php_path_invalid')
                config['php'] = str(exe)
                valid, probe = probe_runtime(config, work)
                report['runtime_attempts'].append({'kind': 'installed_path_php_without_ini', 'exe': pin(exe), **probe})
                if valid:
                    report['runtime'] = {'kind': 'installed_path_php_without_ini', 'exe': pin(exe), 'capabilities': probe['capabilities']}
        if not valid:
            archive = obtain_runtime_archive(work, args.runtime_archive, args.allow_runtime_download)
            exe, extensions, runtime = extract_runtime(archive, work)
            config.update(php=str(exe), extensions=extensions)
            valid, probe = probe_runtime(config, work)
            valid = valid and probe['capabilities'].get('version') == PHP_VERSION
            report['runtime_attempts'].append({'kind': 'official_pinned_portable', **probe})
            require(valid, 'required_isolated_php_capabilities_unavailable')
            report['runtime'] = {**runtime, 'capabilities': probe['capabilities']}
        config_path = work / 'control/config.json'
        save(config_path, config)
        launcher = work / 'control/ap108_native_php.py'
        shutil.copyfile(Path(__file__).resolve(), launcher)
        php = [sys.executable, '-I', '-B', '-X', 'utf8', str(launcher), '--php-guard', str(config_path), '--']
        report['native_tests_status'] = 'RUNNING'
        all_pass = True
        suites = [
            ('api', 'tests/api/run.py', 'tests/results/native-api.json', 480),
            ('existing', 'tests/package/run_existing.py', 'tests/results/native-existing.json', 180),
        ]
        if args.include_strict_pdo:
            suites.append(('strict_pdo', 'tests/api/run_strict_pdo.py', 'tests/results/native-strict-pdo.json', 240))
        if args.include_routing:
            suites.append(('routing', 'tests/routing/run_routing.py', 'tests/results/native-routing.json', 240))
        for mode, runner, result_path, timeout in suites:
            command = [sys.executable, '-I', '-B', '-X', 'utf8', str(package / runner), '--php-command-json', json.dumps(php),
                       '--output', str(package / result_path)]
            process, _, _ = run_bounded(command, package, child_environment(work, work / 'run/temp'), work / 'control', timeout)
            result_file = package / result_path
            result, raw_pin = {}, None
            if result_file.is_file() and result_file.stat().st_size <= 4 * 1024 * 1024:
                raw = result_file.read_bytes()
                raw_pin = {'bytes': len(raw), 'sha256': digest(raw)}
                try:
                    result = json.loads(raw)
                except (ValueError, UnicodeError):
                    pass
            used_cases = strict_cases if mode == 'strict_pdo' else routing_cases if mode == 'routing' else cases
            passed = isinstance(result, dict) and report_valid(result, process, manifest, used_cases, mode)
            all_pass = all_pass and passed
            report['suites'][mode] = {'runner': runner, 'process': process, 'passed': passed,
                                     'runner_status': result.get('status') if isinstance(result, dict) else None,
                                     'raw_private_report': raw_pin}
            if isinstance(result, dict) and result:
                safe_report = scrub_paths(result, work)
                target = args.output_dir / (mode + '-results.json')
                save(target, safe_report)
                report['suites'][mode]['exported_report'] = {'path': target.name, **pin(target),
                                                          'normalization': 'private absolute paths replaced; assertions unmodified'}
        source_unchanged = all(pin(package / path) == record for path, record in manifest['files'].items())
        report['input_source_files_unchanged'] = source_unchanged
        all_pass = all_pass and source_unchanged
        report['native_tests_status'] = 'PASSED' if all_pass else 'FAILED'
        report['status'] = report['native_tests_status']
        exit_code = 0 if all_pass else 1
    except Exception as exc:
        report['error'] = safe_error(exc)
        if report['native_tests_status'] == 'RUNNING':
            report['native_tests_status'] = report['status'] = 'FAILED'
            exit_code = 1
    finally:
        if work is not None:
            removed = False
            for _ in range(20):
                try:
                    shutil.rmtree(work)
                    removed = not work.exists()
                except OSError:
                    time.sleep(0.2)
                if removed:
                    break
            report['cleanup']['private_work_removed'] = removed
            if not removed:
                report['status'] = 'CLEANUP_FAILED'
                exit_code = 2
        else:
            report['cleanup']['private_work_created'] = False
        report['finished_at_utc'] = stamp()
        if output_ready:
            save(args.output_dir / 'native-php-report.json', report)
        print(json.dumps({'status': report['status'], 'native_tests_status': report['native_tests_status'],
                          'report_written': output_ready, 'error': report.get('error')}, ensure_ascii=False))
    return exit_code


if __name__ == '__main__':
    if sys.argv[1:2] == ['--php-guard']:
        try:
            require(os.name == 'nt' and len(sys.argv) > 4 and sys.argv[3] == '--', 'guard_invocation_invalid')
            raise SystemExit(guarded_php(sys.argv[2], sys.argv[4:]))
        except Exception as exc:
            sys.stderr.write(json.dumps(safe_error(exc)) + '\n')
            raise SystemExit(125)
    raise SystemExit(main())
