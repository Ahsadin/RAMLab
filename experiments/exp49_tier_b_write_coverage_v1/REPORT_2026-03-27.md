# Experiment 49 Report — 2026-03-27

## Plain-Language Summary
1. Did widened Tier B write coverage improve on Exp48? Yes. The Exp48 capacity win stayed intact and wider write coverage cut real compressed-backing write cost beyond Exp48.
2. Progress level: strong narrow progress.
3. What worked in simple words? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact in the new model, reached `1.462x` on `controller_rotation_mix_72`, reached `1.475x` on `controller_full_stack_mix_120`, and hit the widened Tier B write path in `3` of `3` long pools.
4. Why does this matter? Point writes can now join increment and compare-and-swap on the exact bounded fused commit path, so this tests the main remaining small write-side Tier B extension without changing the winning architecture.
5. What is still broken? Spill14 dirty demotion fallback still remains on adversarial irregular pages, so this is a real write-side efficiency win, not a spill14 rescue.

## Hypothesis
If Exp46 proved that Tier B read-side work can lower bytes touched without losing the Exp44 capacity win, and Exp48 proved fused write-side commit can help, then the main remaining small Tier B write-side test should be wider operator coverage: keep the Exp44 direct backing-update commit path, the Exp46 fused read path, and the Exp48 fused write path fixed, then add `point write word` to the bounded exact fused commit coverage so the remaining long-pool write operator can avoid duplicated compressed-backing work when it stays exact and bounded.

