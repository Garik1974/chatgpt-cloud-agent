"""Independent R2.1: exact CORE + exact AP095 in a real isolated Chrome DOM.

No production endpoints, accounts, database, browser profiles, fetch mocks, or
product-source modifications. Business responses are synthetic loopback HTTP.
Server barriers are independent of the lifetime of a client TCP connection.
"""
import copy
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


SOURCE_PINS = {
    'core_dom_exact_core.js': (194145, 'd3aa5532b564c29492c326e1c317868214cf62ecfab9cfe2fc4952b5a9fc9742'),
    'core_dom_candidate.js': (149784, 'e95d39a0a42a458137c92471b92068681cd310b2eb510d2c8330975b7e077e4f'),
    'core_dom_engine.js': (28795, '6f01cadf9d49c0b94a9f1f96e03edec07bea7e4787989723dc300a45edc7fd51'),
    'core_dom_preview.js': (2619, 'e32a35ad81d6cf0035e39421c7cb68c315ea6a4ae538361bd0c1b82013e345c9'),
}
ASSET_URLS = {
    '/admin2/assets/vs-dash.min.js': 'core_dom_exact_core.js',
    '/admin2/assets/vs-dash-anim.min.js': 'core_dom_candidate.js',
    '/js/vs-anim.min.js': 'core_dom_engine.js',
    '/js/vs-anim-preview.js': 'core_dom_preview.js',
}


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fixture_state():
    return {
        'master': True, 'ai': True,
        'cap_op': {'protocol': 1, 'revision': '1'*64, 'state': 'NONE', 'busy': False, 'own': False, 'id': None},
        'cap': {'visit': 1, 'day': 2, 'gap_min': 30, 'delay_s': 3},
        'can': {'edit': True, 'coins': True, 'approve': True},
        'boxes': [{
            'id': 'fixture_box', 'name': 'Independent fixture box',
            'kind': 'card', 'title': 'Independent preview',
            'text': 'Synthetic content only', 'on': False,
            'event': '', 'from': '', 'to': '', 'trigger': 'visit',
            'pages': ['home'], 'days': [], 'btn': {'t': '', 'href': ''},
            'st': {'shows': 0, 'closes': 0, 'clicks': 0},
            'freq': 'always', 'dur_s': 60, 'prio': 50, 'close': 'today',
            'device': 'all', 'aud': 'all', 'art': 'gift', 'tone': 'joy',
            'reason': 'site', 'goal': '', 'prompt': '',
        }],
        'events': [], 'media': [], 'mascot_slots': {}, 'log': [],
        'promos': [{
            'key': 'fixture_promo', 't': 'Independent fixture promotion',
            'about': 'Synthetic local state only', 'on': False, 'coins': False,
            'from': '2026-01-01', 'to': '2028-12-31',
            'rules_url': '/pages/fixture-rules/',
            'rules': 'Synthetic local test rules. ' * 12,
            'coins_day': 0, 'coins_max': 0, 'budget': 0,
        }],
    }


class Plan:
    def __init__(self, action, hold=False, response='state', status=200,
                 transport_close=False, commit=True, snapshot=False, value=None):
        self.action = action
        self.hold = hold
        self.response = response
        self.status = status
        self.transport_close = transport_close
        self.commit = commit
        self.snapshot = snapshot
        self.value = value
        self.started = threading.Event()
        self.release = threading.Event()
        self.finished = threading.Event()
        self.request_index = None
        self.payload = None
        self.old_state = None
        if not hold:
            self.release.set()


class Fixture:
    def __init__(self):
        self.lock = threading.RLock()
        self.operation_lock = threading.RLock()
        self.operation_intent = None
        self.operation_counter = 0
        self.case_id = None
        self.state = fixture_state()
        self.plans = []
        self.active_plans = []
        self.http = []
        self.timeline = []
        self.proxy_denied = []
        self.pending_server_writes = 0
        self.token = os.urandom(12).hex()
        self.preview_mode = 'valid'
        self.link_url = None
        self.role = 'owner'
        self.confirmed = False
        self.started_at = time.monotonic()

    def event(self, kind, **kwargs):
        with self.lock:
            self.timeline.append(dict(case_id=self.case_id, event=kind,
                                      ms=round((time.monotonic()-self.started_at)*1000, 2),
                                      **kwargs))

    def reset(self, case_id, role='owner'):
        self.release_all()
        with self.lock:
            self.case_id = case_id
            self.state = fixture_state()
            self.plans = []
            self.active_plans = []
            self.pending_server_writes = 0
            self.preview_mode = 'valid'
            self.link_url = None
            self.role = role
            self.confirmed = False
            self.operation_intent = None

    def phase(self, state, op_id):
        self.operation_counter += 1
        self.state['cap_op'] = {'protocol': 1, 'revision': digest(str(self.operation_counter).encode()), 'state': state, 'busy': state == 'PREPARED', 'own': op_id is not None, 'id': op_id}

    def add(self, action, **kwargs):
        plan = Plan(action, **kwargs)
        with self.lock:
            self.plans.append(plan)
        return plan

    def release_all(self):
        with self.lock:
            plans = list(self.active_plans)
        for p in plans:
            p.release.set()
        for p in plans:
            p.finished.wait(3)

    def count(self, action, method=None, case_id=None):
        with self.lock:
            return sum(x['case_id'] == (case_id or self.case_id)
                       and x.get('action') == action
                       and (method is None or x['method'] == method)
                       for x in self.http)

    def next_plan(self, action):
        with self.lock:
            for i, p in enumerate(self.plans):
                if p.action == action:
                    self.plans.pop(i)
                    self.active_plans.append(p)
                    return p
            p = Plan(action)
            self.active_plans.append(p)
            return p


