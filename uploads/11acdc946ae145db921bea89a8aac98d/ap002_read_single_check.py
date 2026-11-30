"""AP-002: one authorized current unread info notification, no-login worker.

Callable only. Caller supplies a newly owned blank driver after singleton/profile
preflight and fresh 19 source pins. One network-dispatch budget, no retry/rollback.
The existing negative CSRF module is not imported or executed.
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

SOURCE_COMMIT = '54178c0831128724a5d4549b8008609ce7f3ad75'
EXPECTED_SOURCE_PINS = {'index.php': {'size_bytes': 57639, 'sha256': '660d351e7bb78318631739c2be528651bc384bff827f1ddbb0f24ab3f36ff4f9'}, 'admin2/api/.htaccess': {'size_bytes': 715, 'sha256': '80176d5c876aca8cef68dd2d91eed1b381cdec0cd5ded7b0e6dfb302df0a3ef5'}, 'admin2/index.php': {'size_bytes': 9579, 'sha256': '8e1259ecb899fa268e46ed30f546e54c3f47299b0e1310f983b0b7b5ca6d23e0'}, 'admin2/_layout.php': {'size_bytes': 16102, 'sha256': 'c357a1702cafa072d0c9f0ed9662b2a065999daf6e13ffc98396936db1a5bcec'}, 'bootstrap.php': {'size_bytes': 8737, 'sha256': 'b41f24a6737392a24e783ea776b6735e2329cf08358563ce3578cefceb574413'}, 'lib/dash/VsAdminGuard.php': {'size_bytes': 84770, 'sha256': '117fa19e601dec6baa11cd6b8270ba008217dc2bf25d4d9b3dfa03ec5ad4cf6b'}, 'lib/dash/VsAdminSessionBridge.php': {'size_bytes': 6623, 'sha256': '6e6c61db526f6c15930616bd26572fcdeb9a4c00fa1289a47de22b18e5bb48cc'}, 'lib/dash/config59.php': {'size_bytes': 28754, 'sha256': '23435344b4f4d1f586c12c47080bc6d880c82d2eca346a27a1812b797431c42a'}, 'lib/dash/VsDash.php': {'size_bytes': 57918, 'sha256': 'e1faa8395a23333cb2bfe278c7756737d50de71f95c9bea47a7e4bde547ed1e2'}, 'lib/dash/VsDashAccess.php': {'size_bytes': 42848, 'sha256': '3fbd199c209d958091fc0bbab369791672210e688fdf5d6d063849b4105e34bc'}, 'lib/VsOwnerCfg.php': {'size_bytes': 9539, 'sha256': '671618465b3b9d1dd46d79a75516beaaa9aff1bc6a036762aec5986866b2ee07'}, 'api/v7/_lk_common.php': {'size_bytes': 27998, 'sha256': '91a998cc064f2a5e99e075f64a0d060795d648fc37fcaa23324ecc91c7724bf4'}, 'api/v7/admin-notify.php': {'size_bytes': 4176, 'sha256': 'bc4177607f4e46f193ad6303437e32d584ffa78760fe0626012208db8b5c89eb'}, 'lib/admin/VsAdminNotify.php': {'size_bytes': 14350, 'sha256': '27b74ad5e395eacd5b6bebc674b9b1982cdf8e0ca89d03b457a0cecb7db4ce9b'}, 'admin2/assets/vs-dash.min.js': {'size_bytes': 194145, 'sha256': 'd3aa5532b564c29492c326e1c317868214cf62ecfab9cfe2fc4952b5a9fc9742'}, 'admin2/login.php': {'size_bytes': 2295, 'sha256': 'e5ed58f411e7808f6b47432e7297ce2859b6480967f80b1a4508a1d7efeb435f'}, 'api/v7/admin-login.php': {'size_bytes': 17161, 'sha256': '95695ef6e8a4d90d06272e0ab812962d65b172a54ec68e398a9c5fb3673abb02'}, 'admin2/api/login.php': {'size_bytes': 118, 'sha256': 'f9041dd1882c664dad992c6cc65da95c2f2065acfb028e6fc0c7ba8dad1e6630'}, 'api/v7/admin-dash.php': {'size_bytes': 29974, 'sha256': '6137750eeba161ea53769ac4a7a90c040645ff1582e320218ad0dca195e5c9f0'}}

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
        if type(actual.get('size_bytes')) is int and actual.get('size_bytes') == expected['size_bytes'] and actual.get('sha256') == expected['sha256']:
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



READ_SINGLE_JS = r"""
(() => {
  'use strict';
  if (window.__ap002ReadSingle) return;
  const origin = 'https://cc131013.tw1.ru';
  const listURL = origin + '/admin2/api/notify?action=list';
  const readURL = origin + '/admin2/api/notify?action=read';
  const badgeURL = origin + '/admin2/api/dash?action=badges';
  const nativeFetch = window.fetch.bind(window);
  const nativeJSON = Response.prototype.json;
  const nativeHeader = Headers.prototype.get;
  const own = (o, k) => o !== null && typeof o === 'object' && Object.prototype.hasOwnProperty.call(o, k);
  const object = o => o !== null && typeof o === 'object' && !Array.isArray(o);
  const uint = n => Number.isSafeInteger(n) && n >= 0;
  const positive = n => Number.isSafeInteger(n) && n > 0;
  const visible = n => Boolean(n && n.getClientRects().length && getComputedStyle(n).visibility !== 'hidden' && getComputedStyle(n).display !== 'none');
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  const tracks = {list: {started: 0, pending: 0, last: null}, badge: {started: 0, pending: 0, last: null}};
  let target = null, before = null, preparedSeq = 0, preparedAt = 0;
  let prepareCalled = false, readInvoked = false, readAccepted = false;
  let uncertainReadbackCalled = false;
  let phaseBusy = false, lastChecked = null, knownConcurrentChange = false;

  // The full payload, including owner settings, never leaves this closure.
  // Retain only the fields needed for exact identity/state and UI order checks.
  function parseList(data) {
    if (!object(data) || own(data, 'error') || !Array.isArray(data.items) || data.items.length > 30 ||
        !uint(data.unread) || !uint(data.last_id) || !object(data.settings)) return null;
    const ids = new Set(), items = [];
    for (const row of data.items) {
      if (!object(row) || !positive(row.id) || ids.has(row.id) || typeof row.is_read !== 'boolean' ||
          typeof row.severity !== 'string' || typeof row.created_at !== 'string') return null;
      ids.add(row.id);
      items.push({id: row.id, is_read: row.is_read, severity: row.severity, created_at: row.created_at});
    }
    if (data.last_id !== (items.length ? items[0].id : 0)) return null;
    return {items, unread: data.unread, last_id: data.last_id};
  }
  function selectTarget(data) {
    if (!data) return null;
    let candidate = null;
    for (const row of data.items) {
      if (row.is_read === false && row.severity === 'info' && (candidate === null || row.id > candidate.id)) candidate = row;
    }
    return candidate;
  }
  function parseBadge(data) {
    if (!object(data) || own(data, 'error') || !uint(data.notify_unread) ||
        !(object(data.items) || (Array.isArray(data.items) && data.items.length === 0)) ||
        (own(data.items, 'notify') && (!uint(data.items.notify) || data.items.notify !== data.notify_unread))) return null;
    return {unread: data.notify_unread};
  }
  function contextOK() {
    const roots = document.querySelectorAll('[data-vd-root]');
    if (roots.length !== 1 || location.origin !== origin || location.pathname !== '/admin2/' ||
        new URL(location.href).search !== '?s=notify') return false;
    const r = roots[0];
    return r.getAttribute('data-role') === 'owner' && !r.getAttribute('data-viewas') &&
      r.getAttribute('data-screen') === 'notify' && r.getAttribute('data-notify-api') === '/admin2/api/notify' &&
      r.getAttribute('data-api') === '/admin2/api/dash' && !(navigator.serviceWorker && navigator.serviceWorker.controller);
  }
  function selectedMode() {
    const tabs = document.querySelectorAll('[role="tablist"][aria-label="Фильтр уведомлений"] [role="tab"][aria-selected="true"]');
    return tabs.length === 1 ? tabs[0].getAttribute('data-tab') : null;
  }
  function uiMatches(data, mode) {
    const cards = document.querySelectorAll('#vdContent section.vd-card[aria-label="Заявки и события"]');
    if (cards.length !== 1 || selectedMode() !== mode) return false;
    const expected = data.items.filter(row => mode === 'all' || row.is_read === false);
    const rows = Array.from(cards[0].querySelectorAll('.vd-ntf'));
    if (rows.length !== expected.length || rows.some(row => !visible(row))) return false;
    if (!rows.length) return Array.from(cards[0].querySelectorAll('p.vd-mute')).some(n => n.textContent === 'Новых заявок нет — всё разобрано.');
    return rows.every((row, index) => {
      const source = expected[index], at = row.querySelector('small.vd-mute'), severity = row.querySelector('.vs-status');
      const label = source.severity === 'bad' ? 'срочно' : source.severity === 'warn' ? 'ждёт решения' : 'для сведения';
      return row.getAttribute('role') === 'button' && row.classList.contains('is-new') === !source.is_read &&
        at && at.textContent === source.created_at && severity && severity.textContent === label;
    });
  }
  function badgeMatches(data) {
    const nodes = document.querySelectorAll('button[aria-label="Заявки и уведомления"] .vd-badge');
    if (nodes.length !== 1 || !visible(nodes[0].closest('button')) || (data.unread > 0 && !visible(nodes[0]))) return false;
    const expected = data.unread > 99 ? '99+' : data.unread > 0 ? String(data.unread) : '';
    return nodes[0].getAttribute('data-n') === String(data.unread) && nodes[0].textContent === expected;
  }
  function safeEnvelope(response, expected) {
    return response.status === 200 && response.ok === true && response.redirected === false && response.url === expected &&
      /^application\/json(?:\s*;|$)/i.test(nativeHeader.call(response.headers, 'content-type') || '');
  }
  // Observation wraps normal UI GETs only, never replaces their values/errors.
  window.fetch = function(input, init) {
    let kind = null;
    try {
      const u = new URL(typeof input === 'string' ? input : input.url, location.href);
      const method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();
      if (method === 'GET') kind = u.href === listURL ? 'list' : u.href === badgeURL ? 'badge' : null;
    } catch (_) {}
    if (!kind) return nativeFetch(input, init);
    const track = tracks[kind], seq = ++track.started, mode = selectedMode();
    track.pending++;
    let promise;
    try { promise = nativeFetch(input, init); }
    catch (error) { track.pending--; track.last = {seq, mode, data: null}; throw error; }
    promise.then(async response => {
      let data = null;
      try {
        if (safeEnvelope(response, kind === 'list' ? listURL : badgeURL)) {
          const raw = await nativeJSON.call(response.clone());
          data = kind === 'list' ? parseList(raw) : parseBadge(raw);
        }
      } catch (_) {}
      track.last = {seq, mode, data};
      track.pending--;
    }, () => { track.last = {seq, mode, data: null}; track.pending--; });
    return promise;
  };
  async function idle(track) {
    const until = performance.now() + 3000;
    while (track.pending && performance.now() < until) await delay(40);
    return track.pending === 0;
  }
  async function refreshList(mode) {
    if (!contextOK() || !['all', 'new'].includes(mode) || !await idle(tracks.list)) return null;
    const tabs = document.querySelectorAll('[role="tablist"][aria-label="Фильтр уведомлений"] [role="tab"][data-tab="' + mode + '"]');
    if (tabs.length !== 1 || !visible(tabs[0])) return null;
    const track = tracks.list, expectedSeq = track.started + 1;
    tabs[0].click(); // Pinned Vt(): one normal GET even for the already active tab.
    const until = performance.now() + 7000;
    while (performance.now() < until) {
      if (!contextOK() || track.started > expectedSeq) return null;
      const last = track.last;
      if (!track.pending && last && last.seq === expectedSeq) {
        if (!last.data || last.mode !== mode) return null;
        if (uiMatches(last.data, mode)) {
          await delay(120);
          if (!track.pending && track.started === expectedSeq && track.last === last && contextOK() && uiMatches(last.data, mode))
            return {data: last.data, seq: expectedSeq};
          return null;
        }
      }
      await delay(40);
    }
    return null;
  }
  function concurrentChange(data) {
    const previous = before.items, current = data.items;
    if (previous.length !== current.length || before.last_id !== data.last_id) return true;
    return previous.some((row, index) => {
      const now = current[index];
      return !now || row.id !== now.id || row.created_at !== now.created_at || row.severity !== now.severity ||
        (row.id !== target && row.is_read !== now.is_read);
    });
  }
  async function prepare() {
    if (prepareCalled || phaseBusy || readInvoked) return {status: 'PREPARE_NOT_ALLOWED'};
    prepareCalled = true; phaseBusy = true;
    try {
      const fresh = await refreshList('all');
      if (!fresh) return {status: 'FRESH_SELECTION_LIST_OR_UI_UNCONFIRMED'};
      const selected = selectTarget(fresh.data);
      if (!selected) return {status: 'NO_ELIGIBLE_TARGET', list_count: fresh.data.items.length, eligible_count: 0};
      target = selected.id; before = fresh.data; preparedSeq = fresh.seq; preparedAt = performance.now();
      return {status: 'TARGET_PREPARED', list_count: before.items.length,
        eligible_count: before.items.filter(row => row.is_read === false && row.severity === 'info').length,
        selected_current_page: true, selected_unread_info: true, selected_maximum_numeric_id: true,
        fresh_ui_order_and_full_read_vector_match: true, ui_identity_basis: 'SOURCE_GROUNDED_LIST_ORDER'};
    } finally { phaseBusy = false; }
  }
  function ephemeralTargetId() {
    // This one value is consumed in Python RAM to pin the network gate. Never log it.
    return target !== null && !readInvoked && before !== null ? target : null;
  }
  async function runRead() {
    if (readInvoked || phaseBusy || target === null || before === null) return {status: 'READ_NOT_ARMED'};
    readInvoked = true; phaseBusy = true;
    let token = null, controller = null, timeout = null;
    try {
      const track = tracks.list;
      if (!contextOK() || track.pending || track.started !== preparedSeq || !track.last || track.last.seq !== preparedSeq ||
          track.last.data !== before || performance.now() - preparedAt > 10000 || !uiMatches(before, 'all'))
        return {status: 'TARGET_CONTEXT_CHANGED_BEFORE_POST', fetch_invoked: false};
      const metas = document.querySelectorAll('meta[name="csrf-token"]');
      token = metas.length === 1 ? metas[0].getAttribute('content') : null;
      if (typeof token !== 'string' || token.length < 1 || token.length > 4096 || /[\r\n]/.test(token))
        return {status: 'VALID_SESSION_TOKEN_UNAVAILABLE', fetch_invoked: false};
      controller = new AbortController(); timeout = setTimeout(() => controller.abort(), 8000);
      let response;
      try {
        response = await nativeFetch(readURL, {method: 'POST', credentials: 'same-origin', redirect: 'error',
          headers: {'Accept': 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': token},
          body: JSON.stringify({ids: [target]}), signal: controller.signal});
      } catch (_) { return {status: 'POST_FETCH_OUTCOME_UNKNOWN', fetch_invoked: true, token_present_in_page: true}; }
      const envelope = safeEnvelope(response, readURL);
      let data = null;
      try { data = await nativeJSON.call(response); } catch (_) {}
      const jsonOK = object(data) && data.ok === true && !own(data, 'error');
      readAccepted = envelope && jsonOK;
      return {status: readAccepted ? 'READ_HTTP_JSON_ACCEPTED' : 'READ_HTTP_JSON_NOT_ACCEPTED', fetch_invoked: true,
        token_present_in_page: true, http_status: Number.isInteger(response.status) ? response.status : 0,
        http_response_ok: response.ok === true, exact_url_no_redirect: response.url === readURL && response.redirected === false,
        json_object: object(data), json_ok_true: jsonOK, envelope_confirmed: envelope};
    } finally { if (timeout !== null) clearTimeout(timeout); token = null; phaseBusy = false; }
  }
  async function verify(mode) {
    if (!readAccepted || phaseBusy || target === null) return {status: 'VERIFICATION_NOT_ALLOWED'};
    phaseBusy = true;
    try {
      const fresh = await refreshList(mode);
      if (!fresh) return {status: 'FRESH_LIST_UI_UNCONFIRMED'};
      const row = fresh.data.items.find(item => item.id === target);
      knownConcurrentChange = knownConcurrentChange || concurrentChange(fresh.data);
      lastChecked = fresh.data;
      if (!row) return {status: 'TARGET_OUTSIDE_CURRENT_PAGE', concurrent_visible_change: true};
      if (row.is_read !== true || row.severity !== 'info') return {status: 'TARGET_READ_STATE_UNCONFIRMED'};
      const targetIndex = fresh.data.items.findIndex(item => item.id === target);
      const filtered = fresh.data.items.filter(item => item.is_read === false);
      return {status: mode === 'all' ? 'TARGET_READ_AND_ALL_UI_CONFIRMED' : 'TARGET_READ_AND_UNREAD_FILTER_CONFIRMED',
        fresh_list_get_confirmed: true, same_target_present: true, same_target_is_read: true,
        full_ui_order_and_read_vector_match: true,
        target_read_row_confirmed: mode === 'all' && targetIndex >= 0,
        target_excluded_by_unread_filter: mode === 'new' && !filtered.some(item => item.id === target),
        ui_identity_basis: 'SOURCE_GROUNDED_LIST_ORDER',
        concurrent_visible_change: knownConcurrentChange,
        expected_unread_delta_minus_one: before.unread >= 1 && fresh.data.unread === before.unread - 1};
    } finally { phaseBusy = false; }
  }
  async function readbackAfterUncertainPost() {
    if (!readInvoked || target === null || phaseBusy || uncertainReadbackCalled || !contextOK())
      return {status: 'UNCERTAIN_READBACK_NOT_AVAILABLE'};
    uncertainReadbackCalled = true; phaseBusy = true;
    try {
      const fresh = await refreshList('all');
      if (!fresh) return {status: 'UNCERTAIN_READBACK_UNCONFIRMED'};
      const row = fresh.data.items.find(item => item.id === target);
      return {status: 'UNCERTAIN_READBACK_OBSERVED', fresh_list_get_confirmed: true,
        same_target_present: Boolean(row), same_target_is_read: Boolean(row && row.is_read === true),
        full_ui_order_and_read_vector_match: true, ui_identity_basis: 'SOURCE_GROUNDED_LIST_ORDER',
        positive_post_acceptance_inferred: false};
    } finally { phaseBusy = false; }
  }
  async function refreshBadge() {
    if (!readAccepted || phaseBusy || !contextOK() || !lastChecked) return {status: 'BADGE_NOT_ALLOWED'};
    phaseBusy = true;
    try {
      const track = tracks.badge;
      if (!await idle(track) || !window.VSDash || typeof window.VSDash.refreshBadges !== 'function') return {status: 'NORMAL_BADGE_REFRESH_UNAVAILABLE'};
      const expectedSeq = track.started + 1;
      // ce() swallows errors, so independently observe the actual response+DOM.
      let completion = false;
      Promise.resolve(window.VSDash.refreshBadges()).then(() => {completion = true;}, () => {completion = true;});
      const until = performance.now() + 7000;
      while (performance.now() < until) {
        if (!contextOK() || track.started > expectedSeq) return {status: 'BADGE_CONCURRENT_REFRESH_INCONCLUSIVE'};
        const last = track.last;
        if (!track.pending && completion && last && last.seq === expectedSeq) {
          if (!last.data) return {status: 'BADGE_HTTP_JSON_UNCONFIRMED'};
          if (badgeMatches(last.data)) {
            const list = await refreshList('all');
            if (!list || track.started !== expectedSeq || track.pending || track.last !== last || !badgeMatches(last.data))
              return {status: 'BADGE_LIST_BRACKET_INCONCLUSIVE'};
            const row = list.data.items.find(item => item.id === target);
            knownConcurrentChange = knownConcurrentChange || concurrentChange(list.data);
            const delta = before.unread >= 1 && list.data.unread === before.unread - 1;
            const same = list.data.unread === last.data.unread;
            const state = Boolean(row && row.is_read === true && row.severity === 'info');
            const accepted = state && !knownConcurrentChange && delta && same;
            return {status: accepted ? 'BADGE_AND_COUNTER_COHERENT' : 'COUNTER_INCONCLUSIVE',
              normal_badge_http200_json_confirmed: true, normal_badge_dom_count_and_text_match: true,
              final_fresh_all_ui_confirmed: true, final_same_target_read_confirmed: state,
              badge_matches_adjacent_fresh_list: same, expected_unread_delta_minus_one: delta,
              concurrent_visible_change: knownConcurrentChange,
              global_concurrent_writes_excluded: false};
          }
        }
        await delay(40);
      }
      return {status: 'BADGE_DOM_REFRESH_UNCONFIRMED'};
    } finally { phaseBusy = false; }
  }
  Object.defineProperty(window, '__ap002ReadSingle', {value: Object.freeze({prepare, ephemeralTargetId, runRead,
    verifyAll: () => verify('all'), verifyUnread: () => verify('new'), refreshBadge, readbackAfterUncertainPost}), configurable: false});
})();
"""

# Build-only source segment. The uploaded callable is ap002_read_single_check.py.

READ_URL = SITE + '/admin2/api/notify?action=read'
MAX_SAFE_INTEGER = 9007199254740991
BADGE_TTL_SECONDS = 20
BADGE_WAIT_SECONDS = 21


class _SingleReadGuard:
    """One atomic allowance, fixed to one in-memory target; no reset or retry."""

    def __init__(self, lock, counters):
        self.lock, self.counters = lock, counters
        self.armed = False
        self.ever_armed = False
        self.deadline = 0
        self._body = None
        self._network_id = None
        self._record = dict(one_shot_budget_consumed=False,
                            continue_commands_attempted=0, continued_post_count=0,
                            exact_post_url_body_public_headers_matched=False,
                            network_id_available=False, network_response_count=0,
                            network_http_status=None, network_response_url_matches=False,
                            network_from_service_worker=False, network_from_disk_cache=False,
                            guard_rejection=None)

    def arm(self, target):
        with self.lock:
            if self.ever_armed or self.counters['active_error_count'] or type(target) is not int or not 0 < target <= MAX_SAFE_INTEGER:
                raise CheckFailure('SINGLE_READ_ARM_NOT_ALLOWED')
            self.ever_armed = True
            self.armed = True
            self.deadline = time.monotonic() + 12
            self._body = json.dumps({'ids': [target]}, separators=(',', ':'))

    def disarm(self):
        with self.lock:
            self.armed = False
            self.deadline = 0
            self._body = None

    def inspect_and_consume(self, event):
        with self.lock:
            if not self.armed or time.monotonic() > self.deadline or self.counters['active_error_count']:
                return False
            request = event.request
            if request.method != 'POST' or request.url != READ_URL:
                return False
            record = self._record
            if record['one_shot_budget_consumed']:
                record['guard_rejection'] = 'DUPLICATE_POST_BLOCKED'
                return False
            if getattr(request, 'post_data', None) != self._body:
                record['guard_rejection'] = 'EXACT_ONE_TARGET_BODY_MISMATCH'
                return False
            # Inspect only required selected headers, never Cookie/Authorization.
            headers = request.headers
            names = {'accept': [], 'content-type': [], 'x-csrf-token': []}
            for name in headers.keys():
                lower = str(name).lower()
                if lower in names:
                    names[lower].append(name)
            if any(len(names[key]) != 1 or headers[names[key][0]] != 'application/json'
                   for key in ('accept', 'content-type')):
                record['guard_rejection'] = 'PUBLIC_HEADER_MISMATCH'
                return False
            token_names = names['x-csrf-token']
            if len(token_names) != 1:
                record['guard_rejection'] = 'TOKEN_HEADER_MISSING_OR_AMBIGUOUS'
                return False
            # Real token is transient; its value is not copied into state/output.
            token = headers[token_names[0]]
            valid_token_shape = type(token) is str and 0 < len(token) <= 4096 and '\r' not in token and '\n' not in token
            del token
            if not valid_token_shape:
                record['guard_rejection'] = 'TOKEN_HEADER_INVALID_SHAPE'
                return False
            network_id = getattr(event, 'network_id', None)
            if network_id is None:
                record['guard_rejection'] = 'NETWORK_ID_UNAVAILABLE'
                return False
            # Consume irreversibly before any continue_request call/acknowledgment.
            record['one_shot_budget_consumed'] = True
            record['exact_post_url_body_public_headers_matched'] = True
            record['network_id_available'] = True
            self._network_id = network_id
            return True

    def mark_continue_attempted(self):
        with self.lock:
            if not self._record['one_shot_budget_consumed'] or self._record['continue_commands_attempted']:
                raise CheckFailure('SINGLE_DISPATCH_INVARIANT_FAILED')
            self._record['continue_commands_attempted'] = 1

    def mark_continued(self):
        with self.lock:
            self._record['continued_post_count'] += 1

    def observe_response(self, event, status):
        with self.lock:
            if self._network_id is not None and event.request_id == self._network_id:
                record = self._record
                record['network_response_count'] += 1
                record['network_http_status'] = status
                record['network_response_url_matches'] = event.response.url == READ_URL
                record['network_from_service_worker'] = getattr(event.response, 'from_service_worker', False) is True
                record['network_from_disk_cache'] = getattr(event.response, 'from_disk_cache', False) is True

    def snapshot(self):
        with self.lock:
            value = dict(self._record)
            value['ever_armed'] = self.ever_armed
            value['automatic_retry_count'] = 0
            value['execution_unknown'] = bool(value['continue_commands_attempted'] and not value['network_response_count'])
            return value


SAFE_HELPER_STATUSES = frozenset('''PREPARE_NOT_ALLOWED FRESH_SELECTION_LIST_OR_UI_UNCONFIRMED NO_ELIGIBLE_TARGET TARGET_PREPARED
READ_NOT_ARMED TARGET_CONTEXT_CHANGED_BEFORE_POST VALID_SESSION_TOKEN_UNAVAILABLE POST_FETCH_OUTCOME_UNKNOWN
READ_HTTP_JSON_ACCEPTED READ_HTTP_JSON_NOT_ACCEPTED VERIFICATION_NOT_ALLOWED FRESH_LIST_UI_UNCONFIRMED
TARGET_OUTSIDE_CURRENT_PAGE TARGET_READ_STATE_UNCONFIRMED TARGET_READ_AND_ALL_UI_CONFIRMED
TARGET_READ_AND_UNREAD_FILTER_CONFIRMED BADGE_NOT_ALLOWED NORMAL_BADGE_REFRESH_UNAVAILABLE
BADGE_CONCURRENT_REFRESH_INCONCLUSIVE BADGE_HTTP_JSON_UNCONFIRMED BADGE_LIST_BRACKET_INCONCLUSIVE
BADGE_AND_COUNTER_COHERENT COUNTER_INCONCLUSIVE BADGE_DOM_REFRESH_UNCONFIRMED HELPER_MISSING HELPER_ERROR
UNCERTAIN_READBACK_NOT_AVAILABLE UNCERTAIN_READBACK_UNCONFIRMED UNCERTAIN_READBACK_OBSERVED'''.split())
HELPER_BOOLEAN_FIELDS = frozenset('''selected_current_page selected_unread_info selected_maximum_numeric_id
fresh_ui_order_and_full_read_vector_match fetch_invoked token_present_in_page http_response_ok exact_url_no_redirect
json_object json_ok_true envelope_confirmed fresh_list_get_confirmed same_target_present same_target_is_read
full_ui_order_and_read_vector_match target_read_row_confirmed target_excluded_by_unread_filter concurrent_visible_change
expected_unread_delta_minus_one normal_badge_http200_json_confirmed normal_badge_dom_count_and_text_match
final_fresh_all_ui_confirmed final_same_target_read_confirmed badge_matches_adjacent_fresh_list
global_concurrent_writes_excluded positive_post_acceptance_inferred'''.split())


def safe_helper_result(raw):
    """Never copy arbitrary page output or a response error into artifacts."""
    if not isinstance(raw, dict):
        return {'status': 'HELPER_OUTPUT_INVALID'}
    result = {'status': raw.get('status') if raw.get('status') in SAFE_HELPER_STATUSES else 'HELPER_OUTPUT_INVALID'}
    if raw.get('ui_identity_basis') == 'SOURCE_GROUNDED_LIST_ORDER':
        result['ui_identity_basis'] = 'SOURCE_GROUNDED_LIST_ORDER'
    for key in HELPER_BOOLEAN_FIELDS:
        if type(raw.get(key)) is bool:
            result[key] = raw[key]
    for key in ('list_count', 'eligible_count'):
        if type(raw.get(key)) is int and 0 <= raw[key] <= 30:
            result[key] = raw[key]
    if type(raw.get('http_status')) is int and 0 <= raw['http_status'] <= 599:
        result['http_status'] = raw['http_status']
    return result


def _safe_dom(raw):
    if not isinstance(raw, dict):
        return None
    bools = '''root_present main_present notification_card_present screen_is_notify heading_is_notify view_as_active
password_input_visible code_gate_visible empty_message_present read_all_button_present api_error_block_present
loading_message_present service_worker_controller_present'''.split()
    result = {key: raw.get(key) is True for key in bools}
    result['page_class'] = raw.get('page_class') if raw.get('page_class') in ('OTHER_PATH', 'OTHER_ORIGIN', 'LOGIN', 'NOTIFY') else 'OTHER_PATH'
    for key in ('page_role_attribute', 'view_as_role'):
        result[key] = raw.get(key) if raw.get(key) in SAFE_ROLES else None
    for key, allowed in (('notify_api', NOTIFY_PATHS), ('dash_api', DASH_PATHS)):
        result[key] = raw.get(key) if raw.get(key) in allowed else None
    for key in ('rendered_item_count', 'rendered_visible_item_count'):
        value = raw.get(key)
        result[key] = value if type(value) is int and 0 <= value <= 10000 else -1
    obs = raw.get('observation') if isinstance(raw.get('observation'), dict) else {}
    result['observation'] = {'started': obs.get('started') is True}
    for key in ('list_get_observed', 'list_fetch_failed', 'list_json_failed'):
        value = obs.get(key)
        result['observation'][key] = value if type(value) is int and 0 <= value <= 10000 else 0
    latest = obs.get('latest')
    summary = None
    if isinstance(latest, dict):
        fields = '''ok response_same_endpoint body_is_object items_is_array item_field_types_valid unread_is_nonnegative_integer
last_id_is_nonnegative_integer last_id_matches_initial_list content_type_is_json rows_field_present
settings_field_present settings_is_object error_field_present payload_values_exported'''.split()
        summary = {key: latest.get(key) is True for key in fields}
        summary['status'] = latest.get('status') if type(latest.get('status')) is int and 0 <= latest['status'] <= 599 else 0
        summary['items_count'] = latest.get('items_count') if type(latest.get('items_count')) is int and 0 <= latest['items_count'] <= 10000 else None
        summary['api_path'] = latest.get('api_path') if latest.get('api_path') in NOTIFY_PATHS else None
        safe_codes = ('AUTH_REQUIRED', 'AUTH', 'UNAUTHORIZED', 'LOGIN_REQUIRED', 'CODE_REQUIRED', 'FORBIDDEN', 'VIEW_ONLY', 'METHOD', 'NOT_FOUND', 'NOT_AVAILABLE', 'SERVER', 'OTHER_CODE')
        summary['error_code_class'] = latest.get('error_code_class') if latest.get('error_code_class') in safe_codes else None
        summary['ok_semantics'] = 'HTTP_RESPONSE_OK_NOT_LIST_JSON_OK'
    result['observation']['latest'] = summary
    return result


def _helper(driver, name):
    if name not in ('prepare', 'runRead', 'verifyAll', 'verifyUnread', 'refreshBadge', 'readbackAfterUncertainPost'):
        raise CheckFailure('HELPER_METHOD_NOT_ALLOWED')
    driver.set_script_timeout(24 if name == 'refreshBadge' else 12)
    raw = driver.execute_async_script('''
const name = arguments[0], done = arguments[arguments.length - 1];
const helper = window.__ap002ReadSingle;
if (!helper || typeof helper[name] !== 'function') { done({status: 'HELPER_MISSING'}); }
else { Promise.resolve().then(() => helper[name]()).then(done, () => done({status: 'HELPER_ERROR'})); }
''', name)
    return safe_helper_result(raw)


def _network_read_accepted(snapshot, fetch_result):
    return (snapshot['one_shot_budget_consumed'] is True
            and snapshot['continue_commands_attempted'] == 1
            and snapshot['continued_post_count'] == 1
            and snapshot['network_response_count'] == 1
            and snapshot['network_http_status'] == 200
            and snapshot['network_response_url_matches'] is True
            and snapshot['network_from_service_worker'] is False
            and snapshot['network_from_disk_cache'] is False
            and snapshot['exact_post_url_body_public_headers_matched'] is True
            and snapshot['guard_rejection'] is None
            and fetch_result.get('status') == 'READ_HTTP_JSON_ACCEPTED'
            and fetch_result.get('http_status') == 200
            and all(fetch_result.get(key) is True for key in
                    ('fetch_invoked', 'token_present_in_page', 'http_response_ok', 'exact_url_no_redirect',
                     'json_object', 'json_ok_true', 'envelope_confirmed')))


def _write_artifact(name, value):
    allowed = ('AP002_READ_SINGLE_OWNER_BASELINE.json', 'AP002_READ_SINGLE_ATTEMPT_INTENT.json', 'AP002_READ_SINGLE_OBSERVATION.json')
    if name not in allowed:
        raise CheckFailure('ARTIFACT_NAME_NOT_ALLOWED')
    output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    output.mkdir(parents=True, exist_ok=True)
    path = output / name
    temporary = output / (name + '.tmp')
    with temporary.open('w', encoding='utf-8') as handle:
        handle.write(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _run_read_single(driver, guard, counts, report):
    result = report['read_single']
    result['selection'] = _helper(driver, 'prepare')
    selected = result['selection']
    if selected.get('status') != 'TARGET_PREPARED' or not all(selected.get(key) is True for key in
            ('selected_current_page', 'selected_unread_info', 'selected_maximum_numeric_id', 'fresh_ui_order_and_full_read_vector_match')):
        result['status'] = selected.get('status', 'TARGET_NOT_CONFIRMED')
        return
    if counts()['active_error_count']:
        result['status'] = 'GUARD_ERROR_BEFORE_ARM'
        return
    target = driver.execute_script('return window.__ap002ReadSingle ? window.__ap002ReadSingle.ephemeralTargetId() : null;')
    if type(target) is not int or not 0 < target <= MAX_SAFE_INTEGER:
        result['status'] = 'TARGET_ID_TYPE_INVALID'
        return
    # Durable conservative checkpoint precedes invocation. If the process dies,
    # absence of a final report must NEVER be interpreted as permission to retry.
    _write_artifact('AP002_READ_SINGLE_ATTEMPT_INTENT.json', {
        'schema': 'viksale-ap002-read-single-attempt-intent/v1',
        'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
        'budget_reserved': True, 'maximum_network_dispatches': 1,
        'outcome': 'PENDING_UNKNOWN_UNTIL_FINAL_OBSERVATION',
        'automatic_retry_allowed': False, 'raw_identifiers_or_tokens_exported': False})
    result['attempt_intent_checkpoint_saved'] = True
    guard.arm(target)
    del target
    result['helper_invocation_count'] = 1
    post_started = time.monotonic()
    try:
        result['fetch'] = _helper(driver, 'runRead')
    except Exception as error:
        result['fetch'] = {'status': 'HELPER_EXECUTION_ERROR', 'error_type': type(error).__name__}
    finally:
        guard.disarm()
        result['dispatch'] = guard.snapshot()
    # Allow the independently correlated network callback a short bounded turn.
    deadline = time.monotonic() + 1
    while not guard.snapshot()['network_response_count'] and time.monotonic() < deadline:
        time.sleep(0.05)
    result['dispatch'] = guard.snapshot()
    result['http_json_and_network_confirmed'] = _network_read_accepted(result['dispatch'], result['fetch'])
    if not result['http_json_and_network_confirmed'] or counts()['active_error_count']:
        result['status'] = 'READ_POST_NOT_ACCEPTED_OR_OUTCOME_UNKNOWN'
        # One bounded ordinary GET while the selected ID still exists in RAM.
        # This does not retry the POST and can never upgrade it to acceptance.
        if result['dispatch']['continue_commands_attempted'] and not counts()['active_error_count']:
            try:
                result['uncertain_post_readback'] = _helper(driver, 'readbackAfterUncertainPost')
            except Exception as error:
                result['uncertain_post_readback'] = {'status': 'UNCERTAIN_READBACK_NOT_AVAILABLE', 'error_type': type(error).__name__}
        result['acceptance_confirmed'] = False
        return
    result['all_ui'] = _helper(driver, 'verifyAll')
    result['unread_ui'] = _helper(driver, 'verifyUnread')
    result['target_state_confirmed'] = (
        result['all_ui'].get('status') == 'TARGET_READ_AND_ALL_UI_CONFIRMED'
        and result['all_ui'].get('same_target_is_read') is True
        and result['all_ui'].get('full_ui_order_and_read_vector_match') is True
        and result['all_ui'].get('target_read_row_confirmed') is True
        and result['unread_ui'].get('status') == 'TARGET_READ_AND_UNREAD_FILTER_CONFIRMED'
        and result['unread_ui'].get('same_target_is_read') is True
        and result['unread_ui'].get('full_ui_order_and_read_vector_match') is True
        and result['unread_ui'].get('target_excluded_by_unread_filter') is True)
    if not result['target_state_confirmed'] or counts()['active_error_count']:
        result['status'] = 'READ_RESPONSE_CONFIRMED_TARGET_STATE_INCONCLUSIVE'
        return
    # TTL is measured conservatively from after the completed POST response.
    # UI checks already elapsed; always wait a full 21 seconds from that point.
    ttl_start = time.monotonic()
    while time.monotonic() - ttl_start < BADGE_WAIT_SECONDS:
        if counts()['active_error_count']:
            result['status'] = 'GUARD_ERROR_BEFORE_BADGE'
            return
        time.sleep(0.2)
    result['badge_wait_seconds'] = round(time.monotonic() - ttl_start, 3)
    result['badge_cache_ttl_seconds_from_pinned_source'] = BADGE_TTL_SECONDS
    result['badge'] = _helper(driver, 'refreshBadge')
    result['counter_coherence_confirmed'] = result['badge'].get('status') == 'BADGE_AND_COUNTER_COHERENT'
    result['acceptance_confirmed'] = result['target_state_confirmed'] and result['counter_coherence_confirmed'] and counts()['active_error_count'] == 0
    result['status'] = ('READ_SINGLE_AND_UI_BADGE_ACCEPTED' if result['acceptance_confirmed']
                        else 'READ_SINGLE_STATE_CONFIRMED_COUNTER_INCONCLUSIVE')
    result['elapsed_after_post_start_seconds'] = round(time.monotonic() - post_started, 3)


def observe_owned_driver(driver, source_evidence=None, *, owns_driver=False, launch_started_at_utc=None):
    """Called only with a newly owned blank Chrome after the launcher preflight."""
    if not owns_driver:
        raise CheckFailure('OWNED_DRIVER_REQUIRED')
    # WebDriver/CDP command logs can contain in-memory target/token/body values.
    # Disable transport logger output before any secret-bearing commands/events.
    for logger_name in ('selenium', 'urllib3', 'websocket'):
        logger = logging.getLogger(logger_name)
        logger.disabled = True
        logger.setLevel(logging.CRITICAL + 1)
    logging.disable(logging.CRITICAL)
    report = {
        'schema': 'viksale-ap002-owner-read-single/v1',
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'NOT_STARTED', 'target': TARGET,
        'source_project_commit': SOURCE_COMMIT,
        'observer_sha256': hashlib.sha256(OBSERVER_JS.encode()).hexdigest(),
        'read_single_helper_sha256': hashlib.sha256(READ_SINGLE_JS.encode()).hexdigest(),
        'browser_started': True, 'driver_created_by_caller': True,
        'navigation_attempted': False, 'webdriver_quit_returned': False,
        'manual_or_automatic_login_attempted': False, 'automatic_retry_count': 0,
        'cookie_api_calls': 0, 'raw_data_exports': 0, 'screenshots': 0,
        'full_page_acceptance': False, 'all_site_database_writes_claimed_zero': False,
        'guard_scope': 'Controlled page before navigation; all non-GET blocked except exactly one armed read POST for the selected unread info target.',
        'runtime_profile_preflight': 'CALLER_OWNED; worker does not find, launch, attach or alter profiles.',
        'service_worker_bypassed_for_controlled_page': False,
        'browser_http_cache_disabled_for_observation': False,
        'source_evidence': {'fresh_server_read_asserted': False, 'all_required_pins_match': False},
        'http_document': {'observed': False, 'reason': 'DOCUMENT_RESPONSE_NOT_CAPTURED'},
        'dom': None, 'baseline_status': 'NOT_OBSERVED',
        'read_single': {'status': 'NOT_RUN', 'helper_invocation_count': 0,
                        'attempt_intent_checkpoint_saved': False,
                        'maximum_network_dispatches': 1, 'automatic_retry_count': 0,
                        'target_rule': 'Maximum numeric ID among is_read===false and severity===info on the current confirmed list page only.',
                        'target_state_confirmed': False, 'counter_coherence_confirmed': False,
                        'acceptance_confirmed': False},
    }
    connection = None
    owned_process = None
    command_lock, counter_lock = threading.Lock(), threading.Lock()
    counters = {'continued_get': Counter(), 'blocked_non_get': Counter(), 'response_status_counts': Counter(), 'active_error_count': 0, 'closing_error_count': 0}
    guard = _SingleReadGuard(counter_lock, counters)
    closing = threading.Event()
    document_response = {'request_id': None, 'status': None, 'route': None}

    def counts():
        with counter_lock:
            return {'continued_get': dict(sorted(counters['continued_get'].items())),
                    'blocked_non_get': dict(sorted(counters['blocked_non_get'].items())),
                    'response_status_counts': dict(sorted(counters['response_status_counts'].items())),
                    'active_error_count': counters['active_error_count'],
                    'closing_error_count': counters['closing_error_count'],
                    'blocked_non_get_total': sum(counters['blocked_non_get'].values())}

    try:
        report['source_evidence'] = summarize_source_evidence(source_evidence)
        if not report['source_evidence']['all_required_pins_match']:
            raise CheckFailure('FRESH_19_SOURCE_PINS_REQUIRED_BEFORE_NAVIGATION')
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
                    elif not closing.is_set() and guard.inspect_and_consume(event):
                        guard.mark_continue_attempted()
                        connection.execute(devtools.fetch.continue_request(event.request_id))
                        guard.mark_continued()
                    else:
                        connection.execute(devtools.fetch.fail_request(event.request_id, devtools.network.ErrorReason.BLOCKED_BY_CLIENT))
                        with counter_lock:
                            counters['blocked_non_get'][safe_method(method) + ':' + route] += 1
                finally:
                    command_lock.release()
            except Exception:
                with counter_lock:
                    counters['closing_error_count' if closing.is_set() else 'active_error_count'] += 1

        def response_received(event):
            try:
                route = category(event.response.url)
                value = event.response.status
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value) or not 100 <= value <= 599:
                    return
                status = int(value)
                guard.observe_response(event, status)
                with counter_lock:
                    counters['response_status_counts'][route + ':' + str(status)] += 1
                    kind = getattr(event, 'type_', None)
                    kind = getattr(kind, 'value', str(kind))
                    if route in ('notify_document', 'login_document') and kind == 'Document':
                        document_response['request_id'], document_response['status'] = event.request_id, status
                        document_response['route'] = route
            except Exception:
                with counter_lock:
                    counters['closing_error_count' if closing.is_set() else 'active_error_count'] += 1

        connection.add_callback(devtools.fetch.RequestPaused, request_paused)
        connection.add_callback(devtools.network.ResponseReceived, response_received)
        connection.execute(devtools.network.enable())
        connection.execute(devtools.fetch.enable(patterns=[devtools.fetch.RequestPattern(url_pattern='*', request_stage=devtools.fetch.RequestStage.REQUEST)], handle_auth_requests=False))
        report['non_get_guard_installed_before_navigation'] = True
        driver.execute_cdp_cmd('Network.setBypassServiceWorker', {'bypass': True})
        report['service_worker_bypassed_for_controlled_page'] = True
        driver.execute_cdp_cmd('Network.setCacheDisabled', {'cacheDisabled': True})
        report['browser_http_cache_disabled_for_observation'] = True
        driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': READ_SINGLE_JS})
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
            last = _safe_dom(driver.execute_script('return window.__ap002ReadOnlyObservation ? window.__ap002ReadOnlyObservation.snapshot() : null;'))
            state = outcome(last, counts())
            if state in ('AUTH_REQUIRED', 'EDITOR_UNSUPPORTED_403_OBSERVED', 'EDITOR_FLOW_NOT_ACCEPTED', 'ACCESS_DENIED', 'API_BASE_MISMATCH', 'LIST_READ_OBSERVED_WITH_NON_GET_GUARD', 'SERVICE_WORKER_SCOPE_NOT_ACCEPTED'):
                break
            if last and (last.get('observation') or {}).get('latest') and not last.get('loading_message_present'):
                break
            with counter_lock:
                document_status = document_response['status']
            if document_status == 404:
                break
            time.sleep(0.2)
        report['dom'] = last
        report['status'] = outcome(last, counts())
        report['list_observation_confirmed'] = report['status'] == 'LIST_READ_OBSERVED_WITH_NON_GET_GUARD'
        report['observed_page_role_attribute'] = last.get('page_role_attribute') if last else None
        doc_request = {'request_id': None, 'status': None, 'route': None}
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
                    report['http_document'] = summarize_document_body({'body': reply[0], 'base64Encoded': reply[1]}, doc_request['status'])
                    del reply
                finally:
                    if acquired:
                        command_lock.release()
        except Exception as error:
            report['http_document'] = {'observed': False, 'reason': 'DOCUMENT_BODY_UNAVAILABLE', 'error_type': type(error).__name__}
        report['observed_document_route'] = doc_request.get('route')
        report['observed_document_http_status'] = doc_request.get('status')
        if doc_request.get('status') == 404:
            report['status'] = ('LOGIN_DOCUMENT_HTTP_404' if doc_request.get('route') == 'login_document'
                                else 'NOTIFY_DOCUMENT_HTTP_404')
        report['effective_role_attribution'] = attribute_effective_role(last, report['http_document'], report['source_evidence'], report['list_observation_confirmed'])
        report['normal_list_get_and_render_observed'] = report['list_observation_confirmed']
        report['baseline_status'] = report['status']
        report['baseline_network_summary'] = counts()
        _write_artifact('AP002_READ_SINGLE_OWNER_BASELINE.json', report)
        role = report['effective_role_attribution']
        document = report['http_document']
        owner_baseline = (report['list_observation_confirmed']
                          and role.get('status') == 'SOURCE_GROUNDED_ROLE_INFERENCE'
                          and role.get('inferred_notify_role') == 'owner'
                          and role.get('server_document_attributes_observed') is True
                          and document.get('observed') is True and document.get('http_status') == 200
                          and document.get('root_count') == 1
                          and last.get('page_role_attribute') == 'owner'
                          and last.get('view_as_active') is False
                          and last.get('notify_api') == '/admin2/api/notify'
                          and last.get('dash_api') == '/admin2/api/dash'
                          and counts()['active_error_count'] == 0)
        if owner_baseline:
            _run_read_single(driver, guard, counts, report)
            report['status'] = report['read_single']['status']
        else:
            report['read_single']['status'] = 'NOT_RUN_OWNER_BASELINE_NOT_CONFIRMED'
    except Exception as error:
        report['status'] = str(error) if isinstance(error, CheckFailure) else 'EXECUTION_ERROR'
        report['error_type'] = type(error).__name__
        if report['read_single']['helper_invocation_count']:
            report['read_single']['status'] = 'READ_RESULT_INCOMPLETE_NO_RETRY'
        # Never export exception text/traceback, capabilities, raw response or DOM.
    finally:
        guard.disarm()
        closing.set()
        if driver is not None:
            _close_owned_driver(driver, connection, owned_process, report)
        report['network_summary'] = counts()
        dispatch = guard.snapshot()
        report['read_single']['dispatch'] = dispatch
        report['read_single_post_dispatch'] = {
            'continue_commands_attempted': dispatch['continue_commands_attempted'],
            'continue_commands_acknowledged': dispatch['continued_post_count'],
            'network_responses_correlated': dispatch['network_response_count'],
            'execution_unknown': dispatch['execution_unknown'], 'automatic_retry_count': 0}
        report['new_explicit_post_requests_by_test'] = dispatch['continue_commands_attempted']
        report['application_read_post_dispatched_by_test'] = bool(dispatch['continue_commands_attempted'])
        report['persistent_read_marker_confirmed_by_fresh_api_state'] = report['read_single'].get('target_state_confirmed') is True
        cleanup = report.get('cleanup', {})
        forced = cleanup.get('owned_process_termination_attempted') is True
        report['forced_owned_cleanup_used'] = forced
        failed_guard = bool(report['network_summary']['active_error_count'] or report['network_summary']['closing_error_count'])
        failed_cleanup = report['status'] == 'OWNED_BROWSER_CLEANUP_FAILED' or not cleanup.get('owned_process_exit_confirmed')
        if forced or failed_guard or failed_cleanup:
            report['read_single']['acceptance_confirmed'] = False
            report['read_single']['acceptance_revocation_reason'] = ('OWNED_BROWSER_CLEANUP_NOT_NORMAL' if forced or failed_cleanup else 'GUARD_ERROR')
            if report['status'] != 'OWNED_BROWSER_CLEANUP_FAILED':
                report['status'] = 'OWNED_BROWSER_FORCED_CLEANUP_NOT_ACCEPTED' if forced else 'REQUEST_GUARD_ERROR' if failed_guard else report['status']
        if dispatch['execution_unknown']:
            report['read_single']['acceptance_confirmed'] = False
            report['read_single']['status'] = 'READ_OUTCOME_UNKNOWN_NO_RETRY'
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        report['limits'] = [
            'One persistent read marker for one authorized newest current unread info notification; no read-all, settings, login, fixture, message, deletion, or rollback.',
            'Target ID, token, owner settings and content remain in memory; artifacts use explicit safe field allowlists. No cookies, screenshots or HAR.',
            'List ok is HTTP Response.ok, not a JSON ok field. The positive read requires JSON ok === true plus the same target read in fresh GET/UI.',
            'A coherent counter is an observed adjacent result; unobserved concurrent global writes cannot be excluded. A target outside the current 30 makes state inconclusive.',
            'Ordinary cache, session, audit and rate bookkeeping may occur, including under GET. No zero-all-DML or independent SQL-readback claim.',
            'Guard covers the newly owned controlled page target; existing background browser processes are outside this measurement.',
            'Guard remains attached until owned browser exit. Forced owned cleanup is recorded and prevents full narrow acceptance.',
            'This narrow read-single never closes full AP002, changes 6/126, R231 150/102/48/0 or authorizes release. No automatic repetition after any uncertain dispatch.',
        ]
        _write_artifact('AP002_READ_SINGLE_OBSERVATION.json', report)
    return report


if __name__ == '__main__':
    raise SystemExit('Import observe_owned_driver from the approved no-login coordinator. No browser started.')
