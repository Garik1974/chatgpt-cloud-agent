"""Narrow identity probe for the one previously admitted native PHP executable.

No path discovery, configuration/environment inspection, source-file reads or
execution occur here. All metadata stays private except fixed field labels,
booleans, mode masks, size and whole-executable SHA-256. The only accepted
path/fd difference is CPython Windows' documented filename-derived 0111 bits.
Path-to-path and fd-to-fd identities remain exact, including full mode and file
attributes. Other differences reject execution and remain visible as labels.
"""
import hashlib
import ntpath
import os
from pathlib import Path
import re
import stat
import sys

PHP_PATH = Path(r'C:\ВикСейл-сервер\php\php.exe')
MAX_BINARY_BYTES = 64 * 1024 * 1024
FIELDS = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_mode', 'st_file_attributes')
MODE_DERIVATION_SOURCE = 'https://mail.python.org/pipermail/python-checkins/2023-March/181840.html'


def require(ok, code):
    if not ok:
        raise ValueError(code)


def key(path):
    return ntpath.normcase(ntpath.normpath(str(path)))


def identity(info):
    return {name: getattr(info, name, None) for name in FIELDS}


def changed_fields(left, right):
    return [name for name in FIELDS if left.get(name) != right.get(name)]


def cross_identity(path_info, fd_info, windows_cpython):
    differences = changed_fields(path_info, fd_info)
    p, f = path_info['st_mode'], fd_info['st_mode']
    masks_valid = type(p) is int and type(f) is int
    regular = masks_valid and stat.S_ISREG(p) and stat.S_ISREG(f)
    attribute_types = type(path_info['st_file_attributes']) is int and type(fd_info['st_file_attributes']) is int
    no_reparse_bits = attribute_types and not ((path_info['st_file_attributes'] | fd_info['st_file_attributes']) & 0x400)
    derived = (windows_cpython and regular and differences == ['st_mode']
               and p ^ f == 0o111 and p == f | 0o111)
    return {'changed_field_labels': differences, 'critical_fields_equal': not any(n != 'st_mode' for n in differences),
        'path_mode_mask': p if masks_valid else None, 'fd_mode_mask': f if masks_valid else None,
        'mode_xor_mask': p ^ f if masks_valid else None,
        'both_regular_files': bool(regular), 'file_attribute_fields_present': attribute_types,
        'no_reparse_attribute_bits': bool(no_reparse_bits),
        'documented_filename_execute_bits_only': bool(derived),
        'exact_full_identity_equal': not differences,
        'compatible': bool(regular and no_reparse_bits and (not differences or derived))}


def no_reparse(path):
    for current in (path, *path.parents):
        info = current.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
                'php_binary_reparse_path_forbidden')


def hash_handle(handle, expected_size):
    digest, total = hashlib.sha256(), 0
    while True:
        block = handle.read(min(1024 * 1024, expected_size - total + 1))
        if not block:
            break
        total += len(block)
        require(total <= expected_size <= MAX_BINARY_BYTES, 'php_binary_read_size_changed')
        digest.update(block)
    require(total == expected_size, 'php_binary_short_read')
    return digest.hexdigest()


def safe_error(exc):
    message = str(exc)
    return {'error_type': type(exc).__name__ if type(exc).__name__ in {
        'ValueError', 'OSError', 'PermissionError', 'FileNotFoundError', 'RuntimeError'} else 'OtherError',
        'error_code': message if type(exc) is ValueError and re.fullmatch('[a-z0-9_]{1,120}', message)
                      else 'php_binary_probe_failed'}


