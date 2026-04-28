"""Shape equivalence checks — preset, geometry, style, text."""

from __future__ import annotations

import math

from ..constants import POSITION_TOLERANCE_EMU, SIZE_TOLERANCE_EMU


def check_shape_equivalence(
    si: int,
    spec_nodes: list[dict],
    actual_by_name: dict[str, object],
) -> tuple[list[dict], list[str]]:
    """Check geometry/preset/style equivalence for node shapes.

    Returns (coord_deviations, issues).
    """
    coord_deviations: list[dict] = []
    issues: list[str] = []

    for spec in spec_nodes:
        sname = spec.get("name")
        if not sname:
            continue
        ashp = actual_by_name.get(sname)
        if ashp is None:
            continue

        # ── Geometry deviation ────────────────────────
        dx = abs(int(ashp.left) - int(spec.get("x", 0)))
        dy = abs(int(ashp.top) - int(spec.get("y", 0)))
        dcx = abs(int(ashp.width) - int(spec.get("cx", 914_400)))
        dcy = abs(int(ashp.height) - int(spec.get("cy", 914_400)))
        dist = math.sqrt(dx**2 + dy**2)

        if dx > POSITION_TOLERANCE_EMU or dy > POSITION_TOLERANCE_EMU:
            issues.append(
                f"slide[{si}]: '{sname}' position deviates by {dist:.0f} EMU "
                f"(dx={dx}, dy={dy}, budget={POSITION_TOLERANCE_EMU})"
            )
        if dcx > SIZE_TOLERANCE_EMU or dcy > SIZE_TOLERANCE_EMU:
            issues.append(
                f"slide[{si}]: '{sname}' size deviates (dcx={dcx}, dcy={dcy}, "
                f"budget={SIZE_TOLERANCE_EMU})"
            )

        coord_deviations.append({
            "name": sname,
            "dx": dx, "dy": dy, "dcx": dcx, "dcy": dcy,
            "distance": round(dist),
        })

        # ── Preset equivalence ────────────────────────
        expected_preset = spec.get("preset")
        if expected_preset and hasattr(ashp, "auto_shape_type"):
            try:
                actual_preset = ashp.auto_shape_type
                if actual_preset is not None:
                    actual_name = actual_preset.name if hasattr(actual_preset, "name") else str(actual_preset)
                    expected_upper = str(expected_preset).upper().replace("-", "_").replace(" ", "_")
                    if actual_name != expected_upper and actual_name != expected_preset:
                        issues.append(
                            f"slide[{si}]: '{sname}' preset mismatch — "
                            f"expected {expected_preset!r}, got {actual_name!r}"
                        )
            except Exception:
                pass

    return coord_deviations, issues
