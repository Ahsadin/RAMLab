# Experiment 25 README

## Hypothesis
If the Exp24 failure is a bounded irregular spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V4` release should remove the adversarial spill4/spill8 RAW promotions without harming the checked corpus or the broader existing pages.

## Design
- Keep the selector fixed.
- Keep the structured family fixed.
- Keep `IRREGULAR_LINE_V3_SPILL8` as baseline.
- Search bounded spill-line candidates for `IRREGULAR_LINE_V4` only.

## Metrics
- exact correctness
- checked mixed-irregular compressed lifetime
- broader-existing RAW fallback rate
- adversarial spill-boundary failure steps
- larger-pool effective capacity multiplier

## Failure modes
- the candidate still leaves spill4/spill8 RAW promotions
- the candidate regresses the checked corpus
- the candidate regresses the broader existing 34-page corpus

## Exit criteria
- Save machine-readable outputs under `results/exp25_irregular_boundary_v1/`.
- Refresh `experiments/exp25_irregular_boundary_v1/REPORT_2026-03-25.md`.
- Stop only after at least one bounded follow-up candidate has been tested if the first one is not enough.

**What did we learn that changes the next experiment?**
