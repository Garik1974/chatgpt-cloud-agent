"""AP107 exact-owned DB helpers. Official sbx.files_v2 only; no actions on import."""
import hashlib
import inspect
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
QUEUE = 'Garik1974/chatgpt-cloud-agent'
RUN = 'c59ecdf2e9e9423e8987933fa073080c'
SCOPE_SHA = 'd4eaa1bb95383d2cef63a64f9e71d49ac7cd382e5b0fd2929b19a8ec0d2f3f65'
MANAGED = ('vs_catpick_syn', 'vs_catpick_pop', 'vs_suggest_miss')
TARGETS = MANAGED + ('categories', 'ads')
SOURCE_PATHS = frozenset(('admin2/assets/vs-dash-catpick.min.js', 'api/v7/admin-catpick.php',
    'admin2/_layout.php', 'admin2/assets/vs-dash.min.js', 'js/vs-catpick.min.js',
    'css/vs-catpick.min.css', 'lib/VsCatTree.php', 'api/v7/cats.php', 'bootstrap.php'))
COLUMNS = {
 'vs_catpick_syn': ('id','word','cat_id','active','from_miss','added_by','created_at'),
 'vs_catpick_pop': ('cat_id','pos','added_by','created_at'),
 'vs_suggest_miss': ('id','set_code','q_norm','cnt','status','sug_targets','sug_at','first_at','last_at')}
TRIGGER_SQL = "SELECT\n    t.TABLE_NAME AS table_name,\n    CASE WHEN EXISTS (\n        SELECT 1 FROM information_schema.SCHEMA_PRIVILEGES AS p\n        WHERE BINARY p.GRANTEE = BINARY a.grantee\n          AND BINARY p.TABLE_SCHEMA = BINARY DATABASE()\n          AND p.PRIVILEGE_TYPE = 'TRIGGER'\n    ) OR EXISTS (\n        SELECT 1 FROM information_schema.TABLE_PRIVILEGES AS p\n        WHERE BINARY p.GRANTEE = BINARY a.grantee\n          AND BINARY p.TABLE_SCHEMA = BINARY DATABASE()\n          AND BINARY p.TABLE_NAME = BINARY t.TABLE_NAME\n          AND p.PRIVILEGE_TYPE = 'TRIGGER'\n    ) THEN 1 ELSE 0 END AS direct_trigger_visibility_confirmed,\n    (\n        SELECT COUNT(*) FROM information_schema.TRIGGERS AS tr\n        WHERE BINARY tr.TRIGGER_SCHEMA = BINARY DATABASE()\n          AND BINARY tr.EVENT_OBJECT_TABLE = BINARY t.TABLE_NAME\n    ) AS visible_trigger_count\nFROM information_schema.TABLES AS t\nCROSS JOIN (\n    SELECT CONCAT(\n        QUOTE(LEFT(CURRENT_USER(), CHAR_LENGTH(CURRENT_USER())\n            - CHAR_LENGTH(SUBSTRING_INDEX(CURRENT_USER(), '@', -1)) - 1)),\n        '@', QUOTE(SUBSTRING_INDEX(CURRENT_USER(), '@', -1))\n    ) AS grantee\n) AS a\nWHERE BINARY t.TABLE_SCHEMA = BINARY DATABASE()\n  AND t.TABLE_TYPE = 'BASE TABLE'\n  AND BINARY t.TABLE_NAME IN (?, ?, ?)\nORDER BY t.TABLE_NAME\n"

class Stop(RuntimeError):
    pass

def need(condition, code):
    if not condition:
        raise Stop(code)

def now():
    return datetime.now(timezone.utc).isoformat()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def integer(value):
    need(type(value) is int or type(value) is str and re.fullmatch(r'[0-9]+', value), 'invalid_integer')
    value = int(value)
    need(0 <= value < 2**53, 'integer_out_of_range')
    return value

def unpack(value):
    need(type(value) is dict, 'sdk_response_not_object')
    need(value.get('ok') is not False and not value.get('error'), 'sdk_explicit_failure')
    data = value['data'] if type(value.get('data')) is dict else value
    need(data.get('ok') is not False and not data.get('error'), 'sdk_explicit_failure')
    return data

