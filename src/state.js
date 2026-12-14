(function (root, factory) {
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = factory();
  } else {
    root.ArchiveState = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : window, function () {
  'use strict';

  var STORAGE_KEY = '77net_archive_state_v1';

  var DEFAULT_STATE = {
    viewMode: 'remastered',    // 'remastered' | 'original' | 'split'
    theme: 'classic',          // 'classic' | 'hivis'
    crt: false,                // boolean
    readingMode: 'page',       // 'page' | 'feed'
    orderMode: 'complete',     // 'complete' | 'chronological' | 'ao3'
    subset: 'all',             // 'all' | 'ao3' | 'recovered' | 'bonus' | 'media'
    handle: '',                // canonical handle or ''
    query: '',                 // search string
    readIds: []                // array of entry ids
  };

  function parseHash(hashStr) {
    if (!hashStr || typeof hashStr !== 'string') {
      return { entryId: null, messageIndex: null };
    }
    var cleaned = hashStr.replace(/^#/, '').trim();
    if (!cleaned) {
      return { entryId: null, messageIndex: null };
    }
    var match = cleaned.match(/^([A-Za-z0-9_-]+)(?::m(\d+))?$/);
    if (!match) {
      return { entryId: null, messageIndex: null };
    }
    var entryId = match[1];
    var messageIndex = match[2] !== undefined ? parseInt(match[2], 10) : null;
    if (messageIndex !== null && (isNaN(messageIndex) || messageIndex < 0)) {
      messageIndex = null;
    }
    return { entryId: entryId, messageIndex: messageIndex };
  }

  function serializeHash(entryId, messageIndex) {
    if (!entryId) return '';
    if (typeof messageIndex === 'number' && !isNaN(messageIndex) && messageIndex >= 0) {
      return '#' + entryId + ':m' + messageIndex;
    }
    return '#' + entryId;
  }

  function getAdjacentEntryId(visibleEntries, currentEntryId, delta) {
    if (!Array.isArray(visibleEntries) || visibleEntries.length === 0) {
      return null;
    }
    var idx = -1;
    for (var i = 0; i < visibleEntries.length; i++) {
      if (visibleEntries[i] && visibleEntries[i].id === currentEntryId) {
        idx = i;
        break;
      }
    }
    if (idx === -1) {
      return delta >= 0 ? visibleEntries[0].id : visibleEntries[visibleEntries.length - 1].id;
    }
    var nextIdx = idx + delta;
    if (nextIdx < 0 || nextIdx >= visibleEntries.length) {
      return null;
    }
    return visibleEntries[nextIdx].id;
  }

  function clampViewMode(viewMode, isDesktop) {
    var allowed = { remastered: true, original: true, split: true };
    var mode = allowed[viewMode] ? viewMode : 'remastered';
    if (!isDesktop && mode === 'split') {
      return 'remastered';
    }
    return mode;
  }

  function markRead(readIds, entryId) {
    var list = Array.isArray(readIds) ? readIds.slice() : [];
    if (!entryId) return list;
    if (list.indexOf(entryId) === -1) {
      list.push(entryId);
    }
    return list;
  }

  function loadState(storage, key) {
    var k = key || STORAGE_KEY;
    var base = Object.assign({}, DEFAULT_STATE, { readIds: [] });
    if (!storage || typeof storage.getItem !== 'function') {
      return base;
    }
    try {
      var raw = storage.getItem(k);
      if (!raw) return base;
      var parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== 'object') return base;
      return {
        viewMode: ['remastered', 'original', 'split'].indexOf(parsed.viewMode) !== -1 ? parsed.viewMode : base.viewMode,
        theme: ['classic', 'light'].indexOf(parsed.theme) !== -1 ? parsed.theme : base.theme,
        crt: Boolean(parsed.crt),
        readingMode: ['page', 'feed'].indexOf(parsed.readingMode) !== -1 ? parsed.readingMode : base.readingMode,
        orderMode: ['complete', 'chronological', 'ao3'].indexOf(parsed.orderMode) !== -1 ? parsed.orderMode : base.orderMode,
        subset: ['all', 'archival', 'ao3', 'recovered', 'continuation', 'bonus', 'media'].indexOf(parsed.subset) !== -1 ? parsed.subset : base.subset,
        handle: typeof parsed.handle === 'string' ? parsed.handle : '',
        query: '',
        readIds: Array.isArray(parsed.readIds) ? parsed.readIds.filter(function (x) { return typeof x === 'string'; }) : []
      };
    } catch (_err) {
      return base;
    }
  }

  function saveState(storage, state, key) {
    var k = key || STORAGE_KEY;
    if (!storage || typeof storage.setItem !== 'function' || !state) {
      return false;
    }
    try {
      var payload = {
        viewMode: state.viewMode,
        theme: state.theme,
        crt: Boolean(state.crt),
        readingMode: state.readingMode,
        orderMode: state.orderMode,
        subset: state.subset,
        handle: state.handle || '',
        readIds: Array.isArray(state.readIds) ? state.readIds : []
      };
      storage.setItem(k, JSON.stringify(payload));
      return true;
    } catch (_err) {
      return false;
    }
  }

  return {
    STORAGE_KEY: STORAGE_KEY,
    DEFAULT_STATE: DEFAULT_STATE,
    parseHash: parseHash,
    serializeHash: serializeHash,
    getAdjacentEntryId: getAdjacentEntryId,
    clampViewMode: clampViewMode,
    markRead: markRead,
    loadState: loadState,
    saveState: saveState
  };
});
