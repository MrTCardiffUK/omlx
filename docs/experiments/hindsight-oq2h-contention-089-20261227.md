# Hindsight contention on Gemma 4 26B oQ2h with oMLX 0.8.9

27 December 2026 · [Memory watchlist](documented-memory-problems-to-monitor.md) · [Phase 7](inkling-offline-prefill-replay-089-20261227.md)

**We reproduced a Reflect provider timeout on the MacBook with one Gemma model and the prefill guard off.** When Retain was already running, the second global slot let a long Reflect enter oMLX immediately. It spent 18.11 seconds waiting for the engine executor, reached its first internal token 47.51 seconds into its 60-second attempt and timed out. With one slot, the same Reflect waited 46.98 seconds outside the provider timer and completed in 41.20 seconds after dispatch. It still took 88.18 seconds end to end.

**The first candidate for a supervised trial is Hindsight's global LLM cap of one.** This addresses the measured failure by serializing calls before the provider timer starts. It can delay background work and long foreground calls. Confirm the actual caller deadline, queue wait and background backlog before changing production. A successful provider call can still miss an outer deadline. Hermes's recall timeout is specific to recall and cannot be assumed to be the deadline for Reflect.

This reproduces a mechanism for timeouts without cache eviction or memory rejection. It does not establish the cause of any particular historical production failure. Nothing was deployed.

## What ran

The test host was the Hindsight MacBook (M1 Max, 64 GiB). Its deployed native 0.8.9 environment matched the 721 Python files in the downstream source snapshot at `e9ceb1d67d1f85db55610fab549e8e522b4dc5ca` (tree `bce0c693826e77b2eff1c2880f9ecbb6d3ee0021`). Each condition started its own authenticated loopback server, private home and empty 24 GB SSD cache. All four local models were warmed before measurement. The production service stayed up. A separate watchdog stopped the experiment on production connections, an increase of more than 1 GiB in production RSS or host swap, abnormal VM pressure, less than 12 GiB available memory or less than 45 GiB free disk.

Default, Retain, Consolidation, Reflect and mental model refresh all select `Gemma-4-26B-A4B-it-oQ2h-fp16`. Three request types exercised that engine. The helper burst comprised 16 synthetic embedding inputs to `hs-embed-1`, 32 documents to `hs-rerank-1` and a System One decision to `hs-decide-1-flash`. We checked the decision model response header. No E4B, second chat model, RRF pipeline, refresh run or M2 Ultra inference participated.

The primary series used the installed Hindsight 1.4.1 OpenAI-compatible request settings and MacBook oMLX model, scheduler, sampling and memory settings. We checked the global and four role overrides for `chat_template_kwargs.enable_thinking=false`, the oMLX model setting and completion usage. Production and the primary series both had the prefill guard **off**. The oMLX scheduler limit stayed at eight. We used the installed Hindsight permit code and CrossLoopSemaphore on the MacBook, one synthetic bank, background Retain and Consolidation, foreground Reflect. The configured per-operation caps stayed at one for Retain, Consolidation and refresh. Reflect inherits the global limit. The deployed global limit is two (`HINDSIGHT_API_LLM_MAX_CONCURRENT=2`). The longer runs also verified the effective sampler temperatures at executor submission, with top-k 64 and top-p 0.95.

| Request | Temperature | Requested completion limit | Response | Provider attempt |
|---|---:|---:|---|---:|
| Retain | 0.1 | 64,000 | JSON object | 300 s |
| Consolidation | 0 | 4,096 | JSON object | 300 s |
| Reflect answer | 0.9 | omitted | Text | 60 s |

All primary timed chat calls used non-streaming HTTP, system and user messages, synthetic service records and illustrative schemas. Retain input text stayed within the 3,000-character chunk setting. Consolidation used two records. Reflect stayed within the configured 16,384-token input budget. Tokenized context was padded to control prefill cost. Calls used identical request bodies between conditions, verified by digest. Output length can vary with sampling. The test measures one provider attempt per call. It omits automatic retries, DB work, actual prompts, validation and repair, network travel to the NAS, tool loops and the rest of the Hermes pipeline.

