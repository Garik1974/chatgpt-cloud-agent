"""Passive KLADR listing/DBF facts only. No filesystem, subprocess or execution.

Unknown archive paths and field identifiers are never returned verbatim.
All payload bytes pass through the supplied continuous finite-signature scanner.
An analysis result is not a transfer allowance or a provenance certificate.
"""
from collections import Counter
import datetime
import hashlib
import re
import struct

CHUNK = 1024 * 1024
MAX_MEMBERS = 32
MAX_FIELDS = 32
MAX_ROWS = 30_000_000
MAX_RECORD_BYTES = 4096
MEMBER_NAMES = {'KLADR.DBF', 'STREET.DBF', 'DOMA.DBF', 'SOCRBASE.DBF', 'ALTNAMES.DBF', 'FLAT.DBF'}
SCHEMAS = {
    'STREET.DBF': {'NAME': 40, 'SOCR': 10, 'CODE': 17, 'INDEX': 6, 'GNINMB': 4, 'UNO': 4, 'OCATD': 11},
    'SOCRBASE.DBF': {'LEVEL': 5, 'SCNAME': 10, 'SOCRNAME': 29, 'KOD_T_ST': 3},
    'KLADR.DBF': {'NAME': 40, 'SOCR': 10, 'CODE': 13, 'INDEX': 6, 'GNINMB': 4, 'UNO': 4, 'OCATD': 11, 'STATUS': 1},
    'DOMA.DBF': {'NAME': 40, 'KORP': 10, 'SOCR': 10, 'CODE': 19, 'INDEX': 6, 'GNINMB': 4, 'UNO': 4, 'OCATD': 11},
    'ALTNAMES.DBF': {'OLDCODE': 19, 'NEWCODE': 19, 'LEVEL': 1},
    'FLAT.DBF': {'CODE': 23, 'NAME': 40, 'INDEX': 6, 'GNINMB': 4, 'UNO': 4, 'NP': 4},
}
KNOWN_FIELDS = set().union(*(set(fields) for fields in SCHEMAS.values()))
DIGIT_FIELDS = KNOWN_FIELDS - {'NAME', 'SOCR', 'KORP', 'SCNAME', 'SOCRNAME'}
REQUIRED_CELLS = {
    'KLADR.DBF': {'NAME', 'SOCR', 'CODE'}, 'STREET.DBF': {'NAME', 'SOCR', 'CODE'},
    'DOMA.DBF': {'CODE'}, 'FLAT.DBF': {'CODE'},
    'SOCRBASE.DBF': {'LEVEL', 'SCNAME', 'SOCRNAME', 'KOD_T_ST'},
    'ALTNAMES.DBF': {'OLDCODE', 'NEWCODE', 'LEVEL'},
}
PRIVATE_PARTS = {'credentials', 'secrets', 'cookies', 'sessions', 'private', 'profile', 'profiles',
                 'browser_profile', 'login data', '.git', '.ssh', '.gnupg'}
