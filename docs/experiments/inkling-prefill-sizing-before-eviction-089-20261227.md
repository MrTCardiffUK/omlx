# Sizing prefill before idle eviction on downstream oMLX 0.8.9

27 December 2026 · Apple M2 Ultra, 64 GiB, macOS 27.2 · [Phase 2 predictor](inkling-prefill-width-predictor-089-20261227.md) · [Memory watchlist](documented-memory-problems-to-monitor.md)

**The sizing policy prevented all four idle Gemma evictions in the original 32.190 GiB comparison.** Both the aligned and split prompts kept both models through generation in both orders. Unchanged 0.8.9 evicted Gemma every time. The candidate used the original predictor. In a longer sequence the candidate still evicted Gemma on the next 17,090-token request. An external two-tier diagnostic kept both models through the entire sequence once. Keep production split pending repeat testing.

## One policy change

A is the unchanged downstream build. S changes only the adaptive eviction decision in `Scheduler._adaptive_chunk_size`. For an over-budget chunk under context priority, S checks whether the existing first throttle tier (1,024 tokens here, never below the configured minimum) is smaller than the requested step and fits in the sizing headroom. The check uses `_admission_transient_bound`, including any observed floor and applicable reclaim cost. If so, control continues to the usual fitting search, watermark limits, boundary spreading and pre-submit guard. The tier is a decision threshold. The final width can differ.

