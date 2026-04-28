"""Regression stage: lightweight metrics for quality gate and cost-aware retries."""

from __future__ import annotations

from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class RegressionStage(Stage):
    name = "regression"

    def execute(self, ctx: PipelineContext):
        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        total_shapes = 0
        total_connectors = 0
        text_shapes = 0
        for page in ctx.raw_ir.get("pages", []):
            for el in page.get("elements", []):
                if el.get("kind") == "shape":
                    total_shapes += 1
                    if (el.get("text") or "").strip():
                        text_shapes += 1
                elif el.get("kind") == "connector":
                    total_connectors += 1

        text_ratio = text_shapes / max(total_shapes, 1)
        metrics = {
            "total_shapes": total_shapes,
            "total_connectors": total_connectors,
            "text_ratio": round(text_ratio, 4),
        }
        ctx.runtime["regression"] = metrics
        ctx.save_artifact(self.name, "metrics", metrics)

        return self._ok(message=f"metrics shapes={total_shapes}, connectors={total_connectors}, text_ratio={text_ratio:.0%}")
