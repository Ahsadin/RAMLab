# Experiment 54 Report — 2026-03-27

## Plain-Language Summary
Exp53 already removed spill14 hot-copy churn, but it kept charging the full 192-byte armed reserve even after the inline raw escape had been reclaimed. Exp54 tests whether a smaller post-reclaim reserve can recover a little spill14 capacity without giving back spill16's restored lead.

## Hypothesis
If the full armed reserve is only needed while an inline raw escape is still active, then dropping to a smaller bounded reserve after reclaim should slightly raise spill14 capacity while keeping hot copies at zero and spill16 ahead.

## Design
- Keep exact-only evaluation, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and Exp53's live armed-state clone path.
- Keep spill16 on the unchanged Exp53 control path.
- Keep the full `192`-byte reserve only while spill14 still has an inline raw escape.
- After the inline raw escape is reclaimed, keep spill14 armed but drop the reserve to a smaller bounded `128` bytes.
- Do not widen spill14 startup rescue and do not change spill16's format path.

## Failure Signature Target
- Exp54 still targets the same narrow late-line `append_hot_region` cluster from Exp49 through Exp53.
- The key question is now cost, not rescue: can reserve release recover capacity without reintroducing hot copies or collapsing spill16 separation?
- `compare_and_swap_word` / `structure_shift_update` / line `31`: `5` slots.
- `point_write_word` / `structure_shift_update` / line `32`: `3` slots.

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp52 `1.446x`, Exp53 `1.459x`, Exp54 `1.46x`.
- `controller_rotation_mix_72` / spill16: Exp52 `1.462x`, Exp53 `1.462x`, Exp54 `1.462x`.
- `controller_rotation_mix_72`: spill14 bytes touched moved from Exp53 `712640` to Exp54 `712640`; hot-materializations stayed `0`; same-model spill16 minus spill14 moved from Exp53 `+0.003x` to Exp54 `+0.002x`.
- `controller_crossfire_mix_96` / spill14: Exp52 `1.429x`, Exp53 `1.433x`, Exp54 `1.434x`.
- `controller_crossfire_mix_96` / spill16: Exp52 `1.436x`, Exp53 `1.436x`, Exp54 `1.436x`.
- `controller_crossfire_mix_96`: spill14 bytes touched moved from Exp53 `946014` to Exp54 `946014`; hot-materializations stayed `0`; same-model spill16 minus spill14 moved from Exp53 `+0.003x` to Exp54 `+0.002x`.
- `controller_full_stack_mix_120` / spill14: Exp52 `1.47x`, Exp53 `1.473x`, Exp54 `1.474x`.
- `controller_full_stack_mix_120` / spill16: Exp52 `1.475x`, Exp53 `1.475x`, Exp54 `1.475x`.
- `controller_full_stack_mix_120`: spill14 bytes touched moved from Exp53 `1169712` to Exp54 `1169712`; hot-materializations stayed `0`; same-model spill16 minus spill14 moved from Exp53 `+0.002x` to Exp54 `+0.001x`.

## Metrics
- exact correctness
- effective capacity multiplier
- fraction accesses served while compressed
- bytes touched proxy
- hot-materialization count
- hot-window demotion rate
- direct backing-update success rate
- format promotion rate
- same-model `guarded_v7_minus_guarded_v6`

## Failure Modes and Exit Criteria
- spill16 worse than `-0.005x` versus Exp49 in any unchanged long pool
- spill16 does not keep a positive same-model lead in all `3` pools
- spill14 hot-materializations are not zero in all `3` pools
- spill14 bytes touched does not improve versus Exp53 in at least `2` pools
- spill14 capacity does not improve versus Exp53 in at least `2` pools
- any exactness regression or new spill16 promotion regression

## Conservative Conclusion
Exp54 is useful evidence but not a new kept baseline. Earlier reserve release is too small a lever: it keeps the path exact and safe, but it does not lower spill14 bytes touched at all.
- Spill16 stayed clean: no exactness regression, no promotion regression, and no new spill16 failure mode appeared.
- Spill14 keeps zero hot copies and gets only a tiny capacity lift, so Exp53 remains the kept baseline and this reserve-release micro-tuning line is exhausted.
- Next missing idea: `a larger operator-aware family redesign or a broader system-level step`.

**What did we learn that changes the next experiment?**
Earlier reserve release is a low-yield micro-tuning step inside the kept operator-aware family. Exp53 remains the kept baseline, and the next missing idea is a larger operator-aware family redesign or a broader system-level step.
