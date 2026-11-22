"""Read-only Markdown diagnostics and fail-closed sanitized review copies.

Source instructions and embedded code are always untrusted data. Metadata
contains only fixed categories, positions, counts and ordinal token labels.
Any optional copy has whole source lines omitted, passes every output gate,
and never becomes a transfer allowance for the original or transformed file.
"""
import collections
import json
import math
import re

MAX_DETAILS = 256
MAX_CONTEXT_TOKENS = 96
LEXER_RULES = {'secret.v3.unterminated_literal','secret.v3.unterminated_comment'}
REDACTABLE_HEURISTICS = {'markdown.opaque_token_requires_review','markdown.credential_label_value'}
MARKER = '[OMITTED]'
BANNER = '# Sanitized review copy\n\nSource lines have been omitted. This copy is only for review; the original source remains held.\n\n'


def require(condition, code):
    if not condition:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def multiset(rows):
    return collections.Counter(canonical(row) for row in rows)


def safe_findings(findings, line_offset=0, region=None):
    output = []
    for item in findings:
        rule = item.get('rule')
        require(isinstance(rule, str) and re.fullmatch('[A-Za-z0-9_.-]{1,160}', rule), 'unexpected_finding_rule')
        require(item.get('severity', 'review') in {'info','review','block'}
                and type(item.get('count', 1)) is int and 0 <= item.get('count', 1) <= 1000000,
                'unexpected_finding_metadata')
        record = {'rule': rule, 'severity': item.get('severity', 'review'), 'count': item.get('count', 1)}
        if type(item.get('line')) is int:
            record['line'] = item['line'] + line_offset
        if region:
            record['region'] = region
        output.append(record)
    return output


def normalize_for_analysis(text):
    """No source write. Preserve a map to original LF-based line numbering."""
    output, anomalies = [], []
    original_line, logical_line, index = 1, 1, 0
    line_origins = [1]
    category_counts = collections.Counter()
    while index < len(text):
        char, code = text[index], ord(text[index])
        category = None
        consume = 1
        if char == '\r' and index + 1 < len(text) and text[index + 1] == '\n':
            replacement, consume = '\n', 2
            category = 'crlf'
        elif char == '\r':
            replacement, category = '\n', 'bare_cr'
        elif code in (0x2028, 0x2029):
            replacement, category = '\n', 'unicode_line_separator' if code == 0x2028 else 'unicode_paragraph_separator'
        elif code < 32 and char not in '\t\n' or 0x7f <= code <= 0x9f:
            replacement, category = ' ', 'c0_control' if code < 32 else 'delete_or_c1_control'
        else:
            replacement = char
        if category:
            category_counts[category] += 1
            if category != 'crlf' and len(anomalies) < MAX_DETAILS:
                anomalies.append({'category': category, 'codepoint': 'U+' + format(code, '04X'),
                                  'character_offset': index, 'original_lf_line': original_line,
                                  'logical_analysis_line': logical_line})
        output.append(replacement)
        original_line += text[index:index + consume].count('\n')
        if replacement == '\n':
            logical_line += 1
            line_origins.append(original_line)
        index += consume
    return ''.join(output), {'category_counts': dict(category_counts), 'anomalies': anomalies,
        'anomaly_details_truncated': sum(v for k, v in category_counts.items() if k != 'crlf') > MAX_DETAILS,
        'original_lf_lines': original_line, 'analysis_lines': logical_line,
        'analysis_line_to_original_lf_line': line_origins,
        'source_bytes_changed': False, 'normalization_is_analysis_only': True}


