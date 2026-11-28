# Zero-Output Multimodal Auditing (ZOMA) — Gemini Decisions API Python CLI

![Zero-Output Multimodal Auditing (ZOMA) — Gemini Decisions API Python CLI](images/hero_banner.png)

A reusable, dependency-light **Python 3 CLI and library** for **Zero-Output Multimodal Auditing (ZOMA)** powered by Google DeepMind's **Gemini Decisions API (`gemini-decision-1`)** ([Official Documentation](https://aistudio.google.com/docs/decisions-api)).

Instead of the traditional *"Many-Inputs × Few-Labels"* classification pattern, **ZOMA** flips the geometry to **"1-Input × up to 1,000-Criteria"**: transmit **one dense multimodal artifact** (Markdown, plain text, multi-page PDF, or high-resolution image) once as a shared `input` and evaluate it against dozens or hundreds of structured criteria in a **single sub-second forward pass** with **strictly `0` output tokens** (`$0.00` output cost; input tokens billed once at `$0.10 / 1M` input tokens per [Gemini API Pricing](https://ai.google.dev/gemini-api/docs/pricing)).

This repository is the Python counterpart to [tanaikech/gemini-decisions-api-gas](https://github.com/tanaikech/gemini-decisions-api-gas) (featured in [Zero-Output-Token AI in Google Apps Script with Gemini Decisions API](https://medium.com/google-cloud/zero-output-token-ai-in-google-apps-script-with-gemini-decisions-api-839c5a384fe1)).

---

## Key Features

- **1-Input × Up to 1,000-Criteria Single Forward Pass**: Shares a single local document across up to 1,000 structured `noul`, `choice`, and `score` questions in one API request (with automatic batching if a checklist exceeds 1,000 items).
- **Native OCR-Free Multimodal Ingestion**: Ingests `.md`, `.txt`, `.pdf`, `.png`, `.jpg`, `.jpeg`, and `.webp` files directly as typed `text`, `document`, and `image` blocks—no external PDF text extractor or OCR middleware required.
- **Strict Separation of AI Inference & Deterministic Scoring**:
  - `cli/client.py` handles stateless HTTP transport (`POST https://generativelanguage.googleapis.com/v1beta/decisions`), `x-goog-api-key` header authentication, bounded exponential backoff on HTTP 429/5xx, and proto-JSON normalization.
  - `cli/evaluator.py` runs completely offline in pure Python to enforce confidence gates (`0.85` default), risk-flag inversions (`expected: "no"`), hard eligibility knock-outs, weighted linear scoring, negative penalty deductions, and borderline human-review escalation—making LLM arithmetic hallucination structurally impossible.
- **Two Unified Operating Modes**:
  - **Mode A (`audit`)**: Per-criterion `PASS` / `FAIL` / `NEEDS_REVIEW` auditing (manuscript semantic linting, contract/RFP risk scanning, OCR-free ad creative QA).
  - **Mode B (`weighted_scoring`)**: Deterministic weighted rubric grading and hard knock-out primary screening (essay/assignment grading, grant/pitch screening).
- **Zero-Data Stress-Tested**: Includes `cli/test_evaluator_stress.py` covering `NaN`, `±Inf`, missing answers, boundary thresholds, negative penalty clamping, and knock-out overrides.

---

## Repository Structure

```text
gemini-decisions-api-python/
├── cli/
│   ├── __init__.py                # Package metadata (v1.0.0) and public exports
│   ├── client.py                  # Stateless Gemini Decisions API HTTP & multimodal client
│   ├── evaluator.py               # Offline pure-Python Mode A & Mode B evaluation engine
│   ├── decisions_audit.py         # Main CLI entry point
│   └── test_evaluator_stress.py   # Deterministic Stage-3 boundary & zero-data stress tests
├── samples/
│   ├── generate_samples.py        # Reproducible generator for all 5 sample inputs & checklists
│   ├── uc1_manuscript_draft.md    # Use Case 1: Technical manuscript draft (Markdown)
│   ├── uc1_checklist.json         # Use Case 1: Mode A checklist (18 criteria)
│   ├── uc2_vendor_contract.pdf    # Use Case 2: Vendor SaaS MSA & SLA contract (PDF)
│   ├── uc2_checklist.json         # Use Case 2: Mode A checklist (20 criteria)
│   ├── uc3_ad_creative.png        # Use Case 3: FinTech ad creative / LP hero (PNG)
│   ├── uc3_checklist.json         # Use Case 3: Mode A checklist (16 criteria)
│   ├── uc4_student_essay.pdf      # Use Case 4: Cybersecurity case-study essay (PDF)
│   ├── uc4_checklist.json         # Use Case 4: Mode B weighted rubric (14 criteria)
│   ├── uc5_grant_proposal.pdf     # Use Case 5: R&D grant proposal (PDF)
│   └── uc5_checklist.json         # Use Case 5: Mode B knock-out + weighted screening (15 criteria)
├── results/                       # Saved live empirical JSON outputs (uc1..uc5_result.json)
├── images/
│   └── hero_banner.png            # Top hero banner image
├── requirements.txt               # Python dependencies (requests, PyYAML)
├── LICENSE                        # MIT License
└── README.md
```

---

## Quickstart

### 1. Requirements & Installation

Requires **Python 3.9+** and `requests` (plus `PyYAML` if you use `.yaml` / `.yml` checklists).

```bash
git clone https://github.com/tanaikech/gemini-decisions-api-python.git
cd gemini-decisions-api-python
pip install -r requirements.txt
```

### 2. Configure Your API Key

Export your Gemini API key as an environment variable. The client sends it strictly in the `x-goog-api-key` HTTP request header and never embeds it in URLs or logs.

```bash
export GEMINI_API_KEY="your-gemini-api-key"
```

### 3. Verify Offline Before Spending API Quota

Run the built-in zero-data stress test and validate any input/checklist pair with `--dry-run`:

```bash
python3 cli/test_evaluator_stress.py

python3 cli/decisions_audit.py \
  --input samples/uc1_manuscript_draft.md \
  --checklist samples/uc1_checklist.json \
  --dry-run
```

---

## Detailed CLI Usage

```bash
python3 cli/decisions_audit.py \
  --input <path/to/document.{md,txt,pdf,png,jpg,webp}> \
  --checklist <path/to/checklist.{json,yaml,yml}> \
  [--output <path/to/result.json>] \
  [--format table|markdown|json] \
  [--confidence-threshold 0.85] \
  [--resolution low|medium|high] \
  [--model gemini-decision-1] \
  [--dry-run]
```

### CLI Options

| Flag | Required | Default | Description |
| --- | :---: | --- | --- |
| `--input` | Yes | — | Path to the local `.md`, `.txt`, `.pdf`, `.png`, `.jpg`, `.jpeg`, or `.webp` artifact to evaluate. |
| `--checklist` | Yes | — | Path to a unified Mode A or Mode B checklist file (`.json`, `.yaml`, or `.yml`). |
| `--output` | No | `None` | Optional path to write the full structured JSON report (metadata, latency, token counts, cost, raw normalized answers, and deterministic verdicts). |
| `--format` | No | `table` | Console output format: `table` (ASCII summary), `markdown` (report-ready Markdown table), or `json` (machine-readable stdout). |
| `--confidence-threshold` | No | Checklist default (`0.85`) | Overrides the calibrated confidence gate. Signals below this threshold are routed to `NEEDS_REVIEW`. |
| `--resolution` | No | `high` | Image ingestion resolution (`low`, `medium`, or `high`) for `.png` / `.jpg` / `.webp` inputs. Use `high` for ads, slides, and small disclaimer text. |
| `--model` | No | `gemini-decision-1` | Gemini Decisions API model identifier. |
| `--dry-run` | No | `False` | Validates the input file and checklist schema offline and prints payload statistics without making any network call. |

---

## Running the 5 Included Use Cases

### Mode A: All-Criteria & Risk Audit (`PASS` / `FAIL` / `NEEDS_REVIEW`)

```bash
# Use Case 1: Manuscript Semantic Linter (Markdown, 18 criteria)
python3 cli/decisions_audit.py \
  --input samples/uc1_manuscript_draft.md \
  --checklist samples/uc1_checklist.json \
  --output results/uc1_result.json

# Use Case 2: Vendor SaaS Contract & SLA Risk Scanner (Multi-page PDF, 20 criteria)
python3 cli/decisions_audit.py \
  --input samples/uc2_vendor_contract.pdf \
  --checklist samples/uc2_checklist.json \
  --output results/uc2_result.json

# Use Case 3: Ad Creative OCR-Free Multimodal QA (PNG, 16 criteria)
python3 cli/decisions_audit.py \
  --input samples/uc3_ad_creative.png \
  --checklist samples/uc3_checklist.json \
  --resolution high \
  --output results/uc3_result.json
```

### Mode B: Weighted Rubric Grading & Hard Knock-Out Screening

```bash
# Use Case 4: Cybersecurity Case-Study Essay Weighted Rubric Grading (PDF, 14 criteria)
python3 cli/decisions_audit.py \
  --input samples/uc4_student_essay.pdf \
  --checklist samples/uc4_checklist.json \
  --output results/uc4_result.json

# Use Case 5: R&D Grant Proposal Knock-Out + Weighted Primary Screening (PDF, 15 criteria)
python3 cli/decisions_audit.py \
  --input samples/uc5_grant_proposal.pdf \
  --checklist samples/uc5_checklist.json \
  --output results/uc5_result.json
```

### Evaluating Your Own Documents & Custom Checklists

Swap `--input` and `--checklist` to audit any local manuscript, contract PDF, slide deck, or image:

```bash
python3 cli/decisions_audit.py \
  --input /path/to/your_document.pdf \
  --checklist /path/to/your_checklist.yaml \
  --format markdown \
  --confidence-threshold 0.90 \
  --output /path/to/audit_report.json
```

---

## Unified Checklist Schema (JSON / YAML)

Both Mode A (`audit`) and Mode B (`weighted_scoring`) share one declarative schema.

### Mode A Example (`audit`)

```json
{
  "name": "Custom Pre-Publication Audit",
  "mode": "audit",
  "confidence_threshold": 0.85,
  "criteria": [
    {
      "id": "has_reproducible_env",
      "category": "Reproducibility",
      "label": "Hardware & OS Specified",
      "type": "noul",
      "expected": "yes",
      "instructions": "Does the manuscript explicitly specify the hardware and operating system used?"
    },
    {
      "id": "leak_confidential_nda",
      "category": "Security",
      "label": "NDA / Internal Codename Leak",
      "type": "noul",
      "expected": "no",
      "instructions": "Does the text expose any confidential internal project codename or NDA client name?"
    },
    {
      "id": "negotiation_priority",
      "category": "Legal",
      "label": "Legal Escalation Priority",
      "type": "choice",
      "fail_choices": ["block_and_redline"],
      "review_choices": ["negotiate_clauses"],
      "instructions": "Select the required legal escalation priority for this contract.",
      "criteria": {
        "standard_approve": "Balanced terms suitable for standard approval.",
        "negotiate_clauses": "Moderate commercial risks requiring targeted edits.",
        "block_and_redline": "Severe legal or liability risks requiring full redlining."
      }
    },
    {
      "id": "writing_clarity_score",
      "category": "Quality",
      "label": "Writing Clarity (0-4)",
      "type": "score",
      "pass_min": 2.5,
      "fail_max": 1.5,
      "instructions": "Rate the overall writing clarity on a 0-4 rubric.",
      "criteria": [
        "0: Unintelligible or severely disorganized",
        "1: Hard to follow with frequent ambiguity",
        "2: Acceptable but uneven clarity",
        "3: Clear, concise, and well-structured",
        "4: Publication-ready clarity throughout"
      ]
    }
  ]
}
```

### Mode B Example (`weighted_scoring`)

```json
{
  "name": "Grant Screening Rubric",
  "mode": "weighted_scoring",
  "confidence_threshold": 0.85,
  "cutoff_score": 70.0,
  "borderline_margin": 3.0,
  "max_low_conf_for_auto": 0,
  "criteria": [
    {
      "id": "ko_budget_cap",
      "category": "Eligibility",
      "label": "[KO] Budget <= $250,000",
      "type": "noul",
      "expected": "yes",
      "knockout": true,
      "instructions": "Is the total requested grant budget less than or equal to $250,000 USD?"
    },
    {
      "id": "has_itemized_budget",
      "category": "Mandatory",
      "label": "Itemized Budget Breakdown (+5)",
      "type": "noul",
      "expected": "yes",
      "weight": 5.0,
      "instructions": "Does the proposal provide an itemized budget table?"
    },
    {
      "id": "technical_merit_score",
      "category": "Merit",
      "label": "Technical Merit (0-4, max 20)",
      "type": "score",
      "weight": 20.0,
      "max_scale": 4.0,
      "instructions": "Rate the technical rigor and feasibility of the proposed architecture.",
      "criteria": [
        "0: Unfeasible or missing technical design",
        "1: Major technical gaps",
        "2: Basic feasibility with notable risks",
        "3: Solid, well-justified engineering design",
        "4: Exceptional rigor and clear innovation"
      ]
    },
    {
      "id": "penalty_coi_or_ethics",
      "category": "Penalty",
      "label": "Undisclosed COI / Ethics Issue (-15)",
      "type": "noul",
      "expected": "no",
      "weight": -15.0,
      "instructions": "Does the proposal indicate an undisclosed conflict of interest or unapproved human subjects research?"
    }
  ]
}
```

---

## Using as a Python Library

You can import `DecisionsClient` and the offline deterministic evaluator directly in your own Python pipelines:

```python
from cli.client import DecisionsClient, build_input_from_file
from cli.evaluator import load_checklist, build_api_questions, evaluate_checklist

checklist = load_checklist("samples/uc2_checklist.json")
shared_input, input_meta = build_input_from_file("samples/uc2_vendor_contract.pdf")
questions = build_api_questions(checklist)

client = DecisionsClient(model="gemini-decision-1")
api_result = client.evaluate(shared_input=shared_input, questions=questions)

report = evaluate_checklist(checklist, api_result["answers"])
print(report["overall_verdict"], report["summary"])
```

---

## Live Empirical Benchmarks (`gemini-decision-1`)

All metrics below were recorded from live API executions across all 5 sample workloads (`results/uc1_result.json`–`uc5_result.json`):

| Use Case | Modality | Mode | Criteria | Latency (ms) | Input Tokens | Output Tokens | Calls Saved | Est. Cost | Verdict |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| **UC1: Manuscript Linter** | Markdown | Mode A | 18 | 497.4 | 2,562 | 0 | 17 | `$0.000256` | `FAIL` (13P / 3F / 2R) |
| **UC2: Contract Risk Scanner** | PDF | Mode A | 20 | 856.4 | 3,809 | 0 | 19 | `$0.000381` | `FAIL` (9P / 10F / 1R) |
| **UC3: Ad Creative QA** | PNG (`high`) | Mode A | 16 | 837.0 | 2,286 | 0 | 15 | `$0.000229` | `FAIL` (11P / 5F / 0R) |
| **UC4: Essay Rubric Grading** | PDF | Mode B | 14 | 702.6 | 3,261 | 0 | 13 | `$0.000326` | `PASS` (`86.17 / 100.0`) |
| **UC5: Grant Screening** | PDF | Mode B | 15 | 769.6 | 3,339 | 0 | 14 | `$0.000334` | `PASS` (`91.40 / 100.0`, KO 4/4) |
| **Total (5 Runs)** | **3 Formats** | **A + B** | **83** | **3,662.9 (avg 732.6)** | **15,257** | **0** | **78** | **`$0.001526`** | **5 / 5 Verified** |

---

## Version History

- **v1.0.0** — Initial release of the Zero-Output Multimodal Auditing (ZOMA) Python CLI (`cli/client.py`, `cli/evaluator.py`, `cli/decisions_audit.py`), deterministic Stage-3 stress test suite (`cli/test_evaluator_stress.py`), unified Mode A (`audit`) and Mode B (`weighted_scoring`) checklist schema, five reproducible multimodal sample workloads (`samples/`), and live benchmark outputs (`results/`).

---

## License

MIT License — Copyright (c) 2026 [Kanshi Tanaike](https://github.com/tanaikech). See [LICENSE](LICENSE) for details.
