# Experiment 50 Report — 2026-03-27

## Plain-Language Summary
Spill14’s remaining Exp49 failures were narrow: `append_hot_region` structure-shift writes needed one extra raw line and then collapsed on dirty demotion. Exp50 tests one bounded write-aware spill14 redesign that adds two inline raw escape lines while keeping spill16 unchanged as the control.
This experiment is exact-only, keeps taxonomy and selector routing fixed, keeps the Exp44 direct-backing-update write path, keeps Exp46 fused reads, and keeps the Exp48/Exp49 Tier B write-side gains.

## Hypothesis
If Exp49 spill14 fails because the current irregular spill14 lineage can represent only fourteen raw spill lines, then the smallest honest next step is a spill14-only write-aware page-family redesign: keep spill14’s spill budget at fourteen, add a tiny bounded inline raw-line escape budget, and test whether that rescues the dirty demotion cliff on adversarial irregular append-hot-region pages without weakening spill16.

## Design
- Keep Exp49 deployment, taxonomy, selector routing, Exp44 direct updates, Exp46 fused reads, and Exp48/Exp49 Tier B write-side behavior fixed.
- Keep spill16 on the unchanged Exp49 control path.
- Replace only spill14’s irregular routed format with `IRREGULAR_LINE_V7_SPILL14_INLINE_RAW2`.
- The redesign keeps spill14 slack `24` and spill budget `14`, and adds bounded inline raw-line budget `2`.
- Inline raw lines are exact, bounded, deterministic, and part of the page format itself, not a separate overlay.
- If spill14 still cannot stay exact and bounded, fail closed to the unchanged Exp44 hot-copy path.

## Exp49 Spill14 Failure Signatures
- All remaining Exp49 spill14 failures cluster on `append_hot_region` adversarial irregular pages.
- The first spill14 collapse is always a compressed-backing write failure on a `structure_shift_update`, not a broad steady-state instability.
- `compare_and_swap_word` / `structure_shift_update` / line `31`: `5` slots.
- `point_write_word` / `structure_shift_update` / line `32`: `3` slots.

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp42 `1.282x`, Exp43 `1.282x`, Exp44 `1.423x`, Exp46 `1.423x`, Exp48 `1.423x`, Exp49 `1.423x`, Exp50 `1.462x`, delta vs Exp49 `+0.039x`.
- `controller_rotation_mix_72` / spill16: Exp42 `1.282x`, Exp43 `1.29x`, Exp44 `1.462x`, Exp46 `1.462x`, Exp48 `1.462x`, Exp49 `1.462x`, Exp50 `1.462x`, delta vs Exp49 `+0.000x`, same-model spill16 minus spill14 `+0.000x`.
- `controller_rotation_mix_72`: spill14 dirty demotion recovery moved from Exp49 `0.0` to Exp50 `0.0`, hot-materializations from `9` to `0`, and spill14 bytes touched from `859651` to `714821`.
- `controller_crossfire_mix_96` / spill14: Exp42 `1.255x`, Exp43 `1.28x`, Exp44 `1.395x`, Exp46 `1.395x`, Exp48 `1.395x`, Exp49 `1.395x`, Exp50 `1.436x`, delta vs Exp49 `+0.041x`.
- `controller_crossfire_mix_96` / spill16: Exp42 `1.255x`, Exp43 `1.289x`, Exp44 `1.436x`, Exp46 `1.436x`, Exp48 `1.436x`, Exp49 `1.436x`, Exp50 `1.436x`, delta vs Exp49 `+0.000x`, same-model spill16 minus spill14 `+0.000x`.
- `controller_crossfire_mix_96`: spill14 dirty demotion recovery moved from Exp49 `0.0` to Exp50 `0.0`, hot-materializations from `14` to `0`, and spill14 bytes touched from `1173924` to `947883`.
- `controller_full_stack_mix_120` / spill14: Exp42 `1.264x`, Exp43 `1.317x`, Exp44 `1.458x`, Exp46 `1.458x`, Exp48 `1.458x`, Exp49 `1.458x`, Exp50 `1.475x`, delta vs Exp49 `+0.017x`.
- `controller_full_stack_mix_120` / spill16: Exp42 `1.264x`, Exp43 `1.32x`, Exp44 `1.475x`, Exp46 `1.475x`, Exp48 `1.475x`, Exp49 `1.475x`, Exp50 `1.475x`, delta vs Exp49 `+0.000x`, same-model spill16 minus spill14 `+0.000x`.
- `controller_full_stack_mix_120`: spill14 dirty demotion recovery moved from Exp49 `0.0` to Exp50 `0.0`, hot-materializations from `7` to `0`, and spill14 bytes touched from `1273008` to `1171117`.

## Metrics
- exact correctness
- effective capacity multiplier
- fraction accesses served while compressed
- bytes touched proxy
- write amplification proxy
- hot-materialization count
- hot-window demotion rate
- direct backing-update success rate
- format promotion rate
- dirty demotion recovery rate
- same-model `guarded_v7_minus_guarded_v6`

## Failure Modes and Exit Criteria
- spill16 worse than `-0.005x` versus Exp49 in any unchanged long pool
- spill14 does not improve meaningfully in at least `2` of `3` unchanged long pools
- spill16 loses its positive same-model lead over spill14
- any exactness regression or new spill16 promotion regression

## Conservative Conclusion
Exp50 is useful evidence but not a clean new baseline: the redesign moved spill14 in the right direction without cleanly resolving the remaining adversarial write-heavy cliff.
- Spill16 stayed on the unchanged control path; no new spill16 failure mode appeared.
- Next missing idea: `a new irregular family lineage designed around write-locality`.

**What did we learn that changes the next experiment?**
Preview-only and small Tier B write-side extensions are exhausted for this case, and the current irregular spill14 lineage is exhausted too. The next missing idea is `a new irregular family lineage designed around write-locality`.
