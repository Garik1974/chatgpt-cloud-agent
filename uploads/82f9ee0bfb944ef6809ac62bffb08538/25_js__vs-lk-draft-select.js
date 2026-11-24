(function () {
  'use strict';
  var root = document.getElementById('vslAddAd');
  if (!root || !window.VSL || typeof window.VSL.api !== 'function') return;
  var draft = String(root.getAttribute('data-draft') || '');
  var listing = String(root.getAttribute('data-listing') || '');
  var selectedDraft = /^[1-9][0-9]{0,18}$/.test(draft);
  var editing = /^[1-9][0-9]{0,18}$/.test(listing);
  var revision = null, draftRevision = null;
  var original = window.VSL.api;
  function token(value) { return typeof value === 'string' && /^[a-f0-9]{64}$/.test(value) ? value : null; }
  function syncPickerFields(data) {
    if (!data || typeof data !== 'object') return;
    if (!data.f || typeof data.f !== 'object' || Array.isArray(data.f)) data.f = {};
    document.querySelectorAll('#vaFields select[name^="f."],#vaFields input[type="hidden"][name^="f."]').forEach(function (field) {
      if (field.disabled) return;
      var key = String(field.name || '').slice(2);
      if (!/^[A-Za-z0-9_-]{1,40}$/.test(key)) return;
      data.f[key] = field.multiple
        ? Array.prototype.filter.call(field.options, function (option) { return option.selected; }).map(function (option) { return option.value; })
        : String(field.value || '');
    });
  }
  window.VSL.api = function () {
    var args = Array.prototype.slice.call(arguments);
    var url = String(args[0] || '');
    var isConfig = /\/lk\/addad\/config(?:\?|$)/.test(url);
    var isDraft = /\/lk\/addad\/draft$/.test(url);
    var isPublish = /\/lk\/addad\/publish$/.test(url);
    if (isConfig && selectedDraft && !editing && url.indexOf('?') < 0) args[0] = url + '?draft_id=' + encodeURIComponent(draft);
    if (/\/lk\/addad\/(?:draft|hold|publish)$/.test(url) && args[1] && args[1].data) syncPickerFields(args[1].data);
    if (editing && (isDraft || isPublish) && args[1] && String(args[1].listing_id) === listing) {
      args[1] = Object.assign({}, args[1], { revision: revision, draft_revision: draftRevision });
    }
    var result = original.apply(this, args);
    if (!editing || (!isConfig && !isDraft)) return result;
    return Promise.resolve(result).then(function (response) {
      if (response && response.ok && response.data) {
        if (isConfig && response.data.listing && String(response.data.listing.id) === listing) {
          revision = token(response.data.listing.revision);
          draftRevision = token(response.data.draft && response.data.draft.revision);
          if (response.data.listing.stale_draft_preserved && typeof window.VSL.toast === 'function') {
            window.VSL.toast('Объявление изменилось. Открыта текущая версия; прежний черновик сохранён отдельно');
          }
        } else if (isDraft) draftRevision = token(response.data.draft_revision);
      }
      return response;
    });
  };
}());
