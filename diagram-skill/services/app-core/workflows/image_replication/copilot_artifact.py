"""Helpers for loading and validating Copilot-produced PPT-first artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from workflows.image_replication.object_registry import (
    CONNECTOR_REGISTRY,
    SHAPE_REGISTRY,
    is_valid_kind,
    is_valid_semantic_role,
    normalize_connector_preset,
    normalize_shape_preset,
)


REQUIRED_PAGE_KEYS = {"page_id", "page_index", "objects"}
REQUIRED_BASE_OBJECT_KEYS = {
    "id",
    "kind",
    "bbox_norm",
    "confidence",
}


def load_copilot_artifact(path_str: str) -> dict[str, Any]:
    path = Path(path_str).expanduser().resolve()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Copilot artifact root must be a JSON object")
    return raw


def validate_copilot_artifact(raw: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    pages = raw.get("pages")
    if not isinstance(pages, list) or not pages:
        return ["root.pages must be a non-empty array"]

    for page_idx, page in enumerate(pages):
        if not isinstance(page, dict):
            errors.append(f"pages[{page_idx}] must be an object")
            continue
        missing_page_keys = REQUIRED_PAGE_KEYS - set(page.keys())
        if missing_page_keys:
            errors.append(f"pages[{page_idx}] missing keys: {sorted(missing_page_keys)}")
            continue

        object_ids: set[str] = set()
        for obj_idx, obj in enumerate(page.get("objects", [])):
            if not isinstance(obj, dict):
                errors.append(f"pages[{page_idx}].objects[{obj_idx}] must be an object")
                continue
            missing = REQUIRED_BASE_OBJECT_KEYS - set(obj.keys())
            if missing:
                errors.append(f"pages[{page_idx}].objects[{obj_idx}] missing keys: {sorted(missing)}")
            object_id = str(obj.get("id", "")).strip()
            if not object_id:
                errors.append(f"pages[{page_idx}].objects[{obj_idx}].id must be non-empty")
            elif object_id in object_ids:
                errors.append(f"pages[{page_idx}] duplicate object id: {object_id}")
            else:
                object_ids.add(object_id)
            kind = str(obj.get("kind", ""))
            if not is_valid_kind(kind):
                errors.append(f"pages[{page_idx}].objects[{obj_idx}].kind invalid: {kind}")
            if not is_valid_semantic_role(obj.get("semantic_role")):
                errors.append(f"pages[{page_idx}].objects[{obj_idx}].semantic_role invalid: {obj.get('semantic_role')}")
            errors.extend(_validate_bbox(page_idx, f"objects[{obj_idx}]", obj.get("bbox_norm")))
            errors.extend(_validate_confidence(page_idx, f"objects[{obj_idx}]", obj.get("confidence")))
            errors.extend(_validate_kind_specific(page_idx, obj_idx, obj, object_ids))

    return errors


def _validate_kind_specific(page_idx: int, obj_idx: int, obj: dict[str, Any], object_ids: set[str]) -> list[str]:
    errs: list[str] = []
    kind = str(obj.get("kind", ""))
    if kind == "shape":
        preset = normalize_shape_preset(obj.get("preset"))
        if preset not in SHAPE_REGISTRY:
            errs.append(f"pages[{page_idx}].objects[{obj_idx}].preset invalid: {obj.get('preset')}")
        text_frame = obj.get("text_frame")
        if text_frame is not None and not isinstance(text_frame, dict):
            errs.append(f"pages[{page_idx}].objects[{obj_idx}].text_frame must be an object")
    elif kind == "connector":
        preset = normalize_connector_preset(obj.get("connector_preset"))
        if preset not in CONNECTOR_REGISTRY:
            errs.append(f"pages[{page_idx}].objects[{obj_idx}].connector_preset invalid: {obj.get('connector_preset')}")
        for ref_key in ("source_name", "target_name"):
            ref_value = obj.get(ref_key)
            if ref_value not in object_ids:
                errs.append(f"pages[{page_idx}].objects[{obj_idx}].{ref_key} not found: {ref_value}")
    elif kind == "text_box":
        text_frame = obj.get("text_frame")
        if not isinstance(text_frame, dict):
            errs.append(f"pages[{page_idx}].objects[{obj_idx}].text_frame must be an object")
    elif kind == "picture":
        if not obj.get("image_path") and not obj.get("image_data"):
            errs.append(f"pages[{page_idx}].objects[{obj_idx}] picture requires image_path or image_data")
    return errs


def _validate_bbox(page_idx: int, path: str, bbox: Any) -> list[str]:
    if not isinstance(bbox, dict):
        return [f"pages[{page_idx}].{path}.bbox_norm must be an object"]
    errs: list[str] = []
    for key in ("x", "y", "w", "h"):
        value = bbox.get(key)
        try:
            value_num = float(value)
        except Exception:
            errs.append(f"pages[{page_idx}].{path}.bbox_norm.{key} must be numeric")
            continue
        if not 0.0 <= value_num <= 1.0:
            errs.append(f"pages[{page_idx}].{path}.bbox_norm.{key} out of [0,1]: {value_num}")
    return errs


def _validate_confidence(page_idx: int, path: str, value: Any) -> list[str]:
    try:
        score = float(value)
    except Exception:
        return [f"pages[{page_idx}].{path}.confidence must be numeric"]
    if not 0.0 <= score <= 1.0:
        return [f"pages[{page_idx}].{path}.confidence out of [0,1]: {score}"]
    return []
