"""CV-based geometry extraction and coordinate refinement.

Phase 1: extract candidate bounding boxes from source image
to refine Vision-estimated coordinates.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class CandidateBox:
    """Axis-aligned bounding box detected from image."""
    x: int
    y: int
    w: int
    h: int
    area: int
    contour_idx: int


def extract_candidate_boxes(
    image_path: str,
    min_area: int = 2000,
    max_area_ratio: float = 0.8,
) -> list[CandidateBox]:
    """Extract rectangular candidate regions from a diagram image.

    Returns bounding boxes in pixel coordinates.
    """
    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(f"Cannot read image: {image_path}")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150)

    # Dilate to close small gaps in edges
    kernel = np.ones((3, 3), np.uint8)
    edges = cv2.dilate(edges, kernel, iterations=1)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    img_h, img_w = img.shape[:2]
    img_area = img_h * img_w
    max_area = int(img_area * max_area_ratio)

    boxes: list[CandidateBox] = []
    for idx, contour in enumerate(contours):
        x, y, w, h = cv2.boundingRect(contour)
        area = w * h
        if area < min_area or area > max_area:
            continue
        boxes.append(CandidateBox(x=x, y=y, w=w, h=h, area=area, contour_idx=idx))

    # Sort by area descending (largest first)
    boxes.sort(key=lambda b: b.area, reverse=True)
    return boxes


def pixel_to_emu(
    px: int, py: int, pw: int, ph: int,
    img_w: int, img_h: int,
    slide_w: int = 12192000, slide_h: int = 6858000,
) -> tuple[int, int, int, int]:
    """Convert pixel coordinates to EMU coordinates.

    Use uniform scaling to preserve source aspect ratio and center the
    rendered content (letterbox/pillarbox) in the target slide.
    """
    scale = min(slide_w / img_w, slide_h / img_h)
    used_w = int(img_w * scale)
    used_h = int(img_h * scale)
    offset_x = (slide_w - used_w) // 2
    offset_y = (slide_h - used_h) // 2

    return (
        int(offset_x + px * scale),
        int(offset_y + py * scale),
        int(pw * scale),
        int(ph * scale),
    )


def get_image_dimensions(image_path: str) -> tuple[int, int]:
    """Return (width, height) in pixels."""
    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(f"Cannot read image: {image_path}")
    h, w = img.shape[:2]
    return w, h


def refine_element_coordinates(
    elements: list[dict],
    candidate_boxes: list[CandidateBox],
    img_w: int,
    img_h: int,
    slide_w: int = 12192000,
    slide_h: int = 6858000,
    snap_threshold_emu: int = 200000,
) -> list[dict]:
    """Snap Vision-estimated element coordinates to nearest CV candidate box.

    For each element, find the closest matching candidate box by center distance.
    If within threshold, replace with CV-derived coordinates for pixel accuracy.
    """
    # Convert candidate boxes to EMU
    emu_boxes = []
    for box in candidate_boxes:
        ex, ey, ew, eh = pixel_to_emu(box.x, box.y, box.w, box.h, img_w, img_h, slide_w, slide_h)
        emu_boxes.append({"x": ex, "y": ey, "cx": ew, "cy": eh, "area": ew * eh})

    refined = []
    for elem in elements:
        if elem.get("kind") in ("connector", "text_box"):
            refined.append(elem)
            continue

        ex = elem.get("x", 0)
        ey = elem.get("y", 0)
        ecx = elem.get("cx", 0)
        ecy = elem.get("cy", 0)
        e_center_x = ex + ecx // 2
        e_center_y = ey + ecy // 2

        best_dist = float("inf")
        best_box = None

        for box in emu_boxes:
            bx = box["x"] + box["cx"] // 2
            by = box["y"] + box["cy"] // 2
            dist = ((e_center_x - bx) ** 2 + (e_center_y - by) ** 2) ** 0.5
            if dist < best_dist:
                best_dist = dist
                best_box = box

        if best_box is not None and best_dist <= snap_threshold_emu:
            elem = dict(elem)
            elem["x"] = best_box["x"]
            elem["y"] = best_box["y"]
            elem["cx"] = best_box["cx"]
            elem["cy"] = best_box["cy"]

        refined.append(elem)

    return refined
