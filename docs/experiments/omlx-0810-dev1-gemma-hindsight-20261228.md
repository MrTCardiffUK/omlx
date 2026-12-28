# oMLX 0.8.10.dev1 compatibility and memory review

28 December 2026

The [downstream integration](https://github.com/MrTCardiffUK/omlx/commit/2408f252c70ad1c7941889890d325f145bec220f) merges [upstream v0.8.10.dev1](https://github.com/jundot/omlx/releases/tag/v0.8.10.dev1) with a [snapshot of the patched 0.8.9 production source](https://github.com/MrTCardiffUK/omlx/commit/eee4457f4c209767cdc9f591466bfed3988a4e25). Upstream describes this tag as a development release and recommends 0.8.9 for stability. The subsequent Hy4 Flash change on main is outside this build.

## Source and scope

Both machines had the same tracked 0.8.9 tree, `bce0c693826e77b2eff1c2880f9ecbb6d3ee0021`. The merged tree is `870b4f911801a9fb948b828d29b1bf82da6851e1`. The [diff from the tag](https://github.com/MrTCardiffUK/omlx/compare/3c6dee197e2ad15d8c8ddced4c96f82e1f5b230f...2408f252c70ad1c7941889890d325f145bec220f) retains 14 downstream files. The one conflict in `tests/test_oqh.py` was resolved by keeping both sets of independent tests.

* Gemma Trellis supports the dense and MoE layouts, padded expert weights and Gram matrices, GeGLU, bounded Metal work, interrupted dispatch replay and shared KV checkpoints.
* Gemma structured output uses the reasoning-aware grammar. System One preserves the Hindsight decision model response header and HTTP 400 context overflow handling.
* MLX and mlx-metal move from 0.32.5 to 0.33.0. Each host builds the native extensions from source against the new ABI. The web package is bundled with the server.
* No experimental predictor, reclaim cap or admission wait was added. Hindsight routing, deadlines and concurrency settings are unchanged. Hindsight explicitly selects oQ2h. See the startup default observation below.

## What changed upstream

| Change | Relevance |
|---|---|
| [#6979](https://github.com/jundot/omlx/pull/6979) bounds graph growth across varying embedding and reranking input lengths | Directly relevant to two resident Hindsight helpers. A short smoke test cannot establish a long-run memory improvement. |
| [#6961](https://github.com/jundot/omlx/issues/6961) addresses buffer retention in batched generation, [#6976](https://github.com/jundot/omlx/pull/6976) releases failed loads before fallback | Relevant to sustained memory use. Neither establishes the cause of Inkling growth. |
| [#6937](https://github.com/jundot/omlx/pull/6937) reports decode allocation failure as 503 | Improves failure reporting. A caller can still encounter a timeout or a refused request. |
| [#7058](https://github.com/jundot/omlx/pull/7058), [#7066](https://github.com/jundot/omlx/pull/7066), [#7059](https://github.com/jundot/omlx/pull/7059) | Gemma output cleanup and MLX upgrade with a fix for model loading after idle. |
| [#6974](https://github.com/jundot/omlx/pull/6974), [#6975](https://github.com/jundot/omlx/pull/6975) | Trellis prefill changes on M1 through M4. Upstream throughput measurements do not predict this workload's performance. |

## Open memory questions

The [watchlist](documented-memory-problems-to-monitor.md) retains the evidence from 0.8.9. The scheduler changed when it keeps or clears the reusable pool. The generic transient tracker and process memory enforcer are unchanged across the two tags.

* **#4057 and #5223** remain open. The Stage 15 predictor fixed the reproduced Gemma eviction in isolation. Recheck that case on this tag and trace pool refill independently.
* **#4417 and #4501** remain open. The reclaim charge is still unbounded. Compare the patch only after showing a decision with enough outstanding debt to change admission or residency.
* **#6817 and #6848** remain open. A 300 second wait exceeds the 60 second Reflect attempt and 120 second caller budget. Confirm a temporary rejection before evaluating a cancellable wait.
* **#1970** still needs a two-engine test under a one-model budget. Four resident models do not exercise this case.
* **#5539** needs a sustained resident Inkling test recording active bytes, cache, idle footprint and unload recovery.
* **#4224 and #4637** remain on regression watch. The command queue sharing entry point is present. A short successful inference does not establish long-run stability.

## Downstream correction

[Streamed Gemma calibration fix](https://github.com/MrTCardiffUK/omlx/commit/c0cbc7016dd344b1e43a9127a252d40598ba7240) changes one line in `_refine_oqe_streamed`. That loop divides activations into working batches and deletes the original embedding tensor. The Gemma branch then tried to build an attention mask from the deleted tensor. The mask depends on sequence length. Using the first live batch preserves that length without retaining the original allocation.

The existing `test_gemma4_moe_complete_mini_checkpoint` reproduced the exception in all four streamed combinations on deployed 0.8.9 and on the first merge. All six combinations passed after the correction, covering both streaming modes, packed multimodal input and levels 4 and 6. This fixes conversion. It does not change admission or serving of existing weights.

## Validation

The MacBook M1 Max compared separate checkouts of both builds with their corresponding native extensions and isolated home directories. PostgreSQL, Hindsight memory APIs and external model providers were outside the test.

* The initial candidate selection covering grammar, prefill failure handling, transient tracking, the scheduler guard, engine, embedding, Gemma messages, watchdog replay and GLM checks passed 698 cases. Production passed 684. The same two GLM-5 Next fused selection assertions failed on both. The separate System One selection passed all 12 on each.
* The wider focused selection on the first merge had 840 passes, 7 skips, 1 deselection and 9 failures. These include the two GLM failures, the four corrected streamed conversions and three shared-KV comparisons. Test counts overlap between selections.
* The final shared-KV comparison against decoded weights failed the existing 0.05 maximum relative error limit. In separate runs both versions gave 0.09617 for level 4 BF16, 0.12873 for level 4 FP16 and 0.06308 for level 6 FP16. The tests and tolerance were left intact. This remains an accuracy investigation for these miniature checkpoints.
* The default suite was interrupted at 16% for GPU isolation, with 3,585 passes and 16 failures so far across affine batch removal, CLI and cluster tests. Outbound TCP was restricted. Three affine failures reproduced individually on both builds. CLI and cluster failures are unclassified. This is not a full suite pass.
* Overlapping synthetic quantization tests triggered Metal Impacting Interactivity errors on both builds. That error differs from the command queue limit in #4224. Do not infer queue exhaustion or assume that conversion under load is safe.

### Synthetic inference

The MacBook used its existing Gemma 4 26B oQ2h fp16, hs-embed-1, hs-rerank-1 and hs-decide-1-flash files. A private loopback server used a separate cache and the deployed model profiles, scheduler and memory settings. The synthetic Retain request used temperature 0.1, thinking disabled, nonstreaming JSON and a 64,000 token cap. The response contained nine generated tokens. Four sequential requests warmed the models, then all four endpoints ran concurrently.

| Final wheel | Sequential seconds | Concurrent seconds |
|---|---:|---:|
| Gemma JSON | 7.10 | 0.30 |
| Embedding | 2.10 | 0.02 |
| Reranking | 2.10 | 0.01 |
| System One | 1.26 | 0.08 |

All eight requests returned HTTP 200, including the expected JSON and decision model header. All four models were resident before and after the concurrent round. Sampled server RSS peaked at 12.63 GiB. Minimum available system memory was 31.37 GiB. These are smoke timings with different cache states. They do not measure a speedup or prove that long Reflect requests meet their deadlines.

On the M2 Ultra both models served one short synthetic chat request apiece on separate private servers. Qwen3.8-27B-4bit finished in 7.81 seconds with 16.14 GiB peak sampled RSS. Inkling-2-Mini-oQ8e-fp16-mtp finished in 13.87 seconds with 18.94 GiB peak sampled RSS. Both returned HTTP 200. Inkling attached the local DFlash2 drafter. An initial test client connected before the private listener was ready and timed out. Waiting for the listening socket resolved the startup race without changing server timeouts.

**Qwen acceleration remains degraded.** The configured Qwen3.5-0.8B-4bit draft path is absent. Both 0.8.9 and 0.8.10.dev1 logged a SpecPrefill draft load failure and served the short request. No model download or profile edit was made. Check the intended local draft before testing long Qwen prompts.

## Deployed state

Both Macs run [commit c0cbc70](https://github.com/MrTCardiffUK/omlx/commit/c0cbc7016dd344b1e43a9127a252d40598ba7240), tree `aa4a270e13539f4bf40126ac7dc7e29de978a2e5`. Each uses its own CPython 3.11 arm64 wheel built from this tree. The MacBook was verified before switching the M2 Ultra. Only the service executable path changed in each launch agent. The prior launch definitions and 0.8.9 environments remain available locally.

| Host | Wheel SHA-256 | Post-switch verification |
|---|---|---|
| MacBook M1 Max | `e7743363ce49d5daa30eb9b006632756b204296a85d1293c32bdc5f8f90c1834` | Healthy, 16 models listed, admin HTTP 200, five native extensions available |
| M2 Ultra | `b8068c29910f7e0be156d9d72d207f352cbf4ed934d46b7c7eb1093937a14ca3` | Healthy, 16 models listed, admin HTTP 200, five native extensions available |

Both services reported 0.8.10.dev1 and zero active or queued requests at verification. Settings and model profiles matched their pre-switch state. Prefill guard and chunked prefill remain off. A model listed in the catalog can still require a cold load. Inference checks used private instances. Production checks used only health, version, catalog and admin availability.

The initial MacBook post-switch default changed from Gemma oQ4h to oQ2h, triggering automatic restoration of 0.8.9. The restored 0.8.9 also selected oQ2h. No MacBook model is explicitly set as default. The server chooses the first discovered model on startup, so clients using the implicit default can see a change after a restart. Hindsight requests the oQ2h ID directly. No explicit default was added. The M2 Ultra retained its explicit Qwen3.8-27B-4bit default.
