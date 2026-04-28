"""Render stage: convert final IR dict to editable PPTX via PptxGenerator."""

from __future__ import annotations

from pathlib import Path

from workflows.image_replication.pipeline_contract import PipelineContext, StageResult
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class RenderStage(Stage):
    name = "render"

    def execute(self, ctx: PipelineContext) -> StageResult:
        if ctx.raw_ir is None:
            return self._fail("No IR to render")

        from workflows.image_replication.contract import ReplicationDocument
        from workflows.image_replication.ir_to_slidespec import replication_ir_to_slide_specs
        from pptx_engine import PptxGenerator

        document = ReplicationDocument.from_dict(ctx.raw_ir)
        if not document.pages:
            return self._fail("IR has 0 pages")

        slide_specs = replication_ir_to_slide_specs(document)
        generator = PptxGenerator()

        output = Path(ctx.request.output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        result_path = generator.generate_white_canvas(
            slide_specs=slide_specs,
            output_path=output,
            slide_width=document.slide_width,
            slide_height=document.slide_height,
            background_color=document.background_color,
        )

        ctx.add_evidence(self.name, "pptx_rendered", str(result_path))
        return self._ok(message=f"PPTX → {result_path}")
