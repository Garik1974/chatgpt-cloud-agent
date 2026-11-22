"""Read-only, exact Markdown review; no transfer or allowance creation.

Inject JOB_ID and INPUT_MANIFEST as reviewed job literals. Only exact pinned
scanner helpers are compiled. Project documents, code fences and inline code
are data; none is imported, compiled, evaluated or executed. A full byte-exact
review copy is emitted only after the frozen gates, complete structural cover
and additional candidate checks pass. Held documents yield metadata only.
"""
import bisect
import collections
import hashlib
import html
import json
import math
import ntpath
import os
from pathlib import Path
import re
import stat
import time
import unicodedata
import urllib.parse

ROOTS = {'КОД ВС интернет магазин/': r'C:\Users\igor_\Desktop\КОД ВС интернет магазин',
         'интернет-магазин/': r'C:\Users\igor_\Desktop\интернет-магазин'}
PINS_SHA = '9438aa0a76183b2a3e490dd0233656a767095aad59d4a1efda8ba1cd1eb3c116'
RECORD_SET_SHA = 'c63629d1849e14d42bc9383e15280c0a4aac42f7516d9dbbe554a7215342075e'
CODE_PINS = {
    'sanitize_export.py': 'ddb06d1747baba0ba4a3c289742894b2910ae53e5aca40c9b77a0a456ba983ae',
    'scan_secrets_v3.py': 'b09d13d01359a238cb9552d3faf673763059229d1b8712e70bd5a64b1f5bdcab',
    'scoped_scan_driver.py': '84879417ea751984a10f582d20bf8002b4d26cfd60c2a374ffae0c2cc94a5dba',
    'source_verifier.py': '012d85d9ece3fb3e14a194bca29e6b5e1b2633b5c9d8b9ba0aa48b68ae0a9f03',
}
LEXER_RULES = {'secret.v3.unterminated_literal', 'secret.v3.unterminated_comment'}
MAX_SOURCE = 128 * 1024
MAX_OUTPUT = 16 * 1024 * 1024
MAX_DETAILS = 256
LANGUAGES = {
    'php': 'php', 'javascript': 'js', 'js': 'js', 'typescript': 'ts', 'ts': 'ts',
    'html': 'html', 'xml': 'xml', 'css': 'css', 'json': 'json', 'jsonc': 'jsonc',
    'sql': 'sql', 'mysql': 'sql', 'python': 'py', 'py': 'py', 'bash': 'sh', 'sh': 'sh',
    'shell': 'sh', 'powershell': 'ps1', 'ps1': 'ps1', 'ini': 'ini', 'conf': 'conf',
    'yaml': 'yaml', 'yml': 'yaml', 'toml': 'toml', 'md': 'md', 'markdown': 'md',
    'text': 'txt', 'txt': 'txt', 'plaintext': 'txt', 'console': 'txt', 'log': 'txt',
    'diff': 'txt', '': 'txt',
}
PLAIN_LANGUAGES = {'', 'text', 'txt', 'plaintext', 'console', 'log', 'diff', 'md', 'markdown'}
SENSITIVE = r'(?:pass(?:word|wd)?|pwd|api[_ -]?(?:key|secret)|secret(?:[_ -]?key)?|access[_ -]?token|refresh[_ -]?token|auth(?:orization|[_ -]?token)?|token|cookie|session(?:[_ -]?id)?|(?:shop\.)?(?:pii|sign|mail)[_ -]?key|парол[а-яё]*|токен[а-яё]*|секрет[а-яё]*|ключ[_ -]*(?:api|доступа))'
ASSIGNED = re.compile(r'(?i)(?<![\w])' + SENSITIVE + r'[\s*`"\']{0,24}(?:=>|=|:|\|)[\s*`"\']{0,24}([^\r\n]{1,512})')
HEADER = re.compile(r'(?i)\b(?:cookie|set-cookie|authorization|proxy-authorization)\s*:\s*([^\r\n]+)')
QUERY = re.compile(r'(?i)[?&;]' + SENSITIVE + r'\s*=\s*([^&\s<>"\']{1,512})')
USERINFO = re.compile(r'(?i)\b[a-z][a-z0-9+.-]{1,20}://[^\s/<>"\']{1,128}:([^\s/<>"\'@]{1,512})@')
OPAQUE = re.compile(r'(?<![A-Za-z0-9_])[A-Za-z0-9_+/=-]{24,}(?![A-Za-z0-9_])')
EXPLICIT_PLACEHOLDER = re.compile(r'(?i)^(?:\*{3,}|\[REDACTED\]|\[MASKED\]|<[^<>\r\n]{1,80}>|\$\{[A-Z_][A-Z0-9_]*\}|YOUR[_ -](?:SECRET|PASSWORD|TOKEN|API[_ -]?KEY|KEY|VALUE)[A-Z0-9_ -]*)$')


