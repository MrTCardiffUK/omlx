# Hindsight Reflect deadlines and new-fact visibility on Gemma 4 26B oQ2h

27 December 2026 · Phase 11 · [Memory watchlist](documented-memory-problems-to-monitor.md)

**One global LLM slot completed all three long Reflect calls. The deployed two-slot configuration timed out on all three.** Keeping the 60 s provider timeout, one slot left at least 49 s of the 120 s caller budget unused on each call. The cost was slower access to new writes. Through the probe scheduled 105 s after each submission, Hermes found two of nine new facts with one slot and five with two. After the background jobs finished, both returned all nine.

For foreground reliability, the candidate is `HINDSIGHT_API_LLM_MAX_CONCURRENT=1` with no change to the Reflect timeout. The carryover between bursts makes freshness the main remaining risk. Production is unchanged.

## Matched test

We verified the deployed settings and changed only `HINDSIGHT_API_LLM_MAX_CONCURRENT` in the isolated comparison. A used two slots and B used one. Both kept `HINDSIGHT_API_REFLECT_LLM_TIMEOUT=60`, a 120 s explicit Hermes Reflect deadline and a 90 s explicit Recall deadline. The provider clock starts after acquiring a permit. The caller clock includes permit waits, retrieval, other model calls and retries.

We ran A then B on the M1 Max MacBook (64 GiB) with a fresh private server, home and cache per run. We used the [Phase 10 environment](hindsight-oq2h-sustained-089-20261227.md) with downstream oMLX 0.8.9, eight scheduler slots, Gemma 4 26B oQ2h for all LLM roles, thinking off and the prefill guard off. Decision, embedding and reranking used hs-decide-1-flash, hs-embed-1 and hs-rerank-1 with RRF. The host watchdog remained active. The M2 Ultra did not participate.

The isolated NAS containers ran the installed Hermes plugin and Hindsight against the private MacBook listener over a mutually authenticated relay. Each run restored the same synthetic database (SHA-256 prefix `3ba36af05de5038b`) after a clean shutdown and checked all three seed operation IDs. We used an empty synthetic additional bank and no production data. We warmed Recall and Reflect before the timed workload.

### Three bursts per setting

- Each burst started 90 s after the previous one. At 0, 20 and 40 s within each burst we submitted separate asynchronous Retain calls with unique router names and five-digit serial numbers.
- At 2 s we started a high-budget Reflect request for three seeded facts plus a 36-entry synthetic migration ledger. At 8 s we checked the three seeded facts using explicit Recall. The schedule continued even when earlier requests remained in flight.
- The plugin used its default observation-only Recall filter, mid budget, a 0.25 reranker floor and 2,048 tokens split across the two banks. A completed Retain operation alone cannot establish visibility through this path.
- We asked for each router by name without giving its serial number. A match required the name and exact serial number on the same returned line. We checked all nine before writes and after drain. The main client queried each fact at 5, 15, …, 105 s after submission. A second isolated plugin client extended the second and third bursts at 10 s intervals from 115 s of age through workload second 325. We added these later checks during A after seeing the first visibility delay, before the first extended check was due, and repeated them in B.
- Worker timestamps come from Hindsight operations. Queue samples were about one second apart and exclude batch parents. Worker retries and provider retries are separate. After scheduled calls ended, we required six quiet polls and checked the bank for outstanding work.

## Foreground deadlines

| Burst | A · Hermes elapsed | A · first token, original attempt | B · Hermes elapsed | B · first token | B · answer at relay | B · generation (tokens/s) |
|---|---:|---:|---:|---:|---:|---:|
| 1 | Timeout at 120 s | 11.84 s | 70.36 s | 8.29 s | 37.48 s | 44.78 |
| 2 | Timeout at 120 s | 12.60 s | 58.44 s | 9.38 s | 38.69 s | 44.63 |
| 3 | Timeout at 120 s | 13.67 s | 60.08 s | 7.49 s | 36.87 s | 44.54 |

B averaged 62.96 s end to end. The provider received each final answer within 39 s. The rest of the caller time includes retrieval, permit waits, other LLM calls and transport. Time to first internal token starts at scheduler executor submission and includes prefill. The B answers generated 1,306 to 1,308 tokens. Each contained the three seeded facts and all 36 requested destination port numbers. The check does not establish that every number was assigned to the correct service. All six short foreground Recall checks across A and B returned the seeded facts in 0.10 to 0.16 s.

### Where the baseline lost time

In A the three initial answer requests reached the scheduler within 0.16 s of executor submission. Their first internal tokens arrived after 11.84, 12.60 and 13.67 s. All three were still generating at the 60 s provider deadline. The relay recorded a disconnect at 59.99 s each time. Hindsight logged three attempt timeouts. The same three payload digests reappeared on their retries. Those retries ran for another 36.49, 12.28 and 28.43 s respectively before the Hermes caller disconnected at 120 s.

The six relay cancellations are **three failed user calls**, each with two attempts. The relay uses 499 to label a client disconnect. All six scheduler aborts cleared within 69 ms of the abort request. The other 429 requests returned 200. The cancelled generations had no final usage counters, so a completed-answer throughput comparison would be misleading.

## How long until a new fact could be recalled?

All times are seconds. Retain measures worker creation to completion. Each visibility pair gives the **last unsuccessful query start → first successful response**, relative to the actual plugin write invocation. These are observations of what the caller could retrieve. The exact indexing time is unknown.

