# Gemma 4 Trellis / Hindsight consolidation timeout investigation

**26 December 2026 — downstream diagnostic note and follow-up checklist.**

## Reproduction and scope
- Model: Gemma 4 26B-A4B-it, oQ2h-fp16; native Trellis conversion directly from original BF16. Model loads and produces normal inference.
- Hindsight retain (pinned suite, manual judging, 42 cases): oQ2h, oQ4h and oQ6h each scored 41/42 (97.62%). oQ2h retain wall time 661 s versus oQ4h 721 s and oQ6h 762 s. The oQ2h isolated runtime used a safer memory guard; timing is indicative.
- Full consolidation oQ4h: 21/25 after manual grading, including a timeout on `scale/noisy-service-catalogue` (918.446 s).
- oQ2h consolidation: deliberately stopped after 20/25 cases; 19 completed without execution errors, one failed on the same catalogue case (918.419 s). Five were unrun, and the 19 completed captures were not semantically graded. Do not report a final oQ2h consolidation score.
- Direct streamed diagnostic replay of the failed synthetic input (8 new facts; reconstructed pinned Hindsight soft-schema / `json_object` request, temperature 0, thinking disabled) produced HTTP 200 and first output in 0.56 s. After 41 s the response was still on F1 and repeated O1, O3 and O4 14, 14 and 13 times respectively. At the 135-second diagnostic deadline it had emitted 1,015 streamed content chunks (21,770 characters), zero separate reasoning characters, and no finish reason or complete JSON. It had still emitted only F1 and repeated O1, O3 and O4 exactly 45 times each. Chunk count is not a token count; final provider usage was unavailable because this request was deliberately cancelled. This demonstrates a JSON-generation repetition loop, not an inference freeze. The identical case wall-time cutoff is not proof of the same underlying issue; the follow-up below distinguishes the operation deadline from an inference-generation loop.
- No production memories or paid judge calls were involved. Exact synthetic input/partial output and traces are retained locally; no private infrastructure or credentials are included here.

## Follow-up: single-request cross-quantisation and cache A/B

All direct replays used identical synthetic conversation, temperature 0, thinking disabled, soft schema plus JSON object mode and the same isolated runtime. The 4-bit payload differed only by model ID. Both fresh-instance runs started with an empty prefix cache; the second 2-bit request then reused its own newly generated cache.

| Replay | Prompt cache | Wall time | Completion tokens | Unique fact IDs | Outcome |
| --- | --- | ---: | ---: | ---: | --- |
| Original oQ2h reproduction | benchmark-history cache, 6,646 cached tokens | 135 s diagnostic cutoff | unavailable | 1/8 | Repeated 3 observation IDs 45 times each; incomplete JSON |
| oQ4h | cold, 0 cached tokens | 60.45 s | 1,419 | 8/8 | Valid complete JSON, finish stop, 42.03 tok/s |
| oQ2h | cold, 0 cached tokens | 56.57 s | 1,856 | 8/8 | Valid complete JSON, finish stop, 46.33 tok/s |
| oQ2h | warm after its own cold request, 6,646 cached tokens | 40.49 s | 1,856 | 8/8 | Valid complete JSON, finish stop, 46.35 tok/s |

The two successful oQ2h outputs were **byte-identical**, from identical request bodies, including the original failed request. Each successful response included exactly one entry for F1–F8 with no duplicate observation IDs within any fact. One 2-bit fact (F7) has `adds: "no"` alongside nonempty `new`: a semantic-consistency concern, not a syntax failure; how Hindsight interprets it still needs verification. No full consolidation or semantic score can be inferred from these replays.

Re-examination of the original oQ4h noisy-catalogue and noisy-catalogue-mission JUnit failures shows Hindsight's **900 s operation-settle deadline** expired with consolidation still processing. The saved traces contained 25 and 24 successful calls respectively, no captured inference errors. This is not evidence that 4-bit experienced the same per-request repetition loop.

Conclusion: the loop is reproduced on the original 2-bit benchmark-history cache but not on a fresh cache or an immediate warm replay of a successful cold request. It is not an inherent 2-bit failure nor a generic warm-cache fail. Investigate cache history, state reconstruction, concurrent scheduling/batch boundaries and nondeterministic runtime behavior. Keep the original benchmark cache unmodified for a controlled replay; do not treat fresh-runtime success as production reliability proof.


## Follow-up: original persisted cache cloned into a new process

The preserved original synthetic benchmark cache (183 safetensors files, approximately 38 GiB) was filesystem-cloned into a separate isolated instance without modifying the original cache. The exact same 2-bit request was replayed after a fresh model/server start. oMLX restored 6,646 of 6,653 prompt tokens from 7 persisted blocks. The request returned HTTP 200, first generated text at 6.36 s, then repeated O1/O3/O4 44/43/43 times respectively, emitted only F1, and hit the 135 s diagnostic cutoff (977 streamed chunks, 20,944 content characters, zero separate reasoning characters, no valid JSON/finish reason). The **entire 20,944-character output is an exact prefix of the original failed replay**. The cancellation was confirmed in the isolated server log. This strongly implicates persisted prefix state, not solely transient process state or quantisation. No paid judge calls or production changes.

