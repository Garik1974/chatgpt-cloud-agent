"""Native ownership and exact predicates for observed memo2 emissions.

Consumes only metadata from a separate call-only observer and immutable raw
bytes held in memory. No scanner rerun, project execution, network or file I/O.
"""
import collections
import html
import re


def require(ok,code):
    if not ok:
        raise ValueError(code)


def analyze(path,raw,trace,memo2,predicates,html_owners,record):
    text=memo2['_decode'](raw)
    require(isinstance(text,str) and text.encode('utf-8')==raw,'html3_utf8_mapping_required')
    def shape(value,unused):
        return {'chars':len(value),
                'ascii_letters':sum(('a'<=c.lower()<='z') for c in value),
                'cyrillic_letters':sum(('\u0400'<=c<='\u04ff') for c in value),
                'digits':sum(c.isdigit() for c in value),
                'spaces':sum(c.isspace() for c in value),
                'line_breaks':value.count('\n'),'values_output':False}
    core={'value_shape':shape}
    roles={'literal_roles':lambda value,unused,v3:predicates['literal_facts'](value,v3)}
    parser=html_owners['HtmlOwners'](text,core,memo2,roles)
    parser.feed(text)
    parser.close()
    require(not parser.errors,'html3_native_parser_errors')
    require(not any(r.get('closed') is False for r in parser.regions),'html3_unclosed_raw_text')
    views,requests,owner_events,unresolved,selected_regions={},[],[],[],{}

    def view(region):
        key=(region['char_start'],region['char_end'])
        if key not in views:
            views[key]=predicates['LexicalView'](text[key[0]:key[1]],memo2)
        return views[key]

    for emission in trace['emissions']:
        i=emission['finding_index']
        finding=trace['findings'][i]
        offset=emission['char_offset']
        anchor=parser.owner(offset)
        event={'finding_index':i,'char_offset':offset,'line':finding.get('line'),
               'anchor_owner_resolved':anchor is not None,'candidate_intervals':[],
               'native_analysis_does_not_change_scanner_findings':True}
        if anchor is None:
            unresolved.append({'finding_index':i,'reason':'native_owner_unresolved'})
        else:
            event.update({'anchor_owner_kind':anchor['owner_kind'],'anchor_region_id':anchor['region_id']})
            selected_regions[anchor['region_id']]=anchor
            request={'finding_index':i,'rule':finding['rule'],'line':finding.get('line',0),'char_offset':offset}
            kind=anchor['owner_kind']
            if kind=='attribute' and anchor.get('value_present') and anchor['attribute_class'] in {
                    'public_attribute','data_attribute','aria_attribute','other_attribute'}:
                value=html.unescape(text[anchor['value_start_char']:anchor['value_end_char']])
                request.update({'anchor_mode':'html_attribute_value','region':{
                    k:anchor[k] for k in ('public_attribute_name','attribute_class','tag_class',
                        'name_start_char','name_end_char','value_start_char','value_end_char')},
                    'scanner_interval_crosses_native_owners':False})
                request['region']['decoded_value_chars']=len(value)
                requests.append(request)
            elif kind=='script_body':
                native=view(anchor)
                position=native.at(offset-anchor['char_start'])
                if position is None:
                    unresolved.append({'finding_index':i,'reason':'script_anchor_token_unresolved'})
                else:
                    request.update({'anchor_mode':'html_script_token','region_start':anchor['char_start'],
                        'region_end':anchor['char_end'],'expected_token_index':position,
                        'expected_token_kind':native.tokens[position].kind})
                    requests.append(request)
            elif kind=='text':
                request.update({'anchor_mode':'html_text','region':{k:anchor[k] for k in ('char_start','char_end')},
                                'scanner_interval_crosses_native_owners':False})
                requests.append(request)
            else:
                unresolved.append({'finding_index':i,'reason':'native_owner_kind_requires_separate_review',
                                   'owner_kind':kind})
        origin_offset=emission.get('scan_origin_offset')
        if origin_offset is not None:
            origin=parser.owner(origin_offset)
            event['origin_owner_resolved']=origin is not None
            if origin is not None:
                selected_regions[origin['region_id']]=origin
                event['origin_owner_kind']=origin['owner_kind']
                event['origin_region_id']=origin['region_id']
                event['same_native_region_anchor_and_origin']=anchor is not None and anchor['region_id']==origin['region_id']
                if origin['owner_kind']=='script_body':
                    native=view(origin)
                    position=native.at(origin_offset-origin['char_start'])
                    if position is not None:
                        event['native_origin_context']=native.context(position)
                        event['native_origin_region_start']=origin['char_start']
        for chain in emission.get('candidate_ancestry',[]):
            start,end=chain['start_char'],chain['end_char']
            first,last=parser.owner(start),parser.owner(max(start,end-1))
            intersecting=collections.Counter(r['owner_kind'] for r in parser.regions
                if r['char_start']<end and start<r['char_end'])
            event['candidate_intervals'].append({'start_char':start,'end_char':end,
                'field_class':chain.get('field_class'),'rule':chain.get('rule'),
                'same_native_owner_at_ends':first is not None and last is not None and first['region_id']==last['region_id'],
                'intersecting_owner_kind_counts':dict(intersecting),
                'native_expression_boundary_proven':False})
        crosses=any(not c['same_native_owner_at_ends'] for c in event['candidate_intervals'])
        if requests and requests[-1]['finding_index']==i and 'scanner_interval_crosses_native_owners' in requests[-1]:
            requests[-1]['scanner_interval_crosses_native_owners']=crosses
        owner_events.append(event)
    digest=trace['finding_digests']
    predicate_record={**record,'prior_findings':trace['findings'],
                      'prior_full_findings_sha256':digest['ordered_sha256'],'requests':requests}
    observed=predicates['probe'](raw,predicate_record,memo2)
    # This diagnostic freshly traces separately named memo2. It never labels that
    # pass as a fresh original scanner result.
    observed.pop('prior_verified_complete_scan_reused_for_identical_hash',None)
    observed.pop('secret_gates_repeated',None)
    observed.update({
        'schema':'online-store-memo2-native-html-semantics/v1',
        'frozen_original_v3_executed_this_job':False,
        'separately_named_memo2_executed_this_job':True,
        'memo2_scanner_sha256':record['memo2_scanner_sha256'],
        'historical_original_v3_completed_for_this_source':record['historical_original_v3_completed'],
        'source23_original_v3_equivalence_claimed':False,
        'all22_equivalence_evidence_job_id':record['equivalence_job_id'],
        'prior_exact_hash_evidence_job_id':record['evidence_job_id'],
        'finding_count':len(trace['findings']),'ordered_finding_digest':digest['ordered_sha256'],
        'multiset_finding_digest':digest['multiset_sha256'],
        'full_findings':trace['findings'],'exact_emissions':trace['emissions'],
        'native_owner_events':owner_events,'unresolved_semantic_facts':unresolved,
        'selected_native_regions':[selected_regions[k] for k in sorted(selected_regions)],
        'memo2_trace_metadata':{k:v for k,v in trace.items()
                               if k not in ('findings','emissions','finding_digests')},
        'html_passive_summary':{'region_count':len(parser.regions),'parser_errors':parser.errors,
            'selected_script_regions':len(views),'browser_executed':False,
            'unclosed_raw_text_regions':0,'runtime_binding_proven':False},
        'all_original_holds_retained':True,'transfer_allowed':False,
    })
    return observed