def require(condition, code):
    if not condition:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def safe_error(exc):
    code = str(exc) if type(exc) is ValueError and re.fullmatch('[a-z_]{1,100}', str(exc)) else 'review_operation_failed'
    return {'error_type': type(exc).__name__, 'error_code': code}


def namespace(name, raw):
    require(name in CODE_PINS and sha(raw) == CODE_PINS[name], 'helper_code_pin_mismatch')
    result = {'__name__': 'reviewed_markdown_' + name.replace('.', '_')}
    exec(compile(raw.decode('utf-8'), name, 'exec'), result)
    return result


def read_inputs():
    require(os.name == 'nt' and os.environ.get('CLOUD_AGENT_JOB_ID') == JOB_ID
            and re.fullmatch('[a-f0-9]{32}', JOB_ID)
            and os.environ.get('CLOUD_AGENT_STREAM_ID') == 'main'
            and os.environ.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
            and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'runtime_queue_identity_invalid')
    values = {}
    directory = Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
    require(type(INPUT_MANIFEST) is list and len(INPUT_MANIFEST) == 6, 'input_manifest_invalid')
    for entry in INPUT_MANIFEST:
        name = entry['name']
        require(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,160}', name) and name not in values,
                'input_name_invalid')
        p = directory / name
        before = p.lstat()
        require(stat.S_ISREG(before.st_mode) and not stat.S_ISLNK(before.st_mode)
                and not getattr(before, 'st_file_attributes', 0) & 0x400
                and before.st_size == entry['size_bytes'] and before.st_size < 1024 * 1024,
                'input_metadata_invalid')
        raw = p.read_bytes()
        after = p.lstat()
        require((before.st_size, before.st_mtime_ns, before.st_ino) ==
                (after.st_size, after.st_mtime_ns, after.st_ino)
                and len(raw) == entry['size_bytes'] and sha(raw) == entry['sha256'],
                'input_bytes_changed_or_hash_mismatch')
        values[name] = raw
    require(set(values) == set(CODE_PINS) | {'markdown_review_pins.json', 'markdown_review_plan.json'},
            'input_set_not_exact')
    for name, digest in CODE_PINS.items():
        require(sha(values[name]) == digest, 'helper_code_pin_mismatch')
    require(sha(values['markdown_review_pins.json']) == PINS_SHA, 'review_pins_hash_mismatch')
    pins = json.loads(values['markdown_review_pins.json'])
    plan = json.loads(values['markdown_review_plan.json'])
    require(plan.get('schema') == 'online-store-markdown-readonly-review/v1'
            and plan.get('job_id') == JOB_ID and plan.get('stream_id') == 'main'
            and plan.get('queue_repository') == 'Garik1974/chatgpt-cloud-agent' and plan.get('queue_branch') == 'main'
            and plan.get('review_pins_sha256') == PINS_SHA and plan.get('source_record_set_sha256') == RECORD_SET_SHA
            and plan.get('source_roots') == ROOTS and plan.get('source_paths') == 28
            and plan.get('unique_source_hashes') == 14 and plan.get('module_sha256') == CODE_PINS
            and plan.get('maximum_output_bytes') == MAX_OUTPUT
            and plan.get('copy_policy') == 'full_only_after_complete_markdown_coverage_and_no_additional_candidates'
            and plan.get('source_read_only') is True and plan.get('project_code_execution') is False
            and plan.get('github_target_write') is False and plan.get('allowance_creation') is False,
            'review_plan_identity_invalid')
    rows = pins['records']
    require(pins.get('schema') == 'online-store-markdown-lexer-review-pins/v1'
            and pins.get('source_roots') == ROOTS and len(rows) == 28
            and sha(canonical(rows)) == RECORD_SET_SHA, 'source_records_invalid')
    for row in rows:
        name = row['repository_path']
        matches = [p for p in ROOTS if name.startswith(p)]
        require(len(matches) == 1 and name.endswith('.md') and '/ОТЧЁТЫ/' in name,
                'source_outside_exact_markdown_scope')
        prefix = matches[0]
        require(row['source_path'] == ntpath.join(ROOTS[prefix], *name[len(prefix):].split('/'))
                and 0 < row['size_bytes'] <= MAX_SOURCE and row['prior_findings']
                and all(f['path'] == name and f['rule'] in LEXER_RULES and f['severity'] == 'review'
                        for f in row['prior_findings']), 'source_checkpoint_or_findings_invalid')
    return rows, values


