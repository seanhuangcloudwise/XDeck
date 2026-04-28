"""IR contract for image-replication workflow phase 1."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

ElementKind = Literal["shape", "picture", "text_box", "connector"]

_KNOWN_KEYS = {
    "kind", "x", "y", "cx", "cy", "name", "preset", "text", "font_name", "font_size",
    "fill", "line_color", "line_width", "text_color", "image_path", "image_data",
    "source_name", "target_name", "connector_preset", "source_anchor_idx", "target_anchor_idx",
    "extra",
}


def _collect_extra(raw: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for k, v in raw.items():
        if k not in _KNOWN_KEYS:
            result[k] = v
    if isinstance(raw.get("extra"), dict):
        result.update(raw["extra"])
    return result


@dataclass
class ReplicationElement:
    kind: ElementKind
    x: int
    y: int
    cx: int
    cy: int
    name: str | None = None
    preset: str | None = None
    text: str | None = None
    font_name: str | None = None
    font_size: float | None = None
    fill: str | None = None
    line_color: str | None = None
    line_width: int | None = None
    text_color: str | None = None
    image_path: str | None = None
    image_data: str | None = None
    source_name: str | None = None
    target_name: str | None = None
    connector_preset: str | None = None
    source_anchor_idx: int | None = None
    target_anchor_idx: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ReplicationElement":
        kind = str(raw.get("kind", "picture"))
        if kind not in {"shape", "picture", "text_box", "connector"}:
            raise ValueError(f"Unsupported element kind: {kind}")

        return cls(
            kind=kind,  # type: ignore[arg-type]
            x=int(raw.get("x", 0)),
            y=int(raw.get("y", 0)),
            cx=int(raw.get("cx", 914400)),
            cy=int(raw.get("cy", 914400)),
            name=raw.get("name"),
            preset=raw.get("preset"),
            text=raw.get("text"),
            font_name=raw.get("font_name"),
            font_size=float(raw["font_size"]) if raw.get("font_size") is not None else None,
            fill=raw.get("fill"),
            line_color=raw.get("line_color"),
            line_width=int(raw["line_width"]) if raw.get("line_width") is not None else None,
            text_color=raw.get("text_color"),
            image_path=raw.get("image_path"),
            image_data=raw.get("image_data"),
            source_name=raw.get("source_name"),
            target_name=raw.get("target_name"),
            connector_preset=raw.get("connector_preset"),
            source_anchor_idx=int(raw["source_anchor_idx"]) if raw.get("source_anchor_idx") is not None else None,
            target_anchor_idx=int(raw["target_anchor_idx"]) if raw.get("target_anchor_idx") is not None else None,
            extra=_collect_extra(raw),
        )


@dataclass
class ReplicationPage:
    elements: list[ReplicationElement]
    source_image: str | None = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ReplicationPage":
        elements_raw = raw.get("elements") or []
        elements = [ReplicationElement.from_dict(item) for item in elements_raw]
        return cls(elements=elements, source_image=raw.get("source_image"))


@dataclass
class ReplicationDocument:
    pages: list[ReplicationPage]
    slide_width: int = 12192000
    slide_height: int = 6858000
    background_color: str = "FFFFFF"

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ReplicationDocument":
        pages_raw = raw.get("pages") or []
        pages = [ReplicationPage.from_dict(item) for item in pages_raw]
        return cls(
            pages=pages,
            slide_width=int(raw.get("slide_width", 12192000)),
            slide_height=int(raw.get("slide_height", 6858000)),
            background_color=str(raw.get("background_color", "FFFFFF")),
        )
