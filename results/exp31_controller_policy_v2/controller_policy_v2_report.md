# Experiment 31 Report — 2026-03-26

## Plain-Language Summary
1. Did a better deterministic controller recover the spill16 stack advantage? No. The byte-aware controller recovered a large controller-level capacity gain, but spill14 rose to the same capacity under the same rule.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact, kept zero format promotions, and the active-slot Exp30 baseline still matched `1.184x` on `controller_full_stack_mix_120` for direct comparison.
4. What changed at the controller layer? `BYTE_GAIN_ADMISSION_V1` only admitted RAW pages when their byte savings justified displacing the weakest resident compressed slot.
5. What is the honest conclusion? Policy alone is not enough yet: the best tested rule improved controller capacity sharply, but it did not preserve any spill16-specific lead over guarded spill14.

## Hypothesis
If the Exp29 spill16 stack is now limited mainly by controller churn instead of page-format failure, then a small deterministic byte-aware controller rule should recover a real live-residency edge without retuning the selector or either page family.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long controller pools and access schedules unchanged.
- Reproduce `ACTIVE_SLOT_LRU` inside Exp31 and verify it matches Exp30 exactly before judging new policies.
- First test `BYTE_GAIN_ADMISSION_V1`.
- If needed, test `BYTE_GAIN_COOLDOWN_V1` in the same branch.
- Compare directly against `RAW`, guarded spill14, checked spill16, and guarded spill16.

## Policy candidates
- `ACTIVE_SLOT_LRU`: Exp30 baseline: admit on access and evict the least-recently-used compressed slot.
- `BYTE_GAIN_ADMISSION_V1`: Only admit a RAW page when its byte savings beat the weakest resident compressed slot.
- `BYTE_GAIN_COOLDOWN_V1`: Use the same byte-gain rule, then force one RAW access after controller eviction before re-admission.

## Stress pools
- `controller_rotation_mix_72`: slot budget `28`, global accesses `3072`, hot window `12`, warm window `24`. First controller-pressure mix: full Exp29 stack plus extra frontier pages under rotating hot-set pressure.
- `controller_crossfire_mix_96`: slot budget `32`, global accesses `4096`, hot window `16`, warm window `32`. Larger mixed pool with stronger frontier re-entry and boundary crossfire.
- `controller_full_stack_mix_120`: slot budget `40`, global accesses `5120`, hot window `20`, warm window `40`. Largest current controller pool with sustained churn and repeated hot-set turnover.

## Metrics
- exact read and write correctness
- effective capacity multiplier
- controller eviction rate
- recompress success rate
- format promotion rate
- bytes touched proxy
- write amplification proxy
- admission rejection rate for byte-aware rules

## Observed wins
- `BYTE_GAIN_ADMISSION_V1`: guarded spill16 moved `+0.074x` to `+0.082x` vs Exp30 guarded spill14 while keeping exactness and zero format promotions.

## Negative candidates
- `BYTE_GAIN_COOLDOWN_V1`: verdict `not_kept`, guarded spill16 delta vs Exp30 guarded spill14 stayed between `+0.074x` and `+0.082x`, but same-policy delta vs guarded spill14 stayed between `+0.000x` and `+0.000x`; admission rejections `3711`, cooldown skips `66`.

## Pool comparison for guarded spill16
- `controller_rotation_mix_72` baseline: active-slot guarded spill16 `1.207x`, guarded spill14 `1.208x`.
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.282x`, `+0.074x` vs Exp30 guarded spill14, `+0.000x` vs same-policy guarded spill14, eviction rate `0.004`, promotion rate `0.0`, bytes touched delta `-691534`.
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1` tradeoff: guarded spill16 served `0.394` of accesses while compressed versus `0.718` under Exp30 LRU because the controller rejected low-value re-entry instead of churning.
- `controller_rotation_mix_72` / `BYTE_GAIN_COOLDOWN_V1`: guarded spill16 `1.282x`, `+0.074x` vs Exp30 guarded spill14, `+0.000x` vs same-policy guarded spill14, eviction rate `0.004`, promotion rate `0.0`, bytes touched delta `-736590`.
- `controller_rotation_mix_72` / `BYTE_GAIN_COOLDOWN_V1` tradeoff: guarded spill16 served `0.394` of accesses while compressed versus `0.718` under Exp30 LRU because the controller rejected low-value re-entry instead of churning.
- `controller_crossfire_mix_96` baseline: active-slot guarded spill16 `1.171x`, guarded spill14 `1.173x`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.255x`, `+0.082x` vs Exp30 guarded spill14, `+0.000x` vs same-policy guarded spill14, eviction rate `0.005`, promotion rate `0.0`, bytes touched delta `-4861166`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1` tradeoff: guarded spill16 served `0.338` of accesses while compressed versus `0.649` under Exp30 LRU because the controller rejected low-value re-entry instead of churning.
- `controller_crossfire_mix_96` / `BYTE_GAIN_COOLDOWN_V1`: guarded spill16 `1.255x`, `+0.082x` vs Exp30 guarded spill14, `+0.000x` vs same-policy guarded spill14, eviction rate `0.005`, promotion rate `0.0`, bytes touched delta `-4951278`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_COOLDOWN_V1` tradeoff: guarded spill16 served `0.338` of accesses while compressed versus `0.649` under Exp30 LRU because the controller rejected low-value re-entry instead of churning.
- `controller_full_stack_mix_120` baseline: active-slot guarded spill16 `1.184x`, guarded spill14 `1.185x`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.264x`, `+0.079x` vs Exp30 guarded spill14, `+0.000x` vs same-policy guarded spill14, eviction rate `0.006`, promotion rate `0.0`, bytes touched delta `-5131763`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1` tradeoff: guarded spill16 served `0.369` of accesses while compressed versus `0.665` under Exp30 LRU because the controller rejected low-value re-entry instead of churning.
- `controller_full_stack_mix_120` / `BYTE_GAIN_COOLDOWN_V1`: guarded spill16 `1.264x`, `+0.079x` vs Exp30 guarded spill14, `+0.000x` vs same-policy guarded spill14, eviction rate `0.006`, promotion rate `0.0`, bytes touched delta `-5290267`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_COOLDOWN_V1` tradeoff: guarded spill16 served `0.37` of accesses while compressed versus `0.665` under Exp30 LRU because the controller rejected low-value re-entry instead of churning.

## New failure modes or regressions
- No new guarded spill16 controller-level cliff appeared in the tested policy set.

## Conservative conclusion
No tested deterministic controller rule fully restored a real spill16 controller advantage.
The fixed spill16 stack stayed exact and promotion-free, and the new byte-aware rule sharply improved controller capacity, but policy alone was not enough to preserve any spill16-specific edge because guarded spill14 reached the same capacity under the same rule.

**What did we learn that changes the next experiment?**
