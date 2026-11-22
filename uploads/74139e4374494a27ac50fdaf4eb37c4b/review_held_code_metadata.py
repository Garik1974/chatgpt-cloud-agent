"""Read-only, metadata-only diagnosis of exactly 47 pinned code files.

Prepend EXPECTED_PLAN_SIZE_BYTES and EXPECTED_PLAN_SHA256 to python_code.
Inputs: plan.json, held_code_diagnostic_candidates.json and six pinned helpers.
This job never exports source text, literal values, arbitrary application
names, or value hashes. Contexts contain only fixed public syntax/API names,
ordinal identifier references, lengths and fixed class labels. Python AST
parsing and all lexical inspection are passive; no
project code is executed. No finding is waived and no export is approved.
"""
import ast
import bisect
import collections
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import stat
import time


MODULES = {
    "scan_secrets_v3.py": (35226, "b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab"),
    "sanitize_export.py": (39261, "ddb06d1747baba0ba4a3c289742894b2910ae53e5aca40c9b77a0a456ba983ae"),
    "sanitize_media_extended.py": (48956, "62c8d127c13d5f2a0929efc29b6e43f34fb73b05827d78b9c88b0d954f157bfe"),
    "scoped_scan_driver.py": (24073, "84879417ea751984a10f582d20bf8002b4d26cfd60c2a374ffae0c2cc94a5dba"),
    "additional_telemetry_gate.py": (8649, "2bc48b1829170a0b603939e9b608ee29fda5a90775ec5b0609e6c98a3cdc4f53"),
    "source_verifier.py": (3842, "012d85d9ece3fb3e14a194bca29e6b5e1b2633b5c9d8b9ba0aa48b68ae0a9f03"),
}
INPUT_SPEC = (236739, "7e7d4c40ea5a6ef89b60ed1fbb2fec72989028c3ed3920fe404960a77dcb249e")
ROOTS = {
    "КОД ВС интернет магазин/": r"C:\Users\igor_\Desktop\КОД ВС интернет магазин",
    "АДМИНКА интернет магазина/": r"C:\Users\igor_\Desktop\АДМИНКА интернет магазина",
}
PART_BYTES = 679 * 1024
MAX_OUTPUT_BYTES = 79 * 1024 * 1024
MAX_OUTPUT_FILES = 190
MAX_CONTEXTS_PER_FILE = 256
MAX_CONTEXTS_TOTAL = 6000
MAX_TOKENS_PER_CONTEXT = 25
KEYWORDS = frozenset("if else elif elseif endif for foreach while do return function fn def class public private protected static const var let new try catch finally throw throws except raise import from as with async await yield pass break continue switch case default true false null None True False and or not in is instanceof isset empty unset echo print include require require_once include_once extends implements interface namespace use endfunction endfor endforeach endwhile global nonlocal lambda del assert await typeof void delete export default".split())
SYMBOLS = frozenset(("(", ")", "[", "]", "{", "}", ";", ",", ".", ":", "=", "+", "-", "*", "/", "%", "!", "?", "<", ">", "&", "|", "^", "~", "===", "!==", "=>", "->", "::", "==", "!=", "<=", ">=", "??", "&&", "||"))
FIELD_CLASSES = frozenset(("cookie", "password", "authorization", "secret", "key", "token", "ambiguous", "environment_key", "hmac_key"))
KNOWN_SINKS = frozenset(("hash_hmac", "hash_equals", "openssl_encrypt", "openssl_decrypt", "sodium_crypto_secretbox", "sodium_crypto_secretbox_open", "password_hash", "password_verify", "crypt", "curl_setopt", "pdo", "mysqli", "mysqli_connect", "pg_connect", "define", "putenv", "eval", "exec", "Function", "create_function"))
PY_BUILTINS = frozenset(("input", "getpass", "print", "open", "Path", "str", "bytes", "int", "float", "bool", "len", "list", "dict", "tuple", "set", "range", "enumerate", "zip", "exec", "eval", "compile", "exit"))


def require(condition, code):
    if not condition:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def safe_error(exc):
    code = str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]{1,100}", str(exc)) else "diagnostic_failed"
    return {"error_type": type(exc).__name__, "error_code": code}


def key(path):
    return ntpath.normcase(ntpath.normpath(str(path)))


def overlap(left, right):
    a, b = key(left), key(right)
    return a == b or a.startswith(b.rstrip("\\") + "\\") or b.startswith(a.rstrip("\\") + "\\")


