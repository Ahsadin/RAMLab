# Experiment 46 Report — 2026-03-27

## Plain-Language Summary
1. Did Tier B fused decode+op improve on Exp44? Yes. The Exp44 capacity win stayed intact and fused reads cut real compressed-backing read cost.
2. Progress level: strong narrow progress.
3. What worked in simple words? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact in the new model, reached `1.462x` on `controller_rotation_mix_72`, reached `1.475x` on `controller_full_stack_mix_120`, and hit the fused Tier B read path in `3` of `3` long pools.
4. Why does this matter? The read path can now stay exact on compressed backing and touch fewer bytes before any RAW materialization is needed.
5. What is still broken? Bytes touched only improved in `3` of `3` pools, so the read-side Tier B coverage is still narrower than we want.

## Hypothesis
If Exp44 recovered the right deployment and write path, then the next smallest architecture improvement should be read-side operator efficiency: keep the Exp44 direct backing-update write path fixed, and add Tier B fused decode+op reads on compressed backing for point read word and equality first match so bytes touched can drop without full RAW materialization.

## Design
- Keep the Exp44 deployment model fixed.
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL14` and `IRREGULAR_LINE_V6_SPILL16` fixed.
- Compare directly against Exp42 `BYTE_GAIN_ADMISSION_V1`, Exp43 `BACKING_COMPRESSED_WORKING_SET_V1`, and Exp44 `BACKING_DIRECT_UPDATE_V1`.
- Reuse the Exp30 long pools and schedules unchanged.
- Keep the Exp44 compressed-backing plus bounded hot-window model and direct-backing-update write path unchanged.
- Do not add a new overlay, a new page format, or controller-local retry metadata.
- Use Tier B fused decode+op only when the backing page is compressed and the read can stay exact.
- Start only with `point read word` and `equality first match` on compressed backing.
- When the path cannot use Tier B safely, fall back to the existing exact read path.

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
- bytes touched proxy
- write amplification proxy
- hot-materialization count
- hot-window demotion count and rate
- compressed-backing update success rate
- compressed-backing direct-update success rate
- compressed-backing recompress success rate
- format promotion rate

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp42 `1.282x`, Exp43 `1.282x`, Exp44 `1.423x`, Exp46 `1.423x`.
- `controller_rotation_mix_72` / spill16: Exp42 `1.282x`, Exp43 `1.29x`, Exp44 `1.462x`, Exp46 `1.462x`, Exp46 minus Exp44 `+0.000x`, same-model spill16 minus spill14 `+0.039x`.
- `controller_crossfire_mix_96` / spill14: Exp42 `1.255x`, Exp43 `1.28x`, Exp44 `1.395x`, Exp46 `1.395x`.
- `controller_crossfire_mix_96` / spill16: Exp42 `1.255x`, Exp43 `1.289x`, Exp44 `1.436x`, Exp46 `1.436x`, Exp46 minus Exp44 `+0.000x`, same-model spill16 minus spill14 `+0.041x`.
- `controller_full_stack_mix_120` / spill14: Exp42 `1.264x`, Exp43 `1.317x`, Exp44 `1.458x`, Exp46 `1.458x`.
- `controller_full_stack_mix_120` / spill16: Exp42 `1.264x`, Exp43 `1.32x`, Exp44 `1.475x`, Exp46 `1.475x`, Exp46 minus Exp44 `+0.000x`, same-model spill16 minus spill14 `+0.017x`.

## What Changed Versus Exp44
- `controller_rotation_mix_72`: compressed-backing served fraction moved from `0.718` to `0.718`, while Tier B hit fraction moved from `0.0` to `0.296`.
- `controller_rotation_mix_72`: hot-materializations moved from `0` to `0`, hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_rotation_mix_72`: bytes touched moved from `751056` to `735884`, with Exp46 backing-update success `1.0`, direct `0.986`, recompress `0.014`.
- `controller_crossfire_mix_96`: compressed-backing served fraction moved from `0.649` to `0.649`, while Tier B hit fraction moved from `0.0` to `0.268`.
- `controller_crossfire_mix_96`: hot-materializations moved from `0` to `0`, hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_crossfire_mix_96`: bytes touched moved from `989908` to `973212`, with Exp46 backing-update success `1.0`, direct `0.987`, recompress `0.013`.
- `controller_full_stack_mix_120`: compressed-backing served fraction moved from `0.665` to `0.665`, while Tier B hit fraction moved from `0.0` to `0.277`.
- `controller_full_stack_mix_120`: hot-materializations moved from `0` to `0`, hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_full_stack_mix_120`: bytes touched moved from `1221238` to `1203222`, with Exp46 backing-update success `1.0`, direct `0.984`, recompress `0.016`.

## Observed limits or regressions
- No new guarded spill16 failure mode appeared in the Tier B fused-read model.

## Conservative Conclusion
Tier B fused decode+op is the next kept read-side efficiency improvement on top of Exp44.
The new model kept the Exp44 deployment shape, page families, and write path fixed, so any gain or failure here is a clean architecture signal about whether read-side Tier B efficiency is enough.

**What did we learn that changes the next experiment?**
Tier B fused decode+op was enough to justify staying on the same deployment model and widening the operator-side work.
