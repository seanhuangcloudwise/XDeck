"""Validate a slide_specs JSON file for pptx_engine compatibility.

CLI usage:
    python services/app-core/workflows/ppt_replica/validate.py <specs.json>

Outputs a JSON report to stdout:
    { "valid": bool, "errors": [...], "warnings": [...] }

Logic lives in validators/ subpackage; this file is a thin CLI entry point.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Support both package import and direct script execution.
try:
    from .validators import validate_specs
except ImportError:
    # Direct script execution — add parent to path so relative imports work
    _HERE = Path(__file__).resolve().parent
    sys.path.insert(0, str(_HERE.parent))
    from ppt_replica.validators import validate_specs


# ── CLI ───────────────────────────────────────────────────────────

def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python services/app-core/workflows/ppt_replica/validate.py <specs.json>", file=sys.stderr)
        sys.exit(1)

    specs_path = Path(sys.argv[1])
    if not specs_path.exists():
        print(json.dumps({"valid": False, "errors": [f"File not found: {specs_path}"], "warnings": []}))
        sys.exit(1)

    with open(specs_path, encoding="utf-8") as f:
        data = json.load(f)

    report = validate_specs(data)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    sys.exit(0 if report["valid"] else 1)


if __name__ == "__main__":
    main()
