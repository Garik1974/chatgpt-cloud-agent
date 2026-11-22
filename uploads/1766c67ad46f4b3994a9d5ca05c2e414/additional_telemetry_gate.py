"""Pure metadata-only checks supplementing the frozen scoped telemetry gate.

No I/O, source execution, mutation, snippets, request URLs or payload output.
This conservative lexical check requires review; it does not remove code or
claim complete JavaScript data-flow analysis. Base helpers are hash-pinned by
the caller. Findings contain only path, rule, severity, line and count.
"""
import bisect
import re

VERSION = 'scoped-additional-client-telemetry/1'
MAX_BYTES = 16 * 1024 * 1024
MAX_TOKENS = 250000
MAX_FINDINGS = 256
CLIENT_KINDS = {'js', 'mjs', 'cjs', 'jsx', 'ts', 'tsx', 'html', 'htm', 'php', 'phtml'}
COLLECTION_ENDPOINT = re.compile(
    r'(?:^|[/_.-])(?:telemetry|analytics|stats?|tracking|track|beacon|collect|pixels?|events?|counter|metrics)(?:[/_.?-]|$)',
    re.I,
)


def _literal(source):
    """Decode a bounded static literal without eval or JavaScript execution."""
    if len(source) < 2 or source[0] not in "'\"`" or source[-1] != source[0] or len(source) > 4098:
        return None
    value = source[1:-1]
    if '${' in value:
        return None
    value = re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m[1], 16)), value)
    value = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), value)
    return re.sub(r'''\\([\\'"`/])''', r'\1', value)


def _property(tokens, position):
    """Return member name/end for dot or literal bracket access."""
    if tokens[position][1] == '.' and position + 1 < len(tokens) and tokens[position + 1][0] == 'identifier':
        return tokens[position + 1][1], position + 2
    if (tokens[position][1] == '[' and position + 2 < len(tokens)
            and tokens[position + 1][0] == 'literal' and tokens[position + 2][1] == ']'):
        return tokens[position + 1][1], position + 3
    return None, position + 1


def _opening(tokens, position):
    if position + 1 < len(tokens) and tokens[position][1] == '?' and tokens[position + 1][1] == '.':
        position += 2
    return position if position < len(tokens) and tokens[position][1] == '(' else None


def _arguments(tokens, opening):
    """Bounded structural argument slicing; literals remain single tokens."""
    level, start, arguments = 0, opening + 1, []
    for position in range(opening + 1, min(len(tokens), opening + 513)):
        kind, value, unused = tokens[position]
        if kind == 'literal':
            continue
        if value in {'(', '[', '{'}:
            level += 1
        elif value in {')', ']', '}'}:
            if level == 0:
                if value != ')':
                    return None, None
                if position > start:
                    arguments.append(tokens[start:position])
                return arguments, position + 1
            level -= 1
        elif value == ',' and level == 0:
            arguments.append(tokens[start:position])
            start = position + 1
    return None, None


