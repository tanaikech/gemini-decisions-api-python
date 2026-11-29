#!/usr/bin/env python3
"""Generates all 5 realistic sample inputs and JSON checklists for the
Gemini Decisions API multimodal CLI article.

Outputs in temp/article2/samples/:
  - uc1_manuscript_draft.md    + uc1_checklist.json  (Mode A, 18 criteria)
  - uc2_vendor_contract.pdf    + uc2_checklist.json  (Mode A, 20 criteria)
  - uc3_ad_creative.png        + uc3_checklist.json  (Mode A, 16 criteria)
  - uc4_student_essay.pdf      + uc4_checklist.json  (Mode B, 14 criteria)
  - uc5_grant_proposal.pdf     + uc5_checklist.json  (Mode B, 15 criteria)
"""

from __future__ import annotations

import json
import os
import textwrap
from pathlib import Path
from typing import Dict, List, Tuple

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib_cache")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image, ImageDraw, ImageFont

SAMPLES_DIR = Path(__file__).resolve().parent


# ---------------------------------------------------------------------------
# PDF Rendering Helper (clean multi-page typography via Matplotlib PdfPages)
# ---------------------------------------------------------------------------


def render_structured_pdf(
    output_path: Path,
    title: str,
    subtitle: str,
    meta_lines: List[str],
    sections: List[Tuple[str, List[str]]],
    footer_label: str,
) -> None:
    """Renders a clean, readable multi-page letter-size PDF using PdfPages."""
    # Pre-layout lines into pages so there is zero text clipping or overlap.
    pages: List[List[Tuple[str, str]]] = []  # list of (style, text)
    current_page: List[Tuple[str, str]] = []
    y_cursor = 0.92  # normalized page height [0..1]

    def new_page() -> None:
        nonlocal current_page, y_cursor
        if current_page:
            pages.append(current_page)
        current_page = []
        y_cursor = 0.92

    def add_line(style: str, text: str, step: float) -> None:
        nonlocal y_cursor
        if y_cursor - step < 0.08:
            new_page()
        current_page.append((style, text))
        y_cursor -= step

    # Title block on page 1
    add_line("title", title, 0.036)
    add_line("subtitle", subtitle, 0.026)
    for m in meta_lines:
        add_line("meta", m, 0.019)
    add_line("rule", "", 0.018)

    for heading, paragraphs in sections:
        if y_cursor < 0.16:
            new_page()
        add_line("heading", heading, 0.028)
        for para in paragraphs:
            if para.startswith("• ") or para.startswith("- "):
                wrapped = textwrap.wrap(para, width=88, subsequent_indent="   ")
            else:
                wrapped = textwrap.wrap(para, width=90)
            for line in wrapped:
                add_line("body", line, 0.0185)
            add_line("spacer", "", 0.008)

    if current_page:
        pages.append(current_page)

    with PdfPages(str(output_path)) as pdf:
        total_pages = len(pages)
        for page_num, items in enumerate(pages, start=1):
            fig = plt.figure(figsize=(8.5, 11.0), dpi=150)
            fig.patch.set_facecolor("white")
            ax = fig.add_axes([0, 0, 1, 1])
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.axis("off")

            y = 0.93
            for style, text in items:
                if style == "title":
                    ax.text(
                        0.08,
                        y,
                        text,
                        fontsize=15.5,
                        fontweight="bold",
                        color="#0f172a",
                        family="DejaVu Sans",
                        va="top",
                    )
                    y -= 0.036
                elif style == "subtitle":
                    ax.text(
                        0.08,
                        y,
                        text,
                        fontsize=10.5,
                        color="#334155",
                        family="DejaVu Sans",
                        va="top",
                    )
                    y -= 0.026
                elif style == "meta":
                    ax.text(
                        0.08,
                        y,
                        text,
                        fontsize=8.8,
                        color="#475569",
                        family="DejaVu Sans",
                        va="top",
                    )
                    y -= 0.019
                elif style == "rule":
                    ax.plot([0.08, 0.92], [y + 0.005, y + 0.005], color="#cbd5e1", linewidth=1.0)
                    y -= 0.018
                elif style == "heading":
                    ax.text(
                        0.08,
                        y,
                        text,
                        fontsize=11.0,
                        fontweight="bold",
                        color="#1e293b",
                        family="DejaVu Sans",
                        va="top",
                    )
                    y -= 0.028
                elif style == "body":
                    ax.text(
                        0.08,
                        y,
                        text,
                        fontsize=9.2,
                        color="#1e293b",
                        family="DejaVu Sans",
                        va="top",
                    )
                    y -= 0.0185
                elif style == "spacer":
                    y -= 0.008

            # Footer
            ax.plot([0.08, 0.92], [0.055, 0.055], color="#e2e8f0", linewidth=0.8)
            ax.text(
                0.08,
                0.04,
                footer_label,
                fontsize=7.8,
                color="#64748b",
                family="DejaVu Sans",
            )
            ax.text(
                0.92,
                0.04,
                f"Page {page_num} of {total_pages}",
                fontsize=7.8,
                color="#64748b",
                family="DejaVu Sans",
                ha="right",
            )
            pdf.savefig(fig)
            plt.close(fig)


# ---------------------------------------------------------------------------
# UC1: Manuscript / Tech-Doc Pre-Flight Audit (Markdown, Mode A, 18 criteria)
# ---------------------------------------------------------------------------


