"""Cloud Agent: copy authorised active VikSale files; never modify hosting originals.

Only this script's JSON metadata report is written to CLOUD_AGENT_OUTPUT_DIR.
Website bytes are staged in an unrelated temporary directory and removed at exit.
The local credential loader is intentionally supplied separately after verification.
"""
import base64
import concurrent.futures
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit


TARGET = "Garik1974/COPY-VikSale"
BRANCH = "main"
STREAM = "main"
SOURCE = "https://viksale.ru/"
QUEUE = "Garik1974/chatgpt-cloud-agent"
READ_SIZE = 96 * 1024
TIME_BUDGET = 3600
MAX_TREE_ENTRIES = 150
MAX_TREE_BYTES = 2 * 1024 * 1024
MAX_SOURCE_FILE = 50 * 1024 * 1024
MAX_SMALL_BINARY = 400 * 1024
ROOT_FILES = frozenset({".htaccess", "bootstrap.php", "index.php", "lib_layout.php"})
ROOT_DIRS = frozenset({"admin", "admin2", "api", "assets", "config", "content", "cron", "css", "img", "js", "lib", "pay", "private", "public", "templates", "tools", "uploads"})
META_NAMES = frozenset({"COPY_MANIFEST.json", "COPY_REPORT.md", "BACKUP_STATUS_2026-11-20.md"})
BACKUP_RE = re.compile(r"(?:\.bak(?:[._-]|$)|\.prev(?:/|$)|(?:^|/)_backup(?:s)?(?:/|$)|(?:^|/)_pkg\d+_bak(?:/|$))", re.I)
RUNTIME_DIRS = frozenset({"cache", "caches", "logs", "sessions", "session", "admin_sess", "tmp", "temp"})
SECRET_NAMES = frozenset({".env", "vs.env", "api.key", "api_key.php", "apikey.php", "credentials.php", "secrets.php", "secret.php", "database_credentials.php", "db_credentials.php", "id_rsa", "id_ed25519", "authorized_keys", "cookies.txt"})
STARTED = time.monotonic()
DEADLINE = STARTED + TIME_BUDGET


class SafeFailure(Exception):
    def __init__(self, category, stage="", status=None):
        self.category, self.stage, self.status = str(category), str(stage), status
        super().__init__(self.category)


