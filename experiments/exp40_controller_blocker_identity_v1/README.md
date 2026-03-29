# Exp40 Controller Blocker Identity V1

## Goal
Test whether one extra retained blocker-slot identity signal from the last rejected spill16 near-miss is enough to turn the same-resident retry cases into a real same-policy guarded spill16 lead on the unchanged long controller pools.

## Scope
- exact-only
- fixed selector routing
- fixed `STRUCTURED_DELTA_V3_SLOT8`
- fixed `IRREGULAR_LINE_V6_SPILL16`
- unchanged Exp30 long pools
- controller policy only
- retained blocker identity only

## How To Run
- `make controller-blocker-identity-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Outputs
- decision logs and controller summaries under `results/exp40_controller_blocker_identity_v1/`
- report mirrored to this experiment directory

**What did we learn that changes the next experiment?**
