"""AP-001 protected installer: two existing runtime files, no delete/new files/DB.

Import is inert. The caller supplies exact, reviewed evidence pins. A failed
native fixture cannot authorize writes. Maintained JS publication is Git-only
after acceptance and is outside this installer.
"""
import contextlib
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
ORDER = ['admin2/assets/vs-dash.min.js','admin2/_layout.php']
BUNDLE_PIN = {'size_bytes': 88209, 'sha256': '44f1e9544493d130f6abb59a00cfe2dd281048ec1ac95b24938a95f3ca24fa8e'}
MANIFEST_PIN = {'size_bytes': 4142, 'sha256': '8c5cd1629539c74482a2ac565fe3caba4ed3a10aa5479ce7dd24a3d2c357f912'}
MANIFEST = {'schema': 'viksale-today-protected-package/v1', 'stage_id': 'AP-001', 'queue': {'repository': 'Garik1974/chatgpt-cloud-agent', 'branch': 'main', 'stream_id': 'stream_224b355297'}, 'site': 'https://cc131013.tw1.ru', 'source_repository': 'Garik1974/COPY-VikSale', 'source_ref': '03afc67175e3dffa8dba3eb582e3e24805a9c0c7', 'candidate_revision': 'five_fixes_today_timer_ownership_r2', 'scope': 'two_existing_runtime_files_only', 'site_files': [{'remote_path': 'admin2/assets/vs-dash.min.js', 'local_name': 'after/admin2/assets/vs-dash.min.js', 'overwrite': True, 'before': {'size_bytes': 175310, 'sha256': 'a4c867f54ee3a8468c126742421cf9db9c443430fcf987af112a6c65d6ad4f2c'}, 'after': {'size_bytes': 175896, 'sha256': '5c523ab06a36c79403bc1b68568441516cbb384777042cc0d1b84119efa92b3e'}}, {'remote_path': 'admin2/_layout.php', 'local_name': 'after/admin2/_layout.php', 'overwrite': True, 'before': {'size_bytes': 15973, 'sha256': '66d59fe253057438b2e29015310874fe31267086d7235ae22ee212d97c51dfee'}, 'after': {'size_bytes': 15973, 'sha256': '9d2155235dd10b9d28fc2eefc2c5485020936b13160019f1ceaa99bdf9f62c0b'}}], 'dependencies': [{'path': 'lib/dash/VsDash.php', 'size_bytes': 57911, 'sha256': 'acae05fb1c05a86ad0ec045a2282638a3fbdbf91873a3be147de9b2406046ae7'}, {'path': 'api/v7/admin-dash.php', 'size_bytes': 29974, 'sha256': '6137750eeba161ea53769ac4a7a90c040645ff1582e320218ad0dca195e5c9f0'}, {'path': 'lib/dash/config59.php', 'size_bytes': 28754, 'sha256': '23435344b4f4d1f586c12c47080bc6d880c82d2eca346a27a1812b797431c42a'}, {'path': 'lib/dash/menu59.json', 'size_bytes': 78042, 'sha256': 'd79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d'}, {'path': 'admin2/assets/vs-dash-kit.min.js', 'size_bytes': 33297, 'sha256': '2f92bd239c939dbf845e54daf9079ce0fe6df3bb5b29ef2d23cecc22cc75ccbe'}, {'path': 'admin2/assets/vs-dash-lists.min.js', 'size_bytes': 38588, 'sha256': 'c1350d4066076bf2fcb0f242dd35c81d0b8897f8cdeb378ba0b824aea28e7a5e'}, {'path': 'admin2/assets/vs-dash-users.min.js', 'size_bytes': 52339, 'sha256': '8b2c59cbabc4951b6ddd4fb361e37b773c48795d3d194bad8f2c593f34e6d03a'}], 'module_files': [{'local_name': 'modules/backup_adapter.py', 'size_bytes': 13141, 'sha256': '6f8b579814f1eb81368b2d573d6442e2fc170b23fb6a93bd3bd71e2eeb02acc4'}, {'local_name': 'modules/acceptance_support_r5.py', 'size_bytes': 64835, 'sha256': 'b999ecf240260f1e77fb00e05bd6fd3b4104565ad9e0c4d538d1e371bcbb69b5'}, {'local_name': 'modules/today_live_preflight.py', 'size_bytes': 11641, 'sha256': '96cadad1e946089e82bc6131f1bf3cdc9f460a6cdcb924841dcf4e587d42259f'}], 'evidence_files': [{'local_name': 'evidence/ap125_layout_php_proof.json', 'size_bytes': 2435, 'sha256': 'd96876129f8aff37408e5b8923bc8e79259310684493adb2afc67075c1eec51c'}], 'layout_transform': {'before_tag': '<script src="/admin2/assets/vs-dash.min.js?v=59.20261125.audit1" nonce="<?= $n ?>" defer></script>', 'after_tag': '<script src="/admin2/assets/vs-dash.min.js?v=59.20261126.today1" nonce="<?= $n ?>" defer></script>', 'preserved_proposal_tag': '<script src="/admin2/assets/vs-dash-proposal.js?v=125.20261125.r2" nonce="<?= $n ?>" defer></script>', 'scope': 'one_ascii_version_token_in_static_src_attribute', 'php_lint_basis': 'exact_accepted_before_layout_plus_unchanged_PHP_bytes; not a claim of after-file lint execution', 'original_php_proof_job_id': 'b3c8a60b609a789b6803d297cd6e85a4'}, 'maintained_js_policy': 'Git-only publication after successful runtime acceptance; not a remote site mutation target', 'no_new_files': True, 'no_delete': True, 'no_database_operations': True}
SOURCE_REF = MANIFEST['source_ref']
ALLOWED_READS = frozenset(ORDER + [row['path'] for row in MANIFEST['dependencies']])
driver = api = backup_adapter = acceptance = temporary = service = None
OUT = IN = private = prepared = REPORT = None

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



