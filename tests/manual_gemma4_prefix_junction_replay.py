#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Manual isolated Gemma prefix-cache regression. Never invoked automatically by CI.

Supply the three synthetic request JSON files captured locally by the
Hindsight runner, in chronological order. Use a fresh isolated model server
(with an appropriate good-prefix seed for the 4096-token restore if available).
After its history run, restart only that isolated server with the same cache
and use --phase warm and --previous-output. Use the same model for both phases.
No judge, production memories, or external API is needed.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import signal
import time
import urllib.parse
import urllib.request


MODELS = tuple(f"Gemma-4-26B-A4B-it-oQ{bits}h-fp16" for bits in (2, 4, 6))


def observation_ids(value):
    if isinstance(value, dict):
        if "observation_id" in value:
            yield value["observation_id"]
        for item in value.values():
            yield from observation_ids(item)
    elif isinstance(value, list):
        for item in value:
            yield from observation_ids(item)


def verify_answer(text, expected=None):
    response = json.loads(text)
    facts = response.get("facts")
    if not isinstance(facts, list) or not facts:
        raise ValueError("missing fact array")
    counts = collections.Counter(f.get("fact_id") for f in facts)
    if any(v != 1 for v in counts.values()) or None in counts:
        raise ValueError("missing or repeated fact IDs")
    if expected is not None and set(counts) != set(expected):
        raise ValueError("incorrect fact-ID set")
    if any(len(ids) != len(set(ids)) for ids in map(
            lambda f: list(observation_ids(f)), facts)):
        raise ValueError("repeated observation within a fact")
    return sorted(counts)


def replay(endpoint, key, payload, model, timeout, expected, output):
    body = json.loads(payload.read_text())
    body["model"] = model
    body["stream"] = True
    body["stream_options"] = {"include_usage": True}
    req = urllib.request.Request(
        endpoint.rstrip("/") + "/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    text = []
    finish = None
    usage = {}
    start = time.monotonic()

    def alarm(*_):
        raise TimeoutError("diagnostic deadline exceeded")

    old = signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, timeout)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            for raw in response:
                line = raw.decode(errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                value = line[5:].strip()
                if value == "[DONE]":
                    break
                event = json.loads(value)
                if event.get("error"):
                    # Do not print untrusted server text in a public report.
                    raise RuntimeError("server emitted an inference error")
                usage = event.get("usage") or usage
                for choice in event.get("choices", []):
                    text.append(choice.get("delta", {}).get("content") or "")
                    finish = choice.get("finish_reason") or finish
        content = "".join(text)
        output.write_text(content)
        if finish != "stop":
            raise RuntimeError("request did not finish normally")
        facts = verify_answer(content, expected)
        return {"seconds": round(time.monotonic() - start, 2),
                "finish": finish, "facts": facts,
                "prompt_tokens": usage.get("prompt_tokens"),
                "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                "completion_tokens": usage.get("completion_tokens")}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:18080")
    parser.add_argument("--key-file", type=pathlib.Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--phase", choices=["history", "warm"], required=True)
    parser.add_argument("--payload", type=pathlib.Path, action="append", required=True)
    parser.add_argument("--output-dir", type=pathlib.Path, required=True)
    parser.add_argument("--previous-output", type=pathlib.Path)
    parser.add_argument("--timeout", type=int, default=135)
    args = parser.parse_args()
    endpoint = urllib.parse.urlsplit(args.endpoint)
    if (endpoint.scheme != "http" or endpoint.port != 18080 or endpoint.username
            or endpoint.password or endpoint.path not in ("", "/")
            or endpoint.query or endpoint.fragment):
        parser.error("use the explicitly isolated HTTP endpoint on port 18080")
    if args.timeout <= 0 or args.timeout > 180:
        parser.error("timeout must be 1–180 seconds")
    if len(args.payload) != (3 if args.phase == "history" else 1):
        parser.error("history requires three payloads; warm requires the final payload only")
    if args.phase == "warm" and not args.previous_output:
        parser.error("warm requires the previous final response from the history run")
    key = args.key_file.read_text().strip()
    if not key:
        parser.error("key file is empty")
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    for i, payload in enumerate(args.payload):
        last = i == len(args.payload) - 1
        output = args.output_dir / f"response-{i+1}.json"
        expected = tuple(f"F{n}" for n in range(1, 9)) if last else None
        summary = replay(args.endpoint, key, payload, args.model,
                         args.timeout, expected, output)
        if last and args.phase == "warm":
            summary["byte_identical_to_history"] = (
                output.read_bytes() == args.previous_output.read_bytes())
            if not summary["byte_identical_to_history"]:
                raise RuntimeError("warm output differs from history")
            if (summary["cached_tokens"] or 0) <= 0:
                raise RuntimeError("warm run did not actually restore a prefix")
        print(json.dumps(summary), flush=True)
        (args.output_dir / f"summary-{i+1}.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
