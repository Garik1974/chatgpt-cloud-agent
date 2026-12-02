'use strict';
(function () {
  const ORIGIN = window.location.origin;
  if (window.location.protocol !== 'http:' || window.location.hostname !== '127.0.0.1' ||
      !/^\d+$/.test(window.location.port) || !window.location.pathname.startsWith('/admin2/')) {
    throw new Error('FIXTURE_LOOPBACK_ORIGIN_REQUIRED');
  }
  const root = document.querySelector('[data-vd-root]');
  const theme = document.documentElement.getAttribute('data-theme');
  const state = root.getAttribute('data-fixture-state');
  const fixture = JSON.parse(document.getElementById('ap009FixtureData').textContent);
  const observation = {scope: 'partial_offline_component_rendering', originFacade: ORIGIN,
    state, theme, requests: [], unexpected: [], errors: [], rejections: [], cspViolations: [],
    logOverflow: false, registration: null};
  function append(list, value) {
    if (list.length >= 32) { observation.logOverflow = true; return; }
    list.push(value);
  }
  function short(value) { return String(value == null ? '' : value).slice(0, 250); }
  Object.defineProperty(window, '__AP009_FIXTURE__', {value: observation, writable: false, configurable: false});
  window.addEventListener('error', function (event) {
    append(observation.errors, {message: short(event.message || 'RESOURCE_ERROR'), line: event.lineno || 0});
  });
  window.addEventListener('unhandledrejection', function (event) {
    append(observation.rejections, short(event.reason && event.reason.message || event.reason));
  });
  document.addEventListener('securitypolicyviolation', function (event) {
    append(observation.cspViolations, {directive: short(event.effectiveDirective), blocked: short(event.blockedURI)});
  });
  if (!fixture.test_only || !['light', 'dark'].includes(theme) || !['success', 'disabled'].includes(state)) {
    throw new Error('FIXTURE_CONFIGURATION_INVALID');
  }
  // Only this newly created fixture profile is used. No existing user profile is read.
  localStorage.setItem('vs_admin_theme', theme);
  localStorage.removeItem('vs_admin_dim');
  localStorage.removeItem('vd_closed');
  function denied(kind, value) {
    append(observation.unexpected, {kind, value: short(value)});
    throw new Error('FIXTURE_NETWORK_DENIED_' + kind);
  }
  function fixtureFetch(input, init) {
    try {
      const value = typeof input === 'string' ? input : input && input.url || String(input);
      const url = new URL(value, ORIGIN);
      const method = String(init && init.method || input && input.method || 'GET').toUpperCase();
      const action = url.searchParams.get('action');
      const record = {method, path: url.pathname, action, from: url.searchParams.get('from'),
        to: url.searchParams.get('to'), seg: url.searchParams.get('seg'), source: 'synthetic_fetch_stub'};
      append(observation.requests, record);
      if (url.origin !== ORIGIN || method !== 'GET' || url.username || url.password || url.hash) {
        denied('FETCH_SCOPE', method + ' ' + url.origin + url.pathname);
      }
      let body, status = 200;
      if (url.pathname === '/admin2/api/dash' && action === 'badges') {
        body = {gate: {setup: false, fin_allowed: true, ok: {login: true, finance: true}},
          items: {}, notify_unread: 0, problems: 0, prefs: {theme}};
      } else if (url.pathname === '/admin2/api/acc' && action === 'summary' &&
          !url.searchParams.has('format') && /^\d{4}-\d{2}-\d{2}$/.test(record.from || '') &&
          /^\d{4}-\d{2}-\d{2}$/.test(record.to || '') && ['all', 'private', 'business'].includes(record.seg)) {
        if (state === 'disabled') {
          status = 404;
          body = {error: {code: 'ACCOUNTANT_DISABLED', message: 'Synthetic disabled fixture'}};
        } else {
          body = JSON.parse(JSON.stringify(fixture.summary));
          body.period = {from: record.from, to: record.to}; body.seg = record.seg;
          body.days[0].day = record.from;
        }
      } else denied('FETCH_ROUTE', method + ' ' + url.pathname + '?' + action);
      record.status = status;
      return Promise.resolve(new Response(JSON.stringify(body), {status, headers: {'Content-Type': 'application/json'}}));
    } catch (error) { return Promise.reject(error); }
  }
  // There is deliberately no reference to native fetch and no network fallback.
  Object.defineProperty(window, 'fetch', {value: fixtureFetch, writable: false, configurable: false});
  for (const name of ['XMLHttpRequest', 'WebSocket', 'EventSource', 'Worker', 'SharedWorker', 'RTCPeerConnection']) {
    Object.defineProperty(window, name, {value: function (value) { return denied(name, value); }, writable: false, configurable: false});
  }
  Object.defineProperty(navigator, 'sendBeacon', {value: function (url) { return denied('SEND_BEACON', url); }, writable: false, configurable: false});
  Object.defineProperty(window, 'open', {value: function (url) { return denied('WINDOW_OPEN', url); }, writable: false, configurable: false});
  // The unchanged accounting asset exports its public install API in this fixture.
  // The separate registration adapter supplies a synthetic URL-construction origin.
  window.module = {exports: {}};
}());
