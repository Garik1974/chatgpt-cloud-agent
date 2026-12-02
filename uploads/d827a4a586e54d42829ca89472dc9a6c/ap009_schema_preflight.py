"""Bounded AP009 schema/one public feature-enum preflight; no financial rows or mutations."""
import contextlib
import hashlib
import json
import os
import re
import socket
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

JOB_ID = 'd827a4a586e54d42829ca89472dc9a6c'

class Stop(Exception):
    pass

class Discard:
    def write(self, value):
        return len(value)

    def flush(self):
        pass

def require(value, code):
    if not value:
        raise Stop(code)

def shape(value):
    """Only top-level key/type names; never repr or arbitrary response values."""
    if type(value) is not dict:
        return {"type": type(value).__name__}
    fields = []
    for key, val in list(value.items())[:30]:
        safe = key if type(key) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", key) else "OMITTED_FIELD"
        fields.append({"key": safe, "type": type(val).__name__})
    return {"type": "dict", "fields": fields, "more_fields": len(value) > 30}

def index_columns(raw):
    # Whole-column unique keys only. Prefix/expression indexes do not prove uniqueness.
    parts = raw.split(",")
    cols = []
    for part in parts:
        m = re.fullmatch(r"\s*`([A-Za-z_][A-Za-z0-9_]*)`\s*(?:ASC|DESC)?\s*", part, re.I)
        require(m is not None, "SCHEMA_INDEX_UNSUPPORTED")
        cols.append(m.group(1))
    return cols

def metadata(table, create_sql):
    """Parse canonical SHOW CREATE TABLE metadata; redact all string literals."""
    require(type(create_sql) is str and 0 < len(create_sql.encode("utf-8")) <= 131072, "SCHEMA_CREATE_SQL_SHAPE")
    require(re.match(r"\s*CREATE TABLE `" + re.escape(table) + r"`\s*\(", create_sql, re.I), "SCHEMA_CREATE_TABLE_MISMATCH")
    literal = r"'(?:\\.|''|[^'\\])*'|\"(?:\\.|\"\"|[^\"\\])*\""
    redacted = re.sub(literal, "'<redacted_literal>'", create_sql)
    columns, unique_keys, foreign_keys = {}, [], []
    for line in redacted.splitlines():
        cm = re.match(r"\s*`([A-Za-z_][A-Za-z0-9_]*)`\s+(.+?)(?:,\s*)?$", line)
        if cm:
            name, definition = cm.groups()
            require(name not in columns, "SCHEMA_DUPLICATE_COLUMN")
            tm = re.match(r"([A-Za-z]+)(?:\(([0-9]+)(?:,[0-9]+)?\))?", definition)
            require(tm is not None, "SCHEMA_COLUMN_TYPE")
            columns[name] = {
                "type": tm.group(1).lower(),
                "unsigned": bool(re.search(r"\bunsigned\b", definition, re.I)),
                "nullable": not bool(re.search(r"\bNOT NULL\b", definition, re.I)),
                "has_default": bool(re.search(r"\bDEFAULT\b", definition, re.I)),
                "auto_increment": bool(re.search(r"\bAUTO_INCREMENT\b", definition, re.I)),
                "on_update": bool(re.search(r"\bON UPDATE\b", definition, re.I)),
                "definition_sql_literals_redacted": definition,
            }
        um = re.match(r"\s*(PRIMARY KEY|UNIQUE KEY `[^`]+`)\s*\(([^)]+)\)", line, re.I)
        if um:
            unique_keys.append({"primary": um.group(1).upper() == "PRIMARY KEY", "columns": index_columns(um.group(2))})
        fm = re.search(r"FOREIGN KEY\s*\(([^)]+)\)\s+REFERENCES\s+`([A-Za-z_][A-Za-z0-9_]*)`\s*\(([^)]+)\)", line, re.I)
        if fm:
            foreign_keys.append({"columns": index_columns(fm.group(1)), "referenced_table": fm.group(2), "referenced_columns": index_columns(fm.group(3))})
    require(columns, "SCHEMA_COLUMNS_ABSENT")
    engine = re.search(r"\bENGINE=([A-Za-z0-9_]+)", redacted, re.I)
    return {"table": table, "create_sql_sha256": hashlib.sha256(create_sql.encode("utf-8")).hexdigest(),
            "create_sql_literals_redacted": redacted, "columns": columns,
            "unique_keys": unique_keys, "foreign_keys": foreign_keys,
            "engine": engine.group(1) if engine else None}

