from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

from contract import BusinessProcessDocument
from layering import assign_layers
from partition import PagePartition
from presets import OVERVIEW_LAYOUT, TOPIC_LAYOUT

LAYOUT_SERVICE_DIR = Path(__file__).parent.parent.parent.parent / "layout-service"
if str(LAYOUT_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(LAYOUT_SERVICE_DIR))

from dagre_wrapper import compute_dagre_layout
from elk_wrapper import compute_elk_layout


@dataclass(slots=True)
class PositionedNode:
    id: str
    x: int
    y: int
    width: int
    height: int


@dataclass(slots=True)
class LayoutResult:
    page: PagePartition
    nodes: list[PositionedNode]
    edges: list[dict]
    config: dict


NODE_SIZE_STEPS = [
    (150, 52, 14),
    (138, 48, 13),
    (126, 44, 12),
    (114, 40, 11),
    (102, 36, 10),
    (92, 32, 9),
]

LAYOUT_UNIT_TO_EMU = 10000
MIN_EFFECTIVE_FONT_PT = 8.0
SAFE_FILL_RATIO = 0.94
MAX_UPSCALE = 2.0


def _wrap_text_lines(text: str, max_chars: int) -> list[str]:
    wrapped: list[str] = []
    for raw_line in text.splitlines() or [text]:
        words = raw_line.split()
        if not words:
            wrapped.append("")
            continue

        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if len(candidate) <= max_chars:
                current = candidate
            else:
                wrapped.append(current)
                current = word
        wrapped.append(current)

    normalized: list[str] = []
    for line in wrapped:
        if len(line) <= max_chars:
            normalized.append(line)
            continue
        start = 0
        while start < len(line):
            normalized.append(line[start:start + max_chars])
            start += max_chars
    return normalized or [""]


def _node_size_for_label(label: str, node_type: str, base_w: int, base_h: int, font_size: int) -> tuple[int, int]:
    if not label or node_type.startswith("junction_"):
        return base_w, base_h

    avg_char_width = max(5.2, font_size * 0.52)
    line_height = max(12.0, font_size * 1.35)

    text_pad_w = 18.0
    text_pad_h = 14.0
    max_chars = max(4, int(max(40.0, base_w - text_pad_w) / avg_char_width))
    lines = _wrap_text_lines(label, max_chars)
    longest_line = max((len(line) for line in lines), default=1)

    required_w = int(longest_line * avg_char_width + text_pad_w)
    required_h = int(len(lines) * line_height + text_pad_h)

    max_w = int(base_w * 2.4)
    max_h = int(base_h * 2.0)

    return max(base_w, min(required_w, max_w)), max(base_h, min(required_h, max_h))


@dataclass(slots=True)
class _Candidate:
    engine: str
    rankdir: str
    font_size: int
    layout: dict
    min_x: float
    min_y: float
    layout_w_emu: int
    layout_h_emu: int
    scale: float
    score: float
    strict_readability: bool


def _layout_bbox(layout_result: dict) -> tuple[float, float, float, float]:
    nodes = layout_result.get("nodes", [])
    if not nodes:
        return 0.0, 0.0, 0.0, 0.0
    min_x = min(float(n["x"]) for n in nodes)
    min_y = min(float(n["y"]) for n in nodes)
    max_x = max(float(n["x"]) + float(n["width"]) for n in nodes)
    max_y = max(float(n["y"]) + float(n["height"]) for n in nodes)
    return min_x, min_y, max_x, max_y


def _build_edges(layout_result: dict) -> list[dict]:
    return [
        {
            "id": edge["id"],
            "type": edge.get("type", ""),
            "source": edge["source"],
            "target": edge["target"],
            "route_points": [tuple(pt) for pt in edge.get("route_points", [])],
        }
        for edge in layout_result.get("edges", [])
    ]


def _score_candidate(
    layout_w_emu: int,
    layout_h_emu: int,
    safe_w: int,
    safe_h: int,
    scale: float,
    font_size: int,
    engine: str,
) -> float:
    overflow_x = max(0, layout_w_emu - safe_w)
    overflow_y = max(0, layout_h_emu - safe_h)
    overflow_penalty = (overflow_x + overflow_y) / 1000.0

    safe_aspect = safe_w / max(safe_h, 1)
    layout_aspect = layout_w_emu / max(layout_h_emu, 1)
    aspect_penalty = abs(math.log(max(layout_aspect, 1e-6) / max(safe_aspect, 1e-6))) * 120.0

    scale_penalty = (1.0 - scale) * 350.0
    effective_font = max(1.0, font_size * scale)
    readability_penalty = max(0.0, MIN_EFFECTIVE_FONT_PT - effective_font) * 400.0

    # Prefer ELK when quality is close.
    engine_bias = -20.0 if engine == "elk" else 0.0

    return overflow_penalty + aspect_penalty + scale_penalty + readability_penalty + engine_bias


def _safe_area(content_area: dict | None) -> tuple[int, int, int, int]:
    if not content_area:
        return 0, 0, 12192000, 6858000
    return (
        int(content_area["x"]),
        int(content_area["y"]),
        int(content_area["width"]),
        int(content_area["height"]),
    )


def _run_layout(engine: str, nodes: list[dict], edges: list[dict], config: dict) -> dict:
    if engine == "elk":
        return compute_elk_layout(nodes, edges, config)
    return compute_dagre_layout(nodes, edges, config)


