# Experiment 65 Report — 2026-03-28

## Plain-Language Summary
Exp65 built the first bounded ZipServ-style head-to-head operator benchmark pack instead of returning to exact-tier tuning.
The ZipServ proxy stayed exact and kept a fused read path, but it still touched `68983652` bytes and triggered `6580` full-page materializations across the unchanged long pools because changed writes fail closed.
Exp55 stayed far lower on bytes touched (`2833558`) with `0` full-page materializations, and Exp64 stayed lower on bytes touched (`3549772`), also kept `0` full-page materializations, and kept a higher effective capacity range (`2.576x–2.668x` vs ZipServ `2.057x–2.200x`).

## Design
- Keep Exp55 frozen as the baseline reference.
- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.
- Reuse Exp49's unchanged long-pool operator surface and controller behavior.
- Build one bounded ZipServ proxy that reuses Exp64's fixed 512B chunk backing only to isolate operator-side fused execution and materialization behavior.
- Give the ZipServ proxy fused reads for `point read word` and `equality first match`, bounded preview for write-side queries, and fail changed writes closed to full-page materialization.

## ZipServ Head-to-Head
| Pool | Exp55 bytes | Exp64 bytes | ZipServ bytes | Exp55 full-page mats | Exp64 full-page mats | ZipServ full-page mats | Exp55 fused hit | Exp64 fused hit | ZipServ fused hit | ZipServ coverage |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 947798 | 1177745 | 23220703 | 0 | 0 | 2220 | 0.644 | 0.996 | 0.380 | 0.415 |
| controller_full_stack_mix_120 | 1171056 | 1410848 | 28083660 | 0 | 0 | 2698 | 0.659 | 0.995 | 0.385 | 0.416 |
| controller_rotation_mix_72 | 714704 | 961179 | 17679289 | 0 | 0 | 1662 | 0.712 | 0.995 | 0.355 | 0.413 |

## Operator Surface
| Pool | Point read | Equality first match | Point write | Point increment | Compare-and-swap | ZipServ coverage |
| --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 866 | 832 | 816 | 800 | 782 | 0.415 |
| controller_full_stack_mix_120 | 1076 | 1054 | 1020 | 994 | 976 | 0.416 |
| controller_rotation_mix_72 | 644 | 624 | 614 | 602 | 588 | 0.413 |

## Conservative Conclusion
This first honest operator-surface pass is enough to remove ZipServ from the broad open-gap bucket.
On the existing mixed operator surface, ZipServ's fused read-only strengths are real but too narrow: only about `0.413–0.416` of accesses sit inside its complete fused operator coverage, and actual fused hits fall to `0.355–0.385` once prior writes push pages through full-page fallback.
That makes the scorecard row close as `subsumed_with_evidence`: Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, operator coverage, and effective capacity.

**What did we learn that changes the next experiment?**
ZipServ is now bounded and evidence-backed on the current operator surface, so the next operator-aware experiment should move to `BARYON` instead of polishing this proxy again.
