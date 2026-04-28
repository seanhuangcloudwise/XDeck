"""Connector validation — preset, references, anchors, line properties, required fields."""

from __future__ import annotations

from ..constants import (
    REQUIRED_CONNECTOR_FIELDS,
    VALID_CONNECTOR_PRESETS,
    VALID_ANCHORS,
    VALID_DASH_STYLES,
    is_hex6,
)


def validate_connector(shape: dict, prefix: str, all_names: set[str],
                       errors: list[str], warnings: list[str]) -> None:
    # ── Required fields ───────────────────────────────────
    missing = REQUIRED_CONNECTOR_FIELDS - set(shape.keys())
    if missing:
        errors.append(f"{prefix}: missing required connector fields: {sorted(missing)}")

    # ── Connector preset ──────────────────────────────────
    cp = shape.get("connector_preset")
    if cp:
        upper_cp = str(cp).upper().replace("-", "_").replace(" ", "_")
        if cp not in VALID_CONNECTOR_PRESETS and upper_cp not in VALID_CONNECTOR_PRESETS:
            errors.append(f"{prefix}: unknown connector_preset {cp!r}")
    else:
        warnings.append(f"{prefix}: connector_preset not specified, will default to CURVE")

    # ── Source / target references ────────────────────────
    src = shape.get("source_name")
    tgt = shape.get("target_name")
    if not src:
        errors.append(f"{prefix}: connector missing source_name")
    elif src not in all_names:
        errors.append(f"{prefix}: source_name {src!r} not found in shape names")
    if not tgt:
        errors.append(f"{prefix}: connector missing target_name")
    elif tgt not in all_names:
        errors.append(f"{prefix}: target_name {tgt!r} not found in shape names")

    # ── Anchor indices ────────────────────────────────────
    for anchor_key in ("source_anchor_idx", "target_anchor_idx"):
        val = shape.get(anchor_key)
        if val is not None and int(val) not in VALID_ANCHORS:
            errors.append(f"{prefix}: {anchor_key}={val} must be 0-3")
    # Warn if anchors are missing but source/target exist (spec says anchored connectors need them)
    if src and tgt:
        if shape.get("source_anchor_idx") is None:
            warnings.append(f"{prefix}: source_anchor_idx missing — auto-anchor will be used")
        if shape.get("target_anchor_idx") is None:
            warnings.append(f"{prefix}: target_anchor_idx missing — auto-anchor will be used")

    # ── Line properties ───────────────────────────────────
    lc = shape.get("line_color")
    if lc is not None and not is_hex6(lc):
        errors.append(f"{prefix}: 'line_color' must be 6-digit hex, got {lc!r}")

    dash = shape.get("dash_style")
    if dash is not None and dash not in VALID_DASH_STYLES:
        errors.append(f"{prefix}: unknown dash_style {dash!r}")

    lw = shape.get("line_width")
    if lw is not None:
        if not isinstance(lw, (int, float)) or int(lw) < 0:
            errors.append(f"{prefix}: line_width must be a non-negative integer")
