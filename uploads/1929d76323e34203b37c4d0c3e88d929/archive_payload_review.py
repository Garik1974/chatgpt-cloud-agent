"""Exact selected parsing and bounded stream functions from prior reviewed large-data job ef69ad507ccc44fcb646b840e1fc7263. TOKEN_PATTERNS/PRIVATE_PEM/ASSIGNMENT/PLACEHOLDER are supplied by the frozen sanitize_export.py namespace. No module-level I/O."""

import hashlib,io,json,os,re,struct,subprocess,threading,time

LDR_CHUNK = 1024 * 1024

LDR_FIELD_NAME = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')

LDR_SECRET_FIELD = re.compile(r'(?i)(?:^|[_\-.])(?:pass(?:word|wd)?(?:_hash)?|pwd|api[_-]?key|secret(?:[_-]?key)?|access[_-]?token|refresh[_-]?token|auth(?:orization)?|cookie(?:s)?|session[_-]?id|token|pii[_-]?key|sign[_-]?key|mail[_-]?key)(?:$|[_\-.])')

LDR_QUERY_SECRET = re.compile(rb'(?i)[?&](?:password|passwd|pass|pwd|api[_-]?key|token|access_token|secret|sessionid)=[^\s&#\x00]{4,512}')

LDR_AUTH_HEADER = re.compile(rb'(?im)(?:^|[\r\n])[ \t]{0,32}(?:authorization|proxy-authorization|cookie|set-cookie)[ \t]{0,16}:[ \t]{0,16}[^\r\n\x00]{4,2048}')

class LDRReview(Exception):
    pass

class LDRContext:
    def __init__(self, bounds):
        self.start = time.monotonic()
        self.deadline = self.start + bounds['max_seconds']
        self.expanded_limit = bounds['max_expanded_bytes']
        self.source_limit = bounds['max_source_bytes']
        self.expanded = 0
        self.source_hashed = 0
        self.next_progress = 64 * 1024 * 1024

    def check(self):
        if time.monotonic() > self.deadline:
            raise LDRReview('analysis_time_limit')

    def add_expanded(self, count):
        self.check()
        if self.expanded + count > self.expanded_limit:
            raise LDRReview('expanded_data_limit')
        self.expanded += count
        if self.expanded >= self.next_progress:
            print(json.dumps({'stage':'payload_scan','expanded_bytes':self.expanded}, separators=(',',':')), flush=True)
            self.next_progress += 64 * 1024 * 1024

class LDRSecretScan:
    """Bounded finite signatures only. Returns rule names, never matches."""
    def __init__(self, textual):
        self.textual = textual
        self.tail = b''
        self.rules = set()
        self.bytes_seen = 0

    def feed(self, chunk):
        self.bytes_seen += len(chunk)
        data = self.tail + chunk
        for name, pattern in TOKEN_PATTERNS:
            if name not in self.rules and pattern.search(data):
                self.rules.add(name)
        if 'private_key_pem' not in self.rules and PRIVATE_PEM.search(data):
            self.rules.add('private_key_pem')
        if self.textual:
            if LDR_QUERY_SECRET.search(data):
                self.rules.add('credential_query_parameter')
            if LDR_AUTH_HEADER.search(data):
                self.rules.add('authorization_or_cookie_header')
            text = data.decode('latin1')
            for match in ASSIGNMENT.finditer(text):
                value = match.group('dv') if match.group('dv') is not None else match.group('sv')
                if len(value) >= 4 and not PLACEHOLDER.fullmatch(value.strip()):
                    self.rules.add('literal_credential_assignment')
                    break
        self.tail = data[-(68 * 1024):]

class LDRPayload(io.RawIOBase):
    def __init__(self, chunks, context, textual):
        super().__init__()
        self.chunks = iter(chunks)
        self.context = context
        self.scanner = LDRSecretScan(textual)
        self.sha = hashlib.sha256()
        self.count = 0
        self.pending = memoryview(b'')
        self.complete = False

    def readable(self):
        return True

    def readinto(self, buffer):
        self.context.check()
        if not len(self.pending):
            try:
                chunk = next(self.chunks)
            except StopIteration:
                self.complete = True
                return 0
            if not chunk or len(chunk) > LDR_CHUNK:
                raise LDRReview('invalid_reader_chunk')
            self.context.add_expanded(len(chunk))
            self.sha.update(chunk)
            self.scanner.feed(chunk)
            self.count += len(chunk)
            self.pending = memoryview(chunk)
        n = min(len(buffer), len(self.pending))
        buffer[:n] = self.pending[:n]
        self.pending = self.pending[n:]
        return n

    def metadata(self):
        return {'bytes_scanned':self.count, 'complete':self.complete,
                'sha256':self.sha.hexdigest() if self.complete else None,
                'secret_rules':sorted(self.scanner.rules),
                'secret_scan_coverage':'finite_signatures_all_stream_bytes' if self.complete else 'partial'}

def ldr_exact(stream, size, reason):
    data = stream.read(size)
    if len(data) != size:
        raise LDRReview(reason)
    return data