class _DiscardOutput:
    def __init__(self):
        self.characters = 0
    def write(self,value):
        self.characters += len(value)
        return len(value)
    def flush(self):
        return None


def sdk_call(function,*args,**kwargs):
    output = _DiscardOutput()
    try:
        with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):
            return function(*args,**kwargs)
    finally:
        REPORT['suppressed_sdk_output_characters'] = REPORT.get('suppressed_sdk_output_characters',0)+output.characters


def checkpoint(stage=None):
    if stage:
        REPORT['stage'] = stage
    REPORT['updated_at'] = stamp()
    pending = OUT/'today_deployment.pending.json'
    with pending.open('w',encoding='utf-8',newline='\n') as output:
        output.write(json.dumps(REPORT,ensure_ascii=False,indent=2)+'\n')
        output.flush();os.fsync(output.fileno())
    os.replace(pending,OUT/'today_deployment.json')


def rollback_checkpoint(stage=None):
    try:
        checkpoint(stage)
    except Exception as exc:
        REPORT.setdefault('rollback_reporting_errors',[]).append(type(exc).__name__)


def read_server(path,label):
    require(path in ALLOWED_READS,'server_read_path_outside_scope')
    destination = private/(label+'__'+path.replace('/','__'))
    sdk_call(api.read_to_file,path,str(destination))
    return fingerprint(destination)


def prepare_package():
    archive = IN/'today_patch_prepared.zip'
    require(fingerprint(archive)==BUNDLE_PIN,'package_integrity_mismatch')
    records = MANIFEST['site_files']+MANIFEST['module_files']+MANIFEST['evidence_files']
    names = {'manifest.json'} | {row['local_name'] for row in records}
    require(len(names)==7,'package_member_count_changed')
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(len(entries)==len(names) and {row.filename for row in entries}==names,
                'package_members_changed')
        require(sum(row.file_size for row in entries)<=1024*1024,'package_expansion_limit')
        for row in entries:
            path = PurePosixPath(row.filename)
            require(not path.is_absolute() and '..' not in path.parts and path.as_posix()==row.filename and
                    not row.is_dir() and not stat.S_ISLNK(row.external_attr>>16),'package_path_invalid')
            destination = prepared/row.filename;destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_bytes(z.read(row))
    require(fingerprint(prepared/'manifest.json')==MANIFEST_PIN,'package_manifest_integrity_mismatch')
    require(json.loads((prepared/'manifest.json').read_text(encoding='utf-8'))==MANIFEST,'package_manifest_changed')
    require([row['remote_path'] for row in MANIFEST['site_files']]==ORDER and
            all(row['overwrite'] is True for row in MANIFEST['site_files']),'two_existing_targets_required')
    for row in records:
        require(fingerprint(prepared/row['local_name'])==pinned(row['after'] if 'remote_path' in row else row),
                'package_payload_pin_changed')
    proof = json.loads((prepared/'evidence/ap125_layout_php_proof.json').read_text(encoding='utf-8'))
    expected_before = next(row['before'] for row in MANIFEST['site_files'] if row['remote_path']=='admin2/_layout.php')
    require(proof.get('schema')=='viksale-proposal-php-preflight/v1' and proof.get('status')=='passed' and
            proof.get('job_id')=='b3c8a60b609a789b6803d297cd6e85a4' and proof.get('stream_id')==STREAM,
            'accepted_layout_php_basis_invalid')
    rows = proof.get('prepared_inputs')
    require(type(rows) is list and len(rows)==1 and rows[0].get('path')=='after/admin2/_layout.php' and
            rows[0].get('verified') is True and pinned(rows[0])==pinned(expected_before),
            'accepted_layout_php_basis_not_exact_before')
    REPORT['layout_php_basis'] = {'original_job_id':proof['job_id'],'before_pin':expected_before,
        'after_file_lint_executed':False,'basis':'accepted exact before layout + strict one static ASCII version-token transform with unchanged PHP blocks'}
    REPORT['input_package'] = BUNDLE_PIN
    REPORT['manifest'] = MANIFEST_PIN


