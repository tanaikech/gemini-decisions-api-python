"""Reusable Python CLI package for the Gemini Decisions API (gemini-decision-1).

Separates API transport (client.py) from deterministic evaluation and weighted
aggregation (evaluator.py) so every audit or scoring verdict is reproducible.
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

__version__ = "1.0.0"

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
]
