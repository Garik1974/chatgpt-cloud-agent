"""Read-only, metadata-only review of four exact reference datasets and aliases.

This is a Cloud Agent review job, not an exporter. No PHP execution, unserialize,
pickle, eval, project imports, subprocess, network or source write is used.
JOB_ID and INPUT_MANIFEST are supplied by the reviewed queue-job assembler.
"""
from pathlib import Path
from collections import Counter
import csv
import hashlib
import html
import io
import ipaddress
import json
import math
import ntpath
import os
import re
import stat
import time
import urllib.parse

ROOTS = {
    'root1': ('КОД ВС интернет магазин/', r'C:\Users\igor_\Desktop\КОД ВС интернет магазин'),
    'root2': ('интернет-магазин/', r'C:\Users\igor_\Desktop\интернет-магазин'),
}
DATASETS = {
    'dbip_ru': {
        'relative_path': 'www/shop/data/geo/dbip_ru.csv', 'kind': 'csv_dbip_ru',
        'size_bytes': 4528200, 'mtime_ns': '1793005369693940500',
        'sha256': '50358541a5119c55049030c32b141168d275570857fd5309a476fded79a04025',
        'git_blob_sha1': '6979a02ee8701b6904449881b37b17fe43da00ba',
    },
    'settlements': {
        'relative_path': 'www/shop/data/geo/settlements.csv', 'kind': 'csv_settlements',
        'size_bytes': 20262126, 'mtime_ns': '1793005369682402000',
        'sha256': '08de76125811f9cfcf137fceefd2d246b86c56e9ad04f4189ea8b49fd7b3f435',
        'git_blob_sha1': 'ca7357bb636ee7ca7836a34506f47aaf0b6f24af',
    },
    'catalog_json': {
        'relative_path': 'www/uploads/shop/suggest-cats-cache.json', 'kind': 'json_catalog',
        'size_bytes': 3030574, 'mtime_ns': '1793480635460760500',
        'sha256': 'fca354132b29774c3494267b6016a99db8b0c3615b8cab89d554c3f32689a302',
        'git_blob_sha1': '36be13959696a14387dfafad2eab8f1bd60852d7',
    },
    'catalog_serialized': {
        'relative_path': 'www/uploads/shop/suggest-cats-cache.ser', 'kind': 'php_serialized_catalog',
        'size_bytes': 3656007, 'mtime_ns': '1793005370321382800',
        'sha256': 'a8311e3ffa2ad608d28533e6c7e749e9f09026366c62d19f11eb9e0fba91db4e',
        'git_blob_sha1': 'bbbf43ad10f1575ac00e5741964531ee2243d2c4',
    },
}
ALIAS_JOB = '20692d6f26ee4c9f8dcabace0015443e'
ALIAS_EVIDENCE = {
    'alias_catalog_inventory.json': {
        'size_bytes': 694580,
        'sha256': '073e824bea0832046efd1089c62c37f22bf19a9565fae184325fa83328cdcd1b',
        'git_blob_sha1': '3ba30869eb959b711b63ea8e8f6ee07a353d71ff',
        'artifact_path': 'artifacts/' + ALIAS_JOB + '/two_root_inventory/root2/inventory_006.json',
    },
    'alias_geo_inventory.json': {
        'size_bytes': 695037,
        'sha256': '5ea4b76597c22e6939aae62fd0da8a20d4da3cedd0d4e55218592587dd1a4bc4',
        'git_blob_sha1': '432189a749157d2ce070e015f80b5ea9cb26b0b1',
        'artifact_path': 'artifacts/' + ALIAS_JOB + '/two_root_inventory/root2/inventory_013.json',
    },
}

