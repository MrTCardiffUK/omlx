# Gemma 4 Trellis / Hindsight consolidation timeout investigation

**26 December 2026 — downstream diagnostic note and follow-up checklist.**

## Reproduction and scope
- Model: Gemma 4 26B-A4B-it, oQ2h-fp16; native Trellis conversion directly from original BF16. Model loads and produces normal inference.
- Hindsight retain (pinned suite, manual judging, 42 cases): oQ2h, oQ4h and oQ6h each scored 41/42 (97.62%). oQ2h retain wall time 661 s versus oQ4h 721 s and oQ6h 762 s. The oQ2h isolated runtime used a safer memory guard; timing is indicative.
- Full consolidation oQ4h: 21/25 after manual grading, including a timeout on `scale/noisy-service-catalogue` (918.446 s).
- oQ2h consolidation: deliberately stopped after 20/25 cases; 19 completed without execution errors, one failed on the same catalogue case (918.419 s). Five were unrun, and the 19 completed captures were not semantically graded. Do not report a final oQ2h consolidation score.
- Direct streamed diagnostic replay of the failed synthetic input (8 new facts; reconstructed pinned Hindsight soft-schema / `json_object` request, temperature 0, thinking disabled) produced HTTP 200 and first output in 0.56 s. After 41 s the response was still on F1 and repeated O1, O3 and O4 14, 14 and 13 times respectively. At the 135-second diagnostic deadline it had emitted 1,015 streamed content chunks (21,770 characters), zero separate reasoning characters, and no finish reason or complete JSON. It had still emitted only F1 and repeated O1, O3 and O4 exactly 45 times each. Chunk count is not a token count; final provider usage was unavailable because this request was deliberately cancelled. This demonstrates a JSON-generation repetition loop, not an inference freeze. The identical 4-bit timeout is consistent with a shared issue, but a streamed 4-bit replay is still required before attributing it to the same mechanism.
- No production memories or paid judge calls were involved. Exact synthetic input/partial output and traces are retained locally; no private infrastructure or credentials are included here.

## Investigation / fixes
- [x] Retain benchmark baseline and conversion verification.
- [x] Capture the failing consolidation request; confirm the repetition using a bounded streaming replay.
- [ ] Compare the exact replay on oQ4h and optionally oQ6h (same weights family, template, schema, temperature, output cap and runtime); compare cached vs fresh-cache and stream vs non-stream as separate one-variable experiments.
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