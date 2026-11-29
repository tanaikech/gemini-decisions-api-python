"""Pure-stdlib cryptographic provenance, canonicalization, and contract builders.

Provides zero-network, deterministic helpers for:
  - RFC 8785-inspired canonical JSON serialization and SHA-256 fingerprinting
  - Raw byte / file SHA-256 digest calculation
  - Preamble normalization shared across API transport and prompt contracts
  - Separation of `prompt_contract` (LLM input surface) and `policy_contract`
    (deterministic evaluator configuration)
  - Standardized `provenance` envelope assembly for reproducible audit trails
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, Optional, Union

PROMPT_CONTRACT_SCHEMA_VERSION = "1.0.0"
POLICY_CONTRACT_SCHEMA_VERSION = "1.0.0"
PROVENANCE_SCHEMA_VERSION = "1.0.0"


def normalize_preamble(preamble: Optional[str]) -> Optional[str]:
    """Normalizes an optional input preamble string.

    Returns the stripped string when non-empty, or ``None`` for ``None``,
    non-string values, or whitespace-only strings.
    """
    if isinstance(preamble, str):
        stripped = preamble.strip()
        if stripped:
            return stripped
    return None


def compute_bytes_sha256(raw_bytes: bytes) -> str:
    """Computes the lowercase 64-character hex SHA-256 digest of raw bytes."""
    return hashlib.sha256(raw_bytes).hexdigest()


def compute_file_sha256(path: Union[str, Path]) -> str:
    """Reads a file's raw bytes once and returns its lowercase hex SHA-256 digest."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"File not found for SHA-256 hashing: {file_path}")
    return compute_bytes_sha256(file_path.read_bytes())


def _canonicalize_for_hash(obj: Any) -> Any:
    """Recursively normalizes JSON-compatible structures for deterministic hashing.

    Implements RFC 8785-inspired numeric and key normalization so semantically
    identical JSON and YAML documents yield identical canonical JSON bytes:
      - ``bool`` is preserved distinctly from ``int``
      - Non-finite floats (``NaN``, ``+Inf``, ``-Inf``) raise ``ValueError``
      - ``-0.0`` and ``+0.0`` normalize to integer ``0``
      - Exact integer-valued floats within IEEE-754 safe range normalize to ``int``
      - Dict keys must strictly be ``str``
    """
    if obj is None or isinstance(obj, bool):
        return obj
    if isinstance(obj, int):
        return obj
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"Non-finite float not allowed in canonical JSON: {obj!r}")
        if obj == 0.0:
            return 0
        if obj.is_integer() and abs(obj) < (1 << 53):
            return int(obj)
        return obj
    if isinstance(obj, str):
        return obj
    if isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    if isinstance(obj, (list, tuple)):
        return [_canonicalize_for_hash(item) for item in obj]
    if isinstance(obj, dict):
        result: Dict[str, Any] = {}
        for k, v in obj.items():
            if not isinstance(k, str):
                raise TypeError(
                    f"Canonical JSON requires str dict keys, got {type(k).__name__}: {k!r}"
                )
            result[k] = _canonicalize_for_hash(v)
        return result
    raise TypeError(f"Unsupported type for canonical JSON hashing: {type(obj).__name__}")


def canonical_json_bytes(obj: Any) -> bytes:
    """Serializes a Python object to deterministic UTF-8 canonical JSON bytes."""
    canonical = _canonicalize_for_hash(obj)
    return json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_json_sha256(obj: Any) -> str:
    """Returns the lowercase 64-character hex SHA-256 digest of canonical JSON bytes."""
    return compute_bytes_sha256(canonical_json_bytes(obj))


def build_prompt_contract(
    checklist: Dict[str, Any],
    questions: Dict[str, Any],
    model: str,
    resolution: Optional[str] = None,
) -> Dict[str, Any]:
    """Builds the deterministic `prompt_contract` capturing strictly what the LLM sees.

    Excludes evaluator-only thresholds, weights, cutoffs, and volatile run metadata.
    """
    return {
        "schema_version": PROMPT_CONTRACT_SCHEMA_VERSION,
        "model": model,
        "input_preamble": normalize_preamble(checklist.get("input_preamble")),
        "resolution": resolution,
        "questions": copy.deepcopy(questions),
    }


