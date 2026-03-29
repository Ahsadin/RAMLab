# Experiment 6 Mutation Gap

## Status
Implemented as an exact-only failure-cause analysis on 2026-03-24.

## Hypothesis
If the same one or two mutation-tolerance failures dominate across the checked update traces and page-pool mixes, then the next format requirements should be defined around those failures instead of guessed.

## Design
- Reuse the checked-in `pointer-rich`, `delta-friendly`, and `mixed-irregular` pages.
- Reuse the existing 128-step update patterns from Experiment 4.
- Reuse the existing page-pool mixes from Experiment 5.
- Keep `BASE_DELTA` and `FIXED_SIZE_LINE` as the only compressed targets.
- Attribute both:
  - the first step that leaves bounded compressed mutation
  - the later collapse step that promotes to RAW
- Separate format-level causes from policy-level causes.

## Metrics
- exact correctness against RAW
- first failure cause
- collapse step
- collapse fractions by cause
- minimum bounded headroom estimate that would likely have prevented some collapses
- whether policy alone looks exhausted

## Failure modes
- collapse causes stay diffuse
- policy-only causes dominate
- exact correctness fails

## Exit criteria
- machine-readable outputs exist under `results/exp06_mutation_gap/`
- short report exists in this directory
- negative results are recorded clearly if policy headroom is already exhausted

## Artifacts
- `results/exp06_mutation_gap/mutation_gap_config.json`
- `results/exp06_mutation_gap/mutation_gap_update_rows.csv`
- `results/exp06_mutation_gap/mutation_gap_update_summary.csv`
- `results/exp06_mutation_gap/mutation_gap_residency_rows.csv`
- `results/exp06_mutation_gap/mutation_gap_residency_summary.csv`
- `results/exp06_mutation_gap/mutation_gap_family_synthesis.csv`
- `results/exp06_mutation_gap/mutation_gap_report.md`
- `experiments/exp06_mutation_gap/REPORT_2026-03-24.md`

## Commands

```bash
make realworld
make residency-policy
make mutation-gap
```

## Report location
- `experiments/exp06_mutation_gap/REPORT_2026-03-24.md`
