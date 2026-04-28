# Image Replication Plan (3 Phases, White Canvas)

Status: confirmed (2026-03-28)

## 1. Boundary Constraints
- New workflow must be fully isolated from `services/diagram-domain/**`.
- New workflow must not depend on custom templates/masters under `services/template-domain/**`.
- Rendering canvas must be a blank white PPT canvas.
- Reuse app-core rendering path and avoid parallel export pipelines.

## 2. End-to-End Flow
- Input images -> candidate extraction -> semantic recognition -> element routing -> IR validation -> rendering -> PPTX output.
- Routing rules:
  - mappable built-in shape -> `shape`
  - non-mappable element -> `picture`
  - text area -> `text_box`
  - line/arrow -> `connector`
- Font policy:
  - recognized usable font -> apply directly
  - otherwise fallback to blank-canvas default theme font
  - otherwise fallback to Calibri

## 3. Technical Stack
- Semantic layer: provider abstraction (Claude / GPT-4o)
- Geometry layer: OpenCV + Pillow
- Geometry enhancement (phase 2+): OpenCV Contrib + Shapely (+ Pyclipper optional)
- Render layer: extend `services/app-core/pptx_engine.py`

## 4. Three-Phase Delivery

### Phase 1: MVP Closed Loop
Goal: run "image -> editable PPT" reliably on white canvas.
- Single and multi-page input support
- Four-way element routing support (shape / picture / text_box / connector)
- Dynamic shape dictionary integration (MSO_AUTO_SHAPE_TYPE)
- Basic font fallback path
- Debug artifacts (IR, logs, crop outputs)

Exit Gate (Gate-MVP):
- End-to-end run succeeds
- Output PPTX is openable/editable
- No dependency on diagram-domain or custom template assets

### Phase 2: Shape Coverage + Style Fidelity
Goal: maximize built-in shape coverage and improve visual fidelity.
- Full mapping regression for dynamic shape dictionary
- Better fill/line/text style restoration
- Better connector and boundary stability via geometry refinement

Exit Gate (Gate-ShapeStyle):
- shape mapping coverage target achieved
- style metrics improved on benchmark set

### Phase 3: Overall Hi-Fi Replication
Goal: high-fidelity replication for complex pages and batch production.
- complex object clipping improvements
- cross-page consistency tuning
- batch stability and quality reporting

Exit Gate (Gate-HiFi):
- high-fidelity benchmark passes
- batch runs are stable, traceable, retryable

## 5. Phase-1 Code Landing (started)
- `services/app-core/workflows/image_replication/`
- `services/app-core/orchestrators/image_replication_orchestrator.py`
- `services/app-core/pptx_engine.py` white-canvas + picture rendering extension
- `generate.py --replicate` entry
