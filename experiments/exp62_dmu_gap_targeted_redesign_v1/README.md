# Exp62 DMU Gap Targeted Redesign V1

## Hypothesis
If part of the remaining DMU capacity gap comes from guarded RAW abstains that already fit the existing irregular family, then a bounded RAW-rescue rule should raise effective capacity without giving up Exp55's exactness, deterministic lookup, direct updates, fused Tier B support, or low materialization cost.

## Design
- Keep Exp55 frozen as the reference baseline.
- Reuse the existing structured and irregular codecs.
- Add one bounded guarded RAW rescue aimed only at zero-heavy and sparse-bitmap pages.
- Keep the unchanged long pools and compare against the frozen Exp55 row and the existing DMU row from Exp60.

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- format promotion rate
- deterministic lookup status
- direct update support status
- fused operator support status
- same-model spill16-vs-spill14 lead

## Failure Modes
- capacity barely moves
- the rescue rule increases bytes touched or hot materializations toward DMU territory
- the rescue loses exactness or weakens direct update or fused Tier B support
- the DMU gap stays broad instead of narrower and evidence-backed

## Exit Criteria
- materially improve capacity versus Exp55 on at least 2 of the 3 unchanged long pools
- keep exactness and zero hot materializations
- preserve deterministic lookup, direct update support, and fused Tier B support
- either narrow the DMU gap with evidence or record the redesign as a negative result

## Selected Main Candidate
- `EXP62_ZERO_SPARSE`
- rescue rule: guarded RAW abstains upgrade to the existing irregular family when zero_fraction >= 0.95 or when zero_fraction >= 0.75 and entropy <= 2.5
