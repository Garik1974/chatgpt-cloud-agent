"""Read-only source inventory for the VikSale exact-file synchronization.

No network, code execution, source writes, symlink traversal, or raw source output.
Import API: scan(root, analyze_links=True) -> JSON-serializable dictionary.
CLI outputs bounded JSON artifacts into CLOUD_AGENT_OUTPUT_DIR (outside source).
Credential detection is heuristic; a clean result is not proof that a credential
is inactive. Unresolved high-confidence/candidate findings block synchronization.
"""
from __future__ import annotations

import argparse
import collections
import ctypes
import gzip
import hashlib
import html
from html.parser import HTMLParser
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import time
import unicodedata
from urllib.parse import quote, unquote, urljoin, urlsplit
import zipfile

DEFAULT_ROOT = 'C:/Users/igor_/Desktop/ЛК ВикСейл — для Виктора (GPT)'
CHUNK = 1024 * 1024
TEXT_LIMIT = 16 * 1024 * 1024
JSON_LIMIT = 48 * 1024 * 1024  # Each artifact remains strictly below 50 MiB.
JSON_TOTAL_LIMIT = 90 * 1024 * 1024
ARCHIVE_MEMBER_LIMIT = 128 * 1024 * 1024
ARCHIVE_TOTAL_LIMIT = 768 * 1024 * 1024
ARCHIVE_ENTRY_LIMIT = 50000
MAX_LINKS_PER_FILE = 12000
LINK_EXTENSIONS = {'.html', '.htm', '.css', '.php', '.js', '.mjs', '.cjs'}
TEXT_EXTENSIONS = LINK_EXTENSIONS | {'.txt', '.md', '.json', '.xml', '.ini', '.env', '.example', '.sql', '.py', '.yaml', '.yml', '.csv', '.conf', '.config', '.sh', '.ps1'}
TEMPLATE_SUFFIXES = ('.example', '.sample', '.template', '.dist')


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def metadata(s):
    return {'size_bytes': s.st_size, 'mtime_ns': s.st_mtime_ns,
            'ctime_ns': s.st_ctime_ns, 'device': s.st_dev, 'inode': s.st_ino,
            'birthtime_ns': getattr(s, 'st_birthtime_ns', None),
            'mode': s.st_mode, 'file_attributes': getattr(s, 'st_file_attributes', 0)}


def same_open_object(a, b, windows=None):
    # Verified on the user's Windows/Python 3.13.17: Path.lstat ctime means
    # birth time, while os.fstat ctime means change time. All other observed
    # fields agree. Exclude ctime only ACROSS these APIs on Windows; never
    # exclude it from before/after comparisons within the same API.
    if windows is None:
        windows = os.name == 'nt'
    keys = ['size_bytes', 'mtime_ns', 'device', 'inode', 'mode', 'file_attributes']
    if not windows:
        keys.append('ctime_ns')
    if a.get('birthtime_ns') is not None and b.get('birthtime_ns') is not None:
        keys.append('birthtime_ns')
    return all(a[k] == b[k] for k in keys)


def stable_read_metadata(path_before, handle_opened, handle_after, path_after, bytes_read, windows=None):
    return (path_before == path_after and handle_opened == handle_after
            and same_open_object(path_before, handle_opened, windows)
            and same_open_object(path_after, handle_after, windows)
            and bytes_read == path_before['size_bytes'])


def reparse(s):
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, 'st_file_attributes', 0) & 1024)


def protected_path(path):
    parts = path.replace('\\', '/').casefold().split('/')
    base = parts[-1]
    if '.git' in parts:
        return 'git_internal_metadata'
    if '/'.join(parts[-2:]) == 'config/db.php':
        return 'protected_database_configuration'
    if any(p in {'.ssh', '.aws', '.azure', '.gnupg'} for p in parts):
        return 'credential_storage_directory'
    if base.endswith(TEMPLATE_SUFFIXES):
        return None  # Read and verify placeholders; never auto-block examples.
    if base == '.env' or base.startswith('.env.') or base.endswith('.env'):
        return 'active_environment_file'
    if base in {'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519', '.netrc', '.npmrc', '.pypirc', 'credentials.json', 'secrets.json', 'secrets.php', 'cookies.txt', 'cookies.json'}:
        return 'credential_or_cookie_storage'
    if base.endswith(('.p12', '.pfx', '.jks', '.keystore')):
        return 'private_credential_container'
    return None


class ScanSafetyError(Exception):
    pass


def within(path, root):
    try:
        return os.path.commonpath([os.path.normcase(str(path)), os.path.normcase(str(root))]) == os.path.normcase(str(root))
    except (ValueError, OSError):
        return False


