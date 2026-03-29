# Experiment 69 Report — 2026-03-28

## Plain-Language Summary
Exp69 tested the first scorecard-linked operator-aware redesign instead of building another paper proxy.
The kept main candidate routes lower-pressure slots to 4KiB whole-page chunks and keeps higher-pressure slots on 1KiB chunks, all inside the existing exact chunk-local LZ family. Across the unchanged long pools it reaches `3.045x–3.234x`, touches `12706116` bytes, keeps `0` full-page materializations, and adds `0` staged or remote moves.
Exp55 stays at `1.436x–1.475x` with `2833558` bytes, Exp64 stays at `2.576x–2.668x` with `3549772` bytes, Baryon still leads at `4.429x–5.439x`, and ZipCXL reaches `2.469x–2.676x` while paying far higher movement and writeback cost.

## Design
- Keep Exp55 frozen as the baseline reference.
- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.
- Reuse the unchanged long pools and the existing mixed operator surface from Exp65 through Exp68.
- Start from the Exp63/Exp64 exact family line, then add one operator-aware routing rule that chooses 4KiB chunks only for lower-pressure slots and keeps 1KiB chunks for higher-pressure slots.
- Stop at one nearby threshold variant to test the bytes-versus-capacity tradeoff without turning this into another open-ended tuning pass.

## Operator-Aware Head-to-Head
| Pool | Exp64 cap | Baryon cap | ZipCXL cap | Exp69 main cap | Exp69 main bytes | Baryon bytes | ZipCXL bytes | Exp69 main minus Baryon | Exp69 main minus ZipCXL |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 2.664x | 4.429x | 2.671x | 3.231x | 4137316 | 2274816 | 40753416 | -1.198x | +0.560x |
| controller_full_stack_mix_120 | 2.668x | 5.439x | 2.676x | 3.234x | 5238385 | 2884096 | 49824232 | -2.205x | +0.558x |
| controller_rotation_mix_72 | 2.576x | 4.726x | 2.469x | 3.045x | 3330415 | 1722112 | 32845312 | -1.681x | +0.576x |

## Variant Check
| Variant | Threshold | Gain vs Exp64 | Remaining Baryon gap | ZipCXL margin | Total bytes | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| EXP69_ADAPTIVE_CHUNK_1K_4K_T36 | 36 | +0.469x to +0.567x | 1.198x to 2.205x | +0.558x to +0.576x | 12706116 | kept_main_candidate |
| EXP69_ADAPTIVE_CHUNK_1K_4K_T32 | 32 | +0.421x to +0.489x | 1.276x to 2.308x | +0.455x to +0.528x | 10490833 | smaller_control_variant |

## Conservative Conclusion
Exp67 converted ZipCXL into a bounded tiered-CXL proxy, and Exp69 then added one scorecard-linked operator-aware redesign that keeps exactness, deterministic lookup, direct updates, fused Tier B support, and zero staged or remote movement. On the unchanged long pools the kept Exp69 adaptive 1KiB hot / 4KiB cold chunk family now clears the remaining ZipCXL capacity crossover while still touching far fewer bytes and avoiding ZipCXL's whole-page remote writeback fallback.
Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, and Exp69 then added the first scorecard-linked operator-aware redesign against that gap. The kept Exp69 adaptive 1KiB hot / 4KiB cold chunk family removes the remaining ZipCXL crossover and materially narrows Baryon, but Baryon still leads on fast-tier effective capacity on controller_crossfire_mix_96 (1.198x), controller_full_stack_mix_120 (2.205x), controller_rotation_mix_72 (1.681x). The remaining operator-aware gap is now a genuine hard staged-memory system gap, not a missing literature row.

**What did we learn that changes the next experiment?**
The remaining open scorecard row is now only Baryon. ZipCXL is closed, so the next step should be either external validation for the closed rows plus a separate larger system-design program for Baryon, or a much larger architecture rethink instead of more local operator-aware tweaks.