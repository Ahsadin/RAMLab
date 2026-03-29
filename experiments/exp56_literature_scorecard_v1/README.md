# Exp56 Literature Scorecard V1

## Goal
Freeze `Exp55`, build the first literature-grade comparison matrix, and classify every mandatory prior-work comparator as `direct_win`, `subsumed_with_evidence`, or `open_gap`.

## Design
- keep the current RAMLab baseline fixed at `Exp55`
- compare it against the mandatory exact compressed-memory tier and operator-aware/co-designed tier
- use runnable adapters where feasible, otherwise bounded proxy adapters or paper-only rows
- block any supersession claim when a mandatory comparator remains `open_gap`

## How To Run
- `make literature-scorecard-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Exit Criteria
- every mandatory comparator has a scorecard row
- every row has a status
- every `direct_win` or `subsumed_with_evidence` points to evidence
- `claim_gate.md` states clearly whether the project may or may not claim supersession
