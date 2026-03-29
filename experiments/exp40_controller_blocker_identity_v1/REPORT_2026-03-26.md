# Experiment 40 Report — 2026-03-26

## Plain-Language Summary
1. Is retained blocker identity enough to separate guarded spill16 from guarded spill14? No. On the unchanged long pools, the retained blocker-identity rules still failed to create a non-zero same-policy guarded spill16 lead.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact and promotion-free under `BYTE_GAIN_ADMISSION_V1`, `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`, `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`, `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`, `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`, `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`, and `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`, while `BYTE_GAIN_ADMISSION_V1` still reproduced `1.264x` on `controller_full_stack_mix_120`.
4. What did the blocker-identity rules actually do? Under `BYTE_GAIN_ADMISSION_V1`, the same weakest resident slot was still the blocker on the next retry `2460` out of `3058` times (`0.804`), but `RETAINED_BLOCKER_IDENTITY_RETRY2_V1` only forced `25` guarded spill16 overrides and `RETAINED_BLOCKER_IDENTITY_RETRY1_V1` only forced `32`, with same-policy spill16 delta still between `+0.000x` and `+0.000x`.
5. What is the honest conclusion? Blocker identity is still not enough. The controller-local one-blocker signals now look exhausted; the smallest extra metadata that plausibly matters is one bounded second-blocker or frontier-depth snapshot showing whether evicting the current weakest resident would still leave another blocker in front of spill16.

## Hypothesis
If the controller keeps one extra bounded retained blocker-slot identity from the last rejected spill16 near-miss, then it may finally tell whether the continuing blocker is the same resident competition instead of only the same coarse blocker class, and convert those retries into a real same-policy guarded spill16 lead.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long controller pools and schedules unchanged.
- Reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`, `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`, `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`, and `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1` from Exp39 before judging any new rule.
- First instrument how often the same weakest resident slot is still blocking the next retry.
- Allow only one extra retained signal: a tiny blocker-slot identity fingerprint.
- Test `RETAINED_BLOCKER_IDENTITY_RETRY2_V1` first, then `RETAINED_BLOCKER_IDENTITY_RETRY1_V1` as the only escalation.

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
- `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`: Keep the Exp37 two-step retained-blocker-tier retry rule, but only force a retry when the current weakest resident still matches the same exact bounded blocker signature, family class plus bytes-saved bucket, as the last rejected spill16-only near-miss.
- `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`: Keep the Exp37 one-step retained-blocker-tier retry rule, but only force a retry when the current weakest resident still matches the same exact bounded blocker signature, family class plus bytes-saved bucket, as the last rejected spill16-only near-miss.
- `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`: Keep the Exp38 blocker-signature guard, but only force a retry after two consecutive same-blocker spill16 near-miss rejects prove that the exact blocker state persisted across retries.
- `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`: Keep the Exp38 blocker-signature guard, but only force a retry after one observed same-blocker continuity step, two consecutive spill16 near-miss rejects with the same exact blocker state.
- `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: Keep the Exp39 blocker-continuity guard, but only force a retry after two continuity steps when the current weakest resident is still the same exact resident competition, tracked by a tiny retained blocker-slot fingerprint.
- `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: Keep the Exp39 blocker-continuity guard, but only force a retry after one continuity step when the current weakest resident is still the same exact resident competition, tracked by a tiny retained blocker-slot fingerprint.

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
- same weakest-resident-slot continuity on the next retry
- retained blocker-identity override admissions

## Blocker identity observation
- `ALL_POOLS` / `BYTE_GAIN_ADMISSION_V1`: same weakest resident slot stayed present on the next retry `2460` of `3058` times (`0.804`); same exact blocker signature `2841` of `3058` times (`0.929`); next-retry overrides `0`.
- `ALL_POOLS` / `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`: same weakest resident slot stayed present on the next retry `2205` of `2974` times (`0.741`); same exact blocker signature `2695` of `2974` times (`0.906`); next-retry overrides `37`.
- `ALL_POOLS` / `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`: same weakest resident slot stayed present on the next retry `2219` of `2992` times (`0.742`); same exact blocker signature `2730` of `2992` times (`0.912`); next-retry overrides `28`.
- `ALL_POOLS` / `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: same weakest resident slot stayed present on the next retry `2218` of `2980` times (`0.744`); same exact blocker signature `2701` of `2980` times (`0.906`); next-retry overrides `32`.
- `ALL_POOLS` / `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: same weakest resident slot stayed present on the next retry `2243` of `3009` times (`0.745`); same exact blocker signature `2750` of `3009` times (`0.914`); next-retry overrides `25`.
- `ALL_POOLS` / `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`: same weakest resident slot stayed present on the next retry `2111` of `2903` times (`0.727`); same exact blocker signature `2601` of `2903` times (`0.896`); next-retry overrides `66`.
- `ALL_POOLS` / `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`: same weakest resident slot stayed present on the next retry `2124` of `2904` times (`0.731`); same exact blocker signature `2626` of `2904` times (`0.904`); next-retry overrides `65`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: same weakest resident slot stayed present on the next retry `1031` of `1235` times (`0.835`); same exact blocker signature `1161` of `1235` times (`0.94`); next-retry overrides `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`: same weakest resident slot stayed present on the next retry `1031` of `1235` times (`0.835`); same exact blocker signature `1161` of `1235` times (`0.94`); next-retry overrides `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`: same weakest resident slot stayed present on the next retry `1031` of `1235` times (`0.835`); same exact blocker signature `1161` of `1235` times (`0.94`); next-retry overrides `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: same weakest resident slot stayed present on the next retry `1031` of `1235` times (`0.835`); same exact blocker signature `1161` of `1235` times (`0.94`); next-retry overrides `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: same weakest resident slot stayed present on the next retry `1031` of `1235` times (`0.835`); same exact blocker signature `1161` of `1235` times (`0.94`); next-retry overrides `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`: same weakest resident slot stayed present on the next retry `1025` of `1227` times (`0.835`); same exact blocker signature `1155` of `1227` times (`0.941`); next-retry overrides `2`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`: same weakest resident slot stayed present on the next retry `1031` of `1235` times (`0.835`); same exact blocker signature `1161` of `1235` times (`0.94`); next-retry overrides `0`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: same weakest resident slot stayed present on the next retry `928` of `1297` times (`0.715`); same exact blocker signature `1158` of `1297` times (`0.893`); next-retry overrides `0`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`: same weakest resident slot stayed present on the next retry `925` of `1293` times (`0.715`); same exact blocker signature `1155` of `1293` times (`0.893`); next-retry overrides `1`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`: same weakest resident slot stayed present on the next retry `928` of `1297` times (`0.715`); same exact blocker signature `1158` of `1297` times (`0.893`); next-retry overrides `0`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: same weakest resident slot stayed present on the next retry `925` of `1293` times (`0.715`); same exact blocker signature `1155` of `1293` times (`0.893`); next-retry overrides `1`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: same weakest resident slot stayed present on the next retry `928` of `1297` times (`0.715`); same exact blocker signature `1158` of `1297` times (`0.893`); next-retry overrides `0`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`: same weakest resident slot stayed present on the next retry `917` of `1293` times (`0.709`); same exact blocker signature `1151` of `1293` times (`0.89`); next-retry overrides `1`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`: same weakest resident slot stayed present on the next retry `917` of `1293` times (`0.709`); same exact blocker signature `1151` of `1293` times (`0.89`); next-retry overrides `1`.
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: same weakest resident slot stayed present on the next retry `501` of `526` times (`0.952`); same exact blocker signature `522` of `526` times (`0.992`); next-retry overrides `0`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`: same weakest resident slot stayed present on the next retry `249` of `446` times (`0.558`); same exact blocker signature `379` of `446` times (`0.85`); next-retry overrides `36`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`: same weakest resident slot stayed present on the next retry `260` of `460` times (`0.565`); same exact blocker signature `411` of `460` times (`0.893`); next-retry overrides `28`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: same weakest resident slot stayed present on the next retry `262` of `452` times (`0.58`); same exact blocker signature `385` of `452` times (`0.852`); next-retry overrides `31`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: same weakest resident slot stayed present on the next retry `284` of `477` times (`0.595`); same exact blocker signature `431` of `477` times (`0.904`); next-retry overrides `25`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`: same weakest resident slot stayed present on the next retry `169` of `383` times (`0.441`); same exact blocker signature `295` of `383` times (`0.77`); next-retry overrides `63`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`: same weakest resident slot stayed present on the next retry `176` of `376` times (`0.468`); same exact blocker signature `314` of `376` times (`0.835`); next-retry overrides `64`.

