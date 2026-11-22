"""Prepare exact Markdown export copies; originals and target remain unchanged.

Only pinned source ranges are replaced. Frozen scanners are called unchanged.
Nonsecret syntax is resolved for these three pinned contents only, with an
explicit receipt for every finding. Any unproved finding prevents copy output.
No original literal, cookie, per-literal hash, arbitrary context, or native
subprocess output is returned. There is no network or project-code execution.
"""
import collections
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import stat
import time

PLAN_SHA256 = "ca4aed16696337f3c067ad5ee2ae0c8a38294b674667a0387def21b3b9ae974e"
RECORD_SHA256 = "b5041aa5b27ad7c7e400ab76254a87f812a56d9dfe950b28274d94f23bce173f"
ROOTS = {
    "КОД ВС интернет магазин/": r"C:\Users\igor_\Desktop\КОД ВС интернет магазин",
    "интернет-магазин/": r"C:\Users\igor_\Desktop\интернет-магазин",
    "АДМИНКА интернет магазина/": r"C:\Users\igor_\Desktop\АДМИНКА интернет магазина",
}
SOURCE_PINS = {
    "28395d0109b5c888dafcf9c5018df62158b80ddb733e405f4ed35ee99b2fdebe":
        (70039, "42662efc47674de517a07354e156cc6312504130", "ОТЧЁТЫ/15_ИСПРАВЛЕНО.md", 2),
    "6113ecd2de7307c8aedea1b4637e8e52727bfae5c8b90bf60582a5062e986282":
        (36836, "2c568b9dba27a4e62ce0a4c775eeeab3f2dba60f", "install/INSTALL.md", 3),
    "758b96d431b82a34d8e0c9983dba88fecbb1be2cd60a83450c8328429ac8145c":
        (17893, "13b0e395b3888301cae7013b9b30f18b3fba429d", "ОТЧЁТЫ/01_Безопасность_и_чистка.md", 2),
}
MODULE_PINS = {
    "sanitize_export.py": "ddb06d1747baba0ba4a3c289742894b2910ae53e5aca40c9b77a0a456ba983ae",
    "scan_secrets_v3.py": "b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab",
    "sanitize_media_extended.py": "62c8d127c13d5f2a0929efc29b6e43f34fb73b05827d78b9c88b0d954f157bfe",
    "scoped_scan_driver.py": "84879417ea751984a10f582d20bf8002b4d26cfd60c2a374ffae0c2cc94a5dba",
    "additional_telemetry_gate.py": "2bc48b1829170a0b603939e9b608ee29fda5a90775ec5b0609e6c98a3cdc4f53",
    "markdown_review_job.py": "887c95891fa99b12acd89ee7c912740028e0b02fb5ae2bcab3606510097a7173",
    "markdown_remaining_helper.py": "2e52640d372d4fcf037d876affd44872e629468c6322a0d083aabe2bc12fa1c0",
    "md7_metadata_probe.py": "783e9dc6cf2a6040101b9a745d03db11d84a259faf502d56517ce5ffc2b50d88",
}
LEXER = {"secret.v3.unterminated_comment", "secret.v3.unterminated_literal"}
HEURISTICS = {"markdown.credential_label_value", "markdown.header_candidate",
              "markdown.opaque_token_requires_review"}
PLACEHOLDER = "YOUR_VALUE"
PUBLIC_SECURITY_PATTERN_WORDS = {"script", "style", "img", "svg", "src", "href", "onerror", "onload", "onclick",
    "alert", "confirm", "prompt", "javascript", "document", "cookie", "window", "location", "x", "xss", "s", "w", "b", "d", "$",
    r"\s", r"\w", r"\b", r"\d", r"on\w"}
PUBLIC_PROSE_ACRONYMS = {"api", "url", "uri", "php", "sql", "css", "dom", "jwt", "sdk", "cli", "csp", "id",
    "pdo", "csv", "xml", "xss", "xhr", "ssl", "tls", "tcp", "udp", "ftp", "ssh", "dns", "cdn", "utf",
    "get", "put", "env", "sku", "pvz", "rsa", "aes", "npm", "orm", "mvc", "cms", "spa", "pwa", "pdf",
    "png", "jpg", "gif", "svg", "zip", "tar", "git", "tsv", "xsl", "rpc", "ipc", "cpu", "gpu", "ооп"}
PUBLIC_INFLECTION_SUFFIXES = {"и", "ы", "ов", "ам", "ами", "ах", "ом", "е", "а", "у", "s",
    "шки", "шек", "шкам", "шками", "шках", "шный", "шная", "шные", "шных", "шным", "шного", "шному", "шными"}
PUBLIC_FILE_REFERENCES = {
    "tools/fix_money_data_2610.php", "tools/fix_attrs_adult_2610.php",
    "sql/022_commission_rates.sql", "sql/026_defects_markdown.php",
    "sql/026_defects_markdown.sql", "sql/028_account_settings.sql",
    "sql/035_consents_publish.sql", "sql/041_logistics_orders.sql",
}
MAX_SOURCE = 128 * 1024
MAX_INPUT = 1024 * 1024
MAX_REPORT = 4 * 1024 * 1024
MAX_DETAILS = 512


def require(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def multiset(rows):
    """Group comparisons omit only path; all other fields and duplicates stay."""
    return collections.Counter(canonical({k: v for k, v in row.items() if k != "path"}) for row in rows)


def require_finding_paths(findings, repository_path):
    require(isinstance(findings, list)
            and all(isinstance(f, dict) and f.get("path") == repository_path for f in findings),
            "original_finding_path_mismatch")


def path_key(value):
    return ntpath.normcase(ntpath.normpath(str(value)))


def overlapping_source(value):
    key = path_key(value)
    return any(key == path_key(root) or key.startswith(path_key(root) + "\\") for root in ROOTS.values())


def no_reparse(path):
    for item in (path, *path.parents):
        s = item.lstat()
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s, "st_file_attributes", 0) & 0x400,
                "reparse_path_forbidden")


def identity(s):
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_mode,
            getattr(s, "st_file_attributes", 0))


def read_regular(path, maximum):
    no_reparse(path)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= maximum, "file_type_or_size_invalid")
    with path.open("rb") as handle:
        opened = os.fstat(handle.fileno())
        require(stat.S_ISREG(opened.st_mode) and identity(opened)[:4] == identity(before)[:4], "opened_file_identity_changed")
        raw = handle.read(maximum + 1)
        opened = os.fstat(handle.fileno())
        require(stat.S_ISREG(opened.st_mode) and identity(opened)[:4] == identity(before)[:4], "file_changed_while_open")
    require(len(raw) == before.st_size and identity(path.lstat()) == identity(before), "file_changed_during_read")
    no_reparse(path)
    return raw, identity(before)


