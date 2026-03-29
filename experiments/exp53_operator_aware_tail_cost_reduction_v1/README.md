# Exp53 Operator-Aware Tail Cost Reduction V1

## Goal
Keep Exp52's operator-aware spill14 family, but cut spill14 bytes touched and hot-copy churn without losing spill16's positive control-path lead.

## Design
- spill14 keeps the Exp52 startup path
- when spill14 is already armed, direct backing updates clone the live compressed page instead of rebuilding it with startup rules
- armed spill14 pages pay a bounded `192`-byte reserve
- spill16 stays unchanged as the control path

## How To Run
- `make operator-aware-tail-cost-reduction-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Exit Criteria
- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools
- spill16 keeps a positive same-model lead in all `3` pools
- spill14 bytes touched improves versus Exp52 in at least `2` pools
- spill14 hot-materialization count improves versus Exp52 in at least `2` pools
- spill14 does not fall below Exp49 in any pool
