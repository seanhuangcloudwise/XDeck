"""Fusion solve stage: merge LLM/CV outputs and enforce connector validity."""

from __future__ import annotations

from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class FusionSolveStage(Stage):
    name = "fusion_solve"

    def execute(self, ctx: PipelineContext):
        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        dropped = 0
        for page in ctx.raw_ir.get("pages", []):
            elements = page.get("elements", [])
            shape_names = {e.get("name") for e in elements if e.get("kind") == "shape"}
            filtered = []
            for el in elements:
                if el.get("kind") != "connector":
                    filtered.append(el)
                    continue
                src = el.get("source_name")
                tgt = el.get("target_name")
                if src in shape_names and tgt in shape_names:
                    filtered.append(el)
                else:
                    dropped += 1
            page["elements"] = filtered

        ctx.runtime["fusion_solve"] = {"dropped_invalid_connectors": dropped}
        ctx.save_artifact(self.name, "ir_after_fusion", ctx.raw_ir)
        return self._ok(message=f"fusion solve dropped {dropped} invalid connector(s)")
