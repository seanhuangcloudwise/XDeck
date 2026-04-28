from __future__ import annotations

from contract import ApplicationCollaborationDocument
from layout import compute_layout
from partition import build_partitions
from render import render_page


def build_slide_specs(document: ApplicationCollaborationDocument) -> list[dict]:
    slides: list[dict] = []
    for page in build_partitions(document):
        layout_result = compute_layout(document, page)
        slides.append(
            {
                "layout_type": "titleOnly",
                "content": {
                    "title": page.title,
                },
                "shapes": render_page(document, layout_result),
                "meta": {
                    "page_kind": page.kind,
                    "page_key": page.key,
                },
            }
        )
    return slides