def self_test(memo2,predicates,html_owners):
    source=b'<html><head><link href="style.css"></head><body><script>var x=1;</script></body></html>'
    text=source.decode()
    start=text.index('"style.css"')
    origin=text.index('=1')
    f={'path':'synthetic.html','rule':'secret.v3.literal_assignment','severity':'review','line':1,'count':1,
       'field_class':'ambiguous','literal_length':9,'literal_values_omitted':True}
    trace={'findings':[f],'finding_digests':{'count':1,'ordered_sha256':'0'*64,'multiset_sha256':'0'*64},
           'emissions':[{'finding_index':0,'char_offset':start,'scan_origin_offset':origin,
                         'candidate_ancestry':[{'start_char':start,'end_char':origin+2,'field_class':'ambiguous','rule':'literal_assignment'}]}]}
    row={'repository_path':'synthetic.html','sha256':'0'*64,'memo2_scanner_sha256':'0'*64,
         'historical_original_v3_completed':False,'equivalence_job_id':'synthetic','evidence_job_id':'synthetic'}
    out=analyze('synthetic.html',source,trace,memo2,predicates,html_owners,row)
    require(out['native_owner_events'][0]['same_native_region_anchor_and_origin'] is False,'html3_selftest_owner_separation')
    require(out['facts'][0]['public_attribute_name']=='href','html3_selftest_attribute')
    require(out['facts'][0]['literal_facts']['url_structure']['reference_kind']=='relative_reference','html3_selftest_relative_href')
    import json
    serialized=json.dumps(out,ensure_ascii=False)
    require('style.css' not in serialized,'html3_selftest_value_output_guard')
    require(out['frozen_original_v3_executed_this_job'] is False and out['transfer_allowed'] is False,
            'html3_selftest_provenance_and_hold')
    return {'all_passed':True,'case_count':5,'synthetic_only':True,'source_bytes_used':False}
