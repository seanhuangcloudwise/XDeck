"""Verifiers package — aggregates sub-verifiers into verify()."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pptx import Presentation as PptxPresentation

from .readback import load_pptx, categorize_shapes
from .shape_equiv import check_shape_equivalence
from .connector_equiv import check_connector_equivalence
from .report import build_report


def verify(specs_data: dict[str, Any], pptx_path: str | Path) -> dict:
    """Compare a slide_specs dict against a rendered PPTX. Returns structured report."""
    pptx_path = Path(pptx_path)
    if not pptx_path.exists():
        return {"pass": False, "issues": [f"PPTX file not found: {pptx_path}"]}

    prs = load_pptx(pptx_path)
    slides_spec = specs_data.get("slides", [])

    issues: list[str] = []
    slide_reports: list[dict] = []

    actual_slide_count = len(prs.slides)
    expected_slide_count = len(slides_spec)

    if actual_slide_count != expected_slide_count:
        issues.append(
            f"Slide count mismatch: expected {expected_slide_count}, got {actual_slide_count}"
        )

    for si in range(min(actual_slide_count, expected_slide_count)):
        spec_slide = slides_spec[si]
        actual_slide = prs.slides[si]

        spec_shapes = spec_slide.get("shapes", [])
        actual_nodes, actual_connectors, actual_by_name = categorize_shapes(actual_slide)

        spec_nodes = [s for s in spec_shapes if s.get("shape_type") != "connector"]
        spec_connectors = [s for s in spec_shapes if s.get("shape_type") == "connector"]

        slide_issues: list[str] = []

        # Count checks
        if len(actual_nodes) < len(spec_nodes):
            slide_issues.append(
                f"slide[{si}]: shape count low — expected {len(spec_nodes)}, "
                f"got {len(actual_nodes)} (missing {len(spec_nodes) - len(actual_nodes)})"
            )

        # Shape equivalence
        shape_devs, shape_iss = check_shape_equivalence(si, spec_nodes, actual_by_name)
        slide_issues.extend(shape_iss)

        # Connector equivalence
        conn_iss = check_connector_equivalence(si, spec_connectors, actual_connectors, actual_by_name)
        slide_issues.extend(conn_iss)

        # Text coverage
        spec_texts = [(s.get("name"), s.get("text")) for s in spec_nodes if s.get("text")]
        texts_found = 0
        for name, expected_text in spec_texts:
            ashp = actual_by_name.get(name)
            if ashp is None:
                slide_issues.append(f"slide[{si}]: shape '{name}' not found in PPTX")
                continue
            if not hasattr(ashp, "text_frame"):
                continue
            actual_text = ashp.text_frame.text.strip()
            if expected_text and expected_text.strip() in actual_text:
                texts_found += 1
            elif expected_text:
                slide_issues.append(
                    f"slide[{si}]: text mismatch in '{name}' — "
                    f"expected '{expected_text[:40]}', got '{actual_text[:40]}'"
                )

        issues.extend(slide_issues)
        slide_reports.append({
            "slide_index": si,
            "expected_shapes": len(spec_nodes),
            "actual_shapes": len(actual_nodes),
            "expected_connectors": len(spec_connectors),
            "actual_connectors": len(actual_connectors),
            "expected_texts": len(spec_texts),
            "texts_found": texts_found,
            "coord_deviations": shape_devs,
            "issues": slide_issues,
        })

    return build_report(
        expected_slide_count, actual_slide_count,
        slide_reports, issues,
    )
