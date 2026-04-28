"""Report aggregation — build the final verify() report dict."""

from __future__ import annotations


def build_report(
    expected_slides: int,
    actual_slides: int,
    slide_reports: list[dict],
    issues: list[str],
) -> dict:
    total_expected = sum(r["expected_shapes"] for r in slide_reports)
    total_actual = sum(r["actual_shapes"] for r in slide_reports)
    total_conn_exp = sum(r["expected_connectors"] for r in slide_reports)
    total_conn_act = sum(r["actual_connectors"] for r in slide_reports)
    total_texts_exp = sum(r["expected_texts"] for r in slide_reports)
    total_texts_found = sum(r["texts_found"] for r in slide_reports)

    return {
        "pass": len(issues) == 0,
        "summary": {
            "slides": {"expected": expected_slides, "actual": actual_slides},
            "shapes": {"expected": total_expected, "actual": total_actual},
            "connectors": {"expected": total_conn_exp, "actual": total_conn_act},
            "text_coverage": f"{total_texts_found}/{total_texts_exp}",
        },
        "slides": slide_reports,
        "issues": issues,
    }
