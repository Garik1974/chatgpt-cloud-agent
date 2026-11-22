"""Conservative, stdlib-only sanitation of EXPORT COPIES, never source files.

sanitize_bytes(path, raw) -> (new_bytes, changes, findings)
scan_secrets(path, raw) -> metadata-only findings (severity block/review/info).

No filesystem, network, subprocess, decoder, source execution or stdout use.
Unknown/malformed structures are retained for review. Callers must quarantine
block/review secret findings and must not call this module on protected files.
Rule coverage is deliberately finite; an empty finding list is not a security
certificate. Image compressed pixels/animation/color chunks are never recoded.
"""

import base64
import bisect
import collections
import hashlib
import html
from html.parser import HTMLParser
import re
import struct
import urllib.parse
import xml.etree.ElementTree as ET
import zlib

VERSION = "stage1-sanitizer/1"
MAX_TEXT = 16 * 1024 * 1024
MAX_METADATA = 8 * 1024 * 1024
TEXT_EXTENSIONS = {"html", "htm", "php", "phtml", "js", "mjs", "cjs", "jsx",
                   "ts", "tsx", "json", "md", "txt", "ini", "yaml", "yml",
                   "xml", "css", "sql", "py", "ps1", "bat", "cmd", "conf", "log", "csv"}
ARCHIVE_EXTENSIONS = {"zip", "gz", "gzip", "tgz", "tar", "7z", "rar", "bz2", "tbz2", "xz", "txz", "zst", "zstd"}
BACKUP_EXTENSIONS = {"bak", "backup", "old", "orig", "save", "chrome"}
MAX_FINDINGS = 256
RIGHTS = re.compile(r"copyright|copyleft|licen[cs]e|spdx|attribution|all rights reserved|"
                   r"creative commons|\bcc[- ]by\b|авторск|лицензи|правообладател|©", re.I)
SECRET_KEY = r"(?:password|passwd|pass|pwd|api[_-]?key|secret[_-]?key|access[_-]?token|github[_-]?token|hosting[_-]?key|authorization|(?:shop\.)?(?:pii|sign|mail)[_-]?key)"
ASSIGNMENT = re.compile(
    r"(?im)(?:(?P<kq>['\"])(?P<quoted>" + SECRET_KEY + r")(?P=kq)[ \t]{0,32}(?:=>|:|=)"
    r"|^[ \t]{0,64}(?:(?:export|const|let|var)[ \t]{1,16})?\$?(?P<bare>" + SECRET_KEY + r")[ \t]{0,32}(?:=|:))"
    r"[ \t\r\n]{0,64}(?:\"(?P<dv>(?:\\[^\r\n]|[^\"\\\r\n]){0,512})\"|'(?P<sv>(?:\\[^\r\n]|[^'\\\r\n]){0,512})')")
PLACEHOLDER = re.compile(
    r"^(?:|null|none|undefined|false|true|password|passwd|secret|test|example|demo|changeme|change_me|"
    r"your[_ -].*|insert[_ -].*|replace[_ -].*|x{4,}|\*+|<[^\r\n]*>|\$.*|\{.*\}|"
    r"ваш(?:[аеи]?)[_ -].*|вставьте[_ -].*|замените[_ -].*|укажите[_ -].*|"
    r"пароль[_ -](?:бд|базы[_ -]данных|пользователя)|пример[_ -].*)$", re.I)
