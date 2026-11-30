"""Passive AP003 UI/API observation; exact GET allowlist and no authentication.

Callable with one newly owned blank driver only. The immutable AP002 module is
loaded for process ownership and cleanup; its observer and JS are never called.
"""
import hashlib
import importlib.util
import json
import logging
import os
from pathlib import Path
import re
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlsplit

sys.dont_write_bytecode = True
CORE_NAME = 'ap002_read_single_check.py'
CORE_SHA256 = '9bcac335d41fa4722554730ec816b536bb965bd5ab8acfa0b194e135730804bd'
CORE_SIZE = 84516
_path = Path(__file__).resolve().parent / CORE_NAME
_bytes = _path.read_bytes()
if len(_bytes) != CORE_SIZE or hashlib.sha256(_bytes).hexdigest() != CORE_SHA256:
    raise RuntimeError('FROZEN_LIFECYCLE_HASH_MISMATCH')
_spec = importlib.util.spec_from_file_location('ap003_immutable_lifecycle', _path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
_OwnedBrowserProcess = _module._OwnedBrowserProcess
_close_owned_driver = _module._close_owned_driver
del _bytes, _module, _spec, _path

SITE = 'https://cc131013.tw1.ru'
TARGET = SITE + '/admin2/?s=alerts'
MODE = 'GET_ONLY_ALERTS_DEPENDENCY_UNAVAILABLE'
MAX_NON_GET_DISPATCHES = 0
API_PATHS = frozenset(('/admin2/api/alerts', '/api/v7/admin/alerts'))
STATIC_PREFIXES = ('/admin2/assets/', '/assets/', '/js/', '/css/', '/images/', '/fonts/')
STATIC_EXTENSIONS = frozenset(('.js', '.css', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico', '.woff', '.woff2', '.ttf', '.otf'))
LEVELS = frozenset(('', 'crash', 'alarm', 'warn', 'info'))
GROUPS = frozenset(('', 'money', 'keys', 'login', 'cred', 'tech', 'fraud', 'law', 'sys'))
REQUIRED_SOURCE_PATHS = frozenset((
    'index.php', 'admin2/api/.htaccess', 'admin2/index.php', 'admin2/_layout.php',
    'bootstrap.php', 'lib/dash/VsAdminGuard.php', 'lib/dash/VsAdminSessionBridge.php',
    'lib/dash/config59.php', 'lib/dash/VsDash.php', 'lib/dash/VsDashAccess.php',
    'lib/VsOwnerCfg.php', 'api/v7/_lk_common.php', 'api/v7/admin-notify.php',
    'lib/admin/VsAdminNotify.php', 'admin2/assets/vs-dash.min.js', 'admin2/login.php',
    'api/v7/admin-login.php', 'admin2/api/login.php', 'api/v7/admin-dash.php',
    'api/v7/admin-alerts.php', 'lib/alerts/VsAlerts.php', 'lib/dash/menu59.json',
    'admin2/assets/vs-dash-sec.min.js', 'admin2/assets/vs-dash-owner.min.js',
    'lib/hooks/59_modules.hook.php', 'lib/VsHooks.php',
    'admin2/assets/vs-dash-alerts.min.js', 'admin2/help/alerts.html',
))


class Stop(Exception):
    pass


def route_class(url):
    """Return a fixed class only. Never retain URLs, query values or headers."""
    try:
        if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 33 for c in url):
            return 'DENIED_URL'
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or parsed.hostname != 'cc131013.tw1.ru'
                or parsed.port not in (None, 443) or parsed.username is not None
                or parsed.password is not None or parsed.fragment):
            return 'DENIED_ORIGIN'
        path = parsed.path
        if '%' in path or '\\' in path or any(x in ('.', '..') for x in path.split('/')):
            return 'DENIED_PATH'
        if path in ('/admin2/login.php', '/admin/login.php', '/admin2/code.php') or 'logout' in path.lower():
            return 'DENIED_AUTH'
        pairs = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True, max_num_fields=10)
        params = dict(pairs)
        if len(pairs) != len(params):
            return 'DENIED_DUPLICATE_QUERY'
        if path == '/admin2/' and parsed.query == 's=alerts':
            return 'DOCUMENT'
        if path in API_PATHS:
            action = params.get('action')
            if action not in ('list', 'summary'):
                return 'DENIED_ALERT_ACTION'
            if action == 'summary':
                return 'SUMMARY' if params == {'action': 'summary'} else 'DENIED_ALERT_QUERY'
            if not set(params).issubset({'action', 'page', 'days', 'level', 'grp', 'status', 'bot'}):
                return 'DENIED_ALERT_QUERY'
            valid = (params.get('level', '') in LEVELS and params.get('grp', '') in GROUPS
                     and params.get('status', '') in ('', 'open', 'done')
                     and params.get('days', '7') in ('1', '7', '30', '90', '365')
                     and re.fullmatch(r'[1-9][0-9]{0,4}', params.get('page', '1')) is not None
                     and (params.get('bot', '') == '' or re.fullmatch(r'[a-z0-9_]{2,40}', params['bot']) is not None))
            return 'LIST' if valid else 'DENIED_ALERT_QUERY'
        if (path.startswith(STATIC_PREFIXES) and Path(path).suffix.lower() in STATIC_EXTENSIONS
                and re.fullmatch(r'/[A-Za-z0-9_./-]+', path)
                and all(k in ('v', 'ver', 'version', '_') and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', v)
                        for k, v in pairs)):
            return 'ALERTS_SCRIPT' if path == '/admin2/assets/vs-dash-alerts.min.js' else 'STATIC'
        return 'DENIED_OTHER'
    except Exception:
        return 'DENIED_URL'


