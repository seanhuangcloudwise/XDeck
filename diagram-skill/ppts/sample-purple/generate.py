"""Generate: sample-purple

基于 light-purple 母版的产品介绍示例 PPT。

Usage:
    cd ppts/sample-purple
    python generate.py
"""

import sys
from pathlib import Path

# ── 项目路径 ──────────────────────────────────────────────
PROJECT_DIR = Path(__file__).resolve().parent
DIAGRAM_SKILL_ROOT = PROJECT_DIR.parent.parent

sys.path.insert(0, str(DIAGRAM_SKILL_ROOT / "services" / "app-core"))
from pptx_engine import TemplateManifest, PptxGenerator

# ── 配置 ──────────────────────────────────────────────────
TEMPLATE_ID = "light-purple"
DATA_FILE = PROJECT_DIR / "slides.yaml"
OUTPUT_FILE = PROJECT_DIR / "sample-purple.pptx"


def load_slides() -> list[dict]:
    import yaml
    with open(DATA_FILE, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data.get("slides", data) if isinstance(data, dict) else data


def main():
    template_dir = DIAGRAM_SKILL_ROOT / "services" / "template-domain" / TEMPLATE_ID
    manifest = TemplateManifest(template_dir / "manifest.json")

    slide_specs = load_slides()
    print(f"[sample-purple] Generating {len(slide_specs)} slides ...")
    print(f"  Template : {manifest.template_id}")
    print(f"  Data     : {DATA_FILE.relative_to(PROJECT_DIR)}")
    print(f"  Output   : {OUTPUT_FILE.name}")

    generator = PptxGenerator(manifest)
    result = generator.generate(slide_specs, OUTPUT_FILE)

    print(f"  Done     : {result}")
    print(f"  Accent1  : #{manifest.color_scheme.get('accent1', '?')}")


if __name__ == "__main__":
    main()
