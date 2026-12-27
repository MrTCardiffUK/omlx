# Testing two prefill tiers before idle eviction on downstream oMLX 0.8.9

27 December 2026 · M2 Ultra, 64 GiB, macOS 27.2 · [Phase 3](inkling-prefill-sizing-before-eviction-089-20261227.md) · [Memory watchlist](documented-memory-problems-to-monitor.md)

**The two-tier candidate kept both models loaded in both four-prompt sequences, in the eight-request extension and in both overlapping tests.** Baseline lost idle Gemma on every original target. The candidate still evicted Gemma when the 28 GiB control no longer had room. It took 4.8% longer than baseline to run the eight extra prompts with Gemma resident. Keep production split while assessing the longer-term memory and latency trade-off.

## Candidate and controls

A is unchanged downstream 0.8.9. T incorporates the Phase 3 two-tier experiment into `Scheduler._adaptive_chunk_size`. No harness selected widths. The Inkling comparison used the original contention tree `24b1523ca39d250311593e483298c327452a725f` on Python 3.12. The five-model comparison used deployed tree `bce0c693826e77b2eff1c2880f9ecbb6d3ee0021` on Python 3.11. Both used their native extensions. The original scheduler, tracker and regression file matched byte for byte across the two builds. The same candidate diff applied to both.

When a full step fits, T returns it. For a wider over-budget step under context priority, T checks the admission bound for the first existing tier (1,024 tokens, or the minimum chunk if larger). If it fits, the existing search sizes the step. If it fails, T considers the existing 512-token tier only below the soft watermark, with a compatible minimum chunk and enough headroom for the full admission bound. It limits the sizing search to 512 in that case. Watermark clamps, boundary spreading and the pre-submit guard still apply. The scheduler can therefore submit fewer than 512 tokens.

