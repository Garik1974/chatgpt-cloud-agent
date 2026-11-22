"""Read only two pinned files; return lexical/JSON roles without source values."""
import bisect
import collections
import hashlib
import json
import math
import ntpath
import os
from pathlib import Path
import re
import stat

MAX_SOURCE = 16384
MAX_OUTPUT = 2 * 1024 * 1024
ROOTS = {'интернет-магазин': r'C:\Users\igor_\Desktop\интернет-магазин',
         'АДМИНКА интернет магазина': r'C:\Users\igor_\Desktop\АДМИНКА интернет магазина'}
SCOPES = {
 'abba3d2ec7bd4f2a41ab6ed1debbcef4c92296ebe2585303ee6b95becf35e293':
   ('интернет-магазин/ОТЧЁТЫ/05_Нагрузка_данные/sql_after_cache_20261026_122704.json', 4479),
 'c9037a517b2c80489a0b770c3263196b6d850fd8822920c23d1697d59fbdbe10':
   ('АДМИНКА интернет магазина/install/LOCAL_ONLY_FLAGS_OFF.sql', 7976),
}
SQL_WORDS = frozenset('SELECT INSERT IGNORE INTO VALUES VALUE UPDATE SET WHERE IN ON DUPLICATE KEY REPLACE DELETE FROM CREATE TABLE IF NOT EXISTS ALTER ADD COLUMN DROP TRUNCATE AND OR AS NULL TRUE FALSE DEFAULT USE BEGIN COMMIT ROLLBACK START TRANSACTION ENGINE CHARSET COLLATE PRIMARY UNIQUE INDEX VARCHAR TEXT INT INTEGER TINYINT BIGINT DECIMAL FLOAT DOUBLE BOOLEAN CURRENT_TIMESTAMP'.split())
PUBLIC_NAMES = frozenset(('key','value','name','enabled','flag','flags','settings','app_settings','feature_flags',
 'flag_key','flag_value','setting_key','setting_value','config_key','config_value','k','v',
 'id','select_type','table','partitions','type','possible_keys','key_len','ref','rows','filtered','extra',
 'query','queries','sql','plan','explain','result','results','database','cache','metrics','duration',
 'duration_ms','elapsed_ms','count','total','status','success','time','timestamp','data','before','after'))

def require(value, code):
    if not value:
        raise ValueError(code)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')

def strict_json(raw):
    def pairs(values):
        result = {}
        for key, value in values:
            require(key not in result, 'duplicate_json_key')
            result[key] = value
        return result
    def constant(unused):
        raise ValueError('nonfinite_json_value')
    def finite_float(value):
        parsed = float(value)
        require(math.isfinite(parsed), 'nonfinite_json_value')
        return parsed
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite_float)

def string_facts(value, v3):
    return {'chars': len(value), 'empty': value == '', 'fixed_zero': value == '0',
            'fixed_one': value == '1', 'decimal_digits': bool(re.fullmatch('[0-9]+', value)),
            'identifier_grammar': bool(re.fullmatch('[A-Za-z_][A-Za-z0-9_.:-]{0,127}', value)),
            'contains_separating_dot_or_underscore': '.' in value or '_' in value,
            'hex_only': bool(re.fullmatch('[a-fA-F0-9]+', value)),
            'known_placeholder': bool(v3['PLACEHOLDER'].fullmatch(value)),
            'sql_statement_prefix': next((word for word in ('SELECT','INSERT','UPDATE','DELETE','EXPLAIN')
                                          if re.match(r'^\s*'+word+r'\b', value, re.I)), None),
            'value_output': False, 'individual_value_hash_output': False}

