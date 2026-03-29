# Experiment 63 Report — 2026-03-27

## Plain-Language Summary
Exp63 tested one larger exact family change instead of another small RAW rescue tweak.
The selected redesign was `EXP63_REPEATED_TOKEN`. It raised effective capacity from Exp62's `1.516x–1.561x` to `1.826x–1.871x` while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations.
That still does not close DMU. DMU remains at `1.690x–1.955x`, but the remaining crossover is now small on two pools and reversed on one pool.

## Design
- Keep Exp55 frozen and keep Exp62 zero+sparse rescue as the carried-forward narrowing pass.
- Leave structured and irregular codecs unchanged.
- Add one bounded dictionary-tile family only for guarded RAW abstains classified as repeated-structure or tokenizable-text-code.
- Test one smaller variant (`repeated_only`) and one larger variant (`repeated_and_tokenizable`).

## Head-to-Head
| Pool | Exp55 | Exp62 | DMU | Repeated-only | Repeated+token | Main minus Exp62 | Remaining DMU deficit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 1.436x | 1.516x | 1.905x | 1.822x | 1.861x | +0.345x | +0.044x |
| controller_full_stack_mix_120 | 1.475x | 1.561x | 1.955x | 1.829x | 1.871x | +0.310x | +0.084x |
| controller_rotation_mix_72 | 1.462x | 1.553x | 1.690x | 1.793x | 1.826x | +0.273x | -0.136x |

Negative remaining DMU deficit values mean Exp63 leads DMU on that pool.

## Variant Selection
| Variant | Improved pools vs Exp62 | Gain vs Exp62 | Remaining DMU gap | Bytes delta vs Exp62 | Same-model lead | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| EXP63_REPEATED_ONLY | 3 | +0.240x to +0.306x | -0.103x to +0.126x | 3892504 | 0.004x to 0.005x | supporting_variant |
| EXP63_REPEATED_TOKEN | 3 | +0.273x to +0.345x | -0.136x to +0.084x | 6504992 | 0.004x to 0.005x | selected_main_candidate |

## Conclusion
`EXP63_REPEATED_TOKEN` is real benchmark progress: it improves capacity on all `3` unchanged long pools over Exp62, keeps hot materializations at `0`, and keeps the same-model spill16-over-spill14 lead positive.
The tradeoff is higher bytes touched than Exp62 (`9246751` vs `2741759` total), but that still stays far below the DMU proxy (`105574144`).
DMU remains the only exact-tier open gap, but it is now narrower and mostly limited to two pools. If the next step stays on this track, it should be a broader architecture move, not another small family rescue.

**What did we learn that changes the next experiment?**
