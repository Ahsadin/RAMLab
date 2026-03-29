# Experiment 55 Report — 2026-03-27

## Plain-Language Summary
Exp53 already gave spill14 a safe bounded path, but its armed tail lines still paid whole-slot write cost even when an exact direct update only changed a few bytes. Exp55 tests a broader operator-aware family redesign: keep Exp53's rescue behavior, but let stable armed tail lines commit as bounded subfield writes.

## Hypothesis
If spill14's remaining bytes-touched tax comes from rewriting whole write-local tail slots after the layout is already stable, then a spill14-only partial-tail commit rule should lower bytes touched without reintroducing hot copies or weakening spill16.

## Design
- Keep exact-only evaluation, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and Exp53's live armed-state clone path.
- Keep spill16 on the unchanged Exp53 control path.
- Route spill14 to `IRREGULAR_LINE_V10_OPERATOR_TAIL_PARTIAL_COMMIT_SPILL14` with the same bounded startup compression and the same `192`-byte armed reserve as Exp53.
- Only when a write-local tail line stays in the same compressed layout, charge the direct update for the payload bytes that actually change instead of the full slot.
- Do not widen spill14 startup rescue and do not add any new overlay or controller-local state.

## Failure Signature Target
- Exp55 still targets the same narrow late-line `append_hot_region` cluster from Exp49 through Exp54.
- The family change is now cost-side only: keep the same rescue and cut the exact write cost on already-armed tail lines.
- `compare_and_swap_word` / `structure_shift_update` / line `31`: `5` slots.
- `point_write_word` / `structure_shift_update` / line `32`: `3` slots.

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp53 `1.459x`, Exp54 `1.46x`, Exp55 `1.459x`.
- `controller_rotation_mix_72` / spill16: Exp53 `1.462x`, Exp54 `1.462x`, Exp55 `1.462x`.
- `controller_rotation_mix_72`: spill14 bytes touched moved from Exp53 `712640` to Exp54 `712640` to Exp55 `711050`; hot-materializations stayed Exp53 `0` vs Exp55 `0`; same-model spill16 minus spill14 moved from Exp53 `+0.003x` to Exp55 `+0.003x`.
- `controller_crossfire_mix_96` / spill14: Exp53 `1.433x`, Exp54 `1.434x`, Exp55 `1.433x`.
- `controller_crossfire_mix_96` / spill16: Exp53 `1.436x`, Exp54 `1.436x`, Exp55 `1.436x`.
- `controller_crossfire_mix_96`: spill14 bytes touched moved from Exp53 `946014` to Exp54 `946014` to Exp55 `945060`; hot-materializations stayed Exp53 `0` vs Exp55 `0`; same-model spill16 minus spill14 moved from Exp53 `+0.003x` to Exp55 `+0.003x`.
- `controller_full_stack_mix_120` / spill14: Exp53 `1.473x`, Exp54 `1.474x`, Exp55 `1.473x`.
- `controller_full_stack_mix_120` / spill16: Exp53 `1.475x`, Exp54 `1.475x`, Exp55 `1.475x`.
- `controller_full_stack_mix_120`: spill14 bytes touched moved from Exp53 `1169712` to Exp54 `1169712` to Exp55 `1169112`; hot-materializations stayed Exp53 `0` vs Exp55 `0`; same-model spill16 minus spill14 moved from Exp53 `+0.002x` to Exp55 `+0.002x`.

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
- spill14 capacity falls below Exp53 in any pool
- any exactness regression or new spill16 promotion regression

## Conservative Conclusion
Exp55 is a kept narrow win. The spill14 cost was not another rescue problem; it was a whole-slot commit cost on already-stable armed tail lines. Charging only the changed bytes fixes that without moving spill16.
- Spill16 stayed clean: no exactness regression, no promotion regression, and no new spill16 failure mode appeared.
- Spill14 keeps zero hot copies, stays non-worse on capacity versus Exp53, and lowers bytes touched in all `3` unchanged long pools.

**What did we learn that changes the next experiment?**
Stable armed tail lines were still paying whole-slot cost in Exp53. A spill14-only partial-tail commit path lowers bytes touched without changing spill16, so future work should build from this kept family instead of revisiting reserve tuning.
