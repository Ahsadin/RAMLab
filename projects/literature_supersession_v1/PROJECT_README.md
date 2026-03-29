# Literature Supersession v1

## Goal
Turn RAMLab from a discovery-only program into a bounded literature-comparison program without losing the current kept engineering line.

## Current frozen baseline
- kept technical baseline: `Exp55`
- frozen report: `/Users/ahsadin/Documents/RAMLab/experiments/exp55_operator_aware_family_redesign_v2/REPORT_2026-03-27.md`
- frozen baseline commit: `a8dca766f6689073be4b49b68af39d0348756061`

## Working rule
Every new experiment must both:
- improve or defend the kept RAMLab baseline
- close one named literature gap

## Mandatory comparator set
### Exact compressed-memory tier
- LCP
- Compresso
- DMU
- DyLeCT

### Operator-aware / co-designed tier
- ZipServ
- Baryon
- ZipCXL
- Archer

## Source-of-truth outputs
- comparison matrix: `/Users/ahsadin/Documents/RAMLab/results/exp56_literature_scorecard_v1/comparison_matrix.csv`
- open gaps: `/Users/ahsadin/Documents/RAMLab/results/exp56_literature_scorecard_v1/open_gaps.json`
- claim gate: `/Users/ahsadin/Documents/RAMLab/results/exp56_literature_scorecard_v1/claim_gate.md`
- validation manifest: `/Users/ahsadin/Documents/RAMLab/projects/literature_supersession_v1/00_admin/external_validation_manifest_v1.json`

## How to run
- `make literature-scorecard-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Success bar
RAMLab only counts as having closed the current internal scorecard rows under this repo's bounded rules when:
- all mandatory comparators are `direct_win` or `subsumed_with_evidence`
- no comparator remains `open_gap`
- the accepted local clean rerun passes
- one matching outside Windows rerun note is attached
