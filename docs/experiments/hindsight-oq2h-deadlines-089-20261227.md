# Hindsight request deadlines and retries on Gemma 4 26B oQ2h

27 December 2026 · [Phase 8 contention measurements](hindsight-oq2h-contention-089-20261227.md) · [Memory watchlist](documented-memory-problems-to-monitor.md)

**Trial one global Hindsight LLM slot with the existing 60 s Reflect attempt timeout.** It gave the fastest full Hermes Reflect result under load, 57.68 s versus 100.36 s at the deployed settings. The last consolidation finished 3.67 s later. Two slots with a 120 s provider timeout also avoided a retry and completed Reflect in 68.27 s. Both alternatives deserve another matched run before deployment.

At the deployed settings the **first provider attempt timed out, but Hermes got the answer**. This happened with the prefill guard off and all four models resident. In the fixed-input replay the longer timeout won on Reflect alone by 5 s over one slot. One slot completed the competing Retain about 36 s sooner. No configuration change was deployed.

## Design

An initial connectivity pilot was excluded. Each configuration ran on a fresh MacBook server and fresh NAS containers, in A, B, C order. We varied the Hindsight global LLM limit and Reflect attempt timeout. The application settings under test are `HINDSIGHT_API_LLM_MAX_CONCURRENT` and `HINDSIGHT_API_REFLECT_LLM_TIMEOUT`.

| Configuration | Global LLM slots | Reflect attempt | Other LLM attempts | Hermes Reflect | Hermes explicit Recall |
|---|---:|---:|---:|---:|---:|
| A · deployed settings | 2 | 60 s | 300 s | 120 s | 90 s |
| B · serialize | 1 | 60 s | 300 s | 120 s | 90 s |
| C · extend Reflect | 2 | 120 s | 300 s | 120 s | 90 s |

- **MacBook.** M1 Max, 64 GiB, downstream oMLX 0.8.9 from the same installed environment as Phase 8 (`e9ceb1d67d1f85db55610fab549e8e522b4dc5ca`). Private home, separate 24 GB cache, production model, memory, scheduler and sampling settings. The prefill guard stayed off. The scheduler limit stayed at eight. An independent watchdog monitored available memory, swap, pressure, disk, production RSS and established production connections.
- **Models.** Gemma-4-26B-A4B-it-oQ2h-fp16 for all five LLM roles, with thinking disabled. Temperature 0.1 for Retain, 0 for Consolidation and 0.9 for Reflect answers. The server used hs-embed-1, hs-decide-1-flash and hs-rerank-1 with RRF configured. We exercised explicit Retain, Recall and Reflect, and the automatic consolidation worker.
- **NAS.** Hindsight 1.4.1 from the installed image, fresh embedded PostgreSQL, two worker slots, zero reserved for consolidation. Per-operation LLM caps remained one for Retain, Consolidation and mental model refresh. Consolidation batch size two, parallelism one, completion limit 4,096. Reflect context budget 16,384. The configured two retries remained available. The two test containers in each condition shared an isolated network namespace with no external interface. A private relay carried only the test model routes over mutually authenticated TLS to the isolated MacBook listener.
- **Hermes.** The installed plugin and Hindsight client 1.3.3 ran in a separate copy of the Hermes image. We invoked the plugin's explicit tool methods directly. We retained the high Reflect budget, mid Recall budget, 2,048-token split Recall setting, reranker floor 0.25 and asynchronous Retain. We used a synthetic primary bank and an empty secondary bank. No production bank, session page, real conversation, upstream publication or paid generation was involved.

The Hermes plugin's `_tool_reflect` calls `_reflect` via the configured client timeout. The explicit Recall tool applies its own 90 s limit. Hindsight starts the provider attempt timer after acquiring permits. Hermes also waits for retrieval, decision calls, permit acquisition, backoff and delivery. A 120 s provider setting therefore leaves no guaranteed margin for the 120 s caller.

## Full plugin workload

A seed Retain stored synthetic facts about a service migration. After its jobs drained, explicit Recall and Reflect provided warm references. Each mixed run submitted two further asynchronous Retains 350 ms apart. At 2 s we asked Reflect for the original facts and a numbered explanation of a 36-entry synthetic migration ledger. Explicit Recall ran at 3 s and 12 s. After completing the jobs we checked Recall and Reflect again.

We measured elapsed times at Hermes, polled the isolated operations API and used server completion timestamps to measure the backlog. The drain check allowed a further two seconds to catch newly queued work. The times below exclude that check from background completion. Batch and worker rows can describe the same Retain. The correctness check looked for the seeded port, depot and approver. It did not grade the full ledger.

| Configuration | Warm Reflect | Busy Reflect | Busy Recall 1 / 2 | Last of two Retains | Last consolidation | Final Reflect |
|---|---:|---:|---:|---:|---:|---:|
| A · 2 / 60 | 11.32 | 100.36 | 0.23 / 0.23 | 41.34 | 75.21 | 7.80 |
| B · 1 / 60 | 11.35 | 57.68 | 0.15 / 0.70 | 22.22 | 78.88 | 7.57 |
| C · 2 / 120 | 11.43 | 68.27 | 0.26 / 0.28 | 41.59 | 78.73 | 7.82 |

All times are seconds. Background times start at the first mixed Retain submission. The other columns start at their respective tool invocations.

**Where the baseline time went.** The first attempt at the busy Reflect answer disconnected at 60.00 s. Hindsight retried 1.01 s later. The retry reused 7,872 of 7,879 prompt tokens and generated 1,308 tokens in a 32.10 s request. Hermes received the answer with 19.64 s left. The first call had already occupied a slot for a full minute. The measured 499 is the test relay's label for a disconnected caller. oMLX recorded the corresponding abort.