class Guard:
    """Serialize CDP decisions, make command errors sticky before lock release."""
    def __init__(self, devtools, connection, frame, *, allow_alert_api=False):
        self.devtools, self.connection, self.frame = devtools, connection, frame
        self.allow_alert_api = allow_alert_api
        self.commands, self.state = threading.Lock(), threading.RLock()
        self.closing = self.retired = False
        self.fatal_code = None
        self.attempts, self.acknowledgments, self.blocked, self.responses = (Counter() for _ in range(4))
        self.active_errors = self.closing_errors = 0
        self.non_get_attempts = self.non_get_dispatched = 0
        self.redirects = 0

    def stop(self, code):
        with self.state:
            if not self.retired and self.fatal_code is None:
                self.fatal_code = code

    def command_error(self):
        with self.state:
            if self.retired:
                return
            if self.closing:
                self.closing_errors += 1
            else:
                self.active_errors += 1
            if self.fatal_code is None:
                self.fatal_code = 'REQUEST_GUARD_ERROR'

    def paused(self, event):
        with self.state:
            if self.retired:
                return
        try:
            method = str(event.request.method)
            kind = route_class(event.request.url)
            resource = getattr(event.resource_type, 'value', str(event.resource_type))
            main = str(event.frame_id) == self.frame
            if not self.commands.acquire(timeout=7):
                self.command_error()
                return
            try:
                with self.state:
                    if self.retired:
                        return
                    if getattr(event, 'redirected_request_id', None) is not None:
                        self.redirects += 1
                        self.stop('REDIRECT_BLOCKED')
                    if method != 'GET':
                        self.non_get_attempts += 1
                        self.stop('NON_GET_ATTEMPT_BLOCKED')
                    elif kind == 'DENIED_AUTH':
                        self.stop('AUTH_REDIRECT_BLOCKED_NO_LOGIN')
                    elif kind in ('DENIED_ALERT_ACTION', 'DENIED_ALERT_QUERY'):
                        self.stop('OUT_OF_SCOPE_ALERT_GET_BLOCKED')
                    elif kind in ('LIST', 'SUMMARY') and not self.allow_alert_api:
                        self.stop('ALERT_API_ATTEMPT_WITH_UNAVAILABLE_DEPENDENCY')
                    elif resource == 'Document' and kind != 'DOCUMENT':
                        self.stop('OUT_OF_SCOPE_DOCUMENT_BLOCKED')
                    budget = 256 if kind in ('STATIC', 'ALERTS_SCRIPT') else 1
                    allowed = (method == 'GET' and main and not self.closing and self.fatal_code is None
                               and ((kind == 'DOCUMENT' and resource == 'Document')
                                    or (self.allow_alert_api and kind in ('LIST', 'SUMMARY') and resource in ('Fetch', 'XHR'))
                                    or (kind in ('STATIC', 'ALERTS_SCRIPT') and resource in ('Script', 'Stylesheet', 'Image', 'Font', 'Other')))
                               and self.attempts[kind] < budget)
                    if allowed:
                        self.attempts[kind] += 1
                    else:
                        self.blocked[('NON_GET' if method != 'GET' else kind)] += 1
                try:
                    if allowed:
                        self.connection.execute(self.devtools.fetch.continue_request(event.request_id))
                        with self.state:
                            self.acknowledgments[kind] += 1
                    else:
                        self.connection.execute(self.devtools.fetch.fail_request(event.request_id, self.devtools.network.ErrorReason.BLOCKED_BY_CLIENT))
                except Exception:
                    self.command_error()  # Still under command lock.
            finally:
                self.commands.release()
        except Exception:
            self.command_error()

    def request(self, event):
        with self.state:
            if self.retired:
                return
            if getattr(event, 'redirect_response', None) is not None:
                self.redirects += 1
                self.stop('REDIRECT_OBSERVED')

    def response(self, event):
        try:
            kind, status = route_class(event.response.url), event.response.status
            if isinstance(status, bool) or not isinstance(status, (int, float)) or status != int(status) or not 100 <= status <= 599:
                raise Stop('INVALID_HTTP_STATUS')
            with self.state:
                if self.retired:
                    return
                if kind not in ('DOCUMENT', 'LIST', 'SUMMARY', 'STATIC', 'ALERTS_SCRIPT'):
                    self.stop('UNALLOWLISTED_RESPONSE_OBSERVED')
                    return
                self.responses[kind + ':' + str(int(status))] += 1
                if getattr(event.response, 'from_service_worker', False):
                    self.stop('SERVICE_WORKER_RESPONSE_NOT_ACCEPTED')
                if status == 404:
                    self.stop('HTTP_404_OBSERVED')
                elif 300 <= status <= 399:
                    self.stop('REDIRECT_RESPONSE_OBSERVED')
                elif status != 200 and kind in ('DOCUMENT', 'LIST', 'SUMMARY', 'ALERTS_SCRIPT'):
                    self.stop('REQUIRED_HTTP_RESPONSE_NOT_200')
        except Exception:
            self.command_error()

    def close_scope(self):
        with self.state:
            self.closing = True

    def retire_after_exit(self):
        if not self.commands.acquire(timeout=7):
            self.command_error()
            return False
        try:
            with self.state:
                self.retired = True
        finally:
            self.commands.release()
        return True

    def snapshot(self):
        with self.state:
            return {'continued_get_attempts': dict(sorted(self.attempts.items())),
                    'continued_get_acknowledgments': dict(sorted(self.acknowledgments.items())),
                    'blocked_requests': dict(sorted(self.blocked.items())),
                    'http_response_counts': dict(sorted(self.responses.items())),
                    'non_get_attempts_observed': self.non_get_attempts,
                    'non_get_dispatches': self.non_get_dispatched,
                    'get_continue_acknowledgments_complete': self.attempts == self.acknowledgments,
                    'active_error_count': self.active_errors, 'closing_error_count': self.closing_errors,
                    'redirect_count': self.redirects, 'fatal_code': self.fatal_code,
                    'retired_after_exit': self.retired}


