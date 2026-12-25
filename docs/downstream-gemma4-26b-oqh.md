# Downstream follow-up: Gemma 4 26B-A4B oQh

**Status:** Experimental conversion validation first; integration deferred.

The standard oMLX 0.8.7 registry reports the original Gemma 4 26B-A4B checkpoint as `oqh_supported: false`, so the dashboard hides its oQh precision option. The experimental Gemma MoE implementation handles routed expert padding and Trellis v2; oQ4h and oQ6h artifacts have been produced and verified on disk. This is not yet evidence of full benchmark quality.

## oQ2h preflight

| Geometry | Padding overhead | 2-bit budget per layer (bytes) | Minimum t2 cost (bytes) |
| --- | ---: | ---: | ---: |
| Miniature (256 × 192 → 256 × 256) | 33.3% | 185728 | 209440 |
| 26B (2816 × 704 → 3072 × 768) | 19.0% | 237908352 | 228938112 |

The miniature test correctly rejects the infeasible budget, despite the full-size uniform 2-bit planning test passing. A budget-feasible padded miniature regression fixture is needed to exercise the complete converter, strict loading and prefill/decode, without weakening the budget guard. Full-size planning alone does not prove that the full conversion succeeds.

### Actual level-2 planning diagnostic

The initial table above illustrates a simplified group-scale budget; the production conversion path uses row scales below level 4 and first reinvests the available affine-scale savings. Running the real quantizer up to its Trellis planning stage on the original 26B checkpoint yielded:

- Affine budget: 7,136,870,400 bytes (90 routed input projections at affine 2 bits, group size 64).
- Reinvested Trellis budget: 7,106,252,032 bytes; minimum padded t2 cost: 6,868,143,360 bytes.
- Selected Trellis cost: 7,094,635,776 bytes. Planner accepted 78 input projections at t2 and 12 at t2p5 (prior to gate/up fusion).

A 512 × 448 fixture padded to 512 × 512 is feasible under the actual row-scale planning path; retain the original infeasible miniature case as a negative test. This is a mixed-precision oQ2h recipe, not a promise of literal 2 bits for every tensor.

The revised four-test preflight passed (real-size row-scale planning, rejection of infeasible budget, streamed miniature conversion and strict load/prefill/decode for both normalized and packed source layouts). Two actual source layers also passed strict-load and routed-capture checks. The full oQ2h conversion started; completion, real model inference, and benchmark quality are still pending.

## Integration checklist

- [ ] Integrate and audit the experimental Gemma 4 26B-A4B support in the downstream model registry and quantizer.
- [ ] Ensure the dashboard advertises oQh only for eligible architectures, offers oQ2h/oQ4h/oQ6h and FP16 output, and reports effective bpw and real padded size estimates.
- [ ] Validate budget-feasible padded miniature conversions and retain a test that rejects infeasible padded plans.
- [ ] Validate actual checkpoint conversion, native load and inference for each requested bit depth; check quality with isolated benchmarks.
- [ ] Audit bounded Metal dispatch and deterministic tie recovery before production deployment.

This is a documentation-only follow-up, not a production code change or an upstream submission.