def source_read(row):
    prefix = next((p for p in ROOTS if row["repository_path"].startswith(p)), None)
    pin = SOURCE_PINS.get(row["sha256"])
    require(prefix is not None and pin is not None, "source_scope_invalid")
    size, blob, relative, count = pin
    require(row["repository_path"] == prefix + relative
            and (count == 3 or prefix != "АДМИНКА интернет магазина/"), "source_path_not_pinned")
    expected = ntpath.join(ROOTS[prefix], *relative.split("/"))
    require(row["source_path"] == expected and ntpath.normpath(expected) == expected,
            "source_mapping_invalid")
    raw, ident = read_regular(Path(expected), MAX_SOURCE)
    require((len(raw), sha(raw), git_sha(raw), str(ident[3])) ==
            (size, row["sha256"], blob, row["mtime_ns"]), "source_pins_changed")
    return raw, ident


def decode_exact(raw):
    text = raw.decode("utf-8-sig", "strict")
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    require(bom + text.encode("utf-8") == raw, "source_encoding_roundtrip_failed")
    return text, bom


def newline_signature(text):
    return re.findall(r"\r\n|\r|\n|\u2028|\u2029", text)


def apply_exact_edits(raw, group):
    text, bom = decode_exact(raw)
    edits = group["edits"]
    chunks, cursor, changes, shift = [], 0, [], 0
    for edit in edits:
        start, end = edit["start"], edit["end"]
        require(type(start) is int and type(end) is int and cursor <= start < end <= len(text),
                "edit_range_invalid_or_overlapping")
        removed = text[start:end]
        require(not newline_signature(removed) and text.count("\n", 0, start) + 1 == edit["line"],
                "edit_line_boundary_changed")
        if edit["reason"] in {"potential_credential_example", "potential_cookie_literal", "segmented_potential_credential_literal"}:
            require(text[start - 1] in {'"', "'", '`'} and text[end] == text[start - 1],
                    "literal_edit_delimiters_changed")
        if edit["reason"] == "potential_cookie_value":
            require(text[start - 1] == "=" and text[end] in "; \t`", "cookie_edit_delimiters_changed")
        if edit["reason"] == "unresolved_opaque_example":
            require(text[start - 1] == text[end] == "`" and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", removed),
                    "opaque_example_delimiters_changed")
        chunks.extend((text[cursor:start], PLACEHOLDER))
        changes.append({"source_start_char": start, "source_end_char": end,
            "export_start_char": start + shift, "export_end_char": start + shift + len(PLACEHOLDER),
            "source_lf_line": edit["line"], "reason": edit["reason"],
            "removed_characters": end - start, "removed_bytes": len(removed.encode("utf-8")),
            "inserted_placeholder": PLACEHOLDER, "original_value_or_value_hash_exported": False})
        cursor = end
        shift += len(PLACEHOLDER) - (end - start)
    chunks.append(text[cursor:])
    exported_text = "".join(chunks)
    exported = bom + exported_text.encode("utf-8")
    require(newline_signature(text) == newline_signature(exported_text), "original_line_endings_changed")
    # Comparing every retained chunk proves that source text outside the listed
    # edits is byte-for-byte preserved, rather than merely resaved as Markdown.
    original_cursor = export_cursor = len(bom)
    for change in changes:
        original_start = len(bom) + len(text[:change["source_start_char"]].encode("utf-8"))
        original_end = len(bom) + len(text[:change["source_end_char"]].encode("utf-8"))
        keep = original_start - original_cursor
        require(raw[original_cursor:original_start] == exported[export_cursor:export_cursor + keep],
                "unmodified_byte_range_changed")
        original_cursor, export_cursor = original_end, export_cursor + keep + len(PLACEHOLDER)
    require(raw[original_cursor:] == exported[export_cursor:], "unmodified_tail_changed")
    return exported, changes


def model_facts(vm):
    s = vm["structure"]
    return {"model": "frozen_bounded_markdown_helper_not_native_commonmark", "coverage_complete": s["coverage_complete"],
        "analysis_lines": s["line_count"], "section_count": s["section_count"], "fence_count": s["fence_count"],
        "corrected_inline_span_count": len(vm["spans"]), "structural_uncertainty": s["uncertainty"],
        "unmatched_inline_markers": vm["unmatched"], "native_commonmark_parser_used": False}


def frozen_scan(path, raw, modules):
    scope, base, v3, media, extra = (modules[n] for n in ("scope", "base", "v3", "media", "telemetry"))
    clean, changes, findings, held, allowed = scope["inspect_copy"](path, raw,
        {"BASE": base, "V3": v3, "MEDIA": media}, {})
    supplemental = extra["scan_client_telemetry_extra"](path, clean, base)
    require(clean == raw and not changes and allowed is False, "frozen_export_changed_or_allowance_used")
    return findings + supplemental


def mapping_source_position(position, changes):
    shift = 0
    for c in changes:
        if position >= c["source_end_char"]:
            shift += (c["export_end_char"] - c["export_start_char"]) - (c["source_end_char"] - c["source_start_char"])
        elif position >= c["source_start_char"]:
            return None
    return position + shift


def mapping_export_position(position, changes):
    shift = 0
    for c in changes:
        if position >= c["export_end_char"]:
            shift += (c["export_end_char"] - c["export_start_char"]) - (c["source_end_char"] - c["source_start_char"])
        elif position >= c["export_start_char"]:
            return None
    return position - shift


def bounded_install_literal_cleanup(original, exported, changes, group, modules):
    """Remove only fresh V3 string literals from the pinned line115 PHP example.

    No prose or opaque token is admitted or removed by this function. A single
    pass has a fixed two-span/128-character budget, and all gates run afterward.
    """
    if group["name"] != "install":
        return exported, changes, []
    text, unused = decode_exact(exported)
    normalized, format_facts, origins = modules["probe"]["normalized_map"](text, modules["helper"])
    require(normalized == text, "install_example_unexpected_line_normalization")
    vm = modules["probe"]["model"](text, modules["md"], modules["helper"])
    units = [u for u in vm["structure"]["units"] if u["kind"] == "fenced_code"
             and u["language"] == "php" and u["start_line"] <= 115 <= u["end_line"]]
    require(len(units) == 1, "install_exact_php_example_block_changed")
    unit = units[0]
    unused, events = modules["probe"]["trace_v3"]("md7_example/example.php", unit["text"].encode("utf-8"), modules["v3"])
    tokens, unused_comments, lexer_errors = modules["v3"]["_lex"](unit["text"])
    require(not lexer_errors, "install_php_example_lexer_errors")
    additions, receipts = {}, []
    for event in events:
        finding = event["finding"]
        if finding["rule"] != "secret.v3.literal_assignment" or finding["severity"] != "block":
            continue
        line = unit["start_line"] + finding["line"] - 1
        if line != 115:
            continue
        matching = [t for t in tokens if t.start == event["char_offset"]]
        require(len(matching) == 1 and matching[0].kind == "string", "install_remaining_credential_not_single_string")
        token = matching[0]
        require(token.value[0] in {"'", '"'} and token.value[-1] == token.value[0],
                "install_remaining_credential_delimiter_unproven")
        value = modules["v3"]["_unquote"](token)
        require(not modules["v3"]["PLACEHOLDER"].fullmatch(value), "install_placeholder_reported_as_credential")
        current_start, current_end = unit["start"] + token.start + 1, unit["start"] + token.end - 1
        source_start, source_end = mapping_export_position(current_start, changes), mapping_export_position(current_end, changes)
        require(source_start is not None and source_end is not None and source_start < source_end
                and not newline_signature(text[current_start:current_end]), "install_remaining_credential_source_mapping_failed")
        addition = {"start": source_start, "end": source_end, "line": 115,
                    "reason": "segmented_potential_credential_literal"}
        additions[(source_start, source_end)] = addition
        receipts.append({"finding": finding, "source_start_char": source_start, "source_end_char": source_end,
            "source_lf_line": 115, "raw_literal_characters_removed": source_end - source_start,
            "token_kind": "string", "resolution": "potential_credential_literal_replaced_in_export_only",
            "original_value_or_value_hash_exported": False})
    require(len(additions) <= 2 and sum(b - a for a, b in additions) <= 128,
            "install_additional_credential_cleanup_budget")
    if not additions:
        return exported, changes, []
    extended = dict(group, edits=sorted([*group["edits"], *additions.values()], key=lambda e: e["start"]))
    exported, changes = apply_exact_edits(original, extended)
    return exported, changes, receipts


