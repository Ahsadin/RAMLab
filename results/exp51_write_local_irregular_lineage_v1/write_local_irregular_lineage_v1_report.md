# Experiment 51 Report — 2026-03-27

## Plain-Language Summary
Exp50 proved the old spill14 cliff was narrow: `append_hot_region` structure-shift writes on line `31` or `32` needed a fifteenth raw spill line and then collapsed on dirty demotion. Exp51 tests a new spill14-only irregular lineage aimed directly at that shape.
This experiment keeps exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct-backing-update writes, Exp46 fused reads, and Exp48/Exp49 Tier B write-side gains. Spill16 stays unchanged as the control path.

## Hypothesis
If the remaining spill14 failure is really a write-local tail-shift shape, then the smallest honest new lineage is not another spill-budget extension. It is a spill14-only irregular format that keeps the old spill14 budget, adds one bounded tail-local compressed line mode, and fails closed to the unchanged Exp44 hot path when that mode is not safe.

## Design
- Keep Exp49 deployment, selector routing, taxonomy, Exp44 direct updates, Exp46 fused reads, and Exp48/Exp49 Tier B write-side behavior fixed.
- Keep spill16 on the unchanged Exp49 control path.
- Replace only spill14’s irregular routed format with `IRREGULAR_LINE_V8_WRITE_LOCAL_SPILL14`.
- Spill14 keeps spill slack `24`, spill budget `14`, and inline raw budget `0`.
- Add one bounded write-local tail mode: words `0..6` stay delta-coded from a base word, while word `7` can stay as an exact tail literal.
- If the page cannot stay exact and bounded under that mode, fail closed to the unchanged Exp44 hot-copy path.

## Instrumented Exp49 Failure Signature
- All remaining Exp49 spill14 failures still cluster on `append_hot_region` adversarial irregular pages.
- The first collapse is always a `structure_shift_update`, not a broad steady-state spill14 weakness.
- `compare_and_swap_word` / `structure_shift_update` / line `31`: `5` slots.
- `point_write_word` / `structure_shift_update` / line `32`: `3` slots.

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp42 `1.282x`, Exp43 `1.282x`, Exp44 `1.423x`, Exp46 `1.423x`, Exp48 `1.423x`, Exp49 `1.423x`, Exp50 `1.462x`, Exp51 `1.469x`, delta vs Exp50 `+0.007x`.
- `controller_rotation_mix_72` / spill16: Exp42 `1.282x`, Exp43 `1.29x`, Exp44 `1.462x`, Exp46 `1.462x`, Exp48 `1.462x`, Exp49 `1.462x`, Exp50 `1.462x`, Exp51 `1.462x`, delta vs Exp49 `+0.000x`.
- `controller_rotation_mix_72`: spill14 bytes touched moved from Exp50 `714821` to Exp51 `703544`, spill14 hot-materializations from `0` to `0`, and same-model spill16 minus spill14 from Exp50 `+0.000x` to Exp51 `-0.007x`.
- `controller_crossfire_mix_96` / spill14: Exp42 `1.255x`, Exp43 `1.28x`, Exp44 `1.395x`, Exp46 `1.395x`, Exp48 `1.395x`, Exp49 `1.395x`, Exp50 `1.436x`, Exp51 `1.442x`, delta vs Exp50 `+0.006x`.
- `controller_crossfire_mix_96` / spill16: Exp42 `1.255x`, Exp43 `1.289x`, Exp44 `1.436x`, Exp46 `1.436x`, Exp48 `1.436x`, Exp49 `1.436x`, Exp50 `1.436x`, Exp51 `1.436x`, delta vs Exp49 `+0.000x`.
- `controller_crossfire_mix_96`: spill14 bytes touched moved from Exp50 `947883` to Exp51 `935790`, spill14 hot-materializations from `0` to `0`, and same-model spill16 minus spill14 from Exp50 `+0.000x` to Exp51 `-0.006x`.
- `controller_full_stack_mix_120` / spill14: Exp42 `1.264x`, Exp43 `1.317x`, Exp44 `1.458x`, Exp46 `1.458x`, Exp48 `1.458x`, Exp49 `1.458x`, Exp50 `1.475x`, Exp51 `1.481x`, delta vs Exp50 `+0.006x`.
- `controller_full_stack_mix_120` / spill16: Exp42 `1.264x`, Exp43 `1.32x`, Exp44 `1.475x`, Exp46 `1.475x`, Exp48 `1.475x`, Exp49 `1.475x`, Exp50 `1.475x`, Exp51 `1.475x`, delta vs Exp49 `+0.000x`.
- `controller_full_stack_mix_120`: spill14 bytes touched moved from Exp50 `1171117` to Exp51 `1158768`, spill14 hot-materializations from `0` to `0`, and same-model spill16 minus spill14 from Exp50 `+0.000x` to Exp51 `-0.006x`.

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
- spill14 does not improve meaningfully on Exp50 in at least `2` of `3` unchanged long pools
- spill16 loses its positive same-model lead over spill14
- any exactness regression or new spill16 promotion regression

## Conservative Conclusion
Exp51 is useful evidence but not a clean new baseline: the new write-local spill14 lineage helped some of the old cliff, but it did not clear every control-path requirement.
- Spill16 stayed on the unchanged control path; no new spill16 failure mode appeared.
- Next missing idea: `a broader operator-aware format redesign`.

**What did we learn that changes the next experiment?**
The new write-local irregular lineage still does not fully solve the adversarial spill14 case without risking the control-path bar. The next missing idea is `a broader operator-aware format redesign`.
