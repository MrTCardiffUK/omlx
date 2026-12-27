# Short prefill measurements after a reload or a shared prefix

27 December 2026 · M2 Ultra, 64 GiB, macOS 27.2 · [Phase 5 soak](inkling-prefill-soak-089-20261227.md) · [Memory watchlist](documented-memory-problems-to-monitor.md)

**Hold the two-tier candidate.** After a Gemma reload, the first short verification measured extra active memory. Scaling that measurement to the next wide forward reproduced both foreground evictions in the capped comparison. A separate Inkling measurement inflated the next forecast inside a single request. The guard sometimes accommodated the inflated forecast by choosing a smaller width. Cold requests also exceeded their forecasts by large margins.

## Gemma after reload

Each row covers two fresh servers. The left value is a 1,024-token Gemma consolidation with a 1,017-token first step and a 512-token Inkling foreground prompt. The right value is a 2,048-token consolidation with a 1,024-token first step and a 2,048-token foreground prompt. Compare down each column within one workload. The capped target was 32.190 GiB. The two live first-step targets were 35.239 and 34.406 GiB.

| Gemma before consolidation | Forecast (GiB) | Measured growth (GiB) | Inkling evictions | Inkling first output (s) | Longest Gemma stream gap (s) |
|---|---:|---:|---:|---:|---:|
| Warm, no verification | 1.553 / 1.590 | 0.713 / 0.698 | 0 | 0.854 / 3.792 | 0.382 / 0.449 |
| Warm, verification | 4.445 / 4.482 | 0.713 / 0.698 | 0 | 0.853 / 3.814 | 0.307 / 0.330 |
| Reload, no verification | 0.111 / 0.112 | 0.896 / 0.884 | 0 | 0.866 / 3.884 | 0.303 / 0.359 |
| Reload, verification | 6.452 / 6.488 | 1.201 / 1.178 | 2 | 4.543 / 7.903 | 1.253 / 1.459 |
| Reload, short prime, verification | 4.466 / 4.475 | 0.757 / 0.698 | 0 | 0.849 / 3.805 | 0.403 / 0.599 |
| Reload, verification at live target | 6.443 / 6.487 | 0.713 / 0.698 | 0 | 0.874 / 3.821 | 0.307 / 0.307 |

The two capped losses followed projections of about 32.50 and 32.54 GiB. Both widths were at or below the 1,024-token threshold where T preserves the existing eviction path. The measured growth on that row occurred **after eviction**. Inkling reloaded in 3.017 and 3.065 s. Gemma reported 792 / 1,013 prefill tokens/s and 42.3 / 36.9 generation tokens/s, versus 1,323 / 1,346 and 56.4 / 47.1 with warm verification.

The live controls ran those same steps with both models present. MLX active rose by 0.750 / 0.763 GiB at peak and physical footprint peaked at 27.967 / 28.065 GiB during the steps. Peak footprint over the consolidations was 28.464 / 29.099 GiB. Both ran far below the forecast. These controls provide evidence of avoidable eviction, though changing the sizing target also changes backpressure.

### Why the short measurement mattered

The 128-token verification split into 121 and six prefill tokens, followed by the token that seeds generation. The six-token tail was below the measurement minimum. The generic predictor in `Scheduler._predicted_chunk_transient` takes the strongest applicable per-token rate, including the last eligible sample and the exponentially weighted moving average. It scales by the requested width and 1.3 safety factor. The separate reclaim term contributed zero to these evictions.

| Verification step, GiB | Net active change | Attributable pool | Tracker growth | Peak active rise |
|---|---:|---:|---:|---:|
| Warm | 0.048 / 0.060 | 0.359 / 0.347 | 0.407 / 0.407 | 0.386 / 0.386 |
| First after reload | 0.243 / 0.246 | 0.348 / 0.343 | 0.590 / 0.590 | 0.569 / 0.569 |
| Short prime after reload | 0.061 / 0.060 | 0.348 / 0.347 | 0.409 / 0.407 | 0.386 / 0.386 |