## Candidate outcomes
- `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, guarded spill16 versus the byte-gain baseline stayed between `+0.000x` and `+0.000x`, and guarded spill16 forced `25` blocker-identity override admissions.
- `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, guarded spill16 versus the byte-gain baseline stayed between `+0.000x` and `+0.000x`, and guarded spill16 forced `32` blocker-identity override admissions.

## Pool comparison for guarded spill16
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.394`, rejection rate `0.523`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.451`, rejection rate `0.433`, override admits `64`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.45`, rejection rate `0.436`, override admits `63`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.42`, rejection rate `0.482`, override admits `28`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`: guarded spill16 `1.282x`, compressed-hit fraction `0.429`, rejection rate `0.471`, override admits `36`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.417`, rejection rate `0.488`, override admits `25`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.424`, rejection rate `0.478`, override admits `31`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`: guarded spill16 `1.255x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`: guarded spill16 `1.255x`, compressed-hit fraction `0.338`, rejection rate `0.46`, override admits `2`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`: guarded spill16 `1.255x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`: guarded spill16 `1.255x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_crossfire_mix_96` / `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`, override admits `0`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.459`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`: guarded spill16 `1.264x`, compressed-hit fraction `0.369`, rejection rate `0.458`, override admits `1`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`: guarded spill16 `1.264x`, compressed-hit fraction `0.369`, rejection rate `0.458`, override admits `1`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`: guarded spill16 `1.264x`, compressed-hit fraction `0.369`, rejection rate `0.459`, override admits `0`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`: guarded spill16 `1.264x`, compressed-hit fraction `0.369`, rejection rate `0.458`, override admits `1`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.459`, override admits `0`.
- `controller_full_stack_mix_120` / `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.458`, override admits `1`.

## Regressions and failure modes
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_IDENTITY_RETRY1_V1`: `controller_eviction_thrash` hit `12` guarded spill16 slots, first appeared at access `305` on `exp28_irregular_spill14_seed1`.
- `controller_rotation_mix_72` / `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`: `controller_eviction_thrash` hit `13` guarded spill16 slots, first appeared at access `305` on `exp28_irregular_spill14_seed1`.

## Conservative conclusion
Retained blocker identity still does not separate spill16 from spill14.
The same weakest resident often does persist to the next retry, but even that stronger local signal still does not create a spill16-only controller win.

**What did we learn that changes the next experiment?**
