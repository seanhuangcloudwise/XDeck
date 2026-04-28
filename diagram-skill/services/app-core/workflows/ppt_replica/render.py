"""Render a slide_specs JSON file into a PPTX via pptx_engine.

CLI usage:
    python -m services.app_core.workflows.ppt_replica.render <specs.json> <output.pptx>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure services/app-core is on sys.path so we can import pptx_engine.
_APP_CORE = Path(__file__).resolve().parent.parent.parent  # services/app-core/
if str(_APP_CORE) not in sys.path:
    sys.path.insert(0, str(_APP_CORE))

from pptx_engine import PptxGenerator


def render_specs(data: dict, output_path: str | Path) -> Path:
    """Render slide_specs dict → PPTX file. Returns the output path."""
    slide_width = int(data.get("slide_width", 12_192_000))
    slide_height = int(data.get("slide_height", 6_858_000))
    background_color = str(data.get("background_color", "FFFFFF"))

    slides = data.get("slides", [])

    generator = PptxGenerator()
    return generator.generate_white_canvas(
        slide_specs=slides,
        output_path=output_path,
        slide_width=slide_width,
        slide_height=slide_height,
        background_color=background_color,
    )


# ── CLI ───────────────────────────────────────────────────────────

def main() -> None:
    if len(sys.argv) < 3:
        print(
            "Usage: python -m services.app_core.workflows.ppt_replica.render <specs.json> <output.pptx>",
            file=sys.stderr,
        )
        sys.exit(1)

    specs_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])

    if not specs_path.exists():
        print(f"Error: specs file not found: {specs_path}", file=sys.stderr)
        sys.exit(1)

    with open(specs_path, encoding="utf-8") as f:
        data = json.load(f)

    result = render_specs(data, output_path)
    print(json.dumps({"output": str(result)}))


if __name__ == "__main__":
    main()