def guard_path(root, relative, include_leaf=True):
    current = root
    parts = PurePosixPath(relative).parts
    if any(p in {'..', '.', ''} for p in parts) or PurePosixPath(relative).is_absolute():
        raise ScanSafetyError('unsafe_relative_path')
    for part in (('',) + parts if include_leaf else ('',) + parts[:-1]):
        if part:
            current = current / part
        s = current.lstat()
        if reparse(s):
            raise ScanSafetyError('symlink_or_reparse_point')
    resolved = current.resolve(strict=True)
    if not within(resolved, root):
        raise ScanSafetyError('outside_requested_root')


def opened_path(fd, fallback):
    if os.name == 'nt':
        import msvcrt
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        fn = kernel.GetFinalPathNameByHandleW
        fn.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
        fn.restype = ctypes.c_uint32
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(fd))
        size = fn(handle, None, 0, 0)
        if not size:
            raise ScanSafetyError('cannot_verify_open_handle_path')
        buf = ctypes.create_unicode_buffer(size + 2)
        if not fn(handle, buf, len(buf), 0):
            raise ScanSafetyError('cannot_verify_open_handle_path')
        value = buf.value
        if value.startswith('\\\\?\\UNC\\'):
            value = '\\\\' + value[8:]
        elif value.startswith('\\\\?\\'):
            value = value[4:]
        return Path(value)
    proc = Path('/proc/self/fd') / str(fd)
    if proc.exists():
        value = os.readlink(proc)
        if value.endswith(' (deleted)'):
            raise ScanSafetyError('source_deleted_after_open')
        return Path(value)
    return fallback.resolve(strict=True)


def safe_open(root, relative, expected):
    guard_path(root, relative)
    path = root / relative
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
    try:
        s = os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or reparse(s):
            raise ScanSafetyError('not_regular_file')
        actual = opened_path(fd, path)
        if not within(actual, root) or os.path.normcase(str(actual)) != os.path.normcase(str(path)):
            raise ScanSafetyError('opened_path_changed_or_outside_root')
        guard_path(root, relative)
        opened_metadata = metadata(s)
        if not same_open_object(opened_metadata, expected):
            raise ScanSafetyError('source_changed_before_read')
        stream = os.fdopen(fd, 'rb')
        stream._scanner_open_metadata = opened_metadata
        return stream
    except BaseException:
        os.close(fd)
        raise


def walk_metadata(root):
    files, directories, special, exclusions, errors, immediate_empty = {}, [], [], [], [], []
    stack = ['']
    while stack:
        relative = stack.pop()
        try:
            if relative:
                guard_path(root, relative)
            elif reparse(root.lstat()):
                raise ScanSafetyError('root_became_reparse_point')
            with os.scandir(root / relative) as it:
                entries = sorted(it, key=lambda e: e.name)
            if not entries:
                immediate_empty.append(relative)
        except (OSError, ScanSafetyError) as exc:
            errors.append({'path': relative, 'category': str(exc) if isinstance(exc, ScanSafetyError) else type(exc).__name__})
            continue
        for entry in entries:
            rel = (PurePosixPath(relative) / entry.name).as_posix()
            try:
                # Use the same API as the post-read check: on Windows,
                # DirEntry.stat can omit identity fields exposed by Path.lstat.
                s = (root / rel).lstat()
                if reparse(s):
                    special.append({'path': rel, 'category': 'symlink_or_reparse_point'})
                elif stat.S_ISDIR(s.st_mode):
                    directories.append(rel)
                    reason = protected_path(rel + '/_directory_marker_')
                    if reason:
                        exclusions.append({'path': rel, 'category': reason, 'kind': 'directory'})
                    else:
                        stack.append(rel)
                elif stat.S_ISREG(s.st_mode):
                    files[rel] = metadata(s)
                else:
                    special.append({'path': rel, 'category': 'non_regular_entry'})
            except OSError as exc:
                errors.append({'path': rel, 'category': type(exc).__name__})
    return {'files': files, 'directories': sorted(directories), 'special': sorted(special, key=lambda r:r['path']),
            'exclusions': sorted(exclusions, key=lambda r:r['path']), 'errors': errors,
            'empty_directories': sorted(immediate_empty)}