def public_certificate_name_at(text, position):
    """One exact public proper name at the pinned INSTALL prose offset."""
    if position != 14120:
        return False
    return any(m.start() + 8 == position
               for m in re.finditer(r"(?i)(?<!\w)SSL \(Let's Encrypt\b", text))


def lexical_role(text, position, rule, vm, modules=None):
    """Return a fixed reason only for a concrete Markdown/path syntax token."""
    if rule.endswith("unterminated_literal"):
        for s in vm["spans"]:
            if s["start"] <= position < s["body_start"] or s["body_end"] <= position < s["end"]:
                if text[position] == "`":
                    return "paired_markdown_inline_delimiter"
        for unit in vm["structure"]["units"]:
            if unit["kind"] == "fence_marker" and unit["start"] <= position < unit["end"]:
                if text[position] in "`~":
                    return "paired_markdown_fence_marker"
        for s in vm["spans"]:
            if s["body_start"] <= position < s["body_end"]:
                body = s["body"]
                # An intentionally unfinished HTML attribute example has no
                # attribute value to disclose; only these public tag names fit.
                if re.fullmatch(r"(?is)\s*<(?:script|style|link|img)\b(?:\s+[A-Za-z-]+)*\s+[A-Za-z-]+\s*=\s*['\"]", body):
                    return "empty_html_attribute_prefix_in_inline_example"
                if modules is not None and text.count("\n", 0, position) + 1 == 111 \
                        and position == s["body_start"] and len(body) == 32 and body.startswith('"') \
                        and not any(c in "'\"`" for c in body[1:]) and body.count("=") == 2:
                    recovered = body[1:]
                    tokens, comments, errors = modules["v3"]["_lex"](recovered)
                    public_symbols = set("<>=|()[]{}*+?^$;!&,\\") | {"==", "!=", "||", "&&", "=>"}
                    complete_public_pattern = bool(re.search(r"(?i)<\s*(?:script|style)\b", recovered)) \
                        and not comments and not errors and all(
                            t.kind == "identifier" and t.value.casefold() in PUBLIC_SECURITY_PATTERN_WORDS
                            or t.kind == "symbol" and t.value in public_symbols for t in tokens)
                    exact_ellipsis_example = [(t.kind, t.value) for t in tokens] == [
                        ("symbol", ">"), ("symbol", "<"), ("identifier", "img"), ("identifier", "src"),
                        ("symbol", "="), ("identifier", "x"), ("identifier", "onerror"), ("symbol", "="),
                        ("symbol", "…"), ("symbol", ">"), ("symbol", "<"), ("identifier", "script"),
                        ("symbol", ">"), ("symbol", "…")]
                    complete_public_pattern = complete_public_pattern or (exact_ellipsis_example and not comments and not errors)
                    if complete_public_pattern and not frozen_scan("md7_lexical_review/public_pattern.txt", recovered.encode("utf-8"), modules):
                        return "closed_public_html_security_pattern_inside_complete_markdown_inline"
        if modules is not None and text.count("\n", 0, position) + 1 == 168 and text[position:position + 1] == "'":
            unit = next((u for u in vm["structure"]["units"] if u["start"] <= position < u["end"]), None)
            acronym = re.compile(r"\b([A-Za-zА-Яа-яЁё]{2,8})'([A-Za-zА-Яа-яЁё]{1,8})\b")
            exact = [m for m in acronym.finditer(text) if m.start() + m[0].index("'") == position
                     and m[1].casefold() in PUBLIC_PROSE_ACRONYMS and m[2].casefold() in PUBLIC_INFLECTION_SUFFIXES]
            public_name = public_certificate_name_at(text, position)
            if unit and unit["kind"] == "prose" and (exact or public_name):
                left, right = text.rfind("\n", 0, position) + 1, text.find("\n", position)
                if right < 0:
                    right = len(text)
                neutral = text[left:position] + " " + text[position + 1:right]
                nm = modules["probe"]["model"](neutral, modules["md"], modules["helper"])
                nf, nl = modules["helper"]["additional_probes"](neutral, modules["base"], modules["v3"],
                    modules["md"], nm["structure"], nm["old_spans"])
                if not frozen_scan("md7_lexical_review/acronym_prose.md", neutral.encode("utf-8"), modules) and not nf and not nl:
                    if public_name:
                        return "public_certificate_name_apostrophe_with_clean_analysis_tail"
                    return "public_acronym_inflection_apostrophe_with_clean_analysis_tail"
    if rule.endswith("unterminated_comment") and text[position:position + 2] == "/*":
        # Documentation includes recursive ** and *name.ext masks. Requiring
        # actual directory components excludes an ordinary bare /* comment.
        for match in re.finditer(r"(?<![A-Za-z0-9_./*?-])/?(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.*?-]*\*[A-Za-z0-9_.*?/-]*(?![A-Za-z0-9_./*?-])", text):
            if match.start() <= position < match.end():
                unit = next((u for u in vm["structure"]["units"] if u["start"] <= position < u["end"]), None)
                has_directory = bool(re.search(r"[A-Za-z0-9_.-]", match[0].split("/*", 1)[0]))
                standalone_root_inline = any(s["body_start"] == match.start() and s["body_end"] == match.end()
                                             for s in vm["spans"])
                if unit and unit["kind"] in {"prose", "heading"} and (has_directory or standalone_root_inline):
                    return "relative_filesystem_glob_reference"
        for s in vm["spans"]:
            if s["body_start"] <= position < s["body_end"] and re.fullmatch(r"/\*{1,2}", s["body"]):
                return "root_filesystem_glob_reference_in_complete_inline_example"
    return None


