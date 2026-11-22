"""Bounded child: one exact memo2 trace per content, eight read-only source aliases."""
from collections import Counter
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import time

MEMO_SHA = '001528cfb7791ae9a6d125de726f576324709a0473a7ed7fc52cb64678f655e0'
TRACE_SHA = 'ce5f0ccde7d19df35ca9d5dfa2b0ad2fd188a39f0a746d6587ee6965f7d770b5'
AUTH_SHA = '4aad89ef11db870db97d0e20e9479dfc37cb96f619a98dc930d888cc9ad1710e'
SUMMARY_SHA = '011c96b0fa27f96cd3968bc1038b2a271f482edc6d3389b0ccf634fe01d3171b'
SOURCE_FIELDS = ('repository_path', 'source_path', 'size_bytes', 'mtime_ns', 'sha256', 'git_blob_sha1')
ROOTS = {
    'КОД ВС интернет магазин/': r'C:\Users\igor_\Desktop\КОД ВС интернет магазин',
    'интернет-магазин/': r'C:\Users\igor_\Desktop\интернет-магазин',
    'external_assets/ЛК ВикСейл — для Виктора (GPT)/': r'C:\Users\igor_\Desktop\ЛК ВикСейл — для Виктора (GPT)',
}
CONTENTS = {
    38: ('vs-biz.min.js', '3c79fcb70d38ab7367d0ade55546b87afa5f16638515ebb65ea830eb69674e5f', 174858, 2, 62),
    39: ('vs-catpick.min.js', '2b04db0322e9b58813f1e9198241e435c0b04dd051a1ad1f0e679b93090cd7c4', 31113, 3, 1),
    47: ('vs-suggest.min.js', '3915bfc555558b530cdc4e1f63fcc82642e809a9a62393cc9a36d3626db7bac4', 63798, 3, 2),
}
MAX_INPUT = 2 * 1024 * 1024
MAX_SOURCE = 1024 * 1024
MAX_RESULT = 12 * 1024 * 1024


def require(value, code):
    if not value:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def digests(findings):
    counts = Counter(canonical(f).decode('utf-8') for f in findings)
    return {'count': len(findings), 'ordered_sha256': sha(canonical(findings)),
            'multiset_sha256': sha(canonical(sorted(counts.items())))}


def identity(meta):
    return (meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_mode,
            getattr(meta, 'st_file_attributes', 0))


def guarded_read(path, limit):
    for current in (path, *path.parents):
        meta = current.lstat()
        require(not stat.S_ISLNK(meta.st_mode) and not getattr(meta, 'st_file_attributes', 0) & 0x400,
                'js8_reparse_path')
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 < before.st_size < limit, 'js8_file_bound')
    with path.open('rb') as handle:
        require(identity(os.fstat(handle.fileno())) == identity(before), 'js8_opened_file_identity')
        raw = handle.read(limit + 1)
        require(identity(os.fstat(handle.fileno())) == identity(before), 'js8_read_file_identity')
    for current in (path, *path.parents):
        meta = current.lstat()
        require(not stat.S_ISLNK(meta.st_mode) and not getattr(meta, 'st_file_attributes', 0) & 0x400,
                'js8_reparse_path_after')
    require(identity(path.lstat()) == identity(before) and len(raw) == before.st_size, 'js8_path_identity')
    return before, raw


