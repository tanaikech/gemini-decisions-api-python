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
    test_canonical_hashing_and_edge_cases()
    test_validation_hardening_yaml_coercion_and_version()
    test_contract_separation_and_preamble_normalization()
    test_wire_payload_invariance_mock()
    test_authentic_v1_0_0_benchmark_replay()
    test_cli_dry_run_privacy_flags_and_version()
    test_legacy_and_v1_1_0_report_rendering()
    print("ALL ZERO-DATA STRESS TESTS PASSED.")
    return 0


def test_canonical_hashing_and_edge_cases() -> None:
    from cli.governance import canonical_json_bytes, canonical_json_sha256

    # Key-order invariance & int/float equivalence (75 == 75.0, -0.0 == 0)
    a = {"b": 75, "a": 0, "c": True, "d": [1, 2.0, -0.0]}
    b = {"d": [1.0, 2, 0], "c": True, "a": -0.0, "b": 75.0}
    assert canonical_json_bytes(a) == canonical_json_bytes(b)
    assert canonical_json_sha256(a) == canonical_json_sha256(b)

    # bool != int
    assert canonical_json_sha256({"x": True}) != canonical_json_sha256({"x": 1})
    assert canonical_json_sha256({"x": False}) != canonical_json_sha256({"x": 0})

    # List order matters
    assert canonical_json_sha256({"arr": [1, 2]}) != canonical_json_sha256({"arr": [2, 1]})

    # Non-finite floats must raise ValueError
    for bad_float in (float("nan"), float("inf"), float("-inf")):
        raised = False
        try:
            canonical_json_bytes({"bad": bad_float})
        except ValueError:
            raised = True
        assert raised, f"Expected ValueError for {bad_float!r}"

    # Non-string dict keys must raise TypeError
    raised = False
    try:
        canonical_json_bytes({1: "one"})  # type: ignore[dict-item]
    except TypeError:
        raised = True
    assert raised, "Expected TypeError for non-str dict key"


def test_validation_hardening_yaml_coercion_and_version() -> None:
    from cli.evaluator import ChecklistValidationError, validate_checklist

    base_valid = {
        "name": "Legacy Checklist",
        "mode": "audit",
        "criteria": [
            {"id": "c1", "type": "noul", "expected": "yes", "instructions": "Check c1."}
        ],
    }
    # Legacy checklist omitting version is valid
    validate_checklist(base_valid)

    # Non-string or empty version must fail
    for bad_ver in (1.0, 1, "", "   ", True):
        cl = dict(base_valid, version=bad_ver)
        raised = False
        try:
            validate_checklist(cl)
        except ChecklistValidationError:
            raised = True
        assert raised, f"Expected ChecklistValidationError for version={bad_ver!r}"

    # PyYAML 1.1 unquoted yes/no -> bool True/False must fail
    for bad_exp in (True, False, None, 1, "maybe"):
        cl = {
            "name": "Bad Expected",
            "mode": "weighted_scoring",
            "criteria": [
                {"id": "c1", "type": "noul", "expected": bad_exp, "instructions": "Check c1."}
            ],
        }
        raised = False
        try:
            validate_checklist(cl)
        except ChecklistValidationError:
            raised = True
        assert raised, f"Expected ChecklistValidationError for expected={bad_exp!r}"

    # Non-string keys in choice criteria must fail
    cl_bad_choice = {
        "name": "Bad Choice Keys",
        "mode": "audit",
        "criteria": [
            {
                "id": "ch1",
                "type": "choice",
                "instructions": "Pick one",
                "criteria": {True: "Yes", "no": "No"},
            }
        ],
    }
    raised = False
    try:
        validate_checklist(cl_bad_choice)
    except ChecklistValidationError:
        raised = True
    assert raised, "Expected ChecklistValidationError for non-str choice criteria keys"


