"""Pure validation of immutable scanner evidence and full metadata digests.

No I/O, source reads, network, execution, filtering, or transfer authorization.
"""
import hashlib
import json
import re

BASELINE_JOB = '4c0d37a8668f4992a227170ddf6678ac'
MEMO2_JOB = '16ef88cb72b943ea953f0309d5a130fc'
OLD_SUMMARY_SHA = '8a78d0a7c64be09826f0feded37fdc050101924a5a5bf0f67417202561cf4a74'
RECENT_RESULT_SHA = '7168b0b86ff3087dfbe0637fb2ac57629e4018ce7ed834788d56412e93821d80'


def require(value, code):
    if not value:
        raise ValueError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def validate(evidence, sources, code_pins, fixed_data_pins):
    require(evidence.get('schema') == 'online-store-memo2-resume-evidence/v1'
            and evidence.get('baseline_job_id') == BASELINE_JOB and evidence.get('memo2_job_id') == MEMO2_JOB
            and evidence.get('target_export_approved') is False
            and evidence.get('source_payloads_included') is False, 'resume_evidence_identity_invalid')
    records = evidence.get('records')
    expected = {'old_summary', 'recent_result', 'recent_completed', 'recent_summary'}
    expected |= {'recent_%02d' % i for i in range(1, 18)} | {'baseline_%02d' % i for i in range(17, 23)}
    require(isinstance(records, dict) and set(records) == expected and len(sources) == 23,
            'resume_evidence_set_invalid')
    parsed = {}
    for name, record in records.items():
        require(isinstance(record, dict) and set(record) == {'repository_path', 'size_bytes', 'sha256', 'content_utf8'},
                'resume_evidence_record_fields_invalid')
        raw = record['content_utf8'].encode('utf-8')
        require(len(raw) == record['size_bytes'] and 0 < len(raw) < 256 * 1024
                and digest(raw) == record['sha256'], 'resume_evidence_record_pin_invalid')
        parsed[name] = json.loads(raw)
    require(records['old_summary']['sha256'] == OLD_SUMMARY_SHA
            and records['recent_result']['sha256'] == RECENT_RESULT_SHA, 'resume_terminal_evidence_pin_invalid')
    old, recent = parsed['old_summary'], parsed['recent_summary']
    result, completed = parsed['recent_result'], parsed['recent_completed']
    require(old.get('job_id') == BASELINE_JOB and old.get('comparisons_completed') == 22
            and old.get('all22_ordered_and_multiset_equal') is True
            and old.get('target_export_approved') is False, 'old_baseline_summary_invalid')
    require(result.get('job_id') == completed.get('job_id') == recent.get('job_id') == MEMO2_JOB
            and result.get('status') == completed.get('status') == 'completed'
            and result.get('report', {}).get('exit_code') == 0 and not result.get('output_warnings')
            and recent.get('comparisons_completed') == 16 and recent.get('stopped_at_candidate_index') == 17
            and recent.get('candidate23_started') is False and recent.get('target_export_approved') is False,
            'recent_memo2_terminal_evidence_invalid')
    # The first 16 completed comparisons used these exact scanner/gate bytes.
    previous_inputs = {r['name']: (r['size'], r['sha256']) for r in result['input_files']}
    for name, pin in {**code_pins, **fixed_data_pins}.items():
        require(previous_inputs.get(name) == tuple(pin), 'previous_memo2_code_or_data_pin_changed')
    published = {r['path']: (r['size'], r['sha256']) for r in result['output_files']}
    for name in ['recent_summary', *('recent_%02d' % i for i in range(1, 18))]:
        record = records[name]
        require(published.get(record['repository_path']) == (record['size_bytes'], record['sha256']),
                'recent_result_artifact_pin_mismatch')
    old_parts = {'artifacts/' + BASELINE_JOB + '/' + r['path']: (r['size_bytes'], r['sha256']) for r in old['parts']}
    baselines = {}
    for index in range(1, 23):
        name = 'recent_%02d' % index if index <= 16 else 'baseline_%02d' % index
        record, value, source = records[name], parsed[name], sources[index - 1]
        if index > 16:
            require(old_parts.get(record['repository_path']) == (record['size_bytes'], record['sha256']),
                    'old_baseline_artifact_pin_mismatch')
        for old_field, source_field in (('repository_path', 'repository_path'), ('source_sha256', 'sha256'),
                ('source_git_blob_sha1', 'git_blob_sha1'), ('source_size_bytes', 'size_bytes'), ('source_mtime_ns', 'mtime_ns')):
            require(value.get(old_field) == source[source_field], 'baseline_source_identity_changed')
        require(value.get('candidate_index') == index and value.get('complete') is True
                and value.get('all_compared_fields_equal') is True
                and value.get('all_frozen_other_gates_repeated') is True
                and value.get('source_hash_before_verified') is value.get('source_hash_after_verified') is True
                and value.get('source_stability_verified') is True
                and value.get('transfer_approved') is False, 'baseline_comparison_completion_invalid')
        comparison = value.get('comparison', {})
        require(comparison.get('full_ordered_finding_lists_equal') is True
                and comparison.get('full_finding_multisets_equal') is True
                and comparison.get('all_original_finding_fields_compared') is True
                and comparison.get('baseline_metadata_list_sha256') == comparison.get('candidate_metadata_list_sha256')
                and comparison.get('baseline_finding_count') == comparison.get('candidate_finding_count'),
                'baseline_full_comparison_invalid')
        for field in ('full_pipeline_ordered_metadata_sha256', 'full_pipeline_multiset_metadata_sha256'):
            require(isinstance(value.get(field), str) and re.fullmatch('[a-f0-9]{64}', value[field]),
                    'baseline_pipeline_digest_invalid')
        require(re.fullmatch('[a-f0-9]{64}', comparison['baseline_metadata_list_sha256'])
                and type(value.get('full_pipeline_finding_count')) is int
                and value['full_pipeline_finding_count'] >= comparison['baseline_finding_count'],
                'baseline_count_or_v3_digest_invalid')
        processes = value.get('processes')
        require(isinstance(processes, list) and len(processes) == 2
                and [r.get('mode') for r in processes] == ['baseline', 'memo']
                and all(r.get('exit_code') == 0 and r.get('process_deadline_reached') is False for r in processes),
                'baseline_process_completion_invalid')
        if index > 16:
            baselines[index] = {'record': value, 'evidence': {k: record[k] for k in ('repository_path', 'size_bytes', 'sha256')}}
    timed_out = parsed['recent_17']
    require(timed_out.get('complete') is False and timed_out.get('candidate_index') == 17
            and timed_out.get('source_sha256') == sources[16]['sha256']
            and len(timed_out.get('processes', [])) == 1
            and timed_out['processes'][0].get('mode') == 'baseline'
            and timed_out['processes'][0].get('process_deadline_reached') is True,
            'resume_point_does_not_match_observed_timeout')
    return {'baselines': baselines, 'first16_completed_job_id': MEMO2_JOB, 'baseline_job_id': BASELINE_JOB,
            'first16_reused_comparisons': 16, 'baseline_comparisons_to_reuse': 6}


