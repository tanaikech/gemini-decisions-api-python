#!/usr/bin/env python3
"""Deterministic Stage-3 zero-data stress test for client.py and evaluator.py.

Verifies boundary conditions (0, 1, NaN, +/-Inf, missing answers, knockout gates,
negative penalties, borderline cutoff margins) without any external network call.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cli.client import normalize_decision_answer
from cli.evaluator import (
    build_api_questions,
    evaluate_audit_mode,
    evaluate_weighted_scoring_mode,
    load_checklist,
)


def test_normalization_extremes() -> None:
    # NaN / Inf / missing
    a = normalize_decision_answer({"noul": float("nan"), "score": float("inf")})
    assert a["noul"] is None and a["score"] is None and a["confidence"] is None

    # noul fallback confidence
    b = normalize_decision_answer({"noul": 0.08})
    assert math.isclose(b["confidence"], 0.92, rel_tol=1e-9)

    # choice fallback confidence
    c = normalize_decision_answer({"selected": "high", "probabilities": {"high": 0.91, "low": 0.09}})
    assert c["choice"] == "high" and math.isclose(c["confidence"], 0.91, rel_tol=1e-9)

    # score fallback confidence
    d = normalize_decision_answer({"expectedScore": 3.4, "probabilities": {"3": 0.6, "4": 0.4}})
    assert math.isclose(d["score"], 3.4, rel_tol=1e-9) and math.isclose(d["confidence"], 0.6, rel_tol=1e-9)


def test_audit_mode_boundaries() -> None:
    checklist = {
        "name": "Stress Audit",
        "mode": "audit",
        "confidence_threshold": 0.85,
        "criteria": [
            {"id": "q_yes", "type": "noul", "expected": "yes", "instructions": "Yes item"},
            {"id": "q_risk", "type": "noul", "expected": "no", "instructions": "Risk flag"},
            {"id": "q_low", "type": "noul", "expected": "yes", "instructions": "Ambiguous"},
            {"id": "q_nan", "type": "noul", "expected": "yes", "instructions": "NaN input"},
            {
                "id": "q_choice",
                "type": "choice",
                "fail_choices": ["bad"],
                "instructions": "Pick",
                "criteria": {"good": "G", "bad": "B"},
            },
            {
                "id": "q_score",
                "type": "score",
                "pass_min": 2.5,
                "fail_max": 1.5,
                "instructions": "Rate",
                "criteria": ["0: bad", "4: great"],
            },
        ],
    }
    answers = {
        "q_yes": normalize_decision_answer({"noul": 0.95}),
        "q_risk": normalize_decision_answer({"noul": 0.92}),  # Risk triggered -> FAIL
        "q_low": normalize_decision_answer({"noul": 0.60}),   # Conf 0.60 < 0.85 -> NEEDS_REVIEW
        "q_nan": normalize_decision_answer({"noul": float("nan")}),  # NEEDS_REVIEW
        "q_choice": normalize_decision_answer({"choice": "bad", "confidence": 0.95}),  # FAIL
        "q_score": normalize_decision_answer({"score": 2.0}),  # In [1.5, 2.5) -> NEEDS_REVIEW
    }
    res = evaluate_audit_mode(checklist, answers)
    verdicts = {it["id"]: it["verdict"] for it in res["items"]}
    assert verdicts == {
        "q_yes": "PASS",
        "q_risk": "FAIL",
        "q_low": "NEEDS_REVIEW",
        "q_nan": "NEEDS_REVIEW",
        "q_choice": "FAIL",
        "q_score": "NEEDS_REVIEW",
    }, verdicts
    assert res["overall_verdict"] == "FAIL"


def test_weighted_scoring_knockout_and_borderline() -> None:
    checklist = {
        "name": "Stress Weighted",
        "mode": "weighted_scoring",
        "confidence_threshold": 0.85,
        "cutoff_score": 70.0,
        "borderline_margin": 3.0,
        "criteria": [
            {"id": "ko1", "type": "noul", "knockout": True, "expected": "yes", "instructions": "Eligible?"},
            {"id": "m1", "type": "noul", "weight": 20.0, "instructions": "Mandatory"},
            {"id": "s1", "type": "score", "weight": 80.0, "max_scale": 4, "instructions": "Merit", "criteria": ["0: no", "4: yes"]},
            {"id": "p1", "type": "noul", "weight": -15.0, "instructions": "Penalty?"},
        ],
    }
    # Case 1: High score (100/100) but knockout failed -> MUST be FAIL
    ans_ko_fail = {
        "ko1": normalize_decision_answer({"noul": 0.02}),
        "m1": normalize_decision_answer({"noul": 0.99}),
        "s1": normalize_decision_answer({"score": 4.0, "probabilities": {"4": 0.95, "3": 0.05}}),
        "p1": normalize_decision_answer({"noul": 0.01}),
    }
    r1 = evaluate_weighted_scoring_mode(checklist, ans_ko_fail)
    assert r1["scoring"]["total_score"] == 100.0
    assert r1["overall_verdict"] == "FAIL"
    assert r1["scoring"]["knockout_failures"] == ["ko1"]

    # Case 2: Knockout passes, score = 71.0 (within +/-3.0 of cutoff 70.0) -> NEEDS_REVIEW
    ans_borderline = {
        "ko1": normalize_decision_answer({"noul": 0.98}),
        "m1": normalize_decision_answer({"noul": 0.95}),  # +20
        "s1": normalize_decision_answer({"score": 3.3, "probabilities": {"3": 0.7, "4": 0.3}}),  # +66
        "p1": normalize_decision_answer({"noul": 0.95}),  # -15 => total 71.0
    }
    r2 = evaluate_weighted_scoring_mode(checklist, ans_borderline)
    assert math.isclose(r2["scoring"]["total_score"], 71.0, rel_tol=1e-6)
    assert r2["overall_verdict"] == "NEEDS_REVIEW"
    assert r2["scoring"]["is_borderline"] is True

    # Case 3: Clean PASS (score = 85.0)
    ans_pass = {
        "ko1": normalize_decision_answer({"noul": 0.99}),
        "m1": normalize_decision_answer({"noul": 0.98}),  # +20
        "s1": normalize_decision_answer({"score": 3.25, "probabilities": {"3": 0.75, "4": 0.25}}),  # +65
        "p1": normalize_decision_answer({"noul": 0.02}),  # 0
    }
    r3 = evaluate_weighted_scoring_mode(checklist, ans_pass)
    assert math.isclose(r3["scoring"]["total_score"], 85.0, rel_tol=1e-6)
    assert r3["overall_verdict"] == "PASS"


def test_all_five_sample_checklists_valid() -> None:
    samples_dir = Path(__file__).resolve().parent.parent / "samples"
    expected_counts = {
        "uc1_checklist.json": ("audit", 18),
        "uc2_checklist.json": ("audit", 20),
        "uc3_checklist.json": ("audit", 16),
        "uc4_checklist.json": ("weighted_scoring", 14),
        "uc5_checklist.json": ("weighted_scoring", 15),
    }
    for fname, (exp_mode, exp_n) in expected_counts.items():
        cl = load_checklist(samples_dir / fname)
        assert cl["mode"] == exp_mode
        qs = build_api_questions(cl)
        assert len(qs) == exp_n, (fname, len(qs), exp_n)
        if exp_mode == "weighted_scoring":
            pos_sum = sum(
                float(c.get("weight", 0.0))
                for c in cl["criteria"]
                if not c.get("knockout", False) and float(c.get("weight", 0.0)) > 0
            )
            assert math.isclose(pos_sum, 100.0, rel_tol=1e-6), (fname, pos_sum)


def main() -> int:
    test_normalization_extremes()
    test_audit_mode_boundaries()
    test_weighted_scoring_knockout_and_borderline()
    test_all_five_sample_checklists_valid()
    print("ALL ZERO-DATA STRESS TESTS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
