from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_ARCHIMATE_DIR = Path(__file__).resolve().parent.parent
if str(_ARCHIMATE_DIR) not in sys.path:
    sys.path.insert(0, str(_ARCHIMATE_DIR))

from core.elements import ELEMENT_REGISTRY
from core.relationships import REL_REGISTRY, RELATIONSHIP_ALIASES

SUPPORTED_NODE_TYPES: frozenset[str] = frozenset(ELEMENT_REGISTRY.keys())
SUPPORTED_EDGE_TYPES: frozenset[str] = frozenset(REL_REGISTRY.keys())
SUPPORTED_EDGE_INPUT_TYPES: frozenset[str] = frozenset(REL_REGISTRY.keys()) | frozenset(RELATIONSHIP_ALIASES.keys())


@dataclass(slots=True)
class ArchimateNode:
    id: str
    type: str
    label: str
    layer: str = "business"
    domain: str | None = None
    owner: str | None = None
    group: str | None = None
    importance: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ArchimateEdge:
    id: str
    type: str
    source: str
    target: str
    label: str | None = None
    access_type: str | None = None
    influence_sign: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ArchimateDocument:
    diagram_type: str
    nodes: list[ArchimateNode]
    edges: list[ArchimateEdge]
    title: str | None = None
    subtitle: str | None = None
    strict: bool = True
    topics: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


def validate_document_dict(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    if data.get("diagram_type") not in {"archimate-view", "business-process"}:
        errors.append("diagram_type must be 'archimate-view' or 'business-process'")

    nodes = data.get("nodes")
    edges = data.get("edges")
    if not isinstance(nodes, list) or not nodes:
        errors.append("nodes must be a non-empty list")
    if not isinstance(edges, list):
        errors.append("edges must be a list")
    if errors:
        return errors

    node_ids: set[str] = set()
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

    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            errors.append(f"edges[{index}] must be an object")
            continue
        edge_id = edge.get("id")
        edge_type = edge.get("type")
        source = edge.get("source")
        target = edge.get("target")
        if not edge_id:
            errors.append(f"edges[{index}].id is required")
        if edge_type not in SUPPORTED_EDGE_INPUT_TYPES:
            errors.append(f"edges[{index}].type is unsupported: {edge_type}")
        if source not in node_ids:
            errors.append(f"edges[{index}].source is unknown: {source}")
        if target not in node_ids:
            errors.append(f"edges[{index}].target is unknown: {target}")

    return errors