Read-only comparison of the original and successful cold/warm persisted cache found seven identical cache keys (60 tensor headers per file, identical tensor shapes/dtypes/offsets). Three of those keys differ in metadata: original blocks have 25 `PrefillReadyRotatingKVCache` layers plus 5 `KVCache` layers; the successful counterparts have 25 `RotatingKVCache` layers plus 5 `KVCache` layers. The `cache_signature` and `layer_cache_types` fields differ on those three keys; other matching files showed only creation-time metadata differences. Matching tensor headers do not prove tensor payload equality. The class difference is a concrete suspect, not yet a confirmed causal mechanism.

### Next controlled steps
- [ ] In a separate clone, substitute only the three matched good-cache files for the three suspect files; replay identical request with the same 135 s bound and record restoration count, output and JSON validity. Preserve the original and both controls. If needed isolate one block at a time.
- [ ] Compare with an explicitly cache-disabled isolated run and verify no prefix restore. Do not disable production caching without approval.
- [ ] Audit rotating-cache boundary save/restore, cache signature compatibility, absolute positions/offset, ring state and conversion between prefill-ready and ordinary rotating KV cache. Verify persisted/restored logits against a fresh prefix before altering cache code. Reject or safely recompute incompatible blocks rather than silently using them; do not just rewrite their metadata.
- [ ] Add a regression fixture reproducing benchmark-history prefix capture and restore across process restart, with complete non-repeating JSON and equivalent generation. Retest oQ2h/oQ4h/oQ6h before Hermes integration.


## Three-block substitution, cache-disabled control, and prefill-shape regression

| Isolated replay | Prompt cached | Wall time | Completion | Result |
| --- | ---: | ---: | ---: | --- |
| Clone of original with the three suspect blocks replaced by matching good blocks | 6,646 | 46.28 s | 1,856 tokens | Valid JSON, F1–F8 once, finish stop |
| Original cache present but paged cache explicitly disabled | 0 | 55.34 s | 1,857 tokens | Valid JSON, F1–F8 once, finish stop |
| Four verified good blocks only, aligned prefill | 4,096 | 50.07 s | 1,856 tokens | Valid JSON, F1–F8 once, finish stop |
| Original sibling history with suspect blocks quarantined, preceding request replayed | 4,845 | 43.27 s | 1,849 tokens | Valid JSON, F1–F8 once, finish stop |
| Fresh four-block seed, replay two preceding requests and exact failure request | 4,096 | 44.31 s | 1,849 tokens | Valid JSON, F1–F8 once, finish stop |

The four-block aligned control generated the three subsequent persisted blocks with `PrefillReadyRotatingKVCache` too, and sampled values matched the fresh cold baseline exactly. Thus the class name/signature itself is **not sufficient to cause the defect**. Original-block versus cold-block sample comparisons show median relative L2 error for rotating/global layers respectively 0.0288/0.0447 at token 5,120, 0.0993/0.1470 at 6,144, and 0.1202/0.2155 at 6,646; first four blocks' samples exactly match. Metadata window positions and tensor shapes matched in all seven. This suggests divergent numerical cache state generated during partial prefill rather than simply incompatible serialization metadata.

Original log: the first failed request restored 4,096 tokens, left a stored prompt at off-grid junction 4,895, and a subsequent adaptive memory throttle reduced the requested chunk from 1,024 to 960. It then looped and cancellation stored the three bad blocks. The natural three-request history reproduced the 4,895 junction, but the final request was not throttled and completed successfully. Forcing that junction and a 960-token maximum for the exact synthetic request in an isolated diagnostic wrapper recreated the original loop character-for-character, even with only four good initial cache blocks. The wrapper retained the normal memory guard (only decreased allowed chunk size). Continue isolating the junction × throttle / prefill shape interaction, then audit attention, position offsets, and shape-dependent Trellis numerical behaviour. Do not reject the rotating subclass indiscriminately.

