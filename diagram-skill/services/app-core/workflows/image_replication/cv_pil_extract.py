#!/usr/bin/env python3
"""OpenCV + PIL precision extraction pipeline.

Takes a source diagram image, extracts all rectangular regions with
pixel-accurate coordinates, samples fill/border colors via PIL,
converts to EMU, and outputs a measured IR + diff against current IR.

Usage:
    python cv_pil_extract.py <source_image> [--ir <current_ir.json>]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

# ── Slide constants ──────────────────────────────────────────────
SLIDE_W = 12_192_000  # EMU (16:9)
SLIDE_H =  6_858_000


# ── Data structures ──────────────────────────────────────────────
@dataclass
class DetectedRect:
    """A rectangle detected by OpenCV with measured properties."""
    x_px: int            # pixel top-left x
    y_px: int            # pixel top-left y
    w_px: int            # pixel width
    h_px: int            # pixel height
    fill_rgb: tuple[int, int, int] | None = None
    border_rgb: tuple[int, int, int] | None = None
    has_rounded_corners: bool = False
    # EMU equivalents (computed later)
    x_emu: int = 0
    y_emu: int = 0
    cx_emu: int = 0
    cy_emu: int = 0


# ── 1. OpenCV Rectangle Extraction ──────────────────────────────
def extract_rectangles(
    image_path: str,
    min_area: int = 1500,
    max_area_ratio: float = 0.5,
    approx_epsilon: float = 0.02,
) -> list[DetectedRect]:
    """Detect filled rectangular regions via contour analysis."""
    img = cv2.imread(image_path)
    if img is None:
        raise FileNotFoundError(f"Cannot read: {image_path}")

    h, w = img.shape[:2]
    img_area = h * w

    # Convert to HSV to detect coloured fills
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

    # We need multiple passes to catch different colour ranges
    rects: list[DetectedRect] = []
    seen_centers: set[tuple[int, int]] = set()

    # Pass 1: High saturation regions (cyan/blue/green fills)
    mask_sat = cv2.inRange(hsv, (0, 50, 50), (180, 255, 255))
    rects += _find_rects_in_mask(img, mask_sat, min_area, max_area_ratio, approx_epsilon, seen_centers)

    # Pass 2: Edge-based for all contours (catches gray dashed boxes, etc.)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 40, 120)
    kernel = np.ones((5, 5), np.uint8)
    dilated = cv2.dilate(edges, kernel, iterations=2)
    eroded = cv2.erode(dilated, kernel, iterations=1)
    rects += _find_rects_in_mask(img, eroded, min_area, max_area_ratio, approx_epsilon, seen_centers)

    # Pass 3: Adaptive threshold for faint boundaries
    thresh = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY_INV, 15, 4)
    rects += _find_rects_in_mask(img, thresh, min_area, max_area_ratio, approx_epsilon, seen_centers)

    # Sort by area descending
    rects.sort(key=lambda r: r.w_px * r.h_px, reverse=True)
    return rects


def _find_rects_in_mask(
    img: np.ndarray,
    mask: np.ndarray,
    min_area: int,
    max_area_ratio: float,
    approx_epsilon: float,
    seen_centers: set[tuple[int, int]],
) -> list[DetectedRect]:
    h, w = img.shape[:2]
    max_area = int(h * w * max_area_ratio)
    contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

    rects: list[DetectedRect] = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area or area > max_area:
            continue

        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, approx_epsilon * peri, True)

        x, y, bw, bh = cv2.boundingRect(cnt)
        bbox_area = bw * bh
        if bbox_area < min_area:
            continue

        # Rectangularity check: filled area vs bounding box
        extent = area / bbox_area if bbox_area > 0 else 0
        if extent < 0.6:
            continue

        # Aspect ratio sanity (skip very thin slivers)
        aspect = max(bw, bh) / max(min(bw, bh), 1)
        if aspect > 12:
            continue

        # Dedup by center
        cx_c = x + bw // 2
        cy_c = y + bh // 2
        grid = (cx_c // 20, cy_c // 20)
        if grid in seen_centers:
            continue
        seen_centers.add(grid)

        # Detect rounded corners: if polygon approximation has >4 vertices
        has_round = len(approx) > 6

        rects.append(DetectedRect(
            x_px=x, y_px=y, w_px=bw, h_px=bh,
            has_rounded_corners=has_round,
        ))

    return rects


# ── 2. PIL Color Sampling ────────────────────────────────────────
def sample_colors(image_path: str, rects: list[DetectedRect]) -> None:
    """Sample fill and border colors for each rectangle via PIL."""
    img = Image.open(image_path).convert("RGB")
    px = img.load()
    img_w, img_h = img.size

    for r in rects:
        # Fill: sample 5x5 grid at center, take median
        cx = r.x_px + r.w_px // 2
        cy = r.y_px + r.h_px // 2
        fill_samples = []
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                sx = max(0, min(cx + dx * 3, img_w - 1))
                sy = max(0, min(cy + dy * 3, img_h - 1))
                fill_samples.append(px[sx, sy])
        r.fill_rgb = _median_rgb(fill_samples)

        # Border: sample 4 edges (top, bottom, left, right midpoints, 2px inward)
        border_samples = []
        # Top edge
        for offset in (-5, 0, 5):
            bx = max(0, min(cx + offset, img_w - 1))
            by = max(0, min(r.y_px + 2, img_h - 1))
            border_samples.append(px[bx, by])
        # Bottom edge
        for offset in (-5, 0, 5):
            bx = max(0, min(cx + offset, img_w - 1))
            by = max(0, min(r.y_px + r.h_px - 3, img_h - 1))
            border_samples.append(px[bx, by])
        # Left edge
        for offset in (-5, 0, 5):
            bx = max(0, min(r.x_px + 2, img_w - 1))
            by = max(0, min(cy + offset, img_h - 1))
            border_samples.append(px[bx, by])
        # Right edge
        for offset in (-5, 0, 5):
            bx = max(0, min(r.x_px + r.w_px - 3, img_w - 1))
            by = max(0, min(cy + offset, img_h - 1))
            border_samples.append(px[bx, by])
        r.border_rgb = _median_rgb(border_samples)


def _median_rgb(samples: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    """Median of RGB channel-wise."""
    if not samples:
        return (0, 0, 0)
    rs = sorted(s[0] for s in samples)
    gs = sorted(s[1] for s in samples)
    bs = sorted(s[2] for s in samples)
    mid = len(samples) // 2
    return (rs[mid], gs[mid], bs[mid])


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def is_near_white(rgb: tuple[int, int, int], threshold: int = 230) -> bool:
    return all(c >= threshold for c in rgb)


def is_near_gray(rgb: tuple[int, int, int], threshold: int = 30) -> bool:
    """Check if color is a shade of gray (low saturation)."""
    return max(rgb) - min(rgb) < threshold and max(rgb) < 220


# ── 3. Pixel → EMU Conversion ───────────────────────────────────
def convert_to_emu(rects: list[DetectedRect], img_w: int, img_h: int) -> None:
    """Assign EMU coordinates using uniform aspect-ratio scaling."""
    scale = min(SLIDE_W / img_w, SLIDE_H / img_h)
    off_x = (SLIDE_W - int(img_w * scale)) // 2
    off_y = (SLIDE_H - int(img_h * scale)) // 2

    for r in rects:
        r.x_emu = int(off_x + r.x_px * scale)
        r.y_emu = int(off_y + r.y_px * scale)
        r.cx_emu = int(r.w_px * scale)
        r.cy_emu = int(r.h_px * scale)


# ── 4. Match detected rects to known IR elements ────────────────
def match_to_ir(
    rects: list[DetectedRect],
    ir_elements: list[dict],
    threshold_emu: int = 800_000,
) -> list[tuple[dict, DetectedRect | None, float]]:
    """For each IR element, find the best-matching detected rect.

    Uses combined score: center distance + size similarity penalty.
    Filters candidates by fill type (colored vs empty) to avoid
    white background rects matching colored IR shapes.

    Returns list of (ir_element, matched_rect_or_None, distance).
    """
    # Separate colored and non-colored rects
    colored_rects = [(i, r) for i, r in enumerate(rects)
                     if r.fill_rgb and not is_near_white(r.fill_rgb) and not is_near_gray(r.fill_rgb)]
    empty_rects = [(i, r) for i, r in enumerate(rects)
                   if not r.fill_rgb or is_near_white(r.fill_rgb) or is_near_gray(r.fill_rgb)]

    results = []
    used: set[int] = set()

    for elem in ir_elements:
        if elem.get("kind") in ("connector", "text_box"):
            results.append((elem, None, -1))
            continue

        ecx = elem["x"] + elem["cx"] // 2
        ecy = elem["y"] + elem["cy"] // 2
        e_area = elem["cx"] * elem["cy"]

        # Choose candidate pool based on whether IR element has fill
        has_fill = bool(elem.get("fill")) and not elem.get("no_fill")
        candidates = colored_rects if has_fill else empty_rects

        best_rect = None
        best_score = float("inf")
        best_idx = -1

        for i, r in candidates:
            if i in used:
                continue
            rcx = r.x_emu + r.cx_emu // 2
            rcy = r.y_emu + r.cy_emu // 2
            r_area = r.cx_emu * r.cy_emu

            # Center distance
            center_dist = ((ecx - rcx) ** 2 + (ecy - rcy) ** 2) ** 0.5

            # Size similarity penalty: ratio of area difference
            area_ratio = max(e_area, r_area) / max(min(e_area, r_area), 1)
            size_penalty = (area_ratio - 1.0) * 200_000  # scale factor

            score = center_dist + size_penalty

            if score < best_score:
                best_score = score
                best_rect = r
                best_idx = i

        if best_rect is not None and best_score <= threshold_emu * 3:
            used.add(best_idx)
            results.append((elem, best_rect, best_score))
        else:
            results.append((elem, None, best_score))

    return results


# ── 5. Build measured IR from matches ────────────────────────────
def build_measured_ir(
    matches: list[tuple[dict, DetectedRect | None, float]],
) -> list[dict]:
    """Produce updated IR elements with CV/PIL measured values."""
    measured = []
    for elem, rect, dist in matches:
        e = dict(elem)
        if rect is None:
            e["_cv_matched"] = False
            measured.append(e)
            continue

        e["_cv_matched"] = True
        e["_cv_dist"] = round(dist)

        # Geometry override from CV
        e["x"] = rect.x_emu
        e["y"] = rect.y_emu
        e["cx"] = rect.cx_emu
        e["cy"] = rect.cy_emu

        # Fill color override from PIL
        if rect.fill_rgb and not is_near_white(rect.fill_rgb):
            e["fill"] = rgb_to_hex(rect.fill_rgb)
            e["_fill_rgb_sampled"] = list(rect.fill_rgb)

        # Border color from PIL
        if rect.border_rgb:
            e["_border_rgb_sampled"] = list(rect.border_rgb)
            # Only override if border differs from fill
            if rect.fill_rgb and rect.border_rgb != rect.fill_rgb:
                if not is_near_white(rect.border_rgb):
                    e["line_color"] = rgb_to_hex(rect.border_rgb)

        # Shape type hint from corner detection
        if rect.has_rounded_corners:
            e["_cv_rounded"] = True

        measured.append(e)
    return measured


# ── 6. Diff Report ───────────────────────────────────────────────
def generate_diff_report(
    ir_elements: list[dict],
    measured: list[dict],
) -> str:
    """Produce human-readable diff: hand-estimated vs CV/PIL measured."""
    lines = []
    lines.append("=" * 64)
    lines.append("  CV/PIL MEASUREMENT vs HAND-ESTIMATED IR — DIFF REPORT")
    lines.append("=" * 64)
    lines.append("")

    matched_count = sum(1 for m in measured if m.get("_cv_matched"))
    unmatched = [m["name"] for m in measured if not m.get("_cv_matched") and m.get("kind") not in ("connector", "text_box")]
    connector_count = sum(1 for m in measured if m.get("kind") == "connector")
    textbox_count = sum(1 for m in measured if m.get("kind") == "text_box")

    lines.append(f"Shapes matched by CV:   {matched_count}")
    lines.append(f"Shapes NOT matched:     {len(unmatched)}")
    lines.append(f"Connectors (not CV'd):  {connector_count}")
    lines.append(f"Text boxes (not CV'd):  {textbox_count}")
    lines.append("")

    if unmatched:
        lines.append("[Unmatched shapes]")
        for n in unmatched:
            lines.append(f"  - {n}")
        lines.append("")

    lines.append("[Per-Element Comparison]")
    lines.append(f"{'Name':<25} {'Field':<8} {'Hand-est':>10} {'CV/PIL':>10} {'Delta':>8}")
    lines.append("-" * 64)

    for orig, meas in zip(ir_elements, measured):
        if orig.get("kind") in ("connector", "text_box"):
            continue
        if not meas.get("_cv_matched"):
            lines.append(f"{orig['name']:<25} ** NO CV MATCH **")
            continue

        name = orig["name"]
        for field in ("x", "y", "cx", "cy"):
            ov = orig[field]
            mv = meas[field]
            delta = mv - ov
            flag = " <<<" if abs(delta) > 50_000 else ""
            lines.append(f"{name:<25} {field:<8} {ov:>10} {mv:>10} {delta:>+8}{flag}")

        # Color diff
        orig_fill = (orig.get("fill") or "").upper()
        meas_fill = (meas.get("fill") or "").upper()
        if orig_fill and meas_fill and orig_fill != meas_fill:
            lines.append(f"{name:<25} {'fill':<8} {'#'+orig_fill:>10} {'#'+meas_fill:>10}  COLOR")
        elif meas.get("_fill_rgb_sampled"):
            sampled = rgb_to_hex(tuple(meas["_fill_rgb_sampled"]))
            if orig_fill and orig_fill != sampled:
                lines.append(f"{name:<25} {'fill':<8} {'#'+orig_fill:>10} {'#'+sampled:>10}  COLOR")

        lines.append("")

    lines.append("=" * 64)
    return "\n".join(lines)


# ── 7. Main ──────────────────────────────────────────────────────
def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="CV+PIL precision extraction")
    parser.add_argument("image", help="Source diagram image path")
    parser.add_argument("--ir", help="Current IR JSON to compare against")
    parser.add_argument("--out-ir", help="Output measured IR JSON path")
    parser.add_argument("--out-report", help="Output diff report path")
    parser.add_argument("--debug-image", help="Save debug visualization")
    args = parser.parse_args()

    image_path = str(Path(args.image).expanduser().resolve())
    print(f"[cv-pil] Loading image: {image_path}")

    # Get image dimensions
    pil_img = Image.open(image_path)
    img_w, img_h = pil_img.size
    print(f"[cv-pil] Image size: {img_w} x {img_h} px")

    # Step 1: OpenCV rectangle extraction
    print("[cv-pil] Step 1: OpenCV contour detection...")
    rects = extract_rectangles(image_path)
    print(f"[cv-pil]   Found {len(rects)} candidate rectangles")

    # Step 2: PIL color sampling
    print("[cv-pil] Step 2: PIL color sampling...")
    sample_colors(image_path, rects)
    for r in rects:
        print(f"  [{r.x_px:4d},{r.y_px:4d} {r.w_px:3d}x{r.h_px:3d}] "
              f"fill=#{rgb_to_hex(r.fill_rgb) if r.fill_rgb else '------'} "
              f"border=#{rgb_to_hex(r.border_rgb) if r.border_rgb else '------'} "
              f"round={r.has_rounded_corners}")

    # Step 3: Convert to EMU
    print("[cv-pil] Step 3: Pixel→EMU conversion...")
    convert_to_emu(rects, img_w, img_h)

    # Step 4: Optional debug visualization
    if args.debug_image:
        debug_img = cv2.imread(image_path)
        for r in rects:
            color = (0, 255, 0)
            if r.fill_rgb and not is_near_white(r.fill_rgb):
                color = (r.fill_rgb[2], r.fill_rgb[1], r.fill_rgb[0])  # BGR
            cv2.rectangle(debug_img, (r.x_px, r.y_px),
                          (r.x_px + r.w_px, r.y_px + r.h_px), color, 2)
        cv2.imwrite(args.debug_image, debug_img)
        print(f"[cv-pil] Debug image saved: {args.debug_image}")

    # Step 5: Match against current IR (if provided)
    if args.ir:
        ir_path = Path(args.ir).expanduser().resolve()
        ir_data = json.loads(ir_path.read_text(encoding="utf-8"))
        ir_elements = ir_data["pages"][0]["elements"]

        print(f"[cv-pil] Step 5: Matching {len(rects)} CV rects to {len(ir_elements)} IR elements...")
        matches = match_to_ir(rects, ir_elements)
        measured = build_measured_ir(matches)

        report = generate_diff_report(ir_elements, measured)
        print()
        print(report)

        # Save outputs
        if args.out_report:
            Path(args.out_report).write_text(report, encoding="utf-8")
            print(f"\n[cv-pil] Report saved: {args.out_report}")

        if args.out_ir:
            # Build full IR document with measured values
            measured_ir = dict(ir_data)
            measured_ir["pages"][0]["elements"] = measured
            Path(args.out_ir).write_text(
                json.dumps(measured_ir, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(f"[cv-pil] Measured IR saved: {args.out_ir}")
    else:
        # No IR: just dump detected rects as standalone output
        output = []
        for i, r in enumerate(rects):
            output.append({
                "idx": i,
                "pixel": {"x": r.x_px, "y": r.y_px, "w": r.w_px, "h": r.h_px},
                "emu": {"x": r.x_emu, "y": r.y_emu, "cx": r.cx_emu, "cy": r.cy_emu},
                "fill": rgb_to_hex(r.fill_rgb) if r.fill_rgb else None,
                "border": rgb_to_hex(r.border_rgb) if r.border_rgb else None,
                "rounded": r.has_rounded_corners,
            })
        out_path = args.out_ir or "/tmp/cv_pil_detected.json"
        Path(out_path).write_text(json.dumps(output, indent=2), encoding="utf-8")
        print(f"\n[cv-pil] Detected rects saved: {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