def evidence(release,key,filename):
    record = release.get(key)
    require(type(record) is dict and set(record)=={'job_id','report_pin'} and
            type(record['job_id']) is str and re.fullmatch(r'[a-f0-9]{32}',record['job_id']),
            'release_evidence_shape_invalid')
    source = IN/filename
    require(fingerprint(source)==pinned(record['report_pin']),'release_evidence_pin_changed')
    value = json.loads(source.read_text(encoding='utf-8'))
    require(type(value) is dict,'release_evidence_not_object')
    return value,record


def validate_evidence(release):
    require(type(release) is dict and set(release)=={'job_id','fixture','fixture_runner','live_module'},
            'frozen_release_fields_invalid')
    require(release['job_id']==os.environ.get('CLOUD_AGENT_JOB_ID') and
            type(release['job_id']) is str and re.fullmatch(r'[a-f0-9]{32}',release['job_id']),
            'deployment_job_mismatch')
    fixture,fixture_pin = evidence(release,'fixture','ap001_browser_fixture_report.json')
    runner,runner_pin = evidence(release,'fixture_runner','ap001_fixture_runner_report.json')
    require(fixture_pin['job_id']==runner_pin['job_id']==runner.get('job_id') and runner.get('stream_id')==STREAM,
            'fixture_evidence_job_mismatch')
    require(fixture.get('schema')=='viksale-today-browser-fixture/v1' and fixture.get('stage_id')=='AP-001' and
            fixture.get('scope')=='synthetic_loopback_not_live' and fixture.get('ok') is True and
            fixture.get('installed') is False and fixture.get('business_writes') is False and
            fixture.get('site_requests') is False and fixture.get('startup_single_today_interval') is True and
            'full_startup_must_have_exactly_one_today_interval' in fixture.get('checks',[]) and
            fixture.get('temporary_tab_closed') is True and fixture.get('original_tab_restored') is True and
            fixture.get('cleanup_error_count')==0 and fixture.get('javascript_severe')==0,
            'native_fixture_not_passed')
    synthetic = fixture.get('synthetic_API',{})
    require(synthetic.get('write_attempt_count')==0 and synthetic.get('rejected_count')==0,
            'fixture_unapproved_requests_present')
    require(runner.get('schema')=='viksale-today-fixture-runner/v1' and runner.get('stage_id')=='AP-001' and
            runner.get('status')=='passed' and runner.get('scope')=='loopback_browser_fixture_only' and
            runner.get('site_mutations') is False and runner.get('SDK_API_calls')==0 and
            runner.get('database_access') is False and runner.get('candidate_installed') is False and
            runner.get('cleanup',{}).get('quit_succeeded') is True and
            runner['cleanup'].get('browser_closed_confirmed') is True,
            'fixture_runner_not_passed')
    returned = runner.get('fixture_artifacts')
    require(type(returned) is list and len([row for row in returned if row.get('path')=='ap001_browser_fixture_report.json'])==1,
            'fixture_report_link_missing')
    linked = next(row for row in returned if row['path']=='ap001_browser_fixture_report.json')
    require(pinned(linked)==pinned(fixture_pin['report_pin']),'fixture_report_not_bound_to_runner')
    core_after = pinned(MANIFEST['site_files'][0]['after'])
    expected_inputs = {'vs-dash.min.js':core_after}
    for row in MANIFEST['dependencies']:
        if row['path'].endswith(('menu59.json','vs-dash-kit.min.js','vs-dash-lists.min.js','vs-dash-users.min.js')):
            expected_inputs[PurePosixPath(row['path']).name] = pinned(row)
    support = next(row for row in MANIFEST['module_files'] if row['local_name']=='modules/acceptance_support_r5.py')
    expected_inputs['acceptance_support_r5.py'] = pinned(support)
    for name,expected in expected_inputs.items():
        require(pinned(fixture.get('source_pins',{}).get(name))==expected,'fixture_source_pin_not_candidate')
    runner_inputs = runner.get('input_pins')
    require(type(runner_inputs) is list and any(row.get('name')=='vs-dash.min.js' and pinned(row)==core_after
            for row in runner_inputs),'fixture_runner_core_not_candidate')

    live = IN/'today_live_acceptance.py'
    require(fingerprint(live)==pinned(release['live_module']),'live_module_integrity_mismatch')
    REPORT['release_evidence'] = {'fixture':fixture_pin,'fixture_runner':runner_pin,
        'live_module':pinned(release['live_module']),'core_after':core_after,'all_pins_verified':True}


