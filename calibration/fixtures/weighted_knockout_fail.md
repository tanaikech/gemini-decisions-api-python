# R&D Grant Proposal: Proprietary High-Frequency Market-Making Engine

## 1. Applicant & Eligibility
- **Submitting Organization**: Vertex Quantitative Trading LLC (Privately Held For-Profit Commercial Corporation — NOT a non-profit university or public research institute)
- **Lead Engineer**: Marcus Vance, Head of Proprietary Systems
- **Intellectual Property & Licensing Policy**: All software, algorithms, and datasets developed under this project will remain strictly proprietary closed-source trade secrets owned exclusively by Vertex Quantitative Trading LLC. No source code or artifacts will be released under an open-source license.
- **Conflict of Interest Disclosure**: Standard corporate ownership disclosure attached; no external third-party conflicts declared.

## 2. Quantitative Methodology & Validation Plan
We will build a deterministic ultra-low-latency order-book simulation and microsecond execution scheduler validated against 5 years of historical tick data.
- **Baselines**: Benchmarked against standard FIFO queue estimators and TWAP execution schedules.
- **Evaluation Metrics**: p99.9 tick-to-trade latency (microseconds), fill-rate accuracy, and realized slippage (basis points).

## 3. Itemized Budget & 12-Month Milestone Timeline
| Budget Category | Allocation (USD) | Justification |
| :--- | ---: | :--- |
| Systems Engineers (2.0 FTE) | $90,000 | Kernel-bypass networking & simulation core |
| Historical Market Data Licensing | $25,000 | Multi-exchange tick replay archive |
| FPGA Testbed Hardware | $15,000 | Deterministic latency benchmarking |
| **Total Requested** | **$130,000** | |

- **Months 1–4**: Tick replay engine and baseline calibration.
- **Months 5–8**: Scheduler optimization and latency profiling.
- **Months 9–12**: Production shadow-mode validation and final internal delivery.
