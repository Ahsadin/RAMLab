# Experiment 56 Report — 2026-03-27

## Plain-Language Summary
Exp55 already fixed spill14 hot-copy churn and lowered spill14 cost by partial-committing armed tail updates. Exp56 tests the last small extension inside that kept family: also partial-commit stable non-tail spill lines and stable 4-byte delta lines when the compressed layout does not move.

## Hypothesis
If Exp55 still pays extra spill14 bytes on stable direct updates outside the armed tail case, then widening partial-commit coverage to stable non-tail spill lines and stable 4-byte delta lines should cut bytes touched again without changing spill16.

## Design
- Keep exact-only evaluation, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and Exp55's kept spill14 armed-tail family.
- Keep spill16 on the unchanged Exp55 control path.
- Route spill14 to `IRREGULAR_LINE_V11_OPERATOR_PARTIAL_COMMIT_COVERAGE_SPILL14` with the same `192`-byte reserve and the same zero-hot-copy live armed-state clone path as Exp55.
- When the compressed layout is stable, widen bounded partial-commit coverage from armed tail lines to stable non-tail spill lines and stable 4-byte delta lines.
- Fail closed to the unchanged Exp44 direct backing-update path whenever the compressed layout would move or stop being a safe bounded compressed path.

## Failure Signature Target
- Exp56 still targets the same narrow late-line adversarial write cluster from Exp49 through Exp55.
- The change is coverage-side only: do not make spill14 more aggressive, and do not weaken spill16.
- `compare_and_swap_word` / `structure_shift_update` / line `31`: `5` slots.
- `point_write_word` / `structure_shift_update` / line `32`: `3` slots.

## Guarded Comparison
- `controller_rotation_mix_72` / spill14 capacity: Exp53 `1.459x`, Exp55 `1.459x`, Exp56 `1.459x`.
- `controller_rotation_mix_72` / spill16 capacity: Exp55 `1.462x`, Exp56 `1.462x`.
- `controller_rotation_mix_72`: spill14 bytes touched moved from Exp55 `711050` to Exp56 `682884`; hot-materializations stayed Exp55 `0` vs Exp56 `0`; same-model spill16 minus spill14 moved from Exp55 `+0.003x` to Exp56 `+0.003x`.
- `controller_crossfire_mix_96` / spill14 capacity: Exp53 `1.433x`, Exp55 `1.433x`, Exp56 `1.433x`.
- `controller_crossfire_mix_96` / spill16 capacity: Exp55 `1.436x`, Exp56 `1.436x`.
- `controller_crossfire_mix_96`: spill14 bytes touched moved from Exp55 `945060` to Exp56 `912869`; hot-materializations stayed Exp55 `0` vs Exp56 `0`; same-model spill16 minus spill14 moved from Exp55 `+0.003x` to Exp56 `+0.003x`.
- `controller_full_stack_mix_120` / spill14 capacity: Exp53 `1.473x`, Exp55 `1.473x`, Exp56 `1.473x`.
- `controller_full_stack_mix_120` / spill16 capacity: Exp55 `1.475x`, Exp56 `1.475x`.
- `controller_full_stack_mix_120`: spill14 bytes touched moved from Exp55 `1169112` to Exp56 `1134101`; hot-materializations stayed Exp55 `0` vs Exp56 `0`; same-model spill16 minus spill14 moved from Exp55 `+0.002x` to Exp56 `+0.002x`.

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
- spill14 bytes touched does not improve versus Exp55 in at least `2` pools
- spill14 capacity falls below Exp55 in any pool
- any exactness regression or new spill16 promotion regression

## Conservative Conclusion
Exp56 is a kept narrow win. Stable spill14 direct updates outside the armed tail case still had enough avoidable whole-slot cost to matter at pool level.
- Spill16 stayed clean: no exactness regression, no promotion regression, and no new spill16 failure mode appeared.
- Spill14 stays at zero hot copies, keeps spill16 ahead, and lowers spill14 bytes touched in at least two unchanged long pools.

**What did we learn that changes the next experiment?**
The kept operator-aware family still had one more useful stable partial-commit extension, so future work should build on this wider family instead of reopening small reserve tuning.
