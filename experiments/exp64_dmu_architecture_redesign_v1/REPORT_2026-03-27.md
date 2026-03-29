# Experiment 64 Report — 2026-03-27

## Plain-Language Summary
Exp64 tested one broader architecture move instead of another bounded family rescue.
The selected redesign was `EXP64_CHUNK_LZ_512`. It raised effective capacity from Exp63's `1.826x–1.871x` to `2.576x–2.668x` while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations.
That closes the remaining DMU crossover on the unchanged long pools. DMU stays at `1.690x–1.955x`, while Exp64 moves to `2.576x–2.668x`.

## Design
- Keep Exp55 frozen as the baseline reference and keep Exp63 as the carried-forward best DMU-narrowing pass.
- Leave Exp63's bounded family routes intact as the default route baseline.
- Add one broader chunk-local exact LZ architecture with a small fixed header and one 2-byte offset entry per chunk.
- Allow that architecture to replace any Exp63 route only when the chunk-local stored size is smaller on the same page.
- Test one smaller variant (`256B` chunks) and one larger variant (`512B` chunks).

## Head-to-Head
| Pool | Exp55 | Exp62 | Exp63 | DMU | Chunk-LZ 256 | Chunk-LZ 512 | Main minus Exp63 | Remaining DMU deficit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| controller_crossfire_mix_96 | 1.436x | 1.516x | 1.861x | 1.905x | 2.419x | 2.664x | +0.803x | -0.759x |
| controller_full_stack_mix_120 | 1.475x | 1.561x | 1.871x | 1.955x | 2.434x | 2.668x | +0.797x | -0.713x |
| controller_rotation_mix_72 | 1.462x | 1.553x | 1.826x | 1.690x | 2.349x | 2.576x | +0.750x | -0.886x |

Negative remaining DMU deficit values mean Exp64 leads DMU on that pool.

## Variant Selection
| Variant | Improved pools vs Exp63 | Closed DMU pools | Gain vs Exp63 | Remaining DMU gap | Bytes delta vs Exp63 | Same-model lead | Rotation win preserved | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EXP64_CHUNK_LZ_256 | 3 | 3 | +0.523x to +0.563x | -0.659x to -0.479x | -5935725 | 0.005x to 0.009x | True | supporting_variant |
| EXP64_CHUNK_LZ_512 | 3 | 3 | +0.750x to +0.803x | -0.886x to -0.713x | -5696979 | 0.000x to 0.000x | True | selected_main_candidate |

## Conclusion
`EXP64_CHUNK_LZ_512` is real benchmark progress: it improves effective capacity on all `3` unchanged long pools over Exp63, preserves the earlier Exp63 win on `controller_rotation_mix_72`, and removes the remaining DMU crossover while keeping zero hot materializations.
It also cuts total bytes touched from Exp63's `9246751` to `3549772`, which stays far below the DMU proxy's `105574144`.
The only new bounded tradeoff is that the same-model spill16-over-spill14 lead compresses to `0.000x–0.000x` because the chunk-local path overrides both guarded stacks with the same page-local architecture.
Exact-tier mapping is now closed with evidence-backed rows. The next scorecard move should switch from exact-tier gap-closing to the operator-aware track. Exp62 remains a useful earlier narrowing pass (`1.516x–1.561x`), but Exp64 is now the current best exact-tier redesign.

**What did we learn that changes the next experiment?**