TOKEN_PATTERNS = {
    'private_key_material': re.compile(rb'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----'),
    'github_credential_pattern': re.compile(rb'(?<![A-Za-z0-9_])(?:gh[pousr]_[A-Za-z0-9]{30,255}|github_pat_[A-Za-z0-9_]{30,255})(?![A-Za-z0-9_])'),
    'aws_access_key_pattern': re.compile(rb'(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])'),
    'slack_credential_pattern': re.compile(rb'(?<![A-Za-z0-9])xox[baprs]-[A-Za-z0-9-]{16,255}'),
    'service_secret_key_pattern': re.compile(rb'(?<![A-Za-z0-9])sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,255}'),
    'stripe_live_secret_pattern': re.compile(rb'(?<![A-Za-z0-9])sk_live_[A-Za-z0-9]{16,255}'),
    'google_api_key_pattern': re.compile(rb'(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}(?![A-Za-z0-9_-])'),
    'telegram_bot_token_pattern': re.compile(rb'(?<![0-9])[0-9]{8,13}:[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])'),
}
ASSIGNMENT = re.compile(r'''(?ix)(?:["']?)(api[_-]?key|api[_-]?secret|access[_-]?token|auth[_-]?token|refresh[_-]?token|client[_-]?secret|bot[_-]?token|github[_-]?token|db[_-]?(?:pass|password)|password|passwd|private[_-]?key)["']?\s*[:=]\s*(["'])((?:\\[^\r\n]|(?!\2)[^\\\r\n]){4,4096})\2''')
AUTH_LITERAL = re.compile(r'(?i)\b(?:authorization\s*[:=]\s*["\x27]?\s*bearer|bearer)\s+([A-Za-z0-9._=-]{24,2048})')
ENV_ASSIGNMENT = re.compile(r'(?m)^\s*(?:export\s+)?[A-Z][A-Z0-9_]*(?:KEY|TOKEN|PASSWORD|PASS|SECRET)[A-Z0-9_]*\s*=\s*["\x27]?([A-Za-z0-9_./+=:@-]{12,4096})["\x27]?\s*(?:#.*)?$')
PLACEHOLDER = re.compile(r'(?i)(?:^|[_\s<>{}.$/-])(?:your|example|sample|placeholder|replace|changeme|dummy|redacted|insert|здесь|встав|ваш|пример|тест)(?:$|[_\s<>{}.$/-])')


def is_placeholder(value):
    v = value.strip()
    if not v or v.casefold() in {'null','none','false','true','password','passwd','secret','token','api_key','api-key','test','demo','default','undefined'}:
        return True
    if PLACEHOLDER.search(v) or any(t in v for t in ('${', '{{', '<%', '...', 'YOUR_', 'REPLACE_', 'EXAMPLE_')):
        return True
    if re.fullmatch(r'[xX*_-]+', v):
        return True
    return False


def entropy(value):
    n = len(value)
    return -sum((c/n) * math.log2(c/n) for c in collections.Counter(value).values()) if n else 0


def credential_categories(data, text_hint=False):
    findings = set()
    for category, pattern in TOKEN_PATTERNS.items():
        for m in pattern.finditer(data):
            value = m.group().decode('ascii', 'ignore')
            if not is_placeholder(value):
                findings.add(category)
                break
    if text_hint:
        text = data.decode('utf-8', 'ignore')
        for m in ASSIGNMENT.finditer(text):
            value = m.group(3)
            if is_placeholder(value):
                continue
            if len(value) >= 12 and entropy(value) >= 3.0:
                findings.add('literal_credential_assignment_requires_review')
        for m in AUTH_LITERAL.finditer(text):
            if not is_placeholder(m.group(1)):
                findings.add('literal_bearer_credential_requires_review')
        for m in ENV_ASSIGNMENT.finditer(text):
            if not is_placeholder(m.group(1)) and entropy(m.group(1))>=3.0:
                findings.add('environment_literal_credential_requires_review')
    return findings


def inspect_member_stream(stream, name, budget):
    total, tail, findings = 0, b'', set()
    hint = PurePosixPath(name).suffix.casefold() in TEXT_EXTENSIONS
    while True:
        chunk = stream.read(CHUNK)
        if not chunk:
            break
        total += len(chunk); budget[0] += len(chunk)
        if total > ARCHIVE_MEMBER_LIMIT or budget[0] > ARCHIVE_TOTAL_LIMIT:
            raise ScanSafetyError('archive_inspection_budget_exceeded')
        window = tail + chunk
        findings.update(credential_categories(window, hint))
        tail = window[-8192:]
    return findings


