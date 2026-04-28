from __future__ import annotations

from dataclasses import dataclass

from contract import BusinessProcessDocument, BusinessProcessNode


@dataclass(slots=True)
class PagePartition:
    key: str
    title: str
    node_ids: list[str]
    kind: str


def build_partitions(document: BusinessProcessDocument) -> list[PagePartition]:
    # 强制所有节点都在一页（overview）
    overview = PagePartition(
        key="overview",
        title=document.title or "Business Process Overview",
        node_ids=[node.id for node in document.nodes],
        kind="overview",
    )
    return [overview]
