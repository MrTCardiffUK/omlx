import numpy as np
import pytest
import mlx.core as mx
from omlx.oqh import quantize
from omlx.custom_kernels.trellis import encode

@pytest.mark.parametrize("code", ["t4", "t6"])
def test_bounded_search_matches_default(code, monkeypatch):
    rng = np.random.default_rng(12)
    x = rng.standard_normal((77, 64, 4)).astype(np.float32)
    x[::13] = 0
    monkeypatch.delenv("OMLX_TRELLIS_WATCHDOG_SAFE", raising=False)
    expected = [np.array(v) for v in quantize.search_tiles(mx.array(x), code)]
    monkeypatch.setenv("OMLX_TRELLIS_WATCHDOG_SAFE", "1")
    monkeypatch.setenv("OMLX_TRELLIS_SEARCH_TILES", "17")
    actual = [np.array(v) for v in quantize.search_tiles(mx.array(x), code)]
    for a, b in zip(actual, expected):
        np.testing.assert_array_equal(a, b)

@pytest.mark.parametrize("code", ["t4", "t6"])
def test_bounded_expert_rounding_matches_default(code, monkeypatch):
    rng = np.random.default_rng(18)
    e, n, k = 3, 128, 256
    w = rng.standard_normal((e, n, k)).astype(np.float32) * 0.02
    x = rng.standard_normal((e, 512, k)).astype(np.float32)
    ineg = quantize.negative_signs("in", k)
    oneg = np.stack([quantize.negative_signs(str(i), n) for i in range(e)])
    factors = quantize.factor(mx.array(x.transpose(0, 2, 1) @ x), ineg)
    def run(safe):
        monkeypatch.setenv("OMLX_TRELLIS_WATCHDOG_SAFE", str(int(safe)))
        monkeypatch.setenv("OMLX_TRELLIS_EXPERT_SLICE", "2")
        monkeypatch.setenv("OMLX_TRELLIS_SEARCH_TILES", "17")
        out = {}
        engine = quantize.Engine()
        engine.jobs.append(quantize.Job(code, mx.array(w), ineg, oneg, factors, out.update))
        while engine.jobs:
            engine.step()
        return out
    expected, actual = run(False), run(True)
    for key in expected:
        np.testing.assert_array_equal(expected[key], actual[key], err_msg=key)

@pytest.mark.parametrize("code", ["t4", "t6"])
def test_interrupted_dispatch_replays_complete_tiles(code, monkeypatch):
    rng = np.random.default_rng(52)
    tiles = mx.array(rng.standard_normal((8, 64, 4)).astype(np.float32))
    expected = [np.array(v) for v in encode.search(tiles, code)]
    kernel = encode._search_kernel(code)
    sizes = []

    def interrupted(**kwargs):
        count = kwargs["output_shapes"][0][0]
        sizes.append(count)
        result = kernel(**kwargs)
        if count > 4:
            result[0] = mx.zeros_like(result[0])
            result[3] = result[3] ^ mx.array(1, mx.uint32)
        return result

    monkeypatch.setattr(encode, "_search_kernel", lambda code: interrupted)
    actual = [np.array(v) for v in encode.search(tiles, code)]
    assert sizes == [8, 4, 4]
    for a, b in zip(actual, expected):
        np.testing.assert_array_equal(a, b)
