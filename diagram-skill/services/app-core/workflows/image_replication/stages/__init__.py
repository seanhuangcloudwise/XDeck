"""Stage base class and pipeline runner for Workflow C."""

from __future__ import annotations

import sys
import time
from abc import ABC, abstractmethod
from typing import Any

from workflows.image_replication.pipeline_contract import (
    GateResult,
    GateVerdict,
    PipelineContext,
    PipelineReport,
    PipelineRequest,
    StageResult,
    StageStatus,
)


class Stage(ABC):
    """Base class for all pipeline stages."""

    name: str = "unnamed"
    is_gate: bool = False

    @abstractmethod
    def execute(self, ctx: PipelineContext) -> StageResult:
        ...

    def _ok(self, **kwargs: Any) -> StageResult:
        return StageResult(status=StageStatus.OK, stage_name=self.name, **kwargs)

    def _skip(self, message: str = "") -> StageResult:
        return StageResult(status=StageStatus.SKIP, stage_name=self.name, message=message)

    def _fail(self, message: str = "") -> StageResult:
        return StageResult(status=StageStatus.FAIL, stage_name=self.name, message=message)


# ---------------------------------------------------------------------------
# Stage registry
# ---------------------------------------------------------------------------

_STAGE_REGISTRY: dict[str, type[Stage]] = {}


def register_stage(cls: type[Stage]) -> type[Stage]:
    """Decorator to register a stage class."""
    _STAGE_REGISTRY[cls.name] = cls
    return cls


def get_registered_stages() -> dict[str, type[Stage]]:
    return dict(_STAGE_REGISTRY)


# ---------------------------------------------------------------------------
# Pipeline runner
# ---------------------------------------------------------------------------

class PipelineRunner:
    """Executes a sequence of stages against a PipelineContext."""

    def __init__(self, stages: list[Stage]) -> None:
        self.stages = stages

    def run(self, request: PipelineRequest) -> PipelineReport:
        ctx = PipelineContext(request=request)
        t0 = time.time()
        overall = StageStatus.OK

        print(f"[pipeline] run_id={ctx.run_id}", file=sys.stderr)

        for stage in self.stages:
            stage_t0 = time.time()
            try:
                result = stage.execute(ctx)
            except Exception as e:
                result = StageResult(
                    status=StageStatus.FAIL,
                    stage_name=stage.name,
                    message=f"{type(e).__name__}: {e}",
                )
            result.elapsed_ms = (time.time() - stage_t0) * 1000
            ctx.record(result)

            status_icon = {"ok": "✓", "skip": "–", "fail": "✗"}.get(result.status.value, "?")
            print(
                f"[pipeline]  {status_icon} {stage.name} ({result.elapsed_ms:.0f}ms)"
                + (f" — {result.message}" if result.message else ""),
                file=sys.stderr,
            )

            if result.status == StageStatus.FAIL:
                if stage.is_gate:
                    overall = StageStatus.FAIL
                    print(f"[pipeline] Gate {stage.name} failed, stopping.", file=sys.stderr)
                    break
                else:
                    # Non-gate failure: warn but continue
                    pass

        elapsed = (time.time() - t0) * 1000
        report = PipelineReport(
            run_id=ctx.run_id,
            status=overall,
            stages=ctx.stage_results,
            output_path=request.output_path,
            elapsed_ms=elapsed,
        )

        # Persist report
        ctx.save_artifact("pipeline", "report", report.to_dict())
        print(f"[pipeline] Done ({elapsed:.0f}ms) status={overall.value}", file=sys.stderr)
        return report
