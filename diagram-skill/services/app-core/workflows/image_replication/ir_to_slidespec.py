"""Convert replication IR into pptx_engine slide_specs."""

from __future__ import annotations

from .contract import ReplicationDocument, ReplicationElement


def _element_to_shape_spec(element: ReplicationElement) -> dict:
    if element.kind == "picture":
        spec = {
            "shape_type": "picture",
            "x": element.x,
            "y": element.y,
            "cx": element.cx,
            "cy": element.cy,
            "name": element.name,
            "image_path": element.image_path,
            "image_data": element.image_data,
        }
        spec.update(element.extra)
        return spec

    if element.kind == "connector":
        spec = {
            "shape_type": "connector",
            "x": element.x,
            "y": element.y,
            "cx": element.cx,
            "cy": element.cy,
            "name": element.name,
            "source_name": element.source_name,
            "target_name": element.target_name,
            "connector_preset": element.connector_preset or "STRAIGHT",
            "source_anchor_idx": element.source_anchor_idx if element.source_anchor_idx is not None else 3,
            "target_anchor_idx": element.target_anchor_idx if element.target_anchor_idx is not None else 1,
        }
        if element.line_color:
            spec["line_color"] = element.line_color
        if element.line_width is not None:
            spec["line_width"] = element.line_width
        spec.update(element.extra)
        return spec

    if element.kind == "text_box":
        spec = {
            "shape_type": "node",
            "preset": element.preset or "RECTANGLE",
            "x": element.x,
            "y": element.y,
            "cx": element.cx,
            "cy": element.cy,
            "name": element.name,
            "text": element.text or "",
            "no_fill": True,
            "no_line": True,
        }
        if element.font_name:
            spec["font_name"] = element.font_name
        if element.font_size is not None:
            spec["font_size"] = element.font_size
        if element.text_color:
            spec["text_color"] = element.text_color
        spec.update(element.extra)
        return spec

    spec = {
        "shape_type": "node",
        "preset": element.preset or "RECTANGLE",
        "x": element.x,
        "y": element.y,
        "cx": element.cx,
        "cy": element.cy,
        "name": element.name,
    }
    if element.text:
        spec["text"] = element.text
    if element.font_name:
        spec["font_name"] = element.font_name
    if element.font_size is not None:
        spec["font_size"] = element.font_size
    if element.fill:
        spec["fill"] = element.fill
    if element.line_color:
        spec["line_color"] = element.line_color
    if element.line_width is not None:
        spec["line_width"] = element.line_width
    if element.text_color:
        spec["text_color"] = element.text_color
    spec.update(element.extra)
    return spec


def replication_ir_to_slide_specs(document: ReplicationDocument) -> list[dict]:
    specs: list[dict] = []
    for page in document.pages:
        shapes = [_element_to_shape_spec(e) for e in page.elements]
        specs.append({"layout": "blank", "content": {}, "shapes": shapes})
    return specs
