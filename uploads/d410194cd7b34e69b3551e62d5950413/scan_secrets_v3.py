"""Additional fail-closed secret gate for export copies, pure Python stdlib.

scan_secrets_v3(path, raw) -> metadata-only findings. Run in addition to the
frozen v1 gate, never instead of its archive/protected-path/log/media checks.
No I/O, source execution, network, snippets, values or hashes of values.
This is a conservative lexical detector, not a proof that arbitrary code is safe.
Held files require separate review; this module does not redact or approve them.
"""
import bisect
import collections
import re
import urllib.parse

VERSION = 'stage1-secret-gate/3-bounded-work-1'
MAX_CANDIDATE_TOKEN_WORK = 2000000
MAX_TEXT = 16 * 1024 * 1024
MAX_TOKENS = 250000
MAX_FINDINGS = 512
MAX_EXPR_TOKENS = 512
TEXT_SUFFIXES = {'php', 'phtml', 'html', 'htm', 'js', 'mjs', 'cjs', 'jsx', 'ts', 'tsx',
                 'json', 'jsonc', 'md', 'txt', 'ini', 'yaml', 'yml', 'xml', 'css', 'sql',
                 'py', 'ps1', 'bat', 'cmd', 'conf', 'config', 'properties', 'toml', 'csv',
                 'log', 'sh', 'bash', 'env', 'htaccess', 'htpasswd', 'inc'}
BACKUP_SUFFIXES = {'bak', 'backup', 'old', 'orig', 'save', 'chrome', 'tmp', 'before-ip-origin'}
STRUCTURAL = {'encryption', 'encrypt', 'enc', 'crypto', 'crypt', 'security', 'credentials',
              'credential', 'authentication', 'auth', 'jwt', 'hmac', 'signing',
              'private', 'secrets', 'secret', 'password', 'passwd', 'smtp', 'mailer',
              'mail', 'database', 'mysql', 'mysqli', 'pdo', 'db', 'oauth', 'api',
              'payment', 'payments', 'stripe', 'aws', 'azure', 'github', 'openai', 'cookie', 'cookies', 'pii', 'sign'}
KEY_WORDS = {'key', 'token', 'secret', 'password', 'passwd', 'pwd', 'pass', 'credential'}
PLACEHOLDER = re.compile(r'(?i)^(?:YOUR[_ -](?:SECRET|PASSWORD|API[_ -]?KEY|TOKEN|KEY|VALUE)[A-Z0-9_ -]*|'
                         r'(?:INSERT|REPLACE)[_ -](?:HERE|ME|SECRET|PASSWORD|TOKEN|KEY|VALUE)[A-Z0-9_ -]*|'
                         r'<[^<>\r\n]{1,100}>|\*{3,})$')
