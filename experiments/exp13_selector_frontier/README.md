# Experiment 13 Selector Frontier

## Status
Implemented as the first selector robustness and abstain-frontier study on 2026-03-25.

## Hypothesis
If the current checked-label-free selector has real robustness margin, then bounded threshold changes should preserve the checked split-family gains while creating a useful abstain region on the broader browser and IDE pages.

## Design
- Reuse the same selector feature set from Experiment 12:
  - `pointer_density_estimate`
  - `word_delta_score`
  - `entropy`
  - `zero_fraction`
- Sweep bounded threshold variants around the current rules, plus one stricter abstain-frontier stress point.
- Keep the six checked split-family pages as the in-scope reference set.
- Use the broader browser and IDE pages as off-target pages.
- Reuse the checked page-pool mixes from Experiment 5.
- Compare checked-page pool behavior against:
  - checked-label `SPLIT_EXACT_V1`
  - `SPLIT_MAINTENANCE_V1`
  - `CURRENT_ADAPTIVE`
  - `PRACTICAL_FAMILY_AWARE`
- Do not invent a new page format or a learned model in this experiment.

## Metrics
- selector agreement on the checked pages
- mistake breakdown on the checked pages
- effective capacity multiplier on the checked pools
- average useful compressed lifetime per page
- off-target abstain rate
- newly routed and newly abstained off-target pages
- protective abstains versus abstains that leave capacity on the table

## Failure modes
- checked split-family gains disappear under small threshold changes
- abstain becomes real only after the checked pages start failing
- broader validation still looks unjustified after the sweep
- the selector frontier says the current feature set is too weak for next-step controller work

## Exit criteria
- machine-readable outputs exist under `results/exp13_selector_frontier/`
- short report exists in this directory
- the report states clearly whether selector margin is wide enough to matter
- negative results stay visible

## Artifacts
- `results/exp13_selector_frontier/selector_frontier_config.json`
- `results/exp13_selector_frontier/selector_frontier_variant_summary.csv`
- `results/exp13_selector_frontier/selector_frontier_checked_page_rows.csv`
- `results/exp13_selector_frontier/selector_frontier_mistake_breakdown.csv`
- `results/exp13_selector_frontier/selector_frontier_pool_rows.csv`
- `results/exp13_selector_frontier/selector_frontier_off_target_rows.csv`
- `results/exp13_selector_frontier/selector_frontier_off_target_summary.csv`
- `results/exp13_selector_frontier/selector_frontier_report.md`
- `experiments/exp13_selector_frontier/REPORT_2026-03-25.md`

## Commands

```bash
make test
make realworld
make residency-policy
make selector-frontier
make lint
```

## Report location
- `experiments/exp13_selector_frontier/REPORT_2026-03-25.md`
