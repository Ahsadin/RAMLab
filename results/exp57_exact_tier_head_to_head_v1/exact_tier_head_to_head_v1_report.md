# Experiment 57 Report — 2026-03-27

## Plain-Language Summary
Exp57 keeps Exp55 frozen and runs the first exact-tier head-to-head pack on the unchanged long pools.
LCP is modeled as a runnable fixed-slot-plus-exception adapter. COMPRESSO is modeled as a bounded LinePack proxy with chunk-rounded capacity and inflation-room growth.

## Hypothesis
If Exp55's kept baseline truly subsumes the strongest exact-tier compressed-memory comparators on RAMLab's benchmark surface, then it should stay exact and non-worse on the unchanged long pools against a runnable LCP path and a bounded Compresso proxy.

## Design
- Keep Exp55 frozen and load its existing spill16 baseline rows without changing the family or controller behavior.
- Run LCP through a dedicated runnable adapter with deterministic fixed-slot lookup and explicit exception storage.
- Run Compresso through a bounded proxy with four LinePack bins, 64B per-page metadata, 512B chunk-rounded residency, split-access penalty, and inflation-room growth.
- Use the unchanged Exp30 long pools and the existing Exp49 working-set harness for all comparisons.

## Head-To-Head Table
- `controller_crossfire_mix_96`: Exp55 `1.436x` / `947798` bytes / `0` hot-materializations; LCP `1.588x` / `1480656` / `0`; COMPRESSO `1.509x` / `1420464` / `0`.
- `controller_full_stack_mix_120`: Exp55 `1.475x` / `1171056` bytes / `0` hot-materializations; LCP `1.637x` / `1743992` / `0`; COMPRESSO `1.536x` / `1761376` / `0`.
- `controller_rotation_mix_72`: Exp55 `1.462x` / `714704` bytes / `0` hot-materializations; LCP `1.612x` / `1138624` / `0`; COMPRESSO `1.537x` / `1103768` / `0`.

## Required Metrics
- `COMPRESSO` / exact `True` / capacity `1.509x` to `1.537x` / bytes `4285608` / full-page-materializations `0` / direct-update `limited` / fused-operators `no` / deterministic lookup `no`.
- `EXP55` / exact `True` / capacity `1.436x` to `1.475x` / bytes `2833558` / full-page-materializations `71` / direct-update `yes` / fused-operators `yes_tier_b` / deterministic lookup `yes`.
- `LCP` / exact `True` / capacity `1.588x` to `1.637x` / bytes `4363272` / full-page-materializations `329` / direct-update `limited` / fused-operators `no` / deterministic lookup `yes`.

## Adapter Limitations
- `LCP` / `lcp_current_slot_only_updates`: The runnable LCP adapter models fixed-slot data plus explicit exceptions, but it only allows bounded direct updates when a line stays within the current slot or an already-allocated exception slot; slot-size retargeting requires full repack. Impact: Conservative on write-path cost and promotion pressure.
- `COMPRESSO` / `compresso_no_metadata_cache_model`: The Compresso adapter does not model the metadata cache, so every compressed access pays explicit metadata bytes and cannot benefit from metadata hit-rate optimizations. Impact: Conservative on Compresso movement cost.
- `COMPRESSO` / `compresso_proxy_uses_current_line_encoder`: The proxy uses RAMLab's current 64B delta-line encoder and four quantized LinePack bins instead of Compresso's BPC implementation and published size classes. Impact: Compression ratio can differ in either direction depending on page shape.
- `COMPRESSO` / `compresso_repacking_is_forced_only`: The proxy only repacks on forced overflow rather than modeling Compresso's dynamic metadata-guided repack trigger and reclaim policy. Impact: Likely conservative on recovered capacity and optimistic on avoided repack traffic.

## Scorecard Movement
- `LCP`: `open_gap` — Exp57 narrowed LCP to a runnable adapter, but at least one unchanged long pool still leaves a metric crossover against the deterministic fixed-slot-plus-exception path.
- `COMPRESSO`: `open_gap` — Exp57 reduced Compresso to a bounded proxy with LinePack, chunk allocation, and inflation-room behavior, but metadata-cache, BPC-specific compression, and repack-policy details still keep at least one comparison axis open.

## Conservative Conclusion
LCP is no longer a vague paper-only gap, but the runnable adapter still leaves at least one metric crossover on the unchanged long pools.
Compresso remains open, but only in a narrower form tied to the remaining proxy limitations rather than a missing head-to-head row.

**What did we learn that changes the next experiment?**
The exact tier is now partially grounded by runnable/proxy rows, so the next experiment should either close the remaining Compresso-specific proxy caveats or move to the next mandatory exact-tier gap instead of returning to internal-only tuning.