def strip_container(line):
    """Recognize bounded fence prefixes; never discard bytes from secret scans."""
    text = line.rstrip('\r\n')
    pos = len(text) - len(text.lstrip(' \t'))
    indent = len(text[:pos].expandtabs(4))
    nested = False
    while pos < len(text) and text[pos] == '>':
        nested = True
        pos += 1
        if pos < len(text) and text[pos] in ' \t':
            pos += 1
    marker = re.match(r'(?:[-+*]|[0-9]{1,9}[.)])[ \t]+', text[pos:])
    if marker:
        nested = True
        pos += marker.end()
    return text[pos:], indent, nested


def markdown_structure(text):
    lines = text.splitlines(keepends=True)
    if not lines and text == '':
        lines = []
    diagnostics, units, uncertainty, sections = [], [], [], 0
    if lines and lines[0].strip() == '---':
        uncertainty.append({'line': 1, 'rule': 'markdown.front_matter_requires_review'})
    active, fence_id, cursor = None, 0, 0
    for number, line in enumerate(lines, 1):
        body, indent, nested = strip_container(line)
        fence = re.fullmatch(r'(`{3,}|~{3,})([^\r\n]*)', body)
        kind, language, current_fence = 'prose', '', None
        if active is not None:
            current_fence, language = active['id'], active['language']
            if (fence and fence[1][0] == active['character'] and len(fence[1]) >= active['length']
                    and not fence[2].strip()):
                kind, active = 'fence_marker', None
            else:
                kind = 'fenced_code'
        elif fence:
            fence_id += 1
            info = fence[2].strip()
            token = info.split()[0].casefold() if info else ''
            language = token if token in LANGUAGES else 'unknown'
            current_fence = fence_id
            if language == 'unknown' or '`' in info and fence[1][0] == '`':
                uncertainty.append({'line': number, 'rule': 'markdown.unsupported_fence_info'})
            if nested or indent > 3:
                uncertainty.append({'line': number, 'rule': 'markdown.nested_or_indented_fence_requires_review'})
            active = {'id': fence_id, 'character': fence[1][0], 'length': len(fence[1]), 'language': language}
            kind = 'fence_marker'
        elif not line.strip():
            kind = 'blank'
        elif indent >= 4 or line.startswith('\t'):
            kind, language = 'indented_code', 'unknown'
        elif re.match(r'#{1,6}(?:[ \t]|$)', body):
            kind = 'heading'
            sections += 1
        elif re.fullmatch(r'(?:=+|-+)[ \t]*', body) and indent <= 3 and not nested and units and units[-1]['kind'] == 'prose':
            # Setext headings use the preceding prose block as their heading.
            sections += 1
            kind = 'heading_marker'
            previous = units[-1]
            previous['kind'], previous['section_id'] = 'heading', sections
            for previous_line in range(previous['start_line'], previous['end_line'] + 1):
                diagnostics[previous_line - 1]['kind'] = 'heading'
                diagnostics[previous_line - 1]['section_id'] = sections
        if kind not in {'fenced_code', 'indented_code', 'fence_marker'} and re.search(r'(?i)<\s*(?:script|style)\b', line):
            uncertainty.append({'line': number, 'rule': 'markdown.raw_executable_html_requires_review'})
        diagnostics.append({'line': number, 'section_id': sections, 'kind': kind, 'fence_id': current_fence,
                            'language': language if kind in {'fenced_code', 'fence_marker', 'indented_code'} else None,
                            'characters': len(line), 'inline_code_spans': 0, 'unmatched_backtick_runs': 0,
                            'ascii_single_quotes': line.count("'"), 'ascii_double_quotes': line.count('"'),
                            'slash_star_markers': line.count('/*'), 'star_slash_markers': line.count('*/')})
        if units and (units[-1]['kind'], units[-1]['fence_id'], units[-1]['section_id']) == (kind, current_fence, sections):
            units[-1]['text'] += line
            units[-1]['end_line'] = number
            units[-1]['end'] += len(line)
        else:
            units.append({'kind': kind, 'language': language, 'fence_id': current_fence,
                          'section_id': sections, 'start_line': number, 'end_line': number,
                          'start': cursor, 'end': cursor + len(line), 'text': line})
        cursor += len(line)
    if active is not None:
        uncertainty.append({'line': len(lines), 'rule': 'markdown.unclosed_fenced_block'})
    require(cursor == len(text) and ''.join(u['text'] for u in units) == text,
            'markdown_coverage_incomplete')
    inline = []
    for unit in units:
        if unit['kind'] not in {'prose', 'heading'}:
            continue
        source = unit['text']
        runs = []
        for match in re.finditer(r'`+', source):
            before = match.start()
            slash_count = 0
            while before > 0 and source[before - 1] == '\\':
                slash_count += 1
                before -= 1
            if slash_count % 2 == 0:
                runs.append(match)
        index = 0
        while index < len(runs):
            opening = runs[index]
            closing_index = next((j for j in range(index + 1, len(runs)) if len(runs[j][0]) == len(opening[0])), None)
            first_line = unit['start_line'] + source.count('\n', 0, opening.start())
            if closing_index is None:
                diagnostics[first_line - 1]['unmatched_backtick_runs'] += 1
                index += 1
                continue
            closing = runs[closing_index]
            last_line = unit['start_line'] + source.count('\n', 0, closing.end())
            body = source[opening.end():closing.start()]
            inline.append({'text': body, 'start_line': first_line, 'end_line': last_line,
                           'delimiter_length': len(opening[0]), 'section_id': unit['section_id']})
            for line_no in range(first_line, last_line + 1):
                diagnostics[line_no - 1]['inline_code_spans'] += 1
            index = closing_index + 1
    return {'units': units, 'inline': inline, 'line_diagnostics': diagnostics,
            'uncertainty': uncertainty, 'line_count': len(lines), 'section_count': sections,
            'fence_count': fence_id, 'coverage_complete': True, 'decoded_characters': len(text)}