STYLE = """
body{margin:0;font-family:Arial,sans-serif;color:#182233;background:#f5f7fb}
[data-vd-root]{display:block}#vdSide{width:205px;position:fixed;left:0;top:0;bottom:0;overflow:auto;background:white;padding:10px;box-sizing:border-box}
#vdTop{margin-left:220px;padding:8px}#vdContent{margin-left:220px;padding:12px;max-width:1050px}
svg{width:18px;height:18px;vertical-align:middle;flex-shrink:0}button,input,select,textarea{font:inherit}
button{padding:7px 10px;margin:3px;cursor:pointer}button:disabled{opacity:.55;cursor:default}input,select,textarea{max-width:100%;box-sizing:border-box}
.vd-item{display:block;padding:10px}.vd-brand{display:block}.vd-brand img{max-width:100px}.vd-item__t{padding:4px}.vd-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.vd-form{display:grid;grid-template-columns:repeat(2,minmax(140px,1fr));gap:10px}.vd-field{display:flex;flex-direction:column;gap:4px}.vd-wide{grid-column:1/-1}
.vd-card,.va-box{background:white;border:1px solid #ccd3de;border-radius:8px;padding:12px;margin:10px 0}.vd-tabs{display:flex;flex-wrap:wrap}
.vd-mute,.vd-help{font-size:13px;color:#445}.vd-note{padding:12px;background:#eef4ff;border:1px solid #aabbdc}.vd-pop{display:none!important}
.vd-ovl{position:fixed;inset:0;background:#0005;z-index:100;display:flex;align-items:center;justify-content:center}
.vd-dlg{background:white;min-width:420px;max-width:90vw;max-height:90vh;overflow:auto;border:1px solid #778;padding:16px}
.vd-dlg__h,.vd-dlg__f{display:flex;align-items:center;justify-content:space-between}.vd-toasts{position:fixed;right:12px;top:12px;z-index:200;pointer-events:none}
.vd-toast{background:#eef;padding:8px}.vd-stack>*{display:block;margin-bottom:8px}h1,h2{font-size:20px}.va-box__st{display:flex;gap:8px}.vd-sp{flex:1}
"""


def admin_document(role):
    menu = {'groups': [{'key': 'fixture', 't': 'Independent fixture', 'items': [
        {'key': 'anim', 't': 'Анимация', 'url': '/admin2/?s=anim', 'demo': 'screen:anim', 'roles': ['all'], 'ic': 'sparkle'},
        {'key': 'outside', 't': 'Другой раздел', 'url': '/admin2/?s=outside', 'demo': 'screen:outside', 'roles': ['all'], 'ic': 'doc'},
    ]}]}
    return ('<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="csrf-token" content="synthetic-review-only">'
            '<style>' + STYLE + '</style>'
            '<script>window.__reviewErrors=[];addEventListener("error",function(){__reviewErrors.push({kind:"error"})});'
            'addEventListener("unhandledrejection",function(){__reviewErrors.push({kind:"unhandledrejection"})});</script>'
            '</head><body><div data-vd-root data-role="' + role + '" data-screen="anim" data-setup="0"'
            ' data-api="/admin2/api/dash" data-anim-api="/admin2/api/anim" data-anim-js="/js/vs-anim.min.js"'
            ' data-logo="/fixture-logo.png" data-logo-light="/fixture-logo.png">'
            '<aside id="vdSide"></aside><header id="vdTop"></header><main id="vdContent"></main></div>'
            '<script id="vdMenu" type="application/json">' + json.dumps(menu, ensure_ascii=False) + '</script>'
            '<script src="/admin2/assets/vs-dash-anim.min.js"></script>'
            '<script src="/js/vs-anim.min.js"></script>'
            '<script src="/admin2/assets/vs-dash.min.js"></script></body></html>').encode('utf-8')


def preview_document():
    return ('''<!doctype html><html><head><meta charset="utf-8"><title>Independent preview destination</title>
<script>window.__reviewErrors=[];addEventListener('error',()=>__reviewErrors.push({kind:'error'}));addEventListener('unhandledrejection',()=>__reviewErrors.push({kind:'rejection'}));
window.__beforeStorage={local:localStorage.getItem('vsAnim'),session:sessionStorage.getItem('vsAnimV')};</script>
<style>body{margin:0}header{height:60px}</style></head><body><header data-vs-header><a data-vs-logo>Fixture</a></header><main>Synthetic preview page</main>
<script src="/js/vs-anim.min.js"></script><script src="/js/vs-anim-preview.js"></script></body></html>''').encode()


