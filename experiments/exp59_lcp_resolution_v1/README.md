# Exp59 LCP Resolution V1

## Goal
Resolve the remaining exact-tier LCP row without changing Exp55.

## Design
- keep Exp55 frozen
- reuse the runnable LCP adapter
- apply at most one bounded fidelity correction
- rerun the unchanged long pools and decide whether the row closes or remains a real gap

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- full-page materialization count
- format promotion rate
- deterministic lookup status
- direct update support status
- fused operator support status

## Exit Criteria
- LCP ends as `subsumed_with_evidence` or a narrow real `open_gap`
- no hidden change to Exp55
- the remaining LCP story is no longer vague

**What did we learn that changes the next experiment?**