def inspect_archive(fileobj, suffix):
    findings, limitations, member_findings = set(), [], []
    budget = [0]
    try:
        fileobj.seek(0)
        if suffix == '.zip':
            with zipfile.ZipFile(fileobj) as z:
                entries = z.infolist()
                if len(entries) > ARCHIVE_ENTRY_LIMIT:
                    raise ScanSafetyError('archive_entry_limit_exceeded')
                for item in entries:
                    name = item.filename.replace('\\', '/')
                    if item.is_dir():
                        continue
                    category = protected_path(name)
                    if category:
                        findings.add('archive_contains_protected_path')
                        member_findings.append({'member_path': name, 'category': category})
                        continue
                    if item.flag_bits & 1:
                        limitations.append('encrypted_archive_member_not_inspected')
                        continue
                    if item.file_size > ARCHIVE_MEMBER_LIMIT:
                        limitations.append('archive_member_size_limit')
                        continue
                    if item.file_size + budget[0] > ARCHIVE_TOTAL_LIMIT:
                        limitations.append('archive_total_size_limit')
                        break
                    if PurePosixPath(name).suffix.casefold() in {'.zip','.7z','.rar','.gz','.tar','.bz2','.xz'}:
                        limitations.append('nested_archive_not_recursively_inspected')
                    with z.open(item) as member:
                        found = inspect_member_stream(member, name, budget)
                    if found:
                        findings.update(found)
                        member_findings.extend({'member_path': name, 'category': c} for c in sorted(found))
        elif suffix == '.gz':
            with gzip.GzipFile(fileobj=fileobj) as gz:
                findings.update(inspect_member_stream(gz, 'decompressed.txt', budget))
            limitations.append('gzip_member_filename_and_nested_archive_structure_not_inspected')
        else:
            limitations.append('archive_format_not_inspected')
    except (OSError, EOFError, ValueError, RuntimeError, zipfile.BadZipFile, ScanSafetyError) as exc:
        limitations.append(str(exc) if isinstance(exc, ScanSafetyError) else type(exc).__name__)
    return {'categories': sorted(findings), 'limitations': sorted(set(limitations)),
            'member_findings': member_findings[:1000], 'member_findings_truncated': len(member_findings)>1000,
            'decompressed_bytes_inspected': budget[0]}


class HTMLRefs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs, self.dynamic, self.base = [], 0, None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'base' and a.get('href') and self.base is None:
            self.base = a['href']
        for attr in ('src','href','poster','data','action','formaction'):
            if a.get(attr) and tag != 'base':
                self.refs.append((f'html:{tag}:{attr}', a[attr]))
        if a.get('srcset'):
            # Data URIs are opaque; never split their comma-separated payload.
            if a['srcset'].lstrip().casefold().startswith('data:'):
                self.dynamic += 1
            else:
                self.refs.extend((f'html:{tag}:srcset', x.strip().split()[0]) for x in a['srcset'].split(',') if x.strip())
        for attr,value in attrs:
            if attr.startswith('on') and value:
                self.dynamic += 1


CSS_URL = re.compile(r'''(?is)url\(\s*(?:(["'])(.*?)\1|([^\s)]*))\s*\)''')
CSS_IMPORT = re.compile(r'''(?im)@import\s+(["'])(.*?)\1''')
JS_REFS = re.compile(r'''(?ix)(?:\b(?:import|export)\s+(?:[^;\r\n]{0,500}?\s+from\s+)?|\b(?:import|require|fetch|importScripts|Worker|SharedWorker)\s*\(\s*|\bnew\s+URL\s*\(\s*)(["'])([^"'\r\n]{1,4096})\1''')
JS_ASSIGN = re.compile(r'''(?ix)(?:\.(?:src|href)|\b(?:location|dictScript|url|src|href))\s*[:=]\s*(["'])([^"'\r\n]{1,4096})\1''')
PHP_REF = re.compile(r'''(?ix)\b(?:include|include_once|require|require_once)\s*(?:\(\s*)?(?:(__DIR__|dirname\s*\(\s*__FILE__\s*\))\s*\.\s*)?(["'])([^"'\r\n]{1,4096})\2''')
DYNAMIC_MARKERS = re.compile(r'\$\{|\{\{|<\?(?:php|=)?|<%|\$[A-Za-z_]')


def decode_text(data):
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16'), 'utf-16'
    try:
        return data.decode('utf-8-sig'), 'utf-8'
    except UnicodeDecodeError:
        return data.decode('cp1251'), 'cp1251_fallback'