TOKEN_PATTERNS = (
    ("github_token", re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("aws_access_key", re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("openai_key", re.compile(rb"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{36,}\b")),
    ("slack_token", re.compile(rb"\bxox[baprs]-[A-Za-z0-9-]{20,}\b")),
)
PRIVATE_PEM = re.compile(
    rb"-----BEGIN (?P<kind>(?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY)-----\s{1,32}"
    rb"(?P<body>[A-Za-z0-9+/= \t\r\n]{40,65536})-----END (?P=kind)-----")


def _path(path):
    return re.sub(r"[\x00-\x1f\x7f]", "?", str(path).replace("\\", "/"))[:4096]


def _finding(path, rule, severity="review", count=1, line=None):
    result = {"path": _path(path), "rule": rule, "severity": severity, "count": count}
    if line is not None:
        result["line"] = line
    return result


def _protected(path):
    parts = _path(path).lower().split("/")
    name = parts[-1]
    return (name == ".env" or name.startswith(".env.") or name.endswith(".env")
            or ".git" in parts or ".ssh" in parts
            or (len(parts) > 1 and parts[-2] == "config" and name in {"db.php", "shop.php", "db.local.php"})
            or name in {"id_rsa", "id_ed25519", "credentials.json", "cookies.sqlite", "cookies.sqlite3",
                        "cookies.txt", "cookies.json", "login data", "web data", ".git-credentials", ".netrc"}
            or name.endswith((".p12", ".pfx", ".keystore", ".key")))


def _decode(raw):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeError:
            return None
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeError:
            pass
    return None


def _kind(path, raw):
    parts = _path(path).rsplit("/", 1)[-1].lower().split(".")
    extension = parts[-1]
    if (extension in ARCHIVE_EXTENSIONS or raw.startswith((b"PK\x03\x04", b"PK\x05\x06", b"7z\xbc\xaf\x27\x1c", b"\x1f\x8b", b"BZh", b"\xfd7zXZ\x00", b"Rar!\x1a\x07"))
            or raw[257:262] == b"ustar"):
        return "archive"
    # Log contents can themselves contain PHP/HTML from requests. Never let a
    # magic string turn such records into ordinary source eligible for export.
    if ("log" in parts[1:] or ".".join(parts) in {"access_log", "error_log", "debug_log"}):
        return "log"
    if raw.startswith(b"\xff\xd8") or raw.startswith(b"\x89PNG\r\n\x1a\n") or (raw.startswith(b"RIFF") and raw[8:12] == b"WEBP"):
        return "image"
    if extension in BACKUP_EXTENSIONS and len(parts) > 2:
        extension = parts[-2]
    if b"<?php" in raw[:4096].lower() or raw[:4096].lstrip()[:3] == b"<?=":
        return "php"
    if extension in BACKUP_EXTENSIONS and re.match(rb"\s*(?:<!doctype\s+html|<html\b)", raw[:1024], re.I):
        return "html"
    return extension


def _bounded(findings):
    if len(findings) <= MAX_FINDINGS:
        return findings
    ordered = sorted(findings, key=lambda f: {"block": 0, "review": 1, "info": 2}[f["severity"]])
    return ordered[:MAX_FINDINGS - 1] + [_finding(ordered[0]["path"], "scan.findings_limit", count=len(findings) - MAX_FINDINGS + 1)]


def _rights(raw):
    for encoding in ("utf-8", "latin1", "utf-16-le", "utf-16-be"):
        if RIGHTS.search(raw.decode(encoding, errors="ignore")):
            return True
    return False


def _mask_code(text):
    """Offset-preserving masking for comments/quoted literals; no evaluation."""
    out, spans, i = list(text), [], 0
    while i < len(text):
        start = i
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = len(text) if end < 0 else end + 2
        elif text.startswith("//", i) or (text[i] == "#" and not text.startswith("#[", i)):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
        elif text[i] in "'\"`":
            quote, i = text[i], i + 1
            while i < len(text):
                if text[i] == "\\":
                    i = min(i + 2, len(text))
                elif text[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
        elif text.startswith("<<<", i):
            # Ambiguous heredoc/nowdoc: mask the remainder, never infer a safe label map.
            i = len(text)
        else:
            i += 1
            continue
        spans.append((start, i))
        for n in range(start, i):
            if out[n] not in "\r\n":
                out[n] = " "
    return "".join(out), spans


def _label_arrays(text, path):
    # Narrow, previously reviewed Keys::NAMES label table, not a filename-wide allow.
    if not _path(path).endswith("/Keys.php"):
        return []
    masked, _ = _mask_code(text)
    result = []
    for match in re.finditer(r"\bconst\s+NAMES\s*=\s*\[", masked):
        start, depth = match.end() - 1, 0
        for pos in range(start, len(masked)):
            depth += (masked[pos] == "[") - (masked[pos] == "]")
            if depth == 0:
                result.append((start, pos))
                break
    return result


def scan_secrets(path, raw):
    """Return metadata only; never values, snippets, token hashes or raw URLs."""
    if _protected(path):
        return [_finding(path, "secret.protected_path", "block")]
    kind = _kind(path, raw)
    if kind == "archive":
        return [_finding(path, "archives.need_member_review")]
    if kind == "log":
        return [_finding(path, "secret.log_content_requires_review")]
    if (kind in TEXT_EXTENSIONS or kind in BACKUP_EXTENSIONS) and len(raw) > MAX_TEXT:
        return [_finding(path, "secret.text_scan_limit")]
    findings = []
    for label, pattern in TOKEN_PATTERNS:
        count = sum(1 for _ in pattern.finditer(raw))
        if count:
            findings.append(_finding(path, "secret." + label, "block", count))
    for match in PRIVATE_PEM.finditer(raw):
        try:
            decoded = base64.b64decode(re.sub(rb"\s+", b"", match["body"]), validate=True)
            if len(decoded) >= 32:
                findings.append(_finding(path, "secret.private_key", "block"))
                break
        except (ValueError, base64.binascii.Error):
            pass
    if kind not in TEXT_EXTENSIONS and kind not in BACKUP_EXTENSIONS:
        return findings
    if len(raw) > MAX_TEXT:
        return findings + [_finding(path, "secret.text_scan_limit")]
    text = _decode(raw)
    if text is None:
        return findings + [_finding(path, "secret.text_encoding_unknown")]
    labels = _label_arrays(text, path)
    for match in ASSIGNMENT.finditer(text):
        value = (match["dv"] if match["dv"] is not None else match["sv"]).strip()
        key = (match["quoted"] or match["bare"]).lower()
        if len(value) < 4 or PLACEHOLDER.fullmatch(value):
            continue
        if key == "authorization" and value.lower() in {"bearer", "basic", "digest", "token"}:
            continue
        if re.fullmatch(r"([\"'])[ \t]*\+[ \t]*[A-Za-z_][A-Za-z0-9_]*[ \t]*\+[ \t]*\1", value):
            continue
        if re.search(r"process\.env|os\.environ|getenv\(|\$\{|window\.|document\.", value, re.I):
            continue
        line = text.count("\n", 0, match.start()) + 1
        if (any(a < match.start() < b for a, b in labels)
                and re.search(r"[А-Яа-яЁё]", value) and re.search(r"\s", value)
                and not re.search(r"[A-Za-z0-9+/=_-]{20,}", value)):
            findings.append(_finding(path, "secret.reviewed_names_label", "info", line=line))
        else:
            findings.append(_finding(path, "secret.literal_credential_candidate", "review", line=line))
        if len(findings) >= MAX_FINDINGS:
            findings.append(_finding(path, "secret.assignment_scan_limit"))
            break
    return _bounded(findings)


def _tracker(url, resource):
    try:
        decoded = html.unescape(url.strip())
        if any(x in decoded for x in ("<?", "${", "{{", "\\")):
            return None
        parsed = urllib.parse.urlsplit("https:" + decoded if decoded.startswith("//") else decoded)
        if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
            return None
        host, path = (parsed.hostname or "").lower().rstrip("."), parsed.path
    except ValueError:
        return None
    if resource == "script":
        if host in {"www.google-analytics.com", "ssl.google-analytics.com", "google-analytics.com"} and path in {"/analytics.js", "/ga.js"}:
            return "google_analytics"
        if host == "www.googletagmanager.com" and path == "/gtag/js":
            return "google_tag"
        if host in {"mc.yandex.ru", "mc.yandex.com"} and path in {"/metrika/tag.js", "/metrika/watch.js"}:
            return "yandex_metrica"
        if host == "connect.facebook.net" and re.fullmatch(r"/[A-Za-z_-]+/fbevents\.js", path):
            return "facebook_pixel"
        if host == "www.clarity.ms" and re.fullmatch(r"/tag/[A-Za-z0-9]+", path):
            return "clarity"
        if host == "static.hotjar.com" and re.fullmatch(r"/c/hotjar-[0-9]+\.js", path):
            return "hotjar"
        if host == "plausible.io" and re.fullmatch(r"/js/script(?:\.[A-Za-z.-]+)?\.js", path):
            return "plausible"
    if resource == "pixel":
        if host in {"www.google-analytics.com", "ssl.google-analytics.com", "google-analytics.com"} and path in {"/collect", "/j/collect", "/g/collect"}:
            return "google_analytics"
        if host in {"mc.yandex.ru", "mc.yandex.com"} and re.fullmatch(r"/watch/[0-9]+/?", path):
            return "yandex_metrica"
        if host in {"www.facebook.com", "facebook.com"} and path.rstrip("/") == "/tr":
            return "facebook_pixel"
        if host == "counter.yadro.ru" and path.rstrip("/") == "/hit":
            return "liveinternet"
        if host == "top-fwz1.mail.ru" and path.rstrip("/") == "/counter":
            return "mailru_counter"
    return None


URL_LITERAL = re.compile(r"(?:https?:)?//[^\s'\"<>`]+", re.I)
TRACKER_APIS = {
    "google_analytics": (r"ga", r"_gaq\s*\.\s*push"),
    "google_tag": (r"gtag",),
    "yandex_metrica": (r"ym", r"Ya\s*\.\s*Metrika2?"),
    "facebook_pixel": (r"fbq",),
    "clarity": (r"clarity",),
    "hotjar": (r"hj",),
    "plausible": (r"plausible",),
}


def _js_edits(text, offset=0):
    masked, _ = _mask_code(text)
    edits = []
    # Only complete expression statements with literal arguments are removed.
    pattern = re.compile(r"(?m)^[ \t]*(?P<call>(?:window\.)?navigator\.sendBeacon)\s*\(\s*(?P<q>['\"])(?P<url>[^'\"\r\n]+)(?P=q)\s*(?:,\s*(['\"])(?:\\[^\r\n]|(?!\4)[^\\\r\n])*?\4\s*)?\)\s*;[ \t]*(?=\r?$)")
    for match in pattern.finditer(text):
        if masked[match.start("call"):match.end("call")] != match["call"]:
            continue
        vendor = _tracker(match["url"], "pixel")
        if vendor and not RIGHTS.search(match.group()):
            edits.append((offset + match.start(), offset + match.end(), ";", "tracker.beacon." + vendor))
    image = re.compile(r"(?m)^[ \t]*(?P<call>\(?new\s+Image\s*\(\s*\)\)?\.src)\s*=\s*(?P<q>['\"])(?P<url>[^'\"\r\n]+)(?P=q)\s*;[ \t]*(?=\r?$)")
    for match in image.finditer(text):
        vendor = _tracker(match["url"], "pixel")
        if vendor and masked[match.start("call"):match.end("call")] == match["call"] and not RIGHTS.search(match.group()):
            edits.append((offset + match.start(), offset + match.end(), ";", "tracker.pixel_expression." + vendor))
    return edits


def _mask_php(text):
    out, cursor = list(text), 0
    opening_pattern = re.compile(r"<\?(?!xml\b)", re.I)
    while True:
        opening = opening_pattern.search(text, cursor)
        if not opening:
            break
        start, cursor = opening.start(), opening.end()
        # One forward scan; repeatedly lexing the entire remaining template
        # would become quadratic on pages with many PHP islands.
        while cursor < len(text):
            if text.startswith("?>", cursor):
                cursor += 2
                break
            if text.startswith("/*", cursor):
                end = text.find("*/", cursor + 2)
                cursor = len(text) if end < 0 else end + 2
            elif text.startswith("//", cursor) or (text[cursor] == "#" and not text.startswith("#[", cursor)):
                end = text.find("\n", cursor)
                end = len(text) if end < 0 else end
                closing = text.find("?>", cursor, end)
                if closing >= 0:
                    cursor = closing + 2
                    break
                cursor = end
            elif text[cursor] in "'\"`":
                quote, cursor = text[cursor], cursor + 1
                while cursor < len(text):
                    if text[cursor] == "\\":
                        cursor = min(cursor + 2, len(text))
                    elif text[cursor] == quote:
                        cursor += 1
                        break
                    else:
                        cursor += 1
            elif text.startswith("<<<", cursor):
                cursor = len(text)  # Ambiguous heredoc: preserve the remainder.
            else:
                cursor += 1
        for n in range(start, cursor):
            if out[n] not in "\r\n":
                out[n] = " "
    return "".join(out)


class _HTML(HTMLParser):
    def __init__(self, path, source):
        super().__init__(convert_charrefs=False)
        self.path, self.source = path, source
        self.lines = [0] + [m.end() for m in re.finditer("\n", source)]
        self.edits, self.findings, self.script = [], [], None

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, pairs):
        start, raw_tag = self.position(), self.get_starttag_text()
        attrs = dict(pairs)
        duplicate = len(attrs) != len(pairs)
        if tag == "script":
            self.script = (start, start + len(raw_tag), attrs, duplicate)
        if tag == "img":
            vendor = _tracker(attrs.get("src") or "", "pixel")
            if vendor and not duplicate and not any(k.startswith("on") for k in attrs) and not RIGHTS.search(raw_tag):
                self.edits.append((start, start + len(raw_tag), "", "tracker.pixel." + vendor))
            elif vendor:
                self.findings.append(_finding(self.path, "tracker.pixel_complex_markup", line=self.getpos()[0]))
            elif attrs.get("width") == "1" and attrs.get("height") == "1" and (attrs.get("src") or "").startswith(("http:", "https:", "//")):
                self.findings.append(_finding(self.path, "tracker.unknown_one_pixel_image", line=self.getpos()[0]))

    def handle_startendtag(self, tag, attrs):
        if tag == "img":
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag != "script" or self.script is None:
            return
        start, body, attrs, duplicate = self.script
        end_start = self.position()
        closing = self.source.find(">", end_start)
        if closing < 0:
            return
        content = self.source[body:end_start]
        vendor = _tracker(attrs.get("src") or "", "script")
        if vendor and not duplicate and not content.strip() and not any(k.startswith("on") for k in attrs) and not RIGHTS.search(self.source[start:closing + 1]):
            self.edits.append((start, closing + 1, "", "tracker.script." + vendor))
        elif vendor:
            self.findings.append(_finding(self.path, "tracker.script_complex_markup", line=bisect.bisect_right(self.lines, start)))
        elif not attrs.get("src"):
            self.edits.extend(_js_edits(content, body))
        self.script = None


def _text(path, raw):
    text = raw.decode("latin1")  # byte-preserving indexing; only ASCII syntax is rewritten.
    findings, edits = [], []
    extension = _kind(path, raw)
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw, {}, [_finding(path, "tracker.utf16_requires_review")]
    if extension in {"html", "htm", "php", "phtml"}:
        parser = _HTML(path, text)
        parser.feed(_mask_php(text))
        parser.close()
        edits, findings = parser.edits, parser.findings
    elif extension in {"js", "mjs", "cjs"}:
        edits = _js_edits(text)
    removed_loaders = {rule.removeprefix("tracker.script.") for _, _, _, rule in edits
                       if rule.startswith("tracker.script.")}
    if removed_loaders:
        executable, _ = _mask_code(_mask_php(text))
        for vendor in sorted(removed_loaders):
            names = TRACKER_APIS.get(vendor, ())
            if not names:
                continue
            pattern = re.compile(r"(?<![\w$.])(?:window\s*\.\s*)?(?:" + "|".join(names) + r")\s*\(")
            calls = [m for m in pattern.finditer(executable)
                     if not any(a <= m.start() < b for a, b, _, _ in edits)]
            if calls:
                findings.append(_finding(path, "tracker.remaining_api_after_loader." + vendor,
                                         count=len(calls), line=text.count("\n", 0, calls[0].start()) + 1))
    for match in URL_LITERAL.finditer(text):
        if any(a <= match.start() < b for a, b, _, _ in edits):
            continue
        vendor = _tracker(match.group(), "script") or _tracker(match.group(), "pixel")
        if vendor:
            findings.append(_finding(path, "tracker.remaining_known_reference", line=text.count("\n", 0, match.start()) + 1))
        elif "www.googletagmanager.com/gtm.js" in match.group():
            findings.append(_finding(path, "tracker.tag_manager_requires_review", line=text.count("\n", 0, match.start()) + 1))
        if len(findings) >= MAX_FINDINGS:
            findings.append(_finding(path, "tracker.reference_scan_limit"))
            break
    if len(edits) > 2000:
        return raw, {}, [_finding(path, "tracker.edit_limit", count=len(edits))]
    counts, previous = collections.Counter(), len(text) + 1
    for start, end, replacement, rule in sorted(edits, reverse=True):
        if end > previous:
            raise ValueError("overlapping_text_edits")
        text = text[:start] + replacement + text[end:]
        counts[rule] += 1
        previous = start
    return text.encode("latin1"), counts, findings


def _xmp_removable(data):
    if len(data) > MAX_METADATA or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        return False, "metadata.xmp_complex_xml"
    if _rights(data):
        return False, "metadata.xmp_rights_preserved"
    try:
        root = ET.fromstring(data.strip(b"\x00 \t\r\n"))
    except ET.ParseError:
        return False, "metadata.xmp_unparsed"
    protected = {"creator", "rights", "usageterms", "webstatement", "credit", "source", "author",
                 "description", "title", "orientation", "iccprofile", "colorspace", "gamma"}
    for element in root.iter():
        for name in (element.tag, *element.attrib):
            local = name.rsplit("}", 1)[-1].lower()
            if name == "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}Description":
                continue  # RDF container, not an author's dc:description.
            if local in protected or "gainmap" in name.lower() or "hdrgm" in name.lower():
                return False, "metadata.xmp_rights_or_rendering_preserved"
    return True, None


TIFF_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}
IFD0_KEEP = {0x010E, 0x0112, 0x011A, 0x011B, 0x0128, 0x012D, 0x013B, 0x013E,
             0x013F, 0x0211, 0x0212, 0x0213, 0x0214, 0x8298, 0x9C9D}
EXIF_KEEP = {0x9000, 0x9286, 0xA001, 0xA500}


def _exif(data):
    """Rebuild classic TIFF metadata; drop GPS/device/timestamps/thumbnails.

    Retain orientation, resolution/color interpretation, description, Artist,
    Copyright and UserComment. Unknown rights-bearing tags preserve the packet.
    """
    prefix = b"Exif\0\0" if data.startswith(b"Exif\0\0") else b""
    body = data[len(prefix):]
    if len(body) < 8 or len(body) > MAX_METADATA or body[:2] not in (b"II", b"MM"):
        return data, "metadata.exif_unparsed"
    endian = "<" if body[:2] == b"II" else ">"
    u16 = lambda p: struct.unpack_from(endian + "H", body, p)[0]
    u32 = lambda p: struct.unpack_from(endian + "I", body, p)[0]
    if u16(2) != 42:
        return data, "metadata.exif_tiff_variant"
    seen, groups = set(), {}

    def read_ifd(offset, name):
        if not offset:
            return
        if offset in seen or len(seen) >= 16 or offset + 2 > len(body):
            raise ValueError("bad_ifd")
        seen.add(offset)
        count = u16(offset)
        if count > 4096 or offset + 2 + count * 12 + 4 > len(body):
            raise ValueError("bad_ifd_size")
        result = []
        for n in range(count):
            p = offset + 2 + n * 12
            tag, kind, number = u16(p), u16(p + 2), u32(p + 4)
            if kind not in TIFF_SIZES or number > MAX_METADATA:
                raise ValueError("bad_tiff_type")
            size = TIFF_SIZES[kind] * number
            start = p + 8 if size <= 4 else u32(p + 8)
            if start + size > len(body):
                raise ValueError("bad_tiff_value")
            value = body[start:start + size]
            if tag in {0x8769, 0x8825, 0xA005}:
                if kind != 4 or number != 1:
                    raise ValueError("bad_ifd_pointer")
                read_ifd(u32(p + 8), {0x8769: "exif", 0x8825: "gps", 0xA005: "interop"}[tag])
            elif tag == 0x014A:
                raise ValueError("subifds_unsupported")
            else:
                result.append((tag, kind, number, value))
        groups[name] = result
        following = u32(offset + 2 + count * 12)
        if following:
            read_ifd(following, "thumbnail")

    try:
        read_ifd(u32(4), "main")
        main = [x for x in groups.get("main", []) if x[0] in IFD0_KEEP]
        exif = [x for x in groups.get("exif", []) if x[0] in EXIF_KEEP]
        # Unsupported interop metadata can affect color interpretation.
        if groups.get("interop"):
            return data, "metadata.exif_interop_preserved"
        for name, entries in groups.items():
            for entry in entries:
                kept = (name == "main" and entry[0] in IFD0_KEEP) or (name == "exif" and entry[0] in EXIF_KEEP)
                if not kept and _rights(entry[3]):
                    return data, "metadata.exif_unknown_rights_preserved"
        for tag, kind, count, value in main:
            if tag == 0x0112 and (kind != 3 or count != 1 or not 1 <= struct.unpack(endian + "H", value)[0] <= 8):
                return data, "metadata.exif_orientation_unparsed"
        if not main and not exif:
            return b"", None
        # New offsets are internal to the rebuilt TIFF; no orphaned old values remain.
        main_count = len(main) + bool(exif)
        exif_offset = 8 + 2 + main_count * 12 + 4
        extra_start = exif_offset + (2 + len(exif) * 12 + 4 if exif else 0)
        extra = bytearray()
        if exif:
            main.append((0x8769, 4, 1, struct.pack(endian + "I", exif_offset)))

        def encode_ifd(entries):
            result = bytearray(struct.pack(endian + "H", len(entries)))
            for tag, kind, count, value in sorted(entries):
                result.extend(struct.pack(endian + "HHI", tag, kind, count))
                if len(value) <= 4:
                    result.extend(value.ljust(4, b"\0"))
                else:
                    result.extend(struct.pack(endian + "I", extra_start + len(extra)))
                    extra.extend(value)
                    if len(extra) % 2:
                        extra.append(0)
            result.extend(b"\0" * 4)
            return bytes(result)

        first = encode_ifd(main)
        second = encode_ifd(exif) if exif else b""
        rebuilt = prefix + body[:2] + struct.pack(endian + "HI", 42, 8) + first + second + extra
        return bytes(rebuilt), None
    except (ValueError, struct.error, OverflowError):
        return data, "metadata.exif_unparsed"


def _jpeg(path, raw):
    pieces, pos, eoi = [raw[:2]], 2, False
    counts, findings = collections.Counter(), []
    while pos < len(raw):
        start = pos
        if raw[pos] != 255:
            raise ValueError("jpeg_marker")
        while pos < len(raw) and raw[pos] == 255:
            pos += 1
        if pos >= len(raw):
            raise ValueError("jpeg_truncated")
        marker, pos = raw[pos], pos + 1
        if marker == 0xD9:
            pieces.append(raw[start:pos])
            if pos != len(raw):
                return raw, {}, [_finding(path, "metadata.jpeg_trailing_data")]
            eoi = True
            break
        if marker in {0, 0xD8} or 0xD0 <= marker <= 0xD7:
            raise ValueError("jpeg_marker_order")
        if marker == 1:
            pieces.append(raw[start:pos])
            continue
        if pos + 2 > len(raw):
            raise ValueError("jpeg_length")
        size = int.from_bytes(raw[pos:pos + 2], "big")
        if size < 2 or pos + size > len(raw):
            raise ValueError("jpeg_segment")
        payload, end = raw[pos + 2:pos + size], pos + size
        replacement = payload
        if marker == 0xE2 and payload.startswith(b"MPF\0"):
            return raw, {}, [_finding(path, "metadata.jpeg_mpf_offsets_require_review")]
        if marker == 0xE1 and payload.startswith(b"Exif\0\0"):
            replacement, finding = _exif(payload)
            if finding:
                findings.append(_finding(path, finding))
            if replacement != payload:
                counts["metadata.exif_rebuilt"] += 1
        elif marker == 0xE1 and payload.startswith(b"http://ns.adobe.com/xap/1.0/\0"):
            removable, finding = _xmp_removable(payload.split(b"\0", 1)[1])
            if removable:
                replacement = b""
                counts["metadata.xmp_removed"] += 1
            else:
                findings.append(_finding(path, finding, "info" if "preserved" in finding else "review"))
        elif marker == 0xE1 and payload.startswith(b"http://ns.adobe.com/xmp/extension/"):
            return raw, {}, [_finding(path, "metadata.extended_xmp_requires_review")]
        elif marker in {0xFE, 0xED}:
            findings.append(_finding(path, "metadata.jpeg_comment_or_iptc_preserved", "info"))
        if replacement == payload:
            pieces.append(raw[start:end])
        elif replacement:
            pieces.append(raw[start:pos] + (len(replacement) + 2).to_bytes(2, "big") + replacement)
        pos = end
        if marker == 0xDA:
            scan_start = pos
            while True:
                marker_start = raw.find(b"\xff", pos)
                if marker_start < 0:
                    raise ValueError("jpeg_missing_eoi")
                cursor = marker_start + 1
                while cursor < len(raw) and raw[cursor] == 255:
                    cursor += 1
                if cursor >= len(raw):
                    raise ValueError("jpeg_scan_truncated")
                if raw[cursor] == 0 or 0xD0 <= raw[cursor] <= 0xD7:
                    pos = cursor + 1
                    continue
                pieces.append(raw[scan_start:marker_start])
                pos = marker_start
                break
    if not eoi:
        raise ValueError("jpeg_no_eoi")
    return b"".join(pieces), counts, findings


def _inflate(data):
    decoder = zlib.decompressobj()
    result = decoder.decompress(data, MAX_METADATA + 1)
    if len(result) > MAX_METADATA or decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
        raise ValueError("metadata_compression_limit")
    return result


def _png_text(kind, data):
    if len(data) > MAX_METADATA:
        raise ValueError("png_text_limit")
    key, rest = data.split(b"\0", 1)
    if not 1 <= len(key) <= 79:
        raise ValueError("png_keyword")
    if kind == b"tEXt":
        return key.lower(), rest
    if kind == b"zTXt":
        if not rest or rest[0] != 0:
            raise ValueError("png_compression")
        return key.lower(), _inflate(rest[1:])
    if len(rest) < 2 or rest[0] not in {0, 1} or rest[1] != 0:
        raise ValueError("png_itxt")
    flag = rest[0]
    _, _, text = rest[2:].split(b"\0", 2)
    return key.lower(), _inflate(text) if flag else text


def _png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def _png(path, raw):
    pos, result, counts, findings = 8, [raw[:8]], collections.Counter(), []
    seen_header, seen_data, ended = False, False, False
    while pos < len(raw):
        if pos + 12 > len(raw):
            raise ValueError("png_truncated")
        size = int.from_bytes(raw[pos:pos + 4], "big")
        kind, end = raw[pos + 4:pos + 8], pos + size + 12
        if end > len(raw):
            raise ValueError("png_chunk_size")
        data = raw[pos + 8:end - 4]
        if zlib.crc32(kind + data) & 0xFFFFFFFF != int.from_bytes(raw[end - 4:end], "big"):
            raise ValueError("png_crc")
        if not seen_header:
            if kind != b"IHDR" or len(data) != 13:
                raise ValueError("png_header")
            seen_header = True
        replacement = data
        if kind == b"eXIf":
            replacement, finding = _exif(data)
            if finding:
                findings.append(_finding(path, finding))
            if replacement != data:
                counts["metadata.exif_rebuilt"] += 1
        elif kind == b"tIME":
            replacement = None
            counts["metadata.png_timestamp_removed"] += 1
        elif kind in {b"tEXt", b"zTXt", b"iTXt"}:
            try:
                key, value = _png_text(kind, data)
                if key == b"xml:com.adobe.xmp":
                    remove, finding = _xmp_removable(value)
                    if remove:
                        replacement = None
                        counts["metadata.xmp_removed"] += 1
                    elif finding:
                        findings.append(_finding(path, finding, "info" if "preserved" in finding else "review"))
                elif (key in {b"software", b"creation time", b"date:create", b"date:modify", b"date:timestamp", b"hostcomputer"}
                      or key.startswith(b"gps")) and not _rights(value):
                    replacement = None
                    counts["metadata.png_technical_text_removed"] += 1
                else:
                    findings.append(_finding(path, "metadata.png_text_preserved", "info"))
            except (ValueError, zlib.error):
                findings.append(_finding(path, "metadata.png_text_unparsed"))
        if replacement == data:
            result.append(raw[pos:end])
        elif replacement:
            result.append(_png_chunk(kind, replacement))
        seen_data |= kind == b"IDAT"
        if kind == b"IEND":
            if data or end != len(raw):
                raise ValueError("png_end")
            ended = True
            break
        pos = end
    if not ended or not seen_data:
        raise ValueError("png_incomplete")
    return b"".join(result), counts, findings


def _webp_chunk(kind, data):
    return kind + struct.pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")


def _webp(path, raw):
    if int.from_bytes(raw[4:8], "little") + 8 != len(raw):
        raise ValueError("webp_riff_size")
    chunks, counts, findings, pos = [], collections.Counter(), [], 12
    metadata_seen = collections.Counter()
    while pos < len(raw):
        if pos + 8 > len(raw):
            raise ValueError("webp_truncated")
        kind, size = raw[pos:pos + 4], int.from_bytes(raw[pos + 4:pos + 8], "little")
        end = pos + 8 + size + size % 2
        if end > len(raw) or (size % 2 and raw[end - 1] != 0):
            raise ValueError("webp_chunk")
        data = raw[pos + 8:pos + 8 + size]
        replacement = data
        if kind in {b"EXIF", b"XMP ", b"VP8X"}:
            metadata_seen[kind] += 1
            if metadata_seen[kind] > 1:
                raise ValueError("webp_duplicate_metadata")
        if kind == b"EXIF":
            replacement, finding = _exif(data)
            if finding:
                findings.append(_finding(path, finding))
            if replacement != data:
                counts["metadata.exif_rebuilt"] += 1
        elif kind == b"XMP ":
            remove, finding = _xmp_removable(data)
            if remove:
                replacement = b""
                counts["metadata.xmp_removed"] += 1
            elif finding:
                findings.append(_finding(path, finding, "info" if "preserved" in finding else "review"))
        if replacement == data:
            chunks.append((kind, raw[pos:end]))
        elif replacement:
            chunks.append((kind, _webp_chunk(kind, replacement)))
        pos = end
    kinds = {kind for kind, _ in chunks}
    if not kinds.intersection({b"VP8 ", b"VP8L", b"ANMF"}):
        raise ValueError("webp_no_image")
    for n, (kind, chunk) in enumerate(chunks):
        if kind == b"VP8X":
            data = bytearray(chunk[8:])
            if len(data) != 10:
                raise ValueError("webp_vp8x")
            data[0] = (data[0] & ~0x0C) | (0x08 if b"EXIF" in kinds else 0) | (0x04 if b"XMP " in kinds else 0)
            chunks[n] = (kind, _webp_chunk(kind, bytes(data)))
    payload = b"WEBP" + b"".join(chunk for _, chunk in chunks)
    return b"RIFF" + struct.pack("<I", len(payload)) + payload, counts, findings


def _unreviewed_metadata_format(path, raw):
    """Recognize formats deliberately outside this version's metadata editor."""
    extension = _path(path).lower().rsplit("/", 1)[-1].rsplit(".", 1)[-1]
    if extension in {"avif", "avifs"}:
        return "avif"
    if extension == "pdf" or raw.startswith(b"%PDF-"):
        return "pdf"
    if extension in {"svg", "svgz"} or re.match(rb"\s*(?:<\?xml\b[^>]*>\s*)?<svg\b", raw[:4096], re.I):
        return "svg"
    if extension == "gif" or raw.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if extension in {"mp4", "m4v"}:
        return "mp4"
    if raw[4:8] == b"ftyp":
        size = int.from_bytes(raw[:4], "big")
        brands = [raw[8:12]] + [raw[n:n + 4] for n in range(16, min(size, len(raw), 4096) - 3, 4)]
        return "avif" if any(b in {b"avif", b"avis"} for b in brands) else "iso_bmff"
    return None


def sanitize_bytes(path, raw):
    """Pure export transformation; changes contain whole-file before/after SHA.

    Secret candidates are never modified or hashed. A review finding is not a
    permission to publish: caller policy decides how to handle each finding.
    """
    if not isinstance(raw, bytes):
        raise TypeError("raw_must_be_bytes")
    findings = scan_secrets(path, raw)
    unreviewed_format = _unreviewed_metadata_format(path, raw)
    if unreviewed_format:
        finding = _finding(path, "metadata.format_review")
        finding["format"] = unreviewed_format
        return raw, [], _bounded(findings + [finding])
    if any(f["severity"] in {"block", "review"} and (f["rule"].startswith("secret.") or f["rule"].startswith("archives.")) for f in findings):
        return raw, [], findings
    try:
        if raw.startswith(b"\xff\xd8"):
            cleaned, counts, extra = _jpeg(path, raw)
        elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
            cleaned, counts, extra = _png(path, raw)
        elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
            cleaned, counts, extra = _webp(path, raw)
        elif _kind(path, raw) in {"html", "htm", "php", "phtml", "js", "mjs", "cjs"} and len(raw) <= MAX_TEXT:
            cleaned, counts, extra = _text(path, raw)
        else:
            return raw, [], findings
    except (ValueError, IndexError, struct.error, zlib.error, OverflowError, RecursionError):
        return raw, [], findings + [_finding(path, "sanitize.unparsed_structure_retained")]
    findings = _bounded(findings + extra)
    if cleaned == raw:
        return raw, [], findings
    before, after = hashlib.sha256(raw).hexdigest(), hashlib.sha256(cleaned).hexdigest()
    changes = [{"path": _path(path), "rule": rule, "count": count,
                "sha256_before": before, "sha256_after": after,
                "bytes_before": len(raw), "bytes_after": len(cleaned)}
               for rule, count in sorted(counts.items()) if count]
    if not changes:
        return raw, [], findings + [_finding(path, "sanitize.unlogged_change_rejected")]
    return cleaned, changes, findings
