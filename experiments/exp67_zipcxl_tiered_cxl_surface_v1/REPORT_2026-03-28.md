# Experiment 67 Report — 2026-03-28

## Plain-Language Summary
Exp67 built the first bounded ZipCXL-style tiered remote-memory comparison pack on the unchanged long pools instead of reopening exact-tier, ZipServ, or Baryon work.
The ZipCXL proxy keeps exact reconstruction while charging mapping-table overhead, adaptive `1KB` versus `4KB` remote block transfer, local write-buffer duplication, explicit remote movement cost, and whole-page dirty writeback fallback. Across the unchanged long pools it reaches `2.469x–2.676x`, touches `123422960` bytes, causes `19269` remote movements, and triggers `12144` full-page materializations.
Exp55 stays at `1.436x–1.475x` with `2833558` bytes touched and `0` full-page materializations, while Exp64 stays at `2.576x–2.668x` with `3549772` bytes touched and `0` full-page materializations.

## Design
- Keep Exp55 frozen as the baseline reference.
- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.
- Reuse the unchanged long pools and the existing mixed operator surface already used in Exp65 and Exp66.
- Model one bounded ZipCXL proxy with a small local raw block cache above a slower compressed remote CXL tier.
- Let each remote page choose `4KB`, `1KB x4`, or raw storage based on a fixed block-advantage threshold, then charge remote fetches and writebacks explicitly.

## ZipCXL Head-to-Head
| Pool | Exp55 capacity | Exp64 capacity | ZipCXL capacity | Exp55 bytes | Exp64 bytes | ZipCXL bytes | ZipCXL remote moves | ZipCXL metadata | ZipCXL full-page mats |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 1.436x | 2.664x | 2.671x | 947798 | 1177745 | 40753416 | 6404 | 3655.277 | 4034 |
| controller_full_stack_mix_120 | 1.475x | 2.668x | 2.676x | 1171056 | 1410848 | 49824232 | 8004 | 4442.978 | 5046 |
| controller_rotation_mix_72 | 1.462x | 2.576x | 2.469x | 714704 | 961179 | 32845312 | 4861 | 2876.719 | 3064 |

## Conservative Conclusion
This first honest tiered-CXL pass narrows ZipCXL into a real evidence-backed operator-aware gap instead of a broad paper-only row.
Exp67 converted ZipCXL from a paper-only row into a bounded tiered-CXL proxy, but `controller_crossfire_mix_96`, `controller_full_stack_mix_120` still leave ZipCXL ahead of Exp64 on effective capacity after charging adaptive 1KB versus 4KB block selection, mapping-table overhead, remote-tier movement cost, and whole-page dirty writeback fallback. The operator-aware tier is now mostly mapped, and the next step should move to `ARCHER` or a scorecard-linked operator-aware redesign instead of more ZipCXL polishing.

**What did we learn that changes the next experiment?**
Do not polish the ZipCXL proxy again. The next operator-aware experiment should move to `ARCHER` or to a redesign aimed directly at the remaining tiered remote-memory gap.
