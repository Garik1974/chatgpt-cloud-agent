"""Bounded read-only external14 final private supplement. No target, queue, source or control writes.

The parent executes 14 passive private supplements. Only help native inline
script regions receive isolated original V3 plus exact memo2 scans. Source 13
repeats the pinned base gate. No original whole-document V3 scan is repeated.
"""
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import time

ROOT = r"C:\Users\igor_\Desktop\ЛК ВикСейл — для Виктора (GPT)"
PREFIX = "external_assets/ЛК ВикСейл — для Виктора (GPT)/"
SOURCE_FIELDS = ("repository_path", "source_path", "size_bytes", "mtime_ns", "sha256", "git_blob_sha1")
AUTHORIZED_SHA = "4aad89ef11db870db97d0e20e9479dfc37cb96f619a98dc930d888cc9ad1710e"
RECORD_SHA = "7219c1ba21066440a5362969a59f20177d6771fad75d4926504ec86e6ede93cf"
RECORD_SET_SHA = "b85e2a3e6ea6aa74e6f572bab969721fff2e12c5dc8c00b7ad0c1366be5f874d"
FROZEN_CODE = {
    "external14_static_facts.py": "c9dafb484e44086f78ad393bcdba4151597d7d8dba318a83616bd10823ba8880",
    "sanitize_export.py": "ddb06d1747baba0ba4a3c289742894b2910ae53e5aca40c9b77a0a456ba983ae",
    "scan_secrets_v3.py": "b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab",
    "scan_secrets_v3_memo2.py": "001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0",
    "memo2_semantic_trace.py": "ce5f0ccde7d19df35ca9d5dfa2b0ad2fd188a39f0a746d6587ee6965f7d770b5",
    "followup_predicates.py": "1801b307c550f5a69aba3b853284c13df031489155696d53d6705024c3eda63d",
    "role_completion_predicates.py": "76dc72f0bfb6e3df85a0944097255592c96de8b8c4f9641aeb26ed78ebef7416",
    "js_origin_bindings.py": "792618b40d5cca4b732a906abde3f78b5f2c5514d5504ca7242612cd29cfa6f7",
    "native_html_owners.py": "f23c29ec1557d734dff60a7cf9441c2072536f8af444d54a7395e8e5c7d2c881",
    "html22_role_facts.py": "89afed29ed189a82b02a6564a4c25eb33434f3ae7c686bf5ae72dfa1867d28fb",
}
NEW_CODE = {"external14_supplement_facts.py", "external14_supplement_driver.py"}
PART_BYTES = 600 * 1024
OUTPUT_BYTES = 78 * 1024 * 1024
OUTPUT_FILES = 198


def require(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def encoded(value):
    return canonical(value) + b"\n"


def safe_error(exc):
    code = str(exc) if type(exc) is ValueError and re.fullmatch("[a-z0-9_]{1,100}", str(exc)) else "operation_failed"
    return {"error_type": type(exc).__name__, "error_code": code}


def identity(meta):
    return (meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns,
            meta.st_mode, getattr(meta, "st_file_attributes", 0))


def no_reparse(path):
    for item in (path, *path.parents):
        meta = item.lstat()
        require(not stat.S_ISLNK(meta.st_mode) and not getattr(meta, "st_file_attributes", 0) & 0x400,
                "external14_reparse_forbidden")


def read_regular(path, limit):
    no_reparse(path)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 <= before.st_size < limit, "external14_file_bound")
    with path.open("rb") as handle:
        opened = os.fstat(handle.fileno())
        require(identity(opened)[:4] == identity(before)[:4] and stat.S_ISREG(opened.st_mode),
                "external14_opened_identity")
        raw = handle.read(limit + 1)
        closed = os.fstat(handle.fileno())
    require(identity(closed)[:4] == identity(before)[:4] and stat.S_ISREG(closed.st_mode)
            and identity(before) == identity(path.lstat()) and len(raw) == before.st_size,
            "external14_read_identity")
    no_reparse(path)
    return raw, identity(before)


