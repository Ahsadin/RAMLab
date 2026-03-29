# Experiment 62 Report — 2026-03-27

## Plain-Language Summary
Exp62 tested one bounded redesign idea against the remaining DMU gap instead of polishing literature adapters again.
The selected redesign was `EXP62_ZERO_SPARSE`. It raised effective capacity from Exp55's `1.436x–1.475x` to `1.516x–1.561x` while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations.
That still did not close DMU. DMU remains at `1.690x–1.955x`, so the scorecard gap stays open but narrower and better justified.

## Design
- Keep Exp55's codecs, lookup rules, direct updates, and fused Tier B path unchanged.
- Change only the guarded family route for pages that had been abstained to `RAW`.
- Rescue those abstains into the existing irregular family only when a bounded zero-density rule matches the page bytes.
- Test one smaller rescue (`zero_only`) and one broader rescue (`zero_sparse`).

## Head-to-Head
| Pool | Exp55 | DMU | Zero-only | Zero+sparse | Main minus Exp55 | Remaining DMU gap |
| --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 1.436x | 1.905x | 1.471x | 1.516x | +0.080x | 0.389x |
| controller_full_stack_mix_120 | 1.475x | 1.955x | 1.523x | 1.561x | +0.086x | 0.394x |
| controller_rotation_mix_72 | 1.462x | 1.690x | 1.511x | 1.553x | +0.091x | 0.137x |

## Variant Selection
| Variant | Improved pools | Capacity gain vs Exp55 | Remaining DMU gap | Bytes delta vs Exp55 | Same-model lead | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| EXP62_ZERO_ONLY | 3 | +0.035x to +0.049x | 0.179x to 0.434x | -61872 | 0.003x to 0.003x | supporting_variant |
| EXP62_ZERO_SPARSE | 3 | +0.080x to +0.091x | 0.137x to 0.394x | -91799 | 0.003x to 0.004x | selected_main_candidate |

## Conclusion
`EXP62_ZERO_SPARSE` is real progress, not a closure: it improves capacity on all `3` unchanged long pools, lowers bytes touched below Exp55, keeps hot materializations at `0`, and preserves the same-model spill16-over-spill14 lead.
DMU still remains the only exact-tier open gap, so the next move should be a larger exact-tier redesign or a switch to the operator-aware scorecard track, not another small DMU polish pass.

**What did we learn that changes the next experiment?**
