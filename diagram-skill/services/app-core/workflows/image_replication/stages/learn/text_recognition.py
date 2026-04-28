"""TextRecognition stage: OCR text from source image into IR elements."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from workflows.image_replication.pipeline_contract import PipelineContext, StageResult
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class TextRecognitionStage(Stage):
    name = "text_recognition"

    def execute(self, ctx: PipelineContext) -> StageResult:
        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        try:
            import pytesseract
        except ImportError:
            return self._skip("pytesseract not installed")

        pages = ctx.raw_ir.get("pages", [])
        total_filled = 0

        for idx, page in enumerate(pages):
            src = ctx.source_images[idx] if idx < len(ctx.source_images) else Path("")
            if not src or not src.exists():
                continue

            img = cv2.imread(str(src))
            if img is None:
                continue
            img_h, img_w = img.shape[:2]
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

            slide_w = ctx.raw_ir.get("slide_width", 12_192_000)
            slide_h = ctx.raw_ir.get("slide_height", 6_858_000)
            scale = min(slide_w / img_w, slide_h / img_h)
            off_x = (slide_w - img_w * scale) / 2
            off_y = (slide_h - img_h * scale) / 2

            text_targets = [
                e for e in page.get("elements", []) if e.get("kind") in {"shape", "text_box"}
            ]
            for shape in text_targets:
                existing_text = (shape.get("text") or "").strip()
                if existing_text:
                    continue  # already has text, don't overwrite
                if not _should_attempt_ocr(shape, slide_w, slide_h):
                    continue

                # Convert EMU to pixel
                sx = shape.get("x", 0)
                sy = shape.get("y", 0)
                scx = shape.get("cx", 0)
                scy = shape.get("cy", 0)
                px_x = max(0, int((sx - off_x) / scale))
                px_y = max(0, int((sy - off_y) / scale))
                px_w = max(1, int(scx / scale))
                px_h = max(1, int(scy / scale))

                # Clamp to image bounds
                px_x2 = min(px_x + px_w, img_w)
                px_y2 = min(px_y + px_h, img_h)
                if px_x2 - px_x < 10 or px_y2 - px_y < 10:
                    continue

                roi = img_rgb[px_y:px_y2, px_x:px_x2]
                if not _looks_text_like(roi):
                    continue

                # Pre-process ROI for better OCR: upscale small regions, grayscale, threshold
                roi_pil = Image.fromarray(roi)
                roi_w, roi_h = roi_pil.size
                if roi_w < 100 or roi_h < 40:
                    factor = max(2, 100 // max(roi_w, 1))
                    roi_pil = roi_pil.resize((roi_w * factor, roi_h * factor), Image.LANCZOS)

                # OCR with Chinese + English
                try:
                    text = pytesseract.image_to_string(
                        roi_pil,
                        lang="chi_sim+eng",
                        config="--psm 6",
                    ).strip()
                except Exception:
                    # Fallback to English only
                    try:
                        text = pytesseract.image_to_string(
                            roi_pil,
                            lang="eng",
                            config="--psm 6",
                        ).strip()
                    except Exception:
                        text = ""

                # Clean up OCR noise
                text = _clean_ocr_text(text)
                if text:
                    shape["text"] = text
                    total_filled += 1

        ctx.add_evidence(self.name, "text_filled", f"{total_filled} shapes got OCR text")
        ctx.save_artifact(self.name, "ir_after_ocr", ctx.raw_ir)

        return self._ok(message=f"{total_filled} shape(s) filled with OCR text")


def _clean_ocr_text(text: str) -> str:
    """Remove common OCR artifacts."""
    if not text:
        return ""
    # Remove lines that are purely punctuation/symbols
    lines = []
    for line in text.split("\n"):
        cleaned = line.strip()
        if not cleaned:
            continue
        # Skip lines that are mostly noise characters
        alpha_count = sum(1 for c in cleaned if c.isalnum() or '\u4e00' <= c <= '\u9fff')
        if alpha_count < max(1, len(cleaned) * 0.3):
            continue
        lines.append(cleaned)
    return "\n".join(lines)


def _should_attempt_ocr(shape: dict, slide_w: int, slide_h: int) -> bool:
    if shape.get("kind") == "text_box":
        area = int(shape.get("cx", 0)) * int(shape.get("cy", 0))
        area_ratio = area / max(slide_w * slide_h, 1)
        height_ratio = int(shape.get("cy", 0)) / max(slide_h, 1)
        return 0.002 <= area_ratio <= 0.05 and 0.012 <= height_ratio <= 0.12

    extra = shape.get("extra") or {}
    role = str(extra.get("semantic_role") or "unknown")
    if role not in {"label", "node"}:
        return False

    area = int(shape.get("cx", 0)) * int(shape.get("cy", 0))
    area_ratio = area / max(slide_w * slide_h, 1)
    height_ratio = int(shape.get("cy", 0)) / max(slide_h, 1)
    width_ratio = int(shape.get("cx", 0)) / max(slide_w, 1)

    if area_ratio > 0.045:
        return False
    if height_ratio > 0.12:
        return False
    if width_ratio < 0.025 or height_ratio < 0.012:
        return False
    return True


def _looks_text_like(roi: np.ndarray) -> bool:
    if roi.size == 0:
        return False

    gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink_ratio = float(cv2.countNonZero(binary)) / max(binary.shape[0] * binary.shape[1], 1)
    if ink_ratio < 0.01 or ink_ratio > 0.35:
        return False

    component_count, _, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    valid_components = 0
    for idx in range(1, component_count):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        if 4 <= area <= 0.25 * binary.shape[0] * binary.shape[1]:
            valid_components += 1
    return valid_components >= 2
