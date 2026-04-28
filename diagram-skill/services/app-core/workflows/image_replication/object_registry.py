"""PPT-native object registry and preset normalization helpers."""

from __future__ import annotations

from dataclasses import dataclass

from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE, MSO_CONNECTOR_TYPE


PPT_OBJECT_KINDS = (
    "shape",
    "connector",
    "text_box",
    "picture",
    "group",
    "table",
    "chart",
    "smartart",
    "line",
    "freeform",
)

SEMANTIC_ROLES = (
    "container",
    "label",
    "node",
    "decoration",
    "unknown",
)


@dataclass(frozen=True)
class ShapePresetDef:
    canonical: str
    enum_name: str
    enum_value: int


@dataclass(frozen=True)
class ConnectorPresetDef:
    canonical: str
    enum_name: str
    enum_value: int


_SHAPE_ALIAS_TO_ENUM = {
    "rect": "RECTANGLE",
    "rectangle": "RECTANGLE",
    "roundrect": "ROUNDED_RECTANGLE",
    "roundedrectangle": "ROUNDED_RECTANGLE",
    "ellipse": "OVAL",
    "oval": "OVAL",
    "diamond": "DIAMOND",
    "triangle": "ISOSCELES_TRIANGLE",
    "righttriangle": "RIGHT_TRIANGLE",
    "parallelogram": "PARALLELOGRAM",
    "trapezoid": "TRAPEZOID",
    "hexagon": "HEXAGON",
    "octagon": "OCTAGON",
    "pentagon": "PENTAGON",
    "chevron": "CHEVRON",
    "cube": "CUBE",
    "can": "CAN",
    "star4": "STAR_4_POINT",
    "star5": "STAR_5_POINT",
    "star6": "STAR_6_POINT",
    "star8": "STAR_8_POINT",
    "lightningbolt": "LIGHTNING_BOLT",
    "foldedcorner": "FOLDED_CORNER",
}

_CONNECTOR_ALIAS_TO_ENUM = {
    "straightconnector1": "STRAIGHT",
    "bentconnector2": "ELBOW",
    "bentconnector3": "ELBOW",
    "bentconnector4": "ELBOW",
    "bentconnector5": "ELBOW",
    "curvedconnector2": "CURVE",
    "curvedconnector3": "CURVE",
    "curvedconnector4": "CURVE",
    "curvedconnector5": "CURVE",
    "straight": "STRAIGHT",
    "elbow": "ELBOW",
    "curve": "CURVE",
}

SHAPE_REGISTRY = {
    item.name: ShapePresetDef(canonical=item.name, enum_name=item.name, enum_value=int(item.value))
    for item in MSO_AUTO_SHAPE_TYPE
}

CONNECTOR_REGISTRY = {
    item.name: ConnectorPresetDef(canonical=item.name, enum_name=item.name, enum_value=int(item.value))
    for item in MSO_CONNECTOR_TYPE
    if item.name != "MIXED"
}


def normalize_shape_preset(value: str | None) -> str:
    if not value:
        return "RECTANGLE"
    raw = str(value).strip()
    if raw in SHAPE_REGISTRY:
        return raw
    upper = raw.upper()
    if upper in SHAPE_REGISTRY:
        return upper
    compact = raw.replace("_", "").replace("-", "").replace(" ", "").lower()
    enum_name = _SHAPE_ALIAS_TO_ENUM.get(compact)
    if enum_name and enum_name in SHAPE_REGISTRY:
        return enum_name
    return "RECTANGLE"


def normalize_connector_preset(value: str | None) -> str:
    if not value:
        return "STRAIGHT"
    raw = str(value).strip()
    if raw in CONNECTOR_REGISTRY:
        return raw
    upper = raw.upper()
    if upper in CONNECTOR_REGISTRY:
        return upper
    compact = raw.replace("_", "").replace("-", "").replace(" ", "").lower()
    enum_name = _CONNECTOR_ALIAS_TO_ENUM.get(compact)
    if enum_name and enum_name in CONNECTOR_REGISTRY:
        return enum_name
    return "STRAIGHT"


def is_valid_kind(value: str | None) -> bool:
    return str(value) in PPT_OBJECT_KINDS


def is_valid_semantic_role(value: str | None) -> bool:
    return value is None or str(value) in SEMANTIC_ROLES