STRONG = (
    ('github_token', re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b')),
    ('aws_access_key', re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b')),
    ('openai_key', re.compile(r'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{36,}\b')),
    ('slack_token', re.compile(r'\bxox[baprs]-[A-Za-z0-9-]{20,}\b')),
    ('private_key', re.compile(r'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----')),
)
TOKEN = collections.namedtuple('SecretToken', 'kind value start end')


def _path(path):
    return re.sub(r'[\x00-\x1f\x7f]', '?', str(path).replace('\\', '/'))[:4096]


def _protected(path):
    pieces = _path(path).lower().split('/')
    name = pieces[-1]
    return ('.git' in pieces or '.ssh' in pieces or name == '.env' or name.startswith('.env.')
            or name.endswith('.env') or name in {'id_rsa', 'id_ed25519', 'credentials.json', 'cookies.txt',
                'cookies.json', 'cookies.sqlite', 'cookies.sqlite3', 'login data', 'web data', '.git-credentials', '.netrc'}
            or len(pieces) > 1 and pieces[-2] == 'config' and name in {'db.php', 'shop.php', 'db.local.php'}
            or name.endswith(('.p12', '.pfx', '.keystore', '.key')))


def _decode(raw):
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        try:
            return raw.decode('utf-16')
        except UnicodeError:
            return None
    if b'\0' in raw:
        return None
    for encoding in ('utf-8-sig', 'cp1251'):
        try:
            return raw.decode(encoding)
        except UnicodeError:
            pass
    return None


def _expected_text(path, raw):
    name = _path(path).lower().rsplit('/', 1)[-1]
    parts = name.split('.')
    while len(parts) > 1 and parts[-1] in BACKUP_SUFFIXES:
        parts.pop()
    if parts[-1] in TEXT_SUFFIXES or name in {'dockerfile', 'makefile', '.npmrc', '.pypirc'}:
        return True
    if (raw.startswith((b'\xff\xd8', b'\x89PNG\r\n\x1a\n', b'GIF87a', b'GIF89a', b'%PDF-', b'PK\x03\x04', b'\x1f\x8b'))
            or raw.startswith(b'RIFF') and raw[8:12] == b'WEBP' or raw[4:8] == b'ftyp'):
        return False
    if re.search(br'<\?(?:php|=)', raw[:65536], re.I):
        return True
    # A supplemental scan also covers printable extensionless/plain backup files.
    sample = raw[:8192]
    return bool(sample) and b'\0' not in sample and sum(c < 9 or 13 < c < 32 for c in sample) == 0


def _words(name):
    name = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', name)
    return re.findall(r'[a-z0-9]+', name.lower().lstrip('$'))


def _classify(name, parents=()):
    words = _words(name)
    flat = ''.join(words)
    contexts = {w for p in parents for w in _words(p)}
    if not words:
        return None
    if flat in {'cookie', 'cookies'} or contexts & {'cookie', 'cookies'}:
        return 'cookie'
    if flat in {'publickey', 'publictoken', 'keyname', 'keynames', 'keyid', 'keyids', 'passwordlabel',
                'passwordplaceholder', 'passwordfield', 'passwordname', 'passwordtype'}:
        return None
    if (any(w in {'password', 'passwd', 'pwd'} for w in words)
            or re.fullmatch(r'(?:db|database|mysql|mysqli|pdo|smtp|mail|ftp|redis|sql)(?:password|passwd|pwd|pass)', flat)):
        return 'password'
    if words[-1] == 'pass' and (len(words) == 1 or set(words) & STRUCTURAL):
        return 'password'
    if flat in {'authorization', 'proxyauthorization'}:
        return 'authorization'
    if flat in {'userpwd', 'curloptuserpwd', 'curloptproxypassword', 'curloptpassword', 'curloptproxyuserpwd'}:
        return 'password'
    if 'secret' in words or 'secrets' in words or flat in {'clientsecret', 'appsecret'}:
        return 'secret'
    if flat in {'apikey', 'accesskey', 'authkey', 'secretkey', 'encryptionkey', 'cryptokey', 'privatekey',
                'signingkey', 'signkey', 'hmackey', 'masterkey', 'appkey', 'aeskey', 'jwtkey',
                'piikey', 'mailkey', 'shoppiikey', 'shopsignkey', 'shopmailkey'}:
        return 'key'
    if ('key' in words or 'token' in words) and (set(words) | contexts) & STRUCTURAL:
        return 'key' if 'key' in words else 'token'
    if flat in {'accesstoken', 'refreshtoken', 'authtoken', 'bearertoken', 'githubtoken', 'bottoken', 'sessiontoken'}:
        return 'token'
    if flat == 'token':
        return 'token'
    if flat in {'key', 'token', 'pass'}:
        return 'key' if contexts & STRUCTURAL else 'ambiguous'
    if words[-1] in {'key', 'token'}:
        return 'ambiguous'
    if flat in {'value', 'default', 'fallback', 'plain', 'plaintext', 'encoded'} and contexts & {'secret', 'secrets', 'password', 'passwd', 'credential', 'credentials'}:
        return 'secret'
    return None


def _unquote(token):
    value = token.value[1:-1]
    # Decode only bounded literal escapes; no eval/ast of source code.
    value = re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m[1], 16)), value)
    value = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), value)
    value = re.sub(r'\\([0-7]{1,3})', lambda m: chr(int(m[1], 8)), value)
    value = re.sub(r'''\\([\\'"/$])''', r'\1', value)
    return value


