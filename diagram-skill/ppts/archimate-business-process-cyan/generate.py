"""Generate: archimate-business-process-cyan

Use the light-cyan template to render the ArchiMate business-process fixture.

Usage:
    cd ppts/archimate-business-process-cyan
    python generate.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DIAGRAM_SKILL_ROOT = PROJECT_DIR.parent.parent
TYPE_DIR = DIAGRAM_SKILL_ROOT / "services" / "diagram-domain" / "archimate" / "business-process"

sys.path.insert(0, str(DIAGRAM_SKILL_ROOT / "services" / "app-core"))
sys.path.insert(0, str(TYPE_DIR))
sys.path.insert(0, str(TYPE_DIR.parent))   # archimate/ — makes `from core.X import Y` work

from ingest import load_document
from page_builder import build_slide_specs
from pptx_engine import TemplateManifest, PptxGenerator


TEMPLATE_ID = "light-cyan"
DATA_FILE = PROJECT_DIR / "graph.yaml"
OUTPUT_FILE = PROJECT_DIR / "archimate-business-process-cyan.pptx"
DEFAULT_LAYOUT = "slideLayout3.xml"


def normalize_slide_specs(slide_specs: list[dict]) -> list[dict]:
    normalized: list[dict] = []
    for slide in slide_specs:
        normalized.append(
            {
                "layout": slide.get("layout") or DEFAULT_LAYOUT,
                "content": slide.get("content", {}),
                "shapes": slide.get("shapes", []),
                "meta": slide.get("meta", {}),
            }
        )
    return normalized


def main() -> None:
    template_dir = DIAGRAM_SKILL_ROOT / "services" / "template-domain" / TEMPLATE_ID
    manifest = TemplateManifest(template_dir / "manifest.json")

    # 安全区定义: header 与 footer 之间区域
    slide_w = 12192000
    slide_h = 6858000
    side_padding = 280000
    top_padding = 100000
    bottom_padding = 100000

    header_bottom = 520000  # fallback
    layout = manifest.get_layout_by_file(DEFAULT_LAYOUT)
    if layout:
        for ph in layout.get("placeholders", []):
            if ph.get("phType") == "title" and "y" in ph and "cy" in ph:
                header_bottom = int(ph["y"]) + int(ph["cy"]) + top_padding
                break

    # footer placeholder 通常在母版底部，manifest 未必带坐标，这里留固定保留区
    footer_top = slide_h - 320000 - bottom_padding

    if footer_top <= header_bottom + 300000:
        # 极端模板保护
        header_bottom = 520000
        footer_top = slide_h - 420000

    content_area = {
        "x": side_padding,
        "y": header_bottom,
        "width": slide_w - side_padding * 2,
        "height": max(1000000, footer_top - header_bottom),
    }

    document = load_document(DATA_FILE)
    slide_specs = normalize_slide_specs(build_slide_specs(document, content_area=content_area))

    print(f"[archimate-business-process-cyan] Generating {len(slide_specs)} slides ...")
    print(f"  Template : {manifest.template_id}")
    print(f"  Data     : {DATA_FILE.relative_to(PROJECT_DIR)}")
    print(f"  Output   : {OUTPUT_FILE.name}")
    print(f"  ContentArea: {content_area}")

    generator = PptxGenerator(manifest)
    result = generator.generate(slide_specs, OUTPUT_FILE)

    print(f"  Done     : {result}")
    print(f"  Accent1  : #{manifest.color_scheme.get('accent1', '?')}")


if __name__ == "__main__":
    main()