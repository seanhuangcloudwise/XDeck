"""QualityGate stage: validate IR quality before render."""

from __future__ import annotations

from workflows.image_replication.pipeline_contract import (
    GateCheck,
    GateResult,
    GateVerdict,
    PipelineContext,
    StageResult,
)
from workflows.image_replication.stages import Stage, register_stage


@register_stage
class QualityGateStage(Stage):
    name = "quality_gate"
    is_gate = True

    # Thresholds (first-delivery: relaxed)
    MIN_SHAPES = 1
    MIN_TEXT_RATIO = 0.0  # 0% — not enforced yet

    def execute(self, ctx: PipelineContext) -> StageResult:
        if ctx.raw_ir is None:
            return self._fail("No IR to validate")

        checks: list[GateCheck] = []
        pages = ctx.raw_ir.get("pages", [])

        # ── Check 1: at least one page with shapes ──
        total_shapes = 0
        for page in pages:
            shapes = [e for e in page.get("elements", []) if e.get("kind") == "shape"]
            total_shapes += len(shapes)

        shape_verdict = GateVerdict.PASS if total_shapes >= self.MIN_SHAPES else GateVerdict.FAIL
        checks.append(GateCheck(
            name="min_shapes",
            verdict=shape_verdict,
            value=total_shapes,
            threshold=self.MIN_SHAPES,
            message=f"{total_shapes} shape(s) found",
        ))

        # ── Check 2: text coverage (advisory only) ──
        shapes_with_text = 0
        for page in pages:
            for e in page.get("elements", []):
                if e.get("kind") == "shape" and (e.get("text") or "").strip():
                    shapes_with_text += 1
        text_ratio = shapes_with_text / max(total_shapes, 1)
        text_verdict = GateVerdict.PASS if text_ratio >= self.MIN_TEXT_RATIO else GateVerdict.WARN
        checks.append(GateCheck(
            name="text_coverage",
            verdict=text_verdict,
            value=f"{text_ratio:.0%}",
            threshold=f"{self.MIN_TEXT_RATIO:.0%}",
            message=f"{shapes_with_text}/{total_shapes} shapes have text",
        ))

        # ── Check 3: no overlapping shapes (bbox IoU > 0.8) ──
        overlap_count = _count_severe_overlaps(pages)
        overlap_verdict = GateVerdict.PASS if overlap_count == 0 else GateVerdict.WARN
        checks.append(GateCheck(
            name="no_severe_overlaps",
            verdict=overlap_verdict,
            value=overlap_count,
            threshold=0,
            message=f"{overlap_count} shape pair(s) with IoU > 0.8",
        ))

        # Aggregate
        if any(c.verdict == GateVerdict.FAIL for c in checks):
            overall = GateVerdict.FAIL
        elif any(c.verdict == GateVerdict.WARN for c in checks):
            overall = GateVerdict.WARN
        else:
            overall = GateVerdict.PASS

        gate_result = GateResult(gate_name=self.name, overall=overall, checks=checks)
        ctx.save_artifact(self.name, "gate", {
            "overall": overall.value,
            "checks": [{"name": c.name, "verdict": c.verdict.value,
                         "value": c.value, "threshold": c.threshold,
                         "message": c.message} for c in checks],
        })

        if overall == GateVerdict.FAIL:
            return self._fail(f"Gate failed: {[c.name for c in checks if c.verdict == GateVerdict.FAIL]}")

        return self._ok(message=f"Gate {overall.value}: {len(checks)} check(s)")


def _count_severe_overlaps(pages: list[dict]) -> int:
    """Count shape pairs with bbox IoU > 0.8 (near-duplicates)."""
    count = 0
    for page in pages:
        shapes = [e for e in page.get("elements", []) if e.get("kind") == "shape"]
        for i in range(len(shapes)):
            for j in range(i + 1, len(shapes)):
                a, b = shapes[i], shapes[j]
                iou = _bbox_iou(a, b)
                if iou > 0.8:
                    count += 1
    return count


def _bbox_iou(a: dict, b: dict) -> float:
    ax1, ay1 = a.get("x", 0), a.get("y", 0)
    ax2, ay2 = ax1 + a.get("cx", 0), ay1 + a.get("cy", 0)
    bx1, by1 = b.get("x", 0), b.get("y", 0)
    bx2, by2 = bx1 + b.get("cx", 0), by1 + b.get("cy", 0)

    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
    area_b = max(0, bx2 - bx1) * max(0, by2 - by1)
    union = area_a + area_b - inter
    return inter / max(union, 1)
