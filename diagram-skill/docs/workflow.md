# Workflow (Governance Source of Truth)

## Purpose
This document defines workflow constraints and change governance for the PPT diagram skill.
It is independent from diagram specifications and must not replace or overwrite any existing spec files.

## Governance Source
1. This file is the governance source of truth.
2. Future workflow and implementation-principle changes must be updated here first.

## Scope
This governance applies to:
1. Template Onboarding workflow (mother template curation)
2. Template-based Generation workflow (diagram generation)
3. Image Replication workflow (image -> editable PPT)
4. Layout engine extension and compatibility decisions

## Non-overwrite Rule
1. Workflow governance must be maintained in this file.
2. Diagram spec files are domain references and must not be overwritten by governance updates.
3. Any update to implementation principles must first update this file.

## Workflow A: Template Onboarding
Goal: convert a user-provided PPTX into reusable template assets.

### Inputs
1. Local path PPTX
2. Chat-uploaded PPTX (online onboarding)

### Steps
1. Ingest template source.
2. Validate file type/size/security.
3. Persist upload to managed temp workspace (run_id + checksum + TTL).
4. Parse theme/master/layout/placeholder/safe zones.
5. Normalize into template manifest with deterministic IDs.
6. Run template quality checks.
7. Register template_id/version/alias.
8. Persist assets (manifest, preview, validation report).
9. Cleanup temp artifacts by policy.

### Outputs
1. template_manifest
2. template_preview_index
3. template_validation_report
4. template_registry_entry

## Workflow B: Template-based Generation
Goal: generate diagrams by consuming template manifests.

### Inputs
1. Content payload (YAML/text mapped to graph)
2. Diagram type (ArchiMate/BPMN/Architecture)
3. Template selector (alias/name/index)

### Steps
1. Resolve selector to template_id@version.
2. Load manifest/cache (default: no full PPTX reparsing).
3. Build semantic graph model.
4. Select layout profile.
5. Negotiate layout provider capabilities.
6. Execute layout.
7. Render onto selected master/layout safe zones.
8. Validate rules and metrics.
9. Export PPTX + previews + run report.

### Exceptions
1. If manifest missing or stale, trigger Workflow A refresh first.
2. If selected layout unavailable, apply fallback policy and emit warning.
3. Strict mode blocks output on critical violations.

### Theme and Layout Inheritance Constraint
1. PPT generated in `diagram-skill/services/diagram-domain` must inherit color palette and layout definitions from `diagram-skill/services/template-domain` manifest outputs.
2. Hardcoded color and layout definitions are prohibited in diagram implementations.
3. The only exception is approved semantic reserved colors required by specific diagram conventions (for example, RACI or traffic-light semantics).
4. Any exception must be explicitly documented in the corresponding diagram type spec and validated by rule checks.

### PPT Generation Reuse Constraint
1. Final PPT generation must reuse the implementation pattern from `https://github.com/anthropics/skills/tree/main/skills/pptx` wherever equivalent capability already exists.
2. Do not create a parallel PPT generation pipeline, duplicate renderer, or duplicate export path when that `skills/pptx` implementation already provides the required capability or a reusable pattern.
3. New code should extend, adapt, or map to the `skills/pptx` generation flow through composition, adapters, or incremental enhancement rather than rebuilding the same capability from scratch.
4. Any proposal to replace, bypass, or diverge from the `skills/pptx` implementation pattern must be treated as an implementation-principle change and updated in this workflow first.

## Workflow C: Image Replication (White Canvas)
Goal: replicate source images into editable PPT objects on a blank white canvas.

### Inputs
1. One or multiple source images
2. Optional replication IR (JSON/YAML)

### Steps
1. Build candidate regions and semantic parse (shape/picture/text_box/connector).
2. Map candidates to replication IR with strict validation.
3. Initialize blank white PPT canvas (no custom template or custom master dependency).
4. Render editable objects with fallback policy:
- mappable shape -> shape
- non-mappable element -> picture
- text area -> text_box
- line/arrow -> connector
5. Apply font fallback chain: recognized font -> default theme font on blank canvas -> Calibri.
6. Export PPTX and debug artifacts.

