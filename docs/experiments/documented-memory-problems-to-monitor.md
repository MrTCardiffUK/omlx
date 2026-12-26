# Documented memory problems to monitor

**Last reviewed:** 26 December 2026  
**Scope:** upstream oMLX (`jundot/omlx`), with relevance to our downstream Hermes/Hindsight experiments. This is a reference/watchlist, not a claim that every upstream report has the same root cause. Statuses are as of the review date.

## Our reproduced behaviour

On the M2 Ultra (64 GiB), our isolated native oMLX 0.8.9 candidate (source tree `24b1523ca39d250311593e483298c327452a725f`) loaded Inkling-2-Mini-oQ4e-mtp and Gemma-4-26B-A4B-it-oQ2h-fp16 together with approximately **26.15 GiB** of model memory accounted. The safe memory guard remained enabled; neither model was pinned; idle TTL was disabled correctly.

- A 2,958-token Inkling prompt completed with both models resident.
- An 8,610-token Inkling prompt caused the adaptive prefill guard to evict idle Gemma. The log reported current 26.29 GB + predicted transient 7.13 GB = projected 33.42 GB, above a 32.19 GB prefill sizing target (units as logged).
- The request completed after Gemma was evicted. Subsequent requests ran with Gemma unloaded.
- The comparative harness stopped at the co-residency gate: **no simultaneous Hindsight consolidation/interactive overlap was measured**. Therefore no cross-model slowdown factor or 2-bit consolidation quality conclusion can be claimed from this run.
- A previously observed separate issue (native Metal queue-sharing extension absent) was corrected by building all five native custom-kernel extensions on the target machine. Idle TTL=0 had also caused immediate eviction in the initial invalid preflight; setting TTL to null corrected that. The later prefill-driven eviction occurred despite both corrections.

Detailed local experiment notes:
- [Inkling + Gemma 2-bit contention experiment](inkling-gemma2-hindsight-contention-20261226.md)
- [0.8.9 Hindsight scale validation](gemma4-26b-hindsight-089-validation-20261226.md)

## Open upstream issues

| Issue | Status (26 Dec 2026) | Relevance to our problem | What to monitor |
|---|---|---|---|
| [#4417 – Adaptive prefill throttle over-predicts transients and evicts idle models](https://github.com/jundot/omlx/issues/4417) | Open | **Closest match.** Reporter observed 2–11× inflated prefill estimates and eviction of idle embedding, reranker and decision models on a 64 GB machine. Our idle Gemma eviction uses the same adaptive-prefill/LRU pathway. We have not measured actual transient peak against its prediction, so identical root cause is unproven. | Maintainer diagnosis; predictor calibration; pool-reclaim accounting; test whether fix avoids unnecessary idle-model eviction. |
| [#1970 – Concurrent cross-model request handling breaks when memory fits only one model](https://github.com/jundot/omlx/issues/1970) | Open | Relevant if prefill headroom prevents co-residency: requests for another model can stall or receive HTTP 507 rather than queue. Hermes foreground inference and Hindsight background work could interfere. We did not reach an overlap test. | [24 Dec contributor proposal](https://github.com/jundot/omlx/issues/1970#issuecomment-8048486740) for bounded, FIFO cross-model admission; follow an actual PR, merge and release. Do not assume proposed code has shipped. |
| [#6817 – Prefill memory guard rejects instead of waiting for running requests](https://github.com/jundot/omlx/issues/6817) | Open | Even when other active requests are about to free memory, the guard reportedly rejects rather than waiting. Important for Hindsight bursts and interactive inference. This was not the mechanism observed in our isolated test (our idle Gemma was evicted, and Inkling completed). | Queue/retry semantics, bounded waiting, preservation of active requests, regression tests and release version. |
| [#4057 – Prefill transient predictor overestimates large chunks from small-chunk samples](https://github.com/jundot/omlx/issues/4057) | Open | Reports 10–25× over-prediction in some workloads. Provides a plausible estimation mechanism to investigate, rather than evidence that our specific 7.13 GB estimate was wrong. | Smaller/bounded prefill chunks; fixes to how transient memory is measured; retest overlap and idle-model residency after changes. |
| [#5539 – Inkling-2-Mini-oQ4e-mtp memory growth during sustained agent traffic](https://github.com/jundot/omlx/issues/5539) | Open | Same Inkling quantized model variant; reporter describes roughly 82 GB growth over prolonged traffic and memory freed upon unload. Our brief run did not measure comparable long-duration growth. A separate possibility for real Hermes sessions. | Fixes affecting Inkling engine/MTP state, sustained multi-turn memory measurements, stable footprint after repeated requests. |

Supplementary related report: [#5223](https://github.com/jundot/omlx/issues/5223) (open) describes remaining inflated prefill estimates after buffer-pool reclaim, following earlier partial fixes. Recheck related PRs and release notes rather than assuming every historical report applies unchanged to 0.8.9.

## Related upstream issue already addressed

| Issue | Status | Relevance |
|---|---|---|
| [#4224 – GPU hangs on M3 Ultra with two busy LLM engines](https://github.com/jundot/omlx/issues/4224) / [#4637](https://github.com/jundot/omlx/pull/4637) | Closed | Upstream shared Metal command queue fix requires the native `quant_matmul.share_command_queue` function. We built and verified the native extension on the M2 Ultra. This is distinct from the subsequent safe-prefill headroom eviction. Monitor for regressions; do not reopen as the same memory-estimation problem without evidence. |

## Future review / validation checklist

- [ ] Recheck open/closed states, recent maintainer comments, linked PRs, merged changes and exact release tags.
- [ ] Review official Hindsight recommendations for locally hosted LLMs and compare against our existing settings.
- [ ] Compare predicted transient memory with measured active/peak/process memory and reclaim events, using synthetic prompts and unchanged model weights.
- [ ] Evaluate supported context/prefill/concurrency settings under the safe guard; change one variable at a time. Avoid pinning or disabling safeguards simply to force a pass.
- [ ] Repeat the co-residency preflight, then an actual isolated same-host Inkling/2-bit Gemma consolidation overlap if the prerequisites permit it. Capture output quality, latency, finish reasons, residency, timeouts and actual overlap.
- [ ] Separately test sustained Inkling memory growth, if needed, to distinguish leakage from temporary allocations and conservative admission estimates.
- [ ] Record the exact validated source/native build and results, including any failure or inconclusive finding, before considering downstream release or production deployment.

No upstream issues have been posted from our account. This file is a downstream reference for later manual review.
