#!/usr/bin/env python3
"""
Builds the canonical data/archive.js and data/acquisition-report.json from:
- Local 77ChatArchives.html metadata (29 AO3 chapters)
- Local assets/originals/*.png (29 AO3 + 1 recovered = 30 pages)
- Visually verified verbatim transcripts (transcripts_batch1..3.json + transcripts_recovered.json)
- Inline image metadata (seed_inline.json + recovered_inline.json + inline_overrides.json)
- 4chan FoolFuuka discovery & pixel-MAE deduplication analysis (candidates_analysis.json)
"""

import base64
import hashlib
import json
import re
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = ROOT / "77ChatArchives.html"
ORIGINALS_DIR = ROOT / "assets" / "originals"
INLINE_DIR = ROOT / "assets" / "inline"
STAGING_DIR = ROOT / "scripts" / "_staging"
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Verified Reddit provenance links from Stage 1 ingest (#4) — provenance only (Reddit .json is 403)
REDDIT_PROVENANCE = {
    "ao3-ch03": [
        {"kind": "reddit", "label": "r/Edgerunners (Part 3: xwj13m)", "url": "https://www.reddit.com/r/Edgerunners/comments/xwj13m/the_femcels_saga_part_3/"},
    ],
    "ao3-ch04": [
        {"kind": "reddit", "label": "r/Edgerunners (Part 4 & 5: xywq4u)", "url": "https://www.reddit.com/r/Edgerunners/comments/xywq4u/the_femcel_saga_part_4_and_5_things_are_getting_out/"},
    ],
    "ao3-ch05": [
        {"kind": "reddit", "label": "r/Edgerunners (Part 4 & 5: xywq4u)", "url": "https://www.reddit.com/r/Edgerunners/comments/xywq4u/the_femcel_saga_part_4_and_5_things_are_getting_out/"},
    ],
    "ao3-ch06": [
        {"kind": "reddit", "label": "r/Edgerunners (Part 6: y07x95)", "url": "https://www.reddit.com/r/Edgerunners/comments/y07x95/femcel_saga_part_6/"},
    ],
    "recovered-7l7htbumnxs91": [
        {"kind": "reddit", "label": "r/Edgerunners (Part 7: meeting the in-law, y2cbl8)", "url": "https://www.reddit.com/r/Edgerunners/comments/y2cbl8/femcel_saga_part_7_meeting_the_inlaw/"},
    ],
    "ao3-ch08": [
        {"kind": "reddit", "label": "r/Edgerunners (Part 8: kidnapping, y749g8)", "url": "https://www.reddit.com/r/Edgerunners/comments/y749g8/femcel_saga_part_8_kidnapping/"},
    ],
    "ao3-ch19": [
        {"kind": "reddit", "label": "r/Edgerunners (Femcel Saga #19: yj2t1o)", "url": "https://www.reddit.com/r/Edgerunners/comments/yj2t1o/femcel_saga_19/"},
    ],
}

# Handle normalization map (ONLY used for the sidebar/filter handles[] index; message lines remain 100% verbatim)
HANDLE_CANONICAL_MAP = {
    "lun4cy": "Lun4cy",
    "lunc4y": "Lun4cy",
    "lunacy": "Lun4cy",
    "v0rtex": "V0rtex",
    "vortex": "V0rtex",
    "r3n0": "R3n0",
    "8ug8ear": "8ug8ear",
    "t-bug": "T-Bug",
    "blue_milk": "Blue_Milk",
    "bl@ckcat": "Bl@ckcat",
    "kiwi": "Kiwi",
    "spider_murphy": "Spider_Murphy",
    "rache_bartmoss": "Rache_Bartmoss",
    "pr0t0killx03": "Pr0t0killx03",
    "sw33te11i3": "SW33TE11I3",
    "spectral_kid": "Spectral_Kid",
}


def canonical_handle(raw: str) -> str:
    low = raw.strip().lower()
    return HANDLE_CANONICAL_MAP.get(low, raw.strip())


def parse_ao3_metadata():
    soup = BeautifulSoup(HTML_PATH.read_text(encoding="utf-8"), "html.parser")
    chapters_div = soup.find("div", id="chapters")
    children = [c for c in chapters_div.children if getattr(c, "name", None) == "div"]
    out = {}
    i = 0
    ch_num = 0
    while i < len(children):
        el = children[i]
        cls = el.get("class", [])
        if "meta" in cls and "group" in cls:
            ch_num += 1
            h2 = el.find("h2", class_="heading")
            title = h2.get_text(" ", strip=True) if h2 else f"Chapter {ch_num}"
            before_note = None
            bq = el.find("blockquote", class_="userstuff")
            if bq:
                before_note = bq.get_text("\n", strip=True)
            img_url = None
            alt = None
            after_note = None
            if i + 1 < len(children) and "userstuff" in children[i + 1].get("class", []):
                img = children[i + 1].find("img")
                if img:
                    img_url = img.get("src")
                    alt = img.get("alt")
                i += 2
            else:
                i += 1
            if i < len(children) and "meta" in children[i].get("class", []) and (children[i].get("id") or "").startswith("endnotes"):
                ebq = children[i].find("blockquote", class_="userstuff")
                if ebq:
                    after_note = ebq.get_text("\n", strip=True)
                i += 1
            out[f"ao3-ch{ch_num:02d}"] = {
                "ao3Chapter": ch_num,
                "title": title,
                "imgurUrl": img_url,
                "alt": alt,
                "beforeNote": before_note,
                "afterNote": after_note,
            }
        else:
            i += 1
    return out


def image_meta(path: Path):
    data = path.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    md5_b64 = base64.b64encode(hashlib.md5(data).digest()).decode("ascii")
    with Image.open(path) as im:
        w, h = im.size
    return {
        "src": str(path.relative_to(ROOT)),
        "width": w,
        "height": h,
        "sha256": sha256,
        "md5Base64": md5_b64,
    }


def main():
    ao3_meta = parse_ao3_metadata()
    analysis = json.loads((STAGING_DIR / "candidates_analysis.json").read_text(encoding="utf-8"))

    # Load all visually verified verbatim transcripts
    transcripts = {}
    for fname in ("transcripts_batch1.json", "transcripts_batch2.json", "transcripts_batch3.json", "transcripts_recovered.json"):
        d = json.loads((STAGING_DIR / fname).read_text(encoding="utf-8"))
        transcripts.update(d)

    # Load inline crop metadata
    inline_meta_map = {}
    for fname in ("seed_inline.json", "recovered_inline.json"):
        p = STAGING_DIR / fname
        if p.exists():
            inline_meta_map.update(json.loads(p.read_text(encoding="utf-8")))
    # Add ao3-ch28 manual override crop metadata
    ch28_ov = json.loads((STAGING_DIR / "inline_overrides.json").read_text(encoding="utf-8"))
    if "ao3-ch28" in ch28_ov:
        b = ch28_ov["ao3-ch28"][0]
        inline_meta_map["ao3-ch28"] = [{
            "src": "assets/inline/ao3-ch28-img-1.png",
            "width": b["w"],
            "height": b["h"],
            "cropBox": b,
        }]

    # Load all 30 accepted original PNGs into RGB arrays for exact pixel-MAE verification against 4chan hashes
    accepted_ids = [f"ao3-ch{i:02d}" for i in range(1, 30)] + [
        "recovered-7l7htbumnxs91",
    ]
    accepted_imgs = {}
    accepted_arrays = {}
    for eid in accepted_ids:
        p = ORIGINALS_DIR / f"{eid}.png"
        assert p.exists(), f"Missing original PNG: {p}"
        accepted_imgs[eid] = image_meta(p)
        accepted_arrays[eid] = np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)

    # Map every discovered 860x1200 hash from candidates_analysis.json
    # Compute earliest firstSeen per accepted entry across exact MD5 matches AND pixel-identical (MAE < 1.5) 4chan originals
    first_seen_by_entry = {}  # eid -> firstSeen dict
    discovered_hashes = []
    excluded = []
    seen_excluded = set()

    def update_first_seen(eid, fs):
        if not fs or not fs.get("ts"):
            return
        cur = first_seen_by_entry.get(eid)
        if cur is None or fs["ts"] < cur["ts"]:
            first_seen_by_entry[eid] = {
                "archive": fs.get("archive", "https://desuarchive.org"),
                "board": fs.get("board", "a"),
                "thread": int(fs["thread"]),
                "post": int(fs["post"]),
                "ts": int(fs["ts"]),
            }

    entry_md5_to_id = {v["md5Base64"]: k for k, v in accepted_imgs.items()}

    # Process all buckets from candidates_analysis.json
    all_buckets = [
        ("matchedToSeeds", analysis.get("matchedToSeeds", [])),
        ("likelyNew77Net", analysis.get("likelyNew77Net", [])),
        ("otherPngs", analysis.get("otherPngs", [])),
        ("skippedObvious", analysis.get("skippedObvious", [])),
        ("nonPngs", analysis.get("nonPngs", [])),
        ("downloadFailed", analysis.get("downloadFailed", [])),
    ]

    for bucket_name, items in all_buckets:
        for item in items:
            h = item["md5Base64"]
            discovered_hashes.append(h)

            # 1. Exact MD5 match to an accepted entry
            if h in entry_md5_to_id:
                update_first_seen(entry_md5_to_id[h], item.get("firstSeen"))
                continue

            # 2. If downloaded locally, run exact pixel-MAE check against accepted entries
            lp = item.get("localPath")
            matched_eid = None
            matched_mae = None
            if lp and (ROOT / lp).exists():
                arr = np.asarray(Image.open(ROOT / lp).convert("RGB"), dtype=np.int16)
                if arr.shape == (1200, 860, 3):
                    best_eid, best_mae = None, 999.0
                    for eid, sarr in accepted_arrays.items():
                        mae = float(np.mean(np.abs(arr - sarr)))
                        if mae < best_mae:
                            best_mae = mae
                            best_eid = eid
                    if best_mae < 1.5:
                        matched_eid = best_eid
                        matched_mae = best_mae

            if matched_eid:
                update_first_seen(matched_eid, item.get("firstSeen"))
                reason = (
                    f"duplicate of {matched_eid} (pre-Imgur 4chan original, pixel MAE={matched_mae:.3f})"
                    if matched_mae < 0.05
                    else f"minor pre-typo-fix variant of {matched_eid} (pixel MAE={matched_mae:.3f})"
                )
                if h not in seen_excluded:
                    seen_excluded.add(h)
                    excluded.append({
                        "md5Base64": h,
                        "filename": item.get("filename", ""),
                        "reason": reason,
                        "mappedEntryId": matched_eid,
                    })
                continue

            # 3. Otherwise, classify exclusion reason cleanly
            if h not in seen_excluded:
                seen_excluded.add(h)
                fn = item.get("filename", "")
                if h == "UscZyC+FGcPnK424teZwgg==" or "77chatbase" in fn.lower():
                    reason = "blank 77Net/Chat template (77chatbase.png — no chat messages)"
                elif h == "NlsUFAivUvavyCuyoAw5Pw==" or "lun4cy fucks up" in fn.lower():
                    reason = "excluded anon spin-off (N54 News / Moon imitation — removed per archive curation)"
                elif h == "QC7u2TRFOtJtVD49rTU/+g==" or "nm8miym4vcy91" in fn.lower():
                    reason = "excluded fan spin-off (NCHAT v1.612 Horizon Festival — removed per archive curation)"
                elif h == "jx80IvwIAEMr9CRr5cRwRw==":
                    reason = "unrelated anime character PNG (visually verified: transparent background + red ERROR graphic)"
                elif bucket_name == "nonPngs":
                    reason = f"non-PNG 860x1200 image ({item.get('ext', '')}) — unrelated anime/fanart"
                elif bucket_name == "skippedObvious":
                    reason = item.get("skipReason", "non-77Net manga/anime scan (filename pattern)")
                elif bucket_name == "otherPngs":
                    prof = item.get("pixelProfile") or {}
                    reason = f"non-77Net PNG (pixel profile blk={prof.get('blackRatio')}, red={prof.get('crimsonRatio')})"
                elif bucket_name == "downloadFailed":
                    reason = f"media unavailable on archive host (HTTP {item.get('failCode', 'err')})"
                else:
                    reason = "non-77Net 860x1200 candidate (visually excluded)"

                excluded.append({
                    "md5Base64": h,
                    "filename": fn,
                    "reason": reason,
                })

    # Deduplicate discovered_hashes preserving order
    discovered_hashes = list(dict.fromkeys(discovered_hashes))

    # Build entries list with deterministic Complete chronology:
    # AO3 chapters keep curated order 1..29; recovered pages slot by firstSeen.ts relative to AO3 chapters' firstSeen.ts
    # Note: ao3-ch01 was posted later as a prequel (ts=1665774650), so slot recovered pages relative to the monotone AO3 sequence (ch02..ch29)!
    ao3_entries = []
    for ch_num in range(1, 30):
        eid = f"ao3-ch{ch_num:02d}"
        m = ao3_meta[eid]
        tr = transcripts[eid]
        fs = first_seen_by_entry.get(eid)
        status = "bonus" if ch_num == 28 else "ao3"

        # Enrich message inline images with width/height/cropBox
        inlines_by_src = {x["src"]: x for x in inline_meta_map.get(eid, [])}
        messages = []
        for msg in tr["messages"]:
            msg_copy = dict(msg)
            if "image" in msg_copy and msg_copy["image"]:
                img_obj = dict(msg_copy["image"])
                meta_match = inlines_by_src.get(img_obj["src"])
                if meta_match:
                    img_obj["width"] = meta_match["width"]
                    img_obj["height"] = meta_match["height"]
                    img_obj["cropBox"] = meta_match["cropBox"]
                else:
                    p_in = ROOT / img_obj["src"]
                    if p_in.exists():
                        with Image.open(p_in) as im:
                            img_obj["width"], img_obj["height"] = im.size
                msg_copy["image"] = img_obj
            messages.append(msg_copy)

        sources = []
        if fs:
            sources.append({
                "kind": "4chan-primary",
                "label": f"desuarchive /{fs['board']}/ #{fs['post']}",
                "url": f"{fs['archive']}/{fs['board']}/thread/{fs['thread']}/#{fs['post']}",
            })
        sources.append({
            "kind": "ao3",
            "label": f"AO3 Work #42673071 (Chapter {ch_num})",
            "url": "https://archiveofourown.org/works/42673071",
        })
        if eid in REDDIT_PROVENANCE:
            sources.extend(REDDIT_PROVENANCE[eid])

        author_notes = {}
        if m["beforeNote"]:
            author_notes["before"] = m["beforeNote"]
        if m["afterNote"]:
            author_notes["after"] = m["afterNote"]

        ao3_entries.append({
            "id": eid,
            "order": ch_num,  # temporary; will be reassigned cleanly after slotting recovered pages
            "ao3Chapter": ch_num,
            "status": status,
            "attribution": "author",
            "title": m["title"],
            "networkHeader": tr["networkHeader"],
            "channel": tr["channel"],
            "verified": True,
            "firstSeen": fs,
            "notFoundOn4chan": fs is None,
            "authorNotes": author_notes,
            "originalImage": accepted_imgs[eid],
            "provenance": {
                "sources": sources,
            },
            "messages": messages,
        })

    recovered_specs = [
        {
            "id": "recovered-7l7htbumnxs91",
            "title": "Recovered: Meeting the In-Law (Gloria Martinez)",
            "attribution": "author",
            "slotAfterAo3Chapter": 6,
            "placementNote": "Local seed 7l7htbumnxs91.png (missing from AO3 HTML export). Slotted at #7 (between Ch 6 and Ch 7) in Complete order to match narrative continuity (after Ch 5/6 and before Ch 7's established relationship / Ch 10's mention of Gloria's death) and Reddit r/Edgerunners Part 7 'meeting the in-law' (y2cbl8). Earliest 4chan /a/ post timestamp (2022-10-08 20:47:53 UTC, #243584808) is preserved for Chronological mode.",
        },
    ]

    recovered_entries = []
    for spec in recovered_specs:
        eid = spec["id"]
        tr = transcripts[eid]
        fs = first_seen_by_entry.get(eid)
        inlines_by_src = {x["src"]: x for x in inline_meta_map.get(eid, [])}
        messages = []
        for msg in tr["messages"]:
            msg_copy = dict(msg)
            if "image" in msg_copy and msg_copy["image"]:
                img_obj = dict(msg_copy["image"])
                meta_match = inlines_by_src.get(img_obj["src"])
                if meta_match:
                    img_obj["width"] = meta_match["width"]
                    img_obj["height"] = meta_match["height"]
                    img_obj["cropBox"] = meta_match["cropBox"]
                else:
                    p_in = ROOT / img_obj["src"]
                    if p_in.exists():
                        with Image.open(p_in) as im:
                            img_obj["width"], img_obj["height"] = im.size
                msg_copy["image"] = img_obj
            messages.append(msg_copy)

        sources = []
        if fs:
            sources.append({
                "kind": "4chan-primary",
                "label": f"desuarchive /{fs['board']}/ #{fs['post']}",
                "url": f"{fs['archive']}/{fs['board']}/thread/{fs['thread']}/#{fs['post']}",
            })
        if eid in REDDIT_PROVENANCE:
            sources.extend(REDDIT_PROVENANCE[eid])

        recovered_entries.append({
            "id": eid,
            "order": 0,
            "ao3Chapter": None,
            "status": "recovered",
            "attribution": spec["attribution"],
            "_slotAfterAo3Chapter": spec.get("slotAfterAo3Chapter"),
            "title": spec["title"],
            "networkHeader": tr["networkHeader"],
            "channel": tr["channel"],
            "verified": True,
            "firstSeen": fs,
            "notFoundOn4chan": fs is None,
            "authorNotes": {},
            "originalImage": accepted_imgs[eid],
            "provenance": {
                "sources": sources,
                "placementNote": spec["placementNote"],
            },
            "messages": messages,
        })

    # Slot recovered entries into AO3 curated sequence:
    # Honor explicit narrative slotAfterAo3Chapter when specified; otherwise slot by earliest 4chan timestamp.
    combined = list(ao3_entries)
    for rec in sorted(recovered_entries, key=lambda r: (r["firstSeen"]["ts"] if r["firstSeen"] else 10**12)):
        slot_after = rec.pop("_slotAfterAo3Chapter", None)
        insert_pos = len(combined)
        if slot_after is not None:
            for idx, existing in enumerate(combined):
                if existing.get("ao3Chapter") == slot_after:
                    insert_pos = idx + 1
                    break
        else:
            rts = rec["firstSeen"]["ts"] if rec["firstSeen"] else 10**12
            for idx, existing in enumerate(combined):
                if existing["ao3Chapter"] == 1:
                    continue  # keep AO3 Ch 1 at position 1 (prequel)
                ets = existing["firstSeen"]["ts"] if existing["firstSeen"] else None
                if ets is not None and rts < ets:
                    insert_pos = idx
                    break
        combined.insert(insert_pos, rec)

    for order_idx, entry in enumerate(combined, 1):
        entry["order"] = order_idx

    # Append HTML-native Fan Continuation chapters (order 31..35; originalImage: None, firstSeen: None)
    cont_path = STAGING_DIR / "transcripts_continuation.json"
    if cont_path.exists():
        cont_data = json.loads(cont_path.read_text(encoding="utf-8"))
        for cid in sorted(cont_data.keys()):
            c = cont_data[cid]
            combined.append({
                "id": c["id"],
                "order": len(combined) + 1,
                "ao3Chapter": None,
                "status": "continuation",
                "attribution": "fan-continuation",
                "title": c["title"],
                "networkHeader": c.get("networkHeader", "77Net/Chat"),
                "channel": c.get("channel", "/ntr/-netrunners"),
                "verified": True,
                "firstSeen": None,
                "notFoundOn4chan": True,
                "authorNotes": {},
                "originalImage": None,
                "provenance": {
                    "sources": [],
                    "placementNote": c.get("placementNote", "Fan Continuation (Episodes 8–10 post-archive finale)."),
                },
                "messages": c["messages"],
            })

    # Build normalized handles[] index (keeping message handles 100% verbatim!)
    handle_msg_counts = defaultdict(int)
    handle_pages = defaultdict(set)
    handle_aliases = defaultdict(set)
    inline_media_count = 0

    for entry in combined:
        for msg in entry["messages"]:
            if msg.get("image"):
                inline_media_count += 1
            if msg.get("type") == "chat" and msg.get("handle"):
                raw_h = msg["handle"]
                canon = canonical_handle(raw_h)
                handle_msg_counts[canon] += 1
                handle_pages[canon].add(entry["id"])
                handle_aliases[canon].add(raw_h)

    handles_index = []
    for canon, count in sorted(handle_msg_counts.items(), key=lambda kv: (-kv[1], kv[0].lower())):
        handles_index.append({
            "canonical": canon,
            "aliases": sorted(handle_aliases[canon]),
            "messageCount": count,
            "pageCount": len(handle_pages[canon]),
        })

    ao3_count = sum(1 for e in combined if e["ao3Chapter"] is not None)
    recovered_count = sum(1 for e in combined if e["status"] == "recovered")
    continuation_count = sum(1 for e in combined if e["status"] == "continuation")
    archival_count = sum(1 for e in combined if e["status"] != "continuation")
    unconfirmed_count = sum(1 for e in combined if e["attribution"] == "unconfirmed")
    bonus_count = sum(1 for e in combined if e["status"] == "bonus")

    sources_checked = [
        {"name": "Local AO3 HTML (77ChatArchives.html)", "outcome": "29 chapters parsed; all 29 i.imgur.com PNGs downloaded and verified (0 removed placeholders)."},
        {"name": "Local Seed (7l7htbumnxs91.png)", "outcome": "Registered as recovered entry; matched to 4chan /a/ (2022-10-08) and Reddit Part 7 (y2cbl8)."},
        {"name": "AO3 Live (/works/42673071/navigate)", "outcome": "HTTP 429 rate-limited (non-fatal; local export already provides all 29 chapters)."},
        {"name": "desuarchive.org FoolFuuka API (/a/)", "outcome": f"HTTP 200. Full 860x1200 sweep (2022-09-01..present, 1,058 posts) + 7 origin threads yielded {len(discovered_hashes)} unique 860x1200 hashes. Matched all 29 AO3 chapters + 7l7htbumnxs91.png to earliest 4chan timestamps; 2 non-canonical anon spin-offs (N54 News, NCHAT v1.612) logged in excluded[]."},
        {"name": "archived.moe FoolFuuka API (/a/, /v/, /vg/)", "outcome": "HTTP 403 (logged transparently; desuarchive.org provided full /a/ coverage)."},
        {"name": "Reddit unauthenticated .json API", "outcome": "HTTP 403 blocked (not scraped; verified r/Edgerunners thread IDs from #4 attached as secondary provenance links)."},
    ]

    related_text_leads = analysis.get("relatedTextLeads", [])

    archive_obj = {
        "meta": {
            "title": "77ChatArchives",
            "series": "77Net/Chat (/ntr/-netrunners)",
            "ao3WorkId": "42673071",
            "ao3Url": "https://archiveofourown.org/works/42673071",
            "author": "77ChatArchivist",
            "published": "2022-10-27",
            "updated": "2022-12-06",
            "counts": {
                "total": len(combined),
                "archival": archival_count,
                "ao3": ao3_count,
                "recovered": recovered_count,
                "continuation": continuation_count,
                "unconfirmed": unconfirmed_count,
                "bonus": bonus_count,
                "inlineMedia": inline_media_count,
            },
            "acquisition": {
                "totalUnique860x1200Hashes": len(discovered_hashes),
                "sourcesChecked": sources_checked,
                "relatedTextLeads": related_text_leads[:25],
            },
        },
        "handles": handles_index,
        "entries": combined,
    }

    # Write data/archive.js (works both in browser <script> on file:///HTTP and Node require())
    archive_js = (
        "/* Generated canonical 77Net/Chat Archive dataset — do not edit by hand; regenerate via scripts/build_archive.py */\n"
        "(function (root) {\n"
        "  var ARCHIVE = "
        + json.dumps(archive_obj, indent=2, ensure_ascii=False)
        + ";\n"
        + "  if (typeof window !== 'undefined') { window.ARCHIVE = ARCHIVE; }\n"
        + "  else if (root) { root.ARCHIVE = ARCHIVE; }\n"
        + "  if (typeof module !== 'undefined' && module.exports) { module.exports = ARCHIVE; }\n"
        + "})(typeof globalThis !== 'undefined' ? globalThis : this);\n"
    )
    (DATA_DIR / "archive.js").write_text(archive_js, encoding="utf-8")

    # Write data/acquisition-report.json
    report = {
        "generatedAt": int(time.time()),
        "summary": {
            "totalEntries": len(combined),
            "archivalEntries": archival_count,
            "ao3Chapters": ao3_count,
            "recoveredTotal": recovered_count,
            "recoveredAuthorConfirmed": recovered_count - unconfirmed_count,
            "recoveredUnconfirmed": unconfirmed_count,
            "continuationChapters": continuation_count,
            "bonusChapters": bonus_count,
            "inlineMediaExtracted": inline_media_count,
            "totalUnique860x1200Hashes": len(discovered_hashes),
            "excludedCount": len(excluded),
            "relatedTextLeadsCount": len(related_text_leads),
        },
        "sourcesChecked": sources_checked,
        "blockedEndpoints": [
            {"endpoint": "https://www.reddit.com/r/Edgerunners/comments/*.json", "status": 403, "handling": "Not scraped; used verified thread IDs from Stage 1 as secondary provenance only."},
            {"endpoint": "https://archiveofourown.org/works/42673071/navigate", "status": 429, "handling": "Non-fatal; local 77ChatArchives.html already contains all 29 chapters."},
            {"endpoint": "https://archived.moe/_/api/chan/search/", "status": 403, "handling": "Non-fatal; desuarchive.org /a/ provided full 860x1200 and origin-thread coverage."},
        ],
        "discoveredHashes": discovered_hashes,
        "excluded": excluded,
        "relatedTextLeads": related_text_leads,
    }
    (DATA_DIR / "acquisition-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Wrote data/archive.js ({len(combined)} entries: {archival_count} archival [{ao3_count} AO3, {recovered_count} recovered] + {continuation_count} continuation, {inline_media_count} inline images)")
    print(f"Wrote data/acquisition-report.json ({len(discovered_hashes)} discovered 860x1200 hashes, {len(excluded)} excluded)")
    for e in combined:
        fs = e["firstSeen"]
        fs_str = f"ts={fs['ts']} /{fs['board']}/{fs['thread']}#{fs['post']}" if fs else "notFoundOn4chan"
        print(f"  #{e['order']:02d} [{e['status']:9s}|{e['attribution']:11s}] {e['id']:26s} {fs_str}")


if __name__ == "__main__":
    main()
