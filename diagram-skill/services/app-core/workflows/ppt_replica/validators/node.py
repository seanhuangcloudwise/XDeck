"""Node shape validation — preset, geometry, color, text, required fields."""

from __future__ import annotations

from ..constants import (
    REQUIRED_NODE_FIELDS,
    VALID_PRESETS,
    VALID_DASH_STYLES,
    is_hex6,
    suggest_preset,
)


def validate_node(shape: dict, prefix: str, slide_w: int, slide_h: int,
                  errors: list[str], warnings: list[str]) -> None:
    # ── Required fields ───────────────────────────────────
    missing = REQUIRED_NODE_FIELDS - set(shape.keys())
    if missing:
        errors.append(f"{prefix}: missing required node fields: {sorted(missing)}")

    # ── Preset ────────────────────────────────────────────
    preset = shape.get("preset", "RECTANGLE")
    upper = str(preset).upper().replace("-", "_").replace(" ", "_")
    if preset not in VALID_PRESETS and upper not in VALID_PRESETS:
        errors.append(f"{prefix}: unknown preset {preset!r}")
        suggestion = suggest_preset(preset)
        if suggestion:
            warnings.append(f"{prefix}: did you mean '{suggestion}'?")

    # ── Geometry ──────────────────────────────────────────
    _validate_geometry(shape, prefix, slide_w, slide_h, errors, warnings)

    # ── Colors ────────────────────────────────────────────
    _validate_colors(shape, prefix, errors)

    # ── Line properties ───────────────────────────────────
    dash = shape.get("dash_style")
    if dash is not None and dash not in VALID_DASH_STYLES:
        errors.append(f"{prefix}: unknown dash_style {dash!r}")

    lw = shape.get("line_width")
    if lw is not None:
        if not isinstance(lw, (int, float)) or int(lw) < 0:
            errors.append(f"{prefix}: line_width must be a non-negative integer")

    # ── Text properties ───────────────────────────────────
    _validate_text(shape, prefix, warnings)


def _validate_geometry(shape: dict, prefix: str, slide_w: int, slide_h: int,
                       errors: list[str], warnings: list[str]) -> None:
    for key in ("x", "y", "cx", "cy"):
        val = shape.get(key)
        if val is None:
            continue
        if not isinstance(val, (int, float)):
            errors.append(f"{prefix}: '{key}' must be a number, got {type(val).__name__}")
            continue
        ival = int(val)
        if ival < 0:
            errors.append(f"{prefix}: '{key}' must be >= 0, got {ival}")
        if key == "x" and ival > slide_w:
            warnings.append(f"{prefix}: x={ival} exceeds slide_width={slide_w}")
        if key == "y" and ival > slide_h:
            warnings.append(f"{prefix}: y={ival} exceeds slide_height={slide_h}")
        if key == "cx" and ival + int(shape.get("x", 0)) > slide_w + 100_000:
            warnings.append(f"{prefix}: shape right edge overflows slide")
        if key == "cy" and ival + int(shape.get("y", 0)) > slide_h + 100_000:
            warnings.append(f"{prefix}: shape bottom edge overflows slide")


def _validate_colors(shape: dict, prefix: str, errors: list[str]) -> None:
    for key in ("fill", "line_color", "text_color"):
        val = shape.get(key)
        if val is not None and not is_hex6(val):
            errors.append(f"{prefix}: '{key}' must be 6-digit hex without #, got {val!r}")


def _validate_text(shape: dict, prefix: str, warnings: list[str]) -> None:
    fs = shape.get("font_size")
    if fs is not None:
        try:
            fsf = float(fs)
            if fsf < 4 or fsf > 144:
                warnings.append(f"{prefix}: font_size={fsf} outside normal range [4, 144]")
        except (TypeError, ValueError):
            warnings.append(f"{prefix}: font_size={fs!r} is not a number")