def safe_header_body(body):
    match = re.fullmatch(r"(?i)(Set-Cookie|Cookie):\s*(.+)", body.strip())
    if not match:
        return False
    parts = [p.strip() for p in match[2].split(";")]
    if not parts or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}=YOUR_VALUE", parts[0]):
        return False
    if match[1].casefold() == "cookie":
        return all(re.fullmatch(r"[A-Za-z0-9_-]{1,80}=YOUR_VALUE", p) for p in parts[1:])
    return all(re.fullmatch(r"(?i)(?:HttpOnly|Secure|SameSite=(?:Strict|Lax|None))", p) for p in parts[1:])


def markdown_table_at(vm, position):
    """Locate a pipe table with its actual delimiter row, ignoring code pipes."""
    text = vm["text"]
    lines, starts, offset = text.splitlines(keepends=True), [], 0
    for line in lines:
        starts.append(offset)
        offset += len(line)
    number = text.count("\n", 0, position)
    if not 0 <= number < len(lines):
        return None
    cache = {}

    def row(n):
        if n in cache:
            return cache[n]
        if not 0 <= n < len(lines):
            return None
        body, start = lines[n].rstrip("\r\n"), starts[n]
        pipes = []
        for j, char in enumerate(body):
            if char != "|" or any(s["start"] <= start + j < s["end"] for s in vm["spans"]):
                continue
            previous, slash_count = j - 1, 0
            while previous >= 0 and body[previous] == "\\":
                slash_count, previous = slash_count + 1, previous - 1
            if not slash_count % 2:
                pipes.append(j)
        if not pipes:
            cache[n] = None
            return None
        bounds = [-1, *pipes, len(body)]
        cells = [{"start": start + a + 1, "end": start + b, "text": body[a + 1:b].strip()}
                 for a, b in zip(bounds, bounds[1:])]
        if not cells[0]["text"]:
            cells = cells[1:]
        if cells and not cells[-1]["text"]:
            cells = cells[:-1]
        value = {"line": n + 1, "cells": cells, "pipes": [start + j for j in pipes]}
        cache[n] = value
        return value

    def delimiter(r):
        return bool(r and len(r["cells"]) >= 2 and all(re.fullmatch(r":?-{3,}:?", c["text"]) for c in r["cells"]))

    current = row(number)
    if not current:
        return None
    separators = [n for n in range(max(1, number - 512), min(len(lines), number + 2)) if delimiter(row(n))]
    for n in reversed(separators):
        header = row(n - 1)
        if not header or len(header["cells"]) != len(row(n)["cells"]):
            continue
        if number == n - 1 or n < number and all(row(j) and len(row(j)["cells"]) >= 2
                                                for j in range(n + 1, number + 1)):
            return {"row": current, "header": header, "delimiter_line": n + 1,
                    "current_is_header": number == n - 1}
    return None


def table_candidate_role(finding, item, vm, md):
    table = markdown_table_at(vm, item["start"])
    if table is None:
        return None
    value = item["body"][item["start"]:item["end"]]
    if re.fullmatch(r"(?:\s*\|){1,4}\s*", value):
        if all(item["start"] + i in table["row"]["pipes"] for i, char in enumerate(value) if char == "|"):
            return "empty_markdown_table_cells_not_literal_values"
    if finding["line"] == 66:
        marker = re.fullmatch(r"([—–−…✓✔✅☑✗✘❌➖✖×⚠])\s+\|\s*", value)
        last = table["row"]["cells"][-1]
        header = table["header"]["cells"][-1]["text"].casefold()
        if marker and last["text"] == marker[1] and last["start"] <= item["start"] < last["end"] \
                and item["start"] + value.index("|") == table["row"]["pipes"][-1] \
                and re.fullmatch(r"как\s+проверено", header):
            return "verification_status_glyph_with_closing_markdown_table_boundary"
    if finding["line"] != 70:
        return None
    pattern_matches = [m for m in md["ASSIGNED"].finditer(item["body"])
                       if m.start(1) == item["start"] and m.end(1) == item["end"]]
    for match in pattern_matches:
        prefix = item["body"][match.start():match.start(1)]
        if not prefix.rstrip(" \t*`\"'").endswith("|"):
            continue
        for index, cell in enumerate(table["row"]["cells"]):
            if index == 0 or index >= len(table["header"]["cells"]) or not cell["start"] <= item["start"] <= cell["end"]:
                continue
            boundary = match.start() + len(prefix.rstrip(" \t*`\"'")) - 1
            previous = table["row"]["cells"][index - 1]
            if boundary != cell["start"] - 1 or boundary not in table["row"]["pipes"] \
                    or not previous["start"] <= match.start() < previous["end"]:
                continue
            left = table["header"]["cells"][index - 1]["text"].casefold()
            right = table["header"]["cells"][index]["text"].casefold()
            headers = [c["text"].casefold() for c in table["header"]["cells"]]
            if index == 2 and len(headers) == len(table["row"]["cells"]) == 4 \
                    and table["header"]["line"] == 59 and table["delimiter_line"] == 60 \
                    and headers[2] == "что сделано" and headers[3] == "как проверено":
                return "numbered_issue_table_boundary_into_action_description"
            descriptor = re.search(r"файл|метод|проблем|опис|ошиб|измен|исправ|сделан|что|где|путь|место|модул|класс|компонент|причин|change|issue|description|location", left)
            outcome = re.search(r"провер|тест|результат|статус|готов|покрыт|итог|исправ|сделан|решен|решён|правк|test|result|status|verification|fix", right)
            if descriptor and outcome:
                return "markdown_table_boundary_between_description_and_verification"
    return None


