# Aggressive memory guard with Gemma 4 26B on downstream oMLX 0.8.9

28 December 2026 · Stage 16 · [Memory watchlist](documented-memory-problems-to-monitor.md) · [Candidate diff and regression](gemma-oq2h-short-sample-predictor-089-20261228.md)

**Aggressive worked with the deployed predictor at the Stage 13 permit limit.** All 21 single-permit calls completed in each arm with all four models resident. With the guard off the sequence took 143.84 s. With Aggressive on it took 143.85 s. The Stage 15 patch improved estimates but changed no live sizing decision in the main series. All three arms still lost the two-permit long Reflect call at 60 s.

The best-supported configuration for a later MacBook rollout is the existing 0.8.9 build with Aggressive and one shared Hindsight permit. Keep the predictor change isolated pending broader pressure testing. This was a synthetic comparison on a shared physical host. The production server stayed up with its guard off. The experiment did not deploy a patch or change either Mac's configuration.

## Matched results

A used the original predictor with the guard off, B used the original with Aggressive and C used the Stage 15 candidate with Aggressive. Runs were sequential in A, B, C order with one full sequence per arm. All 26 measured chat payload hashes matched between arms. Each sequence had 127,401 prompt tokens including restored prefixes and the timed-out request. Each included 15 measured helper calls.

| Observation | A · Off | B · Aggressive | C · Aggressive + patch |
|---|---:|---:|---:|
| Single-permit calls completed | 21/21 | 21/21 | 21/21 |
| Single-permit elapsed, s | 143.843 | 143.854 | 145.035 |
| First eight Stage 15 calls, s | 29.021 | 29.012 | 29.040 |
| Three bursts, s | 79.226 | 79.268 | 80.374 |
| Burst prompt tokens/s | 664.01 | 664.13 | 663.90 |
| Burst generation tokens/s | 47.98 | 47.89 | 47.99 |
| Longest single-permit Reflect including wait, s | 33.383 | 33.398 | 33.365 |
| Slowest of 15 helper calls, s | 0.599 | 0.594 | 0.588 |
| Two permits, active decode pair, s | 26.800 | 26.352 | 26.524 |
| Two permits, long Reflect to scheduler entry, s | 17.627 | 17.629 | 17.639 |
| Two permits, long Reflect to first internal token, s | 46.948 | 45.872 | 45.758 |
| Long Reflect outcome, s | Timeout 60.003 | Timeout 60.002 | Timeout 60.003 |
| Long Retain completed, s | 74.534 | 73.921 | 73.806 |
| Recovery Reflect, s | 1.698 | 1.698 | 1.700 |
| Measured helper successes | 15/15 | 15/15 | 15/15 |
| Eviction consultations / unloads before shutdown | 0 / 0 | 0 / 0 | 0 / 0 |

Burst rates use total tokens divided by the sum of server-reported evaluation or generation time for nine calls with no prefix hits. The first burst's Retain generated 222 tokens on C versus 168 on B. This difference accounts for about a second of extra generation. A single sequence per condition and variable output lengths cannot resolve small speed differences.

At one permit, the longest burst's Reflect spent 28.24–28.28 s waiting for Hindsight and 5.12–5.14 s at the provider. At two permits, the long Reflect reached the scheduler late, then generated tokens before the deadline. All three timeouts triggered cancellation. Each arm completed its next request and all helper checks. We saw no other failed requests, memory rejections or Metal command-queue failures. The native queue-sharing check passed. These timings measure host dispatch and server execution together. They do not isolate a kernel stall.

## Where Aggressive actually set the limit

| GiB, excluding warm-up | A | B | C |
|---|---:|---:|---:|
| Scheduler prefill target | Off | 44.53–46.24 | 44.48–46.08 |
| Remaining prefill budget | Off | 28.90–33.57 | 29.03–33.24 |
| Largest current usage plus forecast | — | 27.47 | 20.27 |
| Least remaining room after forecast | — | 17.36 | 24.57 |
| Sampled peak process footprint | 15.37 | 16.75 | 16.61 |
| Sampled peak active MLX allocation | 12.82 | 12.82 | 12.82 |
| Sampled peak MLX pool | 1.74 | 3.52 | 3.28 |
| Five-second idle process footprint | 12.35 | 12.34 | 12.36 |
| Minimum host available memory during run | 30.14 | 28.22 | 28.82 |

