# Exp61 DyLeCT Translation Surface V1

## Goal
Turn the broad DyLeCT paper-only row into an evidence-backed exact-tier comparison without changing Exp55.

## Design
- keep Exp55 frozen
- model DyLeCT's translation layer, not a full MMU
- charge unified and pre-gathered translation metadata, a bounded CTE cache, and ML0/ML1/ML2 remap updates
- rerun the unchanged long pools on the same benchmark surface

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- format promotion rate
- translation metadata overhead
- translation remap or update count
- deterministic lookup status
- direct update support status
- fused operator support status

## Exit Criteria
- DyLeCT ends as `subsumed_with_evidence` or a narrow real `open_gap`
- no hidden change to Exp55
- the DyLeCT row is no longer a broad paper-only gap

**What did we learn that changes the next experiment?**

