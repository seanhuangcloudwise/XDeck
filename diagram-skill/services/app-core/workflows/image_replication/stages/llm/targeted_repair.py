"""Targeted repair stage: ROI/object-level repair queue only."""

from __future__ import annotations

from workflows.image_replication.model_router import ModelRouter
from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class TargetedRepairStage(Stage):
    name = "targeted_repair"

    def execute(self, ctx: PipelineContext):
        issues = ctx.runtime.get("cross_review", {}).get("issues", [])
        if not issues:
            return self._skip("No review issues")

        # We only enqueue repair now; concrete ROI re-run can be added later.
        high = [i for i in issues if str(i.get("severity", "")).lower() == "high"]
        ctx.runtime["repair_queue"] = high
        ctx.save_artifact(self.name, "repair_queue", {"items": high})
        return self._ok(message=f"queued {len(high)} high-severity repairs")
