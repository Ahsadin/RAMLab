# Experiment 58 Report — 2026-03-27

## Plain-Language Summary
Exp58 keeps Exp55 frozen and reruns only the Compresso comparison path on the unchanged long pools.
The Compresso proxy now has a bounded metadata-cache model, BPC-aligned 0/8/32/64 bins, and a stricter shrink-repack trigger tied to metadata-cache eviction.

## Hypothesis
If the remaining Compresso gap is mostly adapter quality rather than a real comparator gap, then tightening metadata caching, size bins, and repack policy should materially change the exact-tier row on the unchanged long pools.

## Design
- Keep Exp55 frozen and load its unchanged spill16 baseline rows.
- Improve only the Compresso path with a bounded 2KiB metadata cache, BPC-aligned size bins, and eviction-driven shrink repacks.
- Reuse the existing Exp30 long pools and Exp49 working-set harness without changing the pool surface.

## Head-To-Head Table
- `controller_crossfire_mix_96`: Exp55 `1.436x` / `947798` bytes / `21` full-page-materializations; COMPRESSO `1.304x` / `1048376` / `0`.
- `controller_full_stack_mix_120`: Exp55 `1.475x` / `1171056` bytes / `32` full-page-materializations; COMPRESSO `1.320x` / `1295632` / `0`.
- `controller_rotation_mix_72`: Exp55 `1.462x` / `714704` bytes / `18` full-page-materializations; COMPRESSO `1.307x` / `796904` / `0`.

## Required Metrics
- `EXP55` / exact `True` / capacity `1.436x` to `1.475x` / bytes `2833558` / full-page-materializations `71` / direct-update `yes` / fused-operators `yes_tier_b` / deterministic lookup `yes`.
- `COMPRESSO` / exact `True` / capacity `1.304x` to `1.320x` / bytes `3140912` / full-page-materializations `0` / direct-update `limited` / fused-operators `no` / deterministic lookup `no`.

## Adapter Limitations
- `compresso_metadata_cache_is_small_lru_proxy`: The metadata cache is modeled as a bounded 2KiB LRU proxy with 64B compressed entries and 32B raw entries rather than a hardware-specific cache tied to actual TLB structure. Impact: Second-order movement-cost variance; unlikely to reverse a stable capacity crossover by itself.
- `compresso_bpc_bins_are_proxy_classes`: The adapter now uses BPC-aligned 0/8/32/64 bins, but the exact bit-plane codec is still approximated by a conservative delta-and-byte-plane classifier rather than a paper-faithful BPC encoder. Impact: Narrower than Exp57 and mainly affects where a line lands inside the published size bins.
- `compresso_growth_path_keeps_bounded_inflation_room`: Overflow growth still uses bounded inflation-room slots and chunk expansion instead of modeling Compresso's full page-overflow predictor and all reclaim heuristics. Impact: Mostly a write-path fidelity caveat; the remaining open question is narrower than the removed metadata-cache and repack-trigger gaps.

## Scorecard Movement
- `COMPRESSO`: `subsumed_with_evidence` — Exp58 tightened the Compresso proxy with a bounded metadata-cache model, BPC-aligned 0/8/32/64 bins, and eviction-driven shrink repacks; Exp55 is now non-worse on the unchanged long pools, so Compresso is closed as an evidence-backed subsumed proxy row.

## Conservative Conclusion
This closes the Compresso row as a bounded, evidence-backed proxy comparison. Exp55 remains exact and non-worse on the unchanged long pools after the last planned fidelity pass.

**What did we learn that changes the next experiment?**
With Compresso closed as a bounded proxy row, the next exact-tier experiment should move to the next named open gap instead of revisiting this adapter.
