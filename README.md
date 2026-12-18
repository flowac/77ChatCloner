# 77Net/Chat (`/ntr/-netrunners`) Archive

Standalone HTML-text remaster of **77ChatArchives** (*Cyberpunk: Edgerunners* fan chat logs): all **29 AO3 chapters**, the missing **Part 7** (*Meeting the In-Law*) restored from 4chan `/a/` & `r/Edgerunners`, plus **5 unofficial Episodes 8–10 fan-continuation chapters**.

- **[`index.html`](https://flowac.github.io/77ChatCloner/)** — Two-pane reader with left chapter nav, Light/Dark toggle, and inline image lightbox.
- **[`77ChatArchives.complete.html`](https://flowac.github.io/77ChatCloner/77ChatArchives.complete.html)** — Single-page AO3-style HTML-text edition.

Both HTML files are 100% self-contained (all CSS, JS, and inline images base64-embedded) and work offline via `file://` or on GitHub Pages (`https://flowac.github.io/77ChatCloner/`).

## Credits
- **Original Archive:** `77ChatArchivist` on [AO3 (Work #42673071)](https://archiveofourown.org/works/42673071), originally posted on 4chan `/a/` (2022) and cross-posted to `r/Edgerunners` (`u/dvli`).
- **Fan Continuation:** Chapters 31–35 (`FAN CONTINUATION`) are an unofficial Episodes 8–10 finale written for this remaster, not by the original author.
- **IP:** *Cyberpunk: Edgerunners* / *Cyberpunk 2077* belong to CD PROJEKT RED, Studio Trigger, and R. Talsorian Games.

## Dev
- Rebuild standalone HTMLs: `python3 scripts/build_standalone_index.py && python3 scripts/generate_complete_html.py`
- Run tests: `node --test tests/archive-integrity.test.mjs tests/search-and-state.test.mjs`
