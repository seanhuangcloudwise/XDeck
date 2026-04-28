from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Make the archimate/ parent importable so `from core.X import Y` works.
_ARCHIMATE_DIR = Path(__file__).resolve().parent.parent
if str(_ARCHIMATE_DIR) not in sys.path:
    sys.path.insert(0, str(_ARCHIMATE_DIR))

from core.elements import ELEMENT_REGISTRY
from core.relationships import REL_REGISTRY, RELATIONSHIP_ALIASES

# All element types supported by the engine (derived from registry).
SUPPORTED_NODE_TYPES: frozenset[str] = frozenset(ELEMENT_REGISTRY.keys())

# All relationship types supported by the engine (derived from registry).
SUPPORTED_EDGE_TYPES: frozenset[str] = frozenset(REL_REGISTRY.keys())

# Include aliases so users can provide relationship synonyms in input YAML.
SUPPORTED_EDGE_INPUT_TYPES: frozenset[str] = frozenset(REL_REGISTRY.keys()) | frozenset(RELATIONSHIP_ALIASES.keys())

# Strict-mode edge-pair rules that apply only to the original business-layer
# subset.  Cross-layer or new element types skip this check.
_STRICT_BUSINESS_TYPES = frozenset({
    "business_actor", "business_role", "business_process",
    "business_event", "business_service",
})

VALID_EDGE_PAIRS = frozenset({
    ("business_actor",   "assignment",  "business_role"),
    ("business_role",    "assignment",  "business_process"),
    ("business_event",   "triggering",  "business_process"),
    ("business_process", "triggering",  "business_process"),
    ("business_process", "triggering",  "business_event"),
    ("business_process", "serving",     "business_service"),
})


@dataclass(slots=True)
class BusinessProcessNode:
    id: str
    type: str
    label: str
    layer: str = "business"           # auto-populated from ELEMENT_REGISTRY
    domain: str | None = None
    owner: str | None = None
    group: str | None = None
    importance: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class BusinessProcessEdge:
    id: str
    type: str
    source: str
    target: str
    label: str | None = None
    access_type: str | None = None    # r | w | rw  (for access relationships)
    influence_sign: str | None = None  # + | - | label (for influence relationships)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class BusinessProcessDocument:
    diagram_type: str
    nodes: list[BusinessProcessNode]
    edges: list[BusinessProcessEdge]
    title: str | None = None
    subtitle: str | None = None
    strict: bool = True
    topics: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


def validate_document_dict(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    if data.get("diagram_type") != "business-process":
        errors.append("diagram_type must be 'business-process'")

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
        edge_id = edge.get("id")
        edge_type = edge.get("type")
        source = edge.get("source")
        target = edge.get("target")
        if not edge_id:
            errors.append(f"edges[{index}].id is required")
        if edge_type not in SUPPORTED_EDGE_INPUT_TYPES:
            errors.append(f"edges[{index}].type is unsupported: {edge_type}")
        if source not in node_types:
            errors.append(f"edges[{index}].source is unknown: {source}")
        if target not in node_types:
            errors.append(f"edges[{index}].target is unknown: {target}")
        # Strict pair-validation only for known business-layer element pairs.
        canonical_edge_type = RELATIONSHIP_ALIASES.get(edge_type, edge_type)
        if source in node_types and target in node_types and canonical_edge_type in SUPPORTED_EDGE_TYPES:
            src_type = node_types[source]
            tgt_type = node_types[target]
            if src_type in _STRICT_BUSINESS_TYPES and tgt_type in _STRICT_BUSINESS_TYPES:
                triple = (src_type, canonical_edge_type, tgt_type)
                if triple not in VALID_EDGE_PAIRS:
                    errors.append(f"invalid edge pair: {triple}")

    return errors