SOURCE_PROJECT_COMMIT = 'd4fa907c2f5e1b72bde134fe4e913d9abce36533'
TARGETS = frozenset(('users','vs_orders','vs_wallet_accounts','vs_wallet_tx','vs_wallet_topups',
 'vs_bonus_ledger','vs_bonus_moves','vs_receipts','vs_yk_events','vs_useful_action_events',
 'vs_acc_alerts','vs_rate_hits','vs_settings','vs_admin_roles'))
LIMITS = {'capabilities': 1, 'db_ping': 1, 'db_schema': 20, 'db_query': 1}
FEATURE_SQL = "SELECT CASE WHEN BINARY LOWER(TRIM(v)) IN ('1','true','on','yes') THEN 'enabled' WHEN BINARY LOWER(TRIM(v)) IN ('0','false','off','no','') THEN 'disabled' ELSE 'unrecognized' END AS flag_state FROM vs_settings WHERE k = ? AND BINARY k = BINARY ? LIMIT 1"

def run():
    started = time.monotonic()
    report = {'schema':'ap009-schema-feature-preflight/v1','job_id':JOB_ID,
      'source_project_commit':SOURCE_PROJECT_COMMIT,'started_at_utc':datetime.now(timezone.utc).isoformat(),
      'status':'STARTED','stage':'scope','sdk_calls':{k:0 for k in LIMITS},
      'method_limits':LIMITS,'maximum_sdk_calls':sum(LIMITS.values()),
      'target_names':sorted(TARGETS),'target_metadata':{},'schema_pages':[],
      'database_writes':0,'financial_rows_returned':0,'site_file_reads':0,'site_file_writes':0,
      'application_requests':0,'provider_requests':0,'php_executions':0,'browser_actions':0,
      'secret_reads':0,'retries':0,'errors':[]}
    out = None
    def call(name, fn):
        require(name in LIMITS and report['sdk_calls'][name] < LIMITS[name], 'SDK_LIMIT')
        require(time.monotonic() - started < 240, 'DEADLINE')
        report['sdk_calls'][name] += 1
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()): return fn()
    try:
        require(re.fullmatch(r'[0-9a-f]{32}',JOB_ID) is not None,'JOB_BINDING')
        for k,v in {'CLOUD_AGENT_JOB_ID':JOB_ID,'CLOUD_AGENT_STREAM_ID':'stream_224b355297',
          'CLOUD_AGENT_REPOSITORY':'Garik1974/chatgpt-cloud-agent','CLOUD_AGENT_BRANCH':'main'}.items():
            require(os.environ.get(k)==v,'SCOPE_MISMATCH')
        u=urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL',''))
        require(u.scheme=='https' and u.netloc=='cc131013.tw1.ru' and u.path in ('','/') and not u.query and not u.fragment,'SITE_MISMATCH')
        require(socket.gethostname().upper()=='GARIK','RUNTIME_MISMATCH')
        p=Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']);require(p.is_absolute() and p.is_dir() and not p.is_symlink(),'OUTPUT_ROOT')
        out=p/('ap009_schema_'+JOB_ID);out.mkdir(exist_ok=False)
        with contextlib.redirect_stdout(Discard()),contextlib.redirect_stderr(Discard()):import sbx
        api=sbx.files_v2
        report['stage']='capabilities'
        caps=call('capabilities',api.capabilities)
        require(type(caps) is dict and type(caps.get('features')) is dict and caps['features'].get('database') is True,'DATABASE_UNAVAILABLE')
        del caps
        report['stage']='db_ping'
        ping=call('db_ping',api.db_ping)
        require(type(ping) is dict and ping.get('connected') is True,'DB_PING_FAILED')
        del ping
        report['stage']='schema'
        seen=set();cursor=0;complete=False
        for i in range(1,LIMITS['db_schema']+1):
            page=call('db_schema',lambda:api.db_schema(limit=100,cursor=cursor))
            require(type(page) is dict and type(page.get('tables')) is list and type(page.get('has_more')) is bool and 'next_cursor' in page,'SCHEMA_SHAPE')
            require(all(page[k] is False for k in ('truncated','scan_truncated') if k in page),'SCHEMA_TRUNCATED')
            require(len(page['tables'])<=100,'SCHEMA_PAGE_BOUND')
            for entry in page['tables']:
                require(type(entry) is dict and type(entry.get('name')) is str and re.fullmatch(r'[A-Za-z0-9_]{1,64}',entry['name']),'SCHEMA_ENTRY_SHAPE')
                name=entry['name'];require(name not in seen,'DUPLICATE_TABLE');seen.add(name)
                if name in TARGETS:report['target_metadata'][name]=metadata(name,entry.get('create_sql'))
            report['schema_pages'].append({'number':i,'cursor':cursor,'table_count':len(page['tables']),'has_more':page['has_more']})
            if page['has_more'] is False:
                complete=True;del page;break
            require(page['tables'] and type(page['next_cursor']) is int and page['next_cursor']>cursor,'SCHEMA_CURSOR')
            cursor=page['next_cursor'];del page
        require(complete,'SCHEMA_INCOMPLETE')
        report['schema_complete']=True;report['schema_table_count']=len(seen)
        report['missing_target_tables']=sorted(TARGETS-set(report['target_metadata']))
        del seen
        report['stage']='one_feature_enum'
        settings=report['target_metadata'].get('vs_settings',{})
        require({'k','v'}<=set(settings.get('columns',{})),'FEATURE_SCHEMA_MISSING')
        require(any(x['columns']==['k'] for x in settings.get('unique_keys',[])),'FEATURE_KEY_NOT_UNIQUE')
        result=call('db_query',lambda:api.db_query(FEATURE_SQL,params=['feature.accountant.enabled','feature.accountant.enabled'],max_rows=1,offset=0,max_bytes=2048))
        require(type(result) is dict and type(result.get('rows')) is list,'FEATURE_RESPONSE_SHAPE')
        require(result.get('has_more') is False and result.get('truncated') is False and result.get('offset')==0,'FEATURE_RESPONSE_INCOMPLETE')
        require(type(result.get('count')) is int and result['count']==len(result['rows'])<=1,'FEATURE_RESPONSE_BOUND')
        for row in result['rows']:require(type(row) is dict and set(row)=={'flag_state'} and row['flag_state'] in ('enabled','disabled','unrecognized'),'FEATURE_ENUM_SHAPE')
        report['accountant_feature']={'setting_key':'feature.accountant.enabled','row_present':bool(result['rows']),
          'state':result['rows'][0]['flag_state'] if result['rows'] else 'absent_default_false',
          'source_default':'bootstrap.php feature() uses feature.NAME or false','setting_changed':False}
        del result
        report['status']='COMPLETE_READ_ONLY';report['stage']='complete'
    except BaseException as exc:
        report['status']='STOPPED_READ_ONLY_NO_RETRY'
        report['errors'].append({'class':type(exc).__name__,'code':str(exc) if isinstance(exc,Stop) else 'DETAILS_SUPPRESSED'})
    finally:
        report['finished_at_utc']=datetime.now(timezone.utc).isoformat();report['elapsed_seconds']=round(time.monotonic()-started,3)
        report['sdk_call_total']=sum(report['sdk_calls'].values())
        report['limitations']=['Sequential schema observations are not an atomic database snapshot.',
          'Only allowlisted table metadata is retained; all SQL string literals are redacted.',
          'Only one public feature flag is read, as a fixed enum; no money, client, contact, credential or settings payload is returned.',
          'Schema/flag observation does not establish correct accounting totals, native role or full AP009 acceptance.',
          'No database execution, schema change, feature activation, business request, provider call or site write is performed.']
        if out is not None:
            raw=(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode();require(len(raw)<=1048576,'REPORT_LIMIT')
            (out/'AP009_SCHEMA_PREFLIGHT.json').write_bytes(raw)
        print(json.dumps({'job_id':JOB_ID,'status':report['status'],'sdk_calls':report['sdk_call_total'],'database_writes':0}))
    return 0 if report['status']=='COMPLETE_READ_ONLY' else 2

if __name__=='__main__':raise SystemExit(run())
