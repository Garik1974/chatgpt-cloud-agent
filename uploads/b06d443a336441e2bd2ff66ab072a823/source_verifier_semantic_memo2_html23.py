"""One registration HTML: separate memo2 scanner plus unchanged other gates.

No frozen file is modified. Original V3 is not executed or claimed complete for
this source. The reviewed memo2 result must match every complete finding field
and duplicate; source/export bytes and all other frozen gates are unchanged.
"""
import collections
import hashlib
import json
import re

SOURCE_SHA = '77c455fe3df83c5a347def1d65b5c00e7b3380e13ad89327bcc7da295c3d7fb9'
SOURCE_SIZE = 353068
SOURCE_BLOB = '72c210c5fb852e0e8683cfb8039360a4e36f15c6'
MEMO_SHA = '001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0'
ORDERED_SHA = '16dc87c036aab8d0fc4d2ce2da432e235086a93096f0205b72db000555844272'
MEMO_VERSION = 'stage1-secret-gate/3-candidates-memo2'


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


def validate_pipeline(raw, cleaned, changes, actual, expected, held, allowed):
    require(cleaned == raw and changes == [], 'semantic_sanitizer_changed_reviewed_bytes')
    if multiset(actual) != multiset(expected):
        raise SemanticReviewRequired('semantic_complete_finding_multiset_changed', actual)
    if allowed is not False or not held:
        raise SemanticReviewRequired('semantic_scoped_gate_contract_changed', actual)


def inspect_reviewed_bytes(row, raw, scope, modules, extra, policy, provenance):
    name = row["repository_path"]
    require((row['sha256'], row['size_bytes'], row['git_blob_sha1']) ==
            (SOURCE_SHA, SOURCE_SIZE, SOURCE_BLOB), 'html23_only_exact_content_supported')
    require(provenance['source_sha256'] == SOURCE_SHA and provenance['covered_finding_count'] == 5
            and provenance['all22_exact_evidence_validated'] is True
            and provenance['source23_original_v3_completed'] is False
            and provenance['source23_original_v3_equivalence_claimed'] is False
            and provenance['memo2_scanner_sha256'] == MEMO_SHA,
            'html23_validated_semantic_provenance_required')
    require(modules['V3']['VERSION'] == MEMO_VERSION, 'html23_separate_memo2_module_required')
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
    validate_pipeline(raw, cleaned, changes, actual, expected,
                      held or any(f.get('severity') in {'block', 'review'} for f in supplemental), allowed)
    require(len(actual) == 5 and sha(canonical(actual)) == ORDERED_SHA
            and all(f['rule'].startswith('secret.v3.') for f in actual)
            and supplemental == [], 'html23_exact_fresh_pipeline_digest')
    require((len(cleaned), sha(cleaned), git_sha(cleaned))
            == (row["size_bytes"], row["sha256"], row["git_blob_sha1"]),
            "semantic_export_content_pin_mismatch")
    common = {"repository_path": name, "source_sha256": row["sha256"],
              "source_git_blob_sha1": row["git_blob_sha1"], "review_id": policy["review_id"],
              "reviewed_records_sha256": policy["record_input_sha256"],
              "semantic_evidence_job_id": policy["evidence_job_id"]}
    resolutions = [{**common, "finding": finding,
                    "resolution": "exact_html23_memo2_full_finding_semantic_decision"}
                   for finding in actual]
    evidence = {**common, 'fresh_full_pipeline_findings_retained': findings,
                'supplemental_findings_retained': supplemental,
                'full_finding_multiset_matches_review': True,
                'full_ordered_finding_digest_matches_review': True,
                'source_export_bytes_identical': True,
                'separately_named_memo2_scanner_executed': True,
                'memo2_scanner_sha256': MEMO_SHA, 'memo2_scanner_version': MEMO_VERSION,
                'fresh_original_v3_executed': False,
                'historical_original_v3_completed_for_this_source': False,
                'source23_original_v3_equivalence_claimed': False,
                'other_frozen_gates_repeated_unchanged': True,
                'validated_prior_evidence': provenance,
                'scanner_allowances_supplied': False,
                'resolved_finding_count': len(actual), 'unresolved_finding_count': 0}
    return cleaned, resolutions, evidence