def _lex(text, sql=False, js=False):
    tokens, comments, errors, i, size = [], [], [], 0, len(text)
    while i < size:
        start, char = i, text[i]
        if char.isspace():
            i += 1
            continue
        if text.startswith('/*', i):
            end = text.find('*/', i + 2)
            if end < 0:
                errors.append(('unterminated_comment', i))
                end = size - 2
            comments.append((i + 2, text[i + 2:end]))
            i = end + 2
            continue
        if text.startswith('//', i) or char == '#' and not text.startswith('#[', i) or sql and text.startswith('--', i) and (i + 2 == size or text[i + 2].isspace()):
            end = text.find('\n', i)
            if end < 0:
                end = size
            prefix = 2 if text.startswith(('//', '--'), i) else 1
            comments.append((i + prefix, text[i + prefix:end]))
            i = end
            continue
        if js and char == '/' and (not tokens or tokens[-1].value in {'(', '[', '{', '=', ',', ':', '!', '?', 'return', '=>', '&&', '||'}):
            i, character_class, closed = i + 1, False, False
            while i < size and text[i] not in '\r\n':
                if text[i] == '\\':
                    i += 2
                    continue
                if text[i] == '[':
                    character_class = True
                elif text[i] == ']':
                    character_class = False
                elif text[i] == '/' and not character_class:
                    i += 1
                    while i < size and text[i].isalpha():
                        i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                errors.append(('regular_expression_requires_review', start))
            tokens.append(TOKEN('regex', text[start:i], start, i))
            continue
        if text.startswith('<<<', i):
            errors.append(('heredoc_requires_native_token_review', i))
        if char in "'\"`":
            quote, i = char, i + 1
            while i < size:
                if text[i] == '\\':
                    i += 2
                elif text[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
            if i > size or i == size and (not text or text[-1] != quote):
                errors.append(('unterminated_literal', start))
            tokens.append(TOKEN('string', text[start:min(i, size)], start, min(i, size)))
        elif char.isalpha() or char in '_$\\':
            i += 1
            while i < size and (text[i].isalnum() or text[i] in '_$\\'):
                i += 1
            tokens.append(TOKEN('identifier', text[start:i], start, i))
        elif char.isdigit():
            i += 1
            while i < size and (text[i].isalnum() or text[i] in '._'):
                i += 1
            tokens.append(TOKEN('number', text[start:i], start, i))
        else:
            operator = next((o for o in ('===', '!==', '=>', '->', '::', '==', '!=', '<=', '>=', '??', '&&', '||') if text.startswith(o, i)), char)
            i += len(operator)
            tokens.append(TOKEN('symbol', operator, start, i))
        if len(tokens) >= MAX_TOKENS:
            errors.append(('token_budget_exceeded', i))
            break
    return tokens, comments, errors


def _pairs(tokens):
    pairs, stack = {}, []
    for i, token in enumerate(tokens):
        if token.value in {'(', '[', '{'}:
            stack.append(i)
        elif token.value in {')', ']', '}'} and stack:
            expected = {')': '(', ']': '[', '}': '{'}[token.value]
            if tokens[stack[-1]].value == expected:
                start = stack.pop()
                pairs[start] = i
                pairs[i] = start
    return pairs


def _name(token):
    if token.kind == 'identifier':
        return token.value
    if token.kind == 'string':
        value = _unquote(token)
        return value if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]{0,95}', value) else ''
    return ''


def _lhs(tokens, index, pairs):
    if index < 0:
        return '', []
    token = tokens[index]
    if token.value == ']' and index in pairs:
        names, end = [], index
        while end >= 0 and tokens[end].value == ']' and end in pairs:
            start = pairs[end]
            if end - start == 2:
                names.append(_name(tokens[start + 1]))
            end = start - 1
        base = _name(tokens[end]) if end >= 0 else ''
        return (names[0] if names else ''), [base, *names[1:]]
    return _name(token), []


def _expression_end(tokens, start, pairs):
    i, seen = start, 0
    while i < len(tokens) and seen < MAX_EXPR_TOKENS:
        value = tokens[i].value
        if value in {',', ';', ')', ']', '}'}:
            return i
        if value in {'(', '[', '{'} and i in pairs:
            i = pairs[i] + 1
        else:
            i += 1
        seen += 1
    return i


def _arguments(tokens, opening, pairs):
    closing = pairs.get(opening)
    if closing is None:
        return []
    output, start, i = [], opening + 1, opening + 1
    while i < closing:
        if tokens[i].value == ',':
            output.append((start, i))
            start = i + 1
        if tokens[i].value in {'(', '[', '{'} and i in pairs:
            i = pairs[i] + 1
        else:
            i += 1
    if start < closing:
        output.append((start, closing))
    return output


