"""Private finite literal/HTML checks for exact external14 source contents.

No source I/O, project execution, source edits, network or automatic allowance.
The public pattern vocabulary below is fixed before reading any source value.
It returns only category/count/position metadata, never compared spellings.
"""
from collections import Counter
import re
import urllib.parse

TARGETS = {2: [{'char_offset': 87842,
      'finding_index': 0,
      'region_end': 94472,
      'region_start': 87051,
      'token_index': 116},
     {'char_offset': 88346,
      'finding_index': 1,
      'region_end': 94472,
      'region_start': 87051,
      'token_index': 220}],
 3: [{'char_offset': 118840,
      'finding_index': 0,
      'region_end': 122936,
      'region_start': 107359,
      'token_index': 2742},
     {'char_offset': 119000,
      'finding_index': 1,
      'region_end': 122936,
      'region_start': 107359,
      'token_index': 2778},
     {'char_offset': 100137,
      'finding_index': 5,
      'region_end': 101214,
      'region_start': 99501,
      'token_index': 18},
     {'char_offset': 100400,
      'finding_index': 6,
      'region_end': 101214,
      'region_start': 99501,
      'token_index': 38},
     {'char_offset': 100623,
      'finding_index': 7,
      'region_end': 101214,
      'region_start': 99501,
      'token_index': 58},
     {'char_offset': 100860,
      'finding_index': 8,
      'region_end': 101214,
      'region_start': 99501,
      'token_index': 78},
     {'char_offset': 101160,
      'finding_index': 9,
      'region_end': 101214,
      'region_start': 99501,
      'token_index': 98}],
 4: [{'char_offset': 1594, 'finding_index': 0, 'region_end': None, 'region_start': 0, 'token_index': 386},
     {'char_offset': 2113, 'finding_index': 1, 'region_end': None, 'region_start': 0, 'token_index': 534},
     {'char_offset': 7797, 'finding_index': 2, 'region_end': None, 'region_start': 0, 'token_index': 1265}],
 5: [{'char_offset': 7677, 'finding_index': 0, 'region_end': None, 'region_start': 0, 'token_index': 1887},
     {'char_offset': 10403, 'finding_index': 2, 'region_end': None, 'region_start': 0, 'token_index': 2683},
     {'char_offset': 15119, 'finding_index': 3, 'region_end': None, 'region_start': 0, 'token_index': 3958}],
 6: [{'char_offset': 32267, 'finding_index': 0, 'region_end': None, 'region_start': 0, 'token_index': 6761},
     {'char_offset': 33153, 'finding_index': 1, 'region_end': None, 'region_start': 0, 'token_index': 6793},
     {'char_offset': 34218, 'finding_index': 2, 'region_end': None, 'region_start': 0, 'token_index': 7052}],
 10: [{'char_offset': 14074, 'finding_index': 0, 'region_end': None, 'region_start': 0, 'token_index': 1144}],
 11: [{'char_offset': 123176,
       'finding_index': 0,
       'region_end': None,
       'region_start': 0,
       'token_index': 31713}],
 12: [{'char_offset': 7566, 'finding_index': 0, 'region_end': None, 'region_start': 0, 'token_index': 1796},
      {'char_offset': 7649, 'finding_index': 1, 'region_end': None, 'region_start': 0, 'token_index': 1812},
      {'char_offset': 7865, 'finding_index': 2, 'region_end': None, 'region_start': 0, 'token_index': 1850},
      {'char_offset': 19922, 'finding_index': 3, 'region_end': None, 'region_start': 0, 'token_index': 5651},
      {'char_offset': 19973, 'finding_index': 4, 'region_end': None, 'region_start': 0, 'token_index': 5655},
      {'char_offset': 20010, 'finding_index': 5, 'region_end': None, 'region_start': 0, 'token_index': 5659},
      {'char_offset': 41271,
       'finding_index': 6,
       'region_end': None,
       'region_start': 0,
       'token_index': 11170}],
 13: [{'char_offset': 65476, 'finding_index': 2, 'region_end': None, 'region_start': 0, 'token_index': 11275},
      {'char_offset': 65831, 'finding_index': 3, 'region_end': None, 'region_start': 0, 'token_index': 11319},
      {'char_offset': 65881,
       'finding_index': 4,
       'region_end': None,
       'region_start': 0,
       'token_index': 11329}],
 14: [{'char_offset': 9689, 'finding_index': 0, 'region_end': None, 'region_start': 0, 'token_index': 1753}]}

