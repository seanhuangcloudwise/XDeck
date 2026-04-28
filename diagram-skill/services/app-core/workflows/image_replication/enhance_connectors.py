#!/usr/bin/env python3
"""Engineerized connector enhancement runner.

Usage:
  /Volumes/work/Workspace/XDeck/.venv/bin/python scripts/enhance_connectors.py \
    --source ppts/image-replication-mvp/source.png \
    --input-ir ppts/image-replication-mvp/archimate-measured-v3.ir.json \
    --output-ir ppts/image-replication-mvp/archimate-measured-v8.ir.json \
    --output-pptx ppts/image-replication-mvp/archimate-measured-v8.pptx
"""

from __future__ import annotations

import argparse
import importlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "services" / "app-core"))

enhanced = importlib.import_module("workflows.image_replication.cv_pil_extract_enhanced")
detect_connector_styles = enhanced.detect_connector_styles
generate_connector_table = enhanced.generate_connector_table
load_connector_enhancement_profile = enhanced.load_connector_enhancement_profile
rewrite_ir_with_visible_connectors = enhanced.rewrite_ir_with_visible_connectors


def _abs(path_value: str) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else (ROOT / path).resolve()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run connector enhancement with profile-based strategy")
    parser.add_argument("--source", required=True, help="Input source image path")
    parser.add_argument("--input-ir", required=True, help="Input IR JSON path")
    parser.add_argument("--output-ir", required=True, help="Output IR JSON path")
    parser.add_argument("--output-pptx", help="Optional output PPTX path")
    parser.add_argument("--font", default="Segoe UI", help="PPT default font")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source_path = _abs(args.source)
    input_ir_path = _abs(args.input_ir)
    output_ir_path = _abs(args.output_ir)

    if not source_path.exists():
        raise SystemExit(f"Source image not found: {source_path}")
    if not input_ir_path.exists():
        raise SystemExit(f"Input IR not found: {input_ir_path}")

    ir_data = json.loads(input_ir_path.read_text(encoding="utf-8"))
    profile = load_connector_enhancement_profile(str(source_path))

    styles = detect_connector_styles(str(source_path), ir_data, profile=profile)
    print(generate_connector_table(styles))

    rewrite_ir_with_visible_connectors(ir_data, styles, profile=profile)
    output_ir_path.write_text(json.dumps(ir_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[enhance_connectors] Output IR: {output_ir_path}")

    if args.output_pptx:
        output_pptx_path = _abs(args.output_pptx)
        generate_script = ROOT / "ppts" / "image-replication-mvp" / "generate.py"
        cmd = [
            str(ROOT.parent / ".venv" / "bin" / "python"),
            str(generate_script),
            "--ir",
            str(output_ir_path),
            "--output",
            str(output_pptx_path),
            "--font",
            args.font,
        ]
        subprocess.run(cmd, check=True, cwd=str(generate_script.parent))
        print(f"[enhance_connectors] Output PPTX: {output_pptx_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
