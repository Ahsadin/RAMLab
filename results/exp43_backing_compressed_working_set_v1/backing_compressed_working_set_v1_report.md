# Experiment 43 Report — 2026-03-26

## Plain-Language Summary
1. Did the backing-compressed working-set model recover real RAM relief? Yes. Keeping compressed backing alive and only promoting a small hot RAW window recovered a real gain over the byte-gain controller.
2. Progress level: strong narrow progress.
3. What worked in simple words? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact in the new model, reached `1.29x` on `controller_rotation_mix_72`, and reached `1.32x` on `controller_full_stack_mix_120` while keeping compressed backing resident.
4. Why does this matter? The page no longer has to lose all compressed value when it leaves the small hot RAW window; the backing format stays in place and only the working copy gets demoted.
5. What is still broken? The deployment pivot improved RAM relief, but spill16-vs-spill14 separation is still narrower than we want.

## Hypothesis
If the current deployment model is the real blocker, then keeping compressible pages in compressed backing state and using only a small bounded RAW hot window for mutated working copies should preserve more live compressed residency than the Exp42 byte-gain controller, without losing exactness.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Reuse the Exp30 long pools and schedules unchanged.
- Reproduce the Exp42 `BYTE_GAIN_ADMISSION_V1` baseline exactly before judging the new model.
- Start compressible pages in compressed backing state instead of starting every page in RAW controller state.
- Let direct reads use compressed backing when possible.
- On writes to routed non-RAW pages, materialize a RAW hot working copy in a small bounded hot window.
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
- fraction accesses served while compressed
- fraction accesses served from the hot window
- demotion recompress success rate
- controller eviction rate
- format promotion rate
- bytes touched proxy
- write amplification proxy

## Pool comparison for guarded spill16
- `controller_rotation_mix_72`: Exp42 byte-gain `1.282x` vs backing-working-set `1.29x` (`+0.008x`), same-model spill16 minus spill14 `+0.008x`.
- `controller_crossfire_mix_96`: Exp42 byte-gain `1.255x` vs backing-working-set `1.289x` (`+0.034x`), same-model spill16 minus spill14 `+0.009x`.
- `controller_full_stack_mix_120`: Exp42 byte-gain `1.264x` vs backing-working-set `1.32x` (`+0.056x`), same-model spill16 minus spill14 `+0.003x`.

## What changed versus the byte-gain controller
- `controller_rotation_mix_72`: direct compressed-hit fraction moved from `0.394` to `0.236`, while the hot window served `0.481` of accesses.
- `controller_rotation_mix_72`: eviction pressure moved from byte-gain controller rate `0.004` to hot-window demotion rate `0.37`.
- `controller_crossfire_mix_96`: direct compressed-hit fraction moved from `0.338` to `0.221`, while the hot window served `0.428` of accesses.
- `controller_crossfire_mix_96`: eviction pressure moved from byte-gain controller rate `0.005` to hot-window demotion rate `0.306`.
- `controller_full_stack_mix_120`: direct compressed-hit fraction moved from `0.369` to `0.235`, while the hot window served `0.43` of accesses.
- `controller_full_stack_mix_120`: eviction pressure moved from byte-gain controller rate `0.006` to hot-window demotion rate `0.323`.

## Observed limits or regressions
- `controller_crossfire_mix_96` / `exp28_irregular_spill13_seed13`: `hot_window_eviction_thrash` first appeared at access `220`.
- `controller_crossfire_mix_96` / `exp28_irregular_spill13_seed7`: `hot_window_eviction_thrash` first appeared at access `221`.
- `controller_crossfire_mix_96` / `exp28_irregular_spill14_seed1`: `hot_window_eviction_thrash` first appeared at access `222`.
- `controller_crossfire_mix_96` / `exp28_irregular_spill14_seed11`: `hot_window_eviction_thrash` first appeared at access `223`.
- `controller_crossfire_mix_96` / `exp28_irregular_spill14_seed13`: `hot_window_eviction_thrash` first appeared at access `231`.
- `controller_crossfire_mix_96` / `exp28_irregular_spill14_seed7`: `hot_window_eviction_thrash` first appeared at access `232`.

## Conservative Conclusion
The deployment-model pivot recovered a real RAM-relief gain and is the new main controller path.
The new model kept compressible pages in compressed backing and only paid RAW duplication inside a bounded hot window, so it changed the memory picture in a real architectural way instead of another local admission trick.

**What did we learn that changes the next experiment?**
A stronger result came from changing the deployment model, not from another controller-local heuristic.
