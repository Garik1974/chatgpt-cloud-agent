"""Read-only lexical binding metadata for three exact JS source contents.

This is supplemental analysis, not a scanner or allow-list. It changes no
scanner rule and does not approve any transfer. Values and names stay private.
"""
from collections import Counter

ORIGINS = {38: (141926,), 39: (10169,), 47: (56404,)}
PUBLIC = {
    'URLSearchParams': 'url_query_parser', 'search': 'location_search',
    'get': 'named_getter', 'value': 'input_value', 'csrf': 'csrf_field_name',
    'csrfToken': 'csrf_field_name', 'csrf_token': 'csrf_field_name',
    'X-CSRF-Token': 'csrf_header_name', 'x-csrf-token': 'csrf_header_name',
    'window': 'window', 'document': 'document', 'location': 'location',
    'localStorage': 'local_storage', 'sessionStorage': 'session_storage',
    'getItem': 'storage_get', 'setItem': 'storage_set', 'removeItem': 'storage_remove',
    'parse': 'named_parse', 'JSON': 'json', 'cookie': 'cookie_property',
    'querySelector': 'dom_selector', 'getAttribute': 'dom_attribute_get',
}


def require(ok, code):
    if not ok:
        raise ValueError(code)


class Binder:
    def __init__(self, view):
        self.v = view
        self.t = view.tokens
        self.p = view.pairs
        self.scopes = [view.scope(i) for i in range(len(self.t))]
        self.parents = {}
        self.decls = {}
        self.decl_indexes = set()
        self.unsupported = []
        for s, f in enumerate(view.functions, 1):
            outer = [(n + 1, g) for n, g in enumerate(view.functions)
                     if g['start'] < f['start'] and f['end'] <= g['end']]
            self.parents[s] = min(outer, key=lambda z: z[1]['end'] - z[1]['start'])[0] if outer else 0
            op = next(i for i in range(f['start'] + 1, f['start'] + 5) if self.t[i].value == '(')
            cl = self.p[op]
            for i in range(op + 1, cl):
                if self.t[i].kind == 'identifier':
                    self.add(s, i, 'parameter', None, function_scope=s,
                             parameter_index=f['parameters_private'].index(self.t[i].value))
                elif self.t[i].value != ',':
                    self.unsupported.append({'scope': s, 'token_index': i, 'code': 'complex_parameter'})
            if f['name_private']:
                ni = f['start'] + 1
                prev = self.t[f['start'] - 1].value if f['start'] else ';'
                is_decl = prev in (';', '{', '}')
                self.add(self.parents[s] if is_decl else s, ni,
                         'function_declaration' if is_decl else 'named_function_expression', None,
                         function_scope=s)
        for i, tok in enumerate(self.t):
            if tok.kind == 'identifier' and tok.value in ('let', 'const', 'class', 'with'):
                self.unsupported.append({'scope': self.scopes[i], 'token_index': i, 'code': 'unsupported_' + tok.value})
            if tok.kind == 'symbol' and tok.value == '=>':
                self.unsupported.append({'scope': self.scopes[i], 'token_index': i, 'code': 'unsupported_arrow'})
            if tok.kind == 'identifier' and tok.value == 'eval' and i + 1 < len(self.t) and self.t[i+1].value == '(':
                self.unsupported.append({'scope': self.scopes[i], 'token_index': i, 'code': 'direct_eval'})
            if tok.kind == 'identifier' and tok.value == 'catch':
                self.unsupported.append({'scope': self.scopes[i], 'token_index': i, 'code': 'catch_binding_requires_check'})
            if tok.kind != 'identifier' or tok.value != 'var':
                continue
            j = i + 1
            while j < len(self.t):
                if self.t[j].kind != 'identifier':
                    self.unsupported.append({'scope': self.scopes[i], 'token_index': j, 'code': 'complex_var'})
                    break
                init = None
                k = j + 1
                if k < len(self.t) and self.t[k].value == '=':
                    end = self.expr_end(k + 1)
                    init = (k + 1, end)
                    k = end
                self.add(self.scopes[i], j, 'var', init)
                if k < len(self.t) and self.t[k].value == ',':
                    j = k + 1
                else:
                    break

    def expr_end(self, start):
        i = start
        while i < len(self.t):
            value = self.t[i].value
            if value in (',', ';', ')', ']', '}'):
                return i
            i = self.p[i] + 1 if value in ('(', '[', '{') and i in self.p else i + 1
        return i

    def add(self, scope, i, kind, init, **extra):
        key = (scope, self.t[i].value)
        self.decls.setdefault(key, []).append({'index': i, 'kind': kind, 'init': init, **extra})
        self.decl_indexes.add(i)

    def ancestors(self, scope):
        out = [scope]
        while out[-1]:
            out.append(self.parents[out[-1]])
        return out

    def resolve(self, i):
        name = self.t[i].value
        for scope in self.ancestors(self.scopes[i]):
            if (scope, name) in self.decls:
                return scope, name
        return None

    def is_reference(self, i):
        if self.t[i].kind != 'identifier' or i in self.decl_indexes:
            return False
        if i and self.t[i - 1].value in ('.', '?.'):
            return False
        if i + 1 < len(self.t) and self.t[i + 1].value == ':':
            return False
        return self.t[i].value not in ('function','var','let','const','return','new','if','else','true','false','null','undefined','typeof','try','catch','throw','this','for','while','do','switch','case','break','continue')

    def token(self, i):
        out = self.v.token(i)
        tok = self.t[i]
        if tok.kind == 'identifier' and tok.value in PUBLIC:
            out['supplemental_public_role'] = PUBLIC[tok.value]
        elif tok.kind == 'string':
            val = self.v.v3['_unquote'](tok)
            if val in PUBLIC:
                out['supplemental_public_role'] = PUBLIC[val]
        return out

    def region(self, a, b, limit=192):
        out = {'token_start': a, 'token_end': b, 'token_count': b-a,
               'char_start': self.t[a].start if a < b else None,
               'char_end': self.t[b-1].end if a < b else None,
               'kind_counts': dict(Counter(t.kind for t in self.t[a:b])),
               'tokens_complete': b-a <= limit}
        if b-a <= limit:
            out['tokens'] = [self.token(i) for i in range(a,b)]
        else:
            out['boundary_tokens'] = [self.token(i) for i in list(range(a,min(a+12,b)))+list(range(max(a,b-12),b))]
        out['reference_bindings'] = []
        seen = set()
        for i in range(a,b):
            if not self.is_reference(i):
                continue
            key = self.resolve(i)
            label = (key[0],self.v.ids[key[1]]) if key else ('global', self.v.ids[self.t[i].value])
            if label not in seen:
                seen.add(label)
                out['reference_bindings'].append({'token_index': i, 'binding_scope': key[0] if key else None,
                    'identifier_id': self.v.ids[self.t[i].value],
                    'public_role': PUBLIC.get(self.t[i].value)})
        return out

    def iife(self, scope, parameter_index):
        f = self.v.functions[scope-1]
        j = f['end']
        if j < len(self.t) and self.t[j].value == ')' and self.p.get(j, f['start']) < f['start']:
            j += 1
        if j < len(self.t) and self.t[j].value == '(' and j in self.p:
            args = self.v.v3['_arguments'](self.t,j,self.p)
            if parameter_index < len(args):
                return args[parameter_index]
        return None

    def binding(self, key):
        scope, name = key
        declarations = self.decls[key]
        refs = [i for i,t in enumerate(self.t) if t.kind == 'identifier' and t.value == name
                and self.is_reference(i) and self.resolve(i) == key]
        out = {'scope': scope, 'identifier_id': self.v.ids[name], 'declarations': [],
               'bound_reference_count': len(refs), 'bound_references_complete': len(refs)<=128,
               'bound_references': [], 'issues': []}
        deps = []
        for d in declarations:
            safe = {k:v for k,v in d.items() if k != 'init'}
            if d['init']:
                safe['initializer'] = self.region(*d['init'])
                deps.append(d['init'])
            if d['kind'] == 'parameter':
                inv = self.iife(d['function_scope'], d['parameter_index'])
                if inv:
                    safe['immediate_invocation_argument'] = self.region(*inv)
                    deps.append(inv)
                else:
                    safe['immediate_invocation_argument'] = None
            if d['kind'] in ('function_declaration','named_function_expression'):
                f = self.v.functions[d['function_scope']-1]
                safe['function_body'] = self.region(f['start'],f['end'])
                deps.append((f['start'],f['end']))
            out['declarations'].append(safe)
        for i in refs[:128]:
            assignment = i+1 < len(self.t) and self.t[i+1].value in ('=','+=','-=','*=','/=','++','--')
            item = {'token_index': i, 'scope':self.scopes[i], 'write': assignment,
                    'argument_role': self.v.argument_role(i),
                    'context':self.region(max(0,i-4),min(len(self.t),i+5),limit=9)}
            if assignment and self.t[i+1].value == '=':
                init=(i+2,self.expr_end(i+2));item['assigned_expression']=self.region(*init);deps.append(init)
            out['bound_references'].append(item)
        # Catch clauses only matter when binding this identifier; report all
        # potentially relevant catch syntax conservatively for review.
        applicable=set(self.ancestors(scope))
        out['issues']=[e for e in self.unsupported if e['scope'] in applicable]
        return out,deps


