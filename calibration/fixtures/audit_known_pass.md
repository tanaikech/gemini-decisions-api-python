# Technical Release Note: Deterministic Log Compaction Engine v2.4

## 1. Objective & Summary
The objective of this release is to reduce write-amplification and tail latency in our open-source append-only log compaction engine. Across a 10-million-record benchmark workload, v2.4 lowers p99 compaction latency from 48.2 ms to 19.6 ms (a 59.3% reduction) and reduces disk write amplification from 3.4x to 1.8x with zero data loss.

## 2. Reproducible Benchmark Environment
- **Hardware**: 8-core x86_64 CPU (3.2 GHz), 32 GB RAM, NVMe SSD
- **Operating System**: Ubuntu 24.04 LTS (Linux kernel 6.8)
- **Runtime**: Python 3.12.4, SQLite 3.45.1, deterministic PRNG seed `42`
- **License**: Apache-2.0 (public repository, no proprietary dependencies)

## 3. Reproduction Steps
Run the following commands from the repository root to reproduce the reported numbers:

```bash
git clone https://example.org/open-bench/log-compactor.git
cd log-compactor
git checkout v2.4.0
python3 -m bench.run_compaction --records 10000000 --seed 42 --output results/v2_4_metrics.json
```

## 4. Verification Summary
| Metric | v2.3 Baseline | v2.4 Release | Delta |
| :--- | ---: | ---: | ---: |
| p50 Latency (ms) | 12.1 | 7.4 | -38.8% |
| p99 Latency (ms) | 48.2 | 19.6 | -59.3% |
| Write Amplification | 3.4x | 1.8x | -47.1% |
| Checksum Mismatches | 0 | 0 | 0 |

All unit, integration, and crash-recovery tests pass without warnings. This release note is finalized and cleared for public distribution.
