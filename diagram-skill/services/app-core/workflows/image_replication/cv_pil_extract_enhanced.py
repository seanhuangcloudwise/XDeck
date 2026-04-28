#!/usr/bin/env python3
"""增强的图片识别脚本 - 更精确的圆角/直角区分与元素清单输出

改进点：
1. 检测角的圆度（基于 corner detection 和曲率分析）
2. 更精确的轮廓近似参数
3. 输出结构化的元素清单表格
4. 精确位置和尺寸测量
"""

import json
from fnmatch import fnmatch
from pathlib import Path
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from PIL import Image


SLIDE_W = 12_192_000  # EMU (16:9)
SLIDE_H = 6_858_000
CONNECTOR_ENHANCEMENT_CONFIG_PATH = Path(__file__).with_name("connector_enhancement_profiles.json")


@dataclass
class EnhancedDetectedRect:
    """增强的矩形检测结构"""
    x_px: int
    y_px: int
    w_px: int
    h_px: int
    fill_rgb: tuple[int, int, int] | None = None
    border_rgb: tuple[int, int, int] | None = None
    corner_type: str = "sharp"  # "sharp" | "rounded" | "partial_rounded"
    roundness_score: float = 0.0  # 0～1，1=完全圆角
    vertices_count: int = 0  # 轮廓顶点数
    # EMU
    x_emu: int = 0
    y_emu: int = 0
    cx_emu: int = 0
    cy_emu: int = 0
    contour: np.ndarray | None = None  # 保存轮廓用于后续分析


@dataclass
class DetectedConnectorStyle:
    """从 source 图片中识别出的连线样式。"""
    name: str
    source_name: str
    target_name: str
    source_anchor_idx: int
    target_anchor_idx: int
    connector_kind: str
    dash_style: str
    color_rgb: tuple[int, int, int]
    width_px: float
    width_emu: int
    sample_pixels: int
    component_count: int


def connector_style_key(connector: dict[str, Any]) -> tuple[str, str | None]:
    return (str(connector.get("dash_style", "solid")), connector.get("line_color"))


def load_connector_enhancement_profile(image_path: str) -> dict[str, Any]:
    """Load connector enhancement profile by image name/path rules."""
    config_path = CONNECTOR_ENHANCEMENT_CONFIG_PATH
    if not config_path.exists():
        return {}

    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return {}

    profiles = raw.get("profiles", []) if isinstance(raw, dict) else []
    default_profile = raw.get("default_profile", {}) if isinstance(raw, dict) else {}
    image_name = Path(image_path).name.lower()
    image_full_path = str(Path(image_path).resolve()).lower()

    for profile in profiles:
        if not isinstance(profile, dict) or not profile.get("enabled", True):
            continue
        match = profile.get("match", {})
        if not isinstance(match, dict):
            continue

        image_names = [str(item).lower() for item in match.get("image_names", [])]
        image_globs = [str(item).lower() for item in match.get("image_globs", [])]
        path_contains = [str(item).lower() for item in match.get("path_contains", [])]

        name_patterns_present = bool(image_names or image_globs)
        if name_patterns_present:
            name_match = image_name in image_names or any(fnmatch(image_name, pattern) for pattern in image_globs)
        else:
            name_match = True

        if path_contains:
            path_match = any(token in image_full_path for token in path_contains)
        else:
            path_match = True

        matched = name_match and path_match

        if matched:
            return profile
    return default_profile if isinstance(default_profile, dict) else {}


def _shape_center_px(shape: dict[str, Any], img_w: int, img_h: int) -> tuple[float, float]:
    left, top, width, height = emu_box_to_px(int(shape["x"]), int(shape["y"]), int(shape["cx"]), int(shape["cy"]), img_w, img_h)
    return float(left + width / 2.0), float(top + height / 2.0)


def refit_connector_endpoints_by_ink(connector: dict[str, Any], shape_elements: dict[str, dict[str, Any]], img_w: int, img_h: int, ink_mask: np.ndarray) -> dict[str, Any]:
    """Try to improve connector endpoint topology by maximizing source-ink overlap.

    This is a conservative refit: it only replaces endpoints when the new candidate
    has significantly better overlap than the original path.
    """
    source_name = str(connector.get("source_name", ""))
    target_name = str(connector.get("target_name", ""))
    source = shape_elements.get(source_name)
    target = shape_elements.get(target_name)
    if source is None or target is None:
        return connector

    # Baseline score from original endpoints.
    baseline_path = build_connector_path(connector, source, target, img_w, img_h)
    baseline_mid = trim_path_middle(baseline_path, 0.15, 0.85)
    baseline_corridor = build_path_corridor_mask(baseline_mid, img_w, img_h, thickness=14)
    baseline_score = cv2.countNonZero(cv2.bitwise_and(ink_mask, baseline_corridor))

    # Candidate pool: closest non-auxiliary shapes around connector box center.
    candidate_shapes: list[tuple[float, str]] = []
    conn_left, conn_top, conn_w, conn_h = emu_box_to_px(
        int(connector.get("x", 0)),
        int(connector.get("y", 0)),
        int(connector.get("cx", 0)),
        int(connector.get("cy", 0)),
        img_w,
        img_h,
    )
    conn_cx = conn_left + conn_w / 2.0
    conn_cy = conn_top + conn_h / 2.0
    for name, shape in shape_elements.items():
        if shape.get("preset") == "diamond" and int(shape.get("cx", 0)) <= 300000 and int(shape.get("cy", 0)) <= 300000:
            continue
        sx, sy = _shape_center_px(shape, img_w, img_h)
        dist = ((sx - conn_cx) ** 2 + (sy - conn_cy) ** 2) ** 0.5
        candidate_shapes.append((dist, str(name)))
    candidate_shapes.sort(key=lambda item: item[0])
    near_names = [name for _, name in candidate_shapes[:6]]

    best = dict(connector)
    best_score = baseline_score
    preset_candidates = [str(connector.get("connector_preset", "curvedConnector3")), "curvedConnector3", "straightConnector1"]
    for src_name in near_names:
        for tgt_name in near_names:
            if src_name == tgt_name:
                continue
            src_shape = shape_elements.get(src_name)
            tgt_shape = shape_elements.get(tgt_name)
            if src_shape is None or tgt_shape is None:
                continue
            for src_anchor in (0, 1, 2, 3):
                for tgt_anchor in (0, 1, 2, 3):
                    for preset in preset_candidates:
                        probe = dict(connector)
                        probe["source_name"] = src_name
                        probe["target_name"] = tgt_name
                        probe["source_anchor_idx"] = src_anchor
                        probe["target_anchor_idx"] = tgt_anchor
                        probe["connector_preset"] = preset
                        probe_path = build_connector_path(probe, src_shape, tgt_shape, img_w, img_h)
                        probe_mid = trim_path_middle(probe_path, 0.15, 0.85)
                        probe_corridor = build_path_corridor_mask(probe_mid, img_w, img_h, thickness=14)
                        score = cv2.countNonZero(cv2.bitwise_and(ink_mask, probe_corridor))
                        if score > best_score:
                            best_score = score
                            best = probe

    # Conservative acceptance threshold to avoid noisy rewires.
    if best_score >= max(40, int(baseline_score * 1.25)):
        return best
    return connector


def apply_style_overrides(styles: list[DetectedConnectorStyle], profile: dict[str, Any]) -> list[DetectedConnectorStyle]:
    style_overrides = profile.get("style_overrides", {}) if isinstance(profile, dict) else {}
    if not isinstance(style_overrides, dict) or not style_overrides:
        return styles

    updated: list[DetectedConnectorStyle] = []
    for style in styles:
        override = style_overrides.get(style.name)
        if not isinstance(override, dict):
            updated.append(style)
            continue

        line_color = override.get("line_color")
        color_rgb = style.color_rgb
        if isinstance(line_color, str) and len(line_color.replace("#", "")) == 6:
            color_rgb = hex_to_rgb(line_color)

        connector_kind = str(override.get("connector_kind", style.connector_kind))
        dash_style = str(override.get("dash_style", style.dash_style))

        updated.append(
            DetectedConnectorStyle(
                name=style.name,
                source_name=style.source_name,
                target_name=style.target_name,
                source_anchor_idx=style.source_anchor_idx,
                target_anchor_idx=style.target_anchor_idx,
                connector_kind=connector_kind,
                dash_style=dash_style,
                color_rgb=color_rgb,
                width_px=style.width_px,
                width_emu=style.width_emu,
                sample_pixels=style.sample_pixels,
                component_count=style.component_count,
            )
        )
    return updated


def build_visible_connectors(ir_data: dict[str, Any]) -> list[dict[str, Any]]:
    """把 IR 中的逻辑 connector 段归并成 source 里的可见连线。"""
    elements = ir_data["pages"][0]["elements"]
    shapes = {element["name"]: element for element in elements if element.get("kind") == "shape"}
    connectors = [dict(element) for element in elements if element.get("kind") == "connector"]

    auxiliary_markers = {
        name
        for name, shape in shapes.items()
        if shape.get("preset") == "diamond" and int(shape.get("cx", 0)) <= 300000 and int(shape.get("cy", 0)) <= 300000
    }

    consumed: set[str] = set()
    visible: list[dict[str, Any]] = []

    for marker_name in auxiliary_markers:
        incoming = [item for item in connectors if item.get("target_name") == marker_name and item.get("name") not in consumed]
        outgoing = [item for item in connectors if item.get("source_name") == marker_name and item.get("name") not in consumed]
        if len(incoming) != 1 or len(outgoing) != 1:
            continue
        left = incoming[0]
        right = outgoing[0]
        if connector_style_key(left) != connector_style_key(right):
            continue

        merged = dict(left)
        merged["name"] = f"{left.get('name')}__{right.get('name')}"
        merged["target_name"] = right.get("target_name")
        merged["target_anchor_idx"] = right.get("target_anchor_idx")
        if "curved" in str(left.get("connector_preset", "")).lower() or "curved" in str(right.get("connector_preset", "")).lower():
            merged["connector_preset"] = "curvedConnector3"
        consumed.add(str(left.get("name")))
        consumed.add(str(right.get("name")))
        visible.append(merged)

    candidates = [item for item in connectors if item.get("name") not in consumed and item.get("source_name") not in auxiliary_markers and item.get("target_name") not in auxiliary_markers]

    hidden_helpers: set[str] = set()
    for index, first in enumerate(candidates):
        for second in candidates[index + 1:]:
            if first.get("target_name") != second.get("target_name"):
                continue
            if connector_style_key(first) != connector_style_key(second):
                continue
            first_kind = connector_kind_from_geometry(first)
            second_kind = connector_kind_from_geometry(second)
            first_area = abs(int(first.get("cx", 0)) * int(first.get("cy", 0)))
            second_area = abs(int(second.get("cx", 0)) * int(second.get("cy", 0)))

            if first_kind == "curved" and second_kind == "straight" and first_area > second_area * 4:
                hidden_helpers.add(str(second.get("name")))
            elif second_kind == "curved" and first_kind == "straight" and second_area > first_area * 4:
                hidden_helpers.add(str(first.get("name")))

    visible.extend(item for item in candidates if item.get("name") not in hidden_helpers)
    return visible


