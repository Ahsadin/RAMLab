# Experiment 32 Report — 2026-03-26

## Plain-Language Summary
1. Did a better deterministic controller recover the spill16 stack advantage? No. The byte-aware controller recovered a large controller-level capacity gain, but spill14 rose to the same capacity under the same rule.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact, kept zero format promotions, and the active-slot Exp30 baseline still matched `1.184x` on `controller_full_stack_mix_120` for direct comparison.
4. What changed at the controller layer? `RISK_TIER_TIEBREAK_V1` used routed spill-risk information together with byte savings when deciding which pages to admit or protect.
5. What is the honest conclusion? Policy alone is not enough yet: the best tested rule improved controller capacity sharply, but it did not preserve any spill16-specific lead over guarded spill14.

## Hypothesis
If the Exp29 spill16 stack is now limited mainly by controller churn instead of page-format failure, then a deterministic spill-risk-aware controller rule should keep the Exp31 byte-gain recovery while also restoring a same-policy guarded spill16 edge over guarded spill14, without retuning the selector or either page family.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long controller pools and access schedules unchanged.
- Reproduce `ACTIVE_SLOT_LRU` from Exp30 and `BYTE_GAIN_ADMISSION_V1` from Exp31 exactly before judging new policies.
- First test `RISK_TIER_TIEBREAK_V1`.
- If needed, test `RISK_TIER_PRIORITY_V1` in the same branch.
- Compare directly against `RAW`, active-slot LRU, byte-gain admission, guarded spill14, and guarded spill16.

## Policy candidates
- `ACTIVE_SLOT_LRU`: Exp30 baseline: admit on access and evict the least-recently-used compressed slot.
- `BYTE_GAIN_ADMISSION_V1`: Only admit a RAW page when its byte savings beat the weakest resident compressed slot.
- `RISK_TIER_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of lower-risk routed formats.
- `RISK_TIER_PRIORITY_V1`: Prefer lower-risk routed formats first, then use byte savings to choose admission and eviction.

## Stress pools
- `controller_rotation_mix_72`: slot budget `28`, global accesses `3072`, hot window `12`, warm window `24`. First controller-pressure mix: full Exp29 stack plus extra frontier pages under rotating hot-set pressure.
- `controller_crossfire_mix_96`: slot budget `32`, global accesses `4096`, hot window `16`, warm window `32`. Larger mixed pool with stronger frontier re-entry and boundary crossfire.
- `controller_full_stack_mix_120`: slot budget `40`, global accesses `5120`, hot window `20`, warm window `40`. Largest current controller pool with sustained churn and repeated hot-set turnover.

## Metrics
- exact read and write correctness
- same-policy guarded spill16 minus guarded spill14
- effective capacity multiplier
- fraction accesses served while compressed
- controller eviction rate
- recompress success rate
- format promotion rate
- bytes touched proxy
- write amplification proxy
- admission rejection rate for byte-aware rules

## Observed wins
- None of the tested deterministic controller rules recovered a clean spill16 edge.

## Negative candidates
- `RISK_TIER_TIEBREAK_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, and guarded spill16 versus the Exp31 byte-gain baseline stayed between `+0.000x` and `+0.000x`; admission rejections `3785`.
- `RISK_TIER_PRIORITY_V1`: verdict `failed`, same-policy guarded spill16 minus guarded spill14 stayed between `-0.131x` and `-0.120x`, and guarded spill16 versus the Exp31 byte-gain baseline stayed between `-0.131x` and `-0.120x`; admission rejections `3231`.

## Pool comparison for guarded spill16
- `controller_rotation_mix_72` baseline: active-slot guarded spill16 `1.207x`, guarded spill14 `1.208x`.
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-access fraction `0.394`.
- `controller_rotation_mix_72` / `RISK_TIER_PRIORITY_V1`: guarded spill16 `1.162x`, same-policy delta `-0.120x`, delta vs Exp31 byte gain `-0.120x`, eviction rate `0.007`, promotion rate `0.0`, bytes touched delta `-1684808`.
- `controller_rotation_mix_72` / `RISK_TIER_PRIORITY_V1` tradeoff: guarded spill16 served `0.487` of accesses while compressed versus `0.394` under Exp31 byte gain.
- `controller_rotation_mix_72` / `RISK_TIER_TIEBREAK_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, delta vs Exp31 byte gain `+0.000x`, eviction rate `0.004`, promotion rate `0.0`, bytes touched delta `-691534`.
- `controller_rotation_mix_72` / `RISK_TIER_TIEBREAK_V1` tradeoff: guarded spill16 served `0.394` of accesses while compressed versus `0.394` under Exp31 byte gain.
- `controller_crossfire_mix_96` baseline: active-slot guarded spill16 `1.171x`, guarded spill14 `1.173x`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-access fraction `0.338`.
- `controller_crossfire_mix_96` / `RISK_TIER_PRIORITY_V1`: guarded spill16 `1.125x`, same-policy delta `-0.130x`, delta vs Exp31 byte gain `-0.130x`, eviction rate `0.005`, promotion rate `0.0`, bytes touched delta `-5740554`.
- `controller_crossfire_mix_96` / `RISK_TIER_PRIORITY_V1` tradeoff: guarded spill16 served `0.397` of accesses while compressed versus `0.338` under Exp31 byte gain.
- `controller_crossfire_mix_96` / `RISK_TIER_TIEBREAK_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, delta vs Exp31 byte gain `+0.000x`, eviction rate `0.005`, promotion rate `0.0`, bytes touched delta `-4861166`.
- `controller_crossfire_mix_96` / `RISK_TIER_TIEBREAK_V1` tradeoff: guarded spill16 served `0.338` of accesses while compressed versus `0.338` under Exp31 byte gain.
- `controller_full_stack_mix_120` baseline: active-slot guarded spill16 `1.184x`, guarded spill14 `1.185x`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-access fraction `0.369`.
- `controller_full_stack_mix_120` / `RISK_TIER_PRIORITY_V1`: guarded spill16 `1.133x`, same-policy delta `-0.131x`, delta vs Exp31 byte gain `-0.131x`, eviction rate `0.004`, promotion rate `0.0`, bytes touched delta `-5181012`.
- `controller_full_stack_mix_120` / `RISK_TIER_PRIORITY_V1` tradeoff: guarded spill16 served `0.374` of accesses while compressed versus `0.369` under Exp31 byte gain.
- `controller_full_stack_mix_120` / `RISK_TIER_TIEBREAK_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, delta vs Exp31 byte gain `+0.000x`, eviction rate `0.006`, promotion rate `0.0`, bytes touched delta `-5131763`.
- `controller_full_stack_mix_120` / `RISK_TIER_TIEBREAK_V1` tradeoff: guarded spill16 served `0.369` of accesses while compressed versus `0.369` under Exp31 byte gain.

## New failure modes or regressions
- `controller_full_stack_mix_120` / `RISK_TIER_PRIORITY_V1`: `controller_eviction_thrash` first appeared at access `593` on `exp28_structured_edge_pair_wide8_seed11`.

## Conservative conclusion
No tested deterministic controller rule fully restored a real spill16 controller advantage.
The fixed spill16 stack stayed exact and promotion-free, but none of the tested spill-risk-aware rules yet delivered a sustained same-policy spill16 lead while preserving the Exp31 byte-gain behavior.

**What did we learn that changes the next experiment?**
