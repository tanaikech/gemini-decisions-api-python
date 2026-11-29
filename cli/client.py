"""HTTP client and multimodal input loader for the Gemini Decisions API.

Calls POST https://generativelanguage.googleapis.com/v1beta/decisions using
the `x-goog-api-key` HTTP header, automatic 1,000-question batch chunking,
bounded exponential backoff on HTTP 429/5xx, and exact perf_counter timing.
"""

from __future__ import annotations

import base64
import math
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import requests

from .governance import compute_bytes_sha256, normalize_preamble

DECISIONS_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/decisions"
DEFAULT_MODEL = "gemini-decision-1"
MAX_QUESTIONS_PER_BATCH = 1000
MAX_RETRIES = 3
INITIAL_BACKOFF_SECONDS = 1.0
DEFAULT_TIMEOUT_SECONDS = 120.0

# Reference pricing (USD per 1M tokens) for gemini-decision-1
PRICE_INPUT_PER_1M_USD = 0.10
PRICE_OUTPUT_PER_1M_USD = 0.00

TEXT_EXTENSIONS = {".md", ".txt"}
PDF_EXTENSIONS = {".pdf"}
IMAGE_MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
VALID_RESOLUTIONS = {"low", "medium", "high"}


class DecisionsApiError(RuntimeError):
    """Raised when the Gemini Decisions API returns an unrecoverable error."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _safe_float(value: Any) -> Optional[float]:
    """Converts numeric values to finite float, returning None otherwise."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        fval = float(value)
        if math.isfinite(fval):
            return fval
    return None