def make_handler(fixture, assets):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body, ctype='application/json; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store, private')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def json_reply(self, status, obj):
            self.reply(status, json.dumps(obj, ensure_ascii=False).encode('utf-8'))

        def record(self, method):
            u = urlsplit(self.path)
            query = parse_qs(u.query)
            action = query.get('action', [None])[0]
            row = {
                'case_id': fixture.case_id, 'method': method, 'path': u.path,
                'action': action, 'query_has_fixture_token': fixture.token in u.query,
                'token_header_matches': self.headers.get('X-VS-Anim-Preview') == fixture.token,
                'referrer_present': bool(self.headers.get('Referer')),
                'fixture_token_in_referrer': fixture.token in self.headers.get('Referer', ''),
                'csrf_is_synthetic': self.headers.get('X-CSRF-Token') == 'synthetic-review-only',
                'content_type': self.headers.get('Content-Type', '').split(';')[0],
            }
            with fixture.lock:
                fixture.http.append(row)
                row['request_index'] = len(fixture.http) - 1
            return u, action, row

        def do_GET(self):
            u, action, row = self.record('GET')
            if u.path in assets:
                return self.reply(200, assets[u.path], 'application/javascript; charset=utf-8')
            if u.path in ('/favicon.ico', '/fixture-logo.png'):
                return self.reply(204, b'', 'image/png')
            if u.path.startswith('/admin2/') and u.path not in ('/admin2/api/anim', '/admin2/api/dash'):
                return self.reply(200, admin_document(fixture.role), 'text/html; charset=utf-8')
            if u.path == '/admin2/api/dash':
                return self.json_reply(200, {'items': {}, 'prefs': {}, 'gate': {'setup': False, 'ok': {'login': True, 'admin': True}, 'fin_allowed': True}})
            if u.path == '/admin2/api/anim' and action == 'state':
                return self.execute_plan('state', {}, row)
            if u.path == '/admin2/api/anim' and action == 'test_preview':
                if self.headers.get('X-VS-Anim-Preview') != fixture.token:
                    return self.json_reply(403, {'error': {'code': 'BAD_SYNTHETIC_PREVIEW'}})
                if fixture.preview_mode != 'valid':
                    return self.json_reply(403, {'error': {'code': 'SYNTHETIC_EXPIRED_OR_REVOKED'}})
                box = copy.deepcopy(fixture.state['boxes'][0])
                box.update(preview=True, is_on=False, layer='moment')
                return self.json_reply(200, {'cap': {'visit': 1, 'day': 9, 'gap_min': 0, 'delay_s': 1}, 'boxes': [box]})
            if u.path in ('/', '/search/', '/account/', '/account/messages/'):
                fixture.event('preview_navigation', path=u.path, query_marker=parse_qs(u.query).get('vs_anim_preview') == ['1'], token_in_query=fixture.token in u.query)
                return self.reply(200, preview_document(), 'text/html; charset=utf-8')
            return self.json_reply(404, {'error': {'code': 'SYNTHETIC_NOT_FOUND'}})

        def do_POST(self):
            u, action, row = self.record('POST')
            length = int(self.headers.get('Content-Length', '0'))
            if length > 2*1024*1024:
                return self.json_reply(413, {'error': {'code': 'SYNTHETIC_LIMIT'}})
            body = self.rfile.read(length)
            if u.path not in ('/admin2/api/anim', '/admin2/api/dash'):
                fixture.event('forbidden_synthetic_post', path=u.path)
                return self.json_reply(405, {'error': {'code': 'NO_STATS_OR_OTHER_POST'}})
            if self.headers.get('Content-Type', '').startswith('multipart/form-data'):
                payload = {'multipart_bytes': len(body), 'has_file_field': b'name="file"' in body}
            else:
                try:
                    payload = json.loads(body.decode('utf-8'))
                except Exception:
                    payload = {}
            if u.path == '/admin2/api/dash':
                if action == 'code_check':
                    fixture.confirmed = True
                    return self.json_reply(200, {'ok': True})
                if action == 'code_send':
                    return self.json_reply(200, {'sent_to': 'fixture address'})
                return self.json_reply(405, {'error': {'code': 'SYNTHETIC_ACTION_NOT_ALLOWED'}})
            if action == 'test_link':
                p = fixture.next_plan(action)
                p.started.set()
                p.release.wait(15)
                p.finished.set()
                if p.status != 200:
                    return self.json_reply(p.status, {'error': {'code': 'SYNTHETIC_FORBIDDEN'}})
                value = fixture.link_url if fixture.link_url is not None else '/?vs_anim_preview=1#vs_anim_test=' + fixture.token
                return self.json_reply(200, {'url': value})
            if action == 'cap_prepare':
                with fixture.operation_lock:
                    with fixture.lock:
                        op = fixture.state['cap_op']
                        if op['busy']:
                            return self.json_reply(409, {'error': {'code': 'CAP_BUSY'}})
                        if payload.get('revision') != op['revision']:
                            return self.json_reply(409, {'error': {'code': 'CAP_REFRESH_REQUIRED'}})
                        op_id = os.urandom(16).hex()
                        fixture.operation_intent = copy.deepcopy(payload.get('cap'))
                        fixture.phase('PREPARED', op_id)
                        fixture.event('synthetic_prepare_committed', business_write=False)
                        return self.json_reply(200, {'cap_result': {'id': op_id, 'outcome': 'PREPARED'}})
            if action == 'cap_reconcile':
                fixture.event('synthetic_reconcile_waiting')
                with fixture.operation_lock:
                    with fixture.lock:
                        op_id = payload.get('op_id'); op = fixture.state['cap_op']
                        outcome = 'SUPERSEDED'
                        if op_id == op['id']:
                            if op['busy']: fixture.phase('CANCELLED', op_id)
                            outcome = fixture.state['cap_op']['state']
                        result = copy.deepcopy(fixture.state)
                        result['cap_result'] = {'id': op_id, 'outcome': outcome}
                        fixture.event('synthetic_reconcile_terminal', outcome=outcome, business_write=False)
                        return self.json_reply(200, result)
            if action == 'cap_save':
                with fixture.operation_lock:
                    with fixture.lock:
                        op = fixture.state['cap_op']
                        if payload.get('op_id') != op['id'] or not op['busy'] or payload.get('cap') != fixture.operation_intent:
                            return self.json_reply(409, {'error': {'code': 'CAP_OP_INACTIVE'}})
                    return self.execute_plan(action, payload, row)
            if action in ('master', 'box_toggle', 'box_save', 'box_delete', 'promo_save', 'media_upload', 'media_delete', 'event_save', 'slot_save', 'compose'):
                return self.execute_plan(action, payload, row)
            return self.json_reply(405, {'error': {'code': 'SYNTHETIC_ACTION_NOT_ALLOWED'}})

        def execute_plan(self, action, payload, row):
            p = fixture.next_plan(action)
            p.payload = payload
            p.request_index = row['request_index']
            write = action not in ('state', 'compose')
            with fixture.lock:
                p.old_state = copy.deepcopy(fixture.state)
                if write:
                    fixture.pending_server_writes += 1
                fixture.event('server_started', action=action, request_index=p.request_index,
                              concurrent_server_writes=fixture.pending_server_writes,
                              cap=payload.get('cap') if action == 'cap_save' else None)
            p.started.set()
            if p.transport_close:
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.connection.close()
                fixture.event('client_transport_closed', action=action, request_index=p.request_index)
            released = p.release.wait(18)
            if not released:
                fixture.event('fixture_barrier_timeout', action=action, request_index=p.request_index)
            with fixture.lock:
                if p.commit and p.status == 200 and p.response != 'confirm_required':
                    if action == 'cap_save' and isinstance(payload.get('cap'), dict):
                        fixture.state['cap'] = copy.deepcopy(payload['cap'])
                        fixture.phase('COMMITTED', payload['op_id'])
                    elif action == 'box_toggle':
                        fixture.state['boxes'][0]['on'] = bool(payload.get('on'))
                    elif action == 'master':
                        fixture.state['master'] = bool(payload.get('on'))
                    elif action == 'promo_save' and isinstance(payload.get('promo'), dict):
                        fixture.state['promos'][0].update(payload['promo'])
                    elif action == 'media_upload':
                        fixture.state['media'].append({'id': 'uploaded_' + str(p.request_index), 'name': 'Fixture image', 'type': 'png', 'folder': 'common', 'by': 'fixture', 'at': '2026-11-28', 'url': '', 'example': True, 'tags': []})
                response = copy.deepcopy(p.old_state if p.snapshot else fixture.state)
                if action == 'cap_save': response['cap_result'] = {'id': payload.get('op_id'), 'outcome': 'COMMITTED'}
                if write:
                    fixture.pending_server_writes -= 1
                fixture.event('server_finished', action=action, request_index=p.request_index,
                              committed=bool(write and p.commit and p.status == 200 and p.response != 'confirm_required'),
                              remaining_server_writes=fixture.pending_server_writes)
            if not p.transport_close:
                if p.response == 'malformed':
                    self.json_reply(p.status, {'incomplete': True})
                elif p.response == 'invalid_json':
                    self.reply(p.status, b'{')
                elif p.response == 'confirm_required':
                    self.json_reply(403, {'error': {'code': 'CONFIRM_REQUIRED', 'message': 'Synthetic confirmation required'}})
                elif p.status != 200:
                    self.json_reply(p.status, {'error': {'code': 'SYNTHETIC_FAILURE', 'message': 'Synthetic HTTP error'}})
                else:
                    self.json_reply(p.status, response)
            p.finished.set()

    return Handler


