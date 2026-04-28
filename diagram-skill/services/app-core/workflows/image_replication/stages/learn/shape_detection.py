"""ShapeDetection stage: discover shapes from source image via OpenCV."""

from __future__ import annotations

from pathlib import Path

from workflows.image_replication.pipeline_contract import PipelineContext, StageResult
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class ShapeDetectionStage(Stage):
    name = "shape_detection"

    def execute(self, ctx: PipelineContext) -> StageResult:
        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        from workflows.image_replication.cv_pil_extract_enhanced import (
            extract_rectangles_enhanced,
            sample_colors,
            postprocess_rects,
            convert_to_emu,
            rgb_to_hex,
            is_near_white,
            dedupe_overlapping_rects,
        )

        pages = ctx.raw_ir.get("pages", [])
        total_detected = 0

        for idx, page in enumerate(pages):
            # Skip pages that already have shapes
            existing_shapes = [e for e in page.get("elements", []) if e.get("kind") == "shape"]
            if existing_shapes:
                continue

            src = ctx.source_images[idx] if idx < len(ctx.source_images) else Path("")
            if not src or not src.exists():
                continue

            import cv2
            img = cv2.imread(str(src))
            if img is None:
                continue
            img_h, img_w = img.shape[:2]

            # Detect rectangles
            rects = extract_rectangles_enhanced(str(src))
            if not rects:
                continue
            sample_colors(str(src), rects)
            rects = postprocess_rects(rects, img_w, img_h, str(src))
            rects = dedupe_overlapping_rects(rects)
            convert_to_emu(rects, img_w, img_h)

            # Convert detected rects to IR elements
            elements = page.get("elements", [])
            for i, r in enumerate(rects, 1):
                preset = "roundRect" if r.corner_type == "rounded" and r.roundness_score >= 0.4 else "rect"
                fill = rgb_to_hex(r.fill_rgb) if r.fill_rgb and not is_near_white(r.fill_rgb) else None
                line_color = rgb_to_hex(r.border_rgb) if r.border_rgb else None

                el = {
                    "kind": "shape",
                    "name": f"detected_{i}",
                    "preset": preset,
                    "x": int(r.x_emu),
                    "y": int(r.y_emu),
                    "cx": int(r.cx_emu),
                    "cy": int(r.cy_emu),
                    "text": "",
                }
                if fill:
                    el["fill"] = fill
                if line_color:
                    el["line_color"] = line_color
                elements.append(el)

            page["elements"] = elements
            total_detected += len(rects)

        ctx.add_evidence(self.name, "shapes_detected", f"{total_detected} shapes from CV")
        ctx.save_artifact(self.name, "ir_after_detection", ctx.raw_ir)

        return self._ok(message=f"{total_detected} shape(s) detected from image")
