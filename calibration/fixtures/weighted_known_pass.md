# R&D Grant Proposal: Open-Source Coastal Flood Forecasting Toolkit

## 1. Applicant & Eligibility
- **Submitting Organization**: Pacific Institute of Marine Sciences (Accredited Non-Profit Public Research University)
- **Principal Investigator**: Dr. Hannah Sato, Department of Earth Systems Engineering
- **Open-Source Commitment**: All source code, trained model weights, preprocessing scripts, and benchmark datasets produced under this grant will be released publicly under the MIT License and CC-BY-4.0.
- **Conflict of Interest Disclosure**: All investigators have submitted signed institutional conflict-of-interest forms and declare zero financial or commercial conflicts of interest.

## 2. Quantitative Methodology & Validation Plan
We will develop a hybrid physics-informed shallow-water neural surrogate for 72-hour coastal storm-surge forecasting across 120 tide-gauge stations.
- **Baselines**: Comparison against operational ADCIRC hydrodynamic hindcasts and standard persistence baselines over 2015–2024 historical cyclone events.
- **Evaluation Metrics**: Root Mean Square Error (RMSE in cm), Nash-Sutcliffe Efficiency (NSE), 95th-percentile peak surge error, and wall-clock inference speedup on single-GPU hardware.
- **Reproducibility**: Deterministic container images, versioned data splits, and automated CI regression benchmarks.

## 3. Itemized Budget & 12-Month Milestone Timeline
| Budget Category | Allocation (USD) | Justification |
| :--- | ---: | :--- |
| Postdoctoral Researcher (1.0 FTE) | $72,000 | Core model development & hindcast validation |
| Graduate Research Assistant (0.5 FTE) | $34,000 | Tide-gauge data curation & open-source packaging |
| Cloud GPU Compute Allocation | $18,000 | Multi-decade hindcast training & ablation runs |
| Open-Access Publication & Archiving | $6,000 | Peer-reviewed journal fees & DOI data archiving |
| **Total Requested** | **$130,000** | |

- **Months 1–3**: Tide-gauge dataset harmonization and ADCIRC baseline reproduction.
- **Months 4–7**: Surrogate model training, physics-residual ablation, and cross-validation.
- **Months 8–10**: Out-of-sample cyclone hindcast evaluation across all 120 stations.
- **Months 11–12**: MIT-licensed software release, documentation, and final report.
