# Experiment 68 Report — 2026-03-28

## Plain-Language Summary
Exp68 built the first bounded Archer-style grouped-page comparison pack on the unchanged long pools instead of reopening exact-tier or earlier operator-aware adapter work.
The Archer proxy keeps exact reconstruction while charging workload-local correlated grouping, handle-plus-vhandle lookup indirection, grouped metadata overhead, whole-group swap-cache faults, and dirty group recompression. Across the unchanged long pools it reaches `1.782x–2.318x`, touches `134677908` bytes, moves `18316` grouped pages, and triggers `7106` full-page materializations.
Exp55 stays at `1.436x–1.475x` with `2833558` bytes touched and `0` full-page materializations, while Exp64 stays at `2.576x–2.668x` with `3549772` bytes touched and `0` full-page materializations.

## Design
- Keep Exp55 frozen as the baseline reference.
- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.
- Reuse the unchanged long pools and the existing mixed operator surface already used in Exp65 through Exp67.
- Model one bounded Archer proxy with workload-local correlated page groups and adaptive 1/2/4/8-page grouping.
- Fault whole groups into a fixed 32-page raw swap cache, then charge dirty group recompression when evictions happen.

## Archer Head-to-Head
| Pool | Exp55 capacity | Exp64 capacity | Archer capacity | Exp55 bytes | Exp64 bytes | Archer bytes | Archer group moves | Archer metadata | Archer full-page mats |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 1.436x | 2.664x | 2.126x | 947798 | 1177745 | 49703972 | 6759 | 434.465 | 2605 |
| controller_full_stack_mix_120 | 1.475x | 2.668x | 2.318x | 1171056 | 1410848 | 55578496 | 7588 | 507.528 | 2930 |
| controller_rotation_mix_72 | 1.462x | 2.576x | 1.782x | 714704 | 961179 | 29395440 | 3969 | 375.359 | 1571 |

## Conservative Conclusion
This first honest grouped-page pass is enough to remove Archer from the broad open-gap bucket.
Exp68 built a bounded Archer grouped-page proxy on the unchanged long pools with workload-local correlated groups, adaptive 1/2/4/8-page placement, grouped metadata overhead, handle-plus-vhandle lookup indirection, and whole-group swap-cache faults. Once grouped-page lookup, metadata, dirty group recompression, and full-group materialization costs are charged directly, Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, and effective capacity.

**What did we learn that changes the next experiment?**
The operator-aware tier is now fully mapped. The next step should be a scorecard-linked redesign against the remaining Baryon and ZipCXL gaps, or the external validation stage once those remaining gaps are closed.
