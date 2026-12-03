"""Stage 1 only: native SDK metadata discovery, no business SQL or rows.
Root owns submission. Unknown response contracts stop without fallback/retry.
"""
import contextlib
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
from datetime import datetime, timezone

JOB_ID = 'e202530ae0c84f7bb7f58e0dac1e2220'
STREAM = 'stream_224b355297'
SITE = 'https://cc131013.tw1.ru'
SOURCE_COMMIT = '6a415a95460eb7e5ed4ddedcaf52e67f875a9b2f'
MAX_CALLS = 32
MAX_SCHEMA_PAGES = 30
PAGE_LIMIT = 100
INNER_SECONDS = 200
TABLES = (
    'ads', 'categories', 'cities', 'vs_addad_photos', 'listings', 'users',
    'favorites', 'vs_fav_folders', 'vs_fav_compare', 'vs_fav_sellers',
    'vs_view_history', 'vs_saved_searches', 'vs_notif_settings',
    'messages', 'conversations', 'conversation_participants', 'blocked_users',
    'vs_msg_meta', 'vs_msg_edits', 'vs_msg_files', 'vs_chat_marks',
    'vs_chat_templates', 'vs_chat_typing', 'vs_chat_sanctions',
)
MISSING = object()


class Stop(Exception):
    pass


class Discard:
    def write(self, text):
        return len(text)
    def flush(self):
        pass


def require(ok, code):
    if not ok:
        raise Stop(code)


def utc():
    return datetime.now(timezone.utc).isoformat()


def field(value, name, default=MISSING):
    if isinstance(value, dict):
        return value.get(name, default)
    # Read only documented public response fields from a native SDK value.
    # Never vars()/repr()/asdict() an arbitrary response or SDK instance.
    return getattr(value, name, default)


