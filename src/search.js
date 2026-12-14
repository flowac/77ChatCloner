(function (root, factory) {
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = factory();
  } else {
    root.ArchiveSearch = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : window, function () {
  'use strict';

  function buildAliasMap(handlesIndex) {
    var map = Object.create(null);
    if (!Array.isArray(handlesIndex)) return map;
    for (var i = 0; i < handlesIndex.length; i++) {
      var h = handlesIndex[i];
      if (!h || !h.canonical) continue;
      map[h.canonical.toLowerCase()] = h.canonical;
      if (Array.isArray(h.aliases)) {
        for (var j = 0; j < h.aliases.length; j++) {
          if (h.aliases[j]) {
            map[String(h.aliases[j]).toLowerCase()] = h.canonical;
          }
        }
      }
    }
    return map;
  }

  function normalizeHandle(rawHandle, handlesIndex) {
    if (!rawHandle) return '';
    var trimmed = String(rawHandle).trim();
    var map = buildAliasMap(handlesIndex);
    var lower = trimmed.toLowerCase();
    if (map[lower]) return map[lower];
    return trimmed;
  }

  function entryHasMedia(entry) {
    if (!entry || !Array.isArray(entry.messages)) return false;
    for (var i = 0; i < entry.messages.length; i++) {
      if (entry.messages[i] && entry.messages[i].image && entry.messages[i].image.src) {
        return true;
      }
    }
    return false;
  }

  function entryHasHandle(entry, canonicalHandle, handlesIndex) {
    if (!canonicalHandle) return true;
    if (!entry || !Array.isArray(entry.messages)) return false;
    var target = normalizeHandle(canonicalHandle, handlesIndex).toLowerCase();
    var map = buildAliasMap(handlesIndex);
    for (var i = 0; i < entry.messages.length; i++) {
      var m = entry.messages[i];
      if (!m || !m.handle) continue;
      var norm = (map[String(m.handle).trim().toLowerCase()] || String(m.handle).trim()).toLowerCase();
      if (norm === target) return true;
    }
    return false;
  }

  function sortEntries(entries, orderMode) {
    var list = Array.isArray(entries) ? entries.slice() : [];
    var mode = orderMode || 'complete';

    if (mode === 'ao3') {
      return list
        .filter(function (e) { return e && e.ao3Chapter != null; })
        .sort(function (a, b) { return a.ao3Chapter - b.ao3Chapter; });
    }

    if (mode === 'chronological') {
      return list.sort(function (a, b) {
        var ats = a && a.firstSeen && typeof a.firstSeen.ts === 'number' && a.firstSeen.ts > 0
          ? a.firstSeen.ts
          : Number.MAX_SAFE_INTEGER;
        var bts = b && b.firstSeen && typeof b.firstSeen.ts === 'number' && b.firstSeen.ts > 0
          ? b.firstSeen.ts
          : Number.MAX_SAFE_INTEGER;
        if (ats !== bts) return ats - bts;
        return (a.order || 0) - (b.order || 0);
      });
    }

    // Default: 'complete' (author's curated AO3 order with recovered pages slotted by firstSeen)
    return list.sort(function (a, b) {
      return (a.order || 0) - (b.order || 0);
    });
  }

  function makeSnippet(text, matchIdx, matchLen, radius) {
    var r = typeof radius === 'number' ? radius : 48;
    var start = Math.max(0, matchIdx - r);
    var end = Math.min(text.length, matchIdx + matchLen + r);
    var prefix = start > 0 ? '...' : '';
    var suffix = end < text.length ? '...' : '';
    return prefix + text.slice(start, end) + suffix;
  }

  function findEntryMatches(entry, query) {
    var q = String(query || '').trim();
    if (!q || !entry) return [];
    var qLower = q.toLowerCase();
    var matches = [];

    // Check title & notes
    var titleStr = String(entry.title || '');
    var tIdx = titleStr.toLowerCase().indexOf(qLower);
    if (tIdx !== -1) {
      matches.push({
        messageIndex: null,
        field: 'title',
        handle: null,
        text: titleStr,
        snippet: makeSnippet(titleStr, tIdx, q.length),
        matchStart: tIdx,
        matchEnd: tIdx + q.length
      });
    }

    if (entry.authorNotes) {
      ['before', 'after'].forEach(function (noteKey) {
        var note = entry.authorNotes[noteKey];
        if (!note) return;
        var nStr = String(note);
        var nIdx = nStr.toLowerCase().indexOf(qLower);
        if (nIdx !== -1) {
          matches.push({
            messageIndex: null,
            field: 'note-' + noteKey,
            handle: null,
            text: nStr,
            snippet: makeSnippet(nStr, nIdx, q.length),
            matchStart: nIdx,
            matchEnd: nIdx + q.length
          });
        }
      });
    }

    // Check messages
    if (Array.isArray(entry.messages)) {
      for (var i = 0; i < entry.messages.length; i++) {
        var m = entry.messages[i];
        if (!m) continue;
        var text = String(m.text || '');
        var handle = String(m.handle || '');
        var alt = m.image && m.image.alt ? String(m.image.alt) : '';

        var idx = text.toLowerCase().indexOf(qLower);
        if (idx !== -1) {
          matches.push({
            messageIndex: i,
            field: 'text',
            handle: m.handle || null,
            text: text,
            snippet: makeSnippet(text, idx, q.length),
            matchStart: idx,
            matchEnd: idx + q.length
          });
          continue;
        }

        var hIdx = handle.toLowerCase().indexOf(qLower);
        if (hIdx !== -1) {
          matches.push({
            messageIndex: i,
            field: 'handle',
            handle: m.handle || null,
            text: text || ('<' + handle + '>'),
            snippet: '<' + handle + '>: ' + (text.slice(0, 80) || '[media]'),
            matchStart: hIdx,
            matchEnd: hIdx + q.length
          });
          continue;
        }

        if (alt) {
          var aIdx = alt.toLowerCase().indexOf(qLower);
          if (aIdx !== -1) {
            matches.push({
              messageIndex: i,
              field: 'image-alt',
              handle: m.handle || null,
              text: alt,
              snippet: '[Image: ' + makeSnippet(alt, aIdx, q.length) + ']',
              matchStart: aIdx,
              matchEnd: aIdx + q.length
            });
          }
        }
      }
    }

    return matches;
  }

  function filterEntries(entries, opts, handlesIndex) {
    var options = opts || {};
    var sorted = sortEntries(entries, options.orderMode || 'complete');
    var subset = options.subset || 'all';
    var handle = options.handle || '';
    var query = String(options.query || '').trim();

    return sorted.filter(function (entry) {
      if (!entry) return false;

      if (subset === 'archival' && entry.status === 'continuation') return false;
      if (subset === 'ao3' && entry.ao3Chapter == null) return false;
      if (subset === 'recovered' && entry.status !== 'recovered') return false;
      if (subset === 'continuation' && entry.status !== 'continuation') return false;
      if (subset === 'bonus' && entry.status !== 'bonus') return false;
      if (subset === 'media' && !entryHasMedia(entry)) return false;

      if (handle && !entryHasHandle(entry, handle, handlesIndex)) return false;

      if (query && findEntryMatches(entry, query).length === 0) return false;

      return true;
    });
  }

  function searchArchive(entries, query, handlesIndex, opts) {
    var q = String(query || '').trim();
    if (!q) return [];
    var filtered = filterEntries(entries, Object.assign({}, opts, { query: '' }), handlesIndex);
    var results = [];
    for (var i = 0; i < filtered.length; i++) {
      var entry = filtered[i];
      var hits = findEntryMatches(entry, q);
      if (hits.length > 0) {
        results.push({
          entryId: entry.id,
          entryTitle: entry.title,
          status: entry.status,
          attribution: entry.attribution,
          ao3Chapter: entry.ao3Chapter,
          order: entry.order,
          matchCount: hits.length,
          matches: hits
        });
      }
    }
    return results;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function highlightText(text, query) {
    var raw = String(text || '');
    var q = String(query || '').trim();
    if (!q) return escapeHtml(raw);

    var lowerRaw = raw.toLowerCase();
    var lowerQ = q.toLowerCase();
    var out = '';
    var cursor = 0;
    var idx = lowerRaw.indexOf(lowerQ, cursor);
    while (idx !== -1) {
      out += escapeHtml(raw.slice(cursor, idx));
      out += '<mark class="search-hit">' + escapeHtml(raw.slice(idx, idx + q.length)) + '</mark>';
      cursor = idx + q.length;
      idx = lowerRaw.indexOf(lowerQ, cursor);
    }
    out += escapeHtml(raw.slice(cursor));
    return out;
  }

  return {
    normalizeHandle: normalizeHandle,
    entryHasMedia: entryHasMedia,
    entryHasHandle: entryHasHandle,
    sortEntries: sortEntries,
    filterEntries: filterEntries,
    findEntryMatches: findEntryMatches,
    searchArchive: searchArchive,
    escapeHtml: escapeHtml,
    highlightText: highlightText
  };
});
