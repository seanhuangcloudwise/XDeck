"""Prompt builders for unified extraction pipeline."""

from __future__ import annotations


def build_qualification_prompt() -> str:
    return (
        "Determine whether this image is a PPT-native technical diagram that can be rebuilt with editable "
        "PowerPoint objects (shapes/connectors/text). Return JSON only: "
        "{\"convertible\": bool, \"score\": float, \"diagram_type\": str, \"reasons\": [str]}."
    )


def build_unified_extraction_prompt() -> str:
    return """
Extract ALL diagram content in a single pass as PPT-native objects. Return JSON only.
Schema:
{
  "version": "1.0",
  "document_id": "doc_id",
  "source_images": ["input.png"],
  "pages": [{
    "page_id": "page_1",
    "page_index": 0,
    "objects": [{
      "id": "obj_1",
      "kind": "shape|connector|text_box|picture|group|table|chart|smartart|line|freeform",
      "bbox_norm": {"x":0.0,"y":0.0,"w":0.0,"h":0.0},
      "name": "human_readable_name|null",
      "rotation": 0.0,
      "z_index": 0,
      "semantic_role": "container|label|node|decoration|unknown|null",
      "confidence": 0.0,
      "preset": "RECTANGLE|ROUNDED_RECTANGLE|OVAL|DIAMOND|HEXAGON|FLOWCHART_PROCESS|...",
      "connector_preset": "STRAIGHT|ELBOW|CURVE|null",
      "fill": {"type": "solid|none", "color": "RRGGBB|null", "alpha": 1.0},
      "line": {"color": "RRGGBB|null", "width_pt": 1.0, "dash_style": "solid|dash|dot"},
      "text_frame": {
        "paragraphs": [{
          "align": "left|center|right|justify|null",
          "runs": [{
            "text": "...",
            "font_family": "font name|null",
            "font_size": 12.0,
            "bold": true,
            "italic": false,
            "underline": false,
            "color": "RRGGBB|null"
          }]
        }]
      },
      "source_name": "source object id|null",
      "target_name": "target object id|null",
      "source_anchor_idx": 0,
      "target_anchor_idx": 1,
      "arrowhead_start": {"style": "none|triangle|stealth|oval"},
      "arrowhead_end": {"style": "none|triangle|stealth|oval"},
      "waypoints": [{"x":0.0,"y":0.0}],
      "image_path": "file path|null",
      "image_data": "base64|null",
      "children_ids": ["obj_2", "obj_3"],
      "rows": 0,
      "cols": 0,
      "cells": [],
      "chart_type": "bar|line|pie|null",
      "series": [],
      "smartart_type": "name|null",
      "nodes": [],
      "path": [],
      "evidence": {"source_kind": "copilot", "notes": ["optional"]}
    }]
  }]
}
Rules:
- Use a SINGLE objects array per page.
- Use PPT-native object kinds only.
- For shapes, use PPT-native shape preset names such as RECTANGLE, ROUNDED_RECTANGLE, OVAL, DIAMOND, FLOWCHART_PROCESS.
- For connectors, use PPT-native connector preset names STRAIGHT, ELBOW, or CURVE.
- Prefer shape with text_frame instead of separate text_box when text is clearly inside a shape.
- Use text_box only for truly floating text.
- Use normalized coordinates in [0,1].
- connector source_name and target_name must reference existing object ids.
- Return complete JSON only, no markdown, no comments.
- If an object cannot be confidently mapped to a PPT-native object, use picture or freeform.
""".strip()


def build_schema_repair_prompt(bad_json: str, errors: str) -> str:
    return (
        "Repair the following JSON to satisfy schema constraints. Return fixed JSON only.\n"
        f"Errors:\n{errors}\n"
        f"JSON:\n{bad_json}"
    )


def build_cross_review_prompt(extraction_json: str) -> str:
    return (
        "Review the extracted diagram JSON for conflicts, missing links, and inconsistent styles. "
        "Return JSON only: {\"issues\": [{\"severity\":\"low|medium|high\",\"path\":\"...\",\"reason\":\"...\",\"suggestion\":\"...\"}]}\n"
        f"Extraction:\n{extraction_json}"
    )
