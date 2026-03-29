# Exp52 Operator-Aware Format Redesign V1

## Goal
Test a broader operator-aware irregular redesign that keeps most of the spill14 rescue while restoring a positive spill16 lead.

## Design
- spill14 routed format becomes `IRREGULAR_LINE_V9_OPERATOR_TAIL_UPDATE_INLINE_RAW1_SPILL14`
- spill14 startup compression stays on the old path
- spill14 unlocks the bounded tail-local mode only after exact compressed writes
- spill14 keeps one bounded inline raw escape line
- spill16 stays unchanged as the control path

## How To Run
- `make operator-aware-format-redesign-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Exit Criteria
- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools
- spill14 keeps a meaningful part of the Exp50 rescue in the two failing pools
- spill16 keeps a positive same-model lead in at least `2` pools and is non-negative in the third
- no exactness regression and no new spill16 promotion regression
