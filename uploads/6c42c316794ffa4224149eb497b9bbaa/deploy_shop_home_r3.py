"""AP-043 protected deployment; exact validated sources and owner UI acceptance."""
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
from pathlib import Path
import sbx
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By

EXPECTED_BUNDLE_SHA256 = '026a8ddae7216e7f12145f2df429b3bdbb9cfd7cc16561d30878f7c35272fceb'
EXPECTED_BUNDLE_SIZE_BYTES = 110017
EXPECTED_PHP_REPORT_SHA256 = 'bd5574be0d107c42a4b824c52475533d687f1b5cb1391efd14bec7ffd47f32e3'
EXPECTED_PHP_REPORT_SIZE_BYTES = 17389
EXPECTED_PHP_JOB_ID = 'f00deae0465d5750b18649ff74d019cd'
EXPECTED_OLD_LIBRARY = {'size_bytes':112821,'sha256':'302326715327d7d66604c0dc07e59c016be09dbc44ecd121ab71c5cc2a49bd9a'}
EXPECTED_NEW_LIBRARY = {'size_bytes':114586,'sha256':'050d59bea41507ebf44056fa7cda0baa9684c0bf5c056836b09e88032d53293f'}
EXPECTED_SHOP_API = {'size_bytes':8418,'sha256':'341291d490acdd2ba44ed02ee90aa63e846169be97b975f2f847538bb10d52af'}
EXPECTED_TESTED_LAYOUT = {'size_bytes':15872,'sha256':'159d2f888e872314a6e0968f3cd9d2a24807687647d06f6d81f2c9585c9a296e'}
EXPECTED_SHOP_HARNESS = {'size_bytes':20124,'sha256':'21d087449600f51e7deda020247a9cc2e6f1d9d45c3394dc15b235af01edf51e'}
EXPECTED_MAINTAINED_SOURCE = {'size_bytes':219918,'sha256':'52656f0ea9b986d165314f99d90d9945d7b6f386dcf38b9b817262e5a555231c'}
EXPECTED_ACCEPTANCE_R3 = {"size_bytes":27050,"sha256":"a7ba1ab3a4521e6ad579fe36b708a5d13407890874a9a97be3c041b9a48c72dc"}
SITE = 'https://cc131013.tw1.ru'
ORDER = ['lib/dash/VsDashShop.php','api/v7/admin-dash-shop.php','admin2/assets/vs-dash-shop.min.js','admin2/_layout.php']
LOCAL = ['VsDashShop.php','admin-dash-shop.php','vs-dash-shop.min.js','_layout.php']
MEMBERS = set(LOCAL + ['shop_home_acceptance.py','backup_adapter.py','php_preflight_report.json','manifest.json'])
OUT = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
OUT.mkdir(parents=True, exist_ok=True)
REPORT = {'schema':'viksale-shop-home-deployment/v1','stage_id':'AP-043',
          'job_id':os.environ.get('CLOUD_AGENT_JOB_ID'),'stream_id':'stream_224b355297',
          'started_at':datetime.now(timezone.utc).isoformat(),'status':'started','stage':'input_validation',
          'attempts':[],'rollback':[],'business_writes_requested':False,'direct_database_mutations_requested':False,
          'api_read_note':'Normal API service rate records may be updated by existing middleware.'}
driver = None
api = None
backup_adapter = None
temporary = None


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


def checkpoint(stage=None):
    if stage:
        REPORT['stage'] = stage
    REPORT['updated_at'] = stamp()
    (OUT / 'shop_home_deployment.json').write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding='utf-8')


def rollback_checkpoint(stage=None):
    try:
        checkpoint(stage)
    except Exception as exc:
        REPORT.setdefault('rollback_reporting_errors', []).append(type(exc).__name__)


