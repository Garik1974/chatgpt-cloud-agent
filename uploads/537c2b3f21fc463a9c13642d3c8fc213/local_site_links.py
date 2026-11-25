"""Read-only discovery and inventory of explicitly scoped local website sources.

No network requests, archive extraction, shortcut execution, registry access,
credential reads, or writes to source folders. Python standard library only.
CLI: python local_site_links.py --plan plan.json --output new-output-directory
Cloud Agent: inputs/plan.json and CLOUD_AGENT_OUTPUT_DIR are the defaults.
"""

import argparse
import collections
import datetime
import gzip
import hashlib
import html
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import sys
import urllib.parse
from html.parser import HTMLParser


STREAM_ID = "stream_224b355297"
PLAN_SCHEMA = "viksale-local-links-plan/v1"
REPORT_SCHEMA = "viksale-local-links-inventory/v1"
HTML_EXTENSIONS = {".html", ".htm", ".xhtml"}
SERVER_EXTENSIONS = {".php", ".phtml", ".asp", ".aspx", ".jsp"}
LINK_EXTENSIONS = {".url", ".lnk"}
PRIVATE_PARTS = {
    ".git", ".hg", ".svn", ".ssh", ".aws", ".azure", ".gnupg", ".config",
    "appdata", "application data", "local settings", "programdata", "windows",
    "program files", "program files (x86)", "$recycle.bin", "system volume information",
    "recovery", "msocache", "$windows.~bt", "$windows.~ws", "windows.old",
    "user data", "user_data", "user-data", "browser_profiles", "browser-profiles",
    "browser_profile", "chrome_profiles", "chrome_profile", "chromium_profile", "profiles",
    "mozilla", "google chrome", "microsoft edge", "tor browser", "browser cache",
    "credentials", "secrets", "private_keys", "passwords", "пароли", "секреты",
    "cookies", "cookies-journal", "login data", "web data", "local state",
    "__pycache__", ".cache", ".pytest_cache", ".mypy_cache", ".tox", ".venv", "venv",
}
PRIVATE_NAMES = {
    "cookies.txt", "cookies.json", "cookies.sqlite", "credentials.json", "credentials.txt",
    "tokens.json", "token.txt", "hosting_key.txt", "hosting.key", "key4.db", "logins.json",
    "id_rsa", "id_ed25519", "authorized_keys", "known_hosts", "config.json", "settings.json",
}
PRIVATE_EXTENSIONS = {".pem", ".pfx", ".p12", ".key", ".kdbx", ".ppk", ".jks", ".keystore"}
PROFILE_PATTERN = re.compile(r"(?:^|[-_ ])(?:(?:browser|chrome|chromium|edge|firefox)[-_ ]*)?profiles?(?:$|[-_ ])", re.I)
DISCOVERY_SKIP = {"node_modules", "vendor", "site-packages", "dist-info", "packages", "cache", "caches", "temp", "tmp"}
BRAND_PATTERN = re.compile(
    r"vik[\s_-]*sa(?:le|il)|вик[\s_-]*с(?:ейл|айл|айл)|local[\s_-]*site|"
    r"код\s*вс|интернет[\s_-]*магазин|internet[\s_-]*store|online[\s_-]*store|"
    r"маркетплейс|marketplace|конструктор\s*сайт|админка|площадка", re.I,
)
QUOTED_LITERAL = re.compile(r"([\"'])([^\"'\r\n]{1,4096})\1")
EXPLICIT_LOCAL = re.compile(r"(?:file:(?:/{2,3})|https?://(?:localhost|127(?:\.\d{1,3}){3}|\[::1\])(?=[:/]))[^\s\"'<>`]{1,4096}", re.I)
SCRIPT_HTML_LITERAL = re.compile(r"\.(?:html?|xhtml)(?:[?#].*)?$", re.I)
SAFE_FRAGMENT = re.compile(r"[\w\-./:]{0,160}\Z", re.UNICODE)
SENSITIVE_FRAGMENT = re.compile(r"token|secret|password|passwd|cookie|authorization|api[_-]?key|access[_-]?key", re.I)


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def clean_text(value, limit=240):
    value = " ".join(str(value).split())
    value = re.sub(r"(?i)\b(?:password|passwd|secret|token|api[_-]?key|cookie)\s*[:=]\s*\S+", "[redacted]", value)
    value = re.sub(r"\b(?:[A-Fa-f0-9]{32,}|[A-Za-z0-9_+/=-]{60,})\b", "[redacted-long-value]", value)
    return value[:limit]


