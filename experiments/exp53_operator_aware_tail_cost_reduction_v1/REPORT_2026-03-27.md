# Experiment 53 Report — 2026-03-27

## Plain-Language Summary
Exp52 restored spill16-vs-spill14 separation, but the remaining spill14 cost was still the same narrow armed-tail failure: once spill14 had already used the operator-aware tail path, a later exact write could still fall to a hot copy because the update path rebuilt the page with startup rules.

## Hypothesis
If the remaining spill14 hot copies are armed-state rebuild artifacts, then cloning the live armed compressed page for the next exact write, while charging a small bounded armed-state reserve, should cut bytes touched and hot-copy churn without giving back spill16's control-path lead.

## Design
- Keep exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and the kept Exp52 operator-aware spill14 family.
- Keep spill16 on the unchanged Exp52 control path.
- Keep spill14 startup compression on the Exp52 path: no startup tail-local rescue and no broader spill-budget lift.
- Only when spill14 is already armed by a tail-local line or inline raw escape, clone that exact compressed state for the next direct backing update instead of rebuilding it with startup rules.
- While spill14 stays armed, charge a fixed `192`-byte bounded reserve so the armed path pays a resident-cost tax instead of quietly matching spill16.

## Failure Signature Target
- Exp53 still targets the same narrow late-line `append_hot_region` cluster from Exp49 through Exp52.
- The first collapse is still a late-line `structure_shift_update` on line `31` or `32`.
- `compare_and_swap_word` / `structure_shift_update` / line `31`: `5` slots.
- `point_write_word` / `structure_shift_update` / line `32`: `3` slots.

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp49 `1.423x`, Exp50 `1.462x`, Exp51 `1.469x`, Exp52 `1.446x`, Exp53 `1.459x`.
- `controller_rotation_mix_72` / spill16: Exp49 `1.462x`, Exp50 `1.462x`, Exp51 `1.462x`, Exp52 `1.462x`, Exp53 `1.462x`.
- `controller_rotation_mix_72`: spill14 bytes touched moved from Exp52 `736340` to Exp53 `712640`; hot-materializations moved from Exp52 `3` to Exp53 `0`; same-model spill16 minus spill14 moved from Exp52 `+0.016x` to Exp53 `+0.003x`.
- `controller_crossfire_mix_96` / spill14: Exp49 `1.395x`, Exp50 `1.436x`, Exp51 `1.442x`, Exp52 `1.429x`, Exp53 `1.433x`.
- `controller_crossfire_mix_96` / spill16: Exp49 `1.436x`, Exp50 `1.436x`, Exp51 `1.436x`, Exp52 `1.436x`, Exp53 `1.436x`.
- `controller_crossfire_mix_96`: spill14 bytes touched moved from Exp52 `975946` to Exp53 `946014`; hot-materializations moved from Exp52 `4` to Exp53 `0`; same-model spill16 minus spill14 moved from Exp52 `+0.007x` to Exp53 `+0.003x`.
- `controller_full_stack_mix_120` / spill14: Exp49 `1.458x`, Exp50 `1.475x`, Exp51 `1.481x`, Exp52 `1.47x`, Exp53 `1.473x`.
- `controller_full_stack_mix_120` / spill16: Exp49 `1.475x`, Exp50 `1.475x`, Exp51 `1.475x`, Exp52 `1.475x`, Exp53 `1.475x`.
- `controller_full_stack_mix_120`: spill14 bytes touched moved from Exp52 `1185292` to Exp53 `1169712`; hot-materializations moved from Exp52 `2` to Exp53 `0`; same-model spill16 minus spill14 moved from Exp52 `+0.005x` to Exp53 `+0.002x`.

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
- spill16 does not keep a positive same-model lead in all `3` pools
- spill14 bytes touched does not improve versus Exp52 in at least `2` pools
- spill14 hot-materialization count does not improve versus Exp52 in at least `2` pools
- spill14 falls below Exp49 in any pool
- any exactness regression or new spill16 promotion regression

## Conservative Conclusion
Exp53 is a kept narrow win. The remaining spill14 tail cost was a real armed-state path loss, not a need for another broader spill14 rescue. Cloning the live armed state plus a bounded reserve removes the residual hot-copy churn while keeping spill16 ahead.
- Spill16 stayed clean: no exactness regression, no promotion regression, and no new spill16 failure mode appeared.
- Spill14 still does not reach the more aggressive Exp50/Exp51 rescue level, but it now keeps a bounded positive gap below spill16 instead of paying residual hot-copy churn.

**What did we learn that changes the next experiment?**
Small tail-cost tuning still has value inside the kept operator-aware family, but only when it fixes a real armed-state path loss instead of widening spill14 startup rescue.