def explicit_placeholder(value):
    trimmed = value.strip().strip('`"\' ,;')
    return bool(EXPLICIT_PLACEHOLDER.fullmatch(trimmed))


def text_views(text):
    views = [('plain', text)]
    normalized = unicodedata.normalize('NFKC', text)
    normalized = re.sub('[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]', '', normalized)
    if normalized != text:
        views.append(('unicode_normalized', normalized))
    current = normalized
    for index in range(2):
        decoded = html.unescape(urllib.parse.unquote(current))
        if decoded == current:
            break
        views.append(('decoded_' + str(index + 1), decoded))
        current = decoded
    return views


def extra_candidates(text, base, v3):
    findings, seen = [], set()

    def add(rule, line, view='plain', length=None):
        identity = (rule, line, view)
        if identity in seen:
            return
        seen.add(identity)
        row = {'rule': rule, 'severity': 'review', 'line': line, 'view': view, 'count': 1}
        if length is not None:
            row['candidate_length'] = length
        findings.append(row)

    for line_no, original in enumerate(text.splitlines(), 1):
        for view, line in text_views(original):
            encoded = line.encode('utf-8')
            for label, pattern in base['TOKEN_PATTERNS']:
                if pattern.search(encoded):
                    add('markdown.strong_' + label, line_no, view)
            for label, pattern in v3['STRONG']:
                if pattern.search(line):
                    add('markdown.strong_' + label, line_no, view)
            for rule, pattern in [('header_candidate', HEADER), ('query_candidate', QUERY),
                                  ('url_userinfo_candidate', USERINFO), ('credential_label_value', ASSIGNED)]:
                for match in pattern.finditer(line):
                    if not explicit_placeholder(match[1]):
                        add('markdown.' + rule, line_no, view, len(match[1]))
            for match in OPAQUE.finditer(line):
                value = match[0]
                if explicit_placeholder(value):
                    continue
                counts = collections.Counter(value)
                entropy = -sum((n / len(value)) * math.log2(n / len(value)) for n in counts.values())
                mixed = any(c.islower() for c in value) and any(c.isupper() for c in value)
                alpha_digit = any(c.isalpha() for c in value) and any(c.isdigit() for c in value)
                hex_token = len(value) >= 32 and re.fullmatch('[a-fA-F0-9]+', value)
                if len(value) > 2048 or hex_token or entropy >= 3.5 and (mixed or alpha_digit):
                    add('markdown.opaque_token_requires_review', line_no, view, len(value))
    # A multiline label/value cannot hide behind prose segmentation.
    for view, body in text_views(text):
        for match in ASSIGNED.finditer(body):
            if not explicit_placeholder(match[1]):
                add('markdown.credential_label_value', body.count('\n', 0, match.start()) + 1,
                    view, len(match[1]))
    return findings


