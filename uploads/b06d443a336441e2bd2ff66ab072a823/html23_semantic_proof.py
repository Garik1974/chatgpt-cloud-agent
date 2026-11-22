"""Pure, exact metadata proof for the registration HTML's five findings.

No source payload, filesystem, network or project execution is involved here.
The historical source23 result is explicitly memo2-only. The first22 equality
corpus is provenance for that separate scanner, not a claimed source23 baseline.
"""
from collections import Counter
import hashlib
import json

SOURCE_SHA = '77c455fe3df83c5a347def1d65b5c00e7b3380e13ad89327bcc7da295c3d7fb9'
SOURCE_SIZE = 353068
SOURCE_BLOB = '72c210c5fb852e0e8683cfb8039360a4e36f15c6'
MEMO_SHA = '001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0'
ORDERED_SHA = '16dc87c036aab8d0fc4d2ce2da432e235086a93096f0205b72db000555844272'
MULTISET_SHA = 'd10899943cb1ced6e33e7c7da26a2764101b2201a7bb633a48432f7a06a7b5d1'
DIAGNOSTIC_JOB = 'd47f8a6cee85486baf27c4929cae7611'
SUMMARY_SHA = '211447a123800d6b3a60daae140c678b6fb14167d765ce671b6a6c4a47bc6b37'
SOURCE_FIELDS = ('repository_path', 'source_path', 'size_bytes', 'mtime_ns', 'sha256', 'git_blob_sha1')
INPUT_PINS = {
    'html3_records.json': (3707, '3528b6b74cd2108065ef19c526b7fe4f7f9f3cde3b2a34cfc851c2a43d08c33d'),
    'memo2_equivalence_context.json': (44386, 'ef0ec732fd3f546abd30cfaa599ff7dcebb4dd918ca958144a68bc49997a1452'),
    'memo2_resume_evidence.json': (98297, 'bb12f6f7e8888e75637b0b93bae8de1790b22cd765ad031330f39398f8e45f50'),
}
PART_NAMES = ('summary.json', 'file_metadata_001.json', 'failures_001.json',
    'source23_full_findings_001.json', 'source23_exact_emissions_001.json',
    'source23_native_owner_events_001.json', 'source23_selected_native_regions_001.json',
    'source23_facts_001.json')


def require(value, code):
    if not value:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def multiset_digest(findings):
    counts = Counter(canonical(item).decode('utf-8') for item in findings)
    return sha(canonical(sorted(counts.items())))


def unpack(pack):
    require(set(pack) == {'name', 'size_bytes', 'sha256', 'content_utf8'}, 'html23_evidence_pack_fields')
    raw = pack['content_utf8'].encode('utf-8')
    require(len(raw) == pack['size_bytes'] and sha(raw) == pack['sha256'], 'html23_evidence_pack_pin')
    return json.loads(raw)


