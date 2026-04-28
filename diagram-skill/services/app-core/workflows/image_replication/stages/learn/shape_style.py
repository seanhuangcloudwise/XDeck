"""ShapeStyle stage: enhance shape fill, border, corner type from source image."""

from __future__ import annotations

from pathlib import Path

from workflows.image_replication.pipeline_contract import PipelineContext, StageResult
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class ShapeStyleStage(Stage):
    name = "shape_style"

    def execute(self, ctx: PipelineContext) -> StageResult:
        if not ctx.request.delivery.enhance_shapes:
            return self._skip("enhance_shapes disabled")

        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        from workflows.image_replication.cv_pil_extract_enhanced import enhance_shape_styles

        total_enhanced = 0
        pages = ctx.raw_ir.get("pages", [])

        for idx, page in enumerate(pages):
            src = ctx.source_images[idx] if idx < len(ctx.source_images) else Path("")
            if not src or not src.exists():
                continue

            # Build a single-page doc wrapper that enhance_shape_styles expects
            single_doc = {
                "slide_width": ctx.raw_ir.get("slide_width", 12192000),
                "slide_height": ctx.raw_ir.get("slide_height", 6858000),
                "pages": [page],
            }
            try:
                count = enhance_shape_styles(single_doc, str(src))
            except Exception as e:
                ctx.add_evidence(self.name, "shape_style_error",
                                 f"page {idx}: {type(e).__name__}: {e}")
                continue

            if count > 0:
                total_enhanced += count
                # Write back enhanced page
                pages[idx] = single_doc["pages"][0]

        ctx.add_evidence(self.name, "shapes_enhanced", f"{total_enhanced} shapes updated")
        ctx.save_artifact(self.name, "ir_after_shape_style", ctx.raw_ir)

        return self._ok(message=f"{total_enhanced} shape(s) enhanced")
