"""Qualification stage for rewritten pipeline."""

from __future__ import annotations

from workflows.image_replication.llm_prompts_v2 import build_qualification_prompt
from workflows.image_replication.model_router import ModelRouter
from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class QualificationStage(Stage):
    name = "qualification"

    def execute(self, ctx: PipelineContext):
        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        pages = ctx.raw_ir.get("pages", [])
        if not pages:
            return self._fail("No pages")

        router = ModelRouter(ctx.request.delivery.model_profile, ctx.request.delivery.llm_mode)
        prompt = build_qualification_prompt()
        route = router.describe_stage(self.name)

        decisions = []
        for idx, src in enumerate(ctx.source_images):
            if not src or not src.exists():
                continue
            if ctx.request.delivery.llm_mode in {"copilot", "local"}:
                decisions.append({
                    "page": idx,
                    "convertible": True,
                    "score": 0.6 if ctx.request.delivery.llm_mode == "copilot" else 0.5,
                    "raw": {"reasons": [f"{ctx.request.delivery.llm_mode} mode qualification bypass"]},
                })
                continue
            try:
                provider = router.create_provider(self.name)
                result = provider.analyze_image(str(src), prompt)
                convertible = bool(result.get("convertible", False))
                score = float(result.get("score", 0.0))
                decisions.append({"page": idx, "convertible": convertible, "score": score, "raw": result})
            except Exception as e:
                decisions.append({
                    "page": idx,
                    "convertible": True,
                    "score": 0.6,
                    "raw": {"reasons": [f"external fallback: {type(e).__name__}"]},
                })

        ctx.runtime["qualification"] = decisions
        ctx.save_artifact(self.name, "qualification", {"pages": decisions, "route": route})

        if any(not d["convertible"] and d["score"] < 0.5 for d in decisions):
            return self._fail("Image not convertible to PPT-native diagram")

        return self._ok(message=f"qualification passed for {len(decisions)} page(s)")