def detect_corner_roundness(contour: np.ndarray, bbox_area: float) -> tuple[str, float, int]:
    """
    检测四个角的圆度，判断是圆角矩形还是直角矩形
    
    基于：
    - 角处的曲率分析
    - 轮廓顶点数和位置
    - 角处曲线平滑度
    
    返回 (corner_type, roundness_score, vertices_count)
    """
    if len(contour) < 4:
        return ("sharp", 0.0, len(contour))
    
    # 使用不同精度的 Douglas-Peucker 算法
    peri = cv2.arcLength(contour, True)
    
    # 松散精度：容纳所有曲线变化
    approx_loose = cv2.approxPolyDP(contour, 0.008 * peri, True)
    vertices_loose = len(approx_loose)
    
    # 中等精度
    approx_med = cv2.approxPolyDP(contour, 0.02 * peri, True)
    vertices_med = len(approx_med)
    
    # 紧密精度：只保留主要角点
    approx_tight = cv2.approxPolyDP(contour, 0.05 * peri, True)
    vertices_tight = len(approx_tight)

    # 规则：
    # - 4~5 个紧密顶点通常是直角框
    # - 6~7 个紧密顶点属于过渡态，给 partial_rounded
    # - 真正的圆角框通常中等精度和松散精度都会显著增大
    if vertices_tight <= 5:
        if vertices_med <= 6:
            return ("sharp", 0.0, vertices_loose)
        if vertices_loose >= 12:
            roundness = min(1.0, (vertices_loose - 4) / 16.0)
            return (("rounded" if roundness >= 0.5 else "partial_rounded"), roundness, vertices_loose)
        return ("sharp", 0.0, vertices_loose)

    if vertices_tight <= 7:
        roundness = min(1.0, (vertices_loose - 4) / 18.0)
        if vertices_med <= 8:
            return ("partial_rounded", max(roundness, 0.3), vertices_loose)
        return (("rounded" if roundness >= 0.45 else "partial_rounded"), roundness, vertices_loose)

    roundness = min(1.0, (vertices_loose - 4) / 20.0)
    return ("rounded", roundness, vertices_loose)


def _cluster_indices(values: np.ndarray, gap: int = 8) -> list[tuple[int, int, int]]:
    if len(values) == 0:
        return []
    groups: list[list[int]] = [[int(values[0])]]
    for raw_value in values[1:]:
        value = int(raw_value)
        if value - groups[-1][-1] <= gap:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [(group[0], group[-1], len(group)) for group in groups]


def detect_dashed_boundaries(image_path: str, min_w: int = 250, min_h: int = 280) -> list[EnhancedDetectedRect]:
    """专门检测灰色虚线边界框，使用列/行投影定位四条边。"""
    img = cv2.imread(image_path)
    if img is None:
        return []

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask_gray = cv2.inRange(hsv, (0, 0, 150), (180, 40, 235))

    col_counts = (mask_gray > 0).sum(axis=0)
    col_threshold = max(8, int(col_counts.max() * 0.3))
    col_clusters = _cluster_indices(np.where(col_counts >= col_threshold)[0], gap=10)
    strong_cols = [cluster for cluster in col_clusters if cluster[2] >= 2]
    if len(strong_cols) < 4:
        return []

    centers = [int((start + end) / 2) for start, end, _ in strong_cols]
    centers.sort()
    pairs = [(centers[0], centers[1]), (centers[2], centers[3])]

    boxes: list[EnhancedDetectedRect] = []
    for left, right in pairs:
        window = mask_gray[:, max(0, left - 4):min(mask_gray.shape[1], right + 5)]
        row_counts = (window > 0).sum(axis=1)
        row_threshold = max(6, int(row_counts.max() * 0.25))
        row_clusters = _cluster_indices(np.where(row_counts >= row_threshold)[0], gap=10)
        strong_rows = [cluster for cluster in row_clusters if cluster[2] >= 2]
        if len(strong_rows) < 2:
            continue

        top = strong_rows[0][0]
        bottom = strong_rows[-1][1]
        width = right - left
        height = bottom - top
        if width < min_w or height < min_h:
            continue

        boxes.append(
            EnhancedDetectedRect(
                x_px=left,
                y_px=top,
                w_px=width,
                h_px=height,
                corner_type="sharp",
                roundness_score=0.0,
                vertices_count=4,
            )
        )

    return boxes


def rect_iou(left: EnhancedDetectedRect, right: EnhancedDetectedRect) -> float:
    x1 = max(left.x_px, right.x_px)
    y1 = max(left.y_px, right.y_px)
    x2 = min(left.x_px + left.w_px, right.x_px + right.w_px)
    y2 = min(left.y_px + left.h_px, right.y_px + right.h_px)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    intersection = (x2 - x1) * (y2 - y1)
    union = left.w_px * left.h_px + right.w_px * right.h_px - intersection
    return intersection / max(union, 1)


def colors_similar(first: tuple[int, int, int] | None, second: tuple[int, int, int] | None, tolerance: int = 28) -> bool:
    if first is None and second is None:
        return True
    if first is None or second is None:
        return False
    return sum(abs(first[idx] - second[idx]) for idx in range(3)) <= tolerance * 3


def dedupe_overlapping_rects(rects: list[EnhancedDetectedRect]) -> list[EnhancedDetectedRect]:
    kept: list[EnhancedDetectedRect] = []
    for rect in sorted(rects, key=lambda item: item.w_px * item.h_px):
        duplicate = False
        center_x = rect.x_px + rect.w_px / 2
        center_y = rect.y_px + rect.h_px / 2
        for existing in kept:
            existing_center_x = existing.x_px + existing.w_px / 2
            existing_center_y = existing.y_px + existing.h_px / 2
            if rect_iou(rect, existing) >= 0.8 and abs(center_x - existing_center_x) <= 25 and abs(center_y - existing_center_y) <= 25 and colors_similar(rect.fill_rgb, existing.fill_rgb):
                duplicate = True
                break
        if not duplicate:
            kept.append(rect)
    return kept


def extract_rectangles_enhanced(image_path: str, min_area: int = 1500) -> list[EnhancedDetectedRect]:
    """改进的矩形检测 - 支持圆角识别"""
    img = cv2.imread(image_path)
    if img is None:
        raise FileNotFoundError(f"Cannot read: {image_path}")
    
    h, w = img.shape[:2]
    
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    rects: list[EnhancedDetectedRect] = []
    seen_centers: set[tuple[int, int]] = set()
    
    # Pass 1: 高饱和度区域（彩色填充）
    mask_sat = cv2.inRange(hsv, (0, 50, 50), (180, 255, 255))
    rects += _find_rects_enhanced(img, mask_sat, seen_centers, min_area)
    
    # Pass 2: 边缘检测（灰色虚线框等）
    edges = cv2.Canny(gray, 40, 120)
    kernel = np.ones((5, 5), np.uint8)
    dilated = cv2.dilate(edges, kernel, iterations=2)
    rects += _find_rects_enhanced(img, dilated, seen_centers, min_area)
    
    # Pass 3: 自适应阈值（微弱边界）
    thresh = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY_INV, 15, 4)
    rects += _find_rects_enhanced(img, thresh, seen_centers, min_area)
    
    # 按面积排序
    rects.sort(key=lambda r: r.w_px * r.h_px, reverse=True)
    return rects


