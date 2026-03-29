# Experiment 47 Report — 2026-03-27

## Plain-Language Summary
1. Did Tier B RMW preview improve on Exp46? Partly. RMW preview exercised the intended compressed-backing path and stayed exact, but bytes touched stayed flat versus Exp46.
2. Progress level: partial progress.
3. What worked in simple words? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact in the new model, reached `1.462x` on `controller_rotation_mix_72`, reached `1.475x` on `controller_full_stack_mix_120`, and hit the Tier B RMW preview path in `3` of `3` long pools.
4. Why does this matter? An exact no-op increment or compare-and-swap can now be recognized on compressed backing before the old commit path runs, so the system can skip unnecessary commit work without changing the winning architecture.
5. What is still broken? Bytes touched only improved in `0` of `3` pools, so the write-side Tier B preview win is still narrower than we want.

## Hypothesis
If Exp46 proved that Tier B read-side work can lower bytes touched without losing the Exp44 capacity win, then the next smallest architecture improvement should be Tier B read-modify-write preview: keep the Exp44 direct backing-update commit path and the Exp46 fused read path fixed, but preview `point increment word` and `compare-and-swap` on compressed backing first so exact no-op writes can skip unnecessary commit work.

## Design
- Keep the Exp46 deployment model fixed.
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL14` and `IRREGULAR_LINE_V6_SPILL16` fixed.
- Compare directly against Exp42 `BYTE_GAIN_ADMISSION_V1`, Exp43 `BACKING_COMPRESSED_WORKING_SET_V1`, Exp44 `BACKING_DIRECT_UPDATE_V1`, and Exp46 `TIER_B_FUSED_DECODE_OP_V1`.
- Reuse the Exp30 long pools and schedules unchanged.
- Keep the Exp44 direct-backing-update write path as the only commit path.
- Keep the Exp46 fused read paths unchanged.
- Do not add a new overlay, a new page format, or controller-local retry metadata.
- Use Tier B only for bounded exact preview work on compressed backing before commit.
- Start only with `point increment word` and `compare-and-swap`.
- If the Tier B preview shows no exact page change, keep the page on compressed backing and skip the commit attempt.
- If the preview shows a real change, hand off to the unchanged Exp44 direct update commit path.

## Model budgets
- `controller_rotation_mix_72`: reuse Exp30 slot budget `28` and derive hot window budget `7`.
- `controller_crossfire_mix_96`: reuse Exp30 slot budget `32` and derive hot window budget `8`.
- `controller_full_stack_mix_120`: reuse Exp30 slot budget `40` and derive hot window budget `10`.

## Metrics
- exact read and write correctness
- effective capacity multiplier
- time-weighted compressed-backing bytes resident
- time-weighted total resident bytes
- fraction accesses served while compressed backing
- Tier B fused-op hit fraction
- Tier B RMW preview hit fraction
- bytes touched proxy
- write amplification proxy
- hot-materialization count
- hot-window demotion count and rate
- compressed-backing update success rate
- compressed-backing direct-update success rate
- compressed-backing recompress success rate
- format promotion rate

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp42 `1.282x`, Exp43 `1.282x`, Exp44 `1.423x`, Exp46 `1.423x`, Exp47 `1.423x`.
- `controller_rotation_mix_72` / spill16: Exp42 `1.282x`, Exp43 `1.29x`, Exp44 `1.462x`, Exp46 `1.462x`, Exp47 `1.462x`, Exp47 minus Exp46 `+0.000x`, same-model spill16 minus spill14 `+0.039x`.
- `controller_crossfire_mix_96` / spill14: Exp42 `1.255x`, Exp43 `1.28x`, Exp44 `1.395x`, Exp46 `1.395x`, Exp47 `1.395x`.
- `controller_crossfire_mix_96` / spill16: Exp42 `1.255x`, Exp43 `1.289x`, Exp44 `1.436x`, Exp46 `1.436x`, Exp47 `1.436x`, Exp47 minus Exp46 `+0.000x`, same-model spill16 minus spill14 `+0.041x`.
- `controller_full_stack_mix_120` / spill14: Exp42 `1.264x`, Exp43 `1.317x`, Exp44 `1.458x`, Exp46 `1.458x`, Exp47 `1.458x`.
- `controller_full_stack_mix_120` / spill16: Exp42 `1.264x`, Exp43 `1.32x`, Exp44 `1.475x`, Exp46 `1.475x`, Exp47 `1.475x`, Exp47 minus Exp46 `+0.000x`, same-model spill16 minus spill14 `+0.017x`.

## What Changed Versus Exp46
- `controller_rotation_mix_72`: compressed-backing served fraction moved from `0.718` to `0.718`, Tier B hit fraction moved from `0.296` to `0.575`, and Tier B RMW preview hit fraction moved from `0.0` to `0.28`.
- `controller_rotation_mix_72`: hot-materializations moved from `0` to `0`, hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_rotation_mix_72`: bytes touched moved from `735884` to `735884`, with Exp47 backing-update success `1.0`, direct `0.986`, recompress `0.014`.
- `controller_crossfire_mix_96`: compressed-backing served fraction moved from `0.649` to `0.649`, Tier B hit fraction moved from `0.268` to `0.52`, and Tier B RMW preview hit fraction moved from `0.0` to `0.251`.
- `controller_crossfire_mix_96`: hot-materializations moved from `0` to `0`, hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_crossfire_mix_96`: bytes touched moved from `973212` to `973212`, with Exp47 backing-update success `1.0`, direct `0.987`, recompress `0.013`.
- `controller_full_stack_mix_120`: compressed-backing served fraction moved from `0.665` to `0.665`, Tier B hit fraction moved from `0.277` to `0.533`, and Tier B RMW preview hit fraction moved from `0.0` to `0.256`.
- `controller_full_stack_mix_120`: hot-materializations moved from `0` to `0`, hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_full_stack_mix_120`: bytes touched moved from `1203222` to `1203222`, with Exp47 backing-update success `1.0`, direct `0.984`, recompress `0.016`.

## Observed limits or regressions
- No new guarded spill16 failure mode appeared in the Tier B RMW preview model.

## Conservative Conclusion
Tier B RMW preview is an honest next write-side test on top of Exp46, but it did not clear the bar to become the next kept architecture step.
The new model kept the Exp46 deployment shape, page families, and commit path fixed, so any gain or failure here is a clean architecture signal about whether write-side Tier B preview is enough.

**What did we learn that changes the next experiment?**
The next missing idea is `widen Tier B write-side preview coverage inside the current page families`.