The usual eviction path remains available when neither qualifies, when the original request is no wider than the first tier, and in speed priority. Packed probes do not request eviction. The candidate leaves the predictor, static and reclaim charges, safety factors, retry limits and rejection path unchanged. It excludes the Phase 2 predictor and upstream [#4501](https://github.com/jundot/omlx/pull/4501) and [#6848](https://github.com/jundot/omlx/pull/6848).

## Repeated sequence

We started fresh servers in A, T, T, A order with separate homes, authenticated loopback endpoints, empty 16 GB caches, offline model weights and the safe guard enabled. Each server warmed Inkling-2-Mini-oQ4e-mtp and Gemma-4-26B-A4B-it-oQ2h-fp16. Context priority, MTP and Inkling thinking were enabled. No pinning or idle timeout. Sizing and backpressure used the lesser of the live safe target and 32.190 GiB. This is a tighter historical sizing target, distinct from process footprint. Staging the other local weights overlapped the start of the first A run.

All four servers received the same synthetic sequence at temperature zero. We waited for each asynchronous cache store before the next request in this sequence. The 2,958-token seed and the 8,610-token target each generated 3,072 tokens. The 17,090 and 5,784 prompts each generated 256. The three post-seed requests restored 2,048, 0 and 2,048 tokens respectively. We checked token digests, restored lengths, forward widths and KV progress.

| Run | Input | First token (s) | Prefill (tokens/s) | Generation (tokens/s) | Elapsed (s) | Peak footprint (GiB) | Models left |
|---|---:|---:|---:|---:|---:|---:|---:|
| A1 | 8,610 | 7.21 | 910.28 | 94.16 | 39.848 | 29.446 | 1 |
| A1 | 17,090 | 17.57 | 972.52 | 59.69 | 21.879 | 22.337 | 1 |
| A1 | 5,784 | 3.8 | 983.08 | 67.66 | 7.592 | 21.601 | 1 |
| T1 | 8,610 | 6.88 | 953.34 | 98.96 | 37.94 | 29.425 | 2 |
| T1 | 17,090 | 18.26 | 935.78 | 59.66 | 22.57 | 29.191 | 2 |
| T1 | 5,784 | 4.0 | 933.45 | 67.77 | 7.787 | 29.67 | 2 |
| T2 | 8,610 | 6.88 | 953.64 | 97.0 | 38.564 | 29.413 | 2 |
| T2 | 17,090 | 18.3 | 933.76 | 59.3 | 22.635 | 29.143 | 2 |
| T2 | 5,784 | 4.0 | 933.34 | 68.55 | 7.744 | 29.636 | 2 |
| A2 | 8,610 | 7.21 | 909.8 | 94.49 | 39.737 | 29.525 | 1 |
| A2 | 17,090 | 17.58 | 972.04 | 59.49 | 21.902 | 22.357 | 1 |
| A2 | 5,784 | 3.8 | 982.46 | 68.6 | 7.542 | 21.564 | 1 |

Physical peak is the maximum process footprint sampled about every 10 ms during a request. Active rise is the increase above the forward's starting MLX active allocation. Tracker growth includes attributable pool bytes. These counters differ. Side-by-side peak comparisons after baseline unloads Gemma include a residency difference.


Both A runs requested eviction on the 8,610-token target and paused twice more on the 17,090-token prompt after Gemma had already gone. Both T runs completed all four requests with both models resident and zero eviction pauses. The original target reached its first token 0.33 s sooner on T in both pairs. The 17,090-token follow-up cost about 0.7 s more to first token.

The 103-token and 231-token tails from [Phase 3](inkling-prefill-sizing-before-eviction-089-20261227.md) both recurred. On each T run the 512-token tier passed. At the first tail T priced 512 at 5.167 GiB. Actual growth was 1.477 GiB with 1.254 GiB active rise. At the second it priced 512 at 3.404 GiB. Boundary spreading produced a 448-token forward priced at 2.979 GiB, with 1.454 GiB growth and 1.293 GiB active rise. In T1 usage was only 0.358 GiB below the soft watermark on the second decision. Other background loads could change the branch taken. Reclaim contributed zero throughout these sequences.

## Longer residency check

A2 and T2 continued in the same processes after 25 seconds idle. We sent eight additional synthetic inputs, varying the prefix each time, cycling through the four lengths twice with 256 generated tokens each. None restored cached tokens. Another 25 seconds idle followed.

| Measurement | A2 | T2 |
|---|---:|---:|
| Resident models throughout the extra requests | 1 | 2 |
| Total time in eight requests (s) | 99.176 | 103.921 |
| Mean first-token latency (s) | 8.586 | 9.036 |
| Mean prefill (tokens/s) | 1,003.96 | 956.60 |
| Mean generation (tokens/s) | 68.01 | 65.67 |
| Maximum footprint during extra requests (GiB) | 23.107 | 30.033 |
| Footprint at first / second idle (GiB) | 16.520 / 16.656 | 25.576 / 25.708 |
| Active at first / second idle (GiB) | 15.641 / 15.681 | 24.386 / 24.426 |
| Pool at first / second idle (GiB) | 0 / 0 | 0 / 0 |

T2 spent 4.8% longer on the eight requests with both models loaded. This comparison excludes any later reload on A2. Both processes gained 0.040 GiB active between idle observations. One short extension per build cannot resolve the sustained-growth question in [#5539](https://github.com/jundot/omlx/issues/5539).

## Overlapping interactive requests under pressure

Four additional processes warmed both models and ran a 2,958-token seed with a 256-token output cap. We started a 512-token synthetic Gemma chat with streaming enabled and sent the Inkling request immediately after the first content arrived. Both ran under the tighter 32.190 GiB sizing target for the paired requests. The inputs matched across builds. Gemma stopped after 189 tokens in each trial. Inkling generated 256 tokens. Each pair used a fresh process. The 8,610 case ran T then A and the 17,090 case A then T.

| Inkling input | Build | Client overlap (s) | Longest Gemma output gap (s) | Inkling first token (s) | Inkling prefill / generation (tokens/s) | Pair elapsed (s) | Peak footprint (GiB) | Models left |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 8,610 | A | 5.445 | 0.418 | 9.79 | 670.37 / 71.20 | 13.861 | 29.596 | 1 |
| 8,610 | T | 5.044 | 0.374 | 9.46 | 693.53 / 66.66 | 14.191 | 29.487 | 2 |
| 17,090 | A | 5.590 | 0.326 | 20.73 | 824.45 / 61.42 | 25.379 | 29.518 | 1 |
| 17,090 | T | 5.133 | 0.380 | 20.65 | 827.67 / 62.00 | 25.259 | 29.857 | 2 |

We counted 27–28 content-bearing stream events during each Inkling prefill. The gap is the longest interval between such events in the Gemma stream. This confirms client overlap and output progress. It cannot establish simultaneous Metal execution. Gemma's first token took 0.87 s on the first T trial and 0.46 s in the other three. There is no consistent pair latency win in these single observations.

The longer pair triggered an eviction pause on both builds while Gemma was active. A 448-token step exceeded the target after the 103-token tail. It was already narrower than the first tier, so T preserved the pause. Gemma finished normally. A then requested headroom again and lost idle Gemma. T kept it through the rest of prefill. On the 8,610 case A's pause came after Gemma finished. T needed no pause. **Neither overlapping trial invoked the second tier.** The 1,024-token checks on T came after the stream ended. The paired tests exercise real contention, but the smaller tier's positive evidence comes from the repeated sequential trials.

## Tighter pressure and guard boundaries

For an aligned 8,610-token request after the shorter 256-output seed, we reduced only the sizing and backpressure target to 28 GiB after the cache store. A requested idle eviction immediately. T started with usage of 26.037 GiB, below a 26.499 GiB soft watermark. The first tier cost 3.603 GiB, the second 1.801 GiB. T submitted 512 tokens. Growth was 1.818 GiB, **16.68 MiB more than forecast**, and active rise was 1.431 GiB. By the next step usage was 26.214 GiB and 512 tokens were priced at 2.363 GiB. T requested eviction and resumed. Both completed with one model and first-token times of 7.07 s (A) and 7.13 s (T).

Both processes already had physical footprints above the imposed target when the request began. The 29.135 GiB A and 29.020 GiB T process peaks occurred before the first forward. From the first forward onward sampled peaks were 21.897 and 27.863 GiB respectively. These measurements do not establish a hard physical ceiling.

With synthetic scheduler counters we checked the decision boundary without deliberately exhausting GPU memory. T chose each tier with exactly enough whole-byte headroom in its test case. Removing one byte triggered eviction in the corresponding case. T admitted the smaller tier one byte below the soft watermark and requested eviction at equality. Speed priority, fixed reclaim, an observed floor and a narrower over-budget request preserved eviction. With no headroom after reclaim both builds exhausted two pauses and rejected the 32-token floor with `PrefillMemoryExceededError`.

## Five-model Hindsight control

The deployed-tree comparison used isolated copies of the Hindsight configuration and the existing Gemma-4-26B-A4B-it-oQ4h-fp16, gemma-4-E4B-it-oQ8e-fp16, hs-decide-1-flash, hs-embed-1 and hs-rerank-1 weights on the Ultra. Both processes used the live safe guard. Clients sent only synthetic requests to the isolated API. Each build received warmups, solo chats, a pair of concurrent 8,610-token chats, a batch of two chats plus embedding, reranking and decision requests, and a final solo chat. Both decision calls per build identified the expected model.

| Measurement | A | T |
|---|---:|---:|
| Successful calls | 15/15 | 15/15 |
| Models resident from warmup through idle | 5 | 5 |
| Concurrent pair elapsed (s) | 19.713 | 19.853 |
| Pair first-token latency (s) | 7.31 / 15.04 | 6.94 / 15.07 |
| Pair peak footprint (GiB) | 31.094 | 31.375 |
| Five-call batch elapsed (s) | 11.325 | 11.358 |
| Batch peak footprint (GiB) | 27.955 | 28.001 |
| Batch 26B prefill / generation (tokens/s) | 1,096.66 / 73.91 | 1,095.26 / 73.43 |
| Footprint after last chat / after 25 s idle (GiB) | 26.264 / 25.509 | 26.273 / 25.518 |
| MLX active / pool at idle (GiB) | 23.680 / 0 | 23.680 / 0 |

All 150 sizing calls fit without intervention. The largest generic reclaim charges were 0.540 GiB on A and 0.077 GiB on T. Each cleared at the next recorded step on its model and did not dominate that forecast. Process-wide MLX counters cannot attribute concurrent allocations precisely to individual models. These data do not demonstrate a Hindsight performance benefit or confirm a reclaim bug.

## Validation and limitations

The new parameterized regression raised `_PrefillEvictionNeeded` on both inputs before the change. T returned exactly 1,024 and 512 without spending a retry. All 288 focused prefill, boundary, tracker, eviction progress and memory guard tests passed on each native candidate build. The deployed-tree candidate passed 20 scheduler freshness tests.

The deployed-tree T default suite finished with **20,000 passed, 191 failed, 1,618 skipped and 102 deselected**. All 191 failing IDs matched the [previous unchanged-tree rerun](documented-memory-problems-to-monitor.md#wider-regression-check) exactly. The baseline comparison covered the previously failed IDs only. The full suite remains red.

All 98 inference calls across 12 servers returned HTTP 200. There was no live guard rejection, timeout, logged server error or observed GPU hang. Each server reported the same nonzero Metal queue across its instrumented engines. All shut down and temporary weight copies, settings, links and SSD caches were removed. Production was unchanged. We accessed no real Hindsight memories, initiated no paid workloads and published nothing upstream. We did not evaluate answer quality.

The cold predictor remains a separate risk. The first 2,048-token Inkling seed step on all ten two-model servers forecast 0.122 GiB with 5.016–5.199 GiB tracker growth and 4.155 GiB active rise. Warmup prompts had supplied no eligible rate. The two-tier change cannot correct a full step that is wrongly forecast to fit.

## Recommendation

Keep the MacBook dedicated to Hindsight and the Ultra to interactive traffic. T is a promising downstream candidate for workloads that require both models resident. Before considering deployment, run a longer synthetic soak with repeated overlapping arrivals and varying available memory. Track post-idle memory drift, stream gaps, rejection and eviction frequency, model reload time and actual growth after small-tier decisions. Check the cold predictor independently. We did not measure how much reload time T saves. Keeping both models resident reduced throughput in the eight-request comparison.

These results are consistent with the width effect in [#4057](https://github.com/jundot/omlx/issues/4057). Generic reclaim did not drive the repeated eviction, so the evidence for [#5223](https://github.com/jundot/omlx/issues/5223) and #4501 is unchanged. Defer #6848 given no reproduced admission rejection and its proposed 300-second wait consuming the nominal Hindsight LLM timeout. These warm-model runs leave cross-model load admission [#1970](https://github.com/jundot/omlx/issues/1970) and longer-term shared queue reliability [#4224](https://github.com/jundot/omlx/issues/4224) open.

<details>
<summary>Isolated T source and regression diff</summary>

Only documentation was committed. SHA-256 of the following unified diff, including a final LF, is `4ed83ebc87b0863dfec95b6c432d1de4057ce6943d5c785a52a6a1ec1747c94e`.

```diff
--- a/omlx/scheduler.py
+++ b/omlx/scheduler.py
@@ -6043,26 +6043,42 @@
             maybe_raise_eviction = getattr(
                 self, "_raise_prefill_eviction_if_available", None
             )
-            # A probe only prices the chunk: no eviction pause or notice.
+            headroom = max(target - current, 0)
+            limit = requested
             if callable(maybe_raise_eviction) and not probe:
-                maybe_raise_eviction(
-                    request_id=request_id,
-                    current=current,
-                    target_cap=target,
-                    predicted_transient=int(per_token * requested),
-                    requested_tokens=requested,
-                    reason="adaptive_prefill_throttle",
-                )
+                tier, small = self._PREFILL_STEP_TIERS
+                tier = max(tier, min_chunk)
+                can_resize = not self._prefill_speed_priority and requested > tier
+                if not can_resize or self._admission_transient_bound(
+                    tier, kv_len, gathered_core=gathered_core
+                ) > headroom:
+                    if (
+                        can_resize
+                        and current < soft_watermark
+                        and min_chunk <= small
+                        and self._admission_transient_bound(
+                            small, kv_len, gathered_core=gathered_core
+                        ) <= headroom
+                    ):
+                        limit = small
+                    else:
+                        maybe_raise_eviction(
+                            request_id=request_id,
+                            current=current,
+                            target_cap=target,
+                            predicted_transient=int(per_token * requested),
+                            requested_tokens=requested,
+                            reason="adaptive_prefill_throttle",
+                        )
             if self._prefill_speed_priority:
                 # Speed priority: never shrink. Idle-model eviction above
                 # still gets its chance to free memory; beyond that, the
                 # pre-chunk guard and the post-chunk memory check abort
                 # cleanly instead of crawling at floor-size chunks.
                 return requested
-            headroom = max(target - current, 0)
             n_fit = Scheduler._largest_fitting_prefill_chunk(
                 self,
-                requested,
+                limit,
                 min_chunk,
                 headroom,
                 kv_len,
--- a/tests/test_prefill_oom_graceful.py
+++ b/tests/test_prefill_oom_graceful.py
@@ -227,6 +227,20 @@
     assert _call(ns, 2048, probe=True) < 2048
     assert request.prefill_eviction_retries == 0
     assert ns._throttle_notified_requests == set()
+
+
+@pytest.mark.parametrize("used,rate,expected", [(26, 3, 1024), (23, 10, 512)])
+def test_adaptive_throttle_sizes_before_eviction(used, rate, expected):
+    ns = _throttle_ctx(current=used * _GB, hard=36 * _GB, samples_bpt=rate * 1024**2)
+    ns._fake_current = used * _GB
+    request = SimpleNamespace(prefill_eviction_retries=0)
+    ns.requests = {"r": request}
+    ns._raise_prefill_eviction_if_available = (
+        Scheduler._raise_prefill_eviction_if_available.__get__(ns, Scheduler)
+    )
+
+    assert _call(ns, 2048, kv_len=4096) == expected
+    assert request.prefill_eviction_retries == 0
 
 
 def test_adaptive_throttle_requests_eviction_before_shrinking():
```

</details>
