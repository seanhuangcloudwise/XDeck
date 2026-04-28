"""Pipeline entry for image replication workflow (rewritten full pipeline)."""

from __future__ import annotations

from pathlib import Path

from workflows.image_replication.pipeline_contract import (
    DeliveryOptions,
    PipelineReport,
    PipelineRequest,
)
from workflows.image_replication.stages import PipelineRunner

# Import stage modules to trigger @register_stage decorators
from workflows.image_replication.stages.learn import (  # noqa: F401
    IngressStage,
    TextRecognitionStage,
)
from workflows.image_replication.stages.llm import (  # noqa: F401
    CrossReviewStage,
    QualificationStage,
    SchemaRepairStage,
    TargetedRepairStage,
    UnifiedExtractionStage,
)
from workflows.image_replication.stages.cv import (  # noqa: F401
    CvRefinementStage,
    RegressionStage,
)
from workflows.image_replication.stages.fusion import (  # noqa: F401
    FusionSolveStage,
    IrAssemblyStage,
)
from workflows.image_replication.stages.generate import RenderStage  # noqa: F401
from workflows.image_replication.stages.qa import QualityGateStage  # noqa: F401


def build_default_pipeline() -> PipelineRunner:
    """Build rewritten quality-first pipeline.

    Stage order:
      1. ingress
      2. qualification
      3. unified_extraction
      4. schema_repair
      5. cv_refinement
            6. text_recognition
            7. cross_review
            8. fusion_solve
            9. ir_assembly
            10. regression
            11. targeted_repair
            12. quality_gate
            13. render
    """
    stages = [
        IngressStage(),
    QualificationStage(),
    UnifiedExtractionStage(),
    SchemaRepairStage(),
    CvRefinementStage(),
    TextRecognitionStage(),
    CrossReviewStage(),
    FusionSolveStage(),
    IrAssemblyStage(),
    RegressionStage(),
    TargetedRepairStage(),
        QualityGateStage(),
        RenderStage(),
    ]
    return PipelineRunner(stages)


def run_image_replication(
    output_path: str | Path,
    image_paths: list[str] | None = None,
    ir_path: str | Path | None = None,
    copilot_artifact_path: str | Path | None = None,
    slide_width: int = 12_192_000,
    slide_height: int = 6_858_000,
    background_color: str = "FFFFFF",
    enhance_shapes: bool = True,
    enhance_connectors: bool = False,
    model_profile: str = "quality",
    llm_mode: str = "copilot",
) -> PipelineReport:
    """Run the rewritten staged pipeline."""
    delivery = DeliveryOptions(
        slide_width=slide_width,
        slide_height=slide_height,
        background_color=background_color,
        enhance_shapes=enhance_shapes,
        enhance_connectors=enhance_connectors,
        model_profile=model_profile,
        llm_mode=llm_mode,
    )
    request = PipelineRequest(
        image_paths=list(image_paths or []),
        ir_path=str(ir_path) if ir_path else None,
        copilot_artifact_path=str(copilot_artifact_path) if copilot_artifact_path else None,
        output_path=str(output_path),
        delivery=delivery,
    )
    runner = build_default_pipeline()
    return runner.run(request)


def run_image_replication_legacy(
    output_path: str | Path,
    image_paths: list[str] | None = None,
    ir_path: str | Path | None = None,
    slide_width: int = 12_192_000,
    slide_height: int = 6_858_000,
    background_color: str = "FFFFFF",
    enhance_shapes: bool = True,
    enhance_connectors: bool = True,
    vision_provider: str = "claude",
) -> Path:
    """Run via old monolithic orchestrator (compatibility)."""
    from orchestrators.image_replication_orchestrator import ImageReplicationOrchestrator

    orchestrator = ImageReplicationOrchestrator(vision_provider=vision_provider)
    return orchestrator.run(
        output_path=output_path,
        image_paths=image_paths,
        ir_path=ir_path,
        slide_width=slide_width,
        slide_height=slide_height,
        background_color=background_color,
        enhance_shapes=enhance_shapes,
        enhance_connectors=enhance_connectors,
    )