OBSERVER_JS = r'''
(() => {
  'use strict';
  const site = 'https://cc131013.tw1.ru', routes = new Set(['/admin2/api/alerts', '/api/v7/admin/alerts']);
  const roles = new Set(['owner','accountant','admin']), levels = new Set(['crash','alarm','warn','info']);
  const groups = new Set(['money','keys','login','cred','tech','fraud','law','sys']);
  const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
  const uint = x => Number.isSafeInteger(x) && x >= 0;
  const visible = x => Boolean(x && x.getClientRects().length && getComputedStyle(x).display !== 'none' && getComputedStyle(x).visibility !== 'hidden');
  const counts = {list: {started:0,completed:0,parse_failures:0,last:null}, summary: {started:0,completed:0,parse_failures:0,last:null}};
  let listShape = null;
  function openShape(x) { return (Array.isArray(x) && x.length === 0) || (object(x) && Object.keys(x).every(k => levels.has(k) && uint(x[k]))); }
  function safeOpen(x) { const out = {}; for (const k of levels) out[k] = x[k] || 0; return out; }
  function summarize(action, data, status, redirected) {
    const base = {http_status: status, response_ok: status >= 200 && status <= 299, redirected: Boolean(redirected), json_shape_valid:false};
    if (!object(data) || Object.prototype.hasOwnProperty.call(data,'error') || !openShape(data.open)) return base;
    if (action === 'summary') {
      if (!uint(data.today) || !roles.has(data.role) || typeof data.fin !== 'boolean' || data.fin !== (data.role !== 'admin')) return base;
      return Object.assign(base, {json_shape_valid:true, open:safeOpen(data.open), last_24_hours_total:data.today, role:data.role, fin:data.fin});
    }
    if (!Array.isArray(data.rows) || data.rows.length > 30 || !uint(data.total) || !uint(data.page) || data.page < 1 || !uint(data.pages) ||
        data.pages !== Math.ceil(data.total / 30) || data.rows.length > data.total) return base;
    let previous = Infinity; const seen = new Set(), minimal = [];
    for (const row of data.rows) {
      if (!object(row) || !uint(row.id) || row.id < 1 || row.id >= previous || seen.has(row.id) || !uint(row.repeat) ||
          !levels.has(row.level) || !groups.has(row.grp) || !['new','seen','ack'].includes(row.status) ||
          !['at','bot','title','who','did','mail'].every(k => typeof row[k] === 'string')) return base;
      previous = row.id; seen.add(row.id); minimal.push({level:row.level,status:row.status});
    }
    listShape = minimal;
    return Object.assign(base, {json_shape_valid:true,row_count:data.rows.length,total:data.total,page:data.page,pages:data.pages,open:safeOpen(data.open),ids_unique_descending:true});
  }
  const nativeFetch = window.fetch.bind(window);
  window.fetch = function(input, init) {
    let action = null;
    try {
      const u = new URL(typeof input === 'string' || input instanceof URL ? String(input) : input.url, location.href);
      const method = String(init && init.method || input && input.method || 'GET').toUpperCase();
      if (method === 'GET' && u.origin === site && routes.has(u.pathname) && ['list','summary'].includes(u.searchParams.get('action'))) action = u.searchParams.get('action');
    } catch (_) {}
    const promise = nativeFetch(input, init);
    if (action) {
      counts[action].started++;
      promise.then(response => response.clone().text().then(text => {
        if (text.length > 262144) throw new Error('BODY_LIMIT');
        const safe = summarize(action, JSON.parse(text), response.status, response.redirected);
        counts[action].last = safe; counts[action].completed++;
      })).catch(() => { counts[action].parse_failures++; });
    }
    return promise;
  };
  function snapshot() {
    const roots = document.querySelectorAll('[data-vd-root]'), root = roots.length === 1 ? roots[0] : null;
    const box = document.querySelector('#vdContent'), feed = box && box.querySelector('.vda-feed');
    const rows = feed ? Array.from(feed.querySelectorAll('button.vda-row')) : [];
    const tabs = box ? Array.from(box.querySelectorAll('[role="tablist"][aria-label="Разделы тревог"] [role="tab"]')) : [];
    const p = feed && feed.querySelector('p.vd-mute');
    const empty = Boolean(p && visible(p) && ['Нерешённых событий нет — всё спокойно.','Событий за выбранный период нет.'].includes(p.textContent.trim()));
    const listMatches = listShape !== null && rows.length === listShape.length && (rows.length ? rows.every((n,i) => visible(n) &&
      Boolean(n.querySelector('.vda-lv--' + listShape[i].level)) && n.classList.contains('is-open') ===
      (listShape[i].status !== 'ack' && ['crash','alarm'].includes(listShape[i].level))) : empty);
    const summary = counts.summary.last;
    const tiles = box ? Array.from(box.querySelectorAll('.vd-tiles .vd-tile__v')) : [];
    const values = summary && summary.json_shape_valid ? [summary.open.crash,summary.open.alarm,summary.open.warn,summary.last_24_hours_total] : null;
    const api = root && root.getAttribute('data-alerts-api');
    const role = root && root.getAttribute('data-role');
    const readiness = root && root.getAttribute('data-alerts-catalog-ready');
    const unavailable = box ? Array.from(box.querySelectorAll('[data-alerts-unavailable="catalog"][role="status"]')) : [];
    const queryOK = location.origin === site && location.pathname === '/admin2/' && location.search === '?s=alerts' && !location.hash;
    return {exact_target:queryOK,document_ready_state:document.readyState,root_count:roots.length,page_role:roles.has(role)?role:'UNRECOGNIZED',view_as_active:Boolean(root && root.getAttribute('data-viewas')),
      data_screen_alerts:Boolean(root && root.getAttribute('data-screen') === 'alerts'),data_demo_present:Boolean(root && root.hasAttribute('data-demo')),
      catalog_readiness:['0','1'].includes(readiness)?readiness:'UNOBSERVED',unavailable_marker_count:unavailable.length,visible_unavailable_marker_count:unavailable.filter(visible).length,
      alerts_api_path:routes.has(api)?api:null,api_attribute_missing:!api,
      module_style_count:document.querySelectorAll('#vdaCss').length,
      module_script_count:Array.from(document.querySelectorAll('script[src]')).filter(n => {try {const u=new URL(n.src);return u.origin===site && u.pathname==='/admin2/assets/vs-dash-alerts.min.js';} catch(_){return false;}}).length,
      dash_registration_function_present:Boolean(window.VSDash && typeof window.VSDash.registerScreen === 'function'),
      fallback_marker_count:box?box.querySelectorAll('.vs-soon').length:0,feed_count:box?box.querySelectorAll('.vda-feed').length:0,
      alerts_tab_count:tabs.length,selected_feed_tab_count:tabs.filter(n=>n.getAttribute('data-tab')==='feed' && n.getAttribute('aria-selected')==='true').length,
      filter_count:box?box.querySelectorAll('.vda-fl select').length:0,visible_feed_row_count:rows.filter(visible).length,feed_row_count:rows.length,
      button_count:box?box.querySelectorAll('button').length:0,dialog_count:document.querySelectorAll('[role="dialog"]').length,
      visible_password_or_code_count:Array.from(document.querySelectorAll('input[type="password"],input[autocomplete="one-time-code"]')).filter(visible).length,
      error_note_count:box?box.querySelectorAll('.vd-note--bad').length:0,empty_state_visible:empty,
      list_render_structure_matches:listMatches,summary_tile_count:tiles.length,summary_tiles_match:Boolean(values && tiles.length===4 && tiles.every((n,i)=>n.textContent.trim()===String(values[i]))),
      service_worker_controller_present:Boolean(navigator.serviceWorker && navigator.serviceWorker.controller),
      list:counts.list,summary:counts.summary,field_values_read:false,csrf_values_read:false,alert_text_exported:false};
  }
  Object.defineProperty(window,'__ap003ReadOnlyObservation',{value:Object.freeze({snapshot}),writable:false,configurable:false});
})();
'''


