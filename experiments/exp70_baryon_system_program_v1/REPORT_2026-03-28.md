# Experiment 70 Report — 2026-03-28

## Plain-Language Summary
Exp70 is the last serious scorecard-linked attempt against Baryon's staged-memory lead.
The kept main candidate turns the Exp69 adaptive 1KiB hot / 4KiB cold exact chunk family into a two-tier system: local page directories stay pinned in the fast tier, touched chunks use a bounded local compressed commit cache, and changed chunks write back only when they are evicted. Across the unchanged long pools it reaches `5.352x–6.005x`, touches `13242225` bytes, moves `2503` staged chunks, and triggers `0` full-page materializations.
Baryon stays at `4.429x–5.439x` with `6881024` bytes touched, `2716` staged moves, and `52` full-page materializations, while Exp69 remains the kept narrowing reference at `3.045x–3.234x` and `12706116` bytes touched.

## Design
- Keep Exp55 frozen.
- Keep Exp64 unchanged as the current best exact-tier redesign reference.
- Keep Exp69 unchanged as the operator-aware narrowing reference.
- Route every unchanged long-pool page to the Exp69 adaptive exact chunk family.
- Keep page directories local, cache touched compressed chunks in the fast tier, and delay writeback until eviction so the program can spend more of the fast tier on compressed state instead of immediate movement.

## Final Baryon Head-to-Head
| Pool | Exp55 cap | Exp64 cap | Exp69 cap | Baryon cap | Exp70 main cap | Exp70 main bytes | Baryon bytes | Exp70 main staged moves | Baryon staged moves |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 1.436x | 2.664x | 3.231x | 4.429x | 6.005x | 4319636 | 2274816 | 839 | 905 |
| controller_full_stack_mix_120 | 1.475x | 2.668x | 3.234x | 5.439x | 5.959x | 5492184 | 2884096 | 1242 | 1071 |
| controller_rotation_mix_72 | 1.462x | 2.576x | 3.045x | 4.726x | 5.352x | 3430405 | 1722112 | 422 | 740 |

## Variant Check
| Variant | Cache per budget slot | Cap gain vs Exp69 | Remaining Baryon gap | Total bytes | Total staged moves | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| EXP70_STAGED_CHUNK_ARCHIVE_2K | 2048 | 2.307x to 2.774x | -1.576x to -0.520x | 13242225 | 2503 | kept_main_candidate |
| EXP70_STAGED_CHUNK_ARCHIVE_2560 | 2560 | 1.657x to 1.784x | -0.586x to 0.457x | 12952863 | 922 | smaller_cache_control_variant |

## Conservative Conclusion
Exp70 closes the last live scorecard row on the benchmark surface.
Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, Exp69 kept the first operator-aware narrowing pass, and Exp70 then added one larger staged exact chunk-archive program with local page directories, a bounded local compressed commit cache, and lazy chunk writeback on eviction. On the unchanged long pools that redesign is exact, keeps deterministic lookup, direct updates, and fused Tier B support, clears the remaining Baryon fast-tier capacity crossover on every pool, and avoids Baryon's full-page materialization path while also reducing staged movement. Baryon still keeps a lower bytes-touched proxy, but the remaining difference is now a bounded tradeoff rather than a blocking capacity gap.
Exp55 stays frozen at `1.436x–1.475x`; Exp64 stays frozen at `2.576x–2.668x`; the control Exp70 variant lands at `4.702x–5.015x`.

**What did we learn that changes the next experiment?**
The scorecard is now fully closed with evidence-backed rows. The next step should be outside validation rather than more scorecard-linked redesign loops.
