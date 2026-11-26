"""AP-125 protected deployment: six exact files, owner-only static mock.

Local preparation only. Exact evidence, runtime contracts and fresh source
guards must all pass before writes. New files have a verified rollback path.
Importing this module performs no site, browser or filesystem operations.
The caller must pass frozen release pins, preserving failed historical evidence.
"""
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
QUEUE = 'Garik1974/chatgpt-cloud-agent'
BRANCH = 'main'
SOURCE_REF = '66a0ce3666fa720c764d1962bcb92262a6b6e608'
ORDER = ['admin2/proposal-frame.php','admin2/assets/vs-dash-proposal.js',
         'admin2/index.php','admin2/_layout.php','lib/dash/menu59.json','admin-checklist.html']
NEW_PATHS = frozenset(ORDER[:2])
EXISTING_PATHS = frozenset(ORDER[2:])
BUNDLE_PIN = {'size_bytes': 338459, 'sha256': '58863f39d01f89a392de0b1a5fa9b1b14ce481170a4549714e556aa27d04d836'}
MANIFEST_PIN = {'size_bytes': 5348, 'sha256': '68ed16eb0ddb66d8d453c6f60fab91b788974204dc7a6d70710a8a2b7eabe9fd'}
MANIFEST_EXPECTED = {'schema': 'viksale-proposal-deployment-bundle/v1', 'stage_id': 'AP-125', 'stream_id': 'stream_224b355297', 'site': 'https://cc131013.tw1.ru', 'source_repository': 'Garik1974/COPY-VikSale', 'source_ref': '66a0ce3666fa720c764d1962bcb92262a6b6e608', 'site_files': [{'remote_path': 'admin2/proposal-frame.php', 'local_name': 'after/admin2/proposal-frame.php', 'overwrite': False, 'before': None, 'after': {'size_bytes': 248064, 'sha256': 'a17505d0ab8fa01547229738669fc3b12e7fc0ed37f1ab982126efeae56978ff'}}, {'remote_path': 'admin2/assets/vs-dash-proposal.js', 'local_name': 'after/admin2/assets/vs-dash-proposal.js', 'overwrite': False, 'before': None, 'after': {'size_bytes': 5717, 'sha256': 'eae4b20998aaa96b430a6a66c3fa8ef63db3c27c33a1923c3e01ae624e521ff8'}}, {'remote_path': 'admin2/index.php', 'local_name': 'after/admin2/index.php', 'overwrite': True, 'before': {'size_bytes': 9424, 'sha256': 'c185edf94accd5a1de22c4ecc14f06cf87568062d1eb7d30679b44b9ec1e8670'}, 'after': {'size_bytes': 9579, 'sha256': '8e1259ecb899fa268e46ed30f546e54c3f47299b0e1310f983b0b7b5ca6d23e0'}}, {'remote_path': 'admin2/_layout.php', 'local_name': 'after/admin2/_layout.php', 'overwrite': True, 'before': {'size_bytes': 15872, 'sha256': '159d2f888e872314a6e0968f3cd9d2a24807687647d06f6d81f2c9585c9a296e'}, 'after': {'size_bytes': 15973, 'sha256': '66d59fe253057438b2e29015310874fe31267086d7235ae22ee212d97c51dfee'}}, {'remote_path': 'lib/dash/menu59.json', 'local_name': 'after/lib/dash/menu59.json', 'overwrite': True, 'before': {'size_bytes': 78007, 'sha256': '7cb3462134281a9d4964c986c9cce243ef267427f0eab67c347e99c9534ff5d0'}, 'after': {'size_bytes': 78042, 'sha256': 'd79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d'}}, {'remote_path': 'admin-checklist.html', 'local_name': 'after/admin-checklist.html', 'overwrite': True, 'before': {'size_bytes': 374782, 'sha256': '3fe4c0733b90f6f74c5034a1f627bc80f1a632b7b3d4298476823923c7e18430'}, 'after': {'size_bytes': 374792, 'sha256': '9e7d1ce10fa13fda69d85bf3414ff5d149c59b2664497f19684e558268f99033'}}], 'module_files': [{'local_name': 'modules/backup_adapter.py', 'size_bytes': 13141, 'sha256': '6f8b579814f1eb81368b2d573d6442e2fc170b23fb6a93bd3bd71e2eeb02acc4'}, {'local_name': 'modules/acceptance_r5.py', 'size_bytes': 64835, 'sha256': 'b999ecf240260f1e77fb00e05bd6fd3b4104565ad9e0c4d538d1e371bcbb69b5'}], 'acceptance_inputs': [{'local_name': 'acceptance_inputs/checklist-after.html', 'size_bytes': 374792, 'sha256': '9e7d1ce10fa13fda69d85bf3414ff5d149c59b2664497f19684e558268f99033'}, {'local_name': 'acceptance_inputs/checklist-before.html', 'size_bytes': 374782, 'sha256': '3fe4c0733b90f6f74c5034a1f627bc80f1a632b7b3d4298476823923c7e18430'}, {'local_name': 'acceptance_inputs/manifest.json', 'size_bytes': 1105, 'sha256': '98d7602a6ca7bd17b3451a13b5c7af7bbf8a5700dbaceccc8e590f7e09a5e26c'}, {'local_name': 'acceptance_inputs/menu-after.json', 'size_bytes': 78042, 'sha256': 'd79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d'}, {'local_name': 'acceptance_inputs/menu-before.json', 'size_bytes': 78007, 'sha256': '7cb3462134281a9d4964c986c9cce243ef267427f0eab67c347e99c9534ff5d0'}, {'local_name': 'acceptance_inputs/plugin.js', 'size_bytes': 5717, 'sha256': 'eae4b20998aaa96b430a6a66c3fa8ef63db3c27c33a1923c3e01ae624e521ff8'}, {'local_name': 'acceptance_inputs/proposal-frame.php', 'size_bytes': 248064, 'sha256': 'a17505d0ab8fa01547229738669fc3b12e7fc0ed37f1ab982126efeae56978ff'}], 'evidence_files': [{'local_name': 'evidence/proposal_php_preflight_report.json', 'size_bytes': 2901, 'sha256': 'e0c105bc86f0f08267518d4d86e3a047651d6e20f5e3a323518062df9b7c193e'}], 'dependencies': [{'path': 'admin2/assets/vs-dash.min.js', 'size_bytes': 175310, 'sha256': 'a4c867f54ee3a8468c126742421cf9db9c443430fcf987af112a6c65d6ad4f2c'}, {'path': 'lib/dash/VsDash.php', 'size_bytes': 57911, 'sha256': 'acae05fb1c05a86ad0ec045a2282638a3fbdbf91873a3be147de9b2406046ae7'}, {'path': 'lib/dash/VsDashAccess.php', 'size_bytes': 42848, 'sha256': '3fbd199c209d958091fc0bbab369791672210e688fdf5d6d063849b4105e34bc'}], 'layout_integration': {'after_core': True, 'existing_nonce': True, 'defer': True, 'one_added_script_only': True, 'cache_token': '125.20261125.r2'}, 'release_requirements': ['mock_pass_exact_module_and_inputs', 'new_layout_php_lint_exact_bytes', 'confirmed_sdk_new_file_rollback_contract'], 'deployment_status': 'prepared_release_prerequisites_pending'}
CORE_LINE = b'<script src="/admin2/assets/vs-dash.min.js?v=59.20261125.audit1" nonce="<?= $n ?>" defer></script>'
PROPOSAL_LINE = b'<script src="/admin2/assets/vs-dash-proposal.js?v=125.20261125.r2" nonce="<?= $n ?>" defer></script>'
PHP_REPORT_PIN = {'size_bytes':2901,'sha256':'e0c105bc86f0f08267518d4d86e3a047651d6e20f5e3a323518062df9b7c193e'}
PHP_JOB = '469553108f28731f7cfe0fdc89fd951e'
LAYOUT_PHP_REPORT_PIN = {'size_bytes':2435,'sha256':'d96876129f8aff37408e5b8923bc8e79259310684493adb2afc67075c1eec51c'}
LAYOUT_PHP_JOB = 'b3c8a60b609a789b6803d297cd6e85a4'
PHP_ARCHIVE = {'size_bytes':34185054,'sha256':'38808a798485e1c0938dfcce7e942131415fc6c7834f83a5a85a4c4edb5539d6'}
driver = api = backup_adapter = acceptance = temporary = None
OUT = IN = private = prepared = None
REPORT = None