def _pick_best_candidate(
    base_config: dict,
    layered_nodes: list,
    edges: list[dict],
    safe_w: int,
    safe_h: int,
) -> _Candidate | None:
    best: _Candidate | None = None

    for strict_readability in [True, False]:
        best = None

        # Try Dagre first to avoid ELK timeout amplification in candidate loops.
        for engine in ["dagre", "elk"]:
            for rankdir in ["LR", "TB"]:
                for node_w, node_h, font_size in NODE_SIZE_STEPS:
                    config = dict(base_config)
                    config["rankdir"] = rankdir
                    config["target_aspect"] = round(safe_w / max(safe_h, 1), 3)

                    # Keep compact spacing to improve one-slide fit.
                    if rankdir == "TB":
                        config["nodesep"] = max(48, int(base_config.get("nodesep", 70) * 0.9))
                        config["ranksep"] = max(72, int(base_config.get("ranksep", 110) * 0.9))
                    else:
                        config["nodesep"] = max(48, int(base_config.get("nodesep", 70) * 0.85))
                        config["ranksep"] = max(72, int(base_config.get("ranksep", 110) * 0.85))

                    if engine == "elk":
                        config["wrap_strategy"] = "MULTI_EDGE"
                        config["wrap_edge_spacing"] = max(14, int(config["nodesep"] * 0.25))
                        config["thoroughness"] = 8

                    dag_nodes = []
                    for item in layered_nodes:
                        sized_w, sized_h = _node_size_for_label(
                            item.node.label,
                            item.node.type,
                            node_w,
                            node_h,
                            font_size,
                        )
                        dag_nodes.append({"id": item.node.id, "width": sized_w, "height": sized_h})

                    try:
                        layout_result = _run_layout(engine, dag_nodes, edges, config)
                    except Exception:
                        continue

                    min_x, min_y, max_x, max_y = _layout_bbox(layout_result)
                    layout_w_emu = int((max_x - min_x) * LAYOUT_UNIT_TO_EMU)
                    layout_h_emu = int((max_y - min_y) * LAYOUT_UNIT_TO_EMU)

                    if layout_w_emu <= 0 or layout_h_emu <= 0:
                        continue

                    fit_scale = min(
                        (safe_w * SAFE_FILL_RATIO) / layout_w_emu,
                        (safe_h * SAFE_FILL_RATIO) / layout_h_emu,
                    )
                    fit_scale = min(fit_scale, MAX_UPSCALE)
                    effective_font = font_size * fit_scale
                    if strict_readability and effective_font < MIN_EFFECTIVE_FONT_PT:
                        continue

                    score = _score_candidate(
                        layout_w_emu=layout_w_emu,
                        layout_h_emu=layout_h_emu,
                        safe_w=safe_w,
                        safe_h=safe_h,
                        scale=fit_scale,
                        font_size=font_size,
                        engine=engine,
                    )

                    cand = _Candidate(
                        engine=engine,
                        rankdir=rankdir,
                        font_size=font_size,
                        layout=layout_result,
                        min_x=min_x,
                        min_y=min_y,
                        layout_w_emu=layout_w_emu,
                        layout_h_emu=layout_h_emu,
                        scale=fit_scale,
                        score=score,
                        strict_readability=strict_readability,
                    )

                    if best is None or cand.score < best.score:
                        best = cand

        if best is not None:
            return best

    return None


def compute_layout(document: BusinessProcessDocument, page: PagePartition, content_area=None) -> LayoutResult:
    page_node_set = set(page.node_ids)
    layered_nodes = [item for item in assign_layers(document) if item.node.id in page_node_set]

    base_config = dict(OVERVIEW_LAYOUT if page.kind == "overview" else TOPIC_LAYOUT)
    safe_x, safe_y, safe_w, safe_h = _safe_area(content_area)

    edges = [
        {
            "id": edge.id,
            "source": edge.source,
            "target": edge.target,
            "type": edge.type,
        }
        for edge in document.edges
        if edge.source in page_node_set and edge.target in page_node_set
    ]

    best = _pick_best_candidate(base_config, layered_nodes, edges, safe_w, safe_h)
    if not best:
        return LayoutResult(page=page, nodes=[], edges=[], config={})

    scale = best.scale
    used_w = int(best.layout_w_emu * scale)
    used_h = int(best.layout_h_emu * scale)

    # Center inside safe area.
    offset_x = safe_x + max((safe_w - used_w) // 2, 0)
    offset_y = safe_y + max((safe_h - used_h) // 2, 0)

    nodes: list[PositionedNode] = []
    for n in best.layout.get("nodes", []):
        x_emu = int(offset_x + (float(n["x"]) - best.min_x) * LAYOUT_UNIT_TO_EMU * scale)
        y_emu = int(offset_y + (float(n["y"]) - best.min_y) * LAYOUT_UNIT_TO_EMU * scale)
        w_emu = max(1, int(float(n["width"]) * LAYOUT_UNIT_TO_EMU * scale))
        h_emu = max(1, int(float(n["height"]) * LAYOUT_UNIT_TO_EMU * scale))
        nodes.append(PositionedNode(id=n["id"], x=x_emu, y=y_emu, width=w_emu, height=h_emu))

    config_out = dict(base_config)
    config_out["font_size"] = max(6, int(round(best.font_size * scale)))
    config_out["fit_scale"] = scale
    config_out["rankdir"] = best.rankdir
    config_out["layout_engine"] = best.engine
    config_out["strict_readability"] = best.strict_readability
    if not best.strict_readability:
        config_out["layout_warning"] = "minimum readability not met; selected best fallback"

    return LayoutResult(
        page=page,
        nodes=nodes,
        edges=_build_edges(best.layout),
        config=config_out,
    )
