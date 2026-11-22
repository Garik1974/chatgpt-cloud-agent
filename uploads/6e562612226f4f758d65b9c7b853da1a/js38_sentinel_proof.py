"""Exact supplemental sentinel predicate; no I/O, scanner edits or approval.

The source SHA and accepted binding metadata establish lexical identity. This
check resolves the one missing equality fact without exporting literal values.
"""
import hashlib

SOURCE_SHA='3c79fcb70d38ab7367d0ade55546b87afa5f16638515ebb65ea830eb69674e5f'
SOURCE_GIT='07c3ce5f85a3d38b57798e213623098f6981b37d'


def require(ok, code):
    if not ok:
        raise ValueError(code)


def prove(raw, scanner):
    require(type(raw) is bytes and len(raw)==174858 and hashlib.sha256(raw).hexdigest()==SOURCE_SHA
            and hashlib.sha1(b'blob 174858\0'+raw).hexdigest()==SOURCE_GIT, 'js38_exact_source_pin')
    text=raw.decode('utf-8')
    tokens,comments,errors=scanner['_lex'](text,js=True,sql=False)
    require(not errors and len(tokens)>36688,'js38_exact_lexer_shape')
    p=scanner['_pairs'](tokens)
    expected={36377:'new',36378:'URLSearchParams',36379:'(',36380:'location',36381:'.',
        36382:'search',36383:')',36385:'.',36386:'get',36387:'(',36389:')',36390:'||',
        36428:'function',36429:'(',36431:')',36484:'if',36485:'(',36487:'!==',36489:')',
        36490:'{',36544:':',36619:'encodeURIComponent'}
    require(all(tokens[i].value==value for i,value in expected.items()),'js38_expected_public_syntax')
    require(tokens[36543].kind=='identifier' and scanner['_classify'](tokens[36543].value)=='token',
            'js38_origin_field_class')
    fallback,guard=tokens[36418],tokens[36486]
    require(fallback.kind=='string' and guard.kind=='string','js38_sentinel_literals')
    left,right=scanner['_unquote'](fallback),scanner['_unquote'](guard)
    require(len(left)==3 and left==right,'js38_sentinel_equality')
    parameter=tokens[36430]
    require(parameter.kind=='identifier' and all(tokens[i].kind=='identifier' and
        tokens[i].value==parameter.value for i in (36488,36545,36623)), 'js38_parameter_identity')
    require(p[36485]==36489 and p[36490]==36659 and
            36490<36545<36623<36659, 'js38_guard_encloses_uses')
    # The catch occurs before the guard, so its local binding cannot shadow
    # either guarded token use. Its literal contents remain private.
    require(tokens[36455].value=='catch' and tokens[36456].value=='(' and
            p[36456]+1 in p and tokens[p[36456]+1].value=='{' and
            p[p[36456]+1]<36484,'js38_catch_outside_guarded_uses')
    return {'schema':'online-store-js38-sentinel-proof/v1',
        'source_sha256':SOURCE_SHA,'source_git_blob_sha1':SOURCE_GIT,
        'evidence_job_id':'30fc32034e3345928a26e7fc2991d161',
        'fallback_and_guard_literal_equal':True,
        'fallback_rejected_before_token_and_uri_uses':True,
        'actual_binding_runtime_url_query_or_rejected_sentinel':True,
        'origin_false_cross_scope_findings':62,
        'source_values_output':False,'source_files_modified':False,
        'scanner_changed':False,'transfer_allowed':False}
