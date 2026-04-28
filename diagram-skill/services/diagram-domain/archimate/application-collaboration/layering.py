from __future__ import annotations

from dataclasses import dataclass

from contract import ApplicationCollaborationDocument, ApplicationCollaborationNode


LAYER_ORDER = {
    "application_component": 0,
    "application_interface": 1,
    "application_service": 2,
    "data_object": 3,
    "grouping": 1,
}


@dataclass(slots=True)
class LayeredNode:
    node: ApplicationCollaborationNode
    layer: int


def assign_layers(document: ApplicationCollaborationDocument) -> list[LayeredNode]:
    layered = [LayeredNode(node=node, layer=LAYER_ORDER[node.type]) for node in document.nodes]
    return sorted(layered, key=lambda item: (item.layer, item.node.domain or "", item.node.label, item.node.id))
