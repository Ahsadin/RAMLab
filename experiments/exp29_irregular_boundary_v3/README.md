# Experiment 29 README

## Hypothesis
If the Exp28 spill13/spill14 frontier is still a bounded irregular spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V6` release should remove those RAW promotions without harming the checked corpus, the broader existing pages, the older spill-heavy adversarial set, or the structured-boundary pages.

## Design
- Keep the selector fixed.
- Keep the structured family fixed.
- Keep `IRREGULAR_LINE_V5_SPILL14` as baseline.
- Search bounded spill-line candidates for `IRREGULAR_LINE_V6` only.

## Metrics
- exact correctness
- checked mixed-irregular compressed lifetime
- broader-existing RAW fallback rate
- older spill-heavy adversarial failure steps
- Exp26 spill12 preservation
- Exp28 spill13/spill14 frontier failure steps
- Exp28 larger-pool effective capacity multiplier

## Failure modes
- the candidate still leaves the spill13/spill14 RAW promotions
- the candidate regresses the checked corpus
- the candidate regresses the broader existing 34-page corpus
- the candidate regresses the older spill-heavy adversarial set
- the candidate regresses the Exp26 or Exp28 structured-boundary pages

## Exit criteria
- Save machine-readable outputs under `results/exp29_irregular_boundary_v3/`.
- Refresh `experiments/exp29_irregular_boundary_v3/REPORT_2026-03-26.md`.
- Stop only after the smallest bounded candidate has been tested and, if it is not enough, the next bounded candidate has also been tested.

**What did we learn that changes the next experiment?**
