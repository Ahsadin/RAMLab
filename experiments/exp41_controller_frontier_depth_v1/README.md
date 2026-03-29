# Exp41 Controller Frontier Depth V1

## Goal
Test whether one extra retained second-blocker or frontier-depth snapshot from the last rejected spill16 near-miss is enough to turn the true single-blocker retry cases into a real same-policy guarded spill16 lead on the unchanged long controller pools.

## Scope
- exact-only
- fixed selector routing
- fixed `STRUCTURED_DELTA_V3_SLOT8`
- fixed `IRREGULAR_LINE_V6_SPILL16`
- unchanged Exp30 long pools
- controller policy only
- retained frontier depth only
- last bounded controller-local metadata test in this line

## How To Run
- `make controller-frontier-depth-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Outputs
- decision logs and controller summaries under `results/exp41_controller_frontier_depth_v1/`
- report mirrored to this experiment directory

**What did we learn that changes the next experiment?**
