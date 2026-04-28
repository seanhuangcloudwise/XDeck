# ArchiMate Contract

## 1. Purpose

This file defines the top-level contract for the ArchiMate diagram domain.

It does not replace per-type specs.

Per-type source of truth:
- `business-process/spec.md`
- `application-collaboration/spec.md`

All Python implementations for a given type must follow that type's `spec.md`.

## 2. Scope

This phase only covers ArchiMate diagram types inside this directory.

Included in the current MVP:
- `business-process`
- `application-collaboration`

Explicitly excluded in this phase:
- BPMN
- function-architecture changes
- additional ArchiMate types not listed above

## 3. Shared Constraints

All ArchiMate implementations must follow these shared constraints:

1. Final PPT generation must reuse the existing PPTX generation pipeline in the repository.
2. Theme colors and layout safe zones must inherit from template-domain manifests.
3. Hardcoded template theme colors are prohibited.
4. Every diagram type must own a self-contained implementation directory.
5. Every diagram type directory must include its own `spec.md`.
6. Shared code under `shared/` is allowed only after real reuse is proven across at least two type directories.
7. `layout-service/` and `render-service/` are compatibility entry points only and must not become the main home for diagram-specific logic.

## 4. Common Input Contract

Every ArchiMate diagram input must include:
- `diagram_type`
- `nodes`
- `edges`

Optional common fields:
- `title`
- `subtitle`
- `strict`
- `topics`
- `meta`

Every node must include:
- `id`
- `type`
- `label`

Every edge must include:
- `id`
- `type`
- `source`
- `target`

Type-specific field extensions are defined in each type's `spec.md`.

## 5. Common Runtime Rules

1. Generation must be deterministic for identical input.
2. Strict mode must fail on unsupported semantics defined as invalid by the type spec.
3. Non-strict mode may skip unsupported semantics with warnings.
4. Overview page generation is mandatory for multi-page outputs.
5. Topic pages must preserve traceable object IDs from the overview model.

## 6. Directory Rule

Target structure:

```text
archimate/
	CONTRACT.md
	CHANGELOG.md
	layout-service/
	render-service/
	shared/
	business-process/
	application-collaboration/
```

Inside each type directory:
- `spec.md`
- `contract.py`
- `ingest.py`
- `layering.py`
- `partition.py`
- `layout.py`
- `render.py`
- `page_builder.py`
- `presets.py`
- `fixtures/`

## 7. Acceptance Gate

An ArchiMate type implementation is considered usable only when:

1. Its `spec.md` exists and is complete enough to guide implementation.
2. Input validation is implemented.
3. Layout output is deterministic.
4. PPT output opens successfully in PowerPoint.
5. Rendering honors template inheritance constraints.