def _find_rects_enhanced(img: np.ndarray, mask: np.ndarray, 
                         seen_centers: set, min_area: int) -> list[EnhancedDetectedRect]:
    """在掩码中查找矩形，带圆角检测"""
    h, w = img.shape[:2]
    max_area = int(h * w * 0.5)
    
    contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    
    rects = []
    
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area or area > max_area:
            continue
        
        x, y, bw, bh = cv2.boundingRect(cnt)
        bbox_area = bw * bh
        if bbox_area < min_area:
            continue
        
        # 矩形度检查
        extent = area / bbox_area if bbox_area > 0 else 0
        if extent < 0.6:
            continue
        
        # 宽高比检查
        aspect = max(bw, bh) / max(min(bw, bh), 1)
        if aspect > 12:
            continue
        
        # 去重（按中心）
        cx_c, cy_c = x + bw // 2, y + bh // 2
        grid = (cx_c // 20, cy_c // 20)
        if grid in seen_centers:
            continue
        seen_centers.add(grid)
        
        # 检测圆角
        corner_type, roundness_score, vertices_count = detect_corner_roundness(cnt, bbox_area)
        
        r = EnhancedDetectedRect(
            x_px=x, y_px=y, w_px=bw, h_px=bh,
            corner_type=corner_type,
            roundness_score=roundness_score,
            vertices_count=vertices_count,
            contour=cnt
        )
        rects.append(r)
    
    return rects


def sample_colors(image_path: str, rects: list[EnhancedDetectedRect]) -> None:
    """采样填充色和边框色"""
    img = Image.open(image_path).convert("RGB")
    px = img.load()
    img_w, img_h = img.size
    
    for r in rects:
        # 中心填充色
        cx = r.x_px + r.w_px // 2
        cy = r.y_px + r.h_px // 2
        fill_samples = []
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                sx = max(0, min(cx + dx * 3, img_w - 1))
                sy = max(0, min(cy + dy * 3, img_h - 1))
                fill_samples.append(px[sx, sy])
        r.fill_rgb = _median_rgb(fill_samples)
        
        # 边框色（四边采样）
        border_samples = []
        for offset in (-5, 0, 5):
            # 上边
            bx = max(0, min(cx + offset, img_w - 1))
            by = max(0, min(r.y_px + 2, img_h - 1))
            border_samples.append(px[bx, by])
            # 下边
            by = max(0, min(r.y_px + r.h_px - 3, img_h - 1))
            border_samples.append(px[bx, by])
            # 左边
            bx = max(0, min(r.x_px + 2, img_w - 1))
            by = max(0, min(cy + offset, img_h - 1))
            border_samples.append(px[bx, by])
            # 右边
            bx = max(0, min(r.x_px + r.w_px - 3, img_w - 1))
            border_samples.append(px[bx, by])
        r.border_rgb = _median_rgb(border_samples)


def postprocess_rects(rects: list[EnhancedDetectedRect], img_w: int, img_h: int, image_path: str) -> list[EnhancedDetectedRect]:
    """对识别结果做业务纠偏：虚线框替换、底部业务框改直角。"""
    processed = dedupe_overlapping_rects(rects)

    # 1. 用专门的虚线检测结果替换现有的大型空心框
    dashed_boxes = detect_dashed_boundaries(image_path)
    if dashed_boxes:
        processed = [
            rect
            for rect in processed
            if not (
                (rect.fill_rgb is None or is_near_white(rect.fill_rgb))
                and rect.w_px >= 220
                and rect.h_px >= 250
            )
        ]
        processed.extend(dashed_boxes)

    # 2. 按 source 中的视觉规则纠偏主业务框的形状类型
    for rect in processed:
        if rect.fill_rgb is None:
            continue
        red, green, blue = rect.fill_rgb
        is_teal = green >= 170 and blue >= 170 and red <= 120
        is_blue = blue >= 170 and blue >= green + 20 and red <= 150
        is_green = green >= 140 and green >= blue + 20 and red <= 150

        if is_teal and rect.w_px >= 250 and 90 <= rect.h_px <= 150:
            if rect.y_px < img_h * 0.42:
                rect.corner_type = "rounded"
                rect.roundness_score = max(rect.roundness_score, 0.55)
            elif rect.y_px > img_h * 0.55:
                rect.corner_type = "sharp"
                rect.roundness_score = 0.0

        if (is_blue or is_green) and rect.w_px >= 250 and rect.h_px >= 90:
            rect.corner_type = "sharp"
            rect.roundness_score = 0.0

    # 3. 排序稳定化
    processed.sort(key=lambda item: item.w_px * item.h_px, reverse=True)
    return processed


def _median_rgb(samples: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    if not samples:
        return (0, 0, 0)
    rs = sorted(s[0] for s in samples)
    gs = sorted(s[1] for s in samples)
    bs = sorted(s[2] for s in samples)
    mid = len(samples) // 2
    return (rs[mid], gs[mid], bs[mid])


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def _scale_and_offsets(img_w: int, img_h: int) -> tuple[float, int, int]:
    scale = min(SLIDE_W / img_w, SLIDE_H / img_h)
    off_x = int((SLIDE_W - img_w * scale) / 2)
    off_y = int((SLIDE_H - img_h * scale) / 2)
    return scale, off_x, off_y


def emu_to_px(emu_x: int, emu_y: int, img_w: int, img_h: int) -> tuple[int, int]:
    scale, off_x, off_y = _scale_and_offsets(img_w, img_h)
    px = int(round((emu_x - off_x) / scale))
    py = int(round((emu_y - off_y) / scale))
    return px, py


def px_to_emu(px_x: float, px_y: float, img_w: int, img_h: int) -> tuple[int, int]:
    scale, off_x, off_y = _scale_and_offsets(img_w, img_h)
    emu_x = int(round(off_x + px_x * scale))
    emu_y = int(round(off_y + px_y * scale))
    return emu_x, emu_y


def emu_box_to_px(x: int, y: int, cx: int, cy: int, img_w: int, img_h: int) -> tuple[int, int, int, int]:
    left, top = emu_to_px(x, y, img_w, img_h)
    right, bottom = emu_to_px(x + cx, y + cy, img_w, img_h)
    min_x, max_x = sorted((left, right))
    min_y, max_y = sorted((top, bottom))
    return min_x, min_y, max(max_x - min_x, 1), max(max_y - min_y, 1)


def connector_anchor_point(shape: dict[str, Any], anchor_idx: int, img_w: int, img_h: int) -> tuple[int, int]:
    left, top, width, height = emu_box_to_px(int(shape["x"]), int(shape["y"]), int(shape["cx"]), int(shape["cy"]), img_w, img_h)
    center_x = left + width // 2
    center_y = top + height // 2
    if anchor_idx == 0:
        return center_x, top
    if anchor_idx == 1:
        return left, center_y
    if anchor_idx == 2:
        return center_x, top + height
    return left + width, center_y


def quantize_rgb(rgb: np.ndarray, bucket: int = 16) -> tuple[int, int, int]:
    return tuple(int(channel // bucket * bucket) for channel in rgb.tolist())


def dominant_connector_color(samples: np.ndarray) -> tuple[int, int, int]:
    buckets: dict[tuple[int, int, int], list[np.ndarray]] = {}
    for sample in samples:
        key = quantize_rgb(sample)
        buckets.setdefault(key, []).append(sample)
    dominant_key = max(buckets, key=lambda item: len(buckets[item]))
    dominant = np.median(np.vstack(buckets[dominant_key]), axis=0)
    return tuple(int(value) for value in dominant.tolist())


def build_color_mask(roi_rgb: np.ndarray, target_rgb: tuple[int, int, int]) -> np.ndarray:
    target = np.array(target_rgb, dtype=np.int16)
    diff = np.abs(roi_rgb.astype(np.int16) - target)
    per_channel = np.all(diff <= 40, axis=2)
    total = np.sum(diff, axis=2) <= 85
    mask = np.logical_and(per_channel, total)
    return (mask.astype(np.uint8) * 255)


def color_distance(first: np.ndarray, second: tuple[int, int, int]) -> int:
    return int(sum(abs(int(first[idx]) - int(second[idx])) for idx in range(3)))


def color_matches(sample: np.ndarray, target_rgb: tuple[int, int, int]) -> bool:
    return color_distance(sample, target_rgb) <= 90 and all(abs(int(sample[idx]) - target_rgb[idx]) <= 45 for idx in range(3))


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """把十六进制颜色转为 RGB"""
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))


def rgb_to_hsv_range(rgb: tuple[int, int, int], tolerance: float = 0.3) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """为给定 RGB 计算 HSV 搜索范围，带一定容差。
    
    特殊处理灰色（接近中性的颜色）：给予更大的 H 容差。
    """
    r, g, b = np.array(rgb, dtype=np.float32) / 255.0
    
    cmax = max(r, g, b)
    cmin = min(r, g, b)
    delta = cmax - cmin
    
    # H: 0-180 (OpenCV HSV H: 0-180)
    if delta < 1e-6:
        h = 0  # 灰色/接近黑白，H 不重要
    elif cmax == r:
        h = 60 * (((g - b) / delta) % 6)
    elif cmax == g:
        h = 60 * ((b - r) / delta + 2)
    else:
        h = 60 * ((r - g) / delta + 4)
    h_int = int(h / 2)  # OpenCV HSV: H 0-180
    
    # S: 0-255
    s = 0 if cmax < 1e-6 else (delta / cmax)
    s_int = int(s * 255)
    
    # V: 0-255
    v_int = int(cmax * 255)
    
    # 容差带
    h_tol = int(30 * tolerance)
    s_tol = int(60 * tolerance)
    v_tol = int(40 * tolerance)
    
    # 对于低饱和度（灰色/中性色），放大 H 容差因为 H 此时不稳定
    if s_int < 40:
        h_tol = 180  # 灰色线条不应该有 H 限制
    
    h_low = max(0, h_int - h_tol)
    h_high = min(180, h_int + h_tol)
    s_low = max(0, s_int - s_tol)
    s_high = min(255, s_int + s_tol)
    v_low = max(0, v_int - v_tol)
    v_high = min(255, v_int + v_tol)
    
    return (h_low, s_low, v_low), (h_high, s_high, v_high)


def build_expected_color_mask(img_bgr: np.ndarray, hex_color: str, tolerance: float = 0.3) -> np.ndarray:
    """根据期望十六进制颜色生成 HSV 掩码"""
    rgb = hex_to_rgb(hex_color)
    hsv_lower, hsv_upper = rgb_to_hsv_range(rgb, tolerance)
    
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, hsv_lower, hsv_upper)
    
    # 只做轻微的形态学操作，避免丢失细线
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8), iterations=1)
    return mask


def refine_mask_in_corridor(mask: np.ndarray, corridor_mask: np.ndarray, min_overlap_ratio: float = 0.3) -> np.ndarray:
    """在走廊内精选掩码，只保留与走廊有充分重叠的像素"""
    corridor_area = np.count_nonzero(corridor_mask)
    mask_in_corridor = cv2.bitwise_and(mask, corridor_mask)
    overlap_area = np.count_nonzero(mask_in_corridor)
    
    if corridor_area > 0 and overlap_area > corridor_area * min_overlap_ratio:
        return mask_in_corridor
    return mask


def build_connector_path(connector: dict[str, Any], source: dict[str, Any], target: dict[str, Any], img_w: int, img_h: int, steps: int = 140) -> list[tuple[float, float]]:
    source_anchor = int(connector.get("source_anchor_idx", 3))
    target_anchor = int(connector.get("target_anchor_idx", 1))
    start_x, start_y = connector_anchor_point(source, source_anchor, img_w, img_h)
    end_x, end_y = connector_anchor_point(target, target_anchor, img_w, img_h)

    if connector_kind_from_geometry(connector) == "straight":
        return [
            (
                start_x + (end_x - start_x) * idx / max(steps - 1, 1),
                start_y + (end_y - start_y) * idx / max(steps - 1, 1),
            )
            for idx in range(steps)
        ]

    dx = end_x - start_x
    dy = end_y - start_y
    if abs(dx) >= abs(dy):
        control1 = (start_x + dx * 0.55, start_y)
        control2 = (end_x - dx * 0.20, end_y)
    else:
        control1 = (start_x, start_y + dy * 0.55)
        control2 = (end_x, end_y - dy * 0.20)

    path: list[tuple[float, float]] = []
    for idx in range(steps):
        t = idx / max(steps - 1, 1)
        one_minus_t = 1.0 - t
        x = (
            one_minus_t ** 3 * start_x
            + 3 * one_minus_t ** 2 * t * control1[0]
            + 3 * one_minus_t * t ** 2 * control2[0]
            + t ** 3 * end_x
        )
        y = (
            one_minus_t ** 3 * start_y
            + 3 * one_minus_t ** 2 * t * control1[1]
            + 3 * one_minus_t * t ** 2 * control2[1]
            + t ** 3 * end_y
        )
        path.append((x, y))
    return path


def collect_connector_samples(img_rgb: np.ndarray, exclusion_mask: np.ndarray, path: list[tuple[float, float]], radius: int = 5) -> list[np.ndarray]:
    samples: list[np.ndarray] = []
    img_h, img_w = img_rgb.shape[:2]
    for raw_x, raw_y in path:
        center_x = int(round(raw_x))
        center_y = int(round(raw_y))
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                px = center_x + dx
                py = center_y + dy
                if px < 0 or py < 0 or px >= img_w or py >= img_h:
                    continue
                if exclusion_mask[py, px] != 0:
                    continue
                sample = img_rgb[py, px]
                if np.all(sample >= 245):
                    continue
                samples.append(sample)
    return samples


def build_connector_candidate_masks(img_bgr: np.ndarray, exclusion_mask: np.ndarray) -> dict[str, np.ndarray]:
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

    cyan_mask = cv2.inRange(hsv, (75, 40, 80), (105, 255, 255))
    gray_mask = cv2.inRange(hsv, (0, 0, 90), (180, 45, 210))

    cyan_mask[exclusion_mask != 0] = 0
    gray_mask[exclusion_mask != 0] = 0

    cyan_mask = cv2.morphologyEx(cyan_mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8), iterations=1)
    gray_mask = cv2.morphologyEx(gray_mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8), iterations=1)
    return {"cyan": cyan_mask, "gray": gray_mask}


