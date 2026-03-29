# Experiment 8 Structured Family V1

## Status
Implemented as the first exact structured-family prototype on 2026-03-24.

## Hypothesis
If the Exp7 structured-family requirements are implemented as a real bounded page format, then the checked structured pages should survive longer than `BASE_DELTA` on update sequences, mixed traces, and page-pool mixes without losing exactness. If irregular pages still fail immediately, the split-family direction is strengthened.

## Design
- Reuse the checked `pointer-rich`, `delta-friendly`, and `mixed-irregular` fixture pages.
- Reuse the existing 128-step checked update sequences from Experiment 4.
- Reuse the existing 128-step checked mixed traces from Experiment 4.
- Reuse the existing page-pool mixes from Experiment 5.
- Keep taxonomy unchanged.
- Compare four exact paths directly:
  - `RAW`
  - `BASE_DELTA`
  - `FIXED_SIZE_LINE`
  - `STRUCTURED_DELTA_V1`
- Implement only the structured family:
  - one bounded `8`-byte local absolute exception
  - one bounded `+6`-byte wider local delta slot
  - deterministic lookup rules
  - bounded metadata
  - RAW fallback
- Do not implement the irregular family yet.

## Metrics
- exact correctness against RAW
- compressed updates completed before RAW promotion
- mixed-trace operations before RAW promotion
- average useful compressed lifetime per page
- effective capacity multiplier
- where the prototype improves over `BASE_DELTA`
- where the prototype still collapses

## Failure modes
- the real prototype loses the what-if gains from Exp7
- exact correctness fails on checked updates or mixed traces
- the structured family still does not materially improve `BASE_DELTA`

## Exit criteria
- machine-readable outputs exist under `results/exp08_structured_family_v1/`
- short report exists in this directory
- negative results stay visible where the structured family still collapses
- irregular pages remain clearly separated from the structured success case

## Artifacts
- `results/exp08_structured_family_v1/structured_family_v1_config.json`
- `results/exp08_structured_family_v1/structured_family_v1_update_rows.csv`
- `results/exp08_structured_family_v1/structured_family_v1_update_summary.csv`
- `results/exp08_structured_family_v1/structured_family_v1_mixed_trace_rows.csv`
- `results/exp08_structured_family_v1/structured_family_v1_mixed_trace_summary.csv`
- `results/exp08_structured_family_v1/structured_family_v1_pool_slot_rows.csv`
- `results/exp08_structured_family_v1/structured_family_v1_pool_summary.csv`
- `results/exp08_structured_family_v1/structured_family_v1_report.md`
- `experiments/exp08_structured_family_v1/REPORT_2026-03-24.md`

## Commands

```bash
make test
make realworld
make residency-policy
make structured-family-v1
make lint
```

## Report location
- `experiments/exp08_structured_family_v1/REPORT_2026-03-24.md`
