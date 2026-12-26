# Hindsight numerical settings A/B — 2026-12-26

Status: baseline running; no quality outcome yet. User requested numeric changes only, retaining all existing models/providers and their model-specific options.

## Identical architecture in both phases

- Exact deployed Hindsight image v1.4.1, separate disposable embedded PostgreSQL, no mounts and no published port. Pinned system-evals fixture/client revision `7b46a07c82f997903230f0fb33deafe9dfd2e22b` targets the isolated API. The earlier pinned server rejected the deployed decision tokenizer alias; the deployed image accepts it. No tokenizer substitution.
- Native installed oMLX 0.8.7 (all five extensions present, queue sharing verified), isolated listener, fresh 24 GB experiment cache each phase. Safe memory guard remains on for both phases, unlike the deployed aggressive/disabled-prefill configuration. No production changes.
- Default/consolidation/reflect: gemma-4-E4B-it-oQ8e-fp16; retain: Gemma-4-26B-A4B-it-oQ4h-fp16; decision: hs-decide-1-flash with existing tokenizer, recall decision disabled; embeddings hs-embed-1 and Cohere-compatible reranker hs-rerank-1 (plus configured RRF). All models hosted by oMLX, no external provider calls.
- Existing operation-specific `enable_thinking=false` request bodies, consolidation completion cap 4096, parallelism 1, global/retain/consolidation concurrency 2/1/1, medium rerank candidate cap 100 and reflect timeout 60 unchanged.

| Setting | Baseline | Tuned |
| --- | ---: | ---: |
| LLM timeout (s) | 120 | 300 |
| LLM maximum retries | 3 | 2 |
| Consolidation LLM batch size | 8 | 2 |
| Global reranker max candidates | 300 | 100 |

Defaults confirmed in deployed 1.4.1 source. The pre-existing medium-budget reranker cap is already 100, so changing the global cap will affect other budgets only; the small smoke cases may not exercise a 100-candidate limit. Longer timeout and fewer retries are only meaningfully evaluated if a request fails/times out.

## Procedure and gates

Identical capture-only pinned fixtures in both phases: retain date-borrowed-from-nearby-subject, consolidation restatements-merge, repeats-in-one-batch, default-drops-chatter and noise-beside-a-routine, recall paraphrase-dislike. Manual review of LLM-graded criteria; native retrieval/structural assertions remain real. No external judge. Record exact wall and per-operation times, call counts, visible/thinking tokens, decision calls, retry/timeout and memory guard evidence. Baseline semantic failure is a comparison result, not grounds to omit a safe tuned test; stop at technical/resource/safety blockers. Fresh isolated server and bank each phase. No full scale or Hermes integration on this run.

Results pending.