Hindsight's `_attempt_permits` wraps the provider call. In `openai_compatible_llm.py`, the attempt context precedes the wall-clock timeout around `chat.completions.create`. Permit wait therefore adds to elapsed time outside the provider timer. Other caller deadlines can still expire. Queue time, provider time and an entire operation's wall time have different meanings.

## Short requests

After a sequential reference, Retain arrived at 0 s, Consolidation at 0.15 s and Reflect at 0.40 s. The mixed run added three helper bursts, starting after 1 s and then 4 and 6 s after the preceding burst finished. Inputs were 6,144, 4,096 and 2,048 tokens respectively. The two overlapped conditions generated 348, 67 and 127 tokens in each configuration, with zero cached prompt tokens. Each row is one trial. The two-slot server ran first.

| Workload | Slots | Retain | Consolidation | Reflect permit | Reflect provider | Reflect elapsed | Batch |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sequential | 2 | 16.84 | 7.52 | <0.01 | 5.21 | 5.21 | 29.58 |
| Sequential | 1 | 16.84 | 7.51 | <0.01 | 5.20 | 5.20 | 29.55 |
| Overlap | 2 | 29.21 | 20.01 | 19.76 | 8.95 | 28.71 | 29.21 |
| Overlap | 1 | 16.41 | 28.88 | 16.01 | 5.28 | 21.29 | 29.03 |
| Overlap with helpers | 2 | 29.67 | 20.62 | 20.39 | 9.14 | 29.53 | 29.93 |
| Overlap with helpers | 1 | 16.63 | 29.10 | 16.23 | 5.28 | 21.51 | 29.25 |

All times in seconds. Elapsed includes permit wait. Batch runs from first arrival to last chat response. With a single permit, Hindsight gives waiting foreground Reflect the next turn ahead of queued Consolidation. With two permits both background calls have already entered oMLX. The foreground preference cannot interrupt either one. Helpers added 0.82 s to Reflect at two slots and 0.22 s at one, much smaller than the effect of overlapping Gemma calls. The slowest of 24 helper calls was 0.49 s.

| Mixed call | Slots | Arrival to first scheduler token (s) | oMLX prompt tokens/s | Generated tokens/s |
|---|---:|---:|---:|---:|
| Retain | 2 | 8.98 | 684 | 16.8 |
| Retain | 1 | 9.03 | 681 | 45.8 |
| Consolidation | 2 | 18.50 | 222 | 31.5 |
| Consolidation | 1 | 27.67 | 695 | 46.8 |
| Reflect | 2 | 25.43 | 407 | 31.0 |
| Reflect | 1 | 19.37 | 653 | 59.4 |

These rates are oMLX usage metrics. Prompt timing includes delays within the server. The first scheduler token precedes the complete non-streaming HTTP response. In the two-slot mixed run, Consolidation took 8.83 s from permit acquisition to scheduler insertion and another 0.036 s to its first prefill. The one-slot run spent 21.77 s waiting for its permit, then about 0.008 s to first prefill.

### Earlier guard-on control

Four independent servers ran in 1–2–2–1 order with the safe guard enabled, temperature zero, streaming and fixed completion limits (256, 384, 128). Mixed Reflect elapsed was 18.27 and 18.17 s at one slot, 29.39 and 29.15 s at two. All 36 chat and 48 helper calls completed. The four models stayed loaded. Peak sampled process footprint was 14.53–14.68 GiB at one slot and 16.10 GiB at two. These controls differ in sampling, output lengths, response format and guard state. They cannot isolate the effect of disabling the guard.

## Longer requests and deadlines

Three more fresh servers each ran two comparisons in order. One global slot and the current two slots used the Hindsight limit code unchanged. The third condition kept two global slots and bound the three background operation buckets to one shared semaphore in the test harness. This tests the idea of leaving room for a foreground call. The installed per-operation limits are separate. There is no assumption that setting each to one implements a shared limit.

1. **Long background work.** Retain 12,288 tokens, Consolidation 8,192 and Reflect 4,096. Same arrival order and helper bursts as in the mixed run. A second Reflect with a deliberate one-second outer deadline arrived at 0.60 s to test cancellation while queued.
2. **Reflect deadline.** Retain and Reflect each had 12,288 prompt tokens and 36 synthetic events. Reflect arrived 0.40 s after Retain. No Consolidation or helper calls ran during this pair. There was no artificial delay or shortened attempt timeout. A short follow-up checked recovery.

