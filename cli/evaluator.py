"""Pure-Python deterministic evaluation and weighted scoring engine.

Completely decoupled from network I/O and the Gemini Decisions API client.
Supports:
  - Mode A (`mode: "audit"`): Per-criterion PASS / FAIL / NEEDS_REVIEW verdicts.
  - Mode B (`mode: "weighted_scoring"`): Knock-out gates, weighted points,
    penalty flags, cutoff score, and borderline/low-confidence review routing.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

VALID_MODES = {"audit", "weighted_scoring"}
VALID_QUESTION_TYPES = {"noul", "choice", "score"}


class ChecklistValidationError(ValueError):
    """Raised when a checklist JSON/YAML file fails schema validation."""


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def load_checklist(path: Union[str, Path]) -> Dict[str, Any]:
    """Loads and validates a checklist definition from JSON or YAML."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Checklist file not found: {file_path}")

    ext = file_path.suffix.lower()
    raw_text = file_path.read_text(encoding="utf-8")

    if ext == ".json":
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ChecklistValidationError(f"Invalid JSON in checklist '{file_path}': {exc}") from exc
    elif ext in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "PyYAML is required to load .yaml/.yml checklists. "
                "Install it with `pip install PyYAML` or use a .json checklist."
            ) from exc
        data = yaml.safe_load(raw_text)
    else:
        raise ChecklistValidationError(
            f"Unsupported checklist extension '{ext}'. Expected .json, .yaml, or .yml."
        )

    validate_checklist(data)
    return data


def validate_checklist(checklist: Any) -> None:
    """Validates checklist structure deterministically."""
    if not isinstance(checklist, dict):
        raise ChecklistValidationError("Checklist root must be a JSON/YAML object.")

    mode = checklist.get("mode")
    if mode not in VALID_MODES:
        raise ChecklistValidationError(
            f"Checklist 'mode' must be one of {sorted(VALID_MODES)}, got: {mode!r}"
        )

    if "version" in checklist and checklist["version"] is not None:
        ver = checklist["version"]
        if not isinstance(ver, str) or not ver.strip():
            raise ChecklistValidationError(
                'Checklist \'version\' must be a non-empty string (in YAML, quote e.g. version: "1.0.0").'
            )

    criteria = checklist.get("criteria")
    if not isinstance(criteria, list) or len(criteria) == 0:
        raise ChecklistValidationError("Checklist 'criteria' must be a non-empty list.")

    seen_ids = set()
    for idx, item in enumerate(criteria):
        if not isinstance(item, dict):
            raise ChecklistValidationError(f"Criterion at index {idx} must be an object.")
        cid = item.get("id")
        if not isinstance(cid, str) or not cid.strip():
            raise ChecklistValidationError(f"Criterion at index {idx} is missing a non-empty string 'id'.")
        if cid in seen_ids:
            raise ChecklistValidationError(f"Duplicate criterion id: '{cid}'.")
        seen_ids.add(cid)

        qtype = item.get("type")
        if qtype not in VALID_QUESTION_TYPES:
            raise ChecklistValidationError(
                f"Criterion '{cid}' has invalid type {qtype!r}. Expected one of {sorted(VALID_QUESTION_TYPES)}."
            )

        instr = item.get("instructions")
        if not isinstance(instr, str) or not instr.strip():
            raise ChecklistValidationError(f"Criterion '{cid}' is missing non-empty 'instructions'.")

        if qtype == "noul":
            if "expected" in item:
                exp = item["expected"]
                if not isinstance(exp, str) or exp.strip().lower() not in {"yes", "no"}:
                    raise ChecklistValidationError(
                        f"Criterion '{cid}' field 'expected' must be string 'yes' or 'no' "
                        f"(in YAML, quote 'yes'/'no' to prevent boolean coercion)."
                    )
        elif qtype == "choice":
            choices = item.get("criteria")
            if not isinstance(choices, dict) or len(choices) < 2:
                raise ChecklistValidationError(
                    f"Choice criterion '{cid}' must define a 'criteria' object with at least 2 options."
                )
            if not all(isinstance(k, str) for k in choices.keys()):
                raise ChecklistValidationError(
                    f"Choice criterion '{cid}' 'criteria' keys must all be strings "
                    f"(in YAML, quote keys such as 'yes', 'no', or numbers)."
                )
        elif qtype == "score":
            rubric = item.get("criteria")
            if not isinstance(rubric, list) or len(rubric) < 2:
                raise ChecklistValidationError(
                    f"Score criterion '{cid}' must define a 'criteria' list of rubric descriptions."
                )


