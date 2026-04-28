"""ArchiMate element icon overlay builder.

Each icon is a small OOXML shape (prstGeom) overlaid at the top-right
corner of the parent element box. Icons use white fill and a thin dark
border to stand out against any layer background color.

Icon map (icon_id → OOXML prstGeom preset):
  person       → ellipse          (actor, role, stakeholder)
  gear         → star8            (process, function — gear-like approximation)
  interaction  → star4            (interaction elements)
  lightning    → lightningBolt    (event elements)
  service      → roundRect        (service elements)
  document     → foldedCorner     (object, representation, deliverable)
  cube         → cube             (technology node, device)
  cylinder     → can              (artifact, data object)
  component    → rect             (application component — simplified)
  interface    → ellipse          (interface — ball connector)
  collab       → star6            (collaboration)
  goal_star    → star5            (goal)
  driver       → diamond          (driver)
"""
from __future__ import annotations

# Maps icon_id → OOXML prstGeom preset name
_ICON_PRESET_MAP: dict[str, str] = {
    "person":     "ellipse",
    "gear":       "star8",
    "interaction":"star4",
    "lightning":  "lightningBolt",
    "service":    "roundRect",
    "document":   "foldedCorner",
    "cube":       "cube",
    "cylinder":   "can",
    "component":  "rect",
    "interface":  "ellipse",
    "collab":     "star6",
    "goal_star":  "star5",
    "driver":     "diamond",
}


def build_icon(
    icon_id: str,
    node_id: str,
    x: int,
    y: int,
    size: int,
) -> list[dict]:
    """Build an icon overlay shape dict for a given element.

    Args:
        icon_id:  Key from ICON_PRESET_MAP.
        node_id:  Parent node id (used for unique shape name).
        x, y:     Top-left position in EMU.
        size:     Square icon side length in EMU.

    Returns:
        A list with one shape dict (empty list if icon_id is unknown).
    """
    preset = _ICON_PRESET_MAP.get(icon_id)
    if not preset:
        return []

    return [
        {
            "preset": preset,
            "name": f"icon_{node_id}",
            "x": int(x),
            "y": int(y),
            "cx": int(size),
            "cy": int(size),
            "fill": "FFFFFF",           # white fill to contrast against node background
            "line_role": "backgroundDark",  # thin dark border (resolved from manifest)
            "line_width": 6350,         # ~0.5 pt
            "text": None,
            "font_size": 7,
        }
    ]
