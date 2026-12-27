# Sustained Hindsight writes and foreground Gemma 4 26B oQ2h requests

27 December 2026 · Phase 10 · [Memory watchlist](documented-memory-problems-to-monitor.md)

**One global Hindsight LLM slot gave faster foreground answers in all six matched comparisons.** Mean Hermes Reflect time fell from 69.68 s with two slots and a longer provider timeout to 54.05 s with one slot and the existing timeout. Both candidates avoided timeouts and retries. Median Retain completion time across 12 writes per setting rose from 25.70 s to 61.20 s. After the last submission, background work took an average of 109.41 s to clear with one slot versus 67.69 s with two.

## Reproduction

We compared the two candidates from [Phase 9](hindsight-oq2h-deadlines-089-20261227.md). B sets `HINDSIGHT_API_LLM_MAX_CONCURRENT=1` and leaves `HINDSIGHT_API_REFLECT_LLM_TIMEOUT=60`. C keeps two global slots and sets the Reflect attempt timeout to 120 s. The deployed two-slot, 60 s combination was the Phase 9 baseline. We did not repeat it under this new load.

- We created a synthetic bank through the installed Hermes plugin, waited for Retain and Consolidation to complete and stopped the isolated embedded PostgreSQL instance cleanly. All four trials restored the same archive (SHA-256 prefix `8666c56d285d0f0a`). We checked the digest before each restore and the three original completed operation IDs before warm-up.
- The order was C1, B1, B2, C2. This reverses the order in the second comparison. Each run started fresh copies of Hindsight 1.4.1, the Hermes plugin with client 1.3.3 and downstream oMLX 0.8.9 (`e9ceb1d67d1f85db55610fab549e8e522b4dc5ca`). The NAS containers shared a private network namespace with no external interface. A local socket and mutually authenticated relay connected them to the dedicated test listener on the M1 Max MacBook with 64 GiB. No production database or Hermes home was mounted.
- The MacBook used a private home and fresh 24 GB cache. All LLM roles used Gemma-4-26B-A4B-it-oQ2h-fp16. Thinking and the prefill guard were off, with eight oMLX scheduler slots. Helpers were hs-decide-1-flash, hs-embed-1 and hs-rerank-1 with RRF configured. The host watchdog from Phase 9 monitored memory pressure, available memory, swap, disk, production RSS and established production connections. Only one test server ran at a time.
- We kept the two Hindsight worker slots, one permit each for Retain, Consolidation and refresh, two allowed retries, a 300 s general LLM attempt timeout and a 16,384-token Reflect context. Temperatures were 0.1 for Retain, 0 for Consolidation and 0.9 for Reflect answers. The plugin used a high Reflect budget and mid Recall budget with 2,048 tokens and a 0.25 reranker floor. Explicit Hermes Recall had 90 s, and explicit Reflect had 120 s. Hindsight's provider timeout starts after permit acquisition. The caller also pays for queueing, decisions, retrieval, any retries and delivery.

## Workload and measures

After warm-up Recall and Reflect, we issued six asynchronous writes at 0, 25, 50, 75, 100 and 125 s. One explicit Recall check followed each write by 8 s. Three foreground Reflect calls started at 2, 70 and 138 s. They asked for the same three seeded facts and a migration report covering 36, 18 and 36 distinct service entries respectively. Arrivals followed a fixed clock, independent of previous responses. The final pair of short reads ran after the jobs drained.

Elapsed times run from each plugin tool invocation through return or error. A write acknowledgement only confirms acceptance. Worker completion uses Hindsight timestamps relative to the first scheduled write. We excluded batch parent rows to avoid double counting. We sampled queue depth approximately once per second. Waiting jobs exclude those already processing. Job age includes processing. The drain check required six consecutive quiet polls after all client calls ended. We report the last actual job completion separately from that check.

We checked reads for the synthetic port, depot and approver. The longer answers were also checked for the presence of each requested destination port number. Those checks cannot establish that each port was paired with the right service or that every statement was correct.

## Foreground results

Times are seconds at the Hermes plugin. We scheduled three Reflect calls during background processing. The last column is the slowest of the six mixed Recall checks.

| Run | Reflect 1 | Reflect 2 | Reflect 3 | Mean Reflect | Max Recall |
|---|---:|---:|---:|---:|---:|
| C1 | 76.86 | 61.55 | 70.35 | 69.59 | 0.99 |
| B1 | 69.61 | 35.02 | 57.03 | 53.89 | 0.61 |
| B2 | 69.40 | 34.84 | 58.41 | 54.22 | 0.68 |
| C2 | 77.13 | 62.08 | 70.09 | 69.77 | 0.88 |

All 12 foreground Reflect calls and 24 mixed Recall checks returned the three seeded facts. Reflect answers contained all 360 requested port numbers across the four runs. Every scheduled write was accepted.

For the six foreground answers per setting, mean prompt lengths were 8,147 tokens for B and 8,121 for C. Both averaged 3,503 cached tokens. Mean output lengths were within one token of each other. Mean time to first token at oMLX was 7.4 s for B and 11.5 s for C. This includes time before prefill. Mean generation rates were 44.9 and 25.8 tokens/s respectively. The final answer request at the relay averaged 32.17 s for B and 54.33 s for C. The first C answer took 66.04 s and 66.16 s in the two runs, both longer than the previous 60 s provider budget.