def extract_refs(text, suffix):
    refs, base, dynamic = [], None, 0
    if suffix in {'.html','.htm','.php'}:
        parser = HTMLRefs(); parser.feed(text)
        refs.extend(parser.refs); base = parser.base; dynamic += parser.dynamic
    for m in CSS_URL.finditer(text): refs.append(('css:url', m.group(2) if m.group(1) else m.group(3)))
    for m in CSS_IMPORT.finditer(text): refs.append(('css:import', m.group(2)))
    if suffix in {'.html','.htm','.php','.js','.mjs','.cjs'}:
        for m in JS_REFS.finditer(text):
            following = text[m.end():m.end()+24].lstrip()
            if following.startswith(('+', '.', '`')):
                dynamic += 1
            else:
                refs.append(('js:literal_reference', m.group(2)))
        for m in JS_ASSIGN.finditer(text):
            if text[m.end():m.end()+24].lstrip().startswith(('+','`')):
                dynamic += 1
            else:
                refs.append(('js:assigned_reference', m.group(2)))
        dynamic += len(re.findall(r'\b(?:fetch|import|require|include|include_once|require_once)\s*\(\s*(?![\s"\x27])', text))
        dynamic += text.count('${')
    if suffix == '.php':
        for m in PHP_REF.finditer(text):
            if text[m.end():m.end()+24].lstrip().startswith('.'):
                dynamic += 1
            else:
                refs.append(('php:include_dir' if m.group(1) else 'php:include_context_dependent', './'+m.group(3).lstrip('/') if m.group(1) else m.group(3)))
    unique = list(dict.fromkeys(refs))
    return unique[:MAX_LINKS_PER_FILE], base, dynamic, len(unique)>MAX_LINKS_PER_FILE


def sanitize_missing_path(path):
    # Query/fragment and userinfo never enter this function. Avoid opaque secrets
    # embedded in URL path segments while retaining human-readable missing paths.
    if len(path)>1024 or credential_categories(path.encode('utf-8'), True):
        return None
    for segment in path.split('/'):
        if len(segment)>64 and re.fullmatch(r'[A-Za-z0-9_=+-]+', segment) and entropy(segment)>4.2:
            return None
    return path


def resolve_ref(source, kind, value, base, root, known, dirs, folded):
    row = {'source_path': source, 'kind': kind}
    if DYNAMIC_MARKERS.search(value):
        return {**row, 'status':'dynamic_reference_not_resolved'}
    value = html.unescape(value.strip())
    if not value or value.startswith('#'):
        return {**row, 'status':'same_document_or_empty'}
    try:
        parsed = urlsplit(value)
    except ValueError:
        return {**row, 'status':'invalid_reference'}
    if parsed.scheme in {'data','blob','javascript','mailto','tel'}:
        return {**row, 'status':'opaque_or_non_file_scheme', 'scheme':parsed.scheme}
    if parsed.scheme in {'http','https'} or parsed.netloc:
        return {**row, 'status':'external_reference_not_fetched', 'scheme':parsed.scheme or 'https', 'hostname':parsed.hostname}
    if base:
        if DYNAMIC_MARKERS.search(base):
            return {**row, 'status':'dynamic_base_not_resolved'}
        try:
            base_parsed = urlsplit(base)
        except ValueError:
            return {**row, 'status':'invalid_base_not_resolved'}
        if base_parsed.scheme in {'http','https'} or base_parsed.netloc:
            resolved = urlsplit(urljoin(base,value))
            return {**row, 'status':'external_base_reference_not_fetched', 'scheme':resolved.scheme, 'hostname':resolved.hostname}
    if parsed.scheme and parsed.scheme != 'file':
        return {**row, 'status':'unsupported_scheme_not_followed', 'scheme':parsed.scheme}
    path = unquote(parsed.path).replace('\\','/')
    if not path:
        return {**row, 'status':'same_document_or_empty'}
    if '\x00' in path:
        return {**row, 'status':'invalid_reference'}
    if path.startswith('/') and parsed.scheme != 'file':
        # A web-root path is a server route under HTTP and a drive-root path under
        # file://. Never read the drive root or call it a missing source file.
        display = sanitize_missing_path(path)
        return {**row, 'status':'web_root_route_or_drive_root_not_followed', **({'target_path':display} if display else {})}
    if parsed.scheme == 'file':
        if re.match(r'^/[A-Za-z]:/',path): path=path[1:]
        candidate = Path(os.path.abspath(path))
        if not within(candidate,root):
            return {**row,'status':'outside_requested_root_not_followed'}
        relative = candidate.relative_to(root).as_posix()
    else:
        # Bare JS import specifiers cannot be resolved without package/import-map
        # context. Plain filename URLs with extensions remain useful candidates.
        if kind=='js:literal_reference' and not path.startswith(('./','../')) and '/' not in path and not PurePosixPath(path).suffix:
            return {**row,'status':'package_or_dynamic_route_context_required'}
        synthetic='https://local.invalid/'+quote(source,safe='/')
        if base: synthetic=urljoin(synthetic,base)
        resolved=urlsplit(urljoin(synthetic,quote(path,safe='/')))
        relative=unquote(resolved.path).lstrip('/')
        # urljoin clamps ../ at a web root; detect the actual filesystem escape.
        start=PurePosixPath(source).parent
        if base:
            bp=unquote(urlsplit(base).path)
            if bp.startswith('/'):
                return {**row,'status':'root_relative_base_context_required'}
            start=PurePosixPath(os.path.normpath(str(start / bp)).replace('\\','/'))
            if not bp.endswith('/'): start=start.parent
            if start.parts and start.parts[0]=='..':
                return {**row,'status':'outside_requested_root_not_followed'}
        depth=len(start.parts)
        for part in path.split('/'):
            if part=='..':
                depth-=1
                if depth<0:return {**row,'status':'outside_requested_root_not_followed'}
            elif part not in {'','.'}: depth+=1
    if relative in known:
        return {**row,'status':'present','target_path':relative}
    candidates=folded.get(relative.casefold(),[])
    if len(candidates)==1:
        return {**row,'status':'present_case_difference','target_path':candidates[0]}
    if len(candidates)>1:
        return {**row,'status':'ambiguous_case_collision','target_paths':candidates}
    if relative in dirs:
        return {**row,'status':'directory_reference','target_path':relative}
    display=sanitize_missing_path(relative)
    if protected_path(relative):
        status='protected_reference_not_read'
    elif kind=='php:include_context_dependent':
        status='php_include_path_context_required'
    elif kind.startswith('js:'):
        status='unresolved_js_reference_context_required'
    elif not PurePosixPath(relative).suffix or relative.endswith('/'):
        status='route_or_directory_context_required'
    else:
        status='missing_static_file_candidate'
    return {**row,'status':status,**({'target_path':display} if display else {'target_path_redacted':True})}


