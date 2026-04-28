"""Document-level validation: canvas dimensions, background, slide list."""

from __future__ import annotations

from ..constants import DEFAULT_SLIDE_WIDTH, DEFAULT_SLIDE_HEIGHT, is_hex6


def validate_document(data: dict, errors: list[str], warnings: list[str]) -> bool:
    """Validate top-level document fields. Returns False if slides are missing."""
    slide_w = data.get("slide_width", DEFAULT_SLIDE_WIDTH)
    slide_h = data.get("slide_height", DEFAULT_SLIDE_HEIGHT)

    if not isinstance(slide_w, int) or slide_w <= 0:
        errors.append(f"slide_width must be a positive integer, got {slide_w!r}")
    if not isinstance(slide_h, int) or slide_h <= 0:
        errors.append(f"slide_height must be a positive integer, got {slide_h!r}")

    bg = data.get("background_color")
    if bg is not None and not is_hex6(bg):
        errors.append(f"background_color must be 6-digit hex without #, got {bg!r}")

    slides = data.get("slides")
    if not isinstance(slides, list) or len(slides) == 0:
        errors.append("'slides' must be a non-empty list")
        return False

    return True