def probe():
    """Return a private exact pin and safe diagnostics; never execute PHP."""
    result = {'schema': 'online-store-fixed-php-identity/v1', 'fixed_path': str(PHP_PATH),
        'python_version': list(sys.version_info[:3]), 'cpython_runtime': sys.implementation.name == 'cpython',
        'windows_runtime': os.name == 'nt', 'ready_for_native_probe': False,
        'source_or_config_files_read': False, 'environment_values_read': False,
        'path_discovery_used': False, 'binary_executed_by_identity_probe': False,
        'mode_derivation_primary_source': MODE_DERIVATION_SOURCE}
    private_pin = None
    try:
        require(os.name == 'nt' and sys.implementation.name == 'cpython', 'php_binary_runtime_not_windows_cpython')
        no_reparse(PHP_PATH)
        result['canonical_before_equals_fixed_path'] = key(PHP_PATH.resolve(strict=True)) == key(PHP_PATH)
        require(result['canonical_before_equals_fixed_path'], 'php_binary_noncanonical_path')
        before = identity(PHP_PATH.stat())
        require(stat.S_ISREG(before['st_mode']) and 0 < before['st_size'] <= MAX_BINARY_BYTES,
                'php_binary_size_or_type_invalid')
        result['binary_size_bytes'] = before['st_size']
        with PHP_PATH.open('rb') as handle:
            opened = identity(os.fstat(handle.fileno()))
            result['path_to_fd_before'] = cross_identity(before, opened, True)
            require(stat.S_ISREG(opened['st_mode']) and opened['st_size'] == before['st_size'],
                    'php_binary_open_type_or_size_changed')
            # An unexplained cross-API identity is enough to hold. Do not read
            # bytes through a descriptor not yet bound to the admitted path.
            require(result['path_to_fd_before']['compatible'],
                    'php_binary_cross_identity_difference_unexplained_before_read')
            first_hash = hash_handle(handle, before['st_size'])
            after_first = identity(os.fstat(handle.fileno()))
            handle.seek(0)
            second_hash = hash_handle(handle, before['st_size'])
            after_second = identity(os.fstat(handle.fileno()))
        no_reparse(PHP_PATH)
        after = identity(PHP_PATH.stat())
        result['canonical_after_equals_fixed_path'] = key(PHP_PATH.resolve(strict=True)) == key(PHP_PATH)
        result['path_to_path_changed_field_labels'] = changed_fields(before, after)
        result['fd_after_first_read_changed_field_labels'] = changed_fields(opened, after_first)
        result['fd_after_second_read_changed_field_labels'] = changed_fields(opened, after_second)
        result['path_to_fd_after'] = cross_identity(after, after_second, True)
        result['whole_binary_sha256_first'] = first_hash
        result['whole_binary_sha256_second'] = second_hash
        result['two_bounded_hash_reads_equal'] = first_hash == second_hash
        require(result['canonical_after_equals_fixed_path'] and before == after,
                'php_binary_path_identity_changed')
        require(opened == after_first == after_second, 'php_binary_fd_identity_changed')
        require(first_hash == second_hash, 'php_binary_hash_readback_changed')
        require(result['path_to_fd_before']['compatible'] and result['path_to_fd_after']['compatible'],
                'php_binary_cross_identity_difference_unexplained')
        private_pin = {'path_identity': before, 'fd_identity': opened, 'sha256': first_hash}
        result['ready_for_native_probe'] = True
        result['accepted_identity_policy'] = ('exact' if before == opened else
            'only_documented_cpython_windows_filename_execute_bits')
    except Exception as exc:
        result.update(safe_error(exc))
    return private_pin, result


def self_test():
    base = {'st_dev': 1, 'st_ino': 2, 'st_size': 100, 'st_mtime_ns': 300,
            'st_mode': stat.S_IFREG | 0o666, 'st_file_attributes': 32}
    path = {**base, 'st_mode': base['st_mode'] | 0o111}
    require(cross_identity(base, base, True)['compatible'], 'php_identity_fixture_exact')
    require(cross_identity(path, base, True)['compatible'], 'php_identity_fixture_documented_mode')
    require(not cross_identity(path, base, False)['compatible'], 'php_identity_fixture_platform_guard')
    count = 3
    for field in ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_file_attributes'):
        changed = {**base, field: base[field] + 1}
        require(not cross_identity(path, changed, True)['compatible'], 'php_identity_fixture_critical_delta')
        count += 1
    for mode in (base['st_mode'] | 0o001, base['st_mode'] ^ 0o200, stat.S_IFDIR | 0o777):
        require(not cross_identity({**path, 'st_mode': mode}, base, True)['compatible'], 'php_identity_fixture_other_mode')
        count += 1
    require(not cross_identity({**base, 'st_file_attributes': 0x400},
                               {**base, 'st_file_attributes': 0x400}, True)['compatible'],
            'php_identity_fixture_reparse')
    count += 1
    require(not cross_identity({**base, 'st_file_attributes': None},
                               {**base, 'st_file_attributes': None}, True)['compatible'],
            'php_identity_fixture_missing_attributes')
    count += 1
    return {'cases': count, 'passed': True, 'synthetic_only': True,
            'critical_identity_differences_never_accepted': True}
