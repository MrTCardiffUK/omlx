# Offline replay of prefill forecasts on downstream oMLX 0.8.9

27 December 2026 · [Short prefill controls](inkling-short-prefill-controls-089-20261227.md) · [Hour-long comparison](inkling-prefill-soak-089-20261227.md) · [Memory watchlist](documented-memory-problems-to-monitor.md)

**Keep production split. Retain the current serving predictor.** A model-specific table of observed memory by step width corrected both short-sample projections in replay. Using the table as a lower bound covered every scored forward in the main split. Reversing calibration and evaluation exposed an E4B underestimate. The same rule also put 12 previously fitting sizing requests over budget, including two foreground steps during streaming.

No inference ran in this phase. The results describe estimates at recorded states. Earlier changes in sizing or residency would change later states. No saved eviction count, latency improvement, new rejection or GPU safety guarantee can be inferred from this replay.

## Inputs and checks

On the M2 Ultra we replayed 85 archived synthetic trace files from the #4501 comparison and Phases 1–6. The calibration set contained 1,277 forwards from the unchanged Phase 5 baseline hour (1,202) and the unchanged Hindsight control from the [#4501 comparison](prefill-reclaim-4501-089-20261226.md) (75). The other 83 files supplied 3,005 scored forwards. These included previous baseline and sizing experiments using the original predictor. We excluded setup pilots, the #4501 patch and the earlier [width predictor](inkling-prefill-width-predictor-089-20261227.md) builds. Each recorded forward counts once. Runs repeat some workloads, and earlier phase findings informed this investigation.

We used the archived Phase 6 copy of the [two-tier scheduler](inkling-prefill-two-tier-089-20261227.md) and its unmodified transient tracker. We executed the generic prediction and update methods offline, using the recorded static estimate and measured delta. Each history was private to one process and model and reset on logged engine transitions. Each price preceded its update. We checked the last width, last delta, moving average and reclaim accounting. The reconstructed forecasts agreed within two bytes on 4,282 forwards and 233 eviction consultations. Static components were stored as integer bytes. When the trace lacked the outlier owner's waiting state we matched the logged price against the two possible branches and forbade reductions on those observations.

The primary target is positive tracker growth including attributable pool bytes. Six net releases counted as zero growth and still updated the reclaim ledger with the signed delta. The second target is the increase in peak MLX active memory. Ten counter pairs reported a peak below starting active memory. We excluded those pairs from the active-rise score. The counters cover the process, so overlap complicates attribution. The Hindsight scores cover the two chat models that emitted chunk measurements in the five-model runs.

## Candidate rules

We froze a separate table for each model identity. For each measured width, take the largest nonnegative tracker growth or peak active rise at that width or any smaller width in calibration. Call it M. The table price P is M multiplied by the existing 1.3 safety factor, rounded up to whole bytes. For an intermediate width use the next measured width. The experiment kept the original forecast for widths beyond coverage or unprofiled models. All main evaluation widths were covered. These tables are experimental measurements, with no portable calibration or production storage mechanism.

1. **Limit extrapolation.** With no eligible rate, take the larger of the original price and P. With a rate, retain the original price through the last eligible width. When projecting to a wider step, limit the measured projection to P while retaining at least the larger of the last and moving-average rates priced at the last width. This prevents a price drop just above the last width. Keep the original static estimate, static plus reclaim, observed admission floor and outlier protections.
2. **Add a measured floor.** Take the larger of rule 1 and M. The ordinary rate estimates keep the existing safety factor. This check tests whether using the historical maximum directly as an extra lower bound is enough.
3. **Add a safety margin to the floor.** Take the larger of rule 1 and P. This includes cases where the preceding sample was rejected as a rate outlier. The outlier itself does not re-enter the moving average. Retaining the original outlier price unchanged instead left six growth and eight active-rise misses, all on the Hindsight 26B model.

**First use and recurring costs.** The 203 first forwards after load and 203 subsequent forwards with no eligible rate all underestimated growth originally. Rule 1 covered all 406. We tested separate calibration tables for first and later forwards. Eleven first forwards then lacked width coverage, leaving a worst miss of 4.729 GiB. Splitting instead by rate availability left two growth misses. The main comparison pools calibration observations and treats lack of history explicitly at prediction time. It does not subtract a fixed first-use charge or discard short measurements.

## Forecast accuracy

Errors are mean absolute errors in GiB. An underestimate means the forecast fell below the corresponding measured value. It does not imply that a request exceeded the memory limit.

| Rule | Growth error | Growth misses / 3,005 | Worst growth miss | Active-rise error | Active misses / 2,995 | Newly over target |
|---|---:|---:|---:|---:|---:|---:|
| Original | 1.252 | 931 | 5.098 | 1.597 | 743 | — |
| 1 · Limit extrapolation | 0.853 | 525 | 0.948 | 1.254 | 337 | 8 |
| 2 · Measured floor | 0.862 | 36 | 0.164 | 1.300 | 0 | 8 |
| 3 · Floor with margin | 1.008 | 0 | 0 | 1.446 | 0 | 12 |

All three rules lowered 544 forecasts. None created a new underestimate or worsened an existing one in the main split. Rule 3 raised 1,843 forecasts. Among the 2,537 steps at least 32 tokens wide, original growth misses numbered 466, falling to zero with rule 3. The original 931 also includes small tails below the tracker update minimum.

| Evaluation group | Forwards | Original growth error | Rule 3 growth error | Original growth misses |
|---|---:|---:|---:|---:|
| Phase 5 candidate hour | 1,405 | 1.412 | 1.073 | 306 |
| Phase 6 controls | 327 | 1.005 | 0.723 | 183 |
| Earlier two-model workloads | 841 | 1.373 | 1.092 | 302 |
| Tight-pressure runs | 57 | 1.358 | 1.044 | 31 |
| Hindsight chat models | 375 | 0.581 | 0.814 | 109 |