def inline_spans(text, structure=None):
    """Prose-unit pairs, including newlines; backslash is literal inside code."""
    spans, unmatched = [], []
    units = structure['units'] if structure is not None else [{'kind':'prose','text':text,'start_line':1}]
    for unit in units:
        if unit['kind'] not in {'prose','heading'}:
            continue
        body = unit['text']
        runs, index = list(re.finditer('`+', body)), 0
        while index < len(runs):
            opening = runs[index]
            pos, slashes = opening.start(), 0
            while pos and body[pos - 1] == '\\':
                slashes += 1
                pos -= 1
            if slashes % 2:
                index += 1
                continue
            close_index = next((j for j in range(index + 1, len(runs)) if len(runs[j][0]) == len(opening[0])), None)
            first_line = unit['start_line'] + body.count('\n',0,opening.start())
            if close_index is None:
                unmatched.append({'line': first_line, 'column': opening.start()-body.rfind('\n',0,opening.start()),
                                  'delimiter_length': len(opening[0])})
                index += 1
                continue
            closing = runs[close_index]
            spans.append({'line': first_line, 'end_line': unit['start_line']+body.count('\n',0,closing.start()),
                          'start': opening.end()-body.rfind('\n',0,opening.end())-1,
                          'end': closing.start()-body.rfind('\n',0,closing.start())-1,
                          'body': body[opening.end():closing.start()], 'delimiter_length': len(opening[0])})
            index = close_index + 1
    return spans, unmatched


def inside_span(span, line, start, end):
    return (span['line'] <= line <= span['end_line']
            and (span['line'] != line or span['start'] <= start)
            and (span['end_line'] != line or end <= span['end']))


def shape(value):
    counts = collections.Counter()
    for char in value:
        if char.isspace():
            counts['whitespace'] += 1
        elif 'a' <= char <= 'z':
            counts['ascii_lower'] += 1
        elif 'A' <= char <= 'Z':
            counts['ascii_upper'] += 1
        elif char.isascii() and char.isdigit():
            counts['ascii_digit'] += 1
        elif '\u0400' <= char <= '\u04ff':
            counts['cyrillic'] += 1
        elif char in '_-/.=:':
            counts[{'_':'underscore','-':'hyphen','/':'slash','.':'dot','=':'equals',':':'colon'}[char]] += 1
        else:
            counts['other'] += 1
    classification = ('multiword_prose_shape' if counts['whitespace'] and counts['cyrillic'] else
                      'identifier_shape' if re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$]*', value) else
                      'path_or_hyphenated_shape' if any(counts[k] for k in ('slash','dot','hyphen')) else
                      'opaque_or_other_shape')
    return {'characters': len(value), 'character_class_counts': {k:v for k,v in counts.items() if v},
            'shape_class': classification, 'literal_value_omitted': True, 'value_hash_omitted': True}


def redacted_context(line, v3):
    tokens, comments, errors = v3['_lex'](line)
    ids, result = {}, []
    for token in tokens[:MAX_CONTEXT_TOKENS]:
        if token.kind == 'identifier':
            if token.value not in ids:
                ids[token.value] = len(ids) + 1
            result.append({'kind':'identifier', 'ordinal':ids[token.value], 'characters':len(token.value)})
        elif token.kind in {'string','number','regex'}:
            result.append({'kind':token.kind, 'characters':len(token.value), 'value_omitted':True})
        elif token.kind == 'symbol' and token.value in {'(',')','[',']','{','}',';',',','.',':','=','+','-','*','/','%','!','?','<','>','&','|','^','~','===','!==','=>','->','::','==','!=','<=','>=','??','&&','||'}:
            result.append({'kind':'syntax', 'symbol':token.value})
        else:
            result.append({'kind':'other_token', 'characters':len(token.value)})
    return {'tokens': result, 'token_count': len(tokens), 'truncated': len(tokens) > MAX_CONTEXT_TOKENS,
            'comment_count': len(comments), 'lexer_diagnostic_count':len(errors),
            'arbitrary_names_and_literal_values_omitted':True}


