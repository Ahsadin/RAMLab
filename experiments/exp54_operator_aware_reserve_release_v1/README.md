# Exp54 Operator-Aware Reserve Release V1

## Goal
Keep Exp53's live armed-state clone path, but release part of spill14's armed reserve after inline raw reclaim without giving up spill16's control-path lead.

## Design
- spill14 keeps the Exp53 live armed-state clone path
- spill14 keeps the full `192`-byte reserve only while inline raw is still present
- after inline raw reclaim, spill14 drops to a bounded `128`-byte reserve
- spill16 stays unchanged as the control path

## How To Run
- `make operator-aware-reserve-release-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Exit Criteria
- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools
- spill16 keeps a positive same-model lead in all `3` pools
- spill14 keeps zero hot-materializations in all `3` pools
- spill14 bytes touched improves versus Exp53 in at least `2` pools
- spill14 capacity improves versus Exp53 in at least `2` pools