The extra growth came mainly from active memory. Scaling about 0.590 GiB from 121 to 1,024 tokens with the safety factor yields about 6.49 GiB. Without verification the reloaded engine had no eligible measurement and substantially underestimated both first steps.

For the priming control we repeated an 18-token warmup after reload. It restored 11 tokens and ran a six-token forward. That forward added 0.189 GiB net active in both runs and supplied no eligible rate. The verification then behaved like the warm case. This localizes most of the difference to first use. It does not identify the underlying allocations or justify adding a warmup to production. In Phase 5, six of seven foreground losses followed a verification that reloaded Gemma. One occurred without that reload.

## Inkling at the 2,048-token boundary

We kept each audit prompt fixed and changed which 2,958-token seed had previously been stored. The audit shared either 19 or 1,947 tokens with that seed. **Every audit restored zero cached tokens.** A warm engine recognized the longer common prefix and stopped at token 1,947 to capture a cache snapshot. That left 101 tokens before the next block boundary. The reloaded engine did not select that stop even when the input shared 1,947 tokens. Reloading also resets predictor history, so the reload comparison includes both changes.

The forecast below prices a requested 2,048 tokens at KV position 2,048. The last two numeric columns show what the scheduler actually submitted there. All memory values are GiB.

| Audit and condition | Shared | 101 step | Forecast | Submitted tokens | Submitted forecast / growth | Gemma retained |
|---|---:|---|---:|---:|---:|---|
| 5,784 warm, capped | 19 | No | 7.471 | 1,024 | 3.736 / 2.494 | Yes |
| 5,784 warm, capped | 1,947 | Yes | 21.045 | 512 | 5.261 / 1.482 | Yes |
| 5,784 reloaded, capped | 19 | No | 6.306 | 1,024 | 3.153 / 2.544 | Yes |
| 5,784 reloaded, capped | 1,947 | No | 6.251 | 1,024 | 3.126 / 2.544 | Yes |
| 5,784 warm, live | 19 | No | 6.410 | 2,048 | 6.410 / 4.853 | Yes |
| 5,784 warm, live | 1,947 | Yes | 21.045 | 512 | 5.261 / 1.482 | Yes |
| 17,090 after overlap, capped | 19 | No | 7.524 | 1,024 | 3.762 / 2.494 | Yes |
| 17,090 after overlap, capped | 1,947 | Yes | 20.856 | 1,024 | 10.428 / 2.579 | No |

The 5,784-token capped split predicted 0.372 GiB for 101 tokens and grew by 0.798 GiB, including 0.658 GiB of attributable pool. Usage at the next decision was 26.172 GiB, 0.080 GiB below the soft watermark. The 1,024-token bound of 10.523 GiB failed but 512 fit. Both models stayed loaded. When Inkling was reloaded, its first 2,048-token forward had a cold forecast of only 0.122 GiB and measured 4.809–4.850 GiB of growth.

### After concurrent traffic

We repeated the original 2,958-token seed and 8,610-token target followed by overlapping Gemma and Inkling streams, then sent the same 17,090-token audit to each fresh process. The two histories used different synthetic ledger identifiers to control prefix sharing with the audit. Both targets restored 2,048 tokens. Both models were present after streaming.

- With the long prefix, the 101-token step was priced at 0.371 GiB and grew by 0.791 GiB. Of this, 0.140 GiB was net active growth and 0.651 GiB was attributable pool. On the next request for 2,048 tokens the last sample priced 20.856 GiB and the moving average priced 11.524 GiB. Usage of 26.668 GiB exceeded the 26.127 GiB soft watermark. The 1,024-token bound failed and T evicted Gemma without testing 512.
- With the short prefix, usage was slightly higher at 26.704 GiB. The 1,024-token bound fit and Gemma stayed. The two submitted 1,024-token forwards saw nearly identical peak active rises of 1.963 and 1.964 GiB, with different model residency.

The long and short prefix audits took 18.159 and 18.195 s to first output. Server prefill rates were 950 and 946 tokens/s and generation rates were 61.9 and 64.2 tokens/s. The next Gemma verification took 3.286 versus 0.478 s to respond, including a 2.800 s reload in the long-prefix case.

