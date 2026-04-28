from __future__ import annotations

from dataclasses import dataclass

from contract import ApplicationCollaborationDocument, ApplicationCollaborationNode


@dataclass(slots=True)
class PagePartition:
    key: str
    title: str
    node_ids: list[str]
    kind: str


def build_partitions(document: ApplicationCollaborationDocument) -> list[PagePartition]:
    overview = PagePartition(
        key="overview",
        title=document.title or "Application Collaboration Overview",
        node_ids=[node.id for node in document.nodes],
        kind="overview",
    )

    if len(document.nodes) < 16 and len(document.edges) < 22:
        return [overview]

    grouped: dict[str, list[ApplicationCollaborationNode]] = {}
    for node in document.nodes:
        domain = node.domain or "Ungrouped"
        grouped.setdefault(domain, []).append(node)

    topics = [
        PagePartition(
            key=f"topic-{index + 1}",
            title=domain,
            node_ids=[node.id for node in nodes],
            kind="topic",
        )
        for index, (domain, nodes) in enumerate(sorted(grouped.items())[:3])
    ]
    return [overview, *topics]
