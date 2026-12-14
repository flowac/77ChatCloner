#!/usr/bin/env python3
"""
Generates a 100% standalone, single-file 77ChatArchives.complete.html from data/archive.js.
Retains classic AO3 archival structure (#preface, .meta, #chapters, #afterword),
recreates all 35 chapters as authentic, selectable HTML/CSS 77Net/Chat (and 20Net/Chat)
terminal cards with crossing-corner double-rail borders, and embeds all 19 actual inline
media attachments as base64 data:image/png;base64,... URIs (zero external or relative runtime loads).
"""

import base64
import html
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_HTML = ROOT / "77ChatArchives.complete.html"
_DATA_URI_CACHE = {}

THEME_TOGGLE_SCRIPT = """(function () {
  'use strict';
  var KEY = '77net_complete_theme_v1';
  var btn = document.getElementById('btn-theme');
  var theme = 'classic';
  try {
    if (window.localStorage && window.localStorage.getItem(KEY) === 'light') {
      theme = 'light';
    }
  } catch (_e) {}

  function apply() {
    var isLight = theme === 'light';
    document.body.setAttribute('data-theme', isLight ? 'light' : 'classic');
    if (btn) {
      btn.textContent = isLight ? 'Dark' : 'Light';
      btn.setAttribute('aria-pressed', isLight ? 'true' : 'false');
    }
  }

  if (btn) {
    btn.addEventListener('click', function () {
      theme = theme === 'light' ? 'classic' : 'light';
      try {
        if (window.localStorage) window.localStorage.setItem(KEY, theme);
      } catch (_e) {}
      apply();
    });
  }

  apply();
})();"""


def to_data_uri(rel_src: str) -> str:
    if rel_src in _DATA_URI_CACHE:
        return _DATA_URI_CACHE[rel_src]
    p = ROOT / rel_src
    raw = p.read_bytes()
    ext = p.suffix.lower()
    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
    uri = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    _DATA_URI_CACHE[rel_src] = uri
    return uri


def load_archive():
    raw = subprocess.check_output(
        ["node", "-e", "const a = require('./data/archive.js'); process.stdout.write(JSON.stringify(a));"],
        cwd=str(ROOT),
    )
    return json.loads(raw.decode("utf-8"))


def esc(s):
    return html.escape(str(s or ""), quote=True)


def fourchan_url(first_seen):
    if not first_seen or not first_seen.get("thread") or not first_seen.get("post"):
        return None
    base = (first_seen.get("archive") or "https://desuarchive.org").rstrip("/")
    board = first_seen.get("board") or "a"
    return f"{base}/{board}/thread/{first_seen['thread']}/#{first_seen['post']}"


def format_text_with_bold(text, bold_token=None):
    raw = str(text or "")
    if bold_token and bold_token in raw:
        idx = raw.index(bold_token)
        before = raw[:idx]
        tok = raw[idx:idx + len(bold_token)]
        after = raw[idx + len(bold_token):]
        return f'{esc(before)}<strong class="msg-bold-token">{esc(tok)}</strong>{esc(after)}'
    return esc(raw)


def render_message_html(msg):
    mtype = msg.get("type", "chat")
    text = msg.get("text") or ""

    if mtype == "server":
        cls = "msg-line msg-server"
        if msg.get("strikethrough"):
            cls += " is-strikethrough"
        inner = format_text_with_bold(text, msg.get("boldToken"))
        return f'        <div class="{cls}">{inner}</div>'

    if mtype == "raw":
        return f'        <div class="msg-line msg-raw">{esc(text)}</div>'

    # Chat message
    handle = msg.get("handle") or ""
    is_green = bool(msg.get("greentext")) or text.lstrip().startswith(">")
    cls = "msg-line msg-chat" + (" msg-greentext" if is_green else "")

    body_parts = []
    if text:
        body_parts.append(f"<span>{format_text_with_bold(text, msg.get('boldToken'))}</span>")

    img = msg.get("image")
    if img and img.get("src"):
        src = to_data_uri(img["src"])
        alt = img.get("alt") or "Inline attachment"
        w_attr = f' width="{int(img["width"])}"' if img.get("width") else ""
        h_attr = f' height="{int(img["height"])}"' if img.get("height") else ""
        body_parts.append(
            '<div class="inline-media">'
            f'<img src="{esc(src)}" alt="{esc(alt)}"{w_attr}{h_attr} loading="lazy" />'
            '</div>'
        )

    body_html = "".join(body_parts)
    return (
        f'        <div class="{cls}">'
        f'<span class="msg-handle">&lt;{esc(handle)}&gt;:</span>'
        f'<div class="msg-body">{body_html}</div>'
        f"</div>"
    )


