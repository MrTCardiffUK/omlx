# SPDX-License-Identifier: Apache-2.0
"""Narrow Gemma Trellis off-grid junction mitigation candidate."""
import unittest
from types import SimpleNamespace
from omlx.scheduler import Scheduler, _guard_gemma4_oqh_fp16_junction


class TestGemma4OqhJunctionGuard(unittest.TestCase):
    def test_only_tested_fp16_packs_are_guarded(self):
        for bits in (2, 4, 6):
            self.assertTrue(_guard_gemma4_oqh_fp16_junction(
                f"/models/Gemma-4-26B-A4B-it-oQ{bits}h-fp16"))
        for name in (None, "Gemma-4-E4B-it-oQ8e-fp16",
                     "Gemma-4-26B-A4B-it-oQ4e-fp16", "Qwen3.6-35B"):
            self.assertFalse(_guard_gemma4_oqh_fp16_junction(name))

    def test_optional_junction_skipped_but_other_models_unchanged(self):
        req = SimpleNamespace(request_id="synthetic", cached_tokens=4096,
                              prompt_token_ids=[0] * 6653,
                              generation_prompt_start=6646, junction_end=0)
        scheduler = SimpleNamespace(
            config=SimpleNamespace(model_name="Gemma-4-26B-A4B-it-oQ2h-fp16",
                                   paged_cache_block_size=1024),
            _last_prefix_cache_lookup={"request_id":"synthetic",
                                       "common_prefix_tokens":4895},
            _detect_boundary_snapshot_need=lambda: True)
        Scheduler._resolve_junction_end(scheduler, req)
        self.assertEqual(req.junction_end, 0)
        scheduler.config.model_name = "unrelated-model"
        Scheduler._resolve_junction_end(scheduler, req)
        self.assertEqual(req.junction_end, 4895)


if __name__ == "__main__":
    unittest.main()
