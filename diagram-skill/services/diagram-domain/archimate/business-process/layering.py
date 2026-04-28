from __future__ import annotations

from dataclasses import dataclass

from contract import BusinessProcessDocument, BusinessProcessNode


LAYER_ORDER = {
    # Business
    "business_actor": 0,
    "business_role": 1,
    "business_process": 2,
    "business_event": 3,
    "business_service": 4,
    "grouping": 2,
    # Application
    "application_component": 5,
    "application_interface": 6,
    "application_service": 7,
    "application_data_object": 8,
    # Technology
    "technology_node": 9,
    "technology_artifact": 10,
    # Motivation/Strategy/Implementation (default buckets)
    "goal": 11,
    "driver": 11,
    "work_package": 12,
}

LAYER_INDEX_BY_NAME = {
    "business": 0,
    "application": 5,
    "technology": 9,
    "motivation": 11,
    "strategy": 12,
    "implementation": 13,
    "cross": 7,
}


@dataclass(slots=True)
class LayeredNode:
    node: BusinessProcessNode
    layer: int


def assign_layers(document: BusinessProcessDocument) -> list[LayeredNode]:
    layered: list[LayeredNode] = []
    for node in document.nodes:
        layer_rank = LAYER_ORDER.get(node.type)
        if layer_rank is None:
            layer_rank = LAYER_INDEX_BY_NAME.get(getattr(node, "layer", ""), 7)
        layered.append(LayeredNode(node=node, layer=layer_rank))
    return sorted(layered, key=lambda item: (item.layer, item.node.domain or "", item.node.label, item.node.id))
