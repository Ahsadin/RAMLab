# Experiment 9 Irregular Family V1

## Status
Implemented as the first exact irregular-family prototype on 2026-03-24.

## Hypothesis
If the Exp7 irregular-family requirement is implemented as a real bounded page format, then the checked `mixed-irregular` pages should stay compressed longer than `FIXED_SIZE_LINE` on update sequences, mixed traces, and page-pool mixes without losing exactness. If the split family also beats any single family on the mixed pools, that is stronger evidence for usable compressed memory relief than a one-family design.

## Design
- Reuse the checked `pointer-rich`, `delta-friendly`, and `mixed-irregular` fixture pages.
- Reuse the existing 128-step checked update sequences from Experiment 4.
- Reuse the existing 128-step checked mixed traces from Experiment 4.
- Reuse the existing page-pool mixes from Experiment 5.
- Keep taxonomy unchanged.
- Compare five exact paths directly:
  - `RAW`
  - `BASE_DELTA`
  - `FIXED_SIZE_LINE`
  - `STRUCTURED_DELTA_V1`
  - `IRREGULAR_LINE_V1`
- Also compare one split-family routing policy:
  - `SPLIT_FAMILY_V1`
- Implement only the irregular family:
  - one fixed line slot size per page
  - one bounded spill/slack line capped at `+24` bytes
  - deterministic lookup rules
  - bounded metadata
  - RAW fallback
- Do not redesign the structured family in this experiment.

## Metrics
- exact correctness against RAW
- compressed updates completed before RAW promotion
- mixed-trace operations before RAW promotion
- average useful compressed lifetime per page
- effective capacity multiplier
- where the prototype improves over `FIXED_SIZE_LINE`
- where the prototype still collapses
- whether the split family is stronger than any single checked family

## Failure modes
- the real prototype loses the Exp7 spill-line gains
- exact correctness fails on checked updates or mixed traces
- the irregular family does not materially improve `FIXED_SIZE_LINE`
- the split-family direction still fails to improve live compressed residency enough to matter

## Exit criteria
- machine-readable outputs exist under `results/exp09_irregular_family_v1/`
- short report exists in this directory
- negative results stay visible where the irregular family still collapses
- the RAM-relief relevance is stated directly instead of drifting into generic ratio reporting

## Artifacts
- `results/exp09_irregular_family_v1/irregular_family_v1_config.json`
- `results/exp09_irregular_family_v1/irregular_family_v1_update_rows.csv`
- `results/exp09_irregular_family_v1/irregular_family_v1_update_summary.csv`
- `results/exp09_irregular_family_v1/irregular_family_v1_mixed_trace_rows.csv`
- `results/exp09_irregular_family_v1/irregular_family_v1_mixed_trace_summary.csv`
- `results/exp09_irregular_family_v1/irregular_family_v1_pool_slot_rows.csv`
- `results/exp09_irregular_family_v1/irregular_family_v1_pool_summary.csv`
- `results/exp09_irregular_family_v1/irregular_family_v1_report.md`
- `experiments/exp09_irregular_family_v1/REPORT_2026-03-24.md`

## Commands

```bash
make test
make realworld
make residency-policy
make irregular-family-v1
make lint
```

## Report location
- `experiments/exp09_irregular_family_v1/REPORT_2026-03-24.md`
