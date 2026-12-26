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

### Scale results — completed 26 December 2026

Outcome: **0/2 full fixture passes** (two native structural assertion failures, zero pytest errors; exit 1). Both synthetic banks completed; neither timed out. Pytest wall 1931.5 s (32m 11s); no paid grading. Manual assessment of captured focused final observations met all six ordinary criteria and all seven mission criteria: ledger-sync explicitly moved from 8443 to 9443, billing-gateway current Nimbus, ledger-sink unchanged 8444, billing-api unchanged Atlas; no stale current port/owner or swapped service; mission focus contained no coffee/wifi/thanks chatter. These are not full passes: the pinned native twin/evidence check independently failed.

| Case | Initial + update facts (fixture) | Wave 1 → final observations | Pytest seconds | Consolidation calls (incl. dedup) | Input / cached / output / thoughts | Consolidation LLM seconds | Decision calls / input / seconds | Mean output tok/s (call wall) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Catalogue | 130 + 5 | 100 → 102 | 945.86 | 69 (67 + 2) | 607115 / 274737 / 21411 / 0 | 822.97 | 133 / 435755 / 151.72 | 26.0 |
| Mission | 130 + 5 | 107 → 109 | 985.36 | 68 (67 + 1) | 642454 / 279320 / 22123 / 0 | 865.70 | 133 / 433316 / 147.52 | 25.6 |

Native failures for the catalogue: the billing-gateway ownership transfer and payout-worker Atlas ownership were flagged as never consolidated. Mission: billing-gateway ownership transfer only. The current billing-gateway Nimbus observation is actually correct; however, the pinned twin check requires that the incoming fact was shown the previous billing-gateway/Atlas observation in the consolidation LLM request, or is linked to an observation containing the expected twin. The captured decision request selected the change relation and matching old observation in both cases; the final observation says Nimbus without history. Some request previews are truncated; exact fact-level source linkage cannot be established solely from those previews. Do not interpret the structural failure as proof that current ownership is wrong, that evidence is absent, or that a specific component is at fault. The ordinary case additionally lacks a final payout-worker ownership observation. This merits investigation of triage, trace completeness, and preservation of historical/evidence relationships before changing models.

All 137 consolidation/dedup and 266 decision traces marked successful, zero trace errors/recorded thinking tokens. Maximum consolidation request duration 17.0 / 20.29 s; maximum decision duration 1.66 / 1.60 s. No retry/timeout or actual eviction/guard rejection markers observed; 26 duplicate CREATE suppression warnings across both cases. Actual traced consolidation route E4B oQ8e-fp16 and decision hs-decide-1-flash; fixture directly supplies synthetic facts, so this does not validate 26B retain or reflect quality. The existing embedding/reranker configuration was preserved but the generic candidate-cap limit was not demonstrably exercised; 300 s timeout and two retries were not stressed. Previous six-case A/B 5/6 vs 5/6 and 85.30 vs 83.78 s; no matched scale baseline, so scale performance cannot be attributed to the numeric settings. Small batch consolidation incurred many sequential calls. Existing 0.8.7 run only; no claim this validates a different runtime or production readiness.

Gate stopped. Exact isolated container and listener gracefully stopped, synthetic bank/artifacts preserved, production listeners and stopped/running container states unchanged. No repeat, integration, deployment, external judge or release. Proposed next decision: separately investigate the structural twin/evidence failure, then validate the agreed patched 0.8.9 candidate in the isolated integration workflow before any explicitly approved live rollout.

## Authorized live patched 0.8.9 rollout and controlled scale comparison — 26 December 2026

After the preceding gate, the operator separately authorized upgrading both oMLX hosts before investigating consolidation further. Native builds of exact tree `24b1523ca39d250311593e483298c327452a725f` (nine downstream compatibility commits on v0.8.9) succeeded on both ARM Macs using the existing compatible Python 3.11 dependency set, fresh side-by-side wheels, and all five native kernel extensions imported, including quant_matmul command-queue sharing. Isolated generation smoke passed on Gemma E4B; Inkling initially produced only reasoning before an insufficient 32-token cap, then passed the corrected 3072-cap bounded smoke (48 completion tokens, visible marker, normal stop). Builds and smoke were independent of live servers. The original Homebrew 0.8.7 installations remain intact: the existing supervised service label now points at the pinned side-by-side 0.8.9 executable; an ordinary Homebrew service reinstall/restart may regenerate its original plist, so the custom runtime must be retained. Protected local copies of the original service and configuration enable rollback. No upstream release/publish.

Live services switched individually after verifying zero loaded models and no established connections. Both healthy from the NAS, authenticated model inventory exactly unchanged (15 and 12 visible, respectively; latter has 16 discovered), model settings and entire existing settings unchanged, live prefill guard disabled by operator choice. No production model or cache alterations; Hermes and Hindsight remain stopped, benchmark container running. MacBook pre-existing cluster multicast/local-network permission warning persists; model-settings schema version warning also observed, but model settings unchanged. Standalone API health is not evidence of working distributed inference. Ultra startup showed no new multicast socket errors in the observed interval.

A separate matched-runtime synthetic scale repeat was authorized: same Hindsight 1.4.1 image, pinned client/fixtures, identical tuned numeric configuration, unchanged five model routes and explicit thinking disable, same capture-only guard (no paid grading), fresh embedded database and 24 GB isolated cache, safe prefill guard in isolated test only. Only changed independent variable is the patched native 0.8.9 runtime (including its native kernels); both previous 0.8.7 and current 0.8.9 phases are single runs, so stochastic variability remains. Two identical 130+5 noisy catalogue fixtures (ordinary and mission). Source hashes verified and capture guard preserved. Compare actual current-value semantic criteria and independent twin/evidence check, source linkage and triage behavior, request timings, output tokens, and structural failures; preserve evidence and stop at a blocker. No Hermes integration or real-data rollout initiated by this experiment. Results pending.

### Decision endpoint compatibility defect observed during 0.8.9 scale run

The matched-runtime design is **confounded**. Read-only inspection of the installed 0.8.7 server shows the `/v1/systemone` decision route emits `X-Hindsight-Decision-Model` using the resolved serving model ID when the engine kind is Hindsight, and forwards it through its JSON/keepalive response helper (and appropriate typed errors). Exact patched 0.8.9 source and installed server omit that header entirely. Existing Hindsight 1.4.1 logs explicitly reject the decision response as not coming from the expected Hindsight plugin and log fallback of the fact to the consolidation LLM; the triage summaries report zero accepted decision input tokens while oMLX logs actual SystemOne inference on the requested decision model. The diagnostic's vLLM comparison is a compatibility heuristic, not evidence that vLLM is running. This is a regression relative to our installed 0.8.7; it has not yet been established whether upstream removed it or a local compatibility change was omitted in our port. The original gate's provenance failure is a separate issue.

Preserve the already-running isolated experiment to finish as a diagnostic only; compare rejected vs accepted decision requests and fallback workload, not a causal speed/quality comparison. No new requests, code patches, production changes or retries during the test. Suggested next fix after completion: minimally restore the required header from the working route, test actual HTTP protocol (resolved model ID for Hindsight decision engine only, ordinary JSON and keepalive responses, relevant error paths), then separately validate Hindsight acceptance before any new scale comparison or live patch. The header defect was not caught by the earlier generation-only smoke checks.
