# Gemma 4 26B on oMLX 0.8.9 · A second text request waits behind long prefill

28 December 2026 · Stage 14 · [Downstream watchlist](documented-memory-problems-to-monitor.md)

**Chunked prefill helped short text requests enter a busy engine. Keep the single Hindsight permit for the tested deployment.** The setting reduced the queue before scheduler insertion. With two long requests running together, the foreground call still exceeded its deadline in every trial. No scheduler patch or production change was made.

## Isolated configuration change

For the two-permit comparison the only configuration difference between servers was in `settings.json`. The scheduler already used balanced priority and decode fairness.

```diff
-    "chunked_prefill": false,
+    "chunked_prefill": true,
```

This field belongs to `scheduler`. The test changed it before starting each private server. It did not add executor workers, change queue sharing, alter sampling limits or extend the provider deadline.

## Timing results

The table times are in seconds. *Off* and *On* refer to the chunked prefill setting. Runs 1 and 2 have two Hindsight permits. *One off* and *One on* are single-permit controls. Permit is the foreground wait before the provider timer starts. Executor is the wait from foreground executor submission to scheduler entry. First token starts at provider dispatch, including executor wait. Total Reflect and Retain total include each call's own permit wait. Pair total starts with the first client invocation and ends when both calls have returned or timed out.

### Short Reflect arriving during Retain prefill

| Run | Permit | Executor | First token | Provider | Total Reflect | Retain total | Pair total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Off 1 | 0.00 | 11.390 | 13.69 | 16.92 | 16.92 | 27.52 | 27.52 |
| On 1 | 0.00 | 0.964 | 2.93 | 10.87 | 10.87 | 28.81 | 28.81 |
| On 2 | 0.00 | 0.966 | 2.94 | 10.40 | 10.40 | 28.68 | 28.68 |
| Off 2 | 0.00 | 11.419 | 13.63 | 16.86 | 16.86 | 27.53 | 27.53 |
| One off | 23.33 | 0.000 | 1.77 | 3.38 | 26.71 | 24.34 | 27.74 |
| One on | 23.38 | 0.000 | 1.78 | 3.39 | 26.77 | 24.43 | 27.82 |

With two permits the mean executor wait fell from 11.405 s to 0.965 s and the first token arrived at 2.94 s instead of 13.66 s. Mean time to the full 95-token answer fell from 16.89 s to 10.64 s (37%). Retain finished about 1.22 s later with chunking on. Its output length was 538 tokens in all four runs.

The order reversed inside the engine. With chunking off the first Retain prefill occupied one scheduler call for about 11.8 s. With chunking on, all 95 foreground tokens were produced during the span of the background prefill. The maximum gap between those tokens rose from 33 ms to about 520 ms. This test used non-streaming responses, so a shorter time to the whole answer says little about streaming smoothness.

### Long Reflect arriving during Retain prefill

| Run | Permit | Executor | First token | Provider | Total Reflect | Retain total | Pair total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Off 1 | 0.00 | 17.883 | 47.14 | 60 (timeout) | Timeout | 74.67 | 74.67 |
| On 1 | 0.00 | 0.947 | 37.56 | 60 (timeout) | Timeout | 74.35 | 74.35 |
| On 2 | 0.00 | 0.953 | 37.53 | 60 (timeout) | Timeout | 74.33 | 74.33 |
| Off 2 | 0.00 | 17.917 | 47.08 | 60 (timeout) | Timeout | 74.52 | 74.52 |
| One off | 46.53 | 0.000 | 18.48 | 41.21 | 87.74 | 46.96 | 88.17 |
| One on | 46.62 | 0.000 | 18.57 | 41.28 | 87.90 | 47.07 | 88.35 |

With two permits, chunking cut mean executor wait from 17.90 s to 0.95 s. The first token moved from 47.11 s to 37.55 s. Both long prompts now took turns before either could start decoding. Retain's first token moved from about 18.34 s to 33.63 s. The two long prefills ran separately, without packed forwards.

