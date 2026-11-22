"""Pure validation of completed memo2 provenance for three exact HTML files."""
from collections import Counter
import hashlib
import json

RESUME_JOB = '69f70fe2e4044c2a913f8c355ada0f6e'
SUMMARY_SHA = 'ec7349314f2001e563e14d5cd360e7606a01ec1361c1355114ef5e6aaa13a859'
MEMO_SHA = '001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0'
SOURCE_FIELDS = ('repository_path', 'source_path', 'size_bytes', 'mtime_ns', 'sha256', 'git_blob_sha1')
COMPARISON_FIELDS = (('repository_path', 'repository_path'), ('source_sha256', 'sha256'),
    ('source_size_bytes', 'size_bytes'), ('source_mtime_ns', 'mtime_ns'), ('source_git_blob_sha1', 'git_blob_sha1'))


def require(value, code):
    if not value:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def unpack(record):
    require(set(record) == {'repository_path', 'size_bytes', 'sha256', 'content_utf8'}, 'html3_evidence_fields')
    raw = record['content_utf8'].encode('utf-8')
    require(len(raw) == record['size_bytes'] and sha(raw) == record['sha256'], 'html3_evidence_pin')
    return json.loads(raw)


def validate(context, old_evidence, old_validator, rows):
    require(context['schema'] == 'online-store-memo2-html3-evidence/v1'
            and context['resume_job_id'] == RESUME_JOB and context['source_payloads_included'] is False
            and context['transfer_approved'] is False, 'html3_evidence_identity')
    sources = context['authorized_source_metadata_23']
    require(len(sources) == 23 and sha(canonical(sources)) ==
            '0da5d2f90115ff619acf8f0cace38f80d27c44878a7c42eb58bf1f669b7399d6', 'html3_prior_source_set')
    code_pins, data_pins = context['prior_code_pins'], context['prior_data_pins']
    require(set(code_pins) == {'sanitize_export.py', 'sanitize_media_extended.py', 'scoped_scan_driver.py',
        'additional_telemetry_gate.py', 'scan_secrets_v3.py', 'scan_secrets_v3_memo2.py',
        'v3_memo2_equivalence.py', 'v3_equivalence_worker_memo2.py'}
        and set(data_pins) == {'uncovered_code_candidates.json', 'external_authorized_382_paths.json',
                             'v3_equivalence_prior_evidence.json'}, 'html3_prior_input_pin_set')
    require(code_pins['scan_secrets_v3_memo2.py'] == [36206, MEMO_SHA], 'html3_prior_memo2_pin')
    validated = old_validator['validate'](old_evidence, sources, code_pins, data_pins)
    summary_pack = context['completed_resume_summary']
    require(summary_pack['sha256'] == SUMMARY_SHA, 'html3_completed_summary_pin')
    summary = unpack(summary_pack)
    require(summary['job_id'] == RESUME_JOB and summary['stream_id'] == 'main'
            and summary['status'] == 'resume_equivalence_and_optimized23_complete_still_held'
            and summary['all22_ordered_and_multiset_equal'] is True
            and summary['comparisons_completed'] == 6 and summary['first16_reused_comparisons'] == 16
            and summary['candidate23_optimized_completed'] is True
            and summary['original_v3_source_scans_executed'] == 0
            and summary['target_export_approved'] is False, 'html3_completed_summary_contract')
    published = {'artifacts/' + RESUME_JOB + '/' + p['path']: p for p in summary['parts']}
    packs = context['completed_resume_sources']
    require(set(packs) == {str(i) for i in range(17, 24)}, 'html3_completed_source_evidence_set')
    current = {}
    for index in range(17, 24):
        pack = packs[str(index)]
        pin = published.get(pack['repository_path'])
        require(pin is not None and pin['size_bytes'] == pack['size_bytes'] and pin['sha256'] == pack['sha256'],
                'html3_completed_source_artifact_pin')
        value = unpack(pack)
        source = sources[index - 1]
        require(value['candidate_index'] == index and value['complete'] is True
                and value['source_stability_verified'] is True
                and value['source_hash_before_verified'] is value['source_hash_after_verified'] is True
                and value['all_frozen_other_gates_repeated'] is True and value['transfer_approved'] is False
                and all(value[k] == source[f] for k, f in COMPARISON_FIELDS), 'html3_completed_source_identity')
        if index < 23:
            baseline = validated['baselines'][index]['record']
            comparison = value['comparison']
            require(value['all_compared_fields_equal'] and value['original_v3_reexecuted_on_source'] is False
                    and comparison['full_ordered_v3_finding_metadata_equal'] is True
                    and comparison['full_ordered_pipeline_metadata_equal'] is True
                    and comparison['full_pipeline_multiset_metadata_equal'] is True,
                    'html3_completed_full_equivalence')
            for field in ('full_pipeline_finding_count', 'full_pipeline_ordered_metadata_sha256',
                          'full_pipeline_multiset_metadata_sha256'):
                require(value[field] == baseline[field], 'html3_completed_baseline_digest')
        else:
            diagnostic = value['optimized_diagnostic']
            require(value['frozen_v3_completed'] is False and value['comparison_on_source23_claimed'] is False
                    and value['separately_named_optimized_v3_completed'] is True
                    and diagnostic['scanner_sha256'] == MEMO_SHA and diagnostic['other_finding_count'] == 0
                    and diagnostic['in_memory_sanitizer_changed_bytes'] is False
                    and diagnostic['sanitation_change_count'] == 0, 'html3_source23_provenance')
            finds = diagnostic['v3_findings']
            multiset = Counter(canonical(item).decode('utf-8') for item in finds)
            require(len(finds) == diagnostic['full_finding_count'] == 5
                    and sha(canonical(finds)) == diagnostic['full_ordered_finding_metadata_sha256']
                    and sha(canonical(sorted(multiset.items()))) == diagnostic['full_finding_multiset_metadata_sha256'],
                    'html3_source23_metadata_digest')
        current[index] = value
    require(len(rows) == 3 and [r['memo2_candidate_index'] for r in rows] == [17, 22, 23], 'html3_selected_sources')
    for row in rows:
        index = row['memo2_candidate_index']
        require(all(row[k] == sources[index - 1][k] for k in SOURCE_FIELDS)
                and row['historical_original_v3_completed'] is (index < 23)
                and row['memo2_scanner_sha256'] == MEMO_SHA
                and row['equivalence_job_id'] == row['evidence_job_id'] == RESUME_JOB,
                'html3_selected_source_provenance')
        value = current[index]
        if index < 23:
            baseline = validated['baselines'][index]['record']
            require(baseline['full_pipeline_finding_count'] == baseline['comparison']['baseline_finding_count']
                    and baseline['full_pipeline_ordered_metadata_sha256'] ==
                    baseline['comparison']['baseline_metadata_list_sha256'], 'html3_v3_equals_full_pipeline')
            expected = (value['full_pipeline_finding_count'], value['full_pipeline_ordered_metadata_sha256'],
                        value['full_pipeline_multiset_metadata_sha256'])
        else:
            d = value['optimized_diagnostic']
            expected = (d['full_finding_count'], d['full_ordered_finding_metadata_sha256'],
                        d['full_finding_multiset_metadata_sha256'])
        require((row['expected_finding_count'], row['expected_ordered_digest'],
                 row['expected_multiset_digest']) == expected, 'html3_selected_expected_digests')
    return {'first16_reused': 16, 'remaining6_equivalence_reused': 6,
            'all22_exact_evidence_validated': True, 'source23_original_v3_equivalence_claimed': False,
            'source_files_reopened_by_evidence_validation': 0, 'transfer_approved': False}
