# Exp60 DMU Allocation Surface V1

## Goal
Turn the broad DMU paper-only row into an evidence-backed exact-tier comparison without changing Exp55.

## Design
- keep Exp55 frozen
- model DMU's allocation surface, not a full MMU or OS
- use 64B size classes, packing-tail slack, bounded metadata, and relocation counting
- rerun the unchanged long pools on the same benchmark surface

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- format promotion rate
- allocation relocation count
- deterministic lookup status
- direct update support status
- fused operator support status

## Exit Criteria
- DMU ends as `subsumed_with_evidence` or a narrow real `open_gap`
- no hidden change to Exp55
- the DMU row is no longer a broad paper-only gap

**What did we learn that changes the next experiment?**

