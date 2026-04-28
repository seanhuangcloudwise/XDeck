"""IR assembly stage: final normalization before render."""

from __future__ import annotations

from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class IrAssemblyStage(Stage):
    name = "ir_assembly"

    def execute(self, ctx: PipelineContext):
        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        # Ensure required top-level keys
        ctx.raw_ir.setdefault("slide_width", 12_192_000)
        ctx.raw_ir.setdefault("slide_height", 6_858_000)
        ctx.raw_ir.setdefault("background_color", "FFFFFF")
        ctx.raw_ir.setdefault("pages", [])

        # Final field normalization
        for page in ctx.raw_ir["pages"]:
            page.setdefault("elements", [])
            for el in page["elements"]:
                if el.get("kind") == "shape":
                    el.setdefault("preset", "RECTANGLE")
                    el.setdefault("text", "")
                if el.get("kind") == "connector":
                    el.setdefault("connector_preset", "STRAIGHT")
                    el.setdefault("source_anchor_idx", 3)
                    el.setdefault("target_anchor_idx", 1)

        ctx.save_artifact(self.name, "final_ir", ctx.raw_ir)
        return self._ok(message="final IR assembled")
