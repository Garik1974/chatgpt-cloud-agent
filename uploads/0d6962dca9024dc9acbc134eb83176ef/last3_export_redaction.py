"""Only five exact credential literal interiors may change in export memory.

No I/O, project execution, source-value output, or individual-value hashes.
The exact source records, historical findings, and prior private proof are
validated by the caller. All other bytes, quotes, tokens and comments survive.
"""
import hashlib
import re

PLACEHOLDER='YOUR_SECRET'
ANCHORS={
    5: {'source_sha256':'5ce5b735229c6ac819ae23080628e7050fb672ec8af29ecd048a7ec5029725c7',
        'findings':{3:(3958,15119,32)}},
    12:{'source_sha256':'96041b6fae59bb995e572ab55177c9775fe59e7c75a8b6e1fe37c1544551de95',
        'findings':{0:(1796,7566,31),1:(1812,7649,30),6:(11170,41271,35)}},
    14:{'source_sha256':'9c2aaf85278306fd4dd5560c13b4c95ce434bfc7234640769f51b4ca1ee1a9f9',
        'findings':{0:(1753,9689,23)}}}

def require(ok,code):
    if not ok:raise ValueError(code)

def sha(raw):return hashlib.sha256(raw).hexdigest()

def blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def splice_exact(raw,edits):
    ordered=sorted(edits,key=lambda e:e['byte_start'])
    cursor=0;pieces=[];reports=[]
    for edit in ordered:
        start,end=edit['byte_start'],edit['byte_end']
        require(type(start) is int and type(end) is int and cursor<=start<end<=len(raw),'last3_redaction_spans_invalid')
        old=raw[start:end]
        require(b'\n' not in old and b'\r' not in old and old!=PLACEHOLDER.encode(),'last3_redaction_already_done_or_multiline')
        pieces.extend((raw[cursor:start],PLACEHOLDER.encode('ascii')))
        reports.append({**edit,'original_interior_bytes':end-start,'replacement_bytes':len(PLACEHOLDER),
            'replacement_role':'public_scanner_recognized_placeholder','original_value_or_hash_output':False})
        cursor=end
    pieces.append(raw[cursor:]);exported=b''.join(pieces)
    require(exported.count(b'\r')==raw.count(b'\r') and exported.count(b'\n')==raw.count(b'\n'),
        'last3_newline_bytes_changed')
    # Verify inverse patching, using private old bytes in memory only.
    rebuilt=[];old_cursor=new_cursor=0
    for edit in ordered:
        unchanged=edit['byte_start']-old_cursor
        require(exported[new_cursor:new_cursor+unchanged]==raw[old_cursor:edit['byte_start']],
            'last3_nonliteral_prefix_changed')
        rebuilt.extend((exported[new_cursor:new_cursor+unchanged],raw[edit['byte_start']:edit['byte_end']]))
        new_cursor+=unchanged+len(PLACEHOLDER);old_cursor=edit['byte_end']
    rebuilt.append(exported[new_cursor:])
    require(b''.join(rebuilt)==raw,'last3_nonliteral_bytes_changed')
    return exported,reports

