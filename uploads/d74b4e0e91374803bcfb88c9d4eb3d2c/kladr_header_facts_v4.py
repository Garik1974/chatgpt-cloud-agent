"""Bounded passive 7z header and listing facts; no I/O or project execution.

Only caller-supplied immutable archive reads are used. Header decompression is
bounded to 2 MiB and a 64 MiB codec dictionary. No member payload is decompressed.
Unknown names/property values/codecs stay private and remain review findings.
"""
from collections import Counter
import lzma
import re
import struct
import zlib

MAX_HEADER = 2*1024*1024
MAX_DICTIONARY = 64*1024*1024
MAX_FILES = 32
MAX_STREAMS = 128
KNOWN_DBF = frozenset({'KLADR.DBF','STREET.DBF','DOMA.DBF','SOCRBASE.DBF','ALTNAMES.DBF','FLAT.DBF'})
EXTENSIONS = frozenset({'dbf','dbt','fpt','cdx','ntx','idx','txt','csv','xml','json','md','pdf',
    'html','htm','ini','inf','dat','bak','zip','7z','exe','dll','bat','cmd','ps1','js','php'})
DOCUMENT_STEMS = frozenset({'README','READ_ME','READ-ME','LICENSE','LICENCE','COPYING','NOTICE','VERSION','CHANGES'})
PROPERTIES = {14:'empty_stream',15:'empty_file',16:'anti_item',17:'name',18:'creation_time',
              19:'access_time',20:'modification_time',21:'windows_attributes',22:'comment',
              24:'start_position',25:'dummy_padding'}
CODECS = {b'\0':'copy',b'\x03\x01\x01':'lzma1',b'\x21':'lzma2',b'\x03\x03\x01\x03':'x86',
          b'\x03':'delta',b'\x03\x04\x01':'ppmd',b'\x06\xf1\x07\x01':'aes256'}


def require(condition,code):
    if not condition:
        raise ValueError(code)


class Reader:
    def __init__(self,raw):
        require(isinstance(raw,bytes) and len(raw) <= MAX_HEADER,'header_reader_extent_invalid')
        self.raw,self.pos = raw,0

    def take(self,count):
        require(type(count) is int and 0 <= count <= len(self.raw)-self.pos,'header_truncated_or_extent_invalid')
        value = self.raw[self.pos:self.pos+count]
        self.pos += count
        return value

    def byte(self):
        return self.take(1)[0]

    def peek(self):
        return self.raw[self.pos] if self.pos < len(self.raw) else None

    def uint(self):
        first,value,mask = self.byte(),0,0x80
        for shift in range(8):
            if not first & mask:
                return value | ((first & (mask-1)) << (8*shift))
            value |= self.byte() << (8*shift)
            mask >>= 1
        return value

    def end(self):
        require(self.pos == len(self.raw),'header_trailing_bytes')


