"""One addressed AP002 routing/guard diagnostic in the local owned Cloud browser.

Prepared callable module. Caller supplies a newly owned blank driver after the actual profile preflight.
No login, clicks, form submission, notification writes, settings writes, screenshots,
HAR, DOM export, cookie access, or raw response/body/header export is performed.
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
TARGET = SITE + '/admin2/index.php?s=notify'
LOGIN_PAGE = SITE + '/admin2/login.php'
VSAG_NOT_FOUND_LITERAL = '<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex"><title>Страница не найдена</title><p>Страница не найдена</p>'
VSAG_NOT_FOUND_BYTES = VSAG_NOT_FOUND_LITERAL.encode('utf-8')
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


EXPECTED_SOURCE_PINS.update({
    'admin2/login.php': {'size_bytes': 2295, 'sha256': 'e5ed58f411e7808f6b47432e7297ce2859b6480967f80b1a4508a1d7efeb435f'},
    'admin2/api/login.php': {'size_bytes': 118, 'sha256': 'f9041dd1882c664dad992c6cc65da95c2f2065acfb028e6fc0c7ba8dad1e6630'},
    'api/v7/admin-login.php': {'size_bytes': 17161, 'sha256': '95695ef6e8a4d90d06272e0ab812962d65b172a54ec68e398a9c5fb3673abb02'},
})

ROUTE_DOM_JS = r"""
return (() => {
  const root = document.querySelector('[data-vd-root]');
  const visible = node => Boolean(node && node.getClientRects().length && getComputedStyle(node).visibility !== 'hidden' && getComputedStyle(node).display !== 'none');
  const sameOrigin = location.origin === 'https://cc131013.tw1.ru';
  let route = 'OTHER_ORIGIN';
  if (sameOrigin) {
    const p = location.pathname;
    route = p === '/admin2/login.php' ? 'DASH_LOGIN_PAGE' : p === '/admin/login.php' ? 'LEGACY_LOGIN_PAGE' :
      (p === '/admin2/index.php' && new URL(location.href).searchParams.get('s') === 'notify') ? 'NOTIFY_EXPLICIT_ENTRY' :
      (p === '/admin2/' && new URL(location.href).searchParams.get('s') === 'notify') ? 'NOTIFY_DIRECTORY' : 'OTHER_SAME_ORIGIN';
  }
  const username = root && root.querySelector('input[autocomplete="username"][aria-label="Логин или почта"]');
  const password = root && root.querySelector('input[type="password"][autocomplete="current-password"][aria-label="Пароль"]');
  const button = root && Array.from(root.querySelectorAll('button')).find(node => node.textContent.trim() === 'Войти');
  const loginApi = root ? root.getAttribute('data-login-api') : null;
  const dataLogin = Boolean(root && root.hasAttribute('data-login'));
  const box = Boolean(root && root.querySelector('.vd-login__box'));
  const usernameVisible = visible(username), passwordVisible = visible(password), buttonVisible = visible(button);
  return {
    route_class: route, same_origin: sameOrigin,
    root_present: Boolean(root), screen_is_notify: Boolean(root && root.getAttribute('data-screen') === 'notify'),
    title_matches_vsag_not_found: document.title === 'Страница не найдена',
    title_matches_site_404: document.title === '404 — ВикСейл',
    data_login_present: dataLogin, login_box_present: box,
    login_api_is_expected: loginApi === '/admin2/api/login' || loginApi === '/api/v7/admin/login',
    username_input_visible: usernameVisible, password_input_visible: passwordVisible, sign_in_button_visible: buttonVisible,
    standard_login_form_observed: dataLogin && box && usernameVisible && passwordVisible && buttonVisible,
    input_values_read: false,
    service_worker_controller_present: Boolean(navigator.serviceWorker && navigator.serviceWorker.controller)
  };
})();
"""

DIRECT_SAFE_GET_JS = r"""
const path = arguments[0], literal = arguments[1], done = arguments[arguments.length - 1];
(async () => {
  const allowed = new Set(['/admin2/api/notify?action=list', '/admin2/api/login?action=password']);
  if (location.origin !== 'https://cc131013.tw1.ru' || !allowed.has(path)) {
    done({attempted: false, observed: false, reason: 'EXACT_SAME_ORIGIN_GET_SCOPE_REQUIRED'}); return;
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  const result = {attempted: true, observed: false, method: 'GET', diagnostic_request: true,
                  raw_payload_exported: false, settings_values_exported: false};
  try {
    const response = await fetch(path, {method: 'GET', mode: 'same-origin', credentials: 'same-origin', signal: controller.signal});
    result.status = Number.isInteger(response.status) ? response.status : 0;
    result.response_redirected = Boolean(response.redirected);
    const expected = new URL(path, location.origin), actual = new URL(response.url);
    result.response_same_endpoint = actual.origin === expected.origin && actual.pathname === expected.pathname
      && actual.searchParams.get('action') === expected.searchParams.get('action') && !response.redirected;
    const contentType = response.headers.get('content-type') || '';
    result.content_type_is_json = /^application\/json(?:\s*;|$)/i.test(contentType);
    result.content_type_is_html = /^text\/html(?:\s*;|$)/i.test(contentType);
    const bytes = new Uint8Array(await response.arrayBuffer());
    result.observed = true;
    if (bytes.length > 2000000) { result.body_available = false; result.reason = 'BODY_SIZE_LIMIT'; done(result); return; }
    result.body_available = true;
    const known = new TextEncoder().encode(literal);
    result.matches_169_byte_vsag_literal = bytes.length === 169 && known.length === 169 && bytes.every((value, index) => value === known[index]);
    let data;
    try { data = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes)); }
    catch (_) { result.json_parsed = false; done(result); return; }
    result.json_parsed = true;
    const object = data !== null && typeof data === 'object' && !Array.isArray(data);
    const own = key => object && Object.prototype.hasOwnProperty.call(data, key);
    const integer = value => Number.isSafeInteger(value) && value >= 0;
    const items = object && Array.isArray(data.items) ? data.items : null;
    result.body_is_object = object;
    result.items_is_array = Boolean(items);
    result.items_count = items ? items.length : null;
    result.item_field_types_valid = Boolean(items && items.every(item => item !== null && typeof item === 'object' && !Array.isArray(item)
      && Number.isSafeInteger(item.id) && item.id > 0 && typeof item.kind === 'string' && typeof item.severity === 'string'
      && typeof item.title === 'string' && (item.text === null || typeof item.text === 'string') && typeof item.link === 'string'
      && typeof item.created_at === 'string' && typeof item.label === 'string' && typeof item.is_read === 'boolean'));
    result.unread_is_nonnegative_integer = object && integer(data.unread);
    result.last_id_is_nonnegative_integer = object && integer(data.last_id);
    result.last_id_matches_initial_list = Boolean(items && integer(data.last_id) && data.last_id === (items.length ? items[0].id : 0));
    result.rows_field_present = own('rows');
    result.error_field_present = own('error');
    result.settings_field_present = own('settings');
    result.settings_is_object = own('settings') && data.settings !== null && typeof data.settings === 'object' && !Array.isArray(data.settings);
    const code = object && data.error && typeof data.error === 'object' ? data.error.code : null;
    const knownCodes = new Set(['AUTH_REQUIRED', 'AUTH', 'UNAUTHORIZED', 'LOGIN_REQUIRED', 'CODE_REQUIRED', 'TWOFA', 'ACK_REQUIRED',
      'FORBIDDEN', 'VIEW_ONLY', 'METHOD', 'NOT_FOUND', 'NOT_AVAILABLE', 'SERVER', 'AUTH_CHANGED']);
    result.error_code_class = code == null ? null : knownCodes.has(code) ? code : 'OTHER_CODE';
    result.initial_list_contract_observed = result.status === 200 && result.response_same_endpoint && result.content_type_is_json
      && result.body_is_object && result.items_is_array && result.items_count <= 30 && result.item_field_types_valid
      && result.unread_is_nonnegative_integer && result.last_id_is_nonnegative_integer && result.last_id_matches_initial_list
      && !result.rows_field_present && !result.error_field_present;
    done(result);
  } catch (error) {
    result.reason = error && error.name === 'AbortError' ? 'GET_TIMEOUT' : 'GET_OR_BODY_FAILED';
    done(result);
  } finally { clearTimeout(timer); }
})();
"""


def summarize_vsag_document(reply, metadata):
    """Summarize the original response from the same typed CDP session."""
    result = {'observed': False, 'matches_169_byte_vsag_literal': None,
              'status': metadata.get('status'), 'response_route_class': metadata.get('route'),
              'content_type_is_html': metadata.get('content_type_is_html'),
              'content_type_is_json': metadata.get('content_type_is_json'),
              'same_cdp_connection_used': True, 'raw_body_exported': False}
    if not isinstance(reply, (tuple, list)) or len(reply) != 2 or not isinstance(reply[0], str) or type(reply[1]) is not bool:
        result['reason'] = 'CDP_BODY_SHAPE_UNAVAILABLE'
        return result
    text, encoded = reply
    if len(text) > 2_800_000:
        result['reason'] = 'BODY_SIZE_LIMIT'
        return result
    raw = base64.b64decode(text, validate=True) if encoded else text.encode('utf-8')
    if len(raw) > 2_000_000:
        result['reason'] = 'BODY_SIZE_LIMIT'
        return result
    result['observed'] = True
    result['matches_169_byte_vsag_literal'] = raw == VSAG_NOT_FOUND_BYTES
    return result


def route_inference(document, direct_list, control, login_form, sources):
    protected_literal = bool(
        (document.get('status') == 404 and document.get('response_route_class') == 'notify_document'
         and document.get('matches_169_byte_vsag_literal') is True)
        or (direct_list.get('status') == 404 and direct_list.get('response_same_endpoint')
            and direct_list.get('matches_169_byte_vsag_literal') is True))
    control_seen = bool(control.get('status') == 405 and control.get('error_code_class') == 'METHOD'
                        and control.get('content_type_is_json') and control.get('response_same_endpoint'))
    grounded = bool(sources.get('all_required_pins_match') and sources.get('extra_route_sources_verified')
                    and protected_literal and control_seen)
    return {
        'status': 'SOURCE_GROUNDED_VSAG_GUARD_INFERENCE' if grounded else 'OBSERVATIONS_ONLY',
        'protected_exact_vsag_literal_observed': protected_literal,
        'open_login_method_control_observed': control_seen,
        'direct_diagnostic_list_contract_observed': direct_list.get('initial_list_contract_observed') is True,
        'standard_login_form_observed': login_form.get('standard_login_form_observed') is True,
        'bounded_staff_guard_inference': 'PROTECTED_REQUEST_NOT_ACCEPTED_BY_STAFF_GUARD' if grounded else 'NOT_ESTABLISHED',
        'session_expiration_or_specific_auth_cause': 'NOT_ESTABLISHED',
        'routing_after_the_protected_guard': 'NOT_ESTABLISHED',
        'login_control_or_form_proves_auth_state': False,
        'scope': 'Adjacent addressed GETs in one guarded owned session. No login attempt, exact auth-state endpoint, role/write acceptance or full AP002 acceptance.'
    }


class CheckFailure(Exception):
    pass


def category(url):
    """Classify only known safe routes; never return an arbitrary URL/query."""
    parsed = urlsplit(str(url))
    if parsed.scheme != 'https' or parsed.hostname != 'cc131013.tw1.ru':
        return 'other_origin_or_scheme'
    values = parse_qs(parsed.query, keep_blank_values=True)
    action = values.get('action', [''])[0]
    if parsed.path in ('/admin2/', '/admin2/index.php') and values.get('s', [''])[0] == 'notify':
        return 'notify_document'
    if parsed.path in ('/admin2/login.php', '/admin/login.php'):
        return 'login_document'
    if parsed.path in NOTIFY_PATHS:
        return 'notify_' + action if action in ('list', 'read', 'settings') else 'notify_other_action'
    if parsed.path == '/admin2/api/login' and action == 'password':
        return 'login_password_method_control'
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
        'schema': 'viksale-ap002-addressed-route-diagnostic/v1',
        'job_id': os.environ.get('CLOUD_AGENT_JOB_ID'), 'stream_id': os.environ.get('CLOUD_AGENT_STREAM_ID'),
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'NOT_STARTED', 'target': TARGET,
        'source_project_commit': SOURCE_COMMIT,
        'observer_sha256': hashlib.sha256(OBSERVER_JS.encode()).hexdigest(),
        'diagnostic_fetch_sha256': hashlib.sha256(DIRECT_SAFE_GET_JS.encode()).hexdigest(),
        'browser_started': False, 'navigation_attempted': False, 'webdriver_quit_returned': False,
        'user_actions_executed': 0, 'manual_or_automatic_login_attempted': False,
        'new_explicit_api_requests_by_test': 0, 'document_navigation_attempts': 0, 'cookie_api_calls': 0,
        'normal_list_get_and_render_observed': False, 'list_observation_confirmed': False,
        'raw_data_exports': 0, 'screenshots': 0,
        'all_site_database_writes_claimed_zero': False,
        'allowed_get_side_effects': 'Ordinary existing cache/rate/audit bookkeeping may occur; not disabled, inspected or counted by this browser observation.',
        'application_read_settings_post_executed_by_test': False,
        'guard_scope': 'Controlled page target before navigation; GET unchanged, every intercepted non-GET failed by CDP. No endpoint-name guesses.',
        'service_worker_bypassed_for_controlled_page': False,
        'auth_functions_modified': False, 'full_page_acceptance': False,
        'php_or_installation_validation_by_this_script': False,
        'dom': None
    }
    if not owns_driver:
        raise CheckFailure('OWNED_DRIVER_REQUIRED')
    connection = None
    owned_process = None
    command_lock = threading.Lock()
    counter_lock = threading.Lock()
    counters = {'continued_get': Counter(), 'blocked_non_get': Counter(), 'response_status_counts': Counter(), 'active_error_count': 0, 'closing_error_count': 0}
    closing = threading.Event()
    document_response = {'request_id': None, 'status': None, 'route': None}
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
        report['source_evidence']['extra_route_sources_verified'] = isinstance(source_evidence, dict) and source_evidence.get('extra_route_sources_verified') is True
        from selenium.common.exceptions import TimeoutException
        if driver.current_url not in ('data:,', 'about:blank', 'chrome://newtab/', 'chrome://new-tab-page/'):
            raise CheckFailure('OWNED_BLANK_TARGET_REQUIRED')
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(8)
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
            # Do not read request headers, cookies or post_data. Never supply
            # replacement headers, method, URL, body, or synthetic responses.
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
                with counter_lock:
                    counters['response_status_counts'][route + ':' + str(status)] += 1
                    kind = getattr(event, 'type_', None)
                    kind = getattr(kind, 'value', str(kind))
                    if route in ('notify_document', 'login_document') and kind == 'Document':
                        document_response['request_id'] = event.request_id
                        document_response['status'] = status
                        document_response['route'] = route
                        mime = str(getattr(event.response, 'mime_type', '')).lower().split(';', 1)[0]
                        document_response['content_type_is_html'] = mime == 'text/html'
                        document_response['content_type_is_json'] = mime == 'application/json'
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
        driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': OBSERVER_JS})
        def capture_document():
            with counter_lock:
                metadata = dict(document_response)
            if metadata.get('request_id') is None:
                return {'observed': False, 'reason': 'DOCUMENT_RESPONSE_NOT_CAPTURED',
                        'matches_169_byte_vsag_literal': None, 'status': metadata.get('status')}
            acquired = False
            try:
                acquired = command_lock.acquire(timeout=7)
                if not acquired:
                    raise CheckFailure('CDP_BODY_COMMAND_LOCK_TIMEOUT')
                # Preserve the request id's originating CDP connection/session.
                reply = connection.execute(devtools.network.get_response_body(metadata['request_id']))
                return summarize_vsag_document(reply, metadata)
            except Exception as error:
                return {'observed': False, 'reason': 'DOCUMENT_BODY_UNAVAILABLE',
                        'status': metadata.get('status'), 'response_route_class': metadata.get('route'),
                        'same_cdp_connection_used': True, 'matches_169_byte_vsag_literal': None,
                        'error_type': type(error).__name__}
            finally:
                if acquired:
                    command_lock.release()

        def navigate_document(url, inspect_body=True):
            if counts()['active_error_count']:
                raise CheckFailure('REQUEST_GUARD_ERROR')
            with counter_lock:
                document_response.clear()
                document_response.update(request_id=None, status=None, route=None)
            report['navigation_attempted'] = True
            report['document_navigation_attempts'] += 1
            phase = {'navigation_attempted': True, 'navigation_timeout': False}
            try:
                driver.get(url)
            except TimeoutException:
                phase['navigation_timeout'] = True
            phase['dom'] = driver.execute_script(ROUTE_DOM_JS)
            if inspect_body:
                phase['document'] = capture_document()
            else:
                with counter_lock:
                    phase['document'] = {'status': document_response.get('status'),
                                         'response_route_class': document_response.get('route'),
                                         'body_not_requested': True}
            return phase

        def explicit_get(path):
            if counts()['active_error_count']:
                raise CheckFailure('REQUEST_GUARD_ERROR')
            try:
                value = driver.execute_async_script(DIRECT_SAFE_GET_JS, path, VSAG_NOT_FOUND_LITERAL)
                if not isinstance(value, dict):
                    return {'attempted': True, 'observed': False, 'reason': 'SAFE_GET_SUMMARY_UNAVAILABLE'}
                return value
            except Exception as error:
                return {'attempted': True, 'observed': False, 'reason': 'SAFE_GET_EXECUTION_ERROR',
                        'error_type': type(error).__name__}

        # Exactly two planned document navigations and two explicit diagnostic
        # API GETs. The application's own startup GETs remain distinct evidence.
        entry = navigate_document(TARGET)
        report['explicit_notify_entry'] = entry
        report['initial_ui_observation_before_direct_fetch'] = driver.execute_script(
            'return window.__ap002ReadOnlyObservation ? window.__ap002ReadOnlyObservation.snapshot() : null;')
        direct_list = explicit_get('/admin2/api/notify?action=list')
        report['direct_notify_list_get'] = direct_list
        report['new_explicit_api_requests_by_test'] += int(direct_list.get('attempted') is True)
        pins = report['source_evidence']
        if pins.get('all_required_pins_match') and pins.get('extra_route_sources_verified'):
            control = explicit_get('/admin2/api/login?action=password')
        else:
            control = {'attempted': False, 'observed': False,
                       'reason': 'READONLY_LOGIN_CONTROL_SOURCE_PINS_NOT_VERIFIED'}
        report['open_login_get_method_control'] = control
        report['new_explicit_api_requests_by_test'] += int(control.get('attempted') is True)
        login = navigate_document(LOGIN_PAGE, inspect_body=False)
        report['login_page_observation'] = login
        report['bounded_inference'] = route_inference(entry['document'], direct_list, control, login['dom'], pins)
        report['status'] = 'ROUTE_DIAGNOSTIC_COMPLETED'
        report['all_four_addressed_steps_attempted'] = bool(
            report['document_navigation_attempts'] == 2 and direct_list.get('attempted') and control.get('attempted'))
        report['direct_diagnostic_list_contract_observed'] = direct_list.get('initial_list_contract_observed') is True
        report['effective_role_attribution'] = {'status': 'NOT_ESTABLISHED', 'scope': 'This addressed routing diagnostic does not accept effective role.'}
    except Exception as error:
        report['status'] = str(error) if isinstance(error, CheckFailure) else 'EXECUTION_ERROR'
        report['error_type'] = type(error).__name__
        # Never export exception text, traceback, capabilities, response bodies,
        # DOM text, profile contents or network headers.
    finally:
        closing.set()
        if driver is not None:
            _close_owned_driver(driver, connection, owned_process, report)
        report['network_summary'] = counts()
        if report['network_summary']['active_error_count']:
            if report['status'] != 'OWNED_BROWSER_CLEANUP_FAILED':
                report['status'] = 'REQUEST_GUARD_ERROR'
            report['list_observation_confirmed'] = False
            report['normal_list_get_and_render_observed'] = False
            report['effective_role_attribution'] = attribute_effective_role(None, None, report['source_evidence'], False)
            if 'bounded_inference' in report:
                report['bounded_inference']['status'] = 'NOT_ESTABLISHED_GUARD_ERROR'
                report['bounded_inference']['bounded_staff_guard_inference'] = 'NOT_ESTABLISHED'
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        report['limits'] = [
            'Two addressed document GETs and two explicit diagnostic API GETs are planned. The explicit list fetch is not an ordinary UI-list acceptance.',
            'The login?action=password control is GET-only and source-verified to return METHOD before CSRF/rate/auth actions; its result is not an auth-state endpoint.',
            'An observed login form does not establish that a staff session is absent. No fields are read or filled and no button is clicked.',
            'Exact vsag literal plus the adjacent open METHOD handler supports only a bounded guard inference; session expiry and the specific auth cause remain unmeasured.',
            'No raw body/header, notification value/ID/link, cookie, settings value, CSRF token, input value, complete DOM, screenshot or HAR is exported.',
            'GET session/cache/rate/audit effects may occur. In particular the existing login page sets its ordinary session return path.',
            'Every intercepted non-GET remains blocked. Guard and service-worker bypass cover the controlled page target, not all background processes.',
            'This diagnostic establishes no read/settings writes, multirole acceptance, full AP002 acceptance or R231 release authorization.'
        ]
    return report


if __name__ == '__main__':
    raise SystemExit('Import observe_owned_driver from the coordinator-owned runtime. No browser is started by this module.')