def scan(root, analyze_links=True):
    started=now(); requested=Path(os.path.abspath(os.fspath(root)))
    if reparse(requested.lstat()) or not requested.is_dir():
        raise ScanSafetyError('root_must_be_regular_directory_not_reparse_point')
    root=requested.resolve(strict=True)
    if os.path.normcase(str(root)) != os.path.normcase(str(requested)):
        raise ScanSafetyError('root_path_contains_symlink_or_alias')
    before=walk_metadata(root)
    files=[]; errors=list(before['errors']); issues=list(before['special'])
    exclusions=list(before['exclusions']); secrets=[]; link_inputs=[]; archive_reports=[]
    for relative,meta in sorted(before['files'].items()):
        record={'path':relative,**meta,'stable_during_read':False,'stable_at_end':False,'allowed_for_sync':False,'secret_categories':[]}
        category=protected_path(relative)
        if category:
            record['status']='protected_not_read'
            exclusions.append({'path':relative,'category':category,'kind':'file'})
            files.append(record); continue
        suffix=PurePosixPath(relative).suffix.casefold()
        text_hint=suffix in TEXT_EXTENSIONS or relative.casefold().endswith(TEMPLATE_SUFFIXES)
        capture=analyze_links and suffix in LINK_EXTENSIONS and meta['size_bytes']<=TEXT_LIMIT
        chunks=[]; tail=b''; categories=set(); total=0; archive=None; utf16=False
        sha256=hashlib.sha256(); git=hashlib.sha1(('blob '+str(meta['size_bytes'])+'\0').encode('ascii'))
        try:
            with safe_open(root,relative,meta) as f:
                handle_opened = f._scanner_open_metadata
                for chunk in iter(lambda:f.read(CHUNK),b''):
                    if total == 0:
                        utf16 = chunk.startswith((b'\xff\xfe',b'\xfe\xff'))
                    total+=len(chunk); sha256.update(chunk);git.update(chunk)
                    window=tail+chunk;categories.update(credential_categories(window,text_hint));tail=window[-8192:]
                    if utf16 and text_hint:
                        categories.update(credential_categories(window.decode('utf-16','ignore').encode('utf-8'),True))
                    if capture:chunks.append(chunk)
                if suffix in {'.zip','.gz','.7z','.rar','.tar','.bz2','.xz'}:
                    archive=inspect_archive(f,suffix);categories.update(archive['categories'])
                    archive_reports.append({'path':relative,**archive})
                handle_after=metadata(os.fstat(f.fileno()))
            guard_path(root,relative)
            stable=stable_read_metadata(meta,handle_opened,handle_after,metadata((root/relative).lstat()),total)
            record['bytes_read']=total;record['stable_during_read']=stable
            if not stable:
                record['status']='source_changed';errors.append({'path':relative,'category':'source_changed_during_read'})
            elif categories:
                record['status']='secret_review_required';record['secret_categories']=sorted(categories)
                secrets.append({'path':relative,'categories':sorted(categories)})
            else:
                record.update({'status':'verified','sha256':sha256.hexdigest(),'git_blob_sha1':git.hexdigest(),'allowed_for_sync':True})
            if archive and archive['limitations']:
                issues.append({'path':relative,'category':'archive_inspection_incomplete','limitations':archive['limitations'],'severity':'informational'})
            if stable and not categories and analyze_links and suffix in LINK_EXTENSIONS:
                if not capture:
                    issues.append({'path':relative,'category':'static_links_text_size_limit','severity':'informational'})
                else:
                    try:
                        raw=b''.join(chunks);text,encoding=decode_text(raw)
                        # Decode UTF-16 and legacy text for the same credential check.
                        extra=credential_categories(text.encode('utf-8'),True)
                        if extra:
                            record.update({'status':'secret_review_required','allowed_for_sync':False,'secret_categories':sorted(extra)})
                            record.pop('sha256',None);record.pop('git_blob_sha1',None)
                            secrets.append({'path':relative,'categories':sorted(extra)})
                        else:
                            refs,base,dynamic,truncated=extract_refs(text,suffix)
                            link_inputs.append((relative,refs,base,dynamic,truncated,encoding))
                    except (UnicodeError,ValueError,RecursionError) as exc:
                        issues.append({'path':relative,'category':'static_link_parse_'+type(exc).__name__,'severity':'informational'})
        except (OSError,ScanSafetyError,ValueError) as exc:
            record['status']='read_error'
            errors.append({'path':relative,'category':str(exc) if isinstance(exc,ScanSafetyError) else type(exc).__name__})
        files.append(record)
    after=walk_metadata(root);errors.extend(after['errors'])
    added=sorted(set(after['files'])-set(before['files']));removed=sorted(set(before['files'])-set(after['files']))
    changed=sorted(p for p in before['files'].keys() & after['files'].keys() if before['files'][p]!=after['files'][p])
    for record in files:
        p=record['path'];record['stable_at_end']=p in after['files'] and before['files'][p]==after['files'][p]
        if not record['stable_at_end']:
            record['allowed_for_sync']=False
            record['status']='source_changed'
    consistency={'added_files':added,'removed_files':removed,'changed_files':changed,
                 'directories_changed':before['directories']!=after['directories'],
                 'special_entries_changed':before['special']!=after['special'],
                 'exclusions_changed':before['exclusions']!=after['exclusions'],
                 'empty_directories_changed':before['empty_directories']!=after['empty_directories']}
    stable=not any(bool(v) for v in consistency.values()) and not errors
    folded=collections.defaultdict(list); normalized=collections.defaultdict(list)
    for p in before['files']:
        folded[p.casefold()].append(p);normalized[unicodedata.normalize('NFC',p)].append(p)
    collisions={'casefold':[sorted(v) for v in folded.values() if len(v)>1],
                'unicode_nfc':[sorted(v) for v in normalized.values() if len(v)>1]}
    links=[];link_documents=[]
    for source,refs,base,dynamic,truncated,encoding in link_inputs:
        start=len(links)
        for kind,value in refs:
            try:links.append(resolve_ref(source,kind,value,base,root,before['files'],set(before['directories']),folded))
            except (ValueError,OSError):links.append({'source_path':source,'kind':kind,'status':'resolution_error'})
        link_documents.append({'path':source,'encoding':encoding,'references':len(links)-start,'dynamic_constructs_observed':dynamic,'base_href_present':bool(base),'references_truncated':truncated})
    blocking_exclusions=[r for r in exclusions if r['category']!='git_internal_metadata']
    blocking_issues=[r for r in issues if r.get('severity')!='informational']
    success=stable and not blocking_exclusions and not blocking_issues and not secrets and not any(collisions.values()) and all(f['allowed_for_sync'] for f in files)
    summary={'files':len(files),'directories':len(before['directories']),'bytes':sum(f['size_bytes'] for f in files),
             'verified_files':sum(f['allowed_for_sync'] for f in files),'verified_bytes':sum(f['size_bytes'] for f in files if f['allowed_for_sync']),
             'status_counts':dict(collections.Counter(f['status'] for f in files)),
             'errors':len(errors),'issues':len(issues),'exclusions':len(exclusions),'secret_finding_files':len(secrets),
             'empty_directories':len(before['empty_directories']),'static_link_documents':len(link_documents),'static_link_records':len(links),
             'static_link_documents_truncated':sum(r['references_truncated'] for r in link_documents),
             'link_status_counts':dict(collections.Counter(r['status'] for r in links))}
    limitations=['No source code or network resource is executed or fetched.',
                 'Static extraction is heuristic; JavaScript-generated routes, PHP include_path, runtime routing, CSS escapes, import maps and arbitrary string composition may require context.',
                 'Missing static candidates are not proof of a broken runtime route. Web-root links are never followed outside the source root.',
                 'Credential patterns do not prove whether a value is active; ambiguous findings block automatic synchronization and show paths/categories only.',
                 'Opaque binary/document formats receive raw-byte credential-pattern scanning; embedded compressed/encrypted document streams are not generally decoded.',
                 'ZIP members are read without extraction; nested archives and encrypted/over-budget members make archive inspection incomplete. This limitation alone does not block exact binary copying.',
                 'Git does not preserve empty directories; they are reported without adding placeholder files.',
                 'File stability uses size, nanosecond times, inode/device, attributes and repeat enumeration. Later transfer must revalidate raw hashes.']
    return {'schema':'viksale-source-scan/v1','root':str(root),'started_at':started,'finished_at':now(),
            'files':files,'directories':before['directories'],'empty_directories':before['empty_directories'],
            'errors':errors,'issues':issues,'exclusions':exclusions,'secret_findings':secrets,
            'archive_inspections':archive_reports,'links':links,'link_documents':link_documents,
            'consistency':consistency,'path_collisions':collisions,'summary':summary,
            'success':success,'stable':stable,'limitations':limitations}