def make_proxy_handler(fixture):
    class DenyProxy(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def deny(self):
            # Never forward a byte or resolve an external hostname.
            u = urlsplit(self.path if '://' in self.path else 'https://' + self.path)
            with fixture.lock:
                fixture.proxy_denied.append({'case_id': fixture.case_id, 'method': self.command, 'host': u.hostname, 'forwarded': False})
            self.send_response(403)
            self.send_header('Content-Length', '0')
            self.send_header('Connection', 'close')
            self.end_headers()

        do_CONNECT = deny
        do_GET = deny
        do_POST = deny
        do_PUT = deny
        do_OPTIONS = deny
    return DenyProxy


class Reviewer:
    def __init__(self, inp, out, job):
        self.inp, self.out, self.job = inp, out, job
        self.f = Fixture()
        self.driver = self.service = self.server = self.proxy = None
        self.server_thread = self.proxy_thread = None
        self.root = None
        self.case = None
        self.report = {
            'schema': 'independent-r23-actual-core-dom/v1', 'job_id': job,
            'stream_id': 'stream_224b355297', 'origin': 'independent_reviewer',
            'started_utc': now(), 'cases': [], 'source_pins': [],
            'exact_product_sources': True, 'mocked_fetch': False,
            'stubbed_core': False, 'real_http_loopback': True,
            'synthetic_business_posts_only': True, 'real_accounts_used': False,
            'production_site_requests': 0,
        }

    def check(self, name, value, detail=None):
        self.case['checks'].append({'id': name, 'pass': bool(value), 'detail': detail})

    def observe(self, **kwargs):
        self.case.setdefault('observations', {}).update(kwargs)

    def wait(self, fn, timeout=7):
        from selenium.webdriver.support.ui import WebDriverWait
        return WebDriverWait(self.driver, timeout, poll_frequency=.075).until(lambda _: fn())

    def js(self, source, *args):
        return self.driver.execute_script(source, *args)

    def pause(self, duration=.18):
        # Deliberately bounded observation interval, not a server release signal.
        time.sleep(duration)

    def buttons(self, text, exact=True, scope=None):
        from selenium.webdriver.common.by import By
        op = '=' if exact else 'starts-with'
        expression = "normalize-space(.)='" + text + "'" if op == '=' else "starts-with(normalize-space(.),'" + text + "')"
        context = scope or self.driver
        return [e for e in context.find_elements(By.XPATH, './/button[' + expression + ']') if e.is_displayed()]

    def click(self, text, exact=True, scope=None, index=0):
        def find():
            elements = self.buttons(text, exact, scope)
            return elements[index] if len(elements) > index and elements[index].is_enabled() else False
        e = self.wait(find)
        self.js('arguments[0].scrollIntoView({block:"center"})', e)
        e.click()
        return e

    def menu(self, key):
        from selenium.webdriver.common.by import By
        self.driver.find_element(By.CSS_SELECTOR, '[data-key="' + key + '"]').click()
        self.wait(lambda: self.js('return VSDash.state.screen') == key)
        self.pause(.1)

    def tab(self, name):
        self.click(name, exact=False)

    def cap_value(self, value=None):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        element = self.wait(lambda: self.driver.find_element(By.CSS_SELECTOR, 'input[aria-label="Моментов за визит"]'))
        if value is not None:
            element.send_keys(Keys.CONTROL, 'a')
            element.send_keys(str(value))
        return element.get_attribute('value')

    def cap_ready(self):
        return bool(self.buttons('Сохранить правила'))

    def recovery(self):
        return bool(self.buttons('Обновить состояние'))

    def open(self, case_id, role='owner', expect_ready=True):
        self.f.reset(case_id, role)
        # Each independent case gets clean per-tab operation state, without changing product code.
        if self.driver.current_url.startswith(self.base): self.js("sessionStorage.removeItem('vs.anim.cap.operation.v1')")
        self.driver.get(self.base + '/admin2/?s=anim')
        if expect_ready:
            self.wait(self.cap_ready)
        self.wait(lambda: self.f.count('badges', 'GET') >= 1)

    def reload_state(self):
        self.click('Обновить состояние')
        self.wait(lambda: self.cap_ready() or bool(self.buttons('Уточнить / отменить сохранение')))
        if not self.cap_ready():
            self.click('Уточнить / отменить сохранение')
            self.wait(self.cap_ready)

    def settle(self, plan):
        plan.release.set()
        if not plan.finished.wait(7):
            raise RuntimeError('fixture_server_barrier_did_not_finish')
        self.pause(.25)

    def new_case(self, cid, fn, classification='acceptance'):
        self.f.release_all()
        self.close_extra_windows()
        start_http = len(self.f.http)
        start_events = len(self.f.timeline)
        start_proxy = len(self.f.proxy_denied)
        self.case = {'id': cid, 'classification': classification, 'started_utc': now(), 'checks': []}
        try:
            fn(cid)
        except Exception as ex:
            # No raw Selenium exception URL, DOM, cookie, code, or token is exported.
            self.case['execution_error'] = {'type': type(ex).__name__, 'safe_message': self.clean_message(ex)}
            self.check('case_executed_without_harness_error', False)
        finally:
            self.f.release_all()
            self.pause(.12)
            self.case['http_requests'] = copy.deepcopy(self.f.http[start_http:])
            self.case['server_timeline'] = copy.deepcopy(self.f.timeline[start_events:])
            self.case['proxy_denied'] = copy.deepcopy(self.f.proxy_denied[start_proxy:])
            self.case['browser_network'] = self.collect_network()
            rows = self.case['http_requests']
            self.check('no_stats_or_nonfixture_post', all(x['method'] != 'POST' or (x['path'] in ('/admin2/api/anim', '/admin2/api/dash') and x['action'] in ('cap_prepare', 'cap_save', 'cap_reconcile', 'master', 'box_toggle', 'box_save', 'box_delete', 'promo_save', 'media_upload', 'media_delete', 'event_save', 'slot_save', 'compose', 'test_link', 'code_check', 'code_send')) for x in rows))
            self.check('no_fixture_token_in_http_query_or_referrer', all(not x['query_has_fixture_token'] and not x['fixture_token_in_referrer'] for x in rows))
            self.check('server_barriers_finished', all(p.finished.is_set() for p in self.f.active_plans))
            self.case['finished_utc'] = now()
            self.case['status'] = 'HARNESS_ERROR' if 'execution_error' in self.case else 'PASS' if all(x['pass'] for x in self.case['checks']) else 'FAIL'
            self.report['cases'].append(self.case)
            self.write_report()

    def clean_message(self, ex):
        # First-line type/context only; Selenium otherwise embeds potentially
        # sensitive URL fragments and full remote browser traces in messages.
        message = str(ex).splitlines()[0][:180].replace(self.f.token, '[synthetic-token-redacted]')
        if 'http' in message or 'vs_anim_test' in message:
            return 'Details redacted; exception type and case steps identify the failure.'
        return message

    def close_extra_windows(self):
        if not self.driver:
            return
        handles = self.driver.window_handles
        if not handles:
            return
        main = getattr(self, 'main_handle', handles[0])
        if main not in handles:
            main = handles[0]
            self.main_handle = main
        for handle in handles:
            if handle != main:
                self.driver.switch_to.window(handle)
                self.driver.close()
        self.driver.switch_to.window(main)

    def collect_network(self):
        rows = []
        try:
            messages = [json.loads(x['message'])['message'] for x in self.driver.get_log('performance')]
        except Exception:
            return [{'collection_error': True}]
        fail, responses = {}, {}
        for m in messages:
            p = m.get('params', {})
            if m.get('method') == 'Network.loadingFailed':
                fail[p.get('requestId')] = {'blocked_reason': p.get('blockedReason'), 'error_text': p.get('errorText')}
            if m.get('method') == 'Network.responseReceived':
                responses[p.get('requestId')] = p.get('response', {}).get('status')
        for m in messages:
            if m.get('method') != 'Network.requestWillBeSent':
                continue
            p = m.get('params', {}); q = p.get('request', {}); u = urlsplit(q.get('url', ''))
            rid = p.get('requestId')
            rows.append({'method': q.get('method'), 'scheme': u.scheme, 'host': u.hostname,
                         'loopback': u.hostname == '127.0.0.1', 'path': u.path if u.hostname == '127.0.0.1' else '[external-path-redacted]',
                         'fixture_token_in_query': self.f.token in u.query,
                         'fragment_present': bool(u.fragment), 'response_status': responses.get(rid),
                         'loading_failed': fail.get(rid)})
        return rows

    def setup(self):
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        self.out.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix='independent-r23-core-' + self.job + '-')).resolve()
        assets = {}
        for url, name in ASSET_URLS.items():
            b = (self.inp / name).read_bytes(); size, expected = SOURCE_PINS[name]
            if len(b) != size or digest(b) != expected:
                raise ValueError('exact_source_pin_mismatch:' + name)
            assets[url] = b
            self.report['source_pins'].append({'name': name, 'bytes': size, 'sha256': expected, 'git_blob': hashlib.sha1(b'blob ' + str(size).encode() + b'\0' + b).hexdigest()})
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.f, assets))
        self.server.daemon_threads = True
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        self.base = 'http://127.0.0.1:' + str(self.server.server_port)
        self.proxy = ThreadingHTTPServer(('127.0.0.1', 0), make_proxy_handler(self.f))
        self.proxy.daemon_threads = True
        self.proxy_thread = threading.Thread(target=self.proxy.serve_forever, daemon=True)
        self.proxy_thread.start()
        br = Path(sys.executable).resolve().parent.parent / 'browser'
        chrome = Path(os.environ.get('REVIEW_CHROME_BINARY', str(br / 'chrome/chrome.exe'))).resolve()
        chromedriver = Path(os.environ.get('REVIEW_CHROMEDRIVER_BINARY', str(br / 'chromedriver.exe'))).resolve()
        if not chrome.is_file() or not chromedriver.is_file():
            raise RuntimeError('installed_test_chrome_or_driver_missing')
        profile = self.root / 'profile'; profile.mkdir()
        options = Options(); options.binary_location = str(chrome)
        for flag in ('--headless=new', '--user-data-dir=' + str(profile), '--window-size=1360,1000',
                     '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
                     '--disable-sync', '--disable-component-update', '--disable-default-apps',
                     '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
                     '--proxy-server=http://127.0.0.1:' + str(self.proxy.server_port),
                     '--proxy-bypass-list=127.0.0.1;localhost'):
            options.add_argument(flag)
        options.set_capability('goog:loggingPrefs', {'performance': 'ALL', 'browser': 'ALL'})
        self.service = Service(executable_path=str(chromedriver), log_output=os.devnull)
        self.driver = webdriver.Chrome(service=self.service, options=options)
        if Path(self.driver.capabilities['chrome']['userDataDir']).resolve() != profile:
            raise RuntimeError('fresh_profile_proof_failed')
        self.main_handle = self.driver.current_window_handle
        self.driver.set_page_load_timeout(15); self.driver.set_script_timeout(10)
        self.driver.execute_cdp_cmd('Network.enable', {})
        policy = {'urlPatterns': [{'urlPattern': self.base + '/*', 'block': False}] + [{'urlPattern': s + '://*:*/*', 'block': True} for s in ('http', 'https', 'ws', 'wss')], 'urls': ['http://*', 'https://*', 'ws://*', 'wss://*']}
        self.driver.execute_cdp_cmd('Network.setBlockedURLs', policy)
        self.report['network_policy'] = {'exact_loopback_origin': self.base, 'cdp_policy_installed': True,
                                         'external_proxy': 'local deny-only HTTP proxy; no forwarding or DNS resolution',
                                         'host_resolver_external_names': 'NOTFOUND', 'production_contact_allowed': False}
        self.report['runtime'] = {'python': sys.version.split()[0], 'selenium': __import__('selenium').__version__,
                                  'chrome': self.driver.capabilities['browserVersion'],
                                  'chromedriver': self.driver.capabilities['chrome']['chromedriverVersion'].split()[0],
                                  'chrome_sha256': digest(chrome.read_bytes()), 'chromedriver_sha256': digest(chromedriver.read_bytes()),
                                  'fresh_profile': True, 'headless': True}
        self.driver.get_log('performance'); self.driver.get_log('browser')

    def write_report(self):
        self.report['passed_cases'] = sum(c['status'] == 'PASS' for c in self.report['cases'])
        self.report['failed_cases'] = sum(c['status'] == 'FAIL' for c in self.report['cases'])
        self.report['harness_error_cases'] = sum(c['status'] == 'HARNESS_ERROR' for c in self.report['cases'])
        self.report['total_cases'] = len(self.report['cases'])
        self.report['passed_assertions'] = sum(x['pass'] for c in self.report['cases'] for x in c['checks'])
        self.report['total_assertions'] = sum(len(c['checks']) for c in self.report['cases'])
        data = json.dumps(self.report, ensure_ascii=False, indent=2) + '\n'
        if self.f.token in data:
            raise RuntimeError('synthetic_preview_token_would_escape_report')
        (self.out / 'independent-r23-core-dom.json').write_text(data, encoding='utf-8')

    def cleanup(self):
        self.f.release_all()
        if self.driver:
            try:
                self.driver.quit(); self.report['browser_closed'] = True
            except Exception:
                self.report['browser_closed'] = False
        if self.service:
            try:
                self.service.stop(); self.report['driver_service_stopped'] = True
            except Exception:
                self.report['driver_service_stopped'] = False
        for name, server, thread in [('loopback', self.server, self.server_thread), ('deny_proxy', self.proxy, self.proxy_thread)]:
            if server:
                server.shutdown(); server.server_close(); thread.join(3)
                self.report[name + '_closed'] = not thread.is_alive()
        if self.root:
            try:
                if not self.root.name.startswith('independent-r23-core-' + self.job + '-') or self.root.is_symlink():
                    raise RuntimeError('own_temporary_root_guard')
                shutil.rmtree(self.root)
                self.report['private_workspace_removed'] = not self.root.exists()
            except Exception as ex:
                self.report['cleanup_error'] = type(ex).__name__
        self.report['source_unchanged'] = all((self.inp / n).is_file() and digest((self.inp / n).read_bytes()) == h for n, (_, h) in SOURCE_PINS.items())
        self.report['finished_utc'] = now()
        self.report['limitations'] = [
            'Actual exact CORE and candidate JavaScript in a real DOM; PHP/auth/DB response semantics are controlled synthetic HTTP fixtures.',
            'Fresh isolated headless test Chrome; real production CSS, CSP, installation loader, account session and role revocation are not accepted here.',
            'Boundary probes do not assert cross-document/global server serialization: client Promise completion is not proof of a completed server write.',
            'Synthetic preview token values, cookies, raw headers, browser URLs with fragments and confirmation codes are not exported.',
        ]
        self.write_report()