def candidate_shapes(text, candidates, md, v3, spans):
    lines = text.splitlines()
    output = []
    for finding in candidates[:MAX_DETAILS]:
        line_no = finding.get('line', 0)
        if not 1 <= line_no <= len(lines):
            output.append({'finding':finding, 'location_not_resolved':True})
            continue
        line = lines[line_no - 1]
        views = dict(md['text_views'](line))
        view = views.get(finding.get('view', 'plain'))
        occurrences = []
        if view is not None:
            if finding['rule'] == 'markdown.opaque_token_requires_review':
                for match in md['OPAQUE'].finditer(view):
                    value = match[0]
                    if md['explicit_placeholder'](value):
                        continue
                    counter = collections.Counter(value)
                    entropy = -sum(n/len(value)*math.log2(n/len(value)) for n in counter.values())
                    risky = (len(value)>2048 or len(value)>=32 and re.fullmatch('[a-fA-F0-9]+',value)
                             or entropy>=3.5 and (any(c.islower() for c in value) and any(c.isupper() for c in value)
                                                  or any(c.isalpha() for c in value) and any(c.isdigit() for c in value)))
                    if risky:
                        occurrences.append({'start_column':match.start()+1, **shape(value),
                            'inside_inline_code':any(inside_span(s,line_no,match.start(),match.end()) for s in spans)})
            elif finding['rule'] == 'markdown.credential_label_value':
                for match in md['ASSIGNED'].finditer(view):
                    if md['explicit_placeholder'](match[1]):
                        continue
                    prefix = view[match.start():match.start(1)].casefold()
                    category = 'password' if re.search('pass|pwd|парол',prefix) else 'cookie' if 'cookie' in prefix else 'token' if re.search('token|токен',prefix) else 'secret' if re.search('secret|секрет',prefix) else 'key_or_auth_label'
                    occurrences.append({'start_column':match.start(1)+1, 'fixed_label_class':category, **shape(match[1])})
        output.append({'finding':finding, 'candidate_occurrences':occurrences[:32],
                       'candidate_occurrence_count':len(occurrences), 'context':redacted_context(line,v3)})
    return output


def additional_probes(text, base, v3, md, structure, spans):
    extra = md['extra_candidates'](text,base,v3)
    lexical = []
    for view,body in md['text_views'](text):
        found = base['scan_secrets']('md_followup/complete_view.md',body.encode('utf-8')) + v3['scan_secrets_v3']('md_followup/complete_view.md',body.encode('utf-8'))
        for f in safe_findings(found,0,'complete_'+view):
            (lexical if f['rule'] in LEXER_RULES else extra).append(f)
    for number,line in enumerate(text.splitlines(keepends=True),1):
        for view,body in md['text_views'](line):
            found = base['scan_secrets']('md_followup/line.md',body.encode('utf-8')) + v3['scan_secrets_v3']('md_followup/line.md',body.encode('utf-8'))
            for f in safe_findings(found,number-1,'analysis_line_'+view):
                (lexical if f['rule'] in LEXER_RULES else extra).append(f)
    for span in spans:
        found = base['scan_secrets']('md_followup/inline.txt',span['body'].encode('utf-8')) + v3['scan_secrets_v3']('md_followup/inline.txt',span['body'].encode('utf-8'))
        for f in safe_findings(found,span['line']-1,'corrected_inline_data'):
            (lexical if f['rule'] in LEXER_RULES else extra).append(f)
    for unit in structure['units']:
        if unit['kind'] not in {'fenced_code','indented_code'}:
            continue
        suffix = md['LANGUAGES'].get(unit['language'],'txt')
        found = base['scan_secrets']('md_followup/block.'+suffix,unit['text'].encode('utf-8')) + v3['scan_secrets_v3']('md_followup/block.'+suffix,unit['text'].encode('utf-8'))
        for f in safe_findings(found,unit['start_line']-1,'code_block_data'):
            if f['rule'] in LEXER_RULES and unit['language'] in md['PLAIN_LANGUAGES']:
                lexical.append(f)
            else:
                extra.append(f)
    extra = [f for f in extra if f.get('severity') in {'review','block'}]
    return list({canonical(f):f for f in extra}.values()), lexical


