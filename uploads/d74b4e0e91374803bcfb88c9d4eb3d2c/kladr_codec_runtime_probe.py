"""Synthetic-only LZMA runtime compatibility probe; no I/O or source bytes."""
import lzma
import struct
import sys
import zlib


def fixtures():
    def prop(number, value):
        assert len(value) < 128
        return bytes((number, len(value))) + value
    names = b'\0' + 'KLADR.DBF\0'.encode('utf-16le')
    source = (b'\x01\x05\x01' + prop(14, b'\x80') + prop(15, b'\x80') + prop(17, names)
              + prop(20, b'\1\0' + b'\0' * 8)
              + prop(21, b'\1\0' + struct.pack('<I', 0x20)) + b'\0\0')
    filters = [{'id': lzma.FILTER_LZMA1, 'dict_size': 4096, 'lc': 3, 'lp': 0, 'pb': 2}]
    props = b'\x5d' + struct.pack('<I', 4096)
    with_marker = lzma.compress(source, format=lzma.FORMAT_RAW, filters=filters)
    # Same fixed, synthetic no-EOPM fixture as the reviewed v2 self-test.
    without_marker = bytes.fromhex('0000817a610877c670030418ced3c3f8f50d4a2b8434a27de9f41f35d010e1d058a1e5365fcaaf863b5c4b0c00')
    return source, filters, props, (('with_end_marker', with_marker), ('without_end_marker', without_marker))


def run_probe(header_parser):
    source, filters, props, cases = fixtures()
    report = {'schema': 'online-store-kladr-codec-runtime-probe/v1',
              'python_version': list(sys.version_info[:3]), 'source_files_opened': 0,
              'source_payloads_exported': False, 'network_operations': 0,
              'transfer_approved': False, 'fixed_fixture_results': [],
              'positive_decoder_cases_passed': 0, 'negative_cases_rejected': 0,
              'all_required_cases_passed': False}
    for label, packed in cases:
        row = {'fixture': label, 'packed_bytes': len(packed), 'declared_bytes': len(source)}
        for mode in ('raw', 'alone_known_size'):
            facts = {'decode_error': False}
            try:
                decoder = (lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=filters)
                           if mode == 'raw' else lzma.LZMADecompressor(
                               format=lzma.FORMAT_ALONE, memlimit=80 * 1024 * 1024))
                encoded = packed if mode == 'raw' else props + struct.pack('<Q', len(source)) + packed
                decoded = decoder.decompress(encoded, max_length=len(source) + 1)
                facts.update(decoded_bytes=len(decoded), decoder_eof=decoder.eof,
                             decoder_needs_input=decoder.needs_input,
                             unused_input_bytes=len(decoder.unused_data), matches_fixture=decoded == source)
            except lzma.LZMAError:
                facts['decode_error'] = True
            row[mode] = facts

        def checked(candidate, declared=None, crc=None):
            expected = len(source) if declared is None else declared
            expected_crc = zlib.crc32(source) & 0xffffffff if crc is None else crc
            value = {'pack_sizes': [len(candidate)], 'sub_sizes': [expected], 'pack_pos': 0,
                     'pack_crcs': [zlib.crc32(candidate) & 0xffffffff], 'sub_crcs': [expected_crc],
                     'folders': [{'coders': [{'id': b'\x03\x01\x01', 'props': props,
                                              'inputs': 1, 'outputs': 1}],
                                  'output_count': 1, 'packed_indices': [0]}]}
            def read_at(position, count):
                if position != 32 or count != len(candidate):
                    raise ValueError('synthetic_read_range_mismatch')
                return candidate
            return header_parser['encoded_header'](value, read_at, 33 + len(candidate), 32 + len(candidate))

        try:
            decoded, facts, extent = checked(packed)
            ok = (decoded == source and facts['decoded_header_crc_verified']
                  and facts['decoder_finished'] and extent == (32, 32 + len(packed)))
            row['selected_decoder'] = {'completed': bool(ok), 'mode': facts['decoder_mode']}
            report['positive_decoder_cases_passed'] += int(bool(ok))
        except (ValueError, lzma.LZMAError):
            row['selected_decoder'] = {'completed': False, 'fixed_error_code': 'synthetic_decode_failed'}
        negatives = (('trailing_input', lambda: checked(packed + b'\0')),
                     ('truncated_input', lambda: checked(packed[:-1])),
                     ('declared_size_too_small', lambda: checked(packed, len(source) - 1)),
                     ('declared_size_too_large', lambda: checked(packed, len(source) + 1)),
                     ('wrong_output_crc', lambda: checked(packed, crc=0)))
        row['negative_cases'] = []
        for negative_name, operation in negatives:
            rejected = False
            try:
                operation()
            except (ValueError, lzma.LZMAError):
                rejected = True
            row['negative_cases'].append({'fixture': negative_name, 'rejected': rejected})
            report['negative_cases_rejected'] += int(rejected)
        report['fixed_fixture_results'].append(row)
    report['all_required_cases_passed'] = (report['positive_decoder_cases_passed'] == 2
                                          and report['negative_cases_rejected'] == 10)
    return report
