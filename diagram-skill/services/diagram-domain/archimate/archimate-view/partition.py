from __future__ import annotations

from dataclasses import dataclass

from contract import ArchimateDocument


@dataclass(slots=True)
class PagePartition:
    key: str
    title: str
    node_ids: list[str]
    kind: str


def build_partitions(document: ArchimateDocument) -> list[PagePartition]:
    return [
        PagePartition(
            key="overview",
            title=document.title or "ArchiMate View",
            node_ids=[node.id for node in document.nodes],
            kind="overview",
        )
    ]
