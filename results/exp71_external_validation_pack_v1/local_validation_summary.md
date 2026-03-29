# Local Validation Summary

- Accepted run type: recreated detached clean worktree, login shell
- Accepted run commit: `d6d021857a81c98a620a20efd669642e25f82b8b`
- Python: `3.14.3`
- Python executable: `/opt/homebrew/opt/python@3.14/bin/python3.14`
- Pre-run worktree status: clean
- Post-run worktree status: clean
- Manifest result: passed

## Commands
- `make literature-scorecard-v1` — pass — `0.070s`
- `make test` — pass — `643.028s`
- `make realworld` — pass — `0.119s`
- `make residency-policy` — pass — `1.693s`
- `make lint` — pass — `0.070s`

## Reproduced Files
- `results/exp56_literature_scorecard_v1/comparison_matrix.csv` — matched
- `results/exp56_literature_scorecard_v1/open_gaps.json` — matched
- `results/exp56_literature_scorecard_v1/claim_gate.md` — matched
- `results/exp56_literature_scorecard_v1/literature_scorecard_v1_report.md` — matched

## Tolerance Rules
- CSV numeric tolerance `1e-09`: passed
- markdown status match: passed
- required comparator rows exact: passed

## Local Conclusion
The local validation pack is ready for outside review.
The local rerun does not reopen any closed scorecard row.