def no_reparse(path):
    for item in (path, *path.parents):
        st = item.lstat()
        require(not stat.S_ISLNK(st.st_mode) and not getattr(st, "st_file_attributes", 0) & 0x400,
                "reparse_path_forbidden")


def stable_identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def read_pin(directory, name, spec):
    require(Path(name).name == name and "/" not in name and "\\" not in name, "input_name_invalid")
    path = directory / name
    no_reparse(path)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_size == spec[0], "input_type_or_size_invalid")
    with path.open("rb") as handle:
        opened = os.fstat(handle.fileno())
        require(stable_identity(opened) == stable_identity(before) and stat.S_ISREG(opened.st_mode), "input_open_race")
        raw = handle.read(spec[0] + 1)
        closed = os.fstat(handle.fileno())
    require(stable_identity(closed) == stable_identity(before) == stable_identity(path.lstat())
            and len(raw) == spec[0] and sha(raw) == spec[1], "input_hash_or_identity_mismatch")
    no_reparse(path)
    return raw


def plan_for(job_id):
    return {"schema": "online-store-held-code-diagnostic-plan/v1", "job_id": job_id, "stream_id": "main",
            "queue_repository": "Garik1974/chatgpt-cloud-agent", "queue_branch": "main",
            "source_roots": ROOTS, "candidate_input": {"name": "held_code_diagnostic_candidates.json",
                "size_bytes": INPUT_SPEC[0], "sha256": INPUT_SPEC[1]},
            "candidate_files": 47, "unique_source_hashes": 41, "source_bytes": 2289461,
            "root1_php_files": 36, "root1_js_files": 10, "root3_existing_python_audit_files": 1,
            "source_read_only": True, "source_text_exported": False, "literal_values_exported": False,
            "literal_value_hashes_exported": False, "project_code_executed": False,
            "network_enabled": False, "target_export_approved": False, "finding_waivers": 0,
            "max_contexts_per_file": MAX_CONTEXTS_PER_FILE, "max_contexts_total": MAX_CONTEXTS_TOTAL}


def prepare():
    require(os.name == "nt", "windows_runtime_required")
    job_id = os.environ.get("CLOUD_AGENT_JOB_ID")
    require(isinstance(job_id, str) and re.fullmatch(r"[a-f0-9]{32}", job_id), "job_id_invalid")
    require(os.environ.get("CLOUD_AGENT_STREAM_ID") == "main"
            and os.environ.get("CLOUD_AGENT_REPOSITORY") == "Garik1974/chatgpt-cloud-agent"
            and os.environ.get("CLOUD_AGENT_BRANCH") == "main", "queue_identity_invalid")
    directory, parent = Path(os.environ["CLOUD_AGENT_INPUT_DIR"]), Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
    for path in (directory, parent):
        require(path.is_absolute() and path.is_dir(), "job_directory_invalid")
        no_reparse(path)
        require(key(path.resolve(strict=True)) == key(path) and not any(overlap(path, Path(root)) for root in ROOTS.values()),
                "job_directory_noncanonical_or_overlapping_source")
    require(not overlap(directory, parent), "job_input_output_overlap")
    plan_size, plan_sha = globals().get("EXPECTED_PLAN_SIZE_BYTES"), globals().get("EXPECTED_PLAN_SHA256")
    require(type(plan_size) is int and 1 <= plan_size <= 128 * 1024
            and isinstance(plan_sha, str) and re.fullmatch(r"[0-9a-f]{64}", plan_sha), "plan_pin_missing")
    plan = json.loads(read_pin(directory, "plan.json", (plan_size, plan_sha)))
    require(canonical(plan) == canonical(plan_for(job_id)), "plan_scope_mismatch")
    rows = json.loads(read_pin(directory, "held_code_diagnostic_candidates.json", INPUT_SPEC))
    require(isinstance(rows, list) and len(rows) == 47
            and len({r["repository_path"] for r in rows}) == 47
            and len({r["sha256"] for r in rows}) == 41
            and sum(r["size_bytes"] for r in rows) == 2289461, "candidate_scope_mismatch")
    for row in rows:
        name = row["repository_path"]
        pure = PurePosixPath(name)
        require(str(pure) == name and not pure.is_absolute() and pure.suffix in {".php", ".js", ".py"}
                and "\\" not in name and ":" not in name
                and not any(ord(c) < 32 or ord(c) == 127 for c in name)
                and not any(p in {"", ".", ".."} for p in pure.parts), "candidate_path_invalid")
        matches = [(prefix, root) for prefix, root in ROOTS.items() if name.startswith(prefix)]
        require(len(matches) == 1, "candidate_outside_exact_roots")
        prefix, root = matches[0]
        require(key(row["source_path"]) == key(ntpath.join(root, *name[len(prefix):].split("/"))),
                "candidate_source_mapping_invalid")
    namespaces = {}
    for name, spec in MODULES.items():
        raw = read_pin(directory, name, spec)
        ns = {"__name__": "pinned_diagnostic_tool_" + name.removesuffix(".py")}
        exec(compile(raw.decode("utf-8"), name, "exec"), ns)
        namespaces[name] = ns
    output = parent / "held_code_diagnostics"
    output.mkdir(exist_ok=False)
    no_reparse(output)
    return job_id, rows, namespaces, output