def scan_client_telemetry_extra(path, raw, base_namespace):
    """Flag bracket beacons, XHR collection URLs and Image-instance requests."""
    path = str(path).replace('\\', '/')
    if not isinstance(raw, bytes):
        raise TypeError('raw_must_be_bytes')
    if base_namespace['_kind'](path, raw) not in CLIENT_KINDS:
        return []
    if len(raw) > MAX_BYTES:
        return [{'path': path, 'rule': 'telemetry.extra_size_requires_review', 'severity': 'review', 'line': 1, 'count': 1}]
    text = base_namespace['_decode'](raw)
    if text is None:
        return [{'path': path, 'rule': 'telemetry.extra_encoding_requires_review', 'severity': 'review', 'line': 1, 'count': 1}]
    masked, spans = base_namespace['_mask_code'](text)
    tokens = []
    pattern = re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*|[^\s]')
    for match in pattern.finditer(masked):
        value = match[0]
        kind = 'identifier' if re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$]*', value) else 'symbol'
        tokens.append((kind, value, match.start()))
        if len(tokens) > MAX_TOKENS:
            return [{'path': path, 'rule': 'telemetry.extra_token_budget_requires_review', 'severity': 'review', 'line': 1, 'count': 1}]
    for start, end in spans:
        if text[start:start + 1] not in {"'", '"', '`'}:
            continue
        literal = _literal(text[start:end])
        # A dynamic/oversized literal is still one syntactic token; it cannot
        # masquerade as a known property or static collection endpoint.
        tokens.append(('literal', literal, start))
        if len(tokens) > MAX_TOKENS:
            return [{'path': path, 'rule': 'telemetry.extra_token_budget_requires_review', 'severity': 'review', 'line': 1, 'count': 1}]
    tokens.sort(key=lambda token: token[2])
    lines = [0] + [m.end() for m in re.finditer('\n', text)]
    findings, seen, overflow = [], set(), 0

    def add(rule, offset):
        nonlocal overflow
        identity = (rule, offset)
        if identity in seen:
            return
        seen.add(identity)
        if len(findings) >= MAX_FINDINGS - 1:
            overflow += 1
            return
        findings.append({'path': path, 'rule': rule, 'severity': 'review',
                         'line': bisect.bisect_right(lines, offset), 'count': 1})

    image_variables = set()
    inline_image_ends = set()
    for position, token in enumerate(tokens):
        if token[1] != 'new' or position + 1 >= len(tokens):
            continue
        constructor = position + 1
        if (tokens[constructor][1] in {'window', 'globalThis', 'self'} and constructor + 2 < len(tokens)
                and tokens[constructor + 1][1] == '.'):
            constructor += 2
        if tokens[constructor][1] != 'Image':
            continue
        opening = _opening(tokens, constructor + 1)
        if opening is None:
            after = constructor + 1
        else:
            arguments, after = _arguments(tokens, opening)
            if arguments is None:
                add('telemetry.extra_image_structure_requires_review', token[2])
                continue
        assignment = position - 1
        while assignment >= 0 and tokens[assignment][1] == '(':
            assignment -= 1
        if assignment >= 1 and tokens[assignment][1] == '=' and tokens[assignment - 1][0] == 'identifier':
            image_variables.add(tokens[assignment - 1][1])
        while after < len(tokens) and tokens[after][1] == ')':
            after += 1
        inline_image_ends.add(after)
    # Handle simple aliases without trying to execute scopes or expressions.
    for unused in range(2):
        for position in range(2, len(tokens)):
            if (tokens[position][0] == 'identifier' and tokens[position][1] in image_variables
                    and tokens[position - 1][1] == '=' and tokens[position - 2][0] == 'identifier'):
                image_variables.add(tokens[position - 2][1])

    for position, token in enumerate(tokens):
        if token[1] not in {'.', '['}:
            continue
        name, after = _property(tokens, position)
        if not name:
            continue
        opening = _opening(tokens, after)
        if name == 'sendBeacon' and opening is not None:
            add('telemetry.extra_member_send_beacon', token[2])
        if name == 'open' and opening is not None:
            arguments, unused = _arguments(tokens, opening)
            if arguments is not None and len(arguments) >= 2:
                if any(t[0] == 'literal' and t[1] is not None and COLLECTION_ENDPOINT.search(t[1]) for t in arguments[1]):
                    add('telemetry.extra_xhr_collection_endpoint', token[2])
        receiver = position - 1
        if receiver >= 1 and tokens[receiver][1] == '?':
            receiver -= 1
        is_image = position in inline_image_ends or (receiver >= 0 and tokens[receiver][0] == 'identifier'
                                                      and tokens[receiver][1] in image_variables)
        if not is_image:
            continue
        if (name in {'src', 'srcset'} and after < len(tokens) and tokens[after][1] == '='
                and (after + 1 >= len(tokens) or tokens[after + 1][1] != '=')):
            add('telemetry.extra_image_instance_request', token[2])
        if name == 'setAttribute' and opening is not None:
            arguments, unused = _arguments(tokens, opening)
            if arguments and len(arguments[0]) == 1 and arguments[0][0][0] == 'literal' and arguments[0][0][1] in {'src', 'srcset'}:
                add('telemetry.extra_image_instance_request', token[2])
    if overflow:
        findings.append({'path': path, 'rule': 'telemetry.extra_findings_limit', 'severity': 'review', 'line': 1, 'count': overflow})
    return findings
