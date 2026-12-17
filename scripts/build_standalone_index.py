#!/usr/bin/env python3
"""
Builds a 100% standalone, single-file index.html from the clean editable sources:
  - styles/terminal.css (inlined into <style>)
  - data/archive.js (messages[].image.src rewritten to data:image/png;base64,...; unused originalImage stripped)
  - src/state.js, src/renderer.js, src/app.js (inlined into <script> blocks)

Zero external or relative runtime dependencies: index.html can be copied anywhere and opened offline.
"""

import base64
import copy
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_HTML = ROOT / "index.html"
_DATA_URI_CACHE = {}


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


def load_archive() -> dict:
    raw = subprocess.check_output(
        ["node", "-e", "const a = require('./data/archive.js'); process.stdout.write(JSON.stringify(a));"],
        cwd=str(ROOT),
    )
    return json.loads(raw.decode("utf-8"))


def escape_inline_style(css: str) -> str:
    return re.sub(r"</style", r"<\/style", css, flags=re.IGNORECASE)


def escape_inline_script(js: str) -> str:
    return re.sub(r"</script", r"<\/script", js, flags=re.IGNORECASE)


def build_standalone_archive(archive: dict) -> dict:
    data = copy.deepcopy(archive)
    for entry in data.get("entries", []):
        # Unused by standalone two-pane HTML-text reader; strip so zero assets/ paths remain in index.html
        entry.pop("originalImage", None)
        for msg in entry.get("messages", []):
            img = msg.get("image")
            if img and img.get("src") and not str(img["src"]).startswith("data:"):
                img["src"] = to_data_uri(img["src"])
    return data


def main():
    css = escape_inline_style((ROOT / "styles" / "terminal.css").read_text(encoding="utf-8"))
    state_js = escape_inline_script((ROOT / "src" / "state.js").read_text(encoding="utf-8"))
    renderer_js = escape_inline_script((ROOT / "src" / "renderer.js").read_text(encoding="utf-8"))
    app_js = escape_inline_script((ROOT / "src" / "app.js").read_text(encoding="utf-8"))

    archive = build_standalone_archive(load_archive())
    archive_json = json.dumps(archive, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>77Net/Chat — /ntr/-netrunners Complete Archive</title>
  <style type="text/css">
{css}
  </style>
</head>
<body>
  <div id="drawer-backdrop" class="drawer-backdrop"></div>

  <div class="app-shell">
    <aside id="sidebar" class="sidebar" aria-label="Chapters">
      <div class="sidebar-header">
        <span>Chapters</span>
        <span id="entry-count">0</span>
      </div>
      <nav id="entry-list" class="entry-list" aria-label="Chat log chapters"></nav>
    </aside>

    <div class="main-column">
      <header class="topbar" role="banner">
        <button type="button" id="btn-sidebar" class="btn btn-icon" aria-label="Toggle chapter list" title="Toggle chapter list">&#9776;</button>
        <div class="brand">
          <span>77Net/Chat</span>
          <span class="brand-sub">// /ntr/-netrunners</span>
        </div>
        <button type="button" id="btn-theme" class="btn topbar-theme-btn" aria-pressed="false" title="Toggle white background / black text">Light</button>
      </header>

      <main id="stage" class="stage" role="main" tabindex="-1"></main>

      <footer id="bottom-nav" class="bottom-nav" role="contentinfo">
        <button type="button" id="btn-prev" class="btn">&larr; Prev</button>
        <div id="nav-info" class="bottom-nav-info">Loading archive...</div>
        <button type="button" id="btn-next" class="btn">Next &rarr;</button>
      </footer>
    </div>
  </div>

  <!-- Inline Image Lightbox -->
  <div id="modal-lightbox" class="modal-backdrop" role="dialog" aria-modal="true" aria-label="Image viewer" hidden>
    <div class="modal-box lightbox-box">
      <div class="modal-header">
        <h3 class="modal-title">Media Inspector</h3>
        <button type="button" class="btn" data-close-modal>Close [Esc]</button>
      </div>
      <div class="modal-body">
        <img id="lightbox-img" class="lightbox-img" alt="" />
        <div id="lightbox-caption" class="lightbox-caption"></div>
      </div>
    </div>
  </div>

  <script>
window.ARCHIVE = {archive_json};
  </script>
  <script>
{state_js}
  </script>
  <script>
{renderer_js}
  </script>
  <script>
{app_js}
  </script>
</body>
</html>
"""
    OUT_HTML.write_text(html_doc, encoding="utf-8")
    print(f"Generated standalone {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes, {len(_DATA_URI_CACHE)} base64 inline images)")


if __name__ == "__main__":
    main()
