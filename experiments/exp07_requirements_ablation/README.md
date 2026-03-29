# Experiment 7 Requirements Ablation

## Status
Implemented as an exact-only what-if requirements study on 2026-03-24.

## Hypothesis
If small bounded exact aids sized directly from Exp6 materially improve structured-family collapse behavior or mixed-trace compressed residency, then the next format can be designed from evidence instead of guesswork. If irregular pages still resist those aids, split exact families are justified.

## Design
- Reuse the checked-in `pointer-rich`, `delta-friendly`, and `mixed-irregular` pages.
- Reuse the existing 128-step update sequences from Experiment 4.
- Reuse the existing page-pool mixes from Experiment 5.
- Keep taxonomy unchanged.
- Keep `BASE_DELTA`, `FIXED_SIZE_LINE`, and `RAW` as reference families only.
- Evaluate only bounded what-if aids:
  - one local base exception
  - one wider local delta slot
  - one fixed-line spill/slack slot
  - routing irregular pages to a separate exact family

## Metrics
- exact correctness against RAW
- compressed updates completed before collapse
- collapse cause
- fraction of operations before RAW promotion
- average useful compressed lifetime per page
- effective capacity multiplier
- whether one unified family still looks realistic

## Failure modes
- bounded aids do not improve the checked collapse behavior enough to matter
- only irregular rerouting helps, while structured-family requirements stay weak
- exact correctness fails

## Exit criteria
- machine-readable outputs exist under `results/exp07_requirements_ablation/`
- exact requirements document exists in this directory
- short report exists in this directory
- negative results are recorded clearly when one unified family still looks unrealistic

## Artifacts
- `results/exp07_requirements_ablation/requirements_ablation_config.json`
- `results/exp07_requirements_ablation/requirements_ablation_requirement_rows.csv`
- `results/exp07_requirements_ablation/requirements_ablation_update_rows.csv`
- `results/exp07_requirements_ablation/requirements_ablation_update_summary.csv`
- `results/exp07_requirements_ablation/requirements_ablation_residency_rows.csv`
- `results/exp07_requirements_ablation/requirements_ablation_residency_summary.csv`
- `results/exp07_requirements_ablation/requirements_ablation_pool_comparison.csv`
- `results/exp07_requirements_ablation/requirements_ablation_report.md`
- `experiments/exp07_requirements_ablation/REQUIREMENTS_2026-03-24.md`
- `experiments/exp07_requirements_ablation/REPORT_2026-03-24.md`

## Commands

```bash
make test
make realworld
make residency-policy
make requirements-ablation
make lint
```

## Report location
- `experiments/exp07_requirements_ablation/REPORT_2026-03-24.md`