## Background results

Retain latency runs from job creation to completion in Hindsight. The last Retain and last worker completion are seconds from workload start. Drain time runs from the last scheduled write at 125 s until the final worker completes. Peak depth includes processing jobs and excludes batch parents.

| Run | Median Retain | Max Retain | Last Retain | Last worker | Drain | Peak depth | Peak waiting |
|---|---:|---:|---:|---:|---:|---:|---:|
| C1 | 25.42 | 32.66 | 150.21 | 194.05 | 69.05 | 4 | 2 |
| B1 | 61.13 | 87.40 | 212.41 | 232.98 | 107.98 | 5 | 3 |
| B2 | 61.28 | 88.14 | 213.15 | 235.83 | 110.83 | 5 | 3 |
| C2 | 26.45 | 31.74 | 152.16 | 191.32 | 66.32 | 4 | 2 |

### Queue over time

Unfinished worker rows at the nearest one-second sample. Hindsight deduplicates pending consolidation work by bank in submit_async_consolidation. A single long-running job can cover facts from several writes.

| Run | 30 s | 60 s | 90 s | 120 s | 150 s | 180 s | 210 s | Longest wait to start | Oldest job at completion |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C1 | 2 | 3 | 3 | 3 | 3 | 2 | 0 | 146.76 s | 162.33 s |
| B1 | 2 | 3 | 4 | 5 | 4 | 3 | 3 | 148.64 s | 217.22 s |
| B2 | 2 | 3 | 4 | 5 | 4 | 3 | 3 | 151.70 s | 220.08 s |
| C2 | 2 | 3 | 3 | 3 | 3 | 2 | 0 | 144.61 s | 159.54 s |

All 24 Retain and eight Consolidation jobs finished without worker retries. The longest waits in the table were for Consolidation. The longest Retain wait before processing was 45.81 s with one slot and 7.67 s with two. These timings include scheduling and permit contention across the workflow. They do not measure GPU time or the exact moment a new fact became searchable.

## MacBook memory and residency

We sampled the isolated process footprint and MLX counters about every 50 ms from startup through the last idle check, excluding shutdown. Maxima can occur at different times. The final idle sample was taken at least six seconds after the client finished.

| Run | Peak footprint (GiB) | Peak MLX active (GiB) | Idle footprint (GiB) | Idle MLX active (GiB) | Min available host memory (GiB) |
|---|---:|---:|---:|---:|---:|
| C1 | 16.61 | 13.27 | 12.27 | 10.75 | 28.45 |
| B1 | 15.64 | 13.04 | 12.24 | 10.75 | 28.42 |
| B2 | 15.99 | 12.95 | 12.29 | 10.75 | 28.55 |
| C2 | 16.26 | 13.39 | 12.28 | 10.75 | 28.31 |

Each model loaded once and stayed resident through the final check. The idle MLX pool returned to zero at measurement precision. Swap use stayed flat. We saw no memory rejection, eviction, Metal command queue failure, request cancellation or server error. All 422 relay requests returned HTTP 200, including startup and warm-up. These comprised 94 chat calls with thinking off, 152 embeddings, 104 System One calls and 72 reranks.

**The prefill estimator still overshot.** In C1 a 70-token observation scaled to a 954-token step predicted 30.84 GiB of growth. The tracker recorded 0.675 GiB of growth. These are per-step values, distinct from the sampled process peaks above. Only 11 of 522 observed forwards had any reclaim debt, and the largest overestimate in each run had zero. The disabled guard made no admission decisions from those estimates. This test gives no reason to attribute the foreground delays to [#4501](prefill-reclaim-4501-089-20261226.md) or to add the proposed 300 s wait in #6848. That wait alone could exceed the full Hermes deadline.

## Interpretation

A one-slot limit moves more waiting ahead of the provider clock. In both one-slot runs, about 31 s of the first foreground call elapsed outside the final answer request. That interval includes retrieval, other calls, queueing and transport. The answer itself completed in about 38 s. Hindsight starts the attempt timer only after permits are acquired. The full call took about 69 s, which fits the plugin deadline even with a 60 s provider limit.

The extended provider timeout let the two-slot server finish slow overlapping work. It does not reserve time for the rest of the Hermes operation. A provider call allowed to run for 120 s can outlive the caller. The shorter background queue also has a user-visible benefit when newly written material needs to become searchable.

The runs used the same seed and client inputs. Live retrieval changed as the background writes completed, and generated lengths varied. These are two matched comparisons under a particular offered load. The sample cannot establish a production failure rate or a sustainable arrival rate. No real bank, session page, mental model refresh, automatic prefetch, conversational agent or M2 Ultra inference participated. Long-term memory growth remains untested.

## Decision

Keep the two-Mac split. For foreground responsiveness, the leading candidate is one global Hindsight slot with the existing 60 s Reflect attempt limit. The longest observed Retain took 88.14 s, so workloads that rely on immediate recall of new writes may prefer two slots. Before rollout, test how soon a newly submitted synthetic fact can be recalled correctly and whether the oldest queued write keeps getting older across repeated bursts. Compare against the deployed two-slot, 60 s setting under that same load.

Only downstream documentation changed. The test services stopped and the synthetic databases, temporary credentials, model links and caches were removed. Production configuration and serving code were unchanged.