# Every expression has a finite maximum width below TAIL_BYTES. Strong token
# expressions match their minimum distinctive prefix, so a longer token cannot
# evade the scan by crossing a chunk boundary or exceeding an arbitrary cap.
TAIL_BYTES = 4096
SIGNATURES = (
    ('github_token', re.compile(rb'(?<![A-Za-z0-9_])(?:gh[pousr]_[A-Za-z0-9]{30}|github_pat_[A-Za-z0-9_]{40})')),
    ('aws_access_key', re.compile(rb'(?<![A-Za-z0-9_])(?:AKIA|ASIA)[A-Z0-9]{16}')),
    ('openai_key', re.compile(rb'(?<![A-Za-z0-9_])sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{36}')),
    ('slack_token', re.compile(rb'(?<![A-Za-z0-9_])xox[baprs]-[A-Za-z0-9-]{20}')),
    ('private_key', re.compile(rb'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----')),
    ('credential_url', re.compile(rb'(?i)\b[a-z][a-z0-9+.-]{1,20}://[^\s/<>"\']{1,100}:[^\s/<>"\'@]{1,512}@')),
    ('authorization_header', re.compile(rb'(?i)\b(?:authorization|proxy-authorization)[ \t]{0,16}[:=][ \t]{0,16}(?:Bearer|Basic)[ \t]{1,16}[A-Za-z0-9+/_.=-]{8}')),
    ('credential_assignment', re.compile(rb'(?i)\b(?:password|passwd|pwd|api[_-]?key|client[_-]?secret|access[_-]?token|refresh[_-]?token|auth[_-]?token|private[_-]?key)[ \t"\']{0,16}[:=][ \t"\']{0,16}[^\s,;}"\']{3,128}')),
    ('query_credential', re.compile(rb'(?i)[?&](?:password|passwd|pwd|api[_-]?key|access[_-]?token|secret|auth[_-]?token|token|key)=[^&\s<>"\']{1,512}')),
    ('session_cookie_header', re.compile(rb'(?i)\b(?:set-cookie|cookie)[ \t]{0,16}:[ \t]{0,16}[^;\r\n]{1,200}')),
    ('jwt', re.compile(rb'(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,512}\.[A-Za-z0-9_-]{8,1024}\.[A-Za-z0-9_-]{16,512}')),
)
SENSITIVE_NAMES = re.compile(r'(?i)(?:password|passwd|secret|token|credential|cookie|authorization|private.?key|api.?key)')
SETTLEMENT_REQUIRED = {'kladr_code', 'name', 'type', 'region', 'district', 'region_code', 'is_settlement', 'sort'}
SETTLEMENT_OPTIONAL = {
    'postal_code', 'postcode', 'postal_index', 'zip', 'index', 'population',
    'status', 'actual', 'actual_status', 'level', 'is_city', 'is_capital', 'zone',
    'code', 'okato', 'oktmo',
}
CAT_FIELDS = {'name', 'parent', 'url', 'type', 'lc', 'plural', 'bag', 'bagPlural', 'id'}
CAT_TEXT_FIELDS = CAT_FIELDS - {'id'}
STOP_WORDS = {'для', 'и', 'из', 'с', 'на', 'по', 'товары', 'товаров'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_sha(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()


def canonical_hash(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'))


def exact_source(dataset_id, root_id):
    dataset = DATASETS[dataset_id]
    prefix, root = ROOTS[root_id]
    return {
        'dataset_id': dataset_id, 'root_id': root_id, 'kind': dataset['kind'],
        'source_path': ntpath.join(root, *dataset['relative_path'].split('/')),
        'repository_path': prefix + dataset['relative_path'],
        **{key: dataset[key] for key in ('size_bytes', 'mtime_ns', 'sha256', 'git_blob_sha1')},
    }


def no_reparse(path):
    for current in (path, *path.parents):
        meta = current.lstat()
        if stat.S_ISLNK(meta.st_mode) or getattr(meta, 'st_file_attributes', 0) & 0x400:
            raise ValueError('reparse_path_rejected')


def identity(meta):
    return meta.st_size, meta.st_mtime_ns, meta.st_ino, meta.st_dev


def source_checkpoint(row):
    path = Path(row['source_path'])
    no_reparse(path)
    if ntpath.normcase(str(path.resolve(strict=True))) != ntpath.normcase(str(path)):
        raise ValueError('source_canonical_path_changed')
    meta = path.lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_size != row['size_bytes']
            or str(meta.st_mtime_ns) != row['mtime_ns']):
        raise ValueError('source_checkpoint_changed')
    return path, meta


class StreamSignatures:
    """Continuous finite-width signature scan; never retains or emits matches."""
    def __init__(self):
        self.bytes_scanned = 0
        self.tail = b''
        self.counts = Counter()
        self.recent_starts = {name: set() for name, unused in SIGNATURES}

    def feed(self, chunk):
        before = self.bytes_scanned
        combined = self.tail + chunk
        start = before - len(self.tail)
        after = before + len(chunk)
        for name, pattern in SIGNATURES:
            keep = set()
            for match in pattern.finditer(combined):
                absolute = start + match.start()
                if start + match.end() > before and absolute not in self.recent_starts[name]:
                    self.counts[name] += 1
                if absolute >= after - TAIL_BYTES:
                    keep.add(absolute)
            self.recent_starts[name] = keep
        self.bytes_scanned = after
        self.tail = combined[-TAIL_BYTES:]

    def result(self):
        return [{'rule': name, 'count': count} for name, count in sorted(self.counts.items())]


def scan_decoded_string(value, stats):
    # JSON escapes and PHP string lengths are already decoded by data parsers.
    # A further percent/HTML decode covers URL/HTML-encoded credential syntax.
    variants = [value]
    decoded = html.unescape(urllib.parse.unquote(value, encoding='utf-8', errors='strict'))
    if decoded != value:
        variants.append(decoded)
    for text in variants:
        raw = text.encode('utf-8', 'strict')
        for name, pattern in SIGNATURES:
            count = sum(1 for unused in pattern.finditer(raw))
            if count:
                stats['decoded_signature_findings'][name] += count
    stats['decoded_strings_checked'] += 1
    stats['max_string_utf8_bytes'] = max(stats['max_string_utf8_bytes'], len(value.encode('utf-8')))


def public_text(value, *, empty=True, maximum=2048):
    return (isinstance(value, str) and (empty or bool(value))
            and len(value.encode('utf-8')) <= maximum
            and not any(ord(c) < 32 or ord(c) == 127 for c in value)
            and '@' not in value and '://' not in value
            and not re.search(r'(?i)<\?(?:php|=)|<script\b', value))


def integer_text(value, *, maximum=10**15, signed=False):
    pattern = r'-?[0-9]{1,16}' if signed else r'[0-9]{1,16}'
    return bool(re.fullmatch(pattern, value) and abs(int(value)) <= maximum)


def finite_coordinate(value, limit):
    if not re.fullmatch(r'-?(?:[0-9]{1,3})(?:\.[0-9]{1,12})?', value):
        return False
    number = float(value)
    return math.isfinite(number) and -limit <= number <= limit


class HashingReader(io.RawIOBase):
    """Hash exactly the source bytes consumed by the streaming CSV parser."""
    def __init__(self, handle):
        self.handle = handle
        self.digest = hashlib.sha256()
        self.total = 0

    def readable(self):
        return True

    def readinto(self, buffer):
        count = self.handle.readinto(buffer)
        if count:
            self.digest.update(memoryview(buffer)[:count])
            self.total += count
        return count


def inspect_csv(handle, dataset_id, stats):
    binary = HashingReader(handle)
    buffered = io.BufferedReader(binary)
    wrapper = io.TextIOWrapper(buffered, encoding='utf-8-sig', errors='strict', newline='')
    old_limit = csv.field_size_limit(256*1024)
    info = {'format': 'csv', 'encoding': 'utf-8-sig', 'delimiter': ',',
            'all_rows_parsed': False, 'row_values_returned': False,
            'header_present': False, 'record_count': 0, 'data_rows': 0,
            'column_count_histogram': {}, 'sensitive_header_columns': 0}
    stats['structure'] = info
    histogram = Counter()
    schema_errors = Counter()
    header_known = True
    max_lengths = []
    column_types = []
    try:
        reader = csv.reader(wrapper, delimiter=',', quotechar='"', doublequote=True, strict=True)
        first = next(reader, None)
        if first is None:
            raise ValueError('empty_reference_csv')
        if len(first) > 128:
            raise ValueError('csv_header_width_resource_bound')
        if dataset_id == 'settlements':
            info['record_count'] += 1
            histogram[len(first)] += 1
            for cell in first:
                scan_decoded_string(cell, stats)
            info['sensitive_header_columns'] = sum(bool(SENSITIVE_NAMES.search(cell)) for cell in first)
            if (len(first) != 9 or len(set(first)) != 9 or not SETTLEMENT_REQUIRED <= set(first)
                    or not set(first) <= SETTLEMENT_REQUIRED | SETTLEMENT_OPTIONAL):
                info['recognized_public_header_fields'] = sorted(set(first) & (SETTLEMENT_REQUIRED | SETTLEMENT_OPTIONAL))
                schema_errors['settlements_header_not_known_public_schema'] += 1
                header_known = False
            header = first
            info.update(header_present=bool(SETTLEMENT_REQUIRED <= set(first)),
                        schema_name='kladr_settlements_named_reference', required_fields=sorted(SETTLEMENT_REQUIRED))
            if header_known:
                info['field_names'] = header
            elif len(first) == 9 and SETTLEMENT_REQUIRED <= set(first):
                # This has the eight independently documented header names;
                # safe identifier labels are schema metadata, never data rows.
                info['unrecognized_header_identifier_names'] = sorted(name for name in set(first) - SETTLEMENT_REQUIRED
                    if re.fullmatch(r'[a-z][a-z0-9_]{0,31}', name) and not SENSITIVE_NAMES.search(name)
                    and not any(pattern.search(name.encode()) for unused, pattern in SIGNATURES))
            rows = reader
            max_lengths = [0]*9
        else:
            header = ['ip_start', 'ip_end', 'region', 'city', 'latitude', 'longitude']
            allowed_header = [{'ip_start', 'ip_from'}, {'ip_end', 'ip_to'},
                              {'region', 'stateprov', 'state'}, {'city'},
                              {'lat', 'latitude'}, {'lon', 'longitude', 'lng'}]
            if len(first) == 6 and first[0] in allowed_header[0]:
                if any(cell not in allowed for cell, allowed in zip(first, allowed_header)):
                    schema_errors['dbip_csv_header_unknown'] += 1
                info['header_present'] = True
                info['record_count'] += 1
                histogram[6] += 1
                for cell in first:
                    scan_decoded_string(cell, stats)
                rows = reader
            else:
                def first_and_remaining():
                    yield first
                    yield from reader
                rows = first_and_remaining()
            info.update(schema_name='dbip_ru_six_column_ip_city_reference', field_names=header,
                        ipv4_ranges=0, ipv6_ranges=0)
            max_lengths = [0]*6
        column_types = [Counter() for unused in max_lengths]
        for values in rows:
            info['record_count'] += 1
            histogram[len(values)] += 1
            if len(values) > 128:
                raise ValueError('csv_record_width_resource_bound')
            for index, value in enumerate(values):
                scan_decoded_string(value, stats)
                if index < len(max_lengths):
                    max_lengths[index] = max(max_lengths[index], len(value.encode('utf-8')))
                    category = ('empty' if value == '' else 'integer_text' if re.fullmatch(r'-?[0-9]+', value)
                                else 'decimal_text' if re.fullmatch(r'-?[0-9]+\.[0-9]+', value) else 'text')
                    column_types[index][category] += 1
            info['data_rows'] += 1
            if len(values) != len(max_lengths):
                schema_errors['csv_record_width_changed'] += 1
                continue
            if dataset_id == 'dbip_ru':
                try:
                    begin, end = ipaddress.ip_address(values[0]), ipaddress.ip_address(values[1])
                except ValueError:
                    schema_errors['dbip_invalid_ip_address'] += 1
                    begin = end = None
                if begin is not None:
                    if begin.version != end.version or int(begin) > int(end):
                        schema_errors['dbip_invalid_ip_range'] += 1
                    else:
                        info['ipv4_ranges' if begin.version == 4 else 'ipv6_ranges'] += 1
                if (not public_text(values[2], maximum=512) or not public_text(values[3], maximum=512)
                        or not finite_coordinate(values[4], 90) or not finite_coordinate(values[5], 180)):
                    schema_errors['dbip_reference_cell_type_invalid'] += 1
            elif header_known:
                row = dict(zip(header, values))
                if (not re.fullmatch(r'[0-9]{13}', row['kladr_code'])
                        or not re.fullmatch(r'[0-9]{2}', row['region_code'])
                        or row['is_settlement'] not in ('0', '1')
                        or not integer_text(row['sort'], maximum=10**9, signed=True)
                        or not public_text(row['name'], empty=False, maximum=512)
                        or not public_text(row['type'], empty=False, maximum=128)
                        or not public_text(row['region'], maximum=512)
                        or not public_text(row['district'], maximum=1024)):
                    schema_errors['settlements_reference_cell_type_invalid'] += 1
                for key in set(header) - SETTLEMENT_REQUIRED:
                    value = row[key]
                    if key in {'postal_code', 'postcode', 'postal_index', 'zip', 'index'}:
                        valid = value == '' or re.fullmatch(r'[0-9]{6}', value) is not None
                    elif key in {'is_city', 'is_capital'}:
                        valid = value in ('0', '1')
                    else:
                        valid = value == '' or integer_text(value, maximum=10**15)
                    if not valid:
                        schema_errors['settlements_optional_public_field_type_invalid'] += 1
        info['all_rows_parsed'] = True
        info['parsed_source_bytes'] = binary.total
        if binary.total != DATASETS[dataset_id]['size_bytes'] or binary.digest.hexdigest() != DATASETS[dataset_id]['sha256']:
            raise ValueError('csv_parsed_source_bytes_hash_changed')
        info['parsed_source_sha256_verified'] = True
        if dataset_id == 'settlements' and (info['record_count'] != 159927 or info['data_rows'] != 159926):
            schema_errors['settlements_row_count_differs_from_prior_complete_parse'] += 1
        if dataset_id == 'dbip_ru' and (info['data_rows'] != 63111
                or info['ipv4_ranges'] != 52357 or info['ipv6_ranges'] != 10754):
            schema_errors['dbip_row_count_differs_from_project_source_manifest'] += 1
        if schema_errors:
            raise ValueError('reference_csv_schema_or_cell_review_required')
        info['named_public_reference_schema_verified'] = True
        return info
    finally:
        info['column_count_histogram'] = {str(k): v for k, v in sorted(histogram.items())}
        info['schema_issues'] = [{'rule': name, 'count': count} for name, count in sorted(schema_errors.items())]
        info['max_field_utf8_bytes'] = max_lengths
        info['column_observed_lexical_types'] = [dict(sorted(counts.items())) for counts in column_types]
        wrapper.detach().close()
        csv.field_size_limit(old_limit)


def no_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_json_object_key')
        result[key] = value
    return result


def reject_json_constant(unused):
    raise ValueError('nonfinite_json_constant')


class PhpDataParser:
    """PHP serialized DATA grammar only; rejects objects/references/custom data."""
    def __init__(self, raw):
        self.raw, self.offset, self.nodes = raw, 0, 0
        self.types = Counter()

    def take(self, size):
        if size < 0 or self.offset + size > len(self.raw):
            raise ValueError('serialized_data_truncated')
        result = self.raw[self.offset:self.offset+size]
        self.offset += size
        return result

    def expect(self, value):
        if self.take(len(value)) != value:
            raise ValueError('serialized_data_delimiter_invalid')

    def until(self, delimiter, maximum=32):
        end = self.raw.find(delimiter, self.offset, min(len(self.raw), self.offset+maximum+len(delimiter)))
        if end < 0:
            raise ValueError('serialized_scalar_length_invalid')
        result = self.take(end-self.offset)
        self.expect(delimiter)
        return result

    def parse(self, depth=0):
        self.nodes += 1
        if depth > 32 or self.nodes > 1000000:
            raise ValueError('serialized_structure_resource_bound')
        token = self.take(1)
        if token in (b'O', b'C', b'R', b'r', b'E'):
            raise ValueError('serialized_object_reference_or_custom_type_rejected')
        if token == b'N':
            self.expect(b';')
            self.types['null'] += 1
            return None
        if token not in (b'b', b'i', b'd', b's', b'a'):
            raise ValueError('serialized_type_unknown')
        self.expect(b':')
        if token == b'b':
            value = self.until(b';', 1)
            if value not in (b'0', b'1'):
                raise ValueError('serialized_boolean_invalid')
            self.types['boolean'] += 1
            return value == b'1'
        if token == b'i':
            value = self.until(b';', 21)
            if not re.fullmatch(rb'-?[0-9]{1,20}', value):
                raise ValueError('serialized_integer_invalid')
            number = int(value)
            if not -(2**63) <= number < 2**63:
                raise ValueError('serialized_integer_out_of_range')
            self.types['integer'] += 1
            return number
        if token == b'd':
            value = self.until(b';', 64)
            if not re.fullmatch(rb'-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', value):
                raise ValueError('serialized_float_invalid')
            number = float(value)
            if not math.isfinite(number):
                raise ValueError('serialized_float_nonfinite')
            self.types['float'] += 1
            return number
        length = self.until(b':', 9)
        if not re.fullmatch(rb'[0-9]{1,9}', length):
            raise ValueError('serialized_declared_length_invalid')
        count = int(length)
        if token == b's':
            if count > 65536:
                raise ValueError('serialized_string_size_bound')
            self.expect(b'"')
            value = self.take(count).decode('utf-8', 'strict')
            self.expect(b'";')
            self.types['string'] += 1
            return value
        if count > 250000:
            raise ValueError('serialized_array_size_bound')
        self.expect(b'{')
        result = {}
        for unused in range(count):
            key = self.parse(depth+1)
            if type(key) not in (str, int):
                raise ValueError('serialized_array_key_type_invalid')
            if key in result:
                raise ValueError('duplicate_serialized_array_key')
            result[key] = self.parse(depth+1)
        self.expect(b'}')
        self.types['array'] += 1
        return result

    def whole(self):
        value = self.parse()
        if self.offset != len(self.raw):
            raise ValueError('serialized_trailing_data_rejected')
        return value


def walk_data(value, stats, depth=0):
    if depth > 32:
        raise ValueError('data_nesting_bound')
    stats['nodes'] += 1
    if stats['nodes'] > 1000000:
        raise ValueError('data_node_budget')
    stats['max_depth'] = max(stats['max_depth'], depth)
    if isinstance(value, str):
        if len(value.encode('utf-8')) > 65536:
            raise ValueError('data_string_length_bound')
        scan_decoded_string(value, stats)
        stats['node_types']['string'] += 1
    elif isinstance(value, dict):
        stats['node_types']['object_or_map'] += 1
        for key, item in value.items():
            if type(key) not in (str, int):
                raise ValueError('data_key_type_invalid')
            walk_data(key, stats, depth+1)
            walk_data(item, stats, depth+1)
    elif isinstance(value, list):
        stats['node_types']['array'] += 1
        for item in value:
            walk_data(item, stats, depth+1)
    elif value is None:
        stats['node_types']['null'] += 1
    elif type(value) is bool:
        stats['node_types']['boolean'] += 1
    elif type(value) is int:
        stats['node_types']['integer'] += 1
    elif type(value) is float and math.isfinite(value):
        stats['node_types']['float'] += 1
    else:
        raise ValueError('data_scalar_type_unsupported')


def normalized_catalog_name(value):
    value = re.sub(r'[\x00-\x1f\x7f]+', ' ', value).strip().lower().replace('ё', 'е')
    return re.sub(r'\s+', ' ', value)[:80]


def catalog_word_counts(value, weight, counts, *, legacy=False):
    for word in re.split(r'[^a-zа-я0-9\-]+', value):
        if len(word) < 2 or word in STOP_WORDS or (word.isascii() and word.isdigit() and not legacy):
            continue
        key = int(word) if legacy and re.fullmatch(r'(?:0|[1-9][0-9]*)', word) else word
        counts[key] += weight


def public_catalog_url(value):
    if not isinstance(value, str) or not value.startswith('/shop/') or not value.endswith('/') or len(value.encode()) > 2048:
        return False
    decoded = urllib.parse.unquote(value, encoding='utf-8', errors='strict')
    if any(c in decoded for c in '?#!@:') or any(ord(c) < 33 or ord(c) == 127 for c in decoded):
        return False
    parts = decoded.split('/')
    return bool(3 <= len(parts) <= 9 and parts[0] == parts[-1] == ''
                and all(piece and piece not in ('.', '..') for piece in parts[1:-1]))


def inspect_catalog(value, serialized, stats):
    info = {'format': 'php_serialized_data' if serialized else 'json',
            'all_nodes_parsed': True, 'values_returned': False,
            'known_root_fields': sorted(set(value) & {'cats', 'words'}) if isinstance(value, dict) else [],
            'category_rows_checked': 0, 'word_entries_checked': 0}
    stats['structure'] = info
    if not isinstance(value, dict) or set(value) != {'cats', 'words'}:
        raise ValueError('catalog_root_not_exact_public_cats_and_words')
    cats, words = value['cats'], value['words']
    if serialized:
        if not isinstance(cats, dict) or list(cats) != list(range(len(cats))):
            raise ValueError('serialized_catalog_categories_not_sequential_data_array')
        cats = list(cats.values())
    if not isinstance(cats, list) or not 1 <= len(cats) <= 100000 or not isinstance(words, dict):
        raise ValueError('catalog_container_schema_invalid')
    fields_max = {key: 0 for key in sorted(CAT_TEXT_FIELDS)}
    type_counts = Counter()
    expected, legacy_expected = Counter(), Counter()
    seen_ids = set()
    for category in cats:
        if not isinstance(category, dict) or set(category) != CAT_FIELDS:
            raise ValueError('catalog_category_fields_not_exact_public_schema')
        if (type(category['id']) is not int or not 0 < category['id'] < 2**63
                or category['type'] not in ('section', 'kind')):
            raise ValueError('catalog_identifier_or_type_invalid')
        key = (category['type'], category['id'])
        if key in seen_ids:
            raise ValueError('duplicate_catalog_category_identity')
        seen_ids.add(key)
        for field in CAT_TEXT_FIELDS - {'url'}:
            if not public_text(category[field], empty=field not in ('name', 'lc', 'type'), maximum=4096):
                raise ValueError('catalog_public_text_field_invalid')
        if not public_catalog_url(category['url']):
            raise ValueError('catalog_url_not_public_relative_shop_route')
        if (category['lc'] != normalized_catalog_name(category['name'])
                or Counter(category['bag'].split()) != Counter(category['lc'].split())
                or Counter(category['bagPlural'].split()) != Counter(category['plural'].split())):
            raise ValueError('catalog_normalized_fields_not_derived_from_names')
        for field in fields_max:
            fields_max[field] = max(fields_max[field], len(category[field].encode('utf-8')))
        type_counts[category['type']] += 1
        weight = (3 if category['parent'] == '' else 4) if category['type'] == 'section' else 6
        catalog_word_counts(category['lc'], weight, expected)
        catalog_word_counts(category['lc'], weight, legacy_expected, legacy=True)
        if category['type'] == 'kind':
            catalog_word_counts(category['plural'], 2, expected)
            catalog_word_counts(category['plural'], 2, legacy_expected, legacy=True)
        info['category_rows_checked'] += 1
    for word, weight in words.items():
        valid_word = (isinstance(word, str) and re.fullmatch(r'[a-zа-я0-9\-]{2,128}', word) is not None)
        if serialized and type(word) is int:
            valid_word = 0 <= word < 2**63
        if not valid_word or type(weight) is not int or not 0 < weight <= 10**9:
            raise ValueError('catalog_word_or_weight_type_invalid')
        info['word_entries_checked'] += 1
    if dict(words) == dict(expected):
        dictionary_profile = 'current_catalog_only_weights'
    elif serialized and dict(words) == dict(legacy_expected):
        dictionary_profile = 'legacy_catalog_only_weights_including_numeric_words'
    else:
        raise ValueError('catalog_word_dictionary_not_derived_only_from_categories')
    info.update(schema_name='public_catalog_suggestion_cache', category_field_names=sorted(CAT_FIELDS),
                category_type_counts=dict(sorted(type_counts.items())), max_category_field_utf8_bytes=fields_max,
                word_dictionary_profile=dictionary_profile, word_weights_recomputed_from_all_categories=True,
                query_or_telemetry_fields_present=False, named_public_reference_schema_verified=True)
    return info


def safe_error(exc):
    text = str(exc)
    code = text if type(exc) is ValueError and re.fullmatch('[a-z_]{1,100}', text) else 'typed_analysis_failed'
    return {'error_code': code, 'error_type': type(exc).__name__}


def review_source(row):
    result = {**row, 'status': 'review', 'eligible_for_byte_identical_transfer': False,
              'source_modified': False, 'source_values_exported': False,
              'project_code_executed': False, 'hold_reasons': []}
    scan = StreamSignatures()
    stats = {'decoded_signature_findings': Counter(), 'decoded_strings_checked': 0,
             'max_string_utf8_bytes': 0, 'nodes': 0, 'node_types': Counter(), 'max_depth': 0}
    try:
        path, before = source_checkpoint(row)
        with path.open('rb') as handle:
            if identity(os.fstat(handle.fileno())) != identity(before):
                raise ValueError('source_open_race')
            digest = hashlib.sha256()
            blob = hashlib.sha1(b'blob ' + str(row['size_bytes']).encode() + b'\0')
            while True:
                chunk = handle.read(1024*1024)
                if not chunk:
                    break
                if scan.bytes_scanned + len(chunk) > row['size_bytes']:
                    raise ValueError('source_grew_during_hash')
                digest.update(chunk)
                blob.update(chunk)
                scan.feed(chunk)
            if (scan.bytes_scanned != row['size_bytes'] or digest.hexdigest() != row['sha256']
                    or blob.hexdigest() != row['git_blob_sha1']):
                raise ValueError('source_checkpoint_hash_changed')
            if identity(os.fstat(handle.fileno())) != identity(before):
                raise ValueError('source_changed_during_hash')
            result['full_source_hash_verified'] = True
            result['finite_signature_scan_complete'] = True
            handle.seek(0)
            if row['kind'].startswith('csv_'):
                inspect_csv(handle, row['dataset_id'], stats)
            else:
                raw = handle.read(row['size_bytes']+1)
                if len(raw) != row['size_bytes'] or sha(raw) != row['sha256']:
                    raise ValueError('source_changed_before_structural_parse')
                if row['kind'] == 'json_catalog':
                    value = json.loads(raw.decode('utf-8-sig', 'strict'),
                                       object_pairs_hook=no_duplicate_json_keys, parse_constant=reject_json_constant)
                elif row['kind'] == 'php_serialized_catalog':
                    parser = PhpDataParser(raw)
                    value = parser.whole()
                    stats['serialized_data_token_counts'] = dict(sorted(parser.types.items()))
                else:
                    raise ValueError('typed_dataset_kind_unknown')
                walk_data(value, stats)
                inspect_catalog(value, row['kind'] == 'php_serialized_catalog', stats)
            if identity(os.fstat(handle.fileno())) != identity(before):
                raise ValueError('source_changed_during_structural_parse')
        unused_path, after = source_checkpoint(row)
        if identity(after) != identity(before):
            raise ValueError('source_changed_before_review_completion')
        result['source_stability_verified'] = True
        if scan.counts or stats['decoded_signature_findings']:
            result['hold_reasons'].append('finite_signature_secret_candidate')
        else:
            result.update(status='verified_public_reference_structure', eligible_for_byte_identical_transfer=True,
                          approval_basis='exact_pinned_hash_complete_named_schema_and_no_finite_signature_findings')
    except Exception as exc:
        error = safe_error(exc)
        result.update(error)
        result['hold_reasons'].append(error['error_code'])
    result['bytes_scanned'] = scan.bytes_scanned
    result['secret_scan_coverage'] = 'finite_signatures_all_stream_bytes' if scan.bytes_scanned == row['size_bytes'] else 'incomplete'
    result['byte_signature_findings'] = scan.result()
    result['decoded_signature_findings'] = [{'rule': name, 'count': count}
        for name, count in sorted(stats.pop('decoded_signature_findings').items())]
    result['analysis'] = {key: dict(value) if isinstance(value, Counter) else value for key, value in stats.items()}
    if row['root_id'] == 'root2':
        result['alias_inventory_job_id'] = ALIAS_JOB
    return result


def validate_plan(plan, inputs, job_id):
    if (plan.get('schema') != 'online-store-typed-reference-review-plan/v1'
            or plan.get('job_id') != job_id or not re.fullmatch('[a-f0-9]{32}', job_id)
            or plan.get('stream_id') != 'main' or plan.get('target_repository') != 'Garik1974/ONLINE-STORE'
            or plan.get('remote_operations') is not False or plan.get('source_write_operations') is not False):
        raise ValueError('typed_review_plan_identity_invalid')
    expected = [exact_source(dataset, root) for root in ROOTS for dataset in DATASETS]
    if (plan.get('sources') != expected or plan.get('source_record_set_sha256') != canonical_hash(expected)
            or plan.get('source_files') != len(expected)
            or plan.get('source_bytes') != sum(row['size_bytes'] for row in expected)):
        raise ValueError('typed_source_list_not_exact')
    for name, evidence in ALIAS_EVIDENCE.items():
        raw = inputs[name]
        if (len(raw) != evidence['size_bytes'] or sha(raw) != evidence['sha256']
                or git_sha(raw) != evidence['git_blob_sha1']):
            raise ValueError('typed_alias_inventory_artifact_mismatch')
        inventory = json.loads(raw)
        for row in expected:
            belongs = row['root_id'] == 'root2' and (row['kind'].startswith('csv_') == (name == 'alias_geo_inventory.json'))
            if not belongs:
                continue
            matched = [r for r in inventory if r.get('repository_path') == row['repository_path']]
            if (len(matched) != 1 or any(matched[0].get(key) != row[key] for key in
                    ('source_path', 'repository_path', 'size_bytes', 'mtime_ns', 'sha256', 'git_blob_sha1'))
                    or matched[0].get('source_id') != 'root2' or matched[0].get('source_modified') is not False):
                raise ValueError('typed_exact_alias_identity_unconfirmed')
    prior = json.loads(inputs['settlements_prior_review.json'])
    if (sha(inputs['settlements_prior_review.json']) != plan.get('settlements_prior_review_sha256')
            or prior.get('dataset_id') != 'settlements' or prior.get('source_sha256') != DATASETS['settlements']['sha256']
            or prior.get('payload', {}).get('complete') is not True
            or prior.get('payload', {}).get('secret_rules') != []
            or prior.get('structure', {}).get('rows') != 159927
            or prior.get('structure', {}).get('column_count_histogram') != {'9': 159927}):
        raise ValueError('settlements_prior_analysis_identity_invalid')
    return expected


def main():
    started = time.monotonic()
    if (os.name != 'nt' or os.environ.get('CLOUD_AGENT_JOB_ID') != JOB_ID
            or os.environ.get('CLOUD_AGENT_STREAM_ID') != 'main'
            or os.environ.get('CLOUD_AGENT_REPOSITORY') != 'Garik1974/chatgpt-cloud-agent'
            or os.environ.get('CLOUD_AGENT_BRANCH') != 'main'):
        raise ValueError('windows_queue_identity_mismatch')
    input_directory = Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
    inputs = {}
    for entry in INPUT_MANIFEST:
        name = entry['name']
        if name in inputs or Path(name).name != name or '/' in name or '\\' in name:
            raise ValueError('input_name_invalid')
        path = input_directory / name
        no_reparse(path)
        meta = path.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_size != entry['size_bytes'] or meta.st_size > 1024*1024:
            raise ValueError('input_size_invalid')
        raw = path.read_bytes()
        if sha(raw) != entry['sha256']:
            raise ValueError('input_hash_invalid')
        inputs[name] = raw
    required = {'typed_reference_plan.json', 'alias_catalog_inventory.json', 'alias_geo_inventory.json', 'settlements_prior_review.json'}
    if set(inputs) != required:
        raise ValueError('typed_input_manifest_set_not_exact')
    plan = json.loads(inputs['typed_reference_plan.json'])
    rows = validate_plan(plan, inputs, JOB_ID)
    results = [review_source(row) for row in rows]
    approved = [row['repository_path'] for row in results if row['eligible_for_byte_identical_transfer']]
    held = [row['repository_path'] for row in results if not row['eligible_for_byte_identical_transfer']]
    report = {
        'schema': 'online-store-typed-reference-review-result/v1', 'job_id': JOB_ID, 'stream_id': 'main',
        'status': 'completed', 'reviewed_source_files': len(results), 'approved_source_files': len(approved),
        'held_source_files': len(held), 'source_record_set_sha256': plan['source_record_set_sha256'],
        'source_modified': False, 'source_values_exported': False, 'network_operations': 0,
        'project_code_executed': False, 'php_unserialize_used': False,
        'finite_signature_scan_is_not_a_general_proof_against_every_secret_encoding': True,
        'results': results, 'elapsed_seconds': round(time.monotonic()-started, 3),
    }
    summary = {key: value for key, value in report.items() if key != 'results'}
    summary.update(approved_paths=approved, held_paths=held)
    output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    output.mkdir(parents=True, exist_ok=True)
    for name, value in [('typed_reference_review.json', report), ('typed_reference_summary.json', summary)]:
        raw = (json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
        if len(raw) > 100*1024:
            raise ValueError('metadata_output_budget_exceeded')
        target = output / name
        with target.open('xb') as handle:
            handle.write(raw)
        if target.read_bytes() != raw:
            raise ValueError('metadata_output_readback_mismatch')
    print(json.dumps({'status': 'completed', 'reviewed_source_files': len(results),
                      'approved_source_files': len(approved), 'held_source_files': len(held)}), flush=True)


if __name__ == '__main__':
    main()