def save_new(path, obj):
    with Path(path).open('x', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n'); f.flush(); os.fsync(f.fileno())

def load_pinned(inp, descriptor):
    name, digest = descriptor.get('input_name'), descriptor.get('sha256')
    need(type(name) is str and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', name), 'invalid_input_name')
    need(type(digest) is str and re.fullmatch(r'[0-9a-f]{64}', digest), 'invalid_input_pin')
    file = inp / name
    need(file.is_file() and not file.is_symlink() and file.stat().st_size <= 2*1024*1024, 'invalid_input_file')
    data = file.read_bytes()
    need(sha(data) == digest, 'input_hash_mismatch')
    if 'size_bytes' in descriptor:
        need(len(data) == descriptor['size_bytes'], 'input_size_mismatch')
    return data

def context(expected_job):
    need(os.environ.get('CLOUD_AGENT_JOB_ID') == expected_job, 'wrong_job')
    need(os.environ.get('CLOUD_AGENT_STREAM_ID') == STREAM, 'wrong_stream')
    need(os.environ.get('CLOUD_AGENT_REPOSITORY') == QUEUE and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'wrong_queue')
    url = urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', ''))
    need(url.scheme == 'https' and url.netloc == 'cc131013.tw1.ru' and url.path in ('','/')
         and not url.query and not url.fragment, 'wrong_site')
    inp, out = (Path(os.environ.get(key, '')) for key in ('CLOUD_AGENT_INPUT_DIR','CLOUD_AGENT_OUTPUT_DIR'))
    need(all(p.is_absolute() and p.is_dir() and not p.is_symlink() for p in (inp,out)), 'invalid_job_directories')
    raw = load_pinned(inp, {'input_name':'owned_scope.json','sha256':SCOPE_SHA})
    scope = json.loads(raw)
    need(scope['run_id'] == RUN and scope['site'] == SITE and scope['stream_id'] == STREAM, 'wrong_scope')
    return inp, out, scope

def query(api, report, sql, params=None, limit=100):
    report['select_queries'] = report.get('select_queries', 0) + 1
    r = unpack(api.db_query(sql, params=params, max_rows=limit, offset=0, max_bytes=131072))
    rows = r.get('rows')
    need(not r.get('truncated') and type(rows) is list and len(rows) <= limit
         and all(type(row) is dict for row in rows), 'query_incomplete_or_invalid')
    return rows

def one(api, report, sql, params=None):
    rows = query(api, report, sql, params, 1)
    need(len(rows) == 1, 'aggregate_shape_invalid')
    return rows[0]

def structural_ddl(ddl):
    """Ignore only the optional numeric SHOW CREATE TABLE counter after ENGINE.

    The column-level AUTO_INCREMENT and every other DDL byte remain exact.
    Only the observed canonical table-option position is accepted; this is
    deliberately not a general SQL/whitespace normalizer.
    """
    prefix, boundary, tail = ddl.rpartition(') ENGINE=')
    need(boundary and prefix.endswith('\n'), 'ddl_table_option_boundary_invalid')
    tail = re.sub(r'^([A-Za-z0-9_]+) AUTO_INCREMENT=[0-9]+(?= |$)', r'\1', tail, count=1)
    return prefix + boundary + tail


def database_gate(api, scope, report):
    caps = api.capabilities()
    need(type(caps) is dict and type(caps.get('features')) is dict, 'capabilities_shape_invalid')
    features = caps['features']
    report['capabilities'] = {k:features.get(k) if type(features.get(k)) is bool else None for k in
        ('database','database_write','database_table_backups','database_group_restore','database_idempotency')}
    need(all(features.get(k) is True for k in ('database','database_write','database_table_backups')), 'protected_DB_write_capabilities_missing')
    # Current reviewed Handler has idempotency disabled. A changed contract needs review.
    need(features.get('database_idempotency') is False, 'idempotency_capability_drift')
    sig = inspect.signature(api.db_execute)
    need(list(sig.parameters) == ['statements','operation_id'] and sig.parameters['operation_id'].default is None,
         'db_execute_signature_drift')
    report['db_execute_signature_confirmed'] = True
    ping = unpack(api.db_ping())
    need(ping.get('connected') is not False, 'ping_explicit_failure')
    schema = report['db_schema'] = {'complete':False,'pages':0,'target_tables':[], 'management_fk_edges':[]}
    cursor, seen, tables = 0, set(), {}
    for page_number in range(1,201):
        ck = json.dumps(cursor, sort_keys=True)
        need(ck not in seen, 'schema_cursor_cycle'); seen.add(ck)
        page = unpack(api.db_schema(limit=100, cursor=cursor))
        need(type(page.get('tables')) is list and type(page.get('has_more')) is bool
             and page.get('scan_truncated') is not True, 'schema_page_invalid')
        schema['pages'] = page_number
        for item in page['tables']:
            need(type(item) is dict, 'schema_table_invalid')
            name, ddl = item.get('table',item.get('name',item.get('table_name'))), item.get('create_sql')
            need(type(name) is str and re.fullmatch(r'[A-Za-z0-9_$]{1,64}',name) and name not in tables, 'schema_identifier_invalid')
            need(type(ddl) is str and 0 < len(ddl.encode()) <= 131072, 'ddl_unavailable')
            tables[name] = ddl
        need(len(tables) <= 20000, 'schema_table_limit')
        if page['has_more'] is False:
            schema['complete'] = True; break
        nxt = page.get('next_cursor')
        need(type(nxt) in (int,str) and nxt != cursor and (type(nxt) is int or len(nxt) <= 1024), 'schema_next_cursor_invalid')
        cursor = nxt
    need(schema['complete'], 'schema_page_limit')
    schema['table_count'] = len(tables)
    for name in TARGETS:
        need(name in tables, 'target_table_missing')
        ddl = tables[name]
        digest = sha(structural_ddl(ddl).encode())
        row = {'table_name':name,'create_sql':ddl,'structural_sha256':digest,
               'matches':digest == scope['expected_structural_ddl_sha256'][name]}
        schema['target_tables'].append(row)
        need(row['matches'], 'target_schema_drift')
    refs = re.compile(r'\bREFERENCES\s+(?:`?([A-Za-z0-9_$]+)`?\s*\.\s*)?`?([A-Za-z0-9_$]+)`?\s*\(',re.I)
    for name, ddl in tables.items():
        for match in refs.finditer(ddl):
            target = match.group(2)
            if name in MANAGED or target in MANAGED:
                schema['management_fk_edges'].append({'from_table':name,'to_table':target})
    need(not schema['management_fk_edges'], 'management_FK_drift_requires_review')
    trigger_rows = query(api, report, TRIGGER_SQL, list(MANAGED), 3)
    need(len(trigger_rows) == 3 and {r.get('table_name') for r in trigger_rows} == set(MANAGED), 'trigger_visibility_scope_invalid')
    report['trigger_visibility'] = []
    for row in trigger_rows:
        need(set(row) == {'table_name','direct_trigger_visibility_confirmed','visible_trigger_count'}, 'trigger_columns_invalid')
        item = {'table_name':row['table_name'], 'direct_trigger_visibility_confirmed':integer(row['direct_trigger_visibility_confirmed']),
                'visible_trigger_count':integer(row['visible_trigger_count'])}
        report['trigger_visibility'].append(item)
        need(item['direct_trigger_visibility_confirmed'] == 1 and item['visible_trigger_count'] == 0,
             'trigger_visibility_or_trigger_gate_failed')
    report['fresh_schema_and_trigger_gate_passed'] = True


def source_gate(api, scope, report, dictionary_present):
    pins = scope['source_pins']
    need(len(pins) == len(SOURCE_PATHS) and {r['path'] for r in pins} == SOURCE_PATHS, 'source_scope_invalid')
    report['source_checks'] = []
    with tempfile.TemporaryDirectory(prefix='ap107-owned-pin-') as folder:
        for i, row in enumerate(pins):
            path = Path(folder)/(str(i)+'.bin')
            api.read_to_file(row['path'],str(path))
            need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024*1024,'source_readback_invalid')
            data = path.read_bytes()
            observed = {'path':row['path'],'size_bytes':len(data),'sha256':sha(data)}
            observed['matches'] = len(data) == row['size_bytes'] and sha(data) == row['sha256']
            report['source_checks'].append(observed)
        need(all(r['matches'] for r in report['source_checks']),'runtime_source_drift')
        entries = api.list_all('content')
        need(type(entries) is list and len(entries) <= 20000,'content_listing_incomplete')
        hits = [e for e in entries if type(e) is dict and e.get('name') == 'cat-synonyms.json']
        need(len(hits) <= 1,'dictionary_listing_ambiguous')
        report['dictionary_check'] = {'path':'content/cat-synonyms.json','present':bool(hits),'complete_listing':True}
        need(bool(hits) is dictionary_present,'unexpected_dictionary_presence')
        if hits:
            need(hits[0].get('type') == 'file' and type(hits[0].get('size')) is int
                 and hits[0]['size'] == scope['dictionary']['size_bytes'],'dictionary_entry_mismatch')
            dest = Path(folder)/'dictionary.json'
            api.read_to_file('content/cat-synonyms.json',str(dest))
            need(dest.is_file() and not dest.is_symlink(),'dictionary_readback_invalid')
            data = dest.read_bytes()
            report['dictionary_check'].update(size_bytes=len(data),sha256=sha(data))
            need(len(data) == scope['dictionary']['size_bytes'] and sha(data) == scope['dictionary']['sha256'],'dictionary_bytes_drift')


def row_normalize(table, row):
    need(type(row) is dict and set(row) == set(COLUMNS[table]), 'owned_row_columns_invalid')
    result = {}
    for key in COLUMNS[table]:
        value = row[key]
        if key in ('id','cat_id','active','from_miss','added_by','pos','cnt'):
            if value is None and key in ('from_miss','added_by'):
                result[key] = None
            else:
                result[key] = integer(value)
                if key in ('id','cat_id','from_miss','added_by'): need(result[key] > 0, 'owned_id_invalid')
                if key == 'active': need(result[key] in (0,1), 'owned_active_invalid')
        elif key in ('created_at','first_at','last_at','sug_at'):
            if key == 'sug_at' and value is None:
                result[key] = None
            else:
                need(type(value) is str and re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}',value), 'owned_datetime_invalid')
                datetime.strptime(value,'%Y-%m-%d %H:%M:%S')
                result[key] = value
        else:
            need(value is None and key == 'sug_targets' or type(value) is str and len(value) <= 200,'owned_text_invalid')
            result[key] = value
    return result


def read_owned(api, report, scope):
    """Only two exact synthetic words, exact dict key and exact cat2; no real searches."""
    s = ','.join(COLUMNS['vs_catpick_syn']); m = ','.join(COLUMNS['vs_suggest_miss']); p = ','.join(COLUMNS['vs_catpick_pop'])
    result = {}
    for label, word in (('guard_synonym',scope['guard_word']),('miss_synonym',scope['miss_word'])):
        rows = query(api,report,'SELECT '+s+' FROM vs_catpick_syn WHERE word = ? ORDER BY id',[word],2)
        result[label] = [row_normalize('vs_catpick_syn',r) for r in rows]
    rows = query(api,report,'SELECT '+m+' FROM vs_suggest_miss WHERE set_code = ? AND q_norm = ?',
                 [scope['set_code'],scope['miss_word']],2)
    result['miss'] = [row_normalize('vs_suggest_miss',r) for r in rows]
    rows = query(api,report,'SELECT '+p+' FROM vs_catpick_pop WHERE cat_id = ?',[scope['category']['id']],2)
    result['popular'] = [row_normalize('vs_catpick_pop',r) for r in rows]
    return result


def manual_popular(api, report):
    rows = query(api,report,'SELECT cat_id,pos FROM vs_catpick_pop ORDER BY pos,cat_id',limit=13)
    need(all(set(r) == {'cat_id','pos'} for r in rows),'popular_columns_invalid')
    return [{'cat_id':integer(r['cat_id']),'pos':integer(r['pos'])} for r in rows]


def safe_execute_metadata(raw):
    """Whitelist receipt metadata before any postcondition can fail; never serialize raw SDK errors."""
    if type(raw) is not dict: return {'response_shape':'non_object'}
    r = raw['data'] if type(raw.get('data')) is dict else raw
    result = {}
    for key in ('transaction_started','transaction_committed','idempotent_replay'):
        if type(r.get(key)) is bool: result[key] = r[key]
    for key in ('transaction_id',):
        if type(r.get(key)) is str and re.fullmatch(r'[0-9a-f]{32}',r[key]): result[key] = r[key]
    for key in ('count',):
        if type(r.get(key)) is int and 0 <= r[key] <= 100: result[key] = r[key]
    result['operation_id_is_null'] = r.get('operation_id','missing') is None
    for group, keys in (('statements',('index','table','affected_rows','last_insert_id','backup_id')),
                        ('backups',('backup_id','table','transaction_id','row_count','size_bytes','sha256','created_at'))):
        rows = r.get(group)
        if type(rows) is not list or len(rows)>100: continue
        accepted = []
        for row in rows:
            if type(row) is not dict: continue
            record = {}
            for key in keys:
                value = row.get(key)
                if key == 'table' and value in MANAGED: record['table_name'] = value
                elif key in ('backup_id','transaction_id') and type(value) is str and re.fullmatch(r'[0-9a-f]{32}',value): record[key] = value
                elif key == 'sha256' and type(value) is str and re.fullmatch(r'[0-9a-f]{64}',value): record[key] = value
                elif key in ('index','affected_rows','last_insert_id','row_count','size_bytes','created_at'):
                    if value is None and key == 'last_insert_id': record[key] = None
                    elif (type(value) is int or type(value) is str and re.fullmatch(r'[0-9]+',value)) and 0 <= int(value) < 2**53:
                        record[key] = int(value)
            accepted.append(record)
        result[group] = accepted
    return result


def validate_execute(raw, expected_tables):
    r = unpack(raw)
    clean = safe_execute_metadata(raw)
    need(r.get('transaction_started') is True and r.get('transaction_committed') is True,'commit_unconfirmed')
    tx = clean.get('transaction_id')
    need(tx and clean.get('operation_id_is_null') is True and r.get('idempotent_replay') is False,'transaction_metadata_invalid')
    need(integer(r.get('count')) == len(expected_tables),'statement_count_invalid')
    rows, backups = clean.get('statements'), clean.get('backups')
    need(type(rows) is list and len(rows) == len(expected_tables),'statement_receipts_incomplete')
    need(type(backups) is list and len(backups) == len(set(expected_tables)),'backup_receipts_incomplete')
    need({b.get('table_name') for b in backups} == set(expected_tables),'backup_table_scope_invalid')
    need(len({b.get('backup_id') for b in backups}) == len(backups),'backup_ids_invalid')
    by_table = {b['table_name']:b for b in backups}
    for b in backups:
        need(set(b) == {'table_name','backup_id','transaction_id','row_count','size_bytes','sha256','created_at'}
             and b['transaction_id'] == tx,'backup_descriptor_incomplete')
    for i, (row, table) in enumerate(zip(rows,expected_tables),1):
        need(set(row) == {'index','table_name','affected_rows','last_insert_id','backup_id'}
             and row['index'] == i and row['table_name'] == table and row['affected_rows'] == 1
             and row['backup_id'] == by_table[table]['backup_id'],'statement_postcondition_failed')
    return clean


def exact_seed(seed, scope):
    need(seed.get('schema') == 'viksale-ap107-owned-seed/v1' and seed.get('status') == 'seed_committed_verified'
         and seed.get('job_id') == RUN and seed.get('run_id') == RUN and seed.get('site') == SITE
         and seed.get('stream_id') == STREAM and seed.get('dictionary_create_allowed') is True
         and seed.get('transaction_committed') is True,'seed_receipt_unconfirmed')
    o = seed.get('objects',{})
    need(set(o) == {'guard_synonym','miss','popular'},'seed_objects_invalid')
    g = row_normalize('vs_catpick_syn',o['guard_synonym'])
    m = row_normalize('vs_suggest_miss',o['miss'])
    p = row_normalize('vs_catpick_pop',o['popular'])
    need(g['word'] == scope['guard_word'] and g['cat_id'] == scope['category']['id'] and g['active'] == 0
         and g['from_miss'] is None and g['added_by'] is None,'seed_guard_identity_invalid')
    need(m['q_norm'] == scope['miss_word'] and m['set_code'] == scope['set_code'] and m['cnt'] == 1
         and m['status'] == 'new' and m['sug_targets'] is None and m['sug_at'] is None
         and m['first_at'] == m['last_at'],'seed_miss_identity_invalid')
    need(p['cat_id'] == scope['category']['id'] and p['added_by'] is None,'seed_popular_identity_invalid')
    return {'guard_synonym':g,'miss':m,'popular':p}
