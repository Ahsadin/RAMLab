# Experiment 34 Report — 2026-03-26

## Plain-Language Summary
1. Are one-step or two-step retained controller-local signals enough to separate guarded spill16 from guarded spill14? No. On the unchanged long pools, the retained short-history rules still failed to create a non-zero same-policy guarded spill16 lead.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact and promotion-free under `BYTE_GAIN_ADMISSION_V1`, `VISIBLE_HEADROOM_TIEBREAK_V1`, `RETAINED_HEADROOM_RETRY2_V1`, and `RETAINED_HEADROOM_RETRY1_V1`, while `BYTE_GAIN_ADMISSION_V1` still reproduced `1.264x` on `controller_full_stack_mix_120`.
4. What did the short-history rules actually do? `RETAINED_HEADROOM_RETRY2_V1` forced `655` guarded spill16 re-entry overrides and `RETAINED_HEADROOM_RETRY1_V1` forced `993`, but the best same-policy spill16 delta still only ranged from `+0.000x` to `+0.000x`.
5. What is the honest conclusion? One-step and two-step retained headroom plus re-entry outcome are still not enough. The controller would need one more bounded retained view of how far below the eviction line a rejected preview was, not just whether it had headroom and had been rejected recently.

## Hypothesis
If the controller keeps only one-step or two-step local history from the last compressed residency, then it may be able to convert the spill16-only preview and headroom cases from Exp33 into a real same-policy guarded spill16 lead on the unchanged Exp30 long pools.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long controller pools and schedules unchanged.
- Reproduce `BYTE_GAIN_ADMISSION_V1`, `RISK_TIER_TIEBREAK_V1`, and `VISIBLE_HEADROOM_TIEBREAK_V1` from Exp33 exactly before judging any new rule.
- Allow only controller-local retained signal: last positive headroom snapshot, last eviction cause, and one-step or two-step rejected re-entry count.
- Test `RETAINED_HEADROOM_RETRY2_V1` first, then `RETAINED_HEADROOM_RETRY1_V1` as the only escalation.

## Policies
- `ACTIVE_SLOT_LRU`: Exp30 baseline: admit on access and evict the least-recently-used compressed slot.
- `BYTE_GAIN_ADMISSION_V1`: Only admit a RAW page when its byte savings beat the weakest resident compressed slot.
- `RISK_TIER_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of lower-risk routed formats.
- `VISIBLE_HEADROOM_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of pages with more currently visible bounded local headroom.
- `RETAINED_HEADROOM_RETRY2_V1`: Keep byte-gain admission, but after two rejected re-entry attempts let a controller-evicted page with retained positive local headroom force one retry into compressed residency.
- `RETAINED_HEADROOM_RETRY1_V1`: Keep byte-gain admission, but after one rejected re-entry attempt let a controller-evicted page with retained positive local headroom force one retry into compressed residency.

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
- retained-history override admissions

## Candidate outcomes
- `RETAINED_HEADROOM_RETRY2_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, guarded spill16 versus the byte-gain baseline stayed between `-0.003x` and `+0.000x`, and guarded spill16 forced `655` retained-history override admissions.
- `RETAINED_HEADROOM_RETRY1_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, guarded spill16 versus the byte-gain baseline stayed between `-0.003x` and `+0.000x`, and guarded spill16 forced `993` retained-history override admissions.

## Pool comparison for guarded spill16
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.394`, rejection rate `0.523`.
- `controller_rotation_mix_72` / `RETAINED_HEADROOM_RETRY2_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.479`, rejection rate `0.389`, override admits `135`.
- `controller_rotation_mix_72` / `RETAINED_HEADROOM_RETRY1_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.514`, rejection rate `0.33`, override admits `197`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`.
- `controller_crossfire_mix_96` / `RETAINED_HEADROOM_RETRY2_V1`: guarded spill16 `1.252x`, same-policy delta `+0.000x`, compressed-hit fraction `0.443`, rejection rate `0.308`, override admits `238`.
- `controller_crossfire_mix_96` / `RETAINED_HEADROOM_RETRY1_V1`: guarded spill16 `1.252x`, same-policy delta `+0.000x`, compressed-hit fraction `0.478`, rejection rate `0.254`, override admits `365`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.459`.
- `controller_full_stack_mix_120` / `RETAINED_HEADROOM_RETRY2_V1`: guarded spill16 `1.262x`, same-policy delta `+0.000x`, compressed-hit fraction `0.465`, rejection rate `0.314`, override admits `282`.
- `controller_full_stack_mix_120` / `RETAINED_HEADROOM_RETRY1_V1`: guarded spill16 `1.262x`, same-policy delta `+0.000x`, compressed-hit fraction `0.499`, rejection rate `0.26`, override admits `431`.

## Regressions and failure modes
- `controller_crossfire_mix_96` / `RETAINED_HEADROOM_RETRY1_V1`: `controller_eviction_thrash` hit `23` guarded spill16 slots, first appeared at access `329` on `exp28_irregular_spill14_seed1`.
- `controller_crossfire_mix_96` / `RETAINED_HEADROOM_RETRY2_V1`: `controller_eviction_thrash` hit `23` guarded spill16 slots, first appeared at access `329` on `exp28_irregular_spill14_seed1`.
- `controller_full_stack_mix_120` / `RETAINED_HEADROOM_RETRY1_V1`: `controller_eviction_thrash` hit `34` guarded spill16 slots, first appeared at access `355` on `exp28_irregular_spill14_seed1`.
- `controller_full_stack_mix_120` / `RETAINED_HEADROOM_RETRY2_V1`: `controller_eviction_thrash` hit `32` guarded spill16 slots, first appeared at access `355` on `exp28_irregular_spill14_seed1`.
- `controller_rotation_mix_72` / `RETAINED_HEADROOM_RETRY1_V1`: `controller_eviction_thrash` hit `16` guarded spill16 slots, first appeared at access `305` on `exp28_irregular_spill14_seed1`.
- `controller_rotation_mix_72` / `RETAINED_HEADROOM_RETRY2_V1`: `controller_eviction_thrash` hit `16` guarded spill16 slots, first appeared at access `305` on `exp28_irregular_spill14_seed1`.

## Conservative conclusion
One-step and two-step retained controller-local history still do not separate spill16 from spill14.
The missing signal is not whether a page once had headroom or whether it was rejected once or twice. The controller still lacks one bounded retained measure of how close that rejected preview was to beating the eviction line, so it cannot distinguish small spill16-only wins from large low-value retries.


**What did we learn that changes the next experiment?**