Runtime: oMLX 0.8.7, MLX 0.32.5, mlx-lm 0.32.3.dev8+g0d4d3d04f, mlx-vlm 0.8.1. Installed cache and scheduler sources match the downstream checkout and are unchanged versus upstream 0.8.7 base `ac72c2f`. A custom converted FP16 Trellis model is involved, so upstream-only reproduction still needs verification. Related closed upstream issues: [#934](https://github.com/jundot/omlx/issues/934) (earlier rotating-cache infinite loops) and [#5537](https://github.com/jundot/omlx/issues/5537) (different hybrid-model re-save indexing defect); neither establishes that this is the same bug. Keep an upstream issue draft until stock-model or unmodified-runtime reproduction has clarified ownership. Do not publish without explicit approval.

- [x] Three-block substitution on isolated clone.
- [x] Explicit paged-cache-disabled control.
- [x] Fresh-process 4,096-token prefix restore and cache regeneration.
- [x] Reconstruct original synthetic request history, recreate off-grid junction.
- [x] Recreate loop with original junction and diagnostic 960-token cap.
- [x] Isolate throttle without off-grid junction; validate narrow mitigation on 2-bit including process restart without relaxing safety limits.
- [ ] Test actual underlying numerical/correctness fix; 2-bit candidate history and restart pass, 4/6-bit regressions pending. Only proceed to Hermes after reliability acceptance.


## Mitigation candidate (isolated code and regression)

- Forced junction 4,895 + 960-token cap: diagnostic cutoff at 135 s; 20,287 characters, exact prefix of original failure; O1/O3/O4 each repeated 42 times, only F1, zero separate reasoning, no complete JSON.
- Aligned 960-cap control: 4,096 cached, cap applies to 1,024-token spans (split into two 512-token chunks); valid JSON, F1–F8, 1,857 completion tokens, 50.26 s. This control isolates the interaction rather than throttle alone.
- Downstream [experimental branch](https://github.com/MrTCardiffUK/omlx/tree/experimental/gemma4-prefix-junction-guard-20261226), scheduler code blob `02ea0c4a206327b27dfca2ee361c4a1813d73b9f`, two unit tests pass in the native environment. It narrowly disables optional junction planning for the three named 26B oQh-fp16 packs; ordinary prefix restore, block and terminal snapshots, and adaptive safety remain enabled. This is not a root-cause fix and does not repair existing bad blocks.
- Actual patched 2-bit three-request regression: 4,096 restored, common prefix 4,895, junction 0, diagnostic 960 cap verified, all eight facts, valid JSON, 1,362 completion tokens, 33.84 s. Patched process restarted: 6,646 restored, identical 4,364-character output, 35.49 s. No repeated observation IDs per fact; prior F7 adds/new conflict absent in both candidate responses. No semantic grade/full suite score inferred.
- [Upstream report draft](gemma4-26b-prefill-junction-upstream-report-draft.md) prepared, not submitted. Current upstream main still has the junction planner, but the full numerical path has not been retested there.

Do not deploy this code or restart production until the other quantisation regressions, cache quarantine plan and user approval. A full Hermes integration using real memories is not part of these isolated captures.

## Investigation / fixes
- [x] Retain benchmark baseline and conversion verification.
- [x] Capture the failing consolidation request; confirm the repetition using a bounded streaming replay.
- [x] Compare exact payload on oQ4h with a fresh cache.
- [x] Repeat identical oQ2h payload cold and immediately warm; compare bytes and fact/observation IDs.
- [x] Replay against preserved original benchmark-history cache in a fresh process: identical loop reproduced.
- [x] Compare cache-disabled and isolated cache-block substitution.
- [ ] Cross-quantisation history/throttle regression; consider stream vs non-stream if needed.
- [ ] Audit F7 `adds: no` + nonempty `new` and validate downstream action mapping for semantic consistency.
- [ ] Verify that thinking is disabled end-to-end (chat-template application, reasoning parser, any reasoning budget) and measure content tokens, reasoning tokens, TTFT and finish reason, including on cancellations.
- [ ] Compare soft JSON object mode with strict JSON schema / reasoning-aware grammar. Inspect the dynamically generated per-batch schema: constrain array sizes where correct, require each fact ID exactly once, forbid repeat observation IDs per fact, and validate semantic uniqueness outside the grammar as needed.
- [ ] Test bounded completion-token limits, repeated-span detection / early abort, and fail fast on non-progressing structured output; do not silently accept truncated or invalid JSON.
- [ ] Test Hindsight consolidation batch size 8→4→1 and observation fan-out; verify that smaller batches preserve facts and do not weaken accuracy.
- [ ] Review retry policy: 120 s request timeout, identical retries and batch fallback; use bounded retries and stop retrying the same non-progressing request without changing conditions.
- [ ] Check oMLX prefix-cache restoration, scheduler state, cancellation cleanup and generation metrics; reproduce with cache off and fresh context before changing production settings.
- [ ] Add regression tests with the synthetic noisy catalogue, validate JSON completeness/uniqueness and semantic consolidation result, then rerun the two scale catalogue cases and the full consolidation suite.
- [ ] Keep the 2-bit candidate pending reliability results; only proceed to the full Hermes integration test after the isolated consolidation regression passes.

## Acceptance criteria
No repeated-observation/list loop, bounded completion time, valid complete JSON for all facts, no regressions on retain/consolidation accuracy; failures expose actionable timeout/finish-reason data rather than repeatedly consuming the full deadline. Changes remain downstream until explicitly approved.