| Long mixed workload | Retain elapsed | Consolidation elapsed | Reflect permit | Reflect provider | Reflect elapsed | Batch |
|---|---:|---:|---:|---:|---:|---:|
| One slot | 47.77 | 69.57 | 47.39 | 8.47 | 55.85 | 69.73 |
| Two slots | 73.04 | 40.40 | 40.17 | 14.60 | 54.77 | 73.04 |
| Two, shared background | 57.56 | 71.22 | <0.01 | 16.87 | 16.87 | 71.37 |

Times in seconds. With two slots, Consolidation was inserted promptly but waited 18.11 s inside the scheduler before prefill began. With the shared background permit, Reflect reached the executor about 5 ms before Retain despite arriving later at the client. Its 16.87 s outcome is sensitive to order. It should be replicated with Retain already generating before assuming a foreground latency guarantee.

| Deadline pair | Retain elapsed | Reflect permit | Reflect executor queue | First internal token after permit | Reflect provider | Reflect elapsed |
|---|---:|---:|---:|---:|---:|---:|
| One slot | 47.36 | 46.98 | <0.01 | 18.46 | 41.20 | 88.18 |
| Two slots | 74.77 | <0.01 | 18.11 | 47.51 | 60.00 timeout | 60.00 |
| Two, shared background | 74.61 | <0.01 | 17.93 | 47.30 | 60.00 timeout | 60.00 |

In the two-slot deadline pair, Reflect spent 0.014 s before executor submission, 18.114 s waiting for scheduler insertion on that executor, 0.042 s from insertion to first prefill, and 29.226 s from first prefill entry to last prefill exit. The last interval includes interruptions. Only 12.49 s remained after its first internal token. The shared-background condition repeated the timeout because one Retain and one Reflect can still run together. With one slot, Reflect generated 1,224 tokens at 53.82 tokens/s after prefill and finished normally. Retain produced 1,237 tokens in both runs. Its generation rate fell from 42.64 to 21.99 tokens/s with overlap.

The two configured retries were excluded to avoid resubmitting work and obscuring the first failure.

### Cancellation and recovery

All three deliberate one-second cancellations expired before dispatch. No corresponding scheduler insert occurred. Two further probes per server forced disconnects at two seconds, once with 8,192 input tokens during prefill and once with 512 during generation. The scheduler finished processing aborts 0.829–0.843 s and 0.014–0.028 s after cancellation respectively. The immediate 256-token follow-ups returned in 1.94–1.95 s and 1.08–1.11 s. The two genuine 60 s provider timeouts cleared at the scheduler in 35 and 45 ms. After each pair drained, the 384-token recovery request succeeded in about 1.7 s. These measurements do not imply instant cancellation of work already submitted to Metal.

## Memory and reclamation

We sampled the isolated process footprint and MLX active and cached bytes at approximately 50 ms intervals. Host availability, swap and pressure were checked about once a second. Maxima are sampled separately and can occur at different times. Idle is five seconds after the last call with all four models still loaded.

| Workload | Global slots | Peak footprint (GiB) | Peak MLX active (GiB) | Peak pool (GiB) | Idle footprint (GiB) |
|---|---|---:|---:|---:|---:|
| Short | 2 | 14.76 | 12.81 | 1.35 | 12.26 |
| Short | 1 | 14.54 | 12.37 | 1.35 | 12.28 |
| Long and deadline | 1 | 14.91 | 12.85 | 1.55 | 12.34 |
| Long and deadline | 2 | 15.57 | 12.85 | 1.74 | 12.39 |
| Long and deadline | 2, shared background | 14.95 | 12.75 | 1.74 | 12.36 |

All five primary servers loaded the four engines once each and retained all four through idle. We observed zero prefill eviction consultations, unloads before shutdown, 507s or memory rejections. Host available memory stayed at or above 29.05 GiB. Swap use was flat and pressure stayed normal. After five seconds idle, MLX active was 10.75 GiB with an empty MLX pool to measurement precision. The last shutdown samples showed essentially zero active and pool bytes.

