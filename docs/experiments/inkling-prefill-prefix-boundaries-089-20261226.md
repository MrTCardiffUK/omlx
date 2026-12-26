# How prefix boundaries affected Inkling prefill on oMLX 0.8.9

26 December 2026 · Apple M2 Ultra, 64 GiB, macOS 27.2 · [Previous #4501 test](prefill-reclaim-4501-089-20261226.md)

**Both the previous prompt and the current split affect the estimate.** Splitting the block after a cache hit raised the next full-step prediction. It also raised measured growth. Removing this split alone would have moved the eviction earlier at the historical target. A previous prompt with a final 909-token prefill step was enough to trigger the same eviction, including once under the live guard. The generic reclaim term was zero throughout the target prefills.

## What changed between runs

We ran unmodified downstream tree `24b1523ca39d250311593e483298c327452a725f` from the original contention test. Its scheduler and tracker match the deployed tree `bce0c693826e77b2eff1c2880f9ecbb6d3ee0021`. The original native Python 3.12 build had all five extensions. Both engines returned the same nonzero Metal queue ID in each run.

- Each trial started its own authenticated loopback process, empty 16 GB cache and private settings. We warmed Inkling-2-Mini-oQ4e-mtp and Gemma-4-26B-A4B-it-oQ2h-fp16 in that order, 18 tokens each, up to 32 generated. Both were resident (26.15 GiB accounted) before measurement. No pinning or idle timeout. Safe guard enabled throughout, context priority, Inkling MTP and thinking on. No candidate patch, production change, real Hindsight data or external inference.
- Every trial used the same 8,610-token synthetic audit request, verified by token ID digest. Temperature zero, 256-token output limit for seed and target. The usual seed was a different 2,958-token request. We moved the first difference by editing a single token in the original seed and verified the rendered prefix. At a second cache depth we used a 5,006-token seed. The two small warmups did not supply an eligible Inkling rate sample.
- For the matched tests the client waited for the seed's asynchronous cache store to finish before submitting the target. We checked the actual cached token count and the exact forward widths. Separate immediate submissions tested what happens without this wait. The historical sensitivity test alone tightened the sizing and backpressure target to the lesser of the live safe value and 32.19 GiB, following the earlier study.
- Measurements include the actual guard price before work, tracker growth after the forward, MLX active high-water relative to the chunk start, and sampled process physical footprint. The tracker includes pooled buffers and CPU growth. The guard adjusts for unreleased graphics and hot cache. The process sampler can miss spikes. These quantities have different definitions. A peak recorded after an eviction cannot establish that both models would have fit.

## Matched comparison

The most direct comparison restores 2,048 tokens in every case. The scheduler saves an extra tail snapshot when a branch extends at least 512 tokens beyond the restored block. Sharing 2,559 tokens leaves 511 and does not trigger it. Sharing 2,560 leaves 512 and splits the next block. We repeated these two conditions in reverse order. At 2,884 shared tokens the split matches the original event.

Each row measures the same following **2,048-token step starting at KV length 4,096**. Memory is in GiB. Projected peak is the adjusted current usage plus the predicted transient. Physical peak covers the entire target request. TTFT is server time to first token in seconds.

| Shared tokens | Prior widths | Predicted | Tracker growth | MLX active rise | Projected | Target | Physical peak | TTFT |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 2,048 | 2,048 | 6.633 | 4.369 | 3.462 | 33.070 | 34.498 | 31.026 | 6.53 |
| 2,884 | 836 + 1,212 | 7.193 | 4.865 | 3.602 | 33.481 | 34.471 | 31.146 | 6.68 |
| 2,560 | 512 + 1,536 | 7.293 | 4.865 | 3.548 | 33.638 | 34.360 | 31.163 | 6.65 |
| 2,559 | 2,048 | 6.619 | 4.361 | 3.462 | 33.044 | 33.724 | 31.015 | 6.53 |
| 2,559 repeat | 2,048 | 6.605 | 4.361 | 3.462 | 33.031 | 34.407 | 31.046 | 6.53 |
| 2,560 repeat | 512 + 1,536 | 7.337 | 5.035 | 3.548 | 33.685 | 33.976 | 31.206 | 6.65 |

Both models stayed resident in all six trials. The 2,884 split increased the following estimate by 0.560 GiB, tracker growth by 0.496 and active rise by 0.140. In the two threshold pairs the split increased the prediction by 0.674 and 0.732 GiB. Tracker growth increased by 0.504 and 0.674 GiB, active rise by 0.086 GiB both times. The extra prediction therefore includes a real change in buffer behaviour. The excess over tracker growth was already about 2.25 GiB without the split, including the deliberate safety margin.

To separate the effect of different seed histories from the split, we replayed both sets of measured chunk deltas through the unchanged tracker with the same seed history, then swapped histories. The 2,884 split increased the estimate by 0.527 to 0.537 GiB holding history fixed. The 512-token threshold increased it by about 0.67 GiB in one pair and 0.73 GiB in the other. This isolates how the predictor consumes observed deltas. It does not simulate allocations under a different policy.

Across the six rows, prefill ranged from 982 to 1,005 uncached tok/s and decode from 62.6 to 64.3 tok/s. These brief instrumented runs do not establish a throughput difference.

### Why both shapes evicted at the historical target

At the tighter 32.19 GiB target both models survived the seed, both 8,610-token requests completed, and each evicted Gemma once. The first guard decision for each request was as follows.

| Shared prefix | KV length | Previous step | Current | EWMA | Last-rate | Selected | Scheduler projection | Pool recheck |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2,048 | 2,048 | 909 | 26.033 | 6.809 | 7.205 | 7.205 | 33.238 | 33.35 |
| 2,884 | 4,096 | 1,212 | 26.293 | 7.179 | 7.155 | 7.179 | 33.472 | 33.47 |

The static term was 0.122 GiB for both steps. Both carried zero generic reclaim. The engine pool released only 32 KiB before each unload. It rechecks against the maximum of active memory, settled footprint and accounted model memory. The 26.15 GiB model accounting floor explains why the first recheck was higher than the scheduler's reading.

The aligned case is decisive. Its opening step inherited 2.460 GiB of tracker growth from the **previous request's 909-token tail**. Scaling by 2,048 / 909 and then by the normal 1.3 safety factor produces 7.205 GiB. Even the moving average alone would have exceeded the 6.16 GiB of headroom. In the historical split case the two smaller steps fit, then the moving average exceeded headroom when the requested width returned to 2,048. Discarding just one of the two rate signals would not have avoided either decision.

### Cold and immediate controls

With only the short warmups and no seed, the first full step had a static estimate of 0.122 GiB for 4.795 GiB of measured growth. With a 2,958-token seed sharing only 24 tokens and still no cache hit, the same first step was priced at 7.205 GiB and measured 4.743 GiB. The rendered target was unchanged. The cold and seeded request peaks were 31.01 and 31.70 GiB. This separates a history effect from actual prefix reuse and shows why lowering a global safety factor would be risky.

In immediate trials, 2,048, 2,559 and 2,560 shared tokens each yielded zero restored tokens. The branch check then used the full common length beyond zero, so both 2,559 and 2,560 caused splits. In the last case a live guard projected 33.731 against 33.621 GiB and evicted Gemma. The 2,559 case retained both at 33.891 against 34.040 GiB. The live budgets differed. These two results alone cannot attribute eviction to the one-token difference.

Two further immediate trials instrumented the in-flight store decision. At 2,582 shared tokens the scheduler found a pending store but did not wait. It reused zero tokens and TTFT was 8.62 s. At 2,583 (30% of 8,610) it waited, restored 2,048 tokens and TTFT was 6.78 s. The writes finished about 67 and 68 ms after target submission. In `_find_relevant_inflight_store`, this ratio or an 8,192-token overlap can qualify an otherwise eligible store. This is a separate threshold from the 512-token junction test. Both models remained resident in these two cases.

### Second cache depth

With 4,096 tokens restored from a 5,006-token seed, the aligned target lost idle Gemma immediately under the unmodified live safe guard. The last 909-token sample grew by 2.718 GiB. It priced 2,048 tokens at 7.960 GiB, above the 6.800 GiB moving-average term. The scheduler projected 33.992 GiB against 33.751. The split case shared 4,932 tokens and submitted 836 then 1,212 before a full step. It projected 33.526 against 34.475 at KV length 6,144, retained both models and peaked at 31.393 GiB. The budgets differed and the aligned run lost a model, so the peak measurements are not directly comparable.

## What to investigate next

The findings support the width sensitivity in [#4057](https://github.com/jundot/omlx/issues/4057). They do not establish the post-reclaim mechanism in [#5223](https://github.com/jundot/omlx/issues/5223). [#4501](https://github.com/jundot/omlx/pull/4501) would not alter the observed zero reclaim terms.

- In this source, `Scheduler._record_chunk_transient` passes positive eligible steps to the tracker. `PrefillTransientTracker.update` blends their bytes per token at weight 0.3. `Scheduler._predicted_chunk_transient` prices a generic step using the largest applicable static, EWMA and last-rate estimate, with 1.3 safety and a separate static-plus-reclaim comparison. `_adaptive_chunk_size` requests idle eviction before trying a smaller step. An estimate above the target can therefore change residency even if the model would later have run at reduced width.
- A useful next experiment would evaluate estimates offline by previous width and requested width, covering both recent-rate inputs and retaining a cold-start safety check. Compare underestimates as well as overestimates. The decisive regression cases are a full step after a short previous request tail, and a full step after the two-part shared prefix. A change limited to the junction would miss the first case.
- A valid fix would need to retain both models under matched budgets without increasing real peak pressure, errors or stalls. No predictor change or deployment was attempted here.

## Validation

All 71 inference calls across 18 fresh servers returned HTTP 200. Four trials evicted idle Gemma, two with the live guard and two with the tighter historical target. All 18 target responses reached the 256-token cap. No timeouts, guard rejections or GPU hangs were observed. No answer-quality assessment was made.

Offline replay used the measured static term and chunk deltas with the unchanged scheduler and tracker. All 140 Inkling chunk predictions including warmups, seeds and 86 target forwards matched within two bytes. The recorded target sizing calls agreed with the forward prices including re-admission after eviction. The focused prefill, boundary, tracker and eviction suites passed 286 tests. A further 20 scheduler freshness tests passed. The [earlier wider-suite failures](documented-memory-problems-to-monitor.md#wider-regression-check) remain outside this experiment.

All test servers shut down. Temporary weight copies, model links, settings and SSD caches were removed. The measurements remain local. The split production deployment was left unchanged.
