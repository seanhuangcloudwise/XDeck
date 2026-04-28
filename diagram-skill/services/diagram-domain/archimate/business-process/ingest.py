from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from contract import (
    BusinessProcessDocument,
    BusinessProcessEdge,
    BusinessProcessNode,
    validate_document_dict,
)
from core.elements import ELEMENT_REGISTRY


def load_document(path: str | Path) -> BusinessProcessDocument:
    with open(path, encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    errors = validate_document_dict(raw)
    if errors:
        raise ValueError("Invalid business-process input:\n- " + "\n- ".join(errors))

    nodes = [
        BusinessProcessNode(
            id=item["id"],
            type=item["type"],
            label=item["label"],
            layer=ELEMENT_REGISTRY[item["type"]].layer if item.get("type") in ELEMENT_REGISTRY else "business",
            domain=item.get("domain"),
            owner=item.get("owner"),
            group=item.get("group"),
            importance=item.get("importance"),
            metadata=_extra_fields(
                item,
                {"id", "type", "label", "domain", "owner", "group", "importance"},
            ),
        )
        for item in raw["nodes"]
    ]
    edges = [
        BusinessProcessEdge(
            id=item["id"],
            type=item["type"],
            source=item["source"],
            target=item["target"],
            label=item.get("label"),
            access_type=item.get("access_type"),
            influence_sign=item.get("influence_sign"),
            metadata=_extra_fields(
                item,
                {"id", "type", "source", "target", "label", "access_type", "influence_sign"},
            ),
        )
        for item in raw["edges"]
    ]

    return BusinessProcessDocument(
        diagram_type=raw["diagram_type"],
        nodes=nodes,
        edges=edges,
        title=raw.get("title"),
        subtitle=raw.get("subtitle"),
        strict=bool(raw.get("strict", True)),
        topics=dict(raw.get("topics") or {}),
        meta=dict(raw.get("meta") or {}),
    )


def _extra_fields(data: dict[str, Any], known: set[str]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if key not in known}