def heuristic_role(finding, item, vm, group, md=None):
    text, a, b = item["body"], item["start"], item["end"]
    value = text[a:b]
    rule, line = finding["rule"], finding["line"]
    spans = vm["spans"]
    containing = [s for s in spans if s["body_start"] <= a < s["body_end"]]
    if rule == "markdown.opaque_token_requires_review":
        if group["name"] == "install" and line == 38 and value == "--default-character-set=utf8mb4" and containing:
            return "fixed_mysql_character_set_option"
        for s in containing:
            if group["name"] == "md15" and line in {151, 198} and value in {"InvalidArgumentException", "UnexpectedValueException"}:
                if re.fullmatch(r"\\?(?:InvalidArgumentException|UnexpectedValueException)\s*[|/]\s*\\?RuntimeException", s["body"]):
                    return "closed_standard_php_exception_class_list"
            if s["body"] in PUBLIC_FILE_REFERENCES and a >= s["body_start"] and b <= s["body_end"]:
                return "exact_previously_admitted_relative_file_reference"
            before, after = text[s["body_start"]:a], text[b:s["body_end"]]
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
                if before.endswith("$") and re.match(r"\s*(?:=|->|\[|\)|,|;|\?\?)", after):
                    return "php_variable_identifier_in_inline_expression"
                if re.match(r"\s*(?:\(|::|->)", after) or before.endswith(("::", "->")):
                    return "language_identifier_in_call_or_member_reference"
        return None
    if rule == "markdown.header_candidate":
        if group["name"] == "md01" and line == 46 and any(safe_header_body(s["body"]) for s in containing):
            return "cookie_example_value_replaced_with_explicit_placeholder"
    if rule == "markdown.credential_label_value":
        if value.startswith(PLACEHOLDER) and len(value) > len(PLACEHOLDER):
            previous, following = text[a - 1:a], value[len(PLACEHOLDER):len(PLACEHOLDER) + 1]
            if previous in {'"', "'", '`'} and following == previous:
                return "literal_example_replaced_with_explicit_placeholder"
        if value == PLACEHOLDER:
            return "complete_explicit_placeholder"
        for s in containing:
            local = a - s["body_start"]
            if local >= 1 and s["body"][local - 1:local + 1] == "::":
                if re.match(r"[A-Za-z_][A-Za-z0-9_]*::[A-Za-z_][A-Za-z0-9_]*", s["body"]):
                    return "php_scope_operator_not_credential_assignment"
            if group["name"] == "install" and line in {198, 199}:
                mode = re.fullmatch(r"\s*(['\"])session\1\s*=>\s*(['\"])(shared|token)\2\s*", s["body"])
                if mode and mode[3] == {198: "shared", 199: "token"}[line]:
                    return "exact_public_session_mode_configuration_enum"
            if group["name"] == "md01" and line == 46 and safe_header_body(s["body"]):
                return "cookie_example_value_replaced_with_explicit_placeholder"
    # The source detector can absorb closing emphasis and even the next line.
    # Resolve only a complete bold label with no value before its line ending.
    if rule in {"markdown.header_candidate", "markdown.credential_label_value"}:
        line_start = text.rfind("\n", 0, a) + 1
        line_end = text.find("\n", a)
        if line_end < 0:
            line_end = len(text)
        if value.strip() in {"*", "**"}:
            segment = text[line_start:line_end]
            if re.search(r"\*\*[^*\r\n]{1,160}:\*\*\s*$", segment) and a >= line_start:
                return "closing_bold_label_markup_without_value"
        if group["name"] == "md01" and line == 61:
            previous_line_start = text.rfind("\n", 0, max(0, line_start - 1)) + 1
            previous_line = text[previous_line_start:line_start].rstrip("\r\n")
            if re.search(r"\*\*[^*\r\n]{1,160}:\*\*\s*$", previous_line):
                if PLACEHOLDER in text[line_start:line_end] and "`" in text[line_start:line_end]:
                    return "bold_label_cross_line_capture_after_placeholder_redaction"
    if group["name"] == "md15" and line in {66, 70} and rule == "markdown.credential_label_value" and md is not None:
        return table_candidate_role(finding, item, vm, md)
    return None


def candidate_fact(finding, item, vm, group, helper, md, modules=None):
    reason = heuristic_role(finding, item, vm, group, md)
    action_review = None
    if reason == "numbered_issue_table_boundary_into_action_description":
        # The detector stops after 512 characters. Inspect the whole third
        # cell independently, including its complete tail beyond that limit.
        # The two earlier column headings cannot change this cell's role.
        table = markdown_table_at(vm, item["start"])
        cell = table["row"]["cells"][2]
        body = item["body"][cell["start"]:cell["end"]]
        require(modules is not None and 0 < len(body) <= 4096, "action_cell_rescan_scope_invalid")
        cm = modules["probe"]["model"](body, md, helper)
        cf = frozen_scan("md7_table_review/complete_action_cell.md", body.encode("utf-8"), modules)
        af, al = helper["additional_probes"](body, modules["base"], modules["v3"], md,
                                             cm["structure"], cm["old_spans"])
        action_review = {"view_start_char": cell["start"], "view_end_char": cell["end"],
            "characters_inspected": len(body), "complete_cell_inspected": True,
            "frozen_findings": cf, "additional_findings": af, "additional_lexer_findings": al,
            "structure_uncertainty": cm["structure"]["uncertainty"], "unmatched_inline_markers": cm["unmatched"],
            "structure_coverage_complete": cm["structure"]["coverage_complete"],
            "source_and_export_bytes_unchanged": True, "values_exported": False}
        action_review["all_gates_clear"] = (not cf and not af and not al and not cm["structure"]["uncertainty"]
            and not cm["unmatched"] and cm["structure"]["coverage_complete"])
        if not action_review["all_gates_clear"]:
            reason = None
    value = item["body"][item["start"]:item["end"]]
    result = {"finding": finding, "view_start_char": item["start"], "view_end_char": item["end"],
        "source_span_values_exported": False, "resolution": reason, "resolved": reason is not None,
        "match_scopes": sorted(item["scopes"]), "value_shape": helper["shape"](value),
        "capture_at_detector_limit": len(value) == 512}
    if action_review is not None:
        result["complete_action_cell_rescan"] = action_review
    if reason is None and modules is not None:
        left = item["body"].rfind("\n", 0, item["start"]) + 1
        right = item["body"].find("\n", item["start"])
        if right < 0:
            right = len(item["body"])
        result["candidate_token_metadata"] = lexical_context_metadata(item["body"], item["start"], item["end"], modules)
        result["analysis_line_token_metadata"] = lexical_context_metadata(item["body"], left, right, modules)
        table = markdown_table_at(vm, item["start"])
        result["table_boundary_diagnostics"] = None if table is None else {
            "delimiter_line": table["delimiter_line"], "header_line": table["header"]["line"],
            "header_columns": len(table["header"]["cells"]), "row_columns": len(table["row"]["cells"]),
            "current_is_header": table["current_is_header"], "row_pipe_offsets": table["row"]["pipes"],
            "header_cells": [{"start": c["start"], "end": c["end"], "shape": helper["shape"](c["text"]),
                "closed_public_header_roles": [role for role, pattern in {
                    "location": r"файл|метод|где|путь|место|модул|класс|компонент",
                    "description": r"проблем|опис|ошиб|причин",
                    "change": r"измен|исправ|сделан|решен|решён|правк",
                    "verification": r"провер|тест|результат|статус|готов|итог"}.items()
                    if re.search(pattern, c["text"], re.I)]} for c in table["header"]["cells"]]}
    return result


def region_definitions(text, modules):
    md, helper, probe = (modules[n] for n in ("md", "helper", "probe"))
    rows, view_models = [], {}
    full_views = dict(md["text_views"](text))
    view_starts = {}
    for view, body in full_views.items():
        vm = view_models[view] = probe["model"](body, md, helper)
        view_starts[view], offset = [], 0
        for line in body.splitlines(keepends=True):
            view_starts[view].append(offset)
            offset += len(line)
        rows.append({"region": "complete_" + view, "body": body, "start": 0, "line": 1,
                     "full": body, "vm": vm, "suffix": "md"})
    start = 0
    for number, line in enumerate(text.splitlines(keepends=True), 1):
        for view, body in md["text_views"](line):
            require(view in full_views and number <= len(view_starts[view]), "decoded_view_region_mapping_changed")
            full = full_views[view]
            current_start = view_starts[view][number - 1]
            vm = view_models[view]
            rows.append({"region": "analysis_line_" + view, "body": body, "start": current_start,
                         "line": number, "full": full, "vm": vm, "suffix": "md"})
        start += len(line)
    vm = probe["model"](text, md, helper)
    for s in vm["spans"]:
        rows.append({"region": "corrected_inline_data", "body": s["body"], "start": s["body_start"],
                     "line": text.count("\n", 0, s["body_start"]) + 1, "full": text, "vm": vm, "suffix": "txt"})
    for unit in vm["structure"]["units"]:
        if unit["kind"] in {"fenced_code", "indented_code"}:
            rows.append({"region": "code_block_data", "body": unit["text"], "start": unit["start"],
                         "line": unit["start_line"], "full": text, "vm": vm,
                         "suffix": md["LANGUAGES"].get(unit["language"], "txt")})
    return rows