PUBLIC_TEXT = re.compile(r'''[A-Za-z0-9\u0400-\u052f .,;'"()\[\]/+№#—–\-_]+''')
NUMBER = re.compile(rb'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


class Review(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise Review(code)


def split_lines(raw):
    require(isinstance(raw, bytes) and raw and len(raw) < 2 * CHUNK and b'\0' not in raw,
            'listing_empty_or_invalid_extent')
    require(raw.endswith(b'\n'), 'listing_incomplete_line')
    lines = raw.split(b'\n')[:-1]
    lines = [line[:-1] if line.endswith(b'\r') else line for line in lines]
    require(all(line and b'\r' not in line and not any(value < 32 and value != 9 for value in line)
                and 127 not in line for line in lines), 'listing_control_or_empty_line')
    return lines


def member_name(raw):
    # Exact literal names only: no escape decoding, replacement characters,
    # encoding guessing, glob patterns, option-like prefixes, ADS or traversal.
    require(len(raw) <= 240 and re.fullmatch(rb'[A-Za-z0-9_./-]+', raw), 'non_ascii_or_unsupported_member_name')
    name = raw.decode('ascii')
    directory = name.endswith('/')
    parts = name.rstrip('/').split('/')
    require(parts and all(part and part not in ('.', '..') and not part.startswith(('.', '-'))
                          and part.casefold() not in PRIVATE_PARTS for part in parts),
            'unsafe_or_protected_member_name')
    require(not name.startswith('/'), 'absolute_archive_member')
    return name, directory


def parse_listing(names_raw, details_raw):
    """Parse invariant byte columns; localized date/owner bytes stay private."""
    names, details = split_lines(names_raw), split_lines(details_raw)
    require(1 <= len(names) <= MAX_MEMBERS and len(names) == len(details), 'listing_count_mismatch')
    rows, folded, basenames = [], set(), set()
    nonascii_metadata = 0
    for number, (raw, line) in enumerate(zip(names, details), 1):
        name, slash_directory = member_name(raw)
        require(name.casefold().rstrip('/') not in folded, 'duplicate_or_casefold_member_name')
        folded.add(name.casefold().rstrip('/'))
        require(line.endswith(b' ' + raw), 'verbose_listing_name_mismatch')
        prefix = line[:-(len(raw) + 1)]
        # Regular files/directories only; links, device records, ACL modifiers,
        # unrecognized verbose layouts and extra name decorations fail closed.
        match = re.fullmatch(rb'([-d][rwxstST-]{9})[ \t]+([0-9]{1,10})[ \t]+([^ \t]{1,128})[ \t]+([^ \t]{1,128})[ \t]+([0-9]{1,12})[ \t]+([^\r\n]{6,80})', prefix)
        require(match is not None, 'unsupported_member_type_or_verbose_layout')
        directory = match[1][:1] == b'd'
        require(not slash_directory or directory, 'member_directory_marker_mismatch')
        size = int(match[5])
        require(not directory or size == 0, 'nonempty_directory_member')
        base = name.rstrip('/').rsplit('/', 1)[-1].upper()
        if not directory:
            require(base in MEMBER_NAMES, 'non_dbf_or_unrecognized_reference_member')
            require(base not in basenames, 'duplicate_reference_dataset_member')
            basenames.add(base)
        nonascii_metadata += sum(value >= 128 for value in prefix)
        rows.append({'ordinal': number, 'private_exact_name': name, 'name': None if directory else base,
                     'kind': 'directory' if directory else 'file', 'size_bytes': size})
    file_names = {row['private_exact_name'].casefold() for row in rows if row['kind'] == 'file'}
    for value in folded:
        parts = value.split('/')
        require(not any('/'.join(parts[:n]) in file_names for n in range(1, len(parts))),
                'archive_file_directory_collision')
    require(basenames, 'no_supported_dbf_members')
    return rows, {'member_count': len(rows), 'file_count': len(basenames),
        'directory_count': len(rows) - len(basenames), 'member_names_ascii_exact': True,
        'verbose_metadata_non_ascii_bytes': nonascii_metadata,
        'verbose_metadata_decoding_required': False, 'raw_listing_returned': False,
        'unknown_member_names_returned': False}


class ScannedReader:
    def __init__(self, handle, expected_size, scanner_factory, budget):
        self.handle, self.expected_size, self.budget = handle, expected_size, budget
        self.scanner, self.digest = scanner_factory(), hashlib.sha256()
        self.total, self.eof, self.overrun = 0, False, False

    def read(self, size):
        self.budget.check()
        require(not self.overrun and 0 <= size <= CHUNK, 'invalid_member_read_request')
        raw = self.handle.read(min(size, max(1, self.expected_size - self.total + 1)))
        require(isinstance(raw, bytes), 'binary_member_stream_required')
        if not raw:
            self.eof = True
            return raw
        self.total += len(raw)
        self.budget.add(len(raw))
        self.digest.update(raw); self.scanner.feed(raw)
        if self.total > self.expected_size:
            self.overrun = True
            raise Review('member_length_exceeds_listing')
        return raw

    def exact(self, size, reason):
        require(size <= CHUNK, 'member_read_size_invalid')
        raw = self.read(size)
        require(len(raw) == size, reason)
        return raw

    def metadata(self):
        return {'bytes_scanned': self.total, 'sha256': self.digest.hexdigest(),
                'complete': self.eof and not self.overrun and self.total == self.expected_size,
                'secret_scan_coverage': 'finite_signatures_all_stream_bytes',
                'secret_findings': self.scanner.result(), 'record_values_returned': False}


def inspect_dbf(handle, expected_size, name, scanner_factory, budget):
    require(name in MEMBER_NAMES, 'unsupported_dbf_member')
    reader = ScannedReader(handle, expected_size, scanner_factory, budget)
    result = {'member': name, 'declared_size_bytes': expected_size, 'format': 'dbase_iii',
        'structure_complete': False, 'typed_records_complete': False, 'fields': [], 'findings': [],
        'record_values_returned': False, 'individual_value_hashes_returned': False,
        'transfer_allowance_created': False}
    try:
        parse_dbf(reader, expected_size, name, result)
    except Review as exc:
        result['findings'].append(str(exc))
    # An unsupported but bounded format still receives a continuous full raw
    # scan when possible. This does not turn an unknown schema into approval.
    if not reader.overrun:
        try:
            while reader.read(CHUNK):
                pass
        except Review as exc:
            result['findings'].append(str(exc))
    result['payload'] = reader.metadata()
    if not result['payload']['complete']:
        result['findings'].append('member_payload_scan_incomplete')
    if result['payload']['secret_findings']:
        result['findings'].append('finite_secret_signatures_present')
    result['findings'] = sorted(set(result['findings']))
    result['reference_shape_compatible'] = bool(result['typed_records_complete'] and not result['findings'])
    result['requires_transfer_decision'] = True
    return result


def parse_dbf(reader, expected_size, name, result):
    header = reader.exact(32, 'dbf_header_truncated')
    version, records, header_size, record_size = header[0], *struct.unpack_from('<IHH', header, 4)
    require(version == 3, 'memo_encrypted_or_unsupported_dbf_version')
    require(33 <= header_size <= 4096 and 1 <= record_size <= MAX_RECORD_BYTES
            and records <= MAX_ROWS, 'dbf_dimensions_exceed_supported_limits')
    require(expected_size in (header_size + records * record_size, header_size + records * record_size + 1),
            'dbf_declared_record_extent_mismatch')
    descriptors = reader.exact(header_size - 32, 'dbf_descriptors_truncated')
    result.update(version_byte=3, record_count=records, header_bytes=header_size,
                  record_bytes=record_size, language_driver_id=header[29])
    warnings, private_fields, seen, offset, position = set(), [], set(), 1, 0
    if any(header[12:28]) or header[28] or any(header[30:32]):
        warnings.add('dbf_reserved_or_external_index_metadata_present')
    try:
        datetime.date(1900 + header[1], header[2], header[3])
        result['header_date_valid'] = True
    except ValueError:
        result['header_date_valid'] = False
        warnings.add('dbf_header_date_not_valid')
    while position < len(descriptors) and descriptors[position] != 13:
        require(position + 32 <= len(descriptors) and len(private_fields) < MAX_FIELDS,
                'dbf_field_descriptors_invalid')
        desc = descriptors[position:position + 32]
        ident = desc[:11].split(b'\0', 1)[0]
        require(re.fullmatch(rb'[A-Za-z_][A-Za-z0-9_]{0,10}', ident), 'dbf_field_identifier_unsupported')
        require(not any(desc[len(ident):11]), 'dbf_field_identifier_padding_nonzero')
        field = ident.decode('ascii').upper()
        require(field not in seen, 'dbf_duplicate_field_identifier')
        seen.add(field)
        typ, width, decimals = chr(desc[11]), desc[16], desc[17]
        require(width > 0, 'dbf_zero_width_field')
        if any(desc[18:32]):
            warnings.add('dbf_field_extension_metadata_present')
        if typ not in {'C', 'N', 'F', 'D', 'L'}:
            warnings.add('dbf_unsupported_or_external_field_type')
        if (typ == 'D' and width != 8) or (typ == 'L' and width != 1) or (typ == 'C' and decimals):
            warnings.add('dbf_field_type_dimensions_invalid')
        public = {'name': field if field in KNOWN_FIELDS else 'unrecognized_field_%02d' % (len(private_fields) + 1),
            'name_recognized': field in KNOWN_FIELDS, 'type': typ if typ in {'C','N','F','D','L','M'} else 'unsupported',
            'declared_max_bytes': width, 'decimals': decimals, 'nonempty_cells': 0,
            'observed_max_trimmed_bytes': 0, 'type_or_reference_shape_violations': 0}
        result['fields'].append(public)
        private_fields.append((field, typ, offset, width, decimals, public))
        offset += width; position += 32
    require(private_fields and position < len(descriptors) and descriptors[position] == 13
            and not any(descriptors[position + 1:]) and offset == record_size,
            'dbf_descriptor_terminator_or_record_layout_mismatch')
    observed = {field: width for field, typ, offset, width, decimal, public in private_fields}
    supported = observed == SCHEMAS[name] and all(typ == 'C' and decimal == 0 for field, typ, offset, width, decimal, public in private_fields)
    result['field_schema_matches_policy'] = supported
    result['schema_basis'] = ('exact_prior_reviewed_street_schema' if name == 'STREET.DBF'
        else 'exact_transferred_socrbase_header_schema' if name == 'SOCRBASE.DBF'
        else 'conservative_reference_field_policy_without_external_provenance_claim')
    if not supported:
        warnings.add('dbf_field_schema_not_supported_by_reference_policy')
    encodings = {'cp866', 'cp1251'}
    active = deleted = done = 0
    per_read = max(1, min(8192, CHUNK // record_size))
    while done < records:
        reader.budget.check()
        take = min(per_read, records - done)
        raw = reader.exact(take * record_size, 'dbf_records_truncated')
        flags = raw[::record_size]
        active += flags.count(b' '); deleted += flags.count(b'*')
        if flags.count(b' ') + flags.count(b'*') != take:
            warnings.add('dbf_invalid_record_deletion_flag')
        for start in range(0, len(raw), record_size):
            for field, typ, offset, width, decimal, public in private_fields:
                value = raw[start + offset:start + offset + width].strip(b' \0')
                public['nonempty_cells'] += bool(value)
                public['observed_max_trimmed_bytes'] = max(public['observed_max_trimmed_bytes'], len(value))
                valid = b'\0' not in value
                if supported and field in REQUIRED_CELLS[name] and not value:
                    valid = False
                if value:
                    if typ == 'C' and field in DIGIT_FIELDS:
                        # The independently transferred SOCRBASE byte-exact
                        # evidence contains four signed three-byte codes.
                        valid &= (re.fullmatch(rb'[+-]?[0-9]+', value) is not None
                                  if field == 'KOD_T_ST' else value.isdigit())
                        if field == 'CODE' and supported:
                            valid &= len(value) == width
                    elif typ == 'C':
                        current = set()
                        for encoding in ('cp866', 'cp1251'):
                            try:
                                decoded = value.decode(encoding, 'strict')
                            except UnicodeError:
                                continue
                            if PUBLIC_TEXT.fullmatch(decoded):
                                current.add(encoding)
                        encodings.intersection_update(current)
                        valid &= bool(current)
                    elif typ in {'N', 'F'}:
                        valid &= NUMBER.fullmatch(value) is not None
                    elif typ == 'L':
                        valid &= value in b'TtYyFfNn?'
                    elif typ == 'D':
                        try:
                            valid &= len(value) == 8 and value.isdigit()
                            if valid:
                                datetime.date(int(value[:4]), int(value[4:6]), int(value[6:8]))
                        except ValueError:
                            valid = False
                    else:
                        valid = False
                public['type_or_reference_shape_violations'] += not valid
        done += take
    trailer = reader.read(2)
    require(trailer in (b'', b'\x1a') and reader.read(1) == b'', 'dbf_unexpected_trailing_bytes')
    if any(field['type_or_reference_shape_violations'] for field in result['fields']):
        warnings.add('dbf_cell_type_or_reference_shape_violations')
    if not encodings:
        warnings.add('dbf_no_single_supported_public_text_encoding')
    result.update(active_records=active, deleted_records=deleted, records_parsed=done,
                  structure_complete=True, typed_records_complete=supported and not warnings,
                  compatible_text_encodings=sorted(encodings),
                  encoding_is_provenance_evidence=False)
    result['findings'].extend(sorted(warnings))
