"""Bounded static source graph discovery on GARIK. Never execute demo sources.

This is a nonstandard source transformation, not a generic filesystem exporter.
Only the pinned entry and references discovered from admitted source bytes are read.
The result is a candidate graph; browser requests remain authoritative.
"""

import hashlib
import html.parser
import json
import ntpath
import os
from pathlib import Path
import re
import socket
import stat
import sys
import time
from collections import deque
from datetime import datetime, timezone
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit


FROZEN = {
    "job_id": "f85ef933f0a041869c385604b01aef60",
    "stream_id": "stream_224b355297",
    "roots": [
        {"id": "desktop", "path": "C:/Users/igor_/Desktop/ЛК ВикСейл — для Виктора (GPT)"},
        {"id": "codex", "path": "C:/Users/igor_/Documents/Codex/2026-11-15/sites-plugin-sites-openai-curated-remote/VikSale-2026-11-15/exact-claude-source/ЛК ВикСейл — для Виктора (GPT)"},
    ],
    "entry_relative": "44_Главная — варианты дизайна/Вариант_1_Витрина/index.html",
    "entry_size": 83241,
    "entry_sha256": "b11b135e1fe3198511d2b690c8fea9d2650c1e2a339a3af63cf8280934affbd2",
    "native_inventory_job_id": "d322d6cd4b4046bf93c5c75444232904",
    "native_continuation_job_id": "77bfb61bc13b47f9a00ddf5a1e4c87cd",
}
# Per-copy budgets. Two copies total <=240 source files /40 MiB /140 seconds.
LIMITS = {
    "regular_files": 120,
    "parse_contexts": 160,
    "text_file_bytes": 262144,
    "binary_file_bytes": 8 * 1024 * 1024,
    "total_read_bytes": 20 * 1024 * 1024,
    "edges": 3000,
    "nodes": 2200,
    "depth": 10,
    "seconds": 70,
    "report_bytes": 8 * 1024 * 1024,
}
TEXT_SUFFIXES = {".html", ".htm", ".css", ".js", ".mjs", ".json", ".webmanifest", ".svg"}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3", ".ogg", ".wav", ".mp4", ".webm"}
PROTECTED_SUFFIXES = ("config/db.php", "auth-original-page.php", "travel/index.php", "14_виксейл id/2_демо/демо_виксейл_id.html")
EXT_LITERAL = re.compile(r"\.(?:html?|css|m?js|json|webmanifest|svg|png|jpe?g|gif|webp|avif|ico|woff2?|ttf|otf|eot|mp3|ogg|wav|mp4|webm)(?:[?#].*)?$", re.I)
JS_STRING = re.compile(r'''(?P<q>["'`])(?P<v>(?:\\.|[^\\"'`\r\n]){1,2048})(?P=q)''')
CSS_URL = re.compile(r"url\(\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s)]*))\s*\)", re.I)
CSS_IMPORT = re.compile(r"@import\s+(?:\"([^\"]*)\"|'([^']*)')", re.I)
SAFE_CODE = re.compile(r"^[A-Z0-9_]{1,80}$")


class StopProbe(Exception):
    pass


def require(condition, code):
    if not condition:
        raise StopProbe(code)


def utc():
    return datetime.now(timezone.utc).isoformat()


def file_url(path):
    return "file:///" + quote(ntpath.normpath(path).replace("\\", "/"), safe="/:")


def browser_join(base, value):
    # WHATWG file URLs inherit the drive for /root-relative paths. urllib alone
    # would produce file:///assets/... and lose the Windows drive.
    parsed_base = urlsplit(base)
    if parsed_base.scheme == "file" and re.match(r"^/[A-Za-z]:/", parsed_base.path) and value.startswith("/") and not value.startswith("//") and not re.match(r"^/[A-Za-z]:/", value):
        value = "/" + parsed_base.path[1:3] + value
    return urljoin(base, value)


