# Hour-long prefill comparison on downstream oMLX 0.8.9

27 December 2026 · M2 Ultra, 64 GiB, macOS 27.2 · [Phase 4 and candidate diff](inkling-prefill-two-tier-089-20261227.md) · [Memory watchlist](documented-memory-problems-to-monitor.md)

**Keep the split deployment.** The two-tier candidate saved 184 seconds of active work and kept Gemma through every 8,610-token target. It still evicted Gemma nine times at the live limit. At the tighter historical limit it also evicted the interactive model seven times. Across both conditions interactive p95 first output rose from 3.79 to 8.06 seconds, exceeding the 10% regression limit. All 720 timed requests succeeded.

## What changed

A was the unchanged native Python 3.12 contention build from downstream tree `24b1523ca39d250311593e483298c327452a725f`. T used the same build with the [Phase 4 scheduler and regression diff](inkling-prefill-two-tier-089-20261227.md#validation-and-limitations), SHA-256 `4ed83ebc87b0863dfec95b6c432d1de4057ce6943d5c785a52a6a1ec1747c94e`. We checked forward application on A and reverse application on T. T considers 1,024 tokens before requesting idle eviction on a wider over-budget step. It can consider 512 below the soft watermark. The predictor, guard and eviction path for requests at or below 1,024 are unchanged. Neither build included #4501 or #6848.

This phase added measurements around engine loads and unloads in a private harness. Only documentation was committed. [Phase 4](inkling-prefill-two-tier-089-20261227.md) covers the separate five-model deployed-tree control, focused tests and remaining suite failures. This experiment exercised **two-model co-residency** with synthetic traffic on the Ultra. It did not exercise the applications, measure answer quality or access Hindsight memories.

## Residency and cost

Each build completed 30 cycles at the live safe target and 30 at the lower of that target and 32.190 GiB. Each eviction was followed by a measured reload. An eviction-free cycle had no unload at any point, including during the two overlapping requests.

| Measurement | A live | T live | A capped | T capped |
|---|---:|---:|---:|---:|
| Both loaded after seed and target | 30 | 30 | 0 | 30 |
| Both loaded after follow-up audit | 0 | 21 | 0 | 22 |
| Eviction-free cycles | 0 | 21 | 0 | 16 |
| Gemma evictions | 30 | 9 | 60 | 8 |
| Inkling evictions | 0 | 0 | 0 | 7 |
| Total reload time (s) | 86.32 | 27.71 | 172.07 | 57.36 |
| Active cycle time summed (s) | 1,195.11 | 1,129.46 | 1,308.88 | 1,190.79 |
| Interactive first output p50 / p95 (s) | 2.20 / 3.80 | 2.20 / 3.82 | 1.35 / 3.79 | 1.36 / 9.18 |
| Interactive completion p95 (s) | 7.35 | 7.37 | 7.51 | 11.71 |
| Gemma consolidation gap p95 (s) | 0.481 | 0.428 | 0.382 | 2.181 |

A lost Gemma on the first capped target and on the seed in the other 29 capped cycles. It also lost Gemma during every audit. T lost Gemma on 17 audits. One capped T cycle lost each model once. Both models were back at every post-pair and post-verification check, which alone would conceal the interruptions.

Across 60 cycles T reduced evictions from 90 to 24 and cumulative reload time from 258.38 to 85.07 s. Median Gemma reload took 2.87 s on A and 2.93 s on T. Median Inkling reload took 4.25 s on T. Unloads took 38.22 and 10.32 s in total. Active time fell from 2,504.00 to 2,320.25 s (7.3%), with T faster in 52 of 60 pairs. These times include loading and count overlap once. Reloads can overlap other work, so their difference cannot be treated as an additive saving.

The final 128-token Gemma probe accounted for 196.68 s on A and 82.71 s on T. It forced Gemma back into use immediately after every audit. Workloads that rarely reuse an evicted model may see much less benefit.

## Interactive experience

| Across all cycles, seconds | A p50 | A p95 | A max | T p50 | T p95 | T max |
|---|---:|---:|---:|---:|---:|---:|
| Inkling first output | 1.843 | 3.792 | 3.854 | 2.196 | 8.058 | 9.224 |
| Inkling completion | 6.249 | 7.448 | 7.805 | 6.402 | 11.409 | 11.838 |
| Inkling longest output gap | 0.271 | 0.310 | 0.321 | 0.275 | 0.302 | 0.309 |
| Gemma consolidation first output | 2.711 | 4.549 | 4.628 | 1.519 | 2.067 | 2.261 |
| Gemma consolidation longest gap | 0.312 | 0.461 | 0.538 | 0.300 | 2.164 | 2.294 |
| Gemma verification first output | 3.199 | 3.421 | 3.435 | 0.381 | 4.391 | 4.558 |

All 120 pairs overlapped on the client for at least 3.46 s. Gemma produced at least two further output events while Inkling waited for first output in every pair. Inkling started responding before Gemma's last output in every pair. This establishes stream progress without assuming simultaneous Metal execution.

The seven capped Inkling reloads account for all seven T waits above five seconds (cycles 2, 18, 38, 42, 56, 57 and 59). In cycle 18 Inkling took 9.224 s to respond against 3.753 s on A. Gemma had a 2.294 s gap. For the other 53 matched pairs, interactive p95 was 3.792 s on A and 3.821 s on T. This retrospective split helps locate the regression. The full workload determines the decision.

| Request | A median prefill / generation (tokens/s) | T median prefill / generation (tokens/s) |
|---|---:|---:|
| Inkling seed | 996 / 62.7 | 998 / 60.9 |
| Inkling target | 979 / 65.4 | 965 / 64.1 |
| Gemma consolidation | 1,183 / 53.1 | 1,087 / 52.4 |
| Inkling interactive | 564 / 29.0 | 516 / 29.2 |
| Inkling audit | 919 / 64.3 | 951 / 64.7 |
| Gemma verification | 400 / 63.6 | 349 / 77.8 |

## What triggered eviction

- **Original target.** On the first 8,610-token request at KV position 4,096, the requested 2,048 tokens projected 33.487 GiB on A and 33.553 GiB on T against 32.190 GiB. A evicted Gemma, then ran 2,048 tokens with 7.186 GiB forecast and 4.865 GiB tracker growth. T kept Gemma, submitted 1,024 with 3.577 GiB forecast and measured 2.907 GiB growth. A and T saw 3.602 and 1.958 GiB of MLX active rise respectively. The widths and residency differ.
- **Inkling evicted by Gemma.** In all seven cases, Gemma's last eligible measurement came from a 121-token step in the preceding short verification. Growth there was 0.588–0.593 GiB. Six of those verifications had just reloaded Gemma. The next consolidation requested 1,017 or 1,024 tokens. The forecast was 6.448–6.528 GiB, above the available headroom. T preserves eviction at those widths. After eviction the same width grew by 1.176–1.188 GiB. That measurement cannot establish the peak with Inkling retained. Other capped cycles also had a 121-token sample, typically near 0.407 GiB, and kept Inkling.
- **Gemma evicted by Inkling.** Fifteen of 17 losses, including all nine live cases, followed a 101-token step. In all 17 the 1,024-token bound failed and usage was above the soft watermark, so T never tested 512 at that decision. In cycle 14 the live target was 35.459 GiB, current usage 26.909 GiB and the 1,024-token bound 10.523 GiB. Usage was 0.118 GiB above the watermark. After eviction a 1,024-token forward grew by 2.494 GiB.
- **When sizing succeeded.** Of 253 first-tier checks, 209 passed. T checked 512 on 26 of the 44 misses. All 26 passed and submitted 512. For all 235 successful checks, growth of the following submitted forward stayed below its own forecast, including after boundary adjustments. This does not erase the [28 GiB counterexample](inkling-prefill-two-tier-089-20261227.md#tighter-pressure-and-guard-boundaries).
- **Reclaim.** No eviction consultation carried generic reclaim. One T forward carried 7.95 MiB against a 4.306 GiB forecast. There were 166 / 25 consultations and 136 / 25 logged pauses on A / T. These are distinct from completed unloads. The [matched #4501 result](prefill-reclaim-4501-089-20261226.md) stands. The traces support investigating width effects ([#4057](https://github.com/jundot/omlx/issues/4057)) separately from reclaim accumulation ([#4417](https://github.com/jundot/omlx/issues/4417) and [#5223](https://github.com/jundot/omlx/issues/5223)).

## Memory and stability

| GiB unless stated | A | T |
|---|---:|---:|
| First 2,048-token seed forecast / tracker growth | 0.122 / 5.065 | 0.122 / 5.021 |
| First seed step projected total / sampled physical peak | 25.533 / 30.436 | 26.359 / 31.262 |
| First seed step MLX active rise | 4.155 | 4.155 |
| Peak sampled physical footprint | 32.457 | 32.234 |
| Peak sampled MLX active / pool, independently | 29.084 / 8.746 | 29.381 / 15.155 |
| Median drop from cycle peak footprint to 5 s idle | 4.543 | 4.947 |
| Median footprint at 5 s idle, first / last ten | 26.833 / 27.357 | 26.041 / 26.550 |
| Median active at 5 s idle, first / last ten | 24.469 / 24.514 | 24.443 / 24.455 |
| Footprint after 25 s idle, cycles 10 through 60 | 27.089, 27.243, 27.292, 27.291, 27.343, 27.335 | 26.179, 26.225, 26.435, 26.291, 27.083, 26.355 |
| Minimum host available | 19.026 | 18.940 |

The largest observed MLX pool at any 5 s or 25 s idle check was 16 bytes. Swap stayed at 0.114 GiB and the system pressure reading stayed normal. Both builds added about half a GiB of median idle footprint from the first to last windows. Idle active memory moved much less. Evictions reset engine state, and an hour with reloads cannot settle [#5539](https://github.com/jundot/omlx/issues/5539). The cold forecast remains low on both builds.

Physical footprint was sampled every 15–16 ms on average and may miss short peaks. The scheduler sizes against its own usage estimate. Tracker growth includes attributable pool memory and differs from both physical footprint and MLX active rise. Process-wide readings under overlap cannot assign every allocation to a model.

## Method and checks

A ran first for 3,601.68 s and T second for 3,600.01 s. Each used a fresh private home, offline weights, authenticated loopback, empty 16 GB SSD cache, safe guard, context priority, MTP and Inkling thinking, without pinning or idle TTL. A separate pilot and two warmups per arm are excluded. The same Mac ran both arms sequentially. There was no order reversal in this phase.

Each minute started a synthetic cycle. Five capped, ten live and five capped cycles repeated three times. The live target varied from 35.184 to 41.895 GiB on A and 35.031 to 40.583 GiB on T. The harness only lowered the sizing and backpressure target in capped cycles. Seven pairs of successive live target reads differed on T, with the forecast fitting both readings each time. The live memory histories were not identical.

1. Send Inkling-2-Mini-oQ4e-mtp a 2,958-token seed, wait for its asynchronous cache store and send the 8,610-token target with 2,884 common tokens. Both builds restored 2,048 tokens on every target.
2. Stream a synthetic 1,024- or 2,048-token service consolidation through Gemma-4-26B-A4B-it-oQ2h-fp16. Start an Inkling stream 0, 150 or 300 ms after first Gemma output, rotating 512, 2,048, 1,024 and 256 input tokens.
3. After both finish, send an Inkling audit rotating 17,090, 5,784, 8,610 and 2,958 tokens, then a 128-token Gemma verification. Measure idle residency after 5 s and extend to 25 s every tenth cycle. Pace the remainder without dropping work.

Temperature was zero. Output caps in request order were 128, 256, 384, 128, 256 and 64. All 60 token-plan hashes matched across builds. Request-level input counts, cache counts and completion lengths matched, totalling 1,368,150 input and 67,140 generated tokens per build. Active time spans cycle start through verification status, excluding scheduled idle. Client first output includes reloads and counts content or reasoning. Gaps are between such stream events. Rates use server usage, p50 is the median and p95 uses nearest rank.

Both builds returned 360/360 HTTP 200 with complete streams, zero timeouts, guard rejections, logged server errors or observed hangs. All 1,199 / 1,402 recorded sizing returns had the guard enabled. All 92 / 26 instrumented queue registrations shared one nonzero Metal queue within each process. Keep monitoring [#4224](https://github.com/jundot/omlx/issues/4224). All test servers shut down and temporary weight copies, links, settings and SSD caches were removed. Production was unchanged. No paid services or upstream writes were used.

## Next decision

Keep the MacBook on Hindsight and the Ultra on interactive inference. Hold T. First isolate the 121-token verification followed by a 1,017- or 1,024-token consolidation with Gemma warm versus freshly reloaded. Include a no-verification control, keep the safe guard and capture the next forecast, actual peak, residency and foreground wait. Check the 101-token Inkling case and the cold underestimate separately before changing any bound. Retain the tight-pressure controls from Phase 4.

No admission rejection occurred to justify [#6848](https://github.com/jundot/omlx/pull/6848). Its proposed 300 s wait can consume the nominal Hindsight LLM timeout. Cross-model admission [#1970](https://github.com/jundot/omlx/issues/1970) remains a separate question. The seven foreground delays began with Inkling being unloaded before the interactive request arrived.
