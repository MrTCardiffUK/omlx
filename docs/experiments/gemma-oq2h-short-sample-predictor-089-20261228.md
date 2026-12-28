# Gemma 4 26B on oMLX 0.8.9 · Short prefill samples can evict idle models

28 December 2026 · Stage 15 · [Downstream watchlist](documented-memory-problems-to-monitor.md) · [Stage 14 scheduling measurements](gemma-oq2h-prefill-fairness-089-20261228.md)

**On a 64 GiB M1 Max, a 64-token observation caused oMLX to evict three idle models before the next 1,024-token step.** Both baseline trials did this. Both candidate trials kept all four models resident through the same sequence. The candidate reduced the first forecast from 11.16 GiB to about 5.74 GiB. The step actually added 1.18–1.24 GiB to the tracker. This demonstrates avoidable eviction under the test ceiling. The remaining overestimate is substantial.

The production MacBook has the prefill guard off. This change cannot explain the [guard-off Hindsight timeouts](hindsight-oq2h-contention-089-20261227.md). The [original Inkling eviction](prefill-reclaim-4501-089-20261226.md) also remains unresolved. The experimental patch below is for review. No serving code or settings changed on either Mac.

## Why the decision changes

The generic [scheduler](https://github.com/jundot/omlx/blob/v0.8.9/omlx/scheduler.py) compares a static estimate, a moving average of bytes per token (EWMA) and the last eligible step's growth per token. It applies the existing 1.3 safety factor and accounts separately for recent reclaim. Under context priority, a positive 64-token measurement qualifies when the minimum is 32. The six-token tail that followed it did not replace that rate.

The 64-token sample grew by about 0.537 GiB. Multiplying the entire measurement by 16 and applying the margin gave 11.16 GiB for 1,024 tokens. About 9.2 GiB was available under the sizing target. The EWMA term was about 4.43 GiB, static was 0.112 GiB and reclaim was zero. The adaptive sizing path requested eviction before reducing the step. Baseline unloaded embedding, reranking and decision engines. The candidate ran the full step with them still present.

The patch changes only the last-sample term for a step wider than the last observation and no wider than a previously measured step in that execution history. Let **n** be the requested width, **l** the last eligible width, **d** its growth, **D** the largest eligible growth so far at any width and **r** the current EWMA in bytes per token. Before the safety factor, the new last-sample contribution in bytes is

```text
min(n × d / l, D + (n − l) × r)
```

The second expression retains the largest measured total and charges the extra tokens at the smoothed rate. It requires no calibration table or tuned constants. The existing EWMA, static estimate, reclaim term, admission floor, outlier owner check, flat-overhead path and guard limits remain in place. The raw rate for an active owner's outlier can still be reduced within the covered range. That needs specific safety review. The new history fields reset with each dense or gathered history.

## Reproduction

- Apple M1 Max, 64 GiB, macOS 27.2.1, Python 3.11.18, MLX 0.32.5, mlx-lm 0.32.3.dev8+g0d4d3d04f and mlx-vlm 0.8.1. Downstream oMLX 0.8.9 snapshot `e9ceb1d67d1f85db55610fab549e8e522b4dc5ca`, tree `bce0c693826e77b2eff1c2880f9ecbb6d3ee0021`. All 721 Python files matched the installed package before copying. Each isolated server used its own copy with the native kernels.
- Start a fresh loopback server for each arm with an empty private cache. Use `--memory-guard-gb 23` for both arms. The observed sizing target was 21.85 GiB. This deliberately constrained the scheduler without forcing host pressure. Check that all requests report an enabled guard. Use eight scheduler slots, context prefill priority, balanced concurrent priority, decode fairness on and chunked prefill off.
- Warm `hs-embed-1`, `hs-rerank-1`, `hs-decide-1-flash` and `Gemma-4-26B-A4B-it-oQ2h-fp16`. Use an 18-token chat warm-up at temperature zero and exclude it from timed results. Confirm four loaded engines.
- Replay the [Stage 14 synthetic service ledger](gemma-oq2h-prefill-fairness-089-20261228.md) with one event per call, a unique prefix per request and padding to the exact chat-template lengths below. Use one shared permit and issue calls sequentially. Retain uses JSON, temperature 0.1 and a 64,000-token limit with a 300 s attempt. Reflect uses temperature 0.9, no explicit output limit, a 60 s attempt and a 120 s outer deadline. Both use non-streaming responses, thinking disabled, top-p 0.95 and top-k 64. These are local provider calls with the permit harness. No Hindsight data or production traffic was used.
- Send Retain 2,048, Reflect 1,095, Retain 2,048, Reflect 1,104, Retain 2,048, Reflect 1,065, Retain 2,048 and Reflect 4,096. Verify the eligible widths 64, 73 and 34 before the next 1,024-token steps. Record loaded engines after each call. Then call each helper once sequentially, wait five seconds and sample idle memory before shutdown. The request payload hashes matched across trials. All timed prompts reported zero cached tokens.

## Matched results

A is unchanged 0.8.9 and B includes only the diff below. Trials ran in the order shown. Helper time covers the final three calls, including any reloads. Unloads exclude normal shutdown. Prompt and generation rates divide the respective token totals by the sum of server-reported durations, including stalls that affect prompt time. Host timings include request overhead.

| Trial | Helper unloads | Chat sequence (s) | Helper calls (s) | Prompt tokens/s | Generated tokens/s | Process peak (GiB) | Active peak (GiB) | Idle footprint (GiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 | 3 | 30.856 | 5.204 | 624.33 | 50.76 | 13.861 | 11.921 | 12.263 |
| B1 | 0 | 28.991 | 0.060 | 675.88 | 50.57 | 14.284 | 12.230 | 12.286 |
| B2 | 0 | 29.040 | 0.062 | 674.71 | 50.47 | 14.463 | 12.230 | 12.264 |
| A2 | 3 | 30.862 | 5.239 | 624.58 | 50.57 | 13.871 | 11.913 | 12.281 |

Keeping helpers resident cost up to 0.60 GiB more sampled process memory during the chat sequence. The first affected Retain took 5.233–5.263 s on A and 3.768–3.769 s on B. Time to first token fell from 4.46–4.48 s to 2.98 s. Each A run generated 267 tokens and each B run generated 266. The sample is too small to establish a general throughput gain.

| Last eligible width | A forecast for 1,024 (GiB) | B forecast for 1,024 (GiB) | B tracker growth (GiB) | B MLX peak active rise (GiB) | Observed action |
|---:|---:|---:|---:|---:|---|
| 64 | 11.161 | 5.730–5.741 | 1.176–1.235 | 0.937 | A evicted all helpers. B retained them. Both ran 1,024. |
| 73 | 8.505 | 5.609–5.633 | 1.176 | 0.937 | Both ran 1,024. A already had fewer models. |
| 34 | 14.789–14.790 | 7.573–7.591 | 1.176–1.208 | 0.937 | A retried and ran 512. B ran 1,024. |

Process peaks are maxima of roughly 50 ms samples over the eight calls. MLX active rise uses a peak reset immediately before each forward. Tracker growth also includes attributable pool bytes. The scheduler's current usage, process footprint and MLX active bytes measure different things. Adding the forecast to the first decision's current usage gave about 23.81 GiB on A and 18.41 GiB on B against the same 21.85 GiB target. The measured step on A occurred **after** eviction. B verifies that the step fitted with all four engines present.

Each A run had four eviction consultations and three helper unloads. Each B run had zero of either. All 32 timed chat calls completed, all 16 Retain responses parsed as JSON and all 12 final helper calls returned HTTP 200. There were no timed errors, timeouts, aborts, queue-sharing failures or observed Metal faults. The five-second idle sample showed the four models loaded again in every arm, 10.752 GiB MLX active and zero cached pool bytes. Swap usage did not increase. Host pressure remained normal. This short recovery check cannot assess sustained growth.

There were 27 measured forwards per A run and 26 per B run. Both arms underestimated tracker growth on 12 forwards per run, including short tails and cold estimates. No reduced prediction in the matched traces fell below measured tracker growth or peak active rise. Reclaim debt was zero throughout. Replaying the first A history through the scheduler with 4, 9 and 13 GiB left under the target requested eviction on both builds at 4 GiB, only on A at 9 GiB and neither at 13 GiB. Those three checks used mocked usage and the real sizing method.

## Replay and limits

The exploratory comparison used signed observations from earlier synthetic traces in sequence, without looking ahead. Each process and engine load had private history. We first tried capping the measured rate projection at the largest previous total growth times 1.3 within observed widths, retaining the static and reclaim protections. That introduced eight new growth underestimates on the MacBook and 21 on the Ultra. We rejected it before live testing. Several variations informed the final rule, so this archive is development evidence. The four fresh trials above followed the choice of rule.

| Archive | Forwards | Reduced forecasts | Mean absolute growth error A → B (GiB) | Growth underestimates A → B | Mean absolute active-rise error A → B (GiB) |
|---|---:|---:|---:|---:|---:|
| M1 Max Gemma, Phases 8–12 | 2,041 | 119 | 1.2251 → 1.1160 | 725 → 725 | 1.2686 → 1.1594 |
| M2 Ultra, [Phase 7 archive](inkling-offline-prefill-replay-089-20261227.md) | 4,282 | 43 | 1.4284 → 1.4248 | 1,309 → 1,309 | 1.8060 → 1.8024 |

- The MacBook set includes warm-up and auxiliary forwards from 16 runs, excluding seeds and pilots. It therefore has different denominators from earlier timed-only reports. We checked last widths and debt against the traces, reconstructed the rate history with the actual tracker, and verified that the original rate, static and reclaim terms reproduced the logged forecasts within two bytes. No reduced forecast depended on a missing static term. The [Phase 8](hindsight-oq2h-contention-089-20261227.md) 64 → 1,024 projection went from 23.550 to 11.164 GiB for 1.277 GiB growth. The [Phase 11](hindsight-oq2h-visibility-089-20261227.md) 73 → 951 projection fell from 42.455 to 7.298 GiB for 0.676 GiB growth. That second case included an outlier belonging to an active prefill.
- The Ultra comparison includes both calibration and scoring sets from Phase 7. It used the patched 0.8.9 predictor with the recorded static estimates and the original tracker inputs. Eleven invalid active counter pairs were excluded from active-rise scoring. At the [8,610-token Inkling decision](prefill-reclaim-4501-089-20261226.md), both builds priced 7.257 GiB against 5.894 GiB remaining. The EWMA dominated. Only two of 233 recorded consultations changed from over budget to fitting. None of the 24 [two-tier soak](inkling-prefill-soak-089-20261227.md) eviction decisions changed to fitting. A replay cannot predict how many unloads would occur in a new live sequence.
- No new or worsened growth or active-rise miss appeared in either archive with the final rule. Existing worst growth shortfalls remained 2.322 GiB on the MacBook and 5.098 GiB on the Ultra. A previously seen width does not guarantee that the next step has comparable allocation needs. Longer context, a new execution cost or overlapping work could make the reduced charge unsafe.

## Validation and upstream relevance

The new test returned **160 instead of 1,024** before the change and passed after it. All 843 prior tests in the focused selection passed on both builds. The 844 candidate tests covered the tracker, sizing, preflight, guard, eviction progress, memory monitor, enforcer, HTTP error mapping, QSA, boundary handling, chunked scheduling and fairness. Both runs reported a Pydantic deprecation warning. The full suite and upstream main were not tested. A setup attempt at a different ceiling failed because two diagnostic wrappers called each other. The duplicate wrapper was removed before starting the four matched trials. The failed pilot is excluded. All private servers stopped and their cache directories, temporary credentials and model links were removed.

This is evidence for the short-to-long effect in [#5223](https://github.com/jundot/omlx/issues/5223) and one contributor to [#4057](https://github.com/jundot/omlx/issues/4057). [#4501](https://github.com/jundot/omlx/pull/4501) changes reclaim accounting, [#6617](https://github.com/jundot/omlx/pull/6617) concerns speed priority, [#7081](https://github.com/jundot/omlx/pull/7081) profiles Mistral Large 5 and [#7089](https://github.com/jundot/omlx/pull/7089) concerns throttle step selection. None was combined with this experiment. No admission rejection occurred that would exercise [#6848](https://github.com/jundot/omlx/pull/6848). Cross-model queueing, Inkling growth and GPU queue regressions remain separate investigations.

**Keep this candidate isolated.** Next, validate the active-outlier case and long-context changes with overlapping synthetic requests, first comparing prices without changing live decisions. Check the current upstream code before proposing a port. Keep the [Stage 13 configuration](documented-memory-problems-to-monitor.md#stage-13) in place. No upstream submission, production change or paid workload was made.

<details>
<summary>Isolated 0.8.9 source and regression diff</summary>

The following diff passes `git apply --check` against the downstream snapshot. Git blob IDs of all three original files matched upstream v0.8.9. The diff is included here for review and has not been applied to the serving branch.

```diff
--- a/omlx/prefill_transient_tracker.py
+++ b/omlx/prefill_transient_tracker.py
@@ -24,6 +24,8 @@
     samples: int = 0
     last_delta_bytes: int = 0
     last_n_tokens: int = 0
+    widest_tokens: int = 0
+    largest_growth_bytes: int = 0
     # Request that measured the last sample when the EWMA rejected it.
     outlier_owner: str | None = None
     observed_max_bytes: int = 0
@@ -172,6 +174,20 @@
         history.samples += 1
         history.last_delta_bytes = transient_bytes
         history.last_n_tokens = n_tokens
+        history.widest_tokens = max(history.widest_tokens, n_tokens)
+        history.largest_growth_bytes = max(history.largest_growth_bytes, transient_bytes)
+
+    def last_rate_for(self, gathered_core: bool, n_tokens: int) -> float:
+        """Limit extrapolation of a short sample within previously seen widths."""
+        history = self._history(gathered_core)
+        last = history.last_n_tokens
+        if not last:
+            return 0.0
+        rate = history.last_delta_bytes / last
+        if last < n_tokens <= history.widest_tokens:
+            extra = (n_tokens - last) * history.ewma_per_token
+            return min(rate, (history.largest_growth_bytes + extra) / n_tokens)
+        return rate
 
     def observe_flat_overhead(
         self,
--- a/omlx/scheduler.py
+++ b/omlx/scheduler.py
@@ -5503,19 +5503,15 @@
             recent_reclaim = tracker.recent_reclaim_bytes
             if ewma > 0:
                 per_token = max(per_token, ewma)
-            last_n_tokens = tracker.last_n_tokens_for(gathered_core)
-            last_delta_bytes = tracker.last_delta_bytes_for(gathered_core)
+            measured = tracker.last_rate_for(gathered_core, n_tokens)
             # Charge an EWMA outlier only while its own prefill runs. Once
             # admission rejects every full step, nothing else replaces it.
             owner = tracker.outlier_owner_for(gathered_core)
             if owner is not None:
                 request = self.requests.get(owner)
                 if request is None or request.status != RequestStatus.WAITING:
-                    last_delta_bytes = 0
-            if last_n_tokens > 0 and last_delta_bytes > 0:
-                measured = last_delta_bytes / last_n_tokens
-                if measured > 0:
-                    per_token = max(per_token, measured)
+                    measured = 0.0
+            per_token = max(per_token, measured)
         base_prediction = per_token * n_tokens * self._PREFILL_TRANSIENT_SAFETY
         reallocation_prediction = (
             static_per_token * n_tokens * self._PREFILL_TRANSIENT_SAFETY
--- a/tests/test_prefill_oom_graceful.py
+++ b/tests/test_prefill_oom_graceful.py
@@ -531,6 +531,17 @@
 # --------------------------------------------------------------------------
 
 
+def test_short_prefill_does_not_throttle_a_previously_measured_width():
+    ns = _throttle_ctx(current=0, hard=4 * _GB)
+    ns._fake_current = 0
+    ns.requests = {"r": SimpleNamespace(status=RequestStatus.WAITING)}
+    tracker = ns._prefill_transient_tracker
+    tracker.update(1024, _GB, request_id="r")
+    tracker.update(64, _GB, request_id="r")
+
+    assert _call(ns, 1024) == 1024
+
+
 def test_predicted_transient_takes_max_and_applies_safety():
     """The predictor takes the MAX of measured-last / EWMA / static and applies
     the safety factor — so it can't underestimate at growing kv_len."""
```

</details>
