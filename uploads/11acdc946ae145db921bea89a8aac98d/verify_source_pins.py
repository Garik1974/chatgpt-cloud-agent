"""AP-002 addressed source metadata check; no file content or database access.

Production call: verify_source_pins(). api/environment parameters are test seams.
SDK calls intentionally use only the previously executed contracts:
capabilities(), stat(path), hash(path). No undocumented timeout keyword is sent.
The monotonic budget limits starting further calls; the existing SDK controls an
in-flight request and the enclosing Cloud Agent job supplies the hard deadline.
"""

import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

SOURCE_COMMIT = '15529107f3b1da19ea20a094385e883d4c29f47f'
SOURCE_PINS_FILE_SHA256 = '081ad8999dbded454f77663b5ccb02412f8b589326324f4b895fc0f5876571de'
PINS = {'index.php': (57639, '660d351e7bb78318631739c2be528651bc384bff827f1ddbb0f24ab3f36ff4f9'),
 'admin2/api/.htaccess': (715, '80176d5c876aca8cef68dd2d91eed1b381cdec0cd5ded7b0e6dfb302df0a3ef5'),
 'admin2/index.php': (9579, '8e1259ecb899fa268e46ed30f546e54c3f47299b0e1310f983b0b7b5ca6d23e0'),
 'admin2/_layout.php': (16102, 'c357a1702cafa072d0c9f0ed9662b2a065999daf6e13ffc98396936db1a5bcec'),
 'bootstrap.php': (8737, 'b41f24a6737392a24e783ea776b6735e2329cf08358563ce3578cefceb574413'),
 'lib/dash/VsAdminGuard.php': (84770,
                               '117fa19e601dec6baa11cd6b8270ba008217dc2bf25d4d9b3dfa03ec5ad4cf6b'),
 'lib/dash/VsAdminSessionBridge.php': (6623,
                                       '6e6c61db526f6c15930616bd26572fcdeb9a4c00fa1289a47de22b18e5bb48cc'),
 'lib/dash/config59.php': (28754,
                           '23435344b4f4d1f586c12c47080bc6d880c82d2eca346a27a1812b797431c42a'),
 'lib/dash/VsDash.php': (57918, 'e1faa8395a23333cb2bfe278c7756737d50de71f95c9bea47a7e4bde547ed1e2'),
 'lib/dash/VsDashAccess.php': (42848,
                               '3fbd199c209d958091fc0bbab369791672210e688fdf5d6d063849b4105e34bc'),
 'lib/VsOwnerCfg.php': (9539, '671618465b3b9d1dd46d79a75516beaaa9aff1bc6a036762aec5986866b2ee07'),
 'api/v7/_lk_common.php': (27998,
                           '91a998cc064f2a5e99e075f64a0d060795d648fc37fcaa23324ecc91c7724bf4'),
 'api/v7/admin-notify.php': (4176,
                             'bc4177607f4e46f193ad6303437e32d584ffa78760fe0626012208db8b5c89eb'),
 'lib/admin/VsAdminNotify.php': (14350,
                                 '27b74ad5e395eacd5b6bebc674b9b1982cdf8e0ca89d03b457a0cecb7db4ce9b'),
 'admin2/assets/vs-dash.min.js': (194145,
                                  'd3aa5532b564c29492c326e1c317868214cf62ecfab9cfe2fc4952b5a9fc9742'),
 'admin2/login.php': (2295, 'e5ed58f411e7808f6b47432e7297ce2859b6480967f80b1a4508a1d7efeb435f'),
 'api/v7/admin-login.php': (17161,
                            '95695ef6e8a4d90d06272e0ab812962d65b172a54ec68e398a9c5fb3673abb02'),
 'admin2/api/login.php': (118, 'f9041dd1882c664dad992c6cc65da95c2f2065acfb028e6fc0c7ba8dad1e6630'),
 'api/v7/admin-dash.php': (29974,
                           '6137750eeba161ea53769ac4a7a90c040645ff1582e320218ad0dca195e5c9f0')}


