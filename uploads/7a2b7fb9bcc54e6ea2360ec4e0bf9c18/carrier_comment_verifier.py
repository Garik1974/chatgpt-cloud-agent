"""Export one exact PHP comment substitution; never write source files.

Every frozen gate runs on the original and on the export. Full original
findings are retained. No rule or finding waiver is used for the export.
"""
import collections
import hashlib
import json
import re

SOURCE = (37882, 'd8e22b2866f9627de645801daba8f50d35d3ee9a545ba29e230f071e3226b8b2', '848b05414d3641b4a5cbe1a68011ea526a6eb626')
EXPORT = (37890, 'bf1c18f28ee9b2db9574d0364269d9caa1e56c6700d6dcf84b200d5b887d9eb1', 'f85eaf21d15a5741ac244ddef67603036dbe8cfe')
QUERY = re.compile(r'''(?i)[?&](password|passwd|pwd|api[_-]?key|access[_-]?token|secret|auth[_-]?token|token|key)=([^&\s<>"']{1,512})''')


def require(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_sha(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def multiset(findings):
    return collections.Counter(canonical(f) for f in findings)


def stat_identity(s):
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_mode, getattr(s, 'st_file_attributes', 0))


class SemanticReviewRequired(Exception):
    def __init__(self, code, findings=()):
        super().__init__(code)
        self.code = code
        self.safe_metadata = {'finding_count': len(findings), 'rules': sorted({
            f['rule'] for f in findings if isinstance(f.get('rule'), str)
            and re.fullmatch(r'[A-Za-z0-9_.-]{1,160}', f['rule'])})}


def read_verified(row, scope, base_verifier):
    path = base_verifier['check_source_path'](row, scope)
    metadata, digest, blob, raw = scope['read_source'](path)
    require(raw is not None and (metadata.st_size, str(metadata.st_mtime_ns), digest, blob)
            == (row['size_bytes'], row['mtime_ns'], row['sha256'], row['git_blob_sha1']),
            'carrier_source_checkpoint_changed')
    return path, metadata, raw


def inspect_export(row, raw, scope, modules, extra, policy):
    name = row['repository_path']
    require(name.endswith('/www/shop/lib/logistics/carriers.php') and
            (len(raw), sha(raw), git_sha(raw)) == SOURCE, 'carrier_exact_source_pin_mismatch')
    original, changes, findings, held, allowed = scope['inspect_copy'](name, raw, modules, {})
    supplemental = extra['scan_client_telemetry_extra'](name, original, modules['BASE'])
    complete = findings + supplemental
    require(original == raw and changes == [], 'carrier_original_sanitizer_contract_changed')
    if multiset(complete) != multiset(row['prior_findings']):
        raise SemanticReviewRequired('carrier_original_full_findings_changed', complete)
    require(held and allowed is False and len(complete) == 1 and complete[0]['rule'] == 'secret.v3.query_credential',
            'carrier_original_hold_contract_changed')
    v3 = modules['V3']
    text = v3['_decode'](raw)
    tokens, comments, errors = v3['_lex'](text)
    match = QUERY.match(text, 15516)
    require(not errors and match is not None and (match.start(2), match.end(2)) == (15523, 15525),
            'carrier_comment_anchor_changed')
    enclosing = [(start, start + len(c)) for start, c in comments
                 if start <= match.start() and match.end() <= start + len(c)]
    require(len(enclosing) == 1, 'carrier_value_not_wholly_in_comment')
    encoding = 'utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8'
    require(text.encode(encoding) == raw, 'carrier_encoding_roundtrip_failed')
    modified = text[:15523] + 'YOUR_TOKEN' + text[15525:]
    exported = modified.encode(encoding)
    require((len(exported), sha(exported), git_sha(exported)) == EXPORT, 'carrier_export_pin_mismatch')
    after_tokens, after_comments, after_errors = v3['_lex'](modified)
    require(not after_errors and [(t.kind, t.value) for t in tokens] == [(t.kind, t.value) for t in after_tokens],
            'carrier_executable_token_sequence_changed')
    cleaned, export_changes, export_findings, export_held, export_allowed = scope['inspect_copy'](name, exported, modules, {})
    export_extra = extra['scan_client_telemetry_extra'](name, cleaned, modules['BASE'])
    require(cleaned == exported and export_changes == [], 'carrier_export_sanitizer_changed_bytes')
    if export_held or any(f.get('severity') in ('block', 'review') for f in export_findings + export_extra):
        raise SemanticReviewRequired('carrier_export_unresolved_findings', export_findings + export_extra)
    common = {'repository_path': name, 'source_sha256': row['sha256'], 'source_git_blob_sha1': row['git_blob_sha1'],
              'export_sha256': EXPORT[1], 'export_git_blob_sha1': EXPORT[2], 'review_id': policy['review_id'],
              'reviewed_records_sha256': policy['record_input_sha256'], 'evidence_job_id': policy['evidence_job_id']}
    resolved = [{**common, 'finding': f, 'resolution': 'exact_export_comment_value_replaced_with_fixed_placeholder'} for f in complete]
    evidence = {**common, 'original_frozen_findings_retained': findings, 'supplemental_findings_retained': supplemental,
        'export_frozen_findings_retained': export_findings, 'export_supplemental_findings_retained': export_extra,
        'original_full_finding_multiset_matches': True, 'source_export_bytes_identical': False,
        'executable_token_sequence_identical': True, 'source_char_interval_replaced': [15523, 15525],
        'replacement': 'YOUR_TOKEN', 'only_comment_value_changed': True, 'all_other_bytes_preserved': True,
        'all_original_frozen_gates_repeated_on_source_and_export': True, 'scanner_allowances_supplied': False,
        'unresolved_export_findings': 0, 'source_file_modified': False}
    return exported, resolved, evidence


def verified_copy(row, pinned_row, scope, modules, extra, base_verifier, policy):
    require(canonical(row) == canonical(pinned_row), 'carrier_not_exact_reviewed_record')
    path, metadata, raw = read_verified(row, scope, base_verifier)
    identity = stat_identity(metadata)
    exported, resolutions, evidence = inspect_export(row, raw, scope, modules, extra, policy)
    checked_path, checked_metadata, after = read_verified(row, scope, base_verifier)
    require(after == raw and stat_identity(checked_metadata) == identity and stat_identity(checked_path.lstat()) == identity,
            'carrier_source_changed_after_analysis')
    selected = {**row, 'export_size': EXPORT[0], 'export_sha256': EXPORT[1], 'export_git_blob_sha1': EXPORT[2],
        'export_changed': True, 'scan_complete': True, 'review_required': False,
        'exact_comment_sanitization_applied': True, 'review_id': policy['review_id'],
        'reviewed_records_sha256': policy['record_input_sha256'], 'resolved_full_findings': len(resolutions),
        'unresolved_findings': 0, 'source_export_bytes_identical': False, 'source_sanitization_applied': False,
        'export_sanitization_applied': True, 'executable_token_sequence_identical': True}
    return selected, exported, resolutions, evidence, identity


def verify_final_checkpoint(row, identity, scope, base_verifier):
    path, metadata, raw = read_verified(row, scope, base_verifier)
    require(stat_identity(metadata) == identity and stat_identity(path.lstat()) == identity,
            'carrier_source_identity_changed_before_push')
