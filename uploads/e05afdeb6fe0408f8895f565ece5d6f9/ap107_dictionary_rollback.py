"""AP107-only adaptation of the accepted AP125 new-file rollback contract.

No work on import. Public SDK delete is single-attempt, has no hash CAS, and
requires native backup, exact current bytes, restored runtime and ownership.
Three pure source helpers below are copied verbatim from the accepted worker.
"""
import hashlib
import inspect
import json
import textwrap

PATH = 'content/cat-synonyms.json'
LIST_FIELDS = frozenset({'modified', 'name', 'path', 'size', 'type'})
BACKUP_FIELDS = frozenset({'backup_id', 'original_path', 'size_bytes', 'modified', 'sha256', 'created_at'})
SDK_PINS = {
    'files.delete': {'size_bytes': 90, 'sha256': '6c083b072bf6b81ef717240e1346c443ba6f721e970fc1f9daacfafacfdfc54b'},
    'files_v2.list_all': {'size_bytes': 545, 'sha256': '6de97c1a545d8541416510d48b3b5daa683f363ff9b40ff9151935ca980f54ed'},
    'files_v2._data': {'size_bytes': 957, 'sha256': '424bc8bfc9c8929ccc5b7a3af14a8c62793b979712accfd12fe7187719cee341'},
    'files_v2.backup_list': {'size_bytes': 140, 'sha256': '687bb3ae9272607040104935191168ef77906bf5ff7cb02aa447c9d5ed5d4281'},
}


class DeploymentError(RuntimeError):
    pass


def require(ok, code):
    if not ok:
        raise DeploymentError(code)


def pinned(value):
    return {'size_bytes': value['size_bytes'], 'sha256': value['sha256']}


def full_listing(ctx):
    rows = ctx.quiet(ctx.api.list_all, 'content')
    require(type(rows) is list and len(rows) <= 20000, 'native_full_listing_not_bounded_flat_list')
    seen, matches = set(), []
    for row in rows:
        require(type(row) is dict and set(row) == LIST_FIELDS, 'native_listing_fields_changed')
        require(type(row['modified']) is int and type(row['name']) is str
            and type(row['path']) is str and type(row['type']) is str
            and (row['size'] is None or type(row['size']) is int and row['size'] >= 0),
            'native_listing_types_changed')
        name = row['name']
        require(bool(name) and name not in ('.', '..') and '/' not in name
            and '\\' not in name and '\x00' not in name, 'native_listing_name_not_basename')
        require(name not in seen, 'native_listing_duplicate_name')
        seen.add(name)
        if name == 'cat-synonyms.json':
            matches.append(row)
    require(len(matches) <= 1, 'native_listing_target_ambiguous')
    return {'parent': 'content', 'entry_count': len(rows), 'all_entry_schemas_checked': True,
        'complete_public_list_all_returned': True, 'exact_name_match_count': len(matches),
        'target_present': bool(matches),
        'target_regular_file': bool(matches) and matches[0]['type'] == 'file',
        'target_size_matches_expected': bool(matches) and matches[0]['size'] == ctx.dictionary_pin['size_bytes']}


def backup_page(ctx, cursor):
    page = ctx.quiet(ctx.api.backup_list, limit=100, cursor=cursor)
    require(type(page) is dict and type(page.get('items')) is list and len(page['items']) <= 100,
        'native_backup_page_shape_changed')
    require(type(page.get('count')) is int and page['count'] == len(page['items'])
        and type(page.get('total')) is int and page['total'] >= len(page['items'])
        and type(page.get('cursor')) is int and page['cursor'] == cursor
        and type(page.get('has_more')) is bool and type(page.get('next_cursor')) is int,
        'native_backup_pagination_shape_changed')
    for row in page['items']:
        require(type(row) is dict and set(row) == BACKUP_FIELDS, 'native_backup_record_fields_changed')
        require(type(row['backup_id']) is str and type(row['original_path']) is str
            and type(row['size_bytes']) is int and type(row['sha256']) is str
            and type(row['modified']) is int and type(row['created_at']) is int,
            'native_backup_record_types_changed')
    return page


def server_records(ctx, response_ids=None):
    cursor, visited, matches, identities = 0, set(), [], set()
    summary = {'pages_read': 0, 'records_read': 0, 'exact_records_observed': 0,
        'global_uniqueness_asserted': False, 'operation_metadata_available': False, 'search_limit_pages': 20}
    for _ in range(20):
        require(cursor not in visited, 'native_backup_cursor_cycle')
        visited.add(cursor)
        page = backup_page(ctx, cursor)
        summary['pages_read'] += 1
        summary['records_read'] += len(page['items'])
        for row in page['items']:
            if row['original_path'] == PATH:
                require(bool(row['backup_id'].strip()) and len(row['backup_id']) <= 1024
                    and row['backup_id'] not in identities, 'native_target_backup_identifier_invalid')
                identities.add(row['backup_id'])
                if pinned(row) == ctx.dictionary_pin:
                    matches.append(row)
        if matches and (response_ids is None or any(row['backup_id'] in response_ids for row in matches)):
            break
        if page['has_more'] is False:
            break
        require(page['items'] and page['next_cursor'] > cursor, 'native_backup_cursor_invalid')
        cursor = page['next_cursor']
    summary['exact_records_observed'] = len(matches)
    return matches, summary


