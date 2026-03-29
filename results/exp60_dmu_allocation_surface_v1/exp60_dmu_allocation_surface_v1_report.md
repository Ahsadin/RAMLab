# Experiment 60 Report — 2026-03-27

## Plain-Language Summary
Exp60 keeps Exp55 frozen and closes the broad paper-only DMU comparison gap with the first bounded allocation-surface proxy on the unchanged long pools.
The proxy models DMU where it matters for this scorecard row: page-level materialize-on-access behavior, 64B size classes, packing-tail slack, translation/control-block overhead, and relocation pressure when size classes change.

## Hypothesis
If DMU's remaining gap is mainly about the allocation surface rather than a missing codec detail, then a bounded allocator-aware proxy should be enough to decide whether Exp55 is still non-worse on the unchanged long pools.

## Bounded DMU Model
- keep Exp55 frozen
- use raw-DEFLATE only as a bounded exact page-payload estimator for the DMU proxy
- round compressed pages to 64B allocation classes, then charge per-class tail slack across the pool
- charge 8B/page translation metadata and one 64B control block per pool
- materialize every compressed-page access to RAW, then recompress only on eviction from the bounded hot set
- count a relocation whenever a dirty page returns to a different allocation class or stops being compressible

## Head-To-Head Table
- `controller_crossfire_mix_96`: Exp55 `1.436x` / `947798` bytes / `0` hot-materializations; DMU `1.905x` / `34995368` / `4034` / relocations `56` / avg-tail-slack `74594.891`B.
- `controller_full_stack_mix_120`: Exp55 `1.475x` / `1171056` bytes / `0` hot-materializations; DMU `1.955x` / `43379976` / `5046` / relocations `70` / avg-tail-slack `86413.712`B.
- `controller_rotation_mix_72`: Exp55 `1.462x` / `714704` bytes / `0` hot-materializations; DMU `1.690x` / `27198800` / `3064` / relocations `35` / avg-tail-slack `68759.062`B.

## Required Metrics
- `EXP55` / exact `True` / capacity `1.436x` to `1.475x` / bytes `2833558` / hot-materializations `0` / relocations `0` / direct-update `yes` / fused-operators `yes_tier_b` / deterministic lookup `yes`.
- `DMU` / exact `True` / capacity `1.690x` to `1.955x` / bytes `105574144` / hot-materializations `12144` / relocations `161` / direct-update `no` / fused-operators `no` / deterministic lookup `no`.

## Adapter Limitations
- `dmu_underlying_codec_is_proxy`: The bounded Exp60 proxy uses raw-DEFLATE page payloads to create page-size variance and recompression pressure; it does not implement the paper's FPGA compressor datapath or its exact TMCC LZ engine. Impact: Could move absolute capacity up or down, but it does not hide allocator slack, relocation pressure, or full-page materialization costs.
- `dmu_free_list_state_is_packed_not_explicit`: The proxy models 64B ZSMalloc-like size classes and per-class tail slack, but it does not simulate each individual free-list mutation or borrow/return event inside the controller. Impact: Conservative on allocator slack, but not a cycle-accurate fragmentation model.
- `dmu_fault_handler_not_modeled`: Exp60 models size-change relocations and materialize-on-access behavior, but not the full compressed-memory-fault grace allocation, cgroup throttling, or spill handler policy from the paper. Impact: Leaves QoS and out-of-budget recovery outside scope; the comparison is about first-order allocation pressure on the unchanged long pools.

## Scorecard Movement
- `DMU`: `open_gap` — Exp60 converted DMU from a paper-only row into a bounded allocation-surface proxy, but `controller_crossfire_mix_96`, `controller_full_stack_mix_120`, `controller_rotation_mix_72` still leaves DMU ahead of Exp55 on effective capacity after accounting for size classes, packing-tail slack, translation metadata, and size-change relocations. The remaining DMU gap is now a real exact-tier system gap on this benchmark surface, not just a missing literature row.

## Conservative Conclusion
This first honest allocation-surface pass is enough to say the remaining DMU issue is a real exact-tier system gap on this benchmark surface. It should not get another proxy-polish pass.

**What did we learn that changes the next experiment?**
Stop polishing DMU. The next exact-tier step should move to DyLeCT or to a redesign aimed directly at any still-open exact-tier system gap.