def build_policy_contract(
    checklist: Dict[str, Any],
    confidence_threshold_effective: float,
) -> Dict[str, Any]:
    """Builds the deterministic `policy_contract` capturing what the evaluator executes.

    Resolves all effective defaults and CLI overrides, deduplicating and sorting
    `fail_choices` / `review_choices` lexicographically.
    """
    mode = checklist["mode"]
    criteria_policy: Dict[str, Any] = {}

    if mode == "audit":
        for item in checklist["criteria"]:
            cid = item["id"]
            qtype = item["type"]
            if qtype == "noul":
                criteria_policy[cid] = {
                    "type": "noul",
                    "expected": str(item.get("expected", "yes")).strip().lower(),
                }
            elif qtype == "choice":
                criteria_policy[cid] = {
                    "type": "choice",
                    "fail_choices": sorted(set(item.get("fail_choices", []))),
                    "review_choices": sorted(set(item.get("review_choices", []))),
                }
            elif qtype == "score":
                criteria_policy[cid] = {
                    "type": "score",
                    "pass_min": float(item.get("pass_min", 2.5)),
                    "fail_max": float(item.get("fail_max", 1.5)),
                    "max_scale": float(item.get("max_scale", 4.0)),
                }
        return {
            "schema_version": POLICY_CONTRACT_SCHEMA_VERSION,
            "mode": "audit",
            "confidence_threshold": float(confidence_threshold_effective),
            "criteria_policy": criteria_policy,
        }

    if mode == "weighted_scoring":
        for item in checklist["criteria"]:
            cid = item["id"]
            qtype = item["type"]
            is_knockout = bool(item.get("knockout", False))
            weight = float(item.get("weight", 0.0))
            if qtype == "noul":
                criteria_policy[cid] = {
                    "type": "noul",
                    "knockout": is_knockout,
                    "weight": weight,
                    "expected": str(item.get("expected", "yes")).strip().lower(),
                }
            elif qtype == "score":
                criteria_policy[cid] = {
                    "type": "score",
                    "knockout": is_knockout,
                    "weight": weight,
                    "max_scale": float(item.get("max_scale", 4.0)),
                }
            elif qtype == "choice":
                raw_cw = item.get("choice_weights") or {}
                choice_weights = {str(k): float(v) for k, v in raw_cw.items()}
                criteria_policy[cid] = {
                    "type": "choice",
                    "knockout": is_knockout,
                    "weight": weight,
                    "choice_weights": choice_weights,
                }
        return {
            "schema_version": POLICY_CONTRACT_SCHEMA_VERSION,
            "mode": "weighted_scoring",
            "confidence_threshold": float(confidence_threshold_effective),
            "cutoff_score": float(checklist.get("cutoff_score", 70.0)),
            "borderline_margin": float(checklist.get("borderline_margin", 3.0)),
            "max_low_conf_for_auto": int(checklist.get("max_low_conf_for_auto", 2)),
            "criteria_policy": criteria_policy,
        }

    raise ValueError(f"Unsupported checklist mode for policy contract: {mode!r}")


def build_provenance(
    cli_version: str,
    model: str,
    endpoint: str,
    checklist: Dict[str, Any],
    prompt_contract: Dict[str, Any],
    policy_contract: Dict[str, Any],
    input_meta: Dict[str, Any],
    confidence_threshold_effective: float,
    confidence_threshold_override: Optional[float] = None,
    prompt_contract_embedded: bool = True,
    raw_responses_omitted: bool = False,
    paths_redacted: bool = False,
    evaluated_at_utc: Optional[str] = None,
) -> Dict[str, Any]:
    """Assembles the standardized `provenance` envelope with 5 SHA-256 digests."""
    timestamp = (
        evaluated_at_utc
        if evaluated_at_utc is not None
        else datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    input_sha256 = input_meta.get("sha256")
    checklist_sha256 = canonical_json_sha256(checklist)
    prompt_contract_sha256 = canonical_json_sha256(prompt_contract)
    policy_contract_sha256 = canonical_json_sha256(policy_contract)
    combined_contract_sha256 = canonical_json_sha256(
        {
            "policy_contract_sha256": policy_contract_sha256,
            "prompt_contract_sha256": prompt_contract_sha256,
        }
    )

    return {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "cli_version": cli_version,
        "evaluated_at_utc": timestamp,
        "model": model,
        "endpoint": endpoint,
        "checklist_name": checklist.get("name"),
        "checklist_version": checklist.get("version"),
        "confidence_threshold_effective": float(confidence_threshold_effective),
        "confidence_threshold_override": (
            float(confidence_threshold_override)
            if confidence_threshold_override is not None
            else None
        ),
        "input_sha256": input_sha256,
        "checklist_sha256": checklist_sha256,
        "prompt_contract_sha256": prompt_contract_sha256,
        "policy_contract_sha256": policy_contract_sha256,
        "combined_contract_sha256": combined_contract_sha256,
        "prompt_contract_embedded": bool(prompt_contract_embedded),
        "raw_responses_omitted": bool(raw_responses_omitted),
        "paths_redacted": bool(paths_redacted),
    }