### Constraints
1. Workflow C must not depend on `diagram-skill/services/diagram-domain/**`.
2. Workflow C must not read from or depend on `diagram-skill/services/template-domain/**` assets.
3. Workflow C must reuse shared rendering patterns in app-core and avoid duplicate export chains.

## Layout Engine Non-invasive Extension
1. Use plugin contract `LayoutProvider` with stable interface:
- prepare(graph, constraints)
- layout(prepared_graph, options)
- postprocess(result)
2. Keep semantic constraints engine-agnostic.
3. Route by required capabilities, not hardcoded provider names.
4. Maintain provider registry + compatibility matrix.
5. Support feature-flag rollout and rollback per provider.
6. Require contract tests and golden-layout regression snapshots.

## Change Control Policy (Mandatory)
Before any implementation-principle change:
1. Notify user that workflow/principles will be changed.
2. Update this governance file first.
3. Get user confirmation if requested.
4. Then proceed to code/design changes.

## Pre-change Checklist
1. Does this change alter workflow or implementation principles?
2. If yes, was this governance file updated first?
3. Was user notified before update?
4. Are downstream design/code changes aligned with updated governance?
5. Do diagram renderers inherit template-domain color/layout definitions without hardcoded overrides?
6. Does final PPT generation reuse the `skills/pptx` implementation pattern instead of duplicating it?

## Workflow C Implementation Principles (Pipeline Model)

### Pipeline-First
1. Workflow C must be implemented as a staged pipeline, not a monolithic orchestrator.
2. Each stage has a defined input contract, output contract, evidence artifact, and failure mode.
3. Stages must be independently executable, retryable, and observable.
4. Stage execution order: Ingress → Learn → Generate → QA/Edit → Render → Report.

### Artifact-First
1. Every stage must persist intermediate artifacts (candidate boxes, OCR results, style samples, IR snapshots, slide specs).
2. Artifacts are organized by run_id and stage_name under `storage/runs/<run_id>/`.
3. Any stage output must be reproducible from its input artifact + configuration.

### Evidence-First
1. All automatic enhancements, repairs, and additions must produce evidence records.
2. Silent/black-box modifications are prohibited — if a stage changes the IR, it must log what changed and why.
3. Quality gates consume evidence to produce pass/fail/warn decisions.

### Stage Contract Requirements
1. Each stage implements `execute(context: PipelineContext) -> StageResult`.
2. `PipelineContext` carries run-scoped state: request, config, artifact refs, evidence bundle.
3. `StageResult` contains: status (ok/skip/fail), output artifact ref, evidence entries, timing.
4. `ReplicationDocument` remains the render-facing IR only; pipeline intermediate state lives in `PipelineContext`.

### First-Delivery Scope
1. First iteration delivers shape + text recognition only (no connector enhancement).
2. Connector recognition, missing-connector discovery, and partial regeneration enter in later iterations.
3. Picture fallback is limited to individual unrecognized elements; whole-page picture fallback is prohibited as a success path.

## Changelog
### 2026-03-27
1. Moved governance source into `docs/workflow.md`.
2. Enforced two-workflow model.
3. Added online onboarding and layout engine non-invasive extension governance.
4. Added mandatory template-domain theme/layout inheritance rule for diagram rendering.
5. Added reuse-first rule for final PPT generation based on `anthropics/skills` `skills/pptx` implementation.

### 2026-03-28
1. Added Workflow C (Image Replication) governance.
2. Added white-canvas constraint for Workflow C (no custom master/template dependency).

### 2026-03-29
1. Added Workflow C pipeline implementation principles: pipeline-first, artifact-first, evidence-first.
2. Defined stage contract requirements and first-delivery scope.
3. Prohibited whole-page picture fallback as success path.
