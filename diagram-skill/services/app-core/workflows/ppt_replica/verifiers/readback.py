"""PPTX readback utilities — load, categorize shapes, connector detection."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation as PptxPresentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


def load_pptx(pptx_path: str | Path) -> PptxPresentation:
    return PptxPresentation(str(pptx_path))


def is_connector(shape) -> bool:
    """Detect connectors via XML tag or attribute presence."""
    try:
        if hasattr(shape, "begin_x") or hasattr(shape, "end_x"):
            return True
        tag = shape._element.tag
        if "cxnSp" in tag:
            return True
        if shape.shape_type == MSO_SHAPE_TYPE.FREEFORM:
            return True
        return False
    except Exception:
        return False


def categorize_shapes(slide) -> tuple[list, list, dict[str, object]]:
    """Split slide.shapes into (nodes, connectors, by_name_dict)."""
    all_shapes = list(slide.shapes)
    connectors = [s for s in all_shapes if is_connector(s)]
    nodes = [s for s in all_shapes if not is_connector(s)]
    by_name: dict[str, object] = {}
    for shp in all_shapes:
        if shp.name:
            by_name[shp.name] = shp
    return nodes, connectors, by_name
