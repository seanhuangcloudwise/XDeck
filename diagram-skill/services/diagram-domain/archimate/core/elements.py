"""ArchiMate 3 element registry.

Defines every supported element type with its visual properties:
shape_preset (OOXML prstGeom), icon_id (for corner icon overlay),
and color_role (used to look up fill color from manifest).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ElementDef:
    """Definition of an ArchiMate 3 element type."""

    id: str
    layer: str          # business|application|technology|motivation|strategy|implementation|cross
    label: str          # Display name
    shape_preset: str   # OOXML prstGeom for the main shape
    icon_id: str | None  # Key into icon builder registry; None = no icon
    color_role: str     # Semantic color role key (see colors.py)


ELEMENT_REGISTRY: dict[str, ElementDef] = {}


def _reg(
    id: str,
    layer: str,
    label: str,
    shape_preset: str,
    icon_id: str | None,
    color_role: str,
) -> None:
    ELEMENT_REGISTRY[id] = ElementDef(
        id=id,
        layer=layer,
        label=label,
        shape_preset=shape_preset,
        icon_id=icon_id,
        color_role=color_role,
    )


# ── Business Layer ──────────────────────────────────────────────────────────
# Active structure elements
_reg("business_actor",          "business", "Business Actor",          "roundRect",  "person",     "business")
_reg("business_role",           "business", "Business Role",           "roundRect",  "person",     "business")
_reg("business_collaboration",  "business", "Business Collaboration",  "roundRect",  "collab",     "business")
_reg("business_interface",      "business", "Business Interface",      "roundRect",  "interface",  "business_light")
# Behavioral elements
_reg("business_process",        "business", "Business Process",        "rect",       "gear",       "business")
_reg("business_function",       "business", "Business Function",       "rect",       "gear",       "business")
_reg("business_interaction",    "business", "Business Interaction",    "rect",       "interaction","business")
_reg("business_event",          "business", "Business Event",          "rect",       "lightning",  "business_event")
_reg("business_service",        "business", "Business Service",        "roundRect",  "service",    "business_light")
# Passive structure elements
_reg("business_object",         "business", "Business Object",         "rect",       "document",   "business_light")
_reg("business_representation", "business", "Business Representation", "rect",       "document",   "business_light")
_reg("business_meaning",        "business", "Business Meaning",        "roundRect",  None,         "business_light")
_reg("business_product",        "business", "Business Product",        "rect",       None,         "business")

# ── Application Layer ───────────────────────────────────────────────────────
# Active structure
_reg("application_component",    "application", "Application Component",    "rect",      "component",   "application")
_reg("application_collaboration","application", "App Collaboration",         "rect",      "collab",      "application_light")
_reg("application_interface",    "application", "Application Interface",     "roundRect", "interface",   "application_light")
# Behavioral
_reg("application_function",     "application", "Application Function",      "rect",      "gear",        "application")
_reg("application_interaction",  "application", "Application Interaction",   "rect",      "interaction", "application_light")
_reg("application_process",      "application", "Application Process",       "rect",      "gear",        "application")
_reg("application_event",        "application", "Application Event",         "rect",      "lightning",   "application_event")
_reg("application_service",      "application", "Application Service",       "roundRect", "service",     "application_light")
# Passive structure
_reg("application_data_object",  "application", "Data Object",               "rect",      "cylinder",    "application_light")

# ── Technology Layer ────────────────────────────────────────────────────────
# Active structure
_reg("technology_node",          "technology", "Technology Node",            "rect",      "cube",        "technology")
_reg("technology_device",        "technology", "Device",                     "rect",      "cube",        "technology")
_reg("technology_system_software","technology","System Software",             "rect",      "gear",        "technology")
_reg("technology_collaboration", "technology", "Tech Collaboration",         "rect",      "collab",      "technology_light")
_reg("technology_interface",     "technology", "Technology Interface",       "roundRect", "interface",   "technology_light")
# Infrastructure
_reg("technology_path",          "technology", "Path",                       "rect",      None,          "technology_light")
_reg("technology_comm_network",  "technology", "Communication Network",      "rect",      None,          "technology_light")
# Behavioral
_reg("technology_function",      "technology", "Technology Function",        "rect",      "gear",        "technology")
_reg("technology_interaction",   "technology", "Technology Interaction",     "rect",      "interaction", "technology_light")
_reg("technology_process",       "technology", "Technology Process",         "rect",      "gear",        "technology")
_reg("technology_service",       "technology", "Technology Service",         "roundRect", "service",     "technology_light")
# Passive structure
_reg("technology_artifact",      "technology", "Artifact",                   "rect",      "cylinder",    "technology_light")

# ── Motivation Layer ────────────────────────────────────────────────────────
_reg("stakeholder",              "motivation", "Stakeholder",                "roundRect", "person",      "motivation")
_reg("driver",                   "motivation", "Driver",                     "rect",      "driver",      "motivation")
_reg("assessment",               "motivation", "Assessment",                 "rect",      None,          "motivation")
_reg("goal",                     "motivation", "Goal",                       "roundRect", "goal_star",   "motivation_light")
_reg("outcome",                  "motivation", "Outcome",                    "roundRect", None,          "motivation_light")
_reg("principle",                "motivation", "Principle",                  "roundRect", None,          "motivation_light")
_reg("requirement",              "motivation", "Requirement",                "rect",      None,          "motivation")
_reg("constraint",               "motivation", "Constraint",                 "rect",      None,          "motivation")
_reg("value",                    "motivation", "Value",                      "roundRect", None,          "motivation_light")

# ── Strategy Layer ──────────────────────────────────────────────────────────
_reg("resource",                 "strategy",   "Resource",                   "roundRect", None,          "strategy")
_reg("capability",               "strategy",   "Capability",                 "roundRect", None,          "strategy")
_reg("value_stream",             "strategy",   "Value Stream",               "rect",      None,          "strategy")
_reg("course_of_action",         "strategy",   "Course of Action",           "rect",      None,          "strategy")

# ── Implementation & Migration Layer ────────────────────────────────────────
_reg("work_package",             "implementation", "Work Package",           "rect",      None,          "implementation")
_reg("deliverable",              "implementation", "Deliverable",            "rect",      "document",    "implementation")
_reg("implementation_event",     "implementation", "Implementation Event",   "rect",      "lightning",   "implementation")
_reg("plateau",                  "implementation", "Plateau",                "rect",      None,          "implementation")
_reg("gap",                      "implementation", "Gap",                    "rect",      None,          "implementation")

# ── Cross-cutting ───────────────────────────────────────────────────────────
_reg("location",                 "cross",  "Location",     "roundRect",  None,  "cross")
_reg("grouping",                 "cross",  "Grouping",     "rect",       None,  "cross")
_reg("junction_and",             "cross",  "AND Junction", "ellipse",    None,  "junction")
_reg("junction_or",              "cross",  "OR Junction",  "ellipse",    None,  "junction")