def validate_current_preflight(preflight):
    require(type(preflight) is dict,'files_only_preflight_invalid')
    require(preflight.get('schema')=='viksale-today-live-preflight/v1' and preflight.get('status')=='verified' and
            preflight.get('job_id')==REPORT['job_id'] and preflight.get('stream_id')==STREAM and
            preflight.get('site_writes') is False and preflight.get('database_access') is False and
            preflight.get('browser_used') is False and preflight.get('required_before_pins_match') is True and
            preflight.get('private_workspace_removed') is True,
            'files_only_preflight_not_verified')
    expected = {row['remote_path']:('target',pinned(row['before'])) for row in MANIFEST['site_files']}
    expected.update({row['path']:('dependency',pinned(row)) for row in MANIFEST['dependencies']})
    source_checks = preflight.get('source_checks')
    require(type(source_checks) is list and all(type(row) is dict for row in source_checks),
            'preflight_source_checks_invalid')
    required = [row for row in source_checks if row.get('required') is True]
    require(len(required)==len(expected) and {row.get('path') for row in required}==set(expected),
            'preflight_required_scope_changed')
    for row in required:
        role,expected_pin = expected[row['path']]
        require(row.get('role')==role and row.get('exists') is True and row.get('is_file') is True and
                row.get('matches') is True and pinned(row)==expected_pin,'preflight_before_pin_mismatch')
    REPORT['current_files_preflight'] = {'job_id':REPORT['job_id'],
        'report_path':'today_live_preflight_report.json',
        'report_pin':fingerprint(OUT/'today_live_preflight_report.json'),
        'required_path_count':len(required),'verified':True}


def verify_layout_transform(label):
    current = (private/(label+'__admin2___layout.php')).read_bytes()
    target = (prepared/'after/admin2/_layout.php').read_bytes()
    transform = MANIFEST['layout_transform']
    old,new,proposal = (transform[key].encode('utf-8') for key in ('before_tag','after_tag','preserved_proposal_tag'))
    require(current.count(old)==1 and current.replace(old,new,1)==target and
            current.count(proposal)==target.count(proposal)==1,'layout_not_single_version_change')
    require(re.findall(rb'<\?(?:php|=).*?\?>',current,re.S)==re.findall(rb'<\?(?:php|=).*?\?>',target,re.S),
            'layout_php_blocks_changed')


def verify_sources(label,after=False):
    rows = []
    for row in MANIFEST['site_files']:
        actual = read_server(row['remote_path'],label)
        require(actual==pinned(row['after'] if after else row['before']),'runtime_source_pin_changed')
        rows.append({'path':row['remote_path'],**actual})
    REPORT[label] = rows
    if not after:
        verify_layout_transform(label)


def verify_dependencies(label):
    rows = []
    for row in MANIFEST['dependencies']:
        actual = read_server(row['path'],label)
        require(actual==pinned(row),'runtime_dependency_changed')
        rows.append({'path':row['path'],**actual})
    REPORT[label] = rows


