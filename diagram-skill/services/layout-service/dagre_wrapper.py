"""Dagre Layout Service Wrapper

Provides a Python interface to the Node.js dagre layout engine.
Executes dagre-layout.js and communicates via JSON over subprocess stdin/stdout.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


def compute_dagre_layout(
    nodes: list[dict], edges: list[dict], config: dict
) -> dict:
    """Call Dagre layout engine and return positioned graph.
    
    Args:
        nodes: List of node dicts with id, width, height
        edges: List of edge dicts with id, source, target, type
        config: Layout config dict with rankdir, nodesep, ranksep, etc.
        
    Returns:
        Dict with 'nodes' and 'edges' arrays containing layout results.
        Each edge has route_points: list[tuple[int, int]]
    """
    service_path = Path(__file__).parent / "dagre-layout.js"
    
    if not service_path.exists():
        raise FileNotFoundError(f"Dagre layout service not found: {service_path}")
    
    # Prepare input
    input_data = {
        "nodes": nodes,
        "edges": edges,
        "config": config,
    }
    
    # Call Node.js service
    try:
        result = subprocess.run(
            ["node", str(service_path)],
            input=json.dumps(input_data),
            capture_output=True,
            text=True,
            timeout=30,
        )
        
        if result.returncode != 0:
            error_msg = result.stderr or result.stdout
            raise RuntimeError(f"Dagre layout failed: {error_msg}")
        
        output = json.loads(result.stdout)
        
        if "error" in output:
            raise RuntimeError(f"Dagre error: {output['error']}")
        
        return output
        
    except subprocess.TimeoutExpired:
        raise RuntimeError("Dagre layout timeout (30s)")
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Invalid JSON from dagre service: {e}")
    except FileNotFoundError:
        raise RuntimeError("Node.js not found. Install Node.js to use dagre layout.")
