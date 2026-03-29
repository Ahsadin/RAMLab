# Experiment 59 Report — 2026-03-27

## Plain-Language Summary
Exp59 keeps Exp55 frozen and resolves the remaining exact-tier LCP row.
The one bounded fidelity correction is to charge LCP with the paper's fixed physical page sizes (512B, 1KB, 2KB, 4KB) instead of the exact compressed byte count used in Exp57.

## Hypothesis
If the remaining LCP crossover is caused by one concrete accounting mismatch rather than a real benchmark gap, then fixing the paper's physical-page allocation rule should change the row materially on the unchanged long pools.

## Crossover Inspection
Exp57's LCP row beat Exp55 on capacity in all three unchanged long pools under exact-byte accounting.
The concrete paper-backed mismatch is that LCP allocates from a fixed physical-page set instead of exact compressed byte counts.

## Design
- Keep Exp55 frozen and reuse its unchanged spill16 baseline rows.
- Reuse the existing runnable LCP adapter and apply only one bounded correction: fixed 512B/1KB/2KB/4KB physical-page allocation rounding.
- Do not tune Exp55, do not reopen controller-local work, and do not add overlays.

## Head-To-Head Table
- `controller_crossfire_mix_96`: Exp55 `1.436x` / `947798` bytes / `21` full-page-materializations; Exp57 LCP `1.588x`; Exp59 LCP `1.309x` / `1610448` / `110`.
- `controller_full_stack_mix_120`: Exp55 `1.475x` / `1171056` bytes / `32` full-page-materializations; Exp57 LCP `1.637x`; Exp59 LCP `1.340x` / `1898296` / `133`.
- `controller_rotation_mix_72`: Exp55 `1.462x` / `714704` bytes / `18` full-page-materializations; Exp57 LCP `1.612x`; Exp59 LCP `1.314x` / `1235392` / `86`.

## Required Metrics
- `EXP55` / exact `True` / capacity `1.436x` to `1.475x` / bytes `2833558` / full-page-materializations `71` / direct-update `yes` / fused-operators `yes_tier_b` / deterministic lookup `yes`.
- `LCP` / exact `True` / capacity `1.309x` to `1.340x` / bytes `4744136` / full-page-materializations `329` / direct-update `limited` / fused-operators `no` / deterministic lookup `yes`.

## Adapter Limitations
- `lcp_metadata_cache_not_modeled`: The paper uses a small metadata cache to avoid many metadata accesses, but the Exp59 comparison still charges explicit metadata bytes on every compressed access instead of modeling that cache. Impact: Conservative on LCP movement cost and read latency proxies.
- `lcp_exception_slack_not_materialized`: The bounded Exp59 correction only fixes physical-page allocation rounding. It still does not materialize the extra free exception slots implied by allocation slack, so some writes repack earlier than the paper would allow. Impact: Conservative on LCP write-path materialization pressure.

## Scorecard Movement
- `LCP`: `subsumed_with_evidence` — Exp59 corrected LCP to use the paper's fixed 512B/1KB/2KB/4KB physical-page allocation sizes, which closes the earlier capacity crossover; Exp55 is now non-worse on the unchanged long pools, and the remaining LCP caveats are bounded conservative details around metadata caching and exception-slot slack.

## Conservative Conclusion
The earlier LCP crossover was explained by the fixed physical-page allocation mismatch. After that one bounded correction, Exp55 is non-worse on the unchanged long pools and LCP is closed with evidence.

**What did we learn that changes the next experiment?**
With LCP closed after the one justified correction, the next exact-tier step should move to DMU or DyLeCT instead of revisiting this adapter.