def safe_snapshot(value):
    """Reject unexpected types; export only the observer's fixed field allowlist."""
    if not isinstance(value, dict):
        return None
    result = {}
    for key in ('exact_target', 'view_as_active', 'data_screen_alerts', 'data_demo_present', 'api_attribute_missing',
                'dash_registration_function_present', 'empty_state_visible', 'list_render_structure_matches',
                'summary_tiles_match', 'service_worker_controller_present'):
        if type(value.get(key)) is not bool:
            raise Stop('DOM_OBSERVER_SHAPE_INVALID')
        result[key] = value[key]
    for key in ('root_count', 'module_style_count', 'module_script_count', 'fallback_marker_count', 'feed_count',
                'alerts_tab_count', 'selected_feed_tab_count', 'filter_count', 'visible_feed_row_count', 'feed_row_count',
                'button_count', 'dialog_count', 'visible_password_or_code_count', 'error_note_count', 'summary_tile_count'):
        if type(value.get(key)) is not int or not 0 <= value[key] <= 10000:
            raise Stop('DOM_OBSERVER_SHAPE_INVALID')
        result[key] = value[key]
    for key in ('unavailable_marker_count', 'visible_unavailable_marker_count'):
        if type(value.get(key)) is not int or not 0 <= value[key] <= 100:
            raise Stop('DOM_OBSERVER_SHAPE_INVALID')
        result[key] = value[key]
    result['catalog_readiness'] = value.get('catalog_readiness') if value.get('catalog_readiness') in ('0', '1') else 'UNOBSERVED'
    result['page_role'] = value.get('page_role') if value.get('page_role') in ('owner', 'accountant', 'admin') else 'UNRECOGNIZED'
    result['alerts_api_path'] = value.get('alerts_api_path') if value.get('alerts_api_path') in API_PATHS else None
    result['document_ready_state'] = value.get('document_ready_state') if value.get('document_ready_state') in ('loading', 'interactive', 'complete') else 'UNOBSERVED'
    for action in ('list', 'summary'):
        source = value.get(action)
        if not isinstance(source, dict):
            raise Stop('API_OBSERVER_SHAPE_INVALID')
        result[action] = {}
        for key in ('started', 'completed', 'parse_failures'):
            if type(source.get(key)) is not int or not 0 <= source[key] <= 100:
                raise Stop('API_OBSERVER_SHAPE_INVALID')
            result[action][key] = source[key]
        raw = source.get('last')
        if raw is None:
            result[action]['last'] = None
            continue
        if not isinstance(raw, dict) or type(raw.get('http_status')) is not int or not 100 <= raw['http_status'] <= 599:
            raise Stop('API_OBSERVER_SHAPE_INVALID')
        safe = {'http_status': raw['http_status']}
        for key in ('response_ok', 'redirected', 'json_shape_valid'):
            if type(raw.get(key)) is not bool:
                raise Stop('API_OBSERVER_SHAPE_INVALID')
            safe[key] = raw[key]
        if raw['json_shape_valid']:
            keys = ('row_count', 'total', 'page', 'pages') if action == 'list' else ('last_24_hours_total',)
            for key in keys:
                if type(raw.get(key)) is not int or not 0 <= raw[key] <= 9007199254740991:
                    raise Stop('API_OBSERVER_SHAPE_INVALID')
                safe[key] = raw[key]
            opened = raw.get('open')
            if not isinstance(opened, dict) or set(opened) != LEVELS - {''} or any(type(n) is not int or not 0 <= n <= 9007199254740991 for n in opened.values()):
                raise Stop('API_OBSERVER_SHAPE_INVALID')
            safe['open'] = opened
            if action == 'summary':
                if raw.get('role') not in ('owner', 'accountant', 'admin') or type(raw.get('fin')) is not bool:
                    raise Stop('API_OBSERVER_SHAPE_INVALID')
                safe.update(role=raw['role'], fin=raw['fin'])
            else:
                safe['ids_unique_descending'] = raw.get('ids_unique_descending') is True
        result[action]['last'] = safe
    return result


