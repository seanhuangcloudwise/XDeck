"""Measure stage — CV geometry + PIL color calibration for slide_specs.

Takes a source image and an LLM-generated slide_specs JSON, detects
rectangular regions via OpenCV, matches them to spec shapes by proximity,
and overwrites geometry (x, y, cx, cy) and fill color with measured values.

Connector, floating-text, and unmatched shapes pass through unchanged.

CLI usage:
    python measure.py <source_image> <specs.json> [--out-specs <calibrated.json>] [--out-report <report.json>] [--debug-image <debug.png>]
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

# ── Slide constants ──────────────────────────────────────────────
SLIDE_W = 12_192_000
SLIDE_H = 6_858_000


# ── Data structures ──────────────────────────────────────────────
@dataclass
class DetectedRect:
    x_px: int
    y_px: int
    w_px: int
    h_px: int
    fill_rgb: tuple[int, int, int] | None = None
    has_rounded_corners: bool = False
    approx_vertices: int = 0
    x_emu: int = 0
    y_emu: int = 0
    cx_emu: int = 0
    cy_emu: int = 0


# ── CV rectangle extraction ─────────────────────────────────────
def extract_rectangles(
    image_path: str,
    min_area: int = 1500,
    max_area_ratio: float = 0.5,
    approx_epsilon: float = 0.02,
) -> list[DetectedRect]:
    img = cv2.imread(image_path)
    if img is None:
        raise FileNotFoundError(f"Cannot read: {image_path}")

    h, w = img.shape[:2]
    rects: list[DetectedRect] = []
    seen: set[tuple[int, int]] = set()

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask_sat = cv2.inRange(hsv, (0, 50, 50), (180, 255, 255))
    rects += _find_rects(img, mask_sat, min_area, max_area_ratio, approx_epsilon, seen)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 40, 120)
    kernel = np.ones((5, 5), np.uint8)
    dilated = cv2.dilate(edges, kernel, iterations=2)
    eroded = cv2.erode(dilated, kernel, iterations=1)
    rects += _find_rects(img, eroded, min_area, max_area_ratio, approx_epsilon, seen)

    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 15, 4
    )
    rects += _find_rects(img, thresh, min_area, max_area_ratio, approx_epsilon, seen)

    rects.sort(key=lambda r: r.w_px * r.h_px, reverse=True)
    return rects


def _find_rects(
    img: np.ndarray,
    mask: np.ndarray,
    min_area: int,
    max_area_ratio: float,
    approx_epsilon: float,
    seen: set[tuple[int, int]],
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
        extent = area / bbox_area if bbox_area > 0 else 0
        if extent < 0.6:
            continue
        aspect = max(bw, bh) / max(min(bw, bh), 1)
        if aspect > 12:
            continue
        grid = (x + bw // 2) // 20, (y + bh // 2) // 20
        if grid in seen:
            continue
        seen.add(grid)
        rects.append(DetectedRect(
            x_px=x, y_px=y, w_px=bw, h_px=bh,
            has_rounded_corners=len(approx) > 6,
            approx_vertices=len(approx),
        ))
    return rects


# ── PIL color sampling ───────────────────────────────────────────
def sample_colors(image_path: str, rects: list[DetectedRect]) -> None:
    img = Image.open(image_path).convert("RGB")
    px = img.load()
    img_w, img_h = img.size
    for r in rects:
        # Sample across interior and choose dominant bucket color,
        # which is robust against center text/edges contaminating fill color.
        inset_x = max(2, int(r.w_px * 0.12))
        inset_y = max(2, int(r.h_px * 0.18))
        left = r.x_px + inset_x
        right = r.x_px + r.w_px - inset_x
        top = r.y_px + inset_y
        bottom = r.y_px + r.h_px - inset_y
        if right <= left or bottom <= top:
            left, top = r.x_px, r.y_px
            right, bottom = r.x_px + r.w_px, r.y_px + r.h_px

        steps = 9
        samples: list[tuple[int, int, int]] = []
        for ix in range(steps):
            for iy in range(steps):
                fx = ix / max(steps - 1, 1)
                fy = iy / max(steps - 1, 1)
                sx = int(left + (right - left) * fx)
                sy = int(top + (bottom - top) * fy)
                sx = max(0, min(sx, img_w - 1))
                sy = max(0, min(sy, img_h - 1))
                samples.append(px[sx, sy])
        r.fill_rgb = _dominant_rgb(samples)


def _median_rgb(samples: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    if not samples:
        return (0, 0, 0)
    mid = len(samples) // 2
    return (
        sorted(s[0] for s in samples)[mid],
        sorted(s[1] for s in samples)[mid],
        sorted(s[2] for s in samples)[mid],
    )


def _dominant_rgb(samples: list[tuple[int, int, int]], bucket_size: int = 8) -> tuple[int, int, int]:
    if not samples:
        return (0, 0, 0)
    bins: dict[tuple[int, int, int], list[tuple[int, int, int]]] = {}
    for r, g, b in samples:
        key = (r // bucket_size, g // bucket_size, b // bucket_size)
        bins.setdefault(key, []).append((r, g, b))
    dominant = max(bins.values(), key=len)
    n = len(dominant)
    return (
        sum(c[0] for c in dominant) // n,
        sum(c[1] for c in dominant) // n,
        sum(c[2] for c in dominant) // n,
    )


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def _is_near_white(rgb: tuple[int, int, int], threshold: int = 230) -> bool:
    return all(c >= threshold for c in rgb)


# ── Pixel → EMU ─────────────────────────────────────────────────
def convert_to_emu(rects: list[DetectedRect], img_w: int, img_h: int,
                   slide_w: int = SLIDE_W, slide_h: int = SLIDE_H) -> None:
    scale = min(slide_w / img_w, slide_h / img_h)
    off_x = (slide_w - int(img_w * scale)) // 2
    off_y = (slide_h - int(img_h * scale)) // 2
    for r in rects:
        r.x_emu = int(off_x + r.x_px * scale)
        r.y_emu = int(off_y + r.y_px * scale)
        r.cx_emu = int(r.w_px * scale)
        r.cy_emu = int(r.h_px * scale)


# ── Match spec shapes to CV rects ────────────────────────────────
# All PPT-native shape presets that CV bounding-box detection can measure.
# These come directly from current_scope.included in spec.yaml.
# Connectors and floating-text (no_fill+no_line) are excluded — they are
# handled by separate pipeline stages or passed through unchanged.
MEASURABLE_NATIVE_PRESETS: frozenset[str] = frozenset({
    # rectangles and rounded rectangles
    "RECTANGLE", "ROUNDED_RECTANGLE",
    # ellipses and diamonds
    "OVAL", "DIAMOND",
    # block arrows (simple)
    "RIGHT_ARROW", "LEFT_ARROW", "UP_ARROW", "DOWN_ARROW",
    "LEFT_RIGHT_ARROW", "UP_DOWN_ARROW",
    "BENT_ARROW", "U_TURN_ARROW",
    "CURVED_RIGHT_ARROW", "CURVED_LEFT_ARROW",
    "CURVED_UP_ARROW", "CURVED_DOWN_ARROW",
    "STRIPED_RIGHT_ARROW", "NOTCHED_RIGHT_ARROW",
    "CHEVRON", "RIGHT_ARROW_CALLOUT", "CIRCULAR_ARROW",
    # other basic shapes that may appear in architecture diagrams
    "ISOSCELES_TRIANGLE", "RIGHT_TRIANGLE",
    "PARALLELOGRAM", "TRAPEZOID",
    "HEXAGON", "OCTAGON", "PENTAGON",
})

# ── Native-model CV compatibility rules ──────────────────────────
#
# First principle: every PPT native element must be 1:1 restored.
# CV provides structural evidence (vertex count, aspect ratio) that we use
# to VALIDATE that the LLM's preset choice is consistent with what CV sees.
# If CV evidence contradicts the declared preset, the match is rejected —
# we never overwrite geometry/color with a measurement that came from the
# wrong shape class.
#
# Evidence contract per family:
#   RECTANGLE            → 4-sided polygon, sharp corners  (vertices 4-6)
#   ROUNDED_RECTANGLE    → many-sided polygon, soft corners (vertices 7-40)
#   OVAL                 → very high vertex count           (vertices 12-100)
#   DIAMOND              → 4-sided, approx square bbox     (vertices 4-6, aspect ≈1)
#   triangles            → 3-sided polygon                 (vertices 3-5)
#   block arrows         → recognizable notched silhouette (vertices 5-14)
#   left_right/up_down   → bidirectional arrow body        (vertices 8-16)
#   other polygons       → vertex count matches side count ±1
#
# When CV evidence is absent (vertices == 0, e.g. shape too small or blurred)
# the gate passes through — we allow geometry override but note the gap.

# (min_vertices, max_vertices, optional aspect_ratio_range)
_NATIVE_CV_GATE: dict[str, tuple[int, int, tuple[float, float] | None]] = {
    # rectangle family
    # ROUNDED_RECTANGLE uses (4, 60) because CV often reports 4-6 vertices for
    # rounded shapes when the corner radius is small relative to the shape size.
    # The geometry bounding box is the same regardless of corner rounding, so we
    # allow these rects to calibrate ROUNDED_RECTANGLE geometry while the preset
    # itself remains unchanged (measure stage must not alter preset).
    "RECTANGLE":            (4,   7,  None),
    "ROUNDED_RECTANGLE":    (4,  60,  None),
    # ellipse
    "OVAL":                 (12, 200, None),
    # diamond — 4-cornered, bbox roughly square
    "DIAMOND":              (4,   7,  (0.55, 1.82)),
    # triangles
    "ISOSCELES_TRIANGLE":   (3,   5,  None),
    "RIGHT_TRIANGLE":       (3,   5,  None),
    # quadrilateral basic shapes
    "PARALLELOGRAM":        (4,   7,  None),
    "TRAPEZOID":            (4,   7,  None),
    # polygons — vertex count roughly matches side count
    "PENTAGON":             (5,   8,  None),
    "HEXAGON":              (6,  10,  None),
    "OCTAGON":              (8,  12,  None),
    # single-direction block arrows (notched body)
    "RIGHT_ARROW":          (5,  12,  None),
    "LEFT_ARROW":           (5,  12,  None),
    "UP_ARROW":             (5,  12,  None),
    "DOWN_ARROW":           (5,  12,  None),
    # bidirectional block arrows (two notches)
    "LEFT_RIGHT_ARROW":     (8,  16,  None),
    "UP_DOWN_ARROW":        (8,  16,  None),
    # curved / bent arrows
    "BENT_ARROW":           (5,  16,  None),
    "U_TURN_ARROW":         (5,  20,  None),
    "CURVED_RIGHT_ARROW":   (8,  30,  None),
    "CURVED_LEFT_ARROW":    (8,  30,  None),
    "CURVED_UP_ARROW":      (8,  30,  None),
    "CURVED_DOWN_ARROW":    (8,  30,  None),
    "CIRCULAR_ARROW":       (12, 60,  None),
    # other arrow variants
    "STRIPED_RIGHT_ARROW":  (5,  14,  None),
    "NOTCHED_RIGHT_ARROW":  (5,  14,  None),
    "CHEVRON":              (5,  10,  None),
    "RIGHT_ARROW_CALLOUT":  (8,  16,  None),
}


def _shape_is_measurable(shape: dict) -> bool:
    """Return True for any visible, non-connector, non-floating-text native node."""
    if shape.get("shape_type") == "connector":
        return False
    if shape.get("no_fill") and shape.get("no_line"):
        return False  # floating text — invisible to CV
    return shape.get("preset") in MEASURABLE_NATIVE_PRESETS


def _native_model_compatible(shape: dict, rect_geom: dict) -> bool:
    """Enforce native-model compatibility for ALL spec-scoped native presets.

    The 1:1 replication principle means a CV contour can only be used to
    calibrate a spec shape when structural evidence (vertex count, aspect ratio)
    is consistent with the declared PPT-native preset.

    When CV has no structural evidence (vertices == 0) the gate passes through
    so we still get geometry calibration, but the observation is logged as None.
    """
    preset = shape.get("preset")
    gate = _NATIVE_CV_GATE.get(preset)
    if gate is None:
        # Preset not in our gate table — no CV evidence rule defined, allow.
        return True

    vertices = rect_geom.get("approx_vertices", 0)
    if vertices == 0:
        # No contour evidence (shape too small / blurred) — pass through.
        return True

    v_min, v_max, aspect_range = gate

    # Vertex count gate
    if not (v_min <= vertices <= v_max):
        return False

    # Optional aspect-ratio gate (bounding-box width/height)
    if aspect_range is not None:
        cx = rect_geom.get("cx", 1)
        cy = rect_geom.get("cy", 1)
        aspect = cx / max(cy, 1)
        lo, hi = aspect_range
        if not (lo <= aspect <= hi):
            return False

    return True


def _observed_native_family(rect_geom: dict) -> str | None:
    """Return the most likely native shape family from CV vertex count.

    Used for reporting only — does not affect matching or geometry overwrite.
    """
    vertices = rect_geom.get("approx_vertices", 0)
    if vertices == 0:
        return None
    if vertices <= 6:
        return "RECTANGLE"
    if vertices <= 11:
        return "ROUNDED_RECTANGLE_or_BLOCK_ARROW"
    if vertices <= 19:
        return "CURVED_ARROW_or_ROUND_POLYGON"
    return "OVAL_or_CIRCULAR"


def _partition_shape_rows(indexed_shapes: list[tuple[int, dict]]) -> list[list[tuple[int, dict]]]:
    if not indexed_shapes:
        return []
    sorted_shapes = sorted(
        indexed_shapes,
        key=lambda item: item[1]["y"] + item[1]["cy"] / 2,
    )
    heights = sorted(shape["cy"] for _, shape in sorted_shapes)
    median_h = heights[len(heights) // 2]
    split_gap = max(550_000, int(median_h * 1.15))

    rows: list[list[tuple[int, dict]]] = [[sorted_shapes[0]]]
    prev_center = sorted_shapes[0][1]["y"] + sorted_shapes[0][1]["cy"] / 2
    for item in sorted_shapes[1:]:
        center = item[1]["y"] + item[1]["cy"] / 2
        if center - prev_center > split_gap:
            rows.append([item])
        else:
            rows[-1].append(item)
        prev_center = center
    return rows


def _assign_rects_to_rows(shape_rows: list[list[tuple[int, dict]]], rect_geoms: list[dict]) -> list[list[int]]:
    if not shape_rows:
        return []
    row_centers = []
    for row in shape_rows:
        centers = [shape["y"] + shape["cy"] / 2 for _, shape in row]
        row_centers.append(sum(centers) / len(centers))

    assignments: list[list[int]] = [[] for _ in shape_rows]
    for ri, rect in enumerate(rect_geoms):
        rect_center = rect["y"] + rect["cy"] / 2
        row_idx = min(range(len(row_centers)), key=lambda i: abs(rect_center - row_centers[i]))
        assignments[row_idx].append(ri)
    return assignments


def _pair_metrics(shape: dict, rect_geom: dict) -> tuple[float, float, float]:
    ecx = shape["x"] + shape["cx"] / 2
    ecy = shape["y"] + shape["cy"] / 2
    rcx = rect_geom["x"] + rect_geom["cx"] / 2
    rcy = rect_geom["y"] + rect_geom["cy"] / 2
    e_area = shape["cx"] * shape["cy"]
    r_area = rect_geom["cx"] * rect_geom["cy"]
    center_dist = math.hypot(ecx - rcx, ecy - rcy)
    area_ratio = max(e_area, r_area) / max(min(e_area, r_area), 1)
    size_penalty = (area_ratio - 1.0) * 200_000
    score = center_dist + size_penalty
    return score, center_dist, area_ratio


def _is_confident_match(
    shape: dict,
    score: float,
    center_dist: float,
    area_ratio: float,
    threshold_emu: int,
    rg: dict | None = None,
) -> bool:
    """Accept a CV→spec match if score and proximity are within reliable bounds.

    center_limit is generous because:
    - LLM geometry estimates can be 500-900k EMU off from visual position
    - Global normalization introduces residual scale/offset error

    The individual dimension ratio check (cx_ratio, cy_ratio ≤ 2.0) prevents
    the classic failure mode where two shapes have similar area but very different
    aspect ratios (e.g. a wide thin header matching a small square item box).
    """
    expected_diag = math.hypot(shape["cx"], shape["cy"])
    # Allow up to 65% of diagonal offset to handle LLM estimation errors
    center_limit = min(1_200_000, max(300_000, expected_diag * 0.65))

    if not (score <= threshold_emu and center_dist <= center_limit and area_ratio <= 2.2):
        return False

    # Dimension ratio: each axis independently must be within 2x
    if rg is not None:
        cx_ratio = max(shape["cx"], rg["cx"]) / max(min(shape["cx"], rg["cx"]), 1)
        cy_ratio = max(shape["cy"], rg["cy"]) / max(min(shape["cy"], rg["cy"]), 1)
        if cx_ratio > 2.0 or cy_ratio > 2.0:
            return False

    return True


def _global_greedy_match(
    indexed_shapes: list[tuple[int, dict]],
    rect_geoms: list[dict],
) -> tuple[dict[int, int], dict[int, dict]]:
    """One-to-one bipartite matching via greedy score ordering.

    Replaces the row-partitioned DP which failed when many shapes were placed
    in rows that had no assigned CV rects. Global greedy avoids that problem
    while still preventing 1-to-many assignments.

    Pruning gates (center_dist > 2M or area_ratio > 3.5) are intentionally
    generous here — the confidence check in match_and_calibrate filters further.
    """
    candidates: list[tuple[float, int, int, float, float, int]] = []
    for si, shape in indexed_shapes:
        for ri, rg in enumerate(rect_geoms):
            score, center_dist, area_ratio = _pair_metrics(shape, rg)
            if center_dist > 2_000_000 or area_ratio > 3.5:
                continue
            if not _native_model_compatible(shape, rg):
                continue
            candidates.append((score, si, ri, center_dist, area_ratio,
                               rg.get("approx_vertices", 0)))

    candidates.sort()
    used_shapes: set[int] = set()
    used_rects: set[int] = set()
    assignments: dict[int, int] = {}
    diagnostics: dict[int, dict] = {}

    for score, si, ri, center_dist, area_ratio, vertices in candidates:
        if si in used_shapes or ri in used_rects:
            continue
        used_shapes.add(si)
        used_rects.add(ri)
        assignments[si] = ri
        diagnostics[si] = {
            "score": score,
            "center_dist": center_dist,
            "area_ratio": area_ratio,
            "approx_vertices": vertices,
            "cv_native_family": _observed_native_family(rect_geoms[ri]),
        }

    return assignments, diagnostics


def match_and_calibrate(
    specs_data: dict,
    rects: list[DetectedRect],
    threshold_emu: int = 1_500_000,
) -> tuple[dict, dict]:
    """Match CV rects to spec shapes, overwrite geometry + fill.

    Returns (calibrated_specs, report).
    """
    slides = specs_data.get("slides", [])
    report_slides: list[dict] = []
    total_matched = 0
    total_measurable = 0
    total_skipped = 0

    # Global alignment: map CV rectangle cloud into spec content bbox.
    # Exclude extreme aspect-ratio shapes (sidebars, aspect > 6) from both sides
    # so the scale factors (sx, sy) don't get distorted by full-height outliers.
    def _is_content_ar(cx: int, cy: int) -> bool:
        return max(cx, cy) / max(min(cx, cy), 1) < 6

    cv_content = [r for r in rects if _is_content_ar(r.cx_emu, r.cy_emu)]
    if not cv_content:
        cv_content = rects
    cv_min_x = min((r.x_emu for r in cv_content), default=0)
    cv_min_y = min((r.y_emu for r in cv_content), default=0)
    cv_max_x = max((r.x_emu + r.cx_emu for r in cv_content), default=1)
    cv_max_y = max((r.y_emu + r.cy_emu for r in cv_content), default=1)
    cv_w = max(1, cv_max_x - cv_min_x)
    cv_h = max(1, cv_max_y - cv_min_y)

    for si, slide in enumerate(slides):
        shapes = slide.get("shapes", [])
        slide_matches: list[dict] = []

        measurable_shapes = [s for s in shapes if _shape_is_measurable(s)]
        bbox_shapes = [s for s in measurable_shapes if _is_content_ar(s["cx"], s["cy"])]
        if not bbox_shapes:
            bbox_shapes = measurable_shapes
        spec_min_x = min((s["x"] for s in bbox_shapes), default=0)
        spec_min_y = min((s["y"] for s in bbox_shapes), default=0)
        spec_max_x = max((s["x"] + s["cx"] for s in bbox_shapes), default=1)
        spec_max_y = max((s["y"] + s["cy"] for s in bbox_shapes), default=1)
        spec_w = max(1, spec_max_x - spec_min_x)
        spec_h = max(1, spec_max_y - spec_min_y)

        sx = spec_w / cv_w
        sy = spec_h / cv_h
        use_global_norm = 0.5 <= sx <= 2.0 and 0.5 <= sy <= 2.0

        rect_geoms: list[dict] = []
        for r in rects:
            if use_global_norm:
                nx = int(spec_min_x + (r.x_emu - cv_min_x) * sx)
                ny = int(spec_min_y + (r.y_emu - cv_min_y) * sy)
                ncx = int(r.cx_emu * sx)
                ncy = int(r.cy_emu * sy)
            else:
                nx, ny, ncx, ncy = r.x_emu, r.y_emu, r.cx_emu, r.cy_emu
            rect_geoms.append({
                "x": nx,
                "y": ny,
                "cx": ncx,
                "cy": ncy,
                "fill_rgb": r.fill_rgb,
                "has_rounded_corners": r.has_rounded_corners,
                "approx_vertices": r.approx_vertices,
            })

        indexed_measurable = [(ji, shape) for ji, shape in enumerate(shapes)
                               if _shape_is_measurable(shape)]
        optimal_assignments, assignment_diagnostics = _global_greedy_match(
            indexed_measurable, rect_geoms
        )

        for ji, shape in enumerate(shapes):
            if not _shape_is_measurable(shape):
                total_skipped += 1
                slide_matches.append({
                    "name": shape.get("name", f"shapes[{ji}]"),
                    "matched": False,
                    "reason": "not measurable by current native-model CV support",
                })
                continue

            total_measurable += 1
            best_idx = optimal_assignments.get(ji)
            best_metrics = assignment_diagnostics.get(ji, {})
            best_score = best_metrics.get("score", float("inf"))
            best_center_dist = best_metrics.get("center_dist", float("inf"))
            best_area_ratio = best_metrics.get("area_ratio", float("inf"))
            cv_native_family = best_metrics.get("cv_native_family")
            approx_vertices = best_metrics.get("approx_vertices", 0)
            rg_for_check = rect_geoms[best_idx] if best_idx is not None else None
            is_confident = (
                best_idx is not None
                and _is_confident_match(shape, best_score, best_center_dist, best_area_ratio, threshold_emu, rg_for_check)
            )

            if is_confident:
                rg = rect_geoms[best_idx]
                total_matched += 1

                # Record deltas before overwrite
                dx = rg["x"] - shape["x"]
                dy = rg["y"] - shape["y"]
                dcx = rg["cx"] - shape["cx"]
                dcy = rg["cy"] - shape["cy"]
                old_fill = shape.get("fill")
                rgb = rg["fill_rgb"]
                new_fill = _rgb_to_hex(rgb) if rgb and not _is_near_white(rgb) else None

                # Overwrite geometry
                shape["x"] = rg["x"]
                shape["y"] = rg["y"]
                shape["cx"] = rg["cx"]
                shape["cy"] = rg["cy"]

                # Overwrite fill color if measured is meaningful
                if new_fill:
                    shape["fill"] = new_fill

                slide_matches.append({
                    "name": shape.get("name", f"shapes[{ji}]"),
                    "matched": True,
                    "score": round(best_score),
                    "center_dist": round(best_center_dist),
                    "area_ratio": round(best_area_ratio, 3),
                    "delta": {"dx": dx, "dy": dy, "dcx": dcx, "dcy": dcy},
                    "fill_change": {"old": old_fill, "new": new_fill} if new_fill and new_fill != old_fill else None,
                    "cv_evidence": {"approx_vertices": approx_vertices, "cv_native_family": cv_native_family},
                })
            else:
                slide_matches.append({
                    "name": shape.get("name", f"shapes[{ji}]"),
                    "matched": False,
                    "reason": "no confident CV rect found",
                    "best_score": round(best_score) if best_score < float("inf") else None,
                    "best_center_dist": round(best_center_dist) if best_center_dist < float("inf") else None,
                    "best_area_ratio": round(best_area_ratio, 3) if best_area_ratio < float("inf") else None,
                    "cv_evidence": {"approx_vertices": approx_vertices, "cv_native_family": cv_native_family},
                })

        report_slides.append({
            "slide_index": si,
            "global_normalization": {
                "enabled": use_global_norm,
                "sx": round(sx, 4),
                "sy": round(sy, 4),
            },
            "matches": slide_matches,
        })

    report = {
        "total_shapes": sum(len(s.get("shapes", [])) for s in slides),
        "measurable": total_measurable,
        "matched": total_matched,
        "skipped": total_skipped,
        "unmatched": total_measurable - total_matched,
        "slides": report_slides,
    }
    return specs_data, report


# ── CLI ──────────────────────────────────────────────────────────
def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(
        description="Measure stage: calibrate slide_specs with CV/PIL measurements"
    )
    parser.add_argument("image", help="Source diagram image path")
    parser.add_argument("specs", help="slide_specs JSON to calibrate")
    parser.add_argument("--out-specs", help="Output calibrated specs JSON path")
    parser.add_argument("--out-report", help="Output measure report JSON path")
    parser.add_argument("--debug-image", help="Save debug visualization with CV bounding boxes")
    args = parser.parse_args()

    image_path = str(Path(args.image).expanduser().resolve())
    specs_path = Path(args.specs).expanduser().resolve()

    if not Path(image_path).exists():
        print(f"Error: image not found: {image_path}", file=sys.stderr)
        return 1
    if not specs_path.exists():
        print(f"Error: specs not found: {specs_path}", file=sys.stderr)
        return 1

    # Load image dimensions
    pil_img = Image.open(image_path)
    img_w, img_h = pil_img.size
    print(f"[measure] Image: {img_w}x{img_h} px — {image_path}", file=sys.stderr)

    # Load specs
    specs_data = json.loads(specs_path.read_text(encoding="utf-8"))
    slide_w = specs_data.get("slide_width", SLIDE_W)
    slide_h = specs_data.get("slide_height", SLIDE_H)

    # Step 1: CV extraction
    print("[measure] Step 1: OpenCV contour detection...", file=sys.stderr)
    rects = extract_rectangles(image_path)
    print(f"[measure]   Detected {len(rects)} candidate rectangles", file=sys.stderr)

    # Step 2: PIL color sampling
    print("[measure] Step 2: PIL color sampling...", file=sys.stderr)
    sample_colors(image_path, rects)

    # Step 3: Pixel → EMU
    print("[measure] Step 3: Pixel→EMU conversion...", file=sys.stderr)
    convert_to_emu(rects, img_w, img_h, slide_w, slide_h)

    # Step 4: Match and calibrate
    print("[measure] Step 4: Matching and calibrating...", file=sys.stderr)
    calibrated, report = match_and_calibrate(specs_data, rects)
    print(
        f"[measure]   Matched {report['matched']}/{report['measurable']} "
        f"measurable shapes, {report['skipped']} skipped (connectors/floating text)",
        file=sys.stderr,
    )

    # Optional debug image
    if args.debug_image:
        debug_img = cv2.imread(image_path)
        for r in rects:
            color = (0, 255, 0)
            if r.fill_rgb and not _is_near_white(r.fill_rgb):
                color = (r.fill_rgb[2], r.fill_rgb[1], r.fill_rgb[0])
            cv2.rectangle(debug_img, (r.x_px, r.y_px),
                          (r.x_px + r.w_px, r.y_px + r.h_px), color, 2)
        cv2.imwrite(args.debug_image, debug_img)
        print(f"[measure] Debug image saved: {args.debug_image}", file=sys.stderr)

    # Write calibrated specs
    out_specs_path = args.out_specs or str(specs_path)
    Path(out_specs_path).write_text(
        json.dumps(calibrated, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[measure] Calibrated specs → {out_specs_path}", file=sys.stderr)

    # Write report
    if args.out_report:
        Path(args.out_report).write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"[measure] Report → {args.out_report}", file=sys.stderr)

    # Summary to stdout (JSON for pipeline consumption)
    print(json.dumps({
        "matched": report["matched"],
        "measurable": report["measurable"],
        "unmatched": report["unmatched"],
        "skipped": report["skipped"],
        "out_specs": out_specs_path,
    }, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
