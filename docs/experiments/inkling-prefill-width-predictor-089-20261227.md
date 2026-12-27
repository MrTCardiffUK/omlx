# Does a width-aware prefill estimate keep Gemma resident?

27 December 2026 · Downstream oMLX 0.8.9 · M2 Ultra, 64 GiB, macOS 27.2 · [Prefix study](inkling-prefill-prefix-boundaries-089-20261226.md) · [Memory watchlist](documented-memory-problems-to-monitor.md)

**Partial result. Keep production split.** The candidate prevented two idle Gemma evictions at the 33.751 GiB target, saving about 0.5 s to first token. It still evicted Gemma on both reproductions at 32.190 GiB. The first large prefill with no history was severely underestimated on both builds. This candidate is unsuitable for deployment.

## What changed

A is unchanged. W is an isolated experiment. In each dense or gathered tracker history, W remembers the widest accepted chunk and the largest accepted absolute growth. They need not come from the same chunk. At a width already covered by that range, W caps the larger of the moving-average and last-sample projections at the largest growth before applying the existing 1.3 safety factor. The raw rates still update. W leaves wider requests and the step after a rejected rate sample alone. It preserves the static lower bound, flat-overhead path, static-plus-reclaim comparison, floor, backpressure and eviction order. Neither [#4501](https://github.com/jundot/omlx/pull/4501) nor [#6848](https://github.com/jundot/omlx/pull/6848) was included.

The experiment used the original contention tree `24b1523ca39d250311593e483298c327452a725f` with its Python 3.12 native build for Inkling, and deployed tree `bce0c693826e77b2eff1c2880f9ecbb6d3ee0021` with its Python 3.11 native build for the five-model test. The original scheduler, tracker and prefill test files matched byte for byte across trees. The same three-file diff applied to both. The branch containing this report is for documentation. No serving source changed there.

## Replay before inference

We replayed the recorded static term and actual deltas from the prefix study through the scheduler in time order, pricing each step before updating either history. Across 86 target forwards, 37 forecasts changed. Mean absolute error against growth including attributable pool memory fell from 1.583 to 1.371 GiB. Against the rise in peak MLX active memory it fell from 2.310 to 2.098 GiB. The count below measured growth stayed at 22 and the count below active rise stayed at one. All 54 Inkling warmup and seed prices were unchanged. No new underprediction appeared in that replay. These observations were used to choose the rule.

## Matched Inkling runs

Each server used a fresh authenticated loopback endpoint, isolated settings, empty 16 GB cache, safe memory guard and context priority. Warmups loaded Inkling-2-Mini-oQ4e-mtp and Gemma-4-26B-A4B-it-oQ2h-fp16, with neither pinned and no idle timeout. Inkling used MTP and thinking. All Inkling targets shared one verified 8,610-token synthetic input, temperature zero and 256 output tokens. Seeded cases waited for the asynchronous cache store. We checked restored tokens and forward widths. The five-model weight transfer overlapped parts of the first series. The repeated 33.751 GiB pairs ran after staging finished.

- **Aligned** and **split** used a 2,958-token seed ending in a 909-token forward. Both restored 2,048 tokens. The split shared 2,884 tokens and processed 836 + 1,212 before its first full step. Both used the historical 32.190 GiB ceiling.
- **Deep** used a 5,006-token seed ending in 909, then restored 4,096 tokens. We ran the live guard first and repeated with a ceiling of 33.751 GiB, the [previous live eviction target](inkling-prefill-prefix-boundaries-089-20261226.md). Each ceiling was the lesser of that value and the live target. **Cold** used the live guard with no seed and no eligible Inkling rate sample after warmup.

The table shows the first 2,048-token target step, before any eviction or retry. Projected peak is scheduler current usage plus the forecast. Growth is the tracker delta including attributable pool bytes. Active rise is the MLX peak above the step's starting active memory. Physical peak is the maximum process footprint sampled about every 10 ms over the entire target, including any period before eviction. All memory columns are GiB. These counters have different baselines. A forward executed **after** eviction cannot establish what the peak would have been with both models resident.

| Case | Build | Current | Forecast | Projected | Target | Growth | Active rise | Physical peak | Models left |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Aligned | A | 26.037 | 7.205 | 33.242 | 32.190 | 4.881 | 3.806 | 29.040 | 1 |
| Aligned | W | 26.036 | 6.527 | 32.563 | 32.190 | 4.863 | 3.806 | 29.052 | 1 |
| Split | W | 26.304 | 6.521 | 32.825 | 32.190 | 4.865 | 3.602 | 29.446 | 1 |
| Split | A | 26.423 | 7.154 | 33.577 | 32.190 | 4.873 | 3.602 | 29.546 | 1 |
| Deep live | W | 26.060 | 6.663 | 32.723 | 33.681 | 4.863 | 3.806 | 31.053 | 2 |
| Deep live | A | 26.029 | 7.960 | 33.990 | 34.275 | 4.898 | 3.806 | 31.028 | 2 |
| Cold | A | 25.397 | 0.122 | 25.519 | 34.441 | 4.844 | 3.866 | 31.028 | 2 |
| Cold | W | 25.399 | 0.122 | 25.521 | 33.748 | 4.839 | 3.866 | 31.022 | 2 |
| Deep fixed 1 | A | 26.158 | 7.960 | 34.119 | 33.751 | 4.863 | 3.806 | 29.371 | 1 |
| Deep fixed 1 | W | 26.031 | 6.663 | 32.694 | 33.751 | 4.863 | 3.806 | 31.020 | 2 |
| Deep fixed 2 | W | 26.029 | 6.673 | 32.702 | 33.751 | 4.863 | 3.806 | 31.022 | 2 |
| Deep fixed 2 | A | 26.048 | 7.960 | 34.008 | 33.751 | 4.871 | 3.806 | 29.004 | 1 |

## Implications for the guard

- In the aligned W run the raw moving-average and last-rate terms were 6.730 and 7.205 GiB. After the 836 + 1,212 split they were 7.159 and 7.089 GiB. Limiting just the last rate would miss the second effect. Even after bounding both, W exceeded the original target by 0.373 and 0.635 GiB. In both cases the scheduler asked to evict idle Gemma before trying a smaller chunk. The recorded generic reclaim charge was zero.
- Both live deep runs retained Gemma. The baseline target was 34.275 GiB at the decision versus 33.681 for W. The 7.960 GiB baseline forecast came from the preceding 909-token tail. Both arms would have fit at the larger live target. The fixed comparison isolates the effect of the price.
- The four deep runs at 33.751 GiB used A, W, W, A order. A evicted twice and W retained twice. Even substituting the largest starting usage (26.158) into the largest W forecast (6.673) gives 32.831 GiB. The smallest starting usage (26.029) plus A's 7.960 gives 33.989 GiB. Differing starting footprints cannot explain the result. Retaining Gemma cost about 1.65–2.02 GiB of sampled peak relative to the runs that evicted. Both W peaks were close to the unmodified live run that retained Gemma (31.028 GiB).
- Without eligible history the first 2,048-token prefill used a 0.122 GiB static estimate in both builds. The active peak rose 3.866 GiB and tracked growth reached 4.84 GiB. W cannot correct this blind spot. This was a cold predictor with warm model weights.

## Timing

Time to first token (TTFT) and rates come from the server. Elapsed time is client wall time. All 46 synthetic generation requests, including warmups and seeds, returned HTTP 200. Each target reached the 256-token limit. These are individual trials, with no answer-quality comparison or sustained-load claim.

| Case | Build | TTFT (s) | Prefill (tokens/s) | Generation (tokens/s) | Elapsed (s) |
|---|---|---:|---:|---:|---:|
| Aligned | A | 7.03 | 934.03 | 62.71 | 11.12 |
| Aligned | W | 7.02 | 934.73 | 62.01 | 11.16 |
| Split | W | 7.18 | 913.7 | 64.19 | 11.18 |
| Split | A | 7.27 | 903.14 | 62.84 | 11.35 |
| Deep live | W | 4.61 | 979.65 | 62.77 | 8.7 |
| Deep live | A | 4.61 | 980.07 | 63.16 | 8.67 |
| Cold | A | 8.42 | 1022.12 | 63.39 | 12.47 |
| Cold | W | 8.45 | 1019.03 | 64.18 | 12.45 |
| Deep fixed 1 | A | 5.11 | 882.99 | 63.1 | 9.18 |
| Deep fixed 1 | W | 4.61 | 980.1 | 64.09 | 8.61 |
| Deep fixed 2 | W | 4.6 | 980.97 | 63.71 | 8.63 |
| Deep fixed 2 | A | 5.09 | 886.75 | 63.76 | 9.11 |

## Five-model Hindsight check

One fresh process per build used the same isolated Hindsight configuration and locally staged model weights. The five models were Gemma-4-26B-A4B-it-oQ4h-fp16, gemma-4-E4B-it-oQ8e-fp16, hs-decide-1-flash, hs-embed-1 and hs-rerank-1. We used synthetic requests directly against the isolated local API. These runs measure overlapping clients. They cannot establish simultaneous GPU execution or a general speedup.

| Measurement | A | W |
|---|---:|---:|
| Successful API calls including warmups | 15/15 | 15/15 |
| Models after warmup, pair, mixed batch and idle | 5 throughout | 5 throughout |
| Two concurrent 8,610-token chats, elapsed (s) | 19.828 | 19.785 |
| Pair TTFT, first / second (s) | 7.30 / 15.03 | 6.93 / 15.00 |
| Pair peak process footprint (GiB) | 31.375 | 30.815 |
| Five concurrent calls, elapsed (s) | 11.297 | 11.336 |
| Mixed batch peak footprint (GiB) | 28.068 | 27.952 |
| Mixed batch 26B prefill / generation (tokens/s) | 1,103.54 / 73.48 | 1,094.82 / 73.97 |
| 26B solo before / after concurrency (s) | 10.172 / 10.388 | 10.177 / 10.404 |
| Process footprint after final chat / after 25 s idle (GiB) | 26.305 / 25.526 | 26.345 / 25.493 |
| MLX active / pool after 25 s idle (GiB) | 23.680 / 0 | 23.680 / 0 |

There were no eviction requests on this workload. The largest generic reclaim charge was 78.7 MiB on A and zero on W. A's charge followed a negative six-token tail delta. It did not control the next forecast. W did not change reclaim accounting. Both System One calls per build identified the decision model. Neither arm reproduced rejection on admission or a 300-second client timeout.

## Validation and limitations

The new short-tail regression failed on A and passed on W. On each native build the five focused prefill, boundary, tracker, eviction and guard suites passed 287 tests with W. The deployed-tree candidate also passed 20 scheduler freshness cases. The default suite on the deployed-tree candidate finished with **19,999 passed, 191 failed, 1,618 skipped and 102 deselected**. All 191 failure IDs matched the [earlier unchanged-tree rerun](documented-memory-problems-to-monitor.md#wider-regression-check) exactly. Only that earlier set of failures was rerun on baseline. The wider suite remains red.

Replaying the new traces with the recorded static terms, observed growth and request ownership for outliers reproduced all 258 forward prices within two bytes. We priced before observing each delta. Of the 108 forwards in the Inkling/Gemma runs, W lowered 19 forecasts. Of the 150 in the five-model runs it lowered 20. No changed price fell below observed tracker growth. Per-forward MLX peaks are process-wide and unreliable for attribution during overlap. A replay can hold measurements fixed, but cannot simulate the memory trajectory after an eviction decision changes.

Across all 14 servers, each process reported one shared, nonzero Metal queue for its instrumented engines. All shut down, with no observed GPU hang, timeout, rejected request or server error. Temporary weight copies, model links, settings and test SSD caches were removed. Production was unchanged. No real Hindsight memories were accessed, no paid inference was used and nothing was published upstream.

## Recommendation

Keep the MacBook dedicated to Hindsight and the Ultra to interactive inference. W can miss new cost growth with context length, and a past maximum may stay high after a single expensive chunk. It provides no assurance for unseen widths, long contexts or different architectures. There is no basis here to relax the safety factor.

For the original 32.190 GiB failure, test **chunk sizing before idle eviction** as a separate context-priority experiment on A. Offline, the existing `_largest_fitting_prefill_chunk` found 1,728 tokens for aligned A and 1,632 for split A, before secondary watermark clamps. The replay held the full-width static term fixed, below the measured term. A 1,024-token candidate projected 29.640 and 30.000 GiB respectively. These are estimates only. The current eviction-first behavior is explicit and covered by a test. A policy trial would need to check end-to-end latency, later steps, peak pressure, genuine low-memory eviction and rejection, and preserve speed priority. Investigate initial static predictions separately.

This supports a width effect consistent with [#4057](https://github.com/jundot/omlx/issues/4057). No Inkling reclaim charge implicated [#5223](https://github.com/jundot/omlx/issues/5223) or #4501. Defer #6848 given the absence of rejection here and its proposed wait consuming Hindsight's nominal 300-second LLM timeout. The experiments do not settle cross-model load admission (#1970), sustained Inkling growth (#5539), or long-run queue reliability (#4224).

<details>
<summary>Isolated candidate diff, including the regression test</summary>

The SHA-256 of the following unified diff with LF line endings and a final newline is `4fe6cf7446d9517453de5847c359b21e756f8214bccb6d0b23de0ff4c0be3292`.

```diff
--- a/omlx/prefill_transient_tracker.py
+++ b/omlx/prefill_transient_tracker.py
@@ -24,6 +24,9 @@
     samples: int = 0
     last_delta_bytes: int = 0
     last_n_tokens: int = 0
+    widest_tokens: int = 0
+    largest_growth_bytes: int = 0
+    last_rejected: bool = False
     # Request that measured the last sample when the EWMA rejected it.
     outlier_owner: str | None = None
     observed_max_bytes: int = 0
@@ -146,6 +149,7 @@
 
         per_token = transient_bytes / n_tokens
         history.outlier_owner = None
+        history.last_rejected = False
         if history.samples == 0:
             history.ewma_per_token = per_token
         elif per_token > history.ewma_per_token * self._EWMA_OUTLIER_RATIO:
@@ -155,6 +159,7 @@
             # buffer-pool-driven noise) than a real per-token cost jump.
             # last_delta_bytes/last_n_tokens below still record it raw to
             # protect the owner's next chunk.
+            history.last_rejected = True
             history.outlier_owner = request_id
             logger.debug(
                 "PrefillTransientTracker(%s): rejected %.1f-byte/token "
@@ -169,6 +174,11 @@
                 self._EWMA_ALPHA * per_token
                 + (1.0 - self._EWMA_ALPHA) * history.ewma_per_token
             )
+        if not history.last_rejected:
+            history.widest_tokens = max(history.widest_tokens, n_tokens)
+            history.largest_growth_bytes = max(
+                history.largest_growth_bytes, transient_bytes
+            )
         history.samples += 1
         history.last_delta_bytes = transient_bytes
         history.last_n_tokens = n_tokens
@@ -268,6 +278,13 @@
             return 0
         return int(self.bytes_per_token_for(gathered_core) * n_tokens * safety_factor)
 
+    def measured_limit_for(self, gathered_core: bool, n_tokens: int) -> float:
+        """Bound rate extrapolation only within the observed width range."""
+        history = self._history(gathered_core)
+        if n_tokens > history.widest_tokens or history.last_rejected:
+            return float("inf")
+        return history.largest_growth_bytes / n_tokens
+
     def bytes_per_token_for(self, gathered_core: bool) -> float:
         """Return the EWMA for the selected execution regime."""
         return self._history(gathered_core).ewma_per_token
--- a/omlx/scheduler.py
+++ b/omlx/scheduler.py
@@ -5516,6 +5516,10 @@
                 measured = last_delta_bytes / last_n_tokens
                 if measured > 0:
                     per_token = max(per_token, measured)
+            per_token = max(
+                static_per_token,
+                min(per_token, tracker.measured_limit_for(gathered_core, n_tokens)),
+            )
         base_prediction = per_token * n_tokens * self._PREFILL_TRANSIENT_SAFETY
         reallocation_prediction = (
             static_per_token * n_tokens * self._PREFILL_TRANSIENT_SAFETY
--- a/tests/test_prefill_oom_graceful.py
+++ b/tests/test_prefill_oom_graceful.py
@@ -547,6 +547,17 @@
     assert got == pytest.approx(expected_per_token, rel=1e-6)
 
 
+def test_predicted_transient_after_short_tail():
+    ns = _throttle_ctx(current=0, hard=40 * _GB)
+    tracker = ns._prefill_transient_tracker
+    tracker.update(2048, 5 * _GB)
+    tracker.update(909, 5 * _GB // 2)
+
+    assert ns._predicted_chunk_transient(2048, 2048) == (
+        5 * _GB * Scheduler._PREFILL_TRANSIENT_SAFETY
+    )
+
+
 def test_predicted_transient_static_uses_candidate_chunk_size():
     """Static fallback must classify the actual prefill chunk, not query=1."""
     monitor = _monitor(head_dim=256)
```

</details>