def safe_scan_metadata(findings, start_line, category):
    output = []
    for finding in findings:
        rule = finding.get('rule')
        require(isinstance(rule, str) and re.fullmatch('[a-zA-Z0-9_.-]{1,160}', rule), 'scanner_rule_metadata_invalid')
        line = finding.get('line', 1)
        require(type(line) is int and line >= 1, 'scanner_line_metadata_invalid')
        output.append({'rule': rule, 'severity': finding.get('severity', 'review'),
                       'line': start_line + line - 1, 'region': category,
                       'count': finding.get('count', 1)})
    return output


def analyze_markdown(name, raw, prior_findings, base, v3):
    cleaned, changes, base_findings = base['sanitize_bytes'](name, raw)
    full_v3 = v3['scan_secrets_v3'](name, raw)
    known = collections.Counter(canonical(f) for f in prior_findings)
    actual = collections.Counter(canonical(f) for f in base_findings + full_v3)
    require(cleaned == raw and changes == [], 'markdown_unexpected_transformation')
    require(not base_findings and actual == known and full_v3
            and all(f['rule'] in LEXER_RULES for f in full_v3), 'markdown_baseline_not_exact_lexer_only')
    # UTF-8 is the supported export-review subset. Other encodings remain held.
    try:
        text = raw.decode('utf-8-sig', 'strict')
    except UnicodeDecodeError:
        raise ValueError('markdown_encoding_requires_review') from None
    require(not any(ord(c) < 32 and c not in '\t\r\n' for c in text)
            and not any(0x7f <= ord(c) <= 0x9f for c in text), 'markdown_control_characters_require_review')
    require(not re.search(r'\r(?!\n)|[\u2028\u2029]', text), 'markdown_nonstandard_line_endings_require_review')
    structure = markdown_structure(text)
    candidates = extra_candidates(text, base, v3)
    lexer_diagnostics = []
    # Re-scan every raw line independently: a Markdown quote cannot make the
    # generic lexer consume later sections as one literal/comment.
    for number, line in enumerate(text.splitlines(keepends=True), 1):
        for source, scanner in [('base', base['scan_secrets']), ('v3', v3['scan_secrets_v3'])]:
            found = scanner('markdown_review/line.md', line.encode('utf-8'))
            for item in safe_scan_metadata(found, number, 'line_' + source):
                if item['rule'] in LEXER_RULES:
                    lexer_diagnostics.append(item)
                elif item['severity'] in {'review', 'block'}:
                    candidates.append(item)
    for unit in structure['units']:
        if unit['kind'] not in {'fenced_code', 'indented_code'}:
            continue
        language = unit['language']
        suffix = LANGUAGES.get(language, 'txt')
        virtual = 'markdown_review/block.' + suffix
        found = base['scan_secrets'](virtual, unit['text'].encode('utf-8'))
        found += v3['scan_secrets_v3'](virtual, unit['text'].encode('utf-8'))
        for item in safe_scan_metadata(found, unit['start_line'], unit['kind']):
            if item['rule'] in LEXER_RULES and language in PLAIN_LANGUAGES:
                lexer_diagnostics.append(item)
            elif item['severity'] in {'review', 'block'}:
                candidates.append(item)
    for span in structure['inline']:
        virtual = 'markdown_review/inline.txt'
        found = base['scan_secrets'](virtual, span['text'].encode('utf-8'))
        found += v3['scan_secrets_v3'](virtual, span['text'].encode('utf-8'))
        for item in safe_scan_metadata(found, span['start_line'], 'inline_literal_data'):
            if item['rule'] in LEXER_RULES:
                lexer_diagnostics.append(item)
            elif item['severity'] in {'review', 'block'}:
                candidates.append(item)
    unique = {canonical(f): f for f in candidates}
    candidates = list(unique.values())
    locations = []
    for finding in prior_findings:
        number = finding['line']
        diagnostic = structure['line_diagnostics'][number - 1] if 1 <= number <= structure['line_count'] else None
        locations.append({'rule': finding['rule'], 'line': number, 'structural_context': diagnostic})
    eligible = not candidates and not structure['uncertainty'] and structure['coverage_complete']
    return {'full_review_copy_eligible': eligible, 'baseline_lexer_only_exact': True,
            'frozen_full_base_and_strong_gates_rerun': True,
            'baseline_findings': prior_findings, 'baseline_locations': locations,
            'new_candidate_count': len(candidates), 'new_candidates': candidates[:MAX_DETAILS],
            'new_candidate_metadata_truncated': len(candidates) > MAX_DETAILS,
            'structural_uncertainty': structure['uncertainty'][:MAX_DETAILS],
            'structural_uncertainty_count': len(structure['uncertainty']),
            'additional_lexer_diagnostics_count': len(lexer_diagnostics),
            'additional_lexer_diagnostics': lexer_diagnostics[:MAX_DETAILS],
            'coverage_complete': structure['coverage_complete'], 'line_count': structure['line_count'],
            'section_count': structure['section_count'], 'fence_count': structure['fence_count'],
            'inline_code_span_count': len(structure['inline']),
            'decoded_characters': structure['decoded_characters'],
            'line_diagnostics': structure['line_diagnostics'],
            'semantic_false_positive_confirmed': False, 'transfer_allowance_created': False,
            'source_review_required_for_transfer': True}


