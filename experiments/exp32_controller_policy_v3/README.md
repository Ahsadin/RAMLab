# Exp32 Controller Policy V3

## Goal
Hold the Exp29 spill16 stack fixed and test whether a deterministic spill-risk-aware controller rule can recover a real same-policy spill16 edge under the Exp30 long controller pools.

## Scope
- exact-only
- fixed selector routing
- fixed `STRUCTURED_DELTA_V3_SLOT8`
- fixed `IRREGULAR_LINE_V6_SPILL16`
- controller policy logic only
- no new page format

## How To Run
- `make controller-policy-v3`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Outputs
- machine-readable rows under `results/exp32_controller_policy_v3/`
- report mirrored to this experiment directory

## Policies tested
- `ACTIVE_SLOT_LRU`
- `BYTE_GAIN_ADMISSION_V1`
- `RISK_TIER_TIEBREAK_V1`
- `RISK_TIER_PRIORITY_V1`

**What did we learn that changes the next experiment?**