def compare_completed_worker(report, cached):
    old = cached['record']
    v3_ordered = digest(canonical(report['v3_findings']))
    require(v3_ordered == old['comparison']['baseline_metadata_list_sha256']
            and len(report['v3_findings']) == old['comparison']['baseline_finding_count'],
            'memo2_v3_ordered_findings_differ_from_completed_baseline')
    for field, prior_field in (
        ('full_finding_count', 'full_pipeline_finding_count'),
        ('full_ordered_finding_metadata_sha256', 'full_pipeline_ordered_metadata_sha256'),
        ('full_finding_multiset_metadata_sha256', 'full_pipeline_multiset_metadata_sha256'),
    ):
        require(report[field] == old[prior_field], 'memo2_full_pipeline_differs_from_completed_baseline')
    return {'baseline_reused_from_job_id': BASELINE_JOB, 'baseline_reexecuted_on_source': False,
            'baseline_evidence': cached['evidence'], 'all_original_finding_fields_compared_by_full_digest': True,
            'full_ordered_v3_finding_metadata_equal': True, 'full_ordered_pipeline_metadata_equal': True,
            'full_pipeline_multiset_metadata_equal': True, 'baseline_finding_count': old['full_pipeline_finding_count'],
            'memo2_finding_count': report['full_finding_count'], 'transfer_approved': False}
