# Exp64 DMU Architecture Redesign V1

## Hypothesis
If the last DMU crossover mostly comes from page-static layout waste inside the current family line, then one broader chunk-local exact architecture should close more of that gap than another small family rescue while still keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero or near-zero hot materializations.

## Design
- Keep Exp55 frozen as the baseline reference.
- Keep Exp63 repeated+tokenizable dict-tile rescue as the carried-forward best narrowing pass.
- Add one bounded chunk-local exact LZ family with fixed chunk sizes, a small header, and a bounded per-chunk offset table.
- Let the chunk-local family replace any Exp63 route only when it stores fewer bytes on the same page.
- Compare against Exp55, Exp62, Exp63, and the existing DMU row on the unchanged long pools.

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- format promotion rate
- deterministic lookup status
- direct update support status
- fused operator support status
- remaining DMU capacity deficit by pool
- same-model spill16-vs-spill14 lead

## Failure Modes
- the chunk-local architecture barely moves the two remaining DMU crossover pools
- the earlier Exp63 win on `controller_rotation_mix_72` is lost
- bytes touched or hot materializations drift toward DMU-like territory
- the chunk-local route breaks deterministic lookup, direct updates, or fused Tier B support

## Exit Criteria
- keep exactness and zero hot materializations
- preserve deterministic lookup, direct update support, and fused Tier B support
- preserve the Exp63 lead on `controller_rotation_mix_72`
- materially narrow the remaining DMU crossover again or close it with evidence

## Selected Main Candidate
- `EXP64_CHUNK_LZ_512`
- chunk size: `512` bytes
