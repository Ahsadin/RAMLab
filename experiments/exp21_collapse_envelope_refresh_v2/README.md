# Experiment 21 README

## Hypothesis
If selector tuning is no longer the active bottleneck on the current corpus, the remaining failures should now map cleanly to bounded v2 format pressure under the best current split stack.

## Design
- Keep the current guarded selector fixed.
- Keep `STRUCTURED_DELTA_V2` and `IRREGULAR_LINE_V2` fixed.
- Re-measure the checked updates, mixed traces, and pool references under the current best stack.
- Attribute each remaining collapse to bounded format pressure instead of proposing a new format in this step.

## Metrics
- exact correctness
- compressed lifetime before RAW promotion
- dominant collapse pressure by routed family
- best-stack checked-pool capacity versus refreshed checked-label split and `SPLIT_EXACT_V2`

## Failure modes
- selector effects reappear on the checked pools
- collapse causes remain ambiguous
- the next v3 step stays unclear

## Exit criteria
- Save machine-readable outputs under `results/exp21_collapse_envelope_refresh_v2/`.
- Refresh `experiments/exp21_collapse_envelope_refresh_v2/REPORT_2026-03-25.md`.
- Keep regressions visible.

**What did we learn that changes the next experiment?**