def apply_existing(entry):
    path = entry['remote_path']
    require(path in ORDER and entry['overwrite'] is True,'existing_write_scope_invalid')
    before = read_server(path,'just_before')
    require(before==pinned(entry['before']),'source_changed_before_write')
    if path=='admin2/_layout.php':
        verify_layout_transform('just_before')
    prior = backup_adapter.normalize_backup_inventory(sdk_call(api.site_file_backups,limit=100))
    backup_adapter.register_backup_attempt(path,before)
    attempt = {'path':path,'before':before,'expected_after':pinned(entry['after']),
        'write_attempted':False,'verified':False}
    REPORT['attempts'].append(attempt)
    raw = None
    try:
        attempt['write_attempted'] = True;REPORT['site_writes'] = True
        checkpoint('protected_existing_write')
        raw = sdk_call(api.write_file,path,str(prepared/entry['local_name']),overwrite=True)
        receipt = backup_adapter.resolve_write_backup(raw,prior,[],path)
        attempt['backup'] = backup_adapter.backup_record_safe(receipt)
        attempt['backup_guard_match'] = receipt.get('guard_match') is True
        # A captured concurrent version is preserved in the durable record
        # before rejecting its mismatch; rollback restores those captured bytes.
        checkpoint('verified_backup_receipt_recorded')
        require(pinned(attempt['backup'])==before and attempt['backup_guard_match'] is True,
                'source_changed_at_native_backup')
        attempt['readback'] = read_server(path,'after_write')
        require(attempt['readback']==attempt['expected_after'],'protected_write_readback_mismatch')
        attempt['verified'] = True;checkpoint('protected_write_verified')
    except Exception:
        if 'backup' not in attempt:
            try:
                later = backup_adapter.normalize_backup_inventory(sdk_call(api.site_file_backups,limit=100))
                receipt = backup_adapter.resolve_write_backup(raw,prior,later,path)
                attempt['backup'] = backup_adapter.backup_record_safe(receipt)
                attempt['backup_guard_match'] = receipt.get('guard_match') is True
            except Exception as lookup:
                attempt['backup_lookup_error_type'] = type(lookup).__name__
        rollback_checkpoint('existing_write_failed')
        raise


def rollback():
    rollback_checkpoint('rollback_existing_reverse_order')
    for attempt in reversed(REPORT['attempts']):
        row = {'path':attempt['path'],'matches_prewrite_guard':False}
        try:
            current = read_server(attempt['path'],'rollback_current')
            if current==attempt['before']:
                row.update(status='already_original',matches_prewrite_guard=True)
            elif current!=attempt['expected_after']:
                row['status'] = 'blocked_unexpected_current_content'
            elif 'backup' not in attempt:
                row['status'] = 'blocked_verified_backup_missing'
            else:
                receipt = attempt['backup']
                checked = backup_adapter._verify_local_backup(receipt)
                require(checked['remote_path']==attempt['path'] and pinned(checked)==pinned(receipt),
                        'rollback_backup_changed')
                sdk_call(api.restore_site_file_backup,receipt['backup_path'])
                row['readback'] = read_server(attempt['path'],'rollback_restored')
                require(row['readback']==pinned(receipt),'rollback_readback_mismatch')
                row['matches_prewrite_guard'] = row['readback']==attempt['before']
                row['status'] = 'restored_original' if row['matches_prewrite_guard'] else 'restored_captured_concurrent_version'
        except Exception as exc:
            row.update(status='failed',error_type=type(exc).__name__)
            if isinstance(exc,DeploymentError):row['error_code'] = str(exc)
        REPORT['rollback'].append(row);rollback_checkpoint()
    REPORT['rollback_complete'] = all(row['status'] in ('already_original','restored_original','restored_captured_concurrent_version')
        for row in REPORT['rollback'])
    REPORT['all_original_baselines_restored'] = all(row.get('matches_prewrite_guard') is True for row in REPORT['rollback'])


