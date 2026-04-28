# Business Process Spec

## 1. Goal And Scope

This spec defines the MVP implementation rules for ArchiMate business-process diagrams.

The target output is a multi-page PPT that includes:
- one overview page
- zero to three topic pages

This diagram type is used for business process storytelling in reporting scenarios.

MVP in scope:
- Business Actor
- Business Role
- Business Process
- Business Event
- Business Service
- serving / triggering / assignment / association style relationships defined below
- deterministic layered layout
- overview and topic-page split

MVP out of scope:
- full BPMN semantics
- arbitrary free-form manual placement
- force-directed layout
- advanced edge bundling beyond simple same-direction consolidation
- nested grouping deeper than one level

## 2. Supported Elements And Relationships

### 2.1 Node Types

Supported node types:
- `business_actor`
- `business_role`
- `business_process`
- `business_event`
- `business_service`
- `grouping`

### 2.2 Edge Types

Supported edge types:
- `assignment`
- `triggering`
- `serving`
- `association`

### 2.3 Valid Pair Rules

Valid source-target pairs for MVP:
- `business_actor -> business_role` via `assignment`
- `business_role -> business_process` via `assignment`
- `business_event -> business_process` via `triggering`
- `business_process -> business_process` via `triggering`
- `business_process -> business_event` via `triggering`
- `business_process -> business_service` via `serving`
- `grouping -> any supported node` only as ownership metadata, not rendered as a semantic edge

Invalid pairs must fail validation in strict mode.

## 3. Input YAML Contract Examples

The input file must contain one diagram document.

```yaml
diagram_type: business-process
title: Order Fulfillment
strict: true
nodes:
  - id: actor_sales
    type: business_actor
    label: Sales Team
    domain: Sales
  - id: proc_capture
    type: business_process
    label: Capture Order
    domain: Sales
  - id: event_paid
    type: business_event
    label: Payment Confirmed
    domain: Finance
edges:
  - id: e1
    type: triggering
    source: proc_capture
    target: event_paid
topics:
  strategy: domain
```

Required top-level fields:
- `diagram_type`
- `nodes`
- `edges`

Optional top-level fields:
- `title`
- `subtitle`
- `strict`
- `topics`
- `meta`

Required node fields:
- `id`
- `type`
- `label`

Optional node fields:
- `domain`
- `owner`
- `group`
- `importance`

Required edge fields:
- `id`
- `type`
- `source`
- `target`

## 4. Semantic Layering Rules

The layout direction is left to right.

Layer order for MVP:
1. `business_actor`
2. `business_role`
3. `business_process`
4. `business_event`
5. `business_service`

Special rules:
- start-like business events should be placed before the first business process in a chain
- end-like business events should be placed after the last business process in a chain
- actors and roles are fixed earlier than processes
- services must be visually downstream from processes where possible
- grouping containers do not create a semantic layer of their own

If graph topology conflicts with semantic layering, semantic layering wins and conflicting edges are rendered as backward or exception edges.

## 5. Partition Rules

The planner must first determine whether a single overview page is sufficient.

Default single-page threshold:
- node count less than 18
- edge count less than 24

If either threshold is exceeded, generate:
- one overview page
- one to three topic pages

Topic split priority:
1. `domain`
2. explicit `topics` config in input
3. process-chain grouping inferred from triggering edges

Overview page rules:
- keep only representative nodes for each domain or chain when necessary
- retain cross-domain relations
- attach stable object IDs for traceability

Topic page rules:
- expand one domain or one chain per page
- preserve original object IDs
- add a small note indicating it is derived from the overview page

## 6. Layout Algorithm And Parameter Presets

The layout engine for MVP is Dagre.

Overview preset:
- `rankdir = LR`
- `nodesep = 70`
- `ranksep = 110`
- `edgesep = 45`
- `marginx = 30`
- `marginy = 30`

Topic-page preset:
- `rankdir = LR`
- `nodesep = 80`
- `ranksep = 120`
- `edgesep = 50`
- `marginx = 30`
- `marginy = 30`

Post-layout rules:
- scale to template safe zone while preserving aspect ratio
- keep label boxes inside node bounds
- reserve top banner area for slide title/subtitle

## 7. Rendering Rules

Node rendering:
- `business_actor`: rounded rectangle
- `business_role`: rectangle with lighter fill than actor
- `business_process`: primary process rectangle
- `business_event`: pill or rounded capsule
- `business_service`: service rectangle with distinct border treatment
- `grouping`: background frame only

Edge rendering:
- `triggering`: solid directional connector
- `serving`: dashed directional connector
- `assignment`: solid connector with lighter visual weight
- `association`: thin neutral connector

Labels:
- node labels centered
- edge labels omitted in MVP unless explicitly provided
- overview page uses shorter labels if `short_label` exists in input

Annotations:
- every topic page must show overview reference IDs
- overview page may show topic reference badges

## 8. Template Inheritance Rules

All theme colors must come from template manifests.

Allowed usage:
- primary / secondary / accent roles from template-domain manifest
- lighter or darker derivations of template colors

Disallowed usage:
- hardcoded brand colors in render code
- type-specific theme colors not traceable to template palette

Each page must render within the selected layout safe zone.

## 9. Validation And Failure Policy

Strict mode:
- unknown node type fails
- unknown edge type fails
- invalid node pair fails
- duplicate node IDs fail
- dangling edges fail

Non-strict mode:
- unknown nodes and edges are skipped with warnings
- invalid optional metadata is ignored

Layout failure policy:
- first retry with relaxed spacing
- if still failing, emit a diagnostic error and stop generation

## 10. Acceptance Criteria And Example Scenarios

Acceptance criteria:
- valid YAML produces a PPT that opens in PowerPoint
- overview page is always generated
- topic pages are deterministic for identical input
- no node overlaps beyond tolerance after safe-zone scaling
- colors are resolved from template manifest

Example scenarios:
- linear order fulfillment flow
- two-domain process collaboration
- one overview page plus two topic pages