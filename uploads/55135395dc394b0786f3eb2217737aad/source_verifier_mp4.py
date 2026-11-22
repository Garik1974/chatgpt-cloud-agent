"""Exact reviewed MP4 adapter; frozen scanners/parser stay unchanged.

Source/export bytes are identical. The only resolutions are complete exact
whole-file signatures and exact known technical metadata payload signatures
for the four approved aliases. Every diagnostic must equal the reviewed one.
No source execution, source writes, subprocesses, sanitization or network.
"""
import collections
import hashlib
import json
import re

TRANSFER_PINS_SHA256 = "4818723974886e705f947ab95ce013e7873c6be1b8401d0a252ab94510361c6d"
PARSER_SHA256 = "bb470458111feabc9f4f4a350b8578a290fc7d81d21ff8d22724f8c1e248a7b8"
SEMANTIC_REVIEW_JOB_ID = "69e3df7c9e484d86955752ff360100b8"
METADATA_NAME = "passive_media_metadata.txt"
FORMAT_RULE = "secret.v3.text_encoding_or_binary_review"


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
    return {"source_path": pin["source_path"], "repository_path": pin["repository_path"],
        "size_bytes": pin["source_size_bytes"], "mtime_ns": pin["source_mtime_ns"],
        "sha256": pin["source_sha256"], "git_blob_sha1": pin["source_git_blob_sha1"],
        "export_size": pin["expected_export_size_bytes"], "export_sha256": pin["expected_export_sha256"],
        "export_git_blob_sha1": pin["expected_export_git_blob_sha1"],
        "export_changed": False, "scan_complete": False, "review_required": True,
        "mp4_semantic_review_job_id": SEMANTIC_REVIEW_JOB_ID,
        "fresh_source_review_job_id": pin["provenance"]["fresh_source_job_id"]}


def safe_finding_metadata(findings):
    """Held-path error evidence never returns arbitrary scanner string fields."""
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


class MP4ReviewRequired(Exception):
    def __init__(self, code, findings=()):
        super().__init__(code)
        self.code = code
        self.safe_metadata = safe_finding_metadata(findings)