def start_browser():
    global driver,service,By
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    ensure_no_driver()
    browser_root = Path(sys.executable).resolve().parent.parent/'browser'
    chrome,chromedriver = browser_root/'chrome'/'chrome.exe',browser_root/'chromedriver.exe'
    profile = os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR','')
    downloads = os.environ.get('CLOUD_AGENT_BROWSER_DOWNLOAD_DIR','')
    require(chrome.is_file() and chromedriver.is_file(),'bundled_browser_unavailable')
    require(bool(profile) and Path(profile).is_absolute() and Path(profile).is_dir(),'configured_profile_unavailable')
    require(bool(downloads) and Path(downloads).is_absolute() and Path(downloads).is_dir(),'configured_download_directory_unavailable')
    options = Options();options.binary_location = str(chrome)
    options.add_argument('--user-data-dir='+profile);options.add_argument('--restore-last-session')
    options.add_argument('--no-first-run');options.add_argument('--no-default-browser-check')
    options.add_argument('--window-size=1440,1100')
    options.add_experimental_option('prefs',{'download.default_directory':downloads,'download.prompt_for_download':True})
    options.set_capability('goog:loggingPrefs',{'browser':'ALL'})
    service = Service(str(chromedriver),log_output=os.devnull)
    REPORT['browser_launch_attempted'] = True;checkpoint('browser_launch')
    driver = webdriver.Chrome(service=service,options=options)
    driver.set_page_load_timeout(60);driver.set_script_timeout(30)
    for handle in list(driver.window_handles):
        driver.switch_to.window(handle);driver.get('about:blank')
    wait_owner()
    driver.get(SITE+'/admin2/?s=audit')
    require(context()=={'role':'owner','viewas':False},'protected_audit_owner_not_confirmed')
    require(driver.execute_script("return location.search==='?s=audit';") is True,
            'protected_audit_route_not_confirmed')
    REPORT['owner_protected_audit_confirmed'] = True


def save_final_sources():
    verify_sources('final_sources',after=True)
    verify_dependencies('final_dependencies')
    REPORT['published_sources'] = []
    for row in MANIFEST['site_files']:
        path = row['remote_path'];source = private/('final_sources__'+path.replace('/','__'))
        target = OUT/'published_sources'/path;target.parent.mkdir(parents=True,exist_ok=True)
        require(not target.exists(),'source_export_already_exists')
        target.write_bytes(source.read_bytes())
        require(fingerprint(target)==pinned(row['after']),'exported_source_pin_changed')
        REPORT['published_sources'].append({'remote_path':path,'artifact_path':target.relative_to(OUT).as_posix(),**pinned(row['after'])})


