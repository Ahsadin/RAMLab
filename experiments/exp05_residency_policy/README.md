# Experiment 5 Residency Policy

## Status
Implemented as an exact-only workload-level policy probe on 2026-03-24.

## Hypothesis
A family-aware page policy may extend useful compressed residency at workload level, even if the current exact page formats are still individually fragile under repeated mixed use.

## Design
- Reuse the checked-in `pointer-rich`, `delta-friendly`, and `mixed-irregular` pages.
- Reuse the existing mixed read/write trace patterns from Experiment 4.
- Build three page-pool mixes:
  - `mostly_structured_pages`
  - `balanced_structured_irregular_pages`
  - `churn_heavy_mix`
- Compare five policies:
  - `ALWAYS_RAW`
  - `PROMOTE_ON_INVALIDATE`
  - `CURRENT_ADAPTIVE`
  - `PRACTICAL_FAMILY_AWARE`
  - `ORACLE_UPPER_BOUND`
- Keep all paths exact-only and use RAW as the correctness ground truth.

## Metrics
- exact read correctness
- exact write correctness
- average compressed page count over time
- compressed page count timeline
- fraction of total operations before RAW promotion
- fraction of writes before RAW promotion
- cumulative bytes touched proxy
- cumulative metadata bytes proxy
- cumulative decode work proxy
- cumulative write amplification proxy
- recompress count
- RAW promotion count
- time-weighted average compressed bytes resident
- effective capacity multiplier relative to always RAW
- average useful compressed lifetime per page

## Failure modes
- practical policy does not beat the current adaptive baseline on useful residency
- only the oracle policy looks good
- hostile page-pool mixes still collapse too quickly
- exact correctness fails

## Exit criteria
- machine-readable outputs exist under `results/exp05_residency_policy/`
- short report exists in this directory
- exact correctness is checked against RAW
- regressions are recorded clearly when policy does not improve residency enough to matter

## Artifacts
- `results/exp05_residency_policy/policy_config.json`
- `results/exp05_residency_policy/residency_policy_results.csv`
- `results/exp05_residency_policy/residency_policy_comparison.csv`
- `results/exp05_residency_policy/residency_policy_report.md`
- `experiments/exp05_residency_policy/REPORT_2026-03-24.md`

## Commands

```bash
make realworld
make residency-policy
```

## Report location
- `experiments/exp05_residency_policy/REPORT_2026-03-24.md`