## Method and limits

We copied the unchanged [Phase 4 two-tier candidate T](inkling-prefill-two-tier-089-20261227.md) from the Phase 5 study, native Python 3.12 on downstream 0.8.9 tree `24b1523ca39d250311593e483298c327452a725f`. The candidate diff SHA-256 was `4ed83ebc87b0863dfec95b6c432d1de4057ce6943d5c785a52a6a1ec1747c94e`. We checked the serving package against the previous copy and verified that the diff cleanly reverses. The harness recorded cache stops, load and unload spans, and active and pool components around the original scheduler functions. No change to serving code, predictor, safety factors or scheduler tests in this phase.

- Each of 20 independent processes started with a private home, empty SSD cache, authenticated loopback, offline weights, safe guard, context priority, MTP and Inkling thinking. No pinning or idle TTL. We used Inkling-2-Mini-oQ4e-mtp and Gemma-4-26B-A4B-it-oQ2h-fp16 with synthetic prompts and temperature zero. The pressure control only lowered the live sizing and backpressure target to at most 32.190 GiB.
- Each process warmed both models. The Gemma comparison primed a separate wide Gemma prompt, optionally unloaded and loaded Gemma, then applied the verification condition. An Inkling seed and its cache store preceded the measured pair. Inkling started 150 ms after first Gemma output. The eight main cells used opposite orders across the two prompt sizes. Each cell is a single observation. The live and short-prime controls used separate processes.
- The 5,784-token Inkling comparison warmed Gemma with a wide prompt, stored the seed and optionally reloaded Inkling before the audit. The 17,090-token comparison used the longer history described above. Each audit generated 128 tokens and was followed by a Gemma probe. We checked token hashes across matched inputs, actual cache counts, stop positions, forward widths and completion status.
- Growth is the tracker's measured change in allocation including attributable pool and any positive CPU contribution. Peak active rise is a separate MLX measurement. Physical footprint was sampled at mean intervals of 16–21 ms by process and can miss brief peaks. The guard uses its own accounting. Timings include client-visible loads. First output includes reasoning. Gaps are between content-bearing events. The overlap checks establish progress on both streams, without attributing GPU work to individual requests.

All 134 inference calls including 40 initial warmups completed with HTTP 200. All 14 pairs overlapped for at least 5.41 s. Gemma advanced during every foreground wait. The 10 deliberate setup unloads were excluded from the three measured evictions. There was no timeout, logged error, guard rejection or observed GPU hang. The guard was enabled on all 327 sizing returns. All 53 queue registrations reported a single nonzero Metal queue within their process. Available host memory stayed above 18.78 GiB and pressure stayed normal.

An initial setup pilot stopped before measurement when the private unload endpoint returned HTTP 202 while work drained. The harness then waited for confirmed unload before requesting a fresh load. That pilot is excluded. All test servers shut down. Temporary settings, model links, weight copies and SSD caches were removed. Production was unchanged. No real memories, paid workloads or upstream writes were involved.

## Decision

Keep the split deployment. These controls reproduce two ways a per-token projection becomes excessive. Simply dropping short samples risks falling back to a severe cold underestimate. A short priming request was a diagnostic only. One trial per condition does not establish rates or long-term stability.

Next, replay the recorded measurements offline. Evaluate forecasts for first use separately from those after a short boundary step. Compare against the actual submitted widths and flag any newly underestimated growth, including the [28 GiB pressure control](inkling-prefill-two-tier-089-20261227.md#tighter-pressure-and-guard-boundaries). Treat unexecuted widths as unknown. Check both the last-sample and moving-average terms before considering a code change. Keep the memory guard and current eviction fallback.

Generic reclaim was zero at every eviction consultation, consistent with the [#4501 comparison](prefill-reclaim-4501-089-20261226.md). There is still no admission rejection to justify [#6848](https://github.com/jundot/omlx/pull/6848) and its proposed 300 s wait. This experiment leaves general cross-model admission and sustained memory growth open.