def public_url(url):
    """Never return URL userinfo, query values, or fragment values."""
    try:
        p = urlsplit(url)
        if p.scheme.lower() in {"data", "blob", "javascript", "mailto", "tel"}:
            return p.scheme.lower() + ":<omitted>"
        host = p.hostname or ""
        port = p.port
        if ":" in host:
            host = "[" + host + "]"
        return urlunsplit((p.scheme, host + (":" + str(port) if port else ""), p.path, "", ""))
    except (ValueError, UnicodeError):
        return "<unparseable-url>"


def resolve_reference(base, value, root):
    """Pure classification; no filesystem access, guessing, or directory indexes."""
    value = value.strip()
    if not value:
        return {"status": "empty_reference", "url": ""}
    if len(value) > 2048 or any(ord(c) < 32 for c in value) or "${" in value or "{{" in value or "<" in value or ">" in value:
        return {"status": "computed_or_ambiguous_reference", "url": "<omitted>"}
    if value.startswith("#"):
        return {"status": "fragment_only", "url": public_url(base)}
    # Backslashes have browser-specific URL semantics; do not silently reinterpret.
    if "\\" in value or re.search(r"%(?:2f|5c|00)", value, re.I):
        return {"status": "ambiguous_path_encoding", "url": "<omitted>"}
    try:
        url = browser_join(base, value)
        p = urlsplit(url)
        info = {"url": public_url(url), "query_present": bool(p.query), "fragment_present": bool(p.fragment)}
        if p.username is not None or p.password is not None:
            return dict(info, status="credential_url_not_followed")
        if p.scheme.lower() != "file":
            return dict(info, status="external_or_opaque_reference")
        if p.netloc not in ("", "localhost"):
            return dict(info, status="unc_or_remote_file_not_followed")
        decoded = unquote(p.path, errors="strict")
        if not re.match(r"^/[A-Za-z]:/", decoded):
            return dict(info, status="file_url_without_explicit_drive")
        local = ntpath.normpath(decoded[1:].replace("/", "\\"))
        drive, tail = ntpath.splitdrive(local)
        if ":" in tail or any(ord(c) < 32 for c in local):
            return dict(info, status="device_or_stream_path_not_followed")
        root_norm = ntpath.normpath(root)
        if drive.casefold() != ntpath.splitdrive(root_norm)[0].casefold():
            return dict(info, status="outside_admitted_root")
        if ntpath.commonpath([root_norm, local]).casefold() != root_norm.casefold():
            return dict(info, status="outside_admitted_root")
        relative = ntpath.relpath(local, root_norm).replace("\\", "/")
        folded = relative.casefold()
        parts = folded.split("/")
        if any(folded == x or folded.endswith("/" + x) for x in PROTECTED_SUFFIXES) or any(x.startswith(".env") or x in {".git", "secrets", "credentials", "private", "backups"} for x in parts):
            return dict(info, status="protected_path_excluded")
        if any(re.match(r"^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", x, re.I) or x.rstrip(" .") != x for x in parts):
            return dict(info, status="device_or_ambiguous_windows_path")
        suffix = ntpath.splitext(relative)[1].lower()
        if suffix not in TEXT_SUFFIXES | BINARY_SUFFIXES:
            return dict(info, status="unsupported_or_server_path_not_read", relative_path=relative)
        return dict(info, status="local_candidate", relative_path=relative, local_path=local, suffix=suffix,
                    canonical_url=file_url(local))
    except (ValueError, UnicodeError):
        return {"status": "invalid_reference", "url": "<omitted>"}


def css_refs(text):
    for pattern, kind in [(CSS_URL, "css_url"), (CSS_IMPORT, "css_import")]:
        for m in pattern.finditer(text):
            value = next((x for x in m.groups() if x is not None), "")
            yield value, kind, "stylesheet", "literal_candidate"