def lexical_context_metadata(text, start, end, modules):
    """Full bounded token positions and public punctuation, never source values."""
    body = text[start:end]
    tokens, comments, errors = modules["v3"]["_lex"](body)
    public_words = PUBLIC_SECURITY_PATTERN_WORDS | PUBLIC_PROSE_ACRONYMS | {"link", "type", "rel", "async", "defer", "http", "https", "unsafe-inline", "self", "none", "bash"}
    public_symbols = {"(", ")", "[", "]", "{", "}", ";", ",", ".", ":", "=", "+", "-", "*", "/", "%", "!", "?",
                      "<", ">", "&", "|", "^", "~", "===", "!==", "=>", "->", "::", "==", "!=", "<=", ">=", "??", "&&", "||"}
    rows = []
    for token in tokens[:512]:
        row = {"kind": token.kind, "start_char": start + token.start, "end_char": start + token.end,
               "characters": len(token.value)}
        if token.kind == "symbol" and token.value in public_symbols:
            row["public_syntax"] = token.value
        elif token.kind == "identifier" and token.value.casefold() in public_words:
            row["closed_public_word"] = token.value.casefold()
        elif token.kind == "string":
            row["delimiter_class"] = {"'": "single_quote", '"': "double_quote", "`": "backtick"}.get(token.value[:1], "other")
            row["same_delimiter_at_end"] = len(token.value) > 1 and token.value[-1:] == token.value[:1]
        rows.append(row)
    delimiters = [{"char_offset": start + i, "class": {"'": "single_quote", '"': "double_quote", "`": "backtick"}[c],
                   "preceding_backslash": i > 0 and body[i - 1] == "\\"}
                  for i, c in enumerate(body) if c in "'\"`"]
    return {"start_char": start, "end_char": end, "shape": modules["helper"]["shape"](body),
            "tokens": rows, "token_count": len(tokens), "comment_count": len(comments),
            "lexer_diagnostic_count": len(errors), "quote_delimiters": delimiters[:512],
            "metadata_truncated": len(tokens) > 512 or len(delimiters) > 512,
            "arbitrary_identifiers_literal_values_and_comments_exported": False}


def resolve_lexical_findings(text, findings, modules):
    probe, v3 = modules["probe"], modules["v3"]
    wanted = {(f["region"], f["line"], f["rule"]) for f in findings}
    output, covered = [], set()
    # Trace only regions which have a recorded lexer error. Fresh frozen output
    # is compared to each recorded signature; tracing never changes a scanner.
    for region in region_definitions(text, modules):
        region_end = region["line"] + region["body"].count("\n")
        if not any(name == region["region"] and region["line"] <= line <= region_end
                   for name, line, rule in wanted):
            continue
        unused, events = probe["trace_v3"]("md7_scope/region." + region["suffix"], region["body"].encode("utf-8"), v3)
        for event in events:
            f = event["finding"]
            if f["rule"] not in LEXER:
                continue
            key = (region["region"], region["line"] + f["line"] - 1, f["rule"])
            if key not in wanted:
                continue
            position = region["start"] + event["char_offset"]
            reason = lexical_role(region["full"], position, f["rule"], region["vm"], modules)
            row = {"region": key[0], "line": key[1], "rule": key[2],
                   "view_char_offset": position, "resolution": reason, "resolved": reason is not None}
            if reason is None:
                row["context_metadata"] = probe["context_facts"](region["vm"], position, position + 1,
                    modules["base"], modules["v3"], modules["md"], modules["helper"])
                row["syntax_character_class"] = {"`": "backtick", "'": "single_quote", '"': "double_quote", "/": "slash"}.get(region["full"][position], "other")
                owners = [s for s in region["vm"]["spans"] if s["start"] <= position < s["end"]]
                row["inline_owner_redacted_tokens"] = [modules["helper"]["redacted_context"](s["body"], v3) for s in owners]
                row["inline_owner_full_token_metadata"] = [lexical_context_metadata(region["full"], s["body_start"], s["body_end"], modules) for s in owners]
                row["inline_owner_without_leading_quote_analysis"] = [lexical_context_metadata(region["full"], s["body_start"] + 1, s["body_end"], modules) for s in owners if s["body"].startswith(('"', "'"))]
                line_start = region["full"].rfind("\n", 0, position) + 1
                line_end = region["full"].find("\n", position)
                if line_end < 0:
                    line_end = len(region["full"])
                row["full_analysis_line_metadata"] = lexical_context_metadata(region["full"], line_start, line_end, modules)
                if key[1] == 168 and region["full"][position:position + 1] == "'":
                    left = re.search(r"\b([A-Za-zА-Яа-яЁё]{2,8})$", region["full"][:position])
                    right = re.match(r"([A-Za-zА-Яа-яЁё]{1,16})\b", region["full"][position + 1:])
                    neutral = region["full"][line_start:position] + " " + region["full"][position + 1:line_end]
                    nm = modules["probe"]["model"](neutral, modules["md"], modules["helper"])
                    nf, nl = modules["helper"]["additional_probes"](neutral, modules["base"], modules["v3"],
                        modules["md"], nm["structure"], nm["old_spans"])
                    row["apostrophe_review_stages"] = {
                        "matched_closed_acronym": bool(left and left[1].casefold() in PUBLIC_PROSE_ACRONYMS),
                        "matched_exact_public_certificate_name": public_certificate_name_at(region["full"], position),
                        "matched_closed_suffix": bool(right and right[1].casefold() in PUBLIC_INFLECTION_SUFFIXES),
                        "prefix_character_count": len(left[1]) if left else None,
                        "suffix_character_count": len(right[1]) if right else None,
                        "is_prose_owner": row["context_metadata"]["unit_kinds"] == ["prose"],
                        "neutral_frozen_findings": frozen_scan("md7_lexical_review/acronym_prose.md", neutral.encode("utf-8"), modules),
                        "neutral_additional_findings": nf, "neutral_lexer_findings": nl,
                        "neutralization_used_only_for_analysis": True, "source_and_export_bytes_unchanged": True}
            output.append(row)
            covered.add(key)
    for key in sorted(wanted - covered):
        output.append({"region": key[0], "line": key[1], "rule": key[2],
                       "resolution": None, "resolved": False, "reason": "exact_lexer_event_unmapped"})
    return output


