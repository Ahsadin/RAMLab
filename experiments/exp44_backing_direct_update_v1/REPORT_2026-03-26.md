# Experiment 44 Report — 2026-03-26

## Plain-Language Summary
1. Did direct backing updates improve on Exp43? Yes. The Exp43 deployment win stayed intact and the new write path cut real hot-copy cost.
2. Progress level: strong narrow progress.
3. What worked in simple words? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact in the new model, reached `1.462x` on `controller_rotation_mix_72`, reached `1.475x` on `controller_full_stack_mix_120`, and kept some writes on compressed backing in `3` of `3` long pools.
4. Why does this matter? A write can now stay on compressed backing first, so the system only pays RAW hot-copy cost when the bounded compressed path fails closed.
5. What is still broken? Spill16 kept only a modest same-model lead over spill14, from `+0.017x` to `+0.039x`, so family separation is still narrower than we want.

## Hypothesis
If Exp43 recovered the right deployment model, then the next smallest architecture improvement should be a write-path change: try the routed format's existing exact direct-update or in-family recompress path on compressed backing first, and only materialize a RAW hot copy when that bounded compressed path fails closed.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Compare against Exp42 `BYTE_GAIN_ADMISSION_V1` and Exp43 `BACKING_COMPRESSED_WORKING_SET_V1` directly.
- Reuse the Exp30 long pools and schedules unchanged.
- Keep the Exp43 compressed-backing plus bounded hot-window deployment model.
- Do not add controller-local retry metadata.
- Let direct reads use compressed backing when possible.
- On writes to compressed backing, first try the routed format's exact direct-update or in-family recompress path on backing itself.
- Keep the page on compressed backing when that write stays exact and compressed.
- Only materialize a RAW hot copy when the backing update path would promote to RAW or otherwise stop being a safe bounded compressed path.
- When the hot window is full, demote the least-recently-used hot copy back into compressed backing if possible; otherwise fall back to RAW backing.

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
- fraction accesses served from the hot window
- hot-materialization count
- hot-window demotion count and rate
- compressed-backing update success rate
- compressed-backing direct-update success rate
- compressed-backing recompress success rate
- demotion recompress success rate
- format promotion rate
- bytes touched proxy
- write amplification proxy

## Guarded Comparison
- `controller_rotation_mix_72` / spill14: Exp42 `1.282x`, Exp43 `1.282x`, Exp44 `1.423x`.
- `controller_rotation_mix_72` / spill16: Exp42 `1.282x`, Exp43 `1.29x`, Exp44 `1.462x`, Exp44 minus Exp43 `+0.172x`, same-model spill16 minus spill14 `+0.039x`.
- `controller_crossfire_mix_96` / spill14: Exp42 `1.255x`, Exp43 `1.28x`, Exp44 `1.395x`.
- `controller_crossfire_mix_96` / spill16: Exp42 `1.255x`, Exp43 `1.289x`, Exp44 `1.436x`, Exp44 minus Exp43 `+0.147x`, same-model spill16 minus spill14 `+0.041x`.
- `controller_full_stack_mix_120` / spill14: Exp42 `1.264x`, Exp43 `1.317x`, Exp44 `1.458x`.
- `controller_full_stack_mix_120` / spill16: Exp42 `1.264x`, Exp43 `1.32x`, Exp44 `1.475x`, Exp44 minus Exp43 `+0.155x`, same-model spill16 minus spill14 `+0.017x`.

## What Changed Versus Exp43
- `controller_rotation_mix_72`: compressed-backing served fraction moved from `0.236` to `0.718`, while hot-window served fraction moved from `0.481` to `0.0`.
- `controller_rotation_mix_72`: hot-materializations moved from `1144` to `0`, hot-window demotion rate moved from `0.37` to `0.0`.
- `controller_rotation_mix_72`: bytes touched moved from `12609995` to `751056`, with Exp44 backing-update success `1.0`, direct `0.986`, recompress `0.014`.
- `controller_crossfire_mix_96`: compressed-backing served fraction moved from `0.221` to `0.649`, while hot-window served fraction moved from `0.428` to `0.0`.
- `controller_crossfire_mix_96`: hot-materializations moved from `1260` to `0`, hot-window demotion rate moved from `0.306` to `0.0`.
- `controller_crossfire_mix_96`: bytes touched moved from `13961940` to `989908`, with Exp44 backing-update success `1.0`, direct `0.987`, recompress `0.013`.
- `controller_full_stack_mix_120`: compressed-backing served fraction moved from `0.235` to `0.665`, while hot-window served fraction moved from `0.43` to `0.0`.
- `controller_full_stack_mix_120`: hot-materializations moved from `1665` to `0`, hot-window demotion rate moved from `0.323` to `0.0`.
- `controller_full_stack_mix_120`: bytes touched moved from `18102736` to `1221238`, with Exp44 backing-update success `1.0`, direct `0.984`, recompress `0.016`.

## Observed limits or regressions
- No new guarded spill16 failure mode appeared in the backing-direct-update model.

## Conservative Conclusion
Direct backing updates are the next kept write-path improvement on top of Exp43.
The new model kept the Exp43 deployment shape and only changed the write path, so any gain or failure here is a clean architecture signal about whether exact backing-local updates are enough.

**What did we learn that changes the next experiment?**
Direct backing updates were enough to justify staying on the same deployment model and pushing the write path further.