def source_read(row):
    raw, before = read_regular(Path(row["source_path"]), 1024 * 1024)
    require((len(raw), str(before[3]), sha(raw), blob(raw))
            == (row["size_bytes"], row["mtime_ns"], row["sha256"], row["git_blob_sha1"]),
            "external14_source_six_pins_changed")
    return raw, before


def validate_records(rows, authorized):
    require(len(rows) == 14 and sha(canonical(rows)) == RECORD_SET_SHA, "external14_exact_record_set")
    require(len(authorized) == 382 and all(set(a) == set(SOURCE_FIELDS) for a in authorized),
            "external14_authorization_schema")
    exact = {a["repository_path"]: a for a in authorized}
    require(len(exact) == 382 and len({a["repository_path"].casefold() for a in authorized}) == 382,
            "external14_authorization_unique")
    seen = set()
    for row in rows:
        name = row["repository_path"]
        require(name.startswith(PREFIX) and name in exact and name.casefold() not in seen,
                "external14_candidate_outside_authorized_paths")
        seen.add(name.casefold())
        relative = name[len(PREFIX):]
        path = PurePosixPath(relative)
        require(str(path) == relative and not path.is_absolute() and "\\" not in relative and ":" not in relative
                and all(p not in ("", ".", "..") and p.casefold() != ".git" for p in path.parts),
                "external14_relative_source_path_invalid")
        require(row["source_path"] == ntpath.join(ROOT, *relative.split("/"))
                and all(row[f] == exact[name][f] for f in SOURCE_FIELDS), "external14_authorized_six_pins_mismatch")
        require(sha(canonical(row["prior_findings"])) == row["prior_full_findings_sha256"]
                and all(f["path"] == name for f in row["prior_findings"]), "external14_full_findings_pin")
        require(row["transfer_allowed"] is False and row["all_original_holds_retained"] is True,
                "external14_read_only_holds_required")
        for q in row["requests"]:
            require(q["expected_token_kind"] in ("identifier", "string", "symbol", "number"),
                    "external14_anchor_kind_required")
    require([r["probe_index"] for r in rows] == list(range(1, 15))
            and sum(r["probe_kind"] == "js_exact" for r in rows) == 11
            and sum(len(r["prior_findings"]) for r in rows) == 384
            and sum(r["size_bytes"] for r in rows) == 1813559,
            "external14_exact_counts_changed")


def load_inputs(directory, expected_plan_sha):
    require(os.name == "nt", "external14_windows_required")
    plan_raw, unused = read_regular(directory / "external14_supplement_plan.json", 1024 * 1024)
    require(sha(plan_raw) == expected_plan_sha, "external14_plan_pin")
    plan = json.loads(plan_raw)
    require(plan["schema"] == "online-store-external14-readonly-plan/v1"
            and re.fullmatch("[a-f0-9]{32}", plan["job_id"])
            and os.environ.get("CLOUD_AGENT_JOB_ID") == plan["job_id"]
            and plan["stream_id"] == os.environ.get("CLOUD_AGENT_STREAM_ID") == "main"
            and plan["queue_repository"] == os.environ.get("CLOUD_AGENT_REPOSITORY") == "Garik1974/chatgpt-cloud-agent"
            and plan["queue_branch"] == os.environ.get("CLOUD_AGENT_BRANCH") == "main"
            and plan["read_only"] is True and plan["transfer_allowed"] is False,
            "external14_job_or_scope_identity")
    require(set(plan["input_pins"]) == set(FROZEN_CODE) | NEW_CODE
            | {"external14_probe_records.json", "external_authorized_382_paths.json"},
            "external14_input_set_changed")
    values = {}
    for name, pin in plan["input_pins"].items():
        require(re.fullmatch("[a-z0-9_]+[.](py|json)", name), "external14_input_name")
        raw, unused = read_regular(directory / name, 8 * 1024 * 1024)
        require(len(raw) == pin["size_bytes"] and sha(raw) == pin["sha256"], "external14_input_pin")
        values[name] = raw
    for name, digest in FROZEN_CODE.items():
        require(sha(values[name]) == digest, "external14_frozen_helper_pin")
    require(sha(values["external14_probe_records.json"]) == RECORD_SHA
            and sha(values["external_authorized_382_paths.json"]) == AUTHORIZED_SHA,
            "external14_record_or_authorization_pin")
    rows = json.loads(values["external14_probe_records.json"])
    validate_records(rows, json.loads(values["external_authorized_382_paths.json"]))
    return plan, rows, values


