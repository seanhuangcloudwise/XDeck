"""ELK Layout Service Wrapper.

Provides a Python interface to the Node.js elkjs layout service.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path



def compute_elk_layout(nodes: list[dict], edges: list[dict], config: dict) -> dict:
    """Call ELK layout engine and return positioned graph."""
    service_path = Path(__file__).parent / "elk-layout.js"

    if not service_path.exists():
        raise FileNotFoundError(f"ELK layout service not found: {service_path}")

    input_data = {
        "nodes": nodes,
        "edges": edges,
        "config": config,
    }

    try:
        result = subprocess.run(
            ["node", str(service_path)],
            input=json.dumps(input_data),
            capture_output=True,
            text=True,
            timeout=45,
        )

        if result.returncode != 0:
            error_msg = result.stderr or result.stdout
            raise RuntimeError(f"ELK layout failed: {error_msg}")

        output = json.loads(result.stdout)
        if "error" in output:
            raise RuntimeError(f"ELK error: {output['error']}")

        return output

    except subprocess.TimeoutExpired:
        raise RuntimeError("ELK layout timeout (45s)")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON from ELK service: {exc}")
    except FileNotFoundError:
        raise RuntimeError("Node.js not found. Install Node.js to use ELK layout.")
