# Experiment 30 Report — 2026-03-26

## Plain-Language Summary
1. Did the Exp29 winner survive the first controller-style study? Only partly. The controller loop preserved some of the spill16 gain, but the policy layer still exposed a meaningful new limit.
2. Progress level: partial progress.
3. What worked in simple words? `REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` stayed exact across all controller pools, reached `1.207x` on `controller_rotation_mix_72`, and still held `1.184x` on `controller_full_stack_mix_120` under sustained churn.
4. What still does not work? The controller layer still pays re-entry and eviction cost, and the older LRU-style active-slot budget slightly erased spill16's capacity edge at `controller_full_stack_mix_120` (`1.184x` vs `1.185x`, `-0.001x`) even though spill16 kept promotion rate `0.0` and recompress success `1.0`.
5. What is the honest conclusion? The old format cliff is gone, but this first controller policy still exposes a real controller-level limit: eviction thrash can erase the net spill16 advantage even when format promotions are fixed.

## Hypothesis
If the Exp29 spill16 winner is now broad enough to matter beyond static stack checks, then the same fixed routed stack should preserve exactness and a useful compressed-residency advantage even when pages are admitted on access, evicted under bounded controller pressure, and later recompressed under longer mixed-temperature traces.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.
- Compare only `RAW`, guarded spill14, checked spill16, and guarded spill16.
- Start pages in RAW controller state and admit them into their fixed routed format on access.
- When the active compressed set exceeds the pool budget, evict the least-recently-used compressed page back to RAW.
- After a RAW promotion or controller eviction, let the controller try to recompress the same routed format on the next access.
- Use larger pools than Exp29 and longer global traces than the earlier 128-step checks.

## Stress Pools
- `controller_rotation_mix_72`: slot budget `28`, global accesses `3072`, hot window `12`, warm window `24`. First controller-pressure mix: full Exp29 stack plus extra frontier pages under rotating hot-set pressure.
- `controller_crossfire_mix_96`: slot budget `32`, global accesses `4096`, hot window `16`, warm window `32`. Larger mixed pool with stronger frontier re-entry and boundary crossfire.
- `controller_full_stack_mix_120`: slot budget `40`, global accesses `5120`, hot window `20`, warm window `40`. Largest current controller pool with sustained churn and repeated hot-set turnover.

## Metrics
- exact read and write correctness
- compressed lifetime under controller re-entry
- effective capacity multiplier
- format promotion rate
- controller eviction rate
- recompress success rate
- cumulative bytes touched proxy
- cumulative write amplification proxy

## Failure modes
- the fixed stack loses exactness under controller admission or re-entry
- controller eviction thrash erases useful compressed lifetime
- the older spill14 baseline keeps re-promoting under sustained re-entry while spill16 does not
- guarded spill16 loses most of the checked spill16 gain under the same policy loop

## Observed wins
- `controller_rotation_mix_72`: guarded spill16 reached `1.207x`, `-0.001x` vs guarded spill14, zero format promotions, and recompress success `1.0`.
- `controller_crossfire_mix_96`: guarded spill16 reached `1.171x`, `-0.002x` vs guarded spill14, zero format promotions, and recompress success `1.0`.
- `controller_full_stack_mix_120`: guarded spill16 reached `1.184x`, `-0.001x` vs guarded spill14, zero format promotions, and recompress success `1.0`.

## New controller-level failures
- `controller_crossfire_mix_96`: guarded spill16 hit `controller_eviction_thrash` first at access `329`.
- `controller_full_stack_mix_120`: guarded spill16 hit `controller_eviction_thrash` first at access `348`.
- `controller_rotation_mix_72`: guarded spill16 hit `controller_eviction_thrash` first at access `305`.

## Observed limits or regressions
- `controller_rotation_mix_72`: checked spill16 stayed slightly stronger than guarded spill16 (`1.207x` vs `1.207x`), so selector guarding still costs some residency even after the format frontier is fixed.
- `controller_rotation_mix_72`: guarded spill16 also trailed guarded spill14 by `-0.001x` because the active-slot LRU policy kept re-entry pressure high and the extra spill headroom did not translate into a higher byte-level capacity proxy.
- `controller_crossfire_mix_96`: checked spill16 stayed slightly stronger than guarded spill16 (`1.171x` vs `1.171x`), so selector guarding still costs some residency even after the format frontier is fixed.
- `controller_crossfire_mix_96`: guarded spill16 also trailed guarded spill14 by `-0.002x` because the active-slot LRU policy kept re-entry pressure high and the extra spill headroom did not translate into a higher byte-level capacity proxy.
- `controller_full_stack_mix_120`: checked spill16 stayed slightly stronger than guarded spill16 (`1.184x` vs `1.184x`), so selector guarding still costs some residency even after the format frontier is fixed.
- `controller_full_stack_mix_120`: guarded spill16 also trailed guarded spill14 by `-0.001x` because the active-slot LRU policy kept re-entry pressure high and the extra spill headroom did not translate into a higher byte-level capacity proxy.
- `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14` still re-promotes the older frontier under controller churn; earliest recorded failure was `controller_crossfire_mix_96` / access `2364`.

## Conservative Conclusion
`REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16` does not yet survive controller-style stress strongly enough to matter, because the first active-slot LRU policy slightly erased its capacity edge even while it removed the old format re-promotions.
It stayed exact across all tested controller pools, kept zero format promotions and perfect recompress recovery, but widespread controller eviction thrash appeared in the larger pools and left guarded spill16 `-0.001x` to `-0.001x` behind guarded spill14 on capacity.

**What did we learn that changes the next experiment?**
