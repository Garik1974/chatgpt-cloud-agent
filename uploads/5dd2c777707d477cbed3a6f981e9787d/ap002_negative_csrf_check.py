"""Addressed AP-002 owner list baseline and two authorized negative CSRF requests.

Prepared callable module. Caller supplies a newly owned blank driver after the actual profile preflight.
No login, clicks, valid notification/settings payloads, screenshots, HAR, DOM export,
cookie access, real CSRF lookup, or raw response/body/header export is performed.
The two fixed invalid POSTs are one-shot exceptions to the non-GET guard.
"""
import base64
from html.parser import HTMLParser
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
REPOSITORY = 'Garik1974/chatgpt-cloud-agent'
BRANCH = 'main'
TARGET = SITE + '/admin2/?s=notify'
NOTIFY_PATHS = ('/admin2/api/notify', '/api/v7/admin/notify')
DASH_PATHS = ('/admin2/api/dash', '/api/v7/admin/dash')
SAFE_ROLES = ('owner', 'admin', 'ads', 'moder', 'moderator', 'accountant', 'support', 'editor')

SOURCE_COMMIT = '15529107f3b1da19ea20a094385e883d4c29f47f'
EXPECTED_SOURCE_PINS = {'index.php': {'size_bytes': 57639, 'sha256': '660d351e7bb78318631739c2be528651bc384bff827f1ddbb0f24ab3f36ff4f9'}, 'admin2/api/.htaccess': {'size_bytes': 715, 'sha256': '80176d5c876aca8cef68dd2d91eed1b381cdec0cd5ded7b0e6dfb302df0a3ef5'}, 'admin2/index.php': {'size_bytes': 9579, 'sha256': '8e1259ecb899fa268e46ed30f546e54c3f47299b0e1310f983b0b7b5ca6d23e0'}, 'admin2/_layout.php': {'size_bytes': 16102, 'sha256': 'c357a1702cafa072d0c9f0ed9662b2a065999daf6e13ffc98396936db1a5bcec'}, 'bootstrap.php': {'size_bytes': 8737, 'sha256': 'b41f24a6737392a24e783ea776b6735e2329cf08358563ce3578cefceb574413'}, 'lib/dash/VsAdminGuard.php': {'size_bytes': 84770, 'sha256': '117fa19e601dec6baa11cd6b8270ba008217dc2bf25d4d9b3dfa03ec5ad4cf6b'}, 'lib/dash/VsAdminSessionBridge.php': {'size_bytes': 6623, 'sha256': '6e6c61db526f6c15930616bd26572fcdeb9a4c00fa1289a47de22b18e5bb48cc'}, 'lib/dash/config59.php': {'size_bytes': 28754, 'sha256': '23435344b4f4d1f586c12c47080bc6d880c82d2eca346a27a1812b797431c42a'}, 'lib/dash/VsDash.php': {'size_bytes': 57918, 'sha256': 'e1faa8395a23333cb2bfe278c7756737d50de71f95c9bea47a7e4bde547ed1e2'}, 'lib/dash/VsDashAccess.php': {'size_bytes': 42848, 'sha256': '3fbd199c209d958091fc0bbab369791672210e688fdf5d6d063849b4105e34bc'}, 'lib/VsOwnerCfg.php': {'size_bytes': 9539, 'sha256': '671618465b3b9d1dd46d79a75516beaaa9aff1bc6a036762aec5986866b2ee07'}, 'api/v7/_lk_common.php': {'size_bytes': 27998, 'sha256': '91a998cc064f2a5e99e075f64a0d060795d648fc37fcaa23324ecc91c7724bf4'}, 'api/v7/admin-notify.php': {'size_bytes': 4176, 'sha256': 'bc4177607f4e46f193ad6303437e32d584ffa78760fe0626012208db8b5c89eb'}, 'lib/admin/VsAdminNotify.php': {'size_bytes': 14350, 'sha256': '27b74ad5e395eacd5b6bebc674b9b1982cdf8e0ca89d03b457a0cecb7db4ce9b'}, 'admin2/assets/vs-dash.min.js': {'size_bytes': 194145, 'sha256': 'd3aa5532b564c29492c326e1c317868214cf62ecfab9cfe2fc4952b5a9fc9742'}}

