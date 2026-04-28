"""Dynamic shape catalog for phase-1 prompt/validation alignment."""

from __future__ import annotations

from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE


def list_shape_catalog() -> dict[str, int]:
    catalog: dict[str, int] = {}
    for member in MSO_AUTO_SHAPE_TYPE:
        catalog[str(member.name)] = int(member.value)
    return catalog