The primary series had 40 completed chat requests including recovery probes, two provider timeouts and nine deliberately shortened cancellations. All 51 helper calls succeeded. All completed timed chats reported zero reasoning tokens and zero cached prompt tokens. All requested JSON responses parsed as objects. We did not score their factual quality.

### Forecast check

With the guard off, the existing transient estimate was queried for observation just before each forward. We also priced each executed width against the [frozen Phase 7 rule with a safety margin](inkling-offline-prefill-replay-089-20261227.md). Neither number controlled admission. We compared predicted additional bytes to positive tracker growth (including attributable pool memory) and to per-forward MLX peak minus starting active bytes. MLX counters cover the whole test process and can include helper work. These deltas and the sampled process peak answer different questions. The score includes the main chat requests through cancellation where applicable. It excludes warm-up, forced cancellations and follow-up probes.

| Forecast over 405 forwards | Target | Mean absolute error (GiB) | Underestimates | Worst shortfall (GiB) | Worst excess (GiB) |
|---|---|---:|---:|---:|---:|
| Current | Tracker growth | 0.912 | 114 | 1.066 | 22.273 |
| Phase 7 | Tracker growth | 0.660 | 1 | 0.356 | 6.664 |
| Current | Peak active rise | 0.982 | 94 | 0.842 | 22.624 |
| Phase 7 | Peak active rise | 0.823 | 0 | 0 | 6.820 |

The shared-background run captured a useful adjacent pair. At 64 tokens the frozen forecast priced 0.776 GiB against 1.132 GiB tracker growth, a new miss on oQ2h. The next 1,024-token step illustrates extrapolation from a short sample. The current estimator priced **23.550 GiB** against **1.277 GiB** growth, with zero reclaim debt. The frozen forecast priced 1.589 GiB. Reclaim debt was zero across all 405 scored forwards. This overestimate occurred during the mixed run, separate from the deadline pair. It did not cause a guard decision. The largest observed tracker growth and active rise in the series were 1.588 and 1.332 GiB respectively.

## Implications for the watchlist

- [#4417](https://github.com/jundot/omlx/issues/4417) and [#4501](https://github.com/jundot/omlx/pull/4501) concern reclaim pricing. The [earlier direct comparison](prefill-reclaim-4501-089-20261226.md) stands. This timeout occurred without an eviction consultation. The prefill guard was off.
- [#6817](https://github.com/jundot/omlx/issues/6817) and [#6848](https://github.com/jundot/omlx/pull/6848) address rejection while waiting for memory. No such rejection occurred. An extra wait inside oMLX runs on the provider clock and could consume all 60 seconds for Reflect or all 300 seconds for a general attempt.
- [#1970](https://github.com/jundot/omlx/issues/1970) covers cross-model admission. The deadline failure needed only two calls on one chat engine. The helper bursts affected timings, but were absent from the deadline pair.
- [#4057](https://github.com/jundot/omlx/issues/4057) and [#5223](https://github.com/jundot/omlx/issues/5223) remain relevant to forecast error. Keep the forecast experimental. A better replay score alone cannot establish safe admission under pressure.
- [#5539](https://github.com/jundot/omlx/issues/5539) concerns sustained Inkling growth. Inkling was outside this workload. For [#4224](https://github.com/jundot/omlx/issues/4224) and [#4637](https://github.com/jundot/omlx/pull/4637), queue sharing succeeded and no GPU command-queue failure appeared. This does not stress multiple simultaneous chat streams across engines.

## Scope and source changes

The diagnostic harness lived outside the source tree. It recorded monotonic times for permits, scheduler insertion, prefill, first token, completion, abort, engine lifecycle and queue sharing. The longer tests also timestamped executor submission. In `omlx/engine_core.py`, each EngineCore owns a single-worker executor. Both scheduler insertion and scheduler steps go through it, protecting MLX stream ordering during prefix cache work. Executor wait measures a host queue. These timings cannot isolate GPU kernel execution. The single queue identity check covers the observed Gemma stream only.

All experimental servers shut down and the temporary credentials, model links and caches were removed. No serving source, model weights, production configuration or routing changed. No real Hindsight memories, paid inference or upstream writes were used. Only the downstream experiment report and watchlist changed. The synthetic workload cannot establish how frequently the failure occurs in production. An idle host, one synthetic bank and a small number of matched runs do not measure sustained throughput or long-term memory growth.