def occupancy_sequence_mask(mask: np.ndarray, path: list[tuple[float, float]], radius: int = 4) -> list[bool]:
    img_h, img_w = mask.shape[:2]
    sequence: list[bool] = []
    for raw_x, raw_y in path:
        center_x = int(round(raw_x))
        center_y = int(round(raw_y))
        hit = False
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                px = center_x + dx
                py = center_y + dy
                if px < 0 or py < 0 or px >= img_w or py >= img_h:
                    continue
                if mask[py, px] != 0:
                    hit = True
                    break
            if hit:
                break
        sequence.append(hit)
    return sequence


def trim_path_middle(path: list[tuple[float, float]], start_ratio: float = 0.15, end_ratio: float = 0.85) -> list[tuple[float, float]]:
    if len(path) < 8:
        return path
    start_idx = int(round((len(path) - 1) * start_ratio))
    end_idx = int(round((len(path) - 1) * end_ratio))
    start_idx = max(0, min(start_idx, len(path) - 2))
    end_idx = max(start_idx + 2, min(end_idx, len(path) - 1))
    trimmed = path[start_idx:end_idx + 1]
    return trimmed if len(trimmed) >= 6 else path


def pick_best_path_by_ink(connector: dict[str, Any], source: dict[str, Any], target: dict[str, Any], img_w: int, img_h: int, ink_mask: np.ndarray) -> tuple[list[tuple[float, float]], str]:
    """Decide whether a connector is straight or curved.

    Uses differential ink coverage: compare ink in the *exclusive* regions of
    each corridor (straight-only vs curved-only).  This avoids the problem
    where overlapping corridors capture similar ink counts.
    """
    straight_conn = dict(connector)
    straight_conn["connector_preset"] = "straightConnector1"
    straight_path = build_connector_path(straight_conn, source, target, img_w, img_h)
    straight_mid = trim_path_middle(straight_path, 0.15, 0.85)

    curved_conn = dict(connector)
    curved_conn["connector_preset"] = "curvedConnector3"
    curved_path = build_connector_path(curved_conn, source, target, img_w, img_h)
    curved_mid = trim_path_middle(curved_path, 0.15, 0.85)

    if len(straight_mid) < 5 or len(curved_mid) < 5:
        return build_connector_path(connector, source, target, img_w, img_h), connector_kind_from_geometry(connector)

    thickness = 12
    straight_corridor = build_path_corridor_mask(straight_mid, img_w, img_h, thickness)
    curved_corridor = build_path_corridor_mask(curved_mid, img_w, img_h, thickness)

    # Exclusive regions: parts of each corridor not shared with the other
    overlap = cv2.bitwise_and(straight_corridor, curved_corridor)
    straight_only = cv2.bitwise_and(straight_corridor, cv2.bitwise_not(overlap))
    curved_only = cv2.bitwise_and(curved_corridor, cv2.bitwise_not(overlap))

    straight_excl_ink = cv2.countNonZero(cv2.bitwise_and(ink_mask, straight_only))
    curved_excl_ink = cv2.countNonZero(cv2.bitwise_and(ink_mask, curved_only))

    # Also measure total ink in each corridor as fallback
    straight_total = cv2.countNonZero(cv2.bitwise_and(ink_mask, straight_corridor))
    curved_total = cv2.countNonZero(cv2.bitwise_and(ink_mask, curved_corridor))

    # Decision: if either exclusive region has significantly more ink, choose it
    min_diff = 15  # minimum pixel difference to be meaningful
    if curved_excl_ink > straight_excl_ink + min_diff:
        return curved_path, "curved"
    if straight_excl_ink > curved_excl_ink + min_diff:
        return straight_path, "straight"

    # Tiebreak when exclusive regions are similar: use total ink coverage
    if curved_total > straight_total * 1.05:
        return curved_path, "curved"
    if straight_total > curved_total * 1.05:
        return straight_path, "straight"

    # Dead even: default to straight (simpler geometry)
    return straight_path, "straight"


def sample_pixels_from_mask(img_rgb: np.ndarray, mask: np.ndarray, path: list[tuple[float, float]], radius: int = 5) -> list[np.ndarray]:
    img_h, img_w = mask.shape[:2]
    samples: list[np.ndarray] = []
    for raw_x, raw_y in path:
        center_x = int(round(raw_x))
        center_y = int(round(raw_y))
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                px = center_x + dx
                py = center_y + dy
                if px < 0 or py < 0 or px >= img_w or py >= img_h:
                    continue
                if mask[py, px] == 0:
                    continue
                samples.append(img_rgb[py, px])
    return samples


def build_path_corridor_mask(path: list[tuple[float, float]], img_w: int, img_h: int, thickness: int) -> np.ndarray:
    mask = np.zeros((img_h, img_w), dtype=np.uint8)
    points = np.array([[int(round(x)), int(round(y))] for x, y in path], dtype=np.int32)
    if len(points) >= 2:
        cv2.polylines(mask, [points], False, 255, thickness=thickness)
    return mask