def prepare_export(row,raw,modules):
    index=row['probe_index'];source=ANCHORS.get(index)
    require(source is not None and row['sha256']==source['source_sha256']==sha(raw)
        and row['git_blob_sha1']==blob(raw) and row['size_bytes']==len(raw),'last3_exact_source_content_required')
    v3=modules['scan_secrets_v3.py'];base=modules['sanitize_export.py']
    require(v3['PLACEHOLDER'].fullmatch(PLACEHOLDER) is not None
        and base['PLACEHOLDER'].fullmatch(PLACEHOLDER) is not None,'last3_public_placeholder_contract')
    text=raw.decode('utf-8');tokens,comments,errors=v3['_lex'](text,js=True,sql=False)
    require(errors==[],'last3_source_lexical_errors')
    selected_tokens={};old_values=[];edits=[]
    targets=modules['external14_supplement_facts.py']['TARGETS'][index]
    for finding,(token_index,offset,chars) in sorted(source['findings'].items()):
        anchored=[t for t in targets if t['finding_index']==finding]
        require(len(anchored)==1 and anchored[0]['region_start']==0 and anchored[0]['region_end'] is None
            and anchored[0]['token_index']==token_index and anchored[0]['char_offset']==offset,
            'last3_supplement_exact_anchor_changed')
        token=tokens[token_index];value=v3['_unquote'](token)
        require(token.kind=='string' and token.start<=offset<token.end
            and token.value[0] in ('\"',"'") and token.value[-1]==token.value[0]
            and text[token.start:token.end]==token.value and len(value)==chars
            and row['prior_findings'][finding]['literal_length']==chars
            and re.fullmatch('[A-Za-z0-9_.:-]{4,128}',value) is not None,
            'last3_exact_simple_credential_literal_required')
        require(sum(t.kind=='string' and v3['_unquote'](t)==value for t in tokens)==1,
            'last3_credential_literal_has_additional_occurrences')
        a=token.start+1;b=token.end-1
        edits.append({'full_finding_index':finding,'token_index':token_index,
            'char_start':a,'char_end':b,'byte_start':len(text[:a].encode('utf-8')),
            'byte_end':len(text[:b].encode('utf-8'))})
        selected_tokens[token_index]=token.value[0]+PLACEHOLDER+token.value[-1];old_values.append(value)
    exported,report=splice_exact(raw,edits)
    export_text=exported.decode('utf-8');after,after_comments,after_errors=v3['_lex'](export_text,js=True,sql=False)
    require(after_errors==[] and len(after)==len(tokens),'last3_export_lexical_structure_changed')
    for n,(before,now) in enumerate(zip(tokens,after)):
        require(now.kind==before.kind and now.value==selected_tokens.get(n,before.value),
            'last3_unauthorized_token_change')
    require(len(after_comments)==len(comments),'last3_comment_count_changed')
    require(all(value not in export_text and all(t.kind!='string' or v3['_unquote'](t)!=value for t in after)
        for value in old_values),'last3_potential_value_remaining_in_export')
    return exported,{'schema':'online-store-exact-five-export-redactions/v1','repository_path':row['repository_path'],
        'probe_index':index,'source_sha256':row['sha256'],'source_git_blob_sha1':row['git_blob_sha1'],
        'source_size_bytes':len(raw),'export_sha256':sha(exported),'export_git_blob_sha1':blob(exported),
        'export_size_bytes':len(exported),'literal_interiors_replaced':len(edits),'exact_edits':report,
        'only_authorized_literal_interiors_changed':True,'all_other_bytes_preserved':True,
        'quote_bytes_preserved':True,'newline_bytes_preserved':True,'nonselected_token_values_preserved':True,
        'potential_values_absent_from_export':True,'source_files_modified':False,
        'source_values_or_individual_value_hashes_output':False}

def self_test(modules):
    raw=b"//copyright\r\nconst secret='SyntheticCredential'; const title='Keep';\r\n"
    a=raw.index(b'SyntheticCredential');b=a+len(b'SyntheticCredential')
    out,report=splice_exact(raw,[{'byte_start':a,'byte_end':b,'full_finding_index':0,'token_index':4}])
    require(out==raw[:a]+PLACEHOLDER.encode()+raw[b:],'last3_synthetic_exact_splice')
    require(out[:a]==raw[:a] and out.endswith(raw[b:]),'last3_synthetic_outside_preserved')
    require(b'SyntheticCredential' not in repr(report).encode(),'last3_synthetic_no_value_report')
    for module in ('sanitize_export.py','scan_secrets_v3.py','scan_secrets_v3_memo2.py'):
        scanner='scan_secrets' if module=='sanitize_export.py' else 'scan_secrets_v3'
        require(modules[module][scanner]('synthetic.js',b'const secret="YOUR_SECRET";')==[],
            'last3_synthetic_placeholder_recognized')
    for edits in ([{'byte_start':a,'byte_end':b},{'byte_start':a+1,'byte_end':b}],
        [{'byte_start':0,'byte_end':len(raw)}]):
        try:splice_exact(raw,edits)
        except ValueError:pass
        else:raise ValueError('last3_synthetic_unsafe_splice_not_rejected')
    return {'passed':8,'synthetic_bytes_only':True,'source_file_reads':False}