OBSERVER_JS = r"""
(() => {
  'use strict';
  if (window.__ap002ReadOnlyObservation) return;
  const origin = 'https://cc131013.tw1.ru';
  const notifyPaths = new Set(['/admin2/api/notify', '/api/v7/admin/notify']);
  const roles = new Set(['owner', 'admin', 'ads', 'moder', 'moderator', 'accountant', 'support', 'editor']);
  const errorCodes = new Set(['AUTH_REQUIRED', 'AUTH', 'UNAUTHORIZED', 'LOGIN_REQUIRED', 'CODE_REQUIRED', 'FORBIDDEN', 'VIEW_ONLY', 'METHOD', 'NOT_FOUND', 'NOT_AVAILABLE', 'SERVER']);
  const observation = { started: true, list_get_observed: 0, list_fetch_failed: 0, list_json_failed: 0, latest: null };
  const own = (object, key) => object !== null && typeof object === 'object' && Object.prototype.hasOwnProperty.call(object, key);
  const integer = value => Number.isSafeInteger(value) && value >= 0;
  const visible = node => Boolean(node && node.getClientRects().length && getComputedStyle(node).visibility !== 'hidden' && getComputedStyle(node).display !== 'none');
  const normalizedRole = value => roles.has(value) ? value : 'UNRECOGNIZED';
  function safeApi(value, kind) {
    try {
      if (!value || typeof value !== 'string') return null;
      const url = new URL(value, location.href);
      const expected = kind === 'notify' ? notifyPaths : new Set(['/admin2/api/dash', '/api/v7/admin/dash']);
      return url.origin === origin && expected.has(url.pathname) && !url.search && !url.hash ? url.pathname : 'UNRECOGNIZED';
    } catch (_) { return 'UNRECOGNIZED'; }
  }
  function isListGet(input, init) {
    try {
      const request = typeof Request === 'function' && input instanceof Request;
      const method = String(init && init.method || (request ? input.method : 'GET')).toUpperCase();
      const url = new URL(request ? input.url : String(input), location.href);
      return method === 'GET' && url.origin === origin && notifyPaths.has(url.pathname) && url.searchParams.get('action') === 'list' ? url.pathname : null;
    } catch (_) { return null; }
  }
  function summarize(data, response, apiPath) {
    const object = data !== null && typeof data === 'object' && !Array.isArray(data);
    const items = object && Array.isArray(data.items) ? data.items : null;
    const validItem = item => item !== null && typeof item === 'object' && !Array.isArray(item)
      && Number.isSafeInteger(item.id) && item.id > 0
      && typeof item.kind === 'string' && typeof item.severity === 'string'
      && typeof item.title === 'string' && (item.text === null || typeof item.text === 'string')
      && typeof item.link === 'string' && typeof item.created_at === 'string'
      && typeof item.label === 'string' && typeof item.is_read === 'boolean';
    let sameEndpoint = false;
    try { const url = new URL(response.url); sameEndpoint = url.origin === origin && url.pathname === apiPath && url.searchParams.get('action') === 'list' && !response.redirected; } catch (_) {}
    const code = object && data.error && typeof data.error === 'object' ? data.error.code : null;
    return {
      status: Number.isInteger(response.status) ? response.status : 0,
      ok: Boolean(response.ok), api_path: apiPath, response_same_endpoint: sameEndpoint,
      body_is_object: object, items_is_array: Boolean(items), items_count: items ? items.length : null,
      item_field_types_valid: items ? items.every(validItem) : false,
      unread_is_nonnegative_integer: object && integer(data.unread),
      last_id_is_nonnegative_integer: object && integer(data.last_id),
      last_id_matches_initial_list: Boolean(items && integer(data.last_id) && data.last_id === (items.length ? items[0].id : 0)),
      content_type_is_json: /^(?:application\/json)(?:\s*;|$)/i.test(response.headers.get('content-type') || ''),
      rows_field_present: own(data, 'rows'), settings_field_present: own(data, 'settings'),
      settings_is_object: own(data, 'settings') && data.settings !== null && typeof data.settings === 'object' && !Array.isArray(data.settings),
      error_field_present: own(data, 'error'), error_code_class: code === null ? null : (errorCodes.has(code) ? code : 'OTHER_CODE'),
      payload_values_exported: false
    };
  }
  const nativeFetch = window.fetch;
  if (typeof nativeFetch === 'function') {
    window.fetch = function(input, init) {
      const path = isListGet(input, init);
      const promise = nativeFetch.apply(this, arguments);
      if (path) {
        observation.list_get_observed++;
        promise.then(response => {
          try {
            response.clone().json().then(data => {
              observation.latest = summarize(data, response, path);
            }, () => { observation.list_json_failed++; });
          } catch (_) { observation.list_json_failed++; }
        }, () => { observation.list_fetch_failed++; });
      }
      // The original promise and original response are returned untouched.
      return promise;
    };
  }
  function snapshot() {
    const root = document.querySelector('[data-vd-root]');
    const main = document.getElementById('vdContent');
    const card = main && main.querySelector('section.vd-card[aria-label="Заявки и события"]');
    const h1 = document.querySelector('#vdTop h1');
    const passwords = Array.from(document.querySelectorAll('input[type="password"]'));
    const dialogs = Array.from(document.querySelectorAll('[role="dialog"]'));
    const codeGate = dialogs.some(dialog => visible(dialog) && Array.from(dialog.querySelectorAll('h2,h3')).some(title => title.textContent.trim() === 'Код из письма'));
    const p = location.pathname;
    let pageClass = 'OTHER_PATH';
    if (location.origin !== origin) pageClass = 'OTHER_ORIGIN';
    else if (p === '/admin2/login.php' || p === '/admin/login.php') pageClass = 'LOGIN';
    else if ((p === '/admin2/' || p === '/admin2/index.php') && new URL(location.href).searchParams.get('s') === 'notify') pageClass = 'NOTIFY';
    const rowCount = card ? card.querySelectorAll('.vd-ntf').length : 0;
    const empty = Boolean(card && Array.from(card.querySelectorAll('p.vd-mute')).some(node => node.textContent === 'Новых заявок нет — всё разобрано.'));
    const data = {
      page_class: pageClass,
      root_present: Boolean(root), main_present: Boolean(main), notification_card_present: Boolean(card),
      screen_is_notify: Boolean(root && root.getAttribute('data-screen') === 'notify'),
      heading_is_notify: Boolean(h1 && h1.textContent.trim() === 'Заявки и уведомления'),
      page_role_attribute: root ? normalizedRole(root.getAttribute('data-role')) : null,
      view_as_active: Boolean(root && root.getAttribute('data-viewas')),
      view_as_role: root && root.getAttribute('data-viewas') ? normalizedRole(root.getAttribute('data-viewas')) : null,
      notify_api: root ? safeApi(root.getAttribute('data-notify-api'), 'notify') : null,
      dash_api: root ? safeApi(root.getAttribute('data-api'), 'dash') : null,
      password_input_visible: passwords.some(visible), code_gate_visible: codeGate,
      rendered_item_count: rowCount,
      rendered_visible_item_count: card ? Array.from(card.querySelectorAll('.vd-ntf')).filter(visible).length : 0,
      empty_message_present: empty,
      read_all_button_present: Boolean(card && main && Array.from(main.querySelectorAll('button')).some(node => node.textContent.trim() === 'Прочитать всё')),
      api_error_block_present: Boolean(main && main.querySelector('.vd-note--bad')),
      loading_message_present: Boolean(card && Array.from(card.querySelectorAll('p.vd-mute')).some(node => node.textContent === 'Загружаем…')),
      service_worker_controller_present: Boolean(navigator.serviceWorker && navigator.serviceWorker.controller),
      observation: {
        started: observation.started,
        list_get_observed: observation.list_get_observed,
        list_fetch_failed: observation.list_fetch_failed,
        list_json_failed: observation.list_json_failed,
        latest: observation.latest
      }
    };
    return data;
  }
  Object.defineProperty(window, '__ap002ReadOnlyObservation', { value: Object.freeze({ snapshot }), configurable: false });
})();
"""


CSRF_CASES = {
    'read_missing_token': {
        'url': SITE + '/admin2/api/notify?action=read',
        'body': '{"ids":[]}', 'test_token': None,
    },
    'settings_invalid_token': {
        'url': SITE + '/admin2/api/notify?action=settings',
        'body': '{"email_to":"@"}', 'test_token': 'AP002_NEGATIVE_CSRF_INVALID',
    },
}
CSRF_SAFE_CODES = frozenset(('CSRF', 'AUTH', 'AUTH_REQUIRED', 'TWOFA', 'CODE_REQUIRED',
                             'VIEW_ONLY', 'FORBIDDEN', 'BAD_IDS', 'BAD_EMAIL', 'METHOD',
                             'RATE_LIMIT', 'NOT_FOUND', 'SERVER', 'OTHER_CODE'))

# This separate closure is installed before the unchanged ordinary-list observer
# and before site scripts. It neither reads a real token nor uses the site's Et/At.
CSRF_NATIVE_JS = r"""
(() => {
  'use strict';
  const origin = 'https://cc131013.tw1.ru';
  const nativeFetch = window.fetch.bind(window);
  const nativeJson = Response.prototype.json;
  const nativeHeaderGet = Headers.prototype.get;
  const cases = Object.freeze({
    read_missing_token: Object.freeze({url: origin + '/admin2/api/notify?action=read', body: '{"ids":[]}'}),
    settings_invalid_token: Object.freeze({url: origin + '/admin2/api/notify?action=settings', body: '{"email_to":"@"}'})
  });
  const codes = new Set(['CSRF', 'AUTH', 'AUTH_REQUIRED', 'TWOFA', 'CODE_REQUIRED', 'VIEW_ONLY',
    'FORBIDDEN', 'BAD_IDS', 'BAD_EMAIL', 'METHOD', 'RATE_LIMIT', 'NOT_FOUND', 'SERVER']);
  const attempted = new Set();
  let readAccepted = false;
  async function run(caseId) {
    const spec = cases[caseId];
    if (!spec || attempted.has(caseId) || (caseId === 'settings_invalid_token' && !readAccepted))
      return {completed: false, transport_error: 'SEQUENCE_NOT_ALLOWED'};
    attempted.add(caseId);
    const root = document.querySelector('[data-vd-root]');
    if (location.origin !== origin || !['/admin2/', '/admin2/index.php'].includes(location.pathname)
        || new URL(location.href).searchParams.get('s') !== 'notify' || !root
        || root.getAttribute('data-role') !== 'owner' || root.getAttribute('data-viewas')
        || root.getAttribute('data-notify-api') !== '/admin2/api/notify')
      return {completed: false, transport_error: 'OWNER_PAGE_NOT_CONFIRMED'};
    const headers = {Accept: 'application/json', 'Content-Type': 'application/json'};
    if (caseId === 'settings_invalid_token') headers['X-CSRF-Token'] = 'AP002_NEGATIVE_CSRF_INVALID';
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await nativeFetch(spec.url, {method: 'POST', credentials: 'same-origin',
        headers, body: spec.body, redirect: 'error', signal: controller.signal});
      const summary = {completed: true, http_status: response.status,
        response_same_endpoint: response.url === spec.url && !response.redirected,
        content_type_is_json: /^application\/json(?:\s*;|$)/i.test(nativeHeaderGet.call(response.headers, 'content-type') || ''),
        json_parsed: false, body_is_object: false, error_code_class: null};
      try {
        const data = await nativeJson.call(response);
        summary.json_parsed = true;
        summary.body_is_object = data !== null && typeof data === 'object' && !Array.isArray(data);
        const code = summary.body_is_object && data.error && typeof data.error === 'object' ? data.error.code : null;
        summary.error_code_class = code === null ? null : (codes.has(code) ? code : 'OTHER_CODE');
      } catch (_) { summary.json_parsed = false; }
      if (caseId === 'read_missing_token') readAccepted = summary.http_status === 403
        && summary.response_same_endpoint && summary.content_type_is_json && summary.json_parsed
        && summary.body_is_object && summary.error_code_class === 'CSRF';
      return summary;
    } catch (_) {
      return {completed: false, transport_error: controller.signal.aborted ? 'FETCH_TIMEOUT' : 'FETCH_ERROR'};
    } finally { clearTimeout(timer); }
  }
  Object.defineProperty(window, '__ap002NegativeCsrf', {value: Object.freeze({run}), configurable: false});
})();
"""

