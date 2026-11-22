"""Exact transfer of two reviewed KLADR archives through installed Git LFS/GCM.

Library only. The exact two archive paths and all eight evidence artifacts from
job1929d76323e34203b37c4d0c3e88d929 are pinned. Every DBF member was fully
streamed and parsed. The earlier native preflight supplies CLI capability
observations only: its DBF/CSV source reviews are not reused for these archives.

The prior successful native transport is preserved: isolated Git/LFS storage,
source and object hashes, exact pointer commit, complete-tree comparison,
exact-object upload, non-force pointer push, and an independent remote download
and full hash check. Only two literal paths are appended to .gitattributes;
IMPORT_STATUS and every unrelated path remain byte-identical.
No credentials are read by Python and no original source is modified.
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
PINNED_SOURCES = {'kladr_archive': {'dataset_id': 'kladr_archive', 'repository_path': 'КОД ВС интернет магазин/www/shop/data/geo/kladr_base.7z', 'source_path': 'C:\\Users\\igor_\\Desktop\\КОД ВС интернет магазин\\www\\shop\\data\\geo\\kladr_base.7z', 'size_bytes': 62149024, 'mtime_ns': '1793005369624937400', 'sha256': 'aaef1056dd7ec22496100102bfd65b373dd2eadbaedc23b5b7a6e0671014debb', 'git_blob_sha1': '4d8ea1e6ee192765f95e7ff530bb68d2fa921c23'}}
PINNED_ALIASES = {'kladr_archive': {'dataset_id': 'kladr_archive', 'repository_path': 'интернет-магазин/www/shop/data/geo/kladr_base.7z', 'source_path': 'C:\\Users\\igor_\\Desktop\\интернет-магазин\\www\\shop\\data\\geo\\kladr_base.7z', 'size_bytes': 62149024, 'mtime_ns': '1793005369624937400', 'sha256': 'aaef1056dd7ec22496100102bfd65b373dd2eadbaedc23b5b7a6e0671014debb', 'git_blob_sha1': '4d8ea1e6ee192765f95e7ff530bb68d2fa921c23'}}
ARCHIVE_REVIEW_JOB = '1929d76323e34203b37c4d0c3e88d929'
ARCHIVE_REVIEW_SUMMARY_SHA256 = '78d0d42e979387a3320aea361971cbf383cd5faf64fc70c973e3250f2218f027'
ARCHIVE_REVIEW_READER_SHA256 = 'a3ac62fd4cdf619a7c53f71ca3fe5fb42f72020975670ff29afe3603f6416a8e'
ARCHIVE_REVIEW_ARTIFACTS = [{'input_name': 'archive_member_001.json', 'job_id': '1929d76323e34203b37c4d0c3e88d929', 'artifact_path': 'artifacts/1929d76323e34203b37c4d0c3e88d929/archive_member_001.json', 'size_bytes': 1165, 'sha256': 'a349f0f1569e7c40ff012885ccfda779476f65086258397a5280b00641e79de2', 'git_blob_sha1': '58a6ea69b1566e54e386d5d421f114b8307bf332'}, {'input_name': 'archive_member_002.json', 'job_id': '1929d76323e34203b37c4d0c3e88d929', 'artifact_path': 'artifacts/1929d76323e34203b37c4d0c3e88d929/archive_member_002.json', 'size_bytes': 1825, 'sha256': 'e1cf68e35772153793bb2e93ce7bb5f4d80f98f5e73395117dc1c358cb664dc5', 'git_blob_sha1': '371f65ea431d7bcc648e82ddfcb81af81c87aa8b'}, {'input_name': 'archive_member_003.json', 'job_id': '1929d76323e34203b37c4d0c3e88d929', 'artifact_path': 'artifacts/1929d76323e34203b37c4d0c3e88d929/archive_member_003.json', 'size_bytes': 1530, 'sha256': '19fe1b23f57fce4dc81fefc22ae1dadb81baac313fe03e6c441ca0751c8faaea', 'git_blob_sha1': '8bde53c9f7604ea86adff707daacf1bdfd575b8d'}, {'input_name': 'archive_member_004.json', 'job_id': '1929d76323e34203b37c4d0c3e88d929', 'artifact_path': 'artifacts/1929d76323e34203b37c4d0c3e88d929/archive_member_004.json', 'size_bytes': 1822, 'sha256': '8d00aeb406201acc59b8edbce0025ae462d4a811e50b83c1aeb64771646d10cf', 'git_blob_sha1': '4884ea48cef3f269c66c5eb55f24bd81c9ef1f9a'}, {'input_name': 'archive_member_005.json', 'job_id': '1929d76323e34203b37c4d0c3e88d929', 'artifact_path': 'artifacts/1929d76323e34203b37c4d0c3e88d929/archive_member_005.json', 'size_bytes': 1289, 'sha256': 'def5bae745a01567a87b7092ada6c4b23d281b408c727d414e294a8e5e8abe8f', 'git_blob_sha1': 'e66eb1122db8ab781185446f49fda8b419928d56'}, {'input_name': 'archive_member_006.json', 'job_id': '1929d76323e34203b37c4d0c3e88d929', 'artifact_path': 'artifacts/1929d76323e34203b37c4d0c3e88d929/archive_member_006.json', 'size_bytes': 1289, 'sha256': '8db53cc029d68f96fe6ce7f9b100a101cf343ea6cf8b6b921713de58da38aa2b', 'git_blob_sha1': 'a0c4e093210e247ce4eede25dfe06362f744d0e3'}, {'input_name': 'archive_member_007.json', 'job_id': '1929d76323e34203b37c4d0c3e88d929', 'artifact_path': 'artifacts/1929d76323e34203b37c4d0c3e88d929/archive_member_007.json', 'size_bytes': 1693, 'sha256': 'd02f5c7366e1f5e1099cd0c4bfabe27a72474414c8fe7837000e6b36903eff6a', 'git_blob_sha1': '260f54a01b0a2c5021d9386e0e1dec7347a35a9c'}, {'input_name': 'archive_payload_summary.json', 'job_id': '1929d76323e34203b37c4d0c3e88d929', 'artifact_path': 'artifacts/1929d76323e34203b37c4d0c3e88d929/archive_payload_summary.json', 'size_bytes': 14072, 'sha256': '78d0d42e979387a3320aea361971cbf383cd5faf64fc70c973e3250f2218f027', 'git_blob_sha1': 'aeb4affce9d4d6417171192511a898112155f3be'}]
ARCHIVE_MEMBER_PINS = [{'name': 'ALTNAMES.DBF', 'size_bytes': 15938050, 'sha256': '02e61d4937c25e4df9515621f94e9bcf319cce15de2f73d91f77603a82351882', 'record_count': 398448}, {'name': 'DOMA.DBF', 'size_bytes': 447720395, 'sha256': '7a752a2fb58f96f13b0bf25e0dd904c3b78b91d57d2e16adb053f55ab6aa296a', 'record_count': 4264001}, {'name': 'FLAT.DBF', 'size_bytes': 308, 'sha256': 'd73133b6a6fdfee4c8834d27ec7d5c6bee163a3fd997c70ffc1abf4ae7f1f270', 'record_count': 1}, {'name': 'KLADR.DBF', 'size_bytes': 33990500, 'sha256': '82eff5477fbf1fca0a81980647ff19a5f472640a62efb43f83b99b1d01078e53', 'record_count': 377669}, {'name': 'NAMEMAP.DBF', 'size_bytes': 849858, 'sha256': 'abccfcade2ac568a8acbdfda5e78f38911f4c927a12196e352f3a1890dc790a5', 'record_count': 2672}, {'name': 'SOCRBASE.DBF', 'size_bytes': 11202, 'sha256': '0a16924b033ef1bb099533af852a2b78c3152d33c21e1e2172936a327b5ab0cf', 'record_count': 230}, {'name': 'STREET.DBF', 'size_bytes': 185414544, 'sha256': '276ff2c0475713e5c54b9bef7549d41421cdcb79cb39084963c48066aeadb57c', 'record_count': 1993702}]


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


def validate_archive_review(plan, archive_review_bytes, sources):
    """Validate the new archive review; old DBF/CSV source reviews are not used."""
    if (plan.get('archive_review_job_id') != ARCHIVE_REVIEW_JOB
            or plan.get('archive_review_artifacts') != ARCHIVE_REVIEW_ARTIFACTS
            or plan.get('archive_review_summary_sha256') != ARCHIVE_REVIEW_SUMMARY_SHA256
            or not isinstance(archive_review_bytes, dict)
            or set(archive_review_bytes) != {r['input_name'] for r in ARCHIVE_REVIEW_ARTIFACTS}):
        raise ValueError('archive_review_input_set_or_provenance_not_exact')
    decoded = {}
    for evidence in ARCHIVE_REVIEW_ARTIFACTS:
        raw = archive_review_bytes[evidence['input_name']]
        if (not isinstance(raw, bytes) or len(raw) != evidence['size_bytes']
                or sha(raw) != evidence['sha256'] or git_sha(raw) != evidence['git_blob_sha1']):
            raise ValueError('archive_review_artifact_identity_mismatch')
        decoded[evidence['input_name']] = json.loads(raw)
    review = decoded['archive_payload_summary.json']
    if (review.get('schema') != 'online-store-archive-full-payload-review/v1'
            or review.get('job_id') != ARCHIVE_REVIEW_JOB or review.get('stream_id') != 'main'
            or review.get('status') != 'completed' or review.get('review_required') is not False
            or review.get('source_paths_verified') != 2
            or review.get('all_aliases_exact_hash_identity') is not True
            or review.get('full_regular_member_count') != 7
            or review.get('expanded_bytes_scanned') != 683924857
            or review.get('native_reader_sha256') != ARCHIVE_REVIEW_READER_SHA256
            or any(review.get(k) is not False for k in ('source_files_modified', 'filesystem_extraction',
                'row_values_output', 'source_or_member_payloads_exported', 'target_written', 'native_raw_output_exported'))
            or review.get('network_operations') != 0):
        raise ValueError('completed_exact_archive_payload_review_required')
    identity_rows = review.get('source_before_after')
    if (not isinstance(identity_rows, list) or len(identity_rows) != 2
            or {r.get('repository_path') for r in identity_rows} != {r['repository_path'] for r in sources}):
        raise ValueError('archive_alias_review_set_mismatch')
    for source in sources:
        matched = [r for r in identity_rows if r.get('repository_path') == source['repository_path']]
        if (len(matched) != 1 or matched[0].get('sevenzip_signature_verified') is not True
                or any(matched[0].get(k) != source[k] for k in
                       ('repository_path', 'size_bytes', 'mtime_ns', 'sha256', 'git_blob_sha1'))):
            raise ValueError('archive_alias_exact_review_hash_not_confirmed')
    members = review.get('members')
    if (not isinstance(members, list) or len(members) != 7
            or [r.get('name') for r in members] != [r['name'] for r in ARCHIVE_MEMBER_PINS]):
        raise ValueError('archive_member_set_not_exact')
    for index, (member, pin) in enumerate(zip(members, ARCHIVE_MEMBER_PINS), 1):
        structure, payload = member.get('structure', {}), member.get('payload', {})
        if member != decoded['archive_member_' + str(index).zfill(3) + '.json']:
            raise ValueError('archive_individual_and_summary_evidence_disagree')
        if (member.get('name') != pin['name'] or member.get('size_bytes') != pin['size_bytes']
                or member.get('kind') != 'regular_file' or member.get('all_records_parsed') is not True
                or member.get('review_required') is not False
                or payload.get('complete') is not True or payload.get('bytes_scanned') != pin['size_bytes']
                or payload.get('sha256') != pin['sha256'] or payload.get('secret_rules') != []
                or payload.get('secret_scan_coverage') != 'finite_signatures_all_stream_bytes'
                or structure.get('format') != 'dbase_iii' or structure.get('version_byte') != 3
                or structure.get('record_count') != pin['record_count']
                or structure.get('active_records') + structure.get('deleted_records') != pin['record_count']
                or structure.get('nonempty_sensitive_cells') != 0 or structure.get('warnings') != []
                or structure.get('review_required') is not False
                or structure.get('values_returned') is not False
                or structure.get('value_hashes_returned') is not False):
            raise ValueError('archive_full_dbf_record_or_secret_scan_not_confirmed')
        fields = structure.get('fields')
        if (not isinstance(fields, list) or not fields
                or any(f.get('type') != 'C' or f.get('sensitive') is not False
                       or type(f.get('width')) is not int or f['width'] < 1
                       or f.get('decimals') != 0 for f in fields)
                or structure.get('header_bytes') + structure.get('record_count') * structure.get('record_bytes') + 1 != pin['size_bytes']
                or sum(f['width'] for f in fields) + 1 != structure.get('record_bytes')):
            raise ValueError('archive_public_reference_dbf_structure_not_confirmed')
    if sum(m['size_bytes'] for m in members) != review['expanded_bytes_scanned']:
        raise ValueError('archive_full_payload_byte_total_mismatch')


def validate_inputs(plan, auth_bytes, capabilities_bytes, job_id, archive_review_bytes=None):
    """Pure checks: archive evidence, exact source set, native capabilities only."""
    if (not isinstance(plan, dict) or not re.fullmatch('[a-f0-9]{32}', job_id or '')
            or plan.get('schema') != 'online-store-archive-native-lfs-transfer-plan/v1'
            or plan.get('job_id') != job_id or plan.get('stream_id') != 'main'
            or plan.get('queue_repository') != 'Garik1974/chatgpt-cloud-agent'
            or plan.get('queue_branch') != 'main'
            or plan.get('target_repository') != TARGET or plan.get('target_branch') != 'main'):
        raise ValueError('publication_identity_invalid')
    if not is_hash(plan.get('expected_main_sha'), 40):
        raise ValueError('target_head_pin_invalid')
    sources = plan.get('sources')
    if not isinstance(sources, list) or len(sources) != 2 or any(not isinstance(row, dict) for row in sources):
        raise ValueError('exact_archive_pair_required')
    allowed = {row['repository_path']: row for row in [*PINNED_SOURCES.values(), *PINNED_ALIASES.values()]}
    paths = [row.get('repository_path') for row in sources]
    if len(set(paths)) != 2 or set(paths) != set(allowed):
        raise ValueError('archive_source_set_invalid')
    for row in sources:
        if row != allowed[row['repository_path']]:
            raise ValueError('archive_source_identity_not_exactly_reviewed')
        quoted_path(row['repository_path'])
    unique = unique_objects(sources)
    if (plan.get('source_record_set_sha256') != record_set_sha(sources)
            or type(plan.get('source_files')) is not int or plan['source_files'] != 2
            or type(plan.get('source_bytes')) is not int or plan['source_bytes'] != 124298048
            or type(plan.get('object_files')) is not int or plan['object_files'] != 1
            or type(plan.get('object_bytes')) is not int or plan['object_bytes'] != 62149024
            or len(unique) != 1):
        raise ValueError('archive_source_manifest_pin_invalid')
    validate_archive_review(plan, archive_review_bytes, sources)
    old_git = plan.get('expected_old_attributes_git_sha')
    old_sha = plan.get('expected_old_attributes_sha256')
    if (old_git is None) != (old_sha is None) or (old_git is not None and
            (not is_hash(old_git, 40) or not is_hash(old_sha, 64))):
        raise ValueError('old_attributes_pin_invalid')
    if not is_hash(plan.get('new_attributes_sha256'), 64):
        raise ValueError('new_attributes_pin_invalid')
    base_count = plan.get('expected_base_file_count')
    result_count = plan.get('expected_result_file_count')
    if (type(base_count) is not int or base_count < 1 or type(result_count) is not int
            or result_count != base_count + len(sources) + int(old_git is None)):
        raise ValueError('tree_counts_invalid')
    timeout = plan.get('operation_timeout_seconds')
    if type(timeout) is not int or not 60 <= timeout <= 1800:
        raise ValueError('operation_timeout_invalid')
    message = plan.get('commit_message')
    if (not isinstance(message, str) or not message.strip() or '\0' in message
            or len(message.encode('utf-8')) > 1024):
        raise ValueError('commit_message_invalid')
    if (not isinstance(auth_bytes, bytes) or len(auth_bytes) > MAX_METADATA
            or sha(auth_bytes) != AUTH_SHA256 or plan.get('auth_proof_sha256') != AUTH_SHA256
            or plan.get('auth_job_id') != AUTH_JOB):
        raise ValueError('auth_proof_pin_invalid')
    auth = json.loads(auth_bytes)
    if (auth.get('schema') != 'online-store-gcm-browser-login/v1'
            or auth.get('job_id') != AUTH_JOB or auth.get('repository') != TARGET
            or auth.get('branch') != 'main' or auth.get('account') != 'Garik1974'
            or auth.get('repository_read_confirmed') is not True
            or auth.get('outcome') != 'github_https_read_confirmed'
            or auth.get('login', {}).get('exit_code') != 0
            or auth.get('https_verification', {}).get('exit_code') != 0):
        raise ValueError('successful_native_gcm_auth_required')
    if (not isinstance(capabilities_bytes, bytes) or len(capabilities_bytes) > MAX_METADATA
            or sha(capabilities_bytes) != CAPABILITIES_SHA256
            or plan.get('capabilities_sha256') != CAPABILITIES_SHA256
            or plan.get('capabilities_job_id') != PREFLIGHT_JOB):
        raise ValueError('observed_capabilities_pin_invalid')
    preflight = json.loads(capabilities_bytes)
    if (preflight.get('schema') != 'online-store-large-lfs-preflight-result/v1'
            or preflight.get('job_id') != PREFLIGHT_JOB or preflight.get('stream_id') != 'main'
            or preflight.get('status') != 'completed' or preflight.get('lfs_cli_ready') is not True
            or preflight.get('failed_datasets') != []
            or preflight.get('git_lfs', {}).get('all_requested_help_recognized') is not True):
        raise ValueError('completed_observed_preflight_required')
    commands = preflight['git_lfs'].get('commands', {})
    for name in ('version', 'clean', 'push', 'fetch'):
        item = commands.get(name, {})
        if item.get('recognized') is not True or item.get('exit_code') != 0:
            raise ValueError('observed_native_command_missing')
        if name != 'version' and not is_hash(item.get('help_sha256'), 64):
            raise ValueError('observed_help_identity_missing')
    version = commands['version'].get('version')
    if not isinstance(version, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9._-]+)?', version):
        raise ValueError('observed_native_version_invalid')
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


def transfer_lfs(plan, auth_proof_bytes, capabilities_bytes, archive_review_bytes=None, checkpoint=None):
    """Return metadata only; raise NativeLfsFailure with safe phase/report.

    The caller pins current HEAD/base count, archive review and capability bytes,
    and exact old/new .gitattributes hashes. IMPORT_STATUS.md remains unchanged
    in this commit; only a successful full readback may justify its later update.
    """
    report = {
        'schema': 'online-store-archive-native-lfs-transfer-result/v1', 'status': 'not_started',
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
                                             os.environ.get('CLOUD_AGENT_JOB_ID', ''), archive_review_bytes)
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
                      lfs_version=commands['version']['version'],
                      archive_payload_review_job_id=ARCHIVE_REVIEW_JOB,
                      archive_payload_summary_sha256=ARCHIVE_REVIEW_SUMMARY_SHA256,
                      old_dataset_reviews_used_for_archive=False)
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
                    'content_review_basis': 'exact_archive_bytes_fully_streamed_and_all_dbf_members_parsed'}
                source_result.update(archive_payload_review_job_id=ARCHIVE_REVIEW_JOB,
                    archive_payload_summary_sha256=ARCHIVE_REVIEW_SUMMARY_SHA256,
                    archive_regular_members_fully_reviewed=7,
                    expanded_bytes_fully_reviewed=683924857,
                    inventory_large_file_hold_resolved_by_exact_archive_review=True,
                    source_review_is_from_archive_payload_job=True)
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