def validate_scope(rows, authorization, summary, original_findings, metadata, record_sha):
    require(len(rows) == 3 and sha(canonical(rows)) == record_sha, 'js8_exact_record_set')
    require([r['original_candidate_index'] for r in rows] == [38, 39, 47], 'js8_exact_candidate_indexes')
    require(summary['job_id'] == '5a49abad783b421f92c7d4d20f25d2ed' and summary['status'] == 'completed'
            and summary['failed_sources'] == 0 and summary['verified_and_diagnosed'] == 47,
            'js8_prior_diagnostic_completion')
    require(summary['module_sha256']['scan_secrets_v3.py'] ==
            'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab', 'js8_original_v3_pin')
    require(isinstance(authorization, list) and len(authorization) == 382, 'js8_authorization_count')
    exact = {r['repository_path']: r for r in authorization}
    require(len(exact) == 382, 'js8_authorization_unique')
    paths, kinds = set(), Counter()
    for row in rows:
        index = row['original_candidate_index']
        basename, content_sha, size, aliases_count, finding_count = CONTENTS[index]
        require(row['sha256'] == content_sha and row['size_bytes'] == size and
                row['repository_path'].endswith('/' + basename), 'js8_content_scope')
        require(row['evidence_job_id'] == summary['job_id'] and row['transfer_allowed'] is False
                and row['all_original_holds_retained'] is True, 'js8_hold_contract')
        full = [dict(x) for x in original_findings if x['candidate_index'] == index]
        require([x['finding_index'] for x in full] == list(range(finding_count)), 'js8_original_finding_indexes')
        for item in full:
            item.pop('candidate_index')
            item.pop('finding_index')
        require(full == row['prior_findings'] and digests(full) == row['expected_findings'],
                'js8_complete_original_findings')
        require(all(f['path'] == row['repository_path'] and f['rule'].startswith('secret.v3.') for f in full),
                'js8_original_findings_scope_or_other_gate')
        meta = metadata[index]
        require(meta['candidate_index'] == index and meta['all_gates_repeated'] is True
                and meta['finding_set_matches_prior'] is True and meta['held_after_diagnostic'] is True
                and meta['in_memory_sanitizer_changed_bytes'] is False
                and meta['finding_count'] == finding_count and meta['source_sha256'] == content_sha
                and meta['inspected_sha256'] == content_sha and meta['size_bytes'] == size
                and meta['inspected_size_bytes'] == size and meta['repository_path'] == row['repository_path']
                and meta['source_git_blob_sha1'] == row['git_blob_sha1'] and meta['mtime_ns'] == row['mtime_ns'],
                'js8_original_metadata_exact_source')
        aliases = row['aliases']
        require(len(aliases) == aliases_count and sum(a['repository_path'] == row['repository_path'] for a in aliases) == 1,
                'js8_alias_count_or_representative')
        for alias in aliases:
            name = alias['repository_path']
            require(name.casefold() not in paths and name.endswith('/' + basename), 'js8_alias_unique_or_name')
            paths.add(name.casefold())
            prefixes = [p for p in ROOTS if name.startswith(p)]
            require(len(prefixes) == 1, 'js8_alias_root')
            prefix = prefixes[0]
            relative = name[len(prefix):]
            parts = PurePosixPath(relative)
            require(not parts.is_absolute() and str(parts) == relative and ':' not in relative and '\\' not in relative
                    and all(p not in ('', '.', '..') and p.casefold() != '.git' for p in parts.parts), 'js8_alias_relative')
            require(alias['source_path'] == ntpath.join(ROOTS[prefix], *parts.parts), 'js8_alias_mapping')
            require(alias['sha256'] == content_sha and alias['size_bytes'] == size
                    and alias['git_blob_sha1'] == row['git_blob_sha1']
                    and re.fullmatch('[0-9]{1,25}', alias['mtime_ns']), 'js8_alias_content_pins')
            if prefix.startswith('external_assets/'):
                require(index in (39, 47) and name in exact and
                        all(alias[k] == exact[name][k] for k in SOURCE_FIELDS), 'js8_external_exact_admission')
                kinds['external'] += 1
            else:
                require(relative == '_АРХИВ — старый магазин пакета 55 (НЕ ИСПОЛЬЗУЕТСЯ, только для сверки)/www/js/' + basename,
                        'js8_root_archive_scope')
                require(re.fullmatch('artifacts/[a-f0-9]{32}/[A-Za-z0-9_/.]+[.]json', alias['inventory_path'])
                        and re.fullmatch('[a-f0-9]{64}', alias['inventory_sha256']), 'js8_root_inventory_provenance')
                kinds[prefix] += 1
        representative = next(a for a in aliases if a['repository_path'] == row['repository_path'])
        require(all(representative[k] == row[k] for k in SOURCE_FIELDS), 'js8_representative_six_pins')
    require(len(paths) == 8 and kinds == {'КОД ВС интернет магазин/': 3, 'интернет-магазин/': 3, 'external': 2},
            'js8_alias_total_scope')


def validate_inputs(values, plan):
    require(sha(values['scan_secrets_v3_memo2.py']) == MEMO_SHA and
            sha(values['memo2_semantic_trace.py']) == TRACE_SHA and
            sha(values['external_authorized_382_paths.json']) == AUTH_SHA and
            sha(values['diagnostic_summary.json']) == SUMMARY_SHA, 'js8_frozen_input_pins')
    require(sha(values['followup_predicates.py']) ==
            '1801b307c550f5a69aba3b853284c13df031489155696d53d6705024c3eda63d' and
            sha(values['role_completion_predicates.py']) ==
            '76dc72f0bfb6e3df85a0944097255592c96de8b8c4f9641aeb26ed78ebef7416',
            'js8_shared_metadata_helper_pins')
    summary = json.loads(values['diagnostic_summary.json'])
    parts = {p['name']: p for p in summary['parts']}
    require(len(values['historical_findings.json']) == parts['findings_001.json']['size_bytes']
            and sha(values['historical_findings.json']) == parts['findings_001.json']['sha256'],
            'js8_historical_findings_artifact_pin')
    metadata = {}
    for index in (38, 39, 47):
        name = 'file_metadata_%03d.json' % index
        require(len(values[name]) == parts[name]['size_bytes'] and sha(values[name]) == parts[name]['sha256'],
                'js8_historical_metadata_pin')
        array = json.loads(values[name])
        require(isinstance(array, list) and len(array) == 1, 'js8_historical_metadata_shape')
        metadata[index] = array[0]
    rows = json.loads(values['js8_records.json'])
    validate_scope(rows, json.loads(values['external_authorized_382_paths.json']), summary,
        json.loads(values['historical_findings.json']), metadata, plan['record_set_sha256'])
    return rows