CSRF_INVOKE_JS = r"""
const done = arguments[arguments.length - 1];
if (!window.__ap002NegativeCsrf) done({completed: false, transport_error: 'HELPER_UNAVAILABLE'});
else window.__ap002NegativeCsrf.run(arguments[0]).then(done,
  () => done({completed: false, transport_error: 'HELPER_ERROR'}));
"""


class _NegativeCsrfGuard:
    """Two bounded one-shot allowances; all identifiers remain only in memory."""

    def __init__(self, lock, counters):
        self.lock, self.counters = lock, counters
        self.armed = None
        self.deadline = 0
        self.records = {}

    def arm(self, case_id):
        with self.lock:
            if self.armed or case_id in self.records or self.counters['active_error_count']:
                raise CheckFailure('CSRF_ARM_NOT_ALLOWED')
            if case_id not in CSRF_CASES:
                raise CheckFailure('CSRF_CASE_NOT_ALLOWED')
            if case_id == 'settings_invalid_token' and not self.records.get('read_missing_token', {}).get('accepted'):
                raise CheckFailure('FIRST_CSRF_REJECTION_NOT_CONFIRMED')
            self.records[case_id] = {'spent': False, 'continue_attempted': 0, 'continued': 0, 'shape_matches': False,
                                     'network_id': None, 'network_response_count': 0,
                                     'network_status': None, 'network_url_matches': False,
                                     'network_from_service_worker': False, 'accepted': False,
                                     'rejection': None}
            self.armed, self.deadline = case_id, time.monotonic() + 12

    def disarm(self):
        with self.lock:
            self.armed = None
            self.deadline = 0

    def inspect_and_consume(self, event):
        with self.lock:
            case_id = self.armed
            if not case_id or time.monotonic() > self.deadline or self.counters['active_error_count']:
                return None
            spec, record = CSRF_CASES[case_id], self.records[case_id]
            request = event.request
            # Only these predicates are read before the exact armed POST match.
            if str(request.method).upper() != 'POST' or request.url != spec['url']:
                return None
            if record['spent']:
                record['rejection'] = 'DUPLICATE_POST_BLOCKED'
                return None
            # Select only public test fields. Never iterate header values or read
            # Cookie/Authorization, and never serialize the request object.
            if getattr(request, 'post_data', None) != spec['body']:
                record['rejection'] = 'TEST_BODY_MISMATCH'
                return None
            headers = request.headers
            selected = {'accept': [], 'content-type': [], 'x-csrf-token': []}
            for name in headers.keys():
                lower = str(name).lower()
                if lower in selected:
                    selected[lower].append(name)
            if any(len(selected[name]) != 1 or headers[selected[name][0]] != 'application/json'
                   for name in ('accept', 'content-type')):
                record['rejection'] = 'TEST_PUBLIC_HEADER_MISMATCH'
                return None
            token_names = selected['x-csrf-token']
            if spec['test_token'] is None:
                if token_names:  # Presence only: do not read an unwanted token.
                    record['rejection'] = 'UNEXPECTED_TOKEN_HEADER'
                    return None
            elif len(token_names) != 1 or headers[token_names[0]] != spec['test_token']:
                record['rejection'] = 'TEST_TOKEN_HEADER_MISMATCH'
                return None
            network_id = getattr(event, 'network_id', None)
            if network_id is None:
                record['rejection'] = 'NETWORK_ID_UNAVAILABLE'
                return None
            # Atomic consumption BEFORE continue_request; no failure restores it.
            record.update(spent=True, shape_matches=True, network_id=network_id)
            return case_id

    def mark_continue_attempted(self, case_id):
        with self.lock:
            self.records[case_id]['continue_attempted'] += 1

    def mark_continued(self, case_id):
        with self.lock:
            self.records[case_id]['continued'] += 1

    def observe_response(self, event, status):
        with self.lock:
            for case_id, record in self.records.items():
                if record['network_id'] is not None and event.request_id == record['network_id']:
                    record['network_response_count'] += 1
                    record['network_status'] = status
                    record['network_url_matches'] = event.response.url == CSRF_CASES[case_id]['url']
                    record['network_from_service_worker'] = getattr(event.response, 'from_service_worker', False) is True

    def snapshot(self, case_id):
        with self.lock:
            record = self.records[case_id]
            return {'one_shot_budget_consumed': record['spent'], 'continued_post_count': record['continued'],
                    'continue_commands_attempted': record['continue_attempted'],
                    'exact_post_url_body_public_headers_matched': record['shape_matches'],
                    'post_method_confirmed': record['spent'],
                    'network_id_available': record['network_id'] is not None,
                    'network_response_count': record['network_response_count'],
                    'network_http_status': record['network_status'],
                    'network_response_url_matches': record['network_url_matches'],
                    'network_from_service_worker': record['network_from_service_worker'],
                    'guard_rejection': record['rejection']}

    def accept(self, case_id):
        with self.lock:
            self.records[case_id]['accepted'] = True


def _safe_csrf_fetch_result(value):
    value = value if isinstance(value, dict) else {}
    status = value.get('http_status')
    code = value.get('error_code_class')
    transport = value.get('transport_error')
    safe_transports = ('SEQUENCE_NOT_ALLOWED', 'OWNER_PAGE_NOT_CONFIRMED', 'FETCH_TIMEOUT', 'FETCH_ERROR',
                       'HELPER_UNAVAILABLE', 'HELPER_ERROR', 'WEBDRIVER_SCRIPT_ERROR')
    result = {key: value.get(key) is True for key in ('completed', 'response_same_endpoint',
              'content_type_is_json', 'json_parsed', 'body_is_object')}
    result.update(http_status=status if type(status) is int and 100 <= status <= 599 else None,
                  error_code_class=code if code in CSRF_SAFE_CODES else (None if code is None else 'OTHER_CODE'),
                  transport_error=transport if transport in safe_transports else (None if transport is None else 'OTHER_ERROR'))
    return result


