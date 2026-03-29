# Experiment 11 Split Policy V1

## Status
Implemented as the first controller-level split-family maintenance study on 2026-03-25.

## Hypothesis
If the checked structured and irregular exact families are routed once by a bounded controller policy and then maintained only within that routed family, the mixed page pools should keep the Exp10 split gains without losing exactness.

## Design
- Reuse the checked `pointer-rich`, `delta-friendly`, and `mixed-irregular` fixture pages.
- Reuse the existing page-pool mixes from Experiment 5.
- Reuse the current checked page-family labels only.
- Add one new policy:
  - `SPLIT_MAINTENANCE_V1`
- Route `pointer-rich` and `delta-friendly` to `STRUCTURED_DELTA_V1`.
- Route `mixed-irregular` to `IRREGULAR_LINE_V1`.
- Allow only in-family adaptive recompress.
- Promote to `RAW` when the routed family can no longer hold the page.
- Compare directly against:
  - `CURRENT_ADAPTIVE`
  - `PRACTICAL_FAMILY_AWARE`
  - `ORACLE_UPPER_BOUND`
  - static `SPLIT_EXACT_V1`
- Do not invent a new page format or a new classifier in this experiment.

## Metrics
- exact correctness against RAW
- effective capacity multiplier on the checked pools
- average useful compressed lifetime per page
- cumulative bytes touched proxy
- cumulative write amplification proxy
- recompress count
- RAW promotion count
- whether the controller policy beats or only matches the static split wrapper

## Failure modes
- exact correctness fails
- the policy loses the Exp10 split gains
- the policy only changes cost counters without improving live compressed residency
- the same hostile patterns still fall back to RAW too quickly

## Exit criteria
- machine-readable outputs exist under `results/exp11_split_policy_v1/`
- short report exists in this directory
- the report states clearly whether the controller policy beats the static split wrapper or only matches it
- remaining collapse patterns stay visible

## Artifacts
- `results/exp11_split_policy_v1/split_policy_v1_config.json`
- `results/exp11_split_policy_v1/split_policy_v1_policy_rows.csv`
- `results/exp11_split_policy_v1/split_policy_v1_pool_comparison.csv`
- `results/exp11_split_policy_v1/split_policy_v1_split_reference_failures.csv`
- `results/exp11_split_policy_v1/split_policy_v1_report.md`
- `experiments/exp11_split_policy_v1/REPORT_2026-03-25.md`

## Commands

```bash
make test
make realworld
make residency-policy
make split-policy-v1
make lint
```

## Report location
- `experiments/exp11_split_policy_v1/REPORT_2026-03-25.md`