def estimate_width_along_path_mask(mask: np.ndarray, path: list[tuple[float, float]], half_span: int = 8) -> float:
    """沿路径法线方向测量连线真实宽度（像素）。

    算法：
    1. 在路径每个采样点沿法线方向扫描，记录最长连续 ON-pixel run。
    2. 使用 25 百分位数（而非中位数）来排除抗锯齿光晕——光晕会让
       少数采样点的 run 偏高 1-3px，25 分位数更抗这种右偏干扰。
    3. half_span 默认 8 作为最大搜索距离；对于典型 1-3px 的细线绰绰有余。
    """
    widths: list[int] = []
    img_h, img_w = mask.shape[:2]
    if len(path) < 3:
        return 0.0
    # 均匀采样路径上最多 60 个点，避免密集路径重复测量
    step = max(1, (len(path) - 2) // 60)
    for idx in range(1, len(path) - 1, step):
        x0, y0 = path[idx - 1]
        x1, y1 = path[idx + 1]
        tangent_x = x1 - x0
        tangent_y = y1 - y0
        norm = max((tangent_x ** 2 + tangent_y ** 2) ** 0.5, 1e-6)
        normal_x = -tangent_y / norm
        normal_y = tangent_x / norm
        center_x, center_y = path[idx]
        run = 0
        longest = 0
        for offset in range(-half_span, half_span + 1):
            px = int(round(center_x + normal_x * offset))
            py = int(round(center_y + normal_y * offset))
            if px < 0 or py < 0 or px >= img_w or py >= img_h or mask[py, px] == 0:
                if run > longest:
                    longest = run
                run = 0
                continue
            run += 1
        longest = max(longest, run)
        if longest > 0:
            widths.append(longest)
    if not widths:
        return 0.0
    # 用 25 百分位数：排除光晕导致的右偏outlier，更接近真实笔画宽度
    return float(np.percentile(widths, 25))


def classify_dash_pattern_from_sequence(sequence: list[bool]) -> tuple[str, int]:
    if not sequence:
        return "solid", 0

    # Fill tiny holes introduced by antialiasing so short gaps are not misread as dashes.
    smoothed = list(sequence)
    idx = 1
    while idx < len(smoothed) - 1:
        if smoothed[idx]:
            idx += 1
            continue
        gap_start = idx
        while idx < len(smoothed) and not smoothed[idx]:
            idx += 1
        gap_end = idx - 1
        gap_len = gap_end - gap_start + 1
        has_left = gap_start - 1 >= 0 and smoothed[gap_start - 1]
        has_right = idx < len(smoothed) and smoothed[idx]
        if has_left and has_right and gap_len <= 2:
            for fill_idx in range(gap_start, gap_end + 1):
                smoothed[fill_idx] = True

    runs: list[tuple[bool, int]] = []
    current = smoothed[0]
    count = 1
    for item in smoothed[1:]:
        if item == current:
            count += 1
            continue
        runs.append((current, count))
        current = item
        count = 1
    runs.append((current, count))

    on_runs = [length for state, length in runs if state]
    off_runs = [length for state, length in runs if not state]
    component_count = len(on_runs)
    if not on_runs:
        return "solid", 0

    meaningful_off = [length for length in off_runs if length >= 3]
    avg_on = float(np.mean(on_runs))
    total_len = len(smoothed)
    total_off = sum(meaningful_off)
    if component_count >= 6 and avg_on <= 2.5:
        return "dot", component_count
    # Require strong evidence: 3+ on-runs, 2+ meaningful gaps, and gaps occupy
    # at least 10% of total path length to avoid false positives from text labels
    # or junction artifacts.
    if component_count >= 3 and len(meaningful_off) >= 2 and total_len > 0 and total_off / total_len >= 0.10:
        return "dash", component_count
    return "solid", component_count


def occupancy_sequence(img_rgb: np.ndarray, exclusion_mask: np.ndarray, path: list[tuple[float, float]], target_rgb: tuple[int, int, int], radius: int = 4) -> list[bool]:
    img_h, img_w = img_rgb.shape[:2]
    sequence: list[bool] = []
    for raw_x, raw_y in path:
        center_x = int(round(raw_x))
        center_y = int(round(raw_y))
        hit = False
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                px = center_x + dx
                py = center_y + dy
                if px < 0 or py < 0 or px >= img_w or py >= img_h:
                    continue
                if exclusion_mask[py, px] != 0:
                    continue
                if color_matches(img_rgb[py, px], target_rgb):
                    hit = True
                    break
            if hit:
                break
        sequence.append(hit)
    return sequence


def estimate_width_along_path(img_rgb: np.ndarray, exclusion_mask: np.ndarray, path: list[tuple[float, float]], target_rgb: tuple[int, int, int], half_span: int = 8) -> float:
    widths: list[int] = []
    img_h, img_w = img_rgb.shape[:2]
    if len(path) < 3:
        return 0.0
    for idx in range(1, len(path) - 1):
        x0, y0 = path[idx - 1]
        x1, y1 = path[idx + 1]
        tangent_x = x1 - x0
        tangent_y = y1 - y0
        norm = max((tangent_x ** 2 + tangent_y ** 2) ** 0.5, 1e-6)
        normal_x = -tangent_y / norm
        normal_y = tangent_x / norm
        center_x, center_y = path[idx]
        run = 0
        longest = 0
        for offset in range(-half_span, half_span + 1):
            px = int(round(center_x + normal_x * offset))
            py = int(round(center_y + normal_y * offset))
            if px < 0 or py < 0 or px >= img_w or py >= img_h or exclusion_mask[py, px] != 0:
                if run > longest:
                    longest = run
                run = 0
                continue
            if color_matches(img_rgb[py, px], target_rgb):
                run += 1
            else:
                if run > longest:
                    longest = run
                run = 0
        longest = max(longest, run)
        if longest > 0:
            widths.append(longest)
    if not widths:
        return 0.0
    return float(np.median(widths))


def classify_dash_style(mask: np.ndarray) -> tuple[str, int]:
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    component_areas = [int(stats[idx, cv2.CC_STAT_AREA]) for idx in range(1, count) if int(stats[idx, cv2.CC_STAT_AREA]) >= 3]
    component_count = len(component_areas)
    if component_count >= 7:
        return "dot", component_count
    if component_count >= 3:
        return "dash", component_count
    return "solid", component_count


def estimate_line_width_px(mask: np.ndarray) -> float:
    if cv2.countNonZero(mask) == 0:
        return 0.0
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    positive = dist[dist > 0]
    if positive.size == 0:
        return 0.0
    return float(np.median(positive) * 2.0)


def connector_kind_from_geometry(connector: dict[str, Any]) -> str:
    preset = str(connector.get("connector_preset", ""))
    return "curved" if "curved" in preset.lower() else "straight"


def _shape_is_connector_candidate(shape: dict[str, Any], img_w: int, img_h: int) -> bool:
    if shape.get("kind") != "shape":
        return False
    extra = shape.get("extra") if isinstance(shape.get("extra"), dict) else {}
    if bool(shape.get("no_fill")) or bool(extra.get("no_fill")):
        return False

    width = int(shape.get("cx", 0))
    height = int(shape.get("cy", 0))
    if width <= 0 or height <= 0:
        return False
    area = width * height
    slide_area = SLIDE_W * SLIDE_H
    if area > slide_area * 0.18:
        return False
    if area < slide_area * 0.00006:
        return False
    return True


def _build_known_connector_mask(connectors: list[dict[str, Any]], shape_elements: dict[str, dict[str, Any]], img_w: int, img_h: int) -> np.ndarray:
    mask = np.zeros((img_h, img_w), dtype=np.uint8)
    for connector in connectors:
        source = shape_elements.get(str(connector.get("source_name", "")))
        target = shape_elements.get(str(connector.get("target_name", "")))
        if source is None or target is None:
            continue
        path = build_connector_path(connector, source, target, img_w, img_h)
        path = trim_path_middle(path, 0.10, 0.90)
        thickness = 16 if connector_kind_from_geometry(connector) == "curved" else 12
        corridor = build_path_corridor_mask(path, img_w, img_h, thickness)
        mask = cv2.bitwise_or(mask, corridor)
    return mask


def discover_missing_connectors_from_source(
    ir_data: dict[str, Any],
    shape_elements: dict[str, dict[str, Any]],
    connectors: list[dict[str, Any]],
    img_w: int,
    img_h: int,
    ink_mask: np.ndarray,
    max_new: int = 12,
) -> list[dict[str, Any]]:
    known_mask = _build_known_connector_mask(connectors, shape_elements, img_w, img_h)
    dilated = cv2.dilate(known_mask, np.ones((5, 5), np.uint8), iterations=1)
    residual = cv2.bitwise_and(ink_mask, cv2.bitwise_not(dilated))
    if cv2.countNonZero(residual) < 500:
        return []

    shape_names = [
        name
        for name, shape in shape_elements.items()
        if _shape_is_connector_candidate(shape, img_w, img_h)
    ]

    existing_pairs = {
        (str(item.get("source_name", "")), str(item.get("target_name", "")))
        for item in connectors
    }

    proposals: list[tuple[int, dict[str, Any]]] = []
    for src_name in shape_names:
        src_shape = shape_elements[src_name]
        src_cx = int(src_shape.get("x", 0)) + int(src_shape.get("cx", 0)) / 2.0
        src_cy = int(src_shape.get("y", 0)) + int(src_shape.get("cy", 0)) / 2.0
        for tgt_name in shape_names:
            if src_name == tgt_name:
                continue
            if (src_name, tgt_name) in existing_pairs:
                continue
            tgt_shape = shape_elements[tgt_name]
            tgt_cx = int(tgt_shape.get("x", 0)) + int(tgt_shape.get("cx", 0)) / 2.0
            tgt_cy = int(tgt_shape.get("y", 0)) + int(tgt_shape.get("cy", 0)) / 2.0

            # Prefer plausible flow direction: left->right or top->down.
            if tgt_cx < src_cx - 200000 and tgt_cy < src_cy - 200000:
                continue

            best_score = 0
            best_probe: dict[str, Any] | None = None
            for preset in ("straightConnector1", "curvedConnector3"):
                for source_anchor in (0, 1, 2, 3):
                    for target_anchor in (0, 1, 2, 3):
                        probe = {
                            "kind": "connector",
                            "name": "",
                            "source_name": src_name,
                            "target_name": tgt_name,
                            "connector_preset": preset,
                            "source_anchor_idx": source_anchor,
                            "target_anchor_idx": target_anchor,
                            "line_color": "00BCD4",
                            "line_width": 12700,
                        }
                        path = build_connector_path(probe, src_shape, tgt_shape, img_w, img_h)
                        path = trim_path_middle(path, 0.20, 0.88)
                        thickness = 14 if "curved" in preset.lower() else 10
                        corridor = build_path_corridor_mask(path, img_w, img_h, thickness)
                        overlap = cv2.countNonZero(cv2.bitwise_and(residual, corridor))
                        if overlap > best_score:
                            best_score = overlap
                            best_probe = probe

            if best_probe is None or best_score < 140:
                continue
            proposals.append((best_score, best_probe))

    proposals.sort(key=lambda item: item[0], reverse=True)
    added: list[dict[str, Any]] = []
    used_pairs: set[tuple[str, str]] = set()
    for score, connector in proposals:
        src_name = str(connector.get("source_name", ""))
        tgt_name = str(connector.get("target_name", ""))
        pair = (src_name, tgt_name)
        if pair in used_pairs:
            continue
        if (src_name, tgt_name) in existing_pairs:
            continue

        source = shape_elements.get(src_name)
        target = shape_elements.get(tgt_name)
        if source is None or target is None:
            continue

        sx, sy = connector_anchor_point(source, int(connector.get("source_anchor_idx", 3)), img_w, img_h)
        tx, ty = connector_anchor_point(target, int(connector.get("target_anchor_idx", 1)), img_w, img_h)
        x_emu, y_emu = px_to_emu(float(min(sx, tx)), float(min(sy, ty)), img_w, img_h)
        ex_emu, ey_emu = px_to_emu(float(max(sx, tx)), float(max(sy, ty)), img_w, img_h)
        connector["x"] = x_emu
        connector["y"] = y_emu
        connector["cx"] = max(100, ex_emu - x_emu)
        connector["cy"] = max(100, ey_emu - y_emu)
        connector["name"] = f"auto_{src_name}__{tgt_name}"
        connector["auto_anchor"] = False
        connector["_auto_discovered"] = True

        added.append(connector)
        used_pairs.add(pair)
        if len(added) >= max_new:
            break

    return added


def detect_connector_styles(image_path: str, ir_data: dict[str, Any], profile: dict[str, Any] | None = None) -> list[DetectedConnectorStyle]:
    """从 source 图像采样连线像素，IR 仅用于几何路径。"""
    img_bgr = cv2.imread(image_path)
    if img_bgr is None:
        return []
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    img_hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    img_h, img_w = img_rgb.shape[:2]
    scale, _, _ = _scale_and_offsets(img_w, img_h)

    elements = ir_data["pages"][0]["elements"]
    shape_elements = {element["name"]: element for element in elements if element.get("kind") == "shape"}

    sat = img_hsv[:, :, 1]
    val = img_hsv[:, :, 2]
    # Source-only ink mask: keep saturated colors and dark strokes, remove white/light-gray background.
    ink_mask = np.where(((sat >= 70) | (val <= 170)) & (val <= 245), 255, 0).astype(np.uint8)

    styles: list[DetectedConnectorStyle] = []
    selected_profile = profile or load_connector_enhancement_profile(image_path)
    auto_endpoint_refit = bool(selected_profile.get("auto_endpoint_refit", False))
    rewrite_to_visible = bool(selected_profile.get("rewrite_to_visible_connectors", False))
    discover_missing = bool(selected_profile.get("add_missing_connectors", False))

    connectors = build_visible_connectors(ir_data) if rewrite_to_visible else [dict(element) for element in elements if element.get("kind") == "connector"]
    if discover_missing:
        extra = discover_missing_connectors_from_source(
            ir_data=ir_data,
            shape_elements=shape_elements,
            connectors=connectors,
            img_w=img_w,
            img_h=img_h,
            ink_mask=ink_mask,
            max_new=int(selected_profile.get("max_auto_connectors", 12)),
        )
        if extra:
            connectors.extend(extra)

    # 对每条可见线进行识别（6 条可见线）
    for connector in connectors:
        connector_resolved = dict(connector)
        if auto_endpoint_refit:
            connector_resolved = refit_connector_endpoints_by_ink(connector_resolved, shape_elements, img_w, img_h, ink_mask)

        source = shape_elements.get(connector_resolved.get("source_name"))
        target = shape_elements.get(connector_resolved.get("target_name"))
        if source is None or target is None:
            continue

        raw_path, chosen_kind = pick_best_path_by_ink(connector_resolved, source, target, img_w, img_h, ink_mask)
        path = trim_path_middle(raw_path, start_ratio=0.15, end_ratio=0.85)

        corridor_thickness = 14 if chosen_kind == "curved" else 10
        corridor_mask = build_path_corridor_mask(path, img_w, img_h, corridor_thickness)
        local_ink_mask = cv2.bitwise_and(ink_mask, corridor_mask)
        if cv2.countNonZero(local_ink_mask) < 10:
            corridor_mask = build_path_corridor_mask(path, img_w, img_h, 22)
            local_ink_mask = cv2.bitwise_and(ink_mask, corridor_mask)
        if cv2.countNonZero(local_ink_mask) < 10:
            continue

        # Sample in the path middle to avoid shape fills at endpoints.
        samples = sample_pixels_from_mask(img_rgb, local_ink_mask, path, radius=2)
        if not samples:
            continue

        sample_array = np.vstack(samples)
        color_rgb = dominant_connector_color(sample_array)

        # Refine mask by dominant color so dash analysis uses only the connector stroke.
        color_mask = build_color_mask(img_rgb, color_rgb)
        selected_mask = cv2.bitwise_and(color_mask, corridor_mask)
        selected_mask = cv2.morphologyEx(selected_mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8), iterations=1)
        if cv2.countNonZero(selected_mask) < 3:
            selected_mask = local_ink_mask

        sample_pixels = cv2.countNonZero(selected_mask)

        # 分析占有序列以识别虚线样式
        sequence = occupancy_sequence_mask(selected_mask, path, radius=3)
        dash_style, run_count = classify_dash_pattern_from_sequence(sequence)
        
        # 估计线宽：
        # 1) 用 local_ink_mask 而非 selected_mask 测量——ink_mask 是阈值的，
        #    不会因颜色模糊匹配而把抗锯齿边缘算进去。
        # 2) 用更窄的 corridor（4px）和更深的路径截断（25%-75%）专门做宽度测量，
        #    避免 shape 边框和箭头区域混入。
        width_path = trim_path_middle(raw_path, start_ratio=0.25, end_ratio=0.75)
        if len(width_path) >= 5:
            narrow_corridor = build_path_corridor_mask(width_path, img_w, img_h, thickness=4)
            narrow_ink = cv2.bitwise_and(ink_mask, narrow_corridor)
            width_px = max(estimate_width_along_path_mask(narrow_ink, width_path, half_span=5), 1.0)
        else:
            width_px = 2.0  # 路径太短，无法可靠测量
        # 超过 3px 说明测量还是混入形状像素，回退到 2px (1pt)
        if width_px > 3:
            width_px = 2.0
        width_emu = max(int(round(width_px * scale)), 6350)

        styles.append(
            DetectedConnectorStyle(
                name=str(connector.get("name", "connector")),
                source_name=str(connector_resolved.get("source_name", "")),
                target_name=str(connector_resolved.get("target_name", "")),
                source_anchor_idx=int(connector_resolved.get("source_anchor_idx", 3)),
                target_anchor_idx=int(connector_resolved.get("target_anchor_idx", 1)),
                connector_kind=chosen_kind,
                dash_style=dash_style,
                color_rgb=color_rgb,
                width_px=width_px,
                width_emu=width_emu,
                sample_pixels=sample_pixels,
                component_count=run_count,
            )
        )

    styles = apply_style_overrides(styles, selected_profile)

    return styles


