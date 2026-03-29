# Experiment 52 Report — 2026-03-27

## Plain-Language Summary
Exp50 and Exp51 showed the spill14 cliff is narrow and format-driven, but Exp51 also showed that enabling the tail-local rescue at startup gives spill14 too much free compression and flips the control-path ranking.
Exp52 tests a broader operator-aware irregular redesign: keep spill14 startup compression on the old control-compatible path, but unlock the bounded tail-local mode only after exact compressed writes need it.

## Hypothesis
If spill14 only needs the tail-local escape on the actual late-line write shapes, then moving that mode from startup compression into the exact write path should keep most of the rescue while restoring a positive spill16 lead.

## Design
- Keep exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and Exp48/Exp49 Tier B write-side behavior fixed.
- Keep spill16 on the unchanged Exp49 control path.
- Replace only spill14’s irregular routed format with `IRREGULAR_LINE_V9_OPERATOR_TAIL_UPDATE_INLINE_RAW1_SPILL14`.
- Spill14 keeps spill slack `24`, spill budget `14`, and inline raw budget `1`.
- The bounded tail-local mode is disabled during initial page compression.
- The same bounded tail-local mode is enabled only for exact compressed write updates and exact recompresses that follow those writes.
- One bounded inline raw escape line remains available when the operator-aware tail path still cannot keep the page exact and compressed.

## Exp50/Exp51 Failure Signature Target
- The redesign still targets the same narrow `append_hot_region` cluster from Exp49 and Exp50.
- The first spill14 collapse is always a late-line `structure_shift_update` on line `31` or `32`.
- `compare_and_swap_word` / `structure_shift_update` / line `31`: `5` slots.
- `point_write_word` / `structure_shift_update` / line `32`: `3` slots.

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp49 `1.423x`, Exp50 `1.462x`, Exp51 `1.469x`, Exp52 `1.446x`, delta vs Exp49 `+0.023x`, delta vs Exp51 `-0.023x`.
- `controller_rotation_mix_72` / spill16: Exp49 `1.462x`, Exp50 `1.462x`, Exp51 `1.462x`, Exp52 `1.462x`, delta vs Exp49 `+0.000x`.
- `controller_rotation_mix_72`: same-model spill16 minus spill14 moved from Exp51 `-0.007x` to Exp52 `+0.016x`; spill14 bytes touched moved from Exp51 `703544` to Exp52 `736340`.
- `controller_crossfire_mix_96` / spill14: Exp49 `1.395x`, Exp50 `1.436x`, Exp51 `1.442x`, Exp52 `1.429x`, delta vs Exp49 `+0.034x`, delta vs Exp51 `-0.013x`.
- `controller_crossfire_mix_96` / spill16: Exp49 `1.436x`, Exp50 `1.436x`, Exp51 `1.436x`, Exp52 `1.436x`, delta vs Exp49 `+0.000x`.
- `controller_crossfire_mix_96`: same-model spill16 minus spill14 moved from Exp51 `-0.006x` to Exp52 `+0.007x`; spill14 bytes touched moved from Exp51 `935790` to Exp52 `975946`.
- `controller_full_stack_mix_120` / spill14: Exp49 `1.458x`, Exp50 `1.475x`, Exp51 `1.481x`, Exp52 `1.47x`, delta vs Exp49 `+0.012x`, delta vs Exp51 `-0.011x`.
- `controller_full_stack_mix_120` / spill16: Exp49 `1.475x`, Exp50 `1.475x`, Exp51 `1.475x`, Exp52 `1.475x`, delta vs Exp49 `+0.000x`.
- `controller_full_stack_mix_120`: same-model spill16 minus spill14 moved from Exp51 `-0.006x` to Exp52 `+0.005x`; spill14 bytes touched moved from Exp51 `1158768` to Exp52 `1185292`.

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
- spill14 gives back too much of the Exp50 rescue in the two originally failing pools
- spill16 does not keep a positive same-model lead in at least two pools and non-negative in the third
- any exactness regression or new spill16 promotion regression

## Conservative Conclusion
Exp52 keeps the narrow spill14 rescue and restores spill16 as the control path. This is the first redesign in this line that improves the failed Exp51 separation result without going back to a broad spill-budget lift.
- Spill16 stayed on the unchanged control path; no new spill16 failure mode appeared.

**What did we learn that changes the next experiment?**
The operator-aware redesign should now be extended cautiously while keeping spill16 as control.
