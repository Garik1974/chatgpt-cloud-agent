"""Closed pre-transfer predicates for the reviewed external14 exact contents.

Source and finding pins are checked by the caller. Every previous private fact
is reproduced and its complete metadata digest must match the reviewed result.
Unknown fixture components cause a path to remain held. No source value, source
name, or individual value hash is returned. No I/O or project execution occurs.
"""
from collections import Counter
import hashlib
import json
import re


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(ok,code):
    if not ok:raise ValueError(code)


FIXED_DEMO_WORDS=frozenset(('demo mock test testing sample example placeholder dummy not real fake '
    'change me replace your here api key token secret password pass pin client app public private '
    'access refresh sign signature webhook hmac bot shop widget sandbox mango delivery payment '
    'paysys vk tg telegram cdek sdek boxberry yookassa robokassa tbank tinkoff ya pay sbp masked '
    'redacted hidden sk pk sec prod production live new old updated reset login admin user '
    'readonly service id url for only use never unused must be long strong please set invalid '
    'rotate rotated enabled disabled connected disconnected empty none null present missing '
    'v version merchant demoexample').split())


def words_only(value):
    if not value or not value.isalpha():return False
    reachable={0}
    for i in range(len(value)):
        if i not in reachable:continue
        for word in FIXED_DEMO_WORDS:
            if value.startswith(word,i):reachable.add(i+len(word))
    return len(value) in reachable


def fixed_piece(value):
    value=value.lower()
    if words_only(value):return 'fixed_public_demo_words'
    if len(value)>=2 and len(set(value))==1:return 'one_character_padding'
    if value.isdigit():
        if any(value in seed*8 for seed in ('0123456789','1234567890')):return 'fixed_ascending_digits'
        if re.fullmatch(r'20[0-9]{2}',value):return 'public_calendar_year_shape'
        return None
    if value.isalpha() and len(value)>=2 and value in 'abcdefghijklmnopqrstuvwxyz'*4:return 'fixed_ascending_letters'
    if re.fullmatch(r'(?:[a-z][0-9]){2,}',value) and value[::2] in 'abcdefghijklmnopqrstuvwxyz'*4 and value[1::2] in '0123456789'*4:
        return 'fixed_ascending_letter_digit_pairs'
    # Common explicitly descriptive demo fixture spelling, never an entropy or
    # length allowance. Every normalized letter must be a fixed public word.
    normalized=value.translate(str.maketrans({'0':'o','1':'i','3':'e','4':'a','5':'s','7':'t','8':'b'}))
    if normalized!=value and words_only(normalized):return 'fixed_public_demo_words_with_digit_substitution'
    pieces=re.findall('[a-z]+|[0-9]+',value)
    if len(pieces)>1 and ''.join(pieces)==value:
        roles=[fixed_piece(piece) for piece in pieces]
        if all(roles):return 'concatenated_public_words_and_padding'
    return None


def fixture_certificate(value):
    allowed=bool(re.fullmatch(r'[A-Za-z0-9_.:-]{4,128}',value))
    chunks=re.findall('[A-Za-z0-9]+',value)
    kinds=[fixed_piece(chunk) for chunk in chunks]
    return {'complete_fixed_public_fixture':allowed and bool(chunks) and all(kinds),
        'component_count':len(chunks),'recognized_component_categories':dict(Counter(k or 'unrecognized' for k in kinds)),
        'complete_component_metadata':[{'component_index':i,'chars':len(chunk),
            'ascii_letters':sum(c.isascii() and c.isalpha() for c in chunk),
            'digits':sum(c.isdigit() for c in chunk),'category':kind or 'unrecognized'}
            for i,(chunk,kind) in enumerate(zip(chunks,kinds))],
        'unknown_component_count':sum(k is None for k in kinds),'values_and_individual_value_hashes_output':False}


def fresh_literal(row,raw,index,modules):
    module=modules['external14_supplement_facts.py'];v3=modules['scan_secrets_v3.py'];pred=modules['followup_predicates.py']
    targets=[t for t in module['TARGETS'][row['probe_index']] if t['finding_index']==index]
    require(len(targets)==1,'external14_fixture_exact_anchor')
    t=targets[0];text=raw.decode('utf-8');left=t['region_start'];right=t['region_end'] or len(text)
    view=pred['LexicalView'](text[left:right],v3);token=view.tokens[t['token_index']]
    require(token.kind=='string' and token.start<=t['char_offset']-left<token.end,'external14_fixture_token_identity')
    return v3['_unquote'](token)


