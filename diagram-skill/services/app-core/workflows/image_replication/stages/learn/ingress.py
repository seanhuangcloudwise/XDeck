"""Ingress stage: resolve inputs into initial IR and source images."""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path
from typing import Any

from workflows.image_replication.contract import ReplicationDocument, ReplicationPage, ReplicationElement
from workflows.image_replication.pipeline_contract import PipelineContext, StageResult, StageStatus
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class IngressStage(Stage):
    name = "ingress"

    def execute(self, ctx: PipelineContext) -> StageResult:
        req = ctx.request

        if req.ir_path:
            # Load existing IR
            ir_file = Path(req.ir_path).expanduser().resolve()
            if not ir_file.exists():
                return self._fail(f"IR file not found: {ir_file}")
            with open(ir_file, encoding="utf-8") as f:
                ctx.raw_ir = json.load(f)
            base_dir = ir_file.parent
        elif req.image_paths:
            # Build minimal IR from images (no vision API needed)
            pages = []
            for img_path in req.image_paths:
                p = Path(img_path).expanduser().resolve()
                if not p.exists():
                    return self._fail(f"Image not found: {p}")
                pages.append({
                    "source_image": str(p),
                    "elements": [],
                })
            ctx.raw_ir = {
                "slide_width": req.delivery.slide_width,
                "slide_height": req.delivery.slide_height,
                "background_color": req.delivery.background_color,
                "pages": pages,
            }
            base_dir = Path.cwd()
        else:
            return self._fail("No image_paths or ir_path provided.")

        # Apply delivery options
        ctx.raw_ir["slide_width"] = req.delivery.slide_width
        ctx.raw_ir["slide_height"] = req.delivery.slide_height
        ctx.raw_ir["background_color"] = req.delivery.background_color

        # Resolve source images for each page
        for idx, page in enumerate(ctx.raw_ir.get("pages", [])):
            resolved = self._resolve_source(
                page.get("source_image"),
                base_dir,
                req.image_paths,
                idx,
            )
            if resolved:
                ctx.source_images.append(resolved)
                page["source_image"] = str(resolved)
            else:
                ctx.source_images.append(Path(""))

        # Save initial IR artifact
        ctx.save_artifact(self.name, "initial_ir", ctx.raw_ir)

        n_pages = len(ctx.raw_ir.get("pages", []))
        n_elements = sum(len(p.get("elements", [])) for p in ctx.raw_ir.get("pages", []))
        return self._ok(message=f"{n_pages} page(s), {n_elements} element(s), {len(ctx.source_images)} image(s)")

    @staticmethod
    def _resolve_source(page_src: str | None, base_dir: Path,
                        fallbacks: list[str] | None, idx: int) -> Path | None:
        candidates: list[str] = []
        if page_src:
            candidates.append(page_src)
        if fallbacks and idx < len(fallbacks):
            candidates.append(fallbacks[idx])
        for hint in candidates:
            p = Path(hint)
            if p.is_absolute() and p.exists():
                return p
            if p.exists():
                return p.resolve()
            resolved = (base_dir / p).resolve()
            if resolved.exists():
                return resolved
        return None