def analyze(raw,row,memo,predicates):
    text=raw.decode('utf-8')
    require(text.encode('utf-8')==raw, 'binding_utf8_roundtrip')
    v=predicates['LexicalView'](text,memo)
    require(not v.errors,'binding_lexical_errors')
    b=Binder(v)
    index=row['original_candidate_index']
    require(index in ORIGINS,'binding_source_scope')
    origins=[]; todo=[]
    for offset in ORIGINS[index]:
        i=v.at(offset)
        require(i is not None and v.tokens[i].value==':','binding_exact_origin')
        end=b.expr_end(i+1)
        origins.append({'char_offset':offset,'property':b.token(i-1),'expression':b.region(i+1,end),
                        'scope_chain':b.ancestors(b.scopes[i])})
        todo.append((i+1,end))
    # Source39 has one flagged literal: independently prove where the namespace
    # binding is used, instead of treating a getter's argument as its return.
    if index==39:
        i=v.at(319)
        require(i is not None and v.tokens[i].kind=='string' and v.tokens[i-1].value=='=', 'binding_namespace_anchor')
        todo.append((i-2,i-1))
    resolved={}; rounds=0
    while todo and len(resolved)<32 and rounds<6:
        active=todo;todo=[];rounds+=1
        for a,z in active:
            for i in range(a,z):
                if not b.is_reference(i) and i not in b.decl_indexes:
                    continue
                key=b.resolve(i)
                if not key or key in resolved:
                    continue
                fact,deps=b.binding(key)
                resolved[key]=fact;todo.extend(deps)
                if len(resolved)>=32:break
            if len(resolved)>=32:break
    return {'schema':'online-store-js-origin-binding-review/v1','source_index':index,
        'source_sha256':row['sha256'],'repository_path':row['repository_path'],
        'origins':origins,'bindings':list(resolved.values()),'dependency_rounds':rounds,
        'dependency_limit_reached':bool(todo),'all_source_names_and_values_omitted':True,
        'source_files_modified':False,'project_code_executed':False,'network_operations':0,
        'scanner_changed':False,'transfer_allowed':False,'automatic_clearance':False,
        'scope_policy':'traditional function parameters and var; unsupported syntax reported, no runtime proof claimed'}