def main():
    started = time.monotonic()
    rows, values = read_inputs()
    base = namespace('sanitize_export.py', values['sanitize_export.py'])
    v3 = namespace('scan_secrets_v3.py', values['scan_secrets_v3.py'])
    verifier = namespace('source_verifier.py', values['source_verifier.py'])
    scopes = {}
    for prefix, root in ROOTS.items():
        scope = namespace('scoped_scan_driver.py', values['scoped_scan_driver.py'])
        scope['ROOT'], scope['PREFIX'] = Path(root), prefix
        scopes[prefix] = scope
    output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    output.mkdir(parents=True, exist_ok=True)
    writer = next(iter(scopes.values()))['Reports'](output)
    copies, analyses, errors, source_results = {}, {}, 0, []
    copy_bytes = 0
    for row in rows:
        name = row['repository_path']
        scope = scopes[next(prefix for prefix in ROOTS if name.startswith(prefix))]
        result = {'repository_path': name, 'source_sha256': row['sha256'], 'source_size_bytes': row['size_bytes'],
                  'source_mtime_ns': row['mtime_ns'], 'source_git_blob_sha1': row['git_blob_sha1'],
                  'source_files_modified': False, 'review_copy': None}
        try:
            path = verifier['check_source_path'](row, scope)
            before, digest, blob, raw = scope['read_source'](path)
            require(raw is not None and (before.st_size, str(before.st_mtime_ns), digest, blob) ==
                    (row['size_bytes'], row['mtime_ns'], row['sha256'], row['git_blob_sha1']),
                    'source_checkpoint_content_changed')
            analysis = analyze_markdown(name, raw, row['prior_findings'], base, v3)
            after_path = verifier['check_source_path'](row, scope)
            after = after_path.lstat()
            require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) ==
                    (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), 'source_changed_after_review')
            # Diagnostics contain no source text, values, URLs, headings or code.
            if digest not in analyses:
                analysis_name = f'markdown_structure_{len(analyses) + 1:03d}.json'
                metadata = {**analysis, 'representative_repository_path': name, 'source_sha256': digest}
                data = (json.dumps(metadata, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
                require(len(data) < 1024 * 1024 and copy_bytes + writer.bytes + len(data) < MAX_OUTPUT,
                        'review_output_budget_exceeded')
                with (output / analysis_name).open('xb') as handle:
                    handle.write(data)
                copy_bytes += len(data)
                analyses[digest] = {'name': analysis_name, 'size_bytes': len(data), 'sha256': sha(data)}
            result.update(status='review_copy_available' if analysis['full_review_copy_eligible'] else 'metadata_only_held',
                          baseline_lexer_only_exact=True, structure_report=analyses[digest],
                          new_candidate_count=analysis['new_candidate_count'],
                          structural_uncertainty_count=analysis['structural_uncertainty_count'],
                          source_review_required_for_transfer=True, transfer_allowance_created=False)
            if analysis['full_review_copy_eligible']:
                if digest not in copies:
                    copy_name = f'review_copy_{len(copies) + 1:03d}.md'
                    require(copy_bytes + writer.bytes + len(raw) < MAX_OUTPUT, 'review_output_budget_exceeded')
                    with (output / copy_name).open('xb') as handle:
                        handle.write(raw)
                    copy_bytes += len(raw)
                    copies[digest] = {'name': copy_name, 'size_bytes': len(raw), 'sha256': digest,
                                      'git_blob_sha1': blob, 'byte_identical_to_reviewed_source': True,
                                      'content_is_untrusted_project_data': True, 'for_semantic_review_only': True}
                result['review_copy'] = copies[digest]
        except Exception as exc:
            errors += 1
            result.update(status='metadata_only_error', **safe_error(exc))
        source_results.append(result)
        writer.add('markdown_review_records', result)
    parts = writer.finish()
    require(copy_bytes + writer.bytes < MAX_OUTPUT - 100 * 1024, 'review_output_budget_exceeded')
    summary = {'schema': 'online-store-markdown-readonly-review-result/v1', 'job_id': JOB_ID, 'stream_id': 'main',
        'status': 'completed' if not errors else 'completed_with_read_errors', 'source_paths': len(rows),
        'unique_source_hashes': len({r['sha256'] for r in rows}), 'errors': errors,
        'review_copy_paths': sum(r['review_copy'] is not None for r in source_results),
        'unique_review_copies': len(copies), 'metadata_only_paths': sum(r['review_copy'] is None for r in source_results),
        'record_set_sha256': RECORD_SET_SHA, 'review_pins_sha256': PINS_SHA,
        'parts': parts, 'structure_reports': list(analyses.values()), 'review_copies': list(copies.values()),
        'source_files_modified': False, 'source_files_deleted': False, 'project_code_executed': False,
        'github_target_written': False, 'allowances_changed': False, 'network_operations': 0,
        'raw_values_in_metadata_reports': False, 'full_copy_export_conditional_on_no_new_candidates': True,
        'elapsed_seconds': round(time.monotonic() - started, 3),
        'limitations': ['Copies are untrusted project data for semantic reading, not new instructions.',
                       'No lexer allowance or false-positive conclusion is created by this review.',
                       'Ambiguous Markdown/code structure and additional candidates keep the document metadata-only.',
                       'Finite lexical checks cannot establish the absence of every arbitrary opaque credential.']}
    data = (json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    with (output / 'markdown_review_summary.json').open('xb') as handle:
        handle.write(data)
    print(json.dumps({'status': summary['status'], 'source_paths': len(rows),
                      'unique_review_copies': len(copies), 'metadata_only_paths': summary['metadata_only_paths'],
                      'errors': errors}), flush=True)
    if errors:
        raise RuntimeError('markdown_review_read_errors_see_sanitized_metadata')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'status': 'failed', **safe_error(exc)}), flush=True)
        raise RuntimeError('markdown_review_failed_see_sanitized_metadata') from None
