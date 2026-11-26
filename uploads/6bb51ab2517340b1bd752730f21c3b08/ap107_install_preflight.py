"""AP107 read-only install/CRUD preflight. No browser, PHP, DML or file writes.

Only the job report is exported. The existing category mapping is not repeated;
its historical compatibility proof is identified and its freshness limit kept.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

STREAM = 'stream_224b355297'
QUEUE = 'Garik1974/chatgpt-cloud-agent'
SITE = 'https://cc131013.tw1.ru'
SCOPE_SHA = '881d13242c9f4c3e0f605c38dd09946209ee476ccb71d0766a768d40ae9d3a69'
REPORT_NAME = 'ap107_install_preflight.json'
MANAGED = ('vs_catpick_syn', 'vs_catpick_pop', 'vs_suggest_miss')
TARGETS = MANAGED + ('categories', 'ads')
SOURCE_ALLOWLIST = frozenset(('admin2/assets/vs-dash-catpick.min.js', 'api/v7/admin-catpick.php',
    'admin2/_layout.php', 'admin2/assets/vs-dash.min.js', 'js/vs-catpick.min.js',
    'css/vs-catpick.min.css', 'lib/VsCatTree.php', 'api/v7/cats.php', 'bootstrap.php'))


class Stop(RuntimeError):
    pass


class Discard(io.TextIOBase):
    def write(self, value):
        return len(value)


def need(ok, code):
    if not ok:
        raise Stop(code)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(value):
    need(type(value) is dict, 'sdk_response_not_object')
    return value['data'] if type(value.get('data')) is dict else value


def integer(value):
    need(type(value) is int or type(value) is str and re.fullmatch(r'[0-9]+', value), 'invalid_integer')
    result = int(value)
    need(0 <= result < 2 ** 53, 'integer_out_of_range')
    return result


def query(api, report, sql, params=None, limit=100):
    report['select_queries'] += 1
    response = unpack(api.db_query(sql, params=params, max_rows=limit, offset=0, max_bytes=131072))
    need(response.get('ok') is not False and not response.get('error'), 'query_failed')
    need(not response.get('truncated'), 'query_truncated')
    rows = response.get('rows')
    need(type(rows) is list and len(rows) <= limit and all(type(row) is dict for row in rows), 'query_rows_invalid')
    return rows


def one(api, report, sql, params=None):
    rows = query(api, report, sql, params, 1)
    need(len(rows) == 1, 'aggregate_shape_invalid')
    return rows[0]


def sources(api, scope, report):
    rows = scope['source_pins']
    need(len(rows) == len(SOURCE_ALLOWLIST) and {row['path'] for row in rows} == SOURCE_ALLOWLIST,
         'source_allowlist_mismatch')
    report['source_checks'] = []
    with tempfile.TemporaryDirectory(prefix='ap107-install-preflight-') as tmp:
        for i, row in enumerate(rows):
            dest = Path(tmp) / (str(i) + '.bin')
            api.read_to_file(row['path'], str(dest))
            need(dest.is_file() and not dest.is_symlink() and dest.stat().st_size <= 1024 * 1024,
                 'source_readback_invalid')
            b = dest.read_bytes()
            observed = {'path': row['path'], 'size_bytes': len(b), 'sha256': sha(b)}
            observed['pin_matches'] = len(b) == row['size_bytes'] and observed['sha256'] == row['sha256']
            report['source_checks'].append(observed)
        entries = api.list_all('content')
        need(type(entries) is list and len(entries) <= 20000, 'content_listing_incomplete')
        hits = [e for e in entries if type(e) is dict and e.get('name') == 'cat-synonyms.json']
        need(len(hits) <= 1, 'dictionary_listing_ambiguous')
        report['dictionary_target'] = {'path': 'content/cat-synonyms.json', 'content_listing_complete': True,
                                      'content_entry_count': len(entries), 'present': bool(hits)}
        if hits:
            entry = hits[0]
            need(entry.get('type') == 'file' and type(entry.get('size')) is int and entry['size'] <= 1024 * 1024,
                 'dictionary_target_not_regular_small_file')
            dest = Path(tmp) / 'existing-dictionary.bin'
            api.read_to_file('content/cat-synonyms.json', str(dest))
            data = dest.read_bytes()
            report['dictionary_target'].update(size_bytes=len(data), sha256=sha(data),
                original_bytes_match=len(data) == scope['dictionary']['size_bytes'] and sha(data) == scope['dictionary']['sha256'])
    report['all_source_pins_match'] = all(row['pin_matches'] for row in report['source_checks'])
    need(report['all_source_pins_match'], 'source_drift_requires_review')


def schema(api, scope, report):
    ping = unpack(api.db_ping())
    need(ping.get('connected') is not False and ping.get('ok') is not False and not ping.get('error'), 'ping_failed')
    cursor, seen, tables = 0, set(), {}
    result = report['db_schema'] = {'complete': False, 'pages': 0, 'target_tables': [], 'management_fk_edges': []}
    for page_number in range(1, 201):
        cursor_key = json.dumps(cursor, sort_keys=True)
        need(cursor_key not in seen, 'schema_cursor_cycle')
        seen.add(cursor_key)
        page = unpack(api.db_schema(limit=100, cursor=cursor))
        need(type(page.get('tables')) is list and type(page.get('has_more')) is bool
             and page.get('scan_truncated') is not True, 'schema_page_invalid')
        result['pages'] = page_number
        for item in page['tables']:
            need(type(item) is dict, 'schema_table_invalid')
            name = item.get('table', item.get('name', item.get('table_name')))
            ddl = item.get('create_sql')
            need(type(name) is str and re.fullmatch(r'[A-Za-z0-9_$]{1,64}', name) and name not in tables,
                 'schema_identifier_invalid')
            need(type(ddl) is str and 0 < len(ddl.encode()) <= 131072, 'ddl_unavailable')
            tables[name] = ddl
        need(len(tables) <= 20000, 'schema_table_limit')
        if page['has_more'] is False:
            result['complete'] = True
            break
        nxt = page.get('next_cursor')
        need(type(nxt) in (int, str) and nxt != cursor and (not isinstance(nxt, str) or len(nxt) <= 1024),
             'schema_next_cursor_invalid')
        cursor = nxt
    need(result['complete'], 'schema_page_limit')
    result['table_count'] = len(tables)
    result['connection_confirmed_by_schema'] = True
    for name in TARGETS:
        need(name in tables, 'target_table_missing')
        ddl = tables[name]
        normalized = re.sub(r'\bAUTO_INCREMENT=\d+\b', 'AUTO_INCREMENT=<ignored>', ddl)
        digest = sha(normalized.encode())
        result['target_tables'].append({'name': name, 'create_sql': ddl, 'structural_sha256': digest,
            'prior_structure_matches': digest == scope['expected_structural_ddl_sha256'][name]})
    refs = re.compile(r'\bREFERENCES\s+(?:`?([A-Za-z0-9_$]+)`?\s*\.\s*)?`?([A-Za-z0-9_$]+)`?\s*\(', re.I)
    for name, ddl in tables.items():
        for match in refs.finditer(ddl):
            target = match.group(2)
            if name in MANAGED or target in MANAGED:
                edge = {'from_table': name, 'to_table': target}
                if match.group(1):
                    edge['referenced_schema_identifier'] = match.group(1)
                result['management_fk_edges'].append(edge)
    result['all_target_structures_match'] = all(t['prior_structure_matches'] for t in result['target_tables'])
    need(result['all_target_structures_match'], 'target_schema_drift_requires_review')
    # SHOW CREATE TABLE does not include trigger bodies. Read only trigger counts.
    result['trigger_inspection_complete'] = False
    result['trigger_visibility_privileges_confirmed'] = False
    result['trigger_visibility_limit'] = ('A successful zero-row metadata result does not prove absence of triggers '
        'when the connection metadata privileges have not been independently confirmed. No privilege probing or bypass is attempted.')
    try:
        triggers = query(api, report,
            'SELECT EVENT_OBJECT_TABLE AS table_name, COUNT(*) AS trigger_count FROM information_schema.TRIGGERS '
            'WHERE TRIGGER_SCHEMA = DATABASE() AND EVENT_OBJECT_TABLE IN (?, ?, ?) GROUP BY EVENT_OBJECT_TABLE',
            list(MANAGED), 3)
        need(all(row.get('table_name') in MANAGED for row in triggers), 'trigger_scope_mismatch')
        result['trigger_counts'] = {name: 0 for name in MANAGED}
        for row in triggers:
            result['trigger_counts'][row['table_name']] = integer(row.get('trigger_count'))
        result['trigger_inspection_complete'] = True
    except Exception as exc:
        result['trigger_count_blocker'] = 'handler_trigger_inspection_unavailable_no_alternate_channel'
        result['trigger_error'] = str(exc) if isinstance(exc, Stop) else type(exc).__name__
        # Continue only independent read-only aggregates, never retry this query
        # or use another DB channel. Missing trigger visibility blocks DML.


def controlled_scope(api, job, dictionary, report):
    alphabet = str.maketrans('0123456789abcdef', 'abcdefghijklmnop')
    suffix = job.translate(alphabet)
    guard_word, miss_word = 'apcheck' + suffix[:20], 'apmiss' + suffix[12:]
    base = dictionary['syn']
    need(guard_word not in base and miss_word not in base, 'synthetic_base_dictionary_collision')
    syn = one(api, report, 'SELECT COUNT(*) AS n FROM vs_catpick_syn WHERE word IN (?, ?)', [guard_word, miss_word])
    miss = one(api, report, 'SELECT COUNT(*) AS n FROM vs_suggest_miss WHERE set_code = ? AND q_norm IN (?, ?)',
               ['dict:cats', guard_word, miss_word])
    pop = one(api, report, 'SELECT COUNT(*) AS n, COALESCE(MAX(pos), 0) AS max_pos FROM vs_catpick_pop')
    cats = one(api, report, 'SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS max_id FROM categories WHERE active = 1')
    current_ahead = one(api, report,
        "SELECT COUNT(*) AS n FROM vs_suggest_miss WHERE set_code = ? AND (status = 'new' OR (status = 'done' AND cnt > 1))",
        ['dict:cats'])
    hidden_ahead = one(api, report,
        "SELECT COUNT(*) AS n FROM vs_suggest_miss WHERE set_code = ? AND status = 'hidden' AND cnt > 1",
        ['dict:cats'])
    candidates = query(api, report,
        "SELECT c.id, c.parent_id, c.slug FROM categories c WHERE c.active = 1 AND c.id > 0 AND c.name <> '' "
        'AND NOT EXISTS (SELECT 1 FROM categories child WHERE child.active = 1 AND child.parent_id = c.id) '
        'AND NOT EXISTS (SELECT 1 FROM vs_catpick_pop p WHERE p.cat_id = c.id) ORDER BY c.id LIMIT 1', limit=1)
    result = report['controlled_scope'] = {'guard_word': guard_word, 'miss_word': miss_word,
        'synonym_word_collisions': integer(syn.get('n')), 'miss_word_collisions': integer(miss.get('n')),
        'manual_popular_count': integer(pop.get('n')), 'manual_popular_max_pos': integer(pop.get('max_pos')),
        'active_category_count': integer(cats.get('n')), 'active_category_max_id': integer(cats.get('max_id')),
        'miss_rows_ranking_ahead_of_own_completed_count_one': integer(current_ahead.get('n')),
        'hidden_rows_ranking_ahead_of_own_count_one': integer(hidden_ahead.get('n')),
        'candidate_category': None, 'fresh_recheck_required_before_seed': True, 'seed_performed': False}
    if candidates:
        candidate = candidates[0]
        need(candidate.get('slug') is None or type(candidate.get('slug')) is str, 'category_slug_invalid')
        result['candidate_category'] = {'id': integer(candidate.get('id')),
            'parent_id': integer(candidate.get('parent_id') or 0), 'slug': candidate.get('slug'),
            'active_leaf_by_current_sql': True, 'not_manual_popular': True,
            'runtime_picker_membership_still_required': True}
    result['no_word_collisions'] = result['synonym_word_collisions'] == result['miss_word_collisions'] == 0
    result['popular_slot_available'] = result['manual_popular_count'] < 12 and result['manual_popular_max_pos'] < 65535
    result['miss_fixture_expected_visible_in_bounded_lists'] = (
        result['miss_rows_ranking_ahead_of_own_completed_count_one'] < 200
        and result['hidden_rows_ranking_ahead_of_own_count_one'] < 200)
    result['miss_visibility_limit'] = 'Aggregate check only; native row visibility must be verified after fresh seed and after each status transition.'
    result['synthetic_scope_available'] = (result['no_word_collisions'] and result['popular_slot_available']
        and result['miss_fixture_expected_visible_in_bounded_lists'] and bool(candidates))


def main():
    job = os.environ.get('CLOUD_AGENT_JOB_ID', '')
    need(re.fullmatch(r'[0-9a-f]{32}', job), 'invalid_job_context')
    need(os.environ.get('CLOUD_AGENT_STREAM_ID') == STREAM, 'wrong_stream')
    need(os.environ.get('CLOUD_AGENT_REPOSITORY') == QUEUE and os.environ.get('CLOUD_AGENT_BRANCH') == 'main', 'wrong_queue')
    u = urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL', ''))
    need(u.scheme == 'https' and u.netloc == 'cc131013.tw1.ru' and u.path in ('', '/') and not u.query and not u.fragment,
         'wrong_site')
    inp, out = Path(os.environ['CLOUD_AGENT_INPUT_DIR']), Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    need(inp.is_absolute() and inp.is_dir() and out.is_absolute() and out.is_dir(), 'invalid_job_directories')
    need(not (out / REPORT_NAME).exists(), 'report_already_exists')
    raw = (inp / 'preflight_scope.json').read_bytes()
    need(sha(raw) == SCOPE_SHA, 'scope_input_hash_mismatch')
    scope = json.loads(raw)
    raw = (inp / 'cat-synonyms.json').read_bytes()
    need(len(raw) == scope['dictionary']['size_bytes'] and sha(raw) == scope['dictionary']['sha256'], 'dictionary_input_hash_mismatch')
    dictionary = json.loads(raw)
    need(type(dictionary) is dict and type(dictionary.get('syn')) is dict and len(dictionary['syn']) == 458,
         'dictionary_input_shape_invalid')
    report = {'schema': 'viksale-ap107-install-preflight/v1', 'job_id': job, 'stream_id': STREAM,
        'status': 'started', 'started_at_utc': datetime.now(timezone.utc).isoformat(), 'select_queries': 0,
        'site_file_writes': 0, 'database_writes': 0, 'browser_started': False, 'php_executed': False,
        'config_db_read': False, 'raw_user_rows_exported': False, 'ready_for_deployment': False,
        'fresh_handler_backup_guard_required': True, 'seed_allowed': False}
    with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
        try:
            import sbx
            api = sbx.files_v2
            caps = api.capabilities()
            need(type(caps) is dict and type(caps.get('features')) is dict, 'capabilities_shape_invalid')
            features = caps['features']
            report['capabilities'] = {key: features.get(key) if type(features.get(key)) is bool else None for key in
                ('sha256', 'backup_list_restore', 'database', 'database_write', 'database_table_backups',
                 'database_group_restore', 'database_idempotency')}
            need(features.get('database') is True, 'database_read_capability_missing')
            sources(api, scope, report)
            schema(api, scope, report)
            controlled_scope(api, job, dictionary, report)
            report['previous_dictionary_compatibility'] = scope['previous_compatibility']
            report['dictionary_compatibility_limit'] = ('Historical complete mapping reused; current complete mapping not recomputed. '
                'Equal active count is not proof that category contents are unchanged. Verify the effective runtime payload during acceptance.')
            report['preflight_scope_matches'] = (report['controlled_scope']['synthetic_scope_available']
                and not report['db_schema']['management_fk_edges']
                and report['db_schema']['trigger_inspection_complete']
                and report['db_schema']['trigger_visibility_privileges_confirmed']
                and not any(report['db_schema'].get('trigger_counts', {}).values())
                and report['dictionary_target']['present'] is False)
            report['blockers'] = []
            for blocked, code in (
                (not report['db_schema']['trigger_inspection_complete'], 'trigger_visibility_unconfirmed_no_DML'),
                (not report['db_schema']['trigger_visibility_privileges_confirmed'], 'trigger_metadata_privileges_unconfirmed_no_DML'),
                (bool(report['db_schema'].get('management_fk_edges')), 'management_foreign_keys_require_review'),
                (any(report['db_schema'].get('trigger_counts', {}).values()), 'management_triggers_require_review'),
                (not report['controlled_scope']['synthetic_scope_available'], 'controlled_fixture_scope_unavailable'),
                (report['dictionary_target']['present'], 'dictionary_target_already_exists_no_overwrite'),
            ):
                if blocked:
                    report['blockers'].append(code)
            report['remaining_gates'] = ['owner_no_viewas', 'native_fixture', 'new_file_and_cache_rollback_contract',
                                         'protected_installation', 'controlled_UI_CRUD_and_exact_cleanup']
            report['status'] = 'observation_completed'
        except Exception as exc:
            report['status'] = 'observation_incomplete'
            report['preflight_scope_matches'] = False
            report['blockers'] = ['read_only_observation_incomplete_no_DML_no_bypass']
            if isinstance(exc, Stop):
                report['error_code'] = str(exc)
            else:
                report['error_type'] = type(exc).__name__
    report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    with (out / REPORT_NAME).open('x', encoding='utf-8', newline='\n') as target:
        json.dump(report, target, ensure_ascii=False, indent=2)
        target.write('\n')
    print(json.dumps({'status': report['status'], 'report': REPORT_NAME}))
    return 0 if report['status'] == 'observation_completed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
