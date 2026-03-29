# Exp34 Controller Short History V1

## Goal
Test whether one-step or two-step retained controller-local history is enough to turn the Exp33 spill16-only preview and headroom cases into a real same-policy guarded spill16 lead on the unchanged long controller pools.

## Scope
- exact-only
- fixed selector routing
- fixed `STRUCTURED_DELTA_V3_SLOT8`
- fixed `IRREGULAR_LINE_V6_SPILL16`
- unchanged Exp30 long pools
- controller policy only
- retained one-step or two-step history only

## How To Run
- `make controller-short-history-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Outputs
- decision logs and controller summaries under `results/exp34_controller_short_history_v1/`
- report mirrored to this experiment directory

**What did we learn that changes the next experiment?**
