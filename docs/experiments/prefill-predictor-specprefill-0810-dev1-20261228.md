# Short prefill samples and Qwen SpecPrefill on oMLX 0.8.10.dev1

28 December 2026 · [Memory watchlist](documented-memory-problems-to-monitor.md) · [Previous upgrade](omlx-0810-dev1-gemma-hindsight-20261228.md)

**The partial predictor fix delayed helper eviction from the third to the seventh measured request in both matched pairs.** In each patched run, a later 34-token observation still triggered unnecessary eviction at the 23 GiB test ceiling. The production guard remains off on both hosts. The change is installed for guarded use and does not establish a fix for guard-off timeouts.

## Source and reproduction

The [downstream commit](https://github.com/MrTCardiffUK/omlx/commit/c12c0a70ece28b178f7b572c7f11ef0a2536eac9) applies the [Stage 15 predictor](gemma-oq2h-short-sample-predictor-089-20261228.md) to [the previously deployed source](https://github.com/MrTCardiffUK/omlx/commit/c0cbc7016dd344b1e43a9127a252d40598ba7240). In `omlx/prefill_transient_tracker.py` each execution path records the widest observation and the largest measured growth. For a step wider than the most recent sample but within an observed width, the last-sample estimate is bounded by that largest growth plus the moving average for the extra tokens. `omlx/scheduler.py` still applies the static estimate, moving average, outlier ownership, safety factor and reclaim charge. Unseen widths retain the original extrapolation. The flat-overhead path is unchanged.

The new regression test in `tests/test_prefill_oom_graceful.py` failed before the change. After the change, 405 tests passed across transient tracking, prefill failure handling, guard behaviour, eviction progress, chunking, server responses and SpecPrefill policy and scoring. The wider offline suite ran with stop-on-first-failure. It stopped after 1,358 passes and 33 skips at `test_a_row_leaving_a_packed_batch_changes_no_row[0]`. This affine cache comparison had also failed on both earlier builds. The full suite remains unverified.

### Matched MacBook runs

M1 Max, 64 GiB, MLX 0.33.0, native extensions, private loopback servers, separate caches, synthetic traffic and a 23 GiB guard ceiling. Run order was baseline, patch, patch, baseline. All four runs used identical request digests, the same oQ2h fp16 weights, three Hindsight helpers and the same scheduler and sampling settings. One permit, thinking disabled, nonstreaming Retain JSON at 0.1 with a 64,000 token cap and Reflect at 0.9 with a 60 second attempt budget. Chunked prefill was off. Prompt lengths were 2,048, 1,095, 2,048, 1,104, 2,048, 1,065, 2,048 and 4,096 tokens.

| Run | Forecast after 64 tokens, GiB | Tracker growth, GiB | Peak active rise, GiB | First helper eviction | Peak sampled process footprint, GiB | Median prefill tok/s | Median generation tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline 1 | 11.08 | 0.98 | 0.94 | 3 | 14.91 | 619 | 51.74 |
| Patch 1 | 6.09 | 1.25 | 1.01 | 7 | 15.35 | 587 | 47.22 |
| Patch 2 | 5.68 | 1.26 | 1.02 | 7 | 15.38 | 698 | 51.35 |
| Baseline 2 | 10.59 | 0.98 | 0.94 | 3 | 14.96 | 674 | 51.62 |

The forecast, tracker growth and peak active rise columns describe the first 1,024-token step following a 64-token sample. The unpatched engine evicted the embedding, reranking and decision models before executing that step. Their removal changes the allocator state, so the measured growth is not a fixed reference. The patch held all four models through request six. Both patched runs subsequently evicted all three helpers. End-of-run helper calls successfully reloaded them. All 32 measured LLM calls completed, with no timeouts or failed JSON checks. All engines used one shared Metal command queue per run. These short runs do not show a consistent speed advantage.

### Remaining 34-token case

The two patched forecasts for the next 1,024-token step were 10.30 and 9.95 GiB against 9.13 and 9.14 GiB available. The moving-average component alone reached 8.63 and 8.57 GiB. Actual peak active growth after eviction was about 0.94 GiB in both runs. The tracker showed zero outstanding reclaim debt throughout all four runs. A cap on that debt could not have changed these decisions. Positive pool refill can still occur without outstanding debt. The test did not isolate the enforcer clear and refill sequence in #5223.

## Ultra SpecPrefill repair

The Qwen3.8-27B-4bit profile pointed to a missing local `mlx-community/Qwen3.5-0.8B-4bit` directory. The previous build logged a failed draft load but still generated a short answer. The repair restores [the configured checkpoint](https://huggingface.co/mlx-community/Qwen3.5-0.8B-4bit/tree/da28692b5f139cb0ec58a356b437486b7dac7462) at that path. All ten inference files were checked against the pinned revision's file sizes and Git or LFS hashes. No profile, threshold or keep-rate override is needed. Other profiles referencing the same file path can use the restored draft. Only Qwen3.8-27B-4bit was exercised.

A private server using the final wheel and a synthetic 13,212-token prompt scored the prompt in 2.5 seconds, selected 2,652 tokens at 20% and ran sparse prefill on 2,651 tokens in 8.0 seconds. The request returned HTTP 200 in 15.47 seconds including model loading. Peak sampled RSS was 16.65 GiB. Verification required the load, scoring and sparse-prefill events. HTTP success alone would also occur with the missing draft. A separate Inkling oQ8e fp16 check returned HTTP 200 and attached DFlash2. These checks establish functionality, not a comparison of output quality or throughput.

After installation a second private run used the unchanged production profile and actual installed draft path. It returned HTTP 200 in 16.37 seconds, scored 13,212 tokens in 2.6 seconds, again selected 2,652 and completed sparse prefill in 8.0 seconds. Peak sampled RSS was 16.68 GiB.

## Deployment verification

The MacBook was switched and verified before the Ultra. Both services run the same 0.8.10.dev1 source tree `9c3c0c944d8c0d300414679278ad6950b50ef597` with MLX 0.33.0. The launch agent paths, installed scheduler and tracker files, exported command queue sharing function, five native extensions, HTTP health and admin availability were checked on both hosts. Both returned healthy with zero active and queued requests at verification. Previous environments and launch definitions remain available.

| Host | Catalog | Wheel SHA-256 |
|---|---:|---|
| M1 Max MacBook | 16 | `ddceadf4d8a8d54e514a43c8bbfdf38c5d96a5587d2eb21592b8b2b824dea4ed` |
| M2 Ultra | 17 | `f2fd6efb51137b99979ae7506e5c41e1a14601797b030da0d8e2acfe6e8bf95c` |

The MacBook settings and profiles were unchanged. The Ultra registered the draft as an additional model. Its 16 original profile entries matched the previous saved snapshot. The Qwen default and 20% keep rate are unchanged. The MacBook's final guard-off smoke test returned HTTP 200 for all eight requests, including concurrent Gemma, embedding, reranking and decision requests. All four remained resident during the test. Inference checks ran in isolated instances with synthetic inputs.

## Operational priority

| Issue | Priority with the current settings | Trigger for further work |
|---|---|---|
| [#5539](https://github.com/jundot/omlx/issues/5539) | Highest monitoring priority on the Ultra. Sustained growth is possible with the guard off. The original report used a different Inkling quantization. | Repeat a long resident multi-turn run if Inkling is used heavily. Track post-idle footprint, active bytes, cache, pressure and swap. Investigate persistent growth or forced reloads promptly. |
| [#4057](https://github.com/jundot/omlx/issues/4057), [#5223](https://github.com/jundot/omlx/issues/5223) | Important before enabling a tight guard. | Replay the 34-token transition, separating genuine peak growth from allocator refill and measuring the moving-average contribution. Check cold and unseen-width safety before changing the estimate. |
| [#4417](https://github.com/jundot/omlx/issues/4417), [#4501](https://github.com/jundot/omlx/pull/4501) | Low. No reclaim debt in the matched sequence. | Compare the cap separately when measured debt crosses the admission budget. |
| [#6817](https://github.com/jundot/omlx/issues/6817), [#6848](https://github.com/jundot/omlx/pull/6848) | Low. The open draft still allows a 300 second wait. Reflect has a 60 second attempt and 120 second caller budget. | Require a temporary guard rejection before considering a deadline-aware wait. Waiting at admission cannot fix a timeout after token generation begins. |
| [#1970](https://github.com/jundot/omlx/issues/1970) | Low for four resident MacBook models. More relevant when alternating large models on the Ultra. | Investigate HTTP 507 when one model is busy and the next would fit once it finishes. |
| [#4224](https://github.com/jundot/omlx/issues/4224), [#4637](https://github.com/jundot/omlx/pull/4637) | Merged. Monitor for recurrence. | Escalate a GPU hang or queue exhaustion immediately. Separate Metal command-buffer interruptions from queue exhaustion. |

No other upstream memory patches were applied. No admission policy, Hindsight settings or timeouts changed.