def analyze_evidence(evidence, source):
    require(evidence['schema'] == 'online-store-html23-semantic-evidence/v1'
            and evidence['diagnostic_job_id'] == DIAGNOSTIC_JOB
            and evidence['source_payloads_included'] is False, 'html23_evidence_identity')
    packs = {p['name']: p for p in evidence['artifact_packs']}
    require(len(packs) == len(evidence['artifact_packs']) and set(packs) == set(PART_NAMES),
            'html23_evidence_pack_set')
    require(packs['summary.json']['sha256'] == SUMMARY_SHA, 'html23_summary_pin')
    values = {name: unpack(pack) for name, pack in packs.items()}
    summary = values['summary.json']
    require(summary['job_id'] == DIAGNOSTIC_JOB and summary['stream_id'] == 'main'
            and summary['status'] == 'incomplete_still_held'
            and summary['sources_completed'] == 2 and summary['sources_failed'] == 1
            and summary['full_findings_preserved'] == summary['semantic_facts_emitted'] == 72
            and summary['frozen_original_v3_source_scans'] == 0, 'html23_diagnostic_summary_contract')
    published = {p['name']: p for p in summary['parts']}
    for name in PART_NAMES[1:]:
        require(name in published and published[name]['size_bytes'] == packs[name]['size_bytes']
                and published[name]['sha256'] == packs[name]['sha256'], 'html23_diagnostic_artifact_pin')
    metadata = values['file_metadata_001.json']
    require(len(metadata) == 2 and {m['memo2_candidate_index'] for m in metadata} == {22, 23},
            'html23_completed_sources')
    meta = next(m for m in metadata if m['memo2_candidate_index'] == 23)
    require(meta['status'] == 'completed_still_held' and meta['source_before_after_verified'] is True
            and meta['finding_count'] == meta['targeted_finding_count'] == 5
            and meta['ordered_finding_digest'] == ORDERED_SHA and meta['multiset_finding_digest'] == MULTISET_SHA
            and meta['memo2_scanner_sha256'] == MEMO_SHA
            and meta['historical_original_v3_completed_for_this_source'] is False
            and meta['frozen_original_v3_executed_this_job'] is False
            and meta['source23_original_v3_equivalence_claimed'] is False
            and meta['all_original_findings_preserved'] is True
            and meta['process']['exit_code'] == 0 and meta['process']['process_deadline_reached'] is False,
            'html23_completed_source_contract')
    for report_key, source_key in [('repository_path', 'repository_path'), ('source_sha256', 'sha256'),
        ('source_size_bytes', 'size_bytes'), ('source_mtime_ns', 'mtime_ns'), ('source_git_blob_sha1', 'git_blob_sha1')]:
        require(meta[report_key] == source[source_key], 'html23_source_six_pins')
    require((source['sha256'], source['size_bytes'], source['git_blob_sha1']) ==
            (SOURCE_SHA, SOURCE_SIZE, SOURCE_BLOB), 'html23_exact_source_only')
    trace = meta['memo2_trace_metadata']
    require(trace['scanner_sha256'] == MEMO_SHA and trace['scanner_passes'] == 1
            and trace['call_only_hook'] and trace['prior_hooks_preserved']
            and trace['source_values_returned'] is False and trace['individual_value_hashes_returned'] is False,
            'html23_exact_trace_contract')
    findings = values['source23_full_findings_001.json']
    facts = values['source23_facts_001.json']
    emissions = values['source23_exact_emissions_001.json']
    owners = values['source23_native_owner_events_001.json']
    regions = {r['region_id']: r for r in values['source23_selected_native_regions_001.json']}
    require(len(findings) == len(facts) == len(emissions) == len(owners) == 5
            and sha(canonical(findings)) == ORDERED_SHA and multiset_digest(findings) == MULTISET_SHA,
            'html23_full_finding_digests')
    require(all(f['path'] == source['repository_path'] and f['severity'] == 'review'
                and f['field_class'] == 'ambiguous' for f in findings), 'html23_finding_scope')
    decisions = []
    for index in range(5):
        fact, emission, owner = facts[index], emissions[index], owners[index]
        require(fact['finding_index'] == emission['finding_index'] == owner['finding_index'] == index
                and fact['char_offset'] == emission['char_offset'] == owner['char_offset']
                and fact['line'] == owner['line'] == findings[index]['line']
                and owner['anchor_owner_resolved'], 'html23_exact_finding_relation')
        require(fact['rule'] == findings[index]['rule'], 'html23_finding_rule_relation')
        if index < 3:
            require(fact['owner_kind'] == 'html_attribute' and fact['attribute_class'] == 'data_attribute'
                    and fact['attribute_sensitive_name_class'] is None
                    and fact['native_attribute_bounds_verified']
                    and fact['scanner_interval_crosses_native_owners'], 'html23_native_url_attribute')
            url = fact['literal_facts']['url_structure']
            require(url['reference_kind'] == 'root_relative' and url['scheme_class'] == 'none'
                    and url['authority_present'] is False and url['userinfo_present'] is False
                    and url['query_pair_count'] == 0 and url['credential_query_fields'] == [],
                    'html23_attribute_no_credential_material')
            region = regions[owner['anchor_region_id']]
            require(region['owner_kind'] == 'attribute' and region['attribute_class'] == 'data_attribute'
                    and region['value_present']
                    and region['quote_class'] == 'double'
                    and fact['char_offset'] == region['value_start_char'] - 1
                    and region['value_end_char'] - region['value_start_char'] == findings[index]['literal_length']
                    and fact['literal_facts']['chars'] == findings[index]['literal_length'],
                    'html23_exact_attribute_boundary')
            decisions.append({'finding_index': index, 'role': 'native_data_attribute_root_relative_url_without_query',
                'reason_ru': 'Точный литерал принадлежит data-атрибуту HTML и задаёт относительный адрес от корня без authority, userinfo или query. Интервал scanner пересёк native HTML owners; JS-присваивания credential в этой позиции нет.'})
        elif index == 3:
            role = fact['direct_argument_role']
            require(fact['owner_kind'] == 'html_script_token' and fact['native_token_index'] == 382
                    and fact['anchor']['kind'] == 'string' and fact['anchor']['literal_facts']['chars'] == 16
                    and fact['anchor']['literal_facts']['identifier_key_grammar']
                    and role['fixed_api_role'] == 'dom_attribute_get' and role['callee_token_index'] == 380
                    and role['argument_index'] == 0 and role['argument_token_count'] == 1
                    and role['argument_is_this_token_only'], 'html23_exact_dom_attribute_name')
            decisions.append({'finding_index': index, 'role': 'get_attribute_name_argument',
                'reason_ru': 'Точный строковый литерал — единственный первый аргумент getAttribute в native script body. Это имя читаемого атрибута; значение атрибута в исходный литерал не подставлено.'})
        else:
            require(findings[index]['rule'] == 'secret.v3.unquoted_assignment'
                    and findings[index]['literal_length'] == 20 and emission['candidate_ancestry'] == []
                    and fact['owner_kind'] == 'html_script_token' and fact['native_token_index'] == 756
                    and owner['same_native_region_anchor_and_origin'] is True,
                    'html23_unquoted_native_code_anchor')
            tokens = {t['token_index']: t for t in fact['anchor_context']['tokens']}
            span = [tokens[i] for i in range(756, 764)]
            require([t['kind'] for t in span] == ['identifier', 'symbol', 'identifier', 'identifier',
                                                 'symbol', 'identifier', 'symbol', 'symbol']
                    and span[1]['symbol'] == ';' and span[2]['keyword'] == 'return'
                    and span[4]['symbol'] == '(' and span[6]['symbol'] == ')' and span[7]['symbol'] == ';'
                    and span[5]['fixed_public_role'] == 'request_body'
                    and span[0]['char_end'] - span[0]['char_start'] == 1,
                    'html23_complete_unquoted_code_grammar')
            require(span[0]['char_start'] + fact['native_region_start'] == fact['char_offset']
                    and span[-1]['char_end'] - span[0]['char_start'] == 20
                    and all(0 <= b['char_start'] - a['char_end'] <= 1 for a, b in zip(span, span[1:])),
                    'html23_complete_unquoted_code_extent')
            decisions.append({'finding_index': index, 'role': 'regex_capture_of_native_javascript_statements',
                'reason_ru': 'Все 20 символов, принятых regex за unquoted value, покрыты native JS-токенами: односимвольная ссылка на переменную, точка с запятой, return и вызов функции с body. Строковых, числовых или regex-литералов внутри этого span нет; это захват кода через границу statement.'})
    return {'schema': 'online-store-exact-html23-semantic-proof/v1', 'source_sha256': SOURCE_SHA,
        'source_size_bytes': SOURCE_SIZE, 'source_git_blob_sha1': SOURCE_BLOB,
        'full_findings': findings, 'finding_decisions': decisions, 'covered_finding_count': 5,
        'semantic_diagnostic_job_id': DIAGNOSTIC_JOB, 'semantic_summary_sha256': SUMMARY_SHA,
        'memo2_scanner_sha256': MEMO_SHA, 'expected_ordered_sha256': ORDERED_SHA,
        'expected_multiset_sha256': MULTISET_SHA, 'source23_original_v3_completed': False,
        'source23_original_v3_equivalence_claimed': False, 'source_values_output': False,
        'requires_fresh_exact_memo2_and_unchanged_other_gates': True, 'global_waivers': 0}