def verify_runtime(ctx):
    observed = {}
    for key, service, name in (
        ('files.delete', ctx.legacy, 'delete'), ('files_v2.list_all', ctx.api, 'list_all'),
        ('files_v2._data', ctx.api, '_data'), ('files_v2.backup_list', ctx.api, 'backup_list'),
    ):
        observed[key] = _native_method_pin(service, name)
        require(observed[key] == SDK_PINS[key], 'native_sdk_definition_changed')
    backup_page(ctx, 0)
    ctx.report['native_sdk_definition_pins'] = observed
    ctx.report['native_backup_page_contract_verified'] = True
    ctx.report['atomic_delete_comparison_supported'] = False
    ctx.report['delete_race_limitation'] = ('Public delete(path) has no expected-hash parameter; '
        'fresh comparisons cannot exclude a change between the final read and deletion. Verified backups are retained.')
    ctx.native_runtime_verified = True


def remove_owned_dictionary(ctx, attempt):
    require(ctx.native_runtime_verified is True, 'native_delete_contract_not_verified')
    require(attempt.get('path') == PATH and attempt.get('kind') == 'new'
        and attempt.get('create_returned') is True and attempt.get('before_absent') is True
        and attempt.get('native_delete') is None,
        'native_delete_attempt_not_owned_or_already_used')
    require(attempt.get('expected_after') == ctx.dictionary_pin, 'native_delete_expected_pin_changed')
    require(ctx.fingerprint(ctx.dictionary_source) == ctx.dictionary_pin, 'native_delete_backup_source_changed')
    result = {'status': 'started', 'delete_calls': 0, 'native_backup_verified': False,
        'delete_response_confirmed': False, 'target_absence_verified': False,
        'server_backup_identifier_corroborated': False, 'atomic_delete_comparison_supported': False}
    attempt['native_delete'] = result
    ctx.checkpoint('native_delete_preflight')
    ctx.originals_guard()
    result['before_backup_listing'] = full_listing(ctx)
    require(all(result['before_backup_listing'][k] for k in
        ('target_present', 'target_regular_file', 'target_size_matches_expected')), 'native_delete_target_not_exact_present')
    require(ctx.read_server(PATH) == ctx.dictionary_pin, 'native_delete_target_changed_before_backup')
    ctx.protected_dictionary_backup(result)
    ctx.checkpoint('native_delete_backup_receipt_recorded')
    backup = result.get('native_backup_receipt')
    if backup is not None and pinned(backup) != ctx.dictionary_pin:
        ctx.preserve_captured_dictionary(backup, result)
        result['status'] = 'blocked_captured_concurrent_version'
        ctx.checkpoint('native_delete_captured_race_preserved')
        raise DeploymentError('native_delete_backup_captured_concurrent_bytes')
    require(result.get('protected_overwrite_returned') is True
        and result.get('backup_error_type') is None and backup is not None,
        'native_delete_backup_operation_unconfirmed')
    require(result.get('native_backup_guard_match') is True, 'native_delete_backup_guard_mismatch')
    checked = ctx.helper._verify_local_backup(backup)
    require(checked['remote_path'] == PATH and pinned(checked) == ctx.dictionary_pin, 'native_delete_backup_changed')
    result['native_backup_verified'] = True
    require(ctx.read_server(PATH) == ctx.dictionary_pin, 'native_delete_target_changed_after_backup')
    records, result['server_backup_before_delete'] = server_records(ctx)
    require(bool(records), 'native_delete_exact_server_backup_missing_before_delete')
    ctx.originals_guard()
    result['before_delete_listing'] = full_listing(ctx)
    require(all(result['before_delete_listing'][k] for k in
        ('target_present', 'target_regular_file', 'target_size_matches_expected')), 'native_delete_target_not_exact_at_delete')
    checked = ctx.helper._verify_local_backup(backup)
    require(pinned(checked) == ctx.dictionary_pin and checked['remote_path'] == PATH, 'native_delete_backup_changed_at_delete')
    require(ctx.read_server(PATH) == ctx.dictionary_pin, 'native_delete_target_changed_immediately_before_delete')
    result['delete_calls'] = 1
    ctx.report['site_file_writes'] += 1
    ctx.report['dictionary_writes'] += 1
    ctx.checkpoint('native_delete_single_public_call')
    response_ids = set()
    try:
        response = ctx.quiet(ctx.legacy.delete, PATH)
        result['delete_returned'] = True
        fs, result['delete_response'] = _normalize_delete_response(response)
        result['delete_response_confirmed'] = True
        response_ids = _response_backup_identifiers(fs)
        result['response_backup_identifier_count'] = len(response_ids)
        require(len(response_ids) == 1, 'delete_response_backup_identifier_not_unique')
    except Exception as exc:
        result['delete_error_type'] = type(exc).__name__
        if isinstance(exc, DeploymentError):
            result['delete_error_code'] = str(exc)
    # These independent reads also run after ambiguous delete responses.
    try:
        result['after_delete_listing'] = full_listing(ctx)
        result['target_absence_verified'] = result['after_delete_listing']['target_present'] is False
    except Exception as exc:
        result['absence_error_type'] = type(exc).__name__
    try:
        records, result['server_backup_after_delete'] = server_records(ctx, response_ids or None)
        result['exact_server_backup_metadata_present'] = bool(records)
        linked = [row for row in records if row['backup_id'] in response_ids]
        if len(response_ids) == 1 and len(linked) == 1:
            result['server_backup_identifier_corroborated'] = True
            result['corroborated_server_backup'] = {'original_path': PATH, **ctx.dictionary_pin,
                'backup_identifier_sha256': hashlib.sha256(linked[0]['backup_id'].encode()).hexdigest(),
                'observed_key': 'backup_id', 'nesting_predeclared': False}
    except Exception as exc:
        result['server_backup_reconcile_error_type'] = type(exc).__name__
    result['deletion_succeeded'] = result['delete_response_confirmed'] and result['target_absence_verified']
    result['backup_attribution_verified'] = result['server_backup_identifier_corroborated']
    success = all(result.get(key) is True for key in ('native_backup_verified', 'delete_response_confirmed',
        'target_absence_verified', 'server_backup_identifier_corroborated'))
    result['status'] = ('removed_verified' if success else
        'removed_effect_confirmed_backup_attribution_unverified' if result['deletion_succeeded']
        else 'failed_readonly_reconciled_no_retry')
    ctx.checkpoint('native_delete_result_recorded')
    return result