def safe_shape(value):
    name = type(value).__name__
    name = name if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,80}', name) else 'OTHER_TYPE'
    result = {'type': name}
    if isinstance(value, dict):
        keys = [k for k in value if isinstance(k, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', k)]
        result['field_names'] = sorted(keys)[:80]
        result['field_types'] = {k: type(value[k]).__name__ for k in sorted(keys)[:80]}
        result['field_names_truncated'] = len(value) > 80
    else:
        annotations = getattr(type(value), '__annotations__', {})
        if isinstance(annotations, dict):
            result['declared_field_names'] = [k for k in annotations if isinstance(k, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', k)][:80]
    return result


def envelope(value):
    require(field(value, 'ok', None) is not False and field(value, 'success', None) is not False, 'NATIVE_EXPLICIT_FAILURE')
    require(field(value, 'error', None) in (None, '', False), 'NATIVE_ERROR_PRESENT')
    data = field(value, 'data')
    if data is not MISSING and data is not None:
        require(field(data, 'ok', None) is not False and field(data, 'success', None) is not False, 'NATIVE_DATA_FAILURE')
        require(field(data, 'error', None) in (None, '', False), 'NATIVE_DATA_ERROR_PRESENT')
        return data
    return value


def public_signature(method):
    result = {'available': callable(method)}
    if not callable(method):
        return result
    try:
        signature = inspect.signature(method)
        result['parameters'] = [{'name': p.name, 'kind': p.kind.name,
                                 'default_present': p.default is not inspect.Parameter.empty,
                                 'default_type': None if p.default is inspect.Parameter.empty else type(p.default).__name__}
                                for p in signature.parameters.values()]
        annotation = signature.return_annotation
        if isinstance(annotation, str) and re.fullmatch(r'[A-Za-z0-9_.,\[\] |:]{1,180}', annotation):
            result['return_annotation'] = annotation
        elif isinstance(annotation, type):
            result['return_type_name'] = annotation.__name__
    except (TypeError, ValueError):
        result['signature_available'] = False
    return result


def ping_observation(raw):
    value = envelope(raw)
    result = {'outer_shape': safe_shape(raw), 'value_shape': safe_shape(value)}
    for key in ('ok', 'success', 'connected', 'database_connected'):
        flag = field(value, key)
        if isinstance(flag, bool):
            result[key] = flag
            require(flag is not False, 'DATABASE_PING_NEGATIVE')
    if isinstance(value, bool):
        result['boolean_result'] = value
        require(value is True, 'DATABASE_PING_FALSE')
    # Driver/version, database name, host, user and connection fields are not
    # exported. An unfamiliar successful-return shape is not called a PASS.
    result['explicit_success'] = value is True or any(result.get(k) is True for k in ('ok', 'success', 'connected', 'database_connected'))
    return result


def ddl_metadata(sql):
    require(isinstance(sql, str) and 0 < len(sql.encode('utf-8')) <= 262144, 'DDL_METADATA_BOUND')
    require(re.match(r'\s*CREATE\s', sql, re.I) is not None, 'DDL_NOT_CREATE_METADATA')
    # DDL may contain literal defaults/comments. They are unnecessary for this
    # discovery and never exported, including enum/set literals. Structure,
    # identifiers, types, key/FK relationships remain inspectable. Do not claim
    # this redacted text is an executable or byte-exact table definition.
    text = re.sub(r'/\*[\s\S]*?\*/', '/* omitted metadata comment */', sql)
    text = re.sub(r"'(?:''|\\.|[^'\\])*'", "'__LITERAL_OMITTED__'", text)
    text = re.sub(r'"(?:""|\\.|[^"\\])*"', '"__LITERAL_OMITTED__"', text)
    text = re.sub(r'\bAUTO_INCREMENT\s*=\s*[0-9]+', 'AUTO_INCREMENT=0', text, flags=re.I)
    return {'create_sql_sanitized': text, 'create_sql_size_bytes': len(sql.encode('utf-8')),
            'create_sql_sha256': hashlib.sha256(sql.encode('utf-8')).hexdigest(),
            'literal_values_omitted': True, 'raw_create_sql_exported': False}


def schema_page(raw, cursor):
    value = envelope(raw)
    shape = {'outer': safe_shape(raw), 'value': safe_shape(value)}
    tables = field(value, 'tables')
    items = field(value, 'items')
    require(not (tables is not MISSING and items is not MISSING), 'AMBIGUOUS_SCHEMA_COLLECTION')
    rows = tables if tables is not MISSING else items
    require(isinstance(rows, (list, tuple)) and len(rows) <= PAGE_LIMIT, 'SCHEMA_COLLECTION_CONTRACT_UNKNOWN')
    more = field(value, 'has_more')
    require(isinstance(more, bool), 'SCHEMA_PAGINATION_CONTRACT_UNKNOWN')
    require(field(value, 'truncated', False) is False and field(value, 'scan_truncated', False) is False, 'SCHEMA_TRUNCATED')
    nxt = field(value, 'next_cursor', None)
    if more:
        require(type(nxt) is int and nxt > cursor, 'SCHEMA_CURSOR_INVALID')
    else:
        require(nxt is None or nxt is False or nxt == '' or (type(nxt) is int and nxt >= 0), 'SCHEMA_TERMINAL_CURSOR_INVALID')
    metadata = []
    seen_names = []
    row_shapes = []
    for row in rows:
        if len(row_shapes) < 3:
            row_shapes.append(safe_shape(row))
        if isinstance(row, str):
            name, create_sql = row, MISSING
        else:
            name = field(row, 'name')
            alt = field(row, 'table')
            if name is MISSING:
                name = alt
            elif alt is not MISSING:
                require(name == alt, 'SCHEMA_TABLE_NAME_AMBIGUOUS')
            create_sql = field(row, 'create_sql')
        require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_]{1,64}', name) is not None, 'SCHEMA_TABLE_NAME_CONTRACT_UNKNOWN')
        seen_names.append(name)
        if name not in TABLES:
            continue
        record = {'table_name': name, 'create_sql_available': isinstance(create_sql, str)}
        if create_sql is not MISSING and create_sql is not None:
            record.update(ddl_metadata(create_sql))
        metadata.append(record)
    return {'shape': shape, 'row_shape_examples': row_shapes, 'cursor': cursor,
            'returned_table_count': len(rows), 'requested_metadata': metadata,
            'has_more': more, 'next_cursor': nxt}, seen_names


def main():
    started = time.monotonic()
    output = None
    report = {'schema': 'viksale-public-ad-db-metadata/v1', 'job_id': JOB_ID, 'stream_id': STREAM,
              'site_origin': SITE, 'source_commit': SOURCE_COMMIT, 'status': 'STARTED', 'started_at_utc': utc(),
              'sdk_calls': {'capabilities': 0, 'db_ping': 0, 'db_schema': 0}, 'native_call_limit': MAX_CALLS,
              'requested_tables': list(TABLES), 'schema_pages': [], 'database_write_calls': 0,
              'business_sql_queries': 0, 'business_rows_requested': 0, 'user_rows_requested': 0,
              'application_requests': 0, 'site_file_reads': 0, 'site_file_writes': 0,
              'provider_requests': 0, 'retry_attempts': 0, 'alternative_channels': 0,
              'raw_schema_literal_exports': 0, 'schema_enumeration_complete': False,
              'limitations': ['Native database schema metadata only; no table rows or business SQL.',
                              'Only allowlisted table DDL is exported, with all quoted literal values/comments omitted.',
                              'An unrecognized response shape stops; it is not treated as an empty database or permission to reroute.',
                              'No settings, secrets, passwords, contact data, SDK connection state or raw exception messages are exported.',
                              'A successful native schema response can confirm metadata access even if the ping return has no explicit boolean success; these facts are recorded separately.',
                              'Missing tables are reported only after complete schema pagination; absence and metadata visibility permissions are not conflated.']}

    def call(name, method, **kwargs):
        require(name in report['sdk_calls'], 'METHOD_OUT_OF_SCOPE')
        require(sum(report['sdk_calls'].values()) < MAX_CALLS and time.monotonic() - started < INNER_SECONDS, 'BUDGET_EXHAUSTED')
        report['sdk_calls'][name] += 1
        # Native failures stay terminal. Do not retry with a different method,
        # raw transport, endpoint, SQL dialect or direct connection.
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
            return method(**kwargs)

    try:
        require(re.fullmatch(r'[0-9a-f]{32}', JOB_ID) is not None, 'ROOT_JOB_BINDING_REQUIRED')
        for key, value in {'CLOUD_AGENT_JOB_ID': JOB_ID, 'CLOUD_AGENT_STREAM_ID': STREAM,
                           'CLOUD_AGENT_REPOSITORY': 'Garik1974/chatgpt-cloud-agent', 'CLOUD_AGENT_BRANCH': 'main'}.items():
            require(os.environ.get(key) == value, 'SCOPE_MISMATCH')
        require(os.environ.get('CLOUD_AGENT_SITE_URL', '').rstrip('/') == SITE, 'SITE_MISMATCH')
        require(sys.platform == 'win32' and socket.gethostname().upper() == 'GARIK', 'MACHINE_MISMATCH')
        output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
        require(output.is_absolute() and output.is_dir(), 'OUTPUT_DIRECTORY_INVALID')
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
            import sbx
        api = sbx.files_v2
        report['public_method_signatures'] = {name: public_signature(getattr(api, name, None)) for name in report['sdk_calls']}
        require(all(x['available'] for x in report['public_method_signatures'].values()), 'PUBLIC_NATIVE_METHOD_UNAVAILABLE')
        caps_raw = call('capabilities', api.capabilities)
        report['capabilities_shape'] = safe_shape(caps_raw)
        caps = envelope(caps_raw)
        features = field(caps, 'features')
        require(features is not MISSING and field(features, 'database', None) is True, 'DATABASE_CAPABILITY_UNCONFIRMED')
        report['database_capability_confirmed'] = True
        del caps_raw, caps, features
        ping_raw = call('db_ping', api.db_ping)
        report['db_ping'] = ping_observation(ping_raw)
        del ping_raw
        cursor = 0
        all_names = set()
        for page_number in range(MAX_SCHEMA_PAGES):
            raw = call('db_schema', api.db_schema, limit=PAGE_LIMIT, cursor=cursor)
            report['last_schema_response_shape'] = safe_shape(raw)
            value = envelope(raw)
            report['last_schema_value_shape'] = safe_shape(value)
            raw_rows = field(value, 'tables', field(value, 'items', None))
            if isinstance(raw_rows, (list, tuple)):
                report['last_schema_row_shapes'] = [safe_shape(x) for x in raw_rows[:3]]
            page, names = schema_page(raw, cursor)
            require(not (all_names & set(names)) and len(set(names)) == len(names), 'SCHEMA_TABLE_REPEAT')
            all_names.update(names)
            report['schema_pages'].append(page)
            report['native_schema_read_confirms_metadata_access'] = True
            del raw, value, raw_rows
            if not page['has_more']:
                report['schema_enumeration_complete'] = True
                report['visible_table_count'] = len(all_names)
                report['requested_tables_observed'] = sorted(all_names.intersection(TABLES))
                report['requested_tables_not_observed'] = sorted(set(TABLES) - all_names)
                report['status'] = 'SCHEMA_METADATA_COMPLETE'
                break
            cursor = page['next_cursor']
        require(report['schema_enumeration_complete'], 'SCHEMA_PAGE_BUDGET_EXHAUSTED')
    except Stop as error:
        report['status'] = 'STOPPED'
        report['stop_code'] = str(error)
    except BaseException as error:
        report['status'] = 'STOPPED'
        report['stop_code'] = 'NATIVE_OPERATION_OR_RESPONSE_FAILURE'
        name = type(error).__name__
        report['error_class'] = name if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,80}', name) else 'OTHER_EXCEPTION'
    finally:
        report['finished_at_utc'] = utc()
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        if output is not None:
            data = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
            if len(data) > 2 * 1024 * 1024:
                report['status'] = 'STOPPED'
                report['stop_code'] = 'REPORT_BYTE_LIMIT'
                report['schema_pages'] = [{'cursor': p['cursor'], 'returned_table_count': p['returned_table_count'], 'has_more': p['has_more']} for p in report['schema_pages']]
                data = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
            with (output / 'PUBLIC_AD_DB_METADATA.json').open('xb') as handle:
                handle.write(data)
        print(json.dumps({'status': report['status'], 'sdk_calls': sum(report['sdk_calls'].values()),
                          'schema_pages': len(report['schema_pages']), 'business_sql_queries': 0, 'database_write_calls': 0}))
    return 0 if report['status'] == 'SCHEMA_METADATA_COMPLETE' else 2


if __name__ == '__main__':
    raise SystemExit(main())
