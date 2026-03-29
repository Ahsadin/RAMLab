# Experiment 61 Report — 2026-03-27

## Plain-Language Summary
Exp61 keeps Exp55 frozen and turns DyLeCT from a paper-only exact-tier row into the first bounded translation-surface proxy on the unchanged long pools.
The proxy isolates DyLeCT where it matters for this scorecard row: unified and pre-gathered translation metadata, translation-cache reach, ML0/ML1/ML2 remap behavior, and the full-page materialization cost of page-granular compressed memory.

## Hypothesis
If DyLeCT's remaining gap is mainly about compressed-memory translation rather than a missing codec detail, then a bounded translation-surface proxy should be enough to decide whether Exp55 is still non-worse on the unchanged long pools.

## Bounded DyLeCT Model
- keep Exp55 frozen
- reuse the frozen Exp55 exact compressed backing only to isolate translation-layer costs instead of introducing another codec variable
- charge one 8B unified CTE per page, one 2-bit pre-gathered short CTE per page, and one 5-bit access counter per page
- model a 128KB single CTE cache over 64B pre-gathered and unified translation blocks
- model ML0 short-translation placement as a bounded 3-way page-group policy with explicit promotion and demotion updates
- materialize compressed pages to RAW on access, then count ML0/ML1/ML2 translation updates when the page changes level

## Head-To-Head Table
- `controller_crossfire_mix_96`: Exp55 `1.436x` / `947798` bytes / `0` hot-materializations; DYLECT `1.358x` / `24739044` / `2238` / translation-metadata `852`B / translation-updates `11012`.
- `controller_full_stack_mix_120`: Exp55 `1.475x` / `1171056` bytes / `0` hot-materializations; DYLECT `1.387x` / `32951290` / `3054` / translation-metadata `1065`B / translation-updates `15031`.
- `controller_rotation_mix_72`: Exp55 `1.462x` / `714704` bytes / `0` hot-materializations; DYLECT `1.366x` / `22117144` / `2005` / translation-metadata `639`B / translation-updates `9867`.

## Required Metrics
- `EXP55` / exact `True` / capacity `1.436x` to `1.475x` / bytes `2833558` / hot-materializations `0` / translation-metadata `0B` / translation-updates `0` / direct-update `yes` / fused-operators `yes_tier_b` / deterministic lookup `yes`.
- `DYLECT` / exact `True` / capacity `1.358x` to `1.387x` / bytes `79807478` / hot-materializations `7297` / average translation-metadata `852.000B` / translation-updates `35910` / direct-update `no` / fused-operators `no` / deterministic lookup `no`.

## Adapter Limitations
- `dylect_underlying_codec_is_neutral_proxy`: Exp61 reuses the frozen Exp55 exact compressed backing only to isolate DyLeCT's translation-layer costs; it does not implement TMCC's codec or its exact compression ratio. Impact: Absolute capacity can move up or down, but the translation metadata footprint, cache reach, and remap costs are charged directly instead of being hidden inside codec choice.
- `dylect_cte_cache_is_flat_lru_proxy`: The 128KB DyLeCT CTE cache is modeled as a flat 64B-block LRU over pre-gathered and unified translation blocks, not as a cycle-accurate controller cache. Impact: Good enough for first-order translation reach and metadata traffic, but not a cycle-level latency model.
- `dylect_ml0_promotion_is_bounded_heuristic`: The ML1-to-ML0 policy uses a bounded 5-bit counter threshold and a 3-way page-group model rather than the paper's exact sampled promotion algorithm. Impact: Can move the exact ML0 hit rate slightly, but keeps short-translation conflicts and translation-update pressure explicit.

## Scorecard Movement
- `DYLECT`: `subsumed_with_evidence` — Exp61 added a bounded DyLeCT translation-surface proxy with an 8B unified CTE per page, a 2-bit pre-gathered short-CTE table, 5-bit access counters, a 128KB single CTE cache, and explicit ML0/ML1/ML2 translation-update counting. On the unchanged long pools, Exp55 stays non-worse on effective capacity, bytes touched, hot materialization, and promotion rate, so DyLeCT closes as evidence-backed subsumption.

## Conservative Conclusion
This first honest translation-surface pass was enough to close DyLeCT. Once its translation tables, CTE-cache behavior, and ML0/ML1/ML2 update costs are charged directly, Exp55 remains non-worse on the unchanged long pools.

**What did we learn that changes the next experiment?**
Stop polishing literature adapters. The exact tier is now mapped into closed rows plus the real remaining DMU system gap, so the next step should target a redesign against DMU or move to the operator-aware scorecard.