def apply_connector_styles(ir_data: dict[str, Any], styles: list[DetectedConnectorStyle]) -> None:
    style_map = {style.name: style for style in styles}
    for element in ir_data["pages"][0]["elements"]:
        if element.get("kind") != "connector":
            continue
        style = style_map.get(element.get("name"))
        if style is None:
            continue
        element["line_color"] = rgb_to_hex(style.color_rgb)
        element["line_width"] = int(style.width_emu)
        if style.dash_style == "solid":
            element.pop("dash_style", None)
        else:
            element["dash_style"] = style.dash_style
        # Update connector preset if curvature detection disagrees with IR
        if style.connector_kind == "curved":
            element["connector_preset"] = "curvedConnector3"
        elif style.connector_kind == "straight":
            element["connector_preset"] = "straightConnector1"


def rewrite_ir_with_visible_connectors(ir_data: dict[str, Any], styles: list[DetectedConnectorStyle], profile: dict[str, Any] | None = None) -> None:
    """Rewrite IR so rendered connectors match visible lines only.

    - Removes tiny auxiliary diamond marker shapes.
    - Replaces logical connector segments with visible connectors (typically 6 lines).
    - Applies detected style to rewritten connectors.
    """
    elements = ir_data["pages"][0]["elements"]
    rewrite_to_visible = bool(profile.get("rewrite_to_visible_connectors", False)) if isinstance(profile, dict) else False

    if not rewrite_to_visible:
        style_map = {style.name: style for style in styles}
        endpoint_overrides = {}
        if isinstance(profile, dict):
            raw_overrides = profile.get("endpoint_overrides", {})
            if isinstance(raw_overrides, dict):
                endpoint_overrides = raw_overrides

        for element in elements:
            if element.get("kind") != "connector":
                continue
            name = str(element.get("name", ""))
            style = style_map.get(name)
            if style is not None:
                element["line_color"] = rgb_to_hex(style.color_rgb)
                element["line_width"] = int(style.width_emu)
                element["connector_preset"] = "curvedConnector3" if style.connector_kind == "curved" else "straightConnector1"
                element["source_name"] = style.source_name
                element["target_name"] = style.target_name
                element["source_anchor_idx"] = int(style.source_anchor_idx)
                element["target_anchor_idx"] = int(style.target_anchor_idx)
                if style.dash_style == "solid":
                    element.pop("dash_style", None)
                else:
                    element["dash_style"] = style.dash_style

            endpoint_override = endpoint_overrides.get(name)
            if endpoint_override is not None:
                element.update(endpoint_override)

        existing_names = {
            str(element.get("name", ""))
            for element in elements
            if element.get("kind") == "connector"
        }
        for style in styles:
            if not style.name.startswith("auto_"):
                continue
            if style.name in existing_names:
                continue
            source = next((item for item in elements if item.get("kind") == "shape" and item.get("name") == style.source_name), None)
            target = next((item for item in elements if item.get("kind") == "shape" and item.get("name") == style.target_name), None)
            if source is None or target is None:
                continue
            sx = int(source.get("x", 0))
            sy = int(source.get("y", 0))
            tx = int(target.get("x", 0))
            ty = int(target.get("y", 0))
            x = min(sx, tx)
            y = min(sy, ty)
            cx = max(abs(tx - sx), 100)
            cy = max(abs(ty - sy), 100)
            new_connector = {
                "kind": "connector",
                "name": style.name,
                "source_name": style.source_name,
                "target_name": style.target_name,
                "x": x,
                "y": y,
                "cx": cx,
                "cy": cy,
                "line_color": rgb_to_hex(style.color_rgb),
                "line_width": int(style.width_emu),
                "connector_preset": "curvedConnector3" if style.connector_kind == "curved" else "straightConnector1",
                "source_anchor_idx": int(style.source_anchor_idx),
                "target_anchor_idx": int(style.target_anchor_idx),
                "auto_anchor": False,
            }
            if style.dash_style != "solid":
                new_connector["dash_style"] = style.dash_style
            elements.append(new_connector)
        return

    shapes = [element for element in elements if element.get("kind") == "shape"]
    auxiliary_markers = {
        str(shape.get("name"))
        for shape in shapes
        if shape.get("preset") == "diamond"
        and int(shape.get("cx", 0)) <= 300000
        and int(shape.get("cy", 0)) <= 300000
    }

    visible_connectors = build_visible_connectors(ir_data)
    style_map = {style.name: style for style in styles}
    rewritten_connectors: list[dict[str, Any]] = []

    endpoint_overrides = {}
    if isinstance(profile, dict):
        raw_overrides = profile.get("endpoint_overrides", {})
        if isinstance(raw_overrides, dict):
            endpoint_overrides = raw_overrides

    for connector in visible_connectors:
        rewritten = dict(connector)
        style = style_map.get(str(rewritten.get("name", "")))
        if style is not None:
            rewritten["line_color"] = rgb_to_hex(style.color_rgb)
            rewritten["line_width"] = int(style.width_emu)
            rewritten["connector_preset"] = "curvedConnector3" if style.connector_kind == "curved" else "straightConnector1"
            rewritten["source_name"] = style.source_name
            rewritten["target_name"] = style.target_name
            rewritten["source_anchor_idx"] = int(style.source_anchor_idx)
            rewritten["target_anchor_idx"] = int(style.target_anchor_idx)
            if style.dash_style == "solid":
                rewritten.pop("dash_style", None)
            else:
                rewritten["dash_style"] = style.dash_style
        endpoint_override = endpoint_overrides.get(str(rewritten.get("name", "")))
        if endpoint_override is not None:
            rewritten.update(endpoint_override)
        rewritten_connectors.append(rewritten)

    preserved_elements = [
        element
        for element in elements
        if element.get("kind") != "connector"
        and str(element.get("name", "")) not in auxiliary_markers
    ]
    ir_data["pages"][0]["elements"] = preserved_elements + rewritten_connectors


def generate_connector_table(styles: list[DetectedConnectorStyle]) -> str:
    lines = []
    lines.append("=" * 120)
    lines.append("  🔗 连线样式识别清单 (Connector Style Inventory)")
    lines.append("=" * 120)
    lines.append(f"识别到的连线总数: {len(styles)}")
    lines.append("")
    lines.append("┌" + "─" * 118 + "┐")
    lines.append("│ Name                     │ Kind    │ Dash  │ Color    │ Width(px) │ Width(EMU) │ Samples │ Components │")
    lines.append("├" + "─" * 118 + "┤")
    for style in styles:
        lines.append(
            f"│ {style.name:<24} │ {style.connector_kind:<7} │ {style.dash_style:<5} │ #{rgb_to_hex(style.color_rgb):<7} │ {style.width_px:>8.2f} │ {style.width_emu:>10} │ {style.sample_pixels:>7} │ {style.component_count:>10} │"
        )
    lines.append("└" + "─" * 118 + "┘")
    lines.append("")
    return "\n".join(lines)


def is_near_white(rgb: tuple[int, int, int], threshold: int = 230) -> bool:
    return all(c >= threshold for c in rgb)


def is_near_gray(rgb: tuple[int, int, int], threshold: int = 30) -> bool:
    return max(rgb) - min(rgb) < threshold and max(rgb) < 220


def convert_to_emu(rects: list[EnhancedDetectedRect], img_w: int, img_h: int) -> None:
    """像素转 EMU"""
    scale = min(SLIDE_W / img_w, SLIDE_H / img_h)
    off_x = int((SLIDE_W - img_w * scale) / 2)
    off_y = int((SLIDE_H - img_h * scale) / 2)
    
    for r in rects:
        r.x_emu = int(off_x + r.x_px * scale)
        r.y_emu = int(off_y + r.y_px * scale)
        r.cx_emu = int(r.w_px * scale)
        r.cy_emu = int(r.h_px * scale)


def enhance_shape_styles(ir_data: dict[str, Any], image_path: str) -> int:
    """Use CV to enhance shape fill color, border style, and corner type in IR.

    Reads the source image, detects rectangles with color/roundness, and for each
    shape element in the IR, finds the best-matching CV detection.  Updates:
      - fill  (hex color from CV sampled fill)
      - line_color (hex border color)
      - preset (roundedRectangle vs rectangle based on roundness)

    Returns the number of shapes enhanced.
    """
    img = cv2.imread(image_path)
    if img is None:
        return 0
    img_h, img_w = img.shape[:2]

    # Detect all rectangles with enhanced color + corner analysis
    rects = extract_rectangles_enhanced(image_path)
    if not rects:
        return 0
    sample_colors(image_path, rects)
    rects = postprocess_rects(rects, img_w, img_h, image_path)

    # Detect dedicated dashed boundary boxes and merge them
    dashed_boxes = detect_dashed_boundaries(image_path)

    elements = ir_data["pages"][0]["elements"]
    shapes = [e for e in elements if e.get("kind") == "shape"]
    if not shapes:
        return 0

    scale, off_x, off_y = _scale_and_offsets(img_w, img_h)
    enhanced = 0

    for shape in shapes:
        # Convert shape EMU box to pixel space
        sx, sy, sw, sh = emu_box_to_px(
            int(shape.get("x", 0)), int(shape.get("y", 0)),
            int(shape.get("cx", 0)), int(shape.get("cy", 0)),
            img_w, img_h,
        )
        if sw < 5 or sh < 5:
            continue
        scx, scy = sx + sw / 2.0, sy + sh / 2.0

        # --- Dashed border matching ---
        # If a dashed boundary box overlaps this shape well, mark it as dashed-border.
        best_dash_iou = 0.0
        for db in dashed_boxes:
            dx1 = max(sx, db.x_px)
            dy1 = max(sy, db.y_px)
            dx2 = min(sx + sw, db.x_px + db.w_px)
            dy2 = min(sy + sh, db.y_px + db.h_px)
            if dx2 > dx1 and dy2 > dy1:
                inter = (dx2 - dx1) * (dy2 - dy1)
                shape_area = sw * sh
                iou = inter / max(shape_area, 1)
                if iou > best_dash_iou:
                    best_dash_iou = iou

        if best_dash_iou > 0.5:
            # This shape matches a dashed border zone
            shape["line_color"] = "B0B0B0"  # gray dashed border
            shape.setdefault("extra", {})["dash_style"] = "dash"
            enhanced += 1
            continue

        # --- Color + roundness matching ---
        best_match: EnhancedDetectedRect | None = None
        best_dist = float("inf")
        for rect in rects:
            rcx = rect.x_px + rect.w_px / 2.0
            rcy = rect.y_px + rect.h_px / 2.0
            # Center distance
            d = ((scx - rcx) ** 2 + (scy - rcy) ** 2) ** 0.5
            # Size similarity (ratio)
            sr = min(sw, rect.w_px) / max(sw, rect.w_px, 1) * min(sh, rect.h_px) / max(sh, rect.h_px, 1)
            if sr < 0.3:
                continue
            score = d / max(1, sr)
            if score < best_dist:
                best_dist = score
                best_match = rect

        if best_match is None or best_dist > max(img_w, img_h) * 0.15:
            continue

        changed = False
        # Fill color
        if best_match.fill_rgb is not None and not is_near_white(best_match.fill_rgb):
            shape["fill"] = rgb_to_hex(best_match.fill_rgb)
            changed = True
        # Border color
        if best_match.border_rgb is not None and not is_near_white(best_match.border_rgb):
            if not is_near_gray(best_match.border_rgb) or shape.get("line_color") is None:
                shape["line_color"] = rgb_to_hex(best_match.border_rgb)
                changed = True
        # Corner type → preset
        current_preset = str(shape.get("preset", ""))
        if best_match.corner_type == "rounded" and best_match.roundness_score >= 0.4:
            if current_preset != "roundRect":
                shape["preset"] = "roundRect"
                changed = True
        elif best_match.corner_type == "sharp":
            if current_preset == "roundRect":
                shape["preset"] = "rect"
                changed = True

        if changed:
            enhanced += 1

    return enhanced