class DeploymentError(RuntimeError):
    pass

def require(ok, code):
    if not ok:
        raise DeploymentError(code)

def stamp():
    return datetime.now(timezone.utc).isoformat()

def fingerprint(path):
    p = Path(path)
    digest = hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return {'size_bytes': p.stat().st_size, 'sha256': digest.hexdigest()}

def pinned(value):
    require(isinstance(value, dict), 'manifest_fingerprint_not_object')
    size = value.get('size_bytes', value.get('size'))
    sha = value.get('sha256')
    require(type(size) is int and size >= 0 and isinstance(sha, str)
            and re.fullmatch(r'[a-f0-9]{64}', sha), 'manifest_fingerprint_invalid')
    return {'size_bytes': size, 'sha256': sha}

def module_from(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def context():
    """A root element alone is not evidence of an authenticated session."""
    return driver.execute_script("""
        if (location.origin !== 'https://cc131013.tw1.ru' || location.pathname !== '/admin2/') return null;
        const r=document.querySelector('[data-vd-root]');
        if (!r) return null;
        const role=r.getAttribute('data-role') || '';
        if (!['owner','admin','accountant','moderator','support','ads','editor'].includes(role)) return null;
        return {role:role, viewas:!!(r.getAttribute('data-viewas')||'').trim()};
    """)

def wait_owner():
    driver.get(SITE + '/admin2/?s=audit')
    REPORT['owner_on_protected_page'] = context() == {'role': 'owner', 'viewas': False}
    if REPORT['owner_on_protected_page']:
        REPORT['owner_wait'] = {'status': 'owner_confirmed', 'timeout_seconds': 900, 'prefilled_form_submitted': False}
        checkpoint('owner_confirmed')
        return
    driver.get(SITE + '/admin2/login.php')
    deadline = time.monotonic() + 900
    attempted_autofill_submit = False
    REPORT['owner_wait'] = {'status': 'waiting', 'timeout_seconds': 900,
                            'prefilled_form_submitted': False}
    checkpoint('awaiting_local_owner_login')
    print(json.dumps({'stage': 'awaiting_local_owner_login', 'timeout_seconds': 900}))
    while time.monotonic() < deadline:
        ctx = context()
        if ctx and ctx['role'] == 'owner' and not ctx['viewas']:
            REPORT['owner_wait']['status'] = 'owner_confirmed'
            REPORT['owner_on_protected_page'] = True
            checkpoint('owner_confirmed')
            return
        # Inspect only browser-computed validity booleans, never field values.
        if not attempted_autofill_submit:
            prefilled = driver.execute_script("""
                const visible=e=>e && e.getClientRects().length>0 && !e.disabled;
                const p=[...document.querySelectorAll('input[type=password]')].find(visible);
                const f=p && p.form;
                const u=f && [...f.querySelectorAll('input[type=email],input[type=text]')].find(visible);
                return !!(p && u && p.required && u.required && p.validity.valid && u.validity.valid
                    && !p.validity.valueMissing && !u.validity.valueMissing);
            """)
            if prefilled:
                buttons = driver.find_elements(By.XPATH, "//button[normalize-space()='Войти'] | //input[@type='submit' and @value='Войти']")
                buttons = [b for b in buttons if b.is_displayed() and b.is_enabled()]
                if len(buttons) == 1:
                    buttons[0].click()
                    attempted_autofill_submit = True
                    REPORT['owner_wait']['prefilled_form_submitted'] = True
                    checkpoint()
        time.sleep(0.5)
    REPORT['owner_wait']['status'] = 'timed_out'
    raise DeploymentError('owner_session_not_available')


def checkpoint(stage=None):
    if stage:
        REPORT['stage'] = stage
    REPORT['updated_at'] = stamp()
    pending = OUT/'proposal_deployment.pending.json'
    with pending.open('w',encoding='utf-8',newline='\n') as stream:
        stream.write(json.dumps(REPORT,ensure_ascii=False,indent=2)+'\n')
        stream.flush();os.fsync(stream.fileno())
    os.replace(pending,OUT/'proposal_deployment.json')


def rollback_checkpoint(stage=None):
    try:
        checkpoint(stage)
    except Exception as exc:
        REPORT.setdefault('rollback_reporting_errors',[]).append(type(exc).__name__)


def read_server(remote_path, suffix):
    require(remote_path in set(ORDER) | {x['path'] for x in MANIFEST_EXPECTED['dependencies']},
            'read_path_not_scoped')
    destination = private/(suffix+'__'+remote_path.replace('/','__'))
    api.read_to_file(remote_path,str(destination))
    return fingerprint(destination)


def exists_exact(remote_path):
    require(remote_path in NEW_PATHS,'absence_path_not_new')
    value = api.exists(remote_path)
    require(type(value) is bool,'exists_contract_unexpected')
    return value


def ensure_new_paths_absent(label):
    checks = []
    for path in ORDER[:2]:
        exists = exists_exact(path)
        checks.append({'path':path,'exists':exists})
        require(exists is False,'new_target_already_exists')
    REPORT[label] = checks


"""Reviewed native rollback helpers; inert until integrated and gated by evidence."""
import contextlib
import inspect
import textwrap

NATIVE_SDK_PINS = {
    'files.delete': {'size_bytes': 90, 'sha256': '6c083b072bf6b81ef717240e1346c443ba6f721e970fc1f9daacfafacfdfc54b'},
    'files_v2.list_all': {'size_bytes': 545, 'sha256': '6de97c1a545d8541416510d48b3b5daa683f363ff9b40ff9151935ca980f54ed'},
    'files_v2._data': {'size_bytes': 957, 'sha256': '424bc8bfc9c8929ccc5b7a3af14a8c62793b979712accfd12fe7187719cee341'},
    'files_v2.backup_list': {'size_bytes': 140, 'sha256': '687bb3ae9272607040104935191168ef77906bf5ff7cb02aa447c9d5ed5d4281'},
}
NATIVE_LIST_FIELDS = frozenset({'modified', 'name', 'path', 'size', 'type'})
NATIVE_EVIDENCE_VERIFIED = False
NATIVE_RUNTIME_VERIFIED = False
legacy = None
NATIVE_EVIDENCE = {
    'native_fixture': {'job_id': 'f480c80b60b93ed6906ec2bf97afb07b',
        'filename': 'native_rollback_fixture_report.json',
        'report_pin': {'size_bytes': 5426, 'sha256': '6f05eecf85fe90473fa690d3651697be864d33f7b888fa220e2026e4f88a2678'}},
    'native_envelope': {'job_id': '822ff2a769114635ac59b67c8af6b8ce',
        'filename': 'file_response_envelope_contract.json',
        'report_pin': {'size_bytes': 2479, 'sha256': 'baf7b4bb0d26af757b648660a6762f680c0ae3d38b78a98311229dfd9efdf788'}},
    'native_reconcile': {'job_id': '7615ee8cc1204ff1a9a61e4e31b4c252',
        'filename': 'native_backup_reconcile_report.json',
        'report_pin': {'size_bytes': 5444, 'sha256': '71ceae4b7ee1eb891f5fc66718964944f1b464ca817acda71e837388d017e371'}},
}
NATIVE_FIXTURE_PATH = 'admin2/assets/ap125-rollback-proof-f480c80b60b93ed6906ec2bf97afb07b.txt'
NATIVE_FIXTURE_PIN = {'size_bytes': 162, 'sha256': 'ed6fce59c83075913040993663d46632000f83b5bcf738f6c97ea7aa15f8b4c3'}
NATIVE_BACKUP_FIELDS = frozenset({'backup_id', 'original_path', 'size_bytes', 'modified', 'sha256', 'created_at'})


def require_removal_contract(release):
    """Bind reviewed effects and source proof without rewriting the failed test."""
    global NATIVE_EVIDENCE_VERIFIED
    evidence = {}
    for key, expected in NATIVE_EVIDENCE.items():
        value, record = frozen_evidence(release, key, expected['filename'])
        require(record == {'job_id': expected['job_id'], 'report_pin': expected['report_pin']},
                'native_evidence_release_pin_changed')
        require(value.get('job_id') == expected['job_id'] and value.get('stream_id') == STREAM,
                'native_evidence_identity_changed')
        evidence[key] = value
    fixture = evidence['native_fixture']
    require(fixture.get('schema') == 'viksale-native-rollback-fixture/v1' and
            fixture.get('stage_id') == 'AP-125' and fixture.get('status') == 'failed' and
            fixture.get('fixture_path') == NATIVE_FIXTURE_PATH and
            fixture.get('fixture_pin') == NATIVE_FIXTURE_PIN and
            fixture.get('allowed_remote_mutation_paths') == [NATIVE_FIXTURE_PATH] and
            all(fixture.get(key) is False for key in ('production_files_changed', 'database_access',
                'browser_used', 'delete_response_confirmed', 'fixture_cycle_verified',
                'production_delete_contract_ready', 'atomic_delete_comparison_supported')) and
            all(fixture.get(key) is True for key in ('create_returned', 'native_backup_verified',
                'native_backup_guard_match', 'protected_overwrite_returned', 'delete_returned',
                'fixture_absence_verified')) and
            all(fixture.get(key) == 1 for key in ('create_calls', 'protected_overwrite_calls', 'delete_calls')) and
            fixture.get('error_code') == 'fixture_absent_delete_response_unconfirmed_no_retry',
            'native_fixture_historical_effects_not_exact')
    receipt = fixture.get('native_backup_receipt', {})
    require(receipt.get('schema') == 'cloud-agent-site-file-backup/v1' and
            receipt.get('remote_path') == NATIVE_FIXTURE_PATH and pinned(receipt) == NATIVE_FIXTURE_PIN and
            receipt.get('verified') is True and receipt.get('site_binding_confirmed') is True and
            receipt.get('site_domain') == 'cc131013.tw1.ru' and
            fixture.get('created_readback') == fixture.get('after_native_backup_readback') ==
            fixture.get('immediately_before_delete_pin') == NATIVE_FIXTURE_PIN,
            'native_fixture_backup_or_readback_not_exact')
    listing = fixture.get('after_delete_listing', {})
    require(listing.get('entry_count') == 53 and listing.get('all_entry_schemas_checked') is True and
            listing.get('complete_public_list_all_returned') is True and
            listing.get('exact_name_match_count') == 0 and listing.get('fixture_present') is False,
            'native_fixture_full_absence_not_confirmed')
    require(fixture.get('cleanup', {}).get('remote_cleanup_retries') == 0 and
            fixture['cleanup'].get('native_backup_deleted_by_probe') is False and
            fixture['cleanup'].get('private_workspace_removed') is True,
            'native_fixture_cleanup_or_retry_scope_changed')
    envelope = evidence['native_envelope']
    require(envelope.get('schema') == 'viksale-sdk-response-envelope-contract/v1' and
            envelope.get('status') == 'completed_source_only_probe' and envelope.get('site_requests') == 0 and
            all(envelope.get(key) is False for key in ('site_writes', 'database_access', 'browser_used',
                'sdk_methods_invoked', 'selected_definition_invoked', 'instance_state_serialized',
                'raw_response_or_logs_read')) and
            envelope.get('files_v2._data', {}).get('source_size_bytes') == NATIVE_SDK_PINS['files_v2._data']['size_bytes'] and
            envelope['files_v2._data'].get('source_sha256') == NATIVE_SDK_PINS['files_v2._data']['sha256'],
            'native_envelope_source_proof_changed')
    reconcile = evidence['native_reconcile']
    require(reconcile.get('schema') == 'viksale-native-backup-reconcile/v1' and
            reconcile.get('status') == 'exact_fixture_backup_records_observed' and
            reconcile.get('fixture_job_id') == NATIVE_EVIDENCE['native_fixture']['job_id'] and
            reconcile.get('fixture_path') == NATIVE_FIXTURE_PATH and
            reconcile.get('fixture_absence_verified') is True and
            reconcile.get('sdk_source_pins_verified') is True and
            all(reconcile.get(key) is False for key in ('site_writes', 'database_access', 'browser_used',
                'original_fixture_job_status_rewritten', 'global_backup_record_uniqueness_asserted')) and
            reconcile.get('delete_calls') == reconcile.get('write_calls') == 0,
            'native_readonly_reconcile_not_verified')
    rows = reconcile.get('matches')
    require(type(rows) is list and len(rows) == 2 and reconcile.get('matching_records_on_observed_page') == 2,
            'native_reconcile_record_count_changed')
    for row in rows:
        require(row.get('exact_fixture_path_fields') == [['original_path']] and
                row.get('id_fields') == [{'field_path': ['backup_id'], 'kind': 'string', 'nonempty': True}] and
                row.get('size_fields') == [{'field_path': ['size_bytes'], 'kind': 'integer', 'matches_fixture': True}] and
                row.get('hash_fields') == [{'field_path': ['sha256'], 'kind': 'string', 'matches_fixture': True}] and
                row.get('operation_fields') == [] and row.get('delete_backup_metadata_complete') is False and
                set(row.get('record_shape', {}).get('fields', {})) == NATIVE_BACKUP_FIELDS,
                'native_reconcile_observed_field_contract_changed')
    listing = reconcile.get('directory', {})
    require(listing.get('parent') == 'admin2/assets' and listing.get('entry_count') == 53 and
            listing.get('all_entry_schemas_checked') is True and listing.get('complete_list_all_returned') is True and
            listing.get('fixture_exact_name_present') is False,
            'native_reconcile_full_absence_not_confirmed')
    NATIVE_EVIDENCE_VERIFIED = True
    REPORT['new_file_rollback_contract'] = {
        'status': 'reconciled_native_effects_and_observed_public_contract',
        'historical_fixture_status': 'failed', 'historical_response_reconstructed': False,
        'historical_delete_backup_attribution_claimed': False, 'historical_server_metadata_matches': 2,
        'runtime_definition_and_state_checks_required': True, 'new_test_mutations_required': False,
        'evidence': {key: {'job_id': row['job_id'], 'report_pin': row['report_pin']}
                     for key, row in NATIVE_EVIDENCE.items()},
    }


class _DiscardNativeOutput:
    def __init__(self):
        self.characters = 0

    def write(self, value):
        self.characters += len(value)
        return len(value)

    def flush(self):
        return None


def _native_call(function, *args, **kwargs):
    discarded = _DiscardNativeOutput()
    try:
        with contextlib.redirect_stdout(discarded), contextlib.redirect_stderr(discarded):
            return function(*args, **kwargs)
    finally:
        REPORT['suppressed_native_output_characters'] = (
            REPORT.get('suppressed_native_output_characters', 0) + discarded.characters)


def _native_method_pin(service, name):
    definition = inspect.getattr_static(service, name, None)
    if isinstance(definition, (staticmethod, classmethod)):
        definition = definition.__func__
    require(inspect.isfunction(definition), 'native_sdk_definition_unavailable')
    source = textwrap.dedent(inspect.getsource(definition)).encode('utf-8')
    return {'size_bytes': len(source), 'sha256': hashlib.sha256(source).hexdigest()}


def _verify_native_runtime_contract():
    global NATIVE_RUNTIME_VERIFIED
    require(NATIVE_EVIDENCE_VERIFIED is True, 'native_evidence_not_verified')
    observed = {}
    for key, service, name in (
        ('files.delete', legacy, 'delete'), ('files_v2.list_all', api, 'list_all'),
        ('files_v2._data', api, '_data'), ('files_v2.backup_list', api, 'backup_list'),
    ):
        observed[key] = _native_method_pin(service, name)
        require(observed[key] == NATIVE_SDK_PINS[key], 'native_sdk_definition_changed')
    REPORT['native_sdk_definition_pins'] = observed
    REPORT['atomic_delete_comparison_supported'] = False
    REPORT['delete_race_limitation'] = (
        'Public delete(path) has no expected-hash parameter. Fresh comparisons block observed changes; '
        'a change between the last read and deletion cannot be excluded. Verified backups are retained.')
    _backup_page(0)
    preflight = [_full_new_file_listing(path, next(pinned(row['after']) for row in MANIFEST_EXPECTED['site_files']
                  if row['remote_path'] == path)) for path in ORDER[:2]]
    require(all(row['target_present'] is False for row in preflight), 'native_preflight_new_path_already_exists')
    REPORT['native_contract_preflight_listings'] = preflight
    REPORT['native_backup_page_contract_verified'] = True
    NATIVE_RUNTIME_VERIFIED = True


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


def _full_new_file_listing(remote_path, expected):
    require(remote_path in NEW_PATHS, 'native_listing_path_not_new')
    target = PurePosixPath(remote_path)
    parent, name = target.parent.as_posix(), target.name
    require(parent in ('admin2', 'admin2/assets'), 'native_listing_parent_not_scoped')
    rows = _native_call(api.list_all, parent)
    require(type(rows) is list and len(rows) <= 20000, 'native_full_listing_not_bounded_flat_list')
    seen, matches = set(), []
    for row in rows:
        require(type(row) is dict and set(row) == NATIVE_LIST_FIELDS, 'native_listing_fields_changed')
        require(type(row['modified']) is int and type(row['name']) is str and
                type(row['path']) is str and type(row['type']) is str and
                (row['size'] is None or type(row['size']) is int and row['size'] >= 0),
                'native_listing_types_changed')
        entry_name = row['name']
        require(bool(entry_name) and entry_name not in ('.', '..') and '/' not in entry_name and
                '\\' not in entry_name and '\x00' not in entry_name and PurePosixPath(entry_name).name == entry_name,
                'native_listing_name_not_basename')
        require(entry_name not in seen, 'native_listing_duplicate_name')
        seen.add(entry_name)
        if entry_name == name:
            matches.append(row)
    require(len(matches) <= 1, 'native_listing_target_ambiguous')
    return {'parent': parent, 'entry_count': len(rows), 'all_entry_schemas_checked': True,
            'complete_public_list_all_returned': True, 'exact_name_match_count': len(matches),
            'target_present': bool(matches),
            'target_size_matches_expected': bool(matches) and matches[0]['size'] == expected['size_bytes']}


def _backup_page(cursor):
    """Validate the observed public backup_list envelope; never log raw rows."""
    page = _native_call(api.backup_list, limit=100, cursor=cursor)
    require(type(page) is dict and type(page.get('items')) is list and len(page['items']) <= 100,
            'native_backup_page_shape_changed')
    require(type(page.get('count')) is int and page['count'] == len(page['items']) and
            type(page.get('total')) is int and page['total'] >= len(page['items']) and
            type(page.get('cursor')) is int and page['cursor'] == cursor and
            type(page.get('has_more')) is bool and type(page.get('next_cursor')) is int,
            'native_backup_pagination_shape_changed')
    for row in page['items']:
        require(type(row) is dict and set(row) == NATIVE_BACKUP_FIELDS,
                'native_backup_record_fields_changed')
        # Old unrelated entries are inspected only for the observed shape.
        # Their digest, identifiers and restore fitness are not our targets.
        require(type(row['backup_id']) is str and type(row['original_path']) is str and
                type(row['size_bytes']) is int and type(row['sha256']) is str and
                type(row['modified']) is int and type(row['created_at']) is int,
                'native_backup_record_types_changed')
    return page


def _server_backup_records(remote_path, expected, response_ids=None):
    """Find exact metadata in bounded observed pages; never assert global uniqueness."""
    require(remote_path in NEW_PATHS, 'native_backup_lookup_path_not_new')
    cursor, visited, matches, identities = 0, set(), [], set()
    summary = {'pages_read': 0, 'records_read': 0, 'exact_records_observed': 0,
               'global_uniqueness_asserted': False, 'operation_metadata_available': False}
    for _ in range(20):
        require(cursor not in visited, 'native_backup_cursor_cycle')
        visited.add(cursor)
        page = _backup_page(cursor)
        summary['pages_read'] += 1
        summary['records_read'] += len(page['items'])
        for row in page['items']:
            if row['original_path'] == remote_path:
                require(bool(row['backup_id'].strip()) and len(row['backup_id']) <= 1024 and
                        row['backup_id'] not in identities, 'native_target_backup_identifier_invalid')
                identities.add(row['backup_id'])
                actual = pinned(row)
                if actual == expected:
                    matches.append(row)
        if matches and (response_ids is None or any(row['backup_id'] in response_ids for row in matches)):
            break
        if page['has_more'] is False:
            break
        require(page['items'] and page['next_cursor'] > cursor, 'native_backup_cursor_invalid')
        cursor = page['next_cursor']
    summary['exact_records_observed'] = len(matches)
    summary['search_limit_pages'] = 20
    return matches, summary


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


def _fresh_original_reference_guard(stage):
    rows = []
    for entry in MANIFEST_EXPECTED['site_files']:
        if not entry['overwrite']:
            continue
        path = entry['remote_path']
        actual = read_server(path, stage)
        content = (private/(stage+'__'+path.replace('/', '__'))).read_bytes()
        row = {'path': path, 'original_pin_matches': actual == pinned(entry['before']),
               'new_references_absent': b'proposal-frame.php' not in content and b'vs-dash-proposal.js' not in content}
        rows.append(row)
    REPORT.setdefault('native_delete_reference_checks', []).append({'stage': stage, 'files': rows})
    require(len(rows) == 4 and all(row['original_pin_matches'] and row['new_references_absent'] for row in rows),
            'native_delete_original_reference_guard_failed')


def _preserve_captured_concurrent_new_file(path, expected, backup, result):
    """Undo our identical overwrite if its verified backup captured other bytes."""
    current = read_server(path, 'native_backup_race_current')
    if current == pinned(backup):
        result['concurrent_content_preservation'] = 'already_captured_version'
    elif current == expected:
        checked = backup_adapter._verify_local_backup(backup)
        require(checked['remote_path'] == path and pinned(checked) == pinned(backup),
                'native_race_backup_changed')
        _native_call(api.restore_site_file_backup, backup['backup_path'])
        restored = read_server(path, 'native_backup_race_restored')
        require(restored == pinned(backup), 'native_race_restore_readback_failed')
        result['concurrent_content_preservation'] = 'captured_version_restored_verified'
    else:
        result['concurrent_content_preservation'] = 'other_current_bytes_preserved_backup_retained'


def remove_new_file(attempt):
    """One public delete with exact guards, native backup and independent readback."""
    require(NATIVE_EVIDENCE_VERIFIED is True and NATIVE_RUNTIME_VERIFIED is True,
            'native_delete_contract_not_verified')
    path = attempt.get('path')
    require(path in NEW_PATHS and attempt.get('kind') == 'new' and attempt.get('create_returned') is True and
            attempt.get('before_absent') is True and attempt.get('native_delete') is None,
            'native_delete_attempt_not_owned_or_already_used')
    entry = next(row for row in MANIFEST_EXPECTED['site_files'] if row['remote_path'] == path)
    expected = pinned(entry['after'])
    require(attempt.get('expected_after') == expected, 'native_delete_expected_pin_changed')
    source = prepared/entry['local_name']
    require(fingerprint(source) == expected, 'native_delete_backup_source_changed')
    result = {'status': 'started', 'delete_calls': 0, 'native_backup_verified': False,
              'delete_response_confirmed': False, 'target_absence_verified': False,
              'server_backup_identifier_corroborated': False, 'atomic_delete_comparison_supported': False}
    attempt['native_delete'] = result
    checkpoint('native_delete_preflight')
    _fresh_original_reference_guard('before_native_backup')
    result['before_backup_listing'] = _full_new_file_listing(path, expected)
    require(result['before_backup_listing']['target_present'] and
            result['before_backup_listing']['target_size_matches_expected'], 'native_delete_target_not_exact_present')
    require(read_server(path, 'before_native_backup') == expected, 'native_delete_target_changed_before_backup')
    prior = backup_adapter.normalize_backup_inventory(_native_call(api.site_file_backups, limit=100))
    backup_adapter.register_backup_attempt(path, expected)
    raw, backup_error = None, None
    result['protected_overwrite_attempted'] = True
    checkpoint('native_delete_protected_backup')
    try:
        raw = _native_call(api.write_file, path, str(source), overwrite=True)
        result['protected_overwrite_returned'] = True
        receipt = backup_adapter.resolve_write_backup(raw, prior, [], path)
        result['native_backup_receipt'] = backup_adapter.backup_record_safe(receipt)
        result['native_backup_guard_match'] = receipt.get('guard_match') is True
    except Exception as exc:
        backup_error = exc
        result['backup_error_type'] = type(exc).__name__
        if 'native_backup_receipt' not in result:
            try:
                later = backup_adapter.normalize_backup_inventory(_native_call(api.site_file_backups, limit=100))
                receipt = backup_adapter.resolve_write_backup(raw, prior, later, path)
                result['native_backup_receipt'] = backup_adapter.backup_record_safe(receipt)
                result['native_backup_guard_match'] = receipt.get('guard_match') is True
            except Exception as lookup:
                result['backup_lookup_error_type'] = type(lookup).__name__
    # This checkpoint is deliberately strict: a verified receipt must be
    # durable before guard assertions or any subsequent deletion can run.
    checkpoint('native_delete_backup_receipt_recorded')
    backup = result.get('native_backup_receipt')
    if backup is not None and pinned(backup) != expected:
        _preserve_captured_concurrent_new_file(path, expected, backup, result)
        result['status'] = 'blocked_captured_concurrent_version'
        rollback_checkpoint()
        raise DeploymentError('native_delete_backup_captured_concurrent_bytes')
    require(backup_error is None and backup is not None and result.get('protected_overwrite_returned') is True,
            'native_delete_backup_operation_unconfirmed')
    require(result.get('native_backup_guard_match') is True, 'native_delete_backup_guard_mismatch')
    checked = backup_adapter._verify_local_backup(backup)
    require(checked['remote_path'] == path and pinned(checked) == expected, 'native_delete_backup_changed')
    result['native_backup_verified'] = True
    require(read_server(path, 'after_native_backup') == expected, 'native_delete_target_changed_after_backup')
    records, result['server_backup_before_delete'] = _server_backup_records(path, expected)
    require(bool(records), 'native_delete_exact_server_backup_missing_before_delete')
    _fresh_original_reference_guard('immediately_before_native_delete')
    result['before_delete_listing'] = _full_new_file_listing(path, expected)
    require(result['before_delete_listing']['target_present'] and
            result['before_delete_listing']['target_size_matches_expected'], 'native_delete_target_not_exact_at_delete')
    checked = backup_adapter._verify_local_backup(backup)
    require(pinned(checked) == expected and checked['remote_path'] == path, 'native_delete_backup_changed_at_delete')
    require(read_server(path, 'immediately_before_native_delete') == expected,
            'native_delete_target_changed_immediately_before_delete')
    result['delete_calls'] = 1
    checkpoint('native_delete_single_public_call')
    response_ids = set()
    try:
        response = _native_call(legacy.delete, path)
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
    # Both postconditions are read-only and are attempted even after an
    # ambiguous network response. There is deliberately no second delete.
    try:
        result['after_delete_listing'] = _full_new_file_listing(path, expected)
        result['target_absence_verified'] = result['after_delete_listing']['target_present'] is False
    except Exception as exc:
        result['absence_error_type'] = type(exc).__name__
    try:
        records, result['server_backup_after_delete'] = _server_backup_records(path, expected,
            response_ids if response_ids else None)
        result['exact_server_backup_metadata_present'] = bool(records)
        linked = [row for row in records if row['backup_id'] in response_ids]
        if len(response_ids) == 1 and len(linked) == 1:
            result['server_backup_identifier_corroborated'] = True
            result['corroborated_server_backup'] = {'original_path': path, **expected,
                'backup_identifier_sha256': hashlib.sha256(linked[0]['backup_id'].encode('utf-8')).hexdigest(),
                'observed_key': 'backup_id', 'nesting_predeclared': False}
    except Exception as exc:
        result['server_backup_reconcile_error_type'] = type(exc).__name__
    result['deletion_succeeded'] = result['delete_response_confirmed'] and result['target_absence_verified']
    result['backup_attribution_verified'] = result['server_backup_identifier_corroborated']
    success = all(result.get(key) is True for key in ('native_backup_verified', 'delete_response_confirmed',
        'target_absence_verified', 'server_backup_identifier_corroborated'))
    result['status'] = ('removed_verified' if success else
        'removed_effect_confirmed_backup_attribution_unverified' if result['deletion_succeeded'] else
        'failed_readonly_reconciled_no_retry')
    rollback_checkpoint('native_delete_result_recorded')
    return result



def prepare_bundle():
    archive = IN/'proposal_patch_prepared.zip'
    require(fingerprint(archive) == BUNDLE_PIN,'bundle_integrity_mismatch')
    records = (MANIFEST_EXPECTED['site_files'] + MANIFEST_EXPECTED['module_files'] +
               MANIFEST_EXPECTED['acceptance_inputs'] + MANIFEST_EXPECTED['evidence_files'])
    members = {'manifest.json'} | {row['local_name'] for row in records}
    require(len(members) == 17,'frozen_bundle_member_count_invalid')
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(len(entries) == len(members) and {i.filename for i in entries} == members,
                'bundle_members_invalid')
        require(sum(i.file_size for i in entries) <= 4*1024*1024,'bundle_expansion_limit')
        for item in entries:
            p = PurePosixPath(item.filename)
            require(not p.is_absolute() and '..' not in p.parts and p.as_posix() == item.filename
                    and not item.is_dir() and not stat.S_ISLNK(item.external_attr>>16),
                    'bundle_entry_not_regular_scoped_path')
            destination = prepared/item.filename
            destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_bytes(z.read(item))
    require(fingerprint(prepared/'manifest.json') == MANIFEST_PIN,'manifest_integrity_mismatch')
    manifest = json.loads((prepared/'manifest.json').read_text(encoding='utf-8'))
    require(manifest == MANIFEST_EXPECTED,'manifest_changed')
    require([x['remote_path'] for x in manifest['site_files']] == ORDER,'site_order_changed')
    for entry in records:
        expected = entry['after'] if 'remote_path' in entry else entry
        require(fingerprint(prepared/entry['local_name']) == pinned(expected),'prepared_file_integrity_mismatch')
    for row in manifest['site_files']:
        require(row['overwrite'] is (row['remote_path'] in EXISTING_PATHS),'overwrite_flag_invalid')
        if row['remote_path'] in EXISTING_PATHS:
            pinned(row['before'])
        else:
            require(row['before'] is None,'new_file_has_existing_baseline')
    REPORT['input_bundle'] = BUNDLE_PIN
    REPORT['frozen_manifest'] = MANIFEST_PIN
    return manifest


def require_runtime_evidence(value):
    require(isinstance(value,dict) and value.get('status') == 'passed','php_validation_not_passed')
    archive = value.get('archive',{})
    require(archive.get('verified') is True and pinned(archive) == PHP_ARCHIVE,
            'php_runtime_archive_not_verified')
    probe = value.get('probe',{})
    require(probe.get('php_version') == '8.3.37' and probe.get('php_version_id') == 80337
            and all(probe.get(k) is True for k in
                    ('cli','windows','x64','nts','pdo_statement','tokenizer','ini_ignored')),
            'php_runtime_probe_not_verified')


def lint_rows_exact(value,names):
    rows = value.get('lint')
    require(isinstance(rows,list) and len(rows) == len(names) and
            all(isinstance(row,dict) for row in rows) and {row.get('file') for row in rows} == set(names),
            'php_lint_inputs_not_exact')
    require(all(row.get('passed') is True and row.get('status') == 'completed' and
                row.get('returncode') == 0 and row.get('stderr_present') is False and
                row.get('parse_error_present') is False for row in rows),'php_lint_not_passed')


def validate_php_evidence(manifest):
    path = prepared/'evidence/proposal_php_preflight_report.json'
    require(fingerprint(path) == PHP_REPORT_PIN,'php_evidence_pin_changed')
    value = json.loads(path.read_text(encoding='utf-8'))
    require(value.get('schema') == 'viksale-proposal-php-preflight/v1' and
            value.get('stage_id') == 'AP-125' and value.get('job_id') == PHP_JOB and
            value.get('stream_id') == STREAM and value.get('status') == 'passed' and
            value.get('temporary_cleanup_verified') is True and value.get('endpoint_execution') is False and
            value.get('site_writes') is False and value.get('browser_used') is False,
            'php_evidence_identity_or_scope_invalid')
    require(value.get('context') == {'stream_id':STREAM,'repository':QUEUE,'branch':BRANCH,'site':SITE},
            'php_evidence_context_changed')
    required = {'after/admin2/index.php','after/admin2/proposal-frame.php'}
    rows = value.get('prepared_inputs')
    require(isinstance(rows,list) and len(rows) == 2 and {row.get('path') for row in rows} == required,
            'php_evidence_prepared_paths_invalid')
    for row in rows:
        require(row.get('verified') is True and fingerprint(prepared/row['path']) == pinned(row),
                'php_prepared_input_differs_from_linted')
    require_runtime_evidence(value.get('php_validation'))
    lint_rows_exact(value['php_validation'],required)
    REPORT['php_evidence'] = {'job_id':PHP_JOB,**PHP_REPORT_PIN,'lint_count':2,'reused_exact_bytes':True}


def frozen_evidence(release,key,name):
    record = release.get(key)
    require(isinstance(record,dict) and set(record) == {'job_id','report_pin'},'release_evidence_shape_invalid')
    require(isinstance(record['job_id'],str) and re.fullmatch(r'[a-f0-9]{32}',record['job_id']),
            'release_evidence_job_invalid')
    path = IN/name
    require(fingerprint(path) == pinned(record['report_pin']),'release_evidence_pin_mismatch')
    value = json.loads(path.read_text(encoding='utf-8'))
    require(isinstance(value,dict),'release_evidence_not_object')
    return value,record


def validate_release_evidence(release,manifest):
    require(isinstance(release,dict) and set(release) ==
            {'job_id','mock','mock_preflight','layout_lint','native_fixture','native_envelope','native_reconcile'},
            'frozen_release_keys_invalid')
    require(release['job_id'] == os.environ.get('CLOUD_AGENT_JOB_ID') and
            re.fullmatch(r'[a-f0-9]{32}',release['job_id']),'frozen_release_job_mismatch')
    mock,mock_pin = frozen_evidence(release,'mock','proposal_mock_preflight.json')
    preflight,preflight_pin = frozen_evidence(release,'mock_preflight','proposal_recovery_preflight.json')
    require(mock_pin['job_id'] == preflight_pin['job_id'],'mock_job_pin_disagreement')
    require(mock.get('schema') == 'viksale-proposal-checks/v1' and mock.get('stage_id') == 'AP-125'
            and mock.get('kind') == 'mock' and mock.get('ok') is True and
            mock.get('business_writes') is False and mock.get('site_requested') is False and
            mock.get('fixture_server_stopped') is True and mock.get('temporary_tab_closed') is True and
            mock.get('original_tab_restored') is True and mock.get('cleanup_error_count') == 0,
            'full_mock_evidence_not_passed')
    require(mock.get('inputs',{}).get('manifest_sha256') ==
            fingerprint(prepared/'acceptance_inputs/manifest.json')['sha256'],
            'mock_acceptance_inputs_not_exact')
    require(preflight.get('schema') == 'viksale-proposal-diagnostic-preflight/v1' and
            preflight.get('stage_id') == 'AP-125' and preflight.get('job_id') == preflight_pin['job_id'] and
            preflight.get('stream_id') == STREAM and preflight.get('status') == 'passed' and
            preflight.get('site_writes') is False and preflight.get('database_access') is False and
            preflight.get('live_acceptance') is False and
            all(preflight.get('cleanup',{}).get(key) is True for key in ('browser_closed','temporary_removed')),
            'mock_preflight_evidence_not_passed')
    require(pinned(preflight.get('mock_report')) == pinned(mock_pin['report_pin']),
            'mock_report_not_bound_to_preflight')
    module_pin = next(pinned(row) for row in manifest['module_files'] if row['local_name'] == 'modules/acceptance_r5.py')
    rows = preflight.get('input_pins')
    require(isinstance(rows,list) and any(isinstance(row,dict) and row.get('sha256') == module_pin['sha256']
            and row.get('size_bytes') == module_pin['size_bytes'] for row in rows),
            'mock_acceptance_module_not_exact')
    outputs = preflight.get('build',{}).get('outputs')
    require(isinstance(outputs,dict) and set(outputs) == set(ORDER)-{'admin2/_layout.php'},
            'mock_build_outputs_not_exact')
    for entry in manifest['site_files']:
        if entry['remote_path'] != 'admin2/_layout.php':
            require(pinned(outputs[entry['remote_path']]) == pinned(entry['after']),
                    'mock_payload_differs_from_deployment')
    expected_sources = {row['remote_path']:pinned(row['before']) for row in manifest['site_files'] if row['overwrite']}
    expected_sources.update({row['path']:pinned(row) for row in manifest['dependencies']})
    source_rows = preflight.get('server_sources')
    require(isinstance(source_rows,list) and len(source_rows) == len(expected_sources) and
            {row.get('path') for row in source_rows} == set(expected_sources),'mock_server_sources_incomplete')
    for row in source_rows:
        require(row.get('matches') is True and pinned(row) == expected_sources[row['path']],
                'mock_source_baseline_not_exact')
    lint,lint_pin = frozen_evidence(release,'layout_lint','proposal_layout_php_preflight_report.json')
    require(preflight.get('layout_candidate',{}).get('path') == 'admin2/_layout.php' and
            pinned(preflight.get('layout_candidate')) == fingerprint(prepared/'after/admin2/_layout.php'),
            'mock_layout_candidate_not_exact')
    require(preflight.get('layout_php_report',{}).get('path') == 'proposal_layout_php_preflight_report.json' and
            preflight['layout_php_report'].get('original_job_id') == LAYOUT_PHP_JOB and
            preflight['layout_php_report'].get('reused_exact_pins') is True and
            preflight['layout_php_report'].get('php_rerun') is False and
            pinned(preflight['layout_php_report']) == pinned(lint_pin['report_pin']) == LAYOUT_PHP_REPORT_PIN and
            lint_pin['job_id'] == LAYOUT_PHP_JOB,'layout_lint_reuse_not_bound_to_original_proof')
    require(lint.get('schema') == 'viksale-proposal-php-preflight/v1' and lint.get('stage_id') == 'AP-125'
            and lint.get('job_id') == lint_pin['job_id'] and lint.get('stream_id') == STREAM
            and lint.get('status') == 'passed' and lint.get('temporary_cleanup_verified') is True
            and lint.get('site_writes') is False and lint.get('endpoint_execution') is False,
            'layout_lint_evidence_not_passed')
    require(lint.get('context') == {'stream_id':STREAM,'repository':QUEUE,'branch':BRANCH,'site':SITE},
            'layout_lint_context_invalid')
    rows = lint.get('prepared_inputs')
    require(isinstance(rows,list) and len(rows) == 1 and rows[0].get('path') == 'after/admin2/_layout.php'
            and rows[0].get('verified') is True and pinned(rows[0]) == fingerprint(prepared/'after/admin2/_layout.php'),
            'layout_lint_prepared_input_not_exact')
    require_runtime_evidence(lint.get('php_validation'))
    lint_rows_exact(lint['php_validation'],{'after/admin2/_layout.php'})
    REPORT['release_evidence'] = {'mock':mock_pin,'mock_preflight':preflight_pin,'layout_lint':lint_pin,
                                  'acceptance_module':module_pin,'all_pins_exact':True}


def preflight_sources(manifest,label):
    rows = []
    for entry in manifest['site_files']:
        if not entry['overwrite']:
            continue
        actual = read_server(entry['remote_path'],label)
        require(actual == pinned(entry['before']),'server_baseline_changed')
        rows.append({'path':entry['remote_path'],**actual})
    REPORT[label] = rows
    old_layout = (private/(label+'__admin2___layout.php')).read_bytes()
    newline = b'\r\n' if b'\r\n' in old_layout else b'\n'
    require(old_layout.count(CORE_LINE) == 1 and b'vs-dash-proposal.js' not in old_layout and
            old_layout.replace(CORE_LINE,CORE_LINE+newline+PROPOSAL_LINE,1) ==
            (prepared/'after/admin2/_layout.php').read_bytes(),'layout_not_exact_one_line_integration')


def check_dependencies(manifest,label):
    REPORT[label] = []
    for entry in manifest['dependencies']:
        actual = read_server(entry['path'],label)
        require(actual == pinned(entry),'shared_dependency_changed')
        REPORT[label].append({'path':entry['path'],**actual})


def apply_existing(entry):
    path = entry['remote_path']
    require(path in EXISTING_PATHS and entry['overwrite'] is True,'existing_write_scope_invalid')
    before = read_server(path,'just_before')
    require(before == pinned(entry['before']),'source_changed_before_write')
    prior = backup_adapter.normalize_backup_inventory(api.site_file_backups(limit=100))
    backup_adapter.register_backup_attempt(path,before)
    attempt = {'path':path,'kind':'existing','before':before,'expected_after':pinned(entry['after']),
               'write_attempted':False,'verified':False}
    REPORT['attempts'].append(attempt)
    raw = None
    try:
        attempt['write_attempted'] = True
        REPORT['site_writes'] = True
        checkpoint('protected_existing_write')
        raw = api.write_file(path,str(prepared/entry['local_name']),overwrite=True)
        receipt = backup_adapter.resolve_write_backup(raw,prior,[],path)
        attempt['backup'] = backup_adapter.backup_record_safe(receipt)
        checkpoint('existing_backup_verified')
        require(pinned(attempt['backup']) == before,'source_changed_at_sdk_backup')
        attempt['readback'] = read_server(path,'after')
        require(attempt['readback'] == attempt['expected_after'],'existing_readback_mismatch')
        attempt['verified'] = True
        checkpoint('existing_readback_verified')
    except Exception:
        if 'backup' not in attempt:
            try:
                later = backup_adapter.normalize_backup_inventory(api.site_file_backups(limit=100))
                receipt = backup_adapter.resolve_write_backup(raw,prior,later,path)
                attempt['backup'] = backup_adapter.backup_record_safe(receipt)
            except Exception as exc:
                attempt['backup_lookup_error_type'] = type(exc).__name__
        checkpoint('existing_write_failed')
        raise


def apply_new(entry):
    path = entry['remote_path']
    require(path in NEW_PATHS and entry['overwrite'] is False and entry['before'] is None,
            'new_write_scope_invalid')
    require(exists_exact(path) is False,'new_path_appeared_before_create')
    attempt = {'path':path,'kind':'new','before_absent':True,'expected_after':pinned(entry['after']),
               'write_attempted':False,'create_returned':False,'verified':False}
    REPORT['attempts'].append(attempt)
    attempt['write_attempted'] = True
    REPORT['site_writes'] = True
    checkpoint('create_new_file')
    api.write_file(path,str(prepared/entry['local_name']),overwrite=False)
    attempt['create_returned'] = True
    attempt['readback'] = read_server(path,'after')
    require(attempt['readback'] == attempt['expected_after'],'new_file_readback_mismatch')
    attempt['verified'] = True
    checkpoint('new_file_readback_verified')


def rollback():
    rollback_checkpoint('rollback_existing_first')
    existing_ok = True
    for attempt in reversed([x for x in REPORT['attempts'] if x['kind'] == 'existing']):
        outcome = {'path':attempt['path'],'kind':'existing'}
        try:
            current = read_server(attempt['path'],'rollback_current')
            if current == attempt['before']:
                outcome['status'] = 'already_original'
            elif current != attempt['expected_after']:
                outcome['status'] = 'blocked_unexpected_current_content'
            elif 'backup' not in attempt:
                outcome['status'] = 'blocked_verified_backup_missing'
            else:
                backup = attempt['backup']
                checked = backup_adapter._verify_local_backup(backup)
                require(checked['remote_path'] == attempt['path'] and pinned(checked) == pinned(backup),
                        'rollback_backup_changed')
                api.restore_site_file_backup(backup['backup_path'])
                outcome['readback'] = read_server(attempt['path'],'restored')
                outcome['status'] = 'restored' if outcome['readback'] == pinned(backup) else 'failed_readback'
                outcome['matches_prewrite_guard'] = outcome['readback'] == attempt['before']
        except Exception as exc:
            outcome.update({'status':'failed','error_type':type(exc).__name__})
        existing_ok = existing_ok and (outcome['status'] == 'already_original' or
                      (outcome['status'] == 'restored' and outcome.get('matches_prewrite_guard') is True))
        REPORT['rollback'].append(outcome)
        rollback_checkpoint()
    # Restoring an SDK-captured concurrent version preserves those bytes, but it
    # does not prove that references to the new endpoint/plugin have disappeared.
    # Check all four originals, including files we never reached during install.
    REPORT['rollback_reference_checks'] = []
    for entry in MANIFEST_EXPECTED['site_files']:
        if not entry['overwrite']:
            continue
        row = {'path':entry['remote_path'],'original_pin_matches':False,'new_references_absent':False}
        try:
            actual = read_server(entry['remote_path'],'rollback_reference_guard')
            row['actual'] = actual
            row['original_pin_matches'] = actual == pinned(entry['before'])
            source = private/('rollback_reference_guard__'+entry['remote_path'].replace('/','__'))
            content = source.read_bytes()
            row['new_references_absent'] = b'proposal-frame.php' not in content and b'vs-dash-proposal.js' not in content
        except Exception as exc:
            row['error_type'] = type(exc).__name__
        existing_ok = existing_ok and row['original_pin_matches'] and row['new_references_absent']
        REPORT['rollback_reference_checks'].append(row)
        rollback_checkpoint()
    rollback_checkpoint('rollback_new_files_after_existing')
    for attempt in reversed([x for x in REPORT['attempts'] if x['kind'] == 'new']):
        outcome = {'path':attempt['path'],'kind':'new'}
        try:
            if not existing_ok:
                outcome['status'] = 'blocked_existing_restore_incomplete'
            else:
                outcome['pre_removal_listing'] = _full_new_file_listing(attempt['path'],attempt['expected_after'])
                if outcome['pre_removal_listing']['target_present'] is False:
                    outcome['status'] = 'already_absent'
                elif not attempt['create_returned']:
                    outcome['status'] = 'blocked_ambiguous_create_outcome'
                else:
                    current = read_server(attempt['path'],'rollback_new_current')
                    require(current == attempt['expected_after'],'rollback_new_content_changed')
                    outcome.update(remove_new_file(attempt))
        except Exception as exc:
            outcome.update({'status':'failed','error_type':type(exc).__name__})
            if isinstance(exc,DeploymentError):outcome['error_code'] = str(exc)
        REPORT['rollback'].append(outcome)
        rollback_checkpoint()
    REPORT['rollback_complete'] = all(x['status'] in ('already_original','already_absent','removed_verified') or
                                     x['status'] == 'restored' and x.get('matches_prewrite_guard') is True
                                     for x in REPORT['rollback'])


def ensure_no_driver():
    import ctypes
    from ctypes import wintypes
    if os.name != "nt":
        raise RuntimeError("windows_runtime_required")
    class _ProcessEntry(ctypes.Structure):
        _fields_ = [("dwSize",wintypes.DWORD),("cntUsage",wintypes.DWORD),("th32ProcessID",wintypes.DWORD),
                    ("th32DefaultHeapID",ctypes.c_size_t),("th32ModuleID",wintypes.DWORD),("cntThreads",wintypes.DWORD),
                    ("th32ParentProcessID",wintypes.DWORD),("pcPriClassBase",wintypes.LONG),("dwFlags",wintypes.DWORD),
                    ("szExeFile",wintypes.WCHAR*260)]
    _kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    _kernel.CreateToolhelp32Snapshot.argtypes=[wintypes.DWORD,wintypes.DWORD]
    _kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    _kernel.Process32FirstW.argtypes=[wintypes.HANDLE,ctypes.POINTER(_ProcessEntry)]
    _kernel.Process32FirstW.restype=wintypes.BOOL
    _kernel.Process32NextW.argtypes=[wintypes.HANDLE,ctypes.POINTER(_ProcessEntry)]
    _kernel.Process32NextW.restype=wintypes.BOOL
    _kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    _kernel.CloseHandle.restype=wintypes.BOOL
    _snapshot=_kernel.CreateToolhelp32Snapshot(2,0)
    if _snapshot == ctypes.c_void_p(-1).value:
        raise RuntimeError("process_inventory_unavailable")
    _driver_count=0
    try:
        _entry=_ProcessEntry();_entry.dwSize=ctypes.sizeof(_entry)
        if not _kernel.Process32FirstW(_snapshot,ctypes.byref(_entry)):
            raise RuntimeError("process_inventory_unavailable")
        while True:
            if _entry.szExeFile.lower()=="chromedriver.exe":
                _driver_count+=1
            ctypes.set_last_error(0)
            if not _kernel.Process32NextW(_snapshot,ctypes.byref(_entry)):
                if ctypes.get_last_error()!=18:
                    raise RuntimeError("process_inventory_incomplete")
                break
    finally:
        _kernel.CloseHandle(_snapshot)
    if _driver_count:
        raise RuntimeError("existing_chromedriver_do_not_start_parallel")


def start_browser():
    global driver, By
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    ensure_no_driver()
    browser_root = Path(sys.executable).resolve().parent.parent/'browser'
    chrome = browser_root/'chrome'/'chrome.exe'; chromedriver = browser_root/'chromedriver.exe'
    profile = os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR')
    require(chrome.is_file() and chromedriver.is_file() and bool(profile),'bundled_browser_unavailable')
    options = Options();options.binary_location = str(chrome)
    options.add_argument('--user-data-dir='+profile);options.add_argument('--restore-last-session')
    options.add_argument('--no-first-run');options.add_argument('--no-default-browser-check')
    options.add_argument('--window-size=1440,1100')
    options.set_capability('goog:loggingPrefs',{'browser':'ALL'})
    driver = webdriver.Chrome(service=Service(str(chromedriver),log_output=os.devnull),options=options)
    driver.set_page_load_timeout(60);driver.set_script_timeout(30)
    # Existing profile is retained; unrelated restored pages are blanked so their
    # background actions are not part of owner/static-mock acceptance.
    for handle in driver.window_handles:
        driver.switch_to.window(handle);driver.get('about:blank')
    wait_owner()
    driver.get(SITE+'/admin2/?s=audit')
    require(context() == {'role':'owner','viewas':False},'protected_audit_owner_not_confirmed')
    require(driver.execute_script("return location.search==='?s=audit';") is True,
            'protected_audit_route_not_confirmed')
    REPORT['owner_protected_audit_confirmed'] = True


def save_final_sources(manifest):
    REPORT['final_readback'] = []
    for entry in manifest['site_files']:
        actual = read_server(entry['remote_path'],'final')
        require(actual == pinned(entry['after']),'post_acceptance_source_changed')
        REPORT['final_readback'].append({'path':entry['remote_path'],**actual})
    check_dependencies(manifest,'final_dependencies')
    REPORT['published_sources'] = []
    for entry in manifest['site_files']:
        remote = entry['remote_path']
        source = private/('final__'+remote.replace('/','__'))
        expected = pinned(entry['after'])
        require(fingerprint(source) == expected,'final_source_pin_changed')
        destination = OUT/'published_sources'/remote
        destination.parent.mkdir(parents=True,exist_ok=True)
        require(not destination.exists(),'source_export_already_exists')
        destination.write_bytes(source.read_bytes())
        require(fingerprint(destination) == expected,'source_export_pin_mismatch')
        REPORT['published_sources'].append({'remote_path':remote,
            'artifact_path':destination.relative_to(OUT).as_posix(),**expected})
    require(len(REPORT['published_sources']) == 6,'source_export_count_invalid')


def run_proposal_deployment(frozen_release):
    global OUT,IN,private,prepared,REPORT,driver,api,legacy,backup_adapter,acceptance,temporary
    import sbx
    require(REPORT is None,'deployment_module_already_used')
    IN = Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve()
    OUT = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve();OUT.mkdir(parents=True,exist_ok=True)
    REPORT = {'schema':'viksale-proposal-deployment/v1','stage_id':'AP-125','job_id':os.environ.get('CLOUD_AGENT_JOB_ID'),
              'stream_id':STREAM,'started_at':stamp(),'status':'started','stage':'context',
              'site_writes':False,'business_writes_requested':False,'direct_database_mutations_requested':False,
              'attempts':[],'rollback':[],'source_repository':'Garik1974/COPY-VikSale','source_ref':SOURCE_REF}
    try:
        expected = {'CLOUD_AGENT_STREAM_ID':STREAM,'CLOUD_AGENT_REPOSITORY':QUEUE,
                    'CLOUD_AGENT_BRANCH':BRANCH,'CLOUD_AGENT_SITE_URL':SITE}
        REPORT['configuration_matches'] = {k:os.environ.get(k,'').rstrip('/') == v for k,v in expected.items()}
        require(all(REPORT['configuration_matches'].values()),'deployment_context_mismatch')
        require(sys.platform == 'win32','windows_runtime_required')
        temporary = tempfile.TemporaryDirectory(prefix='ap125-deployment-',dir=str(IN))
        prepared = Path(temporary.name)/'prepared';private = Path(temporary.name)/'private'
        prepared.mkdir();private.mkdir()
        manifest = prepare_bundle()
        checkpoint('verify_prewrite_evidence')
        validate_php_evidence(manifest)
        validate_release_evidence(frozen_release,manifest)
        # Never create even the first new file without a verified rollback path.
        require_removal_contract(frozen_release)
        backup_adapter = module_from(prepared/'modules/backup_adapter.py','ap125_backup_adapter')
        backup_adapter._BACKUP_ALLOWED = frozenset(ORDER)
        backup_adapter.configure_backup_adapters()
        acceptance = module_from(prepared/'modules/acceptance_r5.py','ap125_acceptance_r5')
        api = sbx.files_v2;legacy = sbx.files
        caps = api.capabilities();features = caps.get('features',{}) if isinstance(caps,dict) else {}
        require(features.get('sha256') is True and features.get('backup_list_restore') is True,
                'required_sdk_capabilities_missing')
        _verify_native_runtime_contract()
        preflight_sources(manifest,'preflight')
        ensure_new_paths_absent('new_paths_preflight')
        check_dependencies(manifest,'dependencies')
        checkpoint('browser_owner_preflight')
        start_browser()
        preflight_sources(manifest,'before_write')
        ensure_new_paths_absent('new_paths_before_write')
        check_dependencies(manifest,'dependencies_before_write')
        checkpoint('installing')
        for entry in manifest['site_files']:
            apply_existing(entry) if entry['overwrite'] else apply_new(entry)
        checkpoint('live_browser_acceptance')
        menu_pin = read_server('lib/dash/menu59.json','acceptance_menu')
        expected_menu = next(pinned(e['after']) for e in manifest['site_files'] if e['remote_path']=='lib/dash/menu59.json')
        require(menu_pin == expected_menu,'fresh_acceptance_menu_changed')
        fresh_menu = private/'acceptance_menu__lib__dash__menu59.json'
        try:
            result = acceptance.run_proposal_acceptance(driver,OUT,fresh_menu,prepared/'acceptance_inputs')
        finally:
            saved = OUT/'proposal_acceptance.json'
            if saved.is_file():
                REPORT['acceptance'] = json.loads(saved.read_text(encoding='utf-8'));checkpoint()
        require(isinstance(result,dict) and result.get('ok') is True and result.get('business_writes') is False,
                'proposal_live_acceptance_not_passed')
        REPORT['acceptance'] = result
        require(result.get('cleanup_error_count') == 0 and result.get('temporary_tab_closed') is True
                and result.get('original_tab_restored') is True,'acceptance_cleanup_not_verified')
        checkpoint('save_verified_sources')
        save_final_sources(manifest)
        REPORT['status'] = 'deployed_and_verified';checkpoint('completed')
    except Exception as exc:
        REPORT.update(status='failed',failure_stage=REPORT['stage'],error_type=type(exc).__name__)
        if isinstance(exc,DeploymentError):REPORT['error_code'] = str(exc)
        if api is not None and REPORT['attempts']:
            rollback()
            REPORT['status'] = 'failed_rolled_back' if REPORT.get('rollback_complete') else 'failed_rollback_incomplete'
        checkpoint()
    finally:
        cleanup = {'tabs_blank':True,'browser_closed':driver is None,'temporary_removed':temporary is None}
        if driver is not None:
            try:
                for handle in driver.window_handles:
                    driver.switch_to.window(handle);driver.get('about:blank')
            except Exception as exc:
                cleanup['tabs_blank'] = False;cleanup['tabs_error_type'] = type(exc).__name__
            try:driver.quit();cleanup['browser_closed'] = True
            except Exception as exc:cleanup['browser_error_type'] = type(exc).__name__
        if temporary is not None:
            try:
                location = Path(temporary.name);temporary.cleanup();cleanup['temporary_removed'] = not location.exists()
            except Exception as exc:cleanup['temporary_error_type'] = type(exc).__name__
        REPORT['cleanup'] = cleanup;REPORT['finished_at'] = stamp()
        if REPORT['status'] == 'deployed_and_verified' and not all(cleanup.get(k) is True for k in
                ('tabs_blank','browser_closed','temporary_removed')):
            REPORT['status'] = 'deployed_verified_cleanup_failed'
        checkpoint()
    return REPORT


if __name__ == '__main__':
    raise SystemExit('Import and call run_proposal_deployment with the exact frozen release evidence.')