def analyze_export(path, raw, group, changes, modules):
    md, helper, probe, base, v3 = (modules[n] for n in ("md", "helper", "probe", "base", "v3"))
    original_text, unused = decode_exact(raw)
    normalized, format_info, origins = probe["normalized_map"](original_text, helper)
    vm = probe["model"](normalized, md, helper)
    frozen = frozen_scan(path, raw, modules)
    frozen_lexical, frozen_nonlexical = [], []
    if any(f["rule"] in LEXER for f in frozen):
        v3_found, events = probe["trace_v3"](path, raw, v3)
        for event in events:
            f = event["finding"]
            if f["rule"] not in LEXER:
                continue
            position = event["char_offset"]
            mapped = next((i for i, old in enumerate(origins) if old == position), None)
            reason = lexical_role(normalized, mapped, f["rule"], vm, modules) if mapped is not None else None
            frozen_lexical.append({"finding": f, "export_char_offset": position,
                                   "resolution": reason, "resolved": reason is not None})
    require(multiset([f for f in frozen if f["rule"] in LEXER]) ==
            multiset([r["finding"] for r in frozen_lexical]), "frozen_lexer_resolution_coverage_incomplete")
    frozen_nonlexical = [f for f in frozen if f.get("severity") in {"block", "review"} and f["rule"] not in LEXER]
    extra, lexical = helper["additional_probes"](normalized, base, v3, md, vm["structure"], vm["old_spans"])
    candidate_rows, unanchored, nonheuristic = [], [], []
    models = {normalized: vm}
    for finding in extra:
        if finding["rule"] not in HEURISTICS:
            nonheuristic.append(finding)
            continue
        items = probe["locate_additional"](finding, normalized, md)
        if not items:
            unanchored.append(finding)
        for item in items:
            if item["body"] not in models:
                models[item["body"]] = probe["model"](item["body"], md, helper)
            candidate_rows.append(candidate_fact(finding, item, models[item["body"]], group, helper, md, modules))
    lexer_rows = resolve_lexical_findings(normalized, lexical, modules)
    uncertainty_rows = []
    for finding in vm["structure"]["uncertainty"]:
        reason = None
        if finding["rule"] == "markdown.raw_executable_html_requires_review":
            line = finding["line"]
            tags = [m for m in re.finditer(r"(?i)<\s*(?:script|style)\b", normalized)
                    if normalized.count("\n", 0, m.start()) + 1 == line]
            if tags and all(any(s["body_start"] <= m.start() < m.end() <= s["body_end"] for s in vm["spans"]) for m in tags):
                reason = "html_tag_text_inside_complete_markdown_inline_examples"
        uncertainty_rows.append({"finding": finding, "resolution": reason, "resolved": reason is not None})
    require(len(candidate_rows) + len(lexer_rows) + len(frozen) < MAX_DETAILS, "diagnostic_metadata_limit")
    unresolved = (len(frozen_nonlexical) + len(nonheuristic) + len(unanchored) + len(vm["unmatched"])
        + sum(not r["resolved"] for r in frozen_lexical + candidate_rows + lexer_rows + uncertainty_rows))
    return {"frozen_findings": frozen, "frozen_nonlexical_unresolved": frozen_nonlexical,
        "frozen_lexical_resolutions": frozen_lexical, "additional_findings": extra,
        "additional_nonheuristic_unresolved": nonheuristic, "unanchored_findings": unanchored,
        "candidate_resolutions": candidate_rows, "additional_lexer_findings": lexical,
        "additional_lexer_resolutions": lexer_rows, "structural_resolutions": uncertainty_rows,
        "unmatched_inline_markers": vm["unmatched"], "format_diagnostics": format_info,
        "source_line_endings_preserved": True, "structure_coverage_complete": vm["structure"]["coverage_complete"],
        "unresolved_count": unresolved, "prepared_export_safe": unresolved == 0 and vm["structure"]["coverage_complete"],
        "all_frozen_scanners_unchanged": True, "scanner_allowances_supplied": False,
        "metadata_truncated": False, "literal_values_or_value_hashes_in_metadata": False}


def inspect_source(path, raw, group, modules):
    require(sha(raw) == group["source_sha256"], "source_group_hash_mismatch")
    baseline = frozen_scan(path, raw, modules)
    require_finding_paths(baseline, path)
    require(all("path" not in f for f in group["source_original_findings"]), "group_finding_paths_unexpected")
    require(multiset(baseline) == multiset(group["source_original_findings"]), "original_complete_finding_set_changed")
    text, unused = decode_exact(raw)
    normalized, facts, origins = modules["probe"]["normalized_map"](text, modules["helper"])
    vm = modules["probe"]["model"](normalized, modules["md"], modules["helper"])
    require(facts == group["source_format_diagnostics"] and model_facts(vm) == group["source_structure"],
            "source_format_or_markdown_structure_changed")
    additional, lexical = modules["helper"]["additional_probes"](normalized, modules["base"], modules["v3"],
        modules["md"], vm["structure"], vm["old_spans"])
    require(multiset(additional) == multiset(group["source_additional_findings"])
            and multiset(lexical) == multiset(group["source_additional_lexer_diagnostics"]),
            "source_additional_complete_finding_set_changed")
    exported, changes = apply_exact_edits(raw, group)
    exported, changes, conditional_cleanup = bounded_install_literal_cleanup(raw, exported, changes, group, modules)
    require(changes == group["reviewed_export_edits"], "reviewed_export_edit_set_changed")
    require((len(exported), sha(exported), git_sha(exported)) ==
            (group["expected_export_size"], group["expected_export_sha256"], group["expected_export_git_blob_sha1"]),
            "reviewed_exact_export_bytes_changed")
    result = analyze_export(path, exported, group, changes, modules)
    result.update({"source_sha256": sha(raw), "source_git_blob_sha1": git_sha(raw), "source_size": len(raw),
        "export_sha256": sha(exported), "export_git_blob_sha1": git_sha(exported), "export_size": len(exported),
        "export_changed": exported != raw, "source_files_modified": False,
        "source_original_findings_retained": baseline, "source_additional_findings_retained": additional,
        "source_additional_lexer_findings_retained": lexical, "edits": changes,
        "other_source_bytes_preserved": True, "bom_preserved": raw.startswith(b"\xef\xbb\xbf") == exported.startswith(b"\xef\xbb\xbf"),
        "newline_sequence_preserved": newline_signature(text) == newline_signature(decode_exact(exported)[0]),
        "target_transfer_approved": False, "review_required_before_target_publication": True})
    result["bounded_install_cleanup_receipts"] = conditional_cleanup
    return exported if result["prepared_export_safe"] else None, result


def namespace(name, raw):
    result = {"__name__": "md7_frozen_" + name.replace(".", "_"), "__file__": name}
    exec(compile(raw.decode("utf-8"), name, "exec"), result)
    return result