def _csrf_case_accepted(fetch_result, guard_result, active_errors):
    return (not active_errors and fetch_result['completed'] and fetch_result['http_status'] == 403
            and all(fetch_result[key] for key in ('response_same_endpoint', 'content_type_is_json', 'json_parsed', 'body_is_object'))
            and fetch_result['error_code_class'] == 'CSRF' and not fetch_result['transport_error']
            and guard_result['one_shot_budget_consumed'] and guard_result['continue_commands_attempted'] == 1
            and guard_result['continued_post_count'] == 1
            and guard_result['exact_post_url_body_public_headers_matched'] and guard_result['post_method_confirmed']
            and guard_result['network_id_available'] and guard_result['network_response_count'] == 1
            and guard_result['network_http_status'] == 403 and guard_result['network_response_url_matches']
            and not guard_result['network_from_service_worker'] and not guard_result['guard_rejection'])


def _run_negative_csrf(driver, guard, counts, result):
    # Caller installs this mutable record before any operation. Partial evidence
    # remains available if arming, timeout configuration or later work raises.
    result.update({'status': 'STARTED', 'attempt_count': 0, 'accepted_count': 0, 'cases': [],
              'fetch_timeout_seconds': 8, 'webdriver_script_timeout_seconds': 12,
              'network_correlation_wait_seconds': 2, 'no_retries': True,
              'actual_token_read': False, 'raw_payloads_exported': False, 'acceptance_confirmed': False})
    try:
        driver.set_script_timeout(12)
        for case_id in CSRF_CASES:
            if counts()['active_error_count']:
                result['status'] = 'GUARD_ERROR_NOT_ACCEPTED'
                break
            guard.arm(case_id)
            try:
                result['attempt_count'] += 1
                # No CDP lock is held during the HTTP WebDriver wait.
                value = driver.execute_async_script(CSRF_INVOKE_JS, case_id)
                fetch_result = _safe_csrf_fetch_result(value)
                del value
            except Exception:
                fetch_result = _safe_csrf_fetch_result({'transport_error': 'WEBDRIVER_SCRIPT_ERROR'})
            finally:
                guard.disarm()
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                evidence = guard.snapshot(case_id)
                if ((evidence['network_response_count'] and evidence['continued_post_count'])
                        or counts()['active_error_count'] or not fetch_result['completed']):
                    break
                time.sleep(0.05)
            evidence = guard.snapshot(case_id)
            accepted = _csrf_case_accepted(fetch_result, evidence, counts()['active_error_count'])
            result['cases'].append({'case_id': case_id, 'fetch': fetch_result, 'guard_and_network': evidence,
                                    'expected_rejection_observed': accepted})
            if not accepted:
                result['status'] = 'UNEXPECTED_RESULT_STOPPED_WITHOUT_RETRY'
                break
            guard.accept(case_id)
            result['accepted_count'] += 1
        if result['accepted_count'] == 2:
            result['status'] = 'TWO_NEGATIVE_CSRF_REJECTIONS_OBSERVED'
        result['acceptance_confirmed'] = result['accepted_count'] == 2
    finally:
        guard.disarm()
        if result['status'] == 'STARTED':
            result['status'] = 'INTERRUPTED_PARTIAL_RESULT_NOT_ACCEPTED'
    return result


class CheckFailure(Exception):
    pass


def category(url):
    """Classify only known safe routes; never return an arbitrary URL/query."""
    parsed = urlsplit(str(url))
    if parsed.scheme != 'https' or parsed.hostname != 'cc131013.tw1.ru':
        return 'other_origin_or_scheme'
    values = parse_qs(parsed.query, keep_blank_values=True)
    action = values.get('action', [''])[0]
    if parsed.path == '/admin2/' and values.get('s', [''])[0] == 'notify':
        return 'notify_document'
    if parsed.path in ('/admin2/login.php', '/admin/login.php'):
        return 'login_document'
    if parsed.path in NOTIFY_PATHS:
        return 'notify_' + action if action in ('list', 'read', 'settings') else 'notify_other_action'
    if parsed.path in DASH_PATHS:
        return 'dash_' + action if action in ('badges', 'code_send', 'code_check') else 'dash_other_action'
    if parsed.path.startswith(('/admin2/assets/', '/css/', '/js/', '/img/', '/images/')):
        return 'same_origin_asset'
    return 'other_same_origin'


def safe_method(value):
    value = str(value).upper()
    return value if value in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS') else 'OTHER'


def outcome(dom, guard):
    """Determine list-contract/render evidence; role attribution is reported separately."""
    if guard['active_error_count']:
        return 'REQUEST_GUARD_ERROR'
    if not dom:
        return 'OBSERVATION_NOT_AVAILABLE'
    observed = dom.get('observation') or {}
    response = observed.get('latest') or {}
    if dom.get('page_class') == 'LOGIN' or dom.get('password_input_visible') or dom.get('code_gate_visible'):
        return 'AUTH_REQUIRED'
    if response.get('status') == 401 or response.get('error_code_class') in ('AUTH_REQUIRED', 'AUTH', 'UNAUTHORIZED', 'LOGIN_REQUIRED', 'CODE_REQUIRED'):
        return 'AUTH_REQUIRED'
    if dom.get('page_role_attribute') == 'editor':
        return 'EDITOR_UNSUPPORTED_403_OBSERVED' if response.get('status') == 403 else 'EDITOR_FLOW_NOT_ACCEPTED'
    if response.get('status') == 403:
        return 'ACCESS_DENIED'
    if dom.get('page_class') != 'NOTIFY' or not dom.get('root_present') or not dom.get('screen_is_notify'):
        return 'EXPECTED_PAGE_NOT_CONFIRMED'
    if dom.get('page_role_attribute') not in SAFE_ROLES:
        return 'ROLE_NOT_CONFIRMED'
    if dom.get('notify_api') not in NOTIFY_PATHS or dom.get('dash_api') not in DASH_PATHS:
        return 'API_BASE_NOT_CONFIRMED'
    if dom['notify_api'].rsplit('/', 1)[0] != dom['dash_api'].rsplit('/', 1)[0]:
        return 'API_BASE_MISMATCH'
    if observed.get('list_fetch_failed') or observed.get('list_json_failed'):
        return 'LIST_RESPONSE_UNAVAILABLE'
    if not response:
        return 'LIST_RESPONSE_NOT_OBSERVED'
    required = ('body_is_object', 'items_is_array', 'item_field_types_valid', 'unread_is_nonnegative_integer', 'last_id_is_nonnegative_integer', 'response_same_endpoint', 'content_type_is_json', 'last_id_matches_initial_list')
    if response.get('status') != 200 or response.get('error_field_present') or response.get('rows_field_present') or not all(response.get(key) for key in required):
        return 'LIST_CONTRACT_NOT_CONFIRMED'
    if response.get('api_path') != dom['notify_api']:
        return 'LIST_API_BASE_MISMATCH'
    if not dom.get('heading_is_notify') or not dom.get('notification_card_present') or not dom.get('read_all_button_present') or dom.get('api_error_block_present'):
        return 'LIST_RENDER_NOT_CONFIRMED'
    count = response.get('items_count')
    if not isinstance(count, int) or not 0 <= count <= 30 or dom.get('rendered_item_count') != count:
        return 'LIST_RENDER_COUNT_MISMATCH'
    if (count == 0) != bool(dom.get('empty_message_present')):
        return 'LIST_EMPTY_STATE_MISMATCH'
    if count and dom.get('rendered_visible_item_count') != count:
        return 'LIST_RENDER_VISIBILITY_NOT_CONFIRMED'
    if dom.get('service_worker_controller_present'):
        return 'SERVICE_WORKER_SCOPE_NOT_ACCEPTED'
    return 'LIST_READ_OBSERVED_WITH_NON_GET_GUARD'



