# Experiment 66 Report — 2026-03-28

## Plain-Language Summary
Exp66 built the first bounded Baryon-style staged hybrid-memory comparison pack on the unchanged long pools instead of reopening exact-tier or ZipServ work.
The Baryon proxy keeps exact reconstruction but pays for stage fetches, stage-to-commit movement, staged metadata overhead, slow bypasses on committed misses, and whole-page fallback only when the committed layout overflows. Across the unchanged long pools it reaches `4.429x–5.439x`, touches `6881024` bytes, moves `2716` staged slots, and triggers `52` full-page materializations.
Exp55 stays at `1.436x–1.475x` with `2833558` bytes touched and `0` full-page materializations, while Exp64 stays at `2.576x–2.668x` with `3549772` bytes touched and `0` full-page materializations.

## Design
- Keep Exp55 frozen as the baseline reference.
- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.
- Reuse the unchanged long pools and the existing mixed operator surface already used in Exp65.
- Model Baryon with one bounded proxy: two levels, a small stage area, compression-aware 256B physical slots, selective commit, and slow bypass on committed misses.
- Keep the proxy exact by using the authoritative RAW page bytes for correctness and charging stage or slow-movement costs separately.

## Baryon Head-to-Head
| Pool | Exp55 capacity | Exp64 capacity | Baryon capacity | Exp55 bytes | Exp64 bytes | Baryon bytes | Baryon stage moves | Baryon stage metadata | Baryon full-page mats |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 1.436x | 2.664x | 4.429x | 947798 | 1177745 | 2274816 | 905 | 1859.072 | 14 |
| controller_full_stack_mix_120 | 1.475x | 2.668x | 5.439x | 1171056 | 1410848 | 2884096 | 1071 | 2358.141 | 26 |
| controller_rotation_mix_72 | 1.462x | 2.576x | 4.726x | 714704 | 961179 | 1722112 | 740 | 1387.155 | 12 |

## Conservative Conclusion
This first honest staged-memory pass narrows Baryon into a real evidence-backed operator-aware gap instead of a broad paper-only row.
Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, but `controller_crossfire_mix_96`, `controller_full_stack_mix_120`, `controller_rotation_mix_72` still leave Baryon ahead of Exp64 on fast-tier effective capacity after charging stage fetches, selective commit movement, staged metadata overhead, slow bypasses, and committed overflow fallback. The operator-aware tier is now partially mapped, and the next step should move to `ZIPCXL` or a scorecard-linked operator-aware redesign instead of more Baryon polishing.

**What did we learn that changes the next experiment?**
Do not polish the Baryon proxy again. The next operator-aware experiment should move to `ZIPCXL` or to a redesign aimed directly at the remaining staged-memory gap.
