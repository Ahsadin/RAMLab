# Exp58 Compresso Fidelity V1

## Goal
Run the last small fidelity pass on the exact-tier Compresso comparison without changing Exp55.

## Design
- keep Exp55 frozen
- add a bounded metadata-cache model
- replace coarse bins with BPC-aligned 0/8/32/64 bins
- shrink-repack only on metadata-cache eviction when a full 512B chunk can be reclaimed

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- full-page materialization count
- deterministic lookup status
- direct update support status
- fused operator support status

## Exit Criteria
- the Compresso row is no longer a vague proxy gap
- Exp55 stays frozen
- the result is either evidence-backed closure or a narrow real remaining exact-tier gap

**What did we learn that changes the next experiment?**