def lexical_facts(text, v3, sql):
    tokens, comments, errors = v3['_lex'](text, sql=sql, js=False)
    require(len(tokens) < 12000, 'lexical_token_limit')
    starts = [0] + [m.end() for m in re.finditer('\n', text)]
    private_ids = {}
    def anonymous(value):
        if value not in private_ids:
            private_ids[value] = len(private_ids) + 1
        return private_ids[value]
    rows, statement = [], 1
    statement_counts = collections.Counter()
    statement_keyword = None
    for i, token in enumerate(tokens):
        line = bisect.bisect_right(starts, token.start)
        row = {'index': i, 'line': line, 'char_start': token.start, 'char_end': token.end,
               'kind': token.kind, 'statement': statement}
        if token.kind == 'identifier':
            word = token.value
            if word.upper() in SQL_WORDS:
                row['public_sql_keyword'] = word.upper()
                if statement_keyword is None:
                    statement_keyword = word.upper()
            else:
                row['identifier_id'] = anonymous(word)
                row['public_identifier_role'] = word.lower() if word.lower() in PUBLIC_NAMES else None
                row['sensitive_name_class'] = v3['_classify'](word)
                row['chars'] = len(word)
        elif token.kind == 'string':
            value = v3['_unquote'](token)
            row['equality_id'] = anonymous(value)
            row['quoted_identifier'] = token.value.startswith('`')
            row['facts'] = string_facts(value, v3)
            if row['quoted_identifier']:
                row['public_identifier_role'] = value.lower() if value.lower() in PUBLIC_NAMES else None
                row['sensitive_name_class'] = v3['_classify'](value)
        elif token.kind == 'number':
            row['numeric_facts'] = {'zero': bool(re.fullmatch('0+(?:\\.0+)?', token.value)),
                                    'one': token.value == '1', 'decimal_integer': token.value.isdecimal(),
                                    'chars': len(token.value), 'value_output': False}
        else:
            row['symbol'] = token.value if token.value in set('()[]{};:.,+-*/%<>=!?&|@') | {
                '===','!==','=>','==','!=','<=','>=','??','&&','||','->','::'} else 'other_symbol'
        rows.append(row)
        if token.kind == 'symbol' and token.value == ';':
            statement_counts[statement_keyword or 'unclassified'] += 1
            statement += 1
            statement_keyword = None
    if rows and tokens[-1].value != ';':
        statement_counts[statement_keyword or 'unclassified'] += 1
    return {'token_count': len(tokens), 'tokens': rows, 'comment_count': len(comments),
            'statement_classes': dict(statement_counts),
            'lexer_errors': [{'code': name, 'line': bisect.bisect_right(starts, offset)} for name, offset in errors],
            'all_tokens_represented': len(rows) == len(tokens),
            'all_source_values_omitted': True, 'semantic_clearance_created': False}

def json_facts(text, v3):
    parsed = strict_json(text)
    keys, values, nodes, stack = {}, {}, [], [(parsed, [], None)]
    while stack:
        value, path, parent_key = stack.pop()
        require(len(nodes) < 2000 and len(path) <= 24, 'json_structure_budget')
        row = {'path': path, 'type': type(value).__name__}
        if isinstance(value, dict):
            row['field_count'] = len(value)
            for name, body in reversed(list(value.items())):
                if name not in keys:
                    keys[name] = len(keys) + 1
                step = {'key_id': keys[name], 'public_role': name.lower() if name.lower() in PUBLIC_NAMES else None,
                        'sensitive_name_class': v3['_classify'](name), 'key_chars': len(name)}
                stack.append((body, path+[step], name))
        elif isinstance(value, list):
            row['item_count'] = len(value)
            for index in reversed(range(len(value))):
                stack.append((value[index], path+[{'array_index':index}], parent_key))
        elif isinstance(value, str):
            if value not in values:
                values[value] = len(values) + 1
            row.update(equality_id=values[value], facts=string_facts(value,v3))
            if parent_key and parent_key.lower() in {'query','sql'} and row['facts']['sql_statement_prefix']:
                row['embedded_sql'] = lexical_facts(value,v3,True)
        elif type(value) in (int,float):
            row['numeric_facts'] = {'zero': value == 0, 'one': value == 1, 'negative': value < 0,
                                    'value_output': False}
        elif isinstance(value, bool):
            row['boolean_present'] = True
        elif value is not None:
            raise ValueError('unsupported_json_scalar')
        nodes.append(row)
    return {'strict_parse_complete':True, 'duplicate_keys':False, 'nonfinite_values':False,
            'node_count':len(nodes), 'unique_key_count':len(keys), 'nodes':nodes,
            'all_source_values_omitted':True, 'semantic_clearance_created':False}

def self_tests(v3):
    secret = 'PRIVATE_SYNTHETIC_VALUE_DO_NOT_OUTPUT'
    sql = "INSERT INTO settings (`key`, `value`) VALUES ('feature.example', '0'); SELECT '"+secret+"';"
    facts = lexical_facts(sql,v3,True)
    require(facts['all_tokens_represented'] and not facts['lexer_errors'], 'selftest_sql_complete')
    require(facts['statement_classes']=={'INSERT':1,'SELECT':1}, 'selftest_sql_statements')
    require(any(r.get('facts',{}).get('fixed_zero') for r in facts['tokens']), 'selftest_zero_fact')
    require(secret not in json.dumps(facts) and 'feature.example' not in json.dumps(facts), 'selftest_sql_value_leak')
    jf = json_facts(json.dumps({'query':'SELECT 1','key':secret,'rows':0,'nested':[None,True]}),v3)
    require(jf['strict_parse_complete'] and secret not in json.dumps(jf), 'selftest_json_value_leak')
    require(any('embedded_sql' in n for n in jf['nodes']), 'selftest_embedded_sql')
    for bad in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', '{"a":1e309}'):
        try:
            strict_json(bad)
        except ValueError:
            continue
        raise ValueError('selftest_bad_json_not_rejected')
    return {'passed':True,'cases':10,'synthetic_only':True}

