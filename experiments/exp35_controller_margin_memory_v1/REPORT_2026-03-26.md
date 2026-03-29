# Experiment 35 Report — 2026-03-26

## Plain-Language Summary
1. Is retained signed margin memory enough to separate guarded spill16 from guarded spill14? No. On the unchanged long pools, the retained signed-margin rules still failed to create a non-zero same-policy guarded spill16 lead.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact and promotion-free under `BYTE_GAIN_ADMISSION_V1`, `RETAINED_HEADROOM_RETRY2_V1`, `RETAINED_HEADROOM_RETRY1_V1`, `RETAINED_MARGIN_RETRY2_V1`, and `RETAINED_MARGIN_RETRY1_V1`, while `BYTE_GAIN_ADMISSION_V1` still reproduced `1.264x` on `controller_full_stack_mix_120`.
4. What did the margin-memory rules actually do? `RETAINED_MARGIN_RETRY2_V1` forced `70` guarded spill16 re-entry overrides and `RETAINED_MARGIN_RETRY1_V1` forced `83`, but the best same-policy spill16 delta still only ranged from `+0.000x` to `+0.000x`.
5. What is the honest conclusion? Retained signed margin is still not enough by itself. The controller would need one more bounded retained signal telling whether that near-miss came from a spill16-only compressible preview step, not just the scalar distance from the eviction line.

## Hypothesis
If the controller keeps one extra bounded retained signal from the last rejected re-entry, then a retained signed margin snapshot may be enough to convert the spill16-only near-miss cases into a real same-policy guarded spill16 lead on the unchanged Exp30 long pools.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long controller pools and schedules unchanged.
- Reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_HEADROOM_RETRY2_V1`, and `RETAINED_HEADROOM_RETRY1_V1` from Exp34 exactly before judging any new rule.
- Allow only one extra retained signal: the last rejected signed byte-margin snapshot versus the eviction threshold.
- Test `RETAINED_MARGIN_RETRY2_V1` first, then `RETAINED_MARGIN_RETRY1_V1` as the only escalation.

## Policies
- `ACTIVE_SLOT_LRU`: Exp30 baseline: admit on access and evict the least-recently-used compressed slot.
- `BYTE_GAIN_ADMISSION_V1`: Only admit a RAW page when its byte savings beat the weakest resident compressed slot.
- `RISK_TIER_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of lower-risk routed formats.
- `VISIBLE_HEADROOM_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of pages with more currently visible bounded local headroom.
- `RETAINED_HEADROOM_RETRY2_V1`: Keep byte-gain admission, but after two rejected re-entry attempts let a controller-evicted page with retained positive local headroom force one retry into compressed residency.
- `RETAINED_HEADROOM_RETRY1_V1`: Keep byte-gain admission, but after one rejected re-entry attempt let a controller-evicted page with retained positive local headroom force one retry into compressed residency.
- `RETAINED_MARGIN_RETRY2_V1`: Keep the Exp34 two-step retained-headroom retry rule, but only force a retry when the last rejected preview missed the eviction line by less than one preview metadata block.
- `RETAINED_MARGIN_RETRY1_V1`: Keep the Exp34 one-step retained-headroom retry rule, but only force a retry when the last rejected preview missed the eviction line by less than one preview metadata block.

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
- retained margin-memory override admissions

## Candidate outcomes
- `RETAINED_MARGIN_RETRY2_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, guarded spill16 versus the byte-gain baseline stayed between `+0.000x` and `+0.000x`, and guarded spill16 forced `70` margin-memory override admissions.
- `RETAINED_MARGIN_RETRY1_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, guarded spill16 versus the byte-gain baseline stayed between `+0.000x` and `+0.000x`, and guarded spill16 forced `83` margin-memory override admissions.

## Pool comparison for guarded spill16
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.394`, rejection rate `0.523`.
- `controller_rotation_mix_72` / `RETAINED_HEADROOM_RETRY2_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.479`, rejection rate `0.389`, override admits `135`.
- `controller_rotation_mix_72` / `RETAINED_HEADROOM_RETRY1_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.514`, rejection rate `0.33`, override admits `197`.
- `controller_rotation_mix_72` / `RETAINED_MARGIN_RETRY2_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.45`, rejection rate `0.435`, override admits `66`.
- `controller_rotation_mix_72` / `RETAINED_MARGIN_RETRY1_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.459`, rejection rate `0.422`, override admits `76`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`.
- `controller_crossfire_mix_96` / `RETAINED_HEADROOM_RETRY2_V1`: guarded spill16 `1.252x`, compressed-hit fraction `0.443`, rejection rate `0.308`, override admits `238`.
- `controller_crossfire_mix_96` / `RETAINED_HEADROOM_RETRY1_V1`: guarded spill16 `1.252x`, compressed-hit fraction `0.478`, rejection rate `0.254`, override admits `365`.
- `controller_crossfire_mix_96` / `RETAINED_MARGIN_RETRY2_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_crossfire_mix_96` / `RETAINED_MARGIN_RETRY1_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.46`, override admits `2`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.459`.
- `controller_full_stack_mix_120` / `RETAINED_HEADROOM_RETRY2_V1`: guarded spill16 `1.262x`, compressed-hit fraction `0.465`, rejection rate `0.314`, override admits `282`.
- `controller_full_stack_mix_120` / `RETAINED_HEADROOM_RETRY1_V1`: guarded spill16 `1.262x`, compressed-hit fraction `0.499`, rejection rate `0.26`, override admits `431`.
- `controller_full_stack_mix_120` / `RETAINED_MARGIN_RETRY2_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.375`, rejection rate `0.452`, override admits `4`.
- `controller_full_stack_mix_120` / `RETAINED_MARGIN_RETRY1_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.375`, rejection rate `0.452`, override admits `5`.

## Regressions and failure modes
- `controller_full_stack_mix_120` / `RETAINED_MARGIN_RETRY1_V1`: `controller_eviction_thrash` hit `1` guarded spill16 slots, first appeared at access `2125` on `ide_workspaceStorage_pointers_bin_0000_08eafaa41922`.
- `controller_full_stack_mix_120` / `RETAINED_MARGIN_RETRY2_V1`: `controller_eviction_thrash` hit `1` guarded spill16 slots, first appeared at access `2125` on `ide_workspaceStorage_pointers_bin_0000_08eafaa41922`.
- `controller_rotation_mix_72` / `RETAINED_MARGIN_RETRY1_V1`: `controller_eviction_thrash` hit `17` guarded spill16 slots, first appeared at access `305` on `exp28_irregular_spill14_seed1`.
- `controller_rotation_mix_72` / `RETAINED_MARGIN_RETRY2_V1`: `controller_eviction_thrash` hit `17` guarded spill16 slots, first appeared at access `305` on `exp28_irregular_spill14_seed1`.

## Conservative conclusion
Retained signed margin memory still does not separate spill16 from spill14.
The scalar retained margin helps the controller remember closeness to the eviction line, but it still cannot tell whether that near-miss came from a spill16-only compressible preview step or from a generic low-value retry.

**What did we learn that changes the next experiment?**
