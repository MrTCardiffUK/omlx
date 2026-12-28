# Documented memory problems to monitor

**Last reviewed on 28 December 2026** · [Current investigation goals](#current-investigation-goals) · [Stage 17 proposal](#stage-17-experiment-and-decision-criteria)

This watchlist tracks upstream oMLX issues against the deployed 0.8.10.dev1 build and the earlier downstream 0.8.9 experiments. The current table separates GitHub status from what was reproduced, tested or deployed. Earlier reviews below retain their original dates.

**Latest result** · [Predictor deployment, repeat eviction and Ultra SpecPrefill repair](prefill-predictor-specprefill-0810-dev1-20261228.md) · [0.8.10.dev1 upgrade and validation](omlx-0810-dev1-gemma-hindsight-20261228.md) · [Stage 16 Aggressive guard](gemma-oq2h-aggressive-guard-089-20261228.md) · [Stage 15 short-sample predictor](gemma-oq2h-short-sample-predictor-089-20261228.md) · [Stage 14 prefill fairness](gemma-oq2h-prefill-fairness-089-20261228.md) · [Stage 13](#stage-13) · [Reflect budgets and memory freshness](hindsight-oq2h-provider-budget-089-20261227.md) · [Hindsight deadlines and new-fact visibility](hindsight-oq2h-visibility-089-20261227.md) · [Sustained Hindsight contention](hindsight-oq2h-sustained-089-20261227.md) · [Hindsight deadlines and retries](hindsight-oq2h-deadlines-089-20261227.md) · [Hindsight oQ2h contention and timeouts](hindsight-oq2h-contention-089-20261227.md) · [Offline prefill replay](inkling-offline-prefill-replay-089-20261227.md) · [Short prefill controls](inkling-short-prefill-controls-089-20261227.md) · [Hour-long two-model comparison](inkling-prefill-soak-089-20261227.md) · [Two-tier sizing under contention](inkling-prefill-two-tier-089-20261227.md) · [Sizing before idle eviction](inkling-prefill-sizing-before-eviction-089-20261227.md) · [Width-aware predictor trial](inkling-prefill-width-predictor-089-20261227.md) · [Inkling prefix-boundary measurements](inkling-prefill-prefix-boundaries-089-20261226.md) · [Matched #4501 replay and Hindsight concurrency measurements](prefill-reclaim-4501-089-20261226.md) · [Regression results](#wider-regression-check)

## Current investigation goals

**Stage 17 proposal — isolate reclaim accounting and pool refill on downstream 0.8.10.dev1.** The goal is to identify which oMLX decision causes an avoidable eviction, rejection or timeout and verify a fix against that decision. The [Stage 13 Hindsight setting](#stage-13) mitigates a separate concurrency problem. The [Stage 16 Aggressive comparison](gemma-oq2h-aggressive-guard-089-20261228.md) tested a configuration option. Neither closes an upstream bug. The [follow-up deployment](prefill-predictor-specprefill-0810-dev1-20261228.md) installed the partial predictor on both Macs. The reclaim cap and waiting policy remain separate. Both services have the guard off. The main operational risk to watch is sustained Inkling memory growth on the Ultra.

### Status after the 0.8.10.dev1 predictor deployment

The [0.8.10.dev1 review](omlx-0810-dev1-gemma-hindsight-20261228.md) found changes in prefill pool clearing, helper graph memory and batched cache retention. The upstream generic predictor and enforcer were unchanged. The downstream predictor now limits short-to-long extrapolation. The guard-enabled repeat measured a later eviction after a 34-token sample. The short concurrent oQ2h check passed with the production guard off.

| Upstream | Downstream evidence | Remaining goal |
|---|---|---|
| [#4057](https://github.com/jundot/omlx/issues/4057) · Short samples inflate larger steps · Open | **Partial fix deployed.** At a 23 GiB guard ceiling both baseline runs unloaded three helpers. Both [Stage 15 candidate runs](gemma-oq2h-short-sample-predictor-089-20261228.md) retained all four models. [Stage 16](gemma-oq2h-aggressive-guard-089-20261228.md) reduced a live 992-token estimate from 19.85 to 3.26 GiB for about 1.42 GiB growth. | Retain this regression. The patch covers previously observed widths. The upstream Qwen ANE bank release was outside our test. The original Inkling eviction and cold underestimates remain. On 0.8.10.dev1 both patched runs kept all helpers until request seven instead of request three. Both then evicted all helpers. Reproduce the 34-token transition before extending the fix. |
| [#5223](https://github.com/jundot/omlx/issues/5223) · Pool refill after reclaim · Open | **Mechanism unverified.** A small step can rebuild the pool after the enforcer clears it. Our short-to-long tests did not establish that causal sequence. Zero recorded reclaim debt alone cannot rule out a positive refill. | Observe an enforcer clear, the following refill and the later sizing decision in one trace. Compare against a matched run without a clear. |
| [#4417](https://github.com/jundot/omlx/issues/4417) / [#4501](https://github.com/jundot/omlx/pull/4501) · Accumulated reclaim charge · Both open | **Patch tested, live benefit unresolved.** The [matched comparison](prefill-reclaim-4501-089-20261226.md) used the current PR head `64950c2`. It bounded accumulated debt in a control. With zero debt at the original Inkling decision, both builds evicted Gemma. | The 0.8.10.dev1 runs recorded zero debt throughout. Defer until the outstanding charge actually determines the guard decision. Measure peak coverage and residency with and without #4501. |
| [#6817](https://github.com/jundot/omlx/issues/6817) / [#6848](https://github.com/jundot/omlx/pull/6848) · Admission waiting · Open, draft PR | **Outstanding.** The timed-out Reflect calls had already generated tokens. There was no admission rejection. | Reproduce a temporary rejection while another request holds memory. Check cancellation, queue progress and cached state. Compare the proposed 300 s wait with the 60 s Reflect attempt and 120 s caller deadline. |
| [#1970](https://github.com/jundot/omlx/issues/1970) · Cross-model admission · Open | **Outstanding.** Four resident models and two requests to the same Gemma engine do not exercise the reported one-model capacity limit. | Test two different engines under a one-model budget. Measure queue order, wait time, HTTP 507 responses and completion of the active request. |
| [#5539](https://github.com/jundot/omlx/issues/5539) · Sustained Inkling growth · Open | **Outstanding.** The [one-hour soak](inkling-prefill-soak-089-20261227.md) included reloads. Median idle footprint rose about 0.5 GiB on each build. | Run sustained synthetic multi-turn traffic with Inkling resident. Separate active allocations, the reusable pool, cache growth and memory released on unload. |
| [#4224](https://github.com/jundot/omlx/issues/4224) / [#4637](https://github.com/jundot/omlx/pull/4637) · Metal command queue · Closed, PR merged | **Regression watch.** The native sharing check passed and the matched series showed no Metal failures. | Retain the native queue check when testing simultaneous engines. The single-engine Gemma stress test has narrower coverage than the reported two-engine hang. |

### Stage 17 experiment and decision criteria

1. Keep the same isolated native build, model weights, synthetic inputs and enabled guard on both arms. Use [the installed predictor](https://github.com/MrTCardiffUK/omlx/commit/c12c0a70ece28b178f7b572c7f11ef0a2536eac9) as the common baseline. Reproduce the 34-token transition and measure refill first. Compare #4501 alone only if a nonzero charge can change the decision.
2. Record the pool size before and after each enforcer clear, signed chunk growth, reclaim charged and repaid, and the static, last-sample and moving-average estimates. Link each decision to its actual step width, available budget, peak active rise, process footprint and model residency.
3. Distinguish accumulated negative deltas charged as debt from positive refill bytes priced per token. Include a control where retaining the memory limit matters. Check for newly underestimated peaks, pressure, throttling, latency, timeouts and errors.
4. Report a fix only for a reproduced failure that changes under the matched patch. If neither term drives a live failure, record that limit. Keep the [Inkling sizing question](gemma-oq2h-aggressive-guard-089-20261228.md#why-inkling-still-evicts-on-the-ultra) separate. At the original decision the moving average and last sample each exceeded the remaining 5.89 GiB independently.

Use synthetic traffic only. Document findings and any candidate diff downstream before considering deployment or upstream submission.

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

This is the initial assessment from 26 December. See [current goals](#current-investigation-goals) for subsequent tests and outstanding work.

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

## Original validation checklist — 26 December 2026

This checklist records the initial plan. The [current goals](#current-investigation-goals) supersede it.

- [ ] Recheck open/closed states, recent maintainer comments, linked PRs, merged changes and exact release tags.
- [ ] Review official Hindsight recommendations for locally hosted LLMs and compare against our existing settings.
- [ ] Compare predicted transient memory with measured active/peak/process memory and reclaim events, using synthetic prompts and unchanged model weights.
- [ ] Evaluate supported context/prefill/concurrency settings under the safe guard; change one variable at a time. Avoid pinning or disabling safeguards simply to force a pass.
- [ ] Repeat the co-residency preflight, then an actual isolated same-host Inkling/2-bit Gemma consolidation overlap if the prerequisites permit it. Capture output quality, latency, finish reasons, residency, timeouts and actual overlap.
- [ ] Separately test sustained Inkling memory growth, if needed, to distinguish leakage from temporary allocations and conservative admission estimates.
- [ ] Record the exact validated source/native build and results, including any failure or inconclusive finding, before considering downstream release or production deployment.

No upstream issues have been posted from our account. This file is a downstream reference for later manual review.


## Follow-up review — 26 December 2026 (after production activation)

The latest upstream stable release is [v0.8.9](https://github.com/jundot/omlx/releases/tag/v0.8.9) (23 Dec). All six tracked open issues remain open; #4224 remains closed. Local production now separates main interactive Inkling/Qwen inference from the Hindsight model set and uses the validated tuned numerical settings. This avoids the specific main-model/consolidation co-location tested earlier, not all contention between Hindsight's own models. No new workload was run for this review.

| Upstream item | Verified development | Downstream action |
|---|---|---|
| #4417 | [PR #4501](https://github.com/jundot/omlx/pull/4501) open, unmerged. It bounds accumulated generic reclaimed-pool charge by measured chunk growth (up to 4 GiB). Tracker replay reduced the predicted next-chunk cost from 52.60 to 14.40 GB and 36 unit tests passed; no real multi-model validation by author. Direct source comparison confirms the generic `record_reclaim()` implementation in v0.8.9 and current main is identical and still accumulates reclaimed bytes without this bound. | Highest-priority isolated candidate. Inspect/rebase against exact validated downstream tree, measure actual vs predicted transient memory and idle-model residency; no production patch without validation. The observed earlier eviction has not been attributed to this exact ledger mechanism yet. |
| #6817 | [Draft PR #6848](https://github.com/jundot/omlx/pull/6848) open, unmerged. Proposed scheduler retry while requests are admitted, up to 300 s with 1 s retry interval, keeping prefix state; 56 guard tests passed on Linux CPU, no Apple Silicon test. | Relevant to waiting for running requests within an engine; not a cross-model admission solution. A wait of 300 s may consume the entire tuned Hindsight timeout; validate client deadlines and cancellation rather than blindly adopt. |
| #1970 | [PR #5150](https://github.com/jundot/omlx/pull/5150) closed unmerged on 10 Dec; maintainer preferred a small bounded retry for ongoing loads/unloads, not exclusive groups/FIFO in that PR. [24 Dec replacement proposal](https://github.com/jundot/omlx/issues/1970#issuecomment-8048486740) describes FIFO/timeout/cancellation and not retrying failed Metal allocations; no new linked PR located. | Monitor. It is the cross-model queueing issue, distinct from #6817. Avoid resurrecting the rejected large patch without updated design. |
| #4057 / #5223 | [#4603](https://github.com/jundot/omlx/pull/4603) merged (pool accounting); [#4681](https://github.com/jundot/omlx/pull/4681) size-bucket alternative closed unmerged; [#5232](https://github.com/jundot/omlx/pull/5232) merged and shipped in [v0.8.5](https://github.com/jundot/omlx/releases/tag/v0.8.5), eliminating short throttled stubs but not the predictor's fixed-cost model. [#7089](https://github.com/jundot/omlx/pull/7089) opened 26 Dec, unmerged, preserves default-sized steps when predicted safe; author explicitly states it does not prevent idle-model eviction before throttling. | Existing partial fixes help. Do not treat #7089 as the solution to residency. Separate throughput and predictor-accuracy tests. |
| #5539 | [#5505](https://github.com/jundot/omlx/pull/5505) merged, shipped in [v0.8.3](https://github.com/jundot/omlx/releases/tag/v0.8.3); bounds Inkling sliding-window KV, reported 19.3 to 3.56 GB at 98K context. One user reports improvement on 0.8.3, another still reports growth on 0.8.4 at very long contexts. Our production uses the 8-bit MTP variant and 128K cap, not the reporter's 4-bit variant or >256K setting. | Monitor live aggregate memory and long-session behaviour, not assume the reported leak is fixed or present locally. |
| #4224 | [#4637](https://github.com/jundot/omlx/pull/4637) merged; native shared queue already built and verified on the Ultra. | Regression watch only. |

v0.8.9 also contains independent long-session/batched-cache memory improvements and reranker reclaim (#6894). These are reasons to stay on the validated runtime, not proof that the unresolved memory guard or cross-model admission issues are fixed.

**Priority at that review:** first evaluate #4501 in a fresh isolated candidate, retaining the safe memory guard, with a matched baseline and measured peak/reclaim evidence; then consider #6848 if actual timeout/rejection traces warrant it. Monitor #1970 upstream and maintain the split deployment in the meantime. No upstream posts, code changes, production experiments or new benchmarks in this review.

## Matched #4501 test on downstream 0.8.9 — 26 December 2026

[Read the source comparison, measurements and remaining tests](prefill-reclaim-4501-089-20261226.md).

**Keep the split deployment.** The safe-guard replay at the earlier 32.19 GiB sizing target evicted idle 2-bit Gemma on both builds. Baseline projected 33.55 GiB and #4501 projected 33.47 GiB. Both charged zero reclaimed bytes. The EWMA of bytes per token set both estimates. At the higher live target, both kept Gemma and peaked near 31.1 GiB sampled physical memory. The patch bounded a deliberately accumulated charge in a scheduler control. We found no corresponding benefit on the real models.

The five Hindsight models stayed resident through concurrent synthetic requests on both builds. No prefill rejection, 507 or timeout occurred. Defer #6848. Its proposed 300 s wait can consume Hindsight's entire nominal LLM timeout, and it addresses a different failure path.

**Next priority at that review** was to isolate the effect of the short prefix split on the next full step under the same guard target (#4057 / #5223). Keep cross-model load admission (#1970), sustained Inkling growth (#5539) and shared Metal queue regressions (#4224) separate. No changes were deployed.

### Wider regression check

The default `python -m pytest` run on the patched deployed tree on the Ultra completed with 20,005 passed, 191 failed, 1,618 skipped and 102 deselected. All 191 failed test IDs also failed when run as a group on each of the unchanged and patched trees in the same offline environment. Only the failed cases were rerun on baseline. The overall suite remains red. No focused memory-guard case failed.

| Failure group | Cases |
|---|---:|
| Qwen4 fused attention and QSA decode gather | 163 |
| Qwen3.5 GDN prework and padded attention | 13 |
| oQh, including Gemma mini-checkpoint and shared-KV Trellis cases | 9 |
| Fast SDPA and GLM fused reference | 2 |
| Disk capacity, missing MCP module and Torch startup | 4 |

Keep these failures separate from the #4501 decision. In particular the Gemma checkpoint failures deserve separate compatibility review before treating this runtime as a general release candidate.

## Prefix-boundary follow-up on downstream 0.8.9 — 26 December 2026

[Matched measurements and controlled scheduler replay](inkling-prefill-prefix-boundaries-089-20261226.md) confirm a width effect consistent with [#4057](https://github.com/jundot/omlx/issues/4057). With 2,048 tokens restored, the original 836 + 1,212 split raised the following 2,048-token estimate from 6.63 to 7.19 GiB. Tracker growth also increased from 4.37 to 4.87 GiB. At the historical 32.19 GiB target, both shapes evicted idle Gemma. The aligned shape did so one step earlier because the previous prompt's 909-token tail set the last-rate estimate. No generic reclaim charge contributed.

For any future predictor trial, include both the previous request tail and the current shared-prefix split. Verify actual restored length, cache-store completion, the guard target and both predictor terms. Check cold-start underestimation too. Keep the split deployment. No predictor patch was applied.

## Width-aware predictor trial on downstream 0.8.9 — 27 December 2026

[Phase 2 results, source diff and validation](inkling-prefill-width-predictor-089-20261227.md) show a partial benefit. At 33.751 GiB, the candidate retained both models in both trials while unchanged 0.8.9 evicted Gemma twice. At the original 32.190 GiB target both builds still evicted Gemma on the aligned and split inputs. The cold estimate remained 0.122 GiB against about 4.84 GiB tracked growth. All five Hindsight models stayed resident through concurrent synthetic requests on both builds.

Keep production split. The next controlled experiment should test whether sizing a smaller chunk before requesting idle eviction helps at 32.190 GiB under the same safe guard. Treat cold-start pricing separately. No deployment or upstream change.

## Sizing before idle eviction on downstream 0.8.9 — 27 December 2026

[Phase 3 measurements, controls and candidate diff](inkling-prefill-sizing-before-eviction-089-20261227.md) show that the original predictor can stay in place for the 8,610-token reproduction. With a 32.190 GiB target, unchanged 0.8.9 evicted Gemma in four of four trials. Checking whether the 1,024-token tier fit before asking for idle eviction retained both models in all four. Both builds still evicted in the tighter 28 GiB controls. The five-model Hindsight comparison completed without eviction or timeout on either build.

The candidate still lost Gemma on the 17,090-token follow-up after a 103-token tail. A single externally constrained step postponed eviction until another short tail. A separate harness trial allowed 512 tokens below the soft watermark when the guard could accommodate that tier. Both models survived the entire sequence once. This diagnostic has not been validated as a serving patch. Keep production split and test the two-tier policy independently under concurrent pressure. Cold-start prediction remains unresolved.

## Two-tier sizing on downstream 0.8.9 — 27 December 2026

[Phase 4 results, pressure controls and isolated diff](inkling-prefill-two-tier-089-20261227.md) confirm that both repeated four-prompt sequences retained Inkling and Gemma on the two-tier candidate. Baseline evicted idle Gemma on both 8,610-token targets. The candidate also retained both during the eight extra requests and two overlapping workloads. The 512-token tier was used after 103- and 231-token tails during sequential runs. Overlap exercised the first tier and still produced one pause. The five-model Hindsight control stayed below budget on both builds.

The eight extra requests took 4.8% longer with Gemma resident. At the 28 GiB sizing target, 512 tokens fit the initial forecast but measured growth exceeded that forecast by 16.68 MiB. On the following step even 512 no longer fit and the candidate evicted. Keep production split. Check the cold-start underestimate independently and measure longer-term memory drift, reload cost and interactive latency under repeated contention before considering deployment.

## Sustained contention and reload cost — 27 December 2026

[Phase 5 measured one hour per build](inkling-prefill-soak-089-20261227.md) with the safe guard enabled. All 720 synthetic calls completed. The Phase 4 two-tier candidate retained Gemma through every 8,610-token target, reduced evictions from 90 to 24 and cut active workload time by 7.3%. It still lost Gemma in 9 of 30 live-limit cycles. At the historical 32.190 GiB target, Gemma prefill also evicted Inkling seven times. Across both conditions, interactive p95 first output rose from 3.79 to 8.06 s. Live-only p95 was 3.80 versus 3.82 s.

**Keep production split and hold the candidate.** All seven foreground losses followed a 121-token Gemma step. Isolate that short verification with and without a preceding reload, then compare the next 1,017- or 1,024-token forecast and actual growth. Fifteen of 17 remaining Gemma losses followed a 101-token Inkling step. Generic reclaim was zero at every eviction consultation. The cold underestimate persists. Median idle footprint rose about 0.5 GiB on each build, with much smaller changes in MLX active memory. One hour with reloads leaves #5539 open. No admission rejection or shared-queue regression was observed. Keep #6848 deferred.

## First use and shared-prefix effects — 27 December 2026

[Phase 6 isolated two sources of inflated forecasts](inkling-short-prefill-controls-089-20261227.md) on the unchanged two-tier candidate. At the 32.190 GiB target, a 121-token verification immediately after Gemma reload led to Inkling eviction at both tested widths. The corresponding live controls kept both models and measured 0.698–0.713 GiB growth against 6.443–6.487 GiB forecasts. A small diagnostic forward absorbed 0.189 GiB of active growth before verification, restoring roughly the warm forecast. Without verification the cold forecast was only 0.111–0.112 GiB against 0.884–0.896 GiB measured.

With the same 17,090-token Inkling audit after overlapping traffic, a shared-prefix stop at 1,947 left 101 tokens before the block boundary. The next 2,048-token estimate rose from 7.524 to 20.856 GiB and the candidate evicted Gemma. Both audits restored zero cached tokens. In shorter trials, the same split raised the estimate but the 512-token tier fit below the soft watermark.

**Keep production split.** Replay first-use and boundary measurements offline before changing the predictor. Check both underestimates and overestimates at widths actually executed. All 134 inference calls in 20 comparisons succeeded with the safe guard enabled. Reclaim contributed zero at all three eviction consultations. No evidence here supports deploying #4501 or adding the #6848 wait.

## Offline forecast replay — 27 December 2026

[Phase 7 compared three forecast rules](inkling-offline-prefill-replay-089-20261227.md) using 1,277 calibration forwards and 3,005 separately scored forwards. A model-specific width table with the existing safety margin reduced mean absolute growth error from 1.252 to 1.008 GiB. It covered all measured growth in the main split. At the 24 recorded Phase 5 T eviction points, the revised full proposal fit 16 times and the existing 1,024-token tier fit the other eight. Replay cannot establish how many evictions a live run would avoid.

**Keep the serving predictor unchanged.** The same rule pushed 12 previously fitting requests over target, including two 448-token foreground steps. Hindsight chat forecast error increased and reversing calibration exposed a 0.418 GiB growth underestimate on a two-token E4B tail. Next, compare the frozen forecasts with fresh synthetic traffic in observation mode. Leave admission, sizing, eviction and the safe guard under the current scheduler. No inference or deployment occurred in Phase 7.

## Hindsight oQ2h contention — 27 December 2026

[Phase 8 used the current four-model MacBook routing](hindsight-oq2h-contention-089-20261227.md). The earlier five-model experiments describe the previous configuration. All LLM roles now share Gemma 4 26B oQ2h, with thinking off. In the matched guard-off test, Reflect timed out with only Retain competing. It spent 18.11 s queued on the engine executor and produced its first internal token at 47.51 s of a 60 s provider attempt. At one global Hindsight slot it waited 46.98 s for a permit and then completed in 41.20 s. That still took 88.18 s overall.

The next deployment candidate to evaluate is one global Hindsight LLM slot, subject to end-to-end deadline and background backlog checks. There was no competing model eviction or memory rejection in this reproduction. Keep #4501 and the proposed 300 s #6848 wait out of this timeout fix. No deployment or production change occurred.

## Hindsight retries and caller deadlines — 27 December 2026

[Phase 9](hindsight-oq2h-deadlines-089-20261227.md) ran the actual Hermes plugin and Hindsight workers with fresh synthetic databases. At two global LLM slots, the busy Reflect answer timed out at 60 s, retried and reached Hermes after 100.36 s. One slot with the same deadline completed in 57.68 s. Two slots with a 120 s attempt completed in 68.27 s. Each alternative avoided the retry. The last consolidation finished at 75.21, 78.88 and 78.73 s respectively. The explicit Hermes Reflect deadline stayed at 120 s.

One slot is the leading candidate for the mixed workload. The fixed-input long Reflect replay favoured two slots with the extended deadline by 5 s, at a cost of about 36 s to the competing Retain. Repeat with sustained writes before rollout. All four models stayed loaded with the prefill guard off, and the captured forecast errors occurred without reclaim debt. No production change was made.

## Foreground latency and background writes — 27 December 2026

[Phase 10](hindsight-oq2h-sustained-089-20261227.md) repeated the two Phase 9 candidates in reverse order using identical synthetic snapshots. One global Hindsight LLM slot with a 60 s Reflect attempt won all six matched foreground comparisons. Mean Hermes Reflect was 54.05 s versus 69.68 s with two slots and a 120 s attempt. Both cleared every job without retries or timeouts. Median Retain rose from 25.70 s to 61.20 s with one slot. The deployed two-slot, 60 s combination was tested in Phase 9 under a different load.

One slot remains the leading candidate for foreground work. Check new-fact visibility and backlog over repeated bursts against the deployed settings before rollout. All four models stayed resident with the prefill guard off. The largest forecast error in each run had zero reclaim debt. Keep #4501 and #6848 separate from this concurrency decision. Production was unchanged.

## Hindsight deadlines and new-fact visibility — 27 December 2026

[Phase 11](hindsight-oq2h-visibility-089-20261227.md) held the Reflect provider deadline at 60 s. At the deployed two-slot setting, three long foreground calls each timed out at Hermes after 120 s. One slot completed all three in 58.44–70.36 s with no provider retries. All four models stayed resident. The disabled prefill guard made no admission decisions, and Gemma had already produced tokens before each baseline timeout.

The one-slot candidate trades freshness for foreground reliability. Through the Recall probe scheduled 105 s after each write, two of nine new facts were visible with one slot versus five with two. Both runs returned all nine after jobs completed. Median Retain rose from 45.63 s to 69.61 s, and the final queue took 44.06 s longer to clear. Unfinished writes increased across three bursts in both runs. This is a bounded synthetic comparison. No production change was made.

## Comparing the two Hindsight candidates — 27 December 2026

[Phase 12](hindsight-oq2h-provider-budget-089-20261227.md) repeated the Phase 11 workload with one global LLM slot and a 60 s Reflect attempt (B) versus two slots and a 120 s attempt (C). Both completed all three long Reflect calls on the first attempt. B averaged 62.90 s at Hermes versus 84.97 s for C. Every C answer exceeded the deployed 60 s provider budget. With C the slowest call left 29.50 s of the Hermes deadline unused.

B remains the foreground candidate. C made eight of nine new facts visible through the probe scheduled at 105 s versus two with B. C cleared the queue 49.81 s sooner. Both returned all nine facts after drain, with zero pending or failed work in refreshed bank statistics. All four models stayed loaded. The largest forecast error in each run had zero reclaim debt. This was a single matched comparison per setting with the prefill guard off. Production was unchanged.

## Stage 13

28 December 2026 · [Phase 12 comparison](hindsight-oq2h-provider-budget-089-20261227.md)

The shared Hindsight service now uses `HINDSIGHT_API_LLM_MAX_CONCURRENT=1` for all Hermes profiles. This is one permit across profiles. The Reflect attempt timeout stays at 60 s, the general LLM timeout at 300 s and the worker count at two. The Hermes caller deadline stays at 120 s. oMLX keeps eight scheduler slots and the prefill guard remains off.

Only the global concurrency value changed in the saved service definition. The recreated Hindsight container retained its image and data volume. The live configuration matched the saved definition, and health checks through every configured profile endpoint reported a connected database. Hermes and oMLX stayed running. No production memories were queried.

These checks establish readiness. The effect on live response times and write visibility remains unmeasured. Monitor Reflect timeouts and retries together with the age of unfinished Retain jobs. Phase 12 found that one slot reduced foreground latency but delayed visibility of new facts during bursts.

## Stage 14

28 December 2026 · [Gemma text prefill and active decode measurements](gemma-oq2h-prefill-fairness-089-20261228.md)

With two Hindsight permits, enabling the existing oMLX `scheduler.chunked_prefill` option reduced the short Reflect call's mean executor wait from 11.405 s to 0.965 s. Its full response took 10.64 s versus 16.89 s. With two 12,288-token prompts the first token arrived about 9.6 s sooner, but all four concurrent trials still hit the 60 s provider deadline. When Reflect was already generating, balanced fairness split the incoming Retain prefill with either setting.

Keep Stage 13 unchanged. With one permit the long call finished in 87.74 s with chunking off and 87.90 s with it on, including the permit wait. oMLX cannot schedule a request still waiting in Hindsight. The report includes the settings difference, source paths, reproduction steps and validation for a possible upstream discussion. No production change or upstream submission occurred.

## Stage 15

28 December 2026 · [Gemma forecast, guarded residency trial and isolated source diff](gemma-oq2h-short-sample-predictor-089-20261228.md)

After a 64-token measurement, the generic predictor priced the next 1,024 tokens at 11.16 GiB. With a 23 GiB custom guard ceiling, baseline evicted the three Hindsight helpers in both runs. Limiting extrapolation of the last sample within previously observed widths reduced the forecast to 5.73–5.74 GiB. Both candidate runs kept all four models resident and measured 1.18–1.24 GiB tracker growth on that step. The three subsequent helper calls together took about 0.06 s versus 5.22 s including reloads on baseline.

This isolates one mechanism behind #5223 and #4057. Reclaim debt was zero. The original 8,610-token Inkling forecast stayed at 7.257 GiB in replay because the moving average dominated. The candidate leaves cold forecasts and the guard-off Hindsight timeout problem unresolved. Keep Stage 13 unchanged. Check active outliers and longer contexts under overlap before considering a serving patch. Only downstream documentation changed.

## Stage 16

28 December 2026 · [Aggressive guard, cached-prefix outliers and Inkling replay](gemma-oq2h-aggressive-guard-089-20261228.md)

On the MacBook the deployed predictor completed 21 single-permit calls in 143.84 s with the guard off and 143.85 s with Aggressive. The Stage 15 candidate with Aggressive completed them in 145.04 s with more output tokens. All three kept all four models loaded, then timed out on the separate two-permit 12,288-token Reflect stress case. There were no guard rejections or live evictions. Keep one global permit.

Aggressive's measured whole-process prefill target ranged from 44.48 to 46.24 GiB during the two main guarded workloads. The historical 42.455 GiB incremental forecast still requested eviction in scheduler replay at both matched budgets. The candidate admitted the full step at 7.298 GiB. A separate live outlier test reduced the 992-token estimate from 19.85 to 3.26 GiB against about 1.42 GiB growth. Existing cold and overlapping active-memory underestimates remain. On the Ultra, the last sample and moving average each independently exceeded the budget at the original Inkling eviction.

Aggressive on the existing build is the leading configuration for a later rollout. The candidate remains isolated. No production change was made.