Hindsight became less accurate on average. For example, the five E4B eight-token first steps grew by 0.023–0.024 GiB. A large measurement on a two-token step pushed the rule 3 price to 1.025 GiB at eight tokens. A single high measurement can affect every larger width in the table.

## What the traces show

These comparisons use only widths that actually ran. Some forwards ran after a model had already been evicted.

| Recorded case | Width | Original GiB | Rule 3 GiB | Growth GiB |
|---|---:|---:|---:|---:|
| Phase 6 live Gemma after reload and verification | 1,017 | 6.443 | 1.589 | 0.713 |
| Same control, larger prompt | 1,024 | 6.488 | 1.589 | 0.698 |
| Phase 5 Inkling after 101 tokens, 9 steps | 512 | 2.879–5.261 | 2.427 | 1.477–1.513 |
| Same history, 12 steps | 1,024 | 10.428–10.523 | 3.413 | 2.485–2.536 |
| Same history, 4 steps | 2,048 | 11.516 | 6.713 | 4.853–4.879 |
| Phase 4 tight-pressure counterexample | 512 | 1.801 | 2.427 | 1.818 |

**Eviction decisions.** At the 24 Phase 5 candidate consultations followed by an unload, rule 3 priced 16 full requests within recorded headroom, including all seven cases that lost Inkling. The remaining eight fit at the existing 1,024-token admission check. The 25th consultation had no associated unload. In Phase 6, both Gemma cases fit at full width. After the 101-token Inkling step the 2,048-token projection fell from 20.856 to 6.713 GiB, still above the 5.522 GiB available. The 1,024-token check fell from 10.428 to 3.413 GiB. The actual 1,024-token forward after eviction grew by 2.579 GiB. The full-width alternative never ran at that same residency.

**New pressure.** Of 3,048 sizing prices, 2,616 originally fit. Rule 3 put 12 of those over target. Eight lacked an eligible rate, two were wider follow-ups and two were 448-token Inkling steps during streaming. In Phase 5 cycle 38 the 448-token price rose from 1.776 to 2.427 GiB with 2.181 GiB available. Measured growth was 0.691 GiB and active rise was 1.163 GiB. T can request eviction at this width. Some of these states followed earlier evictions and may not recur if the predictor changes.

**28 GiB control.** The first 512-token step had 1.963 GiB available. Rule 1 retained the original 16.68 MiB underestimate. Rule 2 priced 1.867 GiB, covering growth while fitting. Rule 3 would have rejected that width at the sizing check. At the next check only 1.786 GiB remained, below either revised floor. The safety margin can move eviction earlier.

## Sensitivity and next step

For a reverse check we calibrated on the Phase 5 candidate hour and Phase 4 Hindsight T control, then evaluated the original 1,277 calibration forwards. Rule 3 missed both measures on one two-token E4B tail at KV position 2,570. Its 0.370 GiB forecast exceeded the original 0.005 GiB but fell short of 0.789 GiB growth and 0.630 GiB active rise. With only earlier two-model traces for calibration, 140 of 1,789 Phase 5 T, Phase 6 and tight-control widths lacked coverage. Rule 3 then missed growth 84 times. The forecasts depend on which widths and allocation peaks calibration captures.

**Use a new synthetic comparison in observation mode before any candidate controls serving.** Freeze the tables and log alternative prices alongside the unchanged scheduler. Exercise cold reloads, the 448-token concurrent step, E4B tails and longer contexts. Check for previously unseen widths, new underestimates and unnecessary pressure on the active model. A production design would also need to handle stale calibration and ensure monotone sizing at the last supported width.

No runtime patch, benchmark script or trace was committed. No production settings, weights or Hindsight memories were accessed for this replay. No paid service or upstream write was used. The [#4501 result](prefill-reclaim-4501-089-20261226.md) stands. There is no new admission failure evidence to justify the proposed 300-second wait in #6848.

<details>
<summary>Frozen calibration values for observation only</summary>

Each pair gives the maximum width in tokens for that row of the lookup and its P value in bytes. M is the integer part of 10P/13. For rate projections, preserve the recorded static-plus-reclaim and observed floors. When a last sample was rejected as an outlier, do not reduce the original price. This calibration covers only these model builds and experimental settings.

| Model | Width → P in bytes |
|---|---|
| Gemma-4-26B-A4B-it-oQ2h-fp16 | 6 → 393287394, 11 → 393287394, 121 → 833159578, 1017 → 1706115411, 1024 → 1706115411 |
| Gemma-4-26B-A4B-it-oQ4h-fp16 | 6 → 397065123, 8 → 397065123, 384 → 1654854942, 411 → 1654854942, 512 → 1654854942, 640 → 1833954016, 903 → 1943524635, 1024 → 1985229163 |
| Inkling-2-Mini-oQ4e-mtp | 17 → 468374937, 63 → 468374937, 101 → 1114439909, 127 → 1114439909, 191 → 1541504037, 255 → 1750172939, 417 → 2341455868, 448 → 2606056053, 511 → 2606056053, 512 → 2606056053, 705 → 3269722524, 836 → 3664932607, 909 → 3664932607, 1024 → 3664932607, 1212 → 4569944018, 1687 → 6358417322, 1947 → 6491436023, 2048 → 7208418654 |
| gemma-4-E4B-it-oQ8e-fp16 | 2 → 1100572824, 8 → 1100572824, 10 → 1100572824, 512 → 1964089567 |

</details>