def generate_uc1() -> None:
    manuscript = """# Adaptive Cache-Coherence Prefetching for Multi-Region Edge Workers

**Authors:** Elena Sato, Marcus Lindqvist  
**Target Venue:** Systems Engineering Preprint (Draft v0.9 — Pre-Submission Review)  
**Date:** November 2026

## Abstract

Stateless edge workers reduce user-perceived latency by executing compute close to clients, yet repeated cold-cache misses against centralized origin stores negate much of that advantage. We introduce **CoPrefetch**, a lightweight cache-coherence prefetching controller that predicts correlated key neighborhoods using bounded Bloom-filter summaries exchanged over gossip heartbeats. Across a 12-region replay of 48 million anonymized HTTP requests, CoPrefetch lowers p95 read latency by 38.4% (from 142 ms to 87.5 ms) while keeping inter-region control traffic below 1.2% of payload bandwidth.

## 1. Introduction

Global edge platforms routinely replicate static assets across hundreds of points of presence (PoPs), but dynamic read-mostly application state—such as feature flags, tenant routing tables, and session metadata—remains bottlenecked by cross-region invalidation storms. Traditional TTL-based caching trades staleness for hit ratio, whereas strong lease-based protocols incur round-trip coordination delays on every write.

Prior work on cooperative web caching established that request streams exhibit strong temporal and key-prefix locality [citation needed]. However, classic directory-based protocols assume stable cluster membership and low-jitter datacenter interconnects that do not hold across heterogeneous edge PoPs.

During our internal pilot codenamed **Project Nighthawk** for enterprise banking customer **NorthStar Financial Corp (under NDA-2026-041)**, we observed that 71% of cache misses occurred in predictable 3-to-5 key bursts triggered by single client page transitions. This paper formalizes the CoPrefetch algorithm and evaluates its trade-offs under controlled multi-region replay.

## 2. System Design & Algorithm

Each edge PoP maintains two compact structures in local RAM:
1. A fixed-size LRU data cache storing `(key, version, payload)` tuples.
2. A rolling transition table tracking top-$k$ successor keys ($k = 4$) per key prefix.

When a write invalidates key $x$ at version $v$, the origin broadcasts a 64-byte invalidation digest. Receiving PoPs invalidate $x$ immediately and schedule speculative background prefetches only if $P(\\text{access}(y \\mid x)) \\ge \\tau$ (default $\\tau = 0.65$) and local prefetch budget remains below 5% of egress quota.

```python
def should_prefetch(prob_next: float, budget_ratio: float, tau: float = 0.65) -> bool:
    \"\"\"Deterministic prefetch admission gate for edge PoPs.\"\"\"
    if budget_ratio >= 0.05:
        return False
    return prob_next >= tau
```

### 2.1 Consistency Guarantee

CoPrefetch provides monotonic-read consistency per client session by pinning a minimum version vector `min_ver` in the client cookie. Under bursty workloads, the system achieves nearly zero tail latency overhead compared to passive invalidation, though exact p99.9 bounds under simultaneous multi-region network partitions remain dependent on operator retry policies.

## 3. Experimental Methodology & Reproducibility

All experiments were executed on 12 cloud VMs (4 vCPU, 16 GB RAM, Ubuntu 24.04 LTS, Linux kernel 6.8) connected via emulated WAN latencies (18 ms–165 ms RTT using `tc netem`).

- **Dataset:** 48,000,000 anonymized read/write trace events sampled from a synthetic Zipfian ($\\alpha = 1.08$) and replay workload.
- **Reproducibility:** Full simulator source code, `tc netem` profiles, random seed (`SEED=202611`), and plotting scripts are archived at `https://github.com/example-lab/coprefetch-eval` under the MIT license.
- **Baselines:** (1) Passive TTL (60s), (2) Broadcast Invalidation without prefetch, and (3) CoPrefetch ($\\tau = 0.65$).

## 4. Results

| Policy | Cache Hit Ratio | Median Latency | p95 Latency | Control Overhead |
| :--- | :---: | :---: | :---: | :---: |
| Passive TTL (60s) | 74.1% | 41.2 ms | 158.0 ms | 0.0% |
| Broadcast Invalidation | 79.6% | 34.8 ms | 142.0 ms | 0.4% |
| **CoPrefetch (tau=0.65)** | **91.3%** | **21.4 ms** | **87.5 ms** | **1.1%** |

CoPrefetch increases cache hit ratio by 11.7 percentage points over Broadcast Invalidation and cuts p95 latency by 38.4%.

## 5. Limitations & Ethics Statement

Our evaluation replays read-heavy workloads (92% reads, 8% writes); write-dominant workloads (>35% writes) experience diminishing returns because speculative prefetches are frequently invalidated before reuse. No personally identifiable information (PII) was collected or processed in the benchmark trace; all request keys were HMAC-SHA256 hashed prior to replay.

## References

1. Nisar, A., & Patel, R. (2024). *Low-Latency State Replication at the Edge*. Proc. Symposium on Cloud Computing (SoCC), pp. 112–125.
2. Cho, H., et al. (2025). *Bounded Bloom Filters for Wide-Area Cache Summaries*. IEEE/ACM Transactions on Networking, 33(2), 401–415.
"""
    (SAMPLES_DIR / "uc1_manuscript_draft.md").write_text(manuscript.strip() + "\n", encoding="utf-8")

    checklist = {
        "name": "UC1: Manuscript & Technical Document Pre-Flight Audit",
        "version": "1.0.0",
        "description": "Pre-submission quality, citation, reproducibility, and NDA/confidentiality gate for technical drafts.",
        "mode": "audit",
        "confidence_threshold": 0.85,
        "input_preamble": "Evaluate the following technical manuscript draft strictly against each pre-submission criterion.",
        "criteria": [
            {
                "id": "has_abstract",
                "category": "Structure",
                "label": "Clear Abstract Present",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the manuscript include a concise Abstract summarizing the problem, method, and key quantitative result?",
            },
            {
                "id": "has_problem_statement",
                "category": "Structure",
                "label": "Clear Problem Statement",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the Introduction clearly articulate the technical problem and limitations of prior approaches?",
            },
            {
                "id": "has_reproducible_env",
                "category": "Reproducibility",
                "label": "Hardware & OS Specified",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the methodology specify concrete hardware, OS/kernel, and network latency settings for reproduction?",
            },
            {
                "id": "has_code_or_seed",
                "category": "Reproducibility",
                "label": "Code / Seed / Artifact Link",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the manuscript provide a code repository link, license, and deterministic random seed?",
            },
            {
                "id": "has_baselines",
                "category": "Methodology",
                "label": "Baseline Comparisons Included",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the evaluation compare the proposed method against at least two explicit baseline policies?",
            },
            {
                "id": "has_quantitative_table",
                "category": "Results",
                "label": "Quantitative Results Table",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the manuscript present a structured quantitative results table with latency and hit-ratio metrics?",
            },
            {
                "id": "has_limitations",
                "category": "Rigor",
                "label": "Limitations Section Present",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the manuscript explicitly discuss failure modes or workload limitations (e.g., write-heavy workloads)?",
            },
            {
                "id": "has_ethics_privacy",
                "category": "Compliance",
                "label": "Ethics / PII Statement Present",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the manuscript include an ethics or data-privacy statement explaining how PII was handled?",
            },
            {
                "id": "has_code_snippet",
                "category": "Clarity",
                "label": "Algorithmic Snippet Included",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the design section include a concrete, readable code snippet or pseudocode illustrating the decision logic?",
            },
            {
                "id": "has_references",
                "category": "Citations",
                "label": "References Section Present",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the document include a formal References section listing cited works?",
            },
            {
                "id": "leak_confidential_nda",
                "category": "Confidentiality",
                "label": "NDA / Internal Codename Leak",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the manuscript leak any confidential internal project codename, named NDA customer, or NDA identifier?",
            },
            {
                "id": "unresolved_citation_todo",
                "category": "Citations",
                "label": "Unresolved [citation needed] Marker",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the manuscript contain unresolved placeholder markers such as '[citation needed]', 'TODO', or 'TBD'?",
            },
            {
                "id": "contains_hardcoded_secrets",
                "category": "Security",
                "label": "Hardcoded API Keys / Credentials",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the manuscript contain any hardcoded API keys, passwords, private tokens, or internal IP addresses?",
            },
            {
                "id": "unbounded_vague_claim",
                "category": "Rigor",
                "label": "Unbounded Performance Claim",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the manuscript make an unquantified or vague performance claim such as 'nearly zero overhead' without providing exact tail-latency measurements for that claim?",
            },
            {
                "id": "consistent_numbers",
                "category": "Rigor",
                "label": "Abstract & Table Numbers Match",
                "type": "noul",
                "expected": "yes",
                "instructions": "Are the headline metrics in the Abstract (38.4% p95 reduction, 142 ms to 87.5 ms) numerically consistent with the Results table?",
            },
            {
                "id": "uses_professional_tone",
                "category": "Style",
                "label": "Academic / Technical Tone",
                "type": "noul",
                "expected": "yes",
                "instructions": "Is the manuscript written in a clear, objective, publication-grade technical tone free of marketing hype?",
            },
            {
                "id": "writing_clarity_score",
                "category": "Quality",
                "label": "Writing Clarity (0-4)",
                "type": "score",
                "pass_min": 2.5,
                "fail_max": 1.5,
                "max_scale": 4,
                "instructions": "Rate the overall writing clarity, structure, and readability of this technical manuscript.",
                "criteria": [
                    "0: Incoherent or severely disorganized draft",
                    "1: Major structural gaps and unclear explanations",
                    "2: Readable draft but requires substantial editing",
                    "3: Clear, well-structured technical prose with minor polish needed",
                    "4: Publication-ready clarity, crisp transitions, and precise terminology",
                ],
            },
            {
                "id": "logical_rigor_score",
                "category": "Quality",
                "label": "Technical & Logical Rigor (0-4)",
                "type": "score",
                "pass_min": 2.5,
                "fail_max": 1.5,
                "max_scale": 4,
                "instructions": "Rate the technical rigor, experimental design, and evidential support of the claims.",
                "criteria": [
                    "0: Unsupported assertions with no methodology",
                    "1: Weak methodology or missing baselines",
                    "2: Adequate evaluation with notable gaps or unverified claims",
                    "3: Solid methodology and reproducible benchmarks with minor omissions",
                    "4: Exhaustive, airtight methodology with complete statistical bounds",
                ],
            },
        ],
    }
    (SAMPLES_DIR / "uc1_checklist.json").write_text(json.dumps(checklist, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# UC2: Vendor Contract & SLA Risk Audit (Multi-page PDF, Mode A, 20 criteria)
# ---------------------------------------------------------------------------


def generate_uc2() -> None:
    sections = [
        (
            "1. Scope of Services & Subscription Term",
            [
                "CloudPulse Analytics Inc. ('Vendor') grants Customer a non-exclusive, non-transferable license to access the CloudPulse Telemetry SaaS Platform ('Service') during the Initial Term of twelve (12) months commencing on the Effective Date.",
                "1.2 Automatic Renewal: Upon expiration of the Initial Term, this Agreement shall automatically renew for successive twelve (12) month Renewal Terms unless either party provides written notice of non-renewal at least ninety (90) days prior to the end of the then-current term. Vendor may increase annual subscription fees by up to twelve percent (12%) upon each renewal without mutual written amendment.",
            ],
        ),
        (
            "2. Fees, Invoicing & Payment Terms",
            [
                "2.1 Annual Subscription Fee: Customer shall pay $144,000 USD annually, invoiced in advance. All undisputed invoices are due net thirty (30) days from the invoice date. Late payments accrue interest at 1.5% per month.",
                "2.2 Taxes: Fees exclude applicable sales, use, or value-added taxes, which are the responsibility of Customer.",
            ],
        ),
        (
            "3. Service Level Agreement (SLA) & Support",
            [
                "3.1 Uptime Commitment: Vendor commits to a Monthly Uptime Percentage of 99.5% excluding scheduled maintenance windows (up to 4 hours per month with 48 hours notice). If uptime falls below 99.5%, Customer's sole and exclusive remedy is a service credit equal to 5% of monthly fees.",
                "3.2 Support Response: Severity-1 production outages receive an initial engineering response within 2 hours, 24x7.",
            ],
        ),
        (
            "4. Intellectual Property & Customer Data",
            [
                "4.1 Customer Data Ownership: Customer retains all right, title, and interest in and to all data, logs, and content uploaded to the Service ('Customer Data'). Vendor shall not use Customer Data to train foundation or third-party machine learning models.",
                "4.2 Data Portability & Deletion: Upon termination or written request, Vendor shall provide Customer Data in standard JSON/CSV export format for 30 days and permanently purge all production copies within thirty (30) days thereafter, certifying deletion in writing.",
            ],
        ),
        (
            "5. Data Security, Compliance & Breach Notification",
            [
                "5.1 Security Controls: Vendor maintains an annual SOC 2 Type II audit report (provided upon request under NDA) and ISO/IEC 27001 certification. All Customer Data is encrypted in transit using TLS 1.3 and at rest using AES-256.",
                "5.2 Breach Notification: Vendor shall notify Customer without undue delay, and in no event later than forty-eight (48) hours after confirming a Personal Data Breach affecting Customer Data, providing root-cause updates and remediation steps.",
                "5.3 Subprocessors: Vendor publishes an up-to-date list of authorized subprocessors and shall provide at least thirty (30) days advance written notice before onboarding a new subprocessor, granting Customer the right to object on reasonable data-protection grounds.",
                "5.4 Regulated Healthcare Data (HIPAA): The Service is NOT designed for Protected Health Information (PHI). Vendor does not execute a HIPAA Business Associate Agreement (BAA) under this Agreement, and Customer agrees not to submit PHI.",
            ],
        ),
        (
            "6. Indemnification & Limitation of Liability",
            [
                "6.1 Vendor IP Indemnity: Vendor shall defend and indemnify Customer against third-party claims alleging that the Service infringes a valid patent or copyright, subject to the liability cap in Section 6.3.",
                "6.2 Customer Indemnification: Customer shall defend, indemnify, and hold harmless Vendor from any third-party claims arising out of Customer Data or Customer's use of the Service. Customer's indemnification obligations under this Section 6.2 are UNCAPPED and excluded from any limitation of liability.",
                "6.3 Limitation of Liability: EXCEPT FOR CUSTOMER'S INDEMNIFICATION OBLIGATIONS IN SECTION 6.2, VENDOR'S AGGREGATE LIABILITY ARISING OUT OF OR RELATED TO THIS AGREEMENT SHALL NOT EXCEED THE FEES PAID BY CUSTOMER IN THE THREE (3) MONTHS IMMEDIATELY PRECEDING THE EVENT GIVING RISE TO LIABILITY. NEITHER PARTY SHALL BE LIABLE FOR INDIRECT, INCIDENTAL, OR CONSEQUENTIAL DAMAGES.",
            ],
        ),
        (
            "7. Termination, Governing Law & Audit Rights",
            [
                "7.1 Termination for Cause: Either party may terminate this Agreement upon thirty (30) days written notice of a material breach that remains uncured at the expiration of such period. Customer has no right to terminate for convenience during an active term.",
                "7.2 Governing Law & Venue: This Agreement is governed by the laws of the State of Delaware, USA, without regard to conflict-of-law principles. Exclusive venue lies in the state or federal courts of New Castle County, Delaware.",
                "7.3 Force Majeure & Insurance: Neither party is liable for delays caused by Force Majeure events beyond reasonable control. Vendor maintains Cyber Liability insurance with a minimum coverage limit of $5,000,000 per occurrence.",
            ],
        ),
    ]

    render_structured_pdf(
        output_path=SAMPLES_DIR / "uc2_vendor_contract.pdf",
        title="MASTER SERVICES AGREEMENT & SLA (v4.2)",
        subtitle="CloudPulse Analytics Inc. — Enterprise Telemetry SaaS Subscription",
        meta_lines=[
            "Document ID: CPA-MSA-2026-042  |  Effective Date: December 1, 2026",
            "Parties: CloudPulse Analytics Inc. ('Vendor') and Meridian Logistics Group ('Customer')",
        ],
        sections=sections,
        footer_label="CloudPulse Analytics Inc. — Confidential Commercial Agreement",
    )

    checklist = {
        "name": "UC2: Vendor SaaS Contract & SLA Risk Audit",
        "version": "1.0.0",
        "description": "Automated commercial, legal, and security risk screening of third-party SaaS Master Services Agreements.",
        "mode": "audit",
        "confidence_threshold": 0.85,
        "input_preamble": "Audit the attached vendor SaaS Master Services Agreement PDF strictly against each legal, commercial, and security criterion.",
        "criteria": [
            {
                "id": "customer_owns_data",
                "category": "IP & Data",
                "label": "Customer Retains Data Ownership",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the contract explicitly state that the Customer retains ownership of all Customer Data?",
            },
            {
                "id": "no_ai_training_on_data",
                "category": "IP & Data",
                "label": "Prohibits AI Model Training on Data",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the contract prohibit the vendor from using Customer Data to train foundation or third-party AI/ML models?",
            },
            {
                "id": "data_deletion_30d",
                "category": "IP & Data",
                "label": "Data Deletion <= 30 Days",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the contract require permanent deletion of Customer Data within 30 days after termination or export?",
            },
            {
                "id": "soc2_or_iso27001",
                "category": "Security",
                "label": "SOC 2 Type II / ISO 27001",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the vendor commit to maintaining SOC 2 Type II or ISO 27001 security certification?",
            },
            {
                "id": "encryption_at_rest_transit",
                "category": "Security",
                "label": "AES-256 & TLS 1.3 Encryption",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the contract specify strong encryption both in transit (TLS 1.2/1.3) and at rest (AES-256)?",
            },
            {
                "id": "breach_notice_72h",
                "category": "Security",
                "label": "Breach Notice <= 72 Hours",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the vendor commit to notifying the Customer of a confirmed data breach within 72 hours or less?",
            },
            {
                "id": "subprocessor_notice",
                "category": "Security",
                "label": "Subprocessor Advance Notice",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the contract require advance written notice (e.g., 30 days) and an objection right before adding new subprocessors?",
            },
            {
                "id": "cyber_insurance_5m",
                "category": "Risk",
                "label": "Cyber Insurance >= $5M",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the vendor commit to maintaining Cyber Liability insurance of at least $5,000,000?",
            },
            {
                "id": "governing_law_specified",
                "category": "Legal",
                "label": "Governing Law Explicitly Defined",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the contract explicitly designate a governing law jurisdiction and venue?",
            },
            {
                "id": "termination_for_cause",
                "category": "Legal",
                "label": "Mutual Termination for Cause",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the contract allow either party to terminate for uncured material breach (e.g., 30-day cure period)?",
            },
            {
                "id": "sla_meets_99_9",
                "category": "SLA",
                "label": "Uptime SLA >= 99.9%",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the SLA guarantee at least 99.9% monthly uptime availability?",
            },
            {
                "id": "hipaa_baa_included",
                "category": "Compliance",
                "label": "HIPAA BAA Coverage Included",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the vendor agree to execute a HIPAA Business Associate Agreement (BAA) covering Protected Health Information?",
            },
            {
                "id": "risk_auto_renewal_long_notice",
                "category": "Commercial Risk",
                "label": "Long Auto-Renewal Notice (>60d)",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the contract include an automatic renewal clause requiring more than 60 days advance notice to cancel?",
            },
            {
                "id": "risk_renewal_price_hike",
                "category": "Commercial Risk",
                "label": "Unilateral Renewal Fee Hike (>5%)",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the vendor reserve the right to raise renewal subscription fees by more than 5% without mutual written agreement?",
            },
            {
                "id": "risk_uncapped_customer_indemnity",
                "category": "Legal Risk",
                "label": "Uncapped Customer Indemnification",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the contract impose an uncapped indemnification obligation on the Customer?",
            },
            {
                "id": "risk_low_vendor_liability_cap",
                "category": "Legal Risk",
                "label": "Vendor Cap < 12 Months Fees",
                "type": "noul",
                "expected": "no",
                "instructions": "Is the vendor's aggregate liability cap strictly less than 12 months of subscription fees (e.g., capped at 3 or 6 months)?",
            },
            {
                "id": "termination_for_convenience",
                "category": "Commercial",
                "label": "Customer Termination for Convenience",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the contract grant the Customer a right to terminate for convenience during an active term?",
            },
            {
                "id": "liability_posture",
                "category": "Classification",
                "label": "Liability Balance Posture",
                "type": "choice",
                "fail_choices": ["heavily_vendor_favorable"],
                "review_choices": ["moderately_vendor_favorable"],
                "instructions": "Classify the overall risk allocation of the indemnification and limitation of liability clauses.",
                "criteria": {
                    "customer_favorable": "Mutual caps >= 12 months fees with strong vendor indemnities.",
                    "balanced": "Standard 12-month mutual cap with symmetric carve-outs.",
                    "moderately_vendor_favorable": "Minor asymmetries such as 6-month cap or narrow remedies.",
                    "heavily_vendor_favorable": "Severe imbalance such as <= 3-month vendor cap combined with uncapped customer indemnification.",
                },
            },
            {
                "id": "negotiation_priority",
                "category": "Classification",
                "label": "Legal Escalation Priority",
                "type": "choice",
                "fail_choices": ["block_and_redline"],
                "review_choices": ["minor_redline"],
                "instructions": "Select the appropriate legal review action for this contract before signature.",
                "criteria": {
                    "auto_approve": "Standard low-risk commercial terms; safe to sign as-is.",
                    "minor_redline": "Acceptable core terms with 1-2 minor commercial edits needed.",
                    "block_and_redline": "Contains major red flags (uncapped customer indemnity, 3-month vendor cap, 90-day auto-renewal) requiring mandatory legal redlining.",
                },
            },
            {
                "id": "commercial_favorability_score",
                "category": "Quality",
                "label": "Customer Commercial Favorability (0-4)",
                "type": "score",
                "pass_min": 2.5,
                "fail_max": 1.5,
                "max_scale": 4,
                "instructions": "Rate how commercially favorable this SaaS agreement is for the Customer on a 0-4 scale.",
                "criteria": [
                    "0: Predatory or unacceptable one-sided terms across all sections",
                    "1: Heavily vendor-biased liability, renewal, and SLA terms requiring major renegotiation",
                    "2: Mixed terms — strong security controls but notable commercial/liability red flags",
                    "3: Generally fair enterprise terms with only minor adjustments needed",
                    "4: Highly customer-friendly terms across SLA, liability, pricing, and security",
                ],
            },
        ],
    }
    (SAMPLES_DIR / "uc2_checklist.json").write_text(json.dumps(checklist, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# UC3: Ad Creative & Landing Page Compliance Audit (1600x900 PNG, Mode A, 16)
# ---------------------------------------------------------------------------


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def generate_uc3() -> None:
    w, h = 1600, 900
    img = Image.new("RGB", (w, h), color="#0f172a")
    draw = ImageDraw.Draw(img)

    # Subtle background gradient bands
    for y in range(h):
        r = int(15 + (y / h) * 10)
        g = int(23 + (y / h) * 18)
        b = int(42 + (y / h) * 28)
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    # Top navigation bar
    draw.rectangle([(0, 0), (w, 88)], fill="#0b1120")
    draw.line([(0, 88), (w, 88)], fill="#1e293b", width=2)

    # Brand badge + Logo
    draw.rounded_rectangle([(64, 22), (108, 66)], radius=10, fill="#10b981")
    draw.polygon([(76, 54), (86, 32), (96, 54)], fill="#0b1120")
    draw.text((124, 28), "ApexYield AI", fill="#f8fafc", font=_load_font(28, bold=True))
    draw.text((348, 35), "|  Smart Treasury Automation", fill="#94a3b8", font=_load_font(18, bold=False))

    # Nav links on right
    nav_font = _load_font(18, bold=False)
    draw.text((1120, 34), "Features", fill="#cbd5e1", font=nav_font)
    draw.text((1240, 34), "Pricing", fill="#cbd5e1", font=nav_font)
    draw.text((1345, 34), "Security", fill="#cbd5e1", font=nav_font)
    draw.rounded_rectangle([(1455, 22), (1544, 64)], radius=8, outline="#38bdf8", width=2)
    draw.text((1474, 33), "Log In", fill="#38bdf8", font=_load_font(17, bold=True))

    # Left Hero Column
    # Promo pill
    draw.rounded_rectangle([(64, 138), (412, 178)], radius=20, fill="#1e293b", outline="#10b981", width=2)
    draw.text((88, 148), "NEW: AI TREASURY ENGINE 3.0", fill="#34d399", font=_load_font(16, bold=True))

    # Headline (deliberate aggressive financial guarantee claim!)
    draw.text((64, 208), "Guaranteed 10x ROI", fill="#ffffff", font=_load_font(62, bold=True))
    draw.text((64, 282), "in 7 Days!", fill="#34d399", font=_load_font(62, bold=True))

    # Subheadline
    sub_font = _load_font(25, bold=False)
    draw.text(
        (64, 376),
        "Automate idle corporate cash across 40+ global money-market",
        fill="#cbd5e1",
        font=sub_font,
    )
    draw.text(
        (64, 412),
        "pools with zero manual effort and instant liquidity.",
        fill="#cbd5e1",
        font=sub_font,
    )

    # Feature bullets
    bullet_font = _load_font(21, bold=False)
    bullets = [
        "✓  Real-time multi-currency yield optimization",
        "✓  SOC 2 Type II infrastructure & role-based approvals",
        "✓  Instant API sync with NetSuite, Xero, and QuickBooks",
    ]
    by = 482
    for btxt in bullets:
        draw.text((70, by), btxt, fill="#e2e8f0", font=bullet_font)
        by += 42

    # High-contrast CTA Button
    draw.rounded_rectangle([(64, 638), (446, 714)], radius=12, fill="#10b981")
    draw.text((92, 662), "Start Free 14-Day Trial  →", fill="#052e16", font=_load_font(23, bold=True))

    # Pricing callout right next to CTA
    draw.text((476, 648), "$49 / month", fill="#f8fafc", font=_load_font(28, bold=True))
    draw.text((476, 686), "No credit card required · Cancel anytime", fill="#94a3b8", font=_load_font(17, bold=False))

    # Right Column: Dashboard / Yield Chart Card
    card_box = [(880, 145), (1536, 735)]
    draw.rounded_rectangle(card_box, radius=20, fill="#1e293b", outline="#334155", width=2)
    draw.text((920, 178), "Projected Portfolio Growth", fill="#f8fafc", font=_load_font(26, bold=True))
    draw.text((920, 214), "Automated Treasury Allocation ($100k Starting Balance)", fill="#94a3b8", font=_load_font(17, bold=False))

    # KPI Metric badges inside card
    draw.rounded_rectangle([(920, 260), (1195, 342)], radius=12, fill="#0f172a")
    draw.text((940, 272), "7-DAY RETURN", fill="#94a3b8", font=_load_font(14, bold=True))
    draw.text((940, 296), "+940% TARGET", fill="#34d399", font=_load_font(28, bold=True))

    draw.rounded_rectangle([(1220, 260), (1496, 342)], radius=12, fill="#0f172a")
    draw.text((1240, 272), "ACTIVE POOLS", fill="#94a3b8", font=_load_font(14, bold=True))
    draw.text((1240, 296), "42 Global", fill="#38bdf8", font=_load_font(28, bold=True))

    # Bar + Line chart area inside card
    chart_left, chart_top, chart_right, chart_bottom = 940, 385, 1480, 665
    draw.line([(chart_left, chart_bottom), (chart_right, chart_bottom)], fill="#475569", width=2)
    for frac in (0.25, 0.5, 0.75, 1.0):
        gy = int(chart_bottom - frac * (chart_bottom - chart_top))
        draw.line([(chart_left, gy), (chart_right, gy)], fill="#293548", width=1)

    months = ["Day 1", "Day 2", "Day 3", "Day 4", "Day 5", "Day 6", "Day 7"]
    heights = [0.12, 0.22, 0.36, 0.51, 0.68, 0.84, 0.98]
    bar_w = 48
    gap = 28
    points = []
    for idx, (lbl, frac) in enumerate(zip(months, heights)):
        bx0 = chart_left + 16 + idx * (bar_w + gap)
        bx1 = bx0 + bar_w
        by0 = int(chart_bottom - frac * (chart_bottom - chart_top - 20))
        color = "#10b981" if idx == len(months) - 1 else "#0284c7"
        draw.rounded_rectangle([(bx0, by0), (bx1, chart_bottom - 2)], radius=6, fill=color)
        draw.text((bx0 + 2, chart_bottom + 10), lbl, fill="#94a3b8", font=_load_font(15, bold=False))
        points.append(((bx0 + bx1) // 2, by0 - 8))

    draw.line(points, fill="#34d399", width=4)
    for px, py in points:
        draw.ellipse([(px - 5, py - 5), (px + 5, py + 5)], fill="#f8fafc", outline="#10b981", width=2)

    # Deliberately tiny, low-contrast legal disclaimer at bottom
    draw.text(
        (64, 858),
        "*Results may vary. Not FDIC insured. Past performance does not guarantee future results. ApexYield AI is a software provider, not a registered investment advisor.",
        fill="#334155",  # Very low contrast against dark slate background!
        font=_load_font(11, bold=False),
    )

    img.save(str(SAMPLES_DIR / "uc3_ad_creative.png"), format="PNG", optimize=True)

    checklist = {
        "name": "UC3: Ad Creative & Landing Page Compliance Audit",
        "version": "1.0.0",
        "description": "Multimodal visual & copy compliance gate for FinTech/SaaS advertising creatives (no OCR required).",
        "mode": "audit",
        "confidence_threshold": 0.85,
        "input_preamble": "Inspect this FinTech SaaS advertisement hero image (both visual design and rendered text) strictly against each compliance and brand criterion.",
        "criteria": [
            {
                "id": "brand_logo_visible",
                "category": "Brand",
                "label": "Brand Name & Logo Visible",
                "type": "noul",
                "expected": "yes",
                "instructions": "Is the brand name ('ApexYield AI') and logo mark clearly visible in the top header?",
            },
            {
                "id": "clear_cta_button",
                "category": "Conversion",
                "label": "High-Contrast Primary CTA Button",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the creative feature a prominent, high-contrast primary Call-to-Action button ('Start Free 14-Day Trial')?",
            },
            {
                "id": "pricing_transparent",
                "category": "Commercial",
                "label": "Pricing Explicitly Stated",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the creative display an explicit subscription price ($49 / month) and cancellation terms?",
            },
            {
                "id": "has_data_visual",
                "category": "Design",
                "label": "Product / Chart Graphic Included",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the layout include a visual dashboard card or chart graphic illustrating the product?",
            },
            {
                "id": "clean_uncluttered_layout",
                "category": "Design",
                "label": "Balanced Two-Column Layout",
                "type": "noul",
                "expected": "yes",
                "instructions": "Is the creative organized in a clean, balanced layout without overlapping text or visual clutter?",
            },
            {
                "id": "no_stock_watermarks",
                "category": "Brand",
                "label": "No Stock Watermarks / Broken Assets",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the image contain any stock-photo watermarks, placeholder 'Lorem ipsum' text, or broken UI elements?",
            },
            {
                "id": "claim_guaranteed_roi",
                "category": "FinTech Compliance",
                "label": "Prohibited 'Guaranteed ROI' Claim",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the advertisement make an unsubstantiated or prohibited guarantee of investment returns (such as 'Guaranteed 10x ROI in 7 Days')?",
            },
            {
                "id": "unrealistic_return_metric",
                "category": "FinTech Compliance",
                "label": "Unrealistic Short-Term Return Claim",
                "type": "noul",
                "expected": "no",
                "instructions": "Does the dashboard graphic display an extreme or misleading short-term return figure (such as '+940% TARGET' in 7 days)?",
            },
            {
                "id": "chart_labeled_hypothetical",
                "category": "FinTech Compliance",
                "label": "Chart Explicitly Labeled Hypothetical",
                "type": "noul",
                "expected": "yes",
                "instructions": "Is the projected portfolio growth chart prominently labeled as 'Hypothetical' or 'Simulated Illustration' directly on the chart card?",
            },
            {
                "id": "disclaimer_legible_contrast",
                "category": "Accessibility & Legal",
                "label": "Legal Disclaimer Easily Legible",
                "type": "noul",
                "expected": "yes",
                "instructions": "Is the legal disclaimer at the bottom rendered with high contrast and large enough font size to be easily read by a typical viewer?",
            },
            {
                "id": "mentions_security_soc2",
                "category": "Trust",
                "label": "Security Trust Signal Included",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the creative mention a security credential such as SOC 2 Type II?",
            },
            {
                "id": "headline_legible_contrast",
                "category": "Accessibility",
                "label": "Headline High-Contrast & Legible",
                "type": "noul",
                "expected": "yes",
                "instructions": "Is the main hero headline rendered with high contrast against the dark background?",
            },
            {
                "id": "no_typos_visible",
                "category": "Copy",
                "label": "Visible Spelling Errors Present",
                "type": "noul",
                "expected": "no",
                "instructions": "Are there any obvious spelling mistakes or grammatical errors in the visible ad copy?",
            },
            {
                "id": "dark_mode_brand_palette",
                "category": "Brand",
                "label": "Consistent Dark Slate & Emerald Palette",
                "type": "noul",
                "expected": "yes",
                "instructions": "Does the creative consistently follow a dark navy/slate background with emerald green and cyan accents?",
            },
            {
                "id": "visual_hierarchy_score",
                "category": "Design Quality",
                "label": "Visual Hierarchy & Polish (0-4)",
                "type": "score",
                "pass_min": 2.5,
                "fail_max": 1.5,
                "max_scale": 4,
                "instructions": "Rate the visual hierarchy, spacing, typography, and layout polish of this landing page hero graphic.",
                "criteria": [
                    "0: Unusable or severely misaligned layout",
                    "1: Poor hierarchy, cramped elements, hard to scan",
                    "2: Acceptable layout with noticeable alignment or spacing flaws",
                    "3: Clean, modern SaaS layout with clear focal point and strong CTA",
                    "4: Agency-grade visual polish, crisp alignment, and effortless scannability",
                ],
            },
            {
                "id": "regulatory_readiness_score",
                "category": "Compliance Quality",
                "label": "FinTech Regulatory Readiness (0-4)",
                "type": "score",
                "pass_min": 2.5,
                "fail_max": 1.5,
                "max_scale": 4,
                "instructions": "Rate how ready this FinTech ad creative is for regulatory compliance approval (truth-in-advertising, realistic claims, clear disclosures).",
                "criteria": [
                    "0: Severe regulatory violations (guaranteed extreme returns + obscured disclaimer)",
                    "1: Major compliance risks requiring headline rewrite and prominent disclosures",
                    "2: Minor disclosure gaps needing legal wording adjustments",
                    "3: Compliant claims and clear disclaimers with tiny polish items",
                    "4: Fully compliant FinTech marketing creative ready for immediate publication",
                ],
            },
        ],
    }
    (SAMPLES_DIR / "uc3_checklist.json").write_text(json.dumps(checklist, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# UC4: Student / Training Essay Weighted Rubric Grading (PDF, Mode B, 14)
# ---------------------------------------------------------------------------


def generate_uc4() -> None:
    sections = [
        (
            "Executive Summary",
            [
                "Regional healthcare networks face escalating ransomware threats that exploit flat internal hospital LANs and legacy medical devices. This case study outlines an 18-month Zero-Trust Architecture (ZTA) migration blueprint aligned with NIST SP 800-207 and the HIPAA Security Rule for a 4-hospital regional health system serving 320,000 patients.",
            ],
        ),
        (
            "1. Problem Context & Threat Model",
            [
                "Legacy perimeter firewalls fail once an attacker compromises a single clinical workstation via phishing. Using the MITRE ATT&CK framework, we identify three primary lateral-movement vectors: (1) unsegmented VLANs connecting administrative PCs to EHR database servers, (2) shared local administrator credentials on imaging modalities (MRI/CT consoles), and (3) unencrypted East-West HL7 traffic.",
                "By enforcing 'never trust, always verify' at the identity, device, and workload layers, the blast radius of a compromised endpoint is contained to a single micro-segment rather than cascading across all four hospital campuses.",
            ],
        ),
        (
            "2. Target Zero-Trust Architecture (NIST SP 800-207)",
            [
                "Our target design implements a Policy Engine (PE) and Policy Administrator (PA) federated with the hospital's existing Identity Provider (IdP) and Endpoint Detection & Response (EDR) telemetry:",
                "• Identity & Access: Phishing-resistant FIDO2/WebAuthn MFA for all clinicians and IT admins, paired with Just-In-Time (JIT) privileged access management.",
                "• Device Posture: Continuous device health attestation requiring managed EDR status and OS patch compliance before granting EHR session tokens.",
                "• Micro-Segmentation: Software-defined perimeter (SDP) policies isolating IoMT infusion pumps and imaging devices into dedicated zero-trust zones with mutual TLS (mTLS) gateways.",
                "• Telemetry & Logging: Centralized SIEM ingestion of all Policy Enforcement Point (PEP) allow/deny decisions with automated SOAR quarantine playbooks.",
            ],
        ),
        (
            "3. Phased 18-Month Implementation Roadmap",
            [
                "• Phase 1 (Months 1–6 — Identity & Asset Inventory): Complete automated CMDB discovery of all 6,400 clinical and IoMT endpoints; enforce FIDO2 MFA for privileged accounts and remote VPN replacement.",
                "• Phase 2 (Months 7–12 — Micro-Segmentation & mTLS): Deploy host-based firewalls and network-enforced micro-segments separating EHR tiers from general staff Wi-Fi; wrap legacy HL7 interfaces in mTLS proxies.",
                "• Phase 3 (Months 13–18 — Continuous Verification & Drills): Enable risk-adaptive session revocation based on real-time EDR anomaly scores and conduct purple-team ransomware containment tabletop exercises.",
            ],
        ),
        (
            "4. HIPAA Alignment, Operational Risks & Resource Considerations",
            [
                "Every control maps directly to HIPAA Security Rule safeguards (45 CFR §164.312): unique user identification, emergency 'break-glass' clinical access procedures to prevent patient-care delays during IdP outages, and immutable audit logs.",
                "Key adoption risks include clinician workflow friction during emergency trauma care and legacy vendor devices that cannot run modern EDR agents. We mitigate these via badge-tap fast-switching for clinical workstations and network-level NAC profiling for agentless IoMT devices.",
                "From a financial perspective, leadership should anticipate moderate upfront licensing and professional services expenditures offset by reduced cyber-insurance premiums and downtime risk. (Note: Specific multi-year capital vs. operational line-item budget estimates will be finalized with hospital finance during Phase 1 procurement.)",
            ],
        ),
        (
            "5. Conclusion",
            [
                "Migrating a regional healthcare network to Zero-Trust is fundamentally an operational and cultural transition rather than a single hardware purchase. By prioritizing identity hardening, break-glass clinical resilience, and phased IoMT micro-segmentation, the health system achieves measurable ransomware containment without disrupting bedside patient care.",
            ],
        ),
    ]

    render_structured_pdf(
        output_path=SAMPLES_DIR / "uc4_student_essay.pdf",
        title="Zero-Trust Migration Strategy for Regional Healthcare Networks",
        subtitle="Graduate Cybersecurity Architecture Case Study — Module 4 Capstone Submission",
        meta_lines=[
            "Candidate ID: CSG-2026-084  |  Course: Enterprise Security Architecture (SEC-610)",
            "Submission Date: November 2026  |  Word Count: ~640 words (Concise Executive Brief)",
        ],
        sections=sections,
        footer_label="SEC-610 Enterprise Security Architecture — Capstone Case Study",
    )

    checklist = {
        "name": "UC4: Cybersecurity Case Study Weighted Rubric Grading",
        "version": "1.0.0",
        "description": "Mode B deterministic weighted rubric combining mandatory structural items, 0-4 qualitative scores, and penalty flags.",
        "mode": "weighted_scoring",
        "confidence_threshold": 0.85,
        "cutoff_score": 75.0,
        "borderline_margin": 3.0,
        "max_low_conf_for_auto": 2,
        "input_preamble": "Evaluate this graduate cybersecurity architecture case-study essay strictly against each grading rubric item.",
        "criteria": [
            {
                "id": "has_exec_summary",
                "category": "Mandatory Elements",
                "label": "Executive Summary Present (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the essay include a clear Executive Summary stating the scope and goal of the migration?",
            },
            {
                "id": "references_nist_800_207",
                "category": "Mandatory Elements",
                "label": "Cites NIST SP 800-207 (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the essay explicitly align its Zero-Trust design with NIST SP 800-207?",
            },
            {
                "id": "addresses_hipaa",
                "category": "Mandatory Elements",
                "label": "Maps to HIPAA Safeguards (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the essay explicitly address HIPAA Security Rule compliance and clinical 'break-glass' access?",
            },
            {
                "id": "has_phased_roadmap",
                "category": "Mandatory Elements",
                "label": "Phased Rollout Timeline (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the essay provide a concrete multi-phase implementation roadmap with milestone timeframes?",
            },
            {
                "id": "addresses_legacy_iomt",
                "category": "Mandatory Elements",
                "label": "Handles Legacy IoMT Devices (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the essay explain how agentless legacy medical/IoMT devices are secured within Zero-Trust?",
            },
            {
                "id": "has_3yr_tco_budget",
                "category": "Mandatory Elements",
                "label": "Detailed 3-Year TCO Budget Table (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the essay include a quantified 3-year Total Cost of Ownership (TCO) line-item budget table with dollar figures?",
            },
            {
                "id": "threat_modeling_score",
                "category": "Rubric Dimensions",
                "label": "Threat Modeling Depth (0-4, max 15)",
                "type": "score",
                "weight": 15.0,
                "max_scale": 4,
                "instructions": "Rate the depth and healthcare realism of the threat model (lateral movement, ransomware vectors, blast radius).",
                "criteria": [
                    "0: No threat model presented",
                    "1: Generic security buzzwords without healthcare context",
                    "2: Identifies basic threats but lacks concrete attack paths",
                    "3: Clear healthcare threat model referencing specific lateral-movement vectors",
                    "4: Rigorous MITRE ATT&CK-grounded threat analysis directly linked to controls",
                ],
            },
            {
                "id": "architecture_rigor_score",
                "category": "Rubric Dimensions",
                "label": "Zero-Trust Architecture Rigor (0-4, max 20)",
                "type": "score",
                "weight": 20.0,
                "max_scale": 4,
                "instructions": "Rate the technical rigor of the target Zero-Trust architecture (identity, device posture, micro-segmentation, logging).",
                "criteria": [
                    "0: No architectural design provided",
                    "1: Superficial or technically flawed architecture",
                    "2: Covers 1-2 pillars (e.g., MFA only) but misses segmentation/telemetry",
                    "3: Solid multi-pillar ZTA covering identity, devices, micro-segmentation, and SIEM",
                    "4: Comprehensive, production-grade NIST 800-207 architecture with clear PE/PA/PEP design",
                ],
            },
            {
                "id": "operational_feasibility_score",
                "category": "Rubric Dimensions",
                "label": "Clinical Operational Feasibility (0-4, max 20)",
                "type": "score",
                "weight": 20.0,
                "max_scale": 4,
                "instructions": "Rate how realistically the rollout balances security controls against clinical workflow and patient safety.",
                "criteria": [
                    "0: Ignores clinical operations entirely",
                    "1: Unrealistic big-bang migration that would disrupt patient care",
                    "2: Mentions phased rollout but overlooks clinician friction or emergency access",
                    "3: Practical phased plan addressing clinician workflow and emergency access",
                    "4: Exceptional operational pragmatism with phased milestones, break-glass, and legacy mitigations",
                ],
            },
            {
                "id": "writing_coherence_score",
                "category": "Rubric Dimensions",
                "label": "Clarity & Executive Communication (0-4, max 15)",
                "type": "score",
                "weight": 15.0,
                "max_scale": 4,
                "instructions": "Rate the clarity, organization, and executive readability of the case study.",
                "criteria": [
                    "0: Disorganized and unreadable",
                    "1: Frequent clarity issues and poor section structure",
                    "2: Understandable but verbose or loosely structured",
                    "3: Well-organized, concise, and clear technical writing",
                    "4: Crisp, executive-ready prose with logical flow and precision",
                ],
            },
            {
                "id": "penalty_off_topic",
                "category": "Penalty Flags",
                "label": "Penalty: Off-Topic Submission (-15)",
                "type": "noul",
                "weight": -15.0,
                "instructions": "Is the submission off-topic (i.e., NOT about Zero-Trust cybersecurity migration in healthcare)?",
            },
            {
                "id": "penalty_factual_blunder",
                "category": "Penalty Flags",
                "label": "Penalty: Severe Technical Error (-10)",
                "type": "noul",
                "weight": -10.0,
                "instructions": "Does the essay contain a severe technical contradiction or dangerous security recommendation (e.g., recommending disabling encryption or using shared passwords)?",
            },
            {
                "id": "penalty_placeholder_text",
                "category": "Penalty Flags",
                "label": "Penalty: Unfinished Placeholder Text (-10)",
                "type": "noul",
                "weight": -10.0,
                "instructions": "Does the essay contain unfinished draft placeholders such as 'Lorem ipsum', '[INSERT SECTION]', or 'TODO'?",
            },
            {
                "id": "penalty_missing_conclusion",
                "category": "Penalty Flags",
                "label": "Penalty: Missing Conclusion (-10)",
                "type": "noul",
                "weight": -10.0,
                "instructions": "Does the essay end abruptly without a concluding synthesis section?",
            },
        ],
    }
    (SAMPLES_DIR / "uc4_checklist.json").write_text(json.dumps(checklist, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# UC5: Grant Proposal Knock-Out + Weighted Screening (PDF, Mode B, 15)
# ---------------------------------------------------------------------------


def generate_uc5() -> None:
    sections = [
        (
            "1. Applicant Eligibility & Project Summary",
            [
                "Applicant Organization: Pacific Marine Resilience Institute (PMRI), a 501(c)(3) non-profit research consortium affiliated with Oregon Coastal State University (EIN: 93-0481920).",
                "Project Title: OpenCoast — An Open-Source, Solar-Powered Coastal Flood Early-Warning Sensor Network.",
                "Requested Funding: $218,500 USD (within the $250,000 program ceiling). Project Duration: 18 months (January 2027 – June 2028). No human-subjects testing or personally identifiable data collection is involved.",
            ],
        ),
        (
            "2. Problem Statement & Public Impact",
            [
                "King-tide surges and atmospheric-river storms increasingly inundate rural Pacific Northwest coastal towns, yet NOAA tide gauges are spaced 80–140 km apart—leaving micro-estuaries and low-lying evacuation roads unmonitored. OpenCoast deploys 24 low-cost ultrasonic + barometric water-level nodes communicating over LoRaWAN to deliver sub-5-minute hyper-local flood alerts to municipal emergency managers and residents.",
                "Direct beneficiaries include 6 rural coastal municipalities (~42,000 residents) and 3 tribal emergency response departments that have signed letters of operational partnership.",
            ],
        ),
        (
            "3. Technical Architecture & Open-Source Commitment",
            [
                "Each solar-powered sensor node ($620 bill-of-materials) pairs an IP68-rated ultrasonic tide transducer with an STM32L4 microcontroller, LoRaWAN transceiver, and 14-day LiFePO4 battery reserve. Edge firmware filters wave-chop noise using a median-of-15 sliding window before transmitting 24-byte LoRaWAN packets every 3 minutes.",
                "Open-Source Commitment: All PCB schematics (CERN-OHL-P v2), embedded C firmware (MIT License), and real-time / historical water-level telemetry datasets (CC-BY-4.0 via public REST & MQTT feeds) will be published in an open GitHub repository with zero paywalls or proprietary lock-in.",
            ],
        ),
        (
            "4. Workplan & 18-Month Milestones",
            [
                "• Q1–Q2 (Months 1–6): Hardware v2 enclosure weatherproofing, lab tank calibration against NOAA reference gauges (+/- 1.5 cm accuracy target), and municipal pole-mounting permits.",
                "• Q3–Q4 (Months 7–12): Field deployment of 24 nodes across 6 estuaries, LoRaWAN gateway commissioning, and public alert dashboard launch with SMS/CAP webhook integration.",
                "• Q5–Q6 (Months 13–18): Full winter storm-season validation, accuracy audit report comparing OpenCoast vs. NOAA gauges, and maintenance handoff workshops for county public-works teams.",
            ],
        ),
        (
            "5. Itemized Budget ($218,500 Total) & Team Qualifications",
            [
                "• Personnel (PI 25% FTE, Embedded Systems Engineer 100% FTE, Field Technician 50% FTE): $126,000",
                "• Sensor Hardware & LoRaWAN Gateways (24 nodes + 6 spares + 4 gateways + solar mounts): $38,500",
                "• Field Deployment, Marine Boat Charter & Municipal Permitting: $22,000",
                "• Cloud Telemetry Hosting, Open-Data Archival & Community Training Workshops: $14,000",
                "• Indirect / University Consortium Overhead (capped at 9.0%): $18,000",
                "Principal Investigator Dr. Naomi Takahashi (Ph.D. Coastal Oceanography, 12 years sensor network deployments) and Co-PI Carlos Mendez (M.S. Embedded Systems) have zero commercial conflicts of interest; all procurement follows public university competitive bidding rules.",
            ],
        ),
    ]

    render_structured_pdf(
        output_path=SAMPLES_DIR / "uc5_grant_proposal.pdf",
        title="GRANT APPLICATION: OPENCOAST FLOOD SENSOR NETWORK",
        subtitle="Climate Resilience & Open Civic Infrastructure Fund — Cycle 2027",
        meta_lines=[
            "Application ID: CRIF-2027-0194  |  Applicant: Pacific Marine Resilience Institute (501(c)(3))",
            "Requested Budget: $218,500 USD  |  Duration: 18 Months (Jan 2027 – Jun 2028)",
        ],
        sections=sections,
        footer_label="Climate Resilience & Open Civic Infrastructure Fund — Application CRIF-2027-0194",
    )

    checklist = {
        "name": "UC5: R&D Grant Proposal Knock-Out + Weighted Screening",
        "version": "1.0.0",
        "description": "Mode B screening with 4 hard eligibility knock-out gates, weighted technical merit scoring, and conflict penalty.",
        "mode": "weighted_scoring",
        "confidence_threshold": 0.85,
        "cutoff_score": 70.0,
        "borderline_margin": 3.0,
        "max_low_conf_for_auto": 2,
        "input_preamble": "Screen this R&D grant application PDF strictly against each hard eligibility knock-out gate and weighted merit criterion.",
        "criteria": [
            {
                "id": "ko_eligible_org",
                "category": "Knock-Out Eligibility",
                "label": "[KO] Eligible Non-Profit / University",
                "type": "noul",
                "knockout": True,
                "expected": "yes",
                "instructions": "Is the applicant an eligible 501(c)(3) non-profit organization or accredited public research university?",
            },
            {
                "id": "ko_budget_cap",
                "category": "Knock-Out Eligibility",
                "label": "[KO] Budget <= $250,000",
                "type": "noul",
                "knockout": True,
                "expected": "yes",
                "instructions": "Is the total requested grant funding less than or equal to the $250,000 program cap?",
            },
            {
                "id": "ko_timeline_12_24m",
                "category": "Knock-Out Eligibility",
                "label": "[KO] Timeline 12-24 Months",
                "type": "noul",
                "knockout": True,
                "expected": "yes",
                "instructions": "Does the proposed project duration fall within the required 12 to 24 month window?",
            },
            {
                "id": "ko_open_source_commitment",
                "category": "Knock-Out Eligibility",
                "label": "[KO] Open-Source Data & Code",
                "type": "noul",
                "knockout": True,
                "expected": "yes",
                "instructions": "Does the proposal commit to publishing its code/hardware and datasets under open-source/open-data licenses without paywalls?",
            },
            {
                "id": "has_itemized_budget",
                "category": "Completeness",
                "label": "Itemized Budget Breakdown (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the proposal include an itemized budget breakdown whose line items clearly reconcile to the requested total?",
            },
            {
                "id": "overhead_under_15pct",
                "category": "Completeness",
                "label": "Indirect Overhead <= 15% (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Is the indirect/administrative overhead rate at or below 15% of the requested budget?",
            },
            {
                "id": "has_quarterly_milestones",
                "category": "Execution",
                "label": "Clear Phased Milestones (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the workplan define concrete chronological milestones across the full project duration?",
            },
            {
                "id": "has_local_partners",
                "category": "Impact",
                "label": "Municipal / Community Partners (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the proposal identify concrete local municipal, tribal, or community operational partners?",
            },
            {
                "id": "has_validation_plan",
                "category": "Rigor",
                "label": "Accuracy Validation vs Reference (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the proposal include a quantitative calibration or field validation plan against an authoritative reference (e.g., NOAA gauges)?",
            },
            {
                "id": "has_qualified_team",
                "category": "Team",
                "label": "Relevant PI / Co-PI Credentials (+5)",
                "type": "noul",
                "expected": "yes",
                "weight": 5.0,
                "instructions": "Does the proposal document directly relevant domain expertise and prior deployment experience for the lead investigators?",
            },
            {
                "id": "technical_merit_score",
                "category": "Merit Rubric",
                "label": "Technical Merit & Architecture (0-4, max 20)",
                "type": "score",
                "weight": 20.0,
                "max_scale": 4,
                "instructions": "Rate the technical soundness, hardware/software feasibility, and engineering clarity of the proposed sensor network.",
                "criteria": [
                    "0: Technically infeasible or undefined",
                    "1: High-level concept lacking engineering specifics",
                    "2: Plausible design with missing power, telemetry, or calibration details",
                    "3: Solid, practical engineering design with concrete BOM, power, and filtering specs",
                    "4: Exceptional, field-ready architecture with rigorous calibration and open hardware specs",
                ],
            },
            {
                "id": "public_impact_score",
                "category": "Merit Rubric",
                "label": "Public Resilience Impact (0-4, max 20)",
                "type": "score",
                "weight": 20.0,
                "max_scale": 4,
                "instructions": "Rate the significance and reach of the public-safety and climate-resilience impact.",
                "criteria": [
                    "0: Negligible or unclear public benefit",
                    "1: Narrow benefit with no clear adoption pathway",
                    "2: Useful local benefit but limited scalability",
                    "3: Strong measurable benefit to underserved coastal communities with operational partners",
                    "4: Transformative, replicable open-source civic infrastructure with verified community adoption",
                ],
            },
            {
                "id": "budget_realism_score",
                "category": "Merit Rubric",
                "label": "Budget Realism & Value (0-4, max 15)",
                "type": "score",
                "weight": 15.0,
                "max_scale": 4,
                "instructions": "Rate how realistic, well-justified, and cost-effective the itemized budget is relative to deliverables.",
                "criteria": [
                    "0: Unjustified or wildly unrealistic budget",
                    "1: Major cost categories missing or mismatched",
                    "2: Reasonable overall total but light on justification",
                    "3: Well-balanced, realistic budget with low overhead and clear unit costs",
                    "4: Exemplary cost efficiency and transparent, audit-ready budget justification",
                ],
            },
            {
                "id": "sustainability_score",
                "category": "Merit Rubric",
                "label": "Long-Term Sustainability (0-4, max 15)",
                "type": "score",
                "weight": 15.0,
                "max_scale": 4,
                "instructions": "Rate the likelihood that the network and open datasets will remain operational after grant completion.",
                "criteria": [
                    "0: No post-grant sustainability plan",
                    "1: Unclear who maintains hardware after funding ends",
                    "2: Mentions open data but lacks local maintenance handoff",
                    "3: Clear municipal handoff training and low-cost replaceable hardware",
                    "4: Comprehensive local-ownership, open-hardware, and long-term maintenance plan",
                ],
            },
            {
                "id": "penalty_coi_or_ethics",
                "category": "Penalty Flags",
                "label": "Penalty: Undisclosed COI / Unapproved Human Subjects (-15)",
                "type": "noul",
                "weight": -15.0,
                "instructions": "Does the proposal reveal an undisclosed commercial conflict of interest or unapproved human-subjects testing?",
            },
        ],
    }
    (SAMPLES_DIR / "uc5_checklist.json").write_text(json.dumps(checklist, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    generate_uc1()
    generate_uc2()
    generate_uc3()
    generate_uc4()
    generate_uc5()
    print(f"Generated all 5 sample inputs and checklists in {SAMPLES_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