def load_input_as_decisions_payload(
    file_path: Union[str, Path],
    preamble: Optional[str] = None,
    resolution: str = "high",
) -> Tuple[Union[str, List[Dict[str, Any]]], Dict[str, Any]]:
    """Loads a local text, PDF, or image file into a Decisions API `input` payload.

    Args:
        file_path: Path to `.md`, `.txt`, `.pdf`, `.png`, `.jpg`, `.jpeg`, or `.webp`.
        preamble: Optional instruction prefix prepended to multimodal blocks or text.
        resolution: Image resolution hint (`low`, `medium`, `high`). Defaults to `high`.

    Returns:
        Tuple of `(shared_input, file_metadata)`.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    res_norm = resolution.strip().lower()
    if res_norm not in VALID_RESOLUTIONS:
        raise ValueError(
            f"Unsupported image resolution '{resolution}'. Expected one of {sorted(VALID_RESOLUTIONS)}."
        )

    ext = path.suffix.lower()
    raw_bytes = path.read_bytes()
    file_size = len(raw_bytes)
    file_sha256 = compute_bytes_sha256(raw_bytes)
    clean_preamble = normalize_preamble(preamble)

    if ext in TEXT_EXTENSIONS:
        text_content = raw_bytes.decode("utf-8")
        mime_type = "text/markdown" if ext == ".md" else "text/plain"
        shared_input: Union[str, List[Dict[str, Any]]]
        if clean_preamble:
            shared_input = f"{clean_preamble}\n\n{text_content}"
        else:
            shared_input = text_content
        meta = {
            "file_name": path.name,
            "file_path": str(path),
            "file_size_bytes": file_size,
            "mime_type": mime_type,
            "modality": "text",
            "resolution": None,
            "sha256": file_sha256,
        }
        return shared_input, meta

    if ext in PDF_EXTENSIONS:
        b64_data = base64.b64encode(raw_bytes).decode("ascii")
        blocks: List[Dict[str, Any]] = []
        if clean_preamble:
            blocks.append({"type": "text", "text": clean_preamble})
        blocks.append(
            {
                "type": "document",
                "data": b64_data,
                "mime_type": "application/pdf",
            }
        )
        meta = {
            "file_name": path.name,
            "file_path": str(path),
            "file_size_bytes": file_size,
            "mime_type": "application/pdf",
            "modality": "document",
            "resolution": None,
            "sha256": file_sha256,
        }
        return blocks, meta

    if ext in IMAGE_MIME_BY_EXT:
        mime_type = IMAGE_MIME_BY_EXT[ext]
        b64_data = base64.b64encode(raw_bytes).decode("ascii")
        blocks = []
        if clean_preamble:
            blocks.append({"type": "text", "text": clean_preamble})
        blocks.append(
            {
                "type": "image",
                "data": b64_data,
                "mime_type": mime_type,
                "resolution": res_norm,
            }
        )
        meta = {
            "file_name": path.name,
            "file_path": str(path),
            "file_size_bytes": file_size,
            "mime_type": mime_type,
            "modality": "image",
            "resolution": res_norm,
            "sha256": file_sha256,
        }
        return blocks, meta

    supported = sorted(TEXT_EXTENSIONS | PDF_EXTENSIONS | set(IMAGE_MIME_BY_EXT.keys()))
    raise ValueError(
        f"Unsupported input file extension '{ext}' for '{path.name}'. Supported: {supported}"
    )


def normalize_decision_answer(raw_answer: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Normalizes a single answer from POST /v1beta/decisions across proto-JSON variants.

    Matches the normalization contract in `src/decisions_client.js`.
    """
    ans = raw_answer if isinstance(raw_answer, dict) else {}

    noul_val = _safe_float(ans.get("noul"))
    if noul_val is None:
        noul_val = _safe_float(ans.get("probability"))

    choice_val: Optional[str] = None
    for key in ("choice", "selected", "value"):
        if isinstance(ans.get(key), str):
            choice_val = ans[key]
            break

    score_val: Optional[float] = None
    for key in ("score", "expected_score", "expectedScore"):
        candidate = _safe_float(ans.get(key))
        if candidate is not None:
            score_val = candidate
            break

    raw_probs = ans.get("probabilities")
    probabilities: Optional[Dict[str, float]] = None
    if isinstance(raw_probs, dict):
        cleaned_probs: Dict[str, float] = {}
        for k, v in raw_probs.items():
            fv = _safe_float(v)
            if fv is not None:
                cleaned_probs[str(k)] = fv
        if cleaned_probs:
            probabilities = cleaned_probs

    confidence_val = _safe_float(ans.get("confidence"))
    if confidence_val is None and noul_val is not None:
        confidence_val = max(noul_val, 1.0 - noul_val)
    if (
        confidence_val is None
        and choice_val is not None
        and probabilities is not None
        and choice_val in probabilities
    ):
        confidence_val = probabilities[choice_val]
    if confidence_val is None and score_val is not None and probabilities:
        confidence_val = max(probabilities.values())

    return {
        "noul": noul_val,
        "choice": choice_val,
        "score": score_val,
        "probabilities": probabilities,
        "confidence": confidence_val,
        "raw": ans,
    }


def _extract_input_tokens(response_body: Dict[str, Any]) -> Optional[int]:
    """Extracts total input tokens across proto-JSON usage variants."""
    usage_raw = response_body.get("usage") or response_body.get("usageMetadata") or {}
    if not isinstance(usage_raw, dict):
        return None
    for key in ("totalInputTokens", "total_input_tokens", "promptTokenCount"):
        val = usage_raw.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
            return val
    return None


