"""CPU refinement stage: convert unified extraction to raw IR and refine styles/text."""

from __future__ import annotations

from pathlib import Path

from workflows.image_replication.cv_pil_extract_enhanced import enhance_shape_styles
from workflows.image_replication.object_registry import (
    normalize_connector_preset,
    normalize_shape_preset,
)
from workflows.image_replication.pipeline_contract import PipelineContext
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class CvRefinementStage(Stage):
    name = "cv_refinement"

    def execute(self, ctx: PipelineContext):
        repaired = ctx.runtime.get("schema_repair", {})
        pages = repaired.get("pages", [])
        if ctx.raw_ir is None:
            return self._fail("No IR loaded")

        if pages:
            # Build IR from unified extraction result
            ir_pages = []
            sw = int(ctx.raw_ir.get("slide_width", 12_192_000))
            sh = int(ctx.raw_ir.get("slide_height", 6_858_000))
            for pidx, p in enumerate(pages):
                elements = []
                for obj in p.get("objects", []):
                    kind = obj.get("kind")
                    b = obj.get("bbox_norm", {})
                    x = int(float(b.get("x", 0.0)) * sw)
                    y = int(float(b.get("y", 0.0)) * sh)
                    cx = int(float(b.get("w", 0.1)) * sw)
                    cy = int(float(b.get("h", 0.1)) * sh)
                    if kind == "shape":
                        fill = obj.get("fill") or {}
                        line = obj.get("line") or {}
                        text_frame = obj.get("text_frame") or {}
                        elements.append({
                            "kind": "shape",
                            "name": obj.get("id", f"shape_{len(elements)+1}"),
                            "preset": _map_shape_preset(obj.get("preset")),
                            "x": max(0, x),
                            "y": max(0, y),
                            "cx": max(1, cx),
                            "cy": max(1, cy),
                            "fill": fill.get("color"),
                            "line_color": line.get("color"),
                            "line_width": int(float(line.get("width_pt", 1.0)) * 12700),
                            "text": _text_from_frame(text_frame),
                            "font_size": _font_size_from_frame(text_frame),
                            "text_color": _font_color_from_frame(text_frame),
                            "extra": {
                                "semantic_role": obj.get("semantic_role"),
                                "archetype": (obj.get("extra") or {}).get("archetype"),
                                "font_name": _font_name_from_frame(text_frame),
                                "font_bold": _font_bold_from_frame(text_frame),
                                "text_align": _align_from_frame(text_frame),
                            },
                        })
                    elif kind == "text_box":
                        text_frame = obj.get("text_frame") or {}
                        fill = obj.get("fill") or {}
                        line = obj.get("line") or {}
                        elements.append({
                            "kind": "text_box",
                            "name": obj.get("id", f"text_{len(elements)+1}"),
                            "x": max(0, x),
                            "y": max(0, y),
                            "cx": max(1, cx),
                            "cy": max(1, cy),
                            "fill": fill.get("color"),
                            "line_color": line.get("color"),
                            "line_width": int(float(line.get("width_pt", 1.0)) * 12700),
                            "text": _text_from_frame(text_frame),
                            "font_size": _font_size_from_frame(text_frame),
                            "text_color": _font_color_from_frame(text_frame),
                            "extra": {
                                "semantic_role": obj.get("semantic_role"),
                                "archetype": (obj.get("extra") or {}).get("archetype"),
                                "font_name": _font_name_from_frame(text_frame),
                                "font_bold": _font_bold_from_frame(text_frame),
                                "text_align": _align_from_frame(text_frame),
                            },
                        })
                    elif kind == "connector":
                        line = obj.get("line") or {}
                        elements.append({
                            "kind": "connector",
                            "name": obj.get("id", f"conn_{len(elements)+1}"),
                            "source_name": obj.get("source_name"),
                            "target_name": obj.get("target_name"),
                            "connector_preset": _map_connector_preset(obj.get("connector_preset")),
                            "source_anchor_idx": obj.get("source_anchor_idx"),
                            "target_anchor_idx": obj.get("target_anchor_idx"),
                            "line_color": line.get("color"),
                            "line_width": int(float(line.get("width_pt", 1.0)) * 12700),
                            "extra": {"dash_style": line.get("dash_style", "solid")},
                        })
                source_image = str(ctx.source_images[pidx]) if pidx < len(ctx.source_images) else None
                ir_pages.append({"source_image": source_image, "elements": elements})

            ctx.raw_ir = {
                "slide_width": sw,
                "slide_height": sh,
                "background_color": ctx.raw_ir.get("background_color", "FFFFFF"),
                "pages": ir_pages,
            }

        # CV shape style refinement (deterministic)
        enhanced = 0
        for idx, page in enumerate(ctx.raw_ir.get("pages", [])):
            src = ctx.source_images[idx] if idx < len(ctx.source_images) else Path("")
            if not src or not src.exists():
                continue
            single_doc = {
                "slide_width": ctx.raw_ir.get("slide_width"),
                "slide_height": ctx.raw_ir.get("slide_height"),
                "pages": [page],
            }
            try:
                enhanced += enhance_shape_styles(single_doc, str(src))
                ctx.raw_ir["pages"][idx] = single_doc["pages"][0]
            except Exception:
                continue

        ctx.runtime["cv_refinement"] = {"enhanced_shapes": enhanced}
        ctx.save_artifact(self.name, "ir_after_cv_refinement", ctx.raw_ir)
        return self._ok(message=f"cv refinement enhanced {enhanced} shape(s)")


def _map_shape_preset(preset: str | None) -> str:
    return normalize_shape_preset(preset)


def _map_connector_preset(preset: str | None) -> str:
    return normalize_connector_preset(preset)


def _text_from_frame(text_frame: dict) -> str:
    paragraphs = text_frame.get("paragraphs") or []
    parts: list[str] = []
    for para in paragraphs:
        runs = para.get("runs") or []
        parts.append("".join(str(run.get("text", "")) for run in runs))
    return "\n".join(part for part in parts if part)


def _font_size_from_frame(text_frame: dict) -> float | None:
    paragraphs = text_frame.get("paragraphs") or []
    for para in paragraphs:
        for run in para.get("runs") or []:
            if run.get("font_size") is not None:
                return float(run.get("font_size"))
    return None


def _font_color_from_frame(text_frame: dict) -> str | None:
    paragraphs = text_frame.get("paragraphs") or []
    for para in paragraphs:
        for run in para.get("runs") or []:
            if run.get("color"):
                return str(run.get("color"))
    return None


def _font_name_from_frame(text_frame: dict) -> str | None:
    paragraphs = text_frame.get("paragraphs") or []
    for para in paragraphs:
        for run in para.get("runs") or []:
            if run.get("font_family"):
                return str(run.get("font_family"))
    return None


def _font_bold_from_frame(text_frame: dict) -> bool | None:
    paragraphs = text_frame.get("paragraphs") or []
    for para in paragraphs:
        for run in para.get("runs") or []:
            if run.get("bold") is not None:
                return bool(run.get("bold"))
    return None


def _align_from_frame(text_frame: dict) -> str | None:
    paragraphs = text_frame.get("paragraphs") or []
    for para in paragraphs:
        if para.get("align"):
            return str(para.get("align"))
    return None
