# Exp57 Exact Tier Head To Head V1

## Goal
Run the first apples-to-apples exact-tier head-to-head pack for the frozen Exp55 baseline against LCP and COMPRESSO on the unchanged long pools.

## Design
- keep Exp55 frozen
- LCP uses a runnable fixed-slot-plus-exception adapter
- COMPRESSO uses a bounded LinePack proxy with chunk-rounded residency and inflation-room growth
- reuse the existing Exp49 working-set harness and Exp30 long pools

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- format promotion rate
- full-page-materialization count on the normal update path
- deterministic line lookup status
- direct update support status
- fused operator support status

## Exit Criteria
- both LCP and COMPRESSO have head-to-head rows on the unchanged long pools
- the scorecard rows are updated from vague open gaps to direct evidence-backed states
- Exp55 stays frozen throughout the experiment

**What did we learn that changes the next experiment?**