def run_today_deployment(frozen_release):
    global driver,api,backup_adapter,acceptance,temporary,OUT,IN,private,prepared,REPORT
    import sbx
    require(REPORT is None,'installer_module_already_used')
    IN = Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve()
    OUT = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve();OUT.mkdir(parents=True,exist_ok=True)
    REPORT = {'schema':'viksale-today-deployment/v1','stage_id':'AP-001','job_id':os.environ.get('CLOUD_AGENT_JOB_ID'),
        'stream_id':STREAM,'status':'started','stage':'context','started_at':stamp(),'source_ref':SOURCE_REF,
        'source_repository':'Garik1974/COPY-VikSale','site_writes':False,'new_file_writes':False,
        'delete_calls':0,'database_access':False,'business_writes_requested':False,
        'attempts':[],'rollback':[],'browser_launch_attempted':False,
        'maintained_js_site_write':False,'candidate_revision':MANIFEST['candidate_revision']}
    try:
        expected = {'CLOUD_AGENT_STREAM_ID':STREAM,'CLOUD_AGENT_REPOSITORY':QUEUE,
            'CLOUD_AGENT_BRANCH':BRANCH,'CLOUD_AGENT_SITE_URL':SITE}
        require(all(os.environ.get(key,'').rstrip('/')==value for key,value in expected.items()),'installer_context_mismatch')
        require(sys.platform=='win32','windows_runtime_required')
        temporary = tempfile.TemporaryDirectory(prefix='ap001-deployment-',dir=str(IN))
        prepared,private = Path(temporary.name)/'prepared',Path(temporary.name)/'private'
        prepared.mkdir();private.mkdir()
        prepare_package();checkpoint('verify_frozen_evidence');validate_evidence(frozen_release)
        backup_adapter = module_from(prepared/'modules/backup_adapter.py','ap001_backup_adapter')
        backup_adapter._BACKUP_ALLOWED = frozenset(ORDER);backup_adapter.configure_backup_adapters()
        acceptance = module_from(IN/'today_live_acceptance.py','ap001_live_acceptance')
        require(callable(getattr(acceptance,'run_today_acceptance',None)),'live_acceptance_entry_missing')
        api = sbx.files_v2
        caps = sdk_call(api.capabilities)
        require(type(caps) is dict and caps.get('features',{}).get('sha256') is True and
                caps.get('features',{}).get('backup_list_restore') is True,'required_sdk_capabilities_missing')
        checkpoint('owner_preflight');start_browser()
        # Observe targets and dependencies once, after any owner/login wait.
        # apply_existing still checks each target immediately before its write.
        preflight = module_from(prepared/'modules/today_live_preflight.py','ap001_live_preflight')
        checkpoint('current_files_preflight')
        validate_current_preflight(preflight.run_today_live_preflight(OUT))
        checkpoint('installing')
        for row in MANIFEST['site_files']:
            apply_existing(row)
        checkpoint('live_acceptance')
        menu_pin = read_server('lib/dash/menu59.json','acceptance_menu')
        expected_menu = next(pinned(row) for row in MANIFEST['dependencies'] if row['path']=='lib/dash/menu59.json')
        require(menu_pin==expected_menu,'fresh_acceptance_menu_changed')
        try:
            result = acceptance.run_today_acceptance(driver,OUT,private/'acceptance_menu__lib__dash__menu59.json',
                prepared/'modules',pinned(MANIFEST['site_files'][0]['after']))
        finally:
            saved = OUT/'ap001_live_acceptance.json'
            if saved.is_file():
                REPORT['acceptance'] = json.loads(saved.read_text(encoding='utf-8'));checkpoint()
        require(type(result) is dict and result.get('schema')=='viksale-today-live-acceptance/v1' and
                result.get('stage_id')=='AP-001' and result.get('ok') is True and
                result.get('business_writes') is False,'live_today_acceptance_not_passed')
        expected_core = pinned(MANIFEST['site_files'][0]['after'])
        served = result.get('browser_core_source')
        require(result.get('expected_core')==expected_core and type(served) is dict and
                served.get('ok') is True and pinned(served)==expected_core,'live_today_core_binding_mismatch')
        require(result.get('temporary_tab_closed') is True and result.get('original_tab_restored') is True and
                result.get('cleanup_error_count')==0,'live_today_acceptance_cleanup_failed')
        REPORT['acceptance'] = result;save_final_sources()
        REPORT['status'] = 'deployed_and_verified';checkpoint('completed')
    except Exception as exc:
        REPORT.update(status='failed',failure_stage=REPORT['stage'],error_type=type(exc).__name__)
        if isinstance(exc,DeploymentError):REPORT['error_code'] = str(exc)
        if api is not None and REPORT['attempts']:
            rollback()
            REPORT['status'] = 'failed_rolled_back' if REPORT.get('rollback_complete') else 'failed_rollback_incomplete'
        rollback_checkpoint()
    finally:
        cleanup = {'tabs_blank':not REPORT['browser_launch_attempted'],'browser_closed':not REPORT['browser_launch_attempted'],
            'temporary_removed':temporary is None,'partial_launch_service_stop_attempted':False}
        if driver is not None:
            try:
                for handle in list(driver.window_handles):
                    driver.switch_to.window(handle);driver.get('about:blank')
                cleanup['tabs_blank'] = True
            except Exception as exc:
                cleanup['tabs_blank'] = False;cleanup['tabs_error_type'] = type(exc).__name__
            try:
                driver.quit();cleanup['browser_closed'] = True
            except Exception as exc:
                cleanup['browser_error_type'] = type(exc).__name__
        elif service is not None and REPORT['browser_launch_attempted']:
            try:
                cleanup['partial_launch_service_stop_attempted'] = True
                service.stop();cleanup['partial_launch_service_stopped'] = True
            except Exception as exc:
                cleanup['service_error_type'] = type(exc).__name__
        if temporary is not None:
            try:
                path = Path(temporary.name);temporary.cleanup();cleanup['temporary_removed'] = not path.exists()
            except Exception as exc:
                cleanup['temporary_error_type'] = type(exc).__name__
        REPORT['cleanup'] = cleanup;REPORT['finished_at'] = stamp()
        if REPORT['status']=='deployed_and_verified' and not all(cleanup[k] is True for k in ('tabs_blank','browser_closed','temporary_removed')):
            REPORT['status'] = 'deployed_verified_cleanup_failed'
        checkpoint()
    return REPORT


if __name__=='__main__':
    raise SystemExit('Import and call run_today_deployment with frozen reviewed successful evidence.')
