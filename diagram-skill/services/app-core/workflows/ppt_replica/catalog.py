"""PPT shape/connector/style catalog for LLM reference.

CLI usage:
    python -m services.app_core.workflows.ppt_replica.catalog
    python -m services.app_core.workflows.ppt_replica.catalog --json
"""

from __future__ import annotations

import json
import sys

from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE, MSO_CONNECTOR_TYPE


# ── Shape presets ─────────────────────────────────────────────────

_SHAPE_CATEGORIES: dict[str, list[str]] = {
    "basic": [
        "RECTANGLE", "ROUNDED_RECTANGLE", "OVAL", "DIAMOND",
        "ISOSCELES_TRIANGLE", "RIGHT_TRIANGLE", "PARALLELOGRAM",
        "TRAPEZOID", "HEXAGON", "OCTAGON", "PENTAGON",
        "CROSS", "CUBE", "CAN", "DONUT", "NO_SYMBOL",
        "PLAQUE", "FOLDED_CORNER", "FRAME", "BEVEL",
    ],
    "flowchart": [
        "FLOWCHART_PROCESS", "FLOWCHART_DECISION",
        "FLOWCHART_DATA", "FLOWCHART_PREDEFINED_PROCESS",
        "FLOWCHART_INTERNAL_STORAGE", "FLOWCHART_DOCUMENT",
        "FLOWCHART_MULTIDOCUMENT", "FLOWCHART_TERMINATOR",
        "FLOWCHART_PREPARATION", "FLOWCHART_MANUAL_INPUT",
        "FLOWCHART_MANUAL_OPERATION", "FLOWCHART_CONNECTOR",
        "FLOWCHART_OFFPAGE_CONNECTOR", "FLOWCHART_CARD",
        "FLOWCHART_PUNCHED_TAPE", "FLOWCHART_SUMMING_JUNCTION",
        "FLOWCHART_OR", "FLOWCHART_COLLATE", "FLOWCHART_SORT",
        "FLOWCHART_EXTRACT", "FLOWCHART_MERGE",
        "FLOWCHART_STORED_DATA", "FLOWCHART_DELAY",
        "FLOWCHART_SEQUENTIAL_ACCESS_STORAGE",
        "FLOWCHART_MAGNETIC_DISK", "FLOWCHART_DIRECT_ACCESS_STORAGE",
        "FLOWCHART_DISPLAY", "FLOWCHART_ALTERNATE_PROCESS",
    ],
    "block_arrows": [
        "RIGHT_ARROW", "LEFT_ARROW", "UP_ARROW", "DOWN_ARROW",
        "LEFT_RIGHT_ARROW", "UP_DOWN_ARROW",
        "BENT_ARROW", "U_TURN_ARROW", "CURVED_RIGHT_ARROW",
        "CURVED_LEFT_ARROW", "CURVED_UP_ARROW", "CURVED_DOWN_ARROW",
        "STRIPED_RIGHT_ARROW", "NOTCHED_RIGHT_ARROW",
        "CHEVRON", "RIGHT_ARROW_CALLOUT",
        "CIRCULAR_ARROW",
    ],
    "stars_banners": [
        "STAR_4_POINT", "STAR_5_POINT", "STAR_6_POINT",
        "STAR_7_POINT", "STAR_8_POINT", "STAR_10_POINT",
        "STAR_12_POINT", "STAR_16_POINT", "STAR_24_POINT",
        "STAR_32_POINT", "EXPLOSION_1", "EXPLOSION_2",
        "HORIZONTAL_SCROLL", "VERTICAL_SCROLL",
        "WAVE", "DOUBLE_WAVE", "RIBBON", "RIBBON_2",
    ],
    "callouts": [
        "LINE_CALLOUT_1", "LINE_CALLOUT_2",
        "LINE_CALLOUT_3", "LINE_CALLOUT_4",
        "WEDGE_RECTANGLE_CALLOUT", "WEDGE_ROUND_RECTANGLE_CALLOUT",
        "WEDGE_ELLIPSE_CALLOUT", "CLOUD_CALLOUT",
    ],
    "other": [
        "HEART", "LIGHTNING_BOLT", "SUN", "MOON", "CLOUD",
        "ARC", "BLOCK_ARC", "PIE", "CHORD",
        "SMILEY_FACE", "ACTION_BUTTON_HOME",
    ],
}


def get_shape_presets() -> dict[str, int]:
    """Return {name: enum_value} for all MSO_AUTO_SHAPE_TYPE members."""
    catalog: dict[str, int] = {}
    for member in MSO_AUTO_SHAPE_TYPE:
        if member.name and not member.name.startswith("_"):
            catalog[member.name] = int(member.value)
    return catalog


def get_shape_categories() -> dict[str, list[str]]:
    """Return categorized shape names. Only includes names that exist in the enum."""
    all_names = set(get_shape_presets().keys())
    result: dict[str, list[str]] = {}
    categorized: set[str] = set()
    for cat, names in _SHAPE_CATEGORIES.items():
        valid = [n for n in names if n in all_names]
        if valid:
            result[cat] = valid
            categorized.update(valid)
    uncategorized = sorted(all_names - categorized)
    if uncategorized:
        result["uncategorized"] = uncategorized
    return result


def get_connector_presets() -> dict[str, str]:
    """Return connector presets and their engine aliases.

    Keys are canonical enum names, values are the engine alias
    that pptx_engine._CONNECTOR_MAP accepts.
    """
    return {
        "STRAIGHT": "straightConnector1",
        "ELBOW": "bentConnector3",
        "CURVE": "curvedConnector3",
    }


def get_dash_styles() -> dict[str, str]:
    """Return dash style keys accepted by pptx_engine."""
    return {
        "dot": "Round dots",
        "dash": "Short dashes",
        "lgDash": "Long dashes",
        "sysDash": "System dashes",
    }


def get_anchor_map() -> dict[int, str]:
    """Return anchor index → direction."""
    return {0: "top", 1: "left", 2: "bottom", 3: "right"}


# ── CLI ───────────────────────────────────────────────────────────

def print_catalog_json() -> None:
    data = {
        "shapes": get_shape_presets(),
        "shape_categories": get_shape_categories(),
        "connectors": get_connector_presets(),
        "dash_styles": get_dash_styles(),
        "anchors": {str(k): v for k, v in get_anchor_map().items()},
    }
    json.dump(data, sys.stdout, indent=2)
    print()


def print_catalog_text() -> None:
    categories = get_shape_categories()
    total = sum(len(v) for v in categories.values())
    print(f"=== PPT Shape Catalog ({total} presets) ===\n")
    for cat, names in categories.items():
        print(f"  [{cat}] ({len(names)} shapes)")
        for name in names:
            print(f"    - {name}")
        print()

    print("=== Connector Presets ===")
    for canon, alias in get_connector_presets().items():
        print(f"  {canon}  (engine alias: {alias})")

    print("\n=== Dash Styles ===")
    for key, desc in get_dash_styles().items():
        print(f"  {key}: {desc}")

    print("\n=== Anchor Indices ===")
    for idx, direction in get_anchor_map().items():
        print(f"  {idx} = {direction}")


if __name__ == "__main__":
    if "--json" in sys.argv:
        print_catalog_json()
    else:
        print_catalog_text()