def flags(reader,count):
    require(0 <= count <= MAX_STREAMS,'bit_vector_count_invalid')
    raw = reader.take((count+7)//8)
    if count % 8:
        require(raw[-1] & ((1 << (8-count%8))-1) == 0,'bit_vector_padding_nonzero')
    return [bool(raw[i//8] & (0x80 >> (i%8))) for i in range(count)]


def defined(reader,count):
    all_defined = reader.byte()
    require(all_defined in (0,1),'all_defined_flag_invalid')
    return [True]*count if all_defined else flags(reader,count)


def digests(reader,count):
    present = defined(reader,count)
    return [struct.unpack('<I',reader.take(4))[0] if value else None for value in present]


def folder(reader):
    count = reader.uint()
    require(1 <= count <= 4,'coder_count_unsupported')
    coders,in_owner,out_owner = [],[],[]
    for index in range(count):
        flag = reader.byte()
        require(flag & 0xc0 == 0 and 1 <= flag & 15 <= 8,'coder_flags_unsupported')
        method = reader.take(flag & 15)
        inputs,outputs = (reader.uint(),reader.uint()) if flag & 0x10 else (1,1)
        require(1 <= inputs <= 4 and 1 <= outputs <= 4,'coder_stream_count_unsupported')
        props_length = reader.uint() if flag & 0x20 else 0
        require(props_length <= 64,'coder_properties_too_large')
        props = reader.take(props_length)
        coders.append({'id':method,'inputs':inputs,'outputs':outputs,'props':props})
        in_owner.extend([index]*inputs); out_owner.extend([index]*outputs)
    binding_count = len(out_owner)-1
    require(0 <= binding_count < len(in_owner),'folder_binding_count_invalid')
    bindings,used_in,used_out,edges = [],set(),set(),set()
    for unused in range(binding_count):
        left,right = reader.uint(),reader.uint()
        require(left < len(in_owner) and right < len(out_owner) and left not in used_in and right not in used_out,
                'folder_binding_invalid')
        used_in.add(left); used_out.add(right); bindings.append((left,right))
        edges.add((out_owner[right],in_owner[left]))
    visiting,visited = set(),set()
    def visit(node):
        require(node not in visiting,'folder_coder_cycle')
        if node in visited:
            return
        visiting.add(node)
        for first,last in edges:
            if first == node:
                visit(last)
        visiting.remove(node); visited.add(node)
    for node in range(count):
        visit(node)
    packed_count = len(in_owner)-binding_count
    require(1 <= packed_count <= MAX_STREAMS,'folder_packed_count_invalid')
    packed = [reader.uint() for unused in range(packed_count)] if packed_count > 1 else [
        next(index for index in range(len(in_owner)) if index not in used_in)]
    require(len(set(packed)) == packed_count and set(packed) == set(range(len(in_owner)))-used_in,
            'folder_packed_indices_invalid')
    final = list(set(range(len(out_owner)))-used_out)
    require(len(final) == 1,'folder_final_output_invalid')
    return {'coders':coders,'packed_indices':packed,'output_count':len(out_owner),'final_output':final[0]}


def streams(reader):
    result = {'pack_pos':0,'pack_sizes':[],'pack_crcs':[],'folders':[],'sub_sizes':[],'sub_crcs':[]}
    if reader.peek() == 6:
        reader.byte()
        result['pack_pos'] = reader.uint()
        count = reader.uint()
        require(1 <= count <= MAX_STREAMS and reader.byte() == 9,'pack_info_shape_unsupported')
        result['pack_sizes'] = [reader.uint() for unused in range(count)]
        require(all(value > 0 for value in result['pack_sizes']),'pack_size_invalid')
        result['pack_crcs'] = digests(reader,count) if reader.peek() == 10 and reader.byte() == 10 else [None]*count
        require(reader.byte() == 0,'pack_info_property_unsupported')
    if reader.peek() == 7:
        reader.byte()
        require(reader.byte() == 11,'unpack_info_folder_missing')
        count = reader.uint()
        require(1 <= count <= MAX_FILES and reader.byte() == 0,'external_or_excess_folders_unsupported')
        result['folders'] = [folder(reader) for unused in range(count)]
        require(reader.byte() == 12,'folder_unpack_sizes_missing')
        for item in result['folders']:
            item['unpack_sizes'] = [reader.uint() for unused in range(item['output_count'])]
            item['total'] = item['unpack_sizes'][item['final_output']]
            require(item['total'] <= 2*1024**3,'declared_folder_output_too_large')
        crcs = digests(reader,count) if reader.peek() == 10 and reader.byte() == 10 else [None]*count
        for item,crc in zip(result['folders'],crcs):
            item['crc'] = crc
        require(reader.byte() == 0,'unpack_info_property_unsupported')
    require(bool(result['pack_sizes']) == bool(result['folders']),'stream_pack_folder_presence_mismatch')
    require(sum(len(item['packed_indices']) for item in result['folders']) == len(result['pack_sizes']),
            'stream_pack_folder_count_mismatch')
    subcounts = [1]*len(result['folders'])
    sub_sizes = [[item['total']] for item in result['folders']]
    sub_crcs = [[item['crc']] for item in result['folders']]
    if reader.peek() == 8:
        reader.byte()
        if reader.peek() == 13:
            reader.byte()
            subcounts = [reader.uint() for unused in result['folders']]
            require(sum(subcounts) <= MAX_STREAMS,'substream_count_exceeded')
        sub_sizes = []
        has_sizes = reader.peek() == 9
        if has_sizes:
            reader.byte()
        for item,count in zip(result['folders'],subcounts):
            require(count <= 1 or has_sizes,'substream_sizes_missing')
            sizes = [reader.uint() for unused in range(max(0,count-1))]
            require(sum(sizes) <= item['total'],'substream_sizes_exceed_folder')
            if count:
                sizes.append(item['total']-sum(sizes))
            else:
                require(item['total'] == 0,'nonempty_folder_without_substreams')
            sub_sizes.append(sizes)
        digest_count = sum(0 if count == 1 and item['crc'] is not None else count
                           for item,count in zip(result['folders'],subcounts))
        provided = digests(reader,digest_count) if reader.peek() == 10 and reader.byte() == 10 else [None]*digest_count
        cursor,sub_crcs = 0,[]
        for item,count in zip(result['folders'],subcounts):
            if count == 1 and item['crc'] is not None:
                sub_crcs.append([item['crc']])
            else:
                sub_crcs.append(provided[cursor:cursor+count]); cursor += count
        require(reader.byte() == 0,'substreams_property_unsupported')
    require(reader.byte() == 0,'streams_property_unsupported')
    result['sub_sizes'] = [value for values in sub_sizes for value in values]
    result['sub_crcs'] = [value for values in sub_crcs for value in values]
    return result


def stream_facts(value):
    return {'packed_streams':len(value['pack_sizes']),'folders':len(value['folders']),
            'unpacked_streams':len(value['sub_sizes']),
            'codec_classes':dict(Counter(CODECS.get(coder['id'],'unknown_codec') for item in value['folders'] for coder in item['coders'])),
            'packed_crc_fields':sum(v is not None for v in value['pack_crcs']),
            'unpacked_crc_fields':sum(v is not None for v in value['sub_crcs'])}


def encoded_header(value,read_at,archive_size,header_offset,diagnostics=None):
    require(len(value['pack_sizes']) == len(value['folders']) == len(value['sub_sizes']) == 1,
            'complex_encoded_header_unsupported')
    item = value['folders'][0]
    require(len(item['coders']) == 1 and item['output_count'] == 1 and len(item['packed_indices']) == 1,
            'encoded_header_coder_chain_unsupported')
    coder = item['coders'][0]
    size,unpack = value['pack_sizes'][0],value['sub_sizes'][0]
    offset = 32+value['pack_pos']
    require(0 < size <= MAX_HEADER and 0 < unpack <= MAX_HEADER and offset >= 32
            and offset+size <= header_offset <= archive_size,'encoded_header_extent_invalid')
    packed = read_at(offset,size)
    require(len(packed) == size,'encoded_header_read_incomplete')
    if value['pack_crcs'][0] is not None:
        require(zlib.crc32(packed) & 0xffffffff == value['pack_crcs'][0],'encoded_pack_crc_mismatch')
    label = CODECS.get(coder['id'],'unknown_codec')
    require(coder['inputs'] == coder['outputs'] == 1,'encoded_header_stream_count_unsupported')
    props = coder['props']
    eof,decoder_mode = True,'copy'
    probe = diagnostics if diagnostics is not None else {}
    probe.update(codec=label,packed_header_bytes=size,declared_decoded_header_bytes=unpack)
    if label == 'copy':
        require(not props,'copy_coder_properties_unsupported')
        decoded = packed
    else:
        if label == 'lzma1':
            require(len(props) == 5 and props[0] < 9*5*5,'lzma1_properties_invalid')
            lc,rest = props[0]%9,props[0]//9
            lp,pb = rest%5,rest//5
            dictionary = max(4096,struct.unpack('<I',props[1:])[0])
            require(lc+lp <= 4 and pb <= 4 and dictionary <= MAX_DICTIONARY,'lzma1_decoder_bounds_unsupported')
            filters = [{'id':lzma.FILTER_LZMA1,'dict_size':dictionary,'lc':lc,'lp':lp,'pb':pb}]
        elif label == 'lzma2':
            require(len(props) == 1 and props[0] <= 40,'lzma2_properties_invalid')
            dictionary = 0xffffffff if props[0] == 40 else (2 | (props[0] & 1)) << (props[0]//2+11)
            require(dictionary <= MAX_DICTIONARY,'lzma2_decoder_bounds_unsupported')
            filters = [{'id':lzma.FILTER_LZMA2,'dict_size':dictionary}]
        else:
            raise ValueError('encoded_header_codec_unsupported')
        if label == 'lzma1':
            # A 7z LZMA1 stream may use the declared size without an EOPM.
            # RAW LZMA1 requires an EOPM. Prefer a complete RAW result;
            # otherwise supply the exact declared size through ALONE.
            # Both paths undergo the same strict completion checks.
            legacy = lzma.LZMADecompressor(format=lzma.FORMAT_RAW,filters=filters)
            legacy_facts = {'decode_error':False}
            legacy_output = b''
            try:
                legacy_output = legacy.decompress(packed,max_length=unpack+1)
                legacy_facts.update(decoded_bytes=len(legacy_output),decoder_eof=legacy.eof,
                    decoder_needs_input=legacy.needs_input,unused_input_bytes=len(legacy.unused_data))
            except lzma.LZMAError:
                legacy_facts['decode_error'] = True
            probe['legacy_raw_observation'] = legacy_facts
            if not legacy_facts['decode_error'] and legacy.eof:
                # RAW LZMA1 requires an end marker. Use its completed result
                # directly: older ALONE decoders reject an end marker when
                # an exact output size is supplied. Common strict checks below
                # still require exact size, no unused bytes, EOF and CRC.
                decoder_mode = 'raw_lzma1_end_marker'
                decoder,decoded,encoded = legacy,legacy_output,None
            else:
                # A size-delimited LZMA1 stream can omit its end marker.
                # ALONE supplies that validated size to the native decoder;
                # an incomplete RAW result is never itself accepted.
                del legacy,legacy_output
                decoder_mode = 'lzma_alone_exact_declared_size'
                decoder = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE,
                                               memlimit=MAX_DICTIONARY+16*1024*1024)
                encoded = props+struct.pack('<Q',unpack)+packed
        else:
            decoder_mode = 'raw_lzma2'
            decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW,filters=filters)
            encoded = packed
        probe.update(decoder_mode=decoder_mode,decode_error=False)
        if encoded is not None:
            try:
                decoded = decoder.decompress(encoded,max_length=unpack+1)
            except lzma.LZMAError:
                probe['decode_error'] = True
                raise ValueError('encoded_header_decoder_rejected_stream') from None
        eof = decoder.eof
        probe.update(decoded_bytes=len(decoded),decoder_eof=eof,
            decoder_needs_input=decoder.needs_input,unused_input_bytes=len(decoder.unused_data))
        require(len(decoded) == unpack,'decoded_header_size_mismatch')
        require(not decoder.unused_data,'decoded_header_trailing_packed_bytes')
        require(eof,'encoded_header_not_consumed')
    require(len(decoded) == unpack,'decoded_header_size_mismatch')
    require(value['sub_crcs'][0] is not None,'encoded_header_crc_required')
    require(zlib.crc32(decoded) & 0xffffffff == value['sub_crcs'][0],'decoded_header_crc_mismatch')
    return decoded,{'codec':label,'packed_header_bytes':size,'decoded_header_bytes':len(decoded),
                    'decoded_header_crc_verified':True,'decoder_finished':eof,'decoder_mode':decoder_mode,
                    'end_marker_presence_inferred':False,
                    'dictionary_limit_bytes':MAX_DICTIONARY},(offset,offset+size)


def name_facts(raw):
    # Fixed labels only. Neither an unknown stem nor its hash is returned.
    ascii_only = all(value < 128 for value in raw)
    text = raw.decode('ascii') if ascii_only else ''
    base = text.rstrip('/').rsplit('/',1)[-1] if ascii_only else ''
    stem,dot,extension = base.rpartition('.')
    if not dot:
        stem,extension = base,''
    upper = base.upper()
    if upper in KNOWN_DBF:
        category = 'known_reference_dbf'
    elif stem.upper() in DOCUMENT_STEMS:
        category = 'fixed_documentation_stem'
    elif ascii_only and re.fullmatch('[A-Z][A-Z0-9_-]{0,63}',stem):
        category = 'uppercase_ascii_identifier'
    elif ascii_only and re.fullmatch('[a-z][a-z0-9_-]{0,63}',stem):
        category = 'lowercase_ascii_identifier'
    elif ascii_only and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}',stem):
        category = 'mixed_case_ascii_identifier'
    elif ascii_only:
        category = 'other_ascii_name'
    else:
        category = 'non_ascii_name'
    sensitive = bool(re.search(r'(?i)pass(?:word|wd)?|secret|token|credential|cookie|session|private|api.?key',text))
    return {'name_class':category,'known_dataset':upper if upper in KNOWN_DBF else None,
            'extension_class':extension.lower() if extension.lower() in EXTENSIONS else 'none' if not extension else 'other',
            'name_bytes':len(raw),'path_components':raw.rstrip(b'/').count(b'/')+1,
            'ascii_only':ascii_only,'sensitive_name_family_present':sensitive,
            'name_or_individual_name_hash_returned':False}


def listing_metadata(names_raw,details_raw,old_parser):
    names,details = old_parser['split_lines'](names_raw),old_parser['split_lines'](details_raw)
    require(1 <= len(names) <= MAX_FILES and len(names) == len(details),'listing_count_mismatch')
    private,records,seen,issues = [],[],set(),set()
    nonascii = 0
    for index,(raw,line) in enumerate(zip(names,details),1):
        safe = True
        try:
            name,slash_directory = old_parser['member_name'](raw)
        except ValueError:
            safe,name,slash_directory = False,None,raw.endswith(b'/')
            issues.add('unsafe_or_unsupported_member_name')
        folded = raw.lower().rstrip(b'/')
        if folded in seen:
            issues.add('duplicate_or_casefold_member_name')
        seen.add(folded)
        matched = None
        if line.endswith(b' '+raw):
            prefix = line[:-(len(raw)+1)]
            matched = re.fullmatch(rb'([-dbclps][rwxstST-]{9})[ \t]+([0-9]{1,10})[ \t]+([^ \t]{1,128})[ \t]+([^ \t]{1,128})[ \t]+([0-9]{1,12})[ \t]+([^\r\n]{6,80})',prefix)
            nonascii += sum(value >= 128 for value in prefix)
        if matched is None:
            kind,size = 'unparsed_special_or_decorated_entry',None
            issues.add('unsupported_member_type_or_verbose_layout')
        else:
            kind = {b'-':'file',b'd':'directory',b'b':'block_device',b'c':'character_device',
                    b'l':'link',b'p':'fifo',b's':'socket'}[matched[1][:1]]
            size = int(matched[5])
            if kind not in {'file','directory'}:
                issues.add('special_member_type_requires_review')
            if slash_directory and kind != 'directory' or kind == 'directory' and size != 0:
                issues.add('directory_marker_or_size_mismatch')
        fact = name_facts(raw)
        if kind == 'file' and fact['name_class'] != 'known_reference_dbf':
            issues.add('unknown_reference_member_requires_separate_review')
        if fact['sensitive_name_family_present']:
            issues.add('sensitive_member_name_requires_review')
        records.append({'ordinal':index,'type_class':kind,'size_bytes':size,
                        'safe_literal_path':safe,**fact})
        private.append({'raw_name':raw,'name':name,'kind':kind,'size_bytes':size})
    file_names = {row['raw_name'].lower() for row in private if row['kind'] == 'file'}
    for value in seen:
        pieces = value.split(b'/')
        if any(b'/'.join(pieces[:i]) in file_names for i in range(1,len(pieces))):
            issues.add('file_directory_collision')
    return private,{'member_count':len(records),'member_records':records,
        'type_counts':dict(Counter(row['type_class'] for row in records)),
        'extension_counts':dict(Counter(row['extension_class'] for row in records)),
        'verbose_metadata_non_ascii_bytes':nonascii,'findings':sorted(issues),
        'raw_listing_returned':False,'unknown_member_names_returned':False,'transfer_approved':False}


def file_properties(reader,scan_text,diagnostics=None):
    count = reader.uint()
    require(0 < count <= MAX_FILES,'file_count_invalid')
    properties,records = {},[]
    trace = {'file_count':count,'records':[],'sequence_complete':False,
             'property_limit':32,'raw_property_values_returned':False}
    if diagnostics is not None:
        diagnostics.update(trace)
        trace = diagnostics
    while True:
        prop = reader.byte()
        if prop == 0:
            trace['sequence_complete'] = True
            break
        size = reader.uint()
        item = {'ordinal':len(records)+1,'property_id':prop,'size_bytes':size}
        if len(records) >= 32:
            trace['rejected_property'] = item
            raise ValueError('duplicate_or_excess_file_properties')
        trace['records'].append(item)
        # Official 7-Zip SkipToAligned emits kDummy repeatedly, before names
        # and aligned numeric vectors. ReadHeader checks every dummy byte is
        # zero. Only that padding ID is repeatable; other duplicate controls
        # and the total 32-record budget remain in force.
        require(prop == 25 or prop not in properties,'duplicate_or_excess_file_properties')
        raw = reader.take(size)
        if prop == 25:
            item['all_bytes_zero'] = not any(raw)
            require(item['all_bytes_zero'],'dummy_padding_nonzero')
        else:
            properties[prop] = raw
        records.append((prop,raw))
    result = {'file_count':count,'property_classes':[], 'opaque_property_count':0,
              'external_property_count':0,'time_values_count':0,'attribute_values_count':0,
              'dummy_padding_bytes':0,'names_decoded_count':0,'metadata_values_returned':False}
    names = None
    empty = [False]*count
    if 14 in properties:
        value = Reader(properties[14]); empty = flags(value,count); value.end()
    empty_count = sum(empty)
    empty_files,anti = [False]*empty_count,[False]*empty_count
    for prop,target in ((15,'empty'),(16,'anti')):
        if prop in properties:
            value = Reader(properties[prop]); vector = flags(value,empty_count); value.end()
            if target == 'empty':
                empty_files = vector
            else:
                anti = vector
    result['anti_items_count'] = sum(anti)
    for prop,raw in sorted(records,key=lambda item:item[0]):
        result['property_classes'].append({'class':PROPERTIES.get(prop,'unknown_file_property'),'bytes':len(raw)})
        if prop in {14,15,16}:
            continue
        value = Reader(raw)
        if prop == 17:
            external = value.byte()
            require(external in (0,1),'name_external_flag_invalid')
            if external:
                value.uint(); value.end(); result['external_property_count'] += 1
                continue
            data = value.take(len(value.raw)-value.pos)
            require(len(data)%2 == 0,'name_utf16_extent_invalid')
            decoded = data.decode('utf-16le','strict')
            require(decoded.endswith('\0'),'name_terminator_missing')
            names = decoded[:-1].split('\0')
            require(len(names) == count and all(0 < len(name) <= 240 for name in names),'name_count_or_length_invalid')
            for name in names:
                scan_text(name)
            result['names_decoded_count'] = len(names)
        elif prop in {18,19,20,21}:
            present = defined(value,count)
            external = value.byte()
            require(external in (0,1),'numeric_external_flag_invalid')
            if external:
                value.uint(); value.end(); result['external_property_count'] += 1
                continue
            width = 4 if prop == 21 else 8
            value.take(width*sum(present)); value.end()
            if prop == 21:
                result['attribute_values_count'] += sum(present)
            elif prop in {18,19,20}:
                result['time_values_count'] += sum(present)
        elif prop == 24:
            # Start-position semantics are not part of the reviewed decoder.
            # Keep the fixed label and extent, but never claim its value clear.
            result['opaque_property_count'] += 1
        elif prop == 25:
            result['dummy_padding_bytes'] += len(raw)
        else:
            result['opaque_property_count'] += 1
    files = []
    empty_index = 0
    for index,is_empty in enumerate(empty):
        if is_empty:
            kind = 'file' if empty_files[empty_index] else 'directory'
            is_anti = anti[empty_index]; empty_index += 1
        else:
            kind,is_anti = 'file',False
        files.append({'name':names[index] if names is not None else None,'kind':kind,
                      'empty_stream':is_empty,'anti':is_anti})
    return files,result


def codec_properties_known(value):
    for item in value['folders']:
        for coder in item['coders']:
            label,props = CODECS.get(coder['id'],'unknown_codec'),coder['props']
            if label == 'copy':
                if props:
                    return False
            elif label == 'lzma1':
                if len(props) != 5 or props[0] >= 9*5*5:
                    return False
            elif label == 'lzma2':
                if len(props) != 1 or props[0] > 40:
                    return False
            elif label == 'delta':
                if len(props) != 1:
                    return False
            elif label == 'x86':
                if len(props) not in (0,4):
                    return False
            else:
                return False
    return True


def analyze_headers(read_at,archive_size,private_listing,scan_bytes,scan_text,budget_check,decoder_diagnostics=None,
                    file_property_diagnostics=None):
    result = {'format':'7z','container_metadata_structurally_complete':False,
        'member_payloads_reviewed':False,'raw_metadata_values_returned':False,'findings':[]}
    budget_check()
    header = read_at(0,32)
    require(len(header) == 32 and header[:6] == b"7z\xbc\xaf\x27\x1c" and header[6:8] == b'\0\4',
            'sevenzip_signature_or_version_invalid')
    start_crc = struct.unpack_from('<I',header,8)[0]
    offset,length,next_crc = struct.unpack_from('<QQI',header,12)
    require(zlib.crc32(header[12:]) & 0xffffffff == start_crc,'start_header_crc_mismatch')
    offset += 32
    require(0 < length <= MAX_HEADER and offset+length == archive_size,'next_header_extent_invalid')
    raw = read_at(offset,length)
    require(len(raw) == length and zlib.crc32(raw) & 0xffffffff == next_crc,'next_header_crc_mismatch')
    scan_bytes(header); scan_bytes(raw)
    ranges = [(0,32),(offset,archive_size)]
    result.update(start_header_crc_verified=True,next_header_crc_verified=True,next_header_bytes=length)
    if raw[0] == 23:
        reader = Reader(raw[1:])
        encoded = streams(reader); reader.end()
        raw,encoded_facts,encoded_range = encoded_header(encoded,read_at,archive_size,offset,decoder_diagnostics)
        scan_bytes(raw); ranges.append(encoded_range)
        result['encoded_header'] = encoded_facts
    require(raw and raw[0] == 1,'decoded_header_type_unsupported')
    reader = Reader(raw[1:])
    main = {'pack_pos':0,'pack_sizes':[],'pack_crcs':[],'folders':[],'sub_sizes':[],'sub_crcs':[]}
    file_rows,file_facts = None,None
    archive_properties,additional = [],None
    previous = 1
    while True:
        budget_check()
        section = reader.byte()
        if section == 0:
            break
        require(section in {2,3,4,5} and section > previous,'header_section_order_or_type_unsupported')
        previous = section
        if section == 2:
            while True:
                prop = reader.byte()
                if prop == 0:
                    break
                require(len(archive_properties) < 32,'archive_property_count_exceeded')
                value = reader.take(reader.uint())
                archive_properties.append({'class':'archive_comment' if prop == 22 else 'other_archive_property',
                                           'bytes':len(value)})
        elif section == 3:
            additional = streams(reader)
        elif section == 4:
            main = streams(reader)
        else:
            file_rows,file_facts = file_properties(reader,scan_text,file_property_diagnostics)
    reader.end()
    require(file_rows is not None,'files_info_missing')
    result['decoded_header_bytes'] = len(raw)
    result['archive_properties'] = archive_properties
    result['file_properties'] = file_facts
    result['main_streams'] = stream_facts(main)
    for value in (main,additional):
        if value is None:
            continue
        position = 32+value['pack_pos']
        for size in value['pack_sizes']:
            require(32 <= position < position+size <= offset,'packed_stream_extent_invalid')
            ranges.append((position,position+size)); position += size
    if additional is not None:
        result['additional_streams'] = stream_facts(additional)
        result['findings'].append('additional_stream_payloads_not_interpreted')
    if archive_properties:
        result['findings'].append('archive_properties_require_separate_review')
    if file_facts['opaque_property_count'] or file_facts['external_property_count']:
        result['findings'].append('opaque_or_external_file_properties')
    if file_facts['anti_items_count']:
        result['findings'].append('anti_items_present')
    if not codec_properties_known(main):
        result['findings'].append('opaque_coder_properties')
    regular = [item for item in file_rows if not item['empty_stream']]
    require(len(regular) == len(main['sub_sizes']),'file_stream_count_mismatch')
    stream_index = 0
    for item in file_rows:
        item['size_bytes'] = 0 if item['empty_stream'] else main['sub_sizes'][stream_index]
        if not item['empty_stream']:
            stream_index += 1
    matched = len(file_rows) == len(private_listing)
    if matched:
        for item,listed in zip(file_rows,private_listing):
            if (item['name'] is None or listed['name'] is None
                    or item['name'].rstrip('/') != listed['name'].rstrip('/')
                    or item['kind'] != listed['kind'] or item['size_bytes'] != listed['size_bytes']):
                matched = False
                break
    result['header_and_native_names_types_sizes_match'] = matched
    if not matched:
        result['findings'].append('header_and_native_listing_mismatch')
    gaps,cursor = [],0
    for left,right in sorted(ranges):
        require(left >= cursor,'archive_ranges_overlap')
        if left > cursor:
            gaps.append(left-cursor)
        cursor = right
    require(cursor == archive_size,'archive_extent_not_accounted')
    result['uninterpreted_gap_count'],result['uninterpreted_gap_bytes'] = len(gaps),sum(gaps)
    if gaps:
        result['findings'].append('archive_gap_bytes_not_interpreted')
    result['findings'] = sorted(set(result['findings']))
    result['container_metadata_structurally_complete'] = not result['findings']
    result['transfer_approved'] = False
    return result


def self_test(old_parser):
    import json
    count = 0
    def check(value):
        nonlocal count
        require(value,'header_self_test_failed'); count += 1
    def fails(callback):
        stopped = False
        try:
            callback()
        except (ValueError,lzma.LZMAError,UnicodeError):
            stopped = True
        check(stopped)
    def uint(value):
        for extra in range(8):
            if value < (1 << (7+7*extra)):
                first = ((0xff << (8-extra)) & 0xff) if extra else 0
                first |= value >> (8*extra)
                return bytes([first]) + value.to_bytes(extra+1,'little')[:extra]
        return b'\xff'+value.to_bytes(8,'little')
    for number in (0,1,127,128,255,16383,16384,2**32,2**63,2**64-1):
        reader = Reader(uint(number)); check(reader.uint() == number); reader.end()
    fails(lambda:Reader(b'\xff').uint())
    fails(lambda:flags(Reader(b'\x81'),1))
    fails(lambda:folder(Reader(b'\x02\x01\0\x01\0\0\0')))
    def prop(number,value):
        return bytes([number])+uint(len(value))+value
    def decoded(extra=b''):
        names = b'\0'+'KLADR.DBF\0'.encode('utf-16le')
        return (b'\x01\x05\x01'+prop(14,b'\x80')+prop(15,b'\x80')+prop(17,names)
                +prop(20,b'\1\0'+b'\0'*8)+prop(21,b'\1\0'+struct.pack('<I',0x20))+extra+b'\0\0')
    def archive(next_header,payload=b''):
        start = struct.pack('<QQI',len(payload),len(next_header),zlib.crc32(next_header)&0xffffffff)
        return b"7z\xbc\xaf\x27\x1c\0\4"+struct.pack('<I',zlib.crc32(start)&0xffffffff)+start+payload+next_header
    listing = [{'raw_name':b'KLADR.DBF','name':'KLADR.DBF','kind':'file','size_bytes':0}]
    def inspect(raw):
        return analyze_headers(lambda pos,size:raw[pos:pos+size],len(raw),listing,
                               lambda unused:None,lambda unused:None,lambda:None)
    plain = archive(decoded())
    result = inspect(plain)
    check(result['container_metadata_structurally_complete'] and not result['member_payloads_reviewed'])
    check(result['header_and_native_names_types_sizes_match'] and result['file_properties']['time_values_count'] == 1)
    marker = b'PrivateHeaderMarkerDoNotExport'
    unknown = inspect(archive(decoded(prop(22,marker))))
    check(not unknown['container_metadata_structurally_complete'])
    check(marker.decode() not in json.dumps(unknown))
    fails(lambda:inspect(plain+b'\0'))
    fails(lambda:inspect(plain[:8]+b'\0'*4+plain[12:]))
    for method,props,filters in (
        (b'\0',b'',None),
        (b'\x21',b'\0',[{'id':lzma.FILTER_LZMA2,'dict_size':4096}]),
        (b'\x03\x01\x01',b'\x5d'+struct.pack('<I',4096),
            [{'id':lzma.FILTER_LZMA1,'dict_size':4096,'lc':3,'lp':0,'pb':2}]),
    ):
        source = decoded()
        packed = source if filters is None else lzma.compress(source,format=lzma.FORMAT_RAW,filters=filters)
        coder = bytes([len(method) | (0x20 if props else 0)])+method+(uint(len(props))+props if props else b'')
        pack_info = b'\x06\0\x01\x09'+uint(len(packed))+b'\x0a\x01'+struct.pack('<I',zlib.crc32(packed)&0xffffffff)+b'\0'
        unpack_info = (b'\x07\x0b\x01\0\x01'+coder+b'\x0c'+uint(len(source))+b'\x0a\x01'
                       +struct.pack('<I',zlib.crc32(source)&0xffffffff)+b'\0')
        encoded = b'\x17'+pack_info+unpack_info+b'\0'
        result = inspect(archive(encoded,packed))
        check(result['container_metadata_structurally_complete'] and result['encoded_header']['decoded_header_crc_verified'])
    # This synthetic no-EOPM fixture was generated from decoded() with the
    # installed liblzma 5.8.1 LZMA1EXT encoder and ext_flags=0. Runtime jobs
    # only decode the fixed bytes; they use no ctypes/native fixture encoder.
    no_eopm = bytes.fromhex('0000817a610877c670030418ced3c3f8f50d4a2b8434a27de9f41f35d010e1d058a1e5365fcaaf863b5c4b0c00')
    def no_eopm_archive(packed=no_eopm,declared=None,crc=None):
        source = decoded()
        declared = len(source) if declared is None else declared
        crc = zlib.crc32(source)&0xffffffff if crc is None else crc
        pack_info = b'\x06\0\x01\x09'+uint(len(packed))+b'\x0a\x01'+struct.pack('<I',zlib.crc32(packed)&0xffffffff)+b'\0'
        coder = b'\x23\x03\x01\x01\x05\x5d'+struct.pack('<I',4096)
        unpack_info = b'\x07\x0b\x01\0\x01'+coder+b'\x0c'+uint(declared)+b'\x0a\x01'+struct.pack('<I',crc)+b'\0'
        return archive(b'\x17'+pack_info+unpack_info+b'\0',packed)
    no_eopm_facts = inspect(no_eopm_archive())
    check(no_eopm_facts['container_metadata_structurally_complete'])
    check(no_eopm_facts['encoded_header']['decoder_mode'] == 'lzma_alone_exact_declared_size'
          and no_eopm_facts['encoded_header']['decoder_finished'])
    fails(lambda:inspect(no_eopm_archive(no_eopm+b'\0')))
    fails(lambda:inspect(no_eopm_archive(no_eopm[:-1])))
    fails(lambda:inspect(no_eopm_archive(declared=len(decoded())-1)))
    fails(lambda:inspect(no_eopm_archive(declared=len(decoded())+1)))
    fails(lambda:inspect(no_eopm_archive(crc=0)))
    names = b'PRIVATE_MARKER.DAT\n'
    details = b'-rw-r--r-- 1 0 0 12 Nov 22 2026 PRIVATE_MARKER.DAT\n'
    private,facts = listing_metadata(names,details,old_parser)
    check(len(private) == 1 and facts['member_records'][0]['extension_class'] == 'dat')
    check('PRIVATE_MARKER' not in json.dumps(facts) and facts['findings'])
    private,facts = listing_metadata(b'../x\n',b'-rw-r--r-- 1 0 0 12 Nov 22 2026 ../x\n',old_parser)
    check(not facts['member_records'][0]['safe_literal_path'] and 'unsafe_or_unsupported_member_name' in facts['findings'])
    return count


def padding_self_test():
    """Fixed synthetic FilesInfo cases; never reads an archive or returns values."""
    import json
    count = 0
    def check(value):
        nonlocal count
        require(value,'padding_self_test_failed'); count += 1
    def prop(number,value):
        require(len(value) < 128,'padding_fixture_size_invalid')
        return bytes([number,len(value)])+value
    def inspect(properties,diagnostics=None):
        reader = Reader(b'\x01'+properties+b'\0')
        files,facts = file_properties(reader,lambda unused:None,diagnostics)
        reader.end()
        return files,facts
    def rejects(properties,code):
        diagnostics = {}
        rejected = False
        try:
            inspect(properties,diagnostics)
        except ValueError as exc:
            rejected = str(exc) == code
        check(rejected and diagnostics.get('sequence_complete') is False)
        return diagnostics

    name = b'\0'+'KLADR.DBF\0'.encode('utf-16le')
    props = (prop(14,b'\x80')+prop(15,b'\x80')+prop(25,b'\0'*3)
             +prop(17,name)+prop(25,b'\0'*2)+prop(20,b'\1\0'+b'\0'*8)
             +prop(25,b'')+prop(21,b'\1\0'+struct.pack('<I',0x20)))
    diagnostics = {}
    files,facts = inspect(props,diagnostics)
    check(len(files) == 1 and files[0]['name'] == 'KLADR.DBF' and files[0]['empty_stream'])
    check(facts['dummy_padding_bytes'] == 5 and facts['opaque_property_count'] == 0)
    check(facts['time_values_count'] == facts['attribute_values_count'] == 1)
    check([item['property_id'] for item in diagnostics['records']] == [14,15,25,17,25,20,25,21])
    check([item['ordinal'] for item in diagnostics['records']] == list(range(1,9))
          and diagnostics['sequence_complete'] is True)
    check(all(item['all_bytes_zero'] for item in diagnostics['records'] if item['property_id'] == 25))
    check('KLADR.DBF' not in json.dumps(diagnostics) and diagnostics['raw_property_values_returned'] is False)
    # A full synthetic archive confirms repeated padding survives downstream
    # header/native name/type/size agreement and structural completeness checks.
    decoded = b'\x01\x05\x01'+props+b'\0\0'
    start = struct.pack('<QQI',0,len(decoded),zlib.crc32(decoded)&0xffffffff)
    archive = b"7z\xbc\xaf\x27\x1c\0\4"+struct.pack('<I',zlib.crc32(start)&0xffffffff)+start+decoded
    full = analyze_headers(lambda pos,size:archive[pos:pos+size],len(archive),
        [{'raw_name':b'KLADR.DBF','name':'KLADR.DBF','kind':'file','size_bytes':0}],
        lambda unused:None,lambda unused:None,lambda:None)
    check(full['container_metadata_structurally_complete'] and not full['member_payloads_reviewed'])
    for number,value in ((14,b'\x80'),(17,name),(20,b'\1\0'+b'\0'*8),
                         (21,b'\1\0'+b'\0'*4),(22,b'opaque'),(24,b''),(26,b'')):
        trace = rejects(prop(number,value)+prop(25,b'\0')+prop(number,value),
                        'duplicate_or_excess_file_properties')
        check(trace['records'][-1]['property_id'] == number and len(trace['records']) == 3)
    rejects(prop(25,b'\1'),'dummy_padding_nonzero')
    rejects(prop(25,b'\0')+prop(25,b'\0\1'),'dummy_padding_nonzero')
    rejects(b'\x19\x03\0','header_truncated_or_extent_invalid')
    trace = rejects(prop(25,b'\0')*33,'duplicate_or_excess_file_properties')
    check(len(trace['records']) == 32 and trace['rejected_property'] ==
          {'ordinal':33,'property_id':25,'size_bytes':1})
    unused,opaque = inspect(prop(26,b'opaque'))
    check(opaque['opaque_property_count'] == 1)
    return count
