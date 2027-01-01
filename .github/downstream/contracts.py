"""Exercise CPU-only patch contracts without importing MLX on a Linux runner."""

import ast
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path.cwd()))
from omlx.prefill_transient_tracker import PrefillTransientTracker


def functions(path, names, **namespace):
    source = ast.parse(Path(path).read_text())
    selected = [node for node in ast.walk(source)
                if isinstance(node, ast.FunctionDef) and node.name in names]
    if sorted(node.name for node in selected) != sorted(names):
        raise ValueError(f"Missing or ambiguous functions in {path}: {names}")
    exec(compile(ast.Module(body=selected, type_ignores=[]), path, "exec"), namespace)
    return SimpleNamespace(**{name: namespace[name] for name in names})


def check_forecast():
    tracker = PrefillTransientTracker()
    mib = 1024**2
    tracker.update(1024, 1024 * mib)
    tracker.update(64, 256 * mib)
    assert tracker.last_rate_for(False, 1024) * 1024 == 2848 * mib
    assert tracker.last_rate_for(False, 2048) * 2048 == 8192 * mib
    assert tracker.last_rate_for(True, 1024) == 0
    tracker.reset()
    assert tracker.last_rate_for(False, 1024) == 0


def check_gemma():
    gemma = functions("omlx/oqh/gemma4_moe.py", ["padded_dims"])
    assert gemma.padded_dims(2816, 704) == (3072, 768)
    grammar = functions("omlx/server.py", ["_grammar_reasoning_parser"],
                        INKLING2_MODEL_TYPES={"inkling2", "inkling2_loop"},
                        MUSE_GLIMMER_MODEL_TYPES=frozenset(
                            {"muse_glimmer", "muse_glimmer_text", "muse_spark"}))
    for model in ("gemma4", "gemma4_unified"):
        engine = SimpleNamespace(model_type=model)
        assert grammar._grammar_reasoning_parser(engine, None) == "gemma_4"


def check_sources():
    markers = {
        "omlx/scheduler.py": ["tracker.last_rate_for(gathered_core, n_tokens)"],
        "omlx/server.py": ["X-Hindsight-Decision-Model", "max_tokens_exceeded"],
        "omlx/oq.py": ["_gemma4_moe_stream_mask(block, working[0], config)"],
        "omlx/oqh/writer.py": ["pad_gram(", "pad_matrix("],
        "omlx/custom_kernels/trellis/moe.py": ["gelu_tanh"],
        "omlx/custom_kernels/trellis/encode.py": ["search(targets[:mid]", "search(targets[mid:]"],
        "tests/test_oqh.py": ["test_gemma4_shared_kv_trellis_checkpoint"],
        "tests/integration/test_server_endpoints.py": ["test_systemone_hindsight_context_overflow"],
        "tests/test_oqh_watchdog_safe.py": ["test_interrupted_dispatch_replays_complete_tiles"],
    }
    for path, fragments in markers.items():
        source = Path(path).read_text()
        for fragment in fragments:
            if fragment not in source:
                raise ValueError(f"Review changed patch in {path}: {fragment}")


if __name__ == "__main__":
    check_forecast()
    check_gemma()
    check_sources()
