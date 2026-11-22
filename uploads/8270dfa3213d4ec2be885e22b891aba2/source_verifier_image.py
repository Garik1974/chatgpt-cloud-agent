"""Exact Image-rule source verifier; no blanket telemetry suppression.

Imports perform no I/O. The caller supplies only the pinned frozen scanners,
the pinned original source-path verifier, and the exact reviewed alias row.
All base/secret/media findings must be empty and all bytes unchanged. Only the
complete, exact additional-gate finding multiset is resolved by prior review.
There is no network, source write, replacement, or project-code execution.
"""
import collections
import hashlib
import json
import re


SEMANTIC_ALLOWANCES_SHA256 = "a1e2e5098b87f937789bb1ae39bcdc1ee9f939ad98b690c9b7ecb6a6a5440bb9"
TRANSFER_PINS_SHA256 = "b908e12e065dce6d6ba298c98f57ddd05c7d3db80f9ebd34a58016f51f28dc18"
SEMANTIC_REVIEW_JOB_ID = "7bfbc07223bd41519174e40f22333e7c"
ONLY_RULE = "telemetry.extra_image_instance_request"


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


def expected_candidate(pin):
    return {
        "source_path": pin["source_path"], "repository_path": pin["repository_path"],
        "size_bytes": pin["source_size_bytes"], "mtime_ns": pin["source_mtime_ns"],
        "sha256": pin["source_sha256"], "git_blob_sha1": pin["source_git_blob_sha1"],
        "export_size": pin["expected_export_size_bytes"],
        "export_sha256": pin["expected_export_sha256"],
        "export_git_blob_sha1": pin["expected_export_git_blob_sha1"],
        "export_changed": False, "scan_complete": False, "review_required": True,
        "image_semantic_review_job_id": SEMANTIC_REVIEW_JOB_ID,
        "fresh_source_inventory_job_id": pin["provenance"]["fresh_source_job_id"],
    }


class ImageReviewRequired(Exception):
    def __init__(self, code, findings):
        super().__init__(code)
        self.code = code
        self.safe_metadata = safe_finding_metadata(findings)


def safe_finding_metadata(findings):
    """No values, arbitrary text, URLs, field names, or value hashes."""
    result = []
    for finding in findings[:64]:
        record = {}
        rule = finding.get("rule")
        if isinstance(rule, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,160}", rule):
            record["rule"] = rule
        else:
            record["rule"] = "unrecognized_finding_metadata"
        if finding.get("severity") in {"info", "review", "block"}:
            record["severity"] = finding["severity"]
        for key in ("line", "count"):
            if type(finding.get(key)) is int and 0 <= finding[key] <= 100000000:
                record[key] = finding[key]
        result.append(record)
    return {"findings": result, "finding_count": len(findings), "metadata_truncated": len(findings) > 64}


def inspect_reviewed_bytes(name, raw, pin, scope, modules, extra):
    """Run every gate; exact review resolution occurs only after all gates ran."""
    require(name == pin["repository_path"] and isinstance(raw, bytes), "image_path_or_byte_type_mismatch")
    require((len(raw), sha(raw), git_sha(raw)) ==
            (pin["source_size_bytes"], pin["source_sha256"], pin["source_git_blob_sha1"]),
            "image_source_content_pin_mismatch")
    require((len(raw), sha(raw), git_sha(raw)) ==
            (pin["expected_export_size_bytes"], pin["expected_export_sha256"], pin["expected_export_git_blob_sha1"]),
            "image_source_export_pins_not_identical")
    require(pin["expected_base_findings"] == [], "image_base_allowances_forbidden")
    cleaned, changes, findings, held, allowed = scope["inspect_copy"](name, raw, modules, {})
    if findings or held or allowed:
        raise ImageReviewRequired("image_base_secret_media_or_telemetry_gate_not_clear", findings)
    require(cleaned == raw and changes == [], "image_sanitizer_changed_reviewed_bytes")
    supplemental = extra["scan_client_telemetry_extra"](name, cleaned, modules["BASE"])
    expected = pin["expected_full_extra_findings"]
    require(isinstance(expected, list) and 1 <= len(expected) <= 2, "image_review_signature_count_invalid")
    for finding in expected:
        require(set(finding) == {"path", "rule", "severity", "line", "count"}
                and finding["path"] == name and finding["rule"] == ONLY_RULE
                and finding["severity"] == "review" and finding["count"] == 1
                and type(finding["line"]) is int and finding["line"] > 0,
                "image_review_signature_shape_invalid")
    if multiset(supplemental) != multiset(expected):
        raise ImageReviewRequired("image_additional_findings_changed_or_unreviewed", supplemental)
    require((len(cleaned), sha(cleaned), git_sha(cleaned)) ==
            (pin["expected_export_size_bytes"], pin["expected_export_sha256"], pin["expected_export_git_blob_sha1"]),
            "image_export_content_pin_mismatch")
    resolutions = [{"finding": finding, "resolution": "reviewed_false_positive_for_exact_bytes",
                    "source_sha256": pin["source_sha256"], "source_git_blob_sha1": pin["source_git_blob_sha1"],
                    "semantic_review_job_id": SEMANTIC_REVIEW_JOB_ID,
                    "semantic_allowances_sha256": SEMANTIC_ALLOWANCES_SHA256,
                    "image_transfer_pins_sha256": TRANSFER_PINS_SHA256}
                   for finding in supplemental]
    return cleaned, resolutions


def verified_copy(row, pin, scope, modules, extra, base_verifier):
    require(canonical(row) == canonical(expected_candidate(pin)), "image_candidate_not_exact_reviewed_pin")
    path = base_verifier["check_source_path"](row, scope)
    metadata, source_sha, source_git, raw = scope["read_source"](path)
    require(raw is not None, "image_source_exceeds_memory_review_limit")
    require((metadata.st_size, str(metadata.st_mtime_ns), source_sha, source_git) ==
            (row["size_bytes"], row["mtime_ns"], row["sha256"], row["git_blob_sha1"]),
            "image_source_checkpoint_content_changed")
    identity = stat_identity(metadata)
    exported, resolutions = inspect_reviewed_bytes(row["repository_path"], raw, pin, scope, modules, extra)
    checked = base_verifier["check_source_path"](row, scope)
    require(stat_identity(checked.lstat()) == identity, "image_source_identity_changed_after_scan")
    selected = {**row, "scan_complete": True, "review_required": False,
                "exact_image_allowance_applied": True,
                "image_transfer_pins_sha256": TRANSFER_PINS_SHA256,
                "resolved_supplemental_findings": len(resolutions),
                "base_secret_media_findings": 0, "source_export_bytes_identical": True}
    return selected, exported, resolutions, identity


def verify_final_checkpoint(row, identity, scope, base_verifier):
    """Fresh readonly source rehash immediately before native publication."""
    path = base_verifier["check_source_path"](row, scope)
    metadata, source_sha, source_git, raw = scope["read_source"](path)
    require(raw is not None and stat_identity(metadata) == identity
            and (len(raw), source_sha, source_git) ==
            (row["size_bytes"], row["sha256"], row["git_blob_sha1"]),
            "image_source_changed_before_push")
    require(stat_identity(path.lstat()) == identity, "image_source_identity_changed_before_push")
