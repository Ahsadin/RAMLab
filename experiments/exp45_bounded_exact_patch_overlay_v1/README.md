# Exp45 Bounded Exact Patch Overlay V1

## Goal
Test whether Exp44's compressed-backing plus bounded hot-window model can rescue the remaining spill14 write failures with a tiny bounded exact overlay after the direct backing-update path fails closed.

## Scope
- exact-only
- fixed taxonomy
- fixed selector routing
- fixed page families
- overlay only after Exp44 direct backing update fails closed
- no new page format and no return to controller-local retry metadata

## How To Run
- `make bounded-exact-patch-overlay-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Metrics
- exact correctness
- effective capacity multiplier
- fraction served from compressed backing
- direct backing-update success rate
- overlay hit, allocation, and overflow rates
- hot-materialization count and hot-window demotion rate
- bytes touched proxy
- write amplification proxy

## Failure modes
- overlay rarely triggers usefully
- overlay adds cost without rescuing spill14 enough
- spill16 loses the Exp44 fast path

## Exit criteria
- guarded spill16 stays within `-0.005x` of Exp44 in every unchanged long pool
- guarded spill14 improves meaningfully on Exp44 in at least `2` of `3` pools
- same-model spill16 minus spill14 stays positive
- no exactness regression and no new guarded spill16 promotion regression