PUBLIC_WORDS = frozenset(('demo mock test testing sample example placeholder dummy not real '
    'fake change me replace your here api key token secret password pass pin client app '
    'public private access refresh sign signature webhook hmac bot shop widget sandbox '
    'mango delivery payment paysys vk tg telegram cdek sdek boxberry yookassa robokassa '
    'tbank tinkoff ya pay sbp masked redacted hidden sk pk sec prod production live '
    'new old updated reset login admin user readonly service id url').split())
QUERY_PATTERN = re.compile(r'(?i)[?&](password|passwd|pwd|api[_-]?key|access[_-]?token|secret|auth[_-]?token|token|key)=([^&\s<>"\']{1,512})')


def require(ok, code):
    if not ok:
        raise ValueError(code)


def public_words(value):
    seen = {0}
    for index in range(len(value)):
        if index not in seen:
            continue
        for word in PUBLIC_WORDS:
            if value.startswith(word, index):
                seen.add(index + len(word))
    return len(value) in seen and bool(value)


def component_category(value):
    lower = value.lower()
    if public_words(lower):
        return 'fixed_public_fixture_vocabulary'
    if len(lower) >= 3 and len(set(lower)) == 1:
        return 'one_character_repeated'
    if lower.isdigit() and len(lower) >= 2 and any(lower in seed * 4 for seed in ('0123456789', '1234567890')):
        return 'ascending_digits'
    if lower.isalpha() and len(lower) >= 3 and lower in 'abcdefghijklmnopqrstuvwxyz' * 2:
        return 'ascending_ascii_letters'
    if re.fullmatch(r'(?:[a-z][0-9]){2,}', lower):
        letters, digits = lower[::2], lower[1::2]
        if letters in 'abcdefghijklmnopqrstuvwxyz' * 2 and digits in '0123456789' * 2:
            return 'ascending_interleaved_letters_digits'
    if re.fullmatch(r'(?:[0-9][a-z]){2,}', lower):
        digits, letters = lower[::2], lower[1::2]
        if letters in 'abcdefghijklmnopqrstuvwxyz' * 2 and digits in '0123456789' * 2:
            return 'ascending_interleaved_digits_letters'
    if len(lower) >= 8:
        for unit in range(2, 5):
            if len(lower) % unit == 0 and lower == lower[:unit] * (len(lower) // unit):
                return 'short_block_repeated'
    pieces = re.findall(r'[a-z]+|[0-9]+', lower)
    if len(pieces) > 1 and ''.join(pieces) == lower:
        cats = [component_category(part) if len(part) > 1 else 'unknown' for part in pieces]
        if all(cat != 'unknown' for cat in cats):
            return 'concatenated_public_words_and_ordered_sequences'
    return 'unknown'


def private_value_facts(value):
    require(type(value) is str and len(value) <= 16384, 'supplement_literal_bound')
    chunks = re.findall(r'[A-Za-z0-9]+', value)
    categories = Counter(component_category(chunk) for chunk in chunks)
    stripped_mask = re.sub(r'[*•●▪·]+', '', value)
    plain_cyrillic = bool(re.search('[А-Яа-яЁё]', value)) and not re.search(r'[A-Za-z0-9+/=_-]{16,}', value)
    return {'chars': len(value), 'ascii_letters': sum(c.isascii() and c.isalpha() for c in value),
        'cyrillic_letters': len(re.findall('[А-Яа-яЁё]', value)), 'digits': sum(c.isdigit() for c in value),
        'spaces': sum(c.isspace() for c in value), 'punctuation_only': bool(value) and not any(c.isalnum() for c in value),
        'fixed_ellipsis_not_a_credential': bool(re.fullmatch(r'(?:[.]{2,}|…+)', value)),
        'plain_cyrillic_ui_phrase_candidate': plain_cyrillic,
        'alphanumeric_component_count': len(chunks), 'component_category_counts': dict(categories),
        'all_components_public_fixture_words_or_ordered_sequences': bool(chunks) and not categories['unknown'],
        'mask_chars': len(value) - len(stripped_mask),
        'nonmask_pattern_category': component_category(stripped_mask) if stripped_mask.isascii() and stripped_mask.isalnum() else None,
        'fixed_input_type_role': 'password_input_type' if value == 'password' else 'text_input_type' if value == 'text' else None,
        'values_and_individual_hashes_output': False, 'pattern_alone_is_not_clearance': True}


def name_facts(name):
    lower = name.lower()
    normalized = re.sub('[^a-z]', '', lower)
    return {'public_url_property': lower in ('href','src','url','link','path','route','endpoint','redirect','redirect_url','target_url'),
        'explicit_masked_representation_name': 'masked' in normalized or 'redacted' in normalized,
        'public_ui_text_role': lower if lower in ('label','labels','title','text','texts','tip','tips','hint','hints','placeholder','help','i18n','messages','errors') else None,
        'public_boolean_role': lower if lower in ('enabled','disabled','ready','configured','has_key','has_secret') else None,
        'raw_name_output': False}


def field_facts(view, index):
    tokens = view.tokens
    out = []
    for name_index in (index - 2,):
        if name_index >= 0 and tokens[index - 1].value in (':','=') and tokens[name_index].kind in ('identifier','string'):
            name = view.v3['_unquote'](tokens[name_index]) if tokens[name_index].kind == 'string' else tokens[name_index].value
            out.append({'name_token_index': name_index, 'operator': tokens[index - 1].value, **name_facts(name)})
    for left, right in sorted(((a,b) for a,b in view.pairs.items() if a < index < b and tokens[a].value == '{'), key=lambda pair:pair[1]-pair[0])[:5]:
        if left >= 2 and tokens[left - 1].value in ('=',':') and tokens[left - 2].kind in ('identifier','string'):
            name = view.v3['_unquote'](tokens[left - 2]) if tokens[left - 2].kind == 'string' else tokens[left - 2].value
            out.append({'object_token_start':left, 'object_token_end':right+1, 'name_token_index':left-2, **name_facts(name)})
    return out


def finite_strings(view, start, end):
    """Enumerate only literal concatenation and finite conditional string arms."""
    tokens, pairs = view.tokens, view.pairs
    while start < end and tokens[start].value == '(' and pairs.get(start) == end - 1:
        start, end = start + 1, end - 1
    i, depth, question, colon = start, 0, None, None
    while i < end:
        if tokens[i].value in ('(', '[', '{') and i in pairs:
            i = pairs[i] + 1
            continue
        if tokens[i].value == '?':
            if question is None: question = i
            depth += 1
        elif tokens[i].value == ':' and question is not None:
            depth -= 1
            if depth == 0: colon = i; break
        i += 1
    if question is not None:
        require(colon is not None and all(t.kind == 'identifier' or t.value == '!' for t in tokens[start:question]), 'supplement_conditional_condition_shape')
        return finite_strings(view, question + 1, colon) + finite_strings(view, colon + 1, end)
    result, i = [''], start
    while i < end:
        if tokens[i].kind == 'string':
            values, i = [view.v3['_unquote'](tokens[i])], i + 1
        elif tokens[i].value == '(' and i in pairs:
            closing = pairs[i]
            values, i = finite_strings(view, i + 1, closing), closing + 1
        else:
            raise ValueError('supplement_nonfinite_template_term')
        require(len(result) * len(values) <= 32, 'supplement_finite_branch_bound')
        result = [left + right for left in result for right in values]
        require(all(len(value) <= 16384 for value in result), 'supplement_template_size_bound')
        if i < end:
            require(tokens[i].value == '+', 'supplement_nonconcatenation_operator')
            i += 1
    require(i == end, 'supplement_template_extent')
    return result


def native_help(raw, row, modules):
    v3, memo, trace = (modules[n] for n in ('scan_secrets_v3.py','scan_secrets_v3_memo2.py','memo2_semantic_trace.py'))
    predicates, roles, previous = (modules[n] for n in ('followup_predicates.py','role_completion_predicates.py','external14_static_facts.py'))
    text = raw.decode('utf-8')
    parser = previous['html_parser'](text,v3,predicates,modules['native_html_owners.py'])
    native_regions = [r for r in parser.regions if r['owner_kind'] == 'script_body' and r['char_start'] != r['char_end']]
    require([(r['char_start'],r['char_end']) for r in native_regions] == [(17126,21952),(25316,31309),(56464,80183)],'supplement_native_regions_identity')
    result = []
    for region in native_regions:
        left,right = region['char_start'],region['char_end']
        body = text[left:right].encode('utf-8')
        path = row['repository_path'] + '.native_region_' + str(region['region_id']) + '.js'
        original = v3['scan_secrets_v3'](path,body)
        observed = trace['trace_memo2'](path,body,memo,trace['finding_digests'](original))
        require(observed['findings'] == original,'supplement_native_memo2_original_difference')
        view = predicates['LexicalView'](text[left:right],v3)
        facts, origins = [], set()
        for emission in observed['emissions']:
            index = view.at(emission['char_offset'])
            require(index is not None,'supplement_native_emission_mapping')
            fact = {'emission':emission,'anchor_roles':roles['analyze_anchor'](view,index),'context':view.context(index,10)}
            if view.tokens[index].kind == 'string':fact['private_literal_facts']=private_value_facts(v3['_unquote'](view.tokens[index]))
            facts.append(fact); origins.add(emission['scan_origin_offset'])
        native_origins = []
        for i,t in enumerate(view.tokens[:-1]):
            if t.kind not in ('identifier','string'):continue
            name = v3['_unquote'](t) if t.kind=='string' else t.value
            if v3['_classify'](name) and view.tokens[i+1].value in (':','='):
                native_origins.append({'name_token_index':i,'operator_token_index':i+1,'field_class':v3['_classify'](name)})
                origins.add(view.tokens[i+1].start)
        result.append({'region':region,'native_source_bytes':len(body),'full_fresh_original_v3_findings':original,
            'memo2_ordered_full_equality':True,'exact_roles':facts,'all_native_sensitive_assignment_origins':native_origins,
            'origin_bindings':previous['binder_facts'](view,origins,modules['js_origin_bindings.py']),
            'lexical_error_codes':sorted({e[0] for e in view.errors})})
    return {'native_regions':result,'whole_document_recursive_scan_executed':False,
        'original_v3_native_region_passes':len(result),'memo2_native_region_passes':len(result),
        'native_script_syntax_separately_analyzed':True,'full_original_html_findings_retained':row['prior_findings']}


def passive(raw,row,modules):
    text = raw.decode('utf-8'); index = row['probe_index']
    v3,predicates,roles,previous = (modules[n] for n in ('scan_secrets_v3.py','followup_predicates.py','role_completion_predicates.py','external14_static_facts.py'))
    result={'schema':'online-store-external14-private-supplement/v1','repository_path':row['repository_path'],
        'probe_index':index,'source_sha256':row['sha256'],'full_original_findings':row['prior_findings'],
        'literal_facts':[],'all_original_holds_retained':True,'transfer_allowed':False,
        'source_values_or_individual_value_hashes_output':False}
    if index==1:
        result['help_native_proof']=native_help(raw,row,modules)
        return result
    views={}
    for target in TARGETS.get(index,[]):
        left,right=target['region_start'],target['region_end'] or len(text)
        view=views.setdefault((left,right),predicates['LexicalView'](text[left:right],v3))
        token_index=target['token_index']; t=view.tokens[token_index]
        require(t.kind=='string' and t.start<=target['char_offset']-left<t.end,'supplement_exact_anchor_identity')
        result['literal_facts'].append({**target,'value_facts':private_value_facts(v3['_unquote'](t)),
            'field_roles':field_facts(view,token_index),'native_context':view.context(token_index,3)})
    if index in (10,11):
        result['query_values']=[{'char_offset':m.start(),'field_class':v3['_classify'](m[1]),
            'value_facts':private_value_facts(urllib.parse.unquote(m[2]))} for m in QUERY_PATTERN.finditer(text)]
    if index==10:
        view=views[(0,len(text))]; require([t.value for t in view.tokens[3906:3909]]==['.','src','='],'supplement_image_origin_identity')
        result['image_source_bindings']=previous['binder_facts'](view,[view.tokens[3908].start],modules['js_origin_bindings.py'])
        binder=modules['js_origin_bindings.py']['Binder'](view)
        result['image_containing_functions']=[binder.region(f['start'],f['end'],limit=256) for f in sorted(
            (f for f in view.functions if f['start']<3906<f['end']),key=lambda f:f['end']-f['start'])[:2]]
    if index==13:
        view=views[(0,len(text))]; base=modules['sanitize_export.py']
        base_findings=base['scan_secrets'](row['repository_path'],raw)
        require(base_findings==[f for f in row['prior_findings'] if f['rule'].startswith('secret.') and not f['rule'].startswith('secret.v3.')],'supplement_base_finding_equality')
        matches=[]
        for match in base['ASSIGNMENT'].finditer(text):
            if text.count('\n',0,match.start())+1!=70:continue
            value=(match['dv'] if match['dv'] is not None else match['sv']).strip()
            if len(value)<4 or base['PLACEHOLDER'].fullmatch(value):continue
            a=view.at(match.start()); b=view.at(match.start('dv') if match['dv'] is not None else match.start('sv'))
            matches.append({'match_start':match.start(),'match_end':match.end(),'left_token_index':a,'right_token_index':b,
                'matched_value_is_fixed_text_input_type':value=='text',
                'native_tokens_are_password_colon_text_conditional':a is not None and b==a+2 and a>=2 and
                    v3['_unquote'](view.tokens[a])=='password' and v3['_unquote'](view.tokens[b])=='text'
                    and view.tokens[a-1].value=='?' and view.tokens[a+1].value==':'})
        result['base_exact_matches']=matches;result['full_fresh_base_findings']=base_findings
        args=v3['_arguments'](view.tokens,11289,view.pairs)
        require(len(args)>=3 and args[2][0]<=11319<args[2][1],'supplement_html_argument_identity')
        values=finite_strings(view,*args[2])
        result['finite_input_templates']={'argument_token_start':args[2][0],'argument_token_end':args[2][1],
            'branch_count':len(values),'all_branches_enumerated':True,
            'branch_roles':[roles['string_roles'](value,v3) for value in values],'template_values_output':False}
    return result


def self_test(modules):
    require(component_category('demo')=='fixed_public_fixture_vocabulary','supplement_fixture_public')
    require(component_category('A1B2C3')=='ascending_interleaved_letters_digits','supplement_fixture_sequence')
    require(component_category('kM7pQ9Xr')=='unknown','supplement_fixture_random_rejected')
    require(private_value_facts('...')['fixed_ellipsis_not_a_credential'],'supplement_fixture_ellipsis')
    v3=modules['scan_secrets_v3.py']; pred=modules['followup_predicates.py']
    view=pred['LexicalView']("'a'+(flag?'b':'c')+'d'",v3)
    require(finite_strings(view,0,len(view.tokens))==['abd','acd'],'supplement_fixture_finite_template')
    require(name_facts('api_key_masked')['explicit_masked_representation_name'],'supplement_fixture_mask_field')
    encoded=repr(private_value_facts('demo_A1B2C3')).encode()
    require(b'A1B2C3' not in encoded,'supplement_fixture_privacy')
    return {'passed':7,'source_values_output':False,'synthetic_only':True}
