#!/usr/bin/env python3
"""
Polite, resumable candidate downloader & classifier for 860x1200 4chan media.
Uses curl (HTTP/2) with 1.8s pacing and automatic 429 backoff.
Matches pre-Imgur 4chan PNGs to the 30 seed PNGs via exact MD5 or 64-bit dHash (dist <= 6),
and isolates genuinely new 77Net/Chat candidates for visual inspection.
"""

import base64
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "scripts" / "_cache"
STAGING_DIR = ROOT / "scripts" / "_staging"
CAND_DIR = STAGING_DIR / "candidates_png"
ORIGINALS_DIR = ROOT / "assets" / "originals"
CAND_DIR.mkdir(parents=True, exist_ok=True)

OBVIOUS_NON_77NET_FILENAME_RE = re.compile(
    r"(Ika_Musume|Sayonara,\s*Zetsubou-sensei|St\.\s*Rose\s*Academy|Dungeon\s*Meshi|"
    r"Gantz_ch|mahou_shoujo_madoka_magica|baki-panels|hxh\s*107964275|"
    r"Anos_Throne|demon king on his throne|bakugo\.png|kyouko687\.png|"
    r"cocoa\.png|fuyu\.png|elu\.png|megu_\.png|gigastacy\.png|Smug\.png|"
    r"【少女の望まぬ英雄譚|sample_[0-9a-f]{16}|[0-9]{7,9}_p[0-9]\.png|"
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.png$)",
    re.IGNORECASE,
)


def dhash64(img_path: Path) -> int:
    with Image.open(img_path) as im:
        gray = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    val = 0
    for bit in diff.flatten():
        val = (val << 1) | int(bit)
    return val


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def pixel_profile(img_path: Path):
    with Image.open(img_path) as im:
        arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    total = float(r.size)
    black = np.sum((r < 20) & (g < 20) & (b < 20)) / total
    crimson = np.sum((r > 55) & (g < 30) & (b < 30) & (r > g + 35)) / total
    green_term = np.sum((g > 55) & (r < 40) & (b < 40)) / total
    border_mask = np.zeros(r.shape, dtype=bool)
    border_mask[:25, :] = True
    border_mask[-25:, :] = True
    border_mask[:, :25] = True
    border_mask[:, -25:] = True
    border_black = np.sum(border_mask & (r < 25) & (g < 25) & (b < 25)) / float(np.sum(border_mask))
    return {
        "blackRatio": round(float(black), 4),
        "crimsonRatio": round(float(crimson), 4),
        "greenRatio": round(float(green_term), 4),
        "borderBlackRatio": round(float(border_black), 4),
    }


