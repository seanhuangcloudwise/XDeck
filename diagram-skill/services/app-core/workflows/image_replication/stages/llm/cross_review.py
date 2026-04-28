"""Cross model review stage for conflict detection."""

from __future__ import annotations

import json

from workflows.image_replication.llm_prompts_v2 import build_cross_review_prompt
from workflows.image_replication.model_router import ModelRouter
from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class CrossReviewStage(Stage):
    name = "cross_review"

    def execute(self, ctx: PipelineContext):
        repaired = ctx.runtime.get("schema_repair", {})
        pages = repaired.get("pages", [])
        if not pages:
            return self._skip("No repaired extraction")

        router = ModelRouter(ctx.request.delivery.model_profile)
        issues = []

        try:
            provider = router.create_provider(self.name)
            prompt = build_cross_review_prompt(json.dumps(repaired, ensure_ascii=False))
            # Reuse first source image for context
            src = str(ctx.source_images[0]) if ctx.source_images else ""
            result = provider.analyze_image(src, prompt)
            issues = list(result.get("issues", [])) if isinstance(result, dict) else []
        except Exception:
            issues = []

        ctx.runtime["cross_review"] = {"issues": issues}
        ctx.save_artifact(self.name, "cross_review", ctx.runtime["cross_review"])
        return self._ok(message=f"cross review issues={len(issues)}")
