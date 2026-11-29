#!/usr/bin/env python3
"""Dual-mode calibration and authentic-replay verification runner for ZOMA v1.1.0+.

Modes:
  - `--mode offline` (default, $0.00, zero network):
      1. Validates `calibration/manifest.json` schema and file presence.
      2. Recomputes and verifies pinned `input_sha256`, `checklist_sha256`,
         and `checklist_version` for every calibration case.
      3. Verifies JSON vs YAML 4-digest parity when PyYAML is installed
         (cleanly logs `SKIPPED (PyYAML not installed)` when absent).
      4. Verifies `prompt_contract`, `policy_contract`, and `provenance` assembly.
      5. Replays authentic live-recorded `results/uc1..uc5_result.json` read-only
         and asserts 100% bit-exact verdict and score reproduction.

  - `--mode live` (opt-in, requires `GEMINI_API_KEY`):
      1. Fails fast with exit code 2 if `GEMINI_API_KEY` is unset.
      2. Runs all offline integrity checks first.
      3. Calls `gemini-decision-1` on calibration fixtures under `--max-cost-usd`.
      4. Asserts expected overall verdicts, required item verdicts, score bounds,
         knock-out failures, and `output_tokens == 0`.
      5. Writes full v1.1.0 provenance-stamped reports to `--output-dir`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent

if __package__ in (None, ""):
    sys.path.insert(0, str(REPO_ROOT))
    from cli import __version__
    from cli.client import (
        DECISIONS_ENDPOINT,
        DEFAULT_MODEL,
        DecisionsClient,
        load_input_as_decisions_payload,
        normalize_decision_answer,
    )
    from cli.evaluator import build_api_questions, evaluate_checklist, load_checklist
    from cli.governance import (
        build_policy_contract,
        build_prompt_contract,
        build_provenance,
        canonical_json_sha256,
        compute_file_sha256,
    )
else:
    from . import __version__
    from .client import (
        DECISIONS_ENDPOINT,
        DEFAULT_MODEL,
        DecisionsClient,
        load_input_as_decisions_payload,
        normalize_decision_answer,
    )
    from .evaluator import build_api_questions, evaluate_checklist, load_checklist
    from .governance import (
        build_policy_contract,
        build_prompt_contract,
        build_provenance,
        canonical_json_sha256,
        compute_file_sha256,
    )


class CalibrationError(RuntimeError):
    """Raised when a calibration verification check fails."""


def _resolve_repo_path(rel_or_abs: str, base_dir: Path) -> Path:
    candidate = Path(rel_or_abs)
    if candidate.is_absolute():
        return candidate
    in_base = base_dir / candidate
    if in_base.exists():
        return in_base
    return REPO_ROOT / candidate


def _infer_base_dir(manifest_path: Path) -> Path:
    resolved = manifest_path.resolve()
    if resolved.parent.name == "calibration":
        return resolved.parent.parent
    return REPO_ROOT


def _load_manifest(manifest_path: Path) -> Dict[str, Any]:
    if not manifest_path.is_file():
        raise CalibrationError(f"Calibration manifest not found: {manifest_path}")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CalibrationError(f"Invalid JSON in manifest '{manifest_path}': {exc}") from exc

    if not isinstance(data, dict):
        raise CalibrationError("Manifest root must be a JSON object.")
    if not isinstance(data.get("manifest_version"), str) or not data["manifest_version"].strip():
        raise CalibrationError("Manifest missing non-empty string 'manifest_version'.")
    cases = data.get("cases")
    if not isinstance(cases, list) or len(cases) == 0:
        raise CalibrationError("Manifest 'cases' must be a non-empty list.")

    required_case_keys = (
        "id",
        "checklist_path",
        "checklist_version",
        "checklist_sha256",
        "input_path",
        "input_sha256",
        "expected_overall_verdict",
    )
    seen_ids = set()
    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            raise CalibrationError(f"Manifest case at index {idx} must be an object.")
        for key in required_case_keys:
            if not isinstance(case.get(key), str) or not case[key].strip():
                raise CalibrationError(
                    f"Manifest case at index {idx} missing non-empty string field '{key}'."
                )
        cid = case["id"]
        if cid in seen_ids:
            raise CalibrationError(f"Duplicate calibration case id: '{cid}'.")
        seen_ids.add(cid)

    return data


def _verify_yaml_parity(manifest: Dict[str, Any], base_dir: Path, model: str) -> str:
    pairs = manifest.get("yaml_parity_pairs") or []
    if not pairs:
        return "SKIPPED (no yaml_parity_pairs configured)"

    for pair in pairs:
        json_path = _resolve_repo_path(pair["json_checklist"], base_dir)
        yaml_path = _resolve_repo_path(pair["yaml_checklist"], base_dir)
        if not json_path.is_file():
            raise CalibrationError(f"JSON parity checklist not found: {json_path}")
        if not yaml_path.is_file():
            raise CalibrationError(f"YAML parity checklist not found: {yaml_path}")

    try:
        import yaml  # noqa: F401
    except ImportError:
        return "SKIPPED (PyYAML not installed)"

    for pair in pairs:
        json_path = _resolve_repo_path(pair["json_checklist"], base_dir)
        yaml_path = _resolve_repo_path(pair["yaml_checklist"], base_dir)
        cl_json = load_checklist(json_path)
        cl_yaml = load_checklist(yaml_path)

        q_json = build_api_questions(cl_json)
        q_yaml = build_api_questions(cl_yaml)
        thr_json = float(cl_json.get("confidence_threshold", 0.85))
        thr_yaml = float(cl_yaml.get("confidence_threshold", 0.85))

        pc_json = build_prompt_contract(cl_json, q_json, model=model, resolution=None)
        pc_yaml = build_prompt_contract(cl_yaml, q_yaml, model=model, resolution=None)
        pol_json = build_policy_contract(cl_json, thr_json)
        pol_yaml = build_policy_contract(cl_yaml, thr_yaml)

        dummy_meta = {"sha256": "0" * 64}
        prov_json = build_provenance(
            cli_version=__version__,
            model=model,
            endpoint=DECISIONS_ENDPOINT,
            checklist=cl_json,
            prompt_contract=pc_json,
            policy_contract=pol_json,
            input_meta=dummy_meta,
            confidence_threshold_effective=thr_json,
            evaluated_at_utc="2026-01-01T00:00:00Z",
        )
        prov_yaml = build_provenance(
            cli_version=__version__,
            model=model,
            endpoint=DECISIONS_ENDPOINT,
            checklist=cl_yaml,
            prompt_contract=pc_yaml,
            policy_contract=pol_yaml,
            input_meta=dummy_meta,
            confidence_threshold_effective=thr_yaml,
            evaluated_at_utc="2026-01-01T00:00:00Z",
        )

        for digest_key in (
            "checklist_sha256",
            "prompt_contract_sha256",
            "policy_contract_sha256",
            "combined_contract_sha256",
        ):
            if prov_json[digest_key] != prov_yaml[digest_key]:
                raise CalibrationError(
                    f"JSON/YAML parity mismatch on '{digest_key}' between "
                    f"{pair['json_checklist']} ({prov_json[digest_key]}) and "
                    f"{pair['yaml_checklist']} ({prov_yaml[digest_key]})."
                )

    return f"PASSED ({len(pairs)} pair(s), 4-digest parity verified)"


def _verify_authentic_replay(manifest: Dict[str, Any], base_dir: Path) -> int:
    benchmarks = manifest.get("authentic_replay_benchmarks") or []
    total_items_verified = 0

    for entry in benchmarks:
        cl_path = _resolve_repo_path(entry["checklist"], base_dir)
        res_path = _resolve_repo_path(entry["result"], base_dir)
        if not cl_path.is_file():
            raise CalibrationError(f"Authentic replay checklist not found: {cl_path}")
        if not res_path.is_file():
            raise CalibrationError(f"Authentic replay result not found: {res_path}")

        checklist = load_checklist(cl_path)
        questions = build_api_questions(checklist)
        recorded = json.loads(res_path.read_text(encoding="utf-8"))
        recorded_eval = recorded["evaluation"]
        raw_responses = recorded.get("raw_responses") or []
        if not raw_responses:
            raise CalibrationError(f"No raw_responses found in {res_path}")

        raw_answers: Dict[str, Any] = {}
        for batch in raw_responses:
            batch_ans = batch.get("answers") or batch.get("decisions") or {}
            raw_answers.update(batch_ans)

        normalized_answers = {
            q_id: normalize_decision_answer(raw_answers.get(q_id)) for q_id in questions
        }
        replayed = evaluate_checklist(
            checklist=checklist,
            normalized_answers=normalized_answers,
            confidence_threshold_override=recorded_eval.get("confidence_threshold"),
        )

        if replayed["overall_verdict"] != recorded_eval["overall_verdict"]:
            raise CalibrationError(
                f"Replay overall_verdict mismatch for {entry['result']}: "
                f"{replayed['overall_verdict']} != {recorded_eval['overall_verdict']}"
            )
        if replayed["mode"] == "audit":
            if replayed["summary"] != recorded_eval["summary"]:
                raise CalibrationError(
                    f"Replay summary mismatch for {entry['result']}: "
                    f"{replayed['summary']} != {recorded_eval['summary']}"
                )
        else:
            if replayed["scoring"] != recorded_eval["scoring"]:
                raise CalibrationError(
                    f"Replay scoring mismatch for {entry['result']}: "
                    f"{replayed['scoring']} != {recorded_eval['scoring']}"
                )

        if len(replayed["items"]) != len(recorded_eval["items"]):
            raise CalibrationError(
                f"Replay item count mismatch for {entry['result']}: "
                f"{len(replayed['items'])} != {len(recorded_eval['items'])}"
            )

        for new_it, old_it in zip(replayed["items"], recorded_eval["items"]):
            for key in ("id", "type", "noul", "choice", "score", "confidence", "verdict", "reason"):
                if new_it[key] != old_it[key]:
                    raise CalibrationError(
                        f"Replay item mismatch in {entry['result']} ({old_it['id']}.{key}): "
                        f"{new_it[key]!r} != {old_it[key]!r}"
                    )
            if replayed["mode"] == "weighted_scoring":
                for key in ("knockout", "weight", "max_points", "points_awarded", "low_confidence"):
                    if new_it[key] != old_it[key]:
                        raise CalibrationError(
                            f"Replay weighted item mismatch in {entry['result']} ({old_it['id']}.{key}): "
                            f"{new_it[key]!r} != {old_it[key]!r}"
                        )
            total_items_verified += 1

    return total_items_verified


def _run_offline_checks(
    manifest: Dict[str, Any],
    base_dir: Path,
    selected_cases: List[Dict[str, Any]],
    model_override: Optional[str],
) -> Dict[str, Any]:
    checked_cases: List[Dict[str, Any]] = []

    for case in selected_cases:
        cl_path = _resolve_repo_path(case["checklist_path"], base_dir)
        in_path = _resolve_repo_path(case["input_path"], base_dir)
        if not cl_path.is_file():
            raise CalibrationError(f"Case '{case['id']}' checklist not found: {cl_path}")
        if not in_path.is_file():
            raise CalibrationError(f"Case '{case['id']}' fixture not found: {in_path}")

        checklist = load_checklist(cl_path)
        actual_version = checklist.get("version")
        if actual_version != case["checklist_version"]:
            raise CalibrationError(
                f"Case '{case['id']}' checklist_version mismatch: "
                f"actual={actual_version!r} != pinned={case['checklist_version']!r}"
            )

        actual_cl_sha = canonical_json_sha256(checklist)
        if actual_cl_sha != case["checklist_sha256"]:
            raise CalibrationError(
                f"Case '{case['id']}' checklist_sha256 mismatch: "
                f"actual={actual_cl_sha} != pinned={case['checklist_sha256']}"
            )

        actual_in_sha = compute_file_sha256(in_path)
        if actual_in_sha != case["input_sha256"]:
            raise CalibrationError(
                f"Case '{case['id']}' input_sha256 mismatch: "
                f"actual={actual_in_sha} != pinned={case['input_sha256']}"
            )

        questions = build_api_questions(checklist)
        shared_input, input_meta = load_input_as_decisions_payload(
            in_path,
            preamble=checklist.get("input_preamble"),
        )
        if input_meta["sha256"] != actual_in_sha:
            raise CalibrationError(
                f"Case '{case['id']}' input_meta.sha256 mismatch against compute_file_sha256()."
            )

        target_model = model_override or case.get("model") or DEFAULT_MODEL
        thr_eff = float(checklist.get("confidence_threshold", 0.85))
        prompt_contract = build_prompt_contract(
            checklist=checklist,
            questions=questions,
            model=target_model,
            resolution=input_meta.get("resolution"),
        )
        policy_contract = build_policy_contract(
            checklist=checklist,
            confidence_threshold_effective=thr_eff,
        )
        provenance = build_provenance(
            cli_version=__version__,
            model=target_model,
            endpoint=DECISIONS_ENDPOINT,
            checklist=checklist,
            prompt_contract=prompt_contract,
            policy_contract=policy_contract,
            input_meta=input_meta,
            confidence_threshold_effective=thr_eff,
        )

        checked_cases.append(
            {
                "case": case,
                "checklist": checklist,
                "questions": questions,
                "shared_input": shared_input,
                "input_meta": input_meta,
                "model": target_model,
                "prompt_contract": prompt_contract,
                "policy_contract": policy_contract,
                "provenance": provenance,
            }
        )

    parity_model = model_override or DEFAULT_MODEL
    yaml_parity_status = _verify_yaml_parity(manifest, base_dir, model=parity_model)
    replayed_items = _verify_authentic_replay(manifest, base_dir)

    return {
        "checked_cases": checked_cases,
        "yaml_parity_status": yaml_parity_status,
        "replayed_benchmarks": len(manifest.get("authentic_replay_benchmarks") or []),
        "replayed_items": replayed_items,
    }


def _run_live_checks(
    checked_cases: List[Dict[str, Any]],
    output_dir: Path,
    max_cost_usd: float,
) -> Dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    cumulative_cost = 0.0
    live_summaries: List[Dict[str, Any]] = []

    for item in checked_cases:
        if cumulative_cost > max_cost_usd:
            raise CalibrationError(
                f"Cumulative cost ${cumulative_cost:.6f} exceeded --max-cost-usd ${max_cost_usd:.6f}."
            )

        case = item["case"]
        cid = case["id"]
        target_model = item["model"]
        client = DecisionsClient(model=target_model)
        api_result = client.evaluate(
            shared_input=item["shared_input"],
            questions=item["questions"],
            model=target_model,
        )
        metrics = api_result["metrics"]
        if metrics.get("output_tokens") != 0:
            raise CalibrationError(
                f"Case '{cid}' violated zero-output invariant: output_tokens={metrics.get('output_tokens')}"
            )

        call_cost = metrics.get("estimated_cost_usd") or 0.0
        cumulative_cost += float(call_cost)
        if cumulative_cost > max_cost_usd:
            raise CalibrationError(
                f"Cumulative cost ${cumulative_cost:.6f} exceeded --max-cost-usd ${max_cost_usd:.6f} "
                f"after case '{cid}'."
            )

        evaluation = evaluate_checklist(
            checklist=item["checklist"],
            normalized_answers=api_result["answers"],
        )

        # Build fresh timestamped provenance for the live report
        thr_eff = float(item["checklist"].get("confidence_threshold", 0.85))
        live_provenance = build_provenance(
            cli_version=__version__,
            model=target_model,
            endpoint=DECISIONS_ENDPOINT,
            checklist=item["checklist"],
            prompt_contract=item["prompt_contract"],
            policy_contract=item["policy_contract"],
            input_meta=item["input_meta"],
            confidence_threshold_effective=thr_eff,
        )

        report = {
            "input": item["input_meta"],
            "checklist_path": case["checklist_path"],
            "provenance": live_provenance,
            "prompt_contract": item["prompt_contract"],
            "policy_contract": item["policy_contract"],
            "metrics": metrics,
            "evaluation": evaluation,
            "raw_responses": api_result["raw_responses"],
        }
        report_path = output_dir / f"{cid}_report.json"
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

        # Assertions
        exp_overall = case["expected_overall_verdict"]
        if evaluation["overall_verdict"] != exp_overall:
            raise CalibrationError(
                f"Case '{cid}' overall_verdict={evaluation['overall_verdict']!r} != expected {exp_overall!r}"
            )

        verdict_by_id = {it["id"]: it["verdict"] for it in evaluation["items"]}
        for req_id, req_verdict in (case.get("required_item_verdicts") or {}).items():
            actual_v = verdict_by_id.get(req_id)
            if actual_v != req_verdict:
                raise CalibrationError(
                    f"Case '{cid}' item '{req_id}' verdict={actual_v!r} != expected {req_verdict!r}"
                )

        if "score_bounds" in case:
            bounds = case["score_bounds"]
            total_score = evaluation["scoring"]["total_score"]
            min_s = float(bounds["min_total_score"])
            max_s = float(bounds["max_total_score"])
            if not (min_s <= total_score <= max_s):
                raise CalibrationError(
                    f"Case '{cid}' total_score={total_score} outside [{min_s}, {max_s}]"
                )

        if "expected_knockout_failures" in case:
            actual_ko = evaluation["scoring"]["knockout_failures"]
            exp_ko = case["expected_knockout_failures"]
            if actual_ko != exp_ko:
                raise CalibrationError(
                    f"Case '{cid}' knockout_failures={actual_ko!r} != expected {exp_ko!r}"
                )

        live_summaries.append(
            {
                "id": cid,
                "mode": evaluation["mode"],
                "overall_verdict": evaluation["overall_verdict"],
                "total_score": (
                    evaluation["scoring"]["total_score"]
                    if evaluation["mode"] == "weighted_scoring"
                    else None
                ),
                "api_latency_ms": metrics["api_latency_ms"],
                "total_input_tokens": metrics["total_input_tokens"],
                "output_tokens": metrics["output_tokens"],
                "estimated_cost_usd": metrics["estimated_cost_usd"],
                "report_path": str(report_path),
            }
        )

    summary_payload = {
        "cli_version": __version__,
        "completed_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "cases_passed": len(live_summaries),
        "cumulative_cost_usd": round(cumulative_cost, 8),
        "max_cost_usd": max_cost_usd,
        "cases": live_summaries,
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary_payload


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify ZOMA calibration fixtures, contract digests, and authentic benchmark replay."
    )
    parser.add_argument(
        "--manifest",
        default="calibration/manifest.json",
        help="Path to calibration manifest JSON (default: calibration/manifest.json)",
    )
    parser.add_argument(
        "--mode",
        choices=("offline", "live"),
        default="offline",
        help="Verification mode: 'offline' ($0.00, default) or 'live' (calls Gemini Decisions API)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Optional model override (defaults to manifest case model or gemini-decision-1)",
    )
    parser.add_argument(
        "--case",
        default=None,
        help="Optional single calibration case ID to verify",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory for live calibration reports (default: temp/calibration_runs/<utc_timestamp>)",
    )
    parser.add_argument(
        "--max-cost-usd",
        type=float,
        default=0.05,
        help="Cumulative USD cost cap for --mode live (default: 0.05)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.mode == "live":
        if not os.environ.get("GEMINI_API_KEY", "").strip():
            print(
                "ERROR: GEMINI_API_KEY is not set. Set GEMINI_API_KEY before running --mode live.",
                file=sys.stderr,
            )
            return 2

    manifest_path = Path(args.manifest)
    if not manifest_path.is_file():
        fallback = REPO_ROOT / args.manifest
        if fallback.is_file():
            manifest_path = fallback

    base_dir = _infer_base_dir(manifest_path)

    try:
        manifest = _load_manifest(manifest_path)
        cases = manifest["cases"]
        if args.case:
            cases = [c for c in cases if c["id"] == args.case]
            if not cases:
                raise CalibrationError(f"Calibration case '{args.case}' not found in manifest.")

        offline_res = _run_offline_checks(
            manifest=manifest,
            base_dir=base_dir,
            selected_cases=cases,
            model_override=args.model,
        )

        print(f"[CALIBRATION] Manifest     : {manifest_path} (v{manifest['manifest_version']})")
        print(f"[CALIBRATION] Mode         : {args.mode}")
        print(f"[CALIBRATION] Cases        : {len(offline_res['checked_cases'])} pinned digests verified")
        print(f"[CALIBRATION] YAML Parity  : {offline_res['yaml_parity_status']}")
        print(
            f"[CALIBRATION] Replay Check : PASSED "
            f"({offline_res['replayed_benchmarks']} benchmarks, {offline_res['replayed_items']} items bit-exact)"
        )

        if args.mode == "live":
            ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            out_dir = (
                Path(args.output_dir)
                if args.output_dir
                else REPO_ROOT / "temp" / "calibration_runs" / ts
            )
            live_res = _run_live_checks(
                checked_cases=offline_res["checked_cases"],
                output_dir=out_dir,
                max_cost_usd=args.max_cost_usd,
            )
            print(
                f"[CALIBRATION] Live API     : PASSED "
                f"({live_res['cases_passed']} cases, total_cost=${live_res['cumulative_cost_usd']:.6f}, "
                f"reports={out_dir})"
            )

        print("CALIBRATION VERIFICATION PASSED.")
        return 0
    except CalibrationError as exc:
        print(f"CALIBRATION VERIFICATION FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