def curl_download(url: str, dest: Path) -> tuple:
    if dest.exists() and dest.stat().st_size > 100:
        return True, "cached"
    for attempt in range(1, 4):
        cmd = [
            "curl", "-sS", "-L", "--max-time", "20",
            "-w", "%{http_code}",
            "-o", str(dest),
            url,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        code = (res.stdout or "").strip()
        if code == "200" and dest.exists() and dest.stat().st_size > 100:
            # Verify PNG magic bytes
            if dest.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n":
                return True, "200"
        if dest.exists():
            dest.unlink()
        if code in ("429", "503", "520", "522", "000"):
            sleep_s = 12 * attempt
            print(f"    [HTTP {code}] backing off {sleep_s}s...", flush=True)
            time.sleep(sleep_s)
            continue
        return False, code
    return False, "retry-exhausted"


def main():
    # 1. Load 30 seeds from assets/originals
    seeds = []
    seed_by_md5 = {}
    for p in sorted(ORIGINALS_DIR.glob("*.png")):
        data = p.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        md5_b64 = base64.b64encode(hashlib.md5(data).digest()).decode("ascii")
        rec = {
            "id": p.stem,
            "path": str(p.relative_to(ROOT)),
            "sha256": sha,
            "md5Base64": md5_b64,
            "dhash": dhash64(p),
        }
        seeds.append(rec)
        seed_by_md5[md5_b64] = rec
    print(f"Loaded {len(seeds)} seed PNGs with dHash.", flush=True)

    # 2. Aggregate all 860x1200 media from cached desuarchive responses
    by_hash = {}
    related_text_leads = []
    seen_lead_posts = set()

    for m in sorted(CACHE_DIR.glob("*.meta.json")):
        meta = json.loads(m.read_text(encoding="utf-8"))
        if meta.get("status") != 200:
            continue
        url = meta.get("url", "")
        body_path = m.with_suffix("").with_suffix(".body")
        if not body_path.exists():
            continue

        posts = []
        if "desuarchive.org/_/api/chan/search/?boards=a&width=860&height=1200" in url:
            try:
                data = json.loads(body_path.read_text(encoding="utf-8", errors="replace"))
                posts = data.get("0", {}).get("posts", [])
            except Exception:
                continue
        elif "desuarchive.org/_/api/chan/thread/" in url:
            try:
                data = json.loads(body_path.read_text(encoding="utf-8", errors="replace"))
                for t in data.values():
                    if not isinstance(t, dict):
                        continue
                    if isinstance(t.get("op"), dict):
                        posts.append(t["op"])
                    if isinstance(t.get("posts"), dict):
                        posts.extend(t["posts"].values())
            except Exception:
                continue
        else:
            continue

        for p in posts:
            med = p.get("media")
            comment = p.get("comment") or ""
            pnum = int(p.get("num") or 0)
            tnum = int(p.get("thread_num") or 0)
            ts = int(p.get("timestamp") or 0)
            board = (p.get("board") or {}).get("shortname") or "a"

            if not med and pnum not in seen_lead_posts and len(comment) > 120:
                if any(kw in comment for kw in ("77Net", "Cable Management", "Bl@ckcat", "<Lun4cy>", "<8ug8ear>", "<R3N0>", "<R3n0>")):
                    seen_lead_posts.add(pnum)
                    related_text_leads.append({
                        "archive": "https://desuarchive.org",
                        "board": board,
                        "thread": tnum,
                        "post": pnum,
                        "ts": ts,
                        "url": f"https://desuarchive.org/{board}/thread/{tnum}/#{pnum}",
                        "snippet": comment[:220].replace("\n", " "),
                    })

            if not isinstance(med, dict):
                continue
            if str(med.get("media_w")) != "860" or str(med.get("media_h")) != "1200":
                continue
            h = med.get("media_hash")
            if not h:
                continue
            fn = med.get("media_orig") or med.get("media_filename") or ""
            ext = Path(fn).suffix.lower()
            mlink = med.get("media_link")
            occ = {
                "archive": "https://desuarchive.org",
                "board": board,
                "thread": tnum,
                "post": pnum,
                "ts": ts,
                "filename": med.get("media_filename") or "",
                "comment": comment[:250],
                "title": p.get("title") or "",
            }
            rec = by_hash.get(h)
            if rec is None:
                by_hash[h] = {
                    "md5Base64": h,
                    "ext": ext,
                    "mediaLink": mlink,
                    "thumbLink": med.get("thumb_link"),
                    "filename": occ["filename"],
                    "firstSeen": {
                        "archive": "https://desuarchive.org",
                        "board": board,
                        "thread": tnum,
                        "post": pnum,
                        "ts": ts,
                    },
                    "occurrences": [occ],
                }
            else:
                if not any(o["post"] == pnum and o["board"] == board for o in rec["occurrences"]):
                    rec["occurrences"].append(occ)
                if ts > 0 and (rec["firstSeen"]["ts"] == 0 or ts < rec["firstSeen"]["ts"]):
                    rec["firstSeen"] = {
                        "archive": "https://desuarchive.org",
                        "board": board,
                        "thread": tnum,
                        "post": pnum,
                        "ts": ts,
                    }

    png_items = sorted([v for v in by_hash.values() if v["ext"] == ".png"], key=lambda x: x["firstSeen"]["ts"])
    non_png_items = [v for v in by_hash.values() if v["ext"] != ".png"]
    print(f"Total unique 860x1200: {len(by_hash)} ({len(png_items)} PNG, {len(non_png_items)} JPG/GIF)", flush=True)

    # Identify multi-page numbered manga dumps (e.g. 002.png..014.png posted in same thread within minutes)
    thread_num_files = {}
    for item in png_items:
        if re.match(r"^0\d{2,3}\.png$", item["filename"]):
            t = item["firstSeen"]["thread"]
            thread_num_files.setdefault(t, []).append(item["md5Base64"])
    manga_dump_hashes = set()
    for t, hlist in thread_num_files.items():
        if len(hlist) >= 4:
            manga_dump_hashes.update(hlist)

    matched_to_seeds = []
    likely_new_77net = []
    other_pngs = []
    skipped_obvious = []
    download_failed = []

    to_fetch = []
    for item in png_items:
        h = item["md5Base64"]
        if h in seed_by_md5:
            s = seed_by_md5[h]
            item["nearestSeed"] = s["id"]
            item["dhashDist"] = 0
            item["sha256"] = s["sha256"]
            item["localPath"] = s["path"]
            matched_to_seeds.append(item)
            print(f"  EXACT_SEED {s['id']} ts={item['firstSeen']['ts']} {item['filename']}", flush=True)
            continue
        if h in manga_dump_hashes or OBVIOUS_NON_77NET_FILENAME_RE.search(item["filename"]):
            item["skipReason"] = "non-77Net manga/anime image (filename/dump pattern)"
            skipped_obvious.append(item)
            continue
        to_fetch.append(item)

    print(f"Exact MD5 seed matches: {len(matched_to_seeds)}; Skipped obvious manga/anime PNGs: {len(skipped_obvious)}; Fetching {len(to_fetch)} PNGs politely...", flush=True)

    for idx, item in enumerate(to_fetch, 1):
        h = item["md5Base64"]
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", h)
        dest = CAND_DIR / f"{safe}.png"
        ok, status_note = curl_download(item["mediaLink"], dest)
        if status_note != "cached":
            time.sleep(1.8)
        if not ok:
            item["failCode"] = status_note
            download_failed.append(item)
            print(f"  [{idx}/{len(to_fetch)}] FAIL({status_note}) {safe} ts={item['firstSeen']['ts']} {item['filename']}", flush=True)
            continue

        data = dest.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        dh = dhash64(dest)
        prof = pixel_profile(dest)

        best_seed = None
        best_dist = 999
        for s in seeds:
            dist = hamming(dh, s["dhash"])
            if dist < best_dist:
                best_dist = dist
                best_seed = s

        item["localPath"] = str(dest.relative_to(ROOT))
        item["sha256"] = sha
        item["pixelProfile"] = prof
        item["nearestSeed"] = best_seed["id"] if best_seed else None
        item["dhashDist"] = best_dist

        if best_dist <= 6:
            matched_to_seeds.append(item)
            print(f"  [{idx}/{len(to_fetch)}] SEED_MATCH {best_seed['id']} (d={best_dist}) ts={item['firstSeen']['ts']} {item['filename']}", flush=True)
        else:
            is_likely = (
                (prof["blackRatio"] >= 0.30 and (prof["crimsonRatio"] >= 0.002 or prof["greenRatio"] >= 0.002))
                or (prof["borderBlackRatio"] >= 0.85 and prof["blackRatio"] >= 0.55)
            )
            item["preFilterLikely77Net"] = is_likely
            if is_likely:
                likely_new_77net.append(item)
                print(f"  [{idx}/{len(to_fetch)}] *** NEW_LIKELY_77NET *** {safe} blk={prof['blackRatio']} red={prof['crimsonRatio']} grn={prof['greenRatio']} ts={item['firstSeen']['ts']} posts={len(item['occurrences'])} {item['filename']}", flush=True)
            else:
                other_pngs.append(item)
                print(f"  [{idx}/{len(to_fetch)}] other_png {safe} blk={prof['blackRatio']} red={prof['crimsonRatio']} {item['filename']}", flush=True)

    result = {
        "totalUnique860x1200": len(by_hash),
        "pngCount": len(png_items),
        "nonPngCount": len(non_png_items),
        "matchedToSeedsCount": len(matched_to_seeds),
        "likelyNew77NetCount": len(likely_new_77net),
        "otherPngCount": len(other_pngs),
        "skippedObviousCount": len(skipped_obvious),
        "downloadFailedCount": len(download_failed),
        "matchedToSeeds": matched_to_seeds,
        "likelyNew77Net": likely_new_77net,
        "otherPngs": other_pngs,
        "skippedObvious": skipped_obvious,
        "nonPngs": non_png_items,
        "downloadFailed": download_failed,
        "relatedTextLeads": related_text_leads,
    }
    out = STAGING_DIR / "candidates_analysis.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\nDONE! Seed matches: {len(matched_to_seeds)}, Likely NEW 77Net: {len(likely_new_77net)}, Other PNGs: {len(other_pngs)}, Skipped obvious: {len(skipped_obvious)}, Non-PNGs: {len(non_png_items)}, Failed: {len(download_failed)}", flush=True)


if __name__ == "__main__":
    main()