def preflight_valid(evidence):
    raw = (Path(os.environ['CLOUD_AGENT_INPUT_DIR']) / 'SOURCE_PINS.json').read_bytes()
    manifest = json.loads(raw)
    rows = manifest.get('files')
    if (manifest.get('schema') != 'viksale-ap003-browser-source-pins/v1'
            or manifest.get('expected_catalog_state') != 'ABSENT'
            or manifest.get('require_fresh_pre_post_server_match') is not True
            or not isinstance(rows, list) or len(rows) != len(REQUIRED_SOURCE_PATHS)
            or {r.get('path') for r in rows if isinstance(r, dict)} != REQUIRED_SOURCE_PATHS):
        return False
    expected = {r['path']: (r['size_bytes'], r['sha256']) for r in rows}
    observed = {r['path']: (r.get('size_bytes'), r.get('sha256')) for r in evidence.get('files', [])}
    return (evidence.get('all_match') is True and evidence.get('matched_count') == len(expected)
            and evidence.get('manifest_sha256') == hashlib.sha256(raw).hexdigest() and observed == expected
            and evidence.get('catalog_dependency', {}).get('presence') == 'absent'
            and evidence.get('catalog_dependency', {}).get('complete_parent_listing_verified') is True)


def unavailable_complete(dom, network):
    """Current bound run: dependency ABSENT, so no alerts API request is allowed."""
    if not dom or network['fatal_code'] or network['non_get_attempts_observed'] or not network['get_continue_acknowledgments_complete']:
        return False
    if not all(network['http_response_counts'].get(k + ':200') == 1 for k in ('DOCUMENT', 'ALERTS_SCRIPT')):
        return False
    for action in ('list', 'summary'):
        record = dom[action]
        if (any(record[k] != 0 for k in ('started', 'completed', 'parse_failures')) or record['last'] is not None
                or network['continued_get_attempts'].get(action.upper(), 0) != 0
                or network['blocked_requests'].get(action.upper(), 0) != 0):
            return False
    return (dom['exact_target'] and dom['document_ready_state'] == 'complete' and dom['root_count'] == 1
            and dom['page_role'] == 'owner' and not dom['view_as_active'] and not dom['data_demo_present']
            and dom['data_screen_alerts'] and dom['alerts_api_path'] in API_PATHS
            and dom['catalog_readiness'] == '0' and dom['unavailable_marker_count'] == 1
            and dom['visible_unavailable_marker_count'] == 1 and dom['fallback_marker_count'] == 0
            and dom['module_style_count'] == 1 and dom['module_script_count'] == 1
            and dom['dash_registration_function_present'] and dom['feed_count'] == 0
            and dom['alerts_tab_count'] == 0 and dom['filter_count'] == 0 and dom['button_count'] == 0
            and dom['summary_tile_count'] == 0 and dom['dialog_count'] == 0
            and dom['visible_password_or_code_count'] == 0 and dom['error_note_count'] == 0
            and not dom['service_worker_controller_present'])