The [0.8.9 enforcer](https://github.com/jundot/omlx/blob/v0.8.9/omlx/process_memory_enforcer.py) reserves 1.5 GiB for the aggressive tier on 64 GiB and uses 97% of the effective ceiling for sizing. The static calculation alone would give 60.625 GiB. At every measured decision, the dynamic ceiling was lower than the static and Metal limits. Headless operation did not eliminate that constraint. The production server was idle but still occupied memory. A standalone deployment can have a different budget.

Peak process, active and pool measurements use roughly 50 ms sampling. Minima and maxima need not coincide. The guard compares its own current usage plus **additional** predicted growth to the target. At idle each arm still had all four models loaded, 10.752 GiB of active MLX memory and zero cached pool bytes. Host memory pressure remained normal, swap usage did not rise and the production watchdog observed no established connections. This is a short recovery measurement, insufficient to establish long-term stability.

## Predictor accuracy and the active outlier

We priced each recorded step before updating its history, using both copies of the 0.8.9 predictor and tracker. Replay checked the live price within two bytes, signed reclaim debt, the last sample, EWMA and outlier owner state. Each row uses the same 204 measured forwards for both estimates. Tracker growth includes attributable pool bytes. Peak active rise measures the process-wide MLX peak above starting active memory during a forward. These two quantities can diverge during overlap.

| Recorded arm | Prices reduced | Tracker mean absolute error, GiB, original → patch | Tracker misses, both | Active-rise mean absolute error, GiB, original → patch | Active-rise misses, both |
|---|---:|---:|---:|---:|---:|
| A | 12 | 1.344 → 1.138 | 61 | 1.414 → 1.208 | 57 |
| B | 13 | 0.976 → 0.773 | 60 | 1.083 → 0.879 | 96 |
| C | 12 | 0.997 → 0.806 | 60 | 1.059 → 0.868 | 92 |

No reduced price introduced or worsened a miss on these traces. All three arms still missed the cold 1,024-token forward by about 1.066 GiB of tracker growth. There was no reclaim debt during measured live forwards. The different active-rise miss counts warrant further review. Of 58 steps at width 320 per arm, the active rise exceeded the live price on 1 in A, 40 in B and 34 in C. Mean active rise was about 0.746 GiB in each, while mean tracker growth changed from 0.855 to 0.272 and 0.274 GiB. The guarded runs also retained a larger peak pool. We have not established the cause of this divergence. Comparing the two predictors on each identical history isolates the effect of the patch.

With 4,096 cached tokens, the next 951-token step after a 73-token sample cost 9.888 GiB in B versus 6.048 GiB in C. Tracker growth was 1.248 GiB and active rise 0.886 GiB. With 12,288 cached tokens the prices were 10.427 versus 6.130 GiB for 1.488 GiB growth and 1.118 GiB active rise. These calls reproduced the geometry of the [Phase 11 outlier](hindsight-oq2h-visibility-089-20261227.md), with smaller initial allocations. The historical 42.455 GiB forecast did not occur in these live calls.

### Live check at the minimum eligible width

The two 73-token samples above did not trigger the tracker's outlier rule. To test that branch directly, we started two more private servers in order B then C, both with Aggressive and one permit. Each ran two pairs of Reflect requests with repeated system prefixes. Use shared lengths 4,128 and 8,224, seed prompts of 5,120 and 9,216 tokens, and follow-ups of 5,745 and 9,841 tokens. The cache restored 4,096 and 8,192 tokens. Each 32-token step was the minimum eligible measurement and exceeded the tracker's outlier threshold. Its originating request was still prefilling at the next 992-token step.

| Restored tokens | Original live forecast (GiB) | Patched live forecast (GiB) | B / C growth (GiB) | Active rise (GiB) |
|---:|---:|---:|---:|---:|
| 4,096 | 19.266 | 3.106 | 1.291 / 1.291 | 0.927 |
| 8,192 | 19.853 | 3.259 | 1.418 / 1.416 | 1.049 |

Both builds completed all four calls and three final helper calls per arm with four models resident, no guard intervention and no new misses in paired replay. Only the estimate changed materially. The smallest budget exceeded 31 GiB in both runs.

### Historical outlier replay against Aggressive

We restored the real tracker history from the earlier synthetic Phase 11 one-permit run up to the anomalous 73-token observation. The outlier owner remained in the waiting state. We exercised the actual `_adaptive_chunk_size` method and eviction handler on both builds with mocked current usage and ceilings taken from this stage, keeping the 97% sizing factor. The nonbinding static term was below both estimates, and reclaim debt was zero.

| Recorded 951-token decision | Current (GiB) | Target (GiB) | Budget (GiB) | Original projected peak (GiB) | Patched projected peak (GiB) |
|---|---:|---:|---:|---:|---:|
| B | 12.601 | 45.311 | 32.711 | 55.056 | 19.899 |
| C | 12.617 | 44.776 | 32.159 | 55.073 | 19.915 |

Both matched budgets and four further checks at the minimum and maximum budgets seen by each guarded server, including warm-up, produced the same decision. The original 42.455 GiB forecast requested eviction. The candidate priced 7.298 GiB and returned 951 tokens. The historical step measured 0.676 GiB of tracker growth and 0.711 GiB of active rise. This test establishes the scheduler decision with those inputs. It cannot establish which models would actually unload or how long the request would take.

We also reran both prediction methods on all 2,041 historical MacBook observations from Stage 15. The earlier conservative replay left prices unchanged whenever reclaim debt was nonzero. Applying the actual max of the static-plus-debt term and the rate terms reduced two more forecasts, 121 reductions in total versus 119. Mean absolute growth error was 1.2251 → 1.1131 GiB. The 725 existing growth underestimates and 641 active-rise underestimates did not increase or worsen. This refinement does not change the Stage 15 live results.

## Why Inkling still evicts on the Ultra

We separately replayed the [original 8,610-token Inkling case](prefill-reclaim-4501-089-20261226.md) from the M2 Ultra. At KV position 4,096 the constrained target was 32.190 GiB and usage was 26.296 GiB. There was 5.894 GiB left. Four eligible observations shaped the exponentially weighted moving average (EWMA). The initial 17-token forward was below the 32-token floor.

| Measured width | Growth (GiB) | Projected at 2,048 before margin (GiB) | Weight | Contribution after margin (GiB) |
|---:|---:|---:|---:|---:|
| 2,048 | 5.219 | 5.219 | 34.3% | 2.327 |
| 909 | 2.460 | 5.542 | 14.7% | 1.059 |
| 836 | 2.597 | 6.362 | 21.0% | 1.737 |
| 1,212 | 3.238 | 5.471 | 30.0% | 2.134 |

The average priced 5.582 GiB before the existing 1.3 multiplier and 7.257 GiB afterwards. The last sample alone priced 7.112 GiB with the margin. **Either term independently exceeded 5.894 GiB.** Even the earlier full-width measurement would have cost 6.785 GiB with the margin. Reclaim debt was zero. Treating the averaging rule alone as the cause would miss the second binding estimate and the choice to seek eviction before trying a smaller step.

Across the [85-file archive](inkling-offline-prefill-replay-089-20261227.md), 191 Inkling forwards at that width and position grew by 4.361–5.135 GiB, median 4.865 GiB. The constrained replay measured 5.135 GiB after eviction. These are repeated observations under different residency and scheduling conditions. They cannot establish what would have happened without eviction on that exact step.

Of 224 recorded Inkling eviction consultations, both estimates exceeded the budget on 141, only the last sample did on 82, and only the EWMA did on one. Consultations include retries. Both exceeded budget at all 24 [Phase 5 two-tier eviction points](inkling-prefill-soak-089-20261227.md) across the two models. Reducing the multiplier globally is risky. Among 2,840 Inkling forwards with a prior rate, no owner outlier and no reclaim debt, the margin covered 539 tracker growth observations and 125 active-rise observations that were above the unmultiplied forecast. No threshold was changed.

## Test design

The three isolated MacBook processes used the [Stage 15 snapshot and native dependencies](gemma-oq2h-short-sample-predictor-089-20261228.md), downstream 0.8.9 at `e9ceb1d67d1f85db55610fab549e8e522b4dc5ca`. The machine was an M1 Max with 64 GiB unified memory. All 721 original Python files matched the unmodified arm. Only `omlx/prefill_transient_tracker.py` and `omlx/scheduler.py` differed in the candidate. The Stage 15 report includes the exact source and regression diff. No additional serving fix was introduced.

| Arm | Predictor | Private server flag |
|---|---|---|
| A | Deployed 0.8.9 | `--memory-guard off` |
| B | Deployed 0.8.9 | `--memory-guard aggressive` |
| C | Stage 15 | `--memory-guard aggressive` |

We selected Aggressive for both enabled arms and omitted the proposed custom ceiling. Each process started with an empty private cache, bound only to loopback and used local models offline. The same production-process activity and host pressure checks applied throughout. There was no artificial memory load. The harness stopped its private process if the production server acquired an established connection or the host lost headroom.

The permit harness reproduced the Stage 13 Hindsight limit of one shared LLM call, with a separate two-permit stress phase. We issued synthetic requests directly to the private providers. This measures provider work and permit waits. It does not measure production traffic, database work, actual Hermes retries or new-fact visibility.

1. Warm `hs-embed-1`, `hs-rerank-1`, `hs-decide-1-flash` and `Gemma-4-26B-A4B-it-oQ2h-fp16`. Use the same 18-token chat warm-up as Stage 15. Exclude warm-ups from timings.
2. Repeat the [eight Stage 15 requests](gemma-oq2h-short-sample-predictor-089-20261228.md#reproduction), then check each helper. This reproduces the 64-, 73- and 34-token samples before full-width steps.
3. Use two pairs of Reflect requests with repeated system text. For each pair, have the user messages first differ at token offset 4,169 or 12,361. Total prompt lengths are 5,337 then 5,745 and 13,529 then 13,937. The second requests restore 4,096 and 12,288 tokens, respectively. Each crosses a 73-token system boundary before the next 951-token step.
4. Run three successive bursts. Retain starts with 4,096, 8,192 or 16,384 tokens. Schedule a 2,048-token Reflect at +0.4 s and 1,095-token consolidation at +0.6 s. At +0.8 s send all three helper requests together. Let each burst drain. Other calls use the same single permit throughout this block.
5. Allow two permits only for the [Stage 14 overlap cases](gemma-oq2h-prefill-fairness-089-20261228.md). First start a 2,048-token Reflect and introduce an 8,192-token Retain 400 ms after its first internal token. Then start a 12,288-token Retain and introduce a 12,288-token Reflect 400 ms after prefill starts. Both long calls request 36 service entries. Restore one permit for a 384-token recovery call and three helper checks. Sample idle memory after five seconds.

All measured chat requests were non-streaming with thinking off, top-p 0.95 and top-k 64. Retain used JSON, temperature 0.1 and a 64,000-token output limit. Consolidation used JSON, temperature zero and a 4,096-token limit. Reflect used temperature 0.9 without an explicit output limit. The Reflect provider attempt had 60 s from dispatch within a 120 s outer deadline. General attempts had 300 s. The scheduler used eight slots, context prefill priority, balanced concurrent priority, decode fairness on and chunked prefill off.

An initial setup run stopped before dispatch when the generated 16,384-token input was 21 tokens too long. We adjusted the synthetic padding, added the two cached-prefix pairs and restarted the series from empty caches. Only the complete matched series is scored.

## Decision and remaining work

Aggressive allowed all measured live steps, including those with inflated prices. It cannot guarantee the same behaviour for every cached-prefix history. The patch materially improves the outlier calculation. Its largest benefit here was in the historical stress replay. It has yet to show a foreground latency benefit under Aggressive. A live rollout would need a separate decision.

For [#4057](https://github.com/jundot/omlx/issues/4057) and [#5223](https://github.com/jundot/omlx/issues/5223), the next useful test is to separate active allocation from pool reuse during overlapping 320-token steps. Compare the available budget and actual growth before considering a change to sizing or margins. The separate Inkling evidence supports investigating whether a smaller step can preserve residency without the [earlier tail-latency penalty](inkling-prefill-soak-089-20261227.md). Neither [#4501](https://github.com/jundot/omlx/pull/4501) nor [#6848](https://github.com/jundot/omlx/pull/6848) was applied. Reclaim debt and admission rejection did not explain the reproduced timeouts. No cross-model queue redesign, long-duration leak test or upstream main comparison was attempted.

Each private server shut down. Temporary credentials, model links and cache directories were removed. No real Hindsight memories, production inference, paid services or upstream writes were used. Only the downstream report and watchlist changed.