def discover_connectors_by_skeleton(
    ir_data: dict[str, Any],
    image_path: str,
    existing_connectors: list[dict[str, Any]],
    max_new: int = 15,
) -> list[dict[str, Any]]:
    """Discover missing connectors via anchor-pair corridor probing.

    Algorithm (replaces skeleton-based approach):
      1. Build ink mask from source image.
      2. Mask out known shapes and known connector corridors → residual ink.
      3. For every unconnected shape pair, generate candidate paths
         (straight + curved, best anchor pair by proximity).
      4. Score each candidate by ink coverage ratio in a narrow corridor.
      5. Keep candidates above threshold, ranked by coverage.

    This approach is crossing-resistant: each shape pair is evaluated
    independently, so overlapping connectors don't merge.

    Returns a list of new connector dicts ready to append to IR elements.
    """
    img_bgr = cv2.imread(image_path)
    if img_bgr is None:
        return []
    img_h, img_w = img_bgr.shape[:2]
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    img_hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    sat = img_hsv[:, :, 1]
    val = img_hsv[:, :, 2]
    ink = np.where(((sat >= 70) | (val <= 170)) & (val <= 245), 255, 0).astype(np.uint8)

    elements = ir_data["pages"][0]["elements"]
    shapes = {str(e["name"]): e for e in elements if e.get("kind") == "shape"}
    slide_area = float(img_w * img_h)

    # ── Build shape mask (exclude containers >12% area) ──
    shape_mask = np.zeros((img_h, img_w), dtype=np.uint8)
    for shape in shapes.values():
        sx, sy, sw, sh = emu_box_to_px(
            int(shape.get("x", 0)), int(shape.get("y", 0)),
            int(shape.get("cx", 0)), int(shape.get("cy", 0)),
            img_w, img_h,
        )
        if sw * sh > slide_area * 0.12:
            continue
        pad = 2
        cv2.rectangle(shape_mask, (sx + pad, sy + pad), (sx + sw - pad, sy + sh - pad), 255, -1)
    shape_mask_dilated = cv2.dilate(shape_mask, np.ones((5, 5), np.uint8), iterations=1)

    # ── Build known connector mask ──
    connector_mask = np.zeros((img_h, img_w), dtype=np.uint8)
    for conn in existing_connectors:
        src = shapes.get(str(conn.get("source_name", "")))
        tgt = shapes.get(str(conn.get("target_name", "")))
        if src is None or tgt is None:
            continue
        cpath = build_connector_path(conn, src, tgt, img_w, img_h)
        corridor = build_path_corridor_mask(cpath, img_w, img_h, thickness=14)
        connector_mask = cv2.bitwise_or(connector_mask, corridor)

    # ── Residual ink ──
    explained = cv2.bitwise_or(shape_mask_dilated, connector_mask)
    residual = cv2.bitwise_and(ink, cv2.bitwise_not(explained))
    residual = cv2.morphologyEx(residual, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8), iterations=1)
    if cv2.countNonZero(residual) < 80:
        return []

    # ── Candidate shapes (exclude containers, diamonds, tiny markers) ──
    candidate_names = [
        name for name, shape in shapes.items()
        if _shape_is_connector_candidate(shape, img_w, img_h)
    ]

    # ── Existing pairs (both directions) ──
    existing_pairs: set[tuple[str, str]] = set()
    for c in existing_connectors:
        sn = str(c.get("source_name", ""))
        tn = str(c.get("target_name", ""))
        existing_pairs.add((sn, tn))
        existing_pairs.add((tn, sn))

    # ── For each shape, compute center in px ──
    shape_centers: dict[str, tuple[float, float]] = {}
    for name in candidate_names:
        s = shapes[name]
        sx, sy, sw, sh = emu_box_to_px(
            int(s.get("x", 0)), int(s.get("y", 0)),
            int(s.get("cx", 0)), int(s.get("cy", 0)),
            img_w, img_h,
        )
        shape_centers[name] = (sx + sw / 2.0, sy + sh / 2.0)

    # ── Probe each unconnected shape pair ──
    max_pair_dist = max(img_w, img_h) * 0.55  # shapes too far apart are unlikely connected
    corridor_thickness = 8  # narrow corridor for precision
    min_coverage = 0.25  # at least 25% of corridor path should have ink

    proposals: list[tuple[float, dict[str, Any]]] = []

    for i, src_name in enumerate(candidate_names):
        src_shape = shapes[src_name]
        scx, scy = shape_centers[src_name]
        for j in range(i + 1, len(candidate_names)):
            tgt_name = candidate_names[j]
            if (src_name, tgt_name) in existing_pairs:
                continue
            tcx, tcy = shape_centers[tgt_name]

            # Distance check
            pair_dist = ((scx - tcx) ** 2 + (scy - tcy) ** 2) ** 0.5
            if pair_dist > max_pair_dist or pair_dist < 5:
                continue

            tgt_shape = shapes[tgt_name]

            # Find best anchor pair: pick the two nearest anchors
            min_anchor_d = float("inf")
            best_sa, best_ta = 3, 1
            for sa in range(4):
                ax, ay = connector_anchor_point(src_shape, sa, img_w, img_h)
                for ta in range(4):
                    bx, by = connector_anchor_point(tgt_shape, ta, img_w, img_h)
                    d = (ax - bx) ** 2 + (ay - by) ** 2
                    if d < min_anchor_d:
                        min_anchor_d = d
                        best_sa, best_ta = sa, ta

            # ── Lateral deviation test: detect curvature from residual ink ──
            # Build a wider corridor around the straight line and measure how
            # far ink pixels deviate sideways from the center line.
            straight_probe = {
                "kind": "connector",
                "source_name": src_name,
                "target_name": tgt_name,
                "connector_preset": "straightConnector1",
                "source_anchor_idx": best_sa,
                "target_anchor_idx": best_ta,
            }
            straight_path = build_connector_path(straight_probe, src_shape, tgt_shape, img_w, img_h)
            straight_path_trimmed = trim_path_middle(straight_path, 0.20, 0.80)

            is_curved = False
            if len(straight_path_trimmed) >= 5:
                # Use a wider corridor (24px) to capture ink even if it curves away
                wide_corridor = build_path_corridor_mask(straight_path_trimmed, img_w, img_h, thickness=24)
                wide_ink = cv2.bitwise_and(residual, wide_corridor)
                ink_ys, ink_xs = np.where(wide_ink > 0)
                if len(ink_ys) >= 10:
                    # Compute perpendicular distance of each ink pixel to the straight center line
                    p0 = np.array(straight_path_trimmed[0], dtype=np.float64)
                    p1 = np.array(straight_path_trimmed[-1], dtype=np.float64)
                    line_vec = p1 - p0
                    line_len = max(np.linalg.norm(line_vec), 1.0)
                    line_unit = line_vec / line_len
                    # normal vector (perpendicular)
                    normal = np.array([-line_unit[1], line_unit[0]])
                    ink_pts = np.column_stack([ink_xs.astype(np.float64), ink_ys.astype(np.float64)])
                    # signed perpendicular distance
                    offsets = (ink_pts - p0) @ normal
                    # Use 75th percentile of absolute offset as curvature measure
                    abs_offsets = np.abs(offsets)
                    p75_offset = float(np.percentile(abs_offsets, 75))
                    # If ink consistently bends > 3px from straight center → curved
                    if p75_offset > 3.0:
                        is_curved = True

            # ── Score both presets, prefer curved when lateral deviation detected ──
            best_score = 0.0
            best_conn: dict[str, Any] | None = None

            presets_to_try = ["straightConnector1", "curvedConnector3"]
            for preset in presets_to_try:
                probe = {
                    "kind": "connector",
                    "source_name": src_name,
                    "target_name": tgt_name,
                    "connector_preset": preset,
                    "source_anchor_idx": best_sa,
                    "target_anchor_idx": best_ta,
                }
                path = build_connector_path(probe, src_shape, tgt_shape, img_w, img_h)
                path = trim_path_middle(path, 0.20, 0.80)
                if len(path) < 5:
                    continue

                corridor = build_path_corridor_mask(path, img_w, img_h, corridor_thickness)
                corridor_pixels = cv2.countNonZero(corridor)
                if corridor_pixels < 10:
                    continue

                overlap = cv2.countNonZero(cv2.bitwise_and(residual, corridor))
                coverage = overlap / corridor_pixels

                # When curvature is detected, give curved preset a scoring bonus
                effective_score = coverage
                if is_curved and preset == "curvedConnector3":
                    effective_score = coverage + 0.15
                elif is_curved and preset == "straightConnector1":
                    effective_score = coverage * 0.7  # penalize straight when ink curves

                if effective_score > best_score:
                    best_score = effective_score
                    best_conn = dict(probe)
                    best_conn["_coverage"] = coverage  # keep real coverage for ranking
                    best_conn["_sa"] = best_sa
                    best_conn["_ta"] = best_ta
                    best_conn["_path"] = path

            if best_conn is None or best_conn.get("_coverage", 0) < min_coverage:
                continue

            # ── Sample color from the corridor ──
            cpath = best_conn.pop("_path")
            real_coverage = best_conn.pop("_coverage", 0)
            sa_final = best_conn.pop("_sa")
            ta_final = best_conn.pop("_ta")

            samples = sample_pixels_from_mask(img_rgb, residual, cpath, radius=2)
            if samples:
                color_rgb = dominant_connector_color(np.vstack(samples))
            else:
                color_rgb = (0, 188, 212)  # default cyan

            # ── Build final connector dict ──
            sx_a, sy_a = connector_anchor_point(src_shape, sa_final, img_w, img_h)
            tx_a, ty_a = connector_anchor_point(tgt_shape, ta_final, img_w, img_h)
            x_emu, y_emu = px_to_emu(float(min(sx_a, tx_a)), float(min(sy_a, ty_a)), img_w, img_h)
            ex_emu, ey_emu = px_to_emu(float(max(sx_a, tx_a)), float(max(sy_a, ty_a)), img_w, img_h)

            new_conn: dict[str, Any] = {
                "kind": "connector",
                "name": f"probe_{src_name}__{tgt_name}",
                "source_name": src_name,
                "target_name": tgt_name,
                "x": x_emu,
                "y": y_emu,
                "cx": max(100, ex_emu - x_emu),
                "cy": max(100, ey_emu - y_emu),
                "connector_preset": str(best_conn.get("connector_preset", "straightConnector1")),
                "source_anchor_idx": sa_final,
                "target_anchor_idx": ta_final,
                "line_color": rgb_to_hex(color_rgb),
                "line_width": 12700,
                "auto_anchor": False,
                "_auto_discovered": True,
            }
            proposals.append((best_score, new_conn))

    # ── Select top proposals, avoid duplicate pairs ──
    proposals.sort(key=lambda item: item[0], reverse=True)
    added: list[dict[str, Any]] = []
    used_pairs: set[tuple[str, str]] = set()
    for score, conn in proposals:
        pair = (str(conn["source_name"]), str(conn["target_name"]))
        pair_rev = (pair[1], pair[0])
        if pair in used_pairs or pair_rev in used_pairs:
            continue
        if pair in existing_pairs or pair_rev in existing_pairs:
            continue
        added.append(conn)
        used_pairs.add(pair)
        if len(added) >= max_new:
            break

    return added