def load_local_token():
    """Use the existing Cloud Agent credential only inside this local process."""
    import base64
    import ctypes
    import json
    import os
    import re
    import sys
    from ctypes import wintypes
    from pathlib import Path
    import sbx

    roots = []
    for start in (Path(sbx.__file__).resolve(), Path(sys.executable).resolve(), Path.cwd().resolve()):
        for parent in (start, *start.parents):
            if (parent / "sandbox").is_dir() and (parent / "config.json").is_file() and parent not in roots:
                roots.append(parent)
    if len(roots) != 1:
        raise RuntimeError("agent_root_not_unique")
    config = json.loads((roots[0] / "config.json").read_text(encoding="utf-8-sig"))["cloud_agent"]
    if config.get("repository") != "Garik1974/chatgpt-cloud-agent" or config.get("branch") != "main":
        raise RuntimeError("configured_queue_mismatch")
    stored = config.get("token_enc")
    if not isinstance(stored, str) or not stored.startswith("dpapi:v1:"):
        raise RuntimeError("unsupported_local_credential_format")
    encoded = stored[len("dpapi:v1:"):]
    encrypted = base64.b64decode(encoded, validate=True)

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    buffer = (ctypes.c_ubyte * len(encrypted)).from_buffer_copy(encrypted)
    source = DataBlob(len(encrypted), buffer)
    target = DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.POINTER(DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    if not crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise RuntimeError("local_credential_unavailable")
    try:
        token = ctypes.string_at(target.pbData, target.cbData).decode("utf-8")
    finally:
        ctypes.memset(target.pbData, 0, target.cbData)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(target.pbData)
    if not re.fullmatch(r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", token):
        raise RuntimeError("unexpected_local_credential_type")
    return token

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check_time(stage):
    if time.monotonic() >= DEADLINE:
        raise SafeFailure("task_deadline_reached", stage)


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def git_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def relative_path(value):
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise SafeFailure("invalid_relative_path", "scope")
    if value.startswith("/") or "\\" in value or ":" in value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise SafeFailure("invalid_relative_path", "scope")
    parts = value.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise SafeFailure("invalid_relative_path", "scope")
    return value


def report_path(path):
    """Never return an identifier from an excluded session/cache/log filename."""
    if not isinstance(path, str):
        return "[invalid-path]"
    # Dependency literals may contain credentials in query strings or fragments.
    # Report path components only, even if a source scanner did not flag the file.
    path = path.split("?", 1)[0].split("#", 1)[0]
    parts = path.split("/")
    for i, part in enumerate(parts[:-1]):
        if part.lower() in RUNTIME_DIRS:
            if parts[-1] == ".htaccess":
                return "/".join(parts[:i + 1]) + "/.htaccess"
            return "/".join(parts[:i + 1]) + "/[runtime-entry]"
    return path if len(path) <= 1024 and not any(ord(c) < 32 for c in path) else "[invalid-path]"


def exclusion_reason(path):
    parts = path.split("/")
    low = path.lower()
    base = parts[-1].lower()
    if parts[0] == "001":
        return "user_excluded_root_001"
    if len(parts) == 1:
        return None if path in ROOT_FILES else "outside_active_root_files"
    if parts[0] not in ROOT_DIRS:
        return "numbered_installation_package" if re.match(r"^\d{2}_", parts[0]) else "outside_active_roots"
    if BACKUP_RE.search(low) or any(p.lower() in {"_backups_root", "media_backup", "owner_backup", ".git", ".svn"} for p in parts[:-1]):
        return "backup_or_previous_version"
    runtime = any(p.lower() in RUNTIME_DIRS for p in parts[:-1])
    if runtime and base != ".htaccess":
        return "runtime_cache_session_log"
    if base in SECRET_NAMES or base.startswith(".env.") or base.endswith(".env") or re.search(r"(?:^|[-_.])api[_-]?key\.php$", base):
        return "secret_configuration_filename"
    if base.endswith((".log", ".sql", ".sql.gz", ".sqlite", ".sqlite3")):
        return "runtime_log_or_database_dump"
    if any(p.lower() in {".ssh", ".aws", ".viksale-private"} for p in parts[:-1]):
        return "credential_directory"
    return None


def assert_read_scope(path):
    path = relative_path(path)
    reason = exclusion_reason(path)
    if reason:
        raise SafeFailure(reason, "scope")
    return path


def safe_problem(exc, stage, path=None):
    item = {"stage": stage, "type": type(exc).__name__}
    if isinstance(exc, SafeFailure):
        item["category"] = exc.category
        if exc.status is not None:
            item["http_status"] = exc.status
    else:
        item["category"] = "protected_or_denied_by_file_api" if type(exc).__name__ == "SbxError" else "operation_failed"
    if path is not None:
        item["path"] = report_path(path)
    return item


def unwrap_file_result(result, stage):
    if not isinstance(result, dict):
        raise SafeFailure("invalid_file_api_envelope", stage)
    status = result.get("status")
    if result.get("ok") is not True or (status is not None and status != 200):
        raise SafeFailure("file_api_request_failed", stage, status if isinstance(status, int) else None)
    if result.get("truncated") is True:
        raise SafeFailure("truncated_file_api_response", stage)
    body = result.get("json")
    if not isinstance(body, dict) or body.get("ok") is not True or not isinstance(body.get("fs"), dict):
        raise SafeFailure("file_api_operation_failed", stage, status if isinstance(status, int) else None)
    return body["fs"]


def checked_stat(sbx, path):
    assert_read_scope(path)
    check_time("source_stat")
    meta = unwrap_file_result(sbx.files.stat(path), "source_stat")
    if meta.get("path") != path or meta.get("type") != "file":
        raise SafeFailure("stat_path_or_type_mismatch", "source_stat")
    size, modified = meta.get("size"), meta.get("modified")
    if isinstance(size, bool) or not isinstance(size, int) or size < 0 or size > MAX_SOURCE_FILE:
        raise SafeFailure("unsupported_source_size", "source_stat")
    if isinstance(modified, bool) or not isinstance(modified, (int, float)):
        raise SafeFailure("source_mtime_missing", "source_stat")
    return {"size": size, "modified": modified}


def read_stable(sbx, path):
    """Calls only the normal stat/read_bytes API; never retries an SbxError."""
    before = checked_stat(sbx, path)
    size, offset, chunks = before["size"], 0, []
    while True:
        check_time("source_read")
        result = sbx.files.read_bytes(path, offset=offset, limit=READ_SIZE)
        meta = unwrap_file_result(result, "source_read")
        data = result.get("content")
        if not isinstance(data, bytes):
            raise SafeFailure("source_content_not_bytes", "source_read")
        if meta.get("path") != path or meta.get("offset") != offset or meta.get("size") != size:
            raise SafeFailure("source_read_metadata_mismatch", "source_read")
        if meta.get("bytes_read") != len(data) or len(data) > READ_SIZE or offset + len(data) > size:
            raise SafeFailure("source_read_length_mismatch", "source_read")
        if not isinstance(meta.get("eof"), bool):
            raise SafeFailure("source_eof_flag_missing", "source_read")
        chunks.append(data)
        offset += len(data)
        if meta["eof"]:
            if offset != size:
                raise SafeFailure("source_premature_eof", "source_read")
            break
        if not data or offset >= size:
            raise SafeFailure("source_nonprogressing_or_missing_eof", "source_read")
    after = checked_stat(sbx, path)
    if before != after:
        raise SafeFailure("source_changed_during_read", "source_verify")
    content = b"".join(chunks)
    if len(content) != size:
        raise SafeFailure("source_final_size_mismatch", "source_verify")
    return content, before


import posixpath
import re
from urllib.parse import unquote, urlsplit

_LIT = r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`'
_LITERALS = re.compile(_LIT, re.S)
_COMMENTS = re.compile(r'(?P<literal>' + _LIT + r')|(?P<comment>//[^\r\n]*|\#[^\r\n]*|/\*[\s\S]*?\*/)', re.S)
_SECRET_END = re.compile(
    r'(?:^|_)(?:password|passwd|pass|pwd|passphrase|api_key|apikey|secret|secret_key|'
    r'private_key|client_secret|access_token|refresh_token|auth_token|bot_token|bearer_token|'
    r'token|auth_key|auth_salt|jwt_secret|signing_key|encryption_key|hosting_key)$')
_STRONG = (
    ('github_token', re.compile(r'(?<![A-Za-z0-9_])(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})(?![A-Za-z0-9_])')),
    ('openai_token', re.compile(r'(?<![A-Za-z0-9_])sk-(?:proj-|svcacct-)[A-Za-z0-9_-]{24,}')),
    ('slack_token', re.compile(r'\bxox[baprs]-[A-Za-z0-9-]{20,}')),
    ('stripe_secret_key', re.compile(r'\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}')),
    ('aws_access_key', re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b')),
    ('google_api_key', re.compile(r'\bAIza[A-Za-z0-9_-]{35}\b')),
    ('telegram_bot_token', re.compile(r'(?<!\d)\d{6,12}:[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])')),
    ('password_hash', re.compile(r'\$(?:2[aby]\$\d{2}\$[./A-Za-z0-9]{53}|argon2(?:id|i|d)\$v=\d+\$[^\s"\']{25,})')),
)
_PRIVATE_KEY = re.compile(r'-----BEGIN (?P<kind>(?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY)-----[A-Za-z0-9+/=\s]{80,}-----END (?P=kind)-----')
_PLACEHOLDERS = {
    '', 'null', 'none', 'undefined', 'true', 'false', 'required', 'optional',
    'password', 'passwd', 'pass', 'secret', 'token', 'key', 'api_key', 'apikey',
    'your_password', 'your_token', 'your_api_key', 'your_secret', 'changeme',
    'change_me', 'replace_me', 'placeholder', 'redacted', 'example', 'dummy',
    'test', 'password_confirmation', 'пароль', 'секрет', 'токен', 'ключ',
}


def _unquote_literal(value):
    if value and value[0] in "\"'`" and value[-1:] == value[:1]:
        return value[1:-1]
    return value


def _normalize_name(name):
    name = _unquote_literal(name).lstrip('$')
    name = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', name)
    return re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')


def _is_placeholder(value):
    v = value.strip()
    low = v.lower()
    if low in _PLACEHOLDERS:
        return True
    if re.fullmatch(r'[xX*._-]{3,}', v):
        return True
    if re.fullmatch(r'(?:<[^>]+>|\{\{?[^{}]+\}?\}|\[[^\]]+\])', v):
        return True
    return bool(re.match(r'^(?:your[-_ ]|replace[-_ ]|example[-_ ]|insert[-_ ]|change[-_ ]|dummy[-_ ])', low))




def excluded_dependency_references(text, source_path, excluded_roots, local_hosts=()):
    """Find concrete path literals, with queries/fragments removed from reports."""
    results = set()
    excluded_roots = set(excluded_roots) | {'001'}
    local_hosts = {x.lower() for x in local_hosts}
    for m in _LITERALS.finditer(text):
        value = _unquote_literal(m.group(0)).strip().replace('\\/', '/')
        if not value or '\n' in value or len(value) > 2048:
            continue
        if '${' in value or '{$' in value:
            continue
        try:
            url = urlsplit(value)
        except ValueError:
            continue
        if url.scheme and url.scheme not in {'http', 'https'}:
            continue
        if url.netloc and (not local_hosts or (url.hostname or '').lower() not in local_hosts):
            continue
        path = unquote(url.path).replace('\\', '/')
        if not path or any(ord(ch) < 32 for ch in path):
            continue
        # A slash suffix concatenated to __DIR__ remains source-relative.
        before = text[max(0, m.start() - 40):m.start()]
        with_dir = bool(re.search(r'__DIR__\s*\.\s*$', before))
        if path.startswith('/') and not with_dir:
            path = posixpath.normpath(path).lstrip('/')
        else:
            path = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), path.lstrip('/') if with_dir else path))
        root = path.split('/', 1)[0]
        if root in excluded_roots and not path.startswith('../'):
            results.add((root, path))
    return [{'root': root, 'target_path': path} for root, path in sorted(results)]


