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

PLAN_SHA256 = "56a1ae9e7e11af4185e930f39d0ee849851c40a7d8e4c4f889dea92d1496b065"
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
        require(identity(os.fstat(handle.fileno())) == identity(before), "opened_file_identity_changed")
        raw = handle.read(maximum + 1)
        require(identity(os.fstat(handle.fileno())) == identity(before), "file_changed_while_open")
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
        if edit["reason"] in {"potential_credential_example", "potential_cookie_literal"}:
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


def lexical_role(text, position, rule, vm):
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
    if rule.endswith("unterminated_comment") and text[position:position + 2] == "/*":
        for match in re.finditer(r"(?<![A-Za-z0-9_./*?-])[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*/\*(?:\.[A-Za-z0-9]{1,8})?(?![A-Za-z0-9_./*?-])", text):
            if match.start() <= position < match.end():
                unit = next((u for u in vm["structure"]["units"] if u["start"] <= position < u["end"]), None)
                if unit and unit["kind"] in {"prose", "heading"}:
                    return "relative_filesystem_glob_reference"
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


def heuristic_role(finding, item, vm, group):
    text, a, b = item["body"], item["start"], item["end"]
    value = text[a:b]
    rule, line = finding["rule"], finding["line"]
    spans = vm["spans"]
    containing = [s for s in spans if s["body_start"] <= a < s["body_end"]]
    if rule == "markdown.opaque_token_requires_review":
        if group["name"] == "install" and line == 38 and value == "--default-character-set=utf8mb4" and containing:
            return "fixed_mysql_character_set_option"
        for s in containing:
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
            if group["name"] == "install" and line in {198, 199} and re.fullmatch(
                    r"\s*(['\"])session\1\s*=>\s*(['\"])(?:native|redis|files|file|database|cookie|array|memcached|sql|db)\2\s*", s["body"]):
                return "closed_public_session_backend_configuration_enum"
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
    return None


def candidate_fact(finding, item, vm, group, helper):
    reason = heuristic_role(finding, item, vm, group)
    value = item["body"][item["start"]:item["end"]]
    return {"finding": finding, "view_start_char": item["start"], "view_end_char": item["end"],
        "source_span_values_exported": False, "resolution": reason, "resolved": reason is not None,
        "match_scopes": sorted(item["scopes"]), "value_shape": helper["shape"](value),
        "capture_at_detector_limit": len(value) == 512}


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
            reason = lexical_role(region["full"], position, f["rule"], region["vm"])
            output.append({"region": key[0], "line": key[1], "rule": key[2],
                           "view_char_offset": position, "resolution": reason, "resolved": reason is not None})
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
            reason = lexical_role(normalized, mapped, f["rule"], vm) if mapped is not None else None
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
            candidate_rows.append(candidate_fact(finding, item, models[item["body"]], group, helper))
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
    result = analyze_export(path, exported, group, changes, modules)
    result.update({"source_sha256": sha(raw), "source_git_blob_sha1": git_sha(raw), "source_size": len(raw),
        "export_sha256": sha(exported), "export_git_blob_sha1": git_sha(exported), "export_size": len(exported),
        "export_changed": exported != raw, "source_files_modified": False,
        "source_original_findings_retained": baseline, "source_additional_findings_retained": additional,
        "source_additional_lexer_findings_retained": lexical, "edits": changes,
        "other_source_bytes_preserved": True, "bom_preserved": raw.startswith(b"\xef\xbb\xbf") == exported.startswith(b"\xef\xbb\xbf"),
        "newline_sequence_preserved": newline_signature(text) == newline_signature(decode_exact(exported)[0]),
        "target_transfer_approved": False, "review_required_before_target_publication": True})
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