def js_refs(text):
    """Conservative literal discovery, not a JavaScript evaluator or AST proof."""
    for m in JS_STRING.finditer(text):
        value = m.group("v")
        if "\\" in value:
            # Escaped/constructed literals remain a frontier; do not invent a URL.
            if EXT_LITERAL.search(value) or "/api/" in value:
                yield "<escaped-js-literal>", "js_escaped_literal_unresolved", "document", "unresolved"
            continue
        prefix = text[max(0, m.start() - 150):m.start()]
        if re.search(r"\b(?:import|export)\s+(?:[^;\n]*?\bfrom\s*)?$|\bimport\s*\(\s*$|\brequire\s*\(\s*$", prefix):
            yield value, "js_import_literal", "script", "literal_candidate"
        elif re.search(r"\b(?:fetch|Worker|SharedWorker|EventSource|WebSocket)\s*\(\s*$|\.open\s*\(\s*[\"'](?:GET|POST|PUT|DELETE)[\"']\s*,\s*$", prefix, re.I):
            yield value, "js_endpoint_or_worker_literal", "document", "literal_candidate"
        elif re.search(r"\bnew\s+URL\s*\(\s*$", prefix):
            after = text[m.end():m.end() + 100]
            basis = "script" if re.match(r"\s*,\s*import\.meta\.url\s*\)", after) else "document"
            yield value, "js_new_url_literal", basis, "literal_candidate" if basis == "script" else "context_dependent"
        elif EXT_LITERAL.search(value):
            # Includes route-map .html/.js and data-object image/font paths.
            yield value, "js_resource_or_route_literal", "document", "context_dependent"