Speed priority, requests already at or below the tier, and insufficient headroom for that tier retain eviction first. Probes remain side-effect free. There is no change to the predictor, safety factor, memory limits, retry budget, or capacity rejection. S excludes the Phase 2 predictor and upstream [#4501](https://github.com/jundot/omlx/pull/4501) or [#6848](https://github.com/jundot/omlx/pull/6848).

The Inkling comparison used the original contention tree `24b1523ca39d250311593e483298c327452a725f` with Python 3.12. The five-model comparison used deployed tree `bce0c693826e77b2eff1c2880f9ecbb6d3ee0021` with Python 3.11. The unmodified scheduler, tracker and prefill regression file matched byte for byte across the two native builds. The same experimental diff applied to both. Only documentation was committed.

## Matched reproduction

Each process had a private home, authenticated loopback endpoint, empty 16 GB SSD cache, offline local weights, safe guard and context priority. The two models were Inkling-2-Mini-oQ4e-mtp with MTP and thinking, and Gemma-4-26B-A4B-it-oQ2h-fp16. Neither was pinned or subject to idle timeout. An 18-token warmup per model established residency. Inference was serial across processes. Copying the five-model weights over a local link overlapped part of the second set of matched runs. Small timing differences should be treated as descriptive.

The 2,958-token seed ended with a 909-token prefill. After its asynchronous cache store completed we sent the same digest-verified 8,610-token target. Both shapes restored 2,048 tokens. **Aligned** shared exactly 2,048. **Split** shared 2,884 and first processed 836 + 1,212. Each shape ran twice per build with the order reversed. Temperature was zero and the output limit was 256 tokens. The historical ceiling used the lesser of 32.190 GiB and the live safe target for sizing and backpressure. We never raised a limit.

| Four targets per build at 32.190 GiB | A | S |
|---|---:|---:|
| Gemma evictions | 4/4 | 0/4 |
| Time to first token (s) | 7.148 | 6.885 |
| Prefill (tokens/s) | 918.32 | 952.95 |
| Generation (tokens/s) | 62.78 | 63.09 |
| Client elapsed (s) | 11.23 | 10.95 |
| Sampled peak process footprint (GiB) | 29.243 | 29.332 |

Timing and footprint rows show means. The aligned S runs initially sized 1,696 and 1,728 tokens. Existing boundary spreading divided a 2,048-token span into two equal 1,024-token forwards. In the split S runs the first constrained step came at KV length 4,096. Its original 2,048-token forecast was about 7.19 GiB. The 1,024-token forward was priced at 3.60 GiB and measured 2.82 GiB including attributable pool growth. All four S runs finished the remaining spans without eviction. Generic reclaim charge was zero throughout these targets.

## Controls and individual traces

**Deep** used a 5,006-token seed, restored 4,096 tokens and tightened the target to at most 33.751 GiB. Both builds forecast 7.960 GiB. S split one full span, then returned to 2,048 tokens. Its sampled peak was 31.351 GiB, 2.036 GiB above A after A lost Gemma. **Live** used the split case without a ceiling override. Both kept the full steps and both models, with identical 6.68 s time to first token.

**Tight** imposed a 28 GiB sizing and backpressure target only after the seed was stored. This simulated lower available headroom without allocating filler memory or provoking a hardware OOM. The first 836-token step in the split case was already below the tier. In the aligned S case, even the 1,024-token forecast plus usage was about 29.63 GiB. Both builds evicted on each input. All four physical peaks of 28.707–29.024 GiB occurred before the eviction request, within about 23 ms of submission. The footprint already exceeded 28 GiB at the first sample. From the first target forward onward the maximum was 22.46 GiB. This sizing target is distinct from a process RSS limit.

For each trial, the decision is the first over-budget target step, or the first full step when everything fit. Projected peak is scheduler usage plus the requested step's forecast before eviction. Width, forecast, growth and active rise refer to the forward actually executed at that position, after any eviction, resizing and boundary spreading. Growth includes attributable pool memory. Active rise is the MLX peak above the step's starting active bytes. Physical peak is process footprint sampled about every 10 ms over the entire target. These counters have different baselines. An evicted run cannot show the full-width peak with both models present.

Memory figures are GiB. “Left” counts models resident after the target.

| Case | Build | Target | Projected | Width | Forecast | Growth | Active rise | Physical peak | Left |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Split 1 | A | 32.190 | 33.503 | 2048 | 7.199 | 4.881 | 3.602 | 29.491 | 1 |
| Split 1 | S | 32.190 | 33.592 | 1024 | 3.595 | 2.822 | 1.958 | 29.538 | 2 |
| Aligned 1 | S | 32.190 | 33.340 | 1024 | 3.602 | 2.856 | 2.222 | 29.167 | 2 |
| Aligned 1 | A | 32.190 | 33.335 | 2048 | 7.297 | 4.863 | 3.806 | 29.037 | 1 |
| Split 2 | S | 32.190 | 33.682 | 1024 | 3.596 | 2.822 | 1.958 | 29.585 | 2 |
| Split 2 | A | 32.190 | 33.529 | 2048 | 7.224 | 4.863 | 3.602 | 29.443 | 1 |
| Aligned 2 | A | 32.190 | 33.251 | 2048 | 7.205 | 4.863 | 3.806 | 28.999 | 1 |
| Aligned 2 | S | 32.190 | 33.235 | 1024 | 3.603 | 2.856 | 2.222 | 29.037 | 2 |
| Deep | S | 33.751 | 34.010 | 1024 | 3.980 | 2.856 | 2.222 | 31.351 | 2 |
| Deep | A | 33.751 | 33.987 | 2048 | 7.960 | 4.863 | 3.806 | 29.315 | 1 |
| Tight split | A | 28.000 | 28.979 | 836 | 2.941 | 2.597 | 1.997 | 28.713 | 1 |
| Tight split | S | 28.000 | 29.034 | 836 | 2.993 | 2.611 | 1.997 | 28.707 | 1 |
| Live | S | 34.532 | 33.463 | 2048 | 7.155 | 4.865 | 3.602 | 31.153 | 2 |
| Live | A | 34.596 | 33.562 | 2048 | 7.166 | 4.865 | 3.602 | 31.214 | 2 |
| Tight aligned | S | 28.000 | 33.229 | 2048 | 7.205 | 4.898 | 3.806 | 28.894 | 1 |
| Tight aligned | A | 28.000 | 33.231 | 2048 | 7.205 | 4.863 | 3.806 | 29.024 | 1 |

### Target timing

| Case | Build | First token (s) | Input (tokens/s) | Output (tokens/s) | Elapsed (s) |
|---|---|---:|---:|---:|---:|
| Split 1 | A | 7.21 | 910.37 | 62.47 | 11.315 |
| Split 1 | S | 6.89 | 951.99 | 63.32 | 10.945 |
| Aligned 1 | S | 6.87 | 955.28 | 62.93 | 10.946 |
| Aligned 1 | A | 7.02 | 934.46 | 62.82 | 11.106 |
| Split 2 | S | 6.91 | 949.38 | 63.36 | 10.963 |
| Split 2 | A | 7.28 | 901.48 | 63.14 | 11.345 |
| Aligned 2 | A | 7.08 | 926.97 | 62.7 | 11.172 |
| Aligned 2 | S | 6.87 | 955.14 | 62.76 | 10.959 |
| Deep | S | 4.74 | 952.29 | 62.42 | 8.851 |
| Deep | A | 5.1 | 884.9 | 62.85 | 9.184 |
| Tight split | A | 7.16 | 915.9 | 63.45 | 11.209 |
| Tight split | S | 7.2 | 911.45 | 63.03 | 11.271 |
| Live | S | 6.68 | 982.1 | 62.9 | 10.762 |
| Live | A | 6.68 | 982.65 | 63.38 | 10.728 |
| Tight aligned | S | 7.03 | 934.05 | 62.78 | 11.113 |
| Tight aligned | A | 7.04 | 931.49 | 62.62 | 11.142 |

## Returning to the longer output limit

One further process per build repeated the split case at 32.190 GiB, this time with 3,072 generated tokens on **both** the 2,958-token seed and the 8,610-token target. Each process then served two more synthetic requests capped at 256 new tokens, waiting for the previous cache store between requests. Inputs were verified by token ID digest. The table covers the target and its successors in order.

| Input / restored tokens | Build | Output tokens | First token (s) | Prefill (tokens/s) | Generation (tokens/s) | Elapsed (s) | Peak footprint (GiB) | Models left |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 8,610 / 2,048 | A | 3,072 | 7.17 | 914.70 | 94.22 | 39.793 | 29.474 | 1 |
| 8,610 / 2,048 | S | 3,072 | 6.89 | 951.94 | 98.06 | 38.236 | 29.426 | 2 |
| 17,090 / 0 | A | 256 | 17.58 | 972.21 | 59.56 | 21.893 | 22.332 | 1 |
| 17,090 / 0 | S | 256 | 18.03 | 948.10 | 60.16 | 22.297 | 29.050 | 1 |
| 5,784 / 2,048 | A | 256 | 3.80 | 982.43 | 67.54 | 7.600 | 21.560 | 1 |
| 5,784 / 2,048 | S | 256 | 3.80 | 983.02 | 66.77 | 7.642 | 21.574 | 1 |

**S prevented eviction on the target but lost Gemma on the next request.** A reached position 2,048 on the 17,090-token input via 1,945 + 103. S reached it via 992 + 953 + 103. The 103-token forward contributed 0.800 GiB of growth with zero generic reclaim. Scaling its last rate to 2,048 tokens with the unchanged safety factor yielded 20.668 GiB. S had 5.631 GiB of sizing headroom. Even the 1,024-token tier cost 10.334 GiB by that forecast. S therefore requested eviction at a projected 47.227 GiB. After Gemma left, a 1,024-token forward measured 2.485 GiB of growth. A had no idle Gemma left to remove and used both eviction pauses before throttling. The log records two actual pauses for that request, even though the scheduler consulted the eviction helper three times.

After 25 seconds idle both processes had 15.641 GiB of MLX active memory and an empty MLX pool. Process footprints were 16.542 GiB on A and 16.557 GiB on S. These short windows cannot establish whether sustained Inkling growth ([#5539](https://github.com/jundot/omlx/issues/5539)) is resolved.

### Replaying the 103-token tail

The original predictor reproduced all 214 recorded forward prices in the first 18 Inkling/Gemma traces within two bytes. Replacing only the predictor in offline replay with Phase 2's W, holding actual histories and the recorded static term fixed, reduced the full and 1,024-token forecasts at this decision to 6.633 GiB each. Both still exceeded available headroom. Both predictors priced 512 at 5.167 GiB and found 544 tokens as the largest grid fit before watermark and boundary handling. This isolates one decision. A combined build could reach it with different history.


### Guarded 512-token diagnostics

To test the smaller existing tier, we used three more fresh processes running S and the same four prompts, token limits and cache-store waits. These were external interventions at the input to the adaptive routine. The candidate diff did not change. We recorded actual submitted widths after boundary handling and the pre-submit guard. Neither diagnostic was used for the regression suites.

1. **One step.** At position 2,048 after the 103-token tail we checked 512 against the live admission bound and the tighter historical target. Usage was 26.576 GiB. Forecast 5.173 GiB brought the projection to 31.749. We requested 512 only for that step. Growth measured 1.477 GiB and active rise 1.254 GiB. The next forwards were 768 + 768. Gemma survived the 17,090-token request. On the 5,784-token prompt, a 231-token tail then pushed the 1,687-token forecast to 11.217 GiB and triggered eviction at 37.407 GiB projected.
2. **Repeat S.** The same instrumentation priced 512 but left the requested width unchanged. Gemma again left after the 103-token tail. The two S controls both lost residency at this point.
3. **Two tiers.** On any over-budget context-priority request wider than 1,024 for which the 1,024-token admission bound also exceeded headroom, the harness tried 512 only if current usage was below the scheduler's existing soft watermark and the 512-token bound fit. No prompt-specific lengths selected this path. Both checks passed below the soft watermark. The 17,090-token request ran a 512-token step after the 103-token tail. On the next prompt, the 512-token bound after the 231-token tail was 3.404 GiB with 26.208 GiB current usage. Boundary spreading reduced 512 to 448 tokens, forecast at 2.979 GiB with measured growth 1.454 GiB and active rise 1.293 GiB. Both models remained resident throughout.

| Test | 17,090 elapsed (s) | Peak (GiB) | Models left | 5,784 elapsed (s) | Peak (GiB) | Models left |
|---|---:|---:|---:|---:|---:|---:|
| One step | 22.571 | 29.167 | 2 | 8.266 | 28.861 | 1 |
| Repeat S | 22.526 | 29.042 | 1 | 7.569 | 21.619 | 1 |
| Two tiers | 22.633 | 29.150 | 2 | 7.780 | 29.670 | 2 |

Relative to the repeat S control, the two-tier test added 0.107 s on the long request and 0.211 s on the return. The return's sampled peak was 8.051 GiB higher with Gemma still resident. This is a single diagnostic run. It does not demonstrate a general latency or memory improvement.

After 25 s idle the two-tier process retained both models at 25.609 GiB physical footprint, with 24.386 GiB active and an empty MLX pool.

## Five-model Hindsight control

One fresh process per build used a private copy of the existing Hindsight configuration, with local Gemma-4-26B-A4B-it-oQ4h-fp16, gemma-4-E4B-it-oQ8e-fp16, hs-decide-1-flash, hs-embed-1 and hs-rerank-1 weights. S ran first. Synthetic clients issued a pair of 8,610-token chats, then a mixed batch of two chats, embedding, reranking and decision requests, with solo requests around them. We verified the System One decision model header. Client overlap does not demonstrate simultaneous GPU execution.

| Measurement | A | S |
|---|---:|---:|
| Successful calls including warmups | 15/15 | 15/15 |
| Resident models from warmup through idle | 5 | 5 |
| Concurrent pair elapsed (s) | 19.679 | 19.678 |
| Pair first-token latency, first / second (s) | 6.93 / 15.00 | 6.93 / 14.97 |
| Peak footprint during pair (GiB) | 30.837 | 30.831 |
| Five-call batch elapsed (s) | 11.356 | 11.350 |
| Batch peak footprint (GiB) | 28.072 | 28.102 |
| Batch 26B prefill / generation (tokens/s) | 1,095.84 / 73.38 | 1,092.69 / 73.99 |
| E4B extraction elapsed (s) | 5.812 | 6.122 |
| Footprint after final chat / after 25 s idle (GiB) | 26.365 / 25.514 | 26.243 / 25.526 |
| MLX active / pool after idle (GiB) | 23.680 / 0 | 23.680 / 0 |

All 75 requested steps per build fit before the new branch. Neither build resized or evicted. A recorded 0.585 GiB of reclaim on an E4B step. The following forecast remained 1.632 GiB and the charge cleared. S recorded no reclaim here. The candidate does not change that code. With one run per build this control shows no material change in batch time and gives no evidence about the new branch under cross-model pressure.

## Validation

The regression in `tests/test_prefill_oom_graceful.py` raised `_PrefillEvictionNeeded` on A. S returned exactly 1,024 tokens without spending a retry. All 287 focused tests passed on each candidate build, including the existing eviction-first case under greater pressure, resume progress, fixed reclaim, route checks and rejection when even the minimum cannot fit. The deployed-tree candidate passed 20 scheduler freshness cases.

Additional scheduler controls used simulated counters, without exhausting hardware memory. Both builds kept a full step that fit. With just enough whole-byte headroom for the first tier S chose 1,024 while A paused. Removing one byte made both pause. Speed priority, a fixed 4 GiB reclaim charge and a 4 GiB observed floor each preserved the pause. With no headroom left after reclaim both builds exhausted the two permitted pauses, reached the 32-token floor and rejected before submission with `PrefillMemoryExceededError`.

The default suite on the deployed-tree S candidate completed with **19,999 passed, 191 failed, 1,618 skipped and 102 deselected**. All 191 failing test IDs matched the [previous unchanged-tree rerun](documented-memory-problems-to-monitor.md#wider-regression-check) exactly. That baseline comparison covered the failed IDs only. The full suite remains red.

All 124 inference calls (94 across 21 Inkling/Gemma processes and 30 across two five-model processes) returned HTTP 200. No live guard rejection, timeout, GPU hang or server error was observed. Each server reported a single nonzero shared Metal queue across the instrumented engines. The first large 2,048-token Inkling step before eligible history was priced at 0.122 GiB in all 21 runs, with 4.747–5.199 GiB tracked growth and 3.866–4.155 GiB active rise. Successful completion does not establish safe cold-start estimates. No answer-quality comparison was performed.

All 23 test servers shut down. Temporary weight copies, settings, links and SSD caches were removed. The production services were unchanged. Only synthetic requests were sent to isolated local endpoints. No real Hindsight memories, paid workloads or upstream publication were involved.

## Decision

Keep the working MacBook/Ultra split. S solves the reproduced 8,610-token case, but cannot maintain residency across the longer sequence. The two-tier harness result merits a separate candidate and independent repeats under varying headroom, including genuinely contended cross-model requests, pressure below the soft watermark and capacity rejection. Verify that the second tier preserves speed priority, eviction progress and guard safety. Do not lower the tier globally. In particular the original high-pressure eviction test must still pass.

The width sensitivity is consistent with [#4057](https://github.com/jundot/omlx/issues/4057). The target steps did not exhibit the reclaim mechanism in [#5223](https://github.com/jundot/omlx/issues/5223) or #4501. Neither policy changes the severe first-chunk underestimate documented in Phase 2. Keep cross-model load admission [#1970](https://github.com/jundot/omlx/issues/1970) separate. We saw no rejection that justifies #6848's proposed 300-second wait against Hindsight's nominal 300-second LLM timeout. Short successful runs do not rule out queue regressions [#4224](https://github.com/jundot/omlx/issues/4224).

<details>
<summary>Isolated S diff and regression test</summary>

SHA-256 of the unified diff with LF line endings and a final newline is `56bc7c5d09821359ffa8445a990f75581175a50bbc3f48ec1f423ca19b56c3c8`. The 512-token diagnostics were external to this diff.

```diff
--- a/omlx/scheduler.py
+++ b/omlx/scheduler.py
@@ -6043,8 +6043,14 @@
             maybe_raise_eviction = getattr(
                 self, "_raise_prefill_eviction_if_available", None
             )
-            # A probe only prices the chunk: no eviction pause or notice.
-            if callable(maybe_raise_eviction) and not probe:
+            tier = max(min_chunk, self._PREFILL_STEP_TIERS[0])
+            if callable(maybe_raise_eviction) and not probe and (
+                self._prefill_speed_priority
+                or requested <= tier
+                or self._admission_transient_bound(
+                    tier, kv_len, gathered_core=gathered_core
+                ) > target - current
+            ):
                 maybe_raise_eviction(
                     request_id=request_id,
                     current=current,
--- a/tests/test_prefill_oom_graceful.py
+++ b/tests/test_prefill_oom_graceful.py
@@ -229,6 +229,19 @@
     assert ns._throttle_notified_requests == set()
 
 
+def test_adaptive_throttle_sizes_before_eviction_when_first_tier_fits():
+    ns = _throttle_ctx(current=26 * _GB, hard=36 * _GB, samples_bpt=3 * 1024**2)
+    ns._fake_current = 26 * _GB
+    request = SimpleNamespace(prefill_eviction_retries=0)
+    ns.requests = {"r": request}
+    ns._raise_prefill_eviction_if_available = (
+        Scheduler._raise_prefill_eviction_if_available.__get__(ns, Scheduler)
+    )
+
+    assert _call(ns, 2048, kv_len=4096) == 1024
+    assert request.prefill_eviction_retries == 0
+
+
 def test_adaptive_throttle_requests_eviction_before_shrinking():
     ns = _throttle_ctx(
         current=50 * _GB,
```

</details>
