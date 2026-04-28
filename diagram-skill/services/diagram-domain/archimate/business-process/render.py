from __future__ import annotations

from contract import BusinessProcessDocument
from core.colors import get_fill_role
from core.elements import ELEMENT_REGISTRY
from core.grouping import build_group_containers
from core.icons.builder import build_icon
from core.relationships import canonical_relationship_type, resolve_relationship
from layout import LayoutResult

# junction types rendered as plain ellipses with no text/icon
_JUNCTION_TYPES = frozenset({"junction_and", "junction_or"})

# Anchor point offsets (fraction of width, fraction of height)
# python-pptx convention: counter-clockwise from top
# Index: 0=top, 1=left, 2=bottom, 3=right
_ANCHOR_OFFSETS = {
    0: (0.5, 0.0),   # top center
    1: (0.0, 0.5),   # left center
    2: (0.5, 1.0),   # bottom center
    3: (1.0, 0.5),   # right center
}

_EMU_PER_PX = 9525
# Match engine text-frame margins (px → EMU).
_TEXT_PAD_TB = 3 * _EMU_PER_PX   # top / bottom
_TEXT_PAD_LR = 4 * _EMU_PER_PX   # left / right
# Cap the starting font size so nodes never look oversized even when
# the bounding box would technically allow a huge glyph.
_MAX_NODE_FONT = 11


def _wrap_text_lines(text: str, max_chars: int) -> list[str]:
    wrapped: list[str] = []
    for raw_line in text.splitlines() or [text]:
        words = raw_line.split()
        if not words:
            wrapped.append("")
            continue

        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if len(candidate) <= max_chars:
                current = candidate
            else:
                wrapped.append(current)
                current = word
        wrapped.append(current)

    normalized: list[str] = []
    for line in wrapped:
        if len(line) <= max_chars:
            normalized.append(line)
            continue
        start = 0
        while start < len(line):
            normalized.append(line[start:start + max_chars])
            start += max_chars
    return normalized or [""]


def _fit_node_font_size(label: str, width: int, height: int, base_font: int) -> int:
    # Inner area after engine text-frame margins.
    inner_w = max(1, width - 2 * _TEXT_PAD_LR)
    inner_h = max(1, height - 2 * _TEXT_PAD_TB)
    start_font = min(int(base_font), _MAX_NODE_FONT)
    min_font = 6

    for font in range(start_font, min_font - 1, -1):
        avg_char_emu = max(1.0, font * 12700 * 0.52)
        line_h_emu = max(1.0, font * 12700 * 1.30)
        max_chars = max(1, int(inner_w / avg_char_emu))
        lines = _wrap_text_lines(label, max_chars)
        required_h = len(lines) * line_h_emu
        if required_h <= inner_h:
            return font

    return min_font


def _pick_anchors(source, target):
    """Pick source and target anchor indices based on relative position."""
    src_cx = source.x + source.width // 2
    src_cy = source.y + source.height // 2
    tgt_cx = target.x + target.width // 2
    tgt_cy = target.y + target.height // 2

    dx = tgt_cx - src_cx
    dy = tgt_cy - src_cy

    if abs(dx) >= abs(dy):
        return (3, 1) if dx >= 0 else (1, 3)
    else:
        return (2, 0) if dy >= 0 else (0, 2)


def _anchor_point(node, idx):
    """Compute the (x, y) EMU coordinate for an anchor index."""
    fx, fy = _ANCHOR_OFFSETS[idx]
    return (
        node.x + int(node.width * fx),
        node.y + int(node.height * fy),
    )


def _choose_connector_preset(dx, dy):
    """Choose connector geometry preset."""
    big = max(dx, dy)
    if big == 0:
        return "straightConnector1"
    ratio = min(dx, dy) / big
    if ratio < 0.08:
        return "straightConnector1"
    return "curvedConnector3"


def _shape_preset(node_type: str) -> str:
    """Return OOXML prstGeom for a node type."""
    elem = ELEMENT_REGISTRY.get(node_type)
    if elem:
        return elem.shape_preset
    return "rect"


def _fill_role_for(node_type: str) -> str:
    """Return manifest color role for a node."""
    elem = ELEMENT_REGISTRY.get(node_type)
    if elem:
        return get_fill_role(elem.color_role)
    return "shape1"


def _line_role(edge_type: str) -> str:
    """Return manifest color role for a connector line."""
    rel = resolve_relationship(edge_type)
    if rel and rel.category == "dependency" and rel.id in ("association", "access", "influence"):
        return "backgroundDark"
    return "shape1"


