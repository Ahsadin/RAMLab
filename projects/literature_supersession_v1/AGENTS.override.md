# Literature Supersession Override

This project raises the bar above normal RAMLab discovery work.

## Goal

Only count RAMLab as successful if it can:
- beat the major prior exact compressed-memory systems head-to-head or subsume them with benchmarked evidence
- beat or clearly subsume the major operator-aware/co-designed systems on the RAMLab-relevant exact-memory/operator axes
- pass benchmark-first outside-style validation

## Frozen baseline

- Freeze `Exp55` as the current kept baseline until a later scorecard-linked experiment beats it.
- Do not reopen controller-local retry work.
- Do not add overlays unless a scorecard gap explicitly requires one.

## Merged-track rule

Every new experiment must satisfy both:
1. engineering value for the kept RAMLab line
2. literature value for one named open gap

Every experiment must declare:
- target comparator
- target gap
- pass/fail metric
- stronger claim enabled if it succeeds

## Claim discipline

Do not claim RAMLab surpasses major prior work unless:
- every mandatory comparator has a scorecard row
- every row is `direct_win` or `subsumed_with_evidence`
- no mandatory comparator remains `open_gap`
- external validation manifest passes

## Reporting discipline

- Do not add routine branch-name notes or unrelated persistent untracked-file notes to worker prompts, validation summaries, or closeout messages.
- Mention worktree state only when it blocks the current task, changes validation meaningfully, or the user explicitly asks about git/worktree state.

## Required project files

Keep these updated:
- `PROJECT_README.md`
- `DECISIONS.md`
- `CHANGELOG.md`
- `00_admin/external_validation_manifest_v1.json`
