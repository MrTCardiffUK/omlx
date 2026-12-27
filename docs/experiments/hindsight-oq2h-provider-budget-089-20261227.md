# Hindsight concurrency, Reflect timeouts and new-fact visibility on Gemma 4 26B oQ2h

27 December 2026 · Phase 12 · [Memory watchlist](documented-memory-problems-to-monitor.md)

**Both candidates completed three long Reflect calls on the first attempt.** One slot (B) returned every answer faster, averaging 62.90 s versus 84.97 s. Two slots with a longer provider timeout (C) made recent writes available sooner. Through the probe scheduled at 105 s, Hermes found eight of nine facts with C and two with B.

For the goal of reducing contention on Gemma and keeping foreground requests within the caller deadline, B remains the preferred trial. Set `HINDSIGHT_API_LLM_MAX_CONCURRENT=1` and keep `HINDSIGHT_API_REFLECT_LLM_TIMEOUT=60` if approved. If prompt access to new writes takes priority, C is a viable alternative. Its longer deadline allowed slower generations to complete while leaving less caller time in reserve. No deployment occurred.

## Design

We repeated the [Phase 11 synthetic workload](hindsight-oq2h-visibility-089-20261227.md) on two candidate configurations. Both use the 120 s Hermes caller deadline. Hindsight starts the provider timer after acquiring a permit. A caller also waits for permits, decisions, retrieval and delivery, so setting both clocks to 120 s leaves no guaranteed margin.

| Configuration | Hindsight global LLM slots | Reflect provider attempt | Hermes Reflect | Hermes explicit Recall |
|---|---:|---:|---:|---:|
| C · tested first | 2 | 120 s | 120 s | 90 s |
| B · tested second | 1 | 60 s | 120 s | 90 s |