def prove(row,raw,modules):
    review=row['semantic_review'];index=row['probe_index']
    require(sha(raw)==row['sha256'] and len(raw)==row['size_bytes'],'external14_predicate_source_pin')
    facts=modules['external14_supplement_facts.py']['passive'](raw,row,modules)
    digest=sha(canonical(facts))
    require(digest==review['supplement_canonical_sha256'],'external14_private_facts_changed')
    literal={x['finding_index']:x for x in facts['literal_facts']}
    proof={'repository_path':row['repository_path'],'source_sha256':row['sha256'],
        'supplement_metadata_sha256':digest,'fresh_complete_private_metadata_equal_review':True,
        'native_help_original_v3_region_passes':0,'full_source_original_v3_passes':0,
        'fixture_certificates':[],'all_mandatory_predicates_passed':True,'values_or_individual_value_hashes_output':False}
    if index==1:
        help_facts=modules['external14_static_facts.py']['passive'](raw,row,modules)
        require(sha(canonical(help_facts))==review['primary_passive_canonical_sha256'],'external14_help_native_owners_changed')
        candidates=help_facts['candidate_owner_facts']
        require(len(candidates)==14 and sum('candidate_token_count' in f for f in candidates)==13,'external14_help_candidate_extent')
        for f in candidates:
            if 'candidate_token_count' not in f:continue
            require(f['candidate_list_complete_for_original_document_lexer'] is True and f['candidate_token_count']>0,'external14_help_candidate_incomplete')
            for candidate in f['candidates']:
                owner=candidate['native_owner'];url=candidate['attribute_value_facts']['url_structure']
                require(owner['owner_kind']=='attribute' and owner['public_attribute_name'] in ('href','src')
                    and owner['tag_class'] in ('a','img','link') and owner['entity_decoding_changed_chars'] is False
                    and url['reference_kind'] in ('relative_reference','root_relative')
                    and not any(url[k] for k in ('authority_present','userinfo_present','query_pair_count','fragment_present')),
                    'external14_help_public_reference_predicate')
        native=facts['help_native_proof'];regions=native['native_regions']
        require(len(regions)==3 and native['whole_document_recursive_scan_executed'] is False
            and all(r['full_fresh_original_v3_findings']==[] and r['memo2_ordered_full_equality'] is True
                and r['lexical_error_codes']==[] for r in regions),'external14_help_native_findings_require_review')
        proof['native_help_original_v3_region_passes']=3
        proof['native_help_memo2_region_passes']=3
        proof['complete_public_reference_candidates_verified']=True
        proof['all_native_inline_scripts_fresh_original_v3_clean']=True
    elif index==2:
        require(set(literal)=={0,1} and all(x['value_facts']['chars']==8 and x['value_facts']['mask_chars']==4 for x in literal.values()),'external14_reviewed_mask_representation_changed')
        proof['exact_demo_state_masked_representations']=2
    elif index==3:
        require(all(literal[i]['field_roles'][0]['public_url_property'] is True for i in range(5,10)),'external14_coins_public_url_fields_changed')
    elif index==4:
        require(all(literal[i]['value_facts']['plain_cyrillic_ui_phrase_candidate'] is True for i in (0,1)),'external14_bots_ui_dictionary_changed')
    elif index==5:
        require(literal[0]['value_facts']['all_components_public_fixture_words_or_ordered_sequences'] is True
            and literal[2]['value_facts']['chars']==8 and literal[2]['value_facts']['mask_chars']==4,'external14_mock_pin_or_mask_changed')
    elif index==6:
        require(literal[0]['value_facts']['mask_chars']==4 and literal[0]['value_facts']['chars']==12
            and all(literal[i]['value_facts']['plain_cyrillic_ui_phrase_candidate'] is True for i in (1,2)),'external14_mock_status_display_changed')
    elif index==10:
        query=facts['query_values']
        require(len(query)==1 and query[0]['value_facts']['punctuation_only'] is True and query[0]['value_facts']['chars']==3,'external14_documented_query_marker_changed')
        binding=facts['image_source_bindings'];orig=binding['origins']
        require(len(orig)==1 and orig[0]['expression']['token_count']==1 and len(binding['bindings'])==1
            and binding['bindings'][0]['declarations'][0]['kind']=='parameter'
            and all(f['tokens_complete'] for f in facts['image_containing_functions']),'external14_image_parameter_origin_changed')
        proof['image_source_is_declared_loader_parameter']=True
    elif index==11:
        query=facts['query_values'];description=literal[0]['value_facts']
        require(len(query)==1 and query[0]['value_facts']['cyrillic_letters']==7 and query[0]['value_facts']['ascii_letters']==0
            and query[0]['value_facts']['digits']==0 and description['cyrillic_letters']==82 and description['spaces']==15,'external14_query_help_text_changed')
    elif index==12:
        require(all(literal[i]['value_facts']['plain_cyrillic_ui_phrase_candidate'] is True for i in (3,4,5)),'external14_payment_ui_instructions_changed')
    elif index==13:
        base=facts['base_exact_matches'];templates=facts['finite_input_templates']
        require(len(base)==1 and base[0]['native_tokens_are_password_colon_text_conditional'] is True
            and templates['all_branches_enumerated'] is True and templates['branch_count']==16
            and all(r['html_fragment']['credential_named_input_nonempty_value_count']==0
                and r['html_fragment']['duplicate_attribute_count']==0 and r['html_fragment']['dynamic_template_marker_in_attributes'] is False
                for r in templates['branch_roles']),'external14_finite_input_template_changed')
        proof['all16_finite_input_templates_contain_no_prefilled_secret_value']=True
    pending={5:(3,),12:(0,1,2,6),14:(0,)}.get(index,())
    for finding in pending:
        cert=fixture_certificate(fresh_literal(row,raw,finding,modules))
        proof['fixture_certificates'].append({'full_finding_index':finding,**cert})
        if not cert['complete_fixed_public_fixture']:proof['all_mandatory_predicates_passed']=False
    proof['predicate_completed']=True
    return proof


def self_test():
    require(fixture_certificate('test_D3moS3cr3t')['complete_fixed_public_fixture'],'external14_fixture_substitution')
    require(fixture_certificate('demo2025AA000000000000000000')['complete_fixed_public_fixture'],'external14_fixture_padding')
    require(not fixture_certificate('test_n8Kw3Yp9Qe7R')['complete_fixed_public_fixture'],'external14_fixture_random_rejected')
    require(not fixture_certificate('c0MPLeX!Credential')['complete_fixed_public_fixture'],'external14_fixture_nonvocabulary_rejected')
    require(b'D3moS3cr3t' not in canonical(fixture_certificate('test_D3moS3cr3t')),'external14_fixture_output_private')
    return {'passed':5,'source_bytes_used':False}
