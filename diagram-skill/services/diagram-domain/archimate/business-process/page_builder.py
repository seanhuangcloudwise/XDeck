from __future__ import annotations

from contract import BusinessProcessDocument
from layout import compute_layout
from partition import build_partitions
from render import render_page


def build_slide_specs(document: BusinessProcessDocument, content_area=None) -> list[dict]:
    slides: list[dict] = []
    for page in build_partitions(document):
        layout_result = compute_layout(document, page, content_area=content_area)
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