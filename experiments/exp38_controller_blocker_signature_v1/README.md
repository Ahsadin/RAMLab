# Exp38 Controller Blocker Signature V1

## Goal
Test whether one extra retained exact blocker signature from the last rejected near-miss is enough to turn the spill16-only near-miss cases into a real same-policy guarded spill16 lead on the unchanged long controller pools.

## Scope
- exact-only
- fixed selector routing
- fixed `STRUCTURED_DELTA_V3_SLOT8`
- fixed `IRREGULAR_LINE_V6_SPILL16`
- unchanged Exp30 long pools
- controller policy only
- retained blocker signature only

## How To Run
- `make controller-blocker-signature-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Outputs
- decision logs and controller summaries under `results/exp38_controller_blocker_signature_v1/`
- report mirrored to this experiment directory

**What did we learn that changes the next experiment?**