## Design
- Keep the Exp48 deployment model fixed.
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL14` and `IRREGULAR_LINE_V6_SPILL16` fixed.
- Compare directly against Exp42 `BYTE_GAIN_ADMISSION_V1`, Exp43 `BACKING_COMPRESSED_WORKING_SET_V1`, Exp44 `BACKING_DIRECT_UPDATE_V1`, Exp46 `TIER_B_FUSED_DECODE_OP_V1`, Exp47 `TIER_B_RMW_PREVIEW_V1`, and Exp48 `TIER_B_WRITE_FUSED_COMMIT_V1`.
- Reuse the Exp30 long pools and schedules unchanged.
- Keep the Exp44 direct-backing-update write path as the only commit path.
- Keep the Exp46 fused read paths unchanged and the Exp48 fused write path unchanged where it already applies.
- Do not add a new overlay, a new page format, or controller-local retry metadata.
- Use Tier B only for bounded exact fused write-side work on compressed backing before and during commit.
- Widen the covered write set to `point write word` while preserving `point increment word` and `compare-and-swap`.
- If the Tier B preview shows no exact page change, keep the page on compressed backing and skip the commit attempt.
- If the preview shows a real change and the routed direct update path stays bounded, reuse the preview during direct compressed commit.
- If the fused direct path cannot stay exact and bounded, fail closed to the unchanged Exp44 direct update path.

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
- Tier B write-fused hit fraction
- bytes touched proxy
- write amplification proxy
- hot-materialization count
- hot-window demotion count and rate
- compressed-backing update success rate
- compressed-backing direct-update success rate
- compressed-backing recompress success rate
- format promotion rate

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp42 `1.282x`, Exp43 `1.282x`, Exp44 `1.423x`, Exp46 `1.423x`, Exp47 `1.423x`, Exp48 `1.423x`, Exp49 `1.423x`.
- `controller_rotation_mix_72` / spill16: Exp42 `1.282x`, Exp43 `1.29x`, Exp44 `1.462x`, Exp46 `1.462x`, Exp47 `1.462x`, Exp48 `1.462x`, Exp49 `1.462x`, Exp49 minus Exp48 `+0.000x`, same-model spill16 minus spill14 `+0.039x`.
- `controller_crossfire_mix_96` / spill14: Exp42 `1.255x`, Exp43 `1.28x`, Exp44 `1.395x`, Exp46 `1.395x`, Exp47 `1.395x`, Exp48 `1.395x`, Exp49 `1.395x`.
- `controller_crossfire_mix_96` / spill16: Exp42 `1.255x`, Exp43 `1.289x`, Exp44 `1.436x`, Exp46 `1.436x`, Exp47 `1.436x`, Exp48 `1.436x`, Exp49 `1.436x`, Exp49 minus Exp48 `+0.000x`, same-model spill16 minus spill14 `+0.041x`.
- `controller_full_stack_mix_120` / spill14: Exp42 `1.264x`, Exp43 `1.317x`, Exp44 `1.458x`, Exp46 `1.458x`, Exp47 `1.458x`, Exp48 `1.458x`, Exp49 `1.458x`.
- `controller_full_stack_mix_120` / spill16: Exp42 `1.264x`, Exp43 `1.32x`, Exp44 `1.475x`, Exp46 `1.475x`, Exp47 `1.475x`, Exp48 `1.475x`, Exp49 `1.475x`, Exp49 minus Exp48 `+0.000x`, same-model spill16 minus spill14 `+0.017x`.

## What Changed Versus Exp48
- `controller_rotation_mix_72`: compressed-backing served fraction moved from Exp48 `0.718` to Exp49 `0.718`.
- `controller_rotation_mix_72`: Tier B hit fraction moved from Exp48 `0.57` to Exp49 `0.712`, while write-side Tier B moved from Exp48 `0.275` to Exp49 `0.416`.
- `controller_rotation_mix_72`: hot-materializations moved from Exp48 `0` to Exp49 `0`, while hot-window demotion rate moved from Exp46 `0.0` and Exp47 `0.0` and Exp48 `0.0` to Exp49 `0.0`.
- `controller_rotation_mix_72`: bytes touched moved from Exp46 `735884`, Exp47 `735884`, and Exp48 `721906` to Exp49 `714704`, with Exp49 backing-update success `1.0`, direct `0.986`, recompress `0.014`.
- `controller_crossfire_mix_96`: compressed-backing served fraction moved from Exp48 `0.649` to Exp49 `0.649`.
- `controller_crossfire_mix_96`: Tier B hit fraction moved from Exp48 `0.515` to Exp49 `0.644`, while write-side Tier B moved from Exp48 `0.247` to Exp49 `0.375`.
- `controller_crossfire_mix_96`: hot-materializations moved from Exp48 `0` to Exp49 `0`, while hot-window demotion rate moved from Exp46 `0.0` and Exp47 `0.0` and Exp48 `0.0` to Exp49 `0.0`.
- `controller_crossfire_mix_96`: bytes touched moved from Exp46 `973212`, Exp47 `973212`, and Exp48 `956488` to Exp49 `947798`, with Exp49 backing-update success `1.0`, direct `0.987`, recompress `0.013`.
- `controller_full_stack_mix_120`: compressed-backing served fraction moved from Exp48 `0.665` to Exp49 `0.665`.
- `controller_full_stack_mix_120`: Tier B hit fraction moved from Exp48 `0.528` to Exp49 `0.659`, while write-side Tier B moved from Exp48 `0.251` to Exp49 `0.382`.
- `controller_full_stack_mix_120`: hot-materializations moved from Exp48 `0` to Exp49 `0`, while hot-window demotion rate moved from Exp46 `0.0` and Exp47 `0.0` and Exp48 `0.0` to Exp49 `0.0`.
- `controller_full_stack_mix_120`: bytes touched moved from Exp46 `1203222`, Exp47 `1203222`, and Exp48 `1182072` to Exp49 `1171056`, with Exp49 backing-update success `1.0`, direct `0.984`, recompress `0.016`.

## Observed limits or regressions
- No new guarded spill16 failure mode appeared in the widened Tier B write coverage model.
- Spill14 still shows the old adversarial irregular write-side failures: `backing_demotion_promotion`, `dirty_demotion_never_recovers`.

## Conservative Conclusion
Tier B write coverage is the next kept write-side efficiency improvement on top of Exp48.
The new model kept the Exp48 deployment shape, page families, and commit path fixed, so any gain or failure here is a clean architecture signal about whether wider write-side Tier B coverage is enough inside the current page families.

**What did we learn that changes the next experiment?**
Wider write-side Tier B coverage still has some headroom inside the current page families, but the remaining spill14 failures are still page-family write-path failures, not controller failures.
