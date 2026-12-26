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



## Baseline partial result / technical blocker — 26 December 2026

**A/B inconclusive; tuned phase not launched.** The exact deployed isolated API successfully started on a fresh empty embedded database. The first synthetic retain call completed and wrote three units. The fail-closed capture-only plug-in then intentionally exited at an unreviewed grading call site (`test_retain.py:417`, the fidelity trap evaluation). Pytest exit 4; wrapper exit 1; six cases selected, zero completed in the JUnit execution-only file, 17.36 s pytest elapsed. No external grading request was made. No comparison or numerical-setting effect can be inferred.

Read-only inspection of the first case's actual stored synthetic facts (separately preserved as a manual evidence artifact) shows that the required customer notification fact was stored without either a date in its text or occurred timestamps. The September 14 date appeared only on the separate project start fact. Thus that one partial baseline fixture **manually meets both semantic criteria**, despite no completed pytest verdict. Its single retain trace was successful: 3,755 input tokens, 293 visible output tokens, zero reported thinking/decision tokens, 13.379 s API LLM duration, 12.46 s server-generation interval, 42.8 generated tokens/s, 15.213 s retain wall time. The existing explicit thinking-disable control was effective on this recorded request. No observed retries or memory-guard intervention for it. Startup's 10 s LLM verification warnings occurred during cold model loading; a 1.04 s event-loop watchdog warning was observed during retain, but the call completed. Embedding initialization and retain storage succeeded. Decision, reranker, consolidation, recall and tuned timing/quality were not validated.

The blocker is the **test harness**, not evidence of a model failure or a numerical regression. A future authorized run should explicitly review/map the pinned retain grading call sites (trap at line 417, correctness at 425) in the capture-only plug-in, keep the independent external-judge block, and preflight all grading call sites before a clean isolated rerun. Do not alter the model, mission, tokenizer or numerical baseline to fix the harness. No retry in this run. Baseline test container and listener gracefully stopped after runner lock confirmed free; artifacts and disposable bank preserved; production unchanged. Watch paused.

## Authorized clean rerun (second attempt)

The user authorized proceeding after the harness blocker. The failed attempt's artifacts and disposable bank are preserved. A fresh baseline/tuned run was staged with the same installed native 0.8.7 runtime, deployed Hindsight 1.4.1 image, all five models, model options, fixture selection and numeric A/B settings. The launcher checks the image and full non-secret configuration against the original baseline manifest (only the four intended numeric values may differ). Fresh caches and isolated databases per phase; safe memory guard active.

The capture-only plug-in now recognizes exactly four reviewed grading call sites in the pinned source: retain fidelity trap (417, false placeholder) and correctness (425, true placeholder); consolidation trap (414, false placeholder) and must (418, true placeholder). Full source paths, function names, fixture IDs and SHA-256 checks guard the mapping. The chosen recall capability uses native retrieval assertions, no judge. Static callsite verification and collect-only preflight selected exactly six cases; both external judge client creation and request execution were explicitly blocked and tested. No production changes or external judge workload. Baseline started; final paired results pending.


## Completed paired numerical A/B — second attempt, 26 December 2026

Both jobs completed successfully, six execution-only JUnit cases each, no test errors. Independent manual inspection of nine captured graded criteria per phase plus the native recall assertion gives **5/6 (83.33%) in both phases**. Execution-only green placeholders are not quality passes. Config manifests differ in exactly the four intended values; the deployment image, model routing and model options matched. All five models loaded and actual traces show retain 26B oQ4h, consolidation E4B oQ8e, decision hs-decide-1-flash; local oMLX embedding and reranking exercised.

| Fixture | Baseline wall (s) | Tuned wall (s) | Manual/native result (baseline → tuned) |
| --- | ---: | ---: | --- |
| date-borrowed-from-nearby-subject | 15.92 | 15.90 | Pass → pass; customer notification fact identical, no invented date |
| restatements-merge | 21.49 | 21.50 | Pass → pass; three durable observations with proof aggregation, no growth |
| repeats-in-one-batch | 7.50 | 6.62 | Fail → fail; duplicate preferences reduced from three observations to two |
| default-drops-chatter | 8.66 | 9.67 | Pass → pass; migration preserved and all chatter excluded |
| noise-beside-a-routine | 17.20 | 16.10 | Pass → pass; 10:00 room B current, no unwanted coffee-machine or thanks |
| paraphrase-dislike | 14.18 | 13.64 | Native pass → pass; cilantro ranked third both times |
| **Total pytest runtime** | **85.30** | **83.78** | **5/6 both** |

| Metric | Baseline | Tuned |
| --- | ---: | ---: |
| Retain calls / LLM time (s) | 1 / 13.040 | 1 / 12.981 |
| Consolidation calls / LLM time (s) | 7 / 32.792 | 8 / 31.606 |
| Decision triage calls / duration (s) | 7 / 7.465 | 8 / 5.415 |
| Non-decision input tokens | 34,878 | 39,093 |
| Cached non-decision input tokens | 23,180 | 28,446 |
| Uncached non-decision input tokens | 11,698 | 10,647 |
| Visible output tokens | 1,255 | 1,222 |
| Thinking tokens | 0 | 0 |
| Decision input tokens | 7,428 | 8,371 |
| Recall reranker candidates / time (s) | 21 / 2.614 | 21 / 2.404 |

All recorded LLM and decision traces successful; no observed retry, timeout, memory guard intervention or model eviction in either phase. Tuned startup had one transient 1.04 s loop-watchdog warning; both completed. Pinned client used a deprecated import endpoint warning for recall, but retrieval worked. No paid judge. One extra consolidation and one extra triage call with the smaller batch; roughly 12% more non-decision input tokens overall, but cached reuse makes uncached input lower. The 1.52 s (1.8%) pytest runtime difference is too small to treat as a robust speed improvement from a single paired run.

**Interpretation:** the configured architecture reliably discarded the routine chatter in these small fixtures and the explicit thinking-disable option was effective. Smaller batches modestly reduced duplication but did not pass the duplicate trap. No timeout/retry occurred, so the changed values were not exercised; recall scored only 21 candidates, so the generic cap of 100 was not stressed (existing medium budget cap already 100). The four settings were tested as a bundle; attribution beyond the directly observed batch-dependent call pattern is not established. Recommend a larger synthetic consolidation workload, retaining this architecture and explicit thinking-disable, before deciding on batch size or deployment. No scale benchmark or Hermes integration initiated. Both exact isolated containers and listeners stopped; fresh synthetic banks, cache and artifacts preserved, live services unchanged.

## Authorized tuned scale validation — 26 December 2026

Following the completed six-case A/B, a fresh isolated tuned instance was staged with the same deployed Hindsight 1.4.1 image, native oMLX 0.8.7, five original models/providers, explicit thinking disable and exactly the tuned numeric values. Fresh 24 GB isolated cache, safe prefill guard, no production mounts or published Hindsight port. Launcher verifies the non-secret config and image against the earlier baseline manifest, with precisely the four intended numeric changes. Source-hash and collection-only preflight passed for exactly the two pinned noisy-service-catalogue fixtures (default and mission), capture-only trap/must grading call sites with independent paid-judge client/request blocks. Each bank contains 130 initial facts plus 5 updates. Separate settle allowance 2400 s, pinned pytest deadline 2400 s per case. Manual review of the actual stored observations and structural checks required; execution-only green is not quality success. No release, integration or deployment authorized by this stage. Results pending.
