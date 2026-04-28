from __future__ import annotations

from dataclasses import dataclass

from contract import ApplicationCollaborationDocument
from layering import assign_layers
from partition import PagePartition
from presets import OVERVIEW_LAYOUT, TOPIC_LAYOUT


@dataclass(slots=True)
class PositionedNode:
    id: str
    x: int
    y: int
    width: int
    height: int


@dataclass(slots=True)
class LayoutResult:
    page: PagePartition
    nodes: list[PositionedNode]
    edges: list[dict]
    config: dict


def compute_layout(document: ApplicationCollaborationDocument, page: PagePartition) -> LayoutResult:
    layered = [item for item in assign_layers(document) if item.node.id in set(page.node_ids)]
    config = OVERVIEW_LAYOUT if page.kind == "overview" else TOPIC_LAYOUT

    nodes: list[PositionedNode] = []
    x_step = 185
    y_step = 105
    layer_counts: dict[int, int] = {}
    for item in layered:
        row = layer_counts.get(item.layer, 0)
        layer_counts[item.layer] = row + 1
        width = 130 if item.node.type == "application_interface" else 150
        height = 44 if item.node.type == "data_object" else 50
        nodes.append(
            PositionedNode(
                id=item.node.id,
                x=80 + item.layer * x_step,
                y=100 + row * y_step,
                width=width,
                height=height,
            )
        )

    edges = [
        {"id": edge.id, "type": edge.type, "source": edge.source, "target": edge.target}
        for edge in document.edges
        if edge.source in page.node_ids and edge.target in page.node_ids
    ]
    return LayoutResult(page=page, nodes=nodes, edges=edges, config=config)
