"""Orchestrator for image replication workflow phase 1."""

from __future__ import annotations

import json
import os
import sys
import dataclasses
from pathlib import Path
from typing import Any

import yaml

from pptx_engine import PptxGenerator
from workflows.image_replication.contract import ReplicationDocument, ReplicationElement, ReplicationPage
from workflows.image_replication.ir_to_slidespec import replication_ir_to_slide_specs


class ImageReplicationOrchestrator:
    """Build replication IR and render to editable PPTX on white canvas."""

    def __init__(self, vision_provider: str = "claude"):
        self.vision_provider_name = vision_provider

    @staticmethod
    def _resolve_source_image(
        page_source_image: str | None,
        base_dir: Path,
        fallback_image_paths: list[str] | None,
        page_idx: int,
    ) -> Path | None:
        """Resolve a usable source image path, falling back when the primary doesn't exist."""
        candidates: list[str] = []
        if page_source_image:
            candidates.append(page_source_image)
        if fallback_image_paths and page_idx < len(fallback_image_paths):
            candidates.append(fallback_image_paths[page_idx])
        for hint in candidates:
            p = Path(hint)
            if p.is_absolute():
                if p.exists():
                    return p
            else:
                # Try relative to CWD first, then relative to base_dir
                if p.exists():
                    return p.resolve()
                resolved = (base_dir / p).resolve()
                if resolved.exists():
                    return resolved
        return None

    def run(
        self,
        output_path: str | Path,
        image_paths: list[str] | None = None,
        ir_path: str | Path | None = None,
        slide_width: int = 12192000,
        slide_height: int = 6858000,
        background_color: str = "FFFFFF",
        save_ir: bool = True,
        enhance_connectors: bool = True,
        enhance_shapes: bool = True,
    ) -> Path:
        output = Path(output_path)

        # ── Step 1: Obtain initial IR ──
        if ir_path:
            ir_file = Path(ir_path)
            document = self._load_ir(ir_file)
            document.slide_width = int(slide_width or document.slide_width)
            document.slide_height = int(slide_height or document.slide_height)
            if background_color:
                document.background_color = background_color
            base_dir = ir_file.parent
        else:
            if not image_paths:
                raise ValueError("Either image_paths or ir_path must be provided.")
            document = self._analyze_images(
                image_paths=image_paths,
                slide_width=slide_width,
                slide_height=slide_height,
                background_color=background_color,
            )
            base_dir = Path.cwd()

        # ── Step 2-5: Enhance from source image (single pass per page) ──
        if enhance_shapes or enhance_connectors:
            document = self._enhance_from_source_image(
                document=document,
                base_dir=base_dir,
                fallback_image_paths=image_paths,
                enhance_shapes=enhance_shapes,
                enhance_connectors=enhance_connectors,
            )

        # ── Step 6: Save enhanced IR ──
        if save_ir:
            ir_out = output.with_suffix(".ir.json")
            self._save_ir(document, ir_out)
            print(f"[replicate] IR saved: {ir_out}", file=sys.stderr)

        # ── Step 7: Render PPTX ──
        slide_specs = replication_ir_to_slide_specs(document)
        generator = PptxGenerator()
        return generator.generate_white_canvas(
            slide_specs=slide_specs,
            output_path=output,
            slide_width=document.slide_width,
            slide_height=document.slide_height,
            background_color=document.background_color,
        )

    def _analyze_images(
        self,
        image_paths: list[str],
        slide_width: int,
        slide_height: int,
        background_color: str,
    ) -> ReplicationDocument:
        """Try vision-based analysis, fall back to picture mode if unavailable."""
        provider = self._try_create_vision_provider()
        if provider is None:
            print("[replicate] No vision API key found, using picture fallback.", file=sys.stderr)
            return self._build_picture_fallback_document(
                image_paths=image_paths,
                slide_width=slide_width,
                slide_height=slide_height,
                background_color=background_color,
            )

        from workflows.image_replication.vision_prompts import ANALYSIS_PROMPT

        all_pages: list[ReplicationPage] = []
        for img_path in image_paths:
            path = Path(img_path).expanduser().resolve()
            if not path.exists():
                raise FileNotFoundError(f"Input image not found: {path}")

            print(f"[replicate] Analyzing: {path.name} ...", file=sys.stderr)
            try:
                result = provider.analyze_image(str(path), ANALYSIS_PROMPT)
                doc = ReplicationDocument.from_dict(result)

                # CV coordinate refinement
                refined_pages = self._refine_with_cv(doc.pages, str(path), slide_width, slide_height)
                all_pages.extend(refined_pages)
            except Exception as e:
                print(f"[replicate] Vision failed for {path.name}: {e}. Using picture fallback.", file=sys.stderr)
                pic = ReplicationElement(
                    kind="picture",
                    name=f"fallback_{path.stem}",
                    x=0, y=0,
                    cx=int(slide_width), cy=int(slide_height),
                    image_path=str(path),
                )
                all_pages.append(ReplicationPage(elements=[pic], source_image=str(path)))

        return ReplicationDocument(
            pages=all_pages,
            slide_width=int(slide_width),
            slide_height=int(slide_height),
            background_color=background_color,
        )

    def _try_create_vision_provider(self):
        """Create vision provider if API key available, else return None."""
        try:
            from workflows.image_replication.vision_provider import create_vision_provider
            return create_vision_provider(self.vision_provider_name)
        except (ValueError, ImportError):
            return None

    def _load_ir(self, ir_path: Path) -> ReplicationDocument:
        if not ir_path.exists():
            raise FileNotFoundError(f"IR file not found: {ir_path}")

        with open(ir_path, encoding="utf-8") as f:
            if ir_path.suffix.lower() in {".yaml", ".yml"}:
                raw: dict[str, Any] = yaml.safe_load(f) or {}
            else:
                raw = json.load(f)

        document = ReplicationDocument.from_dict(raw)
        if not document.pages:
            raise ValueError("IR must contain at least one page.")
        return document

    def _build_picture_fallback_document(
        self,
        image_paths: list[str],
        slide_width: int,
        slide_height: int,
        background_color: str,
    ) -> ReplicationDocument:
        pages: list[ReplicationPage] = []

        for idx, path_str in enumerate(image_paths):
            path = Path(path_str).expanduser().resolve()
            if not path.exists():
                raise FileNotFoundError(f"Input image not found: {path}")

            # Phase 1 fallback: keep source image editable as picture on white canvas.
            pic = ReplicationElement(
                kind="picture",
                name=f"replicated_picture_{idx + 1}",
                x=0,
                y=0,
                cx=int(slide_width),
                cy=int(slide_height),
                image_path=str(path),
            )
            pages.append(ReplicationPage(elements=[pic], source_image=str(path)))

        return ReplicationDocument(
            pages=pages,
            slide_width=int(slide_width),
            slide_height=int(slide_height),
            background_color=background_color,
        )

    def _save_ir(self, document: ReplicationDocument, path: Path) -> None:
        """Persist generated IR for debugging and re-runs."""
        import dataclasses

        def _to_dict(obj: Any) -> Any:
            if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
                return {k: _to_dict(v) for k, v in dataclasses.asdict(obj).items()}
            if isinstance(obj, list):
                return [_to_dict(i) for i in obj]
            return obj

        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_to_dict(document), f, indent=2, ensure_ascii=False)

    def _enhance_from_source_image(
        self,
        document: ReplicationDocument,
        base_dir: Path,
        fallback_image_paths: list[str] | None,
        enhance_shapes: bool = True,
        enhance_connectors: bool = True,
    ) -> ReplicationDocument:
        """Single-pass enhancement: analyze source image and refine IR.

        For each page, converts to raw dict ONCE, runs all enhancements
        against the source image in order, then converts back ONCE:
          1. Shape styles (fill, border, roundRect/rect, dashed borders)
          2. Connector styles (straight/curved, color, width, dash)
          3. Missing connector discovery (corridor probing)
        """
        try:
            from workflows.image_replication.cv_pil_extract_enhanced import (
                enhance_shape_styles,
                detect_connector_styles,
                load_connector_enhancement_profile,
                rewrite_ir_with_visible_connectors,
                discover_connectors_by_skeleton,
            )
        except Exception as e:
            print(f"[replicate] CV enhancement unavailable: {e}", file=sys.stderr)
            return document

        enhanced_pages: list[ReplicationPage] = []
        stats = {"shapes": 0, "conn_pages": 0, "discovered": 0}

        for idx, page in enumerate(document.pages):
            source_path = self._resolve_source_image(
                page.source_image, base_dir, fallback_image_paths, idx,
            )
            if source_path is None:
                enhanced_pages.append(page)
                continue

            print(f"[replicate] Enhancing page {idx + 1} from: {source_path}", file=sys.stderr)

            # Convert to raw dict ONCE
            raw_page = dataclasses.asdict(page)
            raw_doc = {
                "slide_width": int(document.slide_width),
                "slide_height": int(document.slide_height),
                "background_color": str(document.background_color),
                "pages": [raw_page],
            }
            changed = False

            # ── 2. Shape styles: fill, border color, roundRect, dashed borders ──
            if enhance_shapes:
                try:
                    count = enhance_shape_styles(raw_doc, str(source_path))
                    if count > 0:
                        stats["shapes"] += count
                        changed = True
                except Exception as e:
                    print(f"[replicate]   Shape enhancement skipped: {e}", file=sys.stderr)

            # ── 3. Connector styles: straight/curved, color, width, dash ──
            if enhance_connectors:
                elements = raw_doc["pages"][0].get("elements", [])
                has_connectors = any(el.get("kind") == "connector" for el in elements)
                if has_connectors:
                    try:
                        profile = load_connector_enhancement_profile(str(source_path))
                        styles = detect_connector_styles(str(source_path), raw_doc, profile=profile)
                        if styles:
                            rewrite_ir_with_visible_connectors(raw_doc, styles, profile=profile)
                            stats["conn_pages"] += 1
                            changed = True
                    except Exception as e:
                        print(f"[replicate]   Connector enhancement skipped: {e}", file=sys.stderr)

                # ── 4. Missing connector discovery ──
                try:
                    existing_connectors = [
                        el for el in raw_doc["pages"][0].get("elements", [])
                        if el.get("kind") == "connector"
                    ]
                    new_connectors = discover_connectors_by_skeleton(
                        ir_data=raw_doc,
                        image_path=str(source_path),
                        existing_connectors=existing_connectors,
                        max_new=15,
                    )
                    if new_connectors:
                        raw_doc["pages"][0]["elements"].extend(new_connectors)
                        stats["discovered"] += len(new_connectors)
                        changed = True
                except Exception as e:
                    print(f"[replicate]   Connector discovery skipped: {e}", file=sys.stderr)

            # Convert back to dataclass ONCE
            if changed:
                new_page = ReplicationPage.from_dict(raw_doc["pages"][0])
                new_page.source_image = str(source_path)
                enhanced_pages.append(new_page)
            else:
                enhanced_pages.append(page)

        # Summary
        if stats["shapes"] > 0:
            print(f"[replicate] Shape enhancement: {stats['shapes']} shape(s) updated.", file=sys.stderr)
        if stats["conn_pages"] > 0:
            print(f"[replicate] Connector enhancement applied on {stats['conn_pages']} page(s).", file=sys.stderr)
        if stats["discovered"] > 0:
            print(f"[replicate] Connector discovery: {stats['discovered']} new connector(s).", file=sys.stderr)

        return ReplicationDocument(
            pages=enhanced_pages,
            slide_width=int(document.slide_width),
            slide_height=int(document.slide_height),
            background_color=str(document.background_color),
        )

    def _refine_with_cv(
        self,
        pages: list[ReplicationPage],
        image_path: str,
        slide_width: int,
        slide_height: int,
    ) -> list[ReplicationPage]:
        """Use CV candidate boxes to snap element coordinates."""
        try:
            from workflows.image_replication.cv_processor import (
                extract_candidate_boxes,
                get_image_dimensions,
                refine_element_coordinates,
            )
        except ImportError:
            return pages

        try:
            img_w, img_h = get_image_dimensions(image_path)
            candidates = extract_candidate_boxes(image_path)
            if not candidates:
                return pages

            print(f"[replicate] CV found {len(candidates)} candidate boxes, refining...", file=sys.stderr)

            refined_pages: list[ReplicationPage] = []
            for page in pages:
                raw_elements = []
                for e in page.elements:
                    d = {"kind": e.kind, "x": e.x, "y": e.y, "cx": e.cx, "cy": e.cy}
                    raw_elements.append(d)

                refined_coords = refine_element_coordinates(
                    raw_elements, candidates, img_w, img_h, slide_width, slide_height,
                )

                new_elements = []
                for orig, refined in zip(page.elements, refined_coords):
                    elem = ReplicationElement(
                        kind=orig.kind,
                        x=refined["x"], y=refined["y"],
                        cx=refined["cx"], cy=refined["cy"],
                        name=orig.name, preset=orig.preset, text=orig.text,
                        font_name=orig.font_name, font_size=orig.font_size,
                        fill=orig.fill, line_color=orig.line_color,
                        line_width=orig.line_width, text_color=orig.text_color,
                        image_path=orig.image_path, image_data=orig.image_data,
                        source_name=orig.source_name, target_name=orig.target_name,
                        connector_preset=orig.connector_preset,
                        source_anchor_idx=orig.source_anchor_idx,
                        target_anchor_idx=orig.target_anchor_idx,
                        extra=orig.extra,
                    )
                    new_elements.append(elem)

                refined_pages.append(ReplicationPage(elements=new_elements, source_image=page.source_image))

            return refined_pages
        except Exception as e:
            print(f"[replicate] CV refinement skipped: {e}", file=sys.stderr)
            return pages