def write_artifacts(result, output):
    output=Path(output).resolve(strict=False);root=Path(result['root'])
    if within(output,root):raise ScanSafetyError('output_must_be_outside_source_root')
    output.mkdir(parents=True,exist_ok=True)
    receipts=[]
    def save(name,value):
        payload=(json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n').encode('utf-8')
        if len(payload)>JSON_LIMIT:raise ScanSafetyError('artifact_size_limit')
        if sum(r['size_bytes'] for r in receipts)+len(payload)>JSON_TOTAL_LIMIT:
            raise ScanSafetyError('aggregate_artifact_size_limit')
        path=output/name
        with path.open('xb') as f:f.write(payload)
        receipts.append({'name':name,'size_bytes':len(payload),'sha256':hashlib.sha256(payload).hexdigest()})
    bulky={'files','directories','links','link_documents','archive_inspections'}
    header={k:v for k,v in result.items() if k not in bulky}
    save('source_scan_summary.json',header)
    for key in sorted(bulky):
        chunk=[];size=1024;part=1
        for item in result[key]:
            n=len(json.dumps(item,ensure_ascii=False,separators=(',',':')).encode('utf-8'))+1
            if chunk and size+n>JSON_LIMIT-4096:
                save(f'source_scan_{key}_{part:03d}.json',{'schema':result['schema'],'section':key,'part':part,'items':chunk});part+=1;chunk=[];size=1024
            if n>JSON_LIMIT-4096:raise ScanSafetyError('single_record_exceeds_artifact_limit')
            chunk.append(item);size+=n
        save(f'source_scan_{key}_{part:03d}.json',{'schema':result['schema'],'section':key,'part':part,'items':chunk})
    save('source_scan_artifacts.json',{'schema':result['schema'],'artifacts':receipts.copy(),'success':result['success'],'stable':result['stable']})
    return receipts


def main(argv=None):
    parser=argparse.ArgumentParser(description='Read-only source inventory and static relationship scan')
    parser.add_argument('--root',default=DEFAULT_ROOT)
    parser.add_argument('--output',default=os.environ.get('CLOUD_AGENT_OUTPUT_DIR'))
    parser.add_argument('--no-links',action='store_true')
    args=parser.parse_args(argv)
    if not args.output:raise ScanSafetyError('output_directory_required')
    result=scan(args.root,analyze_links=not args.no_links)
    receipts=write_artifacts(result,args.output)
    print(json.dumps({'schema':result['schema'],'success':result['success'],'stable':result['stable'],'summary':result['summary'],'artifacts':receipts},ensure_ascii=False))
    return 0 if result['success'] else 2


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (OSError,ScanSafetyError,ValueError) as exc:
        print(json.dumps({'status':'scanner_error','category':str(exc) if isinstance(exc,ScanSafetyError) else type(exc).__name__}),file=sys.stderr)
        raise SystemExit(1)
