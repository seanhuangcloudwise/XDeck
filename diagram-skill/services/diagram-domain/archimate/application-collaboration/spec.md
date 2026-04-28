# Application Collaboration Spec

## 1. Goal And Scope

This spec defines the MVP implementation rules for ArchiMate application-collaboration diagrams.

The target output is a multi-page PPT that includes:
- one overview page
- zero to three topic pages

This diagram type is used for application landscape and collaboration storytelling in reporting scenarios.

MVP in scope:
- Application Component
- Application Interface
- Application Service
- Data Object
- deterministic layered layout
- overview and topic-page split

MVP out of scope:
- full infrastructure deployment modeling
- runtime sequence semantics
- advanced port routing beyond simple side assignment
- dynamic simulation or metrics heatmaps

## 2. Supported Elements And Relationships

### 2.1 Node Types

Supported node types:
- `application_component`
- `application_interface`
- `application_service`
- `data_object`
- `grouping`

### 2.2 Edge Types

Supported edge types:
- `serving`
- `flow`
- `access`
- `association`

### 2.3 Valid Pair Rules

Valid source-target pairs for MVP:
- `application_component -> application_interface` via `serving` or `association`
- `application_interface -> application_service` via `serving`
- `application_component -> application_service` via `serving`
- `application_service -> data_object` via `access` or `flow`
- `application_component -> application_component` via `flow` or `association`
- `grouping -> any supported node` only as ownership metadata

Invalid pairs must fail validation in strict mode.

## 3. Input YAML Contract Examples

```yaml
diagram_type: application-collaboration
title: Application Cooperation Overview
strict: true
nodes:
  - id: app_crm
    type: application_component
    label: CRM
    domain: Customer
  - id: api_customer
    type: application_interface
    label: Customer API
    domain: Customer
  - id: svc_profile
    type: application_service
    label: Profile Service
    domain: Customer
  - id: data_profile
    type: data_object
    label: Customer Profile
    domain: Customer
edges:
  - id: e1
    type: serving
    source: app_crm
    target: api_customer
  - id: e2
    type: serving
    source: api_customer
    target: svc_profile
  - id: e3
    type: access
    source: svc_profile
    target: data_profile
topics:
  strategy: domain
```

Required and optional field rules are the same as business-process unless this spec overrides them.

## 4. Semantic Layering Rules

The layout direction is left to right.

Layer order for MVP:
1. `application_component`
2. `application_interface`
3. `application_service`
4. `data_object`

Special rules:
- interfaces should stay adjacent to their owning component where ownership is inferable
- data objects should stay close to the service or component that primarily accesses them
- cross-domain application components may be separated by grouping or topic partition rather than forced into one compact cluster

## 5. Partition Rules

Default single-page threshold:
- node count less than 16
- edge count less than 22

If threshold is exceeded, generate overview + topic pages.

Topic split priority:
1. `domain`
2. application ownership group
3. dense subgraph clustering

Overview page rules:
- preserve major systems and cross-domain integrations
- collapse minor interfaces when necessary
- retain important data-object destinations only when they clarify system cooperation

Topic page rules:
- expand one domain or collaboration cluster per page
- keep external dependencies as reference stubs when needed

## 6. Layout Algorithm And Parameter Presets

The layout engine for MVP is Dagre.

Overview preset:
- `rankdir = LR`
- `nodesep = 75`
- `ranksep = 120`
- `edgesep = 50`
- `marginx = 30`
- `marginy = 30`

Topic-page preset:
- `rankdir = LR`
- `nodesep = 85`
- `ranksep = 130`
- `edgesep = 55`
- `marginx = 30`
- `marginy = 30`

Post-layout rules:
- align interfaces near the side of their owning application component
- prefer horizontal service chains
- scale into safe zone without distorting text boxes

## 7. Rendering Rules

Node rendering:
- `application_component`: main system box
- `application_interface`: narrower interface box
- `application_service`: service box with distinct internal style
- `data_object`: data artifact box with lighter treatment
- `grouping`: background group frame

Edge rendering:
- `serving`: solid directional connector
- `flow`: directional connector with lighter style
- `access`: dashed connector
- `association`: thin neutral connector

Labels:
- application component and service labels centered
- data object labels may wrap to two lines
- overview page may use abbreviated labels if provided

Annotations:
- cross-domain calls may carry small domain badges
- topic pages must show overview reference IDs

## 8. Template Inheritance Rules

All colors and layout-safe positioning must inherit from template manifests.

Allowed usage:
- template primary / secondary / accent roles
- derived lightness adjustments from template colors

Disallowed usage:
- hardcoded fixed palette for application types
- per-type theme overrides outside manifest-derived rules

## 9. Validation And Failure Policy

Strict mode:
- invalid types fail
- invalid type pairs fail
- missing node references fail
- duplicate IDs fail

Non-strict mode:
- unsupported metadata is ignored
- unsupported relations are skipped with warnings

Layout failure policy:
- retry with expanded spacing and simplified labels
- if still failing, stop generation with diagnostics

## 10. Acceptance Criteria And Example Scenarios

Acceptance criteria:
- valid YAML produces a PPT that opens in PowerPoint
- overview page preserves major cross-system cooperation
- topic pages are deterministic for identical input
- data objects remain visually attached to their logical producers or consumers
- colors are resolved from template manifest

Example scenarios:
- CRM, order, and billing collaboration
- application cooperation overview with two domain topic pages
- service and data-object expansion on topic pages