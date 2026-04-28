from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


SUPPORTED_NODE_TYPES = {
    "application_component",
    "application_interface",
    "application_service",
    "data_object",
    "grouping",
}

SUPPORTED_EDGE_TYPES = {
    "serving",
    "flow",
    "access",
    "association",
}

VALID_EDGE_PAIRS = {
    ("application_component", "serving", "application_interface"),
    ("application_component", "association", "application_interface"),
    ("application_interface", "serving", "application_service"),
    ("application_component", "serving", "application_service"),
    ("application_service", "access", "data_object"),
    ("application_service", "flow", "data_object"),
    ("application_component", "flow", "application_component"),
    ("application_component", "association", "application_component"),
}


@dataclass(slots=True)
class ApplicationCollaborationNode:
    id: str
    type: str
    label: str
    domain: str | None = None
    owner: str | None = None
    group: str | None = None
    importance: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ApplicationCollaborationEdge:
    id: str
    type: str
    source: str
    target: str
    label: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ApplicationCollaborationDocument:
    diagram_type: str
    nodes: list[ApplicationCollaborationNode]
    edges: list[ApplicationCollaborationEdge]
    title: str | None = None
    subtitle: str | None = None
    strict: bool = True
    topics: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


def validate_document_dict(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    if data.get("diagram_type") != "application-collaboration":
        errors.append("diagram_type must be 'application-collaboration'")

    nodes = data.get("nodes")
    edges = data.get("edges")
    if not isinstance(nodes, list) or not nodes:
        errors.append("nodes must be a non-empty list")
    if not isinstance(edges, list):
        errors.append("edges must be a list")
    if errors:
        return errors

    node_ids: set[str] = set()
    node_types: dict[str, str] = {}
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"nodes[{index}] must be an object")
            continue
        node_id = node.get("id")
        node_type = node.get("type")
        label = node.get("label")
        if not node_id:
            errors.append(f"nodes[{index}].id is required")
        elif node_id in node_ids:
            errors.append(f"duplicate node id: {node_id}")
        else:
            node_ids.add(node_id)
        if node_type not in SUPPORTED_NODE_TYPES:
            errors.append(f"nodes[{index}].type is unsupported: {node_type}")
        if not label:
            errors.append(f"nodes[{index}].label is required")
        if node_id and node_type:
            node_types[node_id] = node_type

    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            errors.append(f"edges[{index}] must be an object")
            continue
        edge_type = edge.get("type")
        source = edge.get("source")
        target = edge.get("target")
        if not edge.get("id"):
            errors.append(f"edges[{index}].id is required")
        if edge_type not in SUPPORTED_EDGE_TYPES:
            errors.append(f"edges[{index}].type is unsupported: {edge_type}")
        if source not in node_types:
            errors.append(f"edges[{index}].source is unknown: {source}")
        if target not in node_types:
            errors.append(f"edges[{index}].target is unknown: {target}")
        if source in node_types and target in node_types and edge_type in SUPPORTED_EDGE_TYPES:
            triple = (node_types[source], edge_type, node_types[target])
            if triple not in VALID_EDGE_PAIRS:
                errors.append(f"invalid edge pair: {triple}")

    return errors
