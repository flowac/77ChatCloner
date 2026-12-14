#!/usr/bin/env python3
"""
OCR draft generator for 77Net/Chat 860x1200 pages.
Uses max-channel / red-channel extraction -> invert -> upscale 3x -> mask inline boxes -> pytesseract --psm 6.
Produces line-by-line draft text for visual verification & diffing (never trusted blindly!).
"""

import json
from pathlib import Path

import cv2
import numpy as np
import pytesseract
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
STAGING_DIR = ROOT / "scripts" / "_staging"
OCR_DIR = STAGING_DIR / "ocr_drafts"
OCR_DIR.mkdir(parents=True, exist_ok=True)


def ocr_page(img_path: Path, inline_boxes: list):
    with Image.open(img_path) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)

    h, w, _ = rgb.shape
    # Crop inside the double-rail outer border (approx 24px margin)
    margin = 24
    inner = rgb[margin:h - margin, margin:w - margin].copy()

    # Mask out inline image boxes (adjusted for margin)
    for box in inline_boxes or []:
        x1 = max(0, box["x"] - margin - 4)
        y1 = max(0, box["y"] - margin - 4)
        x2 = min(inner.shape[1], box["x"] + box["w"] - margin + 4)
        y2 = min(inner.shape[0], box["y"] + box["h"] - margin + 4)
        inner[y1:y2, x1:x2] = 0

    # Use max(R, G, B) so both crimson pages AND green/amber/cyan special pages (like Ch 28) work cleanly!
    gray = np.max(inner, axis=2)

    # Invert so text is dark on white background for Tesseract
    inv = 255 - gray

    # Upscale 3x with cubic interpolation
    up = cv2.resize(inv, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)

    # Mild contrast stretch / threshold
    _, thresh = cv2.threshold(up, 215, 255, cv2.THRESH_BINARY)

    text = pytesseract.image_to_string(thresh, config="--psm 6 -c preserve_interword_spaces=1")
    return text


def main():
    manifest_path = STAGING_DIR / "accepted_manifest.json"
    inline_path = STAGING_DIR / "inline_extracted.json"
    if not manifest_path.exists():
        print(f"Missing {manifest_path}.")
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inline_map = json.loads(inline_path.read_text(encoding="utf-8")) if inline_path.exists() else {}

    all_drafts = {}
    for item in manifest:
        eid = item["id"]
        img_path = ROOT / item["originalPath"]
        boxes = [x["cropBox"] for x in inline_map.get(eid, [])]
        text = ocr_page(img_path, boxes)
        (OCR_DIR / f"{eid}.txt").write_text(text, encoding="utf-8")
        all_drafts[eid] = text
        line_count = len([l for l in text.splitlines() if l.strip()])
        print(f"  OCR draft {eid}: {line_count} non-empty lines", flush=True)

    (STAGING_DIR / "ocr_drafts_all.json").write_text(json.dumps(all_drafts, indent=2), encoding="utf-8")
    print(f"Wrote {len(all_drafts)} OCR drafts to {OCR_DIR}")


if __name__ == "__main__":
    main()
