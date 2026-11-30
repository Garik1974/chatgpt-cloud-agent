"""GET-only login-page diagnostic using an immutable reviewed browser core.

No authentication, notification mutation, button clicks, field-value reads,
token lookup or positive-read helper. Callable only; launcher owns preflight.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import threading
from urllib.parse import urlsplit

CORE_NAME = 'ap002_read_single_check.py'
CORE_SHA256 = '9bcac335d41fa4722554730ec816b536bb965bd5ab8acfa0b194e135730804bd'
CORE_SIZE = 84516
LOGIN_URL = 'https://cc131013.tw1.ru/admin2/login.php'
MAX_NON_GET_DISPATCHES = 0
MODE = 'GET_ONLY'
_path = Path(__file__).resolve().parent / CORE_NAME
_data = _path.read_bytes()
if len(_data) != CORE_SIZE or hashlib.sha256(_data).hexdigest() != CORE_SHA256:
    raise RuntimeError('FROZEN_CORE_HASH_MISMATCH')
_spec = importlib.util.spec_from_file_location('ap002_frozen_login_probe_core', _path)
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)
del _data
EXPECTED_SOURCE_PINS = core.EXPECTED_SOURCE_PINS
_close_owned_driver = core._close_owned_driver


class _DenyEveryNonGet(core._SingleReadGuard):
    def arm(self, target):
        raise core.CheckFailure('DIAGNOSTIC_ARM_FORBIDDEN')

    def inspect_and_consume(self, event):
        return False

    def mark_continue_attempted(self):
        raise core.CheckFailure('DIAGNOSTIC_DISPATCH_FORBIDDEN')

    def mark_continued(self):
        raise core.CheckFailure('DIAGNOSTIC_DISPATCH_FORBIDDEN')


def _disabled_read(driver, guard, counts, report):
    report['read_single'].update(status='NOT_RUN_DIAGNOSTIC_SCOPE', maximum_network_dispatches=0,
                               helper_invocation_count=0, acceptance_confirmed=False)


LOGIN_SNAPSHOT_ADDITION = r'''
    const loginRoot = root && root.hasAttribute('data-login');
    const box = document.querySelector('.vd-login__box');
    const logins = Array.from(document.querySelectorAll('input[autocomplete="username"]'));
    const codes = Array.from(document.querySelectorAll('input[autocomplete="one-time-code"]'));
    const buttons = box ? Array.from(box.querySelectorAll('button')).filter(node => visible(node) && node.textContent.trim() === 'Войти') : [];
    const knownPaths = new Set(['/admin2/login.php', '/admin/login.php', '/admin2/', '/admin2/index.php', '/admin/']);
    const current = new URL(location.href);
    let pathClass = current.origin !== origin ? 'OTHER_ORIGIN' : current.pathname === '/admin2/login.php' ? 'ADMIN2_LOGIN' :
      current.pathname === '/admin/login.php' ? 'LEGACY_LOGIN' : ['/admin2/', '/admin2/index.php'].includes(current.pathname) ? 'ADMIN2_DASH' :
      current.pathname === '/admin/' ? 'LEGACY_ADMIN' : 'OTHER_SAME_ORIGIN';
    const loginAPI = root ? root.getAttribute('data-login-api') : null;
    const timing = performance.getEntriesByType('navigation');
    const redirectCount = timing.length === 1 && Number.isSafeInteger(timing[0].redirectCount) ? timing[0].redirectCount : null;
    data.login_probe = {
      path_class: pathClass,
      known_page_url: current.origin === origin && knownPaths.has(current.pathname) ? origin + current.pathname : null,
      query_present: current.search.length > 0, fragment_present: current.hash.length > 0,
      data_login_attribute_present: Boolean(loginRoot), login_box_visible: visible(box),
      username_input_count: logins.length, username_visible_count: logins.filter(visible).length,
      password_input_count: passwords.length, password_visible_count: passwords.filter(visible).length,
      code_input_count: codes.length, code_visible_count: codes.filter(visible).length,
      login_button_visible_count: buttons.length, html_form_count: document.querySelectorAll('form').length,
      login_api_route: ['/admin2/api/login', '/api/v7/admin/login'].includes(loginAPI) ? loginAPI : null,
      document_ready_state: document.readyState,
      navigation_redirect_count: redirectCount,
      field_values_read: false, csrf_values_read: false
    };
'''
if core.OBSERVER_JS.count('    return data;') != 1:
    raise RuntimeError('OBSERVER_INSERTION_NOT_UNIQUE')
_PREPARED_OBSERVER_JS = core.OBSERVER_JS.replace('    return data;', LOGIN_SNAPSHOT_ADDITION + '\n    return data;')

_safe_dom_original = core._safe_dom
_known_urls = frozenset('https://cc131013.tw1.ru' + path for path in
                        ('/admin2/login.php', '/admin/login.php', '/admin2/', '/admin2/index.php', '/admin/'))
_path_classes = frozenset(('ADMIN2_LOGIN', 'LEGACY_LOGIN', 'ADMIN2_DASH', 'LEGACY_ADMIN', 'OTHER_SAME_ORIGIN', 'OTHER_ORIGIN'))


def _safe_dom(raw):
    result = _safe_dom_original(raw)
    if result is None:
        return None
    source = raw.get('login_probe') if isinstance(raw.get('login_probe'), dict) else {}
    info = {}
    for key in ('query_present', 'fragment_present', 'data_login_attribute_present', 'login_box_visible'):
        info[key] = source.get(key) is True
    for key in ('username_input_count', 'username_visible_count', 'password_input_count', 'password_visible_count',
                'code_input_count', 'code_visible_count', 'login_button_visible_count', 'html_form_count', 'navigation_redirect_count'):
        value = source.get(key)
        info[key] = value if type(value) is int and 0 <= value <= 1000 else None
    info['path_class'] = source.get('path_class') if source.get('path_class') in _path_classes else 'UNOBSERVED'
    info['known_page_url'] = source.get('known_page_url') if source.get('known_page_url') in _known_urls else None
    info['login_api_route'] = source.get('login_api_route') if source.get('login_api_route') in ('/admin2/api/login', '/api/v7/admin/login') else None
    info['document_ready_state'] = source.get('document_ready_state') if source.get('document_ready_state') in ('loading', 'interactive', 'complete') else 'UNOBSERVED'
    info['field_values_read'] = False
    info['csrf_values_read'] = False
    result['login_probe'] = info
    return result


def safe_url(url):
    parsed = urlsplit(str(url))
    same = parsed.scheme == 'https' and parsed.hostname == 'cc131013.tw1.ru' and parsed.port in (None, 443)
    classes = {'/admin2/login.php': 'ADMIN2_LOGIN', '/admin/login.php': 'LEGACY_LOGIN',
               '/admin2/': 'ADMIN2_DASH', '/admin2/index.php': 'ADMIN2_DASH', '/admin/': 'LEGACY_ADMIN'}
    return {'path_class': classes.get(parsed.path, 'OTHER_SAME_ORIGIN') if same else 'OTHER_ORIGIN',
            'known_page_url': 'https://cc131013.tw1.ru' + parsed.path if same and parsed.path in classes else None,
            'query_present': bool(parsed.query), 'fragment_present': bool(parsed.fragment)}


class _NavigationCapture:
    """Only main-frame document route classes/statuses. No raw URLs retained."""
    def __init__(self):
        self.lock = threading.Lock()
        self.documents, self.redirects = [], []
        self.errors = 0
        self.truncated = 0
        self.frame = None
        self.main_requests = set()

    def _append(self, collection, value):
        if len(collection) < 12:
            collection.append(value)
        else:
            self.truncated += 1

    def request(self, event):
        try:
            kind = getattr(event, 'type_', None)
            kind = getattr(kind, 'value', str(kind))
            if kind != 'Document' or str(getattr(event, 'frame_id', '')) != self.frame:
                return
            with self.lock:
                if len(self.main_requests) >= 16 and event.request_id not in self.main_requests:
                    self.truncated += 1
                    return
                self.main_requests.add(event.request_id)
                previous = getattr(event, 'redirect_response', None)
                if previous is not None:
                    status = previous.status
                    if isinstance(status, bool) or not isinstance(status, (int, float)) or status != int(status) or not 300 <= status <= 399:
                        self.errors += 1
                        return
                    self._append(self.redirects, {'http_status': int(status), 'from': safe_url(previous.url),
                                                  'to': safe_url(event.request.url), 'next_method_is_get': event.request.method == 'GET'})
        except Exception:
            with self.lock:
                self.errors += 1

    def response(self, event):
        try:
            kind = getattr(event, 'type_', None)
            kind = getattr(kind, 'value', str(kind))
            if kind != 'Document':
                return
            with self.lock:
                if str(getattr(event, 'frame_id', '')) != self.frame and event.request_id not in self.main_requests:
                    return
                status = event.response.status
                if isinstance(status, bool) or not isinstance(status, (int, float)) or status != int(status) or not 100 <= status <= 599:
                    self.errors += 1
                    return
                self._append(self.documents, {'http_status': int(status), **safe_url(event.response.url),
                                               'from_service_worker': getattr(event.response, 'from_service_worker', False) is True})
        except Exception:
            with self.lock:
                self.errors += 1

    def snapshot(self):
        with self.lock:
            return {'main_document_responses': list(self.documents), 'main_document_redirects': list(self.redirects),
                    'callback_error_count': self.errors, 'truncated_event_count': self.truncated,
                    'main_frame_scope_confirmed': self.frame is not None}


class _ObservedDriver:
    def __init__(self, driver, capture):
        self._driver, self._capture = driver, capture

    def __getattr__(self, name):
        return getattr(self._driver, name)

    def start_devtools(self):
        devtools, connection = self._driver.start_devtools()
        frame = self._driver.execute_cdp_cmd('Page.getFrameTree', {})['frameTree']['frame']['id']
        if not isinstance(frame, str) or not frame:
            raise core.CheckFailure('MAIN_FRAME_ID_UNAVAILABLE')
        self._capture.frame = frame
        connection.add_callback(devtools.network.RequestWillBeSent, self._capture.request)
        connection.add_callback(devtools.network.ResponseReceived, self._capture.response)
        return devtools, connection


def diagnostic_report(raw, capture):
    trace = capture.snapshot()
    info = (raw.get('dom') or {}).get('login_probe') or {}
    last = trace['main_document_responses'][-1] if trace['main_document_responses'] else {}
    dispatch = raw.get('read_single_post_dispatch') or {}
    single = raw.get('read_single') or {}
    guard = single.get('dispatch') or {}
    actual = {}
    for name, source, key in (
            ('helper_invocations', single, 'helper_invocation_count'),
            ('continue_attempts', dispatch, 'continue_commands_attempted'),
            ('continue_acknowledgments', dispatch, 'continue_commands_acknowledged'),
            ('correlated_responses', dispatch, 'network_responses_correlated')):
        value = source.get(key)
        actual[name] = value if type(value) is int and value >= 0 else None
    for name, source, key in (('ever_armed', guard, 'ever_armed'),
                              ('budget_consumed', guard, 'one_shot_budget_consumed'),
                              ('execution_unknown', dispatch, 'execution_unknown')):
        value = source.get(key)
        actual[name] = value if type(value) is bool else None
    count = actual['continue_attempts']
    complete = all(value is not None for value in actual.values())
    violated = any(value not in (None, False, 0) for value in actual.values())
    shape = (info.get('data_login_attribute_present') is True and info.get('login_box_visible') is True
             and info.get('username_visible_count') == 1 and info.get('password_visible_count') == 1
             and info.get('login_button_visible_count') == 1)
    if violated:
        status = 'GET_ONLY_INVARIANT_VIOLATION'
    elif last.get('http_status') == 404:
        status = ('LOGIN_DOCUMENT_HTTP_404' if last.get('path_class') == 'ADMIN2_LOGIN'
                  else 'LOGIN_GET_DESTINATION_HTTP_404')
    elif last.get('http_status') == 200 and info.get('path_class') == 'ADMIN2_LOGIN' and shape:
        status = 'LOGIN_FORM_OBSERVED_GET_ONLY'
    elif last.get('http_status') == 200 and info.get('path_class') == 'ADMIN2_LOGIN':
        status = 'LOGIN_PAGE_HTTP200_CONTROLS_NOT_CONFIRMED'
    elif last:
        status = 'LOGIN_GET_DESTINATION_OBSERVED'
    else:
        status = 'LOGIN_GET_DOCUMENT_UNCONFIRMED'
    cleanup = raw.get('cleanup') or {}
    network = raw.get('network_summary') or raw.get('baseline_network_summary') or {}
    clean = (cleanup.get('owned_process_exit_confirmed') is True and cleanup.get('owned_process_termination_attempted') is False)
    failed_guard = bool(network.get('active_error_count') or network.get('closing_error_count'))
    completed = bool(last and complete and not violated and clean and not failed_guard and not trace['callback_error_count'] and not trace['truncated_event_count'])
    stop = raw.get('status')
    stop = stop if isinstance(stop, str) and re.fullmatch(r'[A-Z][A-Z0-9_]{0,90}', stop) else 'UNAVAILABLE'
    if stop == 'AUTH_REQUIRED':
        stop = 'LOGIN_PAGE_OR_CONTROLS_OBSERVED'
    if failed_guard or trace['callback_error_count'] or trace['truncated_event_count']:
        status = 'GET_ONLY_DIAGNOSTIC_INCOMPLETE'
    if cleanup and not clean:
        status = 'GET_ONLY_CLEANUP_NOT_NORMAL'
    if violated:
        status = 'GET_ONLY_INVARIANT_VIOLATION'
    return {'schema': 'viksale-ap002-login-get-only/v1', 'mode': MODE,
            'requested_url': LOGIN_URL, 'maximum_non_get_dispatches': 0, 'non_get_dispatches': count,
            'automatic_authentication_actions': 0, 'manual_authentication_allowance': 0,
            'positive_read_allowance_in_this_probe': 0, 'status': status,
            'actual_core_dispatch_observations': actual,
            'zero_dispatch_invariant_evidence_complete': complete,
            'zero_dispatch_invariant_confirmed': complete and not violated,
            'diagnostic_observation_completed': completed, 'poll_exit_condition': stop,
            'frozen_core_sha256': CORE_SHA256, 'source_evidence': raw.get('source_evidence'),
            'started_at_utc': raw.get('started_at_utc'), 'finished_at_utc': raw.get('finished_at_utc'),
            'navigation_attempted': raw.get('navigation_attempted') is True,
            'non_get_guard_installed_before_navigation': raw.get('non_get_guard_installed_before_navigation') is True,
            'login_controls_shape_observed': shape, 'page': info, 'document_navigation': trace,
            'network_summary': network, 'cleanup': cleanup,
            'notify404_cause': 'UNKNOWN', 'session_authenticated': 'NOT_ESTABLISHED',
            'password_validity': 'NOT_TESTED', 'field_values_read': False, 'csrf_values_read': False,
            'raw_data_exports': 0, 'full_ap002_acceptance': False,
            'limits': ['HTTP200 login controls show available UI. Pinned login.php has no explicit redirect/check of an already authenticated session, so FORM200 does not establish session state.',
                       'No input values, credentials, tokens, cookies, raw URL queries, document text or response bodies are exported.',
                       'Pinned login GET assigns session vsd_back and calls csrfToken(); ordinary service side effects are not measured.',
                       'The prior notify404 cause remains unknown. No login, code, resend, reset, positive read or retry is authorized by this probe.']}


_invoked = False


def observe_owned_driver(driver, source_evidence=None, *, owns_driver=False, launch_started_at_utc=None):
    global _invoked
    if _invoked:
        raise core.CheckFailure('DIAGNOSTIC_ALREADY_INVOKED')
    _invoked = True
    capture = _NavigationCapture()
    core.TARGET = LOGIN_URL
    core._SingleReadGuard = _DenyEveryNonGet
    core._run_read_single = _disabled_read
    core.READ_SINGLE_JS = ''
    core.OBSERVER_JS = _PREPARED_OBSERVER_JS
    core._safe_dom = _safe_dom

    def save(name, raw):
        mapping = {'AP002_READ_SINGLE_OWNER_BASELINE.json': 'AP002_LOGIN_GET_ONLY_BASELINE.json',
                   'AP002_READ_SINGLE_OBSERVATION.json': 'AP002_LOGIN_GET_ONLY_OBSERVATION.json'}
        if name not in mapping:
            raise core.CheckFailure('DIAGNOSTIC_ARTIFACT_SCOPE_VIOLATION')
        output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
        output.mkdir(parents=True, exist_ok=True)
        (output / mapping[name]).write_text(json.dumps(diagnostic_report(raw, capture), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    core._write_artifact = save
    result = core.observe_owned_driver(_ObservedDriver(driver, capture), source_evidence,
                                      owns_driver=owns_driver, launch_started_at_utc=launch_started_at_utc)
    return diagnostic_report(result, capture)


if __name__ == '__main__':
    raise SystemExit('Callable GET-only diagnostic. No browser started.')
