"""Padding rules for Gemma 4 routed expert projections, not the model state.

Never change the logical router or residual dimensions. Gate and up must be
padded separately before stacking so their split stays correct. The calibration
Gram gets zero rows and columns matching the weight's padded input axis.
"""
from __future__ import annotations

import mlx.core as mx


def padded_dims(hidden: int, inter: int) -> tuple[int, int]:
    align = 512 if hidden >= 2560 else 128
    return ((hidden + align - 1) // align * align, (inter + 127) // 128 * 128)


def pad_matrix(weight: mx.array, output: int, inputs: int) -> mx.array:
    n, k = weight.shape[-2:]
    if output < n or inputs < k:
        raise ValueError(f"Cannot pad matrix {(n, k)} to {(output, inputs)}")
    return mx.pad(weight, [(0, 0)] * (weight.ndim - 2) + [(0, output - n), (0, inputs - k)])


def pad_expert_weights(gate, up, down):
    inter, hidden = gate.shape[-2:]
    if up.shape != gate.shape or down.shape != (*gate.shape[:-2], hidden, inter):
        raise ValueError("Gemma expert gate/up/down dimensions do not match")
    ph, pi = padded_dims(hidden, inter)
    return (mx.concatenate((pad_matrix(gate, pi, ph), pad_matrix(up, pi, ph)), axis=-2), pad_matrix(down, ph, pi))


def pad_gram(gram: mx.array, inputs: int) -> mx.array:
    if gram.shape[-2] != gram.shape[-1]:
        raise ValueError("Calibration Gram must be square")
    return pad_matrix(gram, inputs, inputs)