**One slot.** The final answer call reached the relay roughly 20 s after the Hermes tool started, and the call itself took 37.60 s. It generated 1,312 tokens on the first try. The first and second background Retains finished after 11.53 and 22.22 s. Consolidation finished 3.67 s later than in A. With this workload fewer slots avoided a retry without creating a persistent queue.

**Two slots with the longer deadline.** The first answer call succeeded in 60.96 s. It generated 1,309 tokens from a 7,877-token prompt. The first-token time was 11.81 s and generation averaged 26.64 tokens/s, compared with 8.30 s and 44.80 tokens/s in B. This run exceeded the original cutoff by 0.96 s. A's cancelled attempt might have needed a different amount of time.

**Correctness and backlog.** All seven reads per condition returned the seeded facts. Both mixed Retain acknowledgements arrived within 0.02 s in each run. All nine operation rows in each database completed, including the three parent batch rows. The largest sampled number of unfinished rows was four in every configuration. We saw no persistent backlog after these two queued writes.

The user inputs were held constant. The engine built a 7,879-token answer prompt in A and an 8,444-token one in B. Concurrent background writes, retrieval, decisions, cache reuse and sampled output lengths can change the work. We cannot attribute every second of the difference to the cap.

## Fixed-input provider replay

After the plugin workload, a separate process in each isolated Hindsight container ran the installed LLMProvider with its real semaphore, timeouts, backoff and retry path. The test supplied the synthetic [Phase 8 deadline pair](hindsight-oq2h-contention-089-20261227.md) directly to the provider. Its input payload digests matched the Phase 8 plans before provider processing. The actual scheduler inputs were 12,294 Retain tokens and 12,288 Reflect tokens. The JSON-mode Retain arrived with six more tokens than in the direct Phase 8 test. The 36-event prompts bypassed retrieval and worker processing. There was no Hermes deadline on this control.

| Configuration | Retain wall | Reflect wall | Reflect attempts at relay | First Reflect executor wait | First internal token after executor submission |
|---|---:|---:|---|---:|---:|
| A · 2 / 60 | 91.29 | 98.83 | 60.05 timeout + 37.75 | 17.75 | 46.96 |
| B · 1 / 60 | 54.48 | 94.88 | 41.16 | <0.01 | 18.42 |
| C · 2 / 120 | 90.63 | 89.88 | 89.84 | 17.78 | 47.05 |

Times in seconds. Provider wall time includes permit wait and any retry. Executor timestamps are host-side measurements. In B the Reflect provider call waited approximately 54 s before reaching the server. Its 41.16 s request stayed within the 60 s attempt deadline. In A the retry reused 12,281 prompt tokens. The extra attempt overlapped the unfinished Retain. The comparison captures duplicate work. The exact delay attributable to that retry alone remains unknown. All three successful Retains generated 1,534 tokens apiece and the Reflect answers 1,224 apiece. In C the first internal Reflect token still took 47.05 s from executor submission. The extension allowed generation to finish despite contention.

## Memory, queueing and model residency

A separate process sampled physical footprint and MLX active and pool bytes approximately every 50 ms. The table excludes teardown. Each condition includes the full workflow and provider replay. Idle was sampled after the replay and before shutdown.

| Configuration | Peak footprint (GiB) | Peak MLX active (GiB) | Idle footprint (GiB) | Minimum available host memory (GiB) |
|---|---:|---:|---:|---:|
| A | 15.04 | 12.91 | 12.26 | 29.58 |
| B | 14.90 | 12.86 | 12.27 | 29.45 |
| C | 15.58 | 12.94 | 12.24 | 29.37 |

Each private server ran for roughly five minutes including warm-up, full workflow and replay. All four models loaded once and stayed resident until deliberate shutdown. At idle, MLX active memory was about 10.75 GiB with an empty pool to measurement precision. Swap use was flat during each run and host pressure remained normal. No idle eviction, prefill memory rejection, 507, oMLX server error or Metal queue failure was observed. The two cancelled requests in A cleared at the scheduler within 45 ms of the abort request.

Across the three measured runs the relay observed 53 chat requests including startup verification and the fixed-input tests. All had thinking disabled and completed responses reported zero reasoning tokens. There were also 72 embedding requests, 44 System One requests and 30 reranks. Each of these helper calls succeeded.

**Memory predictions remain a separate problem.** Across 377 observed forwards, reclaim debt was zero. The C replay priced a 1,024-token step following a 36-token sample at 14.834 GiB versus 1.176 GiB of tracked growth. The estimates were observational, and the disabled prefill guard did not act on them. This result leaves the [earlier #4501 comparison](prefill-reclaim-4501-089-20261226.md) intact. Adding the proposed 300 s wait in #6848 would put more waiting inside the provider clock. Neither change addresses the demonstrated retry.

## Limits and next decision

This was one matched sequence per setting. The plugin ran against the test database and the MacBook through a private relay. It omitted the conversational agent, real session context, mental model refresh and prefetch drain. Additional calls, longer queues or concurrent foreground users can exhaust the caller deadline. No test here establishes a tail latency, a safe maximum concurrency or a long-duration memory trend.

Keep the current two-Mac split. Before any persistent change, repeat B and C with identical seeded bank snapshots, reversed run order and a sustained stream of writes. Measure the oldest waiting job, request completion at Hermes and retries. A longer attempt timeout consumes caller time and cannot eliminate engine contention. Keep the forecast experiments and Metal safety checks separate.

Only this report and the downstream watchlist changed. Test instrumentation stayed outside the serving tree. The isolated containers, databases, credentials, model links and caches were removed. Production settings, processes and memories were left alone.