def self_test(memo,predicates):
    v=predicates['LexicalView']('function outer(x){var a="synthetic";function f(x){return x;}return x+a;}',memo)
    b=Binder(v)
    xs=[i for i,t in enumerate(v.tokens) if t.value=='x']
    require(len(xs)==4,'binding_test_xs')
    require(b.resolve(xs[0])==b.resolve(xs[3]) and b.resolve(xs[1])==b.resolve(xs[2])
            and b.resolve(xs[0])!=b.resolve(xs[1]),'binding_test_shadow')
    v2=predicates['LexicalView']('var key="synthetic";function f(){return localStorage.getItem(key);} ',memo)
    b2=Binder(v2)
    ks=[i for i,t in enumerate(v2.tokens) if t.value=='key']
    require(b2.resolve(ks[0])==b2.resolve(ks[1]),'binding_test_global')
    fact,deps=b2.binding(b2.resolve(ks[1]));require(fact['bound_reference_count']==1,'binding_test_refs')
    import json
    require('synthetic' not in json.dumps(fact) and '"key"' not in json.dumps(fact),'binding_test_no_values')
    v3=predicates['LexicalView']('!function(x){return x;}(location.search);',memo)
    b3=Binder(v3);require(b3.iife(1,0) is not None,'binding_test_iife')
    return {'synthetic_only':True,'passed':5,'source_code_executed':False}