def ldr_review_dbf(payload, expected_size, context):
    stream = io.BufferedReader(payload, LDR_CHUNK)
    header = ldr_exact(stream,32,'dbf_truncated_header')
    version, records, header_size, record_size = header[0], struct.unpack_from('<I',header,4)[0], struct.unpack_from('<H',header,8)[0], struct.unpack_from('<H',header,10)[0]
    if version not in {0x03,0x83}:
        raise LDRReview('dbf_version_requires_different_schema_parser')
    if not (33 <= header_size <= 65535 and 1 <= record_size <= 65535):
        raise LDRReview('dbf_invalid_header_dimensions')
    descriptors = ldr_exact(stream,header_size-32,'dbf_truncated_field_descriptors')
    fields, offset, at, warnings = [], 1, 0, []
    while at < len(descriptors) and descriptors[at] != 0x0d:
        if at + 32 > len(descriptors) or len(fields) >= 256:
            raise LDRReview('dbf_invalid_field_descriptors')
        desc = descriptors[at:at+32]
        name_bytes = desc[:11].split(b'\0',1)[0]
        try:
            name = name_bytes.decode('ascii')
        except UnicodeError:
            raise LDRReview('dbf_nonascii_field_identifier')
        if not LDR_FIELD_NAME.fullmatch(name):
            raise LDRReview('dbf_unsupported_field_identifier')
        typ, width, decimals = chr(desc[11]), desc[16], desc[17]
        if typ not in {'C','N','F','L','D','M'} or not width:
            raise LDRReview('dbf_field_type_requires_review')
        fields.append({'name':name,'type':typ,'width':width,'decimals':decimals,
                       'offset':offset,'sensitive':bool(LDR_SECRET_FIELD.search(name))})
        offset += width
        at += 32
    if at >= len(descriptors) or descriptors[at] != 0x0d or any(descriptors[at+1:]):
        raise LDRReview('dbf_header_terminator_or_padding_requires_review')
    if not fields or len({f['name'].casefold() for f in fields}) != len(fields) or offset != record_size:
        raise LDRReview('dbf_field_record_layout_mismatch')
    expected_data_size = header_size + record_size * records
    if expected_size not in {expected_data_size,expected_data_size+1}:
        raise LDRReview('dbf_size_record_count_mismatch')
    if version == 0x83 or any(f['type'] == 'M' for f in fields):
        warnings.append('dbf_external_memo_not_read')
    sensitive = [f for f in fields if f['sensitive']]
    active, deleted, done, sensitive_nonempty = 0, 0, 0, 0
    per_chunk = max(1,LDR_CHUNK // record_size)
    while done < records:
        context.check()
        take = min(per_chunk, records-done)
        data = ldr_exact(stream,take*record_size,'dbf_truncated_records')
        flags = data[::record_size]
        active += flags.count(b' ')
        deleted += flags.count(b'*')
        if flags.count(b' ') + flags.count(b'*') != take:
            raise LDRReview('dbf_invalid_deletion_flag')
        if sensitive:
            for start in range(0,len(data),record_size):
                for field in sensitive:
                    value = data[start+field['offset']:start+field['offset']+field['width']]
                    if value.strip(b' \0'):
                        sensitive_nonempty += 1
        done += take
    trailer = stream.read(2)
    if trailer not in {b'',b'\x1a'} or stream.read(1):
        raise LDRReview('dbf_unexpected_trailing_bytes')
    return {'format':'dbase_iii','version_byte':version,'record_count':records,
            'active_records':active,'deleted_records':deleted,'header_bytes':header_size,'record_bytes':record_size,
            'fields':[{k:v for k,v in f.items() if k != 'offset'} for f in fields],
            'nonempty_sensitive_cells':sensitive_nonempty,'warnings':warnings,
            'review_required':bool(warnings or sensitive_nonempty),'values_returned':False,'value_hashes_returned':False}

def ldr_cli_capture(args, context, limit=2*1024*1024, seconds=45):
    context.check()
    timer = None
    try:
        with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as process:
            timer = threading.Timer(min(seconds,max(1,context.deadline-time.monotonic())), process.kill)
            timer.daemon = True
            timer.start()
            data = bytearray()
            while True:
                part = process.stdout.read(min(65536,limit+1-len(data)))
                if not part:
                    break
                data.extend(part)
                if len(data) > limit:
                    process.kill()
                    raise LDRReview('archive_cli_output_limit')
            code = process.wait(timeout=5)
            if code:
                raise LDRReview('archive_cli_nonzero_exit')
            context.check()
            return bytes(data)
    finally:
        if timer:
            timer.cancel()

def ldr_member_name(raw):
    if not isinstance(raw,str) or len(raw) > 240 or not re.fullmatch(r'[A-Za-z0-9._/-]+',raw):
        raise LDRReview('unsafe_or_unsupported_archive_member_name')
    if raw.startswith('/') or any(part in {'','..'} for part in raw.rstrip('/').split('/')) or '\\' in raw:
        raise LDRReview('unsafe_or_unsupported_archive_member_name')
    if any(part.startswith('-') for part in raw.split('/')):
        raise LDRReview('archive_option_like_member_name')
    return raw

def ldr_tar_payload_chunks(executable, archive_path, member, expected_size, context):
    ldr_member_name(member)
    timer = None
    try:
        with subprocess.Popen([executable,'-xOf',archive_path,'--',member],stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,shell=False,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as process:
            timer = threading.Timer(max(1,context.deadline-time.monotonic()),process.kill)
            timer.daemon = True
            timer.start()
            count = 0
            while True:
                context.check()
                data = process.stdout.read(LDR_CHUNK)
                if not data:
                    break
                count += len(data)
                if count > expected_size:
                    process.kill()
                    raise LDRReview('archive_member_output_size_exceeded')
                yield data
            code = process.wait(timeout=5)
            if code or count != expected_size:
                raise LDRReview('archive_member_read_failed_or_size_mismatch')
    finally:
        if timer:
            timer.cancel()
