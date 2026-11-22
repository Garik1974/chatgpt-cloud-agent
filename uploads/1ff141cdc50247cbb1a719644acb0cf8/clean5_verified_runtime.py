JOB_ID = '49830fdfd957403c9acc40e29cd5e4dd'
MODULE_PINS = {'sanitize_export.py': 'ddb06d1747baba0ba4a3c289742894b2910ae53e5aca40c9b77a0a456ba983ae', 'scan_secrets_v3.py': 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab', 'sanitize_media_extended.py': '62c8d127c13d5f2a0929efc29b6e43f34fb73b05827d78b9c88b0d954f157bfe', 'scoped_scan_driver.py': '84879417ea751984a10f582d20bf8002b4d26cfd60c2a374ffae0c2cc94a5dba', 'additional_telemetry_gate.py': '2bc48b1829170a0b603939e9b608ee29fda5a90775ec5b0609e6c98a3cdc4f53', 'source_verifier.py': '012d85d9ece3fb3e14a194bca29e6b5e1b2633b5c9d8b9ba0aa48b68ae0a9f03', 'root23_role_helper.py': 'b4b05a309d1e02da31debe28b8d9db9e39adf96680f87332574fa22afa0ecf35', 'credential_copy_probe.py': '778cdbecf17f145785757a317358416b46aa43876c7e4cbbbf0522f9e8f12022', 'windows_php_identity.py': '47ae3f8791266f7f55fdeb5bcb3d340a01b792a99528fcc1bf45f7fb8ad3e921'}
INPUT_MANIFEST = [{'name': 'sanitize_export.py', 'size_bytes': 39261, 'sha256': 'ddb06d1747baba0ba4a3c289742894b2910ae53e5aca40c9b77a0a456ba983ae'}, {'name': 'scan_secrets_v3.py', 'size_bytes': 35226, 'sha256': 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab'}, {'name': 'sanitize_media_extended.py', 'size_bytes': 48956, 'sha256': '62c8d127c13d5f2a0929efc29b6e43f34fb73b05827d78b9c88b0d954f157bfe'}, {'name': 'scoped_scan_driver.py', 'size_bytes': 24073, 'sha256': '84879417ea751984a10f582d20bf8002b4d26cfd60c2a374ffae0c2cc94a5dba'}, {'name': 'additional_telemetry_gate.py', 'size_bytes': 8649, 'sha256': '2bc48b1829170a0b603939e9b608ee29fda5a90775ec5b0609e6c98a3cdc4f53'}, {'name': 'source_verifier.py', 'size_bytes': 3842, 'sha256': '012d85d9ece3fb3e14a194bca29e6b5e1b2633b5c9d8b9ba0aa48b68ae0a9f03'}, {'name': 'root23_role_helper.py', 'size_bytes': 27420, 'sha256': 'b4b05a309d1e02da31debe28b8d9db9e39adf96680f87332574fa22afa0ecf35'}, {'name': 'credential_copy_probe.py', 'size_bytes': 15203, 'sha256': '778cdbecf17f145785757a317358416b46aa43876c7e4cbbbf0522f9e8f12022'}, {'name': 'clean5_records.json', 'size_bytes': 8996, 'sha256': '11f747582239856ae7d42f22c121f51752c22578d680b07a95cf59cbf7526300'}, {'name': 'windows_php_identity.py', 'size_bytes': 8986, 'sha256': '47ae3f8791266f7f55fdeb5bcb3d340a01b792a99528fcc1bf45f7fb8ad3e921'}]
RECORD_SET_SHA256 = 'b0d658b601bff704364abdbd8eb75ab7c2a55f48bab9337e23122fbcd9bb5f7a'
EXACT_SPECS = {'e0f0a8c31d4ec9d19aafb1b0c513672a345608b412791fd2cff079f535502a36': {'kind': 'demo_seed', 'size_bytes': 6209, 'alias_count': 2, 'expected_secret_spans': [{'line': 4, 'column': 85, 'literal_length': 24, 'sink': 'pdo', 'argument': 3, 'env_name': 'VS_DB_PASSWORD'}]}, 'd22d8122bc0cca4a006753844a30d178a2e64c75b9f40c5952b410c26f1db1e2': {'kind': 'shop_backup', 'size_bytes': 7214, 'alias_count': 2, 'expected_secret_spans': [{'line': 18, 'column': 28, 'literal_length': 64, 'field_class': 'key', 'env_name': 'VS_BACKUP_SHOP_KEY_01'}, {'line': 19, 'column': 28, 'literal_length': 64, 'field_class': 'key', 'env_name': 'VS_BACKUP_SHOP_KEY_02'}, {'line': 20, 'column': 28, 'literal_length': 64, 'field_class': 'key', 'env_name': 'VS_BACKUP_SHOP_KEY_03'}]}, '7f2ab439287c9f16a0dc21e93b299d7dad100b446fc2458fe8635f42f176c4c9': {'kind': 'admin_shop_backup', 'size_bytes': 7677, 'alias_count': 1, 'expected_secret_spans': [{'line': 26, 'column': None, 'literal_length': 64, 'field_class': 'key', 'env_name': 'VS_ADMIN_BACKUP_KEY_01'}, {'line': 27, 'column': None, 'literal_length': 64, 'field_class': 'key', 'env_name': 'VS_ADMIN_BACKUP_KEY_02'}, {'line': 28, 'column': None, 'literal_length': 64, 'field_class': 'key', 'env_name': 'VS_ADMIN_BACKUP_KEY_03'}]}}
EXPECTED_EXPORTS = {'7f2ab439287c9f16a0dc21e93b299d7dad100b446fc2458fe8635f42f176c4c9': {'export_sha256': 'fc2a2604fb518fee7f0cab3b729357c0d33604027a01e5654e5968378597297e', 'export_git_blob_sha1': 'eb504bebce95e8d34cd93c6a09cce71a11c49dd8', 'export_size_bytes': 8081}, 'd22d8122bc0cca4a006753844a30d178a2e64c75b9f40c5952b410c26f1db1e2': {'export_sha256': '9749c8586759c7951476c6f3ca66ab82f3da0fedcbe8c9e93b76509ac92e3cd7', 'export_git_blob_sha1': '17be3c12ddaf06eb36db79723155954a5e33e076', 'export_size_bytes': 7605}, 'e0f0a8c31d4ec9d19aafb1b0c513672a345608b412791fd2cff079f535502a36': {'export_sha256': 'eb630ee22875107002ad1274782e894d4ad90b5927ca9865a4bdbc098e997c5e', 'export_git_blob_sha1': '92ec264212656f51ada5eacb73d698bd1666e133', 'export_size_bytes': 6359}}
PRIOR_METADATA_SHA256 = 'bf06c3fec463e51c7027f39105278706f6b0af7048b8d90c832650b71bf2524e'
"""Prepare and lint three unique clean copies for five admitted source aliases.

Only metadata goes to CLOUD_AGENT_OUTPUT_DIR. Raw source stays in memory;
temporary cleaned copies are siblings of the output directory and are removed.
No project PHP is executed, no source/config is changed, and no transfer occurs.
"""
import collections
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile

ROOTS = {
    'КОД ВС интернет магазин/': r'C:\Users\igor_\Desktop\КОД ВС интернет магазин',
    'интернет-магазин/': r'C:\Users\igor_\Desktop\интернет-магазин',
    'АДМИНКА интернет магазина/': r'C:\Users\igor_\Desktop\АДМИНКА интернет магазина',
}
PHP_EXE = Path(r'C:\ВикСейл-сервер\php\php.exe')
MAX_SOURCE = 16 * 1024
MAX_OUTPUT = 1024 * 1024


def require(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def namespace(name, raw):
    require(name in MODULE_PINS and sha(raw) == MODULE_PINS[name], 'clean5_helper_pin_changed')
    result = {'__name__': 'clean5_frozen_' + name.replace('.', '_')}
    exec(compile(raw, name, 'exec'), result)
    return result


def identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode, getattr(info, 'st_file_attributes', 0)


def path_key(path):
    return ntpath.normcase(ntpath.normpath(str(path)))


def overlap(left, right):
    a, b = path_key(left), path_key(right)
    return a == b or a.startswith(b.rstrip('\\') + '\\') or b.startswith(a.rstrip('\\') + '\\')


def no_reparse(path):
    for item in (path, *path.parents):
        info = item.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
                'clean5_reparse_path_forbidden')


def check_directory(path):
    require(path.is_absolute() and path.is_dir(), 'clean5_job_directory_invalid')
    no_reparse(path)
    require(path_key(path.resolve(strict=True)) == path_key(path)
            and not any(overlap(path, root) for root in ROOTS.values()), 'clean5_directory_scope_invalid')


def pinned_input(directory, spec):
    require(re.fullmatch(r'[a-z0-9_]+\.(?:py|json)', spec['name']), 'clean5_input_name_invalid')
    path = directory / spec['name']
    no_reparse(path)
    before = path.stat()
    require(stat.S_ISREG(before.st_mode) and before.st_size == spec['size_bytes'] <= 1024 * 1024,
            'clean5_input_size_type_changed')
    with path.open('rb') as handle:
        require(identity(os.fstat(handle.fileno())) == identity(before), 'clean5_input_open_changed')
        raw = handle.read(before.st_size + 1)
        after = os.fstat(handle.fileno())
    require(identity(after) == identity(before) == identity(path.stat())
            and len(raw) == spec['size_bytes'] and sha(raw) == spec['sha256'], 'clean5_input_pin_changed')
    return raw


def read_source(row, scopes, verifier):
    pure = PurePosixPath(row['repository_path'])
    require(str(pure) == row['repository_path'] and not pure.is_absolute()
            and '\\' not in row['repository_path'] and ':' not in row['repository_path']
            and not any(part in {'', '.', '..'} for part in pure.parts), 'clean5_source_relative_path_invalid')
    prefixes = [prefix for prefix in ROOTS if row['repository_path'].startswith(prefix)]
    require(len(prefixes) == 1 and row['sha256'] in EXACT_SPECS, 'clean5_source_admission_invalid')
    prefix = prefixes[0]
    expected = ntpath.join(ROOTS[prefix], *row['repository_path'][len(prefix):].split('/'))
    require(row['source_path'] == expected and row['size_bytes'] == EXACT_SPECS[row['sha256']]['size_bytes']
            and row['size_bytes'] <= MAX_SOURCE, 'clean5_source_mapping_changed')
    scope = scopes[prefix]
    path = verifier['check_source_path'](row, scope)
    info, digest, git, raw = scope['read_source'](path)
    require(raw is not None and (info.st_size, str(info.st_mtime_ns), digest, git)
            == (row['size_bytes'], row['mtime_ns'], row['sha256'], row['git_blob_sha1']), 'clean5_source_identity_changed')
    return identity(info), raw, scope


def frozen_scan(name, raw, scope, modules, extra):
    again, changes, findings, held, allowed = scope['inspect_copy'](name, raw, modules, {})
    findings += extra['scan_client_telemetry_extra'](name, again, modules['BASE'])
    return {'full_findings': findings, 'full_findings_canonical_sha256': sha(canonical(findings)),
            'changes': changes, 'inspected_bytes_unchanged': again == raw,
            'scanner_held': bool(held or any(f.get('severity') in {'block', 'review'} for f in findings)),
            'allowance_applied': allowed, 'all_frozen_gates_repeated': True}


def php_identity(native_guard, identity_checks):
    private_pin, report = native_guard['probe']()
    require(len(identity_checks) < 16, 'clean5_native_identity_report_budget')
    identity_checks.append(report)
    require(private_pin is not None and report['ready_for_native_probe'] is True,
            'clean5_native_identity_not_ready')
    return private_pin


def lint_clean_copy(path, clean, executable_identity, native_guard, identity_checks):
    require(php_identity(native_guard, identity_checks) == executable_identity, 'clean5_php_binary_changed_before_lint')
    no_reparse(path)
    before = path.stat()
    require(stat.S_ISREG(before.st_mode) and path.read_bytes() == clean, 'clean5_private_copy_changed_before_lint')
    child_env = {name: os.environ[name] for name in ('SystemRoot', 'WINDIR', 'TEMP', 'TMP') if name in os.environ}
    completed = subprocess.run([str(PHP_EXE), '-n', '-l', str(path)], stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(path.parent), env=child_env,
        timeout=30, check=False)
    require(identity(path.stat()) == identity(before) and path.read_bytes() == clean,
            'clean5_private_copy_changed_during_lint')
    require(php_identity(native_guard, identity_checks) == executable_identity, 'clean5_php_binary_changed_after_lint')
    stdout_size, stderr_size = len(completed.stdout), len(completed.stderr)
    success_marker = b'No syntax errors detected' in completed.stdout
    syntax_ok = completed.returncode == 0 and success_marker and stderr_size == 0
    result = {'command_kind': 'fixed_native_php_n_l', 'ini_disabled': True,
              'exit_code': completed.returncode, 'syntax_ok': syntax_ok,
              'success_marker_present': success_marker, 'stdout_bytes': stdout_size,
              'stderr_bytes': stderr_size, 'raw_diagnostics_output': False,
              'source_or_clean_payload_output': False, 'project_code_executed': False,
              'clean_file_before_after_equal': True, 'php_binary_before_after_equal': True}
    del completed
    require(stdout_size + stderr_size <= 128 * 1024, 'clean5_native_diagnostic_budget')
    return result


def safe_error(exc):
    code = str(exc) if type(exc) is ValueError and re.fullmatch('[a-z0-9_]{1,120}', str(exc)) else 'clean5_diagnostic_failed'
    return {'error_type': type(exc).__name__, 'error_code': code}


def main():
    require(os.name == 'nt' and os.environ.get('CLOUD_AGENT_JOB_ID') == JOB_ID
            and os.environ.get('CLOUD_AGENT_STREAM_ID') == 'main'
            and os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
            and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'clean5_queue_context_invalid')
    incoming, outgoing = Path(os.environ['CLOUD_AGENT_INPUT_DIR']), Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    for folder in (incoming, outgoing, outgoing.parent):
        check_directory(folder)
    require(not overlap(incoming, outgoing), 'clean5_job_directories_overlap')
    values = {spec['name']: pinned_input(incoming, spec) for spec in INPUT_MANIFEST}
    require(set(values) == set(MODULE_PINS) | {'clean5_records.json'}
            and sum(map(len, values.values())) <= 1024 * 1024, 'clean5_input_scope_invalid')
    records = json.loads(values['clean5_records.json'])
    require(sha(canonical(records)) == RECORD_SET_SHA256 and len(records) == 5
            and len({r['repository_path'] for r in records}) == 5
            and collections.Counter(r['sha256'] for r in records)
                == {digest: spec['alias_count'] for digest, spec in EXACT_SPECS.items()}, 'clean5_exact_record_set_changed')
    loaded = {name: namespace(name, raw) for name, raw in values.items() if name in MODULE_PINS}
    modules = {'BASE': loaded['sanitize_export.py'], 'V3': loaded['scan_secrets_v3.py'],
               'MEDIA': loaded['sanitize_media_extended.py']}
    extra, verifier = loaded['additional_telemetry_gate.py'], loaded['source_verifier.py']
    probe, role = loaded['credential_copy_probe.py'], loaded['root23_role_helper.py']
    scopes = {}
    for prefix, root in ROOTS.items():
        scope = namespace('scoped_scan_driver.py', values['scoped_scan_driver.py'])
        scope['ROOT'], scope['PREFIX'] = Path(root), prefix
        scopes[prefix] = scope
    tests = probe['self_tests'](modules['V3'], role)
    native = {'fixed_previously_successful_path': str(PHP_EXE), 'historical_success_job': '59f18444b76b4c28945c63390051260d',
              'path_discovery_or_download_used': False, 'php_ini_opened': False,
              'source_code_executed': False, 'credential_environment_values_read': False}
    native_guard = loaded['windows_php_identity.py']
    identity_checks = []
    native['identity_checks'] = identity_checks
    native['identity_guard_sha256'] = MODULE_PINS['windows_php_identity.py']
    native['identity_guard_self_tests'] = native_guard['self_test']()
    try:
        executable_identity = php_identity(native_guard, identity_checks)
        native.update(available=True, binary_sha256=executable_identity['sha256'],
                      binary_size_bytes=executable_identity['path_identity']['st_size'])
    except Exception as exc:
        executable_identity = None
        native.update(available=False, **safe_error(exc))
    cached, aliases = {}, []
    with tempfile.TemporaryDirectory(prefix='online_store_clean5_', dir=str(outgoing.parent)) as private_name:
        private = Path(private_name)
        check_directory(private)
        require(not overlap(private, incoming) and not overlap(private, outgoing), 'clean5_private_directory_overlap')
        for index, row in enumerate(records, 1):
            entry = {'source': {k: row[k] for k in ('source_path', 'repository_path', 'size_bytes', 'mtime_ns', 'sha256', 'git_blob_sha1')},
                     'status': 'held', 'source_before_after_verified': False, 'source_files_modified': False,
                     'preserved_original_findings': row['prior_findings'], 'transfer_allowed': False}
            try:
                before, raw, scope = read_source(row, scopes, verifier)
                original = frozen_scan(row['repository_path'], raw, scope, modules, extra)
                entry['original_scan'] = original
                require(original['inspected_bytes_unchanged'] and not original['changes']
                        and original['allowance_applied'] is False,
                        'clean5_original_frozen_scan_changed_bytes_or_allowance')
                require(collections.Counter(canonical(f) for f in original['full_findings'])
                        == collections.Counter(canonical(f) for f in row['prior_findings']), 'clean5_original_findings_changed')
                digest = row['sha256']
                if digest not in cached:
                    clean, transform = probe['transform'](row['repository_path'], raw, EXACT_SPECS[digest],
                        [f for f in original['full_findings'] if f['rule'].startswith('secret.v3.')], modules['V3'], role)
                    cached[digest] = {'clean': clean, 'transform': transform, 'lint': None, 'copy_ordinal': len(cached) + 1}
                clean = cached[digest]['clean']
                require(sha(clean) == cached[digest]['transform']['export_sha256']
                        and blob(clean) == cached[digest]['transform']['export_git_blob_sha1'], 'clean5_cached_copy_changed')
                entry['export_identity'] = {k: cached[digest]['transform'][k]
                    for k in ('export_sha256', 'export_git_blob_sha1', 'export_size_bytes')}
                require(entry['export_identity'] == EXPECTED_EXPORTS[digest]
                        and len(clean) == EXPECTED_EXPORTS[digest]['export_size_bytes'],
                        'clean5_previous_exact_export_pin_changed')
                post = frozen_scan(row['repository_path'], clean, scope, modules, extra)
                entry['post_clean_scan'] = post
                scanned_ok = post['inspected_bytes_unchanged'] and not post['changes'] and not post['scanner_held']
                scanned_ok = scanned_ok and post['allowance_applied'] is False and post['full_findings'] == []
                entry['frozen_post_clean_checks_passed'] = bool(scanned_ok)
                if scanned_ok and cached[digest]['lint'] is None:
                    if executable_identity is None:
                        cached[digest]['lint'] = {'syntax_ok': False, 'reason': 'fixed_native_php_not_available',
                                                  'project_code_executed': False}
                    else:
                        temporary = private / ('clean_%02d.php' % cached[digest]['copy_ordinal'])
                        with temporary.open('xb') as handle:
                            handle.write(clean)
                        no_reparse(temporary)
                        require(temporary.read_bytes() == clean, 'clean5_private_copy_readback_changed')
                        cached[digest]['lint'] = lint_clean_copy(temporary, clean, executable_identity, native_guard, identity_checks)
                entry['native_lint'] = cached[digest]['lint']
                later, later_raw, _ = read_source(row, scopes, verifier)
                require(before == later and raw == later_raw, 'clean5_original_changed_during_analysis')
                entry['source_before_after_verified'] = True
                checks_ok = scanned_ok and cached[digest]['lint'] is not None and cached[digest]['lint']['syntax_ok']
                entry['status'] = 'clean_copy_checks_passed_review_required' if checks_ok else 'held'
            except Exception as exc:
                entry.update(safe_error(exc))
            aliases.append(entry)
            print(json.dumps({'stage': 'clean_copy_metadata', 'checked': index, 'total': 5,
                              'checks_passed': entry['status'] == 'clean_copy_checks_passed_review_required'}, sort_keys=True), flush=True)
        private_path = private
    require(not private_path.exists(), 'clean5_private_copies_not_removed')
    logical = {digest: {'transform': row['transform'], 'native_lint': row['lint']}
               for digest, row in cached.items()}
    passed = sum(row['status'] == 'clean_copy_checks_passed_review_required' for row in aliases)
    report = {'schema': 'online-store-clean5-metadata-result/v2', 'job_id': JOB_ID, 'stream_id': 'main',
        'status': 'completed' if passed == 5 else 'completed_with_holds',
        'admitted_source_paths': 5, 'expected_unique_source_hashes': 3,
        'unique_contents_prepared': len(cached), 'alias_clean_copy_checks_passed': passed,
        'aliases_held': 5 - passed, 'source_path_bytes': sum(r['size_bytes'] for r in records),
        'expected_unique_credential_replacements': 7,
        'unique_credential_replacements_prepared': sum(row['transform']['credential_replacement_count'] for row in cached.values()),
        'source_facts': logical, 'aliases': aliases, 'native_php': native, 'self_tests': tests,
        'previous_metadata_job_id': 'e4721bcef3cd4c599f6810b2d18845a7',
        'previous_metadata_sha256': PRIOR_METADATA_SHA256,
        'previous_exact_export_hashes_required': True,
        'source_files_modified': False, 'protected_configs_opened': False,
        'source_payload_output_to_queue': False, 'clean_payload_output_to_queue': False,
        'original_literal_values_or_individual_hashes_output': False,
        'private_clean_copies_removed': True, 'clean_copies_left_on_disk': False,
        'project_php_executed': False, 'database_accessed': False, 'network_operations': 0,
        'target_written': False, 'automatic_allowance_created': False, 'transfer_allowed': False,
        'original_credentials_never_semantically_cleared': True,
        'role_limit': 'Ordinal environment names identify exact replacement positions in archived backups; production configuration consumers are not opened or proven.',
        'followup_requirement': 'Review exact metadata and approved source-to-clean hashes before any cleaned payload output or transfer. Deterministic regeneration must reproduce these hashes.'}
    encoded = canonical(report) + b'\n'
    require(len(encoded) <= MAX_OUTPUT, 'clean5_report_output_budget')
    path = outgoing / 'clean5_metadata.json'
    with path.open('xb') as handle:
        handle.write(encoded)
    no_reparse(path)
    require(path.read_bytes() == encoded, 'clean5_metadata_output_readback_changed')
    print(json.dumps({'status': report['status'], 'source_paths': 5, 'checks_passed': passed,
                      'source_or_clean_payload_output': False, 'transfer_allowed': False}, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'status': 'failed', **safe_error(exc)}, sort_keys=True))
        raise SystemExit(2)