def build_api_questions(checklist: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Converts a validated checklist into the `questions` map for POST /v1beta/decisions."""
    validate_checklist(checklist)
    questions: Dict[str, Dict[str, Any]] = {}
    for item in checklist["criteria"]:
        q_spec: Dict[str, Any] = {
            "type": item["type"],
            "instructions": item["instructions"],
        }
        if item["type"] in {"choice", "score"}:
            q_spec["criteria"] = item["criteria"]
        questions[item["id"]] = q_spec
    return questions


def _top2_adjacent_probability_mass(probabilities: Optional[Dict[str, float]]) -> Optional[float]:
    """Computes maximum probability mass across any 2 adjacent integer buckets for ordinal scores."""
    if not isinstance(probabilities, dict) or not probabilities:
        return None
    numeric_buckets: List[Tuple[int, float]] = []
    for k, v in probabilities.items():
        if not _is_finite_number(v):
            continue
        try:
            bucket = int(str(k).strip())
        except ValueError:
            continue
        numeric_buckets.append((bucket, float(v)))
    if not numeric_buckets:
        return None
    numeric_buckets.sort(key=lambda pair: pair[0])
    if len(numeric_buckets) == 1:
        return numeric_buckets[0][1]
    best = 0.0
    for i in range(len(numeric_buckets) - 1):
        b1, p1 = numeric_buckets[i]
        b2, p2 = numeric_buckets[i + 1]
        if b2 == b1 + 1:
            best = max(best, p1 + p2)
    return best if best > 0.0 else max(p for _, p in numeric_buckets)


def evaluate_audit_mode(
    checklist: Dict[str, Any],
    normalized_answers: Dict[str, Dict[str, Any]],
    confidence_threshold_override: Optional[float] = None,
) -> Dict[str, Any]:
    """Evaluates Mode A (`audit`) criteria deterministically into PASS / FAIL / NEEDS_REVIEW."""
    validate_checklist(checklist)
    threshold = (
        float(confidence_threshold_override)
        if confidence_threshold_override is not None
        else float(checklist.get("confidence_threshold", 0.85))
    )
    if not math.isfinite(threshold) or threshold < 0.5 or threshold > 1.0:
        raise ValueError(f"confidence_threshold must be finite and within [0.5, 1.0], got {threshold}")

    results: List[Dict[str, Any]] = []
    counts = {"PASS": 0, "FAIL": 0, "NEEDS_REVIEW": 0}

    for item in checklist["criteria"]:
        cid = item["id"]
        qtype = item["type"]
        ans = normalized_answers.get(cid) or {}
        noul = ans.get("noul") if _is_finite_number(ans.get("noul")) else None
        choice = ans.get("choice") if isinstance(ans.get("choice"), str) else None
        score = ans.get("score") if _is_finite_number(ans.get("score")) else None
        confidence = ans.get("confidence") if _is_finite_number(ans.get("confidence")) else None
        probabilities = ans.get("probabilities") if isinstance(ans.get("probabilities"), dict) else None

        verdict = "NEEDS_REVIEW"
        reason = ""
        signal_display = ""

        if qtype == "noul":
            expected = str(item.get("expected", "yes")).strip().lower()
            if noul is None or noul < 0.0 or noul > 1.0:
                verdict = "NEEDS_REVIEW"
                reason = "Missing or out-of-range noul probability."
                signal_display = "p=N/A"
            else:
                eff_conf = float(confidence) if confidence is not None else max(float(noul), 1.0 - float(noul))
                confidence = eff_conf
                signal_display = f"p={noul:.3f} (exp={expected})"
                if eff_conf < threshold:
                    verdict = "NEEDS_REVIEW"
                    reason = f"Confidence {eff_conf:.3f} < threshold {threshold:.2f}."
                elif expected == "yes":
                    if noul >= threshold:
                        verdict = "PASS"
                        reason = f"p(yes)={noul:.3f} >= {threshold:.2f}."
                    elif (1.0 - noul) >= threshold:
                        verdict = "FAIL"
                        reason = f"p(yes)={noul:.3f} <= {1.0 - threshold:.2f}."
                    else:
                        verdict = "NEEDS_REVIEW"
                        reason = f"p(yes)={noul:.3f} in ambiguous band."
                elif expected == "no":
                    if (1.0 - noul) >= threshold:
                        verdict = "PASS"
                        reason = f"Risk flag absent: p(yes)={noul:.3f} <= {1.0 - threshold:.2f}."
                    elif noul >= threshold:
                        verdict = "FAIL"
                        reason = f"Risk flag triggered: p(yes)={noul:.3f} >= {threshold:.2f}."
                    else:
                        verdict = "NEEDS_REVIEW"
                        reason = f"Risk flag ambiguous: p(yes)={noul:.3f}."
                else:
                    raise ChecklistValidationError(
                        f"Criterion '{cid}' has invalid expected={expected!r} (must be 'yes' or 'no')."
                    )

        elif qtype == "choice":
            fail_choices = set(item.get("fail_choices", []))
            review_choices = set(item.get("review_choices", []))
            if choice is None:
                verdict = "NEEDS_REVIEW"
                reason = "Missing choice answer."
                signal_display = "choice=N/A"
            else:
                signal_display = f"choice={choice}"
                if confidence is None or confidence < threshold:
                    verdict = "NEEDS_REVIEW"
                    conf_str = f"{confidence:.3f}" if confidence is not None else "N/A"
                    reason = f"Choice '{choice}' confidence {conf_str} < threshold {threshold:.2f}."
                elif choice in fail_choices:
                    verdict = "FAIL"
                    reason = f"Selected fail choice '{choice}' (conf={confidence:.3f})."
                elif choice in review_choices:
                    verdict = "NEEDS_REVIEW"
                    reason = f"Selected review-trigger choice '{choice}' (conf={confidence:.3f})."
                else:
                    verdict = "PASS"
                    reason = f"Selected acceptable choice '{choice}' (conf={confidence:.3f})."

        elif qtype == "score":
            pass_min = float(item.get("pass_min", 2.5))
            fail_max = float(item.get("fail_max", 1.5))
            max_scale = float(item.get("max_scale", 4.0))
            if score is None:
                verdict = "NEEDS_REVIEW"
                reason = "Missing score answer."
                signal_display = "score=N/A"
            else:
                signal_display = f"score={score:.2f}/{max_scale:.0f}"
                if score >= pass_min:
                    verdict = "PASS"
                    reason = f"Expected score {score:.2f} >= pass_min {pass_min:.2f}."
                elif score < fail_max:
                    verdict = "FAIL"
                    reason = f"Expected score {score:.2f} < fail_max {fail_max:.2f}."
                else:
                    verdict = "NEEDS_REVIEW"
                    reason = f"Expected score {score:.2f} in review band [{fail_max:.2f}, {pass_min:.2f})."

        counts[verdict] += 1
        results.append(
            {
                "id": cid,
                "category": item.get("category", "General"),
                "label": item.get("label", cid),
                "type": qtype,
                "noul": round(float(noul), 6) if noul is not None else None,
                "choice": choice,
                "score": round(float(score), 6) if score is not None else None,
                "confidence": round(float(confidence), 6) if confidence is not None else None,
                "probabilities": probabilities,
                "signal_display": signal_display,
                "verdict": verdict,
                "reason": reason,
            }
        )

    if counts["FAIL"] > 0:
        overall_verdict = "FAIL"
    elif counts["NEEDS_REVIEW"] > 0:
        overall_verdict = "NEEDS_REVIEW"
    else:
        overall_verdict = "PASS"

    return {
        "mode": "audit",
        "checklist_name": checklist.get("name", "Untitled Audit"),
        "checklist_version": checklist.get("version"),
        "confidence_threshold": threshold,
        "overall_verdict": overall_verdict,
        "summary": {
            "total": len(results),
            "pass": counts["PASS"],
            "fail": counts["FAIL"],
            "needs_review": counts["NEEDS_REVIEW"],
        },
        "items": results,
    }


def evaluate_weighted_scoring_mode(
    checklist: Dict[str, Any],
    normalized_answers: Dict[str, Dict[str, Any]],
    confidence_threshold_override: Optional[float] = None,
) -> Dict[str, Any]:
    """Evaluates Mode B (`weighted_scoring`) deterministically with knock-out gates."""
    validate_checklist(checklist)
    threshold = (
        float(confidence_threshold_override)
        if confidence_threshold_override is not None
        else float(checklist.get("confidence_threshold", 0.85))
    )
    if not math.isfinite(threshold) or threshold < 0.5 or threshold > 1.0:
        raise ValueError(f"confidence_threshold must be finite and within [0.5, 1.0], got {threshold}")

    cutoff_score = float(checklist.get("cutoff_score", 70.0))
    borderline_margin = float(checklist.get("borderline_margin", 3.0))
    max_low_conf_for_auto = int(checklist.get("max_low_conf_for_auto", 2))

    results: List[Dict[str, Any]] = []
    raw_score = 0.0
    max_possible_score = 0.0
    knockout_failures: List[str] = []
    knockout_needs_review: List[str] = []
    low_confidence_items: List[str] = []

    for item in checklist["criteria"]:
        cid = item["id"]
        qtype = item["type"]
        is_knockout = bool(item.get("knockout", False))
        weight = float(item.get("weight", 0.0))
        ans = normalized_answers.get(cid) or {}

        noul = ans.get("noul") if _is_finite_number(ans.get("noul")) else None
        choice = ans.get("choice") if isinstance(ans.get("choice"), str) else None
        score = ans.get("score") if _is_finite_number(ans.get("score")) else None
        confidence = ans.get("confidence") if _is_finite_number(ans.get("confidence")) else None
        probabilities = ans.get("probabilities") if isinstance(ans.get("probabilities"), dict) else None

        points_awarded = 0.0
        item_max_points = 0.0
        verdict = "PASS"
        reason = ""
        signal_display = ""
        is_low_conf = False

        if qtype == "noul":
            expected = str(item.get("expected", "yes")).strip().lower()
            if noul is None or noul < 0.0 or noul > 1.0:
                eff_conf = None
                is_low_conf = True
                signal_display = "p=N/A"
                if is_knockout:
                    knockout_needs_review.append(cid)
                    verdict = "NEEDS_REVIEW"
                    reason = "Knock-out gate missing valid noul probability."
                else:
                    if weight > 0:
                        item_max_points = weight
                        max_possible_score += weight
                    low_confidence_items.append(cid)
                    verdict = "NEEDS_REVIEW"
                    reason = "Missing valid noul probability; awarded 0 points."
            else:
                eff_conf = float(confidence) if confidence is not None else max(float(noul), 1.0 - float(noul))
                confidence = eff_conf
                signal_display = f"p={noul:.3f}"

                if is_knockout:
                    if eff_conf < threshold:
                        knockout_needs_review.append(cid)
                        verdict = "NEEDS_REVIEW"
                        is_low_conf = True
                        reason = f"Knock-out confidence {eff_conf:.3f} < {threshold:.2f}."
                    elif (expected == "yes" and noul < 0.5) or (expected == "no" and noul >= 0.5):
                        knockout_failures.append(cid)
                        verdict = "FAIL"
                        reason = f"Knock-out failed (expected={expected}, p={noul:.3f})."
                    else:
                        verdict = "PASS"
                        reason = f"Knock-out passed (expected={expected}, p={noul:.3f})."
                elif weight >= 0.0:
                    item_max_points = weight
                    max_possible_score += weight
                    passed_item = (noul >= 0.5) if expected == "yes" else (noul < 0.5)
                    points_awarded = weight if passed_item else 0.0
                    raw_score += points_awarded
                    if eff_conf < threshold:
                        is_low_conf = True
                        low_confidence_items.append(cid)
                        verdict = "NEEDS_REVIEW"
                        reason = f"Low confidence ({eff_conf:.3f} < {threshold:.2f}); provisional {points_awarded:+.1f} pts."
                    else:
                        verdict = "PASS" if passed_item else "FAIL"
                        reason = f"Awarded {points_awarded:.1f}/{weight:.1f} pts (p={noul:.3f})."
                else:
                    # Negative weight = penalty flag (triggered when p(yes) >= 0.5)
                    triggered = noul >= 0.5
                    points_awarded = weight if triggered else 0.0
                    raw_score += points_awarded
                    if eff_conf < threshold:
                        is_low_conf = True
                        low_confidence_items.append(cid)
                        verdict = "NEEDS_REVIEW"
                        reason = f"Penalty flag low confidence ({eff_conf:.3f}); provisional {points_awarded:+.1f} pts."
                    else:
                        verdict = "FAIL" if triggered else "PASS"
                        reason = (
                            f"Penalty triggered: {points_awarded:.1f} pts (p={noul:.3f})."
                            if triggered
                            else f"No penalty (p={noul:.3f})."
                        )

        elif qtype == "score":
            max_scale = float(item.get("max_scale", 4.0))
            if max_scale <= 0.0:
                raise ChecklistValidationError(f"Criterion '{cid}' max_scale must be > 0.")
            item_max_points = max(0.0, weight)
            max_possible_score += item_max_points
            if score is None:
                is_low_conf = True
                low_confidence_items.append(cid)
                verdict = "NEEDS_REVIEW"
                signal_display = "score=N/A"
                reason = "Missing score answer; awarded 0 points."
            else:
                clamped = min(max(float(score), 0.0), max_scale)
                points_awarded = (clamped / max_scale) * weight
                raw_score += points_awarded
                signal_display = f"score={clamped:.2f}/{max_scale:.0f}"
                adj_mass = _top2_adjacent_probability_mass(probabilities)
                if adj_mass is not None and adj_mass < threshold:
                    is_low_conf = True
                    low_confidence_items.append(cid)
                    verdict = "NEEDS_REVIEW"
                    reason = (
                        f"Awarded {points_awarded:.2f}/{weight:.1f} pts "
                        f"(top-2 adjacent prob {adj_mass:.3f} < {threshold:.2f})."
                    )
                else:
                    verdict = "PASS" if clamped >= (max_scale * 0.5) else "FAIL"
                    reason = f"Awarded {points_awarded:.2f}/{weight:.1f} pts (score={clamped:.2f}/{max_scale:.0f})."

        elif qtype == "choice":
            choice_weights = item.get("choice_weights") or {}
            if choice_weights:
                item_max_points = max(0.0, max(float(v) for v in choice_weights.values()))
                max_possible_score += item_max_points
            if choice is None:
                is_low_conf = True
                low_confidence_items.append(cid)
                verdict = "NEEDS_REVIEW"
                signal_display = "choice=N/A"
                reason = "Missing choice answer."
            else:
                signal_display = f"choice={choice}"
                points_awarded = float(choice_weights.get(choice, 0.0))
                raw_score += points_awarded
                if confidence is None or confidence < threshold:
                    is_low_conf = True
                    low_confidence_items.append(cid)
                    verdict = "NEEDS_REVIEW"
                    reason = f"Choice '{choice}' low confidence; provisional {points_awarded:+.1f} pts."
                else:
                    verdict = "PASS" if points_awarded >= 0.0 else "FAIL"
                    reason = f"Choice '{choice}' awarded {points_awarded:+.1f} pts."

        results.append(
            {
                "id": cid,
                "category": item.get("category", "General"),
                "label": item.get("label", cid),
                "type": qtype,
                "knockout": is_knockout,
                "weight": weight,
                "max_points": round(item_max_points, 4),
                "points_awarded": round(points_awarded, 4),
                "noul": round(float(noul), 6) if noul is not None else None,
                "choice": choice,
                "score": round(float(score), 6) if score is not None else None,
                "confidence": round(float(confidence), 6) if confidence is not None else None,
                "probabilities": probabilities,
                "low_confidence": is_low_conf,
                "signal_display": signal_display,
                "verdict": verdict,
                "reason": reason,
            }
        )

    total_score = max(0.0, raw_score)
    percentage = (total_score / max_possible_score * 100.0) if max_possible_score > 0.0 else 0.0
    is_borderline = abs(total_score - cutoff_score) <= borderline_margin

    if knockout_failures:
        overall_verdict = "FAIL"
        overall_reason = f"Knock-out gate(s) failed: {', '.join(knockout_failures)}."
    elif knockout_needs_review:
        overall_verdict = "NEEDS_REVIEW"
        overall_reason = f"Knock-out gate(s) require human review: {', '.join(knockout_needs_review)}."
    elif is_borderline:
        overall_verdict = "NEEDS_REVIEW"
        overall_reason = (
            f"Score {total_score:.2f} is within ±{borderline_margin:.1f} borderline margin "
            f"of cutoff {cutoff_score:.1f}."
        )
    elif len(low_confidence_items) > max_low_conf_for_auto:
        overall_verdict = "NEEDS_REVIEW"
        overall_reason = (
            f"{len(low_confidence_items)} low-confidence items exceed auto-decision cap "
            f"({max_low_conf_for_auto})."
        )
    elif total_score >= cutoff_score:
        overall_verdict = "PASS"
        overall_reason = (
            f"Score {total_score:.2f}/{max_possible_score:.1f} ({percentage:.1f}%) "
            f"meets cutoff {cutoff_score:.1f} with all knock-outs satisfied."
        )
    else:
        overall_verdict = "FAIL"
        overall_reason = (
            f"Score {total_score:.2f}/{max_possible_score:.1f} ({percentage:.1f}%) "
            f"is below cutoff {cutoff_score:.1f}."
        )

    return {
        "mode": "weighted_scoring",
        "checklist_name": checklist.get("name", "Untitled Weighted Rubric"),
        "checklist_version": checklist.get("version"),
        "confidence_threshold": threshold,
        "overall_verdict": overall_verdict,
        "overall_reason": overall_reason,
        "scoring": {
            "raw_score": round(raw_score, 4),
            "total_score": round(total_score, 4),
            "max_possible_score": round(max_possible_score, 4),
            "percentage": round(percentage, 2),
            "cutoff_score": cutoff_score,
            "borderline_margin": borderline_margin,
            "is_borderline": is_borderline,
            "knockout_failures": knockout_failures,
            "knockout_needs_review": knockout_needs_review,
            "low_confidence_items": low_confidence_items,
            "max_low_conf_for_auto": max_low_conf_for_auto,
        },
        "items": results,
    }


def evaluate_checklist(
    checklist: Dict[str, Any],
    normalized_answers: Dict[str, Dict[str, Any]],
    confidence_threshold_override: Optional[float] = None,
) -> Dict[str, Any]:
    """Dispatches deterministic evaluation according to `checklist['mode']`."""
    validate_checklist(checklist)
    mode = checklist["mode"]
    if mode == "audit":
        return evaluate_audit_mode(checklist, normalized_answers, confidence_threshold_override)
    if mode == "weighted_scoring":
        return evaluate_weighted_scoring_mode(checklist, normalized_answers, confidence_threshold_override)
    raise ChecklistValidationError(f"Unsupported mode: {mode!r}")
