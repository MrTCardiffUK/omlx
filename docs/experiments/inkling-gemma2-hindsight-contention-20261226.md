# Inkling + Gemma 26B 2-bit contention experiment (26 Dec 2026)

Status: **blocked before consolidation; no concurrency outcome**. This is independent of the failed 4-bit quality-release gate documented in the 0.8.9 validation note.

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

## Result: native solo preflight blocked by model eviction

Both models were initially resident; the 2,958-token request completed with both resident. During the 8,610-token request, the adaptive prefill guard projected 26.29 GiB current + 7.13 GiB prefill = 33.42 GiB against a 32.19 GiB target. It LRU-evicted idle Gemma; the Inkling request then completed. Gemma remained unloaded through the remaining prompts. No TTL expiry, pinning, memory guard override, provider error or crash was involved in this eviction.

| Prompt tokens | Completion tokens | First delta (s) | First answer content (s) | Total (s) | Decode tok/s | Finish | Marker |
|---:|---:|---:|---:|---:|---:|---|---|
| 2958 | 2889 | 3.038 | 37.227 | 40.605 | 76.67 | stop | yes |
| 8610 | 992 | 7.515 | 18.471 | 22.585 | 65.32 | stop | yes |
| 17090 | 823 | 9.795 | 20.250 | 23.037 | 61.59 | stop | yes |
| 5784 | 3072 | 2.174 | none | 29.787 | 110.80 | length | no |

Three responses produced the requested marker. Fourth hit the generation cap with no final answer content (reasoning consumed the budget). All four requests completed at the transport level. The first-answer times above were measured from actual answer content, not provider-reported stream timing.

**Gate blocked:** the runner required both models to remain resident before the actual consolidation case; it exited 1 on that check. No consolidation trace or JUnit was produced, and no contended phase started. This is direct evidence of safe-guard prefill headroom eviction with the observed settings; it does not establish simultaneous GPU scheduling performance, a universal context limit, or 2-bit consolidation accuracy. No numerical overlap slowdown can be claimed. Native kernel rebuild solved the missing queue-sharing implementation but did not eliminate memory-headroom-based eviction. Keep the release gate closed and consider a separately authorized test of supported local-LLM settings / prefill scheduling before generalizing.