def _literal_references(tokens, start, end, pairs):
    excluded = set()
    for i in range(start, min(end, len(tokens))):
        name = tokens[i].value.lower().lstrip('\\')
        if tokens[i].kind == 'identifier' and name in {'getenv', 'env', 'get_cfg_var'} and i + 1 < end and tokens[i + 1].value == '(':
            close = pairs.get(i + 1)
            if close is not None:
                # Only the first argument is an environment/config key name.
                args = _arguments(tokens, i + 1, pairs)
                if args:
                    excluded.update(range(*args[0]))
        if tokens[i].kind == 'identifier' and name in {'random_bytes', 'random_int', 'openssl_random_pseudo_bytes', 'randombytes'} and i + 1 < end and tokens[i + 1].value == '(':
            close = pairs.get(i + 1)
            if close is not None:
                # Numeric size/range inputs to an entropy source are not stored keys.
                excluded.update(range(i + 2, min(close, end)))
        if tokens[i].kind == 'identifier' and name in {'get', 'config', 'setting', 'settings'} and i + 1 < end and tokens[i + 1].value == '(':
            args = _arguments(tokens, i + 1, pairs)
            if args and args[0][1] - args[0][0] == 1:
                index = args[0][0]
                if tokens[index].kind == 'string' and re.fullmatch(r'(?:shop\.)?(?:pii|sign|mail)[_-]key', _unquote(tokens[index]), re.I):
                    excluded.add(index)
        if tokens[i].kind == 'string' and i and tokens[i - 1].value == '[' and i + 1 < end and tokens[i + 1].value == ']':
            before = i - 2
            if before >= start and (tokens[before].kind == 'identifier' or tokens[before].value in {']', ')'}):
                excluded.add(i)
    return excluded