def read_inputs(directory):
    plan_bytes, unused = read_regular(directory / "md7_sanitize_plan.json", MAX_INPUT)
    require(sha(plan_bytes) == PLAN_SHA256, "plan_input_pin_mismatch")
    plan = json.loads(plan_bytes)
    require(plan["schema"] == "online-store-md7-sanitized-preparation-plan/v1"
            and plan["queue_repository"] == "Garik1974/chatgpt-cloud-agent"
            and plan["queue_branch"] == plan["stream_id"] == "main"
            and plan["replacement"] == PLACEHOLDER, "plan_identity_mismatch")
    raw, unused = read_regular(directory / "md7_records.json", MAX_INPUT)
    require(sha(raw) == RECORD_SHA256 == plan["record_input_sha256"]
            and len(raw) == plan["record_input_size"], "record_input_pin_mismatch")
    rows = json.loads(raw)
    require(len(rows) == 7 and len({r["repository_path"] for r in rows}) == 7, "seven_exact_rows_required")
    require(collections.Counter(r["sha256"] for r in rows) ==
            collections.Counter({h: p[3] for h, p in SOURCE_PINS.items()}), "source_alias_scope_changed")
    modules = {}
    aliases = {"sanitize_export.py": "base", "scan_secrets_v3.py": "v3", "sanitize_media_extended.py": "media",
        "scoped_scan_driver.py": "scope", "additional_telemetry_gate.py": "telemetry",
        "markdown_review_job.py": "md", "markdown_remaining_helper.py": "helper", "md7_metadata_probe.py": "probe"}
    require(set(plan["module_pins"]) == set(MODULE_PINS), "module_set_changed")
    for name, expected in MODULE_PINS.items():
        raw, unused = read_regular(directory / name, MAX_INPUT)
        require(sha(raw) == expected == plan["module_pins"][name]["sha256"]
                and len(raw) == plan["module_pins"][name]["size_bytes"], "frozen_module_input_pin_mismatch")
        modules[aliases[name]] = namespace(name, raw)
    return plan, rows, modules


def write_new(directory, name, raw):
    require(re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", name) and len(raw) <= MAX_REPORT, "output_name_or_size_invalid")
    path = directory / name
    with path.open("xb") as handle:
        handle.write(raw)
    no_reparse(path)
    return {"name": name, "size_bytes": len(raw), "sha256": sha(raw), "git_blob_sha1": git_sha(raw)}


def main():
    started = time.monotonic()
    require(os.name == "nt", "windows_runtime_required")
    require(os.environ.get("CLOUD_AGENT_STREAM_ID") == "main"
            and os.environ.get("CLOUD_AGENT_REPOSITORY") == "Garik1974/chatgpt-cloud-agent"
            and os.environ.get("CLOUD_AGENT_BRANCH") == "main", "queue_identity_mismatch")
    job_id = os.environ.get("CLOUD_AGENT_JOB_ID", "")
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,96}", job_id), "job_id_invalid")
    inputs = Path(os.environ["CLOUD_AGENT_INPUT_DIR"])
    output_parent = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
    for directory in (inputs, output_parent):
        require(directory.is_absolute() and directory.is_dir() and not overlapping_source(directory), "job_directory_invalid")
        no_reparse(directory)
    plan, rows, modules = read_inputs(inputs)
    output = output_parent / "md7_sanitized_preparation"
    output.mkdir(exist_ok=False)
    no_reparse(output)
    summary = {"schema": "online-store-md7-sanitized-preparation-result/v1", "job_id": job_id,
        "stream_id": "main", "status": "started", "source_aliases": 7, "unique_contents": 3,
        "source_files_modified": False, "source_files_deleted": False, "project_code_executed": False,
        "network_operations": 0, "target_written": False, "global_rule_suppression_used": False,
        "original_raw_copies_exported": False, "literal_values_or_value_hashes_in_metadata": False,
        "plan_sha256": PLAN_SHA256, "record_input_sha256": RECORD_SHA256,
        "evidence_job_id": plan["evidence_job_id"], "groups": [], "exports": [], "errors": []}
    pending, identities = [], {}
    for ordinal, group in enumerate(plan["groups"], 1):
        aliases = [r for r in rows if r["sha256"] == group["source_sha256"]]
        record = {"name": group["name"], "source_sha256": group["source_sha256"],
                  "repository_paths": [r["repository_path"] for r in aliases]}
        try:
            sources = []
            for row in aliases:
                raw, ident = source_read(row)
                identities[row["repository_path"]] = ident
                sources.append(raw)
                require_finding_paths(row["prior_findings"], row["repository_path"])
                require(multiset(row["prior_findings"]) == multiset(group["source_original_findings"]),
                        "alias_prior_finding_set_mismatch")
            require(all(raw == sources[0] for raw in sources), "alias_content_not_identical")
            export, facts = inspect_source(aliases[0]["repository_path"], sources[0], group, modules)
            record.update(facts)
            record["all_aliases_live_verified_before_analysis"] = True
            if export is not None:
                pending.append((ordinal, export, record, aliases))
            record["status"] = "prepared_copy_pending_final_source_verification" if export is not None else "held_metadata_only"
        except Exception as exc:
            code = str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]{1,100}", str(exc)) else "group_analysis_failed"
            record.update({"status": "failed_metadata_only", "error_type": type(exc).__name__, "error_code": code})
            summary["errors"].append({"group": group["name"], "error_type": type(exc).__name__, "error_code": code})
        summary["groups"].append(record)
        print(json.dumps({"group": group["name"], "status": record["status"],
                          "unresolved_count": record.get("unresolved_count")}), flush=True)
    final_ok = True
    for row in rows:
        try:
            unused, ident = source_read(row)
            require(ident == identities[row["repository_path"]], "source_identity_changed_after_analysis")
        except Exception as exc:
            final_ok = False
            summary["errors"].append({"repository_path": row["repository_path"], "error_code": "final_source_verification_failed"})
    summary["all_source_aliases_live_reverified_after_analysis"] = final_ok
    if final_ok:
        for ordinal, raw, record, aliases in pending:
            artifact = write_new(output, f"markdown_export_{ordinal:02d}.md", raw)
            record.update({"status": "prepared_sanitized_copy" if record["export_changed"] else "prepared_reviewed_original_copy",
                           "artifact": artifact})
            for row in aliases:
                summary["exports"].append({"source_record": row, "export_artifact": artifact,
                    "export_changed": record["export_changed"], "redacted_spans": len(record["edits"]),
                    "source_size": row["size_bytes"], "export_size": len(raw), "export_sha256": sha(raw),
                    "export_git_blob_sha1": git_sha(raw), "all_frozen_gates_repeated": True,
                    "unresolved_findings": 0, "target_transfer_approved": False})
    summary["prepared_source_paths"] = len(summary["exports"])
    summary["held_source_paths"] = 7 - summary["prepared_source_paths"]
    summary["status"] = "completed_preparation" if not summary["errors"] else "completed_with_held_errors"
    summary["elapsed_seconds"] = round(time.monotonic() - started, 3)
    write_new(output, "md7_sanitized_preparation.json", (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"status": summary["status"], "prepared_source_paths": summary["prepared_source_paths"],
                      "held_source_paths": summary["held_source_paths"], "target_written": False}), flush=True)


if __name__ == "__main__":
    main()
