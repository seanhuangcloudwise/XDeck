"""Validators package — aggregates all sub-validators into validate_specs()."""

from __future__ import annotations

from typing import Any

from .document import validate_document
from .node import validate_node
from .connector import validate_connector
from .picture import validate_picture


def validate_specs(data: dict[str, Any]) -> dict:
    """Validate a slide_specs dict against the ppt_replica spec.

    Returns {"valid": bool, "errors": [...], "warnings": [...]}.
    """
    errors: list[str] = []
    warnings: list[str] = []

    # ── Document-level checks ─────────────────────────────
    doc_ok = validate_document(data, errors, warnings)
    if not doc_ok:
        return {"valid": False, "errors": errors, "warnings": warnings}

    slide_w = int(data.get("slide_width", 12_192_000))
    slide_h = int(data.get("slide_height", 6_858_000))

    # ── Collect all names for cross-reference ─────────────
    all_names: set[str] = set()
    duplicate_names: set[str] = set()
    for slide in data.get("slides", []):
        for shape in slide.get("shapes") or []:
            name = shape.get("name")
            if name:
                if name in all_names:
                    duplicate_names.add(name)
                all_names.add(name)
    if duplicate_names:
        errors.append(f"Duplicate shape names: {sorted(duplicate_names)}")

    # ── Per-shape checks ──────────────────────────────────
    for si, slide in enumerate(data.get("slides", [])):
        shapes = slide.get("shapes")
        if not isinstance(shapes, list):
            errors.append(f"slides[{si}].shapes must be a list")
            continue

        for ji, shape in enumerate(shapes):
            prefix = f"slides[{si}].shapes[{ji}]"
            shape_type = shape.get("shape_type", "node")

            from ..constants import VALID_SHAPE_TYPES
            if shape_type not in VALID_SHAPE_TYPES:
                errors.append(f"{prefix}: unknown shape_type {shape_type!r}")
                continue

            if shape_type == "node":
                validate_node(shape, prefix, slide_w, slide_h, errors, warnings)
            elif shape_type == "connector":
                validate_connector(shape, prefix, all_names, errors, warnings)
            elif shape_type == "picture":
                validate_picture(shape, prefix, slide_w, slide_h, errors, warnings)

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }
