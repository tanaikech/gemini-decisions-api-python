"""Reusable Python CLI package for the Gemini Decisions API (gemini-decision-1).

Separates API transport (client.py), deterministic evaluation and weighted
aggregation (evaluator.py), and cryptographic provenance/contracts (governance.py)
so every audit or scoring verdict is reproducible.
"""

from .client import (
    DECISIONS_ENDPOINT,
    DEFAULT_MODEL,
    MAX_QUESTIONS_PER_BATCH,
    PRICE_INPUT_PER_1M_USD,
    PRICE_OUTPUT_PER_1M_USD,
    DecisionsApiError,
    DecisionsClient,
    load_input_as_decisions_payload,
    normalize_decision_answer,
)
from .evaluator import (
    ChecklistValidationError,
    build_api_questions,
    evaluate_audit_mode,
    evaluate_checklist,
    evaluate_weighted_scoring_mode,
    load_checklist,
)
from .governance import (
    POLICY_CONTRACT_SCHEMA_VERSION,
    PROMPT_CONTRACT_SCHEMA_VERSION,
    PROVENANCE_SCHEMA_VERSION,
    build_policy_contract,
    build_prompt_contract,
    build_provenance,
    canonical_json_bytes,
    canonical_json_sha256,
    compute_bytes_sha256,
    compute_file_sha256,
    normalize_preamble,
)

__version__ = "1.1.0"

__all__ = [
    "__version__",
    "DECISIONS_ENDPOINT",
    "DEFAULT_MODEL",
    "MAX_QUESTIONS_PER_BATCH",
    "PRICE_INPUT_PER_1M_USD",
    "PRICE_OUTPUT_PER_1M_USD",
    "DecisionsApiError",
    "DecisionsClient",
    "load_input_as_decisions_payload",
    "normalize_decision_answer",
    "ChecklistValidationError",
    "build_api_questions",
    "evaluate_audit_mode",
    "evaluate_checklist",
    "evaluate_weighted_scoring_mode",
    "load_checklist",
    "PROMPT_CONTRACT_SCHEMA_VERSION",
    "POLICY_CONTRACT_SCHEMA_VERSION",
    "PROVENANCE_SCHEMA_VERSION",
    "normalize_preamble",
    "compute_bytes_sha256",
    "compute_file_sha256",
    "canonical_json_bytes",
    "canonical_json_sha256",
    "build_prompt_contract",
    "build_policy_contract",
    "build_provenance",
]