def scan_secrets_v3(path, raw):
    """Return only fixed-category, position and length metadata; never values."""
    path = _path(path)
    findings, seen = [], set()
    candidate_token_work = 0
    class AnalysisWorkLimit(Exception):
        pass
    line_starts = [0]
    def add(rule, severity='review', offset=0, **metadata):
        line = bisect.bisect_right(line_starts, offset)
        key = (rule, line, offset, metadata.get('field_class'), metadata.get('argument'))
        if key in seen:
            return
        seen.add(key)
        if len(findings) < MAX_FINDINGS:
            findings.append({'path': path, 'rule': 'secret.v3.' + rule, 'severity': severity,
                             'count': 1, 'line': line, **metadata})
    if _protected(path):
        add('protected_path', 'block')
        return findings
    expected = _expected_text(path, raw)
    if not expected:
        return []
    if len(raw) > MAX_TEXT:
        add('text_scan_limit')
        return findings
    text = _decode(raw)
    if text is None:
        add('text_encoding_or_binary_review')
        return findings
    line_starts.extend(m.end() for m in re.finditer('\n', text))
    for category, pattern in STRONG:
        for match in pattern.finditer(text):
            add(category, 'block', match.start())
    for match in re.finditer(r'(?i)\b[a-z][a-z0-9+.-]{1,20}://[^\s/<>"\']{1,100}:([^\s/<>"\'@]{1,512})@', text):
        if not PLACEHOLDER.fullmatch(match[1]):
            add('url_embedded_password', 'block', match.start(), literal_length=len(match[1]))
    for match in re.finditer(r'(?i)[?&](password|passwd|pwd|api[_-]?key|access[_-]?token|secret|auth[_-]?token|token|key)=([^&\s<>"\']{1,512})', text):
        if not PLACEHOLDER.fullmatch(match[2]) and not re.fullmatch(r'\$\{[A-Za-z0-9_.]+\}', match[2]):
            add('query_credential', 'review', match.start(), field_class=_classify(match[1]) or 'ambiguous',
                literal_length=len(match[2]), literal_values_omitted=True)
    for match in re.finditer(r'[?&]((?:%[0-9A-Fa-f]{2}|[A-Za-z0-9_.-]){1,128})=([^&\s<>"\']{1,512})', text):
        if '%' not in match[1]:
            continue
        category = _classify(urllib.parse.unquote(match[1]))
        value = urllib.parse.unquote(match[2])
        if category and not PLACEHOLDER.fullmatch(value) and not re.fullmatch(r'\$\{[A-Za-z0-9_.]+\}', value):
            add('encoded_query_credential', 'review', match.start(), field_class=category,
                literal_length=len(value), literal_values_omitted=True)
    for match in re.finditer(r'(?i)\b(?:Authorization|Proxy-Authorization)\s*:\s*(?:Bearer|Basic)\s+([^\s"\'<>]{4,1024})', text):
        if not PLACEHOLDER.fullmatch(match[1]) and not match[1].startswith(('$', '{')):
            add('authorization_header', 'block', match.start(), literal_length=len(match[1]), literal_values_omitted=True)
    for match in re.finditer(r'(?i)\bCookie\s*:\s*([A-Za-z0-9_-]{1,80}=([^\s;"\'<>]{1,512}))', text):
        if not PLACEHOLDER.fullmatch(match[2]) and not match[2].startswith(('$', '{')):
            add('cookie_header', 'block', match.start(), literal_length=len(match[2]), literal_values_omitted=True)

    def scan_segment(segment, base=0, comments_allowed=True):
        suffix = path.lower().rsplit('.', 1)[-1]
        tokens, comments, errors = _lex(segment, sql=suffix == 'sql', js=suffix in {'js', 'mjs', 'cjs', 'jsx', 'ts', 'tsx'})
        pairs = _pairs(tokens)
        if comments_allowed:
            for rule, position in errors:
                add(rule, offset=base + position)
        label_ranges = []
        if path.endswith('/Keys.php'):
            for i in range(len(tokens) - 3):
                if (tokens[i].value.lower() == 'const' and tokens[i + 1].value == 'NAMES'
                        and tokens[i + 2].value == '=' and tokens[i + 3].value == '[' and i + 3 in pairs):
                    label_ranges.append((i + 3, pairs[i + 3]))
        active, contexts = [], {}
        for i, token in enumerate(tokens):
            while active and i > active[-1][0]:
                active.pop()
            if len(active) > 48:
                add('nesting_depth_requires_review', offset=base + token.start)
                return
            parents = [name for _, name in active if name]
            contexts[i] = parents
            if token.value in {'[', '{', '('} and i in pairs:
                back = i - 1
                if token.value == '(' and back >= 0 and tokens[back].value.lower() == 'array':
                    back -= 1
                name = ''
                if back >= 1 and tokens[back].value in {'=', '=>', ':'}:
                    name, extra = _lhs(tokens, back - 1, pairs)
                    name = '_'.join([*extra, name])
                active.append((pairs[i], name))

        bindings, function_returns, return_context = {}, {}, {}
        for i in range(len(tokens) - 2):
            if tokens[i].value.lower() != 'function':
                continue
            named = i + 1
            if tokens[named].value == '&':
                named += 1
            if named + 1 >= len(tokens) or tokens[named].kind != 'identifier' or tokens[named + 1].value != '(':
                continue
            closing = pairs.get(named + 1)
            if closing is None:
                continue
            body = closing + 1
            while body < min(len(tokens), closing + 20) and tokens[body].value not in {'{', ';'}:
                body += 1
            if body >= len(tokens) or tokens[body].value != '{' or body not in pairs:
                continue
            name = tokens[named].value.lower()
            returns = []
            for j in range(body + 1, pairs[body]):
                if tokens[j].value.lower() == 'return':
                    expression = (j + 1, _expression_end(tokens, j + 1, pairs))
                    returns.append(expression)
                    return_context[j] = _classify(tokens[named].value)
            function_returns[name] = returns

        def candidates(start, end, field_class, rule, sink=None, argument=None, resolved=()):
            nonlocal candidate_token_work
            candidate_token_work += 1 + max(0, min(end - start, MAX_EXPR_TOKENS + 1))
            if candidate_token_work > MAX_CANDIDATE_TOKEN_WORK:
                offset = base + (tokens[start].start if start < len(tokens) else 0)
                raise AnalysisWorkLimit(offset)
            if start >= end:
                return
            if end - start > MAX_EXPR_TOKENS:
                add('expression_scan_limit', offset=base + tokens[start].start, field_class=field_class)
                return
            # Inner fields of a collection are inspected with their parent context.
            if tokens[start].value in {'[', '{'} or tokens[start].value.lower() == 'array' and start + 1 < end and tokens[start + 1].value == '(':
                return
            excluded = _literal_references(tokens, start, end, pairs)
            if end - start == 1 and tokens[start].kind == 'identifier':
                reference = tokens[start].value
                if reference in bindings and reference not in resolved and len(resolved) < 8:
                    left, right = bindings[reference]
                    candidates(left, right, field_class, rule, sink, argument, (*resolved, reference))
                    return
            for i in range(start, end):
                token = tokens[i]
                if i in excluded:
                    continue
                if token.kind == 'identifier' and len(resolved) < 8:
                    reference = token.value
                    if reference in bindings and reference not in resolved and (i + 1 >= end or tokens[i + 1].value != '('):
                        candidates(*bindings[reference], field_class, rule, sink, argument, (*resolved, reference))
                    function = reference.lower()
                    function_key = 'function:' + function
                    if (function in function_returns and function_key not in resolved
                            and i + 1 < end and tokens[i + 1].value == '('):
                        for left, right in function_returns[function]:
                            candidates(left, right, field_class, rule, sink, argument, (*resolved, function_key))
                if token.kind not in {'string', 'number'}:
                    continue
                if i + 1 < end and tokens[i + 1].value in {'=>', ':'}:
                    continue
                value = _unquote(token) if token.kind == 'string' else token.value
                if not value or PLACEHOLDER.fullmatch(value):
                    continue
                if token.kind == 'string' and token.value[0] in {'"', '`'} and re.fullmatch(r'\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})|\{\$[A-Za-z_][A-Za-z0-9_]*\}', value):
                    continue
                if field_class == 'authorization' and value.strip().lower() in {'bearer', 'basic', 'digest', 'token'}:
                    continue
                if field_class == 'cookie':
                    trimmed = value.strip()
                    # Cookie construction syntax contains no captured cookie value.
                    if (trimmed in {'=', ';', 'https:', 'http:'}
                            or re.fullmatch(r'[A-Za-z0-9_.-]{1,80}=', trimmed)
                            or re.fullmatch(r'(?is);\s*(?:(?:path|domain|expires|max-age|samesite)\s*=[^;]*|secure|httponly)(?:;\s*(?:(?:path|domain|expires|max-age|samesite)\s*=[^;]*|secure|httponly))*;?', trimmed)):
                        continue
                    if re.fullmatch(r'(?is)[A-Za-z0-9_.-]{1,80}=;\s*(?:(?:path|domain|expires|max-age|samesite)\s*=[^;]*|secure|httponly)(?:;\s*(?:(?:path|domain|expires|max-age|samesite)\s*=[^;]*|secure|httponly))*;?', trimmed):
                        continue
                if (rule == 'literal_assignment' and any(left < i < right for left, right in label_ranges)
                        and re.search('[А-Яа-яЁё]', value) and re.search(r'\s', value)
                        and not re.search(r'[A-Za-z0-9+/=_-]{20,}', value)):
                    add('reviewed_names_label', 'info', base + token.start, literal_values_omitted=True)
                    continue
                if field_class == 'ambiguous':
                    if len(value) < 16 or not re.fullmatch(r'[A-Za-z0-9+/=_:.-]+', value):
                        continue
                    severity = 'review'
                elif field_class == 'cookie':
                    severity = 'review'
                else:
                    severity = 'block'
                metadata = {'field_class': field_class, 'literal_length': len(value), 'literal_values_omitted': True}
                if sink:
                    metadata['sink'] = sink
                if argument is not None:
                    metadata['argument'] = argument
                if resolved:
                    metadata['literal_assignment_resolved'] = True
                if not comments_allowed:
                    metadata['surface'] = 'comment'
                add(rule, severity, base + token.start, **metadata)

        for i, token in enumerate(tokens):
            if i in return_context and return_context[i]:
                candidates(i + 1, _expression_end(tokens, i + 1, pairs), return_context[i], 'secret_function_return')
            if suffix == 'sql' and token.value.lower() == 'identified':
                for j in range(i + 1, min(i + 12, len(tokens) - 1)):
                    if tokens[j].value == ';':
                        break
                    if tokens[j].value.lower() in {'by', 'as'}:
                        candidates(j + 1, _expression_end(tokens, j + 1, pairs), 'password', 'sql_authentication_literal')
                        break
            if suffix == 'sql' and token.value.lower() in {'insert', 'replace'}:
                column_open = i + 1
                while column_open < min(i + 32, len(tokens)) and tokens[column_open].value not in {'(', ';'} and tokens[column_open].value.lower() not in {'values', 'select'}:
                    column_open += 1
                if column_open < len(tokens) and tokens[column_open].value == '(' and column_open in pairs:
                    columns = _arguments(tokens, column_open, pairs)
                    sensitive = {number: _classify(_name(tokens[left])) for number, (left, right) in enumerate(columns)
                                 if right - left == 1 and _classify(_name(tokens[left]))}
                    cursor = pairs[column_open] + 1
                    if sensitive and cursor < len(tokens) and tokens[cursor].value.lower() in {'value', 'values'}:
                        cursor += 1
                        while cursor < len(tokens) and tokens[cursor].value == '(' and cursor in pairs:
                            values = _arguments(tokens, cursor, pairs)
                            for number, category in sensitive.items():
                                if number < len(values):
                                    candidates(*values[number], category, 'sql_sensitive_column_literal')
                            cursor = pairs[cursor] + 1
                            if cursor < len(tokens) and tokens[cursor].value == ',':
                                cursor += 1
                            else:
                                break
            if token.kind == 'string':
                value = _unquote(token)
                if re.match(r'(?i)^(?:mysql|pgsql|sqlsrv|odbc):', value) and re.search(r'(?i)(?:^|[;\s])(?:password|pwd|pass)\s*=\s*[^;\s]+', value):
                    add('dsn_embedded_password', 'block', base + token.start, literal_length=len(value), literal_values_omitted=True)
            if token.value in {'=', '=>', ':'} and i:
                name, extra = _lhs(tokens, i - 1, pairs)
                if token.value == '=' and tokens[i - 1].kind == 'identifier':
                    bindings[tokens[i - 1].value] = (i + 1, _expression_end(tokens, i + 1, pairs))
                field_class = _classify(name, [*contexts[i], *extra])
                if field_class:
                    candidates(i + 1, _expression_end(tokens, i + 1, pairs), field_class, 'literal_assignment')
            if token.kind != 'identifier' or i + 1 >= len(tokens) or tokens[i + 1].value != '(':
                continue
            name = token.value.lower().lstrip('\\').rsplit('\\', 1)[-1]
            args = _arguments(tokens, i + 1, pairs)
            if not args:
                continue
            if name == 'define' and args[0][1] - args[0][0] == 1 and tokens[args[0][0]].kind == 'string' and len(args) >= 2:
                constant_name = _unquote(tokens[args[0][0]])
                bindings[constant_name] = args[1]
                field_class = _classify(constant_name, contexts[i])
                if field_class:
                    candidates(*args[1], field_class, 'define_literal', 'define', 2)
            if name == 'putenv':
                left, right = args[0]
                if left < right and tokens[left].kind == 'string':
                    first, prefix_end = _unquote(tokens[left]), left + 1
                    while ('=' not in first and prefix_end + 1 < right and tokens[prefix_end].value in {'.', '+'}
                           and tokens[prefix_end + 1].kind == 'string' and len(first) <= 128):
                        first += _unquote(tokens[prefix_end + 1])
                        prefix_end += 2
                    environment_name, equals, inline = first.partition('=')
                    field_class = _classify(environment_name)
                    if field_class == 'ambiguous' and _words(environment_name)[-1] in {'key', 'token'}:
                        field_class = 'environment_key'
                    if equals and field_class:
                        if inline and not PLACEHOLDER.fullmatch(inline):
                            add('environment_literal', 'block', base + tokens[left].start,
                                field_class=field_class, sink='putenv', literal_length=len(inline), literal_values_omitted=True)
                        candidates(prefix_end, right, field_class, 'environment_static_expression', 'putenv', 1)
                    elif not equals:
                        add('environment_name_requires_review', offset=base + token.start, sink='putenv')
                else:
                    add('environment_name_requires_review', offset=base + token.start, sink='putenv')
            sinks = {'pdo': (2, 'database_password'), 'mysqli': (2, 'database_password'),
                     'mysqli_connect': (2, 'database_password'), 'mysql_connect': (2, 'database_password'),
                     'mysqli_real_connect': (3, 'database_password'), 'real_connect': (2, 'database_password'),
                     'hash_hmac': (2, 'hmac_key'), 'createhmac': (1, 'hmac_key'),
                     'openssl_encrypt': (2, 'encryption_key'), 'openssl_decrypt': (2, 'encryption_key'),
                     'setcookie': (1, 'cookie'), 'setrawcookie': (1, 'cookie'),
                     'password_hash': (0, 'password'), 'password_verify': (0, 'password'),
                     'ftp_login': (2, 'password'), 'ldap_bind': (2, 'password'), 'imap_open': (2, 'password'),
                     'sodium_crypto_secretbox': (2, 'encryption_key'), 'sodium_crypto_secretbox_open': (2, 'encryption_key'),
                     'createcipheriv': (1, 'encryption_key'), 'createdecipheriv': (1, 'encryption_key')}
            receiver = ''.join(t.value for t in tokens[max(0, i - 6):i]).lower()
            if name == 'sign' and re.search(r'(?:jwt|jsonwebtoken)\.$', receiver):
                sinks[name] = (1, 'signing_key')
            if name in {'encrypt', 'decrypt'} and re.search(r'cryptojs\.(?:aes|des|tripledes|rabbit|rc4)\.$', receiver):
                sinks[name] = (1, 'encryption_key')
            if name == 'curl_setopt' and len(args) >= 3 and any(_classify(_name(t)) == 'password' for t in tokens[slice(*args[1])]):
                candidates(*args[2], 'password', 'call_literal', 'curl_setopt', 3)
            if name in sinks:
                arg_index, field_class = sinks[name]
                named = False
                for start, end in args:
                    if end - start >= 3 and tokens[start + 1].value == ':' and _classify(_name(tokens[start])):
                        candidates(start + 2, end, field_class, 'call_literal', name, arg_index + 1)
                        named = True
                if not named and len(args) > arg_index:
                    candidates(*args[arg_index], field_class, 'call_literal', name, arg_index + 1)
                if any(tokens[j].value == '.' and j + 2 < right and tokens[j + 1].value == '.' and tokens[j + 2].value == '.'
                       for left, right in args for j in range(left, right)):
                    add('call_variadic_requires_review', offset=base + token.start, sink=name)
                if name == 'pdo':
                    for j in range(*args[0]):
                        if tokens[j].kind == 'string':
                            value = _unquote(tokens[j])
                            if re.search(r'(?i)(?:^|[;\s])(?:password|pwd|pass)\s*=\s*[^;\s]+', value):
                                add('dsn_embedded_password', 'block', base + tokens[j].start,
                                    sink='pdo', literal_length=len(value), literal_values_omitted=True)
            if name in {'eval', 'create_function'}:
                add('dynamic_source_requires_review', offset=base + token.start, sink=name)
        if comments_allowed:
            for start, comment in comments:
                if re.search(r'(?i)password|passwd|pwd|secret|api.?key|encryption|\bPDO\b|\bmysqli\b|\bdefine\b', comment):
                    scan_segment(comment, base + start, False)

    try:
        scan_segment(text)
    except AnalysisWorkLimit as stopped:
        finding = {'path': path, 'rule': 'secret.v3.analysis_work_budget_exceeded',
                   'severity': 'review', 'count': 1,
                   'line': bisect.bisect_right(line_starts, stopped.args[0]),
                   'analysis_complete': False, 'candidate_token_work_limit': MAX_CANDIDATE_TOKEN_WORK,
                   'literal_values_omitted': True}
        if len(findings) >= MAX_FINDINGS:
            findings[-1] = finding
        else:
            findings.append(finding)
        return findings
    # Plain env/INI/YAML/unquoted config values do not necessarily form code tokens.
    for match in re.finditer(r'(?m)^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_.-]{0,95})[ \t]*[=:][ \t]*([^\r\n]{1,1024})$', text):
        field_class = _classify(match[1])
        value = match[2].strip()
        if field_class and value and value[0] not in '\'"[{(' and not value.startswith(('$', 'getenv(', 'env(', 'process.env.', 'os.environ')):
            value = re.split(r'[ \t]+[#;]', value, 1)[0].strip()
            if value.lower() in {'null', 'none', 'true', 'false', 'undefined'} or PLACEHOLDER.fullmatch(value):
                continue
            # Bare uppercase names in source are references; config files hold literals.
            suffix = path.lower().rsplit('.', 1)[-1]
            if suffix in {'php', 'js', 'ts', 'py'} and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*;?', value):
                continue
            if field_class != 'ambiguous' or len(value) >= 16:
                add('unquoted_assignment', 'review', match.start(2), field_class=field_class,
                    literal_length=len(value), literal_values_omitted=True)
    if len(seen) > MAX_FINDINGS:
        findings[-1] = {'path': path, 'rule': 'secret.v3.findings_limit', 'severity': 'review',
                        'count': len(seen) - MAX_FINDINGS + 1}
    return findings


scan_secrets = scan_secrets_v3
