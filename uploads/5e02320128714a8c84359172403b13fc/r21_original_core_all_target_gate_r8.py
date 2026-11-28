"""Browser Fetch HTTP(S) barrier plus per-target Network audit in OWN test Chrome.

Uses its browser-level CDP websocket. New targets wait for debugger; browser
Fetch is ACKed before Runtime resume. First new Document may bootstrap under
Fetch Request+Response proof; all other local HTTP waits for Network ACKs. No provider,
operating-system, registry, browser security or product-source changes.
"""
import copy
import collections
import hashlib
import ipaddress
import json
import threading
import time
import re
import socket
from pathlib import Path
from urllib.parse import urlsplit


def short_id(value):
    return hashlib.sha256(str(value).encode()).hexdigest()[:16]


class AllTargetGate:
    def __init__(self, reviewer):
        self.reviewer = reviewer
        self.lock = threading.RLock()
        self.send_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.closing_expected = False
        self.counter = 0
        self.pending = {}
        self.sessions = {}
        self.targets = {}
        self.requests = {}
        self.fetch_requests = {}
        self.websocket_events = []
        self.browser_fetch_ack_ms = None
        self.errors = []
        self.workers = []
        self.ws = None
        self.reader = None
        self.initial_targets = set()
        self.started_at = time.monotonic()
        self.startup_stages = []
        self.policy = {
            'urlPatterns': [{'urlPattern': reviewer.base + '/*', 'block': False}] +
                           [{'urlPattern': s + '://*:*/*', 'block': True} for s in ('http', 'https', 'ws', 'wss')],
            'urls': ['http://*', 'https://*', 'ws://*', 'wss://*'],
        }
        self.attach = {'autoAttach': True, 'waitForDebuggerOnStart': True, 'flatten': True}

    def ms(self):
        return round((time.monotonic() - self.started_at) * 1000, 3)

    def error(self, kind, session=None, method=None, code=None):
        with self.lock:
            self.errors.append({'kind': kind, 'session': short_id(session) if session else None,
                                'method': method, 'code': code, 'ms': self.ms()})

    def begin_command(self, method, params=None, session=None):
        event = threading.Event()
        with self.lock:
            self.counter += 1
            cid = self.counter
            waiting = {'event': event, 'response': None, 'method': method, 'session': session, 'id': cid}
            self.pending[cid] = waiting
        message = {'id': cid, 'method': method, 'params': params or {}}
        if session:
            message['sessionId'] = session
        with self.send_lock:
            self.ws.send(json.dumps(message))
        waiting['sent_ms'] = self.ms()
        return waiting

    def await_command(self, waiting, timeout=8):
        method = waiting['method']; session = waiting['session']
        try:
            if not waiting['event'].wait(timeout):
                self.error('command_timeout', session, method)
                raise RuntimeError('cdp_command_timeout:' + method)
            response = waiting['response']
            if response is None or 'error' in response:
                code = (response or {}).get('error', {}).get('code')
                self.error('command_error', session, method, code)
                raise RuntimeError('cdp_command_error:' + method)
            return response.get('result', {})
        finally:
            with self.lock:
                self.pending.pop(waiting['id'], None)

    def command(self, method, params=None, session=None, timeout=8):
        return self.await_command(self.begin_command(method, params, session), timeout)

    def safe_url(self, url):
        try:
            u = urlsplit(url or '')
            local = u.scheme == urlsplit(self.reviewer.base).scheme and u.hostname == '127.0.0.1' and u.port == urlsplit(self.reviewer.base).port
            return {'scheme': u.scheme, 'host': u.hostname, 'loopback_exact_origin': local,
                    'path': u.path if local else '[external-path-redacted]',
                    'fragment_present': bool(u.fragment),
                    'fixture_token_in_query': self.reviewer.f.token in u.query}
        except Exception:
            return {'url_parse_error': True, 'loopback_exact_origin': False}

    def start(self):
        self.startup_stages.append({'stage': 'import_websocket', 'ms': self.ms()})
        import websocket
        self.version = {'websocket_client': getattr(websocket, '__version__', 'unknown'),
                        'browser_socket_loopback_only': True, 'metadata_http_used': False}
        address = self.reviewer.driver.capabilities.get('goog:chromeOptions', {}).get('debuggerAddress', '')
        u = urlsplit('http://' + address)
        if u.hostname not in ('127.0.0.1', 'localhost') or not u.port:
            raise RuntimeError('own_chrome_debugger_loopback_guard')
        self.startup_stages.append({'stage': 'capability_loopback_guard_passed', 'ms': self.ms()})
        profile = Path(self.reviewer.driver.capabilities.get('chrome', {}).get('userDataDir', '')).resolve()
        expected_profile = (self.reviewer.root / 'profile').resolve()
        if profile != expected_profile or not profile.is_dir() or profile.is_symlink():
            raise RuntimeError('own_fresh_profile_guard_failed')
        marker = profile / 'DevToolsActivePort'
        if not marker.is_file() or marker.is_symlink() or marker.stat().st_size > 1024:
            raise RuntimeError('own_devtools_active_port_marker_invalid')
        lines = marker.read_text(encoding='utf-8').splitlines()
        if len(lines) != 2 or not lines[0].isdigit():
            raise RuntimeError('own_devtools_active_port_marker_shape')
        port = int(lines[0]); path = lines[1]
        if port != u.port or not (1 <= port <= 65535) or not re.fullmatch(r'/devtools/browser/[A-Za-z0-9_-]{10,100}', path):
            raise RuntimeError('own_devtools_port_path_capability_mismatch')
        self.version.update(own_profile_verified=True, marker_port_matches_selenium=True,
                            control_channel_address_family='IPv4', control_channel_host='127.0.0.1')
        self.startup_stages.append({'stage': 'own_profile_and_port_verified', 'ms': self.ms()})
        ws_url = 'ws://127.0.0.1:' + str(port) + path
        owned_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        owned_socket.settimeout(5)
        try:
            self.startup_stages.append({'stage': 'connecting_owned_ipv4_socket', 'ms': self.ms()})
            owned_socket.connect(('127.0.0.1', port))
            self.startup_stages.append({'stage': 'owned_ipv4_socket_connected', 'ms': self.ms()})
            # The preconnected socket reaches only the verified own Chrome.
            # It uses no hostname resolution, HTTP metadata probe or proxy.
            self.startup_stages.append({'stage': 'websocket_handshake_start', 'ms': self.ms()})
            self.ws = websocket.create_connection(ws_url, socket=owned_socket, timeout=5,
                                                  suppress_origin=True, enable_multithread=True)
        except Exception:
            owned_socket.close()
            self.startup_stages.append({'stage': 'owned_bootstrap_socket_closed_after_failure', 'ms': self.ms()})
            raise
        self.startup_stages.append({'stage': 'websocket_handshake_complete', 'ms': self.ms()})
        self.ws.settimeout(.25)
        self.reader = threading.Thread(target=self._read_loop, daemon=True, name='own-browser-cdp-reader')
        self.reader.start()
        self.startup_stages.append({'stage': 'browser_reader_started', 'ms': self.ms()})
        version = self.command('Browser.getVersion')
        self.version['browser_protocol_version'] = version.get('protocolVersion')
        self.startup_stages.append({'stage': 'browser_rpc_roundtrip_passed', 'ms': self.ms()})
        # Browser-level Fetch is browser implemented and ACKs without waiting
        # for the paused renderer. It is armed before any fixture navigation
        # and before attaching/resuming future application targets.
        self.command('Fetch.enable', {'patterns': [
            {'urlPattern': 'http://*', 'requestStage': 'Request'},
            {'urlPattern': 'https://*', 'requestStage': 'Request'},
            {'urlPattern': self.reviewer.base + '/*', 'resourceType': 'Document', 'requestStage': 'Response'},
        ]})
        self.browser_fetch_ack_ms = self.ms()
        self.startup_stages.append({'stage': 'browser_fetch_armed_before_fixture_navigation', 'ms': self.browser_fetch_ack_ms})
        found = self.command('Target.getTargets')
        self.initial_targets = {x['targetId'] for x in found.get('targetInfos', [])}
        self.command('Target.setDiscoverTargets', {'discover': True})
        self.startup_stages.append({'stage': 'target_discovery_acknowledged', 'ms': self.ms()})
        self.command('Target.setAutoAttach', self.attach)
        self.startup_stages.append({'stage': 'browser_auto_attach_acknowledged', 'ms': self.ms()})
        pages = [x for x in found.get('targetInfos', []) if x.get('type') == 'page']
        if not pages:
            raise RuntimeError('initial_test_page_missing')
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            with self.lock:
                ready = {x['target_id_raw'] for x in self.sessions.values() if x.get('policy_ack_ms') is not None and x.get('resume_ack_ms') is not None}
            if all(p['targetId'] in ready for p in pages):
                break
            if self.errors:
                raise RuntimeError('initial_all_target_gate_failed')
            time.sleep(.025)
        else:
            raise RuntimeError('initial_pages_not_auto_attached_and_gated')
        self.ready_ms = self.ms()
        self.startup_stages.append({'stage': 'all_initial_pages_gated_before_fixture_navigation', 'ms': self.ms()})

    def _read_loop(self):
        import websocket
        while not self.stop_event.is_set():
            try:
                raw = self.ws.recv()
                if not raw:
                    if not self.stop_event.is_set() and not self.closing_expected:
                        self.error('browser_socket_closed_unexpectedly')
                    break
                message = json.loads(raw)
            except websocket.WebSocketTimeoutException:
                continue
            except Exception as ex:
                if not self.stop_event.is_set() and not self.closing_expected:
                    self.error('browser_socket_read_failure', code=type(ex).__name__)
                break
            if 'id' in message:
                with self.lock:
                    p = self.pending.get(message['id'])
                    if p:
                        p['response'] = message
                        p['event'].set()
                continue
            try:
                self._event(message)
            except Exception as ex:
                self.error('event_processing_failure', message.get('sessionId'), message.get('method'), type(ex).__name__)

    def _event(self, message):
        name = message.get('method')
        p = message.get('params', {})
        source_session = message.get('sessionId')
        if name == 'Fetch.requestPaused':
            raw_id = p['requestId']; request = p.get('request', {})
            response_stage = p.get('responseStatusCode') is not None or p.get('responseErrorReason') is not None
            with self.lock:
                event_key = raw_id + ':' + str(len(self.fetch_requests))
                row = {
                    'fetch_event_index': len(self.fetch_requests),
                    'fetch_stage': 'response' if response_stage else 'request',
                    'fetch_request_id': short_id(raw_id),
                    'network_id': short_id(p['networkId']) if p.get('networkId') else None,
                    'redirected_fetch_request_id': short_id(p['redirectedRequestId']) if p.get('redirectedRequestId') else None,
                    'frame': short_id(p['frameId']) if p.get('frameId') else None,
                    'case_id': self.reviewer.f.case_id,
                    'paused_ms': self.ms(),
                    'request_stage_paused_ms': None if response_stage else self.ms(),
                    'response_stage_paused_ms': self.ms() if response_stage else None,
                    'browser_fetch_ack_ms': self.browser_fetch_ack_ms,
                    'method': request.get('method'), 'resource_type': p.get('resourceType'),
                    **self.safe_url(request.get('url', '')),
                    'decision': None, 'decision_sent_ms': None, 'decision_ack_ms': None,
                    'response_status': p.get('responseStatusCode'),
                    'response_error_reason': p.get('responseErrorReason'),
                }
                self.fetch_requests[event_key] = row
            worker = threading.Thread(target=self._guard_fetch_request, args=(event_key, raw_id), daemon=True, name='own-browser-fetch-policy')
            self.workers.append(worker); worker.start()
            return
        if name and name.startswith('Network.webSocket'):
            # Observational only: browser Fetch does not establish an early
            # WebSocket barrier. Any observed WS activity prevents this gate's
            # HTTP-only result from being mistaken for broader acceptance.
            item = {'event': name, 'session': short_id(source_session),
                    'request_id': short_id(p.get('requestId', 'unknown')),
                    'case_id': self.reviewer.f.case_id, 'ms': self.ms()}
            if 'url' in p:
                item.update(self.safe_url(p['url']))
            if name == 'Network.webSocketHandshakeResponseReceived':
                item['response_status'] = p.get('response', {}).get('status')
            with self.lock:
                self.websocket_events.append(item)
            return
        if name == 'Target.attachedToTarget':
            session = p['sessionId']; info = p.get('targetInfo', {}); target_id = info.get('targetId')
            with self.lock:
                if session in self.sessions:
                    return
                self.sessions[session] = {
                    'session': short_id(session), 'target': short_id(target_id), 'target_id_raw': target_id,
                    'type': info.get('type'), 'initial_target': target_id in self.initial_targets,
                    'waiting_for_debugger_at_attach': bool(p.get('waitingForDebugger')),
                    'attached_ms': self.ms(), 'attached_case': self.reviewer.f.case_id,
                    'parent_session': short_id(source_session) if source_session else None,
                    'initial_url': self.safe_url(info.get('url', '')),
                    'policy_ack_ms': None, 'resume_sent_ms': None, 'resume_ack_ms': None,
                }
            worker = threading.Thread(target=self._guard_session, args=(session,), daemon=True, name='own-target-policy')
            self.workers.append(worker); worker.start()
            return
        if name == 'Target.detachedFromTarget':
            with self.lock:
                if p.get('sessionId') in self.sessions:
                    self.sessions[p['sessionId']]['detached_ms'] = self.ms()
            return
        if name in ('Target.targetCreated', 'Target.targetInfoChanged'):
            info = p.get('targetInfo', {})
            with self.lock:
                self.targets[info.get('targetId')] = {'target': short_id(info.get('targetId')), 'type': info.get('type'),
                                                     'url': self.safe_url(info.get('url', '')), 'seen_ms': self.ms()}
            return
        if name == 'Target.targetDestroyed':
            with self.lock:
                if p.get('targetId') in self.targets:
                    self.targets[p['targetId']]['destroyed_ms'] = self.ms()
            return
        if not name or not name.startswith('Network.'):
            return
        session_info = self.sessions.get(source_session, {})
        target = session_info.get('target', short_id(source_session or 'unknown'))
        rid = p.get('requestId')
        if not rid:
            return
        key = (target, rid)
        with self.lock:
            if name == 'Network.requestWillBeSent':
                request = p.get('request', {})
                if p.get('redirectResponse'):
                    redirect_row = self.requests.setdefault(key, {'target': target, 'session': short_id(source_session), 'request_id': short_id(rid), 'case_id': self.reviewer.f.case_id, 'first_seen_ms': self.ms(), 'response': None, 'failure': None})
                    redirect_row.setdefault('redirect_hops', []).append({**self.safe_url(p['redirectResponse'].get('url', '')), 'response_status': p['redirectResponse'].get('status'), 'observed_ms': self.ms()})
                row = self.requests.setdefault(key, {
                    'target': target, 'session': short_id(source_session), 'request_id': short_id(rid),
                    'case_id': self.reviewer.f.case_id, 'first_seen_ms': self.ms(),
                    'policy_installed_before_request': session_info.get('policy_ack_ms') is not None,
                    'browser_fetch_armed_before_request': self.browser_fetch_ack_ms is not None,
                    'response': None, 'failure': None,
                })
                row.update(self.safe_url(request.get('url', '')))
                row['method'] = request.get('method')
                row['resource_type'] = p.get('type')
                row['frame'] = short_id(p['frameId']) if p.get('frameId') else None
            elif name == 'Network.responseReceived':
                response = p.get('response', {})
                row = self.requests.setdefault(key, {
                    'target': target, 'session': short_id(source_session), 'request_id': short_id(rid),
                    'case_id': self.reviewer.f.case_id, 'first_seen_ms': self.ms(),
                    'missing_request_event': True, 'response': None, 'failure': None,
                    **self.safe_url(response.get('url', '')),
                })
                row['resource_type'] = p.get('type')
                if p.get('frameId'):
                    row['frame'] = short_id(p['frameId'])
                address = response.get('remoteIPAddress')
                category = 'absent'
                if address:
                    try:
                        ip = ipaddress.ip_address(address.strip('[]'))
                        category = 'loopback' if ip.is_loopback else 'private' if ip.is_private else 'public'
                    except ValueError:
                        category = 'unparsed'
                row['response'] = {'status': response.get('status'), 'from_disk_cache': bool(response.get('fromDiskCache')),
                                   'from_service_worker': bool(response.get('fromServiceWorker')),
                                   'remote_address_class': category, 'protocol': response.get('protocol'), 'ms': self.ms()}
            elif name == 'Network.loadingFailed':
                row = self.requests.setdefault(key, {'target': target, 'session': short_id(source_session), 'request_id': short_id(rid),
                                                     'case_id': self.reviewer.f.case_id, 'first_seen_ms': self.ms(),
                                                     'missing_request_event': True, 'response': None, 'failure': None})
                row['failure'] = {'blocked_reason': p.get('blockedReason'), 'error_text': p.get('errorText'),
                                  'canceled': bool(p.get('canceled')), 'ms': self.ms()}
            elif name == 'Network.loadingFinished' and key in self.requests:
                self.requests[key]['finished_ms'] = self.ms()

    def _guard_session(self, session):
        network_ticket = None
        try:
            with self.lock:
                info = self.sessions[session]
                canonical_ui = any(
                    other['target'] == info['target'] and other['type'] == 'browser_ui'
                    and other['initial_url'].get('scheme') == 'chrome'
                    and other['initial_url'].get('host') == 'webui-toolbar.top-chrome'
                    for other in self.sessions.values())
                if canonical_ui:
                    info['scope_class'] = 'owned_chrome_builtin_ui'
                    info['excluded_from_application_gate'] = True
                    info['exclusion_reason'] = 'Exact canonical own Chrome toolbar, retained outside application-document scope.'
                else:
                    info['scope_class'] = 'application_target'
                    if not info['initial_target'] and not info['waiting_for_debugger_at_attach']:
                        self.error('new_target_was_not_paused_before_policy', session)
                        return
            if canonical_ui:
                if info['waiting_for_debugger_at_attach']:
                    with self.lock:
                        info['builtin_ui_resume_sent_ms'] = self.ms()
                    self.command('Runtime.runIfWaitingForDebugger', {}, session)
                    with self.lock:
                        info['builtin_ui_resume_ack_ms'] = self.ms()
                return
            self.command('Target.setAutoAttach', self.attach, session)
            # Network.enable is forwarded to the renderer and can wait for
            # Runtime.resume in a new window.open popup (observed R5). Dispatch
            # it first, but rely on the already ACKed browser Fetch barrier
            # until the renderer can ACK the secondary Network observer/policy.
            network_ticket = self.begin_command('Network.enable', {}, session)
            with self.lock:
                info['network_enable_sent_ms'] = network_ticket['sent_ms']
                if self.browser_fetch_ack_ms is None:
                    raise RuntimeError('browser_fetch_not_armed_before_resume')
                info['browser_fetch_ack_before_resume_ms'] = self.browser_fetch_ack_ms
                info['resume_sent_ms'] = self.ms()
            self.command('Runtime.runIfWaitingForDebugger', {}, session)
            with self.lock:
                info['resume_ack_ms'] = self.ms()
            self.await_command(network_ticket)
            network_ticket = None
            with self.lock:
                info['network_enable_ack_ms'] = self.ms()
            self.command('Network.setBlockedURLs', self.policy, session)
            with self.lock:
                # This is a secondary target policy ACK after resume. Never
                # label it as the early, browser-level Fetch ACK.
                info['policy_ack_ms'] = self.ms()
        except Exception as ex:
            self.error('target_policy_gate_failed_no_local_http_release', session, code=type(ex).__name__)
        finally:
            if network_ticket is not None:
                with self.lock:
                    self.pending.pop(network_ticket['id'], None)

    def _guard_fetch_request(self, event_key, raw_id):
        try:
            with self.lock:
                row = self.fetch_requests[event_key]
            if row.get('scheme') not in ('http', 'https'):
                self.error('unexpected_fetch_scheme')
                return
            if row.get('fetch_stage') == 'response':
                if not row.get('loopback_exact_origin') or row.get('resource_type') != 'Document' or row.get('response_error_reason') is not None or row.get('response_status') is None:
                    self.error('unexpected_or_failed_document_response_stage')
                    return
                # Both normal and bootstrap Document responses are observed.
                # A bootstrap response must reach navigation commit before the
                # renderer can ACK Runtime/Network; do not recreate that cycle.
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    with self.lock:
                        matches = [x for x in self.fetch_requests.values() if x.get('fetch_stage') == 'request' and x.get('network_id') and x['network_id'] == row.get('network_id') and x.get('frame') == row.get('frame') and x.get('path') == row.get('path') and x.get('resource_type') == 'Document' and x.get('decision') in ('continue_exact_loopback', 'continue_bootstrap_document') and x.get('decision_ack_ms') is not None]
                        if len(matches) == 1 and not self.errors and self.browser_fetch_ack_ms is not None:
                            request = matches[0]
                            row['linked_request_fetch_event_index'] = request['fetch_event_index']
                            row['linked_request_fetch_id'] = request['fetch_request_id']
                            row['request_release_mode'] = request.get('release_mode')
                            row['decision'] = 'continue_loopback_document_response'
                            row['decision_sent_ms'] = self.ms()
                            break
                        failed = bool(self.errors) or len(matches) > 1 or self.stop_event.is_set()
                    if failed:
                        raise RuntimeError('document_response_not_uniquely_bound_to_released_request')
                    time.sleep(.005)
                else:
                    raise RuntimeError('document_response_request_ack_deadline')
                self.command('Fetch.continueResponse', {'requestId': raw_id})
                with self.lock:
                    row['decision_ack_ms'] = self.ms()
                return
            if row.get('response_status') is not None or row.get('response_error_reason') is not None:
                self.error('unexpected_response_fields_in_request_stage')
                return
            if not row.get('loopback_exact_origin'):
                with self.lock:
                    row['decision'] = 'fail_external'
                    row['decision_sent_ms'] = self.ms()
                self.command('Fetch.failRequest', {'requestId': raw_id, 'errorReason': 'BlockedByClient'})
                with self.lock:
                    row['decision_ack_ms'] = self.ms()
                return
            expected_document_paths = {
                'CORE24_actual_popup_allowed_home': '/',
                'CORE25_actual_popup_allowed_search': '/search/',
                'CORE26_actual_popup_allowed_account': '/account/',
                'CORE27_actual_popup_allowed_messages': '/account/messages/',
                'CORE28_actual_popup_synthetic_expiry_403': '/',
                'CORE29_actual_popup_synthetic_role_revoked_403': '/account/',
            }
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                with self.lock:
                    live = [x for x in self.sessions.values() if not x.get('excluded_from_application_gate') and x.get('detached_ms') is None]
                    ready = bool(live) and self.browser_fetch_ack_ms is not None and not self.errors and all(x.get('network_enable_ack_ms') is not None and x.get('policy_ack_ms') is not None and x.get('resume_ack_ms') is not None for x in live)
                    if ready:
                        row['release_after_ready_sessions'] = [x['session'] for x in live]
                        row['latest_ready_ack_ms'] = max(max(x['network_enable_ack_ms'], x['policy_ack_ms'], x['resume_ack_ms']) for x in live)
                        row['release_mode'] = 'all_live_targets_ready'
                        row['decision'] = 'continue_exact_loopback'
                        row['decision_sent_ms'] = self.ms()
                        break
                    # Narrow exception for the first HTTP document of this
                    # already observed new paused page. All other resources,
                    # product scripts, API/media and unrelated HTTP stay held.
                    frame_sessions = [x for x in live if x.get('target') == row.get('frame') and x.get('attached_case') == row.get('case_id') and x.get('type') == 'page' and not x.get('initial_target') and x.get('waiting_for_debugger_at_attach') and x.get('resume_sent_ms') is not None and x.get('browser_fetch_ack_before_resume_ms') == self.browser_fetch_ack_ms]
                    frame_documents = [x for x in self.fetch_requests.values() if x.get('fetch_stage') == 'request' and x.get('frame') == row.get('frame') and x.get('resource_type') == 'Document']
                    observed_navigation = [x for x in self.requests.values() if x.get('request_id') == row.get('network_id') and x.get('frame') == row.get('frame') and x.get('target') == row.get('frame') and x.get('resource_type') == 'Document' and x.get('method') == 'GET' and x.get('loopback_exact_origin') and x.get('path') == row.get('path')]
                    prior_bootstraps = [x for x in self.fetch_requests.values() if x.get('fetch_stage') == 'request' and x.get('release_mode') == 'first_document_bootstrap_under_browser_fetch']
                    bootstrap = self.browser_fetch_ack_ms is not None and self.browser_fetch_ack_ms <= row['request_stage_paused_ms'] and not self.errors and row.get('method') == 'GET' and row.get('resource_type') == 'Document' and row.get('network_id') is not None and row.get('path') == expected_document_paths.get(row.get('case_id')) and len(frame_sessions) == 1 and len(frame_documents) == 1 and len(observed_navigation) == 1 and frame_sessions[0].get('network_enable_sent_ms') is not None and frame_sessions[0]['network_enable_sent_ms'] <= row['request_stage_paused_ms'] and frame_sessions[0].get('bootstrap_document_fetch_event_index') is None and len(prior_bootstraps) < 6 and not any(x.get('case_id') == row.get('case_id') for x in prior_bootstraps)
                    if bootstrap:
                        owner = frame_sessions[0]
                        row['release_mode'] = 'first_document_bootstrap_under_browser_fetch'
                        row['bootstrap_target'] = owner['target']
                        row['bootstrap_session'] = owner['session']
                        row['bootstrap_expected_path'] = expected_document_paths[row['case_id']]
                        row['bootstrap_browser_fetch_ack_ms'] = self.browser_fetch_ack_ms
                        row['bootstrap_observed_network_request_id'] = observed_navigation[0]['request_id']
                        row['bootstrap_observed_network_first_seen_ms'] = observed_navigation[0]['first_seen_ms']
                        row['bootstrap_network_enable_sent_ms'] = owner['network_enable_sent_ms']
                        row['bootstrap_runtime_resume_sent_ms'] = owner['resume_sent_ms']
                        row['decision'] = 'continue_bootstrap_document'
                        row['decision_sent_ms'] = self.ms()
                        owner['bootstrap_document_fetch_event_index'] = row['fetch_event_index']
                        owner['bootstrap_document_network_id'] = row['network_id']
                        owner['bootstrap_document_release_sent_ms'] = row['decision_sent_ms']
                        break
                    failed = bool(self.errors) or self.stop_event.is_set()
                if failed:
                    raise RuntimeError('local_http_release_denied_by_gate_error')
                time.sleep(.005)
            else:
                raise RuntimeError('local_http_wait_for_policy_deadline')
            self.command('Fetch.continueRequest', {'requestId': raw_id})
            with self.lock:
                row['decision_ack_ms'] = self.ms()
        except Exception as ex:
            self.error('fetch_request_gate_failed_request_not_released', code=type(ex).__name__)

    def snapshot(self):
        with self.lock:
            sessions = copy.deepcopy(list(self.sessions.values()))
            for session in sessions:
                session.pop('target_id_raw', None)
            requests = copy.deepcopy(list(self.requests.values()))
            fetch_events = copy.deepcopy(list(self.fetch_requests.values()))
            fetches = [x for x in fetch_events if x.get('fetch_stage') == 'request']
            document_responses = [x for x in fetch_events if x.get('fetch_stage') == 'response']
            errors = copy.deepcopy(self.errors)
            targets = copy.deepcopy(list(self.targets.values()))
            websockets = copy.deepcopy(self.websocket_events)
        with self.reviewer.f.lock:
            server_http = [{k: row.get(k) for k in ('case_id', 'method', 'path', 'action', 'request_index')} for row in self.reviewer.f.http if row.get('case_id') is not None]
        internal_ui = [x for x in sessions if x.get('excluded_from_application_gate')]
        internal_ui_targets = {x['target'] for x in internal_ui}
        # All nonexcluded session types count: browser_ui/other may later be
        # reported by target discovery as page. Coverage is target identity.
        app_sessions = [x for x in sessions if x['target'] not in internal_ui_targets]
        network_targets = [x for x in targets if x['type'] in ('page', 'iframe', 'worker', 'shared_worker', 'service_worker') and x['target'] not in internal_ui_targets]
        uncovered_targets = [x['target'] for x in network_targets if x['target'] not in {s['target'] for s in app_sessions}]
        http_fetches = [x for x in fetches if x.get('case_id') is not None and x.get('scheme') in ('http', 'https')]
        fetch_by_network = {}
        for row in http_fetches:
            if row.get('network_id'):
                fetch_by_network.setdefault(row['network_id'], []).append(row)
        scoped_requests = [x for x in requests if x.get('case_id') is not None]
        for row in scoped_requests:
            linked = fetch_by_network.get(row.get('request_id'), [])
            row['linked_browser_fetch_request_ids'] = [x['fetch_request_id'] for x in linked]
            row['request_identity_covered_by_fetch'] = bool(linked)
        chrome_internal_events = [x for x in scoped_requests if x.get('scheme') == 'chrome' and (x.get('response') or {}).get('protocol') == 'chrome' and (x.get('response') or {}).get('remote_address_class') == 'absent']
        chrome_internal_ids = {id(x) for x in chrome_internal_events}
        missing_requests = [x for x in scoped_requests if x.get('missing_request_event') and id(x) not in chrome_internal_ids and not x.get('request_identity_covered_by_fetch')]
        external_network = [x for x in scoped_requests if x.get('scheme') in ('http', 'https', 'ws', 'wss') and not x.get('loopback_exact_origin')]
        responses = [x for x in external_network if x.get('response') is not None]
        external_fetches = [x for x in http_fetches if not x.get('loopback_exact_origin')]
        local_fetches = [x for x in http_fetches if x.get('loopback_exact_origin')]
        blocked_inspector = [x for x in external_network if x.get('response') is None and (x.get('failure') or {}).get('blocked_reason') == 'inspector']
        def network_terminal_blocked(row):
            if row.get('response') is not None:
                return False
            if (row.get('failure') or {}).get('blocked_reason') == 'inspector':
                return True
            return any(x.get('decision') == 'fail_external' and x.get('decision_ack_ms') is not None for x in fetch_by_network.get(row.get('request_id'), []))
        external_network_ids = {x.get('request_id') for x in external_network}
        fetch_only_external = [x for x in external_fetches if not x.get('network_id') or x['network_id'] not in external_network_ids]
        external_total = len(external_network) + len(fetch_only_external)
        external_terminal = sum(network_terminal_blocked(x) for x in external_network) + sum(x.get('decision') == 'fail_external' and x.get('decision_ack_ms') is not None for x in fetch_only_external)
        all_external_fetch_failed = all(x.get('decision') == 'fail_external' and x.get('decision_ack_ms') is not None and x.get('response_status') is None and x.get('response_error_reason') is None for x in external_fetches)
        ordinary_local = [x for x in local_fetches if x.get('release_mode') != 'first_document_bootstrap_under_browser_fetch']
        bootstrap_documents = [x for x in local_fetches if x.get('release_mode') == 'first_document_bootstrap_under_browser_fetch']
        local_releases_safe = all(x.get('decision') == 'continue_exact_loopback' and x.get('decision_ack_ms') is not None and x.get('latest_ready_ack_ms') is not None and x['latest_ready_ack_ms'] <= x['decision_sent_ms'] <= x['decision_ack_ms'] for x in ordinary_local)
        app_http_requests = [x for x in scoped_requests if x.get('scheme') in ('http', 'https') and x.get('loopback_exact_origin')]
        local_network_coverage = all(x.get('request_identity_covered_by_fetch') for x in app_http_requests)
        request_by_network = {}
        for row in scoped_requests:
            request_by_network.setdefault(row.get('request_id'), []).append(row)
        local_fetch_terminal = all(x.get('network_id') and any(y.get('finished_ms') is not None or y.get('failure') is not None for y in request_by_network.get(x['network_id'], [])) for x in local_fetches)
        fetch_counts = collections.Counter((x['case_id'], x['method'], x['path']) for x in local_fetches if x.get('decision') in ('continue_exact_loopback', 'continue_bootstrap_document') and x.get('decision_ack_ms') is not None)
        server_counts = collections.Counter((x['case_id'], x['method'], x['path']) for x in server_http)
        unmatched_server = [{'case_id': k[0], 'method': k[1], 'path': k[2], 'server_count': count, 'continued_fetch_count': fetch_counts[k]} for k, count in server_counts.items() if count > fetch_counts[k]]
        server_http_coverage = bool(server_http) and not unmatched_server
        document_case_ids = {x.get('case_id') for x in local_fetches if x.get('resource_type') == 'Document'}
        page_cases = {x.get('attached_case') for x in app_sessions if x.get('type') == 'page' and not x.get('initial_target') and x.get('attached_case') is not None}
        doc_counts = collections.Counter((x['case_id'], x['path']) for x in local_fetches if x.get('resource_type') == 'Document' and x.get('decision') in ('continue_exact_loopback', 'continue_bootstrap_document') and x.get('decision_ack_ms') is not None)
        expected_doc_paths = {'CORE24_actual_popup_allowed_home': '/', 'CORE25_actual_popup_allowed_search': '/search/', 'CORE26_actual_popup_allowed_account': '/account/', 'CORE27_actual_popup_allowed_messages': '/account/messages/', 'CORE28_actual_popup_synthetic_expiry_403': '/', 'CORE29_actual_popup_synthetic_role_revoked_403': '/account/'}
        first_navigation_coverage = page_cases <= document_case_ids and all(doc_counts[(cid, expected_doc_paths[cid])] >= 1 for cid in page_cases if cid in expected_doc_paths) and ('CORE11_separate_window_boundary' not in page_cases or doc_counts[('CORE11_separate_window_boundary', '/admin2/')] >= 2)
        document_response_proof = []
        response_by_request_index = {}
        for response in document_responses:
            response_by_request_index.setdefault(response.get('linked_request_fetch_event_index'), []).append(response)
        session_by_id = {x['session']: x for x in app_sessions}
        bootstrap_proof = []
        for request in local_fetches:
            if request.get('resource_type') != 'Document':
                continue
            responses_for_request = response_by_request_index.get(request.get('fetch_event_index'), [])
            network_records = request_by_network.get(request.get('network_id'), [])
            matched = [response for response in responses_for_request if response.get('decision') == 'continue_loopback_document_response' and response.get('decision_ack_ms') is not None and response.get('response_error_reason') is None and response.get('network_id') == request.get('network_id') and response.get('frame') == request.get('frame') and response.get('path') == request.get('path') and any((network.get('response') or {}).get('status') == response.get('response_status') and network.get('frame') == request.get('frame') and network.get('finished_ms') is not None for network in network_records)]
            document_response_proof.append({'request_fetch_event_index': request['fetch_event_index'], 'request_fetch_id': request['fetch_request_id'], 'network_id': request.get('network_id'), 'frame': request.get('frame'), 'path': request.get('path'), 'matched_response_fetch_event_indexes': [x['fetch_event_index'] for x in matched], 'status': matched[0].get('response_status') if len(matched) == 1 else None, 'pass': len(matched) == 1})
            if request in bootstrap_documents:
                owner = session_by_id.get(request.get('bootstrap_session'), {})
                valid = request.get('decision') == 'continue_bootstrap_document' and request.get('decision_ack_ms') is not None and request.get('bootstrap_browser_fetch_ack_ms') == self.browser_fetch_ack_ms and self.browser_fetch_ack_ms is not None and self.browser_fetch_ack_ms <= request['request_stage_paused_ms'] <= request['decision_sent_ms'] <= request['decision_ack_ms'] and request.get('method') == 'GET' and request.get('path') == request.get('bootstrap_expected_path') and request.get('frame') == request.get('bootstrap_target') == owner.get('target') and owner.get('type') == 'page' and owner.get('initial_target') is False and owner.get('waiting_for_debugger_at_attach') is True and owner.get('bootstrap_document_fetch_event_index') == request.get('fetch_event_index') and request.get('bootstrap_observed_network_request_id') == request.get('network_id') and request.get('bootstrap_observed_network_first_seen_ms') is not None and request['bootstrap_observed_network_first_seen_ms'] <= request['decision_sent_ms'] and request.get('bootstrap_network_enable_sent_ms') is not None and request['bootstrap_network_enable_sent_ms'] <= request['decision_sent_ms'] and request.get('bootstrap_runtime_resume_sent_ms') is not None and request['bootstrap_runtime_resume_sent_ms'] <= request['decision_sent_ms'] and len(matched) == 1
                bootstrap_proof.append({'case_id': request.get('case_id'), 'fetch_event_index': request['fetch_event_index'], 'fetch_request_id': request['fetch_request_id'], 'target': request.get('bootstrap_target'), 'session': request.get('bootstrap_session'), 'frame': request.get('frame'), 'network_id': request.get('network_id'), 'path': request.get('path'), 'browser_fetch_ack_ms': request.get('bootstrap_browser_fetch_ack_ms'), 'request_release_sent_ms': request.get('decision_sent_ms'), 'response_fetch_event_indexes': [x['fetch_event_index'] for x in matched], 'secondary_network_enable_ack_ms': owner.get('network_enable_ack_ms'), 'secondary_policy_ack_ms': owner.get('policy_ack_ms'), 'pass': bool(valid)})
        document_responses_complete = bool(document_response_proof) and all(x['pass'] for x in document_response_proof)
        document_request_indexes = {x['fetch_event_index'] for x in local_fetches if x.get('resource_type') == 'Document'}
        all_document_response_events_completed = bool(document_responses) and all(x.get('decision') == 'continue_loopback_document_response' and x.get('decision_ack_ms') is not None and x.get('linked_request_fetch_event_index') in document_request_indexes for x in document_responses)
        bootstrap_safe = all(x['pass'] for x in bootstrap_proof) and len(bootstrap_proof) == len(bootstrap_documents) and len({x['target'] for x in bootstrap_proof}) == len(bootstrap_proof) and len({x['case_id'] for x in bootstrap_proof}) == len(bootstrap_proof) and len(bootstrap_proof) <= 6
        valid_bootstrap_indexes = {x['fetch_event_index'] for x in bootstrap_proof if x['pass']}
        page_navigation_proof = []
        page_target_ids = {row['target'] for row in targets if row.get('type') == 'page'}
        target_by_id = {row['target']: row for row in targets}
        builtin_page_aliases = []
        for session in app_sessions:
            if session.get('type') != 'page' and session['target'] not in page_target_ids:
                continue
            observed_target = target_by_id.get(session['target'], {})
            observed_url = observed_target.get('url', {})
            if session.get('type') in ('browser_ui', 'other') and observed_url.get('scheme') == 'chrome' and observed_url.get('host') in ('webui-toolbar.top-chrome', 'omnibox-popup.top-chrome'):
                # Still guarded as a nonexcluded session. It has no own app
                # HTTP document; record this narrow, actual Chrome UI alias.
                builtin_page_aliases.append({'target': session['target'], 'session': session['session'], 'initial_type': session['type'], 'observed_type': observed_target.get('type'), 'observed_url': observed_url, 'network_enable_ack_ms': session.get('network_enable_ack_ms'), 'policy_ack_ms': session.get('policy_ack_ms')})
                continue
            documents = sorted([row for row in scoped_requests if row.get('target') == session['target'] and row.get('resource_type') == 'Document' and row.get('loopback_exact_origin')], key=lambda row: row['first_seen_ms'])
            # Bind the first actual HTTP document of this exact target to its
            # Fetch frame + networkId. A same-case main document cannot cover
            # a different popup target, even when they share the same URL.
            first_document = documents[0] if documents else None
            matched_fetch = [] if first_document is None else [row for row in fetch_by_network.get(first_document['request_id'], []) if row.get('frame') and row['frame'] == first_document.get('frame') and row.get('resource_type') == 'Document' and row.get('path') == first_document.get('path') and row.get('decision_ack_ms') is not None and ((row.get('decision') == 'continue_exact_loopback' and session['session'] in row.get('release_after_ready_sessions', []) and session.get('network_enable_ack_ms') is not None and session.get('policy_ack_ms') is not None and max(session['network_enable_ack_ms'], session['policy_ack_ms']) <= row['decision_sent_ms']) or (row.get('fetch_event_index') in valid_bootstrap_indexes and row.get('bootstrap_session') == session['session'] and row.get('bootstrap_target') == session['target']))]
            page_navigation_proof.append({'target': session['target'], 'session': session['session'], 'initial_target': session['initial_target'], 'attached_case': session.get('attached_case'), 'network_request_id': first_document.get('request_id') if first_document else None, 'frame': first_document.get('frame') if first_document else None, 'path': first_document.get('path') if first_document else None, 'matched_fetch_request_ids': [row['fetch_request_id'] for row in matched_fetch], 'pass': bool(matched_fetch)})
        exact_page_navigation_coverage = bool(page_navigation_proof) and all(row['pass'] for row in page_navigation_proof)
        early_gated = all(self.browser_fetch_ack_ms is not None and x.get('browser_fetch_ack_before_resume_ms') == self.browser_fetch_ack_ms and x.get('resume_sent_ms') is not None and self.browser_fetch_ack_ms <= x['resume_sent_ms'] and x.get('resume_ack_ms') is not None for x in app_sessions)
        target_ready = all(x.get('network_enable_ack_ms') is not None and x.get('policy_ack_ms') is not None and x['network_enable_ack_ms'] <= x['policy_ack_ms'] for x in app_sessions)
        new_paused = all(x['initial_target'] or x['waiting_for_debugger_at_attach'] for x in app_sessions)
        token_query = any(x.get('fixture_token_in_query') for x in requests + fetch_events)
        scoped_ws = [x for x in websockets if x.get('case_id') is not None]
        bad_fetch_stage = any(x.get('response_status') is not None or x.get('response_error_reason') is not None for x in fetches) or any(not x.get('loopback_exact_origin') or x.get('resource_type') != 'Document' or x.get('response_error_reason') is not None for x in document_responses)
        redirects = [dict(case_id=x.get('case_id'), request_id=x.get('request_id'), **hop) for x in scoped_requests for hop in x.get('redirect_hops', [])]
        fetch_redirects = [x for x in fetch_events if x.get('redirected_fetch_request_id')]
        external_redirects = [x for x in redirects if x.get('scheme') in ('http', 'https', 'ws', 'wss') and not x.get('loopback_exact_origin')]
        # The unchanged fixture has no redirects. Preserve each observed hop
        # and fail the gate on an unexpected chain instead of collapsing it.
        accepted = bool(app_sessions) and bool(local_fetches) and not errors and not uncovered_targets and not missing_requests and early_gated and target_ready and new_paused and not responses and not redirects and not fetch_redirects and external_total == external_terminal and all_external_fetch_failed and local_releases_safe and bootstrap_safe and document_responses_complete and all_document_response_events_completed and local_network_coverage and local_fetch_terminal and server_http_coverage and first_navigation_coverage and exact_page_navigation_coverage and not scoped_ws and not token_query and not bad_fetch_stage
        return {
            'schema': 'independent-r21-all-target-network-gate/v3-browser-fetch-document-bootstrap',
            'browser_websocket_own_fresh_browser': True, 'runtime': getattr(self, 'version', {}),
            'network_policy': self.policy, 'auto_attach': self.attach,
            'os_or_provider_settings_changed': False, 'candidate_sources_changed': False,
            'scope_start': 'Browser Fetch armed before own application fixture navigation and future application URLLoader factories; not browser startup, OS traffic, existing browser UI factories, or an early WebSocket guarantee.',
            'early_barrier_protocol_scope': ['http', 'https'],
            'early_barrier_mechanism': 'browser Fetch Request-stage ACK before Runtime; one individually bound first loopback Document per new paused page may bootstrap under Fetch Request+Response coverage; all other local HTTP waits for Network readiness',
            'browser_fetch_ack_ms': self.browser_fetch_ack_ms,
            'initial_gate_ready_ms': getattr(self, 'ready_ms', None),
            'startup_stages': copy.deepcopy(self.startup_stages),
            'sessions': sessions, 'discovered_targets': targets, 'requests': requests,
            'browser_fetch_requests': fetches, 'browser_fetch_document_responses': document_responses, 'errors': errors,
            'owned_builtin_browser_ui_exclusions': internal_ui,
            'internal_chrome_protocol_events_retained': chrome_internal_events,
            'internal_ui_exclusion_does_not_apply_to_app_pages_iframes_workers': True,
            'network_targets_without_observed_gate': uncovered_targets,
            'application_events_missing_request': len(missing_requests),
            'request_identity_supplemented_by_fetch_count': sum(x.get('missing_request_event', False) and x.get('request_identity_covered_by_fetch', False) for x in scoped_requests),
            'new_targets_paused_before_policy': new_paused,
            'browser_fetch_acknowledged_before_every_application_resume': early_gated,
            'all_observed_network_sessions_gated_before_resume': early_gated,
            'secondary_network_observer_and_policy_acknowledged': target_ready,
            'local_fetch_release_only_after_all_live_targets_ready': local_releases_safe and not bootstrap_documents,
            'local_nonbootstrap_http_release_only_after_all_live_targets_ready': local_releases_safe,
            'bootstrap_document_count': len(bootstrap_documents),
            'bootstrap_documents_guarded_by_armed_browser_fetch': bootstrap_safe,
            'bootstrap_document_request_response_network_terminal_coverage': bootstrap_safe and document_responses_complete,
            'all_local_http_releases_guarded': local_releases_safe and bootstrap_safe,
            'all_local_documents_have_fetch_response_and_network_terminal': document_responses_complete,
            'all_document_response_events_completed_and_bound': all_document_response_events_completed,
            'bootstrap_document_proof': bootstrap_proof,
            'document_fetch_response_proof': document_response_proof,
            'every_observed_local_http_request_has_fetch_record': local_network_coverage,
            'every_local_fetch_has_observed_network_terminal': local_fetch_terminal,
            'independent_server_http_ledger': server_http,
            'independent_server_http_request_count': len(server_http),
            'continued_local_fetch_request_count': sum(fetch_counts.values()),
            'every_server_http_request_has_ready_fetch_release': server_http_coverage,
            'server_http_requests_without_fetch_release': unmatched_server,
            'document_fetch_counts': [{'case_id': k[0], 'path': k[1], 'count': v} for k, v in doc_counts.items()],
            'each_new_application_page_case_has_document_fetch': first_navigation_coverage,
            'first_http_document_of_each_exact_page_has_fetch_network_frame_match': exact_page_navigation_coverage,
            'page_first_navigation_proof': page_navigation_proof,
            'guarded_builtin_page_aliases_without_app_http_document': builtin_page_aliases,
            'application_phase_external_attempts': external_total,
            'external_responses': len(responses) + len(external_redirects),
            'redirect_hops': redirects, 'redirect_hop_count': len(redirects),
            'fetch_redirect_record_count': len(fetch_redirects),
            'external_network_records': len(external_network),
            'external_fetch_records': len(external_fetches),
            'external_fetch_only_records': len(fetch_only_external),
            'external_inspector_blocked_before_response': len(blocked_inspector),
            'external_fetch_fail_acknowledged': sum(x.get('decision') == 'fail_external' and x.get('decision_ack_ms') is not None for x in external_fetches),
            'external_with_terminal_block_evidence': external_terminal,
            'external_without_terminal_evidence': external_total - external_terminal,
            'websocket_early_barrier_proven': False,
            'websocket_events': websockets, 'application_phase_websocket_events': len(scoped_ws),
            'websocket_handshake_responses': sum(x['event'] == 'Network.webSocketHandshakeResponseReceived' for x in scoped_ws),
            'fixture_token_in_query_observed': token_query,
            'status': 'PASS' if accepted else 'FAIL',
        }

    def close(self):
        # The caller quits only its own test Chrome while this gate is active.
        # No autoAttach=false window is opened with live test documents.
        self.stop_event.set()
        self.closing_expected = True
        if self.ws:
            try:
                self.ws.close(timeout=1)
            except Exception:
                pass
        if self.reader:
            self.reader.join(2)
        for worker in self.workers:
            worker.join(.2)
        return not self.reader or not self.reader.is_alive()
