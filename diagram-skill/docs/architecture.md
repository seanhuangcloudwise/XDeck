# Architecture: PPT Generation Pipeline

## Layered Model

This document maps the target architecture to code responsibilities.
The model has five horizontal layers plus two vertical constraints.

```
┌─────────┐                                                    ┌─────────┐
│ 生成链路 │  Input Scene ──────────────── Delivery Goal       │ 交付约束 │
│ Pipeline │  需求输入  提纲确认           品牌一致 可交付PPT   │ Contract │
│          │                                                    │          │
│          │  Learn          Generate          QA / Edit        │          │
│          │  样式提取       内容编排          质量门禁         │          │
│          │  结构抽取       版式映射          XML精修          │          │
│          │  规则沉淀       图形装配          局部重生成       │          │
│          │                                                    │          │
│          │  知识与母版              运行时对象                │          │
│          │  KnowledgeBase          LoaderRegistry             │          │
│          │  SkillLibrary           BuildContext               │          │
│          │  MasterLibrary          QAEvidence                 │          │
│          │                                                    │          │
│          │  Input Sources                                     │          │
│          │  ConfigYAML  MasterPPTX  Spec/LoaderSpec           │          │
│          │                                                    │          │
│          │  Outputs (dashed = delivery boundary)              │          │
│          │  PPTX产物  验证报告  回归矩阵                     │          │
└─────────┘                                                    └─────────┘
```

## Layer → Code Mapping

### Context Layer (上下文层)
- **Input Scene**: CLI args, chat uploads, IR files → `PipelineRequest`
- **Delivery Goal**: slide dimensions, background, quality level → `PipelineRequest.delivery_options`
- Code: `generate.py` CLI parsing + `PipelineRequest` dataclass

### Capability Layer (能力/服务层)
Three capability groups, each composed of independent stages:

| Group | Stages | Code Location |
|-------|--------|---------------|
| **Learn** | CandidateRegionStage, ShapeStyleStage, TextRecognitionStage, SemanticParseStage | `workflows/image_replication/stages/learn/` |
| **Generate** | ContentAssemblyStage, LayoutMappingStage, ObjectAssemblyStage | `workflows/image_replication/stages/generate/` |
| **QA / Edit** | QualityGateStage, IRRepairStage, PartialRegenStage | `workflows/image_replication/stages/qa/` |

### Core Object Layer (核心对象层)

| Object | Purpose | Code |
|--------|---------|------|
| Knowledge Base | Reusable rules, prompt templates | `workflows/image_replication/knowledge/` |
| Skill Library | Reusable stage implementations | Stage registry |
| Master Library | Template manifests, layout metadata | `services/template-domain/` (read-only for WF-C) |
| Loader Registry | Stage + renderer registration | `workflows/image_replication/pipeline.py` |
| BuildContext | Per-run mutable context | `PipelineContext` dataclass |
| QA Evidence | Auditable evidence chain | `EvidenceBundle` in `PipelineContext` |

### Input Source Layer (输入/来源层)
- Config YAML → graph data (Workflow B) or IR seed (Workflow C)
- Master PPTX → template source (Workflow A) or reference (Workflow C optional)
- Spec / Loader Spec → diagram type spec or replication constraints

### Output Layer (输出/承载层)
- PPTX产物 → `pptx_engine.py` renders from final IR
- 验证报告 → QA evidence + gate results serialized
- 回归矩阵 → golden-layout comparisons under `tests/golden-layout/`

## Pipeline Execution Model

```
PipelineRequest
  → PipelineRunner.run()
    → for stage in registry.stages:
        result = stage.execute(context)
        context.record(result)
        if result.status == FAIL and stage.is_gate:
            break
  → PipelineReport
```

## Vertical Constraints
- **生成链路 (Pipeline)**: Stages execute in defined order; each stage is retryable.
- **交付约束 (Contract)**: Quality gates enforce delivery standards at each boundary.
