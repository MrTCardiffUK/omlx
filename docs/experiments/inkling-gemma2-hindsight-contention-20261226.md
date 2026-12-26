# Inkling + Gemma 26B 2-bit contention experiment (26 Dec 2026)

Status: **running; no concurrency outcome yet**. This is independent of the failed 4-bit quality-release gate documented in the 0.8.9 validation note.

## Preflight findings

- Native M2 Ultra 64 GiB, source tree `24b1523ca39d250311593e483298c327452a725f`, same 0.8.9 compatibility candidate, not production.
- Initial source-only isolated instance had no native `quant_matmul.share_command_queue` extension. Two live engines warned about separate Metal command queues and potential firmware hang (#4224). The isolated TTL was also 0 seconds (immediate idle eviction, **not** no timeout); switching models caused repeated unloads even though both fitted. Interrupted this invalid baseline without running concurrent inference. Its 768-token Inkling cap also truncated all four sample generations, so not a comparative result.
- Built all five native custom-kernel extensions in a separate clean copy of the exact candidate on the target Ultra (attention, lowbit, oQh, quant_matmul, sparse_index all available, queue-sharing symbol verified). First build attempt found no cmake executable on PATH; resolved using existing pinned cmake package binary. No global dependency or production installation changes.
- New isolated configurations use idle TTL null, no model pinning, safe guard on, same 16 GB disk-cache ceiling per fresh instance, existing native dependency versions, MTP enabled for Inkling. Actual co-residency verified via authenticated model-status endpoint after sequential warmup: Inkling 17.16 GiB + Gemma 8.99 GiB = 26.15 GiB model memory accounted (28,077,121,486 bytes). No lifetime eviction at that checkpoint.

## Comparative design

1. Solo: both models resident; four fixed synthetic interactive operations prompts (80, 240, 480, 160 event rows; up to 3072 tokens per request, thinking enabled), then actual Hindsight pinned noisy service catalogue scale case (130 initial entries + 5 updates).
2. Contended: fresh separate instance/cache; same models, warmup, safe guard, prompt set and Hindsight fixture. Four interactive requests staggered during consolidation. Verify actual overlap, first generated and first visible token, response duration, decode rate, finish reason, visible output/marker, output tokens, model residency, errors and consolidation correctness/timing. Verify solo server unloaded before entering contended phase; only one instance actively serving inference at a time.
3. Embedding/reranking on separate host, no decision model (like-for-like with prior scale tests), no external judge. Actual semantic criteria must be manually reviewed; execution-only capture placeholders are not a quality pass.

Production services remain unchanged. The result must not be generalized to full Hermes production or 0.8.9 release readiness.
