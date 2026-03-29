# Exp30 Controller Deployment V1

## Goal
Stress the fixed Exp29 spill16 winner inside one deterministic controller-style policy loop and check whether admission, eviction, re-entry, and promotion behavior erase the live compressed-residency gain.

## Scope
- exact-only
- fixed selector routing
- fixed `STRUCTURED_DELTA_V3_SLOT8`
- fixed `IRREGULAR_LINE_V6_SPILL16`
- no new page format
- no learned model

## How To Run
- `make controller-deployment-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Outputs
- machine-readable rows under `results/exp30_controller_deployment_v1/`
- report mirrored to this experiment directory

## Metrics
- exact correctness
- compressed lifetime
- effective capacity multiplier
- promotion rate
- recompress success rate
- bytes touched proxy
- write amplification proxy

## Failure modes
- controller admission or re-entry breaks exactness
- controller eviction thrash erases useful residency
- spill14 re-promotion survives the controller loop

## Exit criteria
- outputs saved
- direct comparison against the requested fixed stacks recorded
- short report written

**What did we learn that changes the next experiment?**
