from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from contract import (
    ApplicationCollaborationDocument,
    ApplicationCollaborationEdge,
    ApplicationCollaborationNode,
    validate_document_dict,
)


def load_document(path: str | Path) -> ApplicationCollaborationDocument:
    with open(path, encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    errors = validate_document_dict(raw)
    if errors:
        raise ValueError("Invalid application-collaboration input:\n- " + "\n- ".join(errors))

    nodes = [
        ApplicationCollaborationNode(
            id=item["id"],
            type=item["type"],
            label=item["label"],
            domain=item.get("domain"),
            owner=item.get("owner"),
            group=item.get("group"),
            importance=item.get("importance"),
            metadata=_extra_fields(item, {"id", "type", "label", "domain", "owner", "group", "importance"}),
        )
        for item in raw["nodes"]
    ]
    edges = [
        ApplicationCollaborationEdge(
            id=item["id"],
            type=item["type"],
            source=item["source"],
            target=item["target"],
            label=item.get("label"),
            metadata=_extra_fields(item, {"id", "type", "source", "target", "label"}),
        )
        for item in raw["edges"]
    ]

    return ApplicationCollaborationDocument(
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
