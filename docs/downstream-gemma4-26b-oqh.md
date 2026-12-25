# Downstream follow-up: Gemma 4 26B-A4B oQh

**Status:** Experimental conversion validation first; integration deferred.

The standard oMLX 0.8.7 registry reports the original Gemma 4 26B-A4B checkpoint as `oqh_supported: false`, so the dashboard hides its oQh precision option. The experimental Gemma MoE implementation handles routed expert padding and Trellis v2; oQ4h and oQ6h artifacts have been produced and verified on disk. This is not yet evidence of full benchmark quality.

## oQ2h preflight

| Geometry | Padding overhead | 2-bit budget per layer (bytes) | Minimum t2 cost (bytes) |
| --- | ---: | ---: | ---: |
| Miniature (256 × 192 → 256 × 256) | 33.3% | 185728 | 209440 |
| 26B (2816 × 704 → 3072 × 768) | 19.0% | 237908352 | 228938112 |

The miniature test correctly rejects the infeasible budget, despite the full-size uniform 2-bit planning test passing. A budget-feasible padded miniature regression fixture is needed to exercise the complete converter, strict loading and prefill/decode, without weakening the budget guard. Full-size planning alone does not prove that the full conversion succeeds.

## Integration checklist

- [ ] Integrate and audit the experimental Gemma 4 26B-A4B support in the downstream model registry and quantizer.
- [ ] Ensure the dashboard advertises oQh only for eligible architectures, offers oQ2h/oQ4h/oQ6h and FP16 output, and reports effective bpw and real padded size estimates.
- [ ] Validate budget-feasible padded miniature conversions and retain a test that rejects infeasible padded plans.
- [ ] Validate actual checkpoint conversion, native load and inference for each requested bit depth; check quality with isolated benchmarks.
- [ ] Audit bounded Metal dispatch and deterministic tie recovery before production deployment.

This is a documentation-only follow-up, not a production code change or an upstream submission.