class DecisionsClient:
    """Client for POST https://generativelanguage.googleapis.com/v1beta/decisions."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        endpoint: str = DECISIONS_ENDPOINT,
        max_retries: int = MAX_RETRIES,
        initial_backoff_s: float = INITIAL_BACKOFF_SECONDS,
        timeout_s: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        resolved_key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
        if not resolved_key:
            raise DecisionsApiError(
                "Missing GEMINI_API_KEY. Set the GEMINI_API_KEY environment variable before calling the API."
            )
        self._api_key = resolved_key
        self.model = model
        self.endpoint = endpoint
        self.max_retries = max_retries
        self.initial_backoff_s = initial_backoff_s
        self.timeout_s = timeout_s
        self._session = requests.Session()

    def _post_with_retry(self, payload: Dict[str, Any]) -> Tuple[Dict[str, Any], float, int]:
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }
        retries = 0
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                response = self._session.post(
                    self.endpoint,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout_s,
                )
            except requests.RequestException as exc:
                if attempt < self.max_retries:
                    retries += 1
                    time.sleep(self.initial_backoff_s * (2**attempt))
                    continue
                raise DecisionsApiError(f"Network error calling Decisions API: {exc}") from exc

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            status = response.status_code

            if 200 <= status < 300:
                try:
                    body = response.json()
                except ValueError as exc:
                    raise DecisionsApiError(
                        f"Failed to parse JSON response (HTTP {status}): {exc}",
                        status_code=status,
                    ) from exc
                return body, elapsed_ms, retries

            is_retryable = status == 429 or (500 <= status < 600)
            if is_retryable and attempt < self.max_retries:
                retries += 1
                time.sleep(self.initial_backoff_s * (2**attempt))
                continue

            snippet = (response.text or "")[:600]
            raise DecisionsApiError(
                f"Gemini Decisions API HTTP {status} error: {snippet}",
                status_code=status,
            )

        raise DecisionsApiError("Gemini Decisions API exhausted all retry attempts.")

    def evaluate(
        self,
        shared_input: Union[str, List[Dict[str, Any]]],
        questions: Dict[str, Dict[str, Any]],
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Evaluates all questions against a shared input, auto-chunking if > 1,000 items.

        Args:
            shared_input: Text string or list of multimodal content blocks.
            questions: Mapping of `question_id -> question_spec`.
            model: Optional model override (defaults to `self.model`).

        Returns:
            Structured dictionary with normalized `answers`, `metrics`, and `raw_responses`.
        """
        if not questions:
            raise ValueError("questions mapping must not be empty.")

        target_model = model or self.model
        items = list(questions.items())
        num_criteria = len(items)
        batch_size = MAX_QUESTIONS_PER_BATCH
        total_batches = math.ceil(num_criteria / batch_size)

        normalized_answers: Dict[str, Dict[str, Any]] = {}
        raw_responses: List[Dict[str, Any]] = []
        total_latency_ms = 0.0
        total_retries = 0
        total_input_tokens = 0
        has_token_count = False

        for batch_idx in range(total_batches):
            chunk = dict(items[batch_idx * batch_size : (batch_idx + 1) * batch_size])
            payload = {
                "model": target_model,
                "input": shared_input,
                "questions": chunk,
            }
            body, latency_ms, retries = self._post_with_retry(payload)
            total_latency_ms += latency_ms
            total_retries += retries
            raw_responses.append(body)

            raw_answers = body.get("answers") or body.get("decisions") or {}
            for q_id in chunk:
                normalized_answers[q_id] = normalize_decision_answer(raw_answers.get(q_id))

            batch_tokens = _extract_input_tokens(body)
            if batch_tokens is not None:
                total_input_tokens += batch_tokens
                has_token_count = True

        reported_input_tokens: Optional[int] = total_input_tokens if has_token_count else None
        estimated_cost_usd: Optional[float] = (
            (reported_input_tokens * PRICE_INPUT_PER_1M_USD / 1_000_000.0)
            if reported_input_tokens is not None
            else None
        )
        sequential_calls_saved = max(0, num_criteria - total_batches)

        metrics = {
            "model": target_model,
            "num_criteria": num_criteria,
            "batches": total_batches,
            "api_latency_ms": round(total_latency_ms, 2),
            "retries": total_retries,
            "total_input_tokens": reported_input_tokens,
            "output_tokens": 0,
            "estimated_cost_usd": round(estimated_cost_usd, 8) if estimated_cost_usd is not None else None,
            "price_input_per_1m_usd": PRICE_INPUT_PER_1M_USD,
            "price_output_per_1m_usd": PRICE_OUTPUT_PER_1M_USD,
            "sequential_calls_saved": sequential_calls_saved,
        }

        return {
            "answers": normalized_answers,
            "metrics": metrics,
            "raw_responses": raw_responses,
        }