def checked_source(row):
    require(row['sha256'] in SCOPES and SCOPES[row['sha256']]==(row['repository_path'],row['size_bytes']),
            'source_scope_mismatch')
    root_name, relative = row['repository_path'].split('/',1)
    require(row['source_path']==ntpath.join(ROOTS[root_name],*relative.split('/')), 'source_mapping_mismatch')
    path=Path(row['source_path'])
    require(os.name=='nt' and ntpath.normcase(str(path.resolve(strict=True)))==ntpath.normcase(str(path)),
            'source_noncanonical')
    for part in (path,*path.parents):
        info=part.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400,
                'source_reparse_forbidden')
    before=path.stat()
    require(stat.S_ISREG(before.st_mode) and before.st_size==row['size_bytes']<=MAX_SOURCE
            and str(before.st_mtime_ns)==row['mtime_ns'], 'source_metadata_changed')
    with path.open('rb') as handle:
        opened=os.fstat(handle.fileno())
        require((opened.st_dev,opened.st_ino,opened.st_size,opened.st_mtime_ns)==
                (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns), 'source_open_changed')
        raw=handle.read(MAX_SOURCE+1)
        after=os.fstat(handle.fileno())
    final=path.stat()
    require((after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)==
            (final.st_dev,final.st_ino,final.st_size,final.st_mtime_ns)==
            (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns), 'source_read_changed')
    require(len(raw)==row['size_bytes'] and sha(raw)==row['sha256'] and
            hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==row['git_blob_sha1'],
            'source_hash_changed')
    return raw

def run(records, modules, scope, extra, output):
    require(len(records)==2 and {r['sha256'] for r in records}==set(SCOPES), 'exact_two_source_set')
    tests=self_tests(modules['V3'])
    reports=[]
    for index,row in enumerate(records,1):
        raw=checked_source(row)
        clean,changes,findings,held,allowed=scope['inspect_copy'](row['repository_path'],raw,modules,{})
        findings+=extra['scan_client_telemetry_extra'](row['repository_path'],clean,modules['BASE'])
        require(clean==raw and not changes and allowed is False, 'inspected_source_bytes_changed')
        text=raw.decode('utf-8-sig')
        sql=row['repository_path'].endswith('.sql')
        facts={'lexical':lexical_facts(text,modules['V3'],sql)}
        if not sql:
            facts['json']=json_facts(text,modules['V3'])
        require(checked_source(row)==raw, 'source_changed_after_analysis')
        report={'schema':'online-store-two-format-metadata/v1','job_id':os.environ['CLOUD_AGENT_JOB_ID'],
                'source':{k:row[k] for k in ('repository_path','source_path','size_bytes','mtime_ns','sha256','git_blob_sha1')},
                'full_findings':findings, 'full_findings_canonical_sha256':sha(canonical(findings)),
                'prior_full_findings_match':collections.Counter(canonical(f) for f in findings)==
                    collections.Counter(canonical(f) for f in row['prior_findings']),
                'all_frozen_gates_repeated':True,'all_original_holds_retained':True,
                'source_before_after_verified':True,'source_files_modified':False,
                'source_values_exported':False,'individual_value_hashes_exported':False,
                'project_code_executed':False,'database_accessed':False,'network_operations':0,
                'target_written':False,'transfer_allowed':False, 'facts':facts}
        encoded=(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
        require(len(encoded)<=MAX_OUTPUT, 'output_budget_exceeded')
        name='format_facts_%03d.json'%index
        with (output/name).open('xb') as handle:
            handle.write(encoded)
        reports.append({'name':name,'size_bytes':len(encoded),'sha256':sha(encoded),
                        'source_sha256':row['sha256'],'finding_count':len(findings),
                        'prior_full_findings_match':report['prior_full_findings_match']})
    summary={'schema':'online-store-two-format-summary/v1','job_id':os.environ['CLOUD_AGENT_JOB_ID'],
             'stream_id':'main','status':'completed','sources':2,'self_tests':tests,'parts':reports,
             'source_files_modified':False,'source_values_exported':False,'database_accessed':False,
             'project_code_executed':False,'network_operations':0,'target_written':False,'transfer_allowed':False}
    with (output/'format_summary.json').open('x',encoding='utf-8') as handle:
        json.dump(summary,handle,ensure_ascii=False,indent=2)
    print(json.dumps({'status':'completed','sources':2,'transfer_allowed':False}))
