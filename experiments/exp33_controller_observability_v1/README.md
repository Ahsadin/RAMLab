# Exp33 Controller Observability V1

## Goal
Measure whether the controller can actually see enough bounded signal to distinguish guarded spill16 from guarded spill14 on the unchanged long controller pools before trying another policy rule.

## Scope
- exact-only
- fixed selector routing
- fixed `STRUCTURED_DELTA_V3_SLOT8`
- fixed `IRREGULAR_LINE_V6_SPILL16`
- unchanged Exp30 long pools
- controller observability first

## How To Run
- `make controller-observability-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Outputs
- decision logs, paired observability rows, and summaries under `results/exp33_controller_observability_v1/`
- report mirrored to this experiment directory

**What did we learn that changes the next experiment?**