class HTMLReferences(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []
        self.base = None
        self.inline = None
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "base" and self.base is None and attrs.get("href") is not None:
            self.base = attrs["href"]
        if tag == "script" and not attrs.get("src"):
            self.inline, self.chunks = "js", []
        elif tag == "style":
            self.inline, self.chunks = "css", []
        for name in ("src", "href", "poster", "data-src", "data-poster", "data-background", "action", "formaction"):
            if attrs.get(name) is not None and tag != "base":
                kind = "html_navigation" if tag in {"a", "area"} and name == "href" else "html_form_endpoint" if name in {"action", "formaction"} else "html_" + name
                self.refs.append((attrs[name], kind, "document", "literal_candidate"))
        for name in ("srcset", "data-srcset"):
            raw = attrs.get(name)
            if raw:
                if "data:" in raw.lower():
                    self.refs.append(("<srcset-with-data-uri>", "html_srcset_unresolved", "document", "unresolved"))
                else:
                    for part in raw.split(","):
                        if part.strip():
                            self.refs.append((part.strip().split()[0], "html_" + name, "document", "literal_candidate"))
        if attrs.get("style"):
            self.refs.extend((a, b, "document", d) for a, b, c, d in css_refs(attrs["style"]))
        # Literal routes in onclick/onchange are only parsed, never run.
        for name, value in attrs.items():
            if name.startswith("on") and value:
                self.refs.extend(js_refs(value))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        if self.inline:
            self.chunks.append(data)

    def handle_endtag(self, tag):
        if (tag == "script" and self.inline == "js") or (tag == "style" and self.inline == "css"):
            text = "".join(self.chunks)
            refs = js_refs(text) if self.inline == "js" else css_refs(text)
            self.refs.extend((a, b, "document", d) for a, b, c, d in refs)
            self.inline, self.chunks = None, []


class GraphProbe:
    def __init__(self, copy):
        self.started = time.monotonic()
        self.copy = copy
        self.root = ntpath.normpath(copy["path"])
        self.nodes = {}
        self.edges = []
        self.edge_keys = set()
        self.queue = deque()
        self.parsed = set()
        self.cache = {}
        self.bytes_read = 0
        self.files_read = 0
        self.budgets_hit = set()

    def time_ok(self):
        require(time.monotonic() - self.started < LIMITS["seconds"], "TIME_BUDGET_REACHED")

    def admit(self, source, base, value, kind, confidence, document, depth):
        self.time_ok()
        info = resolve_reference(base, value, self.root)
        target = info.get("canonical_url", info["url"])
        if target == "<omitted>":
            target = info["status"] + ":<omitted>"
        key = (source, target, kind, document)
        if key in self.edge_keys:
            return
        if len(self.edges) >= LIMITS["edges"] or len(self.nodes) >= LIMITS["nodes"]:
            self.budgets_hit.add("edges_or_nodes")
            return
        self.edge_keys.add(key)
        self.edges.append({"source": source, "target": target, "kind": kind, "confidence": confidence,
                           "document_context": public_url(document), "status": info["status"],
                           "query_present": info.get("query_present", False), "fragment_present": info.get("fragment_present", False)})
        node = {k: v for k, v in info.items() if k not in {"local_path", "canonical_url", "query_present", "fragment_present"}}
        self.nodes.setdefault(target, node)
        if info["status"] == "local_candidate":
            if depth > LIMITS["depth"]:
                self.nodes[target]["status"] = "depth_budget_not_read"
                self.budgets_hit.add("depth")
            else:
                next_document = target if info["suffix"] in {".html", ".htm"} else document
                self.queue.append((target, info["local_path"], info["suffix"], next_document, depth))

    def read_source(self, local, suffix, node):
        self.time_ok()
        cache_key = ntpath.normcase(local)
        if cache_key in self.cache:
            text, recorded = self.cache[cache_key]
            node.update(recorded)
            return text
        if self.files_read >= LIMITS["regular_files"]:
            self.budgets_hit.add("regular_files")
            node["status"] = "file_budget_not_read"
            self.cache[cache_key] = (None, {"status": node["status"]})
            return None
        # Refuse all links / Windows reparse points, including the admitted root.
        rel = ntpath.relpath(local, self.root)
        current = Path(self.root)
        for part in (None, *Path(rel).parts):
            if part is not None:
                current = current / part
            try:
                metadata = current.lstat()
            except FileNotFoundError:
                node["status"] = "missing_exact_path"
                self.cache[cache_key] = (None, {"status": node["status"]})
                return None
            require(not stat.S_ISLNK(metadata.st_mode) and not (getattr(metadata, "st_file_attributes", 0) & 1024), "REPARSE_OR_SYMLINK_REFUSED")
        require(stat.S_ISREG(metadata.st_mode), "NON_REGULAR_SOURCE_REFUSED")
        per_file = LIMITS["text_file_bytes"] if suffix in TEXT_SUFFIXES else LIMITS["binary_file_bytes"]
        if metadata.st_size > per_file or self.bytes_read + metadata.st_size > LIMITS["total_read_bytes"]:
            node.update(status="byte_budget_not_read", size_bytes=metadata.st_size)
            self.budgets_hit.add("bytes")
            self.cache[cache_key] = (None, {"status": node["status"], "size_bytes": metadata.st_size})
            return None
        with Path(local).open("rb") as handle:
            before = os.fstat(handle.fileno())
            require(before.st_size == metadata.st_size and before.st_mtime_ns == metadata.st_mtime_ns, "SOURCE_CHANGED_BEFORE_READ")
            data = handle.read(per_file + 1)
            after = os.fstat(handle.fileno())
        self.files_read += 1
        self.bytes_read += len(data)
        require(len(data) == before.st_size and before.st_mtime_ns == after.st_mtime_ns and before.st_size == after.st_size, "SOURCE_CHANGED_DURING_READ")
        digest = hashlib.sha256(data).hexdigest()
        node.update(status="read_exact_static_source", size_bytes=len(data), sha256=digest)
        if ntpath.relpath(local, self.root).replace("\\", "/") == FROZEN["entry_relative"]:
            require(len(data) == FROZEN["entry_size"] and digest == FROZEN["entry_sha256"], "PINNED_ENTRY_CHANGED")
        if suffix in TEXT_SUFFIXES:
            try:
                text = data.decode("utf-8-sig", errors="strict")
            except UnicodeError:
                node["status"] = "exact_hash_utf8_parse_unavailable"
                text = None
        else:
            text = None
        self.cache[cache_key] = (text, {k: node[k] for k in ("status", "size_bytes", "sha256")})
        return text

    def run(self):
        entry = file_url(ntpath.join(self.root, FROZEN["entry_relative"]))
        self.admit("<entry>", entry, entry, "pinned_entry", "exact_pin", entry, 0)
        while self.queue:
            self.time_ok()
            source, local, suffix, document, depth = self.queue.popleft()
            context = (source, document)
            if context in self.parsed:
                continue
            if len(self.parsed) >= LIMITS["parse_contexts"]:
                self.budgets_hit.add("parse_contexts")
                break
            self.parsed.add(context)
            node = self.nodes[source]
            text = self.read_source(local, suffix, node)
            if source == entry:
                require(node.get("size_bytes") == FROZEN["entry_size"] and node.get("sha256") == FROZEN["entry_sha256"], "PINNED_ENTRY_NOT_OBSERVED")
            if text is None:
                continue
            if suffix in {".html", ".htm", ".svg"}:
                parser = HTMLReferences()
                parser.feed(text)
                parser.close()
                if parser.base is not None:
                    # Preserve first-base semantics, but unsafe/ambiguous bases are not used.
                    info = resolve_reference(source, parser.base, self.root)
                    self.admit(source, source, parser.base, "html_base", "literal_candidate", source, depth + 1)
                    require(info["status"] not in {"computed_or_ambiguous_reference", "ambiguous_path_encoding", "invalid_reference", "credential_url_not_followed"}, "UNSAFE_OR_AMBIGUOUS_BASE")
                    document = browser_join(source, parser.base)
                refs = parser.refs
            elif suffix == ".css":
                refs = css_refs(text)
            else:
                refs = js_refs(text)
            for value, kind, basis, confidence in refs:
                base = source if basis in {"script", "stylesheet"} else document
                self.admit(source, base, value, kind, confidence, document, depth + 1)

    def report(self, status, code):
        return {
            "schema": "viksale-desktop-static-graph/v1", "job_id": FROZEN["job_id"],
            "stream_id": FROZEN["stream_id"], "status": status, "stop_code": code,
            "finished_at_utc": utc(), "elapsed_seconds": round(time.monotonic() - self.started, 3),
            "copy": self.copy, "entry_binding": FROZEN, "per_copy_limits": LIMITS, "budgets_hit": sorted(self.budgets_hit),
            "regular_files_read": self.files_read, "source_bytes_read": self.bytes_read,
            "parse_contexts": len(self.parsed), "remaining_queued_contexts": len(self.queue),
            "nodes": self.nodes, "edges": self.edges,
            "source_executions": 0, "network_requests": 0, "source_mutations": 0,
            "raw_source_exports": 0, "cookie_header_or_profile_reads": 0,
            "graph_complete": False, "browser_request_graph_reconciled": False,
            "limitations": [
                "Only exact discovered static paths inside this confirmed copy root are read; no directory enumeration or filename guessing.",
                "Literal JS discovery is conservative and context dependent. Concatenation, computed imports, route rewrites, service workers, and runtime state need actual browser observations.",
                "HTML anchors and route-map HTML/JS literals are included, but form actions and endpoints are never called; server source extensions are not read.",
                "No claim that discovered resources were used by the browser or that undiscovered resources do not exist.",
                "Outside-root, protected, missing, escaped, oversized, and budget-limited references remain unresolved frontiers; no alternate-path retries.",
                "No demo auth/payment/router behavior is approved for production by this graph.",
                "Source hashes describe this observation only; graph byte counts are not a release acceptance test.",
            ],
        }


def main():
    output = None
    probes, copy_reports = [], []
    status, code = "OBSERVED_BOUNDED_STATIC_GRAPHS", None
    try:
        require(re.fullmatch(r"[0-9a-f]{32}", FROZEN["job_id"]) is not None, "JOB_ID_NOT_FROZEN")
        for key, expected in {"CLOUD_AGENT_JOB_ID": FROZEN["job_id"], "CLOUD_AGENT_STREAM_ID": FROZEN["stream_id"], "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent", "CLOUD_AGENT_BRANCH": "main"}.items():
            require(os.environ.get(key) == expected, "ENVIRONMENT_SCOPE_MISMATCH")
        require(sys.platform == "win32" and socket.gethostname().upper() == "GARIK", "MACHINE_SCOPE_MISMATCH")
        output = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        require(output.is_absolute() and output.is_dir(), "OUTPUT_DIRECTORY_UNAVAILABLE")
        require(len(FROZEN["roots"]) == 2 and [x["id"] for x in FROZEN["roots"]] == ["desktop", "codex"], "COPY_SCOPE_MISMATCH")
        for copy in FROZEN["roots"]:
            probe = GraphProbe(copy)
            probes.append(probe)
            probe.run()
            copy_status = "OBSERVED_BOUNDED_STATIC_GRAPH_WITH_FRONTIER" if probe.budgets_hit else "OBSERVED_BOUNDED_STATIC_GRAPH"
            copy_reports.append(probe.report(copy_status, None))
        if any(p.budgets_hit for p in probes):
            status = "OBSERVED_BOUNDED_STATIC_GRAPHS_WITH_FRONTIER"
    except StopProbe as exc:
        status = "STOPPED_READ_ONLY"
        code = str(exc) if SAFE_CODE.fullmatch(str(exc)) else "VALIDATION_STOP"
    except PermissionError:
        status, code = "STOPPED_READ_ONLY", "LOCAL_ACCESS_DENIED_NO_FALLBACK"
    except Exception:
        status, code = "STOPPED_READ_ONLY", "UNEXPECTED_LOCAL_PARSER_FAILURE"
    if len(probes) > len(copy_reports):
        copy_reports.append(probes[-1].report("STOPPED_READ_ONLY", code))
    compared = []
    if len(copy_reports) == 2:
        by_copy = []
        for report in copy_reports:
            by_copy.append({n["relative_path"]: {"size_bytes": n["size_bytes"], "sha256": n["sha256"]}
                            for n in report["nodes"].values() if "relative_path" in n and "sha256" in n})
        for relative in sorted(set(by_copy[0]) | set(by_copy[1])):
            a, b = by_copy[0].get(relative), by_copy[1].get(relative)
            compared.append({"relative_path": relative, "desktop": a, "codex": b,
                             "comparison": "EXACT_BYTES_EQUAL" if a is not None and a == b else "EXACT_BYTES_DIFFER" if a is not None and b is not None else "OTHER_COPY_NOT_READ"})
    report = {
        "schema": "viksale-original-copies-static-graphs/v1", "job_id": FROZEN["job_id"],
        "status": status, "stop_code": code, "finished_at_utc": utc(), "copies": copy_reports,
        "comparison": compared, "whole_root_identity": "UNKNOWN", "graph_complete": False,
        "comparison_scope": "Only same relative paths whose bytes were read and hashed in both current observations; equal entries do not prove equal graphs or roots.",
        "source_executions": 0, "network_requests": 0, "source_mutations": 0, "raw_source_exports": 0,
        "regular_files_read": sum(p.files_read for p in probes), "source_bytes_read": sum(p.bytes_read for p in probes),
        "actual_browser_graph_reconciled": False,
    }
    if output is not None:
        raw = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        require(len(raw) <= 2 * LIMITS["report_bytes"], "OUTPUT_REPORT_BUDGET_REACHED")
        with (output / "SOURCE_STATIC_GRAPHS.json").open("xb") as handle:
            handle.write(raw)
    print(json.dumps({"status": status, "stop_code": code, "regular_files_read": report["regular_files_read"], "edges": sum(len(p.edges) for p in probes), "graph_complete": False}))
    return 0 if code is None else 2


if __name__ == "__main__":
    raise SystemExit(main())
