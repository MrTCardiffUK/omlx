# DRAFT — Gemma 4 26B-A4B FP16: off-grid prefix junction + adaptive prefill throttle can cause deterministic generation repetition

**Draft only — not filed upstream.** Before submitting, check the newest upstream release/commit and reproduce with an upstream-supported checkpoint/runtime if feasible. Do not include private prompts, service addresses, credentials, or user memories.

## Environment

- oMLX 0.8.7, upstream base `ac72c2f`; downstream cache/scheduler code matched that upstream base before the experimental guard.
- MLX 0.32.5; mlx-lm 0.32.3.dev8+g0d4d3d04f; mlx-vlm 0.8.1.
- Apple Silicon MacBook Pro, 64 GB unified memory; macOS 27.2.1.
- Local Gemma-4-26B-A4B-it-oQ2h-fp16 converted directly from Google's original BF16 weights, Trellis MoE quantisation with embedded FP16.
- Paged SSD prefix cache, 1,024-token blocks; safe memory guard; temperature 0; thinking disabled; streamed soft-schema JSON-object request.
- Synthetic Hindsight consolidation catalogue only. No real memories or paid judging.

## Symptom

A 6,653-token request should return valid JSON containing one entry for each fact F1–F8. With a persisted prefix saved after a throttled off-grid prefill, it instead emits F1 and repeats the same three observation IDs indefinitely. No separate reasoning tokens. Restarting with the same SSD state reproduces the loop byte-for-byte.

## Controlled evidence

1. Fresh cache: valid JSON, 8/8, 56.57 s. Immediately warm: byte-identical, 6,646/6,653 cached tokens, 40.49 s.
2. Original benchmark history: 135 s cutoff, then filesystem clone into new process: same loop, first 20,944 characters identical to original.
3. Substitute only three matching good blocks (at boundaries 5,120, 6,144 and 6,646); 6,646 tokens still restored, valid JSON in 46.28 s.
4. Explicitly disable paged cache, with original files still present: 0 cached tokens, valid JSON 55.34 s.
5. Restore four good blocks (4,096 tokens) and use aligned prefill: 50.07 s, correct. Snapshot tensor samples equal to cold baseline, even though metadata uses PrefillReadyRotatingKVCache.
6. Reproduce the two preceding synthetic requests: scheduler plans an off-grid junction at token 4,895; unthrottled final replay passes in 44.31 s.
7. Exact same 4,096-token good prefix, force observed junction at 4,895 and cap adaptive chunks at 960 (normal memory safety remains active). At 135 s only F1, O1/O3/O4 each repeated 42 times. Entire 20,287-character output is the exact prefix of the original failure.
8. Same 960 cap with no junction: passes 50.26 s. This indicates the interaction of prefill partitioning/junction and throttle, not simply caching or the restored cache subclass.

Original failure log sequence (sanitized): restore 4,096 tokens, suffix 2,557; leaves a stored prompt at 4,895; adaptive throttle lowers 1,024 to 960; cancellation saves prompt boundary at 6,646. Reusing that boundary persists the incorrect numerical state.

## Technical observations

Saved metadata tensor headers and positions agree across good/bad same-key blocks. Sampled relative L2 differences from cold baseline grow in the three later blocks (global attention median 4.47%, 14.70%, 21.55%). The first four blocks have exactly matching sampled values. The PrefillReadyRotatingKVCache class is not sufficient for failure; the aligned restored prefill produces the same class with correct tensors. The problem could involve oMLX prefill scheduling, MLX/MLX-LM kernels, or shape-sensitive Trellis inference. It is not yet proven in a stock upstream runtime/checkpoint.

## Temporary downstream mitigation (not a root-cause fix)

Skip the optional shared-tail off-grid junction for the three exact named Gemma 26B oQh-fp16 model packs. Keep normal prefix restoration, boundary/terminal snapshots and adaptive guard. Two unit tests cover model scope and unchanged unrelated models. Patched 2-bit three-request history: common prefix 4,895, junction 0, 4,096 restored, forced 960 cap, complete JSON in 33.84 s. After restarting, 6,646 restored and complete byte-identical JSON in 35.49 s. No repeated observation IDs within facts. Old suspect cache blocks must be quarantined before any rollout; guard does not repair persisted incorrect state.

Code: [experimental guard](https://github.com/MrTCardiffUK/omlx/tree/experimental/gemma4-prefix-junction-guard-20261226).

## Expected upstream investigation

- Compare logits and KV tensors for identical absolute token ranges under aligned, off-grid and throttled prefill partitions, across ordinary/rotating cache and FP16/BF16.
- Check mask geometry, RoPE absolute positions, attention/Trellis kernel shape dependence and cache save after cancellation; use a stock model or minimal synthetic fixture to establish component ownership.
- Regression must check fresh process, persisted restore, context completeness and non-repeating output, not merely valid JSON.
- Related but not necessarily the same issues: jundot/omlx #934 (previous rotating-cache loops), #5537 (different hybrid cache re-save indexing defect). Upstream main still has a junction planner; whether its current numerical path reproduces is untested.