def safe_finding(finding, repository_path):
    rule = finding.get("rule")
    record = {"path": repository_path, "rule": rule if isinstance(rule, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", rule) else "unknown_rule"}
    if finding.get("severity") in {"block", "review", "info"}:
        record["severity"] = finding["severity"]
    for field in ("line", "count", "argument", "literal_length"):
        if type(finding.get(field)) is int and 0 <= finding[field] <= 100000000:
            record[field] = finding[field]
    for field in ("literal_values_omitted", "literal_assignment_resolved", "url_or_payload_omitted"):
        if type(finding.get(field)) is bool:
            record[field] = finding[field]
    if finding.get("field_class") in FIELD_CLASSES:
        record["field_class"] = finding["field_class"]
    if "sink" in finding:
        record["sink"] = finding["sink"] if finding["sink"] in KNOWN_SINKS else "other_redacted_sink"
    return record


def value_shape(value, v3):
    """Bounded counts and fixed labels only; never a value or a value digest."""
    sample = value[:16384]
    result = {"chars": len(value), "shape_sample_chars": len(sample), "shape_truncated": len(sample) != len(value),
              "ascii_letters": sum(c.isascii() and c.isalpha() for c in sample),
              "digits": sum(c.isdigit() for c in sample), "spaces": sum(c.isspace() for c in sample),
              "non_ascii_letters": sum(not c.isascii() and c.isalpha() for c in sample),
              "cyrillic_letters": sum("\u0400" <= c <= "\u052f" for c in sample),
              "line_breaks": sample.count("\n"),
              "contains_literal_escape": "\\" in sample}
    if len(value) <= 4096:
        result["recognized_placeholder"] = bool(v3["PLACEHOLDER"].fullmatch(value))
        classified = v3["_classify"](value)
        result["name_like_sensitive_class"] = classified if classified in FIELD_CLASSES else None
        result["relative_path_shape"] = bool(re.match(r"^(?:\.{1,2}/|/(?!/))", value))
        result["url_shape"] = bool(re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]{1,20}://", value))
        result["sql_statement_shape"] = bool(re.match(r"\s*(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|REPLACE)\b", value, re.I))
    return result


def redacted_contexts(text, findings, v3, suffix, remaining):
    tokens, comments, errors = v3["_lex"](text, js=suffix == ".js", sql=False)
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    token_starts = [t.start for t in tokens]
    ids = {}

    def ident(name):
        if name not in ids:
            ids[name] = len(ids) + 1
        return ids[name]

    def position(offset):
        line = bisect.bisect_right(starts, offset)
        return line, offset - starts[line - 1] + 1

    shapes, literal_index = {}, collections.defaultdict(list)
    for index, token in enumerate(tokens):
        if token.kind == "identifier":
            ident(token.value)
        if token.kind == "string" and len(token.value) <= 16384:
            value = v3["_unquote"](token)
            shapes[index] = value_shape(value, v3)
            literal_index[(position(token.start)[0], len(value))].append(index)

    def redacted(index):
        token = tokens[index]
        line, column = position(token.start)
        record = {"kind": token.kind, "line": line, "column": column,
                  "end_line": position(token.end)[0], "span_chars": token.end - token.start}
        if token.kind == "identifier":
            record["identifier_id"] = ident(token.value)
            if token.value in KEYWORDS:
                record["syntax_keyword"] = token.value
            category = v3["_classify"](token.value)
            if category in FIELD_CLASSES:
                record["sensitive_name_class"] = category
        elif token.kind == "symbol":
            record["syntax_symbol"] = token.value if token.value in SYMBOLS else "other_redacted_symbol"
        elif token.kind == "string":
            record["literal_shape"] = shapes.get(index, {"source_span_chars": len(token.value), "shape_not_decoded": True})
        # Number and regex token values are deliberately never serialized.
        return record

    contexts, request_records, seen = [], [], set()
    limit = min(MAX_CONTEXTS_PER_FILE, remaining)
    for finding_index, finding in enumerate(findings):
        line = finding.get("line", 1)
        if type(line) is not int or line < 1:
            line = 1
        length = finding.get("literal_length")
        matches = literal_index.get((line, length), []) if type(length) is int else []
        if not matches:
            offset = starts[min(line - 1, len(starts) - 1)]
            matches = [min(max(0, bisect.bisect_left(token_starts, offset)), max(0, len(tokens) - 1))] if tokens else []
        record = {"finding_index": finding_index, "line": line, "candidate_token_count": len(matches),
                  "candidate_positions_not_unique_proof": True, "context_ids": []}
        for index in matches[:8]:
            left, right = max(0, index - 12), min(len(tokens), index + 13)
            identity = (left, right)
            if identity not in seen:
                if len(contexts) >= limit:
                    record["context_budget_truncated"] = True
                    break
                seen.add(identity)
                contexts.append({"context_id": len(contexts) + 1, "anchor_token_index": index,
                                 "token_start": left, "token_end_exclusive": right,
                                 "tokens": [redacted(i) for i in range(left, right)]})
            context_id = next(c["context_id"] for c in contexts if (c["token_start"], c["token_end_exclusive"]) == identity)
            record["context_ids"].append(context_id)
        record["candidate_list_truncated"] = len(matches) > 8
        request_records.append(record)
    comment_shapes = [{"start_line": position(offset)[0], "chars": len(value),
                       "line_breaks": value.count("\n")} for offset, value in comments]
    lexer = {"token_count": len(tokens), "identifier_reference_count": len(ids),
             "comment_count": len(comments), "comment_shapes": comment_shapes[:256],
             "comment_metadata_truncated": len(comment_shapes) > 256,
             "errors": [{"kind": kind, "offset": offset, "line": position(offset)[0]}
                        for kind, offset in errors],
             "not_a_language_parser_or_secret_clearance": True,
             "context_count": len(contexts), "contexts_limited_to_metadata": True}
    return lexer, contexts, request_records, ident


def python_ast_metadata(text, v3, ident):
    """Parse Python grammar without compiling or executing project code."""
    try:
        tree = ast.parse(text, mode="exec")
    except (SyntaxError, ValueError, MemoryError) as exc:
        return {"parsed": False, "error_type": type(exc).__name__,
                "line": getattr(exc, "lineno", None), "column": getattr(exc, "offset", None)}
    nodes = list(ast.walk(tree))
    if len(nodes) > 100000:
        return {"parsed": False, "error_type": "NodeBudgetExceeded", "nodes": len(nodes)}

    def expression(node, depth=0):
        if node is None:
            return {"node": "None"}
        result = {"node": type(node).__name__, "line": getattr(node, "lineno", None)}
        if isinstance(node, ast.Name):
            result["identifier_id"] = ident(node.id)
            if node.id in PY_BUILTINS:
                result["recognized_builtin_name"] = node.id
        elif isinstance(node, ast.Attribute):
            result["attribute_id"] = ident(node.attr)
            if depth < 2:
                result["receiver"] = expression(node.value, depth + 1)
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                result["string_shape"] = value_shape(node.value, v3)
            else:
                result["constant_type"] = type(node.value).__name__
                if isinstance(node.value, bytes):
                    result["bytes_count"] = len(node.value)
        elif isinstance(node, ast.Call):
            result["argument_count"] = len(node.args)
            result["keyword_count"] = len(node.keywords)
            if depth < 2:
                result["callee"] = expression(node.func, depth + 1)
                result["argument_shapes"] = [expression(a, depth + 1) for a in node.args[:8]]
        elif depth < 2:
            children = list(ast.iter_child_nodes(node))
            result["child_count"] = len(children)
            result["children"] = [expression(child, depth + 1) for child in children[:8]]
        return result

    def own_returns(function):
        found, pending = [], list(function.body)
        while pending:
            node = pending.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            if isinstance(node, ast.Return):
                found.append(node)
            else:
                pending.extend(ast.iter_child_nodes(node))
        return sorted(found, key=lambda node: node.lineno)

    functions, assignments, calls = [], [], []
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append({"identifier_id": ident(node.name), "line": node.lineno, "end_line": node.end_lineno,
                              "argument_count": len(node.args.posonlyargs) + len(node.args.args) + len(node.args.kwonlyargs),
                              "returns": [expression(child.value) for child in own_returns(node)][:64]})
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            sensitive = []
            for target in targets:
                for child in ast.walk(target):
                    if isinstance(child, (ast.Name, ast.Attribute)):
                        name = child.id if isinstance(child, ast.Name) else child.attr
                        category = v3["_classify"](name)
                        if category in FIELD_CLASSES:
                            sensitive.append({"identifier_id": ident(name), "field_class": category})
            if sensitive:
                assignments.append({"line": node.lineno, "targets": sensitive, "value_structure": expression(node.value)})
        if isinstance(node, ast.Call) and len(calls) < 256:
            calls.append(expression(node))
    return {"parsed": True, "nodes": len(nodes), "functions": functions[:128],
            "sensitive_assignments": assignments[:256], "calls": calls,
            "metadata_truncated": len(functions) > 128 or len(assignments) > 256 or sum(isinstance(n, ast.Call) for n in nodes) > 256,
            "ast_parsed_only": True, "project_code_executed": False,
            "raw_application_names_or_literal_values_output": False}


def heredoc_metadata(text):
    blocks = []
    pattern = re.compile(r"<<<[ \t]*(?:(?P<q>['\"])(?P<quoted>[A-Za-z_][A-Za-z0-9_]{0,127})(?P=q)|(?P<bare>[A-Za-z_][A-Za-z0-9_]{0,127}))[ \t]*\r?\n")
    for match in pattern.finditer(text):
        if len(blocks) >= 128:
            break
        label = match.group("quoted") or match.group("bare")
        end = re.search(r"(?m)^[ \t]*" + re.escape(label) + r"(?:;|,|\)|\]|[ \t]*\r?$)", text[match.end():])
        closing = match.end() + end.start() if end else len(text)
        blocks.append({"start_line": text.count("\n", 0, match.start()) + 1,
                       "body_start_line": text.count("\n", 0, match.end()) + 1,
                       "possible_end_line": text.count("\n", 0, closing) + 1,
                       "label_chars": len(label), "quoted_label": match.group("q") is not None,
                       "possible_terminator_found": end is not None,
                       "body_chars": closing - match.end(), "body_redacted": True})
    return {"blocks": blocks, "heuristic_only_not_native_php_parse": True, "raw_labels_or_bodies_output": False}


class Reports:
    def __init__(self, output):
        self.output, self.parts, self.pending, self.lengths, self.bytes, self.files = output, [], {}, {}, 0, 0
        self.progress_path = output / "progress.ndjson"
        self.progress_path.open("xb").close()
        self.files = 1

    def progress(self, candidate_index, stage, phase, elapsed=None):
        record = {"candidate_index": candidate_index, "stage": stage, "phase": phase}
        if elapsed is not None:
            record["elapsed_seconds"] = round(elapsed, 6)
        raw = canonical(record) + b"\n"
        require(self.bytes + len(raw) < MAX_OUTPUT_BYTES - 1024 * 1024, "output_budget_exceeded")
        with self.progress_path.open("ab") as handle:
            handle.write(raw)
        self.bytes += len(raw)
        print(raw.decode("utf-8").rstrip(), flush=True)

    def add(self, label, record):
        raw = canonical(record)
        require(len(raw) < PART_BYTES - 3, "single_metadata_record_too_large")
        if self.pending.get(label) and self.lengths[label] + len(raw) + 1 > PART_BYTES:
            self.flush(label)
        self.pending.setdefault(label, []).append(raw)
        self.lengths[label] = self.lengths.get(label, 3) + len(raw) + 1

    def flush(self, label):
        batch = self.pending.get(label, [])
        if not batch:
            return
        raw = b"[" + b",".join(batch) + b"]\n"
        require(self.bytes + len(raw) < MAX_OUTPUT_BYTES - 1024 * 1024 and self.files < MAX_OUTPUT_FILES - 1,
                "output_budget_exceeded")
        number = 1 + sum(p["label"] == label for p in self.parts)
        name = f"{label}_{number:03d}.json"
        with (self.output / name).open("xb") as handle:
            handle.write(raw)
        self.parts.append({"label": label, "name": name, "size_bytes": len(raw), "sha256": sha(raw), "records": len(batch)})
        self.bytes += len(raw)
        self.files += 1
        self.pending[label], self.lengths[label] = [], 3

    def finish(self):
        for label in list(self.pending):
            self.flush(label)
        raw = self.progress_path.read_bytes()
        return self.parts + [{"label": "progress", "name": "progress.ndjson", "size_bytes": len(raw), "sha256": sha(raw)}]


def timed(writer, index, name, callback, timings):
    writer.progress(index, name, "started")
    start = time.monotonic()
    result = callback()
    timings[name] = round(time.monotonic() - start, 6)
    writer.progress(index, name, "completed", timings[name])
    return result


def inspect_with_timings(name, raw, ns, scope, writer, index, timings):
    base, v3, media, extra = (ns[n] for n in ("sanitize_export.py", "scan_secrets_v3.py", "sanitize_media_extended.py", "additional_telemetry_gate.py"))
    cleaned, changes, old = timed(writer, index, "base_sanitize", lambda: base["sanitize_bytes"](name, raw), timings)
    kind = base["_unreviewed_metadata_format"](name, raw)
    if kind in {"avif", "svg", "gif", "mp4", "iso_bmff"}:
        cleaned, changes, found = timed(writer, index, "extended_media", lambda: media["sanitize_media_bytes"](name, raw), timings)
        old = [f for f in old if f["rule"] != "metadata.format_review"] + found
    modern = timed(writer, index, "secret_v3", lambda: v3["scan_secrets_v3"](name, cleaned), timings)
    telemetry = timed(writer, index, "base_client_telemetry", lambda: scope["client_telemetry_findings"](name, cleaned, base), timings)
    supplemental = timed(writer, index, "additional_client_telemetry", lambda: extra["scan_client_telemetry_extra"](name, cleaned, base), timings)
    return cleaned, changes, old + modern + telemetry + supplemental


def main():
    start = time.monotonic()
    job_id, rows, ns, output = prepare()
    writer = Reports(output)
    verifier = ns["source_verifier.py"]
    scopes = {}
    for prefix, root in ROOTS.items():
        raw = read_pin(Path(os.environ["CLOUD_AGENT_INPUT_DIR"]), "scoped_scan_driver.py", MODULES["scoped_scan_driver.py"])
        scope = {"__name__": "pinned_diagnostic_scope"}
        exec(compile(raw.decode("utf-8"), "scoped_scan_driver.py", "exec"), scope)
        scope["ROOT"], scope["PREFIX"] = Path(root), prefix
        scopes[prefix] = scope
    complete, failures, total_contexts, content_done = 0, 0, 0, set()
    existing_audit_completed = False
    for index, row in enumerate(rows, 1):
        timings = {}
        name = row["repository_path"]
        prefix = next(p for p in ROOTS if name.startswith(p))
        scope = scopes[prefix]
        try:
            path = verifier["check_source_path"](row, scope)
            metadata, source_sha, source_git, raw = timed(writer, index, "source_read_and_hash", lambda: scope["read_source"](path), timings)
            require(raw is not None and (metadata.st_size, str(metadata.st_mtime_ns), source_sha, source_git) ==
                    (row["size_bytes"], row["mtime_ns"], row["sha256"], row["git_blob_sha1"]), "source_snapshot_changed")
            inspected, changes, findings = inspect_with_timings(name, raw, ns, scope, writer, index, timings)
            prior = row["prior_findings"]
            finding_equal = collections.Counter(map(canonical, findings)) == collections.Counter(map(canonical, prior))
            for number, finding in enumerate(findings):
                writer.add("findings", {"candidate_index": index, "finding_index": number, **safe_finding(finding, name)})
            for change in changes:
                writer.add("sanitation_change_metadata", {"candidate_index": index, **safe_finding(change, name)})
            context_key = (source_sha, sha(inspected), PurePosixPath(name).suffix)
            contexts_count = 0
            if context_key not in content_done:
                text = ns["scan_secrets_v3.py"]["_decode"](inspected)
                if text is not None:
                    lexer, contexts, requests, ident = timed(writer, index, "redacted_lexical_contexts", lambda: redacted_contexts(
                        text, findings, ns["scan_secrets_v3.py"], PurePosixPath(name).suffix,
                        max(0, MAX_CONTEXTS_TOTAL - total_contexts)), timings)
                    writer.add("lexer_metadata", {"candidate_index": index, "source_sha256": source_sha,
                               "inspected_sha256": sha(inspected), **lexer})
                    for context in contexts:
                        writer.add("redacted_contexts", {"candidate_index": index, "source_sha256": source_sha, **context})
                    for request in requests:
                        writer.add("finding_context_mapping", {"candidate_index": index, **request})
                    contexts_count = len(contexts)
                    total_contexts += contexts_count
                    if name.endswith(".py"):
                        record = timed(writer, index, "passive_python_ast", lambda: python_ast_metadata(text, ns["scan_secrets_v3.py"], ident), timings)
                        writer.add("python_ast_metadata", {"candidate_index": index, "source_sha256": source_sha, **record})
                    if name.endswith(".php"):
                        writer.add("php_heredoc_metadata", {"candidate_index": index, "source_sha256": source_sha, **heredoc_metadata(text)})
                content_done.add(context_key)
            checked = verifier["check_source_path"](row, scope)
            require(stable_identity(checked.lstat()) == stable_identity(metadata), "source_changed_after_diagnostic")
            writer.add("file_metadata", {"candidate_index": index, "repository_path": name,
                       "source_sha256": source_sha, "source_git_blob_sha1": source_git, "size_bytes": len(raw),
                       "mtime_ns": row["mtime_ns"], "diagnostic_group": row["diagnostic_group"],
                       "already_present_in_target_audit": row["already_present_in_target_audit"],
                       "all_gates_repeated": True, "finding_count": len(findings), "finding_set_matches_prior": finding_equal,
                       "held_after_diagnostic": True, "target_export_approved": False,
                       "inspected_size_bytes": len(inspected), "inspected_sha256": sha(inspected),
                       "in_memory_sanitizer_changed_bytes": inspected != raw, "redacted_contexts_created": contexts_count,
                       "context_content_key": [source_sha, sha(inspected), PurePosixPath(name).suffix], "stage_seconds": timings})
            complete += 1
            if row["already_present_in_target_audit"]:
                existing_audit_completed = True
        except Exception as exc:
            failures += 1
            writer.add("failures", {"candidate_index": index, "repository_path": name, "source_sha256": row["sha256"],
                       "stage_seconds_completed": timings, "target_export_approved": False, **safe_error(exc)})
        # Make completed diagnostics durable within this job's output after each source.
        for label in list(writer.pending):
            if label in {"file_metadata", "failures", "python_ast_metadata"}:
                writer.flush(label)
    parts = writer.finish()
    summary = {"schema": "online-store-held-code-diagnostic-result/v1", "job_id": job_id, "stream_id": "main",
        "status": "completed" if failures == 0 else "completed_with_failed_sources",
        "candidate_files": len(rows), "verified_and_diagnosed": complete, "failed_sources": failures,
        "unique_source_hashes": 41, "redacted_contexts": total_contexts,
        "source_files_modified": False, "source_text_exported": False, "literal_values_exported": False,
        "literal_value_hashes_exported": False, "raw_application_identifiers_exported": False,
        "fixed_public_syntax_and_api_names_only": True, "project_code_executed": False, "network_operations": 0,
        "target_export_approved": False, "finding_waivers": 0,
        "semantic_review_still_required": True,
        "existing_target_python_file_audit_completed": existing_audit_completed,
        "existing_target_file_mutated": False,
        "candidate_input_sha256": INPUT_SPEC[1], "module_sha256": {name: spec[1] for name, spec in MODULES.items()},
        "parts": parts, "elapsed_seconds": round(time.monotonic() - start, 3)}
    raw = json.dumps(summary, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    require(len(raw) < PART_BYTES and writer.bytes + len(raw) < MAX_OUTPUT_BYTES and writer.files < MAX_OUTPUT_FILES,
            "summary_output_budget_exceeded")
    with (output / "diagnostic_summary.json").open("xb") as handle:
        handle.write(raw)
    print(json.dumps({"status": summary["status"], "diagnosed": complete, "failures": failures,
                      "redacted_contexts": total_contexts, "target_export_approved": False}), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status": "failed", **safe_error(exc)}), flush=True)
        raise RuntimeError("held_code_diagnostic_failed_see_sanitized_metadata") from None
