(function (root, factory) {
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = factory();
  } else {
    root.ArchiveRenderer = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : window, function () {
  'use strict';

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatUtcDate(ts) {
    if (!ts || typeof ts !== 'number') return 'Date unknown';
    try {
      var d = new Date(ts * 1000);
      return d.toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
    } catch (_e) {
      return 'Date unknown';
    }
  }

  function fourchanPostUrl(firstSeen) {
    if (!firstSeen || !firstSeen.thread || !firstSeen.post) return null;
    var base = firstSeen.archive || 'https://desuarchive.org';
    var board = firstSeen.board || 'a';
    return base.replace(/\/+$/, '') + '/' + board + '/thread/' + firstSeen.thread + '/#' + firstSeen.post;
  }

  function statusBadgesHtml(entry, clickableProvenance) {
    var badges = [];
    var postUrl = fourchanPostUrl(entry.firstSeen);

    if (entry.ao3Chapter != null) {
      var chLbl = 'CH ' + String(entry.ao3Chapter).padStart(2, '0');
      badges.push('<span class="badge badge-ao3">' + esc(chLbl) + '</span>');
    }

    if (entry.status === 'recovered') {
      if (clickableProvenance && postUrl) {
        badges.push(
          '<a class="badge badge-recovered" href="' + esc(postUrl) + '" target="_blank" rel="noopener noreferrer" title="Open originating 4chan archive post">RECOVERED &#8599;</a>'
        );
      } else {
        badges.push('<span class="badge badge-recovered">RECOVERED</span>');
      }
    }

    if (entry.status === 'continuation') {
      badges.push('<span class="badge badge-continuation">FAN CONTINUATION</span>');
    }

    if (entry.status === 'bonus') {
      badges.push('<span class="badge badge-bonus">BONUS</span>');
    }

    if (Array.isArray(entry.messages) && entry.messages.some(function (m) { return m && m.image && m.image.src; })) {
      badges.push('<span class="badge badge-media">IMG</span>');
    }

    return badges.join('');
  }

  function renderSidebarEntries(entries, selectedId, readSet) {
    if (!entries.length) {
      return '<div class="empty-state">No chapters available.</div>';
    }
    var out = [];
    for (var i = 0; i < entries.length; i++) {
      var e = entries[i];
      var isSelected = e.id === selectedId;
      var isRead = readSet && readSet.has(e.id);
      var cls = 'entry-item' + (isSelected ? ' is-selected' : '') + (isRead ? ' is-read' : '');
      out.push(
        '<button type="button" class="' + cls + '" data-entry-id="' + esc(e.id) + '" aria-current="' + (isSelected ? 'true' : 'false') + '">' +
          '<div class="entry-item-top">' +
            '<span class="badge-row">' + statusBadgesHtml(e, false) + '</span>' +
            '<span class="entry-read-dot" title="' + (isRead ? 'Read' : 'Unread') + '"></span>' +
          '</div>' +
          '<div class="entry-item-title">' + esc(e.title) + '</div>' +
        '</button>'
      );
    }
    return out.join('');
  }

  function renderFormattedText(text, boldToken) {
    var raw = String(text || '');
    if (boldToken) {
      var idx = raw.indexOf(boldToken);
      if (idx !== -1) {
        return (
          esc(raw.slice(0, idx)) +
          '<strong class="msg-bold-token">' + esc(raw.slice(idx, idx + boldToken.length)) + '</strong>' +
          esc(raw.slice(idx + boldToken.length))
        );
      }
    }
    return esc(raw);
  }

  function renderMessage(msg, idx, entryId, jumpKey) {
    var isJumpTarget = jumpKey === (entryId + ':m' + idx);
    var msgId = 'msg-' + entryId + '-' + idx;

    if (msg.type === 'server') {
      var srvCls = 'msg-line msg-server' + (msg.strikethrough ? ' is-strikethrough' : '') + (isJumpTarget ? ' is-jump-target' : '');
      return (
        '<div id="' + esc(msgId) + '" class="' + srvCls + '">' +
          renderFormattedText(msg.text || '', msg.boldToken) +
        '</div>'
      );
    }

    if (msg.type === 'raw') {
      return (
        '<div id="' + esc(msgId) + '" class="msg-line msg-raw' + (isJumpTarget ? ' is-jump-target' : '') + '">' +
          esc(msg.text || '') +
        '</div>'
      );
    }

    var isGreentext = Boolean(msg.greentext) || (typeof msg.text === 'string' && msg.text.trim().charAt(0) === '>');
    var cls = 'msg-line msg-chat' + (isGreentext ? ' msg-greentext' : '') + (isJumpTarget ? ' is-jump-target' : '');

    var handleHtml = '<span class="msg-handle">&lt;' + esc(msg.handle || '') + '&gt;:</span>';

    var bodyParts = [];
    if (msg.text) {
      bodyParts.push('<span>' + renderFormattedText(msg.text, msg.boldToken) + '</span>');
    }
    if (msg.image && msg.image.src) {
      var cap = msg.image.alt || 'Inline attachment';
      bodyParts.push(
        '<div class="inline-media-wrap">' +
          '<button type="button" class="inline-media-btn" data-lightbox-src="' + esc(msg.image.src) + '" data-lightbox-caption="' + esc(cap) + '">' +
            '<img class="inline-media-img" src="' + esc(msg.image.src) + '" alt="' + esc(cap) + '" loading="lazy" />' +
          '</button>' +
          '<div class="inline-media-caption">' + esc(cap) + '</div>' +
        '</div>'
      );
    }

    return (
      '<div id="' + esc(msgId) + '" class="' + cls + '">' +
        handleHtml +
        '<div class="msg-body">' + bodyParts.join('') + '</div>' +
      '</div>'
    );
  }

  function renderTerminalCard(entry, jumpKey) {
    var netHeader = entry.networkHeader || '77Net/Chat';
    var channel = entry.channel || '/ntr/-netrunners';
    var lines = [];
    var msgs = Array.isArray(entry.messages) ? entry.messages : [];
    for (var i = 0; i < msgs.length; i++) {
      lines.push(renderMessage(msgs[i], i, entry.id, jumpKey));
    }

    var is2020 = /^20Net/i.test(netHeader);
    return (
      '<div class="terminal-outer' + (is2020 ? ' is-2020' : '') + '">' +
        '<div class="terminal-inner">' +
          '<div class="terminal-header">' +
            '<div class="terminal-net-title">' + esc(netHeader) + '</div>' +
            '<hr class="terminal-divider" />' +
            (channel ? '<div class="terminal-channel">' + esc(channel) + '</div>' : '') +
          '</div>' +
          '<div class="chat-log">' + lines.join('') + '</div>' +
        '</div>' +
      '</div>'
    );
  }

  function renderProvenanceLinks(entry) {
    var items = [];
    if (entry.status === 'continuation') {
      items.push('<span>Fan Continuation · Post-2022 HTML-native Episodes 8–10 finale</span>');
    } else if (entry.firstSeen && entry.firstSeen.ts) {
      var postUrl = fourchanPostUrl(entry.firstSeen);
      var lbl = '/' + (entry.firstSeen.board || 'a') + '/ #' + entry.firstSeen.post + ' (' + formatUtcDate(entry.firstSeen.ts) + ')';
      if (postUrl) {
        items.push('<a href="' + esc(postUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(lbl) + '</a>');
      } else {
        items.push('<span>' + esc(lbl) + '</span>');
      }
    } else if (entry.notFoundOn4chan) {
      items.push('<span>4chan: not indexed / AO3 direct</span>');
    }

    if (entry.provenance && Array.isArray(entry.provenance.sources)) {
      for (var i = 0; i < entry.provenance.sources.length; i++) {
        var s = entry.provenance.sources[i];
        if (!s || !s.url || s.kind === '4chan-primary') continue;
        items.push('<a href="' + esc(s.url) + '" target="_blank" rel="noopener noreferrer">' + esc(s.label || s.kind || 'Source') + '</a>');
      }
    }
    return items.join(' · ');
  }

  function renderEntryBlock(entry, jumpKey) {
    var beforeNote = entry.authorNotes && entry.authorNotes.before
      ? '<div class="author-note"><div class="author-note-label">Chapter Note</div><div>' + esc(entry.authorNotes.before) + '</div></div>'
      : '';
    var afterNote = entry.authorNotes && entry.authorNotes.after
      ? '<div class="author-note"><div class="author-note-label">End Note</div><div>' + esc(entry.authorNotes.after) + '</div></div>'
      : '';
    var placementHtml = entry.provenance && entry.provenance.placementNote
      ? '<div class="author-note"><div class="author-note-label">Provenance Note</div><div>' + esc(entry.provenance.placementNote) + '</div></div>'
      : '';

    return (
      '<article class="entry-view" data-rendered-entry="' + esc(entry.id) + '">' +
        '<div class="entry-meta-bar">' +
          '<div>' +
            '<h2 class="entry-heading">' + esc(entry.title) + '</h2>' +
            '<div class="entry-provenance">' + renderProvenanceLinks(entry) + '</div>' +
          '</div>' +
          '<div class="badge-row">' + statusBadgesHtml(entry, true) + '</div>' +
        '</div>' +
        beforeNote +
        placementHtml +
        renderTerminalCard(entry, jumpKey) +
        afterNote +
      '</article>'
    );
  }

  return {
    formatUtcDate: formatUtcDate,
    fourchanPostUrl: fourchanPostUrl,
    renderSidebarEntries: renderSidebarEntries,
    renderTerminalCard: renderTerminalCard,
    renderEntryBlock: renderEntryBlock
  };
});
