# Experiment 10 Split Architecture V1

## Status
Implemented as the first split exact architecture study on 2026-03-25.

## Hypothesis
If the structured and irregular exact prototypes are wrapped together as one deterministic split family, then the checked mixed workloads should keep more live pages compressed for longer than any single checked family while staying exact.

## Design
- Reuse the checked `pointer-rich`, `delta-friendly`, and `mixed-irregular` fixture pages.
- Reuse the existing 128-step checked mixed traces from Experiment 4.
- Reuse the existing page-pool mixes from Experiment 5.
- Keep taxonomy unchanged.
- Compare six exact paths directly:
  - `RAW`
  - `BASE_DELTA`
  - `FIXED_SIZE_LINE`
  - `STRUCTURED_DELTA_V1`
  - `IRREGULAR_LINE_V1`
  - `SPLIT_EXACT_V1`
- Implement only one real split wrapper:
  - structured labels route to `STRUCTURED_DELTA_V1`
  - `mixed-irregular` routes to `IRREGULAR_LINE_V1`
  - RAW fallback when the selected family cannot hold the page
- Reuse the checked Exp5 residency-policy scenarios as comparison context only.
- Do not invent a new page format or a new classifier in this experiment.

## Metrics
- exact correctness against RAW
- mixed-trace operations before RAW promotion
- effective capacity multiplier on the checked pools
- average useful compressed lifetime per page
- whether split routing beats the best single checked family
- whether split routing improves on the checked Exp5 policy scenarios

## Failure modes
- exact correctness fails
- split routing does not beat the best single checked family on mixed pools
- gains show up only as smaller stored size and not as longer live compressed residency
- the wrapper still depends too heavily on the checked family labels to look realistic

## Exit criteria
- machine-readable outputs exist under `results/exp10_split_architecture_v1/`
- short report exists in this directory
- negative results stay visible where the split wrapper still collapses
- the report states clearly whether this is a real RAM-relief step or not

## Artifacts
- `results/exp10_split_architecture_v1/split_architecture_v1_config.json`
- `results/exp10_split_architecture_v1/split_architecture_v1_mixed_trace_rows.csv`
- `results/exp10_split_architecture_v1/split_architecture_v1_mixed_trace_summary.csv`
- `results/exp10_split_architecture_v1/split_architecture_v1_pool_slot_rows.csv`
- `results/exp10_split_architecture_v1/split_architecture_v1_pool_summary.csv`
- `results/exp10_split_architecture_v1/split_architecture_v1_policy_comparison.csv`
- `results/exp10_split_architecture_v1/split_architecture_v1_report.md`
- `experiments/exp10_split_architecture_v1/REPORT_2026-03-25.md`

## Commands

```bash
make test
make realworld
make residency-policy
make split-architecture-v1
make lint
```

## Report location
- `experiments/exp10_split_architecture_v1/REPORT_2026-03-25.md`
