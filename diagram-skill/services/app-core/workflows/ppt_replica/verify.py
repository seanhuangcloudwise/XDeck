"""Verify a rendered PPTX against its source slide_specs.

CLI usage:
    python services/app-core/workflows/ppt_replica/verify.py <specs.json> <output.pptx>

Outputs a JSON report to stdout.

Logic lives in verifiers/ subpackage; this file is a thin CLI entry point.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Support both package import and direct script execution.
try:
    from .verifiers import verify
except ImportError:
    _HERE = Path(__file__).resolve().parent
    sys.path.insert(0, str(_HERE.parent))
    from ppt_replica.verifiers import verify


# ── CLI ───────────────────────────────────────────────────────────

def main() -> None:
    if len(sys.argv) < 3:
        print(
            "Usage: python services/app-core/workflows/ppt_replica/verify.py <specs.json> <output.pptx>",
            file=sys.stderr,
        )
        sys.exit(1)

    specs_path = Path(sys.argv[1])
    pptx_path = Path(sys.argv[2])

    if not specs_path.exists():
        print(f"Error: specs file not found: {specs_path}", file=sys.stderr)
        sys.exit(1)
    if not pptx_path.exists():
        print(f"Error: PPTX file not found: {pptx_path}", file=sys.stderr)
        sys.exit(1)

    with open(specs_path, encoding="utf-8") as f:
        data = json.load(f)

    report = verify(data, pptx_path)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    sys.exit(0 if report["pass"] else 1)


if __name__ == "__main__":
    main()