def run(incoming, plan_sha, index):
    unused, raw = guarded_read(incoming / 'plan.json', MAX_INPUT)
    require(sha(raw) == plan_sha, 'js8_plan_pin')
    plan = json.loads(raw)
    require(plan['schema'] == 'online-store-js8-exact-readonly-plan/v1' and plan['read_only'] is True
            and plan['transfer_allowed'] is False, 'js8_plan_read_only')
    values = {}
    for name, pin in plan['input_pins'].items():
        require(re.fullmatch('[a-z][a-z0-9_]*[.](py|json)', name), 'js8_input_name')
        unused, value = guarded_read(incoming / name, MAX_INPUT)
        require(len(value) == pin['size_bytes'] and sha(value) == pin['sha256'], 'js8_input_pin')
        values[name] = value
    rows = validate_inputs(values, plan)
    require(index in range(3), 'js8_source_index')
    row = rows[index]
    modules = {}
    for name in ('scan_secrets_v3_memo2.py', 'memo2_semantic_trace.py', 'followup_predicates.py',
                 'role_completion_predicates.py', 'js8_exact_facts.py'):
        namespace = {'__name__': 'pinned_js8_' + name.replace('.', '_')}
        exec(compile(values[name].decode('utf-8'), name, 'exec'), namespace)
        modules[name] = namespace
    memo, trace = modules['scan_secrets_v3_memo2.py'], modules['memo2_semantic_trace.py']
    predicates, roles, facts = modules['followup_predicates.py'], modules['role_completion_predicates.py'], modules['js8_exact_facts.py']
    tests = {'observer': trace['self_test'](memo), 'predicates': predicates['self_test'](memo),
        'roles': roles['self_test'](memo, predicates), 'js8': facts['self_test'](memo, predicates, roles)}
    before, representative = {}, None
    for alias in row['aliases']:
        meta, source = guarded_read(Path(alias['source_path']), MAX_SOURCE)
        require(len(source) == alias['size_bytes'] and str(meta.st_mtime_ns) == alias['mtime_ns']
                and sha(source) == alias['sha256'] and
                hashlib.sha1(b'blob ' + str(len(source)).encode('ascii') + b'\0' + source).hexdigest() == alias['git_blob_sha1'],
                'js8_alias_before_pin')
        before[alias['repository_path']] = identity(meta)
        if alias['repository_path'] == row['repository_path']:
            representative = source
    require(representative is not None, 'js8_representative_missing')
    started = time.monotonic()
    observed = trace['trace_memo2'](row['repository_path'], representative, memo, row['expected_findings'])
    trace_seconds = round(time.monotonic() - started, 6)
    report = facts['analyze'](representative, row, observed, memo, predicates, roles)
    checked = []
    for alias in row['aliases']:
        meta, source = guarded_read(Path(alias['source_path']), MAX_SOURCE)
        require(identity(meta) == before[alias['repository_path']] and sha(source) == alias['sha256'],
                'js8_alias_after_changed')
        checked.append({**{k: alias[k] for k in SOURCE_FIELDS}, 'source_before_after_verified': True,
                        'content_identity_does_not_replace_source_admission': True})
    report.update({'status': 'completed_still_held', 'aliases': checked, 'source_before_after_verified': True,
        'synthetic_self_tests': tests, 'memo2_trace_seconds': trace_seconds,
        'source_payload_written_to_disk': False})
    return report


def main():
    require(os.name == 'nt' and len(sys.argv) == 5, 'js8_worker_runtime_or_arguments')
    incoming, plan_sha, index, output = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), Path(sys.argv[4])
    require(incoming.is_absolute() and output.is_absolute() and output.name == 'result.json'
            and re.fullmatch('[a-f0-9]{64}', plan_sha), 'js8_worker_owned_paths')
    require(output.parent.is_dir() and not output.exists(), 'js8_worker_output_empty')
    require(not any(ntpath.normcase(str(output)).startswith(ntpath.normcase(root) + '\\') for root in ROOTS.values()),
            'js8_worker_output_source_overlap')
    try:
        result = run(incoming, plan_sha, index)
    except Exception as exc:
        message = str(exc) if type(exc) is ValueError else ''
        code = message if re.fullmatch('[a-z_0-9]{1,100}', message) else 'js8_worker_failed'
        result = {'status': 'failed_still_held', 'error_type': type(exc).__name__, 'error_code': code,
                  'transfer_allowed': False, 'source_values_output': False}
    raw = canonical(result) + b'\n'
    require(len(raw) < MAX_RESULT, 'js8_worker_result_bound')
    with output.open('xb') as handle:
        handle.write(raw)
    return 0 if result['status'] == 'completed_still_held' else 2


if __name__ == '__main__':
    raise SystemExit(main())
