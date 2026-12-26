# Hindsight local-hosted LLM settings — 2026-12-26

Status: staged, not a quality or performance result. Prior same-host dual-model contention experiment did not establish actual overlap because the safe prefill memory guard evicted the second model. No release or Hermes integration gate is reopened.

## Test configuration

Pinned Hindsight source: `7b46a07c82f997903230f0fb33deafe9dfd2e22b`. Isolated oMLX candidate 0.8.9 tree `24b1523ca39d250311593e483298c327452a725f` (no loop guard), Gemma 4 26B-A4B oQ2h-fp16 only, single 64 GiB Apple Silicon host. Source-based candidate; not the native five-extension Ultra build. Safe prefill guard remains active. Fresh bounded SSD cache. No decision model, synthetic fixture banks only, no paid judge.

```yaml
HINDSIGHT_API_LLM_MAX_CONCURRENT: "4"
HINDSIGHT_API_RETAIN_LLM_MAX_CONCURRENT: "1"
HINDSIGHT_API_CONSOLIDATION_LLM_MAX_CONCURRENT: "1"
HINDSIGHT_API_LLM_TIMEOUT: "300"
HINDSIGHT_API_LLM_MAX_RETRIES: "2"
HINDSIGHT_API_LLM_REASONING_EFFORT: "low"
HINDSIGHT_API_CONSOLIDATION_LLM_BATCH_SIZE: "2"
HINDSIGHT_API_RERANKER_PROVIDER: "local"
HINDSIGHT_API_RERANKER_LOCAL_BUCKET_BATCHING: "true"
HINDSIGHT_API_RERANKER_LOCAL_MAX_CONCURRENT: "2"
HINDSIGHT_API_RERANKER_MAX_CANDIDATES: "100"
HINDSIGHT_API_RERANKER_LOCAL_FP16: "false"
HINDSIGHT_API_EMBEDDINGS_PROVIDER: "local"
HINDSIGHT_API_EMBEDDINGS_LOCAL_MODEL: "BAAI/bge-small-en-v1.5"
```

All knobs exist in pinned config. Local default reranker is cross-encoder/ms-marco-MiniLM-L-6-v2; both models and dependencies were already cached in benchmark environment. Use offline loading. Optional global concurrency 2, FlashRank, and FP16 are separate comparisons, not combined in first test; FP16 is not recommended for CPU in the pinned config. Global concurrency 4 is higher than the previous deployed global 2, although lower than pinned default 32. Retain and consolidation concurrency are independently limited to one. Pinned timeout default 120 s and retry default 3; consolidation default batch size 8; local reranker default maximum concurrency 4 and candidate cap 300.

Changing embedding model/provider may change vector space even at the same dimension; no migration or switch for existing banks without an explicit re-embedding plan. The low reasoning effort is sent by the OpenAI-compatible provider where supported; oMLX includes template fallback, but Gemma template does not expressly reference the effort value. Verify actual behavior, not just configuration. Do not combine with a forced disable-thinking override in this trial.

## Retain mission candidate (separate synthetic validation)

Retain only explicit, durable information likely to be useful in future conversations: stable preferences and constraints, consequential decisions and commitments, project state and open actions, verified facts and important dated milestones. Prefer one concise fact per distinct item. Do not retain greetings, small talk, repeated confirmations, speculative suggestions not accepted, temporary tool output, routine progress chatter, or duplicate details. Preserve exact names, dates, identifiers and latest values only when necessary for future action. Record changes as such; never treat superseded values as current. Distinguish user-stated facts from hypotheses, plans and assistant statements; do not invent or infer missing facts. Skip storing any item that has no likely future relevance. Do not retain passwords, keys or secrets.

Pinned source documents retain_mission as a per-bank declarative focus prepended to the user message; retain_custom_instructions requires custom extraction mode. Prefer a mission over replacing extraction guidelines. Do not change pinned fixture missions for an apples-to-apples evaluation. Validate retention precision and recall on disposable synthetic material before applying to a real bank.

## Gates and metrics

1. Capture-only pinned default-drops-chatter and noise-beside-a-routine smoke tests, explicitly review retained observations against fixture criteria.
2. Only if smoke semantics pass, pinned scale/noisy-service-catalogue and mission cases. Batch size 2 reduces facts per call but can increase total requests. Measure actual duration, per-call prompt and generation tokens, attempts, failures, memory guards and thinking/loop evidence. 300 s API timeout is not the total case deadline; a separate longer 2400 s settle allowance is staged for scale. Capture-only placeholder pytest success is not a quality pass.
3. Review retention mission separately (avoid storing trivia without losing updated durable facts). Optional concurrency and reranking variants should be tested individually only if justified.
4. No further gate, deployment, upstream publication, or real-data access inferred from results.

Results pending.