Reflect was still generating at cancellation in all four trials. It had produced 371 and 375 internal tokens with chunking off and 652 in each run with it on. Those counts describe partial work. They are not completed outputs. All four aborts cleared within 51 ms of the scheduler abort request. The recovery requests succeeded in 1.67–1.68 s.

Both single-permit controls finished the full 1,224-token answer. With chunking off, 46.53 s passed before dispatch and the model call took 41.21 s. With it on, the same intervals were 46.62 and 41.28 s. The 60 s provider limit excludes permit wait. Both took nearly 88 s from client invocation. This harness did not run the rest of the Hermes operation.

### Retain arriving during Reflect generation

| Run | Permit | Executor | First token | Provider | Total Reflect | Retain total | Pair total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Off 1 | 0.00 | 0.000 | 2.92 | 26.78 | 26.78 | 29.26 | 32.58 |
| On 1 | 0.00 | 0.000 | 2.91 | 26.82 | 26.82 | 29.34 | 32.66 |
| On 2 | 0.00 | 0.000 | 2.92 | 26.65 | 26.65 | 29.32 | 32.65 |
| Off 2 | 0.00 | 0.000 | 2.91 | 26.68 | 26.68 | 29.39 | 32.71 |
| One off | 0.00 | 0.000 | 2.92 | 9.46 | 9.46 | 27.42 | 30.75 |
| One on | 0.00 | 0.000 | 2.92 | 9.47 | 9.47 | 27.50 | 30.83 |

Under two permits the background prefill took the resumable path in every run. Each ran 33 prefill calls. Of 393 foreground tokens, 189–192 were generated between the start of the first background prefill call and the end of the last. The longest gap between foreground tokens was 549–556 ms. The foreground answer completed in 26.65–26.83 s regardless of the initial setting. There was no evidence here of an ongoing decode being blocked for the entire background prefill.

Serializing calls also has a cost for short arrivals. The first pair's short answer completed in about 26.7 s under one permit, compared with 10.4–10.9 s under two permits with chunking. With the foreground request already decoding in the third pair, one permit let it finish in under 9.5 s, while Retain waited about 6.1 s before dispatch. The best choice depends on which request enters first.

## Where the wait occurs in v0.8.9

