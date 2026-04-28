"""Shared constants and preset registries for ppt_replica workflow."""

from __future__ import annotations

import re

from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE

try:
    from .catalog import get_connector_presets, get_dash_styles
except ImportError:
    from catalog import get_connector_presets, get_dash_styles

# ── Regex ─────────────────────────────────────────────────────────

HEX6 = re.compile(r"^[0-9A-Fa-f]{6}$")

# ── Canvas defaults ───────────────────────────────────────────────

DEFAULT_SLIDE_WIDTH = 12_192_000
DEFAULT_SLIDE_HEIGHT = 6_858_000

# ── Error budget (from spec.yaml precision_definition) ────────────

POSITION_TOLERANCE_EMU = 12_000
SIZE_TOLERANCE_EMU = 12_000
CONNECTOR_ENDPOINT_TOLERANCE_EMU = 18_000
LINE_WIDTH_TOLERANCE_EMU = 1_270

# ── Valid shape types ─────────────────────────────────────────────

VALID_SHAPE_TYPES = {"node", "connector", "picture"}

# ── Shape preset registry ────────────────────────────────────────

VALID_PRESETS: set[str] = set()
for _member in MSO_AUTO_SHAPE_TYPE:
    if _member.name and not _member.name.startswith("_"):
        VALID_PRESETS.add(_member.name)

ENGINE_PRESET_ALIASES = {
    "rect", "roundRect", "ellipse", "diamond", "cube", "can",
    "star4", "star5", "star6", "star8", "lightningBolt", "foldedCorner",
}
VALID_PRESETS.update(ENGINE_PRESET_ALIASES)

# ── Connector preset registry ────────────────────────────────────

VALID_CONNECTOR_PRESETS: set[str] = set()
VALID_CONNECTOR_PRESETS.update(get_connector_presets().keys())
VALID_CONNECTOR_PRESETS.update(get_connector_presets().values())
VALID_CONNECTOR_PRESETS.update({
    "bentConnector2", "bentConnector4", "bentConnector5",
    "curvedConnector2", "curvedConnector4", "curvedConnector5",
})

# ── Dash / anchor ─────────────────────────────────────────────────

VALID_DASH_STYLES = set(get_dash_styles().keys())
VALID_ANCHORS = {0, 1, 2, 3}

# ── Required fields (from spec.yaml object_contract) ─────────────

REQUIRED_NODE_FIELDS = {"shape_type", "preset", "x", "y", "cx", "cy", "name"}
REQUIRED_CONNECTOR_FIELDS = {"shape_type", "connector_preset", "source_name", "target_name", "name"}


# ── Helpers ───────────────────────────────────────────────────────

def is_hex6(value: str | None) -> bool:
    return value is not None and bool(HEX6.match(str(value)))


def suggest_preset(name: str) -> str | None:
    """Return the closest MSO_AUTO_SHAPE_TYPE name, or None."""
    normalized = str(name).upper().replace("-", "_").replace(" ", "_")
    for member in MSO_AUTO_SHAPE_TYPE:
        if member.name and member.name.startswith(normalized):
            return member.name
    for member in MSO_AUTO_SHAPE_TYPE:
        if member.name and normalized in member.name:
            return member.name
    return None