def modules_from(values):
    modules = {}
    for name in set(FROZEN_CODE) | {"external14_supplement_facts.py"}:
        namespace = {"__name__": "external14_pinned_" + name.replace(".", "_")}
        exec(compile(values[name].decode("utf-8"), name, "exec"), namespace)
        modules[name] = namespace
    return modules


class Writer:
    def __init__(self, directory):
        self.directory, self.parts, self.total = directory, [], 0

    def write(self, label, value):
        require(re.fullmatch("[a-z0-9_]{1,180}", label), "external14_output_label")
        raw = encoded(value)
        require(len(raw) <= PART_BYTES and self.total + len(raw) <= 16 * 1024 * 1024
                and len(self.parts) < 60, "external14_worker_output_bound")
        name = label + ".json"
        with (self.directory / name).open("xb") as handle:
            handle.write(raw)
        part = {"name": name, "size_bytes": len(raw), "sha256": sha(raw)}
        self.parts.append(part)
        self.total += len(raw)
        return part

    def emit(self, label, value):
        if len(encoded(value)) <= PART_BYTES:
            return self.write(label, value)
        if isinstance(value, list):
            batches, current = [], []
            for i, record in enumerate(value):
                if len(encoded(record)) > PART_BYTES // 2:
                    record = {"external_record": self.emit(label + "_item_%03d" % i, record)}
                if current and len(encoded(current + [record])) > PART_BYTES:
                    batches.append(self.write(label + "_part_%03d" % len(batches), current))
                    current = []
                current.append(record)
            if current:
                batches.append(self.write(label + "_part_%03d" % len(batches), current))
            return self.write(label, {"schema": "external14-metadata-list-parts/v1", "record_count": len(value), "parts": batches})
        require(isinstance(value, dict), "external14_oversized_scalar")
        reduced = dict(value)
        for key, item in sorted(value.items(), key=lambda kv: len(encoded(kv[1])), reverse=True):
            if len(encoded(reduced)) <= PART_BYTES:
                break
            require(isinstance(item, (dict, list)), "external14_oversized_metadata_scalar")
            reduced[key] = {"external_metadata": self.emit(label + "_" + key, item)}
        return self.write(label, reduced)


def worker(directory, output, expected_plan_sha, index, phase):
    plan, rows, values = load_inputs(directory, expected_plan_sha)
    require(1 <= index <= len(rows) and phase == "passive", "external14_worker_arguments")
    row = rows[index - 1]
    require(phase != "exact" or row["probe_kind"] == "js_exact", "external14_exact_phase_scope")
    no_reparse(output)
    modules = modules_from(values)
    started = time.monotonic()
    writer = Writer(output)
    try:
        raw, before = source_read(row)
        helper = modules["external14_supplement_facts.py"]
        facts = helper["passive"](raw, row, modules)
        after, identity_after = source_read(row)
        require(before == identity_after and after == raw, "external14_source_changed_after_analysis")
        root = writer.emit("source_%02d_%s" % (index, phase), facts)
        report = {"status": "completed_holds_retained", "root": root, "source_before_after_verified": True}
    except Exception as exc:
        report = {"status": "failed_still_held", **safe_error(exc), "source_before_after_verified": False}
    report.update({"probe_index": index, "phase": phase, "source_sha256": row["sha256"],
        "repository_path": row["repository_path"], "parts": writer.parts,
        "elapsed_seconds": round(time.monotonic() - started, 6), "transfer_allowed": False})
    with (output / "worker_manifest.json").open("xb") as handle:
        handle.write(encoded(report))