def protected_reason(path, discovery=False):
    parts = tuple(p.casefold().rstrip(". ") for p in Path(path).parts)
    for p in parts:
        if p in PRIVATE_PARTS or p.startswith(".env"):
            return "protected_system_profile_or_credential_path"
        if PROFILE_PATTERN.search(p):
            return "browser_profile_name"
    if discovery and parts and (parts[-1] in DISCOVERY_SKIP or parts[-1].endswith(".dist-info")):
        return "application_dependency_or_cache_not_discovered"
    if parts and (parts[-1] in PRIVATE_NAMES or Path(parts[-1]).suffix in PRIVATE_EXTENSIONS):
        return "credential_or_private_configuration_name"
    if len(parts) >= 2 and parts[-2:] == ("config", "db.php"):
        return "database_configuration"
    return None


def is_reparse(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def descriptor_matches(path_info, descriptor_info):
    # Windows path stat uses creation time where descriptor stat can use change time.
    a, b = identity(path_info), identity(descriptor_info)
    return a[:4] == b[:4] if os.name == "nt" else a == b


def lexical_path(value):
    value = str(value)
    if "\x00" in value or any(ord(c) < 32 for c in value):
        raise ValueError("control_character_in_path")
    p = Path(value)
    if not p.is_absolute():
        raise ValueError("absolute_path_required")
    return Path(os.path.abspath(value))


def no_reparse_components(path, allow_missing=False):
    p = lexical_path(path)
    current = Path(p.anchor)
    for part in p.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if allow_missing:
                return
            raise
        if is_reparse(info):
            raise PermissionError("symbolic_link_or_reparse_point")


def within(path, root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def file_uri(path):
    return Path(path).as_uri()


def safe_read(path, max_bytes):
    """Guard before opening and verify the source was unchanged during reading."""
    if protected_reason(path):
        raise PermissionError("protected_path")
    no_reparse_components(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or is_reparse(before):
        raise PermissionError("ordinary_file_required")
    if before.st_size > max_bytes:
        raise OverflowError("source_file_exceeds_declared_limit")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(path), flags)
    try:
        first_fd = os.fstat(fd)
        if not descriptor_matches(before, first_fd):
            raise RuntimeError("source_identity_changed_before_read")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read(max_bytes + 1)
        last_fd = os.fstat(fd)
        after = path.lstat()
        if len(data) != before.st_size or identity(before) != identity(after) or identity(first_fd) != identity(last_fd):
            raise RuntimeError("source_changed_while_reading")
        if not descriptor_matches(after, last_fd) or is_reparse(after):
            raise RuntimeError("source_identity_changed_after_read")
        no_reparse_components(path)
        return data, after
    finally:
        os.close(fd)


def decode_source(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16-bom"
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-bom"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1251", errors="replace"), "cp1251-fallback"


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.in_title = False
        self.in_script_style = 0
        self.base = None
        self.references = []

    def add(self, value, relation):
        if value and len(value) <= 8192:
            self.references.append((html.unescape(value).strip(), relation, self.getpos()[0]))

    def literals(self, value, relation):
        for match in QUOTED_LITERAL.finditer(value):
            candidate = match.group(2).replace("\\/", "/")
            if SCRIPT_HTML_LITERAL.search(candidate) and candidate.lower() not in {".html", ".htm", ".xhtml"} and not any(c in candidate for c in "<>\r\n"):
                self.add(candidate, relation + ":html_literal")
        for match in EXPLICIT_LOCAL.finditer(value.replace("\\/", "/")):
            self.add(match.group(0), relation + ":explicit_local_literal")

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag in {"script", "style"}:
            self.in_script_style += 1
        if tag == "base" and self.base is None and attrs.get("href"):
            self.base = attrs["href"]
        for key in ("href", "src", "poster", "action", "data", "data-src", "data-href"):
            if key in attrs and not (tag == "base" and key == "href"):
                self.add(attrs[key], tag + ":" + key)
        if attrs.get("srcset"):
            for item in attrs["srcset"].split(","):
                parts = item.strip().split()
                if parts:
                    self.add(parts[0], tag + ":srcset")
        for key, value in attrs.items():
            if value and (key.startswith("on") or key == "style"):
                self.literals(value, tag + ":" + key)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag in {"script", "style"}:
            self.in_script_style = max(0, self.in_script_style - 1)

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
        if self.in_script_style:
            self.literals(data, "inline_script_or_style")


def local_host(host):
    if not host:
        return False
    if host.rstrip(".").casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def sanitized_uri(parts):
    host = parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = "[" + host + "]"
    try:
        port = parts.port
    except ValueError:
        return None, ["invalid_port"]
    netloc = host + ((":" + str(port)) if port is not None else "")
    flags = []
    if parts.username is not None or parts.password is not None:
        flags.append("userinfo_removed")
    if parts.query:
        flags.append("query_removed")
    fragment = urllib.parse.unquote(parts.fragment)
    if not SAFE_FRAGMENT.fullmatch(fragment) or SENSITIVE_FRAGMENT.search(fragment) or re.search(r"(?:[a-fA-F0-9]{24,}|[A-Za-z0-9_=-]{48,})", fragment):
        fragment = ""
        flags.append("fragment_removed")
    return urllib.parse.urlunsplit((parts.scheme.lower(), netloc, parts.path, "", urllib.parse.quote(fragment, safe="-._~/:"))), flags


def target_path(parts):
    if parts.hostname and parts.hostname.casefold() != "localhost":
        return None
    decoded = urllib.parse.unquote(parts.path)
    if os.name == "nt":
        if re.match(r"^/[A-Za-z]:[/\\]", decoded):
            decoded = decoded[1:]
        decoded = decoded.replace("/", "\\")
    return lexical_path(decoded)


class Inventory:
    def __init__(self, plan):
        if plan.get("schema") != PLAN_SCHEMA:
            raise ValueError("unsupported_plan_schema")
        if plan.get("stream_id") != STREAM_ID:
            raise ValueError("stream_id_mismatch")
        if plan.get("mode") not in {"discover", "scan"}:
            raise ValueError("unsupported_mode")
        self.plan = plan
        self.mode = plan["mode"]
        self.limits = {
            "max_entries": 500000, "max_depth": 30,
            "max_html_bytes": 64 * 1024 * 1024, "max_shortcut_bytes": 256 * 1024,
            "max_references": 750000, "max_discovery_examples_per_directory": 12,
        }
        for key in self.limits:
            if key in plan.get("limits", {}):
                self.limits[key] = max(1, int(plan["limits"][key]))
        self.roots = []
        self.excluded_directory_names = {str(v).casefold().rstrip(". ") for v in plan.get("excluded_directory_names", [])}
        ids = set()
        for item in plan.get("roots", []):
            if not isinstance(item, dict) or not item.get("id") or item["id"] in ids:
                raise ValueError("unique_root_id_required")
            if item.get("kind", "directory") not in {"directory", "file"}:
                raise ValueError("invalid_root_kind")
            ids.add(item["id"])
            root = dict(item)
            root["path"] = str(lexical_path(root["path"]))
            root["kind"] = item.get("kind", "directory")
            self.roots.append(root)
        if not self.roots:
            raise ValueError("explicit_roots_required")
        self.report = {
            "schema": REPORT_SCHEMA, "mode": self.mode, "stream_id": STREAM_ID,
            "started_at_utc": utc_now(), "scope": {
                "roots": self.roots, "limits": self.limits,
                "whole_computer_claim": False, "network_requests": False,
                "sources_modified": False, "archives_extracted": False,
                "shortcut_execution": False, "lnk_parsing": "not_supported_metadata_only",
                "server_entrypoints": "metadata_only_no_source_read",
                "content_reads": "none" if self.mode == "discover" else "HTML_and_URL_shortcuts_in_confirmed_roots_only",
                "existence_checks": "confirmed_roots_only",
                "url_queries": "all_query_strings_removed",
                "excluded_directory_names": sorted(self.excluded_directory_names),
            },
            "pages": [], "shortcuts": [], "references": [], "candidate_directories": [],
            "errors": [], "truncations": [], "exclusions": [], "exclusion_counts": {},
        }
        self.counts = collections.Counter()
        self.exclusions = collections.Counter()
        self.seen_paths = set()
        self.seen_file_paths = set()
        self.reference_keys = {}
        self.duplicate_root_membership = []
        self.repo_index = {}

    def error(self, path, operation, exc):
        self.report["errors"].append({"path": str(path), "operation": operation, "error_type": type(exc).__name__, "errno": getattr(exc, "errno", None)})

    def exclude(self, path, reason):
        self.exclusions[reason] += 1
        if len(self.report["exclusions"]) < 1000:
            self.report["exclusions"].append({"path": str(path), "reason": reason})

    def allowed_root(self, path):
        matches = []
        for root in self.roots:
            rp = Path(root["path"])
            if (root["kind"] == "directory" and within(path, rp)) or path == rp:
                matches.append(root)
        return max(matches, key=lambda r: len(r["path"])) if matches else None

    def target_status(self, path):
        if protected_reason(path):
            return "protected_target_not_inspected"
        if not self.allowed_root(path):
            return "outside_confirmed_roots_not_inspected"
        try:
            no_reparse_components(path)
            info = path.lstat()
            if is_reparse(info):
                return "reparse_target_not_inspected"
            return "exists_file" if stat.S_ISREG(info.st_mode) else "exists_directory" if stat.S_ISDIR(info.st_mode) else "exists_other"
        except FileNotFoundError:
            return "missing_within_confirmed_roots"
        except PermissionError:
            return "access_denied_or_reparse_target"
        except OSError:
            return "target_stat_error"

    def reference(self, source, value, relation, line=None, base=None):
        value = html.unescape(value).strip().replace("\\/", "/")
        if not value or len(value) > 8192 or any(ord(c) < 32 for c in value):
            return
        if "${" in value or "<%" in value or "{{" in value:
            self.counts["dynamic_reference_literals_not_resolved"] += 1
            return
        try:
            if re.match(r"^[A-Za-z]:[\\/]", value):
                absolute = PureWindowsPath(value).as_uri()
            elif value.startswith("\\\\"):
                self.counts["unc_references_not_inspected"] += 1
                return
            else:
                source_uri = file_uri(source)
                base_uri = urllib.parse.urljoin(source_uri, base) if base else source_uri
                absolute = urllib.parse.urljoin(base_uri, value.replace("\\", "/"))
            parts = urllib.parse.urlsplit(absolute)
            is_loopback = parts.scheme.lower() in {"http", "https"} and local_host(parts.hostname)
            if parts.scheme.lower() != "file" and not is_loopback:
                self.counts["external_or_nonfile_references_omitted"] += 1
                return
            safe_uri, flags = sanitized_uri(parts)
            if safe_uri is None:
                self.counts["invalid_reference_urls"] += 1
                return
            row = {"source_path": str(source), "source_file_url": file_uri(source), "url": safe_uri,
                   "relation": relation, "line": line, "redactions": flags, "occurrences": 1}
            if is_loopback:
                row.update({"kind": "localhost", "target_status": "not_requested_requires_local_server"})
            else:
                target = target_path(parts)
                if target is None:
                    row.update({"kind": "unc_file", "target_status": "network_target_not_inspected"})
                elif protected_reason(target):
                    self.counts["protected_reference_targets_omitted"] += 1
                    return
                else:
                    row.update({"kind": "file", "target_path": str(target), "target_status": self.target_status(target),
                                "requires_server": target.suffix.lower() in SERVER_EXTENSIONS})
            key = (row["source_path"], safe_uri, relation, row["kind"])
            if key in self.reference_keys:
                old = self.report["references"][self.reference_keys[key]]
                old["occurrences"] += 1
                old["redactions"] = sorted(set(old["redactions"]) | set(flags))
                return
            if len(self.report["references"]) >= self.limits["max_references"]:
                if not any(r["reason"] == "max_references" for r in self.report["truncations"]):
                    self.report["truncations"].append({"reason": "max_references", "limit": self.limits["max_references"]})
                return
            self.reference_keys[key] = len(self.report["references"])
            self.report["references"].append(row)
        except (ValueError, UnicodeError, OSError):
            self.counts["invalid_reference_urls"] += 1

    def inspect_file(self, root, path, info):
        ext = path.suffix.lower()
        if ext not in HTML_EXTENSIONS | SERVER_EXTENSIONS | LINK_EXTENSIONS:
            self.counts["other_files_not_read"] += 1
            return
        key = os.path.normcase(str(path))
        if key in self.seen_file_paths:
            self.duplicate_root_membership.append({"root_id": root["id"], "path": str(path), "kind": "file"})
            return
        self.seen_file_paths.add(key)
        root = self.allowed_root(path) or root
        if not stat.S_ISREG(info.st_mode):
            self.exclude(path, "nonordinary_file")
            return
        self.counts["project_entrypoint_and_shortcut_files"] += 1
        row = {"root_id": root["id"], "path": str(path), "file_url": file_uri(path),
               "relative_path": path.name if root["kind"] == "file" else path.relative_to(Path(root["path"])).as_posix(),
               "size_bytes": info.st_size, "mtime_ns": info.st_mtime_ns, "extension": ext}
        if ext in SERVER_EXTENSIONS:
            row.update({"kind": "server_entrypoint", "requires_server": True, "content_read": False})
            self.report["pages"].append(row)
            self.counts["server_entrypoints_metadata_only"] += 1
            return
        if ext == ".lnk":
            row.update({"kind": "windows_shortcut", "status": "unresolved_not_parsed", "content_read": False})
            self.report["shortcuts"].append(row)
            self.counts["lnk_shortcuts_not_parsed"] += 1
            return
        try:
            limit = self.limits["max_html_bytes"] if ext in HTML_EXTENSIONS else self.limits["max_shortcut_bytes"]
            data, _ = safe_read(path, limit)
            text, encoding = decode_source(data)
            row.update({"content_read": True, "encoding": encoding, "sha256": sha256(data),
                        "git_blob_sha1": hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()})
            if ext == ".url":
                row.update({"kind": "internet_shortcut", "status": "url_field_inspected"})
                values = re.findall(r"(?im)^\s*URL\s*=\s*(.*?)\s*$", text)
                for value in values:
                    self.reference(path, value, "shortcut:url")
                row["url_fields_found"] = len(values)
                self.report["shortcuts"].append(row)
                self.counts["url_shortcuts_read"] += 1
                return
            parser = PageParser()
            parser.feed(text)
            parser.close()
            row.update({"kind": "html_page", "requires_server": False,
                        "title": clean_text(" ".join(parser.title_parts)), "parsed_reference_occurrences": len(parser.references)})
            if root.get("repository"):
                prefix = str(root.get("repository_prefix", "")).strip("/")
                row["declared_repository"] = root["repository"]
                row["declared_repository_path"] = "/".join(p for p in (prefix, row["relative_path"]) if p)
            if row["git_blob_sha1"] in self.repo_index:
                row["exact_repository_blob_matches"] = self.repo_index[row["git_blob_sha1"]]
            self.report["pages"].append(row)
            self.counts["html_pages_read"] += 1
            for value, relation, line in parser.references:
                self.reference(path, value, relation, line, parser.base)
        except Exception as exc:
            self.error(path, "read_or_parse_entrypoint", exc)
            row.update({"content_read": False, "kind": "html_page" if ext in HTML_EXTENSIONS else "internet_shortcut", "status": "read_or_parse_failed"})
            self.report["pages" if ext in HTML_EXTENSIONS else "shortcuts"].append(row)

    def run(self):
        for root in self.roots:
            path = Path(root["path"])
            reason = protected_reason(path)
            if reason:
                self.exclude(path, reason)
                root["status"] = "protected_not_inspected"
                continue
            try:
                no_reparse_components(path)
                info = path.lstat()
                if root["kind"] == "file":
                    root["status"] = "inspected_file"
                    if self.mode == "scan":
                        self.inspect_file(root, path, info)
                    else:
                        self.report["candidate_directories"].append({"root_id": root["id"], "path": str(path.parent), "standalone_entrypoint": str(path), "file_url": file_uri(path), "size_bytes": info.st_size, "mtime_ns": info.st_mtime_ns, "extension": path.suffix.lower(), "metadata_only": True})
                    continue
                if not stat.S_ISDIR(info.st_mode):
                    raise NotADirectoryError()
                root["status"] = "inspected_directory"
            except Exception as exc:
                root["status"] = "unavailable"
                self.error(path, "open_root", exc)
                continue
            stack = [(path, 0)]
            while stack:
                directory, depth = stack.pop()
                key = os.path.normcase(str(directory))
                if key in self.seen_paths:
                    self.duplicate_root_membership.append({"root_id": root["id"], "path": str(directory)})
                    continue
                self.seen_paths.add(key)
                if self.counts["entries_seen"] >= self.limits["max_entries"]:
                    self.report["truncations"].append({"reason": "max_entries", "root_id": root["id"], "path": str(directory), "limit": self.limits["max_entries"]})
                    break
                candidate = {"root_id": root["id"], "path": str(directory), "file_url": file_uri(directory), "depth": depth,
                             "html_count": 0, "server_entrypoint_count": 0, "url_shortcut_count": 0, "lnk_shortcut_count": 0,
                             "entrypoint_examples": [], "brand_or_project_name": bool(BRAND_PATTERN.search(directory.name)), "metadata_only": True}
                try:
                    no_reparse_components(directory)
                    entries = sorted(os.scandir(directory), key=lambda e: e.name.casefold())
                except Exception as exc:
                    self.error(directory, "list_directory", exc)
                    continue
                self.counts["directories_listed"] += 1
                for entry in entries:
                    if self.counts["entries_seen"] >= self.limits["max_entries"]:
                        self.report["truncations"].append({"reason": "max_entries", "root_id": root["id"], "path": str(directory), "limit": self.limits["max_entries"]})
                        break
                    self.counts["entries_seen"] += 1
                    child = directory / entry.name
                    reason = protected_reason(child, self.mode == "discover")
                    if reason:
                        self.exclude(child, reason)
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if is_reparse(info):
                            self.exclude(child, "symbolic_link_or_reparse_point")
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            if entry.name.casefold().rstrip(". ") in self.excluded_directory_names:
                                self.exclude(child, "plan_excluded_directory_name")
                                continue
                            if depth >= self.limits["max_depth"]:
                                self.report["truncations"].append({"reason": "max_depth", "path": str(child), "root_id": root["id"]})
                            else:
                                stack.append((child, depth + 1))
                            continue
                        if not stat.S_ISREG(info.st_mode):
                            self.exclude(child, "nonordinary_file")
                            continue
                        self.counts["ordinary_files_seen"] += 1
                        if self.mode == "scan":
                            self.inspect_file(root, child, info)
                        else:
                            ext = child.suffix.lower()
                            field = "html_count" if ext in HTML_EXTENSIONS else "server_entrypoint_count" if ext in SERVER_EXTENSIONS else "url_shortcut_count" if ext == ".url" else "lnk_shortcut_count" if ext == ".lnk" else None
                            if field:
                                candidate[field] += 1
                                if len(candidate["entrypoint_examples"]) < self.limits["max_discovery_examples_per_directory"]:
                                    candidate["entrypoint_examples"].append({"name": child.name, "size_bytes": info.st_size, "kind": field.removesuffix("_count")})
                    except Exception as exc:
                        self.error(child, "stat_entry", exc)
                if self.mode == "discover" and (candidate["brand_or_project_name"] or sum(candidate[f] for f in ("html_count", "server_entrypoint_count", "url_shortcut_count", "lnk_shortcut_count"))):
                    candidate["entrypoint_examples_truncated"] = sum(candidate[f] for f in ("html_count", "server_entrypoint_count", "url_shortcut_count", "lnk_shortcut_count")) > len(candidate["entrypoint_examples"])
                    self.report["candidate_directories"].append(candidate)
        self.report["counts"] = dict(self.counts)
        self.report["exclusion_counts"] = dict(self.exclusions)
        self.report["exclusion_examples_limited"] = sum(self.exclusions.values()) > len(self.report["exclusions"])
        self.report["duplicate_root_membership"] = self.duplicate_root_membership
        self.report["finished_at_utc"] = utc_now()
        self.report["enumeration_complete_within_declared_scope_and_exclusions"] = not self.report["errors"] and not self.report["truncations"] and all(r.get("status", "").startswith("inspected_") for r in self.roots)
        self.report["known_limitations"] = [
            "No claim that every computer, disk, repository, or folder has been inspected.",
            "Discovery reads directory metadata only; folder names alone do not prove project membership.",
            "Dynamic JavaScript-generated URLs and browser favorites/history are not evaluated or read.",
            "Windows .lnk targets are unresolved; shortcuts are never executed.",
            "Server entrypoints are metadata only; opening a file URL does not run PHP/ASP/JSP.",
            "Links outside confirmed roots and all localhost/UNC targets are catalogued without access.",
            "All query strings and credential-like fragments are removed before reporting.",
        ]
        return self.report


def load_repository_index(inventory, plan_path):
    filename = inventory.plan.get("repository_blob_index")
    if not filename:
        return
    if Path(filename).name != filename or filename in {"", ".", ".."}:
        raise ValueError("repository_index_must_be_input_basename")
    data = json.loads((plan_path.parent / filename).read_text(encoding="utf-8"))
    entries = data.get("entries", []) if isinstance(data, dict) else data
    for entry in entries:
        digest = entry.get("git_blob_sha1", entry.get("sha", ""))
        if not re.fullmatch(r"[a-fA-F0-9]{40}", digest):
            continue
        clean = {k: entry[k] for k in ("repository", "branch", "commit", "path") if k in entry}
        inventory.repo_index.setdefault(digest.lower(), []).append(clean)


def write_reports(report, output):
    """All outputs < 1 MiB; compressed parts can be fetched via GitHub connector."""
    output = lexical_path(output)
    no_reparse_components(output, allow_missing=True)
    for root in report["scope"]["roots"]:
        rp = Path(root["path"])
        if output == rp or (root["kind"] == "directory" and within(output, rp)):
            raise ValueError("output_must_be_outside_source_roots")
    encoded = json.dumps(report, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    chunks = []
    manifest = {"schema": "viksale-local-links-artifact-manifest/v1", "report_schema": report["schema"],
                "uncompressed_size_bytes": len(encoded), "uncompressed_sha256": sha256(encoded)}
    if len(encoded) <= 700 * 1024:
        chunks.append(("local_site_links.json", encoded))
        manifest["encoding"] = "utf-8-json"
    else:
        compressed = gzip.compress(encoded, compresslevel=9, mtime=0)
        manifest.update({"encoding": "gzip-parts", "compressed_size_bytes": len(compressed), "compressed_sha256": sha256(compressed), "part_max_bytes": 384 * 1024})
        chunks.extend(("local_site_links.json.gz.part%03d" % (i // (384 * 1024) + 1), compressed[i:i + 384 * 1024]) for i in range(0, len(compressed), 384 * 1024))
    manifest["parts"] = [{"name": name, "size_bytes": len(data), "sha256": sha256(data)} for name, data in chunks]
    summary = {k: report[k] for k in ("schema", "mode", "stream_id", "started_at_utc", "finished_at_utc", "counts", "exclusion_counts", "enumeration_complete_within_declared_scope_and_exclusions", "known_limitations")}
    summary.update({"root_count": len(report["scope"]["roots"]), "page_count": len(report["pages"]), "shortcut_count": len(report["shortcuts"]), "reference_count": len(report["references"]), "candidate_directory_count": len(report["candidate_directories"]), "error_count": len(report["errors"]), "truncation_count": len(report["truncations"]), "artifact_manifest": "local_site_links.manifest.json"})
    chunks.extend([
        ("local_site_links.manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")),
        ("local_site_links.summary.json", json.dumps(summary, ensure_ascii=False, indent=2).encode("utf-8")),
    ])
    if len(chunks) > 240 or sum(len(data) for _, data in chunks) > 90 * 1024 * 1024:
        raise OverflowError("report_exceeds_cloud_agent_output_budget")
    output.mkdir(parents=True, exist_ok=True)
    for name, data in chunks:
        with (output / name).open("xb") as handle:
            handle.write(data)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", default=str(Path(os.environ.get("CLOUD_AGENT_INPUT_DIR", ".")) / "plan.json"))
    parser.add_argument("--output", default=os.environ.get("CLOUD_AGENT_OUTPUT_DIR"))
    args = parser.parse_args()
    if not args.output:
        parser.error("--output or CLOUD_AGENT_OUTPUT_DIR is required")
    plan_path = lexical_path(args.plan)
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    inventory = Inventory(plan)
    output = lexical_path(args.output)
    # Validate the destination before any source scan, and enforce Cloud output boundary.
    cloud_output = os.environ.get("CLOUD_AGENT_OUTPUT_DIR")
    if cloud_output and not within(output, lexical_path(cloud_output)):
        raise ValueError("output_outside_cloud_agent_output_directory")
    for root in inventory.roots:
        rp = Path(root["path"])
        if output == rp or (root["kind"] == "directory" and within(output, rp)):
            raise ValueError("output_must_be_outside_source_roots")
    load_repository_index(inventory, plan_path)
    summary = write_reports(inventory.run(), output)
    print(json.dumps(summary, ensure_ascii=True, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Deliberately omit exception text: it can include source data or URLs.
        print(json.dumps({"status": "failed", "error_type": type(exc).__name__, "errno": getattr(exc, "errno", None)}))
        sys.exit(1)
