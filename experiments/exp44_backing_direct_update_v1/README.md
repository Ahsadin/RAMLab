# Exp44 Backing Direct Update V1

## Goal
Test whether Exp43's compressed-backing plus bounded hot-window model gets cheaper on writes when the routed format first tries an exact direct update or in-family recompress on compressed backing itself.

## Scope
- exact-only
- fixed taxonomy
- fixed selector routing
- fixed page families
- no new page format
- no return to controller-local retry metadata

## How To Run
- `make backing-direct-update-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Metrics
- exact correctness
- effective capacity multiplier
- fraction served from compressed backing
- fraction served from the hot window
- hot-materialization count
- hot-window demotion count and rate
- backing-update success, direct, and recompress rates
- bytes touched proxy
- write amplification proxy

## Failure modes
- direct backing updates rarely help
- direct backing updates still fall through to hot-copy churn
- spill16 loses or fails to widen its lead over spill14

## Exit criteria
- guarded spill16 keeps the same or better capacity than Exp43 in at least `2` of `3` long pools
- guarded spill16 lowers bytes touched than Exp43 in at least `2` of `3` pools
- guarded spill16 lowers hot-window demotion rate than Exp43 in at least `2` of `3` pools
- no exactness regression and no new guarded spill16 promotion regression
