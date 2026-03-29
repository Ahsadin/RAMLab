# Exp63 DMU Larger Family Redesign V1

## Hypothesis
If the remaining DMU gap mostly sits inside repeated-structure and tokenizable RAW abstains, then one larger bounded page family aimed directly at those pages should move capacity materially again without giving up exactness, deterministic lookup, direct updates, fused Tier B support, or zero hot materializations.

## Design
- Keep Exp55 frozen as the reference baseline.
- Carry forward Exp62 zero+sparse rescue unchanged.
- Add one bounded dictionary-tile family for repeated-structure and tokenizable RAW abstains.
- Compare against Exp55, Exp62, and the existing DMU row on the unchanged long pools.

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
- remaining DMU capacity deficit by pool

## Failure Modes
- capacity barely moves versus Exp62
- bytes touched rises toward DMU-like territory
- hot materializations appear
- the redesign weakens deterministic lookup, direct updates, or fused Tier B support
- the remaining DMU gap does not narrow materially

## Exit Criteria
- materially improve capacity versus Exp62 in at least 2 of the 3 unchanged long pools
- keep exactness and zero hot materializations
- preserve deterministic lookup, direct update support, and fused Tier B support
- either narrow the DMU gap with evidence again or record the redesign as a negative result

## Selected Main Candidate
- `EXP63_REPEATED_TOKEN`
- route rule: keep Exp62 zero+sparse rescue, then route remaining guarded RAW repeated-structure and tokenizable-text-code pages to one bounded dictionary-tile family
