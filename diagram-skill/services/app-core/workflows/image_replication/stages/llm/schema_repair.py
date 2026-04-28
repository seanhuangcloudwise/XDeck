"""Schema repair stage for unified extraction output."""

from __future__ import annotations

import json

from workflows.image_replication.llm_prompts_v2 import build_schema_repair_prompt
from workflows.image_replication.model_router import ModelRouter
from workflows.image_replication.object_registry import (
    is_valid_kind,
    normalize_connector_preset,
    normalize_shape_preset,
)
from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class SchemaRepairStage(Stage):
    name = "schema_repair"

    def execute(self, ctx: PipelineContext):
        extraction = ctx.runtime.get("unified_extraction", {})
        pages = extraction.get("pages", [])
        if not pages:
            return self._fail("No extraction to repair")

        repaired_pages = []
        issues = 0
        router = ModelRouter(ctx.request.delivery.model_profile, ctx.request.delivery.llm_mode)

        for page in pages:
            page = _normalize_page(page)
            errs = _validate_page(page)
            if not errs:
                repaired_pages.append(page)
                continue

            issues += len(errs)
            try:
                provider = router.create_provider(self.name)
                prompt = build_schema_repair_prompt(json.dumps(page, ensure_ascii=False), "\n".join(errs))
                fixed = provider.analyze_image(ctx.request.image_paths[0], prompt)  # image helps context
                fixed_page = _normalize_page((fixed.get("pages") or [fixed])[0] if isinstance(fixed, dict) else page)
                repaired_pages.append(fixed_page)
            except Exception:
                # Deterministic repair fallback
                repaired_pages.append(_deterministic_repair(page))

        ctx.runtime["schema_repair"] = {"pages": repaired_pages, "issue_count": issues}
        ctx.save_artifact(self.name, "schema_repair", ctx.runtime["schema_repair"])
        return self._ok(message=f"schema repair done, issues={issues}")


def _normalize_page(page: dict) -> dict:
    return {
        "page_id": str(page.get("page_id", "page_1")),
        "page_index": int(page.get("page_index", 0)),
        "objects": list(page.get("objects", [])),
    }


def _validate_page(page: dict) -> list[str]:
    errs: list[str] = []
    ids = {o.get("id") for o in page.get("objects", []) if o.get("id")}
    for o in page.get("objects", []):
        kind = str(o.get("kind", ""))
        if not is_valid_kind(kind):
            errs.append(f"object {o.get('id')} invalid kind: {kind}")
        b = o.get("bbox_norm", {})
        for k in ("x", "y", "w", "h"):
            if k not in b:
                errs.append(f"object {o.get('id')} bbox missing {k}")
        if kind == "shape":
            preset = normalize_shape_preset(o.get("preset"))
            o["preset"] = preset
        if kind == "connector":
            preset = normalize_connector_preset(o.get("connector_preset"))
            o["connector_preset"] = preset
            if o.get("source_name") not in ids:
                errs.append(f"connector {o.get('id')} source_name missing")
            if o.get("target_name") not in ids:
                errs.append(f"connector {o.get('id')} target_name missing")
    return errs


def _deterministic_repair(page: dict) -> dict:
    ids = {o.get("id") for o in page.get("objects", []) if o.get("id")}
    objects = []
    for obj in page.get("objects", []):
        if obj.get("kind") != "connector":
            objects.append(obj)
            continue
        if obj.get("source_name") in ids and obj.get("target_name") in ids:
            objects.append(obj)
    page["objects"] = objects
    return page