def sanitized_copy(text, candidates, structure, md, base, v3, telemetry):
    lines = text.splitlines()
    removed = collections.defaultdict(set)
    for finding in candidates:
        if type(finding.get('line')) is int:
            for number in range(max(1,finding['line']-1), min(len(lines),finding['line']+1)+1):
                removed[number].add('candidate_context')
    for unit in structure['units']:
        if unit['kind'] in {'fenced_code','indented_code','fence_marker'}:
            for number in range(unit['start_line'],unit['end_line']+1):
                removed[number].add('code_region')
    source_spans, unused_unmatched = inline_spans(text, structure)
    for span in source_spans:
        for number in range(span['line'],span['end_line']+1):
            removed[number].add('inline_code_region')
    for number,line in enumerate(lines,1):
        if re.search(md['SENSITIVE'],line,re.I):
            removed[number].add('credential_label_context')
        if any(char in line for char in ('`','"',"'",'<','>','=')) or '/*' in line or '*/' in line:
            removed[number].add('literal_markup_or_code_context')
        if re.search(r'(?i)\b(?:https?|ftp|mailto|file|data|javascript|ssh|mysql|postgres):|\S+@\S+',line):
            removed[number].add('url_or_contact_context')
        if re.search(r'[A-Za-z0-9_+/-]{16,}',line):
            removed[number].add('long_ascii_value_context')
    body='\n'.join(MARKER if number in removed else line for number,line in enumerate(lines,1))+'\n'
    copy=BANNER+body
    encoded=copy.encode('utf-8')
    cleaned,changes,found=base['sanitize_bytes']('md_followup/sanitized_review_copy.md',encoded)
    found+=v3['scan_secrets_v3']('md_followup/sanitized_review_copy.md',encoded)
    found+=telemetry['scan_client_telemetry_extra']('md_followup/sanitized_review_copy.md',encoded,base)
    block=[f for f in safe_findings(found) if f['severity'] in {'review','block'}]
    check_structure=md['markdown_structure'](copy)
    check_spans,unmatched=inline_spans(copy,check_structure)
    additional,lexical=additional_probes(copy,base,v3,md,check_structure,check_spans)
    all_copy_findings=block+additional+[f for f in lexical if f['severity'] in {'review','block'}]
    visible=sum(len(line) for number,line in enumerate(lines,1) if number not in removed)
    valid=(cleaned==encoded and not changes and not all_copy_findings and not check_structure['uncertainty']
           and not unmatched and visible>=100)
    metadata={'eligible_after_output_gates':bool(valid),'source_line_count':len(lines),'omitted_source_lines':len(removed),
              'retained_source_characters':visible,'source_line_to_copy_line_offset':BANNER.count('\n'),
              'line_omissions':[{'source_line':n,'reasons':sorted(reasons)} for n,reasons in sorted(removed.items())],
              'output_gate_findings':all_copy_findings[:MAX_DETAILS], 'output_gate_finding_count':len(all_copy_findings),
              'output_structural_uncertainty_count':len(check_structure['uncertainty']),
              'source_bytes_identical':False,'for_semantic_review_only':True,'transfer_approved':False,
              'source_file_modified':False,'source_instructions_executed':False}
    return encoded if valid else None, metadata


