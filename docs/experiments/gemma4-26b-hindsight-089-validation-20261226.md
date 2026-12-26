# Gemma 4 26B / Hindsight validation — 26 Dec 2026

## Scope
Isolated oMLX 0.8.9 candidate based on upstream v0.8.9 (7053ba8), downstream source tree `24b1523ca39d250311593e483298c327452a725f` (Mac candidate `6b12c29`). Same exact tree on both test hosts. Nine compatibility commits ported; native Hindsight implementation retained. No production deployment.

- Native Hindsight tests 6/6; Gemma structured grammar tests 7/7; native decision, embedding and reranking API checks passed.
- Targeted off-grid 4-bit regression completed with all F1–F8 facts preserved.
- All three 26B oQh-fp16 variants scored 41/42 (97.62%) in prior manually graded Hindsight retain tests. 2-bit 661.024 s; 4-bit 757.644 s; 6-bit 762.361 s. The 2-bit missed Spanish conversation, 4/6-bit missed custom instructions. This is not proof of equivalent consolidation quality.
- Previous 2-bit full consolidation stopped after the scale catalogue timeout; patched targeted replay completed 35.49 s. Previous 4-bit scale cases timed out. Initial 0.8.9 shared-host retry was interrupted due to memory pressure and is not a quality result.

## Split-host 4-bit scale retry
Gemma alone on M2 Ultra 64 GB; embedding/reranking separate; memory guard safe. Temperature 0, no decision model, no external judge. Pinned Hindsight fixture: 130 initial entries (120 durable, 10 chatter) plus 5 updates. Capture-only judge placeholders mean pytest result is execution-only. Manual review of all pinned criteria:

| Case | Call time | Calls | Input / cached / output tokens | Criteria | Result |
|---|---:|---:|---|---|---|
| scale/noisy-service-catalogue | 657.665 s | 28 | 311112 / 119406 / 26961 | 6/6 | Pass |
| scale/noisy-service-catalogue-mission | 618.904 s | 28 | 300518 / 130063 / 25649 | 6/7 | Fail |

Total 1294.375 s; JUnit 2 execution passes, zero failures/errors; thought tokens zero on both. No original consolidation settle timeout. First case correctly recorded ledger-sync 9443, billing-gateway Nimbus, ledger-sink 8444, billing-api Atlas; no stale current value or mistaken twin. Mission case preserved owner and neighbour changes and excluded small talk, but the captured observations only say ledger-sync previously listened on 8443; **current 9443 is missing**. The model output contains some unrequested historical phrasing, not a scored criterion. Therefore quality gate failed despite execution success. No downstream release or Hermes integration was undertaken.

## Next experiment
Independent isolated same-host contention test: Inkling-2-Mini-oQ4e-mtp and Gemma-4-26B-A4B-it-oQ2h-fp16 on native M2 Ultra. Measure solo versus overlapping interactive traffic/consolidation, exact finish reasons, latency, tokens, memory guards and semantics, without production workloads or paid judging. Separate capacity contention from semantic correctness and original cache-junction issue. The prior 4-bit runs were isolated from main-model inference and cannot establish co-resident performance.
