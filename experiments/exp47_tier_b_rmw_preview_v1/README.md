# Exp47 Tier B RMW Preview V1

## Goal
Test whether Exp46's compressed-backing plus bounded hot-window model can cut write-side bytes touched by using Tier B fused decode+preview on compressed backing for point increment and compare-and-swap before the unchanged Exp44 commit path runs.

## Scope
- exact-only
- Exp46 deployment model kept fixed
- fixed taxonomy
- fixed selector routing
- fixed page families
- keep Exp44 direct-backing-update writes
- keep Exp46 fused reads
- no overlay
- no new page format
- no return to controller-local retry metadata

## How To Run
- `make tier-b-rmw-preview-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Metrics
- exact correctness
- effective capacity multiplier
- fraction served from compressed backing
- Tier B fused-op hit fraction
- Tier B RMW preview hit fraction
- bytes touched proxy
- write amplification proxy
- hot-materialization count
- hot-window demotion count and rate
- backing-update success, direct, and recompress rates

## Failure modes
- Tier B RMW preview barely triggers
- bytes touched do not fall enough to matter
- spill16 loses or fails to keep its lead over spill14

## Exit criteria
- guarded spill16 matches or beats Exp46 capacity in all `3` unchanged long pools
- guarded spill16 lowers bytes touched than Exp46 in at least `2` of `3` pools
- guarded spill16 keeps a positive same-model lead over spill14
- no exactness regression and no new guarded spill16 promotion regression