def read_verified(row, scope, base_verifier):
    path = base_verifier["check_source_path"](row, scope)
    metadata, digest, blob, raw = scope["read_source"](path)
    require(raw is not None and (metadata.st_size, str(metadata.st_mtime_ns), digest, blob)
            == (row["size_bytes"], row["mtime_ns"], row["sha256"], row["git_blob_sha1"]),
            "semantic_source_checkpoint_content_changed")
    return path, metadata, raw


def verified_copy(row, pinned_row, scope, modules, extra, base_verifier, policy, provenance):
    require(canonical(row) == canonical(pinned_row), "semantic_candidate_not_exact_reviewed_record")
    path, metadata, raw = read_verified(row, scope, base_verifier)
    identity = stat_identity(metadata)
    exported, resolutions, evidence = inspect_reviewed_bytes(row, raw, scope, modules, extra, policy, provenance)
    checked_path, checked_metadata, after = read_verified(row, scope, base_verifier)
    require(after == raw and stat_identity(checked_metadata) == identity
            and stat_identity(checked_path.lstat()) == identity, "semantic_source_changed_after_analysis")
    selected = {**row, "export_size": row["size_bytes"], "export_sha256": row["sha256"],
        "export_git_blob_sha1": row["git_blob_sha1"], "export_changed": False,
        "scan_complete": True, "review_required": False,
        "exact_semantic_resolution_applied": True, "review_id": policy["review_id"],
        "reviewed_records_sha256": policy["record_input_sha256"],
        "resolved_full_findings": len(resolutions), "unresolved_findings": 0,
        "source_export_bytes_identical": True, "source_sanitization_applied": False,
        "separately_named_memo2_scanner_sha256": MEMO_SHA,
        "fresh_original_v3_executed": False, "historical_original_v3_completed_for_this_source": False,
        "source23_original_v3_equivalence_claimed": False, "other_frozen_gates_repeated_unchanged": True}
    return selected, exported, resolutions, evidence, identity


def verify_final_checkpoint(row, identity, scope, base_verifier):
    path, metadata, raw = read_verified(row, scope, base_verifier)
    require(stat_identity(metadata) == identity and stat_identity(path.lstat()) == identity,
            "semantic_source_identity_changed_before_push")


def self_test():
    # Metadata-only tests of the actual comparison guard; never source code.
    sample = [{'path': 'synthetic.html', 'rule': 'secret.v3.literal_assignment',
               'line': 1, 'severity': 'review', 'count': 1, 'literal_length': 4}]
    validate_pipeline(b'synthetic', b'synthetic', [], sample, sample, True, False)
    cases = 1
    variants = [([], sample, True, False, b'synthetic', []),
                (sample + sample, sample, True, False, b'synthetic', []),
                ([dict(sample[0], line=2)], sample, True, False, b'synthetic', []),
                ([dict(sample[0], severity='info')], sample, True, False, b'synthetic', []),
                ([dict(sample[0], added_field=True)], sample, True, False, b'synthetic', []),
                (sample, sample, False, False, b'synthetic', []),
                (sample, sample, True, True, b'synthetic', []),
                (sample, sample, True, False, b'changed', []),
                (sample, sample, True, False, b'synthetic', [{'changed': True}])]
    for actual, expected, held, allowed, cleaned, changes in variants:
        try:
            validate_pipeline(b'synthetic', cleaned, changes, actual, expected, held, allowed)
        except (ValueError, SemanticReviewRequired):
            cases += 1
        else:
            raise ValueError('html23_gate_negative_self_test_failed')
    return {'all_passed': True, 'case_count': cases, 'synthetic_metadata_only': True,
            'source_files_read': 0, 'source_scans': 0}