1. [EngineCore creates one worker for the engine](https://github.com/jundot/omlx/blob/v0.8.9/omlx/engine_core.py#L435-L442). [Request insertion](https://github.com/jundot/omlx/blob/v0.8.9/omlx/engine_core.py#L902-L919) and [scheduler steps](https://github.com/jundot/omlx/blob/v0.8.9/omlx/engine_core.py#L629-L655) share that worker to preserve MLX stream ordering. We measured the interval from executor submission to entry into `Scheduler.add_request`. This is a host-side queue measurement. It does not time individual Metal kernels.
2. With [chunked prefill off](https://github.com/jundot/omlx/blob/v0.8.9/omlx/settings.py#L357-L375), an uncontended text request can [take the external prefill path](https://github.com/jundot/omlx/blob/v0.8.9/omlx/scheduler.py#L14858-L15008). It can run many model forwards inside one scheduler call. A later request queued on the same executor cannot make itself visible to the scheduler mid-call.
3. With chunking on, the first long prompt uses the resumable path. After an expensive prefill step [the engine ends its burst](https://github.com/jundot/omlx/blob/v0.8.9/omlx/engine_core.py#L589-L600). With no active decode, [a waiting prompt that fits one step can go first](https://github.com/jundot/omlx/blob/v0.8.9/omlx/scheduler.py#L16929-L16976). A second long prompt has no such preference. When decode is already running, the scheduler can force a long text prefill onto the resumable path even with the setting off. [Decode debt](https://github.com/jundot/omlx/blob/v0.8.9/omlx/scheduler.py#L7173-L7232) then spaces out successive chunks.

[Issue #5148](https://github.com/jundot/omlx/issues/5148) provides context for the short-arrival path. [PR #7017](https://github.com/jundot/omlx/pull/7017) proposes a different ordering for competing cold prefills. [PR #6391](https://github.com/jundot/omlx/pull/6391) concerns delivery of already available output. We did not apply either proposal. These measurements cover non-streaming text on one chat engine.

## Reproduction

Hardware and software

- Apple M1 Max, 64 GiB unified memory, macOS 27.2.1, MLX 0.32.5, mlx-lm 0.32.3.dev8+g0d4d3d04f, mlx-vlm 0.8.1, native downstream oMLX 0.8.9 at `e9ceb1d67d1f85db55610fab549e8e522b4dc5ca`. All 721 installed Python files matched the snapshot. The Git blob IDs of `omlx/engine_core.py`, `omlx/scheduler.py` and `omlx/settings.py` also matched upstream v0.8.9. This was a release comparison using one build, without a run on upstream main.
- One fresh authenticated loopback server, private home and empty 24 GB SSD cache per run. The MacBook's existing host watchdog checked connections to the production process, available memory, pressure, swap, disk and production RSS. No live requests or bank contents were replayed.
- Gemma-4-26B-A4B-it-oQ2h-fp16 handled both chat roles. We warmed it and hs-embed-1, hs-rerank-1 and hs-decide-1-flash. Only Gemma ran during the timed pairs. The scheduler allowed eight requests with a 2,048-token prefill step, context prefill priority, balanced concurrency and decode fairness enabled. The prefill memory guard was off throughout, matching the headless deployment.
- We reused the [Phase 8 permit and request harness](hindsight-oq2h-contention-089-20261227.md). Two Hindsight permits allowed foreground and background calls into the same engine. Four trials ran with `scheduler.chunked_prefill` off, on, on and off. Two further controls used the Stage 13 single shared permit, first with chunking off and then on. Only the private settings files changed. No separate role hints or priority metadata were passed to oMLX.

Procedure

1. Warm the engines, then prepare non-streaming chat completions. Use a different system prefix for each case and role. Pad archived synthetic depot records to the exact chat-template token counts below. Use the same ordered service ledger for both roles. Each line gives a date, group, service number, depot and old and new ports. Retain asks for a JSON object with one fact per line. Reflect asks for one numbered sentence per line including the original details.
2. Set `chat_template_kwargs.enable_thinking=false`, top-p 0.95 and top-k 64. Retain uses temperature 0.1, JSON object mode, a 64,000-token completion limit and a 300 s provider budget. Reflect uses temperature 0.9, no explicit completion limit and a 60 s provider budget. Start the attempt clock after permit acquisition and omit retries. This isolates the provider path without the Hermes caller, database, retrieval or consolidation.
3. For the first two cases, dispatch Retain, observe entry into its first prefill, then submit Reflect 400 ms later. In the third case submit Reflect first, observe its first internal token, then submit Retain 400 ms later. Wait for both calls to finish or cancel before moving on. Immediately after the long pair, check a 384-token single-event Reflect request. Check model status after each pair and again after five seconds idle.

| Case | Retain input tokens / events | Reflect input tokens / events | What it measures |
|---|---:|---:|---|
| Short arrival | 8,192 / 12 | 1,024 / 3 | A short prompt arriving during long prefill |
| Long arrival | 12,288 / 36 | 12,288 / 36 | Equal-length prompts under the provider deadline |
| Active decode | 8,192 / 10 | 2,048 / 12 | A long prefill arriving during foreground generation |

An excluded pilot used client dispatch order alone. The smaller second prompt reached the executor before the first. The server-side triggers above remove that ambiguity. The trigger clocks are local monotonic timestamps. The time to first token below ends at the scheduler's first generated token. The non-streaming caller waits for the entire answer.

### Synthetic input recipe

A matching reproduction should use uncached prompts and verify the following conditions at the scheduler. Client arrival order alone was insufficient.

- Use chat-completions messages with a distinct synthetic system prefix per pair and role. Repeat neutral depot archive records and pad the system message using the model's chat-template tokenizer until the full request has the target input length. Keep the user message unchanged.
- Number rows from 1. For row *i*, use day `1 + i % 28` in March, group `i % 7`, service *i*, depot `i % 5` and a move from port `4100 + i` to `5100 + i`. Request one fact with a text field per event inside a JSON `facts` array for Retain. Ask Reflect for the same fields in numbered sentences with no introduction.
- Verify the second engine submission occurs while the first prompt is still prefilling in the first two cases. In the active-decode case verify that foreground generation has begun before submitting the background request. These overlap checks apply to two permits. With one permit the second client call waits outside oMLX.
- Log executor submission and entry into `Scheduler.add_request`, external prefill and resumable chunk calls, first and last generated tokens, HTTP completion, cancellation and scheduler cleanup. Count prompt tokens restored from cache and verify the setting on the live scheduler.

## Memory and checks

| Run | Peak footprint | Peak MLX active | Idle footprint | Idle MLX active | Min host available |
|---|---:|---:|---:|---:|---:|
| Off 1 | 15.016 | 12.757 | 12.410 | 10.752 | 30.030 |
| On 1 | 15.131 | 13.020 | 12.361 | 10.752 | 29.372 |
| On 2 | 15.258 | 13.021 | 12.362 | 10.752 | 29.628 |
| Off 2 | 14.831 | 12.758 | 12.364 | 10.752 | 29.656 |
| One off | 14.968 | 12.850 | 12.346 | 10.752 | 29.719 |
| One on | 14.447 | 12.396 | 12.334 | 10.752 | 29.914 |

Memory in GiB. Peak process and MLX counters were sampled independently about every 50 ms. Host availability was sampled roughly once a second. Idle readings followed a five-second quiet period with all four models resident. All runs showed one observed shared Metal queue identity, no idle evictions, unchanged swap usage, normal memory pressure and an empty idle MLX pool at measurement precision.

All six runs matched the same request plan (SHA-256 prefix `d3deb96aa8aa53ba` over the sorted map of request tags to digests, using the JSON body for measured calls and token IDs for warm-up). The second client invocation began 403–413 ms after its trigger. Across 42 measured chat calls including six recovery checks, 38 completed and four reached the configured 60 s provider limit. Every completed response reported zero cached prompt and reasoning tokens. Retain responses parsed as JSON objects and all requested destination port numbers appeared in the completed answers. These presence checks do not establish correct service-to-port assignments.

The focused suite covered `test_decode_fairness.py`, `test_prefill_fairness_budget.py`, `test_scheduler_chunked_prefill.py` and `test_engine_core.py`. The source checkout passed 292 tests and skipped the shared Metal queue test because the checkout lacked the native extension. The first isolated native run omitted a DeepSeek test helper. After including that fixture, all 293 passed against the installed native runtime, including the multi-engine queue check. Both environments reported a Pydantic deprecation warning. The full project suite was outside this settings experiment.

## What to report upstream

On v0.8.9, balanced decode fairness can protect an existing text decode even when chunked prefill is disabled. It cannot see a later request while the engine's executor is occupied by a single external prefill call. Enabling the existing option materially reduced the short arrival delay on this Gemma model. Documenting that distinction alongside the setting would help operators choose it. The long-pair results are a separate case for evaluating concurrent text throughput. A lower insertion delay alone is an insufficient success criterion.

This is a downstream performance observation. The data do not establish a Metal deadlock, memory rejection, cross-model admission failure or a regression in #5148. Only two repeats per concurrent setting and one control per serial setting were measured. The workloads omit real Hindsight data, retries, network transit to the NAS, retrieval, active helper traffic, multiple chat engines and streaming delivery. The prompts and output checks measure timing and basic completeness, without scoring factual quality.

The serving code, production configuration and installed packages were unchanged. The instrumentation and synthetic clients stayed outside the source tree. No content was posted upstream.
