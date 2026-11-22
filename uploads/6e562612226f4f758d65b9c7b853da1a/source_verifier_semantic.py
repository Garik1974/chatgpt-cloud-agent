"""Verify one exact semantically approved record with all frozen gates.

No scanner is modified. No source code is executed. Bytes are never changed.
An exact complete raw finding multiset is retained as review evidence.
"""
import collections
import hashlib
import json
import re


def require(condition, code):
    if not condition:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def multiset(findings):
    return collections.Counter(canonical(finding) for finding in findings)


def stat_identity(metadata):
    return (metadata.st_dev, metadata.st_ino, metadata.st_size, metadata.st_mtime_ns,
            metadata.st_mode, getattr(metadata, "st_file_attributes", 0))


def safe_finding_metadata(findings):
    records = []
    for finding in findings[:64]:
        rule = finding.get("rule")
        item = {"rule": rule if isinstance(rule, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", rule)
                else "unrecognized_finding_metadata"}
        if finding.get("severity") in {"info", "review", "block"}:
            item["severity"] = finding["severity"]
        for key in ("count", "line"):
            if type(finding.get(key)) is int and 0 <= finding[key] <= 100000000:
                item[key] = finding[key]
        records.append(item)
    return {"findings": records, "finding_count": len(findings), "metadata_truncated": len(findings) > 64}


class SemanticReviewRequired(Exception):
    def __init__(self, code, findings=()):
        super().__init__(code)
        self.code = code
        self.safe_metadata = safe_finding_metadata(findings)


def inspect_reviewed_bytes(row, raw, scope, modules, extra, policy):
    name = row["repository_path"]
    require(isinstance(raw, bytes) and (len(raw), sha(raw), git_sha(raw))
            == (row["size_bytes"], row["sha256"], row["git_blob_sha1"]),
            "semantic_source_content_pin_mismatch")
    expected = row["prior_findings"]
    require(isinstance(expected, list) and expected
            and all(isinstance(f, dict) and f.get("path") == name for f in expected)
            and any(f.get("severity") in {"block", "review"} for f in expected),
            "semantic_expected_full_findings_invalid")
    cleaned, changes, findings, held, allowed = scope["inspect_copy"](name, raw, modules, {})
    supplemental = extra["scan_client_telemetry_extra"](name, cleaned, modules["BASE"])
    actual = findings + supplemental
    require(cleaned == raw and changes == [], "semantic_sanitizer_changed_reviewed_bytes")
    if multiset(actual) != multiset(expected):
        raise SemanticReviewRequired("semantic_complete_finding_multiset_changed", actual)
    if allowed is not False or not (held or any(f.get("severity") in {"block", "review"} for f in supplemental)):
        raise SemanticReviewRequired("semantic_frozen_gate_contract_changed", actual)
    require((len(cleaned), sha(cleaned), git_sha(cleaned))
            == (row["size_bytes"], row["sha256"], row["git_blob_sha1"]),
            "semantic_export_content_pin_mismatch")
    common = {"repository_path": name, "source_sha256": row["sha256"],
              "source_git_blob_sha1": row["git_blob_sha1"], "review_id": policy["review_id"],
              "reviewed_records_sha256": policy["record_input_sha256"],
              "semantic_evidence_job_id": policy["evidence_job_id"]}
    resolutions = [{**common, "finding": finding,
                    "resolution": "exact_source_and_full_finding_semantic_decision"}
                   for finding in actual]
    evidence = {**common, "original_frozen_findings_retained": findings,
                "supplemental_findings_retained": supplemental,
                "full_finding_multiset_matches_review": True,
                "source_export_bytes_identical": True,
                "all_original_frozen_gates_repeated": True,
                "scanner_allowances_supplied": False,
                "resolved_finding_count": len(actual), "unresolved_finding_count": 0}
    return cleaned, resolutions, evidence


def read_verified(row, scope, base_verifier):
    path = base_verifier["check_source_path"](row, scope)
    metadata, digest, blob, raw = scope["read_source"](path)
    require(raw is not None and (metadata.st_size, str(metadata.st_mtime_ns), digest, blob)
            == (row["size_bytes"], row["mtime_ns"], row["sha256"], row["git_blob_sha1"]),
            "semantic_source_checkpoint_content_changed")
    return path, metadata, raw


def verified_copy(row, pinned_row, scope, modules, extra, base_verifier, policy):
    require(canonical(row) == canonical(pinned_row), "semantic_candidate_not_exact_reviewed_record")
    path, metadata, raw = read_verified(row, scope, base_verifier)
    identity = stat_identity(metadata)
    exported, resolutions, evidence = inspect_reviewed_bytes(row, raw, scope, modules, extra, policy)
    checked_path, checked_metadata, after = read_verified(row, scope, base_verifier)
    require(after == raw and stat_identity(checked_metadata) == identity
            and stat_identity(checked_path.lstat()) == identity, "semantic_source_changed_after_analysis")
    selected = {**row, "export_size": row["size_bytes"], "export_sha256": row["sha256"],
        "export_git_blob_sha1": row["git_blob_sha1"], "export_changed": False,
        "scan_complete": True, "review_required": False,
        "exact_semantic_resolution_applied": True, "review_id": policy["review_id"],
        "reviewed_records_sha256": policy["record_input_sha256"],
        "resolved_full_findings": len(resolutions), "unresolved_findings": 0,
        "source_export_bytes_identical": True, "source_sanitization_applied": False}
    return selected, exported, resolutions, evidence, identity


def verify_final_checkpoint(row, identity, scope, base_verifier):
    path, metadata, raw = read_verified(row, scope, base_verifier)
    require(stat_identity(metadata) == identity and stat_identity(path.lstat()) == identity,
            "semantic_source_identity_changed_before_push")