def analyze(name, raw, group, base, v3, md, telemetry):
    cleaned,changes,base_findings=base['sanitize_bytes'](name,raw)
    findings=base_findings+v3['scan_secrets_v3'](name,raw)
    prior=group['representative']['prior_findings']
    require(cleaned==raw and changes==[] and multiset(findings)==multiset(prior)
            and all(f['rule'] in LEXER_RULES for f in findings), 'source_baseline_changed_or_nonlexer')
    supplemental=telemetry['scan_client_telemetry_extra'](name,raw,base)
    require(not supplemental,'source_additional_telemetry_not_clear')
    try:
        original=raw.decode('utf-8-sig','strict')
    except UnicodeDecodeError:
        raise ValueError('source_utf8_encoding_changed') from None
    normalized,format_info=normalize_for_analysis(original)
    structure=md['markdown_structure'](normalized)
    spans,unmatched=inline_spans(normalized,structure)
    additional,lexical=additional_probes(normalized,base,v3,md,structure,spans)
    legacy_exact=False
    if group['previous_status']=='metadata_only_held':
        legacy=md['analyze_markdown'](name,raw,prior,base,v3)
        legacy_exact=(multiset(legacy['new_candidates'])==multiset(group['expected_additional_candidates'])
                      and multiset(legacy['structural_uncertainty'])==multiset(group['expected_structural_uncertainty'])
                      and not legacy['new_candidate_metadata_truncated'])
        require(legacy_exact,'known_prior_markdown_metadata_changed')
    else:
        require(group['previous_status']=='metadata_only_error','prior_status_invalid')
        try:
            md['analyze_markdown'](name,raw,prior,base,v3)
        except ValueError as exc:
            require(str(exc)==group['previous_error_code'],'known_format_diagnostic_changed')
            legacy_exact=True
        else:
            raise ValueError('known_format_diagnostic_disappeared')
    view_line_boundaries_stable=all(body.count('\n')==normalized.count('\n')
        and len(body.splitlines())==len(normalized.splitlines()) for unused,body in md['text_views'](normalized))
    additional_nonheuristic=[f for f in additional if f['rule'] not in REDACTABLE_HEURISTICS]
    html_tags=[]
    for line_no,line in enumerate(normalized.splitlines(),1):
        for match in re.finditer(r'(?i)<\s*(?:script|style)\b',line):
            html_tags.append({'line':line_no,'start_column':match.start()+1,
                'inside_inline_code':any(inside_span(span,line_no,match.start(),match.end()) for span in spans)})
    uncertainty_copy_safe=all(f['rule']=='markdown.raw_executable_html_requires_review'
        and any(tag['line']==f['line'] for tag in html_tags)
        and all(tag['inside_inline_code'] for tag in html_tags if tag['line']==f['line'])
        for f in structure['uncertainty'])
    source_copy_eligible=(group['previous_status']=='metadata_only_held' and legacy_exact
        and not format_info['anomalies'] and not additional_nonheuristic and view_line_boundaries_stable
        and not unmatched and structure['coverage_complete'] and uncertainty_copy_safe)
    copy,copy_metadata=None,{'eligible_after_output_gates':False,'reason':'source_diagnostic_gate_keeps_metadata_only',
                             'for_semantic_review_only':True,'transfer_approved':False}
    if source_copy_eligible:
        copy,copy_metadata=sanitized_copy(normalized,additional,structure,md,base,v3,telemetry)
    contexts=candidate_shapes(normalized,additional,md,v3,spans)
    html_contexts=[]
    for finding in structure['uncertainty']:
        line=finding.get('line',0)
        if finding['rule']=='markdown.raw_executable_html_requires_review' and 1<=line<=len(normalized.splitlines()):
            html_contexts.append({'finding':finding,'tag_positions':[tag for tag in html_tags if tag['line']==line],
                                 'context':redacted_context(normalized.splitlines()[line-1],v3),
                                 'html_rendered_or_executed':False})
    result={'schema':'online-store-remaining-markdown-diagnostic/v1','original_frozen_gates_rerun_unchanged':True,
        'original_findings':prior,'original_lexer_holds_retained':True,'source_transfer_approved':False,
        'source_prior_metadata_exact':legacy_exact,'source_previous_status':group['previous_status'],
        'format_diagnostics':format_info,'analysis_normalization_is_not_source_gate_pass':True,
        'coverage_complete':structure['coverage_complete'],'analysis_lines':structure['line_count'],
        'section_count':structure['section_count'],'fence_count':structure['fence_count'],
        'corrected_inline_span_count':len(spans),'unmatched_inline_markers':unmatched[:MAX_DETAILS],
        'structural_uncertainty':structure['uncertainty'][:MAX_DETAILS],
        'additional_candidates':additional[:MAX_DETAILS],'additional_candidate_count':len(additional),
        'additional_candidates_truncated':len(additional)>MAX_DETAILS,
        'candidate_shapes_and_fully_redacted_contexts':contexts,'html_structural_contexts':html_contexts,
        'additional_lexer_diagnostic_count':len(lexical),'additional_lexer_diagnostics':lexical[:MAX_DETAILS],
        'decoded_view_line_boundaries_stable':view_line_boundaries_stable,
        'sanitized_copy_checks':copy_metadata,'sanitized_review_copy_available':copy is not None,
        'literal_values_or_value_hashes_in_metadata':False,'original_raw_copy_exported':False,
        'automatic_allowance_created':False,'source_instructions_executed':False}
    return result,copy