def observation_complete(dom, network):
    """Future functional predicate only; never used by this ABSENT-bound run."""
    if not dom or network['fatal_code'] or network['non_get_attempts_observed'] or not network['get_continue_acknowledgments_complete']:
        return False
    if not all(network['http_response_counts'].get(k + ':200') == 1 for k in ('DOCUMENT', 'ALERTS_SCRIPT', 'LIST', 'SUMMARY')):
        return False
    for action in ('list', 'summary'):
        record = dom[action]
        last = record['last']
        if (record['started'] != 1 or record['completed'] != 1 or record['parse_failures'] != 0 or not last
                or last['http_status'] != 200 or not last['response_ok'] or not last['json_shape_valid'] or last['redirected']):
            return False
    role = dom['summary']['last']['role']
    return (dom['exact_target'] and dom['catalog_readiness'] == '1' and dom['document_ready_state'] == 'complete' and dom['root_count'] == 1 and dom['page_role'] == role
            and not dom['view_as_active'] and not dom['data_demo_present'] and dom['data_screen_alerts']
            and dom['alerts_api_path'] in API_PATHS and dom['module_style_count'] == 1 and dom['module_script_count'] == 1
            and dom['dash_registration_function_present'] and dom['fallback_marker_count'] == 0 and dom['feed_count'] == 1
            and dom['alerts_tab_count'] == (4 if role == 'admin' else 5) and dom['selected_feed_tab_count'] == 1
            and dom['filter_count'] == 4 and dom['dialog_count'] == 0 and dom['visible_password_or_code_count'] == 0
            and dom['error_note_count'] == 0 and not dom['service_worker_controller_present']
            and dom['list']['last']['page'] == 1 and dom['list']['last']['row_count'] <= 30
            and dom['list']['last']['ids_unique_descending'] is True
            and dom['list']['last']['row_count'] == dom['feed_row_count']
            and dom['list_render_structure_matches'] and dom['summary_tiles_match'])