_LOCAL_GITHUB_TOKEN_BYTES = b""


from collections import deque

_SCAN_IDENT = re.compile(r"\$?[A-Za-z_][A-Za-z0-9_]*")
_SCAN_SPACE = re.compile(r"\s+")
_SCAN_NUMBER = re.compile(r"(?:0[xX][0-9a-fA-F]+|[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)")
_SCAN_SHORT_KEY = re.compile(r"\$?[A-Za-z_][A-Za-z0-9_.-]{0,127}\Z")
_SCAN_QUOTE = re.compile(r"[\"'`]")
_SCAN_OPERATORS = ("===", "!==", "=>", "==", "!=", "<=", ">=", "::", "->", "&&", "||", "??", "++", "--", "+=", "-=", ".=")


def _lex_source(text):
    """Consume each literal/comment/identifier once; never restart inside one."""
    i, size = 0, len(text)
    while i < size:
        char = text[i]
        if char.isspace():
            i = _SCAN_SPACE.match(text, i).end()
            continue
        if text.startswith("//", i) or char == "#":
            end = text.find("\n", i)
            end = size if end < 0 else end + 1
            yield ("comment", text[i:end], i, end)
            i = end
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = size if end < 0 else end + 2
            yield ("comment", text[i:end], i, end)
            i = end
            continue
        if char in "\"'`":
            match = _LITERALS.match(text, i)
            if match is None:
                # An unterminated literal is not a sequence of independent keys.
                yield ("opaque", "", i, size)
                return
            end = match.end()
            yield ("literal", match.group(0), i, end)
            i = end
            continue
        match = _SCAN_IDENT.match(text, i)
        if match:
            end = match.end()
            if end - i <= 129:
                yield ("identifier", match.group(0), i, end)
            else:
                yield ("opaque", "", i, end)
            i = end
            continue
        match = _SCAN_NUMBER.match(text, i)
        if match:
            end = match.end()
            yield ("number", "", i, end)
            i = end
            continue
        operator = next((candidate for candidate in _SCAN_OPERATORS if text.startswith(candidate, i)), char)
        end = i + len(operator)
        yield ("operator", operator, i, end)
        i = end


def _short_assignment_key(token):
    if token[0] not in {"literal", "identifier"}:
        return None
    # Bound before normalization: a giant base64 value cannot become a key.
    if len(token[1]) > 131:
        return None
    name = _unquote_literal(token[1])
    return name if _SCAN_SHORT_KEY.fullmatch(name) else None


def _scan_events(text):
    """Yield literal and real-assignment events with safe-to-redact locations."""
    history = deque(maxlen=12)
    stream = iter(_lex_source(text))
    current = next(stream, None)
    while current is not None:
        following = next(stream, None)
        if current[0] == "comment":
            # Keep legacy header-literal checks in comments, but never treat a
            # comment as assignment syntax or expose it as diagnostic context.
            yield {"event": "comment", "text": current[1], "start": current[2], "end": current[3]}
            current = following
            continue
        if current[0] == "literal":
            previous = list(history)
            yield {"event": "literal", "quoted": current[1], "start": current[2], "end": current[3]}
            key_token, kind = None, None
            if len(previous) >= 2 and previous[-1][0] == "operator":
                op = previous[-1][1]
                if op == "=" and previous[-2][0] == "identifier":
                    key_token, kind = previous[-2], "direct_assignment"
                elif op in {"=>", ":"} and previous[-2][0] in {"literal", "identifier"}:
                    key_token, kind = previous[-2], "mapping_assignment"
                elif op == "=" and len(previous) >= 4 and previous[-2][1] == "]" and previous[-4][1] == "[" and previous[-3][0] == "literal":
                    key_token, kind = previous[-3], "array_key_assignment"
            if len(previous) >= 4 and previous[-1][1] == "," and previous[-2][0] == "literal" and previous[-3][1] == "(" and previous[-4][0] == "identifier" and previous[-4][1].lower() == "define" and following is not None and following[1] in {",", ")"}:
                key_token, kind = previous[-2], "php_define"
            name = _short_assignment_key(key_token) if key_token else None
            if name is not None:
                yield {"event": "assignment", "kind": kind, "name": name, "quoted": current[1], "start": current[2], "end": current[3], "key_start": key_token[2], "previous_tokens": previous, "next_token": following}
        history.append(current)
        current = following


def _strong_reasons(text):
    reasons = {code for code, pattern in _STRONG if pattern.search(text)}
    if _PRIVATE_KEY.search(text.replace("\\r", "").replace("\\n", "\n")):
        reasons.add("private_key_block")
    return reasons


def _literal_assignment_is_secret(name, quoted):
    name = _normalize_name(name)
    if not _SECRET_END.search(name):
        return False
    value = _unquote_literal(quoted)
    if quoted.startswith(('"', '`')) and re.search(r"\$\{|\{\$|\$[A-Za-z_]", value):
        return False
    if _is_placeholder(value):
        return False
    if name in {"token", "access_token", "refresh_token", "auth_token", "bot_token", "bearer_token"} and len(value) < 16:
        return False
    return True


def scan_secret_reasons(data):
    """Signature checks plus one linear pass over syntactic assignment tokens."""
    text = data.decode("utf-8", errors="replace") if isinstance(data, bytes) else data
    reasons = _strong_reasons(text)
    for event in _scan_events(text):
        if event["event"] == "assignment" and _literal_assignment_is_secret(event["name"], event["quoted"]):
            reasons.add("literal_secret_assignment")
    return sorted(reasons)


def _has_cookie_value(text):
    for piece in text.split(";"):
        key, separator, value = piece.partition("=")
        if separator and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", key.strip()) and not _is_placeholder(value.strip()) and len(value.strip()) >= 4:
            return True
    return False


def _comment_literals(text):
    position = 0
    while position < len(text):
        start = _SCAN_QUOTE.search(text, position)
        if start is None:
            return
        offset = start.start()
        match = _LITERALS.match(text, offset)
        if match is None:
            return
        yield match.group(0)
        position = match.end()


