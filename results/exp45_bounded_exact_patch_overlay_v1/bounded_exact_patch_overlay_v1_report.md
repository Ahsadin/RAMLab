# Experiment 45 Report — 2026-03-26

## Plain-Language Summary
1. Did the bounded overlay improve spill14 without hurting spill16? Partly. The overlay rescued some spill14 writes, but the gain was too narrow to call a new kept step.
2. Progress level: partial progress.
3. What worked in simple words? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact in the new model, reached `1.462x` on `controller_rotation_mix_72`, reached `1.475x` on `controller_full_stack_mix_120`, kept spill16 within the Exp44 tolerance in `3` of `3` long pools, and improved spill14 capacity in `3` of `3` pools.
4. Why does this matter? The overlay only appears after the Exp44 direct path fails closed, so any win here is a clean signal about whether a tiny bounded exact buffer can rescue the remaining spill14 writes.
5. What is still broken? Spill16 still only beat spill14 by `+0.000x` to `+0.001x`, so the family gap is still narrower than we want.

## Hypothesis
If Exp44 found the right exact write path, then the next smallest honest step is a tiny bounded exact overlay: keep the Exp44 direct backing-update path first, and only allocate a bounded line overlay when that direct compressed path fails closed.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed and `IRREGULAR_LINE_V6_SPILL14` fixed.
- Compare against Exp42 `BYTE_GAIN_ADMISSION_V1`, Exp43 `BACKING_COMPRESSED_WORKING_SET_V1`, and Exp44 `BACKING_DIRECT_UPDATE_V1` directly.
- Reuse the Exp30 long pools and schedules unchanged.
- Keep the Exp44 compressed-backing plus bounded hot-window deployment model.
- Keep the Exp44 direct-backing update path as the first write attempt.
- Add a two-line bounded exact overlay on compressed backing only after the Exp44 direct path fails closed.
- Reads consult the overlay first when it exists; point reads can hit the overlay directly, and equality reads rebuild the exact effective page view.
- Overlay overflow or unsafe cases fail closed to the existing RAW hot-copy path.

## Model budgets
- `controller_rotation_mix_72`: reuse Exp30 slot budget `28` and derive hot window budget `7`.
- `controller_crossfire_mix_96`: reuse Exp30 slot budget `32` and derive hot window budget `8`.
- `controller_full_stack_mix_120`: reuse Exp30 slot budget `40` and derive hot window budget `10`.

## Metrics
- exact read and write correctness
- effective capacity multiplier
- time-weighted compressed-backing bytes resident
- time-weighted overlay bytes resident
- time-weighted total resident bytes
- fraction accesses served while compressed backing
- direct backing-update success rate
- overlay hit, allocation, and overflow rates
- hot-materialization count and hot-window demotion rate
- bytes touched proxy
- write amplification proxy
- format promotion rate

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp42 `1.282x`, Exp43 `1.282x`, Exp44 `1.423x`, Exp45 `1.461x`, Exp45 minus Exp44 `+0.038x`.
- `controller_rotation_mix_72` / spill16: Exp42 `1.282x`, Exp43 `1.29x`, Exp44 `1.462x`, Exp45 `1.462x`, Exp45 minus Exp44 `+0.000x`, same-model spill16 minus spill14 `+0.001x`.
- `controller_crossfire_mix_96` / spill14: Exp42 `1.255x`, Exp43 `1.28x`, Exp44 `1.395x`, Exp45 `1.435x`, Exp45 minus Exp44 `+0.040x`.
- `controller_crossfire_mix_96` / spill16: Exp42 `1.255x`, Exp43 `1.289x`, Exp44 `1.436x`, Exp45 `1.436x`, Exp45 minus Exp44 `+0.000x`, same-model spill16 minus spill14 `+0.001x`.
- `controller_full_stack_mix_120` / spill14: Exp42 `1.264x`, Exp43 `1.317x`, Exp44 `1.458x`, Exp45 `1.475x`, Exp45 minus Exp44 `+0.017x`.
- `controller_full_stack_mix_120` / spill16: Exp42 `1.264x`, Exp43 `1.32x`, Exp44 `1.475x`, Exp45 `1.475x`, Exp45 minus Exp44 `+0.000x`, same-model spill16 minus spill14 `+0.000x`.

## Spill14 Rescue Path
- `controller_rotation_mix_72`: spill14 hot-materializations moved from `9` to `0`, demotion rate moved from `0.001` to `0.0`, and bytes touched moved from `893435` to `895267`.
- `controller_rotation_mix_72`: spill14 overlay hit `0.021`, allocation `0.007`, overflow `0.0`.
- `controller_crossfire_mix_96`: spill14 hot-materializations moved from `14` to `0`, demotion rate moved from `0.001` to `0.0`, and bytes touched moved from `1214079` to `1149879`.
- `controller_crossfire_mix_96`: spill14 overlay hit `0.01`, allocation `0.006`, overflow `0.0`.
- `controller_full_stack_mix_120`: spill14 hot-materializations moved from `7` to `0`, demotion rate moved from `0.0` to `0.0`, and bytes touched moved from `1321851` to `1324813`.
- `controller_full_stack_mix_120`: spill14 overlay hit `0.007`, allocation `0.003`, overflow `0.0`.

## Spill16 Fast Path Check
- `controller_rotation_mix_72`: spill16 compressed-served fraction moved from `0.718` to `0.718`, hot-materializations moved from `0` to `0`, and hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_rotation_mix_72`: spill16 bytes touched moved from `751056` to `751056`, direct-backing success stayed at `0.986`, overall backing-update success `1.0`, overlay hit `0.0`, allocation `0.0`, overflow `0.0`.
- `controller_crossfire_mix_96`: spill16 compressed-served fraction moved from `0.649` to `0.649`, hot-materializations moved from `0` to `0`, and hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_crossfire_mix_96`: spill16 bytes touched moved from `989908` to `989908`, direct-backing success stayed at `0.987`, overall backing-update success `1.0`, overlay hit `0.0`, allocation `0.0`, overflow `0.0`.
- `controller_full_stack_mix_120`: spill16 compressed-served fraction moved from `0.665` to `0.665`, hot-materializations moved from `0` to `0`, and hot-window demotion rate moved from `0.0` to `0.0`.
- `controller_full_stack_mix_120`: spill16 bytes touched moved from `1221238` to `1221238`, direct-backing success stayed at `0.984`, overall backing-update success `1.0`, overlay hit `0.0`, allocation `0.0`, overflow `0.0`.

## Observed limits or regressions
- No new guarded spill16 failure mode appeared in the overlay model.

## Conservative Conclusion
A tiny bounded exact overlay is an honest next test on top of Exp44, but it did not clear the bar to become the next kept step.
Exp45 kept the Exp44 deployment shape, routing, and page families fixed, so any gain or failure here is a clean architecture signal about whether a bounded exact overlay is enough.

**What did we learn that changes the next experiment?**
The next missing idea is `Tier B fused decode+op work`.