def verify_source_pins(api=None, environment=None, budget_seconds=90.0):
    """Return sanitized status; perform only capabilities/stat/hash on 19 pins."""
    env = os.environ if environment is None else environment
    started = time.monotonic()
    report = {
        'schema': 'viksale-ap002-addressed-source-hash-preflight/v1',
        'source_commit': SOURCE_COMMIT,
        'preparation_project_commit': '54178c0831128724a5d4549b8008609ce7f3ad75',
        'source_commit_scope': 'Historical origin of the first 18 pins; the nineteenth pin has a separately recorded origin.',
        'supplemental_sources': {'api/v7/admin-dash.php': {'source_commit': '54178c0831128724a5d4549b8008609ce7f3ad75'}},
        'source_pins_file_sha256': SOURCE_PINS_FILE_SHA256,
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'NOT_STARTED', 'all_match': False,
        'expected_count': len(PINS), 'checked_count': 0, 'matched_count': 0,
        'sdk_calls_by_method': {'capabilities': 0, 'stat': 0, 'hash': 0},
        'capability_sha256': False,
        'content_downloads': 0, 'database_calls': 0, 'site_file_writes': 0,
        'new_application_requests': 0, 'script_level_retries': 0,
        'timeout_contract': 'Existing SDK request timeout; outer Cloud job hard deadline; monotonic budget checked between SDK calls.',
        'files': [{'path': path, 'status': 'NOT_CHECKED'} for path in PINS],
    }

    class Stop(Exception):
        pass

    def require(condition, code):
        if not condition:
            raise Stop(code)

    def call(method, *args):
        require(time.monotonic() - started < budget_seconds, 'BUDGET_EXCEEDED')
        report['sdk_calls_by_method'][method] += 1
        value = getattr(api, method)(*args)
        require(time.monotonic() - started < budget_seconds, 'BUDGET_EXCEEDED')
        return value

    try:
        require(type(budget_seconds) in (int, float) and 1 <= budget_seconds <= 300,
                'INVALID_BUDGET')
        require(env.get('CLOUD_AGENT_STREAM_ID') == 'stream_224b355297'
                and env.get('CLOUD_AGENT_REPOSITORY') == 'Garik1974/chatgpt-cloud-agent'
                and env.get('CLOUD_AGENT_BRANCH') == 'main'
                and urlsplit(env.get('CLOUD_AGENT_SITE_URL', '')).hostname == 'cc131013.tw1.ru',
                'SCOPE_MISMATCH')
        if api is None:
            import sbx
            api = sbx.files_v2
        require(all(callable(getattr(api, n, None)) for n in ('capabilities', 'stat', 'hash')),
                'REQUIRED_SDK_METHOD_UNAVAILABLE')
        caps = call('capabilities')
        features = caps.get('features') if isinstance(caps, dict) else None
        require(isinstance(features, dict) and features.get('sha256') is True,
                'SHA256_CAPABILITY_NOT_CONFIRMED')
        report['capability_sha256'] = True
        for row in report['files']:
            path = row['path']
            row['status'] = 'CHECKING'
            stat = call('stat', path)
            require(isinstance(stat, dict) and stat.get('type') == 'file',
                    'REGULAR_FILE_NOT_CONFIRMED')
            require(type(stat.get('size')) is int and stat['size'] >= 0,
                    'FILE_SIZE_NOT_CONFIRMED')
            digest = call('hash', path)
            value = digest.get('sha256') if isinstance(digest, dict) else None
            require(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None,
                    'SHA256_RESPONSE_INVALID')
            row.update({'size_bytes': stat['size'], 'sha256': value})
            row['status'] = 'MATCH' if (stat['size'], value) == PINS[path] else 'MISMATCH'
        report['checked_count'] = sum(r['status'] in ('MATCH', 'MISMATCH') for r in report['files'])
        report['matched_count'] = sum(r['status'] == 'MATCH' for r in report['files'])
        report['all_match'] = report['matched_count'] == len(PINS)
        report['status'] = 'ALL_SOURCE_PINS_MATCH' if report['all_match'] else 'SOURCE_PIN_MISMATCH'
    except Exception as error:
        report['status'] = str(error) if isinstance(error, Stop) else 'SDK_READ_ERROR'
        # Only the exception class name is retained; no raw message/traceback/URL.
        name = type(error).__name__
        report['error_type'] = name if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}', name) else 'Exception'
        for row in report['files']:
            if row['status'] == 'CHECKING':
                row['status'] = 'UNCONFIRMED'
                break
    finally:
        report['checked_count'] = sum(r['status'] in ('MATCH', 'MISMATCH') for r in report['files'])
        report['matched_count'] = sum(r['status'] == 'MATCH' for r in report['files'])
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    return report
