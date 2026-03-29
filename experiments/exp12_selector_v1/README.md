# Experiment 12 Selector V1

## Status
Implemented as the first checked-label-free split selector study on 2026-03-25.

## Hypothesis
If a simple deterministic selector can recover the checked split-family routing from existing page features alone, then the split-family gain should survive without using checked family labels as selector input.

## Design
- Reuse the checked `pointer-rich`, `delta-friendly`, and `mixed-irregular` fixture pages.
- Reuse only existing checked page features:
  - `pointer_density_estimate`
  - `word_delta_score`
  - `entropy`
  - `zero_fraction`
- Keep taxonomy unchanged.
- Use checked family labels only as evaluation ground truth.
- Route selector outputs to:
  - `STRUCTURED_DELTA_V1`
  - `IRREGULAR_LINE_V1`
  - `RAW` abstain
- Reuse the existing page-pool mixes from Experiment 5.
- Compare directly against:
  - checked-label `SPLIT_EXACT_V1`
  - `SPLIT_MAINTENANCE_V1`
  - `CURRENT_ADAPTIVE`
  - `PRACTICAL_FAMILY_AWARE`
- Do not invent a new page format or a learned model in this experiment.

## Metrics
- selector agreement against checked family labels
- selector mistake breakdown
- abstain rate
- abstain help/hurt counts
- exact correctness on the checked pools
- effective capacity multiplier
- average useful compressed lifetime per page
- cumulative bytes touched proxy
- cumulative write amplification proxy

## Failure modes
- selector agreement collapses without checked labels
- abstain-to-RAW erases the split-family gain
- selector-routed split falls behind the checked-label split baselines
- the same hard update patterns still dominate even with correct routing

## Exit criteria
- machine-readable outputs exist under `results/exp12_selector_v1/`
- short report exists in this directory
- the report states clearly whether selector-routed split keeps enough of the gain to matter
- remaining collapse patterns and selector limits stay visible

## Artifacts
- `results/exp12_selector_v1/selector_v1_config.json`
- `results/exp12_selector_v1/selector_v1_page_rows.csv`
- `results/exp12_selector_v1/selector_v1_family_summary.csv`
- `results/exp12_selector_v1/selector_v1_mistake_breakdown.csv`
- `results/exp12_selector_v1/selector_v1_abstain_summary.csv`
- `results/exp12_selector_v1/selector_v1_pool_slot_rows.csv`
- `results/exp12_selector_v1/selector_v1_policy_rows.csv`
- `results/exp12_selector_v1/selector_v1_pool_comparison.csv`
- `results/exp12_selector_v1/selector_v1_report.md`
- `experiments/exp12_selector_v1/REPORT_2026-03-25.md`

## Commands

```bash
make test
make realworld
make residency-policy
make selector-v1
make lint
```

## Report location
- `experiments/exp12_selector_v1/REPORT_2026-03-25.md`
