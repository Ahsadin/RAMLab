# Experiment 42 Report — 2026-03-26

## Plain-Language Summary
1. Did the bounded non-local frontier interface recover real RAM relief? No. The new frontier-interface policies stayed exact, but they did not produce a strong enough RAM-relief win over the current byte-gain controller.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact and promotion-free under `ACTIVE_SLOT_LRU`, `BYTE_GAIN_ADMISSION_V1`, `TOP2_FRONTIER_GAIN_V1`, and `FRONTIER_VALUE_DENSITY_V1`, while `BYTE_GAIN_ADMISSION_V1` still reproduced `1.264x` on `controller_full_stack_mix_120`.
4. What did the frontier interface actually see? Under `BYTE_GAIN_ADMISSION_V1`, guarded spill16 preview admissions beat the weakest resident `165` out of `3950` times, but only beat the second frontier resident `161` times, with positive residual frontier slack only `161` times.
5. What is the honest conclusion? The bounded frontier interface gave a stronger system question than the old retry loop, but controller-only management still looks exhausted under the current deployment model. The next step should be the backing-compressed working-set pivot.

## Hypothesis
If the controller can see a bounded non-local frontier summary, weakest, second-weakest, residual slack after evicting the weakest resident, and the tiny family mix of those two residents, then it may recover real RAM relief that the local retry-signal line could not see.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long controller pools and schedules unchanged.
- Reproduce `ACTIVE_SLOT_LRU` and `BYTE_GAIN_ADMISSION_V1` from Exp41 exactly before judging any new rule.
- Expose a bounded frontier summary at each admission decision: weakest resident bytes saved, second-weakest bytes saved, residual slack after evicting the weakest resident, and the top-2 family mix.
- Test `TOP2_FRONTIER_GAIN_V1` and `FRONTIER_VALUE_DENSITY_V1` as the only new candidate policies.

## Policies
- `ACTIVE_SLOT_LRU`: Exp30 baseline: admit on access and evict the least-recently-used compressed slot.
- `BYTE_GAIN_ADMISSION_V1`: Only admit a RAW page when its byte savings beat the weakest resident compressed slot.
- `TOP2_FRONTIER_GAIN_V1`: Only admit a RAW page when its byte savings beat the second-weakest resident frontier slot, not just the weakest one.
- `FRONTIER_VALUE_DENSITY_V1`: Rank admissions by byte-time value using the two weakest frontier residents and one bounded per-page reuse bucket, instead of only using instant byte gain against the weakest resident.

## Metrics
- exact read and write correctness
- format promotion rate
- effective capacity multiplier
- time-weighted compressed bytes resident
- fraction accesses served while compressed
- admission rejection rate
- controller eviction rate
- bytes touched proxy
- write amplification proxy
- same-policy guarded spill16 minus guarded spill14
- frontier-summary distributions and how often second-blocker pressure was actually actionable

## Frontier summary observation
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: preview-success `1328`, beat-weakest `54`, beat-second `53`, positive residual slack `53`, average candidate reuse bucket `1.217`, and average residual slack `-848.858`.
- `controller_crossfire_mix_96` / `FRONTIER_VALUE_DENSITY_V1`: preview-success `1235`, beat-weakest `1084`, beat-second `1070`, positive residual slack `1070`, average candidate reuse bucket `0.0`, and average residual slack `743.276`.
- `controller_crossfire_mix_96` / `TOP2_FRONTIER_GAIN_V1`: preview-success `1324`, beat-weakest `56`, beat-second `54`, positive residual slack `54`, average candidate reuse bucket `1.211`, and average residual slack `-842.165`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: preview-success `1589`, beat-weakest `72`, beat-second `71`, positive residual slack `71`, average candidate reuse bucket `0.962`, and average residual slack `-672.587`.
- `controller_full_stack_mix_120` / `FRONTIER_VALUE_DENSITY_V1`: preview-success `1600`, beat-weakest `1284`, beat-second `1284`, positive residual slack `1284`, average candidate reuse bucket `0.0`, and average residual slack `1120.931`.
- `controller_full_stack_mix_120` / `TOP2_FRONTIER_GAIN_V1`: preview-success `1588`, beat-weakest `72`, beat-second `71`, positive residual slack `71`, average candidate reuse bucket `0.961`, and average residual slack `-672.64`.
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: preview-success `1033`, beat-weakest `39`, beat-second `37`, positive residual slack `37`, average candidate reuse bucket `1.015`, and average residual slack `58.842`.
- `controller_rotation_mix_72` / `FRONTIER_VALUE_DENSITY_V1`: preview-success `948`, beat-weakest `846`, beat-second `842`, positive residual slack `842`, average candidate reuse bucket `0.0`, and average residual slack `508.091`.
- `controller_rotation_mix_72` / `TOP2_FRONTIER_GAIN_V1`: preview-success `1026`, beat-weakest `90`, beat-second `37`, positive residual slack `37`, average candidate reuse bucket `0.899`, and average residual slack `59.314`.

