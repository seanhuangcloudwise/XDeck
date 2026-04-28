"""Pipeline contracts for Workflow C (Image Replication).

These are pipeline-facing contracts.  The render-facing IR contracts
(ReplicationDocument / ReplicationPage / ReplicationElement) stay in contract.py.
"""

from __future__ import annotations

import dataclasses
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class PptObjectKind(Enum):
    SHAPE = "shape"
    CONNECTOR = "connector"
    TEXT_BOX = "text_box"
    PICTURE = "picture"
    GROUP = "group"
    TABLE = "table"
    CHART = "chart"
    SMARTART = "smartart"
    LINE = "line"
    FREEFORM = "freeform"


class SemanticRole(Enum):
    CONTAINER = "container"
    LABEL = "label"
    NODE = "node"
    DECORATION = "decoration"
    UNKNOWN = "unknown"


@dataclass
class TextRunContract:
    text: str
    font_family: str | None = None
    font_size: float | None = None
    bold: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    color: str | None = None


@dataclass
class TextFrameContract:
    paragraphs: list[dict[str, Any]] = field(default_factory=list)
    margin_left: int | None = None
    margin_right: int | None = None
    margin_top: int | None = None
    margin_bottom: int | None = None
    vertical_align: str | None = None


@dataclass
class PptObjectContract:
    id: str
    kind: str
    x: int
    y: int
    cx: int
    cy: int
    name: str | None = None
    confidence: float = 0.0
    semantic_role: str | None = None
    evidence: dict[str, Any] | None = None
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class PptArtifactPageContract:
    page_id: str
    page_index: int
    objects: list[PptObjectContract] = field(default_factory=list)


@dataclass
class PptArtifactDocumentContract:
    version: str
    document_id: str
    source_images: list[str] = field(default_factory=list)
    slide_width: int = 12192000
    slide_height: int = 6858000
    background_color: str | None = "FFFFFF"
    pages: list[PptArtifactPageContract] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Stage result
# ---------------------------------------------------------------------------

class StageStatus(Enum):
    OK = "ok"
    SKIP = "skip"
    FAIL = "fail"


@dataclass
class EvidenceEntry:
    """One auditable record of what a stage did."""
    stage: str
    action: str
    detail: str = ""
    before: Any = None
    after: Any = None
    timestamp: float = field(default_factory=time.time)


@dataclass
class ArtifactRef:
    """Pointer to a persisted intermediate artifact."""
    stage: str
    name: str
    path: str  # relative to run dir


@dataclass
class StageResult:
    status: StageStatus
    stage_name: str
    artifacts: list[ArtifactRef] = field(default_factory=list)
    evidence: list[EvidenceEntry] = field(default_factory=list)
    elapsed_ms: float = 0.0
    message: str = ""


# ---------------------------------------------------------------------------
# Pipeline request & context
# ---------------------------------------------------------------------------

@dataclass
class DeliveryOptions:
    slide_width: int = 12192000
    slide_height: int = 6858000
    background_color: str = "FFFFFF"
    enhance_shapes: bool = True
    enhance_connectors: bool = False  # disabled in first delivery
    quality_level: str = "standard"  # standard | high
    model_profile: str = "quality"  # quality | balanced
    llm_mode: str = "copilot"  # copilot | local | external
    max_repair_rounds: int = 2
    min_confidence: float = 0.65


@dataclass
class PipelineRequest:
    """Immutable description of what the pipeline should do."""
    image_paths: list[str] = field(default_factory=list)
    ir_path: str | None = None
    copilot_artifact_path: str | None = None
    output_path: str = "output.pptx"
    delivery: DeliveryOptions = field(default_factory=DeliveryOptions)


@dataclass
class PipelineContext:
    """Mutable per-run state carried through all stages."""
    request: PipelineRequest
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    run_dir: Path = field(default=Path("storage/runs"))

    # Intermediate data slots (stages write, later stages read)
    raw_ir: dict[str, Any] | None = None  # raw dict form of IR (mutable across stages)
    stage_results: list[StageResult] = field(default_factory=list)
    evidence: list[EvidenceEntry] = field(default_factory=list)
    artifacts: list[ArtifactRef] = field(default_factory=list)
    runtime: dict[str, Any] = field(default_factory=dict)

    # Resolved source image per page (filled by Ingress stage)
    source_images: list[Path] = field(default_factory=list)
    model_usage: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.run_dir = self.run_dir / self.run_id

    def record(self, result: StageResult) -> None:
        self.stage_results.append(result)
        self.evidence.extend(result.evidence)
        self.artifacts.extend(result.artifacts)

    def save_artifact(self, stage: str, name: str, data: Any, fmt: str = "json") -> ArtifactRef:
        """Persist an artifact and return a ref."""
        self.run_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{stage}__{name}.{fmt}"
        path = self.run_dir / filename
        if fmt == "json":
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(str(data))
        ref = ArtifactRef(stage=stage, name=name, path=str(path))
        self.artifacts.append(ref)
        return ref

    def add_evidence(self, stage: str, action: str, detail: str = "",
                     before: Any = None, after: Any = None) -> None:
        entry = EvidenceEntry(stage=stage, action=action, detail=detail,
                              before=before, after=after)
        self.evidence.append(entry)

    def add_model_usage(self, stage: str, provider: str, model: str,
                        prompt_tokens: int = 0, completion_tokens: int = 0,
                        estimated_cost: float = 0.0) -> None:
        self.model_usage.append({
            "stage": stage,
            "provider": provider,
            "model": model,
            "prompt_tokens": int(prompt_tokens),
            "completion_tokens": int(completion_tokens),
            "estimated_cost": float(estimated_cost),
        })


# ---------------------------------------------------------------------------
# Gate result
# ---------------------------------------------------------------------------

class GateVerdict(Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"


@dataclass
class GateCheck:
    name: str
    verdict: GateVerdict
    value: Any = None
    threshold: Any = None
    message: str = ""


@dataclass
class GateResult:
    gate_name: str
    overall: GateVerdict
    checks: list[GateCheck] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Pipeline report
# ---------------------------------------------------------------------------

@dataclass
class PipelineReport:
    run_id: str
    status: StageStatus
    stages: list[StageResult] = field(default_factory=list)
    gates: list[GateResult] = field(default_factory=list)
    output_path: str = ""
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        def _convert(obj: Any) -> Any:
            if isinstance(obj, Enum):
                return obj.value
            if isinstance(obj, dict):
                return {k: _convert(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [_convert(i) for i in obj]
            return obj
        return _convert(dataclasses.asdict(self))
