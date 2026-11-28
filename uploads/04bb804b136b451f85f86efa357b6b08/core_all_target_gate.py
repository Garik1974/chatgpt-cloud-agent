"""Network guard for every automatically attached target of OWN test Chrome.

Uses its browser-level CDP websocket. New targets wait for debugger; Network
policy is acknowledged before Runtime.runIfWaitingForDebugger. No provider,
operating-system, registry, browser security or product-source changes.
"""
import copy
import hashlib
import ipaddress
import json
import threading
import time
import urllib.request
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
        self.errors = []
        self.workers = []
        self.ws = None
        self.reader = None
        self.initial_targets = set()
        self.started_at = time.monotonic()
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

    def command(self, method, params=None, session=None, timeout=8):
        event = threading.Event()
        with self.lock:
            self.counter += 1
            cid = self.counter
            waiting = {'event': event, 'response': None, 'method': method, 'session': session}
            self.pending[cid] = waiting
        message = {'id': cid, 'method': method, 'params': params or {}}
        if session:
            message['sessionId'] = session
        try:
            with self.send_lock:
                self.ws.send(json.dumps(message))
            if not event.wait(timeout):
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
                self.pending.pop(cid, None)

    def safe_url(self, url):
        try:
            u = urlsplit(url or '')
            local = u.hostname == '127.0.0.1' and u.port == urlsplit(self.reviewer.base).port
            return {'scheme': u.scheme, 'host': u.hostname, 'loopback_exact_origin': local,
                    'path': u.path if local else '[external-path-redacted]',
                    'fragment_present': bool(u.fragment),
                    'fixture_token_in_query': self.reviewer.f.token in u.query}
        except Exception:
            return {'url_parse_error': True, 'loopback_exact_origin': False}

    def start(self):
        import websocket
        address = self.reviewer.driver.capabilities.get('goog:chromeOptions', {}).get('debuggerAddress', '')
        u = urlsplit('http://' + address)
        if u.hostname not in ('127.0.0.1', 'localhost') or not u.port:
            raise RuntimeError('own_chrome_debugger_loopback_guard')
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open('http://' + address + '/json/version', timeout=5) as response:
            version = json.loads(response.read())
        ws_url = version.get('webSocketDebuggerUrl', '')
        wu = urlsplit(ws_url)
        if wu.scheme != 'ws' or wu.hostname not in ('127.0.0.1', 'localhost') or wu.port != u.port or not wu.path.startswith('/devtools/browser/'):
            raise RuntimeError('browser_websocket_ownership_guard')
        # Do not enable websocket trace: it contains protocol bodies and URLs.
        self.ws = websocket.create_connection(ws_url, timeout=2, suppress_origin=True,
                                              http_no_proxy=['127.0.0.1', 'localhost'], enable_multithread=True)
        self.ws.settimeout(.25)
        self.reader = threading.Thread(target=self._read_loop, daemon=True, name='own-browser-cdp-reader')
        self.reader.start()
        found = self.command('Target.getTargets')
        self.initial_targets = {x['targetId'] for x in found.get('targetInfos', [])}
        self.command('Target.setDiscoverTargets', {'discover': True})
        self.command('Target.setAutoAttach', self.attach)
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
        self.version = {'websocket_client': getattr(websocket, '__version__', 'unknown'),
                        'browser_protocol_version': version.get('Protocol-Version'),
                        'browser_socket_loopback_only': True}
        self.ready_ms = self.ms()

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
                if key in self.requests and p.get('redirectResponse'):
                    self.requests[key].setdefault('redirect_statuses', []).append(p['redirectResponse'].get('status'))
                row = self.requests.setdefault(key, {
                    'target': target, 'session': short_id(source_session), 'request_id': short_id(rid),
                    'case_id': self.reviewer.f.case_id, 'first_seen_ms': self.ms(),
                    'policy_installed_before_request': session_info.get('policy_ack_ms') is not None,
                    'response': None, 'failure': None,
                })
                row.update(self.safe_url(request.get('url', '')))
                row['method'] = request.get('method')
                row['resource_type'] = p.get('type')
            elif name == 'Network.responseReceived':
                response = p.get('response', {})
                row = self.requests.setdefault(key, {
                    'target': target, 'session': short_id(source_session), 'request_id': short_id(rid),
                    'case_id': self.reviewer.f.case_id, 'first_seen_ms': self.ms(),
                    'missing_request_event': True, 'response': None, 'failure': None,
                    **self.safe_url(response.get('url', '')),
                })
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
        try:
            with self.lock:
                info = self.sessions[session]
                if not info['initial_target'] and not info['waiting_for_debugger_at_attach']:
                    self.error('new_target_was_not_paused_before_policy', session)
                    return
            # Recursion covers related iframe/worker targets as well as browser-
            # level attachment to newly opened independent pages.
            self.command('Target.setAutoAttach', self.attach, session)
            self.command('Network.enable', {}, session)
            self.command('Network.setBlockedURLs', self.policy, session)
            with self.lock:
                info['policy_ack_ms'] = self.ms()
                info['resume_sent_ms'] = self.ms()
            self.command('Runtime.runIfWaitingForDebugger', {}, session)
            with self.lock:
                info['resume_ack_ms'] = self.ms()
        except Exception as ex:
            self.error('target_policy_gate_failed_target_not_resumed', session, code=type(ex).__name__)

    def snapshot(self):
        with self.lock:
            sessions = copy.deepcopy(list(self.sessions.values()))
            for session in sessions:
                session.pop('target_id_raw', None)
            requests = copy.deepcopy(list(self.requests.values()))
            errors = copy.deepcopy(self.errors)
            targets = copy.deepcopy(list(self.targets.values()))
        external = [x for x in requests if x.get('case_id') is not None and x.get('scheme') in ('http', 'https', 'ws', 'wss') and not x.get('loopback_exact_origin')]
        responses = [x for x in external if x.get('response') is not None]
        blocked = [x for x in external if x.get('response') is None and (x.get('failure') or {}).get('blocked_reason') == 'inspector']
        app_sessions = [x for x in sessions if x['type'] in ('page', 'iframe', 'worker', 'shared_worker', 'service_worker')]
        network_targets = [x for x in targets if x['type'] in ('page', 'iframe', 'worker', 'shared_worker', 'service_worker')]
        uncovered_targets = [x['target'] for x in network_targets if x['target'] not in {s['target'] for s in app_sessions}]
        missing_requests = [x for x in requests if x.get('case_id') is not None and x.get('missing_request_event')]
        gated = all(x['policy_ack_ms'] is not None and x['resume_sent_ms'] is not None and x['policy_ack_ms'] <= x['resume_sent_ms'] and x['resume_ack_ms'] is not None for x in app_sessions)
        new_paused = all(x['initial_target'] or x['waiting_for_debugger_at_attach'] for x in app_sessions)
        return {
            'schema': 'independent-r21-all-target-network-gate/v1',
            'browser_websocket_own_fresh_browser': True, 'runtime': getattr(self, 'version', {}),
            'network_policy': self.policy, 'auto_attach': self.attach,
            'os_or_provider_settings_changed': False, 'candidate_sources_changed': False,
            'scope_start': 'after owned Chrome starts on blank page, before first fixture navigation',
            'initial_gate_ready_ms': getattr(self, 'ready_ms', None),
            'sessions': sessions, 'discovered_targets': targets, 'requests': requests, 'errors': errors,
            'network_targets_without_observed_gate': uncovered_targets,
            'application_events_missing_request': len(missing_requests),
            'new_targets_paused_before_policy': new_paused, 'all_observed_network_sessions_gated_before_resume': gated,
            'application_phase_external_attempts': len(external), 'external_responses': len(responses),
            'external_inspector_blocked_before_response': len(blocked),
            'external_without_terminal_evidence': len(external)-len(responses)-len(blocked),
            'fixture_token_in_query_observed': any(x.get('fixture_token_in_query') for x in requests),
            'status': 'PASS' if app_sessions and not errors and not uncovered_targets and not missing_requests and gated and new_paused and not responses and len(external) == len(blocked) and not any(x.get('fixture_token_in_query') for x in requests) else 'FAIL',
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
