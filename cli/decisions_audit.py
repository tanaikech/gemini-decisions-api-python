#!/usr/bin/env python3
"""CLI entrypoint for multimodal checklist auditing & weighted rubric scoring
using the Gemini Decisions API (gemini-decision-1).

Example:
    python3 temp/article2/cli/decisions_audit.py \
        --input temp/article2/samples/uc1_manuscript_draft.md \
        --checklist temp/article2/samples/uc1_checklist.json \
        --output temp/article2/results/uc1_result.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Support both direct script invocation and `python -m cli.decisions_audit`
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from cli.client import DEFAULT_MODEL, DecisionsClient, load_input_as_decisions_payload
    from cli.evaluator import build_api_questions, evaluate_checklist, load_checklist
else:
    from .client import DEFAULT_MODEL, DecisionsClient, load_input_as_decisions_payload
    from .evaluator import build_api_questions, evaluate_checklist, load_checklist


def _truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return text[: max(1, width - 3)] + "..."


def format_table(report: Dict[str, Any]) -> str:
    """Formats an evaluation report as a crisp terminal table."""
    ev = report["evaluation"]
    metrics = report["metrics"]
    inp = report["input"]
    mode = ev["mode"]

    lines: List[str] = []
    sep = "=" * 96
    lines.append(sep)
    lines.append(f"Checklist : {ev['checklist_name']}  [mode={mode}]")
    lines.append(
        f"Input     : {inp['file_name']} ({inp['mime_type']}, {inp['file_size_bytes']:,} bytes)"
    )
    cost_str = (
        f"${metrics['estimated_cost_usd']:.6f}"
        if metrics.get("estimated_cost_usd") is not None
        else "N/A"
    )
    tok_str = (
        f"{metrics['total_input_tokens']:,}"
        if metrics.get("total_input_tokens") is not None
        else "N/A"
    )
    lines.append(
        f"API Stats : model={metrics['model']} | criteria={metrics['num_criteria']} | "
        f"batches={metrics['batches']} | latency={metrics['api_latency_ms']:.1f} ms | "
        f"in_tokens={tok_str} | out_tokens=0 | est_cost={cost_str}"
    )
    lines.append(sep)

    if mode == "audit":
        header = f"{'ID':<22} {'Type':<6} {'Signal':<24} {'Conf':<7} {'Verdict':<13} {'Label'}"
        lines.append(header)
        lines.append("-" * 96)
        for item in ev["items"]:
            conf_s = f"{item['confidence']:.3f}" if item["confidence"] is not None else "  -  "
            lines.append(
                f"{_truncate(item['id'], 22):<22} "
                f"{item['type']:<6} "
                f"{_truncate(item['signal_display'], 24):<24} "
                f"{conf_s:<7} "
                f"{item['verdict']:<13} "
                f"{_truncate(item['label'], 30)}"
            )
        s = ev["summary"]
        lines.append("-" * 96)
        lines.append(
            f"OVERALL VERDICT: {ev['overall_verdict']}  "
            f"(PASS={s['pass']}, FAIL={s['fail']}, NEEDS_REVIEW={s['needs_review']}, TOTAL={s['total']})"
        )
    else:
        header = f"{'ID':<22} {'Type':<6} {'KO':<3} {'Signal':<18} {'Points':<12} {'Verdict':<13} {'Label'}"
        lines.append(header)
        lines.append("-" * 96)
        for item in ev["items"]:
            ko_s = "YES" if item["knockout"] else "-"
            if item["knockout"]:
                pts_s = "GATE"
            elif item["weight"] < 0:
                pts_s = f"{item['points_awarded']:+.1f} (pen)"
            else:
                pts_s = f"{item['points_awarded']:.1f}/{item['max_points']:.1f}"
            lines.append(
                f"{_truncate(item['id'], 22):<22} "
                f"{item['type']:<6} "
                f"{ko_s:<3} "
                f"{_truncate(item['signal_display'], 18):<18} "
                f"{pts_s:<12} "
                f"{item['verdict']:<13} "
                f"{_truncate(item['label'], 26)}"
            )
        sc = ev["scoring"]
        lines.append("-" * 96)
        lines.append(
            f"SCORE: {sc['total_score']:.2f} / {sc['max_possible_score']:.1f} ({sc['percentage']:.1f}%) "
            f"| Cutoff: {sc['cutoff_score']:.1f} (±{sc['borderline_margin']:.1f})"
        )
        lines.append(f"OVERALL VERDICT: {ev['overall_verdict']} — {ev['overall_reason']}")

    lines.append(sep)
    return "\n".join(lines)


def format_markdown(report: Dict[str, Any]) -> str:
    """Formats an evaluation report as GitHub-Flavored Markdown."""
    ev = report["evaluation"]
    metrics = report["metrics"]
    inp = report["input"]
    mode = ev["mode"]

    lines: List[str] = [
        f"## {ev['checklist_name']}",
        "",
        f"- **Input**: `{inp['file_name']}` (`{inp['mime_type']}`, {inp['file_size_bytes']:,} bytes)",
        f"- **Mode**: `{mode}` | **Overall Verdict**: **{ev['overall_verdict']}**",
        (
            f"- **API**: `{metrics['model']}` | Criteria: `{metrics['num_criteria']}` | "
            f"Latency: `{metrics['api_latency_ms']:.1f} ms` | "
            f"Input Tokens: `{metrics['total_input_tokens']}` | Output Tokens: `0` | "
            f"Est. Cost: `${metrics['estimated_cost_usd']:.6f}`"
            if metrics.get("estimated_cost_usd") is not None
            else f"- **API**: `{metrics['model']}` | Criteria: `{metrics['num_criteria']}`"
        ),
        "",
    ]

    if mode == "audit":
        lines.append("| ID | Category | Type | Signal | Confidence | Verdict |")
        lines.append("| --- | --- | --- | --- | ---: | --- |")
        for item in ev["items"]:
            conf_s = f"{item['confidence']:.3f}" if item["confidence"] is not None else "-"
            lines.append(
                f"| `{item['id']}` | {item['category']} | `{item['type']}` | "
                f"`{item['signal_display']}` | {conf_s} | **{item['verdict']}** |"
            )
    else:
        lines.append("| ID | Category | Type | KO | Signal | Points | Verdict |")
        lines.append("| --- | --- | --- | --- | --- | ---: | --- |")
        for item in ev["items"]:
            ko_s = "YES" if item["knockout"] else "-"
            if item["knockout"]:
                pts_s = "GATE"
            elif item["weight"] < 0:
                pts_s = f"{item['points_awarded']:+.2f} (pen)"
            else:
                pts_s = f"{item['points_awarded']:.2f}/{item['max_points']:.1f}"
            lines.append(
                f"| `{item['id']}` | {item['category']} | `{item['type']}` | {ko_s} | "
                f"`{item['signal_display']}` | {pts_s} | **{item['verdict']}** |"
            )
        sc = ev["scoring"]
        lines.append("")
        lines.append(
            f"**Total Score**: {sc['total_score']:.2f} / {sc['max_possible_score']:.1f} "
            f"({sc['percentage']:.1f}%) — Cutoff: {sc['cutoff_score']:.1f}. {ev['overall_reason']}"
        )

    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Evaluate any text, PDF, or image against a structured checklist via Gemini Decisions API."
    )
    parser.add_argument("--input", required=True, help="Path to input file (.md, .txt, .pdf, .png, .jpg, .webp)")
    parser.add_argument("--checklist", required=True, help="Path to checklist file (.json, .yaml, .yml)")
    parser.add_argument("--output", default=None, help="Optional path to save full JSON report")
    parser.add_argument(
        "--format",
        choices=("table", "json", "markdown"),
        default="table",
        help="Terminal output format (default: table)",
    )
    parser.add_argument(
        "--confidence-threshold",
        type=float,
        default=None,
        help="Override checklist confidence threshold (default: checklist value or 0.85)",
    )
    parser.add_argument(
        "--resolution",
        choices=("low", "medium", "high"),
        default="high",
        help="Image resolution hint for multimodal image inputs (default: high)",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Gemini Decisions model ID (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate input and checklist and print payload summary without calling the API.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    checklist = load_checklist(args.checklist)
    questions = build_api_questions(checklist)
    preamble = checklist.get("input_preamble")
    shared_input, input_meta = load_input_as_decisions_payload(
        args.input,
        preamble=preamble,
        resolution=args.resolution,
    )

    if args.dry_run:
        summary = {
            "dry_run": True,
            "checklist_name": checklist.get("name"),
            "mode": checklist.get("mode"),
            "num_criteria": len(questions),
            "question_types": {
                t: sum(1 for q in questions.values() if q["type"] == t)
                for t in ("noul", "choice", "score")
            },
            "input": input_meta,
            "model": args.model,
        }
        print(json.dumps(summary, indent=2))
        return 0

    client = DecisionsClient(model=args.model)
    api_result = client.evaluate(shared_input=shared_input, questions=questions, model=args.model)
    evaluation = evaluate_checklist(
        checklist=checklist,
        normalized_answers=api_result["answers"],
        confidence_threshold_override=args.confidence_threshold,
    )

    report = {
        "input": input_meta,
        "checklist_path": str(args.checklist),
        "metrics": api_result["metrics"],
        "evaluation": evaluation,
        "raw_responses": api_result["raw_responses"],
    }

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif args.format == "markdown":
        print(format_markdown(report))
    else:
        print(format_table(report))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