def test_contract_separation_and_preamble_normalization() -> None:
    from cli import __version__
    from cli.client import DECISIONS_ENDPOINT, DEFAULT_MODEL, load_input_as_decisions_payload
    from cli.governance import (
        build_policy_contract,
        build_prompt_contract,
        build_provenance,
        normalize_preamble,
    )

    repo_root = Path(__file__).resolve().parent.parent
    sample_md = repo_root / "samples" / "uc1_manuscript_draft.md"
    cl = load_checklist(repo_root / "samples" / "uc1_checklist.json")
    qs = build_api_questions(cl)

    # Whitespace-only preamble normalizes to None in both client and governance
    assert normalize_preamble("   \t\n  ") is None
    assert normalize_preamble("  hello  ") == "hello"
    inp_none, meta_none = load_input_as_decisions_payload(sample_md, preamble=None, resolution="low")
    inp_ws, meta_ws = load_input_as_decisions_payload(sample_md, preamble="   \n ", resolution="high")
    assert inp_none == inp_ws
    assert meta_none["sha256"] == meta_ws["sha256"]
    assert meta_none["resolution"] is None and meta_ws["resolution"] is None

    # Prompt contract excludes evaluator threshold; policy contract tracks it
    pc_a = build_prompt_contract(cl, qs, model=DEFAULT_MODEL, resolution=meta_none["resolution"])
    pc_b = build_prompt_contract(cl, qs, model=DEFAULT_MODEL, resolution=meta_ws["resolution"])
    pol_85 = build_policy_contract(cl, 0.85)
    pol_90 = build_policy_contract(cl, 0.90)

    prov_85 = build_provenance(
        cli_version=__version__,
        model=DEFAULT_MODEL,
        endpoint=DECISIONS_ENDPOINT,
        checklist=cl,
        prompt_contract=pc_a,
        policy_contract=pol_85,
        input_meta=meta_none,
        confidence_threshold_effective=0.85,
        confidence_threshold_override=None,
    )
    prov_90 = build_provenance(
        cli_version=__version__,
        model=DEFAULT_MODEL,
        endpoint=DECISIONS_ENDPOINT,
        checklist=cl,
        prompt_contract=pc_b,
        policy_contract=pol_90,
        input_meta=meta_ws,
        confidence_threshold_effective=0.90,
        confidence_threshold_override=0.90,
    )
    assert prov_85["prompt_contract_sha256"] == prov_90["prompt_contract_sha256"]
    assert prov_85["policy_contract_sha256"] != prov_90["policy_contract_sha256"]
    assert prov_85["combined_contract_sha256"] != prov_90["combined_contract_sha256"]


def test_wire_payload_invariance_mock() -> None:
    from cli.client import DEFAULT_MODEL, DecisionsClient, load_input_as_decisions_payload

    repo_root = Path(__file__).resolve().parent.parent
    cl = load_checklist(repo_root / "samples" / "uc1_checklist.json")
    qs = build_api_questions(cl)
    shared_input, input_meta = load_input_as_decisions_payload(
        repo_root / "samples" / "uc1_manuscript_draft.md",
        preamble=cl.get("input_preamble"),
    )
    assert len(input_meta["sha256"]) == 64

    captured_payloads = []
    client = DecisionsClient(api_key="test-placeholder-key", model=DEFAULT_MODEL)

    def _fake_post(payload):
        captured_payloads.append(payload)
        return (
            {
                "answers": {q_id: {"noul": 0.95} for q_id in payload["questions"]},
                "usage": {"totalInputTokens": 1234},
            },
            12.5,
            0,
        )

    client._post_with_retry = _fake_post  # type: ignore[method-assign]
    res = client.evaluate(shared_input=shared_input, questions=qs, model=DEFAULT_MODEL)

    assert len(captured_payloads) == 1
    wire = captured_payloads[0]
    assert set(wire.keys()) == {"model", "input", "questions"}
    assert wire["model"] == DEFAULT_MODEL
    assert wire["input"] == shared_input
    assert wire["questions"] == qs
    assert res["metrics"]["output_tokens"] == 0


def test_authentic_v1_0_0_benchmark_replay() -> None:
    import json
    from cli.evaluator import evaluate_checklist

    repo_root = Path(__file__).resolve().parent.parent
    total_items = 0
    for idx in range(1, 6):
        cl = load_checklist(repo_root / "samples" / f"uc{idx}_checklist.json")
        assert cl.get("version") == "1.0.0"
        qs = build_api_questions(cl)
        recorded = json.loads(
            (repo_root / "results" / f"uc{idx}_result.json").read_text(encoding="utf-8")
        )
        rec_eval = recorded["evaluation"]
        raw_ans = {}
        for batch in recorded["raw_responses"]:
            raw_ans.update(batch.get("answers") or batch.get("decisions") or {})
        norm = {q_id: normalize_decision_answer(raw_ans.get(q_id)) for q_id in qs}
        replayed = evaluate_checklist(
            cl, norm, confidence_threshold_override=rec_eval.get("confidence_threshold")
        )

        assert replayed["checklist_version"] == "1.0.0"
        assert replayed["overall_verdict"] == rec_eval["overall_verdict"]
        if replayed["mode"] == "audit":
            assert replayed["summary"] == rec_eval["summary"]
        else:
            assert replayed["scoring"] == rec_eval["scoring"]

        assert len(replayed["items"]) == len(rec_eval["items"])
        for new_it, old_it in zip(replayed["items"], rec_eval["items"]):
            for key in ("id", "type", "noul", "choice", "score", "confidence", "verdict", "reason"):
                assert new_it[key] == old_it[key], (idx, old_it["id"], key)
            total_items += 1
    assert total_items == 83, total_items


