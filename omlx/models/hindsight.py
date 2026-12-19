# SPDX-License-Identifier: Apache-2.0
"""Typed, packed-prompt readouts for Hindsight decision models.

The prompt protocol and answer calibration follow the Apache-2.0 reference
serving package at https://huggingface.co/hindsight-ai/hs-decide-1-flash.
"""

import json
import math
import re
import string
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path

import mlx.core as mx
import numpy as np
from pydantic import JsonValue

from ..model_discovery import hindsight_decision_limit
from .decision import (
    ChunkSize,
    DecisionBackbone,
    DecisionContextLengthError,
    DecisionRequestError,
)


def content(value: JsonValue) -> str:
    """Render structured values without interpreting them as prompt syntax."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if not isinstance(value, (list, dict)):
        raise DecisionRequestError("content must be text, an object or an array")
    return json.dumps(value, ensure_ascii=False)


@dataclass
class HindsightQuestion:
    name: str
    kind: str
    keys: list[str]
    criteria: list[JsonValue]
    groups: list[list[int]]
    slot: int


@dataclass
class HindsightPlan:
    ids: np.ndarray
    questions: list[HindsightQuestion]


def answer(question: HindsightQuestion, logits: list[float]) -> dict:
    """Normalize the option readouts and derive the native answer fields."""
    largest = max(logits)
    weights = [math.exp(value - largest) for value in logits]
    total = sum(weights)
    probs = [value / total for value in weights]
    if question.kind == "noul":
        return {"type": "noul", "noul": probs[1]}
    top = max(range(len(probs)), key=probs.__getitem__)
    result = {
        "type": question.kind,
        "probabilities": dict(zip(question.keys, probs, strict=True)),
    }
    n = len(probs)
    if question.kind == "choice":
        result["choice"] = question.keys[top]
        result["confidence"] = min(1.0, max(0.0, (n * probs[top] - 1) / (n - 1)))
    else:
        spread = sum(p * abs(i - top) for i, p in enumerate(probs))
        uniform = sum(abs(i - (n - 1) / 2) for i in range(n)) / n
        result["score"] = sum(i * p for i, p in enumerate(probs))
        result["confidence"] = max(0.0, 1.0 - spread / uniform)
        result["legend"] = dict(zip(question.keys, question.criteria, strict=True))
    return result


class HindsightModel:
    """Hindsight decision model using one causal prefill for all questions."""

    def __init__(self, model_path: str, trust_remote_code: bool = False):
        self.model_path = model_path
        self.backbone = DecisionBackbone(model_path, trust_remote_code)
        self.limit = hindsight_decision_limit(Path(model_path))
        if self.limit is None:
            raise ValueError("Unsupported Hindsight decision format")
        self._codes: list[str] = []
        self._groups: dict[str, list[int]] = {}
        self._columns: dict[int, int] = {}
        self._head: mx.array | None = None
        self._added: re.Pattern[str] | None = None

    @property
    def has_vision(self) -> bool:
        return False

    def load(self) -> None:
        self.backbone.load()
        tokenizer = self.backbone.tokenizer
        added = tokenizer.get_added_vocab()
        if added:
            self._added = re.compile(
                "|".join(
                    re.escape(token) for token in sorted(added, key=len, reverse=True)
                )
            )
        self._codes = list(string.ascii_uppercase)
        for first in string.ascii_uppercase:
            for second in string.ascii_uppercase:
                code = first + second
                if all(
                    len(self.backbone.tokenize(form)) == 1
                    for form in (code, " " + code)
                ):
                    self._codes.append(code)
        if len(self._codes) < 255:
            raise ValueError("Tokenizer does not have enough single-token choice codes")
        self._codes = self._codes[:255]
        for code in ["no", "yes", *map(str, range(10)), *self._codes]:
            forms = [code, " " + code]
            if code in ("no", "yes"):
                forms += [code.capitalize(), " " + code.capitalize()]
            tokens = [self.backbone.tokenize(form) for form in forms]
            group = list(dict.fromkeys(ids[0] for ids in tokens if len(ids) == 1))
            if not group:
                raise ValueError(f"No single-token encoding for {code!r}")
            self._groups[code] = group
        ids = list(
            dict.fromkeys(token for group in self._groups.values() for token in group)
        )
        self._columns = {token: i for i, token in enumerate(ids)}
        self._head = self.backbone.output_rows(mx.array(ids)).astype(mx.float32)
        mx.eval(self._head)

    def close(self) -> None:
        self._head = None
        self.backbone.close()

    def _plain_ids(self, text: str) -> list[int]:
        if self._added is None or self._added.search(text) is None:
            return self.backbone.tokenize(text)
        backend = self.backbone.tokenizer.backend_tokenizer
        normalized = (
            backend.normalizer.normalize_str(text) if backend.normalizer else text
        )
        pieces = (
            backend.pre_tokenizer.pre_tokenize_str(normalized)
            if backend.pre_tokenizer
            else [(normalized, (0, len(normalized)))]
        )
        return [
            token.id for piece, _ in pieces for token in backend.model.tokenize(piece)
        ]

    def encode(self, request: dict, truncate: bool = True) -> HindsightPlan:
        """Encode one request without truncation or injected control tokens."""
        if request.get("images") or request.get("videos"):
            raise DecisionRequestError("Hindsight MLX decision models accept text only")
        enc = self.backbone.tokenize
        plain = self._plain_ids
        ids = enc("<|im_start|>user\n") + enc("State:\n")
        ids += plain(content(request["state"])) + enc("\n\n") + enc("Questions:\n")
        questions = []
        for i, (name, question) in enumerate(request["questions"].items(), start=1):
            kind = question["type"]
            criteria = question.get("criteria")
            if kind == "noul":
                if criteria is not None and not isinstance(criteria, dict):
                    raise DecisionRequestError("noul criteria must be an object")
                keys = ["false", "true"]
                codes = ["no", "yes"]
                descriptions = [(criteria or {}).get(key) for key in keys]
            elif kind == "score":
                if not isinstance(criteria, list) or not 2 <= len(criteria) <= 10:
                    raise DecisionRequestError("score needs 2 to 10 levels")
                if any(value is None for value in criteria):
                    raise DecisionRequestError("score levels cannot be null")
                keys = [str(i) for i in range(len(criteria))]
                codes = keys
                descriptions = criteria
            elif kind == "choice":
                if not isinstance(criteria, dict) or not 2 <= len(criteria) <= 255:
                    raise DecisionRequestError("choice needs 2 to 255 options")
                keys = list(criteria)
                codes = self._codes[: len(keys)]
                descriptions = list(criteria.values())
            else:
                raise DecisionRequestError(f"Unsupported question type: {kind}")
            ids += (
                plain(f"[Q{i}] ({kind}) ")
                + plain(content(question.get("instructions")))
                + enc("\n")
            )
            for code, key, description in zip(codes, keys, descriptions, strict=True):
                ids += enc(f"  {code}")
                text = content(description)
                if kind == "choice":
                    ids += enc(": ") + plain(key)
                    if text and text != key:
                        ids += enc(": ") + plain(text)
                elif kind == "score" or text:
                    ids += enc(": ") + plain(text)
                ids += enc("\n")
            ids += enc("\n")
            questions.append(
                HindsightQuestion(
                    name,
                    kind,
                    keys,
                    descriptions,
                    [self._groups[code] for code in codes],
                    0,
                )
            )
        ids += enc("<|im_end|>\n<|im_start|>assistant\n")
        for i, question in enumerate(questions, start=1):
            ids += plain(f"Q{i}") + enc(":")
            question.slot = len(ids) - 1
            ids += enc("\n")
        if len(ids) > self.limit:
            raise DecisionContextLengthError(
                f"{len(ids)} tokens is over this model's context window of {self.limit} tokens"
            )
        return HindsightPlan(np.asarray(ids, dtype=np.int32), questions)

    def run(
        self, plan: HindsightPlan, chunk_size: ChunkSize
    ) -> Generator[int, None, dict]:
        """Read the classifier at each question's answer slot."""
        embeds, positions = self.backbone.embed(plan.ids)
        hidden = yield from self.backbone.prefill(
            plan.ids,
            embeds,
            positions,
            self.backbone.make_cache(),
            chunk_size,
            keep_all=True,
        )
        slots = hidden[mx.array([question.slot for question in plan.questions])]
        with mx.stream(mx.cpu):
            rows = (slots.astype(mx.float32) @ self._head.T).tolist()
        answers = {}
        for question, row in zip(plan.questions, rows, strict=True):
            logits = [
                max(row[self._columns[token]] for token in group)
                for group in question.groups
            ]
            answers[question.name] = answer(question, logits)
        return {"answers": answers, "input_tokens": len(plan.ids)}
