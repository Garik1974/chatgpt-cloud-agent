"""Exact ONLINE-STORE computed-style snapshot transfer through installed Git LFS and GCM.

Library only; importing this file performs no I/O. A reviewed caller supplies a
fully pinned plan and verified metadata artifacts. The only supported source
files in this revision are fifteen explicitly pinned computed-style snapshot
JSON files in root2. Metadata proof and fresh exact source hashes are mandatory.
No source write, checkout, hook, project command, credential extraction, queue
publication, account configuration, or paid-plan change is performed here.

Order: validate evidence -> isolated fetch -> clean/hash -> build/check local
pointer commit -> upload exact LFS objects -> nonforce Git push -> independent
Git/LFS download -> full downloaded-object hashes. Failure before object upload
success cannot publish pointers. Failure after a Git push requires readback.
"""
from pathlib import Path
import hashlib
import io
import json
import ntpath
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time

TARGET = 'Garik1974/ONLINE-STORE'
GIT_URL = 'https://Garik1974@github.com/Garik1974/ONLINE-STORE.git'
LFS_URL = 'https://github.com/Garik1974/ONLINE-STORE.git/info/lfs'
BRANCH = 'refs/heads/main'
ATTRIBUTES = '.gitattributes'
AUTH_JOB = 'auth-gcm-browser-20261122-01'
AUTH_SHA256 = '176f6d192d484478b9f8744cf456ea876ca7da04fd3b41a0b9daef8f54c2fb23'
PREFLIGHT_JOB = 'c2dd9c2727dc4422b7fd5ac7b81c684b'
CAPABILITIES_SHA256 = '215cf7d1f1b2d5dab1f0d5774e21fe446c59d89d67804da1187e3dbf08a9091c'
MAX_METADATA = 100 * 1024
SOURCE_ROOTS = (
    r'C:\Users\igor_\Desktop\КОД ВС интернет магазин',
    r'C:\Users\igor_\Desktop\интернет-магазин',
    r'C:\Users\igor_\Desktop\АДМИНКА интернет магазина',
)
PINNED_SOURCES = {'snapshot_01': {'dataset_id': 'snapshot_01', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\A1\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/A1/snap.json', 'size_bytes': 64340733, 'mtime_ns': '1793033567049664400', 'sha256': '1068b8eb36e7bfc526be96449069907f8d91dc911514f702cf11e443b0e27f63', 'git_blob_sha1': '8fc6110ed26af955f584144432f59f313a0c1ff4'}, 'snapshot_02': {'dataset_id': 'snapshot_02', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\A2\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/A2/snap.json', 'size_bytes': 59370722, 'mtime_ns': '1793033428566461800', 'sha256': '64031165826c596ed0eb84094c12bcf06383124b542535f402dad1d4a13cf8c9', 'git_blob_sha1': '8f301acb552af549761a08bdda2b8311fad6c208'}, 'snapshot_03': {'dataset_id': 'snapshot_03', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S1a\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S1a/snap.json', 'size_bytes': 64349032, 'mtime_ns': '1793035584967220700', 'sha256': '92cc6a22c01299cc0404b4552f83fdd9d3ec49c74c402ded783fe00db4f8c215', 'git_blob_sha1': 'bd4c68339a610d6fd5eaecf51f61fcca17284f8c'}, 'snapshot_04': {'dataset_id': 'snapshot_04', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S1b\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S1b/snap.json', 'size_bytes': 59374165, 'mtime_ns': '1793035468847896000', 'sha256': '523b4cdd19710a83a351cd0f695e51ed493f16f550acaadab4088da07a645fa6', 'git_blob_sha1': 'cd1ea4d81da7d9020c0614447e4bfc4502095d96'}, 'snapshot_05': {'dataset_id': 'snapshot_05', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S2a\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S2a/snap.json', 'size_bytes': 64354238, 'mtime_ns': '1793037028491484600', 'sha256': 'b129b95e106bfa38f8e036f2a1e7f63d0c3220493532816228560abc8701da7e', 'git_blob_sha1': '1c6e2b8d0a558f558f67ebe66dc73b49da4a0c9d'}, 'snapshot_06': {'dataset_id': 'snapshot_06', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S2b\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S2b/snap.json', 'size_bytes': 59396981, 'mtime_ns': '1793036934079153400', 'sha256': 'fe1a49fcce0131378438e2f579235fb035bff9885f541490ad690a1d95d9ecd3', 'git_blob_sha1': 'fb970e33651da29c1379848b2914f47ba97b4963'}, 'snapshot_07': {'dataset_id': 'snapshot_07', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S3a\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S3a/snap.json', 'size_bytes': 64379502, 'mtime_ns': '1793046585082089100', 'sha256': '09dee6c7245cbcf39ef6c5680e2603bb49e9186b71f286eb944ef219e6d08a75', 'git_blob_sha1': '055294b3aeaaf7cbe83d968518376db249d99cdd'}, 'snapshot_08': {'dataset_id': 'snapshot_08', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S3b\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S3b/snap.json', 'size_bytes': 59498785, 'mtime_ns': '1793046500630492100', 'sha256': '0629dfd52defd09db42406e4f733f5d0149ecbb29177907ae65dee9914fb0d5f', 'git_blob_sha1': '7fe0fe80a6b4021f73a71a3b6de2d2f97fff0b5c'}, 'snapshot_09': {'dataset_id': 'snapshot_09', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S4a\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S4a/snap.json', 'size_bytes': 64375586, 'mtime_ns': '1793049488350181400', 'sha256': '5a8bbab2a86d1e7763b2e20135f88ad306032188fb8a89173d6965975131bb42', 'git_blob_sha1': '908db9d2f812087ecd01dab67e397cbe64b98d1c'}, 'snapshot_10': {'dataset_id': 'snapshot_10', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S4b\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S4b/snap.json', 'size_bytes': 59418038, 'mtime_ns': '1793049403074471700', 'sha256': '62e814db411df3a6e2748390ed5cde9b9247c89a28977fae819ebdd1e1802baa', 'git_blob_sha1': '1a04e4def050a1944a9fc50af7177448ebec7e96'}, 'snapshot_11': {'dataset_id': 'snapshot_11', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S5a\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S5a/snap.json', 'size_bytes': 64393962, 'mtime_ns': '1793054067014657900', 'sha256': '05b88ad0890433715a7e19ee6471148c205314e6e0a1c93fa3f5ce8e2e416b5e', 'git_blob_sha1': '964d1c6bc9f4bd22b3c94da25f9cc42b2d7186e9'}, 'snapshot_12': {'dataset_id': 'snapshot_12', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S5b\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S5b/snap.json', 'size_bytes': 59374860, 'mtime_ns': '1793053984687913200', 'sha256': 'efc22025694c7f16ac638234762c128088df7a9600beab3a5e8d1ba3f9f9b32b', 'git_blob_sha1': 'f2196298e1c3264f72cda47769aca0979493d626'}, 'snapshot_13': {'dataset_id': 'snapshot_13', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S7a\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S7a/snap.json', 'size_bytes': 64402318, 'mtime_ns': '1793057594315349300', 'sha256': 'bdeec9ebb7eeca3e0c6281eecebe7cc46f86f264a3ec446f3699d6ceb38850da', 'git_blob_sha1': '3bd019bb74300716f18a160b6fb5f9d0c2a52965'}, 'snapshot_14': {'dataset_id': 'snapshot_14', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S7b\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S7b/snap.json', 'size_bytes': 59474300, 'mtime_ns': '1793057509714324800', 'sha256': '1e8996662851240f8a879e4411493df48d74da129c865f8e17fd23474ab829b3', 'git_blob_sha1': '1646aa7b95b6d764ead0ca53975c71a773733223'}, 'snapshot_15': {'dataset_id': 'snapshot_15', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\tmp\\style_snap\\S8a\\snap.json', 'repository_path': 'интернет-магазин/tmp/style_snap/S8a/snap.json', 'size_bytes': 64496558, 'mtime_ns': '1793409340722443300', 'sha256': '6f13712f6ead1e344c4b4f33bc59305afaac99337a2857721e34c96852b7ee95', 'git_blob_sha1': '0936cb24c07ef11ee12d11aef6e6a3da9144e0b2'}}
SNAPSHOT_EVIDENCE_SHA256 = '01953ea791112249f3636cd473d2c64dcca097c0008d5ecaee1db4a96a2e91f0'
ORIGINAL_RECORD_SET_SHA256 = 'f2202aae94048389f16d7ee6b4233f15a6884e18d9b17180be0f87e257f0b697'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_sha(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()


def record_set_sha(records):
    return sha(json.dumps(records, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')).encode('utf-8'))


def is_hash(value, width):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{' + str(width) + '}', value) is not None


def pointer_bytes(row):
    return ('version https://git-lfs.github.com/spec/v1\n'
            'oid sha256:' + row['sha256'] + '\n'
            'size ' + str(row['size_bytes']) + '\n').encode('ascii')


def unique_objects(sources):
    objects = {}
    for row in sources:
        previous = objects.get(row['sha256'])
        if previous and (previous['size_bytes'], previous['git_blob_sha1']) != (row['size_bytes'], row['git_blob_sha1']):
            raise ValueError('same_object_oid_has_conflicting_metadata')
        objects.setdefault(row['sha256'], row)
    return list(objects.values())


def quoted_path(name):
    if (not isinstance(name, str) or not name or name.startswith('/')
            or any(ord(c) < 32 or ord(c) == 127 for c in name)
            or any(c in name for c in '\\:*?[],')
            or any(p in ('', '.', '..') or p.casefold() == '.git' for p in name.split('/'))):
        raise ValueError('unsafe_or_nonliteral_repository_path')
    return json.dumps(name, ensure_ascii=False).encode('utf-8')


def appended_attributes(old_bytes, sources):
    """Append exact literal C-quoted paths; preserve every previous byte."""
    if old_bytes is None:
        old_bytes = b''
    if not isinstance(old_bytes, bytes) or len(old_bytes) > MAX_METADATA or b'\0' in old_bytes:
        raise ValueError('existing_attributes_size_or_format_invalid')
    old_bytes.decode('utf-8', 'strict')
    suffix = b''.join(quoted_path(row['repository_path'])
                      + b' filter=lfs diff=lfs merge=lfs -text\n' for row in sources)
    result = old_bytes + (b'\n' if old_bytes and not old_bytes.endswith(b'\n') else b'') + suffix
    if len(result) > MAX_METADATA:
        raise ValueError('attributes_output_budget_exceeded')
    return result


def validate_inputs(plan, auth_bytes, capabilities_bytes, job_id, snapshot_evidence_bytes=None):
    """Pure, exact-scope proof checks. No files, credentials or network are read."""
    if (not isinstance(plan, dict) or not re.fullmatch('[a-f0-9]{32}', job_id or '')
            or plan.get('schema') != 'online-store-snapshot-lfs-transfer-plan/v1'
            or plan.get('job_id') != job_id or plan.get('stream_id') != 'main'
            or plan.get('target_repository') != TARGET or plan.get('target_branch') != 'main'):
        raise ValueError('publication_identity_invalid')
    if not is_hash(plan.get('expected_main_sha'), 40):
        raise ValueError('target_head_pin_invalid')
    sources = plan.get('sources')
    if sources != list(PINNED_SOURCES.values()):
        raise ValueError('source_identity_not_exact_reviewed_snapshot_set')
    for row in sources:
        quoted_path(row['repository_path'])
    unique = unique_objects(sources)
    if (plan.get('source_record_set_sha256') != record_set_sha(sources)
            or plan.get('source_files') != 15 or plan.get('object_files') != 15
            or type(plan.get('source_bytes')) is not int or plan['source_bytes'] != 930999780
            or type(plan.get('object_bytes')) is not int or plan['object_bytes'] != 930999780):
        raise ValueError('source_manifest_pin_invalid')
    if (not isinstance(snapshot_evidence_bytes, bytes) or len(snapshot_evidence_bytes) > 1024*1024
            or sha(snapshot_evidence_bytes) != SNAPSHOT_EVIDENCE_SHA256
            or plan.get('snapshot_evidence_sha256') != SNAPSHOT_EVIDENCE_SHA256):
        raise ValueError('snapshot_evidence_pin_invalid')
    evidence = json.loads(snapshot_evidence_bytes)
    expected_original = [{k: v for k, v in r.items() if k != 'dataset_id'} for r in sources]
    if (evidence.get('schema') != 'online-store-exact-snapshot-review-evidence/v1'
            or evidence.get('queue_repository') != 'Garik1974/chatgpt-cloud-agent'
            or evidence.get('queue_branch') != 'main'
            or evidence.get('source_records') != expected_original
            or record_set_sha(expected_original) != ORIGINAL_RECORD_SET_SHA256
            or evidence.get('original_source_record_set_sha256') != ORIGINAL_RECORD_SET_SHA256):
        raise ValueError('snapshot_evidence_scope_mismatch')
    review = evidence['prior_review']
    summary = evidence['followup_summary']
    if (review.get('status') != 'completed' or review.get('source_files') != 15
            or review.get('source_bytes') != 930999780 or review.get('source_files_modified') is not False
            or review.get('source_values_exported') is not False
            or review.get('project_code_executed') is not False
            or summary.get('status') != 'completed' or summary.get('diagnostics_completed') != 15
            or summary.get('source_files') != 15 or summary.get('source_bytes') != 930999780
            or summary.get('record_set_sha256') != ORIGINAL_RECORD_SET_SHA256
            or summary.get('runtime_self_tests_passed') != 73):
        raise ValueError('completed_exact_snapshot_review_required')
    by_prior = {r['repository_path']: r for r in review['results']}
    by_detail = {r['repository_path']: r for r in evidence['followup_files']}
    if set(by_prior) != {r['repository_path'] for r in sources} or set(by_detail) != set(by_prior):
        raise ValueError('snapshot_review_path_set_mismatch')
    expected_schema_issues = {'element_description_shape', 'query_parameter_outside_exact_public_allowlist'}
    expected_holds = {'separate_exact_transfer_decision_required', 'no_automatic_allowance_created',
                      'unknown_query_names_remain_held', 'query_detail_unknown_names_remain_held'}
    for row in sources:
        previous, detailed = by_prior[row['repository_path']], by_detail[row['repository_path']]
        for result in (previous, detailed):
            if any(result.get(k) != row[v] for k, v in (
                    ('source_sha256', 'sha256'), ('source_git_blob_sha1', 'git_blob_sha1'),
                    ('source_size_bytes', 'size_bytes'), ('source_mtime_ns', 'mtime_ns'))):
                raise ValueError('snapshot_review_source_identity_mismatch')
            if result.get('json_parse_complete') is not True or result.get('source_stability_verified') is not True:
                raise ValueError('snapshot_review_incomplete_or_unstable')
        if (previous.get('source_full_hash_verified') is not True
                or previous.get('finite_signature_scan_complete') is not True
                or previous.get('bytes_scanned') != row['size_bytes']
                or previous.get('decoded_signature_findings') != []
                or previous.get('byte_signature_findings') != []
                or {i['rule'] for i in previous['schema_issues']} != expected_schema_issues):
            raise ValueError('snapshot_review_has_unresolved_new_findings')
        facts = detailed.get('query_detail_facts', {})
        signatures = detailed.get('prior_signature_evidence', {})
        if (detailed.get('fresh_source_hash_verified') is not True
                or detailed.get('diagnostic_complete') is not True
                or detailed.get('followup_issues') != []
                or set(detailed.get('held_reasons', [])) != expected_holds
                or signatures.get('full_bytes_scanned') != row['size_bytes']
                or signatures.get('raw_findings') != [] or signatures.get('decoded_findings') != []
                or facts.get('sensitive_key_distinct_count') != 0
                or facts.get('sensitive_family_counts') != {}):
            raise ValueError('snapshot_followup_has_unresolved_new_findings')
        for group in facts.get('groups', []):
            if group.get('nested_sensitive_family_counts') or group.get('nested_pairs') or group.get('nested_query_parse_failures'):
                raise ValueError('snapshot_nested_query_material_unreviewed')
            if group.get('fixed_label') == 'unknown_names_only_counted' and group.get('feature_counts'):
                raise ValueError('snapshot_unknown_query_feature_unreviewed')
        for stats in (previous.get('statistics', {}), detailed.get('statistics_comparable_to_prior', {})):
            if (stats.get('sensitive_query_parameters') != 0 or stats.get('error_page_views') != 0
                    or stats.get('debug_raw_style_page_views') != 0
                    or stats.get('normal_page_views') != stats.get('page_views')):
                raise ValueError('snapshot_unreviewed_payload_variant')
    old_git = plan.get('expected_old_attributes_git_sha')
    old_sha = plan.get('expected_old_attributes_sha256')
    if not is_hash(old_git, 40) or not is_hash(old_sha, 64) or not is_hash(plan.get('new_attributes_sha256'), 64):
        raise ValueError('attributes_pin_invalid')
    base_count, result_count = plan.get('expected_base_file_count'), plan.get('expected_result_file_count')
    if type(base_count) is not int or base_count < 20534 or result_count != base_count + len(sources):
        raise ValueError('tree_counts_invalid')
    timeout = plan.get('operation_timeout_seconds')
    if type(timeout) is not int or not 60 <= timeout <= 1800:
        raise ValueError('operation_timeout_invalid')
    message = plan.get('commit_message')
    if not isinstance(message, str) or not message.strip() or '\0' in message or len(message.encode()) > 1024:
        raise ValueError('commit_message_invalid')
    if (not isinstance(auth_bytes, bytes) or len(auth_bytes) > MAX_METADATA or sha(auth_bytes) != AUTH_SHA256
            or plan.get('auth_proof_sha256') != AUTH_SHA256 or plan.get('auth_job_id') != AUTH_JOB):
        raise ValueError('auth_proof_pin_invalid')
    auth = json.loads(auth_bytes)
    if (auth.get('schema') != 'online-store-gcm-browser-login/v1' or auth.get('job_id') != AUTH_JOB
            or auth.get('repository') != TARGET or auth.get('branch') != 'main'
            or auth.get('account') != 'Garik1974' or auth.get('repository_read_confirmed') is not True
            or auth.get('outcome') != 'github_https_read_confirmed'
            or auth.get('login', {}).get('exit_code') != 0 or auth.get('https_verification', {}).get('exit_code') != 0):
        raise ValueError('successful_native_gcm_auth_required')
    if (not isinstance(capabilities_bytes, bytes) or len(capabilities_bytes) > MAX_METADATA
            or sha(capabilities_bytes) != CAPABILITIES_SHA256
            or plan.get('capabilities_sha256') != CAPABILITIES_SHA256
            or plan.get('capabilities_job_id') != PREFLIGHT_JOB):
        raise ValueError('observed_capabilities_pin_invalid')
    capabilities = json.loads(capabilities_bytes)
    if (capabilities.get('schema') != 'online-store-large-lfs-preflight-result/v1'
            or capabilities.get('job_id') != PREFLIGHT_JOB or capabilities.get('stream_id') != 'main'
            or capabilities.get('status') != 'completed' or capabilities.get('lfs_cli_ready') is not True
            or capabilities.get('git_lfs', {}).get('all_requested_help_recognized') is not True):
        raise ValueError('completed_observed_preflight_required')
    commands = capabilities['git_lfs']['commands']
    for name in ('version', 'clean', 'push', 'fetch'):
        item = commands.get(name, {})
        if item.get('recognized') is not True or item.get('exit_code') != 0:
            raise ValueError('observed_native_command_missing')
        if name != 'version' and not is_hash(item.get('help_sha256'), 64):
            raise ValueError('observed_help_identity_missing')
    if ('--object-id' not in commands['push'].get('recognized_flags', [])
            or not {'--include', '--exclude'} <= set(commands['fetch'].get('recognized_flags', []))):
        raise ValueError('required_installed_lfs_flags_not_observed')
    return sources, commands

def no_reparse(path):
    for current in (path, *path.parents):
        meta = current.lstat()
        if stat.S_ISLNK(meta.st_mode) or getattr(meta, 'st_file_attributes', 0) & 0x400:
            raise ValueError('reparse_path_rejected')


def metadata_identity(meta):
    return meta.st_size, meta.st_mtime_ns, meta.st_ino, meta.st_dev


def source_metadata(row):
    path = Path(row['source_path'])
    no_reparse(path)
    if ntpath.normcase(str(path.resolve(strict=True))) != ntpath.normcase(str(path)):
        raise ValueError('source_canonical_path_changed')
    meta = path.lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_size != row['size_bytes']
            or str(meta.st_mtime_ns) != row['mtime_ns']):
        raise ValueError('source_checkpoint_metadata_changed')
    return path, meta


def hash_handle(handle, expected_size):
    digest = hashlib.sha256()
    blob = hashlib.sha1(b'blob ' + str(expected_size).encode('ascii') + b'\0')
    total = 0
    while True:
        chunk = handle.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > expected_size:
            raise ValueError('object_grew_during_hash')
        digest.update(chunk)
        blob.update(chunk)
    if total != expected_size:
        raise ValueError('object_size_changed_during_hash')
    return digest.hexdigest(), blob.hexdigest()


def verify_cache_object(storage, row):
    oid = row['sha256']
    path = storage / 'objects' / oid[:2] / oid[2:4] / oid
    no_reparse(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size != row['size_bytes']:
        raise ValueError('lfs_cache_object_size_or_type_mismatch')
    with path.open('rb') as handle:
        if metadata_identity(os.fstat(handle.fileno())) != metadata_identity(before):
            raise ValueError('lfs_cache_object_open_race')
        actual = hash_handle(handle, row['size_bytes'])
        final = os.fstat(handle.fileno())
    if (actual != (row['sha256'], row['git_blob_sha1'])
            or metadata_identity(final) != metadata_identity(before)
            or metadata_identity(path.lstat()) != metadata_identity(before)):
        raise ValueError('lfs_cache_object_hash_or_stability_mismatch')
    no_reparse(path)


def normal_head(raw):
    rows = raw.splitlines()
    if len(rows) != 1:
        raise ValueError('remote_main_identity_unavailable')
    fields = rows[0].split()
    if len(fields) != 2 or fields[1] != BRANCH.encode() or not re.fullmatch(rb'[a-f0-9]{40}', fields[0]):
        raise ValueError('remote_main_identity_unavailable')
    return fields[0].decode('ascii')


def tree_entries(raw):
    result = {}
    for record in raw.split(b'\0'):
        if not record:
            continue
        metadata, path = record.split(b'\t', 1)
        fields = metadata.split()
        if (len(fields) != 4 or fields[1] not in (b'blob', b'commit')
                or not re.fullmatch(rb'[a-f0-9]{40}', fields[2])):
            raise ValueError('git_tree_record_invalid')
        name = path.decode('utf-8', 'strict')
        if name in result:
            raise ValueError('duplicate_git_tree_path')
        result[name] = (fields[0].decode(), fields[1].decode(), fields[2].decode(),
                        int(fields[3]) if fields[3] != b'-' else None)
    return result


def validate_new_paths(before, names):
    old = {name.casefold() for name in before}
    new = {name.casefold() for name in names}
    if len(new) != len(names) or old & new:
        raise ValueError('selected_path_already_in_target')
    for name in new:
        pieces = name.split('/')
        if any('/'.join(pieces[:n]) in (old | new) for n in range(1, len(pieces))):
            raise ValueError('new_path_has_file_ancestor')
    for name in old:
        pieces = name.split('/')
        if any('/'.join(pieces[:n]) in new for n in range(1, len(pieces))):
            raise ValueError('new_file_would_replace_existing_directory')


def validate_effective_attributes(raw, names):
    fields = raw.split(b'\0')
    if not fields or fields[-1] != b'' or (len(fields)-1) % 3:
        raise ValueError('attribute_response_invalid')
    result = {}
    for i in range(0, len(fields)-1, 3):
        key = (fields[i].decode('utf-8', 'strict'), fields[i+1].decode('ascii'))
        if key in result:
            raise ValueError('duplicate_attribute_response')
        result[key] = fields[i+2].decode('ascii')
    expected = {(name, key): value for name in names
                for key, value in (('filter', 'lfs'), ('diff', 'lfs'), ('merge', 'lfs'), ('text', 'unset'))}
    if result != expected:
        raise ValueError('nested_or_other_attributes_override_exact_lfs_rules')


def noninteractive_environment():
    environment = os.environ.copy()
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_NAMESPACE',
                'GIT_PREFIX', 'GIT_SHALLOW_FILE', 'GIT_REPLACE_REF_BASE', 'GIT_CONFIG_COUNT',
                'GIT_CONFIG_PARAMETERS', 'GIT_SSH', 'GIT_SSH_COMMAND', 'GIT_ASKPASS',
                'SSH_ASKPASS', 'GIT_SSL_NO_VERIFY', 'GIT_EXEC_PATH', 'LFS_DEBUG_HTTP'):
        environment.pop(key, None)
    for key in tuple(environment):
        if key.startswith(('GIT_CONFIG_KEY_', 'GIT_CONFIG_VALUE_', 'GIT_LFS_')):
            environment.pop(key, None)
        elif key.startswith(('GIT_TRACE', 'GCM_TRACE')):
            environment[key] = '0'
    environment.update(GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='0', GCM_GUI_PROMPT='0',
                       GCM_GITHUB_AUTHMODES='browser', GCM_PROVIDER='github',
                       GIT_TRACE='0', GIT_TRACE_CURL='0', GIT_CURL_VERBOSE='0',
                       GIT_TRACE_PACKET='0', GIT_TRACE2='0', GIT_TRACE2_EVENT='0',
                       GIT_TRACE2_PERF='0', GCM_TRACE='0', GCM_TRACE_SECRETS='0',
                       GCM_TRACE_MSAUTH='0', GCM_DEBUG='0', GIT_NO_REPLACE_OBJECTS='1',
                       GIT_PAGER='', PAGER='', GIT_ATTR_NOSYSTEM='1', LFS_DEBUG_HTTP='0')
    return environment


class NativeLfsFailure(Exception):
    def __init__(self, code, report):
        super().__init__(code)
        self.report = report


class NativeRepository:
    """Commands use own temp paths; only byte counts, exit codes and labels log."""
    def __init__(self, git, taskkill, directory, remote, environment, report, timeout):
        self.git, self.taskkill = git, taskkill
        self.directory, self.remote = directory, remote
        self.environment, self.report, self.timeout = environment, report, timeout
        self.repo = directory / 'repo.git'
        self.storage = directory / 'lfs'
        self.hooks = directory / 'empty-hooks'
        self.template = directory / 'empty-template'
        self.attributes = directory / 'empty-global-attributes'
        directory.mkdir()
        self.hooks.mkdir()
        self.template.mkdir()
        self.storage.mkdir()
        self.attributes.write_bytes(b'')
        settings = {
            'core.hooksPath': str(self.hooks), 'core.attributesFile': str(self.attributes),
            'core.fsmonitor': 'false', 'core.autocrlf': 'false', 'core.askPass': '',
            'gc.auto': '0', 'maintenance.auto': 'false', 'credential.username': 'Garik1974',
            'http.sslVerify': 'true', 'http.followRedirects': 'false',
            'http.cookieFile': '', 'http.saveCookies': 'false', 'http.extraHeader': '',
            'protocol.allow': 'never', 'protocol.https.allow': 'always',
            'fetch.recurseSubmodules': 'false', 'push.recurseSubmodules': 'no',
            'lfs.url': LFS_URL, 'lfs.pushurl': LFS_URL,
            'remote.' + remote + '.lfsurl': LFS_URL,
            'remote.' + remote + '.lfspushurl': LFS_URL,
            'remote.lfsdefault': remote, 'remote.lfspushdefault': remote,
            'lfs.storage': str(self.storage), 'lfs.basictransfersonly': 'true',
            'lfs.remote.autodetect': 'false', 'lfs.remote.searchall': 'false',
            'lfs.transfer.enablehrefrewrite': 'false', 'lfs.allowincompletepush': 'false',
            'lfs.skipdownloaderrors': 'false', 'lfs.fetchrecentalways': 'false',
            'lfs.concurrenttransfers': '2',
        }
        self.common = [git, '--no-pager', '-c', 'credential.helper=', '-c', 'credential.helper=manager']
        for key, value in settings.items():
            self.common += ['-c', key + '=' + value]

    def run(self, label, arguments, *, data=None, input_handle=None, bare=True,
            timeout=None, allowed_codes=(0,), max_stdout=64*1024*1024):
        if data is not None and input_handle is not None:
            raise ValueError('two_native_stdin_sources_rejected')
        command = self.common + (['--git-dir=' + str(self.repo)] if bare else []) + arguments
        stdin = input_handle if input_handle is not None else (
            subprocess.PIPE if data is not None else subprocess.DEVNULL)
        process = subprocess.Popen(command, cwd=self.directory, env=self.environment,
                                   stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            stdout, stderr = process.communicate(input=data, timeout=timeout or self.timeout)
        except subprocess.TimeoutExpired:
            if process.poll() is None:
                try:
                    subprocess.run([str(self.taskkill), '/PID', str(process.pid), '/T', '/F'],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=15, check=False)
                finally:
                    try:
                        process.communicate(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
            self.report['native_operations'].append({'operation': label, 'status': 'timeout',
                                                     'own_process_tree_stop_attempted': True})
            raise ValueError('native_' + label + '_timeout') from None
        self.report['native_operations'].append({'operation': label, 'exit_code': process.returncode,
                                                 'stdout_bytes': len(stdout), 'stderr_bytes': len(stderr)})
        if len(stdout) > max_stdout or len(stderr) > 1024*1024:
            raise ValueError('native_output_budget_exceeded')
        if process.returncode not in allowed_codes:
            # Only fixed classifications leave this process; never native streams.
            lowered = stderr.lower() + b'\n' + stdout.lower()
            labels = []
            if re.search(rb'quota|bandwidth|billing|over.{0,20}budget|exceeded.{0,50}(storage|data)|data.{0,20}limit', lowered):
                labels.append('remote_lfs_quota_or_billing_refusal')
            if re.search(rb'permission denied|authentication failed|access denied|http.{0,8}(401|403)|authorization', lowered):
                labels.append('remote_authorization_refusal')
            if labels:
                self.report['native_operations'][-1]['failure_classes'] = labels
            raise ValueError('native_' + label + '_failed')
        return stdout

    def init(self):
        self.run('init', ['init', '--bare', '--template=' + str(self.template), str(self.repo)], bare=False)
        self.run('remote_add', ['remote', 'add', self.remote, GIT_URL])

    def guard_configuration(self):
        # Read names, never values of helpers, custom commands, headers or cookies.
        forbidden = self.run('configuration_names_guard', ['config', '--name-only', '--get-regexp',
            r'^(lfs\.(extension\.|customtransfer\.|standalonetransferagent$)|'
            r'http\..*\.(cookiefile|savecookies|extraheader)$|alias\.lfs$)'], allowed_codes=(0, 1), max_stdout=MAX_METADATA)
        if forbidden.strip():
            raise ValueError('custom_transfer_or_scoped_http_configuration_requires_review')
        tls_names = self.run('scoped_tls_names_guard', ['config', '--name-only', '--get-regexp',
                            r'^http\..*\.sslverify$'], allowed_codes=(0, 1), max_stdout=MAX_METADATA)
        for key in set(tls_names.decode('utf-8', 'strict').splitlines()):
            if self.run('scoped_tls_value_guard', ['config', '--bool', '--get', key], max_stdout=32).strip() != b'true':
                raise ValueError('scoped_tls_verification_disabled')
        for key in ('lfs.url', 'lfs.pushurl', 'remote.' + self.remote + '.lfsurl',
                    'remote.' + self.remote + '.lfspushurl'):
            if self.run('lfs_endpoint_guard', ['config', '--get', key], max_stdout=1024).strip() != LFS_URL.encode():
                raise ValueError('effective_lfs_endpoint_changed')
        if self.run('lfs_storage_guard', ['config', '--get', 'lfs.storage'], max_stdout=4096).strip() != str(self.storage).encode():
            raise ValueError('effective_lfs_storage_changed')

    def guard_urls(self):
        for extra in ([], ['--push']):
            raw = self.run('git_remote_url_guard', ['remote', 'get-url', *extra, '--all', self.remote], max_stdout=4096)
            if raw.splitlines() != [GIT_URL.encode()]:
                raise ValueError('configured_remote_url_rewrite_rejected')
        if self.run('git_redirect_policy_guard', ['config', '--get-urlmatch', 'http.followRedirects', GIT_URL],
                    max_stdout=32).strip() != b'false':
            raise ValueError('scoped_git_redirect_policy_changed')
        self.guard_configuration()

    def network(self, label, arguments):
        self.guard_urls()
        return self.run(label, arguments)

    def verify_capabilities(self, observed):
        raw = self.run('lfs_version_recheck', ['lfs', 'version'], timeout=30, max_stdout=MAX_METADATA)
        match = re.search(rb'git-lfs/([0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9._-]+)?)\b', raw)
        if not match or match[1].decode() != observed['version']['version']:
            raise ValueError('native_lfs_version_changed_since_preflight')
        for label in ('clean', 'push', 'fetch'):
            raw = self.run('lfs_' + label + '_help_recheck', ['lfs', 'help', label], timeout=30, max_stdout=256*1024)
            if sha(raw) != observed[label]['help_sha256']:
                raise ValueError('native_lfs_help_changed_since_preflight')


def clean_exact_source(native, row):
    path, before = source_metadata(row)
    expected = metadata_identity(before)
    with path.open('rb') as handle:
        if metadata_identity(os.fstat(handle.fileno())) != expected:
            raise ValueError('source_open_race')
        if hash_handle(handle, row['size_bytes']) != (row['sha256'], row['git_blob_sha1']):
            raise ValueError('current_source_differs_from_fully_reviewed_bytes')
        if metadata_identity(os.fstat(handle.fileno())) != expected:
            raise ValueError('source_changed_during_hash')
        handle.seek(0)
        pointer = native.run('lfs_clean_' + row['dataset_id'], ['lfs', 'clean', row['repository_path']],
                             input_handle=handle, max_stdout=1024)
        if metadata_identity(os.fstat(handle.fileno())) != expected:
            raise ValueError('source_changed_during_native_clean')
    unused_path, after = source_metadata(row)
    if metadata_identity(after) != expected or pointer != pointer_bytes(row):
        raise ValueError('native_clean_pointer_or_source_stability_mismatch')
    verify_cache_object(native.storage, row)
    return pointer


def verify_alias_for_cached_object(row):
    """Rehash this exact source path; reuse only an already checked equal OID."""
    path, before = source_metadata(row)
    expected = metadata_identity(before)
    with path.open('rb') as handle:
        if metadata_identity(os.fstat(handle.fileno())) != expected:
            raise ValueError('alias_source_open_race')
        actual = hash_handle(handle, row['size_bytes'])
        final = os.fstat(handle.fileno())
    unused_path, after = source_metadata(row)
    if (actual != (row['sha256'], row['git_blob_sha1'])
            or metadata_identity(final) != expected or metadata_identity(after) != expected):
        raise ValueError('alias_current_hash_or_stability_changed')
    return pointer_bytes(row)


def make_commit(native, before, base, contents, local_ref, message):
    stream = io.BytesIO()
    for index, (name, raw) in enumerate(contents, 1):
        stream.write(b'blob\nmark :' + str(index).encode() + b'\ndata ' + str(len(raw)).encode() + b'\n' + raw + b'\n')
    text = (message.rstrip('\n') + '\n').encode('utf-8')
    stream.write(b'commit ' + local_ref.encode() + b'\ncommitter Cloud Agent <cloud-agent@localhost> '
                 + str(int(time.time())).encode() + b' +0000\ndata ' + str(len(text)).encode()
                 + b'\n' + text + b'from ' + base.encode() + b'\n')
    for index, (name, unused) in enumerate(contents, 1):
        stream.write(b'M 100644 :' + str(index).encode() + b' ' + quoted_path(name) + b'\n')
    stream.write(b'\ndone\n')
    native.run('fast_import', ['fast-import', '--quiet', '--done'], data=stream.getvalue())
    commit = native.run('new_commit', ['rev-parse', '--verify', local_ref]).strip().decode('ascii')
    if not is_hash(commit, 40) or native.run('new_parent', ['rev-list', '--parents', '-n', '1', commit]).split() != [commit.encode(), base.encode()]:
        raise ValueError('new_commit_identity_or_parent_invalid')
    after = tree_entries(native.run('new_tree', ['ls-tree', '-r', '-l', '-z', '--full-tree', commit]))
    expected = dict(before)
    for name, raw in contents:
        expected[name] = ('100644', 'blob', git_sha(raw), len(raw))
    if after != expected:
        raise ValueError('full_tree_or_unrelated_base_preservation_failed')
    return commit, expected


def transfer_lfs(plan, auth_proof_bytes, capabilities_bytes, snapshot_evidence_bytes=None, checkpoint=None):
    """Return metadata only; raise NativeLfsFailure with safe phase/report.

    The caller pins current HEAD/base count, observed preflight artifact bytes,
    and exact old/new .gitattributes hashes. IMPORT_STATUS.md remains unchanged
    in this commit; only a successful full readback may justify its later update.
    """
    report = {
        'schema': 'online-store-snapshot-lfs-transfer-result/v1', 'status': 'not_started',
        'job_id': os.environ.get('CLOUD_AGENT_JOB_ID'), 'stream_id': 'main',
        'target_repository': TARGET, 'branch': 'main', 'source_files_modified': False,
        'source_bytes_exported_to_queue': False, 'project_code_executed': False,
        'checkout_used': False, 'force_push_used': False, 'hooks_executed': False,
        'persistent_configuration_modified': False, 'account_or_paid_tier_modified': False,
        'credential_values_read_or_exported_by_python': False, 'native_raw_streams_exported': False,
        'git_redirects_disabled': True, 'lfs_redirects_handled_by_native_client': True,
        'object_upload_attempted': False, 'object_upload_confirmed': False,
        'pointer_push_attempted': False, 'pointer_push_confirmed': False,
        'full_remote_object_readback_confirmed': False, 'native_operations': [], 'objects': [], 'sources': [],
    }

    def save():
        if checkpoint is not None:
            checkpoint(json.loads(json.dumps(report)))

    try:
        sources, commands = validate_inputs(plan, auth_proof_bytes, capabilities_bytes,
                                             os.environ.get('CLOUD_AGENT_JOB_ID', ''), snapshot_evidence_bytes)
        unique = unique_objects(sources)
        if (os.name != 'nt' or os.environ.get('CLOUD_AGENT_STREAM_ID') != 'main'
                or os.environ.get('CLOUD_AGENT_REPOSITORY') != 'Garik1974/chatgpt-cloud-agent'
                or os.environ.get('CLOUD_AGENT_BRANCH') != 'main'):
            raise ValueError('windows_queue_identity_mismatch')
        git = shutil.which('git')
        taskkill = Path(os.environ.get('SystemRoot', '')) / 'System32' / 'taskkill.exe'
        if not git or not taskkill.is_file():
            raise ValueError('native_runtime_unavailable')
        if Path(git).suffix.casefold() != '.exe' or any(
                ntpath.normcase(git).startswith(ntpath.normcase(root) + '\\') for root in SOURCE_ROOTS):
            raise ValueError('native_git_executable_outside_project_required')
        base = plan['expected_main_sha']
        remote = 'online-store-lfs-' + plan['job_id']
        local_ref = 'refs/heads/automation/lfs-' + plan['job_id']
        names = [row['repository_path'] for row in sources]
        report.update(status='inputs_verified', expected_main_sha=base, source_files=len(sources),
                      source_record_set_sha256=plan['source_record_set_sha256'],
                      source_bytes=plan['source_bytes'], object_files=len(unique),
                      object_bytes=plan['object_bytes'], capabilities_job_id=PREFLIGHT_JOB,
                      capabilities_sha256=sha(capabilities_bytes), auth_proof_job_id=AUTH_JOB,
                      snapshot_evidence_sha256=sha(snapshot_evidence_bytes),
                      lfs_version=commands['version']['version'])
        with tempfile.TemporaryDirectory(prefix='online_store_native_lfs_') as temporary:
            temporary_root = Path(temporary)
            no_reparse(temporary_root)
            canonical = ntpath.normcase(str(temporary_root.resolve(strict=True)))
            if canonical != ntpath.normcase(str(temporary_root)) or canonical.startswith('\\\\'):
                raise ValueError('temporary_directory_not_private_local_canonical_path')
            if any(canonical == ntpath.normcase(root) or canonical.startswith(ntpath.normcase(root) + '\\') for root in SOURCE_ROOTS):
                raise ValueError('temporary_directory_inside_source_scope')
            required_free = 2 * plan['object_bytes'] + 512 * 1024 * 1024
            if shutil.disk_usage(temporary_root).free < required_free:
                raise ValueError('insufficient_temporary_disk_for_independent_readback')
            environment = noninteractive_environment()
            native = NativeRepository(git, taskkill, temporary_root / 'upload', remote,
                                      environment, report, plan['operation_timeout_seconds'])
            native.init()
            native.guard_configuration()
            native.verify_capabilities(commands)
            if normal_head(native.network('initial_remote_read', ['ls-remote', '--exit-code', remote, BRANCH])) != base:
                raise ValueError('remote_main_changed_before_lfs_transfer')
            native.network('fetch_base', ['fetch', '--no-tags', '--no-recurse-submodules', '--depth=1',
                                         remote, BRANCH + ':refs/remotes/source/main'])
            fetched = native.run('fetched_base_head', ['rev-parse', '--verify', 'refs/remotes/source/main']).strip().decode('ascii')
            if fetched != base:
                raise ValueError('remote_main_changed_during_base_fetch')
            before = tree_entries(native.run('base_tree', ['ls-tree', '-r', '-l', '-z', '--full-tree', base]))
            if len(before) != plan['expected_base_file_count']:
                raise ValueError('base_tree_count_changed')
            validate_new_paths(before, names + ([ATTRIBUTES] if plan['expected_old_attributes_git_sha'] is None else []))
            old_attributes = None
            if plan['expected_old_attributes_git_sha'] is not None:
                old_entry = before.get(ATTRIBUTES)
                if (not old_entry or old_entry[:3] != ('100644', 'blob', plan['expected_old_attributes_git_sha'])
                        or old_entry[3] > MAX_METADATA):
                    raise ValueError('old_attributes_git_identity_changed')
                old_attributes = native.run('old_attributes_bytes', ['cat-file', 'blob', old_entry[2]], max_stdout=MAX_METADATA)
                if sha(old_attributes) != plan['expected_old_attributes_sha256']:
                    raise ValueError('old_attributes_hash_changed')
            attributes = appended_attributes(old_attributes, sources)
            if sha(attributes) != plan['new_attributes_sha256']:
                raise ValueError('reviewed_new_attributes_hash_mismatch')
            contents, checked_oids = [], set()
            for row in sources:
                native.guard_configuration()
                pointer = (verify_alias_for_cached_object(row) if row['sha256'] in checked_oids
                           else clean_exact_source(native, row))
                checked_oids.add(row['sha256'])
                contents.append((row['repository_path'], pointer))
                source_result = {'dataset_id': row['dataset_id'], 'repository_path': row['repository_path'],
                    'sha256': row['sha256'], 'size_bytes': row['size_bytes'], 'source_rehashed': True,
                    'canonical_pointer_verified': True,
                    'content_review_basis': 'exact_pinned_snapshot_semantic_decision_and_complete_prior_signature_evidence'}
                report['sources'].append(source_result)
            for row in unique:
                report['objects'].append({'sha256': row['sha256'], 'size_bytes': row['size_bytes'],
                    'repository_paths': [r['repository_path'] for r in sources if r['sha256'] == row['sha256']],
                    'cached_object_rehashed': True, 'downloaded_object_rehashed': False})
            contents.append((ATTRIBUTES, attributes))
            commit, expected_tree = make_commit(native, before, base, contents, local_ref, plan['commit_message'])
            if len(expected_tree) != plan['expected_result_file_count']:
                raise ValueError('result_tree_count_mismatch')
            native.run('read_own_commit_index', ['read-tree', commit])
            validate_effective_attributes(native.run('effective_attributes',
                ['check-attr', '--cached', '-z', 'filter', 'diff', 'merge', 'text', '--', *names]), names)
            report.update(status='local_commit_and_objects_verified', new_commit=commit,
                          base_files=len(before), result_files=len(expected_tree),
                          unrelated_base_preserved=True, exact_attributes_verified=True,
                          import_status_preserved=True)
            save()
            if normal_head(native.network('pre_upload_remote_read', ['ls-remote', '--exit-code', remote, BRANCH])) != base:
                raise ValueError('remote_main_changed_before_object_upload')
            # No Git push can be reached unless this exact-object upload succeeds.
            report.update(status='object_upload_started', object_upload_attempted=True)
            save()
            native.network('lfs_object_upload', ['lfs', 'push', '--object-id', remote, *[row['sha256'] for row in unique]])
            report.update(status='objects_uploaded', object_upload_confirmed=True)
            save()
            if normal_head(native.network('pre_pointer_push_remote_read', ['ls-remote', '--exit-code', remote, BRANCH])) != base:
                raise ValueError('remote_main_changed_after_object_upload')
            report.update(status='pointer_push_started', pointer_push_attempted=True)
            save()
            native.network('pointer_push', ['push', '--porcelain', '--recurse-submodules=no', remote, local_ref + ':' + BRANCH])
            report['status'] = 'pointer_push_returned_success'
            save()
            observed = normal_head(native.network('post_pointer_push_remote_read', ['ls-remote', '--exit-code', remote, BRANCH]))
            report['observed_main_sha'] = observed
            if observed != commit:
                raise ValueError('post_push_head_changed_requires_readback')
            report.update(status='pointers_published_readback_pending', pointer_push_confirmed=True)
            save()
            # New repo and LFS storage have no references, alternates, hardlinks,
            # or object cache shared with the uploader. Only remote fetch fills them.
            fresh = NativeRepository(git, taskkill, temporary_root / 'readback', remote,
                                     environment, report, plan['operation_timeout_seconds'])
            fresh.init()
            if any(fresh.storage.iterdir()):
                raise ValueError('readback_lfs_storage_not_empty')
            fresh.verify_capabilities(commands)
            fresh.network('readback_git_fetch', ['fetch', '--no-tags', '--no-recurse-submodules', '--depth=1',
                                               remote, commit + ':refs/remotes/verified/import'])
            downloaded_commit = fresh.run('readback_commit', ['rev-parse', '--verify', 'refs/remotes/verified/import']).strip().decode('ascii')
            downloaded_tree = tree_entries(fresh.run('readback_full_tree', ['ls-tree', '-r', '-l', '-z', '--full-tree', downloaded_commit]))
            if downloaded_commit != commit or downloaded_tree != expected_tree:
                raise ValueError('downloaded_git_commit_or_full_tree_mismatch')
            for name, raw in contents:
                if fresh.run('readback_git_blob', ['cat-file', 'blob', downloaded_tree[name][2]], max_stdout=MAX_METADATA) != raw:
                    raise ValueError('downloaded_pointer_or_attributes_bytes_mismatch')
            if any(fresh.storage.iterdir()):
                raise ValueError('readback_lfs_storage_populated_before_object_fetch')
            report.update(status='fresh_git_commit_verified', fresh_git_fetch_verified=True,
                          fresh_lfs_cache_empty_before_fetch=True)
            save()
            unique_paths = [row['repository_path'] for row in unique]
            fresh.network('readback_lfs_fetch', ['lfs', 'fetch', '--include=' + ','.join(unique_paths), '--exclude=', remote, commit])
            for index, row in enumerate(unique):
                verify_cache_object(fresh.storage, row)
                report['objects'][index]['downloaded_object_rehashed'] = True
            final_head = normal_head(fresh.network('final_remote_read', ['ls-remote', '--exit-code', remote, BRANCH]))
            report['final_main_sha'] = final_head
            if final_head != commit:
                raise ValueError('main_advanced_during_readback_requires_followup')
            report.update(status='verified_cleanup_pending', full_remote_object_readback_confirmed=True)
            save()
        report.update(status='completed', temporary_repositories_and_lfs_caches_removed=True)
        save()
        return report
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_]{1,100}', str(exc)) else 'native_lfs_transfer_failed'
        report.update(error_code=code, error_type=type(exc).__name__, last_phase=report['status'])
        report['status'] = ('failed_requires_remote_readback' if report['pointer_push_attempted']
                            else 'failed_before_pointer_push')
        try:
            save()
        except Exception:
            pass
        raise NativeLfsFailure(code, report) from None


if __name__ == '__main__':
    raise SystemExit('Library only: requires reviewed exact plan and observed native capability evidence.')
