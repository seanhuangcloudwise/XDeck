"""ArchiMate layer-to-color-role mapping.

Maps ElementDef.color_role → TemplateManifest semantic role key.

The manifest provides shape1–shape6 and backgroundDark etc.
This module assigns each layer's primary/light variant to those roles.

Template light-cyan role mapping (informational):
  shape1 = #00CCD7  cyan            → business primary
  shape2 = #67E0E6  light cyan      → business light / strategy
  shape3 = #23C1E0  sky blue        → motivation
  shape4 = #55CED4  teal            → application light / implementation
  shape5 = #5B9BD5  blue            → application primary
  shape6 = #70AD47  green           → technology
  backgroundDark = #44546A dark navy → cross-cutting / junction
"""
from __future__ import annotations

# Maps color_role (from ElementDef) → manifest semantic role key
FILL_ROLE_MAP: dict[str, str] = {
    # Business layer
    "business":         "shape1",
    "business_light":   "shape2",
    "business_event":   "shape1",
    # Application layer
    "application":      "shape5",
    "application_light":"shape4",
    "application_event":"shape5",
    # Technology layer
    "technology":       "shape6",
    "technology_light": "shape6",
    # Motivation layer
    "motivation":       "shape3",
    "motivation_light": "shape4",
    # Strategy layer
    "strategy":         "shape2",
    # Implementation layer
    "implementation":   "shape3",
    # Cross-cutting
    "cross":            "backgroundDark",
    "junction":         "backgroundDark",
}


def get_fill_role(color_role: str) -> str:
    """Return the manifest semantic role key for a given element color_role."""
    return FILL_ROLE_MAP.get(color_role, "shape1")
