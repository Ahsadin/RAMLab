# Experiment 37 Report — 2026-03-26

## Plain-Language Summary
1. Is retained blocker tier enough to separate guarded spill16 from guarded spill14? No. On the unchanged long pools, the retained blocker-tier rules still failed to create a non-zero same-policy guarded spill16 lead.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact and promotion-free under `BYTE_GAIN_ADMISSION_V1`, `RETAINED_MARGIN_RETRY2_V1`, `RETAINED_MARGIN_RETRY1_V1`, `RETAINED_PREVIEW_CLASS_RETRY2_V1`, `RETAINED_PREVIEW_CLASS_RETRY1_V1`, `RETAINED_BLOCKER_TIER_RETRY2_V1`, and `RETAINED_BLOCKER_TIER_RETRY1_V1`, while `BYTE_GAIN_ADMISSION_V1` still reproduced `1.264x` on `controller_full_stack_mix_120`.
4. What did the blocker-tier rules actually do? `RETAINED_BLOCKER_TIER_RETRY2_V1` forced `67` guarded spill16 re-entry overrides and `RETAINED_BLOCKER_TIER_RETRY1_V1` forced `79`, but the best same-policy spill16 delta still only ranged from `+0.000x` to `+0.000x`.
5. What is the honest conclusion? Retained blocker tier is still not enough by itself. The controller would need one more bounded retained signal telling whether the current weakest resident is the same specific blocker state, not just the same coarse blocker bucket.

