"""Unified extraction stage: shape+connector+text in one call."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import cv2

from workflows.image_replication.copilot_artifact import (
    load_copilot_artifact,
    validate_copilot_artifact,
)
from workflows.image_replication.cv_pil_extract_enhanced import (
    SLIDE_H,
    SLIDE_W,
    convert_to_emu,
    discover_connectors_by_skeleton,
    extract_rectangles_enhanced,
    is_near_white,
    postprocess_rects,
    rgb_to_hex,
    sample_colors,
)
from workflows.image_replication.llm_prompts_v2 import build_unified_extraction_prompt
from workflows.image_replication.model_router import ModelRouter
from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class UnifiedExtractionStage(Stage):
    name = "unified_extraction"

    def execute(self, ctx: PipelineContext):
        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        router = ModelRouter(ctx.request.delivery.model_profile, ctx.request.delivery.llm_mode)
        prompt = build_unified_extraction_prompt()
        route = router.describe_stage(self.name)

        copilot_pages = _load_copilot_pages(ctx)
        if copilot_pages is not None:
            ctx.runtime["unified_extraction"] = {
                "pages": copilot_pages,
                "fallback": False,
                "source": "copilot_artifact",
                "route": route,
            }
            ctx.save_artifact(self.name, "unified_extraction", ctx.runtime["unified_extraction"])
            return self._ok(message=f"extracted {len(copilot_pages)} page(s) from copilot artifact")

        extracted_pages: list[dict] = []
        used_fallback = False
        source = "local_fallback"

        for idx, src in enumerate(ctx.source_images):
            if not src or not src.exists():
                extracted_pages.append({"objects": [], "connectors": [], "text_blocks": []})
                continue
            if ctx.request.delivery.llm_mode != "external":
                used_fallback = True
                extracted_pages.append(_cv_fallback_extract(str(src)))
                continue
            try:
                provider = router.create_provider(self.name)
                result = provider.analyze_image(str(src), prompt)
                pages = result.get("pages", []) if isinstance(result, dict) else []
                extracted_pages.append(pages[0] if pages else {"objects": [], "connectors": [], "text_blocks": []})
                source = "external_provider"
            except Exception:
                used_fallback = True
                extracted_pages.append(_cv_fallback_extract(str(src)))

        ctx.runtime["unified_extraction"] = {
            "pages": extracted_pages,
            "fallback": used_fallback,
            "source": source,
            "route": route,
        }
        ctx.save_artifact(self.name, "unified_extraction", ctx.runtime["unified_extraction"])
        return self._ok(message=f"extracted {len(extracted_pages)} page(s), fallback={used_fallback}")


def _load_copilot_pages(ctx: PipelineContext) -> list[dict] | None:
    runtime_value = ctx.runtime.get("copilot_extraction")
    if isinstance(runtime_value, dict) and isinstance(runtime_value.get("pages"), list):
        errors = validate_copilot_artifact(runtime_value)
        if errors:
            raise ValueError("Invalid runtime copilot extraction artifact: " + "; ".join(errors[:10]))
        return runtime_value["pages"]

    artifact_path = ctx.request.copilot_artifact_path
    if not artifact_path:
        return None

    path = Path(artifact_path).expanduser().resolve()
    if not path.exists():
        return None

    try:
        raw = load_copilot_artifact(str(path))
    except Exception as exc:
        raise ValueError(f"Failed to load copilot artifact: {path}: {exc}") from exc

    errors = validate_copilot_artifact(raw)
    if errors:
        raise ValueError("Invalid copilot artifact: " + "; ".join(errors[:10]))

    return raw["pages"]


def _cv_fallback_extract(image_path: str) -> dict:
    img = cv2.imread(image_path)
    if img is None:
        return {"page_id": "page_1", "page_index": 0, "objects": []}
    h, w = img.shape[:2]

    rects = extract_rectangles_enhanced(image_path)
    sample_colors(image_path, rects)
    rects = postprocess_rects(rects, w, h, image_path)
    rects = _dedupe_rectangles(rects)
    convert_to_emu(rects, w, h)

    classified = _classify_rectangles(rects, w, h)
    objects = []
    object_entries: list[tuple[_ClassifiedRect, dict]] = []
    for i, item in enumerate(classified, 1):
        r = item.rect
        x = r.x_px / max(w, 1)
        y = r.y_px / max(h, 1)
        ww = r.w_px / max(w, 1)
        hh = r.h_px / max(h, 1)
        obj = {
            "id": f"shape_{i}",
            "kind": item.kind,
            "name": f"shape_{i}",
            "bbox_norm": {"x": x, "y": y, "w": ww, "h": hh},
            "rotation": 0.0,
            "semantic_role": item.semantic_role,
            "preset": item.preset,
            "fill": {
                "type": "solid",
                "color": rgb_to_hex(r.fill_rgb) if r.fill_rgb and not is_near_white(r.fill_rgb) else None,
                "alpha": 1.0,
            },
            "line": {
                "color": rgb_to_hex(r.border_rgb) if r.border_rgb else None,
                "width_pt": 1.0,
                "dash_style": "solid",
            },
            "text_frame": {"paragraphs": []},
            "confidence": item.confidence,
            "extra": {"archetype": item.archetype},
        }
        if item.kind == "text_box":
            obj["fill"] = None
            obj["line"] = None
        objects.append(obj)
        object_entries.append((item, obj))

    text_regions = _extract_text_regions(image_path)
    _attach_text_to_objects(object_entries, objects, text_regions, w, h)
    objects.extend(_discover_connector_objects(image_path, objects))

    return {"page_id": "page_1", "page_index": 0, "objects": objects}


@dataclass(frozen=True)
class _ClassifiedRect:
    rect: object
    kind: str
    semantic_role: str
    archetype: str
    preset: str
    confidence: float


@dataclass(frozen=True)
class _DetectedTextRegion:
    x_px: int
    y_px: int
    w_px: int
    h_px: int
    text: str
    confidence: float
    orientation: str = "horizontal"


def _classify_rectangles(rects: list[object], page_w: int, page_h: int) -> list[_ClassifiedRect]:
    total_area = max(page_w * page_h, 1)
    child_counts = [_count_children(rects, idx) for idx in range(len(rects))]
    parent_indexes = [_find_parent_index(rects, idx) for idx in range(len(rects))]

    results: list[_ClassifiedRect] = []
    for idx, rect in enumerate(rects):
        area_ratio = (rect.w_px * rect.h_px) / total_area
        width_ratio = rect.w_px / max(page_w, 1)
        height_ratio = rect.h_px / max(page_h, 1)
        parent_idx = parent_indexes[idx]
        parent = rects[parent_idx] if parent_idx is not None else None
        has_fill = bool(rect.fill_rgb and not is_near_white(rect.fill_rgb, threshold=244))
        has_line = bool(rect.border_rgb and not is_near_white(rect.border_rgb, threshold=244))
        short_band = height_ratio <= 0.060
        wide_band = width_ratio >= 0.085
        tall_rail = width_ratio <= 0.055 and height_ratio >= 0.32
        rounded = rect.corner_type in {"rounded", "partial_rounded"} and rect.roundness_score >= 0.30
        inside_tall_rail = False
        if parent is not None:
            parent_width_ratio = parent.w_px / max(page_w, 1)
            parent_height_ratio = parent.h_px / max(page_h, 1)
            inside_tall_rail = parent_width_ratio <= 0.070 and parent_height_ratio >= 0.30

        kind = "shape"
        role = "node"
        archetype = "node_box"
        confidence = 0.58

        if inside_tall_rail and width_ratio <= 0.030 and height_ratio >= 0.12:
            role = "decoration"
            archetype = "floating_text"
            confidence = 0.52
        elif tall_rail and has_fill:
            role = "label"
            archetype = "side_rail"
            confidence = 0.74
        elif _is_text_box_candidate(rect, page_w, page_h, has_fill, has_line):
            kind = "text_box"
            role = "label"
            archetype = "floating_text"
            confidence = 0.70
        elif _is_label_candidate(rect, parent, page_w, page_h, short_band, wide_band):
            role = "label"
            archetype = "title_chip"
            confidence = 0.68
        elif _is_container_candidate(rect, child_counts[idx], area_ratio, width_ratio, height_ratio):
            role = "container"
            archetype = "section_container"
            confidence = 0.72
        elif parent is None and area_ratio <= 0.012 and short_band:
            kind = "text_box"
            role = "label"
            archetype = "floating_text"
            confidence = 0.62

        preset = "ROUNDED_RECTANGLE" if rounded else "RECTANGLE"
        results.append(
            _ClassifiedRect(
                rect=rect,
                kind=kind,
                semantic_role=role,
                archetype=archetype,
                preset=preset,
                confidence=confidence,
            )
        )

    return results


def _count_children(rects: list[object], target_idx: int) -> int:
    target = rects[target_idx]
    count = 0
    for idx, rect in enumerate(rects):
        if idx == target_idx:
            continue
        if _strictly_contains(target, rect):
            count += 1
    return count


def _find_parent_index(rects: list[object], target_idx: int) -> int | None:
    target = rects[target_idx]
    best_idx: int | None = None
    best_area: int | None = None
    for idx, rect in enumerate(rects):
        if idx == target_idx:
            continue
        if not _strictly_contains(rect, target):
            continue
        area = rect.w_px * rect.h_px
        if best_area is None or area < best_area:
            best_idx = idx
            best_area = area
    return best_idx


def _strictly_contains(outer: object, inner: object, margin: int = 6) -> bool:
    return (
        outer.x_px <= inner.x_px - margin
        and outer.y_px <= inner.y_px - margin
        and outer.x_px + outer.w_px >= inner.x_px + inner.w_px + margin
        and outer.y_px + outer.h_px >= inner.y_px + inner.h_px + margin
    )


def _is_text_box_candidate(rect: object, page_w: int, page_h: int, has_fill: bool, has_line: bool) -> bool:
    width_ratio = rect.w_px / max(page_w, 1)
    height_ratio = rect.h_px / max(page_h, 1)
    return (not has_fill and not has_line and width_ratio >= 0.08 and height_ratio <= 0.06)


def _is_container_candidate(
    rect: object,
    child_count: int,
    area_ratio: float,
    width_ratio: float,
    height_ratio: float,
) -> bool:
    if area_ratio >= 0.11:
        return True
    if child_count < 2:
        return False
    return width_ratio >= 0.18 and height_ratio >= 0.08


def _is_label_candidate(rect: object, parent: object | None, page_w: int, page_h: int, short_band: bool, wide_band: bool) -> bool:
    if parent is None:
        return False
    if not (short_band and wide_band):
        return False
    rel_y = (rect.y_px - parent.y_px) / max(parent.h_px, 1)
    rel_h = rect.h_px / max(parent.h_px, 1)
    rel_w = rect.w_px / max(page_w, 1)
    return rel_y <= 0.28 and rel_h <= 0.32 and rel_w <= 0.22


def _dedupe_rectangles(rects: list[object]) -> list[object]:
    kept: list[object] = []
    for rect in sorted(rects, key=lambda item: item.w_px * item.h_px, reverse=True):
        if any(_is_duplicate_rect(rect, existing) for existing in kept):
            continue
        kept.append(rect)
    return sorted(kept, key=lambda item: (item.y_px, item.x_px, item.w_px * item.h_px))


def _is_duplicate_rect(left: object, right: object) -> bool:
    left_area = left.w_px * left.h_px
    right_area = right.w_px * right.h_px
    inter_w = max(0, min(left.x_px + left.w_px, right.x_px + right.w_px) - max(left.x_px, right.x_px))
    inter_h = max(0, min(left.y_px + left.h_px, right.y_px + right.h_px) - max(left.y_px, right.y_px))
    if inter_w == 0 or inter_h == 0:
        return False
    inter = inter_w * inter_h
    union = max(left_area + right_area - inter, 1)
    iou = inter / union
    similar_fill = (left.fill_rgb == right.fill_rgb) or not left.fill_rgb or not right.fill_rgb
    return iou >= 0.90 and similar_fill


def _extract_text_regions(image_path: str) -> list[_DetectedTextRegion]:
    try:
        import pytesseract
        from pytesseract import Output
    except Exception:
        return []

    img = cv2.imread(image_path)
    if img is None:
        return []
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    configs = [("chi_sim+eng", "--psm 11"), ("eng", "--psm 11")]
    grouped: dict[tuple[int, int, int], dict] = {}
    for lang, config in configs:
        try:
            data = pytesseract.image_to_data(rgb, lang=lang, config=config, output_type=Output.DICT)
        except Exception:
            continue
        grouped = _group_tesseract_lines(data)
        if grouped:
            break

    regions: list[_DetectedTextRegion] = []
    for item in grouped.values():
        text = _normalize_text_tokens(item["tokens"])
        if not text:
            continue
        x = int(item["x1"])
        y = int(item["y1"])
        w = int(item["x2"] - item["x1"])
        h = int(item["y2"] - item["y1"])
        if w < 8 or h < 8:
            continue
        conf = float(sum(item["confs"]) / max(len(item["confs"]), 1))
        regions.append(_DetectedTextRegion(x_px=x, y_px=y, w_px=w, h_px=h, text=text, confidence=conf))
    return _merge_vertical_text_regions(regions)
    return regions


def _group_tesseract_lines(data: dict) -> dict[tuple[int, int, int], dict]:
    grouped: dict[tuple[int, int, int], dict] = {}
    texts = data.get("text") or []
    for idx, raw_text in enumerate(texts):
        token = str(raw_text or "").strip()
        if not token:
            continue
        try:
            conf = float((data.get("conf") or ["-1"])[idx])
        except Exception:
            conf = -1.0
        if conf < 20:
            continue
        x = int((data.get("left") or [0])[idx])
        y = int((data.get("top") or [0])[idx])
        w = int((data.get("width") or [0])[idx])
        h = int((data.get("height") or [0])[idx])
        key = (
            int((data.get("block_num") or [0])[idx]),
            int((data.get("par_num") or [0])[idx]),
            int((data.get("line_num") or [0])[idx]),
        )
        current = grouped.setdefault(
            key,
            {"tokens": [], "confs": [], "x1": x, "y1": y, "x2": x + w, "y2": y + h},
        )
        current["tokens"].append(token)
        current["confs"].append(conf)
        current["x1"] = min(current["x1"], x)
        current["y1"] = min(current["y1"], y)
        current["x2"] = max(current["x2"], x + w)
        current["y2"] = max(current["y2"], y + h)
    return grouped


def _normalize_text_tokens(tokens: list[str]) -> str:
    if not tokens:
        return ""
    joined = " ".join(token for token in tokens if token)
    if any(_contains_cjk(token) for token in tokens):
        joined = "".join(token for token in tokens if token)
        joined = joined.replace(" / ", "/").replace(" - ", "-")
        return joined.strip()
    return joined.strip()


def _contains_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _attach_text_to_objects(
    object_entries: list[tuple[_ClassifiedRect, dict]],
    objects: list[dict],
    text_regions: list[_DetectedTextRegion],
    page_w: int,
    page_h: int,
) -> None:
    next_text_box = len(objects) + 1
    for region in text_regions:
        best_obj: dict | None = None
        best_score = -1.0
        for item, obj in object_entries:
            if obj["kind"] != "shape":
                continue
            if obj.get("semantic_role") not in {"node", "label"}:
                continue
            score = _text_assignment_score(item, obj, region)
            if score > best_score:
                best_score = score
                best_obj = obj

        if best_obj is not None and best_score >= 2.5:
            _merge_text_frame(best_obj, _build_text_frame(region, best_obj))
            continue

        text_box = {
            "id": f"text_{next_text_box}",
            "kind": "text_box",
            "name": f"text_{next_text_box}",
            "bbox_norm": {
                "x": region.x_px / max(page_w, 1),
                "y": region.y_px / max(page_h, 1),
                "w": region.w_px / max(page_w, 1),
                "h": region.h_px / max(page_h, 1),
            },
            "rotation": 0.0,
            "semantic_role": "label",
            "confidence": max(0.55, min(0.92, region.confidence / 100.0)),
            "text_frame": _build_text_frame(region, None),
            "fill": None,
            "line": None,
            "extra": {"archetype": "floating_text"},
        }
        objects.append(text_box)
        next_text_box += 1


def _text_assignment_score(item: _ClassifiedRect, obj: dict, region: _DetectedTextRegion) -> float:
    rect = item.rect
    rect_area = max(rect.w_px * rect.h_px, 1)
    text_area = max(region.w_px * region.h_px, 1)
    inter_w = max(0, min(rect.x_px + rect.w_px, region.x_px + region.w_px) - max(rect.x_px, region.x_px))
    inter_h = max(0, min(rect.y_px + rect.h_px, region.y_px + region.h_px) - max(rect.y_px, region.y_px))
    if inter_w == 0 or inter_h == 0:
        return -1.0
    inter_area = inter_w * inter_h
    containment = inter_area / text_area
    archetype = str((obj.get("extra") or {}).get("archetype") or "node_box")
    min_containment = 0.75
    min_ratio = 0.02
    max_ratio = 0.70
    archetype_bonus = 0.0
    if archetype == "side_rail":
        min_containment = 0.55
        min_ratio = 0.01
        max_ratio = 0.95
        archetype_bonus = 0.90
    elif archetype == "title_chip":
        min_containment = 0.68
        max_ratio = 0.80
        archetype_bonus = 0.45
    elif archetype == "section_container":
        min_containment = 0.82
        max_ratio = 0.22
        archetype_bonus = -0.50

    if containment < min_containment:
        return -1.0

    text_ratio = text_area / rect_area
    if text_ratio < min_ratio or text_ratio > max_ratio:
        return -1.0

    rect_cx = rect.x_px + rect.w_px / 2.0
    rect_cy = rect.y_px + rect.h_px / 2.0
    text_cx = region.x_px + region.w_px / 2.0
    text_cy = region.y_px + region.h_px / 2.0
    center_dist = ((rect_cx - text_cx) ** 2 + (rect_cy - text_cy) ** 2) ** 0.5
    center_penalty = center_dist / max(rect.w_px, rect.h_px, 1)
    if archetype == "side_rail":
        center_penalty *= 0.45
    return containment * 4.0 + min(text_ratio, 0.35) * 2.0 - center_penalty + archetype_bonus


def _merge_text_frame(obj: dict, incoming: dict) -> None:
    existing = obj.get("text_frame") or {}
    existing_paragraphs = list(existing.get("paragraphs") or [])
    incoming_paragraphs = list((incoming or {}).get("paragraphs") or [])
    if not existing_paragraphs:
        obj["text_frame"] = incoming
        return
    if not incoming_paragraphs:
        return
    obj["text_frame"] = {"paragraphs": existing_paragraphs + incoming_paragraphs}


def _build_text_frame(region: _DetectedTextRegion, obj: dict | None) -> dict:
    archetype = "floating_text"
    fill_color = None
    if obj is not None:
        extra = obj.get("extra") or {}
        archetype = str(extra.get("archetype") or "node_box")
        fill = obj.get("fill") or {}
        fill_color = fill.get("color")

    text = region.text
    font_size = max(10.0, min(24.0, round(region.h_px * 0.80, 1)))
    font_family = _preferred_font_family(text, archetype)
    bold = False
    align = "center"
    color = _text_color_for_fill(fill_color)

    if archetype == "title_chip":
        font_size = max(font_size, 17.0)
        bold = True
        align = "center"
    elif archetype == "side_rail":
        font_size = max(16.0, min(20.0, round(region.h_px * 0.72, 1)))
        text = _verticalize_text(text)
        bold = True
        align = "center"
        color = _text_color_for_fill(fill_color or "1B2A3D")
    elif archetype == "section_container":
        font_size = max(font_size, 15.0)
        bold = True
        align = "left"
    elif archetype == "node_box":
        font_size = max(12.0, min(18.0, round(region.h_px * 0.68, 1)))
        align = "center"
    elif archetype == "floating_text":
        align = "left"
        font_size = max(11.0, min(18.0, round(region.h_px * 0.72, 1)))

    return {
        "paragraphs": [
            {
                "align": align,
                "runs": [
                    {
                        "text": text,
                        "font_family": font_family,
                        "font_size": font_size,
                        "bold": bold,
                        "italic": False,
                        "underline": False,
                        "color": color,
                    }
                ],
            }
        ]
    }


def _merge_vertical_text_regions(regions: list[_DetectedTextRegion]) -> list[_DetectedTextRegion]:
    if not regions:
        return []

    ordered = sorted(regions, key=lambda item: (item.x_px, item.y_px))
    merged: list[_DetectedTextRegion] = []
    used: set[int] = set()
    for idx, region in enumerate(ordered):
        if idx in used:
            continue

        cluster = [region]
        if len(region.text) == 1 and _contains_cjk(region.text):
            for jdx in range(idx + 1, len(ordered)):
                candidate = ordered[jdx]
                if jdx in used:
                    continue
                if len(candidate.text) != 1 or not _contains_cjk(candidate.text):
                    continue
                same_column = abs(candidate.x_px - region.x_px) <= max(region.w_px, candidate.w_px)
                vertical_gap = candidate.y_px - (cluster[-1].y_px + cluster[-1].h_px)
                if same_column and -4 <= vertical_gap <= max(region.h_px, candidate.h_px) * 1.4:
                    cluster.append(candidate)
                    used.add(jdx)

        if len(cluster) >= 2:
            x1 = min(item.x_px for item in cluster)
            y1 = min(item.y_px for item in cluster)
            x2 = max(item.x_px + item.w_px for item in cluster) - x1
            y2 = max(item.y_px + item.h_px for item in cluster) - y1
            merged.append(
                _DetectedTextRegion(
                    x_px=x1,
                    y_px=y1,
                    w_px=x2,
                    h_px=y2,
                    text="".join(item.text for item in cluster),
                    confidence=sum(item.confidence for item in cluster) / len(cluster),
                    orientation="vertical",
                )
            )
            continue

        merged.append(region)
    return merged


def _verticalize_text(text: str) -> str:
    compact = text.replace(" ", "")
    if "\n" in compact or len(compact) <= 1:
        return compact
    return "\n".join(compact)


def _preferred_font_family(text: str, archetype: str) -> str:
    has_cjk = _contains_cjk(text)
    if archetype == "side_rail":
        return "Microsoft YaHei"
    if has_cjk:
        return "Microsoft YaHei"
    if archetype in {"title_chip", "node_box"}:
        return "Aptos"
    return "Aptos"


def _text_color_for_fill(fill_color: str | None) -> str:
    if not fill_color:
        return "24324A"
    raw = str(fill_color).strip().lstrip("#")
    if len(raw) != 6:
        return "24324A"
    try:
        red = int(raw[0:2], 16)
        green = int(raw[2:4], 16)
        blue = int(raw[4:6], 16)
    except Exception:
        return "24324A"
    luminance = 0.299 * red + 0.587 * green + 0.114 * blue
    return "FFFFFF" if luminance < 115 else "24324A"


def _discover_connector_objects(image_path: str, objects: list[dict]) -> list[dict]:
    shape_elements: list[dict] = []
    existing_connectors: list[dict] = []
    for obj in objects:
        bbox = obj.get("bbox_norm") or {}
        x = int(float(bbox.get("x", 0.0)) * SLIDE_W)
        y = int(float(bbox.get("y", 0.0)) * SLIDE_H)
        cx = int(float(bbox.get("w", 0.0)) * SLIDE_W)
        cy = int(float(bbox.get("h", 0.0)) * SLIDE_H)
        if obj.get("kind") == "shape":
            shape_elements.append(
                {
                    "kind": "shape",
                    "name": obj.get("id"),
                    "x": max(0, x),
                    "y": max(0, y),
                    "cx": max(1, cx),
                    "cy": max(1, cy),
                    "preset": obj.get("preset") or "RECTANGLE",
                }
            )
        elif obj.get("kind") == "connector":
            existing_connectors.append(
                {
                    "kind": "connector",
                    "name": obj.get("id"),
                    "source_name": obj.get("source_name"),
                    "target_name": obj.get("target_name"),
                    "connector_preset": obj.get("connector_preset") or "straightConnector1",
                    "source_anchor_idx": obj.get("source_anchor_idx", 3),
                    "target_anchor_idx": obj.get("target_anchor_idx", 1),
                }
            )

    if not shape_elements:
        return []

    try:
        proposals = discover_connectors_by_skeleton(
            {"pages": [{"elements": shape_elements}]},
            image_path,
            existing_connectors,
            max_new=18,
        )
    except Exception:
        return []

    connector_objects: list[dict] = []
    next_idx = 1
    for proposal in proposals:
        x = int(proposal.get("x", 0))
        y = int(proposal.get("y", 0))
        cx = int(proposal.get("cx", 0))
        cy = int(proposal.get("cy", 0))
        connector_objects.append(
            {
                "id": f"conn_{next_idx}",
                "kind": "connector",
                "name": f"conn_{next_idx}",
                "bbox_norm": {
                    "x": max(0.0, min(1.0, x / SLIDE_W)),
                    "y": max(0.0, min(1.0, y / SLIDE_H)),
                    "w": max(0.0, min(1.0, cx / SLIDE_W)),
                    "h": max(0.0, min(1.0, cy / SLIDE_H)),
                },
                "rotation": 0.0,
                "semantic_role": "unknown",
                "connector_preset": proposal.get("connector_preset") or "straightConnector1",
                "source_name": proposal.get("source_name"),
                "target_name": proposal.get("target_name"),
                "source_anchor_idx": proposal.get("source_anchor_idx", 3),
                "target_anchor_idx": proposal.get("target_anchor_idx", 1),
                "line": {
                    "color": proposal.get("line_color"),
                    "width_pt": max(0.75, float(proposal.get("line_width", 12700)) / 12700.0),
                    "dash_style": "solid",
                },
                "confidence": 0.63,
                "extra": {"auto_discovered": True},
            }
        )
        next_idx += 1
    return connector_objects