The deployed two-slot, 60 s configuration (A) was verified from settings. Its [three Phase 11 timeouts](hindsight-oq2h-visibility-089-20261227.md#where-the-baseline-lost-time) are historical context. We did not repeat A in this comparison.

- We used the installed Hermes plugin and Hindsight in isolated NAS containers. Each trial restored the same clean synthetic bank snapshot (SHA-256 prefix `f715a5f207073e3d`) and verified all three completed seed operations. The additional bank was empty. The containers could only reach model inference through a private relay with mutual TLS.
- Each run started a fresh downstream oMLX 0.8.9 process and cache on the 64 GiB M1 Max MacBook with eight scheduler slots, thinking off, prefill guard off and a separate host watchdog. Gemma 4 26B oQ2h served all LLM roles. Helpers were hs-decide-1-flash, hs-embed-1 and hs-rerank-1 with RRF. The M2 Ultra was outside the test.
- After warm-up we offered three bursts 90 s apart. Each burst submitted three asynchronous writes at offsets 0, 20 and 40 s, one high-budget Reflect call at 2 s and one explicit Recall at 8 s. Each Reflect asked for three seeded facts and a migration report covering 36 services. Calls followed a fixed schedule independent of responses.
- We used the plugin's observation-only Recall, mid budget, 2,048 tokens split between banks and a 0.25 reranker floor. Each router query omitted the answer. We required the name and exact serial number on one returned line. We queried before writing, then at 5, 15, …, 105 s after each submission. A second plugin client continued the same cadence for bursts two and three up to workload second 325. We repeated all nine queries after the queue cleared.
- We sampled operations about once per second and excluded batch parents. After six quiet polls and the final reads, we requested fresh bank statistics with `refresh=true` to bypass the cache that complicated Phase 11.

## Foreground results

| Measure | B · 1 slot, 60 s | C · 2 slots, 120 s |
|---|---:|---:|
| Reflect by burst (s) | 70.32 / 57.45 / 60.92 | 78.10 / 86.30 / 90.50 |
| Mean Reflect at Hermes | 62.90 s | 84.97 s |
| Smallest caller margin | 49.68 s | 29.50 s |
| Mean time outside the final answer request | 25.03 s | 18.27 s |
| Mean final answer request | 37.87 s | 66.70 s |
| Mean time to first internal token | 8.44 s | 12.33 s |
| Mean reported prompt rate | 607.79 tok/s | 404.33 tok/s |
| Mean generation rate | 44.64 tok/s | 24.20 tok/s |
| Mean prompt tokens | 8606.00 | 8487.33 |
| Mean output tokens | 1312.67 | 1314.00 |
| Slowest explicit Recall | 1.24 s | 1.37 s |

Both candidates completed all three busy Reflect calls without retries. The six answers contained the three seeded facts and all 36 requested destination port numbers per response. This check does not verify each number's service assignment. The short explicit Recall checks returned the three seeded facts throughout.

B completed the final answer requests in 37.90, 38.66 and 37.05 s. C took 67.14, 65.37 and 67.58 s. **Every C answer exceeded the deployed 60 s provider budget.** With C, the slowest call used 90.50 s of the 120 s caller budget. Its final answer took 67.58 s, leaving about 97 s of caller time when that request began. The 120 s provider limit cannot guarantee delivery if the answer takes longer than that remaining time.

The means use the three busy answers for each configuration. Outside time includes permit waits, other calls, retrieval and transport. First token time starts at executor submission. Rates come from oMLX usage counters. Retrieval changed with write progress, so the final provider prompts differed despite identical client inputs.

## Worker queue and new-fact visibility

| Measure | B · 1 slot, 60 s | C · 2 slots, 120 s |
|---|---:|---:|
| Median Retain duration | 68.68 s | 29.40 s |
| Longest Retain duration | 137.95 s | 56.51 s |
| Longest Retain wait before processing | 75.97 s | 15.50 s |
| Unfinished Retains at 90, 180 and 270 s | 1 / 2 / 2 | 1 / 1 / 0 |
| Peak unfinished jobs | 5 | 4 |
| Peak waiting jobs | 3 | 2 |
| Last Retain from start | 316.60 s | 266.40 s |
| Last worker after final submission | 148.78 s | 98.97 s |
| Facts found through the 105 s probe | 2 of 9 | 8 of 9 |

Retain duration runs from worker job creation to completion. Unfinished Retains at burst boundaries exclude new arrivals at that boundary. Peak job counts include Consolidation. C cleared the queue 49.81 s sooner after the last submission. Hindsight coalesces pending Consolidation work by bank. The longest waits in both trials were for Consolidation jobs that ran for at most 0.03 s once started.

Each visibility pair below shows the last unsuccessful query start and first successful response in seconds relative to the plugin write invocation. Retain and visibility measure different events. The default plugin searches consolidated observations, and a completed Retain does not guarantee that a particular fact will appear.

| Write | Submit (s) | B · Retain | C · Retain | B · miss → hit | C · miss → hit |
|---|---:|---:|---:|---:|---:|
| 1 | 0 | 14.14 | 29.40 | 25.00 → 35.33 | 65.00 → 75.20 |
| 2 | 20 | 61.83 | 24.03 | 85.00 → 96.04 | 65.00 → 77.59 |
| 3 | 40 | 54.56 | 51.30 | 105.00 → 334.67 † | 85.00 → 95.20 |
| 4 | 90 | 68.68 | 23.08 | 165.36 → 175.42 | 75.00 → 85.32 |
| 5 | 110 | 70.73 | 35.49 | 165.00 → 175.27 | 85.00 → 95.97 |
| 6 | 130 | 137.95 | 56.51 | 195.00 → 245.03 † | 115.00 → 125.60 |
| 7 | 180 | 25.97 | 29.11 | 125.00 → 135.31 | 95.00 → 105.57 |
| 8 | 200 | 92.91 | 28.88 | 125.00 → 175.27 † | 95.00 → 105.75 |
| 9 | 220 | 96.59 | 46.39 | 105.00 → 155.39 † | 95.00 → 105.27 |

† The first observed hit was at the post-drain check. The intervening gap is unobserved. For example, B's third fact was missing at 105 s and present at 334.67 s. It could have appeared at any point between those checks.

We verified the same input digest as Phase 11 (`89846adf17eec4cc`) and matched the full probe schedules. The main calls started within 2 ms of schedule. The greatest probe start deviation was 1.10 s for B and 0.58 s for C. Each trial had nine negative controls, 138 timed probes and nine successful final checks. The probes due at 105 s all returned by 106.48 s. No observed match disappeared later.

All 18 Retain and five Consolidation jobs completed without worker retries or failures. The refreshed summaries each showed 10 documents, 30 observations and zero pending or failed operations or consolidations. This confirms completion in these two runs. It cannot retroactively verify the cached Phase 11 summary.

## MacBook memory and model residency

| Measure | B · 1 slot, 60 s | C · 2 slots, 120 s |
|---|---:|---:|
| Peak process footprint | 16.32 | 16.63 |
| Peak MLX active | 12.97 | 13.26 |
| Idle process footprint | 12.23 | 12.31 |
| Idle MLX active | 10.75 | 10.75 |
| Minimum available host memory | 28.25 | 28.71 |

Values are GiB sampled roughly every 50 ms for process and MLX counters and every second for host availability. Both runs ended with all four models resident, an empty MLX pool to measurement precision, normal host pressure and unchanged swap use. No eviction, memory rejection, scheduler abort, server error or Metal command queue failure was observed. All 871 relay requests returned HTTP 200, including warm-up and startup. Thinking was off for all 59 chat requests.

The largest per-step overestimate in B followed a 73-token sample. For the next 951 tokens oMLX predicted 29.627 GiB of growth and tracked 0.970 GiB. In C a 1,000-token step after 384 tokens was priced at 6.074 GiB versus 1.387 GiB of tracked growth. These are step deltas, separate from the sampled process peaks above. Both examples had zero reclaim debt. Debt was nonzero on five of 335 measured forwards.

## Limits and implications

This compares two complete configurations. Both concurrency and the provider deadline differ. There was one run per setting in fixed order and three deliberately long answers per run. Frequent probes add work. We did not use live memories, conversational session history, automatic prefetch or mental model refresh. The results cannot estimate production timeout rates, sustained queue capacity or long-duration memory growth.

The first tokens appeared promptly relative to the provider deadline, and all models stayed resident. The evidence supports addressing concurrency and deadlines for this workload. It does not isolate a specific Metal protection mechanism. The prefill forecast errors deserve separate work. The disabled guard could not act on them here. Neither [#4501](prefill-reclaim-4501-089-20261226.md) nor the 300 s wait proposed in #6848 was needed for this result.

Only downstream documentation changed. Temporary containers, databases, credentials, model links and caches were removed. Production serving code and settings were left alone.
