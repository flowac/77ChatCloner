#!/usr/bin/env python3
"""
Simplified inline-image extraction for 860x1200 77Net/Chat pages.
Finds non-black, non-crimson connected bounding box(es) inside the inner crimson frame,
crops them cleanly into assets/inline/<entry-id>-img-<n>.png, and writes metadata JSON.
Supports manual box overrides in scripts/_staging/inline_overrides.json if visual review adjusts any box.
"""

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
INLINE_DIR = ROOT / "assets" / "inline"
STAGING_DIR = ROOT / "scripts" / "_staging"
INLINE_DIR.mkdir(parents=True, exist_ok=True)


def detect_inline_boxes(img_path: Path):
    """
    Inside the inner terminal frame (approx x: 35..825, y: 120..1165),
    detect large connected regions of pixels that are neither near-black nor pure crimson text.
    """
    with Image.open(img_path) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    h, w, _ = rgb.shape

    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)

    # Check if this is a non-crimson page (e.g., green/cyan/amber Cyberpunk 2020 bonus)
    crimson_frac = np.mean((r > 55) & (g < 30) & (b < 30))
    if crimson_frac < 0.005:
        # Don't falsely trigger on non-crimson monochrome text pages unless overridden
        return []

    # Non-black AND non-crimson pixels:
    # Black: r<25 & g<25 & b<25
    # Crimson text/border: g<35 & b<35 & r>=g+20 (or dark red r<90 & g<25 & b<25)
    is_black = (r < 25) & (g < 25) & (b < 25)
    is_crimson = (g < 38) & (b < 38) & (r >= g + 15)
    non_bg = (~is_black) & (~is_crimson)

    # Mask out outer frame & header area (top 110px, outer 32px border)
    mask = np.zeros((h, w), dtype=np.uint8)
    mask[110:h - 32, 32:w - 32] = non_bg[110:h - 32, 32:w - 32].astype(np.uint8) * 255

    # Close small gaps inside an image (e.g., dark shadows inside an anime still)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)
    boxes = []
    for lbl in range(1, num_labels):
        x, y, bw, bh, area = stats[lbl]
        # Inline images in 860x1200 chat logs are substantial rectangles (at least 65x50, area >= 3500)
        if bw >= 65 and bh >= 50 and area >= 3500:
            # Trim 1px outer red border if present, or keep tight clean crop
            boxes.append({
                "x": int(x),
                "y": int(y),
                "w": int(bw),
                "h": int(bh),
                "area": int(area),
            })

    # Sort top-to-bottom
    boxes.sort(key=lambda b: (b["y"], b["x"]))
    return boxes


def extract_for_entries(entries_manifest: list, overrides: dict):
    """
    entries_manifest: list of {"id": str, "originalPath": str}
    Returns dict mapping entry_id -> list of extracted inline image dicts.
    """
    results = {}
    for item in entries_manifest:
        eid = item["id"]
        img_path = ROOT / item["originalPath"]
        if eid in overrides:
            boxes = overrides[eid]
        else:
            boxes = detect_inline_boxes(img_path)

        extracted = []
        if boxes:
            with Image.open(img_path) as im:
                for idx, box in enumerate(boxes, 1):
                    x, y, bw, bh = box["x"], box["y"], box["w"], box["h"]
                    crop = im.crop((x, y, x + bw, y + bh))
                    out_name = f"{eid}-img-{idx}.png"
                    out_path = INLINE_DIR / out_name
                    crop.save(out_path, format="PNG")
                    extracted.append({
                        "src": f"assets/inline/{out_name}",
                        "width": bw,
                        "height": bh,
                        "cropBox": {"x": x, "y": y, "w": bw, "h": bh},
                    })
        results[eid] = extracted
    return results


def main():
    manifest_path = STAGING_DIR / "accepted_manifest.json"
    if not manifest_path.exists():
        print(f"Missing {manifest_path}. Run classification first.")
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    overrides_path = STAGING_DIR / "inline_overrides.json"
    overrides = json.loads(overrides_path.read_text(encoding="utf-8")) if overrides_path.exists() else {}

    results = extract_for_entries(manifest, overrides)
    out_path = STAGING_DIR / "inline_extracted.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    total_imgs = sum(len(v) for v in results.values())
    pages_with = sum(1 for v in results.values() if v)
    print(f"Extracted {total_imgs} inline images across {pages_with} pages -> {out_path}")


if __name__ == "__main__":
    main()