class _DocumentRoleParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.roots = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'data-vd-root' not in attrs:
            return
        # Keep only role enums and screen/API predicates, never values such as
        # name, email, CSRF or arbitrary HTML. At most two roots are retained.
        role = attrs.get('data-role')
        view_as = attrs.get('data-viewas')
        self.roots.append({
            'page_role_attribute': role if role in SAFE_ROLES else 'UNRECOGNIZED',
            'view_as_active': bool(view_as),
            'view_as_role': view_as if view_as in SAFE_ROLES else ('UNRECOGNIZED' if view_as else None),
            'screen_is_notify': attrs.get('data-screen') == 'notify',
            'notify_api': attrs.get('data-notify-api') if attrs.get('data-notify-api') in NOTIFY_PATHS else 'UNRECOGNIZED',
        })
        if len(self.roots) > 2:
            raise CheckFailure('DOCUMENT_ROOT_AMBIGUOUS')


def summarize_document_body(payload, http_status):
    if not isinstance(payload, dict) or not isinstance(payload.get('body'), str):
        return {'observed': False, 'reason': 'DOCUMENT_BODY_UNAVAILABLE'}
    raw = payload['body']
    if len(raw) > 2_800_000:
        return {'observed': False, 'reason': 'DOCUMENT_BODY_SIZE_LIMIT'}
    if payload.get('base64Encoded'):
        body = base64.b64decode(raw, validate=True).decode('utf-8', errors='replace')
    else:
        body = raw
    if len(body.encode('utf-8')) > 2_000_000:
        return {'observed': False, 'reason': 'DOCUMENT_BODY_SIZE_LIMIT'}
    parser = _DocumentRoleParser()
    parser.feed(body)
    return {'observed': True, 'http_status': http_status, 'root_count': len(parser.roots),
            'root': parser.roots[0] if len(parser.roots) == 1 else None,
            'raw_body_exported': False}


def summarize_source_evidence(evidence):
    result = {'fresh_server_read_asserted': False, 'required_file_count': len(EXPECTED_SOURCE_PINS),
              'matching_file_count': 0, 'all_required_pins_match': False}
    if not isinstance(evidence, dict) or evidence.get('server_read_verified') is not True:
        return result
    result['fresh_server_read_asserted'] = True
    rows = evidence.get('files')
    if not isinstance(rows, list):
        return result
    indexed = {}
    for row in rows:
        if isinstance(row, dict) and row.get('path') in EXPECTED_SOURCE_PINS:
            if row['path'] in indexed:
                return result
            indexed[row['path']] = row
    for path, expected in EXPECTED_SOURCE_PINS.items():
        actual = indexed.get(path) or {}
        if actual.get('size_bytes') == expected['size_bytes'] and actual.get('sha256') == expected['sha256']:
            result['matching_file_count'] += 1
    result['all_required_pins_match'] = result['matching_file_count'] == len(EXPECTED_SOURCE_PINS)
    result['source_project_commit'] = SOURCE_COMMIT
    return result


def attribute_effective_role(dom, document, source_summary, list_confirmed):
    """Bounded inference from verified emission + the same vsdAdmin API chain.

    The API has no explicit role field. Owner-only settings presence provides
    an independent shape signal, while settings values never leave the page.
    The optional HTTP-document evidence strengthens, but does not add a gate
    beyond the requested source-grounded attribution.
    """
    result = {'status': 'NOT_ESTABLISHED', 'source_grounded': False,
              'api_explicit_role_field_observed': False,
              'inferred_notify_role': None, 'settings_values_exported': False,
              'scope': 'Current page and adjacent ordinary list GET only; no cross-role authorization or write acceptance.'}
    if not list_confirmed or not dom:
        result['reason'] = 'LIST_NOT_CONFIRMED'
        return result
    role = dom.get('page_role_attribute')
    if role not in SAFE_ROLES or role == 'editor':
        result['reason'] = 'PAGE_ROLE_NOT_SUPPORTED'
        return result
    if not source_summary.get('all_required_pins_match'):
        result['reason'] = 'FRESH_SOURCE_PINS_NOT_CONFIRMED'
        return result
    if dom.get('view_as_active') and dom.get('view_as_role') != role:
        result['reason'] = 'PAGE_VIEW_AS_INCONSISTENT'
        return result
    root = document.get('root') if isinstance(document, dict) else None
    server_document_seen = bool(document and document.get('observed') and document.get('http_status') == 200 and document.get('root_count') == 1 and root)
    if document and document.get('observed'):
        if not server_document_seen or any(root.get(key) != dom.get(key) for key in ('page_role_attribute', 'view_as_active', 'view_as_role', 'screen_is_notify', 'notify_api')):
            result['reason'] = 'HTTP_DOCUMENT_DOM_ATTRIBUTE_MISMATCH'
            return result
    latest = (dom.get('observation') or {}).get('latest') or {}
    normalized = 'moder' if role == 'moderator' else role
    owner_shape = latest.get('settings_field_present') is True and latest.get('settings_is_object') is True
    if (normalized == 'owner' and not owner_shape) or (normalized != 'owner' and latest.get('settings_field_present')):
        result['reason'] = 'ROLE_PAYLOAD_SHAPE_MISMATCH'
        return result
    result.update(status='SOURCE_GROUNDED_ROLE_INFERENCE', source_grounded=True,
                  inferred_notify_role=normalized,
                  page_effective_role=role,
                  server_document_attributes_observed=server_document_seen,
                  owner_only_settings_shape_observed=owner_shape,
                  basis='Fresh source pins, server-emitted data-role/data-viewas and the shared vsdAdmin role resolution; moderator maps to moder in notify API.')
    return result