def _native_method_pin(service, name):
    definition = inspect.getattr_static(service, name, None)
    if isinstance(definition, (staticmethod, classmethod)):
        definition = definition.__func__
    require(inspect.isfunction(definition), 'native_sdk_definition_unavailable')
    source = textwrap.dedent(inspect.getsource(definition)).encode('utf-8')
    return {'size_bytes': len(source), 'sha256': hashlib.sha256(source).hexdigest()}

def _normalize_delete_response(response):
    """Reproduce the observed public response envelope without calling _data.

    The source-only probe proves json-dict precedence and text-JSON fallback.
    Error messages, HTTP headers and raw body values are never logged here.
    """
    require(type(response) is dict, 'delete_response_not_object')
    body = response.get('json')
    source = 'json'
    if type(body) is not dict and type(response.get('text')) is str:
        source = 'text'
        require(len(response['text']) <= 2 * 1024 * 1024, 'delete_response_text_too_large')
        try:
            body = json.loads(response['text'])
        except (ValueError, TypeError):
            raise DeploymentError('delete_response_text_not_json') from None
    require(type(body) is dict, 'delete_body_not_object')
    require(response.get('ok') is True and body.get('ok') is True, 'delete_outer_or_body_not_ok')
    fs = body.get('fs')
    require(type(fs) is dict, 'delete_body_fs_not_object')
    require(body.get('outcome') == 'success' and fs.get('operation') == 'delete',
            'delete_documented_success_not_confirmed')
    # Return only the private fs object and safe fixed flags. The caller must
    # explicitly validate any server-backup field against its observed contract.
    return fs, {'outer_ok': True, 'body_ok': True, 'body_outcome_success': True,
                'fs_operation_delete': True, 'envelope_source': source}

def _response_backup_identifiers(fs):
    """Observe only the known key; corroboration supplies its meaning, not nesting."""
    found, pending, visited = set(), [(fs, 0)], 0
    while pending:
        item, depth = pending.pop()
        visited += 1
        require(visited <= 2048 and depth <= 12, 'delete_response_structure_too_large')
        if type(item) is dict:
            require(len(item) <= 512, 'delete_response_object_too_large')
            for key, value in item.items():
                if key == 'backup_id' and type(value) is str and value.strip():
                    require(len(value) <= 1024, 'delete_response_backup_id_too_large')
                    found.add(value)
                if type(value) in (dict, list):
                    pending.append((value, depth + 1))
        elif type(item) is list:
            require(len(item) <= 512, 'delete_response_list_too_large')
            pending.extend((value, depth + 1) for value in item if type(value) in (dict, list))
    return found