def main(expected_plan_sha):
    directory = Path(os.environ["CLOUD_AGENT_INPUT_DIR"])
    output_parent = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
    require(directory.is_absolute() and output_parent.is_absolute(), "external14_absolute_job_directories")
    no_reparse(directory)
    no_reparse(output_parent)
    root_key = ntpath.normcase(ROOT)
    for path in (directory, output_parent):
        require(not ntpath.normcase(str(path)).startswith(root_key + "\\"), "external14_job_source_overlap")
    plan, rows, values = load_inputs(directory, expected_plan_sha)
    output = output_parent / "external14_supplement"
    output.mkdir(exist_ok=False)
    no_reparse(output)
    modules = modules_from(values)
    tests = {"predicates": modules["followup_predicates.py"]["self_test"](modules["scan_secrets_v3.py"]),
        "roles": modules["role_completion_predicates.py"]["self_test"](modules["scan_secrets_v3.py"], modules["followup_predicates.py"]),
        "binder": modules["js_origin_bindings.py"]["self_test"](modules["scan_secrets_v3.py"], modules["followup_predicates.py"]),
        "coins": modules["html22_role_facts.py"]["self_test"](modules["scan_secrets_v3.py"], modules["followup_predicates.py"])}
    require(plan["passive_child_seconds"] == 90 and plan["exact_child_seconds"] == 90,
            "external14_child_budget_changed")
    tests["supplement"] = modules["external14_supplement_facts.py"]["self_test"](modules)
    phases = [(r, "passive") for r in rows]
    reports, parts, total = [], [], 0
    retained = [{**{key: row[key] for key in SOURCE_FIELDS},
        "probe_index": row["probe_index"], "prior_evidence_job_id": row["evidence_job_id"],
        "full_original_findings": row["prior_findings"],
        "full_original_findings_sha256": row["prior_full_findings_sha256"],
        "all_original_holds_retained": True, "transfer_allowed": False} for row in rows]
    retained_raw = encoded(retained)
    require(len(retained_raw) <= PART_BYTES, "external14_retained_findings_part_bound")
    with (output / "frozen_source_and_findings.json").open("xb") as handle:
        handle.write(retained_raw)
    parts.append({"name": "frozen_source_and_findings.json", "path": "external14_supplement/frozen_source_and_findings.json",
        "size_bytes": len(retained_raw), "sha256": sha(retained_raw)})
    total += len(retained_raw)
    started = time.monotonic()
    for phase_index, (row, phase) in enumerate(phases):
        if time.monotonic() - started >= 1500:
            reports.extend({"probe_index": pending_row["probe_index"], "phase": pending_phase,
                "repository_path": pending_row["repository_path"], "source_sha256": pending_row["sha256"],
                "status": "not_run_still_held", "error_code": "external14_job_budget_before_phase",
                "transfer_allowed": False} for pending_row, pending_phase in phases[phase_index:])
            break
        tick = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="external14_readonly_") as temporary:
            child_output = Path(temporary)
            no_reparse(child_output)
            command = [sys.executable, "-I", "-S", str(directory / "external14_supplement_driver.py"),
                "worker", str(directory), str(child_output), expected_plan_sha, str(row["probe_index"]), phase]
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            timed_out = False
            try:
                process.wait(timeout=plan[phase + "_child_seconds"])
            except subprocess.TimeoutExpired:
                timed_out = True
                process.kill()
                process.wait(timeout=10)
            report = {"probe_index": row["probe_index"], "phase": phase, "repository_path": row["repository_path"],
                "source_sha256": row["sha256"], "status": "failed_still_held", "transfer_allowed": False,
                "process_deadline_reached": timed_out, "exit_code": process.returncode,
                "elapsed_seconds": round(time.monotonic() - tick, 6)}
            manifest_path = child_output / "worker_manifest.json"
            if not timed_out and process.returncode == 0 and manifest_path.is_file():
                manifest_raw, unused = read_regular(manifest_path, 1024 * 1024)
                child = json.loads(manifest_raw)
                require(child["probe_index"] == row["probe_index"] and child["phase"] == phase
                        and child["source_sha256"] == row["sha256"], "external14_child_result_identity")
                for part in child["parts"]:
                    require(re.fullmatch("[a-z0-9_]+[.]json", part["name"]), "external14_child_part_name")
                    payload, unused = read_regular(child_output / part["name"], PART_BYTES + 1)
                    require(len(payload) == part["size_bytes"] and sha(payload) == part["sha256"],
                            "external14_child_part_hash")
                    require(total + len(payload) < OUTPUT_BYTES and len(parts) + 1 < OUTPUT_FILES,
                            "external14_job_output_budget")
                    with (output / part["name"]).open("xb") as handle:
                        handle.write(payload)
                    total += len(payload)
                    parts.append({**part, "path": "external14_supplement/" + part["name"]})
                report.update(child)
            reports.append(report)
        print(json.dumps({"stage": "external14_supplement", "probe_index": row["probe_index"],
            "phase": phase, "status": report["status"]}), flush=True)
    completed = [r for r in reports if r["status"] == "completed_holds_retained"]
    summary = {"schema": "online-store-external14-supplement-result/v1", "job_id": plan["job_id"], "stream_id": "main",
        "status": "completed_holds_retained" if len(completed) == len(phases) else "incomplete_still_held",
        "source_paths_planned": 14, "full_original_findings_preserved": 384, "historical_findings_records_sha256": RECORD_SHA,
        "passive_phases_completed": sum(r["phase"] == "passive" for r in completed),
        "fresh_memo2_exact_js_phases_completed": sum(r["phase"] == "exact" for r in completed),
        "failed_or_timed_out_phases": len(phases) - len(completed), "synthetic_tests": tests,
        "reports": reports, "parts": parts, "original_uncached_v3_full_source_passes_this_job": 0,
        "help_inline_script_original_and_memo2_analysis_completed": any(r["probe_index"] == 1 for r in completed),
        "source13_base_gate_repeated_and_exact_metadata_compared": any(r["probe_index"] == 13 for r in completed),
        "help_html_original_whole_document_recursion_repeated": False,
        "help_html_analysis": "native_inline_script_isolated_original_v3_and_exact_memo2_roles",
        "other_frozen_gates_repeated_this_job": False, "all_original_holds_retained": True,
        "source_files_modified": False, "source_files_deleted": False, "source_payload_written_to_disk": False,
        "project_code_executed": False, "network_operations": 0, "target_written": False,
        "raw_stdout_stderr_exported": False, "source_values_or_individual_value_hashes_output": False,
        "transfer_allowed": False, "elapsed_seconds": round(time.monotonic() - started, 6)}
    summary_raw = encoded(summary)
    require(len(summary_raw) <= PART_BYTES and total + len(summary_raw) < OUTPUT_BYTES, "external14_summary_budget")
    with (output / "summary.json").open("xb") as handle:
        handle.write(summary_raw)
    print(json.dumps({"status": summary["status"], "passive_completed": summary["passive_phases_completed"],
        "exact_js_completed": summary["fresh_memo2_exact_js_phases_completed"],
        "failed_or_timed_out": summary["failed_or_timed_out_phases"]}), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 7 and sys.argv[1] == "worker":
        worker(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], int(sys.argv[5]), sys.argv[6])
    else:
        try:
            main(EXPECTED_PLAN_SHA256)
        except Exception as exc:
            print(json.dumps({"status": "failed_still_held", **safe_error(exc)}), flush=True)
            raise RuntimeError("external14_readonly_failed_see_metadata") from None
