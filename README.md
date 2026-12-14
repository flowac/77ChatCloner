# 77Net/Chat — `/ntr/-netrunners` Complete Archive

A self-contained HTML-text remake and archival restoration of **77ChatArchives** (*Cyberpunk: Edgerunners* / `77Net/Chat` fan chat logs), featuring all **30 original 2022 archival pages** (29 AO3 chapters + 1 recovered missing chapter) plus **5 clearly badged unofficial fan-continuation finale chapters** covering Episodes 8–10.

Every chapter is recreated verbatim as selectable, searchable HTML/CSS terminal text with all **19 actual inline pictures** base64-embedded—**both `index.html` and `77ChatArchives.complete.html` are 100% standalone single-file HTML documents** with zero external or relative runtime asset dependencies. Either file can be copied anywhere and opened completely offline (or hosted directly on GitHub Pages), while `src/`, `styles/`, `data/`, and `assets/` remain clean editable sources.

## Editions Included

- **[`index.html`](index.html)** — Clean two-pane interactive reader with a left-side chapter navigation pane, authentic `77Net/Chat` crimson (and `20Net/Chat` green phosphor for Ch 28) terminal frames, inline image lightbox, keyboard navigation (`←`/`→` or `k`/`j`), URL hash deep-linking, read progress tracking, and a top-right **Light / Dark** (white background / black text) theme toggle.
- **[`77ChatArchives.complete.html`](77ChatArchives.complete.html)** — Complete single-file AO3-style HTML-text edition with a clickable table of contents, author/end notes, and provenance annotations.

## Credits & Provenance

- **Original Series & AO3 Archive:** **77ChatArchives** by **`77ChatArchivist`** on [Archive of Our Own (Work #42673071)](https://archiveofourown.org/works/42673071) (published 2022-10-27, updated 2022-12-06; 29 chapters including Chapter 28 *A Brief Intermission* in Cyberpunk 2020 `20Net/Chat` format). All 29 original chapters are transcribed verbatim with zero editorial alteration.
- **4chan & Reddit Archival Provenance:** Originally posted on 4chan `/a/` (Sep–Dec 2022, preserved via `desuarchive.org`) and cross-posted to `r/Edgerunners` (notably by `u/dvli`). Recovered Chapter #7 (*Meeting the In-Law* / `7l7htbumnxs91.png`) corresponds to `r/Edgerunners` Part 7 (`y2cbl8`) and was verified to its earliest `/a/` post (`2022-10-08`, `#243584808`). See [`data/acquisition-report.json`](data/acquisition-report.json) for the full 647-hash discovery and provenance audit.
- **Unofficial Fan Continuation Disclaimer:** Chapters 31–35 (`cont-01` through `cont-05`, badged **`FAN CONTINUATION`**) are an **unofficial fan continuation** written for this remake to complete the *Cyberpunk: Edgerunners* Episodes 8–10 arc. They were not part of the original 2022 AO3/4chan archive and are kept clearly distinct from the 30 original archival pages.
- **Intellectual Property:** *Cyberpunk: Edgerunners* and *Cyberpunk 2077* are the property of CD PROJEKT RED, Studio Trigger, and R. Talsorian Games. This is a non-commercial fan archival project.

## Usage & Verification

- **Read locally (100% standalone):** Open `index.html` or `77ChatArchives.complete.html` directly in any browser (`file://`)—you can even copy either single `.html` file by itself to another folder or device with no sibling files required.
- **GitHub Pages:** Ready to serve directly from the repository root with zero build step.
- **Rebuild standalone HTML files after editing sources (`src/`, `styles/`, `data/`, `assets/`):**
  ```bash
  python3 scripts/build_standalone_index.py
  python3 scripts/generate_complete_html.py
  ```
- **Run integrity & logic tests:**
  ```bash
  node --test tests/archive-integrity.test.mjs tests/search-and-state.test.mjs
  ```
