"""ArchiMate grouping container builder.

Builds dashed-border rectangle shape dicts that visually group nodes
belonging to the same domain.  Containers are rendered at the lowest
z-order (added to the shapes list before node shapes).
"""
from __future__ import annotations

# Minimum number of nodes a domain must have to receive a container.
_MIN_NODES_FOR_CONTAINER = 2

# Maximum font size for group label – keeps containers visually unobtrusive.
_MAX_GROUP_FONT = 10

# Padding around the bounding box of nodes in a group (EMU).
# ~9 pt — enough breathing room without overlapping adjacent groups.
_GROUP_PADDING = 114300


def build_group_containers(
    by_id: dict,      # {node_id: BusinessProcessNode}
    positions: dict,  # {node_id: PositionedNode}
    font_size: int,
) -> list[dict]:
    """Build grouping container shape dicts from the domain field.

    Groups nodes by their ``domain`` attribute.  Each group with
    >= _MIN_NODES_FOR_CONTAINER members gets a dashed rounded rect
    container drawn behind all node shapes.

    Args:
        by_id:     Map of node id → node dataclass.
        positions: Map of node id → PositionedNode (x/y/width/height in EMU).
        font_size: Font size from layout config (used to size the group label).

    Returns:
        Ordered list of container shape dicts (render before nodes for z-order).
    """
    domain_nodes: dict[str, list[str]] = {}
    for node_id, node in by_id.items():
        if node.domain and node_id in positions:
            domain_nodes.setdefault(node.domain, []).append(node_id)

    if not domain_nodes:
        return []

    label_height_emu = max(76200, int(font_size * 12700 * 1.5))
    containers: list[dict] = []

    for domain_name, node_ids in sorted(domain_nodes.items()):
        if len(node_ids) < _MIN_NODES_FOR_CONTAINER:
            continue

        min_x = min(positions[nid].x for nid in node_ids)
        min_y = min(positions[nid].y for nid in node_ids)
        max_x = max(positions[nid].x + positions[nid].width for nid in node_ids)
        max_y = max(positions[nid].y + positions[nid].height for nid in node_ids)

        containers.append(
            {
                "preset": "rect",
                "name": f"group_{domain_name}",
                "x": int(min_x - _GROUP_PADDING),
                "y": int(min_y - _GROUP_PADDING - label_height_emu),
                "cx": int(max_x - min_x + 2 * _GROUP_PADDING),
                "cy": int(max_y - min_y + 2 * _GROUP_PADDING + label_height_emu),
                "no_fill": True,
                "line_color": "AAAAAA",
                "line_width": 9525,       # 0.75 pt
                "dash_style": "lgDash",
                "text": domain_name,
                "font_size": min(max(7, font_size - 1), _MAX_GROUP_FONT),
                "text_anchor": "t",       # text at top of the box
                "text_align": "l",        # left-aligned
            }
        )

    return containers