| Write | Scheduled time | A Retain | B Retain | A visibility | B visibility |
|---|---:|---:|---:|---:|---:|
| 1 | 0 | 29.30 | 14.37 | 65.00 → 75.20 | 25.00 → 35.22 |
| 2 | 20 | 24.04 | 62.54 | 65.00 → 75.33 | 85.00 → 95.83 |
| 3 | 40 | 45.63 | 56.27 | 95.00 → 105.30 | 105.00 → 351.80 † |
| 4 | 90 | 15.15 | 69.61 | 85.00 → 95.24 | 165.26 → 175.44 |
| 5 | 110 | 44.31 | 71.67 | 95.00 → 105.94 | 175.00 → 185.27 |
| 6 | 130 | 66.25 | 141.37 | 115.00 → 126.48 | 195.00 → 262.14 † |
| 7 | 180 | 52.46 | 25.34 | 105.00 → 115.20 | 125.00 → 135.30 |
| 8 | 200 | 73.76 | 122.31 | 115.00 → 125.40 | 125.00 → 192.35 † |
| 9 | 220 | 93.45 | 76.37 | 105.00 → 128.93 † | 105.00 → 172.46 † |

† First observed on the final check after the queue cleared. The gap between checks can be large. For example, B's third fact could have appeared at any point between the miss at 105 s and the hit at 352 s. Comparing the common 105 s probe schedule avoids treating those late checks as exact visibility times.

Both runs had nine negative controls, 138 scheduled probes and nine successful post-drain queries. No observed match disappeared in later probes. The input digests and probe schedules matched. The largest start deviation for the main write, Reflect and Recall calls was 3 ms. For visibility probes it was 1.49 s in A and 0.80 s in B. The 105 s checks all returned by 106 s.

## Backlog and recovery

| Measure | A · two slots | B · one slot |
|---|---:|---:|
| Median Retain | 45.63 s | 69.61 s |
| Longest Retain | 93.45 s | 141.37 s |
| Longest Retain wait before processing | 53.77 s | 96.37 s |
| Unfinished Retains at 90, 180 and 270 s, excluding arrivals at the boundary | 0, 1, 2 | 1, 2, 3 |
| Peak unfinished jobs including Consolidation | 5 | 5 |
| Peak waiting jobs | 3 | 3 |
| Longest job wait before processing | 298.17 s | 290.00 s |
| Last Retain from start | 313.46 s | 322.32 s |
| Last worker from start | 342.24 s | 386.30 s |
| Last worker after final submission | 122.24 s | 166.30 s |

The pending Retain count grew across the three bursts in both runs. After submissions stopped, all 18 Retains and five Consolidation jobs completed without worker retries or failures. The longest wait in each run was a second Consolidation row that finished within 0.04 s of starting. Hindsight coalesces pending consolidation work per bank. That wait does not measure GPU time.

We used the operations endpoint for completion. In B the final bank summary repeated an earlier sample of one pending operation and four items pending consolidation. The installed Hindsight API caches this summary for 60 s by default. We did not force a refresh before shutdown. The operation records, six quiet polls and nine final matches support a drained job queue. We could not independently confirm a zero count for unconsolidated items in B.

## MacBook memory and model residency

| Measure (GiB) | A · two slots | B · one slot |
|---|---:|---:|
| Peak sampled process footprint | 16.77 | 16.75 |
| Peak sampled MLX active | 13.43 | 13.12 |
| Final idle process footprint | 12.26 | 12.28 |
| Final idle MLX active | 10.75 | 10.75 |
| Minimum available host memory | 28.75 | 27.67 |

Process and MLX samples were approximately 50 ms apart, including warm-up and ending before shutdown. Both runs ended with an empty MLX pool at measurement precision, flat swap use and all four models still resident. Neither showed memory rejection, eviction, server errors or Metal command queue failures. Thinking was disabled on all 63 chat calls. All 440 relay requests in B returned 200.

The largest recorded per-step forecast error in B followed a 73-token sample. At 951 tokens oMLX predicted 42.455 GiB of transient growth against 0.676 GiB of tracked growth, with zero reclaim debt. A's largest overestimate was 10.874 GiB versus 1.284 GiB with 0.583 GiB of debt. These deltas are different from whole-process peaks. Only six of 362 recorded forwards had nonzero reclaim debt. The guard was off, so the forecasts did not drive admission. This evidence supports keeping [#4501](prefill-reclaim-4501-089-20261226.md) and the proposed 300 s wait in #6848 separate from this timeout problem. A wait of that length would exceed the caller's entire budget.

## Decision and limits

A single Hindsight slot prevented the observed timeout sequence under this load without changing oMLX or lengthening the deadline. The difference is consistent with contention during inference. It does not identify a particular Metal protection mechanism as the cause. Keep the two-Mac arrangement. If foreground completion takes priority, use B as the candidate for a monitored trial, subject to approval. Track oldest unfinished Retain, time to first successful Recall and caller timeouts together. If recent-write visibility is critical, compare B with two slots and the longer provider deadline from Phase 10 under the same visibility workload before selecting a setting.

This was one run per setting, in fixed order, with three deliberately long answers and frequent probes. The workflow used explicit plugin tools. It omitted real bank contents, automatic prefetch, conversational sessions and mental model refresh. Live retrieval changed the final provider prompts as observations became available. Three finite bursts cannot establish steady-state throughput, a production failure rate or long-term memory growth.

Only downstream documentation changed. The isolated services, synthetic databases, certificates, temporary settings, model links and caches were removed. No production setting or serving source changed.
