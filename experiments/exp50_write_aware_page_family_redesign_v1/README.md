# Exp50 Write-Aware Page Family Redesign V1

## Goal
Test one spill14-focused write-aware irregular family redesign while keeping exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct writes, Exp46 fused reads, and Exp48/Exp49 Tier B write-side gains.

## Design
- spill14 routed format becomes `IRREGULAR_LINE_V7_SPILL14_INLINE_RAW2`
- spill14 keeps spill budget `14`
- spill14 adds inline raw escape budget `2`
- spill16 stays unchanged as the control path

## How To Run
- `make write-aware-page-family-redesign-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Exit Criteria
- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools
- spill14 improves meaningfully on Exp49 in at least `2` of `3` unchanged long pools
- spill16 keeps a positive same-model lead over spill14
- no exactness regression and no new spill16 promotion regression
