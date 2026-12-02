'use strict';
(function () {
  const observation = window.__AP009_FIXTURE__;
  const api = window.module && window.module.exports;
  if (!observation || !api || typeof api.install !== 'function') throw new Error('FIXTURE_ACCOUNTING_EXPORT_MISSING');
  delete window.module;
  const facade = Object.freeze({
    document: window.document,
    location: Object.freeze({origin: observation.originFacade}),
    fetch: window.fetch,
    AbortController: window.AbortController,
    setTimeout: window.setTimeout.bind(window),
    clearTimeout: window.clearTimeout.bind(window),
    URL: window.URL,
    Blob: window.Blob
  });
  (window.VSDashPlugins = window.VSDashPlugins || []).push(function (dash) {
    try {
      api.install(dash, facade);
      observation.registration = {method: 'unchanged_commonjs_install_via_native_plugin_registry',
        syntheticOriginOnly: true, realDocument: facade.document === document,
        registered: typeof dash.SCREENS.acc === 'function'};
    } catch (error) {
      observation.errors.push({message: 'FIXTURE_REGISTRATION_FAILED', detail: String(error.message).slice(0, 200)});
      throw error;
    }
  });
}());
