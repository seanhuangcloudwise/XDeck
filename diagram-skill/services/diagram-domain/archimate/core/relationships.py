"""ArchiMate 3 relationship visual definitions.

Each RelationshipDef maps a relationship type id to its visual rendering:
- dash:      OOXML prstDash value (solid | dash | dot | lgDash | ...)
- head_type: OOXML arrowhead at the SOURCE end (none | triangle | arrow | diamond | oval | stealth)
- tail_type: OOXML arrowhead at the TARGET end
- line_width: stroke width in EMU

OOXML arrow types:
  "triangle" = filled/solid arrowhead
  "arrow"    = open/hollow arrowhead
  "stealth"  = narrow back-notched arrowhead
  "diamond"  = filled diamond (no open-diamond native in OOXML)
  "oval"     = filled circle
  "none"     = no arrowhead
"""
from __future__ import annotations

from dataclasses import dataclass

# EMU line widths (1pt = 12700 EMU)
_THIN   = 9525    # 0.75 pt — weak/passive relationships
_MEDIUM = 15875   # 1.25 pt — standard relationships
_THICK  = 19050   # 1.50 pt — strong/triggering flows


@dataclass(frozen=True)
class RelationshipDef:
    """Visual definition of an ArchiMate 3 relationship type."""

    id: str
    category: str    # structural | dependency | dynamic | other
    dash: str        # OOXML prstDash val  ("solid" = no element needed)
    head_type: str   # source-side arrowhead type
    tail_type: str   # target-side arrowhead type
    line_width: int  # EMU
    label: str       # human-readable name


REL_REGISTRY: dict[str, RelationshipDef] = {}


def _rel(
    id: str,
    category: str,
    dash: str,
    head_type: str,
    tail_type: str,
    weight: int,
    label: str,
) -> None:
    REL_REGISTRY[id] = RelationshipDef(
        id=id,
        category=category,
        dash=dash,
        head_type=head_type,
        tail_type=tail_type,
        line_width=weight,
        label=label,
    )


# ── Structural relationships ─────────────────────────────────────────────────
# Composition:  FILLED diamond at source, no target arrow
_rel("composition",         "structural", "solid",   "diamond",  "none",     _MEDIUM, "Composition")
# Aggregation:  diamond at source (OOXML has no native open-diamond; uses same diamond type)
_rel("aggregation",         "structural", "solid",   "diamond",  "none",     _MEDIUM, "Aggregation")
# Assignment:   filled circle (oval) at source + open arrow at target
_rel("assignment",          "structural", "solid",   "oval",     "arrow",    _MEDIUM, "Assignment")
# Realization:  dashed line + open arrow at target
_rel("realization",         "structural", "lgDash",  "none",     "arrow",    _MEDIUM, "Realization")
# Specialization: solid line + open arrow at target
_rel("specialization",      "structural", "solid",   "none",     "arrow",    _MEDIUM, "Specialization")

# ── Dependency relationships ─────────────────────────────────────────────────
# Serving:     solid line + open arrow at target
_rel("serving",             "dependency", "solid",   "none",     "arrow",    _MEDIUM, "Serving")
# Access:      dotted line + open arrow at target
_rel("access",              "dependency", "dot",     "none",     "arrow",    _THIN,   "Access")
# Influence:   dashed line + stealth (narrow) arrow at target
_rel("influence",           "dependency", "lgDash",  "none",     "stealth",  _THIN,   "Influence")
# Association (undirected):  solid line, no arrowheads
_rel("association",         "dependency", "solid",   "none",     "none",     _THIN,   "Association")
# Association (directed):   solid + open arrow at target
_rel("association_directed","dependency", "solid",   "none",     "arrow",    _THIN,   "Association (directed)")

# ── Dynamic relationships ────────────────────────────────────────────────────
# Triggering:  solid line + FILLED triangle at target (strong causal flow)
_rel("triggering",          "dynamic",    "solid",   "none",     "triangle", _THICK,  "Triggering")
# Flow:        dashed line + FILLED triangle at target
_rel("flow",                "dynamic",    "lgDash",  "none",     "triangle", _THICK,  "Flow")