def module_from(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_server(remote_path, suffix):
    destination = private / (suffix + '__' + remote_path.replace('/', '__'))
    api.read_to_file(remote_path, str(destination))
    return fingerprint(destination)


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


def apply_one(entry):
    path = entry['remote_path']
    before = read_server(path, 'just_before')
    require(before == pinned(entry['before']), 'source_changed_before_write')
    prior = backup_adapter.normalize_backup_inventory(api.site_file_backups(limit=100))
    backup_adapter.register_backup_attempt(path, before)
    attempt = {'path': path, 'before': before, 'expected_after': pinned(entry['after']),
               'write_attempted': False, 'verified': False}
    REPORT['attempts'].append(attempt)
    raw = None
    try:
        attempt['write_attempted'] = True
        checkpoint('protected_write')
        raw = api.write_file(path, str(prepared / entry['local_name']), overwrite=True)
        receipt = backup_adapter.resolve_write_backup(raw, prior, [], path)
        attempt['backup'] = backup_adapter.backup_record_safe(receipt)
        checkpoint('backup_verified')
        require(attempt['backup']['sha256'] == before['sha256']
                and attempt['backup']['size_bytes'] == before['size_bytes'], 'source_changed_at_sdk_backup')
        attempt['readback'] = read_server(path, 'after')
        require(attempt['readback'] == attempt['expected_after'], 'deployed_readback_mismatch')
        attempt['verified'] = True
        checkpoint('readback_verified')
    except Exception:
        if 'backup' not in attempt:
            try:
                later = backup_adapter.normalize_backup_inventory(api.site_file_backups(limit=100))
                receipt = backup_adapter.resolve_write_backup(raw, prior, later, path)
                attempt['backup'] = backup_adapter.backup_record_safe(receipt)
            except Exception as lookup_error:
                attempt['backup_lookup_error_type'] = type(lookup_error).__name__
        checkpoint('write_failed')
        raise


def rollback():
    rollback_checkpoint('rollback')
    for attempt in reversed(REPORT['attempts']):
        outcome = {'path': attempt['path']}
        try:
            current = read_server(attempt['path'], 'rollback_current')
            if current == attempt['before']:
                outcome['status'] = 'already_original'
            elif current != attempt['expected_after']:
                outcome['status'] = 'blocked_unexpected_current_content'
            elif 'backup' not in attempt:
                outcome['status'] = 'blocked_verified_backup_missing'
            else:
                backup = attempt['backup']
                checked = backup_adapter._verify_local_backup(backup)
                require(checked['remote_path'] == attempt['path'], 'rollback_path_mismatch')
                require(checked['sha256'] == backup['sha256']
                        and checked['size_bytes'] == backup['size_bytes'], 'rollback_backup_changed')
                api.restore_site_file_backup(backup['backup_path'])
                outcome['readback'] = read_server(attempt['path'], 'restored')
                expected = {'size_bytes': backup['size_bytes'], 'sha256': backup['sha256']}
                outcome['status'] = 'restored' if outcome['readback'] == expected else 'failed_readback'
                outcome['matches_prewrite_guard'] = outcome['readback'] == attempt['before']
        except Exception as exc:
            outcome.update({'status': 'failed', 'error_type': type(exc).__name__})
        REPORT['rollback'].append(outcome)
        rollback_checkpoint()
    REPORT['rollback_complete'] = all(r['status'] in ('already_original', 'restored') for r in REPORT['rollback'])


def validate_php_evidence(path, manifest):
    require(fingerprint(path) == {'size_bytes':EXPECTED_PHP_REPORT_SIZE_BYTES,'sha256':EXPECTED_PHP_REPORT_SHA256},
            'php_evidence_hash_mismatch')
    result = json.loads(path.read_text(encoding='utf-8'))
    require(result.get('schema') == 'viksale-shop-adapter-preflight/v1'
            and result.get('job_id') == EXPECTED_PHP_JOB_ID
            and result.get('stream_id') == 'stream_224b355297'
            and result.get('status') == 'passed', 'php_evidence_identity_or_status_mismatch')
    require(result.get('context') == {'stream_id':'stream_224b355297','repository':'Garik1974/chatgpt-cloud-agent',
                                    'branch':'main','site':SITE}, 'php_evidence_context_mismatch')
    require(result.get('temporary_cleanup_verified') is True, 'php_preflight_cleanup_not_verified')

    expected_sources = {entry['remote_path']: pinned(entry['before']) for entry in manifest['site_files']}
    dependencies = manifest.get('dependencies')
    require(isinstance(dependencies, list) and len(dependencies) == 3
            and {entry.get('path') for entry in dependencies}
                == {'lib/dash/VsDash.php','api/v7/_shop_lib.php','admin2/assets/vs-dash.min.js'},
            'php_evidence_dependency_paths_invalid')
    expected_sources.update({entry['path']: pinned(entry) for entry in dependencies})
    source_rows = result.get('source_reads')
    require(isinstance(source_rows, list) and len(source_rows) == 7
            and all(isinstance(row, dict) for row in source_rows), 'php_source_reads_shape_invalid')
    sources = {row.get('path'): row for row in source_rows}
    require(len(sources) == 7 and set(sources) == set(expected_sources), 'php_source_read_paths_invalid')
    for remote, expected in expected_sources.items():
        require(sources[remote].get('matches_pin') is True and pinned(sources[remote]) == expected,
                'php_source_pin_not_verified')

    prepared_expected = {
        'after/lib/dash/VsDashShop.php': EXPECTED_NEW_LIBRARY,
        'before/lib/dash/VsDashShop.php': next(pinned(entry['before']) for entry in manifest['site_files']
                                             if entry['remote_path'] == 'lib/dash/VsDashShop.php'),
        'after/api/v7/admin-dash-shop.php': EXPECTED_SHOP_API,
        'after/admin2/_layout.php': EXPECTED_TESTED_LAYOUT,
        'verify_reads.php': EXPECTED_SHOP_HARNESS,
    }
    tested_rows = result.get('prepared_inputs')
    require(isinstance(tested_rows, list) and len(tested_rows) == len(prepared_expected)
            and all(isinstance(row, dict) for row in tested_rows), 'prepared_inputs_shape_invalid')
    tested = {row.get('path'): row for row in tested_rows}
    require(len(tested) == len(prepared_expected) and set(tested) == set(prepared_expected),
            'prepared_input_paths_invalid')
    for name, expected in prepared_expected.items():
        require(tested[name].get('verified') is True and pinned(tested[name]) == expected,
                'prepared_input_not_tested')
    for entry in manifest['site_files']:
        if entry['remote_path'] in ('lib/dash/VsDashShop.php','api/v7/admin-dash-shop.php','admin2/_layout.php'):
            require(pinned(entry['after']) == prepared_expected['after/' + entry['remote_path']],
                    'deployment_source_differs_from_tested_input')

    selects = result.get('select_preflight', {})
    require(selects.get('status') == 'completed_read_only'
            and selects.get('prepared_library_sha256') == EXPECTED_NEW_LIBRARY['sha256']
            and selects.get('schema_requirements_match') is True
            and selects.get('mapping_integrity_confirmed') is True
            and selects.get('base_select_success') is True
            and selects.get('query_errors') == {}, 'shop_adapter_select_preflight_not_passed')
    queries = selects.get('queries')
    require(isinstance(queries, dict)
            and set(queries) == {'users_count','company_user_mapping','home_sellers_base'}
            and all(isinstance(row, dict) and row.get('ok') is True for row in queries.values()),
            'shop_adapter_select_queries_incomplete')

    php = result.get('php_validation', {})
    require(php.get('status') == 'passed'
            and php.get('archive', {}).get('verified') is True
            and php.get('archive', {}).get('sha256') == '38808a798485e1c0938dfcce7e942131415fc6c7834f83a5a85a4c4edb5539d6',
            'php_runtime_archive_unverified')
    probe = php.get('probe', {})
    require(probe.get('php_version') == '8.3.37' and probe.get('php_version_id') == 80337
            and all(probe.get(name) is True for name in
                    ('cli','windows','x64','nts','pdo_statement','tokenizer','ini_ignored')),
            'php_runtime_probe_unverified')
    lint_rows = php.get('lint')
    lint_names = {'after/lib/dash/VsDashShop.php','after/api/v7/admin-dash-shop.php',
                  'after/admin2/_layout.php','verify_reads.php'}
    require(isinstance(lint_rows, list) and len(lint_rows) == 4
            and all(isinstance(row, dict) for row in lint_rows), 'required_php_lint_shape_invalid')
    lint = {row.get('file'): row for row in lint_rows}
    require(len(lint) == 4 and set(lint) == lint_names, 'required_php_lint_paths_invalid')
    for row in lint.values():
        require(row.get('passed') is True and row.get('status') == 'completed'
                and row.get('returncode') == 0 and row.get('stderr_present') is False
                and row.get('parse_error_present') is False, 'required_php_lint_not_passed')
    oracles = php.get('oracles')
    require(isinstance(oracles, list) and len(oracles) == 1 and isinstance(oracles[0], dict),
            'shop_php_oracle_shape_invalid')
    oracle = oracles[0]
    require(oracle.get('name') == 'shop_reads' and oracle.get('passed') is True
            and oracle.get('check_count') == 61 and oracle.get('unique_check_count') == 60,
            'shop_php_oracle_not_passed')
    process = oracle.get('process', {})
    require(process.get('status') == 'completed' and process.get('returncode') == 0
            and process.get('expected_fixture_logs_verified') is True
            and process.get('expected_fixture_log_count') == 19
            and process.get('observed_stderr_line_count') == 19
            and process.get('stderr_bytes') == 704 and process.get('stderr_present') is True
            and process.get('parse_error_present') is False,
            'shop_php_oracle_stderr_not_exact')
    REPORT['php_preflight'] = {'job_id':EXPECTED_PHP_JOB_ID,'report_sha256':EXPECTED_PHP_REPORT_SHA256,
                               'source_reads_verified':7,'shop_source_and_oracle_passed':True,
                               'layout_after_linted':True,'php_version':'8.3.37','lint_count':4,
                               'shop_check_count':61,'shop_unique_check_count':60,
                               'read_only_selects_passed':True,'prepared_library_sha256':EXPECTED_NEW_LIBRARY['sha256']}


try:
    required_environment = {'CLOUD_AGENT_STREAM_ID':'stream_224b355297',
                            'CLOUD_AGENT_REPOSITORY':'Garik1974/chatgpt-cloud-agent',
                            'CLOUD_AGENT_BRANCH':'main','CLOUD_AGENT_SITE_URL':SITE}
    REPORT['configuration_matches'] = {name:os.environ.get(name, '').rstrip('/') == value
                                       for name,value in required_environment.items()}
    require(all(REPORT['configuration_matches'].values()), 'deployment_context_mismatch')
    require(sys.platform == 'win32', 'windows_runtime_required')
    require(re.fullmatch(r'[a-f0-9]{64}', EXPECTED_BUNDLE_SHA256)
            and re.fullmatch(r'[a-f0-9]{64}', EXPECTED_PHP_REPORT_SHA256), 'deployment_pins_not_frozen')
    archive = Path(os.environ['CLOUD_AGENT_INPUT_DIR']) / 'shop_home_patch.zip'
    REPORT['input_bundle'] = fingerprint(archive)
    require(REPORT['input_bundle'] == {'size_bytes':EXPECTED_BUNDLE_SIZE_BYTES,'sha256':EXPECTED_BUNDLE_SHA256},
            'bundle_integrity_mismatch')
    temporary = tempfile.TemporaryDirectory(prefix='viksale-shop-home-')
    prepared = Path(temporary.name) / 'prepared'; private = Path(temporary.name) / 'private'
    prepared.mkdir(); private.mkdir()
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(len(entries) == len(MEMBERS) and {i.filename for i in entries} == MEMBERS, 'bundle_members_invalid')
        require(sum(i.file_size for i in entries) <= 8*1024*1024, 'bundle_expansion_limit')
        for entry in entries:
            require(not entry.is_dir() and not stat.S_ISLNK(entry.external_attr >> 16), 'bundle_non_regular_entry')
            (prepared / entry.filename).write_bytes(z.read(entry))
    manifest = json.loads((prepared / 'manifest.json').read_text(encoding='utf-8'))
    require(manifest.get('schema') == 'viksale-shop-home-deployment-bundle/v1', 'bundle_schema_invalid')
    site_files = manifest.get('site_files'); modules = manifest.get('module_files')
    require(isinstance(site_files,list) and [e.get('remote_path') for e in site_files] == ORDER
            and [e.get('local_name') for e in site_files] == LOCAL, 'site_paths_invalid')
    require(isinstance(modules,list) and len(modules) == 2
            and {e.get('local_name') for e in modules} == {'shop_home_acceptance.py','backup_adapter.py'}, 'module_paths_invalid')
    for entry in site_files:
        require(fingerprint(prepared/entry['local_name']) == pinned(entry['after']), 'prepared_source_hash_mismatch')
        pinned(entry['before'])
    for entry in modules:
        require(fingerprint(prepared/entry['local_name']) == pinned(entry), 'module_hash_mismatch')
    input_dir = Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
    new_library = input_dir/'new_shop_library.php'
    maintained_source = input_dir/'maintained-vs-dash-shop.js'
    require(fingerprint(new_library) == EXPECTED_NEW_LIBRARY, 'new_library_input_integrity_mismatch')
    require(fingerprint(maintained_source) == EXPECTED_MAINTAINED_SOURCE, 'maintained_input_integrity_mismatch')
    library_entry = next(entry for entry in site_files if entry['remote_path'] == 'lib/dash/VsDashShop.php')
    require(pinned(library_entry['after']) == EXPECTED_OLD_LIBRARY, 'base_library_version_unexpected')
    (prepared/'VsDashShop.php').write_bytes(new_library.read_bytes())
    require(fingerprint(prepared/'VsDashShop.php') == EXPECTED_NEW_LIBRARY, 'new_library_prepared_integrity_mismatch')
    library_entry['after'] = dict(EXPECTED_NEW_LIBRARY)
    REPORT['prepared_overlay'] = {'base_bundle_integrity_verified':True,'changed_site_file_count':1,
                                  'path':'lib/dash/VsDashShop.php','before':EXPECTED_OLD_LIBRARY,
                                  'after':EXPECTED_NEW_LIBRARY,'maintained_input':EXPECTED_MAINTAINED_SOURCE}
    replacement_acceptance = input_dir/'shop_home_acceptance_r3.py'
    require(fingerprint(replacement_acceptance) == EXPECTED_ACCEPTANCE_R3, 'acceptance_r3_input_integrity_mismatch')
    acceptance_entry = next(entry for entry in modules if entry['local_name'] == 'shop_home_acceptance.py')
    require(pinned(acceptance_entry) == {'size_bytes':25747,'sha256':'eda4e17fb49aae2e8ce58580e1c9fd605771cb961dea1bb64f740a25d4cd6f9a'},
            'original_acceptance_version_unexpected')
    (prepared/'shop_home_acceptance.py').write_bytes(replacement_acceptance.read_bytes())
    require(fingerprint(prepared/'shop_home_acceptance.py') == EXPECTED_ACCEPTANCE_R3,
            'acceptance_r3_prepared_integrity_mismatch')
    acceptance_entry.update(EXPECTED_ACCEPTANCE_R3)
    REPORT['acceptance_revision'] = {'after':EXPECTED_ACCEPTANCE_R3,
        'classification_evidence_job':'520223d21dc79b96954b7c9c14b98d4f',
        'classification_evidence_sha256':'15f4243dbb7ab52f17d12e11a03e6e014783c6ece74d84919d163e651db0e27d',
        'all_unsafe_requests_remain_blocked':True,
        'separately_counted':'External HTTPS POST to Kaspersky with every stack URL from Kaspersky',
        'unknown_or_site_write_attempts_still_fail':True}
    validate_php_evidence(input_dir/'shop_adapter_preflight.json',manifest)
    backup_adapter = module_from(prepared/'backup_adapter.py','shop_home_backup_adapter')
    backup_adapter._BACKUP_ALLOWED = frozenset(ORDER)
    backup_adapter.configure_backup_adapters()
    acceptance = module_from(prepared/'shop_home_acceptance.py','shop_home_acceptance')
    api = sbx.files_v2
    caps = api.capabilities(); features = caps.get('features',{}) if isinstance(caps,dict) else {}
    require(features.get('sha256') is True and features.get('backup_list_restore') is True, 'required_sdk_capabilities_missing')
    REPORT['preflight'] = []
    for entry in site_files:
        actual = read_server(entry['remote_path'],'preflight')
        require(actual == pinned(entry['before']), 'server_baseline_mismatch')
        REPORT['preflight'].append({'path':entry['remote_path'],**actual})
    before_layout = (private/'preflight__admin2___layout.php').read_bytes()
    old_literal = b'/admin2/assets/vs-dash-shop.min.js?v=59.1'
    new_literal = b'/admin2/assets/vs-dash-shop.min.js?v=59.20261126.shop1'
    require(before_layout.count(old_literal) == 1
            and before_layout.replace(old_literal,new_literal) == (prepared/'_layout.php').read_bytes(),
            'layout_change_not_exact_cache_literal')
    REPORT['layout_change'] = {'exact_shop_cache_literal_only':True,'token':'59.20261126.shop1'}
    dependencies = manifest.get('dependencies')
    require(isinstance(dependencies,list) and len(dependencies)==3
            and {e.get('path') for e in dependencies} == {'lib/dash/VsDash.php','api/v7/_shop_lib.php','admin2/assets/vs-dash.min.js'},
            'dependency_paths_invalid')
    REPORT['dependencies'] = []
    for entry in dependencies:
        actual = read_server(entry['path'],'dependency')
        require(actual == pinned(entry), 'shared_dependency_changed')
        REPORT['dependencies'].append({'path':entry['path'],**actual})
    checkpoint('browser_start')
    browser_root = Path(sys.executable).resolve().parent.parent/'browser'
    chrome = browser_root/'chrome'/'chrome.exe'; chromedriver = browser_root/'chromedriver.exe'
    profile = os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR')
    require(chrome.is_file() and chromedriver.is_file() and bool(profile), 'bundled_browser_unavailable')
    options = Options(); options.binary_location = str(chrome)
    options.add_argument('--user-data-dir='+profile); options.add_argument('--restore-last-session')
    options.add_argument('--no-first-run'); options.add_argument('--no-default-browser-check')
    options.add_argument('--window-size=1440,1050')
    options.set_capability('goog:loggingPrefs',{'browser':'ALL'})
    driver = webdriver.Chrome(service=Service(str(chromedriver),log_output=os.devnull),options=options)
    driver.set_page_load_timeout(60); driver.set_script_timeout(30)
    wait_owner()
    REPORT['dependencies_before_write'] = []
    for entry in dependencies:
        actual = read_server(entry['path'],'dependency_before_write')
        require(actual == pinned(entry), 'shared_dependency_changed_before_write')
        REPORT['dependencies_before_write'].append({'path':entry['path'],**actual})
    checkpoint('installing')
    for entry in site_files:
        apply_one(entry)
    checkpoint('browser_acceptance')
    try:
        acceptance.run_shop_home_checks(driver,OUT)
    finally:
        saved = OUT/'shop_home_acceptance.json'
        if saved.is_file():
            REPORT['acceptance'] = json.loads(saved.read_text(encoding='utf-8'))
            checkpoint()
    require(REPORT.get('acceptance',{}).get('ok') is True, 'shop_home_acceptance_not_passed')
    REPORT['final_readback'] = []
    for entry in site_files:
        actual = read_server(entry['remote_path'],'final')
        require(actual == pinned(entry['after']), 'post_acceptance_source_changed')
        REPORT['final_readback'].append({'path':entry['remote_path'],**actual})
    REPORT['final_dependencies'] = []
    for entry in dependencies:
        actual = read_server(entry['path'],'dependency_final')
        require(actual == pinned(entry), 'shared_dependency_changed_during_acceptance')
        REPORT['final_dependencies'].append({'path':entry['path'],**actual})
    checkpoint('saving_verified_sources')
    REPORT['published_sources'] = []
    publish_root = OUT/'published_sources'
    for entry in site_files:
        remote = entry['remote_path']
        source = private/('final__' + remote.replace('/', '__'))
        expected = pinned(entry['after'])
        require(fingerprint(source) == expected, 'published_runtime_source_not_final')
        destination = publish_root/remote
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
        require(fingerprint(destination) == expected, 'published_runtime_copy_mismatch')
        REPORT['published_sources'].append({'remote_path':remote,
                                           'artifact_path':destination.relative_to(OUT).as_posix(),**expected})
    require(fingerprint(maintained_source) == EXPECTED_MAINTAINED_SOURCE, 'maintained_source_changed_before_copy')
    maintained_destination = publish_root/'maintained-vs-dash-shop.js'
    maintained_destination.write_bytes(maintained_source.read_bytes())
    require(fingerprint(maintained_destination) == EXPECTED_MAINTAINED_SOURCE, 'published_maintained_copy_mismatch')
    REPORT['published_sources'].append({'repository_path':'59_Новый дашборд ВикСейл Admin/1_Файлы_для_сайта/Исходники_для_правок/vs-dash-shop.js',
                                       'artifact_path':maintained_destination.relative_to(OUT).as_posix(),
                                       **EXPECTED_MAINTAINED_SOURCE})
    require(len(REPORT['published_sources']) == 5, 'published_source_count_mismatch')
    REPORT['status'] = 'deployed_and_verified'; checkpoint('completed')
except Exception as exc:
    REPORT.update(status='failed',failure_stage=REPORT['stage'],error_type=type(exc).__name__)
    if isinstance(exc,DeploymentError):
        REPORT['error_code'] = str(exc)
    if api is not None and REPORT['attempts']:
        rollback()
        REPORT['status'] = 'failed_rolled_back' if REPORT.get('rollback_complete') else 'failed_rollback_incomplete'
    checkpoint()
finally:
    cleanup = {'tabs_blank':True,'browser_closed':driver is None,'temporary_removed':temporary is None}
    if driver is not None:
        try:
            for handle in driver.window_handles:
                try:
                    driver.switch_to.window(handle); driver.get('about:blank')
                except Exception as exc:
                    cleanup['tabs_blank'] = False
                    cleanup.setdefault('tab_errors',[]).append(type(exc).__name__)
        except Exception as exc:
            cleanup['tabs_blank'] = False; cleanup['inventory_error'] = type(exc).__name__
        try:
            driver.quit(); cleanup['browser_closed'] = True
        except Exception as exc:
            cleanup['browser_close_error'] = type(exc).__name__
    if temporary is not None:
        try:
            temporary.cleanup(); cleanup['temporary_removed'] = True
        except Exception as exc:
            cleanup['temporary_error'] = type(exc).__name__
    REPORT['cleanup'] = cleanup; REPORT['finished_at'] = stamp(); checkpoint()
    print(json.dumps({'status':REPORT['status'],'stage':REPORT['stage'],'report':'shop_home_deployment.json'}))
if REPORT['status'] != 'deployed_and_verified':
    raise SystemExit(1)
