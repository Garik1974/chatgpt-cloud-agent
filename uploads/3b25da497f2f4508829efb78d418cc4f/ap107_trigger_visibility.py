"""Read-only AP107 direct-grant and trigger-count observation; no DML."""
import contextlib
import hashlib
import io
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

STREAM = 'stream_224b355297'
QUEUE = 'Garik1974/chatgpt-cloud-agent'
REPORT = 'ap107_trigger_visibility.json'
TABLES = ('vs_catpick_syn', 'vs_catpick_pop', 'vs_suggest_miss')
COLUMNS = {'table_name', 'direct_trigger_visibility_confirmed', 'visible_trigger_count'}
SQL_SHA = '7ef33a986af7fccbf0171130961d8623c0bdf31b3e593e1e981edda4f9439d58'
SQL = """SELECT
    t.TABLE_NAME AS table_name,
    CASE WHEN EXISTS (
        SELECT 1 FROM information_schema.SCHEMA_PRIVILEGES AS p
        WHERE BINARY p.GRANTEE = BINARY a.grantee
          AND BINARY p.TABLE_SCHEMA = BINARY DATABASE()
          AND p.PRIVILEGE_TYPE = 'TRIGGER'
    ) OR EXISTS (
        SELECT 1 FROM information_schema.TABLE_PRIVILEGES AS p
        WHERE BINARY p.GRANTEE = BINARY a.grantee
          AND BINARY p.TABLE_SCHEMA = BINARY DATABASE()
          AND BINARY p.TABLE_NAME = BINARY t.TABLE_NAME
          AND p.PRIVILEGE_TYPE = 'TRIGGER'
    ) THEN 1 ELSE 0 END AS direct_trigger_visibility_confirmed,
    (
        SELECT COUNT(*) FROM information_schema.TRIGGERS AS tr
        WHERE BINARY tr.TRIGGER_SCHEMA = BINARY DATABASE()
          AND BINARY tr.EVENT_OBJECT_TABLE = BINARY t.TABLE_NAME
    ) AS visible_trigger_count
FROM information_schema.TABLES AS t
CROSS JOIN (
    SELECT CONCAT(
        QUOTE(LEFT(CURRENT_USER(), CHAR_LENGTH(CURRENT_USER())
            - CHAR_LENGTH(SUBSTRING_INDEX(CURRENT_USER(), '@', -1)) - 1)),
        '@', QUOTE(SUBSTRING_INDEX(CURRENT_USER(), '@', -1))
    ) AS grantee
) AS a
WHERE BINARY t.TABLE_SCHEMA = BINARY DATABASE()
  AND t.TABLE_TYPE = 'BASE TABLE'
  AND BINARY t.TABLE_NAME IN (?, ?, ?)
ORDER BY t.TABLE_NAME
"""


class Stop(RuntimeError):
    pass


class Discard(io.TextIOBase):
    def write(self, value):
        return len(value)


def need(condition, code):
    if not condition:
        raise Stop(code)


def unpack(value):
    need(type(value) is dict, 'sdk_response_not_object')
    need(value.get('ok') is not False and not value.get('error'), 'sdk_explicit_failure')
    data = value['data'] if type(value.get('data')) is dict else value
    need(data.get('ok') is not False and not data.get('error'), 'sdk_explicit_failure')
    return data


def number(value):
    need(type(value) is int or type(value) is str and re.fullmatch(r'[0-9]+', value), 'invalid_number')
    result = int(value)
    need(0 <= result < 2 ** 53, 'number_out_of_range')
    return result


