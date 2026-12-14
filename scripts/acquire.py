#!/usr/bin/env python3
"""
Deterministic 4chan-first acquisition & 860x1200 discovery pipeline for 77Net/Chat Archive.
Preserves /Users/flow/77arc/77ChatArchives.html and /Users/flow/77arc/7l7htbumnxs91.png untouched.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
from pathlib import Path

import numpy as np
import requests
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path("/Users/flow/77arc")
HTML_PATH = ROOT / "77ChatArchives.html"
LOCAL_PNG_PATH = ROOT / "7l7htbumnxs91.png"

CACHE_DIR = ROOT / "scripts" / "_cache"
STAGING_DIR = ROOT / "scripts" / "_staging"
CANDIDATES_DIR = STAGING_DIR / "candidates"
ORIGINALS_DIR = ROOT / "assets" / "originals"
DATA_DIR = ROOT / "data"

for d in (CACHE_DIR, STAGING_DIR, CANDIDATES_DIR, ORIGINALS_DIR, DATA_DIR):
    d.mkdir(parents=True, exist_ok=True)

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

HOST_LAST_REQ = {}
REQUEST_LOG = []

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": USER_AGENT})


def host_delay(host: str) -> float:
    if "desuarchive.org" in host or "archived.moe" in host or "4plebs.org" in host:
        return 3.2
    if "archiveofourown.org" in host:
        return 3.5
    if "imgur.com" in host or "desu-usergeneratedcontent.xyz" in host:
        return 0.6
    return 1.5


def cache_paths(url: str):
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{key}.meta.json", CACHE_DIR / f"{key}.body"


def cached_get(url: str, timeout: int = 30, allow_retry_429: bool = True, max_retries: int = 2):
    meta_path, body_path = cache_paths(url)
    if meta_path.exists() and body_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        # Re-attempt only if previously failed with transient 5xx
        if meta.get("status") not in (500, 502, 503, 504):
            body = body_path.read_bytes()
            REQUEST_LOG.append({
                "url": url,
                "status": meta.get("status"),
                "cached": True,
                "bytes": len(body),
            })
            return meta.get("status"), body, meta.get("headers", {})

    host = urllib.parse.urlparse(url).netloc
    delay = host_delay(host)

    attempt = 0
    while True:
        attempt += 1
        now = time.time()
        last = HOST_LAST_REQ.get(host, 0)
        wait = delay - (now - last)
        if wait > 0:
            time.sleep(wait)

        try:
            resp = SESSION.get(url, timeout=timeout)
            HOST_LAST_REQ[host] = time.time()
            status = resp.status_code
            body = resp.content
            headers = dict(resp.headers)
        except Exception as exc:
            HOST_LAST_REQ[host] = time.time()
            if attempt <= max_retries:
                time.sleep(3.0 * attempt)
                continue
            REQUEST_LOG.append({"url": url, "status": "error", "error": str(exc), "cached": False})
            return 0, b"", {}

        if status == 429 and allow_retry_429 and attempt <= max_retries:
            retry_after = headers.get("Retry-After")
            sleep_s = float(retry_after) if retry_after and retry_after.isdigit() else 5.0 * attempt
            sleep_s = min(sleep_s, 30.0)
            print(f"  [429] {url} -> sleeping {sleep_s:.1f}s (attempt {attempt}/{max_retries})", flush=True)
            time.sleep(sleep_s)
            continue

        if status in (500, 502, 503, 504) and attempt <= max_retries:
            time.sleep(3.0 * attempt)
            continue

        # Save to cache
        meta = {
            "url": url,
            "status": status,
            "fetched_at": int(time.time()),
            "headers": {k: v for k, v in headers.items() if k.lower() in ("content-type", "retry-after", "content-length")},
        }
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        body_path.write_bytes(body)
        REQUEST_LOG.append({
            "url": url,
            "status": status,
            "cached": False,
            "bytes": len(body),
        })
        return status, body, headers


def is_valid_image_bytes(data: bytes):
    if not data or len(data) < 24:
        return False, None, None
    # Check PNG or JPEG magic bytes
    is_png = data[:8] == b"\x89PNG\r\n\x1a\n"
    is_jpg = data[:3] == b"\xff\xd8\xff"
    if not (is_png or is_jpg):
        return False, None, None
    try:
        from io import BytesIO
        with Image.open(BytesIO(data)) as im:
            w, h = im.size
        # Reject Imgur removed placeholder (161x81)
        if w == 161 and h == 81:
            return False, w, h
        return True, w, h
    except Exception:
        return False, None, None


def compute_hashes(data: bytes):
    sha256 = hashlib.sha256(data).hexdigest()
    md5_raw = hashlib.md5(data).digest()
    md5_b64 = base64.b64encode(md5_raw).decode("ascii")
    md5_urlsafe = base64.urlsafe_b64encode(md5_raw).decode("ascii")
    return sha256, md5_b64, md5_urlsafe


def parse_ao3_html():
    html = HTML_PATH.read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    chapters_div = soup.find("div", id="chapters")
    chapters = []

    children = [c for c in chapters_div.children if getattr(c, "name", None) == "div"]
    i = 0
    chap_idx = 0
    while i < len(children):
        el = children[i]
        classes = el.get("class", [])
        if "meta" in classes and "group" in classes:
            chap_idx += 1
            h2 = el.find("h2", class_="heading")
            title = h2.get_text(" ", strip=True) if h2 else f"Chapter {chap_idx}"
            before_note = None
            bq = el.find("blockquote", class_="userstuff")
            if bq:
                before_note = bq.get_text("\n", strip=True)

            # Next div should be userstuff with img
            img_url = None
            alt_text = None
            after_note = None
            if i + 1 < len(children) and "userstuff" in children[i + 1].get("class", []):
                content_div = children[i + 1]
                img = content_div.find("img")
                if img:
                    img_url = img.get("src")
                    alt_text = img.get("alt")
                i += 2
            else:
                i += 1

            # Optional endnotes div
            if i < len(children) and "meta" in children[i].get("class", []) and (children[i].get("id") or "").startswith("endnotes"):
                ebq = children[i].find("blockquote", class_="userstuff")
                if ebq:
                    after_note = ebq.get_text("\n", strip=True)
                i += 1

            imgur_id = None
            if img_url:
                m = re.search(r"i\.imgur\.com/([A-Za-z0-9]+)\.(png|jpg|jpeg)", img_url)
                if m:
                    imgur_id = m.group(1)

            chapters.append({
                "ao3Chapter": chap_idx,
                "title": title,
                "imgurUrl": img_url,
                "imgurId": imgur_id,
                "alt": alt_text,
                "beforeNote": before_note,
                "afterNote": after_note,
            })
        else:
            i += 1

    return chapters


def pixel_profile(img_path: Path):
    with Image.open(img_path) as im:
        rgb = im.convert("RGB")
        arr = np.asarray(rgb, dtype=np.uint8)
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]
    total = float(r.size)
    black = np.sum((r < 20) & (g < 20) & (b < 20)) / total
    crimson = np.sum((r > 55) & (g < 30) & (b < 30) & (r > g + 35)) / total
    # Check border pixels (outer 25px frame) for near-black + dark red border signature
    border_mask = np.zeros(r.shape, dtype=bool)
    border_mask[:25, :] = True
    border_mask[-25:, :] = True
    border_mask[:, :25] = True
    border_mask[:, -25:] = True
    b_total = float(np.sum(border_mask))
    border_dark_red_or_black = np.sum(
        border_mask & (
            ((r < 20) & (g < 20) & (b < 20)) |
            ((r > 40) & (g < 30) & (b < 30))
        )
    ) / b_total
    return {
        "blackRatio": round(float(black), 4),
        "crimsonRatio": round(float(crimson), 4),
        "borderDarkOrCrimsonRatio": round(float(border_dark_red_or_black), 4),
    }


def extract_posts_from_search_json(data):
    """FoolFuuka search JSON returns {'0': {'posts': [...]}}."""
    posts = []
    if not isinstance(data, dict):
        return posts
    if "error" in data:
        return posts
    for key, val in data.items():
        if isinstance(val, dict) and "posts" in val and isinstance(val["posts"], list):
            posts.extend(val["posts"])
    return posts


def foolfuuka_md5_lookup(base_url: str, boards: str, md5_urlsafe: str, md5_b64: str):
    """Paginate all FoolFuuka search results for a media hash and return all matches."""
    all_hits = []
    # FoolFuuka accepts standard base64 URL-encoded or urlsafe base64; test standard URL-encoded first
    # Actually FoolFuuka image= expects urlsafe base64 (with - and _, or standard encoded). Let's use urlsafe!
    hash_param = urllib.parse.quote(md5_urlsafe, safe="")
    page = 1
    while True:
        url = f"{base_url}/_/api/chan/search/?boards={boards}&image={hash_param}&page={page}"
        status, body, _ = cached_get(url)
        if status != 200:
            break
        try:
            data = json.loads(body.decode("utf-8", errors="replace"))
        except Exception:
            break
        if isinstance(data, dict) and data.get("error"):
            break
        posts = extract_posts_from_search_json(data)
        if not posts:
            break
        for p in posts:
            board = (p.get("board") or {}).get("shortname") or boards.split(".")[0]
            all_hits.append({
                "archive": base_url,
                "board": board,
                "thread": int(p.get("thread_num") or 0),
                "post": int(p.get("num") or 0),
                "ts": int(p.get("timestamp") or 0),
                "title": p.get("title") or "",
                "comment": p.get("comment") or "",
                "media_hash": (p.get("media") or {}).get("media_hash"),
                "media_link": (p.get("media") or {}).get("media_link"),
                "media_filename": (p.get("media") or {}).get("media_filename"),
                "media_w": int((p.get("media") or {}).get("media_w") or 0),
                "media_h": int((p.get("media") or {}).get("media_h") or 0),
            })
        if len(posts) < 25:
            break
        page += 1
        if page > 40:
            break
    return all_hits


def foolfuuka_dim_sweep(base_url: str, boards: str, width: int = 860, height: int = 1200, start: str = "2022-09-01"):
    """Paginate FoolFuuka dimension search for width x height from start date (open end)."""
    all_posts = []
    page = 1
    total_found = None
    while True:
        url = f"{base_url}/_/api/chan/search/?boards={boards}&width={width}&height={height}&start={start}&page={page}"
        status, body, _ = cached_get(url)
        if status != 200:
            print(f"  [dim sweep] {base_url} page {page} -> HTTP {status}", flush=True)
            break
        try:
            data = json.loads(body.decode("utf-8", errors="replace"))
        except Exception:
            break
        if isinstance(data, dict) and data.get("error"):
            print(f"  [dim sweep] {base_url} page {page} -> {data.get('error')}", flush=True)
            break
        if total_found is None:
            meta = data.get("meta") or {}
            total_found = meta.get("total_found")
            print(f"  [dim sweep] {base_url} ({boards}) total_found={total_found}", flush=True)
        posts = extract_posts_from_search_json(data)
        if not posts:
            break
        all_posts.extend(posts)
        print(f"  [dim sweep] {base_url} page {page}: +{len(posts)} (cum {len(all_posts)})", flush=True)
        if len(posts) < 25:
            break
        page += 1
        if page > 100:
            break
    return all_posts, total_found


def foolfuuka_thread(base_url: str, board: str, thread_num: int):
    url = f"{base_url}/_/api/chan/thread/?board={board}&num={thread_num}"
    status, body, _ = cached_get(url)
    if status != 200:
        return []
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except Exception:
        return []
    if not isinstance(data, dict) or "error" in data:
        return []
    posts = []
    t_obj = data.get(str(thread_num))
    if isinstance(t_obj, dict):
        op = t_obj.get("op")
        if isinstance(op, dict):
            posts.append(op)
        sub = t_obj.get("posts")
        if isinstance(sub, dict):
            posts.extend(sub.values())
        elif isinstance(sub, list):
            posts.extend(sub)
    return posts


def main():
    print("=== Step 1: Parse AO3 HTML & Acquire 30 Seed PNGs ===", flush=True)
    ao3_chapters = parse_ao3_html()
    print(f"Parsed {len(ao3_chapters)} AO3 chapters from 77ChatArchives.html", flush=True)

    # One polite check of AO3 /navigate (non-fatal)
    ao3_nav_url = "https://archiveofourown.org/works/42673071/navigate"
    ao3_status, _, _ = cached_get(ao3_nav_url, allow_retry_429=False, max_retries=1)
    print(f"AO3 /navigate check: HTTP {ao3_status} (non-fatal)", flush=True)

    seeds = []
    seed_by_md5 = {}
    seed_by_sha256 = {}

    for ch in ao3_chapters:
        ch_num = ch["ao3Chapter"]
        dest = ORIGINALS_DIR / f"ao3-ch{ch_num:02d}.png"
        url = ch["imgurUrl"]
        status, body, _ = cached_get(url)
        ok, w, h = is_valid_image_bytes(body)
        source_used = url

        if not ok:
            print(f"  [WARN] Imgur failed for Ch {ch_num} ({url}, status={status}); trying Wayback fallback...", flush=True)
            cdx_url = f"https://web.archive.org/cdx/search/cdx?url={urllib.parse.quote(url, safe='')}&output=json&filter=statuscode:200&limit=1"
            c_status, c_body, _ = cached_get(cdx_url)
            if c_status == 200:
                try:
                    rows = json.loads(c_body.decode("utf-8"))
                    if len(rows) > 1:
                        ts = rows[1][1]
                        wb_url = f"https://web.archive.org/web/{ts}if_/{url}"
                        wb_s, wb_b, _ = cached_get(wb_url)
                        ok, w, h = is_valid_image_bytes(wb_b)
                        if ok:
                            body = wb_b
                            source_used = wb_url
                except Exception:
                    pass

        if not ok:
            raise RuntimeError(f"Failed to acquire valid image for AO3 Chapter {ch_num}: {url}")

        dest.write_bytes(body)
        sha256, md5_b64, md5_urlsafe = compute_hashes(body)
        prof = pixel_profile(dest)
        rec = {
            "seedId": f"ao3-ch{ch_num:02d}",
            "kind": "ao3",
            "ao3Chapter": ch_num,
            "title": ch["title"],
            "alt": ch["alt"],
            "beforeNote": ch["beforeNote"],
            "afterNote": ch["afterNote"],
            "imgurUrl": url,
            "imgurId": ch["imgurId"],
            "sourceUsed": source_used,
            "localPath": str(dest.relative_to(ROOT)),
            "width": w,
            "height": h,
            "bytes": len(body),
            "sha256": sha256,
            "md5Base64": md5_b64,
            "md5UrlSafe": md5_urlsafe,
            "pixelProfile": prof,
        }
        seeds.append(rec)
        seed_by_md5[md5_b64] = rec
        seed_by_sha256[sha256] = rec
        print(f"  Ch {ch_num:02d} ({ch['imgurId']}): {w}x{h} {len(body)}B md5={md5_b64} blk={prof['blackRatio']} red={prof['crimsonRatio']}", flush=True)

    # Register local 7l7htbumnxs91.png as 30th seed
    local_bytes = LOCAL_PNG_PATH.read_bytes()
    ok, w, h = is_valid_image_bytes(local_bytes)
    assert ok, "Local 7l7htbumnxs91.png is invalid!"
    dest_local = ORIGINALS_DIR / "recovered-7l7htbumnxs91.png"
    dest_local.write_bytes(local_bytes)
    sha256, md5_b64, md5_urlsafe = compute_hashes(local_bytes)
    prof = pixel_profile(dest_local)
    local_rec = {
        "seedId": "recovered-7l7htbumnxs91",
        "kind": "local-recovered",
        "ao3Chapter": None,
        "title": "Meeting the In-Law (7l7htbumnxs91)",
        "alt": None,
        "beforeNote": None,
        "afterNote": None,
        "imgurUrl": None,
        "imgurId": None,
        "sourceUsed": "7l7htbumnxs91.png",
        "localPath": str(dest_local.relative_to(ROOT)),
        "width": w,
        "height": h,
        "bytes": len(local_bytes),
        "sha256": sha256,
        "md5Base64": md5_b64,
        "md5UrlSafe": md5_urlsafe,
        "pixelProfile": prof,
    }
    seeds.append(local_rec)
    seed_by_md5[md5_b64] = local_rec
    seed_by_sha256[sha256] = local_rec
    print(f"  Local 7l7htbumnxs91.png: {w}x{h} {len(local_bytes)}B md5={md5_b64} blk={prof['blackRatio']} red={prof['crimsonRatio']}", flush=True)

    print("\n=== Step 2: FoolFuuka MD5 Origin Lookup for 30 Seeds ===", flush=True)
    origin_threads = {}  # (archive, board, thread_num) -> set of seedIds
    for s in seeds:
        hits = foolfuuka_md5_lookup("https://desuarchive.org", "a", s["md5UrlSafe"], s["md5Base64"])
        if not hits:
            # Try archived.moe /a/, /v/, /vg/
            hits = foolfuuka_md5_lookup("https://archived.moe", "a.v.vg", s["md5UrlSafe"], s["md5Base64"])
        s["fourchanHits"] = len(hits)
        if hits:
            earliest = min(hits, key=lambda x: x["ts"] if x["ts"] > 0 else 10**12)
            s["firstSeen"] = {
                "archive": earliest["archive"],
                "board": earliest["board"],
                "thread": earliest["thread"],
                "post": earliest["post"],
                "ts": earliest["ts"],
            }
            s["notFoundOn4chan"] = False
            for h_item in hits:
                if h_item["thread"]:
                    key = (h_item["archive"], h_item["board"], h_item["thread"])
                    origin_threads.setdefault(key, set()).add(s["seedId"])
            print(f"  {s['seedId']}: {len(hits)} hits, earliest={earliest['board']}/{earliest['thread']}#{earliest['post']} ts={earliest['ts']}", flush=True)
        else:
            s["firstSeen"] = None
            s["notFoundOn4chan"] = True
            print(f"  {s['seedId']}: NOT FOUND on 4chan archives", flush=True)

    print(f"\nDiscovered {len(origin_threads)} unique origin threads from seeds.", flush=True)

    print("\n=== Step 3: FoolFuuka 860x1200 Dimension Sweep + Full Origin Thread Harvest ===", flush=True)
    discovered = {}  # media_hash -> dict

    def record_media_post(archive_url: str, default_board: str, p: dict, via: str):
        media = p.get("media")
        if not isinstance(media, dict):
            return
        mw = int(media.get("media_w") or 0)
        mh = int(media.get("media_h") or 0)
        if mw != 860 or mh != 1200:
            return
        mhash = media.get("media_hash")
        if not mhash:
            return
        board = (p.get("board") or {}).get("shortname") or default_board
        thread = int(p.get("thread_num") or 0)
        post = int(p.get("num") or 0)
        ts = int(p.get("timestamp") or 0)
        mlink = media.get("media_link")
        if not mlink and media.get("media_orig"):
            if "desuarchive.org" in archive_url:
                mlink = f"https://desu-usergeneratedcontent.xyz/{board}/image/{media['media_orig'][:4]}/{media['media_orig'][4:6]}/{media['media_orig']}"
        occ = {
            "archive": archive_url,
            "board": board,
            "thread": thread,
            "post": post,
            "ts": ts,
            "via": via,
            "filename": media.get("media_filename") or "",
            "comment": (p.get("comment") or "")[:300],
            "title": p.get("title") or "",
            "media_link": mlink,
        }
        entry = discovered.get(mhash)
        if entry is None:
            discovered[mhash] = {
                "md5Base64": mhash,
                "width": mw,
                "height": mh,
                "occurrences": [occ],
                "firstSeen": {
                    "archive": archive_url,
                    "board": board,
                    "thread": thread,
                    "post": post,
                    "ts": ts,
                },
                "media_link": mlink,
                "filename": occ["filename"],
            }
        else:
            # Avoid duplicate (board, post)
            if not any(o["board"] == board and o["post"] == post and o["archive"] == archive_url for o in entry["occurrences"]):
                entry["occurrences"].append(occ)
            if ts > 0 and (entry["firstSeen"]["ts"] == 0 or ts < entry["firstSeen"]["ts"]):
                entry["firstSeen"] = {
                    "archive": archive_url,
                    "board": board,
                    "thread": thread,
                    "post": post,
                    "ts": ts,
                }
            if not entry["media_link"] and mlink:
                entry["media_link"] = mlink

    # 3a. desuarchive /a/ 860x1200 sweep
    desu_posts, desu_total = foolfuuka_dim_sweep("https://desuarchive.org", "a", 860, 1200, "2022-09-01")
    for p in desu_posts:
        record_media_post("https://desuarchive.org", "a", p, "dim-sweep-desu-a")

    # 3b. archived.moe /a/, /v/, /vg/ sweep (best effort, non-fatal if blocked)
    amoe_posts, amoe_total = foolfuuka_dim_sweep("https://archived.moe", "a.v.vg", 860, 1200, "2022-09-01")
    for p in amoe_posts:
        record_media_post("https://archived.moe", "a", p, "dim-sweep-archived-moe")

    # 3c. Full thread JSON for every origin thread from Step 2
    # Sort origin threads deterministically
    sorted_origin_threads = sorted(origin_threads.keys())
    print(f"Fetching {len(sorted_origin_threads)} full origin threads...", flush=True)
    related_text_leads = []
    for (arch, brd, tnum) in sorted_origin_threads:
        t_posts = foolfuuka_thread(arch, brd, tnum)
        count_860 = 0
        for p in t_posts:
            media = p.get("media")
            if isinstance(media, dict) and int(media.get("media_w") or 0) == 860 and int(media.get("media_h") or 0) == 1200:
                record_media_post(arch, brd, p, f"origin-thread-{tnum}")
                count_860 += 1
            # Note notable text-only greentext leads (out of scope)
            comment = p.get("comment") or ""
            if not media and any(kw in comment for kw in ("77Net", "Cable Management", "Bl@ckcat", "<Lun4cy>", "<8ug8ear>", "<R3N0>", "<R3n0>")):
                if len(comment) > 120:
                    related_text_leads.append({
                        "archive": arch,
                        "board": brd,
                        "thread": tnum,
                        "post": int(p.get("num") or 0),
                        "ts": int(p.get("timestamp") or 0),
                        "url": f"{arch}/{brd}/thread/{tnum}/#{p.get('num')}",
                        "snippet": comment[:200].replace("\n", " "),
                    })
        print(f"  Thread {brd}/{tnum}: {len(t_posts)} posts, {count_860} 860x1200 media", flush=True)

    # Also update seed firstSeen if dim-sweep or thread harvest found an even earlier ts
    for s in seeds:
        d = discovered.get(s["md5Base64"])
        if d and d["firstSeen"]["ts"] > 0:
            if s["firstSeen"] is None or d["firstSeen"]["ts"] < s["firstSeen"]["ts"]:
                s["firstSeen"] = d["firstSeen"]
                s["notFoundOn4chan"] = False

    print(f"\nTotal unique 860x1200 media hashes discovered: {len(discovered)}", flush=True)
    seed_hashes = set(seed_by_md5.keys())
    non_seed_hashes = [h for h in discovered.keys() if h not in seed_hashes]
    print(f"Matched to 30 seeds: {len(discovered) - len(non_seed_hashes)}; New non-seed candidates: {len(non_seed_hashes)}", flush=True)

    print("\n=== Step 4: Download & Pre-Filter Non-Seed 860x1200 Candidates ===", flush=True)
    candidates = []
    for idx, mhash in enumerate(sorted(non_seed_hashes), 1):
        item = discovered[mhash]
        safe_hash = re.sub(r"[^A-Za-z0-9_-]", "_", mhash)
        mlink = item.get("media_link")
        cand_info = {
            "md5Base64": mhash,
            "safeHash": safe_hash,
            "firstSeen": item["firstSeen"],
            "occurrenceCount": len(item["occurrences"]),
            "occurrences": item["occurrences"],
            "mediaLink": mlink,
            "filename": item["filename"],
            "downloaded": False,
            "localPath": None,
            "sha256": None,
            "pixelProfile": None,
            "preFilterLikely77Net": False,
        }
        if mlink:
            st, body, _ = cached_get(mlink)
            ok, w, h = is_valid_image_bytes(body)
            if ok:
                ext = ".png" if body[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg"
                cpath = CANDIDATES_DIR / f"{safe_hash}{ext}"
                cpath.write_bytes(body)
                sha, _, _ = compute_hashes(body)
                prof = pixel_profile(cpath)
                # Very generous pre-filter: blackRatio >= 0.25 and crimsonRatio >= 0.002, OR borderDarkOrCrimsonRatio >= 0.85
                likely = (
                    (prof["blackRatio"] >= 0.25 and prof["crimsonRatio"] >= 0.002)
                    or (prof["borderDarkOrCrimsonRatio"] >= 0.85 and prof["crimsonRatio"] >= 0.001)
                )
                cand_info.update({
                    "downloaded": True,
                    "localPath": str(cpath.relative_to(ROOT)),
                    "sha256": sha,
                    "bytes": len(body),
                    "pixelProfile": prof,
                    "preFilterLikely77Net": likely,
                })
                flag = "LIKELY_77NET" if likely else "other"
                print(f"  [{idx}/{len(non_seed_hashes)}] {safe_hash} ({flag}): blk={prof['blackRatio']} red={prof['crimsonRatio']} brd={prof['borderDarkOrCrimsonRatio']} ts={item['firstSeen']['ts']} {item['filename']}", flush=True)
            else:
                print(f"  [{idx}/{len(non_seed_hashes)}] {safe_hash}: download failed (HTTP {st})", flush=True)
        else:
            print(f"  [{idx}/{len(non_seed_hashes)}] {safe_hash}: no media_link", flush=True)
        candidates.append(cand_info)

    summary = {
        "generatedAt": int(time.time()),
        "ao3NavigateStatus": ao3_status,
        "desuDimSweepTotalFound": desu_total,
        "desuDimSweepPostsFetched": len(desu_posts),
        "archivedMoeDimSweepTotalFound": amoe_total,
        "archivedMoeDimSweepPostsFetched": len(amoe_posts),
        "originThreadsFetched": [{"archive": a, "board": b, "thread": t} for (a, b, t) in sorted_origin_threads],
        "totalUnique860x1200Hashes": len(discovered),
        "seeds": seeds,
        "candidates": candidates,
        "relatedTextLeads": related_text_leads[:50],
        "requestStats": {
            "totalRequests": len(REQUEST_LOG),
            "cachedRequests": sum(1 for r in REQUEST_LOG if r.get("cached")),
            "liveRequests": sum(1 for r in REQUEST_LOG if not r.get("cached")),
        },
    }
    out_path = STAGING_DIR / "discovery_summary.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nWrote {out_path}", flush=True)
    likely_count = sum(1 for c in candidates if c["preFilterLikely77Net"])
    print(f"Summary: {len(seeds)} seeds, {len(candidates)} non-seed 860x1200 candidates ({likely_count} flagged LIKELY_77NET).", flush=True)


if __name__ == "__main__":
    main()