## Hypothesis
If the controller keeps one extra bounded retained blocker-tier snapshot from the last rejected near-miss, then that blocker bucket may be enough to tell whether the same resident competition is still blocking spill16 and convert those near-miss cases into a real same-policy guarded spill16 lead on the unchanged Exp30 long pools.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long controller pools and schedules unchanged.
- Reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_MARGIN_RETRY2_V1`, `RETAINED_MARGIN_RETRY1_V1`, `RETAINED_PREVIEW_CLASS_RETRY2_V1`, and `RETAINED_PREVIEW_CLASS_RETRY1_V1` from Exp36 exactly before judging any new rule.
- Allow only one extra retained signal: the weakest-resident blocker tier from the last rejected spill16 near-miss.
- Test `RETAINED_BLOCKER_TIER_RETRY2_V1` first, then `RETAINED_BLOCKER_TIER_RETRY1_V1` as the only escalation.

## Policies
- `ACTIVE_SLOT_LRU`: Exp30 baseline: admit on access and evict the least-recently-used compressed slot.
- `BYTE_GAIN_ADMISSION_V1`: Only admit a RAW page when its byte savings beat the weakest resident compressed slot.
- `RISK_TIER_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of lower-risk routed formats.
- `VISIBLE_HEADROOM_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of pages with more currently visible bounded local headroom.
- `RETAINED_HEADROOM_RETRY2_V1`: Keep byte-gain admission, but after two rejected re-entry attempts let a controller-evicted page with retained positive local headroom force one retry into compressed residency.
- `RETAINED_HEADROOM_RETRY1_V1`: Keep byte-gain admission, but after one rejected re-entry attempt let a controller-evicted page with retained positive local headroom force one retry into compressed residency.
- `RETAINED_MARGIN_RETRY2_V1`: Keep the Exp34 two-step retained-headroom retry rule, but only force a retry when the last rejected preview missed the eviction line by less than one preview metadata block.
- `RETAINED_MARGIN_RETRY1_V1`: Keep the Exp34 one-step retained-headroom retry rule, but only force a retry when the last rejected preview missed the eviction line by less than one preview metadata block.
- `RETAINED_PREVIEW_CLASS_RETRY2_V1`: Keep the Exp35 two-step retained-margin retry rule, but only force a retry when the last rejected near-miss was a spill16-only preview-success case instead of a generic byte-margin miss.
- `RETAINED_PREVIEW_CLASS_RETRY1_V1`: Keep the Exp35 one-step retained-margin retry rule, but only force a retry when the last rejected near-miss was a spill16-only preview-success case instead of a generic byte-margin miss.
- `RETAINED_BLOCKER_TIER_RETRY2_V1`: Keep the Exp36 two-step retained-preview-class retry rule, but only force a retry when the current weakest resident still falls in the same tiny blocker-tier bucket as the last rejected spill16-only near-miss.
- `RETAINED_BLOCKER_TIER_RETRY1_V1`: Keep the Exp36 one-step retained-preview-class retry rule, but only force a retry when the current weakest resident still falls in the same tiny blocker-tier bucket as the last rejected spill16-only near-miss.

## Metrics
- same-policy guarded spill16 minus guarded spill14
- exact read and write correctness
- fraction accesses served while compressed
- admission rejection rate
- controller eviction rate
- recompress success rate
- format promotion rate
- bytes touched proxy
- write amplification proxy
- retained blocker-tier override admissions

## Candidate outcomes
- `RETAINED_BLOCKER_TIER_RETRY2_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, guarded spill16 versus the byte-gain baseline stayed between `+0.000x` and `+0.000x`, and guarded spill16 forced `67` blocker-tier override admissions.
- `RETAINED_BLOCKER_TIER_RETRY1_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, guarded spill16 versus the byte-gain baseline stayed between `+0.000x` and `+0.000x`, and guarded spill16 forced `79` blocker-tier override admissions.

## Pool comparison for guarded spill16
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.394`, rejection rate `0.523`.
- `controller_rotation_mix_72` / `RETAINED_MARGIN_RETRY2_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.45`, rejection rate `0.435`, override admits `66`.
- `controller_rotation_mix_72` / `RETAINED_MARGIN_RETRY1_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.459`, rejection rate `0.422`, override admits `76`.
- `controller_rotation_mix_72` / `RETAINED_PREVIEW_CLASS_RETRY2_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.45`, rejection rate `0.435`, override admits `66`.
- `controller_rotation_mix_72` / `RETAINED_PREVIEW_CLASS_RETRY1_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.459`, rejection rate `0.422`, override admits `76`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_TIER_RETRY2_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.45`, rejection rate `0.435`, override admits `66`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_TIER_RETRY1_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.459`, rejection rate `0.422`, override admits `76`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`.
- `controller_crossfire_mix_96` / `RETAINED_MARGIN_RETRY2_V1`: guarded spill16 `1.255x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_crossfire_mix_96` / `RETAINED_MARGIN_RETRY1_V1`: guarded spill16 `1.255x`, compressed-hit fraction `0.338`, rejection rate `0.46`, override admits `2`.
- `controller_crossfire_mix_96` / `RETAINED_PREVIEW_CLASS_RETRY2_V1`: guarded spill16 `1.255x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_crossfire_mix_96` / `RETAINED_PREVIEW_CLASS_RETRY1_V1`: guarded spill16 `1.255x`, compressed-hit fraction `0.338`, rejection rate `0.46`, override admits `2`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_TIER_RETRY2_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_TIER_RETRY1_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.46`, override admits `2`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.459`.
- `controller_full_stack_mix_120` / `RETAINED_MARGIN_RETRY2_V1`: guarded spill16 `1.264x`, compressed-hit fraction `0.375`, rejection rate `0.452`, override admits `4`.
- `controller_full_stack_mix_120` / `RETAINED_MARGIN_RETRY1_V1`: guarded spill16 `1.264x`, compressed-hit fraction `0.375`, rejection rate `0.452`, override admits `5`.
- `controller_full_stack_mix_120` / `RETAINED_PREVIEW_CLASS_RETRY2_V1`: guarded spill16 `1.264x`, compressed-hit fraction `0.369`, rejection rate `0.458`, override admits `1`.
- `controller_full_stack_mix_120` / `RETAINED_PREVIEW_CLASS_RETRY1_V1`: guarded spill16 `1.264x`, compressed-hit fraction `0.369`, rejection rate `0.458`, override admits `1`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_TIER_RETRY2_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.458`, override admits `1`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_TIER_RETRY1_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.458`, override admits `1`.

## Regressions and failure modes
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_TIER_RETRY1_V1`: `controller_eviction_thrash` hit `17` guarded spill16 slots, first appeared at access `305` on `exp28_irregular_spill14_seed1`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_TIER_RETRY2_V1`: `controller_eviction_thrash` hit `17` guarded spill16 slots, first appeared at access `305` on `exp28_irregular_spill14_seed1`.

## Conservative conclusion
Retained blocker tier still does not separate spill16 from spill14.
The extra blocker bucket tells the controller that the reject came from a low-value or high-value resident tier, but that coarse bucket still is not enough to isolate the exact resident competition that matters.

**What did we learn that changes the next experiment?**