def finding_summary(findings):
    """Same fixed metadata contract as the frozen read-only review runner."""
    counts = collections.Counter()
    for finding in findings:
        rule, severity = finding.get("rule"), finding.get("severity")
        require(isinstance(rule, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", rule)
                and severity in {"block", "review", "info"}, "scanner_metadata_contract_changed")
        counts[(rule, severity)] += 1
    return {"finding_count": len(findings), "rules": [{"rule": rule, "severity": severity, "count": count}
            for (rule, severity), count in sorted(counts.items())], "raw_values_output": False, "findings_waived": False}


def validate_content_pin(pin, content):
    require((pin["source_size_bytes"], pin["source_sha256"], pin["source_git_blob_sha1"])
            == (content["source_size_bytes"], content["source_sha256"], content["source_git_blob_sha1"]),
            "mp4_content_alias_pin_mismatch")
    require((pin["expected_export_size_bytes"], pin["expected_export_sha256"], pin["expected_export_git_blob_sha1"])
            == (pin["source_size_bytes"], pin["source_sha256"], pin["source_git_blob_sha1"]),
            "mp4_source_export_pins_not_identical")
    expected = [{"path": pin["repository_path"], "rule": "mp4.descriptive_metadata_box", "severity": "review",
                 "count": 1, "box_type": "75647461"},
                {"path": pin["repository_path"], "rule": "mp4.codec_metadata_not_checked", "severity": "review", "count": 1}]
    require(multiset(pin["expected_full_base_findings"]) == multiset(expected)
            and pin["expected_full_extra_findings"] == [], "mp4_review_signature_invalid")
    diagnostic = content["expected_parser_diagnostic"]
    require(sha(canonical(diagnostic)) == content["expected_parser_diagnostic_sha256"]
            and diagnostic["diagnostic_complete"] is True and diagnostic["container_structure_complete"] is True
            and diagnostic["supported_codec_metadata_complete"] is True
            and diagnostic["descriptive_metadata_matches_only_known_technical_classes"] is True
            and diagnostic["target_export_approved"] is False
            and diagnostic["coverage"]["all_mdat_bytes_accounted_for"] is True
            and diagnostic["coverage"]["overlap_free"] is True
            and diagnostic["coverage"]["all_sample_extents_in_mdat"] is True
            and diagnostic["coverage"]["unreferenced_padding_bytes"] == 0
            and diagnostic["coverage"]["sample_extents_checked"] == 96,
            "mp4_reviewed_diagnostic_identity_invalid")
    scans = content["expected_metadata_payload_scans"]
    require(len(scans) == 5 and [s["payload_index"] for s in scans] == list(range(1, 6)), "mp4_payload_scan_count_invalid")
    unresolved = [s for s in scans if s["expected_full_findings"]]
    require(len(unresolved) == 3, "mp4_reviewed_metadata_finding_count_invalid")
    exact = [{"path": METADATA_NAME, "rule": FORMAT_RULE, "severity": "review", "count": 1, "line": 1}]
    require(all(s["expected_full_findings"] == exact for s in unresolved), "mp4_payload_full_signature_invalid")
    require([(s["metadata_class"], s["input_bytes"]) for s in unresolved]
            == [("media_handler", 13), ("media_handler", 1), ("sei", 665)], "mp4_payload_class_signature_invalid")


def inspect_reviewed_bytes(name, raw, pin, content, scope, modules, extra, parser):
    require(name == pin["repository_path"] and isinstance(raw, bytes), "mp4_path_or_byte_type_mismatch")
    validate_content_pin(pin, content)
    require((len(raw), sha(raw), git_sha(raw))
            == (pin["source_size_bytes"], pin["source_sha256"], pin["source_git_blob_sha1"]),
            "mp4_source_content_pin_mismatch")
    cleaned, changes, findings, held, allowed = scope["inspect_copy"](name, raw, modules, {})
    supplemental = extra["scan_client_telemetry_extra"](name, cleaned, modules["BASE"])
    require(cleaned == raw and changes == [], "mp4_sanitizer_changed_reviewed_bytes")
    if multiset(findings) != multiset(pin["expected_full_base_findings"]) or held is not True or allowed is not False:
        raise MP4ReviewRequired("mp4_fullfile_findings_changed_or_unreviewed", findings)
    if supplemental:
        raise MP4ReviewRequired("mp4_additional_telemetry_not_clear", supplemental)
    scans = []

    def inspect_payload(payload):
        require(isinstance(payload, bytes) and len(payload) <= 1024 * 1024 and len(scans) < 20, "mp4_metadata_payload_budget")
        found = modules["BASE"]["scan_secrets"](METADATA_NAME, payload)
        found += modules["V3"]["scan_secrets_v3"](METADATA_NAME, payload)
        scans.append({"payload_index": len(scans) + 1, "input_bytes": len(payload), "full_findings": found})
        report = finding_summary(found)
        report.update(input_bytes=len(payload), finite_signature_and_text_scanners_repeated=True)
        return report

    diagnostic = parser["inspect_mp4"](raw, inspect_payload)
    all_metadata_findings = [f for s in scans for f in s["full_findings"]]
    if (diagnostic.get("diagnostic_complete") is not True
            or diagnostic.get("container_structure_complete") is not True
            or diagnostic.get("supported_codec_metadata_complete") is not True
            or diagnostic.get("descriptive_metadata_matches_only_known_technical_classes") is not True):
        raise MP4ReviewRequired("mp4_parser_incomplete_or_unrecognized_metadata", findings + all_metadata_findings)
    if canonical(diagnostic) != canonical(content["expected_parser_diagnostic"]):
        raise MP4ReviewRequired("mp4_full_diagnostic_changed_since_semantic_review", findings + all_metadata_findings)
    actual_metadata = [m for m in diagnostic["metadata"] if "secret_scan" in m]
    expected_scans = content["expected_metadata_payload_scans"]
    require(len(scans) == len(actual_metadata) == len(expected_scans) == 5, "mp4_payload_scan_count_changed")
    for observed, metadata, expected in zip(scans, actual_metadata, expected_scans):
        observed["metadata_class"] = metadata["class"]
        observed["offset"] = metadata.get("offset", metadata.get("nal_offset", 0))
        signature = {**observed}
        signature["expected_full_findings"] = signature.pop("full_findings")
        if canonical(signature) != canonical(expected):
            raise MP4ReviewRequired("mp4_exact_metadata_signature_changed", observed["full_findings"])
    require((len(cleaned), sha(cleaned), git_sha(cleaned))
            == (pin["expected_export_size_bytes"], pin["expected_export_sha256"], pin["expected_export_git_blob_sha1"]),
            "mp4_export_content_pin_mismatch")
    common = {"source_sha256": pin["source_sha256"], "source_git_blob_sha1": pin["source_git_blob_sha1"],
              "repository_path": name, "semantic_review_job_id": SEMANTIC_REVIEW_JOB_ID,
              "exact_transfer_pins_sha256": TRANSFER_PINS_SHA256, "parser_sha256": PARSER_SHA256}
    resolutions = [{**common, "finding_scope": "whole_file", "finding": finding,
                    "resolution": "exact_semantic_review_of_technical_mp4_metadata"} for finding in findings]
    for scan in scans:
        for finding in scan["full_findings"]:
            resolutions.append({**common, "finding_scope": "metadata_payload", "payload_index": scan["payload_index"],
                "metadata_class": scan["metadata_class"], "offset": scan["offset"], "input_bytes": scan["input_bytes"],
                "finding": finding, "resolution": "exact_standard_technical_field_terminal_nul_format_finding"})
    evidence = {**common, "fullfile_findings_retained": findings, "supplemental_findings_retained": supplemental,
        "metadata_payload_scans": scans, "parser_diagnostic": diagnostic, "full_diagnostic_matches_review": True,
        "source_export_bytes_identical": True, "metadata_values_or_payloads_exported": False,
        "fullfile_findings_resolved": len(findings), "metadata_findings_resolved": len(all_metadata_findings)}
    return cleaned, resolutions, evidence


def read_verified(row, scope, base_verifier):
    path = base_verifier["check_source_path"](row, scope)
    metadata, digest, blob, raw = scope["read_source"](path)
    require(raw is not None and (metadata.st_size, str(metadata.st_mtime_ns), digest, blob)
            == (row["size_bytes"], row["mtime_ns"], row["sha256"], row["git_blob_sha1"]),
            "mp4_source_checkpoint_content_changed")
    return path, metadata, raw


def verified_copy(row, pin, content, scope, modules, extra, parser, base_verifier):
    require(canonical(row) == canonical(expected_candidate(pin)), "mp4_candidate_not_exact_reviewed_pin")
    path, metadata, raw = read_verified(row, scope, base_verifier)
    identity = stat_identity(metadata)
    exported, resolutions, evidence = inspect_reviewed_bytes(row["repository_path"], raw, pin, content, scope, modules, extra, parser)
    checked_path, checked_metadata, after = read_verified(row, scope, base_verifier)
    require(after == raw and stat_identity(checked_metadata) == identity and stat_identity(checked_path.lstat()) == identity,
            "mp4_source_changed_after_diagnostic")
    selected = {**row, "scan_complete": True, "review_required": False, "exact_mp4_semantic_resolution_applied": True,
        "mp4_transfer_pins_sha256": TRANSFER_PINS_SHA256, "parser_sha256": PARSER_SHA256,
        "resolved_fullfile_findings": 2, "resolved_metadata_findings": 3, "unresolved_findings": 0,
        "source_export_bytes_identical": True, "metadata_sanitization_applied": False}
    return selected, exported, resolutions, evidence, identity


def verify_final_checkpoint(row, identity, scope, base_verifier):
    """Fresh source rehash at native verified-before-push checkpoint."""
    path, metadata, raw = read_verified(row, scope, base_verifier)
    require(stat_identity(metadata) == identity and stat_identity(path.lstat()) == identity,
            "mp4_source_identity_changed_before_push")