def run_baseline(r):
    def loaded(cid):
        r.open(cid)
        r.check('actual_core_registered_anim', r.js('return !!VSDash.SCREENS.anim && typeof VSDash.go==="function" && typeof VSDash.ui.req==="function"'))
        r.check('production_mode_not_demo', r.js('return VSDash.demo===false'))
        r.check('owner_aware_core_confirmation_arity', r.js('return VSDash.ui.codeDialog.length===4'))
        r.check('actual_inputs_and_menu', r.cap_value() == '1' and r.js('return document.querySelectorAll("[data-key]").length>=2'))
        r.check('exact_assets_fetched', all(any(x['path'] == p for x in r.f.http if x['case_id'] == cid) for p in ('/admin2/assets/vs-dash.min.js', '/admin2/assets/vs-dash-anim.min.js', '/js/vs-anim.min.js')))
        r.check('no_startup_business_post', all(x['method'] != 'POST' for x in r.f.http if x['case_id'] == cid))
        r.check('page_errors_zero', r.js('return __reviewErrors.length') == 0)
    r.new_case('CORE01_exact_core_dom_boot', loaded)

    def normal(cid):
        r.open(cid); p = r.f.add('cap_save')
        r.cap_value(2); r.click('Сохранить правила')
        r.wait(lambda: p.finished.is_set()); r.wait(lambda: r.cap_value() == '2')
        r.check('one_real_post', r.f.count('cap_save', 'POST') == 1)
        r.check('payload_from_actual_inputs', p.payload['cap'] == {'visit': 2, 'day': 2, 'gap_min': 30, 'delay_s': 3})
        r.check('server_state_and_dom_agree', r.f.state['cap']['visit'] == 2 and r.cap_value() == '2')
        r.check('no_recovery_for_valid_response', not r.recovery())
        r.check('no_automatic_state_get', r.f.count('state') == 1)
    r.new_case('CORE02_cap_save_valid_http', normal)

    def uncertain(cid):
        r.open(cid); p = r.f.add('cap_save', response='malformed')
        r.cap_value(2); r.click('Сохранить правила'); r.wait(r.recovery)
        r.check('server_committed_before_invalid_response', p.finished.is_set() and r.f.state['cap']['visit'] == 2)
        r.check('all_mutating_forms_removed', not r.cap_ready() and not r.buttons('Показать мне'))
        r.check('no_automatic_post_retry', r.f.count('cap_save') == 1)
        r.f.add('state', response='malformed'); r.click('Обновить состояние'); r.wait(lambda: r.f.count('state') == 2); r.wait(r.recovery)
        r.check('malformed_get_does_not_unlock', not r.cap_ready())
        r.reload_state(); r.check('explicit_good_get_recovers_committed_state', r.cap_value() == '2' and r.f.count('state') == 3)
        r.cap_value(3); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 2); r.wait(lambda: r.f.state['cap']['visit'] == 3)
        r.check('separate_fresh_post_after_readback', r.f.count('cap_save') == 2)
    r.new_case('CORE03_uncertain_commit_bad_good_get', uncertain)

    def reopen(cid):
        r.open(cid); p = r.f.add('cap_save', hold=True)
        r.cap_value(2); r.click('Сохранить правила'); r.wait(p.started.is_set)
        before = r.f.count('state'); r.menu('outside'); r.menu('anim'); r.wait(r.recovery)
        r.check('reopen_shows_pending_message', r.js('return document.getElementById("vdContent").textContent.includes("Предыдущее сохранение ещё выполняется")'))
        r.check('no_state_get_during_previous_server_request', r.f.count('state') == before)
        r.click('Обновить состояние'); r.click('Обновить состояние'); r.pause()
        r.check('recovery_button_does_not_bypass_pending', r.f.count('state') == before and r.f.count('cap_save') == 1)
        r.check('save_button_absent_in_reopened_pending_screen', not r.cap_ready())
        r.settle(p)
        r.check('completion_does_not_automatically_post_or_get', r.f.count('state') == before and r.f.count('cap_save') == 1)
        r.reload_state(); r.check('explicit_get_after_settle_loads_commit', r.cap_value() == '2' and r.f.count('state') == before+1)
        r.cap_value(3); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 2)
        r.check('new_save_requires_new_user_click', r.f.count('cap_save') == 2)
    r.new_case('CORE04_reopen_during_cap_request', reopen)

    def tabchange(cid):
        r.open(cid); p = r.f.add('cap_save', hold=True)
        r.cap_value(2); r.click('Сохранить правила'); r.wait(p.started.is_set)
        r.tab('Праздники и сезоны'); r.tab('Пульт'); r.click('Сохранить правила'); r.pause()
        r.check('tab_return_cannot_second_post', r.f.count('cap_save') == 1)
        r.check('no_readback_while_request_pending', r.f.count('state') == 1)
        r.settle(p); r.wait(r.recovery)
        r.check('stale_view_response_enters_recovery', not r.cap_ready())
        r.reload_state(); r.check('fresh_get_shows_commit_after_tab_change', r.cap_value() == '2')
    r.new_case('CORE05_tab_change_while_cap_pending', tabchange)

    def lateget(cid):
        r.open(cid)
        r.menu('outside'); old = r.f.add('state', hold=True, snapshot=True)
        r.menu('anim'); r.wait(old.started.is_set)
        r.menu('outside'); r.menu('anim'); r.wait(r.cap_ready)
        post = r.f.add('cap_save', hold=True); r.cap_value(2); r.click('Сохранить правила'); r.wait(post.started.is_set)
        r.settle(old)
        r.check('old_mount_get_does_not_replace_new_input', r.cap_value() == '2')
        r.click('Сохранить правила'); r.pause()
        r.check('late_get_does_not_unlock_second_save', r.f.count('cap_save') == 1)
        r.settle(post); r.wait(lambda: not r.recovery() and r.cap_value() == '2')
        r.check('current_post_result_preserved', r.f.state['cap']['visit'] == 2 and r.cap_value() == '2')
        r.observe(late_get_scope='previous real CORE mount, followed by a new mount and cap request; no manual access to closure variables')
    r.new_case('CORE06_late_get_after_remount', lateget)

    def otherwrite(cid):
        from selenium.webdriver.common.by import By
        r.open(cid); p = r.f.add('box_toggle', hold=True)
        r.driver.find_element(By.CSS_SELECTOR, '[aria-label="Бокс «Independent fixture box» включён"]').click(); r.wait(p.started.is_set)
        r.menu('outside'); r.menu('anim'); r.wait(r.cap_ready)
        r.click('Сохранить правила'); r.pause()
        r.check('shared_write_counter_blocks_cap_after_remount', r.f.count('cap_save') == 0)
        r.check('other_write_still_on_server', r.f.pending_server_writes == 1)
        r.settle(p); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('write_counter_released_after_stale_completion', r.f.count('cap_save') == 1)
    r.new_case('CORE07_other_write_counter_remount', otherwrite)

    def httpfailure(cid):
        r.open(cid); r.f.add('cap_save', status=500, commit=False)
        r.cap_value(2); r.click('Сохранить правила'); r.wait(r.recovery)
        r.check('http_error_blocks_actions', not r.cap_ready())
        r.check('server_fixture_unchanged', r.f.state['cap']['visit'] == 1)
        r.reload_state(); r.cap_value(3); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 2)
        r.check('counter_released_after_exception_and_good_get', r.f.count('cap_save') == 2)
    r.new_case('CORE08_http_exception_counter_release', httpfailure)

    def transport(cid):
        r.open(cid); first = r.f.add('cap_save', hold=True, transport_close=True)
        r.cap_value(2); r.click('Сохранить правила'); r.wait(first.started.is_set); r.wait(r.recovery)
        r.check('client_failed_while_server_still_pending', not first.finished.is_set() and r.f.pending_server_writes == 1)
        r.check('no_automatic_post_retry', r.f.count('cap_save') == 1)
        r.reload_state()
        r.check('explicit_get_can_observe_old_state', r.cap_value() == '1' and not first.finished.is_set())
        second = r.f.add('cap_save', hold=True); r.cap_value(3); r.click('Сохранить правила'); r.wait(second.started.is_set)
        overlap = r.f.pending_server_writes == 2
        r.observe(server_pending_global_block=False, overlapping_server_operations_observed=overlap,
                  boundary='Rejected fetch settled the client operation before server work ended. A successful old-state GET unblocked a fresh user POST.',
                  installation_safety_requirement='Server-side serialization/operation state or an explicit documented restriction is required; client readback alone does not certify completion.')
        r.check('transport_boundary_reproduced_with_real_tcp', overlap)
        r.settle(second); r.settle(first)
        r.check('old_request_can_finish_after_new_request', r.f.state['cap']['visit'] == 2)
    r.new_case('CORE09_transport_closed_server_pending_boundary', transport, 'boundary_probe_not_global_safety_acceptance')

    def reloadboundary(cid):
        r.open(cid); first = r.f.add('cap_save', hold=True)
        r.cap_value(2); r.click('Сохранить правила'); r.wait(first.started.is_set)
        r.driver.refresh(); r.wait(r.cap_ready)
        r.check('reload_has_no_automatic_post_retry', r.f.count('cap_save') == 1)
        r.check('new_document_reads_before_old_server_finishes', r.f.count('state') == 2 and not first.finished.is_set() and r.cap_value() == '1')
        second = r.f.add('cap_save', hold=True); r.cap_value(3); r.click('Сохранить правила'); r.wait(second.started.is_set)
        r.observe(shared_lifetime_crosses_full_reload=False, overlapping_server_operations_observed=r.f.pending_server_writes == 2)
        r.check('full_reload_boundary_explicitly_observed', r.f.pending_server_writes == 2)
        r.settle(second); r.settle(first)
    r.new_case('CORE10_full_reload_boundary', reloadboundary, 'document_lifetime_boundary')

    def windowboundary(cid):
        r.open(cid); first = r.f.add('cap_save', hold=True)
        r.cap_value(2); r.click('Сохранить правила'); r.wait(first.started.is_set)
        r.driver.switch_to.new_window('window'); r.driver.get(r.base + '/admin2/?s=anim'); r.wait(r.cap_ready)
        r.check('new_window_no_automatic_post_retry', r.f.count('cap_save') == 1)
        r.check('new_window_has_independent_document_state', r.cap_value() == '1' and r.f.count('state') == 2)
        second = r.f.add('cap_save', hold=True); r.cap_value(3); r.click('Сохранить правила'); r.wait(second.started.is_set)
        r.observe(shared_lifetime_crosses_window=False, overlapping_server_operations_observed=r.f.pending_server_writes == 2)
        r.check('separate_window_boundary_explicitly_observed', r.f.pending_server_writes == 2)
        r.settle(second); r.settle(first)
    r.new_case('CORE11_separate_window_boundary', windowboundary, 'document_lifetime_boundary')


