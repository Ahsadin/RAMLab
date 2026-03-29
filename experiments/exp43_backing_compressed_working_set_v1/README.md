# Exp43 Backing Compressed Working Set V1

## Goal
Test whether a deployment-model pivot, compressed backing plus a small bounded RAW hot window, recovers more real RAM relief than the Exp42 byte-gain controller.

## Scope
- exact-only
- fixed selector routing
- fixed page families
- no new page format
- no learned model

## How To Run
- `make backing-compressed-working-set-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Metrics
- exact correctness
- effective capacity multiplier
- compressed-backing residency
- hot-window occupancy
- recompress success rate
- bytes touched proxy
- write amplification proxy

## Failure modes
- dirty hot copies still fail to recover compressed backing
- hot-window churn erases the RAM-relief gain
- spill14 and spill16 remain operationally equivalent under the new model

## Exit criteria
- strong success: guarded spill16 beats the Exp42 byte-gain baseline by at least `+0.010x` in at least 2 of 3 pools with no negative pool
- failure: exactness holds but RAM relief still does not improve enough to matter