def _header_literal_reasons(quoted):
    value = _unquote_literal(quoted).strip()
    reasons = set()
    if re.search(r"\$\{|\{\$|\$[A-Za-z_]", value):
        return reasons
    header = re.fullmatch(r"(?is)(?:Authorization\s*:\s*)?(Bearer|Basic)\s+(\S+)", value)
    if header and len(header.group(2)) >= 12 and not _is_placeholder(header.group(2)):
        reasons.add("literal_authorization_header")
    cookie = re.fullmatch(r"(?is)Cookie\s*:\s*(.+)", value)
    if cookie and _has_cookie_value(cookie.group(1)):
        reasons.add("literal_cookie_header")
    api_header = re.fullmatch(r"(?is)(?:X-Api-Key|X-Auth-Token)\s*:\s*(\S+)", value)
    if api_header and len(api_header.group(1)) >= 8 and not _is_placeholder(api_header.group(1)):
        reasons.add("literal_api_credential_header")
    return reasons


def find_secrets(data):
    text = data.decode("utf-8", errors="replace") if isinstance(data, bytes) else data
    reasons = _strong_reasons(text)
    if _LOCAL_GITHUB_TOKEN_BYTES and isinstance(data, bytes) and _LOCAL_GITHUB_TOKEN_BYTES in data:
        reasons.add("exact_local_github_credential")
    for event in _scan_events(text):
        if event["event"] == "comment":
            for quoted in _comment_literals(event["text"]):
                reasons.update(_header_literal_reasons(quoted))
            continue
        quoted = event["quoted"]
        value = _unquote_literal(quoted).strip()
        if event["event"] == "assignment":
            if _literal_assignment_is_secret(event["name"], quoted):
                reasons.add("literal_secret_assignment")
            key = _normalize_name(event["name"])
            if not re.search(r"\$\{|\{\$|\$[A-Za-z_]", value) and key in {"cookie", "cookies"} and _has_cookie_value(value):
                reasons.add("literal_cookie_assignment")
            continue
        reasons.update(_header_literal_reasons(quoted))
    return sorted(reasons)