def main():
    inp = Path(os.environ.get('REVIEW_CORE_INPUT_DIR', os.environ['CLOUD_AGENT_INPUT_DIR'])).resolve()
    out = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    job = os.environ['CLOUD_AGENT_JOB_ID']
    assert os.environ['CLOUD_AGENT_STREAM_ID'] == 'stream_224b355297'
    assert os.environ['CLOUD_AGENT_REPOSITORY'] == 'Garik1974/chatgpt-cloud-agent'
    assert os.environ['CLOUD_AGENT_BRANCH'] == 'main'
    r = Reviewer(inp, out, job)
    try:
        r.setup()
        run_baseline(r)
        extra = inp / 'core_dom_extras.py'
        if extra.is_file():
            import importlib.util
            spec = importlib.util.spec_from_file_location('core_dom_extras', extra)
            module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
            module.run_extra(r)
        else:
            r.report['extra_matrix'] = 'NOT_INCLUDED_IN_THIS_RUN'
    except Exception as ex:
        r.report['execution_error'] = {'type': type(ex).__name__, 'safe_message': r.clean_message(ex)}
    finally:
        r.cleanup()
        r.report['status'] = 'HARNESS_ERROR' if r.report.get('execution_error') or r.report['harness_error_cases'] else 'FAIL' if r.report['failed_cases'] else 'PASS_FOR_DECLARED_ISOLATED_SCOPE'
        r.write_report()
        print(json.dumps({k: r.report[k] for k in ('job_id', 'status', 'total_cases', 'passed_cases', 'failed_cases', 'harness_error_cases', 'total_assertions', 'passed_assertions')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