# ── Professional aliases/variants (26 keys total) ──────────────────────────
# These aliases keep input compatibility while preserving a strict visual map.

# Structural aliases
_rel("serves",                 "dependency", "solid",  "none",    "arrow",    _MEDIUM, "Serving (alias)")
_rel("is_served_by",           "dependency", "solid",  "arrow",   "none",     _MEDIUM, "Serving (reverse)")
_rel("realizes",               "structural", "lgDash", "none",    "arrow",    _MEDIUM, "Realization (alias)")
_rel("is_realized_by",         "structural", "lgDash", "arrow",   "none",     _MEDIUM, "Realization (reverse)")
_rel("is_composed_of",         "structural", "solid",  "diamond", "none",     _MEDIUM, "Composition (reverse alias)")
_rel("is_aggregated_by",       "structural", "solid",  "diamond", "none",     _MEDIUM, "Aggregation (reverse alias)")
_rel("assigned_to",            "structural", "solid",  "oval",    "arrow",    _MEDIUM, "Assignment (alias)")

# Dependency and association variants
_rel("association_bidirectional", "dependency", "solid", "none", "none",      _THIN,   "Association (bidirectional)")
_rel("associated_with",        "dependency", "solid",  "none",    "none",     _THIN,   "Association (alias)")
_rel("associated_to",          "dependency", "solid",  "none",    "arrow",    _THIN,   "Association (directed alias)")
_rel("used_by",                "dependency", "solid",  "none",    "arrow",    _MEDIUM, "Used-by")
_rel("access_read",            "dependency", "dot",    "none",    "arrow",    _THIN,   "Access (read)")
_rel("access_write",           "dependency", "dot",    "none",    "arrow",    _THIN,   "Access (write)")
_rel("access_readwrite",       "dependency", "dot",    "none",    "arrow",    _THIN,   "Access (read/write)")
_rel("influence_positive",     "dependency", "lgDash", "none",    "stealth",  _THIN,   "Influence (+)")
_rel("influence_negative",     "dependency", "lgDash", "none",    "stealth",  _THIN,   "Influence (-)")

# Dynamic aliases
_rel("triggers",               "dynamic",    "solid",  "none",    "triangle", _THICK,  "Triggering (alias)")
_rel("is_triggered_by",        "dynamic",    "solid",  "triangle", "none",    _THICK,  "Triggering (reverse)")
_rel("flows_to",               "dynamic",    "lgDash", "none",    "triangle", _THICK,  "Flow (alias)")
_rel("is_flowed_to_by",        "dynamic",    "lgDash", "triangle", "none",    _THICK,  "Flow (reverse)")

# Other commonly used metamodel-oriented aliases
_rel("implements",             "structural", "lgDash", "none",    "arrow",    _MEDIUM, "Implementation (alias)")
_rel("refines",                "structural", "lgDash", "none",    "arrow",    _MEDIUM, "Refinement (alias)")
_rel("specializes",            "structural", "solid",  "none",    "arrow",    _MEDIUM, "Specialization (alias)")


RELATIONSHIP_ALIASES: dict[str, str] = {
    # Canonicalization for external inputs.
    "serves": "serving",
    "used_by": "serving",
    "associated_with": "association",
    "association_bidirectional": "association",
    "associated_to": "association_directed",
    "triggers": "triggering",
    "flows_to": "flow",
    "realizes": "realization",
    "implements": "realization",
    "refines": "realization",
    "specializes": "specialization",
    "assigned_to": "assignment",
    "access_read": "access",
    "access_write": "access",
    "access_readwrite": "access",
    "influence_positive": "influence",
    "influence_negative": "influence",
}


def resolve_relationship(edge_type: str) -> RelationshipDef | None:
    """Return relationship definition for a type or alias.

    If edge_type is an alias, return its canonical relationship definition.
    """
    if edge_type in REL_REGISTRY:
        return REL_REGISTRY[edge_type]
    canonical = RELATIONSHIP_ALIASES.get(edge_type)
    if canonical:
        return REL_REGISTRY.get(canonical)
    return None


def canonical_relationship_type(edge_type: str) -> str:
    """Return canonical relationship type for a given input type/alias."""
    return RELATIONSHIP_ALIASES.get(edge_type, edge_type)
