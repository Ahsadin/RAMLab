# Exp49 Tier B Write Coverage V1

## Goal
Test whether Exp48's compressed-backing plus bounded hot-window model can cut more write-side bytes touched by widening bounded exact fused commit coverage to the remaining long-pool write operator, starting with point write word, before falling back to the unchanged Exp44 path.

## Scope
- exact-only
- Exp48 deployment model kept fixed
- fixed taxonomy
- fixed selector routing
- fixed page families
- keep Exp44 direct-backing-update writes
- keep Exp46 fused reads and Exp48 fused write commit
- no overlay
- no new page format
- no return to controller-local retry metadata

## How To Run
- `make tier-b-write-coverage-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Metrics
- exact correctness
- effective capacity multiplier
- fraction served from compressed backing
- Tier B fused-op hit fraction
- Tier B write-fused hit fraction
- bytes touched proxy
- write amplification proxy
- hot-materialization count
- hot-window demotion count and rate
- backing-update success, direct, and recompress rates

## Failure modes
- widened write-side Tier B barely helps
- bytes touched do not fall enough to matter beyond Exp48
- spill16 loses or fails to keep its lead over spill14

## Exit criteria
- guarded spill16 matches or beats Exp48 capacity in all `3` unchanged long pools
- guarded spill16 lowers bytes touched than Exp48 in at least `2` of `3` pools
- guarded spill16 keeps a positive same-model lead over spill14
- no exactness regression and no new guarded spill16 promotion regression
