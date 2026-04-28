"""Picture element validation — image data, geometry."""

from __future__ import annotations


def validate_picture(shape: dict, prefix: str, slide_w: int, slide_h: int,
                     errors: list[str], warnings: list[str]) -> None:
    if not shape.get("image_path") and not shape.get("image_data"):
        errors.append(f"{prefix}: picture needs image_path or image_data")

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