def main():
    output = None
    report = {'schema': 'viksale-ap107-trigger-visibility/v1', 'status': 'started',
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'site_file_writes': 0, 'database_writes': 0, 'select_queries': 0,
        'browser_started': False, 'config_or_secrets_read': False,
        'raw_ping_exported': False, 'raw_sql_errors_exported': False,
        'seed_allowed': False, 'fresh_handler_backup_guard_required': True,
        'trigger_visibility_gate_passed': False,
        'limitations': ['Only explicit schema/table TRIGGER grants for CURRENT_USER are confirmed.',
            'A zero direct-grant flag means unproven, not denied; global grants and roles are not reconstructed.',
            'Zero visible triggers without confirmed visibility does not prove absence.',
            'Owner, native acceptance, fresh scope and protected Handler backup gates remain independent.']}
    with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
        try:
            job = os.environ.get('CLOUD_AGENT_JOB_ID', '')
            need(re.fullmatch(r'[0-9a-f]{32}', job), 'invalid_job_context')
            need(os.environ.get('CLOUD_AGENT_STREAM_ID') == STREAM, 'wrong_stream')
            need(os.environ.get('CLOUD_AGENT_REPOSITORY') == QUEUE
                 and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'wrong_queue')
            url = urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', ''))
            need(url.scheme == 'https' and url.netloc == 'cc131013.tw1.ru'
                 and url.path in ('', '/') and not url.query and not url.fragment, 'wrong_site')
            directory = Path(os.environ.get('CLOUD_AGENT_OUTPUT_DIR', ''))
            need(directory.is_absolute() and directory.is_dir() and not directory.is_symlink(), 'invalid_output_directory')
            need(not (directory / REPORT).exists(), 'report_already_exists')
            output = directory / REPORT
            report.update(job_id=job, stream_id=STREAM)
            need(hashlib.sha256(SQL.encode('utf-8')).hexdigest() == SQL_SHA and SQL.count('?') == 3,
                 'embedded_sql_pin_mismatch')
            report['sql_sha256'] = SQL_SHA
            import sbx
            api = sbx.files_v2
            caps = api.capabilities()
            need(type(caps) is dict and type(caps.get('features')) is dict, 'capabilities_shape_invalid')
            need(caps['features'].get('database') is True, 'database_read_capability_missing')
            report['database_read_capability_confirmed'] = True
            ping = unpack(api.db_ping())
            need(ping.get('connected') is not False, 'ping_explicit_failure')
            report['ping_without_explicit_failure'] = True
            report['select_queries'] = 1
            result = unpack(api.db_query(SQL, params=list(TABLES), max_rows=3, offset=0, max_bytes=4096))
            need(not result.get('truncated'), 'query_truncated')
            rows = result.get('rows')
            need(type(rows) is list and len(rows) == 3, 'query_row_count_invalid')
            accepted = []
            for row in rows:
                need(type(row) is dict and set(row) == COLUMNS and row['table_name'] in TABLES,
                     'query_column_or_table_scope_invalid')
                confirmed = number(row['direct_trigger_visibility_confirmed'])
                need(confirmed in (0, 1), 'visibility_flag_invalid')
                accepted.append({'table_name': row['table_name'],
                    'direct_trigger_visibility_confirmed': confirmed,
                    'visible_trigger_count': number(row['visible_trigger_count'])})
            need({row['table_name'] for row in accepted} == set(TABLES), 'query_table_set_invalid')
            report['rows'] = sorted(accepted, key=lambda row: row['table_name'])
            report['trigger_visibility_gate_passed'] = all(
                row['direct_trigger_visibility_confirmed'] == 1 and row['visible_trigger_count'] == 0
                for row in accepted)
            report['blockers'] = []
            if any(row['direct_trigger_visibility_confirmed'] == 0 for row in accepted):
                report['blockers'].append('direct_trigger_visibility_unconfirmed_no_DML')
            if any(row['visible_trigger_count'] > 0 for row in accepted):
                report['blockers'].append('management_triggers_observed_require_review')
            report['status'] = 'observation_completed'
        except Exception as exc:
            report['status'] = 'observation_incomplete'
            report['blockers'] = ['visibility_not_confirmed_no_DML_no_alternate_channel']
            report['error_code'] = str(exc) if isinstance(exc, Stop) else 'sdk_or_worker_exception'
            if not isinstance(exc, Stop):
                report['error_type'] = type(exc).__name__
    report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    if output is not None:
        with output.open('x', encoding='utf-8', newline='\n') as target:
            json.dump(report, target, ensure_ascii=False, indent=2)
            target.write('\n')
    print(json.dumps({'status': report['status'], 'report': REPORT if output is not None else None,
        'error_code': report.get('error_code')}))
    return 0 if report['status'] == 'observation_completed' else 2


if __name__ == '__main__':
    try:
        code = main()
    except Exception:
        print(json.dumps({'status': 'observation_incomplete', 'error_code': 'worker_report_unavailable'}))
        code = 2
    raise SystemExit(code)
