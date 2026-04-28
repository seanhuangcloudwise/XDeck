from __future__ import annotations

from contract import ApplicationCollaborationDocument
from layout import LayoutResult


PRESET_BY_TYPE = {
    "application_component": "roundRect",
    "application_interface": "rect",
    "application_service": "rect",
    "data_object": "rect",
    "grouping": "rect",
}


def render_page(document: ApplicationCollaborationDocument, layout_result: LayoutResult) -> list[dict]:
    by_id = {node.id: node for node in document.nodes}
    shapes: list[dict] = []
    for item in layout_result.nodes:
        node = by_id[item.id]
        shapes.append(
            {
                "preset": PRESET_BY_TYPE[node.type],
                "name": node.id,
                "x": item.x * 10000,
                "y": item.y * 10000,
                "cx": item.width * 10000,
                "cy": item.height * 10000,
                "fill_role": _fill_role(node.type),
                "text": node.label,
            }
        )
    return shapes


def _fill_role(node_type: str) -> str:
    if node_type == "application_component":
        return "primary"
    if node_type in {"application_interface", "application_service"}:
        return "secondary"
    return "accent1"
