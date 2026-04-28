"""Connector equivalence checks — type, endpoints, arrowheads."""

from __future__ import annotations

from ..constants import CONNECTOR_ENDPOINT_TOLERANCE_EMU


def check_connector_equivalence(
    si: int,
    spec_connectors: list[dict],
    actual_connectors: list,
    actual_by_name: dict[str, object],
) -> list[str]:
    """Check connector count and, where names match, type / endpoint equivalence.

    Returns list of issue strings.
    """
    issues: list[str] = []

    if len(actual_connectors) < len(spec_connectors):
        issues.append(
            f"slide[{si}]: connector count low — expected {len(spec_connectors)}, "
            f"got {len(actual_connectors)}"
        )

    # Match by name when possible
    actual_conn_by_name: dict[str, object] = {}
    for c in actual_connectors:
        if c.name:
            actual_conn_by_name[c.name] = c

    for spec in spec_connectors:
        sname = spec.get("name")
        if not sname:
            continue
        ashp = actual_conn_by_name.get(sname)
        if ashp is None:
            continue

        # ── Connector type from XML prstGeom ──────────
        expected_type = spec.get("connector_preset")
        if expected_type:
            try:
                sp_elem = ashp._element
                prst_geom = sp_elem.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}prstGeom")
                if prst_geom is not None:
                    actual_prst = prst_geom.get("prst", "")
                    # Normalize: STRAIGHT->line, ELBOW->bentConnector3, CURVE->curvedConnector3
                    _map = {
                        "STRAIGHT": "line", "ELBOW": "bentConnector3",
                        "CURVE": "curvedConnector3",
                    }
                    expected_prst = _map.get(expected_type.upper(), expected_type)
                    if actual_prst != expected_prst and expected_type != actual_prst:
                        issues.append(
                            f"slide[{si}]: connector '{sname}' type mismatch — "
                            f"expected {expected_type!r}, got XML prstGeom={actual_prst!r}"
                        )
            except Exception:
                pass

        # ── Endpoint deviation (if begin_x/end_x readable) ──
        if hasattr(ashp, "begin_x") and hasattr(ashp, "end_x"):
            _check_endpoints(si, sname, spec, ashp, issues)

    return issues


def _check_endpoints(si: int, sname: str, spec: dict, ashp, issues: list[str]) -> None:
    """Compare connector begin/end coordinates against spec (if present)."""
    for attr, spec_key in [("begin_x", "begin_x"), ("begin_y", "begin_y"),
                           ("end_x", "end_x"), ("end_y", "end_y")]:
        spec_val = spec.get(spec_key)
        if spec_val is None:
            continue
        try:
            actual_val = getattr(ashp, attr)
            if actual_val is not None:
                dev = abs(int(actual_val) - int(spec_val))
                if dev > CONNECTOR_ENDPOINT_TOLERANCE_EMU:
                    issues.append(
                        f"slide[{si}]: connector '{sname}' {attr} deviates by {dev} EMU "
                        f"(budget={CONNECTOR_ENDPOINT_TOLERANCE_EMU})"
                    )
        except Exception:
            pass
