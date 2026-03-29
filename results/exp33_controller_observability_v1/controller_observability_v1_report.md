# Experiment 33 Report — 2026-03-26

## Plain-Language Summary
1. Can the controller already see enough bounded signal to separate guarded spill16 from guarded spill14? No. On the unchanged long pools, the current bounded decision-time signal still leaves guarded spill16 and guarded spill14 effectively tied.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact and promotion-free under `BYTE_GAIN_ADMISSION_V1`, `RISK_TIER_TIEBREAK_V1`, and `VISIBLE_HEADROOM_TIEBREAK_V1`, while `BYTE_GAIN_ADMISSION_V1` still reproduced `1.264x` on `controller_full_stack_mix_120`.
4. What did the observability pass show? `BYTE_GAIN_ADMISSION_V1` kept the spill14 and spill16 admission outcomes identical on `0.973` of paired re-entry points, and `RISK_TIER_TIEBREAK_V1` stayed identical on `0.973`.
5. What is the honest conclusion? The controller still cannot separate spill16 from spill14 with the currently visible bounded signals. Static visible headroom exists on some pages, but it does not change the controller outcome enough to matter.

## Hypothesis
If the fixed spill16 stack already exposes enough bounded decision-time signal, then a controller that can see current local headroom should be able to separate guarded spill16 from guarded spill14 on the unchanged Exp30 long pools. If not, the observability logs should show where the two stacks remain indistinguishable.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long controller pools and schedules unchanged.
- Reproduce `BYTE_GAIN_ADMISSION_V1` and `RISK_TIER_TIEBREAK_V1` from Exp32 exactly before judging any new rule.
- Instrument every admission attempt, rejection, promotion, and controller eviction.
- Log only already-exposed bounded metadata: byte savings, routed family, visible spill or slot headroom, re-entry timing, and streaks.
- Test exactly one new deterministic rule: `VISIBLE_HEADROOM_TIEBREAK_V1`.

## Policies
- `ACTIVE_SLOT_LRU`: Exp30 baseline: admit on access and evict the least-recently-used compressed slot.
- `BYTE_GAIN_ADMISSION_V1`: Only admit a RAW page when its byte savings beat the weakest resident compressed slot.
- `RISK_TIER_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of lower-risk routed formats.
- `VISIBLE_HEADROOM_TIEBREAK_V1`: Keep byte-gain gating, but break close value ties in favor of pages with more currently visible bounded local headroom.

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
- paired decision indistinguishability between guarded spill14 and guarded spill16
- visible spill or slot headroom at admission time

## Observability findings
- `BYTE_GAIN_ADMISSION_V1` across all unchanged pools: paired decisions `7971`, identical outcomes `0.973`, identical current visible signatures `0.394`, spill16-only preview success `216`, spill16 visible headroom advantage `3744`, spill16-only admits `0`.
- `BYTE_GAIN_ADMISSION_V1` implication: spill16 showed extra visible headroom on `3744` paired decisions, including `3528` with the same byte savings; both stacks were still rejected on `3681` of the headroom-advantaged decisions.
- `RISK_TIER_TIEBREAK_V1` across all unchanged pools: paired decisions `7971`, identical outcomes `0.973`, identical current visible signatures `0.394`, spill16-only preview success `216`, spill16 visible headroom advantage `3744`, spill16-only admits `0`.
- `RISK_TIER_TIEBREAK_V1` implication: spill16 showed extra visible headroom on `3744` paired decisions, including `3528` with the same byte savings; both stacks were still rejected on `3681` of the headroom-advantaged decisions.

## Candidate rule
- `VISIBLE_HEADROOM_TIEBREAK_V1`: verdict `not_kept`, same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`, and guarded spill16 versus the byte-gain baseline stayed between `+0.000x` and `+0.000x`.

## Pool comparison for guarded spill16
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.394`, rejection rate `0.523`.
- `controller_rotation_mix_72` / `RISK_TIER_TIEBREAK_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, identical paired decisions `0.951`.
- `controller_rotation_mix_72` / `VISIBLE_HEADROOM_TIEBREAK_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.394`, rejection rate `0.523`.
- `controller_rotation_mix_72` observability note: byte-gain saw spill16-only preview success `94` times and a visible spill16 headroom advantage `1009` times, but spill16-only admits stayed `0`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`.
- `controller_crossfire_mix_96` / `RISK_TIER_TIEBREAK_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, identical paired decisions `0.973`.
- `controller_crossfire_mix_96` / `VISIBLE_HEADROOM_TIEBREAK_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`.
- `controller_crossfire_mix_96` observability note: byte-gain saw spill16-only preview success `74` times and a visible spill16 headroom advantage `1296` times, but spill16-only admits stayed `0`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.459`.
- `controller_full_stack_mix_120` / `RISK_TIER_TIEBREAK_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, identical paired decisions `0.985`.
- `controller_full_stack_mix_120` / `VISIBLE_HEADROOM_TIEBREAK_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.459`.
- `controller_full_stack_mix_120` observability note: byte-gain saw spill16-only preview success `48` times and a visible spill16 headroom advantage `1439` times, but spill16-only admits stayed `0`.

## Regressions and failure modes
- No new guarded spill16 regression appeared under the visible-headroom tie-break rule.

## Conservative conclusion
The current bounded controller-visible signal still does not separate spill16 from spill14.
The missing issue is not raw byte-gain recovery any more. The controller already sees current byte savings and current bounded local headroom, but those signals are still too weak or too late to change which pages survive churn.

**What did we learn that changes the next experiment?**