def source_record(sbx, item, temp_root):
    path = item["path"]
    try:
        data, meta = read_stable(sbx, path)
        reasons = find_secrets(data)
        if reasons:
            return {"excluded": {"path": report_path(path), "category": "actual_secret_content", "reasons": reasons}}
        try:
            decoded = data.decode("utf-8", errors="strict")
            utf8 = "\0" not in decoded
        except UnicodeDecodeError:
            utf8 = False
        if not utf8 and len(data) > MAX_SMALL_BINARY:
            raise SafeFailure("binary_exceeds_small_blob_guard", "source_prepare")
        staged = temp_root / (hashlib.sha256(path.encode("utf-8")).hexdigest() + ".bin")
        staged.write_bytes(data)
        record = {"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "git_sha": git_sha(data), "modified": meta["modified"], "utf8": utf8, "staged": str(staged)}
        if isinstance(item.get("size"), int) and item["size"] != len(data):
            record["inventory_size_changed"] = True
        return {"record": record}
    except Exception as exc:
        return {"error": safe_problem(exc, "source_copy", path)}


def walk_index_values(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield "dict_key", str(key)
            if isinstance(child, str):
                yield "field:" + str(key), child
            yield from walk_index_values(child)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, str):
                yield "list_item", child
            yield from walk_index_values(child)


def supplement_vehicles(sbx, items, temp_root, records, report):
    """Infer only already-demonstrated index -> filename mappings, not a file scan."""
    if not any((d.get("path") if isinstance(d, dict) else d) == "content/veh" for d in report["capped_directories"]):
        return []
    known = set(items)
    cars = records.get("content/veh/cars.json")
    info = {"directory": "content/veh", "method": "known_indices_and_empirically_matched_fields", "directory_completeness_proven": False, "index_paths": [], "inferred_fields": [], "candidate_count": 0, "added_count": 0, "unavailable": []}
    report["vehicle_supplement"] = info
    if not cars:
        info["reason"] = "cars_index_unavailable"
        return []
    try:
        cars_value = json.loads(Path(cars["staged"]).read_bytes())
        hits = Counter(tag for tag, value in walk_index_values(cars_value) if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", value) and "content/veh/cars-" + value + ".json" in known)
        fields = {tag for tag, count in hits.items() if count >= 3}
    except Exception as exc:
        info["index_error"] = safe_problem(exc, "vehicle_index_parse", "content/veh/cars.json")
        return []
    info["inferred_fields"] = sorted(fields)
    if not fields:
        info["reason"] = "no_confirmed_index_filename_mapping"
        return []
    candidates = set()
    extra = []
    for kind in ("cars", "moto", "truck", "water"):
        index_path = "content/veh/" + kind + ".json"
        index_record = records.get(index_path)
        if not index_record and index_path not in known:
            result = source_record(sbx, {"path": index_path}, temp_root)
            if result.get("record"):
                index_record = result["record"]
                records[index_path] = index_record
                items[index_path] = {"path": index_path, "size": index_record["size"]}
                info["added_count"] += 1
            else:
                problem = result.get("error") or result.get("excluded")
                info["unavailable"].append(problem)
                if result.get("excluded"):
                    report["secret_exclusions"].append(result["excluded"])
                else:
                    problem["stage"] = "vehicle_inferred_index_probe"
                    problem["known_to_exist"] = False
                    report["inferred_candidates_unavailable"].append(problem)
                continue
        if not index_record:
            continue
        info["index_paths"].append(index_path)
        try:
            value = json.loads(Path(index_record["staged"]).read_bytes())
            for tag, slug in walk_index_values(value):
                if tag in fields and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", slug):
                    candidate = "content/veh/" + kind + "-" + slug + ".json"
                    if candidate not in items:
                        candidates.add(candidate)
        except Exception as exc:
            info["unavailable"].append(safe_problem(exc, "vehicle_index_parse", index_path))
    if len(candidates) > 2000:
        raise SafeFailure("vehicle_index_candidate_guard", "vehicle_supplement")
    info["candidate_count"] = len(candidates)
    for candidate in sorted(candidates):
        # Source-record uses the standard stat/read calls and records any denial.
        extra.append({"path": candidate})
    return extra


def dependency_report(records, directories, source_errors, secret_exclusions):
    excluded_roots = {"001"}
    for item in directories:
        path = item.get("path") if isinstance(item, dict) else item
        if isinstance(path, str) and re.match(r"^\d{2}_", path.split("/")[0]):
            excluded_roots.add(path.split("/")[0])
    edges, excluded_links = set(), set()
    failed_paths = {e.get("path") for e in source_errors + secret_exclusions if isinstance(e, dict)}
    path_pattern = re.compile(r"['\"]([^'\"\r\n\x00]{1,1024}\.(?:php|css|js|json|html|svg|png|jpe?g|gif|webp|woff2?)(?:[?#][^'\"\r\n]*)?)['\"]", re.I)
    for path, record in records.items():
        if not record["utf8"] or not path.lower().endswith((".php", ".js", ".css", ".html", ".htaccess", ".json")):
            continue
        text = Path(record["staged"]).read_bytes().decode("utf-8")
        for raw in path_pattern.findall(text):
            if "://" in raw or raw.startswith(("//", "data:")):
                continue
            value = raw.split("?", 1)[0].split("#", 1)[0]
            if "$" in value or "{" in value or "\\" in value:
                continue
            components = value.lstrip("/").split("/")
            package = next((p for p in components if p == "001" or re.match(r"^\d{2}_", p)), None)
            if package:
                excluded_links.add((path, report_path(value)))
            if value.startswith("/"):
                resolved = str(PurePosixPath(value.lstrip("/")))
            else:
                root_candidate = value.removeprefix("./")
                resolved = root_candidate if root_candidate in records or root_candidate in failed_paths else str(PurePosixPath(path).parent / value)
            stack = []
            valid = True
            for part in resolved.split("/"):
                if part in ("", "."):
                    continue
                if part == "..":
                    if not stack:
                        valid = False
                        break
                    stack.pop()
                else:
                    stack.append(part)
            if valid:
                resolved = "/".join(stack)
                if resolved in records:
                    edges.add((path, resolved, "copied"))
                elif resolved in failed_paths:
                    edges.add((path, resolved, "unavailable_or_secret_excluded"))
        # Also detect constructed strings such as __DIR__ . '/001/...'.
        for match in re.finditer(r"(?:^|[/'\"\s])((?:001|\d{2}_[^/'\"\r\n]{1,160})/[^'\"\s<>]{0,300})", text):
            excluded_links.add((path, report_path(match.group(1))))
    return {
        "method": "static_literal_reference_scan_without_execution",
        "complete_dependency_graph": False,
        "references": [{"source": a, "target": b, "state": c} for a, b, c in sorted(edges)],
        "references_to_excluded_001_or_packages": [{"source": a, "target": b} for a, b in sorted(excluded_links)],
    }


class GitHub:
    def __init__(self, token):
        import requests
        if not isinstance(token, str) or not token or any(c in token for c in "\r\n"):
            raise SafeFailure("local_credential_unavailable", "github_authorization")
        self._requests, self._token, self._local = requests, token, threading.local()
        self.counts = Counter()
        self.lock = threading.Lock()
        self.mutation_lock = threading.Lock()
        self.last_mutation_started = 0.0

    def request(self, method, endpoint, payload=None, stage="github"):
        if endpoint == "" and method != "GET":
            raise SafeFailure("invalid_github_target_operation", stage)
        if endpoint and (not endpoint.startswith("/") or "?" in endpoint and endpoint != "/git/trees/main?recursive=1"):
            # Query-bearing tree reads are explicitly generated below.
            if not re.fullmatch(r"/git/trees/[0-9a-f]{40}\?recursive=1", endpoint):
                raise SafeFailure("invalid_github_endpoint", stage)
        if ".." in endpoint or "//" in endpoint or "#" in endpoint:
            raise SafeFailure("invalid_github_endpoint", stage)
        url = "https://api.github.com/repos/" + TARGET + endpoint
        encoded = json_bytes(payload) if payload is not None else None
        if not hasattr(self._local, "session"):
            self._local.session = self._requests.Session()
        session = self._local.session
        headers = {"Authorization": "Bearer " + self._token, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "CloudAgent-VikSale-WorkingCopy/1", "Content-Type": "application/json; charset=utf-8"}
        for attempt in range(6):
            check_time(stage)
            if method != "GET":
                # A single shared limiter applies to every binary/tree/commit request.
                with self.mutation_lock:
                    pause = max(0.0, 1.0 - (time.monotonic() - self.last_mutation_started))
                    if pause:
                        time.sleep(pause)
                    check_time(stage)
                    self.last_mutation_started = time.monotonic()
            try:
                response = session.request(method, url, data=encoded, headers=headers, timeout=(10, min(60, max(1, DEADLINE - time.monotonic()))), allow_redirects=False, verify=True)
            except self._requests.RequestException:
                if attempt == 5:
                    raise SafeFailure("github_transport_failure", stage) from None
                time.sleep(min(2 ** attempt, 20, max(0, DEADLINE - time.monotonic())))
                continue
            with self.lock:
                self.counts["requests"] += 1
            status = response.status_code
            secondary_limit = False
            if status == 403:
                try:
                    message = response.json().get("message", "")
                    secondary_limit = isinstance(message, str) and ("secondary rate limit" in message.lower() or "abuse detection" in message.lower())
                except Exception:
                    pass
            rate_limit = status == 429 or (status == 403 and (secondary_limit or response.headers.get("Retry-After") or response.headers.get("X-RateLimit-Remaining") == "0"))
            if status in (500, 502, 503, 504) or rate_limit:
                if attempt == 5:
                    raise SafeFailure("github_retry_limit", stage, status)
                retry = response.headers.get("Retry-After", "")
                if retry.isdigit():
                    delay = float(retry)
                elif response.headers.get("X-RateLimit-Remaining") == "0" and response.headers.get("X-RateLimit-Reset", "").isdigit():
                    delay = max(1, int(response.headers["X-RateLimit-Reset"]) - time.time() + 1)
                else:
                    delay = min(60 * (attempt + 1), 300) if secondary_limit else min(2 ** (attempt + 1), 30)
                if delay + 30 >= DEADLINE - time.monotonic():
                    raise SafeFailure("github_rate_limit_exceeds_task_deadline", stage, status)
                with self.lock:
                    self.counts["retries"] += 1
                while delay > 0:
                    chunk = min(delay, 30)
                    time.sleep(chunk)
                    delay -= chunk
                    check_time(stage)
                continue
            if status not in (200, 201):
                raise SafeFailure("github_http_failure", stage, status)
            try:
                result = response.json()
            except Exception:
                raise SafeFailure("github_invalid_json", stage, status) from None
            if not isinstance(result, dict):
                raise SafeFailure("github_invalid_response", stage, status)
            return result
        raise SafeFailure("github_request_failed", stage)

    def head(self):
        result = self.request("GET", "/git/ref/heads/" + BRANCH, stage="github_head")
        obj = result.get("object", {})
        if obj.get("type") != "commit" or not re.fullmatch(r"[0-9a-f]{40}", str(obj.get("sha", ""))):
            raise SafeFailure("github_invalid_head", "github_head")
        return obj["sha"]

    def commit_tree(self, commit):
        result = self.request("GET", "/git/commits/" + commit, stage="github_commit_tree")
        tree = result.get("tree", {}).get("sha")
        if not re.fullmatch(r"[0-9a-f]{40}", str(tree)):
            raise SafeFailure("github_invalid_tree", "github_commit_tree")
        return tree

    def tree(self, sha):
        result = self.request("GET", "/git/trees/" + sha + "?recursive=1", stage="github_tree_verify")
        if result.get("truncated") is not False or not isinstance(result.get("tree"), list):
            raise SafeFailure("github_tree_incomplete", "github_tree_verify")
        return result["tree"]


def validate_target(github):
    repo = github.request("GET", "", stage="github_target_access")
    if repo.get("full_name", "").lower() != TARGET.lower() or repo.get("private") is not True or repo.get("default_branch") != BRANCH or repo.get("permissions", {}).get("push") is not True or repo.get("archived"):
        raise SafeFailure("github_target_scope_or_permissions", "github_target_access")
    head = github.head()
    tree_sha = github.commit_tree(head)
    tree = github.tree(tree_sha)
    if any(e.get("path", "").split("/")[0] == "001" for e in tree):
        raise SafeFailure("target_already_contains_excluded_001", "github_target_access")
    allowed_existing = {"BACKUP_STATUS_2026-11-20.md"}
    if any(e.get("type") == "blob" and e.get("path") not in allowed_existing for e in tree):
        raise SafeFailure("unexpected_target_content", "github_target_access")
    return head, tree_sha, {e["path"]: e for e in tree if e.get("type") == "blob"}


def upload_binary(github, record):
    data = Path(record["staged"]).read_bytes()
    if git_sha(data) != record["git_sha"] or hashlib.sha256(data).hexdigest() != record["sha256"]:
        raise SafeFailure("staged_source_hash_mismatch", "github_blob_upload")
    result = github.request("POST", "/git/blobs", {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"}, "github_blob_upload")
    if result.get("sha") != record["git_sha"]:
        raise SafeFailure("github_blob_hash_mismatch", "github_blob_upload")
    return record["path"]


def tree_entry(record):
    entry = {"path": record["path"], "mode": "100644", "type": "blob"}
    if record["utf8"]:
        data = Path(record["staged"]).read_bytes()
        if git_sha(data) != record["git_sha"] or hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise SafeFailure("staged_source_hash_mismatch", "github_tree_build")
        entry["content"] = data.decode("utf-8")
    else:
        entry["sha"] = record["git_sha"]
    return entry


def build_source_trees(github, base_sha, records):
    batches, pending, current = [], [], base_sha
    def flush():
        nonlocal pending, current
        if not pending:
            return
        payload = {"base_tree": current, "tree": pending}
        size = len(json_bytes(payload))
        if size > MAX_TREE_BYTES or len(pending) > MAX_TREE_ENTRIES:
            raise SafeFailure("tree_batch_limit", "github_tree_build")
        result = github.request("POST", "/git/trees", payload, "github_tree_build")
        next_sha = result.get("sha")
        if not re.fullmatch(r"[0-9a-f]{40}", str(next_sha)):
            raise SafeFailure("github_invalid_created_tree", "github_tree_build")
        batches.append({"part": len(batches) + 1, "entries": len(pending), "inline_utf8_files": sum("content" in e for e in pending), "binary_blob_references": sum("sha" in e for e in pending), "encoded_request_bytes": size, "tree_sha": next_sha})
        current, pending = next_sha, []
    for path in sorted(records):
        entry = tree_entry(records[path])
        if len(pending) >= MAX_TREE_ENTRIES or len(json_bytes({"base_tree": current, "tree": pending + [entry]})) > MAX_TREE_BYTES:
            flush()
        pending.append(entry)
    flush()
    return current, batches


def safe_input_errors(items):
    result = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            result.append({"category": "inventory_error", "stage": "input_inventory"})
            continue
        result.append({"path": report_path(item.get("path", "[unspecified]")), "category": "inventory_directory_unavailable", "stage": "input_inventory", "type": str(item.get("type") or item.get("error_type") or "InventoryError")[:80]})
    return result


def public_record(record):
    return {key: record[key] for key in ("path", "size", "sha256", "git_sha", "modified")}


def make_metadata(report, records, inventory):
    files = [public_record(records[path]) for path in sorted(records)]
    manifest = {
        "schema": "viksale-working-copy/v1", "created_at_utc": utc_now(),
        "source": SOURCE, "destination": {"repository": TARGET, "branch": BRANCH},
        "stream_id": STREAM, "job_id": report["job_id"], "queue_repository": QUEUE,
        "source_inventory_job": inventory.get("source_inventory_job"), "excluded_root": "001",
        "copy_scope": "active_file_copy_without_database_or_credentials",
        "files": files, "file_count": len(files), "byte_count": sum(f["size"] for f in files),
        "hashes": {"sha256": "original source bytes", "git_sha": "SHA1(blob <size> NUL original bytes)"},
        "source_checks": "normal file API; stable size and mtime before/after each read; strict chunk lengths and EOF",
        "secret_scan": "local signatures and literal assignments; reason codes only; no matched values exported",
        "source_errors": report["source_errors"], "secret_exclusions": report["secret_exclusions"],
        "inferred_candidates_unavailable": report["inferred_candidates_unavailable"],
        "scope_exclusion_counts": report["scope_exclusion_counts"], "input_exclusions": inventory.get("exclusions", []),
        "capped_directories": report["capped_directories"], "vehicle_supplement": report.get("vehicle_supplement"),
        "dependencies": report["dependencies"], "transfer_batches": report["transfer_batches"],
        "metadata_files": sorted(META_NAMES),
        "limitations": ["A live file copy is not a transactionally consistent database backup.", "Protected paths were not bypassed.", "Capped directories cannot be proven complete from their index files.", "The source site and its original files were not modified.", "No source files were returned to the Cloud Agent queue.", "Generated metadata has no self-referential commit hash; the final commit is recorded in the queue report."],
    }
    exception_count = len(report["source_errors"]) + len(report["secret_exclusions"]) + len(report["capped_directories"])
    summary_lines = [
        "# Рабочая копия VikSale", "", f"Дата (UTC): {manifest['created_at_utc']}",
        f"Источник: {SOURCE}", f"Назначение: https://github.com/{TARGET}/tree/{BRANCH}",
        f"Задание Cloud Agent: `{report['job_id']}`, поток `{STREAM}`.", "",
        f"Скопировано рабочих файлов: **{len(files)}**; размер исходных байтов: **{manifest['byte_count']}**.",
        "Корневая папка `/001` полностью исключена. Структура относительных путей и исходные байты сохранены.",
        "Архивные версии, установочные пакеты, временные логи/кеш/сессии и подтверждённые секреты исключены.",
        "Исходные файлы на хостинге не изменялись; PHP-код не выполнялся. База данных не экспортировалась.", "",
        "## Ограничения и исключения", "",
        f"Ошибки чтения/перечисления: {len(report['source_errors'])}.",
        f"Недоступные кандидаты, выведенные из индексов (наличие не подтверждено): {len(report['inferred_candidates_unavailable'])}.",
        f"Файлы с подтверждёнными секретами, исключённые локальным сканером: {len(report['secret_exclusions'])}.",
        f"Каталоги с ограниченным перечнем: {len(report['capped_directories'])}.",
        "Поэтому копия не заявляется как полная или самодостаточная для запуска без локальных настроек.", "",
    ]
    for item in report["source_errors"]:
        summary_lines.append(f"- `{item.get('path', '[unspecified]')}`: {item.get('category', 'unavailable')}.")
    for item in report["secret_exclusions"]:
        summary_lines.append(f"- `{item['path']}`: исключён секрет; категории: {', '.join(item['reasons'])}.")
    for item in report["capped_directories"]:
        path = item.get("path") if isinstance(item, dict) else item
        summary_lines.append(f"- `{report_path(path)}`: лимит листинга; индексы не доказывают отсутствие других файлов.")
    summary_lines += ["", "## Проверки и части передачи", "", "Для каждого исходного файла проверены размер и mtime до/после чтения, длины блоков и EOF.", "SHA-256 исходных байтов и Git blob SHA находятся в `COPY_MANIFEST.json`.", f"Частей построения дерева исходников: {len(report['transfer_batches'])}; каждая не более {MAX_TREE_ENTRIES} файлов и {MAX_TREE_BYTES} байт JSON.", "Бинарные файлы передаются без перекодирования через base64 Git blobs. Все деревья публикуются одним итоговым коммитом.", "Список зависимостей является статическим анализом литералов; динамические пути требуют отдельной проверки."]
    links = report["dependencies"]["references_to_excluded_001_or_packages"]
    summary_lines += ["", "## Ссылки на исключённые пакеты", ""]
    if links:
        summary_lines.extend(f"- `{link['source']}` → `{link['target']}`." for link in links)
    else:
        summary_lines.append("В проверенных строковых путях прямые ссылки не найдены; динамические зависимости не исключены.")
    summary_lines += ["", f"Итоговый статус проверки ветки и URL коммита: `results/{report['job_id']}.json` и `artifacts/{report['job_id']}/working_copy_report.json` в {QUEUE}.", ""]
    status_text = "\n".join(["# Состояние копии сайта", "", f"Дата (UTC): {utc_now()}", f"Источник: {SOURCE}", f"Рабочих файлов в этом коммите: {len(files)}; байт: {manifest['byte_count']}.", "Папка /001 исключена. Хостинг не изменялся.", f"Статус состава: {'completed_with_exceptions' if exception_count else 'completed'}.", "Перечень файлов, контрольные суммы, ограничения и пропуски: COPY_MANIFEST.json и COPY_REPORT.md.", "Это копия файлов рабочей части сайта без секретов, без дампа базы данных и без закрытых обработчиком путей.", ""])
    return {"COPY_MANIFEST.json": json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n", "COPY_REPORT.md": "\n".join(summary_lines).encode("utf-8"), "BACKUP_STATUS_2026-11-20.md": status_text.encode("utf-8")}


def verify_tree(github, tree_sha, expected, original):
    actual_entries = github.tree(tree_sha)
    actual = {e.get("path"): e for e in actual_entries if e.get("type") == "blob"}
    if any(str(e.get("path", "")).split("/")[0] == "001" for e in actual_entries):
        raise SafeFailure("excluded_root_found_in_tree", "github_tree_verify")
    for path, record in expected.items():
        entry = actual.get(path)
        if not entry or entry.get("sha") != record["git_sha"] or entry.get("size") != record["size"] or entry.get("mode") != "100644":
            raise SafeFailure("github_tree_content_mismatch", "github_tree_verify")
    for path, previous in original.items():
        if path not in META_NAMES and (path not in actual or actual[path].get("sha") != previous.get("sha")):
            raise SafeFailure("unexpected_existing_file_change", "github_tree_verify")
    if set(actual) != set(original) | set(expected):
        raise SafeFailure("unexpected_git_tree_files", "github_tree_verify")
    return len(expected)


def temporary_root(input_dir, output_dir):
    forbidden = (input_dir.resolve(), output_dir.resolve(), Path.cwd().resolve())
    choices = [Path(tempfile.gettempdir())]
    if os.environ.get("LOCALAPPDATA"):
        choices.append(Path(os.environ["LOCALAPPDATA"]) / "Temp")
    for choice in choices:
        root = choice.resolve()
        if any(root == p or p in root.parents for p in forbidden):
            continue
        return tempfile.TemporaryDirectory(prefix="viksale_working_copy_", dir=root)
    raise SafeFailure("no_separate_temporary_directory", "staging")


def run_copy(report, input_dir, output_dir):
    global _LOCAL_GITHUB_TOKEN_BYTES
    import sbx
    inventory_bytes = (input_dir / "working_copy_input.json").read_bytes()
    inventory = json.loads(inventory_bytes)
    if not isinstance(inventory, dict) or inventory.get("destination_repository") != TARGET or inventory.get("stream_id") != STREAM or inventory.get("excluded_root") != "001" or inventory.get("site") != SOURCE:
        raise SafeFailure("input_scope_mismatch", "input")
    if not isinstance(inventory.get("files"), list):
        raise SafeFailure("input_files_missing", "input")
    report["input_sha256"] = hashlib.sha256(inventory_bytes).hexdigest()
    report["source_errors"] = safe_input_errors(inventory.get("errors", []))
    report["capped_directories"] = [{"path": report_path(item.get("path") if isinstance(item, dict) else item), "pagination_available": False, "complete": False} for item in inventory.get("capped_directories", [])]
    scope_counts = Counter()
    items = {}
    for item in inventory["files"]:
        if not isinstance(item, dict):
            raise SafeFailure("invalid_file_inventory_record", "input")
        path = relative_path(item.get("path"))
        reason = exclusion_reason(path)
        if reason:
            scope_counts[reason] += 1
            continue
        if path in items:
            raise SafeFailure("duplicate_input_path", "input")
        items[path] = {"path": path, "size": item.get("size")}
    report["scope_exclusion_counts"] = dict(scope_counts)
    report["input_candidate_files"] = len(items)
    credential = load_local_token()
    _LOCAL_GITHUB_TOKEN_BYTES = credential.encode("utf-8")
    github = GitHub(credential)
    original_head, original_tree, original = validate_target(github)
    report["destination_head_before"] = original_head
    report["destination_access_verified"] = True
    try:
        broker = bool(sbx._broker_enabled())
    except Exception:
        broker = True
    worker_count = 1 if broker else 3
    report["read_workers"], report["broker_enabled"] = worker_count, broker
    with temporary_root(input_dir, output_dir) as temp:
        temp_root, records = Path(temp), {}
        def consume(result, supplemental=False):
            if result.get("record"):
                record = result["record"]
                records[record["path"]] = record
                if supplemental:
                    report["vehicle_supplement"]["added_count"] += 1
            elif result.get("excluded"):
                report["secret_exclusions"].append(result["excluded"])
                if supplemental:
                    report["vehicle_supplement"]["unavailable"].append(result["excluded"])
            else:
                if supplemental:
                    result["error"]["stage"] = "vehicle_inferred_candidate_probe"
                    result["error"]["known_to_exist"] = False
                    report["inferred_candidates_unavailable"].append(result["error"])
                    report["vehicle_supplement"]["unavailable"].append(result["error"])
                else:
                    report["source_errors"].append(result["error"])
        with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [executor.submit(source_record, sbx, item, temp_root) for item in items.values()]
            for future in concurrent.futures.as_completed(futures):
                consume(future.result())
        supplement = supplement_vehicles(sbx, items, temp_root, records, report)
        if supplement:
            with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as executor:
                futures = [executor.submit(source_record, sbx, item, temp_root) for item in supplement]
                for future in concurrent.futures.as_completed(futures):
                    consume(future.result(), True)
        check_time("source_prepublication_checks")
        if not records or not ROOT_FILES.issubset(records):
            raise SafeFailure("core_runtime_files_unavailable", "source_prepublication_checks")
        report["copied_files"] = len(records)
        report["copied_bytes"] = sum(r["size"] for r in records.values())
        report["inventory_size_changed_files"] = [r["path"] for r in records.values() if r.get("inventory_size_changed")]
        report["dependencies"] = dependency_report(records, inventory.get("directories", []), report["source_errors"], report["secret_exclusions"])
        # No remote mutation has occurred above this point.
        if github.head() != original_head:
            raise SafeFailure("destination_head_changed_before_upload", "github_prepublication")
        report["remote_write_stage"] = "creating_unreferenced_objects"
        binaries = [r for r in records.values() if not r["utf8"]]
        unique_binaries = {r["git_sha"]: r for r in binaries}
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            for future in concurrent.futures.as_completed([executor.submit(upload_binary, github, r) for r in unique_binaries.values()]):
                future.result()
        report["binary_source_files"] = len(binaries)
        report["binary_blob_count"] = len(unique_binaries)
        report["binary_deduplicated_files"] = len(binaries) - len(unique_binaries)
        current_tree, batches = build_source_trees(github, original_tree, records)
        report["transfer_batches"] = batches
        metadata = make_metadata(report, records, inventory)
        entries = [{"path": name, "mode": "100644", "type": "blob", "content": data.decode("utf-8")} for name, data in sorted(metadata.items())]
        payload = {"base_tree": current_tree, "tree": entries}
        if len(json_bytes(payload)) > MAX_TREE_BYTES:
            raise SafeFailure("metadata_tree_batch_limit", "github_metadata")
        result = github.request("POST", "/git/trees", payload, "github_metadata")
        final_tree = result.get("sha")
        if not re.fullmatch(r"[0-9a-f]{40}", str(final_tree)):
            raise SafeFailure("invalid_metadata_tree", "github_metadata")
        expected = {p: r for p, r in records.items()}
        for name, data in metadata.items():
            expected[name] = {"size": len(data), "git_sha": git_sha(data), "sha256": hashlib.sha256(data).hexdigest()}
        report["verified_entries_before_publish"] = verify_tree(github, final_tree, expected, original)
        if github.head() != original_head:
            raise SafeFailure("destination_head_changed_before_commit", "github_prepublication")
        commit = github.request("POST", "/git/commits", {"message": "Copy active VikSale files without root 001 (" + report["job_id"] + ")", "tree": final_tree, "parents": [original_head]}, "github_create_commit")
        commit_sha = commit.get("sha")
        if not re.fullmatch(r"[0-9a-f]{40}", str(commit_sha)):
            raise SafeFailure("invalid_created_commit", "github_create_commit")
        if commit.get("tree", {}).get("sha") != final_tree:
            raise SafeFailure("commit_tree_mismatch", "github_create_commit")
        if github.head() != original_head:
            raise SafeFailure("destination_head_changed_before_ref_update", "github_prepublication")
        report["remote_write_stage"] = "publishing_single_commit"
        try:
            moved = github.request("PATCH", "/git/refs/heads/" + BRANCH, {"sha": commit_sha, "force": False}, "github_publish_ref")
            if moved.get("object", {}).get("sha") != commit_sha:
                raise SafeFailure("published_ref_response_mismatch", "github_publish_ref")
        except SafeFailure:
            # A lost response can follow a successful update; inspect the exact ref.
            if github.head() != commit_sha:
                raise
        report["published"] = True
        report["commit_sha"] = commit_sha
        report["commit_url"] = "https://github.com/" + TARGET + "/commit/" + commit_sha
        if github.head() != commit_sha or github.commit_tree(commit_sha) != final_tree:
            raise SafeFailure("published_commit_or_ref_mismatch", "github_postpublication")
        report["verified_entries_after_publish"] = verify_tree(github, final_tree, expected, original)
        report["checksum_verified"] = True
        report["excluded_root_001_verified"] = True
        report["source_sha256_verified_locally"] = True
        report["github_blob_sha_and_size_verified"] = True
        report["source_files"] = [public_record(records[p]) for p in sorted(records)]
        report["metadata_files"] = [{"path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "git_sha": git_sha(data)} for name, data in sorted(metadata.items())]
        report["github_request_counts"] = dict(github.counts)
        report["status"] = "completed_with_exceptions" if report["source_errors"] or report["secret_exclusions"] or report["capped_directories"] else "completed"
        report["remote_write_stage"] = "published_and_verified"


def main():
    global _LOCAL_GITHUB_TOKEN_BYTES
    output_dir = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]).resolve()
    input_dir = Path(os.environ["CLOUD_AGENT_INPUT_DIR"]).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "schema": "viksale-working-copy-report/v1", "job_id": os.environ.get("CLOUD_AGENT_JOB_ID", "unknown"),
        "stream_id": STREAM, "started_at_utc": utc_now(), "source": SOURCE,
        "destination_repository": TARGET, "destination_branch": BRANCH, "queue_repository": QUEUE,
        "status": "failed", "published": False, "checksum_verified": False,
        "source_errors": [], "secret_exclusions": [], "inferred_candidates_unavailable": [], "capped_directories": [], "scope_exclusion_counts": {},
        "source_modified": False, "php_executed": False, "source_bytes_returned_to_queue": False,
    }
    exit_code = 0
    try:
        run_copy(report, input_dir, output_dir)
    except Exception as exc:
        report["failure"] = safe_problem(exc, "copy_task")
        report["status"] = "failed_after_publish" if report["published"] else "failed"
        exit_code = 1
    finally:
        _LOCAL_GITHUB_TOKEN_BYTES = b""
        report["finished_at_utc"] = utc_now()
        report["duration_seconds"] = round(time.monotonic() - STARTED, 3)
        (output_dir / "working_copy_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(json.dumps({"status": report["status"], "published": report["published"], "copied_files": report.get("copied_files", 0), "copied_bytes": report.get("copied_bytes", 0), "checksum_verified": report["checksum_verified"], "report": "working_copy_report.json"}, ensure_ascii=False))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