def test_cli_dry_run_privacy_flags_and_version() -> None:
    import contextlib
    import io
    import json
    from cli import __version__
    from cli.decisions_audit import main as audit_main

    repo_root = Path(__file__).resolve().parent.parent
    in_path = str(repo_root / "samples" / "uc1_manuscript_draft.md")
    cl_path = str(repo_root / "samples" / "uc1_checklist.json")

    # --dry-run default
    buf_default = io.StringIO()
    with contextlib.redirect_stdout(buf_default):
        rc = audit_main(["--input", in_path, "--checklist", cl_path, "--dry-run"])
    assert rc == 0
    d_default = json.loads(buf_default.getvalue())
    assert d_default["dry_run"] is True
    assert d_default["checklist_version"] == "1.0.0"
    assert d_default["prompt_contract"] is not None
    assert d_default["policy_contract"] is not None
    assert d_default["provenance"]["prompt_contract_embedded"] is True
    assert d_default["provenance"]["paths_redacted"] is False

    # --dry-run with --omit-prompt-contract and --redact-paths
    buf_priv = io.StringIO()
    with contextlib.redirect_stdout(buf_priv):
        rc = audit_main(
            [
                "--input",
                in_path,
                "--checklist",
                cl_path,
                "--dry-run",
                "--omit-prompt-contract",
                "--redact-paths",
            ]
        )
    assert rc == 0
    d_priv = json.loads(buf_priv.getvalue())
    assert d_priv["prompt_contract"] is None
    assert d_priv["provenance"]["prompt_contract_embedded"] is False
    assert d_priv["provenance"]["paths_redacted"] is True
    assert d_priv["input"]["file_path"] == "uc1_manuscript_draft.md"
    assert (
        d_priv["provenance"]["prompt_contract_sha256"]
        == d_default["provenance"]["prompt_contract_sha256"]
    )
    assert (
        d_priv["provenance"]["policy_contract_sha256"]
        == d_default["provenance"]["policy_contract_sha256"]
    )

    # --version
    buf_ver = io.StringIO()
    exited = False
    try:
        with contextlib.redirect_stdout(buf_ver):
            audit_main(["--version"])
    except SystemExit as exc:
        exited = exc.code == 0
    assert exited and __version__ in buf_ver.getvalue()


def test_legacy_and_v1_1_0_report_rendering() -> None:
    import json
    from cli.decisions_audit import format_markdown, format_table

    repo_root = Path(__file__).resolve().parent.parent
    # Legacy v1.0.0 reports (no provenance key) must render cleanly
    for fname in ("uc1_result.json", "uc5_result.json"):
        legacy = json.loads((repo_root / "results" / fname).read_text(encoding="utf-8"))
        assert "provenance" not in legacy
        tbl = format_table(legacy)
        md = format_markdown(legacy)
        assert legacy["evaluation"]["checklist_name"] in tbl
        assert legacy["evaluation"]["checklist_name"] in md

    # v1.1.0 report with provenance renders version and short fingerprints
    enriched = json.loads((repo_root / "results" / "uc1_result.json").read_text(encoding="utf-8"))
    enriched["provenance"] = {
        "checklist_version": "1.0.0",
        "input_sha256": "a" * 64,
        "checklist_sha256": "b" * 64,
        "prompt_contract_sha256": "c" * 64,
        "policy_contract_sha256": "d" * 64,
    }
    tbl_v11 = format_table(enriched)
    md_v11 = format_markdown(enriched)
    assert "(v1.0.0)" in tbl_v11 and "in=aaaaaaaaaaaa" in tbl_v11
    assert "(`v1.0.0`)" in md_v11 and "`in=aaaaaaaaaaaa`" in md_v11


if __name__ == "__main__":
    raise SystemExit(main())
