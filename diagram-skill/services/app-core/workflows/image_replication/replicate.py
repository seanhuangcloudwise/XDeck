"""CLI for image replication workflow phase 1."""

from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import run_image_replication


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Image -> editable PPTX (phase 1 MVP)")
    parser.add_argument("--input", nargs="*", help="Input image paths (single or multiple pages)")
    parser.add_argument("--ir", help="Replication IR file path (.json/.yaml)")
    parser.add_argument("--output", required=True, help="Output PPTX path")
    parser.add_argument("--slide-width", type=int, default=12192000, help="Slide width in EMU")
    parser.add_argument("--slide-height", type=int, default=6858000, help="Slide height in EMU")
    parser.add_argument("--background", default="FFFFFF", help="Slide background color hex")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.input and not args.ir:
        raise SystemExit("Error: provide --input or --ir")

    output = run_image_replication(
        output_path=Path(args.output).expanduser().resolve(),
        image_paths=args.input,
        ir_path=Path(args.ir).expanduser().resolve() if args.ir else None,
        slide_width=args.slide_width,
        slide_height=args.slide_height,
        background_color=args.background,
    )
    print(f"[image-replication] Done: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