## Candidate outcomes
- `TOP2_FRONTIER_GAIN_V1`: verdict `not_kept`, guarded spill16 versus the byte-gain baseline stayed between `+0.000x` and `+0.000x`, and same-policy guarded spill16 minus guarded spill14 stayed between `+0.000x` and `+0.000x`.
- `FRONTIER_VALUE_DENSITY_V1`: verdict `not_kept`, guarded spill16 versus the byte-gain baseline stayed between `-0.093x` and `-0.039x`, and same-policy guarded spill16 minus guarded spill14 stayed between `-0.004x` and `-0.001x`.

## Pool comparison for guarded spill16
- `controller_rotation_mix_72` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.282x`, same-policy delta `+0.000x`, compressed-hit fraction `0.394`, rejection rate `0.523`.
- `controller_rotation_mix_72` / `TOP2_FRONTIER_GAIN_V1`: guarded spill16 `1.282x`, byte-gain delta `+0.000x`, same-policy delta `+0.000x`, compressed-hit fraction `0.396`.
- `controller_rotation_mix_72` / `FRONTIER_VALUE_DENSITY_V1`: guarded spill16 `1.243x`, byte-gain delta `-0.039x`, same-policy delta `-0.004x`, compressed-hit fraction `0.418`.
- `controller_crossfire_mix_96` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.255x`, same-policy delta `+0.000x`, compressed-hit fraction `0.338`, rejection rate `0.461`.
- `controller_crossfire_mix_96` / `TOP2_FRONTIER_GAIN_V1`: guarded spill16 `1.255x`, byte-gain delta `+0.000x`, same-policy delta `+0.000x`, compressed-hit fraction `0.339`.
- `controller_crossfire_mix_96` / `FRONTIER_VALUE_DENSITY_V1`: guarded spill16 `1.188x`, byte-gain delta `-0.067x`, same-policy delta `-0.001x`, compressed-hit fraction `0.357`.
- `controller_full_stack_mix_120` / `BYTE_GAIN_ADMISSION_V1`: guarded spill16 `1.264x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`, rejection rate `0.459`.
- `controller_full_stack_mix_120` / `TOP2_FRONTIER_GAIN_V1`: guarded spill16 `1.264x`, byte-gain delta `+0.000x`, same-policy delta `+0.000x`, compressed-hit fraction `0.369`.
- `controller_full_stack_mix_120` / `FRONTIER_VALUE_DENSITY_V1`: guarded spill16 `1.171x`, byte-gain delta `-0.093x`, same-policy delta `-0.003x`, compressed-hit fraction `0.361`.

## Regressions and failure modes
- No new guarded spill16 regression appeared under the frontier-interface rules.

## Conservative conclusion
The bounded frontier interface changed the controller question in a useful way, but it still did not recover a strong enough RAM-relief advantage. If Exp43 also fails, the RAM-relief path should be treated as blocked under the current deployment model.

**What did we learn that changes the next experiment?**