def render_terminal_card(entry):
    net_header = entry.get("networkHeader") or "77Net/Chat"
    channel = entry.get("channel") or "/ntr/-netrunners"
    is_2020 = bool(re.match(r"^20Net", net_header, re.IGNORECASE))
    outer_cls = "terminal-outer is-2020" if is_2020 else "terminal-outer"

    msg_lines = [render_message_html(m) for m in entry.get("messages", [])]
    msgs_joined = "\n".join(msg_lines)
    channel_html = f'\n        <div class="terminal-channel">{esc(channel)}</div>' if channel else ""

    return f"""  <div class="{outer_cls}">
    <div class="terminal-inner">
      <div class="terminal-header">
        <div class="terminal-net-title">{esc(net_header)}</div>
        <hr class="terminal-divider" />{channel_html}
      </div>
      <div class="chat-log">
{msgs_joined}
      </div>
    </div>
  </div>"""


def count_words(entries):
    total = 0
    for e in entries:
        for m in e.get("messages", []):
            txt = m.get("text") or ""
            total += len(txt.split())
    return total


def generate_html(archive):
    meta = archive.get("meta", {})
    counts = meta.get("counts", {})
    entries = sorted(archive.get("entries", []), key=lambda e: e.get("order", 0))
    total = len(entries)
    ao3_count = counts.get("ao3", 29)
    rec_count = counts.get("recovered", 1)
    cont_count = counts.get("continuation", 0)
    archival_count = counts.get("archival", ao3_count + rec_count)
    inline_count = counts.get("inlineMedia", 19)
    word_count = count_words(entries)

    toc_items = []
    chapter_blocks = []

    for idx, entry in enumerate(entries, 1):
        eid = entry["id"]
        status = entry.get("status", "ao3")
        title = entry.get("title", f"Chapter {idx}")
        if status == "recovered" and not title.lower().startswith("recovered"):
            heading_text = f"Recovered: {title}"
        else:
            heading_text = title

        badge = (
            " [RECOVERED]" if status == "recovered"
            else (" [BONUS]" if status == "bonus"
            else (" [FAN CONTINUATION]" if status == "continuation" else ""))
        )
        toc_items.append(f'      <li><a href="#chapter-{esc(eid)}">{esc(heading_text)}{esc(badge)}</a></li>')

        notes_before = (entry.get("authorNotes") or {}).get("before")
        notes_after = (entry.get("authorNotes") or {}).get("after")

        prov_parts = []
        if status == "recovered":
            prov_parts.append("<strong>[RECOVERED PAGE — Not in original AO3 export]</strong>")
            f_url = fourchan_url(entry.get("firstSeen"))
            if f_url:
                fs = entry["firstSeen"]
                prov_parts.append(
                    f'Origin: <a href="{esc(f_url)}">/{esc(fs.get("board", "a"))}/ thread #{esc(fs.get("thread"))} post #{esc(fs.get("post"))}</a>'
                )
            placement = (entry.get("provenance") or {}).get("placementNote")
            if placement:
                prov_parts.append(esc(placement))
            for src in (entry.get("provenance") or {}).get("sources", []):
                if src.get("kind") != "4chan-primary" and src.get("url"):
                    prov_parts.append(f'Reference: <a href="{esc(src["url"])}">{esc(src.get("label") or src["url"])}</a>')
        elif status == "continuation":
            prov_parts.append("<strong>[FAN CONTINUATION — Episodes 8–10 Post-Archive Finale]</strong>")
            placement = (entry.get("provenance") or {}).get("placementNote")
            if placement:
                prov_parts.append(esc(placement))

        meta_notes_html = ""
        if notes_before or prov_parts:
            meta_notes_html += "\n    <p>Chapter Notes</p>"
            if notes_before:
                meta_notes_html += f'\n      <blockquote class="userstuff"><p>{esc(notes_before)}</p></blockquote>'
            if prov_parts:
                meta_notes_html += f'\n      <blockquote class="userstuff"><p>{"<br />".join(prov_parts)}</p></blockquote>'
        if notes_after:
            meta_notes_html += f'\n      <div class="endnote-link">See the end of the chapter for <a href="#endnotes-{esc(eid)}">notes</a></div>'

        endnote_html = ""
        if notes_after:
            endnote_html = f"""
  <div class="meta" id="endnotes-{esc(eid)}">
    <p>Chapter End Notes</p>
    <blockquote class="userstuff"><p>{esc(notes_after)}</p></blockquote>
  </div>"""

        terminal_html = render_terminal_card(entry)
        status_cls = (
            " recovered-chapter" if status == "recovered"
            else (" continuation-chapter" if status == "continuation" else "")
        )
        block = f"""
<div class="meta group{status_cls}" id="chapter-{esc(eid)}">
  <h2 class="heading">
      {esc(heading_text)}
  </h2>{meta_notes_html}
</div>

<!--chapter content-->
<div class="userstuff chapter-terminal-wrap">
{terminal_html}
</div>
<!--/chapter content-->{endnote_html}
"""
        chapter_blocks.append(block)

    toc_joined = "\n".join(toc_items)
    chapters_joined = "\n".join(chapter_blocks)

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>77ChatArchives (Complete HTML Text Edition) - 77ChatArchivist - Cyberpunk: Edgerunners (Anime)</title>
  <style type="text/css">
    *, *::before, *::after {{ box-sizing: border-box; }}
    body {{
      margin: 0 auto;
      max-width: 960px;
      padding: 1.5em 1em 3em;
      background: #0a0505;
      color: #d8c2c2;
      font-family: "Nimbus Roman No9 L", "Times New Roman", Georgia, serif;
      line-height: 1.5;
    }}
    a {{ color: #e04646; }}
    a:hover {{ color: #ff7878; }}
    p.message {{ text-align: center; }}
    .meta h1 {{ font-size: 1.6em; text-align: center; color: #f0dada; }}
    .meta h2 {{ font-size: 1.25em; text-align: center; margin-top: 2.2em; color: #e8c6c6; page-break-before: always; }}
    .meta.recovered-chapter h2 {{ color: #ff5959; }}
    .meta.continuation-chapter h2 {{ color: #5cd6ff; }}
    .meta .byline {{ text-align: center; margin-bottom: 1em; }}
    .meta dl.tags {{ border: 1px solid #4e1515; background: #120707; padding: 1em; }}
    .meta dt {{ font-weight: 700; color: #e0a8a8; }}
    .meta dd {{ margin: -1.4em 0 0.45em 10.5em; }}
    .meta .endnote-link {{ font-size: .85em; text-align: center; margin-top: 0.4em; }}
    #afterword {{ margin-top: 3em; border-top: 1px solid #4e1515; padding-top: 1.2em; }}
    #chapters {{ padding: 0.5em 0; }}
    .userstuff {{ padding: 0.4em 0; }}
    blockquote.userstuff {{
      border-left: 3px solid #910000;
      background: #140606;
      padding: 0.6em 1em;
      margin: 0.6em auto;
      max-width: 860px;
    }}
    .toc-heading {{ display: none; }}
    .toc-box {{
      border: 1px solid #4e1515;
      background: #120707;
      padding: 0.9em 1.2em;
      margin: 1.2em 0 1.8em;
    }}
    .toc-box summary {{
      cursor: pointer;
      font-weight: 700;
      color: #e8b0b0;
    }}
    .toc-list {{
      columns: 2;
      column-gap: 2em;
      margin: 0.8em 0 0;
      padding-left: 1.4em;
      font-size: 0.92em;
    }}
    .toc-list li {{ margin-bottom: 0.25em; }}

    /* Authentic 77Net/Chat & 20Net/Chat HTML Text Terminal Card */
    .chapter-terminal-wrap {{
      margin: 0.8em auto 1.6em;
      max-width: 860px;
    }}
    .terminal-outer {{
      --rail-outer: #4e0101;
      --rail-mid: #910000;
      --rail-inner: #bd0000;
      --text-primary: #bd0000;
      --text-bright: #e01a1a;
      --text-handle: #d41515;
      --text-server: #a81010;
      --text-greentext: #c93b2b;
      position: relative;
      background: #010101;
      color: var(--text-primary);
      font-family: "Courier New", "SF Mono", "Menlo", "Monaco", "Consolas", "Liberation Mono", monospace;
      font-size: 15px;
      line-height: 1.52;
      padding: 14px 16px;
      box-shadow: 0 0 28px rgba(78, 1, 1, 0.38), inset 0 0 20px rgba(78, 1, 1, 0.22);
      overflow: visible;
    }}
    .terminal-outer::before,
    .terminal-outer::after {{
      content: "";
      position: absolute;
      pointer-events: none;
    }}
    .terminal-outer::before {{
      inset: 10px 0;
      border-top: 2px solid var(--rail-mid);
      border-bottom: 2px solid var(--rail-mid);
      box-shadow: 0 -2px 0 var(--rail-outer), 0 2px 0 var(--rail-outer);
    }}
    .terminal-outer::after {{
      inset: 0 12px;
      border-left: 2px solid var(--rail-mid);
      border-right: 2px solid var(--rail-mid);
      box-shadow: -2px 0 0 var(--rail-outer), 2px 0 0 var(--rail-outer);
    }}
    .terminal-outer.is-2020 {{
      --rail-outer: #0d4a14;
      --rail-mid: #1a8a27;
      --rail-inner: #27bd39;
      --text-primary: #27bd39;
      --text-bright: #4ef061;
      --text-handle: #3dd950;
      --text-server: #1fa32f;
      --text-greentext: #52f268;
      box-shadow: 0 0 28px rgba(13, 74, 20, 0.38), inset 0 0 20px rgba(13, 74, 20, 0.22);
    }}
    .terminal-inner {{
      position: relative;
      z-index: 1;
      background: #010101;
      border: 1px solid var(--rail-outer);
      padding: 16px 20px 22px;
      overflow: visible;
    }}
    .terminal-header {{
      margin-bottom: 14px;
    }}
    .terminal-net-title {{
      font-size: 24px;
      font-weight: 700;
      letter-spacing: 0.04em;
      color: var(--text-bright);
      line-height: 1.2;
    }}
    .terminal-divider {{
      border: none;
      border-top: 2px dashed var(--rail-inner);
      margin: 7px 0 8px;
      opacity: 0.9;
    }}
    .terminal-channel {{
      font-size: 16px;
      font-weight: 700;
      color: var(--text-primary);
      letter-spacing: 0.02em;
    }}
    .chat-log {{
      display: flex;
      flex-direction: column;
      gap: 7px;
      overflow: visible;
    }}
    .msg-line {{
      padding: 1px 2px;
      word-break: break-word;
      overflow: visible;
      line-height: 1.52;
    }}
    .msg-chat {{
      display: grid;
      grid-template-columns: auto 1fr;
      column-gap: 0.6em;
      align-items: baseline;
    }}
    .msg-handle {{
      color: var(--text-handle);
      font-weight: 700;
      white-space: nowrap;
    }}
    .msg-body {{
      white-space: pre-wrap;
      min-width: 0;
    }}
    .msg-greentext .msg-body {{
      color: var(--text-greentext);
    }}
    .msg-server {{
      font-style: italic;
      color: var(--text-server);
      overflow: visible;
    }}
    .msg-server.is-strikethrough {{
      text-decoration: line-through;
      text-decoration-thickness: 1.5px;
    }}
    .msg-bold-token {{
      font-weight: 700;
      color: var(--text-bright);
      font-style: normal;
    }}
    .msg-raw {{
      white-space: pre-wrap;
      color: var(--text-primary);
    }}
    .inline-media {{
      margin-top: 6px;
    }}
    .inline-media img {{
      display: block;
      max-width: min(380px, 100%);
      height: auto;
      border: 1px solid var(--rail-inner);
      padding: 2px;
      background: #010101;
    }}

    @media (max-width: 680px) {{
      .meta dd {{ margin: 0.1em 0 0.6em 0; }}
      .toc-list {{ columns: 1; }}
      .terminal-inner {{ padding: 12px 12px 16px; }}
      .msg-chat {{ grid-template-columns: 1fr; row-gap: 1px; }}
    }}

    /* Prominent Top-Right Light/Dark Toggle Bar */
    .top-utility-bar {{
      position: sticky;
      top: 10px;
      z-index: 20;
      display: flex;
      justify-content: flex-end;
      margin-bottom: 6px;
      pointer-events: none;
    }}
    .theme-toggle-btn {{
      pointer-events: auto;
      padding: 6px 14px;
      font-family: "Courier New", "SF Mono", "Menlo", "Monaco", "Consolas", "Liberation Mono", monospace;
      font-size: 13px;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      border-radius: 3px;
      background: #ffffff;
      color: #111111;
      border: 1px solid #ffffff;
      cursor: pointer;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.45);
    }}
    .theme-toggle-btn:hover {{
      background: #e6e6e6;
      color: #000000;
    }}
    .theme-toggle-btn:focus-visible {{
      outline: 2px solid #ff2e2e;
      outline-offset: 2px;
    }}

    /* White Background / Black Text Light Theme */
    body[data-theme="light"] {{
      background: #ffffff;
      color: #111111;
    }}
    body[data-theme="light"] a {{ color: #991b1b; }}
    body[data-theme="light"] a:hover {{ color: #000000; }}
    body[data-theme="light"] .theme-toggle-btn {{
      background: #111111;
      color: #ffffff;
      border-color: #111111;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.16);
    }}
    body[data-theme="light"] .theme-toggle-btn:hover {{
      background: #2b2b2b;
      color: #ffffff;
    }}
    body[data-theme="light"] .theme-toggle-btn:focus-visible {{
      outline-color: #111111;
    }}
    body[data-theme="light"] .meta h1 {{ color: #000000; }}
    body[data-theme="light"] .meta h2 {{ color: #111111; }}
    body[data-theme="light"] .meta.recovered-chapter h2 {{ color: #a11212; }}
    body[data-theme="light"] .meta.continuation-chapter h2 {{ color: #0b5d7a; }}
    body[data-theme="light"] .meta dl.tags,
    body[data-theme="light"] .toc-box {{
      background: #f7f7f7;
      border-color: #c8c8c8;
    }}
    body[data-theme="light"] .meta dt,
    body[data-theme="light"] .toc-box summary {{
      color: #111111;
    }}
    body[data-theme="light"] #afterword {{
      border-top-color: #c8c8c8;
    }}
    body[data-theme="light"] blockquote.userstuff {{
      background: #f7f7f7;
      border-left-color: #444444;
    }}
    body[data-theme="light"] .terminal-outer {{
      --rail-outer: #c8c8c8;
      --rail-mid: #444444;
      --rail-inner: #111111;
      --text-primary: #111111;
      --text-bright: #000000;
      --text-handle: #000000;
      --text-server: #444444;
      --text-greentext: #1d6b26;
      background: #ffffff;
      box-shadow: 0 2px 16px rgba(0, 0, 0, 0.08);
    }}
    body[data-theme="light"] .terminal-inner,
    body[data-theme="light"] .inline-media img {{
      background: #ffffff;
    }}
    body[data-theme="light"] .terminal-outer.is-2020 {{
      --rail-outer: #b7d8c0;
      --rail-mid: #1b5e20;
      --rail-inner: #14532d;
      --text-primary: #14532d;
      --text-bright: #052e16;
      --text-handle: #052e16;
      --text-server: #1b5e20;
      --text-greentext: #1b5e20;
      box-shadow: 0 2px 16px rgba(20, 83, 45, 0.12);
    }}
  </style>
</head>
<body>

<div class="top-utility-bar">
  <button type="button" id="btn-theme" class="theme-toggle-btn" aria-pressed="false" title="Toggle white background / black text">Light</button>
</div>

<div id="preface">
  <h2 class="toc-heading">Preface</h2>

  <p class="message">
    <b>77ChatArchives (Complete HTML Text Edition)</b><br />
    Posted originally on the <a href="https://archiveofourown.org/">Archive of Our Own</a> at <a href="https://archiveofourown.org/works/42673071">https://archiveofourown.org/works/42673071</a>.<br />
    All {total} chapters ({archival_count} Archival [{ao3_count} AO3 + {rec_count} Recovered] + {cont_count} Fan Continuation) are recreated as selectable HTML text. All {inline_count} inline pictures are base64-embedded so this single HTML file works 100% offline with zero external or relative asset dependencies. Interactive reader: <a href="index.html">index.html</a>.
  </p>

  <div class="meta">
    <dl class="tags">
      <dt>Rating:</dt>
      <dd><a href="https://archiveofourown.org/tags/Explicit">Explicit</a></dd>
      <dt>Archive Warning:</dt>
      <dd><a href="https://archiveofourown.org/tags/Choose%20Not%20To%20Use%20Archive%20Warnings">Creator Chose Not To Use Archive Warnings</a></dd>
      <dt>Categories:</dt>
      <dd><a href="https://archiveofourown.org/tags/F*s*M">F/M</a>, <a href="https://archiveofourown.org/tags/Other">Other</a></dd>
      <dt>Fandom:</dt>
      <dd><a href="https://archiveofourown.org/tags/Cyberpunk:%20Edgerunners%20(Anime)">Cyberpunk: Edgerunners (Anime)</a></dd>
      <dt>Relationship:</dt>
      <dd><a href="https://archiveofourown.org/tags/Lucy*s*David%20Martinez%20(Cyberpunk:%20Edgerunners)">Lucy/David Martinez (Cyberpunk: Edgerunners)</a></dd>
      <dt>Characters:</dt>
      <dd><a href="https://archiveofourown.org/tags/Lucy%20(Cyberpunk:%20Edgerunners)">Lucy (Cyberpunk: Edgerunners)</a>, <a href="https://archiveofourown.org/tags/David%20Martinez%20(Cyberpunk:%20Edgerunners)">David Martinez (Cyberpunk: Edgerunners)</a>, <a href="https://archiveofourown.org/tags/8ug8ear%20(Cyberpunk%202077)">8ug8ear (Cyberpunk 2077)</a>, <a href="https://archiveofourown.org/tags/Vortex%20(Cyberpunk%202077)">Vortex (Cyberpunk 2077)</a>, <a href="https://archiveofourown.org/tags/R3n0%20(Cyberpunk%202077)">R3n0 (Cyberpunk 2077)</a>, <a href="https://archiveofourown.org/tags/T-Bug%20(Cyberpunk%202077)">T-Bug (Cyberpunk 2077)</a>, <a href="https://archiveofourown.org/tags/Kiwi%20(Cyberpunk:%20Edgerunners)">Kiwi (Cyberpunk: Edgerunners)</a></dd>
      <dt>Additional Tags:</dt>
      <dd><a href="https://archiveofourown.org/tags/Cyberbullying">Cyberbullying</a>, <a href="https://archiveofourown.org/tags/Lucy%20has%20an%20awful%20time">Lucy has an awful time</a>, <a href="https://archiveofourown.org/tags/NTR%20but%20not%20that%20kind">NTR but not that kind</a>, <a href="https://archiveofourown.org/tags/This%20started%20as%20a%20greentext%20and%20got%20out%20of%20hand">This started as a greentext and got out of hand</a></dd>
      <dt>Language:</dt>
      <dd>English</dd>
      <dt>Stats:</dt>
      <dd>
        Published: 2022-10-27 &middot;
        Updated: 2022-12-06 &middot;
        Words: {word_count:,} &middot;
        Chapters: {total}/{total} ({archival_count} Archival [{ao3_count} AO3 + {rec_count} Recovered] + {cont_count} Fan Continuation)
      </dd>
    </dl>
    <h1>77ChatArchives</h1>
    <div class="byline">by <a rel="author" href="https://archiveofourown.org/users/77ChatArchivist/pseuds/77ChatArchivist">77ChatArchivist</a></div>
    <p>Summary</p>
    <blockquote class="userstuff"><p>A archive of Lucy's increasing insanity as she attempts to convince her 'friends' from the Netrunner message board that she's in a relationship, and not a stalker.</p></blockquote>

    <details class="toc-box" open="open">
      <summary>Chapter Index ({total} chapters)</summary>
      <ol class="toc-list">
{toc_joined}
      </ol>
    </details>
  </div>
</div>

<div id="chapters" class="userstuff">
{chapters_joined}
</div>

<div id="afterword">
  <h2 class="toc-heading">Afterword</h2>
  <p class="message">Please <a href="https://archiveofourown.org/works/42673071/comments/new">drop by the Archive and comment</a> to let the creator know if you enjoyed their work!</p>
</div>

<script>
{THEME_TOGGLE_SCRIPT}
</script>

</body>
</html>
"""
    return doc


def main():
    archive = load_archive()
    OUT_HTML.write_text(generate_html(archive), encoding="utf-8")
    print(f"Generated {OUT_HTML} ({len(archive.get('entries', []))} HTML-text chapters, {archive.get('meta', {}).get('counts', {}).get('inlineMedia', 0)} inline images)")


if __name__ == "__main__":
    main()