def generate_element_table(rects: list[EnhancedDetectedRect], img_w: int, img_h: int) -> str:
    """生成元素清单表格"""
    lines = []
    lines.append("=" * 140)
    lines.append("  📊 图片识别元素清单 (Element Inventory)")
    lines.append("=" * 140)
    lines.append(f"图片尺寸: {img_w} × {img_h} px  |  幻灯片: {SLIDE_W // 914400:.0f} × {SLIDE_H // 914400:.0f} in (EMU)")
    lines.append(f"检测到的元素总数: {len(rects)}")
    lines.append("")
    
    # 按形状类型分类
    rounded = [r for r in rects if r.corner_type == "rounded"]
    sharp = [r for r in rects if r.corner_type == "sharp"]
    partial = [r for r in rects if r.corner_type == "partial_rounded"]
    
    lines.append(f"  • 圆角矩形 (Rounded):    {len(rounded)}")
    lines.append(f"  • 直角矩形 (Sharp):      {len(sharp)}")
    lines.append(f"  • 部分圆角 (Partial):   {len(partial)}")
    lines.append("")
    
    # 表格头
    header = "│ # │ Type  │ 圆度 │   Position (px)   │ Size (px)  │ Fill   │ Border │   Position (EMU)   │ Size (EMU)  │ Vertices │"
    separator = "├─" + "─" * 132 + "─┤"
    
    lines.append("┌─" + "─" * 132 + "─┐")
    lines.append(header)
    lines.append(separator)
    
    for i, r in enumerate(rects, 1):
        # 类型标签
        type_label = {
            "sharp": "Sharp",
            "rounded": "Round",
            "partial_rounded": "Prtl"
        }[r.corner_type]
        
        # 颜色
        fill_hex = rgb_to_hex(r.fill_rgb) if r.fill_rgb and not is_near_white(r.fill_rgb) else "---"
        border_hex = rgb_to_hex(r.border_rgb) if r.border_rgb else "---"
        
        # 圆度百分比
        roundness_pct = f"{r.roundness_score*100:3.0f}%" if r.roundness_score > 0.05 else "  0%"
        
        px_pos = f"({r.x_px:4d},{r.y_px:4d})"
        px_size = f"{r.w_px:4d}×{r.h_px:3d}"
        emu_pos = f"({r.x_emu//914400:5.0f},{r.y_emu//914400:5.0f})"
        emu_size = f"{r.cx_emu//914400:5.0f}×{r.cy_emu//914400:4.0f}"
        
        line = f"│{i:3d}│ {type_label:5}│ {roundness_pct:>5}│ {px_pos:>17}│ {px_size:>10}│ #{fill_hex:>5}│ #{border_hex:5}│ {emu_pos:>18}│ {emu_size:>11}│  {r.vertices_count:6}│"
        lines.append(line)
    
    lines.append("└─" + "─" * 132 + "─┘")
    lines.append("")
    
    # 统计
    lines.append("📈 统计信息")
    lines.append("-" * 140)
    colored_count = sum(1 for r in rects if r.fill_rgb and not is_near_white(r.fill_rgb) and not is_near_gray(r.fill_rgb))
    empty_count = sum(1 for r in rects if not r.fill_rgb or is_near_white(r.fill_rgb) or is_near_gray(r.fill_rgb))
    
    avg_w = int(np.mean([r.w_px for r in rects])) if rects else 0
    avg_h = int(np.mean([r.h_px for r in rects])) if rects else 0
    
    lines.append(f"  • 彩色填充: {colored_count} 个")
    lines.append(f"  • 空心(虚线/边框): {empty_count} 个")
    lines.append(f"  • 平均尺寸: {avg_w}×{avg_h} px")
    lines.append("")
    
    return "\n".join(lines)


def build_json_output(rects: list[EnhancedDetectedRect]) -> list[dict[str, Any]]:
    """构建JSON输出"""
    json_output = []
    for i, r in enumerate(rects, 1):
        json_output.append({
            "idx": i,
            "name": f"shape_{i}",
            "corner_type": r.corner_type,
            "roundness_score": round(r.roundness_score, 3),
            "vertices_count": r.vertices_count,
            "preset": "roundRect" if r.corner_type == "rounded" else "rect",
            "pixel": {"x": r.x_px, "y": r.y_px, "w": r.w_px, "h": r.h_px},
            "emu": {"x": r.x_emu, "y": r.y_emu, "cx": r.cx_emu, "cy": r.cy_emu},
            "fill": rgb_to_hex(r.fill_rgb) if r.fill_rgb and not is_near_white(r.fill_rgb) else None,
            "line_color": rgb_to_hex(r.border_rgb) if r.border_rgb else None,
        })
    return json_output


def main():
    import argparse
    parser = argparse.ArgumentParser(description="增强的图片识别 - 圆角精确检测 + 元素清单")
    parser.add_argument("image", help="源图片路径")
    parser.add_argument("--ir", help="输入 IR，用于连线样式识别和回写")
    parser.add_argument("--debug", action="store_true", help="生成调试图片")
    parser.add_argument("--output-json", help="输出JSON路径")
    parser.add_argument("--output-table", help="输出表格路径")
    parser.add_argument("--output-ir", help="输出回写了连线样式的 IR 路径")
    parser.add_argument("--output-connector-table", help="输出连线样式表格路径")
    args = parser.parse_args()
    
    image_path = str(Path(args.image).expanduser().resolve())
    print(f"[Enhanced CV] 正在加载图片: {image_path}")
    
    pil_img = Image.open(image_path)
    img_w, img_h = pil_img.size
    
    # 步骤1: 矩形检测
    print("[Enhanced CV] 步骤1: 执行矩形检测（含圆角分析）...")
    rects = extract_rectangles_enhanced(image_path)
    print(f"[Enhanced CV]   ✓ 检测到 {len(rects)} 个矩形")
    
    # 步骤2: 颜色采样
    print("[Enhanced CV] 步骤2: PIL 颜色采样...")
    sample_colors(image_path, rects)
    print(f"[Enhanced CV]   ✓ 完成颜色采样")

    # 步骤2.5: 业务纠偏
    print("[Enhanced CV] 步骤2.5: 纠正虚线框和直角框...")
    rects = postprocess_rects(rects, img_w, img_h, image_path)
    print(f"[Enhanced CV]   ✓ 纠偏后保留 {len(rects)} 个矩形")
    
    # 步骤3: EMU转换
    print("[Enhanced CV] 步骤3: 像素→EMU 转换...")
    convert_to_emu(rects, img_w, img_h)
    print(f"[Enhanced CV]   ✓ 完成EMU转换")
    
    # 输出表格
    print()
    table = generate_element_table(rects, img_w, img_h)
    print(table)
    
    # 保存表格
    if args.output_table:
        Path(args.output_table).write_text(table, encoding="utf-8")
        print(f"[Enhanced CV] 表格已保存: {args.output_table}")
    
    # 构建JSON
    json_output = build_json_output(rects)
    
    # 保存JSON
    json_path = args.output_json or str(Path(image_path).parent / "detected_elements.json")
    Path(json_path).write_text(json.dumps(json_output, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[Enhanced CV] 检测结果已保存: {json_path}")

    if args.ir:
        ir_path = Path(args.ir).expanduser().resolve()
        ir_data = json.loads(ir_path.read_text(encoding="utf-8"))
        selected_profile = load_connector_enhancement_profile(image_path)
        print("[Enhanced CV] 步骤4: 连线样式识别...")
        connector_styles = detect_connector_styles(image_path, ir_data, profile=selected_profile)
        print(f"[Enhanced CV]   ✓ 识别到 {len(connector_styles)} 条连线样式")
        connector_table = generate_connector_table(connector_styles)
        print(connector_table)

        if args.output_connector_table:
            Path(args.output_connector_table).write_text(connector_table, encoding="utf-8")
            print(f"[Enhanced CV] 连线样式表已保存: {args.output_connector_table}")

        rewrite_ir_with_visible_connectors(ir_data, connector_styles, profile=selected_profile)
        output_ir_path = Path(args.output_ir).resolve() if args.output_ir else ir_path
        output_ir_path.write_text(json.dumps(ir_data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[Enhanced CV] 连线样式已回写: {output_ir_path}")
    
    # 可选: 调试图片
    if args.debug:
        debug_img = cv2.imread(image_path)
        for r in rects:
            # 根据形状类型选择颜色
            if r.corner_type == "rounded":
                color = (0, 255, 0)  # 绿色 - 圆角
            elif r.corner_type == "sharp":
                color = (255, 0, 0)  # 蓝色 - 直角
            else:
                color = (0, 165, 255)  # 橙色 - 部分圆
            
            cv2.rectangle(debug_img, (r.x_px, r.y_px),
                         (r.x_px + r.w_px, r.y_px + r.h_px), color, 2)
        
        debug_path = str(Path(image_path).parent / "detection_debug.png")
        cv2.imwrite(debug_path, debug_img)
        print(f"[Enhanced CV] 调试图片已保存: {debug_path}")
    
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