def validate_runtime_provenance(values, rows, previous_validator, html3_validator):
    require(len(rows) == 1 and rows[0]['sha256'] == SOURCE_SHA, 'html23_single_exact_transfer_source')
    prior = {}
    for name, (size, digest) in INPUT_PINS.items():
        raw = values[name]
        require(len(raw) == size and sha(raw) == digest, 'html23_prior_input_pin')
        prior[name] = json.loads(raw)
    source = prior['html3_records.json'][2]
    require(source['memo2_candidate_index'] == 23
            and all(rows[0][field] == source[field] for field in SOURCE_FIELDS), 'html23_prior_source_admission')
    validated = html3_validator['validate'](prior['memo2_equivalence_context.json'],
        prior['memo2_resume_evidence.json'], previous_validator, prior['html3_records.json'])
    require(validated['all22_exact_evidence_validated'] is True
            and validated['source23_original_v3_equivalence_claimed'] is False, 'html23_memo2_corpus_provenance')
    proof = analyze_evidence(json.loads(values['html23_semantic_evidence.json']), source)
    require(rows[0]['prior_findings'] == proof['full_findings']
            and rows[0]['semantic_decision']['finding_decisions'] == proof['finding_decisions'],
            'html23_runtime_semantic_decision_pin')
    return {'source_sha256': SOURCE_SHA, 'covered_finding_count': 5,
        'memo2_scanner_sha256': MEMO_SHA, 'semantic_diagnostic_job_id': DIAGNOSTIC_JOB,
        'all22_exact_evidence_validated': True, 'source23_original_v3_completed': False,
        'source23_original_v3_equivalence_claimed': False, 'fresh_original_v3_executed': False,
        'other_source_files_opened_or_scanned': 0, 'source_values_output': False}
