# Adaptive Cache-Coherence Prefetching for Multi-Region Edge Workers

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

When a write invalidates key $x$ at version $v$, the origin broadcasts a 64-byte invalidation digest. Receiving PoPs invalidate $x$ immediately and schedule speculative background prefetches only if $P(\text{access}(y \mid x)) \ge \tau$ (default $\tau = 0.65$) and local prefetch budget remains below 5% of egress quota.

```python
def should_prefetch(prob_next: float, budget_ratio: float, tau: float = 0.65) -> bool:
    """Deterministic prefetch admission gate for edge PoPs."""
    if budget_ratio >= 0.05:
        return False
    return prob_next >= tau
```

### 2.1 Consistency Guarantee

CoPrefetch provides monotonic-read consistency per client session by pinning a minimum version vector `min_ver` in the client cookie. Under bursty workloads, the system achieves nearly zero tail latency overhead compared to passive invalidation, though exact p99.9 bounds under simultaneous multi-region network partitions remain dependent on operator retry policies.

## 3. Experimental Methodology & Reproducibility

All experiments were executed on 12 cloud VMs (4 vCPU, 16 GB RAM, Ubuntu 24.04 LTS, Linux kernel 6.8) connected via emulated WAN latencies (18 ms–165 ms RTT using `tc netem`).

- **Dataset:** 48,000,000 anonymized read/write trace events sampled from a synthetic Zipfian ($\alpha = 1.08$) and replay workload.
- **Reproducibility:** Full simulator source code, `tc netem` profiles, random seed (`SEED=202611`), and plotting scripts are archived at `https://github.com/example-lab/coprefetch-eval` under the MIT license.
- **Baselines:** (1) Passive TTL (60s), (2) Broadcast Invalidation without prefetch, and (3) CoPrefetch ($\tau = 0.65$).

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