def observe_owned_driver(driver, source_evidence=None, *, owns_driver=False, launch_started_at_utc=None):
    if not owns_driver:
        raise Stop('OWNED_DRIVER_REQUIRED')
    for name in ('selenium', 'urllib3', 'websocket'):
        logging.getLogger(name).disabled = True
    logging.disable(logging.CRITICAL)
    report = {'schema': 'viksale-ap003-read-only-observation/v1', 'mode': MODE,
              'started_at_utc': datetime.now(timezone.utc).isoformat(), 'status': 'NOT_STARTED',
              'target': TARGET, 'navigation_attempted': False, 'browser_started': True,
              'automatic_authentication_actions': 0, 'manual_authentication_allowance': 0,
              'positive_read_allowance': 0, 'maximum_non_get_dispatches': 0,
              'business_mutating_requests_authored_by_worker': 0, 'direct_database_calls': 0,
              'site_file_writes': 0, 'cookie_api_calls': 0, 'raw_data_exports': 0,
              'email_send_actions_authored_by_worker': 0, 'screenshots': 0,
              'standard_rate_bookkeeping_known': True, 'all_site_database_writes_claimed_zero': False,
              'source_preflight_confirmed': False, 'source_postflight_required': True,
              'expected_catalog_presence': 'absent', 'expected_catalog_readiness': '0',
              'functional_alerts_module_confirmed': False, 'api_role_observed': False,
              'observer_sha256': hashlib.sha256(OBSERVER_JS.encode()).hexdigest(),
              'frozen_lifecycle_sha256': CORE_SHA256, 'core_observer_invoked': False,
              'narrow_observation_confirmed': False, 'full_ap003_acceptance': False, 'dom': None}
    connection = owned_process = guard = None
    try:
        if not isinstance(source_evidence, dict) or not preflight_valid(source_evidence):
            raise Stop('FRESH_SOURCE_PINS_REQUIRED')
        report['source_preflight_confirmed'] = True
        report['source_manifest_sha256'] = source_evidence['manifest_sha256']
        if driver.current_url not in ('data:,', 'about:blank', 'chrome://newtab/', 'chrome://new-tab-page/') or len(driver.window_handles) != 1:
            raise Stop('ONE_OWNED_BLANK_TARGET_REQUIRED')
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(5)
        owned_process = _OwnedBrowserProcess(driver, launch_started_at_utc, report['started_at_utc'])
        config = getattr(driver.command_executor, 'client_config', None)
        if not isinstance(getattr(config, 'websocket_timeout', None), (int, float)):
            raise Stop('BOUNDED_CDP_STARTUP_UNAVAILABLE')
        config.websocket_timeout = 5
        devtools, connection = driver.start_devtools()
        if not isinstance(getattr(connection, 'response_wait_timeout', None), (int, float)):
            raise Stop('BOUNDED_CDP_COMMAND_UNAVAILABLE')
        connection.response_wait_timeout = 5
        current = driver.execute_cdp_cmd('Target.getTargetInfo', {})['targetInfo']['targetId']
        if str(connection.execute(devtools.target.get_target_info()).target_id) != current:
            raise Stop('CDP_TARGET_ATTACHMENT_MISMATCH')
        frame = driver.execute_cdp_cmd('Page.getFrameTree', {})['frameTree']['frame']['id']
        if not isinstance(frame, str) or not frame:
            raise Stop('MAIN_FRAME_UNAVAILABLE')
        guard = Guard(devtools, connection, frame, allow_alert_api=False)
        connection.add_callback(devtools.fetch.RequestPaused, guard.paused)
        connection.add_callback(devtools.network.RequestWillBeSent, guard.request)
        connection.add_callback(devtools.network.ResponseReceived, guard.response)
        connection.execute(devtools.network.enable())
        connection.execute(devtools.fetch.enable(patterns=[devtools.fetch.RequestPattern(url_pattern='*', request_stage=devtools.fetch.RequestStage.REQUEST)], handle_auth_requests=False))
        report['strict_get_guard_installed_before_navigation'] = True
        driver.execute_cdp_cmd('Network.setBypassServiceWorker', {'bypass': True})
        driver.execute_cdp_cmd('Network.setCacheDisabled', {'cacheDisabled': True})
        driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': OBSERVER_JS})
        from selenium.common.exceptions import TimeoutException, WebDriverException
        report['navigation_attempted'] = True
        try:
            driver.get(TARGET)
        except (TimeoutException, WebDriverException):
            report['navigation_command_failed_or_timed_out'] = True
        deadline = time.monotonic() + 18
        while time.monotonic() < deadline:
            network = guard.snapshot()
            if network['fatal_code']:
                break
            report['dom'] = safe_snapshot(driver.execute_script('return window.__ap003ReadOnlyObservation ? window.__ap003ReadOnlyObservation.snapshot() : null;'))
            dom = report['dom']
            if dom and (not dom['exact_target'] or dom['visible_password_or_code_count'] or dom['view_as_active']):
                guard.stop('AUTH_OR_PAGE_SCOPE_STOP_NO_LOGIN')
                break
            if dom and dom['root_count'] == 1 and dom['catalog_readiness'] == '1':
                guard.stop('CATALOG_READINESS_CHANGED_STOP')
                break
            if unavailable_complete(dom, network):
                report['narrow_observation_confirmed'] = True
                break
            time.sleep(0.2)
        report['status'] = (guard.snapshot()['fatal_code'] or ('INSTALLED_UI_DEPENDENCY_UNAVAILABLE_VERIFIED'
                            if report['narrow_observation_confirmed'] else 'AP003_OBSERVATION_INCOMPLETE'))
    except Exception as error:
        report['status'] = str(error) if isinstance(error, Stop) else 'EXECUTION_ERROR'
        report['error_type'] = type(error).__name__
    finally:
        if guard:
            guard.close_scope()
        _close_owned_driver(driver, connection, owned_process, report)
        cleanup = report.get('cleanup', {})
        clean = cleanup.get('owned_process_exit_confirmed') is True and cleanup.get('owned_process_termination_attempted') is False
        if guard and cleanup.get('owned_process_exit_confirmed'):
            guard.retire_after_exit()
        report['network'] = guard.snapshot() if guard else None
        if guard and report['network']['fatal_code']:
            report['narrow_observation_confirmed'] = False
            report['status'] = report['network']['fatal_code']
        if not clean:
            report['narrow_observation_confirmed'] = False
            if report['navigation_attempted']:
                report['status'] = 'OWNED_BROWSER_CLEANUP_NOT_NORMAL'
        if guard and (guard.snapshot()['active_error_count'] or guard.snapshot()['closing_error_count'] or not guard.snapshot()['retired_after_exit']):
            report['narrow_observation_confirmed'] = False
            report['status'] = 'REQUEST_GUARD_OR_RETIREMENT_ERROR'
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        report['limits'] = [
            'Current scope is catalog ABSENT/readiness0: controlled-page document/assets only, all alerts API requests blocked, no login or clicks.',
            'Verified unavailable UI is not a functional alerts backend pass. Catalog presence changes stop this run; no rule activation or future normal-branch permission is implied.',
            'List/summary are separate observations. Open counts are global for the role; list totals use its filters. Last-24-hours total is not a calendar-day total.',
            'Rows may be fewer than total because unknown catalog codes are skipped. UI comparison uses counts and level/open structure, not alert text.',
            'Module registration is inferred from its script, injected style and rendered unavailable marker; registry internals are not modified.',
            'Known GET rate bookkeeping writes are not business actions and are not independently measured. No zero-all-DML claim.',
            'Guard remains until owned process exit. Existing background targets are outside the measurement. Fresh source postflight is required by the launcher.',
        ]
        output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']) / 'AP003_READ_ONLY_OBSERVATION.json'
        with output.open('x', encoding='utf-8', newline='\n') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write('\n')
    return report


if __name__ == '__main__':
    raise SystemExit('Callable only. No browser started.')