def _edge_auto_label(edge_obj) -> str | None:
    """Return semantic label fallback for access/influence when label is absent."""
    if edge_obj.label:
        return edge_obj.label
    if edge_obj.type.startswith("access"):
        access_type = (edge_obj.access_type or "").lower().strip()
        if access_type in {"r", "read"}:
            return "R"
        if access_type in {"w", "write"}:
            return "W"
        if access_type in {"rw", "wr", "readwrite", "read_write"}:
            return "R/W"
        return "A"
    if edge_obj.type.startswith("influence"):
        sign = (edge_obj.influence_sign or "").strip()
        return sign if sign else None
    return None


def _intersects(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax, ay, acx, acy = a
    bx, by, bcx, bcy = b
    return not (ax + acx <= bx or bx + bcx <= ax or ay + acy <= by or by + bcy <= ay)


def _place_label_avoiding_nodes(
    mid_x: int,
    mid_y: int,
    label_cx: int,
    label_cy: int,
    node_boxes: list[tuple[int, int, int, int]],
    placed_label_boxes: list[tuple[int, int, int, int]],
) -> tuple[int, int]:
    """Place label near midpoint while avoiding node/label overlaps.

    Try a compact set of candidate offsets and pick the first non-overlapping one.
    """
    offsets = [
        (0, 0),
        (0, -label_cy - 38100),
        (0, label_cy + 38100),
        (-label_cx - 38100, 0),
        (label_cx + 38100, 0),
    ]

    for ox, oy in offsets:
        x = mid_x - label_cx // 2 + ox
        y = mid_y - label_cy // 2 + oy
        candidate = (x, y, label_cx, label_cy)
        if any(_intersects(candidate, box) for box in node_boxes):
            continue
        if any(_intersects(candidate, box) for box in placed_label_boxes):
            continue
        return x, y

    # Fallback: midpoint
    return mid_x - label_cx // 2, mid_y - label_cy // 2


def _open_diamond_position(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    marker_size: int,
) -> tuple[int, int]:
    """Place aggregation open-diamond with directional tangent+normal offset.

    - Tangent offset keeps marker centered on the connector near the source.
    - Normal offset prevents overlap with the connector stroke and improves readability.
    """
    vx = end_x - start_x
    vy = end_y - start_y
    norm = (vx * vx + vy * vy) ** 0.5
    if norm < 1.0:
        return start_x - marker_size // 2, start_y - marker_size // 2

    ux = vx / norm
    uy = vy / norm

    # Perpendicular unit vector (normal).
    nx = -uy
    ny = ux

    # Deterministic side choice to avoid jitter across rerenders.
    side = 1.0 if (vx >= 0 and vy >= 0) or (vx < 0 and vy < 0) else -1.0

    tangent_offset = marker_size * 0.42
    normal_offset = marker_size * 0.20 * side

    cx = start_x + int(ux * tangent_offset + nx * normal_offset)
    cy = start_y + int(uy * tangent_offset + ny * normal_offset)
    return cx - marker_size // 2, cy - marker_size // 2


def _build_icon_overlay(node, item, font_size: int) -> list[dict]:
    """Build small icon shapes for the top-right corner of a node."""
    if node.type in _JUNCTION_TYPES:
        return []
    elem = ELEMENT_REGISTRY.get(node.type)
    if not elem or not elem.icon_id:
        return []

    # Icon size: ~30 % of node height, clamped between 6 pt and 15 pt
    icon_size = max(76200, min(int(item.height * 0.30), 190500))
    icon_pad  = max(38100, int(item.height * 0.07))
    icon_x = item.x + item.width - icon_size - icon_pad
    icon_y = item.y + icon_pad
    return build_icon(elem.icon_id, node.id, icon_x, icon_y, icon_size)


def render_page(document: BusinessProcessDocument, layout_result: LayoutResult) -> list[dict]:
    by_id      = {node.id: node for node in document.nodes}
    positions  = {item.id: item for item in layout_result.nodes}
    edge_by_id = {edge.id: edge for edge in document.edges}
    shapes: list[dict] = []
    node_boxes: list[tuple[int, int, int, int]] = []
    placed_label_boxes: list[tuple[int, int, int, int]] = []

    font_size = layout_result.config.get("font_size", 14)

    # 1. Group containers (lowest z-order, drawn before nodes)
    containers = build_group_containers(by_id, positions, font_size)
    shapes.extend(containers)

    # 2. Node shapes
    for item in layout_result.nodes:
        node = by_id[item.id]
        is_junction    = node.type in _JUNCTION_TYPES
        is_or_junction = node.type == "junction_or"
        node_font = font_size if is_junction else _fit_node_font_size(node.label, item.width, item.height, font_size)

        node_shape: dict = {
            "preset":    _shape_preset(node.type),
            "name":      node.id,
            "x":         item.x,
            "y":         item.y,
            "cx":        item.width,
            "cy":        item.height,
            "text":      "" if is_junction else node.label,
            "font_size": node_font,
        }
        if is_or_junction:
            # OR junction: hollow circle (transparent fill + dark border)
            node_shape["no_fill"]    = True
            node_shape["line_role"]  = "backgroundDark"
            node_shape["line_width"] = 12700
        else:
            node_shape["fill_role"] = _fill_role_for(node.type)
        shapes.append(node_shape)
        node_boxes.append((item.x, item.y, item.width, item.height))

    # 3. Icon overlays (on top of nodes)
    for item in layout_result.nodes:
        node = by_id[item.id]
        shapes.extend(_build_icon_overlay(node, item, font_size))

    # 4. Connectors
    for edge in layout_result.edges:
        source_pos = positions.get(edge["source"])
        target_pos = positions.get(edge["target"])
        if not source_pos or not target_pos:
            continue

        edge_type = edge.get("type", "association")
        canonical_type = canonical_relationship_type(edge_type)
        rel_def   = resolve_relationship(edge_type)

        src_idx, tgt_idx = _pick_anchors(source_pos, target_pos)
        start_x, start_y = _anchor_point(source_pos, src_idx)
        end_x,   end_y   = _anchor_point(target_pos, tgt_idx)

        dx = abs(end_x - start_x)
        dy = abs(end_y - start_y)
        connector_preset = _choose_connector_preset(dx, dy)

        conn_shape = {
            "shape_type":        "connector",
            "name":              edge["id"],
            "source_name":       edge["source"],
            "target_name":       edge["target"],
            "source_anchor_idx": src_idx,
            "target_anchor_idx": tgt_idx,
            "x":  min(start_x, end_x),
            "y":  min(start_y, end_y),
            "cx": max(dx, 1),
            "cy": max(dy, 1),
            "flip_h":           start_x > end_x,
            "flip_v":           start_y > end_y,
            "connector_preset": connector_preset,
            "line_role":        _line_role(edge_type),
            "line_width":       rel_def.line_width if rel_def else 12700,
            "dash_style":       rel_def.dash       if rel_def else "solid",
            "head_type":        rel_def.head_type  if rel_def else "none",
            "tail_type":        rel_def.tail_type  if rel_def else "arrow",
        }

        # Simulate open-diamond for aggregation using a hollow overlay marker.
        if canonical_type == "aggregation":
            conn_shape["head_type"] = "none"

        shapes.append(conn_shape)

        if canonical_type == "aggregation":
            marker_size = max(76200, min(int(min(source_pos.width, source_pos.height) * 0.24), 177800))
            marker_x, marker_y = _open_diamond_position(start_x, start_y, end_x, end_y, marker_size)
            shapes.append({
                "preset": "diamond",
                "name": f"{edge['id']}_open_diamond",
                "x": marker_x,
                "y": marker_y,
                "cx": marker_size,
                "cy": marker_size,
                "fill": "FFFFFF",
                "line_role": _line_role(edge_type),
                "line_width": max(9525, int((rel_def.line_width if rel_def else 12700) * 0.9)),
            })

        # Edge label (if any)
        doc_edge = edge_by_id.get(edge["id"])
        edge_label = _edge_auto_label(doc_edge) if doc_edge else None
        if edge_label:
            est_label_w = int(max(228600, min((len(edge_label) + 2) * font_size * 9000, 1600000)))
            label_cx = max(est_label_w, min(int(dx * 0.45), 1800000))
            label_cy = int(font_size * 12700 * 1.4)
            mid_x = int((start_x + end_x) / 2)
            mid_y = int((start_y + end_y) / 2)
            label_x, label_y = _place_label_avoiding_nodes(
                mid_x,
                mid_y,
                label_cx,
                label_cy,
                node_boxes,
                placed_label_boxes,
            )
            placed_label_boxes.append((label_x, label_y, label_cx, label_cy))
            shapes.append({
                "preset":    "rect",
                "name":      f"{edge['id']}_label",
                "x":         label_x,
                "y":         label_y,
                "cx":        label_cx,
                "cy":        label_cy,
                "no_fill":   True,
                "no_line":   True,
                "text":      edge_label,
                "font_size": max(7, font_size - 2),
                "text_role": "backgroundDark",
            })

    return shapes