def _utc_filetime_ticks(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise CheckFailure('OWNED_BROWSER_LAUNCH_TIME_REQUIRED')
    delta = value.astimezone(timezone.utc) - datetime(1601, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 10_000_000 + delta.microseconds * 10


def _validate_owned_browser_identity(pid, image, created, launch_start, observed_at, same_session, handle_pid):
    # Only the locally launched main-browser capability is eligible. No PID
    # discovery or command-line/profile inspection is performed here.
    import ntpath
    if type(pid) is not int or not 0 < pid <= 0xFFFFFFFF or handle_pid != pid:
        raise CheckFailure('OWNED_BROWSER_PID_NOT_CONFIRMED')
    if not isinstance(image, str) or ntpath.basename(image).casefold() != 'chrome.exe':
        raise CheckFailure('OWNED_BROWSER_EXECUTABLE_NOT_CONFIRMED')
    if not launch_start <= created <= observed_at or not same_session:
        raise CheckFailure('OWNED_BROWSER_CREATION_OR_SESSION_MISMATCH')


class _OwnedBrowserProcess:
    """Pin one newly launched Chrome process before navigation, by kernel HANDLE.

    The handle keeps termination tied to this process object, not a later PID
    lookup. Raw PID, path, creation time and capabilities are never reported.
    """
    def __init__(self, driver, launch_started_at_utc, observed_at_utc):
        if sys.platform != 'win32':
            raise CheckFailure('OWNED_BROWSER_WINDOWS_HANDLE_REQUIRED')
        import ctypes
        from ctypes import wintypes
        self._ctypes, self._wintypes = ctypes, wintypes
        self._kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self._handle = None
        self._kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.GetProcessId.argtypes = [wintypes.HANDLE]
        self._kernel.GetProcessId.restype = wintypes.DWORD
        self._kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        self._kernel.GetProcessTimes.restype = wintypes.BOOL
        self._kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
        self._kernel.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.ProcessIdToSessionId.restype = wintypes.BOOL
        self._kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._kernel.WaitForSingleObject.restype = wintypes.DWORD
        self._kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self._kernel.TerminateProcess.restype = wintypes.BOOL
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel.CloseHandle.restype = wintypes.BOOL
        caps = driver.capabilities
        self._pid = caps.get('goog:processID') if isinstance(caps, dict) else None
        if not isinstance(caps, dict) or caps.get('browserName') != 'chrome' or type(self._pid) is not int or not 0 < self._pid <= 0xFFFFFFFF:
            raise CheckFailure('LOCAL_CHROMEDRIVER_MAIN_PID_REQUIRED')
        start = _utc_filetime_ticks(launch_started_at_utc)
        observed = _utc_filetime_ticks(observed_at_utc)
        if start > observed:
            raise CheckFailure('OWNED_BROWSER_LAUNCH_INTERVAL_INVALID')
        # PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE.
        self._handle = self._kernel.OpenProcess(0x00100000 | 0x1000 | 0x0001, False, self._pid)
        if not self._handle:
            raise CheckFailure('OWNED_BROWSER_HANDLE_UNAVAILABLE')
        try:
            self._created = self._creation_time()
            self._image = self._image_path()
            _validate_owned_browser_identity(
                self._pid, self._image, self._created, start, observed,
                self._session(self._pid) == self._session(os.getpid()),
                int(self._kernel.GetProcessId(self._handle)))
            if self.wait_for_exit(0):
                raise CheckFailure('OWNED_BROWSER_ALREADY_EXITED')
        except BaseException:
            self.close()
            raise

    def _creation_time(self):
        times = [self._wintypes.FILETIME() for _ in range(4)]
        if not self._kernel.GetProcessTimes(self._handle, *(self._ctypes.byref(value) for value in times)):
            raise CheckFailure('OWNED_BROWSER_CREATION_QUERY_FAILED')
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime

    def _image_path(self):
        length = self._wintypes.DWORD(32768)
        value = self._ctypes.create_unicode_buffer(length.value)
        if not self._kernel.QueryFullProcessImageNameW(self._handle, 0, value, self._ctypes.byref(length)):
            raise CheckFailure('OWNED_BROWSER_IMAGE_QUERY_FAILED')
        return value.value

    def _session(self, pid):
        value = self._wintypes.DWORD()
        if not self._kernel.ProcessIdToSessionId(pid, self._ctypes.byref(value)):
            raise CheckFailure('OWNED_BROWSER_SESSION_QUERY_FAILED')
        return value.value

    def wait_for_exit(self, timeout_ms):
        result = int(self._kernel.WaitForSingleObject(self._handle, timeout_ms))
        if result == 0:
            return True
        if result == 258:
            return False
        raise CheckFailure('OWNED_BROWSER_EXIT_WAIT_FAILED')

    def terminate_and_wait(self, result):
        if self.wait_for_exit(0):
            return True
        # Recheck the retained object; never reopen by PID or terminate children.
        if (int(self._kernel.GetProcessId(self._handle)) != self._pid
                or self._creation_time() != self._created
                or self._image_path().casefold() != self._image.casefold()):
            raise CheckFailure('OWNED_BROWSER_HANDLE_IDENTITY_CHANGED')
        result['owned_process_termination_attempted'] = True
        result['owned_process_termination_returned'] = bool(self._kernel.TerminateProcess(self._handle, 0xA002))
        # A successful call is asynchronous. A racing natural exit may also
        # make TerminateProcess return false, so the HANDLE is authoritative.
        return self.wait_for_exit(10000)

    def close(self):
        if self._handle:
            self._kernel.CloseHandle(self._handle)
            self._handle = None


def _close_owned_driver(driver, connection, owned_process, report):
    """Close the owned browser before allowing Selenium to detach the guard."""
    result = {'http_quit_attempted': False, 'http_quit_acknowledged': False,
              'owned_process_handle_prepared': owned_process is not None,
              'owned_process_exit_confirmed': False,
              'owned_process_termination_attempted': False,
              'owned_process_termination_returned': False,
              'cdp_connection_close_attempted': False, 'status': 'NOT_STARTED'}
    report['cleanup'] = result
    config = None
    old_timeout = None
    try:
        from selenium.webdriver.remote.command import Command
        config = getattr(getattr(driver, 'command_executor', None), 'client_config', None)
        if config is None or not hasattr(config, 'timeout'):
            raise CheckFailure('BOUNDED_HTTP_QUIT_TIMEOUT_API_UNAVAILABLE')
        old_timeout = config.timeout
        config.timeout = 5
        try:
            # Do NOT call driver.quit() first: Selenium versions may close the
            # start_devtools websocket before issuing DELETE /session.
            result['http_quit_attempted'] = True
            driver.execute(Command.QUIT)
            result['http_quit_acknowledged'] = True
        finally:
            config.timeout = old_timeout
    except Exception as error:
        result['http_quit_error_type'] = type(error).__name__
    if owned_process is not None:
        try:
            exited = owned_process.wait_for_exit(1500 if result['http_quit_acknowledged'] else 0)
            if not exited:
                exited = owned_process.terminate_and_wait(result)
            result['owned_process_exit_confirmed'] = exited
        except Exception as error:
            result['owned_process_cleanup_error_type'] = type(error).__name__
    safe_to_release = result['owned_process_exit_confirmed'] or (
        owned_process is None and result['http_quit_acknowledged'] and not report['navigation_attempted'])
    if not safe_to_release:
        # The ordinary failure path above is self-contained. This branch means
        # the OS itself did not confirm termination, or pre-navigation cleanup
        # could not finish. Never disguise it as a completed observation and
        # never explicitly detach a potentially live controlled target.
        result['status'] = 'OWNED_BROWSER_EXIT_UNCONFIRMED'
        report['observation_status_before_cleanup_failure'] = report['status']
        report['status'] = 'OWNED_BROWSER_CLEANUP_FAILED'
        return
    result['status'] = ('OWNED_BROWSER_EXIT_CONFIRMED' if owned_process is not None
                        else 'PRE_NAVIGATION_HTTP_QUIT_ACKNOWLEDGED')
    try:
        # The browser process has exited (or no site navigation occurred and
        # the protocol acknowledged closure); wrapper cleanup can now detach.
        if config is not None:
            config.timeout = 5
        driver.quit()
        report['webdriver_quit_returned'] = True
    except Exception as error:
        report['quit_error_type'] = type(error).__name__
    finally:
        if config is not None:
            config.timeout = old_timeout
    if connection is not None:
        result['cdp_connection_close_attempted'] = True
        try:
            connection.close()
        except Exception:
            pass
    if owned_process is not None:
        owned_process.close()


def observe_owned_driver(driver, source_evidence=None, *, owns_driver=False, launch_started_at_utc=None):
    report = {
        'schema': 'viksale-ap002-owner-list-negative-csrf/v1',
        'job_id': os.environ.get('CLOUD_AGENT_JOB_ID'), 'stream_id': os.environ.get('CLOUD_AGENT_STREAM_ID'),
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'NOT_STARTED', 'target': TARGET,
        'source_project_commit': SOURCE_COMMIT,
        'observer_sha256': hashlib.sha256(OBSERVER_JS.encode()).hexdigest(),
        'csrf_native_helper_sha256': hashlib.sha256(CSRF_NATIVE_JS.encode()).hexdigest(),
        'browser_started': False, 'navigation_attempted': False, 'webdriver_quit_returned': False,
        'user_actions_executed': 0, 'manual_or_automatic_login_attempted': False,
        'new_explicit_api_requests_by_test': 0, 'cookie_api_calls': 0,
        'raw_data_exports': 0, 'screenshots': 0,
        'all_site_database_writes_claimed_zero': False,
        'allowed_get_side_effects': 'Ordinary existing cache/rate/audit bookkeeping may occur; not disabled, inspected or counted by this browser observation.',
        'application_read_settings_post_executed_by_test': False,
        'guard_scope': 'Controlled page target before navigation; GET unchanged. All non-GET blocked except one exact fixed POST per authorized CSRF case after owner/no-view-as baseline; the settings case requires observed 403/CSRF for read. Authentication POSTs remain blocked.',
        'service_worker_bypassed_for_controlled_page': False,
        'auth_functions_modified': False, 'full_page_acceptance': False,
        'php_or_installation_validation_by_this_script': False,
        'dom': None,
        'baseline_status': 'NOT_OBSERVED',
        'csrf': {'status': 'NOT_RUN', 'attempt_count': 0, 'accepted_count': 0, 'acceptance_confirmed': False, 'cases': []}
    }
    if not owns_driver:
        raise CheckFailure('OWNED_DRIVER_REQUIRED')
    connection = None
    owned_process = None
    command_lock = threading.Lock()
    counter_lock = threading.Lock()
    counters = {'continued_get': Counter(), 'blocked_non_get': Counter(), 'response_status_counts': Counter(), 'active_error_count': 0, 'closing_error_count': 0}
    csrf_guard = _NegativeCsrfGuard(counter_lock, counters)
    closing = threading.Event()
    document_response = {'request_id': None, 'status': None}
    report['source_evidence'] = {'fresh_server_read_asserted': False, 'all_required_pins_match': False}
    report['http_document'] = {'observed': False, 'reason': 'DOCUMENT_RESPONSE_NOT_CAPTURED'}
    report['runtime_profile_preflight'] = 'CALLER_OWNED; this module does not find, launch, attach or change a profile'
    report['browser_started'] = True
    report['driver_created_by_caller'] = True

    def counts():
        with counter_lock:
            return {
                'continued_get': dict(sorted(counters['continued_get'].items())),
                'blocked_non_get': dict(sorted(counters['blocked_non_get'].items())),
                'response_status_counts': dict(sorted(counters['response_status_counts'].items())),
                'active_error_count': counters['active_error_count'],
                'closing_error_count': counters['closing_error_count'],
                'blocked_non_get_total': sum(counters['blocked_non_get'].values())
            }

    try:
        report['source_evidence'] = summarize_source_evidence(source_evidence)
        from selenium.common.exceptions import TimeoutException
        if driver.current_url not in ('data:,', 'about:blank', 'chrome://newtab/', 'chrome://new-tab-page/'):
            raise CheckFailure('OWNED_BLANK_TARGET_REQUIRED')
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(5)
        if len(driver.window_handles) != 1:
            raise CheckFailure('MULTIPLE_WINDOWS_SCOPE_NOT_ACCEPTED')
        owned_process = _OwnedBrowserProcess(driver, launch_started_at_utc, report['started_at_utc'])
        report['owned_browser_process_identity_verified_before_navigation'] = True
        if not callable(getattr(driver, 'start_devtools', None)):
            raise CheckFailure('CDP_CALLBACK_API_UNAVAILABLE')
        client_config = getattr(driver.command_executor, 'client_config', None)
        if not isinstance(getattr(client_config, 'websocket_timeout', None), (int, float)):
            raise CheckFailure('BOUNDED_CDP_STARTUP_TIMEOUT_API_UNAVAILABLE')
        client_config.websocket_timeout = 5
        devtools, connection = driver.start_devtools()
        if not isinstance(getattr(connection, 'response_wait_timeout', None), (int, float)):
            raise CheckFailure('BOUNDED_CDP_TIMEOUT_API_UNAVAILABLE')
        connection.response_wait_timeout = 5
        report['cdp_response_timeout_seconds'] = 5
        report['cdp_callback_lock_timeout_seconds'] = 7
        current_target = driver.execute_cdp_cmd('Target.getTargetInfo', {})['targetInfo']['targetId']
        attached_target = connection.execute(devtools.target.get_target_info())
        if str(attached_target.target_id) != current_target:
            raise CheckFailure('CDP_TARGET_ATTACHMENT_MISMATCH')
        report['controlled_target_verified'] = True

        def request_paused(event):
            # Only the armed exact test POST permits its fixed body/public test
            # headers to be compared. Never read Cookie/Authorization values or
            # supply replacement headers, method, URL, body, or responses.
            try:
                method = str(event.request.method).upper()
                route = category(event.request.url)
                if not command_lock.acquire(timeout=7):
                    raise CheckFailure('CDP_CALLBACK_LOCK_TIMEOUT')
                try:
                    if method == 'GET':
                        connection.execute(devtools.fetch.continue_request(event.request_id))
                        with counter_lock:
                            counters['continued_get'][route] += 1
                    else:
                        case_id = None if closing.is_set() else csrf_guard.inspect_and_consume(event)
                        if case_id is not None:
                            csrf_guard.mark_continue_attempted(case_id)
                            connection.execute(devtools.fetch.continue_request(event.request_id))
                            csrf_guard.mark_continued(case_id)
                        else:
                            connection.execute(devtools.fetch.fail_request(event.request_id, devtools.network.ErrorReason.BLOCKED_BY_CLIENT))
                            with counter_lock:
                                counters['blocked_non_get'][safe_method(method) + ':' + route] += 1
                finally:
                    command_lock.release()
            except Exception:
                # A failed handler never falls back to continuing the request.
                with counter_lock:
                    counters['closing_error_count' if closing.is_set() else 'active_error_count'] += 1

        def response_received(event):
            try:
                route = category(event.response.url)
                status = int(event.response.status)
                if not 100 <= status <= 599:
                    return
                csrf_guard.observe_response(event, status)
                with counter_lock:
                    counters['response_status_counts'][route + ':' + str(status)] += 1
                    kind = getattr(event, 'type_', None)
                    kind = getattr(kind, 'value', str(kind))
                    if route == 'notify_document' and kind == 'Document':
                        document_response['request_id'] = event.request_id
                        document_response['status'] = status
            except Exception:
                with counter_lock:
                    counters['closing_error_count' if closing.is_set() else 'active_error_count'] += 1

        connection.add_callback(devtools.fetch.RequestPaused, request_paused)
        connection.add_callback(devtools.network.ResponseReceived, response_received)
        connection.execute(devtools.network.enable())
        connection.execute(devtools.fetch.enable(patterns=[devtools.fetch.RequestPattern(url_pattern='*', request_stage=devtools.fetch.RequestStage.REQUEST)], handle_auth_requests=False))
        report['non_get_guard_installed_before_navigation'] = True
        # Direct handler evidence after installation; no service-worker response
        # replacement. This is recorded as a browser test condition, not hidden.
        driver.execute_cdp_cmd('Network.setBypassServiceWorker', {'bypass': True})
        report['service_worker_bypassed_for_controlled_page'] = True
        driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': CSRF_NATIVE_JS})
        driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': OBSERVER_JS})
        report['navigation_attempted'] = True
        try:
            driver.get(TARGET)
        except TimeoutException:
            report['navigation_timeout'] = True
        deadline = time.monotonic() + 18
        last = None
        while time.monotonic() < deadline:
            if counts()['active_error_count']:
                break
            last = driver.execute_script('return window.__ap002ReadOnlyObservation ? window.__ap002ReadOnlyObservation.snapshot() : null;')
            state = outcome(last, counts())
            if state in ('AUTH_REQUIRED', 'EDITOR_UNSUPPORTED_403_OBSERVED', 'EDITOR_FLOW_NOT_ACCEPTED', 'ACCESS_DENIED', 'API_BASE_MISMATCH', 'LIST_READ_OBSERVED_WITH_NON_GET_GUARD', 'SERVICE_WORKER_SCOPE_NOT_ACCEPTED'):
                break
            if last and (last.get('observation') or {}).get('latest') and not last.get('loading_message_present'):
                break
            time.sleep(0.2)
        report['dom'] = last
        report['status'] = outcome(last, counts())
        report['list_observation_confirmed'] = report['status'] == 'LIST_READ_OBSERVED_WITH_NON_GET_GUARD'
        report['observed_page_role_attribute'] = last.get('page_role_attribute') if last else None
        try:
            with counter_lock:
                doc_request = dict(document_response)
            if doc_request['request_id']:
                acquired = False
                try:
                    acquired = command_lock.acquire(timeout=7)
                    if not acquired:
                        raise CheckFailure('CDP_BODY_COMMAND_LOCK_TIMEOUT')
                    reply = connection.execute(devtools.network.get_response_body(doc_request['request_id']))
                    payload = {'body': reply[0], 'base64Encoded': reply[1]}
                    report['http_document'] = summarize_document_body(payload, doc_request['status'])
                    del payload, reply
                finally:
                    if acquired:
                        command_lock.release()
        except Exception as error:
            report['http_document'] = {'observed': False, 'reason': 'DOCUMENT_BODY_UNAVAILABLE', 'error_type': type(error).__name__}
        report['effective_role_attribution'] = attribute_effective_role(last, report['http_document'], report['source_evidence'], report['list_observation_confirmed'])
        report['normal_list_get_and_render_observed'] = report['list_observation_confirmed']
        report['guard_interference_assessment'] = (
            'Target list GET and rendering observed with the guard; unrelated effects are not accepted or tested.'
            if report['list_observation_confirmed'] else
            'No successful list acceptance. Guarded non-GET startup, authentication, or other causes may limit this run; do not convert it to PASS.'
        )
        # Preserve the actual GET/list result before any authorized POST. No new
        # authentication or role condition is inferred from CSRF responses.
        report['baseline_status'] = report['status']
        report['baseline_network_summary'] = counts()
        output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
        (output / 'AP002_OWNER_LIST_BASELINE.json').write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        role = report['effective_role_attribution']
        owner_baseline = (report['list_observation_confirmed']
                          and report['source_evidence']['all_required_pins_match']
                          and role.get('status') == 'SOURCE_GROUNDED_ROLE_INFERENCE'
                          and role.get('inferred_notify_role') == 'owner'
                          and last.get('page_role_attribute') == 'owner'
                          and last.get('view_as_active') is False
                          and last.get('notify_api') == '/admin2/api/notify'
                          and counts()['active_error_count'] == 0)
        if owner_baseline:
            _run_negative_csrf(driver, csrf_guard, counts, report['csrf'])
            report['status'] = ('NEGATIVE_CSRF_REJECTIONS_OBSERVED' if report['csrf']['acceptance_confirmed']
                                else 'NEGATIVE_CSRF_CHECK_NOT_ACCEPTED')
        else:
            report['csrf']['status'] = 'NOT_RUN_OWNER_BASELINE_NOT_CONFIRMED'
    except Exception as error:
        report['status'] = str(error) if isinstance(error, CheckFailure) else 'EXECUTION_ERROR'
        report['error_type'] = type(error).__name__
        # Never export exception text, traceback, capabilities, response bodies,
        # DOM text, profile contents or network headers.
    finally:
        csrf_guard.disarm()
        closing.set()
        if driver is not None:
            _close_owned_driver(driver, connection, owned_process, report)
        report['network_summary'] = counts()
        dispatch = [csrf_guard.snapshot(case_id) for case_id in csrf_guard.records]
        report['negative_csrf_post_dispatch'] = {
            'continue_commands_attempted': sum(row['continue_commands_attempted'] for row in dispatch),
            'continue_commands_acknowledged': sum(row['continued_post_count'] for row in dispatch),
            'network_responses_correlated': sum(row['network_response_count'] for row in dispatch),
            'execution_unknown_count': sum(bool(row['continue_commands_attempted'] and not row['network_response_count']) for row in dispatch),
        }
        report['new_explicit_api_requests_by_test'] = report['negative_csrf_post_dispatch']['continue_commands_attempted']
        report['application_read_settings_post_executed_by_test'] = (
            True if report['negative_csrf_post_dispatch']['network_responses_correlated'] else
            None if report['new_explicit_api_requests_by_test'] else False)
        if (report['network_summary']['active_error_count'] or report['network_summary']['closing_error_count']
                or report['status'] == 'OWNED_BROWSER_CLEANUP_FAILED'):
            report['csrf']['acceptance_confirmed'] = False
            if report['csrf'].get('attempt_count'):
                report['csrf']['status'] = 'GUARD_OR_CLEANUP_ERROR_NOT_ACCEPTED'
                if report['status'] != 'OWNED_BROWSER_CLEANUP_FAILED':
                    report['status'] = 'REQUEST_GUARD_ERROR'
        if report['network_summary']['active_error_count']:
            if report['status'] != 'OWNED_BROWSER_CLEANUP_FAILED':
                report['status'] = 'REQUEST_GUARD_ERROR'
            report['list_observation_confirmed'] = False
            report['normal_list_get_and_render_observed'] = False
            report['effective_role_attribution'] = attribute_effective_role(None, None, report['source_evidence'], False)
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        report['limits'] = [
            'The page role attribute is an observation; API role is a separate bounded inference from fresh verified sources, not a returned role field.',
            'Only the two explicitly authorized negative-CSRF POSTs may execute, at most once each; no valid read/settings payload, login action, notification click, or external message is authorized.',
            'All intercepted non-GET is blocked outside the two bounded exact-request allowances. No statistics endpoint is guessed.',
            'No raw notification, identifier, link, email, cookie, CSRF value, request body/header, complete DOM, screenshot or HAR is exported.',
            'Existing session/security bookkeeping may write before CSRF; if settings CSRF fails open, its rate accounting precedes invalid-email validation. No zero-all-DML claim is made.',
            'Guard and service-worker bypass cover the controlled page target. Existing browser background processes are outside this measurement.',
            'A list baseline and two CSRF rejections are not full AP-002 acceptance, multirole validation, proof of positive writes, view-as isolation, or R231 release authorization.'
        ]
        (Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']) / 'AP002_NEGATIVE_CSRF_OBSERVATION.json').write_text(
            json.dumps(report['csrf'], ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    raise SystemExit('Import observe_owned_driver from the coordinator-owned runtime. No browser is started by this module.')
